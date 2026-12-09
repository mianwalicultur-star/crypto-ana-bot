import os, threading, asyncio, json
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from zoneinfo import ZoneInfo
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import yfinance as yf
import pandas as pd

TOKEN = os.getenv("TOKEN")
PKT = ZoneInfo("Asia/Karachi")

WINS_FILE = "wins.json"
def load_wins():
    try:
        if os.path.exists(WINS_FILE):
            with open(WINS_FILE, "r") as f:
                d = json.load(f)
                return d.get("wins_real",0), d.get("losses_real",0), d.get("wins_otc",0), d.get("losses_otc",0)
    except:
        pass
    return 0,0,0,0

def save_wins():
    try:
        with open(WINS_FILE, "w") as f:
            json.dump({"wins_real": wins_real, "losses_real": losses_real, "wins_otc": wins_otc, "losses_otc": losses_otc}, f)
    except:
        pass

wins_real, losses_real, wins_otc, losses_otc = load_wins()

def get_symbol(pair):
    p = pair.upper().replace("-OTC", "").strip()
    forex = ["EURUSD","GBPUSD","USDJPY","AUDUSD","USDCAD","NZDUSD","EURGBP","EURJPY","GBPJPY","GBPCHF","USDCHF","EURCHF","AUDJPY","AUDCAD","AUDCHF","AUDNZD","CADJPY","CADCHF","CHFJPY","EURAUD","EURCAD","EURNZD","GBPAUD","GBPCAD","GBPNZD","NZDCAD","NZDCHF","NZDJPY","USDNOK","USDSEK","USDMXN","USDZAR","EURTRY","USDTRY"]
    if p in forex:
        return p + "=X"
    if p == "XAUUSD":
        return "GC=F"
    if p == "XAGUSD":
        return "SI=F"
    if p == "BTCUSD":
        return "BTC-USD"
    if p == "ETHUSD":
        return "ETH-USD"
    if p in ["US30","DJI"]:
        return "^DJI"
    if p in ["US100","NAS100"]:
        return "^IXIC"
    if p in ["US500","SPX500"]:
        return "^GSPC"
    if len(p) == 6:
        return p + "=X"
    return p

def is_otc_pair(pair):
    return "-OTC" in pair.upper()

YAHOO_MAP = {
    "XAUUSD": "GC=F", "XAGUSD": "SI=F",
    "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X", "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X", "NZDUSD": "NZDUSD=X",
    "EURGBP": "EURGBP=X", "EURJPY": "EURJPY=X",
    "GBPJPY": "GBPJPY=X", "GBPCHF": "GBPCHF=X",
    "USDCHF": "USDCHF=X", "EURCHF": "EURCHF=X",
    "BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD",
}
OTC_MAP = {
    "EURUSD-OTC": "EURUSD=X", "GBPUSD-OTC": "GBPUSD=X",
    "USDJPY-OTC": "USDJPY=X", "AUDUSD-OTC": "AUDUSD=X",
    "USDCAD-OTC": "USDCAD=X", "NZDUSD-OTC": "NZDUSD=X",
    "EURGBP-OTC": "EURGBP=X", "EURJPY-OTC": "EURJPY=X",
    "GBPJPY-OTC": "GBPJPY=X", "XAUUSD-OTC": "GC=F",
    "BTCUSD-OTC": "BTC-USD", "ETHUSD-OTC": "ETH-USD",
    "USDCHF-OTC": "USDCHF=X", "EURCHF-OTC": "EURCHF=X",
}
PAIRS = list(YAHOO_MAP.keys())
OTC_PAIRS = list(OTC_MAP.keys())

def get_rsi(close, period=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0).ewm(alpha=1/period, adjust=False).mean()
    loss = -delta.where(delta < 0, 0).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def get_tf_info(tf_min):
    if tf_min == 1:
        return "1m", "M1"
    if tf_min == 15:
        return "15m", "M15"
    return "5m", "M5"

def get_next_candle_time(tf_min):
    now = datetime.now(PKT)
    trade_start = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    expiry = trade_start + timedelta(minutes=tf_min)
    return trade_start, expiry

async def wait_for_next_minute():
    now = datetime.now(PKT)
    wait = 60 - now.second + 1
    if wait > 0:
        await asyncio.sleep(wait)

def get_wait_seconds(tf_min):
    now = datetime.now(PKT)
    trade_start, expiry = get_next_candle_time(tf_min)
    wait = (expiry - now).total_seconds() + 2
    return int(wait)

def detect_pattern(df):
    try:
        o = df['Open']; h = df['High']; l = df['Low']; c = df['Close']
        o1 = float(o.iloc[-2]); c1 = float(c.iloc[-2])
        o2 = float(o.iloc[-1]); c2 = float(c.iloc[-1])
        h2 = float(h.iloc[-1]); l2 = float(l.iloc[-1])
        body2 = abs(c2 - o2); rng2 = h2 - l2
        if rng2 <= 0: rng2 = 0.001
        up_wick = h2 - max(o2, c2); low_wick = min(o2, c2) - l2
        if c1 < o1 and c2 > o2 and o2 <= c1 and c2 >= o1:
            return "Bullish Engulfing", "BUY", 25
        if c1 > o1 and c2 < o2 and o2 >= c1 and c2 <= o1:
            return "Bearish Engulfing", "SELL", 25
        if low_wick > body2 * 2 and up_wick < body2 * 0.5 and c2 > o2:
            return "Hammer Pin Bar", "BUY", 20
        if up_wick > body2 * 2 and low_wick < body2 * 0.5 and c2 < o2:
            return "Shooting Star", "SELL", 20
        if body2 < rng2 * 0.1:
            return "Doji", None, 10
        return "No Pattern", None, 0
    except:
        return "No Pattern", None, 0

def get_signal(pair, tf_min=5):
    try:
        pair = pair.upper().strip()
        is_otc = is_otc_pair(pair)
        symbol = get_symbol(pair)
        interval, tf_name = get_tf_info(tf_min)
        df = yf.download(symbol, period="2d", interval=interval, progress=False, auto_adjust=True)
        if df.empty or len(df) < 50:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        close = df['Close']; high = df['High']; low = df['Low']
        price = float(close.iloc[-1])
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
        if last_close > last_open:
            candle_color = "GREEN"; candle_msg = "Pichli wali candle GREEN band hui hai"
        else:
            candle_color = "RED"; candle_msg = "Pichli wali candle RED band hui hai"
        pattern_msg = pattern + " wali candle bani hai"
        confirm_msg = "Pocket Option me check karo, agar wahan bhi yahi wali candle last bani hai tab hi entry lo, warna mat lo"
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
        if bull >= 80 and bull > bear:
            side = "BUY"; conf = min(95, bull); status = "STRONG"
        elif bear >= 80 and bear > bull:
            side = "SELL"; conf = min(95, bear); status = "STRONG"
        else:
            side = "WAIT"; conf = 55; status = "WAIT"
        reason = " + ".join(reasons) if reasons else "No Setup"
        if side == "BUY": sl = support; tp = resistance
        elif side == "SELL": sl = resistance; tp = support
        else: sl = price; tp = price
        trade_start, expiry = get_next_candle_time(tf_min)
        trade_time = trade_start.strftime("%I:%M %p"); expiry_time = expiry.strftime("%I:%M %p")
        return {"pair": pair, "side": side, "conf": int(conf), "status": status, "price": price, "rsi": round(rsi, 1), "reason": reason, "support": support, "resistance": resistance, "sl": sl, "tp": tp, "pattern": pattern, "is_otc": is_otc, "tf_min": tf_min, "tf_name": tf_name, "trade_time": trade_time, "expiry_time": expiry_time, "candle_color": candle_color, "candle_msg": candle_msg, "pattern_msg": pattern_msg, "confirm_msg": confirm_msg, "entry_msg": entry_msg}
    except Exception as e:
        print("Error", pair, e)
        return None

async def start(update, context):
    txt = "BOT ON\n\nREAL:\n/all - Real M5\n/all 1 - Real M1\n/all 15 - Real M15\n\nOTC:\n/otc - OTC M5\n/otc 1 - OTC M1\n/otc 15 - OTC M15\n\n/signal XAUUSD 5\n/signal EURUSD-OTC 1\n/winrate - Real\n/winrateotc - OTC\n\nPIC WALA:\nSignal ke baad Pocket Option ka screenshot bhejo + Caption me likho:\nGBPJPY-OTC SELL RED\nBot batayega APPLY HOGA ya NAHI"
    await update.message.reply_text(txt)

async def all_cmd(update, context):
    tf_min = 5
    if context.args:
        try:
            tf_min = int(context.args[0])
            if tf_min not in [1, 5, 15]: tf_min = 5
        except: tf_min = 5
    await update.message.reply_text("REAL Scan ho raha hai... Next minute ke start ka wait kar raha hun...")
    await wait_for_next_minute()
    msg = "REAL SCAN " + "M" + str(tf_min) + "\n\n"; sigs = []; found = False
    for p in PAIRS:
        d = get_signal(p, tf_min)
        if not d: continue
        if d["side"] == "WAIT" or d["status"] != "STRONG" or d["conf"] < 80: continue
        found = True
        msg += p + " - " + d["side"] + " | " + str(d["conf"]) + "% " + d["status"] + "\n"
        msg += "Pattern: " + d["pattern_msg"] + "\n"
        msg += "Trade: " + d["trade_time"] + " | Expiry: " + d["expiry_time"] + "\n"
        msg += d["candle_msg"] + "\n" + d["confirm_msg"] + "\n" + d["entry_msg"] + "\n"
        msg += "Entry: " + str(round(d["price"], 4)) + " | TP: " + str(round(d["tp"], 4)) + " | SL: " + str(round(d["sl"], 4)) + "\n\n"
        sigs.append(d)
    if not found: msg += "Koi STRONG signal nahi hai, WAIT karo\n"
    else: msg += "Sirf STRONG pe trade lo"
    await update.message.reply_text(msg)
    if sigs:
        if context.job_queue:
            context.job_queue.run_once(check_real_results, get_wait_seconds(tf_min), chat_id=update.effective_chat.id, data={"signals": sigs})

async def otc_cmd(update, context):
    tf_min = 5
    if context.args:
        try:
            tf_min = int(context.args[0])
            if tf_min not in [1, 5, 15]: tf_min = 5
        except: tf_min = 5
    await update.message.reply_text("OTC Scan ho raha hai... Next minute ke start ka wait kar raha hun...")
    await wait_for_next_minute()
    msg = "OTC SCAN " + "M" + str(tf_min) + "\nProxy Price\n\n"; sigs = []; found = False
    for p in OTC_PAIRS:
        d = get_signal(p, tf_min)
        if not d: continue
        if d["side"] == "WAIT" or d["status"] != "STRONG" or d["conf"] < 80: continue
        found = True
        msg += p + " - " + d["side"] + " | " + str(d["conf"]) + "% " + d["status"] + "\n"
        msg += "Pattern: " + d["pattern_msg"] + "\n"
        msg += "Trade: " + d["trade_time"] + " | Expiry: " + d["expiry_time"] + "\n"
        msg += d["candle_msg"] + "\n" + d["confirm_msg"] + "\n" + d["entry_msg"] + "\n"
        msg += "Entry: " + str(round(d["price"], 4)) + " | TP: " + str(round(d["tp"], 4)) + " | SL: " + str(round(d["sl"], 4)) + "\n\n"
        sigs.append(d)
    if not found: msg += "Koi STRONG signal nahi hai, WAIT karo\n"
    else: msg += "Sirf STRONG pe trade lo"
    await update.message.reply_text(msg)
    if sigs:
        if context.job_queue:
            context.job_queue.run_once(check_otc_results, get_wait_seconds(tf_min), chat_id=update.effective_chat.id, data={"signals": sigs})

async def signal_cmd(update, context):
    if not context.args:
        await update.message.reply_text("Likho: /signal XAUUSD 5 ya /signal EURUSD-OTC 1"); return
    pair = context.args[0].upper(); tf_min = 5
    if len(context.args) > 1:
        try:
            tf_min = int(context.args[1])
            if tf_min not in [1, 5, 15]: tf_min = 5
        except: tf_min = 5
    await update.message.reply_text("Scan ho raha hai... Next minute ke start ka wait kar raha hun...")
    await wait_for_next_minute()
    d = get_signal(pair, tf_min)
    if not d:
        await update.message.reply_text("Data nahi mila"); return
    if d["side"] == "WAIT" or d["status"] != "STRONG" or d["conf"] < 80:
        await update.message.reply_text(pair + " - Koi STRONG signal nahi hai, WAIT karo"); return
    tag = "OTC" if d["is_otc"] else "REAL"
    txt = tag + " DETAIL " + pair + "\n"
    txt += "Timeframe: " + d["tf_name"] + "\nSide: " + d["side"] + "\nConf: " + str(d["conf"]) + "% " + d["status"] + "\n"
    txt += "Pattern: " + d["pattern_msg"] + "\n" + d["candle_msg"] + "\n" + d["confirm_msg"] + "\n" + d["entry_msg"] + "\n"
    txt += "RSI: " + str(d["rsi"]) + "\nEntry: " + str(round(d["price"], 4)) + "\nSL: " + str(round(d["sl"], 4)) + "\nTP: " + str(round(d["tp"], 4)) + "\n"
    txt += "Trade Time: " + d["trade_time"] + "\nExpiry Time: " + d["expiry_time"] + "\nReason: " + d["reason"] + "\n"
    await update.message.reply_text(txt)
    if context.job_queue:
        if d["is_otc"]: context.job_queue.run_once(check_otc_one, get_wait_seconds(tf_min), chat_id=update.effective_chat.id, data=d)
        else: context.job_queue.run_once(check_real_one, get_wait_seconds(tf_min), chat_id=update.effective_chat.id, data=d)

# POCKET OPTION SCREENSHOT CHECK - FINAL FIX
async def photo_trade(update, context):
    caption = ""
    if update.message.caption:
        caption = update.message.caption.upper().strip()
    if not caption:
        await update.message.reply_text("Pocket Option wala screenshot bhejo + Caption me likho:\nGBPJPY-OTC SELL RED\nYa\nXAUUSD BUY GREEN")
        return
    # /GBP/JPY OTC wali galti khud theek karega
    caption = caption.replace("/", "")
    caption = caption.replace(" ", "")
    if "OTC" in caption:
        caption = caption.replace("OTC", "-OTC")
    caption = caption.replace("BUY", " BUY").replace("SELL", " SELL").replace("GREEN", " GREEN").replace("RED", " RED")
    parts = caption.split()
    pair = parts[0]
    user_side = ""
    pocket_candle = ""
    tf_min = 5
    for p in parts[1:]:
        if p in ["BUY", "SELL"]:
            user_side = p
        if p in ["GREEN", "RED"]:
            pocket_candle = p
        if p.isdigit():
            try:
                tf_min = int(p)
                if tf_min not in [1, 5, 15]: tf_min = 5
            except: pass

    # OTC KE LIYE YAHOO KO IGNORE KARO - SIRF SCREENSHOT KO MANO
    if "-OTC" in pair:
        txt = f"POCKET OPTION CHECK - OTC {pair}\n\n"
        txt += f"Aap ka Signal: {user_side}\n"
        txt += f"Pocket Option Last Candle: {pocket_candle}\n\n"
        txt += "NOTE: OTC ka price Real se alag hota hai, is liye Yahoo price ko ignore kiya hai.\n\n"
        if user_side == "SELL" and pocket_candle == "RED":
            txt += "RESULT: APPLY HOGA ✅\nAap ka SELL aur RED candle match hai, TRADE LO"
        elif user_side == "BUY" and pocket_candle == "GREEN":
            txt += "RESULT: APPLY HOGA ✅\nAap ka BUY aur GREEN candle match hai, TRADE LO"
        elif user_side == "SELL" and pocket_candle == "GREEN":
            txt += "RESULT: APPLY NAHI HOGA ❌\nSELL bola hai lekin candle GREEN hai"
        elif user_side == "BUY" and pocket_candle == "RED":
            txt += "RESULT: APPLY NAHI HOGA ❌\nBUY bola hai lekin candle RED hai"
        else:
            txt += "RESULT: WAIT KARO ⚠️\nPair + BUY/SELL + GREEN/RED likho"
        await update.message.reply_text(txt)
        return

    # REAL ke liye purani strategy
    await update.message.reply_text(f"{pair} ka screenshot mil gaya, check kar raha hun...")
    d = get_signal(pair, tf_min)
    if not d:
        await update.message.reply_text(f"{pair} ka data nahi mila"); return
    if d["conf"] >= 80:
        strength = "STRONG ✅"
    elif d["conf"] >= 65:
        strength = "MEDIUM ⚠️"
    else:
        strength = "WEAK ❌"
    txt = f"POCKET OPTION CHECK - REAL {pair}\n\n"
    txt += f"Bot ka Signal: {d['side']} | {d['conf']}% {strength}\n"
    txt += f"Aap ka Signal: {user_side}\n"
    txt += f"Pocket Option Last Candle: {pocket_candle}\n"
    txt += f"Bot ki Last Candle: {d['candle_color']}\n"
    txt += f"Pattern: {d['pattern_msg']}\n\n"
    side_match = (user_side == d["side"]) if user_side else True
    candle_match = (pocket_candle == d["candle_color"]) if pocket_candle else True
    if side_match and candle_match and d["conf"] >= 80:
        txt += "RESULT: APPLY HOGA ✅\nTeeno cheezein match ho gayin, TRADE LO\n\n"
    elif not side_match:
        txt += "RESULT: APPLY NAHI HOGA ❌\nWajah: Aap wala signal meri strategy se ulta hai\n\n"
    elif not candle_match:
        txt += "RESULT: APPLY NAHI HOGA ❌\nWajah: Pocket Option ki candle meri wali se alag hai\n\n"
    else:
        txt += f"RESULT: APPLY NAHI HOGA ❌\nWajah: Signal WEAK hai, sirf {d['conf']}% hai\n\n"
    txt += f"Trade Time: {d['trade_time']}\nExpiry: {d['expiry_time']}\nEntry: {round(d['price'], 4)}\nReason: {d['reason']}"
    await update.message.reply_text(txt)

async def winrate_cmd(update, context):
    total = wins_real + losses_real
    wr = round((wins_real/total*100), 1) if total > 0 else 0
    txt = "REAL WINRATE\nWins: " + str(wins_real) + "\nLoss: " + str(losses_real) + "\nRate: " + str(wr) + "%"
    await update.message.reply_text(txt)

async def winrate_otc_cmd(update, context):
    total = wins_otc + losses_otc
    wr = round((wins_otc/total*100), 1) if total > 0 else 0
    txt = "OTC WINRATE\nWins: " + str(wins_otc) + "\nLoss: " + str(losses_otc) + "\nRate: " + str(wr) + "%"
    await update.message.reply_text(txt)

async def check_real_one(context):
    global wins_real, losses_real
    d = context.job.data
    new = get_signal(d["pair"], d["tf_min"])
    if not new: return
    win = (new["price"] > d["price"] and d["side"] == "BUY") or (new["price"] < d["price"] and d["side"] == "SELL")
    if win: wins_real += 1; res = "WIN"
    else: losses_real += 1; res = "LOSS"
    save_wins()
    txt = "REAL RESULT " + d["pair"] + "\nTF: " + d["tf_name"] + "\nExpiry: " + d["expiry_time"] + "\nResult: " + res + "\nWin: " + str(wins_real) + " Loss: " + str(losses_real)
    await context.bot.send_message(chat_id=context.job.chat_id, text=txt)

async def check_real_results(context):
    global wins_real, losses_real
    sigs = context.job.data["signals"]
    msg = "REAL RESULTS\n\n"
    for s in sigs:
        new = get_signal(s["pair"], s["tf_min"])
        if not new: continue
        win = (new["price"] > s["price"] and s["side"] == "BUY") or (new["price"] < s["price"] and s["side"] == "SELL")
        if win: wins_real += 1; res = "WIN"
        else: losses_real += 1; res = "LOSS"
        msg += s["pair"] + " - " + s["side"] + " - " + res + " | Expiry " + s["expiry_time"] + "\n"
    save_wins()
    total = wins_real + losses_real
    wr = round((wins_real/total*100), 1) if total > 0 else 0
    msg += "\nWins: " + str(wins_real) + "\nLoss: " + str(losses_real) + "\nRate: " + str(wr) + "%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg)

async def check_otc_one(context):
    global wins_otc, losses_otc
    d = context.job.data
    new = get_signal(d["pair"], d["tf_min"])
    if not new: return
    win = (new["price"] > d["price"] and d["side"] == "BUY") or (new["price"] < d["price"] and d["side"] == "SELL")
    if win: wins_otc += 1; res = "WIN"
    else: losses_otc += 1; res = "LOSS"
    save_wins()
    txt = "OTC RESULT " + d["pair"] + "\nTF: " + d["tf_name"] + "\nExpiry: " + d["expiry_time"] + "\nResult: " + res + "\nWin: " + str(wins_otc) + " Loss: " + str(losses_otc)
    await context.bot.send_message(chat_id=context.job.chat_id, text=txt)

async def check_otc_results(context):
    global wins_otc, losses_otc
    sigs = context.job.data["signals"]
    msg = "OTC RESULTS\n\n"
    for s in sigs:
        new = get_signal(s["pair"], s["tf_min"])
        if not new: continue
        win = (new["price"] > s["price"] and s["side"] == "BUY") or (new["price"] < s["price"] and s["side"] == "SELL")
        if win: wins_otc += 1; res = "WIN"
        else: losses_otc += 1; res = "LOSS"
        msg += s["pair"] + " - " + s["side"] + " - " + res + " | Expiry " + s["expiry_time"] + "\n"
    save_wins()
    total = wins_otc + losses_otc
    wr = round((wins_otc/total*100), 1) if total > 0 else 0
    msg += "\nWins: " + str(wins_otc) + "\nLoss: " + str(losses_otc) + "\nRate: " + str(wr) + "%"
    await context.bot.send_message(chat_id=context.job.chat_id, text=msg)

async def help_cmd(update, context):
    await update.message.reply_text("/all - Real\n/otc 1 - OTC M1\n/otc 5 - OTC M5\n/signal EURUSD-OTC 1\nPic bhejo + GBPJPY-OTC SELL RED likho")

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
    app.add_handler(CommandHandler("winrate", winrate_cmd))
    app.add_handler(CommandHandler("winrateotc", winrate_otc_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(MessageHandler(filters.PHOTO, photo_trade))
    print("Bot Started")
    app.run_polling()

if __name__ == "__main__":
    main()
