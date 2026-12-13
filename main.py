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

# Value Different bhi ho, Candle Same bane - Pocket jaisi
# Isliye 1-Min Candle OHLC se lega - BiQuote Nahi
PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Candle Same Pocket Jaisi"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_candle_pocket_jaisi(pair):
    # Candle Same banane ke liye - 1-Min OHLC
    # Yahoo se 1-Min Candle - Value thori different ho sakti hai, Candle Same banegi
    sym = pair.replace("_OTC", "")
    base = sym[:3]
    quote = sym[3:]
    try:
        yahoo_sym = f"{base}{quote}=X"
        # 1-Min Candle - Pocket jaisi 1-Min Candle ke liye
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_sym}?interval=1m&range=1d"
        print(f"Candle Pocket jaisi dekh raha hun: {pair} -> {url}")
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        print(f"Candle {pair} -> {r.status_code}")
        data = r.json()
        result = data["chart"]["result"][0]
        timestamps = result["timestamp"]
        quote_data = result["indicators"]["quote"][0]
        opens = quote_data["open"]
        highs = quote_data["high"]
        lows = quote_data["low"]
        closes = quote_data["close"]
        # Aakhri 3 Candle - Pocket se compare karne ke liye
        candles = []
        for i in range(max(0, len(closes)-3), len(closes)):
            if closes[i] is None:
                continue
            o = opens[i]
            h = highs[i]
            l = lows[i]
            c = closes[i]
            # Candle Direction - Pocket jaisi
            direction = "GREEN - Upar" if c > o else "RED - Neeche" if c < o else "DOJI"
            candles.append({"open": round(o, 5), "high": round(h, 5), "low": round(l, 5), "close": round(c, 5), "dir": direction})
        if candles:
            last = candles[-1]
            return last, candles
    except Exception as e:
        print(f"Candle Error: {e}")

    # Agar Yahoo na mile to ExchangeRate se Last Price se Candle banayega
    try:
        url = f"https://api.exchangerate.host/convert?from={base}&to={quote}"
        r = requests.get(url, timeout=10)
        data = r.json()
        price = float(data["result"])
        # Sirf Price se Candle nahi banegi - Isliye Wait bolega
        return {"open": price, "high": price, "low": price, "close": price, "dir": "WAIT - Sirf Price Mili, Candle Nahi"}, None
    except Exception as e:
        print(f"ExchangeRate Candle Error: {e}")
    return None, None

def get_all_candles():
    res = {}
    for pair in PAIRS:
        last, _ = get_candle_pocket_jaisi(pair)
        if last:
            res[pair] = last
        time.sleep(0.3)
    return res

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Candle Same Pocket Jaisi\n\n"
    msg += "Value Different bhi ho, Candle Same banegi Pocket jaisi.\n1-Min OHLC se Candle banayega.\nBiQuote Nahi.\n\n"
    msg += "Candle: /candle AUDUSD_OTC\nPrice: /price AUDUSD_OTC\nSab ki Candle: /allcandle\nSignal: /signal AUDUSD_OTC\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def candle_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki Candle Pocket jaisi dekh raha hun - Value Different bhi ho, Candle Same banegi...")
    last, candles = get_candle_pocket_jaisi(pair)
    if last:
        msg = f"{pair} - Candle Pocket Jaisi:\n\n"
        msg += f"Open: {last['open']}\nHigh: {last['high']}\nLow: {last['low']}\nClose: {last['close']}\n"
        msg += f"Candle: {last['dir']}\n\n"
        if candles and len(candles) >= 2:
            msg += "Pichli 3 Candle:\n"
            for i, c in enumerate(candles):
                msg += f"{i+1}. O:{c['open']} C:{c['close']} - {c['dir']}\n"
        msg += "\nValue Different bhi ho sakti hai, Candle Same banegi Pocket jaisi."
        await update.message.reply_text(msg)
    else:
        await update.message.reply_text(f"{pair} ki Candle nahi mili.")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    last, _ = get_candle_pocket_jaisi(pair)
    if last:
        await update.message.reply_text(f"{pair}\nClose Price: {last['close']}\nCandle: {last['dir']}\nOpen: {last['open']} High: {last['high']} Low: {last['low']}\n\nValue Different bhi ho, Candle Same Pocket jaisi.")

async def all_candle_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab ki Candle Pocket jaisi dekh raha hun - Ek bar me sab...")
    res = get_all_candles()
    msg = "Sab Candle - Pocket Jaisi - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in res:
            c = res[pair]
            msg += f"{pair} : {c['close']} - {c['dir']} (O:{c['open']} H:{c['high']} L:{c['low']})\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    msg += "\nValue Different bhi ho, Candle Same Pocket jaisi."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal Candle se dekh raha hun - Pocket jaisi...")
    last, candles = get_candle_pocket_jaisi(pair)
    if not last or not candles:
        await update.message.reply_text(f"{pair} nahi mila.")
        return
    # Candle se Signal - Pocket jaisi Candle se
    if len(candles) >= 2:
        # Agar 2 Green to BUY, 2 Red to SELL
        last2 = candles[-2:]
        greens = sum(1 for c in last2 if "GREEN" in c['dir'])
        reds = sum(1 for c in last2 if "RED" in c['dir'])
        if greens == 2:
            sig = "BUY - Upar - 2 Green Candle"
        elif reds == 2:
            sig = "SELL - Neeche - 2 Red Candle"
        else:
            sig = f"{last['dir']} - Wait"
    else:
        sig = last['dir']
    await update.message.reply_text(f"{pair}\nClose: {last['close']}\nCandle: {last['dir']}\nSignal: {sig}\n\nValue Different bhi ho, Candle Same Pocket jaisi.")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    last, _ = get_candle_pocket_jaisi(text)
    if last:
        await update.message.reply_text(f"{text}\nClose: {last['close']}\nCandle: {last['dir']}\nOpen: {last['open']} High: {last['high']} Low: {last['low']}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Candle Same Pocket Jaisi")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("candle", candle_cmd))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allcandle", all_candle_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
