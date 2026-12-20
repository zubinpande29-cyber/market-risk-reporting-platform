"""Data-quality layer. Every check is SQL (sqlite3) plus a little Python, and writes one
row per check into dq_results with status, failure count, rows checked and severity."""
import datetime as dt
import sqlite3

import numpy as np
import pandas as pd

STALE_RUN_DAYS = 5          # same close repeated on this many consecutive sessions
OUTLIER_ABS = 0.30          # absolute one-day return threshold
OUTLIER_Z = 10.0            # z-score threshold (per-symbol full-sample mean and stdev)
LEDGER_TOL = 1e-6           # USD tolerance for the cash-plus-inventory reconciliation


def _scalar(conn, sql):
    return conn.execute(sql).fetchone()[0]


def check_missing_prices(conn):
    sql = """
    WITH cal AS (SELECT DISTINCT price_date FROM prices),
         syms AS (SELECT symbol FROM instruments)
    SELECT COUNT(*) FROM cal CROSS JOIN syms s
    LEFT JOIN prices p ON p.price_date = cal.price_date AND p.symbol = s.symbol
    WHERE p.close IS NULL OR p.close <= 0"""
    n = _scalar(conn, sql)
    total = _scalar(conn, "SELECT (SELECT COUNT(DISTINCT price_date) FROM prices) * (SELECT COUNT(*) FROM instruments)")
    return n, total, "date-symbol cells with no price (or a non-positive price)"


def check_stale_marks(conn, run=STALE_RUN_DAYS):
    lags = " AND ".join(f"close = LAG(close, {k}) OVER w" for k in range(1, run))
    sql = f"""
    SELECT COUNT(*) FROM (
      SELECT symbol, price_date, ({lags}) AS stale FROM prices WINDOW w AS (PARTITION BY symbol ORDER BY price_date)
    ) WHERE stale = 1"""
    n = _scalar(conn, sql)
    return n, _scalar(conn, "SELECT COUNT(*) FROM prices"), f"closes identical to the previous {run - 1} sessions (run of {run}+)"


def _returns(conn):
    p = pd.read_sql("SELECT price_date, symbol, close FROM prices WHERE close > 0", conn)
    wide = p.pivot(index="price_date", columns="symbol", values="close").sort_index()
    return wide.pct_change(fill_method=None).iloc[1:]


def check_outlier_abs(conn):
    r = _returns(conn)
    return int((r.abs() > OUTLIER_ABS).sum().sum()), int(r.notna().sum().sum()), f"|1-day return| > {OUTLIER_ABS:.0%}"


def check_outlier_z(conn):
    r = _returns(conn)
    z = (r - r.mean()) / r.std()
    return int((z.abs() > OUTLIER_Z).sum().sum()), int(r.notna().sum().sum()), f"|z-score of 1-day return| > {OUTLIER_Z:g}"


def check_coverage(conn):
    sql = """SELECT COUNT(*) FROM positions pos
             LEFT JOIN prices p ON p.price_date = pos.position_date AND p.symbol = pos.symbol
             WHERE pos.quantity <> 0 AND (p.close IS NULL OR p.close <= 0)"""
    return _scalar(conn, sql), _scalar(conn, "SELECT COUNT(*) FROM positions WHERE quantity <> 0"), \
        "non-zero positions with no price on the position date"


def check_duplicate_trades(conn):
    sql = """SELECT COALESCE(SUM(c - 1), 0) FROM (
               SELECT COUNT(*) AS c FROM trades
               GROUP BY trade_date, desk_id, symbol, quantity, execution_price, fee HAVING COUNT(*) > 1)"""
    return _scalar(conn, sql), _scalar(conn, "SELECT COUNT(*) FROM trades"), \
        "extra trade rows identical on date, desk, symbol, quantity, price and fee"


def check_position_recon(conn):
    """Positions must equal the cumulative sum of trades (zero opening inventory)."""
    sql = """
    WITH keys AS (SELECT position_date AS d, desk_id, symbol FROM positions
                  UNION SELECT trade_date, desk_id, symbol FROM trades),
    daily AS (SELECT trade_date AS d, desk_id, symbol, SUM(quantity) AS q FROM trades GROUP BY 1, 2, 3),
    ledger AS (
      SELECT k.d, k.desk_id, k.symbol,
             SUM(COALESCE(dl.q, 0)) OVER (PARTITION BY k.desk_id, k.symbol ORDER BY k.d) AS led_qty
      FROM keys k LEFT JOIN daily dl ON dl.d = k.d AND dl.desk_id = k.desk_id AND dl.symbol = k.symbol)
    SELECT COUNT(*) FROM ledger l
    LEFT JOIN positions p ON p.position_date = l.d AND p.desk_id = l.desk_id AND p.symbol = l.symbol
    WHERE COALESCE(p.quantity, 0) <> l.led_qty"""
    return _scalar(conn, sql), _scalar(conn, "SELECT COUNT(*) FROM positions"), \
        "desk-symbol-date positions that differ from cumulative trades"


def check_cash_inventory(conn):
    """Desk equity from the cash-plus-inventory ledger must equal cumulative P&L from the position tables."""
    pr = pd.read_sql("SELECT * FROM prices", conn).pivot(index="price_date", columns="symbol", values="close").sort_index()
    pos = pd.read_sql("SELECT * FROM positions", conn)
    tr = pd.read_sql("SELECT * FROM trades", conn)
    dates = list(pr.index)
    breaks, rows = 0, 0
    for desk in sorted(pos.desk_id.unique()):
        q = pos[pos.desk_id == desk].pivot(index="position_date", columns="symbol", values="quantity").reindex(dates)
        q = q.fillna(0.0)
        px = pr.reindex(columns=q.columns)
        t = tr[tr.desk_id == desk].copy()
        # ledger: cash = -sum(q * px + fee); inventory from trades, marked at close
        t["cash"] = -(t.quantity * t.execution_price + t.fee)
        cash = t.groupby("trade_date").cash.sum().reindex(dates).fillna(0.0).cumsum()
        inv_q = t.groupby(["trade_date", "symbol"]).quantity.sum().unstack().reindex(index=dates, columns=q.columns).fillna(0.0).cumsum()
        ledger_equity = cash + (inv_q * px).fillna(0.0).sum(axis=1)
        # position-table P&L: holding P&L on prior position + execution P&L - fees
        prior = q.shift(1).fillna(0.0)
        hold = (prior * (px - px.shift(1))).fillna(0.0).sum(axis=1)
        tq = t.groupby(["trade_date", "symbol"]).quantity.sum().unstack().reindex(index=dates, columns=q.columns).fillna(0.0)
        tc = (t.assign(c=t.quantity * t.execution_price).groupby(["trade_date", "symbol"]).c.sum()
              .unstack().reindex(index=dates, columns=q.columns).fillna(0.0))
        exe = (tq * px - tc).fillna(0.0).sum(axis=1)
        fees = t.groupby("trade_date").fee.sum().reindex(dates).fillna(0.0)
        pnl_equity = (hold + exe - fees).cumsum()
        diff = (ledger_equity - pnl_equity).abs()
        breaks += int((diff > LEDGER_TOL).sum())
        rows += len(diff)
    return breaks, rows, "desk-days where cash-plus-inventory equity differs from cumulative position P&L"


# name, category, severity, function
CHECKS = [
    ("missing_prices", "completeness", "critical", check_missing_prices),
    ("stale_marks", "timeliness", "high", check_stale_marks),
    ("outlier_return_abs", "validity", "high", check_outlier_abs),
    ("outlier_return_zscore", "validity", "medium", check_outlier_z),
    ("position_price_coverage", "completeness", "critical", check_coverage),
    ("duplicate_trades", "uniqueness", "high", check_duplicate_trades),
    ("position_ledger_recon", "reconciliation", "critical", check_position_recon),
    ("cash_inventory_recon", "reconciliation", "critical", check_cash_inventory),
]


def run_checks(conn, run_date=None):
    """Run all checks, replace dq_results contents, return them as a DataFrame."""
    run_date = run_date or dt.date.today().isoformat()
    conn.execute("DELETE FROM dq_results")
    out = []
    for name, cat, sev, fn in CHECKS:
        try:
            n, total, desc = fn(conn)
            status, detail = ("PASS" if n == 0 else "FAIL"), ""
        except Exception as exc:  # a crashing check must never look like a pass
            n, total, desc, status, detail = -1, 0, "check raised an error", "FAIL", repr(exc)
        out.append((run_date, name, cat, desc, status, int(n), int(total), sev, detail))
    conn.executemany("INSERT INTO dq_results VALUES (?,?,?,?,?,?,?,?,?)", out)
    conn.commit()
    return pd.read_sql("SELECT * FROM dq_results", conn)


def failed_checks(df):
    return df[df.status == "FAIL"].check_name.tolist()
