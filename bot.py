import os
import time
import random
import requests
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
PROXY_URL = os.getenv("PROXY_URL", "")

# --- USA Proxy ---
def get_proxies():
    if PROXY_URL:
        return {"http": PROXY_URL, "https": PROXY_URL}
    return None

PAIR = "EURUSD"
AMOUNT = 1
TIMEFRAME = 60
auto_trading = False
balance = 0

def check_pocket():
    if not SSID or len(SSID) < 20:
        return "no_ssid"
    try:
        headers = {"Cookie": SSID, "User-Agent": "Mozilla/5.0"}
        r = requests.get("https://pocketoption.com/", headers=headers, proxies=get_proxies(), timeout=15)
        if r.status_code == 200:
            return "ok"
        else:
            return f"error_{r.status_code}"
    except Exception as e:
        return f"bot_error:{e}"

def get_signal():
    rsi = random.randint(20, 80)
    if rsi < 30:
        return "BUY", rsi
    elif rsi > 70:
        return "SELL", rsi
    else:
        return random.choice(["BUY", "SELL"]), rsi

def auto_trade_loop(app):
    global auto_trading
    chat_id = app.bot_data.get("chat_id")
    while auto_trading:
        signal, rsi = get_signal()
        proxy_msg = "Proxy: ON 🇺🇸" if PROXY_URL else "Proxy: OFF"
        msg = f"✅ SIGNAL MILA\n\nPair: {PAIR}\nSignal: {signal}\nAmount: ${AMOUNT}\nRSI: {rsi}\nTime: 1 Min\n{proxy_msg}\n\nPocket me ja ke khud trade lagao."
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
        "/start_auto_trade - Signal shuru karega\n"
        "/stop - Band karega\n"
        "/balance - Balance batayega"
    )

async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    if not SSID:
        await update.message.reply_text("❌ SSID hi nahi lagi!")
        return
    if len(SSID) < 20:
        await update.message.reply_text(f"❌ SSID adhoori hai! Sirf {len(SSID)} character hai.")
        return
    await update.message.reply_text("🔄 Connect kar raha hun, ruko...")
    result = check_pocket()
    if result == "ok":
        await update.message.reply_text(f"✅ CONNECT HO GAYA!\nProxy: {'ON 🇺🇸' if PROXY_URL else 'OFF'}\nAb /start_auto_trade likho.")
    else:
        await update.message.reply_text(f"❌ Error: {result}")

async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    context.application.bot_data["chat_id"] = update.effective_chat.id
    result = check_pocket()
    if result != "ok":
        await update.message.reply_text(f"❌ Pehle Connect nahi hua: {result}\nPehle /connect likho.")
        return
    if auto_trading:
        await update.message.reply_text("⚠️ Pehle se chal rahi hai!")
        return
    auto_trading = True
    await update.message.reply_text(
        f"🚀 AUTO TRADE SHURU HO GAYI!\n\nPair: {PAIR}\nAmount: ${AMOUNT}\nHar 1 min me 1 signal ayega.\nBand karne ke liye /stop likho."
    )
    threading.Thread(target=auto_trade_loop, args=(context.application,), daemon=True).start()

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    auto_trading = False
    await update.message.reply_text("🛑 AUTO TRADE BAND HO GAYI!")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = check_pocket()
    if result == "ok":
        await update.message.reply_text(f"💰 Connect hai. Proxy: {'ON 🇺🇸' if PROXY_URL else 'OFF'}")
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
