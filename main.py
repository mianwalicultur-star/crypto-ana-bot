import ssl
# SSL Fix - Render pe SSL ki waja se bhi fail hota hai
ssl._create_default_https_context = ssl._create_unverified_context

def get_json(url):
    sep = "&" if "?" in url else "?"
    url = f"{url}{sep}t={int(time.time())}"
    # 3 try - Vision pehle
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                txt = r.read().decode()
                return json.loads(txt)
        except Exception as e:
            print(f"Try {attempt+1} Fail {url[:60]}: {e}")
            time.sleep(1)
    raise Exception("All Fail")

def get_exness_gold():
    # 1. Binance Vision PAXG - Render pe sab se reliable - Exness Spot ke barabar
    try:
        d = get_json("https://data-api.binance.vision/api/v3/ticker/price?symbol=PAXGUSDT")
        p = float(d["price"])
        # PAXG thora sa Exness se upar hota hai, -3$ fix karo
        return round(p - 3, 2)
    except Exception as e: print("Vision Gold Fail:", e)
    # 2. OKX
    try:
        d = get_json("https://www.okx.com/api/v5/market/ticker?instId=XAU-USDT-SWAP")
        return round(float(d["data"][0]["last"]), 2)
    except: pass
    # 3. GoldPrice
    try:
        d = get_json("https://data-asg.goldprice.org/dbXRates/USD")
        return round(float(d["items"][0]["xauPrice"]), 2)
    except: pass
    return 0

def get_candles(symbol, tf="5m", limit=100):
    # --- GOLD - Binance Vision (Render pe Block nahi hota) ---
    if symbol == "GC=F":
        try:
            # Vision API - S3 Mirror, Render pe chalta hai
            d = get_json(f"https://data-api.binance.vision/api/v3/klines?symbol=PAXGUSDT&interval={tf}&limit={limit}")
            closes = [float(c[4]) for c in d]
            highs = [float(c[2]) for c in d]
            lows = [float(c[3]) for c in d]
            fake = [[0, c[1], c[2], c[3], c[4], 0] for c in d]
            # Exness se match karne ke liye -3$ adjust
            closes = [c-3 for c in closes]
            highs = [h-3 for h in highs]
            lows = [l-3 for l in lows]
            fake = [[0,0,h,l,c,0] for h,l,c in zip(highs,lows,closes)]
            print(f"GOLD OK Vision: {closes[-1]}")
            return closes, highs, lows, fake
        except Exception as e: print("Vision Gold Candle Fail:", e)
        try:
            d = get_json(f"https://www.okx.com/api/v5/market/candles?instId=XAU-USDT-SWAP&bar={tf}&limit={limit}")
            data = d["data"][::-1]
            closes = [float(c[4]) for c in data]
            highs = [float(c[2]) for c in data]
            lows = [float(c[3]) for c in data]
            fake = [[0, c[1], c[2], c[3], c[4], 0] for c in data]
            return closes, highs, lows, fake
        except Exception as e: print("OKX Gold Fail:", e)
        return [], [], [], []

    # --- FOREX / CRYPTO - Vision se ---
    try:
        # EURUSD -> EURUSDT, GBPUSD -> GBPUSDT, BTC -> BTCUSDT
        base = symbol.replace("=X","").replace("-USD","").replace("USD","")
        # EURUSD=X me se EUR nikalna hai
        if "=X" in symbol:
            pair_code = symbol.replace("=X","") # EURUSD
            # EURUSD -> EURUSDT, USDJPY -> USDJPY me JPYUSDT nahi hota, is liye alag
            if pair_code in ["USDJPY","USDCHF","USDCAD"]:
                # In ke liye Yahoo try karo
                raise Exception("JPY Pair - Yahoo Needed")
            bin_sym = pair_code + "USDT"
        else:
            bin_sym = symbol.replace("-USD","USDT") + "USDT" if "USDT" not in symbol else symbol
            if symbol == "BTC-USD": bin_sym = "BTCUSDT"
            if symbol == "ETH-USD": bin_sym = "ETHUSDT"
            if symbol == "SOL-USD": bin_sym = "SOLUSDT"
        d = get_json(f"https://data-api.binance.vision/api/v3/klines?symbol={bin_sym}&interval={tf}&limit={limit}")
        closes = [float(c[4]) for c in d]
        highs = [float(c[2]) for c in d]
        lows = [float(c[3]) for c in d]
        fake = [[0, c[1], c[2], c[3], c[4], 0] for c in d]
        # EURUSDT ko EURUSD me convert karo - USDT ~ 1$ hota hai
        return closes, highs, lows, fake
    except Exception as e: print(f"Vision {symbol} Fail:", e)

    try:
        d = get_json(f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?interval={tf}&range=2d")
        q = d["chart"]["result"][0]["indicators"]["quote"][0]
        closes = [float(x) for x in q["close"] if x is not None]
        highs = [float(x) for x in q["high"] if x is not None]
        lows = [float(x) for x in q["low"] if x is not None]
        fake = [[0,0,h,l,c,0] for h,l,c in zip(highs,lows,closes)]
        return closes[-limit:], highs[-limit:], lows[-limit:], fake[-limit:]
    except Exception as e: print(f"Yahoo {symbol} Fail:", e)
    return [], [], [], []
