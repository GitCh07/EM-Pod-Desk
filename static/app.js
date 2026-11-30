// EM Pod Desk page. The browser only draws: every number comes from /api/snapshot, built by the
// nightly precompute (or Refresh now). Missing figures show their reason, never a placeholder value.
import { info, setGlossary, initInfoIcons, fillSlots } from "./components/infoicon.js";
import { fmt, spark, divbar, meter, lanes, initHover } from "./components/charts.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const root = document.documentElement;
const store = {
  get: (k) => { try { return localStorage.getItem(`pod-${k}`); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(`pod-${k}`, v); } catch { /* storage can be blocked; the choice lasts this visit */ } },
};
let SNAP = null;

// ---------- palette, mode, motion ----------
const isDark = () => root.dataset.mode ? root.dataset.mode === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
function syncControls() {
  $("#palette").value = root.dataset.palette || "terminal";
  $("#mode-toggle").setAttribute("aria-pressed", String(isDark()));
  $("#motion-toggle").setAttribute("aria-pressed", String(root.dataset.motion === "on"));
}
function initControls() {
  $("#palette").addEventListener("change", (e) => { root.dataset.palette = e.target.value; store.set("palette", e.target.value); });
  $("#mode-toggle").addEventListener("click", () => { const m = isDark() ? "light" : "dark"; root.dataset.mode = m; store.set("mode", m); syncControls(); });
  $("#motion-toggle").addEventListener("click", () => { const m = root.dataset.motion === "on" ? "off" : "on"; root.dataset.motion = m; store.set("motion", m); syncControls(); });
  syncControls();
}

// ---------- tabs and URL state ----------
const TABS = ["overview", "drivers"];
function parseHash() {
  const [tab, q] = location.hash.slice(1).split("?");
  return { tab: TABS.includes(tab) ? tab : "overview", params: new URLSearchParams(q || "") };
}
function setHash(tab, params) {
  const q = params && [...params].length ? `?${params}` : "";
  history.replaceState(null, "", `#${tab}${q}`);
}
function showTab(tab, focus = false) {
  TABS.forEach((t) => {
    const btn = $(`#tab-btn-${t}`), on = t === tab;
    btn.setAttribute("aria-selected", String(on));
    btn.tabIndex = on ? 0 : -1;
    $(`#tab-${t}`).hidden = !SNAP || !on;
    if (on && focus) btn.focus();
  });
}
function initTabs() {
  TABS.forEach((t, i) => {
    const btn = $(`#tab-btn-${t}`);
    btn.addEventListener("click", () => { setHash(t, t === "drivers" ? parseHash().params : null); showTab(t); });
    btn.addEventListener("keydown", (e) => {
      const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!d) return;
      const next = TABS[(i + d + TABS.length) % TABS.length];
      setHash(next); showTab(next, true);
    });
  });
  window.addEventListener("hashchange", () => showTab(parseHash().tab));
}

// ---------- formatting ----------
const unitOf = (u) => (/percent/i.test(u || "") || u === "%" ? "%" : "");
const dateOnly = (s) => (s || "").slice(0, 10);
const timeOf = (s) => { const d = new Date(s); return Number.isNaN(+d) ? s : d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); };
const un = (reason) => `<span class="unavail">Unavailable: ${esc(reason)}</span>`;
const figure = (f, dp = 2, { signed = false, suffix = "", prefix = "" } = {}) =>
  f.value === null || f.value === undefined ? un(f.unavailable) : `${prefix}${fmt(f.value, dp, signed)}${suffix}`;
const DIR = { 1: "Rising", 0: "Steady", "-1": "Falling" };

// ---------- overview ----------
function renderRegime(r) {
  $("#regime-badge-text").textContent = r.label ? `${r.label}, ${Math.round(r.prob * 100)}%` : "Unavailable";
  $("#regime-label").innerHTML = r.label ? esc(r.label) : un(r.unavailable);
  $("#regime-facts").innerHTML = r.label ? [
    ["Probability", "regime.prob", `${Math.round(r.prob * 100)}%`],
    ["In this state since", "regime.since", esc(r.since)],
    ["Typical stay", "regime.expected_weeks", `${fmt(r.expected_weeks, 0)} ${Math.round(r.expected_weeks) === 1 ? "week" : "weeks"}`],
  ].map(([t, g, v]) => `<div><dt>${t} ${info(g)}</dt><dd>${v}</dd></div>`).join("") : "";
  $("#regime-lanes").innerHTML = r.label ? lanes(r.path, r.states.filter((s) => s.label)) : "";
  const inputs = (r.inputs || []).map((i) => i.url ? `<a href="${esc(i.url)}">${esc(i.name)}</a> to ${esc(i.asof || "n/a")}` : esc(i.name)).join(", ");
  $("#regime-caption").innerHTML = r.label
    ? `Weekly states from ${esc(r.path[0][0])}, fitted on ${inputs}. Historical states, not a forecast.`
    : `Inputs: ${inputs}.`;
}

function renderAlerts(alerts) {
  const kinds = { regime: "Regime", driver: "Driver", stale: "Stale", sign: "Sign", data: "Data" };
  $("#alerts").innerHTML = alerts.length
    ? alerts.map((a) => `<li><span class="kind">${kinds[a.kind] || "Note"}</span><span>${esc(a.text)} ${info(a.glossary_id)}</span></li>`).join("")
    : `<li><span>Nothing unusual in this snapshot: no regime change, no driver beyond ±2, no stale series.</span></li>`;
}

function topDrivers(s, labels) {
  const c = Object.entries(s.contributions || {}).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 2);
  return c.length ? `<span class="chips">${c.map(([d, v]) => `<span>${esc(labels[d] || d)} ${fmt(v, 2, true)}</span>`).join("")}</span>` : "";
}

function proxyCell(s) {
  const bm = s.benchmark || {};
  const what = bm.index_name ? `proxy for ${esc(bm.index_name)}` : `benchmark ${un(bm.error || "not looked up yet")}`;
  const filing = bm.filing_url ? `<span class="flag"><a href="${esc(bm.filing_url)}">${esc(bm.form)} filed ${esc(bm.filing_date)}</a></span>` : "";
  return `<strong>${esc(s.proxy)}</strong> price<span class="flag">${what}</span>${filing}`;
}

function renderBoard(snap) {
  const max = Math.max(...snap.sleeves.map((s) => Math.abs(s.score.value || 0)), 1e-9);
  const scored = snap.sleeves.filter((s) => !s.unavailable);
  const key = (s) => (s.excluded_from_percentile || []).join(",");
  const common = scored.length && scored.every((s) => key(s) === key(scored[0])) ? scored[0].excluded_from_percentile || [] : null;
  $("#board-note").innerHTML = common && common.length
    ? `Percentile and bias leave out drivers with under 60 months of history: ${common.map((d) => esc(snap.driver_labels[d] || d)).join(", ")}. ${info("flag.excluded_from_percentile")}` : "";
  $("#sleeve-board tbody").innerHTML = snap.sleeves.map((s, i) => {
    if (s.unavailable)
      return `<tr><td class="sleeve-name">${esc(s.label)}</td><td class="proxy">${proxyCell(s)}</td><td colspan="5">${un(s.unavailable)}</td></tr>`;
    const flags = (s.flags || []).filter((f) => !(common && f.glossary_id === "flag.excluded_from_percentile"))
      .map((f) => `<span class="flag">${esc(f.text)} ${info(f.glossary_id)}</span>`).join("");
    const pct = s.percentile === null ? un(s.percentile_note) : `<span class="pct-cell">${meter(s.percentile)}${fmt(s.percentile, 0)}</span>`;
    return `<tr>
      <td class="sleeve-name">${esc(s.label)}</td>
      <td class="proxy">${proxyCell(s)}</td>
      <td class="num"><span class="tilt-cell">${divbar(s.score.value, max, i)}${fmt(s.score.value, 2, true)}</span></td>
      <td>${pct}</td>
      <td><span class="bias">${esc(s.bias || "")}</span>${flags}</td>
      <td>${spark(s.spark, { label: `${s.label} tilt`, dp: 2 })}</td>
      <td>${topDrivers(s, snap.driver_labels)}</td></tr>`;
  }).join("");
}

function renderMovers(movers) {
  $("#movers tbody").innerHTML = movers.map((m) => `<tr>
    <td class="sleeve-name">${esc(m.label)}</td><td><a href="https://finance.yahoo.com/quote/${esc(m.proxy)}">${esc(m.proxy)}</a></td>
    <td class="num">${figure(m.price, 2, { prefix: "$" })}</td>
    <td class="num">${figure(m.d1, 2, { signed: true, suffix: "%" })}</td>
    <td class="num">${figure(m.w1, 2, { signed: true, suffix: "%" })}</td>
    <td class="num">${figure(m.m1, 2, { signed: true, suffix: "%" })}</td>
    <td class="muted">${esc(m.price.asof || m.d1.asof || "")}</td></tr>`).join("");
}

function renderUnavailable(list) {
  $("#unavailable-count").textContent = `(${list.length})`;
  $("#unavailable").innerHTML = list.length ? list.map((u) => `<li><strong>${esc(u.what)}</strong>: ${esc(u.reason)}</li>`).join("") : "<li>Nothing is missing.</li>";
}

// ---------- drivers ----------
function renderDrivers(drivers) {
  $("#driver-table tbody").innerHTML = drivers.map((d) => {
    const c = d.current, u = unitOf(c.unit);
    const notes = [
      d.role === "display" ? "Context only, not scored" : "",
      c.proxy_for ? `Proxy for ${c.proxy_for}` : "",
      d.short_history ? `Short history ${info("flag.short_history")}` : "",
      d.stale ? `Stale ${info("flag.stale")}` : "",
      d.z_source && d.z_source !== "Computed here" ? `${esc(d.z_source)} ${info("driver.z_source")}` : "",
      /proxy/i.test(d.change_source || "") ? esc(d.change_source) : "",
      ...(d.flags || []).map(esc),
    ].filter(Boolean).map((t) => `<span class="flag">${t}</span>`).join("");
    const src = c.url ? `<a href="${esc(c.url)}">${esc(c.source)}</a>` : esc(c.source);
    return `<tr>
      <td>${esc(d.label)} ${info(`driver.${d.id}`, c.asof)}</td>
      <td class="num">${c.value === null ? un(c.unavailable) : `${fmt(c.value, 2)}${u}`}</td>
      <td class="muted">${esc(c.asof || "")}<br>${src}</td>
      <td class="num">${d.z === null ? "" : fmt(d.z, 2, true)}</td>
      <td class="dir">${d.vote === null || d.vote === undefined ? "" : DIR[d.vote]}</td>
      <td class="num">${d.short === null ? "" : `${fmt(d.short, 2)} / ${fmt(d.long, 2)}`}</td>
      <td>${spark(d.spark, { label: d.label, dp: 2, unit: u })}</td>
      <td>${notes}</td></tr>`;
  }).join("");
}

function renderContrib(snap, id) {
  const s = snap.sleeves.find((x) => x.id === id) || snap.sleeves[0];
  if (!s) return;
  const labels = snap.driver_labels;
  if (s.unavailable) { $("#contrib").innerHTML = un(s.unavailable); $("#contrib-caption").textContent = ""; return; }
  const rows = Object.entries(s.contributions).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  const max = Math.max(...rows.map((r) => Math.abs(r[1])), 1e-9);
  $("#contrib").innerHTML = rows.map(([d, v], i) => {
    const pct = (Math.abs(v) / max) * 50, cls = v >= 0 ? "pos" : "neg";
    const style = v >= 0 ? `left:50%;width:${pct}%` : `left:${50 - pct}%;width:${pct}%`;
    return `<div class="contrib-row"><span>${esc(labels[d] || d)}</span><span class="contrib-track" data-tip="${esc(`${labels[d] || d}: ${fmt(v, 3, true)}`)}"><span class="${cls} an-gx" style="${style};animation-delay:${Math.min(i, 30) * 18}ms"></span></span><span class="val">${fmt(v, 2, true)}</span></div>`;
  }).join("");
  const b = s.betas;
  const dropped = s.dropped.length ? ` Not scored (no current z or history): ${s.dropped.map((d) => esc(labels[d] || d)).join(", ")}.` : "";
  $("#contrib-caption").innerHTML = `${esc(s.label)} tilt ${fmt(s.score.value, 2, true)}: the sum of these bars. Betas fit on ${esc(b.start)} to ${esc(b.end)} (${b.n} months, R² ${fmt(b.r2, 2)} ${info("beta.r2")}).${dropped}`;
}

function renderBetas(snap, metric) {
  const rows = snap.beta_table, labels = snap.driver_labels;
  const drivers = [...new Set(rows.flatMap((r) => Object.keys(r.drivers)))];
  const val = (cell) => (cell ? cell[metric] : null);
  const max = Math.max(...rows.flatMap((r) => drivers.map((d) => Math.abs(val(r.drivers[d]) ?? 0))), 1e-9);
  $("#beta-table thead").innerHTML = `<tr><th scope="col">Sleeve</th><th scope="col" class="num">R² ${info("beta.r2")}</th>${drivers.map((d) => `<th scope="col" class="num rot">${esc(labels[d] || d)}</th>`).join("")}</tr>`;
  $("#beta-table tbody").innerHTML = rows.map((r) => `<tr><th scope="row" class="sleeve-name">${esc(r.label)}${r.explains_little ? `<span class="flag">Drivers explain little ${info("flag.explains_little")}</span>` : ""}</th>
    <td class="num">${fmt(r.r2, 2)}</td>
    ${drivers.map((d) => {
      const c = r.drivers[d], v = val(c);
      if (v === null || v === undefined) return `<td class="cell muted">n/a</td>`;
      const pole = v >= 0 ? "--color-pos" : "--color-neg", k = Math.min(1, Math.abs(v) / max);
      const t = metric === "full" ? c.full_t : metric === "uni" ? c.t : null;
      const tip = `${labels[d] || d}: ${fmt(v, 3, true)}${t !== null ? `, t ${fmt(t, 1, true)}` : ""}${metric === "full" ? `, ${c.full_n} months` : ""}`;
      return `<td class="cell" data-tip="${esc(tip)}" style="background:color-mix(in oklab, var(${pole}) calc(var(--heat-max) * ${k.toFixed(3)}), var(--color-panel))">${fmt(v, 2, true)}</td>`;
    }).join("")}</tr>`).join("");
  $("#sign-check tbody").innerHTML = snap.sign_check.map((c) => `<tr>
    <td>${esc(c.sleeve_label)}</td><td>${esc(c.driver_label)}</td><td>${c.expected < 0 ? "Negative" : "Positive"}</td>
    <td class="num">${c.got === null ? "" : fmt(c.got, 2, true)}</td><td class="num">${c.t === null ? "" : fmt(c.t, 1, true)}</td>
    <td>${c.ok === null ? un("sleeve or driver not fitted") : c.ok ? "As expected" : "Opposite sign"}</td></tr>`).join("");
}

function renderStates(r) {
  if (!r.label) { $("#regime-stats tbody").innerHTML = `<tr><td colspan="6">${un(r.unavailable)}</td></tr>`; $("#regime-bic").textContent = ""; return; }
  const pc = (v) => `${fmt(v * 100, 1, true)}%`;
  $("#regime-stats tbody").innerHTML = r.states.map((s) => `<tr><th scope="row">${esc(s.label || `State ${s.id}`)}${s.id === r.state ? " (now)" : ""}</th>
    <td class="num">${pc(s.eq_mean)}</td><td class="num">${pc(s.usd_mean)}</td><td class="num">${pc(s.hy_mean)}</td>
    <td class="num">${fmt(s.eq_vol * 100, 1)}%</td><td class="num">${fmt(s.share * 100, 0)}%</td></tr>`).join("");
  const bic = Object.entries(r.bic).map(([k, v]) => `${k} states ${fmt(v, 1)}`).join(", ");
  $("#regime-bic").innerHTML = `BIC ${info("regime.bic")}: ${bic}. Lower wins; the model kept ${r.n_states} states. Log changes averaged by state and annualised.`;
}

// ---------- page ----------
function render(snap) {
  SNAP = snap;
  $("#state").innerHTML = "";
  $("#banner").hidden = !snap.secrets_missing.length;
  $("#banner").textContent = snap.secrets_missing.length
    ? `Missing in .env: ${snap.secrets_missing.join(", ")}. Figures that need it show Unavailable; add it and press Refresh now.` : "";
  $("#asof").textContent = `Data to ${snap.asof || "n/a"}`;
  $("#built-at").textContent = `Snapshot built ${timeOf(snap.built_at)}.`;
  renderRegime(snap.regime);
  renderAlerts(snap.alerts);
  renderBoard(snap);
  renderMovers(snap.movers);
  renderUnavailable(snap.unavailable);
  renderDrivers(snap.drivers);
  const { tab, params } = parseHash();
  const pick = $("#sleeve-pick"), metric = $("#beta-metric");
  pick.innerHTML = snap.sleeves.map((s) => `<option value="${esc(s.id)}">${esc(s.label)}</option>`).join("");
  pick.value = snap.sleeves.some((s) => s.id === params.get("sleeve")) ? params.get("sleeve") : "em_eq";
  metric.value = ["ridge", "uni", "full"].includes(params.get("metric")) ? params.get("metric") : "ridge";
  renderContrib(snap, pick.value);
  renderBetas(snap, metric.value);
  renderStates(snap.regime);
  showTab(tab);
}

function driversParams() { return new URLSearchParams({ sleeve: $("#sleeve-pick").value, metric: $("#beta-metric").value }); }

function stateMsg(title, body, action) {
  $("#state").innerHTML = `<div class="msg" role="${action === "retry" ? "alert" : "status"}"><h2>${esc(title)}</h2><p>${body}</p>${action ? `<p><button type="button" class="btn-text" id="state-action">${action === "retry" ? "Try again" : "Check again"}</button></p>` : ""}</div>`;
  $("#state-action")?.addEventListener("click", load);
  TABS.forEach((t) => ($(`#tab-${t}`).hidden = true));
}

let emptyTimer;
async function load() {
  clearTimeout(emptyTimer);
  let snap;
  try {
    const r = await fetch("/api/snapshot", { cache: "no-store" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    snap = await r.json();
  } catch (e) {
    SNAP = null;
    return stateMsg("Can’t reach the desk server", `The page could not load the snapshot (${esc(e.message)}). Check that <code>python -m pod_desk</code> is still running in Terminal, then try again.`, "retry");
  }
  if (snap.status === "building") {
    SNAP = null;
    stateMsg("No snapshot yet", "The first refresh is running: it fetches FRED, Yahoo, EDGAR and OECD data and fits the models, which takes a few minutes. This page checks again every 10 seconds.", "check");
    emptyTimer = setTimeout(load, 10000);
    return;
  }
  render(snap);
}

// ---------- refresh ----------
async function pollStatus() {
  try {
    const s = await (await fetch("/api/status", { cache: "no-store" })).json();
    const btn = $("#refresh");
    if (s.running) {
      btn.setAttribute("aria-busy", "true");
      $("#refresh-status").textContent = `Refreshing, started ${timeOf(s.started_at)}. Fetching every source and refitting; this takes a few minutes.`;
      setTimeout(pollStatus, 3000);
      return;
    }
    btn.removeAttribute("aria-busy");
    $("#refresh-status").textContent = s.last_error ? `Last refresh failed: ${s.last_error}. The page shows the previous snapshot.` : "";
    await load();
  } catch (e) {
    $("#refresh-status").textContent = `Couldn’t check refresh status (${e.message}).`;
  }
}
function initRefresh() {
  $("#refresh").addEventListener("click", async () => {
    if ($("#refresh").getAttribute("aria-busy") === "true") return;
    try {
      const r = await (await fetch("/api/refresh", { method: "POST" })).json();
      $("#refresh-status").textContent = r.status === "already running" ? "A refresh is already running." : "Refresh started.";
      pollStatus();
    } catch (e) {
      $("#refresh-status").textContent = `Couldn’t start a refresh (${e.message}). Is the server running?`;
    }
  });
}

async function main() {
  initControls();
  initTabs();
  initInfoIcons();
  initHover($("#hover-tip"));
  initRefresh();
  try {
    setGlossary(await (await fetch("/static/glossary.json")).json());
  } catch { /* icons stay empty; figures still render */ }
  fillSlots();
  $("#sleeve-pick").addEventListener("change", (e) => { renderContrib(SNAP, e.target.value); setHash("drivers", driversParams()); });
  $("#beta-metric").addEventListener("change", (e) => { renderBetas(SNAP, e.target.value); setHash("drivers", driversParams()); });
  await load();
  try {
    const st = await (await fetch("/api/status", { cache: "no-store" })).json();
    if (st.running) pollStatus();
    else if (st.last_error) $("#refresh-status").textContent = `Last refresh failed: ${st.last_error}. The page shows the previous snapshot.`;
  } catch { /* load() already showed the connection problem */ }
}
main();
