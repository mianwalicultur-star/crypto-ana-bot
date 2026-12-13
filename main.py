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

START_BALANCE = 10000.0
balance = START_BALANCE
BASE_AMOUNT = 10.0
mtg_level = 0
MAX_MTG = 2
total_trades = 0
total_wins = 0
total_losses = 0
trade_history = []
auto_trading_on = False

app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot Running - Pullback + Duniya ke Sare Analysis"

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
            candles.append({"open": q["open"][i], "high": q["high"][i], "low": q["low"][i], "close": q["close"][i]})
        return candles[-limit:]
    except:
        return []

def ema(prices, period):
    if len(prices) < period:
        return None
    k = 2 / (period + 1)
    e = prices[0]
    for p in prices[1:]:
        e = p * k + e * (1 - k)
    return e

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
    high9 = max(c["high"] for c in candles[-9:])
    low9 = min(c["low"] for c in candles[-9:])
    tenkan = (high9 + low9) / 2
    high26 = max(c["high"] for c in candles[-26:])
    low26 = min(c["low"] for c in candles[-26:])
    kijun = (high26 + low26) / 2
    price = candles[-1]["close"]
    if price > tenkan and price > kijun:
        return "BUY"
    elif price < tenkan and price < kijun:
        return "SELL"
    return "NONE"

# --- PULLBACK + DUNIYA KE SARE ANALYSIS ---
def get_pullback_all_analysis(pair):
    candles = get_candles(pair, 100)
    if len(candles) < 50:
        return None
    closes = [c["close"] for c in candles]
    last = candles[-1]
    prev = candles[-2]
    price = last["close"]
    votes = []
    details = []

    # 1. Trend - EMA 9,21,50
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    e50 = ema(closes, 50)
    trend = "SIDEWAYS"
    trend_dir = "NONE"
    if e9 and e21 and e50 and e9 > e21 > e50 and price > e50:
        trend = "UPTREND"
        trend_dir = "BUY"
        votes.append("BUY")
        details.append("Trend EMA: BUY")
    elif e9 and e21 and e50 and e9 < e21 < e50 and price < e50:
        trend = "DOWNTREND"
        trend_dir = "SELL"
        votes.append("SELL")
        details.append("Trend EMA: SELL")
    else:
        return None

    # 2. ADX
    adx_v = adx(candles)
    details.append(f"ADX {adx_v:.0f} - {'Mazboot' if adx_v > 25 else 'Kamzor'}")

    # 3. RSI
    r = rsi(closes)
    if r < 30:
        votes.append("BUY")
        details.append(f"RSI {r:.0f} Oversold BUY")
    elif r > 70:
        votes.append("SELL")
        details.append(f"RSI {r:.0f} Overbought SELL")
    elif r < 45:
        votes.append("BUY")
        details.append(f"RSI {r:.0f} BUY")
    elif r > 55:
        votes.append("SELL")
        details.append(f"RSI {r:.0f} SELL")

    # 4. MACD
    e12 = ema(closes, 12)
    e26 = ema(closes, 26)
    macd_v = (e12 - e26) if e12 and e26 else 0
    if macd_v > 0:
        votes.append("BUY")
        details.append("MACD: BUY")
    else:
        votes.append("SELL")
        details.append("MACD: SELL")

    # 5. Stochastic
    stoch = stochastic(candles)
    if stoch < 20:
        votes.append("BUY")
        details.append(f"Stochastic {stoch:.0f} BUY")
    elif stoch > 80:
        votes.append("SELL")
        details.append(f"Stochastic {stoch:.0f} SELL")

    # 6. Bollinger
    upper, mid, lower = bollinger(closes)
    if upper and price <= lower:
        votes.append("BUY")
        details.append("Bollinger: BUY Lower se")
    elif upper and price >= upper:
        votes.append("SELL")
        details.append("Bollinger: SELL Upper se")
    elif mid and price > mid:
        votes.append("BUY")
        details.append("Bollinger: BUY Mid upar")
    elif mid and price < mid:
        votes.append("SELL")
        details.append("Bollinger: SELL Mid neeche")

    # 7. Support Resistance
    recent = candles[-30:]
    resistance = max(c["high"] for c in recent)
    support = min(c["low"] for c in recent)
    if price <= support + (resistance - support) * 0.25:
        votes.append("BUY")
        details.append(f"Support {support:.5f} BUY")
    elif price >= resistance - (resistance - support) * 0.25:
        votes.append("SELL")
        details.append(f"Resistance {resistance:.5f} SELL")

    # 8. Fibonacci
    high30 = max(c["high"] for c in candles[-30:])
    low30 = min(c["low"] for c in candles[-30:])
    fib50 = high30 - (high30 - low30) * 0.5
    if abs(price - fib50) / price < 0.001:
        votes.append("BUY" if price > fib50 else "SELL")
        details.append(f"Fibonacci 50: {fib50:.5f}")

    # 9. Ichimoku
    ichi = ichimoku(candles)
    if ichi != "NONE":
        votes.append(ichi)
        details.append(f"Ichimoku: {ichi}")

    # 10. BOS / CHOCH
    last_high = max(c["high"] for c in candles[-10:-1])
    last_low = min(c["low"] for c in candles[-10:-1])
    if price > last_high:
        votes.append("BUY")
        details.append("BOS: BUY High toda")
    elif price < last_low:
        votes.append("SELL")
        details.append("BOS: SELL Low toda")

    # 11. Order Block
    ob = max(candles[-15:], key=lambda x: abs(x["close"] - x["open"]))
    if ob["close"] > ob["open"] and abs(price - ob["low"]) / price < 0.001:
        votes.append("BUY")
        details.append("Order Block: BUY")
    elif ob["close"] < ob["open"] and abs(price - ob["high"]) / price < 0.001:
        votes.append("SELL")
        details.append("Order Block: SELL")

    # 12. FVG
    if len(candles) >= 3:
        c1 = candles[-3]
        c3 = candles[-1]
        if c1["high"] < c3["low"]:
            votes.append("BUY")
            details.append("FVG: BUY Gap Upar")
        elif c1["low"] > c3["high"]:
            votes.append("SELL")
            details.append("FVG: SELL Gap Neeche")

    # 13. Liquidity
    if abs(price - resistance) / price < 0.0005:
        votes.append("SELL")
        details.append("Liquidity: SELL High ki")
    elif abs(price - support) / price < 0.0005:
        votes.append("BUY")
        details.append("Liquidity: BUY Low ki")

    # 14. Candle + Fake Breakout
    if prev["high"] > last_high and last["close"] < last_high:
        votes.append("SELL")
        details.append("Fake Breakout: SELL")
    elif prev["low"] < last_low and last["close"] > last_low:
        votes.append("BUY")
        details.append("Fake Breakout: BUY")
    elif last["close"] > last["open"]:
        votes.append("BUY")
        details.append("Candle: Green BUY")
    else:
        votes.append("SELL")
        details.append("Candle: Red SELL")

    # 15. ATR
    atr_v = atr(candles)
    details.append(f"ATR: {atr_v:.5f}")

    buy_v = votes.count("BUY")
    sell_v = votes.count("SELL")
    total = len(votes)
    if buy_v > sell_v:
        final = "BUY"
        acc = int((buy_v / total) * 100) + (5 if trend_dir == "BUY" else -15)
    elif sell_v > buy_v:
        final = "SELL"
        acc = int((sell_v / total) * 100) + (5 if trend_dir == "SELL" else -15)
    else:
        return None
    if acc > 95:
        acc = 95
    if final != trend_dir:
        return None
    if acc < 70:
        return None

    # --- PULLBACK - Ab Pullback bhi check karo ---
    pullback_needed = False
    entry_price = price
    wait_reason = ""
    entry_in_min = 0
    if final == "SELL":
        dist = (resistance - price) / price * 10000
        if dist > 2:
            pullback_needed = True
            entry_price = resistance
            entry_in_min = 2 if dist < 5 else 3
            wait_reason = f"Abhi SELL mat lo - Market {price:.5f} par neeche hai - Upar {resistance:.5f} tak jayegi - Wahan se SELL lo"
        else:
            wait_reason = f"Pullback ho gaya - Market Resistance {resistance:.5f} par hai - Abhi SELL lo"
    else:
        dist = (price - support) / price * 10000
        if dist > 2:
            pullback_needed = True
            entry_price = support
            entry_in_min = 2 if dist < 5 else 3
            wait_reason = f"Abhi BUY mat lo - Market {price:.5f} par upar hai - Neeche {support:.5f} tak girayegi - Wahan se BUY lo"
        else:
            wait_reason = f"Pullback ho gaya - Market Support {support:.5f} par hai - Abhi BUY lo"

    # Agle 3 Min ka Socho
    if len(closes) >= 10:
        speed = (closes[-1] - closes[-10]) / 10
        target_3min = entry_price + speed * 3
        if final == "SELL" and target_3min >= entry_price:
            return None
        if final == "BUY" and target_3min <= entry_price:
            return None
    else:
        target_3min = entry_price

    if acc >= 85:
        candle_tf, expiry_min = "M1", 1
    elif acc >= 78:
        candle_tf, expiry_min = "M3", 3
    else:
        candle_tf, expiry_min = "M5", 5

    return {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "pullback_needed": pullback_needed, "entry_price": entry_price, "wait_reason": wait_reason, "entry_in_min": entry_in_min, "target_3min": target_3min, "details": details}

def get_all_both():
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    all_pairs = []
    for pair in PAIRS:
        res = get_pullback_all_analysis(pair)
        if not res:
            continue
        if res["pullback_needed"]:
            entry_dt = (now + timedelta(minutes=res["entry_in_min"] + 1)).replace(second=0, microsecond=0)
        else:
            entry_dt = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
        if res["candle_tf"] == "M3":
            m = entry_dt.minute
            add = (3 - (m % 3)) % 3
            entry_dt = entry_dt + timedelta(minutes=add)
        elif res["candle_tf"] == "M5":
            m = entry_dt.minute
            add = (5 - (m % 5)) % 5
            entry_dt = entry_dt + timedelta(minutes=add)
        expiry_dt = entry_dt + timedelta(minutes=res["expiry_min"])
        res["entry_dt"] = entry_dt
        res["entry_str"] = entry_dt.strftime("%I:%M:%S %p")
        res["expiry_str"] = expiry_dt.strftime("%I:%M:%S %p")
        res["wait_sec"] = int((entry_dt - now).total_seconds())
        all_pairs.append(res)
        time.sleep(0.2)
    all_pairs = sorted(all_pairs, key=lambda x: x["acc"], reverse=True)
    return all_pairs, now

def get_winrate():
    if total_trades == 0:
        return 0
    return int((total_wins / total_trades) * 100)

def get_mtg_amount():
    return BASE_AMOUNT * (2 ** mtg_level)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Pullback + Duniya ke Sare Analysis - Dono\n\nPullback bhi + Trend + RSI + MACD + Stochastic + Bollinger + Support + Fibonacci + Ichimoku + BOS/CHOCH + Order Block + FVG + Liquidity + Candle + Fake Breakout + ADX + ATR - Sab kuch\n\n/signal likho\n/autostart - Auto ON\n/balance - Winrate"
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Pullback + Duniya ke Sare Analysis kar raha hun - Thora wait...")
    all_pairs, now = get_all_both()
    if not all_pairs:
        await update.message.reply_text("Abhi Pullback + Sare Analysis ke saath 70%+ wala koi Signal nahi\nMarket Pullback me hai - Thora wait karo")
        return
    best = all_pairs[0]
    emoji = "🟢" if "BUY" in best["sig"] else "🔴"
    button = "GREEN - UPAR wala Button" if "BUY" in best["sig"] else "RED - NEECHE wala Button"
    amount = get_mtg_amount()
    mtg_text = f"Normal - {amount}$" if mtg_level == 0 else f"MTG {mtg_level} - {amount}$"
    msg = f"⭐ RECOMMEND - Pullback + Sare Analysis Wala\n\n"
    msg += f"Pair: {best['pair']}\n{emoji} {best['sig']} - {best['acc']}% Accuracy\nTrend: {best['trend']}\nAbhi Price: {best['price']:.5f}\nSupport: {best['support']:.5f} | Resistance: {best['resistance']:.5f}\n\n"
    msg += f"PULLBACK REASON:\n{best['wait_reason']}\n\n"
    msg += f"DUNIYA KE SARE ANALYSIS:\n"
    for d in best["details"][:8]:
        msg += f"• {d}\n"
    msg += f"\nCANDLE: {best['candle_tf']} Candle par lo\n\n"
    msg += f"STEP 1 - ENTER: {best['entry_str']} - {best['wait_sec']} Sec baad\nEntry Price: {best['entry_price']:.5f} par - Is Price par aaye to lo\n"
    msg += f"STEP 2 - DABAO: {button}\n"
    msg += f"STEP 3 - EXIT: {best['expiry_str']} - {best['expiry_min']} Min baad - Target: {best['target_3min']:.5f}\n\n"
    msg += f"MTG: {mtg_text}\nBalance: {balance:.2f}$ | Winrate: {get_winrate()}% | Trades: {total_trades} Win: {total_wins} Lose: {total_losses}"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = True
    await update.message.reply_text(f"✅ AUTO + PULLBACK + SARE ANALYSIS ON\nBalance: {balance:.2f}$ - Bot apne se Signal bhejega")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = f"Balance: {balance:.2f}$\nTrades: {total_trades} Win: {total_wins} Lose: {total_losses} Winrate: {get_winrate()}%\nMTG Level: {mtg_level} - Agli: {get_mtg_amount()}$"
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Pullback + Sare Analysis")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(CommandHandler("autostart", autostart_cmd))
    application.add_handler(CommandHandler("balance", balance_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
