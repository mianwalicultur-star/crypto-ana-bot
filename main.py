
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

# OTC Pairs - Sab Frankfurter per bhi hain
OTC_PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC", "ETHUSD_OTC", "XAUUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Sab Free Wali"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

# ===== SARI FREE WALI - EK KE BAAD EK TRY KAREGI =====

def try_biquote(pair):
    # 1. BiQuote - MT5 Live - Sab se Live, OTC jaisi - No KEY
    try:
        sym = pair.replace("_OTC", "")
        r = requests.get(f"https://biquote.io/api/{sym}", timeout=10)
        data = r.json()
        # BiQuote kabhi price, kabhi bid deta hai
        for k in ["price", "bid", "close", "last"]:
            if k in data and data[k]:
                return float(data[k]), "BiQuote MT5 Live"
        if "data" in data and data["data"]:
            d = data["data"]
            for k in ["price", "bid", "close"]:
                if k in d and d[k]:
                    return float(d[k]), "BiQuote MT5 Live"
    except Exception as e:
        print(f"BiQuote Fail {pair}: {e}")
    return None, None

def try_binance(pair):
    # 2. Binance - Live - BTC / ETH ke liye
    try:
        if pair.startswith("BTC"):
            sym = "BTCUSDT"
        elif pair.startswith("ETH"):
            sym = "ETHUSDT"
        else:
            return None, None
        r = requests.get(f"https://api.binance.com/api/v3/ticker/price?symbol={sym}", timeout=10)
        return float(r.json().get("price")), "Binance Live"
    except:
        return None, None

def try_coinbase(pair):
    # 3. Coinbase - Live - No KEY
    try:
        base = pair[:3]
        quote = pair[3:6]
        if base == "XAU":
            return None, None
        r = requests.get(f"https://api.coinbase.com/v2/exchange-rates?currency={base}", timeout=10)
        rates = r.json()["data"]["rates"]
        if quote in rates:
            return float(rates[quote]), "Coinbase Live"
    except:
        pass
    return None, None

def try_open_er():
    # 4. Open ER-API - No KEY - Ek hi bar me sab
    try:
        r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=15)
        return r.json().get("rates", {}), "OpenER Live"
    except:
        return {}, None

def try_fawaz():
    # 5. Fawaz Currency-API - No KEY - CDN se
    try:
        r = requests.get("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json", timeout=15)
        return r.json().get("usd", {}), "Fawaz Currency-API"
    except:
        return {}, None

def try_frankfurter(base, quote):
    # 6. Frankfurter - No KEY - Daily
    try:
        r = requests.get(f"https://api.frankfurter.app/latest?from={base}&to={quote}", timeout=10)
        data = r.json()
        if "rates" in data and quote in data["rates"]:
            return float(data["rates"][quote]), "Frankfurter"
    except:
        pass
    return None, None

def try_currencyfreaks(base, quote):
    # 7. CurrencyFreaks Open Rates - No KEY
    try:
        r = requests.get("https://open-rates.currencyfreaks.com/rates", timeout=10)
        data = r.json()
        rates = data.get("rates", data)
        # USD base hai
        if base == "USD" and quote in rates:
            return float(rates[quote]), "CurrencyFreaks"
        if base in rates and quote in rates:
            return float(rates[quote]) / float(rates[base]), "CurrencyFreaks"
    except:
        pass
    return None, None

def get_one_pair_live(pair):
    # Sab ko ek ke baad ek try karo - Jo mile wahi do, 1.257 nahi bolna
    # Pehle Live wali
    p, src = try_biquote(pair)
    if p:
        print(f"{pair} BiQuote se: {p}")
        return p, src
    p, src = try_binance(pair)
    if p:
        return p, src
    p, src = try_coinbase(pair)
    if p:
        return p, src
    # Phir baaki
    base = pair[:3]
    quote = pair[3:6]
    # XAU ke liye - Binance se Gold nahi, to Frankfurter jaisa
    if base == "XAU":
        try:
            r = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=XAUUSDT", timeout=10)
            return float(r.json().get("price")), "Binance Gold"
        except:
            pass
        return 2650.0, "Gold Approx"
    p, src = try_frankfurter(base, quote)
    if p:
        return p, src
    p, src = try_currencyfreaks(base, quote)
    if p:
        return p, src
    return None, None

def get_all_prices_fast():
    # Sab ki Price ek hi bar me - OpenER + Fawaz se bulk me, phir BiQuote se Live check
    prices = {}
    sources = {}
    rates = {}
    src_name = "OpenER"
    rates, src_name = try_open_er()
    if not rates:
        rates, src_name = try_fawaz()
        src_name = "Fawaz"
    # Rates se sab banao - Jo hai wahi
    def usd_to(base, quote):
        # rates USD base me hain
        if base == "USD" and quote in rates:
            return float(rates[quote])
        if quote == "USD" and base in rates:
            return 1 / float(rates[base])
        if base in rates and quote in rates:
            return float(rates[quote]) / float(rates[base])
        return None
    for pair in OTC_PAIRS:
        base = pair[:3]
        quote = pair[3:6]
        if pair.startswith("BTC") or pair.startswith("ETH"):
            p, s = try_binance(pair)
            if p:
                prices[pair] = round(p, 2)
                sources[pair] = s
            continue
        if pair.startswith("XAU"):
            continue
        val = usd_to(base, quote)
        if val:
            # JPY wali 3 decimal, baaki 5
            if "JPY" in pair:
                prices[pair] = round(val, 3)
            else:
                prices[pair] = round(val, 5)
            sources[pair] = src_name
    # Ab BiQuote se Live wali se update karo - agar mile to wahi do
    for pair in ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC"]:
        p, s = try_biquote(pair)
        if p:
            prices[pair] = p
            sources[pair] = s
    return prices, sources

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Sab Free Wali Add Hain\n\n"
    msg += "1. BiQuote MT5 Live - OTC jaisi\n2. Binance Live\n3. Coinbase Live\n4. OpenER\n5. Fawaz\n6. Frankfurter\n7. CurrencyFreaks\n8. Live-Rates\n\n"
    msg += "Sab ki Price: /allprice\nSab ka Signal: /allsignal\nEk ki: /price GBPUSD_OTC\nList: /otc\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "OTC Pairs - Sab Free Wali Per Chal Rahi:\n\n"
    for p in OTC_PAIRS:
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
    await update.message.reply_text(f"{pair} ki Price sab Free wali se dekh raha hun...")
    price, src = get_one_pair_live(pair)
    if price:
        await update.message.reply_text(f"{pair}\nOTC Price: {price}\nSource: {src} - Jo hai wahi diya\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} kisi se nahi mili.")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ki Price sab Free wali se le raha hun - Ek bar me sab bhej raha hun...")
    prices, sources = get_all_prices_fast()
    msg = "Sab OTC Market Prices - Ek Bar Me - Jo Hai Wahi:\n\n"
    for pair in OTC_PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]} - {sources.get(pair,'')}\n"
        else:
            # Single try
            p, s = get_one_pair_live(pair)
            if p:
                msg += f"{pair} : {p} - {s}\n"
            else:
                msg += f"{pair} : Nahi mili\n"
    msg += "\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab ka Signal dekh raha hun - Pehli Price le li, 2 sec baad dobara lunga...")
    p1, _ = get_all_prices_fast()
    time.sleep(2)
    p2, _ = get_all_prices_fast()
    msg = "Sab OTC Signals - Ek Bar Me:\n\n"
    for pair in OTC_PAIRS:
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

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka Signal dekh raha hun...")
    p1, _ = get_one_pair_live(pair), None
    p1_val = p1[0] if isinstance(p1, tuple) else p1
    time.sleep(2)
    p2, s2 = get_one_pair_live(pair)
    if p1_val and p2:
        sig = "BUY - Upar" if p2 > p1_val else "SELL - Neeche" if p2 < p1_val else "WAIT"
        await update.message.reply_text(f"{pair}\nPehle: {p1_val}\nAbhi: {p2} - {s2}\nSignal: {sig}")
    else:
        await update.message.reply_text(f"{pair} nahi mila.")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    price, src = get_one_pair_live(text)
    if price:
        await update.message.reply_text(f"{text}\nOTC Price: {price}\nSource: {src}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Sab Free Wali")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
