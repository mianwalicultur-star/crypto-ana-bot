import os, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
import yfinance as yf
import pandas as pd
import numpy as np

TOKEN = os.getenv("TOKEN")

YAHOO_MAP = {
    "XAUUSD": "GC=F", "XAGUSD": "SI=F",
    "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X", "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X", "NZDUSD": "NZDUSD=X",
    "EURGBP": "EURGBP=X", "EURJPY": "EURJPY=X",
    "GBPJPY": "GBPJPY=X", "GBPCHF": "GBPCHF=X",
    "USDCHF": "USDCHF=X", "EURCHF": "EURCHF=X",
    "BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD",
}
PAIRS = list(YAHOO_MAP.keys())
EXPIRY_MIN = 5
wins = 0
losses = 0

def get_rsi(close, period=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0).ewm(alpha=1/period, adjust=False).mean()
    loss = -delta.where(delta < 0, 0).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def get_ict_signal(pair):
    try:
        symbol = YAHOO_MAP.get(pair, pair)
        df = yf.download(symbol, period="2d", interval="5m", progress=False, auto_adjust=True)
        if df.empty or len(df) < 50:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        close = df['Close']
        high = df['High']
        low = df['Low']
        open_ = df['Open']

        price = float(close.iloc[-1])
        rsi = float(get_rsi(close).iloc[-1])
        ema20 = float(close.ewm(span=20).mean().iloc[-1])

        # --- 1. SUPPORT / RESISTANCE - Last 20 candles swing ---
        lookback = df.tail(25)
        support = float(lookback['Low'].min())
        resistance = float(lookback['High'].max())
        # Price kitna qareeb hai support/resistance ke?
        atr = float((high - low).rolling(14).mean().iloc[-1])
        near_support = abs(price - support) <= atr * 0.6
        near_resistance = abs(price - resistance) <= atr * 0.6

        # --- 2. FVG - Fair Value Gap ---
        # Last 3 candles: candle
