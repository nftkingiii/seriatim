#!/usr/bin/env bash
# Pack what the app reads at runtime. HydraDB is paused while its store is copied, so the snapshot is consistent.
set -euo pipefail
cd "$(dirname "$0")/.."
out=${1:-seriatim-snapshot.tgz}
sudo docker stop seriatim-hydradb >/dev/null
sudo tar czf "$out" --exclude=.hydradb/auth-token .hydradb/store data/raw data/split.json \
  data/cache/window_vectors.npy data/cache/article_index.json $( [ -f results/summary.json ] && echo results/summary.json )
sudo docker start seriatim-hydradb >/dev/null
sudo chown "$(id -u)" "$out"
ls -lh "$out"
