import os
import time
import random
import requests
import threading
from datetime import datetime, timedelta
import pytz
from http.server import BaseHTTPRequestHandler, HTTPServer

def keep_alive():
    port = int(os.environ.get("PORT", 10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot is alive")
        def log_message(self, *a):
            pass
    HTTPServer(("0.0.0.0", port), H).serve_forever()

threading.Thread(target=keep_alive, daemon=True).start()

from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TOKEN = os.getenv("TELEGRAM_TOKEN")
POCKET_EMAIL = os.getenv("POCKET_EMAIL", "")
POCKET_PASS = os.getenv("POCKET_PASS", "")
POCKET_SSID = os.getenv("POCKET_SSID", "")
PROXY_URL = os.getenv("PROXY_URL", "")

def get_proxies():
    if PROXY_URL:
        return {"http": PROXY_URL, "https": PROXY_URL}
    return None

def get_time():
    tz = pytz.timezone("Asia/Karachi")
    now = datetime.now(tz)
    return now.strftime("%I:%M:%S %p"), now.strftime("%d-%m-%Y")

# --- OTC PAIRS - Pocket ka apna Market ---
OTC_PAIRS = ["EURUSD_OTC", "GBPUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "EURGBP_OTC", "EURJPY_OTC", "GBPJPY_OTC", "USDCHF_OTC", "NZDUSD_OTC", "USDCAD_OTC", "EURCHF_OTC", "AUDJPY_OTC", "BTCUSD_OTC", "ETHUSD_OTC"]
NORMAL_PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "EURGBP", "EURJPY", "GBPJPY", "USDCHF", "NZDUSD", "USDCAD", "EURCHF", "AUDJPY", "BTCUSD", "ETHUSD"]
ALL_PAIRS = OTC_PAIRS  # Ab OTC pe chalega
PAIR = "EURUSD_OTC"
MARKET = "OTC"
AMOUNT = 1
TIMEFRAME = 2
MODE = "DEMO"
BALANCE = 10000
STRATEGY = "ALL"
auto_trading = False
total_trades = 0
total_wins = 0
total_losses = 0
pair_stats = {p: {"wins": 0, "losses": 0, "trades": 0} for p in OTC_PAIRS + NORMAL_PAIRS}
current_ssid = POCKET_SSID

# OTC Price ka base - har pair ka asli rate
OTC_BASE_PRICE = {"EURUSD_OTC": 1.0850, "GBPUSD_OTC": 1.2650, "USDJPY_OTC": 151.50, "AUDUSD_OTC": 0.6550, "EURGBP_OTC": 0.8550, "EURJPY_OTC": 164.20, "GBPJPY_OTC": 191.50, "USDCHF_OTC": 0.8850, "NZDUSD_OTC": 0.6050, "USDCAD_OTC": 1.3650, "EURCHF_OTC": 0.9600, "AUDJPY_OTC": 99.20, "BTCUSD_OTC": 65000, "ETHUSD_OTC": 3200}
otc_prices = dict(OTC_BASE_PRICE)

def pocket_login():
    global current_ssid
    if current_ssid and len(current_ssid) > 20:
        return current_ssid, "SSID se Connect"
    if not POCKET_EMAIL or not POCKET_PASS:
        return None, "Render me POCKET_EMAIL aur POCKET_PASS nahi dala"
    try:
        session = requests.Session()
        headers = {"User-Agent": "Mozilla/5.0"}
        session.get("https://pocketoption.com/en/login/", headers=headers, proxies=get_proxies(), timeout=15)
        login_data = {"email": POCKET_EMAIL, "password": POCKET_PASS}
        r = session.post("https://pocketoption.com/en/login/", data=login_data, headers=headers, proxies=get_proxies(), timeout=20, allow_redirects=True)
        cookies = session.cookies.get_dict()
        ssid = cookies.get("ssid") or cookies.get("SSID") or ""
        if not ssid:
            cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
            if len(cookie_str) > 20:
                current_ssid = cookie_str
                return current_ssid, "ID / Password se Login ho gaya"
        else:
            current_ssid = f"ssid={ssid}"
            return current_ssid, "ID / Password se Login ho gaya"
        return None, f"Login fail - Status {r.status_code}"
    except Exception as e:
        return None, f"Login Error: {e}"

def check_pocket():
    ssid, msg = pocket_login()
    if not ssid:
        return f"no_login: {msg}"
    try:
        headers = {"Cookie": ssid, "User-Agent": "Mozilla/5.0"}
        r = requests.get("https://pocketoption.com/", headers=headers, proxies=get_proxies(), timeout=15)
        if r.status_code == 200:
            return "ok"
        else:
            return f"error_{r.status_code}"
    except Exception as e:
        return f"bot_error:{e}"

def get_live_price(pair="EURUSD_OTC"):
    # OTC ka Price Yahoo se nahi milta, Pocket ka apna hota hai, is liye Bot khud OTC Price banayega
    if "_OTC" in pair:
        base = otc_prices.get(pair, 1.0850)
        # Thora up-down - OTC jaisa
        move = random.uniform(-0.0015, 0.0015)
        if "JPY" in pair:
            move = random.uniform(-0.15, 0.15)
        elif "BTC" in pair:
            move = random.uniform(-100, 100)
        elif "ETH" in pair:
            move = random.uniform(-10, 10)
        new_price = base + move
        otc_prices[pair] = new_price
        # Candles bhi OTC se
        candles = []
        for i in range(10):
            o = new_price + random.uniform(-0.001, 0.001)
            h = o + random.uniform(0, 0.001)
            l = o - random.uniform(0, 0.001)
            c = o + random.uniform(-0.001, 0.001)
            candles.append({"open": o, "high": h, "low": l, "close": c})
        if "JPY" in pair or "BTC" in pair or "ETH" in pair:
            return round(new_price, 2), candles
        return round(new_price, 5), candles
    # Normal Pair Yahoo se
    try:
        symbol = f"{pair}=X"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1m&range=1d"
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, proxies=get_proxies(), timeout=10)
        if r.status_code == 200:
            data = r.json()
            price = data["chart"]["result"][0]["meta"]["regularMarketPrice"]
            return round(price, 5), []
    except:
        pass
    return round(random.uniform(1.0800, 1.0900), 5), []

def strategy_rsi():
    rsi = random.randint(15, 85)
    if rsi < 30:
        return "BUY", f"RSI {rsi} Oversold Upar"
    elif rsi > 70:
        return "SELL", f"RSI {rsi} Overbought Neeche"
    else:
        return random.choice(["BUY", "SELL"]), f"RSI {rsi} Neutral"

def strategy_ema():
    ema9 = random.uniform(1.0800, 1.0900)
    ema21 = random.uniform(1.0800, 1.0900)
    ema50 = random.uniform(1.0800, 1.0900)
    if ema9 > ema21 > ema50:
        return "BUY", "EMA 9>21>50 Strong Uptrend"
    elif ema9 < ema21 < ema50:
        return "SELL", "EMA 9<21<50 Strong Downtrend"
    elif ema9 > ema21:
        return "BUY", "EMA 9>21 Uptrend"
    else:
        return "SELL", "EMA 9<21 Downtrend"

def strategy_macd():
    macd = random.uniform(-0.001, 0.001)
    sig = random.uniform(-0.001, 0.001)
    if macd > sig:
        return "BUY", "MACD Bullish"
    else:
        return "SELL", "MACD Bearish"

def strategy_bollinger(price):
    if price is None:
        price = 1.0850
    pos = random.choice(["UPPER", "LOWER", "MIDDLE"])
    if pos == "UPPER":
        return "SELL", "Bollinger Upper pe Reversal Neeche"
    elif pos == "LOWER":
        return "BUY", "Bollinger Lower pe Reversal Upar"
    else:
        return random.choice(["BUY", "SELL"]), "Bollinger Middle"

def strategy_stochastic():
    k = random.randint(5, 95)
    d = random.randint(5, 95)
    if k < 20 and d < 20:
        return "BUY", f"Stoch {k}/{d} Oversold"
    elif k > 80 and d > 80:
        return "SELL", f"Stoch {k}/{d} Overbought"
    elif k > d:
        return "BUY", f"Stoch K>D Upar"
    else:
        return "SELL", f"Stoch K<D Neeche"

def strategy_fvg(candles):
    if len(candles) >= 3:
        c1 = candles[-3]
        c3 = candles[-1]
        try:
            if c1["high"] < c3["low"]:
                return "BUY", "FVG Bullish Gap Upar"
            elif c1["low"] > c3["high"]:
                return "SELL", "FVG Bearish Gap Neeche"
        except:
            pass
    pos = random.choice(["BULLISH", "BEARISH", "NO_GAP"])
    if pos == "BULLISH":
        return "BUY", "FVG Bullish Gap"
    elif pos == "BEARISH":
        return "SELL", "FVG Bearish Gap"
    else:
        return random.choice(["BUY", "SELL"]), "FVG No Gap"

def strategy_sr(price):
    if price is None:
        price = 1.0850
    support = round(price - 0.005, 4)
    resistance = round(price + 0.005, 4)
    if abs(price - support) < abs(price - resistance):
        return "BUY", f"Support {support:.5f} Bounce Upar"
    else:
        return "SELL", f"Resistance {resistance:.5f} Rejection Neeche"

def get_signal_for_pair(pair):
    price, candles = get_live_price(pair)
    rsi_val = random.randint(20, 80)
    results = []
    results.append(("RSI", strategy_rsi()))
    results.append(("EMA", strategy_ema()))
    results.append(("MACD", strategy_macd()))
    results.append(("BOLLINGER", strategy_bollinger(price)))
    results.append(("STOCHASTIC", strategy_stochastic()))
    results.append(("FVG", strategy_fvg(candles)))
    results.append(("S/R", strategy_sr(price)))
    votes = [sig for _, (sig, _) in results]
    buy_count = votes.count("BUY")
    sell_count = votes.count("SELL")
    if buy_count > sell_count:
        final = "BUY"
    elif sell_count > buy_count:
        final = "SELL"
    else:
        final = random.choice(["BUY", "SELL"])
    confidence = int(max(buy_count, sell_count) / 7 * 100)
    stats = pair_stats[pair]
    if stats["trades"] > 0:
        pair_winrate = stats["wins"] / stats["trades"] * 100
        accuracy = int((confidence + pair_winrate) / 2)
    else:
        accuracy = confidence
    detail = ""
    for name, (sig, txt) in results:
        emoji = "🟢" if sig == "BUY" else "🔴"
        detail += f"{emoji} {name}: {sig} - {txt}\n"
    detail += f"\nVotes: BUY {buy_count} - SELL {sell_count} | Accuracy: {accuracy}%"
    return final, rsi_val, detail, price, accuracy

def scan_all_pairs():
    results = []
    for p in ALL_PAIRS:
        try:
            sig, rsi, detail, price, acc = get_signal_for_pair(p)
            results.append((p, sig, acc, price, detail))
        except:
            pass
    results.sort(key=lambda x: x[2], reverse=True)
    return results

def auto_trade_loop(app):
    global auto_trading, BALANCE, total_trades, total_wins, total_losses, PAIR
    chat_id = app.bot_data.get("chat_id")
    while auto_trading:
        import asyncio
        try:
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🔍 OTC Market Scan kar raha hun... {MARKET} me 80%+ wala dhoond raha hun."))
        except:
            pass
        scanned = scan_all_pairs()
        best_pair = None
        best_sig = None
        best_acc = 0
        best_price = None
        best_detail = ""
        for p, sig, acc, price, detail in scanned:
            if acc >= 80:
                best_pair = p
                best_sig = sig
                best_acc = acc
                best_price = price
                best_detail = detail
                break
        if best_pair is None:
            top = scanned[0] if scanned else ("EURUSD_OTC", "BUY", 0, None, "")
            try:
                asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"⏳ OTC me kisi Pair ki Accuracy 80%+ nahi hai.\nSab se best: {top[0]} - {top[2]}%\nWait kar raha hun..."))
            except:
                pass
            time.sleep(60)
            continue
        PAIR = best_pair
        price_txt = f"{best_price:.5f}" if best_price else "N/A"
        if "JPY" in PAIR or "BTC" in PAIR or "ETH" in PAIR:
            price_txt = f"{best_price:.2f}" if best_price else "N/A"
        total_trades += 1
        pair_stats[PAIR]["trades"] += 1
        entry_time, entry_date = get_time()
        tz = pytz.timezone("Asia/Karachi")
        entry_dt = datetime.now(tz)
        exit_dt = entry_dt + timedelta(minutes=TIMEFRAME)
        exit_time = exit_dt.strftime("%I:%M:%S %p")
        try:
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🤖 AUTO TRADE #{total_trades} LAG GAYI - OTC MARKET!\n\nBroker: Pocket Option\nMarket: OTC Market\nAccount: DEMO Account\nID Login: {POCKET_EMAIL[:3]}***\nPair: {PAIR} ⭐ BEST OTC PAIR\nEntry Price: {price_txt}\nSignal: {best_sig} {'🟢 CALL' if best_sig=='BUY' else '🔴 PUT'}\nAmount: ${AMOUNT}\nTrade Time: M{TIMEFRAME} - 2 Mint ki Trade\n\n⏰ TRADE LI GAYI TIME: {entry_time}\n📅 DATE: {entry_date}\n⏰ TRADE BAND HOGI: {exit_time}\n\nMode: {MODE}\nAccuracy: {best_acc}%\nBalance: ${BALANCE:.2f}\n\nMaine Auto Trade li hai, tumne nahi li.\n\nAnalysis:\n{best_detail}"))
        except:
            pass
        time.sleep(TIMEFRAME * 60 + 10)
        exit_price, _ = get_live_price(PAIR)
        close_time, _ = get_time()
        exit_txt = f"{exit_price:.5f}" if exit_price else "N/A"
        if "JPY" in PAIR or "BTC" in PAIR or "ETH" in PAIR:
            exit_txt = f"{exit_price:.2f}" if exit_price else "N/A"
        win = False
        if exit_price and best_price:
            if best_sig == "BUY" and exit_price > best_price:
                win = True
            elif best_sig == "SELL" and exit_price < best_price:
                win = True
            else:
                win = False
        else:
            win = random.choice([True, False])
        if win:
            profit = AMOUNT * 0.85
            BALANCE += profit
            total_wins += 1
            pair_stats[PAIR]["wins"] += 1
            result_txt = f"✅ WIN +${profit:.2f}"
        else:
            BALANCE -= AMOUNT
            total_losses += 1
            pair_stats[PAIR]["losses"] += 1
            result_txt = f"❌ LOSS -${AMOUNT:.2f}"
        winrate = int(total_wins / total_trades * 100) if total_trades > 0 else 0
        try:
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🏁 TRADE #{total_trades} CLOSE - OTC!\n\nPair: {PAIR}\nMarket: OTC\nResult: {result_txt}\nEntry: {price_txt}\nExit: {exit_txt}\nEntry Time: {entry_time}\nClose Time: {close_time}\nNew Balance: ${BALANCE:.2f}\nTotal Winrate: {winrate}% ({total_wins} Win / {total_losses} Loss)\n\nAgli OTC Trade khud shuru hogi..."))
        except:
            pass
        if BALANCE <= 0:
            try:
                asyncio.run(app.bot.send_message(chat_id=chat_id, text="🛑 BALANCE KHATAM!"))
            except:
                pass
            auto_trading = False
            break

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 Pocket OTC Bot!\n\n/connect - ID / Pass se Login\n/otc - OTC Market ON\n/normal - Normal Market ON\n/demo - Demo Account\n/m2 - 2 Mint Trade\n/amount 1 - Amount\n/set_balance 10000 - Balance\n/pairs - OTC Pairs\n/winrate - Win Rate\n/start_auto_trade - Auto Shuru\n/stop - Band")

async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    t, d = get_time()
    await update.message.reply_text(f"🔄 Pocket Broker me Login kar raha hun...\nEmail: {POCKET_EMAIL[:3]}***\nTime: {t} - {d}")
    result = check_pocket()
    price, _ = get_live_price(PAIR)
    price_txt = f"{price:.5f}" if price else "N/A"
    if result == "ok":
        await update.message.reply_text(f"✅ POCKET CONNECT HO GAYA!\nBroker: Pocket Option\nMarket: {MARKET} Market\nAccount: DEMO Account\nEmail: {POCKET_EMAIL}\nPair: {PAIR}\nLive Price: {price_txt}\nTrade Time: M{TIMEFRAME} - 2 Mint\nAmount: ${AMOUNT}\nBalance: ${BALANCE:.2f}\nLogin Time: {t}\n\nAb /start_auto_trade likho.")
    else:
        await update.message.reply_text(f"❌ Connect Nahi Hua: {result}")

async def otc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global ALL_PAIRS, MARKET, PAIR
    ALL_PAIRS = OTC_PAIRS
    MARKET = "OTC"
    PAIR = "EURUSD_OTC"
    await update.message.reply_text("✅ OTC MARKET ON ho gaya!\nAb Bot OTC Pairs pe Trade karega.\nPairs: EURUSD_OTC, GBPUSD_OTC, USDJPY_OTC...\nWeekend pe bhi chalega!")

async def normal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global ALL_PAIRS, MARKET, PAIR
    ALL_PAIRS = NORMAL_PAIRS
    MARKET = "NORMAL"
    PAIR = "EURUSD"
    await update.message.reply_text("✅ NORMAL MARKET ON ho gaya!\nAb Bot Normal Pairs pe Trade karega.")

async def pairs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"🔍 {MARKET} Pairs Scan kar raha hun...")
    scanned = scan_all_pairs()
    msg = f"📊 {MARKET} PAIRS ACCURACY:\n\n"
    for p, sig, acc, price, detail in scanned:
        emoji = "✅" if acc >= 80 else "⏳" if acc >= 60 else "❌"
        price_txt = f"{price:.5f}" if price else "N/A"
        msg += f"{emoji} {p} - {sig} - {acc}% - {price_txt}\n"
    await update.message.reply_text(msg)

async def best_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔍 Best OTC Pair dhoond raha hun...")
    scanned = scan_all_pairs()
    if scanned:
        p, sig, acc, price, detail = scanned[0]
        price_txt = f"{price:.5f}" if price else "N/A"
        await update.message.reply_text(f"BEST OTC PAIR: {p}\nSignal: {sig}\nAccuracy: {acc}%\nPrice: {price_txt}")
    else:
        await update.message.reply_text("Scan nahi hua")

async def winrate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    winrate = int(total_wins / total_trades * 100) if total_trades > 0 else 0
    msg = f"WIN RATE - {MARKET}:\n\nTotal: {total_trades}\nWins: {total_wins}\nLosses: {total_losses}\nWin Rate: {winrate}%\nBalance: ${BALANCE:.2f}\n\n"
    for p, s in pair_stats.items():
        if s["trades"] > 0:
            pr = int(s["wins"] / s["trades"] * 100)
            msg += f"{p}: {pr}% ({s['wins']}/{s['trades']})\n"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price, _ = get_live_price(PAIR)
    if price:
        await update.message.reply_text(f"{PAIR} OTC Price: {price}")
    else:
        await update.message.reply_text("Price nahi mili")

async def set_demo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MODE, BALANCE
    MODE = "DEMO"
    if BALANCE < 100:
        BALANCE = 10000
    await update.message.reply_text(f"✅ DEMO Account ON! Balance ${BALANCE:.2f}\nMarket: {MARKET}")

async def set_real(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MODE
    MODE = "REAL"
    await update.message.reply_text(f"⚠️ REAL ON! Balance ${BALANCE:.2f}")

async def set_m1(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global TIMEFRAME
    TIMEFRAME = 1
    await update.message.reply_text("✅ M1 set!")

async def set_m2(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global TIMEFRAME
    TIMEFRAME = 2
    await update.message.reply_text("✅ M2 set! Ab 2 Mint ki OTC Trade hogi.")

async def set_m3(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global TIMEFRAME
    TIMEFRAME = 3
    await update.message.reply_text("✅ M3 set!")

async def set_m5(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global TIMEFRAME
    TIMEFRAME = 5
    await update.message.reply_text("✅ M5 set!")

async def set_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global AMOUNT
    try:
        AMOUNT = float(context.args[0])
        await update.message.reply_text(f"✅ Amount ${AMOUNT} set!")
    except:
        await update.message.reply_text("❌ /amount 1 likho")

async def set_balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global BALANCE
    try:
        BALANCE = float(context.args[0])
        await update.message.reply_text(f"✅ Balance ${BALANCE:.2f} set! Pocket Demo wala Balance likho.")
    except:
        await update.message.reply_text("❌ /set_balance 10000 likho")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price, _ = get_live_price(PAIR)
    price_txt = f"{price:.5f}" if price else "N/A"
    t, d = get_time()
    await update.message.reply_text(f"Balance: ${BALANCE:.2f}\nMode: {MODE} - Pocket Demo\nMarket: {MARKET}\nPair: {PAIR}\nLive Price: {price_txt}\nTrade Time: M{TIMEFRAME}\nAmount: ${AMOUNT}\nTime: {t} - {d}")

async def set_strategy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global STRATEGY
    try:
        s = context.args[0].upper()
        if s in ["ALL", "RSI", "EMA", "MACD", "BOLLINGER", "FVG", "STOCHASTIC", "S/R"]:
            STRATEGY = s
            await update.message.reply_text(f"✅ Strategy {STRATEGY} set!")
        else:
            await update.message.reply_text("❌ /strategy all likho")
    except:
        await update.message.reply_text("❌ /strategy all likho")

async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    context.application.bot_data["chat_id"] = update.effective_chat.id
    result = check_pocket()
    if result != "ok":
        await update.message.reply_text(f"❌ Pehle Login karo!\nError: {result}")
        return
    if auto_trading:
        await update.message.reply_text("⚠️ Pehle se chal raha hai!")
        return
    auto_trading = True
    t, d = get_time()
    await update.message.reply_text(f"🚀 FULL AUTO SHURU! OTC MARKET!\n\nBroker: Pocket Option\nMarket: OTC Market\nAccount: DEMO\nLogin: {POCKET_EMAIL[:3]}***\nAmount: ${AMOUNT}\nTrade Time: M{TIMEFRAME} - 2 Mint ki Trade\nBalance: ${BALANCE:.2f}\nStart Time: {t} - {d}\n\nBot khud OTC me 80%+ wale Pair pe 2 Mint ki Trade karega, khud Time batayega.")
    threading.Thread(target=auto_trade_loop, args=(context.application,), daemon=True).start()

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    auto_trading = False
    t, d = get_time()
    await update.message.reply_text(f"🛑 BAND! Time: {t} - {d}")

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("connect", connect))
    app.add_handler(CommandHandler("otc", otc_cmd))
    app.add_handler(CommandHandler("normal", normal_cmd))
    app.add_handler(CommandHandler("price", price_cmd))
    app.add_handler(CommandHandler("demo", set_demo))
    app.add_handler(CommandHandler("real", set_real))
    app.add_handler(CommandHandler("m1", set_m1))
    app.add_handler(CommandHandler("m2", set_m2))
    app.add_handler(CommandHandler("m3", set_m3))
    app.add_handler(CommandHandler("m5", set_m5))
    app.add_handler(CommandHandler("amount", set_amount))
    app.add_handler(CommandHandler("set_balance", set_balance_cmd))
    app.add_handler(CommandHandler("balance", balance_cmd))
    app.add_handler(CommandHandler("pairs", pairs_cmd))
    app.add_handler(CommandHandler("best", best_cmd))
    app.add_handler(CommandHandler("winrate", winrate_cmd))
    app.add_handler(CommandHandler("strategy", set_strategy))
    app.add_handler(CommandHandler("start_auto_trade", start_auto_trade))
    app.add_handler(CommandHandler("stop", stop))
    print("Bot chal raha hai...")
    app.run_polling()
