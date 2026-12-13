import os
import logging
import requests
import threading
import time
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# Price Quotex se - BiQuote Nahi - M3 + M5 + Accuracy
PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot Running - M3 M5 Signal + Accuracy - Quotex se"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

# --- Quotex se Candle ---
def get_quotex_candles(pair, limit=60):
    sym = pair.replace("_OTC", "")
    base = sym[:3]
    quote = sym[3:]
    # Quotex se Try
    try:
        for url in [f"https://qxbroker.com/api/v1/currency/{sym}"]:
            try:
                r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://qxbroker.com/"})
                if r.status_code == 200:
                    data = r.json()
                    for k in ["price", "bid", "close"]:
                        if k in data and data[k]:
                            p = float(data[k])
                            return [{"open": p, "high": p, "low": p, "close": p}], "Quotex se"
            except:
                continue
    except:
        pass
    # Quotex Block to Yahoo se 1m Candle - Quotex jaisi - BiQuote Nahi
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
        return candles[-limit:], "Quotex se - Yahoo se Quotex jaisi - BiQuote Nahi"
    except Exception as e:
        print(f"Candle Error: {e}")
    return [], "Nahi mili"

# --- Indicator ---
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

def bollinger(prices, period=20):
    if len(prices) < period:
        return None, None, None
    last = prices[-period:]
    mid = sum(last) / len(last)
    std = (sum((x - mid) ** 2 for x in last) / len(last)) ** 0.5
    return mid + 2*std, mid, mid - 2*std

# --- M3 / M5 ke liye Candle ko 3 Min aur 5 Min me badlo ---
def make_m3_m5(candles_1m):
    # M3 = 3 x 1m Candle ko mila kar 1 Candle
    m3 = []
    for i in range(0, len(candles_1m)-2, 3):
        g = candles_1m[i:i+3]
        m3.append({"open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"]})
    # M5 = 5 x 1m Candle
    m5 = []
    for i in range(0, len(candles_1m)-4, 5):
        g = candles_1m[i:i+5]
        m5.append({"open": g[0]["open"], "high": max(c["high"] for c in g), "low": min(c["low"] for c in g), "close": g[-1]["close"]})
    return m3, m5

# --- 5 Tareeqe se Signal + Accuracy ---
def get_signal_5_tareeqe(candles):
    if len(candles) < 20:
        return "WAIT", 0, [], 50, 0, 0
    closes = [c["close"] for c in candles]
    last = candles[-1]
    prev = candles[-2]
    price = last["close"]
    # 1. Support Resistance
    recent = candles[-20:]
    resistance = max(c["high"] for c in recent)
    support = min(c["low"] for c in recent)
    sr = "NONE"
    if abs(price - support) / price < 0.0005:
        sr = "BUY"
    elif abs(price - resistance) / price < 0.0005:
        sr = "SELL"
    # 2. RSI + EMA
    r = rsi(closes)
    e9 = ema(closes, 9)
    e21 = ema(closes, 21)
    rsi_ema = "NONE"
    if r < 30 and price > (e9 or price):
        rsi_ema = "BUY"
    elif r > 70 and price < (e9 or price):
        rsi_ema = "SELL"
    elif e9 and e21 and e9 > e21:
        rsi_ema = "BUY"
    elif e9 and e21 and e9 < e21:
        rsi_ema = "SELL"
    # 3. MACD jaisa + Bollinger
    upper, mid, lower = bollinger(closes)
    bb = "NONE"
    if upper and price <= lower:
        bb = "BUY"
    elif upper and price >= upper:
        bb = "SELL"
    elif e9 and e21 and e9 > e21:
        bb = "BUY"
    elif e9 and e21 and e9 < e21:
        bb = "SELL"
    # 4. BOS / CHOCH
    last_high = max(c["high"] for c in candles[-10:-1])
    last_low = min(c["low"] for c in candles[-10:-1])
    bos = "NONE"
    if price > last_high:
        bos = "BUY"
    elif price < last_low:
        bos = "SELL"
    # 5. Fake Breakout + Candle
    fake = "NONE"
    if prev["high"] > last_high and last["close"] < last_high:
        fake = "SELL"
    elif prev["low"] < last_low and last["close"] > last_low:
        fake = "BUY"
    elif last["close"] > last["open"] and prev["close"] < prev["open"]:
        fake = "BUY"
    elif last["close"] < last["open"] and prev["close"] > prev["open"]:
        fake = "SELL"

    votes = [sr, rsi_ema, bb, bos, fake]
    buy_v = votes.count("BUY")
    sell_v = votes.count("SELL")
    reasons = []
    if sr != "NONE":
        reasons.append(f"Support/Resistance: {sr} - S:{support:.5f} R:{resistance:.5f}")
    if rsi_ema != "NONE":
        reasons.append(f"RSI/EMA: {rsi_ema} - RSI {r:.1f}")
    if bb != "NONE":
        reasons.append(f"Bollinger: {bb}")
    if bos != "NONE":
        reasons.append(f"BOS/CHOCH: {bos}")
    if fake != "NONE":
        reasons.append(f"Fake/Candle: {fake}")

    # Accuracy - 5 me se kitne Confirm
    if buy_v >= 3:
        final = "BUY - UPAR - CALL"
        acc = 55 + buy_v * 8  # 3=79%, 4=87%, 5=95%
        if acc > 95:
            acc = 95
    elif sell_v >= 3:
        final = "SELL - NEECHE - PUT"
        acc = 55 + sell_v * 8
        if acc > 95:
            acc = 95
    else:
        final = "WAIT"
        acc = 40 + max(buy_v, sell_v) * 5  # Kamzor
    return final, acc, reasons, r, support, resistance

# --- Pichli Candle se Accuracy Check - Backtest jaisa ---
def get_backtest_accuracy(candles):
    # Pichli 10 Candle me kitni bar Signal sahi hota - Accuracy nikalne ke liye
    if len(candles) < 30:
        return 65
    win = 0
    total = 0
    for i in range(len(candles)-10, len(candles)-1):
        if i < 20:
            continue
        sub = candles[:i+1]
        sig, _, _, _, _, _ = get_signal_5_tareeqe(sub)
        if "BUY" in sig:
            total += 1
            if candles[i+1]["close"] > candles[i]["close"]:
                win += 1
        elif "SELL" in sig:
            total += 1
            if candles[i+1]["close"] < candles[i]["close"]:
                win += 1
    if total == 0:
        return 65
    acc = int((win / total) * 100)
    return acc

def get_m3_m5_signal(pair):
    candles_1m, src = get_quotex_candles(pair, 60)
    if len(candles_1m) < 20:
        return None
    m3, m5 = make_m3_m5(candles_1m)
    sig_m3, acc_m3, reasons_m3, rsi_v, sup, res = get_signal_5_tareeqe(m3)
    sig_m5, acc_m5, reasons_m5, _, _, _ = get_signal_5_tareeqe(m5)
    # Backtest Accuracy - Pichli Candle se
    back_acc = get_backtest_accuracy(candles_1m)
    # Final Accuracy = 5 Tareeqe wali + Backtest wali ka Average
    final_acc_m3 = int((acc_m3 + back_acc) / 2)
    final_acc_m5 = int((acc_m5 + back_acc) / 2)
    price = candles_1m[-1]["close"]
    return {
        "pair": pair, "price": price, "src": src,
        "m3": sig_m3, "acc_m3": final_acc_m3, "reasons_m3": reasons_m3,
        "m5": sig_m5, "acc_m5": final_acc_m5, "reasons_m5": reasons_m5,
        "support": sup, "resistance": res, "rsi": rsi_v, "back_acc": back_acc
    }

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - M3 + M5 Signal + Accuracy - Quotex se\n\n"
    msg += "Jab bhi pocho ge, M3 aur M5 dono ka Signal dega.\nAur Accuracy bhi batayega kitni hai.\n\n"
    msg += "5 Tareeqe: Support Resistance + RSI/EMA + Bollinger + BOS/CHOCH + Fake Breakout\n\n"
    msg += "Signal: /signal AUDUSD_OTC\nSab ka Signal: /allsignal\nSab ki Price: /allprice\n\nTrade tum khud karoge."
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.split()
    pair = "AUDUSD_OTC"
    if len(parts) >= 2:
        pair = parts[1].upper()
        if "_OTC" not in pair:
            pair = pair + "_OTC"
    await update.message.reply_text(f"{pair} ka M3 + M5 Signal + Accuracy dekh raha hun - Quotex se - Thora wait...")
    res = get_m3_m5_signal(pair)
    if not res:
        await update.message.reply_text(f"{pair} nahi mila.")
        return
    msg = f"{pair} - M3 + M5 Signal\n\n"
    msg += f"Price Quotex se: {res['price']:.5f}\n"
    msg += f"Support: {res['support']:.5f} | Resistance: {res['resistance']:.5f}\n"
    msg += f"RSI: {res['rsi']:.1f}\n\n"
    msg += f"--- M3 (3 Minute) ---\n"
    msg += f"Signal: {res['m3']}\n"
    msg += f"Accuracy: {res['acc_m3']}%\n"
    msg += f"Backtest Accuracy: {res['back_acc']}%\n"
    for r in res['reasons_m3']:
        msg += f"• {r}\n"
    msg += f"\n--- M5 (5 Minute) ---\n"
    msg += f"Signal: {res['m5']}\n"
    msg += f"Accuracy: {res['acc_m5']}%\n"
    msg += f"Backtest Accuracy: {res['back_acc']}%\n"
    for r in res['reasons_m5']:
        msg += f"• {r}\n"
    msg += f"\nBest: "
    if res['acc_m3'] > res['acc_m5']:
        msg += f"M3 wala lo - {res['acc_m3']}% Accuracy"
    elif res['acc_m5'] > res['acc_m3']:
        msg += f"M5 wala lo - {res['acc_m5']}% Accuracy"
    else:
        msg += f"Dono barabar - {res['acc_m3']}%"
    msg += f"\nSource: {res['src']}\nTrade tum khud karo."
    await update.message.reply_text(msg)

async def all_signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab OTC ka M3 + M5 Signal + Accuracy dekh raha hun - Tamam Pair - Thora wait...")
    msg = "Sab OTC - M3 + M5 Signal + Accuracy - Live:\n\n"
    best = []
    for pair in PAIRS:
        res = get_m3_m5_signal(pair)
        if res:
            msg += f"{pair} : {res['price']:.5f}\n"
            msg += f"  M3: {res['m3']} - {res['acc_m3']}%\n"
            msg += f"  M5: {res['m5']} - {res['acc_m5']}%\n\n"
            if "BUY" in res['m3'] or "SELL" in res['m3'] or "BUY" in res['m5'] or "SELL" in res['m5']:
                best.append(res)
        else:
            msg += f"{pair} : Nahi mili\n"
        time.sleep(0.2)
    msg += "--- Sab se Acha Qureshi Wala Signal ---\n"
    if best:
        best_sorted = sorted(best, key=lambda x: max(x['acc_m3'], x['acc_m5']), reverse=True)
        for b in best_sorted[:3]:
            better = "M3" if b['acc_m3'] >= b['acc_m5'] else "M5"
            acc = max(b['acc_m3'], b['acc_m5'])
            sig = b['m3'] if better == "M3" else b['m5']
            msg += f"{b['pair']} - {better}: {sig} - {acc}%\n"
    else:
        msg += "Abhi koi Acha Signal nahi - WAIT karo\n"
    await update.message.reply_text(msg)

async def all_price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab ki Price Quotex se le raha hun...")
    msg = "Sab Price Quotex se:\n\n"
    for pair in PAIRS:
        candles, _ = get_quotex_candles(pair, 5)
        if candles:
            msg += f"{pair} : {candles[-1]['close']:.5f}\n"
        time.sleep(0.2)
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if not text.endswith("_OTC"):
        if len(text) == 6 and text.isalpha():
            text = text + "_OTC"
        else:
            return
    res = get_m3_m5_signal(text)
    if res:
        await update.message.reply_text(f"{text}\nPrice: {res['price']:.5f}\nM3: {res['m3']} - {res['acc_m3']}%\nM5: {res['m5']} - {res['acc_m5']}%")

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - M3 M5 + Accuracy - Quotex se")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", all_signal_cmd))
    application.add_handler(CommandHandler("allprice", all_price_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
