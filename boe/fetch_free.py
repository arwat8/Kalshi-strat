"""Free data for the BoE test, fetched on GitHub Actions (the workspace can't reach these sites).
Prints coverage counts only. Output: boe/raw/free.json, boe/raw/free_coverage.json"""
import csv, datetime as dt, io, json, os, time, urllib.request

OUT = "boe/raw"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
IADB = ("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=01/Nov/2021"
        "&Dateto=now&SeriesCodes=IUDSOIA,IUDBEDR&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N")
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"


def get(url, tries=3):
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", "replace"), None
        except Exception as e:
            err = repr(e)[:160]
            time.sleep(3 * (i + 1))
    return None, err


def fred(sid):
    body, err = get(FRED.format(sid=sid))
    out = {}
    for row in csv.reader(io.StringIO(body or "")):
        if len(row) == 2 and row[0][:2] == "20" and row[1] not in (".", ""):
            if row[0] >= "2021-11-01":
                out[row[0]] = float(row[1])
    return out, err


def main():
    os.makedirs(OUT, exist_ok=True)
    cov, errs = {}, []
    sonia, bank = {}, {}
    body, err = get(IADB)
    if body:
        for row in csv.reader(io.StringIO(body)):
            if len(row) >= 3:
                try:
                    d = dt.datetime.strptime(row[0].strip(), "%d %b %Y").date().isoformat()
                except ValueError:
                    continue
                if row[1].strip():
                    sonia[d] = float(row[1])
                if row[2].strip():
                    bank[d] = float(row[2])
    else:
        errs.append(f"boe iadb: {err}")
    src = {"sonia": "boe_iadb" if sonia else None, "bank_rate": "boe_iadb" if bank else None}
    if not sonia:
        sonia, err = fred("IUDSOIA")
        src["sonia"] = "fred" if sonia else None
        errs += [f"fred IUDSOIA: {err}"] if err else []
    effr, err = fred("EFFR")
    errs += [f"fred EFFR: {err}"] if err else []
    gbpusd, err = fred("DEXUSUK")
    errs += [f"fred DEXUSUK: {err}"] if err else []
    cov = {k: len(v) for k, v in (("sonia", sonia), ("bank_rate", bank), ("effr", effr), ("gbpusd", gbpusd))}
    cov["sources"], cov["errors"] = src, errs
    for k, v in (("sonia", sonia), ("bank_rate", bank), ("effr", effr), ("gbpusd", gbpusd)):
        cov[f"{k}_range"] = [min(v), max(v)] if v else None
    json.dump({"sonia": sonia, "bank_rate": bank, "effr": effr, "gbpusd": gbpusd, "sources": src},
              open(f"{OUT}/free.json", "w"))
    json.dump(cov, open(f"{OUT}/free_coverage.json", "w"), indent=1)
    print(json.dumps(cov, indent=1))


if __name__ == "__main__":
    main()
