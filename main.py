import os
import requests
from flask import Flask
from datetime import datetime, timedelta, timezone
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
CHAT_ID = "5148654366"

app = Flask(__name__)
@app.route('/')
def home():
    return "Bot Live - Win/Loss Alda Msg + Signal Alda Msg"

stats = {"total": 0, "win": 0, "last_predict": None, "last_exness": 0, "last_final": "",
"perfect_total": 0, "perfect_win": 0, "perfect_last_predict": None, "perfect_last_exness": 0,
"hour_total": 0, "hour_win": 0, "hour_perfect_total": 0, "hour_perfect_win": 0}
prev_data = {"exness_open": 0}

def get_okx_tf(bar):
    try:
        if bar == "10m":
            url = "https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar=5m&limit=5"
            r = requests.get(url, timeout=10).json()
            d = r['data']
            c1 = d[1]; c2 = d[2]
            o = float(c2[1]); c = float(c1[4]); prev_c = float(d[3][4])
            return o, c, prev_c
        url = f"https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar={bar}&limit=3"
        r = requests.get(url, timeout=10).json()
        curr = r['data'][1]; prev = r['data'][2]
        return float(curr[1]), float(curr[4]), float(prev[4])
    except:
        return 0, 0, 0

def get_sr():
    try:
        url = "https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar=5m&limit=20"
        r = requests.get(url, timeout=10).json()
        data = r['data']
        highs = [float(c[2]) for c in data[1:]]
        lows = [float(c[3]) for c in data[1:]]
        return min(lows), max(highs)
    except:
        return 0, 0

def get_okx_spot():
    try:
        url = "https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT"
        r = requests.get(url, timeout=10).json()
        return float(r['data'][0]['last'])
    except:
        return 0

def get_exness():
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", timeout=8).json()
        if 'price' in r and float(r['price']) > 0:
            return float(r['price'])
    except: pass
    try:
        r = requests.get("https://data-asg.goldprice.org/dbXRates/USD", timeout=8).json()
        p = float(r['items'][0]['currUSD'])
        if p > 0: return p
    except: pass
    s = get_okx_spot()
    return s if s > 0 else 0

def get_news_short():
    try:
        url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
        r = requests.get(url, timeout=10).json()
        now = datetime.now(timezone.utc)
        for e in r:
            if e.get('currency') != 'USD': continue
            if e.get('impact') != 'High': continue
            try: dt = datetime.fromisoformat(e['date'].replace('Z', '+00:00'))
            except: continue
            diff_min = (dt - now).total_seconds() / 60
            if -30 < diff_min < 30:
                return True, e['title']
            if 30 < diff_min < 180:
                pk = dt + timedelta(hours=5)
                return False, f"News {pk.strftime('%I:%M %p')} - {e['title']}"
        return False, "NO NEWS ✅"
    except:
        return False, "NEWS ?"

def get_session_short():
    h = (datetime.now(timezone.utc) + timedelta(hours=5)).hour
    if 12 <= h < 17: return "LONDON 🇬🇧"
    if 17 <= h < 24: return "NEW YORK 🇺🇸"
    if 5 <= h < 12: return "ASIA 🌏"
    return "OFF 🌙"

def one_tf(bar, ex_close, ex_open, diff, absDiff):
    if absDiff < 3: price_vote = "NO"
    elif absDiff >= 3 and absDiff < 6: price_vote = "BUY" if diff > 0 else "SELL"
    else: price_vote = "SELL" if diff > 0 else "BUY"
    ex_bull = ex_close > ex_open
    ex_bear = ex_close < ex_open
    if ex_bull and absDiff >= 3: ict_vote = "BUY"
    elif ex_bear and absDiff >= 3: ict_vote = "SELL"
    else: ict_vote = "NO"
    okx_o, okx_c, okx_prev = get_okx_tf(bar)
    okx_bull = okx_c > okx_o
    if okx_bull and ex_bull: ind_vote = "BUY"
    elif (not okx_bull) and ex_bear: ind_vote = "SELL"
    elif ex_bull: ind_vote = "BUY"
    elif ex_bear: ind_vote = "SELL"
    else: ind_vote = "NO"
    votes = [price_vote, ict_vote, ind_vote]
    b = votes.count("BUY"); s = votes.count("SELL")
    if b == 3: return "BUY", "3/3 PERFECT 90%", "🔺🔺🔺"
    if s == 3: return "SELL", "3/3 PERFECT 90%", "🔻🔻🔻"
    if b == 2: return "BUY", "2/3 GOOD 65%", "🟢"
    if s == 2: return "SELL", "2/3 GOOD 65%", "🔴"
    return "NO", "NO TRADE", "⛔"

def make_signal_text(title="SIGNAL"):
    ex_close = get_exness()
    ex_open = prev_data["exness_open"] if prev_data["exness_open"] != 0 else ex_close
    okx_o, okx_c, _ = get_okx_tf("5m")
    if okx_c == 0 or ex_close == 0:
        return None, f"{title}\nWAIT - Rate nahi mil raha"

    # ===== WIN/LOSS - ALAG MSG KE LIYE =====
    win_lose_msg = None
    if stats["last_predict"] not in [None, "NO"] and stats["last_exness"] != 0:
        actual = "UP" if ex_close > stats["last_exness"] else "DOWN" if ex_close < stats["last_exness"] else "SIDE"
        actual_txt = "Exness Upar Gaya" if actual == "UP" else "Exness Neeche Gaya" if actual == "DOWN" else "Exness Wahi Raha"
        stats["total"] += 1; stats["hour_total"] += 1
        if actual == stats["last_predict"]:
            stats["win"] += 1; stats["hour_win"] += 1
            win_lose_msg = f"✅ WIN - Pichli Trade WIN Hoi\n{stats['last_final']} tha, {actual_txt}"
        else:
            win_lose_msg = f"❌ LOSS - Pichli Trade LOSS Hoi\n{stats['last_final']} tha, {actual_txt}"
    if stats["perfect_last_predict"] not in [None, "NO"] and stats["perfect_last_exness"] != 0:
        actual_p = "UP" if ex_close > stats["perfect_last_exness"] else "DOWN" if ex_close < stats["perfect_last_exness"] else "SIDE"
        stats["perfect_total"] += 1; stats["hour_perfect_total"] += 1
        if actual_p == stats["perfect_last_predict"]:
            stats["perfect_win"] += 1; stats["hour_perfect_win"] += 1
            win_lose_msg = (win_lose_msg + "\nPerfect (3/3): ✅ WIN") if win_lose_msg else "Perfect (3/3): ✅ WIN"
        else:
            win_lose_msg = (win_lose_msg + "\nPerfect (3/3): ❌ LOSS") if win_lose_msg else "Perfect (3/3): ❌ LOSS"
        stats["perfect_last_predict"] = None

    diff = okx_c - ex_close
    absDiff = abs(diff)
    m5_vote, m5_txt, m5_emoji = one_tf("5m", ex_close, ex_open, diff, absDiff)
    m10_vote, m10_txt, m10_emoji = one_tf("10m", ex_close, ex_open, diff, absDiff)
    m15_vote, m15_txt, m15_emoji = one_tf("15m", ex_close, ex_open, diff, absDiff)
    sup, res = get_sr()
    ex_sup = sup - diff if sup != 0 else 0
    ex_res = res - diff if res != 0 else 0
    if ex_close > ex_res - 1 and ex_close < ex_res + 1:
        fake = "Fake Up? Neeche aaya to SELL"
    elif ex_close < ex_sup + 1 and ex_close > ex_sup - 1:
        fake = "Fake Down? Upar gaya to BUY"
    elif ex_close > ex_res:
        fake = "Res Tota - UP"
    elif ex_close < ex_sup:
        fake = "Sup Tota - DOWN"
    else:
        fake = "No Breakout"
    all_votes = [m5_vote, m10_vote, m15_vote]
    b = all_votes.count("BUY"); s = all_votes.count("SELL")
    news_danger, news_txt = get_news_short()
    sess = get_session_short()
    if news_danger:
        final = "NO TRADE ⛔ - NEWS HAI"
        final_short = "NO"
        nxt = "NO"; sl_tp = "SL/TP: Nahi hai - News hai"
        is_perf = False
    elif b == 3:
        final = "BUY on EXNESS 🔺🔺🔺"
        final_short = "BUY"
        nxt = "UP"; is_perf = True
        sl_tp = f"SL: {ex_sup-1:.2f} | TP1: {ex_res:.2f} | TP2: {ex_res+4:.2f}"
    elif s == 3:
        final = "SELL on EXNESS 🔻🔻🔻"
        final_short = "SELL"
        nxt = "DOWN"; is_perf = True
        sl_tp = f"SL: {ex_res+1:.2f} | TP1: {ex_sup:.2f} | TP2: {ex_sup-4:.2f}"
    elif b == 2:
        final = "BUY on EXNESS 🟢"
        final_short = "BUY"
        nxt = "UP"; is_perf = False
        sl_tp = f"SL: {ex_sup-1:.2f} | TP1: {ex_res:.2f} | TP2: {ex_res+4:.2f}"
    elif s == 2:
        final = "SELL on EXNESS 🔴"
        final_short = "SELL"
        nxt = "DOWN"; is_perf = False
        sl_tp = f"SL: {ex_res+1:.2f} | TP1: {ex_sup:.2f} | TP2: {ex_sup-4:.2f}"
    else:
        final = "NO TRADE on EXNESS ⛔"
        final_short = "NO"
        nxt = "NO"; is_perf = False
        sl_tp = "SL/TP: Nahi hai"
    acc = (stats["win"]/stats["total"]*100) if stats["total"]>0 else 0
    p_acc = (stats["perfect_win"]/stats["perfect_total"]*100) if stats["perfect_total"]>0 else 0
    combo = f"3/3 Combo: {stats['perfect_win']} WIN / {stats['perfect_total']} = {p_acc:.0f}%" if stats["perfect_total"]>0 else "3/3 Combo: Data Jama Ho Raha Hai"
    stats["last_predict"] = nxt
    stats["last_exness"] = ex_close
    stats["last_final"] = final_short
    if is_perf:
        stats["perfect_last_predict"] = nxt
        stats["perfect_last_exness"] = ex_close
    prev_data["exness_open"] = ex_close

    signal_msg = f"""{title}
EXNESS: {ex_close:.2f} | OKX: {okx_c:.2f} | Faraq: {diff:.2f}$

M5: {m5_vote} {m5_emoji} {m5_txt}
M10: {m10_vote} {m10_emoji} {m10_txt}
M15: {m15_vote} {m15_emoji} {m15_txt}

FINAL: {final}
{sl_tp}
SR: Sup {ex_sup:.2f} | Res {ex_res:.2f} | Fake: {fake}
News: {news_txt} | Session: {sess}

{combo}
Total: {acc:.0f}% ({stats['win']}/{stats['total']})
Trade Sirf EXNESS Pe"""
    return win_lose_msg, signal_msg

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot Live! Alda Msg System ON.\n\nHar 5 min:\nMsg 1: WIN / LOSS alag se\nMsg 2: Signal alag se")

async def test_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx, _ = get_okx_tf("5m")
    ex = get_exness()
    await update.message.reply_text(f"TEST ✅\nEXNESS: {ex:.2f}\nOKX: {okx:.2f}\nFaraq: {okx-ex:.2f}$\nWIN/LOSS: Alda Msg me aayega")

async def market_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx, _ = get_okx_tf("5m")
    await update.message.reply_text(f"Market KHULI ✅\nOKX: {okx:.2f}" if okx>0 else "Rate nahi mil raha")

async def gold_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx, _ = get_okx_tf("5m")
    ex = get_exness()
    await update.message.reply_text(f"GOLD\nEXNESS: {ex:.2f}\nOKX: {okx:.2f}\nFaraq: {okx-ex:.2f}$")

async def news_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, txt = get_news_short()
    await update.message.reply_text(f"📰 NEWS:\n{txt}")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    win_msg, sig_msg = make_signal_text("SIGNAL - M5 M10 M15")
    if win_msg:
        await update.message.reply_text(win_msg)
    await update.message.reply_text(sig_msg)

async def report_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    p_total = stats["perfect_total"]; p_win = stats["perfect_win"]
    p_acc = (p_win/p_total*100) if p_total>0 else 0
    total = stats["total"]; win = stats["win"]
    acc = (win/total*100) if total>0 else 0
    h_total = stats["hour_total"]; h_win = stats["hour_win"]
    h_acc = (h_win/h_total*100) if h_total>0 else 0
    hp_total = stats["hour_perfect_total"]; hp_win = stats["hour_perfect_win"]
    hp_acc = (hp_win/hp_total*100) if hp_total>0 else 0
    await update.message.reply_text(f"📊 REPORT\n\n🔥 3/3 Combo: {p_win} WIN / {p_total} = {p_acc:.0f}%\nTotal: {win}/{total} = {acc:.0f}%\nIs Ghante: {h_win}/{h_total} = {h_acc:.0f}%\nPerfect Is Ghante: {hp_win}/{hp_total} = {hp_acc:.0f}%\n\nSirf 3/3 wali lo.")

async def auto_signal(context: ContextTypes.DEFAULT_TYPE):
    try:
        win_msg, sig_msg = make_signal_text("5 MIN AUTO - M5 M10 M15")
        # Pehle WIN/LOSS alag msg, phir Signal alag msg
        if win_msg:
            await context.bot.send_message(chat_id=CHAT_ID, text=win_msg)
        await context.bot.send_message(chat_id=CHAT_ID, text=sig_msg)
    except Exception as e:
        print(f"Auto Error: {e}")

async def hourly_report(context: ContextTypes.DEFAULT_TYPE):
    try:
        p_total = stats["perfect_total"]; p_win = stats["perfect_win"]
        p_acc = (p_win/p_total*100) if p_total>0 else 0
        h_total = stats["hour_total"]; h_win = stats["hour_win"]
        h_acc = (h_win/h_total*100) if h_total>0 else 0
        hp_total = stats["hour_perfect_total"]; hp_win = stats["hour_perfect_win"]
        hp_acc = (hp_win/hp_total*100) if hp_total>0 else 0
        pk = datetime.now(timezone.utc) + timedelta(hours=5)
        _, okx, _ = get_okx_tf("5m")
        ex = get_exness()
        await context.bot.send_message(chat_id=CHAT_ID, text=f"⏰ 1 GHANTA REPORT - {pk.strftime('%I:%M %p')}\n\nEXNESS: {ex:.2f} | OKX: {okx:.2f}\n\n🔥 3/3 Combo: {p_win} WIN / {p_total} = {p_acc:.0f}%\nIs Ghante: {h_win}/{h_total} = {h_acc:.0f}%\nPerfect Is Ghante: {hp_win}/{hp_total} = {hp_acc:.0f}%\n\nSirf 3/3 wali lo.")
        stats["hour_total"] = 0; stats["hour_win"] = 0
        stats["hour_perfect_total"] = 0; stats["hour_perfect_win"] = 0
    except Exception as e:
        print(f"Hourly Error: {e}")

if __name__ == "__main__":
    from threading import Thread
    Thread(target=lambda: app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))).start()
    app_bot = ApplicationBuilder().token(TOKEN).build()
    app_bot.add_handler(CommandHandler("start", start))
    app_bot.add_handler(CommandHandler("test", test_cmd))
    app_bot.add_handler(CommandHandler("market", market_cmd))
    app_bot.add_handler(CommandHandler("gold", gold_cmd))
    app_bot.add_handler(CommandHandler("news", news_cmd))
    app_bot.add_handler(CommandHandler("signal", signal_cmd))
    app_bot.add_handler(CommandHandler("report", report_cmd))
    if app_bot.job_queue:
        app_bot.job_queue.run_repeating(auto_signal, interval=300, first=10)
        app_bot.job_queue.run_repeating(hourly_report, interval=3600, first=3600)
    print("Bot Started - Alda Msg...")
    app_bot.run_polling()
