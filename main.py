
import os
import logging
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

# OTCharts کی اپنی لائبریری - pip install otcharts
try:
    from otcharts import Client
    otc_client = Client()
except Exception as e:
    otc_client = None
    print(f"otcharts Client Error: {e}")

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# Free میں صرف یہ 5 Pairs کھلتے ہیں - اسی لنک کے چارٹ والے
FREE_PAIRS = ["EURUSD_otc", "GBPUSD_otc", "USDJPY_otc", "AUDUSD_otc", "BTCUSD_otc"]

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
    # EURUSD_OTC -> EURUSD_otc - OTCharts والا صحیح نام
    symbol = pair.upper().replace("_OTC", "_otc").replace("-OTC", "_otc")
    if "_otc" not in symbol.lower():
        symbol = symbol + "_otc"
    print(f"Chart se le raha hun: {symbol} tf={tf}")
    try:
        # پہلے Quotex والی بک، پھر Pocket Option والی بک
        for venue in ["quotex", "otc"]:
            try:
                bars = list(otc_client.candles(venue, symbol, tf=tf, limit=limit))
                print(f"Venue {venue} Symbol {symbol} -> Candles {len(bars)}")
                if bars:
                    candles = []
                    for b in bars:
                        candles.append({"close": b.close, "open": b.open, "high": b.high, "low": b.low, "time": b.time})
                    return candles
            except Exception as e:
                print(f"Venue {venue} Error: {e}")
                continue
        return []
    except Exception as e:
        print(f"get_data Error: {e}")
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
    msg = "OTC Signal Bot tayar hai! Isi link ke chart se price lega.\n\n"
    msg += "Price: /price EURUSD_OTC\nSignal: /signal EURUSD_OTC\nList: /otc\n\n"
    msg += "Free me sirf ye 5 chalenge:\nEURUSD_OTC\nGBPUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nBTCUSD_OTC"
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Free Chart Pairs (Isi Link Wale):\n\nEURUSD_OTC\nGBPUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nBTCUSD_OTC\n\nIstamal:\n/price EURUSD_OTC\n/signal EURUSD_OTC"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "EURUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka live price isi link ke chart se le raha hun...")
    price = get_price(pair)
    if price:
        await update.message.reply_text(f"{pair}\nLive Price: {price}\nSource: OTCharts Chart")
    else:
        await update.message.reply_text(f"{pair} nahi mila. Free me sirf 5 pairs hain. /otc likho.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "EURUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka 5 minute wala signal isi link ke chart se check ho raha hai...")
    candles = get_data(pair, 300, 100)
    sig, rsi = check_signal(candles)
    price = get_price(pair)
    if sig:
        await update.message.reply_text(f"{pair}\nPrice: {price}\nTime: 5 Minute\nSignal: {sig}\nRSI: {rsi:.1f}")
    else:
        await update.message.reply_text(f"{pair}\nPrice: {price}\nRSI: {rsi:.1f}\nAbhi koi signal nahi hai.")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    price = get_price(text)
    if price:
        await update.message.reply_text(f"{text}\nLive Price: {price}\nSignal ke liye: /signal {text}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started...")
    print(f"otcharts Client: {'OK' if otc_client else 'FAIL'}")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
