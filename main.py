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

TELEGRAM_TOKEN = os.getenv("API_BOT")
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

# --- SIGNAL ACCOUNT - Khud apne sath Signal Account karega ---
signal_account = []  # Har Signal yahan save hoga - Kabhi bhoolega nahi
signal_id_counter = 0

app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot - Signal Account Sync - Balance: {balance} - Total Signal: {len(signal_account)} - Open: {len(open_trades)}"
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

def get_candles(pair, limit=100):
    try:
        sym = pair.replace("_OTC", "")
        base = sym[:3]
        quote = sym[3:]
        yahoo_sym = f"{base}{quote}=X"
        if pair.startswith("BTC"):
            yahoo_sym = "BTC-USD"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_sym}?interval=1m&range=1d"
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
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
        prev = candles[-2]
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
                wait_reason = f"Pullback - Upar {resistance:.5f} tak jayegi - Wahan se SELL"
            else:
                wait_reason = f"Pullback ho gaya - Abhi SELL"
        else:
            dist = (price - support) / price * 10000
            if dist > 2:
                pullback_needed = True
                entry_price = support
                entry_in_min = 2 if dist < 5 else 3
                wait_reason = f"Pullback - Neeche {support:.5f} tak girayegi - Wahan se BUY"
            else:
                wait_reason = f"Pullback ho gaya - Abhi BUY"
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

# --- SIGNAL ACCOUNT - Har Signal ko Account me likho ---
def add_signal_to_account(best, entry_dt, expiry_dt, chat_id):
    global signal_id_counter, total_trades
    signal_id_counter += 1
    total_trades += 1
    sig = {
        "id": signal_id_counter,
        "pair": best["pair"],
        "sig": best["sig"],
        "acc": best["acc"],
        "abhi_price": best["price"],
        "entry_price": best["entry_price"],
        "entry_dt": entry_dt,
        "expiry_dt": expiry_dt,
        "candle_tf": best["candle_tf"],
        "expiry_min": best["expiry_min"],
        "amount": BASE_AMOUNT,
        "status": "OPEN",
        "result": None,
        "exit_price": None,
        "profit": 0,
        "chat_id": chat_id
    }
    signal_account.append(sig)
    open_trades.append(sig)
    print(f"Signal Account me likh diya - ID {sig['id']} - {sig['pair']} {sig['sig']} - Ab iska Result bhi dekhunga")
    return sig

# --- SIGNAL SYNC - Expiry par Result check karo aur Account se Sync karo ---
async def signal_sync_loop(app):
    global balance, total_wins, total_losses
    while True:
        try:
            now = datetime.now(timezone.utc) + timedelta(hours=5)
            for sig in list(open_trades):
                if now >= sig["expiry_dt"]:
                    # Expiry ho gayi - Ab Result check karo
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
                    # Account Sync - Balance ab Signal ke sath Sync hai
                    msg = f"🔄 SIGNAL ACCOUNT SYNC - Result Aa Gaya\n\nSignal ID: #{sig['id']}\nPair: {sig['pair']}\n{sig['sig']} - {sig['acc']}%\n\nAbhi Price thi: {sig['abhi_price']:.5f}\nEntry Price thi: {sig['entry_price']:.5f}\nExit Price hai: {exit_price:.5f}\nEntry Time tha: {sig['entry_dt'].strftime('%I:%M:%S %p')}\nExpiry hui: {sig['expiry_dt'].strftime('%I:%M:%S %p')}\n\nResult: {sig['result']}\nProfit: {sig['profit']:.2f}$\nAmount: {sig['amount']}$ - NO MTG\n\nAccount Sync Ho Gaya ✅\nBalance: {balance:.2f}$\nWinrate: {get_winrate()}% | Total Signal: {len(signal_account)} Win: {total_wins} Lose: {total_losses}\nOpen Signal: {len(open_trades)}"
                    if sig["chat_id"]:
                        await app.bot.send_message(chat_id=sig["chat_id"], text=msg)
                    print(f"Signal #{sig['id']} Sync ho gaya - {sig['result']} - Balance {balance}")
            await asyncio.sleep(10)  # Har 10 Sec baad check karo - Expiry miss na ho
        except Exception as e:
            print(f"Sync Error: {e}")
            await asyncio.sleep(10)

async def auto_trade_loop(app):
    global auto_trading_on
    while True:
        try:
            if auto_trading_on and AUTO_CHAT_ID is not None:
                now = datetime.now(timezone.utc) + timedelta(hours=5)
                if len(open_trades) >= 3:
                    await asyncio.sleep(30)
                    continue
                all_80 = get_all_with_min(80)
                if all_80:
                    msg = f"🤖 AUTO TRADE - {len(all_80)} SIGNAL - Account me likh raha hun\n\n"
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
                        button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
                        msg += f"Signal #{sig['id']} - Account me likh liya ✅\nPair: {best['pair']} {emoji} {best['sig']} - {best['acc']}%\nAbhi Price: {best['price']:.5f}\nEntry Price: {best['entry_price']:.5f}\nEntry Time: {entry_dt.strftime('%I:%M:%S %p')}\nExpiry: {expiry_dt.strftime('%I:%M:%S %p')} - {best['expiry_min']} Min baad\nDabao: {button}\nAmount: {BASE_AMOUNT}$ - NO MTG\nExpiry par Bot khud Result batayega aur Account Sync karega\n\n"
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                else:
                    await asyncio.sleep(30)
                    continue
            await asyncio.sleep(210)
        except Exception as e:
            print(f"Auto Error: {e}")
            await asyncio.sleep(30)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot - Signal Account Sync Wala\nAb Har Signal Account me likhega - Result bhi batayega - Balance Sync rahega\n/signal - Signal lo\n/autostart - Auto ON\n/account - Signal Account dekho\n/balance - Balance")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Signal dhoond raha hun - Thora wait...")
    try:
        all_80 = get_all_with_min(80)
        if not all_80:
            all_80 = get_all_with_min(65)
            is_recommend = False
        else:
            is_recommend = True
        if not all_80:
            await update.message.reply_text("Abhi koi Signal nahi - 1 Min baad phir /signal likhna")
            return
        now = datetime.now(timezone.utc) + timedelta(hours=5)
        head = "⭐ RECOMMEND - 80%+" if is_recommend else "⚠️ BEST AVAILABLE - 80%+ nahi mila - Kam se kam Signal de raha hun"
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
            button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
            msg += f"Signal #{sig['id']} - Account me likh liya ✅\nPair: {best['pair']} {emoji} {best['sig']} - {best['acc']}%\nAbhi Price: {best['price']:.5f}\nEntry Price: {best['entry_price']:.5f}\nEntry Time: {entry_dt.strftime('%I:%M:%S %p')}\nExpiry: {expiry_dt.strftime('%I:%M:%S %p')} - {best['expiry_min']} Min baad\nDabao: {button}\nAmount: {BASE_AMOUNT}$ - NO MTG\nExpiry par Result khud aayega\n\n"
        await update.message.reply_text(msg)
    except Exception as e:
        print(f"Signal Error: {e}")
        await update.message.reply_text("Signal me Error - 1 Min baad phir try karo")

async def account_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not signal_account:
        await update.message.reply_text("Abhi koi Signal Account me nahi hai - /signal likho")
        return
    msg = f"📒 SIGNAL ACCOUNT - Sab Signal Account me hain\n\nBalance: {balance:.2f}$\nTotal Signal: {len(signal_account)} Win: {total_wins} Lose: {total_losses} Winrate: {get_winrate()}%\nOpen: {len(open_trades)}\n\nLast 5 Signal:\n"
    for s in signal_account[-5:]:
        msg += f"#{s['id']} {s['pair']} {s['sig']} - {s['acc']}% - {s['status']} - Profit: {s['profit']:.2f}$ - Entry: {s['entry_price']:.5f} Exit: {(s['exit_price'] or 0):.5f}\n"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on, AUTO_CHAT_ID
    auto_trading_on = True
    AUTO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text(f"✅ AUTO TRADE ON - Signal Account Sync ON\nAb Har Signal Account me likhega - Result bhi batayega\nBalance: {balance:.2f}$")
    if not hasattr(context.application, 'auto_started'):
        context.application.auto_started = True
        asyncio.create_task(auto_trade_loop(context.application))
        asyncio.create_task(signal_sync_loop(context.application))

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO OFF - Balance: {balance:.2f}$ - Account me {len(signal_account)} Signal hain")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Balance: {balance:.2f}$\nStart: {START_BALANCE}$ Profit: {balance - START_BALANCE:.2f}$\nTotal Signal: {len(signal_account)} Win: {total_wins} Lose: {total_losses} Winrate: {get_winrate()}%\nOpen: {len(open_trades)} - Har Trade: {BASE_AMOUNT}$ - NO MTG\nSignal Account Sync: ON ✅")

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    try:
        keep_alive()
        start_auto_refresher()
        print("Bot Started - Signal Account Sync ON")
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
        # Signal Sync Loop ko bhi start karo - Taaki /signal wala bhi Sync ho
        # Isko polling ke sath chalana hai - isliye post_init me nahi, yahan loop me
        application.run_polling(drop_pending_updates=True)
    except Exception as e:
        print(f"MAIN ERROR: {e}")
        traceback.print_exc()
        while True:
            time.sleep(60)
