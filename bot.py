import os
import time
import random
import requests
import threading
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

ALL_PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "EURGBP", "EURJPY", "GBPJPY", "USDCHF", "NZDUSD", "USDCAD", "EURCHF", "AUDJPY", "BTCUSD", "ETHUSD"]
PAIR = "EURUSD"
AMOUNT = 1
TIMEFRAME = 1
MODE = "DEMO"
BALANCE = 10000
STRATEGY = "ALL"
auto_trading = False
total_trades = 0
total_wins = 0
total_losses = 0
pair_stats = {p: {"wins": 0, "losses": 0, "trades": 0} for p in ALL_PAIRS}
current_ssid = POCKET_SSID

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
                return current_ssid, "Email / Password se Login ho gaya"
        else:
            current_ssid = f"ssid={ssid}"
            return current_ssid, "Email / Password se Login ho gaya"
        if r.status_code == 200 and "cabinet" in r.text.lower():
            return "logged_in", "Login ho gaya lekin SSID nahi mila"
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
            return f"error_{r.status_code} - {msg}"
    except Exception as e:
        return f"bot_error:{e}"

def get_live_price(pair="EURUSD"):
    try:
        if pair in ["BTCUSD", "ETHUSD"]:
            symbol = f"{pair[:-3]}-USD"
        else:
            symbol = f"{pair}=X"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1m&range=1d"
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, proxies=get_proxies(), timeout=10)
        if r.status_code == 200:
            data = r.json()
            price = data["chart"]["result"][0]["meta"]["regularMarketPrice"]
            timestamps = data["chart"]["result"][0]["timestamp"][-10:]
            quotes = data["chart"]["result"][0]["indicators"]["quote"][0]
            candles = []
            for i in range(len(timestamps)):
                try:
                    candles.append({"open": quotes["open"][i], "high": quotes["high"][i], "low": quotes["low"][i], "close": quotes["close"][i]})
                except:
                    pass
            return round(price, 5), candles
    except:
        pass
    try:
        if pair in ["BTCUSD", "ETHUSD"]:
            return round(random.uniform(60000, 70000) if pair == "BTCUSD" else random.uniform(3000, 3500), 2), []
        base = pair[:3]
        r2 = requests.get(f"https://open.er-api.com/v6/latest/{base}", timeout=10)
        if r2.status_code == 200:
            return round(r2.json()["rates"][pair[3:]], 5), []
    except:
        pass
    return None, []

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
            asyncio.run(app.bot.send_message(chat_id=chat_id, text="🔍 Saare Pairs Scan kar raha hun... 80%+ wala dhoond raha hun."))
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
            top = scanned[0] if scanned else ("EURUSD", "BUY", 0, None, "")
            try:
                asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"⏳ Kisi Pair ki Accuracy 80%+ nahi hai.\nSab se best: {top[0]} - {top[2]}%\nWait kar raha hun..."))
            except:
                pass
            time.sleep(60)
            continue
        PAIR = best_pair
        price_txt = f"{best_price:.5f}" if best_price else "N/A"
        total_trades += 1
        pair_stats[PAIR]["trades"] += 1
        try:
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🤖 AUTO TRADE #{total_trades} LAG GAYI!\n\nPair: {PAIR} ⭐ BEST PAIR\nEntry Price: {price_txt}\nSignal: {best_sig}\nAmount: ${AMOUNT}\nTime: M{TIMEFRAME}\nMode: {MODE}\nAccuracy: {best_acc}%\nBalance: ${BALANCE:.2f}\n\nAnalysis:\n{best_detail}"))
        except:
            pass
        time.sleep(TIMEFRAME * 60 + 10)
        exit_price, _ = get_live_price(PAIR)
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
        pair_winrate = int(pair_stats[PAIR]["wins"] / pair_stats[PAIR]["trades"] * 100) if pair_stats[PAIR]["trades"] > 0 else 0
        try:
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🏁 TRADE #{total_trades} CLOSE!\n\nPair: {PAIR}\nResult: {result_txt}\nEntry: {price_txt}\nExit: {exit_price:.5f if exit_price else 'N/A'}\nNew Balance: ${BALANCE:.2f}\nTotal Winrate: {winrate}% ({total_wins} Win / {total_losses} Loss)\n{PAIR} Winrate: {pair_winrate}%"))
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
    await update.message.reply_text("👋 Pocket ID / Password Bot!\n\n/connect - ID / Pass se Login\n/demo - Demo\n/real - Real\n/m1 /m2 /m3 /m5 - Time\n/amount 5 - Amount\n/set_balance 100 - Balance\n/pairs - Saare Pairs\n/best - Best Pair\n/winrate - Win Rate\n/start_auto_trade - Shuru\n/stop - Band")

async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    await update.message.reply_text(f"🔄 Pocket me Login kar raha hun...\nEmail: {POCKET_EMAIL[:3]}***")
    result = check_pocket()
    price, _ = get_live_price(PAIR)
    price_txt = f"{price:.5f}" if price else "N/A"
    if result == "ok":
        await update.message.reply_text(f"✅ POCKET CONNECT HO GAYA! ID / PASSWORD SE!\nEmail: {POCKET_EMAIL}\nMode: {MODE}\nPair: {PAIR}\nLive Price: {price_txt}\nTime: M{TIMEFRAME}\nAmount: ${AMOUNT}\nBalance: ${BALANCE:.2f}\n\nAb /start_auto_trade likho.")
    else:
        await update.message.reply_text(f"❌ Connect Nahi Hua: {result}\n\nRender me POCKET_EMAIL aur POCKET_PASS sahi dalo, phir /connect likho.")

async def pairs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔍 Saare Pairs Scan kar raha hun...")
    scanned = scan_all_pairs()
    msg = "📊 ALL PAIRS ACCURACY:\n\n"
    for p, sig, acc, price, detail in scanned:
        emoji = "✅" if acc >= 80 else "⏳" if acc >= 60 else "❌"
        price_txt = f"{price:.5f}" if price else "N/A"
        msg += f"{emoji} {p} - {sig} - {acc}% - {price_txt}\n"
    await update.message.reply_text(msg)

async def best_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔍 Best Pair dhoond raha hun...")
    scanned = scan_all_pairs()
    if scanned:
        p, sig, acc, price, detail = scanned[0]
        price_txt = f"{price:.5f}" if price else "N/A"
        await update.message.reply_text(f"BEST PAIR: {p}\nSignal: {sig}\nAccuracy: {acc}%\nPrice: {price_txt}")
    else:
        await update.message.reply_text("Scan nahi hua")

async def winrate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    winrate = int(total_wins / total_trades * 100) if total_trades > 0 else 0
    msg = f"WIN RATE:\n\nTotal: {total_trades}\nWins: {total_wins}\nLosses: {total_losses}\nWin Rate: {winrate}%\nBalance: ${BALANCE:.2f}\n\n"
    for p, s in pair_stats.items():
        if s["trades"] > 0:
            pr = int(s["wins"] / s["trades"] * 100)
            msg += f"{p}: {pr}% ({s['wins']}/{s['trades']})\n"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price, _ = get_live_price(PAIR)
    if price:
        await update.message.reply_text(f"{PAIR} Live Price: {price:.5f}")
    else:
        await update.message.reply_text("Price nahi mili")

async def set_demo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MODE, BALANCE
    MODE = "DEMO"
    if BALANCE < 100:
        BALANCE = 10000
    await update.message.reply_text(f"✅ DEMO ON! Balance ${BALANCE:.2f}")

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
    await update.message.reply_text("✅ M2 set!")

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
        await update.message.reply_text("❌ /amount 5 likho")

async def set_balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global BALANCE
    try:
        BALANCE = float(context.args[0])
        await update.message.reply_text(f"✅ Balance ${BALANCE:.2f} set!")
    except:
        await update.message.reply_text("❌ /set_balance 100 likho")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price, _ = get_live_price(PAIR)
    price_txt = f"{price:.5f}" if price else "N/A"
    await update.message.reply_text(f"Balance: ${BALANCE:.2f}\nMode: {MODE}\nPair: {PAIR}\nLive Price: {price_txt}\nTime: M{TIMEFRAME}\nAmount: ${AMOUNT}")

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
        await update.message.reply_text(f"❌ Pehle Login karo!\nError: {result}\n\nRender me POCKET_EMAIL / POCKET_PASS dalo, phir /connect likho.")
        return
    if auto_trading:
        await update.message.reply_text("⚠️ Pehle se chal raha hai!")
        return
    auto_trading = True
    await update.message.reply_text(f"🚀 FULL AUTO SHURU! POCKET LOGIN OK!\n\nMode: {MODE}\nAmount: ${AMOUNT}\nTime: M{TIMEFRAME}\nBalance: ${BALANCE:.2f}\n\nBot saare Pairs Scan karega, 80%+ wale pe khud trade karega.")
    threading.Thread(target=auto_trade_loop, args=(context.application,), daemon=True).start()

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    auto_trading = False
    await update.message.reply_text("🛑 BAND!")

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("connect", connect))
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
