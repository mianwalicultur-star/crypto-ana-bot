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
print("=== BOT START - OTCHARTS FREE - NO QUOTEX LOGIN ===")

TELEGRAM_TOKEN = os.getenv("API_BOT")
OTCHARTS_KEY = os.getenv("OTCHARTS_API_KEY", "")

PAIRS = ["EURUSD_OTC", "GBPUSD_OTC", "AUDUSD_OTC", "USDJPY_OTC", "EURJPY_OTC"]

START_BALANCE = 10000.0
balance = START_BALANCE
BASE_AMOUNT = 10.0
total_trades = 0
total_wins = 0
total_losses = 0
auto_trading_on = False
AUTO_CHAT_ID = None
open_trades = []
signal_account = []
signal_id_counter = 0

quotex_connected = True
quotex_candles = {p: [] for p in PAIRS}
quotex_prices = {}

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot - OTCHARTS FREE - Balance: " + str(balance)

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

# --- OTCHARTS FREE ---
def otcharts_fetch_all_candles():
    global quotex_candles, quotex_prices
    if not OTCHARTS_KEY:
        print("OTCHARTS_API_KEY nahi hai - Render me dalo")
        return
    headers = {"Authorization": "Bearer " + OTCHARTS_KEY}
    for pair in PAIRS:
        try:
            symbol = pair.lower()
            url = "https://otcharts.com/v1/candles?venue=quotex&symbol=" + symbol + "&tf=60&limit=100"
            r = requests.get(url, headers=headers, timeout=15)
            if r.status_code != 200:
                print(pair + " Fail: " + str(r.status_code))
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
                print(pair + " OK - " + str(len(new_list)) + " candles")
        except Exception as e:
            print(pair + " Error: " + str(e))
            continue
    print("OTCharts se Price aa gaya - " + str(datetime.now()))

def otcharts_ws_loop():
    while True:
        try:
            otcharts_fetch_all_candles()
            time.sleep(60)
        except Exception as e:
            print("OTCharts Loop Error: " + str(e))
            time.sleep(30)

def start_otcharts_ws():
    t = threading.Thread(target=otcharts_ws_loop, daemon=True)
    t.start()

def get_candles(pair, limit=100):
    if pair in quotex_candles and len(quotex_candles[pair]) >= 10:
        return quotex_candles[pair][-limit:]
    else:
        print(pair + " - OTCharts se Price nahi aaya")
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
                wait_reason = "Pullback - Upar tak jayegi - Wahan se SELL - OTCharts se"
            else:
                wait_reason = "Pullback ho gaya - Abhi SELL - OTCharts se"
        else:
            dist = (price - support) / price * 10000
            if dist > 2:
                pullback_needed = True
                entry_price = support
                entry_in_min = 2 if dist < 5 else 3
                wait_reason = "Pullback - Neeche tak girayegi - Wahan se BUY - OTCharts se"
            else:
                wait_reason = "Pullback ho gaya - Abhi BUY - OTCharts se"
        if acc >= 88:
            candle_tf, expiry_min = "M1", 1
        elif acc >= 82:
            candle_tf, expiry_min = "M3", 3
        else:
            candle_tf, expiry_min = "M5", 5
        return {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "pullback_needed": pullback_needed, "entry_price": entry_price, "wait_reason": wait_reason, "entry_in_min": entry_in_min}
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

def add_signal_to_account(best, entry_dt, expiry_dt, chat_id):
    global signal_id_counter, total_trades
    signal_id_counter += 1
    total_trades += 1
    sig = {"id": signal_id_counter, "pair": best["pair"], "sig": best["sig"], "acc": best["acc"], "abhi_price": best["price"], "entry_price": best["entry_price"], "entry_dt": entry_dt, "expiry_dt": expiry_dt, "candle_tf": best["candle_tf"], "expiry_min": best["expiry_min"], "amount": BASE_AMOUNT, "status": "OPEN", "result": None, "exit_price": None, "profit": 0, "chat_id": chat_id}
    signal_account.append(sig)
    open_trades.append(sig)
    return sig

def make_entry_expiry(best, now):
    if best["pullback_needed"]:
        entry_dt = (now + timedelta(minutes=best["entry_in_min"] + 1)).replace(second=0, microsecond=0)
    else:
        entry_dt = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    if best["candle_tf"] == "M3":
        m = entry_dt.minute
        add = (3 - (m % 3)) % 3
        entry_dt = entry_dt + timedelta(minutes=add)
    elif best["candle_tf"] == "M5":
        m = entry_dt.minute
        add = (5 - (m % 5)) % 5
        entry_dt = entry_dt + timedelta(minutes=add)
    expiry_dt = entry_dt + timedelta(minutes=best["expiry_min"])
    return entry_dt, expiry_dt

async def signal_sync_loop(app):
    global balance, total_wins, total_losses
    while True:
        try:
            now = datetime.now(timezone.utc) + timedelta(hours=5)
            for sig in list(open_trades):
                if now >= sig["expiry_dt"]:
                    candles = get_candles(sig["pair"], 5)
                    exit_price = candles[-1]["close"] if candles else sig["entry_price"]
                    win = (sig["sig"] == "BUY" and exit_price > sig["entry_price"]) or (sig["sig"] == "SELL" and exit_price < sig["entry_price"])
                    payout = sig["amount"] * 0.85
                    if win:
                        total_wins += 1
                        balance += payout
                        sig["status"] = "WIN"
                        sig["result"] = "WIN"
                        sig["profit"] = payout
                    else:
                        total_losses += 1
                        balance -= sig["amount"]
                        sig["status"] = "LOSE"
                        sig["result"] = "LOSE"
                        sig["profit"] = -sig["amount"]
                    sig["exit_price"] = exit_price
                    open_trades.remove(sig)
                    msg = """SIGNAL SYNC - OTCharts se
Signal #""" + str(sig["id"]) + " - " + sig["pair"] + " " + sig["sig"] + " - " + str(sig["acc"]) + """%
Entry: """ + str(sig["entry_price"]) + """
Exit: """ + str(exit_price) + """
Result: """ + sig["result"] + " Profit: " + str(sig["profit"]) + """
Balance: """ + str(balance)
                    if sig["chat_id"]:
                        await app.bot.send_message(chat_id=sig["chat_id"], text=msg)
            await asyncio.sleep(10)
        except Exception as e:
            print("Sync Error: " + str(e))
            await asyncio.sleep(10)

async def auto_trade_loop(app):
    while True:
        try:
            if auto_trading_on and AUTO_CHAT_ID is not None:
                now = datetime.now(timezone.utc) + timedelta(hours=5)
                if len(open_trades) >= 3:
                    await asyncio.sleep(30)
                    continue
                all_80 = get_all_with_min(80)
                if all_80:
                    msg = "AUTO TRADE - OTCHARTS FREE - " + str(len(all_80)) + " SIGNAL - NO MTG\n\n"
                    for best in all_80:
                        if any(t["pair"] == best["pair"] for t in open_trades):
                            continue
                        if len(open_trades) >= 3:
                            break
                        entry_dt, expiry_dt = make_entry_expiry(best, now)
                        sig = add_signal_to_account(best, entry_dt, expiry_dt, AUTO_CHAT_ID)
                        emoji = "GREEN" if "BUY" in best["sig"] else "RED"
                        msg += "Signal #" + str(sig["id"]) + " - " + best["pair"] + " " + emoji + " " + best["sig"] + " - " + str(best["acc"]) + "%\n"
                        msg += "Abhi Price: " + str(best["price"]) + "\n"
                        msg += "Entry Price: " + str(best["entry_price"]) + "\n"
                        msg += "Entry Time: " + entry_dt.strftime('%I:%M:%S %p') + "\n"
                        msg += "Expiry: " + expiry_dt.strftime('%I:%M:%S %p') + "\n"
                        msg += best["wait_reason"] + "\n\n"
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                else:
                    await asyncio.sleep(30)
                    continue
            await asyncio.sleep(210)
        except Exception as e:
            print("Auto Error: " + str(e))
            await asyncio.sleep(30)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = """Bot - OTCHARTS FREE - NO QUOTEX LOGIN
/signal - Signal lo
/autostart - Auto ON
/account - Account
/balance - Balance"""
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not OTCHARTS_KEY:
        await update.message.reply_text("OTCHARTS_API_KEY nahi hai - Render me dalo - otcharts.com se free key lo")
        return
    if len(quotex_candles.get(PAIRS[0], [])) < 10:
        await update.message.reply_text("OTCharts se Price aa raha hai - 60 Sec wait karo - 60 Sec baad phir /signal likhna")
        return
    await update.message.reply_text("OTCharts Free se Price le raha hun...")
    try:
        all_80 = get_all_with_min(80)
        is_recommend = True
        if not all_80:
            all_80 = get_all_with_min(65)
            is_recommend = False
        if not all_80:
            await update.message.reply_text("OTCharts se abhi koi Signal nahi - 3-4 Min baad phir try karo")
            return
        now = datetime.now(timezone.utc) + timedelta(hours=5)
        head = "RECOMMEND - OTCHARTS FREE - 80%+" if is_recommend else "BEST AVAILABLE - OTCHARTS FREE"
        msg = head + " - " + str(len(all_80)) + " SIGNAL\n\n"
        for best in all_80[:3]:
            entry_dt, expiry_dt = make_entry_expiry(best, now)
            sig = add_signal_to_account(best, entry_dt, expiry_dt, update.effective_chat.id)
            emoji = "GREEN" if "BUY" in best["sig"] else "RED"
            button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
            wait_sec = int((entry_dt - now).total_seconds())
            msg += "Signal #" + str(sig["id"]) + " - " + best["pair"] + " " + emoji + " " + best["sig"] + " - " + str(best["acc"]) + "%\n"
            msg += "Abhi Price: " + str(best["price"]) + " - OTCharts se\n"
            msg += "Entry Price: " + str(best["entry_price"]) + "\n"
            msg += "Entry Time: " + entry_dt.strftime('%I:%M:%S %p') + " - " + str(wait_sec) + " Sec baad\n"
            msg += "Expiry: " + expiry_dt.strftime('%I:%M:%S %p') + " - " + str(best["expiry_min"]) + " Min baad\n"
            msg += "Dabao: " + button + "\n"
            msg += best["wait_reason"] + "\n\n"
        await update.message.reply_text(msg)
    except Exception as e:
        print("Signal Error: " + str(e))
        await update.message.reply_text("Signal me Error - 1 Min baad phir try karo")

async def account_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not signal_account:
        await update.message.reply_text("Abhi koi Signal Account me nahi - /signal likho")
        return
    msg = "SIGNAL ACCOUNT - OTCHARTS FREE\nBalance: " + str(balance) + " Total: " + str(len(signal_account)) + " Win: " + str(total_wins) + " Lose: " + str(total_losses) + "\n\n"
    for s in signal_account[-5:]:
        msg += "#" + str(s["id"]) + " " + s["pair"] + " " + s["sig"] + " - " + str(s["acc"]) + "% - " + s["status"] + " - Profit: " + str(s["profit"]) + "\n"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on, AUTO_CHAT_ID
    auto_trading_on = True
    AUTO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text("AUTO ON - OTCHARTS FREE - NO MTG - Fix " + str(BASE_AMOUNT) + "$ - Balance: " + str(balance))
    if not hasattr(context.application, 'auto_started'):
        context.application.auto_started = True
        asyncio.create_task(auto_trade_loop(context.application))
        asyncio.create_task(signal_sync_loop(context.application))

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text("AUTO OFF - Balance: " + str(balance))

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Balance: " + str(balance) + "\nSource: OTCHARTS FREE\nTotal: " + str(len(signal_account)) + " Win: " + str(total_wins) + " Lose: " + str(total_losses) + "\nHar Trade: " + str(BASE_AMOUNT) + "$ - NO MTG"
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
        start_otcharts_ws()
        print("Bot Started - OTCHARTS FREE")
        if not TELEGRAM_TOKEN:
            print("API_BOT nahi hai - Flask zinda rahega")
            while True:
                time.sleep(60)
        application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("signal", signal_cmd))
        application.add_handler(CommandHandler("allsignal", signal_cmd))
        application.add_handler(CommandHandler("autostart", autostart_cmd))
        application.add_handler(CommandHandler("autostop", autostop_cmd))
        application.add_handler(CommandHandler("balance", balance_cmd))
        application.add_handler(CommandHandler("account", account_cmd))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
        application.run_polling(drop_pending_updates=True)
    except Exception as e:
        print("MAIN ERROR: " + str(e))
        traceback.print_exc()
        while True:
            time.sleep(60)
