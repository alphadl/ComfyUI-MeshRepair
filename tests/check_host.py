"""Exercise only the built-in box fixtures on a dedicated local ComfyUI CPU host.

Run with the host's Python. Use --output-dir matching its --output-directory.
The examples contain no user assets and do not load weights or run inference.
"""
import argparse
from copy import deepcopy
from importlib.metadata import version
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


NODES = {"MeshRepairDemoMesh", "MeshRepairInspect", "MeshRepairCleanup",
         "MeshRepairSaveReport", "MeshRepairGate"}


def check(condition, detail):
    if not condition:
        raise AssertionError(detail)


def request(base, path, prompt=None):
    data = json.dumps({"prompt": prompt}).encode() if prompt is not None else None
    req = Request(base + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"{path}: {error.code} {error.read()[:1500]!r}") from error


def wait_ready(base):
    deadline = time.monotonic() + 180
    while True:
        try:
            info = request(base, "/object_info")
            break
        except (URLError, TimeoutError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)
    check(NODES <= info.keys(), f"Missing nodes: {NODES - info.keys()}")


def run(base, prompt, expected_error, timeout=60):
    submitted = request(base, "/prompt", prompt)
    check(not submitted.get("node_errors"), submitted.get("node_errors"))
    prompt_id = submitted["prompt_id"]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = request(base, f"/history/{prompt_id}").get(prompt_id)
        if result:
            break
        time.sleep(0.25 if timeout <= 60 else 2)
    else:
        raise TimeoutError(f"ComfyUI did not finish {prompt_id}")
    status = result["status"]
    errors = [body for event, body in status["messages"] if event == "execution_error"]
    if expected_error:
        check(status["status_str"] == "error" and len(errors) == 1, status)
        error = errors[0]
        check(error["node_type"] == "MeshRepairGate" and
              expected_error in error["exception_message"], error["exception_message"])
    else:
        check(status["status_str"] == "success" and status["completed"] and not errors, status)
    return result["outputs"]


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--plugin-dir", required=True, type=Path)
    args.add_argument("--output-dir", required=True, type=Path)
    args.add_argument("--port", type=int, default=8188)
    opts = args.parse_args()
    base = f"http://127.0.0.1:{opts.port}"
    wait_ready(base)
    sys.path.insert(0, str(opts.plugin_dir.resolve()))
    from comfyui_meshrepair.core import validate_report

    demo = json.loads((opts.plugin_dir / "examples/mesh_repair_demo_api.json").read_text(encoding="utf-8"))
    check(set(demo) == set("12345") and {n["class_type"] for n in demo.values()} == NODES - {"MeshRepairGate"},
          "Expected the five-node built-in mesh demo")
    directory = opts.output_dir / "meshrepair"
    core = version("mesh-repair-mcp")
    print(f"Found all five nodes. Checking mesh-repair-mcp {core}.", flush=True)

    def report(prefix, expected):
        paths = list(directory.glob(f"{prefix}_*.json"))
        check(len(paths) == 1, f"{prefix}: expected one saved report, got {len(paths)}")
        data = json.loads(paths[0].read_text(encoding="utf-8"))
        check(validate_report(data) == expected, f"{prefix}: expected {expected}, got {data.get('status')}")
        check(data["mesh_repair_version"] == core and data["source_geometry_unchanged"] is True, prefix)
        return data

    # Unique prefixes force a new write even on a warm host.
    token = uuid4().hex[:12]
    demo["4"]["inputs"]["filename_prefix"] = token + "_before"
    demo["5"]["inputs"]["filename_prefix"] = token + "_after"
    run(base, demo, None)
    before = report(token + "_before", "failed")
    after = report(token + "_after", "needs_review")
    check(before["input_fingerprint"] == after["input_fingerprint"] != after["fingerprint"],
          "Demo must repair a separate copy")
    check(after["after"]["duplicate_faces"] == after["after"]["unused_vertices"] == 0,
          "Duplicate face or unused vertex remains")
    print("PASS demo: failed -> needs_review", flush=True)

    # Only the tiny synthetic duplicate-face box gets a documented test approval.
    note = "Fixture only: remove the duplicate face and unused vertex on the demo box."
    cases = [
        ("ready", "clean_closed_box", "2", "ready", False, "", None),
        ("failed", "open_box", "2", "failed", True, "Must not pass", "failed"),
        ("default", "dirty_closed_box", "3", "needs_review", False, "", "needs_review"),
        ("empty_note", "dirty_closed_box", "3", "needs_review", True, "", "needs_review"),
        ("reviewed", "dirty_closed_box", "3", "needs_review", True, note, None),
        ("stale", "dirty_closed_box", "3", "needs_review", False, "", "different geometry"),
    ]
    for name, kind, source, verdict, allow, review, error in cases:
        prefix = f"{token}_{name}"
        prompt = {key: deepcopy(demo[key]) for key in ("1", source, "4")}
        prompt["1"]["inputs"]["kind"] = kind
        prompt["4"]["inputs"] = {"report": [source, 1], "filename_prefix": prefix + "_pre"}
        mesh = "1" if name == "stale" else source
        prompt["6"] = {"class_type": "MeshRepairGate", "inputs": {
            "trimesh": [mesh, 0], "report": ["4", 0],
            "allow_needs_review": allow, "review_note": review,
        }}
        prompt["7"] = {"class_type": "MeshRepairSaveReport", "inputs": {
            "report": ["6", 1], "filename_prefix": prefix + "_post",
        }}
        run(base, prompt, error)
        original = report(prefix + "_pre", verdict)
        if error:
            check(not list(directory.glob(prefix + "_post_*.json")), f"{name}: Gate leaked a report")
        else:
            approved = report(prefix + "_post", verdict)
            check(approved["evidence"] == original["evidence"], f"{name}: Gate changed evidence")
            check(approved["gate"] == {"allowed": True, "original_status": verdict,
                                      "manual_review_override": allow, "review_note": review}, name)
        print(f"PASS {name}: {verdict}, Gate {'blocked' if error else 'allowed'}", flush=True)


if __name__ == "__main__":
    main()
