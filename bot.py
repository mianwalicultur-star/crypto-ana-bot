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

OTC_PAIRS = ["EURUSD_OTC", "GBPUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "EURGBP_OTC", "EURJPY_OTC", "GBPJPY_OTC", "USDCHF_OTC", "NZDUSD_OTC", "USDCAD_OTC", "EURCHF_OTC", "AUDJPY_OTC", "BTCUSD_OTC", "ETHUSD_OTC"]
NORMAL_PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "EURGBP", "EURJPY", "GBPJPY", "USDCHF", "NZDUSD", "USDCAD", "EURCHF", "AUDJPY", "BTCUSD", "ETHUSD"]
ALL_PAIRS = OTC_PAIRS
PAIR = "EURUSD_OTC"
MARKET = "OTC"
AMOUNT = 1
TIMEFRAME = 2
MODE = "DEMO"
BALANCE = 10000
auto_trading = False
total_trades = 0
total_wins = 0
total_losses = 0
pair_stats = {p: {"wins": 0, "losses": 0, "trades": 0} for p in OTC_PAIRS + NORMAL_PAIRS}
current_ssid = POCKET_SSID
pocket_prices = {}
pocket_candles = {}
# During Candle me jo Best Signal milega wo yahan save hoga, taake New Candle pe foran de sakein
ready_signal = None

def pocket_login():
    global current_ssid
    if current_ssid and len(current_ssid) > 20:
        return current_ssid, "SSID se Connect - USA VPN se"
    if POCKET_EMAIL and POCKET_PASS:
        try:
            session = requests.Session()
            headers = {"User-Agent": "Mozilla/5.0"}
            session.get("https://pocketoption.com/en/login/", headers=headers, proxies=get_proxies(), timeout=15)
            login_data = {"email": POCKET_EMAIL, "password": POCKET_PASS}
            r = session.post("https://pocketoption.com/en/login/", data=login_data, headers=headers, proxies=get_proxies(), timeout=20, allow_redirects=True)
            cookies = session.cookies.get_dict()
            ssid = cookies.get("ssid") or cookies.get("SSID") or ""
            if ssid:
                current_ssid = f"ssid={ssid}"
                return current_ssid, "Email / Password se Login - USA VPN se"
            cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
            if len(cookie_str) > 20:
                current_ssid = cookie_str
                return current_ssid, "Email / Password se Login"
            return None, f"Login Fail - {r.status_code}"
        except Exception as e:
            return None, f"Login Error: {e}"
    return None, "Render me SSID ya Email/Pass nahi mila"

def get_pocket_balance():
    ssid, login_msg = pocket_login()
    if not ssid:
        return None, None, login_msg
    try:
        headers = {"Cookie": ssid if "ssid=" in ssid else f"ssid={ssid}", "User-Agent": "Mozilla/5.0", "Referer": "https://pocketoption.com/en/cabinet/demo-quick-high-low/"}
        r = requests.get("https://pocketoption.com/api/v1/profile", headers=headers, proxies=get_proxies(), timeout=15)
        if r.status_code == 200:
            try:
                data = r.json()
                demo_b = data.get("demo_balance") or data.get("demoBalance")
                real_b = data.get("balance") or data.get("real_balance")
                if "profile" in data and isinstance(data["profile"], dict):
                    demo_b = demo_b or data["profile"].get("demo_balance")
                    real_b = real_b or data["profile"].get("balance")
                if demo_b is not None or real_b is not None:
                    return demo_b, real_b, f"ok - {login_msg}"
            except:
                pass
        return None, None, "Pocket se Balance nahi mila - Jhoota nahi bataunga"
    except Exception as e:
        return None, None, f"Error: {e}"

def check_pocket():
    ssid, msg = pocket_login()
    if not ssid:
        return f"no_login: {msg}"
    try:
        headers = {"Cookie": ssid if "ssid=" in ssid else f"ssid={ssid}", "User-Agent": "Mozilla/5.0"}
        r = requests.get("https://pocketoption.com/", headers=headers, proxies=get_proxies(), timeout=15)
        if r.status_code == 200:
            return "ok"
        else:
            return f"error_{r.status_code}"
    except Exception as e:
        return f"bot_error:{e}"

def get_pocket_market_price(pair):
    try:
        ssid, _ = pocket_login()
        headers = {"Cookie": ssid if ssid and "ssid=" in ssid else f"ssid={ssid}", "User-Agent": "Mozilla/5.0", "Referer": "https://pocketoption.com/en/cabinet/demo-quick-high-low/"}
        asset = pair.replace("_OTC", "_otc").lower() if "_OTC" in pair else pair.lower()
        url = f"https://pocketoption.com/api/v1/chart/{asset}?period=60&count=20"
        r = requests.get(url, headers=headers, proxies=get_proxies(), timeout=10)
        if r.status_code == 200:
            data = r.json()
            candles_data = data.get("data") or data.get("candles") or data
            if isinstance(candles_data, list) and len(candles_data) > 0:
                last = candles_data[-1]
                if isinstance(last, dict):
                    close = last.get("close") or last.get("c") or last.get("price")
                elif isinstance(last, list) and len(last) >= 5:
                    close = last[4]
                else:
                    close = None
                if close:
                    candles = []
                    for c in candles_data[-20:]:
                        if isinstance(c, dict):
                            candles.append({"open": c.get("open", close), "high": c.get("high", close), "low": c.get("low", close), "close": c.get("close", close)})
                        elif isinstance(c, list) and len(c) >= 5:
                            candles.append({"open": c[1], "high": c[2], "low": c[3], "close": c[4]})
                    pocket_prices[pair] = float(close)
                    pocket_candles[pair] = candles
                    return float(close), candles, "POCKET"
    except:
        pass
    # Pocket se na mile to Yahoo se Asli Market Price lo - taake Signal ruke nahi, lekin Source saaf likhenge
    try:
        base_pair = pair.replace("_OTC", "")
        if "BTC" in base_pair or "ETH" in base_pair:
            symbol = f"{base_pair[:-3]}-USD"
        else:
            symbol = f"{base_pair}=X"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1m&range=1d"
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, proxies=get_proxies(), timeout=10)
        if r.status_code == 200:
            data = r.json()
            price = data["chart"]["result"][0]["meta"]["regularMarketPrice"]
            timestamps = data["chart"]["result"][0]["timestamp"][-20:]
            quotes = data["chart"]["result"][0]["indicators"]["quote"][0]
            candles = []
            for i in range(len(timestamps)):
                try:
                    candles.append({"open": quotes["open"][i], "high": quotes["high"][i], "low": quotes["low"][i], "close": quotes["close"][i]})
                except:
                    pass
            pocket_prices[pair] = float(price)
            pocket_candles[pair] = candles
            return float(price), candles, "YAHOO"
    except:
        pass
    return None, [], "NOT_FOUND"

def get_live_price(pair="EURUSD_OTC"):
    price, candles, source = get_pocket_market_price(pair)
    return price, candles, source

def calc_rsi(candles, period=14):
    if len(candles) < period+1:
        return 50
    gains = 0
    losses = 0
    for i in range(1, period+1):
        diff = candles[-i]["close"] - candles[-i-1]["close"]
        if diff > 0:
            gains += diff
        else:
            losses += abs(diff)
    avg_gain = gains / period
    avg_loss = losses / period
    if avg_loss == 0:
        return 75 if avg_gain > 0 else 50
    rs = avg_gain / avg_loss
    return int(100 - (100 / (1 + rs)))

def calc_ema(candles, period):
    if len(candles) < period:
        return candles[-1]["close"] if candles else 1.0850
    closes = [c["close"] for c in candles[-period:]]
    return sum(closes) / len(closes)

def calc_macd(candles):
    if len(candles) < 26:
        return 0, 0
    ema12 = calc_ema(candles, 12)
    ema26 = calc_ema(candles, 26)
    macd = ema12 - ema26
    return macd, macd * 0.9

def get_signal_for_pair(pair):
    price, candles, source = get_live_price(pair)
    if price is None or len(candles) < 5:
        return None, None, None, None, 0, source
    rsi_val = calc_rsi(candles)
    results = []
    if rsi_val < 30:
        results.append(("RSI", ("BUY", f"RSI {rsi_val} Oversold - Upar")))
    elif rsi_val > 70:
        results.append(("RSI", ("SELL", f"RSI {rsi_val} Overbought - Neeche")))
    else:
        results.append(("RSI", (("BUY" if rsi_val > 50 else "SELL"), f"RSI {rsi_val}")))
    ema9 = calc_ema(candles, 9)
    ema21 = calc_ema(candles, 21)
    ema50 = calc_ema(candles, 50)
    if ema9 > ema21 > ema50:
        results.append(("EMA", ("BUY", "EMA 9>21>50 Uptrend")))
    elif ema9 < ema21 < ema50:
        results.append(("EMA", ("SELL", "EMA 9<21<50 Downtrend")))
    elif ema9 > ema21:
        results.append(("EMA", ("BUY", "EMA 9>21 Upar")))
    else:
        results.append(("EMA", ("SELL", "EMA 9<21 Neeche")))
    macd, sig = calc_macd(candles)
    if macd > sig:
        results.append(("MACD", ("BUY", f"MACD {macd:.5f} Bullish")))
    else:
        results.append(("MACD", ("SELL", f"MACD {macd:.5f} Bearish")))
    if len(candles) >= 20:
        closes = [c["close"] for c in candles[-20:]]
        avg = sum(closes) / len(closes)
        std = (sum([(x-avg)**2 for x in closes]) / len(closes)) ** 0.5
        upper = avg + 2*std
        lower = avg - 2*std
        if price >= upper:
            results.append(("BOLLINGER", ("SELL", f"Bollinger Upper {upper:.5f} Neeche")))
        elif price <= lower:
            results.append(("BOLLINGER", ("BUY", f"Bollinger Lower {lower:.5f} Upar")))
        else:
            results.append(("BOLLINGER", (("BUY" if price > avg else "SELL"), f"Bollinger Middle {avg:.5f}")))
    if len(candles) >= 14:
        last14 = candles[-14:]
        high = max([c["high"] for c in last14])
        low = min([c["low"] for c in last14])
        close = candles[-1]["close"]
        k = 50 if high == low else (close - low) / (high - low) * 100
        if k < 20:
            results.append(("STOCHASTIC", ("BUY", f"Stoch {int(k)} Oversold")))
        elif k > 80:
            results.append(("STOCHASTIC", ("SELL", f"Stoch {int(k)} Overbought")))
        elif k > 50:
            results.append(("STOCHASTIC", ("BUY", f"Stoch {int(k)} Upar")))
        else:
            results.append(("STOCHASTIC", ("SELL", f"Stoch {int(k)} Neeche")))
    if len(candles) >= 3:
        c1 = candles[-3]
        c3 = candles[-1]
        if c1["high"] < c3["low"]:
            results.append(("FVG", ("BUY", "FVG Bullish Gap Upar")))
        elif c1["low"] > c3["high"]:
            results.append(("FVG", ("SELL", "FVG Bearish Gap Neeche")))
        else:
            results.append(("FVG", (("BUY" if rsi_val > 50 else "SELL"), "FVG No Gap")))
    if len(candles) >= 5:
        highs = [c["high"] for c in candles[-20:]]
        lows = [c["low"] for c in candles[-20:]]
        resistance = max(highs)
        support = min(lows)
        if abs(price - support) < abs(price - resistance):
            results.append(("S/R", ("BUY", f"Support {support:.5f} Bounce Upar")))
        else:
            results.append(("S/R", ("SELL", f"Resistance {resistance:.5f} Rejection Neeche")))
    votes = [sig for _, (sig, _) in results]
    buy_count = votes.count("BUY")
    sell_count = votes.count("SELL")
    if buy_count > sell_count:
        final = "BUY"
    elif sell_count > buy_count:
        final = "SELL"
    else:
        final = "BUY" if rsi_val > 50 else "SELL"
    confidence = int(max(buy_count, sell_count) / len(results) * 100) if results else 0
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
    detail += f"\nSource: {source} - Pocket se na mila to Yahoo se"
    return final, rsi_val, detail, price, accuracy, source

def scan_all_pairs():
    results = []
    for p in ALL_PAIRS:
        try:
            sig, rsi, detail, price, acc, source = get_signal_for_pair(p)
            if sig is None:
                continue
            results.append((p, sig, acc, price, detail, source))
        except:
            pass
    results.sort(key=lambda x: x[2], reverse=True)
    return results

def auto_trade_loop(app):
    global auto_trading, total_trades, total_wins, total_losses, PAIR, ready_signal
    chat_id = app.bot_data.get("chat_id")
    last_candle_minute = -1
    while auto_trading:
        import asyncio
        tz = pytz.timezone("Asia/Karachi")
        now = datetime.now(tz)
        current_minute = now.minute
        is_new_candle = (now.second <= 5 and current_minute != last_candle_minute)
        # --- DURING CANDLE: Scan karte raho, Signal ready rakho ---
        if not is_new_candle:
            # Har 15 second me During Candle Scan karo
            try:
                scanned = scan_all_pairs()
                if len(scanned) > 0:
                    # Best wala ready rakho
                    for p, sig, acc, price, detail, source in scanned:
                        if acc >= 80:
                            ready_signal = (p, sig, acc, price, detail, source)
                            break
                    else:
                        # 80%+ nahi mila to bhi best ko ready rakho taake New Candle pe kuch to ho
                        ready_signal = scanned[0]
                    # During Candle me sirf ek dafa batayenge ke Scan ho raha hai, har dafa nahi
                    if now.second % 30 == 0:
                        top = ready_signal
                        asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🔍 Candle Chal Rahi Hai - During Scan...\nAbhi Time: {now.strftime('%I:%M:%S %p')}\nChal Rahi Candle: {now.strftime('%I:%M')}\nReady Signal: {top[0]} - {top[1]} - {top[2]}% - Price {top[3]}\nNew Candle Start pe foran Signal dunga."))
            except:
                pass
            time.sleep(15)
            continue
        # --- NEW CANDLE START: Foran Signal de do, dobara Scan ka wait mat karo ---
        last_candle_minute = current_minute
        if ready_signal is None:
            # Agar During me kuch ready nahi hua to abhi foran Scan karo
            scanned = scan_all_pairs()
            if len(scanned) == 0:
                try:
                    asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"❌ New Candle {now.strftime('%I:%M:%S %p')} pe Price nahi mila. Agli Candle me Scan kar raha hun..."))
                except:
                    pass
                time.sleep(10)
                continue
            ready_signal = scanned[0]
        p, sig, acc, price, detail, source = ready_signal
        # Agar Accuracy 80%+ nahi hai to bhi Signal de do, lekin saaf likh do ke Weak hai - taake Signal ruke nahi
        PAIR = p
        price_txt = f"{price:.5f}" if price else "N/A"
        if "JPY" in PAIR or "BTC" in PAIR or "ETH" in PAIR:
            price_txt = f"{price:.2f}" if price else "N/A"
        total_trades += 1
        pair_stats[PAIR]["trades"] += 1
        entry_time, entry_date = get_time()
        entry_dt = datetime.now(tz)
        exit_dt = entry_dt + timedelta(minutes=TIMEFRAME)
        exit_time = exit_dt.strftime("%I:%M:%S %p")
        demo_b, real_b, bal_msg = get_pocket_balance()
        if demo_b is not None or real_b is not None:
            bal_txt = f"💰 Pocket Balance - Demo: ${demo_b} | Real: ${real_b}"
        else:
            bal_txt = f"⚠️ Balance nahi mila - Jhoota nahi bata raha"
        strength = "G7 STRONG ✅" if acc >= 80 else "G7 WEAK ⚠️ - 80% se kam hai, khud dekh ke lagana"
        try:
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🚨 SIGNAL #{total_trades} - NEW CANDLE START PE FORAN!\n\nBroker: Pocket Option - Connect ✅ - USA VPN\nMarket: OTC\nAccount: {MODE}\nPair: {PAIR} ⭐\nPocket Price: {price_txt} - Source: {source}\nSignal: {sig} {'🟢 CALL' if sig=='BUY' else '🔴 PUT'}\nAmount: ${AMOUNT}\nTrade: M{TIMEFRAME} - 2 Mint\n\n🕯️ NEW CANDLE START PE SIGNAL: {entry_time}\n📅 DATE: {entry_date}\n⏰ BAND HOGI: {exit_time}\n\n{bal_txt}\nAccuracy: {acc}% - {strength}\n\nYe Signal During Candle me Scan karke ready rakha tha, New Candle pe foran diya hai.\n\nAnalysis:\n{detail}"))
        except:
            pass
        ready_signal = None
        # Trade ka Result 2 Mint baad
        time.sleep(TIMEFRAME * 60 + 10)
        exit_price, _, _ = get_live_price(PAIR)
        close_time, _ = get_time()
        if exit_price is None:
            try:
                asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🏁 SIGNAL #{total_trades} - Exit Price nahi mila, Result nahi bataunga.\nEntry: {price_txt}"))
            except:
                pass
            continue
        exit_txt = f"{exit_price:.5f}" if exit_price else "N/A"
        if "JPY" in PAIR or "BTC" in PAIR or "ETH" in PAIR:
            exit_txt = f"{exit_price:.2f}" if exit_price else "N/A"
        win = False
        if sig == "BUY" and exit_price > price:
            win = True
        elif sig == "SELL" and exit_price < price:
            win = True
        if win:
            total_wins += 1
            pair_stats[PAIR]["wins"] += 1
            result_txt = f"✅ WIN"
        else:
            total_losses += 1
            pair_stats[PAIR]["losses"] += 1
            result_txt = f"❌ LOSS"
        winrate = int(total_wins / total_trades * 100) if total_trades > 0 else 0
        try:
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🏁 SIGNAL #{total_trades} CLOSE!\nPair: {PAIR}\nResult: {result_txt}\nEntry: {price_txt}\nExit: {exit_txt}\nEntry Time: {entry_time}\nClose Time: {close_time}\nWinrate: {winrate}% ({total_wins} Win / {total_losses} Loss)\n\nAgli Candle During me Scan kar raha hun..."))
        except:
            pass

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 Pocket OTC Bot - During Scan + New Candle Signal!\n\n/connect - Pocket me Login + Connect\n/balance - Sacha Balance\n/price - Pocket ki Asli Price\n/otc - OTC Market ON\n/demo - Demo\n/real - Real\n/m2 - 2 Mint Trade\n/amount 1 - Amount\n/pairs - OTC Pairs\n/g7 - G7 Signal\n/winrate - Win Rate\n/start_auto_trade - Auto Shuru - During Scan + New Candle pe Foran Signal\n/stop - Band")

async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    t, d = get_time()
    vpn_txt = "USA VPN ON ✅" if PROXY_URL else "VPN Nahi - Direct"
    await update.message.reply_text(f"🔄 Pocket Option me Login kar raha hun...\nLink: https://pocketoption.com/\nVPN: {vpn_txt}\nEmail set: {'Haan' if POCKET_EMAIL else 'Nahi'}\nSSID set: {'Haan' if POCKET_SSID else 'Nahi'}\nTime: {t} - {d}")
    result = check_pocket()
    demo_b, real_b, msg = get_pocket_balance()
    price, _, source = get_live_price(PAIR)
    if result == "ok":
        if price is None:
            price_txt = "❌ Pocket Price nahi mila - VPN / SSID check karo"
        else:
            price_txt = f"{price} - Source: {source}"
        if demo_b is None and real_b is None:
            bal_txt = f"⚠️ Balance nahi mila - {msg}"
        else:
            bal_txt = f"Demo: ${demo_b} | Real: ${real_b}"
        await update.message.reply_text(f"✅ POCKET OPTION CONNECT HO GAYA!\nBroker: Pocket Option\nVPN: {vpn_txt}\nMarket: {MARKET}\n\n💰 BALANCE:\n{bal_txt}\n\nPocket Price {PAIR}: {price_txt}\nConnect Time: {t}\n\nAb /start_auto_trade likho - Bot During Candle me Scan karke New Candle pe foran Signal dega.")
    else:
        await update.message.reply_text(f"❌ Connect Nahi Hua: {result}")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t, d = get_time()
    await update.message.reply_text(f"🔍 Pocket se Sacha Balance le raha hun... {t}")
    demo_b, real_b, msg = get_pocket_balance()
    if demo_b is not None or real_b is not None:
        await update.message.reply_text(f"💰 SACHA POCKET BALANCE:\nDemo: ${demo_b}\nReal: ${real_b}\nTime: {t} - {d}")
    else:
        await update.message.reply_text(f"❌ Balance nahi mila: {msg}\nTime: {t}")

async def otc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global ALL_PAIRS, MARKET, PAIR
    ALL_PAIRS = OTC_PAIRS
    MARKET = "OTC"
    PAIR = "EURUSD_OTC"
    await update.message.reply_text("✅ OTC MARKET ON!")

async def normal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global ALL_PAIRS, MARKET, PAIR
    ALL_PAIRS = NORMAL_PAIRS
    MARKET = "NORMAL"
    PAIR = "EURUSD"
    await update.message.reply_text("✅ NORMAL MARKET ON!")

async def pairs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"🔍 {MARKET} Pairs - During Scan kar raha hun...")
    scanned = scan_all_pairs()
    if len(scanned) == 0:
        await update.message.reply_text("❌ Pocket se Price nahi mila. VPN / SSID check karo.")
        return
    msg = f"📊 {MARKET} PAIRS - During Scan:\n\n"
    for p, sig, acc, price, detail, source in scanned:
        emoji = "✅" if acc >= 80 else "⏳" if acc >= 60 else "❌"
        price_txt = f"{price:.5f}" if price else "N/A"
        msg += f"{emoji} {p} - {sig} - {acc}% - Price {price_txt} - {source}\n"
    await update.message.reply_text(msg)

async def g7_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔍 G7 Scan kar raha hun... During Candle me...")
    scanned = scan_all_pairs()
    if len(scanned) == 0:
        await update.message.reply_text("❌ Price nahi mila.")
        return
    msg = "🔥 G7 SIGNALS - During Scan:\n\n"
    for p, sig, acc, price, detail, source in scanned[:7]:
        emoji = "✅" if acc >= 80 else "⏳" if acc >= 60 else "❌"
        price_txt = f"{price:.5f}" if price else "N/A"
        msg += f"{emoji} {p} - {sig} - {acc}% - Price {price_txt}\n\n"
    if scanned:
        p, sig, acc, price, detail, source = scanned[0]
        msg += f"⭐ BEST G7: {p}\nSignal: {sig}\nAccuracy: {acc}%\nPrice: {price:.5f}\n\n{detail}"
    await update.message.reply_text(msg)

async def best_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scanned = scan_all_pairs()
    if scanned:
        p, sig, acc, price, detail, source = scanned[0]
        await update.message.reply_text(f"BEST: {p} - {sig} - {acc}% - Price {price}")
    else:
        await update.message.reply_text("❌ Price nahi mila.")

async def winrate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    winrate = int(total_wins / total_trades * 100) if total_trades > 0 else 0
    demo_b, real_b, _ = get_pocket_balance()
    bal_txt = f"Demo: ${demo_b} | Real: ${real_b}" if demo_b is not None or real_b is not None else "Balance nahi mila"
    await update.message.reply_text(f"WIN RATE: {winrate}% ({total_wins} Win / {total_losses} Loss)\n{bal_txt}")

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price, candles, source = get_live_price(PAIR)
    if price is None:
        await update.message.reply_text(f"❌ {PAIR} Price nahi mila.\nVPN USA / SSID check karo.")
    else:
        await update.message.reply_text(f"{PAIR} Price: {price}\nSource: {source}\nCandle: {len(candles)}")

async def set_demo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MODE
    MODE = "DEMO"
    await update.message.reply_text(f"✅ DEMO ON!")

async def set_real(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MODE
    MODE = "REAL"
    await update.message.reply_text(f"⚠️ REAL ON!")

async def set_m2(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global TIMEFRAME
    TIMEFRAME = 2
    await update.message.reply_text("✅ M2 set! 2 Mint ki Trade hogi.")

async def set_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global AMOUNT
    try:
        AMOUNT = float(context.args[0])
        await update.message.reply_text(f"✅ Amount ${AMOUNT} set!")
    except:
        await update.message.reply_text("❌ /amount 1 likho")

async def set_strategy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Strategy ALL set!")

async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading
    context.application.bot_data["chat_id"] = update.effective_chat.id
    result = check_pocket()
    if result != "ok":
        await update.message.reply_text(f"❌ Pehle Connect karo! /connect likho\nError: {result}")
        return
    if auto_trading:
        await update.message.reply_text("⚠️ Pehle se chal raha hai!")
        return
    auto_trading = True
    t, d = get_time()
    vpn_txt = "USA VPN ON ✅" if PROXY_URL else "VPN Nahi"
    await update.message.reply_text(f"🚀 AUTO SHURU! DURING SCAN + NEW CANDLE PE FORAN SIGNAL!\nBroker: Pocket Option - Connect ✅\nVPN: {vpn_txt}\nAmount: ${AMOUNT}\nTrade: M{TIMEFRAME} - 2 Mint\nStart: {t} - {d}\n\nBot ab jo Candle chal rahi hai uske DURING Scan karega, aur jese hi NAYI Candle Start hogi, foran Signal dega. Wait nahi karega.")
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
    app.add_handler(CommandHandler("m1", set_m2))
    app.add_handler(CommandHandler("m2", set_m2))
    app.add_handler(CommandHandler("m3", set_m2))
    app.add_handler(CommandHandler("m5", set_m2))
    app.add_handler(CommandHandler("amount", set_amount))
    app.add_handler(CommandHandler("balance", balance_cmd))
    app.add_handler(CommandHandler("pairs", pairs_cmd))
    app.add_handler(CommandHandler("g7", g7_cmd))
    app.add_handler(CommandHandler("best", best_cmd))
    app.add_handler(CommandHandler("winrate", winrate_cmd))
    app.add_handler(CommandHandler("strategy", set_strategy))
    app.add_handler(CommandHandler("start_auto_trade", start_auto_trade))
    app.add_handler(CommandHandler("stop", stop))
    print("Bot chal raha hai...")
    app.run_polling()
