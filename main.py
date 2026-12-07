def get_signal():
    m5=analyze_tf("M5","5m"); m10=analyze_tf("M10","15m"); m30=analyze_tf("M30","30m")
    ex_p, okx_p=get_okx_exness()
    if not m5: return None
    price=m5["price"]; sup=m5["sup"]; res=m5["res"]

    # --- ICT SIGNAL - Sirf ICT pe ---
    signal="WAIT"; entry="-"; tp="-"; sl="-"; reason="Abhi ICT Setup Pura Nahi"
    plan = ""

    # 1. ACTIVE ICT SIGNAL - FVG + OB + BOS ek sath
    if "FAKE BREAKOUT DOWN" in m5["fake"] or "SWEEP DOWN" in m5["fake"]:
        signal="BUY"; entry=price; tp=round(price+20,2); sl=round(price-7,2)
        reason="ICT BUY - Fake Breakout Down + Liquidity Sweep"
        plan=f"Abhi BUY lo, Fake Breakout confirm ho gaya hai"
    elif "FAKE BREAKOUT UP" in m5["fake"] or "SWEEP UP" in m5["fake"]:
        signal="SELL"; entry=price; tp=round(price-20,2); sl=round(price+7,2)
        reason="ICT SELL - Fake Breakout Up + Liquidity Sweep"
        plan="Abhi SELL lo, Fake Breakout confirm ho gaya hai"
    elif m5["fvg"]=="BULLISH FVG" and "BULLISH" in m5["ob"]:
        signal="BUY"; entry=price; tp=round(price+20,2); sl=round(price-7,2)
        reason="ICT BUY - Bullish FVG + Bullish OB"
        plan="Abhi BUY lo, FVG + OB dono Bullish hain"
    elif m5["fvg"]=="BEARISH FVG" and "BEARISH" in m5["ob"]:
        signal="SELL"; entry=price; tp=round(price-20,2); sl=round(price+7,2)
        reason="ICT SELL - Bearish FVG + Bearish OB"
        plan="Abhi SELL lo, FVG + OB dono Bearish hain"

    # 2. WAIT WALA PLAN - Agar abhi signal nahi to kab lena hai?
    else:
        if abs(price - sup) < 15:
            # Price Support ke paas hai - BUY ka wait karo
            signal="WAIT FOR BUY"
            entry=sup; tp=round(sup+20,2); sl=round(sup-7,2)
            reason=f"Price Support {sup} ke paas hai"
            plan=f"AGAR Market {sup} (Support + OB) pe aaye AUR wahan Bullish Candle bane TO BUY Karna. Pehle BUY mat karna."
        elif abs(price - res) < 15:
            signal="WAIT FOR SELL"
            entry=res; tp=round(res-20,2); sl=round(res+7,2)
            reason=f"Price Resistance {res} ke paas hai"
            plan=f"AGAR Market {res} (Resistance + OB) pe aaye AUR wahan Bearish Candle bane TO SELL Karna. Pehle SELL mat karna."
        else:
            signal="WAIT"
            entry=sup if m30["trend"]=="BULLISH" else res
            tp=round(entry+20,2) if m30["trend"]=="BULLISH" else round(entry-20,2)
            sl=round(entry-7,2) if m30["trend"]=="BULLISH" else round(entry+7,2)
            plan=f"Market beech me hai. Support {sup} pe BUY ka wait karo, Resistance {res} pe SELL ka wait karo. Beech me Trade Mat Lo."

    strength, slabel = get_strength(signal if signal in ["BUY","SELL"] else "NO TRADE", m5, m10, m30)
    # WAIT wale me strength 0 rakho taake galat na lage
    if "WAIT" in signal: strength=0; slabel="WAIT - Setup bann raha hai"

    return {"signal":signal,"entry":entry,"tp":tp,"sl":sl,"reason":reason,"plan":plan,"m5":m5,"m10":m10,"m30":m30,"ex":ex_p,"okx":okx_p,"strength":strength,"strength_label":slabel}

def format_signal(s):
    if not s: return "Data nahi mila, 1 min baad /signal bhejo"
    m5=s["m5"]; m10=s["m10"]; m30=s["m30"]
    icon="✅" if s["signal"] in ["BUY","SELL"] else "⏳"
    msg=f"{icon} ICT SIGNAL: {s['signal']} | XAU/USD\n⭐ STRENGTH: {s['strength']}% - {s['strength_label']}\n\n"

    # 1. SUPPORT / RESISTANCE - Sirf Batana
    msg+=f"📍 SUPPORT / RESISTANCE:\nSupport: {m5['sup']} | Resistance: {m5['res']}\nPrice Abhi: {m5['price']}\n\n"

    # 2. ICT ANALYSIS
    msg+=f"🧠 ICT ANALYSIS:\nFVG: {m5['fvg']}\nOB: {m5['ob']}\nBOS: {m5['bos']}\nFake Breakout: {m5['fake']}\nTrend M5: {m5['trend']} | M30: {m30['trend']}\n\n"

    # 3. INDICATOR KYA BOL RAHA HAI - Sirf Mashwara
    rsi_txt = "Oversold - Upar jane ka ishara" if m5['rsi']<30 else "Overbought - Neeche ane ka ishara" if m5['rsi']>70 else "Neutral - Koi wazeh ishara nahi"
    ema_txt = "Price EMA50 ke Upar hai - Bullish" if m5['price']>m5['ema50'] else "Price EMA50 ke Neeche hai - Bearish"
    msg+=f"📊 INDICATOR KYA BOL RAHA HAI:\nRSI {m5['rsi']}: {rsi_txt}\nEMA: {ema_txt} (EMA50: {m5['ema50']} | EMA200: {m5['ema200']})\nNote: Indicator sirf mashwara hai, Signal ICT pe hai\n\n"

    # 4. TRADE PLAN - KAB LENI HAI
    msg+=f"🎯 TRADE PLAN - KAB TRADE LENI HAI:\n{s['plan']}\n\n"
    msg+=f"ENTRY: {s['entry']}\nSL: {s['sl']} (Is se neeche/upar gaya to Trade galat)\nTP: {s['tp']}\nRRR: 3.0 | Lot: 0.01\n\n"
    msg+=f"Reason: {s['reason']}\nEXNESS: {s['ex']} | OKX: {s['okx']}\n{datetime.now().strftime('%I:%M %p')} | ICT LIVE"
    return msg
