async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Quotex Demo se Price le raha hun - Signal dhoond raha hun - Thora wait...")
    # Pehle 80%+ wale dhoondo
    all_80 = get_all_80_plus()
    if all_80:
        # 80%+ mil gaya - Recommend wala do
        now = datetime.now(timezone.utc) + timedelta(hours=5)
        msg = f"⭐ RECOMMEND - SARE 80%+ WALE - {len(all_80)} SIGNAL - QUOTEX DEMO SE\n\n"
        for idx, best in enumerate(all_80, 1):
            if best["pullback_needed"]:
                entry_dt = (now + timedelta(minutes=best["entry_in_min"] + 1)).replace(second=0, microsecond=0)
            else:
                entry_dt = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
            if best["candle_tf"] == "M3":
                m = entry_dt.minute
                add = (3 - (m % 3)) % 3
                entry_dt = entry_dt + timedelta(minutes=add)
            elif best["candle_tf"] == "M5":
                m = entry_dt.minute
                add = (5 - (m % 5)) % 5
                entry_dt = entry_dt + timedelta(minutes=add)
            expiry_dt = entry_dt + timedelta(minutes=best["expiry_min"])
            entry_str = entry_dt.strftime("%I:%M:%S %p")
            expiry_str = expiry_dt.strftime("%I:%M:%S %p")
            emoji = "🟢" if "BUY" in best["sig"] else "🔴"
            button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
            msg += f"--- {idx} - RECOMMEND ---\nPair: {best['pair']} {emoji} {best['sig']} - {best['acc']}%\n{best['wait_reason']}\nEntry: {entry_str} - Price: {best['entry_price']:.5f}\nDabao: {button}\nExit: {expiry_str}\nAmount: {BASE_AMOUNT}$ - NO MTG\n\n"
        await update.message.reply_text(msg)
        return

    # --- Agar 80%+ na mile to - Kam se kam Signal to do - Khali mat bhejo ---
    # Ab 70%+ wala bhi dhoondo - Best Available wala do
    await update.message.reply_text("80%+ wala nahi mila - Ab Best Available wala dhoond raha hun - Kam se kam Signal to dunga...")
    all_best = get_all_best_available()  # Neeche wala function - 65%+ bhi lega
    if all_best:
        now = datetime.now(timezone.utc) + timedelta(hours=5)
        msg = f"⚠️ BEST AVAILABLE - 80%+ nahi mila - Isliye Best wala de raha hun\n\n"
        msg += f"Tumne pucha hai to kam se kam Signal to dunga - Khali nahi bhejunga\n\n"
        for idx, best in enumerate(all_best[:3], 1):
            if best["pullback_needed"]:
                entry_dt = (now + timedelta(minutes=best["entry_in_min"] + 1)).replace(second=0, microsecond=0)
            else:
                entry_dt = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
            if best["candle_tf"] == "M3":
                m = entry_dt.minute
                add = (3 - (m % 3)) % 3
                entry_dt = entry_dt + timedelta(minutes=add)
            elif best["candle_tf"] == "M5":
                m = entry_dt.minute
                add = (5 - (m % 5)) % 5
                entry_dt = entry_dt + timedelta(minutes=add)
            expiry_dt = entry_dt + timedelta(minutes=best["expiry_min"])
            entry_str = entry_dt.strftime("%I:%M:%S %p")
            expiry_str = expiry_dt.strftime("%I:%M:%S %p")
            emoji = "🟢" if "BUY" in best["sig"] else "🔴"
            button = "GREEN - UPAR" if "BUY" in best["sig"] else "RED - NEECHE"
            msg += f"--- {idx} - BEST AVAILABLE ---\nPair: {best['pair']} {emoji} {best['sig']} - {best['acc']}% - 80% se kam hai, sambhal kar lena\n{best['wait_reason']}\nEntry: {entry_str} - Price: {best['entry_price']:.5f}\nDabao: {button}\nExit: {expiry_str}\nAmount: {BASE_AMOUNT}$ - NO MTG\n\n"
        msg += "Note: Ye 80%+ nahi hai - Auto Trade is par Trade nahi lega - Sirf tumhare puchne par diya hai - Auto Trade sirf 80%+ par lega"
        await update.message.reply_text(msg)
        return

    # --- Agar bilkul hi kuch na mile to bhi khali mat bhejo - Ek to do hi do ---
    # Sab se Last wala - Jo bhi Trend hai wo de do
    await update.message.reply_text("Koi bhi Signal nahi mila - Ab Last wala de raha hun - Kam se kam ek to dunga...")
    last_one = get_last_resort_signal()
    if last_one:
        msg = f"⚠️ LAST WALA - Koi 80%+ nahi mila - Isliye ye de raha hun\n\nPair: {last_one['pair']} - {last_one['sig']} - {last_one['acc']}%\n{last_one['wait_reason']}\nEntry: {last_one['entry_price']:.5f}\nSambhal kar lena - Ye 80%+ nahi hai - Tumne pucha to de diya"
        await update.message.reply_text(msg)
        return
    else:
        await update.message.reply_text("Yar Quotex se abhi Price hi nahi aa raha - 1 Min baad phir /signal likhna - Tab tak Quotex connect ho jayega - Khali nahi bhejunga")

# --- Best Available wala - 65%+ bhi lega - Sirf /signal ke liye ---
def get_all_best_available():
    all_best = []
    for pair in PAIRS:
        candles = get_candles(pair, 100)
        if len(candles) < 30:
            continue
        closes = [c["close"] for c in candles]
        last = candles[-1]
        prev = candles[-2]
        price = last["close"]
        votes = []
        e9 = ema(closes, 9)
        e21 = ema(closes, 21)
        e50 = ema(closes, 50)
        trend = "NONE"
        trend_dir = "NONE"
        if e9 and e21 and e50 and e9 > e21 > e50 and price > e50:
            trend = "UPTREND"
            trend_dir = "BUY"
            votes.append("BUY")
        elif e9 and e21 and e50 and e9 < e21 < e50 and price < e50:
            trend = "DOWNTREND"
            trend_dir = "SELL"
            votes.append("SELL")
        else:
            continue
        r = rsi(closes)
        if r < 30:
            votes.append("BUY")
        elif r > 70:
            votes.append("SELL")
        elif r < 45:
            votes.append("BUY")
        elif r > 55:
            votes.append("SELL")
        e12 = ema(closes, 12)
        e26 = ema(closes, 26)
        macd_v = (e12 - e26) if e12 and e26 else 0
        votes.append("BUY" if macd_v > 0 else "SELL")
        stoch = stochastic(candles)
        if stoch < 20:
            votes.append("BUY")
        elif stoch > 80:
            votes.append("SELL")
        upper, mid, lower = bollinger(closes)
        if upper and price <= lower:
            votes.append("BUY")
        elif upper and price >= upper:
            votes.append("SELL")
        elif mid and price > mid:
            votes.append("BUY")
        elif mid and price < mid:
            votes.append("SELL")
        recent = candles[-30:]
        resistance = max(c["high"] for c in recent)
        support = min(c["low"] for c in recent)
        if price <= support + (resistance - support) * 0.25:
            votes.append("BUY")
        elif price >= resistance - (resistance - support) * 0.25:
            votes.append("SELL")
        last_high = max(c["high"] for c in candles[-10:-1])
        last_low = min(c["low"] for c in candles[-10:-1])
        if price > last_high:
            votes.append("BUY")
        elif price < last_low:
            votes.append("SELL")
        votes.append("BUY" if last["close"] > last["open"] else "SELL")
        buy_v = votes.count("BUY")
        sell_v = votes.count("SELL")
        total = len(votes)
        if buy_v > sell_v:
            final = "BUY"
            acc = int((buy_v / total) * 100) + (5 if trend_dir == "BUY" else -15)
        elif sell_v > buy_v:
            final = "SELL"
            acc = int((sell_v / total) * 100) + (5 if trend_dir == "SELL" else -15)
        else:
            continue
        if acc > 95:
            acc = 95
        if final != trend_dir:
            continue
        if acc < 65:  # Yahan 65% bhi chalega - Kyunki tumne pucha hai - Kam se kam to do
            continue
        pullback_needed = False
        entry_price = price
        wait_reason = ""
        entry_in_min = 0
        if final == "SELL":
            dist = (resistance - price) / price * 10000
            if dist > 2:
                pullback_needed = True
                entry_price = resistance
                entry_in_min = 2 if dist < 5 else 3
                wait_reason = f"Pullback - Upar {resistance:.5f} tak jayegi - Wahan se SELL"
            else:
                wait_reason = f"Pullback ho gaya - Abhi SELL"
        else:
            dist = (price - support) / price * 10000
            if dist > 2:
                pullback_needed = True
                entry_price = support
                entry_in_min = 2 if dist < 5 else 3
                wait_reason = f"Pullback - Neeche {support:.5f} tak girayegi - Wahan se BUY"
            else:
                wait_reason = f"Pullback ho gaya - Abhi BUY"
        if acc >= 88:
            candle_tf, expiry_min = "M1", 1
        elif acc >= 82:
            candle_tf, expiry_min = "M3", 3
        else:
            candle_tf, expiry_min = "M5", 5
        cand = {"pair": pair, "price": price, "sig": final, "acc": acc, "trend": trend, "support": support, "resistance": resistance, "candle_tf": candle_tf, "expiry_min": expiry_min, "pullback_needed": pullback_needed, "entry_price": entry_price, "wait_reason": wait_reason, "entry_in_min": entry_in_min}
        all_best.append(cand)
    all_best = sorted(all_best, key=lambda x: x["acc"], reverse=True)
    return all_best

def get_last_resort_signal():
    # Bilkul last - Koi bhi ek Trend de do - Khali mat bhejo
    for pair in PAIRS:
        candles = get_candles(pair, 100)
        if len(candles) < 20:
            continue
        closes = [c["close"] for c in candles]
        price = closes[-1]
        e9 = ema(closes, 9)
        e21 = ema(closes, 21)
        if e9 and e21:
            if e9 > e21:
                return {"pair": pair, "sig": "BUY", "acc": 60, "entry_price": price, "wait_reason": "Trend Upar hai - Last wala Signal - Sambhal kar lena"}
            else:
                return {"pair": pair, "sig": "SELL", "acc": 60, "entry_price": price, "wait_reason": "Trend Neeche hai - Last wala Signal - Sambhal kar lena"}
    return None
