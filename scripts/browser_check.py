"""Run full browser flows, then save actual UI screenshots.

Start the app in demo mode with a disposable database before running.
Requires pip install playwright and python -m playwright install chromium.
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

URL = os.environ.get("ATLAS_TEST_URL", "http://127.0.0.1:8000")
OUT = Path(os.environ.get("ATLAS_SCREENSHOT_DIR", "docs/screenshots"))
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width":1440,"height":1080},device_scale_factor=1,accept_downloads=True)
    page = context.new_page()
    errors = []
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(URL)
    expect(page.locator("#demo-admin")).to_be_visible()
    page.screenshot(path=str(OUT/"login.png"),full_page=True)
    page.locator("#demo-admin").click()
    expect(page.locator("#nav-count")).to_have_text("12")
    expect(page.locator("#asset-rows tr")).to_have_count(8)
    page.screenshot(path=str(OUT/"dashboard.png"),full_page=True)
    page.locator("#search").fill("MacBook")
    expect(page.locator("#asset-rows tr")).to_have_count(1)
    page.locator("#clear-filters").click()
    page.locator("#status-filter").select_option("Available")
    expect(page.locator("#asset-rows tr")).to_have_count(4)
    page.locator("#clear-filters").click()
    page.locator("#next-page").click()
    expect(page.locator("#asset-rows tr")).to_have_count(4)
    page.locator("#prev-page").click()
    page.locator("#add-button").click()
    page.locator("[name=tag]").fill("IT-BROWSER")
    page.locator("[name=name]").fill("Browser test laptop")
    page.locator("[name=location]").fill("Aarhus HQ")
    page.locator("[name=status]").select_option("Assigned")
    page.locator("[name=assignee]").fill("Demo employee")
    page.screenshot(path=str(OUT/"asset-form.png"),full_page=True)
    page.locator("#save-button").click()
    expect(page.locator("#nav-count")).to_have_text("13")
    page.locator("#search").fill("Browser test laptop")
    page.locator(".row-action").click()
    expect(page.locator("[name=assignee]")).to_have_value("Demo employee")
    page.locator("[name=status]").select_option("Maintenance")
    page.locator("#save-button").click()
    expect(page.locator("#asset-dialog")).not_to_be_visible()
    page.locator("#search").fill("Browser test laptop")
    expect(page.locator("#asset-rows .status.maintenance")).to_be_visible()
    with page.expect_download() as downloaded:
        page.locator("#export-button").click()
    assert downloaded.value.suggested_filename=="atlas-assets.csv"
    page.locator(".row-action").click()
    page.once("dialog",lambda dialog:dialog.accept())
    page.locator("#delete-button").click()
    expect(page.locator("#nav-count")).to_have_text("12")
    page.locator("[data-view=activity]").click()
    expect(page.locator("#activity-list")).to_contain_text("Deleted · Browser test laptop")
    page.locator("#logout-button").click()
    expect(page.locator("#login-page")).to_be_visible()
    page.locator("#demo-viewer").click()
    expect(page.locator("#nav-count")).to_have_text("12")
    page.locator("[data-view=assets]").click()
    expect(page.locator("#add-button")).not_to_be_visible()
    page.locator(".row-action").first.click()
    expect(page.locator("#dialog-title")).to_have_text("Asset details")
    expect(page.locator("#save-button")).not_to_be_visible()
    expect(page.locator("[name=tag]")).to_be_disabled()
    page.locator("#close-dialog").click()
    page.locator("[data-view=overview]").click()
    for width in (320,390,768):
        page.set_viewport_size({"width":width,"height":844})
        dimensions=page.evaluate("""() => ({
            viewport:window.innerWidth, document:document.documentElement.scrollWidth,
            overflowing:[...document.querySelectorAll('body *')].filter(e => {
              const r=e.getBoundingClientRect();
              return r.right > window.innerWidth+1 && r.width && !e.closest('.table-wrap');
            }).map(e=>({tag:e.tagName,id:e.id,cls:String(e.className),right:e.getBoundingClientRect().right})).slice(0,12)
        })""")
        assert dimensions["document"] <= dimensions["viewport"],f"Unexpected viewport overflow: {dimensions}"
    page.set_viewport_size({"width":390,"height":844})
    page.screenshot(path=str(OUT/"mobile.png"),full_page=True)
    assert not errors,errors
    context.close()
    browser.close()
    print("Browser flow passed: sign-in, CRUD, filters, CSV, activity, read-only viewer, responsive layout.")
