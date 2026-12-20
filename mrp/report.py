"""Morning report, Tableau-ready extracts and a static matplotlib dashboard."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from . import risk

DICTIONARY = """# Tableau extract data dictionary

All files are tidy long format (one measurement per row). Dates are ISO text (YYYY-MM-DD) and amounts are USD.
Prices are real Yahoo Finance adjusted closes; positions and trades are SYNTHETIC; limits are HYPOTHETICAL.
Everything here is loaded into Tableau Public by hand; no workbook is included.

| File | Columns |
|---|---|
| risk_long.csv | date; level (desk name or TOTAL); metric (var_99 = 99% 1-day historical VaR, es_99 = 99% 1-day ES, both positive loss numbers); value_usd; n_obs (returns in the window) |
| component_risk_long.csv | date; desk; metric (component_es_99 = desk share of TOTAL ES, sums to TOTAL es_99; incremental_var_99 = TOTAL VaR minus VaR of the book without this desk; share_of_total_es = component_es_99 / TOTAL es_99); value |
| limit_utilization_long.csv | date; desk; limit_type (var_99, gross_exposure, concentration); value; limit (hypothetical); utilization (value / limit); status (OK, WARN >= 90%, BREACH >= 100%, SEVERE >= 125%) |
| breach_log.csv | date; desk; limit_type; limit; value; utilization; severity (medium for BREACH, high for SEVERE) |
| backtest_daily.csv | date; level; pnl (holding P&L of the prior-close positions, synthetic positions on real prices); var_prev_day (VaR known at the prior close); exception (1 if pnl < -var_prev_day); rolling_60d_exceptions |
| backtest_kupiec.csv | level; n_days; exceptions; expected_exceptions; kupiec_lr; p_value; result_5pct |
| dq_results.csv | run_date; check_name; category; description; status (PASS or FAIL); failure_count; rows_checked; severity (critical, high, medium); detail |
"""


def long_risk(var_df):
    return var_df.melt(id_vars=["date", "level", "n_obs"], value_vars=["var_99", "es_99"],
                       var_name="metric", value_name="value_usd")[["date", "level", "metric", "value_usd", "n_obs"]] \
        .sort_values(["date", "level", "metric"]).reset_index(drop=True)


def long_component(comp_df):
    return comp_df.melt(id_vars=["date", "desk"], var_name="metric", value_name="value") \
        .sort_values(["date", "desk", "metric"]).reset_index(drop=True)


def write_exports(out_dir, var_df, comp_df, util, breaches, bt, ks, dq_df):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "risk_long.csv": long_risk(var_df), "component_risk_long.csv": long_component(comp_df),
        "limit_utilization_long.csv": util, "breach_log.csv": breaches,
        "backtest_daily.csv": bt, "backtest_kupiec.csv": ks, "dq_results.csv": dq_df,
    }
    for name, df in files.items():
        df.round(6).to_csv(out / name, index=False)
    (out / "DATA_DICTIONARY.md").write_text(DICTIONARY)
    return list(files)


def morning_report(report_dir, conn, var_df, comp_df, util, breaches, ks, dq_df):
    rdir = Path(report_dir)
    rdir.mkdir(parents=True, exist_ok=True)
    d = var_df.date.max()
    latest = var_df[var_df.date == d].set_index("level")
    comp = comp_df[comp_df.date == d].set_index("desk")
    lu = util[util.date == d]
    sym = risk.symbol_component_es(conn, d).head(5)
    failed = dq_df[dq_df.status == "FAIL"]
    dq_status = "PASS (all %d checks)" % len(dq_df) if failed.empty else "FAIL: " + ", ".join(failed.check_name)
    rows = [("report_date", "", "", d), ("data_quality_status", "", "", dq_status)]
    for lvl, r in latest.iterrows():
        rows += [("var_es", lvl, "var_99_usd", round(r.var_99, 2)), ("var_es", lvl, "es_99_usd", round(r.es_99, 2))]
    for desk, r in comp.iterrows():
        rows += [("desk_contribution", desk, "component_es_99_usd", round(r.component_es_99, 2)),
                 ("desk_contribution", desk, "share_of_total_es", round(r.share_of_total_es, 4))]
    for _, r in sym.iterrows():
        rows.append(("symbol_contribution", r.symbol, "component_es_99_usd", round(r.component_es_99, 2)))
    for _, r in lu.iterrows():
        rows.append(("limit_status", r.desk, r.limit_type + "_utilization", round(r.utilization, 4)))
        rows.append(("limit_status", r.desk, r.limit_type + "_status", r.status))
    pd.DataFrame(rows, columns=["section", "item", "measure", "value"]).to_csv(rdir / "morning_report.csv", index=False)

    m = ["# Morning market risk report", "",
         f"**Report date:** {d} (latest session in the saved data)  ",
         "**Data:** real Yahoo Finance adjusted closes; positions and trades are SYNTHETIC; limits are HYPOTHETICAL.", "",
         f"**Data-quality status:** {dq_status}", "", "## VaR and ES (99%, 1 day, historical simulation, USD)", "",
         "| Level | VaR 99% | ES 99% | Window (returns) |", "|---|---|---|---|"]
    for lvl, r in latest.iterrows():
        m.append(f"| {lvl} | {r.var_99:,.0f} | {r.es_99:,.0f} | {int(r.n_obs)} |")
    m += ["", "## Top contributors", "", "Desk component ES (sums to TOTAL ES):", "",
          "| Desk | Component ES | Share of total ES | Incremental VaR |", "|---|---|---|---|"]
    for desk, r in comp.sort_values("component_es_99", ascending=False).iterrows():
        m.append(f"| {desk} | {r.component_es_99:,.0f} | {r.share_of_total_es:.1%} | {r.incremental_var_99:,.0f} |")
    m += ["", "Top 5 symbols by component ES (desks netted):", "", "| Symbol | Net market value | Component ES |", "|---|---|---|"]
    for _, r in sym.iterrows():
        m.append(f"| {r.symbol} | {r.net_market_value:,.0f} | {r.component_es_99:,.0f} |")
    m += ["", "## Limit status (hypothetical limits)", "", "| Desk | Limit type | Value | Limit | Utilization | Status |", "|---|---|---|---|---|---|"]
    for _, r in lu.iterrows():
        fmt = (lambda x: f"{x:.1%}") if r.limit_type == "concentration" else (lambda x: f"{x:,.0f}")
        m.append(f"| {r.desk} | {r.limit_type} | {fmt(r.value)} | {fmt(r.limit)} | {r.utilization:.0%} | {r.status} |")
    nb = breaches[breaches.date == d]
    m += ["", f"Breaches on {d}: {len(nb)}. Breaches over the whole run: {len(breaches)}.", "",
          "## Data-quality checks", "", "| Check | Status | Failures | Rows checked | Severity |", "|---|---|---|---|---|"]
    for _, r in dq_df.iterrows():
        m.append(f"| {r.check_name} | {r.status} | {r.failure_count} | {r.rows_checked} | {r.severity} |")
    m += ["", "## Backtest (Kupiec, 99%)", "", "| Level | Days | Exceptions | Expected | p-value | Result |", "|---|---|---|---|---|---|"]
    for _, r in ks.iterrows():
        m.append(f"| {r.level} | {r.n_days} | {r.exceptions} | {r.expected_exceptions:.2f} | {r.p_value:.3f} | {r.result_5pct} |")
    (rdir / "morning_report.md").write_text("\n".join(m) + "\n")
    return d


def dashboard(path, var_df, comp_df, util, bt, dq_df):
    d = var_df.date.max()
    fig, ax = plt.subplots(2, 3, figsize=(17, 9))
    fig.suptitle(f"Market risk dashboard, {d}  |  real prices, SYNTHETIC positions, HYPOTHETICAL limits", fontsize=12)
    x = pd.to_datetime(var_df.date.unique())
    for lvl in ["Equity", "Macro", "RelativeValue", "TOTAL"]:
        g = var_df[var_df.level == lvl]
        ax[0, 0].plot(pd.to_datetime(g.date), g.var_99 / 1e3, label=lvl, lw=2.2 if lvl == "TOTAL" else 1.2)
    ax[0, 0].set_title("99% 1-day VaR (USD thousands)"); ax[0, 0].legend(fontsize=8)
    t = bt[bt.level == "TOTAL"]
    ax[0, 1].plot(pd.to_datetime(t.date), t.pnl / 1e3, lw=1, label="P&L")
    ax[0, 1].plot(pd.to_datetime(t.date), -t.var_prev_day / 1e3, lw=1, label="-VaR (prior day)")
    ex = t[t.exception == 1]
    ax[0, 1].scatter(pd.to_datetime(ex.date), ex.pnl / 1e3, color="red", zorder=3, label="exception")
    ax[0, 1].set_title("TOTAL backtest (USD thousands)"); ax[0, 1].legend(fontsize=8)
    lu = util[(util.date == d) & (util.limit_type == "var_99")]
    colors = {"OK": "#4c78a8", "WARN": "#f2a900", "BREACH": "#d62728", "SEVERE": "#8b0000"}
    ax[0, 2].barh(lu.desk, lu.utilization * 100, color=[colors[s] for s in lu.status])
    ax[0, 2].axvline(100, color="k", ls="--", lw=1); ax[0, 2].set_title("VaR limit utilization, latest (%)")
    c = comp_df[comp_df.date == d]
    ax[1, 0].bar(c.desk, c.component_es_99 / 1e3, color="#4c78a8"); ax[1, 0].set_title("Component ES by desk, latest (USD thousands)")
    ax[1, 0].tick_params(axis="x", labelsize=8)
    u = util[util.limit_type == "var_99"].copy()
    u["breach"] = (u.utilization >= 1).astype(int)
    b = u.groupby("desk").breach.sum()
    ax[1, 1].bar(b.index, b.values, color="#d62728"); ax[1, 1].set_title("Days with VaR utilization >= 100%")
    ax[1, 1].tick_params(axis="x", labelsize=8)
    ax[1, 2].axis("off")
    cell = [[r.check_name, r.status, r.failure_count] for _, r in dq_df.iterrows()]
    tb = ax[1, 2].table(cellText=cell, colLabels=["DQ check", "Status", "Failures"], loc="center")
    tb.auto_set_font_size(False); tb.set_fontsize(9); tb.scale(1, 1.5)
    ax[1, 2].set_title("Data-quality status")
    for a in ax.flat[:2]:
        a.tick_params(axis="x", rotation=30, labelsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)
