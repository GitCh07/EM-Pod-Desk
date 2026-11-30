import json
import re
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).parent.parent.parent / "static"
HTML = (STATIC / "index.html").read_text()
CSS = (STATIC / "app.css").read_text()
JS = "\n".join(p.read_text() for p in [STATIC / "app.js", *sorted((STATIC / "components").glob("*.js"))])
GLOSSARY = json.loads((STATIC / "glossary.json").read_text())


class Tabs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tabs, self._in = [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._in = a.get("role") == "tab"

    def handle_data(self, data):
        if self._in and data.strip():
            self.tabs.append(data.strip())
            self._in = False


def test_tabs_title_case():
    p = Tabs()
    p.feed(HTML)
    assert p.tabs == ["Overview", "Drivers"]
    assert all(w[0].isupper() for t in p.tabs for w in t.split())


def test_every_info_icon_has_glossary_entry():
    ids = set(re.findall(r'data-glossary="([\w.]+)"', HTML)) | set(re.findall(r"""info\(\s*["']([\w.]+)["']""", JS))
    assert ids, "no info icons found"
    assert not sorted(ids - set(GLOSSARY))


def test_info_icon_is_button_with_aria():
    src = (STATIC / "components" / "infoicon.js").read_text()
    assert 'type="button"' in src and "aria-label" in src and "aria-describedby" in src
    assert "Escape" in src and "focus" in src and "pointerdown" in src


def test_no_texture_behind_data():
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
        if "--color-texture" in body or "texture" in sel and "background" in body:
            assert ".page-texture" in sel, sel.strip()   # the fixed page layer only, never a panel, table or chart


def test_footer_line_present():
    assert "Educational. For understanding and monitoring, not advice." in HTML


def test_animation_default_off():
    assert re.search(r'<html[^>]*data-motion="off"', HTML)


def test_hallmark_stamp_first_line():
    first = next(l for l in CSS.splitlines() if l.strip())
    assert first.startswith("/* Hallmark")


def test_no_literal_colours_in_app_css():
    body = CSS.split("*/", 2)[-1]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", body)


def test_no_transition_all_or_layout_animation():
    assert "transition: all" not in CSS and "transition:all" not in CSS
    for kf in re.findall(r"@keyframes[^{]+\{(.*?)\}\s*\}", CSS, re.S):
        assert not re.search(r"\b(width|height|top|left)\s*:", kf)


def test_no_advice_words_in_page():
    text = re.sub(r"<[^>]+>", " ", HTML) + " " + " ".join(re.findall(r"`([^`]*)`", JS)) + " " + " ".join(re.findall(r'"([^"]*)"', JS))
    assert not re.search(r"\b(buy|sell|overweight|underweight|recommend)\b", text, re.I)
