import asyncio, requests
from telegram import Bot

# YAHAN APNA TOKEN LIKHO - Jo tumne upar bheja tha
TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = 5148654366

async def check_gold():
    bot = Bot(token=TOKEN)
    await bot.send_message(chat_id=CHAT_ID, text="Assalam-o-Alaikum Romi! Gold Bot ON ho gaya hai. Ab har 5 minute baad signal dega.")

    while True:
        try:
            # 1. OKX - PAXG 5 Min Candle
            candles = requests.get("https://www.okx.com/api/v5/market/candles?instId=PAXG-USDT&bar=5m&limit=2").json()
            last = candles['data'][1]
            okx_open = float(last[1])
            okx_close = float(last[4])
            okx_price = okx_close

            if okx_close > okx_open:
                is_green = True
                okx_direction = "GREEN - BUY wali"
            else:
                is_green = False
                okx_direction = "RED - SELL wali"

            # 2. Exness jaisa Live Gold - XAUUSD
            exness_data =
