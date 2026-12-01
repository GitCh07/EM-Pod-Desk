// Small inline-SVG and HTML marks written for this desk's data (dataviz method: one accent series,
// a diverging pair for polarity, text in text inks, hover tooltips on every mark).
const MINUS = "−";
export const fmt = (v, dp = 2, signed = false) => {
  if (v === null || v === undefined || Number.isNaN(v)) return "";
  const s = Math.abs(v).toFixed(dp);
  if (v < 0 && Number(s) !== 0) return MINUS + s;
  return (signed && v > 0 && Number(s) !== 0 ? "+" : "") + s;
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// Sparkline: points [[isoDate, value], ...]; zero line when the series crosses zero. Hover shows date and value.
export function spark(points, { w = 240, h = 44, dp = 2, unit = "", label = "", band = null, cls = "" } = {}) {
  const pts = (points || []).filter((p) => p[1] !== null && Number.isFinite(p[1]));
  if (pts.length < 2) return `<span class="muted">Not enough history</span>`;
  const ys = pts.map((p) => p[1]);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (band) { lo = Math.min(lo, band[0] - 0.5); hi = Math.max(hi, band[1] + 0.5); }
  if (hi === lo) { hi += 1; lo -= 1; }
  const x = (i) => (i / (pts.length - 1)) * w, y = (v) => h - 2 - ((v - lo) / (hi - lo)) * (h - 4);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join("");
  const zero = lo < 0 && hi > 0 ? `<line class="zero" x1="0" x2="${w}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/>` : "";
  const shade = band ? `<rect class="band" x="0" y="${y(band[1]).toFixed(1)}" width="${w}" height="${(y(band[0]) - y(band[1])).toFixed(1)}"/>` : "";
  const first = pts[0], last = pts[pts.length - 1];
  const aria = `${label} from ${first[0]} to ${last[0]}: ${fmt(first[1], dp)}${unit} to ${fmt(last[1], dp)}${unit}`;
  return `<svg class="spark${cls ? ` ${cls}` : ""}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="${esc(aria)}" data-points='${esc(JSON.stringify(pts))}' data-dp="${dp}" data-unit="${esc(unit)}">` +
    `${shade}${zero}<path d="${d}" pathLength="1" class="an-draw"/><rect class="hit" x="0" y="0" width="${w}" height="${h}"/></svg>`;
}

// One row of a diverging bar list: label, a bar growing out of the zero line, and the signed value.
// Colour shows polarity; the signed number beside it carries the value, so colour is never the only signal.
export function barRow(label, v, max, i = 0, tip = "") {
  const pct = Math.min(1, Math.abs(v) / (max || 1)) * 50, cls = v >= 0 ? "pos" : "neg";
  const style = v >= 0 ? `left:50%;width:${pct}%` : `left:${50 - pct}%;width:${pct}%`;
  return `<div class="barrow"><span>${esc(label)}</span><span class="track" data-tip="${esc(tip || `${label}: ${fmt(v, 3, true)}`)}">` +
    `<i class="${cls} an-gx" style="${style};animation-delay:${Math.min(i, 30) * 40}ms"></i></span><span class="v">${fmt(v, 2, true)}</span></div>`;
}

// Percentile meter 0..100 with a tick at the value.
export function meter(p) {
  if (p === null || p === undefined) return "";
  return `<span class="meter" aria-hidden="true"><i style="left:${Math.max(0, Math.min(100, p))}%"></i></span>`;
}

// Regime lanes: one row per state, a mark in the row for every week the model put the market in that state.
// Identity is the row, not a colour, so four states need no categorical palette.
export function lanes(path, states) {
  if (!path?.length || !states?.length) return "";
  const n = path.length, pct = (i) => ((i / n) * 100).toFixed(2);
  const rows = states.map((s) => {
    const runs = [];
    let start = null;
    path.forEach((p, i) => {
      const on = p[1] === s.id;
      if (on && start === null) start = i;
      if (start !== null && (!on || i === n - 1)) {
        const end = on ? i + 1 : i;
        runs.push(`<i class="run an-gx" style="left:${pct(start)}%;width:${Math.max(((end - start) / n) * 100, 0.3).toFixed(2)}%" data-tip="${esc(`${s.label}: ${path[start][0]} to ${path[end - 1][0]}, ${end - start} wk`)}"></i>`);
        start = null;
      }
    });
    return `<div class="lane"><span class="lname">${esc(s.label)}</span><span class="ltrack">${runs.join("")}</span></div>`;
  });
  const years = [];
  path.forEach((p, i) => { if (i && p[0].slice(0, 4) !== path[i - 1][0].slice(0, 4)) years.push(`<span class="yr" style="left:${pct(i)}%">${p[0].slice(0, 4)}</span>`); });
  const label = `Weekly regime path from ${path[0][0]} to ${path[n - 1][0]}, one row per state`;
  return `<div class="lanegrid" role="img" aria-label="${esc(label)}">${rows.join("")}<div class="lane axis"><span></span><span class="ltrack">${years.join("")}</span></div></div>`;
}

// Hover: sparkline crosshair value and lane-run tooltips share one floating tip.
export function initHover(tipEl) {
  const show = (html, ev) => { tipEl.innerHTML = html; tipEl.hidden = false; tipEl.style.left = `${ev.clientX + 12}px`; tipEl.style.top = `${ev.clientY + 12}px`; };
  document.addEventListener("pointermove", (ev) => {
    const svg = ev.target.closest?.("svg.spark");
    if (svg) {
      const pts = JSON.parse(svg.dataset.points), r = svg.getBoundingClientRect();
      const i = Math.round(((ev.clientX - r.left) / r.width) * (pts.length - 1));
      const p = pts[Math.max(0, Math.min(pts.length - 1, i))];
      return show(`${esc(p[0])}: ${fmt(p[1], +svg.dataset.dp)}${esc(svg.dataset.unit)}`, ev);
    }
    const run = ev.target.closest?.("[data-tip]");
    if (run) return show(esc(run.dataset.tip), ev);
    tipEl.hidden = true;
  });
}
