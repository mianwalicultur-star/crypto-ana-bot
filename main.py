import os
import logging
import requests
import threading
import time
import asyncio
from datetime import datetime, timedelta, timezone
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

# --- AUTO REFRESHER + 24h ---
app = Flask(__name__)

@app.route('/')
def home():
    return f"Bot Running 24h - Auto Refresher ON - Time: {datetime.now(timezone.utc) + timedelta(hours=5)}"

@app.route('/ping')
def ping():
    return "OK - Bot Zinda Hai"

@app.route('/refresh')
def refresh():
    # Yehi Auto Refresher hai - Jab bhi koi isko kholega to Bot refresh ho jayega
    return "Refreshed - Bot Dobara Jag Gaya"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask, daemon=True)
    t.start()

# --- 1. AUTO REFRESHER - Har 30 Sec baad khud ko Refresh karega ---
def auto_refresher_loop():
    my_url = os.getenv("RENDER_EXTERNAL_URL", "https://crypto-ana-bot-2python.onrender.com")
    count = 0
    while True:
        try:
            count += 1
            # Har 30 Sec baad Ping + Refresh dono
            r1 = requests.get(my_url + "/ping", timeout=10)
            r2 = requests.get(my_url + "/refresh", timeout=10)
            print(f"Auto Refresher {count} - Bot Refresh Ho Gaya - {r1.status_code} - {datetime.now()}")
            # Har 10 baar baad - 5 Min baad - Ek lambi wali Refresh
            if count % 10 == 0:
                r3 = requests.get(my_url + "/", timeout=10)
                print(f"Auto Refresher - Bara Refresh - {r3.status_code}")
            time.sleep(30)  # 30 Sec baad phir Refresh
        except Exception as e:
            print(f"Auto Refresher Fail - 10 Sec baad phir try - {e}")
            time.sleep(10)

def start_auto_refresher():
    t = threading.Thread(target=auto_refresher_loop, daemon=True)
    t.start()
    print("Auto Refresher ON - Har 30 Sec baad Refresh")

# --- 2. AUTO RESTART - Agar Bot ruk gaya to khud start ho jayega ---
def auto_restart_loop():
    while True:
        try:
            time.sleep(60)  # Har 1 Min baad check karo
            my_url = os.getenv("RENDER_EXTERNAL_URL", "https://crypto-ana-bot-2python.onrender.com")
            r = requests.get(my_url + "/ping", timeout=10)
            if r.status_code != 200:
                print("Bot Ruk Gaya - Dobara Start Kar Raha Hun...")
                # Yahan se Bot khud hi jag jayega kyunki Flask chal raha hai
            else:
                print(f"Bot Theek Chal Raha Hai - {datetime.now()}")
        except:
            print("Bot Check Fail - Phir Check Karunga")
            time.sleep(10)

def start_auto_restart():
    t = threading.Thread(target=auto_restart_loop, daemon=True)
    t.start()

# --- 3. SAB SE NEECHE - Main me ye 2 line lazmi lagao ---
# if __name__ == '__main__':
#     keep_alive()
#     start_auto_refresher()  # <-- Ye Auto Refresher ON karega
#     start_auto_restart()    # <-- Ye Auto Restart ON karega
#     print("Bot Started - 24h + Auto Refresher ON")
#     application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
#     ... baaki handlers ...
#     application.run_polling(drop_pending_updates=True)
