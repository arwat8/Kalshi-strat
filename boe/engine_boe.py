"""Bank of England strip vs ICE One-Month SONIA futures: one-shot out-of-sample test of the frozen
Fed rules on the 8 settled BoE meetings Kalshi lists (Dec 18 2025 - Nov 5 2026).

Pre-registered in boe/PREREG_BOE.md. Mirrors the Fed spec (REPLICATION_PROMPT_v2, parts A.2-A.6)
with the BoE changes listed there. Run once:  python boe/engine_boe.py
Env: RAW (default boe/raw), OUT (default boe/results).
"""
import calendar
import csv
import datetime as dt
import itertools
import json
import math
import os
import statistics
from zoneinfo import ZoneInfo

RAW = os.environ.get("RAW", "boe/raw")
OUT = os.environ.get("OUT", "boe/results")
D = dt.date.fromisoformat
LON, NY, UTC = ZoneInfo("Europe/London"), ZoneInfo("America/New_York"), dt.timezone.utc

# ---- frozen parameters (from the Fed study) --------------------------------------------------
B_MAIN = 0.5                    # buffer, bp (the Fed paper-trader value)
B_GRID = [0.0, 0.5, 1.0, 1.5]   # sensitivity only (T3), never selected
PRIOR, PRIOR_W = 1.0, 5         # reserve shrinkage: R = (5*1.0 + sum e) / (5 + n)
ACT_LO, ACT_HI = 0.02, 0.98     # active band (B1) and C4 tail limit
KALSHI_TAKER = 0.07
# ---- BoE / SONIA specifics ------------------------------------------------------------------
GBP_PER_POINT = 2500.0          # ICE 1M SONIA: GBP 2,500 x rate index -> GBP 25 per bp
FUT_FEE_USD = 2.50              # exchange + broker per contract (ZQ used $2.00; ICE costs a bit more)
TICK_FRONT, TICK = 0.0025, 0.005
SNAP_LONDON = dt.time(16, 0)    # Kalshi quote = last hourly candle at or before 16:00 London
TAIL_W = 2                      # "more than 25bp" buckets valued at 50bp (weight 2)
VALUE = {"C25P": -50, "C25": -25, "HOLD": 0, "H25": 25, "H25P": 50}   # bp, for valuation/trunc
MPC = [D(x) for x in (
    "2022-02-03 2022-03-17 2022-05-05 2022-06-16 2022-08-04 2022-09-22 2022-11-03 2022-12-15 "
    "2023-02-02 2023-03-23 2023-05-11 2023-06-22 2023-08-03 2023-09-21 2023-11-02 2023-12-14 "
    "2024-02-01 2024-03-21 2024-05-09 2024-06-20 2024-08-01 2024-09-19 2024-11-07 2024-12-19 "
    "2025-02-06 2025-03-20 2025-05-08 2025-06-19 2025-08-07 2025-09-18 2025-11-06 2025-12-18 "
    "2026-02-05 2026-03-19 2026-04-30 2026-06-18 2026-07-30 2026-09-17 2026-11-05 2026-12-17").split()]
TEST = [D(x) for x in "2025-12-18 2026-02-05 2026-03-19 2026-04-30 2026-06-18 2026-07-30 2026-09-17 2026-11-05".split()]
PRE = [m for m in MPC if m < TEST[0]]   # reserve and timing estimated here only (before Kalshi listed BoE)


# ---- series ---------------------------------------------------------------------------------
def daily(series, start, end):
    """Calendar-day series, forward-filled."""
    keys = sorted(series)
    out, last, i = {}, None, 0
    d = start
    while d <= end:
        while i < len(keys) and D(keys[i]) <= d:
            last = series[keys[i]]
            i += 1
        out[d] = last
        d += dt.timedelta(days=1)
    return out


def load_free():
    f = json.load(open(f"{RAW}/free.json"))
    start, end = dt.date(2021, 11, 1), dt.date(2026, 12, 31)
    return (daily(f["sonia"], start, end), daily(f["bank_rate"], start, end),
            daily(f["effr"], start, end), daily(f["gbpusd"], start, end), f)


def month_days(y, m):
    return [dt.date(y, m, i + 1) for i in range(calendar.monthrange(y, m)[1])]


def nxt(md):
    later = [x for x in MPC if x > md]
    return later[0] if later else dt.date(2099, 1, 1)


def eff(md, lag):
    return md + dt.timedelta(days=lag)


def month_for(md, lag):
    """Fed choose(): of the meeting month and the next, maximise w - 2*contam."""
    best = None
    for k in (0, 1):
        y, m = (md.year, md.month + k) if md.month + k <= 12 else (md.year + 1, 1)
        days = month_days(y, m)
        n = len(days)
        start = max(days[0], eff(md, lag))
        later = [x for x in MPC if x > md and days[0] <= x <= days[-1]]
        end = min(later) if later else days[-1] + dt.timedelta(days=1)
        w = max((end - start).days, 0) / n
        contam = (days[-1] - min(later)).days / n if later else 0.0
        sc = w - 2 * contam
        if best is None or sc > best[0]:
            best = (sc, y, m)
    return best[1], best[2]


def shares(md, y, m, lag):
    days = month_days(y, m)
    E, E2 = eff(md, lag), eff(nxt(md), lag)
    a = sum(d < E for d in days) / len(days)
    w = sum(E <= d < E2 for d in days) / len(days)
    return a, w, 1 - a - w


def g_at(t, br, so):
    vals = [br[t - dt.timedelta(days=k)] - so[t - dt.timedelta(days=k)] for k in range(1, 31)]
    return None if any(v is None for v in vals) else sum(vals) / 30


def f_final(y, m, so, last_known):
    days = month_days(y, m)
    if days[-1] > last_known:
        return None
    return 100 - sum(so[d] for d in days) / len(days)


def uf(F, g, a, u0, wc):
    return ((100 - F) + g - a * u0) / wc


# ---- timing convention, decided on pre-period data only --------------------------------------
def pick_lag(so, br, free):
    """Does SONIA on the decision day already reflect the new Bank Rate? Majority vote over
    pre-period rate changes; ties -> next day (the Fed convention)."""
    raw = {D(k): v for k, v in free["sonia"].items()}
    same = nxt_day = 0
    for md in PRE:
        old, new = br[md - dt.timedelta(days=1)], br[md + dt.timedelta(days=1)]
        if old is None or new is None or abs(new - old) < 1e-9 or md not in raw:
            continue
        prev = max(k for k in raw if k < md)
        s = raw[md] - raw[prev]
        if abs(s - (new - old)) < abs(s):
            same += 1
        else:
            nxt_day += 1
    return (0 if same > nxt_day else 1), {"same_day_votes": same, "next_day_votes": nxt_day}


# ---- reserve prior from pre-period hedge errors ---------------------------------------------
def pre_errors(so, br, lag, last_known):
    out = {}
    for md in PRE:
        y, m = month_for(md, lag)
        F = f_final(y, m, so, last_known)
        t = md - dt.timedelta(days=1)
        while t.weekday() >= 5:
            t -= dt.timedelta(days=1)
        g = g_at(t, br, so)
        if F is None or g is None:
            continue
        a, w, c = shares(md, y, m, lag)
        U = br[eff(md, lag) + dt.timedelta(days=1)]
        out[md] = abs(uf(F, g, a, br[t], w + c) - U) * 100
    return out


# ---- Kalshi --------------------------------------------------------------------------------
def load_kalshi():
    markets = json.load(open(f"{RAW}/kalshi_markets.json"))
    byev = {}
    for m in markets:
        md = dt.datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")).astimezone(LON).date()
        byev.setdefault(md, {})[m["ticker"].rsplit("-", 1)[1]] = m
    candles = {}
    for m in markets:
        p = f"{RAW}/kalshi_candles/{m['ticker']}.json"
        rows = []
        for c in (json.load(open(p)) if os.path.exists(p) else []):
            b = (c.get("yes_bid") or {}).get("close_dollars")
            a = (c.get("yes_ask") or {}).get("close_dollars")
            rows.append((int(c["end_period_ts"]), None if b in (None, "") else float(b),
                         None if a in (None, "") else float(a)))
        candles[m["ticker"]] = sorted(rows)
    return byev, candles


def snap_ts(t):
    return int(dt.datetime.combine(t, SNAP_LONDON, LON).timestamp())


def day_quote(rows, t):
    lo = int(dt.datetime.combine(t, dt.time(0, 0), LON).timestamp())
    hi = snap_ts(t)
    q = None
    for ts, b, a in rows:
        if lo < ts <= hi:
            q = (b, a)
    return q


# ---- futures ---------------------------------------------------------------------------------
def load_futures():
    fut = {}
    with open(f"{RAW}/sonia_futures.csv") as f:
        for r in csv.DictReader(f):
            g = lambda k: None if r.get(k) in (None, "", "nan", "#N/A N/A") else float(r[k])
            fut[(r["contract_month"], D(r["date"]))] = {"bid": g("bid"), "ask": g("ask"), "settle": g("settle")}
    return fut


def fut_quotes(fut, mode):
    """mode 'bidask' uses end-of-day bid/ask; 'settle_tick' uses settle +/- 1 tick (paper convention)."""
    out = {}
    for (cm, t), r in fut.items():
        if mode == "bidask":
            if r["bid"] is not None and r["ask"] is not None and r["ask"] > r["bid"]:
                out[(cm, t)] = (r["bid"], r["ask"])
        elif r["settle"] is not None:
            tk = TICK_FRONT if cm == f"{t.year}-{t.month:02d}" else TICK
            out[(cm, t)] = (r["settle"] - tk, r["settle"] + tk)
    return out


# ---- candidates (Fed A.3, adapted) ----------------------------------------------------------
def fee(n, p, rate=KALSHI_TAKER):
    if n <= 0:
        return 0.0
    return math.ceil(round(rate * n * p * (1 - p) * 100, 6)) / 100 / n


def candidates(ctx, ek=0.0, ez=0.0, gross=False):
    so, br, effr, fx, byev, candles, fq, lag = (ctx[k] for k in ("so", "br", "effr", "fx", "byev", "candles", "fq", "lag"))
    rows, ebar = [], {}
    for md in TEST:
        ev = byev.get(md, {})
        if not all(k in ev for k in ("C25P", "C25", "H25", "H25P")):
            continue
        y, m = month_for(md, lag)
        cm = f"{y}-{m:02d}"
        a, w, c = shares(md, y, m, lag)
        wc = w + c
        U0m = br[md - dt.timedelta(days=1)]
        U = br[eff(md, lag) + dt.timedelta(days=1)]
        dlt = round((U - U0m) * 100)
        won = {k: ev[k].get("result") == "yes" for k in ev}
        win_k = next((k for k in won if won[k]), None)
        trunc = abs(VALUE.get(win_k, dlt) - dlt) / 100 if win_k else 0.0
        F = f_final(y, m, so, ctx["last_known"])
        fx_settle = fx[dt.date(y, m, calendar.monthrange(y, m)[1])]
        legs = ["C25P", "C25", "H25", "H25P"]
        kdates = {dt.datetime.fromtimestamp(ts, LON).date() for k in legs for ts, _, _ in candles[ev[k]["ticker"]]
                  if ts <= snap_ts(dt.datetime.fromtimestamp(ts, LON).date())}
        dates = sorted({t for (k, t) in fq if k == cm and t < md} & kdates)
        stale = {k: (None, None) for k in legs}
        for t in dates:
            cut = dt.datetime.combine(t, SNAP_LONDON, LON)
            q, fresh = {}, {}
            for k in legs:
                mk = ev[k]
                op = dt.datetime.fromisoformat(mk["open_time"].replace("Z", "+00:00"))
                cl = dt.datetime.fromisoformat(mk["close_time"].replace("Z", "+00:00"))
                dq = day_quote(candles[mk["ticker"]], t)
                if dq and dq[0] is not None and dq[1] is not None:
                    stale[k] = dq
                fresh[k] = bool(dq and dq[0] is not None and dq[1] is not None)
                q[k] = stale[k] if op <= cut < cl else (None, None)
            # 1 C3
            if a > 0 and any(t < x < md for x in MPC):
                continue
            g = g_at(t, br, so)
            if g is None:
                continue
            u0 = br[t]
            # 5 hedge-error bookkeeping
            if F is not None:
                ebar[md] = (abs(uf(F, g, a, u0, wc) - U) + trunc) * 100
            if any(q[k][0] is None or q[k][1] is None for k in legs):
                continue
            mid = {k: (q[k][0] + q[k][1]) / 2 for k in legs}
            # 7 C4: both tail buckets must be (near) settled at zero
            if not (mid["C25P"] <= ACT_LO and mid["H25P"] <= ACT_LO):
                continue
            act = {k: ACT_LO <= mid[k] <= ACT_HI for k in legs}
            if not any(act.values()):
                continue
            if any(act[k] and not fresh[k] for k in legs):
                continue
            if any(act[k] and not (q[k][0] > 0 and q[k][1] < 1 and q[k][1] > q[k][0]) for k in legs):
                continue
            if (cm, t) not in fq:
                continue
            zb, za = fq[(cm, t)]
            bid = {k: q[k][0] for k in legs}
            ask = {k: q[k][1] for k in legs}
            if gross:
                bid = ask = dict(mid)
                zb = za = (zb + za) / 2
            fixed = {k: (1.0 if mid[k] > ACT_HI else 0.0) for k in legs}
            pa = {k: (min(ask[k] + ek, 0.99) if act[k] else fixed[k]) for k in legs}
            pb = {k: (max(bid[k] - ek, 0.01) if act[k] else fixed[k]) for k in legs}
            wt = {"C25P": TAIL_W, "C25": 1, "H25": 1, "H25P": TAIL_W}
            # L = long rate: YES hikes (pay ask), NO cuts (pay 1 - bid). H = mirror.
            UK_a = u0 + 0.25 * ((pa["H25"] + TAIL_W * pa["H25P"]) - (pb["C25"] + TAIL_W * pb["C25P"]))
            UK_b = u0 + 0.25 * ((pb["H25"] + TAIL_W * pb["H25P"]) - (pa["C25"] + TAIL_W * pa["C25P"]))
            Fa, Fb = za + ez, zb - ez
            fxt = fx[t]
            N = round(625 * fxt * wc)
            per_bp = N / 25
            r = (effr[t - dt.timedelta(days=1)] or 0) / 100
            dK = (md - t).days
            out = {}
            for d in ("L", "H"):
                if d == "L":
                    G = (uf(Fa, g, a, u0, wc) - UK_a) * 100
                    paid = {"H25": pa["H25"], "H25P": pa["H25P"], "C25": 1 - pb["C25"], "C25P": 1 - pb["C25P"]}
                    pay = {"H25": won["H25"], "H25P": won["H25P"], "C25": not won["C25"], "C25P": not won["C25P"]}
                    fut_pnl = None if F is None else (F - Fa) * GBP_PER_POINT * fx_settle
                else:
                    G = (UK_b - uf(Fb, g, a, u0, wc)) * 100
                    paid = {"C25": pa["C25"], "C25P": pa["C25P"], "H25": 1 - pb["H25"], "H25P": 1 - pb["H25P"]}
                    pay = {"C25": won["C25"], "C25P": won["C25P"], "H25": not won["H25"], "H25P": not won["H25P"]}
                    fut_pnl = None if F is None else (Fb - F) * GBP_PER_POINT * fx_settle
                traded = [k for k in legs if act[k]]
                fees = {k: (0.0 if gross else fee(wt[k] * N, paid[k])) for k in traded}
                kf = 25 * sum(wt[k] * fees[k] for k in traded)
                zf = 0.0 if gross else FUT_FEE_USD / per_bp
                fund = 0.0 if gross else 25 * sum(wt[k] * paid[k] for k in traded) * r * dK / 360
                Z = G - kf - zf - fund
                if fut_pnl is None:
                    net = None
                else:
                    k_usd = sum(wt[k] * N * ((1.0 if pay[k] else 0.0) - paid[k] - fees[k]) for k in traded)
                    net = k_usd + fut_pnl - (0.0 if gross else FUT_FEE_USD) - fund * per_bp
                out[d] = (Z, G, net, None if net is None else net / per_bp)
            d = "H" if out["H"][0] > out["L"][0] else "L"
            rows.append({"meeting": md, "date": t, "dir": d, "Z": out[d][0], "G": out[d][1], "net_usd": out[d][2],
                         "net_bp": out[d][3], "net_L": out["L"][2], "net_H": out["H"][2], "N": N, "per_bp": per_bp,
                         "zq_month": cm})
    return rows, ebar


# ---- walk-forward reserve (Fed A.4), buffer frozen ------------------------------------------
def folds(ctx, ebar):
    """R starts from the pre-period prior and is updated every second test meeting once that
    meeting's month has settled (past information only)."""
    pre = ctx["pre_e"]
    out = [(dt.date(1900, 1, 1), (PRIOR_W * PRIOR + sum(pre.values())) / (PRIOR_W + len(pre)))]
    for i in range(1, len(TEST), 2):
        y, m = month_for(TEST[i], ctx["lag"])
        refit = dt.date(y, m, calendar.monthrange(y, m)[1])
        mend = lambda md: (lambda y, m: dt.date(y, m, calendar.monthrange(y, m)[1]))(*month_for(md, ctx["lag"]))
        train = [x for x in TEST if x in ebar and mend(x) <= refit]
        es = list(pre.values()) + [ebar[x] for x in train]
        out.append((refit, (PRIOR_W * PRIOR + sum(es)) / (PRIOR_W + len(es))))
    return out


def fold_at(fl, t):
    k = 0
    for i, (refit, _) in enumerate(fl):
        if refit < t:
            k = i
    return fl[k][1]


def simulate(rows, fl, b):
    taken, out = set(), []
    for r in sorted(rows, key=lambda r: (r["date"], r["meeting"])):
        if r["meeting"] in taken or r["net_usd"] is None:
            continue
        R = fold_at(fl, r["date"])
        if r["Z"] - R - b > 0:
            taken.add(r["meeting"])
            out.append({**r, "R": R, "b": b})
    return out


def stats(tr):
    x = [t["net_bp"] for t in tr]
    n = len(x)
    if n == 0:
        return {"n": 0}
    mean = sum(x) / n
    cnt = sum(1 for s in itertools.product((1, -1), repeat=n)
              if sum(si * xi for si, xi in zip(s, x)) / n >= mean - 1e-12)
    return {"n": n, "wins": sum(v > 0 for v in x), "mean_bp": mean, "sd_bp": statistics.stdev(x) if n > 1 else None,
            "total_usd": sum(t["net_usd"] for t in tr), "signflip_p": cnt / 2 ** n}


def delay(rows_now, rows_base, fut_dates):
    by = {(r["meeting"], r["date"]): r for r in rows_now}
    out = []
    for r in rows_base:
        later = [d for d in fut_dates if d > r["date"]]
        if not later or (r["meeting"], later[0]) not in by:
            continue
        nr = by[(r["meeting"], later[0])]
        net = nr["net_L"] if r["dir"] == "L" else nr["net_H"]
        if net is None:
            continue
        out.append({**r, "net_usd": net, "net_bp": net / nr["per_bp"]})
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    so, br, effr, fx, free = load_free()
    last_known = max(D(k) for k in free["sonia"])
    lag, votes = pick_lag(so, br, free)
    byev, candles = load_kalshi()
    fut = load_futures()
    ba = fut_quotes(fut, "bidask")
    need = set()
    for md in TEST:
        y, m = month_for(md, lag)
        need.add(f"{y}-{m:02d}")
    have_ba = sum(1 for (cm, t) in fut if cm in need and (cm, t) in ba)
    have_all = sum(1 for (cm, t) in fut if cm in need)
    fut_mode = "bidask" if have_all and have_ba / have_all >= 0.5 else "settle_tick"
    fq = ba if fut_mode == "bidask" else fut_quotes(fut, "settle_tick")
    ctx = {"so": so, "br": br, "effr": effr, "fx": fx, "byev": byev, "candles": candles, "fq": fq, "lag": lag,
           "last_known": last_known}
    ctx["pre_e"] = pre_errors(so, br, lag, last_known)
    fut_dates = sorted({t for (_, t) in fq})

    res, trades = {}, {}
    base, ebar1 = candidates(ctx)
    fl1 = folds(ctx, ebar1)
    for name, kw in (("V0", {"gross": True}), ("V1", {}), ("V3", {"ek": 0.01, "ez": 0.005}), ("V4", {"ek": 0.02, "ez": 0.005})):
        rows, eb = (base, ebar1) if name == "V1" else candidates(ctx, **kw)
        fl = fl1 if name == "V1" else folds(ctx, eb)
        tr = simulate(rows, fl, B_MAIN)
        res[name], trades[name] = stats(tr), tr
        if name == "V4":
            fl4, rows4 = fl, rows
    res["V2"] = {f"b={b}": stats(simulate(base, fl1, b)) for b in B_GRID}
    tr5 = simulate(delay(base, base, fut_dates), fl1, B_MAIN)
    res["V5"], trades["V5"] = stats(tr5), tr5
    tr6 = simulate(delay(rows4, rows4, fut_dates), fl4, B_MAIN)
    res["V6"], trades["V6"] = stats(tr6), tr6
    v1, v5 = res["V1"], res["V5"]
    passed = bool(v1.get("n") and v1["mean_bp"] > 0 and v5.get("n") and v5["mean_bp"] > 0)

    meta = {"timing_lag_days": lag, "timing_votes": votes, "futures_mode": fut_mode,
            "futures_rows_needed_months": have_all, "futures_rows_with_bidask": have_ba,
            "pre_period_meetings": len(ctx["pre_e"]), "reserve_prior_bp": fl1[0][1],
            "folds": [(str(a), round(b, 4)) for a, b in fl1], "hedge_errors_test": {str(k): round(v, 3) for k, v in ebar1.items()},
            "candidate_rows_V1": len(base), "sonia_last_date": str(last_known), "pass_rule": "V1 mean > 0 and V5 mean > 0",
            "PASS": passed}
    json.dump({"meta": meta, "results": res,
               "trades": {k: [{kk: (str(vv) if isinstance(vv, dt.date) else vv) for kk, vv in t.items()} for t in v]
                          for k, v in trades.items()}}, open(f"{OUT}/results.json", "w"), indent=1, default=str)
    with open(f"{OUT}/candidates_V1.csv", "w", newline="") as f:
        if base:
            w = csv.DictWriter(f, fieldnames=list(base[0]))
            w.writeheader()
            w.writerows(base)
    print(json.dumps({"meta": meta, "results": res}, indent=1, default=str))


if __name__ == "__main__":
    main()
