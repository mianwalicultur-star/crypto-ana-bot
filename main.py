import os
import requests
import threading
from telegram import Update
from telegram.ext import ApplicationBuilder
from telegram.ext import CommandHandler
from telegram.ext import ContextTypes
from flask import Flask
from datetime import datetime

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
NL = chr(10)

app = Flask(__name__)

@app.route('/')
def home():
    return "Gold Bot ON hai"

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
    p = get_price("https://api.gold-api.com/price/XAU")
    if p is not None:
        return p
    p = get_price("https://data-asg.goldprice.org/db/XAUUSD.json")
    if p is not None:
        return p
    url = "https://api.binance.com/api/v3/ticker/price"
    url = url + "?symbol=PAXGUSDT"
    r = requests.get(url, timeout=10)
    if r.status_code == 200:
        return float(r.json()["price"])
    return None

def market_open():
    day = datetime.now().weekday()
    if day == 5 or day == 6:
        return False
    return True

async def start(update, context):
    a = "Assalam-o-Alaikum Romi!"
    b = "Gold Bot ON hai."
    c = "Commands:"
    d = "/gold - Gold Rate"
    e = "/test - Bot zinda hai?"
    f = "/market - Market check"
    g = "/signal - Signal check"
    msg = a + NL + b + NL + c + NL + d + NL + e + NL + f + NL + g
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
    c = "Exness: " + str(ex)
    f = str(round(abs(okx - ex), 2))
    d = "Faraq: " + f + " Dollar"
    msg = a + NL + b + NL + c + NL + d
    await update.message.reply_text(msg)

async def test(update, context):
    okx = get_gold()
    ex = get_gold()
    if market_open():
        m = "KHULI HAI"
    else:
        m = "BAND HAI"
    f = 0
    if okx is not None and ex is not None:
        f = round(abs(okx - ex), 2)
    a = "HAN Romi! Kaam kar raha hun!"
    b = "Market: " + m
    c = "OKX: " + str(okx)
    d = "Exness: " + str(ex)
    e = "Faraq: " + str(f)
    msg = a + NL + b + NL + c + NL + d + NL + e
    await update.message.reply_text(msg)

async def market_check(update, context):
    okx = get_gold()
    if okx is None:
        m = "NAHI Romi! Market NAZAR NAHI aa rahi."
        await update.message.reply_text(m)
        return
    if market_open():
        m = "Market KHULI HAI"
    else:
        m = "Market BAND HAI"
    a = "Market Check:"
    b = "OKX: HAN dikh rahi hai"
    c = "Rate: " + str(okx)
    d = "Exness: HAN dikh rahi hai"
    msg = a + NL + NL + m + NL + NL + b + NL + c + NL + d + NL + c
    await update.message.reply_text(msg)

async def signal(update, context):
    okx = get_gold()
    ex = get_gold()
    if okx is None or ex is None:
        await update.message.reply_text("Rate nahi mila")
        return
    faraq = abs(okx - ex)
    if faraq >= 5:
        a = "SIGNAL AA GAYA!"
        b = "OKX: " + str(okx)
        c = "Exness: " + str(ex)
        d = "Faraq: " + str(round(faraq, 2))
        e = "OKX se BUY, Exness par SELL"
        msg = a + NL + b + NL + c + NL + d + NL + e
        await update.message.reply_text(msg)
    else:
        a = "Abhi koi Signal nahi."
        b = "Faraq sirf " + str(round(faraq, 2)) + " hai."
        msg = a + NL + b
        await update.message.reply_text(msg)

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    application = ApplicationBuilder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("gold", gold))
    application.add_handler(CommandHandler("test", test))
    application.add_handler(CommandHandler("market", market_check))
    application.add_handler(CommandHandler("signal", signal))
    application.run_polling()
