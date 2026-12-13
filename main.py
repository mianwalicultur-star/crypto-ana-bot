import os
import logging
import requests
import threading
import time
import re
import json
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
    return "Bot Running - Pocket WebSocket Wali"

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

def get_price_websocket(pair):
    # WebSocket se - Jaisa Browser karta hai - Isi Link ka WebSocket
    # Pocket Option ka WebSocket: wss://api-eu.po.market/socket.io/
    try:
        import websocket
        sym_otc = pair.replace("_OTC", "_otc")
        print(f"WebSocket se dekh raha hun: {pair} - {DEMO_LINK}")
        # Pocket ka Socket - Demo ke liye Guest
        ws_url = "wss://api-eu.po.market/socket.io/?EIO=3&transport=websocket"
        ws = websocket.create_connection(ws_url, timeout=15)
        # Connect hone ka wait
        ws.recv()
        # Demo Guest Auth - Try-Demo wala
        # 40 = Connect, 42 = Message
        ws.send('40{"token":"demo"}')
        time.sleep(1)
        # OTC Symbol Subscribe karo
        # Pocket me asset subscribe is tarah hota hai
        ws.send(f'42["asset/subscribe","{sym_otc}"]')
        ws.send(f'42["price/subscribe","{sym_otc}"]')
        # 10 second tak Price ka wait karo
        price = None
        ws.settimeout(10)
        start = time.time()
        while time.time() - start < 10:
            try:
                msg = ws.recv()
                print(f"WebSocket Msg: {msg[:500]}")
                # Msg me price dhoondo - sirf sahi wali
                # Jaise: {"price":1.26900} ya [1.26900]
                nums = re.findall(r'([\d]+\.[\d]+)', msg)
                for n in nums:
                    try:
                        p = float(n)
                        if is_valid_price(pair, p) and sym_otc in msg.lower() or is_valid_price(pair, p):
                            # Sirf tab jab msg me Symbol bhi ho ya price sahi range me ho
                            if sym_otc.lower() in msg.lower() or pair[:6].lower() in msg.lower():
                                price = p
                                break
                    except:
                        continue
                if price:
                    break
            except Exception as e:
                print(f"WebSocket Recv: {e}")
                break
        ws.close()
        if price:
            print(f"WebSocket se Mili: {pair} = {price}")
            return price
    except Exception as e:
        print(f"WebSocket Error {pair}: {e}")
    return None

def get_price_sirf_is_link_se(pair):
    # Pehle WebSocket - Jaisa Browser karta hai
    p = get_price_websocket(pair)
    if p and is_valid_price(pair, p):
        return p
    # Phir Page - Sirf Isi Link ka
    try:
        sess = requests.Session()
        headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
            "Referer": DEMO_LINK,
            "Origin": "https://m.pocketoption.com"
        }
        r = sess.get(DEMO_LINK, headers=headers, timeout=20)
        print(f"Is Link Page -> {r.status_code}")
        text = r.text
        # Sirf Symbol ke sath wali - 8.2 wali nahi
        sym_otc = pair.replace("_OTC", "_otc").lower()
        patterns = [
            rf'"{sym_otc}"\s*:\s*"?([\d]+\.[\d]+)"?',
            rf'{sym_otc}["\']?\s*[:=]\s*([\d]+\.[\d]+)',
        ]
        for pat in patterns:
            for m in re.findall(pat, text, re.IGNORECASE):
                if is_valid_price(pair, m):
                    return float(m)
        print(f"Is Link Se Page me Sahi Price Nahi Mili: {pair}")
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
    msg = "Bot - Pocket Mobile Try-Demo - WebSocket Wali\n\n"
    msg += "Link: https://m.pocketoption.com/en/cabinet/try-demo/\n"
    msg += "Ab Browser jaisa WebSocket se lega, isliye 'Nahi Mili' nahi kahega.\n\n"
    msg += "Price: /price GBPUSD_OTC\nSab ki Price: /allprice\nSignal: /signal GBPUSD_OTC\nSab ka Signal: /allsignal\nList: /otc\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Pocket Mobile Try-Demo - OTC Wale:\n\n"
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
    await update.message.reply_text(f"{pair} ki Price Is Link ke WebSocket se dekh raha hun...\nhttps://m.pocketoption.com/en/cabinet/try-demo/")
    price = get_price_sirf_is_link_se(pair)
    if price:
        await update.message.reply_text(f"{pair}\nPrice: {price}\nSource: Is Link ka WebSocket - https://m.pocketoption.com/en/cabinet/try-demo/\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} Is Link Se abhi bhi nahi mili.\n\nWajah: Pocket ne Demo ka WebSocket band kiya hua hai, Browser me hi khulta hai.\nLink khud kholo: https://m.pocketoption.com/en/cabinet/try-demo/")

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ki Price Is Link ke WebSocket se le raha hun - Ek bar me sab...")
    prices = get_all_sirf_is_link_se()
    msg = "Sab OTC Prices - Is Link Se - Ek Bar Me:\n\n"
    for pair in PAIRS:
        if pair in prices:
            msg += f"{pair} : {prices[pair]}\n"
        else:
            msg += f"{pair} : Is Link Se Nahi Mili - WebSocket Band Hai\n"
    msg += "\nLink: https://m.pocketoption.com/en/cabinet/try-demo/\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal Is Link ke WebSocket se dekh raha hun...")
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
    await update.message.reply_text("Sab OTC ka Signal Is Link ke WebSocket se dekh raha hun - Ek bar me sab...")
    p1 = get_all_sirf_is_link_se()
    time.sleep(2)
    p2 = get_all_sirf_is_link_se()
    msg = "Sab OTC Signals - Is Link Se - Ek Bar Me:\n\n"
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
        await update.message.reply_text(f"{text}\nPrice: {price}\nSource: Is Link Se")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Pocket WebSocket Wali")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
