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

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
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
    c = "Exness: " + str(ex)
    d = "Faraq: " + str(round(abs(okx - ex), 2))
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
    if okx is not None:
        if ex is not None:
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
        m = "NAHI Romi! Nazar nahi aa rahi."
        await update.message.reply_text(m)
        return
    if market_open():
        m = "Market KHULI HAI"
    else:
        m = "Market BAND HAI"
    a = "Market Check:"
    b = "OKX: HAN dikh rahi hai"
    c = "Rate: " + str(okx)
    msg = a + NL + NL + m + NL + NL + b + NL + c
    await update.message.reply_text(msg)

async def signal(update, context):
    okx = get_gold()
    ex = get_gold()
    if okx is None or ex is None:
        await update.message.reply_text("Rate nahi mila")
        return
    faraq = abs(okx - ex)
    candle = get_okx_candle()
    if candle is None:
        clr = "Nahi mili"
    else:
        clr = candle[0]
    a = "SIGNAL CHECK"
    b = "OKX: " + str(okx)
    c = "Exness: " + str(ex)
    d = "Faraq: " + str(round(faraq, 2))
    e = "Last 5M Candle: " + str(clr)
    msg = a + NL + b + NL + c + NL + d + NL + NL + e
    await update.message.reply_text(msg)

async def auto_signal(context):
    okx = get_gold()
    ex = get_gold()
    if okx is None or ex is None:
        return
    faraq = abs(okx - ex)
    candle = get_okx_candle()
    if candle is None:
        clr = "Nahi mili"
        o = "0"
        c = "0"
    else:
        clr = candle[0]
        o = candle[1]
        c = candle[2]
    if clr == "GREEN":
        trade = "Ishara: BUY"
    else:
        trade = "Ishara: SELL"
    a = "5 MIN AUTO SIGNAL"
    b = "OKX: " + str(okx)
    c1 = "Exness: " + str(ex)
    d = "Faraq: " + str(round(faraq, 2))
    e = "Last 5M Candle: " + str(clr)
    f = "Open: " + str(o)
    g = "Close: " + str(c)
    h = trade
    msg = a + NL + b + NL + c1 + NL + d + NL + NL + e + NL + f + NL + g + NL + NL + h
    await context.bot.send_message(chat_id=CHAT_ID, text=msg)

if __name__ == "__main__":
    asyncio.set_event_loop(asyncio.new_event_loop())
    threading.Thread(target=run_flask, daemon=True).start()
    app2 = ApplicationBuilder().token(TOKEN).build()
    app2.add_handler(CommandHandler("start", start))
    app2.add_handler(CommandHandler("gold", gold))
    app2.add_handler(CommandHandler("test", test))
    app2.add_handler(CommandHandler("market", market_check))
    app2.add_handler(CommandHandler("signal", signal))
    app2.job_queue.run_repeating(auto_signal, interval=300, first=10)
    app2.run_polling()
