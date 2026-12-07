import os, time, requests, pytz
from datetime import datetime, timedelta
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.environ.get("TOKEN")
PKT = pytz.timezone("Asia/Karachi")

PAIRS = {
 "XAUUSD": "GC=F", "EURUSD": "EURUSD=X",
 "GBPUSD": "GBPUSD=X", "USDJPY": "USDJPY=X",
 "AUDUSD": "AUDUSD=X", "USDCAD": "USDCAD=X",
 "NZDUSD": "NZDUSD=X", "USDCHF": "USDCHF=X",
 "EURGBP": "EURGBP=X", "EURJPY": "EURJPY=X",
 "GBPJPY": "GBPJPY=X", "EURAUD": "EURAUD=X",
 "BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD",
 "SOLUSD": "SOL-USD", "LTCUSD": "LTC-USD",
 "XRPUSD": "XRP-USD", "AAPL": "AAPL",
 "TSLA": "TSLA", "AMZN": "AMZN",
 "MSFT": "MSFT", "NVDA": "NVDA",
 "GOOGL": "GOOGL",
}

def get_price(sym):
    try:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/"
        url = url + sym + "?range=1d&interval=5m"
        h = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=h, timeout=10)
        d = r.json()["chart"]["result"][0]
        q = d["indicators"]["quote"][0]
        closes = [c for c in q["close"] if c is not None]
        highs = [c for c in q["high"] if c is not None]
        lows = [c for c in q["low"] if c is not None]
        if len(closes) < 20:
            return None
        return {"p": closes[-1], "c": closes, "h": highs, "l": lows}
    except:
        return None

def rsi_calc(c, period=14):
    if len(c) < period + 1:
        return 50
    gains = []
    losses = []
    for i in range(1, len(c)):
        diff = c[i] - c[i-1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    ag = sum(gains[-period:]) / period
    al = sum(losses[-period:]) / period
    if al == 0:
        return 70
    rs = ag / al
    return round(100 - (100 / (1 + rs)), 1)

def ema_calc(c, period=50):
    if len(c) < period:
        return c[-1]
    k = 2 / (period + 1)
    ema = sum(c[:period]) / period
    for p in c[period:]:
        ema = p * k + ema * (1 - k)
    return round(ema, 4)

def next_time():
    now = datetime.now(PKT)
    m = (now.minute // 5 + 1) * 5
    if m >= 60:
        nxt = now.replace(minute=0, second=0)
        nxt = nxt + timedelta(hours=1)
    else:
        nxt = now.replace(minute=m, second=0)
    end = nxt + timedelta(minutes=5)
    return nxt.strftime("%I:%M %p"), end.strftime("%I:%M %p")

def sltp(price):
    if price > 1000:
        return 20, 7
    if price > 100:
        return 1.5, 0.5
    if price > 10:
        return 0.5, 0.2
    return 0.0020, 0.0007

def get_signal(pair):
    sym = PAIRS.get(pair)
    if not sym:
        return None
    d = get_price(sym)
    if not d:
        return None
    price = d["p"]
    closes = d["c"]
    highs = d["h"]
    lows = d["l"]
    rsi = rsi_calc(closes)
    ema = ema_calc(closes, 50)
    res = round(max(highs[-20:]), 4)
    sup = round(min(lows[-20:]), 4)
    fvg = "NONE"
    if len(closes) >= 3:
        if lows[-1] > highs[-3]:
            fvg = "BULLISH FVG"
        elif highs[-1] < lows[-3]:
            fvg = "BEARISH FVG"
    ob = "NONE"
    if closes[-2] < closes[-1] and closes[-2] < closes[-3]:
        ob = "BULLISH OB"
    elif closes[-2] > closes[-1] and closes[-2] > closes[-3]:
        ob = "BEARISH OB"
    sweep = "NONE"
    if lows[-1] < min(lows[-10:-1]) and closes[-1] > lows[-1]:
        sweep = "SWEEP DOWN BUY"
    elif highs[-1] > max(highs[-10:-1]) and closes[-1] < highs[-1]:
        sweep = "SWEEP UP SELL"
    candle = "NEUTRAL"
    if closes[-1] > closes[-2]:
        candle = "BULLISH CANDLE"
    elif closes[-1] < closes[-2]:
        candle = "BEARISH CANDLE"
    tp_d, sl_d = sltp(price)
    t1, t2 = next_time()
    buy = 0
    if "SWEEP DOWN" in sweep:
        buy += 3
    if fvg == "BULLISH FVG":
        buy += 1
    if ob == "BULLISH OB":
        buy += 1
    if rsi < 45:
        buy += 1
    if price > ema:
        buy += 1
    if abs(price - sup) / price < 0.002:
        buy += 1
    sell = 0
    if "SWEEP UP" in sweep:
        sell += 3
    if fvg == "BEARISH FVG":
        sell += 1
    if ob == "BEARISH OB":
        sell += 1
    if rsi > 55:
        sell += 1
    if price < ema:
        sell += 1
    if abs(price - res) / price < 0.002:
        sell += 1
    sig = "WAIT"
    score = 50
    reason = "No Clear Setup"
    if buy >= 4:
        sig = "BUY"
        score = 65 + buy * 3
        if score > 92:
            score = 92
        reason = "ICT BUY - " + fvg + " + " + ob
        tp = round(price + tp_d, 4)
        sl = round(price - sl_d, 4)
    elif sell >= 4:
        sig = "SELL"
        score = 65 + sell * 3
        if score > 92:
            score = 92
        reason = "ICT SELL - " + fvg + " + " + ob
        tp = round(price - tp_d, 4)
        sl = round(price + sl_d, 4)
    else:
        if buy > sell:
            sig = "WAIT BUY BIAS"
            score = 50 + buy * 2
        else:
            sig = "WAIT SELL BIAS"
            score = 50 + sell * 2
        tp = round(price + tp_d, 4)
        sl = round(price - sl_d, 4)
    act = "WAIT KARO"
    if sig == "BUY":
        act = "UP LAGAO"
    if sig == "SELL":
        act = "DOWN LAGAO"
    adv = "SKIP KARO"
    if score >= 70:
        adv = "TRADE LO Strong Hai"
    return {
        "pair": pair, "price": round(price, 4),
        "sig": sig, "score": score,
        "entry": round(price, 4), "sl": sl, "tp": tp,
        "rsi": rsi, "ema": ema, "sup": sup, "res": res,
        "fvg": fvg, "ob": ob, "sweep": sweep,
        "candle": candle, "reason": reason,
        "act": act, "adv": adv, "t1": t1, "t2": t2
    }

def fmt(s):
    if not s:
        return "Data nahi mila"
    return (
        f"{s['pair']} - {s['sig']} - {s['score']}%\n\n"
        f"TRADE TIME: {s['t1']} - {s['t2']} (5 Min)\n"
        f"ACTION: {s['act']}\n"
        f"ADVICE: {s['adv']}\n\n"
        f"PRICE: {s['price']}\n"
        f"ENTRY: {s['entry']}\n"
        f"SL: {s['sl']} | TP: {s['tp']}\n\n"
        f"SUPPORT: {s['sup']} | RES: {s['res']}\n"
        f"ICT: {s['fvg']} | {s['ob']}\n"
        f"SWEEP: {s['sweep']}\n"
        f"CANDLE: {s['candle']}\n"
        f"RSI: {s['rsi']} | EMA50: {s['ema']}\n\n"
        f"REASON: {s['reason']}\n\n"
        f"Pocket Option Expiry = 5 Min\n"
        f"Amount = Balance ka 2%"
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = "ROMI QUICK TRADE BOT\n\n"
    txt += "/signal XAUUSD - Ek pair\n"
    txt += "/all - Sary pairs\n"
    txt += "/quick - Sirf Strong\n"
    txt += "/pairs - List\n"
    txt += "/test - Check"
    await update.message.reply_text(txt)

async def pairs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = "SARY PAIRS:\n\n"
    txt += ", ".join(PAIRS.keys())
    txt += "\n\nLikho: /signal XAUUSD"
    await update.message.reply_text(txt)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Likho: /signal XAUUSD")
        return
    pair = context.args[0].upper()
    if "BTC" in pair and "USD" not in pair:
        pair = "BTCUSD"
    if pair not in PAIRS:
        await update.message.reply_text("Pair nahi hai. /pairs likho")
        return
    await update.message.reply_text("Scanning...")
    s = get_signal(pair)
    await update.message.reply_text(fmt(s))

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sary Scan ho rahe hain... 30 sec wait")
    msg = "SARY PAIRS - M5\n\n"
    for pair in PAIRS:
        s = get_signal(pair)
        if s:
            msg += f"{pair} - {s['sig']} {s['score']}% | {s['t1']} | RSI {s['rsi']}\n"
        time.sleep(0.3)
    msg += "\nDetail: /signal XAUUSD"
    await update.message.reply_text(msg)

async def quick_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Strong dhoond raha hun...")
    found = False
    for pair in PAIRS:
        s = get_signal(pair)
        if s and s["score"] >= 70 and s["sig"] in ["BUY", "SELL"]:
            await update.message.reply_text(fmt(s))
            found = True
        time.sleep(0.3)
    if not found:
        await update.message.reply_text("Abhi koi Strong nahi hai. 10 min baad try karo")

async def test_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot LIVE hai. /quick bhejo")

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("pairs", pairs_cmd))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("all", all_cmd))
    app.add_handler(CommandHandler("quick", quick_cmd))
    app.add_handler(CommandHandler("test", test_cmd))
    print("Bot Started")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
