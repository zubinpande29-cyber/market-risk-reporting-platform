"""One command end to end: python3 run_pipeline.py [--strict]
ingest -> data quality -> VaR/ES/backtest -> limits -> reports, exports, dashboard.
Outputs go to output/ (re-created each run). Prints a JSON metrics block."""
import argparse
import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from mrp import dq, ingest, limits, report, risk  # noqa: E402


def run(out_dir=ROOT / "output", data_dir=ingest.DATA):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    db = out / "risk_platform.sqlite"
    counts = ingest.build_database(db, data_dir)
    conn = sqlite3.connect(db)
    dq_df = dq.run_checks(conn)
    var_df, comp_df = risk.compute_risk(conn)
    pnl = risk.realised_holding_pnl(conn)
    bt, ks = risk.backtest(var_df, pnl)
    util, breaches = limits.compute_limits(conn, var_df)
    for name, df in [("var_es", var_df), ("component_risk", comp_df), ("limit_utilization", util),
                     ("breach_log", breaches), ("backtest_daily", bt), ("backtest_kupiec", ks)]:
        df.to_sql(name, conn, if_exists="replace", index=False)
    report.write_exports(out / "tableau_exports", var_df, comp_df, util, breaches, bt, ks, dq_df)
    latest = report.morning_report(out / "reports", conn, var_df, comp_df, util, breaches, ks, dq_df)
    report.dashboard(out / "dashboard.png", var_df, comp_df, util, bt, dq_df)
    conn.commit()
    conn.close()
    tot = var_df[(var_df.level == "TOTAL") & (var_df.date == latest)].iloc[0]
    metrics = {
        "run_date": dt.date.today().isoformat(), "latest_session": latest, "table_rows": counts,
        "dq_checks": len(dq_df), "dq_failures": int((dq_df.status == "FAIL").sum()),
        "var_dates": int(var_df.date.nunique()), "first_var_date": var_df.date.min(),
        "latest_total_var_99_usd": round(float(tot.var_99), 2), "latest_total_es_99_usd": round(float(tot.es_99), 2),
        "kupiec": ks.round(4).to_dict("records"),
        "limit_breach_rows": int(len(breaches)), "breach_rows_by_desk_and_type": {
            f"{k[0]}|{k[1]}": int(v) for k, v in breaches.groupby(["desk", "limit_type"]).size().items()},
        "severe_rows": int((breaches.severity == "high").sum()),
        "latest_day_breaches": int((breaches.date == latest).sum()),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="exit 1 if any data-quality check fails")
    args = ap.parse_args()
    m = run()
    print(json.dumps(m, indent=2))
    sys.exit(1 if args.strict and m["dq_failures"] else 0)
