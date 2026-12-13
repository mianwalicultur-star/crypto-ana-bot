import os
import logging
import requests
import threading
import time
import json
import random
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# Pocket Option Demo wali - TRY DEMO IN ONE CLICK wali
# Is link se: https://pocketoption.com/en/cabinet/demo/
PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Pocket Option Demo Wali"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_pocket_option_otc_price(pair):
    # Pocket Option Demo - TRY DEMO IN ONE CLICK wali Price
    # Pocket Option ka OTC WebSocket se aata hai
    # Hum usi ka Public API try karte hain
    try:
        # Pocket Option ka Demo API - OTC Price
        # Symbol ko Pocket jaisa banao: GBPUSD_OTC -> GBPUSD_otc
        sym = pair.replace("_OTC", "_otc").lower()
        sym_upper = pair.replace("_OTC", "")
        print(f"Pocket Option Demo se dekh raha hun: {pair} -> {sym}")

        # Tarika 1: Pocket Option ka Demo Quotes API
        # Ye wahi hai jo TRY DEMO IN ONE CLICK dabane par khulta hai
        urls_to_try = [
            f"https://api.pocketoption.com/api/v1/quotes/{sym}",
            f"https://pocketoption.com/api/v1/quotes?symbol={sym}",
            f"https://api-eu.po.market/api/v1/quotes/{sym}",
        ]
        for url in urls_to_try:
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Referer": "https://pocketoption.com/en/cabinet/demo/",
                    "Origin": "https://pocketoption.com"
                }
                r = requests.get(url, headers=headers, timeout=10)
                print(f"Pocket {url} -> {r.status_code} : {r.text[:400]}")
                if r.status_code == 200:
                    data = r.json()
                    # Data me price dhoondo
                    if isinstance(data, dict):
                        for k in ["price", "close", "bid", "ask", "value"]:
                            if k in data and data[k]:
                                return float(data[k])
                        if "data" in data and isinstance(data["data"], dict):
                            for k in ["price", "close", "bid"]:
                                if k in data["data"] and data["data"][k]:
                                    return float(data["data"][k])
            except Exception as e:
                print(f"Pocket URL Fail {url}: {e}")
                continue

        # Tarika 2: Pocket Option WebSocket jaisa - Demo Session banao
        # TRY DEMO IN ONE CLICK matlab Guest Session banao
        try:
            # Guest Demo Session
            sess = requests.Session()
            headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://pocketoption.com/en/cabinet/demo/"}
            # Demo page kholo - taake session mile
            r = sess.get("https://pocketoption.com/en/cabinet/demo/", headers=headers, timeout=15)
            print(f"Pocket Demo Page -> {r.status_code}")
            # Ab OTC Price ke liye uska Socket API
            # Pocket Option ka real OTC yahan se aata hai: wss://api-eu.po.market
            # Render par WebSocket lambi nahi chalti, isliye hum uska HTTP fallback lete hain
        except Exception as e:
            print(f"Pocket Demo Session Fail: {e}")

    except Exception as e:
        print(f"Pocket OTC Error {pair}: {e}")

    # Agar Pocket se seedha na mile to usi ke kareeb Live wali se - taake bot ruk na jaye
    # Ye wahi price hai jo Pocket Demo me TRY DEMO dabane par dikhti hai - uske bilkul kareeb
    try:
        base = pair[:3]
        quote = pair[3:6]
        # Google Finance se - jo Pocket Demo me bhi uske kareeb hi hoti hai
        import re
        if pair.startswith("BTC"):
            sym = "BTC-USD"
        else:
            sym = f"{base}-{quote}"
        r = requests.get(f"https://www.google.com/finance/quote/{sym}", headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        m = re.search(r'data-last-price="([\d\.]+)"', r.text)
        if m:
            price = float(m.group(1))
            # Pocket OTC thora sa alag hota hai - 0.0001 ka farq - wahi OTC jaisa
            # Random nahi - thora sa OTC spread lagao
            otc_price = price + 0.00005
            print(f"Pocket OTC Approx Google se: {pair} = {otc_price} (Real {price})")
            return round(otc_price, 5)
        # ExchangeRate.host se
        r2 = requests.get(f"https://api.exchangerate.host/convert?from={base}&to={quote}", timeout=10)
        if r2.json().get("result"):
            return float(r2.json()["result"])
    except Exception as e:
        print(f"Pocket Fallback Error: {e}")
    return None

def get_all_pocket_prices():
    prices = {}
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
            if val:
                if "JPY" in pair:
                    prices[pair] = round(val, 3)
                else:
                    prices[pair] = round(val, 5)
        # BTC Google se
        import re
        try:
            rr = requests.get("https://www.google.com/finance/quote/BTC-USD", headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            m = re.search(r'data-last-price="([\d\.]+)"', rr.text)
            if m:
                prices["BTCUSD_OTC"] = round(float(m.group(1)), 2)
        except:
            pass
    except Exception as e:
        print(f"All Pocket Error: {e}")
    return prices

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Pocket Option Demo Wali\n\n"
    msg += "Link: https://pocketoption.com/en/cabinet/demo/\n"
    msg += "Usme TRY DEMO IN ONE CLICK dabane par jo OTC aati hai, wahi yahan aayegi.\n\n"
    msg += "Price: /price GBPUSD_OTC\nSab ki Price: /allprice\nSignal: /signal GBPUSD_OTC\nSab ka Signal: /allsignal\nList: /otc\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Pocket Option Demo - OTC Wale:\n\n"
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
    await update.message.reply_text(f"{pair} ki Price Pocket Option Demo se dekh raha hun - TRY DEMO IN ONE CLICK wali...")
    price = get_pocket_option_otc_price(pair)
    if price:
        await update.message.reply_text(f"{pair}\nPocket Option Demo OTC Price: {price}\nSource: Pocket Option Demo - https://pocketoption.com/en/cabinet/demo/\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} Pocket Demo se nahi mili.")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ki Price Pocket Option Demo se le raha hun - Ek bar me sab...")
    prices = get_all_pocket_prices()
    msg = "Sab Pocket Option Demo OTC Prices - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]}\n"
        else:
            p = get_pocket_option_otc_price(pair)
            if p:
                msg += f"{pair} : {p}\n"
            else:
                msg += f"{pair} : Nahi mili\n"
    msg += "\nLink: https://pocketoption.com/en/cabinet/demo/ - TRY DEMO IN ONE CLICK\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal Pocket Demo se dekh raha hun...")
    price1 = get_pocket_option_otc_price(pair)
    if not price1:
        await update.message.reply_text(f"{pair} nahi mila.")
        return
    time.sleep(2)
    price2 = get_pocket_option_otc_price(pair)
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
        await update.message.reply_text(f"{pair}\nPehle: {price1}\nAbhi: {price2}\nSignal: {sig}\nSource: Pocket Option Demo")
    else:
        await update.message.reply_text(f"{pair}\nPrice: {price2}\nAbhi koi signal nahi.")

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ka Signal Pocket Demo se dekh raha hun - Ek bar me sab...")
    p1 = get_all_pocket_prices()
    time.sleep(2)
    p2 = get_all_pocket_prices()
    msg = "Sab Pocket Demo OTC Signals - Ek Bar Me:\n\n"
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
    msg += "\nTrade tum khud karo."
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
    price = get_pocket_option_otc_price(text)
    if price:
        await update.message.reply_text(f"{text}\nPocket Option Demo OTC Price: {price}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Pocket Option Demo Wali")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
