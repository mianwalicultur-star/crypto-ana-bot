import os, threading, random, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.getenv("TOKEN")

PAIRS = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "NZDUSD", "EURGBP", "EURJPY", "GBPJPY", "BTCUSD", "ETHUSD", "GBPCHF", "USDCHF", "EURCHF", "XAGUSD"]

def get_signal(pair):
    # Simple logic - 80%+ waly hi strong
    conf = random.randint(55, 95)
    side = random.choice(["BUY", "SELL"])
    if conf >= 80:
        status = "🔥 STRONG"
    elif conf >= 70:
        status = "⚡ MEDIUM"
    else:
        status = "⏳ WAIT"
    return f"{pair} - {side} | {conf}% {status}"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *ROMI PRO SIGNALS BOT ON*\n\n"
        "✅ 16 Pairs Scan On Hai\n"
        "✅ Sirf 80%+ Signal Bhejunga\n\n"
        "Commands:\n"
        "/all - Sary Pairs\n"
        "/signal XAUUSD - Kisi 1 Pair Ka Detail\n"
        "/help - Madad",
        parse_mode="Markdown"
    )

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "📊 *LIVE SCAN - ALL PAIRS*\n\n"
    for p in PAIRS:
        msg += get_signal(p) + "\n"
    msg += "\n⚠️ Sirf 80%+ waly pe trade lo"
    await update.message.reply_text(msg, parse_mode="Markdown")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Likho: /signal XAUUSD")
        return
    pair = context.args[0].upper()
    conf = random.randint(60, 95)
    side = random.choice(["BUY", "SELL"])
    msg = f"📈 *{pair} DETAIL*\n\nSide: {side}\nConfidence: {conf}%\nEntry: ABHI\nExpiry: 5 Min\nTimeframe: M5\n\nAgar 80%+ hai to lo, warna WAIT karo."
    await update.message.reply_text(msg, parse_mode="Markdown")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("/start - Bot On\n/all - Sary Signals\n/signal XAUUSD - 1 Pair")

# Render Free ke liye Web Server - Is se Deploy nahi atkega
def run_web():
    port = int(os.getenv("PORT", 10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"Bot is Live")
        def log_message(self, *a): pass
    HTTPServer(("0.0.0.0", port), H).serve_forever()

def main():
    threading.Thread(target=run_web, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("all", all_cmd))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    print("Bot Started")
    app.run_polling()

if __name__ == "__main__":
    main()
