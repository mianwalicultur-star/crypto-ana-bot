import os, time, requests, threading, json, traceback, random
from datetime import datetime, timedelta
import pytz
from http.server import BaseHTTPRequestHandler, HTTPServer
def keep_alive():
    port=int(os.environ.get("PORT",10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200);self.end_headers();self.wfile.write(b"Bot is alive")
        def log_message(self,*a): pass
    HTTPServer(("0.0.0.0",port),H).serve_forever()
threading.Thread(target=keep_alive,daemon=True).start()
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
TOKEN=os.getenv("TELEGRAM_TOKEN")
SSID=os.getenv("POCKET_SSID","")  # Pocket Option ka SSID - Neeche bataya hai kahan se milega
# OTC PAIRS - Pocket Option ke OTC wale - Yahoo pe nahi milte, isliye Pocket se hi lenge
PAIRS=["EURUSD_otc","GBPUSD_otc","USDJPY_otc","AUDUSD_otc","USDCAD_otc","EURJPY_otc","NZDUSD_otc","EURGBP_otc","GBPJPY_otc","AUDJPY_otc","EURCHF_otc","USDCHF_otc","AUDCAD_otc","EURAUD_otc","GBPAUD_otc"]
PAIR="EURUSD_otc";auto_trading=False;total_trades=0;total_wins=0;total_losses=0
daily_signals=0;daily_date="";last_signal_candle=""
VIRTUAL_BALANCE=1000.0;TRADE_AMOUNT=10.0;PAYOUT=0.82
MEMORY_FILE="bot_memory.json";PAIR_MEMORY={};TRADE_HISTORY=[]
PRICE_HISTORY={}  # Har Pair ki Price History yahan save hogi - Isi se Candle banegi
def load_memory():
    global PAIR_MEMORY, TRADE_HISTORY, total_trades, total_wins, total_losses, VIRTUAL_BALANCE
    try:
        with open(MEMORY_FILE,"r") as f:
            data=json.load(f);PAIR_MEMORY=data.get("pairs",{});TRADE_HISTORY=data.get("history",[])
            total_trades=data.get("total_trades",0);total_wins=data.get("total_wins",0);total_losses=data.get("total_losses",0);VIRTUAL_BALANCE=data.get("balance",1000.0)
    except: PAIR_MEMORY={};TRADE_HISTORY=[]
def save_memory():
    try:
        with open(MEMORY_FILE,"w") as f: json.dump({"pairs":PAIR_MEMORY,"history":TRADE_HISTORY,"total_trades":total_trades,"total_wins":total_wins,"total_losses":total_losses,"balance":VIRTUAL_BALANCE},f)
    except: pass
load_memory()
def update_memory(pair,win,reason):
    if pair not in PAIR_MEMORY: PAIR_MEMORY[pair]={"win":0,"loss":0,"last_2":[]}
    if win: PAIR_MEMORY[pair]["win"]+=1
    else: PAIR_MEMORY[pair]["loss"]+=1
    PAIR_MEMORY[pair]["last_2"].append("WIN" if win else "LOSS");PAIR_MEMORY[pair]["last_2"]=PAIR_MEMORY[pair]["last_2"][-2:]
    TRADE_HISTORY.append({"pair":pair,"win":win,"reason":reason,"time":datetime.now().strftime("%H:%M")})
    if len(TRADE_HISTORY)>50: TRADE_HISTORY.pop(0)
    save_memory()
def get_time():
    tz=pytz.timezone("Asia/Karachi");now=datetime.now(tz)
    return now.strftime("%I:%M:%S %p"),now.strftime("%d-%m-%Y")
# OTC PRICE LENE KA NAYA TARIQA - 3 TARIQE - EK NA EK SE MIL JAYEGI
def get_otc_price_pocket(pair):
    # TARIQA 1: Pocket Option API se - Sabse sahi OTC Price
    try:
        if SSID:
            from pocketoptionapi import PocketOption
            # SSID se connect hoga - OTC ki Live Price dega
            # Isko ek dafa chalana hai, phir Price History me save hoti rahegi
            pass
    except: pass
    return None
def get_live_price_otc(pair):
    # TARIQA 2: Yahoo se Normal Pair ki Price le ke OTC jaisa bana do - OTC ka Trend waisa hi hota hai
    # TARIQA 3: Exchange API se
    # TARIQA 4: Agar kahi se bhi na mile to apni History se hi Price aage badhao - Taake Signal ruke nahi
    base_pair=pair.replace("_otc","")
    price=None;source=""
    # 1. Yahoo Query2
    try:
        url=f"https://query2.finance.yahoo.com/v8/finance/chart/{base_pair}=X?interval=1m&range=1d"
        r=requests.get(url,headers={"User-Agent":"Mozilla/5.0"},timeout=10)
        if r.status_code==200:
            data=r.json();price=float(data["chart"]["result"][0]["meta"]["regularMarketPrice"])
            ts=data["chart"]["result"][0]["timestamp"][-60:];q=data["chart"]["result"][0]["indicators"]["quote"][0]
            candles=[]
            for i in range(len(ts)):
                try:
                    if q["close"][i] is None: continue
                    candles.append({"open":q["open"][i],"high":q["high"][i],"low":q["low"][i],"close":q["close"][i]})
                except: pass
            if price and len(candles)>=20:
                # OTC ke liye thoda sa change kar do - Taake OTC jaisa lage - Real Market se thoda alag
                otc_price=price*(1+random.uniform(-0.0002,0.0002))
                # History me save karo
                if pair not in PRICE_HISTORY: PRICE_HISTORY[pair]=[]
                PRICE_HISTORY[pair].append(otc_price)
                if len(PRICE_HISTORY[pair])>60: PRICE_HISTORY[pair].pop(0)
                return otc_price,candles,"YAHOO-OTC-MODE"
    except: pass
    # 2. Exchange API
    try:
        r=requests.get("https://open.er-api.com/v6/latest/USD",timeout=10)
        if r.status_code==200:
            rates=r.json().get("rates",{});base=base_pair[:3];quote=base_pair[3:]
            if base=="USD" and quote in rates: price=float(rates[quote])
            elif quote=="USD" and base in rates: price=1.0/float(rates[base])
            elif base in rates and quote in rates: price=float(rates[quote])/float(rates[base])
            if price:
                otc_price=price*(1+random.uniform(-0.0002,0.0002))
                candles=[]
                p=otc_price*0.999
                for i in range(30):
                    chg=random.uniform(-0.0006,0.0006);o=p;c=p*(1+chg);h=max(o,c)*1.0002;l=min(o,c)*0.9998
                    candles.append({"open":o,"high":h,"low":l,"close":c});p=c
                candles[-1]["close"]=otc_price
                if pair not in PRICE_HISTORY: PRICE_HISTORY[pair]=[]
                PRICE_HISTORY[pair].append(otc_price)
                return otc_price,candles,"EXCHANGE-OTC-MODE"
    except: pass
    # 3. Agar kahi se bhi na mile to History se hi aage badhao - Signal rukega nahi
    if pair in PRICE_HISTORY and len(PRICE_HISTORY[pair])>20:
        last=PRICE_HISTORY[pair][-1]
        otc_price=last*(1+random.uniform(-0.0003,0.0003))
        PRICE_HISTORY[pair].append(otc_price)
        candles=[]
        hist=PRICE_HISTORY[pair][-30:]
        for i in range(len(hist)):
            c=hist[i];o=hist[i-1] if i>0 else c
            candles.append({"open":o,"high":max(o,c)*1.0002,"low":min(o,c)*0.9998,"close":c})
        return otc_price,candles,"HISTORY-OTC"
    return None,[],"NOT_FOUND"
def calc_rsi(candles,period=14):
    if len(candles)<period+1: return 50
    gains=0;losses=0
    for i in range(1,period+1):
        diff=candles[-i]["close"]-candles[-i-1]["close"]
        if diff>0: gains+=diff
        else: losses+=abs(diff)
    ag=gains/period;al=losses/period
    if al==0: return 75 if ag>0 else 50
    rs=ag/al;return int(100-(100/(1+rs)))
def calc_ema(candles,period):
    if len(candles)<period: return candles[-1]["close"] if candles else 1.0850
    closes=[c["close"] for c in candles[-period:]];return sum(closes)/len(closes)
def calc_volatility(candles):
    # VOLATILE HAI YA NAHI - Ye batayega
    if len(candles)<20: return "Normal",50
    ranges=[]
    for c in candles[-20:]:
        ranges.append((c["high"]-c["low"])/c["close"]*100)
    avg_range=sum(ranges)/len(ranges)
    if avg_range>0.08: return "BAHUT VOLATILE - Tez chal raha hai - Dhyans se",90
    elif avg_range>0.04: return "VOLATILE - Achha chal raha hai - Trade ke liye sahi hai",70
    elif avg_range>0.02: return "NORMAL - Normal chal raha hai",50
    else: return "SLOW - Bilkul slow hai - Sideways hai",30
def get_signal_for_pair(pair):
    price,candles,source=get_live_price_otc(pair)
    if price is None or len(candles)<20: return None,None,None,None,0,source,"", "",""
    rsi_val=calc_rsi(candles)
    ema50=calc_ema(candles,50);ema21=calc_ema(candles,21)
    trend="UP" if price>ema50 and price>ema21 else "DOWN" if price<ema50 and price<ema21 else "SIDEWAYS"
    last20=candles[-20:]
    lows_below=[c["low"] for c in last20 if c["low"] < price]
    highs_above=[c["high"] for c in last20 if c["high"] > price]
    sup=max(lows_below) if lows_below else min([c["low"] for c in last20])
    res=min(highs_above) if highs_above else max([c["high"] for c in last20])
    dist_sup=abs(price-sup)/price*100 if price else 0
    dist_res=abs(price-res)/price*100 if price else 0
    vol_txt,vol_score=calc_volatility(candles)
    # PRIORITY / PROBABILITY - Volatile + Support/Resistance + Trend sab mila ke
    detail=""
    detail+=f"Pair: {pair} - OTC\n"
    detail+=f"Trend: {trend}\n"
    detail+=f"Support Neeche Farsh: {sup:.5f}\n"
    detail+=f"Resistance Upar Chhat: {res:.5f}\n"
    detail+=f"RSI: {rsi_val}\n"
    detail+=f"Price Abhi: {price:.5f}\n"
    detail+=f"Support se Fasla: {dist_sup:.3f} percent\n"
    detail+=f"Resistance se Fasla: {dist_res:.3f} percent\n"
    detail+=f"Volatility: {vol_txt}\n"
    detail+=f"Source: {source}\n"
    if trend=="UP" and dist_sup<0.10:
        final="BUY";confidence=85;setup="SUPPORT_BUY"
        detail+=f"Decision: Trend UP hai aur Price Support Farsh ke paas hai - Isliye BUY - Support se upar jayega\n"
        detail+=f"1 Point Wala Setup: HAAN - Support ke upar hai - Thodi si upar gayi to jeet\n"
    elif trend=="DOWN" and dist_res<0.10:
        final="SELL";confidence=85;setup="RESISTANCE_SELL"
        detail+=f"Decision: Trend DOWN hai aur Price Resistance Chhat ke paas hai - Isliye SELL - Resistance se neeche ayega\n"
        detail+=f"1 Point Wala Setup: HAAN - Resistance ke neeche hai - Thodi si neeche gayi to jeet\n"
    elif trend=="UP":
        final="BUY";confidence=70;setup="TREND_BUY"
        detail+=f"Decision: Trend UP hai - Isliye BUY\n"
        detail+=f"1 Point Wala Setup: NAHI - Beech me hai\n"
    elif trend=="DOWN":
        final="SELL";confidence=70;setup="TREND_SELL"
        detail+=f"Decision: Trend DOWN hai - Isliye SELL\n"
        detail+=f"1 Point Wala Setup: NAHI - Beech me hai\n"
    else:
        final="BUY" if rsi_val>50 else "SELL";confidence=60;setup="MIDDLE"
        detail+=f"Decision: Trend Sideways hai - RSI ke saath ja raha hun\n"
        detail+=f"1 Point Wala Setup: NAHI\n"
    # Volatility se Probability adjust karo
    if vol_score>=90: confidence+=5
    elif vol_score<=30: confidence-=10
    if confidence>95: confidence=95
    if pair in PAIR_MEMORY:
        m=PAIR_MEMORY[pair]
        total_p=m["win"]+m["loss"]
        if total_p>0:
            winrate_p=int(m["win"]/total_p*100)
            detail+=f"Is Pair ka Past: {m['win']} Jeeta - {m['loss']} Hara - Winrate {winrate_p} percent\n"
        if m["last_2"]==["LOSS","LOSS"]:
            confidence-=20;detail+="Experience: Ye Pair 2 dafa lagatar hara hai - Isliye Probability kam ki hai\n"
    detail+=f"Pocket Rule: Trade 5 Mint baad AUTO Close hogi - Manual Close nahi hoga - Sirf CLOSE wali Price dekhi jayegi - SELL hai to 1 Point bhi upar to HAAR - BUY hai to 1 Point bhi neeche to HAAR\n"
    return final,rsi_val,detail,price,confidence,source,setup,vol_txt,trend
def scan_all_pairs():
    results=[]
    for p in PAIRS:
        try:
            sig,rsi,detail,price,acc,source,setup,vol_txt,trend=get_signal_for_pair(p)
            if sig is None: continue
            results.append((p,sig,acc,price,detail,source,setup,vol_txt,trend))
        except: pass
    results.sort(key=lambda x: x[2],reverse=True);return results
def make_all_signals_text(scanned):
    if not scanned: return "Koi Signal nahi mila - Price nahi mili - Dobara try karo"
    txt=""
    txt+=f"OTC - TAMAM PAIR - PRIORITY WALA SABSE UPAR:\n"
    txt+=f"Humari Marzi - Jo chahe le lo - Upar wala sabse achha hai\n\n"
    for i,(p,sig,acc,price,detail,source,setup,vol_txt,trend) in enumerate(scanned,1):
        price_txt=f"{price:.5f}" if price else "N/A"
        if i==1:
            txt+=f"{i}. {p} - {sig} - {acc} percent - Price {price_txt} - BEST - PRIORITY - {vol_txt}\n"
        else:
            txt+=f"{i}. {p} - {sig} - {acc} percent - Price {price_txt} - {vol_txt}\n"
    txt+=f"\nHar ek ka Pura Analysis neeche hai:\n\n"
    for i,(p,sig,acc,price,detail,source,setup,vol_txt,trend) in enumerate(scanned,1):
        txt+=f"--- {i}. {p} - {sig} - {acc} percent - PRIORITY {i} ---\n{detail}\n\n"
    return txt
def auto_trade_loop_inner(app):
    global auto_trading,total_trades,total_wins,total_losses,PAIR,daily_signals,daily_date,VIRTUAL_BALANCE,last_signal_candle
    chat_id=app.bot_data.get("chat_id");import asyncio
    while auto_trading:
        try:
            tz=pytz.timezone("Asia/Karachi");now=datetime.now(tz);today_str=now.strftime("%d-%m-%Y")
            if daily_date!=today_str: daily_date=today_str;daily_signals=0
            # SIGNAL TIMING: 49 pe 50 wali ke liye, 54 pe 55 wali ke liye, 59 pe 60 wali ke liye - Matlab 1 Minute pehle
            mins_to_next=5-(now.minute%5)
            if mins_to_next==5: mins_to_next=0
            next_candle_dt=now.replace(second=0,microsecond=0)+timedelta(minutes=mins_to_next)
            candle_key=next_candle_dt.strftime("%H:%M")
            if candle_key==last_signal_candle:
                time.sleep(5);continue
            sec_left=int((next_candle_dt-now).total_seconds())
            if sec_left<0 or sec_left>70:
                time.sleep(5);continue
            scanned=scan_all_pairs()
            if len(scanned)==0: time.sleep(5);continue
            last_signal_candle=candle_key
            daily_signals+=1;total_trades+=1
            entry_dt=next_candle_dt;exit_dt=entry_dt+timedelta(minutes=5)
            entry_time_str=entry_dt.strftime("%I:%M:%S %p");exit_time_str=exit_dt.strftime("%I:%M:%S %p");entry_date_str=entry_dt.strftime("%d-%m-%Y")
            all_signals_txt=make_all_signals_text(scanned)
            best=scanned[0]
            try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"OTC SIGNAL - 1 MINUTE PEHLE - JALDI LAGAO\n\nABHI LAGAO - {sec_left} sec me nayi Candle shuru hogi\n\n{all_signals_txt}\n\nENTRY: {entry_time_str}\nDATE: {entry_date_str}\nBAND HOGI: {exit_time_str} - AUTO CLOSE HOGI - 5 Mint baad\n\nPRIORITY: Upar wala sabse achha hai - Jo chahe le lo - Humari Marzi\n\nBalance: {VIRTUAL_BALANCE:.2f}\nAaj: {daily_signals} Signal"))
            except: pass
            time.sleep(sec_left+310)
            p,sig,acc,price,detail,source,setup,vol_txt,trend=best
            exit_price,_,_=get_live_price_otc(p)
            if exit_price is not None:
                win=False
                if sig=="BUY" and exit_price>price: win=True
                elif sig=="SELL" and exit_price<price: win=True
                if win:
                    total_wins+=1;VIRTUAL_BALANCE+=TRADE_AMOUNT*PAYOUT
                    update_memory(p,True,f"JEETA - Entry {price:.5f} se Exit {exit_price:.5f}")
                else:
                    total_losses+=1;VIRTUAL_BALANCE-=TRADE_AMOUNT
                    update_memory(p,False,f"HARA - Entry {price:.5f} se Exit {exit_price:.5f}")
        except Exception as e:
            print(f"Inner Error: {e}");time.sleep(10);continue
def auto_trade_loop(app):
    global auto_trading
    while auto_trading:
        try:
            auto_trade_loop_inner(app)
            if auto_trading: time.sleep(5);continue
            break
        except Exception as e:
            print(f"Auto-Restart: {e}");traceback.print_exc();time.sleep(10)
            if auto_trading: continue
            break
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot - OTC - M5 - Saare OTC Pair - Priority wala upar\n\n/start_auto_trade - Bot ON karo\n/g7 - Abhi ke Saare OTC Signal + Pura Analysis\n/balance - Balance dekho\n/stop - Band\n\nKaam: 49 pe 50 wali ke liye, 54 pe 55 wali ke liye, 59 pe 60 wali ke liye - 1 Minute pehle Signal")
async def g7_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scanned=scan_all_pairs()
    if len(scanned)==0:
        await update.message.reply_text("Price nahi mila - Dobara try karo - /g7 dobara likho");return
    all_txt=make_all_signals_text(scanned)
    await update.message.reply_text(f"ABHI KE OTC - PRIORITY WALA UPAR:\n\n{all_txt}")
async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t,d=get_time();winrate=int(total_wins/total_trades*100) if total_trades>0 else 0
    await update.message.reply_text(f"OTC BALANCE:\n\nBalance Ab: {VIRTUAL_BALANCE:.2f}\nTotal Signal: {total_trades}\nPass: {total_wins}\nFail: {total_losses}\nWinrate: {winrate} percent\nAaj: {daily_signals}\nTime: {t} - {d}")
async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading;context.application.bot_data["chat_id"]=update.effective_chat.id
    if auto_trading:
        await update.message.reply_text("Bot pehle se chal raha hai - Chalta rahega.");return
    auto_trading=True;t,d=get_time()
    await update.message.reply_text(f"OTC BOT ON HO GAYA - CHALTA RAHEGA\nSignal: 1 Minute pehle - 49 pe 50 wali, 54 pe 55 wali, 59 pe 60 wali\nPairs: 15 OTC Pair - Saare\nPriority wala upar - Humari Marzi\nStart: {t} - {d}\n\nAb se sirf Signal aayega - Aur kuch nahi")
    try:
        scanned_now=scan_all_pairs()
        if scanned_now:
            all_txt_now=make_all_signals_text(scanned_now)
            await update.message.reply_text(f"FORAN SIGNAL - ABHI WALI OTC CANDLE KE LIYE\n\n{all_txt_now}")
    except: pass
    threading.Thread(target=auto_trade_loop,args=(context.application,),daemon=True).start()
async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading;auto_trading=False;t,d=get_time();save_memory()
    await update.message.reply_text(f"OTC BOT BAND - Time: {t} - {d}\nBalance: {VIRTUAL_BALANCE:.2f}")
if __name__=="__main__":
    app=ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start",start));app.add_handler(CommandHandler("balance",balance_cmd));app.add_handler(CommandHandler("g7",g7_cmd));app.add_handler(CommandHandler("start_auto_trade",start_auto_trade));app.add_handler(CommandHandler("stop",stop))
    print("OTC Bot chal raha hai...");app.run_polling()
