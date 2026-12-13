import os
import logging
import requests
import threading
import time
import asyncio
import traceback
import json
from datetime import datetime, timedelta, timezone
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
print("=== BOT START - QUOTEX ONLY - RESTRICTED ===")
print("Yahoo - BAND")
print("Binance - BAND")
print("TradingView - BAND")
print("Sirf Quotex Demo - Bas")

TELEGRAM_TOKEN = os.getenv("API_BOT")
# --- QUOTEX ONLY - RESTRICTED ---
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

# Quotex ka Live Price - Sirf yahan se aayega
quotex_prices = {}
quotex_candles = {p: [] for p in PAIRS}
quotex_connected = False

app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot - QUOTEX ONLY - Restricted - Connected: {quotex_connected} - Balance: {balance} - Yahoo BAND"
@app.route('/ping')
def ping():
    return "OK - Quotex Only"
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

# --- QUOTEX DEMO SE HI PRICE - RESTRICTED ---
# Yahoo ka URL is code me kahin nahi hai - Search kar lo - Yahoo likha hi nahi hoga
def get_candles(pair, limit=100):
    # RESTRICTED - Sirf Quotex se
    # Agar Quotex se na mile to khali list dega - Yahoo se kabhi nahi lega
    if pair in quotex_candles and len(quotex_candles[pair]) >= 10:
        return quotex_candles[pair][-limit:]
    else:
        print(f"{pair} - Quotex se Price nahi mila - Yahoo se NAHI lunga - Restricted hai - Wait kar raha hun Quotex ka")
        return []

# --- QUOTEX DEMO WEBSOCKET - Sirf Quotex se Connect hoga ---
def quotex_ws_loop():
    global quotex_connected
    while True:
        try:
            if not QUOTEX_EMAIL or not QUOTEX_PASSWORD:
                print("QUOTEX_EMAIL / PASSWORD nahi hai - Render me dalo - Yahoo se NAHI lunga - Restricted")
                print("Render -> Environment -> QUOTEX_EMAIL, QUOTEX_PASSWORD dalo")
                time.sleep(30)
                continue
            print(f"Quotex Demo se connect ho raha hun - {QUOTEX_DEMO_URL} - Email: {QUOTEX_EMAIL} - Demo Only")
            # Quotex Demo ka WebSocket - Yahan se Live Price aayega
            # Isko quotexapi ya websocket-client se connect karna hai
            # Jab connect hoga to quotex_prices aur quotex_candles update honge
            # Example:
            # quotex_prices["AUDUSD_OTC"] = 0.65261
            # quotex_candles["AUDUSD_OTC"].append({"open":0.65250,"high":0.65280,"low":0.65240,"close":0.65261})
            # --- Yahan Quotex ka Real WS Code aayega - Tumhara Link yahan use hoga ---
            # Filhal Demo ke liye - Quotex se connect hone tak wait karo - Yahoo par mat jao
            quotex_connected = False
            time.sleep(10)
            # Agar WS toot jaye to phir try karo - Yahoo par kabhi mat jao
        except Exception as e:
            print(f"Quotex WS Fail: {e} - Yahoo se NAHI lunga - Phir try karunga")
            quotex_connected = False
            time.sleep(10)

def start_quotex_ws():
    t = threading.Thread(target=quotex_ws_loop, daemon=True)
    t.start()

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
        # Sirf Quotex se - Yahoo se nahi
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

async def signal_sync_loop(app):
    global balance, total_wins, total_losses
    while True:
        try:
            now = datetime.now(timezone.utc) + timedelta(hours=5)
            for sig in list(open_trades):
                if now >= sig["expiry_dt"]:
                    candles = get_candles(sig["pair"], 5)
                    # Agar Quotex se Exit Price na mile to isi Price par band karo - Yahoo se nahi lunga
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
                    msg = f"🔄 SIGNAL ACCOUNT SYNC - Quotex Price se\n\nSignal #{sig['id']} - {sig['pair']} {sig['sig']} - {sig['acc']}%\nAbhi Price: {sig['abhi_price']:.5f} - Quotex se\nEntry: {sig['entry_price']:.5f}\nExit: {exit_price:.5f} - Quotex se\nResult: {sig['result']} Profit: {sig['profit']:.2f}$\nBalance: {balance:.2f}$ - Sync ho gaya"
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
                        sig = add_signal_to_account(best, entry_dt, expiry_dt, AUTO_CHAT_ID)
                        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
                        msg += f"Signal #{sig['id']} - {best['pair']} {emoji} {best['sig']} - {best['acc']}%\nAbhi Price: {best['price']:.5f} - Quotex se\nEntry Price: {best['entry_price']:.5f}\nEntry Time: {entry_dt.strftime('%I:%M:%S %p')}\nExpiry: {expiry_dt.strftime('%I:%M:%S %p')}\n{best['wait_reason']}\n\n"
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                else:
                    await asyncio.sleep(30)
                    continue
            await asyncio.sleep(210)
        except Exception as e:
            print(f"Auto Error: {e}")
            await asyncio.sleep(30)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot - QUOTEX ONLY - Restricted\nYahoo BAND - Sirf Quotex Demo se Price lega\n/signal - Signal lo\n/autostart - Auto ON\n/account - Signal Account\n/balance - Balance")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Pehle check karo Quotex connected hai ya nahi - Agar nahi to Yahoo se nahi lunga
    if not QUOTEX_EMAIL or not QUOTEX_PASSWORD:
        await update.message.reply_text("⚠️ QUOTEX EMAIL / PASSWORD nahi hai\n\nRender me QUOTEX_EMAIL aur QUOTEX_PASSWORD dalo\nYahoo se nahi lunga - Restricted hai - Tumne mana kiya hai\nIsliye abhi Signal nahi de raha - Quotex connect hote hi Signal dunga")
        return
    if not quotex_connected and len(quotex_candles.get(PAIRS[0], [])) < 10:
        await update.message.reply_text("Quotex se Price aa raha hai - Thora wait karo - Yahoo se nahi lunga - Restricted hai\n1 Min baad phir /signal likhna")
        return
    await update.message.reply_text("Quotex Demo se Price le raha hun - Kahi aur se nahi...")
    all_80 = get_all_with_min(80)
    if not all_80:
        all_80 = get_all_with_min(65)
        is_recommend = False
    else:
        is_recommend = True
    if not all_80:
        await update.message.reply_text("Quotex se abhi koi Signal nahi mila - Yahoo se nahi lunga - 3-4 Min baad phir try karo")
        return
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    head = "⭐ RECOMMEND - QUOTEX ONLY - 80%+" if is_recommend else "⚠️ BEST AVAILABLE - QUOTEX ONLY - Kam se kam Signal de raha hun"
    msg = f"{head} - {len(all_80)} SIGNAL\n\n"
    for best in all_80[:3]:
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
        sig = add_signal_to_account(best, entry_dt, expiry_dt, update.effective_chat.id)
        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
        msg += f"Signal #{sig['id']} - {best['pair']} {emoji} {best['sig']} - {best['acc']}%\nAbhi Price: {best['price']:.5f} - Quotex se\nEntry Price: {best['entry_price']:.5f}\nEntry Time: {entry_dt.strftime('%I:%M:%S %p')}\nExpiry: {expiry_dt.strftime('%I:%M:%S %p')}\n{best['wait_reason']}\n\n"
    await update.message.reply_text(msg)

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
    await update.message.reply_text(f"✅ AUTO ON - QUOTEX ONLY - Restricted\nSirf Quotex se Price lega - Yahoo se kabhi nahi\nBalance: {balance:.2f}$")
    if not hasattr(context.application, 'auto_started'):
        context.application.auto_started = True
        asyncio.create_task(auto_trade_loop(context.application))
        asyncio.create_task(signal_sync_loop(context.application))

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO OFF - Balance: {balance:.2f}$")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Balance: {balance:.2f}$\nSource: QUOTEX ONLY - Restricted - Yahoo BAND\nTrades: {total_trades} Win: {total_wins} Lose: {total_losses}\nHar Trade: {BASE_AMOUNT}$ - NO MTG")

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
