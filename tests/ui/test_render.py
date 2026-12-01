"""Real-browser check: loads the page against a snapshot built from the fake provider, switches pages, opens
an info icon by keyboard, and fails on any console error. Skips when Playwright or Chrome is missing."""
import json
import shutil
import threading
import pytest

pw = pytest.importorskip("playwright.sync_api")
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
pytestmark = pytest.mark.skipif(not CHROME, reason="no Chrome on this machine")


class R:
    def trigger(self):
        return "started"

    def status(self):
        return {"running": False, "last_built": None, "started_at": None, "last_error": None}


@pytest.fixture(scope="module")
def page(built):
    from pod_desk import server
    from pod_desk.watchlist import Watchlist
    from tests.fake import FakeProvider
    cfg, store = built[0], built[1]
    srv = server.make_server(cfg, R(), 0, watch=Watchlist(cfg, FakeProvider(), store))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/")
        pg.wait_for_selector(".sleeve")
        yield pg, errors
        b.close()
    srv.shutdown()


def test_overview_renders_without_errors(page):
    pg, errors = page
    assert pg.locator(".sleeve").count() == 12
    assert pg.locator("#regime-pill-text").inner_text().strip()
    assert pg.locator("pre#ascii").inner_text().strip()
    assert not errors, errors


def test_every_page_renders(page):
    pg, errors = page
    for p, sel in [("drivers", "#beta-table tbody tr"), ("regime", ".lane"), ("watchlist", "#wform"), ("sources", ".srccard"), ("guide", ".gl"), ("overview", ".sleeve")]:
        pg.click(f'a.nav[data-p="{p}"]')
        pg.wait_for_selector(sel)
        assert pg.get_attribute(f'a.nav[data-p="{p}"]', "aria-current") == "page"
    pg.click('a.nav[data-p="drivers"]')
    pg.wait_for_selector(".drow")
    assert pg.locator(".drow").count() >= 19
    pg.select_option("#sleeve-pick", "japan")
    assert "sleeve=japan" in pg.url
    pg.select_option("#beta-metric", "full")
    assert pg.locator("#contrib .barrow").count() >= 1
    pg.click('a.nav[data-p="overview"]')
    assert not errors, errors


def test_info_icon_keyboard(page):
    pg, _ = page
    btn = pg.locator("#view .sleeve .pctrow button.info").nth(5)
    btn.focus()
    tip_id = btn.get_attribute("aria-describedby")
    assert tip_id and pg.locator(f"#{tip_id}").is_visible()
    # nothing covers the open tip: the topmost element at its centre is the tip itself
    assert pg.evaluate(f"""() => {{ const t = document.getElementById('{tip_id}'), r = t.getBoundingClientRect();
        const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return t.parentNode === document.body && t.contains(hit) && r.right <= innerWidth && r.left >= 0; }}""")
    pg.keyboard.press("Escape")
    assert not pg.locator(f"#{tip_id}").is_visible()


def test_skin_and_motion_switch(page):
    pg, errors = page
    pg.click("#skinbtn")
    pg.click('#skinlist .skin[data-skin="ledger"]')
    assert pg.evaluate("document.documentElement.dataset.skin") == "ledger"
    pg.click('#skinlist .skin[data-skin="terminal"]')
    assert pg.evaluate("document.documentElement.dataset.skin || 'terminal'") == "terminal"
    pg.keyboard.press("Escape")
    pg.click("#motion")
    assert pg.get_attribute("#motion", "aria-pressed") == "true"
    pg.click("#motion")
    assert pg.get_attribute("#motion", "aria-pressed") == "false"
    assert not errors, errors


def test_every_control_reachable_by_tab_with_visible_focus(page):
    pg, _ = page
    pg.goto(pg.url.split("#")[0])
    pg.wait_for_selector(".sleeve")
    seen = []
    for _ in range(30):
        pg.keyboard.press("Tab")
        seen.append(pg.evaluate("""() => { const a = document.activeElement; const cs = getComputedStyle(a);
            return {id: a.id, tag: a.tagName, outline: cs.outlineStyle, p: a.dataset ? a.dataset.p || '' : ''}; }"""))
    ids = {e["id"] for e in seen} | {e["p"] for e in seen}
    assert {"skinbtn", "motion", "refresh", "overview", "drivers"} <= ids
    assert all(e["outline"] != "none" for e in seen if e["tag"] in ("BUTTON", "SELECT", "A"))


def test_watchlist_add_and_remove(page):
    pg, errors = page
    pg.click('a.nav[data-p="watchlist"]')
    pg.fill("#wtick", "eem")
    pg.click("#wform button[type=submit]")
    pg.wait_for_selector(".fund .fstats", timeout=30000)
    assert "EEM" in pg.locator(".fund").first.inner_text()
    assert pg.locator("#b-watch").inner_text() == "1"
    card = pg.locator(".fund").first
    assert "Test EEM Fund" in card.inner_text() and "Class I Shares" in card.inner_text()
    assert card.locator(".docs a").count() == 3
    txt = card.inner_text()
    assert "Holdings" in txt and "China" in txt and "Expense ratio: 0.85% a year after waivers (0.95% before)" in txt
    card.locator("[data-fold]").click()
    assert card.locator(".fbody").is_hidden() and card.locator(".fsum").is_visible()
    pg.reload()
    pg.wait_for_selector(".fund .fsum")
    assert pg.locator(".fund .fbody").first.is_hidden()   # remembered after a reload
    pg.locator("[data-fold]").first.click()
    assert pg.locator(".fund .fbody").first.is_visible()
    pg.fill("#wtick", "<x>")
    pg.click("#wform button[type=submit]")
    pg.wait_for_function("document.querySelector('#wmsg').textContent.includes('Yahoo Finance shows it')")
    errors[:] = [e for e in errors if "status of 400" not in e]   # the rejected ticker's 400 is the expected answer
    pg.click('[data-remove="EEM"]')
    pg.wait_for_selector(".empty")
    assert not errors, errors


def test_guide_search(page):
    pg, errors = page
    pg.click('a.nav[data-p="guide"]')
    pg.fill("#glq", "drawdown")
    visible = pg.locator(".gl:not([hidden])")
    assert visible.count() >= 1 and "drawdown" in visible.first.inner_text().lower()
    pg.fill("#glq", "zzzz")
    assert pg.locator("#glnone").is_visible()
    assert not errors, errors


def test_external_links_open_in_new_tab(page):
    pg, errors = page
    pg.click('a.nav[data-p="overview"]')
    pg.wait_for_selector(".sleeve")
    bad = pg.evaluate("""() => [...document.querySelectorAll('a[href^="http"]')]
        .filter((a) => a.target !== '_blank' || !a.rel.includes('noopener')).map((a) => a.href)""")
    assert pg.locator('a[href^="http"]').count() > 0 and bad == []
    assert pg.evaluate("[...document.querySelectorAll('a.nav')].every((a) => !a.target)")   # the desk's own pages stay in this tab
    assert not errors, errors


def test_driver_history_and_changes(page):
    pg, errors = page
    pg.click('a.nav[data-p="drivers"]')
    pg.wait_for_selector("[data-hist]")
    b = pg.locator("[data-hist]").first
    b.click()
    assert b.get_attribute("aria-expanded") == "true"
    box = pg.locator(".dhist").first
    assert box.is_visible() and box.locator("svg.spark.big").count() == 2 and box.locator("rect.band").count() == 1
    b.click()
    assert box.is_hidden()
    pg.click('a.nav[data-p="overview"]')
    pg.wait_for_selector(".sleeve")
    assert "What changed" in pg.locator("#view").inner_text()
    assert not errors, errors
