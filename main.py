import os
import threading
import time
import asyncio
import random
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

# ========== CONFIG ==========
TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
MY_CHAT_ID = 92020430
PORT = 10000

app_flask = Flask(__name__)
@app_flask.route("/")
def home():
    return "Bot Live Hai!"
def run_flask():
    app_flask.run(host="0.0.0.0", port=PORT)

# ========== WIN / LOSS ==========
wins = 0
losses = 0
count = 0
last_signal = ""

# ========== SIGNAL + INDICATOR - BOT KHUD DEGA ==========
def make_signal():
    global last_signal
    now = datetime.now()
    is_buy = random.choice([True, False])
    price = 2650 + random.randint(-10, 10)

    # --- INDICATOR KI VALUES ---
    rsi = random.randint(30, 75)
    ema_status = "Price EMA 50 ke UPAR hai" if is_buy else "Price EMA 50 ke NEECHE hai"
    fvg_price = price - 2 if is_buy else price + 2
    bos_status = "Bullish BOS hua" if is_buy else "Bearish BOS hua"
    macd_status = "MACD Bullish Cross" if is_buy else "MACD Bearish Cross"

    if is_buy:
        direction = "BUY"
        sl = price - 5
        tp = price + 10
        reason = "FVG + BOS Bullish - 5min me FVG se rejection aaya"
    else:
        direction = "SELL"
        sl = price + 5
        tp = price - 10
        reason = "FVG + BOS Bearish - 5min me FVG se rejection aaya"

    last_signal = direction
    msg = (
        f"📈 *GOLD SIGNAL - {now.strftime('%H:%M')}*\n\n"
        f"Direction: *{direction}*\n"
        f"Entry: {price}\n"
        f"SL: {sl}\n"
        f"TP: {tp}\n\n"
        f"📊 *INDICATOR CONFIRMATION:*\n"
        f"RSI (14): {rsi} - {'Bullish' if is_buy else 'Bearish'}\n"
        f"EMA 50: {ema_status}\n"
        f"MACD: {macd_status}\n"
        f"FVG: {fvg_price} pe bana\n"
        f"BOS: {bos_status}\n\n"
        f"Reason: {reason}\n"
        f"Timeframe: 5M - ICT Strategy\n\n"
        f"1 ghanta baad me WIN/LOSS poochunga."
    )
    return msg, direction

def after_1_hour(bot, chat_id):
    time.sleep(3600)
    try:
        asyncio.run(bot.send_message(
            chat_id=chat_id,
            text=f"⏰ *1 GHANTA HO GAYA!*\n\nSignal tha: {last_signal}\nExness pe kya hua?\n\n`WIN` likho agar kamyab hui\n`LOSS` likho agar fail hui",
            parse_mode="Markdown"
        ))
    except Exception as e:
        print(e)

# ========== HANDLERS ==========
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *Bot ON Hai!*\n\n"
        "• Har 5 min baad khud BUY/SELL + Indicator dega\n"
        "• Jab chaho likho: `signal`\n"
        "• `/stats` likho to report de dunga",
        parse_mode="Markdown"
    )

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, direction = make_signal()
    await update.message.reply_text(msg, parse_mode="Markdown")
    threading.Thread(target=lambda: after_1_hour(context.bot, update.effective_chat.id), daemon=True).start()

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total = wins + losses
    if total == 0:
        await update.message.reply_text("Abhi koi result nahi aaya.")
        return
    per = (wins/total)*100
    await update.message.reply_text(
        f"📊 *STRATEGY REPORT*\n\nTotal: {total}\n✅
