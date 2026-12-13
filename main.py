import os
import logging
import requests
import threading
import time
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# Sirf BiQuote se - OTC wali - https://biquote.io/api/AUDUSD
# Aur kisi se nahi
PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Sirf BiQuote OTC"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def is_valid_price(pair, price):
    try:
        price = float(price)
        if pair.startswith("GBPUSD"):
            return 1.0 < price < 1.6
        if pair.startswith("EURUSD"):
            return 0.9 < price < 1.3
        if pair.startswith("USDJPY"):
            return 100 < price < 200
        if pair.startswith("AUDUSD"):
            return 0.4 < price < 0.9
        if pair.startswith("USDCAD"):
            return 1.2 < price < 1.6
        if pair.startswith("EURGBP"):
            return 0.7 < price < 0.95
        if pair.startswith("GBPJPY"):
            return 150 < price < 220
        if pair.startswith("EURJPY"):
            return 140 < price < 200
        if pair.startswith("AUDJPY"):
            return 80 < price < 120
        if pair.startswith("NZDUSD"):
            return 0.4 < price < 0.8
        if pair.startswith("USDCHF"):
            return 0.7 < price < 1.1
        if pair.startswith("BTCUSD"):
            return 50000 < price < 200000
        return True
    except:
        return False

def get_price_sirf_biquote(pair):
    # Sirf BiQuote se - https://biquote.io/api/AUDUSD
    # Aur kisi se nahi - Google bhi nahi, Pocket bhi nahi, Yahoo bhi nahi
    try:
        sym = pair.replace("_OTC", "")
        url = f"https://biquote.io/api/{sym}"
        print(f"Sirf BiQuote se dekh raha hun: {pair} -> {url}")
        r = requests.get(url, timeout=15)
        print(f"BiQuote {pair} -> {r.status_code} : {r.text[:500]}")
        if r.status_code != 200:
            return None
        data = r.json()
        price = None
        # BiQuote kabhi price, kabhi bid deta hai
        for k in ["price", "bid", "close", "last", "ask"]:
            if k in data and data[k]:
                try:
                    price = float(data[k])
                    break
                except:
                    continue
        if not price and "data" in data and isinstance(data["data"], dict):
            d = data["data"]
            for k in ["price", "bid", "close", "last"]:
                if k in d and d[k]:
                    price = float(d[k])
                    break
        if price and is_valid_price(pair, price):
            print(f"BiQuote se OTC Mili: {pair} = {price}")
            return price
        else:
            print(f"BiQuote se galat / nahi mili: {pair} = {price}")
            return None
    except Exception as e:
        print(f"BiQuote Error {pair}: {e}")
        return None

def get_all_biquote():
    prices = {}
    for pair in PAIRS:
        p = get_price_sirf_biquote(pair)
        if p:
            prices[pair] = p
        time.sleep(0.3)
    return prices

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Sirf BiQuote se OTC\n\n"
    msg += "Link: https://biquote.io/api/AUDUSD\n"
    msg += "Sirf Yahi Se - Aur Kisi Se Nahi\n\n"
    msg += "Price: /price AUDUSD_OTC\nSab ki Price: /allprice\nSignal: /signal AUDUSD_OTC\nSab ka Signal: /allsignal\nList: /otc\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Sirf BiQuote se OTC Wale:\n\n"
    for p in PAIRS:
        msg += p + "\n"
    msg += "\nLink: https://biquote.io/api/AUDUSD\n/allprice - Sab ek bar me"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki OTC Price Sirf BiQuote se dekh raha hun...\nhttps://biquote.io/api/AUDUSD")
    price = get_price_sirf_biquote(pair)
    if price:
        await update.message.reply_text(f"{pair}\nOTC Price: {price}\nSource: Sirf BiQuote - https://biquote.io/api/{pair.replace('_OTC','')}\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} BiQuote se nahi mili.")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ki Price Sirf BiQuote se le raha hun - Ek bar me sab...")
    prices = get_all_biquote()
    msg = "Sab OTC Prices - Sirf BiQuote Se - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]}\n"
        else:
            msg += f"{pair} : BiQuote se Nahi Mili\n"
    msg += "\nLink: https://biquote.io/api/AUDUSD\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal Sirf BiQuote se dekh raha hun...")
    p1 = get_price_sirf_biquote(pair)
    if not p1:
        await update.message.reply_text(f"{pair} BiQuote se nahi mila.")
        return
    time.sleep(2)
    p2 = get_price_sirf_biquote(pair)
    if not p2:
        await update.message.reply_text(f"{pair}\nPrice: {p1}\nAbhi koi signal nahi.")
        return
    sig = "BUY - Upar" if p2 > p1 else "SELL - Neeche" if p2 < p1 else "WAIT"
    await update.message.reply_text(f"{pair}\nPehle: {p1}\nAbhi: {p2}\nSignal: {sig}\nSource: Sirf BiQuote")

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ka Signal Sirf BiQuote se dekh raha hun - Ek bar me sab...")
    p1 = get_all_biquote()
    time.sleep(2)
    p2 = get_all_biquote()
    msg = "Sab OTC Signals - Sirf BiQuote Se - Ek Bar Me:\n\n"
    for pair in PAIRS:
        a = p1.get(pair)
        b = p2.get(pair)
        if a and b:
            sig = "BUY - Upar" if b > a else "SELL - Neeche" if b < a else "WAIT"
            msg += f"{pair} : {b} - {sig}\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    msg += "\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    if text not in PAIRS:
        return
    price = get_price_sirf_biquote(text)
    if price:
        await update.message.reply_text(f"{text}\nOTC Price: {price}\nSource: Sirf BiQuote")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Sirf BiQuote OTC")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
