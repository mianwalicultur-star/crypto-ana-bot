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
print("=== BOT START - QUOTEX ONLY - RESTRICTED ===")

TELEGRAM_TOKEN = os.getenv("API_BOT")
QUOTEX_EMAIL = os.getenv("QUOTEX_EMAIL", "")
QUOTEX_PASSWORD = os.getenv("QUOTEX_PASSWORD", "")

PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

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

quotex_client = None
quotex_connected = False
quotex_candles = {p: [] for p in PAIRS}
quotex_prices = {}

app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot - QUOTEX ONLY - Connected: {quotex_connected} - Balance: {balance}"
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
        print(f"Flask Error: {e}")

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

# --- QUOTEX ONLY - Direct - Bina quotexapi ke ---
try:
    import websocket
    print("websocket mil gaya ✅")
except:
    websocket = None
    print("websocket nahi mila")

def quotex_login():
    global quotex_client, quotex_connected
    try:
        print(f"Quotex Login - Email: {QUOTEX_EMAIL}")
        if not QUOTEX_EMAIL or not QUOTEX_PASSWORD:
            print("QUOTEX_EMAIL / PASSWORD nahi hai - Render me dalo")
            quotex_connected = False
            return False
        login_url = "https://auth.qxbroker.com/api/v1/login"
        payload = {"email": QUOTEX_EMAIL, "password": QUOTEX_PASSWORD}
        r = requests.post(login_url, json=payload, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        print(f"Quotex Login Status: {r.status_code}")
        if r.status_code != 200:
            print("Quotex Login Fail - Email / Password galat hai")
            quotex_connected = False
            return False
        data = r.json()
        token = data.get("token", data.get("data", {}).get("token", ""))
        if not token:
            print("Token nahi mila")
            quotex_connected = False
            return False
        print("Quotex Login ho gaya ✅ - Demo Only")
        quotex_client = {"token": token, "email": QUOTEX_EMAIL}
        quotex_connected = True
        return True
    except Exception as e:
        print(f"Quotex Login Error: {e}")
        traceback.print_exc()
        quotex_connected = False
        return False

def quotex_fetch_all_candles():
    global quotex_candles, quotex_prices
    if not quotex_connected or quotex_client is None:
        return
    try:
        token = quotex_client.get("token", "")
        headers = {"Authorization": f"Bearer {token}", "User-Agent": "Mozilla/5.0"}
        for pair in PAIRS:
            try:
                url = f"https://api.qxbroker.com/api/v1/candles?pair={pair}&timeframe=60&count=100"
                r = requests.get(url, headers=headers, timeout=10)
                if r.status_code != 200:
                    continue
                data = r.json()
                candles = data.get("candles", data.get("data", []))
                if candles and len(candles) > 10:
                    new_list = []
                    for c in candles:
                        o = c.get("open", c.get("o", 0))
                        h = c.get("high", c.get("h", 0))
                        l = c.get("low", c.get("l", 0))
                        cl = c.get("close", c.get("c", 0))
                        try:
                            new_list.append({"open": float(o), "high": float(h), "low": float(l), "close": float(cl)})
                        except:
                            continue
                    if len(new_list) > 10:
                        quotex_candles[pair] = new_list
                        quotex_prices[pair] = new_list[-1]["close"]
            except:
                continue
        print(f"Quotex se Price aa gaya - {datetime.now()}")
    except Exception as e:
        print(f"Quotex Fetch Error: {e}")

def quotex_ws_loop():
    global quotex_connected
    while True:
        try:
            if not quotex_connected:
                ok = quotex_login()
                if not ok:
                    print("Quotex Login nahi hua - 30 Sec baad phir try - Yahoo se NAHI lunga")
                    time.sleep(30)
                    continue
            quotex_fetch_all_candles()
            time.sleep(15)
        except Exception as e:
            print(f"Quotex WS Error: {e}")
            quotex_connected = False
            time.sleep(10)

def start_quotex_ws():
    t = threading.Thread(target=quotex_ws_loop, daemon=True)
    t.start()

def get_candles(pair, limit=100):
    if pair in quotex_candles and len(quotex_candles[pair]) >= 10:
        return quotex_candles[pair][-limit:]
    else:
        print(f"{pair} - Quotex se Price nahi aaya - Yahoo se NAHI lunga")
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
                wait_reason = f"Pullback - Upar {resistance:.5f} tak jayegi - Wahan se SELL - Quotex se"
            else:
                wait_reason = f"Pullback ho gaya - Abhi SELL - Quotex se"
        else:
            dist = (price - support) / price * 10000
            if dist > 2:
                pullback_needed = True
                entry_price = support
                entry_in_min = 2 if dist < 5 else 3
                wait_reason = f"Pullback - Neeche {support:.5f} tak girayegi - Wahan se BUY - Quotex se"
            else:
                wait_reason = f"Pullback ho gaya - Abhi BUY - Quotex se"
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

def get_winrate():
    if total_trades == 0:
        return 0
    return int((total_wins / total_trades) * 100)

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
                        sig["result"] = "WIN ✅"
                        sig["profit"] = payout
                    else:
                        total_losses += 1
                        balance -= sig["amount"]
                        sig["status"] = "LOSE"
                        sig["result"] = "LOSE ❌"
                        sig["profit"] = -sig["amount"]
                    sig["exit_price"] = exit_price
                    open_trades.remove(sig)
                    msg = f"🔄 SIGNAL SYNC - Quotex se\nSignal #{sig['id']} - {sig['pair']} {sig['sig']} - {sig['acc']}%\nAbhi Price: {sig['abhi_price']:.5f}\nEntry: {sig['entry_price']:.5f}\nExit: {exit_price:.5f}\nResult: {sig['result']} Profit: {sig['profit']:.2f}$\nBalance: {balance:.2f}$"
                    if sig["chat_id"]:
                        await app.bot.send_message(chat_id=sig["chat_id"], text=msg)
            await asyncio.sleep(10)
        except Exception as e:
            print(f"Sync Error: {e}")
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
                    msg = f"🤖 AUTO TRADE - QUOTEX ONLY - {len(all_80)} SIGNAL - NO MTG\n\n"
                    for best in all_80:
                        if any(t["pair"] == best["pair"] for t in open_trades):
                            continue
                        if len(open_trades) >= 3:
                            break
                        entry_dt, expiry_dt = make_entry_expiry(best, now)
                        sig = add_signal_to_account(best, entry_dt, expiry_dt, AUTO_CHAT_ID)
                        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
                        msg += f"Signal #{sig['id']} - {best['pair']} {emoji} {best['sig']} - {best['acc']}%\nAbhi Price: {best['price']:.5f}\nEntry Price: {best['entry_price']:.5f}\nEntry Time: {entry_dt.strftime('%I:%M:%S %p')}\nExpiry: {expiry_dt.strftime('%I:%M:%S %p')}\n{best['wait_reason']}\n\n"
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                else:
                    await asyncio.sleep(30)
                    continue
            await asyncio.sleep(210)
        except Exception as e:
            print(f"Auto Error: {e}")
            await asyncio.sleep(30)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot - QUOTEX ONLY\n/signal - Signal lo\n/autostart - Auto ON\n/account - Account\n/balance - Balance")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not QUOTEX_EMAIL or not QUOTEX_PASSWORD:
        await update.message.reply_text("⚠️ QUOTEX_EMAIL / PASSWORD nahi hai - Render me dalo - Yahoo se nahi lunga")
        return
    if not quotex_connected and len(quotex_candles.get(PAIRS[0], [])) < 10:
        await update.message.reply_text("Quotex se Price aa raha hai - 15 Sec wait karo - Yahoo se nahi lunga\n15 Sec baad phir /signal likhna")
        return
    await update.message.reply_text("Quotex Demo se Price le raha hun...")
    try:
        all_80 = get_all_with_min(80)
        is_recommend = True
        if not all_80:
            all_80 = get_all_with_min(65)
            is_recommend = False
        if not all_80:
            await update.message.reply_text("Quotex se abhi koi Signal nahi - Yahoo se nahi lunga - 3-4 Min baad phir try karo")
            return
        now = datetime.now(timezone.utc) + timedelta(hours=5)
        head = "⭐ RECOMMEND - QUOTEX ONLY - 80%+" if is_recommend else "⚠️ BEST AVAILABLE - QUOTEX ONLY"
        msg = f"{head} - {len(all_80)} SIGNAL\n\n"
        for best in all_80[:3]:
            entry_dt, expiry_dt = make_entry_expiry(best, now)
            sig = add_signal_to_account(best, entry_dt, expiry_dt, update.effective_chat.id)
            emoji = "🟢" if "BUY" in best["sig"] else "🔴"
            button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
            wait_sec = int((entry_dt - now).total_seconds())
            msg += f"Signal #{sig['id']} - {best['pair']} {emoji} {best['sig']} - {best['acc']}%\nAbhi Price: {best['price']:.5f} - Quotex se\nEntry Price: {best['entry_price']:.5f}\nEntry Time: {entry_dt.strftime('%I:%M:%S %p')} - {wait_sec} Sec baad\nExpiry: {expiry_dt.strftime('%I:%M:%S %p')} - {best['expiry_min']} Min baad\nDabao: {button}\n{best['wait_reason']}\n\n"
        await update.message.reply_text(msg)
    except Exception as e:
        print(f"Signal Error: {e}")
        await update.message.reply_text("Signal me Error - 1 Min baad phir try karo")

async def account_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not signal_account:
        await update.message.reply_text("Abhi koi Signal Account me nahi - /signal likho")
        return
    msg = f"📒 SIGNAL ACCOUNT - QUOTEX ONLY\nBalance: {balance:.2f}$ Total: {len(signal_account)} Win: {total_wins} Lose: {total_losses}\n\n"
    for s in signal_account[-5:]:
        msg += f"#{s['id']} {s['pair']} {s['sig']} - {s['acc']}% - {s['status']} - Profit: {s['profit']:.2f}$\n"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on, AUTO_CHAT_ID
    auto_trading_on = True
    AUTO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text(f"✅ AUTO ON - QUOTEX ONLY - NO MTG - Fix {BASE_AMOUNT}$\nBalance: {balance:.2f}$")
    if not hasattr(context.application, 'auto_started'):
        context.application.auto_started = True
        asyncio.create_task(auto_trade_loop(context.application))
        asyncio.create_task(signal_sync_loop(context.application))

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO OFF - Balance: {balance:.2f}$")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Balance: {balance:.2f}$\nSource: QUOTEX ONLY - Yahoo BAND\nTotal: {len(signal_account)} Win: {total_wins} Lose: {total_losses}\nHar Trade: {BASE_AMOUNT}$ - NO MTG")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    try:
        keep_alive()
        start_auto_refresher()
        start_quotex_ws()
        print("Bot Started - QUOTEX ONLY")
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
        print(f"MAIN ERROR: {e}")
        traceback.print_exc()
        while True:
            time.sleep(60)
