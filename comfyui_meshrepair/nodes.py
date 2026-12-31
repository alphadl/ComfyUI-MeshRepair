"""ComfyUI's conventional custom-node contract; no torch or model imports."""

from copy import deepcopy

from .core import demo_mesh, gate_mesh, process_mesh, report_json, save_report


CONTRACT = '{"require_closed": true}'
REPORT_SOCKET = "MESH_REPAIR_REPORT"


def _results(mesh, report):
    return mesh, report, report["status"], report_json(report)


class MeshRepairInspect:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "trimesh": ("TRIMESH",),
            "contract_json": ("STRING", {"default": CONTRACT, "multiline": True,
                "tooltip": "Mesh Repair acceptance checks and search budgets; all distances use mesh coordinates."}),
        }}

    RETURN_TYPES = ("TRIMESH", REPORT_SOCKET, "STRING", "STRING")
    RETURN_NAMES = ("trimesh", "report", "status", "report_json")
    FUNCTION = "inspect"
    CATEGORY = "Mesh Repair"
    DESCRIPTION = "Check a copy without editing geometry or appearance. Connect the report to Save Report, then Gate."

    def inspect(self, trimesh, contract_json=CONTRACT):
        return _results(*process_mesh(trimesh, contract_json))


class MeshRepairCleanup:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "trimesh": ("TRIMESH",),
            "operation": (["clean_and_orient", "clean", "orient"],),
            "contract_json": ("STRING", {"default": CONTRACT, "multiline": True}),
        }}

    RETURN_TYPES = ("TRIMESH", REPORT_SOCKET, "STRING", "STRING")
    RETURN_NAMES = ("trimesh", "report", "status", "report_json")
    FUNCTION = "cleanup"
    CATEGORY = "Mesh Repair"
    DESCRIPTION = (
        "Optional exact cleanup/orientation on a copy, followed by independent verification. "
        "BEFORE UV/texturing only: attributed meshes are rejected. No hole filling or component removal."
    )

    def cleanup(self, trimesh, operation="clean_and_orient", contract_json=CONTRACT):
        return _results(*process_mesh(trimesh, contract_json, operation))


class MeshRepairGate:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "trimesh": ("TRIMESH",),
            "report": (REPORT_SOCKET,),
            "allow_needs_review": ("BOOLEAN", {"default": False}),
            "review_note": ("STRING", {"default": "", "multiline": True}),
        }}

    RETURN_TYPES = ("TRIMESH", REPORT_SOCKET, "STRING", "STRING")
    RETURN_NAMES = ("trimesh", "report", "status", "report_json")
    FUNCTION = "gate"
    CATEGORY = "Mesh Repair"
    DESCRIPTION = "Stops failed results and stale reports. A documented review override keeps needs_review unchanged."

    def gate(self, trimesh, report, allow_needs_review=False, review_note=""):
        return _results(*gate_mesh(trimesh, report, allow_needs_review, review_note))


class MeshRepairSaveReport:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "report": (REPORT_SOCKET,),
            "filename_prefix": ("STRING", {"default": "mesh_report"}),
        }}

    RETURN_TYPES = (REPORT_SOCKET, "STRING", "STRING")
    RETURN_NAMES = ("report", "report_path", "status")
    FUNCTION = "save"
    CATEGORY = "Mesh Repair"
    OUTPUT_NODE = True
    DESCRIPTION = "Save JSON under ComfyUI/output/meshrepair. Feed its report output to Gate so evidence is saved before a blocked run."

    def save(self, report, filename_prefix="mesh_report"):
        import folder_paths
        path = save_report(report, folder_paths.get_output_directory(), filename_prefix)
        return {
            "ui": {"text": [f"{report['status']}: {path}"]},
            "result": (deepcopy(report), str(path), report["status"]),
        }


class MeshRepairDemoMesh:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "kind": (["dirty_closed_box", "open_box", "clean_closed_box"],),
        }}

    RETURN_TYPES = ("TRIMESH",)
    RETURN_NAMES = ("trimesh",)
    FUNCTION = "make"
    CATEGORY = "Mesh Repair/Examples"
    DESCRIPTION = "Tiny deterministic mesh to exercise checks without Hunyuan weights or a GPU."

    def make(self, kind="dirty_closed_box"):
        return (demo_mesh(kind),)


class MeshRepairAutoGLB:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "filename": ("STRING", {"default": "@demo",
                "tooltip": "Name of one static GLB in ComfyUI/input. @demo uses a small textured sample."}),
            "untangle": ("BOOLEAN", {"default": True,
                "tooltip": "Allow small local moves on copies to clear verified crossings."}),
            "fix_image_types": ("BOOLEAN", {"default": True,
                "tooltip": "Correct mismatched JPEG/PNG declarations without re-encoding the images."}),
        }}

    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("status", "geometry_path", "render_path", "report_path")
    OUTPUT_NODE = True
    FUNCTION = "repair"
    CATEGORY = "Mesh Repair"
    DESCRIPTION = (
        "Check a static GLB after export. Save reports under output/meshrepair. "
        "Only a verified ready pair returns geometry and render file paths."
    )

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # Both input contents and previous artifacts can change between queues.
        return float("nan")

    def repair(self, filename="@demo", untangle=True, fix_image_types=True):
        import folder_paths
        from .glb import repair_glb

        result = repair_glb(folder_paths.get_input_directory(), folder_paths.get_output_directory(),
                            filename, untangle, fix_image_types)
        return {"ui": {"text": list(result)}, "result": result}


NODE_CLASS_MAPPINGS = {
    "MeshRepairAutoGLB": MeshRepairAutoGLB,
    "MeshRepairInspect": MeshRepairInspect,
    "MeshRepairCleanup": MeshRepairCleanup,
    "MeshRepairGate": MeshRepairGate,
    "MeshRepairSaveReport": MeshRepairSaveReport,
    "MeshRepairDemoMesh": MeshRepairDemoMesh,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "MeshRepairAutoGLB": "Auto Repair GLB (Mesh Repair)",
    "MeshRepairInspect": "Inspect Mesh (Mesh Repair)",
    "MeshRepairCleanup": "Geometry Cleanup (Mesh Repair)",
    "MeshRepairGate": "Verified Mesh Gate (Mesh Repair)",
    "MeshRepairSaveReport": "Save Mesh Report",
    "MeshRepairDemoMesh": "Mesh Repair Demo Fixture",
}
