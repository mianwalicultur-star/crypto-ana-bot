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

# صحیح BASE_URL - api.otcharts.com نہیں، otcharts.com ہے
BASE_URL = "https://otcharts.com"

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

def get_candles(broker, pair, timeframe="5m", limit=100):
    try:
        # Quotex کے لیے venue=quotex, Pocket Option کے لیے venue=otc
        venue = "quotex" if broker == "quotex" else "otc"
        # Symbol ایسا ہونا چاہیے: EURUSD_otc
        symbol = pair.lower()  # EURUSD_OTC -> eurusd_otc
        # timeframe: 5m -> 300 seconds
        tf_map = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600}
        tf = tf_map.get(timeframe, 300)
        url = f"{BASE_URL}/v1/candles"
        headers = {"Authorization": f"Bearer {OT_API_KEY}"}
        params = {"venue": venue, "symbol": symbol, "tf": tf, "limit": limit}
        r = requests.get(url, headers=headers, params=params, timeout=15)
        print("OTCharts Candles:", r.text[:500])
        data = r.json()
        # data list بھی ہو سکتی ہے، dict بھی
        if isinstance(data, list):
            return data
        return data.get("candles", data.get("data", []))
    except Exception as e:
        print("Candles Error:", e)
        return []

def get_live_price(broker, pair):
    try:
        candles = get_candles(broker, pair, "1m", 2)
        if candles and len(candles) > 0:
            last = candles[-1]
            price = last.get("close") or last.get("price") or last.get("c")
            return {"price": price, "close": price}
        return {"error": "no candles"}
    except Exception as e:
        return {"error": str(e)}

def check_signal(candles):
    closes = []
    for c in candles:
        v = c.get("close") or c.get("c") or c.get("price")
        if v:
            closes.append(float(v))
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
    last_close = closes[-1]
    prev_close = closes[-2]
    if rsi < 30 and last_close > prev_close:
        return "BUY ✅", rsi
    if rsi > 70 and last_close < prev_close:
        return "SELL 🔴", rsi
    return None, rsi

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "OTC Signal Bot تیار ہے!\n\n"
    msg += "📊 پرائس کے لیے:\n`/price EURUSD_OTC`\n\n"
    msg += "📈 سگنل کے لیے:\n`/signal EURUSD_OTC`\n\n"
    msg += "📋 لسٹ کے لیے:\n`/otc`\n\n"
    msg += "آپ صرف `EURUSD_OTC` بھی لکھ سکتے ہو۔"
    await update.message.reply_text(msg, parse_mode="Markdown")

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "📋 **OTC Pairs - Quotex:**\n\nEURUSD_OTC\nGBPUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nUSDCAD_OTC\nEURGBP_OTC\nGBPJPY_OTC\n\nاستعمال:\n`/price EURUSD_OTC`\n`/signal EURUSD_OTC`"
    await update.message.reply_text(msg, parse_mode="Markdown")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        parts = update.message.text.split()
        broker = "quotex"
        pair = "EURUSD_OTC"
        if len(parts) >= 2 and "_OTC" in parts[1].upper():
            pair = parts[1].upper()
        elif len(parts) >= 3:
            broker = parts[1].lower()
            pair = parts[2].upper()
        await update.message.reply_text(f"🔍 {pair} کا لائیو پرائس لے رہا ہوں...")
        data = get_live_price(broker, pair)
        price = data.get("price") or data.get("close")
        if price:
            msg = f"📊 **{pair}**\n\n💰 **Live Price:** `{price}`\n🏦 **Broker:** {broker}\n🕐 **Source:** OTCharts Live"
            await update.message.reply_text(msg, parse_mode="Markdown")
        else:
            await update.message.reply_text(f"❌ {pair} نہیں ملا۔ API جواب: {str(data)[:200]}")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        parts = update.message.text.split()
        broker = "quotex"
        pair = "EURUSD_OTC"
        if len(parts) >= 2 and "_OTC" in parts[1].upper():
            pair = parts[1].upper()
        elif len(parts) >= 3:
            broker = parts[1].lower()
            pair = parts[2].upper()
        await update.message.reply_text(f"🔍 {broker} - {pair} کا 5 منٹ والا سگنل چیک ہو رہا ہے...")
        candles = get_candles(broker, pair, "5m", 100)
        sig, rsi = check_signal(candles)
        pdata = get_live_price(broker, pair)
        price = pdata.get("price") or pdata.get("close") or "N/A"
        if sig:
            msg = f"📊 **{pair}**\n\n💰 **Price:** `{price}`\n⏰ **Time:** 5 Minute\n📈 **Signal:** **{sig}**\n📊 **RSI:** {rsi:.1f}\n🏦 **Broker:** {broker}"
            await update.message.reply_text(msg, parse_mode="Markdown")
        else:
            msg = f"⏳ **{pair}**\n\n💰 Price: `{price}`\n📊 RSI: {rsi:.1f}\n❌ ابھی کوئی سگنل نہیں ہے۔"
            await update.message.reply_text(msg, parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        pair = update.message.text.strip().upper()
        if not pair.endswith("_OTC"):
            return
        data = get_live_price("quotex", pair)
        price = data.get("price") or data.get("close")
        if price:
            await update.message.reply_text(f"📊 **{pair}**\n💰 Live Price: `{price}`\n🏦 Broker: Quotex OTC\n\nسگنل کے لیے لکھو: `/signal {pair}`", parse_mode="Markdown")
    except:
        pass

if __name__ == '__main__':
    keep_alive()
    print("Bot Started...")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
