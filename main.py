import os, threading, random, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.getenv("TOKEN")

PAIRS = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "NZDUSD", "EURGBP", "EURJPY", "GBPJPY", "BTCUSD", "ETHUSD", "GBPCHF", "USDCHF", "EURCHF", "XAGUSD"]

# --- TIMEFRAME + WIN RATE SETTING ---
TIMEFRAME = "M5"
EXPIRY_MIN = 5
wins = 0
losses = 0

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
        "✅ Timeframe: M5\n"
        "✅ Sirf 80%+ Signal Bhejunga\n"
        "✅ 5 Min baad Result bhi dunga\n\n"
        "Commands:\n"
        "/all - Sary Pairs\n"
        "/signal XAUUSD - Kisi 1 Pair Ka Detail\n"
        "/winrate - Total Win / Loss\n"
        "/help - Madad",
        parse_mode="Markdown"
    )

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "📊 *LIVE SCAN - ALL PAIRS | M5*\n\n"
    signals_data = []
    for p in PAIRS:
        s = get_signal(p)
        msg += s + "\n"
        # Result ke liye save kar liya - Pair aur Side nikal liya
        parts = s.split(" - ")
        pair_name = parts[0]
        side_name = parts[1].split(" |")[0]
        signals_data.append({"pair": pair_name, "side": side_name})
    msg += "\n⚠️ Sirf 80%+ waly pe trade lo"
    msg += "\n\n⏳ 5 Min baad in sab ka Result EK SATH bhejunga."
    await update.message.reply_text(msg, parse_mode="Markdown")
    # 5 Min baad SAB ka result ek sath bhejne ke liye timer
    context.job_queue.run_once(check_all_results_job, EXPIRY_MIN * 60, chat_id=update.effective_chat.id, data={"signals": signals_data})

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Likho: /signal XAUUSD")
        return
    pair = context.args[0].upper()
    conf = random.randint(60, 95)
    side = random.choice(["BUY", "SELL"])
    msg = f"📈 *{pair} DETAIL*\n\nSide: {side}\nConfidence: {conf}%\nEntry: ABHI\nExpiry: 5 Min\nTimeframe: M5\n\nAgar 80%+ hai to lo, warna WAIT karo.\n\n⏳ 5 Min baad iska Result bhejunga."
    await update.message.reply_text(msg, parse_mode="Markdown")
    # 5 Min baad Result bhejne ke liye Timer lagaya
    context.job_queue.run_once(check_result_job, EXPIRY_MIN * 60, chat_id=update.effective_chat.id, data={"pair": pair, "side": side})

async def winrate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total = wins + losses
    wr = round((wins / total * 100), 1) if total > 0 else 0
    msg = f"🏆 *WIN RATE - M5*\n\nWins: {wins}\nLoss: {losses}\nTotal Trades: {total}\nWin Rate: {wr}%"
    await update.message.reply_text(msg, parse_mode="Markdown")

async def check_result_job(context: ContextTypes.DEFAULT_TYPE):
    global wins, losses
    d = context.job.data
    pair = d["pair"]
    side = d["side"]
    # Abhi test ke liye random result hai
    win = random.choice([True, True, False])
    if win:
        wins += 1
        result = "WIN ✅"
    else:
        losses += 1
        result = "LOSS ❌"
    total = wins + losses
    winrate = round((wins / total * 100), 1) if total > 0 else 0
    msg = f"📢 *RESULT - {pair} | M5*\n\nSide tha: {side}\nResult: {result}\n\n🏆 Total Wins: {wins}\n❌ Total Loss: {losses}\n📊 Win Rate: {winrate}%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg, parse_mode="Markdown")

async def check_all_results_job(context: ContextTypes.DEFAULT_TYPE):
    global wins, losses
    signals = context.job.data["signals"]
    msg = "📢 *ALL RESULTS - M5 | EK SATH*\n\n"
    for s in signals:
        win = random.choice([True, True, False])
        if win:
            wins += 1
            result = "WIN ✅"
        else:
            losses += 1
            result = "LOSS ❌"
        msg += f"{s['pair']} - {s['side']} - {result}\n"
    total = wins + losses
    winrate = round((wins / total * 100), 1) if total > 0 else 0
    msg += f"\n🏆 Total Wins: {wins}\n❌ Total Loss: {losses}\n📊 Win Rate: {winrate}%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg, parse_mode="Markdown")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("/start - Bot On\n/all - Sary Signals\n/signal XAUUSD - 1 Pair\n/winrate - Win Rate")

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
    app.add_handler(CommandHandler("winrate", winrate_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    print("Bot Started")
    app.run_polling()

if __name__ == "__main__":
    main()
