import math
import shutil
import sqlite3

import numpy as np
import pandas as pd
import pytest

from mrp import limits, risk


@pytest.fixture(scope="module")
def results(clean_db):
    conn = sqlite3.connect(clean_db)
    var_df, comp_df = risk.compute_risk(conn)
    pnl = risk.realised_holding_pnl(conn)
    bt, ks = risk.backtest(var_df, pnl)
    return conn, var_df, comp_df, bt, ks


def test_var_es_by_hand():
    pnl = np.arange(-100, 100, dtype=float)       # 200 values, k = 2
    v, e = risk.var_es(pnl)
    assert v == 99 and e == 99.5                  # worst losses are 100 and 99


def test_es_not_below_var(results):
    _, var_df, *_ = results
    assert (var_df.es_99 >= var_df.var_99 - 1e-9).all() and (var_df.var_99 > 0).all()


def test_kupiec_known_values():
    lr, p = risk.kupiec_pof(100, 1)
    assert lr == pytest.approx(0.0, abs=1e-9) and p == pytest.approx(1.0)
    lr, p = risk.kupiec_pof(250, 0)
    assert lr == pytest.approx(-2 * 250 * math.log(0.99))
    assert 0.0 < p < 0.05


def test_no_lookahead(clean_db, tmp_path):
    """Changing prices after date T must not change VaR at or before T."""
    p = tmp_path / "la.sqlite"
    shutil.copy(clean_db, p)
    conn = sqlite3.connect(p)
    base, _ = risk.compute_risk(conn)
    cut = "2025-09-30"
    conn.execute("UPDATE prices SET close=close*(1+0.05*((rowid%7)-3)) WHERE price_date > ?", (cut,))
    conn.commit()
    changed, _ = risk.compute_risk(conn)
    a = base[base.date <= cut].reset_index(drop=True)
    b = changed[changed.date <= cut].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)
    assert not base[base.date > cut].var_99.round(2).equals(changed[changed.date > cut].var_99.round(2))


def test_component_es_sums_to_total(results):
    _, var_df, comp_df, *_ = results
    s = comp_df.groupby("date").component_es_99.sum()
    t = var_df[var_df.level == "TOTAL"].set_index("date").es_99
    assert np.allclose(s.values, t.reindex(s.index).values)


def test_symbol_component_es_sums_to_total(results):
    conn, var_df, *_ = results
    d = var_df.date.max()
    s = risk.symbol_component_es(conn, d).component_es_99.sum()
    assert s == pytest.approx(var_df[(var_df.level == "TOTAL") & (var_df.date == d)].es_99.iloc[0])


def test_backtest_uses_prior_day_var(results):
    _, var_df, _, bt, ks = results
    g = bt[bt.level == "TOTAL"].iloc[0]
    v = var_df[var_df.level == "TOTAL"].sort_values("date")
    assert g.var_prev_day == pytest.approx(v.var_99.iloc[0])      # first backtest row uses first VaR date
    assert (bt.exception == (bt.pnl < -bt.var_prev_day).astype(int)).all()
    assert (ks.exceptions == bt.groupby("level").exception.sum().reindex(ks.level).values).all()


def test_limit_status_bands():
    assert [limits.status_for(u) for u in (0.5, 0.9, 1.0, 1.25)] == ["OK", "WARN", "BREACH", "SEVERE"]


def test_limits_and_breach_log(results):
    conn, var_df, *_ = results
    util, breaches = limits.compute_limits(conn, var_df)
    assert set(util.limit_type) == {"var_99", "gross_exposure", "concentration"}
    assert (util.utilization == util.value / util.limit).all()
    assert (breaches.utilization >= 1).all() and set(breaches.severity) <= {"medium", "high"}
    assert len(breaches) == int((util.utilization >= 1).sum())
    assert list(breaches.columns) == ["date", "desk", "limit_type", "limit", "value", "utilization", "severity"]
