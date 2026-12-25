"""Import the bundled demo into Chrome and submit only through ComfyUI's UI."""
from importlib.metadata import version
import json
from pathlib import Path
import sys
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from comfyui_meshrepair.core import validate_report

BASE = "http://127.0.0.1:8188"
DEMO = ROOT / "templates/mesh_repair_demo.json"
API = ROOT / "examples/mesh_repair_demo_api.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def poll(path, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with urlopen(BASE + path, timeout=5) as response:
                data = json.load(response)
                if data:
                    return data
        except (URLError, TimeoutError):
            pass
        time.sleep(0.5)
    raise TimeoutError(path)


def verify_prompt(actual):
    expected = read(API)
    assert actual.keys() == expected.keys(), list(actual)
    for key, spec in expected.items():
        assert actual[key]["class_type"] == spec["class_type"], key
        assert actual[key]["inputs"] == spec["inputs"], (key, actual[key]["inputs"])


def submit(browser):
    ctx = browser.new_context(viewport={"width": 1600, "height": 960},
                              service_workers="block", locale="en-US")
    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE + "/") else r.abort())
    ctx.route_web_socket("**/*", lambda ws: ws.connect_to_server()
                         if ws.url.startswith("ws://127.0.0.1:8188/") else ws.close())
    page = ctx.new_page()
    page.on("pageerror", lambda error: print("Frontend error", str(error)[:300]))
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("() => !!window.app?.extensionManager", timeout=90000)
    page.get_by_test_id("app-loading-overlay").wait_for(state="hidden")
    page.keyboard.press("Escape")
    # Use the frontend's own file importer. Never post a prebuilt API prompt.
    page.evaluate("""async ({text, name}) => {
        await window.app.handleFile(new File([text], name, {type: 'application/json'}))
    }""", {"text": DEMO.read_text(encoding="utf-8"), "name": DEMO.name})
    page.wait_for_function("""() => window.app.graph._nodes.length === 5 &&
        window.app.graph._nodes.every(n => n.type.startsWith('MeshRepair'))""")
    page.keyboard.press("Escape")
    button = page.get_by_test_id("queue-button")
    button.wait_for(state="visible")
    print("Imported five demo nodes. Clicking Run.")
    with page.expect_response(lambda r: r.request.method == "POST" and
                              urlsplit(r.url).path in ("/api/prompt", "/prompt")) as result:
        button.click()
    response = result.value
    verify_prompt(response.request.post_data_json["prompt"])
    data = response.json()
    assert response.ok and not data.get("node_errors"), data
    print("Browser-submitted graph matches API demo", data["prompt_id"])
    return data["prompt_id"]


def reports(folder):
    def report(prefix, status):
        paths = list(folder.glob(f"{prefix}_*.json"))
        assert len(paths) == 1, paths
        data = read(paths[0])
        assert validate_report(data) == status and data["source_geometry_unchanged"] is True
        assert data["mesh_repair_version"] == version("mesh-repair-mcp")
        return data

    before = report("demo_before", "failed")
    after = report("demo_after", "needs_review")
    assert before["fingerprint"] == after["input_fingerprint"] != after["fingerprint"]
    assert after["after"]["duplicate_faces"] == after["after"]["unused_vertices"] == 0
    print("PASS Chrome demo: failed -> needs_review, input preserved, cleaned copy verified")


def main():
    folder = Path(sys.argv[1]) / "meshrepair"
    assert not list(folder.glob("demo_*.json")), "Use a new disposable output directory"
    assert "MeshRepairDemoMesh" in poll("/object_info", 180)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True,
                                             args=["--disable-background-networking"])
        print("Chrome", browser.version, "frontend", version("comfyui-frontend-package"))
        prompt = submit(browser)
        entry = poll("/history/" + prompt, 60)[prompt]
        assert entry["status"]["completed"] and entry["status"]["status_str"] == "success"
        reports(folder)
        browser.close()


if __name__ == "__main__":
    main()
