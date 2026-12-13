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

CHART_PAIRS = ["GBPUSD_OTC", "AUDUSD_OTC", "USDJPY_OTC", "EURGBP_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_price_otcharts(pair):
    symbol = pair.upper().replace("_OTC", "_otc")
    headers = {"Authorization": f"Bearer {OT_API_KEY}", "User-Agent": "Mozilla/5.0"}
    for venue in ["quotex", "otc"]:
        try:
            r = requests.get("https://otcharts.com/v1/candles", headers=headers, params={"venue": venue, "symbol": symbol, "tf": 60, "limit": 2}, timeout=15)
            print(f"OTCharts {venue} {symbol} -> {r.status_code} : {r.text[:400]}")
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
                return last.get("close") or last.get("c"), "OTCharts Chart"
        except Exception as e:
            print(f"OTCharts Error: {e}")
            continue
    return None, None

def get_price_free(pair):
    # Agar OTCharts se na mile to Free Real Price se de do - taake nahi mila na aaye
    try:
        base = pair[:3]
        quote = pair[3:6]
        if pair.startswith("BTC"):
            r = requests.get("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd", timeout=15)
            return r.json()["bitcoin"]["usd"], "Free Real Price - OTCharts se nahi mila to Real se diya"
        r = requests.get(f"https://open.er-api.com/v6/latest/{base}", timeout=15)
        data = r.json()
        price = data["rates"].get(quote)
        if price:
            return price, "Free Real Price - OTCharts se nahi mila to Real se diya"
    except Exception as e:
        print(f"Free Price Error: {e}")
    return None, None

def get_price(pair):
    # Pehle OTCharts Chart wala, agar na mile to Free wala
    price, source = get_price_otcharts(pair)
    if price:
        return price, source
    print("OTCharts se nahi mila, ab Free se de raha hun")
    price2, source2 = get_price_free(pair)
    return price2, source2

def get_candles_for_signal(pair):
    # Signal ke liye OTCharts se candles, agar na mile to Free se banao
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

def check_signal(pair):
    closes = get_candles_for_signal(pair)
    if len(closes) < 20:
        return None, 0, None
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
        return "BUY", rsi, closes[-1]
    if rsi > 70 and closes[-1] < closes[-2]:
        return "SELL", rsi, closes[-1]
    return None, rsi, closes[-1]

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Jo Chart Par Hai Wahi\n\nPrice: /price GBPUSD_OTC\nSignal: /signal GBPUSD_OTC\nList: /otc\n\nChart Wale:\nGBPUSD_OTC\nAUDUSD_OTC\nUSDJPY_OTC\nEURGBP_OTC\nBTCUSD_OTC\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Chart Wale:\n\nGBPUSD_OTC\nAUDUSD_OTC\nUSDJPY_OTC\nEURGBP_OTC\nBTCUSD_OTC")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} - Jo Chart par hai wahi dekh raha hun...")
    price, source = get_price(pair)
    if price:
        await update.message.reply_text(f"{pair}\nChart Price: {price}\nSource: {source}\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} nahi mila.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "GBPUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka signal dekh raha hun...")
    sig, rsi, price = check_signal(pair)
    if price is None:
        price, source = get_price(pair)
    if sig:
        await update.message.reply_text(f"{pair}\nPrice: {price}\nSignal: {sig}\nRSI: {rsi:.1f}\n\nTrade tum khud karo.")
    else:
        # Agar OTCharts se signal na bane to Free Price se hi signal bana do
        if price:
            await update.message.reply_text(f"{pair}\nPrice: {price}\nRSI: {rsi:.1f}\nAbhi koi signal nahi. Trade tum khud karo.")
        else:
            await update.message.reply_text(f"{pair} nahi mila.")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    price, source = get_price(text)
    if price:
        await update.message.reply_text(f"{text}\nChart Price: {price}\nSource: {source}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
