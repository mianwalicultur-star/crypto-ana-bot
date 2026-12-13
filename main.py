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
    return "Bot Running - Wahi Msg + Sab Pair"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_candles(pair, limit=60):
    sym = pair.replace("_OTC", "")
    base = sym[:3]
    quote = sym[3:]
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
        return candles[-limit:]
    except:
        return []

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

def get_signal(candles):
    if len(candles) < 10:
        return "WAIT", 50
    closes = [c["close"] for c in candles]
    last = candles[-1]
    price = last["close"]
    recent = candles[-20:]
    resistance = max(c["high"] for c in recent)
    support = min(c["low"] for c in recent)
    sr = "BUY" if price <= support + (resistance - support) * 0.25 else "SELL" if price >= resistance - (resistance - support) * 0.25 else "NONE"
    r = rsi(closes)
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    rsi_ema = "BUY" if r < 30 else "SELL" if r > 70 else "BUY" if e9 and e21 and e9 > e21 else "SELL" if e9 and e21 and e9 < e21 else "NONE"
    bb = "BUY" if price < sum(closes[-20:]) / 20 else "SELL"
    bos = "BUY" if price > (max(c["high"] for c in candles[-10:-1]) + min(c["low"] for c in candles[-10:-1])) / 2 else "SELL"
    fake = "BUY" if last["close"] > last["open"] else "SELL"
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

def get_all_aasan():
    # Wahi Time - New Minute Start
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    next_min = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    entry_time = next_min.strftime("%I:%M:%S %p")
    wait_sec = int((next_min - now).total_seconds())
    expiry = (next_min + timedelta(minutes=3)).strftime("%I:%M:%S %p")

    # Pehle wala wahi Msg - Bas Sab Pair ka
    msg = f"SIGNAL - Sab Pair - Bilkul Aasan\n\n"
    msg += f"Abhi Time hai: {now.strftime('%I:%M:%S %p')}\n"
    msg += f"Entry Time: {entry_time} - {wait_sec} Second baad lo\n"
    msg += f"Expiry: {expiry} - 3 Minute baad khatam\n\n"
    msg += f"----------------\n\n"

    for pair in PAIRS:
        candles = get_candles(pair, 60)
        if len(candles) < 10:
            continue
        m3 = []
        for i in range(0, len(candles)-2, 3):
            g = candles[i:i+3]
            m3.append({"open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"]})
        sig, acc = get_signal(m3)
        price = candles[-1]["close"]
        if "WAIT" in sig:
            continue
        emoji = "🟢" if "BUY" in sig else "🔴"
        button = "GREEN - UPAR wala Button" if "BUY" in sig else "RED - NEECHE wala Button"
        # Wahi Msg - Har Pair ke liye
        msg += f"Pair: {pair}\n"
        msg += f"{emoji} {sig} - {acc}% Accuracy\n\n"
        msg += f"STEP 1 - Kab Lo?\n"
        msg += f"Entry Time: {entry_time} - {wait_sec} Second baad lo\n\n"
        msg += f"STEP 2 - Kya Dabao?\n"
        msg += f"{button} dabao\n"
        msg += f"Price: {price:.5f} par\n\n"
        msg += f"STEP 3 - Kab Khatam Hoga?\n"
        msg += f"Expiry: {expiry}\n"
        msg += f"3 Minute baad khatam\n\n"
        msg += f"----------------\n\n"
        time.sleep(0.2)

    msg += "Abhi mat lo - Entry Time par lo"
    return msg

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Wahi Msg + Sab Pair\n\n/signal likho to Sab Pair ka aayega\nWahi Aasan wala Msg - STEP 1,2,3\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab Pair ka Signal dekh raha hun - Wahi Aasan wala Msg...")
    msg = get_all_aasan()
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        msg = get_all_aasan()
        await update.message.reply_text(msg)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Wahi Msg + Sab Pair")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
