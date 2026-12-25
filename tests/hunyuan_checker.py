"""CI-only texture fixture copied into an isolated ComfyUI checkout."""
import numpy as np
from PIL import Image
import trimesh


def checker():
    colors = np.array([[29, 69, 197], [255, 204, 38]], dtype=np.uint8)
    return colors[(np.indices((16, 16)) // 4).sum(axis=0) % 2]


class TestAttachChecker:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"mesh": ("TRIMESH",)}}

    RETURN_TYPES = ("TRIMESH",)
    FUNCTION = "attach"
    CATEGORY = "Integration tests"

    def attach(self, mesh):
        out = mesh.copy()
        uv = np.array(mesh.visual.uv, copy=True)
        out.visual = trimesh.visual.TextureVisuals(uv=uv, image=Image.fromarray(checker()))
        return (out,)


NODE_CLASS_MAPPINGS = {"MeshRepairTestAttachChecker": TestAttachChecker}
