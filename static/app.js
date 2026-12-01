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
let SNAP = null, cur = "", GLOSS = {}, WATCH = [], watchTimer;

// ---------- small helpers ----------
const unitOf = (u) => (/percent/i.test(u || "") || u === "%" ? "%" : "");
const timeOf = (s) => { const d = new Date(s); return Number.isNaN(+d) ? s : d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); };
const firstSentence = (s) => String(s || "").split(/(?<=\.)\s/)[0];
const un = (reason) => `<span class="unavail" title="${esc(reason)}">Unavailable: ${esc(firstSentence(reason))}</span>`;
const fig = (f, dp = 2, { signed = false, suffix = "", prefix = "" } = {}) =>
  f.value === null || f.value === undefined ? un(f.unavailable) : `${prefix}${fmt(f.value, dp, signed)}${suffix}`;
const ord = (v) => { const n = Math.round(v), t = n % 100; return `${n}${t >= 11 && t <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" })[n % 10] || "th"}`; };
// keeps an info icon on the same line as the last word of a label that wraps
const withInfo = (label, id) => { const t = String(label), i = t.lastIndexOf(" "); return `${esc(t.slice(0, i + 1))}<span class="nowrap">${esc(t.slice(i + 1))} ${info(id)}</span>`; };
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
  const p = Math.round(r.prob * 100), anim = motionOn(), pTxt = r.prob >= 0.995 ? "&gt;99%" : `${p}%`;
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
      <div class="c"><div><b>${pTxt}</b><small>probability ${info("regime.prob")}</small></div></div></div></div>`;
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
      if (x.unavailable) return `<div class="card glass sleeve${rise(i + 2)}"><div class="top3"><div><div class="name">${withInfo(x.label, `sleeves.${x.id}`)}</div><div class="bm">${bmLine}</div></div><span class="ticker">${esc(x.proxy)}</span></div><p class="cap mt">${un(x.unavailable)}</p></div>`;
      const v = x.score.value, chip = x.bias ? `<span class="chip ${/bull/i.test(x.bias) ? "up" : /bear/i.test(x.bias) ? "dn" : ""}">${esc(x.bias)}</span>` : "";
      const top = Object.entries(x.contributions).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 2);
      const flags = (x.flags || []).filter((f) => f.glossary_id === "flag.explains_little").map((f) => `<div class="flagline">${esc(f.text)} ${info(f.glossary_id)}</div>`).join("");
      return `<div class="card glass sleeve${rise(i + 2)}">
        <div class="top3"><div><div class="name">${withInfo(x.label, `sleeves.${x.id}`)}</div><div class="bm">${bmLine}</div></div><span class="ticker">${esc(x.proxy)}</span></div>
        <div class="big"><b>${fmt(v, 2, true)}</b>${chip}</div>
        <div class="lbl">Tilt ${info("sleeve.score")}</div>
        <div class="pctrow mt">${x.percentile === null ? un(x.percentile_note) : `${meter(x.percentile)}<span class="tnum">${ord(x.percentile)} pct</span>`} ${info("sleeve.percentile")}</div>
        ${spark(x.spark, { label: `${x.label} tilt`, dp: 2 })}
        <div class="drivers-mini">${top.map(([d, c]) => `<span><span>${esc(labels[d] || d)}</span><b class="tnum">${fmt(c, 2, true)}</b></span>`).join("")}</div>${flags}</div>`;
    };
    const movers = s.movers.map((m) => `<tr><th scope="row">${withInfo(m.label, `sleeves.${m.sleeve}`)}</th><td><a href="https://finance.yahoo.com/quote/${esc(m.proxy)}">${esc(m.proxy)}</a></td>
      <td class="num">${fig(m.price, 2, { prefix: "$" })}</td><td class="num">${fig(m.d1, 2, { signed: true, suffix: "%" })}</td>
      <td class="num">${fig(m.w1, 2, { signed: true, suffix: "%" })}</td><td class="num">${fig(m.m1, 2, { signed: true, suffix: "%" })}</td></tr>`).join("");
    view.innerHTML = head("Overview", `Data to ${esc(s.asof || "n/a")}. Snapshot built ${esc(timeOf(s.built_at))}.`) + hero(s.regime, 0) +
      `<div class="grid g-main mt">
        <div class="card glass${rise(1)}"><div class="cardhead"><div><h2>Tilt by sleeve ${info("sleeve.score")}</h2><p class="cap">How today's driver moves line up with what each sleeve has tended to gain from. Not a return forecast.</p></div></div>
          <div class="bars">${scored.map((x, i) => barRow(x.label, x.score.value, max, i, `${x.label}: ${fmt(x.score.value, 3, true)}, ${x.bias || "no bias"}`)).join("") || un("no sleeve could be scored")}</div>
          <div class="legend"><span><i style="background:var(--pos)"></i>Drivers line up with past gains</span><span><i style="background:var(--neg)"></i>with past losses</span></div></div>
        <div class="card glass${rise(2)}"><div class="cardhead"><div><h2>Flags</h2><p class="cap">What stands out in this snapshot</p></div></div><ul class="flags">${flagsHtml}</ul></div>
      </div>
      ${changesCard(s.changes)}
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
        d.z_source && d.z_source !== "Computed here" ? `<span title="${esc(d.z_source)}">${/stand-in/.test(d.z_source) ? "z on a longer stand-in" : "z from Macro Terminal"}</span> ${info("driver.z_source")}` : "",
        ...(d.flags || []).filter((f) => !/^dropped/.test(f)).map((f) => esc(f))].filter(Boolean);
      if (c.value === null) return `<div class="drow"><div><div class="nm">${esc(d.label)} ${info(`driver.${d.id}`)}</div><div class="meta">${src}</div></div><div class="why clamp" title="${esc(c.unavailable)}">Unavailable: ${esc(firstSentence(c.unavailable))}</div></div>`;
      const zc = d.z === null ? "" : `<span class="chip ${d.z > 0.5 ? "up" : d.z < -0.5 ? "dn" : ""}">${fmt(d.z, 2, true)}</span>`;
      return `<div class="drow"><div><div class="nm">${esc(d.label)} ${info(`driver.${d.id}`, c.asof)}</div><div class="meta">${esc(c.asof)}, ${src}</div></div>
        <div class="val">${fmt(c.value, 2)}${u}</div><div class="z">${zc}</div><div class="dir">${d.vote === null || d.vote === undefined ? "" : DIR[d.vote]}</div>
        <div>${spark(d.spark, { label: d.label, dp: 2, unit: u, h: 30 })}</div>
        <button class="btn sm hbtn2" type="button" data-hist="${esc(d.id)}" aria-expanded="false" aria-controls="dh-${esc(d.id)}">History</button>
        ${notes.length ? `<div class="notes">${notes.map((n) => `<span class="chip">${n}</span>`).join("")}</div>` : ""}
        <div class="dhist" id="dh-${esc(d.id)}" hidden></div></div>`;
    };
    const groups = GROUPS.map(([name, ids], gi) => `<div class="card glass${rise(gi)}"><div class="cardhead"><div><h2>${esc(name)}</h2><p class="cap">Each row: latest value, five years of history, z ${info("driver.z")} and direction ${info("driver.vote")}</p></div></div>${ids.filter((i) => byId[i]).map((i) => row(byId[i])).join("")}</div>`).join("");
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
    view.querySelectorAll("[data-hist]").forEach((b) => b.addEventListener("click", () => {
      const d = byId[b.dataset.hist], box = $(`#dh-${CSS.escape(d.id)}`), open = b.getAttribute("aria-expanded") !== "true";
      b.setAttribute("aria-expanded", String(open));
      b.textContent = open ? "Hide history" : "History";
      if (open && !box.innerHTML) box.innerHTML = driverHistory(d);
      box.hidden = !open;
    }));
  },

  regime(s) {
    const r = s.regime;
    const states = r.label ? r.states.map((x) => `<tr><th scope="row">${esc(x.label || `State ${x.id}`)}${x.id === r.state ? ' <span class="chip up">Now</span>' : ""}</th>
      <td class="num">${fmt(x.eq_mean * 100, 1, true)}%</td><td class="num">${fmt(x.usd_mean * 100, 1, true)}%</td><td class="num">${fmt(x.hy_mean * 100, 1, true)}%</td>
      <td class="num">${fmt(x.eq_vol * 100, 1)}%</td><td class="num">${fmt(x.share * 100, 0)}%</td></tr>`).join("") : "";
    const inputs = (r.inputs || []).map((i) => `${i.url ? `<a href="${esc(i.url)}">${esc(i.name)}</a>` : esc(i.name)} to ${esc(i.asof || "n/a")}`).join(", ");
    view.innerHTML = head("Regime", `Weekly states from EM equity, the EM dollar index and EM high yield. Inputs: ${inputs}.`) + hero(r, 0) +
      (r.label ? `<div class="card glass mt${rise(1)}"><div class="cardhead"><div><h2>Five-year path</h2><p class="cap">One row per state; a mark for every week the model put the market there. Hover a mark for its dates.</p></div></div><div>${lanes(r.path, r.states.filter((x) => x.label))}</div></div>
      <div class="card glass mt${rise(2)}"><div class="cardhead"><div><h2>What each state looks like ${info("regime.stats")}</h2><p class="cap">Average annualised moves while in the state. These numbers are where the names come from.</p></div></div>
        <div class="tblwrap"><table class="tbl"><thead><tr><th scope="col">State</th><th scope="col" class="num">EM equity</th><th scope="col" class="num">EM dollar</th><th scope="col" class="num">EM high yield</th><th scope="col" class="num">EM equity vol</th><th scope="col" class="num">Share of weeks</th></tr></thead><tbody>${states}</tbody></table></div>
        <p class="cap mt">BIC ${info("regime.bic")} by number of states: ${Object.entries(r.bic).map(([k, v]) => `${k} states ${fmt(v, 1)}`).join(", ")}. Lower fits better, so the model kept ${r.n_states}.</p></div>` : "");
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

  watchlist() {
    view.innerHTML = head("Watchlist", "Mutual funds and ETFs you follow, checked against Yahoo Finance prices and each fund's own SEC prospectus. They update with every refresh.") +
      `<div class="card glass${rise(0)}"><form id="wform" class="addrow" novalidate>
        <label for="wtick">Ticker</label>
        <input id="wtick" class="field" name="ticker" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="10" placeholder="As shown on Yahoo Finance, e.g. EMB" aria-describedby="wmsg">
        <button class="btn dark" type="submit">Add to watchlist</button>
        <button class="btn" type="button" id="wfoldall" hidden>Collapse all</button></form>
        <p id="wmsg" class="cap" role="status"></p></div>
      <div class="grid g-funds mt" id="wcards"></div>`;
    $("#wform").addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = $("#wtick"), msg = $("#wmsg"), t = input.value.trim().toUpperCase();
      if (!t) { msg.textContent = "Type a ticker first."; input.focus(); return; }
      msg.textContent = `Adding ${t}…`;
      try {
        const r = await fetch("/api/watchlist", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "add", ticker: t }) });
        const j = await r.json();
        if (!r.ok) { msg.textContent = j.error || "Couldn't add that ticker."; return; }
        msg.textContent = j.status === "added" ? `${t} added. Getting its prices and prospectus; this takes up to a minute.` : `${t} is already on the list.`;
        input.value = "";
        loadWatch();
      } catch (err) { msg.textContent = `Couldn't reach the desk (${err.message}).`; }
    });
    drawWatch();
  },

  guide() {
    const groups = [["Sleeves", /^sleeves\./], ["Drivers", /^driver\./], ["Tilt and betas", /^(sleeve|beta)\./], ["Regime", /^regime\./], ["Prices and funds", /^(movers|watch)\./], ["Flags", /^(flag\.|unavailable)/]];
    const entry = ([id, g]) => `<details class="gl" data-q="${esc(`${g.title} ${g.what} ${g.how} ${g.read}`.toLowerCase())}"><summary>${esc(g.title)}</summary>
      <dl><dt>What</dt><dd>${esc(g.what)}</dd>${g.how ? `<dt>How</dt><dd>${esc(g.how)}</dd>` : ""}<dt>Reading it</dt><dd>${esc(g.read)}</dd><dt>Source</dt><dd>${esc(g.source)}</dd></dl></details>`;
    const gl = groups.map(([name, re]) => {
      const items = Object.entries(GLOSS).filter(([id]) => re.test(id)).sort((a, b) => a[1].title.localeCompare(b[1].title));
      return items.length ? `<section class="glgroup"><h3>${esc(name)}</h3>${items.map(entry).join("")}</section>` : "";
    }).join("");
    const steps = [
      ["Read each driver", "Nineteen global series: the dollar, Treasury yields, EM credit spreads, volatility, oil, copper, gold and leading indicators, from FRED, OECD and Yahoo Finance."],
      ["Score how unusual its move is", "Pace over a short window minus pace over a long one (for daily data, 21 vs 252 trading days), divided by 1.4826 × the median absolute deviation of that gap over ten years. That is the z. Beyond ±0.5 counts as rising or falling."],
      ["Learn how each sleeve reacts", "Each sleeve's monthly ETF return is regressed on all drivers' standardised monthly moves over the last 36 complete months (ridge regression, penalty picked by cross-validation from 0.1, 1 and 10). Each beta: the sleeve's return, in percentage points, for a one-standard-deviation driver move."],
      ["Add it up into a tilt", "Tilt = Σ beta × today's z. Positive means today's driver moves line up with what the sleeve has gained from before."],
      ["Put the tilt in context", "The percentile ranks today's tilt against the sleeve's own history, using only drivers with at least 60 months of z history. 80+ Very bullish, 60–80 Bullish, 40–60 Neutral, 20–40 Bearish, under 20 Very bearish."],
      ["Find the regime", "A hidden Markov model reads weekly EM equity (EEM) returns, EM dollar changes and EM high-yield (EMHY) returns, tries 3 and 4 states, keeps the count with the lower BIC, and takes the best of 10 starts. States are named from their average moves: equity up with the dollar down is risk-on, the reverse risk-off."],
      ["Check funds you follow", "Each watchlist fund gets trailing returns, volatility and drawdown from Yahoo adjusted prices, the index it tracks from its SEC prospectus, the sleeves it moves most like, and its record in each regime state."],
    ];
    view.innerHTML = head("Guide", "What the desk computes, how, and what each term means. Short on purpose; every ⓘ on the other pages opens the same entries.") +
      `<div class="grid g-guide">
        <div class="card glass${rise(0)}"><div class="cardhead"><h2>Read it in 30 seconds</h2></div>
          <ul class="keys">
            <li><b>Tilt</b><span>Do today's driver moves line up with what this sleeve has gained from before? Positive yes, negative no. Not a return forecast.</span></li>
            <li><b>Percentile and bias</b><span>How today's tilt ranks against the sleeve's own past, and the word for that band.</span></li>
            <li><b>Regime</b><span>Which of a few historical market states the latest week looks most like, with the model's probability.</span></li>
            <li><b>z</b><span>How unusual a driver's recent move is. Around ±2 is rare; 0 is ordinary.</span></li>
            <li><b>Unavailable</b><span>The desk couldn't get or compute that figure. It says why and never fills in a guess.</span></li>
          </ul></div>
        <div class="card glass${rise(1)}"><div class="cardhead"><h2>Method</h2></div>
          <ol class="steps">${steps.map(([t, d]) => `<li><b>${esc(t)}</b><span>${esc(d)}</span></li>`).join("")}</ol></div>
      </div>
      <div class="card glass mt${rise(2)}"><div class="cardhead"><div><h2>Glossary</h2><p class="cap">${Object.keys(GLOSS).length} terms. Open one to see what it is, how it's worked out, how to read it and where it comes from.</p></div>
        <input class="field" id="glq" type="search" placeholder="Search terms" aria-label="Search the glossary"></div>
        <div class="glcols" id="glbody">${gl}</div><p class="cap" id="glnone" hidden>No term matches that.</p></div>
      <div class="card glass mt${rise(3)}"><div class="cardhead"><h2>Limits</h2></div>
        <ul class="keys"><li><b>Free data</b><span>FRED, Yahoo Finance, SEC EDGAR and OECD. Some ICE credit spread series on FRED only go back about three years, so those betas use EMHY minus IEI returns as a stand-in for older history, and say so.</span></li>
        <li><b>History, not prophecy</b><span>Betas, regimes and fund records describe what happened. Relationships shift, especially across regimes.</span></li>
        <li><b>Educational</b><span>For understanding and monitoring, not advice.</span></li></ul></div>`;
    $("#glq").addEventListener("input", (e) => {
      const q = e.target.value.trim().toLowerCase();
      let shown = 0;
      document.querySelectorAll(".gl").forEach((d) => { const ok = !q || d.dataset.q.includes(q); d.hidden = !ok; if (ok) { shown++; if (q) d.open = true; } });
      document.querySelectorAll(".glgroup").forEach((g) => (g.hidden = ![...g.querySelectorAll(".gl")].some((d) => !d.hidden)));
      $("#glnone").hidden = shown > 0;
    });
  },
};


function driverHistory(d) {
  const u = unitOf(d.current.unit), first = d.history?.[0]?.[0], last = d.history?.[d.history.length - 1]?.[0];
  const zf = d.z_hist?.[0]?.[0];
  return `<div class="hpanel"><div class="hlabel">Level at each month-end ${info("driver.history")}<span class="hdate">${esc(first || "")} to ${esc(last || "")}</span></div>
      ${spark(d.history, { w: 720, h: 110, dp: 2, unit: u, label: `${d.label} history`, cls: "big" })}
      <div class="hlabel">z at each month-end, ±2 shaded ${info("driver.z")}<span class="hdate">${esc(zf || "")} to ${esc(d.z_hist?.[d.z_hist.length - 1]?.[0] || "")}</span></div>
      ${d.z_hist?.length ? spark(d.z_hist, { w: 720, h: 80, dp: 2, label: `${d.label} z history`, band: [-2, 2], cls: "big" }) : un("not enough history for a z history")}
      <p class="cap">${esc(d.z_source === "Computed here" ? "z computed here from this series." : d.z_source)}</p></div>`;
}

function changesCard(c) {
  if (!c) return "";
  if (c.unavailable) return `<div class="card glass mt"><div class="cardhead"><div><h2>What changed ${info("changes.what")}</h2><p class="cap">${esc(c.unavailable)}</p></div></div></div>`;
  const chg = (v, dp = 2) => `<span class="chip ${v > 0.005 ? "up" : v < -0.005 ? "dn" : ""}">${fmt(v, dp, true)}</span>`;
  const reg = c.regime.then && c.regime.now !== c.regime.then ? `<p class="cap">Regime moved from ${esc(c.regime.then)} to ${esc(c.regime.now)}.</p>` : "";
  return `<div class="card glass mt${rise(3)}"><div class="cardhead"><div><h2>What changed ${info("changes.what")}</h2>
      <p class="cap">Since ${esc(c.when)}: the snapshot built ${esc(timeOf(c.since))}, with data to ${esc(c.since_asof || "n/a")}.</p>${reg}</div></div>
    <div class="grid g-two">
      <div><h3 class="sub3">Tilt by sleeve, then to now</h3>${c.sleeves.slice(0, 6).map((r) => `<div class="chrow"><span>${esc(r.label)}</span><span class="tnum muted">${fmt(r.then, 2, true)} to ${fmt(r.now, 2, true)}</span>${chg(r.delta)}</div>`).join("") || un("no sleeve scored in both")}</div>
      <div><h3 class="sub3">Driver z, then to now</h3>${c.drivers.map((r) => `<div class="chrow"><span>${esc(r.label)}</span><span class="tnum muted">${fmt(r.z_then, 2, true)} to ${fmt(r.z, 2, true)}</span>${chg(r.dz)}</div>`).join("") || un("no driver scored in both")}</div>
    </div></div>`;
}

function contrib(s, id) {
  const x = s.sleeves.find((y) => y.id === id) || s.sleeves[0], labels = s.driver_labels;
  if (!x || x.unavailable) { $("#contrib").innerHTML = un(x ? x.unavailable : "no sleeves"); $("#contrib-cap").textContent = ""; return; }
  const rows = Object.entries(x.contributions).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  const max = Math.max(...rows.map((r) => Math.abs(r[1])), 1e-9);
  $("#contrib").innerHTML = rows.map(([d, v], i) => barRow(labels[d] || d, v, max, i)).join("");
  const b = x.betas;
  $("#contrib-cap").innerHTML = `${esc(x.label)} tilt ${fmt(x.score.value, 2, true)} is the sum of these bars. Betas fit ${esc(b.start)} to ${esc(b.end)}, R² ${info("beta.r2")} is ${fmt(b.r2, 2)}.` +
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


// ---------- watchlist data ----------
async function loadWatch() {
  clearTimeout(watchTimer);
  let watchError = "";
  try {
    const r = await fetch("/api/watchlist", { cache: "no-store" }), j = await r.json();
    if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
    WATCH = j.items || [];
  } catch (e) { watchError = e.message; }
  if (watchError) {   // never show "No funds yet" when the list simply failed to load
    const box = $("#wcards");
    if (box) box.innerHTML = `<div class="card glass empty" role="alert"><h2>Couldn't load the watchlist</h2><p>${esc(watchError)}. The terminal running the desk shows the details.</p><p><button class="btn" type="button" id="wretry">Try again</button></p></div>`;
    $("#wretry")?.addEventListener("click", loadWatch);
    return;
  }
  const b = $("#b-watch"); b.hidden = !WATCH.length; b.textContent = WATCH.length;
  if (cur === "watchlist") drawWatch();
  if (WATCH.some((w) => w.status === "pending")) watchTimer = setTimeout(loadWatch, 4000);
}

const COLLAPSED = new Set((() => { try { return JSON.parse(localStorage.getItem("pod-collapsed") || "[]"); } catch { return []; } })());
const saveCollapsed = () => save("collapsed", JSON.stringify([...COLLAPSED]));
const tidy = (t) => (t && t === t.toUpperCase() ? t.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase()) : t);
const ICON_X = '<svg class="i" viewBox="0 0 24 24"><path d="M18 6 6 18M6 6l12 12"/></svg>';
const ICON_CHEV = '<svg class="i chev" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg>';

function fundCard(w, i) {
  const t = esc(w.ticker), shut = COLLAPSED.has(w.ticker);
  const x = `<button class="orb sm" type="button" data-remove="${t}" aria-label="Remove ${t} from the watchlist">${ICON_X}</button>`;
  const fold = w.status === "ready" && !w.unavailable ? `<button class="orb sm fold" type="button" data-fold="${t}" aria-expanded="${!shut}" aria-controls="fb-${t}" aria-label="${shut ? "Expand" : "Collapse"} ${t}">${ICON_CHEV}</button>` : "";
  const cls = tidy(w.class_name);
  const top = `<div class="top3"><div><div class="name">${esc(w.name || w.ticker)}</div><div class="bm">${cls ? `${esc(cls)}, ` : ""}<a href="${esc(w.url || `https://finance.yahoo.com/quote/${w.ticker}`)}">${t} on Yahoo Finance</a></div></div><div class="acts">${fold}${x}</div></div>`;
  if (w.status === "pending") return `<div class="card glass fund${rise(i)}">${top}<span class="shim mt" aria-hidden="true"></span><p class="cap mt">Getting prices from Yahoo Finance and the prospectus from SEC EDGAR. This takes up to a minute.</p></div>`;
  if (w.unavailable) return `<div class="card glass fund${rise(i)}">${top}<p class="cap mt">${un(w.unavailable)}</p></div>`;
  return fundBody(w, i, top, shut);
}

function fundBody(w, i, top, shut) {
  const R = w.returns, bm = w.benchmark || {};
  const stat = (lbl, f) => `<div><small>${lbl}</small><b class="tnum">${fig(f, 1, { signed: true, suffix: "%" })}</b></div>`;
  const bmLine = bm.index_name ? `Tracks ${esc(bm.index_name)}, per its <a href="${esc(bm.filing_url)}">${esc(bm.form)} of ${esc(bm.filing_date)}</a> ${info("watch.benchmark")}`
    : `${esc(firstSentence(bm.error || "Prospectus not checked yet").replace(/\.$/, ""))}${bm.filing_url ? `, <a href="${esc(bm.filing_url)}">open the filing</a>` : ""} ${info("watch.benchmark")}`;
  const close = Array.isArray(w.closest) ? w.closest.map((c) => `<div class="crow"><span>${esc(c.sleeve)} <small>${esc(c.proxy)}</small></span><span class="cbar"><i style="transform:scaleX(${Math.max(0, Math.min(1, c.corr)).toFixed(3)})"></i></span><b class="tnum">${fmt(c.corr, 2)}</b></div>`).join("") : un(w.closest?.unavailable || "not computed");
  const rg = w.regimes || {};
  const reg = rg.rows ? `<table class="tbl mini"><thead><tr><th scope="col">State</th><th scope="col" class="num">Weeks</th><th scope="col" class="num">Return / yr</th><th scope="col" class="num">Vol</th></tr></thead><tbody>${
    rg.rows.map((r) => `<tr><th scope="row">${esc(r.state)}</th><td class="num">${r.weeks}</td>${r.ret === null ? `<td class="num muted" colspan="2">Under ${rg.min_weeks} weeks</td>` : `<td class="num">${fmt(r.ret, 1, true)}%</td><td class="num">${fmt(r.vol, 1)}%</td>`}</tr>`).join("")}</tbody></table><p class="cap">Weeks ${esc(rg.start)} to ${esc(rg.end)}.</p>` : un(rg.unavailable || "not computed");
  const docs = [w.docs_url ? `<a href="${esc(w.docs_url)}">Issuer's fund documents</a>` : "", bm.filing_url ? `<a href="${esc(bm.filing_url)}">Summary prospectus</a>` : "",
    w.sec_url ? `<a href="${esc(w.sec_url)}">All SEC filings</a>` : ""].filter(Boolean);
  const short = (f) => (f && f.value !== null && f.value !== undefined ? `${fmt(f.value, 1, true)}%` : "n/a");
  return `<div class="card glass fund${shut ? " shut" : ""}${rise(i)}">${top}
    <p class="fsum tnum"${shut ? "" : " hidden"}><b>${fig(w.price, 2, { prefix: "$" })}</b><span>1M ${short(R.m1)}</span><span>YTD ${short(R.ytd)}</span><span>1Y ${short(R.y1)}</span></p>
    <div class="fbody" id="fb-${esc(w.ticker)}"${shut ? " hidden" : ""}>
    <div class="big"><b class="tnum">${fig(w.price, 2, { prefix: "$" })}</b><span class="cap">${w.price?.asof ? `close ${esc(w.price.asof)}` : ""} ${info("watch.price")}</span></div>
    <p class="bm">${bmLine}</p>
    <h3 class="sub3">Returns ${info("watch.returns")}</h3>
    <div class="fstats">${stat("1M", R.m1)}${stat("3M", R.m3)}${stat("YTD", R.ytd)}${stat("1Y", R.y1)}${stat("3Y / yr", R.y3)}${stat("5Y / yr", R.y5)}</div>
    <p class="cap">3Y and 5Y are per year ${info("watch.annualised")}</p>
    <h3 class="sub3">Risk</h3>
    <div class="fstats two"><div><small>Volatility, 3Y ${info("watch.vol")}</small><b class="tnum">${fig(w.vol, 1, { suffix: "%" })}</b></div><div><small>Worst drawdown, 5Y ${info("watch.max_dd")}</small><b class="tnum">${fig(w.max_dd, 1, { suffix: "%" })}</b></div></div>
    <h3 class="sub3">Moves most like ${info("watch.closest")}</h3>${close}
    ${versusBlock(w)}
    ${holdingsBlock(w.holdings)}
    <h3 class="sub3">Record by regime ${info("watch.regimes")}</h3>${reg}
    <h3 class="sub3">Documents ${info("watch.docs")}</h3>
    <p class="docs">${docs.length ? docs.join("") : un("No documents link found in the prospectus")}</p>
    <p class="cap mt">Prices from ${esc(w.first_date)}. Checked ${esc(timeOf(w.saved_at))}.</p></div></div>`;
}

function drawWatch() {
  const box = $("#wcards");
  if (!box) return;
  box.innerHTML = WATCH.length ? WATCH.map(fundCard).join("") :
    `<div class="card glass empty"><h2>No funds yet</h2><p>Add a mutual fund or ETF ticker above. The desk fetches its prices and prospectus, then keeps it updated with each refresh.</p></div>`;
  box.querySelectorAll("[data-fold]").forEach((b) => b.addEventListener("click", () => {
    const t = b.dataset.fold, card = b.closest(".fund"), open = b.getAttribute("aria-expanded") !== "true";
    if (open) COLLAPSED.delete(t); else COLLAPSED.add(t);
    saveCollapsed();
    card.classList.toggle("shut", !open);
    card.querySelector(".fbody").hidden = !open;
    card.querySelector(".fsum").hidden = open;
    b.setAttribute("aria-expanded", String(open));
    b.setAttribute("aria-label", `${open ? "Collapse" : "Expand"} ${t}`);
  }));
  const all = $("#wfoldall");
  if (all) {
    const ready = WATCH.filter((w) => w.status === "ready" && !w.unavailable).map((w) => w.ticker);
    all.hidden = !ready.length;
    const allShut = ready.length && ready.every((t) => COLLAPSED.has(t));
    all.textContent = allShut ? "Expand all" : "Collapse all";
    all.onclick = () => { ready.forEach((t) => (allShut ? COLLAPSED.delete(t) : COLLAPSED.add(t))); saveCollapsed(); drawWatch(); };
  }
  box.querySelectorAll("[data-remove]").forEach((b) => b.addEventListener("click", async () => {
    const t = b.dataset.remove;
    COLLAPSED.delete(t); saveCollapsed();
    try {
      await fetch("/api/watchlist", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "remove", ticker: t }) });
      $("#wmsg").textContent = `${t} removed.`;
      $("#wtick").focus();
      loadWatch();
    } catch (err) { $("#wmsg").textContent = `Couldn't reach the desk (${err.message}).`; }
  }));
}

function feeLine(f) {
  if (!f || f.error) return un(f?.error || "Prospectus not read");
  const main = f.net !== null && f.net !== undefined ? `${fmt(f.net, 2)}% a year after waivers (${fmt(f.gross, 2)}% before)` : `${fmt(f.gross, 2)}% a year`;
  return `${main}, from the <a href="${esc(f.url || f.filing_url)}">${esc(f.form)} of ${esc(f.asof || f.filing_date)}</a>`;
}

function versusBlock(w) {
  const v = w.versus || {};
  const fees = `<p class="cap feeln">Expense ratio: ${feeLine(w.fees)} ${info("watch.fees")}</p>`;
  if (v.unavailable) return `<h3 class="sub3">Versus its ETF ${info("watch.excess")}</h3><p class="cap">${esc(v.unavailable)}.</p>${fees}`;
  const pts = (x) => (x === null || x === undefined ? '<span class="muted">n/a</span>' : `${fmt(x, 1, true)} pts`);
  const pc = (x, dp = 0) => (x === null || x === undefined ? '<span class="muted">n/a</span>' : `${fmt(x, dp)}`);
  const gap = v.fee_gap === null || v.fee_gap === undefined ? "" : `<p class="cap">Costs ${fmt(Math.abs(v.fee_gap), 2)} pts a year ${v.fee_gap >= 0 ? "more" : "less"} than ${esc(v.etf)} (${fmt(v.etf_fee, 2)}%).</p>`;
  return `<h3 class="sub3">Versus ${esc(v.etf)}, its closest sleeve ETF ${info("watch.excess")}</h3>
    ${v.close_to_etf ? `<p><span class="chip">Moves almost like ${esc(v.etf)}</span> ${info("watch.close_to_etf")}</p>` : ""}
    <div class="fstats">
      <div><small>1Y vs ETF</small><b class="tnum">${pts(v.excess.y1)}</b></div>
      <div><small>3Y / yr</small><b class="tnum">${pts(v.excess.y3)}</b></div>
      <div><small>5Y / yr</small><b class="tnum">${pts(v.excess.y5)}</b></div>
      <div><small>Tracking error ${info("watch.te")}</small><b class="tnum">${v.te === undefined ? '<span class="muted">n/a</span>' : `${fmt(v.te, 1)}%`}</b></div>
      <div><small>Beta ${info("watch.beta")}</small><b class="tnum">${pc(v.beta, 2)}</b></div>
      <div><small>Up / down capture ${info("watch.capture")}</small><b class="tnum">${pc(v.up_capture)} / ${pc(v.down_capture)}</b></div>
    </div>
    <p class="cap">Three years of weekly and monthly returns to ${esc(v.asof)}, ${esc(v.source)}.</p>${fees}${gap}`;
}

function holdingsBlock(h) {
  if (!h || h.error) return `<h3 class="sub3">Holdings ${info("watch.holdings")}</h3><p class="cap">${un(h?.error || "not read yet")}</p>`;
  const max = Math.max(...h.countries.map((c) => c.pct), 1);
  const bn = (x) => (x >= 1e9 ? `$${fmt(x / 1e9, 1)}B` : `$${fmt(x / 1e6, 0)}M`);
  const f = h.focus || {};
  return `<h3 class="sub3">Holdings ${info("watch.holdings")}</h3>
    <p class="cap">Portfolio as of ${esc(h.report_date)}, from the <a href="${esc(h.filing_url)}">N-PORT filed ${esc(h.filing_date)}</a>.</p>
    <div class="fstats">
      <div><small>Net assets</small><b class="tnum">${h.net_assets ? bn(h.net_assets) : "n/a"}</b></div>
      <div><small>Holdings</small><b class="tnum">${h.n_holdings}</b></div>
      <div><small>Top 10 ${info("watch.top10")}</small><b class="tnum">${fmt(h.top10_pct, 1)}%</b></div>
      <div><small>China + Hong Kong</small><b class="tnum">${fmt((f.CN || 0) + (f.HK || 0), 1)}%</b></div>
      <div><small>Taiwan</small><b class="tnum">${fmt(f.TW || 0, 1)}%</b></div>
      <div><small>In US dollars</small><b class="tnum">${fmt(h.usd_pct, 1)}%</b></div>
    </div>
    <div class="cbars">${h.countries.slice(0, 6).map((c) => `<div class="crow"><span>${esc(c.name)}</span><span class="cbar"><i style="transform:scaleX(${Math.max(0, Math.min(1, c.pct / max)).toFixed(3)})"></i></span><b class="tnum">${fmt(c.pct, 1)}%</b></div>`).join("")}</div>
    <p class="cap">${Object.entries(h.assets || {}).map(([k, v]) => `${esc(k)} ${fmt(v, 1)}%`).join(", ")}.</p>`;
}

// ---------- router ----------
function chrome(s) {
  const r = s.regime;
  $("#regime-pill-text").textContent = r.label ? `${r.label}, ${r.prob >= 0.995 ? ">99" : Math.round(r.prob * 100)}%` : "Unavailable";
  $("#asof").textContent = `Data to ${s.asof || "n/a"}`;
  const bad = s.sources.filter((x) => x.failed).length, b = $("#b-sources");
  b.hidden = !bad; b.textContent = bad;
  const banner = $("#banner");
  const keyIssue = s.sources.find((x) => x.fix && /\.env/.test(x.fix));
  banner.hidden = !keyIssue;
  banner.innerHTML = keyIssue ? `<b>${esc(keyIssue.name)} isn't connected.</b> ${esc(keyIssue.fix)} <a href="#sources">See sources</a>` : "";
}

function go(p, animate = true) {
  if (!PAGES[p]) p = "overview";
  if (!SNAP && !["watchlist", "guide"].includes(p)) return;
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
    loadWatch();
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

// ---------- links to other sites open in a new tab, so the desk stays where you left it ----------
function externalLinks(root) {
  root.querySelectorAll?.('a[href^="http"]:not([target])').forEach((a) => {
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.insertAdjacentHTML("beforeend", '<span class="visually-hidden"> (opens in a new tab)</span>');
  });
}
new MutationObserver((list) => list.forEach((m) => m.addedNodes.forEach((n) => n.nodeType === 1 && externalLinks(n.matches?.("a") ? n.parentNode : n))))
  .observe(document.body, { childList: true, subtree: true });

// ---------- boot ----------
(async function main() {
  externalLinks(document);
  drawAscii();
  initInfoIcons();
  initHover($("#hover-tip"));
  try { GLOSS = await (await fetch("/static/glossary.json")).json(); setGlossary(GLOSS); } catch { /* icons stay empty; figures still render */ }
  loadWatch();
  fillSlots();
  await load();
  try {
    const st = await (await fetch("/api/status", { cache: "no-store" })).json();
    if (st.running) pollStatus();
  } catch { /* load() already showed the connection problem */ }
})();
