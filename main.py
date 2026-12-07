import os, time, asyncio, random
from datetime import datetime, timedelta, timezone
import pytz
import requests
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.environ.get("TOKEN")
PKT = pytz.timezone("Asia/Karachi")

# ========== ALL PAIRS ==========
PAIRS = {
    # Forex + Gold
    "XAUUSD": "GC=F", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X", "AUDUSD": "AUDUSD=X", "USDCAD": "USDCAD=X",
    "NZDUSD": "NZDUSD=X", "USDCHF": "USDCHF=X", "EURGBP": "EURGBP=X",
    "EURJPY": "EURJPY=X", "GBPJPY": "GBPJPY=X", "EURAUD": "EURAUD=X",
    # Crypto
    "BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD", "SOLUSD": "SOL-USD",
    "LTCUSD": "LTC-USD", "XRPUSD": "XRP-USD",
    # Stocks
    "AAPL": "AAPL", "TSLA": "TSLA", "AMZN": "AMZN",
    "MSFT": "MSFT", "NVDA": "NVDA", "GOOGL": "GOOGL",
}

# ========== PRICE + DATA ==========
def get_price(symbol):
    try:
        # Yahoo Finance - Free, No API Key
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=5m"
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, timeout=10)
        data = r.json()["chart"]["result"][0]
        closes = [c for c in data["indicators"]["quote"][0]["close"] if c is not None]
        highs = [h for h in data["indicators"]["quote"][0]["high"] if h is not None]
        lows = [l for l in data["indicators"]["quote"][0]["low"] if l is not None]
        if len(closes) < 20:
            return None
        price = closes[-1]
        return {"price": price, "closes": closes, "highs": highs, "lows": lows}
    except:
        return None

def calc_rsi(closes, period=14):
    if len(closes) < period+1: return 50
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i-1]
        gains.append(max(diff, 0)); losses.append(max(-diff, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0: return 70
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 1)

def calc_ema(closes, period=50):
    if len(closes) < period: return closes[-1]
    k = 2 / (period + 1)
    ema = sum(closes[:period]) / period
    for p in closes[period:]:
        ema = p * k + ema * (1 - k)
    return round(ema, 4)

def get_next_trade_time():
    now = datetime.now(PKT)
    # Agli 5 min wali candle
    minute = (now.minute // 5 + 1) * 5
    if minute >= 60:
        nxt = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    else:
        nxt = now.replace(minute=minute, second=0, microsecond=0)
    end = nxt + timedelta(minutes=5)
    return nxt.strftime("%I:%M %p"), end.strftime("%I:%M %p")

def get_sl_tp_dist(price):
    if price > 1000: return 20, 7
    if price > 100: return 1.5, 0.5
    if price > 10: return 0.5, 0.2
    if price > 1: return 0.0020, 0.0007
    return 0.002, 0.0007

# ========== MAIN SIGNAL LOGIC - ICT + S/R + INDICATOR ==========
def get_full_signal(pair):
    sym = PAIRS.get(pair)
    if not sym: return None
    d = get_price(sym)
    if not d: return None

    price = d["price"]; closes = d["closes"]; highs = d["highs"]; lows = d["lows"]
    rsi = calc_rsi(closes)
    ema50 = calc_ema(closes, 50)

    # Support / Resistance - Pichli 20 candle ka High/Low
    res = round(max(highs[-20:]), 4)
    sup = round(min(lows[-20:]), 4)

    # ICT - FVG Check
    fvg = "NONE"
    # Last 3 candle me gap
    if len(closes) >= 3:
        if lows[-1] > highs[-3]:
            fvg = "BULLISH FVG"
        elif highs[-1] < lows[-3]:
            fvg = "BEARISH FVG"

    # ICT - Order Block
    ob = "NONE"
    if closes[-2] < closes[-1] and closes[-2] < closes[-3]:
        ob = "BULLISH OB"
    elif closes[-2] > closes[-1] and closes[-2] > closes[-3]:
        ob = "BEARISH OB"

    # ICT - Liquidity Sweep - Sab se Strong
    sweep = "NONE"
    if lows[-1] < min(lows[-10:-1]) and closes[-1] > lows[-1]:
        sweep = "SWEEP DOWN - BUY"
    elif highs[-1] > max(highs[-10:-1]) and closes[-1] < highs[-1]:
        sweep = "SWEEP UP - SELL"

    # Candle Pattern
    candle = "NEUTRAL"
    last_open = closes[-2]; last_close = closes[-1]
    if last_close > last_open and (last_close - last_open) > abs(price - last_close) * 2:
        candle = "BULLISH ENGULFING / HAMMER"
    elif last_close < last_open and (last_open - last_close) > abs(price - last_close) * 2:
        candle = "BEARISH ENGULFING / SHOOTING STAR"

    tp_dist, sl_dist = get_sl_tp_dist(price)
    t_start, t_end = get_next_trade_time()

    # ===== DECISION - 5 CHECK SYSTEM =====
    score = 50
    signal = "WAIT"
    reason = ""
    
    # BUY Conditions
    buy_points = 0
    if "SWEEP DOWN" in sweep: buy_points += 3
    if fvg == "BULLISH FVG": buy_points += 1
    if ob == "BULLISH OB": buy_points += 1
    if rsi < 45: buy_points += 1
    if price > ema50: buy_points += 1
    if abs(price - sup) / price < 0.002: buy_points += 1  # Support ke paas

    sell_points = 0
    if "SWEEP UP" in sweep: sell_points += 3
    if fvg == "BEARISH FVG": sell_points += 1
    if ob == "BEARISH OB": sell_points += 1
    if rsi > 55: sell_points += 1
    if price < ema50: sell_points += 1
    if abs(price - res) / price < 0.002: sell_points += 1

    if buy_points >= 4:
        signal = "BUY"
        score = 65 + buy_points * 3
        if score > 92: score = 92
        reason = f"ICT BUY | {sweep if 'SWEEP' in sweep else fvg + ' + ' + ob}"
        entry = price; tp = round(price + tp_dist, 4); sl = round(price - sl_dist, 4)
    elif sell_points >= 4:
        signal = "SELL"
        score = 65 + sell_points * 3
        if score > 92: score = 92
        reason = f"ICT SELL | {sweep if 'SWEEP' in sweep else fvg + ' + ' + ob}"
        entry = price; tp = round(price - tp_dist, 4); sl = round(price + sl_dist, 4)
    else:
        # Kamzor - WAIT
        if buy_points > sell_points:
            signal = "WAIT - BUY BIAS"
            score = 50 + buy_points * 2
        else:
            signal = "WAIT - SELL BIAS"
            score = 50 + sell_points * 2
        entry = price; tp = round(price + tp_dist, 4); sl = round(price - sl_dist, 4)

    action = "🟢 UP LAGAO" if signal == "BUY" else "🔴 DOWN LAGAO" if signal == "SELL" else "⏳ WAIT KARO"
    trade_advice = "TRADE LO - Strong Hai" if score >= 70 else "SKIP KARO - Kamzor Hai"

    return {
        "pair": pair, "price": round(price, 4), "signal": signal, "score": score,
        "entry": round(entry, 4), "sl": sl, "tp": tp, "rsi": rsi, "ema": ema50,
        "sup": sup, "res": res, "fvg": fvg, "ob": ob, "sweep": sweep,
        "candle": candle, "reason": reason, "action": action,
        "advice": trade_advice, "t_start": t_start, "t_end": t_end
    }

def format_signal(s):
    if not s: return "❌ Data nahi mila, dobara try karo"
    emoji = "🟢" if s["signal"] == "BUY" else "🔴" if s["signal"] == "SELL" else "⏳"
    return f"""{emoji} **{s['pair']} - {s['signal']} - {s['score']}%**

⏰ **TRADE TIME:** {s['t_start']} - {s['t_end']} (5 Min)
📊 **POCKET OPTION ACTION:** {s['action']}
💡 **ADVICE:** {s['advice']}

💰 **PRICE:** {s['price']}
🎯 **ENTRY:** {s['entry']}
🛡️ **SL (MT5 ke liye):** {s['sl']} | **TP:** {s['tp']}

📍 **SUPPORT:** {s['sup']} | **RESISTANCE:** {s['res']}
🧠 **ICT:** {s['fvg']} | {s['ob']}
⚡ **SWEEP:** {s['sweep']}
🕯️ **CANDLE:** {s['candle']}
📈 **RSI:** {s['rsi']} | **EMA50:** {s['ema']}

📝 **REASON:** {s['reason']}

⚠️ Pocket Option me Expiry = 5 Min rakho
💰 Amount = Balance ka 2% hi lagao"""

# ========== COMMANDS ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 **ROMI QUICK TRADE BOT - Pocket Option 5 Min**\n\n"
        "Commands:\n"
        "/signal XAUUSD - Ek pair ka signal\n"
        "/all - Sary pairs ka signal\n"
        "/quick - Sirf Strong (70%+) wale\n"
        "/pairs - Sary pairs ki list\n"
        "/test - Bot check",
        parse_mode="Markdown")

async def pairs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = "📋 **SARY PAIRS:**\n\n" + ", ".join(PAIRS.keys()) + "\n\nSignal ke liye likho:\n`/signal XAUUSD`\n`/all`"
    await update.message.reply_text(txt, parse_mode="Markdown")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Likho: `/signal XAUUSD`", parse_mode="Markdown"); return
    pair = context.args[0].upper()
    if "BTC" in pair and "USD" not in pair: pair = "BTCUSD"
    if pair not in PAIRS:
        await update.message.reply_text(f"❌ {pair} nahi hai. /pairs likho"); return
    await update.message.reply_text("⏳ Scanning... ICT + S/R + RSI check ho raha hai...")
    s = get_full_signal(pair)
    await update.message.reply_text(format_signal(s), parse_mode="Markdown")

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Sary Pairs Scan ho rahe hain... 30 sec wait karo...")
    msg = "📊 **SARY PAIRS - QUICK TRADE (M5)**\n\n"
    for pair in PAIRS:
        s = get_full_signal(pair)
        if s:
            e = "🟢" if s["signal"]=="BUY" else "🔴" if s["signal"]=="SELL" else "⏳"
            msg += f"{e} {pair} - {s['signal']} {s['score']}% | {s['t_start']} | RSI {s['rsi']}\n"
        time.sleep(0.3)
    msg += "\nDetail ke liye: `/signal XAUUSD`"
    await update.message.reply_text(msg, parse_mode="Markdown")

async def quick_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Sirf Strong Signals dhoond raha hun...")
    found = []
    for pair in PAIRS:
        s = get_full_signal(pair)
        if s and s["score"] >= 70 and s["signal"] in ["BUY","SELL"]:
            found.append(s)
        time.sleep(0.3)
    if not found:
        await update.message.reply_text("⏳ Abhi koi Strong (70%+) nahi hai. 10
