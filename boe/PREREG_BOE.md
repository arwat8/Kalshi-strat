# Pre-registration: Bank of England strip vs ICE One-Month SONIA futures

Committed **before any test-window price data was fetched or viewed** (the commit timestamp is the
proof). Kalshi metadata was looked at to design this: contract shape, dates, and the meeting
outcomes, which are public record. No Kalshi or futures prices were seen. Anything changed after the
data arrives is logged at the end, and both versions are reported.

## Question
Do the frozen Fed strip-vs-ZQ rules, carried to the Bank of England with only the mechanical changes
below, make money on all 8 settled BoE meetings Kalshi lists? Dec 18 2025, Feb 5, Mar 19, Apr 30,
Jun 18, Jul 30, Sep 17 and Nov 5 2026. One shot: the test runs once, with **nothing fitted on these
8 meetings.**

## What carries over unchanged (Fed spec, REPLICATION_PROMPT_v2 A.2–A.6)
- **Signal:** Z − R − b > 0. First qualifying day per meeting, held to settlement, one trade per meeting.
- **Buffer:** b = **0.5bp, frozen** (the Fed paper-trader value). The grid {0, 0.5, 1, 1.5} is
  reported as a sensitivity table only (T3) and is never used to select b.
- **Reserve:** R = shrinkage (5 × 1.0 + Σ ē) / (5 + n), with the same hedge-error definition. The
  prior is built from **pre-period BoE meetings (Feb 2022 – Nov 6 2025)**. These are all before Kalshi
  listed BoE, so they need no Kalshi data. After that, R updates every second test meeting once its
  month has settled, using past information only.
- **Rules:** active band 2–98¢; C2(b) (an active leg needs a same-day quote); C3 (another meeting
  between t and the target, with a > 0, means skip); quote validity checks; month map choose()
  (w − 2·contam); a/w/c shares; g = 30-day mean of (policy rate − overnight rate), t−30 … t−1.
- **Costs and variants:** Kalshi taker fee formula, funding, variants V0–V6, T1 sign-flip, T2 delay, T3 fixed b.
- **Pass rule (same as the Fed holdout):** V1 mean net bp > 0 **and** V5 mean net bp > 0.

## BoE changes (mechanical, decided now)
1. **Contract shape.** Each meeting has 5 buckets: cut >25, cut 1–25, hold, hike 1–25, hike >25.
   The long-rate replica is YES on the hike buckets plus NO on the cut buckets, weighted 1 for
   the 1–25 buckets and 2 for the >25 buckets (valued at 50bp). The short-rate replica is the mirror.
   - U_K (L) = U0 + 0.25 × [(H25 + 2·H25P) at ask − (C25 + 2·C25P) at bid].
   - U_K (H) is the same with bid and ask swapped. "1–25bp" is valued at 25bp. The hold bucket is redundant and not traded.
2. **C4 equivalent.** Both tail buckets (cut >25, hike >25) must have mid ≤ 2¢.
3. **Inactive buckets.** A bucket with mid < 2¢ is fixed at 0, and one with mid > 98¢ at 1. Neither is traded.
4. **Truncation term in the hedge error** = |valued move of the winning bucket − actual move|.
5. **Hedge:** ICE One-Month SONIA futures (£2,500 × rate index, so £25 per bp; final settlement =
   100 − arithmetic average of daily SONIA over the month). F_final = 100 − the calendar-day average SONIA.
6. **Sizing:** N = round(625 × GBPUSD_t × (w + c)) per weight-1 leg (2N for weight-2 legs). That
   equalizes $ per bp with one SONIA future times (w + c).
7. **Futures prices:** end-of-day bid/ask from Bloomberg. If fewer than 50% of the rows needed have both
   bid and ask, use settle ± 1 tick instead (0.0025 front month, 0.005 others). This choice depends
   on coverage only, never on results. Futures fee = $2.50 per contract.
8. **Kalshi quote:** the last hourly candle on day t ending at or before **16:00 London** (around the
   ICE close). Stale-filled values may only classify a bucket (C2(b)). Candidate dates = days with
   both a Kalshi quote and a futures row for the mapped month, before the meeting.
9. **Policy rate and overnight rate:** U0 = Bank Rate in force on t. g uses (Bank Rate − SONIA). Funding
   uses EFFR, because Kalshi cash is in USD. P&L is converted to USD at GBPUSD (FRED DEXUSUK) on the
   futures settlement date.
10. **When the new Bank Rate starts** (the Fed's E = meeting + 1 day): decided mechanically on
   **pre-period** data only. If SONIA on the decision day already reflects the new rate at most
   pre-period rate changes, then E = the meeting day; otherwise E = the next day.
11. **MPC calendar 2022–2026** comes from the Bank of England's published confirmed dates (hard-coded in
   the engine). That includes the Sep 22 2022 meeting, moved for the Queen's funeral.
12. **Kalshi settlement:** each bucket's yes/no result as resolved by Kalshi.

## Data
- **Kalshi** (public API): markets with results, and hourly candles for the 40 bucket contracts. Fetched by
  `boe/fetch_kalshi_boe.py`, which prints counts only.
- **SONIA and Bank Rate:** Bank of England database (IUDSOIA, IUDBEDR), with FRED as backup for SONIA.
- **EFFR and GBPUSD:** FRED. These come via GitHub Actions (`boe/fetch_free.py`), which prints counts only.
- **ICE One-Month SONIA futures:** daily settle, bid and ask for Jan–Nov 2026 contracts. These come from
  Bloomberg (pulled by Arthur) and are converted to `boe/raw/sonia_futures.csv` without inspecting prices.

## How to read the result
8 meetings means at most 8 trades. A pass is evidence that the effect shows up on a second market
under rules fixed in advance. It is not proof by itself. A fail at n ≤ 8 is likewise weak evidence.
The sign-flip p-value at n = 8 cannot go below 1/256.

## Fingerprints (sha256) at registration
```
11d44fdf956b65f154d298e7fda69a0c337fc311ee505e0a3892f3aab8aae155  boe/engine_boe.py
82dbac2b9c578ed5b43d3140d069f50f330401fb48e0be37e58639d7a623ab9a  boe/fetch_free.py
e9ed85be1804e9e0eaacec9c45bb8454bda7fd99829cfeee5c84da05cc6225d7  boe/fetch_kalshi_boe.py
c7aca67085743d32102cfb3cb66a46e7bc3b9706e09ab1307d013e1bdaaf96e2  .github/workflows/boe-fetch.yml
```

## Deviations after data arrived
- 2026-12-07, before any price data: the registered Kalshi fetcher (`boe/fetch_kalshi_boe.py`,
  unchanged, same fingerprint) runs on GitHub Actions (`.github/workflows/boe-kalshi.yml`) instead of
  the Claude workspace, at Arthur's request. The free-data fetch was re-run because FRED timed out on
  the first attempt. Plumbing only; no rule, parameter or script changed.
- 2026-12-07, before any price data: FRED timed out from GitHub twice, so EFFR comes from the NY Fed
  API and GBP/USD from the Yahoo daily close (`boe/fetch_fx_effr.py`). These fill only the empty EFFR
  and GBP/USD fields. Both inputs are used only for funding cost and USD conversion, not for signals.
- 2026-12-07, before any price data: the first Actions run of the Kalshi fetcher hit the 30-minute job limit (Kalshi rate limiting) and saved nothing. The job limit was raised to 150 minutes and the run restarted. The fetcher script is unchanged (same fingerprint). Plumbing only.
- 2026-12-07, before any price data: the Kalshi fetcher asked for each contract's candles from listing to 2026-11-06 in one request. Kalshi rejects ranges that long (HTTP 400, 8,712 candles requested), and the script retried the bad request for every contract. Fix: the end of each request is clipped to the contract's close time + 1 hour (the end date stays capped at 2026-11-06), requests are split into windows of at most 4,000 hours, the settled-market (historical) endpoint is tried first, and a 400/404 is not retried. The data requested (hourly candles from listing to close) is the same; no rule changed. New fingerprint below.
  - `boe/fetch_kalshi_boe.py` sha256 now a23104e1be1a1148163bf1068aaf332609bf2e381ad8b07795643d6f314bb030
