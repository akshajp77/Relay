#!/bin/sh
set -eu
cd "$(dirname "$0")"
export COMPOSE_PROJECT_NAME=relaylab
docker info >/dev/null 2>&1 || { echo 'Install and start Docker Desktop first.'; exit 1; }
docker compose version
case "${1:-status}" in
  setup)
    if [ ! -d shop/.git ]; then
      git clone --depth 1 https://github.com/open-telemetry/opentelemetry-demo.git shop
    fi
    git -C shop rev-parse HEAD
    make -C shop start-minimal ;;
  status) docker ps -a --filter label=com.docker.compose.project=relaylab ;;
  stop) make -C shop stop ;;
  *) echo 'Use setup, status or stop'; exit 2 ;;
esac
