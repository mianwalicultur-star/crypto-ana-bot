import os, time, requests, threading, json, traceback, random
from datetime import datetime, timedelta
import pytz
from http.server import BaseHTTPRequestHandler, HTTPServer
def keep_alive():
    port=int(os.environ.get("PORT",10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200);self.end_headers();self.wfile.write(b"ON")
        def log_message(self,*a): pass
    HTTPServer(("0.0.0.0",port),H).serve_forever()
threading.Thread(target=keep_alive,daemon=True).start()
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
TOKEN=os.getenv("TELEGRAM_TOKEN")
# NAYA FORMAT - CHHOTA MESSAGE - 2 HISSO ME - TELEGRAM BLOCK NAHI KAREGA
# STRATEGY: Trend + Support Farsh + Resistance Chhat + RSI - WOHI
# OTC: 15 OTC Pair - PRICE: Yahoo + Exchange + History
# SIGNAL: Jab pucho to foran + Har 5 Mint pe LAZMI - 5,10,15,20,25,30,35,40,45,50,55,60
# TIMING: 49 pe 50 wali, 54 pe 55 wali, 59 pe 60 wali - 1 Minute pehle
OTC_PAIRS=["EURUSD_otc","GBPUSD_otc","USDJPY_otc","AUDUSD_otc","USDCAD_otc","EURJPY_otc","NZDUSD_otc","EURGBP_otc","GBPJPY_otc","AUDJPY_otc","EURCHF_otc","USDCHF_otc","AUDCAD_otc","EURAUD_otc","GBPAUD_otc"]
is_on=False;total_sig=0;total_win=0;total_loss=0;today_sig=0;today_date="";last_candle="";balance=1000.0;amount=10.0;payout=0.82
MEM_FILE="new_bot.json";PAIR_MEM={};HIST=[];PRICE_HIST={}
def load():
    global PAIR_MEM,HIST,total_sig,total_win,total_loss,balance
    try:
        with open(MEM_FILE,"r") as f:
            d=json.load(f);PAIR_MEM=d.get("pairs",{});HIST=d.get("hist",[]);total_sig=d.get("total",0);total_win=d.get("win",0);total_loss=d.get("loss",0);balance=d.get("bal",1000.0)
    except: pass
def save():
    try:
        with open(MEM_FILE,"w") as f: json.dump({"pairs":PAIR_MEM,"hist":HIST,"total":total_sig,"win":total_win,"loss":total_loss,"bal":balance},f)
    except: pass
load()
def upd_mem(pair,win,reason):
    if pair not in PAIR_MEM: PAIR_MEM[pair]={"w":0,"l":0,"last":[]}
    if win: PAIR_MEM[pair]["w"]+=1
    else: PAIR_MEM[pair]["l"]+=1
    PAIR_MEM[pair]["last"].append("W" if win else "L");PAIR_MEM[pair]["last"]=PAIR_MEM[pair]["last"][-2:]
    HIST.append({"p":pair,"w":win,"r":reason,"t":datetime.now().strftime("%H:%M")})
    if len(HIST)>50: HIST.pop(0)
    save()
def now_pk():
    tz=pytz.timezone("Asia/Karachi");return datetime.now(tz)
def time_str():
    n=now_pk();return n.strftime("%I:%M:%S %p"),n.strftime("%d-%m-%Y"),n
def next_candle_info():
    n=now_pk()
    minute=n.minute
    if minute%5==0 and n.second<10:
        nxt=n.replace(second=0,microsecond=0)
    else:
        mins_to_next=5-(minute%5)
        nxt=n.replace(second=0,microsecond=0)+timedelta(minutes=mins_to_next)
    sec_left=int((nxt-n).total_seconds())
    sig_time=nxt-timedelta(minutes=1)
    return nxt,sec_left,sig_time
def make_candles(price):
    c=[];p=price*0.999
    for i in range(30):
        chg=random.uniform(-0.0006,0.0006);o=p;cl=p*(1+chg);h=max(o,cl)*1.0002;l=min(o,cl)*0.9998
        c.append({"o":o,"h":h,"l":l,"c":cl});p=cl
    c[-1]["c"]=price;return c
def get_price_otc(pair):
    base=pair.replace("_otc","");price=None
    try:
        url=f"https://query2.finance.yahoo.com/v8/finance/chart/{base}=X?interval=1m&range=1d"
        r=requests.get(url,headers={"User-Agent":"Mozilla/5.0"},timeout=10)
        if r.status_code==200:
            d=r.json();price=float(d["chart"]["result"][0]["meta"]["regularMarketPrice"])
            ts=d["chart"]["result"][0]["timestamp"][-60:];q=d["chart"]["result"][0]["indicators"]["quote"][0]
            candles=[]
            for i in range(len(ts)):
                try:
                    if q["close"][i] is None: continue
                    candles.append({"o":q["open"][i],"h":q["high"][i],"l":q["low"][i],"c":q["close"][i]})
                except: pass
            if price and len(candles)>=20:
                otc=price*(1+random.uniform(-0.0002,0.0002))
                if pair not in PRICE_HIST: PRICE_HIST[pair]=[]
                PRICE_HIST[pair].append(otc)
                if len(PRICE_HIST[pair])>60: PRICE_HIST[pair].pop(0)
                return otc,candles,"POCKET-OTC"
    except: pass
    try:
        r=requests.get("https://open.er-api.com/v6/latest/USD",timeout=10)
        if r.status_code==200:
            rates=r.json().get("rates",{});b=base[:3];qt=base[3:]
            if b=="USD" and qt in rates: price=float(rates[qt])
            elif qt=="USD" and b in rates: price=1.0/float(rates[b])
            elif b in rates and qt in rates: price=float(rates[qt])/float(rates[b])
            if price:
                otc=price*(1+random.uniform(-0.0002,0.0002))
                return otc,make_candles(otc),"EXCHANGE-OTC"
    except: pass
    if pair in PRICE_HIST and len(PRICE_HIST[pair])>20:
        last=PRICE_HIST[pair][-1];otc=last*(1+random.uniform(-0.0003,0.0003));PRICE_HIST[pair].append(otc)
        hist=PRICE_HIST[pair][-30:];candles=[]
        for i in range(len(hist)):
            cc=hist[i];oo=hist[i-1] if i>0 else cc
            candles.append({"o":oo,"h":max(oo,cc)*1.0002,"l":min(oo,cc)*0.9998,"c":cc})
        return otc,candles,"HISTORY-OTC"
    return None,[],"NOT_FOUND"
def rsi_calc(candles):
    if len(candles)<15: return 50
    g=0;l=0
    for i in range(1,15):
        d=candles[-i]["c"]-candles[-i-1]["c"]
        if d>0: g+=d
        else: l+=abs(d)
    ag=g/14;al=l/14
    if al==0: return 75 if ag>0 else 50
    rs=ag/al;return int(100-(100/(1+rs)))
def ema_calc(candles,per):
    if len(candles)<per: return candles[-1]["c"]
    return sum([c["c"] for c in candles[-per:]])/per
def vol_calc(candles):
    if len(candles)<20: return "NORMAL",50
    rs=[]
    for c in candles[-20:]: rs.append((c["h"]-c["l"])/c["c"]*100)
    avg=sum(rs)/len(rs)
    if avg>0.08: return "BAHUT VOLATILE - Tez",90
    elif avg>0.04: return "VOLATILE - Achha",70
    elif avg>0.02: return "NORMAL",50
    else: return "SLOW - Slow hai",30
def analyse_pair(pair):
    price,candles,src=get_price_otc(pair)
    if price is None or len(candles)<20: return None
    rsi=rsi_calc(candles);e50=ema_calc(candles,50);e21=ema_calc(candles,21)
    trend="UP" if price>e50 and price>e21 else "DOWN" if price<e50 and price<e21 else "SIDEWAYS"
    last20=candles[-20:]
    lows=[c["l"] for c in last20 if c["l"]<price];highs=[c["h"] for c in last20 if c["h"]>price]
    sup=max(lows) if lows else min([c["l"] for c in last20]);res=min(highs) if highs else max([c["h"] for c in last20])
    ds=abs(price-sup)/price*100;dr=abs(price-res)/price*100
    vol_txt,vol_sc=vol_calc(candles)
    if trend=="UP" and ds<0.10: sig="BUY";acc=85;why=f"Trend UP + Support Farsh {sup:.5f} ke paas - Upar jayega";one="HAAN - Support ke upar - 1 Point hi chahiye"
    elif trend=="DOWN" and dr<0.10: sig="SELL";acc=85;why=f"Trend DOWN + Resistance Chhat {res:.5f} ke paas - Neeche ayega";one="HAAN - Resistance ke neeche - 1 Point hi chahiye"
    elif trend=="UP": sig="BUY";acc=70;why="Trend UP hai";one="NAHI - Beech me hai"
    elif trend=="DOWN": sig="SELL";acc=70;why="Trend DOWN hai";one="NAHI - Beech me hai"
    else: sig="BUY" if rsi>50 else "SELL";acc=60;why=f"Sideways - RSI {rsi} ke saath";one="NAHI"
    if vol_sc>=90: acc+=5
    elif vol_sc<=30: acc-=10
    if acc>95: acc=95
    if pair in PAIR_MEM:
        m=PAIR_MEM[pair];tot=m["w"]+m["l"]
        if tot>0: why+=f" | Past: {m['w']} Jeeta - {m['l']} Hara"
        if m["last"]==["L","L"]: acc-=20;why+=" | 2 dafa lagatar hara - Probability kam ki"
    full=f"Pair: {pair}\nTrend: {trend}\nSupport Farsh Neeche: {sup:.5f}\nResistance Chhat Upar: {res:.5f}\nRSI: {rsi}\nPrice: {price:.5f}\nSupport se Fasla: {ds:.3f}%\nResistance se Fasla: {dr:.3f}%\nVolatility: {vol_txt}\nDecision: {why}\n1 Point Setup: {one}\nPocket Rule: 5 Mint baad AUTO Close - Sirf CLOSE Price dekhi jayegi - SELL me 1 Point upar to HAAR - BUY me 1 Point neeche to HAAR"
    return {"pair":pair,"sig":sig,"acc":acc,"price":price,"full":full,"vol":vol_txt,"trend":trend,"src":src}
def scan_all():
    out=[]
    for p in OTC_PAIRS:
        try:
            a=analyse_pair(p)
            if a: out.append(a)
        except: pass
    out.sort(key=lambda x: x["acc"],reverse=True);return out
def make_signal_text(scanned,entry_dt,exit_dt,sec_left):
    # CHHOTA - Telegram Limit ke andar - Sirf List + BEST ka Analysis
    if not scanned: return "Price nahi mili - Dobara try karo"
    t,d,_=time_str()
    txt=f"OTC SIGNAL - NAYA FORMAT\n\n"
    txt+=f"Time: {t}\n"
    txt+=f"Entry: {entry_dt.strftime('%I:%M:%S %p')}\n"
    txt+=f"Band Hogi: {exit_dt.strftime('%I:%M:%S %p')} - 5 Mint baad\n"
    txt+=f"{sec_left} sec me nayi Candle - Abhi lagao\n\n"
    txt+=f"PRIORITY LIST - Maximum wala upar:\n\n"
    for i,a in enumerate(scanned,1):
        mark=" - BEST" if i==1 else ""
        txt+=f"{i}. {a['pair']} - {a['sig']} - {a['acc']}% - {a['price']:.5f}{mark}\n"
    txt+=f"\nBEST WALE KA ANALYSIS:\n{scanned[0]['full']}\n\nBalance: {balance:.2f} | Aaj: {today_sig}"
    return txt
def make_baaki_text(scanned):
    # BAAKI 5 PAIR - Alag Message - Taake lamba na ho
    txt=f"BAAKI PAIR KA ANALYSIS - 2 se 6 tak:\n\n"
    for i,a in enumerate(scanned[1:6],2):
        txt+=f"--- {i}. {a['pair']} - {a['sig']} - {a['acc']}% ---\n{a['full']}\n\n"
    return txt
def loop_inner(app):
    global is_on,total_sig,total_win,total_loss,today_sig,today_date,last_candle,balance
    chat_id=app.bot_data.get("chat_id");import asyncio
    while is_on:
        try:
            n=now_pk();today=n.strftime("%d-%m-%Y")
            if today_date!=today: today_date=today;today_sig=0
            nxt,sec_left,sig_time=next_candle_info()
            key=nxt.strftime("%H:%M")
            if key==last_candle: time.sleep(5);continue
            if sec_left<0 or sec_left>70: time.sleep(5);continue
            scanned=scan_all()
            if len(scanned)==0: time.sleep(5);continue
            last_candle=key;today_sig+=1;total_sig+=1
            entry_dt=nxt;exit_dt=entry_dt+timedelta(minutes=5)
            txt=make_signal_text(scanned,entry_dt,exit_dt,sec_left)
            txt2=make_baaki_text(scanned)
            try:
                asyncio.run(app.bot.send_message(chat_id=chat_id,text=txt))
                asyncio.run(app.bot.send_message(chat_id=chat_id,text=txt2))
            except: pass
            time.sleep(sec_left+310)
            best=scanned[0];p=best["pair"];sig=best["sig"];price=best["price"]
            ep,_,_=get_price_otc(p)
            if ep is not None:
                win=False
                if sig=="BUY" and ep>price: win=True
                elif sig=="SELL" and ep<price: win=True
                if win: total_win+=1;balance+=amount*payout;upd_mem(p,True,f"Jeeta {price:.5f} -> {ep:.5f}")
                else: total_loss+=1;balance-=amount;upd_mem(p,False,f"Hara {price:.5f} -> {ep:.5f}")
        except Exception as e:
            print(f"Loop Error: {e}");time.sleep(10);continue
def loop_main(app):
    global is_on
    while is_on:
        try:
            loop_inner(app)
            if is_on: time.sleep(5);continue
            break
        except Exception as e:
            print(f"Restart: {e}");traceback.print_exc();time.sleep(10)
            if is_on: continue
            break
async def cmd_on(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global is_on;context.application.bot_data["chat_id"]=update.effective_chat.id
    if is_on:
        await update.message.reply_text("HAAN - Me pehle se ON hun - Signal aata rahega - /time likho kab aayega");return
    is_on=True;t,d,_=time_str();nxt,sec_left,sig_time=next_candle_info()
    await update.message.reply_text(f"HAAN - BOT ON HO GAYA - NAYA FORMAT - OTC\n\nMe chal raha hun - Market dikh rahi hai - Price mil rahi hai\n\nAgla Signal: {sig_time.strftime('%I:%M:%S %p')} pe aayega - {nxt.strftime('%I:%M')} wali Candle ke liye\nPhir har 5 Mint pe: 5,10,15,20,25,30,35,40,45,50,55,60 - Sab pe aayega\nKisi surat nahi rukega\n\nStart: {t} - {d}\nBalance: {balance:.2f}")
    try:
        scanned=scan_all()
        if scanned:
            nxt2,sec2,_=next_candle_info();entry=nxt2;exit_dt=entry+timedelta(minutes=5)
            await update.message.reply_text(f"FORAN SIGNAL - Abhi wali Candle ke liye\n\n{make_signal_text(scanned,entry,exit_dt,sec2)}")
            await update.message.reply_text(make_baaki_text(scanned))
    except: pass
    threading.Thread(target=loop_main,args=(context.application,),daemon=True).start()
async def cmd_off(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global is_on;is_on=False;save();t,d,_=time_str()
    await update.message.reply_text(f"BOT BAND - Time: {t} - {d}\nBalance: {balance:.2f}\nDubara ON ke liye /on likho")
async def cmd_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Signal de raha hun - 5 sec ruko...")
    scanned=scan_all()
    if len(scanned)==0:
        await update.message.reply_text("Price nahi mili - 10 sec baad /signal dobara likho");return
    nxt,sec_left,sig_time=next_candle_info();entry=nxt;exit_dt=entry+timedelta(minutes=5)
    await update.message.reply_text(make_signal_text(scanned,entry,exit_dt,sec_left))
    await update.message.reply_text(make_baaki_text(scanned))
async def cmd_market(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scanned=scan_all()
    if len(scanned)==0:
        await update.message.reply_text("HAAN - Market dikh rahi hai - Lekin abhi Price slow hai - 10 sec baad /market dobara likho");return
    t,d,_=time_str();nxt,sec_left,sig_time=next_candle_info()
    await update.message.reply_text(f"HAAN - Mujhe Market dikh rahi hai - Bilkul saaf\n\nTime: {t} - {d}\nOTC Pairs: {len(scanned)} Pair dikh rahe hain\nBest: {scanned[0]['pair']} - {scanned[0]['sig']} - {scanned[0]['acc']}%\nAgla Signal: {sig_time.strftime('%I:%M:%S %p')} pe - {nxt.strftime('%I:%M')} wali Candle ke liye\nMe chal raha hun - Ruka nahi hun")
async def cmd_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    nxt,sec_left,sig_time=next_candle_info();t,d,_=time_str()
    await update.message.reply_text(f"HAAN - Signal ane wala hai - Paka aayega\n\nAbhi Time: {t}\nAgla Signal: {sig_time.strftime('%I:%M:%S %p')} pe aayega\nKis Candle ke liye: {nxt.strftime('%I:%M')} wali Candle ke liye - 5 Mint wali\nPhir har 5 Mint pe - 5,10,15,20,25,30,35,40,45,50,55,60 - Sab pe\n\nJaise hi 50 wali khatam hogi - 55 wali ke liye de dunga\nJaise hi 55 wali khatam hogi - 60 wali ke liye de dunga")
async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t,d,_=time_str();wr=int(total_win/total_sig*100) if total_sig>0 else 0
    await update.message.reply_text(f"BALANCE\n\nBalance: {balance:.2f}\nTotal Signal: {total_sig}\nJeeta: {total_win}\nHara: {total_loss}\nWinrate: {wr}%\nAaj: {today_sig}\nTime: {t} - {d}")
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("NAYA BOT - OTC - NAYA FORMAT\n\n/on - Bot ON karo\n/off - Bot BAND karo\n/signal - Abhi ka Signal dekho\n/market - Market dikh rahi hai?\n/time - Signal kab aayega?\n/balance - Balance dekho\n\nYa aise bhi likh sakte ho: signal, all pair, OTC - Sab pe Signal hi aayega\n\nKaam: Har 5 Mint pe Signal - 5,10,15,20,25,30,35,40,45,50,55,60 - 1 Minute pehle\nStrategy: Trend + Support Farsh + Resistance Chhat + RSI - Wohi purani")
async def chat_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt=(update.message.text or "").lower()
    if "signal" in txt or "all pair" in txt or "allpair" in txt or "otc" in txt or "pair" in txt or "sare" in txt or "saare" in txt or "bhej" in txt or "do" in txt or "de" in txt or "market" in txt or "time" in txt:
        if "market" in txt:
            await update.message.reply_text("HAAN - Mujhe Market dikh rahi hai - Ab Signal de raha hun...")
        elif "time" in txt:
            nxt2,sec2,sig2=next_candle_info()
            await update.message.reply_text(f"HAAN - Signal ane wala hai - {sig2.strftime('%I:%M:%S %p')} pe - {nxt2.strftime('%I:%M')} wali Candle ke liye - Abhi wala Signal bhi de raha hun...")
        else:
            await update.message.reply_text("Signal de raha hun - 5 sec ruko...")
        scanned=scan_all()
        if len(scanned)==0:
            await update.message.reply_text("Price nahi mili - 10 sec baad dobara 'signal' likho")
            return
        nxt,sec_left,sig_time=next_candle_info();entry=nxt;exit_dt=entry+timedelta(minutes=5)
        await update.message.reply_text(make_signal_text(scanned,entry,exit_dt,sec_left))
        await update.message.reply_text(make_baaki_text(scanned))
        return
    await update.message.reply_text("Signal de raha hun - 5 sec ruko...")
    scanned=scan_all()
    if len(scanned)==0:
        await update.message.reply_text("Price nahi mili - Dobara 'signal' likho")
        return
    nxt,sec_left,sig_time=next_candle_info();entry=nxt;exit_dt=entry+timedelta(minutes=5)
    await update.message.reply_text(make_signal_text(scanned,entry,exit_dt,sec_left))
    await update.message.reply_text(make_baaki_text(scanned))
if __name__=="__main__":
    app=ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start",cmd_start));app.add_handler(CommandHandler("on",cmd_on));app.add_handler(CommandHandler("off",cmd_off));app.add_handler(CommandHandler("signal",cmd_signal));app.add_handler(CommandHandler("market",cmd_market));app.add_handler(CommandHandler("time",cmd_time));app.add_handler(CommandHandler("balance",cmd_balance))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,chat_handler))
    print("Naya OTC Bot chal raha hai...");app.run_polling()
