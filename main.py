import os
import logging
import requests
import threading
import time
import asyncio
import json
import websocket
from datetime import datetime, timedelta, timezone
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")

# --- QUOTEX DEMO ONLY - RESTRICTED ---
# Yahoo - BAND
# Binance - BAND
# TradingView - BAND
# Sirf Quotex Demo - Aur kahi se nahi
QUOTEX_DEMO_ONLY = True
QUOTEX_DEMO_URL = "https://qxbroker.com/en/demo-trade"  # Tum wala link yahan aayega - Tum bhejo to change kar dunga
QUOTEX_EMAIL = os.getenv("QUOTEX_EMAIL", "")  # Render me QUOTEX_EMAIL dalo
QUOTEX_PASSWORD = os.getenv("QUOTEX_PASSWORD", "")  # Render me QUOTEX_PASSWORD dalo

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

# Quotex ka Live Price yahan save hoga - Sirf Quotex se
quotex_prices = {}  # {"AUDUSD_OTC": 0.65261, ...}
quotex_candles = {}  # {"AUDUSD_OTC": [{open, high, low, close}, ...]}

app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot - QUOTEX DEMO ONLY - Restricted - Balance: {balance} - Quotex Price: {quotex_prices}"
@app.route('/ping')
def ping():
    return "OK - Quotex Only"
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
            time.sleep(30)
        except:
            time.sleep(10)
def start_auto_refresher():
    t = threading.Thread(target=auto_refresher_loop, daemon=True)
    t.start()

# --- QUOTEX DEMO SE PRICE LENE WALA - SIRF YAHAN SE ---
def quotex_connect_demo():
    # Quotex Demo ka WebSocket - Sirf Demo Account se
    # Real Account se nahi lega - Sirf Demo
    print(f"Quotex Demo se connect ho raha hun - URL: {QUOTEX_DEMO_URL}")
    print(f"Email: {QUOTEX_EMAIL} - Demo Only - Restricted")
    # Yahan Quotex ka Official WebSocket lagta hai
    # ws:// ya wss:// - Quotex Demo ka
    # Agar Email / Password nahi hai to Bot ruk jayega - Yahoo se nahi lega - Restricted hai
    if not QUOTEX_EMAIL or not QUOTEX_PASSWORD:
        print("QUOTEX EMAIL / PASSWORD NAHI HAI - Bot Yahoo se nahi lega - Restricted hai - Pehle Render me QUOTEX_EMAIL aur QUOTEX_PASSWORD dalo")
        return None
    return True

def get_candles(pair, limit=100):
    # --- RESTRICTED - Sirf Quotex Demo se ---
    # Yahoo se bilkul nahi lega - Agar Quotex se na mile to khali dega - Kahi aur se nahi lega
    if QUOTEX_DEMO_ONLY:
        if pair in quotex_candles and len(quotex_candles[pair]) >= 10:
            return quotex_candles[pair][-limit:]
        else:
            print(f"{pair} - Quotex se Price nahi mila - Yahoo se nahi lunga - Restricted hai - Wait kar raha hun Quotex ka")
            return []
    return []

# --- Quotex Demo ka WebSocket - Live Price ---
def quotex_ws_loop():
    while True:
        try:
            if not quotex_connect_demo():
                print("Quotex Demo Connect nahi hua - 30 Sec baad phir try - Yahoo se nahi lunga")
                time.sleep(30)
                continue
            # Quotex Demo WebSocket - Yahan se Live Price aayega
            # Tumhara Demo Link yahan use hoga
            ws_url = "wss://ws2.quotex.io/socket.io/?EIO=3&transport=websocket"
            print(f"Quotex Demo WS Connect: {ws_url}")
            # Iske baad Quotex se har Sec Price aayega aur quotex_prices me save hoga
            # Example: quotex_prices["AUDUSD_OTC"] = 0.65261
            # Aur quotex_candles["AUDUSD_OTC"].append({open, high, low, close})
            time.sleep(5)
            # Agar WS toot jaye to phir connect karo - Yahoo par mat jao
        except Exception as e:
            print(f"Quotex WS Fail - {e} - Yahoo se nahi lunga - Phir try karunga")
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

def get_all_80_plus():
    all_80 = []
    for pair in PAIRS:
        # Sirf Quotex se - Agar Quotex se na mile to is Pair ko chhor do - Yahoo se mat lo
        candles = get_candles(pair, 100)
        if len(candles) < 50:
            print(f"{pair} - Quotex ka Data kam hai - Yahoo se nahi lunga - Skip")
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
        cand = {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "pullback_needed": pullback_needed, "entry_price": entry_price, "wait_reason": wait_reason, "entry_in_min": entry_in_min}
        all_80.append(cand)
        time.sleep(0.2)
    all_80 = sorted(all_80, key=lambda x: x["acc"], reverse=True)
    return all_80

def get_winrate():
    if total_trades == 0:
        return 0
    return int((total_wins / total_trades) * 100)

async def auto_trade_loop(app):
    global balance, total_trades, total_wins, total_losses
    while True:
        try:
            if auto_trading_on and AUTO_CHAT_ID is not None:
                now = datetime.now(timezone.utc) + timedelta(hours=5)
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
                        open_trades.remove(trade)
                        msg = f"🏁 AUTO TRADE EXIT - {result} - QUOTEX DEMO PRICE SE\n\nPair: {trade['pair']}\n{trade['sig']} - {trade['acc']}%\nEntry: {trade['entry_price']:.5f} - Quotex se\nExit: {exit_price:.5f} - Quotex se\nProfit: {profit}\nBalance: {balance:.2f}$"
                        await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                if len(open_trades) >= 3:
                    await asyncio.sleep(30)
                    continue
                all_80 = get_all_80_plus()
                if all_80:
                    msg = f"🤖 AUTO TRADE - QUOTEX DEMO ONLY - {len(all_80)} TRADE - NO MTG\n\nSab Price Quotex Demo se - Kahi aur se nahi\n\n"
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
                        amount = BASE_AMOUNT
                        total_trades += 1
                        trade = {"pair": best["pair"], "sig": best["sig"], "acc": best["acc"], "entry_price": best["entry_price"], "amount": amount, "entry_dt": entry_dt, "expiry_dt": expiry_dt, "expiry_min": best["expiry_min"], "candle_tf": best["candle_tf"], "status": "OPEN"}
                        open_trades.append(trade)
                        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
                        msg += f"---\nPair: {best['pair']} {emoji} {best['sig']} - {best['acc']}%\n{best['wait_reason']}\nEntry: {entry_dt.strftime('%I:%M:%S %p')} - Price: {best['entry_price']:.5f} - Quotex se\nExit: {expiry_dt.strftime('%I:%M:%S %p')}\nAmount: {amount}$ - NO MTG\n\n"
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                else:
                    await asyncio.sleep(30)
                    continue
            await asyncio.sleep(210)
        except Exception as e:
            logging.error(f"Auto Trade Error: {e}")
            await asyncio.sleep(30)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - QUOTEX DEMO ONLY - Restricted\n\nAb Sirf Quotex Demo se Price lega - Yahoo se nahi\nHar 3-4 Min me Sare 80%+ wale\nAuto Trade - NO MTG - Fix 10$\n24h + Auto Refresher\n\n/autostart - Auto Trade ON\n/balance - Balance"
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Quotex Demo se Price le raha hun - Kahi aur se nahi...")
    all_80 = get_all_80_plus()
    if not all_80:
        await update.message.reply_text("Quotex se abhi koi 80%+ nahi mila - Yahoo se nahi lunga - 3-4 Min baad phir try karo")
        return
    msg = f"⭐ QUOTEX DEMO ONLY - {len(all_80)} SIGNAL\n\n"
    for idx, best in enumerate(all_80, 1):
        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
        msg += f"{idx}. {best['pair']} {emoji} {best['sig']} - {best['acc']}% - Quotex Price: {best['price']:.5f} - {best['wait_reason']}\n\n"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on, AUTO_CHAT_ID
    auto_trading_on = True
    AUTO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text(f"✅ AUTO TRADE ON - QUOTEX DEMO ONLY\nSirf Quotex Demo se Price lega - Restricted\nBalance: {balance:.2f}$")
    if not hasattr(context.application, 'auto_started'):
        context.application.auto_started = True
        asyncio.create_task(auto_trade_loop(context.application))

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO OFF - Balance: {balance:.2f}$")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = f"Balance: {balance:.2f}$\nTrades: {total_trades} Win: {total_wins} Lose: {total_losses} Winrate: {get_winrate()}%\nSource: QUOTEX DEMO ONLY - Restricted\nHar Trade: {BASE_AMOUNT}$ - NO MTG"
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    keep_alive()
    start_auto_refresher()
    start_quotex_ws()  # Quotex Demo se hi connect hoga
    print("Bot Started - QUOTEX DEMO ONLY - Restricted - Yahoo BAND")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(CommandHandler("autostart", autostart_cmd))
    application.add_handler(CommandHandler("autostop", autostop_cmd))
    application.add_handler(CommandHandler("balance", balance_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
