import pytest

from mrp import dq

CLEAN_NAMES = [c[0] for c in dq.CHECKS]


def test_clean_run_has_zero_failures(temp_conn):
    df = dq.run_checks(temp_conn)
    assert len(df) == 8
    assert (df.status == "PASS").all(), df[df.status == "FAIL"]
    assert (df.failure_count == 0).all()


def test_dq_results_table_written(temp_conn):
    dq.run_checks(temp_conn)
    rows = temp_conn.execute("SELECT check_name, status, failure_count, severity FROM dq_results").fetchall()
    assert len(rows) == 8 and {r[3] for r in rows} <= {"critical", "high", "medium"}


from mrp.defects import CASES  # noqa: E402


@pytest.mark.parametrize("check,inject", CASES, ids=[c[0] for c in CASES])
def test_injected_defect_is_caught(temp_conn, check, inject):
    assert dq.failed_checks(dq.run_checks(temp_conn)) == []
    inject(temp_conn)
    temp_conn.commit()
    df = dq.run_checks(temp_conn).set_index("check_name")
    assert df.loc[check, "status"] == "FAIL", df
    assert df.loc[check, "failure_count"] > 0


def test_cases_cover_every_check():
    assert sorted(c for c, _ in CASES) == sorted(CLEAN_NAMES)
