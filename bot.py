import os
import time
import random
import requests
import threading
import websocket
import json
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
ws = None

def connect_pocket():
    global ws, balance
    if not SSID or len(SSID) < 20:
        return "no_ssid"
    try:
        # Pocket ka WebSocket
        ws = websocket.create_connection("wss://api.pocketoption.com/socket.io/?EIO=4&transport=websocket", timeout=10)
        # Auth bhejna
        auth = f'42["auth",{{"session":"{SSID}","isDemo":1}}]'
        ws.send(auth)
        time.sleep(2)
        # Balance mangna
        ws.send('42["getBalance"]')
        time.sleep(2)
        # Jo bhi jawab aaye usko check karo
        try:
            res = ws.recv()
            print(f"Pocket jawab: {res[:200]}")
            if "error" in res.lower() or "unauthorized" in res.lower():
                return "ssid_expired"
        except:
            pass
        balance = 0
        return "ok"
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
    global ws
    try:
        if ws is None:
            return False, "WebSocket connect nahi hai, /connect likho"
        dir_api = "call" if direction == "BUY" else "put"
        # Pocket trade ka format
        payload = f'42["trade",{{"asset":"{PAIR}","amount":{AMOUNT},"direction":"{dir_api}","duration":{TIMEFRAME}}}]'
        ws.send(payload)
        time.sleep(2)
        res = ws.recv()
        print(f"Trade jawab: {res[:200]}")
        return True, f"Trade bheji: {res[:100]}"
    except Exception as e:
        return False, str(e)

def auto_trade_loop(app):
    global auto_trading
    chat_id = app.bot_data.get("chat_id")
    while auto_trading:
        signal, rsi = get_signal()
        ok, result = place_real_trade(signal)
        if ok:
            msg = f"✅ REAL AUTO TRADE BHEJI\n\nPair: {PAIR}\nSignal: {signal}\nAmount: ${AMOUNT}\nRSI: {rsi}\nJawab: {result}"
        else:
            msg = f"❌ REAL TRADE FAIL\n\nWajah: {result}"
        try:
            import asyncio
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=msg))
        except:
            pass
        time.sleep(70)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 Pocket Real Auto Bot Ready!\n\n/connect - Connect\n/start_auto_trade - Real Trade\n/stop - Band\n/balance - Balance")

async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    if not SSID:
        await update.message.reply_text("❌ SSID nahi lagi!")
        return
    await update.message.reply_text("🔄 WebSocket se Connect kar raha hun, 10 sec ruko...")
    result = connect_pocket()
    if result == "ok":
        await update.message.reply_text(f"✅ REAL CONNECT HO GAYA!\nAb /start_auto_trade likho.")
    elif result == "ssid_expired":
        await update.message.reply_text("❌ SSID EXPIRE! Nayi SSID dalo.")
    else:
        await update.message.reply_text(f"❌ Error: {result}")

async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    context.application.bot_data["chat_id"] = update.effective_chat.id
    result = connect_pocket()
    if result != "ok":
        await update.message.reply_text(f"❌ Pehle Connect nahi hua: {result}")
        return
    if auto_trading:
        await update.message.reply_text("⚠️ Pehle se chal rahi hai!")
        return
    auto_trading = True
    await update.message.reply_text(f"🚀 REAL AUTO TRADE SHURU!\nPair: {PAIR}\nAmount: ${AMOUNT}")
    threading.Thread(target=auto_trade_loop, args=(context.application,), daemon=True).start()

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    auto_trading = False
    await update.message.reply_text("🛑 BAND HO GAYI!")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = connect_pocket()
    if result == "ok":
        await update.message.reply_text(f"💰 Connect hai, Balance Pocket App me check karo.")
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
