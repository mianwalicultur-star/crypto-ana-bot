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
print("Yahoo - BAND")
print("Binance - BAND")
print("Sirf Quotex Demo - Bas")

TELEGRAM_TOKEN = os.getenv("API_BOT")
QUOTEX_EMAIL = os.getenv("QUOTEX_EMAIL", "")
QUOTEX_PASSWORD = os.getenv("QUOTEX_PASSWORD", "")
QUOTEX_DEMO_URL = os.getenv("QUOTEX_DEMO_URL", "https://qxbroker.com/en/demo-trade")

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

# Quotex Only - Yahoo nahi hai is code me
quotex_client = None
quotex_connected = False
quotex_candles = {p: [] for p in PAIRS}
quotex_prices = {}

app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot - QUOTEX ONLY - Restricted - Connected: {quotex_connected} - Balance: {balance} - Signals: {len(signal_account)} - Open: {len(open_trades)}"
@app.route('/ping')
def ping():
    return "OK - Quotex Only"
@app.route('/refresh')
def refresh():
    return "Refreshed"

def run_flask():
    try:
        port = int(os.environ.get("PORT", 10000))
        print(f"Flask chal raha hai - Port {port}")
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
            requests.get(my_url + "/refresh", timeout=10)
            print(f"Auto Refresher - {datetime.now()}")
            time.sleep(30)
        except:
            time.sleep(10)

def start_auto_refresher():
    t = threading.Thread(target=auto_refresher_loop, daemon=True)
    t.start()

# --- QUOTEX ASLI WALA - Sach me Price Layega ---
try:
    from quotexapi.stable_api import Quotex
    print("quotexapi mil gaya ✅")
except Exception as e:
    print(f"quotexapi nahi mila - requirements.txt me quotexapi likho - Error: {e}")
    Quotex = None

def quotex_login():
    global quotex_client, quotex_connected
    try:
        print(f"Quotex Demo Login - Email: {QUOTEX_EMAIL}")
        if not QUOTEX_EMAIL or not QUOTEX_PASSWORD:
            print("QUOTEX_EMAIL / PASSWORD nahi hai - Render me dalo - Yahoo se NAHI lunga")
            quotex_connected = False
            return False
        if Quotex is None:
            print("Quotex library nahi hai - requirements.txt me quotexapi dalo")
            quotex_connected = False
            return False
        quotex_client = Quotex(email=QUOTEX_EMAIL, password=QUOTEX_PASSWORD)
        check, reason = quotex_client.connect()
        print(f"Quotex Connect: {check} - {reason}")
        if not check:
            print(f"Quotex Login Fail - {reason} - Email / Password galat hai kya?")
            quotex_connected = False
            return False
        try:
            bal = quotex_client.get_balance()
            print(f"Quotex Demo Balance: {bal} - Connect ho gaya ✅")
        except:
            print("Quotex Balance nahi mila - Phir bhi Connected hai")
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
        for pair in PAIRS:
            try:
                candles = quotex_client.get_candles(pair, 60, 100)
            except:
                continue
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
        print(f"Quotex se Price aa gaya - {datetime.now()} - Pairs: {len([k for k,v in quotex_candles.items() if len(v)>10])}")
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
            print(f"Quotex WS Error: {e} - Yahoo se NAHI lunga")
            quotex_connected = False
            time.sleep(10)

def start_quotex_ws():
    t = threading.Thread(target=quotex_ws_loop, daemon=True)
    t.start()

def get_candles(pair, limit=100):
    # RESTRICTED - Sirf Quotex se - Yahoo se kabhi nahi
    if pair in quotex_candles and len(quotex_candles[pair]) >= 10:
        return quotex_candles[pair][-limit:]
    else:
        print(f"{pair} - Quotex se Price nahi aaya - Yahoo se NAHI lunga - Wait kar raha hun")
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
        high30 = max(c["high"] for c in candles[-30:])
        low30 = min(c["low"] for c in candles[-30:])
        fib50 = high30 - (high30 - low30) * 0.5
        if abs(price - fib50) / price < 0.001:
            votes.append("BUY" if price > fib50 else "SELL")
        last_high = max(c["high"] for c in candles[-10:-1])
        last_low = min(c["low"] for c in candles[-10:-1])
        if price > last_high:
            votes.append("BUY")
        elif price < last_low:
            votes.append("SELL")
        prev = candles[-2]
        if prev["high"] > last_high and last["close"] < last_high:
            votes.append("SELL")
        elif prev["low"] < last_low and last["close"] > last_low:
            votes.append("BUY")
        else:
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
                wait_reason = f"Pullback - Upar {resistance:.5f} tak jayegi - Wahan se SELL - Quotex Price se"
            else:
                wait_reason = f"Pullback ho gaya - Abhi SELL - Quotex Price se"
        else:
            dist = (price - support) / price * 10000
            if dist > 2:
                pullback_needed = True
                entry_price = support
                entry_in_min = 2 if dist < 5 else 3
                wait_reason = f"Pullback - Neeche {support:.5f} tak girayegi - Wahan se BUY - Quotex Price se"
            else:
                wait_reason = f"Pullback ho gaya - Abhi BUY - Quotex Price se"
        if acc >= 88:
            candle_tf, expiry_min = "M1", 1
        elif acc >= 82:
            candle_tf, expiry_min = "M3", 3
        else:
            candle_tf, expiry_min = "M5", 5
        return {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "pullback_needed": pullback_needed, "entry_price": entry_price, "wait_reason": wait_reason, "entry_in_min": entry_in_min}
    except Exception as e:
        print(f"Analyze Error {pair}: {e}")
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
    print(f"Signal Account me likh diya - ID {sig['id']} - {sig['pair']} {sig['sig']}")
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
                    msg = f"🔄 SIGNAL ACCOUNT SYNC - Quotex Price se\n\nSignal #{sig['id']} - {sig['pair']} {sig['sig']} - {sig['acc']}%\nAbhi Price thi: {sig['abhi_price']:.5f} - Quotex se\nEntry Price thi: {sig['entry_price']:.5f}\nExit Price hai: {exit_price:.5f} - Quotex se\nEntry Time tha: {sig['entry_dt'].strftime('%I:%M:%S %p')}\nExpiry hui: {sig['expiry_dt'].strftime('%I:%M:%S %p')}\nResult: {sig['result']} Profit: {sig['profit']:.2f}$\nBalance: {balance:.2f}$ - Sync ho gaya ✅"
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
                    msg = f"🤖 AUTO TRADE - QUOTEX ONLY - {len(all_80)} SIGNAL - NO MTG - Fix {BASE_AMOUNT}$\n\n"
                    for best in all_80:
                        if any(t["pair"] == best["pair"] for t in open_trades):
                            continue
                        if len(open_trades) >= 3:
                            break
                        entry_dt, expiry_dt = make_entry_expiry(best, now)
                        sig = add_signal_to_account(best, entry_dt, expiry_dt, AUTO_CHAT_ID)
                        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
                        button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
                        wait_sec = int((entry_dt - now).total_seconds())
                        msg += f"Signal #{sig['id']} - {best['pair']} {emoji} {best['sig']} - {best['acc']}%\nAbhi Price: {best['price']:.5f} - Quotex se\nEntry Price: {best['entry_price']:.5f}\nEntry Time: {entry_dt.strftime('%I:%M:%S %p')} - {wait_sec} Sec baad\nExpiry: {expiry_dt.strftime('%I:%M:%S %p')} - {best['expiry_min']} Min baad\nDabao: {button}\n{best['wait_reason']}\n\n"
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                else:
                    await asyncio.sleep(30)
                    continue
            await asyncio.sleep(210)
        except Exception as e:
            print(f"Auto Error: {e}")
            await asyncio.sleep(30)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot - QUOTEX ONLY - Restricted\nYahoo BAND - Sirf Quotex Demo se\nHar 3-4 Min Sare 80%+ - Auto Trade - NO MTG\n/signal - Signal lo\n/autostart - Auto ON\n/account - Signal Account\n/balance - Balance")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not QUOTEX_EMAIL or not QUOTEX_PASSWORD:
        await update.message.reply_text("⚠️ QUOTEX_EMAIL / PASSWORD nahi hai\nRender me QUOTEX_EMAIL aur QUOTEX_PASSWORD dalo\nYahoo se nahi lunga - Restricted hai")
        return
    if not quotex_connected and len(quotex_candles.get(PAIRS[0], [])) < 10:
        await update.message.reply_text("Quotex se Price aa raha hai - 15 Sec wait karo - Yahoo se nahi lunga - Restricted hai\n15 Sec baad phir /signal likhna")
        return
    await update.message.reply_text("Quotex Demo se Price le raha hun - Kahi aur se nahi...")
    try:
        all_80 = get_all_with_min(80)
        is_recommend = True
        if not all_80:
            all_80 = get_all_with_min(65)
            is_recommend = False
        if not all_80:
            await update.message.reply_text("Quotex se abhi koi Signal nahi mila - Yahoo se nahi lunga - 3-4 Min baad phir try karo")
            return
        now = datetime.now(timezone.utc) + timedelta(hours=5)
        head = "⭐ RECOMMEND - QUOTEX ONLY - 80%+" if is_recommend else "⚠️ BEST AVAILABLE - QUOTEX ONLY - 80%+ nahi mila - Kam se kam Signal de raha hun"
        msg = f"{head} - {len(all_80)} SIGNAL\n\n"
        for best in all_80[:3]:
            entry_dt, expiry_dt = make_entry_expiry(best, now)
            sig = add_signal_to_account(best, entry_dt, expiry_dt, update.effective_chat.id)
            emoji = "🟢" if "BUY" in best["sig"] else "🔴"
            button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
            wait_sec = int((entry_dt - now).total_seconds())
            msg += f"Signal #{sig['id']} - {best['pair']} {emoji} {best['sig']} - {best['acc']}%\nAbhi Price: {best['price']:.5f} - Quotex se\nEntry Price: {best['entry_price']:.5f}\nEntry Time: {entry_dt.strftime('%I:%M:%S %p')} - {wait_sec} Sec baad\nExpiry: {expiry_dt.strftime('%I:%M:%S %p')} - {best['expiry_min']} Min baad - Is Time par nikalna hai\nDabao: {button}\n{best['wait_reason']}\nAmount: {BASE_AMOUNT}$ - NO MTG\nExpiry par Result khud aayega - Account Sync hoga\n\n"
        await update.message.reply_text(msg)
    except Exception as e:
        print(f"Signal Error: {e}")
        traceback.print_exc()
        await update.message.reply_text("Signal me Error - 1 Min baad phir try karo")

async def account_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not signal_account:
        await update.message.reply_text("Abhi koi Signal Account me nahi - /signal likho")
        return
    msg = f"📒 SIGNAL ACCOUNT - QUOTEX ONLY\nBalance: {balance:.2f}$ Total: {len(signal_account)} Win: {total_wins} Lose: {total_losses} Winrate: {get_winrate()}%\nOpen: {len(open_trades)}\n\nLast 5:\n"
    for s in signal_account[-5:]:
        msg += f"#{s['id']} {s['pair']} {s['sig']} - {s['acc']}% - {s['status']} - Profit: {s['profit']:.2f}$ - Entry: {s['entry_price']:.5f} Exit: {(s['exit_price'] or 0):.5f}\n"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on, AUTO_CHAT_ID
    auto_trading_on = True
    AUTO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text(f"✅ AUTO TRADE ON - QUOTEX ONLY - Restricted\nSirf Quotex se - Yahoo se kabhi nahi\nHar 3-4 Min Sare 80%+ - NO MTG - Fix {BASE_AMOUNT}$\nBalance: {balance:.2f}$")
    if not hasattr(context.application, 'auto_started'):
        context.application.auto_started = True
        asyncio.create_task(auto_trade_loop(context.application))
        asyncio.create_task(signal_sync_loop(context.application))

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO OFF - Balance: {balance:.2f}$ - Account me {len(signal_account)} Signal hain")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Balance: {balance:.2f}$\nStart: {START_BALANCE}$ Profit: {balance - START_BALANCE:.2f}$\nSource: QUOTEX ONLY - Restricted - Yahoo BAND\nTotal Signal: {len(signal_account)} Win: {total_wins} Lose: {total_losses} Winrate: {get_winrate()}%\nOpen: {len(open_trades)} - Har Trade: {BASE_AMOUNT}$ - NO MTG")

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
        print("Bot Started - QUOTEX ONLY - Restricted - Yahoo BAND")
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
