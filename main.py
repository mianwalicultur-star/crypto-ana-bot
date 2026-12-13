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

DEMO_LINK = "https://m.pocketoption.com/en/cabinet/try-demo/"

PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - Fixed 8.2 Wali"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def is_valid_price(pair, price):
    # 8.2 jaisi galat price ko rokne ke liye - Price ka Range check
    # Agar range se bahar hai to ye Price nahi hai, Version hai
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

def get_price_sirf_is_link_se(pair):
    # Sirf Is Link Se - Bus - Lekin 8.2 wali galti nahi hogi
    try:
        sym_otc = pair.replace("_OTC", "_otc").lower()
        sym = pair.replace("_OTC", "")
        print(f"Sirf Is Link Se dekh raha hun: {pair}")
        sess = requests.Session()
        headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
            "Referer": DEMO_LINK,
            "Origin": "https://m.pocketoption.com"
        }
        # 1. Page kholo
        r = sess.get(DEMO_LINK, headers=headers, timeout=20)
        print(f"Is Link -> {r.status_code}")
        text = r.text

        # 2. Page me SAHI Price dhoondo - Sirf Symbol ke paas wali
        # Pehle wala galat tarika hata diya - ab sirf Symbol ke sath wali legi
        # Jaise: "GBPUSD_otc":1.26900 ya GBPUSD_otc ... 1.26900
        patterns = [
            rf'"{sym_otc}"\s*:\s*"?([\d]+\.[\d]+)"?',
            rf'{sym_otc}["\']?\s*[:=]\s*([\d]+\.[\d]+)',
            rf'{sym}_OTC["\']?\s*[:=,]\s*([\d]+\.[\d]+)',
        ]
        for pat in patterns:
            matches = re.findall(pat, text, re.IGNORECASE)
            for m in matches:
                try:
                    price = float(m)
                    # Range check - 8.2 ko yahin rok dega
                    if is_valid_price(pair, price):
                        print(f"Is Link Se SAHI Mili: {pair} = {price}")
                        return price
                    else:
                        print(f"Galat Price ignore ki: {pair} = {price} - Ye 8.2 jaisi hai")
                except:
                    continue

        # 3. Isi Link ki API - Sirf Isi Domain ki
        urls = [
            f"https://m.pocketoption.com/api/v1/quotes?symbol={sym_otc}",
            f"https://m.pocketoption.com/api/quotes/{sym_otc}",
        ]
        for url in urls:
            try:
                rr = sess.get(url, headers=headers, timeout=10)
                print(f"Is Link ki API {url} -> {rr.status_code} : {rr.text[:500]}")
                if rr.status_code == 200:
                    try:
                        data = rr.json()
                        if isinstance(data, dict):
                            for k in ["price", "close", "bid", "ask"]:
                                if k in data and data[k]:
                                    if is_valid_price(pair, data[k]):
                                        return float(data[k])
                    except:
                        pass
            except Exception as e:
                print(f"API Fail: {e}")
                continue

        print(f"Is Link Se Sahi Price Nahi Mili: {pair} - 8.2 nahi dunga")
        return None
    except Exception as e:
        print(f"Is Link Error {pair}: {e}")
        return None

def get_all_sirf_is_link_se():
    prices = {}
    for pair in PAIRS:
        p = get_price_sirf_is_link_se(pair)
        if p:
            prices[pair] = p
        time.sleep(0.5)
    return prices

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Sirf Is Link Se - 8.2 Fixed\n\n"
    msg += "Link: https://m.pocketoption.com/en/cabinet/try-demo/\n"
    msg += "Ab 8.2 wali galti nahi hogi. Galat price ko ignore karega.\n\n"
    msg += "Price: /price GBPUSD_OTC\nSab ki Price: /allprice\nSignal: /signal GBPUSD_OTC\nSab ka Signal: /allsignal\nList: /otc\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Sirf Is Link Se - OTC Wale:\n\n"
    for p in PAIRS:
        msg += p + "\n"
    msg += "\nLink: https://m.pocketoption.com/en/cabinet/try-demo/"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki Price Sirf Is Link Se dekh raha hun - 8.2 wali galti fix hai...")
    price = get_price_sirf_is_link_se(pair)
    if price:
        await update.message.reply_text(f"{pair}\nPrice: {price}\nSource: Sirf Is Link Se - https://m.pocketoption.com/en/cabinet/try-demo/\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} Is Link Se Sahi Price nahi mili.\n8.2 wali galat price nahi di.\nLink khud khol kar dekho: https://m.pocketoption.com/en/cabinet/try-demo/")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ki Price Sirf Is Link Se le raha hun - 8.2 wali galti fix hai...")
    prices = get_all_sirf_is_link_se()
    msg = "Sab OTC Prices - Sirf Is Link Se - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]}\n"
        else:
            msg += f"{pair} : Is Link Se Sahi Price Nahi Mili - 8.2 Nahi Dunga\n"
    msg += "\nLink: https://m.pocketoption.com/en/cabinet/try-demo/\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal Sirf Is Link Se dekh raha hun...")
    price1 = get_price_sirf_is_link_se(pair)
    if not price1:
        await update.message.reply_text(f"{pair} Is Link Se nahi mila.")
        return
    time.sleep(2)
    price2 = get_price_sirf_is_link_se(pair)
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
    await update.message.reply_text("Sab OTC ka Signal Sirf Is Link Se dekh raha hun - Ek bar me sab...")
    p1 = get_all_sirf_is_link_se()
    time.sleep(2)
    p2 = get_all_sirf_is_link_se()
    msg = "Sab OTC Signals - Sirf Is Link Se - Ek Bar Me:\n\n"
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
    price = get_price_sirf_is_link_se(text)
    if price:
        await update.message.reply_text(f"{text}\nPrice: {price}\nSource: Sirf Is Link Se")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Sirf Is Link Se - 8.2 Fixed")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
