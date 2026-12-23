"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const M = ["wealth", "lights", "elev", "road", "abroad"], DIGITS = { wealth: 2, lights: 2, elev: 0, road: 1, abroad: 1 };
const VIEWS = { map: "#map", places: "#places-view", compare: "#compare", method: "#method" };
const ICON = { map: "M9 4 3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14", places: "M4 6h16M4 12h16M4 18h16", compare: "M6 20V10M12 20V4M18 20v-7", method: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v5M12 8v.01",
  in: "M12 5v14M5 12h14", out: "M5 12h14", all: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" };
const icon = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICON[n]}"/></svg>`;

/* data */
const byId = {}, kids = {}, sorted = {};
for (const [level, type] of [["provinces", "province"], ["districts", "district"], ["munis", null]])
  for (const r of DATA[level]) { r.level = level; r.kind ??= type; byId[r.id] = r; if (r.up) (kids[r.up] ??= []).push(r); }
const lived = (level) => DATA[level].filter((r) => r.homes);        // parks have no households
function order() { for (const level of ["districts", "munis"]) { sorted[level] = {}; for (const m of M) sorted[level][m] = lived(level).map((r) => r[m]).filter((v) => v != null).sort((a, b) => a - b); } }
for (const r of places(DATA)) r.sample = r.wealth;
DATA.state = "sample"; order();
const below = (v, m, level) => { const a = sorted[level][m]; let lo = 0, hi = a.length; while (lo < hi) { const k = (lo + hi) >> 1; a[k] < v ? lo = k + 1 : hi = k; } return lo; };
const share = (v, m, level = "munis") => below(v, m, level) / Math.max(1, sorted[level][m].length - 1) * 100;
const cut = (m, level, i) => { const a = sorted[level][m]; return a[Math.min(a.length - 1, Math.floor(a.length * i / 5))]; };
const fifth = (r, m, level = r.level) => { if (r[m] == null || !r.homes) return null; let k = 0; while (k < 4 && r[m] >= cut(m, level, k + 1)) k++; return k; };
const colour = (k, m) => k == null ? "var(--none)" : `var(--${m === "wealth" ? "w" : "s"}${k})`;

/* state: kept in the address, so every view can be linked and Back works */
let S = {}, only = null, lang = "en", table = { level: "munis", prov: "", kind: "", text: "", sort: "name", down: false };
try { lang = localStorage.lang === "ne" ? "ne" : "en"; } catch {}
const T = () => TEXT[lang];
function read() {
  const h = new URLSearchParams(location.hash.slice(1)), pick = (k, ok, d) => ok(h.get(k)) ? h.get(k) : d;
  S = { view: pick("view", (v) => Object.hasOwn(VIEWS, v), "map"), m: pick("m", (v) => M.includes(v), "wealth"), level: pick("level", (v) => v === "districts", "munis"),
    p: pick("p", (v) => Object.hasOwn(byId, v), ""), cmp: (h.get("cmp") || "").split(",").filter((c) => Object.hasOwn(byId, c)).slice(0, 3) };
}
const link = (change) => { const s = { ...S, ...change }; return "#" + new URLSearchParams({ view: s.view, m: s.m, level: s.level, ...(s.p && { p: s.p }), ...(s.cmp.length && { cmp: s.cmp.join() }) }).toString().replaceAll("%2C", ","); };
const go = (change) => { location.hash = link(change); };

/* words */
const num = (v, d = 0) => v == null ? "–" : new Intl.NumberFormat("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d }).format(v).replace(/^-/, "−").replace(/\d/g, (x) => lang === "ne" ? "०१२३४५६७८९"[x] : x);
const val = (v, m) => v == null ? "–" : num(v, DIGITS[m]) + (T().m[m][1] ? (m === "abroad" ? "" : " ") + T().m[m][1] : "");
const label = (r) => lang === "ne" && r.ne || r.name;
const full = (r) => r.level === "munis" ? `${label(r)}, ${label(byId[r.up])}` : `${label(r)} (${T().kinds[r.kind]})`;
const esc = (s) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt()};`);        // for words that come from a backend
const notReal = () => DATA.state !== "model";
const badge = (m) => m === "wealth" && notReal() ? `<span class="badge">${T().state[DATA.state]}</span>` : "";
const note = () => notReal() ? `<p class="note"><b>${T().m.wealth[0]}:</b> ${T().stateNote[DATA.state]}${DATA.state === "error" ? ` (${esc(DATA.problem)}) <button id="retry" type="button">${T().retry}</button>` : ""}</p>` : "";
const strip = (r, m, level) => `<span class="strip" aria-hidden="true">${r[m] == null ? "" : `<i style="left:${share(r[m], m, level)}%"></i>`}</span>`;
const rowsOf = (list, m, sub) => `<ul class="list">${list.map((r) => `<li><button data-go="${r.id}"><span>${label(r)}${sub ? `<small>${sub(r)}</small>` : ""}</span>${strip(r, m)}<span class="v">${val(r[m], m)}</span></button></li>`).join("")}</ul>`;
const byValue = (m) => (a, b) => (a[m] ?? 1e9) - (b[m] ?? 1e9);

/* map */
const svg = $("#svg"), layer = {}, NS = "http://www.w3.org/2000/svg";
let box, home, frame;
const shape = (r) => `<path data-id="${r.id}" d="${r.d}"/>`;
$("#munis").innerHTML = DATA.munis.map(shape).join("");
$("#districts").innerHTML = DATA.districts.map(shape).join("");
$("#lines").innerHTML = DATA.provinces.map(shape).join("");
for (const p of $$("#munis path,#districts path,#lines path")) layer[p.dataset.id] = p;
const bounds = (id, pad, left = 0) => { const b = id ? layer[id].getBBox() : $("#lines").getBBox(); return { x: b.x - b.width * (pad + left), y: b.y - b.height * pad, w: b.width * (1 + 2 * pad + left), h: b.height * (1 + 2 * pad) }; };
const perPixel = () => Math.max(box.w / svg.clientWidth, box.h / svg.clientHeight) || 1;
function setBox(b) { box = b; svg.setAttribute("viewBox", `${b.x} ${b.y} ${b.w} ${b.h}`); placeNames(); }
/* Names keep their size on screen. A name that would cover a bigger place's name is left out until there is room. */
function placeNames() {
  const size = 14.5 * perPixel(), kept = [];
  $("#names").style.fontSize = size + "px";
  for (const e of $$("#names text")) {
    const x = +e.getAttribute("x"), y = +e.getAttribute("y"), w = e.textContent.length * size * .29;
    const free = kept.every((k) => Math.abs(k.y - y) > size * 1.15 || Math.abs(k.x - x) > k.w + w);
    e.classList.toggle("off", !free);
    if (free) kept.push({ x, y, w });
  }
}
function fly(to) {
  cancelAnimationFrame(frame);
  if (!box || matchMedia("(prefers-reduced-motion:reduce)").matches || document.hidden) return setBox(to);
  const from = box, start = performance.now();
  frame = requestAnimationFrame(function step(now) {
    const t = Math.min(1, Math.max(0, now - start) / 380), e = 1 - (1 - t) ** 3;
    setBox(Object.fromEntries(["x", "y", "w", "h"].map((k) => [k, from[k] + (to[k] - from[k]) * e])));
    if (t < 1) frame = requestAnimationFrame(step);
  });
}
function zoom(f, cx = box.x + box.w / 2, cy = box.y + box.h / 2) {
  cancelAnimationFrame(frame);
  f = Math.min(Math.max(f, home.w / 40 / box.w), home.w * 1.3 / box.w);
  setBox({ x: cx - (cx - box.x) * f, y: cy - (cy - box.y) * f, w: box.w * f, h: box.h * f });
}
const move = (dx, dy) => { cancelAnimationFrame(frame); setBox({ ...box, x: box.x + dx, y: box.y + dy }); };
const at = (e) => new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
const back = () => { if (S.p) go({ p: byId[S.p].up || "" }); };

const touch = new Map(); let moved = 0;
svg.addEventListener("pointerdown", (e) => { if (e.button) return; touch.set(e.pointerId, e); if (touch.size === 1) moved = 0; });
svg.addEventListener("pointermove", (e) => {
  const last = touch.get(e.pointerId);
  if (!last) return hover(e.target.dataset?.id, e);
  const other = [...touch.values()].find((p) => p.pointerId !== e.pointerId), k = perPixel();
  moved += Math.abs(e.clientX - last.clientX) + Math.abs(e.clientY - last.clientY);
  touch.set(e.pointerId, e);
  if (moved < 5) return;
  if (!svg.hasPointerCapture(e.pointerId)) svg.setPointerCapture(e.pointerId);
  hover(); svg.classList.add("drag");
  if (other) { const gap = (p) => Math.hypot(p.clientX - other.clientX, p.clientY - other.clientY), c = at({ clientX: (e.clientX + other.clientX) / 2, clientY: (e.clientY + other.clientY) / 2 }); zoom(gap(last) / Math.max(1, gap(e)), c.x, c.y); }
  else move((last.clientX - e.clientX) * k, (last.clientY - e.clientY) * k);
});
for (const t of ["pointerup", "pointercancel"]) svg.addEventListener(t, (e) => { touch.delete(e.pointerId); if (!touch.size) svg.classList.remove("drag"); });
svg.addEventListener("pointerleave", () => hover());
svg.addEventListener("click", (e) => { if (moved < 5 && e.target.dataset.id) go({ p: e.target.dataset.id }); });
svg.addEventListener("wheel", (e) => { e.preventDefault(); const c = at(e); zoom(Math.exp(e.deltaY * (e.deltaMode ? 0.05 : 0.0015)), c.x, c.y); }, { passive: false });
svg.addEventListener("keydown", (e) => {
  const d = box.w / 8, act = { ArrowLeft: () => move(-d, 0), ArrowRight: () => move(d, 0), ArrowUp: () => move(0, -d), ArrowDown: () => move(0, d), "+": () => zoom(.7), "=": () => zoom(.7), "-": () => zoom(1.4), 0: () => S.p ? go({ p: "" }) : fly(home), Escape: back }[e.key];
  if (act && !e.ctrlKey && !e.metaKey) { e.preventDefault(); act(); }
});

let over;
function hover(id, e) {
  const tip = $("#tip");
  if (id !== over) {
    over = id;
    $("#pick .hover")?.remove(); $("#slope .on")?.classList.remove("on");
    if (id) {
      const r = byId[id], p = document.createElementNS(NS, "path");
      p.setAttribute("d", r.d); p.setAttribute("class", "hover"); $("#pick").append(p);
      $(`#slope [data-id="${id}"]`)?.classList.add("on");
      tip.innerHTML = `<b>${label(r)}</b>${T().kinds[r.kind]}${r.level === "munis" ? ", " + label(byId[r.up]) : ""}<br>${T().m[S.m][0]}: <strong>${val(r[S.m], S.m)}</strong>${S.m === "wealth" && notReal() ? ` (${T().state[DATA.state].toLowerCase()})` : ""}`;
    }
  }
  tip.hidden = !id;
  if (!id) return;
  const stage = $(".stage").getBoundingClientRect(), x = e.clientX - stage.left, y = e.clientY - stage.top;
  tip.style.transform = `translate(${Math.max(4, Math.min(x + 14, stage.width - tip.offsetWidth - 8))}px,${Math.max(4, y + tip.offsetHeight + 20 > stage.height ? y - tip.offsetHeight - 12 : y + 16)}px)`;
}

function drawMap(fresh) {
  const sel = byId[S.p], area = sel?.level === "munis" ? byId[sel.up] : sel;          // the district or province in view
  const level = area?.level === "districts" ? "munis" : S.level, m = S.m;
  const inArea = (r) => !area || r.up === area.id || byId[r.up]?.up === area.id;
  $("#munis").classList.toggle("off", level !== "munis"); $("#districts").classList.toggle("off", level !== "districts");
  for (const r of DATA[level]) {
    const p = layer[r.id], k = fifth(r, m);
    p.style.fill = colour(k, m);
    p.classList.toggle("dim", !inArea(r) || (only != null && k !== only));
  }
  over = undefined; $("#tip").hidden = true;
  $("#pick").innerHTML = sel ? `<path d="${sel.d}"/>` : "";
  const named = [...(area ? kids[area.id] : DATA.provinces)].sort((a, b) => (b.id === S.p) - (a.id === S.p) || (b.homes || 0) - (a.homes || 0));
  $("#names").innerHTML = named.map((r) => `<text x="${r.at[0]}" y="${r.at[1]}">${label(r)}</text>`).join("");
  svg.setAttribute("aria-label", `${T().mapname}: ${T().m[m][0]}${sel ? ", " + label(sel) : ""}`);
  $("#map").classList.toggle("chosen", !!sel);
  if (fresh || !box) fly(area ? bounds(area.id, .12, innerWidth > 900 ? .2 : 0) : home); else placeNames();
  drawLegend(level); drawSlope(inArea);
}
function drawLegend(level) {
  const m = S.m, t = T(), range = (i) => `${num(i ? cut(m, level, i) : sorted[level][m][0], DIGITS[m])} – ${num(i < 4 ? cut(m, level, i + 1) : sorted[level][m].at(-1), DIGITS[m])}`;
  const live = m === "wealth" && !notReal(), some = live && DATA.covered < lived("munis").length;
  $("#about").innerHTML = `<h2>${t.m[m][0]}</h2><p>${t.m[m][2]}</p>${badge(m)}${live && DATA.model ? `<p>${t.model}: ${esc(DATA.model)}</p>` : ""}${some ? `<p>${t.covered(num(DATA.covered), num(lived("munis").length))}</p>` : ""}`;
  $("#legend").hidden = !sorted[level][m].length;
  if ($("#legend").hidden) return;
  $("#legend").innerHTML = `${t.m[m][1] ? `<p>${t.m[m][1]}</p>` : ""}<ul>${[4, 3, 2, 1, 0].map((i) => `<li><button data-only="${i}" aria-pressed="${only === i}"><i style="background:${colour(i, m)}"></i><span>${t.fifths[i]}</span><span class="num">${range(i)}</span></button></li>`).join("")}</ul>
    ${level === "munis" || some ? `<div class="none"><i style="background:var(--none)"></i>${some ? t.novalue : t.nodata}</div>` : ""}`;
}
/* Municipalities by elevation: the land rises from the Terai in the south to the Himal in the north. */
function drawSlope(inArea) {
  const fig = $("#slope"), s = $("svg", fig), m = S.m;
  fig.hidden = m === "elev" || !sorted.munis[m].length;
  if (fig.hidden || !s.clientWidth) return;
  const w = s.clientWidth, h = 118, a = sorted.munis[m], left = 8, right = w - 12, top = 10, foot = h - 24, last = 5400;
  // Half logarithmic for night lights and roads: most places are close to the lowest value.
  const f = m === "lights" || m === "road" ? (v) => Math.log1p(v) : (v) => v, lo = f(a[0]), hi = f(a.at(-1));
  const X = (v) => left + v / last * (right - left), Y = (v) => foot - (f(v) - lo) / (hi - lo || 1) * (foot - top);
  $("figcaption", fig).innerHTML = T().slope(T().m[m][0]);
  s.setAttribute("aria-label", $("figcaption", fig).textContent);
  s.innerHTML = [0, 1000, 2000, 3000, 4000, 5000].map((v) => `<line x1="${X(v)}" x2="${X(v)}" y1="${top}" y2="${foot + 4}"/><text x="${X(v)}" y="${h - 5}" text-anchor="${v ? "middle" : "start"}">${val(v, "elev")}</text>`).join("")
    + lived("munis").filter((r) => r[m] != null).map((r) => { const k = fifth(r, m); return `<circle data-id="${r.id}" cx="${X(r.elev).toFixed(1)}" cy="${Y(r[m]).toFixed(1)}" r="${r.id === S.p ? 6 : 3.2}" fill="${colour(k, m)}" class="${r.id === S.p ? "on" : !inArea(r) || (only != null && k !== only) ? "dim" : ""}"/>`; }).join("");
}
$("#slope").addEventListener("pointermove", (e) => hover(e.target.dataset?.id, e));
$("#slope").addEventListener("pointerleave", () => hover());

function drawPanel() {
  const t = T(), m = S.m, r = byId[S.p];
  if (!r) {
    const list = lived(S.level).filter((x) => x[m] != null).sort(byValue(m)), sub = (x) => label(byId[x.up]);
    $("#panel").innerHTML = `<h1>${t.nepal}</h1><p class="sub">${num(DATA.provinces.reduce((s, p) => s + p.homes, 0))} ${t.homes}</p>
      ${badge(m) && note()}
      ${!list.length ? "" : `<h2>${t.m[m][0]}: ${t.provinces}</h2>${rowsOf([...DATA.provinces].sort(byValue(m)), m)}${ends()}
      <h2>${t.low}</h2>${rowsOf(list.slice(0, 5), m, sub)}<h2>${t.high}</h2>${rowsOf(list.slice(-5).reverse(), m, sub)}`}`;
    return;
  }
  const up = []; for (let p = byId[r.up]; p; p = byId[p.up]) up.unshift(p);
  const peers = r.level === "provinces" ? null : r.level, k = peers && fifth(r, m), children = (kids[r.id] || []).filter((c) => c.homes).sort(byValue(m)), chosen = S.cmp.includes(r.id);
  $("#panel").innerHTML = `<div class="crumbs"><button data-go="">${t.nepal}</button>${up.map((p) => `<span aria-hidden="true">/</span><button data-go="${p.id}">${label(p)}</button>`).join("")}</div>
    <h1>${label(r)}</h1><p class="sub">${t.kinds[r.kind]}${r.homes ? `, ${num(r.homes)} ${t.homes}` : ""}</p>
    <div class="big"><strong>${num(r[m], DIGITS[m])}</strong><span>${t.m[m][1]} ${t.m[m][0]}</span>${badge(m)}</div>
    ${r[m] == null || !r.homes ? "" : `<div class="wide">${strip(r, m, peers || "munis")}</div>${ends()}
      ${peers ? `<p><b>${t.fifths[k]}.</b> ${t.rank(num(below(r[m], m, peers) + 1), num(sorted[peers][m].length), t[peers].toLowerCase())}</p>` : ""}`}
    ${badge(m) && r.homes ? note() : ""}
    ${r.homes ? `<div class="acts"><button class="cta" data-cmp="${r.id}">${chosen ? t.added : t.add}</button></div>` : ""}
    <h2>${t.all}</h2><ul class="list">${M.map((x) => `<li><button data-m="${x}"><span>${t.m[x][0]}${x === "wealth" && notReal() ? `<small>${t.state[DATA.state]}</small>` : ""}</span>${r.homes ? strip(r, x, peers || "munis") : "<span></span>"}<span class="v">${val(r[x], x)}</span></button></li>`).join("")}</ul>
    ${m === "wealth" && r.level === "munis" && r.homes ? `<p class="sub" style="margin-top:14px">${r.kind === "rural" ? t.sure.rural : t.sure.town}</p>` : ""}
    ${children.length ? `<h2>${t.inside[r.kind]}</h2>${rowsOf(children, m, (c) => c.level === "munis" ? t.kinds[c.kind] : "")}` : ""}`;
}
const ends = () => `<div class="ends" aria-hidden="true"><span>${T().lowest}</span><span>${T().middle}</span><span>${T().highest}</span></div>`;

/* all places */
const COLS = () => [["name", T().name, label], ...(table.level === "munis" ? [["district", T().district, (r) => label(byId[r.up])], ["kind", T().kind, (r) => T().kinds[r.kind]]] : [["province", T().province, (r) => label(byId[r.up])]]), ...M.map((m) => [m, T().m[m][0], null])];
function filtered() {
  const q = table.text.trim().toLowerCase(), col = COLS().find((c) => c[0] === table.sort) || COLS()[0], get = col[2] || ((r) => r[col[0]]);
  return lived(table.level).filter((r) => (!table.prov || r.up === table.prov || byId[r.up].up === table.prov) && (!table.kind || table.level === "districts" || r.kind === table.kind) && (!q || `${r.name} ${r.ne || ""} ${byId[r.up].name} ${byId[r.up].ne || ""}`.toLowerCase().includes(q)))
    .sort((a, b) => { const x = get(a), y = get(b); return x == null || y == null ? (x == null) - (y == null) : (typeof x === "string" ? x.localeCompare(y, lang) : x - y) * (table.down ? -1 : 1); });      // no value: always last
}
function drawPlaces() {
  const t = T(), opt = (v, s, now) => `<option value="${v}"${v === now ? " selected" : ""}>${s}</option>`;
  $("#places-view").innerHTML = `<h1>${t.placesTitle}</h1><p class="lead">${t.placesLead}</p>
    <div class="bar"><label>${t.show}<select id="f-level">${opt("munis", t.munis, table.level)}${opt("districts", t.districts, table.level)}</select></label>
      <label>${t.province}<select id="f-prov">${opt("", t.every, table.prov)}${DATA.provinces.map((p) => opt(p.id, label(p), table.prov)).join("")}</select></label>
      ${table.level === "munis" ? `<label>${t.kind}<select id="f-kind">${opt("", t.every, table.kind)}${["metro", "submetro", "muni", "rural"].map((k) => opt(k, t.kinds[k], table.kind)).join("")}</select></label>` : ""}
      <label>${t.name}<input id="f-text" type="search" autocomplete="off"></label><button class="cta" id="csv">${t.csv}</button></div>
    ${note()}<p id="count" class="sub" role="status"></p><div class="wrap" id="rows" tabindex="0" role="region" aria-label="${t.placesTitle}"></div>`;
  $("#f-text").value = table.text;
  drawRows();
}
function drawRows() {
  const t = T(), list = filtered(), cols = COLS();
  $("#count").textContent = t.count(num(list.length));
  $("#rows").innerHTML = !list.length ? `<p class="note">${t.none}</p>` : `<table><thead><tr>${cols.map(([k, s, get]) => `<th scope="col" class="${get ? "l" : ""}"${table.sort === k ? ` aria-sort="${table.down ? "descending" : "ascending"}"` : ""}><button data-sort="${k}"><span>${s}${!get && t.m[k][1] ? `<br><small>${t.m[k][1]}</small>` : k === "wealth" && notReal() ? `<br><small>${t.state[DATA.state]}</small>` : ""}</span></button></th>`).join("")}</tr></thead>
    <tbody>${list.map((r) => `<tr>${cols.map(([k, , get], i) => i ? `<td class="${get ? "l" : ""}">${get ? get(r) : num(r[k], DIGITS[k])}</td>` : `<td><button data-go="${r.id}">${label(r)}</button></td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function csv() {
  const cols = COLS(), cell = (v) => `"${String(v ?? "").replaceAll('"', '""')}"`, head = cols.map(([k]) => k === "wealth" && DATA.state === "sample" ? "wealth_SAMPLE_NOT_REAL" : k);
  const text = [["code", ...head], ...filtered().map((r) => [r.id, ...cols.map(([k, , get]) => get ? get(r) : r[k])])].map((r) => r.map(cell).join(",")).join("\r\n");
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv" })), download: `nepal-${table.level}.csv` });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/* compare */
function drawCompare(message = "") {
  const t = T(), list = S.cmp.map((c) => byId[c]), dot = (i, style = "") => `<span class="dot ${"abc"[i]}" ${style}>${"ABC"[i]}</span>`;
  $("#compare").innerHTML = `<h1>${t.cmpTitle}</h1><p class="lead">${t.cmpLead}</p>
    <form class="bar" id="addform"><label style="flex-basis:320px">${t.cmpAdd}<input id="add" list="places" autocomplete="off" placeholder="${t.search}"></label></form><p id="addmsg" role="status">${message}</p>
    ${list.length ? `<div class="chips">${list.map((r, i) => `<div class="chip">${dot(i)}<span><b>${label(r)}</b><br><small class="sub">${r.level === "munis" ? `${t.kinds[r.kind]}, ${label(byId[r.up])}` : t.kinds[r.kind]}</small></span><button data-drop="${r.id}" aria-label="${t.remove}: ${label(r)}">×</button></div>`).join("")}</div>
      ${note()}
      <div class="cmp">${M.map((m) => `<div><div><h2>${t.m[m][0]}</h2><p class="sub">${t.m[m][2]}</p></div>
        <div><div class="strip" aria-hidden="true">${list.map((r, i) => r[m] == null ? "" : dot(i, `style="left:${share(r[m], m)}%"`)).join("")}</div>${ends()}</div>
        <ul>${list.map((r, i) => `<li>${dot(i)}<span>${label(r)}</span><b>${val(r[m], m)}</b></li>`).join("")}</ul></div>`).join("")}</div>`
    : `<p class="note" style="max-width:640px">${t.cmpEmpty}</p><div class="acts"><button class="cta" id="try">${t.cmpTry}</button></div>`}`;
}
function addCompare(id) {
  if (S.cmp.includes(id)) return go({ view: "compare" });
  if (S.cmp.length > 2) { if (S.view !== "compare") { go({ view: "compare" }); return setTimeout(() => drawCompare(T().full), 60); } return drawCompare(T().full); }
  go({ cmp: [...S.cmp, id] });
}

/* how it works: scores are from outputs/stage2/metrics.csv */
function drawMethod() {
  const t = T(), score = [0.512, 0.576, 0.745, 0.761];
  const art = [`<div class="shots">${Object.keys(t.shots).map((k) => `<figure><img src="img/${k}.jpg" alt="" width="224" height="224"><figcaption>${t.shots[k]}</figcaption></figure>`).join("")}</div>`,
    `<div class="shots ans">${[72, 30, 51].map((w) => `<span>${t.survey[0]}<i style="width:${w}%"></i></span>`).join("")}</div>`,
    `<div class="shots ans">${[[0, 72], [1, 44], [1, 60]].map(([k, w]) => `<span>${t.survey[k]}<i style="width:${w}%;${k ? "background:none;border:2px dashed #fff" : ""}"></i></span>`).join("")}</div>`];
  $("#method").innerHTML = `<div class="band deep"><h1>${t.hTitle}</h1><p class="lead">${t.hLead}</p><div class="steps">${t.steps.map(([h, p], i) => `<div>${art[i]}<h2>${num(i + 1)}. ${h}</h2><p>${p}</p></div>`).join("")}</div></div>
    <div class="band"><div class="two"><div><h2>${t.accTitle}</h2><p class="sub">${t.accLead}</p><div style="margin-top:14px">${score.map((s, i) => `<div class="score${i === 3 ? " top" : ""}"><span>${t.models[i]}</span><span class="track"><i style="width:${s * 100}%"></i></span><b class="num">${num(s, 2)}</b></div>`).join("")}</div>${DATA.state === "sample" ? `<p class="note">${t.accNote}</p>` : ""}</div>
      <div><h2>${t.limTitle}</h2><ul class="plain">${t.limits.map((l) => `<li>${l}</li>`).join("")}</ul></div></div></div>
    <div class="band soft"><div><h2>${t.srcTitle}</h2><div class="wrap"><table><thead><tr>${[t.source, t.use, t.on].map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${t.sources.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div><p class="fine">${t.fine}</p></div></div>`;
}

/* shared */
const names = new Map();
function drawFrame() {
  const t = T(), on = (v) => ` aria-pressed="${v}"`;
  document.documentElement.lang = lang; document.title = `${S.view === "map" && S.p ? label(byId[S.p]) : t.views[S.view]} | ${t.brand}`;
  for (const e of $$("[data-t]")) e.textContent = t[e.dataset.t];
  for (const e of $$("[data-label]")) e.setAttribute("aria-label", t[e.dataset.label]);
  $("#q").placeholder = t.search;
  $("#lang").textContent = t.other; $("#lang").lang = lang === "en" ? "ne" : "en";
  $("#nav").innerHTML = Object.keys(VIEWS).map((v) => `<a href="${link({ view: v })}"${v === S.view ? ' aria-current="page"' : ""}>${icon(v)}<span>${t.views[v]}${v === "compare" && S.cmp.length ? ` (${num(S.cmp.length)})` : ""}</span></a>`).join("");
  $("#tabs").innerHTML = M.map((m) => `<button data-m="${m}"${on(m === S.m)}>${t.m[m][0]}</button>`).join("");
  const tabs = $("#tabs"), now = $("[aria-pressed=true]", tabs); tabs.scrollLeft = now.offsetLeft - (tabs.clientWidth - now.offsetWidth) / 2;
  $("#levels").innerHTML = ["munis", "districts"].map((l) => `<button data-level="${l}"${on(l === S.level)}>${t[l]}</button>`).join("");
  $("#levels").hidden = !!S.p && byId[S.p].level !== "provinces";
  $("#zoom").innerHTML = [["in", t.zoomin], ["out", t.zoomout], ["all", t.reset]].map(([k, s]) => `<button data-zoom="${k}" aria-label="${s}" title="${s}">${icon(k)}</button>`).join("");
}
function drawNames() {
  names.clear();
  for (const level of ["munis", "districts", "provinces"]) for (const r of DATA[level]) { names.set(full(r).toLowerCase(), r.id); }
  $("#places").innerHTML = [...DATA.provinces, ...DATA.districts, ...lived("munis")].map((r) => `<option value="${full(r)}">`).join("");
}
const find = (s) => { s = s.trim().toLowerCase(); return names.get(s) || (s.length > 2 && [...DATA.districts, ...DATA.munis].find((r) => r.name.toLowerCase() === s || r.ne === s)?.id); };
const DRAW = { places: drawPlaces, compare: drawCompare, method: drawMethod };
function render(old = {}) {
  const active = document.activeElement?.closest?.("[data-m],[data-level],[data-only]"), key = active && ["m", "level", "only"].find((k) => k in active.dataset), focus = active && `#${active.closest("[id]").id} [data-${key}="${active.dataset[key]}"]`;
  drawFrame();
  for (const [v, s] of Object.entries(VIEWS)) $(s).hidden = v !== S.view;
  if (S.view === "map") { drawMap(old.p !== S.p || old.view !== "map"); drawPanel(); if (old.p !== S.p) $("#panel").scrollTop = 0; } else DRAW[S.view]();
  if (old.view && old.view !== S.view) { $("#main").scrollTop = 0; scrollTo(0, 0); $("#main").focus({ preventScroll: true }); }
  if (focus) $(focus)?.focus({ preventScroll: true });
}
addEventListener("hashchange", () => { const old = S; read(); if (old.m !== S.m) only = null; render(old); });
document.addEventListener("click", (e) => {
  const b = e.target.closest("button,circle"); if (!b) return;
  const d = b.dataset;
  if ("go" in d) go({ view: "map", p: d.go }); else if (d.m) go({ m: d.m }); else if (d.level) go({ level: d.level });
  else if (b.tagName === "circle") go({ p: d.id });
  else if (d.only) { only = only === +d.only ? null : +d.only; render(S); }
  else if (d.zoom) d.zoom === "all" ? (S.p ? go({ p: "" }) : fly(home)) : zoom(d.zoom === "in" ? .65 : 1.5);
  else if (d.cmp) S.cmp.includes(d.cmp) ? go({ view: "compare" }) : addCompare(d.cmp);
  else if (d.drop) go({ cmp: S.cmp.filter((c) => c !== d.drop) });
  else if (d.sort) { table.down = table.sort === d.sort ? !table.down : M.includes(d.sort); table.sort = d.sort; drawRows(); $(`[data-sort="${d.sort}"]`).focus(); }
  else if (b.id === "csv") csv();
  else if (b.id === "retry") connect(DATA, redraw);
  else if (b.id === "try") go({ cmp: ["Kathmandu", "Chandannath", "Janakpurdham"].map((n) => DATA.munis.find((r) => r.name === n)?.id).filter(Boolean) });
  else if (b.id === "lang") { lang = lang === "en" ? "ne" : "en"; try { localStorage.lang = lang; } catch {} drawNames(); render(S); }
});
document.addEventListener("input", (e) => {
  const el = e.target, id = el.id;
  if (id === "f-text") { table.text = el.value; drawRows(); }
  else if (id.startsWith("f-")) { table[id.slice(2)] = el.value; if (id === "f-level") table.sort = "name"; drawPlaces(); $("#" + id).focus(); }
  else if (id === "q" || id === "add") { el.setCustomValidity(""); el.removeAttribute("aria-invalid"); if (names.has(el.value.trim().toLowerCase())) take(el); }
});
document.addEventListener("submit", (e) => { e.preventDefault(); take($("input", e.target)); });
function take(el) {
  const id = find(el.value);
  if (!id) { el.setAttribute("aria-invalid", "true"); el.setCustomValidity(T().nomatch); return el.reportValidity(); }
  const add = el.id === "add"; el.value = "";
  if (add) { addCompare(id); setTimeout(() => $("#add")?.focus(), 80); } else { el.blur(); go({ view: "map", p: id }); }
}
read(); drawNames(); home = bounds("", .03); render();
function redraw() { order(); only = null; render(S); }
connect(DATA, redraw);
let wide = innerWidth;
addEventListener("resize", () => { if (S.view === "map") { setBox(box); if (innerWidth !== wide) drawMap(false); wide = innerWidth; } });
