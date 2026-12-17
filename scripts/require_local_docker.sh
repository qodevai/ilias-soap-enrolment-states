#!/usr/bin/env bash
# Exit with an error unless the docker CLI talks to a local daemon. The scripts of this repository run
# `docker exec` with root rights inside containers, so they must never reach a remote host by accident.
set -euo pipefail
host=${DOCKER_HOST:-}
if [ -z "$host" ]; then
  host=$(docker context inspect --format '{{.Endpoints.docker.Host}}')
fi
case "$host" in
  unix://* | npipe://*) ;;
  *)
    echo "refused: the docker CLI points at '$host', not at a local socket (DOCKER_HOST or docker context)." >&2
    exit 1
    ;;
esac
