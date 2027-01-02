#!/bin/bash
# dev-db-load.sh: replace the building tables of the local development database (make db).
#
#   tools/dev-db-load.sh FILE       real buildings: a pg_dump file (custom format) of archi_data
#   tools/dev-db-load.sh --sample   2,400 made-up buildings
#
# Called by `make db-load` and `make db-sample`. Touches archi_data only; accounts and swipes stay.
# A file is loaded in one transaction: if it is damaged, the old tables stay.
set -euo pipefail

FILE="${1:-}"
if [ "$FILE" != --sample ] && [ ! -f "$FILE" ]; then
    echo "ERROR: no such file: '$FILE'. Usage: make db-load FILE=path/to/archi_data.dump" >&2
    exit 1
fi
COMPOSE=(docker compose -f "$(dirname "$0")/../backend/compose.dev.yml")
OWNER=(psql -qX -v ON_ERROR_STOP=1 -U make_db_loader -d archi_data)

# One DROP statement per building table, run by \gexec
OLD_TABLES="SELECT format('DROP TABLE %I CASCADE', tablename) FROM pg_tables WHERE schemaname = 'public' \\gexec"

if [ "$FILE" = --sample ]; then
    echo "$OLD_TABLES" | "${COMPOSE[@]}" exec -T db "${OWNER[@]}" -f -
    "${COMPOSE[@]}" run --rm --build sample >/dev/null
else
    echo "==> Loading $FILE ..."
    # A damaged file ends in a line that is no SQL, so that psql takes everything back.
    { echo "SET maintenance_work_mem = '256MB'; SET client_min_messages = warning;"; echo "$OLD_TABLES"
      "${COMPOSE[@]}" exec -T db pg_restore --no-owner --no-acl --no-comments -f - <"$FILE" || echo "the file is damaged;"
    } | "${COMPOSE[@]}" exec -T db "${OWNER[@]}" -1 -f - >/dev/null || {
        echo "ERROR: the file was not loaded; the tables are as they were before." >&2; exit 1; }
fi
"${COMPOSE[@]}" exec -T db "${OWNER[@]}" -c "ANALYZE canonical_v2_buildings" -c "SELECT count(*) AS buildings,
    count(*) FILTER (WHERE is_publishable) AS shown_in_the_app FROM canonical_v2_buildings" </dev/null
echo "Done. Restart the backend if it is running."
