"""
test_discovery_perf.py -- BACK-PERFORMANCE-4: Discovery cold-path optimisations.

Tests:
1. test_taste_ranked_page_uses_direct_query_no_cte
   SQL does NOT contain the CTE barrier (`WITH ranked AS`).

(Fix 3 — swipe-time async taste-cache warm — rolled back 2026-05-27 due to
pytest-django connection-pool race; investigation deferred.)
"""
from unittest.mock import patch
import numpy as np


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fake_vec(seed=0):
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(384)
    return (v / np.linalg.norm(v)).tolist()


# ---------------------------------------------------------------------------
# Fix 1 — CTE removed from taste_ranked_page
# ---------------------------------------------------------------------------

class TestTasteRankedPageNoCTE:
    """taste_ranked_page SQL must NOT contain a WITH ranked AS CTE."""

    def test_taste_ranked_page_uses_direct_query_no_cte(self):
        """Executed SQL does not contain the CTE pattern 'WITH ranked AS'."""
        from apps.recommendation import engine

        v_taste = _fake_vec()
        executed_sqls = []

        class _FakeCursor:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def execute(self, sql, params=None):
                executed_sqls.append(sql)

            def fetchall(self):
                return []

            @property
            def description(self):
                return []

        class _FakeConnection:
            def cursor(self):
                return _FakeCursor()

        with patch('apps.recommendation.engine_db.connection', _FakeConnection()):
            engine.taste_ranked_page(
                v_taste=v_taste,
                exclude_ids=[],
                limit=12,
                offset=0,
            )

        # Filter out internal introspection queries (information_schema.columns check
        # performed by _build_select_columns) — we only care about the ranking query.
        ranking_sqls = [s for s in executed_sqls if 'canonical_v2_buildings' in s and 'information_schema' not in s]
        assert len(ranking_sqls) == 1, (
            f'Expected exactly 1 ranking SQL call, got {len(ranking_sqls)}.\n'
            f'All executed SQL: {executed_sqls}'
        )
        sql = ranking_sqls[0]
        assert 'WITH ranked AS' not in sql, (
            f'CTE pattern "WITH ranked AS" found in SQL — top-K push-down not applied.\n'
            f'SQL: {sql}'
        )
        # Confirm ORDER BY and LIMIT are present (the push-down requires both).
        assert 'ORDER BY' in sql, 'ORDER BY missing from SQL'
        assert 'LIMIT' in sql, 'LIMIT missing from SQL'
        assert 'is_publishable = true' in sql, 'is_publishable gate missing'


# ---------------------------------------------------------------------------
# Fix 3 — async warm taste thread: ROLLED BACK 2026-05-27
# Reason: spawning a daemon thread that calls connections.close_all() in
# pytest-django context cascades InterfaceError("connection already closed")
# across 24+ swipe-touching tests. Root cause investigation deferred. Fix 1
# (CTE removal) and Fix 2 (recent-50 cap) provide 2/3 of the Discovery cold
# latency win without the threading machinery.
