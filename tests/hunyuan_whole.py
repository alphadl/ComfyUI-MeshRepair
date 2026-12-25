"""Exercise the strict Hunyuan gate with all 40,000 triangles in the public house."""
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4

import trimesh

from check_host import check, run
from gpu_run import gate
from hunyuan_queue import evidence, one, read_glb, validate_report
from hunyuan_sample import geometry_glb


def main(source, output):
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    check(digest == "156d31bdba9d30ca925d713d6ff3e9287234432863facc2c02c8f80227e9ed0a", "Source changed")
    uid = uuid4().hex[:12]
    staged = output / f"whole_source_{uid}.glb"
    data = geometry_glb(raw).getvalue()
    staged.write_bytes(data)
    reference = trimesh.load(str(staged), force="mesh")
    check(len(reference.faces) == 40000, "Expected the entire house")
    base = "http://127.0.0.1:8188"
    probe, token = "full_probe_" + uid, "full_gate_" + uid
    run(base, gate(staged, probe, inspect_only=True), None, timeout=480)
    report = json.loads(one(output / "meshrepair", f"{probe}_before_*.json").read_text())
    verdict = validate_report(report)
    check(verdict in {"ready", "needs_review", "failed"}, verdict)
    checks = report["evidence"]["verification"]["checks"]
    print("FULL_ASSET", json.dumps({"triangles": len(reference.faces), "vertices": len(reference.vertices),
          "source_digest": digest, "verdict": verdict, "fingerprint": report["fingerprint"],
          "checks": {k: v["status"] for k,v in checks.items()},
          "reasons": report["evidence"]["delivery"].get("review_reasons", [])}), flush=True)
    blocked = verdict != "ready"
    run(base, gate(staged, token), verdict if blocked else None, timeout=480)
    evidence(output, token, verdict, blocked)
    before = json.loads(one(output / "meshrepair", f"{token}_before_*.json").read_text())
    check(before["fingerprint"] == report["fingerprint"], "Strict gate inspected different geometry")
    check(staged.read_bytes() == data and source.read_bytes() == raw, "Input changed")
    if blocked:
        print("PASS whole GLB: strict gate rejected export, no GLB, no approval, source preserved")
    else:
        print("PASS whole GLB: strict gate ready", read_glb(one(output, token + "_*.glb"), reference=reference))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
