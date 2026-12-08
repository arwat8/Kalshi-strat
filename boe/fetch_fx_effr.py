"""Backup source for EFFR and GBP/USD (FRED times out from GitHub's servers).
EFFR: NY Fed API. GBP/USD: Yahoo daily close (GBPUSD=X). Fills free.json's empty 'effr' and
'gbpusd' fields only, and never touches sonia/bank_rate. Prints counts only."""
import datetime as dt, json, time, urllib.request

RAW = "boe/raw"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.loads(r.read())
        except Exception as e:
            err = repr(e)[:120]
            time.sleep(3 * (i + 1))
    return {"_err": err}


f = json.load(open(f"{RAW}/free.json"))
cov = {}
if not f.get("effr"):
    r = get("https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate=2021-10-01&endDate=2026-12-31")
    rows = {x["effectiveDate"]: float(x["percentRate"]) for x in r.get("refRates", []) if x.get("percentRate") is not None}
    f["effr"] = dict(sorted(rows.items()))
    f.setdefault("sources", {})["effr"] = "nyfed_api"
    cov["effr"] = len(rows) or r.get("_err")
if not f.get("gbpusd"):
    p1 = int(dt.datetime(2021, 10, 1, tzinfo=dt.timezone.utc).timestamp())
    p2 = int(dt.datetime(2026, 12, 31, tzinfo=dt.timezone.utc).timestamp())
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/GBPUSD=X?period1={p1}&period2={p2}&interval=1d")
    rows = {}
    try:
        res = r["chart"]["result"][0]
        for ts, px in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
            if px is not None:
                rows[dt.datetime.utcfromtimestamp(ts).date().isoformat()] = float(px)
    except Exception:
        pass
    f["gbpusd"] = dict(sorted(rows.items()))
    f.setdefault("sources", {})["gbpusd"] = "yahoo GBPUSD=X"
    cov["gbpusd"] = len(rows) or r.get("_err", "bad response")
json.dump(f, open(f"{RAW}/free.json", "w"))
print(json.dumps(cov))
