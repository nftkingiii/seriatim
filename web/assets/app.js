const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const api = async (path, opts) => {
  const r = await fetch(path, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || `The server answered ${r.status}. Try again in a moment.`);
  return body;
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const day = (iso) => { if (!iso) return ""; const [y, m, d] = iso.slice(0, 10).split("-"); return `${Number(d)} ${MONTHS[Number(m) - 1]} ${y}`; };
const outlet = (s) => String(s || "").split("|")[0].trim();
const dateline = (c) => `${esc(outlet(c.source))}, ${esc(day(c.date))}${c.author ? `, by ${esc(c.author)}` : ""}`;
const KIND = { person: "Person", organization: "Organisation", product: "Product", event: "Event", location: "Place", sector: "Sector", outlet: "Outlet" };
const kind = (t) => KIND[String(t).toLowerCase()] || t;
const rel = (t) => t.replaceAll("_", " ").toLowerCase();
const pct = (v) => (v * 100).toFixed(1) + "%";

/* ---------- tabs ---------- */
const TABS = ["ask", "connect", "timeline", "sources", "bench"];
function show(tab, push = true) {
  document.querySelectorAll(".rail button").forEach((b) => (b.dataset.tab === tab ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
  document.querySelectorAll(".pane").forEach((p) => p.classList.toggle("on", p.id === tab));
  if (push) history.replaceState(null, "", tab === "ask" ? "/" : `/${tab}`);
  const titles = { ask: "Ask", connect: "Connect", timeline: "Timeline", sources: "Sources", bench: "Benchmark", notfound: "Not found" };
  document.title = `${titles[tab] || "Seriatim"}: Seriatim`;
  if (tab === "sources") loadSources();
  if (tab === "bench") loadBench();
}
document.querySelectorAll(".rail button").forEach((b) => b.addEventListener("click", () => show(b.dataset.tab)));

/* ---------- ask ---------- */
$("#tries").innerHTML = (window.SERIATIM_EXAMPLES || []).map((q) => `<button class="try" type="button">${esc(q)}</button>`).join("");
$("#tries").addEventListener("click", (e) => {
  const b = e.target.closest(".try");
  if (b) { $("#q").value = b.textContent; $("#askForm").requestSubmit(); }
});

$("#askForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("#q").value.trim();
  if (q.length < 8) { $("#askOut").innerHTML = `<p class="err">Write the question out in full, at least a few words.</p>`; $("#q").focus(); return; }
  const btn = $("#askForm .primary");
  btn.disabled = true; btn.textContent = "Reading…";
  $("#askOut").innerHTML = `<p class="loading">Searching the graph, then asking the model. This takes a few seconds.</p>`;
  try {
    const r = await api("/api/ask", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ q }) });
    const explain = esc(r.explanation).replace(/\[(\d+)\]/g, (m, n) => `<sup><a href="#" data-cite="${n}" aria-label="Source ${n}">${n}</a></sup>`);
    const verdict = { answerable: "covers every part of the question", partial: "covers part of the question", uncertain: "holds the terms, but they don't clearly connect", not_answerable: "does not cover this question" }[r.answerable.verdict] || r.answerable.verdict;
    $("#askOut").innerHTML = `
      <article class="card">
        <p class="answer"><mark>${esc(r.answer || "No short answer")}</mark></p>
        <p class="explain">${explain}</p>
        <p class="meta">${r.answerable.verdict === "unchecked" ? "SelfGraph's coverage check took too long on this server, so it was skipped for this answer." : `Before the model answered, SelfGraph checked that the graph <strong>${esc(verdict)}</strong>.`}
          ${r.fallback ? "No entity matched, so the text was chosen by similarity alone." : ""}
          Graph search took ${r.timing.retrieval_s} s and the answer ${r.timing.llm_s} s, at a cost of $${r.usd.toFixed(5)}.</p>
      </article>
      <h2>Sources</h2>
      <ol class="cites">${r.citations.map((c) => `<li><a href="#" data-url="${esc(c.url)}">${esc(c.title)}</a><span class="dateline">${dateline(c)}</span></li>`).join("")}</ol>
      ${r.seeds.length ? `<h2>People and organisations it matched</h2><div class="tries">${r.seeds.map((s) => `<button class="ent" data-ent="${esc(s.id)}">${esc(s.name)}</button>`).join("")}</div>` : ""}
      ${r.facts.length ? `<h2>Dated facts from the graph</h2><ul class="facts">${r.facts.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>` : ""}`;
    $("#askOut").dataset.cites = JSON.stringify(r.citations.map((c) => c.url));
  } catch (err) {
    $("#askOut").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  } finally {
    btn.disabled = false; btn.textContent = "Ask";
  }
});

document.addEventListener("click", (e) => {
  const cite = e.target.closest("[data-cite]");
  if (cite) {
    e.preventDefault();
    const u = JSON.parse($("#askOut").dataset.cites || "[]")[Number(cite.dataset.cite) - 1];
    if (u) openSource(u);
    return;
  }
  const src = e.target.closest("[data-url]");
  if (src) { e.preventDefault(); openSource(src.dataset.url); return; }
  const ent = e.target.closest("[data-ent]");
  if (ent) { e.preventDefault(); $("#drawer").hidden = true; show("timeline"); loadEntity(ent.dataset.ent, ent.textContent.trim()); }
});

/* ---------- entity pickers ---------- */
const chosen = {};
document.querySelectorAll(".pick").forEach((box) => {
  const input = $("input", box), list = $("ul", box);
  let timer, active = -1;
  const items = () => [...list.querySelectorAll("li[data-id]")];
  const choose = (li) => {
    input.value = li.dataset.name;
    input.classList.add("chosen");
    chosen[box.dataset.slot] = li.dataset.id;
    list.classList.remove("open");
    if (box.dataset.slot === "t") loadEntity(li.dataset.id, li.dataset.name);
    else if (chosen.a && chosen.b) connect();
  };
  input.addEventListener("input", () => {
    clearTimeout(timer);
    delete chosen[box.dataset.slot];
    input.classList.remove("chosen");
    const q = input.value.trim();
    if (q.length < 2) { list.classList.remove("open"); return; }
    timer = setTimeout(async () => {
      const rows = await api(`/api/entities?q=${encodeURIComponent(q)}`).catch(() => []);
      active = -1;
      list.innerHTML = rows.length
        ? rows.map((r) => `<li role="option" data-id="${esc(r.id)}" data-name="${esc(r.name)}"><span>${esc(r.name)}</span><span class="kind">${esc(kind(r.type))}</span></li>`).join("")
        : `<li class="empty">Nothing in the graph by that name. Try a shorter spelling.</li>`;
      list.classList.add("open");
    }, 180);
  });
  input.addEventListener("keydown", (e) => {
    const all = items();
    if (!list.classList.contains("open") || !all.length) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      active = (active + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length;
      all.forEach((li, i) => li.classList.toggle("active", i === active));
    } else if (e.key === "Enter") {
      e.preventDefault();
      choose(all[Math.max(active, 0)]);
    } else if (e.key === "Escape") list.classList.remove("open");
  });
  list.addEventListener("mousedown", (e) => { const li = e.target.closest("li[data-id]"); if (li) { e.preventDefault(); choose(li); } });
  input.addEventListener("blur", () => setTimeout(() => list.classList.remove("open"), 120));
});

/* ---------- connect ---------- */
async function connect() {
  $("#connectOut").innerHTML = `<p class="loading">Walking the graph between them.</p>`;
  try {
    const r = await api(`/api/connect?a=${encodeURIComponent(chosen.a)}&b=${encodeURIComponent(chosen.b)}`);
    if (!r.found) {
      $("#connectOut").innerHTML = `<div class="card"><p>No chain of reported relations links ${esc(r.start.name)} and ${esc(r.end.name)} within four steps.</p></div>`;
      return;
    }
    let html = `<div class="node"><div class="n">${esc(r.start.name)}</div><div class="kind">${esc(kind(r.start.type))}</div></div>`;
    for (const s of r.steps) {
      const when = s.relation.event_time ? `, ${day(s.relation.event_time)}` : "";
      const label = s.direction === "in" ? `is ${rel(s.relation.type)} of` : rel(s.relation.type);
      html += `<div class="edge">${esc(label)}<span class="kind">${esc(when.slice(2))}</span></div>`;
      html += `<div class="node"><a href="#" data-ent="${esc(s.entity.id)}" class="n">${esc(s.entity.name)}</a><div class="kind">${esc(kind(s.entity.type))}</div></div>`;
    }
    const steps = r.steps.length === 1 ? "one step" : `${r.steps.length} steps`;
    $("#connectOut").innerHTML = `<div class="card"><p class="note">Connected in ${steps}.</p><div class="chain">${html}</div></div>
      ${r.shared_articles.length ? `<h2>Articles that name both</h2><ol class="cites plain">${r.shared_articles.map((c) => `<li><a href="#" data-url="${esc(c.url)}">${esc(c.title)}</a><span class="dateline">${dateline(c)}</span></li>`).join("")}</ol>` : ""}`;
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
  $("#pt").value = name || "";
  $("#timelineOut").innerHTML = `<p class="loading">Loading ${esc(name || id)}.</p>`;
  try {
    const r = await api(`/api/entity/${encodeURIComponent(id)}${asOf ? `?as_of=${asOf}` : ""}`);
    if (current !== id) return;
    const days = Math.round((DAYN - DAY0) / 864e5);
    const pos = asOf ? Math.round((Date.parse(asOf) - DAY0) / 864e5) : days;
    const n = r.entity.sources;
    $("#timelineOut").innerHTML = `
      <div class="card">
        <p class="answer">${esc(r.entity.name)}</p>
        <p class="meta">${esc(kind(r.entity.type))}, named in ${n} source${n === 1 ? "" : "s"}${r.entity.aliases.length ? `, also written as ${esc(r.entity.aliases.join(", "))}` : ""}.</p>
        <div class="slider"><label for="asOf">Graph as of</label><input type="range" min="0" max="${days}" value="${pos}" id="asOf"><output id="asOfLabel">${asOf ? day(asOf) : "today"}</output></div>
      </div>
      <h2>Reported relations${asOf ? `, as known on ${esc(day(asOf))}` : ""}</h2>
      ${r.relations.length ? `<ul class="tl">${r.relations.map((x) => `<li class="${x.current ? "" : "old"}"><span class="d">${esc(day(x.event_time) || "Undated")}</span><span class="${x.ended ? "ended" : ""}"><a href="#" data-ent="${esc(x.from)}">${esc(x.from_name)}</a> ${esc(rel(x.type))} <a href="#" data-ent="${esc(x.to)}">${esc(x.to_name)}</a></span>${x.ended ? ` <span class="kind">replaced on ${esc(day(x.ended))}</span>` : ""}</li>`).join("")}</ul>` : `<p class="empty">Nothing about ${esc(r.entity.name)} had been reported by this date.</p>`}
      <h2>Articles</h2>
      ${r.articles.length ? `<ul class="tl">${r.articles.map((c) => `<li><span class="d">${esc(day(c.date))}</span><a href="#" data-url="${esc(c.url)}">${esc(c.title)}</a> <span class="kind">${esc(outlet(c.source))}</span></li>`).join("")}</ul>` : `<p class="empty">No article in the index names this entity.</p>`}`;
    const range = $("#asOf");
    const at = () => (Number(range.value) >= days ? null : iso(DAY0 + range.value * 864e5));
    range.addEventListener("input", () => { $("#asOfLabel").textContent = at() ? day(at()) : "today"; });
    range.addEventListener("change", () => loadEntity(id, r.entity.name, at()));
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
    if (!r.rows.length) { $("#srcOut").innerHTML = `<p class="empty">No article title or outlet contains “${esc(q)}”.</p>`; return; }
    $("#srcOut").innerHTML = `<p class="note">${r.indexed} of ${r.total} articles are in the graph. Showing the ${r.rows.length} newest${q ? ` that match “${esc(q)}”` : ""}.</p>
      <div class="tablewrap"><table><thead><tr><th>Date</th><th>Article</th><th>Outlet</th><th class="num">Entities</th><th class="num">Relations</th></tr></thead><tbody>
      ${r.rows.map((x) => `<tr class="row"><td>${esc(day(x.date))}</td><td><a href="#" data-url="${esc(x.url)}">${esc(x.title)}</a></td><td>${esc(outlet(x.source))}</td><td class="num">${x.entities}</td><td class="num">${x.relations}</td></tr>`).join("")}
      </tbody></table></div>`;
  } catch (err) {
    $("#srcOut").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}
$("#srcQ").addEventListener("input", () => { clearTimeout(srcTimer); srcTimer = setTimeout(loadSources, 220); });

let lastFocus = null;
async function openSource(url) {
  const d = $("#drawer");
  lastFocus = document.activeElement;
  d.hidden = false;
  d.innerHTML = `<p class="loading">Opening the article.</p>`;
  try {
    const r = await api(`/api/source?url=${encodeURIComponent(url)}`);
    d.innerHTML = `<button class="x" type="button" id="closeDrawer">Close</button>
      <h3>${esc(r.title)}</h3><p class="note">${dateline(r)}. <a href="${esc(r.url)}" target="_blank" rel="noopener">Read the original</a></p>
      ${r.entities.length ? `<h2>What SelfGraph read from it</h2><div class="tries">${r.entities.map((x) => `<button class="ent" data-ent="${esc(x.id)}">${esc(x.name)}</button>`).join("")}</div>` : ""}
      ${r.relations.length ? `<h2>Relations</h2><ul class="facts">${r.relations.map((x) => `<li>${esc(x.from)} ${esc(rel(x.type))} ${esc(x.to)}</li>`).join("")}</ul>` : ""}
      <h2>Text</h2><div class="body">${esc(r.body)}</div>`;
    $("#closeDrawer").addEventListener("click", closeDrawer);
    $("#closeDrawer").focus();
  } catch (err) {
    d.innerHTML = `<button class="x" type="button" id="closeDrawer">Close</button><p class="err">${esc(err.message)}</p>`;
    $("#closeDrawer").addEventListener("click", closeDrawer);
  }
}
function closeDrawer() { $("#drawer").hidden = true; if (lastFocus) lastFocus.focus(); }
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#drawer").hidden) closeDrawer(); });

/* ---------- benchmark ---------- */
async function loadBench() {
  const r = await api("/api/benchmark").catch(() => ({ status: "error" }));
  if (!r.arms) {
    $("#benchOut").innerHTML = `<p class="empty">The held-out results are not published on this server yet. Every number can be rerun with <code>make eval</code>.</p>`;
    return;
  }
  const g = r.arms.graph, v = r.arms.vector;
  const rows = [
    ["Answers right, official metric", "accuracy", pct, true],
    ["Answers right, strict exact match", "exact", pct, true],
    ["Gold evidence articles that reached the model", "evidence_recall", pct, true],
    ["Questions where all the evidence reached the model", "evidence_complete", pct, true],
    ["Cost per question", "usd_per_q", (x) => "$" + x.toFixed(5), false],
    ["Time per question, median", "latency_p50", (x) => x.toFixed(2) + " s", false],
    ["Time per question, slowest 5%", "latency_p95", (x) => x.toFixed(2) + " s", false],
  ];
  const typeName = { comparison_query: "Comparing two reports", temporal_query: "Which was reported first", inference_query: "Linking facts across articles", null_query: "No answer in the archive" };
  $("#benchOut").innerHTML = `<p class="note">${r.n.toLocaleString()} questions on the ${esc(r.split)} split, answered by ${esc(r.model)}, at commit <a href="https://github.com/nftkingiii/seriatim/commit/${esc(r.commit)}">${esc((r.commit || "").slice(0, 7))}</a>.</p>
    <div class="tablewrap"><table><thead><tr><th></th><th class="num">Seriatim graph</th><th class="num">Vector search</th></tr></thead><tbody>
    ${rows.map(([label, k, f, higher]) => {
      if (g[k] == null || v[k] == null) return "";
      const better = g[k] === v[k] ? null : (higher ? g[k] > v[k] : g[k] < v[k]) ? "g" : "v";
      return `<tr><td>${label}</td><td class="num ${better === "g" ? "win" : ""}">${f(g[k])}</td><td class="num ${better === "v" ? "win" : ""}">${f(v[k])}</td></tr>`;
    }).join("")}
    </tbody></table></div>
    ${r.by_type ? `<h2>By kind of question, official metric</h2><div class="tablewrap"><table><thead><tr><th></th><th class="num">Questions</th><th class="num">Graph</th><th class="num">Vector</th></tr></thead><tbody>
      ${Object.entries(r.by_type).map(([t, x]) => `<tr><td>${esc(typeName[t] || t)}</td><td class="num">${x.n}</td><td class="num ${x.graph > x.vector ? "win" : ""}">${pct(x.graph)}</td><td class="num ${x.vector > x.graph ? "win" : ""}">${pct(x.vector)}</td></tr>`).join("")}
      </tbody></table></div>` : ""}
    <p class="note" style="margin-top:24px">The kind of each question is used only to break down these results, never to retrieve or answer. The graph is slower because every question runs a SelfGraph search over HydraDB first. Method, tuning record and the raw output of every run are in the <a href="https://github.com/nftkingiii/seriatim#benchmark">README</a>.</p>`;
}

/* ---------- boot ---------- */
const path = location.pathname.replace(/^\/|\/$/g, "");
if (!path) show("ask", false);
else if (TABS.includes(path)) show(path, false);
else show("notfound", false);
