import os
import logging
import requests
import threading
import time
import asyncio
from datetime import datetime, timedelta, timezone
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")
PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

# Balance - MTG KHATAM - Har Trade Fix Amount
START_BALANCE = 10000.0
balance = START_BALANCE
BASE_AMOUNT = 10.0  # Har Trade hamesha 10$ ki hogi - Kabhi zyada nahi hogi
total_trades = 0
total_wins = 0
total_losses = 0
trade_history = []
auto_trading_on = False
AUTO_CHAT_ID = None
open_trades = []

# --- 24h + Auto Refresher ---
app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot Running 24h - AUTO TRADE - NO MTG - Balance: {balance} - Open: {len(open_trades)}"
@app.route('/ping')
def ping():
    return "OK - Bot Zinda Hai"
@app.route('/refresh')
def refresh():
    return "Refreshed"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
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

def bollinger(prices, period=20):
    if len(prices) < period:
        return None, None, None
    mid = sum(prices[-period:]) / period
    std = (sum((x - mid) ** 2 for x in prices[-period:]) / period) ** 0.5
    return mid + 2*std, mid, mid - 2*std

# --- Pullback + Sare Analysis + Sirf 80%+ ---
def get_all_80_plus():
    all_80 = []
    for pair in PAIRS:
        candles = get_candles(pair, 100)
        if len(candles) < 50:
            continue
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
            continue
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
            continue
        if acc > 95:
            acc = 95
        if final != trend_dir:
            continue
        if acc < 80:
            continue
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
        cand = {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "pullback_needed": pullback_needed, "entry_price": entry_price, "wait_reason": wait_reason, "entry_in_min": entry_in_min}
        all_80.append(cand)
        time.sleep(0.2)
    all_80 = sorted(all_80, key=lambda x: x["acc"], reverse=True)
    return all_80

def get_winrate():
    if total_trades == 0:
        return 0
    return int((total_wins / total_trades) * 100)

# --- AUTO TRADE - NO MTG - Har Trade Fix 10$ ---
async def auto_trade_loop(app):
    global balance, total_trades, total_wins, total_losses
    while True:
        try:
            if auto_trading_on and AUTO_CHAT_ID is not None:
                now = datetime.now(timezone.utc) + timedelta(hours=5)
                # 1. Purani Trade ka Result - Exit
                for trade in list(open_trades):
                    if datetime.now(timezone.utc) + timedelta(hours=5) >= trade["expiry_dt"]:
                        candles = get_candles(trade["pair"], 5)
                        exit_price = candles[-1]["close"] if candles else trade["entry_price"]
                        win = (trade["sig"] == "BUY" and exit_price > trade["entry_price"]) or (trade["sig"] == "SELL" and exit_price < trade["entry_price"])
                        payout = trade["amount"] * 0.85
                        if win:
                            total_wins += 1
                            balance += payout
                            result = "WIN ✅"
                            profit = f"+{payout:.2f}$"
                        else:
                            total_losses += 1
                            balance -= trade["amount"]
                            result = "LOSE ❌"
                            profit = f"-{trade['amount']:.2f}$"
                        # MTG NAHI - Agli Trade bhi 10$ ki hi hogi
                        open_trades.remove(trade)
                        msg = f"🏁 AUTO TRADE EXIT - {result}\n\nPair: {trade['pair']}\n{trade['sig']} - {trade['acc']}%\nEntry: {trade['entry_price']:.5f}\nExit: {exit_price:.5f}\nProfit: {profit}\nAmount: {trade['amount']}$ - Fix - NO MTG\nBalance: {balance:.2f}$\nWinrate: {get_winrate()}% | Trades: {total_trades} Win: {total_wins} Lose: {total_losses}\nAgli Trade bhi {BASE_AMOUNT}$ ki hogi - MTG nahi hai"
                        await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                if len(open_trades) >= 3:
                    await asyncio.sleep(30)
                    continue
                # 2. Har 3-4 Min me Sare 80%+ wale - Auto Trade
                all_80 = get_all_80_plus()
                if all_80:
                    msg = f"🤖 AUTO TRADE LE LI - {len(all_80)} TRADE - NO MTG\n\nBot ne khud Trade le li - Har Trade {BASE_AMOUNT}$ ki - Fix\n\n"
                    for best in all_80:
                        if any(t["pair"] == best["pair"] and t["status"] == "OPEN" for t in open_trades):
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
                        amount = BASE_AMOUNT  # Hamesha 10$ - MTG nahi
                        total_trades += 1
                        trade = {"pair": best["pair"], "sig": best["sig"], "acc": best["acc"], "entry_price": best["entry_price"], "amount": amount, "entry_dt": entry_dt, "expiry_dt": expiry_dt, "expiry_min": best["expiry_min"], "candle_tf": best["candle_tf"], "status": "OPEN"}
                        open_trades.append(trade)
                        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
                        button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
                        msg += f"--- AUTO TRADE ---\nPair: {best['pair']}\n{emoji} {best['sig']} - {best['acc']}%\n{best['wait_reason']}\nCandle: {best['candle_tf']}\nEntry: {entry_dt.strftime('%I:%M:%S %p')} - Price: {best['entry_price']:.5f}\nBot ne khud {button} dabaa diya ✅\nExit: {expiry_dt.strftime('%I:%M:%S %p')} - Bot khud nikal jayega\nAmount: {amount}$ - Fix - NO MTG\n\n"
                    msg += f"Balance: {balance:.2f}$ | Open: {len(open_trades)}"
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                else:
                    await asyncio.sleep(30)
                    continue
            await asyncio.sleep(210)
        except Exception as e:
            logging.error(f"Auto Trade Error: {e}")
            await asyncio.sleep(30)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - AUTO TRADE - NO MTG\n\nAb MTG nahi hai\nHar Trade Fix 10$ ki hogi\nHar 3-4 Min me Sare 80%+ wale\nKhud Entry + Khud Exit\n24h + Auto Refresher ON\n\n/autostart - Auto Trade ON\n/autostop - Auto Trade OFF\n/balance - Balance\n/signal - Sare 80%+ dekho"
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sare 80%+ dhoond raha hun...")
    all_80 = get_all_80_plus()
    if not all_80:
        await update.message.reply_text("Abhi koi 80%+ nahi - 3-4 Min baad phir try karo")
        return
    msg = f"⭐ SARE 80%+ - {len(all_80)} SIGNAL - NO MTG - Har Trade {BASE_AMOUNT}$\n\n"
    for idx, best in enumerate(all_80, 1):
        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
        msg += f"{idx}. {best['pair']} {emoji} {best['sig']} - {best['acc']}% - {best['wait_reason']} - Entry: {best['entry_price']:.5f}\n\n"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on, AUTO_CHAT_ID
    auto_trading_on = True
    AUTO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text(f"✅ AUTO TRADE ON - NO MTG\nAb Har Trade Fix {BASE_AMOUNT}$ ki hogi - MTG nahi lagega\nHar 3-4 Min me Sare 80%+ wale\nBalance: {balance:.2f}$")
    if not hasattr(context.application, 'auto_started'):
        context.application.auto_started = True
        asyncio.create_task(auto_trade_loop(context.application))

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO TRADE OFF\nKhuli Trade: {len(open_trades)}\nBalance: {balance:.2f}$ Winrate: {get_winrate()}% - NO MTG")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = f"Balance: {balance:.2f}$\nStart: {START_BALANCE}$ Profit: {balance - START_BALANCE:.2f}$\nTrades: {total_trades} Win: {total_wins} Lose: {total_losses} Winrate: {get_winrate()}%\nOpen: {len(open_trades)}\nHar Trade: {BASE_AMOUNT}$ Fix - NO MTG\nAuto Trade: {'ON ✅' if auto_trading_on else 'OFF ❌'}"
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    keep_alive()
    start_auto_refresher()
    print("Bot Started - AUTO TRADE - NO MTG")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(CommandHandler("autostart", autostart_cmd))
    application.add_handler(CommandHandler("autostop", autostop_cmd))
    application.add_handler(CommandHandler("balance", balance_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
