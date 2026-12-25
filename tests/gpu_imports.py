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

# Optional native CUDA rasterization and C++ inpainting are checked on GPU separately.
