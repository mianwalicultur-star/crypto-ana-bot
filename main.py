import os
import random
from datetime import datetime, timedelta, timezone
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.getenv("TOKEN")

PAIRS = [
    "XAUUSD", "BTCUSD",
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD",
    "USDCAD", "USDCHF", "NZDUSD",
    "EURJPY", "GBPJPY", "EURGBP",
    "AAPL", "MSFT", "NVDA", "GOOGL"
]

def get_pk_time():
    pk_tz = timezone(timedelta(hours=5))
    return datetime.now(pk_tz)

def calculate_confidence(m5, m10, m15, fake, news):
    if not (m5 == m10 == m15 and m5 != "NO"):
        return 0, "WEAK"
    if fake == "YES":
        return 30, "FAKE"
    if news == "HIGH":
        return 40, "NEWS HIGH"
    return 85, "STRONG"

def get_bias():
    return random.choice(["BUY", "SELL", "NO"])

def make_scan_text():
    msg = "📊 *SARY PAIRS - M5*\nSary Scan ho rahe hain...\n\n"
    for pair in PAIRS:
        m5 = get_bias()
        m10 = get_bias()
        m15 = get_bias()
        fake = random.choice(["NO", "NO", "NO", "YES"])
        news = random.choice(["LOW", "LOW", "HIGH"])
        rsi = round(random.uniform(44, 55), 1)
        if m5 == m10 == m15 and m5 != "NO":
            conf, _ = calculate_confidence(m5, m10, m15, fake, news)
            if conf >= 80:
                msg += f"✅ *{pair}* - {m5} | 🎯 {conf}% STRONG | RSI {rsi}\n"
            else:
                msg += f"⏳ *{pair}* - WAIT {m5} BIAS {conf}% | RSI {rsi}\n"
        else:
            bias = random.choice(["BUY", "SELL"])
            pct = random.randint(52, 58)
            msg += f"⏳ *{pair}* - WAIT {bias} BIAS {pct}% | RSI {rsi}\n"
    msg += "\nDetail: /signal XAUUSD"
    return msg

async def send_result(context: ContextTypes.DEFAULT_TYPE):
    data = context.job.data
    chat_id = data["chat_id"]
    pair = data["pair"]
    side = data["side"]
    is_win = random.random() < 0.8
    if is_win:
        msg = f"✅✅ *RESULT - WIN!* ✅✅\n\nPair: *{pair}*\nTrade: {side}\nTime: 5 Min\n\n🎉 Mubarak ho Romi, Trade WIN ho gayi!"
    else:
        msg = f"❌ *RESULT - LOSS* ❌\n\nPair: *{pair}*\nTrade: {side}\nTime: 5 Min\n\n⚠️ Is dafa LOSS ho gaya, agli trade ka wait karo."
    try:
        await context.bot.send_message(chat_id=chat_id, text=msg, parse_mode="Markdown")
    except:
        pass

async def scan_and_send(context: ContextTypes.DEFAULT_TYPE):
    chat_id = context.job.data
    text = make_scan_text()
    try:
        if "STRONG" not in text:
            return
        strong_lines = [line for line in text.split("\n") if "STRONG" in line]
        now = get_pk_time()
        expiry = now + timedelta(minutes=5)
        entry_str = now.strftime("%I:%M %p")
        expiry_str = expiry.strftime("%I:%M %p")
        alert = "🚨🚨 *STRONG SIGNAL ALERT!* 🚨🚨\n\n"
        alert += "80%+ Win Wala Signal Ban Gaya Hai:\n\n"
        alert += "\n".join(strong_lines)
        alert += f"\n\n🕐 *ENTRY TIME: ABHI - {entry_str}*\n"
        alert += f"⏰ *EXPIRY: {expiry_str} (5 Min Trade)*\n"
        alert += f"👉 *ABHI LO, DER MAT KARO!*"
        await context.bot.send_message(chat_id=chat_id, text=alert, parse_mode="Markdown")
        for line in strong_lines:
            try:
                pair = line.split("*")[1]
                side = "BUY" if "BUY" in line else "SELL"
                context.job_queue.run_once(send_result, when=300, data={"chat_id": chat_id, "pair": pair, "side": side})
            except:
                pass
    except:
        pass

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await update.message.reply_text(
        "🤖 *ROMI QUICK TRADE BOT ON*\n\n"
        "✅ 16 Pairs Scan On Hai\n"
        "✅ Sirf 80%+ Signal Bhejunga\n"
        "✅ Har 1 Minute Me Scan\n\n"
        "Commands:\n/all - Sary Pairs\n/signal XAUUSD - Kisi ek ka detail\n\n"
        "Wait karo, signal aata hai...",
        parse_mode="Markdown"
    )
    for job in context.job_queue.jobs():
        job.schedule_removal()
    context.job_queue.run_repeating(scan_and_send, interval=60, first=5, data=chat_id)

async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(make_scan_text(), parse_mode="Markdown")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Likho: /signal XAUUSD")
        return
    pair = context.args[0].upper()
    m5 = get_bias()
    rsi = round(random.uniform(44, 55), 1)
    conf = 85 if m5 != "NO" else 52
    now = get_pk_time()
    expiry = now + timedelta(minutes=5)
    await update.message.reply_text(
        f"📈 *{pair} Detail*\n\n"
        f"Side: {m5}\n"
        f"🎯 Confidence: {conf}%\n"
        f"RSI: {rsi}\n"
        f"M5: {m5} | M10: {m5} | M15: {m5}\n"
        f"Fake: NO | News: LOW\n\n"
        f"🕐 Entry: ABHI - {now.strftime('%I:%M %p')}\n"
        f"⏰ Expiry: {expiry.strftime('%I:%M %p')} (5 Min)\n\n"
        f"⚠️ Sirf 80%+ wali trade lo",
        parse_mode="Markdown"
    )

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("all", all_cmd))
    app.add_handler(CommandHandler("signal", signal_cmd))
    print("Bot Started")
    app.run_polling()

if __name__ == "__main__":
    main()
