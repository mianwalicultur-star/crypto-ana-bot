import requests
import threading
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

def run_flask():
    app.run(host="0.0.0.0", port=10000)

def get_gold_price():
    headers = {"User-Agent": "Mozilla/5.0"}
    urls = [
        "https://api.gold-api.com/price/XAU",
        "https://data-asg.goldprice.org/db/XAUUSD.json",
        "https://api.metals.live/v1/spot",
    ]
    for url in urls:
        try:
            r = requests.get(url, headers=headers, timeout=8).json()
            if "price" in r:
                return float(r["price"])
            if "items" in r:
                return float(r["items"][0]["curr"])
            if "gold" in r:
                return float(r["gold"])
        except:
            continue
    try:
        r = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=PAXGUSDT", headers=headers, timeout=8).json()
        return float(r['price'])
    except:
        return None

def get_okx_price():
    return get_gold_price()

def get_exness_price():
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get("https://api.gold-api.com/price/XAU", headers=headers, timeout=8).json()
        return float(r['price'])
    except:
        return get_gold_price()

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
    await update.message.reply_text(f"HAN Romi! Main kaam kar raha hun!\nMarket: {market}\nOKX: {okx}\nExness: {ex}\nFaraq: {abs((okx
