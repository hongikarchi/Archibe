#!/usr/bin/env bash
# Runs on the server as root; archi.sh sends the commands there ("./archi.sh server COMMAND"). Every one may be repeated.
#
# Part of `up`            setup                Docker, swap, Redis
#                         databases            logins, both databases (empty), grants
# The API                 secrets              is everything there that was pasted into Secrets Manager? Names only. Once it was,
#                                              the API no longer starts with a needed value missing
#                         api IMAGE            start this image, or go back to the running one if it is not healthy
#                         api-back             the previous image
#                         start | stop         start empties Redis and waits for a healthy answer
#                         migrate plan|apply IMAGE   the database changes that this image brings. apply comes from archi.sh,
#                                              which takes a snapshot first
#                         log                  its last lines
# The site                site-settings        the public values that its build needs
set -euo pipefail
export AWS_DEFAULT_REGION=ap-northeast-2 DOCKER_CONFIG=/run/archi/docker HOME=/root
umask 077
here=$(cd "$(dirname "$0")" && pwd)
code=$(cd "$here/../.." && pwd)
mkdir -p /run/archi /var/archi /var/log/archi   # /run is memory: nothing in it is left after a restart
LOG_LIMIT=(--log-opt max-size=10m --log-opt max-file=5)

die() { echo "STOPPED: $*"; exit 1; }
needs() { local n; for n; do [ -n "${!n-}" ] || die "the address $n is not known: is that stack up? ./archi.sh status"; done; }
settings() { python3 "$here/settings.py" "$@"; }

patiently() {   # public registries refuse some requests without a login: "toomanyrequests"
    local try
    for try in {1..6}; do "$@" && return; [ "$try" = 6 ] || sleep 15; done
    die "tried six times: $*"
}
setup() {
    dnf install -y -q docker >/dev/null
    systemctl enable -q --now docker
    if [ ! -f /swapfile ]; then
        dd if=/dev/zero of=/swapfile.new bs=1M count=2048 status=none
        mkswap /swapfile.new >/dev/null
        mv /swapfile.new /swapfile
        echo '/swapfile swap swap defaults 0 0' >>/etc/fstab
    fi
    swapon -a
    docker network inspect archi >/dev/null 2>&1 || docker network create archi >/dev/null
    patiently docker pull -q public.ecr.aws/docker/library/redis:7-alpine >/dev/null
    docker inspect redis >/dev/null 2>&1 || docker run -d --name redis --network archi --restart unless-stopped "${LOG_LIMIT[@]}" \
        public.ecr.aws/docker/library/redis:7-alpine redis-server --maxmemory 128mb --maxmemory-policy allkeys-lru --save '' >/dev/null
    echo "ready: $(docker --version), $(free -m | awk '/^Swap/ {print $2}') MB swap, $(df -h --output=avail / | tail -1 | tr -d ' ') free"
}

databases() {
    needs DATABASE
    settings databases /run/archi/databases.env
    patiently docker build -q -t archi-tools -f "$here/tools.Dockerfile" "$here" >/dev/null
    docker run --rm --network archi --env-file /run/archi/databases.env -v "$here:/server:ro" \
        -v "$code/backend/trial-init.sql:/trial-init.sql:ro" archi-tools python3 /server/databases.py
}
secrets() { settings check; touch /var/archi/live; }

exists() { docker inspect "$1" >/dev/null 2>&1; }
healthy() {   # answers under the public name, and reaches both databases
    local try
    for try in {1..60}; do
        if curl -sf -m 5 -o /dev/null -H "Host: ${SITE#https://}" http://127.0.0.1:8000/api/v1/meta/roles/ &&
            docker exec api python manage.py shell -c "from django.db import connections as c; [c[a].cursor().execute('SELECT 1') for a in c]" >/dev/null; then
            echo "healthy: $(docker inspect -f '{{.Config.Image}}' api | sed 's/.*://')"
            return
        fi
        [ "$(docker inspect -f '{{.State.Restarting}}' api)" = false ] || [ "$try" -lt 5 ] || break   # starts and dies again
        sleep 2
    done
    echo 'not healthy. Its last lines:'
    docker logs --tail 30 api 2>&1
    return 1
}
start() {
    needs SITE
    exists api || die 'there is no API yet: ./archi.sh deploy-api'
    docker exec redis redis-cli flushall >/dev/null   # it may hold what the databases no longer do
    docker start api >/dev/null
    healthy
}
stop() { if exists api; then docker stop -t 30 api >/dev/null; echo 'the API is stopped'; else echo 'there is no API yet'; fi; }
swap_api() { docker stop -t 30 api >/dev/null; docker rename api api-swap; docker rename api-previous api; docker rename api-swap api-previous; }
pull() {
    aws ecr get-login-password | docker login -u AWS --password-stdin "${1%%/*}" >/dev/null 2>&1 || die 'ECR refuses the server'
    patiently docker pull -q "$1" >/dev/null
}
migrate() {   # as the owner of the tables: the API's own login may not change them
    local how
    case $1 in plan) how=--plan ;; apply) how=--noinput ;; *) die 'plan or apply?' ;; esac
    needs DATABASE SITE PICTURES
    settings migrate /run/archi/migrate.env
    pull "$2"
    # A change that has to wait for a busy table makes everyone behind it wait too: after 5 s it gives up, undone, and can be repeated
    docker run --rm --network archi --env-file /run/archi/migrate.env -e PGOPTIONS='-c lock_timeout=5s' "$2" python manage.py migrate $how
}
api() {
    needs DATABASE SITE PICTURES
    settings api /run/archi/api.env "$([ ! -f /var/archi/live ] || echo strict)"
    pull "$1"
    if exists api; then   # stopped first: two of them do not fit into the memory
        docker rm -f api-previous >/dev/null 2>&1 || true
        docker stop -t 30 api >/dev/null
        docker rename api api-previous
    fi
    docker run -d --name api --network archi --restart unless-stopped "${LOG_LIMIT[@]}" -p 8000:8000 --env-file /run/archi/api.env -e GIT_COMMIT="${1##*:}" "$1" >/dev/null
    if healthy; then
        docker images -q "${1%:*}" | xargs -r docker rmi >/dev/null 2>&1 || true   # those in use, now or as the previous one, refuse
        return
    fi
    exists api-previous || die 'and there is no previous one'
    swap_api
    docker rm -f api-previous >/dev/null
    docker start api >/dev/null
    healthy
    die 'the new image does not work; the previous one runs again'
}
api_back() { exists api-previous || die 'there is no previous one'; swap_api; docker start api >/dev/null; healthy; }
log() { docker logs --tail 80 api 2>&1; }
site_settings() { settings site; }

command=${1-}
case $command in
setup | databases | secrets | api | api-back | start | stop | migrate | log | site-settings) ;;
*) die "unknown command '$command'" ;;
esac
exec 9>/run/archi/lock
flock -n 9 || die "another command is still working: $(cat /run/archi/now 2>/dev/null). Try again when it has ended"
echo "$command" >/run/archi/now
{ echo "== $(date '+%F %T') $command"; "${command//-/_}" "${@:2}"; } 2>&1 | python3 "$here/settings.py" mask /run/archi | tee -a /var/log/archi/server.log
