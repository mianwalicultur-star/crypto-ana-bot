import os, json, urllib.request, threading, time, traceback
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# --- RENDER PORT FIX ---
app_flask = Flask(__name__)
@app_flask.route('/')
def home(): return "ICT Bot ON Hai Romi!"
def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)
threading.Thread(target=run_flask, daemon=True).start()

TOKEN = os.getenv("TOKEN")
MY_CHAT_ID = 5148654366
stats = {"win": 0, "loss": 0, "net": 0.0}

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

def get_candles(tf="5m", limit=100):
    try:
        url = f"https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar={tf}&limit={limit}"
        data = get_json(url)["data"][::-1]
        closes = [float(c[4]) for c in data]
        highs = [float(c[2]) for c in data]
        lows = [float(c[3]) for c in data]
        fake = [[0, c[1], c[2], c[3], c[4], 0] for c in data]
        return closes, highs, lows, fake
    except Exception as e:
        print("OKX Fail:", e)
    try:
        bybit_tf = {"5m":"5","15m":"15","30m":"30"}[tf]
        url = f"https://api.bybit.com/v5/market/kline?category=linear&symbol=XAUUSDT&interval={bybit_tf}&limit={limit}"
        data = get_json(url)["result"]["list"][::-1]
        closes = [float(c[4]) for c in data]
        highs = [float(c[2]) for c in data]
        lows = [float(c[3]) for c in data]
        fake = [[0, c[1], c[2], c[3], c[4], 0] for c in data]
        return closes, highs, lows, fake
    except Exception as e:
        print("BYBIT Fail:", e)
    return [], [], [], []

def rsi_calc(closes, period=14):
    if len(closes) < period+1: return 50
    gains, losses = 0, 0
    for i in range(1, period+1):
        d = closes[-i] - closes[-i-1]
        if d > 0: gains += d
        else: losses += -d
    if losses == 0: return 80
    rs = (gains/period) / (losses/period)
    return round(100 - (100/(1+rs)), 1)

def ema_calc(closes, period):
    if len(closes) < period: return closes[-1] if closes else 0
    k = 2/(period+1); ema = closes[0]
    for c in closes: ema = c*k + ema*(1-k)
    return round(ema, 2)

def get_sr(highs, lows):
    if not highs: return 0, 0
    return round(min(lows[-50:]),2), round(max(highs[-50:]),2)

def check_fvg(data):
    if len(data) < 3: return "NO"
    c1_high=float(data[-3][2]); c3_low=float(data[-1][3])
    c1_low=float(data[-3][3]); c3_high=float(data[-1][2])
    if c1_high < c3_low: return "BULLISH FVG"
    if c1_low > c3_high: return "BEARISH FVG"
    return "NO"

def check_ob(data):
    if len(data) < 5: return "NO"
    if float(data[-1][4]) > float(data[-1][1]): return "BULLISH OB"
    else: return "BEARISH OB"

def check_fake_breakout(data, sup, res):
    if len(data) < 5: return "NO"
    last_high=float(data[-1][2]); last_low=float(data[-1][3]); last_close=float(data[-1][4])
    if last_high > res and last_close < res: return "FAKE BREAKOUT UP - SELL"
    if last_low < sup and last_close > sup: return "FAKE BREAKOUT DOWN - BUY"
    if last_low < sup and (last_close - last_low) > 5: return "LIQUIDITY SWEEP DOWN - BUY"
    if last_high > res and (last_high - last_close) > 5: return "LIQUIDITY SWEEP UP - SELL"
    return "NO"

def analyze_tf(tf_label, binance_tf):
    closes, highs, lows, data = get_candles(binance_tf, 100)
    if not closes: return None
    price = closes[-1]
    rsi = rsi_calc(closes); ema50 = ema_calc(closes, 50); ema200 = ema_calc(closes, 200)
    sup, res = get_sr(highs, lows)
    fvg = check_fvg(data); ob = check_ob(data); fake = check_fake_breakout(data, sup, res)
    if price > ema50 and price > ema200: trend="BULLISH"
    elif price < ema50 and price < ema200: trend="BEARISH"
    else: trend="SIDEWAYS"
    bos="NO"
    if price > res: bos="BOS UP"
    if price < sup: bos="BOS DOWN"
    return {"tf":tf_label,"price":round(price,2),"rsi":rsi,"ema50":ema50,"ema200":ema200,"sup":sup,"res":res,"fvg":fvg,"ob":ob,"trend":trend,"bos":bos,"fake":fake}

def get_strength(signal, m5, m10, m30):
    if signal not in ["BUY","SELL"]: return 0, "WAIT - Setup bann raha hai"
    score=0; lst=[]
    if signal=="BUY":
        if m5["trend"]=="BULLISH": score+=10; lst.append("M5 Bullish")
        if m10["trend"]=="BULLISH": score+=10; lst.append("M10 Bullish")
        if m30["trend"]=="BULLISH": score+=10; lst.append("M30 Bullish")
    else:
        if m5["trend"]=="BEARISH": score+=10; lst.append("M5 Bearish")
        if m10["trend"]=="BEARISH": score+=10; lst.append("M10 Bearish")
        if m30["trend"]=="BEARISH": score+=10; lst.append("M30 Bearish")
    if "BULLISH" in m5["fvg"] and signal=="BUY": score+=10; lst.append("Bullish FVG")
    if "BEARISH" in m5["fvg"] and signal=="SELL": score+=10; lst.append("Bearish FVG")
    if "BULLISH" in m5["ob"] and signal=="BUY": score+=10; lst.append("Bullish OB")
    if "BEARISH" in m5["ob"] and signal=="SELL": score+=10; lst.append("Bearish OB")
    if "FAKE" in m5["fake"] or "SWEEP" in m5["fake"]: score+=20; lst.append("Fake Breakout")
    price=m5["price"]
    if signal=="BUY" and abs(price-m5["sup"])<6: score+=15; lst.append("Support Pe")
    if signal=="SELL" and abs(price-m5["res"])<6: score+=15; lst.append("Resistance Pe")
    if signal=="BUY" and m5["rsi"]<40: score+=15; lst.append("RSI Oversold")
    if signal=="SELL" and m5["rsi"]>60: score+=15; lst.append("RSI Overbought")
    if score>=80: label="🔥 VERY STRONG - Full Lot Lo"
    elif score>=60: label="✅ STRONG - Trade Lo"
    elif score>=40: label="⚠️ MEDIUM - Half Lot"
    else: label="🚫 WEAK - Mat Lo"
    return score, label+" | "+", ".join(lst)

def get_okx_exness():
    try:
        okx=get_json("https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT-SWAP"); okx_p=round(float(okx["data"][0]["last"]),2)
    except: okx_p=0
    return okx_p, okx_p

def get_signal():
    m5=analyze_tf("M5","5m"); m10=analyze_tf("M10","15m"); m30=analyze_tf("M30","30m")
    ex_p, okx_p=get_okx_exness()
    if not m5: return None
    price=m5["price"]; sup=m5["sup"]; res=m5["res"]
    signal="WAIT"; entry="-"; tp="-"; sl="-"; reason="Abhi ICT Setup Pura Nahi"; plan=""
    if "FAKE BREAKOUT DOWN" in m5["fake"] or "SWEEP DOWN" in m5["fake"]:
        signal="BUY"; entry=price; tp=round(price+20,2); sl=round(price-7,2)
        reason="ICT BUY - Fake Breakout Down + Liquidity Sweep"
        plan="Abhi BUY lo, Fake Breakout confirm ho gaya hai"
    elif "FAKE BREAKOUT UP" in m5["fake"] or "SWEEP UP" in m5["fake"]:
        signal="SELL"; entry=price; tp=round(price-20,2); sl=round(price+7,2)
        reason="ICT SELL - Fake Breakout Up + Liquidity Sweep"
        plan="Abhi SELL lo, Fake Breakout confirm ho gaya hai"
    elif m5["fvg"]=="BULLISH FVG" and "BULLISH" in m5["ob"]:
        signal="BUY"; entry=price; tp=round(price+20,2); sl=round(price-7,2)
        reason="ICT BUY - Bullish FVG + Bullish OB"
        plan="Abhi BUY lo, FVG + OB dono Bullish hain"
    elif m5["fvg"]=="BEARISH FVG" and "BEARISH" in m5["ob"]:
        signal="SELL"; entry=price; tp=round(price-20,2); sl=round(price+7,2)
        reason="ICT SELL - Bearish FVG + Bearish OB"
        plan="Abhi SELL lo, FVG + OB dono Bearish hain"
    else:
        if abs(price - sup) < 15:
            signal="WAIT FOR BUY"; entry=sup; tp=round(sup+20,2); sl=round(sup-7,2)
            reason=f"Price Support {sup} ke paas hai"
            plan=f"AGAR Market {sup} (Support + OB) pe aaye AUR wahan Bullish Candle bane TO BUY Karna. Pehle BUY mat karna."
        elif abs(price - res) < 15:
            signal="WAIT FOR SELL"; entry=res; tp=round(res-20,2); sl=round(res+7,2)
            reason=f"Price Resistance {res} ke paas hai"
            plan=f"AGAR Market {res} (Resistance + OB) pe aaye AUR wahan Bearish Candle bane TO SELL Karna. Pehle SELL mat karna."
        else:
            signal="WAIT"; entry=sup if m30["trend"]=="BULLISH" else res
            tp=round(entry+20,2) if m30["trend"]=="BULLISH" else round(entry-20,2)
            sl=round(entry-7,2) if m30["trend"]=="BULLISH" else round(entry+7,2)
            plan=f"Market beech me hai. Support {sup} pe BUY ka wait karo, Resistance {res} pe SELL ka wait karo. Beech me Trade Mat Lo."
    strength, slabel = get_strength(signal, m5, m10, m30)
    return {"signal":signal,"entry":entry,"tp":tp,"sl":sl,"reason":reason,"plan":plan,"m5":m5,"m10":m10,"m30":m30,"ex":ex_p,"okx":okx_p,"strength":strength,"strength_label":slabel}

def format_signal(s):
    if not s: return "Data nahi mila, 1 min baad /signal bhejo"
    m5=s["m5"]; m30=s["m30"]
    icon="✅" if s["signal"] in ["BUY","SELL"] else "⏳"
    msg=f"{icon} ICT SIGNAL: {s['signal']} | XAU/USD\n⭐ STRENGTH: {s['strength']}% - {s['strength_label']}\n\n"
    msg+=f"📍 SUPPORT / RESISTANCE:\nSupport: {m5['sup']} | Resistance: {m5['res']}\nPrice Abhi: {m5['price']}\n\n"
    msg+=f"🧠 ICT ANALYSIS:\nFVG: {m5['fvg']}\nOB: {m5['ob']}\nBOS: {m5['bos']}\nFake Breakout: {m5['fake']}\nTrend M5: {m5['trend']} | M30: {m30['trend']}\n\n"
    rsi_txt = "Oversold - Upar jane ka ishara" if m5['rsi']<30 else "Overbought - Neeche ane ka ishara" if m5['rsi']>70 else "Neutral - Koi wazeh ishara nahi"
    ema_txt = "Price EMA50 ke Upar hai - Bullish" if m5['price']>m5['ema50'] else "Price EMA50 ke Neeche hai - Bearish"
    msg+=f"📊 INDICATOR KYA BOL RAHA HAI:\nRSI {m5['rsi']}: {rsi_txt}\nEMA: {ema_txt} (EMA50: {m5['ema50']} | EMA200: {m5['ema200']})\nNote: Indicator sirf mashwara hai, Signal ICT pe hai\n\n"
    msg+=f"🎯 TRADE PLAN - KAB TRADE LENI HAI:\n{s['plan']}\n\n"
    msg+=f"ENTRY: {s['entry']}\nSL: {s['sl']} (Is se neeche/upar gaya to Trade galat)\nTP: {s['tp']}\nRRR: 3.0 | Lot: 0.01\n\n"
    msg+=f"Reason: {s['reason']}\nEXNESS: {s['ex']} | OKX: {s['okx']}\n{datetime.now().strftime('%I:%M %p')} | ICT LIVE"
    return msg

async def send_auto(context: ContextTypes.DEFAULT_TYPE):
    try:
        s=get_signal(); await context.bot.send_message(chat_id=MY_CHAT_ID, text=format_signal(s))
    except Exception as e:
        print("Auto Send Error:", e)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ ICT Bot ON Romi!\nM5/M10/M30 - ICT + SR + Fake Breakout + Strength + Trade Plan")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(format_signal(get_signal()))

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"STATS\nWIN: {stats['win']}\nLOSS: {stats['loss']}\nNet: ${stats['net']}")

def main():
    try:
        print("TOKEN Check:", "YES" if TOKEN else "NO - TOKEN MISSING!")
        if not TOKEN:
            print("TOKEN nahi mila, Environment me TOKEN dalo")
            while True: time.sleep(10)
        app=Application.builder().token(TOKEN).build()
        app.add_handler(CommandHandler("start", start))
        app.add_handler(CommandHandler("signal", signal_cmd))
        app.add_handler(CommandHandler("stats", stats_cmd))
        app.job_queue.run_repeating(send_auto, interval=300, first=10)
        print("ICT Bot Started")
        app.run_polling()
    except Exception as e:
        print("BOT CRASH ERROR:")
        traceback.print_exc()
        while True: time.sleep(10)

if __name__=="__main__": main()
