import os
import threading
import time
import asyncio
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

# ========== CONFIG ==========
TOKEN = os.environ.get("BOT_TOKEN", "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA")
MY_CHAT_ID = int(os.environ.get("CHAT_ID", "92020430"))
PORT = int(os.environ.get("PORT", "10000"))

app_flask = Flask(__name__)
@app_flask.route("/")
def home():
    return "Bot Live Hai!"
def run_flask():
    app_flask.run(host="0.0.0.0", port=PORT)

# ========== WIN / LOSS COUNT ==========
history = []
wins = 0
losses = 0
count = 0

# ========== ICT CHECK ==========
def ict_check(text):
    text = text.upper()
    if "BUY" in text:
        return "✅ *ICT CHECK: BUY*\n\nFVG + BOS check karo.\nAgar 5min me FVG se rejection aaye to Trade lo, warna NO TRADE."
    if "SELL" in text:
        return "✅ *ICT CHECK: SELL*\n\nFVG + BOS check karo.\nAgar 5min me FVG se rejection aaye to Trade lo, warna NO TRADE."
    return "📩 Signal mil gaya. BUY ya SELL likh ke bhejo."

# ========== HANDLERS ==========
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *Bot ON Hai!*\n\n"
        "• Har 5 min baad khud signal dega - 12:20 se\n"
        "• Jab chaho likho: `signal` / `abhi`\n"
        "• Signal bhejo, me ICT check kar dunga\n"
        "• 1 ghanta baad WIN/LOSS poochunga\n"
        "• `/stats` likho to report de dunga",
        parse_mode="Markdown"
    )

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    msg = f"⏰ *SIGNAL TIME - {now.strftime('%H:%M')}*\n\nPair: GOLD\nTime: {now.strftime('%H:%M')}\n\nApna signal bhejo, me ICT check kar ke bata dunga - Trade ya NO TRADE."
    await update.message.reply_text(msg, parse_mode="Markdown")

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total = wins + losses
    if total == 0:
        await update.message.reply_text("Abhi koi result nahi aaya. Pehle koi signal ka WIN ya LOSS bhejo.")
        return
    per = (wins/total)*100
    await update.message.reply_text(
        f"📊 *STRATEGY REPORT - OKX Price Pe*\n\n"
        f"Total Signals: {total}\n"
        f"✅ WIN: {wins}\n"
        f"❌ LOSS: {losses}\n"
        f"🎯 Kamyabi: {per:.1f}%\n\n"
        f"Ye akeli strategy ki kamyabi hai Exness pe 1 ghante baad.",
        parse_mode="Markdown"
    )

def after_1_hour(bot, chat_id, signal_text):
    time.sleep(3600) # 1 ghanta wait
    try:
        asyncio.run(bot.send_message(
            chat_id=chat_id,
            text=f"⏰ *1 GHANTA HO GAYA!*\n\nSignal tha: {signal_text}\nExness pe kya hua?\n\n`WIN` likho agar kamyab hui\n`LOSS` likho agar fail hui",
            parse_mode="Markdown"
        ))
    except Exception as e:
        print("1hour error:", e)

async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global wins, losses
    text = update.message.text or ""
    up = text.upper().strip()
    now = datetime.now()

    # WIN / LOSS count karo
    if up == "WIN":
        wins += 1
        await update.message.reply_text(f"✅ WIN Note kar liya! Total WIN: {wins}")
        return
    if up == "LOSS":
        losses += 1
        await update.message.reply_text(f"❌ LOSS Note kar liya! Total LOSS: {losses}")
        return

    # Jab pocho to usi waqt de do
    if "SIGNAL" in up or "ABHI" in up or "NOW" in up:
        await signal_cmd(update, context)
        return

    # BUY / SELL signal aaya to save karo + 1 ghanta baad poocho
    if "BUY" in up or "SELL" in up:
        history.append({"time": now.strftime('%H:%M'), "signal": up[:30], "result": "PENDING"})
        result = ict_check(text)
        await update.message.reply_text(result + f"\n\n📌 *Save ho gaya - {now.strftime('%H:%M')}*\n1 ghanta baad me WIN/LOSS poochunga.", parse_mode="Markdown")
        threading.Thread(target=lambda: after_1_hour(context.bot, update.effective_chat.id, up[:30]), daemon=True).start()
        return

    await update.message.reply_text("Likh: `signal` ya apna BUY/SELL signal bhejo.", parse_mode="Markdown")

# ========== AUTO HAR 5 MIN BAAD - 12:20 SE ==========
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
                msg = (
                    f"⏰ *SIGNAL TIME - {now.strftime('%H:%M')}*\n\n"
                    f"Signal No: {count}\n"
                    f"Pair: GOLD\n"
                    f"Time: {now.strftime('%H:%M')}\n\n"
                    f"Apna signal bhejo, me ICT check kar ke bata dunga - Trade ya NO TRADE."
                )
                try:
                    asyncio.run(bot.send_message(chat_id=MY_CHAT_ID, text=msg, parse_mode="Markdown"))
                except Exception as e:
                    print("Auto send error:", e)
            time.sleep(10)
        except Exception as e:
            print("Loop error:", e)
            time.sleep(10)

def run_24h_loop(bot):
    while True:
        time.sleep(3600)
        print("Bot alive:", datetime.now())

# ========== MAIN ==========
def main():
    threading.Thread(target=run_flask, daemon=True).start()
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    threading.Thread(target=lambda: auto_5min_loop(app.bot), daemon=True).start()
    threading.Thread(target=lambda: run_24h_loop(app.bot), daemon=True).start()
    print("Bot Starting...")
    app.run_polling()

if __name__ == "__main__":
    main()
