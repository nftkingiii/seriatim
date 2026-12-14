#!/usr/bin/env bash
set -euo pipefail
cd /app
mkdir -p .hydradb
if [ ! -s .hydradb/auth-token ]; then head -c 64 /dev/urandom | base64 | tr -d "/+=\n" | head -c 40 > .hydradb/auth-token; fi
env CLOUD_PROVIDER=local LOCAL_PATH=/app/.hydradb/store \
  GRAPH_NAMESPACE=default GRAPH_ID=default GRAPH_CELL_ID=cell-0 GRAPH_CELLS=cell-0 GRAPH_NODE_ID=node-0 \
  GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  GRAPH_AUTH_TOKEN_FILE=/app/.hydradb/auth-token GRAPH_ALLOW_PLAINTEXT=true \
  /usr/local/bin/graph-node &
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1; then break; fi
  sleep 2
done
exec uvicorn seriatim.app:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
