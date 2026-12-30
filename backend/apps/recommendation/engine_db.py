"""
engine_db.py -- buildings-DB access shared by the engine_* modules.

Connection proxy, schema probe, row helpers, and the lock and thread-local that
more than one engine_* module uses. Re-exported (in part) by engine.py.
"""
import threading
import numpy as np
from django.db import connections as _connections

from .engine_vecmath import _finite_unit_vector, _parse_embedding_text


class _EngineConnectionProxy:
    """Thread-local-safe proxy for connections['buildings'].

    All raw SQL in the engine_* modules queries canonical_v2_buildings (Make DB owned).
    Re-resolves connections['buildings'] on every attribute access so
    background threads get their own thread-local wrapper.
    """

    def __getattr__(self, name):
        return getattr(_connections['buildings'], name)


connection = _EngineConnectionProxy()


# gthread (PERF-ROUND2): request threads in one worker share the two dict caches (building
# embeddings, centroids). Single dict ops are GIL-atomic, but check-then-act sequences (FIFO
# evict, clear-at-20, `in` then `[]`) are not -- serialise the compound mutations.
_cache_lock = threading.Lock()
_AVAILABLE_COLUMNS = None                  # frozenset of column names in canonical_v2_buildings; None = not yet probed


# Per-thread telemetry storage (Finding #17).
# Previously module-level globals; concurrent gunicorn threads would corrupt each
# other's stats. threading.local() gives each request-thread its own copy so reads
# always reflect the call made on THIS thread, not a concurrent request's call.
_telemetry = threading.local()             # attrs: embedding_call_stats, clustering_stats


# ── Schema-probe helpers ──────────────────────────────────────────────────────

def _get_available_columns():
    """Probe canonical_v2_buildings columns once at first successful call. Module-cached
    for process lifetime after a successful probe. Used to build forward-compatible
    SELECT clauses that gracefully degrade when optional columns (e.g. divisare_*)
    are absent from the dev DB schema.

    Thread-safety: two threads racing here is benign — both would issue the same
    idempotent information_schema query and assign the same frozenset. No lock needed.

    Cache policy: only cached on success. On probe failure (DB unreachable, schema
    not ready, etc.) _AVAILABLE_COLUMNS remains None so the next call retries.
    This avoids permanently poisoning the probe state on a transient startup error.

    Returns frozenset of column names, or None if probe failed (caller treats
    None as "include all optional columns" — legacy fail-loud behavior).
    """
    global _AVAILABLE_COLUMNS
    if _AVAILABLE_COLUMNS is not None:
        return _AVAILABLE_COLUMNS
    try:
        with connection.cursor() as cur:
            cur.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_name = 'canonical_v2_buildings'"
            )
            cols = frozenset(r[0] for r in cur.fetchall())
            if cols:
                _AVAILABLE_COLUMNS = cols
            return _AVAILABLE_COLUMNS
    except Exception:
        # Probe failed — return None; caller will include all optional columns
        # (matches pre-robustness legacy behavior: fail-loud on next real SELECT).
        return None


def _build_select_columns(required, optional=()):
    """Build a comma-separated column list for SELECT.

    `required` columns are always included. `optional` columns are filtered
    against the DB schema (only included when the probe found them present).
    When the probe returns None (failed or schema empty), all candidates are
    included so the real SQL query fails loudly — same as pre-robustness behavior.

    Security note: column names in `cols` come from information_schema (DB-provided
    identifiers) filtered against the caller-supplied `optional` whitelist. No user
    input flows into the SELECT clause; SQL injection is not a concern here.
    """
    cols = _get_available_columns()
    if cols is None:
        # Probe failed or not yet available — include everything (legacy behavior,
        # fail-loud on real SELECT if column absent).
        return ', '.join(list(required) + list(optional))
    # Include all required; filter optional by availability.
    actual = list(required) + [c for c in optional if c in cols]
    return ', '.join(actual)


def clear_available_columns_cache():
    """Reset the schema-probe cache (for testing). Forces re-probe on next call."""
    global _AVAILABLE_COLUMNS
    _AVAILABLE_COLUMNS = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _dictfetchall(cursor):
    """Return all rows from cursor as list of dicts."""
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


def _fetch_rows_binary(sql, params):
    """Run a read-only query on the buildings connection with BINARY result format.

    Django's cursor is a psycopg ClientCursor, which cannot return binary
    results, so a plain psycopg.Cursor (server-side binding) is opened on the
    same pooled connection. Used to pull embeddings as float4[] without the
    ~5x text-encoding blow-up of vector::text. Params use normal %s placeholders.
    """
    import psycopg
    with connection.cursor():            # makes sure the connection is open
        raw = psycopg.Cursor(connection.connection)
        try:
            raw.execute(sql, params, binary=True, prepare=False)
            return raw.fetchall()
        finally:
            raw.close()


def _parse_binary_embedding(raw):
    """float4[] (binary fetch) or legacy vector text -> unit vector, or None."""
    if raw is None:
        return None
    if isinstance(raw, str):
        return _parse_embedding_text(raw)
    return _finite_unit_vector(np.asarray(raw, dtype=np.float64))
