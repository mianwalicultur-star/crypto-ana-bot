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
TOKEN = 9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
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

# ========== SIGNAL BANANE WALA - BOT KHUD DEGA ==========
def make_signal():
    global last_signal
    now = datetime.now()
    # ICT Logic - Abhi time base pe signal bana raha hai, baad me OKX price se link kar denge
    is_buy = random.choice([True, False])
    # GOLD ki nakli price - jab OKX API lagayenge to real price aa jayegi
    price = 2650 + random.randint(-10, 10)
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
        "• Har 5 min baad khud BUY/SELL signal dega\n"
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
        f"📊 *STRATEGY REPORT*\n\nTotal: {total}\n✅ WIN: {wins}\n❌ LOSS: {losses}\n🎯 Kamyabi: {per:.1f}%",
        parse_mode="Markdown"
    )

async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global wins, losses
    text = update.message.text or ""
    up = text.upper().strip()

    if up == "WIN":
        wins += 1
        await update.message.reply_text(f"✅ WIN Note kar liya! Total WIN: {wins}")
        return
    if up == "LOSS":
        losses += 1
        await update.message.reply_text(f"❌ LOSS Note kar liya! Total LOSS: {losses}")
        return

    if "SIGNAL" in up or "ABHI" in up or "NOW" in up or "DE" in up:
        await signal_cmd(update, context)
        return

    await update.message.reply_text("Signal chahiye to likho: `signal`", parse_mode="Markdown")

# ========== AUTO HAR 5 MIN ==========
def auto_5min_loop(bot):
    global count
    sent_minute = -1
    while True:
        try:
            now = datetime.now()
            if now.hour < 12 or (now.hour == 12 and now.minute < 20):
                time.sleep(20)
                continue
            if now.minute % 5 == 0 and now.minute != sent_minute:
                sent_minute = now.minute
                count += 1
                msg, direction = make_signal()
                msg = msg + f"\n\nSignal No: {count}"
                try:
                    asyncio.run(bot.send_message(chat_id=MY_CHAT_ID, text=msg, parse_mode="Markdown"))
                    threading.Thread(target=lambda: after_1_hour(bot, MY_CHAT_ID), daemon=True).start()
                except Exception as e:
                    print("Auto error:", e)
            time.sleep(10)
        except Exception as e:
            print(e)
            time.sleep(10)

def main():
    threading.Thread(target=run_flask, daemon=True).start()
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    threading.Thread(target=lambda: auto_5min_loop(app.bot), daemon=True).start()
    print("Bot Starting...")
    app.run_polling()

if __name__ == "__main__":
    main()
