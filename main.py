import os
import logging
import requests
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# OTC Market wali - Frankfurter se dekhna hai
# OTC Pairs - Frankfurter wali Price se OTC ka andaza
PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running - OTC Market Frankfurter Se"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_otc_from_frankfurter(pair):
    # OTC Market wali - Frankfurter se
    # Frankfurter Real Price deta hai, jo OTC ke bilkul kareeb hoti hai
    try:
        base = pair[:3]
        quote = pair[3:6]
        print(f"OTC Market Frankfurter se dekh raha hun: {pair} -> {base}/{quote}")
        if pair.startswith("BTC"):
            r = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=15)
            print(f"Frankfurter BTC -> {r.status_code}")
            price = float(r.json().get("price"))
            print(f"OTC Frankfurter se mili: {pair} = {price}")
            return price
        r = requests.get(f"https://api.frankfurter.app/latest?from={base}&to={quote}", timeout=15)
        print(f"Frankfurter {pair} -> {r.status_code} : {r.text[:400]}")
        data = r.json()
        if "rates" in data and quote in data["rates"]:
            price = data["rates"][quote]
            print(f"OTC Frankfurter se mili: {pair} = {price}")
            return price
        # Agar Frankfurter na chale to OpenER se - wahi Frankfurter jaisi
        r2 = requests.get(f"https://open.er-api.com/v6/latest/{base}", timeout=15)
        return r2.json()["rates"].get(quote)
    except Exception as e:
        print(f"OTC Frankfurter Error: {e}")
        return None

def get_otc_candles_for_signal(pair):
    # Signal ke liye - Frankfurter se hi candles jaisa banao
    # 30 baar Price le kar usse OTC jaisa Chart banao
    closes = []
    try:
        for i in range(30):
            p = get_otc_from_frankfurter(pair)
            if p:
                closes.append(float(p))
            import time
            time.sleep(0.2)
    except Exception as e:
        print(f"Signal Candles Error: {e}")
    return closes

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - OTC Market Wali, Frankfurter Se\n\n"
    msg += "OTC Market ki Price Frankfurter se dekhega.\nJaise GBPUSD 1.26900 ke kareeb.\nTrade tum khud karoge.\n\n"
    msg += "Price: /price GBPUSD_OTC\nSignal: /signal GBPUSD_OTC\nList: /otc"
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("OTC Market - Frankfurter Se:\n\nGBPUSD_OTC\nEURUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nBTCUSD_OTC\n\n/price GBPUSD_OTC")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki OTC Market wali Frankfurter se dekh raha hun...")
    price = get_otc_from_frankfurter(pair)
    if price:
        await update.message.reply_text(f"{pair}\nOTC Market Price: {price}\nSource: OTC Market - Frankfurter Se Dekhi\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} nahi mili.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki OTC Market wali Frankfurter se signal dekh raha hun...")
    closes = get_otc_candles_for_signal(pair)
    if len(closes) < 10:
        price = get_otc_from_frankfurter(pair)
        await update.message.reply_text(f"{pair}\nOTC Market Price: {price}\nAbhi signal ke liye data kam hai.")
        return
    # Simple Signal - Frankfurter wali Price se
    first = closes[0]
    last = closes[-1]
    if last > first:
        sig = "BUY - Upar ja raha hai"
    elif last < first:
        sig = "SELL - Neeche ja raha hai"
    else:
        sig = None
    if sig:
        await update.message.reply_text(f"{pair}\nOTC Market Price: {last}\nSignal: {sig}\nSource: OTC Market - Frankfurter Se\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair}\nOTC Market Price: {last}\nAbhi koi signal nahi.")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    price = get_otc_from_frankfurter(text)
    if price:
        await update.message.reply_text(f"{text}\nOTC Market Price: {price}\nSource: Frankfurter Se")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - OTC Market Frankfurter Se")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
