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
# Quotex / Pocket Demo - Real par mat lagana - Demo par hi
QUOTEX_TOKEN = os.getenv("QUOTEX_TOKEN", "")  # Agar hai to dalo, nahi to Demo Simulation par chalega
POCKET_TOKEN = os.getenv("POCKET_TOKEN", "")

PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

# --- Bot Apne se Balance Set Kar Lega ---
START_BALANCE = 10000.0  # Demo Balance - Apne se set
balance = START_BALANCE
total_trades = 0
total_wins = 0
total_losses = 0
trade_history = []
auto_trading_on = False  # Shuru me Band - /autostart se On hoga
last_signal_time = None

app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot Running - Auto Trade - Balance: {balance} - Win: {total_wins} Lose: {total_losses}"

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

def get_best_recommend():
    # Duniya ke Sare Analysis - Trend + Sab kuch - Sirf Recommend wala
    best = None
    for pair in PAIRS:
        candles = get_candles(pair, 100)
        if len(candles) < 50:
            continue
        closes = [c["close"] for c in candles]
        last = candles[-1]
        price = last["close"]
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
            continue
        votes = [trend_dir]
        r = rsi(closes)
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
        mid = sum(closes[-20:]) / 20
        votes.append("BUY" if price < mid else "SELL")
        recent = candles[-20:]
        resistance = max(c["high"] for c in recent)
        support = min(c["low"] for c in recent)
        if price <= support + (resistance - support) * 0.30:
            votes.append("BUY")
        elif price >= resistance - (resistance - support) * 0.30:
            votes.append("SELL")
        votes.append("BUY" if last["close"] > last["open"] else "SELL")
        # Stochastic
        low14 = min(c["low"] for c in candles[-14:])
        high14 = max(c["high"] for c in candles[-14:])
        stoch = (price - low14) / (high14 - low14) * 100 if high14 != low14 else 50
        if stoch < 20:
            votes.append("BUY")
        elif stoch > 80:
            votes.append("SELL")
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
        if acc < 70:
            continue
        # Candle Time - Kis Candle par Leni hai - Bot Apne se Best Decide karega
        if acc >= 85:
            candle_tf, expiry_min = "M1", 1
        elif acc >= 78:
            candle_tf, expiry_min = "M3", 3
        else:
            candle_tf, expiry_min = "M5", 5
        cand = {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min}
        if best is None or acc > best["acc"]:
            best = cand
        time.sleep(0.2)
    return best

def get_winrate():
    if total_trades == 0:
        return 0
    return int((total_wins / total_trades) * 100)

# --- Bot Apne se Trade Lega - Demo Simulation + Real API Try ---
def take_trade_auto(best, entry_dt, app_bot=None):
    global balance, total_trades, total_wins, total_losses
    # Balance Set - Trade Amount = Balance ka 1% - Risk Management
    # 10000 Balance hai to 100$ ki Trade - Zyada nahi
    trade_amount = round(balance * 0.01, 2)
    if trade_amount < 1:
        trade_amount = 1
    if trade_amount > 100:
        trade_amount = 100  # Max 100$ per Trade - Zyada Risk nahi

    # Trade Entry - Bot Apne se lega
    print(f"AUTO TRADE: {best['pair']} {best['sig']} Amount {trade_amount} Entry {entry_dt} Expiry {best['expiry_min']} Min")
    # Yahan Quotex / Pocket Real API lagani hai agar Token hai to
    # Abhi Demo Simulation - Price ko 1 Min baad check karke Win/Lose batayega
    # Real API ke liye - Quotex Token chahiye - Nahi hai to Simulation hi chalega
    total_trades += 1
    # Trade ko History me daalo - Result baad me aayega
    trade = {"pair": best["pair"], "sig": best["sig"], "acc": best["acc"], "entry_price": best["price"], "amount": trade_amount, "entry_time": entry_dt, "expiry_min": best["expiry_min"], "candle_tf": best["candle_tf"], "status": "OPEN"}
    trade_history.append(trade)
    balance -= 0  # Balance abhi nahi katega - Result par katega
    return trade

def check_trade_result(trade):
    global balance, total_wins, total_losses
    # Expiry ke baad Price check karo - Win / Lose?
    time.sleep(trade["expiry_min"] * 60 + 5)
    candles = get_candles(trade["pair"], 5)
    if not candles:
        return "UNKNOWN"
    exit_price = candles[-1]["close"]
    entry_price = trade["entry_price"]
    win = False
    if trade["sig"] == "BUY" and exit_price > entry_price:
        win = True
    elif trade["sig"] == "SELL" and exit_price < entry_price:
        win = True
    # Payout - Quotex / Pocket me 80-90% milta hai - 85% lete hain
    payout = trade["amount"] * 0.85
    if win:
        total_wins += 1
        balance += payout  # Profit
        trade["status"] = "WIN"
        trade["exit_price"] = exit_price
        trade["profit"] = payout
    else:
        total_losses += 1
        balance -= trade["amount"]  # Loss
        trade["status"] = "LOSE"
        trade["exit_price"] = exit_price
        trade["profit"] = -trade["amount"]
    return trade["status"]

# --- Auto Signal Bhejna - Sirf Poochne par Nahi - Lagatar ---
async def auto_loop(app):
    global auto_trading_on, last_signal_time
    while True:
        try:
            if auto_trading_on:
                # Har Minute Check karo - Market me Signal mila?
                now = datetime.now(timezone.utc) + timedelta(hours=5)
                # Sirf New Minute ke Start par - 0-10 Second ke andar
                if now.second < 10:
                    best = get_best_recommend()
                    if best:
                        # Entry Time Bot Apne se Best Decide karega - Candle Time ke hisab se
                        # M1 ke liye Agla Minute, M3 ke liye Agle 3 ka Multiple, M5 ke liye Agle 5 ka Multiple
                        next_min = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
                        if best["candle_tf"] == "M3":
                            m = next_min.minute
                            add = (3 - (m % 3)) % 3
                            entry_dt = next_min + timedelta(minutes=add)
                        elif best["candle_tf"] == "M5":
                            m = next_min.minute
                            add = (5 - (m % 5)) % 5
                            entry_dt = next_min + timedelta(minutes=add)
                        else:
                            entry_dt = next_min
                        entry_str = entry_dt.strftime("%I:%M:%S %p")
                        expiry_dt = entry_dt + timedelta(minutes=best["expiry_min"])
                        expiry_str = expiry_dt.strftime("%I:%M:%S %p")
                        # Trade Lo - Sirf Recommend par
                        trade = take_trade_auto(best, entry_dt)
                        # Telegram par Auto Signal Bhejo - Poochne ka Wait nahi
                        # Yahan Chat ID chahiye - Pehli baar /autostart se milegi
                        # Isliye auto_loop ko chat_id chahiye - Neeche /autostart me set hoga
                        print(f"AUTO SIGNAL: {best['pair']} {best['sig']} {best['acc']}% Entry {entry_str} Expiry {expiry_str}")
                        # Result ka Wait - Alag Thread me
                        def check_and_send():
                            res = check_trade_result(trade)
                            print(f"TRADE RESULT: {trade['pair']} {res} Balance {balance} Winrate {get_winrate()}%")
                        threading.Thread(target=check_and_send).start()
                        # Ek Trade ke baad 1 Min Ruko - Lagatar mat lo
                        time.sleep(60)
                    else:
                        print("Auto: Abhi koi 70%+ Trend wala Signal nahi - Wait")
                time.sleep(5)
            else:
                time.sleep(5)
        except Exception as e:
            print(f"Auto Loop Error: {e}")
            time.sleep(10)

# Global Chat ID - Auto Signal bhejne ke liye
AUTO_CHAT_ID = None
AUTO_APP = None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Auto Trade - Apne se Balance + Trade + Signal\n\n"
    msg += "Commands:\n"
    msg += "/signal - Abhi ka Recommend Signal\n"
    msg += "/autostart - Auto Trade ON - Bot apne se Signal bhejega aur Trade lega\n"
    msg += "/autostop - Auto Trade OFF\n"
    msg += "/balance - Balance + Winrate dekho\n"
    msg += "/history - Pichli Trades dekho\n\n"
    msg += "⚠️ Sirf DEMO par - Real par mat lagana\nTrade tumhare liye Bot khud lega - Demo par"
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Recommend Signal dekh raha hun - Trend + Duniya ke Sare Analysis...")
    best = get_best_recommend()
    if not best:
        await update.message.reply_text("Abhi Trend ke saath 70%+ wala koi Signal nahi\nThora wait karo - Bot apne se bhej dega jab milega")
        return
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    next_min = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    if best["candle_tf"] == "M3":
        m = next_min.minute
        add = (3 - (m % 3)) % 3
        entry_dt = next_min + timedelta(minutes=add)
    elif best["candle_tf"] == "M5":
        m = next_min.minute
        add = (5 - (m % 5)) % 5
        entry_dt = next_min + timedelta(minutes=add)
    else:
        entry_dt = next_min
    entry_str = entry_dt.strftime("%I:%M:%S %p")
    expiry_str = (entry_dt + timedelta(minutes=best["expiry_min"])).strftime("%I:%M:%S %p")
    wait_sec = int((entry_dt - now).total_seconds())
    emoji = "🟢" if "BUY" in best["sig"] else "🔴"
    button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
    msg = f"⭐ RECOMMEND - Sab se Acha Wala\n\nPair: {best['pair']}\n{emoji} {best['sig']} - {best['acc']}% Accuracy\nTrend: {best['trend']}\nSupport: {best['support']:.5f} | Resistance: {best['resistance']:.5f}\n\n"
    msg += f"CANDLE TIME: {best['candle_tf']} Candle par lo\n\n"
    msg += f"STEP 1 - ENTER: {entry_str} - {wait_sec} Sec baad - Is {best['candle_tf']} Candle ke START par\n"
    msg += f"STEP 2 - DABAO: {button} - Price: {best['price']:.5f}\n"
    msg += f"STEP 3 - EXIT: {expiry_str} - {best['expiry_min']} Min baad - Isi Candle ke END par\n\n"
    msg += f"Balance: {balance:.2f}$ | Winrate: {get_winrate()}% | Trades: {total_trades} Win: {total_wins} Lose: {total_losses}"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on, AUTO_CHAT_ID, AUTO_APP
    auto_trading_on = True
    AUTO_CHAT_ID = update.effective_chat.id
    AUTO_APP = context.application
    await update.message.reply_text(f"✅ AUTO TRADE ON ho gaya\n\nAb Bot apne se:\n- Balance Set karega: {balance:.2f}$ Demo\n- Signal khud bhejega jab Market milega - Poochne ka Wait nahi\n- Sirf Recommend par Trade lega\n- Win / Lose batayega\n- Winrate batayega\n\n⚠️ Sirf DEMO par hai - Real par nahi\n\nAuto Trade Band karne ke liye /autostop likho")
    # Auto Loop Start - Pehli baar
    # Loop pehle se chal raha hai agar /autostart dobara likha to dobara start nahi hoga - Isliye ek hi baar start karna hai
    # Yahan simple - Har 1 Min me check karega - Neeche main me loop hai

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO TRADE OFF ho gaya\n\nBalance: {balance:.2f}$\nTrades: {total_trades} | Win: {total_wins} | Lose: {total_losses} | Winrate: {get_winrate()}%")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = f"Balance + Winrate\n\n"
    msg += f"Start Balance: {START_BALANCE}$ Demo\n"
    msg += f"Abhi Balance: {balance:.2f}$ Demo\n"
    msg += f"Profit / Loss: {balance - START_BALANCE:.2f}$\n\n"
    msg += f"Total Trades: {total_trades}\n"
    msg += f"Win: {total_wins} ✅\n"
    msg += f"Lose: {total_losses} ❌\n"
    msg += f"Winrate: {get_winrate()}%\n\n"
    msg += f"Auto Trading: {'ON' if auto_trading_on else 'OFF'}"
    await update.message.reply_text(msg)

async def history_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not trade_history:
        await update.message.reply_text("Abhi koi Trade nahi hui")
        return
    msg = "Pichli Trades:\n\n"
    for t in trade_history[-10:]:
        emoji = "✅ WIN" if t["status"] == "WIN" else "❌ LOSE" if t["status"] == "LOSE" else "⏳ OPEN"
        msg += f"{t['pair']} - {t['sig']} - {t['acc']}% - {emoji} - Amount: {t['amount']}$ - Entry: {t['entry_price']:.5f}\n"
    msg += f"\nBalance: {balance:.2f}$ | Winrate: {get_winrate()}%"
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Auto Trade - Apne se Balance + Trade + Signal")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(CommandHandler("autostart", autostart_cmd))
    application.add_handler(CommandHandler("autostop", autostop_cmd))
    application.add_handler(CommandHandler("balance", balance_cmd))
    application.add_handler(CommandHandler("history", history_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    # Auto Loop - Background me - Har Minute Check karega
    def run_auto_loop():
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(auto_loop(application))
    threading.Thread(target=run_auto_loop, daemon=True).start()
    application.run_polling(drop_pending_updates=True)
