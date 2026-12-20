"""Load saved CSV data into a SQLite database. No foreign keys on purpose, so the
data-quality layer (not the database engine) is what detects bad rows."""
import csv
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

SCHEMA = """
DROP TABLE IF EXISTS desks; DROP TABLE IF EXISTS instruments; DROP TABLE IF EXISTS prices;
DROP TABLE IF EXISTS trades; DROP TABLE IF EXISTS positions; DROP TABLE IF EXISTS dq_results;
CREATE TABLE desks (desk_id TEXT PRIMARY KEY);
CREATE TABLE instruments (symbol TEXT PRIMARY KEY, asset_class TEXT, currency TEXT);
CREATE TABLE prices (price_date TEXT NOT NULL, symbol TEXT NOT NULL, close REAL, PRIMARY KEY(price_date, symbol));
CREATE TABLE trades (trade_id INTEGER PRIMARY KEY, trade_date TEXT, desk_id TEXT, symbol TEXT,
                     quantity INTEGER, execution_price REAL, fee REAL);
CREATE TABLE positions (position_date TEXT NOT NULL, desk_id TEXT NOT NULL, symbol TEXT NOT NULL,
                        quantity INTEGER, PRIMARY KEY(position_date, desk_id, symbol));
CREATE TABLE dq_results (run_date TEXT, check_name TEXT, category TEXT, description TEXT,
                         status TEXT, failure_count INTEGER, rows_checked INTEGER, severity TEXT, detail TEXT);
"""

TABLES = {
    "desks": ("desk_id",),
    "instruments": ("symbol", "asset_class", "currency"),
    "prices": ("price_date", "symbol", "close"),
    "trades": ("trade_id", "trade_date", "desk_id", "symbol", "quantity", "execution_price", "fee"),
    "positions": ("position_date", "desk_id", "symbol", "quantity"),
}


def build_database(db_path, data_dir=DATA):
    """Create db_path from the CSV files in data_dir. Returns row counts per table."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    counts = {}
    for table, cols in TABLES.items():
        with open(Path(data_dir) / f"{table}.csv", newline="") as fh:
            rows = [tuple(r[c] for c in cols) for r in csv.DictReader(fh)]
        marks = ",".join("?" * len(cols))
        conn.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
        counts[table] = len(rows)
    conn.commit()
    conn.close()
    return counts
