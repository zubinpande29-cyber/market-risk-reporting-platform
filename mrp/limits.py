"""Limit monitoring. ALL LIMITS BELOW ARE HYPOTHETICAL: round numbers chosen by the author after
looking at the range of the synthetic desks' risk and exposure. They are not any firm's limits."""
import pandas as pd

from . import risk

LIMITS = {   # desk -> hypothetical limits (USD for var and gross, share for concentration)
    "Equity":        {"var_99": 90_000, "gross_exposure": 5_500_000, "concentration": 0.30},
    "Macro":         {"var_99": 75_000, "gross_exposure": 8_000_000, "concentration": 0.25},
    "RelativeValue": {"var_99": 95_000, "gross_exposure": 7_500_000, "concentration": 0.20},
    "TOTAL":         {"var_99": 120_000},
}
WARN_AT = 0.90      # utilization at or above this: WARN
BREACH_AT = 1.00    # at or above: BREACH (severity medium)
SEVERE_AT = 1.25    # at or above: SEVERE (severity high)


def status_for(util):
    if util >= SEVERE_AT:
        return "SEVERE"
    if util >= BREACH_AT:
        return "BREACH"
    if util >= WARN_AT:
        return "WARN"
    return "OK"


def compute_limits(conn, var_df, limits=LIMITS):
    px, pos = risk.load_inputs(conn)
    mv = risk.market_values(px, pos)
    dates = sorted(var_df.date.unique())
    rows = []
    for desk, lim in limits.items():
        v = var_df[var_df.level == desk].set_index("date").var_99
        for d in dates:
            rows.append((d, desk, "var_99", float(v[d]), lim["var_99"]))
        if desk in mv:
            gross = mv[desk].abs().sum(axis=1)
            conc = mv[desk].abs().max(axis=1) / gross
            for d in dates:
                rows.append((d, desk, "gross_exposure", float(gross[d]), lim["gross_exposure"]))
                rows.append((d, desk, "concentration", float(conc[d]), lim["concentration"]))
    util = pd.DataFrame(rows, columns=["date", "desk", "limit_type", "value", "limit"])
    util["utilization"] = util.value / util.limit
    util["status"] = util.utilization.map(status_for)
    breaches = util[util.status.isin(["BREACH", "SEVERE"])].copy()
    breaches["severity"] = breaches.status.map({"BREACH": "medium", "SEVERE": "high"})
    breaches = breaches[["date", "desk", "limit_type", "limit", "value", "utilization", "severity"]] \
        .sort_values(["date", "desk", "limit_type"]).reset_index(drop=True)
    return util, breaches
