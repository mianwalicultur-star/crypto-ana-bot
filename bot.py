import os, time, requests, threading, json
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
PROXY_URL=os.getenv("PROXY_URL","")
def get_proxies():
    if PROXY_URL and "curl" not in PROXY_URL:
        return {"http":PROXY_URL,"https":PROXY_URL}
    return None
def get_time():
    tz=pytz.timezone("Asia/Karachi");now=datetime.now(tz)
    return now.strftime("%I:%M:%S %p"),now.strftime("%d-%m-%Y")
# NEW DESIGN - CLEAN - NO SYMBOL
# TECHNIQUE: Trend + Support / Resistance only - Simple and Clean
# SIGNAL: 60 Second pehle - 1 Minute pehle - Nai Candle start hone se pehle
# EXAMPLE: 45 wali Candle off hogi, 46 pe Trade leni hai, 46 se 50 tak Trade chalegi
# EK CANDLE PE SIRF 1 SIGNAL
MIN_ACCURACY=70
PAIRS=["EURUSD","GBPUSD","USDJPY"]
PAIR="EURUSD";auto_trading=False;total_trades=0;total_wins=0;total_losses=0
daily_signals=0;daily_date="";bot_status="Band hai";last_status_time=0;last_signal_candle=""
VIRTUAL_BALANCE=1000.0;TRADE_AMOUNT=10.0;PAYOUT=0.82
MEMORY_FILE="bot_memory.json"
PAIR_MEMORY={};TRADE_HISTORY=[]
def load_memory():
    global PAIR_MEMORY, TRADE_HISTORY, total_trades, total_wins, total_losses, VIRTUAL_BALANCE
    try:
        with open(MEMORY_FILE,"r") as f:
            data=json.load(f)
            PAIR_MEMORY=data.get("pairs",{});TRADE_HISTORY=data.get("history",[])
            total_trades=data.get("total_trades",0);total_wins=data.get("total_wins",0);total_losses=data.get("total_losses",0);VIRTUAL_BALANCE=data.get("balance",1000.0)
    except: PAIR_MEMORY={};TRADE_HISTORY=[]
def save_memory():
    try:
        with open(MEMORY_FILE,"w") as f:
            json.dump({"pairs":PAIR_MEMORY,"history":TRADE_HISTORY,"total_trades":total_trades,"total_wins":total_wins,"total_losses":total_losses,"balance":VIRTUAL_BALANCE},f)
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
def get_live_price(pair,interval="5m"):
    try:
        url=f"https://query1.finance.yahoo.com/v8/finance/chart/{pair}=X?interval={interval}&range=1d"
        r=requests.get(url,headers={"User-Agent":"Mozilla/5.0"},proxies=get_proxies(),timeout=10)
        if r.status_code==200:
            data=r.json();price=data["chart"]["result"][0]["meta"]["regularMarketPrice"]
            ts=data["chart"]["result"][0]["timestamp"][-50:];q=data["chart"]["result"][0]["indicators"]["quote"][0]
            candles=[]
            for i in range(len(ts)):
                try:
                    if q["close"][i] is None: continue
                    candles.append({"open":q["open"][i],"high":q["high"][i],"low":q["low"][i],"close":q["close"][i]})
                except: pass
            return float(price),candles,"YAHOO"
    except: pass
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
def get_signal_for_pair(pair):
    # NEW TECHNIQUE - SIRF 3 CHEEZ - TREND + SUPPORT/RESISTANCE + RSI
    # Support hamesha Price ke NEECHE - Farsh
    # Resistance hamesha Price ke UPAR - Chhat - Ulta nahi bolega
    price,candles,source=get_live_price(pair,"5m")
    if price is None or len(candles)<20: return None,None,None,None,0,source,""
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
    detail=""
    detail+=f"Trend: {trend}\n"
    detail+=f"Support Neeche: {sup:.5f} - Farsh\n"
    detail+=f"Resistance Upar: {res:.5f} - Chhat\n"
    detail+=f"RSI: {rsi_val}\n"
    detail+=f"Price Abhi: {price:.5f}\n"
    # DECISION - SIMPLE
    # Agar Trend UP hai aur Price Support ke paas hai to BUY - kyunki Support se upar jayega
    # Agar Trend DOWN hai aur Price Resistance ke paas hai to SELL - kyunki Resistance se neeche ayega
    # Agar beech me hai to Trend ke saath jao
    if trend=="UP" and dist_sup<0.10:
        final="BUY";confidence=85;setup="SUPPORT_BUY";detail+="Decision: Trend UP hai aur Support ke paas hai - Isliye BUY - Support se upar jayega\n"
        detail+="1 Point Wala Setup: Haan - Support ke upar hai - Thodi si upar gayi to jeet\n"
    elif trend=="DOWN" and dist_res<0.10:
        final="SELL";confidence=85;setup="RESISTANCE_SELL";detail+="Decision: Trend DOWN hai aur Resistance ke paas hai - Isliye SELL - Resistance se neeche ayega\n"
        detail+="1 Point Wala Setup: Haan - Resistance ke neeche hai - Thodi si neeche gayi to jeet\n"
    elif trend=="UP":
        final="BUY";confidence=70;setup="TREND_BUY";detail+="Decision: Trend UP hai - Isliye BUY\n"
        detail+="1 Point Wala Setup: Nahi - Beech me hai\n"
    elif trend=="DOWN":
        final="SELL";confidence=70;setup="TREND_SELL";detail+="Decision: Trend DOWN hai - Isliye SELL\n"
        detail+="1 Point Wala Setup: Nahi - Beech me hai\n"
    else:
        final="BUY" if rsi_val>50 else "SELL";confidence=60;setup="MIDDLE";detail+="Decision: Trend Sideways hai - RSI ke saath ja raha hun\n"
        detail+="1 Point Wala Setup: Nahi\n"
    # EXPERIENCE - Agar ye Pair 2 dafa lagatar hara hai to usko kam karo
    if pair in PAIR_MEMORY:
        m=PAIR_MEMORY[pair]
        if m["last_2"]==["LOSS","LOSS"]:
            confidence-=20;detail+="Experience: Ye Pair 2 dafa lagatar hara hai - Isliye Accuracy kam ki hai\n"
    detail+="Pocket Rule: Trade 5 Mint baad AUTO Close hogi - Manual Close nahi hoga - Sirf CLOSE wali Price dekhi jayegi - SELL hai to 1 Point bhi upar to Haar - BUY hai to 1 Point bhi neeche to Haar\n"
    return final,rsi_val,detail,price,confidence,source,setup
def scan_all_pairs():
    results=[]
    for p in PAIRS:
        try:
            sig,rsi,detail,price,acc,source,setup=get_signal_for_pair(p)
            if sig is None: continue
            results.append((p,sig,acc,price,detail,source,setup))
        except: pass
    results.sort(key=lambda x: x[2],reverse=True);return results
def auto_trade_loop(app):
    global auto_trading,total_trades,total_wins,total_losses,PAIR,bot_status,daily_signals,daily_date,VIRTUAL_BALANCE,last_status_time,last_signal_candle
    chat_id=app.bot_data.get("chat_id");import asyncio;bot_status="Chal raha hai"
    try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"BOT ON HO GAYA - NEW DESIGN\n\nTrade: M5 - 5 Mint wali\nSignal: 60 Second pehle - 1 Minute pehle\nRule: Sirf {MIN_ACCURACY} percent se upar\nPairs: 3 Pair - EURUSD, GBPUSD, USDJPY\nBalance: {VIRTUAL_BALANCE:.2f}\n\nKaam:\n1. 1 Minute pehle Signal dunga\n2. Tum Pocket me lagao\n3. 5 Mint baad AUTO Close hogi\n4. Me Result bataunga\n5. Phir agli Candle ke liye dobara"))
    except: pass
    while auto_trading:
        try:
            tz=pytz.timezone("Asia/Karachi");now=datetime.now(tz);today_str=now.strftime("%d-%m-%Y")
            if daily_date!=today_str: daily_date=today_str;daily_signals=0
            mins_to_next=5-(now.minute%5)
            if mins_to_next==5: mins_to_next=0
            next_candle_dt=now.replace(second=0,microsecond=0)+timedelta(minutes=mins_to_next)
            candle_key=next_candle_dt.strftime("%H:%M")
            if candle_key==last_signal_candle:
                time.sleep(5);continue
            sec_left=int((next_candle_dt-now).total_seconds())
            # 60 Second pehle hi Signal dega - 1 Minute pehle
            if sec_left<50 or sec_left>70:
                time.sleep(5);continue
            scanned=scan_all_pairs()
            if len(scanned)==0: time.sleep(5);continue
            p,sig,acc,price,detail,source,setup=scanned[0]
            if acc<MIN_ACCURACY:
                last_signal_candle=candle_key
                if time.time()-last_status_time>1800:
                    last_status_time=time.time()
                    try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"IS CANDLE PE SIGNAL NAHI DIYA - AGLI CANDLE PE DOBARA DEKHUNGA\n\nBest: {p} - {sig} - {acc} percent\n{MIN_ACCURACY} percent se kam hai, isliye chhor diya.\n\nBalance: {VIRTUAL_BALANCE:.2f}"))
                    except: pass
                time.sleep(35);continue
            last_signal_candle=candle_key
            daily_signals+=1;total_trades+=1;PAIR=p
            entry_dt=next_candle_dt;exit_dt=entry_dt+timedelta(minutes=5)
            entry_time_str=entry_dt.strftime("%I:%M:%S %p");exit_time_str=exit_dt.strftime("%I:%M:%S %p");entry_date_str=entry_dt.strftime("%d-%m-%Y")
            price_txt=f"{price:.5f}" if price else "N/A"
            try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"SIGNAL {total_trades} - 1 MINUTE PEHLE - JALDI LAGAO - {daily_signals} Aaj\n\nABHI LAGAO - {sec_left} sec me nayi Candle shuru hogi\n\nPair: {PAIR}\nPrice Abhi: {price_txt}\nSignal: {sig}\nAmount: {TRADE_AMOUNT}\nTrade: M5 - PURI 5 Mint\n\nENTRY: {entry_time_str}\nDATE: {entry_date_str}\nBAND HOGI: {exit_time_str} - AUTO CLOSE HOGI\n\nYAAD RAKHO: Trade 5 Mint baad AUTO Close hogi - Tum apni marzi se band nahi kar sakte - Sirf CLOSE wali Price dekhi jayegi - SELL hai to 1 Point bhi upar to HAAR - BUY hai to 1 Point bhi neeche to HAAR\n\nBalance: {VIRTUAL_BALANCE:.2f}\nCount: {total_wins} Pass - {total_losses} Fail\nAccuracy: {acc} percent\n\nANALYSIS:\n{detail}\n\nABHI Pocket me ja ke {PAIR} pe {sig} lagao - Bas 1 Point upar neeche chahiye\n\nIs Candle pe ab dobara Signal nahi dunga - 5 Mint baad Result bata ke agli Candle pe dobara dekhunga."))
            except: pass
            time.sleep(sec_left+310)
            exit_price,_,_=get_live_price(PAIR,"5m");close_time,_=get_time()
            if exit_price is None: continue
            exit_txt=f"{exit_price:.5f}" if exit_price else "N/A";win=False;draw=False
            if exit_price==price: draw=True
            elif sig=="BUY" and exit_price>price: win=True
            elif sig=="SELL" and exit_price<price: win=True
            else: win=False
            if draw:
                try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"SIGNAL {total_trades} DRAW\nPair: {PAIR}\nEntry: {price_txt}\nExit: {exit_txt}\nBalance: {VIRTUAL_BALANCE:.2f}\n\nAgli Candle pe dobara dekhunga."))
                except: pass
                continue
            if win:
                total_wins+=1;profit=TRADE_AMOUNT*PAYOUT;VIRTUAL_BALANCE+=profit;result_txt=f"PASS HO GAYI - WIN +{profit:.2f}"
                update_memory(PAIR,True,f"JEETA - Entry {price_txt} se Exit {exit_txt} - {sig} sahi tha")
                learn_msg=f"\n\nSEEKH LIYA: Ye setup jeet gaya"
            else:
                total_losses+=1;VIRTUAL_BALANCE-=TRADE_AMOUNT;result_txt=f"FAIL HO GAYI - LOSS -{TRADE_AMOUNT:.2f}"
                if sig=="BUY": galti="BUY liya tha lekin 5 Mint baad AUTO Close pe Price neeche thi - 1 Point bhi neeche to HAAR"
                else: galti="SELL liya tha lekin 5 Mint baad AUTO Close pe Price upar thi - 1 Point bhi upar to HAAR"
                update_memory(PAIR,False,galti)
                learn_msg=f"\n\nSEEKH LIYA: {galti}"
            winrate=int(total_wins/total_trades*100) if total_trades>0 else 0
            try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"SIGNAL {total_trades} CLOSE - AUTO CLOSE HUI\nPair: {PAIR}\nResult: {result_txt}\nEntry: {price_txt}\nExit: {exit_txt} - 5 Mint baad AUTO Close\nEntry: {entry_time_str} - Close: {close_time}\n\nBalance Ab: {VIRTUAL_BALANCE:.2f}\nCount: {total_wins} Pass - {total_losses} Fail\nWinrate: {winrate} percent\nAaj: {daily_signals}{learn_msg}\n\nAgli Candle pe dobara dekhunga."))
            except: pass
        except: time.sleep(10);continue
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bot - M5 - New Design - Clean\n\n/start_auto_trade - Bot ON karo\n/status - Poochho kya kar raha hun\n/balance - Balance + Count dekho\n/g7 - Abhi ka Best Signal\n/learn - Bot ne kya seekha hai\n/stop - Band\n\nKaam: 1 Minute pehle 1 Signal - 5 Mint baad AUTO Close - Phir dobara")
async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t,d=get_time()
    if not auto_trading:
        await update.message.reply_text(f"Bot BAND hai.\n/start_auto_trade likh ke ON karo.\nTime: {t} - {d}");return
    scanned=scan_all_pairs()
    if len(scanned)==0:
        await update.message.reply_text(f"Haan bhai, me dekh raha hun\nTime: {t}");return
    p,sig,acc,price,detail,source,setup=scanned[0]
    msg=f"Haan bhai, me dekh raha hun\n\nStatus: {bot_status}\nTime: {t} - {d}\n\nAbhi Best:\nPair: {p}\nSignal: {sig}\nAccuracy: {acc} percent\nPrice: {price:.5f}\n\n"
    if acc>=MIN_ACCURACY: msg+=f"Ye {MIN_ACCURACY} percent se upar hai, agli Candle se 1 Minute pehle Signal dunga."
    else: msg+=f"Ye {acc} percent hai, {MIN_ACCURACY} percent se kam hai, isliye is Candle ko chhor dunga, agli pe dobara dekhunga."
    msg+=f"\n\nBalance: {VIRTUAL_BALANCE:.2f}\nCount: {total_wins} Pass - {total_losses} Fail\nAaj: {daily_signals} Signal"
    await update.message.reply_text(msg)
async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t,d=get_time();winrate=int(total_wins/total_trades*100) if total_trades>0 else 0
    await update.message.reply_text(f"BALANCE:\n\nBalance Ab: {VIRTUAL_BALANCE:.2f}\nShuru: 1000.00\nProfit Loss: {VIRTUAL_BALANCE-1000:.2f}\n\nCOUNT:\nTotal Signal: {total_trades}\nPass: {total_wins}\nFail: {total_losses}\nWinrate: {winrate} percent\nAaj: {daily_signals}\nTime: {t} - {d}")
async def learn_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not TRADE_HISTORY:
        await update.message.reply_text("ABHI ME NE KUCH NAHI SEEKHA - ABHI KOI TRADE NAHI HUI.");return
    msg="BOT KA EXPERIENCE:\n\n"
    msg+="PAIR WISE:\n"
    for pair,m in PAIR_MEMORY.items():
        msg+=f"{pair}: {m['win']} Jeeta - {m['loss']} Hara - Last 2: {','.join(m['last_2'])}\n"
    msg+="\nAAKHRI 5 TRADE:\n"
    for tr in TRADE_HISTORY[-5:]:
        emoji="PASS" if tr["win"] else "FAIL"
        msg+=f"{emoji} {tr['time']} - {tr['pair']} - {tr['reason'][:80]}\n"
    await update.message.reply_text(msg)
async def g7_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scanned=scan_all_pairs()
    if len(scanned)==0:
        await update.message.reply_text("Price nahi mila.");return
    msg="M5 - New Design - 3 Pair:\n\n"
    for p,sig,acc,price,detail,source,setup in scanned:
        price_txt=f"{price:.5f}" if price else "N/A";msg+=f"{p} - {sig} - {acc} percent - Price {price_txt}\n"
    if scanned:
        p,sig,acc,price,detail,source,setup=scanned[0];msg+=f"\nBEST: {p}\nSignal: {sig}\nAccuracy: {acc} percent\nPrice: {price:.5f}\n\n{detail}"
    await update.message.reply_text(msg)
async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price,candles,source=get_live_price(PAIR,"5m")
    if price is None: await update.message.reply_text(f"{PAIR} Price nahi mila.")
    else: await update.message.reply_text(f"{PAIR} Price: {price}\nSource: {source}")
async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading;context.application.bot_data["chat_id"]=update.effective_chat.id
    if auto_trading:
        await update.message.reply_text("Bot pehle se chal raha hai - /status likh ke dekho.");return
    auto_trading=True;t,d=get_time()
    await update.message.reply_text(f"BOT ON HO GAYA - NEW DESIGN\nTrade: M5 - 5-5 Wali\nSignal: 1 Minute pehle - 60 Second pehle\nRule: Sirf {MIN_ACCURACY} percent se upar\nPairs: 3 Pair - EURUSD, GBPUSD, USDJPY\nBalance: {VIRTUAL_BALANCE:.2f}\nStart: {t} - {d}\n\nKaam: 1 Minute pehle Signal - 5 Mint baad AUTO Close - Phir dobara")
    threading.Thread(target=auto_trade_loop,args=(context.application,),daemon=True).start()
async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading,bot_status;auto_trading=False;bot_status="Band ho gaya";t,d=get_time();save_memory()
    await update.message.reply_text(f"BOT BAND - Time: {t} - {d}\nBalance: {VIRTUAL_BALANCE:.2f}\nCount: {total_wins} Pass - {total_losses} Fail\nMemory Save kar di.")
if __name__=="__main__":
    app=ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start",start));app.add_handler(CommandHandler("status",status_cmd));app.add_handler(CommandHandler("balance",balance_cmd));app.add_handler(CommandHandler("price",price_cmd));app.add_handler(CommandHandler("g7",g7_cmd));app.add_handler(CommandHandler("start_auto_trade",start_auto_trade));app.add_handler(CommandHandler("stop",stop));app.add_handler(CommandHandler("learn",learn_cmd))
    print("Bot chal raha hai...");app.run_polling()
