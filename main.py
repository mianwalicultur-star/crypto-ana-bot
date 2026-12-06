import os
import json
import re
import threading
import time
import schedule
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters, ContextTypes, CommandHandler

# ========== 1. SETTING ==========
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA")
MY_CHAT_ID = int(os.environ.get("CHAT_ID", "92020430"))
REPORT_FILE = "trade_report.json"
# ==============================

# ========== 2. KEEP ALIVE ==========
app_flask = Flask(__name__)
@app_flask.route('/')
def home():
    return "Bot ON Hai - Crypto Ana Zinda Hai!"
def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)
def keep_alive():
    threading.Thread(target=run_flask, daemon=True).start()
# ===================================

# ========== 3. REPORT ==========
if not os.path.exists(REPORT_FILE):
    with open(REPORT_FILE, "w") as f:
        json.dump([], f)

def save_trade(pair, side, entry, sl, tp, confidence):
    with open(REPORT_FILE, "r") as f:
        trades = json.load(f)
    trades.append({"date": datetime.now().strftime("%d-%m %H:%M"), "pair": pair, "side": side, "entry": entry, "sl": sl, "tp": tp, "confidence": confidence})
    with open(REPORT_FILE, "w") as f:
        json.dump(trades, f)

async def send_24h_report(bot):
    with open(REPORT_FILE, "r") as f:
        trades = json.load(f)
    if len(trades) == 0:
        await bot.send_message(chat_id=MY_CHAT_ID, text="📊 24 Ghante Me Koi Trade Nahi Aayi")
        return
    total = len(trades)
    msg = f"📊 *24 GHANTE KI REPORT*\n\nTotal Trades: {total}\n\n"
    for i, t in enumerate(trades, 1):
        msg += f"{i}. {t['pair']} {t['side']} Conf:{t['confidence']}% | Entry:{t['entry']} SL:{t['sl']} TP:{t['tp']}\n"
    await bot.send_message(chat_id=MY_CHAT_ID, text=msg)
    with open(REPORT_FILE, "w") as f:
        json.dump([], f)

def run_schedule(bot):
    schedule.every().day.at("00:00").do(lambda: threading.Thread(target=lambda: __import__('asyncio').run(send_24h_report(bot))).start())
    while True:
        schedule.run_pending()
        time.sleep(60)
# =================================

# ========== 4. SIRF 2 BEST INDICATOR - RSI + EMA 50 ==========
def get_num(pattern, text):
    m = re.search(pattern, text)
    return float(m.group(1)) if m else None

def calc_confidence(text, side):
    up = text.upper()
    score = 0
    max_score = 100
    details = []

    # --- 1. M5 M10 M15 - 40 Points ---
    tf_score = 0
    for tf in ["M5", "M10", "M15"]:
        if f"{tf}:" in up:
            snip = up.split(f"{tf}:")[1][:25]
            if side == "BUY" and ("BUY" in snip or "YES" in snip or "UP" in snip):
                tf_score += 1
                details.append(f"{tf} ✅")
            elif side == "SELL" and ("SELL" in snip or "DOWN" in snip):
                tf_score += 1
                details.append(f"{tf} ✅")
            else:
                details.append(f"{tf} ➖ NO")
    # 3 me se kitne match hue
    if tf_score == 3:
        score += 40
    elif tf_score == 2:
        score += 25
    elif tf_score == 1:
        score += 10

    # --- 2. RSI (14) - 35 Points - SAB SE BEST ---
    rsi = get_num(r"RSI[:\s]*([\d.]+)", up)
    if rsi is not None:
        if side == "BUY" and rsi < 35:
            score += 35
            details.append(f"RSI: {rsi} ✅ Oversold - BUY Strong")
        elif side == "SELL" and rsi > 65:
            score += 35
            details.append(f"RSI: {rsi} ✅ Overbought - SELL Strong")
        elif 40 <= rsi <= 60:
            score += 10
            details.append(f"RSI: {rsi} ➖ Neutral")
        else:
            details.append(f"RSI: {rsi} ❌ Ulta Hai")
    else:
        details.append(f"RSI: Nahi Mila ➖")
        max_score -= 35

    # --- 3. EMA 50 - 25 Points ---
    if "EMA" in up:
        if side == "BUY" and ("UPAR" in up or "ABOVE" in up or "UP" in up):
            score += 25
            details.append(f"EMA 50 ✅ Price Upar - Trend BUY")
        elif side == "SELL" and ("NEECHE" in up or "BELOW" in up or "DOWN" in up):
            score += 25
            details.append(f"EMA 50 ✅ Price Neeche - Trend SELL")
        else:
            details.append(f"EMA 50 ❌ Trend Ulta Hai")
    else:
        details.append(f"EMA 50: Nahi Mila ➖")
        max_score -= 25

    # --- Fake Breakout Filter ---
    if "FAKE" in up and "YES" in up:
        score -= 15
        details.append(f"⚠️ Fake Breakout Hai")

    if max_score <= 0:
        max_score = 1
    conf = int((score / max_score) * 100)
    conf = max(0, min(100, conf))
    if conf >= 80:
        label = "🔥 VERY STRONG - Trade Lo"
    elif conf >= 60:
        label = "✅ STRONG - Trade Lo"
    elif conf >= 45:
        label = "⚠️ MEDIUM - Soch Ke Lo"
    else:
        label = "❌ WEAK - Trade Mat Lo"
    return conf, label, details

def parse_signal(text):
    up = text.upper()
    if "FINAL:" not in up:
        return None
    side = None
    if "FINAL: BUY" in up or "FINAL:BUY" in up:
        side = "BUY"
    elif "FINAL: SELL" in up or "FINAL:SELL" in up:
        side = "SELL"
    else:
        return None
    entry = get_num(r"EXNESS:\s*([\d.]+)", up) or 0
    sup = get_num(r"SUP\s*([\d.]+)", up) or 0
    res = get_num(r"RES\s*([\d.]+)", up) or 0
    if side == "BUY":
        sl, tp = sup, res
    else:
        sl, tp = res, sup
    return {"side": side, "entry": entry, "sl": sl, "tp": tp}

async def on_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    parsed = parse_signal(text)
    if not parsed:
        return
    conf, label, details = calc_confidence(text, parsed["side"])
    detail_text = "\n".join(details)
    if conf < 45:
        await update.message.reply_text(f"❌ WEAK SIGNAL - SKIP\n\nSide: {parsed['side']} Entry: {parsed['entry']}\n🎯 Confidence: {conf}% - {label}\n\n{detail_text}")
        return
    save_trade("GOLD", parsed["side"], parsed["entry"], parsed["sl"], parsed["tp"], conf)
    msg = f"🚀 *AUTO TRADE LI GAYI*\n\nPair: GOLD\nSide: {parsed['side']}\nEntry: {parsed['entry']}\nSL: {parsed['sl']}\nTP: {parsed['tp']}\n\n🎯 *Confidence: {conf}% - {label}*\n\n📊 *INDICATORS:*\n{detail_text}"
    await update.message.reply_text(msg)

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Bot ON Hai! Sirf RSI + EMA 50 ON hai.")
async def report_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_24h_report(context.bot)

if __name__ == "__main__":
    keep_alive()
    print("Bot ON - RSI + EMA 50 Only...")
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("report", report_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_signal))
    threading.Thread(target=lambda: run_schedule(app.bot), daemon=True).start()
    app.run_polling()
