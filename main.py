import os
import logging
import requests
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# Yahoo nahi - Kisi aur jagah se - Free Real Price
PAIRS = ["GBPUSD", "EURUSD", "USDJPY", "AUDUSD", "BTCUSD"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running - Yahoo Nahi, Kisi Aur Se"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_price_other(pair):
    # Yahoo nahi - Kisi aur Free jagah se - Google wali hi Price
    try:
        base = pair[:3]
        quote = pair[3:6]
        print(f"Kisi aur jagah se dekh raha hun: {pair}")
        if pair == "BTCUSD":
            # BTC ke liye Binance - Free, Yahoo nahi
            r = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=15)
            print(f"Binance BTC -> {r.status_code} : {r.text[:300]}")
            return float(r.json().get("price"))
        # Pehli jagah - Frankfurter - European Central Bank wali Price - Free
        try:
            r = requests.get(f"https://api.frankfurter.app/latest?from={base}&to={quote}", timeout=15)
            print(f"Frankfurter {pair} -> {r.status_code} : {r.text[:300]}")
            data = r.json()
            if "rates" in data and quote in data["rates"]:
                price = data["rates"][quote]
                print(f"Frankfurter se mili: {pair} = {price}")
                return price
        except Exception as e:
            print(f"Frankfurter Error: {e}")
        # Doosri jagah - Open Exchange Rate - Free
        r2 = requests.get(f"https://open.er-api.com/v6/latest/{base}", timeout=15)
        print(f"OpenER {pair} -> {r2.status_code}")
        data2 = r2.json()
        price2 = data2["rates"].get(quote)
        print(f"OpenER se mili: {pair} = {price2}")
        return price2
    except Exception as e:
        print(f"Price Error {pair}: {e}")
        return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Yahoo Nahi, Kisi Aur Jagah Se\n\n"
    msg += "Google wali hi Price batayega, jaise GBPUSD 1.26900 ke kareeb.\nTrade tum khud karoge.\n\n"
    msg += "Price: /price GBPUSD\nSignal: /signal GBPUSD\nList: /otc\n\n"
    msg += "Pairs:\nGBPUSD\nEURUSD\nUSDJPY\nAUDUSD\nBTCUSD"
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Pairs - Yahoo Nahi:\n\nGBPUSD\nEURUSD\nUSDJPY\nAUDUSD\nBTCUSD\n\n/price GBPUSD")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD"
    if len(parts) >= 2:
        pair = parts[1].upper().replace("_OTC", "")
    await update.message.reply_text(f"{pair} ki Price Yahoo se nahi, kisi aur jagah se dekh raha hun...")
    price = get_price_other(pair)
    if price:
        await update.message.reply_text(f"{pair}\nPrice: {price}\nSource: Frankfurter / Binance - Google Wali Hi Price, Yahoo Nahi\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} nahi mila.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD"
    if len(parts) >= 2:
        pair = parts[1].upper().replace("_OTC", "")
    await update.message.reply_text(f"{pair} ka signal dekh raha hun...")
    price1 = get_price_other(pair)
    if not price1:
        await update.message.reply_text(f"{pair} nahi mila.")
        return
    import time
    time.sleep(1)
    price2 = get_price_other(pair)
    if not price2:
        await update.message.reply_text(f"{pair}\nPrice: {price1}\nAbhi koi signal nahi.")
        return
    if price2 > price1:
        sig = "BUY - Upar ja raha hai, Trade tum khud karo"
    elif price2 < price1:
        sig = "SELL - Neeche ja raha hai, Trade tum khud karo"
    else:
        sig = None
    if sig:
        await update.message.reply_text(f"{pair}\nPrice: {price2}\nSignal: {sig}")
    else:
        await update.message.reply_text(f"{pair}\nPrice: {price2}\nAbhi koi signal nahi.")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper().replace("_OTC", "")
    if text not in PAIRS:
        return
    price = get_price_other(text)
    if price:
        await update.message.reply_text(f"{text}\nPrice: {price}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Yahoo Nahi")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
