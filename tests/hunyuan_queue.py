"""Reopen wrapper exports after a real ComfyUI queue run on loopback."""
import argparse
from collections import Counter
from importlib.metadata import version
import json
from pathlib import Path
import sys
from uuid import uuid4

import numpy as np
import trimesh

from check_host import check, run, wait_ready
from hunyuan_checker import checker
from hunyuan_sample import geometry_glb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from comfyui_meshrepair.core import validate_report


def oriented(mesh):
    """Ignore UV seam splits and cyclic rotations, retaining winding and multiplicity."""
    def key(face):
        corners = tuple(map(tuple, face))
        return min(corners[i:] + corners[:i] for i in range(3))

    return Counter(map(key, np.asarray(mesh.triangles, dtype=np.float32)))


def read_glb(path, *, reference=None, texture=False, fixture=False):
    mesh = trimesh.load(str(path), force="mesh", process=False)
    check(len(mesh.faces) > 0 and np.isfinite(mesh.vertices).all(), "Empty or invalid GLB")
    if reference is not None:
        check(oriented(reference) == oriented(mesh), "Changed oriented triangles")
    uv = np.asarray(mesh.visual.uv)
    check(uv.shape == (len(mesh.vertices), 2) and np.isfinite(uv).all(), "Missing or invalid UVs")
    check(uv.min() >= -1e-6 and uv.max() <= 1 + 1e-6, "UVs outside unit square")
    a, b, c = uv[mesh.faces].transpose(1, 0, 2)
    u, v = b - a, c - a
    area = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) * 0.5
    check((area > 0).all(), "Degenerate UV triangle")
    stats = {"triangles": len(mesh.faces), "uv_pairs": len(uv), "min_uv_area": float(area.min())}
    if texture:
        material = mesh.visual.material
        image = getattr(material, "baseColorTexture", None)
        if image is None:
            image = getattr(material, "image", None)
        check(image is not None, "No base-color texture")
        rgb = np.asarray(image.convert("RGB"))
        check(rgb.max() > rgb.min(), "Empty base-color texture")
        if fixture:
            np.testing.assert_array_equal(rgb, checker())
        stats["texture_size"] = list(image.size)
    return stats


def one(directory, pattern):
    found = list(directory.glob(pattern))
    check(len(found) == 1, f"Expected one {pattern}, got {len(found)}")
    return found[0]


def evidence(output, token, expected, blocked):
    folder = output / "meshrepair"
    before = json.loads(one(folder, f"{token}_before_*.json").read_text(encoding="utf-8"))
    check(validate_report(before) == expected, f"Gate input was {before['status']}, expected {expected}")
    check(before["mesh_repair_version"] == version("mesh-repair-mcp"), "Core version mismatch")
    if blocked:
        check(not list(folder.glob(f"{token}_gate_*.json")), "Unexpected approval")
        check(not list(output.glob(f"{token}*.glb")), "Export after blocked gate")
        return
    after = json.loads(one(folder, f"{token}_gate_*.json").read_text(encoding="utf-8"))
    check(validate_report(after) == expected and after["evidence"] == before["evidence"], "Evidence changed")
    gate = after["gate"]
    check(gate["allowed"] and gate["original_status"] == expected, "Invalid gate decision")
    check(gate["manual_review_override"] == (expected == "needs_review"), "Unexpected override")


def prompt_for(token):
    prompt = json.loads((ROOT / "examples/hunyuan21_mesh_qa_api.json").read_text(encoding="utf-8"))
    prompt["7"]["inputs"]["filename_prefix"] = token + "_before"
    prompt["11"]["inputs"]["filename_prefix"] = token + "_gate"
    prompt["10"]["inputs"]["filename_prefix"] = token
    return prompt


def sample_patch(source):
    """Extract a connected patch without moving vertices or inventing new triangles."""
    mesh = trimesh.load(geometry_glb(source.read_bytes()), file_type="glb", force="mesh", process=False)
    check(len(mesh.faces) >= 24 and np.isfinite(mesh.vertices).all(), "Invalid sample")
    # Traverse exact shared edges, including across split UV seams.
    vertices, inverse = np.unique(mesh.vertices, axis=0, return_inverse=True)
    faces = inverse.ravel()[mesh.faces]
    plain = trimesh.Trimesh(vertices, faces, process=False)
    edges = plain.face_adjacency
    ids = [int(plain.area_faces.argmax())]
    frontier = ids
    while len(ids) < 24:
        nearby = edges[np.isin(edges, frontier).any(axis=1)]
        frontier = sorted(set(nearby.ravel().tolist()) - set(ids))
        check(frontier, "Sample component has fewer than 24 triangles")
        ids.extend(frontier[:24 - len(ids)])
    used, indices = np.unique(faces[ids], return_inverse=True)
    patch = trimesh.Trimesh(vertices[used], indices.reshape(-1, 3), process=False)
    check(not patch.is_watertight, "Expected an open patch")
    print(json.dumps({"source_faces": len(mesh.faces), "patch_face_indices": ids}), flush=True)
    return patch


def exercise(base, output, name, *, kind="clean_closed_box", expected="ready",
             cleanup=False, approve_demo=False, budget=False, patch=None, closed=True):
    token = "qa_" + uuid4().hex[:12]
    prompt = {k: v for k, v in prompt_for(token).items() if int(k) > 5}
    if patch is None:
        prompt["5"] = {"class_type": "MeshRepairDemoMesh", "inputs": {"kind": kind}}
        reference = trimesh.creation.box()
    else:
        staged = output / f"source_{token}.glb"
        patch.export(str(staged), include_normals=False)
        prompt["5"] = {"class_type": "Hy3D21LoadMesh", "inputs": {"glb_path": str(staged)}}
        reference = patch
    contract = {"require_closed": closed, "expected_components": 1}
    if budget:
        contract["max_broadphase_tests"] = 1
    prompt["6"]["inputs"]["contract_json"] = json.dumps(contract)
    if cleanup:
        prompt["6"]["class_type"] = "MeshRepairCleanup"
        prompt["6"]["inputs"]["operation"] = "clean_and_orient"
    if approve_demo:
        check(kind == "dirty_closed_box" and cleanup and patch is None, "Only the demo may be reviewed")
        prompt["8"]["inputs"].update(allow_needs_review=True, review_note=(
            "Synthetic box only. The extra face duplicates one of the twelve box triangles."))
    blocked = expected != "ready" and not approve_demo
    # Exercise the unchanged wrapper path on the plain box. For the other
    # successful cases, attach a deterministic image to its actual UV layout.
    texture = patch is not None or approve_demo
    if texture:
        prompt["12"] = {"class_type": "MeshRepairTestAttachChecker", "inputs": {"mesh": ["9", 0]}}
        prompt["10"]["inputs"]["trimesh"] = ["12", 0]
    run(base, prompt, expected if blocked else None)
    evidence(output, token, expected, blocked)
    result = {"case": name, "verdict": expected, "blocked": blocked}
    if not blocked:
        result.update(read_glb(one(output, f"{token}_*.glb"), reference=reference,
                               texture=texture, fixture=True))
    print(json.dumps(result), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8188)
    parser.add_argument("--sample", type=Path, help="Use a connected patch from a local GLB")
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    output = args.output_dir.resolve()
    wait_ready(base)
    if args.sample:
        patch = sample_patch(args.sample)
        exercise(base, output, "patch-requires-solid", patch=patch, expected="failed")
        exercise(base, output, "patch-open-surface", patch=patch, closed=False)
    else:
        exercise(base, output, "clean")
        exercise(base, output, "open", kind="open_box", expected="failed")
        exercise(base, output, "budget", budget=True, expected="needs_review")
        exercise(base, output, "cleanup", kind="dirty_closed_box", cleanup=True, expected="needs_review")
        exercise(base, output, "reviewed", kind="dirty_closed_box", cleanup=True,
                 expected="needs_review", approve_demo=True)


if __name__ == "__main__":
    main()
