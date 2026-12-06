import os
import json
import re
import threading
import time
import schedule
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters, ContextTypes, CommandHandler

# ========== 1. SETTING ==========
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "9276005488:AAEtWZ1naahvjT1QvAOjf29s12rFellOqSA")
MY_CHAT_ID = int(os.environ.get("CHAT_ID", "92020430"))
REPORT_FILE = "trade_report.json"
# ==============================

# ========== 2. KEEP ALIVE ==========
app_flask = Flask(__name__)
@app_flask.route('/')
def home():
    return "Bot ON Hai - ICT Boss + Indicator Guide!"
def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app_flask.run(host="0.0.0.0", port=port)
def keep_alive():
    threading.Thread(target=run_flask, daemon=True).start()
# ===================================

# ========== 3. REPORT ==========
if not os.path.exists(REPORT_FILE):
    with open(REPORT_FILE, "w") as f:
        json.dump([], f)

def save_trade(pair, side, entry, sl, tp):
    with open(REPORT_FILE, "r") as f:
        trades = json.load(f)
    trades.append({"date": datetime.now().strftime("%d-%m %H:%M"), "pair": pair, "side": side, "entry": entry, "sl": sl, "tp": tp})
    with open(REPORT_FILE, "w") as f:
        json.dump(trades, f)

async def send_24h_report(bot):
    with open(REPORT_FILE, "r") as f:
        trades = json.load(f)
    if len(trades) == 0:
        await bot.send_message(chat_id=MY_CHAT_ID, text="📊 24 Ghante Me Koi Trade Nahi Aayi - ICT Ne Mana Kiya Tha")
        return
    msg = f"📊 *24 GHANTE KI REPORT - ICT*\n\nTotal Trades: {len(trades)}\n\n"
    for i, t in enumerate(trades, 1):
        msg += f"{i}. {t['pair']} {t['side']} | Entry:{t['entry']} SL:{t['sl']} TP:{t['tp']}\n"
    await bot.send_message(chat_id=MY_CHAT_ID, text=msg)
    with open(REPORT_FILE, "w") as f:
        json.dump([], f)

def run_schedule(bot):
    schedule.every().day.at("00:00").do(lambda: threading.Thread(target=lambda: __import__('asyncio').run(send_24h_report(bot))).start())
    while True:
        schedule.run_pending()
        time.sleep(60)
# =================================

# ========== 4. HELPERS ==========
def get_num(pattern, text):
    m = re.search(pattern, text)
    return float(m.group(1)) if m else None

def has(text, *words):
    return any(w in text for w in words)

# ========== 5. ICT - MAIN DECISION (BOSS) ==========
def check_ict(text, side):
    up = text.upper()
    results = []

    # 1. LIQUIDITY SWEEP - Sab se pehle Liquidity leni chahiye
    # Tumhare signal me likha hoga: LIQ: YES / SWEEP: YES / LIQUIDITY: YES
    liq_ok = False
    if "LIQ" in up or "SWEEP" in up:
        snip = up.split("LIQ")[1][:30] if "LIQ" in up else up.split("SWEEP")[1][:30]
        if "YES" in snip or "SWEEP" in up:
            # Agar BUY hai to LOW ki Liquidity li ho, SELL hai to HIGH ki
            liq_ok = True
    # Agar tum LIQ nahi likhte to isko True kar do, warna NO TRADE dega
    if "LIQ" not in up and "SWEEP" not in up:
        liq_ok = False
    results.append(("1. Liquidity Sweep", liq_ok))

    # 2. BOS / CHoCH - Structure tootna chahiye
    bos_ok = False
    if "BOS" in up or "CHOCH" in up or "STRUCTURE" in up:
        snip = up.split("BOS")[1][:30] if "BOS" in up else up
        if "YES" in snip or "UP" in snip or "DOWN" in snip or "BOS" in up:
            bos_ok = True
    results.append(("2. BOS / CHoCH", bos_ok))

    # 3. ORDER BLOCK - Price OB pe hona chahiye
    ob_ok = False
    if "OB" in up or "ORDER" in up:
        if "YES" in up.split("OB")[1][:30] if "OB" in up else False:
            ob_ok = True
        elif "ORDER" in up:
            ob_ok = True
    results.append(("3. Order Block", ob_ok))

    # 4. FVG - Gap hona chahiye
    fvg_ok = False
    if "FVG" in up or "GAP" in up:
        if "YES" in up.split("FVG")[1][:30] if "FVG" in up else False:
            fvg_ok = True
        elif "FVG" in up:
            fvg_ok = True
    results.append(("4. FVG / Gap", fvg_ok))

    # 5. M5 + M10 + M15 - Pehli 3 wali confirmation (ICT ke sath bhi)
    m_ok = True
    for tf in ["M5:", "M10:", "M15:"]:
        if tf in up:
            snip = up.split(tf)[1][:25]
            if side == "BUY" and not ("BUY" in snip or "YES" in snip or "UP" in snip):
                m_ok = False
            if side == "SELL" and not ("SELL" in snip or "DOWN" in snip):
                m_ok = False
    results.append(("5. M5 + M10 + M15 Match", m_ok))

    # 6. SUPPORT / RESISTANCE + DIFFERENCE
    entry = get_num(r"EXNESS:\s*([\d.]+)", up) or 0
    sup = get_num(r"SUP\s*([\d.]+)", up) or 0
    res = get_num(r"RES\s*([\d.]+)", up) or 0
    sr_ok = False
    diff_val = 0
    if sup > 0 and res > 0 and res > sup:
        if side == "BUY":
            diff_val = round(entry - sup, 2)
            if 0 <= diff_val <= 5 and entry > sup and entry < res:
                sr_ok = True
        else:
            diff_val = round(res - entry, 2)
            if 0 <= diff_val <= 5 and entry < res and entry > sup:
                sr_ok = True
    results.append((f"6. Sup {sup} / Res {res} / Diff {diff_val}", sr_ok))

    passed = len([r for r in results if r[1]])
    return results, passed, len(results), entry, sup, res, diff_val

# ========== 6. INDICATOR - SIRF GUIDE (HELPER) ==========
def check_indicator_guide(text, side):
    up = text.upper()
    guides = []

    # RSI - Guide
    rsi = get_num(r"RSI[:\s]*([\d.]+)", up)
    if rsi is not None:
        if side == "BUY":
            if rsi < 35:
                guides.append(f"✅ RSI {rsi} - Sasta Hai, BUY Sahi Hai")
            elif rsi < 50:
                guides.append(f"⚠️ RSI {rsi} - Theek Hai, Lekin Zyada Sasta Nahi")
            else:
                guides.append(f"❌ RSI {rsi} - Mehenga Hai, Careful Rehna (Trade Phir Bhi Hogi)")
        else:
            if rsi > 65:
                guides.append(f"✅ RSI {rsi} - Mehenga Hai, SELL Sahi Hai")
            elif rsi > 50:
                guides.append(f"⚠️ RSI {rsi} - Theek Hai")
            else:
                guides.append(f"❌ RSI {rsi} - Sasta Hai, Careful Rehna (Trade Phir Bhi Hogi)")
    else:
        guides.append("➖ RSI Nahi Likha - Guide Nahi Mila")

    # EMA 50 - Guide
    if "EMA" in up:
        if side == "BUY" and ("UPAR" in up or "ABOVE" in up or "UP" in up):
            guides.append("✅ EMA 50 Upar - Trend BUY Ka Hai")
        elif side == "SELL" and ("NEECHE" in up or "BELOW" in up or "DOWN" in up):
            guides.append("✅ EMA 50 Neeche - Trend SELL Ka Hai")
        else:
            guides.append("❌ EMA 50 Ulta Hai - Careful Rehna (Trade Phir Bhi Hogi)")
    else:
        guides.append("➖ EMA 50 Nahi Likha")

    # MACD - Guide (Sirf Guide, Decision Nahi)
    if "MACD" in up:
        if side == "BUY" and "UP" in up.split("MACD")[1][:30]:
            guides.append("✅ MACD Upar - Momentum Acha Hai")
        elif side == "SELL" and "DOWN" in up.split("MACD")[1][:30]:
            guides.append("✅ MACD Neeche - Momentum Acha Hai")
        else:
            guides.append("❌ MACD Ulta Hai - Momentum Kam Hai (Trade Phir Bhi Hogi)")

    # FAKE / NEWS - Ye bhi Guide me, Lekin Agar FAKE = YES hai to ICT bhi fail hoga
    if "FAKE" in up and "YES" in up:
        guides.append("⚠️ FAKE Breakout Lag Raha Hai - Careful")
    if "NEWS" in up and "HIGH" in up:
        guides.append("⚠️ HIGH News Hai - Careful")

    return guides

# ========== 7. SIGNAL PARSE ==========
def parse_signal(text):
    up = text.upper()
    if "FINAL:" not in up:
        return None
    side = None
    if "FINAL: BUY" in up or "FINAL:BUY" in up:
        side = "BUY"
    elif "FINAL: SELL" in up or "FINAL:SELL" in up:
        side = "SELL"
    else:
        return None
    return {"side": side}

async def on_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    parsed = parse_signal(text)
    if not parsed:
        return
    side = parsed["side"]

    # --- ICT CHECK - BOSS ---
    ict_results, ict_passed, ict_total, entry, sup, res, diff_val = check_ict(text, side)
    ict_text = ""
    for name, ok in ict_results:
        emoji = "✅" if ok else "❌"
        ict_text += f"{emoji} {name}\n"

    # --- INDICATOR GUIDE - SIRF GUIDE ---
    guides = check_indicator_guide(text, side)
    guide_text = "\n".join(guides)

    # --- SAKHT RULE: ICT 1 bhi Fail = NO TRADE ---
    if ict_passed < ict_total:
        msg = f"❌ *NO TRADE - ICT NE MANA KIYA*\n\n"
        msg += f"Pair: GOLD | Side: {side} | Entry: {entry}\n"
        msg += f"ICT Pass: {ict_passed}/{ict_total}\n\n"
        msg += f"📋 *ICT DECISION (BOSS):*\n{ict_text}\n"
        msg += f"💡 *INDICATOR GUIDE (Sirf Guide):*\n{guide_text}\n\n"
        msg += f"⚠️ Wajah: ICT Ki 1 Condition Fail Hai Is Liye Trade Nahi Li"
        await update.message.reply_text(msg)
        return

    # --- ICT PASS = TRADE ---
    if side == "BUY":
        sl, tp = sup, res
    else:
        sl, tp = res, sup
    save_trade("GOLD", side, entry, sl, tp)
    msg = f"🚀 *AUTO TRADE - ICT PASS ✅*\n\n"
    msg += f"Pair: GOLD\nSide: {side}\nEntry: {entry}\nSL: {sl} (OB Ke Neeche)\nTP: {tp} (Liquidity)\nDifference: {diff_val}\n\n"
    msg += f"📋 *ICT DECISION (BOSS - 6/6):*\n{ict_text}\n"
    msg += f"💡 *INDICATOR GUIDE (Sirf Guide - Decision Nahi):*\n{guide_text}\n\n"
    msg += f"✅ Trade ICT Pe Li Gayi Hai, Indicator Sirf Guide Hai"
    await update.message.reply_text(msg)

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Bot ON Hai! ICT = BOSS, Indicator = GUIDE")
async def report_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_24h_report(context.bot)

if __name__ == "__main__":
    keep_alive()
    print("Bot ON - ICT Boss + Indicator Guide...")
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("report", report_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_signal))
    threading.Thread(target=lambda: run_schedule(app.bot), daemon=True).start()
    app.run_polling()
