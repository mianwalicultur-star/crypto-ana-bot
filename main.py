import os, json, urllib.request, threading, time, traceback, ssl
from datetime import datetime, timedelta
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

ssl._create_default_https_context = ssl._create_unverified_context

app_flask = Flask(__name__)
@app_flask.route('/')
def home(): return "Bot ON Romi - Quick Trade"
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
    "AAPL": "AAPL", "TSLA": "TSLA", "AMZN": "AMZN", "MSFT": "MSFT", "NVDA": "NVDA", "GOOGL": "GOOGL", "META": "META",
}

# --- TRADE TIME - Agli M5 Candle ka time ---
def get_trade_time():
    now = datetime.now()
    # Agli 5 min wali candle
    minute = (now.minute // 5 + 1) * 5
    if minute >= 60:
        nxt = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    else:
        nxt = now.replace(minute=minute, second=0, microsecond=0)
    end = nxt + timedelta(minutes=5)
    return f"{nxt.strftime('%I:%M %p')} - {end.strftime('%I:%M %p')} wali Candle"

def get_json_debug(url):
    sep = "&" if "?" in url else "?"
    url2 = f"{url}{sep}t={int(time.time())}"
    try:
        req = urllib.request.Request(url2, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=12) as r:
            return json.loads(r.read().decode()), "OK"
    except Exception as e:
        return None, str(e)[:120]

def get_json(url):
    d, err = get_json_debug(url)
    if d is None:
        raise Exception(err)
    return d

def get_exness_gold():
    try:
        d = get_json("https://data-api.binance.vision/api/v3/ticker/price?symbol=PAXGUSDT")
        return round(float(d["price"]) - 3, 2)
    except:
        pass
    try:
        d = get_json("https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT-SWAP")
        return round(float(d["data"][0]["last"]), 2)
    except:
        pass
    try:
        d = get_json("https://data-asg.goldprice.org/dbXRates/USD")
        return round(float(d["items"][0]["xauPrice"]), 2)
    except:
        pass
    try:
        d = get_json("https://api.gold-api.com/price/XAU")
        return round(float(d["price"]), 2)
    except:
        pass
    return 0

def get_candles(symbol, tf="5m", limit=100):
    if symbol == "GC=F":
        try:
            d = get_json(f"https://data-api.binance.vision/api/v3/klines?symbol=PAXGUSDT&interval={tf}&limit={limit}")
            closes = [float(c[4]) - 3 for c in d]
            highs = [float(c[2]) - 3 for c in d]
            lows = [float(c[3]) - 3 for c in d]
            fake = [[0, 0, h, l, c, 0] for h, l, c in zip(highs, lows, closes)]
            return closes, highs, lows, fake
        except Exception as e:
            print("Vision Fail:", e)
        try:
            d = get_json(f"https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar={tf}&limit={limit}")
            data = d["data"][::-1]
            closes = [float(c[4]) for c in data]
            highs = [float(c[2]) for c in data]
            lows = [float(c[3]) for c in data]
            fake = [[0, c[1], c[2], c[3], c[4], 0] for c in data]
            return closes, highs, lows, fake
        except Exception as e:
            print("OKX Fail:", e)
        return [], [], [], []
    try:
        if "=X" in symbol:
            bin_sym = symbol.replace("=X", "") + "USDT"
        elif "-USD" in symbol:
            bin_sym = symbol.replace("-USD", "") + "USDT"
        else:
            bin_sym = symbol + "USDT"
        d = get_json(f"https://data-api.binance.vision/api/v3/klines?symbol={bin_sym}&interval={tf}&limit={limit}")
        closes = [float(c[4]) for c in d]
        highs = [float(c[2]) for c in d]
        lows = [float(c[3]) for c in d]
        fake = [[0, c[1], c[2], c[3], c[4], 0] for c in d]
        return closes, highs, lows, fake
    except:
        pass
    try:
        d = get_json(f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?interval={tf}&range=2d")
        q = d["chart"]["result"][0]["indicators"]["quote"][0]
        closes = [float(x) for x in q["close"] if x is not None]
        highs = [float(x) for x in q["high"] if x is not None]
        lows = [float(x) for x in q["low"] if x is not None]
        fake = [[0, 0, h, l, c, 0] for h, l, c in zip(highs, lows, closes)]
        return closes[-limit:], highs[-limit:], lows[-limit:], fake[-limit:]
    except:
        pass
    return [], [], [], []

def rsi_calc(closes, period=14):
    if len(closes) < period + 1:
        return 50
    gains = 0
    losses = 0
    for i in range(1, period + 1):
        d = closes[-i] - closes[-i - 1]
        if d > 0:
            gains += d
        else:
            losses += -d
    if losses == 0:
        return 80
    rs = (gains / period) / (losses / period)
    return round(100 - (100 / (1 + rs)), 1)

def ema_calc(closes, period):
    if len(closes) < period:
        return closes[-1] if closes else 0
    k = 2 / (period + 1)
    ema = closes[0]
    for c in closes:
        ema = c * k + ema * (1 - k)
    return ema

def get_sr(highs, lows):
    if not highs:
        return 0, 0
    return round(min(lows[-50:]), 4), round(max(highs[-50:]), 4)

def check_fvg(data):
    if len(data) < 3:
        return "NO"
    if float(data[-3][2]) < float(data[-1][3]):
        return "BULLISH FVG"
    if float(data[-3][3]) > float(data[-1][2]):
        return "BEARISH FVG"
    return "NO"

def check_ob(data):
    if len(data) < 5:
        return "NO"
    if float(data[-1][4]) > float(data[-1][1]):
        return "BULLISH OB"
    else:
        return "BEARISH OB"

def check_fake(data, sup, res):
    if len(data) < 5:
        return "NO"
    lh = float(data[-1][2])
    ll = float(data[-1][3])
    lc = float(data[-1][4])
    if lh > res and lc < res:
        return "FAKE BREAKOUT UP - SELL"
    if ll < sup and lc > sup:
        return "FAKE BREAKOUT DOWN - BUY"
    if ll < sup and (lc - ll) > 5:
        return "LIQUIDITY SWEEP DOWN - BUY"
    if lh > res and (lh - lc) > 5:
        return "LIQUIDITY SWEEP UP - SELL"
    return "NO"

def analyze_tf(pair_key, tf_label, tf):
    symbol = PAIRS.get(pair_key.upper(), "EURUSD=X")
    closes, highs, lows, data = get_candles(symbol, tf, 100)
    if not closes:
        return None
    price = closes[-1]
    rsi = rsi_calc(closes)
    ema50 = ema_calc(closes, 50)
    ema200 = ema_calc(closes, 200)
    sup, res = get_sr(highs, lows)
    fvg = check_fvg(data)
    ob = check_ob(data)
    fake = check_fake(data, sup, res)
    if price > ema50 and price > ema200:
        trend = "BULLISH"
    elif price < ema50 and price < ema200:
        trend = "BEARISH"
    else:
        trend = "SIDEWAYS"
    if price > res:
        bos = "BOS UP"
    elif price < sup:
        bos = "BOS DOWN"
    else:
        bos = "NO"
    return {"tf": tf_label, "price": round(price, 4), "rsi": rsi, "ema50": round(ema50, 4), "ema200": round(ema200, 4), "sup": sup, "res": res, "fvg": fvg, "ob": ob, "trend": trend, "bos": bos, "fake": fake, "closes": closes}

def predict_next_m5(m5):
    if not m5:
        return "WAIT", 0, []
    price = m5["price"]
    rsi = m5["rsi"]
    closes = m5["closes"]
    up = 0
    down = 0
    reasons = []
    if rsi < 30:
        up += 25
        reasons.append("RSI Oversold - UP")
    elif rsi > 70:
        down += 25
