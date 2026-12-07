import os, sys, json, urllib.request, threading, time, traceback, ssl
from datetime import datetime, timedelta
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# --- FIX 1: Fatal Error 134 ka Fix - Buffer Lock khatam ---
sys.stdout.reconfigure(line_buffering=True)
sys.stderr.reconfigure(line_buffering=True)
ssl._create_default_https_context = ssl._create_unverified_context

# --- FIX 2: Flask - Render ko zinda rakhne ke liye, 2 bar nahi chalega ---
app_flask = Flask(__name__)
@app_flask.route('/')
def home():
    return "Bot ON Romi - Quick Trade"
def run_flask():
    try:
        port = int(os.environ.get("PORT", 10000))
        app_flask.run(host="0.0.0.0", port=port, use_reloader=False, threaded=True)
    except Exception as e:
        print("Flask Fail (Bot phir bhi chalega):", e, flush=True)
flask_thread = threading.Thread(target=run_flask, daemon=True)
flask_thread.start()

TOKEN = os.getenv("TOKEN")
MY_CHAT_ID = 5148654366

PAIRS = {
    "XAUUSD": "GC=F", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X", "AUDUSD": "AUDUSD=X", "USDCHF": "USDCHF=X",
    "USDCAD": "USDCAD=X", "NZDUSD": "NZDUSD=X", "EURGBP": "EURGBP=X",
    "EURJPY": "EURJPY=X", "GBPJPY": "GBPJPY=X",
    "BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD",
    "AAPL": "AAPL", "TSLA": "TSLA", "AMZN": "AMZN", "MSFT": "MSFT", "NVDA": "NVDA", "GOOGL": "GOOGL", "META": "META",
}

def get_trade_time():
    now = datetime.now()
    minute = (now.minute // 5 + 1) * 5
    if minute >= 60:
        nxt = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    else:
        nxt = now.replace(minute=minute, second=0, microsecond=0)
    end = nxt + timedelta(minutes=5)
    return f"{nxt.strftime('%I:%M %p')} - {end.strftime('%I:%M %p')} wali Candle"

def get_json_debug(url):
    sep = "&" if "?" in url else "?"
    url2 = f"{url}{sep}t={int(time.time())}"
    try:
        req = urllib.request.Request(url2, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=12) as r:
            return json.loads(r.read().decode()), "OK"
    except Exception as e:
        return None, str(e)[:120]

def get_json(url):
    d, err = get_json_debug(url)
    if d is None:
        raise Exception(err)
    return d

def get_exness_gold():
    try:
        d = get_json("https://data-api.binance.vision/api/v3/ticker/price?symbol=PAXGUSDT")
        return round(float(d["price"]) - 3, 2)
    except:
        pass
    try:
        d = get_json("https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT-SWAP")
        return round(float(d["data"][0]["last"]), 2)
    except:
        pass
    try:
        d = get_json("https://data-asg.goldprice.org/dbXRates/USD")
        return round(float(d["items"][0]["xauPrice"]), 2)
    except:
        pass
    try:
        d = get_json("https://api.gold-api.com/price/XAU")
        return round(float(d["price"]), 2)
    except:
        pass
    return 0

def get_candles(symbol, tf="5m", limit=100):
    if symbol == "GC=F":
        try:
            d = get_json(f"https://data-api.binance.vision/api/v3/klines?symbol=PAXGUSDT&interval={tf}&limit={limit}")
            closes = [float(c[4]) - 3 for c in d]
            highs = [float(c[2]) - 3 for c in d]
            lows = [float(c[3]) - 3 for c in d]
            fake = [[0, 0, h, l, c, 0] for h, l, c in zip(highs, lows, closes)]
            return closes, highs, lows, fake
        except Exception as e:
            print("Vision Fail:", e, flush=True)
        try:
            d = get_json(f"https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar={tf}&limit={limit}")
            data = d["data"][::-1]
            closes = [float(c[4]) for c in data]
            highs = [float(c[2]) for c in data]
            lows = [float(c[3]) for c in data]
            fake = [[0, c[1], c[2], c[3], c[4], 0] for c in data]
            return closes, highs, lows, fake
        except Exception as e:
            print("OKX Fail:", e, flush=True)
        return [], [], [], []
    try:
        if "=X" in symbol:
            bin_sym = symbol.replace("=X", "") + "USDT"
        elif "-USD" in symbol:
            bin_sym = symbol.replace("-USD", "") + "USDT"
        else:
            bin_sym = symbol + "USDT"
        d = get_json(f"https://data-api.binance.vision/api/v3/klines?symbol={bin_sym}&interval={tf}&limit={limit}")
        closes = [float(c[4]) for c in d]
        highs = [float(c[2]) for c in d]
        lows = [float(c[3]) for c in d]
        fake = [[0, c[1], c[2], c[3], c[4], 0] for c in d]
        return closes, highs, lows, fake
    except:
        pass
    try:
        d = get_json(f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?interval={tf}&range=2d")
        q = d["chart"]["result"][0]["indicators"]["quote"][0]
        closes = [float(x) for x in q["close"] if x is not None]
        highs = [float(x) for x in q["high"] if x is not None]
        lows = [float(x) for x in q["low"] if x is not None]
        fake = [[0, 0, h, l, c, 0] for h, l, c in zip(highs, lows, closes)]
        return closes[-limit:], highs[-limit:], lows[-limit:], fake[-limit:]
    except:
        pass
    return [], [], [], []

def rsi_calc(closes, period=14):
    if len(closes) < period + 1:
        return 50
    gains = 0
    losses = 0
    for i in range(1, period + 1):
        d = closes[-i] - closes[-i - 1]
        if d > 0:
            gains += d
        else:
            losses += -d
    if losses == 0:
        return 80
    rs = (gains / period) / (losses / period)
    return round(100 - (100 / (1 + rs)), 1)

def ema_calc(closes, period):
    if len(closes) < period:
        return closes[-1] if closes else 0
    k = 2 / (period + 1)
    ema = closes[0]
    for c in closes:
        ema = c * k + ema * (1 - k)
    return ema

def get_sr(highs, lows):
    if not highs:
        return 0, 0
    return round(min(lows[-50:]), 4), round(max(highs[-50:]), 4)

def check_fvg(data):
    if len(data) < 3:
        return "NO"
    if float(data[-3][2]) < float(data[-1][3]):
        return "BULLISH FVG"
    if float(data[-3][3]) > float(data[-1][2]):
        return "BEARISH FVG"
    return "NO"

def check_ob(data):
    if len(data) < 5:
        return "NO"
    if float(data[-1][4]) > float(data[-1][1]):
        return "BULLISH OB"
    else:
        return "BEARISH OB"

def check_fake(data, sup, res):
    if len(data) < 5:
        return "NO"
    lh = float(data[-1][2])
    ll = float(data[-1][3])
    lc = float(data[-1][4])
    if lh > res and lc < res:
        return "FAKE BREAKOUT UP - SELL"
    if ll < sup and lc > sup:
        return "FAKE BREAKOUT DOWN - BUY"
    if ll < sup and (lc - ll) > 5:
        return "LIQUIDITY SWEEP DOWN - BUY"
    if lh > res and (lh - lc) > 5:
        return "LIQUIDITY SWEEP UP - SELL"
    return "NO"

def analyze_tf(pair_key, tf_label, tf):
    symbol = PAIRS.get(pair_key.upper(), "EURUSD=X")
    closes, highs, lows, data = get_candles(symbol, tf, 100)
    if not closes:
        return None
    price = closes[-1]
    rsi = rsi_calc(closes)
    ema50 = ema_calc(closes, 50)
    ema200 = ema_calc(closes, 200)
    sup, res = get_sr(highs, lows)
    fvg = check_fvg(data)
    ob = check_ob(data)
    fake = check_fake(data, sup, res)
    if price > ema50 and price > ema200:
        trend = "BULLISH"
    elif price < ema50 and price < ema200:
        trend = "BEARISH"
    else:
        trend = "SIDEWAYS"
    if price > res:
        bos = "BOS UP"
    elif price < sup:
        bos = "BOS DOWN"
    else:
        bos = "NO"
    return {"tf": tf_label, "price": round(price, 4), "rsi": rsi, "ema50": round(ema50, 4), "ema200": round(ema200, 4), "sup": sup, "res": res, "fvg": fvg, "ob": ob, "trend": trend, "bos": bos, "fake": fake, "closes": closes}

def predict_next_m5(m5):
    if not m5:
        return "WAIT", 0, []
    price = m5["price"]
    rsi = m5["rsi"]
    closes = m5["closes"]
    up = 0
    down = 0
    reasons = []
    if rsi < 30:
        up += 25
        reasons.append("RSI Oversold - UP")
    elif rsi > 70:
        down += 25
        reasons.append("RSI Overbought - DOWN")
    elif rsi < 45:
        up += 10
        reasons.append("RSI Neeche se Upar")
    elif rsi > 55:
        down += 10
        reasons.append("RSI Upar se Neeche")
    if price > m5["ema50"]:
        up += 20
        reasons.append("Price EMA ke Upar")
    else:
        down += 20
        reasons.append("Price EMA ke Neeche")
    if closes[-1] > closes[-3]:
        up += 15
        reasons.append("Last 3 Candle UP")
    else:
        down += 15
        reasons.append("Last 3 Candle DOWN")
    if abs(price - m5["sup"]) / price < 0.001:
        up += 20
        reasons.append("Support pe hai")
    if abs(price - m5["res"]) / price < 0.001:
        down += 20
        reasons.append("Resistance pe hai")
    total = up + down
    if up > down:
        if total > 0:
            conf = round(up / total * 100)
        else:
            conf = 50
        return "🟢 UP - CALL", conf, reasons
    else:
        if total > 0:
            conf = round(down / total * 100)
        else:
            conf = 50
        return "🔴 DOWN - PUT", conf, reasons

def get_full_signal(pair_key):
    m5 = analyze_tf(pair_key, "M5", "5m")
    m10 = analyze_tf(pair_key, "M10", "15m")
    m30 = analyze_tf(pair_key, "M30", "30m")
    if not m5:
        return None
    price = m5["price"]
    sup = m5["sup"]
    res = m5["res"]
    if pair_key.upper() == "XAUUSD":
        exness = get_exness_gold()
    else:
        exness = price
    nxt, conf, reasons = predict_next_m5(m5)
    if "UP" in nxt:
        q_action = "BUY / CALL 🟢"
        q_entry = price
        q_sl = sup
        q_tp = res
        q_tp2 = round(price + (res - price) * 1.5, 4)
    else:
        q_action = "SELL / PUT 🔴"
        q_entry = price
        q_sl = res
        q_tp = sup
        q_tp2 = round(price - (price - sup) * 1.5, 4)
    signal = "WAIT"
    entry = "-"
    tp = "-"
    sl = "-"
    reason = "Abhi ICT Setup Pura Nahi"
    plan = "Wait karo, neeche dono plan dekho"
    if "FAKE BREAKOUT DOWN" in m5["fake"] or "SWEEP DOWN" in m5["fake"]:
        signal = "BUY"
        entry = price
        tp = round(price + 20, 4)
        sl = round(price - 7, 4)
        reason = "ICT BUY - Fake Breakout + Sweep"
        plan = "Abhi BUY lo"
    elif "FAKE BREAKOUT UP" in m5["fake"] or "SWEEP UP" in m5["fake"]:
        signal = "SELL"
        entry = price
        tp = round(price - 20, 4)
        sl = round(price + 7, 4)
        reason = "ICT SELL - Fake Breakout + Sweep"
        plan = "Abhi SELL lo"
    elif m5["fvg"] == "BULLISH FVG" and "BULLISH" in m5["ob"]:
        signal = "BUY"
        entry = price
        tp = round(price + 20, 4)
        sl = round(price - 7, 4)
        reason = "ICT BUY - FVG + OB"
        plan = "Abhi BUY lo"
    elif m5["fvg"] == "BEARISH FVG" and "BEARISH" in m5["ob"]:
        signal = "SELL"
        entry = price
        tp = round(price - 20, 4)
        sl = round(price + 7, 4)
        reason = "ICT SELL - FVG + OB"
        plan = "Abhi SELL lo"
    buy_plan = f"AGAR {sup} (Support) pe Bullish Candle bane TO BUY\nBUY: {sup} | SL: {round(float(sup) - 7, 4)} | TP: {round(float(sup) + 20, 4)}"
    sell_plan = f"AGAR {res} (Resistance) pe Bearish Candle bane TO SELL\nSELL: {res} | SL: {round(float(res) + 7, 4)} | TP: {round(float(res) - 20, 4)}"
    def tf_move(d):
        if not d:
            return "NO DATA"
        if d["trend"] == "BULLISH":
            return f"🟢 UPAR - {d['price']} se {d['res']} tak"
        elif d["trend"] == "BEARISH":
            return f"🔴 NEECHE - {d['price']} se {d['sup']} tak"
        else:
            return f"🟡 SIDEWAYS - {d['sup']} aur {d['res']} ke beech"
    moves = {"M5": tf_move(m5), "M10": tf_move(m10), "M30": tf_move(m30)}
    trade_time = get_trade_time()
    return {"pair": pair_key.upper(), "signal": signal, "entry": entry, "tp": tp, "sl": sl, "reason": reason, "plan": plan, "buy_plan": buy_plan, "sell_plan": sell_plan, "moves": moves, "m5": m5, "m10": m10, "m30": m30, "exness": exness, "next": nxt, "conf": conf, "reasons": reasons, "q_action": q_action, "q_entry": q_entry, "q_sl": q_sl, "q_tp": q_tp, "q_tp2": q_tp2, "trade_time": trade_time}

def format_full(s):
    if not s:
        return "Price nahi mila, /test bhejo"
    m5 = s["m5"]
    m30 = s["m30"]
    if s["signal"] in ["BUY", "SELL"]:
        icon = "✅"
    else:
        icon = "⏳"
    msg = f"{icon} {s['pair']} - ICT + QUICK TRADE\n"
    if s["pair"] == "XAUUSD":
        msg += f"💰 EXNESS GOLD: {s['exness']} (Live)\n"
    msg += f"Price: {m5['price']} | Abhi: {datetime.now().strftime('%I:%M %p')}\n\n"
    msg += f"⏰ TRADE TIME: {s['trade_time']}\nPocket Option me isi time wali 5 Min Trade lagao\n\n"
    msg += f"⚡ QUICK TRADE - NEXT M5:\n{s['next']} | Confidence: {s['conf']}%\n"
    msg += f"Action: {s['q_action']}\n"
    msg += f"Entry: {s['q_entry']} | SL: {s['q_sl']} | TP1: {s['q_tp']} | TP2: {s['q_tp2']}\n"
    if s["conf"] >= 70:
        msg += "✅ Trade Lagao - Strong\n"
    elif s["conf"] >= 60:
        msg += "⚠️ Half Amount Lagao\n"
    else:
        msg += "🚫 Trade Mat Lagao - Wait karo\n"
    msg += f"Kyun: {', '.join(s['reasons'])}\n\n"
    msg += f"📍 SUPPORT: {m5['sup']} | RESISTANCE: {m5['res']}\n\n"
    msg += f"🧠 ICT:\nFVG: {m5['fvg']} | OB: {m5['ob']}\nBOS: {m5['bos']} | Fake: {m5['fake']}\nTrend M5: {m5['trend']} | M30: {m30['trend'] if m30 else '-'}\n\n"
    if m5["rsi"] < 30:
        rsi_txt = "Oversold - Upar ka ishara"
    elif m5["rsi"] > 70:
        rsi_txt = "Overbought - Neeche ka ishara"
    else:
        rsi_txt = "Neutral"
    msg += f"📊 RSI {m5['rsi']}: {rsi_txt} | EMA50: {m5['ema50']}\n\n"
    msg += f"📈 MOVE:\nM5: {s['moves']['M5']}\nM10: {s['moves']['M10']}\nM30: {s['moves']['M30']}\n\n"
    msg += f"🎯 ICT PLAN:\n{s['plan']}\nENTRY: {s['entry']} | SL: {s['sl']} | TP: {s['tp']}\n\n"
    msg += f"🟢 BUY KAB:\n{s['buy_plan']}\n\n"
    msg += f"🔴 SELL KAB:\n{s['sell_plan']}\n\n"
    msg += f"Reason: {s['reason']}"
    return msg

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Bot ON Romi - Quick Trade!\n\n/signal XAUUSD - Gold Quick Trade\n/signal EURUSD - Forex\n/all - Sary Pairs Next M5 UP/DOWN + SL/TP + Time\n/quick - Sirf Best Quick Trades\n/test - Server Test")

async def test_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Test kar raha hun...")
    tests = [
        ("Binance Vision Gold", "https://data-api.binance.vision/api/v3/ticker/price?symbol=PAXGUSDT"),
        ("OKX Gold", "https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT-SWAP"),
        ("GoldPrice", "https://data-asg.goldprice.org/dbXRates/USD"),
        ("Yahoo Gold", "https://query2.finance.yahoo.com/v8/finance/chart/GC=F?interval=5m&range=1d"),
    ]
    msg = "🔍 TEST:\n\n"
    for name, url in tests:
        d, err = get_json_debug(url)
        if d:
            msg += f"✅ {name}: CHAL RAHA HAI\n"
        else:
            msg += f"❌ {name}: BLOCK - {err}\n"
    await update.message.reply_text(msg)

async def pairs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📋 PAIRS:\nForex: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCHF, USDCAD, NZDUSD, EURGBP, EURJPY, GBPJPY\nGold: XAUUSD\nCrypto: BTC, ETH, SOL\nStocks: AAPL, TSLA, AMZN, MSFT, NVDA, GOOGL, META")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.args:
        pair = context.args[0].upper()
    else:
        pair = "XAUUSD"
    await update.message.reply_text(f"⏳ {pair} ka Fresh Price le raha hun...")
    s = get_full_signal(pair)
    await update.message.reply_text(format_full(s))

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Sary Pairs Scan kar raha hun - Next M5 UP/DOWN + SL/TP + Time...")
    all_pairs = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "EURJPY", "GBPJPY", "BTC", "ETH", "SOL", "AAPL", "TSLA", "AMZN", "MSFT", "NVDA", "GOOGL", "META"]
    results = []
    for pair in all_pairs:
        try:
            s = get_full_signal(pair)
            if s:
                results.append(s)
        except:
            pass
    if not results:
        await update.message.reply_text("Price nahi mila, /test bhejo")
        return
    results.sort(key=lambda x: x["conf"], reverse=True)
    trade_time = get_trade_time()
    msg = f"🏆 ALL PAIRS - NEXT M5 QUICK TRADE\n⏰ TRADE TIME: {trade_time}\n\n"
    for s in results:
        if "UP" in s["next"]:
            emoji = "🟢 UP"
        else:
            emoji = "🔴 DOWN"
        if s["conf"] >= 70:
            tag = "🔥 STRONG"
        elif s["conf"] >= 60:
            tag = "⚠️ MEDIUM"
        else:
            tag = "🚫 WEAK"
        msg += f"{emoji} {s['pair']} - {s['q_action']} | {s['conf']}% {tag}\n"
        msg += f"   Entry: {s['q_entry']} | SL: {s['q_sl']} | TP: {s['q_tp']}\n"
        msg += f"   Sup: {s['m5']['sup']} | Res: {s['m5']['res']} | RSI: {s['m5']['rsi']}\n\n"
    best = results[0]
    msg += f"⭐ BEST QUICK TRADE: {best['pair']} - {best['q_action']} ({best['conf']}%)\n"
    msg += f"Time: {trade_time}\nEntry: {best['q_entry']} | SL: {best['q_sl']} | TP: {best['q_tp']}"
    await update.message.reply_text(msg)

async def quick_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Sirf Strong Quick Trades dhoond raha hun...")
    all_pairs = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "BTC", "ETH", "AAPL", "TSLA", "NVDA"]
    results = []
    for pair in all_pairs:
        try:
            s = get_full_signal(pair)
            if s and s["conf"] >= 70:
                results.append(s)
        except:
            pass
    trade_time = get_trade_time()
    if not results:
        await update.message.reply_text(f"⏳ Abhi koi Strong Quick Trade nahi\nTrade Time: {trade_time}\n5 min baad /quick bhejo")
        return
    msg = f"⚡ QUICK TRADES - STRONG ONLY\n⏰ TIME: {trade_time}\n\n"
    for s in results:
        msg += f"{s['q_action']} {s['pair']} - {s['conf']}%\nEntry: {s['q_entry']} | SL: {s['q_sl']} | TP: {s['q_tp']}\n\n"
    msg += "Pocket Option me 5 Min Expiry pe lagao"
    await update.message.reply_text(msg)

def main():
    try:
        print("TOKEN:", "YES" if TOKEN else "NO", flush=True)
        if not TOKEN:
            while True:
                time.sleep(10)
        app = Application.builder().token(TOKEN).build()
        app.add_handler(CommandHandler("start", start))
        app.add_handler(CommandHandler("signal", signal_cmd))
        app.add_handler(CommandHandler("all", all_cmd))
        app.add_handler(CommandHandler("quick", quick_cmd))
        app.add_handler(CommandHandler("pairs", pairs_cmd))
        app.add_handler(CommandHandler("test", test_cmd))
        print("Bot Started - Quick Trade", flush=True)
        # FIX 3: Purane Bot ko kick karega, Conflict khatam, 2 bar nahi chalega
        app.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES, close_loop=False)
    except Exception as e:
        print("CRASH:", flush=True)
        traceback.print_exc()
        while True:
            time.sleep(10)

if __name__ == "__main__":
    main()
