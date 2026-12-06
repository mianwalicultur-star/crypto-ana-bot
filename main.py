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
        return float
