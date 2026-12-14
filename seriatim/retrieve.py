"""Context for one question, by either arm, within the same token budget.

vector: the most similar windows across the whole corpus.
graph:  SelfGraph finds the entities, outlets and dates the question names; the
        article index turns them (and their one-hop neighbours) into candidate
        articles; the best windows come round-robin from those articles, after a
        short block of dated graph facts.
Neither arm reads the dataset's question_type or evidence_list.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import tiktoken

from seriatim.articles import by_url, windows
from seriatim.data import corpus
from seriatim.embed import similarities

BUDGET_TOKENS = 2048
FACT_LINES = 4
ENC = tiktoken.get_encoding("cl100k_base")
INDEX = Path("data/cache/article_index.json")


def ntok(text: str) -> int:
    return len(ENC.encode(text))


@lru_cache(maxsize=1)
def windows_by_url() -> dict[str, list[int]]:
    out = defaultdict(list)
    for w in windows():
        out[w["url"]].append(w["id"])
    return out


def fill(window_ids: list[int], budget: int, lead: str = "") -> tuple[str, list[int]]:
    parts, used, total = ([lead] if lead else []), [], ntok(lead)
    for wid in window_ids:
        t = windows()[wid]["text"]
        n = ntok(t) + 4
        if total + n > budget:
            continue
        parts.append(t)
        used.append(wid)
        total += n
    return "\n\n--------------\n\n".join(parts), used


def vector_context(q: str) -> dict:
    order = list(np.argsort(-similarities(q)))
    text, used = fill([int(i) for i in order[:200]], BUDGET_TOKENS)
    return {"context": text, "windows": used, "articles": sorted({windows()[i]["url"] for i in used})}


# ---- graph arm -----------------------------------------------------------

@lru_cache(maxsize=1)
def article_index() -> dict:
    return json.loads(INDEX.read_text())


@lru_cache(maxsize=1)
def entity_urls() -> dict[str, set]:
    out = defaultdict(set)
    for url, row in article_index().items():
        for e in row["entities"]:
            out[e].add(url)
    return out


@lru_cache(maxsize=1)
def neighbours() -> dict[str, set]:
    out = defaultdict(set)
    for row in article_index().values():
        for f, _t, to, _id in row["relations"]:
            out[f].add(to)
            out[to].add(f)
    return out


def _outlet_names(source: str) -> list[str]:
    base = source.split("|")[0].strip()
    names = {base.lower()}
    if base.lower().startswith("the "):
        names.add(base[4:].lower())
    return [n for n in names if len(n) > 2]


@lru_cache(maxsize=1)
def outlets() -> dict[str, str]:
    out = {}
    for a in corpus():
        for n in _outlet_names(a["source"]):
            out[n] = a["source"]
    return out


MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
DATE_RE = re.compile(rf"\b({MONTHS})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,\s*(\d{{4}}))?", re.I)


def question_constraints(q: str) -> dict:
    ql = q.lower()
    named = {src for name, src in outlets().items() if re.search(rf"(?<![a-z]){re.escape(name)}(?![a-z])", ql)}
    dates = set()
    for m in DATE_RE.finditer(q):
        year = m.group(3) or "2023"
        try:
            dates.add(datetime.strptime(f"{m.group(1)} {m.group(2)} {year}", "%B %d %Y").date().isoformat())
        except ValueError:
            pass
    return {"outlets": named, "dates": dates}


async def graph_candidates(graph, q: str, top: int = 6) -> tuple[list[str], dict]:
    cons = question_constraints(q)
    score: dict[str, float] = defaultdict(float)
    seeds = []
    res = await graph.search(q, k=20)
    for hit in res.hits:
        if hit.kind == "entity" and hit.entity is not None and hit.entity.type not in ("Outlet", "Article"):
            seeds.append((hit.id, hit.score))
        elif hit.kind == "passage" and hit.passage is not None:
            src = getattr(hit.passage, "source_id", None)
            if src in by_url():
                score[src] += 0.5 * hit.score
    if seeds:
        top_score = max(s for _, s in seeds) or 1.0
        for eid, s in seeds:
            w = s / top_score
            for url in entity_urls().get(eid, ()):
                score[url] += 2.0 * w
            for n in list(neighbours().get(eid, ()))[:25]:
                for url in entity_urls().get(n, ()):
                    score[url] += 0.3 * w
    for url, a in by_url().items():
        if a["source"] in cons["outlets"]:
            score[url] += 1.5 if score.get(url) else 0.0
        if a["published_at"][:10] in cons["dates"]:
            score[url] += 1.5 if score.get(url) else 0.0
    ranked = sorted(score, key=lambda u: -score[u])[:top]
    return ranked, {"seeds": [e for e, _ in seeds[:8]], "constraints": {k: sorted(v) for k, v in cons.items()}}


def graph_facts(urls: list[str], seeds: list[str], limit: int = 12) -> str:
    seedset = set(seeds)
    lines = []
    for url in urls:
        a = by_url()[url]
        for f, t, to, _id in article_index().get(url, {}).get("relations", []):
            if f in seedset or to in seedset:
                lines.append(f"FACT ({a['source']}, {a['published_at'][:10]}): {f.split(':',1)[-1]} {t} {to.split(':',1)[-1]}")
    seen, out = set(), []
    for line in lines:
        if line not in seen:
            seen.add(line)
            out.append(line)
    return "\n".join(out[:limit])


async def graph_context(graph, q: str) -> dict:
    urls, why = await graph_candidates(graph, q)
    if not urls:
        ctx = vector_context(q)
        return {**ctx, "fallback": True, **why}
    sims = similarities(q)
    per = {u: sorted(windows_by_url()[u], key=lambda i: -sims[i]) for u in urls}
    # every graph-chosen article gets its best window first; the rest of the budget goes to the
    # most question-similar windows among those articles
    order = [per[u][0] for u in urls if per[u]]
    order += sorted((i for u in urls for i in per[u][1:]), key=lambda i: -sims[i])
    lead = graph_facts(urls, why["seeds"], limit=FACT_LINES)
    text, used = fill(order, BUDGET_TOKENS, lead=lead)
    return {"context": text, "windows": used, "articles": urls, "fallback": False, **why}
