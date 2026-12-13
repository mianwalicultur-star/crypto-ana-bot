# پرانے کوڈ میں نیچے والا حصہ ایڈ کر دو

def get_live_price(broker, pair):
    # broker = quotex, pocketoption
    # pair = EURUSD_OTC
    url = f"{BASE_URL}/price"
    headers = {"Authorization": f"Bearer {OT_API_KEY}"}
    params = {
        "broker": broker,
        "symbol": pair
    }
    r = requests.get(url, headers=headers, params=params, timeout=15)
    data = r.json()
    return data

@bot.message_handler(commands=["price"])
def price_cmd(message):
    # طریقہ: /price quotex EURUSD_OTC
    # یا: /price pocketoption GBPUSD_OTC
    try:
        parts = message.text.split()
        broker = parts[1].lower() if len(parts) > 1 else "quotex"
        pair = parts[2].upper() if len(parts) > 2 else "EURUSD_OTC"

        bot.reply_to(message, f"🔍 {pair} کا لائیو پرائس لے رہا ہوں... {broker} سے")

        data = get_live_price(broker, pair)
        
        # OTCharts سے جو ڈیٹا آئے گا
        price = data.get("price") or data.get("close") or data.get("last")
        payout = data.get("payout", "N/A")
        change = data.get("change", "")

        if price:
            msg = f"📊 **{pair}**\n\n"
            msg += f"💰 **Live Price:** `{price}`\n"
            msg += f"🏦 **Broker:** {broker}\n"
            msg += f"💵 **Payout:** {payout}%\n"
            msg += f"📈 **OTC Market:** Live\n"
            msg += f"🕐 **Source:** OTCharts"
            bot.reply_to(message, msg, parse_mode="Markdown")
        else:
            bot.reply_to(message, f"❌ {pair} نہیں ملا۔ صحیح نام لکھو جیسے EURUSD_OTC")

    except Exception as e:
        bot.reply_to(message, f"Error: {e}")

# یہ بھی لگا دو تاکہ بغیر کمانڈ کے بھی کام کرے
@bot.message_handler(func=lambda m: m.text and m.text.upper().endswith("_OTC"))
def auto_price(message):
    # اگر آپ صرف EURUSD_OTC لکھو گے تو بھی پرائس آ جائے گا
    try:
        pair = message.text.strip().upper()
        broker = "quotex"  # ڈیفالٹ quotex ہے
        data = get_live_price(broker, pair)
        price = data.get("price") or data.get("close")
        if price:
            bot.reply_to(message, f"📊 **{pair}**\n💰 Live Price: `{price}`\n🏦 Broker: Quotex OTC")
        else:
            bot.reply_to(message, "❌ پیئر نہیں ملا")
    except:
        pass
