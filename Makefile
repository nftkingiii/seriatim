PY := uv run python
SPLIT ?= heldout
LIMIT ?=

.PHONY: setup hydradb data split ingest embed index run score eval tune app

setup:
	uv sync

hydradb:
	bash scripts/hydradb_up.sh

data:
	$(PY) -m seriatim.data

split: data
	$(PY) -m seriatim.split

# SelfGraph extraction into HydraDB. Resumable: articles already in data/cache/ingested.txt are skipped.
ingest: hydradb split
	$(PY) -m seriatim.ingest --namespace news

# Local embeddings of the shared windows (bge-small, no API cost).
embed: data
	$(PY) -m seriatim.embed

# url -> entities/relations, read back from the graph.
index: ingest
	$(PY) -m seriatim.index

run: embed index
	$(PY) benchmark/run.py --arm vector --split $(SPLIT) $(if $(LIMIT),--limit $(LIMIT))
	$(PY) benchmark/run.py --arm graph --split $(SPLIT) $(if $(LIMIT),--limit $(LIMIT))

score:
	$(PY) benchmark/score.py --summary $(SPLIT)

# Every reported number: both arms on the held-out split, then the summary the app shows.
eval: run score

# The 202-question tuning slice, the only questions looked at while building.
tune:
	$(MAKE) eval SPLIT=tune

app:
	uv run uvicorn seriatim.app:app --host 0.0.0.0 --port 8000
