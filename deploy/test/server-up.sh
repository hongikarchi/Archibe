#!/usr/bin/env bash
# What server.sh meets on AWS, on this PC: an Amazon Linux 2023 machine, RDS, Secrets Manager, ECR.
# Needs two images of the API for this PC's kind of processor (backend/Dockerfile.aws): archi-tinder-api:main-amd64, an old one, and
# archi-tinder-api:develop-amd64, one with later tables.
# Then: server-up.sh, and server-run.sh COMMAND for each command of server.sh. All containers are named archi-setup-*.
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")"
net=archi-setup-aws
docker network inspect $net >/dev/null 2>&1 || docker network create $net >/dev/null
docker build -q -t archi-setup-database - <database.Dockerfile >/dev/null
docker build -q -t archi-setup-server - <server.Dockerfile >/dev/null
# With TLS, which the real one insists on
docker run -d --name archi-setup-rds --network $net --network-alias rds.test --shm-size 1g -e POSTGRES_PASSWORD=local archi-setup-database postgres \
    -c ssl=on -c ssl_cert_file=/etc/ssl/certs/ssl-cert-snakeoil.pem -c ssl_key_file=/etc/ssl/private/ssl-cert-snakeoil.key >/dev/null
docker run -d --name archi-setup-secrets --network $net --network-alias secrets.test motoserver/moto:latest >/dev/null
docker run -d --name archi-setup-registry --network $net --network-alias registry.test registry:2 >/dev/null
docker run -d --name archi-setup-server --privileged --network $net --tmpfs /run --tmpfs /tmp -v archi-setup-docker:/var/lib/docker -v archi-setup-dnf:/var/cache/dnf \
    -e AWS_ENDPOINT_URL=http://secrets.test:5000 -e AWS_ACCESS_KEY_ID=fake -e AWS_SECRET_ACCESS_KEY=fake -p 127.0.0.1:8055:8000 archi-setup-server >/dev/null
until docker exec archi-setup-rds pg_isready -q -h 127.0.0.1 -U postgres; do sleep 1; done
# The admin may make roles and databases and is no superuser
docker exec archi-setup-rds psql -qX -v ON_ERROR_STOP=1 -U postgres \
    -c "CREATE ROLE archi_admin LOGIN CREATEDB CREATEROLE PASSWORD 'made-by-aws-0001'; GRANT pg_signal_backend TO archi_admin"

./server-names.sh
# The two images of the API, and one that does not start
docker exec archi-setup-server systemctl start docker 2>/dev/null || docker exec archi-setup-server bash -c 'dnf install -y -q --setopt=keepcache=1 docker >/dev/null && systemctl start docker'
inside() { docker exec -i archi-setup-server "$@"; }
inside docker image inspect archi-tinder-api:main-amd64 >/dev/null 2>&1 || docker save archi-tinder-api:main-amd64 | inside docker load -q
inside docker build -q -t registry.test:5000/archi-tinder-api:broken - <<<$'FROM archi-tinder-api:main-amd64\nCMD ["false"]' >/dev/null
inside docker tag archi-tinder-api:main-amd64 registry.test:5000/archi-tinder-api:one
inside docker tag archi-tinder-api:main-amd64 registry.test:5000/archi-tinder-api:two
inside docker image inspect archi-tinder-api:develop-amd64 >/dev/null 2>&1 || docker save archi-tinder-api:develop-amd64 | inside docker load -q
inside docker tag archi-tinder-api:develop-amd64 registry.test:5000/archi-tinder-api:new
for tag in one two broken new; do inside docker push -q registry.test:5000/archi-tinder-api:$tag; done
echo 'up'
