import os
import requests
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = "5148654366"

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Live Hai - 3-5 Same Direction / 6 Reversal"

prev_data = {"signalUp": False, "signalDown": False, "exness_open": 0}

def get_okx_candle():
    try:
        url = "https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar=5m&limit=2"
        r = requests.get(url, timeout=10).json()
        curr = r['data'][0]
        return float(curr[1]), float(curr[4])
    except:
        return 0, 0

def get_okx_spot_price():
    try:
        url = "https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT"
        r = requests.get(url, timeout=10).json()
        return float(r['data'][0]['last'])
    except:
        return 0

def get_exness_price():
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", timeout=8).json()
        if 'price' in r and float(r['price']) > 0:
            return float(r['price'])
    except:
        pass
    try:
        r = requests.get("https://data-asg.goldprice.org/dbXRates/USD", timeout=8).json()
        price = float(r['items'][0]['currUSD'])
        if price > 0:
            return price
    except:
        pass
    spot = get_okx_spot_price()
    if spot > 0:
        return spot
    return 0

def make_signal_text(title="5 MIN AUTO SIGNAL"):
    okx_open, okx_close = get_okx_candle()
    exness_close = get_exness_price()
    exness_open = prev_data["exness_open"] if prev_data["exness_open"] != 0 else exness_close

    if okx_close == 0 or exness_close == 0:
        return f"{title}\nIshara: WAIT - Rate nahi mil raha\nOKX: {okx_close}\nExness: {exness_close}"

    diff = okx_close - exness_close
    absDiff = abs(diff)

    # --- NAYA LOGIC: 3-5 SAME, 6+ REVERSAL, <3 NO TRADE ---
    ishara = "NO TRADE ⛔"
    reason = "Faraq 3$ se kam hai, market me taqat nahi"

    if absDiff < 3:
        ishara = "NO TRADE ⛔"
        reason = f"Faraq {diff:.2f}$ hai, 3$ se kam hai - Trade mat lo"

    elif absDiff >= 3 and absDiff < 6:
        # SAME DIRECTION - 3 se 5 ke beech
        if diff > 0:
            ishara = "BUY - SAME DIRECTION 🟢"
            reason = f"Faraq {diff:.2f}$ hai (3-5 ke beech), OKX upar ja raha hai, Upar ke sath jao - BUY"
        else:
            ishara = "SELL - SAME DIRECTION 🔴"
            reason = f"Faraq {diff:.2f}$ hai (3-5 ke beech), OKX neeche ja raha hai, Neeche ke sath jao - SELL"

    elif absDiff >= 6:
        # REVERSAL - 6 se upar
        if diff > 0:
            ishara = "SELL - REVERSAL 🔻"
            reason = f"Faraq {diff:.2f}$ hai (6+), OKX bohat upar hai, Ab neeche aayega - SELL Reversal"
        else:
            ishara = "BUY - REVERSAL 🔺"
            reason = f"Faraq {diff:.2f}$ hai (6+), OKX bohat neeche hai, Ab upar jayega - BUY Reversal"

    # WIN Check
    prevSignalUp = prev_data["signalUp"]
    prevSignalDown = prev_data["signalDown"]
    exnessGreen = exness_close > exness_open
    exnessRed = exness_close < exness_open
    reverseWin = (prevSignalUp and exnessRed) or (prevSignalDown and exnessGreen)
    if reverseWin:
        ishara = ishara + " - WIN ✅"

    prev_data["signalUp"] = diff > 6
    prev_data["signalDown"] = diff < -6
    prev_data["exness_open"] = exness_close

    return f"""{title}
OKX: {okx_close:.2f}
Exness: {exness_close:.2f}
Faraq: {diff:.2f} $

OKX Candle M5:
Open: {okx_open:.2f}
Close: {okx_close:.2f}

Ishara: {ishara}
Wajah: {reason}"""

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot Live Hai!\n\nLogic:\n3-5$ = SAME DIRECTION\n6$+ = REVERSAL\n<3$ = NO TRADE\n\nCommands:\n/test\n/market\n/gold\n/signal")

async def test_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx = get_okx_candle()
    ex = get_exness_price()
    await update.message.reply_text(f"TEST:\nBot: ONLINE ✅\nOKX: {okx:.2f}\nExness: {ex:.2f}\nFaraq: {okx-ex:.2f} $\nLogic: 3-5 Same / 6+ Reversal / <3 No Trade")

async def market_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx = get_okx_candle()
    await update.message.reply_text(f"Market KHULI Hai ✅\nOKX Gold: {okx:.2f}" if okx>0 else "Rate nahi mil raha")

async def gold_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx = get_okx_candle()
    ex = get_exness_price()
    await update.message.reply_text(f"GOLD\nOKX: {okx:.2f}\nExness: {ex:.2f}\nFaraq: {okx-ex:.2f} $")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(make_signal_text("SIGNAL CHECK"))

async def auto_signal(context: ContextTypes.DEFAULT_TYPE):
    try:
        text = make_signal_text("5 MIN AUTO SIGNAL")
        await context.bot.send_message(chat_id=CHAT_ID, text=text)
    except Exception as e:
        print(f"Auto Error: {e}")

if __name__ == "__main__":
    from threading import Thread
    Thread(target=lambda: app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))).start()
    app_bot = ApplicationBuilder().token(TOKEN).build()
    app_bot.add_handler(CommandHandler("start", start))
    app_bot.add_handler(CommandHandler("test", test_cmd))
    app_bot.add_handler(CommandHandler("market", market_cmd))
    app_bot.add_handler(CommandHandler("gold", gold_cmd))
    app_bot.add_handler(CommandHandler("signal", signal_cmd))
    if app_bot.job_queue:
        app_bot.job_queue.run_repeating(auto_signal, interval=300, first=10)
    print("Bot Started...")
    app_bot.run_polling()
