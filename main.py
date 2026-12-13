import os
import logging
import requests
import threading
import time
from datetime import datetime, timedelta, timezone
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")
PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)
@app.route('/')
def home():
    return "Bot Running - Duniya ke Sare Analysis"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

def get_candles(pair, limit=100):
    sym = pair.replace("_OTC", "")
    base = sym[:3]
    quote = sym[3:]
    try:
        yahoo_sym = f"{base}{quote}=X"
        if pair.startswith("BTC"):
            yahoo_sym = "BTC-USD"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_sym}?interval=1m&range=1d"
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        data = r.json()
        result = data["chart"]["result"][0]
        q = result["indicators"]["quote"][0]
        candles = []
        for i in range(len(q["close"])):
            if q["close"][i] is None:
                continue
            candles.append({"open": q["open"][i], "high": q["high"][i], "low": q["low"][i], "close": q["close"][i], "volume": q.get("volume", [0])[i] if q.get("volume") else 0})
        return candles[-limit:]
    except:
        return []

# --- Indicators ---
def ema(prices, period):
    if len(prices) < period:
        return None
    k = 2 / (period + 1)
    e = prices[0]
    for p in prices[1:]:
        e = p * k + e * (1 - k)
    return e

def sma(prices, period):
    if len(prices) < period:
        return None
    return sum(prices[-period:]) / period

def rsi(prices, period=14):
    if len(prices) < period + 1:
        return 50
    gains = []
    losses = []
    for i in range(1, len(prices)):
        d = prices[i] - prices[i-1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def macd(prices):
    e12 = ema(prices, 12)
    e26 = ema(prices, 26)
    if e12 is None or e26 is None:
        return 0
    return e12 - e26

def stochastic(candles, period=14):
    if len(candles) < period:
        return 50
    recent = candles[-period:]
    low = min(c["low"] for c in recent)
    high = max(c["high"] for c in recent)
    if high == low:
        return 50
    return (candles[-1]["close"] - low) / (high - low) * 100

def adx(candles, period=14):
    if len(candles) < period + 1:
        return 20
    # Simple ADX jaisa - Trend ki taqat
    ups = 0
    downs = 0
    for i in range(1, len(candles[-period:])):
        d = candles[-period:][i]["close"] - candles[-period:][i-1]["close"]
        if d > 0:
            ups += d
        else:
            downs += -d
    if ups + downs == 0:
        return 20
    return abs(ups - downs) / (ups + downs) * 100

def atr(candles, period=14):
    if len(candles) < period + 1:
        return 0
    trs = []
    for i in range(1, len(candles[-period:])):
        c = candles[-period:][i]
        p = candles[-period:][i-1]
        trs.append(max(c["high"] - c["low"], abs(c["high"] - p["close"]), abs(c["low"] - p["close"])))
    return sum(trs) / len(trs) if trs else 0

def bollinger(prices, period=20):
    if len(prices) < period:
        return None, None, None
    mid = sum(prices[-period:]) / period
    std = (sum((x - mid) ** 2 for x in prices[-period:]) / period) ** 0.5
    return mid + 2*std, mid, mid - 2*std

def ichimoku(candles):
    if len(candles) < 26:
        return "NONE"
    # Tenkan = 9 ka High+Low /2, Kijun = 26 ka
    high9 = max(c["high"] for c in candles[-9:])
    low9 = min(c["low"] for c in candles[-9:])
    tenkan = (high9 + low9) / 2
    high26 = max(c["high"] for c in candles[-26:])
    low26 = min(c["low"] for c in candles[-26:])
    kijun = (high26 + low26) / 2
    price = candles[-1]["close"]
    # Cloud ke upar to BUY, neeche to SELL
    if price > tenkan and price > kijun:
        return "BUY"
    elif price < tenkan and price < kijun:
        return "SELL"
    return "NONE"

def fibonacci_signal(candles):
    if len(candles) < 30:
        return "NONE", 0, 0
    recent = candles[-30:]
    high = max(c["high"] for c in recent)
    low = min(c["low"] for c in recent)
    price = candles[-1]["close"]
    diff = high - low
    fib_382 = high - diff * 0.382
    fib_50 = high - diff * 0.5
    fib_618 = high - diff * 0.618
    # Price Fib level ke kareeb hai to wahan se paltegi
    for lvl, name in [(fib_382, "38.2"), (fib_50, "50"), (fib_618, "61.8")]:
        if abs(price - lvl) / price < 0.0008:
            # Agar upar se aayi hai to neeche se paltegi - BUY, neeche se aayi to SELL
            if price > lvl:
                return "BUY", lvl, high
            else:
                return "SELL", lvl, low
    return "NONE", fib_50, high

# --- Duniya ke Sare Analysis ---
def get_all_analysis(candles):
    if len(candles) < 50:
        return None
    closes = [c["close"] for c in candles]
    last = candles[-1]
    price = last["close"]
    votes = []
    details = []

    # 1. Trend - EMA 9,21,50,200
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    e50 = ema(closes, 50)
    trend = "SIDEWAYS"
    trend_dir = "NONE"
    if e9 and e21 and e50 and e9 > e21 > e50 and price > e50:
        trend = "UPTREND - Upar ja raha hai"
        trend_dir = "BUY"
        votes.append("BUY")
        details.append("Trend EMA: BUY - Uptrend")
    elif e9 and e21 and e50 and e9 < e21 < e50 and price < e50:
        trend = "DOWNTREND - Neeche ja raha hai"
        trend_dir = "SELL"
        votes.append("SELL")
        details.append("Trend EMA: SELL - Downtrend")
    else:
        trend = "SIDEWAYS - Trend saaf nahi"
        trend_dir = "NONE"
        details.append("Trend: SIDEWAYS")

    # 2. ADX - Trend ki taqat
    adx_v = adx(candles)
    if adx_v > 25:
        details.append(f"ADX {adx_v:.0f} - Trend Mazboot hai")
        # Mazboot Trend me Trend ke saath hi jao
    else:
        details.append(f"ADX {adx_v:.0f} - Trend Kamzor hai")

    # 3. RSI
    r = rsi(closes)
    if r < 30:
        votes.append("BUY")
        details.append(f"RSI {r:.0f} - Oversold - Upar jayegi")
    elif r > 70:
        votes.append("SELL")
        details.append(f"RSI {r:.0f} - Overbought - Neeche jayegi")
    elif r < 45:
        votes.append("BUY")
        details.append(f"RSI {r:.0f} - Neeche se Upar")
    elif r > 55:
        votes.append("SELL")
        details.append(f"RSI {r:.0f} - Upar se Neeche")

    # 4. MACD
    m = macd(closes)
    if m > 0:
        votes.append("BUY")
        details.append("MACD: BUY - Upar")
    else:
        votes.append("SELL")
        details.append("MACD: SELL - Neeche")

    # 5. Stochastic
    stoch = stochastic(candles)
    if stoch < 20:
        votes.append("BUY")
        details.append(f"Stochastic {stoch:.0f} - Oversold - BUY")
    elif stoch > 80:
        votes.append("SELL")
        details.append(f"Stochastic {stoch:.0f} - Overbought - SELL")

    # 6. Bollinger
    upper, mid, lower = bollinger(closes)
    if upper and price <= lower:
        votes.append("BUY")
        details.append("Bollinger: BUY - Lower se bounce")
    elif upper and price >= upper:
        votes.append("SELL")
        details.append("Bollinger: SELL - Upper se gira")
    elif mid and price > mid:
        votes.append("BUY")
        details.append("Bollinger: BUY - Mid ke upar")
    elif mid and price < mid:
        votes.append("SELL")
        details.append("Bollinger: SELL - Mid ke neeche")

    # 7. Support Resistance
    recent = candles[-20:]
    resistance = max(c["high"] for c in recent)
    support = min(c["low"] for c in recent)
    if price <= support + (resistance - support) * 0.25:
        votes.append("BUY")
        details.append(f"Support {support:.5f} - BUY")
    elif price >= resistance - (resistance - support) * 0.25:
        votes.append("SELL")
        details.append(f"Resistance {resistance:.5f} - SELL")

    # 8. Fibonacci
    fib_sig, fib_lvl, _ = fibonacci_signal(candles)
    if fib_sig != "NONE":
        votes.append(fib_sig)
        details.append(f"Fibonacci {fib_lvl:.5f} - {fib_sig}")

    # 9. Ichimoku
    ichi = ichimoku(candles)
    if ichi != "NONE":
        votes.append(ichi)
        details.append(f"Ichimoku: {ichi}")

    # 10. BOS / CHOCH - Market Structure
    last_high = max(c["high"] for c in candles[-10:-1])
    last_low = min(c["low"] for c in candles[-10:-1])
    if price > last_high:
        votes.append("BUY")
        details.append("BOS: BUY - High toda")
    elif price < last_low:
        votes.append("SELL")
        details.append("BOS: SELL - Low toda")
    # CHOCH - Trend badla
    if len(candles) >= 20:
        prev_trend_up = candles[-20]["close"] < candles[-10]["close"]
        if prev_trend_up and price < candles[-5]["low"]:
            votes.append("SELL")
            details.append("CHOCH: SELL - Trend badla")
        elif not prev_trend_up and price > candles[-5]["high"]:
            votes.append("BUY")
            details.append("CHOCH: BUY - Trend badla")

    # 11. Order Block - Pichli bari Candle jahan se tez chali thi
    # Agar Price Order Block ke kareeb hai to wahan se paltegi
    # Simple - Pichli 10 me sab se bari Green/Red Candle ka Low/High
    ob_candle = max(candles[-15:], key=lambda x: abs(x["close"] - x["open"]))
    if ob_candle["close"] > ob_candle["open"] and abs(price - ob_candle["low"]) / price < 0.001:
        votes.append("BUY")
        details.append("Order Block: BUY - Order Block se Upar")
    elif ob_candle["close"] < ob_candle["open"] and abs(price - ob_candle["high"]) / price < 0.001:
        votes.append("SELL")
        details.append("Order Block: SELL - Order Block se Neeche")

    # 12. Fair Value Gap - Gap bharega ya wahan se paltega
    # Pichli 3 Candle me Gap hai?
    if len(candles) >= 3:
        c1 = candles[-3]
        c3 = candles[-1]
        if c1["high"] < c3["low"]:
            # Gap Upar - Gap bharne ke liye neeche aayegi ya upar jayegi?
            votes.append("BUY")
            details.append("FVG: BUY - Gap Upar")
        elif c1["low"] > c3["high"]:
            votes.append("SELL")
            details.append("FVG: SELL - Gap Neeche")

    # 13. Liquidity - High/Low ke upar neeche Liquidity hai - Wahan se paltegi
    # Agar Price High ke bilkul kareeb hai to Liquidity le kar neeche aayegi
    if abs(price - resistance) / price < 0.0005:
        votes.append("SELL")
        details.append("Liquidity: SELL - High ki Liquidity li")
    elif abs(price - support) / price < 0.0005:
        votes.append("BUY")
        details.append("Liquidity: BUY - Low ki Liquidity li")

    # 14. Candle Pattern + Fake Breakout
    prev = candles[-2]
    if prev["high"] > last_high and last["close"] < last_high:
        votes.append("SELL")
        details.append("Fake Breakout: SELL - Fake Upar")
    elif prev["low"] < last_low and last["close"] > last_low:
        votes.append("BUY")
        details.append("Fake Breakout: BUY - Fake Neeche")
    elif last["close"] > last["open"] and prev["close"] < prev["open"] and last["close"] > prev["open"]:
        votes.append("BUY")
        details.append("Candle: Bullish Engulfing - BUY")
    elif last["close"] < last["open"] and prev["close"] > prev["open"] and last["close"] < prev["open"]:
        votes.append("SELL")
        details.append("Candle: Bearish Engulfing - SELL")
    elif last["close"] > last["open"]:
        votes.append("BUY")
        details.append("Candle: Green - BUY")
    else:
        votes.append("SELL")
        details.append("Candle: Red - SELL")

    # 15. Volume / ATR - Tezi
    atr_v = atr(candles)
    if atr_v > 0:
        details.append(f"ATR: {atr_v:.5f} - Tezi")

    buy_v = votes.count("BUY")
    sell_v = votes.count("SELL")
    total = len(votes)
    # Accuracy - Kitne % Analysis ek taraf hain
    if buy_v > sell_v:
        final = "BUY"
        acc = int((buy_v / total) * 100)
        # Trend ke saath hai to +5
        if trend_dir == "BUY":
            acc += 5
        elif trend_dir == "SELL":
            acc -= 15  # Trend ke Against hai - Kam kar do
    elif sell_v > buy_v:
        final = "SELL"
        acc = int((sell_v / total) * 100)
        if trend_dir == "SELL":
            acc += 5
        elif trend_dir == "BUY":
            acc -= 15
    else:
        final = "WAIT"
        acc = 50

    if acc > 95:
        acc = 95
    if acc < 50:
        acc = 50

    return {"final": final, "acc": acc, "trend": trend, "trend_dir": trend_dir, "buy_v": buy_v, "sell_v": sell_v, "total": total, "details": details, "support": support, "resistance": resistance, "rsi": r}

def get_all_duniya_analysis():
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    next_min = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    entry_time = next_min.strftime("%I:%M:%S %p")
    wait_sec = int((next_min - now).total_seconds())
    expiry = (next_min + timedelta(minutes=3)).strftime("%I:%M:%S %p")

    all_pairs = []
    for pair in PAIRS:
        candles = get_candles(pair, 100)
        if len(candles) < 50:
            continue
        # M3 Candle
        m3 = []
        for i in range(0, len(candles)-2, 3):
            g = candles[i:i+3]
            m3.append({"open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"]})
        res = get_all_analysis(m3)
        if not res:
            continue
        # Trend ke Against na dey - Agar Trend BUY hai aur Signal SELL hai to mat do
        if res["trend_dir"] != "NONE" and res["final"] != res["trend_dir"]:
            print(f"Trend ke Against, nahi de raha: {pair} Trend {res['trend_dir']} Signal {res['final']}")
            continue
        # Sideways Trend me bhi mat do - Trend saaf nahi
        if res["trend_dir"] == "NONE":
            continue
        price = candles[-1]["close"]
        all_pairs.append({"pair": pair, "price": price, "sig": res["final"], "acc": res["acc"], "trend": res["trend"], "details": res["details"], "support": res["support"], "resistance": res["resistance"]})
        time.sleep(0.2)

    all_pairs = sorted(all_pairs, key=lambda x: x["acc"], reverse=True)
    # Sirf 80%+ ya Best - Khali mat bolo
    good_80 = [x for x in all_pairs if x["acc"] >= 80]
    if good_80:
        show = good_80
        note = "80%+ wale - Trend ke saath - Duniya ke Sare Analysis se:"
    else:
        show = all_pairs[:3]
        note = "80%+ wala nahi mila, isliye Sab se Acha wala - Trend ke saath:"

    msg = f"SIGNAL - Sab Pair - Duniya ke Sare Analysis\n\n"
    msg += f"Abhi Time: {now.strftime('%I:%M:%S %p')}\n"
    msg += f"Entry: {entry_time} - {wait_sec} Sec baad - New Minute Start\n"
    msg += f"Expiry: {expiry} - 3 Min baad\n"
    msg += f"{note}\n\n"
    msg += f"----------------\n\n"

    if not show:
        msg += "Abhi Trend ke saath koi Signal nahi\nTrend saaf nahi hai - Thora wait karo\n"
        return msg

    best = show[0]
    best_emoji = "🟢" if "BUY" in best["sig"] else "🔴"
    best_button = "GREEN - UPAR wala Button" if "BUY" in best["sig"] else "RED - NEECHE wala Button"
    msg += f"⭐ RECOMMEND - Sab se Acha Wala - Ye Lo:\n\n"
    msg += f"Pair: {best['pair']}\n"
    msg += f"{best_emoji} {best['sig']} - {best['acc']}% Accuracy\n"
    msg += f"Trend: {best['trend']}\n"
    msg += f"Support: {best['support']:.5f} | Resistance: {best['resistance']:.5f}\n\n"
    msg += f"STEP 1 - Kab Lo?\nEntry: {entry_time} - {wait_sec} Sec baad\n\n"
    msg += f"STEP 2 - Kya Dabao?\n{best_button} dabao\nPrice: {best['price']:.5f} par\n\n"
    msg += f"STEP 3 - Kab Khatam?\nExpiry: {expiry}\n\n"
    msg += f"Analysis:\n"
    for d in best["details"][:6]:
        msg += f"• {d}\n"
    msg += f"\n----------------\n\n"

    if len(show) > 1:
        msg += f"Baaki 80%+ wale:\n\n"
        for r in show[1:]:
            emoji = "🟢" if "BUY" in r["sig"] else "🔴"
            button = "GREEN - UPAR" if "BUY" in r["sig"] else "RED - NEECHE"
            msg += f"Pair: {r['pair']}\n{emoji} {r['sig']} - {r['acc']}% Accuracy\nTrend: {r['trend']}\nSTEP 1 - Entry: {entry_time}\nSTEP 2 - {button} - Price: {r['price']:.5f}\nSTEP 3 - Expiry: {expiry}\n\n----------------\n\n"
    msg += "Recommend wala sab se acha hai - Pehle wahi lo"
    return msg

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Duniya ke Sare Analysis\n\nTrend + EMA + RSI + MACD + Stochastic + Bollinger + Support + Fibonacci + Ichimoku + BOS/CHOCH + Order Block + FVG + Liquidity + Candle + Fake Breakout\n\nTrend ke Against nahi dega\nSirf 80%+ ya Best\n1 Recommend bhi karega\n\n/signal likho\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Duniya ke Sare Analysis kar raha hun - Trend + Sab kuch - Thora wait...")
    msg = get_all_duniya_analysis()
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        msg = get_all_duniya_analysis()
        await update.message.reply_text(msg)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Duniya ke Sare Analysis")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
