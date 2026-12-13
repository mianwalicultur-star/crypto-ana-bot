import os
import logging
import requests
import threading
import time
import re
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# Google Finance se OTC - Google wali ko hi OTC manenge
PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Google Finance se OTC"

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
            return 0.5 < price < 0.9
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
            return 0.5 < price < 0.8
        if pair.startswith("USDCHF"):
            return 0.7 < price < 1.1
        if pair.startswith("BTCUSD"):
            return 50000 < price < 200000
        return True
    except:
        return False

def get_otc_from_google(pair):
    # Google Finance se OTC - https://www.google.com/finance/quote/AUD-USD
    try:
        base = pair[:3]
        quote = pair[3:6]
        if pair.startswith("BTC"):
            sym = "BTC-USD"
            link = "https://www.google.com/finance/quote/BTC-USD"
        else:
            sym = f"{base}-{quote}"
            link = f"https://www.google.com/finance/quote/{sym}"
        print(f"Google Finance se OTC dekh raha hun: {pair} -> {link}")
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        r = requests.get(link, headers=headers, timeout=15)
        print(f"Google {pair} -> {r.status_code}")
        # Google me price is tarah hoti hai: data-last-price="0.65420"
        m = re.search(r'data-last-price="([\d\.]+)"', r.text)
        if m:
            price = float(m.group(1))
            if is_valid_price(pair, price):
                print(f"Google se OTC Mili: {pair} = {price}")
                return price
            else:
                print(f"Google se galat price ignore: {price}")
        # Doosra tarika
        m2 = re.search(r'"price":\s*([\d\.]+)', r.text)
        if m2:
            price = float(m2.group(1))
            if is_valid_price(pair, price):
                return price
        return None
    except Exception as e:
        print(f"Google OTC Error {pair}: {e}")
        return None

def get_all_google_otc():
    prices = {}
    for pair in PAIRS:
        p = get_otc_from_google(pair)
        if p:
            prices[pair] = p
        time.sleep(0.3)
    return prices

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Google Finance se OTC\n\n"
    msg += "Google Finance wali ko hi OTC man kar dega.\nLink: https://www.google.com/finance/quote/AUD-USD\n\n"
    msg += "Price: /price AUDUSD_OTC\nSab ki Price: /allprice\nSignal: /signal AUDUSD_OTC\nSab ka Signal: /allsignal\nList: /otc\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Google Finance se OTC Wale:\n\n"
    for p in PAIRS:
        msg += p + "\n"
    msg += "\n/allprice - Sab ek bar me"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki OTC Price Google Finance se dekh raha hun...")
    price = get_otc_from_google(pair)
    if price:
        await update.message.reply_text(f"{pair}\nOTC Price: {price}\nSource: Google Finance se OTC - https://www.google.com/finance/quote/AUD-USD\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} Google Finance se nahi mili.")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ki Price Google Finance se le raha hun - Ek bar me sab...")
    prices = get_all_google_otc()
    msg = "Sab OTC Prices - Google Finance Se - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]}\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    msg += "\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal Google Finance se OTC dekh raha hun...")
    p1 = get_otc_from_google(pair)
    if not p1:
        await update.message.reply_text(f"{pair} nahi mila.")
        return
    time.sleep(2)
    p2 = get_otc_from_google(pair)
    if not p2:
        await update.message.reply_text(f"{pair}\nPrice: {p1}\nAbhi koi signal nahi.")
        return
    sig = "BUY - Upar" if p2 > p1 else "SELL - Neeche" if p2 < p1 else "WAIT"
    await update.message.reply_text(f"{pair}\nPehle: {p1}\nAbhi: {p2}\nSignal: {sig}\nSource: Google Finance se OTC")

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ka Signal Google Finance se dekh raha hun - Ek bar me sab...")
    p1 = get_all_google_otc()
    time.sleep(2)
    p2 = get_all_google_otc()
    msg = "Sab OTC Signals - Google Finance Se - Ek Bar Me:\n\n"
    for pair in PAIRS:
        a = p1.get(pair)
        b = p2.get(pair)
        if a and b:
            sig = "BUY - Upar" if b > a else "SELL - Neeche" if b < a else "WAIT"
            msg += f"{pair} : {b} - {sig}\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    price = get_otc_from_google(text)
    if price:
        await update.message.reply_text(f"{text}\nOTC Price: {price}\nSource: Google Finance se OTC")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Google Finance se OTC")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
