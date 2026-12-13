import os
import logging
import requests
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# OTC Market wale - Frankfurter nahi, Live wale se
OTC_PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running - Live OTC Frankfurter Se"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_all_live_prices():
    # Ek hi bar me sab ki Live Price le lo - taake 1.2957 atak na jaye
    # Frankfurter Daily hai, isliye Live wali jagah se le raha hun
    prices = {}
    try:
        # 1. Sab Forex ki Live Price ek hi request me - OpenER Live
        r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=20)
        print(f"Live Prices -> {r.status_code}")
        data = r.json()
        rates = data.get("rates", {})
        # USD se sab banao - Jo hai wahi do, 1.257 nahi bolna
        # USD -> GBP ka ulta karke GBPUSD banao
        if "GBP" in rates:
            prices["GBPUSD_OTC"] = round(1 / rates["GBP"], 5)
        if "EUR" in rates:
            prices["EURUSD_OTC"] = round(1 / rates["EUR"], 5)
        if "JPY" in rates:
            prices["USDJPY_OTC"] = round(rates["JPY"], 3)
        if "AUD" in rates:
            prices["AUDUSD_OTC"] = round(1 / rates["AUD"], 5)
        if "CAD" in rates:
            prices["USDCAD_OTC"] = round(rates["CAD"], 5)
        if "CHF" in rates:
            prices["USDCHF_OTC"] = round(rates["CHF"], 5)
        if "NZD" in rates:
            prices["NZDUSD_OTC"] = round(1 / rates["NZD"], 5)
        # Cross banao - Jo hai wahi
        if "GBPUSD_OTC" in prices and "EURUSD_OTC" in prices:
            prices["EURGBP_OTC"] = round(prices["EURUSD_OTC"] / prices["GBPUSD_OTC"], 5)
        if "GBPUSD_OTC" in prices and "USDJPY_OTC" in prices:
            prices["GBPJPY_OTC"] = round(prices["GBPUSD_OTC"] * prices["USDJPY_OTC"], 3)
        if "EURUSD_OTC" in prices and "USDJPY_OTC" in prices:
            prices["EURJPY_OTC"] = round(prices["EURUSD_OTC"] * prices["USDJPY_OTC"], 3)
        if "AUDUSD_OTC" in prices and "USDJPY_OTC" in prices:
            prices["AUDJPY_OTC"] = round(prices["AUDUSD_OTC"] * prices["USDJPY_OTC"], 3)
        print(f"Live Prices mili: {prices}")
    except Exception as e:
        print(f"Live Prices Error: {e}")
    try:
        # BTC ki Live Price - Binance se - Bilkul Live
        r2 = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=15)
        prices["BTCUSD_OTC"] = round(float(r2.json().get("price")), 2)
        print(f"BTC Live: {prices['BTCUSD_OTC']}")
    except Exception as e:
        print(f"BTC Error: {e}")
    return prices

def get_signal_from_price(old, new):
    if new > old:
        return "BUY - Upar"
    elif new < old:
        return "SELL - Neeche"
    else:
        return "WAIT"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - OTC Market Live, Frankfurter Se Nahi Atkega\n\n"
    msg += "Ek bar puchne par sab ki Price aur Signal\n\n"
    msg += "Sab ki Price: /allprice\nSab ka Signal: /allsignal\nEk ki Price: /price GBPUSD_OTC\nEk ka Signal: /signal GBPUSD_OTC\nList: /otc\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "OTC Market - Live Wale:\n\n"
    for p in OTC_PAIRS:
        msg += p + "\n"
    msg += "\n/allprice - Sab ki Price ek bar me\n/allsignal - Sab ka Signal ek bar me"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki Live OTC Price dekh raha hun - Jo hai wahi dunga...")
    prices = get_all_live_prices()
    price = prices.get(pair)
    if price:
        await update.message.reply_text(f"{pair}\nOTC Market Live Price: {price}\nSource: Live - Frankfurter Daily Nahi\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} nahi mila.")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC Pairs ki Live Price le raha hun - Ek bar me sab bhej raha hun, thora wait karo...")
    prices = get_all_live_prices()
    msg = "Sab OTC Market Live Prices - Ek Bar Me:\n\n"
    for pair in OTC_PAIRS:
        price = prices.get(pair)
        if price:
            msg += f"{pair} : {price}\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    msg += "\nYe wahi hai jo abhi chal rahi hai. Trade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka Live Signal dekh raha hun...")
    prices1 = get_all_live_prices()
    import time
    time.sleep(2)
    prices2 = get_all_live_prices()
    p1 = prices1.get(pair)
    p2 = prices2.get(pair)
    if p1 and p2:
        sig = get_signal_from_price(p1, p2)
        await update.message.reply_text(f"{pair}\nPehle: {p1}\nAbhi: {p2}\nSignal: {sig}\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} nahi mila.")

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC Pairs ka Live Signal dekh raha hun - Ek bar me sab bhej raha hun...")
    prices1 = get_all_live_prices()
    import time
    time.sleep(2)
    prices2 = get_all_live_prices()
    msg = "Sab OTC Market Live Signals - Ek Bar Me:\n\n"
    for pair in OTC_PAIRS:
        p1 = prices1.get(pair)
        p2 = prices2.get(pair)
        if p1 and p2:
            sig = get_signal_from_price(p1, p2)
            msg += f"{pair} : {p2} - {sig}\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    msg += "\nJo hai wahi diya hai. Trade tum khud karo."
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    prices = get_all_live_prices()
    price = prices.get(text)
    if price:
        await update.message.reply_text(f"{text}\nOTC Market Live Price: {price}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Live OTC")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
