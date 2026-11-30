"""Real-browser check: loads the page against a snapshot built from the fake provider, switches tabs, opens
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
def page(built, tmp_path_factory):
    from pod_desk import server
    cfg = built[0]
    srv = server.make_server(cfg, R(), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/")
        pg.wait_for_selector("#sleeve-board tbody tr")
        yield pg, errors
        b.close()
    srv.shutdown()


def test_overview_renders_without_errors(page):
    pg, errors = page
    assert pg.locator("#sleeve-board tbody tr").count() == 12
    assert pg.locator("#regime-label").inner_text().strip()
    assert not errors, errors


def test_tab_switch_and_hash(page):
    pg, errors = page
    pg.get_by_role("tab", name="Drivers").click()
    pg.wait_for_selector("#driver-table tbody tr")
    assert pg.url.endswith("#drivers")
    assert pg.locator("#driver-table tbody tr").count() >= 19
    assert pg.locator("#beta-table tbody tr").count() >= 1
    pg.get_by_role("tab", name="Overview").click()
    assert not errors, errors


def test_info_icon_keyboard(page):
    pg, _ = page
    btn = pg.locator("button.info").first
    btn.focus()
    tip_id = btn.get_attribute("aria-describedby")
    assert tip_id and pg.locator(f"#{tip_id}").is_visible()
    pg.keyboard.press("Escape")
    assert not pg.locator(f"#{tip_id}").is_visible()


def test_palette_and_mode_switch(page):
    pg, errors = page
    pg.select_option("#palette", "ledger")
    assert pg.evaluate("document.documentElement.dataset.palette") == "ledger"
    pg.click("#mode-toggle")
    assert pg.evaluate("document.documentElement.dataset.mode") in ("dark", "light")
    assert not errors, errors
