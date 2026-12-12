import os
import json
from urllib.parse import urlparse
import requests
import telebot
import websocket

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
POCKET_SSID = os.getenv("POCKET_SSID", "").strip()
PROXY_URL = os.getenv("PROXY_URL", "").strip()

bot = telebot.TeleBot(TELEGRAM_TOKEN)

proxies = None
if PROXY_URL:
    proxies = {"http": PROXY_URL, "https": PROXY_URL}

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Origin": "https://pocketoption.com",
}

def get_ws_proxy_kwargs(proxy_url):
    if not proxy_url or not proxy_url.startswith("http"):
        return {}
    parsed = urlparse(proxy_url)
    kwargs = {
        "http_proxy_host": parsed.hostname,
        "http_proxy_port": parsed.port,
        "proxy_type": "http",
    }
    if parsed.username and parsed.password:
        kwargs["http_proxy_auth"] = (parsed.username, parsed.password)
    return kwargs

def test_pocket_ws(ssid_str, is_demo=True):
    ws_url = (
        "wss://demo-api-eu.po.market/socket.io/?EIO=4&transport=websocket"
        if is_demo
        else "wss://api-eu.po.market/socket.io/?EIO=4&transport=websocket"
    )
    ws_headers = [
        f"Origin: {headers['Origin']}",
        f"User-Agent: {headers['User-Agent']}",
    ]
    proxy_kwargs = get_ws_proxy_kwargs(PROXY_URL)

    ws = websocket.create_connection(
        ws_url,
        header=ws_headers,
        timeout=15,
        **proxy_kwargs,
    )
    try:
        # 1. Socket.IO handshake
        ws.recv()          # e.g. 0{"sid":...}
        ws.send("40")
        ws.recv()          # e.g. 40{"sid":...}

        # 2. Auth payload bhejna
        if ssid_str.startswith('42["auth"'):
            auth_msg = ssid_str
        else:
            auth_msg = f'42["auth",{{"session":"{ssid_str}","isDemo":{1 if is_demo else 0},"uid":0,"platform":2}}]'

        ws.send(auth_msg)

        # 3. Jawab check karna
        for _ in range(5):
            msg = ws.recv()
            if "successauth" in msg or "successupdateBalance" in msg or "balance" in msg.lower():
                return True, msg[:250]
            if "error" in msg.lower() or "unauthorized" in msg.lower():
                return False, msg[:250]

        return False, "Auth ka jawab nahi aaya (SSID check karein)"
    finally:
        ws.close()

@bot.message_handler(commands=["connect"])
def check_all(message):
    report = "🔍 **Pocket Option Check...**\n\n"

    # 1. SSID Check
    if not POCKET_SSID:
        report += "❌ SSID: Render mein `POCKET_SSID` set nahi hai.\n"
    elif len(POCKET_SSID) < 20:
        report += f"❌ SSID: Bohat chota/galat lag raha hai (Length: {len(POCKET_SSID)}).\n"
    else:
        report += f"✅ SSID: Mil gaya (Length: {len(POCKET_SSID)}).\n"

    # 2. Proxy Check
    if not PROXY_URL:
        report += "ℹ️ PROXY: Set nahi hai (Direct connection chalega).\n"
    elif "curl" in PROXY_URL or not PROXY_URL.startswith("http"):
        report += "❌ PROXY: Format galat hai (`http://user:pass@ip:port` hona chahiye).\n"
    else:
        try:
            r = requests.get("https://ipv4.webshare.io/", proxies=proxies, timeout=10)
            report += f"✅ PROXY IP: {r.text.strip()}\n"
        except Exception as e:
            report += f"❌ PROXY Error: {str(e)[:100]}\n"

    # 3. Pocket Option WebSocket Check
    if POCKET_SSID:
        report += "\n📡 Pocket Option WebSocket se connect ho raha hai...\n"
        try:
            is_demo = '"isDemo":1' in POCKET_SSID or '"isDemo": 1' in POCKET_SSID
            ok, info = test_pocket_ws(POCKET_SSID, is_demo=is_demo)
            if ok:
                report += f"✅ **Connect ho gaya!**\nResponse: `{info}`\n"
            else:
                report += f"❌ **Login fail hua:** `{info}`\n"
        except Exception as e:
            report += f"❌ Connection Error: `{str(e)[:200]}`\n"

    bot.reply_to(message, report, parse_mode="Markdown")

@bot.message_handler(commands=["price"])
def price(message):
    try:
        y = requests.get(
            "https://query1.finance.yahoo.com/v8/finance/chart/EURUSD=X",
            headers={"User-Agent": headers["User-Agent"]},
            timeout=10,
        )
        p = y.json()["chart"]["result"][0]["meta"]["regularMarketPrice"]
        bot.reply_to(message, f"EUR/USD Price: {p} (Source: Yahoo Finance)")
    except Exception as e:
        bot.reply_to(message, f"Error: {e}")

bot.polling(none_stop=True)
