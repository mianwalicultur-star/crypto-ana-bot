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

# Sab se Close Pocket Option wali - BiQuote se
# Pocket ke sab se kareeb yehi hai - Real nahi
PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Pocket ke Sab se Close Wali"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_pocket_close_price(pair):
    # Pocket ke sab se Close wali - BiQuote MT5 Feed se
    # https://biquote.io/api/AUDUSD - Pocket ke sab se kareeb
    try:
        sym = pair.replace("_OTC", "")
        url = f"https://biquote.io/api/{sym}"
        print(f"Pocket ke sab se Close dekh raha hun: {pair} -> {url}")
        r = requests.get(url, timeout=15)
        print(f"Pocket Close {pair} -> {r.status_code} : {r.text[:400]}")
        data = r.json()
        price = None
        for k in ["price", "bid", "close", "last", "ask"]:
            if k in data and data[k]:
                price = float(data[k])
                break
        if not price and "data" in data and isinstance(data["data"], dict):
            for k in ["price", "bid", "close"]:
                if k in data["data"] and data["data"][k]:
                    price = float(data["data"][k])
                    break
        if price:
            print(f"Pocket Close Mili: {pair} = {price}")
            return price
    except Exception as e:
        print(f"Pocket Close Error: {e}")
    return None

def get_all_pocket_close():
    prices = {}
    for pair in PAIRS:
        p = get_pocket_close_price(pair)
        if p:
            prices[pair] = p
        time.sleep(0.3)
    return prices

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Pocket ke Sab se Close Wali\n\n"
    msg += "Pocket Option ke sab se kareeb wali Price.\nReal wali nahi.\nLink: https://biquote.io/api/AUDUSD\n\n"
    msg += "Price: /price AUDUSD_OTC\nSab ki Price: /allprice\nSignal: /signal AUDUSD_OTC\nSab ka Signal: /allsignal\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki Pocket ke sab se Close wali dekh raha hun...")
    price = get_pocket_close_price(pair)
    if price:
        await update.message.reply_text(f"{pair}\nPocket ke Sab se Close Price: {price}\nSource: Pocket ke Sab se Close - BiQuote MT5 Feed - Real Nahi\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} Pocket Close se nahi mili.")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab ki Pocket ke sab se Close wali le raha hun - Ek bar me sab...")
    prices = get_all_pocket_close()
    msg = "Sab Pocket ke Sab se Close Prices - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]}\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    msg += "\nPocket ke sab se kareeb wali. Trade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal Pocket Close se dekh raha hun...")
    p1 = get_pocket_close_price(pair)
    if not p1:
        await update.message.reply_text(f"{pair} nahi mila.")
        return
    time.sleep(2)
    p2 = get_pocket_close_price(pair)
    if not p2:
        await update.message.reply_text(f"{pair}\nPrice: {p1}\nAbhi koi signal nahi.")
        return
    sig = "BUY - Upar" if p2 > p1 else "SELL - Neeche" if p2 < p1 else "WAIT"
    await update.message.reply_text(f"{pair}\nPehle: {p1}\nAbhi: {p2}\nSignal: {sig}\nSource: Pocket ke Sab se Close")

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab ka Signal Pocket Close se dekh raha hun - Ek bar me sab...")
    p1 = get_all_pocket_close()
    time.sleep(2)
    p2 = get_all_pocket_close()
    msg = "Sab Pocket Close Signals - Ek Bar Me:\n\n"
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
    price = get_pocket_close_price(text)
    if price:
        await update.message.reply_text(f"{text}\nPocket Close Price: {price}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Pocket ke Sab se Close Wali")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
