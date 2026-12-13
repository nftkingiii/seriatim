PY := uv run python

.PHONY: setup hydradb data split eval

setup:
	uv sync

hydradb:
	bash scripts/hydradb_up.sh

data:
	$(PY) -m seriatim.data

split: data
	$(PY) -m seriatim.split

# Full pipeline; filled in as stages land.
eval: hydradb split
	@echo "eval stages: ingest, baseline, graph, score (in progress)"
