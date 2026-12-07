import os, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
import yfinance as yf
import pandas as pd
import numpy as np

TOKEN = os.getenv("TOKEN")

# --- REAL PAIRS - SIRF ASLI MARKET ---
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

# --- OTC PAIRS - SIRF OTC, ALAG LIST ---
OTC_MAP = {
    "EURUSD-OTC": "EURUSD=X",
    "GBPUSD-OTC": "GBPUSD=X",
    "USDJPY-OTC": "USDJPY=X",
    "AUDUSD-OTC": "AUDUSD=X",
    "USDCAD-OTC": "USDCAD=X",
    "NZDUSD-OTC": "NZDUSD=X",
    "EURGBP-OTC": "EURGBP=X",
    "EURJPY-OTC": "EURJPY=X",
    "GBPJPY-OTC": "GBPJPY=X",
    "XAUUSD-OTC": "GC=F",
    "BTCUSD-OTC": "BTC-USD",
    "ETHUSD-OTC": "ETH-USD",
    "USDCHF-OTC": "USDCHF=X",
    "EURCHF-OTC": "EURCHF=X",
}

PAIRS = list(YAHOO_MAP.keys())
OTC_PAIRS = list(OTC_MAP.keys())
EXPIRY_MIN = 5

# Winrate ALAG ALAG
wins_real = 0
losses_real = 0
wins_otc = 0
losses_otc = 0

def get_rsi(close, period=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0).ewm(alpha=1/period, adjust=False).mean()
    loss = -delta.where(delta < 0, 0).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def get_ict_signal(pair):
    try:
        is_otc = pair in OTC_MAP
        if is_otc:
            symbol = OTC_MAP[pair]
        else:
            symbol = YAHOO_MAP.get(pair, pair)
        df = yf.download(symbol, period="2d", interval="5m", progress=False, auto_adjust=True)
        if df.empty or len(df) < 50:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        close = df['Close']
        high = df['High']
        low = df['Low']
        price = float(close.iloc[-1])
        rsi = float(get_rsi(close).iloc[-1])
        ema20 = float(close.ewm(span=20).mean().iloc[-1])
        lookback = df.tail(25)
        support = float(lookback['Low'].min())
        resistance = float(lookback['High'].max())
        atr = float((high - low).rolling(14).mean().iloc[-1])
        near_support = abs(price - support) <= atr * 0.6
        near_resistance = abs(price - resistance) <= atr * 0.6

        bull_fvg = False
        bear_fvg = False
        for i in range(len(df)-10, len(df)-2):
            c1_high = float(high.iloc[i])
            c1_low = float(low.iloc[i])
            c3_high = float(high.iloc[i+2])
            c3_low = float(low.iloc[i+2])
            if c1_high < c3_low and c1_high <= price <= c3_low:
                bull_fvg = True
            if c1_low > c3_high and c3_high <= price <= c1_low:
                bear_fvg = True

        prev_high = float(high.iloc[-6:-1].max())
        prev_low = float(low.iloc[-6:-1].min())
        bos_up = price > prev_high
        bos_down = price < prev_low
        sweep_bull = float(low.iloc[-2]) < support and price > support
        sweep_bear = float(high.iloc[-2]) > resistance and price < resistance

        bull_score = 50
        bear_score = 50
        reasons = []
        if bull_fvg:
            bull_score += 20
            reasons.append("Bullish FVG")
        if bear_fvg:
            bear_score += 20
            reasons.append("Bearish FVG")
        if near_support:
            bull_score += 20
            reasons.append("At Support")
        if near_resistance:
            bear_score += 20
            reasons.append("At Resistance")
        if bos_up:
            bull_score += 15
            reasons.append("BOS UP")
        if bos_down:
            bear_score += 15
            reasons.append("BOS DOWN")
        if sweep_bull:
            bull_score += 15
            reasons.append("Sweep UP")
        if sweep_bear:
            bear_score += 15
            reasons.append("Sweep DOWN")
        if rsi < 35:
            bull_score += 10
        elif rsi > 65:
            bear_score += 10
        if price > ema20:
            bull_score += 5
        else:
            bear_score += 5

        if bull_score >= 80 and bull_score > bear_score:
            side = "BUY"
            conf = min(95, bull_score)
            status = "🔥 STRONG ICT"
        elif bear_score >= 80 and bear_score > bull_score:
            side = "SELL"
            conf = min(95, bear_score)
            status = "🔥 STRONG ICT"
        elif bull_score >= 65 and bull_score > bear_score:
            side = "BUY"
            conf = bull_score
            status = "⚡ MEDIUM ICT"
        elif bear_score >= 65 and bear_score > bull_score:
            side = "SELL"
            conf = bear_score
            status = "⚡ MEDIUM ICT"
        else:
            side = "WAIT"
            conf = 55
            status = "⏳ WAIT"

        ict_reason = " + ".join(reasons) if reasons else "No ICT Setup"
        if side == "BUY":
            sl = support
            tp = resistance
        elif side == "SELL":
            sl = resistance
            tp = support
        else:
            sl = price
            tp = price

        return {"pair": pair, "side": side, "conf": int(conf), "status": status, "price": price, "rsi": round(rsi,1), "reason": ict_reason, "support": support, "resistance": resistance, "sl": sl, "tp": tp, "fvg": "Bull FVG" if bull_fvg else ("Bear FVG" if bear_fvg else "No FVG"), "is_otc": is_otc}
    except Exception as e:
        print(f"Error {pair}: {e}")
        return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤖 *ROMI PRO ICT BOT ON 🔥*\n\n✅ REAL alag, OTC alag\n✅ ICT - FVG + Support/Res + BOS + Sweep\n✅ Timeframe: M5\n\n*REAL Commands:*\n/all - Sirf Real Pairs\n/signal XAUUSD - Real Detail\n/winrate - Real Win Rate\n\n*OTC Commands:*\n/otc - Sirf OTC Pairs\n/signal EURUSD-OTC - OTC Detail\n/winrateotc - OTC Win Rate", parse_mode="Markdown")

# ===== REAL WALA HISSA - SIRF REAL =====
async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📊 REAL Scan ho raha hai... 15 sec wait karo")
    msg = "📊 *LIVE SCAN - REAL ONLY | M5*\n\n"
    signals_data = []
    for p in PAIRS:
        d = get_ict_signal(p)
        if not d:
            msg += f"{p} - Data nahi mila ⏳\n"
            continue
        msg += f"{p} - {d['side']} | {d['conf']}% {d['status']} | RSI {d['rsi']} | Entry {d['price']:.2f}\n"
        if d['side'] != "WAIT":
            signals_data.append(d)
    msg += "\n⚠️ Sirf 80%+ STRONG ICT waly pe trade lo\n⏳ 5 Min baad REAL Result bhejunga."
    await update.message.reply_text(msg, parse_mode="Markdown")
    if signals_data and context.job_queue:
        context.job_queue.run_once(check_real_results_job, EXPIRY_MIN*60, chat_id=update.effective_chat.id, data={"signals": signals_data})

# ===== OTC WALA HISSA - SIRF OTC =====
async def otc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📊 OTC Scan ho raha hai... 15 sec wait karo")
    msg = "📊 *LIVE SCAN - OTC ONLY | M5*\n⚠️ OTC = Proxy Price (Real Pair se)\n\n"
    signals_data = []
    for p in OTC_PAIRS:
        d = get_ict_signal(p)
        if not d:
            msg += f"{p} - Data nahi mila ⏳\n"
            continue
        msg += f"{p} - {d['side']} | {d['conf']}% {d['status']} | RSI {d['rsi']} | Entry {d['price']:.2f}\n"
        if d['side'] != "WAIT":
            signals_data.append(d)
    msg += "\n⚠️ Sirf 80%+ STRONG ICT waly pe trade lo\n⏳ 5 Min baad OTC Result bhejunga."
    await update.message.reply_text(msg, parse_mode="Markdown")
    if signals_data and context.job_queue:
        context.job_queue.run_once(check_otc_results_job, EXPIRY_MIN*60, chat_id=update.effective_chat.id, data={"signals": signals_data})

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Likho: /signal XAUUSD ya /signal EURUSD-OTC")
        return
    pair = context.args[0].upper()
    d = get_ict_signal(pair)
    if not d:
        await update.message.reply_text("Data nahi mila, 1 min baad dobara try karo")
        return
    if d['is_otc']:
        title = f"📈 *{pair} OTC DETAIL*"
        tag = "OTC - Proxy Price"
        job_func = check_otc_result_job
    else:
        title = f"📈 *{pair} REAL DETAIL*"
        tag = "REAL Market"
        job_func = check_real_result_job
    msg = f"{title}\n({tag})\n\nSide: {d['side']}\nConfidence: {d['conf']}% {d['status']}\nRSI: {d['rsi']}\nEntry: {d['price']:.2f}\nSL: {d['sl']:.2f}\nTP: {d['tp']:.2f}\nSupport: {d['support']:.2f}\nResistance: {d['resistance']:.2f}\nFVG: {d['fvg']}\nReason: {d['reason']}\nExpiry: 5 Min"
    await update.message.reply_text(msg, parse_mode="Markdown")
    if d['side'] != "WAIT" and context.job_queue:
        context.job_queue.run_once(job_func, EXPIRY_MIN*60, chat_id=update.effective_chat.id, data=d)

async def winrate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total = wins_real + losses_real
    wr = round((wins_real/total*100),1) if total>0 else 0
    await update.message.reply_text(f"🏆 *WIN RATE - REAL ONLY*\n\nWins: {wins_real}\nLoss: {losses_real}\nTotal: {total}\nWin Rate: {wr}%", parse_mode="Markdown")

async def winrate_otc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total = wins_otc + losses_otc
    wr = round((wins_otc/total*100),1) if total>0 else 0
    await update.message.reply_text(f"🏆 *WIN RATE - OTC ONLY*\n\nWins: {wins_otc}\nLoss: {losses_otc}\nTotal: {total}\nWin Rate: {wr}%", parse_mode="Markdown")

# --- REAL RESULT JOBS ---
async def check_real_result_job(context: ContextTypes.DEFAULT_TYPE):
    global wins_real, losses_real
    d = context.job.data
    new = get_ict_signal(d["pair"])
    if not new:
        return
    win = (new["price"] > d["price"] and d["side"]=="BUY") or (new["price"] < d["price"] and d["side"]=="SELL")
    if win:
        wins_real += 1
        result = "WIN ✅"
    else:
        losses_real += 1
        result = "LOSS ❌"
    total = wins_real + losses_real
    wr = round((wins_real/total*100),1) if total>0 else 0
    msg = f"📢 *REAL RESULT - {d['pair']}*\n\nSide tha: {d['side']}\nEntry: {d['price']:.2f}\nAb Price: {new['price']:.2f}\nResult: {result}\n\n🏆 REAL Wins: {wins_real} | ❌ Loss: {losses_real} | 📊 {wr}%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg, parse_mode="Markdown")

async def check_real_results_job(context: ContextTypes.DEFAULT_TYPE):
    global wins_real, losses_real
    signals = context.job.data["signals"]
    msg = "📢 *REAL RESULTS ONLY - M5*\n\n"
    for s in signals:
        new = get_ict_signal(s["pair"])
        if not new:
            continue
        win = (new["price"] > s["price"] and s["side"]=="BUY") or (new["price"] < s["price"] and s["side"]=="SELL")
        if win:
            wins_real += 1
            result = "WIN ✅"
        else:
            losses_real += 1
            result = "LOSS ❌"
        msg += f"{s['pair']} - {s['side']} | {s['price']:.2f} -> {new['price']:.2f} - {result}\n"
    total = wins_real + losses_real
    wr = round((wins_real/total*100),1) if total>0 else 0
    msg += f"\n🏆 REAL Wins: {wins_real}\n❌ Loss: {losses_real}\n📊 Win Rate: {wr}%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg, parse_mode="Markdown")

# --- OTC RESULT JOBS - ALAG ---
async def check_otc_result_job(context: ContextTypes.DEFAULT_TYPE):
    global wins_otc, losses_otc
    d = context.job.data
    new = get_ict_signal(d["pair"])
    if not new:
        return
    win = (new["price"] > d["price"] and d["side"]=="BUY") or (new["price"] < d["price"] and d["side"]=="SELL")
    if win:
        wins_otc += 1
        result = "WIN ✅"
    else:
        losses_otc += 1
        result = "LOSS ❌"
    total = wins_otc + losses_otc
    wr = round((wins_otc/total*100),1) if total>0 else 0
    msg = f"📢 *OTC RESULT - {d['pair']}*\n\nSide tha: {d['side']}\nEntry: {d['price']:.2f}\nAb Price: {new['price']:.2f}\nResult: {result}\n\n🏆 OTC Wins: {wins_otc} | ❌ Loss: {losses_otc} | 📊 {wr}%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg, parse_mode="Markdown")

async def check_otc_results_job(context: ContextTypes.DEFAULT_TYPE):
    global wins_otc, losses_otc
    signals = context.job.data["signals"]
    msg = "📢 *OTC RESULTS ONLY - M5*\n\n"
    for s in signals:
        new = get_ict_signal(s["pair"])
        if not new:
            continue
        win = (new["price"] > s["price"] and s["side"]=="BUY") or (new["price"] < s["price"] and s["side"]=="SELL")
        if win:
            wins_otc += 1
            result = "WIN ✅"
        else:
            losses_otc += 1
            result = "LOSS ❌"
        msg += f"{s['pair']} - {s['side']} | {s['price']:.2f} -> {new['price']:.2f} - {result}\n"
    total = wins_otc + losses_otc
    wr = round((wins_otc/total*100),1) if total>0 else 0
    msg += f"\n🏆 OTC Wins: {wins_otc}\n❌ Loss: {losses_otc}\n📊 Win Rate: {wr
