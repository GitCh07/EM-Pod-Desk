"""The desk's finance palettes, defined once in OKLCH. `python scripts/palettes.py` checks every contrast pairing
(WCAG 2 ratio) in both modes and writes static/theme.css. Edit here, never in theme.css."""
import math
import sys
from pathlib import Path

P = {
 "ledger": {"name": "Ledger", "light": dict(
    paper=(95.5, .012, 160), panel=(98.6, .005, 160), paper2=(93.2, .013, 160), paper3=(90.5, .015, 160),
    ink=(21, .03, 160), ink2=(34, .025, 160), muted=(46, .02, 160), rule=(86, .014, 160),
    accent=(45, .105, 158), accent_ink=(98.5, .008, 160), focus=(50, .11, 158), pos=(50, .13, 252), neg=(55, .15, 42), tex=(46, .06, 160)),
  "dark": dict(
    paper=(16, .012, 160), panel=(20, .014, 160), paper2=(24, .015, 160), paper3=(28, .016, 160),
    ink=(93, .012, 160), ink2=(83, .013, 160), muted=(71, .015, 160), rule=(33, .016, 160),
    accent=(74, .12, 158), accent_ink=(17, .02, 160), focus=(77, .14, 158), pos=(66, .12, 248), neg=(66, .14, 42), tex=(74, .08, 160))},
 "terminal": {"name": "Terminal", "light": dict(
    paper=(95, .01, 75), panel=(98.6, .005, 75), paper2=(92.8, .012, 75), paper3=(90, .014, 75),
    ink=(20, .015, 72), ink2=(34, .015, 72), muted=(46, .015, 72), rule=(86, .012, 75),
    accent=(50, .105, 68), accent_ink=(98.5, .008, 75), focus=(53, .11, 68), pos=(48, .1, 238), neg=(52, .17, 22), tex=(50, .05, 70)),
  "dark": dict(
    paper=(15.5, .008, 70), panel=(19.5, .01, 70), paper2=(23.5, .011, 70), paper3=(27.5, .012, 70),
    ink=(92, .018, 72), ink2=(83, .018, 72), muted=(71, .016, 72), rule=(32, .012, 70),
    accent=(80, .15, 68), accent_ink=(18, .02, 70), focus=(82, .13, 68), pos=(66, .11, 232), neg=(65, .16, 22), tex=(80, .1, 68))},
 "treasury": {"name": "Treasury", "light": dict(
    paper=(95.5, .009, 255), panel=(98.7, .004, 255), paper2=(93, .011, 255), paper3=(90.3, .013, 255),
    ink=(22, .055, 262), ink2=(35, .045, 262), muted=(47, .03, 262), rule=(86.5, .012, 255),
    accent=(48, .09, 80), accent_ink=(98.6, .006, 255), focus=(50, .1, 80), pos=(47, .14, 262), neg=(55, .16, 35), tex=(47, .06, 262)),
  "dark": dict(
    paper=(17, .03, 262), panel=(21, .033, 262), paper2=(25, .034, 262), paper3=(29, .035, 262),
    ink=(93, .012, 262), ink2=(84, .016, 262), muted=(72, .022, 262), rule=(34, .03, 262),
    accent=(80, .12, 85), accent_ink=(19, .035, 262), focus=(83, .13, 85), pos=(66, .12, 250), neg=(66, .15, 35), tex=(80, .08, 85))},
}

# Heatmap cells mix a pole into the panel at most this much, so ink text stays readable on them.
HEAT_MAX = 0.42
TEXTURE_OPACITY = {"light": 0.16, "dark": 0.12}   # must match .page-texture in app.css
DEFAULT = "terminal"


def oklch_to_rgb(L, C, h):
    L /= 100
    a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    lin = (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
           -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
           -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)
    gam = lambda x: 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
    rgb = [gam(x) for x in lin]
    return rgb, all(-0.002 <= x <= 1.002 for x in rgb)


def hexof(t):
    rgb, _ = oklch_to_rgb(*t)
    return "#" + "".join(f"{round(min(1, max(0, x)) * 255):02x}" for x in rgb)


def lum(t):
    rgb, _ = oklch_to_rgb(*t)
    lin = [((min(1, max(0, c)) + 0.055) / 1.055) ** 2.4 if c > 0.04045 else min(1, max(0, c)) / 12.92 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a, b):
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def mix(a, b, t):  # linear in OKLab is close enough for a contrast check of color-mix(in oklab)
    def lab(x):
        return x[0], x[1] * math.cos(math.radians(x[2])), x[1] * math.sin(math.radians(x[2]))
    A, B = lab(a), lab(b)
    L, aa, bb = (A[i] * t + B[i] * (1 - t) for i in range(3))
    return (L, math.hypot(aa, bb), math.degrees(math.atan2(bb, aa)) % 360)


CHECKS = [  # (fg, bg, minimum, what)
    ("ink", "panel", 7, "body text"), ("ink", "paper", 7, "body text on page"), ("ink", "paper2", 4.5, "text in wells"),
    ("ink2", "panel", 4.5, "secondary text"), ("muted", "panel", 4.5, "labels"), ("muted", "paper", 4.5, "labels on page"),
    ("muted", "paper2", 4.5, "labels in wells"), ("accent", "panel", 3, "accent marks"), ("accent_ink", "accent", 4.5, "button text"),
    ("focus", "panel", 3, "focus ring"), ("focus", "paper", 3, "focus ring on page"), ("pos", "panel", 3, "positive marks"),
    ("neg", "panel", 3, "negative marks"),
]


def check():
    fails = []
    for slug, p in P.items():
        for mode in ("light", "dark"):
            t = p[mode]
            for k, v in t.items():
                if not oklch_to_rgb(*v)[1]:
                    fails.append(f"{slug}/{mode}: {k} out of sRGB gamut")
            for fg, bg, mn, what in CHECKS:
                r = ratio(t[fg], t[bg])
                if r < mn:
                    fails.append(f"{slug}/{mode}: {fg} on {bg} {r:.2f} < {mn} ({what})")
            # Text that sits on the page (footer, status line) over a contour line of the texture layer.
            line = mix(t["tex"], t["paper"], TEXTURE_OPACITY[mode])
            for fg in ("ink2", "muted"):
                r = ratio(t[fg], line)
                if r < 4.5:
                    fails.append(f"{slug}/{mode}: {fg} over texture line {r:.2f} < 4.5")
            for pole in ("pos", "neg"):
                r = ratio(t["ink"], mix(t[pole], t["panel"], HEAT_MAX))
                if r < 4.5:
                    fails.append(f"{slug}/{mode}: ink on strongest {pole} heat cell {r:.2f} < 4.5")
    return fails


def css():
    out = ["/* Generated by scripts/palettes.py. Edit palettes there, then rerun; never edit this file by hand. */"]
    keys = {"paper": "paper", "panel": "panel", "paper2": "paper-2", "paper3": "paper-3", "ink": "ink", "ink2": "ink-2",
            "muted": "muted", "rule": "rule", "accent": "accent", "accent_ink": "accent-ink", "focus": "focus",
            "pos": "pos", "neg": "neg", "tex": "texture"}

    def block(t):
        return "\n".join(f"  --color-{keys[k]}: oklch({v[0]}% {v[1]} {v[2]});" for k, v in t.items())

    d = P[DEFAULT]
    out.append(f":root {{\n  color-scheme: light;\n  --heat-max: {int(HEAT_MAX * 100)}%;\n{block(d['light'])}\n}}")
    out.append(f"@media (prefers-color-scheme: dark) {{\n  :root:not([data-mode]) {{\n  color-scheme: dark;\n{block(d['dark'])}\n  }}\n}}")
    for slug, p in P.items():
        out.append(f':root[data-palette="{slug}"]:not([data-mode="dark"]) {{\n  color-scheme: light;\n{block(p["light"])}\n}}')
        out.append(f'@media (prefers-color-scheme: dark) {{\n  :root[data-palette="{slug}"]:not([data-mode]) {{\n  color-scheme: dark;\n{block(p["dark"])}\n  }}\n}}')
        out.append(f':root[data-palette="{slug}"][data-mode="dark"] {{\n  color-scheme: dark;\n{block(p["dark"])}\n}}')
    out.append(f':root[data-mode="dark"]:not([data-palette]) {{\n  color-scheme: dark;\n{block(d["dark"])}\n}}')
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    f = check()
    for slug, p in P.items():
        for mode in ("light", "dark"):
            t = p[mode]
            print(f"{slug:9} {mode:5} ink/panel {ratio(t['ink'], t['panel']):5.2f}  muted/paper2 {ratio(t['muted'], t['paper2']):4.2f}  "
                  f"accent/panel {ratio(t['accent'], t['panel']):4.2f}  btn {ratio(t['accent_ink'], t['accent']):4.2f}  "
                  f"pos {ratio(t['pos'], t['panel']):4.2f} neg {ratio(t['neg'], t['panel']):4.2f}  pos,neg = {hexof(t['pos'])},{hexof(t['neg'])}  surface {hexof(t['panel'])}")
    print("\n".join(f) or "all pairings pass")
    if not f and "--write" in sys.argv:
        (Path(__file__).parent.parent / "static" / "theme.css").write_text(css())
        print("wrote static/theme.css")
    sys.exit(1 if f else 0)
