"""Prove each data-quality check catches its defect: python3 run_dq_injection.py
For every defect type, copy the clean database, inject one defect, rerun all checks, print the result."""
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from mrp import dq, ingest  # noqa: E402
from mrp.defects import CASES  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as tmp:
        clean = Path(tmp) / "clean.sqlite"
        ingest.build_database(clean)
        c = sqlite3.connect(clean)
        base = dq.run_checks(c)
        c.close()
        print(f"clean run: {int((base.status == 'FAIL').sum())} failing checks of {len(base)}")
        ok = base.status.eq("PASS").all()
        print(f"{'defect injected':26s} {'target check':26s} {'failures':>8s}  also failing")
        for name, inject in CASES:
            p = Path(tmp) / f"{name}.sqlite"
            shutil.copy(clean, p)
            conn = sqlite3.connect(p)
            inject(conn)
            conn.commit()
            df = dq.run_checks(conn).set_index("check_name")
            conn.close()
            caught = df.loc[name, "status"] == "FAIL"
            ok &= caught
            others = ", ".join(n for n in df.index if n != name and df.loc[n, "status"] == "FAIL") or "-"
            print(f"{name:26s} {'CAUGHT' if caught else 'MISSED':26s} {int(df.loc[name, 'failure_count']):8d}  {others}")
        print("ALL DEFECTS CAUGHT AND CLEAN RUN HAS ZERO FAILURES" if ok else "PROOF FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
