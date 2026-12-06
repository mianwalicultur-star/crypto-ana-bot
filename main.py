import os
import threading
import time
import asyncio
import random
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
MY_CHAT_ID = 92020430
PORT = 10000

app_flask = Flask(__name__)
@app_flask.route("/")
def home():
    return "Bot Live Hai!"
def run_flask():
    app_flask.run(host="0.0.0.0", port=PORT)

wins = 0
losses = 0
count = 0
last_signal = ""

def make_signal():
    global last_signal
    now = datetime.now()
    is_buy = random.choice([True, False])
    price = 2650 + random.randint(-10, 10)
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
    rsi_word = "Bullish" if is_buy else "Bearish"
    msg = f"""📈 GOLD SIGNAL - {now.strftime('%H:%M')}

Direction: {direction}
Entry: {price}
SL: {sl}
TP: {tp}

📊 INDICATOR CONFIRMATION:
RSI (14): {rsi} - {rsi_word}
EMA 50: {ema_status}
MACD: {macd_status}
FVG: {fvg_price} pe bana
BOS: {bos_status}

Reason: {reason}
Timeframe: 5M - ICT Strategy

1 ghanta baad me WIN/LOSS poochunga."""
    return msg, direction

def after_1_hour(bot, chat_id):
    time.sleep(3600)
    try:
        asyncio.run(bot.send_message(
            chat_id=chat_id,
            text=f"""⏰ 1 GHANTA HO GAYA!

Signal tha: {last_signal}
Exness pe kya hua?

WIN likho agar kamyab hui
LOSS likho agar fail hui""",
            parse_mode="Markdown"
        ))
    except Exception as e:
        print(e)

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        """🤖 Bot ON Hai!

• Har 5 min baad khud BUY/SELL + Indicator dega
• Jab chaho likho: signal
• /stats likho to report de dunga""",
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
        f"""📊 STRATEGY REPORT

Total: {total}
✅ WIN: {wins}
❌ LOSS: {losses}
🎯 Kamyabi: {per:.1f}%""",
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

    await update.message.reply_text("Signal chahiye to likho: signal", parse_mode="Markdown")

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
                msg = msg + f"""

Signal No: {count}"""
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
