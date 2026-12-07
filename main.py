import os, json, urllib.request, threading, time, traceback
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

app_flask = Flask(__name__)
@app_flask.route('/')
def home(): return "ICT + Pocket Bot ON Romi! Exness Gold"
def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)
threading.Thread(target=run_flask, daemon=True).start()

TOKEN = os.getenv("TOKEN")
MY_CHAT_ID = 5148654366

PAIRS = {
    "XAUUSD": "GC=F", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X", "AUDUSD": "AUDUSD=X", "USDCHF": "USDCHF=X",
    "USDCAD": "USDCAD=X", "NZDUSD": "NZDUSD=X", "EURGBP": "EURGBP=X",
    "EURJPY": "EURJPY=X", "GBPJPY": "GBPJPY=X",
    "BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD",
    "AAPL": "AAPL", "TSLA": "TSLA", "AMZN": "AMZN", "MSFT": "MSFT", "NVDA": "NVDA",
}

def get_json(url):
    sep = "&" if "?" in url else "?"
    url = f"{url}{sep}t={int(time.time())}"
    for agent in ["Mozilla/5.0", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"]:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": agent, "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read().decode())
        except: continue
    raise Exception("All Agents Fail")

def get_exness_gold():
    try:
        d = get_json("https://data-asg.goldprice.org/dbXRates/USD")
        return round(float(d["items"][0]["xauPrice"]), 2)
    except: pass
    try:
        d = get_json("https://api.gold-api.com/price/XAU")
        return round(float(d["price"]), 2)
    except: pass
    try:
        d = get_json("https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT-SWAP")
        return round(float(d["data"][0]["last"]), 2)
    except: pass
    try:
        d = get_json("https://api.bybit.com/v5/market/tickers?category=linear&symbol=XAUUSDT")
        return round(float(d["result"]["list"][0]["lastPrice"]), 2)
    except: pass
    return 0

def get_candles(symbol, tf="5m", limit=100):
    if symbol == "GC=F":
        try:
            okx_tf = {"5m":"5m","15m":"15m","30m":"30m"}[tf]
            d = get_json(f"https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar={okx_tf}&limit={limit}")
            data = d["data"][::-1]
            closes = [float(c[4]) for c in data]
            highs = [float(c[2]) for c in data]
            lows = [float(c[3]) for c in data]
            fake = [[0, c[1], c[2], c[3], c[4], 0] for c in data]
            spot = get_exness_gold()
            if spot > 0 and closes:
                diff = spot - closes[-1]
                if abs(diff) < 80:
                    closes = [c+diff for c in closes]
                    highs = [h+diff for h in highs]
                    lows = [l+diff for l in lows]
                    fake = [[0,0,h,l,c,0] for h,l,c in zip(highs,lows,closes)]
            return closes, highs, lows, fake
        except Exception as e: print("OKX Gold Fail:", e)
        try:
            by_tf = {"5m":"5","15m":"15","30m":"30"}[tf]
            d = get_json(f"https://api.bybit.com/v5/market/kline?category=linear&symbol=XAUUSDT&interval={by_tf}&limit={limit}")
            data = d["result"]["list"][::-1]
            closes = [float(c[4]) for c in data]
            highs = [float(c[2]) for c in data]
            lows = [float(c[3]) for c in data]
            fake = [[0, c[1], c[2], c[3], c[4], 0] for c in data]
            return closes, highs, lows, fake
        except Exception as e: print("Bybit Gold Fail:", e)
        try:
            d = get_json(f"https://api.binance.com/api/v3/klines?symbol=PAXGUSDT&interval={tf}&limit={limit}")
            closes = [float(c[4]) for c in d]
            highs = [float(c[2]) for c in d]
            lows = [float(c[3]) for c in d]
            fake = [[0, c[1], c[2], c[3], c[4], 0] for c in d]
            return closes, highs, lows, fake
        except Exception as e: print("Binance Gold Fail:", e)
        try:
            d = get_json(f"https://query2.finance.yahoo.com/v8/finance/chart/GC=F?interval={tf}&range=2d")
            q = d["chart"]["result"][0]["indicators"]["quote"][0]
            closes = [float(x) for x in q["close"] if x is not None]
            highs = [float(x) for x in q["high"] if x is not None]
            lows = [float(x) for x in q["low"] if x is not None]
            fake = [[0,0,h,l,c,0] for h,l,c in zip(highs,lows,closes)]
            return closes[-limit:], highs[-limit:], lows[-limit:], fake[-limit:]
        except Exception as e: print("Yahoo Gold Fail:", e)
        return [], [], [], []
    try:
        d = get_json(f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?interval={tf}&range=2d")
        q = d["chart"]["result"][0]["indicators"]["quote"][0]
        closes = [float(x) for x in q["close"] if x is not None]
        highs = [float(x) for x in q["high"] if x is not None]
        lows = [float(x) for x in q["low"] if x is not None]
        fake = [[0,0,h,l,c,0] for h,l,c in zip(highs,lows,closes)]
        return closes[-limit:], highs[-limit:], lows[-limit:], fake[-limit:]
   
