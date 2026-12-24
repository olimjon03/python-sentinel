"""Run with Python Playwright against a local demo build on port 3000."""
import os

from playwright.sync_api import expect, sync_playwright


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    for width in (320, 375, 1280):
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.goto("http://127.0.0.1:3000/", wait_until="networkidle")
        expect(page.get_by_text("Demo · sample data")).to_be_visible()
        history = page.get_by_role("button", name="History", exact=True)
        history.first.click()
        panel = page.get_by_role("region", name="Incident timeline")
        expect(panel.get_by_text("Recovered", exact=True)).to_be_visible()
        ack = panel.get_by_role("button", name="Acknowledge", exact=True)
        ack.click()
        expect(panel.get_by_text("Acknowledged", exact=True)).to_be_visible()
        expect(ack).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        history.nth(1).click()
        expect(ack).to_be_visible()
        history.first.click()
        expect(ack).to_have_count(0)
        page.get_by_role("button", name="Reset demo").click()
        expect(ack).to_be_visible()
        print(width, "passed")
        page.close()
    browser.close()
