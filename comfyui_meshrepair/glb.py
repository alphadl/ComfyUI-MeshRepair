"""File adapter for the core's static GLB Auto workflow."""

from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath
from tempfile import mkdtemp

from .core import report_directory


def _input_file(input_directory, filename):
    # Only the host controls the directory. Reject drive letters, alternate
    # streams, reserved Windows devices and either platform's separators.
    if (not isinstance(filename, str) or any(c in filename for c in "/\\:\0")
            or Path(filename).suffix.lower() != ".glb"
            or PureWindowsPath(filename).is_reserved()):
        raise ValueError("Use a .glb filename in ComfyUI/input, without a directory")
    root = Path(input_directory).resolve(strict=True)
    source = root / filename
    if source.is_symlink() or not source.is_file() or source.resolve().parent != root:
        raise ValueError("Expected a regular GLB in ComfyUI/input, without symlinks")
    return source


def _sha256(path):
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _outputs(result, source, folder):
    """Never substitute a review file or a render-only correction for a pair."""
    path = folder / "report.json"
    report = json.loads(path.read_bytes())
    keys = ("status", "export_verified", "output_path", "render_path",
            "output_sha256", "render_sha256", "input_sha256")
    if (any(report[key] != result[key] for key in keys)
            or report["input_sha256"] != _sha256(source)):
        raise ValueError("The saved Auto result does not match this run")
    status = report["status"]
    if status in {"needs_review", "failed"}:
        return status, "", "", str(path)

    pair = report["geometry_copy"]
    render = pair["render"]
    if not (status == pair["status"] == pair["verification"]["status"] == "ready"
            and report["export_verified"] is True and pair["blockers"] == []
            and render["texture_bytes_equal"] is True and render["materials_equal"] is True
            and render["render_indices_equal"] is True and render["image_mime_mismatches"] == 0):
        raise ValueError("Auto did not verify a deliverable GLB pair")
    for name, key in (("geometry", "output"), ("render", "render")):
        artifact = folder / (name + ".glb")
        if (artifact.is_symlink() or not artifact.is_file()
                or str(artifact) != pair[name + "_path"] or str(artifact) != report[key + "_path"]
                or not _sha256(artifact) == pair[name + "_sha256"] == report[key + "_sha256"]):
            raise ValueError(f"Auto {name} file is missing or changed")
    return status, report["output_path"], report["render_path"], str(path)


def repair_glb(input_directory, output_directory, filename, untangle=True, fix_image_types=True):
    """Use the original GLB bytes, bypassing TRIMESH import/export entirely."""
    from mesh_repair_advanced.auto_repair import auto_repair

    if type(untangle) is not bool or type(fix_image_types) is not bool:
        raise ValueError("untangle and fix_image_types must be booleans")
    source = None if filename == "@demo" else _input_file(input_directory, filename)
    run = Path(mkdtemp(prefix="glb_", dir=report_directory(output_directory)))
    if source is None:
        from agentic_mesh.glb_demo import textured_sample

        source = run / "crossing.glb"
        with source.open("xb") as stream:
            stream.write(textured_sample(crossing=True))
    folder = run / "checked"
    result = auto_repair(source, output_dir=folder, geometry_copy=True,
                         untangle=untangle, fix_image_types=fix_image_types)
    return _outputs(result, source, folder)
