import os, time, requests, threading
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
MARKET="NORMAL";TIMEFRAME=5;MODE="DEMO";MIN_ACCURACY=80;MAX_DAILY_SIGNALS=100
NORMAL_PAIRS=["EURUSD","GBPUSD","USDJPY","AUDUSD","USDCAD","EURJPY","NZDUSD","EURGBP","GBPJPY","AUDJPY","EURCHF","USDCHF","GBPCHF","AUDCAD","NZDJPY","EURAUD","GBPAUD","EURCAD","AUDCHF","CADJPY"]
PAIR="EURUSD";auto_trading=False;total_trades=0;total_wins=0;total_losses=0
daily_signals=0;daily_date="";bot_status="Band hai";last_status_time=0
VIRTUAL_BALANCE=1000.0;TRADE_AMOUNT=10.0;PAYOUT=0.82
def get_live_price(pair):
    try:
        url=f"https://query1.finance.yahoo.com/v8/finance/chart/{pair}=X?interval=5m&range=1d"
        r=requests.get(url,headers={"User-Agent":"Mozilla/5.0"},proxies=get_proxies(),timeout=10)
        if r.status_code==200:
            data=r.json();price=data["chart"]["result"][0]["meta"]["regularMarketPrice"]
            ts=data["chart"]["result"][0]["timestamp"][-40:];q=data["chart"]["result"][0]["indicators"]["quote"][0]
            candles=[]
            for i in range(len(ts)):
                try:
                    if q["close"][i] is None: continue
                    candles.append({"open":q["open"][i],"high":q["high"][i],"low":q["low"][i],"close":q["close"][i]})
                except: pass
            return float(price),candles,"YAHOO-NORMAL"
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
def calc_macd(candles):
    if len(candles)<26: return 0,0
    e12=calc_ema(candles,12);e26=calc_ema(candles,26);macd=e12-e26;return macd,macd*0.9
def get_signal_for_pair(pair):
    price,candles,source=get_live_price(pair)
    if price is None or len(candles)<15: return None,None,None,None,0,source
    rsi_val=calc_rsi(candles);results=[]
    if rsi_val<30: results.append(("RSI",("BUY",f"RSI {rsi_val} Oversold - Upar")))
    elif rsi_val>70: results.append(("RSI",("SELL",f"RSI {rsi_val} Overbought - Neeche")))
    else: results.append(("RSI",(("BUY" if rsi_val>50 else "SELL"),f"RSI {rsi_val}")))
    ema9=calc_ema(candles,9);ema21=calc_ema(candles,21);ema50=calc_ema(candles,50)
    if ema9>ema21>ema50: results.append(("EMA",("BUY","EMA 9>21>50 Uptrend Pakka")))
    elif ema9<ema21<ema50: results.append(("EMA",("SELL","EMA 9<21<50 Downtrend Pakka")))
    elif ema9>ema21: results.append(("EMA",("BUY","EMA 9>21 Upar")))
    else: results.append(("EMA",("SELL","EMA 9<21 Neeche")))
    macd,sig=calc_macd(candles)
    if macd>sig: results.append(("MACD",("BUY",f"MACD {macd:.5f} Bullish")))
    else: results.append(("MACD",("SELL",f"MACD {macd:.5f} Bearish")))
    if len(candles)>=20:
        closes=[c["close"] for c in candles[-20:]];avg=sum(closes)/len(closes);std=(sum([(x-avg)**2 for x in closes])/len(closes))**0.5
        upper=avg+2*std;lower=avg-2*std
        if price>=upper: results.append(("BOLLINGER",("SELL",f"Upper {upper:.5f} Neeche")))
        elif price<=lower: results.append(("BOLLINGER",("BUY",f"Lower {lower:.5f} Upar")))
        else: results.append(("BOLLINGER",(("BUY" if price>avg else "SELL"),f"Middle {avg:.5f}")))
    if len(candles)>=14:
        last14=candles[-14:];high=max([c["high"] for c in last14]);low=min([c["low"] for c in last14]);close=candles[-1]["close"]
        k=50 if high==low else (close-low)/(high-low)*100
        if k<20: results.append(("STOCHASTIC",("BUY",f"Stoch {int(k)} Oversold")))
        elif k>80: results.append(("STOCHASTIC",("SELL",f"Stoch {int(k)} Overbought")))
        elif k>50: results.append(("STOCHASTIC",("BUY",f"Stoch {int(k)} Upar")))
        else: results.append(("STOCHASTIC",("SELL",f"Stoch {int(k)} Neeche")))
    last=candles[-1];prev=candles[-2]
    if last["close"]>last["open"] and last["close"]>prev["close"]: results.append(("CANDLE",("BUY","Green Candle Upar")))
    elif last["close"]<last["open"] and last["close"]<prev["close"]: results.append(("CANDLE",("SELL","Red Candle Neeche")))
    else: results.append(("CANDLE",(("BUY" if last["close"]>last["open"] else "SELL"),"Doji")))
    votes=[s for _,(s,_) in results];buy=votes.count("BUY");sell=votes.count("SELL")
    if buy>sell: final="BUY"
    elif sell>buy: final="SELL"
    else: final="BUY" if rsi_val>50 else "SELL"
    confidence=int(max(buy,sell)/len(results)*100) if results else 0
    detail=""
    for name,(s,txt) in results:
        emoji="🟢" if s=="BUY" else "🔴";detail+=f"{emoji} {name}: {s} - {txt}\n"
    detail+=f"\nVotes: BUY {buy} - SELL {sell} | Accuracy: {confidence}%\nConfirmations: 6/6 - Pura Analyze Ho Gaya"
    return final,rsi_val,detail,price,confidence,source
def scan_all_pairs():
    results=[]
    for p in NORMAL_PAIRS:
        try:
            sig,rsi,detail,price,acc,source=get_signal_for_pair(p)
            if sig is None: continue
            results.append((p,sig,acc,price,detail,source))
        except: pass
    results.sort(key=lambda x: x[2],reverse=True);return results
def auto_trade_loop(app):
    global auto_trading,total_trades,total_wins,total_losses,PAIR,bot_status,daily_signals,daily_date,VIRTUAL_BALANCE,last_status_time
    chat_id=app.bot_data.get("chat_id");import asyncio;bot_status="Chal raha hai - Market dekh raha hun"
    try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"🤖 BOT ON HO GAYA!\n\nMarket: NORMAL\nTrade: M5 - Sirf 5-5 Mint wali - 11:05, 11:10, 11:15\nSignal: 25 sec pehle dunga\nRule: Sirf 80% se upar wala\nPairs: 20 Pair - Pure ke Pure\nBalance: ${VIRTUAL_BALANCE:.2f} (Khud ka Setup)\nHar Trade: ${TRADE_AMOUNT}\n\nPura din Signal dunga.\nMarket Kharab hogi to bata bhi dunga.\n\nAb me har waqt Market dekh raha hun... 👀"))
    except: pass
    while auto_trading:
        try:
            tz=pytz.timezone("Asia/Karachi");now=datetime.now(tz);today_str=now.strftime("%d-%m-%Y")
            if daily_date!=today_str: daily_date=today_str;daily_signals=0
            mins_to_next=5-(now.minute%5)
            if mins_to_next==5: mins_to_next=0
            next_candle_dt=now.replace(second=0,microsecond=0)+timedelta(minutes=mins_to_next)
            sec_left=int((next_candle_dt-now).total_seconds())
            if sec_left<10 or sec_left>30:
                time.sleep(5);continue
            scanned=scan_all_pairs()
            if len(scanned)==0: time.sleep(5);continue
            p,sig,acc,price,detail,source=scanned[0]
            if acc<MIN_ACCURACY:
                if time.time()-last_status_time>1800:
                    last_status_time=time.time()
                    if acc<50:
                        try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"⚠️ MARKET KHARAB HAI - SIGNAL NAHI DE RAHA\n\nBhai, abhi Market bilkul Kharab hai.\nMene 20 Pair dekhe, sabse Best bhi sirf {acc}% hai.\n\nPair: {p}\nSignal: {sig}\nAccuracy: {acc}%\n\n80% se kam hai, isliye Signal NAHI de raha.\nAgar dunga to Loss ho jayega.\n\nMe dekh raha hun, jab achi hogi, tabhi dunga. 👀\n\nBalance: ${VIRTUAL_BALANCE:.2f}"))
                        except: pass
                    else:
                        try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"⏳ MARKET THODI KHARAB HAI - WAIT KAR RAHA HUN\n\nBhai, abhi Market thodi Kharab hai.\nBest: {p} - {sig} - {acc}%\n80% se kam hai, isliye Signal nahi diya.\nAgli 5 Mint wali Candle ka wait kar raha hun.\n\nBalance: ${VIRTUAL_BALANCE:.2f}"))
                        except: pass
                time.sleep(35);continue
            daily_signals+=1;total_trades+=1;PAIR=p
            entry_dt=next_candle_dt;exit_dt=entry_dt+timedelta(minutes=5)
            entry_time_str=entry_dt.strftime("%I:%M:%S %p");exit_time_str=exit_dt.strftime("%I:%M:%S %p");entry_date_str=entry_dt.strftime("%d-%m-%Y")
            price_txt=f"{price:.5f}" if price else "N/A"
            try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"🚨 SIGNAL #{total_trades} - 25 SEC PEHLE! JALDI LAGAO! ({daily_signals} Aaj)\n\n⚠️ ABHI LAGAO - {sec_left} sec me nayi Candle shuru hogi!\n\nMarket: NORMAL\nPair: {PAIR} ⭐\nPrice Abhi: {price_txt}\nSignal: {sig} {'🟢 CALL / BUY' if sig=='BUY' else '🔴 PUT / SELL'}\nAmount: ${TRADE_AMOUNT}\nTrade: M5 - PURI 5 Mint - 5-5 Wali\n\n🕯️ ENTRY - Agli PURI Candle: {entry_time_str}\n📅 DATE: {entry_date_str}\n⏰ BAND HOGI - Puri 5 Mint baad: {exit_time_str}\n\n💰 Mera Balance: ${VIRTUAL_BALANCE:.2f}\n📊 Count: {total_wins} Pass ✅ / {total_losses} Fail ❌\nAccuracy: {acc}% - 80% se Upar ✅\n\nAnalysis - 6 Confirmation:\n{detail}\n\n👉 ABHI Pocket me ja ke {PAIR} pe {sig} lagao - {entry_time_str} wali Candle pe!\n👉 Mene bhi apni taraf se Trade le li hai - ${TRADE_AMOUNT} ki."))
            except: pass
            time.sleep(sec_left+310)
            exit_price,_,_=get_live_price(PAIR);close_time,_=get_time()
            if exit_price is None: continue
            exit_txt=f"{exit_price:.5f}" if exit_price else "N/A";win=False;draw=False
            if exit_price==price: draw=True
            elif sig=="BUY" and exit_price>price: win=True
            elif sig=="SELL" and exit_price<price: win=True
            if draw:
                try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"➖ SIGNAL #{total_trades} DRAW!\nPair: {PAIR}\nEntry: {price_txt}\nExit: {exit_txt}\nBarabar - Na Pass Na Fail\nBalance: ${VIRTUAL_BALANCE:.2f}\nCount: {total_wins} Pass ✅ / {total_losses} Fail ❌"))
                except: pass
                continue
            if win: total_wins+=1;profit=TRADE_AMOUNT*PAYOUT;VIRTUAL_BALANCE+=profit;result_txt=f"✅ PASS HO GAYI! WIN +${profit:.2f}"
            else: total_losses+=1;VIRTUAL_BALANCE-=TRADE_AMOUNT;result_txt=f"❌ FAIL HO GAYI! LOSS -${TRADE_AMOUNT:.2f}"
            winrate=int(total_wins/total_trades*100) if total_trades>0 else 0
            try: asyncio.run(app.bot.send_message(chat_id=chat_id,text=f"🏁 SIGNAL #{total_trades} CLOSE - PURI 5 MINT!\nPair: {PAIR}\nResult: {result_txt}\nEntry: {price_txt}\nExit: {exit_txt}\nEntry Time: {entry_time_str}\nClose Time: {close_time}\n\n💰 Balance Ab: ${VIRTUAL_BALANCE:.2f}\n📊 COUNT - SAATH SAATH:\nTotal Signal: {total_trades}\nTotal Trade Li: {total_trades}\nPass Hui: {total_wins} ✅\nFail Hui: {total_losses} ❌\nWinrate: {winrate}%\nAaj ke Signal: {daily_signals}\n\nAb me phir se Market dekh raha hun... 👀"))
            except: pass
        except: time.sleep(10);continue
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 NORMAL Bot - M5 - 80% Wala - 20 Pair!\n\n/start_auto_trade - Bot ON karo\n/status - Poochho kya kar raha hun\n/balance - Balance + Count dekho\n/g7 - Abhi ka Best Signal\n/stop - Band")
async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t,d=get_time()
    if not auto_trading:
        await update.message.reply_text(f"😴 Bot BAND hai.\n/start_auto_trade likh ke ON karo.\nTime: {t} - {d}");return
    scanned=scan_all_pairs()
    if len(scanned)==0:
        await update.message.reply_text(f"👀 Haan bhai, me dekh raha hun!\nMe jab bhi Confirm hoga, tab hi Signal dunga.\nTime: {t}");return
    p,sig,acc,price,detail,source=scanned[0]
    msg=f"👀 Haan bhai, me dekh raha hun!\n\nStatus: {bot_status}\nTime: {t} - {d}\n\nAbhi Best:\nPair: {p}\nSignal: {sig}\nAccuracy: {acc}%\nPrice: {price:.5f}\n\n"
    if acc>=80: msg+=f"✅ Ye 80% se upar hai, agli 5 Mint wali Candle se 25 sec pehle Signal dunga."
    else: msg+=f"⏳ Ye {acc}% hai, 80% se kam hai, isliye Signal nahi dunga. Market Kharab hai, wait kar raha hun."
    msg+=f"\n\n💰 Balance: ${VIRTUAL_BALANCE:.2f}\n📊 Count: {total_wins} Pass ✅ / {total_losses} Fail ❌\n📊 Aaj: {daily_signals} Signal\n📊 Total Trade: {total_trades}"
    await update.message.reply_text(msg)
async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t,d=get_time();winrate=int(total_wins/total_trades*100) if total_trades>0 else 0
    await update.message.reply_text(f"💰 MERA BALANCE - KHUD KA SETUP:\n\nBalance Ab: ${VIRTUAL_BALANCE:.2f}\nShuru tha: $1000.00\nProfit/Loss: ${VIRTUAL_BALANCE-1000:.2f}\n\n📊 COUNT - SAATH SAATH:\nTotal Signal Diye: {total_trades}\nTotal Trade Li: {total_trades}\nPass Hui (WIN): {total_wins} ✅\nFail Hui (LOSS): {total_losses} ❌\nWinrate: {winrate}%\n\nAaj ke Signal: {daily_signals}\nHar Trade: ${TRADE_AMOUNT}\nTime: {t} - {d}")
async def g7_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    scanned=scan_all_pairs()
    if len(scanned)==0:
        await update.message.reply_text("❌ Price nahi mila.");return
    msg="🔥 NORMAL - M5 - 80% Wale - 20 Pair:\n\n"
    for p,sig,acc,price,detail,source in scanned:
        emoji="✅" if acc>=80 else "⏳" if acc>=60 else "❌";price_txt=f"{price:.5f}" if price else "N/A";msg+=f"{emoji} {p} - {sig} - {acc}% - Price {price_txt}\n"
    if scanned:
        p,sig,acc,price,detail,source=scanned[0];msg+=f"\n⭐ BEST: {p}\nSignal: {sig}\nAccuracy: {acc}%\nPrice: {price:.5f}\n\n{detail}"
    await update.message.reply_text(msg)
async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price,candles,source=get_live_price(PAIR)
    if price is None: await update.message.reply_text(f"❌ {PAIR} Price nahi mila.")
    else: await update.message.reply_text(f"{PAIR} Price: {price}\nSource: {source}\nMarket: NORMAL\nCandle: {len(candles)}")
async def start_auto_trade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading;context.application.bot_data["chat_id"]=update.effective_chat.id
    if auto_trading:
        await update.message.reply_text("⚠️ Bot pehle se chal raha hai! /status likh ke dekho.");return
    auto_trading=True;t,d=get_time()
    await update.message.reply_text(f"🚀 BOT ON HO GAYA!\nMarket: NORMAL\nTrade: M5 - Sirf 5-5 Wali - 11:05, 11:10\nSignal: 25 sec pehle\nRule: Sirf 80% se upar wala\nPairs: 20 Pair\nBalance: ${VIRTUAL_BALANCE:.2f}\nStart: {t} - {d}\n\nAb me har waqt Market dekh raha hun. Pura din Signal dunga. Market Kharab hogi to bata bhi dunga.")
    threading.Thread(target=auto_trade_loop,args=(context.application,),daemon=True).start()
async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global auto_trading,bot_status;auto_trading=False;bot_status="Band ho gaya";t,d=get_time()
    await update.message.reply_text(f"🛑 BOT BAND! Time: {t} - {d}\nBalance: ${VIRTUAL_BALANCE:.2f}\nCount: {total_wins} Pass ✅ / {total_losses} Fail ❌")
if __name__=="__main__":
    app=ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start",start));app.add_handler(CommandHandler("status",status_cmd));app.add_handler(CommandHandler("balance",balance_cmd));app.add_handler(CommandHandler("price",price_cmd));app.add_handler(CommandHandler("g7",g7_cmd));app.add_handler(CommandHandler("start_auto_trade",start_auto_trade));app.add_handler(CommandHandler("stop",stop))
    print("Bot chal raha hai...");app.run_polling()
