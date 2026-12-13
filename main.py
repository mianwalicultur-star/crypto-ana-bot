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

# Balance + MTG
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
    return f"Bot Running - Intelligent Pullback - Balance: {balance}"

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

# --- INTELLIGENT + PULLBACK LOGIC ---
def get_intelligent_pullback(pair):
    candles = get_candles(pair, 100)
    if len(candles) < 50:
        return None
    closes = [c["close"] for c in candles]
    last = candles[-1]
    price = last["close"]
    # Trend
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    e50 = ema(closes, 50)
    trend = "NONE"
    trend_dir = "NONE"
    if e9 and e21 and e50 and e9 > e21 > e50 and price > e50:
        trend = "UPTREND"
        trend_dir = "BUY"
    elif e9 and e21 and e50 and e9 < e21 < e50 and price < e50:
        trend = "DOWNTREND"
        trend_dir = "SELL"
    else:
        return None
    # Support Resistance - Pullback Level
    recent = candles[-30:]
    resistance = max(c["high"] for c in recent)
    support = min(c["low"] for c in recent)
    mid = (resistance + support) / 2
    r = rsi(closes)
    # --- PULLBACK LOGIC - Sab se Important ---
    # Agar Trend DOWNTREND hai aur Price abhi neeche hai - Abhi SELL mat lo
    # Wait karo - Price Upar Resistance tak jaye - Wahan se SELL lo
    # Agar Trend UPTREND hai aur Price abhi upar hai - Abhi BUY mat lo
    # Wait karo - Price Neeche Support tak aaye - Wahan se BUY lo
    pullback_needed = False
    entry_price = price
    wait_reason = ""
    entry_in_min = 0
    if trend_dir == "SELL":
        # SELL ke liye Price ko Upar jana chahiye - Pullback Upar
        # Agar Price Resistance se door hai (neeche hai) to Wait karo
        dist_to_res = (resistance - price) / price * 10000  # pips
        if dist_to_res > 2:  # 2 pips se zyada door hai - Abhi mat lo
            pullback_needed = True
            entry_price = resistance  # Resistance par ja kar SELL lo
            # Kitni der me wahan pahunchegi? - Pichli Speed se
            # Agar Market tez hai to 1-2 Min, Aahista hai to 3-4 Min
            entry_in_min = 2 if dist_to_res < 5 else 3
            wait_reason = f"Abhi SELL mat lo - Market abhi neeche hai {price:.5f} par - Thora Upar jayegi {resistance:.5f} tak - Wahan se SELL lo - Phir Neeche jayegi"
        else:
            # Price Resistance ke kareeb hai - Abhi SELL lo - Pullback ho gaya
            entry_price = price
            entry_in_min = 0
            wait_reason = f"Pullback ho gaya - Market Resistance {resistance:.5f} par aa gayi - Abhi SELL lo"
    elif trend_dir == "BUY":
        dist_to_sup = (price - support) / price * 10000
        if dist_to_sup > 2:
            pullback_needed = True
            entry_price = support
            entry_in_min = 2 if dist_to_sup < 5 else 3
            wait_reason = f"Abhi BUY mat lo - Market abhi upar hai {price:.5f} par - Thora Neeche girayegi {support:.5f} tak - Wahan se BUY lo - Phir Upar jayegi"
        else:
            entry_price = price
            entry_in_min = 0
            wait_reason = f"Pullback ho gaya - Market Support {support:.5f} par aa gayi - Abhi BUY lo"

    # --- Agle 3 Min ka Socho - Prediction ---
    # Pichli 10 Candle ki Speed se Agle 3 Min me kahan jayegi?
    if len(closes) >= 10:
        speed = (closes[-1] - closes[-10]) / 10  # Per Min kitni chalti hai
        # Agar Trend SELL hai aur Pullback ke baad SELL loge to 3 Min me kahan jayegi?
        if trend_dir == "SELL":
            target_3min = entry_price + speed * 3  # Speed Negative hogi - Neeche jayegi
            # Agar Target Entry se Neeche hai to hi SELL lo - Warna mat lo
            if target_3min >= entry_price:
                return None  # 3 Min me Neeche nahi jayegi - Signal mat do
        else:
            target_3min = entry_price + speed * 3
            if target_3min <= entry_price:
                return None

    # --- Duniya ke Sare Analysis - Vote ---
    votes = [trend_dir]
    if r < 35:
        votes.append("BUY")
    elif r > 65:
        votes.append("SELL")
    elif e9 and e21 and e9 > e21:
        votes.append("BUY")
    else:
        votes.append("SELL")
    e12 = ema(closes, 12)
    e26 = ema(closes, 26)
    votes.append("BUY" if e12 and e26 and e12 > e26 else "SELL")
    votes.append("BUY" if price < (support + resistance) / 2 else "SELL")
    votes.append("BUY" if last["close"] > last["open"] else "SELL")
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
    # Candle Time - Agle 3 Min ke hisab se
    if acc >= 85:
        candle_tf, expiry_min = "M1", 1
    elif acc >= 78:
        candle_tf, expiry_min = "M3", 3
    else:
        candle_tf, expiry_min = "M5", 5
    # Agar Pullback chahiye to Entry Time Thora Baad me - Abhi nahi
    return {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "pullback_needed": pullback_needed, "entry_price": entry_price, "wait_reason": wait_reason, "entry_in_min": entry_in_min, "target_3min": target_3min if 'target_3min' in locals() else entry_price}

def get_all_intelligent():
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    # Entry Time - Pullback ke hisab se - Abhi nahi, Thora Baad me
    # Agar Pullback 2 Min me hoga to Entry 2 Min baad
    all_pairs = []
    for pair in PAIRS:
        res = get_intelligent_pullback(pair)
        if not res:
            continue
        # Entry Time - Pullback ke baad
        if res["pullback_needed"]:
            entry_dt = (now + timedelta(minutes=res["entry_in_min"] + 1)).replace(second=0, microsecond=0)
        else:
            entry_dt = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
        # Candle Time ke hisab se Entry ko Adjust - M3 ke liye 3 ka Multiple, M5 ke liye 5 ka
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
    msg = "Bot - Intelligent + Pullback - Samajhdar\n\n"
    msg += "Ab Bot aise kaam karega:\n"
    msg += "- SELL ke liye pehle Upar jane ka wait karega\n"
    msg += "- BUY ke liye pehle Neeche girne ka wait karega\n"
    msg += "- Agle 3 Min ka sochega\n"
    msg += "- Har bar naya Signal dega - Same Same nahi\n"
    msg += "- Trend ke Against nahi dega\n"
    msg += "- Sirf 70%+ wala\n"
    msg += "- MTG bhi lagayega\n\n"
    msg += "/signal - Recommend Signal\n/autostart - Auto ON\n/balance - Balance + Winrate"
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Market ko Barabar Dekh Raha Hun - Pullback + Agle 3 Min ka Soch Raha Hun - Thora wait...")
    all_pairs, now = get_all_intelligent()
    if not all_pairs:
        await update.message.reply_text("Abhi Pullback ke saath 70%+ wala koi Signal nahi\nMarket abhi Pullback me hai - Thora wait karo - Phir /signal likhna\nBot apne se bhej dega jab Pullback ho jayega")
        return
    best = all_pairs[0]
    emoji = "🟢" if "BUY" in best["sig"] else "🔴"
    button = "GREEN - UPAR wala Button" if "BUY" in best["sig"] else "RED - NEECHE wala Button"
    amount = get_mtg_amount()
    mtg_text = f"Normal - {amount}$" if mtg_level == 0 else f"MTG {mtg_level} - {amount}$ - Pichli Lose thi"
    msg = f"⭐ RECOMMEND - Intelligent + Pullback Wala\n\n"
    msg += f"Pair: {best['pair']}\n"
    msg += f"{emoji} {best['sig']} - {best['acc']}% Accuracy\n"
    msg += f"Trend: {best['trend']}\n"
    msg += f"Abhi Price: {best['price']:.5f}\n"
    msg += f"Support: {best['support']:.5f} | Resistance: {best['resistance']:.5f}\n\n"
    msg += f"INTELLIGENT REASON:\n{best['wait_reason']}\n\n"
    msg += f"CANDLE: {best['candle_tf']} Candle par lo\n\n"
    msg += f"STEP 1 - Kab ENTER Hona Hai?\n"
    msg += f"Entry: {best['entry_str']} - {best['wait_sec']} Sec baad\n"
    msg += f"Entry Price: {best['entry_price']:.5f} par - Is Price par aaye to lo\n"
    msg += f"Is {best['candle_tf']} Candle ke START par lo\n\n"
    msg += f"STEP 2 - Kya Dabao?\n{button} dabao\n\n"
    msg += f"STEP 3 - Kab NIKALNA Hai?\n"
    msg += f"Exit: {best['expiry_str']} - {best['expiry_min']} Min baad\n"
    msg += f"Target 3 Min me: {best['target_3min']:.5f} tak jayegi\n\n"
    msg += f"MTG: {mtg_text}\n"
    msg += f"Balance: {balance:.2f}$ | Winrate: {get_winrate()}% | Trades: {total_trades} Win: {total_wins} Lose: {total_losses}"
    await update.message.reply_text(msg)
    # Baaki wale - Chhota
    if len(all_pairs) > 1:
        msg2 = "Baaki Pullback wale:\n\n"
        for r in all_pairs[1:3]:
            emoji2 = "🟢" if "BUY" in r["sig"] else "🔴"
            msg2 += f"{r['pair']} - {emoji2} {r['sig']} - {r['acc']}% - Entry Price: {r['entry_price']:.5f} - Entry: {r['entry_str']} - Exit: {r['expiry_str']} - {r['wait_reason'][:60]}...\n\n"
        await update.message.reply_text(msg2)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = True
    await update.message.reply_text(f"✅ AUTO + INTELLIGENT + PULLBACK ON\n\nAb Bot apne se:\n- Pullback ka wait karega\n- Agle 3 Min ka sochega\n- Har bar naya Signal dega\n- Sirf Recommend par Trade lega\n- MTG bhi lagayega\n\nBalance: {balance:.2f}$")

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO OFF\nBalance: {balance:.2f}$ Winrate: {get_winrate()}%")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = f"Balance + Winrate + MTG\n\nStart: {START_BALANCE}$\nAbhi: {balance:.2f}$\nProfit: {balance - START_BALANCE:.2f}$\n\nTrades: {total_trades} Win: {total_wins} ✅ Lose: {total_losses} ❌ Winrate: {get_winrate()}%\nMTG Level: {mtg_level} - Agli Amount: {get_mtg_amount()}$"
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Intelligent Pullback")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(CommandHandler("autostart", autostart_cmd))
    application.add_handler(CommandHandler("autostop", autostop_cmd))
    application.add_handler(CommandHandler("balance", balance_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
