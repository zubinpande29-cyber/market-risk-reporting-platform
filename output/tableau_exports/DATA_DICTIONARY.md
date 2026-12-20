# Tableau extract data dictionary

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
