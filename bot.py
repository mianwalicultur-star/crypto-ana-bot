import os
import requests
import telebot

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
POCKET_EMAIL = os.getenv("POCKET_EMAIL")
POCKET_SSID = os.getenv("POCKET_SSID")
PROXY_URL = os.getenv("PROXY_URL")

bot = telebot.TeleBot(TELEGRAM_TOKEN)

# Proxy لگانا
proxies = None
if PROXY_URL:
    proxies = {"http": PROXY_URL, "https": PROXY_URL}

headers = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://pocketoption.com/",
    "Origin": "https://pocketoption.com"
}

cookies = {}
if POCKET_SSID:
    cookies["ssid"] = POCKET_SSID

@bot.message_handler(commands=['connect'])
def check_all(message):
    report = "🔍 **پورا چیک ہو رہا ہے...**\n\n"

    # 1. SSID چیک
    if not POCKET_SSID:
        report += "❌ SSID: Render میں SSID لکھا ہی نہیں ہے\n"
    elif len(POCKET_SSID) < 20:
        report += f"❌ SSID: بہت چھوٹا ہے، غلط ہے۔ لمبائی: {len(POCKET_SSID)}\n"
    else:
        report += f"✅ SSID: لکھا ہوا ہے، لمبائی: {len(POCKET_SSID)}\n"

    # 2. Proxy چیک
    if not PROXY_URL:
        report += "❌ PROXY: Render میں PROXY_URL نہیں ہے - Direct جا رہا ہے\n"
    elif "curl" in PROXY_URL:
        report += "❌ PROXY: اس میں 'curl' لکھا ہوا ہے، غلط ہے! صرف http:// والی لائن رکھو\n"
    elif not PROXY_URL.startswith("http"):
        report += "❌ PROXY: http:// سے شروع نہیں ہو رہا، غلط ہے\n"
    else:
        report += f"✅ PROXY: صحیح لگ رہا ہے\n"
        # Proxy کا IP چیک کرو
        try:
            r = requests.get("https://ipv4.webshare.io/", proxies=proxies, timeout=10)
            report += f"✅ PROXY IP: {r.text.strip()} - Proxy چل رہا ہے\n"
        except Exception as e:
            report += f"❌ PROXY نہیں چل رہا: {str(e)[:100]}\n"

    # 3. Pocket کو کھول کے دیکھو
    report += "\n📡 Pocket کو کھول رہا ہوں...\n"
    try:
        r = requests.get("https://pocketoption.com/api/v1/profile", headers=headers, cookies=cookies, proxies=proxies, timeout=15)
        report += f"Status Code: {r.status_code}\n"
        if r.status_code == 200:
            data = r.json()
            report += f"✅ Pocket کھل گیا! Balance: {data}\n"
        elif r.status_code == 401:
            report += "❌ 401 - SSID ختم ہو گیا ہے، نیا SSID ڈالو\n"
        elif r.status_code == 403:
            report += "❌ 403 - Pocket نے اس Proxy کو بلاک کر دیا ہے، دوسرا USA Proxy لے لو\n"
        elif r.status_code == 404:
            report += "❌ 404 - Pocket نے یہ والا لنک بند کر دیا ہے\n"
        else:
            report += f"❌ Pocket نے منع کر دیا: {r.text[:200]}\n"
    except Exception as e:
        report += f"❌ Pocket تک پہنچ ہی نہیں پایا: {str(e)[:200]}\n"

    bot.reply_to(message, report)

@bot.message_handler(commands=['price'])
def price(message):
    try:
        r = requests.get("https://pocketoption.com/api/v1/chart", headers=headers, cookies=cookies, proxies=proxies, timeout=10)
        if r.status_code == 200:
            bot.reply_to(message, f"Pocket Price: {r.text[:100]} - Source: POCKET ✅")
        else:
            # Yahoo سے لے لو
            y = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/EURUSD=X", headers=headers, timeout=10)
            p = y.json()['chart']['result'][0]['meta']['regularMarketPrice']
            bot.reply_to(message, f"Pocket Price: {p} - Source: YAHOO ⚠️\nWajah: Pocket ne {r.status_code} diya, is liye Yahoo se liya")
    except Exception as e:
        bot.reply_to(message, f"Error: {e}")

bot.polling()
