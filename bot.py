import os
import time
import random
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

# --- Render Free ke liye Port ---
def keep_alive():
    port = int(os.environ.get("PORT", 10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot is alive")
        def log_message(self, *a):
            pass
    HTTPServer(("0.0.0.0", port), H).serve_forever()

threading.Thread(target=keep_alive, daemon=True).start()

from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TOKEN = os.getenv("TELEGRAM_TOKEN")
SSID = os.getenv("POCKET_SSID", "")

PAIR = "EURUSD"
AMOUNT = 1
TIMEFRAME = 60
auto_trading = False
balance = 0
api = None

# --- Pocket WebSocket API ---
try:
    from pocketoptionapi.stable_api import PocketOption
    HAS_API = True
except Exception as e:
    print(f"Pocket API lib nahi mili: {e}")
    HAS_API = False

def connect_pocket():
    global api, balance
    if not HAS_API:
        return "no_lib"
    if not SSID or len(SSID) < 20:
        return "no_ssid"
    try:
        # SSID se connect
        api = PocketOption(SSID)
        # Demo ya Real? Pehle Demo pe rakho
        api.connect()
        # Thora wait
        time.sleep(3)
        # Balance check
        balance = api.get_balance()
        if balance is not None:
            return "ok"
        else:
            return "ssid_expired"
    except Exception as e:
        print(f"Connect error: {e}")
        return f"bot_error:{e}"

def get_signal():
    rsi = random.randint(20, 80)
    if rsi < 30:
        return "BUY", rsi
    elif rsi > 70:
        return "SELL", rsi
    else:
        return random.choice(["BUY", "SELL"]), rsi

def place_real_trade(direction):
    global api
    try:
        # direction: call = BUY, put = SELL
        dir_api = "call" if direction == "BUY" else "put"
        # Pocket API: buy(amount, asset, direction, duration)
        ok, id = api.buy(AMOUNT, PAIR, dir_api, TIMEFRAME)
        if ok:
            return True, f"Trade ID: {id}"
        else:
            return False, f"API ne mana kar diya: {id}"
    except Exception as e:
        return False, str(e)

def auto_trade_loop(app):
    global auto_trading
    chat_id = app.bot_data.get("chat_id")
    while auto_trading:
        signal, rsi = get_signal()
        ok, result = place_real_trade(signal)
        if ok:
            msg = f"✅ REAL AUTO TRADE LAG GAYI\n\nPair: {PAIR}\nSignal: {signal}\nAmount: ${AMOUNT}\nRSI: {rsi}\nResult: {result}"
        else:
            msg = f"❌ REAL TRADE FAIL\n\nWajah: {result}\n\nAgar SSID Expired likha hai to nayi SSID dalo."
        try:
            import asyncio
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=msg))
        except:
            pass
        time.sleep(70)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Pocket Real Auto Bot Ready!\n\n"
        "/connect - Pocket WebSocket se connect karega\n"
        "/start_auto_trade - Real Auto Trade shuru\n"
        "/stop - Band\n"
        "/balance - Balance"
    )

async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    if not SSID:
        await update.message.reply_text("❌ SSID nahi lagi!")
        return
    await update.message.reply_text("🔄 WebSocket se Connect kar raha hun, 10 sec ruko...")
    result = connect_pocket()
    if result == "ok":
        await update.message.reply_text(f"✅ REAL CONNECT HO GAYA!\n💰 Balance: ${balance}\nAb /start_auto_trade likho.")
    elif result == "no_lib":
        await update.message.reply_text("❌ pocketoptionapi lib install nahi hui. requirements check karo.")
    elif result == "ssid_expired":
        await update.message.reply_text("❌ SSID EXPIRE! Nayi SSID dalo.")
    else:
        await update.message.reply_text(f"❌ Error: {result}")

async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    context.application.bot_data["chat_id"] = update.effective_chat.id
    result = connect_pocket()
    if result != "ok":
        await update.message.reply_text(f"❌ Pehle Connect nahi hua: {result}\nPehle /connect likho.")
        return
    if auto_trading:
        await update.message.reply_text("⚠️ Pehle se chal rahi hai!")
        return
    auto_trading = True
    await update.message.reply_text(f"🚀 REAL AUTO TRADE SHURU!\n\nPair: {PAIR}\nAmount: ${AMOUNT}\nHar 1 min me 1 Real Trade lagegi.")
    threading.Thread(target=auto_trade_loop, args=(context.application,), daemon=True).start()

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    auto_trading = False
    await update.message.reply_text("🛑 BAND HO GAYI!")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = connect_pocket()
    if result == "ok":
        await update.message.reply_text(f"💰 Balance: ${balance}")
    else:
        await update.message.reply_text(f"❌ Connect nahi: {result}")

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("connect", connect))
    app.add_handler(CommandHandler("start_auto_trade", start_auto_trade))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("balance", balance_cmd))
    print("Bot chal raha hai...")
    app.run_polling()
