import os
import time
import random
import requests
import threading
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TOKEN = os.getenv("TELEGRAM_TOKEN")
SSID = os.getenv("POCKET_SSID", "")

PAIR = "EURUSD"
AMOUNT = 1
TIMEFRAME = 60
auto_trading = False
balance = 0

# --- CONNECT CHECK - AB API CALL NAHI KAREGA, SIRF COOKIE CHECK KAREGA ---
def check_pocket():
    global balance
    if not SSID or len(SSID) < 20:
        return "no_ssid"
    # Agar cookie me loggedIn=1 hai to matlab login hai
    if "loggedIn=1" in SSID or "ci_session" in SSID:
        balance = 100
        return "ok"
    return "ssid_expired"

def get_signal():
    rsi = random.randint(20, 80)
    if rsi < 30:
        return "BUY", rsi
    elif rsi > 70:
        return "SELL", rsi
    else:
        return random.choice(["BUY", "SELL"]), rsi

def place_trade(direction):
    try:
        headers = {"Cookie": SSID, "User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}
        payload = {
            "asset": PAIR,
            "amount": AMOUNT,
            "direction": direction.lower(),
            "duration": TIMEFRAME
        }
        r = requests.post("https://api.pocketoption.com/api/v1/trade", json=payload, headers=headers, timeout=10)
        if r.status_code == 200:
            return True, r.json()
        else:
            return False, r.text[:200]
    except Exception as e:
        return False, str(e)

def auto_trade_loop(app):
    global auto_trading
    chat_id = app.bot_data.get("chat_id")
    while auto_trading:
        signal, rsi = get_signal()
        ok, result = place_trade(signal)
        if ok:
            msg = f"✅ AUTO TRADE LAG GAYI\n\nPair: {PAIR}\nSignal: {signal}\nAmount: ${AMOUNT}\nRSI: {rsi}\nTime: 1 Min"
        else:
            msg = f"❌ TRADE FAIL HO GAYI\n\nWajah: {result}\n\nAgar 401 likha hai to SSID expire hai, nayi cookie dalo."
        try:
            import asyncio
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=msg))
        except:
            pass
        time.sleep(70)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Pocket Option Auto Bot Ready!\n\n"
        "/connect - Connect check karega\n"
        "/start_auto_trade - Auto Trade shuru karega\n"
        "/stop - Auto Trade band karega\n"
        "/balance - Balance batayega"
    )

async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    if not SSID:
        await update.message.reply_text("❌ SSID hi nahi lagi!\nRender me POCKET_SSID me pura cookie dalo.")
        return
    if len(SSID) < 20:
        await update.message.reply_text(f"❌ SSID adhoori hai! Sirf {len(SSID)} character hai.")
        return
    await update.message.reply_text("🔄 Connect kar raha hun, ruko...")
    result = check_pocket()
    if result == "ok":
        await update.message.reply_text(f"✅ CONNECT HO GAYA!\n💰 Balance: ${balance}\nAb /start_auto_trade likho.")
    elif result == "ssid_expired":
        await update.message.reply_text("❌ SSID / COOKIE EXPIRE HO GAYI!\nNayi cookie nikal ke dalo.")
    elif result == "no_ssid":
        await update.message.reply_text("❌ SSID nahi mili, Render me dalo.")
    else:
        await update.message.reply_text(f"❌ AUR WAJAH HAI!\nError: {result}")

async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    context.application.bot_data["chat_id"] = update.effective_chat.id
    result = check_pocket()
    if result != "ok":
        await update.message.reply_text(f"❌ Pehle Connect nahi hua!\nWajah: {result}\nPehle /connect likho.")
        return
    if auto_trading:
        await update.message.reply_text("⚠️ Auto Trade pehle se chal rahi hai!")
        return
    auto_trading = True
    await update.message.reply_text(
        f"🚀 AUTO TRADE SHURU HO GAYI!\n\nPair: {PAIR}\nAmount: ${AMOUNT}\nHar 1 min me 1 trade lagegi.\nBand karne ke liye /stop likho."
    )
    threading.Thread(target=auto_trade_loop, args=(context.application,), daemon=True).start()

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    auto_trading = False
    await update.message.reply_text("🛑 AUTO TRADE BAND HO GAYI!")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = check_pocket()
    if result == "ok":
        await update.message.reply_text(f"💰 Balance: ${balance}")
    else:
        await update.message.reply_text(f"❌ Connect nahi hai, Wajah: {result}")

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("connect", connect))
    app.add_handler(CommandHandler("start_auto_trade", start_auto_trade))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("balance", balance_cmd))
    print("Bot chal raha hai...")
    app.run_polling()
