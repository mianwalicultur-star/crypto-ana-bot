import os, json, urllib.request
from datetime import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.getenv("TOKEN")
MY_CHAT_ID = 5148654366
stats = {"win": 0, "loss": 0, "net": 0.0}

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

def get_candles(tf="5m", limit=100):
    try:
        url = f"https://api.binance.com/api/v3/klines?symbol=PAXGUSDT&interval={tf}&limit={limit}"
        data = get_json(url)
        closes = [float(c[4]) for c in data]
        highs = [float(c[2]) for c in data]
        lows = [float(c[3]) for c in data]
        return closes, highs, lows, data
    except: return [], [], [], []

def rsi_calc(closes, period=14):
    if len(closes) < period+1: return 50
    gains, losses = 0, 0
    for i in range(1, period+1):
        d = closes[-i] - closes[-i-1]
        if d > 0: gains += d
        else: losses += -d
    if losses == 0: return 80
    rs = (gains/period) / (losses/period)
    return round(100 - (100/(1+rs)), 1)

def ema_calc(closes, period):
    if len(closes) < period: return closes[-1] if closes else 0
    k = 2/(period+1); ema = closes[0]
    for c in closes: ema = c*k + ema*(1-k)
    return round(ema, 2)

def get_sr(highs, lows):
    if not highs: return 0, 0
    return round(min(lows[-50:]),2), round(max(highs[-50:]),2)

def check_fvg(data):
    if len(data) 
