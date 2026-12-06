import os
import asyncio
import requests
import threading
from telegram import Update
from telegram.ext import ApplicationBuilder
from telegram.ext import CommandHandler
from telegram.ext import ContextTypes
from flask import Flask
from datetime import datetime

TOKEN = "Flask
requests
pyTelegramBotAPI9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = 5148654366
NL = chr(10)

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot ON hai"

def run_flask():
    p = os.environ.get("PORT", 10000)
    port = int(p)
    app.run(host="0.0.0.0", port=port)

def get_price(url):
    r = requests.get(url, timeout=10)
    if r.status_code != 200:
        return None
    d = r.json()
    if "price" in d:
        return float(d["price"])
    if "items" in d:
        return float(d["items"][0]["curr"])
    return None

def get_gold():
    u1 = "https://api.gold-api.com/price/XAU"
    p = get_price(u1)
    if p is not None:
        return p
    u2 = "https://data-asg.goldprice.org/db/XAUUSD.json"
    p = get_price(u2)
    if p is not None:
        return p
    u3 = "https://api.binance.com/api/v3/ticker/price"
    u3 = u3 + "?symbol=PAXGUSDT"
    r = requests.get(u3, timeout=10)
    if r.status_code == 200:
        return float(r.json()["price"])
    return None

def get_okx_candle():
    url = "https://www.okx.com/api/v5/market/candles"
    url = url + "?instId=XAU-USDT&bar=5m&limit=3"
    r = requests.get(url, timeout=10)
    if r.status_code != 200:
        return None
    d = r.json()
    if "data" not in d:
        return None
    rows = d["data"]
    if len(rows) < 2:
        return None
    last = rows[1]
    o = float(last[1])
    c = float(last[4])
    if c > o:
        clr = "GREEN"
    else:
        clr = "RED"
    return clr, o, c

def market_open():
    day = datetime.now().weekday()
    if day == 5 or day == 6:
        return False
    return True

async def start(update, context):
    a = "Assalam-o-Alaikum Romi!"
    b = "Gold Bot ON ho gaya hai."
    c = "Auto Signal ON hai."
    d = "Har 5 min baad check karunga."
    msg = a + NL + b + NL + c + NL + d
    await update.message.reply_text(msg)

async def gold(update, context):
    okx = get_gold()
    ex = get_gold()
    if okx is None or ex is None:
        m = "Rate nahi mil raha."
        await update.message.reply_text(m)
        return
    a = "Gold Rate:"
    b = "OKX: " + str(okx)
    c = "Exness:
