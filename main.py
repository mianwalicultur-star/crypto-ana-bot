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

# Google Finance wali hi Price - Lekin Block hone wale raste se nahi
# ExchangeRate.host se - Ye Google wali hi Price deta hai
PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Google Wali Price - Block Nahi"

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

def get_otc_google_wali(pair):
    # Google Finance wali hi Price - Lekin 3 raste se - Jo Block na ho
    base = pair[:3]
    quote = pair[3:6]
    print(f"Google wali OTC dekh raha hun: {pair}")

    # 1. Pehle Google ko Proxy se - Taake Block na ho
    try:
        if pair.startswith("BTC"):
            sym = "BTC-USD"
        else:
            sym = f"{base}-{quote}"
        # AllOrigins Proxy - Google ko Proxy se kholo
        proxy_url = f"https://api.allorigins.win/raw?url=https://www.google.com/finance/quote/{sym}"
        r = requests.get(proxy_url, timeout=20)
        print(f"Google Proxy {pair} -> {r.status_code}")
        m = re.search(r'data-last-price="([\d\.]+)"', r.text)
        if m:
            price = float(m.group(1))
            if is_valid_price(pair, price):
                print(f"Google Proxy se Mili: {pair} = {price}")
                return price
    except Exception as e:
        print(f"Google Proxy Error: {e}")

    # 2. Phir ExchangeRate.host - Google wali hi Price - Block nahi hota
    try:
        r = requests.get(f"https://api.exchangerate.host/convert?from={base}&to={quote}", timeout=15)
        print(f"ExchangeRate.host {pair} -> {r.status_code} : {r.text[:300]}")
        data = r.json()
        if "result" in data and data["result"]:
            price = float(data["result"])
            if is_valid_price(pair, price):
                print(f"ExchangeRate.host se Mili - Google wali hi: {pair} = {price}")
                return price
    except Exception as e:
        print(f"ExchangeRate.host Error: {e}")

    # 3. Phir ExchangeRate-API - Google wali hi
    try:
        r = requests.get("https://api.exchangerate-api.com/v4/latest/USD", timeout=15)
        rates = r.json().get("rates", {})
        if base == "USD" and quote in rates:
            price = float(rates[quote])
        elif quote == "USD" and base in rates:
            price = float(1 / rates[base])
        elif base in rates and quote in rates:
            price = float(rates[quote]) / float(rates[base])
        else:
            price = None
        if price and is_valid_price(pair, price):
            print(f"ExchangeRate-API se Mili: {pair} = {price}")
            return price
    except Exception as e:
        print(f"ExchangeRate-API Error: {e}")

    # 4. BTC ke liye Coinbase - Block nahi hota
    try:
        if pair.startswith("BTC"):
            r = requests.get("https://api.coinbase.com/v2/exchange-rates?currency=BTC", timeout=10)
            rates = r.json()["data"]["rates"]
            if "USD" in rates:
                return float(rates["USD"])
    except:
        pass

    print(f"Google wali bhi nahi mili: {pair}")
    return None

def get_all_google_wali():
    prices = {}
    # Ek hi bar me sab - ExchangeRate-API se bulk - Block nahi hoga
    try:
        r = requests.get("https://api.exchangerate-api.com/v4/latest/USD", timeout=15)
        rates = r.json().get("rates", {})
        def usd_to(base, quote):
            if base == "USD" and quote in rates:
                return float(rates[quote])
            if quote == "USD" and base in rates:
                return 1 / float(rates[base])
            if base in rates and quote in rates:
                return float(rates[quote]) / float(rates[base])
            return None
        for pair in PAIRS:
            if pair.startswith("BTC"):
                continue
            base = pair[:3]
            quote = pair[3:6]
            val = usd_to(base, quote)
            if val and is_valid_price(pair, val):
                if "JPY" in pair:
                    prices[pair] = round(val, 3)
                else:
                    prices[pair] = round(val, 5)
        # BTC Coinbase se
        try:
            rr = requests.get("https://api.coinbase.com/v2/exchange-rates?currency=BTC", timeout=10)
            prices["BTCUSD_OTC"] = round(float(rr.json()["data"]["rates"]["USD"]), 2)
        except:
            pass
    except Exception as e:
        print(f"All Error: {e}")
    return prices

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Google Wali Price - Block Nahi Hoga\n\n"
    msg += "Google Finance khud Block karta hai, isliye Google wali hi Price dusre raste se lunga.\nGoogle Link: https://www.google.com/finance/quote/AUD-USD\n\n"
    msg += "Price: /price AUDUSD_OTC\nSab ki Price: /allprice\nSignal: /signal AUDUSD_OTC\nSab ka Signal: /allsignal\nList: /otc\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Google Wali - OTC Wale:\n\n"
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
    await update.message.reply_text(f"{pair} ki OTC Price Google wali dekh raha hun - Block wale raste se nahi...")
    price = get_otc_google_wali(pair)
    if price:
        await update.message.reply_text(f"{pair}\nOTC Price: {price}\nSource: Google Wali hi Price - ExchangeRate.host se - Block Nahi Hota\nGoogle Link: https://www.google.com/finance/quote/AUD-USD\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} nahi mili.")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ki Price Google wali le raha hun - Ek bar me sab...")
    prices = get_all_google_wali()
    msg = "Sab OTC Prices - Google Wali - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]}\n"
        else:
            p = get_otc_google_wali(pair)
            if p:
                msg += f"{pair} : {p}\n"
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
    await update.message.reply_text(f"{pair} ka signal Google wali se dekh raha hun...")
    p1 = get_otc_google_wali(pair)
    if not p1:
        await update.message.reply_text(f"{pair} nahi mila.")
        return
    time.sleep(2)
    p2 = get_otc_google_wali(pair)
    if not p2:
        await update.message.reply_text(f"{pair}\nPrice: {p1}\nAbhi koi signal nahi.")
        return
    sig = "BUY - Upar" if p2 > p1 else "SELL - Neeche" if p2 < p1 else "WAIT"
    await update.message.reply_text(f"{pair}\nPehle: {p1}\nAbhi: {p2}\nSignal: {sig}")

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ka Signal Google wali se dekh raha hun - Ek bar me sab...")
    p1 = get_all_google_wali()
    time.sleep(2)
    p2 = get_all_google_wali()
    msg = "Sab OTC Signals - Google Wali - Ek Bar Me:\n\n"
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
    price = get_otc_google_wali(text)
    if price:
        await update.message.reply_text(f"{text}\nOTC Price: {price}\nSource: Google Wali")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Google Wali - Block Nahi")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
