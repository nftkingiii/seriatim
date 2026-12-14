"""Seriatim web app: ask the news graph, connect two names, walk an entity's timeline,
browse sources, and read the benchmark. Every graph read goes through SelfGraph on HydraDB.

Run: uv run uvicorn seriatim.app:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from seriatim import budget
from seriatim.answer import ask
from seriatim.articles import by_url, header, windows
from seriatim.graph import open_graph
from seriatim.retrieve import article_index, entity_urls, graph_context

NAMESPACE = os.environ.get("SERIATIM_NAMESPACE", "news")
WEB = Path(__file__).resolve().parent.parent / "web"
RESULTS = Path("results/summary.json")
ASK_LIMIT_PER_HOUR = int(os.environ.get("SERIATIM_ASKS_PER_HOUR", "30"))
ASK_CAP_USD = float(os.environ.get("SERIATIM_APP_CAP_USD", "0.25"))

STATE: dict = {}
HITS: dict[str, deque] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with open_graph(NAMESPACE) as graph:
        STATE["graph"] = graph
        windows()
        article_index()
        yield


app = FastAPI(title="Seriatim", lifespan=lifespan)


def g():
    return STATE["graph"]


def short(eid: str) -> str:
    return eid.split(":", 1)[-1].replace("-", " ")


def ent(e) -> dict:
    return {"id": e.id, "name": e.name, "type": e.type, "aliases": e.aliases[:6], "sources": e.source_count}


def rel(r) -> dict:
    return {
        "id": r.id, "from": r.from_entity, "type": r.type, "to": r.to_entity,
        "event_time": r.event_time.isoformat() if r.event_time else None,
        "current": r.is_current, "sources": r.source_count,
        "ended": r.invalidated_at.isoformat() if r.invalidated_at else None,
    }


def article_card(url: str) -> dict:
    a = by_url()[url]
    return {"url": url, "title": a["title"], "source": a["source"], "date": a["published_at"][:10], "author": a.get("author")}


def rate_limit(request: Request) -> None:
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    now, q = time.time(), HITS[ip]
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= ASK_LIMIT_PER_HOUR:
        raise HTTPException(429, "Hourly question limit reached for this address. Try again later.")
    q.append(now)


ASK_PROMPT = """You answer questions about a news archive using only the numbered sources below.
Write two to four plain sentences. Cite every claim with the source number in brackets, like [2].
If the sources do not settle the question, say what is missing instead of guessing.
Then on a last line write: ANSWER: <the shortest answer, a word or entity, or Insufficient Information>

Question: {q}

{facts}

Sources:
{sources}"""


CHECK_SECONDS = float(os.environ.get("SERIATIM_CHECK_SECONDS", "8"))


async def answerable(q: str):
    """SelfGraph's pre-answer coverage check. It scans relations, which can outrun a small host;
    after a timeout it is skipped for ten minutes so it doesn't hold the graph for every visitor."""
    if time.time() < STATE.get("check_off_until", 0):
        return None
    try:
        return await asyncio.wait_for(g().check_answerable(q), CHECK_SECONDS)
    except Exception:
        STATE["check_off_until"] = time.time() + 600
        return None


@app.post("/api/ask")
async def api_ask(request: Request) -> dict:
    body = await request.json()
    q = (body.get("q") or "").strip()[:400]
    if len(q) < 8:
        raise HTTPException(400, "Ask a full question.")
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise HTTPException(503, "Asking is switched off on this server because no model key is set. Connect, Timeline, Sources and Benchmark still work.")
    rate_limit(request)
    if budget.summary("app")["usd"] >= ASK_CAP_USD:
        raise HTTPException(503, "The demo's model budget is used up. Retrieval-only tabs still work.")
    t0 = time.time()
    report = await answerable(q)
    try:
        ctx = await graph_context(g(), q)
    except Exception as exc:  # HydraDB query timeout under load: say so instead of a bare 500
        raise HTTPException(503, "The graph is busy and the search timed out. Try again in a minute.") from exc
    retrieval_s = time.time() - t0
    numbered, cites = [], []
    for wid in ctx["windows"]:
        w = windows()[wid]
        if w["url"] not in [c["url"] for c in cites]:
            cites.append(article_card(w["url"]))
        n = [c["url"] for c in cites].index(w["url"]) + 1
        numbered.append(f"[{n}] {w['text']}")
    facts = ctx["context"].split("\n\n--------------\n\n")[0] if ctx["context"].startswith("FACT") else ""
    prompt = ASK_PROMPT.format(q=q, facts=f"Graph facts:\n{facts}" if facts else "", sources="\n\n".join(numbered))
    out = await ask(prompt, tag="app", max_tokens=320)
    text = out["answer"]
    m = re.search(r"ANSWER:\s*(.+)\s*$", text)
    return {
        "question": q,
        "answer": m.group(1).strip() if m else "",
        "explanation": text[: m.start()].strip() if m else text,
        "citations": cites,
        "facts": [line[5:].strip() for line in facts.splitlines()],
        "answerable": ({"verdict": report.verdict, "missing": report.missing, "connected": report.connected,
                        "terms": [{"term": t.term, "status": t.status} for t in report.terms]}
                       if report else {"verdict": "unchecked", "missing": [], "connected": None, "terms": []}),
        "seeds": [{"id": s, "name": short(s)} for s in ctx.get("seeds", [])],
        "constraints": ctx.get("constraints", {}),
        "fallback": ctx.get("fallback", False),
        "timing": {"retrieval_s": round(retrieval_s, 2), "llm_s": out["llm_seconds"]},
        "usd": round(out["usd"], 6),
    }


def _local_names() -> list[tuple[str, str, int]]:
    """(id, lowercase name, article count) for every entity the article index holds; built once."""
    if "names" not in STATE:
        counts: dict[str, int] = defaultdict(int)
        for row in article_index().values():
            for e in row["entities"]:
                counts[e] += 1
        STATE["names"] = sorted(((e, short(e).lower(), n) for e, n in counts.items()
                                 if e.split(":", 1)[0] not in ("article", "outlet")), key=lambda x: -x[2])
    return STATE["names"]


@app.get("/api/entities")
async def api_entities(q: str, limit: int = 8) -> list[dict]:
    ql = q.strip().lower()[:80]
    limit = min(limit, 20)
    # instant: names SelfGraph extracted, prefix matches first, most-reported first
    hits = [x for x in _local_names() if x[1].startswith(ql)] + [x for x in _local_names() if f" {ql}" in f" {x[1]}" and not x[1].startswith(ql)]
    out = [{"id": e, "name": name.title(), "type": e.split(":", 1)[0].title(), "aliases": [], "sources": n, "matched": "name"}
           for e, name, n in hits[:limit]]
    if not out:  # nothing extracted under that spelling: fall back to SelfGraph's fuzzy, alias-aware lookup
        seen = {o["id"] for o in out}
        for m in await g().entities.find(q.strip()[:80], fuzzy=True, limit=limit):
            if m.entity.type != "Article" and m.entity.id not in seen:
                out.append({**ent(m.entity), "score": round(m.score, 3), "matched": m.matched})
    return out[:limit]


@app.get("/api/connect")
async def api_connect(a: str, b: str, depth: int = 4) -> dict:
    p = await g().find_path(a, b, max_depth=min(depth, 5), direction="both")
    steps = [{"relation": rel(s.relation), "direction": s.direction, "entity": ent(s.entity)} for s in p.steps]
    shared = sorted(entity_urls().get(a, set()) & entity_urls().get(b, set()))
    return {"found": p.found, "start": ent(p.start), "end": ent(p.end), "steps": steps,
            "shared_articles": [article_card(u) for u in shared[:10]]}


@app.get("/api/entity/{eid}")
async def api_entity(eid: str, as_of: str | None = None) -> dict:
    e = await g().entities.get(eid)
    if e is None:
        raise HTTPException(404, "No such entity.")
    nb = await g().neighbors(eid, depth=1, limit=40, as_of=as_of or None)
    names = {n.entity.id: n.entity.name for n in nb.neighbors}
    names[e.id] = e.name
    rels = sorted((rel(r) for r in nb.relations), key=lambda r: r["event_time"] or "")
    for r in rels:
        r["from_name"] = names.get(r["from"], short(r["from"]))
        r["to_name"] = names.get(r["to"], short(r["to"]))
    urls = sorted(entity_urls().get(eid, set()), key=lambda u: by_url()[u]["published_at"])
    return {"entity": ent(e), "as_of": as_of, "relations": rels,
            "neighbors": [{**ent(n.entity), "distance": n.distance} for n in nb.neighbors],
            "articles": [article_card(u) for u in urls]}


@app.get("/api/sources")
async def api_sources(q: str = "", limit: int = 60) -> dict:
    ql = q.lower().strip()
    rows = []
    for url, a in by_url().items():
        if ql and ql not in a["title"].lower() and ql not in a["source"].lower():
            continue
        row = article_index().get(url, {})
        rows.append({**article_card(url), "entities": len(row.get("entities", [])), "relations": len(row.get("relations", []))})
    rows.sort(key=lambda r: r["date"], reverse=True)
    return {"total": len(by_url()), "indexed": len(article_index()), "rows": rows[:limit]}


@app.get("/api/source")
async def api_source(url: str) -> dict:
    if url not in by_url():
        raise HTTPException(404, "Not in the corpus.")
    a = by_url()[url]
    row = article_index().get(url, {"entities": [], "relations": []})
    return {**article_card(url), "header": header(a), "body": a["body"][:6000],
            "entities": [{"id": e, "name": short(e), "type": e.split(":", 1)[0]} for e in row["entities"][:60]],
            "relations": [{"from": short(f), "type": t, "to": short(to)} for f, t, to, _ in row["relations"][:60]]}


@app.get("/api/benchmark")
async def api_benchmark() -> JSONResponse:
    if not RESULTS.exists():
        return JSONResponse({"status": "pending"})
    return JSONResponse(json.loads(RESULTS.read_text()))


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "namespace": NAMESPACE, "articles_indexed": len(article_index()),
            "ask_enabled": bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))}


app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


@app.get("/{path:path}")
async def index(path: str) -> FileResponse:
    return FileResponse(WEB / "index.html")
