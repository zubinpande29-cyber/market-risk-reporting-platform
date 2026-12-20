import shutil
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mrp import ingest  # noqa: E402


@pytest.fixture(scope="session")
def clean_db(tmp_path_factory):
    p = tmp_path_factory.mktemp("clean") / "clean.sqlite"
    ingest.build_database(p)
    return p


@pytest.fixture()
def temp_conn(clean_db, tmp_path):
    """A throwaway copy of the clean database that a test may corrupt."""
    p = tmp_path / "copy.sqlite"
    shutil.copy(clean_db, p)
    conn = sqlite3.connect(p)
    yield conn
    conn.close()
