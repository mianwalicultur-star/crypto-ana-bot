import os
import asyncio
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = os.environ.get("BOT_TOKEN")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Gold Bot ON hai Romi\nMujhe Exness Price bhejo, jaise: 3799.80")

async def handle_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        exness = float(update.message.text.strip())
        await update.message.reply_text(f"Exness: {exness}\nPrice mil gayi, ab OKX se compare karke signal bana raha hun...")
    except:
        await update.message.reply_text("Sirf Price bhejo, jaise: 3799.80")

async def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_price))
    await app.run_polling()

if __name__ == "__main__":
    asyncio.run(main())
