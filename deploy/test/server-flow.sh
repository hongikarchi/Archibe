#!/usr/bin/env bash
# Every command of server.sh on the stand of server-up.sh, with the mistakes that can happen on the way.
#   server-flow.sh first     what `up all` does: nothing pasted yet, empty databases, the API answers
#   server-flow.sh secrets   what was pasted: half of it, then all; from then on the API refuses to start with less
#   server-flow.sh migrate   the tables of an older image, then those of the new one, and the older image goes on working
#   server-flow.sh api       a broken image, the way back, two commands at once, a restart
#   server-flow.sh leaks     no made-up secret in any output, log or command line so far
# shellcheck disable=SC2016   # the dollars below are meant as they are
set -uo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 1
failed=0 all=/tmp/archi-setup-output.txt images=registry.test:5000/archi-tinder-api
expect() {   # result, words that must be in the output, server.sh command
    local want=$1 words=$2 out rc=0
    shift 2
    out=$(./server-run.sh "$@" 2>&1) || rc=1
    echo "$out" >>$all
    if [ $rc = "$want" ] && [[ $out == *"$words"* ]]; then echo "ok   $(date +%T) $*: $words"; else
        failed=$((failed + 1)); printf 'FAIL %s: wanted %s and "%s", got %s\n%s\n' "$*" "$want" "$words" $rc "$out"; fi
}
sql() { docker exec -i "archi-setup-$1" psql -qXAt -v ON_ERROR_STOP=1 -U postgres "${@:2}"; }
same() { if [ "$2" = "$3" ]; then echo "ok   $1"; else failed=$((failed + 1)); echo "FAIL $1: $2, not $3"; fi; }
forget() { docker exec archi-setup-server aws secretsmanager delete-secret --region ap-northeast-2 --secret-id archi/"$1" --force-delete-without-recovery >/dev/null 2>&1; }
site() { docker exec archi-setup-server curl -s -m 20 -H 'Host: site.example.com' "http://127.0.0.1:8000$1" -o /dev/null -w '%{http_code}'; }

case $1 in
first)
    # Everything that ever stands in the process list, for "leaks"
    docker exec -d archi-setup-server bash -c 'while sleep 0.2; do ps axww -o args; done | awk "!seen[\$0]++ {print; fflush()}" >/tmp/processes.txt'
    ./secrets.sh
    forget railway-env
    expect 0 'ready: Docker' setup
    expect 0 'logins and grants: done' databases
    expect 0 'archi_data: exists' databases
    expect 0 'there is no secret archi/railway-env yet' site-settings
    expect 0 'GEMINI_API_KEY: missing' api $images:one
    same 'the API answers' "$(site /api/v1/meta/roles/)" 200
    same 'it answers no other name' "$(docker exec archi-setup-server curl -s -H 'Host: other.example.com' http://127.0.0.1:8000/api/v1/meta/roles/ -o /dev/null -w '%{http_code}')" 400
    same 'its settings are for root only' "$(docker exec archi-setup-server stat -c '%a %U' /run/archi/api.env)" '600 root'
    expect 1 'there is no secret archi/railway-env' secrets ;;
secrets)
    printf 'HF_TOKEN=${{x.HF_TOKEN}}\nDJANGO_SECRET_KEY=short-one\nGEMINI_API_KEY=\n' >/tmp/archi-setup-bad.txt
    ./secrets.sh railway-env /tmp/archi-setup-bad.txt
    expect 1 'HF_TOKEN: still a reference' secrets
    expect 1 'GEMINI_API_KEY: missing' secrets
    expect 1 'DJANGO_SECRET_KEY: shorter' secrets
    expect 0 'healthy: one' api $images:one                  # nothing was complete yet: a trial
    ./secrets.sh
    expect 0 'everything that is needed is there' secrets
    ./secrets.sh railway-env /tmp/archi-setup-bad.txt
    expect 1 'GEMINI_API_KEY: missing' api $images:one
    same 'the one that runs goes on' "$(site /api/v1/meta/roles/)" 200
    ./secrets.sh
    expect 0 'healthy: one' api $images:one
    expect 0 'the API is stopped' stop
    expect 0 'healthy: one' start
    # RDS may lack the system's C.UTF-8: databases.py then takes PostgreSQL's own, which sorts the same
    same 'the message that leads there' "$(sql rds -c "CREATE DATABASE x TEMPLATE template0 LOCALE 'nowhere.UTF-8'" 2>&1 | grep -m1 -c 'locale name')" 1 ;;
api)
    expect 0 'healthy: two' api $images:two
    expect 1 'the new image does not work; the previous one runs again' api $images:broken
    same 'the API answers' "$(site /api/v1/meta/roles/)" 200
    expect 0 'healthy: two' api $images:two
    expect 0 'healthy: two' api-back
    ./server-run.sh start >/dev/null 2>&1 & sleep 1.5
    second=$(docker exec archi-setup-server bash /opt/archi/deploy/server/server.sh log 2>&1)
    same 'a second command at the same time is refused' "$second" 'STOPPED: another command is still working: start. Try again when it has ended'
    wait
    expect 0 '' log
    expect 1 'unknown command' nonsense
    docker restart archi-setup-server >/dev/null
    for _ in {1..30}; do sleep 2; [ "$(site /api/v1/meta/roles/ 2>/dev/null)" != 200 ] || break; done
    same 'after a restart of the machine the API and Redis run again' "$(docker exec archi-setup-server docker ps --format '{{.Names}}' | sort | xargs)" 'api redis'
    ./server-names.sh ;;
migrate)
    follows="SELECT count(*) FROM pg_class WHERE relname = 'social_userfollow'"
    expect 1 'plan or apply?' migrate $images:new
    expect 0 'OK' migrate apply $images:two
    expect 0 'healthy: two' api $images:two
    expect 0 'messaging.0002_follow_replaces_contact_request' migrate plan $images:new
    same 'plan changes nothing' "$(sql rds user_data -c "$follows")" 0
    sql rds user_data -c BEGIN -c 'SELECT 1 FROM accounts_userprofile LIMIT 1' -c 'SELECT pg_sleep(20)' >/dev/null </dev/null & sleep 1
    expect 1 'lock timeout' migrate apply $images:new
    same 'the API still answers' "$(site /api/v1/meta/roles/)" 200
    wait
    expect 0 'follows created' migrate apply $images:new
    expect 0 'No migrations to apply' migrate apply $images:new
    expect 0 'No planned migration operations' migrate plan $images:new
    same "the API's login may use every table" "$(sql rds user_data -c "SELECT count(*) FROM pg_class WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace
        AND NOT (has_table_privilege('make_web_app', oid, 'SELECT') AND has_table_privilege('make_web_app', oid, 'INSERT')
             AND has_table_privilege('make_web_app', oid, 'UPDATE') AND has_table_privilege('make_web_app', oid, 'DELETE'))")" 0
    same 'its settings are for root only' "$(docker exec archi-setup-server stat -c '%a %U' /run/archi/migrate.env)" '600 root'
    expect 0 'healthy: new' api $images:new
    same 'Kakao comes back to the site' "$(docker exec archi-setup-server docker exec api printenv KAKAO_REDIRECT_URIS)" https://site.example.com/auth/kakao/callback
    same 'it knows its commit' "$(docker exec archi-setup-server docker exec api printenv GIT_COMMIT)" new
    expect 0 'healthy: two' api-back
    same 'and so does the previous one' "$(docker exec archi-setup-server docker exec api printenv GIT_COMMIT)" two ;;
leaks)
    docker exec archi-setup-server cat /var/log/archi/server.log >>$all
    docker logs archi-setup-rds >>$all 2>&1
    docker exec archi-setup-server cat /tmp/processes.txt >>$all 2>/dev/null
    while read -r secret; do
        same "not shown: ${secret:0:4}..." "$(grep -cF -- "$secret" $all)" 0
    done < <(printf '%s\n' made-by-aws-0001 made-app-0001 made-web-0001 made-loader-0001 local-secret \
        'k#e=y$with' 'made#up=secret$' made-up-gemini-key made-up-openai-key made_up_hf_token 'pass#word') ;;
esac
echo "$failed failed"
exit $failed
