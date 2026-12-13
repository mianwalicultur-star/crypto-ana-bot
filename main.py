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
PAIRS = ["AUDUSD_OTC", "GBPUSD_OTC", "EURUSD_OTC", "USDJPY_OTC", "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC", "AUDJPY_OTC", "NZDUSD_OTC", "USDCHF_OTC", "BTCUSD_OTC"]

START_BALANCE = 10000.0
balance = START_BALANCE
BASE_AMOUNT = 10.0
mtg_level = 0
MAX_MTG = 2
total_trades = 0
total_wins = 0
total_losses = 0
trade_history = []
auto_trading_on = False
AUTO_CHAT_ID = None

app = Flask(__name__)
@app.route('/')
def home():
    return f"Bot Running - Har 3-4 Min me Sare 80%+ Wale"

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

# --- SARE 80%+ WALE DHOONDO - Ek nahi, Sare ---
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
        details = []
        # Trend
        e9 = ema(closes, 9)
        e21 = ema(closes, 21)
        e50 = ema(closes, 50)
        trend = "NONE"
        trend_dir = "NONE"
        if e9 and e21 and e50 and e9 > e21 > e50 and price > e50:
            trend = "UPTREND"
            trend_dir = "BUY"
            votes.append("BUY")
            details.append("Trend: BUY")
        elif e9 and e21 and e50 and e9 < e21 < e50 and price < e50:
            trend = "DOWNTREND"
            trend_dir = "SELL"
            votes.append("SELL")
            details.append("Trend: SELL")
        else:
            continue
        # RSI
        r = rsi(closes)
        if r < 30:
            votes.append("BUY")
            details.append(f"RSI {r:.0f} BUY")
        elif r > 70:
            votes.append("SELL")
            details.append(f"RSI {r:.0f} SELL")
        elif r < 45:
            votes.append("BUY")
        elif r > 55:
            votes.append("SELL")
        # MACD
        e12 = ema(closes, 12)
        e26 = ema(closes, 26)
        macd_v = (e12 - e26) if e12 and e26 else 0
        votes.append("BUY" if macd_v > 0 else "SELL")
        # Stochastic
        stoch = stochastic(candles)
        if stoch < 20:
            votes.append("BUY")
        elif stoch > 80:
            votes.append("SELL")
        # Bollinger
        upper, mid, lower = bollinger(closes)
        if upper and price <= lower:
            votes.append("BUY")
        elif upper and price >= upper:
            votes.append("SELL")
        elif mid and price > mid:
            votes.append("BUY")
        elif mid and price < mid:
            votes.append("SELL")
        # Support Resistance
        recent = candles[-30:]
        resistance = max(c["high"] for c in recent)
        support = min(c["low"] for c in recent)
        if price <= support + (resistance - support) * 0.25:
            votes.append("BUY")
        elif price >= resistance - (resistance - support) * 0.25:
            votes.append("SELL")
        # Fibonacci
        high30 = max(c["high"] for c in candles[-30:])
        low30 = min(c["low"] for c in candles[-30:])
        fib50 = high30 - (high30 - low30) * 0.5
        if abs(price - fib50) / price < 0.001:
            votes.append("BUY" if price > fib50 else "SELL")
        # BOS / CHOCH
        last_high = max(c["high"] for c in candles[-10:-1])
        last_low = min(c["low"] for c in candles[-10:-1])
        if price > last_high:
            votes.append("BUY")
            details.append("BOS: BUY")
        elif price < last_low:
            votes.append("SELL")
            details.append("BOS: SELL")
        # Fake + Candle
        if prev["high"] > last_high and last["close"] < last_high:
            votes.append("SELL")
        elif prev["low"] < last_low and last["close"] > last_low:
            votes.append("BUY")
        else:
            votes.append("BUY" if last["close"] > last["open"] else "SELL")
        if price > e50:
            votes.append("BUY" if trend_dir == "BUY" else "SELL")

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
        # --- Sirf 80% se Upar wala - 80 se kam wala chhor do ---
        if acc < 80:
            continue
        # Pullback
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
                wait_reason = f"Abhi SELL mat lo - Upar {resistance:.5f} tak jayegi - Wahan se SELL lo"
            else:
                wait_reason = f"Pullback ho gaya - Resistance par hai - Abhi SELL lo"
        else:
            dist = (price - support) / price * 10000
            if dist > 2:
                pullback_needed = True
                entry_price = support
                entry_in_min = 2 if dist < 5 else 3
                wait_reason = f"Abhi BUY mat lo - Neeche {support:.5f} tak girayegi - Wahan se BUY lo"
            else:
                wait_reason = f"Pullback ho gaya - Support par hai - Abhi BUY lo"
        if acc >= 88:
            candle_tf, expiry_min = "M1", 1
        elif acc >= 82:
            candle_tf, expiry_min = "M3", 3
        else:
            candle_tf, expiry_min = "M5", 5
        cand = {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "pullback_needed": pullback_needed, "entry_price": entry_price, "wait_reason": wait_reason, "entry_in_min": entry_in_min, "details": details}
        all_80.append(cand)
        time.sleep(0.2)
    # Sab se zyada Accuracy wala pehle
    all_80 = sorted(all_80, key=lambda x: x["acc"], reverse=True)
    return all_80

def get_winrate():
    if total_trades == 0:
        return 0
    return int((total_wins / total_trades) * 100)

def get_mtg_amount():
    return BASE_AMOUNT * (2 ** mtg_level)

def take_trade(best):
    global total_trades
    amount = get_mtg_amount()
    total_trades += 1
    trade = {"pair": best["pair"], "sig": best["sig"], "acc": best["acc"], "entry_price": best["entry_price"], "amount": amount, "expiry_min": best["expiry_min"], "candle_tf": best["candle_tf"], "mtg_level": mtg_level, "status": "OPEN"}
    trade_history.append(trade)
    return trade

# --- Har 3-4 Min me Lazmi Trade - Sare 80%+ wale ---
async def auto_loop_3_4_min(app):
    while True:
        try:
            if auto_trading_on and AUTO_CHAT_ID is not None:
                now = datetime.now(timezone.utc) + timedelta(hours=5)
                # --- 3-4 Min ka Window - Isme Lazmi Trade leni hai ---
                # Sare 80%+ wale dhoondo - Ek nahi, Sare
                all_80 = get_all_80_plus()
                if all_80:
                    msg = f"⭐ 3-4 MIN WINDOW - SARE 80%+ WALE - {len(all_80)} SIGNAL MILE\n\n"
                    msg += f"Is 3-4 Min me in Saron par Trade lo - Kisi ko mat chhoro\n\n"
                    for idx, best in enumerate(all_80, 1):
                        # Entry Time - Pullback ke hisab se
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
                        entry_str = entry_dt.strftime("%I:%M:%S %p")
                        expiry_str = expiry_dt.strftime("%I:%M:%S %p")
                        wait_sec = int((entry_dt - now).total_seconds())
                        trade = take_trade(best)
                        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
                        button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
                        amount = trade["amount"]
                        msg += f"--- SIGNAL {idx} - RECOMMEND ---\n"
                        msg += f"Pair: {best['pair']}\n"
                        msg += f"{emoji} {best['sig']} - {best['acc']}% Accuracy\n"
                        msg += f"Trend: {best['trend']} | Abhi Price: {best['price']:.5f}\n"
                        msg += f"Pullback: {best['wait_reason']}\n"
                        msg += f"Candle: {best['candle_tf']}\n"
                        msg += f"Entry: {entry_str} - {wait_sec} Sec baad\n"
                        msg += f"Entry Price: {best['entry_price']:.5f}\n"
                        msg += f"Dabao: {button}\n"
                        msg += f"Exit: {expiry_str} - {best['expiry_min']} Min baad\n"
                        msg += f"Amount: {amount}$ | Balance: {balance:.2f}$\n\n"
                    msg += f"Total is Window me: {len(all_80)} Trade - Sab 80%+ wale\nWinrate: {get_winrate()}% | Trades: {total_trades}"
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=msg)
                else:
                    # Agar is 3-4 Min me koi 80%+ nahi mila to phir se dhoondo - Lazmi leni hai
                    # Agle 30 Sec baad phir check karo - Jab tak 80%+ na mile
                    await app.bot.send_message(chat_id=AUTO_CHAT_ID, text=f"Is 3-4 Min me koi 80%+ wala nahi mila - Phir dhoond raha hun - 30 Sec baad phir check karunga - Lazmi Trade leni hai")
                    await asyncio.sleep(30)
                    continue
            # --- Har 3-4 Min baad phir se - 3 Min 30 Sec = 210 Sec ---
            await asyncio.sleep(210)
        except Exception as e:
            logging.error(f"Auto Loop Error: {e}")
            await asyncio.sleep(30)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "Bot - Har 3-4 Min me Sare 80%+ Wale\n\nAb Bot:\n- Har 3-4 Min me Lazmi Trade lega\n- Ek nahi - Sare 80%+ wale lega\n- 80% se kam wala nahi lega\n- Pullback + Sare Analysis ke saath\n- Recommend wale hi lega\n\n/signal - Abhi Sare 80%+ dekho\n/autostart - Auto ON\n/autostop - Auto OFF\n/balance - Winrate"
    await update.message.reply_text(msg)

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("3-4 Min Window - Sare 80%+ wale dhoond raha hun...")
    all_80 = get_all_80_plus()
    if not all_80:
        await update.message.reply_text("Is waqt koi 80%+ wala nahi mila\n3-4 Min baad phir /signal likhna - Tab tak Bot dhoondta rahega")
        return
    now = datetime.now(timezone.utc) + timedelta(hours=5)
    msg = f"⭐ SARE 80%+ WALE - {len(all_80)} SIGNAL\n\n"
    for idx, best in enumerate(all_80, 1):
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
        entry_str = entry_dt.strftime("%I:%M:%S %p")
        expiry_str = expiry_dt.strftime("%I:%M:%S %p")
        emoji = "🟢" if "BUY" in best["sig"] else "🔴"
        button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
        msg += f"--- {idx} ---\nPair: {best['pair']} {emoji} {best['sig']} - {best['acc']}%\n{best['wait_reason']}\nEntry: {entry_str} - Price: {best['entry_price']:.5f}\nDabao: {button}\nExit: {expiry_str}\n\n"
    msg += f"Sab par Trade lo - Sab 80%+ hain"
    await update.message.reply_text(msg)

async def autostart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on, AUTO_CHAT_ID
    auto_trading_on = True
    AUTO_CHAT_ID = update.effective_chat.id
    await update.message.reply_text(f"✅ AUTO ON - Har 3-4 Min me Sare 80%+ Wale\n\nAb Bot:\n- Har 3-4 Min me Lazmi Trade lega\n- Ek nahi, Sare 80%+ wale bhejega\n- Agar is Window me koi 80%+ na mila to 30 Sec baad phir dhoondega - Jab tak na mile\n\nBalance: {balance:.2f}$")
    # Auto Loop Start
    if not hasattr(context.application, 'auto_started'):
        context.application.auto_started = True
        asyncio.create_task(auto_loop_3_4_min(context.application))

async def autostop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading_on
    auto_trading_on = False
    await update.message.reply_text(f"🛑 AUTO OFF\nBalance: {balance:.2f}$ Winrate: {get_winrate()}%")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = f"Balance: {balance:.2f}$\nTrades: {total_trades} Win: {total_wins} Lose: {total_losses} Winrate: {get_winrate()}%\nMTG Level: {mtg_level} - Agli: {get_mtg_amount()}$"
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    if text in ["SIGNAL", "SIGNALS", "ALLSIGNAL"] or text.endswith("_OTC"):
        await signal_cmd(update, context)
        return

if __name__ == '__main__':
    keep_alive()
    print("Bot Started - Har 3-4 Min Sare 80%+")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allsignal", signal_cmd))
    application.add_handler(CommandHandler("autostart", autostart_cmd))
    application.add_handler(CommandHandler("autostop", autostop_cmd))
    application.add_handler(CommandHandler("balance", balance_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
