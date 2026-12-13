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
    return "Bot Running - Kis Candle Time par Leni Hai"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_candles(pair, limit=100):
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

# --- Candle Time ke hisab se Expiry ---
def get_candle_time_expiry(candles, acc):
    # Market tez hai to M1 Candle - Jaldi wali
    # Market normal hai to M3 Candle
    # Market aahista hai to M5 Candle
    closes = [c["close"] for c in candles]
    if len(closes) >= 10:
        move = abs(closes[-1] - closes[-10]) / closes[-1] * 10000
    else:
        move = 0
    if acc >= 85 and move > 4:
        return "M1", 1, "M1 Candle - 1 Min ki Candle - Tez Market - 1 Min me hi khatam"
    elif acc >= 78:
        return "M3", 3, "M3 Candle - 3 Min ki Candle - Normal Market - 3 Min me khatam"
    else:
        return "M5", 5, "M5 Candle - 5 Min ki Candle - Aahista Market - 5 Min me khatam"

def get_all_candle_time():
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    # Candle Time ke hisab se Entry - M1 ke liye har Minute, M3 ke liye 3 ke multiple par, M5 ke liye 5 ke multiple par
    # Simple - Agle Minute se hi Entry - Har Candle ka Start New Minute se hi hota hai
    next_min = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    entry_time = next_min.strftime("%I:%M:%S %p")
    wait_sec = int((next_min - now).total_seconds())

    all_pairs = []
    for pair in PAIRS:
        candles = get_candles(pair, 100)
        if len(candles) < 50:
            continue
        closes = [c["close"] for c in candles]
        last = candles[-1]
        price = last["close"]
        # Trend
        e9 = ema(closes, 9)
        e21 = ema(closes, 21)
        e50 = ema(closes, 50)
        trend = "NONE"
        trend_dir = "NONE"
        if e9 and e21 and e50 and e9 > e21 > e50 and price > e50:
            trend = "UPTREND"
            trend_dir = "BUY"
        elif e9 and e21 and e50 and e9 < e21 < e50 and price < e50:
            trend = "DOWNTREND"
            trend_dir = "SELL"
        else:
            continue
        # Analysis - Chhota
        votes = [trend_dir]
        r = rsi(closes)
        if r < 35:
            votes.append("BUY")
        elif r > 65:
            votes.append("SELL")
        elif e9 and e21 and e9 > e21:
            votes.append("BUY")
        else:
            votes.append("SELL")
        e12 = ema(closes, 12)
        e26 = ema(closes, 26)
        votes.append("BUY" if e12 and e26 and e12 > e26 else "SELL")
        mid = sum(closes[-20:]) / 20
        votes.append("BUY" if price < mid else "SELL")
        recent = candles[-20:]
        resistance = max(c["high"] for c in recent)
        support = min(c["low"] for c in recent)
        if price <= support + (resistance - support) * 0.30:
            votes.append("BUY")
        elif price >= resistance - (resistance - support) * 0.30:
            votes.append("SELL")
        votes.append("BUY" if last["close"] > last["open"] else "SELL")
        buy_v = votes.count("BUY")
        sell_v = votes.count("SELL")
        total = len(votes)
        if buy_v > sell_v:
            final = "BUY"
            acc = int((buy_v / total) * 100) + (5 if trend_dir == "BUY" else -15)
        elif sell_v > buy_v:
            final = "SELL"
            acc = int((sell_v / total) * 100) + (5 if trend_dir == "SELL" else -15)
        else:
            continue
        if acc > 95:
            acc = 95
        if final != trend_dir:
            continue
        if acc < 70:
            continue
        # Candle Time - Kis Candle par Leni hai
        candle_tf, expiry_min, candle_reason = get_candle_time_expiry(candles, acc)
        # Candle Time ke hisab se Entry - M1 har Minute, M3 har 3 Minute, M5 har 5 Minute
        # Agar M3 hai to Agle 3 ke Multiple par Entry - Jaise 02:15, 02:18, 02:21
        # Agar M5 hai to Agle 5 ke Multiple par - Jaise 02:15, 02:20, 02:25
        if candle_tf == "M3":
            # Agla 3 ka Multiple
            m = next_min.minute
            add = (3 - (m % 3)) % 3
            entry_dt = next_min + timedelta(minutes=add)
        elif candle_tf == "M5":
            m = next_min.minute
            add = (5 - (m % 5)) % 5
            entry_dt = next_min + timedelta(minutes=add)
        else:
            entry_dt = next_min
        entry_candle = entry_dt.strftime("%I:%M:%S %p")
        expiry_dt = entry_dt + timedelta(minutes=expiry_min)
        expiry = expiry_dt.strftime("%I:%M:%S %p")
        wait_sec_candle = int((entry_dt - now).total_seconds())
        all_pairs.append({"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "candle_reason": candle_reason, "entry_candle": entry_candle, "expiry": expiry, "wait_sec": wait_sec_candle})
        time.sleep(0.2)

    all_pairs = sorted(all_pairs, key=lambda x: x["acc"], reverse=True)
    msg = f"SIGNAL - Kis Candle Time par Leni Hai?\n\n"
    msg += f"Abhi Time: {now.strftime('%I:%M:%S %p')}\n"
    msg += f"Filter: Sirf 70%+ - Trend ke saath - Max 5 Min\n\n"
    msg += f"----------------\n\n"
    if not all_pairs:
        msg += "Abhi Trend ke saath 70%+ wala koi Signal nahi\nThora wait karo\n"
        return msg
    best = all_pairs[0]
    best_emoji = "🟢" if "BUY" in best["sig"] else "🔴"
    best_button = "GREEN - UPAR wala Button" if "BUY" in best["sig"] else "RED - NEECHE wala Button"
    msg += f"⭐ RECOMMEND - Sab se Acha Wala - Ye Lo:\n\n"
    msg += f"Pair: {best['pair']}\n"
    msg += f"{best_emoji} {best['sig']} - {best['acc']}% Accuracy\n"
    msg += f"Trend: {best['trend']}\n"
    msg += f"Support: {best['support']:.5f} | Resistance: {best['resistance']:.5f}\n\n"
    msg += f"CANDLE TIME - Kis Candle par Leni Hai?\n"
    msg += f"Candle: {best['candle_tf']} Candle par lo\n"
    msg += f"{best['candle_reason']}\n\n"
    msg += f"STEP 1 - Kab ENTER Hona Hai?\n"
    msg += f"Entry: {best['entry_candle']} - {best['wait_sec']} Sec baad\n"
    msg += f"Is {best['candle_tf']} Candle ke START par lo\n\n"
    msg += f"STEP 2 - Kya Dabao?\n"
    msg += f"{best_button} dabao\n"
    msg += f"Price: {best['price']:.5f} par\n\n"
    msg += f"STEP 3 - Kab NIKALNA / EXIT Hai?\n"
    msg += f"Exit: {best['expiry']} - {best['expiry_min']} Min baad\n"
    msg += f"Isi {best['candle_tf']} Candle ke END par niklo\n\n"
    msg += f"----------------\n\n"
    if len(all_pairs) > 1:
        msg += f"Baaki 70%+ wale:\n\n"
        for r in all_pairs[1:]:
            emoji = "🟢" if "BUY" in r["sig"] else "🔴"
            button = "GREEN - UPAR" if "BUY" in r["sig"] else "RED - NEECHE"
            msg += f"Pair: {r['pair']}\n{emoji} {r['sig']} - {r['acc']}% | Candle: {r['candle_tf']} | Entry: {r['entry_candle']} | Exit: {r['expiry']} | {button} - Price: {r['price']:.5f}\n\n"
    msg += "Recommend wala sab se acha hai - Pehle wahi lo"
    return msg

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Kis Candle Time par Leni Hai?\n\n/signal likho to batayega:\n- Kis Candle par lo - M1 / M3 / M5\n- Kab Enter - Candle ke Start par\n- Kab Exit - Candle ke End par\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Kis Candle Time par Leni Hai - Dekh raha hun...")
    msg = get_all_candle_time()
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        msg = get_all_candle_time()
        await update.message.reply_text(msg)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Kis Candle Time par")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
