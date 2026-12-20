import json

import run_pipeline


def test_pipeline_end_to_end(tmp_path):
    m = run_pipeline.run(out_dir=tmp_path)
    assert m["dq_failures"] == 0 and m["dq_checks"] == 8
    for f in ["reports/morning_report.csv", "reports/morning_report.md", "dashboard.png", "metrics.json",
              "tableau_exports/risk_long.csv", "tableau_exports/limit_utilization_long.csv",
              "tableau_exports/breach_log.csv", "tableau_exports/dq_results.csv", "tableau_exports/DATA_DICTIONARY.md"]:
        assert (tmp_path / f).stat().st_size > 0, f
    assert json.loads((tmp_path / "metrics.json").read_text())["latest_session"] == "2025-12-31"
    text = (tmp_path / "reports/morning_report.md").read_text()
    assert "SYNTHETIC" in text and "HYPOTHETICAL" in text


def test_no_em_dashes_in_source():
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    for p in list(root.rglob("*.py")) + list(root.glob("*.md")):
        assert "\u2014" not in p.read_text(), p
