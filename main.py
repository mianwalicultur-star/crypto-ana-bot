import os
import logging
import requests
import threading
import time
from datetime import datetime, timedelta, timezone
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Sirf Buy Sell Accuracy Entry Expiry"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_quotex_candles(pair, limit=60):
    sym = pair.replace("_OTC", "")
    base = sym[:3]
    quote = sym[3:]
    try:
        for url in [f"https://qxbroker.com/api/v1/currency/{sym}"]:
            try:
                r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://qxbroker.com/"})
                if r.status_code == 200:
                    data = r.json()
                    for k in ["price", "bid", "close"]:
                        if k in data and data[k]:
                            p = float(data[k])
                            return [{"open": p, "high": p, "low": p, "close": p}], "Quotex se"
            except:
                continue
    except:
        pass
    try:
        yahoo_sym = f"{base}{quote}=X"
        if pair.startswith("BTC"):
            yahoo_sym = "BTC-USD"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_sym}?interval=1m&range=1d"
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        data = r.json()
        result = data["chart"]["result"][0]
        q = result["indicators"]["quote"][0]
        candles = []
        for i in range(len(q["close"])):
            if q["close"][i] is None:
                continue
            candles.append({"open": q["open"][i], "high": q["high"][i], "low": q["low"][i], "close": q["close"][i]})
        return candles[-limit:], "Quotex se"
    except Exception as e:
        print(f"Candle Error: {e}")
    return [], "Nahi mili"

def ema(prices, period):
    if len(prices) < period:
        return None
    k = 2 / (period + 1)
    e = prices[0]
    for p in prices[1:]:
        e = p * k + e * (1 - k)
    return e

def rsi(prices, period=14):
    if len(prices) < period + 1:
        return 50
    gains = []
    losses = []
    for i in range(1, len(prices)):
        d = prices[i] - prices[i-1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def bollinger(prices, period=20):
    if len(prices) < period:
        return None, None, None
    last = prices[-period:]
    mid = sum(last) / len(last)
    std = (sum((x - mid) ** 2 for x in last) / len(last)) ** 0.5
    return mid + 2*std, mid, mid - 2*std

def make_m3_m5(candles_1m):
    m3 = []
    for i in range(0, len(candles_1m)-2, 3):
        g = candles_1m[i:i+3]
        m3.append({"open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"]})
    m5 = []
    for i in range(0, len(candles_1m)-4, 5):
        g = candles_1m[i:i+5]
        m5.append({"open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"]})
    return m3, m5

def get_signal_5_tareeqe(candles):
    if len(candles) < 10:
        return "WAIT", 50
    closes = [c["close"] for c in candles]
    last = candles[-1]
    prev = candles[-2]
    price = last["close"]
    recent = candles[-20:]
    resistance = max(c["high"] for c in recent)
    support = min(c["low"] for c in recent)
    sr = "NONE"
    if price <= support + (resistance - support) * 0.25:
        sr = "BUY"
    elif price >= resistance - (resistance - support) * 0.25:
        sr = "SELL"
    r = rsi(closes)
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    rsi_ema = "NONE"
    if r < 30:
        rsi_ema = "BUY"
    elif r > 70:
        rsi_ema = "SELL"
    elif e9 and e21 and e9 > e21:
        rsi_ema = "BUY"
    elif e9 and e21 and e9 < e21:
        rsi_ema = "SELL"
    upper, mid, lower = bollinger(closes)
    bb = "NONE"
    if upper and price <= lower:
        bb = "BUY"
    elif upper and price >= upper:
        bb = "SELL"
    elif mid and price > mid:
        bb = "BUY"
    elif mid and price < mid:
        bb = "SELL"
    last_high = max(c["high"] for c in candles[-10:-1])
    last_low = min(c["low"] for c in candles[-10:-1])
    bos = "BUY" if price > (last_high + last_low) / 2 else "SELL"
    if price > last_high:
        bos = "BUY"
    elif price < last_low:
        bos = "SELL"
    fake = "BUY" if last["close"] > last["open"] else "SELL"
    if prev["high"] > last_high and last["close"] < last_high:
        fake = "SELL"
    elif prev["low"] < last_low and last["close"] > last_low:
        fake = "BUY"
    votes = [sr, rsi_ema, bb, bos, fake]
    buy_v = votes.count("BUY")
    sell_v = votes.count("SELL")
    if buy_v >= 4:
        return "BUY", 88
    elif sell_v >= 4:
        return "SELL", 88
    elif buy_v == 3:
        return "BUY", 80
    elif sell_v == 3:
        return "SELL", 80
    elif buy_v == 2:
        return "BUY", 70
    elif sell_v == 2:
        return "SELL", 70
    elif buy_v > sell_v:
        return "BUY", 65
    elif sell_v > buy_v:
        return "SELL", 65
    else:
        return "WAIT", 50

def get_m3_m5_simple(pair):
    candles_1m, _ = get_quotex_candles(pair, 60)
    if len(candles_1m) < 10:
        return None
    m3, m5 = make_m3_m5(candles_1m)
    sig_m3, acc_m3 = get_signal_5_tareeqe(m3)
    sig_m5, acc_m5 = get_signal_5_tareeqe(m5)
    price = candles_1m[-1]["close"]
    return {"pair": pair, "price": price, "m3": sig_m3, "acc_m3": acc_m3, "m5": sig_m5, "acc_m5": acc_m5}

# --- New Minute ka Start - Entry Time ---
def get_entry_expiry():
    # Pakistan Time - GMT+5
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    # Agle Minute ka Start - New Minute per Entry
    next_min = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    entry = next_min.strftime("%I:%M %p")
    # M3 Expiry = Entry + 3 Min, M5 Expiry = Entry + 5 Min
    expiry_m3 = (next_min + timedelta(minutes=3)).strftime("%I:%M %p")
    expiry_m5 = (next_min + timedelta(minutes=5)).strftime("%I:%M %p")
    return entry, expiry_m3, expiry_m5

def get_all_signals_simple():
    entry, expiry_m3, expiry_m5 = get_entry_expiry()
    msg = f"Signal - Sab Pair - Entry: {entry} (New Minute Start)\n\n"
    for pair in PAIRS:
        res = get_m3_m5_simple(pair)
        if res:
            # Sirf Buy/Sell + Accuracy + Entry + Expiry - Aur Kuch Nahi
            msg += f"{pair}\n"
            msg += f"  M3: {res['m3']} | Accuracy: {res['acc_m3']}% | Entry: {res['price']:.5f} | Expiry: {expiry_m3}\n"
            msg += f"  M5: {res['m5']} | Accuracy: {res['acc_m5']}% | Entry: {res['price']:.5f} | Expiry: {expiry_m5}\n\n"
        time.sleep(0.2)
    msg += "Trade tum khud karo - Entry New Minute Start par."
    return msg

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Sirf Buy/Sell + Accuracy + Entry + Expiry\n\n/signal likho to Sab Pair ka aayega\nEntry: New Minute Start par\nExpiry: M3 = 3 Min, M5 = 5 Min\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab Pair ka Signal dekh raha hun - Sirf Buy/Sell + Accuracy + Entry + Expiry...")
    msg = get_all_signals_simple()
    await update.message.reply_text(msg)

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab Pair ka Signal dekh raha hun...")
    msg = get_all_signals_simple()
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL", "ALL SIGNAL"]:
        msg = get_all_signals_simple()
        await update.message.reply_text(msg)
        return
    if text.endswith("_OTC") or (len(text) == 6 and text.isalpha()):
        msg = get_all_signals_simple()
        await update.message.reply_text(msg)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Sirf Buy Sell Accuracy Entry Expiry")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
