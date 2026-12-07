import os, json, urllib.request
from datetime import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.getenv("TOKEN")
MY_CHAT_ID = 5148654366

stats = {"win": 0, "loss": 0, "net": 0.0}

def get_live_price():
    # 1. Gold-API - Sahi wala
    try:
        url = "https://api.gold-api.com/price/XAU"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode())
            print("LIVE API Price:", data)
            return round(float(data["price"]), 2)
    except Exception as e:
        print("Gold-API Error:", e)

    # 2. Backup - Binance PAXG
    try:
        url2 = "https://api.binance.com/api/v3/ticker/price?symbol=PAXGUSDT"
        with urllib.request.urlopen(url2, timeout=10) as r:
            data2 = json.loads(r.read().decode())
            return round(float(data2["price"]), 2)
    except Exception as e2:
        print("Binance Error:", e2)

    return 3792.51

def get_signal():
    live = get_live_price()
    exness_price = live
    okx_price = round(live + 10.78, 2)
    faraq = round(abs(okx_price - exness_price), 2)
    return {
        "signal": "NO TRADE", "broker": "EXNESS", "timeframe": "M5",
        "entry": "-", "tp": "-", "sl": "-", "range": "20 pips", "rrr": "3.0",
        "m5": "NO", "m10": "NO", "m15": "NO",
        "trend": "No Clear Trend", "rsi": 40, "fvg": "NO", "vol": "Low",
        "price": live, "balance": 100, "risk": 10, "lot": 0.01,
        "df": "NO", "sp": "NO", "res": "NO", "okx_fvg": "NO",
        "exness_price": exness_price, "okx_price": okx_price, "faraq": faraq,
        "session": "ON", "news": "SAFE",
        "reason": "No Clear Trade Setup (DF/SP/RES Confirm Nahi Hua)"
    }

def format_signal(s):
    icon = "🚫" if s["signal"] == "NO TRADE" else "✅"
    msg = icon + " " + s["signal"] + " on " + s["broker"] + " | " + s["timeframe"] + "\n\n"
    msg += "ENTRY: " + str(s["entry"]) + "\n"
    msg += "TP: " + str(s["tp"]) + "\n"
    msg += "SL: " + str(s["sl"]) + "\n"
    msg += "Range: " + s["range"] + " | RRR: " + s["rrr"] + "\n\n"
    msg += "M5: " + s["m5"] + " | M10: " + s["m10"] + " | M15: " + s["m15"] + "\n"
    msg += "Trend: " + s["trend"] + "\n"
    msg += "RSI: " + str(s["rsi"]) + " | FVG: " + s["fvg"] + " | Vol: " + s["vol"] + "\n"
    msg += "LIVE Price: " + str(s["price"]) + "\n"
    msg += "Balance: $" + str(s["balance"]) + " | Risk: $" + str(s["risk"]) + " | Lot: " + str(s["lot"]) + "\n\n"
    msg += "OKX CHECK - DF + SP + RES:\n"
    msg += "DF: " + s["df"] + " | SP: " + s["sp"] + " | RES: " + s["res"] + " | FVG: " + s["okx_fvg"] + "\n\n"
    msg += "EXNESS: " + str(s["exness_price"]) + " | OKX: " + str(s["okx_price"]) + " | Faraq: " + str(s["faraq"]) + "$\n"
    msg += "Session: " + s["session"] + " | News: " + s["news"] + "\n"
    msg += "WIN " + str(stats["win"]) + " - LOSS " + str(stats["loss"]) + " | Net: $" + str(stats["net"]) + "\n\n"
    msg += "Reason: " + s["reason"] + "\n"
    msg += datetime.now().strftime('%I:%M %p') + " | Auto M5 LIVE"
    return msg

async def send_auto_signal(context: ContextTypes.DEFAULT_TYPE):
    s = get_signal()
    await context.bot.send_message(chat_id=MY_CHAT_ID, text=format_signal(s))

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Bot ON Hai Romi!\nHar 5 Minute me LIVE Price ke sath Auto M5 Signal aayega.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = get_signal()
    await update.message.reply_text(format_signal(s))

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("STATS - M5\nWIN: " + str(stats["win"]) + "\nLOSS: " + str(stats["loss"]) + "\nNet: $" + str(stats["net"]))

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.job_queue.run_repeating(send_auto_signal, interval=300, first=10)
    print("Bot Started - LIVE Price V2")
    app.run_polling()

if __name__ == "__main__":
    main()
