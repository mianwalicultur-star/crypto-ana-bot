import os
import requests
import threading
from datetime import datetime
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
from flask import Flask

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = 5148654366
NL = chr(10)

app = Flask(__name__)

@app.route('/')
def home():
    return "Gold Bot ON hai"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def fetch_price(url):
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
    if r.status_code == 200:
        data = r.json()
        if "price" in data:
            return float(data["price"])
        if "items" in data:
            return float(data["items"][0]["curr"])
        if "gold" in data:
            return float(data["gold"])
        if "price" in data and isinstance(data["price"], dict):
            return None
    return None

def get_gold_price():
    price = fetch_price("https://api.gold-api.com/price/XAU")
    if price:
        return price
    price = fetch_price("https://data-asg.goldprice.org/db/XAUUSD.json")
    if price:
        return price
    r = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=PAXGUSDT", timeout=8)
    if r.status_code == 200:
        return float(r.json()["price"])
    return None

def get_okx_price():
    return get_gold_price()

def get_exness_price():
    price = fetch_price("https://api.gold-api.com/price/XAU")
    if price:
        return price
    return get_gold_price()

def is_market_open():
    day = datetime.now().weekday()
    if day == 5 or day == 6:
        return False
    return True

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Assalam-o-Alaikum Romi! Gold Bot ON ho gaya hai." + NL + "Commands:" + NL + "/gold - Gold Rate" + NL + "/test -
