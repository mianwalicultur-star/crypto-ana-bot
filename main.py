import os
import logging
import requests
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# Sirf Yahoo - Iske ilawa koi aur nahi
PAIRS = ["GBPUSD", "EURUSD", "USDJPY", "AUDUSD", "BTCUSD"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running - Sirf Yahoo"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_yahoo_price(pair):
    # Sirf Yahoo Finance se - Google wali hi Price
    # GBPUSD -> GBPUSD=X - Jaise Google par 1.26900 ke kareeb hai
    try:
        if pair == "BTCUSD":
            symbol = "BTC-USD"
        else:
            symbol = pair + "=X"
        print(f"Sirf Yahoo se dekh raha hun: {pair} -> {symbol}")
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, timeout=15)
        print(f"Yahoo {pair} -> {r.status_code}")
        data = r.json()
        result = data["chart"]["result"][0]
        price = result["meta"].get("regularMarketPrice")
        print(f"Yahoo se mili: {pair} = {price}")
        return price
    except Exception as e:
        print(f"Yahoo Error {pair}: {e}")
        return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Sirf Yahoo Se Price\nYahoo Ke Ilawa Koi Aur Nahi\n\n"
    msg += "Price: /price GBPUSD\nSignal: /signal GBPUSD\nList: /otc\n\n"
    msg += "Pairs:\nGBPUSD\nEURUSD\nUSDJPY\nAUDUSD\nBTCUSD\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sirf Yahoo Wale Pairs:\n\nGBPUSD\nEURUSD\nUSDJPY\nAUDUSD\nBTCUSD\n\n/price GBPUSD")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD"
    if len(parts) >= 2:
        pair = parts[1].upper().replace("_OTC", "")
    await update.message.reply_text(f"{pair} ki Price Sirf Yahoo se dekh raha hun...")
    price = get_yahoo_price(pair)
    if price:
        await update.message.reply_text(f"{pair}\nYahoo Price: {price}\nSource: Sirf Yahoo Finance - Google Wali Hi Price\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} Yahoo se nahi mila.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD"
    if len(parts) >= 2:
        pair = parts[1].upper().replace("_OTC", "")
    await update.message.reply_text(f"{pair} ka signal Sirf Yahoo se dekh raha hun...")
    price1 = get_yahoo_price(pair)
    if not price1:
        await update.message.reply_text(f"{pair} Yahoo se nahi mila.")
        return
    import time
    time.sleep(1)
    price2 = get_yahoo_price(pair)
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
    price = get_yahoo_price(text)
    if price:
        await update.message.reply_text(f"{text}\nYahoo Price: {price}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Sirf Yahoo")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
