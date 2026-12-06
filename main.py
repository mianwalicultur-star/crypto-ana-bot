import os
import requests
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# --- APNI ID YAHAN DALO ---
TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = "5148654366"
LIMIT = 6.0

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Live Hai - OKX vs Exness 6 Dollar Reversal M5"

prev_data = {"signalUp": False, "signalDown": False, "exness_open": 0}

def get_okx_candle():
    try:
        url = "https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar=5m&limit=2"
        r = requests.get(url, timeout=10).json()
        curr = r['data'][0]
        return float(curr[1]), float(curr[4])  # open, close
    except:
        return 0, 0

def get_exness_price():
    try:
        url = "https://data-asg.goldprice.org/dbXRates/USD"
        r = requests.get(url, timeout=10).json()
        return float(r['items'][0]['currUSD'])
    except:
        return 0

def make_signal_text(title="5 MIN AUTO SIGNAL"):
    okx_open, okx_close = get_okx_candle()
    exness_close = get_exness_price()
    exness_open = prev_data["exness_open"] if prev_data["exness_open"] != 0 else exness_close

    if okx_close == 0 or exness_close == 0:
        return f"{title}\nIshara: WAIT - Rate nahi mil raha"

    diff = okx_close - exness_close
    signalUp = diff > LIMIT
    signalDown = diff < -LIMIT

    prevSignalUp = prev_data["signalUp"]
    prevSignalDown = prev_data["signalDown"]
    exnessGreen = exness_close > exness_open
    exnessRed = exness_close < exness_open
    reverseWin = (prevSignalUp and exnessRed) or (prevSignalDown and exnessGreen)

    ishara = "WAIT"
    reason = "Faraq 6$ se kam hai, koi signal nahi"
    if signalUp:
        ishara = "SELL - 6+ UP 🔻"
        reason = "OKX upar hai, Exness peeche hai, Reverse neeche aayega"
    elif signalDown:
        ishara = "BUY - 6+ DOWN 🔺"
        reason = "OKX neeche hai, Exness upar hai, Reverse upar aayega"

    if reverseWin:
        ishara = ishara + " - WIN ✅"
        reason = reason + " | Agli candle me Reverse ho gaya - WIN"

    prev_data["signalUp"] = signalUp
    prev_data["signalDown"] = signalDown
    prev_data["exness_open"] = exness_close

    return f"""{title}
OKX: {okx_close:.2f}
Exness: {exness_close:.2f}
Faraq: {diff:.2f} $

OKX Candle M5:
Open: {okx_open:.2f}
Close: {okx_close:.2f}

Exness Candle M5:
Open: {exness_open:.2f}
Close: {exness_close:.2f}

Ishara: {ishara}
Wajah: {reason}"""

# --- SARI COMMANDS ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot Live Hai! OKX vs Exness 6$ Reversal M5 ON hai.\n\nCommands:\n/test - Bot check\n/market - Market khuli ya band\n/gold - Live Gold Rate\n/signal - Abhi ka signal\n\nAuto signal har 5 min me khud aayega.")

async def test_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    okx_open, okx_close = get_okx_candle()
    ex = get_exness_price()
    status = "ONLINE ✅" if okx_close > 0 else "OFFLINE ❌"
    await update.message.reply_text(f"TEST RESULT:\nBot: {status}\nOKX: {okx_close:.2f}\nExness: {ex:.2f}\nStrategy: 6$ Reversal M5\nAuto: Har 5 Min ON hai")

async def market_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx = get_okx_candle()
    if okx > 0:
        await update.message.reply_text(f"Market KHULI Hai ✅\nOKX Gold: {okx:.2f}\nTimeframe: M5")
    else:
        await update.message.reply_text("Market BAND / Rate nahi mil raha ❌\nThodi dair wait karo.")

async def gold_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx = get_okx_candle()
    ex = get_exness_price()
    diff = okx - ex
    await update.message.reply_text(f"GOLD LIVE RATE\nOKX: {okx:.2f}\nExness: {ex:.2f}\nFaraq: {diff:.2f} $\nLimit: 6.0 $")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(make_signal_text("SIGNAL CHECK - 6$ REVERSAL M5"))

async def auto_signal(context: ContextTypes.DEFAULT_TYPE):
    try:
        text = make_signal_text("5 MIN AUTO SIGNAL - 6$ REVERSAL")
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
    print("Bot Started - M5 Auto...")
    app_bot.run_polling()
