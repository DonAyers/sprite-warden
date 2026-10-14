"""Opt-in real Chromium exercise of the whole manual-support UI."""

import os

import pytest
from test_gallery_review import console  # noqa: F401 -- imported pytest fixture


def test_manual_support_browser_loop(console):  # noqa: F811 -- imported pytest fixture
    if os.environ.get("SPRITEWARDEN_BROWSER_TESTS") != "1":
        pytest.skip("opt-in Chromium support UI test")
    playwright = pytest.importorskip("playwright.sync_api")
    _data, base, _rev = console
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            errors = []
            outside = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "request",
                lambda r: (
                    outside.append(r.url) if not r.url.startswith(base + "/") else None
                ),
            )
            page.goto(base + "/support")
            page.locator("#actor").fill("TEST")
            for key, value in {
                "provider": "pixellab",
                "operation": "upload",
                "goal": "verify upload",
                "actual": "no download",
                "question": "What verification is supported?",
                "context": "C:/Users/Don/private.png",
            }.items():
                page.locator("#" + key).fill(value)
            page.locator("#create-form button").click()
            playwright.expect(page.locator("#heading")).to_contain_text("draft")
            assert "C:/Users/Don" not in page.locator("#draft").inner_text()
            page.locator("#posted-url").fill("https://discord.com/channels/1/2/3")
            page.locator("#posted").click()
            playwright.expect(page.locator("#heading")).to_contain_text(
                "awaiting_reply"
            )
            playwright.expect(page.locator("#posted")).to_be_disabled()
            page.locator("#reply-url").fill("https://discord.com/channels/1/2/4")
            page.locator("#reply").fill(
                "<script>window.bad=true</script> Confirm saved rotation pixels."
            )
            page.locator("#permission").check()
            page.locator("#import").click()
            playwright.expect(page.locator("#heading")).to_contain_text("answered")
            assert page.evaluate("window.bad") is None
            for key, value in {
                "what": "Document upload limitation",
                "how": "Verify saved result; add regression test",
                "why": "Unsupported upload readback",
            }.items():
                page.locator("#" + key).fill(value)
            page.locator("#propose").click()
            playwright.expect(page.locator("#heading")).to_contain_text("proposed")
            page.locator("#resolution").fill(
                "Proposal queued; implementation still pending"
            )
            page.locator("#resolve").click()
            playwright.expect(page.locator("#heading")).to_contain_text("resolved")
            page.reload()
            page.locator("#cases button").first.click()
            playwright.expect(page.locator("#heading")).to_contain_text("resolved")
            assert not errors and not outside
        finally:
            browser.close()
