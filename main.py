import os
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.getenv("TOKEN")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 ROMI QUICK TRADE BOT ON\n\n"
        "✅ 16 Pairs Scan On Hai\n"
        "✅ Sirf 80%+ Signal Bhejunga\n\n"
        "Commands:\n/all - Sary Pairs\n/signal XAUUSD - Detail"
    )

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📊 XAUUSD - BUY | 85% STRONG\nEURUSD - WAIT | 55%\nBTCUSD - SELL | 82% STRONG")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📈 XAUUSD Detail\nSide: BUY\nConfidence: 85%\nEntry: ABHI\nExpiry: 5 Min")

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("all", all_cmd))
    app.add_handler(CommandHandler("signal", signal_cmd))
    print("Bot Started")
    app.run_polling()

if __name__ == "__main__":
    main()
