"""Capture dashboard evidence from the local stack using Chrome and Playwright."""
import json
import os
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

out = Path("qa-output")
out.mkdir(exist_ok=True)
errors, statuses = [], []
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("google-chrome") or os.getenv("CHROMIUM"))
    page = browser.new_page(viewport={"width": 1160, "height": 840})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: statuses.append(r.status) if r.url.endswith("/api/node") else None)
    url = "http://127.0.0.1:" + os.getenv("FRONTEND_PORT", "8080")
    assert page.goto(url).status == 200
    page.get_by_role("button", name="Send 10 requests").click()
    expect(page.locator("#summary")).to_have_text("app1: 5 · app2: 5")
    expect(page.locator("tbody tr")).to_have_count(10)
    assert statuses == [200] * 10 and errors == [], (statuses, errors)
    page.screenshot(path=out / "round-robin.png", full_page=True)
    page.get_by_label("Routing rule").select_option("/least")
    with page.expect_response(lambda response: response.url.endswith("/least/api/node")) as result:
        page.get_by_role("button", name="Send 1 request").click()
    response = result.value
    node = response.json()["node"]
    assert node in {"app1", "app2"} and response.status == 200 and response.headers["x-backend"] == node
    expect(page.locator("tbody tr")).to_have_count(1)
    expect(page.locator("tbody tr td").nth(1)).to_have_text(node)
    assert not errors, errors
    browser.close()
evidence = {"ten_network_responses": statuses[:10], "least_connections_node": node, "browser_errors": errors}
(out / "browser.json").write_text(json.dumps(evidence, indent=2) + "\n")
print(evidence)
