"""Risk layer: historical-simulation VaR and ES, component ES, incremental VaR, Kupiec backtest.

Method, per date t and per desk (and TOTAL = all desks):
  * take positions held at the close of t, valued at the close of t (market value per symbol);
  * apply the last `window` daily simple returns observed up to and including t (never later);
  * the resulting scenario P&L vector gives VaR and ES (99%, 1 day), as positive loss numbers.
VaR = k-th worst loss, k = ceil(0.01 * n). ES = mean of the k worst losses.
"""
import math

import numpy as np
import pandas as pd
from scipy import stats

CONF = 0.99
MIN_OBS = 120      # first VaR date needs this many returns
MAX_WINDOW = 250   # rolling window cap


def var_es(pnl, conf=CONF):
    pnl = np.asarray(pnl, dtype=float)
    k = max(1, math.ceil(round((1 - conf) * len(pnl), 10)))
    losses = np.sort(-pnl)[::-1]
    return losses[k - 1], losses[:k].mean()


def load_inputs(conn):
    px = pd.read_sql("SELECT * FROM prices", conn).pivot(index="price_date", columns="symbol", values="close").sort_index()
    px = px.ffill()
    pos = pd.read_sql("SELECT * FROM positions", conn)
    return px, pos


def market_values(px, pos):
    """dict desk -> DataFrame(date x symbol) of market value at each date's close."""
    out = {}
    for desk, g in pos.groupby("desk_id"):
        q = g.pivot(index="position_date", columns="symbol", values="quantity").reindex(index=px.index, columns=px.columns).fillna(0.0)
        out[desk] = q * px
    return out


def compute_risk(conn, min_obs=MIN_OBS, max_window=MAX_WINDOW):
    px, pos = load_inputs(conn)
    mv = market_values(px, pos)
    desks = sorted(mv)
    ret = px.pct_change().fillna(0.0)
    dates = list(px.index)
    rows, comp_rows = [], []
    for i in range(min_obs, len(dates)):          # ret row i is the return of dates[i]; window ends at i (inclusive)
        d = dates[i]
        R = ret.iloc[max(1, i - max_window + 1): i + 1].values       # (n, symbols)
        scen = {desk: R @ mv[desk].iloc[i].values for desk in desks}
        total = sum(scen.values())
        scen["TOTAL"] = total
        n = len(total)
        for name, s in scen.items():
            v, e = var_es(s)
            rows.append((d, name, v, e, n))
        # component ES: average desk P&L over the scenarios that form the total's ES tail (sums exactly to total ES)
        k = max(1, math.ceil(round((1 - CONF) * n, 10)))
        tail = np.argsort(total)[:k]
        v_tot, e_tot = var_es(total)
        for desk in desks:
            comp_es = -scen[desk][tail].mean()
            v_ex, _ = var_es(total - scen[desk])
            comp_rows.append((d, desk, comp_es, comp_es / e_tot if e_tot else np.nan, v_tot - v_ex))
    var_df = pd.DataFrame(rows, columns=["date", "level", "var_99", "es_99", "n_obs"])
    comp_df = pd.DataFrame(comp_rows, columns=["date", "desk", "component_es_99", "share_of_total_es", "incremental_var_99"])
    return var_df, comp_df


def realised_holding_pnl(conn):
    """Daily P&L of positions held from the prior close to this close (no trading P&L), per desk and TOTAL."""
    px, pos = load_inputs(conn)
    mv = market_values(px, pos)
    ret = px.pct_change().fillna(0.0)
    pnl = pd.DataFrame({desk: (m.shift(1).fillna(0.0) * ret).sum(axis=1) for desk, m in mv.items()})
    pnl["TOTAL"] = pnl.sum(axis=1)
    return pnl


def kupiec_pof(n, x, p=1 - CONF):
    """Kupiec proportion-of-failures likelihood-ratio test. Returns (LR, p_value)."""
    if n <= 0:
        return float("nan"), float("nan")
    phat = x / n
    def ll(q):
        a = (n - x) * math.log(1 - q) if n - x else 0.0
        b = x * math.log(q) if x else 0.0
        return a + b
    lr = -2.0 * (ll(p) - ll(phat))
    lr = max(lr, 0.0)
    return lr, float(stats.chi2.sf(lr, 1))


def backtest(var_df, pnl):
    """Exception on date t when realised P&L(t) < -VaR(t-1), VaR(t-1) built only from data to t-1."""
    rows = []
    for level, g in var_df.groupby("level"):
        g = g.sort_values("date").set_index("date")
        prev = g.var_99.shift(1)
        df = pd.DataFrame({"var_prev_day": prev, "pnl": pnl[level].reindex(g.index)}).dropna()
        df["exception"] = (df.pnl < -df.var_prev_day).astype(int)
        df["rolling_60d_exceptions"] = df.exception.rolling(60, min_periods=1).sum().astype(int)
        df["level"] = level
        rows.append(df.reset_index().rename(columns={"index": "date"}))
    bt = pd.concat(rows, ignore_index=True)
    bt = bt.rename(columns={bt.columns[0]: "date"}) if bt.columns[0] != "date" else bt
    summ = []
    for level, g in bt.groupby("level"):
        n, x = len(g), int(g.exception.sum())
        lr, pv = kupiec_pof(n, x)
        summ.append((level, n, x, n * (1 - CONF), lr, pv, "REJECT at 5%" if pv < 0.05 else "do not reject at 5%"))
    ks = pd.DataFrame(summ, columns=["level", "n_days", "exceptions", "expected_exceptions", "kupiec_lr", "p_value", "result_5pct"])
    return bt[["date", "level", "pnl", "var_prev_day", "exception", "rolling_60d_exceptions"]], ks


def symbol_component_es(conn, date, max_window=MAX_WINDOW):
    """Component ES by symbol (all desks netted) on `date`; sums to TOTAL ES on that date."""
    px, pos = load_inputs(conn)
    mv = market_values(px, pos)
    i = list(px.index).index(date)
    ret = px.pct_change().fillna(0.0)
    R = ret.iloc[max(1, i - max_window + 1): i + 1].values
    mv_sym = sum(m.iloc[i] for m in mv.values())
    scen = R * mv_sym.values            # (n, symbols)
    total = scen.sum(axis=1)
    k = max(1, math.ceil(round((1 - CONF) * len(total), 10)))
    tail = np.argsort(total)[:k]
    comp = -scen[tail].mean(axis=0)
    return pd.DataFrame({"symbol": px.columns, "net_market_value": mv_sym.values, "component_es_99": comp}) \
        .sort_values("component_es_99", ascending=False).reset_index(drop=True)
