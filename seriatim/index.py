"""Which entities and relations each article produced (no LLM).

Primary source: the per-article log the ingest writes from SelfGraph's insert results
(data/cache/mentions.jsonl): the entity ids and (from, type, to) relations extracted from that article.

The first 89 articles were ingested before that log existed. Listing every relation back out of
HydraDB to recover them times out (an unfiltered relations.list page exceeds HydraDB's 30 s query
limit on this graph), so for those articles the index matches the names of entities SelfGraph
extracted elsewhere in the corpus against the article text, and records no relations for them.
`backfilled` in the output marks which articles came from that match.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from seriatim.articles import by_url

OUT = Path("data/cache/article_index.json")
MENTIONS = Path("data/cache/mentions.jsonl")
DONE = Path("data/cache/ingested.txt")
SKIP_TYPES = {"article", "outlet"}


def norm(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", text.lower()).strip() + " "


def build() -> dict:
    ents: dict[str, set] = defaultdict(set)
    rels: dict[str, set] = defaultdict(set)
    for line in MENTIONS.read_text().splitlines():
        row = json.loads(line)
        ents[row["url"]].update(row["entities"])
        for f, t, to in row.get("relations") or []:
            rels[row["url"]].add((f, t, to, f"{f}|{t}|{to}"))
            ents[row["url"]].update((f, to))

    names: dict[str, str] = {}
    for es in ents.values():
        for e in es:
            kind, _, slug = e.partition(":")
            phrase = slug.replace("-", " ").strip()
            if kind not in SKIP_TYPES and len(phrase) >= 4 and not phrase.isdigit():
                names[e] = f" {phrase} "

    done = set(DONE.read_text().split()) if DONE.exists() else set(by_url())
    backfilled = sorted(u for u in done if u not in ents and u in by_url())
    for url in backfilled:
        a = by_url()[url]
        text = norm(f"{a['title']} {a['body']}")
        ents[url] = {e for e, phrase in names.items() if phrase in text}

    index = {url: {"entities": sorted(ents[url]), "relations": sorted(rels[url]), "backfilled": url in backfilled}
             for url in ents}
    OUT.write_text(json.dumps(index))
    print(f"articles indexed: {len(index)} ({len(backfilled)} backfilled by name match); "
          f"relations: {sum(len(v) for v in rels.values())}; entity names: {len(names)}")
    return index


if __name__ == "__main__":
    build()
