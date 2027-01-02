"""Gunicorn config (PERF-MISC-1 item c). Loaded via `-c gunicorn.conf.py` in the CMD of
Dockerfile.aws, where workers/threads/bind/timeout stand.

Pre-warm: each worker imports the URLconf, then loads vocab / corpus tag stats /
publishable-id list / LLM client singletons on a daemon thread. No paid calls; closes its
DB connections. Off without a deploy of new code: env PREWARM_ENABLED=false.

DB connection math (INFRA-PY-2):
  Both aliases ('default' app DB, 'buildings' Make-DB) use Django's psycopg pool, one pool
  per alias per gunicorn worker (no --preload, so pools are created after fork).
  Production sets DB_POOL_MAX_SIZE=6 (deploy/server/settings.py):
    3 workers x 6 x 2 aliases = up to 36 connections, on one db.t4g.small (deploy/data.yaml),
    which Make DB's loaders and the migrations use too.
  The code's default of 12 (4 request threads + SSE worker + background threads) would be 72.
  min_size = 1, so an idle worker holds only 1 connection per alias.
  Background threads (swipe prefetch + telemetry, search Stage 2 + parse-query stream
  worker, works uploads, boot pre-warm) check a connection out of the pool, and
  connections.close_all() in a `finally` at exit RETURNS it; a missed close_all leaks a pool
  slot for good. If a burst exhausts a pool, the checkout waits up to DB_POOL_TIMEOUT (10 s),
  then raises PoolTimeout.
  Fallback without new code: DB_POOL_ENABLED=false -> persistent per-thread connections
  (CONN_MAX_AGE=600; <= 3 x 4 x 2 = 24, plus transient background-thread ones).
  Do this arithmetic again before raising --workers/--threads, DB_POOL_MAX_SIZE or the number
  of servers.
"""


def post_worker_init(worker):
    """Runs inside each worker process AFTER the WSGI app (Django) is loaded.

    (`post_fork` runs BEFORE the app is loaded when --preload is off, so Django is
    not set up yet there -- hence this hook.) Spawns a daemon thread that warms
    caches / singletons; honours PREWARM_ENABLED; never raises into gunicorn.
    """
    try:
        from apps.recommendation.prewarm import start_prewarm_thread
        start_prewarm_thread()
    except Exception as exc:  # noqa: BLE001 -- never crash worker boot over a warm-up
        worker.log.warning('prewarm: could not start (%s: %s)', type(exc).__name__, exc)
