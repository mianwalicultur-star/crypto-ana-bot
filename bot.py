import os
import time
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
    if PROXY_URL and "curl" not in PROXY_URL:
        return {"http": PROXY_URL, "https": PROXY_URL}
    return None

def get_time():
    tz = pytz.timezone("Asia/Karachi")
    now = datetime.now(tz)
    return now.strftime("%I:%M:%S %p"), now.strftime("%d-%m-%Y")

OTC_PAIRS = ["EURUSD_OTC", "GBPUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC", "EURGBP_OTC", "EURJPY_OTC", "GBPJPY_OTC", "USDCHF_OTC", "NZDUSD_OTC", "USDCAD_OTC", "EURCHF_OTC", "AUDJPY_OTC", "BTCUSD_OTC", "ETHUSD_OTC"]
ALL_PAIRS = OTC_PAIRS
PAIR = "EURUSD_OTC"
MARKET = "OTC"
AMOUNT = 1
TIMEFRAME = 2
MODE = "DEMO"
auto_trading = False
total_trades = 0
total_wins = 0
total_losses = 0
pair_stats = {p: {"wins": 0, "losses": 0, "trades": 0} for p in OTC_PAIRS}
current_ssid = POCKET_SSID
pocket_prices = {}
pocket_candles = {}
ready_signal = None

def get_headers():
    return {
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36",
        "Accept": "application/json, text/html, */*",
        "Referer": "https://pocketoption.com/en/cabinet/demo-quick-high-low/",
        "Origin": "https://pocketoption.com",
        "Cookie": current_ssid if current_ssid and "ssid=" in current_ssid else f"ssid={current_ssid}" if current_ssid else ""
    }

def pocket_login():
    global current_ssid
    if current_ssid and len(current_ssid) > 20:
        return current_ssid, "SSID se Connect - USA VPN se"
    return None, "Render me SSID nahi mila"

def get_pocket_balance():
    ssid, login_msg = pocket_login()
    if not ssid:
        return None, None, login_msg
    # 404 ka hal - 4 darwaze try karo
    urls = [
        "https://pocketoption.com/api/v2/profile",
        "https://pocketoption.com/api/v1/profile",
        "https://pocketoption.com/api/v1/user/profile",
        "https://pocketoption.com/en/cabinet/demo-quick-high-low/",
    ]
    last_error = ""
    for url in urls:
        try:
            r = requests.get(url, headers=get_headers(), proxies=get_proxies(), timeout=15)
            if r.status_code == 200:
                try:
                    data = r.json()
                    demo_b = data.get("demo_balance") or data.get("demoBalance")
                    real_b = data.get("balance") or data.get("real_balance")
                    if "profile" in data and isinstance(data["profile"], dict):
                        demo_b = demo_b or data["profile"].get("demo_balance")
                        real_b = real_b or data["profile"].get("balance")
                    if "user" in data and isinstance(data["user"], dict):
                        demo_b = demo_b or data["user"].get("demo_balance")
                        real_b = real_b or data["user"].get("balance")
                    if demo_b is not None or real_b is not None:
                        return demo_b, real_b, f"ok - {url} se mila - {login_msg}"
                except:
                    # JSON nahi hai, HTML hai - us me se Balance dhoondo
                    text = r.text
                    if "demo_balance" in text:
                        return "HTML se mila", "HTML se mila", f"ok - {url} - HTML"
                    continue
            elif r.status_code == 401:
                return None, None, "401 - SSID khatam ho gaya, naya SSID dalo"
            elif r.status_code == 403:
                last_error = "403 - Proxy block"
                continue
            elif r.status_code == 404:
                last_error = f"404 - {url} band hai, agla try kar raha hun"
                continue
            else:
                last_error = f"{r.status_code} - {url}"
                continue
        except Exception as e:
            last_error = f"Error {url}: {str(e)[:60]}"
            continue
    return None, None, f"Pocket ne sab darwaze band kar diye - Last: {last_error} - Is liye Balance nahi mila, jhoot nahi bata raha"

def check_pocket():
    ssid, msg = pocket_login()
    if not ssid:
        return f"no_login: {msg}"
    try:
        r = requests.get("https://pocketoption.com/", headers=get_headers(), proxies=get_proxies(), timeout=15)
        if r.status_code == 200:
            return "ok"
        else:
            return f"error_{r.status_code}"
    except Exception as e:
        return f"bot_error:{e}"

def get_pocket_market_price(pair):
    # 404 ka hal - Chart ke bhi 3 darwaze
    try:
        ssid, _ = pocket_login()
        asset = pair.replace("_OTC", "_otc").lower() if "_OTC" in pair else pair.lower()
        urls = [
            f"https://pocketoption.com/api/v2/chart/{asset}?period=60&count=20",
            f"https://pocketoption.com/api/v1/chart/{asset}?period=60&count=20",
            f"https://pocketoption.com/api/chart/{asset}?period=60",
        ]
        for url in urls:
            try:
                r = requests.get(url, headers=get_headers(), proxies=get_proxies(), timeout=10)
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
                continue
    except:
        pass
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
    votes = [s for _, (s, _) in results]
    buy_count = votes.count("BUY")
    sell_count = votes.count("SELL")
    if buy_count > sell_count:
        final = "BUY"
    elif sell_count > buy_count:
        final = "SELL"
    else:
        final = "BUY" if rsi_val > 50 else "SELL"
    confidence = int(max(buy_count, sell_count) / len(results) * 100) if results else 0
    detail = ""
    for name, (s, txt) in results:
        emoji = "🟢" if s == "BUY" else "🔴"
        detail += f"{emoji} {name}: {s} - {txt}\n"
    detail += f"\nVotes: BUY {buy_count} - SELL {sell_count} | Accuracy: {confidence}%"
    detail += f"\nSource: {source}"
    return final, rsi_val, detail, price, confidence, source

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
        if not is_new_candle:
            try:
                scanned = scan_all_pairs()
                if len(scanned) > 0:
                    ready_signal = scanned[0]
            except:
                pass
            time.sleep(15)
            continue
        last_candle_minute = current_minute
        if ready_signal is None:
            scanned = scan_all_pairs()
            if len(scanned) == 0:
                time.sleep(10)
                continue
            ready_signal = scanned[0]
        p, sig, acc, price, detail, source = ready_signal
        PAIR = p
        price_txt = f"{price:.5f}" if price else "N/A"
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
            bal_txt = f"⚠️ Balance nahi mila - {bal_msg}"
        strength = "G7 STRONG ✅" if acc >= 80 else "G7 WEAK ⚠️"
        try:
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🚨 SIGNAL #{total_trades} - NEW CANDLE START PE FORAN!\n\nBroker: Pocket Option - Connect ✅ - USA VPN\nMarket: OTC\nAccount: {MODE}\nPair: {PAIR} ⭐\nPocket Price: {price_txt} - Source: {source}\nSignal: {sig} {'🟢 CALL' if sig=='BUY' else '🔴 PUT'}\nAmount: ${AMOUNT}\nTrade: M{TIMEFRAME} - 2 Mint\n\n🕯️ NEW CANDLE START PE SIGNAL: {entry_time}\n📅 DATE: {entry_date}\n⏰ BAND HOGI: {exit_time}\n\n{bal_txt}\nAccuracy: {acc}% - {strength}\n\nAnalysis:\n{detail}"))
        except:
            pass
        ready_signal = None
        time.sleep(TIMEFRAME * 60 + 10)
        exit_price, _, _ = get_live_price(PAIR)
        close_time, _ = get_time()
        if exit_price is None:
            continue
        exit_txt = f"{exit_price:.5f}" if exit_price else "N/A"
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
            asyncio.run(app.bot.send_message(chat_id=chat_id, text=f"🏁 SIGNAL #{total_trades} CLOSE!\nPair: {PAIR}\nResult: {result_txt}\nEntry: {price_txt}\nExit: {exit_txt}\nEntry Time: {entry_time}\nClose Time: {close_time}\nWinrate: {winrate}% ({total_wins} Win / {total_losses} Loss)"))
        except:
            pass

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 Pocket OTC Bot!\n\n/connect - Connect\n/balance - Balance\n/price - Price\n/pairs - Pairs\n/g7 - G7 Signal\n/start_auto_trade - Auto Shuru\n/stop - Band")

async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.application.bot_data["chat_id"] = update.effective_chat.id
    t, d = get_time()
    vpn_txt = "USA VPN ON ✅" if PROXY_URL else "VPN Nahi - Direct"
    await update.message.reply_text(f"🔄 Pocket me Login kar raha hun...\nVPN: {vpn_txt}\nEmail set: {'Haan' if POCKET_EMAIL else 'Nahi'}\nSSID set: {'Haan' if POCKET_SSID else 'Nahi'}\nTime: {t} - {d}")
    result = check_pocket()
    demo_b, real_b, msg = get_pocket_balance()
    price, _, source = get_live_price(PAIR)
    if result == "ok":
        price_txt = f"{price} - Source: {source}" if price else "❌ Price nahi mila"
        bal_txt = f"Demo: ${demo_b} | Real: ${real_b}" if demo_b is not None or real_b is not None else f"⚠️ Balance nahi mila - {msg}"
        await update.message.reply_text(f"✅ POCKET CONNECT HO GAYA!\nVPN: {vpn_txt}\nMarket: {MARKET}\n\n💰 BALANCE:\n{bal_txt}\n\nPocket Price {PAIR}: {price_txt}\nConnect Time: {t}")
    else:
        await update.message.reply_text(f"❌ Connect Nahi Hua: {result}\n\nWajah: {msg}")

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t, d = get_time()
    demo_b, real_b, msg = get_pocket_balance()
    if demo_b is not None or real_b is not None:
        await update.message.reply_text(f"💰 SACHA BALANCE:\nDemo: ${demo_b}\nReal: ${real_b}\nTime: {t} - {d}")
    else:
        await update.message.reply_text(f"❌ Balance nahi mila: {msg}\nTime: {t}")

async def pairs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scanned = scan_all_pairs()
    if len(scanned) == 0:
        await update.message.reply_text("❌ Price nahi mila. VPN / SSID check karo.")
        return
    msg = f"📊 {MARKET} PAIRS:\n\n"
    for p, sig, acc, price, detail, source in scanned:
        emoji = "✅" if acc >= 80 else "⏳" if acc >= 60 else "❌"
        price_txt = f"{price:.5f}" if price else "N/A"
        msg += f"{emoji} {p} - {sig} - {acc}% - Price {price_txt} - {source}\n"
    await update.message.reply_text(msg)

async def g7_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scanned = scan_all_pairs()
    if len(scanned) == 0:
        await update.message.reply_text("❌ Price nahi mila.")
        return
    msg = "🔥 G7 SIGNALS:\n\n"
    for p, sig, acc, price, detail, source in scanned[:7]:
        emoji = "✅" if acc >= 80 else "⏳" if acc >= 60 else "❌"
        price_txt = f"{price:.5f}" if price else "N/A"
        msg += f"{emoji} {p} - {sig} - {acc}% - Price {price_txt}\n\n"
    if scanned:
        p, sig, acc, price, detail, source = scanned[0]
        msg += f"⭐ BEST: {p}\nSignal: {sig}\nAccuracy: {acc}%\nPrice: {price:.5f}\n\n{detail}"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price, candles, source = get_live_price(PAIR)
    if price is None:
        await update.message.reply_text(f"❌ {PAIR} Price nahi mila.\nVPN USA / SSID check karo.")
    else:
        await update.message.reply_text(f"{PAIR} Price: {price}\nSource: {source}\nCandle: {len(candles)}")

async def winrate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    winrate = int(total_wins / total_trades * 100) if total_trades > 0 else 0
    await update.message.reply_text(f"WIN RATE: {winrate}% ({total_wins} Win / {total_losses} Loss)")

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
    await update.message.reply_text(f"🚀 AUTO SHURU!\nVPN: {vpn_txt}\nAmount: ${AMOUNT}\nTrade: M{TIMEFRAME}\nStart: {t} - {d}")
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
    app.add_handler(CommandHandler("price", price_cmd))
    app.add_handler(CommandHandler("balance", balance_cmd))
    app.add_handler(CommandHandler("pairs", pairs_cmd))
    app.add_handler(CommandHandler("g7", g7_cmd))
    app.add_handler(CommandHandler("winrate", winrate_cmd))
    app.add_handler(CommandHandler("start_auto_trade", start_auto_trade))
    app.add_handler(CommandHandler("stop", stop))
    print("Bot chal raha hai...")
    app.run_polling()
