import os
import logging
import requests
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

TELEGRAM_TOKEN = os.getenv("API_BOT")
OT_API_KEY = os.getenv("OTCHARTS_API_KEY")
# نئے 2 Variable - Login کے لیے
OT_EMAIL = os.getenv("OTCHARTS_EMAIL")
OT_PASSWORD = os.getenv("OTCHARTS_PASSWORD")

OTCHARTS_LINK = "https://otcharts.com/v1/candles"

ALL_PAIRS = [
    "EURUSD_OTC", "GBPUSD_OTC", "USDJPY_OTC", "AUDUSD_OTC",
    "USDCAD_OTC", "EURGBP_OTC", "GBPJPY_OTC", "EURJPY_OTC",
    "AUDJPY_OTC", "AUDCAD_OTC", "AUDCHF_OTC", "AUDNZD_OTC",
    "CADJPY_OTC", "CHFJPY_OTC", "EURCHF_OTC", "EURCAD_OTC",
    "EURNZD_OTC", "EURAUD_OTC", "GBPCAD_OTC", "GBPCHF_OTC",
    "GBPAUD_OTC", "GBPNZD_OTC", "NZDUSD_OTC", "NZDJPY_OTC",
    "NZDCAD_OTC", "NZDCHF_OTC", "USDCHF_OTC", "USDMXN_OTC",
    "USDTRY_OTC", "USDZAR_OTC", "USDBRL_OTC", "USDRUB_OTC",
    "BTCUSD_OTC", "ETHUSD_OTC", "LTCUSD_OTC", "XRPUSD_OTC",
    "DOGEUSD_OTC", "SOLUSD_OTC", "ADAUSD_OTC", "BNBUSD_OTC",
    "EURTRY_OTC", "GOLD_OTC", "SILVER_OTC",
    "US30_OTC", "US100_OTC", "SPX500_OTC", "UK100_OTC"
]

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is Running!"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = threading.Thread(target=run_flask)
    t.start()

# ===== 1. PEHLE API SE TRY KARO =====
def get_data_api(pair, tf=300, limit=100):
    base = pair.upper().replace("_OTC", "").replace("-OTC", "").replace("_otc", "").strip()
    headers = {"Authorization": f"Bearer {OT_API_KEY}"}
    tries = [
        ("quotex", f"{base}_otc"),
        ("otc", f"{base}_otc"),
        ("quotex", base),
        ("otc", base),
    ]
    for venue, symbol in tries:
        try:
            params = {"venue": venue, "symbol": symbol, "tf": tf, "limit": limit}
            r = requests.get(OTCHARTS_LINK, headers=headers, params=params, timeout=15)
            print(f"API Trying venue={venue} symbol={symbol} -> {r.status_code}")
            data = r.json()
            candles = []
            if isinstance(data, list):
                candles = data
            elif isinstance(data, dict):
                candles = data.get("candles", data.get("data", []))
            if candles:
                print(f"API SE MIL GAYA! venue={venue} symbol={symbol}")
                return candles
        except Exception as e:
            print(f"API Try {venue} {symbol} Error: {e}")
            continue
    return []

# ===== 2. AGAR API SE NA MILE TO LOGIN SE TRY KARO =====
def get_data_login(pair, tf=300, limit=100):
    try:
        if not OT_EMAIL or not OT_PASSWORD:
            print("Login wale Variable nahi hain - OTCHARTS_EMAIL / OTCHARTS_PASSWORD check karo")
            return []
        print(f"API se nahi mila, ab Login se try kar raha hun: {pair}")
        session = requests.Session()
        session.headers.update({"User-Agent": "Mozilla/5.0"})
        # Login karo
        login_urls = [
            "https://otcharts.com/login",
            "https://otcharts.com/api/login",
            "https://otcharts.com/auth/login",
        ]
        logged_in = False
        for login_url in login_urls:
            try:
                r = session.post(login_url, data={"email": OT_EMAIL, "password": OT_PASSWORD}, timeout=15, allow_redirects=True)
                print(f"Login try {login_url} -> {r.status_code}")
                if r.status_code in [200, 302]:
                    logged_in = True
                    break
            except Exception as e:
                print(f"Login {login_url} Error: {e}")
                continue
        if not logged_in:
            print("Login nahi hua")
            return []
        # Login ke baad wahi candles wala link cookies ke sath mangoo
        base = pair.upper().replace("_OTC", "").replace("-OTC", "").replace("_otc", "").strip()
        for venue, symbol in [("quotex", f"{base}_otc"), ("otc", f"{base}_otc"), ("quotex", base), ("otc", base)]:
            try:
                params = {"venue": venue, "symbol": symbol, "tf": tf, "limit": limit}
                r = session.get(OTCHARTS_LINK, params=params, timeout=15)
                print(f"Login ke baad Trying venue={venue} symbol={symbol} -> {r.status_code} : {r.text[:400]}")
                data = r.json()
                candles = []
                if isinstance(data, list):
                    candles = data
                elif isinstance(data, dict):
                    candles = data.get("candles", data.get("data", []))
                if candles:
                    print(f"LOGIN SE MIL GAYA! venue={venue} symbol={symbol}")
                    return candles
            except Exception as e:
                print(f"Login Try {venue} {symbol} Error: {e}")
                continue
        return []
    except Exception as e:
        print(f"Login Function Error: {e}")
        return []

# ===== 3. DONO KO JODO - PEHLE API, PHIR LOGIN =====
def get_data(pair, tf=300, limit=100):
    candles = get_data_api(pair, tf, limit)
    if candles:
        return candles
    print("API se nahi mila, ab Login se dekh raha hun...")
    candles = get_data_login(pair, tf, limit)
    return candles

def get_price(pair):
    candles = get_data(pair, 60, 2)
    if candles:
        last = candles[-1]
        price = last.get("close") or last.get("c") or last.get("price") or last.get("closePrice")
        return price
    return None

def check_signal(candles):
    closes = []
    for c in candles:
        v = c.get("close") or c.get("c") or c.get("price") or c.get("closePrice")
        if v:
            closes.append(float(v))
    if len(closes) < 20:
        return None, 0
    gains = 0
    losses = 0
    for i in range(1, 15):
        diff = closes[-i] - closes[-i-1]
        if diff > 0:
            gains += diff
        else:
            losses += abs(diff)
    avg_gain = gains / 14
    avg_loss = losses / 14
    if avg_loss == 0:
        rsi = 100
    else:
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
    last_close = closes[-1]
    prev_close = closes[-2]
    if rsi < 30 and last_close > prev_close:
        return "BUY", rsi
    if rsi > 70 and last_close < prev_close:
        return "SELL", rsi
    return None, rsi

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "OTC Signal Bot tayar hai!\n\n"
    msg += "Price ke liye:\n/price EURUSD_OTC\n\n"
    msg += "Signal ke liye:\n/signal EURUSD_OTC\n\n"
    msg += "List ke liye:\n/otc\n\n"
    msg += "Sab Pairs ke liye:\n/allprice\n/allsignal\n\n"
    msg += "Aap sirf EURUSD_OTC bhi likh sakte ho."
    await update.message.reply_text(msg)

async def otc_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = "OTC Pairs:\n\n"
    for p in ALL_PAIRS:
        msg += p + "\n"
    msg += "\nIstamal:\n/price EURUSD_OTC\n/signal EURUSD_OTC"
    await update.message.reply_text(msg)

async def price_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        parts = update.message.text.split()
        pair = "EURUSD_OTC"
        if len(parts) >= 2 and "_OTC" in parts[1].upper():
            pair = parts[1].upper()
        elif len(parts) >= 2:
            pair = parts[1].upper() + "_OTC"
        await update.message.reply_text(f"{pair} ka live price le raha hun...")
        price = get_price(pair)
        if price:
            msg = f"{pair}\n\nLive Price: {price}\nSource: OTCharts Live"
            await update.message.reply_text(msg)
        else:
            await update.message.reply_text(f"{pair} nahi mila. API aur Login dono se try kiya.")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        parts = update.message.text.split()
        pair = "EURUSD_OTC"
        if len(parts) >= 2 and "_OTC" in parts[1].upper():
            pair = parts[1].upper()
        elif len(parts) >= 2:
            pair = parts[1].upper() + "_OTC"
        await update.message.reply_text(f"{pair} ka 5 minute wala signal check ho raha hai...")
        candles = get_data(pair, 300, 100)
        sig, rsi = check_signal(candles)
        price = get_price(pair)
        if sig:
            msg = f"{pair}\n\nPrice: {price}\nTime: 5 Minute\nSignal: {sig}\nRSI: {rsi:.1f}"
            await update.message.reply_text(msg)
        else:
            msg = f"{pair}\n\nPrice: {price}\nRSI: {rsi:.1f}\nAbhi koi signal nahi hai."
            await update.message.reply_text(msg)
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def all_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab pairs ki price le raha hun, thora wait karo...")
    msg = "Sab OTC Prices:\n\n"
    for pair in ALL_PAIRS[:20]:
        price = get_price(pair)
        if price:
            msg += f"{pair} : {price}\n"
        else:
            msg += f"{pair} : Not Found\n"
    await update.message.reply_text(msg)

async def all_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Sab pairs ke signal check ho rahe hain, thora wait karo...")
    msg = "Sab OTC Signals (5m):\n\n"
    found = False
    for pair in ALL_PAIRS[:20]:
        candles = get_data(pair, 300, 100)
        sig, rsi = check_signal(candles)
        if sig:
            price = get_price(pair)
            msg += f"{pair} : {sig} | Price {price} | RSI {rsi:.1f}\n"
            found = True
    if not found:
        msg += "Abhi kisi pair me signal nahi hai."
    await update.message.reply_text(msg)

async def auto_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        text = update.message.text.strip().upper()
        if not text.endswith("_OTC"):
            if len(text) == 6 and text.isalpha():
                text = text + "_OTC"
            else:
                return
        pair = text
        price = get_price(pair)
        if price:
            await update.message.reply_text(f"{pair}\nLive Price: {price}\n\nSignal ke liye likho: /signal {pair}")
        else:
            await update.message.reply_text(f"{pair} nahi mila.")
    except:
        pass

if __name__ == '__main__':
    keep_alive()
    print("Bot Started...")
    print(f"Email Variable hai? {'YES' if OT_EMAIL else 'NO'}")
    print(f"Password Variable hai? {'YES' if OT_PASSWORD else 'NO'}")
    application = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", start))
    application.add_handler(CommandHandler("otc", otc_list))
    application.add_handler(CommandHandler("price", price_cmd))
    application.add_handler(CommandHandler("signal", signal_cmd))
    application.add_handler(CommandHandler("allprice", all_price))
    application.add_handler(CommandHandler("allsignal", all_signal))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_price))
    application.run_polling(drop_pending_updates=True)
