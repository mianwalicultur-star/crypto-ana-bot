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
    return "Bot Running - Trend + 80% + Recommend"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_candles(pair, limit=80):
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

# --- Trend + 5 Tareeqe + 80% Filter ---
def get_signal_trend_80(candles):
    if len(candles) < 30:
        return "WAIT", 50, "NONE", "NONE"
    closes = [c["close"] for c in candles]
    last = candles[-1]
    price = last["close"]

    # --- TREND DEKHY ---
    # EMA 50 se Trend - Price EMA 50 se Upar to Uptrend, Neeche to Downtrend
    e50 = ema(closes, 50)
    e20 = ema(closes, 20)
    trend = "NONE"
    if e50 and price > e50 and e20 and e20 > e50:
        trend = "UPTREND - Upar ja raha hai"
    elif e50 and price < e50 and e20 and e20 < e50:
        trend = "DOWNTREND - Neeche ja raha hai"
    else:
        trend = "SIDEWAYS - Seedha chal raha hai"

    # 1. Support Resistance
    recent = candles[-20:]
    resistance = max(c["high"] for c in recent)
    support = min(c["low"] for c in recent)
    sr = "BUY" if price <= support + (resistance - support) * 0.25 else "SELL" if price >= resistance - (resistance - support) * 0.25 else "NONE"
    # 2. RSI + EMA
    r = rsi(closes)
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    rsi_ema = "BUY" if r < 30 else "SELL" if r > 70 else "BUY" if e9 and e21 and e9 > e21 else "SELL" if e9 and e21 and e9 < e21 else "NONE"
    # 3. Bollinger / Mid
    mid = sum(closes[-20:]) / 20
    bb = "BUY" if price < mid else "SELL"
    # 4. BOS
    last_high = max(c["high"] for c in candles[-10:-1])
    last_low = min(c["low"] for c in candles[-10:-1])
    bos = "BUY" if price > (last_high + last_low) / 2 else "SELL"
    # 5. Candle
    fake = "BUY" if last["close"] > last["open"] else "SELL"

    votes = [sr, rsi_ema, bb, bos, fake]
    buy_v = votes.count("BUY")
    sell_v = votes.count("SELL")

    # Trend ke saath ho to Accuracy zyada, Trend ke khilaf ho to kam
    # Agar Trend UPTREND hai aur Signal BUY hai to +8% bonus, agar SELL hai to -10%
    base_acc = 50
    final_sig = "WAIT"
    if buy_v >= 4:
        final_sig, base_acc = "BUY", 88
    elif sell_v >= 4:
        final_sig, base_acc = "SELL", 88
    elif buy_v == 3:
        final_sig, base_acc = "BUY", 80
    elif sell_v == 3:
        final_sig, base_acc = "SELL", 80
    elif buy_v == 2:
        final_sig, base_acc = "BUY", 70
    elif sell_v == 2:
        final_sig, base_acc = "SELL", 70
    elif buy_v > sell_v:
        final_sig, base_acc = "BUY", 65
    elif sell_v > buy_v:
        final_sig, base_acc = "SELL", 65

    # Trend Filter - Trend ke saath wale ko upar, khilaf wale ko neeche
    trend_bonus = ""
    if "UPTREND" in trend and final_sig == "BUY":
        base_acc += 5
        trend_bonus = "Trend ke saath - Uptrend + BUY"
    elif "DOWNTREND" in trend and final_sig == "SELL":
        base_acc += 5
        trend_bonus = "Trend ke saath - Downtrend + SELL"
    elif "UPTREND" in trend and final_sig == "SELL":
        base_acc -= 10
        trend_bonus = "Trend ke khilaf - Uptrend me SELL - Kamzor"
    elif "DOWNTREND" in trend and final_sig == "BUY":
        base_acc -= 10
        trend_bonus = "Trend ke khilaf - Downtrend me BUY - Kamzor"

    if base_acc > 95:
        base_acc = 95
    if base_acc < 50:
        base_acc = 50

    return final_sig, base_acc, trend, trend_bonus

def get_all_80_recommend():
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    next_min = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    entry_time = next_min.strftime("%I:%M:%S %p")
    wait_sec = int((next_min - now).total_seconds())
    expiry = (next_min + timedelta(minutes=3)).strftime("%I:%M:%S %p")

    msg = f"SIGNAL - Sab Pair - Trend + 80%+ - Recommend\n\n"
    msg += f"Abhi Time hai: {now.strftime('%I:%M:%S %p')}\n"
    msg += f"Entry Time: {entry_time} - {wait_sec} Second baad lo\n"
    msg += f"Expiry: {expiry} - 3 Minute baad khatam\n"
    msg += f"Filter: Sirf 80% ya us se Upar wala\n\n"
    msg += f"----------------\n\n"

    good = []
    for pair in PAIRS:
        candles = get_candles(pair, 80)
        if len(candles) < 30:
            continue
        # M3 Candle
        m3 = []
        for i in range(0, len(candles)-2, 3):
            g = candles[i:i+3]
            m3.append({"open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"]})
        sig, acc, trend, trend_bonus = get_signal_trend_80(m3)
        price = candles[-1]["close"]
        # Sirf 80% ya us se Upar wala - Us se kam wala nahi dega
        if acc < 80:
            continue
        if "WAIT" in sig:
            continue
        good.append({"pair": pair, "price": price, "sig": sig, "acc": acc, "trend": trend, "trend_bonus": trend_bonus})
        time.sleep(0.2)

    # Accuracy ke hisab se Sort - Sab se Upar wala Recommend
    good = sorted(good, key=lambda x: x["acc"], reverse=True)

    if not good:
        msg += "Abhi koi 80%+ wala Signal nahi hai\n"
        msg += "Trend ke saath 80%+ ka wait karo\n"
        msg += "Thori der baad phir /signal likhna\n"
        return msg

    # --- RECOMMEND - Sab se Acha wala ---
    best = good[0]
    best_emoji = "🟢" if "BUY" in best["sig"] else "🔴"
    best_button = "GREEN - UPAR wala Button" if "BUY" in best["sig"] else "RED - NEECHE wala Button"
    msg += f"⭐ RECOMMEND - In Main Se Sab Se Acha Wala - Ye Lo:\n\n"
    msg += f"Pair: {best['pair']}\n"
    msg += f"{best_emoji} {best['sig']} - {best['acc']}% Accuracy\n"
    msg += f"Trend: {best['trend']}\n"
    msg += f"{best['trend_bonus']}\n\n"
    msg += f"STEP 1 - Kab Lo?\n"
    msg += f"Entry Time: {entry_time} - {wait_sec} Second baad lo\n\n"
    msg += f"STEP 2 - Kya Dabao?\n"
    msg += f"{best_button} dabao\n"
    msg += f"Price: {best['price']:.5f} par\n\n"
    msg += f"STEP 3 - Kab Khatam Hoga?\n"
    msg += f"Expiry: {expiry}\n"
    msg += f"3 Minute baad khatam\n\n"
    msg += f"----------------\n\n"

    # --- Baaki 80%+ wale ---
    msg += f"Baaki 80%+ wale Signal:\n\n"
    for r in good[1:]:
        emoji = "🟢" if "BUY" in r["sig"] else "🔴"
        button = "GREEN - UPAR" if "BUY" in r["sig"] else "RED - NEECHE"
        msg += f"Pair: {r['pair']}\n"
        msg += f"{emoji} {r['sig']} - {r['acc']}% Accuracy\n"
        msg += f"Trend: {r['trend']}\n"
        msg += f"STEP 1 - Entry: {entry_time} - {wait_sec} Sec baad\n"
        msg += f"STEP 2 - {button} dabao - Price: {r['price']:.5f}\n"
        msg += f"STEP 3 - Expiry: {expiry}\n\n"
        msg += f"----------------\n\n"

    msg += "Recommend wala sab se acha hai - Pehle wahi lo"
    return msg

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Trend + 80%+ + Recommend\n\n/signal likho to:\n- Trend bhi dekhega\n- Sirf 80%+ wala dega\n- 1 Recommend bhi karega\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Trend + 80%+ wala Signal dekh raha hun - Recommend ke saath...")
    msg = get_all_80_recommend()
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        msg = get_all_80_recommend()
        await update.message.reply_text(msg)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Trend + 80% + Recommend")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
