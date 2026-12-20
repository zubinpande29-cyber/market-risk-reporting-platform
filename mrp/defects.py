"""Defect injectors for the data-quality proof. Each corrupts a throwaway database connection."""


def _sym_date(conn):
    return "MSFT", conn.execute("SELECT price_date FROM prices WHERE symbol='MSFT' ORDER BY price_date LIMIT 1 OFFSET 100").fetchone()[0]


def inject_missing(conn):
    s, d = _sym_date(conn)
    conn.execute("DELETE FROM prices WHERE symbol=? AND price_date=?", (s, d))


def inject_stale(conn):
    dates = [r[0] for r in conn.execute("SELECT price_date FROM prices WHERE symbol='MSFT' ORDER BY price_date LIMIT 6 OFFSET 50")]
    px = conn.execute("SELECT close FROM prices WHERE symbol='MSFT' AND price_date=?", (dates[0],)).fetchone()[0]
    conn.executemany("UPDATE prices SET close=? WHERE symbol='MSFT' AND price_date=?", [(px, d) for d in dates])


def inject_outlier_abs(conn):
    s, d = _sym_date(conn)
    conn.execute("UPDATE prices SET close=close*1.6 WHERE symbol=? AND price_date=?", (s, d))


def inject_outlier_z(conn):
    s, d = _sym_date(conn)   # +28%: below the 30% absolute threshold but above 10 sigma (a +25% move scores 9.9 and would slip through)
    conn.execute("UPDATE prices SET close=close*1.28 WHERE symbol=? AND price_date=?", (s, d))


def inject_coverage(conn):
    conn.execute("INSERT INTO positions VALUES ('2025-03-03','Equity','ZZZZ',100)")


def inject_duplicate(conn):
    conn.execute("""INSERT INTO trades (trade_id, trade_date, desk_id, symbol, quantity, execution_price, fee)
                    SELECT 999999, trade_date, desk_id, symbol, quantity, execution_price, fee FROM trades WHERE trade_id=10""")


def inject_position_break(conn):
    conn.execute("UPDATE positions SET quantity=quantity+10 WHERE position_date='2025-06-02' AND desk_id='Macro' AND symbol='SPY'")


def inject_cash_break(conn):
    # a stray position quantity: the position-based P&L no longer equals the cash-plus-inventory ledger
    # (note: a defect in the trades table itself, e.g. a wrong fee, feeds both sides and is NOT caught by this check)
    conn.execute("UPDATE positions SET quantity=quantity-25 WHERE position_date='2025-04-01' AND desk_id='Equity' AND symbol='AAPL'")


CASES = [
    ("missing_prices", inject_missing), ("stale_marks", inject_stale),
    ("outlier_return_abs", inject_outlier_abs), ("outlier_return_zscore", inject_outlier_z),
    ("position_price_coverage", inject_coverage), ("duplicate_trades", inject_duplicate),
    ("position_ledger_recon", inject_position_break), ("cash_inventory_recon", inject_cash_break),
]
