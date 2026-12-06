import os
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TOKEN = os.environ.get("BOT_TOKEN")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Assalam-o-Alaikum Romi! Bot ON hai. /price BTC likho.")

async def price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        coin = context.args[0].upper() if context.args else "BTC"
        symbol = coin + "USDT"
        r = requests.get(f"https://api.binance.com/api/v3/ticker/price?symbol={symbol}", timeout=10)
        data = r.json()
        await update.message.reply_text(f"{coin} Price: ${float(data['price']):,.2f}")
    except:
        await update.message.reply_text("Coin nahi mila. Misal: /price BTC")

app = ApplicationBuilder().token(TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("price", price))
app.run_polling()
