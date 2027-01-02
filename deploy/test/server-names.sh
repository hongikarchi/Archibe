#!/usr/bin/env bash
# Names for the containers inside the test machine: Docker gives them no name server of its own. Again after every restart of it.
set -euo pipefail
export MSYS_NO_PATHCONV=1
own=$(docker inspect -f '{{(index .NetworkSettings.Networks "archi-setup-aws").IPAddress}}' archi-setup-server)
docker exec archi-setup-server bash -c "mkdir -p /etc/docker /opt/archi && dnsmasq --listen-address=$own --bind-interfaces --no-hosts &&
    printf '{\"dns\": [\"$own\"], \"insecure-registries\": [\"registry.test:5000\"]}' >/etc/docker/daemon.json"
