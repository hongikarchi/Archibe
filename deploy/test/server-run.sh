#!/usr/bin/env bash
# server-run.sh COMMAND ...: server.sh on the test machine, with the addresses that archi.sh would send.
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(git rev-parse --show-toplevel)"
docker exec archi-setup-server bash -c 'find /opt/archi -mindepth 1 -delete'
tar c backend/trial-init.sql deploy/server | docker exec -i archi-setup-server tar x -C /opt/archi
docker exec -e DATABASE=rds.test -e AVATARS=stub-avatars -e WORKS=stub-works -e SITE=https://site.example.com -e PICTURES=https://pictures.example.com \
    archi-setup-server bash /opt/archi/deploy/server/server.sh "$@"
