import os, json, urllib.request, threading
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# --- RENDER PORT FIX - Is se Web Service wala error khatam hoga ---
app_flask = Flask(__name__)
@app_flask.route('/')
def home(): return "ICT Bot ON Hai Romi!"
def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)
threading.Thread(target=run_flask, daemon=True).start()
# --- FIX KHATAM ---

TOKEN = os.getenv("TOKEN")
MY_CHAT_ID = 5148654366
stats = {"win": 0, "loss": 0, "net": 0.0}

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

def get_candles(tf="5m", limit=100):
    try:
        url = f"https://api.binance.com/api/v3/klines?symbol=PAXGUSDT&interval={tf}&limit={limit}"
        data = get_json(url)
        closes = [float(c[4]) for c in data]
        highs = [float(c[2]) for c in data]
        lows = [float(c[3]) for c in data]
        return closes, highs, lows, data
    except: return [], [], [], []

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
    if signal=="NO TRADE": return 0, "WEAK - Trade Mat Lo"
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
    try:
        bn=get_json("https://api.binance.com/api/v3/ticker/price?symbol=PAXGUSDT"); ex_p=round(float(bn["price"]),2)
    except: ex_p=okx_p
    return ex_p, okx_p

def get_signal():
    m5=analyze_tf("M5","5m"); m10=analyze_tf("M10","15m"); m30=analyze_tf("M30","30m")
    ex_p, okx_p=get_okx_exness()
    if not m5: return None
    signal="NO TRADE"; entry="-"; tp="-"; sl="-"; reason="No ICT Setup"; price=m5["price"]
    if "FAKE BREAKOUT DOWN" in m5["fake"] or "SWEEP DOWN" in m5["fake"]:
        signal="BUY"; entry=price; tp=round(price+20,2); sl=round(price-7,2); reason="FAKE BREAKOUT - Support tod ke wapas - ICT BUY"
    elif "FAKE BREAKOUT UP" in m5["fake"] or "SWEEP UP" in m5["fake"]:
        signal="SELL"; entry=price; tp=round(price-20,2); sl=round(price+7,2); reason="FAKE BREAKOUT - Resistance tod ke wapas - ICT SELL"
    elif m5["trend"]=="BULLISH" and m30["trend"]!="BEARISH" and m5["fvg"]=="BULLISH FVG":
        signal="BUY"; entry=price; tp=round(price+20,2); sl=round(price-7,2); reason="ICT BUY - Support + Bullish FVG + OB"
    elif m5["trend"]=="BEARISH" and m30["trend"]!="BULLISH" and m5["fvg"]=="BEARISH FVG":
        signal="SELL"; entry=price; tp=round(price-20,2); sl=round(price+7,2); reason="ICT SELL - Resistance + Bearish FVG + OB"
    elif m5["trend"]=="BULLISH" and m5["rsi"]<30:
        signal="BUY"; entry=price; tp=round(price+15,2); sl=round(price-7,2); reason="ICT BUY - Oversold + Bullish"
    elif m5["trend"]=="BEARISH" and m5["rsi"]>70:
        signal="SELL"; entry=price; tp=round(price-15,2); sl=round(price+7,2); reason="ICT SELL - Overbought + Bearish"
    strength, slabel = get_strength(signal, m5, m10, m30)
    return {"signal":signal,"entry":entry,"tp":tp,"sl":sl,"reason":reason,"m5":m5,"m10":m10,"m30":m30,"ex":ex_p,"okx":okx_p,"strength":strength,"strength_label":slabel}

def format_signal(s):
    if not s: return "Data nahi mila, 1 min baad /signal bhejo"
    icon="🚫" if s["signal"]=="NO TRADE" else "✅"
    msg=f"{icon} {s['signal']} | XAU/USD | ICT\n⭐ STRENGTH: {s['strength']}% - {s['strength_label']}\n\n"
    msg+=f"ENTRY: {s['entry']}\nTP: {s['tp']}\nSL: {s['sl']}\nRRR: 3.0 | Risk: $10 | Lot: 0.01\n\n"
    for k in ["m5","m10","m30"]:
        d=s[k]; msg+=f"--- {d['tf']} ---\nPrice: {d['price']} | Trend: {d['trend']}\nRSI: {d['rsi']} | EMA50: {d['ema50']} | EMA200: {d['ema200']}\nSupport: {d['sup']} | Resistance: {d['res']}\nFVG: {d['fvg']} | OB: {d['ob']} | BOS: {d['bos']}\nFake: {d['fake']}\n\n"
    msg+=f"EXNESS: {s['ex']} | OKX: {s['okx']}\nWIN {stats['win']} - LOSS {stats['loss']} | Net: ${stats['net']}\n\nReason: {s['reason']}\n{datetime.now().strftime('%I:%M %p')} | ICT LIVE"
    return msg

async def send_auto(context: ContextTypes.DEFAULT_TYPE):
    s=get_signal(); await context.bot.send_message(chat_id=MY_CHAT_ID, text=format_signal(s))
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ ICT Bot ON Romi!\nM5/M10/M30 - ICT + SR + Fake Breakout + Strength")
async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(format_signal(get_signal()))
async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"STATS\nWIN: {stats['win']}\nLOSS: {stats['loss']}\nNet: ${stats['net']}")
def main():
    app=Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.job_queue.run_repeating(send_auto, interval=300, first=10)
    print("ICT Bot Started"); app.run_polling()
if __name__=="__main__": main()
