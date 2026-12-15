import os
import logging
import requests
import threading
import time
import asyncio
import traceback
from datetime import datetime, timedelta, timezone
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
print("=== BOT START - DIRECT SIGNAL - OTCHARTS ONLY - KEY FIX ===")

TELEGRAM_TOKEN = os.getenv("API_BOT")
OTCHARTS_KEY = os.getenv("OTCHARTS_API_KEY", "")

PAIRS = ["EURUSD_OTC", "GBPUSD_OTC", "AUDUSD_OTC", "USDJPY_OTC", "EURJPY_OTC"]

START_BALANCE = 10000.0
balance = START_BALANCE
BASE_AMOUNT = 10.0
total_trades = 0
total_wins = 0
total_losses = 0
open_trades = []
signal_account = []
signal_id_counter = 0

quotex_candles = {p: [] for p in PAIRS}
quotex_prices = {}

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot - DIRECT SIGNAL - Balance: " + str(balance)

@app.route('/ping')
def ping():
    return "OK"

@app.route('/refresh')
def refresh():
    return "Refreshed"

def run_flask():
    try:
        port = int(os.environ.get("PORT", 10000))
        app.run(host="0.0.0.0", port=port)
    except Exception as e:
        print("Flask Error: " + str(e))

def keep_alive():
    t = threading.Thread(target=run_flask, daemon=True)
    t.start()

def auto_refresher_loop():
    my_url = os.getenv("RENDER_EXTERNAL_URL", "https://crypto-ana-bot-2python.onrender.com")
    while True:
        try:
            requests.get(my_url + "/ping", timeout=10)
            time.sleep(30)
        except:
            time.sleep(10)

def start_auto_refresher():
    t = threading.Thread(target=auto_refresher_loop, daemon=True)
    t.start()

# --- OTCHARTS ONLY - KEY FIX - DONO HEADER + DONO URL ---
def otcharts_fetch_all_candles():
    global quotex_candles, quotex_prices
    if not OTCHARTS_KEY:
        print("OTCHARTS_API_KEY nahi hai")
        return False
    print("Key mili hai, length: " + str(len(OTCHARTS_KEY)) + " - start: " + OTCHARTS_KEY[:10]))
    headers_list = [
        {"Authorization": "Bearer " + OTCHARTS_KEY},
        {"X-API-Key": OTCHARTS_KEY},
        {"Authorization": OTCHARTS_KEY}
    ]
    ok = False
    for pair in PAIRS:
        done = False
        for headers in headers_list:
            if done:
                break
            try:
                symbol = pair.lower()
                for base in ["https://otcharts.com", "https://api.otcharts.com"]:
                    url = base + "/v1/candles?venue=quotex&symbol=" + symbol + "&tf=60&limit=100"
                    r = requests.get(url, headers=headers, timeout=15)
                    print(pair + " Try " + base + " Status: " + str(r.status_code) + " Body: " + r.text[:200])
                    if r.status_code != 200:
                        continue
                    data = r.json()
                    candles = data.get("bars", data.get("candles", data.get("data", [])))
                    new_list = []
                    for c in candles:
                        try:
                            if isinstance(c, list):
                                new_list.append({"open": float(c[1]), "high": float(c[2]), "low": float(c[3]), "close": float(c[4])})
                            elif isinstance(c, dict):
                                o = c.get("open", c.get("o", 0))
                                h = c.get("high", c.get("h", 0))
                                l = c.get("low", c.get("l", 0))
                                cl = c.get("close", c.get("c", 0))
                                new_list.append({"open": float(o), "high": float(h), "low": float(l), "close": float(cl)})
                        except:
                            continue
                    if len(new_list) > 10:
                        quotex_candles[pair] = new_list
                        quotex_prices[pair] = new_list[-1]["close"]
                        ok = True
                        done = True
                        print(pair + " OK - " + str(len(new_list)) + " candles")
                        break
            except Exception as e:
                print(pair + " Error: " + str(e))
                continue
    return ok

def get_candles(pair, limit=100):
    if pair in quotex_candles and len(quotex_candles[pair]) >= 10:
        return quotex_candles[pair][-limit:]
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

def bollinger(prices, period=20):
    if len(prices) < period:
        return None, None, None
    mid = sum(prices[-period:]) / period
    std = (sum((x - mid) ** 2 for x in prices[-period:]) / period) ** 0.5
    return mid + 2*std, mid, mid - 2*std

def analyze_pair(pair, min_acc):
    try:
        candles = get_candles(pair, 100)
        if len(candles) < 30:
            return None
        closes = [c["close"] for c in candles]
        last = candles[-1]
        price = last["close"]
        votes = []
        e9 = ema(closes, 9)
        e21 = ema(closes, 21)
        e50 = ema(closes, 50)
        trend = "NONE"
        trend_dir = "NONE"
        if e9 and e21 and e50 and e9 > e21 > e50 and price > e50:
            trend = "UPTREND"
            trend_dir = "BUY"
            votes.append("BUY")
        elif e9 and e21 and e50 and e9 < e21 < e50 and price < e50:
            trend = "DOWNTREND"
            trend_dir = "SELL"
            votes.append("SELL")
        else:
            return None
        r = rsi(closes)
        if r < 30:
            votes.append("BUY")
        elif r > 70:
            votes.append("SELL")
        elif r < 45:
            votes.append("BUY")
        elif r > 55:
            votes.append("SELL")
        e12 = ema(closes, 12)
        e26 = ema(closes, 26)
        macd_v = (e12 - e26) if e12 and e26 else 0
        votes.append("BUY" if macd_v > 0 else "SELL")
        stoch = stochastic(candles)
        if stoch < 20:
            votes.append("BUY")
        elif stoch > 80:
            votes.append("SELL")
        upper, mid, lower = bollinger(closes)
        if upper and price <= lower:
            votes.append("BUY")
        elif upper and price >= upper:
            votes.append("SELL")
        elif mid and price > mid:
            votes.append("BUY")
        elif mid and price < mid:
            votes.append("SELL")
        recent = candles[-30:]
        resistance = max(c["high"] for c in recent)
        support = min(c["low"] for c in recent)
        if price <= support + (resistance - support) * 0.25:
            votes.append("BUY")
        elif price >= resistance - (resistance - support) * 0.25:
            votes.append("SELL")
        last_high = max(c["high"] for c in candles[-10:-1])
        last_low = min(c["low"] for c in candles[-10:-1])
        if price > last_high:
            votes.append("BUY")
        elif price < last_low:
            votes.append("SELL")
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
        if acc < min_acc:
            return None
        return {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend}
    except:
        return None

def get_all_with_min(min_acc):
    res = []
    for pair in PAIRS:
        r = analyze_pair(pair, min_acc)
        if r:
            res.append(r)
        time.sleep(0.2)
    res = sorted(res, key=lambda x: x["acc"], reverse=True)
    return res

def add_signal_to_account(best, chat_id):
    global signal_id_counter, total_trades
    signal_id_counter += 1
    total_trades += 1
    sig = {"id": signal_id_counter, "pair": best["pair"], "sig": best["sig"], "acc": best["acc"], "price": best["price"], "amount": BASE_AMOUNT, "status": "OPEN", "chat_id": chat_id}
    signal_account.append(sig)
    open_trades.append(sig)
    return sig

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = """Bot - DIRECT SIGNAL
/signal - Direct Signal lo
/account - Account
/balance - Balance"""
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not OTCHARTS_KEY:
        await update.message.reply_text("OTCHARTS_API_KEY nahi hai - Render me dalo")
        return
    ok = otcharts_fetch_all_candles()
    if not ok:
        await update.message.reply_text("Price nahi aaya - OTCharts Key check karo - Logs me Status dekho")
        return
    all_80 = get_all_with_min(80)
    if not all_80:
        all_80 = get_all_with_min(65)
    if not all_80:
        await update.message.reply_text("Abhi koi Signal nahi - dobara /signal likho")
        return
    msg = "SIGNAL - OTCHARTS se\n\n"
    for best in all_80[:3]:
        add_signal_to_account(best, update.effective_chat.id)
        emoji = "GREEN" if "BUY" in best["sig"] else "RED"
        button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
        msg += best["pair"] + " " + emoji + " " + best["sig"] + " - " + str(best["acc"]) + "%\n"
        msg += "Price: " + str(best["price"]) + "\n"
        msg += "Dabao: " + button + "\n\n"
    await update.message.reply_text(msg)

async def account_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not signal_account:
        await update.message.reply_text("Abhi koi Signal nahi - /signal likho")
        return
    msg = "SIGNAL ACCOUNT\nBalance: " + str(balance) + " Total: " + str(len(signal_account)) + " Win: " + str(total_wins) + " Lose: " + str(total_losses) + "\n\n"
    for s in signal_account[-5:]:
        msg += "#" + str(s["id"]) + " " + s["pair"] + " " + s["sig"] + " - " + str(s["acc"]) + "%\n"
    await update.message.reply_text(msg)

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Balance: " + str(balance) + "\nSource: OTCHARTS ONLY\nTotal: " + str(len(signal_account)) + " Win: " + str(total_wins) + " Lose: " + str(total_losses)
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    try:
        keep_alive()
        start_auto_refresher()
        print("Bot Started - DIRECT SIGNAL")
        if not TELEGRAM_TOKEN:
            print("API_BOT nahi hai")
            while True:
                time.sleep(60)
        application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("signal", signal_cmd))
        application.add_handler(CommandHandler("allsignal", signal_cmd))
        application.add_handler(CommandHandler("balance", balance_cmd))
        application.add_handler(CommandHandler("account", account_cmd))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
        application.run_polling(drop_pending_updates=True)
    except Exception as e:
        print("MAIN ERROR: " + str(e))
        traceback.print_exc()
        while True:
            time.sleep(60)
