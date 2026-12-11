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
# ===== PROPER STRATEGY - SAB KUCH SAAF SAAF =====
# 1. Trade sirf M5 - 5 Mint wali - 5-5 wali Candle
# 2. Signal 45 Second pehle dega - taake lagane ka time mile
# 3. Ek Candle pe sirf 1 Signal - dobara nahi
# 4. Signal ke baad 5 Mint wait karega - beech me koi Signal nahi
# 5. 5 Mint baad AUTO Close - Manual Close nahi hoga
# 6. Sirf CLOSE wali Price dekhi jayegi - SELL hai to 1 Point bhi upar = HAAR
# 7. Support = Farsh neeche, Resistance = Chhat upar - ulta nahi bolega
MARKET="NORMAL";TIMEFRAME=5;MODE="DEMO";MIN_ACCURACY=70;MAX_DAILY_SIGNALS=100
SIGNAL_BEFORE_SEC=45
NORMAL_PAIRS=["EURUSD","GBPUSD","USDJPY","AUDUSD","USDCAD","EURJPY","NZDUSD","EURGBP","GBPJPY","AUDJPY","EURCHF","USDCHF","GBPCHF","AUDCAD","NZDJPY","EURAUD","GBPAUD","EURCAD","AUDCHF","CADJPY"]
PAIR="EURUSD";auto_trading=False;total_trades=0;total_wins=0;total_losses=0
daily_signals=0;daily_date="";bot_status="Band hai";last_status_time=0;last_signal_candle=""
VIRTUAL_BALANCE=1000.0;TRADE_AMOUNT=10.0;PAYOUT=0.82
NO_MANUAL_CLOSE=True
TRADE_DURATION_MINUTES=5
MEMORY_FILE="bot_memory.json"
PAIR_MEMORY={};SETUP_MEMORY={};TRADE_HISTORY=[]
def load_memory():
    global PAIR_MEMORY, SETUP_MEMORY, TRADE_HISTORY, MIN_ACCURACY, total_trades, total_wins, total_losses, VIRTUAL_BALANCE
    try:
        with open(MEMORY_FILE,"r") as f:
            data=json.load(f)
            PAIR_MEMORY=data.get("pairs",{});SETUP_MEMORY=data.get("setups",{});TRADE_HISTORY=data.get("history",[]);MIN_ACCURACY=data.get("min_accuracy",70)
            total_trades=data.get("total_trades",0);total_wins=data.get("total_wins",0);total_losses=data.get("total_losses",0);VIRTUAL_BALANCE=data.get("balance",1000.0)
    except: PAIR_MEMORY={};SETUP_MEMORY={};TRADE_HISTORY=[]
def save_memory():
    try:
        with open(MEMORY_FILE,"w") as f:
            json.dump({"pairs":PAIR_MEMORY,"setups":SETUP_MEMORY,"history":TRADE_HISTORY,"min_accuracy":MIN_ACCURACY,"total_trades":total_trades,"total_wins":total_wins,"total_losses":total_losses,"balance":VIRTUAL_BALANCE},f)
    except: pass
load_memory()
def update_memory(pair,setup,win,reason):
    global MIN_ACCURACY
    if pair not in PAIR_MEMORY: PAIR_MEMORY[pair]={"win":0,"loss":0,"last_2":[]}
    if win: PAIR_MEMORY[pair]["win"]+=1
    else: PAIR_MEMORY[pair]["loss"]+=1
    PAIR_MEMORY[pair]["last_2"].append("WIN" if win else "LOSS");PAIR_MEMORY[pair]["last_2"]=PAIR_MEMORY[pair]["last_2"][-2:]
    if setup not in SETUP_MEMORY: SETUP_MEMORY[setup]={"win":0,"loss":0}
    if win: SETUP_MEMORY[setup]["win"]+=1
    else: SETUP_MEMORY[setup]["loss"]+=1
    TRADE_HISTORY.append({"pair":pair,"setup":setup,"win":win,"reason":reason,"time":datetime.now().strftime("%H:%M")})
    if len(TRADE_HISTORY)>50: TRADE_HISTORY.pop(0)
    if total_trades>0 and total_losses>=3 and (total_wins/total_trades)<0.4:
        if MIN_ACCURACY!=75: MIN_ACCURACY=75
    if total_trades>=5 and (total_wins/total_trades)>0.7:
        if MIN_ACCURACY!=70: MIN_ACCURACY=70
    save_memory()
def get_pair_penalty(pair):
    if pair in PAIR_MEMORY:
        m=PAIR_MEMORY[pair]
        if m["last_2"]==["LOSS","LOSS"]: return 20, "⚠️ YE PAIR 2 DAFA LAGATAR HARA HAI - ISKO CHHOR DIYA"
        if m["loss"]>=3 and m["win"]==0: return 15, "⚠️ YE PAIR 3 DAFA HARA, 1 DAFA BHI NAHI JEETA"
    return 0, ""
def get_setup_bonus(setup):
    if setup in SETUP_MEMORY:
        s=SETUP_MEMORY[setup];total=s["win"]+s["loss"]
        if total>=2 and s["win"]>s["loss"]: return 5, f"✅ YE SETUP {s['win']} DAFA JEETA HAI"
        if total>=2 and s["loss"]>s["win"]: return -10, f"❌ YE SETUP {s['loss']} DAFA HARA HAI"
    return 0, ""
def get_live_price(pair,interval="5m"):
    try:
        url=f"https://query1.finance.yahoo.com/v8/finance/chart/{pair}=X?interval={interval}&range=1d"
        r=requests.get(url,headers={"User-Agent":"Mozilla/5.0"},proxies=get_proxies(),timeout=10)
        if r.status_code==200:
            data=r.json();price=data["chart"]["result"][0]["meta"]["regularMarketPrice"]
            ts=data["chart"]["result"][0]["timestamp"][-50:];q=data["chart"]["result"][0]["indicators"]["quote"][0]
            candles=[];volumes=[]
            for i in range(len(ts)):
                try:
                    if q["close"][i] is None: continue
                    candles.append({"open":q["open"][i],"high":q["high"][i],"low":q["low"][i],"close":q["close"][i]})
                    volumes.append(q.get("volume",[0])[i] if q.get("volume") else 0)
                except: pass
            return float(price),candles,volumes,"YAHOO"
    except: pass
    return None,[],[],"NOT_FOUND"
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
def calc_macd(candles):
    if len(candles)<26: return 0,0
    e12=calc_ema(candles,12);e26=calc_ema(candles,26);macd=e12-e26;return macd,macd*0.9
def backtest_setup(candles,final):
    if len(candles)<20: return 50, "Backtest ke liye candle kam hain"
    wins=0;total=0
    for i in range(len(candles)-6, len(candles)-1):
        if i<5: continue
        entry=candles[i]["close"];exit_p=candles[i+1]["close"]
        if final=="BUY":
            if exit_p>entry: wins+=1
        else:
            if exit_p<entry: wins+=1
        total+=1
    if total==0: return 50, "Backtest nahi ho saka"
    rate=int(wins/total*100)
    if rate>=70: return rate, f"✅ BACKTEST: Pichli {total} Candle me {wins} dafa jeeta - {rate}%"
    elif rate<=30: return rate, f"❌ BACKTEST: Pichli {total} Candle me sirf {wins} dafa jeeta - {rate}%"
    else: return rate, f"➖ BACKTEST: Pichli {total} Candle me {wins} dafa jeeta - {rate}%"
def get_signal_for_pair(pair):
    # ===== PROPER STRATEGY - STEP BY STEP =====
    # STEP 1: Trend dekho - 50 Candle ka
    # STEP 2: Support / Resistance dekho - Support neeche Farsh, Resistance upar Chhat - Ulta nahi
    # STEP 3: Price Action - Candle ki shakal
    # STEP 4: Volume - Market jaag rahi hai ya so rahi hai
    # STEP 5: Volatility - Market kitni tez hai
    # STEP 6: 15M - Badi Candle kya keh rahi hai
    # STEP 7: Momentum - Taqat kitni hai
    # STEP 8: Indicator - RSI, MACD, Bollinger - sabse aakhir me
    # STEP 9: 1 Point wala Setup - Support ke upar se BUY, Resistance ke neeche se SELL
    # STEP 10: Backtest + Experience - Pichli galti dobara nahi
    price,candles,volumes,source=get_live_price(pair,"5m")
    if price is None or len(candles)<20: return None,None,None,None,0,source,""
    price15,candles15,vol15,_=get_live_price(pair,"15m")
    rsi_val=calc_rsi(candles);results=[];analysis_txt=""
    # STEP 1 - TREND
    ema50=calc_ema(candles,50);ema21=calc_ema(candles,21);ema9=calc_ema(candles,9)
    trend="UP" if price>ema50 and ema9>ema21>ema50 else "DOWN" if price<ema50 and ema9<ema21<ema50 else "SIDEWAYS"
    if trend=="UP": results.append(("TREND",("BUY","Trend Upar")));analysis_txt+="📈 STEP 1 - Trend: Upar Hai\n"
    elif trend=="DOWN": results.append(("TREND",("SELL","Trend Neeche")));analysis_txt+="📉 STEP 1 - Trend: Neeche Hai\n"
    else: results.append(("TREND",(("BUY" if price>ema21 else "SELL"),"Trend Sideways")));analysis_txt+="➖ STEP 1 - Trend: Sideways Hai\n"
    # STEP 2 - SUPPORT / RESISTANCE - SAHI WALA
    last20=candles[-20:]
    lows_below=[c["low"] for c in last20 if c["low"] < price]
    highs_above=[c["high"] for c in last20 if c["high"] > price]
    sup=max(lows_below) if lows_below else min([c["low"] for c in last20])
    res=min(highs_above) if highs_above else max([c["high"] for c in last20])
    dist_sup=abs(price-sup)/price*100 if price else 0
    dist_res=abs(price-res)/price*100 if price else 0
    setup_type=""
    if dist_sup<0.05 and dist_sup<dist_res:
        results.append(("SUPPORT",("BUY",f"Support {sup:.5f} pe hai - Farsh pe hai")))
        analysis_txt+=f"🟢 STEP 2 - Support: {sup:.5f} pe hai - Farsh pe hai - BUY\n";setup_type="SUPPORT_BUY"
    elif dist_res<0.05 and dist_res<dist_sup:
        results.append(("SUPPORT",("SELL",f"Resistance {res:.5f} pe hai - Chhat pe hai")))
        analysis_txt+=f"🔴 STEP 2 - Resistance: {res:.5f} pe hai - Chhat pe hai - SELL\n";setup_type="RESISTANCE_SELL"
    else:
        results.append(("SUPPORT",(("BUY" if price>(sup+res)/2 else "SELL"),"Beech me hai")))
        analysis_txt+=f"➖ STEP 2 - Beech me hai - Support {sup:.5f} neeche, Resistance {res:.5f} upar\n";setup_type="MIDDLE"
    # STEP 3 - PRICE ACTION
    last=candles[-1];body=abs(last["close"]-last["open"]);candle_range=abs(last["high"]-last["low"]) if last["high"]!=last["low"] else 0.0001
    body_ratio=body/candle_range if candle_range else 0
    if last["close"]>last["open"] and body_ratio>0.6: results.append(("PRICE ACTION",("BUY","Bari Green Candle")));analysis_txt+="🟢 STEP 3 - Price Action: Bari Green Candle\n"
    elif last["close"]<last["open"] and body_ratio>0.6: results.append(("PRICE ACTION",("SELL","Bari Red Candle")));analysis_txt+="🔴 STEP 3 - Price Action: Bari Red Candle\n"
    elif body_ratio<0.2: results.append(("PRICE ACTION",(("BUY" if last["close"]>last["open"] else "SELL"),"Doji")));analysis_txt+="➖ STEP 3 - Price Action: Doji\n"
    else: results.append(("PRICE ACTION",(("BUY" if last["close"]>last["open"] else "SELL"),"Normal Candle")));analysis_txt+="➖ STEP 3 - Price Action: Normal Candle\n"
    # STEP 4 - VOLUME
    if volumes and len(volumes)>=5:
        avg_vol=sum([v for v in volumes[-10:] if v])/10 if volumes[-10:] else 0
        curr_vol=volumes[-1] if volumes[-1] else 0
        if avg_vol>0 and curr_vol>avg_vol*1.2: results.append(("VOLUME",(("BUY" if last["close"]>last["open"] else "SELL"),"Volume Zyada")));analysis_txt+="📊 STEP 4 - Volume: Zyada Hai\n"
        elif avg_vol>0 and curr_vol<avg_vol*0.5: results.append(("VOLUME",(("BUY" if last["close"]>last["open"] else "SELL"),"Volume Kam")));analysis_txt+="📊 STEP 4 - Volume: Kam Hai\n"
        else: results.append(("VOLUME",(("BUY" if last["close"]>last["open"] else "SELL"),"Volume Normal")));analysis_txt+="📊 STEP 4 - Volume: Normal Hai\n"
    # STEP 5 - VOLATILITY
    closes=[c["close"] for c in candles[-20:]];avg=sum(closes)/len(closes);volatility=(sum([(x-avg)**2 for x in closes])/len(closes))**0.5/avg*100 if avg else 0
    if volatility<0.02: results.append(("VOLATILITY",(("BUY" if last["close"]>last["open"] else "SELL"),"Volatility Kam")));analysis_txt+="🐢 STEP 5 - Volatility: Kam Hai\n"
    elif volatility>0.15: results.append(("VOLATILITY",(("BUY" if last["close"]>last["open"] else "SELL"),"Volatility Zyada")));analysis_txt+="⚡ STEP 5 - Volatility: Zyada Hai\n"
    else: results.append(("VOLATILITY",(("BUY" if last["close"]>last["open"] else "SELL"),"Volatility Theek")));analysis_txt+="✅ STEP 5 - Volatility: Theek Hai\n"
    # STEP 6 - 15M
    if candles15 and len(candles15)>=10:
        ema15_21=calc_ema(candles15,21);price15_val=candles15[-1]["close"]
        if price15_val>ema15_21: results.append(("HTF-15M",("BUY","15M Upar")));analysis_txt+="📈 STEP 6 - 15M: Upar Hai\n"
        else: results.append(("HTF-15M",("SELL","15M Neeche")));analysis_txt+="📉 STEP 6 - 15M: Neeche Hai\n"
    # STEP 7 - MOMENTUM
    mom=candles[-1]["close"]-candles[-5]["close"] if len(candles)>=5 else 0
    if mom>0: results.append(("MOMENTUM",("BUY",f"Momentum Upar")));analysis_txt+=f"💪 STEP 7 - Momentum: Upar Hai\n"
    else: results.append(("MOMENTUM",("SELL",f"Momentum Neeche")));analysis_txt+=f"💪 STEP 7 - Momentum: Neeche Hai\n"
    # STEP 8 - INDICATOR
    if rsi_val<30: results.append(("RSI",("BUY",f"RSI {rsi_val} Oversold")))
    elif rsi_val>70: results.append(("RSI",("SELL",f"RSI {rsi_val} Overbought")))
    else: results.append(("RSI",(("BUY" if rsi_val>50 else "SELL"),f"RSI {rsi_val}")))
    macd,sig=calc_macd(candles)
    if macd>sig: results.append(("MACD",("BUY",f"MACD Bullish")))
    else: results.append(("MACD",("SELL",f"MACD Bearish")))
    if len(candles)>=20:
        avg2=sum(closes)/len(closes);std=(sum([(x-avg2)**2 for x in closes])/len(closes))**0.5
        upper=avg2+2*std;lower=avg2-2*std
        if price>=upper: results.append(("BOLLINGER",("SELL",f"Upper {upper:.5f}")))
        elif price<=lower: results.append(("BOLLINGER",("BUY",f"Lower {lower:.5f}")))
        else: results.append(("BOLLINGER",(("BUY" if price>avg2 else "SELL"),f"Middle {avg2:.5f}")))
    # STEP 9 - 1 POINT WALA
    win_by_1_point=False
    if trend=="UP" and dist_sup<0.08:
        win_by_1_point=True;analysis_txt+="🎯 STEP 9 - 1 POINT WALA: Support ke upar hai - thodi si upar gayi to jeet\n"
    elif trend=="DOWN" and dist_res<0.08:
        win_by_1_point=True;analysis_txt+="🎯 STEP 9 - 1 POINT WALA: Resistance ke neeche hai - thodi si neeche gayi to jeet\n"
    else:
        analysis_txt+="⚠️ STEP 9 - 1 POINT WALA NAHI HAI - Support/Resistance se door hai\n"
    analysis_txt+="📌 POCKET RULE: Trade 5 Mint baad AUTO Close hogi - Manual Close nahi hoga\n"
    votes=[s for _,(s,_) in results];buy=votes.count("BUY");sell=votes.count("SELL")
    if buy>sell: final="BUY"
    elif sell>buy: final="SELL"
    else: final="BUY" if rsi_val>50 else "SELL"
    confidence=int(max(buy,sell)/len(results)*100) if results else 0
    # STEP 10 - BACKTEST + EXPERIENCE
    bt_rate,bt_txt=backtest_setup(candles,final)
    analysis_txt+=f"\n🔁 STEP 10 - {bt_txt}\n"
    penalty,penalty_txt=get_pair_penalty(pair)
    if penalty>0: analysis_txt+=f"{penalty_txt}\n"
    bonus,bonus_txt=get_setup_bonus(setup_type+"_"+final)
    if bonus!=0: analysis_txt+=f"{bonus_txt}\n"
    if bt_rate<30: confidence-=15
    elif bt_rate>=70: confidence+=5
    confidence-=penalty;confidence+=bonus
    if win_by_1_point: confidence+=5
    confidence=max(0,min(100,confidence))
    detail=analysis_txt+"\n--- Indicator ---\n"
    for name,(s,txt) in results:
        emoji="🟢" if s=="BUY" else "🔴";detail+=f"{emoji} {name}: {s} - {txt}\n"
    detail+=f"\nVotes: BUY {buy} - SELL {sell} | Accuracy: {confidence}%"
    return final,rsi_val,detail,price,confidence,source,setup_type+"_"+final
def scan_all_pairs():
    results=[]
    for p in NORMAL_PAIRS:
        try:
            sig,rsi,detail,price,acc,source,setup=get_signal_for_pair(p)
            if sig is None: continue
            results.append((p,sig,acc,price,detail,source,setup))
        except: pass
    results.sort(key=lambda x: x[2],reverse=True);return results
def auto_trade_loop(app):
    global auto_trading,total_trades,total_wins,total_losses,PAIR,bot_status,daily_signals,daily_date,VIRTUAL_BALANCE,last_status_time,last_signal_candle
    chat_id=app.bot_data.get("chat_id");import asyncio;bot_status="Chal raha hai - Market dekh raha hun"
    try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"🤖 BOT ON HO GAYA - PROPER STRATEGY WALA!\n\nTrade: M5 - 5 Mint wali\nSignal: 45 Second pehle - Ek Candle pe sirf 1 Signal\nRule: Sirf {MIN_ACCURACY}% se upar\nPairs: 20 Pair\nBalance: ${VIRTUAL_BALANCE:.2f}\n\nKaam aise hoga:\n1. 45 Sec pehle Signal dunga\n2. Tum Pocket me lagao\n3. 5 Mint baad AUTO Close hogi\n4. Me Result bataunga\n5. Phir agli Candle ke liye dobara dekhunga"))
    except: pass
    while auto_trading:
        try:
            tz=pytz.timezone("Asia/Karachi");now=datetime.now(tz);today_str=now.strftime("%d-%m-%Y")
            if daily_date!=today_str: daily_date=today_str;daily_signals=0
            mins_to_next=5-(now.minute%5)
            if mins_to_next==5: mins_to_next=0
            next_candle_dt=now.replace(second=0,microsecond=0)+timedelta(minutes=mins_to_next)
            candle_key=next_candle_dt.strftime("%H:%M")
            # Ek Candle pe sirf 1 Signal - dobara nahi
            if candle_key==last_signal_candle:
                time.sleep(5);continue
            sec_left=int((next_candle_dt-now).total_seconds())
            # 45 Second pehle hi Signal dega - usse pehle wait karega
            if sec_left<30 or sec_left>50:
                time.sleep(5);continue
            scanned=scan_all_pairs()
            if len(scanned)==0: time.sleep(5);continue
            p,sig,acc,price,detail,source,setup=scanned[0]
            if acc<MIN_ACCURACY:
                # Is Candle ko chhor do - agli Candle pe dobara dekhenge
                last_signal_candle=candle_key
                if time.time()-last_status_time>1800:
                    last_status_time=time.time()
                    try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"⏳ IS CANDLE PE SIGNAL NAHI DIYA - AGLI CANDLE PE DOBARA DEKHUNGA\n\nBest: {p} - {sig} - {acc}%\n{MIN_ACCURACY}% se kam hai, isliye chhor diya.\n\nBalance: ${VIRTUAL_BALANCE:.2f}"))
                    except: pass
                time.sleep(35);continue
            # Signal de do - aur is Candle ko lock kar do taake dobara na de
            last_signal_candle=candle_key
            daily_signals+=1;total_trades+=1;PAIR=p
            entry_dt=next_candle_dt;exit_dt=entry_dt+timedelta(minutes=5)
            entry_time_str=entry_dt.strftime("%I:%M:%S %p");exit_time_str=exit_dt.strftime("%I:%M:%S %p");entry_date_str=entry_dt.strftime("%d-%m-%Y")
            price_txt=f"{price:.5f}" if price else "N/A"
            try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"🚨 SIGNAL #{total_trades} - 45 SEC PEHLE! JALDI LAGAO! ({daily_signals} Aaj)\n\n⚠️ ABHI LAGAO - {sec_left} sec me nayi Candle shuru hogi!\n\nPair: {PAIR} ⭐\nPrice Abhi: {price_txt}\nSignal: {sig} {'🟢 CALL / BUY' if sig=='BUY' else '🔴 PUT / SELL'}\nAmount: ${TRADE_AMOUNT}\nTrade: M5 - PURI 5 Mint\n\n🕯️ ENTRY: {entry_time_str}\n📅 DATE: {entry_date_str}\n⏰ BAND HOGI: {exit_time_str} - AUTO CLOSE HOGI\n\n⚠️ YAAD RAKHO: Trade 5 Mint baad AUTO Close hogi - Tum apni marzi se band nahi kar sakte - Sirf CLOSE wali Price dekhi jayegi - SELL hai to 1 Point bhi upar = HAAR - BUY hai to 1 Point bhi neeche = HAAR\n\n💰 Balance: ${VIRTUAL_BALANCE:.2f}\n📊 Count: {total_wins} Pass ✅ / {total_losses} Fail ❌\nAccuracy: {acc}% ✅\n\nPROPER STRATEGY - STEP BY STEP:\n{detail}\n\n👉 ABHI Pocket me ja ke {PAIR} pe {sig} lagao! Bas 1 point upar/neeche chahiye!\n\nIs Candle pe ab dobara Signal nahi dunga - 5 Mint baad Result bata ke agli Candle pe dobara dekhunga."))
            except: pass
            time.sleep(sec_left+310)
            exit_price,_,_,_=get_live_price(PAIR,"5m");close_time,_=get_time()
            if exit_price is None: continue
            exit_txt=f"{exit_price:.5f}" if exit_price else "N/A";win=False;draw=False
            if exit_price==price: draw=True
            elif sig=="BUY" and exit_price>price: win=True
            elif sig=="SELL" and exit_price<price: win=True
            else: win=False
            if draw:
                try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"➖ SIGNAL #{total_trades} DRAW!\nPair: {PAIR}\nEntry: {price_txt}\nExit: {exit_txt}\nBalance: ${VIRTUAL_BALANCE:.2f}\n\nAgli Candle pe dobara dekhunga."))
                except: pass
                continue
            if win:
                total_wins+=1;profit=TRADE_AMOUNT*PAYOUT;VIRTUAL_BALANCE+=profit;result_txt=f"✅ PASS HO GAYI! WIN +${profit:.2f}"
                learn_reason=f"JEETA - Entry {price_txt} se Exit {exit_txt} - {sig} sahi tha - 5 Mint baad AUTO Close hui"
                update_memory(PAIR,setup,True,learn_reason)
                learn_msg=f"\n\n🧠 SEEKH LIYA: Ye setup jeet gaya!"
            else:
                total_losses+=1;VIRTUAL_BALANCE-=TRADE_AMOUNT;result_txt=f"❌ FAIL HO GAYI! LOSS -${TRADE_AMOUNT:.2f}"
                if sig=="BUY": galti="BUY liya tha lekin 5 Mint baad AUTO Close pe Price neeche thi - 1 Point bhi neeche = HAAR"
                else: galti="SELL liya tha lekin 5 Mint baad AUTO Close pe Price upar thi - 1 Point bhi upar = HAAR"
                update_memory(PAIR,setup,False,galti)
                learn_msg=f"\n\n🧠 SEEKH LIYA: {galti}"
            winrate=int(total_wins/total_trades*100) if total_trades>0 else 0
            try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"🏁 SIGNAL #{total_trades} CLOSE! - AUTO CLOSE HUI\nPair: {PAIR}\nResult: {result_txt}\nEntry: {price_txt}\nExit: {exit_txt} - 5 Mint baad AUTO Close\nEntry: {entry_time_str} - Close: {close_time}\n\n💰 Balance Ab: ${VIRTUAL_BALANCE:.2f}\n📊 Count: {total_wins} Pass ✅ / {total_losses} Fail ❌\nWinrate: {winrate}%\nAaj: {daily_signals}{learn_msg}\n\nAgli Candle pe dobara dekhunga."))
            except: pass
        except: time.sleep(10);continue
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 Bot - M5 - Proper Strategy Wala!\n\n/start_auto_trade - Bot ON karo\n/status - Poochho kya kar raha hun\n/balance - Balance + Count dekho\n/g7 - Abhi ka Best Signal\n/learn - Bot ne kya seekha hai\n/stop - Band\n\n📌 Kaam: 45 Sec pehle 1 Signal - 5 Mint baad AUTO Close - Phir dobara")
async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t,d=get_time()
    if not auto_trading:
        await update.message.reply_text(f"😴 Bot BAND hai.\n/start_auto_trade likh ke ON karo.\nTime: {t} - {d}");return
    scanned=scan_all_pairs()
    if len(scanned)==0:
        await update.message.reply_text(f"👀 Haan bhai, me dekh raha hun!\nTime: {t}");return
    p,sig,acc,price,detail,source,setup=scanned[0]
    msg=f"👀 Haan bhai, me dekh raha hun!\n\nStatus: {bot_status}\nTime: {t} - {d}\n\nAbhi Best:\nPair: {p}\nSignal: {sig}\nAccuracy: {acc}%\nPrice: {price:.5f}\n\n"
    if acc>=MIN_ACCURACY: msg+=f"✅ Ye {MIN_ACCURACY}% se upar hai, agli Candle se 45 sec pehle Signal dunga."
    else: msg+=f"⏳ Ye {acc}% hai, {MIN_ACCURACY}% se kam hai, isliye is Candle ko chhor dunga, agli pe dobara dekhunga."
    msg+=f"\n\n💰 Balance: ${VIRTUAL_BALANCE:.2f}\n📊 Count: {total_wins} Pass ✅ / {total_losses} Fail ❌\n📊 Aaj: {daily_signals} Signal"
    await update.message.reply_text(msg)
async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t,d=get_time();winrate=int(total_wins/total_trades*100) if total_trades>0 else 0
    await update.message.reply_text(f"💰 BALANCE:\n\nBalance Ab: ${VIRTUAL_BALANCE:.2f}\nShuru: $1000.00\nProfit/Loss: ${VIRTUAL_BALANCE-1000:.2f}\n\n📊 COUNT:\nTotal Signal: {total_trades}\nPass: {total_wins} ✅\nFail: {total_losses} ❌\nWinrate: {winrate}%\nAaj: {daily_signals}\nTime: {t} - {d}\n\n🧠 MIN_ACCURACY Ab: {MIN_ACCURACY}%")
async def learn_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not TRADE_HISTORY:
        await update.message.reply_text("🧠 ABHI ME NE KUCH NAHI SEEKHA - ABHI KOI TRADE NAHI HUI.");return
    msg="🧠 BOT KA EXPERIENCE:\n\n"
    msg+="📊 PAIR WISE:\n"
    for pair,m in PAIR_MEMORY.items():
        msg+=f"{pair}: {m['win']} Jeeta ✅ / {m['loss']} Hara ❌ - Last 2: {','.join(m['last_2'])}\n"
    msg+="\n📊 SETUP WISE:\n"
    for setup,s in SETUP_MEMORY.items():
        msg+=f"{setup}: {s['win']} Jeeta ✅ / {s['loss']} Hara ❌\n"
    msg+="\n📝 AAKHRI 5 TRADE:\n"
    for tr in TRADE_HISTORY[-5:]:
        emoji="✅" if tr["win"] else "❌"
        msg+=f"{emoji} {tr['time']} - {tr['pair']} - {tr['setup']} - {tr['reason'][:80]}\n"
    msg+=f"\n🧠 MIN_ACCURACY Ab: {MIN_ACCURACY}%"
    await update.message.reply_text(msg)
async def g7_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scanned=scan_all_pairs()
    if len(scanned)==0:
        await update.message.reply_text("❌ Price nahi mila.");return
    msg="🔥 M5 - Proper Strategy - 20 Pair:\n\n"
    for p,sig,acc,price,detail,source,setup in scanned:
        emoji="✅" if acc>=MIN_ACCURACY else "⏳" if acc>=60 else "❌";price_txt=f"{price:.5f}" if price else "N/A";msg+=f"{emoji} {p} - {sig} - {acc}% - Price {price_txt}\n"
    if scanned:
        p,sig,acc,price,detail,source,setup=scanned[0];msg+=f"\n⭐ BEST: {p}\nSignal: {sig}\nAccuracy: {acc}%\nPrice: {price:.5f}\n\n{detail}"
    await update.message.reply_text(msg)
async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price,candles,volumes,source=get_live_price(PAIR,"5m")
    if price is None: await update.message.reply_text(f"❌ {PAIR} Price nahi mila.")
    else: await update.message.reply_text(f"{PAIR} Price: {price}\nSource: {source}")
async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading;context.application.bot_data["chat_id"]=update.effective_chat.id
    if auto_trading:
        await update.message.reply_text("⚠️ Bot pehle se chal raha hai! /status likh ke dekho.");return
    auto_trading=True;t,d=get_time()
    await update.message.reply_text(f"🚀 BOT ON HO GAYA - PROPER STRATEGY WALA!\nTrade: M5 - 5-5 Wali\nSignal: 45 Sec pehle - Ek Candle pe sirf 1 Signal\nRule: Sirf {MIN_ACCURACY}% se upar\nPairs: 20 Pair\nBalance: ${VIRTUAL_BALANCE:.2f}\nStart: {t} - {d}\n\nKaam: 45 Sec pehle Signal - 5 Mint baad AUTO Close - Phir dobara")
    threading.Thread(target=auto_trade_loop,args=(context.application,),daemon=True).start()
async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading,bot_status;auto_trading=False;bot_status="Band ho gaya";t,d=get_time();save_memory()
    await update.message.reply_text(f"🛑 BOT BAND! Time: {t} - {d}\nBalance: ${VIRTUAL_BALANCE:.2f}\nCount: {total_wins} Pass ✅ / {total_losses} Fail ❌\n🧠 Memory Save kar di.")
if __name__=="__main__":
    app=ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start",start));app.add_handler(CommandHandler("status",status_cmd));app.add_handler(CommandHandler("balance",balance_cmd));app.add_handler(CommandHandler("price",price_cmd));app.add_handler(CommandHandler("g7",g7_cmd));app.add_handler(CommandHandler("start_auto_trade",start_auto_trade));app.add_handler(CommandHandler("stop",stop));app.add_handler(CommandHandler("learn",learn_cmd))
    print("Bot chal raha hai...");app.run_polling()
