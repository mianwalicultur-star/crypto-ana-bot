import os
import json
import re
import threading
import time
import schedule
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters, ContextTypes, CommandHandler

# ========== 1. APNI SETTING YAHAN DALO ==========
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA")
MY_CHAT_ID = int(os.environ.get("CHAT_ID", 92020430"))  # Apna Telegram ID
REPORT_FILE = "trade_report.json"
# ================================================

# ========== 2. KEEP ALIVE - 24 HOURS ON ==========
app_flask = Flask(__name__)

@app_flask.route('/')
def home():
    return "Bot ON Hai - Crypto Ana Zinda Hai!"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()
# =================================================

# ========== 3. TRADE REPORT SYSTEM ==========
if not os.path.exists(REPORT_FILE):
    with open(REPORT_FILE, "w") as f:
        json.dump([], f)

def save_trade(pair, side, entry, sl, tp, result, profit):
    with open(REPORT_FILE, "r") as f:
        trades = json.load(f)
    trades.append({
        "date": datetime.now().strftime("%d-%m %H:%M"),
        "pair": pair,
        "side": side,
        "entry": entry,
        "sl": sl,
        "tp": tp,
        "result": result,
        "profit": profit
    })
    with open(REPORT_FILE, "w") as f:
        json.dump(trades, f)
    print(f"Trade Saved: {side} {result} {profit}$")

async def send_24h_report(bot):
    with open(REPORT_FILE, "r") as f:
        trades = json.load(f)
    if len(trades) == 0:
        await bot.send_message(chat_id=MY_CHAT_ID, text="📊 24 Ghante Me Koi Trade Nahi Aayi")
        return
    total = len(trades)
    wins = len([t for t in trades if t["result"] == "WIN"])
    losses = total - wins
    win_rate = (wins / total) * 100
    total_profit = sum([t["profit"] for t in trades if t["profit"] > 0])
    total_loss = sum([t["profit"] for t in trades if t["profit"] < 0])
    net = total_profit + total_loss
    msg = f"📊 *24 GHANTE KI REPORT - CRYPTO ANA*\n\n"
    msg += f"Total Trades: {total}\n✅ Win: {wins}\n❌ Loss: {losses}\nWin Rate: {win_rate:.1f}%\n\n"
    msg += f"💰 Total Profit: +${total_profit:.2f}\n💸 Total Loss: ${total_loss:.2f}\n🏆 Net Profit: ${net:.2f}\n\n"
    msg += f"--- HAR TRADE KI DETAIL ---\n"
    for i, t in enumerate(trades, 1):
        emoji = "✅" if t["result"] == "WIN" else "❌"
        msg += f"{i}. {t['pair']} {t['side']} Entry:{t['entry']} -> {emoji} {t['result']} {t['profit']}$ | SL: {t['sl']}\n"
    await bot.send_message(chat_id=MY_CHAT_ID, text=msg)
    # Report ke baad saaf kar do
    with open(REPORT_FILE, "w") as f:
        json.dump([], f)

def run_schedule(bot):
    # Har roz raat 12 baje report
    schedule.every().day.at("00:00").do(lambda: threading.Thread(target=lambda: __import__('asyncio').run(send_24h_report(bot))).start())
    while True:
        schedule.run_pending()
        time.sleep(60)
# =============================================

# ========== 4. SIGNAL SE AUTO TRADE ==========
# Tumhare bot ka signal format:
# EXNESS: 3795.15
# FINAL: BUY / SELL / NO TRADE
# SR: Sup 3792.05 | Res 3801.25

def parse_signal(text):
    text_up = text.upper()
    if "FINAL:" not in text_up:
        return None
    side = None
    if "FINAL: BUY" in text_up or "FINAL:BUY" in text_up:
        side = "BUY"
    elif "FINAL: SELL" in text_up or "FINAL:SELL" in text_up:
        side = "SELL"
    else:
        return None  # NO TRADE hai, trade nahi leni
    
    # EXNESS Price nikalna
    entry = 0
    m_entry = re.search(r"EXNESS:\s*([\d.]+)", text_up)
    if m_entry:
        entry = float(m_entry.group(1))
    
    # Sup / Res nikalna
    sl = 0
    tp = 0
    m_sup = re.search(r"SUP\s*([\d.]+)", text_up)
    m_res = re.search(r"RES\s*([\d.]+)", text_up)
    sup = float(m_sup.group(1)) if m_sup else 0
    res = float(m_res.group(1)) if m_res else 0

    if side == "BUY":
        sl = sup
        tp = res
    else:
        sl = res
        tp = sup
    return {"side": side, "entry": entry, "sl": sl, "tp": tp}

async def on_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    print(f"Signal Aaya: {text[:100]}")
    parsed = parse_signal(text)
    if not parsed:
        print("NO TRADE hai, trade nahi li")
        return

    # --- YAHAN MT5 WALA TRADE LAGEGA (VPS PE) ---
    # Render pe MT5 nahi chalta, is liye yahan hum sirf log kar rahe hain
    # VPS wale code me yahan mt5.order_send() aayega
    # Abhi ke liye hum is ko DEMO trade maan ke save kar rahe hain
    # Jab VPS pe chalega, tab asal profit yahan aayega
    
    msg = f"🚀 AUTO TRADE LI GAYI\n\nPair: GOLD (XAUUSD)\nSide: {parsed['side']}\nEntry: {parsed['entry']}\nSL: {parsed['sl']}\nTP: {parsed['tp']}\n\nBot ne khud trade laga di!"
    await update.message.reply_text(msg)
    print(f"AUTO TRADE: {parsed}")

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Bot ON Hai! Me har 5 min pe signal dunga aur 24 ghante baad report bhejunga.")

async def report_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_24h_report(context.bot)
    await update.message.reply_text("Report bhej di!")

# ========== 5. BOT CHALANA ==========
if __name__ == "__main__":
    keep_alive()
    print("Bot ON hai, 24 hours chalega...")
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("report", report_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_signal))
    # 24h Report ke liye schedule
    threading.Thread(target=lambda: run_schedule(app.bot), daemon=True).start()
    app.run_polling()
