const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const api = async (path, opts) => {
  const r = await fetch(path, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || `Request failed (${r.status})`);
  return body;
};

const EXAMPLES = window.SERIATIM_EXAMPLES || [];

/* ---------- tabs ---------- */
function show(tab) {
  document.querySelectorAll(".rail button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  document.querySelectorAll(".pane").forEach((p) => p.classList.toggle("on", p.id === tab));
  history.replaceState(null, "", tab === "ask" ? "/" : `/${tab}`);
  if (tab === "sources") loadSources();
  if (tab === "bench") loadBench();
}
document.querySelectorAll(".rail button").forEach((b) => b.addEventListener("click", () => show(b.dataset.tab)));

/* ---------- ask ---------- */
$("#tries").innerHTML = EXAMPLES.map((q) => `<button class="chip" type="button">${esc(q)}</button>`).join("");
$("#tries").addEventListener("click", (e) => {
  if (e.target.matches(".chip")) { $("#q").value = e.target.textContent; $("#askForm").requestSubmit(); }
});

$("#askForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("#q").value.trim();
  if (!q) return;
  const btn = $("#askForm button");
  btn.disabled = true;
  $("#askOut").innerHTML = `<div class="loading">Reading the graph</div>`;
  try {
    const r = await api("/api/ask", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ q }) });
    const explain = esc(r.explanation).replace(/\[(\d+)\]/g, (m, n) => `<sup><a href="#" data-cite="${n}">[${n}]</a></sup>`);
    $("#askOut").innerHTML = `
      <div class="card">
        <div class="answer">${esc(r.answer || "No short answer")}</div>
        <p class="explain">${explain}</p>
        <div class="meta">
          <span class="verdict v-${esc(r.answerable.verdict)}" title="SelfGraph check_answerable, run before the model">graph says: ${esc(r.answerable.verdict.replace("_", " "))}</span>
          <span>retrieval ${r.timing.retrieval_s}s</span><span>model ${r.timing.llm_s}s</span><span>$${r.usd.toFixed(5)}</span>
          ${r.fallback ? `<span class="err">no graph match, used similarity search</span>` : ""}
        </div>
      </div>
      ${r.seeds.length ? `<h2>Entities the graph matched</h2><div class="tries">${r.seeds.map((s) => `<button class="chip ent" data-ent="${esc(s.id)}">${esc(s.name)}</button>`).join("")}</div>` : ""}
      <h2>Sources</h2>
      <ol class="cites">${r.citations.map((c) => `<li><a href="#" data-url="${esc(c.url)}">${esc(c.title)}</a> <span class="src">${esc(c.source)} · ${esc(c.date)}</span></li>`).join("")}</ol>
      ${r.facts.length ? `<h2>Dated facts from the graph</h2><ul class="facts">${r.facts.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>` : ""}`;
    $("#askOut").dataset.cites = JSON.stringify(r.citations.map((c) => c.url));
  } catch (err) {
    $("#askOut").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  } finally {
    btn.disabled = false;
  }
});

document.addEventListener("click", (e) => {
  const cite = e.target.closest("[data-cite]");
  if (cite) {
    e.preventDefault();
    const urls = JSON.parse($("#askOut").dataset.cites || "[]");
    const u = urls[Number(cite.dataset.cite) - 1];
    if (u) openSource(u);
  }
  const src = e.target.closest("[data-url]");
  if (src) { e.preventDefault(); openSource(src.dataset.url); }
  const ent = e.target.closest("[data-ent]");
  if (ent) { e.preventDefault(); show("timeline"); loadEntity(ent.dataset.ent, ent.textContent); }
});

/* ---------- entity pickers ---------- */
const chosen = {};
document.querySelectorAll(".pick").forEach((box) => {
  const input = $("input", box), list = $("ul", box);
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    delete chosen[box.dataset.slot];
    input.classList.remove("chosen");
    const q = input.value.trim();
    if (q.length < 2) { list.classList.remove("open"); return; }
    timer = setTimeout(async () => {
      const rows = await api(`/api/entities?q=${encodeURIComponent(q)}`).catch(() => []);
      list.innerHTML = rows.length
        ? rows.map((r) => `<li data-id="${esc(r.id)}" data-name="${esc(r.name)}"><span>${esc(r.name)}</span><span class="type">${esc(r.type)}</span></li>`).join("")
        : `<li class="empty">No match in the graph</li>`;
      list.classList.add("open");
    }, 220);
  });
  list.addEventListener("click", (e) => {
    const li = e.target.closest("li[data-id]");
    if (!li) return;
    input.value = li.dataset.name;
    input.classList.add("chosen");
    chosen[box.dataset.slot] = li.dataset.id;
    list.classList.remove("open");
    if (box.dataset.slot === "t") loadEntity(li.dataset.id, li.dataset.name);
    else if (chosen.a && chosen.b) connect();
  });
  input.addEventListener("blur", () => setTimeout(() => list.classList.remove("open"), 180));
});

/* ---------- connect ---------- */
async function connect() {
  $("#connectOut").innerHTML = `<div class="loading">Walking the graph</div>`;
  try {
    const r = await api(`/api/connect?a=${encodeURIComponent(chosen.a)}&b=${encodeURIComponent(chosen.b)}`);
    if (!r.found) {
      $("#connectOut").innerHTML = `<div class="card">No chain of reported relations links ${esc(r.start.name)} and ${esc(r.end.name)} within four steps.</div>`;
      return;
    }
    let html = `<div class="node"><div class="n">${esc(r.start.name)}</div><div class="type">${esc(r.start.type)}</div></div>`;
    for (const s of r.steps) {
      const label = s.relation.type.replaceAll("_", " ").toLowerCase();
      const when = s.relation.event_time ? s.relation.event_time.slice(0, 10) : "";
      html += `<div class="edge ${s.direction === "in" ? "in" : ""}" title="${esc(when)}">${s.direction === "in" ? "← " : ""}${esc(label)}${s.direction === "out" ? " →" : ""}</div>`;
      html += `<div class="node"><a href="#" data-ent="${esc(s.entity.id)}" class="n">${esc(s.entity.name)}</a><div class="type">${esc(s.entity.type)}</div></div>`;
    }
    $("#connectOut").innerHTML = `<div class="card"><div class="chain">${html}</div></div>
      ${r.shared_articles.length ? `<h2>Articles that mention both</h2><ol class="cites">${r.shared_articles.map((c) => `<li><a href="#" data-url="${esc(c.url)}">${esc(c.title)}</a> <span class="src">${esc(c.source)} · ${esc(c.date)}</span></li>`).join("")}</ol>` : ""}`;
  } catch (err) {
    $("#connectOut").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}

/* ---------- timeline ---------- */
const DAY0 = Date.parse("2023-09-01"), DAYN = Date.parse("2024-01-01");
const iso = (t) => new Date(t).toISOString().slice(0, 10);
let current = null;

async function loadEntity(id, name, asOf) {
  current = id;
  $(".pick[data-slot=t] input").value = name || "";
  $("#timelineOut").innerHTML = `<div class="loading">Loading ${esc(name || id)}</div>`;
  try {
    const r = await api(`/api/entity/${encodeURIComponent(id)}${asOf ? `?as_of=${asOf}` : ""}`);
    if (current !== id) return;
    const days = Math.round((DAYN - DAY0) / 864e5);
    const pos = asOf ? Math.round((Date.parse(asOf) - DAY0) / 864e5) : days;
    $("#timelineOut").innerHTML = `
      <div class="card">
        <div class="answer" style="color:var(--ink)">${esc(r.entity.name)}</div>
        <div class="meta"><span class="type">${esc(r.entity.type)}</span><span>${r.entity.sources} sources</span>${r.entity.aliases.length ? `<span>also: ${esc(r.entity.aliases.join(", "))}</span>` : ""}</div>
        <div class="slider"><span>graph as of</span><input type="range" min="0" max="${days}" value="${pos}" id="asOf"><span id="asOfLabel">${asOf || "now"}</span></div>
      </div>
      <h2>Reported relations${asOf ? ` known by ${esc(asOf)}` : ""}</h2>
      ${r.relations.length ? `<ul class="tl">${r.relations.map((x) => `<li class="${x.current ? "" : "old"}"><span class="d">${esc((x.event_time || "").slice(0, 10) || "undated")}</span><span class="${x.ended ? "ended" : ""}"><a href="#" data-ent="${esc(x.from)}">${esc(x.from_name)}</a> ${esc(x.type.replaceAll("_", " ").toLowerCase())} <a href="#" data-ent="${esc(x.to)}">${esc(x.to_name)}</a></span>${x.ended ? ` <span class="src">superseded ${esc(x.ended.slice(0, 10))}</span>` : ""}</li>`).join("")}</ul>` : `<p class="empty">Nothing recorded by this date.</p>`}
      <h2>Articles</h2>
      <ul class="tl">${r.articles.map((c) => `<li><span class="d">${esc(c.date)}</span><a href="#" data-url="${esc(c.url)}">${esc(c.title)}</a> <span class="src">${esc(c.source)}</span></li>`).join("") || `<li class="empty">None indexed</li>`}</ul>`;
    const range = $("#asOf");
    range.addEventListener("input", () => { $("#asOfLabel").textContent = Number(range.value) >= days ? "now" : iso(DAY0 + range.value * 864e5); });
    range.addEventListener("change", () => loadEntity(id, r.entity.name, Number(range.value) >= days ? null : iso(DAY0 + range.value * 864e5)));
  } catch (err) {
    $("#timelineOut").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}

/* ---------- sources ---------- */
let srcTimer;
async function loadSources() {
  const q = $("#srcQ").value.trim();
  try {
    const r = await api(`/api/sources?q=${encodeURIComponent(q)}`);
    $("#srcOut").innerHTML = `<p class="src">${r.indexed} of ${r.total} articles indexed into the graph</p>
      <table><thead><tr><th>Date</th><th>Title</th><th>Outlet</th><th>Entities</th><th>Relations</th></tr></thead><tbody>
      ${r.rows.map((x) => `<tr class="row" data-url="${esc(x.url)}"><td class="num">${esc(x.date)}</td><td>${esc(x.title)}</td><td>${esc(x.source)}</td><td class="num">${x.entities}</td><td class="num">${x.relations}</td></tr>`).join("")}
      </tbody></table>`;
  } catch (err) {
    $("#srcOut").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}
$("#srcQ").addEventListener("input", () => { clearTimeout(srcTimer); srcTimer = setTimeout(loadSources, 250); });

async function openSource(url) {
  const d = $("#drawer");
  d.hidden = false;
  d.innerHTML = `<div class="loading">Opening</div>`;
  try {
    const r = await api(`/api/source?url=${encodeURIComponent(url)}`);
    d.innerHTML = `<button class="x" onclick="this.parentElement.hidden=true">Close</button>
      <h3>${esc(r.title)}</h3><p class="src">${esc(r.source)} · ${esc(r.date)}${r.author ? ` · ${esc(r.author)}` : ""} · <a href="${esc(r.url)}" target="_blank" rel="noopener">original</a></p>
      ${r.entities.length ? `<h2>Extracted entities</h2><div class="tries">${r.entities.map((x) => `<button class="chip ent" data-ent="${esc(x.id)}">${esc(x.name)}</button>`).join("")}</div>` : ""}
      ${r.relations.length ? `<h2>Extracted relations</h2><ul class="facts">${r.relations.map((x) => `<li>${esc(x.from)} ${esc(x.type.replaceAll("_", " ").toLowerCase())} ${esc(x.to)}</li>`).join("")}</ul>` : ""}
      <h2>Text</h2><div class="body">${esc(r.body)}</div>`;
  } catch (err) {
    d.innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#drawer").hidden = true; });

/* ---------- benchmark ---------- */
async function loadBench() {
  const r = await api("/api/benchmark").catch(() => ({ status: "error" }));
  if (r.status === "pending" || r.status === "error") {
    $("#benchOut").innerHTML = `<p class="empty">The held-out run has not been published yet. Rerun it yourself with <code>make eval</code>.</p>`;
    return;
  }
  const arms = r.arms || {};
  const rows = [
    ["Accuracy, official metric", "accuracy", (v) => (v * 100).toFixed(1) + "%"],
    ["Exact match, strict", "exact", (v) => (v * 100).toFixed(1) + "%"],
    ["Gold evidence articles retrieved", "evidence_recall", (v) => (v * 100).toFixed(1) + "%"],
    ["Questions with all evidence retrieved", "evidence_complete", (v) => (v * 100).toFixed(1) + "%"],
    ["Cost per question", "usd_per_q", (v) => "$" + v.toFixed(5)],
    ["Latency p50", "latency_p50", (v) => v.toFixed(2) + "s"],
    ["Latency p95", "latency_p95", (v) => v.toFixed(2) + "s"],
  ];
  const g = arms.graph || {}, v = arms.vector || {};
  $("#benchOut").innerHTML = `<p class="src">${esc(r.split || "")} · ${r.n || ""} questions · model ${esc(r.model || "")} · commit ${esc((r.commit || "").slice(0, 7))}</p>
    <table><thead><tr><th></th><th>Seriatim graph</th><th>Vector RAG</th></tr></thead><tbody>
    ${rows.map(([label, k, f]) => {
      if (g[k] == null || v[k] == null) return "";
      const better = k.startsWith("latency") || k === "usd_per_q" ? g[k] < v[k] : g[k] > v[k];
      return `<tr><td>${label}</td><td class="num ${better ? "win" : ""}">${f(g[k])}</td><td class="num">${f(v[k])}</td></tr>`;
    }).join("")}
    </tbody></table>
    ${r.by_type ? `<h2>By question type</h2><table><thead><tr><th>Type</th><th>n</th><th>Graph</th><th>Vector</th></tr></thead><tbody>
      ${Object.entries(r.by_type).map(([t, x]) => `<tr><td>${esc(t)}</td><td class="num">${x.n}</td><td class="num ${x.graph > x.vector ? "win" : ""}">${(x.graph * 100).toFixed(1)}%</td><td class="num">${(x.vector * 100).toFixed(1)}%</td></tr>`).join("")}
      </tbody></table>` : ""}
    <p class="src" style="margin-top:18px">Question types are used only to report results, never to retrieve or answer.</p>`;
}

/* ---------- boot ---------- */
const start = location.pathname.replace("/", "");
show(["connect", "timeline", "sources", "bench"].includes(start) ? start : "ask");
