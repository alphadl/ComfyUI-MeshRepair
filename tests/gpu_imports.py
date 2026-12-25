"""Resolve deferred wrapper imports and shape config targets without loading any weights."""
from importlib import import_module
from pathlib import Path
import sys

import yaml

HOST = Path("ComfyUI").resolve()
PACK = "ComfyUI-Hunyuan3d-2-1"
sys.path[:0] = [str(HOST), str(HOST / "custom_nodes")]
from comfy.cli_args import args

args.cpu = True
wrapper = import_module(f"{PACK}.nodes")
for name in ("Hunyuan3DDiTFlowMatchingPipeline", "ShapeVAE", "FaceReducer", "FloaterRemover",
             "DegenerateFaceRemover", "mesh_uv_wrap", "Hunyuan3DPaintPipeline", "Hunyuan3DPaintConfig"):
    obj = getattr(wrapper, name)._get()
    if not callable(obj):
        raise RuntimeError(f"Cannot resolve {name}")
    print("Resolved", obj.__module__, name)

config = HOST / "custom_nodes" / PACK / "configs" / "dit_config_2_1.yaml"
for entry in yaml.safe_load(config.read_text(encoding="utf-8")).values():
    if isinstance(entry, dict) and "target" in entry:
        module, name = entry["target"].rsplit(".", 1)
        getattr(import_module(module, package=PACK), name)
        print("Resolved", module, name)

# Test filter availability explicitly. PyMeshLab can import even if its
# meshing plugin could not link to libOpenGL on a headless worker.
import trimesh
from mesh_inpaint_processor import meshVerticeInpaint

sphere = trimesh.creation.icosphere(subdivisions=2)
reduced, = wrapper.Hy3D21PostprocessMesh().process(
    sphere, remove_floaters=True, remove_degenerate_faces=True,
    reduce_faces=True, max_facenum=160, smooth_normals=False)
if not 0 < len(reduced.faces) < len(sphere.faces):
    raise RuntimeError("PyMeshLab did not reduce the fixture")
print("Verified postprocess filters and C++ inpaint import", len(reduced.faces))

# The wrapper writes temporary MTL, PNG and GLB files relative to the process.
# Exercise the actual OBJ and PBR conversion with tiny, known CPU maps.
from contextlib import chdir
from tempfile import TemporaryDirectory

import numpy as np

from gpu_run import log, pbr
from hunyuan_checker import checker

io = import_module(f"{PACK}.hy3dpaint.DifferentiableRenderer.mesh_utils")
converter = import_module(f"{PACK}.hy3dpaint.textureGenPipeline")
with TemporaryDirectory() as tmp, chdir(tmp):
    box, = wrapper.Hy3D21MeshUVWrap().process(trimesh.creation.box())
    vertices, indices, uv, uv_indices, _ = io.load_mesh(box)
    y, x = np.indices((16, 16), dtype=np.uint8) * 17
    metal, rough = (np.repeat(a[:, :, None], 3, axis=2) / 255.0 for a in (x, y))
    io.save_mesh("probe.obj", vertices, indices, uv, uv_indices, checker() / 255.0, metal, rough)
    converter.quick_convert_with_obj2gltf("probe.obj", "probe.glb")
    glb = Path("probe.glb")
    stats = pbr(glb)
    material = trimesh.load(str(glb), force="mesh", process=False).visual.material
    np.testing.assert_array_equal(np.asarray(material.baseColorTexture.convert("RGB")), checker())
    mr = np.asarray(material.metallicRoughnessTexture.convert("RGB"))
    np.testing.assert_array_equal(mr[:, :, 1], y)
    np.testing.assert_array_equal(mr[:, :, 2], x)
    log("synthetic_pbr_cpu", **stats)
