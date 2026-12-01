// Info icons: a focusable button whose tooltip is the glossary entry for one metric.
// Opens on hover, keyboard focus and tap; closes on Escape, blur, pointer leave or a tap elsewhere.
let GLOSSARY = {};
let n = 0;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const ICON = '<svg viewBox="0 0 16 16" aria-hidden="true" focusable="false"><circle cx="8" cy="8" r="6.6"/><path d="M8 7.2v4"/><path d="M8 4.9v.1"/></svg>';

export function setGlossary(g) { GLOSSARY = g || {}; }

// info("sleeve.score", "2026-11-27") -> HTML for the button and its tooltip. asof fills the source line's date.
export function info(id, asof) {
  const g = GLOSSARY[id];
  if (!g) return "";
  const tid = `tip-${++n}`;
  const body = [g.what, g.how, g.read].filter(Boolean).map(esc).join(" ");
  const src = esc(g.source) + (asof ? `, as of ${esc(asof)}` : "");
  return `<span class="info-wrap"><button type="button" class="info" aria-label="About ${esc(g.title)}" aria-describedby="${tid}" aria-expanded="false" data-g="${esc(id)}">${ICON}</button>` +
    `<span role="tooltip" id="${tid}" class="tip" hidden><strong>${esc(g.title)}</strong>${body}<span class="src">Source: ${src}</span></span></span>`;
}

function tipOf(btn) { return document.getElementById(btn.getAttribute("aria-describedby")); }

// The tip moves to <body> while open and sits in fixed position beside its button, so no card, glass
// layer or stacking context can cover or clip it. It goes back to its button when it closes.
function place(btn, tip) {
  const r = btn.getBoundingClientRect(), gap = 8, pad = 12;
  tip.style.left = "0px"; tip.style.top = "0px";
  const t = tip.getBoundingClientRect();
  let left = Math.min(Math.max(pad, r.left - 8), window.innerWidth - t.width - pad);
  let top = r.bottom + gap;
  if (top + t.height > window.innerHeight - pad && r.top - gap - t.height > pad) top = r.top - gap - t.height;
  tip.style.left = `${Math.round(left)}px`;
  tip.style.top = `${Math.round(top)}px`;
}

function open(btn) {
  const tip = tipOf(btn);
  if (!tip) return;
  closeAll(btn);
  if (!tip._home) tip._home = tip.parentNode;
  document.body.appendChild(tip);
  tip.hidden = false;
  btn.setAttribute("aria-expanded", "true");
  place(btn, tip);
}

function close(btn) {
  const tip = tipOf(btn);
  if (tip) {
    tip.hidden = true;
    if (tip._home && tip._home.isConnected) tip._home.appendChild(tip); else if (tip.parentNode === document.body) tip.remove();
  }
  btn.setAttribute("aria-expanded", "false");
}

function closeAll(except) {
  document.querySelectorAll('button.info[aria-expanded="true"]').forEach((b) => b !== except && close(b));
  // a page re-render can drop an open button; its tip must not stay behind on <body>
  document.querySelectorAll("body > .tip").forEach((t) => { if (!except || t.id !== except.getAttribute("aria-describedby")) t.remove(); });
}

let hoverTimer;
export function initInfoIcons() {
  document.addEventListener("focusin", (e) => { const b = e.target.closest?.("button.info"); if (b) open(b); });
  document.addEventListener("focusout", (e) => { const b = e.target.closest?.("button.info"); if (b) close(b); });
  document.addEventListener("pointerover", (e) => {
    const b = e.target.closest?.("button.info");
    if (b && e.pointerType === "mouse") { clearTimeout(hoverTimer); hoverTimer = setTimeout(() => open(b), 250); }
  });
  document.addEventListener("pointerout", (e) => {
    const b = e.target.closest?.("button.info");
    if (b && e.pointerType === "mouse" && document.activeElement !== b) { clearTimeout(hoverTimer); close(b); }
  });
  document.addEventListener("pointerdown", (e) => {
    const b = e.target.closest?.("button.info");
    if (b && e.pointerType !== "mouse") { e.preventDefault(); b.getAttribute("aria-expanded") === "true" ? close(b) : open(b); return; }
    if (!e.target.closest?.(".info-wrap")) closeAll();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeAll(); });
  // follow the button when the page scrolls (focusing by keyboard scrolls too), rather than closing
  const follow = () => document.querySelectorAll('button.info[aria-expanded="true"]').forEach((b) => {
    const t = tipOf(b);
    if (b.isConnected && t) place(b, t); else closeAll();
  });
  addEventListener("scroll", follow, { passive: true, capture: true });
  addEventListener("resize", follow);
}

// Fill every <span class="info-slot" data-glossary="..."> in the static page.
export function fillSlots(root = document) {
  root.querySelectorAll(".info-slot[data-glossary]").forEach((s) => { if (!s.firstChild) s.innerHTML = info(s.dataset.glossary); });
}
