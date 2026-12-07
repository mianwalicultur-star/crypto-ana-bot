import os, json, urllib.request, threading, time, traceback
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

app_flask = Flask(__name__)
@app_flask.route('/')
def home(): return "ICT + Pocket Bot ON Romi! Exness Gold"
def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)
threading.Thread(target=run_flask, daemon=True).start()

TOKEN = os.getenv("TOKEN")
MY_CHAT_ID = 5148654366

PAIRS = {
    "XAUUSD": "GC=F", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X", "AUDUSD": "AUDUSD=X", "USDCHF": "USDCHF=X",
    "USDCAD": "USDCAD=X", "NZDUSD": "NZDUSD=X", "EURGBP": "EURGBP=X",
    "EURJPY": "EURJPY=X", "GBPJPY": "GBPJPY=X",
    "BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD",
    "AAPL": "AAPL", "TSLA": "TSLA", "AMZN": "AMZN", "MSFT": "MSFT", "NVDA": "NVDA",
}

def get_json(url):
    sep = "&" if "?" in url else "?"
    url = f"{url}{sep}t={int(time.time())}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

# --- EXNESS GOLD PRICE - Spot Gold = Exness Price ---
def get_exness_gold():
    try:
        d = get_json("https://data-asg.goldprice.org/dbXRates/USD")
        return round(float(d["items"][0]["xauPrice"]), 2)
    except:
        try:
            d = get_json("https://api.gold-api.com/price/XAU")
            return round(float(d["price"]), 2)
        except: return 0

def get_candles(symbol, tf="5m", limit=100):
    try:
        if symbol == "GC=F":
            # Exness Gold - PAXG + Spot Fix
            spot = get_exness_gold()
            url2 = f"https://api.binance.com/api/v3/klines?symbol=PAXGUSDT&interval={tf}&limit={limit}"
            data2 = get_json(url2)
            closes = [float(c[4]) for c in data2]
            highs = [float(c[2]) for c in data2]
            lows = [float(c[3]) for c in data2]
            fake = [[0, c[1], c[2], c[3], c[4], 0] for c in data2]
            if spot > 0 and closes:
                diff = spot - closes[-1]
                if abs(diff) < 50:
                    closes = [c+diff for c in closes]
                    highs = [h+diff for h in highs]
                    lows = [l+diff for l in lows]
                    fake = [[0,0,h,l,c,0] for h,l,c in zip(highs,lows,closes)]
            return closes, highs, lows, fake
        url = f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?interval={tf}&range=2d"
        data = get_json(url)["chart"]["result"][0]
        q = data["indicators"]["quote"][0]
        closes = [float(x) for x in q["close"] if x is not None]
        highs = [float(x) for x in q["high"] if x is not None]
        lows = [float(x) for x in q["low"] if x is not None]
        fake = [[0,0,h,l,c,0] for h,l,c in zip(highs,lows,closes)]
        return closes[-limit:], highs[-limit:], lows[-limit:], fake[-limit:]
    except Exception as e:
        print(f"{symbol} Fail:", e)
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
    return ema

def get_sr(highs, lows):
    if not highs: return 0, 0
    return round(min(lows[-50:]),2), round(max(highs[-50:]),2)

def check_fvg(data):
    if len(data) < 3: return "NO"
    if float(data[-3][2]) < float(data[-1][3]): return "BULLISH FVG"
    if float(data[-3][3]) > float(data[-1][2]): return "BEARISH FVG"
    return "NO"

def check_ob(data):
    if len(data) < 5: return "NO"
    return "BULLISH OB" if float(data[-1][4]) > float(data[-1][1]) else "BEARISH OB"

def check_fake(data, sup, res):
    if len(data) < 5: return "NO"
    lh=float(data[-1][2]); ll=float(data[-1][3]); lc=float(data[-1][4])
    if lh > res and lc < res: return "FAKE BREAKOUT UP - SELL"
    if ll < sup and lc > sup: return "FAKE BREAKOUT DOWN - BUY"
    if ll < sup and (lc-ll)>5: return "LIQUIDITY SWEEP DOWN - BUY"
    if lh > res and (lh-lc)>5: return "LIQUIDITY SWEEP UP - SELL"
    return "NO"

def analyze_tf(pair_key, tf_label, tf):
    symbol = PAIRS.get(pair_key.upper(), "EURUSD=X")
    closes, highs, lows, data = get_candles(symbol, tf, 100)
    if not closes: return None
    price = closes[-1]
    rsi = rsi_calc(closes); ema50 = ema_calc(closes, 50); ema200 = ema_calc(closes, 200)
    sup, res = get_sr(highs, lows)
    fvg = check_fvg(data); ob = check_ob(data); fake = check_fake(data, sup, res)
    trend = "BULLISH" if price > ema50 and price > ema200 else "BEARISH" if price < ema50 and price < ema200 else "SIDEWAYS"
    bos = "BOS UP" if price > res else "BOS DOWN" if price < sup else "NO"
    return {"tf":tf_label,"price":round(price,4),"rsi":rsi,"ema50":round(ema50,4),"ema200":round(ema200,4),"sup":sup,"res":res,"fvg":fvg,"ob":ob,"trend":trend,"bos":bos,"fake":fake,"closes":closes}

def predict_next_m5(m5):
    if not m5: return "WAIT", 0, []
    price=m5["price"]; rsi=m5["rsi"]; closes=m5["closes"]
    up=0; down=0; reasons=[]
    if rsi < 30: up+=25; reasons.append("RSI Oversold - UP")
    elif rsi > 70: down+=25; reasons.append("RSI Overbought - DOWN")
    elif rsi < 45: up+=10; reasons.append("RSI Neeche se Upar")
    elif rsi > 55: down+=10; reasons.append("RSI Upar se Neeche")
    if price > m5["ema50"]: up+=20; reasons.append("Price EMA ke Upar")
    else: down+=20; reasons.append("Price EMA ke Neeche")
    if closes[-1] > closes[-3]: up+=15; reasons.append("Last 3 Candle UP")
    else: down+=15; reasons.append("Last 3 Candle DOWN")
    if abs(price-m5["sup"])/price < 0.001: up+=20; reasons.append("Support pe hai")
    if abs(price-m5["res"])/price < 0.001: down+=20; reasons.append("Resistance pe hai")
    total=up+down
    if up>down: return "🟢 UP - CALL", round(up/total*100) if total else 50, reasons
    else: return "🔴 DOWN - PUT", round(down/total*100) if total else 50, reasons

def get_full_signal(pair_key):
    m5=analyze_tf(pair_key,"M5","5m"); m10=analyze_tf(pair_key,"M10","15m"); m30=analyze_tf(pair_key,"M30","30m")
    if not m5: return None
    price=m5["price"]; sup=m5["sup"]; res=m5["res"]
    exness = get_exness_gold() if pair_key.upper()=="XAUUSD" else price

    # ICT Signal
    signal="WAIT"; entry="-"; tp="-"; sl="-"; reason="Abhi ICT Setup Pura Nahi"; plan="Wait karo, neeche dono plan dekho"
    if "FAKE BREAKOUT DOWN" in m5["fake"] or "SWEEP DOWN" in m5["fake"]:
        signal="BUY"; entry=price; tp=round(price+20,2); sl=round(price-7,2); reason="ICT BUY - Fake Breakout + Sweep"; plan="Abhi BUY lo"
    elif "FAKE BREAKOUT UP" in m5["fake"] or "SWEEP UP" in m5["fake"]:
        signal="SELL"; entry=price; tp=round(price-20,2); sl=round(price+7,2); reason="ICT SELL - Fake Breakout + Sweep"; plan="Abhi SELL lo"
    elif m5["fvg"]=="BULLISH FVG" and "BULLISH" in m5["ob"]:
        signal="BUY"; entry=price; tp=round(price+20,2); sl=round(price-7,2); reason="ICT BUY - FVG + OB"; plan="Abhi BUY lo"
    elif m5["fvg"]=="BEARISH FVG" and "BEARISH" in m5["ob"]:
        signal="SELL"; entry=price; tp=round(price-20,2); sl=round(price+7,2); reason="ICT SELL - FVG + OB"; plan="Abhi SELL lo"

    buy_plan = f"AGAR {sup} (Support) pe Bullish Candle bane TO BUY\nBUY: {sup} | SL: {round(sup-7,2)} | TP: {round(sup+20,2)}"
    sell_plan = f"AGAR {res} (Resistance) pe Bearish Candle bane TO SELL\nSELL: {res} | SL: {round(res+7,2)} | TP: {round(res-20,2)}"

    def tf_move(d):
        if not d: return "NO DATA"
        if d["trend"]=="BULLISH": return f"🟢 UPAR - {d['price']} se {d['res']} tak"
        elif d["trend"]=="BEARISH": return f"🔴 NEECHE - {d['price']} se {d['sup']} tak"
        else: return f"🟡 SIDEWAYS - {d['sup']} aur {d['res']} ke beech"
    moves = {"M5": tf_move(m5), "M10": tf_move(m10), "M30": tf_move(m30)}

    # Pocket Next M5
    nxt, conf, reasons = predict_next_m5(m5)
    # Strength
    score = conf
    return {"pair":pair_key.upper(),"signal":signal,"entry":entry,"tp":tp,"sl":sl,"reason":reason,"plan":plan,"buy_plan":buy_plan,"sell_plan":sell_plan,"moves":moves,"m5":m5,"m10":m10,"m30":m30,"exness":exness,"next":nxt,"conf":conf,"reasons":reasons,"score":score}

def format_full(s):
    if not s: return "Price nahi mila, 30 sec baad dobara bhejo"
    m5=s["m5"]; m10=s["m10"]; m30=s["m30"]
    icon="✅" if s["signal"] in ["BUY","SELL"] else "⏳"
    msg=f"{icon} {s['pair']} - ICT + POCKET SIGNAL\n"
    if s['pair']=="XAUUSD": msg+=f"💰 EXNESS GOLD PRICE: {s['exness']} (Live Updated)\n"
    msg+=f"Price: {m5['price']} | {datetime.now().strftime('%I:%M %p')}\n\n"
    msg+=f"📍 SUPPORT / RESISTANCE:\nSupport: {m5['sup']} | Resistance: {m5['res']}\n\n"
    msg+=f"🧠 ICT ANALYSIS:\nFVG: {m5['fvg']} | OB: {m5['ob']}\nBOS: {m5['bos']} | Fake: {m5['fake']}\nTrend M5: {m5['trend']} | M30: {m30['trend'] if m30 else '-'}\n\n"
    rsi_txt = "Oversold - Upar ka ishara" if m5['rsi']<30 else "Overbought - Neeche ka ishara" if m5['rsi']>70 else "Neutral"
    msg+=f"📊 INDICATOR:\nRSI {m5['rsi']}: {rsi_txt}\nEMA50: {m5['ema50']} | EMA200: {m5['ema200']}\n\n"
    msg+=f"📈 M5 / M10 / M30 MOVE:\nM5: {s['moves']['M5']}\nM10: {s['moves']['M10']}\nM30: {s['moves']['M30']}\n\n"
    msg+=f"🎯 POCKET OPTION - NEXT M5:\n{s['next']} | Confidence: {s['conf']}%\n"
    if s['conf']>=70: msg+=f"✅ Trade Lagao - 5 Min Expiry\n"
    elif s['conf']>=60: msg+=f"⚠️ Half Amount Lagao\n"
    else: msg+=f"🚫 Trade Mat Lagao - Wait karo\n"
    msg+=f"Kyun: {', '.join(s['reasons'])}\n\n"
    msg+=f"🎯 ICT TRADE PLAN:\n{s['plan']}\nENTRY: {s['entry']} | SL: {s['sl']} | TP: {s['tp']}\n\n"
    msg+=f"🟢 BUY KAB KARNA HAI:\n{s['buy_plan']}\n\n"
    msg+=f"🔴 SELL KAB KARNA HAI:\n{s['sell_plan']}\n\n"
    msg+=f"Reason: {s['reason']}"
    return msg

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Bot ON Romi!\n\n/signal XAUUSD - Gold Full Analysis + Exness Price\n/signal EURUSD - Kisi bhi Pair ka\n/all - Sary Pairs me Best Trade\n/pairs - List")

async def pairs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📋 PAIRS:\nForex: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCHF, USDCAD, NZDUSD, EURGBP, EURJPY, GBPJPY\nGold: XAUUSD\nCrypto: BTC, ETH, SOL\nStocks: AAPL, TSLA, AMZN, MSFT, NVDA\n\nUse: /signal EURUSD ya /all")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pair = context.args[0].upper() if context.args else "XAUUSD"
    await update.message.reply_text(f"⏳ {pair} ka Fresh Price le raha hun - Exness Gold Update...")
    s = get_full_signal(pair)
    await update.message.reply_text(format_full(s))

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Sary Pairs Scan kar raha hun - Best Trade dhoond raha hun...")
    results=[]
    for pair in ["XAUUSD","EURUSD","GBPUSD","USDJPY","AUDUSD","USDCAD","EURJPY","GBPJPY","BTC","ETH"]:
        try:
            s=get_full_signal(pair)
            if s: results.append(s)
        except: pass
    results.sort(key=lambda x: x['conf'], reverse=True)
    msg="🏆 SARY PAIRS - BEST TRADE:\n\n"
    for s in results[:5]:
        emoji="🟢" if "UP" in s['next'] else "🔴"
        msg+=f"{emoji} {s['pair']} - {s['next']} | {s['conf']}% | Price: {s['m5']['price']}\n"
        msg+=f"   ICT: {s['signal']} | Sup: {s['m5']['sup']} | Res: {s['m5']['res']}\n\n"
    best=results[0] if results else None
    if best and best['conf']>=70:
        msg+=f"⭐ BEST TRADE ABHI: {best['pair']} - {best['next']} ({best['conf']}%)\nIs pe Trade Lagao!"
    else:
        msg+=f"⚠️ Abhi kisi me Strong Trade nahi, 10 min baad /all bhejo"
    await update.message.reply_text(msg)

async def auto_send(context: ContextTypes.DEFAULT_TYPE):
    try:
        s=get_full_signal("XAUUSD")
        if s and s['conf']>=75:
            await context.bot.send_message(chat_id=MY_CHAT_ID, text=format_full(s))
    except Exception as e: print(e)

def main():
    try:
        print("TOKEN:", "YES" if TOKEN else "NO")
        if not TOKEN:
            while True: time.sleep(10)
        app=Application.builder().token(TOKEN).build()
        app.add_handler(CommandHandler("start", start))
        app.add_handler(CommandHandler("signal", signal_cmd))
        app.add_handler(CommandHandler("all", all_cmd))
        app.add_handler(CommandHandler("pairs", pairs_cmd))
        app.job_queue.run_repeating(auto_send, interval=300, first=10)
        print("Bot Started - Exness Gold + All Pairs")
        app.run_polling()
    except Exception as e:
        print("CRASH:"); traceback.print_exc()
        while True: time.sleep(10)

if __name__=="__main__": main()
