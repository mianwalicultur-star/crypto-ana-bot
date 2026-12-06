import requests
import threading
import time
from datetime import datetime
import telebot
from flask import Flask

# --- YAHAN APNA TOKEN DALO ---
TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = "5148654366"

bot = telebot.TeleBot(TOKEN)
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

@bot.message_handler(commands=['start'])
def start(msg):
    bot.reply_to(msg, "Assalam-o-Alaikum Romi! Gold Bot ON ho gaya hai.\nCommands:\n/gold - Gold Rate\n/test - Bot zinda hai?\n/market - Market nazar aa rahi hai?\n/signal - Signal check karo")

@bot.message_handler(commands=['gold'])
def gold(msg):
    okx = get_okx_price()
    ex = get_exness_price()
    if okx and ex:
        bot.reply_to(msg, f"Gold Rate:\nOKX: {okx}\nExness: {ex}\nFaraq: {abs(okx-ex):.2f} Dollar")
    else:
        bot.reply_to(msg, "Rate nahi mil raha, 1 minute baad dobara /gold likho")

@bot.message_handler(commands=['test'])
def test(msg):
    okx = get_okx_price()
    ex = get_exness_price()
    market = "KHULI HAI" if is_market_open() else "BAND HAI - Aaj Saturday/Sunday hai"
    bot.reply_to(msg, f"HAN Romi! Main kaam kar raha hun!\nMarket: {market}\nOKX: {okx}\nExness: {ex}\nFaraq: {abs((okx or 0)-(ex or 0)):.2f}")

@bot.message_handler(commands=['market'])
def market_check(msg):
    okx = get_okx_price()
    ex = get_exness_price()

    if okx is None and ex is None:
        bot.reply_to(msg, "NAHI Romi! Mujhe market NAZAR NAHI aa rahi.\nInternet ya API ka masla hai.")
        return

    if okx is None:
        okx_text = "NAHI dikh rahi"
    else:
        okx_text = f"HAN dikh rahi hai - Rate: {okx}"

    if ex is None:
        ex_text = "NAHI dikh rahi"
    else:
        ex_text = f
