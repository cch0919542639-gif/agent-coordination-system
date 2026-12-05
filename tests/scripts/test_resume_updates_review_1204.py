"""Independent synthetic checks for interrupted update recovery."""
import os
import sqlite3
import sys
from pathlib import Path
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_resume_updates import source, opened

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows user DPAPI and OS lease')


def test_legacy_claim_adopts_provably_unsent_updates(source):
    session = opened(source)
    store, record = source
    with sqlite3.connect(store.path) as db:
        db.execute('DELETE FROM team_resume_updates')
    session.close()
    session = opened(source)
    try:
        state = session.snapshot()
        assert [x['id'] for x in state['update_attempts']] == ['first', 'second']
        assert state['summary']['status'] == 'pending'
    finally:
        session.close()
