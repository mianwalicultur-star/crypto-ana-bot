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

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running!"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_data(pair, tf=300, limit=100):
    symbol = pair.upper().replace("_OTC", "_otc")
    if "_otc" not in symbol.lower():
        symbol = symbol + "_otc"
    # User-Agent لازمی ہے - ورنہ Cloudflare 403 دے دیتا ہے
    headers = {
        "Authorization": f"Bearer {OT_API_KEY}",
        "User-Agent": "Mozilla/5.0"
    }
    print(f"Chart se le raha hun: symbol={symbol} tf={tf} key={OT_API_KEY[:12] if OT_API_KEY else 'NONE'}")
    for venue in ["quotex", "otc"]:
        try:
            url = "https://otcharts.com/v1/candles"
            params = {"venue": venue, "symbol": symbol, "tf": tf, "limit": limit}
            r = requests.get(url, headers=headers, params=params, timeout=20)
            print(f"Venue {venue} -> {r.status_code} : {r.text[:600]}")
            try:
                data = r.json()
            except:
                print(f"Venue {venue} JSON nahi hai")
                continue
            candles = []
            if isinstance(data, list):
                candles = data
            elif isinstance(data, dict):
                if "error" in data:
                    print(f"Venue {venue} Error: {data}")
                    continue
                candles = data.get("candles", data.get("data", []))
            if candles:
                print(f"MIL GAYA! Venue {venue} Candles {len(candles)}")
                out = []
                for c in candles:
                    out.append({"close": c.get("close") or c.get("c"), "open": c.get("open"), "high": c.get("high"), "low": c.get("low")})
                return out
        except Exception as e:
            print(f"Venue {venue} Exception: {e}")
            continue
    return []

def get_price(pair):
    candles = get_data(pair, 60, 2)
    if candles:
        return candles[-1].get("close")
    return None

def check_signal(candles):
    closes = [float(c.get("close")) for c in candles if c.get("close")]
    if len(closes) < 20:
        return None, 0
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
    if avg_loss == 0:
        rsi = 100
    else:
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
    if rsi < 30 and closes[-1] > closes[-2]:
        return "BUY", rsi
    if rsi > 70 and closes[-1] < closes[-2]:
        return "SELL", rsi
    return None, rsi

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("OTC Signal Bot tayar hai!\n\nPrice: /price EURUSD_OTC\nSignal: /signal EURUSD_OTC\nList: /otc")

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Free Chart Pairs:\n\nEURUSD_OTC\nGBPUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nBTCUSD_OTC\n\n/price EURUSD_OTC")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "EURUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka live price le raha hun...")
    price = get_price(pair)
    if price:
        await update.message.reply_text(f"{pair}\nLive Price: {price}")
    else:
        await update.message.reply_text(f"{pair} nahi mila. Logs check karo.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "EURUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal check ho raha hai...")
    candles = get_data(pair, 300, 100)
    sig, rsi = check_signal(candles)
    price = get_price(pair)
    if sig:
        await update.message.reply_text(f"{pair}\nPrice: {price}\nSignal: {sig}\nRSI: {rsi:.1f}")
    else:
        await update.message.reply_text(f"{pair}\nPrice: {price}\nRSI: {rsi:.1f}\nAbhi koi signal nahi.")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    price = get_price(text)
    if price:
        await update.message.reply_text(f"{text}\nLive Price: {price}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started...")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
