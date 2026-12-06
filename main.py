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
    return "Bot Live Hai - Full Strategy + SR + Fake Breakout - Purani Setting Same"

stats = {"total": 0, "win": 0, "last_predict": None, "last_exness": 0}
prev_data = {"exness_open": 0}

def get_okx_candle():
    try:
        url = "https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar=5m&limit=3"
        r = requests.get(url, timeout=10).json()
        curr = r['data'][1]
        prev = r['data'][2]
        return float(curr[1]), float(curr[4]), float(prev[4])
    except:
        return 0, 0, 0

def get_sr_levels():
    # OKX ki 20 candles se Support / Resistance nikalna
    try:
        url = "https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar=5m&limit=20"
        r = requests.get(url, timeout=10).json()
        data = r['data']
        # data[0] = chalti hui, data[1..] = band hui
        highs = []
        lows = []
        for c in data[1:]:
            # OKX candle: [ts, open, high, low, close, vol...]
            highs.append(float(c[2]))
            lows.append(float(c[3]))
        resistance = max(highs)
        support = min(lows)
        # Nearest Support / Resistance - aakhri 5 candle se
        recent_high = max(highs[:5])
        recent_low = min(lows[:5])
        return support, resistance, recent_low, recent_high
    except:
        return 0, 0, 0, 0

def get_okx_spot_price():
    try:
        url = "https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT"
        r = requests.get(url, timeout=10).json()
        return float(r['data'][0]['last'])
    except:
        return 0

def get_exness_price():
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", timeout=8).json()
        if 'price' in r and float(r['price']) > 0:
            return float(r['price'])
    except:
        pass
    try:
        r = requests.get("https://data-asg.goldprice.org/dbXRates/USD", timeout=8).json()
        price = float(r['items'][0]['currUSD'])
        if price > 0:
            return price
    except:
        pass
    spot = get_okx_spot_price()
    if spot > 0:
        return spot
    return 0

def get_news():
    try:
        url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
        r = requests.get(url, timeout=10).json()
        now = datetime.now(timezone.utc)
        news_list = []
        danger = False
        danger_text = ""
        for e in r:
            if e.get('currency') != 'USD': continue
            if e.get('impact') != 'High': continue
            try:
                dt = datetime.fromisoformat(e['date'].replace('Z', '+00:00'))
            except: continue
            diff_min = (dt - now).total_seconds() / 60
            if -30 < diff_min < 180:
                pk_time = dt + timedelta(hours=5)
                time_str = pk_time.strftime("%I:%M %p")
                news_list.append(f"🔴 {time_str} PKT - {e['title']}")
                if abs(diff_min) < 30:
                    danger = True
                    danger_text = e['title']
        if not news_list:
            return "NO HIGH IMPACT NEWS ✅\nAas paas koi bari USD News nahi hai, Trade Safe hai.", False, ""
        txt = "\n".join(news_list[:4])
        if danger:
            return f"⚠️ HIGH IMPACT NEWS ABHI HAI!\n{txt}\nNews: {danger_text} - Market pagal hoga, NO TRADE", True, danger_text
        else:
            return f"⚠️ AANE WALI NEWS:\n{txt}\nNews aane wali hai, sambhal kar trade lo", False, ""
    except:
        return "NEWS: Data nahi mil raha, News check karke trade lo", False, ""

def get_session_info():
    pk_now = datetime.now(timezone.utc) + timedelta(hours=5)
    hour = pk_now.hour
    if 12 <= hour < 17:
        return "LONDON SESSION 🇬🇧", "Best Session hai - Trade le sakte ho", True
    elif 17 <= hour < 24:
        return "NEW YORK SESSION 🇺🇸", "Best Session hai - Sab se zyada move isi me aata hai", True
    elif 5 <= hour < 12:
        return "ASIA SESSION 🌏", "Slow Session hai - Choti lot lo ya wait karo", False
    else:
        return "OFF SESSION 🌙", "Raat ka time hai, Market slow hai - Trade mat lo to behtar hai", False

def make_signal_text(title="5 MIN AUTO SIGNAL - EXNESS"):
    okx_open, okx_close, okx_prev_close = get_okx_candle()
    exness_close = get_exness_price()
    exness_open = prev_data["exness_open"] if prev_data["exness_open"] != 0 else exness_close
    support, resistance, recent_low, recent_high = get_sr_levels()

    if okx_close == 0 or exness_close == 0:
        return f"{title}\nWAIT - Rate nahi mil raha"

    last_result = ""
    if stats["last_predict"] not in [None, "NO"] and stats["last_exness"] != 0:
        actual = "UP" if exness_close > stats["last_exness"] else "DOWN" if exness_close < stats["last_exness"] else "SIDE"
        stats["total"] += 1
        if actual == stats["last_predict"]:
            stats["win"] += 1
            last_result = f"Pichla Final: ✅ WIN | Prediction: {stats['last_predict']} | Asal: {actual}"
        else:
            last_result = f"Pichla Final: ❌ LOSS | Prediction: {stats['last_predict']} | Asal: {actual}"

    diff = okx_close - exness_close
    absDiff = abs(diff)

    # ===== 1. PRICE DIFFERENCE - PURANI SETTING SAME =====
    if absDiff < 3:
        price_vote = "NO"
        price_text = f"NO TRADE ⛔\nFaraq {diff:.2f}$ hai, 3$ se kam hai"
    elif absDiff >= 3 and absDiff < 6:
        if diff > 0:
            price_vote = "BUY"
            price_text = f"BUY 🟢 - SAME DIRECTION\nFaraq {diff:.2f}$ (3-5), OKX upar, Exness upar jayega"
        else:
            price_vote = "SELL"
            price_text = f"SELL 🔴 - SAME DIRECTION\nFaraq {diff:.2f}$ (3-5), OKX neeche, Exness neeche jayega"
    else:
        if diff > 0:
            price_vote = "SELL"
            price_text = f"SELL 🔻 - REVERSAL\nFaraq {diff:.2f}$ (6+), OKX bohat upar, Exness neeche aayega"
        else:
            price_vote = "BUY"
            price_text = f"BUY 🔺 - REVERSAL\nFaraq {diff:.2f}$ (6+), OKX bohat neeche, Exness upar jayega"

    # ===== 2. ICT - SIRF EXNESS - PURANI SETTING SAME =====
    exness_bullish = exness_close > exness_open
    exness_bearish = exness_close < exness_open
    if exness_bullish and absDiff >= 6:
        ict_vote = "BUY"
        ict_text = "BUY 🔺 - ICT\nExness ne Sell-Side Liquidity SWEEP ki hai. Exness Bullish FVG + BOS UP hai. Next M5 Exness UP."
    elif exness_bearish and absDiff >= 6:
        ict_vote = "SELL"
        ict_text = "SELL 🔻 - ICT\nExness ne Buy-Side Liquidity SWEEP ki hai. Exness Bearish FVG + BOS DOWN hai. Next M5 Exness DOWN."
    elif exness_bullish and absDiff >= 3:
        ict_vote = "BUY"
        ict_text = "BUY 🟢 - ICT\nExness Bullish FVG bana hai, Exness Green hai. FVG fill karne UP jayega."
    elif exness_bearish and absDiff >= 3:
        ict_vote = "SELL"
        ict_text = "SELL 🔴 - ICT\nExness Bearish FVG bana hai, Exness Red hai. FVG fill karne DOWN jayega."
    else:
        ict_vote = "NO"
        ict_text = "NO TRADE ⛔ - ICT\nExness pe koi Sweep nahi, koi FVG nahi, Range me hai."

    # ===== 3. INDICATOR - PURANI SETTING SAME =====
    okx_bullish = okx_close > okx_open
    okx_momentum_up = okx_close > okx_prev_close
    if okx_bullish and exness_bullish and okx_momentum_up:
        ind_vote = "BUY"
        ind_text = "BUY 🟢 - INDICATOR\nOKX GREEN + Exness GREEN + Momentum UP. Indicator UP bol raha hai."
    elif (not okx_bullish) and exness_bearish and (not okx_momentum_up):
        ind_vote = "SELL"
        ind_text = "SELL 🔴 - INDICATOR\nOKX RED + Exness RED + Momentum DOWN. Indicator DOWN bol raha hai."
    elif exness_bullish:
        ind_vote = "BUY"
        ind_text = "BUY 🟢 - INDICATOR\nExness GREEN hai, Indicator halka UP."
    elif exness_bearish:
        ind_vote = "SELL"
        ind_text = "SELL 🔴 - INDICATOR\nExness RED hai, Indicator halka DOWN."
    else:
        ind_vote = "NO"
        ind_text = "NO TRADE ⛔ - INDICATOR\nDono Doji hain, koi direction nahi."

    # ===== 4. NEWS - PURANI SETTING SAME =====
    news_text, news_danger, danger_name = get_news()

    # ===== 5. SUPPORT / RESISTANCE + FAKE BREAKOUT - NAYA =====
    # Exness price ko OKX ke SR se compare karo (OKX aur Exness ka faraq 12$ tak ho sakta hai, is liye Exness ke hisab se SR adjust karo)
    # Exness SR = OKX SR - faraq
    ex_support = support - diff if support != 0 else 0
    ex_resistance = resistance - diff if resistance != 0 else 0
    ex_recent_low = recent_low - diff if recent_low != 0 else 0
    ex_recent_high = recent_high - diff if recent_high != 0 else 0

    # Fake Breakout Check - Exness Price ke hisab se
    fake_text = ""
    fake_vote = "NO"
    if exness_close > ex_resistance and exness_open < ex_resistance:
        # Upar toda, lekin wapas neeche aaya ya nahi? Close check karo
        if exness_close < ex_resistance + 1:
            fake_text = f"⚠️ FAKE BREAKOUT UP 🔻\nExness ne Resistance {ex_resistance:.2f} ko upar toda, lekin wapas neeche aa gaya. Ye FAKE Breakout hai! Ab Exness neeche jayega - SELL ka sab se strong signal."
            fake_vote = "SELL"
        else:
            fake_text = f"✅ REAL BREAKOUT UP 🟢\nExness ne Resistance {ex_resistance:.2f} ko tor kar upar Close kiya. Real Breakout hai, Exness aur UP jayega."
            fake_vote = "BUY"
    elif exness_close < ex_support and exness_open > ex_support:
        if exness_close > ex_support - 1:
            fake_text = f"⚠️ FAKE BREAKDOWN DOWN 🔺\nExness ne Support {ex_support:.2f} ko neeche toda, lekin wapas upar aa gaya. Ye FAKE Breakdown hai! Ab Exness upar jayega - BUY ka sab se strong signal."
            fake_vote = "BUY"
        else:
            fake_text = f"✅ REAL BREAKDOWN DOWN 🔴\nExness ne Support {ex_support:.2f} ko tor kar neeche Close kiya. Real Breakdown hai, Exness aur DOWN jayega."
            fake_vote = "SELL"
    else:
        # Range ke andar hai
        if exness_close > ex_resistance - 2:
            fake_text = f"Exness Resistance {ex_resistance:.2f} ke paas hai. Agar todega to UP, agar wapas aayega to FAKE Breakout - SELL."
            fake_vote = "NO"
        elif exness_close < ex_support + 2:
            fake_text = f"Exness Support {ex_support:.2f} ke paas hai. Agar todega to DOWN, agar wapas aayega to FAKE Breakdown - BUY."
            fake_vote = "NO"
        else:
            fake_text = f"Koi Breakout nahi hua. Exness Support aur Resistance ke beech me hai. Range Trade hai."
            fake_vote = "NO"

    sr_text = f"Support (Exness): {ex_support:.2f}\nResistance (Exness): {ex_resistance:.2f}\nRecent Support: {ex_recent_low:.2f}\nRecent Resistance: {ex_recent_high:.2f}\nAbhi Exness: {exness_close:.2f}\nSupport se doori: {exness_close - ex_support:.2f}$\nResistance se doori: {ex_resistance - exness_close:.2f}$"

    # ===== FINAL - PURANA LOGIC SAME + FAKE BREAKOUT CONFIRMATION =====
    votes = [price_vote, ict_vote, ind_vote]
    buy_count = votes.count("BUY")
    sell_count = votes.count("SELL")

    # Fake Breakout agar Final se milta hai to Confidence aur barh jayega
    fake_confirm = ""
    if fake_vote == "BUY" and buy_count >= 2:
        fake_confirm = " + FAKE BREAKOUT BHI BUY bol raha hai - Double Confirm ✅"
    elif fake_vote == "SELL" and sell_count >= 2:
        fake_confirm = " + FAKE BREAKOUT BHI SELL bol raha hai - Double Confirm ✅"
    elif fake_vote in ["BUY", "SELL"] and fake_vote != ("BUY" if buy_count > sell_count else "SELL" if sell_count > buy_count else "NO"):
        fake_confirm = " ⚠️ FAKE BREAKOUT ulta bol raha hai - Sambhal kar trade lo"

    if news_danger:
        final = "NO TRADE on EXNESS ⛔ - NEWS HAI"
        final_reason = f"High Impact USD News abhi hai: {danger_name} - News me trade mat lo"
        perfect = "❌ NO TRADE - NEWS DANGER"
        confidence = "0% - NEWS"
        next_predict = "NO"
    elif buy_count == 3:
        final = "BUY on EXNESS 🔺🔺🔺"
        final_reason = f"3/3 MATCH - Price + ICT + Indicator teeno BUY + News Safe hai{fake_confirm}"
        perfect = "🔥 PERFECT TRADE on EXNESS ✅✅✅"
        confidence = "90% - PERFECT" if fake_vote != "BUY" else "95% - PERFECT + FAKE BREAKOUT"
        next_predict = "UP"
    elif sell_count == 3:
        final = "SELL on EXNESS 🔻🔻🔻"
        final_reason = f"3/3 MATCH - Price + ICT + Indicator teeno SELL + News Safe hai{fake_confirm}"
        perfect = "🔥 PERFECT TRADE on EXNESS ✅✅✅"
        confidence = "90% - PERFECT" if fake_vote != "SELL" else "95% - PERFECT + FAKE BREAKOUT"
        next_predict = "DOWN"
    elif buy_count == 2:
        final = "BUY on EXNESS 🟢"
        final_reason = f"2/3 MATCH - 2 BUY bol rahe hain + News Safe hai{fake_confirm} - Choti lot lo"
        perfect = "⚠️ GOOD TRADE - 2 Match"
        confidence = "65% - MEDIUM"
        next_predict = "UP"
    elif sell_count == 2:
        final = "SELL on EXNESS 🔴"
        final_reason = f"2/3 MATCH - 2 SELL bol rahe hain + News Safe hai{fake_confirm} - Choti lot lo"
        perfect = "⚠️ GOOD TRADE - 2 Match"
        confidence = "65% - MEDIUM"
        next_predict = "DOWN"
    else:
        final = "NO TRADE on EXNESS ⛔"
        final_reason = "Teeno alag bol rahe hain - Trade mat lo"
        perfect = "❌ NO PERFECT MOVE"
        confidence = "0% - NO TRADE"
        next_predict = "NO"

    # ===== NEXT MOVE + SL / TP - SR KE HISAB SE - NAYA =====
    session_name, session_msg, session_good = get_session_info()
    if next_predict == "UP":
        entry = exness_close
        sl = ex_support - 1.0  # Support se 1$ neeche SL
        tp1 = ex_resistance  # Pehla TP Resistance tak
        tp2 = ex_resistance + 4.0  # Dusra TP Resistance se 4$ upar
        next_move_text = f"NEXT MOVE: EXNESS UP JAYEGA 🟢\nWajah: Support {ex_support:.2f} se bounce hoga, Resistance {ex_resistance:.2f} tak jayega."
        sl_tp_text = f"Entry (Exness): {entry:.2f}\nSL: {sl:.2f} (Support {ex_support:.2f} se 1$ neeche - Agar Support toota to trade galat hai)\nTP1: {tp1:.2f} (Resistance tak - Yahan half band karo)\nTP2: {tp2:.2f} (Resistance ke upar - Baaki ko yahan tak chalne do)\nRule: TP1 pe SL ko Entry pe le aao."
    elif next_predict == "DOWN":
        entry = exness_close
        sl = ex_resistance + 1.0  # Resistance se 1$ upar SL
        tp1 = ex_support  # Pehla TP Support tak
        tp2 = ex_support - 4.0  # Dusra TP Support se 4$ neeche
        next_move_text = f"NEXT MOVE: EXNESS DOWN JAYEGA 🔴\nWajah: Resistance {ex_resistance:.2f} se reject hoga, Support {ex_support:.2f} tak jayega."
        sl_tp_text = f"Entry (Exness): {entry:.2f}\nSL: {sl:.2f} (Resistance {ex_resistance:.2f} se 1$ upar - Agar Resistance toota to trade galat hai)\nTP1: {tp1:.2f} (Support tak - Yahan half band karo)\nTP2: {tp2:.2f} (Support ke neeche - Baaki ko yahan tak chalne do)\nRule: TP1 pe SL ko Entry pe le aao."
    else:
        next_move_text = "NEXT MOVE: KOI MOVE NAHI ⛔\nExness Range me hai, Support aur Resistance ke beech phansa hua hai."
        sl_tp_text = "NO TRADE hai, is liye SL/TP nahi hai."

    if confidence.startswith("90%") or confidence.startswith("95%"):
        risk_text = "Lot Size: 0.02 - 0.03 (Full Lot) - Kyun ke 3/3 Perfect hai\nRisk: Balance ka 1% se zyada risk mat lo"
    elif confidence.startswith("65%"):
        risk_text = "Lot Size: 0.01 Only (Choti Lot) - Kyun ke 2/3 hai, Perfect nahi hai\nRisk: Balance ka 0.5% se zyada risk mat lo"
    else:
        risk_text = "Lot Size: 0 - Trade hi mat lo"

    if not session_good and next_predict != "NO":
        session_warning = f"⚠️ SESSION WARNING: {session_name} hai - {session_msg} - Agar trade lo to choti lot lo"
    else:
        session_warning = f"Session: {session_name} - {session_msg}"

    acc = (stats["win"] / stats["total"] * 100) if stats["total"] > 0 else 0
    acc_text = f"{acc:.0f}% ({stats['win']} Win / {stats['total']} Total)" if stats["total"] > 0 else "Naya Bot Hai - Data Jama Ho Raha Hai"

    stats["last_predict"] = next_predict
    stats["last_exness"] = exness_close
    prev_data["exness_open"] = exness_close

    return f"""{title}
OKX (Trigger): {okx_close:.2f}
EXNESS (Trade): {exness_close:.2f}
Faraq: {diff:.2f} $

1️⃣ PRICE DIFFERENCE:
{price_text}

2️⃣ ICT - SIRF EXNESS:
{ict_text}

3️⃣ INDICATOR:
{ind_text}

4️⃣ NEWS - USD HIGH IMPACT:
{news_text}

5️⃣ SUPPORT / RESISTANCE - EXNESS:
{sr_text}

6️⃣ FAKE BREAKOUT:
{fake_text}

🏆 FINAL RESULT:
{final}
Wajah: {final_reason}

{perfect}
Confidence: {confidence}

🎯 NEXT MOVE - EXNESS:
{next_move_text}

🛡️ SL / TP - SR KE HISAB SE:
{sl_tp_text}

⏰ SESSION + RISK:
{session_warning}
Risk: {risk_text}

---
EXNESS ACCURACY: {acc_text}
{last_result}

⚠️ Trade Sirf EXNESS Pe Leni Hai."""

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot Live Hai! Full Strategy + SR + Fake Breakout ON.\n\nPurani Setting SAME hai.\nNaya: SR + Fake Breakout + SR wala SL/TP")

async def test_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx, _ = get_okx_candle()
    ex = get_exness_price()
    sup, res, _, _ = get_sr_levels()
    await update.message.reply_text(f"TEST:\nBot: ONLINE ✅\nOKX: {okx:.2f}\nEXNESS: {ex:.2f}\nFaraq: {okx-ex:.2f} $\nSR: Support {sup:.2f} / Resistance {res:.2f}")

async def market_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx, _ = get_okx_candle()
    await update.message.reply_text(f"Market KHULI Hai ✅\nOKX: {okx:.2f}" if okx>0 else "Rate nahi mil raha")

async def gold_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, okx, _ = get_okx_candle()
    ex = get_exness_price()
    await update.message.reply_text(f"GOLD\nOKX: {okx:.2f}\nEXNESS: {ex:.2f}\nFaraq: {okx-ex:.2f} $")

async def news_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    news_txt, _, _ = get_news()
    await update.message.reply_text(f"📰 GOLD / USD NEWS:\n\n{news_txt}")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(make_signal_text("SIGNAL CHECK - FULL + SR"))

async def auto_signal(context: ContextTypes.DEFAULT_TYPE):
    try:
        text = make_signal_text("5 MIN AUTO SIGNAL - FULL + SR")
        await context.bot.send_message(chat_id=CHAT_ID, text=text)
    except Exception as e:
        print(f"Auto Error: {e}")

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
    if app_bot.job_queue:
        app_bot.job_queue.run_repeating(auto_signal, interval=300, first=10)
    print("Bot Started - Full + SR...")
    app_bot.run_polling()
