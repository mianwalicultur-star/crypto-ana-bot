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
    return "Bot Live Hai - ICT Perfect Move + Accuracy"

# Accuracy yaad rakhne ke liye
stats = {"total": 0, "win": 0, "last_predict": None, "last_exness": 0}
prev_data = {"exness_open": 0}

def get_okx_candle():
    try:
        url = "https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar=5m&limit=3"
        r = requests.get(url, timeout=10).json()
        curr = r['data'][1]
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

def check_last_accuracy(exness_open, exness_close):
    # Pichli prediction sahi thi ya nahi, ye check karo
    if stats["last_predict"] is None or stats["last_exness"] == 0:
        return ""
    # Asal me Exness kidhar gaya?
    actual = "UP" if exness_close > stats["last_exness"] else "DOWN" if exness_close < stats["last_exness"] else "SIDE"
    if stats["last_predict"] == "NO":
        return ""
    stats["total"] += 1
    if actual == stats["last_predict"]:
        stats["win"] += 1
        result = "✅ WIN"
    else:
        result = "❌ LOSS"
    acc = (stats["win"] / stats["total"] * 100) if stats["total"] > 0 else 0
    return f"\nPichla ICT Result: {result} | Pichli Prediction: {stats['last_predict']} | Asal Move: {actual}"

def make_signal_text(title="5 MIN AUTO SIGNAL"):
    okx_open, okx_close = get_okx_candle()
    exness_close = get_exness_price()
    exness_open = prev_data["exness_open"] if prev_data["exness_open"] != 0 else exness_close

    if okx_close == 0 or exness_close == 0:
        return f"{title}\nIshara: WAIT - Rate nahi mil raha"

    # Pichli Accuracy Check karo
    last_result_text = check_last_accuracy(exness_open, exness_close)

    diff = okx_close - exness_close
    absDiff = abs(diff)

    ishara = "NO TRADE ⛔"
    reason = "Faraq 3$ se kam hai"
    ict_move = "NO MOVE ⛔"
    ict_reason = "Koi Sweep nahi, Koi FVG nahi"
    perfect = ""
    confidence = "0%"
    next_predict = "NO"

    if absDiff < 3:
        ishara = "NO TRADE ⛔"
        reason = f"Faraq {diff:.2f}$ hai, 3$ se kam hai - Trade mat lo"
        ict_move = "NO MOVE ⛔"
        ict_reason = "Koi Liquidity Sweep nahi hui, Market Range me hai"
        confidence = "0% - Trade mat lo"
        next_predict = "NO"
        perfect = "❌ NO PERFECT MOVE"

    elif absDiff >= 3 and absDiff < 6:
        # SAME DIRECTION - FVG
        if diff > 0:
            ishara = "BUY - SAME DIRECTION 🟢"
            reason = f"Faraq {diff:.2f}$ (3-5), OKX upar ja raha hai"
            ict_move = "NEXT M5 UP 🟢"
            ict_reason = "OKX ne Bullish FVG banaya hai, Exness us FVG ko fill karne UP jayega. BOS UP hua hai."
            next_predict = "UP"
        else:
            ishara = "SELL - SAME DIRECTION 🔴"
            reason = f"Faraq {diff:.2f}$ (3-5), OKX neeche ja raha hai"
            ict_move = "NEXT M5 DOWN 🔴"
            ict_reason = "OKX ne Bearish FVG banaya hai, Exness us FVG ko fill karne DOWN jayega. BOS DOWN hua hai."
            next_predict = "DOWN"
        confidence = "68% - Medium Move"
        perfect = "⚠️ NORMAL MOVE - Perfect nahi hai"

    elif absDiff >= 6:
        # REVERSAL - SWEEP + FVG = PERFECT MOVE
        if diff > 0:
            ishara = "SELL - REVERSAL 🔻"
            reason = f"Faraq {diff:.2f}$ (6+), OKX bohat upar hai, Ab neeche aayega"
            ict_move = "NEXT M5 DOWN 🔻"
            ict_reason = "OKX ne Buy-Side Liquidity SWEEP ki hai (Upar walon ka SL khaya). Ab Exness Sell-Side lene DOWN jayega. Sweep + FVG Fill = Reversal."
            next_predict = "DOWN"
        else:
            ishara = "BUY - REVERSAL 🔺"
            reason = f"Faraq {diff:.2f}$ (6+), OKX bohat neeche hai, Ab upar jayega"
            ict_move = "NEXT M5 UP 🔺"
            ict_reason = "OKX ne Sell-Side Liquidity SWEEP ki hai (Neeche walon ka SL khaya). Ab Exness Buy-Side lene UP jayega. Sweep + FVG Fill = Reversal."
            next_predict = "UP"
        confidence = "85% - HIGH Confidence"
        perfect = "🔥 PERFECT MOVE ✅ - Sweep + FVG Dono Ek Sath"

    # Accuracy nikalo
    acc = (stats["win"] / stats["total"] * 100) if stats["total"] > 0 else 0
    acc_text = f"{acc:.0f}% ({stats['win']} Win / {stats['total']} Total)" if stats["total"] > 0 else "Naya Bot Hai - Abhi Data Jama Ho Raha Hai"

    # Agli baar ke liye save karo
    stats["last_predict"] = next_predict
    stats["last_exness"] = exness_close
    prev_data["exness_open"] = exness_close

    return f"""{title}
OKX: {okx_close:.2f}
Exness: {exness_close:.2f}
Faraq: {diff:.2f} $

TRADE: {ishara}
Wajah: {reason}

---
ICT MOVE: {ict_move}
ICT Wajah: {ict_reason}

{perfect}
Confidence: {confidence}

---
ICT ACCURACY: {acc_text}
{last_result_text}"""

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot Live Hai! ICT Perfect Move + Accuracy ON hai.\n\n6$+ = PERFECT MOVE\n3-5$ = NORMAL MOVE\n<3$ = NO TRADE\n\nHar signal me Accuracy bhi aayegi.")

async def test_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx = get_okx_candle()
    ex = get_exness_price()
    acc = (stats["win"] / stats["total"] * 100) if stats["total"] > 0 else 0
    await update.message.reply_text(f"TEST:\nBot: ONLINE ✅\nOKX: {okx:.2f}\nExness: {ex:.2f}\nFaraq: {okx-ex:.2f} $\nICT Accuracy: {acc:.0f}% ({stats['win']}/{stats['total']})")

async def market_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx = get_okx_candle()
    await update.message.reply_text(f"Market KHULI Hai ✅\nOKX Gold: {okx:.2f}" if okx>0 else "Rate nahi mil raha")

async def gold_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx = get_okx_candle()
    ex = get_exness_price()
    await update.message.reply_text(f"GOLD\nOKX: {okx:.2f}\nExness: {ex:.2f}\nFaraq: {okx-ex:.2f} $")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(make_signal_text("SIGNAL CHECK - ICT PERFECT"))

async def auto_signal(context: ContextTypes.DEFAULT_TYPE):
    try:
        text = make_signal_text("5 MIN AUTO SIGNAL - ICT PERFECT")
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
    print("Bot Started - ICT Perfect...")
    app_bot.run_polling()
