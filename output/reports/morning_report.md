# Morning market risk report

**Report date:** 2025-12-31 (latest session in the saved data)  
**Data:** real Yahoo Finance adjusted closes; positions and trades are SYNTHETIC; limits are HYPOTHETICAL.

**Data-quality status:** PASS (all 8 checks)

## VaR and ES (99%, 1 day, historical simulation, USD)

| Level | VaR 99% | ES 99% | Window (returns) |
|---|---|---|---|
| Equity | 61,355 | 70,267 | 249 |
| Macro | 75,964 | 95,558 | 249 |
| RelativeValue | 86,300 | 110,620 | 249 |
| TOTAL | 77,964 | 85,124 | 249 |

## Top contributors

Desk component ES (sums to TOTAL ES):

| Desk | Component ES | Share of total ES | Incremental VaR |
|---|---|---|---|
| Macro | 47,866 | 56.2% | -39,224 |
| RelativeValue | 45,179 | 53.1% | 15,287 |
| Equity | -7,921 | -9.3% | 14,400 |

Top 5 symbols by component ES (desks netted):

| Symbol | Net market value | Component ES |
|---|---|---|
| UNH | -897,365 | 40,397 |
| QQQ | 1,916,264 | 21,515 |
| GOOGL | 1,223,634 | 21,280 |
| V | 922,127 | 11,865 |
| NVDA | 94,742 | 5,333 |

## Limit status (hypothetical limits)

| Desk | Limit type | Value | Limit | Utilization | Status |
|---|---|---|---|---|---|
| Equity | var_99 | 61,355 | 90,000 | 68% | OK |
| Equity | gross_exposure | 5,189,666 | 5,500,000 | 94% | WARN |
| Equity | concentration | 25.7% | 30.0% | 86% | OK |
| Macro | var_99 | 75,964 | 75,000 | 101% | BREACH |
| Macro | gross_exposure | 9,554,657 | 8,000,000 | 119% | BREACH |
| Macro | concentration | 21.3% | 25.0% | 85% | OK |
| RelativeValue | var_99 | 86,300 | 95,000 | 91% | WARN |
| RelativeValue | gross_exposure | 8,018,557 | 7,500,000 | 107% | BREACH |
| RelativeValue | concentration | 11.5% | 20.0% | 57% | OK |
| TOTAL | var_99 | 77,964 | 120,000 | 65% | OK |

Breaches on 2025-12-31: 3. Breaches over the whole run: 142.

## Data-quality checks

| Check | Status | Failures | Rows checked | Severity |
|---|---|---|---|---|
| missing_prices | PASS | 0 | 5000 | critical |
| stale_marks | PASS | 0 | 5000 | high |
| outlier_return_abs | PASS | 0 | 4980 | high |
| outlier_return_zscore | PASS | 0 | 4980 | medium |
| position_price_coverage | PASS | 0 | 14838 | critical |
| duplicate_trades | PASS | 0 | 7500 | high |
| position_ledger_recon | PASS | 0 | 15000 | critical |
| cash_inventory_recon | PASS | 0 | 750 | critical |

## Backtest (Kupiec, 99%)

| Level | Days | Exceptions | Expected | p-value | Result |
|---|---|---|---|---|---|
| Equity | 129 | 0 | 1.29 | 0.107 | do not reject at 5% |
| Macro | 129 | 2 | 1.29 | 0.561 | do not reject at 5% |
| RelativeValue | 129 | 0 | 1.29 | 0.107 | do not reject at 5% |
| TOTAL | 129 | 0 | 1.29 | 0.107 | do not reject at 5% |
