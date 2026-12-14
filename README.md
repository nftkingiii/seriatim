# Seriatim

Seriatim answers questions across a news archive by reading a knowledge graph, not just similar paragraphs. It is built on [SelfGraph](https://github.com/hydra-db/selfgraph), which turns each article into entities and dated relations, and [HydraDB](https://github.com/hydra-db/hydradb), which stores the graph.

The archive is the 609 articles of [MultiHop-RAG](https://github.com/yixuantt/MultiHop-RAG) (COLM 2024): technology, business, sports, science and entertainment news from September to December 2023. MultiHop-RAG's questions need two to four articles each, compare outlets, or ask what was reported before what. Those are the questions where a list of similar paragraphs falls short.

**Live:** https://seriatim.up.railway.app (one Railway container running HydraDB and the app, restored from the graph snapshot in the [release](https://github.com/nftkingiii/seriatim/releases/tag/graph-2026-12-14)).

## The product

| Tab | What it does | SelfGraph features used |
| --- | --- | --- |
| Ask | Answers in a few sentences, cites each claim to its article, and shows whether the graph holds what the question asks about before the model answers | `search` (entity and passage hits), `check_answerable`, relation evidence with `source_id` |
| Connect | Finds the shortest chain of reported relations between two people, companies or events | `entities.find` (fuzzy, aliases), `find_path` |
| Timeline | Shows what the archive knew about one entity, with a date slider that rewinds the graph | `neighbors(as_of=...)`, `event_time`, `max_count` with `contradiction="supersede"` (superseded relations show as struck through) |
| Sources | Lists every article with the entities and relations extracted from it | `insert.text` with `source_id` and `event_time`, deterministic `insert.facts` for outlet, author and date |
| Benchmark | Shows the held-out results below | — |

The extraction schema (`seriatim/schema.py`) defines people, organizations, products, events, locations, outlets and sectors. It gives synonyms for each, and caps one-holder roles with `max_count` (one CEO per company, one head coach per team), so a later report supersedes an earlier one instead of contradicting it.

## Benchmark

**Task.** MultiHop-RAG, all 2,556 questions (inference, comparison, temporal, null) over the 609-article corpus. The data is pinned to Hugging Face revision `71ac0d0`.

**Split.** MultiHop-RAG publishes no train/test split. Seriatim fixes one before any tuning: each question goes to a 202-question tuning slice if `sha256("seriatim-2026-12-13|" + question)` falls in the lowest 8%, and to the 2,354-question held-out set otherwise (`seriatim/split.py`). Only the tuning slice was looked at while building. The configuration was frozen at the git tag `prereg` before the held-out run, and the held-out set was run once.

**Fairness.** Both arms:
- see the same article text, cut into the same ~120-word windows;
- use the same 2,048-token context budget;
- use the same model, Claude Haiku 5.5;
- use the same prompt, MultiHop-RAG's own from `qa_llama.py`, word for word.

They differ only in how windows are chosen:
- **Vector RAG:** the windows most similar to the question (local `bge-small-en-v1.5` embeddings).
- **Seriatim:** SelfGraph finds the entities the question names. The article index maps them, and their one-hop neighbours, to articles. Outlet and date constraints in the question are matched against article metadata. Windows come from the chosen articles, after a short block of dated graph facts.

Neither arm reads a question's type or gold evidence at answer time; types are used only to break down the results.

**Tuning record (202-question tuning slice, both runs kept in `results/`).**

| Run | Accuracy (official) | Gold evidence retrieved | All evidence retrieved |
| --- | --- | --- | --- |
| Vector RAG | 54.5% | 64.5% | 30.2% |
| Graph v1: round-robin windows from the top six graph articles, 12 fact lines | 53.5% | 75.0% | 48.4% |
| Graph v2: best window per article, then by similarity, 4 fact lines | 51.5% | 75.0% | 48.4% |

v2 found the same articles and answered worse, so v1 was frozen at `prereg`. That was the last change before the held-out run.

**Metrics.**
- Accuracy uses MultiHop-RAG's published scorer (`qa_evaluate.py`): an answer counts if it shares a word with the gold answer.
- Strict exact match is reported next to it, because the official metric is lenient.
- Cost per question is the answer call, metered from the API's token counts.
- Latency is retrieval plus answer, wall clock, p50 and p95.
- Gold-evidence recall is the share of a question's gold evidence articles that reached the context. It is computed after answering, from the dataset's evidence lists, and measures retrieval on its own.

**Results (held-out, 2,354 questions, run once at `prereg`).**

| | Seriatim (graph) | Vector RAG |
| --- | --- | --- |
| Accuracy, official metric | **54.3%** | 52.6% |
| Exact match, strict | **53.4%** | 51.4% |
| Gold evidence articles retrieved | **77.6%** | 63.2% |
| Questions with all evidence retrieved | **51.6%** | 30.9% |
| Cost per question (answer call) | $0.000337 | $0.000338 |
| Latency p50 / p95 | 2.49 s / 3.38 s | 0.54 s / 0.73 s |

By question type, official metric (graph vs vector): comparison 20.6% vs 18.9%, temporal 28.9% vs 23.4%, inference 93.1% vs 93.3%, null 94.7% vs 96.1%.

Paired McNemar test on the same questions: on the official metric the graph arm alone answered 199 questions right and the vector arm alone 161 (p = 0.051). On strict exact match the split is 211 to 164 (p = 0.018).

**Reading it plainly.** The graph's clear win is retrieval: it gets every gold evidence article into the context for 52% of questions, against 31% for vector search. Accuracy improves less, because Claude Haiku 5.5 answers "Insufficient Information" to most yes/no comparison and temporal questions in both arms, even with the evidence present. The graph arm is about 2 seconds slower, almost all of it in SelfGraph search over HydraDB. The model is the same in both arms, so cost per question matches.

One-time graph build: extracting all 609 articles cost $1.41 in Haiku 5.5 calls, about $0.0023 per article, measured by the spend meter, with 2,048-token chunks and the preference and decision passes turned off.

## Reproduce

Needs Docker, [uv](https://docs.astral.sh/uv/), make, and an Anthropic key in `.env` (`ANTHROPIC_API_KEY=...`, never committed).

```bash
make setup     # Python deps, SelfGraph pinned to a commit
make eval      # HydraDB up, data, split, ingest, embeddings, index, both arms, score
make tune      # the same on the 202-question tuning slice
make app       # the web app on :8000
```

Every step is resumable and cached under `data/cache/`. `benchmark/` holds the runner and scorer; raw per-question outputs go to `results/runs/`, and the combined numbers to `results/summary.json`.

A spend meter (`seriatim/budget.py`) wraps every model call, records tokens and dollars, and refuses calls past a cap (`SERIATIM_CAP_USD`). The public site has its own cap (`SERIATIM_APP_CAP_USD`, $0.25, about 600 questions) and a per-visitor rate limit; past the cap, or with no model key set, Ask says it is off and the other tabs keep working.

## What broke, and what we did

- **SelfGraph crashed while superseding a `max_count` relation.** The supersede tracker compares sort keys that end in a timestamp for history and in an integer for current relations. When two relations tie on effective time and write time, the sort compares a datetime with an int and raises `TypeError`, which rolls back the article's insert. Seriatim logs the article and retries it with `contradiction="warn"`. The same bug is tracked upstream as [hydra-db/selfgraph#1529](https://github.com/hydra-db/selfgraph/issues/1529).
- **Chunk size is fixed at 512 tokens inside `insert.text`.** With four extraction passes per chunk, that projected $3.50 for the corpus. Seriatim patches the chunker to 2,048 tokens and turns off the passes it does not use, cutting cost by about 2.5x. Reported upstream as [hydra-db/selfgraph#1599](https://github.com/hydra-db/selfgraph/issues/1599).
- **Listing the graph back out timed out.** An unfiltered `relations.list` page exceeded HydraDB's 30-second query limit on this graph, so the per-article index is built from SelfGraph's insert results, logged as each article goes in. The first 89 articles were ingested before that log existed; for them the index matches names of entities SelfGraph extracted elsewhere against the article text, and records no relations (`backfilled` in `article_index.json`).
- **`check_answerable` outruns the hosted container.** It scans relations and preferences, and on Railway's shared CPU those scans hit HydraDB's 30-second limit, failing the whole answer. The app now gives the check 8 seconds; on a timeout it answers without it, says so on the page, and leaves the check off until the process restarts. On the benchmark VM the check runs normally. The benchmark never used it: both arms answer every question.
- **The model put outlets and authors into the graph as ordinary entities, inconsistently.** Outlet, author and publication date now go in as deterministic `insert.facts`, and the LLM schema covers only what the text says.

## Layout

```
seriatim/   graph setup, schema, ingest, retrieval, answer, spend meter, web API
web/        the app (plain HTML, CSS, JS)
benchmark/  run.py (one arm, one split) and score.py (official + strict metrics)
scripts/    HydraDB container
```

## License

MIT
