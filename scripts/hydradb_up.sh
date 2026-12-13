#!/usr/bin/env bash
# Start a single local HydraDB 0.5.0 node (development only, loopback ports).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .hydradb/store
if [ ! -f .hydradb/auth-token ]; then
  head -c 64 /dev/urandom | base64 | tr -d "/+=\n" | head -c 40 > .hydradb/auth-token
fi
chmod 644 .hydradb/auth-token  # loopback-only dev node; the SDK reads it too
sudo chown -R 10001:10001 .hydradb/store .hydradb/auth-token
sudo docker rm -f seriatim-hydradb >/dev/null 2>&1 || true
sudo docker run -d --name seriatim-hydradb --restart unless-stopped \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v "$PWD/.hydradb/store:/data" \
  -v "$PWD/.hydradb/auth-token:/run/secrets/auth-token:ro" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data \
  -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
  -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  ghcr.io/hydra-db/hydradb:0.5.0
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1; then echo "HydraDB ready"; exit 0; fi
  sleep 2
done
echo "HydraDB did not become ready"; sudo docker logs --tail 40 seriatim-hydradb; exit 1
