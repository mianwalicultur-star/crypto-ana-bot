import os
from datetime import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# ======================================================
# 🔑 TOKEN KAHAN LIKHNA HAI? - YAHAN DHYAN SE PARHO
# ======================================================
# TOKEN YAHAN CODE ME MAT LIKHNA - GITHUB PE SAB KO NAZAR AAYEGA
# TOKEN SIRF RENDER ME LIKHNA HAI:
# Render -> Environment -> Add Environment Variable
# Key: TOKEN
# Value: BotFather wala naya Token yahan paste karo
# ======================================================
TOKEN = os.getenv("9276005488:AAFpxZwiiC0WbC8iRCP46-YzV8Gv67sMALw")

# ======================================================
# 👤 MY_CHAT_ID KAHAN LIKHNA HAI?
# ======================================================
# YE BHI RENDER ME LIKHNA HAI:
# Render -> Environment -> Add Environment Variable
# Key: MY_CHAT_ID
# Value: 
# ======================================================
MY_CHAT_ID = int(os.getenv("920204030", "0"))

# --- Memory me Win / Loss ---
stats = {"win": 0, "loss": 0, "total": 0, "net": 0.0}
active_trade = None

# --- M5 SIGNAL LOGIC ---
def get_signal():
    price = 3792.51
    exness_price = 3792.51
    okx_price = 3803.29
    faraq = round(abs(okx_price - exness_price), 2)

    return {
        "signal": "NO TRADE",
        "broker": "EXNESS",
        "timeframe": "M5",
        "entry": "-",
        "tp": "-",
        "sl": "-",
        "range": "20 pips",
        "rrr": "3.0",
        "m5": "NO", "m10": "NO", "m15": "NO",
        "trend": "No Clear Trend",
        "rsi": 40, "fvg": "NO", "vol": "Low",
        "price": price,
        "balance": 100, "risk": 10, "lot": 0.01,
        "df": "NO", "sp": "NO", "res": "NO", "okx_fvg": "NO",
        "exness_price": exness_price, "okx_price": okx_price, "faraq": faraq,
        "session": "ON", "news": "SAFE",
        "reason": "No Clear Trade Setup (DF/SP/RES Confirm Nahi Hua)"
    }

def format_signal(s):
    icon = "🚫" if s["signal"] == "NO TRADE" else "✅"
    return f"""{icon} {s['signal']} on {s['broker']} | {s['timeframe']}

📊 ENTRY: {s['entry']}
🎯 TP: {s['tp']}
🛑 SL: {s['sl']}
📏 Range: {s['range']} | RRR: {s['rrr']}

🎯 M5: {s['m5']} | M10: {s['m10']} | M15: {s['m15']}
📈 Trend: {s['trend']}
📉 RSI: {s['rsi']} | FVG: {s['fvg']} | Vol: {s['vol']}
📍 Price: {s['price']}
💰 Balance: ${s['balance']} | Risk: ${s['risk']} | Lot: {s['lot']}

🔍 OKX CHECK - DF + SP + RES:
DF: {s['df']} | SP: {s['sp']} | RES: {s['res']} | FVG: {s['okx_fvg']}

📉 EXNESS: {s['exness_price']} | OKX: {s['okx_price']} | Faraq: {s['faraq']}$
⏳ Session: {s['session']} | News: {s['news']}
🏆 WIN {stats['win']} - LOSS {stats['loss']} | Net: ${stats['net']:.2f}

ℹ️ Reason: {s['reason']}
⏰ {datetime.now().strftime('%I:%M %p')} | Auto M5"""

def check_result(current_price):
    global active_trade
    if not active_trade:
        return None
    t = active_trade
    if t["type"] == "BUY":
        if current_price >= t["tp"]:
            stats["win"] += 1; stats["total"] += 1; stats["net"] += 30.0
            active_trade = None
            return "WIN ✅ +$30"
        if current_price <= t["sl"]:
            stats["loss"] += 1; stats["total"] += 1; stats["net"] -= 10.0
            active_trade = None
            return "LOSS ❌ -$10"
    if t["type"] == "SELL":
        if current_price <= t["tp"]:
            stats["win"] += 1; stats["total"] += 1; stats["net"] += 30.0
            active_trade = None
            return "WIN ✅ +$30"
        if current_price >= t["sl"]:
            stats["loss"] += 1; stats["total"] += 1; stats["net"] -= 10.0
            active_trade = None
            return "LOSS ❌ -$10"
    return None

async def send_auto_signal(context: ContextTypes.DEFAULT_TYPE):
    global active_trade
    s = get_signal()
    result = check_result(float(s['price']))
    if result:
        await context.bot.send_message(chat_id=MY_CHAT_ID, text=f"📢 Trade Close: {result}\n🏆 WIN {stats['win']} - LOSS {stats['loss']} | Net: ${stats['net']:.2f}")
    if s['signal'] in ["BUY", "SELL"] and active_trade is None:
        try:
            active_trade = {"type": s['signal'], "entry": float(s['entry']), "tp": float(s['tp']), "sl": float(s['sl'])}
        except:
            pass
    await context.bot.send_message(chat_id=MY_CHAT_ID, text=format_signal(s))

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Bot ON Hai!\nHar 5 Minute me Auto M5 Signal aayega.\n/signal likho to abhi ka bhi mil jayega.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = get_signal()
    await update.message.reply_text(format_signal(s))

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total = stats['win'] + stats['loss']
    winrate = (stats['win']/total*100) if total > 0 else 0
    await update.message.reply_text(f"📊 STATS - M5\n🏆 WIN: {stats['win']}\n❌ LOSS: {stats['loss']}\n📦 Total: {total}\n🎯 WinRate: {winrate:.1f}%\n💰 Net: ${stats['net']:.2f}")

async def report_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total = stats['win'] + stats['loss']
    winrate = (stats['win']/total*100) if total > 0 else 0
    await update.message.reply_text(f"📋 DAILY REPORT - M5\nDate: {datetime.now().strftime('%d-%m-%Y')}\n🏆 WIN: {stats['win']}\n❌ LOSS: {stats['loss']}\n📦 Total Trades: {total}\n🎯 WinRate: {winrate:.1f}%\n💰 Net P/L: ${stats['net']:.2f}\nActive Trade: {active_trade}")

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("report", report_cmd))
    app.job_queue.run_repeating(send_auto_signal, interval=300, first=10)
    print("Bot Started - Auto M5 Every 5 Min + Manual /signal")
    app.run_polling()

if __name__ == "__main__":
    main()
