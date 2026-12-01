import json
import re
from pathlib import Path

STATIC = Path(__file__).parent.parent.parent / "static"
HTML = (STATIC / "index.html").read_text()
CSS = (STATIC / "app.css").read_text()
JS = "\n".join(p.read_text() for p in [STATIC / "app.js", *sorted((STATIC / "components").glob("*.js"))])
GLOSSARY = json.loads((STATIC / "glossary.json").read_text())


def test_nav_pages():
    pages = re.findall(r'class="nav"[^>]*data-p="(\w+)"', HTML)
    assert pages == ["overview", "drivers", "regime", "watchlist", "sources", "guide"]


def test_every_info_icon_has_glossary_entry():
    ids = set(re.findall(r'data-glossary="([\w.]+)"', HTML)) | set(re.findall(r"""info\(\s*["'`]([\w.]+)["'`]""", JS))
    assert ids, "no info icons found"
    assert not sorted(i for i in ids - set(GLOSSARY) if "${" not in i)


def test_driver_glossary_ids_exist():
    assert {k for k in GLOSSARY if k.startswith("driver.")} >= {"driver.z", "driver.vote", "driver.z_source"}


def test_info_icon_is_button_with_aria():
    src = (STATIC / "components" / "infoicon.js").read_text()
    assert 'type="button"' in src and "aria-label" in src and "aria-describedby" in src
    assert "Escape" in src and "focus" in src and "pointerdown" in src


def test_ascii_field_is_decorative():
    assert re.search(r'<pre[^>]*id="ascii"[^>]*aria-hidden="true"', HTML) or re.search(r'<pre[^>]*aria-hidden="true"[^>]*id="ascii"', HTML)


def test_footer_line_present():
    assert "Educational. For understanding and monitoring, not advice." in HTML


def test_animation_default_off():
    assert re.search(r'<html[^>]*data-motion="off"', HTML)


def test_no_literal_colours_outside_skin_blocks():
    body = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    body = re.sub(r":root(\[data-skin=\w+\])?\s*\{[^{}]*\}", "", body)
    body = re.sub(r"mask[^;]*;", "", body)   # masks work by alpha, so #000 there is not a colour
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", body)


def test_no_transition_all_or_layout_animation():
    assert not re.search(r"transition:\s*all", CSS)
    for kf in re.findall(r"@keyframes[^{]+\{(.*?)\}\s*\}", CSS, re.S):
        assert not re.search(r"\b(width|height|top|left)\s*:", kf)


def test_reduced_motion_honoured():
    assert "prefers-reduced-motion" in CSS and "prefers-reduced-motion" in JS


def test_no_advice_words_in_page():
    text = re.sub(r"<[^>]+>", " ", HTML) + " " + " ".join(re.findall(r"`([^`]*)`", JS)) + " " + " ".join(re.findall(r'"([^"]*)"', JS))
    assert not re.search(r"\b(buy|sell|overweight|underweight|recommend)\b", text, re.I)
