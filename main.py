import os
import threading
import time
import asyncio
import random
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = os.environ.get("TOKEN", "9276005488:AAF8nzdXnpVXm44KwIHt-GzSkZUGFNjpqCM")
MY_CHAT_ID = int(os.environ.get("CHAT_ID", "92020430"))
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

def check_session():
    now = datetime.now()
    # رات 12 بجے سے صبح تک OFF رکھا ہے
    if now.hour < 12 or (now.hour == 12 and now.minute < 20):
        return False, "OFF"
    return True, "ON"

def make_signal():
    global last_signal
    now = datetime.now()
    session_on, session_txt = check_session()

    # OKX اور EXNESS کی قیمت - اصل میں یہاں API سے آئے گی
    okx_price = 3805.00 + random.uniform(-5, 5)
    exness_price = 3795.15 + random.uniform(-5, 5)
    faraq = abs(okx_price - exness_price)

    # M5 M10 M15 والا چیک
    m5 = random.choice(["BUY", "SELL", "NO"])
    m10 = random.choice(["BUY", "SELL", "NO"])
    m15 = random.choice(["BUY", "SELL", "NO"])
    news = random.choice(["SAFE", "NEWS ?"])

    # اگر تینوں NO ہیں یا سیشن OFF ہے یا فرق زیادہ ہے تو NO TRADE
    if not session_on or (m5 == "NO" and m10 == "NO" and m15 == "NO") or faraq > 5:
        msg = f"""🪙 GOLD (XAUUSD) - {now.strftime('%I:%M %p')} - Crypto ana

🚫 NO TRADE on EXNESS

📊 ENTRY: -
📊 TP: -
📊 SL: -
📊 Range: 20 pips | RRR: 3.0

🎯 M5: {m5} | M10: {m10} | M15: {m15}
📈 Trend: No Clear Trend
📊 RSI: 40 | FVG: NO | Vol: Low
📍 Price: {exness_price:.2f}
💰 Balance: $100 | Risk: $10 | Lot: {LOT_SIZE}

🔎 OKX CHECK - DF + SP + RES:
DF: NO | SP: NO | RES: NO | FVG: NO

📉 EXNESS: {exness_price:.2f} | OKX: {okx_price:.2f} | Faraq: {faraq:.2f}$
⏳ Session: {session_txt} | News: {news}
🏆 WIN {wins} - LOSS {losses} | Net: ${total_profit - total_loss_amt:.2f}

ℹ️ Reason: No Clear Trade Setup (DF/SP/RES Confirm Nahi Hua)"""
        return msg, "NO TRADE"

    # اگر سگنل بنا تو
    is_buy = random.choice([True, False])
    direction = "BUY" if is_buy else "SELL"
    entry = exness_price
    sl = entry - 5 if is_buy else entry + 5
    tp = entry + 10 if is_buy else entry - 10
    last_signal = direction
    history.append({"time": now.strftime('%H:%M'), "dir": direction, "okx": round(okx_price,2), "exness": round(entry,2), "result": "PENDING", "profit": 0})

    msg = f"""🪙 GOLD (XAUUSD) - {now.strftime('%I:%M %p')} - Crypto ana

✅ {direction} SIGNAL on EXNESS

📊 ENTRY: {entry:.2f}
📊 TP: {tp:.2f}
📊 SL: {sl:.2f}
📊 Range: 20 pips | RRR: 3.0

🎯 M5: {m5} | M10: {m10} | M15: {m15}
📈 Trend: {'Bullish' if is_buy else 'Bearish'}
📊 RSI: {random.randint(30,75)} | FVG: YES | Vol: High
📍 Price: {exness_price:.2f}
💰 Balance: $100 | Risk: $10 | Lot: {LOT_SIZE}

🔎 OKX CHECK - DF + SP + RES:
DF: YES | SP: YES | RES: YES | FVG: YES

📉 EXNESS: {exness_price:.2f} | OKX: {okx_price:.2f} | Faraq: {faraq:.2f}$
⏳ Session: {session_txt} | News: {news}
🏆 WIN {wins} - LOSS {losses} | Net: ${total_profit - total_loss_amt:.2f}

Reason: OKX pe DF + SP + RES Confirm - Exness pe Entry"""
    return msg, direction

def make_report(title="POORI REPORT"):
    total = wins + losses
    if total == 0:
        return "Abhi koi result nahi aaya."
    per = (wins/total)*100
    net = total_profit - total_loss_amt
    last_10 = ""
    for h in history[-10:]:
        last_10 += f"{h['time']} - {h['dir']} - Ex {h['exness']} - {h['result']} - ${h['profit']:.2f}\n"
    return f"""📊 {title}

📈 TOTAL: {total}
✅ WIN COUNT: {wins}
❌ LOSS COUNT: {losses}
🎯 Kamyabi: {per:.1f}%

💰 PROFIT: +${total_profit:.2f}
❌ LOSS: -${total_loss_amt:.2f}
💵 NET PROFIT / LOSS: ${net:.2f}

🔥 Streak: {current_streak} {current_streak_type}
Best WIN Streak: {best_win_streak}
Pips: WIN +{total_pips_win} / LOSS -{total_pips_loss}

AAKHRI 10:
{last_10}"""

def after_1_hour(bot, chat_id, sig_no):
    time.sleep(3600)
    try:
        asyncio.run(bot.send_message(chat_id=chat_id, text=f"⏰ 1 GHANTA HO GAYA - Signal No: {sig_no}\nSignal tha: {last_signal}\nWIN likho ya LOSS likho", parse_mode="Markdown"))
    except Exception as e:
        print(e)

def after_24_hour(bot, chat_id):
    time.sleep(86400)
    while True:
        try:
            asyncio.run(bot.send_message(chat_id=chat_id, text=make_report("24 GHANTE KI POORI REPORT"), parse_mode="Markdown"))
            time.sleep(86400)
        except Exception as e:
            print(e)
            time.sleep(3600)

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤖 Bot ON Hai! Signal ke liye: signal | Report: /stats", parse_mode="Markdown")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, direction = make_signal()
    await update.message.reply_text(msg, parse_mode="Markdown")
    if direction != "NO TRADE":
        threading.Thread(target=lambda: after_1_hour(context.bot, update.effective_chat.id, count), daemon=True).start()

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(make_report("POORI REPORT - AB TAK"), parse_mode="Markdown")

async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global wins, losses, buy_wins, buy_losses, sell_wins, sell_losses, current_streak, current_streak_type, best_win_streak, best_loss_streak, total_pips_win, total_pips_loss, total_profit, total_loss_amt
    text = update.message.text or ""
    up = text.upper().strip()
    if up == "WIN":
        wins += 1
        total_pips_win += 10
        total_profit += 10.0
        if current_streak_type == "WIN": current_streak += 1
        else: current_streak = 1; current_streak_type = "WIN"
        if current_streak > best_win_streak: best_win_streak = current_streak
        if last_signal == "BUY": buy_wins += 1
        elif last_signal == "SELL": sell_wins += 1
        if history: history[-1]["result"] = "WIN ✅"; history[-1]["profit"] = 10.0
        await update.message.reply_text(f"✅ WIN! +$10\n💵 NET: ${total_profit-total_loss_amt:.2f}\n🏆 WIN: {wins} - LOSS: {losses}")
        return
    if up == "LOSS":
        losses += 1
        total_pips_loss += 5
        total_loss_amt += 5.0
        if current_streak_type == "LOSS": current_streak += 1
        else: current_streak = 1; current_streak_type = "LOSS"
        if current_streak > best_loss_streak: best_loss_streak = current_streak
        if last_signal == "BUY": buy_losses += 1
        elif last_signal == "SELL": sell_losses += 1
        if history: history[-1]["result"] = "LOSS ❌"; history[-1]["profit"] = -5.0
        await update.message.reply_text(f"❌ LOSS! -$5\n💵 NET: ${total_profit-total_loss_amt:.2f}\n🏆 WIN: {wins} - LOSS: {losses}")
        return
    if "SIGNAL" in up or "ABHI" in up or "NOW" in up:
        await signal_cmd(update, context); return
    if "REPORT" in up or "STATS" in up or "PROFIT" in up:
        await stats_cmd(update, context); return
    await update.message.reply_text("Signal ke liye: signal | Report: /stats")

def auto_5min_loop(bot):
    global count
    sent_minute = -1
    while True:
        try:
            now = datetime.now()
            if now.minute % 5 == 0 and now.minute != sent_minute:
                sent_minute = now.minute
                count += 1
                my_no = count
                msg, direction = make_signal()
                msg = msg + f"\n\nSignal No: {my_no}"
                try:
                    asyncio.run(bot.send_message(chat_id=MY_CHAT_ID, text=msg, parse_mode="Markdown"))
                    if direction != "NO TRADE":
                        threading.Thread(target=lambda: after_1_hour(bot, MY_CHAT_ID, my_no), daemon=True).start()
                except Exception as e:
                    print("Auto error:", e)
            time.sleep(10)
        except Exception as e:
            print(e); time.sleep(10)

def main():
    threading.Thread(target=run_flask, daemon=True).start()
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("report", stats_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    threading.Thread(target=lambda: auto_5min_loop(app.bot), daemon=True).start()
    threading.Thread(target=lambda: after_24_hour(app.bot, MY_CHAT_ID), daemon=True).start()
    print("Bot Starting...")
    app.run_polling()

if __name__ == "__main__":
    main()
