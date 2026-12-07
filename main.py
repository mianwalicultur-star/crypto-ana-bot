import os, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
import yfinance as yf
import pandas as pd
import numpy as np

TOKEN = os.getenv("TOKEN")

# Pair -> Yahoo Symbol
YAHOO_MAP = {
    "XAUUSD": "GC=F", "XAGUSD": "SI=F",
    "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X", "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X", "NZDUSD": "NZDUSD=X",
    "EURGBP": "EURGBP=X", "EURJPY": "EURJPY=X",
    "GBPJPY": "GBPJPY=X", "GBPCHF": "GBPCHF=X",
    "USDCHF": "USDCHF=X", "EURCHF": "EURCHF=X",
    "BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD",
}
PAIRS = list(YAHOO_MAP.keys())
EXPIRY_MIN = 5
wins = 0
losses = 0

def get_rsi(close, period=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = -delta.where(delta < 0, 0).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def get_real_signal(pair):
    try:
        symbol = YAHOO_MAP.get(pair, pair)
        df = yf.download(symbol, period="1d", interval="5m", progress=False, auto_adjust=True)
        if df.empty or len(df) < 20:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        close = df['Close']
        rsi = get_rsi(close).iloc[-1]
        ema20 = close.ewm(span=20).mean().iloc[-1]
        price = float(close.iloc[-1])
        last_candle_up = float(close.iloc[-1]) > float(close.iloc[-2])

        # --- REAL STRATEGY ---
        score = 50
        reasons = []
        if rsi < 30:
            score += 25; reasons.append("RSI Oversold")
        elif rsi > 70:
            score -= 25; reasons.append("RSI Overbought")
        if price > ema20:
            score += 15; reasons.append("Trend UP")
        else:
            score -= 15; reasons.append("Trend DOWN")
        if last_candle_up:
            score += 10
        else:
            score -= 10

        if score >= 70:
            side = "BUY"; status = "🔥 STRONG"
        elif score >= 60:
            side = "BUY"; status = "⚡ MEDIUM"
        elif score <= 30:
            side = "SELL"; status = "🔥 STRONG"
        elif score <= 40:
            side = "SELL"; status = "⚡ MEDIUM"
        else:
            side = "WAIT"; status = "⏳ WAIT"

        conf = max(55, min(92, int(score)))
        return {"pair": pair, "side": side, "conf": conf, "status": status, "price": price, "rsi": round(float(rsi),1)}
    except Exception as e:
        print(f"Error {pair}: {e}")
        return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *ROMI PRO SIGNALS BOT ON - REAL STRATEGY*\n\n"
        "✅ 16 Pairs - Real Market Data\n"
        "✅ Strategy: RSI + EMA20 + Candle\n"
        "✅ Timeframe: M5\n"
        "✅ 5 Min baad REAL Result\n\n"
        "Commands:\n"
        "/all - Sary Pairs\n"
        "/signal XAUUSD - 1 Pair\n"
        "/winrate - Total Win / Loss",
        parse_mode="Markdown")

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📊 Scan ho raha hai, real market se data le raha hun... 10 sec wait karo")
    msg = "📊 *LIVE SCAN - REAL | M5*\n\n"
    signals_data = []
    for p in PAIRS:
        d = get_real_signal(p)
        if not d:
            msg += f"{p} - Data nahi mila ⏳\n"
            continue
        msg += f"{p} - {d['side']} | {d['conf']}% {d['status']} | RSI {d['rsi']}\n"
        if d['side'] != "WAIT":
            signals_data.append(d)
    msg += "\n⚠️ Sirf 80%+ STRONG waly pe trade lo"
    msg += "\n\n⏳ 5 Min baad REAL Result bhejunga."
    await update.message.reply_text(msg, parse_mode="Markdown")
    if signals_data:
        context.job_queue.run_once(check_all_results_job, EXPIRY_MIN*60, chat_id=update.effective_chat.id, data={"signals": signals_data})

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Likho: /signal XAUUSD"); return
    pair = context.args[0].upper()
    d = get_real_signal(pair)
    if not d:
        await update.message.reply_text("Data nahi mila, 1 min baad dobara try karo"); return
    msg = f"📈 *{pair} DETAIL - REAL*\n\nSide: {d['side']}\nConfidence: {d['conf']}%\nRSI: {d['rsi']}\nEntry Price: {d['price']}\nExpiry: 5 Min\n\n⏳ 5 Min baad REAL Result bhejunga."
    await update.message.reply_text(msg, parse_mode="Markdown")
    if d['side'] != "WAIT":
        context.job_queue.run_once(check_result_job, EXPIRY_MIN*60, chat_id=update.effective_chat.id, data=d)

async def winrate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total = wins + losses
    wr = round((wins/total*100),1) if total>0 else 0
    await update.message.reply_text(f"🏆 *WIN RATE - M5*\n\nWins: {wins}\nLoss: {losses}\nTotal: {total}\nWin Rate: {wr}%", parse_mode="Markdown")

async def check_result_job(context: ContextTypes.DEFAULT_TYPE):
    global wins, losses
    d = context.job.data
    new = get_real_signal(d["pair"])
    if not new:
        return
    new_price = new["price"]; entry = d["price"]; side = d["side"]
    win = (new_price > entry and side=="BUY") or (new_price < entry and side=="SELL")
    if win: wins+=1; result="WIN ✅"
    else: losses+=1; result="LOSS ❌"
    total=wins+losses; wr=round((wins/total*100),1) if total>0 else 0
    msg = f"📢 *REAL RESULT - {d['pair']}*\n\nSide tha: {side}\nEntry: {entry}\nAb Price: {new_price}\nResult: {result}\n\n🏆 Wins: {wins} | ❌ Loss: {losses} | 📊 {wr}%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg, parse_mode="Markdown")

async def check_all_results_job(context: ContextTypes.DEFAULT_TYPE):
    global wins, losses
    signals = context.job.data["signals"]
    msg = "📢 *ALL REAL RESULTS - M5*\n\n"
    for s in signals:
        new = get_real_signal(s["pair"])
        if not new: continue
        win = (new["price"] > s["price"] and s["side"]=="BUY") or (new["price"] < s["price"] and s["side"]=="SELL")
        if win: wins+=1; result="WIN ✅"
        else: losses+=1; result="LOSS ❌"
        msg += f"{s['pair']} - {s['side']} - {result}\n"
    total=wins+losses; wr=round((wins/total*100),1) if total>0 else 0
    msg += f"\n🏆 Wins: {wins}\n❌ Loss: {losses}\n📊 Win Rate: {wr}%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg, parse_mode="Markdown")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("/start - Bot On\n/all - Sary Signals\n/signal XAUUSD - 1 Pair\n/winrate - Win Rate")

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
    print("Bot Started - REAL Strategy")
    app.run_polling()

if __name__ == "__main__":
    main()
