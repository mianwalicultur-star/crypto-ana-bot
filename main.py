import requests
import threading
import time
from datetime import datetime
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
from flask import Flask

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = 5148654366

app = Flask(__name__)

@app.route('/')
def home():
    return "Gold Bot ON hai"

def get_okx_price():
    try:
        url = "https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT"
        r = requests.get(url, timeout=10).json()
        return float(r['data'][0]['last'])
    except:
        return None

def get_exness_price():
    try:
        url = "https://data-asg.goldprice.org/db/XAUUSD.json"
        r = requests.get(url, timeout=10).json()
        return float(r['items'][0]['curr'])
    except:
        return None

def is_market_open():
    day = datetime.now().weekday()
    if day == 5 or day == 6:
        return False
    return True

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Assalam-o-Alaikum Romi! Gold Bot ON ho gaya hai.\nCommands:\n/gold - Gold Rate\n/test - Bot zinda hai?\n/market - Market nazar aa rahi hai?\n/signal - Signal check karo")

async def gold(update: Update, context: ContextTypes.DEFAULT_TYPE):
    okx = get_okx_price()
    ex = get_exness_price()
    if okx and ex:
        await update.message.reply_text(f"Gold Rate:\nOKX: {okx}\nExness: {ex}\nFaraq: {abs(okx-ex):.2f} Dollar")
    else:
        await update.message.reply_text("Rate nahi mil raha, 1 minute baad dobara /gold likho")

async def test(update: Update, context: ContextTypes.DEFAULT_TYPE):
    okx = get_okx_price()
    ex = get_exness_price()
    market = "KHULI HAI" if is_market_open() else "BAND HAI - Aaj Saturday/Sunday hai"
    await update.message.reply_text(f"HAN Romi! Main kaam kar raha hun!\nMarket: {market}\nOKX: {okx}\nExness: {ex}\nFaraq: {abs((okx or 0)-(ex or 0)):.2f}")

async def market_check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    okx = get_okx_price()
    ex = get_exness_price()
    if okx is None and ex is None:
        await update.message.reply_text("NAHI Romi! Mujhe market NAZAR NAHI aa rahi.")
        return
    okx_text = "NAHI dikh rahi" if okx is None else f"HAN dikh rahi hai - Rate: {okx}"
    ex_text = "NAHI dikh rahi" if ex is None else f"HAN dikh rahi hai - Rate: {ex}"
    market_status = "Market KHULI HAI" if is_market_open() else "Market BAND HAI - Aaj Saturday / Sunday hai"
    await update.message.reply_text(f"Market Check:\n\n{market_status}\n\nOKX: {okx_text}\nExness: {ex_text}")

async def signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    okx = get_okx_price()
    ex = get_exness_price()
    if not okx or not ex:
        await update.message.reply_text("Rate nahi mila")
        return
    faraq = abs(okx - ex)
    if faraq >= 5:
        await update.message.reply_text(f"SIGNAL AA GAYA!\nOKX: {okx}\nExness: {ex}\nFaraq: {faraq:.2f}\nOKX se BUY, Exness par SELL ka socho")
    else:
        await update.message.reply_text(f"Abhi koi Signal nahi.\nFaraq sirf {faraq:.2f} hai. 5 se zyada hone par signal dunga.")

def run_bot():
    application = ApplicationBuilder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("gold", gold))
    application.add_handler(CommandHandler("test", test))
    application.add_handler(CommandHandler("market", market_check))
    application.add_handler(CommandHandler("signal", signal))
    application.run_polling()

threading.Thread(target=run_bot, daemon=True).start()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
