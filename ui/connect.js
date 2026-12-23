"use strict";
// The one place where a model connects to the interface. The format is explained in README.md.
// Relative: same server as this page (server.py). Or a full address, such as "https://example.org/api/wealth".
const WEALTH_URL = "api/wealth";

const places = (data) => [...data.provinces, ...data.districts, ...data.munis];

/* Puts the model's answer into the map data. If the answer is not usable, it changes nothing and says why. */
function applyWealth(data, answer) {
  const values = answer?.values, munis = data.munis.filter((r) => r.homes), known = new Set(data.munis.map((r) => r.id));
  if (!values || typeof values !== "object" || Array.isArray(values)) throw Error('The answer has no "values": {"municipality code": number}.');
  const entries = Object.entries(values), unknown = entries.filter(([id]) => !known.has(id)), bad = entries.find(([, v]) => v !== null && !Number.isFinite(v));
  if (unknown.length) throw Error(`${unknown.length} unknown municipality codes, first: ${unknown[0][0]}.`);
  if (bad) throw Error(`The value of ${bad[0]} is not a number.`);
  if (!munis.some((r) => Number.isFinite(values[r.id]))) throw Error("The answer has no values.");
  for (const r of munis) r.wealth = values[r.id] ?? null;
  // A district or province gets the mean of its municipalities, weighted by their number of homes.
  for (const r of [...data.districts, ...data.provinces]) {
    const part = munis.filter((m) => m.id.startsWith(r.id + ".") && m.wealth !== null), homes = part.reduce((s, m) => s + m.homes, 0);
    r.wealth = homes ? part.reduce((s, m) => s + m.wealth * m.homes, 0) / homes : null;
  }
  Object.assign(data, { state: "model", model: String(answer.model ?? ""), covered: munis.filter((r) => r.wealth !== null).length });
}

/* data.state is "sample", "loading", "model" or "error". redraw() runs after every change. */
async function connect(data, redraw) {
  const remote = /^https?:/.test(WEALTH_URL);
  if (!remote && !location.protocol.startsWith("http")) return;       // opened as a file: there is no server to ask
  const clear = (state, problem = "") => { for (const r of places(data)) r.wealth = null; Object.assign(data, { state, problem }); };
  clear("loading"); redraw();
  try {
    const r = await fetch(WEALTH_URL, { cache: "no-store", signal: AbortSignal.timeout(30000) });
    if (r.status === 404 && !remote) { for (const p of places(data)) p.wealth = p.sample; data.state = "sample"; }      // no model yet
    else if (!r.ok) throw Error(`The server answered with error ${r.status}.`);
    else applyWealth(data, await r.json());
  } catch (e) { clear("error", e.message); }      // never fall back to samples here: they could be taken for estimates
  redraw();
}

if (typeof module !== "undefined") module.exports = { applyWealth };
