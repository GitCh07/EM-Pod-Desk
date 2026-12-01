// EM Pod Desk page. The browser only draws: every number comes from /api/snapshot, built by the nightly
// refresh (or Refresh now). A missing figure shows its reason, never a placeholder value.
import { info, setGlossary, initInfoIcons, fillSlots } from "./components/infoicon.js";
import { fmt, spark, barRow, meter, lanes, initHover } from "./components/charts.js";

const $ = (s) => document.querySelector(s);
const view = $("#view");
const root = document.documentElement;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const save = (k, v) => { try { localStorage.setItem(`pod-${k}`, v); } catch { /* storage blocked: the choice lasts this visit */ } };
const motionOn = () => root.dataset.motion === "on" && !matchMedia("(prefers-reduced-motion: reduce)").matches;
let SNAP = null, cur = "";

// ---------- small helpers ----------
const unitOf = (u) => (/percent/i.test(u || "") || u === "%" ? "%" : "");
const timeOf = (s) => { const d = new Date(s); return Number.isNaN(+d) ? s : d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); };
const firstSentence = (s) => String(s || "").split(/(?<=\.)\s/)[0];
const un = (reason) => `<span class="unavail" title="${esc(reason)}">Unavailable: ${esc(firstSentence(reason))}</span>`;
const fig = (f, dp = 2, { signed = false, suffix = "", prefix = "" } = {}) =>
  f.value === null || f.value === undefined ? un(f.unavailable) : `${prefix}${fmt(f.value, dp, signed)}${suffix}`;
const DIR = { 1: "Rising", 0: "Steady", "-1": "Falling" };
const rise = (i, step = 70) => (motionOn() ? ` an-rise" style="--d:${i * step}ms` : "");
const head = (title, sub, acts = "") => `<div class="head"><div><h1>${esc(title)}</h1><p class="sub">${sub}</p></div><div class="hacts">${acts}</div></div>`;
const GROUPS = [
  ["Dollar and rates", ["usd_em", "usd_afe", "ust10", "ust10_real"]],
  ["Credit", ["em_oas", "em_oas_hy", "em_oas_bbb", "em_oas_b", "em_oas_asia", "em_oas_emea", "em_oas_latam", "em_hy_minus_us_hy"]],
  ["Volatility", ["vxeem", "em_vol_minus_vix"]],
  ["Commodities and growth", ["oil", "copper", "gold", "cli_china", "cli_global"]],
];

// ---------- regime hero (Overview and Regime pages) ----------
function hero(r, i) {
  if (!r.label) {
    return `<div class="card glass hero${rise(i)}"><div><span class="hpill">EM regime</span><h2>Regime unavailable</h2>
      <p>${esc(r.unavailable)}. It needs the EM dollar index from FRED plus EEM and EMHY prices; see Sources.</p>
      <div class="hacts mt"><a class="hbtn" href="#sources">Check sources</a></div></div></div>`;
  }
  const p = Math.round(r.prob * 100), anim = motionOn();
  return `<div class="card glass hero${rise(i)}"><div><span class="hpill">EM regime ${info("regime.label")}</span><h2>${esc(r.label)}</h2>
      <p>The hidden Markov model puts the latest week (${esc(r.asof)}) in this state. Historical states, not a forecast.</p>
      <div class="hstats">
        <div><b>${esc(r.since)}</b><small>In this state since ${info("regime.since")}</small></div>
        <div><b>${fmt(r.expected_weeks, 0)} wk</b><small>Typical stay ${info("regime.expected_weeks")}</small></div>
        <div><b>${r.n_states}</b><small>States found ${info("regime.bic")}</small></div>
      </div>
      <div class="hacts"><a class="hbtn" href="#regime">Regime detail</a><a class="hbtn ghost" href="#drivers">Drivers</a></div></div>
    <div class="hring"><svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="42" fill="none" stroke="var(--hero-soft)" stroke-width="9"/>
      <circle cx="50" cy="50" r="42" fill="none" stroke="var(--hero-ink)" stroke-width="9" stroke-linecap="round" pathLength="100" stroke-dasharray="100" stroke-dashoffset="${100 - p}" transform="rotate(-90 50 50)"${anim ? ' class="an-ring"' : ""}/></svg>
      <div class="c"><div><b>${p}%</b><small>probability ${info("regime.prob")}</small></div></div></div></div>`;
}

// ---------- pages ----------
const PAGES = {
  overview(s) {
    const scored = s.sleeves.filter((x) => x.score.value !== null);
    const max = Math.max(...scored.map((x) => Math.abs(x.score.value)), 1e-9);
    const labels = s.driver_labels;
    const flagsHtml = s.alerts.length
      ? s.alerts.map((a) => `<li><span class="chip">${esc({ regime: "Regime", driver: "Driver", stale: "Stale", sign: "Sign", data: "Data" }[a.kind] || "Note")}</span><span>${esc(a.text)} ${info(a.glossary_id)}</span></li>`).join("")
      : `<li><span class="chip good">Clear</span><span>No regime change, no driver beyond ±2, no stale series.</span></li>`;
    const card = (x, i) => {
      const bm = x.benchmark || {};
      const bmLine = bm.index_name ? `Proxy for ${esc(bm.index_name)}${bm.filing_url ? `, <a href="${esc(bm.filing_url)}">${esc(bm.form)} ${esc(bm.filing_date)}</a>` : ""}` : un(bm.error || "benchmark not looked up yet");
      if (x.unavailable) return `<div class="card glass sleeve${rise(i + 2)}"><div class="top3"><div><div class="name">${esc(x.label)}</div><div class="bm">${bmLine}</div></div><span class="ticker">${esc(x.proxy)}</span></div><p class="cap mt">${un(x.unavailable)}</p></div>`;
      const v = x.score.value, chip = x.bias ? `<span class="chip ${/bull/i.test(x.bias) ? "up" : /bear/i.test(x.bias) ? "dn" : ""}">${esc(x.bias)}</span>` : "";
      const top = Object.entries(x.contributions).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 2);
      const flags = (x.flags || []).filter((f) => f.glossary_id === "flag.explains_little").map((f) => `<div class="flagline">${esc(f.text)} ${info(f.glossary_id)}</div>`).join("");
      return `<div class="card glass sleeve${rise(i + 2)}">
        <div class="top3"><div><div class="name">${esc(x.label)}</div><div class="bm">${bmLine}</div></div><span class="ticker">${esc(x.proxy)}</span></div>
        <div class="big"><b>${fmt(v, 2, true)}</b>${chip}</div>
        <div class="lbl">Tilt ${info("sleeve.score")}</div>
        <div class="pctrow mt">${x.percentile === null ? un(x.percentile_note) : `${meter(x.percentile)}<span class="tnum">${fmt(x.percentile, 0)}th pct</span>`} ${info("sleeve.percentile")}</div>
        ${spark(x.spark, { label: `${x.label} tilt`, dp: 2 })}
        <div class="drivers-mini">${top.map(([d, c]) => `<span><span>${esc(labels[d] || d)}</span><b class="tnum">${fmt(c, 2, true)}</b></span>`).join("")}</div>${flags}</div>`;
    };
    const movers = s.movers.map((m) => `<tr><th scope="row">${esc(m.label)}</th><td><a href="https://finance.yahoo.com/quote/${esc(m.proxy)}">${esc(m.proxy)}</a></td>
      <td class="num">${fig(m.price, 2, { prefix: "$" })}</td><td class="num">${fig(m.d1, 2, { signed: true, suffix: "%" })}</td>
      <td class="num">${fig(m.w1, 2, { signed: true, suffix: "%" })}</td><td class="num">${fig(m.m1, 2, { signed: true, suffix: "%" })}</td></tr>`).join("");
    view.innerHTML = head("Overview", `Data to ${esc(s.asof || "n/a")}. Snapshot built ${esc(timeOf(s.built_at))}.`) + hero(s.regime, 0) +
      `<div class="grid g-main mt">
        <div class="card glass${rise(1)}"><div class="cardhead"><div><h2>Tilt by sleeve ${info("sleeve.score")}</h2><p class="cap">How today's driver moves line up with what each sleeve has tended to gain from. Not a return forecast.</p></div></div>
          <div class="bars">${scored.map((x, i) => barRow(x.label, x.score.value, max, i, `${x.label}: ${fmt(x.score.value, 3, true)}, ${x.bias || "no bias"}`)).join("") || un("no sleeve could be scored")}</div>
          <div class="legend"><span><i style="background:var(--pos)"></i>Drivers line up with past gains</span><span><i style="background:var(--neg)"></i>with past losses</span></div></div>
        <div class="card glass${rise(2)}"><div class="cardhead"><div><h2>Flags</h2><p class="cap">What stands out in this snapshot</p></div></div><ul class="flags">${flagsHtml}</ul></div>
      </div>
      <div class="grid g-cards mt">${s.sleeves.map(card).join("")}</div>
      <div class="card glass mt${rise(14)}"><div class="cardhead"><div><h2>Proxy moves</h2><p class="cap">ETF total returns from Yahoo Finance adjusted closes; last close as quoted on Yahoo</p></div></div>
        <div class="tblwrap"><table class="tbl"><thead><tr><th scope="col">Sleeve</th><th scope="col">ETF</th><th scope="col" class="num">Last close ${info("movers.price")}</th><th scope="col" class="num">1D ${info("movers.d1")}</th><th scope="col" class="num">1W ${info("movers.w1")}</th><th scope="col" class="num">1M ${info("movers.m1")}</th></tr></thead><tbody>${movers}</tbody></table></div></div>`;
  },

  drivers(s) {
    const byId = Object.fromEntries(s.drivers.map((d) => [d.id, d]));
    const row = (d) => {
      const c = d.current, u = unitOf(c.unit);
      const src = c.url ? `<a href="${esc(c.url)}">${esc(c.source)}</a>` : esc(c.source);
      const notes = [d.role === "display" ? "Context only" : "", c.proxy_for ? `Proxy for ${c.proxy_for}` : "",
        d.short_history ? `Short history ${info("flag.short_history")}` : "", d.stale ? `Stale ${info("flag.stale")}` : "",
        d.z_source && d.z_source !== "Computed here" ? `z from Macro Terminal ${info("driver.z_source")}` : "",
        ...(d.flags || []).filter((f) => !/^dropped/.test(f)).map((f) => esc(f))].filter(Boolean);
      if (c.value === null) return `<div class="drow"><div><div class="nm">${esc(d.label)} ${info(`driver.${d.id}`)}</div><div class="meta">${src}</div></div><div class="why clamp" title="${esc(c.unavailable)}">Unavailable: ${esc(firstSentence(c.unavailable))}</div></div>`;
      const zc = d.z === null ? "" : `<span class="chip ${d.z > 0.5 ? "up" : d.z < -0.5 ? "dn" : ""}">${fmt(d.z, 2, true)}</span>`;
      return `<div class="drow"><div><div class="nm">${esc(d.label)} ${info(`driver.${d.id}`, c.asof)}</div><div class="meta">${esc(c.asof)}, ${src}</div></div>
        <div class="val">${fmt(c.value, 2)}${u}</div><div class="z">${zc}</div><div class="dir">${d.vote === null || d.vote === undefined ? "" : DIR[d.vote]}</div>
        <div>${spark(d.spark, { label: d.label, dp: 2, unit: u, h: 30 })}</div>
        ${notes.length ? `<div class="notes">${notes.map((n) => `<span class="chip">${n}</span>`).join("")}</div>` : ""}</div>`;
    };
    const groups = GROUPS.map(([name, ids], gi) => `<div class="card glass${rise(gi)}"><div class="cardhead"><div><h2>${esc(name)}</h2><p class="cap">Latest value, z ${info("driver.z")}, direction ${info("driver.vote")} and five years of history</p></div></div>${ids.filter((i) => byId[i]).map((i) => row(byId[i])).join("")}</div>`).join("");
    const opts = s.sleeves.map((x) => `<option value="${esc(x.id)}">${esc(x.label)}</option>`).join("");
    view.innerHTML = head("Drivers", "The global drivers behind every sleeve's tilt, how each sleeve has reacted to them, and whether the signs make sense.") +
      `<div class="grid">${groups}</div>
      <div class="card glass mt${rise(4)}"><div class="cardhead"><div><h2>What drives one sleeve ${info("sleeve.contribution")}</h2><p class="cap" id="contrib-cap"></p></div><select class="sel" id="sleeve-pick" aria-label="Sleeve">${opts}</select></div><div class="bars" id="contrib"></div></div>
      <div class="card glass mt${rise(5)}"><div class="cardhead"><div><h2>Beta table ${info("beta.ridge")}</h2><p class="cap">Each cell: the sleeve's monthly return, in percentage points, for a one-standard-deviation monthly move in the driver.</p></div>
        <select class="sel" id="beta-metric" aria-label="Which beta"><option value="ridge">Joint, 36 months</option><option value="uni">Alone, 36 months</option><option value="full">Alone, full history</option></select></div>
        <div class="tblwrap"><table class="tbl heat" id="beta-table"><thead></thead><tbody></tbody></table></div></div>
      <div class="card glass mt${rise(6)}"><div class="cardhead"><div><h2>Sign check ${info("beta.sign_check")}</h2><p class="cap">Estimated signs against what you'd expect. A mismatch is shown, never corrected.</p></div></div>
        <div class="tblwrap"><table class="tbl"><thead><tr><th scope="col">Sleeve</th><th scope="col">Driver</th><th scope="col">Expected</th><th scope="col" class="num">Beta alone</th><th scope="col" class="num">t ${info("beta.t")}</th><th scope="col">Result</th></tr></thead><tbody>${
          s.sign_check.map((c) => `<tr><th scope="row">${esc(c.sleeve_label)}</th><td>${esc(c.driver_label)}</td><td>${c.expected < 0 ? "Negative" : "Positive"}</td><td class="num">${c.got === null ? "" : fmt(c.got, 2, true)}</td><td class="num">${c.t === null ? "" : fmt(c.t, 1, true)}</td><td>${c.ok === null ? un("not fitted") : c.ok ? '<span class="chip good">As expected</span>' : '<span class="chip bad">Opposite sign</span>'}</td></tr>`).join("")}</tbody></table></div></div>`;
    const params = new URLSearchParams(location.hash.split("?")[1] || "");
    const pick = $("#sleeve-pick"), metric = $("#beta-metric");
    pick.value = s.sleeves.some((x) => x.id === params.get("sleeve")) ? params.get("sleeve") : "em_eq";
    metric.value = ["ridge", "uni", "full"].includes(params.get("metric")) ? params.get("metric") : "ridge";
    const sync = () => history.replaceState(null, "", `#drivers?${new URLSearchParams({ sleeve: pick.value, metric: metric.value })}`);
    pick.addEventListener("change", () => { contrib(s, pick.value); sync(); });
    metric.addEventListener("change", () => { betas(s, metric.value); sync(); });
    contrib(s, pick.value);
    betas(s, metric.value);
  },

  regime(s) {
    const r = s.regime;
    const states = r.label ? r.states.map((x) => `<tr><th scope="row">${esc(x.label || `State ${x.id}`)}${x.id === r.state ? ' <span class="chip up">Now</span>' : ""}</th>
      <td class="num">${fmt(x.eq_mean * 100, 1, true)}%</td><td class="num">${fmt(x.usd_mean * 100, 1, true)}%</td><td class="num">${fmt(x.hy_mean * 100, 1, true)}%</td>
      <td class="num">${fmt(x.eq_vol * 100, 1)}%</td><td class="num">${fmt(x.share * 100, 0)}%</td></tr>`).join("") : "";
    const inputs = (r.inputs || []).map((i) => `${i.url ? `<a href="${esc(i.url)}">${esc(i.name)}</a>` : esc(i.name)} to ${esc(i.asof || "n/a")}`).join(", ");
    view.innerHTML = head("Regime", `Weekly states from EM equity, the EM dollar index and EM high yield. Inputs: ${inputs}.`) + hero(r, 0) +
      (r.label ? `<div class="card glass mt${rise(1)}"><div class="cardhead"><div><h2>Five-year path</h2><p class="cap">One row per state; a mark for every week the model put the market there. Hover a mark for its dates.</p></div></div><div class="lanes">${lanes(r.path, r.states.filter((x) => x.label))}</div></div>
      <div class="card glass mt${rise(2)}"><div class="cardhead"><div><h2>What each state looks like ${info("regime.stats")}</h2><p class="cap">Average annualised moves while in the state. These numbers are where the names come from.</p></div></div>
        <div class="tblwrap"><table class="tbl"><thead><tr><th scope="col">State</th><th scope="col" class="num">EM equity</th><th scope="col" class="num">EM dollar</th><th scope="col" class="num">EM high yield</th><th scope="col" class="num">EM equity vol</th><th scope="col" class="num">Share of weeks</th></tr></thead><tbody>${states}</tbody></table></div>
        <p class="cap mt">BIC ${info("regime.bic")}: ${Object.entries(r.bic).map(([k, v]) => `${k} states ${fmt(v, 1)}`).join(", ")}. Lower wins; the model kept ${r.n_states}.</p></div>` : "");
  },

  sources(s) {
    const tiles = s.sources.map((x, i) => {
      const ok = x.failed === 0;
      return `<div class="card glass srccard${rise(i)}"><div class="cardhead"><h2>${esc(x.name)}</h2><span class="chip ${ok ? "good" : "bad"}">${ok ? "Working" : "Needs attention"}</span></div>
        <p class="state tnum">${x.ok} of ${x.ok + x.failed}</p><p>series answered on the last refresh</p>
        ${x.error ? `<p title="${esc(x.error)}">${esc(firstSentence(x.error))}</p>` : ""}${x.fix ? `<div class="fix">${esc(x.fix)}</div>` : ""}</div>`;
    }).join("");
    view.innerHTML = head("Sources", `Where every number comes from and what didn't arrive. Refreshes nightly at 2:17 AM New York time and whenever you press Refresh now.`) +
      `<div class="grid g4">${tiles}</div>
      <div class="card glass mt${rise(4)}"><div class="cardhead"><div><h2>Unavailable ${info("unavailable")}</h2><p class="cap">${s.unavailable.length} figures the desk could not get or compute. Nothing here is estimated or filled in.</p></div></div>
        ${s.unavailable.length ? `<ul class="ulist">${s.unavailable.map((u) => `<li><b>${esc(u.what)}</b>: ${esc(u.reason)}</li>`).join("")}</ul>` : "<p>Nothing is missing.</p>"}</div>`;
  },
};

function contrib(s, id) {
  const x = s.sleeves.find((y) => y.id === id) || s.sleeves[0], labels = s.driver_labels;
  if (!x || x.unavailable) { $("#contrib").innerHTML = un(x ? x.unavailable : "no sleeves"); $("#contrib-cap").textContent = ""; return; }
  const rows = Object.entries(x.contributions).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  const max = Math.max(...rows.map((r) => Math.abs(r[1])), 1e-9);
  $("#contrib").innerHTML = rows.map(([d, v], i) => barRow(labels[d] || d, v, max, i)).join("");
  const b = x.betas;
  $("#contrib-cap").innerHTML = `${esc(x.label)} tilt ${fmt(x.score.value, 2, true)} is the sum of these bars. Betas fit ${esc(b.start)} to ${esc(b.end)}, R² ${fmt(b.r2, 2)} ${info("beta.r2")}.` +
    (x.dropped.length ? ` Not scored: ${x.dropped.map((d) => esc(labels[d] || d)).join(", ")}.` : "");
}

function betas(s, metric) {
  const rows = s.beta_table, labels = s.driver_labels;
  const drivers = [...new Set(rows.flatMap((r) => Object.keys(r.drivers)))];
  const max = Math.max(...rows.flatMap((r) => drivers.map((d) => Math.abs(r.drivers[d]?.[metric] ?? 0))), 1e-9);
  $("#beta-table thead").innerHTML = `<tr><th scope="col">Sleeve</th><th scope="col" class="num">R² ${info("beta.r2")}</th>${drivers.map((d) => `<th scope="col" class="num wrap">${esc(labels[d] || d)}</th>`).join("")}</tr>`;
  $("#beta-table tbody").innerHTML = rows.length ? rows.map((r) => `<tr><th scope="row">${esc(r.label)}${r.explains_little ? ` ${info("flag.explains_little")}` : ""}</th><td class="num">${fmt(r.r2, 2)}</td>${drivers.map((d) => {
    const c = r.drivers[d], v = c ? c[metric] : null;
    if (v === null || v === undefined) return '<td class="cell unavail">n/a</td>';
    const k = Math.min(1, Math.abs(v) / max), pole = v >= 0 ? "--pos" : "--neg";
    const t = metric === "full" ? c.full_t : metric === "uni" ? c.t : null;
    return `<td class="cell" data-tip="${esc(`${labels[d] || d}: ${fmt(v, 3, true)}${t !== null ? `, t ${fmt(t, 1, true)}` : ""}`)}" style="background:color-mix(in oklab, var(${pole}) ${(k * 38).toFixed(0)}%, transparent)">${fmt(v, 2, true)}</td>`;
  }).join("")}</tr>`).join("") : `<tr><td>${un("no sleeve could be fitted yet")}</td></tr>`;
}

// ---------- router ----------
function chrome(s) {
  const r = s.regime;
  $("#regime-pill-text").textContent = r.label ? `${r.label}, ${Math.round(r.prob * 100)}%` : "Unavailable";
  $("#asof").textContent = `Data to ${s.asof || "n/a"}`;
  const bad = s.sources.filter((x) => x.failed).length, b = $("#b-sources");
  b.hidden = !bad; b.textContent = bad;
  const banner = $("#banner");
  const keyIssue = s.sources.find((x) => x.fix && /\.env/.test(x.fix));
  banner.hidden = !keyIssue;
  banner.innerHTML = keyIssue ? `<b>${esc(keyIssue.name)} isn't connected.</b> ${esc(keyIssue.fix)} <a href="#sources">See sources</a>` : "";
}

function go(p, animate = true) {
  if (!SNAP) return;
  if (!PAGES[p]) p = "overview";
  cur = p;
  PAGES[p](SNAP);
  document.querySelectorAll(".nav").forEach((a) => (a.dataset.p === p ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  if (animate && motionOn()) { view.classList.remove("in"); void view.offsetWidth; view.classList.add("in"); }
}
window.addEventListener("hashchange", () => { const p = location.hash.slice(1).split("?")[0]; if (p !== cur) { go(p); scrollTo({ top: 0 }); } });

// ---------- loading, empty and error states ----------
function stateMsg(title, body, retry) {
  view.innerHTML = `<div class="msg" role="${retry ? "alert" : "status"}"><h1>${esc(title)}</h1><p class="sub">${body}</p>${retry ? '<p><button class="btn" type="button" id="retry">Try again</button></p>' : ""}</div>`;
  $("#retry")?.addEventListener("click", load);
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
    return stateMsg("Can't reach the desk", `The page couldn't load the snapshot (${esc(e.message)}). Check that the desk is still running in Terminal, then try again.`, true);
  }
  if (snap.status === "building") {
    stateMsg("Building the first snapshot", "The desk is downloading FRED, Yahoo, SEC and OECD data and fitting the models. That takes a few minutes the first time; this page checks again every 10 seconds.");
    emptyTimer = setTimeout(load, 10000);
    return;
  }
  SNAP = snap;
  chrome(snap);
  go(location.hash.slice(1).split("?")[0] || "overview", true);
}

// ---------- refresh ----------
async function pollStatus() {
  try {
    const st = await (await fetch("/api/status", { cache: "no-store" })).json(), btn = $("#refresh");
    if (st.running) {
      btn.setAttribute("aria-busy", "true");
      $("#refresh-status").textContent = `Refreshing since ${timeOf(st.started_at)}. This takes a few minutes.`;
      setTimeout(pollStatus, 3000);
      return;
    }
    btn.removeAttribute("aria-busy");
    $("#refresh-status").textContent = st.last_error ? `Last refresh failed: ${st.last_error}` : "";
    await load();
  } catch (e) {
    $("#refresh-status").textContent = `Couldn't check the refresh (${e.message}).`;
  }
}
$("#refresh").addEventListener("click", async () => {
  if ($("#refresh").getAttribute("aria-busy") === "true") return;
  try {
    const r = await (await fetch("/api/refresh", { method: "POST" })).json();
    $("#refresh-status").textContent = r.status === "already running" ? "A refresh is already running." : "Refresh started.";
    pollStatus();
  } catch (e) {
    $("#refresh-status").textContent = `Couldn't start a refresh (${e.message}).`;
  }
});

// ---------- skins and motion ----------
const SKINS = [
  { id: "terminal", name: "Terminal", note: "Graphite and amber", sw: "linear-gradient(135deg,#0b0a09,#2a2016 60%,#f5a524)" },
  { id: "ledger", name: "Ledger", note: "Banker's green and jade", sw: "linear-gradient(135deg,#050e0b,#123d2c 60%,#34d399)" },
  { id: "treasury", name: "Treasury", note: "Banknote navy and brass", sw: "linear-gradient(135deg,#050816,#1a2a5e 60%,#e2b45c)" },
  { id: "paper", name: "Paper", note: "Daylight, navy ink", sw: "linear-gradient(135deg,#f6f2ea,#e7e9ee 60%,#b45309)" },
];
const curSkin = () => root.dataset.skin || "terminal";
const skinPop = $("#skins"), skinBtn = $("#skinbtn");
function drawSkins() {
  $("#skinlist").innerHTML = SKINS.map((k) => `<button class="skin" type="button" data-skin="${k.id}" aria-pressed="${k.id === curSkin()}"><span class="sw" style="background:${k.sw}"></span><span><b>${k.name}</b><small>${k.note}</small></span><svg class="i tick" viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5"/></svg></button>`).join("");
}
skinBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  const show = skinPop.hidden;
  drawSkins(); skinPop.hidden = !show; skinBtn.setAttribute("aria-expanded", String(show));
  if (show) skinPop.querySelector("[aria-pressed=true]").focus();
});
skinPop.addEventListener("click", (e) => {
  e.stopPropagation();
  const b = e.target.closest(".skin");
  if (!b) return;
  if (b.dataset.skin === "terminal") delete root.dataset.skin; else root.dataset.skin = b.dataset.skin;
  save("skin", b.dataset.skin); drawSkins(); drawAscii();
});
document.addEventListener("click", () => { if (!skinPop.hidden) { skinPop.hidden = true; skinBtn.setAttribute("aria-expanded", "false"); } });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !skinPop.hidden) { skinPop.hidden = true; skinBtn.setAttribute("aria-expanded", "false"); skinBtn.focus(); } });
const mb = $("#motion");
const syncMotion = () => mb.setAttribute("aria-pressed", String(root.dataset.motion === "on"));
mb.addEventListener("click", () => { root.dataset.motion = root.dataset.motion === "on" ? "off" : "on"; save("motion", root.dataset.motion); syncMotion(); if (SNAP) go(cur, true); });
syncMotion();

// ---------- ASCII field (texture library recipe 22): seeded, still, redrawn on resize ----------
function noise2(seed) {
  let s = seed;
  const R = () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
  const p = [...Array(256)].map(R), h = (x, y) => p[(x * 73856093 ^ y * 19349663) & 255], sm = (t) => t * t * (3 - 2 * t);
  return (x, y) => { const xi = Math.floor(x), yi = Math.floor(y), xf = sm(x - xi), yf = sm(y - yi);
    const a = h(xi, yi), b = h(xi + 1, yi), c = h(xi, yi + 1), d = h(xi + 1, yi + 1);
    return a + (b - a) * xf + (c - a) * yf + (a - b - c + d) * xf * yf; };
}
function drawAscii() {
  const el = $("#ascii"), n = noise2(6), chars = " .:-=+*#%@";
  const cols = Math.ceil(innerWidth / 5.4), rows = Math.ceil(innerHeight / 9);
  let out = "";
  for (let y = 0; y < rows; y++) {
    for (let x = 0; x < cols; x++) { const v = n(x / 9, y / 5) * 0.8 + (1 - y / rows) * 0.25; out += chars[Math.min(9, Math.floor(v * 10))]; }
    out += "\n";
  }
  el.textContent = out;
}
let rt;
addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(drawAscii, 150); });

// ---------- boot ----------
(async function main() {
  drawAscii();
  initInfoIcons();
  initHover($("#hover-tip"));
  try { setGlossary(await (await fetch("/static/glossary.json")).json()); } catch { /* icons stay empty; figures still render */ }
  fillSlots();
  await load();
  try {
    const st = await (await fetch("/api/status", { cache: "no-store" })).json();
    if (st.running) pollStatus();
  } catch { /* load() already showed the connection problem */ }
})();
