import os
import logging
import requests
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")
OT_API_KEY = os.getenv("OTCHARTS_API_KEY")

PAIRS = ["GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running - Dono Wali"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_otc_price(pair):
    # 1. OTC Market wali - OTCharts Chart se
    symbol = pair.upper().replace("_OTC", "_otc")
    headers = {"Authorization": f"Bearer {OT_API_KEY}", "User-Agent": "Mozilla/5.0"}
    for venue in ["quotex", "otc"]:
        try:
            r = requests.get("https://otcharts.com/v1/candles", headers=headers, params={"venue": venue, "symbol": symbol, "tf": 60, "limit": 2}, timeout=15)
            print(f"OTC {venue} {symbol} -> {r.status_code} : {r.text[:400]}")
            data = r.json()
            candles = []
            if isinstance(data, list):
                candles = data
            elif isinstance(data, dict):
                if "error" in data:
                    continue
                candles = data.get("candles", data.get("data", []))
            if candles:
                last = candles[-1]
                return last.get("close") or last.get("c")
        except Exception as e:
            print(f"OTC Error: {e}")
            continue
    return None

def get_frankfurter_price(pair):
    # 2. Frankfurter wali - Google wali Real Price - Jaise GBPUSD 1.26900
    try:
        base = pair[:3]
        quote = pair[3:6]
        if pair.startswith("BTC"):
            r = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=15)
            return float(r.json().get("price"))
        r = requests.get(f"https://api.frankfurter.app/latest?from={base}&to={quote}", timeout=15)
        print(f"Frankfurter {pair} -> {r.status_code} : {r.text[:300]}")
        data = r.json()
        if "rates" in data and quote in data["rates"]:
            return data["rates"][quote]
        # Agar Frankfurter na chale to OpenER se
        r2 = requests.get(f"https://open.er-api.com/v6/latest/{base}", timeout=15)
        return r2.json()["rates"].get(quote)
    except Exception as e:
        print(f"Frankfurter Error: {e}")
        return None

def get_otc_candles(pair):
    symbol = pair.upper().replace("_OTC", "_otc")
    headers = {"Authorization": f"Bearer {OT_API_KEY}", "User-Agent": "Mozilla/5.0"}
    for venue in ["quotex", "otc"]:
        try:
            r = requests.get("https://otcharts.com/v1/candles", headers=headers, params={"venue": venue, "symbol": symbol, "tf": 300, "limit": 100}, timeout=15)
            data = r.json()
            candles = []
            if isinstance(data, list):
                candles = data
            elif isinstance(data, dict):
                candles = data.get("candles", data.get("data", []))
            if candles:
                return [float(c.get("close") or c.get("c")) for c in candles if c.get("close") or c.get("c")]
        except:
            continue
    return []

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Dono Wali Price\n\n"
    msg += "1. OTC Market wali - OTCharts Chart se\n"
    msg += "2. Frankfurter wali - Google wali Real Price\n\n"
    msg += "Price: /price GBPUSD_OTC\nSignal: /signal GBPUSD_OTC\nList: /otc\n\n"
    msg += "Trade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Dono Wali Pairs:\n\nGBPUSD_OTC\nEURUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nBTCUSD_OTC\n\n/price GBPUSD_OTC")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki dono wali Price dekh raha hun...")
    otc_price = get_otc_price(pair)
    frank_price = get_frankfurter_price(pair)
    msg = f"{pair}\n\n"
    if otc_price:
        msg += f"1. OTC Market Wali: {otc_price}\nSource: OTCharts Chart\n\n"
    else:
        msg += f"1. OTC Market Wali: Nahi mili - KEY / Book check karo\n\n"
    if frank_price:
        msg += f"2. Frankfurter Wali: {frank_price}\nSource: Frankfurter - Google Wali Real Price\n\n"
    else:
        msg += f"2. Frankfurter Wali: Nahi mili\n\n"
    msg += "Trade tum khud karo."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ki dono wali Price se signal dekh raha hun...")
    otc_price = get_otc_price(pair)
    frank_price = get_frankfurter_price(pair)
    closes = get_otc_candles(pair)
    sig = None
    rsi = 0
    if len(closes) >= 20:
        gains = 0
        losses = 0
        for i in range(1, 15):
            diff = closes[-i] - closes[-i-1]
            if diff > 0:
                gains += diff
            else:
                losses += abs(diff)
        avg_gain = gains / 14
        avg_loss = losses / 14
        rsi = 100 if avg_loss == 0 else 100 - (100 / (1 + (avg_gain / avg_loss)))
        if rsi < 30 and closes[-1] > closes[-2]:
            sig = "BUY"
        elif rsi > 70 and closes[-1] < closes[-2]:
            sig = "SELL"
    msg = f"{pair}\n\n"
    msg += f"1. OTC Market Wali: {otc_price if otc_price else 'Nahi mili'}\n"
    msg += f"2. Frankfurter Wali: {frank_price if frank_price else 'Nahi mili'}\n"
    if sig:
        msg += f"\nSignal (OTC se): {sig}\nRSI: {rsi:.1f}\n\nTrade tum khud karo."
    else:
        msg += f"\nRSI: {rsi:.1f}\nAbhi koi signal nahi.\n\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    otc_price = get_otc_price(text)
    frank_price = get_frankfurter_price(text)
    msg = f"{text}\n\n1. OTC: {otc_price if otc_price else 'Nahi mili'}\n2. Frankfurter: {frank_price if frank_price else 'Nahi mili'}"
    await update.message.reply_text(msg)

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Dono Wali")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
