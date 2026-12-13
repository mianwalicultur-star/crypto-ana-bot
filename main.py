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

# OTC wali - Yahoo nahi - Frankfurter + Live wali se
PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running - OTC Wali"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_otc_price(pair):
    # OTC wali - Yahoo nahi - Frankfurter + Live wali se
    # Pehle BiQuote Live - MT5 jaisi OTC wali
    try:
        sym = pair.replace("_OTC", "")
        r = requests.get(f"https://biquote.io/api/{sym}", timeout=10)
        print(f"BiQuote OTC {pair} -> {r.status_code} : {r.text[:300]}")
        data = r.json()
        for k in ["price", "bid", "close", "last"]:
            if k in data and data[k]:
                print(f"OTC BiQuote se mili: {pair} = {data[k]}")
                return float(data[k])
        if "data" in data and data["data"]:
            d = data["data"]
            for k in ["price", "bid", "close"]:
                if k in d and d[k]:
                    return float(d[k])
    except Exception as e:
        print(f"BiQuote Error {pair}: {e}")

    # Phir Binance - BTC ke liye Live
    try:
        if pair.startswith("BTC"):
            r = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=10)
            return float(r.json().get("price"))
    except Exception as e:
        print(f"Binance Error: {e}")

    # Phir Coinbase Live
    try:
        base = pair[:3]
        quote = pair[3:6]
        r = requests.get(f"https://api.coinbase.com/v2/exchange-rates?currency={base}", timeout=10)
        rates = r.json()["data"]["rates"]
        if quote in rates:
            return float(rates[quote])
    except Exception as e:
        print(f"Coinbase Error: {e}")

    # Phir OpenER Live - Ek hi bar me
    try:
        base = pair[:3]
        quote = pair[3:6]
        r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=15)
        rates = r.json().get("rates", {})
        print(f"OpenER OTC {pair} -> {r.status_code}")
        if base == "USD" and quote in rates:
            return float(rates[quote])
        if quote == "USD" and base in rates:
            return float(1 / rates[base])
        if base in rates and quote in rates:
            return float(rates[quote]) / float(rates[base])
    except Exception as e:
        print(f"OpenER Error {pair}: {e}")

    # Aakhir me Frankfurter - Daily wali
    try:
        base = pair[:3]
        quote = pair[3:6]
        r = requests.get(f"https://api.frankfurter.app/latest?from={base}&to={quote}", timeout=15)
        print(f"Frankfurter OTC {pair} -> {r.status_code}")
        data = r.json()
        if "rates" in data and quote in data["rates"]:
            price = data["rates"][quote]
            print(f"OTC Frankfurter se mili: {pair} = {price}")
            return price
    except Exception as e:
        print(f"Frankfurter Error {pair}: {e}")
        return None
    return None

def get_all_otc_prices():
    # Sab ki ek bar me - taake ek bar puchne par sab aa jaye
    prices = {}
    try:
        r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=15)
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
            if val:
                if "JPY" in pair:
                    prices[pair] = round(val, 3)
                else:
                    prices[pair] = round(val, 5)
        # BTC Live
        try:
            r2 = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=10)
            prices["BTCUSD_OTC"] = round(float(r2.json().get("price")), 2)
        except:
            pass
        # BiQuote Live se update - jo hai wahi
        for pair in ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC"]:
            try:
                sym = pair.replace("_OTC", "")
                rr = requests.get(f"https://biquote.io/api/{sym}", timeout=8)
                dd = rr.json()
                for k in ["price", "bid", "close"]:
                    if k in dd and dd[k]:
                        prices[pair] = float(dd[k])
                        break
            except:
                pass
    except Exception as e:
        print(f"All Prices Error: {e}")
    return prices

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - OTC Wali Price\nYahoo Nahi - OTC Market Wali\n\n"
    msg += "Price: /price GBPUSD_OTC\nSab ki Price: /allprice\nSignal: /signal GBPUSD_OTC\nSab ka Signal: /allsignal\nList: /otc\n\n"
    msg += "Pairs:\nGBPUSD_OTC\nEURUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nUSDCAD_OTC\nEURGBP_OTC\nGBPJPY_OTC\nEURJPY_OTC\nAUDJPY_OTC\nNZDUSD_OTC\nUSDCHF_OTC\nBTCUSD_OTC\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "OTC Wale Pairs:\n\n"
    for p in PAIRS:
        msg += p + "\n"
    msg += "\n/allprice - Sab ek bar me"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki OTC Price dekh raha hun...")
    price = get_otc_price(pair)
    if price:
        await update.message.reply_text(f"{pair}\nOTC Price: {price}\nSource: OTC Market - BiQuote / Live / Frankfurter\nJo hai wahi diya.\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} OTC se nahi mila.")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ki Price ek bar me le raha hun...")
    prices = get_all_otc_prices()
    msg = "Sab OTC Market Prices - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]}\n"
        else:
            p = get_otc_price(pair)
            if p:
                msg += f"{pair} : {p}\n"
            else:
                msg += f"{pair} : Nahi mili\n"
    msg += "\nJo hai wahi diya. Trade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal OTC se dekh raha hun...")
    price1 = get_otc_price(pair)
    if not price1:
        await update.message.reply_text(f"{pair} OTC se nahi mila.")
        return
    time.sleep(2)
    price2 = get_otc_price(pair)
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
        await update.message.reply_text(f"{pair}\nPehle: {price1}\nAbhi: {price2}\nSignal: {sig}")
    else:
        await update.message.reply_text(f"{pair}\nPrice: {price2}\nAbhi koi signal nahi.")

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ka Signal ek bar me dekh raha hun...")
    p1 = get_all_otc_prices()
    time.sleep(2)
    p2 = get_all_otc_prices()
    msg = "Sab OTC Signals - Ek Bar Me:\n\n"
    for pair in PAIRS:
        a = p1.get(pair)
        b = p2.get(pair)
        if a and b:
            if b > a:
                sig = "BUY - Upar"
            elif b < a:
                sig = "SELL - Neeche"
            else:
                sig = "WAIT"
            msg += f"{pair} : {b} - {sig}\n"
        else:
            msg += f"{pair} : Nahi mili\n"
    msg += "\nJo hai wahi diya. Trade tum khud karo."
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
    price = get_otc_price(text)
    if price:
        await update.message.reply_text(f"{text}\nOTC Price: {price}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - OTC Wali")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
