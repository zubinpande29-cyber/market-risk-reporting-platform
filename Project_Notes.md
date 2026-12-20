# Market Risk Reporting Platform (Project Notes)

## What it is
An end-to-end daily market risk reporting pipeline in Python and SQLite: ingest, data-quality layer, historical VaR/ES with backtesting, limit monitoring, a morning report, Tableau-ready CSV extracts and a matplotlib dashboard. It consolidates ideas from a SQL risk data mart, a VaR engine, a risk dashboard and a limit-management write-up into one runnable pipeline.

## Data
Real daily Yahoo Finance adjusted closes (20 US stocks and ETFs, 250 sessions 2025-01-02 to 2025-12-31, downloaded 2026-12-20, URLs in `data/sources.json`). Trades, positions and desks are synthetic (fixed seed, from the SQL risk data mart project). Limits are hypothetical.

## Tech and skills
Python 3 standard library (sqlite3, argparse, csv), numpy, pandas, scipy (chi-square for Kupiec), matplotlib, pytest. SQL: CROSS JOIN calendars, LEFT JOIN anti-matches, LAG and named WINDOW clauses, cumulative SUM OVER, GROUP BY/HAVING, UNION. Skills: data-quality design, defect-injection testing, historical-simulation VaR/ES, Euler-style component ES, Kupiec POF test, limit utilization and breach logging, tidy long-format extracts for BI tools.

## Scope
Solo build: data loading, eight checks, risk engine, limits, reporting, dashboard and 22 tests. Not built: a Tableau workbook (the extracts are ready to load into Tableau Public by hand), a scheduler, a live data feed, real positions.

## Results
Every number below was printed by code run on 2026-12-20.

Run commands: `python3 run_pipeline.py`, `python3 run_dq_injection.py`, `python3 -m pytest` (22 passed).

- Loaded 5,000 prices, 7,500 trades, 15,000 positions.
- Clean data: 8 data-quality checks, 0 failures.
- Defect injection (`run_dq_injection.py`): all 8 defect types caught by their own check; clean run 0 failures. Stale-mark injection of 6 identical closes gave 2 flagged run positions; the single-defect injections also tripped related checks (for example a deleted price also fails coverage and the cash reconciliation).
- VaR computed for 130 dates (2025-06-27 to 2025-12-31). Latest TOTAL 99% 1-day VaR 77,963.77 USD, ES 85,124.10 USD.
- Latest desk VaR (USD): Equity 61,355; Macro 75,964; RelativeValue 86,300. Desk component ES shares of total ES: Macro 56.2%, RelativeValue 53.1%, Equity -9.3% (Equity diversifies the tail). Largest symbol contributor to ES: UNH, 40,397 USD (net short).
- Kupiec backtest (129 days per level, 1.29 expected exceptions): TOTAL 0 (LR 2.593, p 0.107), Equity 0, RelativeValue 0, Macro 2 (LR 0.338, p 0.561); none rejected at 5%.
- Hypothetical limits: 142 breach rows over the run (Equity 72, Macro 47, RelativeValue 13, TOTAL 10), no SEVERE; 3 breaches on 2025-12-31 (Macro VaR 101%, Macro gross exposure 119%, RelativeValue gross exposure 107%).

## Status
Complete and tested. Weaknesses: synthetic positions, one year of data and about 1.3 expected backtest exceptions (Kupiec has little power), hypothetical limits tuned after seeing the data, full-sample z-score that inflates with its own outlier, and a cash reconciliation that shares the trades table with the thing it checks. See README Limits.
