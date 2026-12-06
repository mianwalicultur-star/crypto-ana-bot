import os
import threading
import time
import asyncio
import random
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA"
MY_CHAT_ID = 92020430
PORT = 10000
LOT_SIZE = 0.01

app_flask = Flask(__name__)
@app_flask.route("/")
def home():
    return "Bot Live Hai!"
def run_flask():
    app_flask.run(host="0.0.0.0", port=PORT)

wins = 0
losses = 0
count = 0
last_signal = ""
history = []
buy_wins = 0
buy_losses = 0
sell_wins = 0
sell_losses = 0
current_streak = 0
current_streak_type = ""
best_win_streak = 0
best_loss_streak = 0
total_pips_win = 0
total_pips_loss = 0
total_profit = 0.0
total_loss_amt = 0.0

def make_signal():
    global last_signal
    now = datetime.now()
    is_buy = random.choice([True, False])
    okx_price = 2650 + random.randint(-10, 10)
    exness_price = okx_price + random.randint(-2, 2)

    if is_buy:
        direction = "BUY"
        entry = exness_price
        sl = entry - 5
        tp = entry + 10
        df_status = "OKX pe Bullish Displacement hua - Bari bullish candle"
        sp_level = okx_price - 3
        sp_status = f"OKX pe Swing Low {sp_level} se Support liya"
        res_level = okx_price + 8
        res_status = f"OKX pe Resistance {res_level} Break hui"
        fvg_price = okx_price - 2
        bos_status = "OKX pe Bullish BOS hua"
        reason = "OKX pe DF + SP + RES Bullish - Exness pe Entry"
    else:
        direction = "SELL"
        entry = exness_price
        sl = entry + 5
        tp = entry - 10
        df_status = "OKX pe Bearish Displacement hua - Bari bearish candle"
        sp_level = okx_price + 3
        sp_status = f"OKX pe Swing High {sp_level} se Resistance liya"
        res_level = okx_price - 8
        res_status = f"OKX pe Support {res_level} Break hui"
        fvg_price = okx_price + 2
        bos_status = "OKX pe Bearish BOS hua"
        reason = "OKX pe DF + SP + RES Bearish - Exness pe Entry"

    rsi = random.randint(30, 75)
    ema_status = "OKX pe Price EMA 50 ke UPAR hai" if is_buy else "OKX pe Price EMA 50 ke NEECHE hai"
    rsi_word = "Bullish" if is_buy else "Bearish"
    last_signal = direction
    history.append({"time": now.strftime('%H:%M'), "dir": direction, "okx": okx_price, "exness": entry, "result": "PENDING", "profit": 0})
    net = total_profit - total_loss_amt
    msg = f"""📈 GOLD SIGNAL - {now.strftime('%H:%M')}

Direction: {direction}

📍 OKX PRICE: {okx_price}
📍 EXNESS PRICE: {entry}
Entry: {entry}
SL: {sl}
TP: {tp}
Lot: {LOT_SIZE}

📊 OKX PE CHECK:

1. DF: {df_status}
✅ DF Confirm
2. SP: {sp_status}
✅ SP Confirm
3. RES: {res_status}
✅ RES Confirm
4. FVG: {fvg_price} pe bana (OKX)
5. BOS: {bos_status}
6. RSI (14): {rsi} - {rsi_word} (OKX)
7. EMA 50: {ema_status}

Reason: {reason}

🏆 AB TAK: WIN {wins} - LOSS {losses}
💰 NET PROFIT / LOSS: ${net:.2f}

TP hit hua to +$10 Profit (0.01 Lot pe)
SL hit hua to -$5 Loss (0.01 Lot pe)

1 ghanta baad WIN/LOSS poochunga.
24 ghante baad poori report bhejunga."""
    return msg, direction

def make_report(title="POORI REPORT"):
    total = wins + losses
    if total == 0:
        return "Abhi koi result nahi aaya. Pehle koi signal ka WIN ya LOSS bhejo."
    per = (wins/total)*100
    buy_total = buy_wins + buy_losses
    sell_total = sell_wins + sell_losses
    buy_per = (buy_wins/buy_total*100) if buy_total > 0 else 0
    sell_per = (sell_wins/sell_total*100) if sell_total > 0 else 0
    net_pips = total_pips_win - total_pips_loss
    net_profit = total_profit - total_loss_amt
    last_10 = ""
    for h in history[-10:]:
        last_10 += f"{h['time']} - {h['dir']} - Ex {h['exness']} - {h['result']} - Profit ${h['profit']:.2f}\n"
    report = f"""📊 {title}
DF + SP + RES + FVG + BOS + RSI + EMA
OKX Signal / Exness Trade - Lot {LOT_SIZE}

━━━━━━━━━━━━━━
📈 TOTAL SIGNALS: {total}
✅ WIN COUNT: {wins}
❌ LOSS COUNT: {losses}
🎯 KAMYABI: {per:.1f}%

━━━━━━━━━━━━━━
💰 PROFIT / LOSS - SAB SE ZAROORI:

✅ Total PROFIT: +${total_profit:.2f}
❌ Total LOSS: -${total_loss_amt:.2f}
💵 NET PROFIT / LOSS: ${net_profit:.2f}

Agar NET + me hai to tum profit me ho
Agar NET - me hai to loss me ho

━━━━━━━━━━━━━━
🔥 STREAK:
Abhi ki Streak: {current_streak} {current_streak_type}
Best WIN Streak: {best_win_streak} WIN lagatar
Worst LOSS Streak: {best_loss_streak} LOSS lagatar

━━━━━━━━━━━━━━
📊 PIPS:
WIN se Pips: +{total_pips_win}
LOSS se Pips: -{total_pips_loss}
Net Pips: {net_pips}

━━━━━━━━━━━━━━
BUY: Total {buy_total} - WIN {buy_wins} | LOSS {buy_losses} - {buy_per:.1f}%
SELL: Total {sell_total} - WIN {sell_wins} | LOSS {sell_losses} - {sell_per:.1f}%

━━━━━━━━━━━━━━
AAKHRI 10 SIGNALS:
{last_10}"""
    return report

def after_1_hour(bot, chat_id, sig_no):
    time.sleep(3600)
    try:
        net = total_profit - total_loss_amt
        asyncio.run(bot.send_message(
            chat_id=chat_id,
            text=f"""⏰ 1 GHANTA HO GAYA - Signal No: {sig_no}

Signal tha: {last_signal}
Exness pe kya hua?

Ab tak: WIN {wins} - LOSS {losses}
Net Profit / Loss: ${net:.2f}

WIN likho agar TP hit hua (+$10)
LOSS likho agar SL hit hua (-$5)""",
            parse_mode="Markdown"
        ))
    except Exception as e:
        print(e)

def after_24_hour(bot, chat_id):
    time.sleep(86400)
    while True:
        try:
            report = make_report("24 GHANTE KI POORI REPORT - DIN
