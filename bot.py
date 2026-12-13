import os
import requests
import telebot

# آپ کے Render میں ٹوکن کا نام API_BOT ہے
TELEGRAM_TOKEN = os.getenv("API_BOT")
OT_API_KEY = os.getenv("OTCHARTS_API_KEY")

bot = telebot.TeleBot(TELEGRAM_TOKEN)

BASE_URL = "https://api.otcharts.com/v1"

def get_live_price(broker, pair):
    try:
        url = f"{BASE_URL}/price"
        headers = {"Authorization": f"Bearer {OT_API_KEY}"}
        params = {"broker": broker, "symbol": pair}
        r = requests.get(url, headers=headers, params=params, timeout=15)
        return r.json()
    except Exception as e:
        return {"error": str(e)}

def get_candles(broker, pair, timeframe="5m", limit=100):
    try:
        url = f"{BASE_URL}/candles"
        headers = {"Authorization": f"Bearer {OT_API_KEY}"}
        params = {"broker": broker, "symbol": pair, "timeframe": timeframe, "limit": limit}
        r = requests.get(url, headers=headers, params=params, timeout=15)
        data = r.json()
        return data.get("candles", [])
    except:
        return []

def check_signal(candles):
    closes = [c["close"] for c in candles]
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
        return "BUY ✅", rsi
    if rsi > 70 and last_close < prev_close:
        return "SELL 🔴", rsi
    return None, rsi

@bot.message_handler(commands=["start", "help"])
def start_cmd(message):
    msg = "👋 **OTC Signal Bot تیار ہے!**\n\n"
    msg += "📊 پرائس کے لیے:\n`/price EURUSD_OTC`\n\n"
    msg += "📈 سگنل کے لیے:\n`/signal EURUSD_OTC`\n\n"
    msg += "📋 لسٹ کے لیے:\n`/otc`\n\n"
    msg += "آپ صرف `EURUSD_OTC` بھی لکھ سکتے ہو۔"
    bot.reply_to(message, msg, parse_mode="Markdown")

@bot.message_handler(commands=["price"])
def price_cmd(message):
    try:
        parts = message.text.split()
        broker = "quotex"
        pair = "EURUSD_OTC"
        if len(parts) >= 2 and "_OTC" in parts[1].upper():
            pair = parts[1].upper()
        elif len(parts) >= 3:
            broker = parts[1].lower()
            pair = parts[2].upper()
        bot.reply_to(message, f"🔍 {pair} کا لائیو پرائس لے رہا ہوں...")
        data = get_live_price(broker, pair)
        price = data.get("price") or data.get("close") or data.get("last")
        payout = data.get("payout", "N/A")
        if price:
            msg = f"📊 **{pair}**\n\n💰 **Live Price:** `{price}`\n🏦 **Broker:** {broker}\n💵 **Payout:** {payout}%\n🕐 **Source:** OTCharts Live"
            bot.reply_to(message, msg, parse_mode="Markdown")
        else:
            bot.reply_to(message, f"❌ {pair} نہیں ملا۔ ایسے لکھو: /price EURUSD_OTC")
    except Exception as e:
        bot.reply_to(message, f"Error: {e}")

@bot.message_handler(commands=["signal"])
def signal_cmd(message):
    try:
        parts = message.text.split()
        broker = "quotex"
        pair = "EURUSD_OTC"
        if len(parts) >= 2 and "_OTC" in parts[1].upper():
            pair = parts[1].upper()
        elif len(parts) >= 3:
            broker = parts[1].lower()
            pair = parts[2].upper()
        bot.reply_to(message, f"🔍 {broker} - {pair} کا 5 منٹ والا سگنل چیک ہو رہا ہے...")
        candles = get_candles(broker, pair, "5m", 100)
        sig, rsi = check_signal(candles)
        pdata = get_live_price(broker, pair)
        price = pdata.get("price") or pdata.get("close") or "N/A"
        if sig:
            msg = f"📊 **{pair}**\n\n💰 **Price:** `{price}`\n⏰ **Time:** 5 Minute\n📈 **Signal:** **{sig}**\n📊 **RSI:** {rsi:.1f}\n🏦 **Broker:** {broker}"
            bot.reply_to(message, msg, parse_mode="Markdown")
        else:
            msg = f"⏳ **{pair}**\n\n💰 Price: `{price}`\n📊 RSI: {rsi:.1f}\n❌ ابھی کوئی سگنل نہیں ہے۔"
            bot.reply_to(message, msg, parse_mode="Markdown")
    except Exception as e:
        bot.reply_to(message, f"Error: {e}")

@bot.message_handler(commands=["otc"])
def otc_list(message):
    msg = "📋 **OTC Pairs - Quotex:**\n\nEURUSD_OTC\nGBPUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nUSDCAD_OTC\nEURGBP_OTC\nGBPJPY_OTC\n\nاستعمال:\n`/price EURUSD_OTC`\n`/signal EURUSD_OTC`"
    bot.reply_to(message, msg, parse_mode="Markdown")

@bot.message_handler(func=lambda m: m.text and m.text.strip().upper().endswith("_OTC"))
def auto_price(message):
    try:
        pair = message.text.strip().upper()
        data = get_live_price("quotex", pair)
        price = data.get("price") or data.get("close")
        if price:
            bot.reply_to(message, f"📊 **{pair}**\n💰 Live Price: `{price}`\n🏦 Broker: Quotex OTC\n\nسگنل کے لیے لکھو: `/signal {pair}`", parse_mode="Markdown")
    except:
        pass

print("Bot Started...")
bot.delete_webhook(drop_pending_updates=True)
bot.infinity_polling(none_stop=True, timeout=60)
