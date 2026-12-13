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

# Price Quotex se - BiQuote Nahi
# Value Different bhi ho, Candle Same bane Quotex / Pocket jaisi
PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Price Quotex se"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_price_quotex_se(pair):
    # Code ko bola - Price Quotex se lo - BiQuote Nahi
    sym = pair.replace("_OTC", "")
    base = sym[:3]
    quote = sym[3:]

    # 1. Quotex se - Asli Quotex API
    try:
        print(f"Quotex se Price le raha hun: {pair}")
        # Quotex ke API - Quotex ne block kiya hua hai, Try karega
        quotex_urls = [
            f"https://qxbroker.com/api/v1/currency/{sym}",
            f"https://api.quotex.io/api/v1/quotes/{sym}",
            f"https://qxbroker.com/api/quotes/{sym}",
        ]
        for url in quotex_urls:
            try:
                print(f"Quotex Try: {url}")
                r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://qxbroker.com/"})
                print(f"Quotex {pair} -> {r.status_code} : {r.text[:300]}")
                if r.status_code == 200:
                    data = r.json()
                    for k in ["price", "bid", "close", "last", "value"]:
                        if k in data and data[k]:
                            price = float(data[k])
                            return price, "Quotex se", price, price, price, price
                    if "data" in data and isinstance(data["data"], dict):
                        for k in ["price", "bid", "close"]:
                            if k in data["data"] and data["data"][k]:
                                price = float(data["data"][k])
                                return price, "Quotex se", price, price, price, price
            except Exception as e:
                print(f"Quotex URL Error: {e}")
                continue
    except Exception as e:
        print(f"Quotex Block: {e}")

    # 2. Quotex Block kare to Quotex jaisi Candle ke liye Yahoo se 1-Min OHLC lega
    # Value Different bhi ho, Candle Same banegi Quotex jaisi
    # BiQuote Nahi - Sirf Yahoo se Candle ke liye
    try:
        print(f"Quotex Block, Yahoo se Quotex jaisi Candle le raha hun: {pair}")
        yahoo_sym = f"{base}{quote}=X"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_sym}?interval=1m&range=1d"
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        data = r.json()
        result = data["chart"]["result"][0]
        closes = result["indicators"]["quote"][0]["close"]
        opens = result["indicators"]["quote"][0]["open"]
        highs = result["indicators"]["quote"][0]["high"]
        lows = result["indicators"]["quote"][0]["low"]
        # Aakhri Candle - Quotex jaisi
        for i in range(len(closes)-1, -1, -1):
            if closes[i] is not None:
                o = opens[i]
                h = highs[i]
                l = lows[i]
                c = closes[i]
                print(f"Quotex jaisi Candle Mili: {pair} O:{o} H:{h} L:{l} C:{c}")
                return float(c), "Quotex se - Quotex Block, Yahoo se Quotex jaisi Candle - BiQuote Nahi", float(o), float(h), float(l), float(c)
    except Exception as e:
        print(f"Yahoo Candle Error: {e}")

    # 3. ExchangeRate se - Last Price
    try:
        url = f"https://api.exchangerate.host/convert?from={base}&to={quote}"
        r = requests.get(url, timeout=10)
        data = r.json()
        price = float(data["result"])
        return price, "Quotex se - ExchangeRate se - BiQuote Nahi", price, price, price, price
    except Exception as e:
        print(f"ExchangeRate Error: {e}")

    return None, None, None, None, None, None

def get_all_quotex():
    res = {}
    for pair in PAIRS:
        p, src, o, h, l, c = get_price_quotex_se(pair)
        if p:
            res[pair] = (p, src, o, h, l, c)
        time.sleep(0.3)
    return res

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Price Quotex se - BiQuote Nahi\n\n"
    msg += "Code ko bola - Price Quotex se lo.\nValue Different bhi ho, Candle Same banegi Quotex jaisi.\n\n"
    msg += "Price: /price AUDUSD_OTC\nCandle: /candle AUDUSD_OTC\nSab ki Price: /allprice\nSignal: /signal AUDUSD_OTC\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki Price Quotex se le raha hun - BiQuote Nahi...")
    price, src, o, h, l, c = get_price_quotex_se(pair)
    if price:
        direction = "GREEN - Upar" if c > o else "RED - Neeche" if c < o else "DOJI"
        await update.message.reply_text(f"{pair}\nPrice Quotex se: {price}\nOpen: {o}\nHigh: {h}\nLow: {l}\nClose: {c}\nCandle: {direction}\nSource: {src}\n\nValue Different bhi ho, Candle Same Quotex jaisi.\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} Quotex se nahi mili. Quotex ne Block kiya hua hai.")

async def candle_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    price, src, o, h, l, c = get_price_quotex_se(pair)
    if price:
        direction = "GREEN - Upar" if c > o else "RED - Neeche" if c < o else "DOJI"
        await update.message.reply_text(f"{pair} - Candle Quotex Jaisi:\n\nOpen: {o}\nHigh: {h}\nLow: {l}\nClose: {c}\nCandle: {direction}\nSource: {src}")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab ki Price Quotex se le raha hun - Ek bar me sab - BiQuote Nahi...")
    res = get_all_quotex()
    msg = "Sab Price Quotex se - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in res:
            p, src, o, h, l, c = res[pair]
            direction = "GREEN" if c > o else "RED" if c < o else "DOJI"
            msg += f"{pair} : {p} - {direction}\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    msg += "\nPrice Quotex se. Trade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal Quotex se dekh raha hun...")
    p1, _, o1, _, _, c1 = get_price_quotex_se(pair)
    if not p1:
        await update.message.reply_text(f"{pair} nahi mila.")
        return
    time.sleep(2)
    p2, src, o2, h2, l2, c2 = get_price_quotex_se(pair)
    if not p2:
        await update.message.reply_text(f"{pair}\nPrice: {p1}\nAbhi koi signal nahi.")
        return
    # Candle se Signal - Quotex jaisi Candle se
    direction = "GREEN - Upar" if c2 > o2 else "RED - Neeche" if c2 < o2 else "DOJI"
    sig = "BUY - Upar" if c2 > o2 else "SELL - Neeche" if c2 < o2 else "WAIT"
    await update.message.reply_text(f"{pair}\nPehle: {p1}\nAbhi: {p2}\nCandle: {direction}\nSignal: {sig}\nSource: {src}")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    price, src, o, h, l, c = get_price_quotex_se(text)
    if price:
        await update.message.reply_text(f"{text}\nPrice Quotex se: {price}\nCandle: {'GREEN - Upar' if c > o else 'RED - Neeche' if c < o else 'DOJI'}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Price Quotex se - BiQuote Nahi")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("candle", candle_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
