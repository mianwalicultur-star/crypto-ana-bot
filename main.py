import os, threading, asyncio, json
from datetime import datetime, timedelta, date
from http.server import BaseHTTPRequestHandler, HTTPServer
from zoneinfo import ZoneInfo
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import yfinance as yf
import pandas as pd

# ======================================================
# 👇 IDs - RENDER ME NAAM YEHI HAI 👇
# Render: Key = TOKEN, Value = naya token
# ======================================================
TOKEN = os.getenv("TOKEN", "9107443593:AAEBIS_ZCIPblftmQeJvNaZLpU2F8TxicXY")
POCKET_EMAIL = os.getenv("POCKET_EMAIL", "sijawalniazi54@gmail.com")
POCKET_PASS = os.getenv("POCKET_PASS", "eQMt4xMW")

MODE = "demo"  # demo ya real
MIN_PAYOUT = 0.80
AUTO_TRADE = True
AUTO_AMOUNT = 1
AUTO_MIN_CONF = 85
TRADE_TF = 5  # Default M5 - Tum /time 2, /time 3, /time 5 se change kar sakte ho

PKT = ZoneInfo("Asia/Karachi")
LAST_SIGNAL = {}

# --- POCKET OPTION CONNECTION - SIRF POCKET OPTION PE DEPEND ---
_pocket_api = None
def get_pocket_api():
    global _pocket_api
    if _pocket_api is not None:
        return _pocket_api
    if not POCKET_EMAIL or not POCKET_PASS:
        return None
    try:
        from pocketoptionapi.stable_api import PocketOption
        api = PocketOption(POCKET_EMAIL, POCKET_PASS)
        check, reason = api.connect()
        if not check:
            print("Pocket Connect Fail:", reason)
            return None
        # MODE ke hisab se balance select
        try:
            api.change_balance("demo" if MODE == "demo" else "real")
        except: pass
        _pocket_api = api
        return api
    except Exception as e:
        print("Pocket API Error:", e)
        return None

def check_pocket_connected():
    api = get_pocket_api()
    if api is None:
        return False, "Pocket Option se connect NAHI hun ❌\nEmail / Password check karo"
    try:
        bal = api.get_balance()
        return True, f"Pocket Option se CONNECT hun ✅\nMode: {MODE.upper()}\nBalance: {bal}$"
    except Exception as e:
        return False, f"Connect me error hai: {e}"

def get_pocket_balance_both():
    # Real aur Demo dono ka balance batayega
    try:
        from pocketoptionapi.stable_api import PocketOption
        api = PocketOption(POCKET_EMAIL, POCKET_PASS)
        check, _ = api.connect()
        if not check:
            return "Pocket Option connect nahi ho raha, Email / Password check karo"
        try:
            api.change_balance("demo")
            demo_bal = api.get_balance()
        except: demo_bal = "Pata nahi"
        try:
            api.change_balance("real")
            real_bal = api.get_balance()
        except: real_bal = "Pata nahi"
        # Wapas apne MODE pe le ao
        try: api.change_balance("demo" if MODE == "demo" else "real")
        except: pass
        return f"=== POCKET OPTION BALANCE ===\n\nDemo Balance: {demo_bal}$\nReal Balance: {real_bal}$\nAbhi Mode: {MODE.upper()} - Trade isi pe lagegi"
    except Exception as e:
        return f"Balance nahi mila: {e}"

def get_pocket_price(pair):
    # Price sirf Pocket Option se lega
    try:
        api = get_pocket_api()
        if api is None:
            return None
        po_pair = pair.upper().replace("-OTC", "_otc")
        # Pocket API se current price
        price = api.get_current_price(po_pair)
        if price:
            return float(price)
        # Agar current price na mile to candles se last close
        candles = api.get_candles(po_pair, 60, 5)
        if candles and len(candles) > 0:
            return float(candles[-1]['close'])
        return None
    except Exception as e:
        print("Pocket Price Error:", e)
        return None

TOTAL_FILE = "total.json"
def load_total():
    try:
        if os.path.exists(TOTAL_FILE):
            with open(TOTAL_FILE, "r") as f:
                d = json.load(f)
                return d.get("total",0), d.get("wins",0), d.get("losses",0)
    except: pass
    return 0,0,0
def save_total():
    try:
        with open(TOTAL_FILE, "w") as f:
            json.dump({"total": TOTAL_TRADES, "wins": TOTAL_WINS, "losses": TOTAL_LOSSES}, f)
    except: pass
TOTAL_TRADES, TOTAL_WINS, TOTAL_LOSSES = load_total()

WINS_FILE = "wins.json"
def load_wins():
    try:
        if os.path.exists(WINS_FILE):
            with open(WINS_FILE, "r") as f:
                d = json.load(f)
                return d.get("wins_real",0), d.get("losses_real",0), d.get("wins_otc",0), d.get("losses_otc",0)
    except: pass
    return 0,0,0,0
def save_wins():
    try:
        with open(WINS_FILE, "w") as f:
            json.dump({"wins_real": wins_real, "losses_real": losses_real, "wins_otc": wins_otc, "losses_otc": losses_otc}, f)
    except: pass
wins_real, losses_real, wins_otc, losses_otc = load_wins()

DAILY_FILE = "daily.json"
def load_daily():
    try:
        if os.path.exists(DAILY_FILE):
            with open(DAILY_FILE, "r") as f:
                d = json.load(f)
                if d.get("date") != str(date.today()):
                    return {"date": str(date.today()), "total": 0, "wins": 0, "losses": 0, "history": []}
                return d
    except: pass
    return {"date": str(date.today()), "total": 0, "wins": 0, "losses": 0, "history": []}
def save_daily(d):
    try:
        with open(DAILY_FILE, "w") as f: json.dump(d, f)
    except: pass
DAILY = load_daily()

BEST_OTC_PAIRS = ["XAUUSD-OTC", "EURUSD-OTC", "GBPUSD-OTC", "USDJPY-OTC", "GBPJPY-OTC", "BRLUSD-OTC"]
BEST_REAL_PAIRS = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "GBPJPY", "BRLUSD"]

def get_payout(pair):
    payouts = {
        "EURUSD-OTC": 0.92, "GBPUSD-OTC": 0.88, "USDJPY-OTC": 0.85,
        "GBPJPY-OTC": 0.82, "XAUUSD-OTC": 0.78, "BRLUSD-OTC": 0.86,
        "EURUSD": 0.90, "GBPUSD": 0.87, "USDJPY": 0.84,
        "GBPJPY": 0.83, "XAUUSD": 0.79, "BRLUSD": 0.85,
    }
    return payouts.get(pair.upper(), 0.70)

def get_symbol(pair):
    p = pair.upper().replace("-OTC", "").strip()
    if p == "XAUUSD": return "GC=F"
    if p == "XAGUSD": return "SI=F"
    if p == "BRLUSD": return "BRL=X"
    if len(p) == 6: return p + "=X"
    return p

def is_otc_pair(pair):
    return "-OTC" in pair.upper()

def get_rsi(close, period=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0).ewm(alpha=1/period, adjust=False).mean()
    loss = -delta.where(delta < 0, 0).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def get_tf_info(tf_min):
    if tf_min == 1: return "1m", "M1"
    if tf_min == 2: return "1m", "M2"  # M2 ke liye 1m candles se hi kaam chalega
    if tf_min == 3: return "1m", "M3"
    if tf_min == 15: return "15m", "M15"
    return "5m", "M5"

def get_next_candle_time(tf_min):
    now = datetime.now(PKT)
    trade_start = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    expiry = trade_start + timedelta(minutes=tf_min)
    return trade_start, expiry

async def wait_for_next_minute():
    now = datetime.now(PKT)
    wait = 60 - now.second + 1
    if wait > 0: await asyncio.sleep(wait)

def detect_pattern(df):
    try:
        o = df['Open']; h = df['High']; l = df['Low']; c = df['Close']
        o1 = float(o.iloc[-2]); c1 = float(c.iloc[-2])
        o2 = float(o.iloc[-1]); c2 = float(c.iloc[-1])
        h2 = float(h.iloc[-1]); l2 = float(l.iloc[-1])
        body2 = abs(c2 - o2); rng2 = h2 - l2
        if rng2 <= 0: rng2 = 0.001
        up_wick = h2 - max(o2, c2); low_wick = min(o2, c2) - l2
        if c1 < o1 and c2 > o2 and o2 <= c1 and c2 >= o1: return "Bullish Engulfing", "BUY", 25
        if c1 > o1 and c2 < o2 and o2 >= c1 and c2 <= o1: return "Bearish Engulfing", "SELL", 25
        if low_wick > body2 * 2 and up_wick < body2 * 0.5 and c2 > o2: return "Hammer Pin Bar", "BUY", 20
        if up_wick > body2 * 2 and low_wick < body2 * 0.5 and c2 < o2: return "Shooting Star", "SELL", 20
        if body2 < rng2 * 0.1: return "Doji", None, 10
        return "No Pattern", None, 0
    except: return "No Pattern", None, 0

def get_signal(pair, tf_min=5):
    try:
        pair = pair.upper().strip()
        is_otc = is_otc_pair(pair)
        symbol = get_symbol(pair)
        interval, tf_name = get_tf_info(tf_min)
        # Pehle Pocket Option se price lo, na mile to Yahoo se backup
        pocket_price = get_pocket_price(pair)
        df = yf.download(symbol, period="2d", interval=interval, progress=False, auto_adjust=True)
        if df.empty or len(df) < 50: return None
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        close = df['Close']; high = df['High']; low = df['Low']
        price = float(pocket_price) if pocket_price else float(close.iloc[-1])
        price_source = "Pocket Option ✅" if pocket_price else "Yahoo Backup ⚠️"
        rsi = float(get_rsi(close).iloc[-1])
        ema20 = float(close.ewm(span=20).mean().iloc[-1])
        lookback = df.tail(25)
        support = float(lookback['Low'].min()); resistance = float(lookback['High'].max())
        atr = float((high - low).rolling(14).mean().iloc[-1])
        near_sup = abs(price - support) <= atr * 0.6
        near_res = abs(price - resistance) <= atr * 0.6
        bull_fvg = False; bear_fvg = False
        for i in range(len(df)-10, len(df)-2):
            c1h = float(high.iloc[i]); c1l = float(low.iloc[i])
            c3h = float(high.iloc[i+2]); c3l = float(low.iloc[i+2])
            if c1h < c3l and c1h <= price <= c3l: bull_fvg = True
            if c1l > c3h and c3h <= price <= c1l: bear_fvg = True
        prev_high = float(high.iloc[-6:-1].max()); prev_low = float(low.iloc[-6:-1].min())
        bos_up = price > prev_high; bos_down = price < prev_low
        sweep_bull = float(low.iloc[-2]) < support and price > support
        sweep_bear = float(high.iloc[-2]) > resistance and price < resistance
        pattern, pat_side, pat_score = detect_pattern(df)
        last_open = float(df['Open'].iloc[-2]); last_close = float(df['Close'].iloc[-2])
        curr_open = float(df['Open'].iloc[-1]); curr_close = float(df['Close'].iloc[-1])
        if curr_close > curr_open: curr_candle = "GREEN 🟢"; curr_candle_simple = "GREEN"
        elif curr_close < curr_open: curr_candle = "RED 🔴"; curr_candle_simple = "RED"
        else: curr_candle = "DOJI ⚪"; curr_candle_simple = "DOJI"
        if last_close > last_open: candle_color = "GREEN"; candle_msg = "Pichli wali candle GREEN band hui hai"
        else: candle_color = "RED"; candle_msg = "Pichli wali candle RED band hui hai"
        pattern_msg = pattern + " wali candle bani hai"
        confirm_msg = "Pocket Option me check karo, agar wahan bhi yahi wali candle last bani hai tab hi entry lo"
        entry_msg = "Yeh wali candle last bani hai, jab yeh band ho jaye tab entry lo"
        bull = 50; bear = 50; reasons = []
        if pat_side == "BUY": bull += pat_score; reasons.append(pattern)
        if pat_side == "SELL": bear += pat_score; reasons.append(pattern)
        if bull_fvg: bull += 20; reasons.append("Bull FVG")
        if bear_fvg: bear += 20; reasons.append("Bear FVG")
        if near_sup: bull += 20; reasons.append("At Support")
        if near_res: bear += 20; reasons.append("At Resistance")
        if bos_up: bull += 15; reasons.append("BOS UP")
        if bos_down: bear += 15; reasons.append("BOS DOWN")
        if sweep_bull: bull += 15; reasons.append("Sweep UP")
        if sweep_bear: bear += 15; reasons.append("Sweep DOWN")
        if rsi < 35: bull += 10
        if rsi > 65: bear += 10
        if price > ema20: bull += 5
        else: bear += 5
        if bull >= 65 and bull > bear: side = "BUY"; conf = min(95, bull); status = "STRONG" if bull >= 80 else "MEDIUM"
        elif bear >= 65 and bear > bull: side = "SELL"; conf = min(95, bear); status = "STRONG" if bear >= 80 else "MEDIUM"
        else: side = "WAIT"; conf = 55; status = "WAIT"
        reason = " + ".join(reasons) if reasons else "No Setup"
        if side == "BUY": sl = support; tp = resistance
        elif side == "SELL": sl = resistance; tp = support
        else: sl = price; tp = price
        trade_start, expiry = get_next_candle_time(tf_min)
        trade_time = trade_start.strftime("%I:%M %p"); expiry_time = expiry.strftime("%I:%M %p")
        payout = get_payout(pair)
        return {"pair": pair, "side": side, "conf": int(conf), "status": status, "price": price, "price_source": price_source, "rsi": round(rsi, 1), "reason": reason, "support": support, "resistance": resistance, "sl": sl, "tp": tp, "pattern": pattern, "is_otc": is_otc, "tf_min": tf_min, "tf_name": tf_name, "trade_time": trade_time, "expiry_time": expiry_time, "candle_color": candle_color, "candle_msg": candle_msg, "pattern_msg": pattern_msg, "confirm_msg": confirm_msg, "entry_msg": entry_msg, "payout": payout, "curr_candle": curr_candle, "curr_candle_simple": curr_candle_simple, "curr_open": curr_open, "curr_close": curr_close}
    except Exception as e:
        print("Error", pair, e)
        return None

def place_auto_trade(pair, side, tf_min, amount=1):
    if not AUTO_TRADE:
        return False, "AUTO_TRADE OFF hai"
    if not POCKET_EMAIL or not POCKET_PASS:
        return False, "Pocket Option Email / Password nahi dala"
    try:
        from pocketoptionapi.stable_api import PocketOption
        api = PocketOption(POCKET_EMAIL, POCKET_PASS)
        check, reason = api.connect()
        if not check:
            return False, f"Connect nahi hua: {reason}"
        if MODE == "demo":
            try: api.change_balance("demo")
            except: pass
        else:
            try: api.change_balance("real")
            except: pass
        direction = "call" if side == "BUY" else "put"
        po_pair = pair.upper().replace("-OTC", "_otc")
        duration = tf_min * 60
        status, trade_id = api.buy(amount, po_pair, direction, duration)
        if status:
            return True, f"Auto Trade Lag Gayi ✅ ID: {trade_id} | Pair: {pair} | Side: {side} | Amount: {amount}$ | Mode: {MODE.upper()} | Time: M{tf_min}"
        else:
            return False, f"Trade nahi lagi: {trade_id}"
    except Exception as e:
        return False, f"Auto Trade Error: {e}"

async def start(update, context):
    txt = "BOT ON - SIRF POCKET OPTION WALA ✅\n\n/all - Real Best 1\n/otc - OTC Best 1\n/price BRLUSD-OTC - Price Pocket Option se\n/connect - Kia Pocket se connect hun?\n/balance - Real + Demo Balance kitna hai?\n/time 2 - M2 ki trade karni hai\n/time 3 - M3 ki trade karni hai\n/time 5 - M5 ki trade karni hai\n/mode demo - Demo\n/mode real - Real\n/payout - Payout list\n/total - TOTAL Winrate\n/today - Aaj ka hisab\n\nAb price sab Pocket Option se aayegi, Yahoo sirf backup hai."
    await update.message.reply_text(txt)

async def connect_cmd(update, context):
    ok, msg = check_pocket_connected()
    await update.message.reply_text(msg + f"\n\nEmail: {POCKET_EMAIL}\nMode: {MODE.upper()}\nTrade Time: M{TRADE_TF}")

async def balance_cmd(update, context):
    msg = get_pocket_balance_both()
    await update.message.reply_text(msg + f"\n\nAUTO_TRADE = {AUTO_TRADE} | Amount: {AUTO_AMOUNT}$ | Min Conf: {AUTO_MIN_CONF}% | Trade Time: M{TRADE_TF}")

async def time_cmd(update, context):
    global TRADE_TF
    if not context.args:
        await update.message.reply_text(f"Abhi Trade Time: M{TRADE_TF}\nLikho: /time 2 ya /time 3 ya /time 5\nExample: /time 2 matlab M2 ki auto trade hogi")
        return
    try:
        t = int(context.args[0])
        if t in [1, 2, 3, 5, 15]:
            TRADE_TF = t
            await update.message.reply_text(f"Trade Time change ho gaya ✅\nAb Auto Trade: M{TRADE_TF} ki hogi\nMatlab har trade {TRADE_TF} minute ki hogi, 1$ ki")
        else:
            await update.message.reply_text("Sirf ye likho: /time 2 ya /time 3 ya /time 5")
    except:
        await update.message.reply_text("Likho: /time 2 ya /time 3 ya /time 5")

async def mode_cmd(update, context):
    global MODE, _pocket_api
    if not context.args:
        await update.message.reply_text(f"Abhi Mode: {MODE.upper()}\nLikho: /mode demo ya /mode real")
        return
    m = context.args[0].lower()
    if m in ["demo", "real"]:
        MODE = m
        _pocket_api = None  # Naye mode ke liye dobara connect hoga
        await update.message.reply_text(f"Mode change ho gaya ✅\nAb Mode: {MODE.upper()}\nAb balance aur trade isi mode pe hogi")
    else:
        await update.message.reply_text("Likho: /mode demo ya /mode real")

async def payout_cmd(update, context):
    txt = "PAYOUT LIST - 80%+ WALA HI TRADE HOGA ✅\n\n"
    for p in BEST_OTC_PAIRS + BEST_REAL_PAIRS:
        pay = get_payout(p)
        mark = "✅" if pay >= MIN_PAYOUT else "❌ SKIP"
        txt += f"{p} : {int(pay*100)}% {mark} - 1$ pe {pay}$ profit\n"
    txt += f"\nMode: {MODE.upper()} | Auto: {AUTO_AMOUNT}$ | Min Conf: {AUTO_MIN_CONF}% | Trade Time: M{TRADE_TF}"
    await update.message.reply_text(txt)

async def total_cmd(update, context):
    total, wins, losses = TOTAL_TRADES, TOTAL_WINS, TOTAL_LOSSES
    wr = round((wins/total*100), 1) if total > 0 else 0
    txt = f"=== TOTAL WINRATE - ABHI TAK ===\n\nTotal Trades Li: {total}\nTotal WIN: {wins}\nTotal LOSS: {losses}\nTotal Winrate: {wr}%\nMode: {MODE.upper()} | Trade Time: M{TRADE_TF}"
    await update.message.reply_text(txt)

async def price_cmd(update, context):
    if not context.args:
        await update.message.reply_text("Likho: /price BRLUSD-OTC\nYa: /price BRLUSD-OTC 2")
        return
    pair = context.args[0].upper()
    tf_min = TRADE_TF
    if len(context.args) > 1:
        try:
            tf_min = int(context.args[1])
            if tf_min not in [1, 2, 3, 5, 15]: tf_min = TRADE_TF
        except: tf_min = TRADE_TF
    await update.message.reply_text(f"{pair} ki price Pocket Option se dekh raha hun...")
    d = get_signal(pair, tf_min)
    if not d:
        await update.message.reply_text(f"{pair} ka data nahi mila")
        return
    payout = get_payout(pair)
    if d["curr_candle_simple"] == "GREEN":
        rang_msg = "Is waqt wali candle GREEN 🟢 chal rahi hai - Price upar ja rahi hai"
    elif d["curr_candle_simple"] == "RED":
        rang_msg = "Is waqt wali candle RED 🔴 chal rahi hai - Price neeche ja rahi hai"
    else:
        rang_msg = "Is waqt wali candle DOJI ⚪ hai"
    txt = f"PRICE CHECK - {pair} | TF: M{tf_min} | Source: {d['price_source']}\n\n"
    txt += f"Abhi ki Price (Pocket Option): {round(d['price'], 4)}\n"
    txt += f"Is Time Wali Candle: {d['curr_candle']}\n"
    txt += f"{rang_msg}\n"
    txt += f"Pattern: {d['pattern_msg']}\nRSI: {d['rsi']}\nSignal: {d['side']} | {d['conf']}% {d['status']}\n"
    txt += f"Payout: {int(payout*100)}% | 1$ pe {payout}$ profit\nSupport: {round(d['support'],4)}\nResistance: {round(d['resistance'],4)}\nReason: {d['reason']}\nMode: {MODE.upper()} | Trade Time: M{TRADE_TF}\n"
    await update.message.reply_text(txt)

async def text_price(update, context):
    txt_in = update.message.text.upper().strip() if update.message.text else ""
    # Connect poochna
    if "CONNECT" in txt_in and "POCKET" in txt_in:
        ok, msg = check_pocket_connected()
        await update.message.reply_text(msg)
        return
    if "BALANCE" in txt_in or "BALANCE KITNA" in txt_in:
        msg = get_pocket_balance_both()
        await update.message.reply_text(msg)
        return
    if "PRICE" not in txt_in and "RATE" not in txt_in:
        return
    pair = ""
    for p in BEST_OTC_PAIRS + BEST_REAL_PAIRS:
        if p in txt_in:
            pair = p
            break
    if not pair:
        await update.message.reply_text("Pair nahi samjha. Likho: /price BRLUSD-OTC")
        return
    d = get_signal(pair, TRADE_TF)
    if not d:
        await update.message.reply_text(f"{pair} ka data nahi mila")
        return
    txt = f"PRICE CHECK - {pair}\n\nAbhi ki Price (Pocket Option): {round(d['price'],4)}\nIs Time Wali Candle: {d['curr_candle']}\nSignal: {d['side']} | {d['conf']}%\nRSI: {d['rsi']} | Source: {d['price_source']}"
    await update.message.reply_text(txt)

async def all_cmd(update, context):
    tf_min = TRADE_TF
    if context.args:
        try:
            tf_min = int(context.args[0])
            if tf_min not in [1, 2, 3, 5, 15]: tf_min = TRADE_TF
        except: tf_min = TRADE_TF
    await update.message.reply_text(f"REAL dekh raha hun... Pocket Option se... Mode: {MODE.upper()} | Time: M{tf_min}")
    await wait_for_next_minute()
    all_sigs = []
    for p in BEST_REAL_PAIRS:
        payout = get_payout(p)
        if payout < MIN_PAYOUT: continue
        d = get_signal(p, tf_min)
        if not d: continue
        if d["side"] == "WAIT" or d["conf"] < 80: continue
        all_sigs.append(d)
    if not all_sigs:
        await update.message.reply_text(f"REAL SCAN M{tf_min}\nKoi signal nahi hai, WAIT karo")
        return
    all_sigs = sorted(all_sigs, key=lambda x: x["conf"], reverse=True)
    best = all_sigs[0]
    LAST_SIGNAL[update.effective_chat.id] = best
    txt = f"BEST REAL SIGNAL ✅\n\nPair: {best['pair']}\nSide: {best['side']} | {best['conf']}% {best['status']}\nPrice (Pocket): {round(best['price'],4)} | Candle: {best['curr_candle']} | Source: {best['price_source']}\nPayout: {int(best['payout']*100)}%\nMode: {MODE.upper()} | Time: M{tf_min}\nPattern: {best['pattern_msg']}\nReason: {best['reason']}\nTrade: {best['trade_time']} | Expiry: {best['expiry_time']}\n"
    if best["conf"] >= AUTO_MIN_CONF and AUTO_TRADE:
        ok, msg = place_auto_trade(best["pair"], best["side"], tf_min, AUTO_AMOUNT)
        txt += f"\n--- AUTO TRADE ---\n{msg}\n"
    else:
        txt += f"\nAuto Trade Nahi - Conf {best['conf']}% hai, 85%+ chahiye."
    await update.message.reply_text(txt)

async def otc_cmd(update, context):
    tf_min = TRADE_TF
    if context.args:
        try:
            tf_min = int(context.args[0])
            if tf_min not in [1, 2, 3, 5, 15]: tf_min = TRADE_TF
        except: tf_min = TRADE_TF
    await update.message.reply_text(f"OTC dekh raha hun... Pocket Option se... Mode: {MODE.upper()} | Time: M{tf_min}")
    await wait_for_next_minute()
    all_sigs = []
    for p in BEST_OTC_PAIRS:
        payout = get_payout(p)
        if payout < MIN_PAYOUT: continue
        d = get_signal(p, tf_min)
        if not d: continue
        if d["side"] == "WAIT" or d["conf"] < 80: continue
        all_sigs.append(d)
    if not all_sigs:
        await update.message.reply_text(f"OTC SCAN M{tf_min}\nKoi signal nahi hai, WAIT karo")
        return
    all_sigs = sorted(all_sigs, key=lambda x: x["conf"], reverse=True)
    best = all_sigs[0]
    LAST_SIGNAL[update.effective_chat.id] = best
    txt = f"BEST OTC SIGNAL ✅\n\nPair: {best['pair']}\nSide: {best['side']} | {best['conf']}% {best['status']}\nPrice (Pocket): {round(best['price'],4)} | Candle: {best['curr_candle']} | Source: {best['price_source']}\nPayout: {int(best['payout']*100)}%\nMode: {MODE.upper()} | Time: M{tf_min}\nPattern: {best['pattern_msg']}\nReason: {best['reason']}\nTrade: {best['trade_time']} | Expiry: {best['expiry_time']}\n"
    if best["conf"] >= AUTO_MIN_CONF and AUTO_TRADE:
        ok, msg = place_auto_trade(best["pair"], best["side"], tf_min, AUTO_AMOUNT)
        txt += f"\n--- AUTO TRADE ---\n{msg}\n"
    else:
        txt += f"\nAuto Trade Nahi - Conf {best['conf']}% hai, 85%+ chahiye."
    await update.message.reply_text(txt)

async def signal_cmd(update, context):
    if not context.args:
        await update.message.reply_text("Likho: /signal BRLUSD-OTC 2"); return
    pair = context.args[0].upper(); tf_min = TRADE_TF
    if len(context.args) > 1:
        try:
            tf_min = int(context.args[1])
            if tf_min not in [1, 2, 3, 5, 15]: tf_min = TRADE_TF
        except: tf_min = TRADE_TF
    payout = get_payout(pair)
    if payout < MIN_PAYOUT:
        await update.message.reply_text(f"{pair} ka payout {int(payout*100)}% hai, 80% se kam hai is liye SKIP.")
        return
    await update.message.reply_text("Scan ho raha hai... Pocket Option se...")
    await wait_for_next_minute()
    d = get_signal(pair, tf_min)
    if not d:
        await update.message.reply_text("Data nahi mila"); return
    if d["side"] == "WAIT" or d["conf"] < 65:
        await update.message.reply_text(pair + " - Koi STRONG signal nahi hai, WAIT karo"); return
    LAST_SIGNAL[update.effective_chat.id] = d
    tag = "OTC" if d["is_otc"] else "REAL"
    txt = tag + " DETAIL " + pair + "\n"
    txt += "Timeframe: " + d["tf_name"] + "\nSide: " + d["side"] + "\nConf: " + str(d["conf"]) + "% " + d["status"] + "\n"
    txt += f"Price (Pocket): {round(d['price'],4)} | Candle: {d['curr_candle']} | Source: {d['price_source']}\n"
    txt += f"Payout: {int(d['payout']*100)}% | Mode: {MODE.upper()} | Time: M{tf_min}\n"
    txt += "Pattern: " + d["pattern_msg"] + "\n" + d["candle_msg"] + "\n"
    txt += "RSI: " + str(d["rsi"]) + "\nEntry: " + str(round(d["price"], 4)) + "\nSL: " + str(round(d["sl"], 4)) + "\nTP: " + str(round(d["tp"], 4)) + "\n"
    txt += "Trade Time: " + d["trade_time"] + "\nExpiry Time: " + d["expiry_time"] + "\nReason: " + d["reason"] + "\n"
    if d["conf"] >= AUTO_MIN_CONF and AUTO_TRADE:
        ok, msg = place_auto_trade(pair, d["side"], tf_min, AUTO_AMOUNT)
        txt += f"\n--- AUTO TRADE ---\n{msg}\n"
    await update.message.reply_text(txt)

async def photo_trade(update, context):
    caption = ""
    if update.message.caption:
        caption = update.message.caption.upper().strip()
    chat_id = update.effective_chat.id
    global DAILY, TOTAL_TRADES, TOTAL_WINS, TOTAL_LOSSES
    if "RESULT" in caption or caption.strip() in ["WIN", "LOSS", "WIN ✅", "LOSS ❌"]:
        old = LAST_SIGNAL.get(chat_id)
        pair = old["pair"] if old else "UNKNOWN"
        for p in BEST_OTC_PAIRS + BEST_REAL_PAIRS:
            if p in caption.replace("/", ""):
                pair = p
                break
        is_win = False
        if "LOSS" in caption or "LOSE" in caption:
            is_win = False
        elif "WIN" in caption:
            is_win = True
        else:
            await update.message.reply_text("Result wale screenshot pe likho: RESULT WIN ya RESULT LOSS")
            return
        DAILY = load_daily()
        DAILY["total"] += 1
        TOTAL_TRADES += 1
        if is_win:
            DAILY["wins"] += 1; TOTAL_WINS += 1; res = "WIN ✅"
        else:
            DAILY["losses"] += 1; TOTAL_LOSSES += 1; res = "LOSS ❌"
        DAILY["history"].append({"pair": pair, "result": res, "time": datetime.now(PKT).strftime("%I:%M %p")})
        save_daily(DAILY); save_total()
        total = DAILY["total"]; wins = DAILY["wins"]; losses = DAILY["losses"]
        wr = round((wins/total*100), 1) if total > 0 else 0
        total_wr = round((TOTAL_WINS/TOTAL_TRADES*100), 1) if TOTAL_TRADES > 0 else 0
        txt = f"RESULT CHECK HO GAYA ✅\n\nPair: {pair}\nIs Trade Ka Result: {res}\nMode: {MODE.upper()}\n"
        if old:
            txt += f"Pehla Signal Tha: {old['side']} | {old['conf']}% | Payout: {int(old.get('payout',0)*100)}%\n"
        txt += f"\n=== AAJ KA HISAB ===\nAaj Total: {total} | WIN: {wins} | LOSS: {losses} | Winrate: {wr}%\n"
        txt += f"\n=== TOTAL HISAB ===\nTotal Trades: {TOTAL_TRADES}\nTotal WIN: {TOTAL_WINS}\nTotal LOSS: {TOTAL_LOSSES}\nTotal Winrate: {total_wr}%"
        await update.message.reply_text(txt)
        return
    old = LAST_SIGNAL.get(chat_id)
    pair = ""; user_side = ""; pocket_candle = ""; tf_min = TRADE_TF
    if caption:
        cap2 = caption.replace("/", "").replace(" ", "")
        if "OTC" in cap2: cap2 = cap2.replace("OTC", "-OTC")
        cap2 = cap2.replace("BUY", " BUY").replace("SELL", " SELL").replace("GREEN", " GREEN").replace("RED", " RED")
        parts = cap2.split()
        if parts: pair = parts[0]
        for p in parts[1:]:
            if p in ["BUY", "SELL"]: user_side = p
            if p in ["GREEN", "RED"]: pocket_candle = p
            if p.isdigit():
                try:
                    v = int(p)
                    if v in [1, 2, 3, 5, 15]: tf_min = v
                except: pass
    if not pair and old: pair = old["pair"]
    if not pair:
        await update.message.reply_text("Pehle /otc likho, phir usi pair ka screenshot bhejo"); return
    if old: tf_min = old.get("tf_min", TRADE_TF)
    payout = get_payout(pair)
    if payout < MIN_PAYOUT:
        await update.message.reply_text(f"{pair} ka payout {int(payout*100)}% hai, 80% se kam hai is liye SKIP.")
        return
    await update.message.reply_text(f"{pair} ka screenshot mil gaya, FULL STRATEGY laga raha hun... Payout: {int(payout*100)}% | Pocket Price se")
    new = get_signal(pair, tf_min)
    if not new:
        await update.message.reply_text(f"{pair} ka data nahi mila"); return
    trade_start, expiry = get_next_candle_time(tf_min)
    new_trade = trade_start.strftime("%I:%M %p"); new_expiry = expiry.strftime("%I:%M %p")
    match_candle = True
    if pocket_candle:
        if new["side"] == "BUY" and pocket_candle != "GREEN": match_candle = False
        if new["side"] == "SELL" and pocket_candle != "RED": match_candle = False
    match_side = True
    if user_side: match_side = (user_side == new["side"])
    price = new["price"]; sup = new["support"]; res = new["resistance"]
    near_sup = abs(price - sup) < (res - sup) * 0.15 if (res - sup) > 0 else False
    near_res = abs(price - res) < (res - sup) * 0.15 if (res - sup) > 0 else False
    txt = f"FULL STRATEGY CHECK - {pair} | TF: M{tf_min} | Mode: {MODE.upper()} | Payout: {int(payout*100)}% | Source: {new['price_source']}\n\n"
    if old: txt += f"1. PEHLA SIGNAL: {old['side']} | {old['conf']}% | {old['reason']}\n\n"
    txt += f"2. SCREENSHOT PE FULL CHECK:\nSide: {new['side']} | {new['conf']}% {new['status']}\nPrice (Pocket): {round(price,4)} | Candle: {new['curr_candle']}\n"
    txt += f"Pocket Candle: {pocket_candle if pocket_candle else 'Nahi likha'} | Bot Candle: {new['candle_color']} -> {'MATCH ✅' if match_candle else 'MATCH NAHI ❌'}\n"
    txt += f"Pattern: {new['pattern_msg']} -> {new['pattern']}\nRSI: {new['rsi']}\n"
    txt += f"Support: {round(sup,4)} -> {'Support ke paas ✅' if near_sup else 'Door hai'}\n"
    txt += f"Resistance: {round(res,4)} -> {'Resistance ke paas ✅' if near_res else 'Door hai'}\n"
    txt += f"FVG / BOS / Sweep: {new['reason']}\n\n"
    if new["conf"] >= 80 and match_side and match_candle and new["side"] != "WAIT":
        txt += f"FINAL: APPLY HOGA ✅✅\nPair: {pair}\nSide: {new['side']}\nTF: M{tf_min}\nPayout: {int(payout*100)}%\nMode: {MODE.upper()}\nTrade: {new_trade}\nExpiry: {new_expiry}\nEntry (Pocket): {round(price,4)}\n"
        if new["conf"] >= AUTO_MIN_CONF and AUTO_TRADE:
            ok, msg = place_auto_trade(pair, new["side"], tf_min, AUTO_AMOUNT)
            txt += f"\n--- AUTO TRADE ---\n{msg}\n"
        else:
            txt += f"\nAuto Trade Nahi - Conf {new['conf']}% hai, 85%+ chahiye tha.\n"
        txt += "\nTrade ke baad RESULT WIN / RESULT LOSS likh ke screenshot bhejna."
    elif new["conf"] >= 65 and match_side and match_candle and new["side"] != "WAIT":
        txt += f"FINAL: APPLY HOGA ⚠️ MEDIUM\nStrength: {new['conf']}%\nPayout: {int(payout*100)}%\nTrade: {new_trade} | Expiry: {new_expiry} | TF: M{tf_min}\nAuto Trade Nahi - 85%+ chahiye"
    else:
        txt += "FINAL: APPLY NAHI HOGA ❌\n"
        if not match_side: txt += f"Wajah: Side match nahi, tumne {user_side} bola, Strategy ne {new['side']} bola\n"
        if not match_candle: txt += f"Wajah: Candle match nahi, Pocket me {pocket_candle} hai, Strategy ko {new['candle_color']} chahiye\n"
        if new["conf"] < 65: txt += f"Wajah: Strength kam hai, sirf {new['conf']}% hai\n"
        txt += "WAIT karo"
    await update.message.reply_text(txt)

async def winrate_cmd(update, context):
    total = wins_real + losses_real
    wr = round((wins_real/total*100), 1) if total > 0 else 0
    await update.message.reply_text(f"REAL WINRATE\nWins: {wins_real}\nLoss: {losses_real}\nRate: {wr}%")

async def winrate_otc_cmd(update, context):
    total = wins_otc + losses_otc
    wr = round((wins_otc/total*100), 1) if total > 0 else 0
    await update.message.reply_text(f"OTC WINRATE\nWins: {wins_otc}\nLoss: {losses_otc}\nRate: {wr}%")

async def today_cmd(update, context):
    d = load_daily()
    total = d["total"]; wins = d["wins"]; losses = d["losses"]
    wr = round((wins/total*100), 1) if total > 0 else 0
    txt = f"=== AAJ KA HISAB - {d['date']} ===\n\nTotal Trades: {total}\nWIN: {wins}\nLOSS: {losses}\nWinrate: {wr}%\nMode: {MODE.upper()} | Time: M{TRADE_TF}\n\n"
    if d["history"]:
        txt += "History:\n"
        for h in d["history"][-10:]:
            txt += f"{h['time']} - {h['pair']} - {h['result']}\n"
    else:
        txt += "Abhi tak koi RESULT wala screenshot nahi bheja."
    await update.message.reply_text(txt)

async def help_cmd(update, context):
    await update.message.reply_text("/all - Real Best 1\n/otc - OTC Best 1\n/price BRLUSD-OTC - Price Pocket se\n/connect - Pocket se connect ho?\n/balance - Real + Demo Balance\n/time 2 / /time 3 / /time 5 - Trade Time\n/mode demo ya /mode real\n/payout - Payout list\n/total - TOTAL Winrate\n/today - Aaj ka hisab")

def run_web():
    port = int(os.getenv("PORT", 10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"Bot is Live")
        def log_message(self, *a): pass
    HTTPServer(("0.0.0.0", port), H).serve_forever()

def main():
    threading.Thread(target=run_web, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("all", all_cmd))
    app.add_handler(CommandHandler("otc", otc_cmd))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("price", price_cmd))
    app.add_handler(CommandHandler("connect", connect_cmd))
    app.add_handler(CommandHandler("balance", balance_cmd))
    app.add_handler(CommandHandler("time", time_cmd))
    app.add_handler(CommandHandler("mode", mode_cmd))
    app.add_handler(CommandHandler("payout", payout_cmd))
    app.add_handler(CommandHandler("total", total_cmd))
    app.add_handler(CommandHandler("winrate", winrate_cmd))
    app.add_handler(CommandHandler("winrateotc", winrate_otc_cmd))
    app.add_handler(CommandHandler("today", today_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(MessageHandler(filters.PHOTO, photo_trade))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_price))
    print("Bot Started")
    app.run_polling()

if __name__ == "__main__":
    main()
