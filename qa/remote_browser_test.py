"""Loopback Chromium/WebKit check against a simulated 2K-FA and the real Live worker."""
from pathlib import Path
from types import SimpleNamespace
import shutil
import sys
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from live_amp import Monitor
from remote_digest import DigestAccount
from remote_gateway import Gateway
from test_remote_single import LiveRemoteTests


def exercise(browser, digest, engine="Chromium"):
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
        ctx = browser.new_context(**params)
        page = ctx.new_page()
        # Match plain HTTP on a LAN: no subtle.digest, no native HTTP credentials.
        if digest:
            page.add_init_script("Object.defineProperty(crypto, 'subtle', {value: undefined})")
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

        def enter_password(value=password, success=True):
            page.wait_for_selector("#login:enabled")
            assert page.locator("#username").is_visible()
            assert page.locator("#token").is_visible()
            assert page.locator("#cards").is_hidden()
            page.fill("#username", username)
            page.fill("#token", value)
            page.click("#login")
            if success:
                online()
            else:
                expect(page.locator("#message")).to_contain_text("Login failed")
                assert page.locator("#cards").is_hidden()

        response = page.goto(url)
        assert response.status == 200
        if digest:
            assert response.headers.get("www-authenticate") is None
            enter_password("incorrect", success=False)
            enter_password()
            for _ in range(2):
                page.reload()
                case.wait(lambda: not case.gateway.login.session.sessions)
                enter_password()
                case.wait(lambda: len(case.gateway.login.session.sessions) == 1)
        else:
            page.wait_for_selector("#login:enabled")
            assert not page.locator("#cards").is_visible()
            enter_token()

        meter = page.locator(".card:visible")
        expect(meter.locator(".scale")).to_have_text("Drive · 0–200 W")
        expect(meter.locator(".power")).to_have_text("RX")
        case.change(lambda: setattr(case.monitor, "appearance", SimpleNamespace(standby_scale="100 W")))
        expect(meter.locator(".scale")).to_have_text("Drive · 0–100 W")
        case.change(lambda: setattr(case.port, "mode", "O"))
        expect(meter.locator(".scale")).to_have_text("0–600 W")
        case.change(lambda: setattr(case.bench, "case", "TX sample"))
        expect(meter.locator(".power")).to_have_text("1850 W")
        expect(meter.locator(".scale")).to_have_text("0–2400 W")
        expect(meter.locator(".gauge")).to_have_count(7)
        expect(meter.locator(".gauge").filter(has_text="61.2")).to_have_attribute("title","0–80")
        expect(meter.locator(".gauge").filter(has_text="1.08")).to_have_attribute("title","1–3")
        expect(meter.locator(".gauge").filter(has_text="1.12")).to_have_attribute("title","1–5")
        hidden = meter.locator(".fill").evaluate("el => parseFloat(el.style.clipPath.split(' ')[1])")
        assert abs(hidden - 100*(1-1850/2400)) < .01
        assert not page.locator(".card:visible button:enabled").count()
        case.change(lambda: setattr(case.monitor.appearance, "standby_scale", "200 W"))
        case.change(lambda: setattr(case.port, "mode", "S"))
        case.change(lambda: setattr(case.bench, "case", "Standby"))
        expect(meter.locator(".scale")).to_have_text("Drive · 0–200 W")
        assert not page.locator(".card:visible button:enabled").count()
        case.arm()
        # Use a shorter phone viewport so Input is below the fold and a
        # transiently hidden card would force the browser to the top.
        page.set_viewport_size({"width": 390, "height": 500})
        input_key = page.locator(".card:visible button", has_text="Input")
        expect(input_key).to_be_enabled()
        input_key.scroll_into_view_if_needed()
        scroll_before = page.evaluate("scrollY")
        assert scroll_before > 0, "test must start with the dashboard scrolled"
        page.evaluate("""() => {
          const t=window.commandScrollTest={stage:0,hold:false,collapsed:false};
          const card=document.getElementById("cards");
          t.observer=new MutationObserver(records=>{
            if(card.hidden||records.some(r=>r.oldValue!==null))t.collapsed=true;
          });
          t.observer.observe(card,{attributes:true,attributeFilter:["hidden"],attributeOldValue:true});
          const actual=window.fetch.bind(window);
          const first=new Promise(resolve=>t.releaseFirst=resolve);
          const second=new Promise(resolve=>t.releaseSecond=resolve);
          window.fetch=async (...args)=>{
            const path=String(args[0]);
            if(path==="/api/v1/status"&&t.hold){
              if(t.stage===0){t.stage=1;await first;return new Response("",{status:503});}
              if(t.stage===1){t.stage=2;await second;t.hold=false;}
            }
            const response=await actual(...args);
            if(path==="/api/v1/control")t.hold=true;
            return response;
          };
        }""")
        input_key.click()
        page.wait_for_function("() => window.commandScrollTest.stage===1")
        expect(page.locator("#message")).to_have_text("Confirmed")
        assert case.port.keys == [1]
        assert page.locator("#cards").is_visible()
        expect(input_key).to_be_disabled()
        assert abs(page.evaluate("scrollY")-scroll_before)<=2
        # Even a direct call must not send a second command using stale status.
        page.evaluate("send('A','input')")
        assert case.port.keys == [1]
        page.evaluate("window.commandScrollTest.releaseFirst()")
        page.wait_for_function("() => window.commandScrollTest.stage===2")
        expect(page.locator("#connection")).to_have_text("STATUS UNAVAILABLE")
        assert page.locator("#cards").is_visible()
        expect(input_key).to_be_disabled()
        assert abs(page.evaluate("scrollY")-scroll_before)<=2
        page.evaluate("window.commandScrollTest.releaseSecond()")
        online()
        expect(input_key).to_be_enabled()
        assert abs(page.evaluate("scrollY")-scroll_before)<=2
        assert not page.evaluate("window.commandScrollTest.collapsed")
        page.evaluate("window.commandScrollTest.observer.disconnect()")
        assert case.port.keys == [1]
        case.change(lambda: case.hub.set_controls(False))
        expect(page.locator(".card .keys button:enabled")).to_have_count(0)
        page.click("#logout")
        expect(page.locator("#message")).to_contain_text("Disconnected.")
        assert page.locator("#cards").is_hidden()
        if digest:
            case.wait(lambda: not case.gateway.login.session.sessions)
            enter_password()
        else:
            enter_token()
        case.change(lambda: Monitor.stop_feed(case.monitor, "amp"))
        expect(page.locator("#connection")).to_have_text("AMP OFFLINE")
        assert not page.locator(".card:visible button:enabled").count()
        assert case.port.keys == [1]
        case.wait(lambda: case.monitor.restore_wake.called)
        case.change(lambda: None)
        assert case.thread.is_alive()
        assert not errors, errors
        print(engine, "Digest form" if digest else "temporary token",
              "passed mobile sign-in, RX/TX meter scaling, monitor, scroll-preserving confirmed Input, stale-status locking, revocation, sign-out, return and loss of feed")
    finally:
        if ctx:
            ctx.close()
        # We use a unittest fixture outside the usual runner. Its failure
        # result must be propagated to the browser job.
        if not case.doCleanups():
            raise AssertionError("Live worker cleanup failed") from case.owner_error


if __name__ == "__main__":
    with sync_playwright() as driver:
        webkit = "--webkit" in sys.argv
        binary = shutil.which("google-chrome") or shutil.which("chromium")
        browser = driver.webkit.launch(headless=True) if webkit else driver.chromium.launch(executable_path=binary, headless=True)
        try:
            label = "WebKit" if webkit else "Chromium"
            exercise(browser, False, label)
            exercise(browser, True, label)
        finally:
            browser.close()
