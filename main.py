import asyncio
import requests
import os
import threading
from flask import Flask
from telegram import Bot

# --- YAHAN APNA NAYA TOKEN LIKHNA HAI ---
TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = 5148654366

# --- FREE RENDER KE LIYE PORT ---
app = Flask(__name__)

@app.route('/')
def home():
    return "Gold Bot ON hai"

def run_flask():
    port = int(os.environ.get('PORT', 10000))
    app.run(host='0.0.0.0', port=port)

threading.Thread(target=run_flask, daemon=True).start()

# --- GOLD BOT ---
async def check_gold():
    bot = Bot(token=TOKEN)
    await bot.send_message(chat_id=CHAT_ID, text="Assalam-o-Alaikum Romi! Gold Bot ON ho gaya hai. Free wala chal raha hai.")
    last_price = 0
    while True:
        try:
            r = requests.get("https://data-asg.goldprice.org/dbXRates/USD", timeout=10).json()
            price_usd = r['items'][0]['curr']
            price_pkr = round(price_usd * 280)
            if abs(price_pkr - last_price) > 500:
                await bot.send_message(chat_id=CHAT_ID, text=f"Gold Update: 1 Tola = {price_pkr} PKR")
                last_price = price_pkr
        except Exception as e:
            print("Error:", e)
        await asyncio.sleep(300)

if __name__ == "__main__":
    asyncio.run(check_gold())
