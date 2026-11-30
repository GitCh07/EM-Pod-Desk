# Accessibility audit (Phase 1)

Standard: WCAG 2.1 AA. Date: 2026-11-30. Checked against the page drawn from a test snapshot in headless Chrome.

| Check | How | Result |
|---|---|---|
| Automated scan | axe-core 4 (wcag2a, wcag2aa, wcag21aa, best-practice), every palette in light and dark, both tabs, Unavailable panel open | 0 violations in all 12 runs |
| Text and mark contrast | `python scripts/palettes.py` computes every pairing in both modes: body 7:1 or more, labels 4.5:1, accent marks, focus ring, diverging poles and control edges 3:1, ink on the strongest heat cell 4.5:1, footer text over a texture line 4.5:1 | all pass (the script exits non-zero and refuses to write theme.css if any fails) |
| Chart colours | `/dataviz` validator on each diverging pair (pos, neg) per palette and mode | all pass; polarity is also carried by the signed number beside every bar, so colour is never the only signal |
| Keyboard | tests/ui/test_render.py: every control reachable by Tab with a visible outline; tabs use roving tabindex with Left and Right arrows; info icons open on focus and close on Escape | pass |
| Info icons | focusable `<button type="button">` with `aria-label="About <metric>"`, tooltip `role="tooltip"` linked by `aria-describedby`; 44px hit area around a 20px glyph | pass |
| Touch targets | controls 44px on coarse pointers | pass |
| Motion | animations off by default, one toggle, `prefers-reduced-motion` honoured | pass |
| Reflow | 390px wide: tables scroll sideways with the sleeve column pinned; regime lanes scroll | pass (sloplint F25 noted; the first column is pinned, which is its stated fix) |

Known limits:

- **Sparkline values by pointer only.** Hovering a sparkline gives a value at each point; a keyboard or screen-reader user gets the first and last values from its label, not every point. The full histories are not yet available as a table (a Phase 5 XLSX export covers this).
- **Regime lanes by pointer only.** Each run's dates show on hover; the same information is in the Regime states table and the "In this state since" fact.
- **Not yet tested with a screen reader.** No VoiceOver or NVDA pass has been made: the names and roles above were checked in the DOM, not by listening.
