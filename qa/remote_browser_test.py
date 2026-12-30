"""Loopback Chromium check against a simulated 2K-FA and the real Live worker."""
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from live_amp import Monitor
from remote_digest import DigestAccount
from remote_gateway import Gateway
from test_remote_single import LiveRemoteTests


def exercise(browser, digest):
    username, password = "fixture", "Offline test passphrase 52"
    account = DigestAccount.create(username, password) if digest else None
    case = LiveRemoteTests()
    with patch("test_remote_single.Gateway", side_effect=lambda **kw: Gateway(account=account, **kw)):
        case.setUp()
    ctx = None
    try:
        url = case.gateway.url
        assert url.startswith("http://127.0.0.1:")
        params = dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        if digest:
            params["http_credentials"] = dict(username=username, password=password, origin=url.rstrip("/"))
        ctx = browser.new_context(**params)
        page = ctx.new_page()
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))

        def online():
            page.wait_for_selector('#connection[data-state="online"]')
            assert page.locator(".card:visible").count() == 1
            assert page.locator("#pair").is_hidden()
            assert page.evaluate("document.body.scrollWidth <= innerWidth")

        def enter_token():
            page.fill("#token", case.hub.token)
            page.click("#login")
            online()

        response = page.goto(url)
        assert response.status == 200
        if digest:
            online()
            for _ in range(3):
                page.reload()
                online()
                case.wait(lambda: len(case.gateway.login.session.sessions) == 1)
        else:
            page.wait_for_selector("#login:enabled")
            assert not page.locator("#cards").is_visible()
            enter_token()

        assert not page.locator(".card:visible button:enabled").count()
        case.arm()
        page.locator(".card:visible button", has_text="Input").click()
        page.wait_for_function("document.getElementById('message').textContent.includes('Confirmed')")
        assert case.port.keys == [1]
        online()
        case.change(lambda: case.hub.set_controls(False))
        page.wait_for_function("!document.querySelector('.card .keys button:enabled')")
        page.click("#logout")
        page.wait_for_function("document.getElementById('message').textContent.startsWith('Disconnected.')")
        assert page.locator("#cards").is_hidden()
        if digest:
            case.wait(lambda: not case.gateway.login.session.sessions)
            page.click("#login")
            online()
        else:
            enter_token()
        case.change(lambda: Monitor.stop_feed(case.monitor, "amp"))
        page.wait_for_function("document.getElementById('connection').textContent==='AMP OFFLINE'")
        assert not page.locator(".card:visible button:enabled").count()
        assert case.port.keys == [1]
        assert not errors, errors
        print("Chromium", "Digest" if digest else "temporary token",
              "passed mobile sign-in, monitor, confirmed Input, revocation, sign-out, return and loss of feed")
    finally:
        if ctx:
            ctx.close()
        case.doCleanups()


if __name__ == "__main__":
    with sync_playwright() as driver:
        binary = shutil.which("google-chrome") or shutil.which("chromium")
        browser = driver.chromium.launch(executable_path=binary, headless=True)
        try:
            exercise(browser, False)
            exercise(browser, True)
        finally:
            browser.close()
