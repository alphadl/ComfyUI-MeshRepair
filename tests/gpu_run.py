"""Run pinned ComfyUI shape and paint prompts, or check their sockets without a GPU."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

import numpy as np
import trimesh

from check_host import check, request, run, wait_ready
from hunyuan_queue import ROOT, evidence, one, prompt_for, read_glb, validate_report
from examples.validate_workflows import node_contracts, validate_prompt

HOST = ROOT / "ComfyUI"
WRAPPER = HOST / "custom_nodes/ComfyUI-Hunyuan3d-2-1/nodes.py"
DEMO = "hunyuan_demo.png"


def log(stage, **values):
    print(json.dumps({"stage": stage, **values}, sort_keys=True), flush=True)


def node(name, **inputs):
    return {"class_type": name, "inputs": inputs}


def shape(token):
    graph = {k: v for k, v in prompt_for(token).items() if int(k) <= 5 or k == "10"}
    graph["1"]["inputs"]["image"] = DEMO
    graph["4"]["inputs"].update(octree_resolution=128, enable_flash_vdm=False)
    graph["5"]["inputs"]["max_facenum"] = 4000
    graph["10"]["inputs"]["trimesh"] = ["5", 0]
    return graph


def gate(source, token, *, inspect_only=False):
    end = 7 if inspect_only else 11
    graph = {k: v for k, v in prompt_for(token).items() if 6 <= int(k) <= end}
    graph["5"] = node("Hy3D21LoadMesh", glb_path=str(source))
    if not inspect_only:
        check(graph["8"]["inputs"]["allow_needs_review"] is False, "Unexpected review override")
    return graph


def paint(source, name, approved):
    if approved:
        graph = gate(source, name)
        del graph["10"]
    else:
        # Independent control using the original source. No data from a refused gate.
        graph = {
            "5": node("Hy3D21LoadMesh", glb_path=str(source)),
            "9": node("Hy3D21MeshUVWrap", trimesh=["5", 0]),
        }
    graph.update({
        "1": node("Hy3D21LoadImageWithTransparency", image=DEMO),
        "12": node("Hy3D21CameraConfig", camera_azimuths="0, 90, 180, 270, 0, 180",
                   camera_elevations="0, 0, 0, 0, 90, -90", view_weights="1, 0.1, 0.5, 0.1, 0.05, 0.05",
                   ortho_scale=1.1),
        "13": node("Hy3DMultiViewsGenerator", trimesh=["9", 0], camera_config=["12", 0],
                   view_size=512, image=["1", 2], steps=10, guidance_scale=3.0,
                   texture_size=1024, unwrap_mesh=False, seed=42),
        "14": node("Hy3DBakeMultiViews", pipeline=["13", 0], camera_config=["12", 0],
                   albedo=["13", 1], mr=["13", 2]),
        "15": node("Hy3DInPaint", pipeline=["14", 0], albedo=["14", 1], albedo_mask=["14", 2],
                   mr=["14", 3], mr_mask=["14", 4], output_mesh_name=name),
    })
    return graph


def preflight():
    contracts = node_contracts(WRAPPER)
    dummy = HOST / "output/example.glb"
    graphs = [shape("shape"), gate(dummy, "probe", inspect_only=True), gate(dummy, "gate"),
              paint(dummy, "approved", True), paint(dummy, "baseline_ungated", False)]
    for graph in graphs:
        validate_prompt(graph, contracts)
    check(graphs[-2]["9"]["inputs"]["trimesh"] == ["8", 0], "Missing gate connection")
    check(graphs[-1]["9"]["inputs"]["trimesh"] == ["5", 0], "Incorrect baseline connection")
    log("prompt_contracts", checked=len(graphs))
    return {v["class_type"] for graph in graphs for v in graph.values()}


def pbr(path):
    # Validate both maps through the GLB material, not through temporary PNGs.
    stats = read_glb(path, texture=True)
    model = trimesh.load(str(path), force="mesh", process=False)
    material = model.visual.material
    mr = material.metallicRoughnessTexture
    check(mr is not None and mr.size == material.baseColorTexture.size, "Missing or mismatched MR texture")
    maps = {}
    for key, image in [("base_color", material.baseColorTexture), ("metallic_roughness", mr)]:
        pixels = np.asarray(image.convert("RGB"))
        spans = np.ptp(pixels, axis=(0, 1)).tolist()
        check(max(spans) > 0, f"Uniform {key}")
        maps[key] = {"channel_ranges": spans, "sha256": sha256(pixels.tobytes()).hexdigest()}
    check(maps["base_color"]["sha256"] != maps["metallic_roughness"]["sha256"], "Duplicate maps")
    return {**stats, **maps, "glb_sha256": sha256(path.read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true", help="Validate prompts only")
    parser.add_argument("--port", type=int, default=8188)
    args = parser.parse_args()
    required = preflight()
    if args.preflight:
        return
    base = f"http://127.0.0.1:{args.port}"
    wait_ready(base)
    missing = required - request(base, "/object_info").keys()
    check(not missing, f"Missing nodes: {missing}")
    output = HOST / "output"
    uid = uuid4().hex[:12]
    raw = "source_" + uid
    log("shape_start", seed=42, steps=25, octree=128, face_target=4000)
    run(base, shape(raw), None, timeout=1200)
    source = one(output, f"{raw}_*.glb")
    digest = sha256(source.read_bytes()).hexdigest()
    reference = trimesh.load(str(source), force="mesh")
    check(len(reference.faces) > 0 and np.isfinite(reference.vertices).all(), "Invalid generated mesh")
    log("shape", glb_sha256=digest, triangles=len(reference.faces),
        vertices=len(reference.vertices), bounds=reference.bounds.tolist())

    # Determine the expected strict outcome before asserting the host execution status.
    probe, token = "probe_" + uid, "strict_" + uid
    run(base, gate(source, probe, inspect_only=True), None, timeout=600)
    folder = output / "meshrepair"
    report = json.loads(one(folder, f"{probe}_before_*.json").read_text(encoding="utf-8"))
    verdict = validate_report(report)
    approved = verdict == "ready"
    checks = report["evidence"]["verification"]["checks"]
    log("inspection", status=verdict, fingerprint=report["fingerprint"],
        checks={k: v["status"] for k, v in checks.items()},
        review_reasons=report["evidence"]["delivery"].get("review_reasons", []))
    run(base, gate(source, token), None if approved else verdict, timeout=600)
    evidence(output, token, verdict, not approved)
    log("strict_gate", status=verdict, approved=approved, manual_review_override=False)
    if approved:
        log("approved_uv", **read_glb(one(output, f"{token}_*.glb"), reference=reference))
    check(sha256(source.read_bytes()).hexdigest() == digest, "Source changed during inspection")

    mode = "gate_approved" if approved else "baseline_ungated"
    name = mode + "_" + uid
    log("paint_start", mode=mode, source_sha256=digest, views=6, steps=10, seed=42)
    run(base, paint(source, name, approved), None, timeout=1600)
    if approved:
        evidence(output, name, verdict, False)
    else:
        evidence(output, token, verdict, True)
        check(not list(folder.glob(f"{name}_*.json")), "Unexpected report for baseline")
    check(sha256(source.read_bytes()).hexdigest() == digest, "Source changed during painting")
    result = pbr(output / f"{name}.glb")
    log("reopened_glb", mode=mode, gate_approved=approved, status=verdict, **result)


if __name__ == "__main__":
    main()
