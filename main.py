import os
from datetime import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.getenv("TOKEN")

# TUMHARI ID - 920204030
MY_CHAT_ID = 5148654366

stats = {"win": 0, "loss": 0, "total": 0, "net": 0.0}
active_trade = None

def get_signal():
    price = 3792.51
    exness_price = 3792.51
    okx_price = 3803.29
    faraq = round(abs(okx_price - exness_price), 2)
    return {
        "signal": "NO TRADE", "broker": "EXNESS", "timeframe": "M5",
        "entry": "-", "tp": "-", "sl": "-", "range": "20 pips", "rrr": "3.0",
        "m5": "NO", "m10": "NO", "m15": "NO",
        "trend": "No Clear Trend", "rsi": 40, "fvg": "NO", "vol": "Low",
        "price": price, "balance": 100, "risk": 10, "lot": 0.01,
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
    global MY_CHAT_ID
    MY_CHAT_ID = update.effective_chat.id
    await update.message.reply_text(f"✅ Bot ON Hai! ID Save Ho Gayi: {MY_CHAT_ID}\nHar 5 Minute me Auto M5 Signal aayega.\n/signal likho to abhi ka bhi mil jayega.")

async def
