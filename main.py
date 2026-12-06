import asyncio, requests, os, threading
from flask import Flask
from telegram import Bot

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = 5148654366

# Free Render ke liye Port wala code
app = Flask(__name__)
@app.route('/')
def home():
    return "Gold Bot ON hai"

def run_flask():
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 10000)))

threading.Thread(target=run_flask).start()

async def check_gold():
    bot = Bot(token=TOKEN)
    await bot.send_message(chat_id=CHAT_ID, text="Assalam-o-Alaikum Romi! Gold Bot ON ho gaya hai.")
    last_price = 0
    while True:
        try:
            r = requests.get("https://data-asg.goldprice.org/dbXRates/USD", timeout=10).json()
            price = r['items'][0]['curr'] * 280
            price = round(price)
            if abs(price - last_price) > 500:
                await bot.send_message(chat_id=CHAT_ID, text=f"Gold Update: 1 Tola = {price} PKR")
                last_price = price
        except Exception as e:
            print(e)
        await asyncio.sleep(300)

asyncio.run(check_gold())
