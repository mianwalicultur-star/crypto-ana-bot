import os
import requests
import time

TELEGRAM_TOKEN = os.getenv("API_BOT")
OT_API_KEY = os.getenv("OTCHARTS_API_KEY")

BASE_URL = "https://api.otcharts.com/v1"
TG_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

def send_msg(chat_id, text):
    try:
        requests.post(f"{TG_URL}/sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}, timeout=15)
    except:
        pass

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

def handle(chat_id, text):
    text = text.strip()
    upper = text.upper()

    if text in ["/start", "/help"]:
        msg = "👋 OTC Signal Bot تیار ہے!\n\n📊 پرائس کے لیے:\n/price EURUSD_OTC\n\n📈 سگنل کے لیے:\n/signal EURUSD_OTC\n\n📋 لسٹ کے لیے:\n/otc\n\nآپ صرف EURUSD_OTC بھی لکھ سکتے ہو۔"
        send_msg(chat_id, msg)
        return

    if text == "/otc":
        msg = "📋 OTC Pairs - Quotex:\n\nEURUSD_OTC\nGBPUSD_OTC\nUSDJPY_OTC\nAUDUSD_OTC\nUSDCAD_OTC\nEURGBP_OTC\nGBPJPY_OTC\n\nاستعمال:\n/price EURUSD_OTC\n/signal EURUSD_OTC"
        send_msg(chat_id, msg)
        return

    if text.startswith("/price"):
        parts = text.split()
        broker = "quotex"
        pair = "EURUSD_OTC"
        if len(parts) >= 2 and "_OTC" in parts[1].upper():
            pair = parts[1].upper()
        elif len(parts) >= 3:
            broker = parts[1].lower()
            pair = parts[2].upper()
        send_msg(chat_id, f"🔍 {pair} کا لائیو پرائس لے رہا ہوں...")
        data = get_live_price(broker, pair)
        price = data.get("price") or data.get("close") or data.get("last")
        payout = data.get("payout", "N/A")
        if price:
            msg = f"📊 {pair}\n\n💰 Live Price: {price}\n🏦 Broker: {broker}\n💵 Payout: {payout}%\n🕐 Source: OTCharts Live"
            send_msg(chat_id, msg)
        else:
            send_msg(chat_id, f"❌ {pair} نہیں ملا۔ ایسے لکھو: /price EURUSD_OTC")
        return

    if text.startswith("/signal"):
        parts = text.split()
        broker = "quotex"
        pair = "EURUSD_OTC"
        if len(parts) >= 2 and "_OTC" in parts[1].upper():
            pair = parts[1].upper()
        elif len(parts) >= 3:
            broker = parts[1].lower()
            pair = parts[2].upper()
        send_msg(chat_id, f"🔍 {broker} - {pair} کا 5 منٹ والا سگنل چیک ہو رہا ہے...")
        candles = get_candles(broker, pair, "5m", 100)
        sig, rsi = check_signal(candles)
        pdata = get_live_price(broker, pair)
        price = pdata.get("price") or pdata.get("close") or "N/A"
        if sig:
            msg = f"📊 {pair}\n\n💰 Price: {price}\n⏰ Time: 5 Minute\n📈 Signal: {sig}\n📊 RSI: {rsi:.1f}\n🏦 Broker: {broker}"
            send_msg(chat_id, msg)
        else:
            msg = f"⏳ {pair}\n\n💰 Price: {price}\n📊 RSI: {rsi:.1f}\n❌ ابھی کوئی سگنل نہیں ہے۔"
            send_msg(chat_id, msg)
        return

    if upper.endswith("_OTC"):
        pair = upper
        data = get_live_price("quotex", pair)
        price = data.get("price") or data.get("close")
        if price:
            send_msg(chat_id, f"📊 {pair}\n💰 Live Price: {price}\n🏦 Broker: Quotex OTC\n\nسگنل کے لیے لکھو: /signal {pair}")
        return

print("Bot Started...")
# پرانا webhook صاف کرو
try:
    requests.get(f"{TG_URL}/deleteWebhook?drop_pending_updates=true", timeout=10)
except:
    pass

offset = None
while True:
    try:
        params = {"timeout": 30}
        if offset:
            params["offset"] = offset
        r = requests.get(f"{TG_URL}/getUpdates", params=params, timeout=35)
        data = r.json()
        if data.get("ok"):
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message", {})
                chat_id = msg.get("chat", {}).get("id")
                text = msg.get("text", "")
                if chat_id and text:
                    handle(chat_id, text)
        else:
            print("Telegram Error:", data)
            time.sleep(5)
    except Exception as e:
        print("Error:", e)
        time.sleep(5)
