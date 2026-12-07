"""Kalshi BoE data: markets (with results), hourly candles. Prints counts only."""
import datetime as dt, json, os, time, urllib.request

API = "https://api.elections.kalshi.com/trade-api/v2"
OUT = "boe/raw"
EVENTS = ["KXCBDECISIONENGLAND-25DEC18", "KXCBDECISIONENGLAND-26FEB05", "KXCBDECISIONENGLAND-26MAR19",
          "KXCBDECISIONENGLAND-26APR30", "KXCBDECISIONENGLAND-26JUN18", "KXCBDECISIONENGLAND-26JUL30",
          "KXCBDECISIONENGLAND-26SEP17", "KXCBDECISIONENGLAND-26NOV05"]


def get(url, tries=6):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(4 * (i + 1))
    return None


def main():
    os.makedirs(f"{OUT}/kalshi_candles", exist_ok=True)
    markets, cov = [], {"markets": {}, "candles": {}, "failures": []}
    for ev in EVENTS:
        r = get(f"{API}/markets?event_ticker={ev}&limit=100") or {}
        ms = r.get("markets") or (get(f"{API}/historical/markets?event_ticker={ev}&limit=100") or {}).get("markets", [])
        for m in ms:
            markets.append({k: m.get(k) for k in ("ticker", "event_ticker", "open_time", "close_time", "result", "yes_sub_title")})
        cov["markets"][ev] = len(ms)
        time.sleep(1)
    json.dump(markets, open(f"{OUT}/kalshi_markets.json", "w"), indent=1)
    e = int(dt.datetime(2026, 11, 6, tzinfo=dt.timezone.utc).timestamp())
    for m in markets:
        s = int(dt.datetime.fromisoformat(m["open_time"].replace("Z", "+00:00")).timestamp())
        c = None
        for base in (f"{API}/series/KXCBDECISIONENGLAND/markets", f"{API}/historical/markets"):
            r = get(f"{base}/{m['ticker']}/candlesticks?start_ts={s}&end_ts={e}&period_interval=60")
            if r is not None and r.get("candlesticks") is not None:
                c = r["candlesticks"]
                break
        if c is None:
            cov["failures"].append(m["ticker"])
            c = []
        json.dump(c, open(f"{OUT}/kalshi_candles/{m['ticker']}.json", "w"))
        cov["candles"][m["ticker"]] = len(c)
        time.sleep(0.7)
    json.dump(cov, open(f"{OUT}/kalshi_coverage.json", "w"), indent=1)
    print("markets per event:", cov["markets"])
    print("tickers with candles:", sum(1 for v in cov["candles"].values() if v), "of", len(markets))
    print("failures:", cov["failures"])


if __name__ == "__main__":
    main()
