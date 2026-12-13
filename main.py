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

# Jo Chart par hai wahi - Koi Broker nahi
# Apne Free wale 5 yahan likh do - jo Chart par nazar aate hain
CHART_PAIRS = ["GBPUSD_OTC", "AUDUSD_OTC", "USDJPY_OTC", "EURGBP_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running - Jo Chart Par Hai Wahi"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_data(pair, tf=300, limit=100):
    # Pair se sirf Symbol banao - Broker ka naam nahi
    symbol = pair.upper().replace("_OTC", "_otc")
    if "_otc" not in symbol.lower():
        symbol = symbol + "_otc"
    headers = {"Authorization": f"Bearer {OT_API_KEY}", "User-Agent": "Mozilla/5.0"}
    print(f"Chart par jo hai wahi dekh raha hun: {symbol}")
    # Chart par jo Book khuli hai, wahi mil jayegi - dono try karo, jo mile wahi Chart wala hai
    for venue in ["quotex", "otc", "iq", "binodex"]:
        try:
            r = requests.get("https://otcharts.com/v1/candles", headers=headers, params={"venue": venue, "symbol": symbol, "tf": tf, "limit": limit}, timeout=20)
            print(f"Chart Check {venue} -> {r.status_code}")
            try:
                data = r.json()
            except:
                continue
            candles = []
            if isinstance(data, list):
                candles = data
            elif isinstance(data, dict):
                if "error" in data:
                    continue
                candles = data.get("candles", data.get("data", []))
            if candles:
                print(f"Chart par ye mila: {venue} {symbol} - {len(candles)} candles")
                out = []
                for c in candles:
                    out.append({"close": c.get("close") or c.get("c")})
                return out
        except Exception as e:
            print(f"Error: {e}")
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
    msg = "Bot - Jo Chart Par Hai Wahi Batayega\nKoi Specific Broker Nahi\n\n"
    msg += "Price: /price " + CHART_PAIRS[0] + "\nSignal: /signal " + CHART_PAIRS[0] + "\nList: /otc\n\nChart Wale Pairs:\n"
    for p in CHART_PAIRS:
        msg += p + "\n"
    msg += "\nTrade tum khud karoge, main sirf dekh kar bataunga."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Jo Chart Par Hai Wahi:\n\n"
    for p in CHART_PAIRS:
        msg += p + "\n"
    msg += "\n/price " + CHART_PAIRS[0]
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = CHART_PAIRS[0]
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    if pair not in CHART_PAIRS:
        await update.message.reply_text("Ye Chart par nahi hai.\nJo Chart par hain:\n" + "\n".join(CHART_PAIRS))
        return
    await update.message.reply_text(f"{pair} - Jo Chart par hai wahi dekh raha hun...")
    price = get_price(pair)
    if price:
        await update.message.reply_text(f"{pair}\nChart Price: {price}\n\nYe wahi hai jo Chart par chal raha hai. Trade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair} nahi mila. Chart par check karo.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = CHART_PAIRS[0]
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    if pair not in CHART_PAIRS:
        await update.message.reply_text("Ye Chart par nahi hai.")
        return
    await update.message.reply_text(f"{pair} - Jo Chart par hai wahi ka signal dekh raha hun...")
    candles = get_data(pair, 300, 100)
    sig, rsi = check_signal(candles)
    price = get_price(pair)
    if sig:
        await update.message.reply_text(f"{pair}\nChart Price: {price}\nSignal: {sig}\nRSI: {rsi:.1f}\n\nTrade tum khud karo.")
    else:
        await update.message.reply_text(f"{pair}\nChart Price: {price}\nRSI: {rsi:.1f}\nAbhi koi signal nahi.")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    if text not in CHART_PAIRS:
        return
    price = get_price(text)
    if price:
        await update.message.reply_text(f"{text}\nChart Price: {price}")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Jo Chart Par Hai Wahi")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
