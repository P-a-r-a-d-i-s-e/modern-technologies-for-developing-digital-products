#!/usr/bin/env bash
set -euo pipefail
export MSYS_NO_PATHCONV=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOST_DIR="$(cygpath -m "$SCRIPT_DIR" 2>/dev/null || echo "$SCRIPT_DIR")"

echo "==> Запускаем Locust UI на http://localhost:8089 (таргет: http://host.docker.internal:8080)"
docker run --rm --name shop-locust \
  -p 8089:8089 \
  -v "$HOST_DIR:/mnt/locust:ro" \
  --add-host=host.docker.internal:host-gateway \
  --memory=160m \
  locustio/locust:2.32.2 \
  -f /mnt/locust/locustfile.py \
  --host http://host.docker.internal:8080
