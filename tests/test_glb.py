"""Run the GLB workflow against real textured files with no network or GPU."""

import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

from agentic_mesh.glb_demo import textured_sample
from mesh_repair_advanced.glb_io import encode, parse

from comfyui_meshrepair.glb import _outputs, repair_glb
from comfyui_meshrepair.nodes import NODE_CLASS_MAPPINGS


class AutoGLBTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        self.inputs, self.out = self.root / "input", self.root / "output"
        self.inputs.mkdir()

    def test_bundled_prompt_preserves_texture_and_resolves_real_crossings(self):
        root = Path(__file__).resolve().parents[1]
        api = json.loads((root / "examples/mesh_repair_glb_api.json").read_bytes())["1"]
        ui = json.loads((root / "templates/mesh_repair_glb.json").read_bytes())["nodes"][0]
        node = NODE_CLASS_MAPPINGS[api["class_type"]]
        self.assertEqual(ui["type"], api["class_type"])
        self.assertEqual(ui["widgets_values"], [api["inputs"][key] for key in node.INPUT_TYPES()["required"]])
        host = types.SimpleNamespace(get_input_directory=lambda: self.inputs,
                                     get_output_directory=lambda: self.out)
        previous = sys.modules.get("folder_paths")
        sys.modules["folder_paths"] = host
        try:
            result = getattr(node(), node.FUNCTION)(**api["inputs"])
        finally:
            if previous is None:
                del sys.modules["folder_paths"]
            else:
                sys.modules["folder_paths"] = previous
        status, geometry, render, report = result["result"]
        self.assertEqual(result["ui"]["text"], list(result["result"]))
        self.assertEqual(status, "ready")
        folder = Path(report).parent
        self.assertTrue(folder.is_relative_to(self.out / "meshrepair"))
        self.assertTrue((folder / "report.html").is_file())
        data = json.loads(Path(report).read_bytes())
        self.assertIs(data["export_verified"], True)
        self.assertEqual(geometry, data["output_path"])
        self.assertEqual(render, data["render_path"])
        pair = data["geometry_copy"]
        self.assertEqual(pair["verification"]["status"], "ready")
        changes = pair["untangle"]
        self.assertEqual((changes["before_pairs"], changes["after_pairs"]), (3, 0))
        self.assertTrue(changes["metrics"]["passes"] and changes["cgal_clear"])
        source = parse(textured_sample(crossing=True))
        saved = parse(Path(render).read_bytes())
        for key in ("materials", "images", "textures"):
            self.assertEqual(source.header[key], saved.header[key])
        self.assertEqual(source.parts[0].attrs["TEXCOORD_0"].tobytes(),
                         saved.parts[0].attrs["TEXCOORD_0"].tobytes())
        self.assertEqual(source.parts[0].faces.tobytes(), saved.parts[0].faces.tobytes())
        view = source.header["bufferViews"][source.header["images"][0]["bufferView"]]
        start = view["byteOffset"]
        block = slice(start, start + view["byteLength"])
        self.assertEqual(bytes(source.binary[block]), bytes(saved.binary[block]))

    def test_cannot_publish_an_intersection_with_solver_off(self):
        source = self.inputs / "crossing.glb"
        original = textured_sample(crossing=True)
        source.write_bytes(original)
        result = repair_glb(self.inputs, self.out, source.name, untangle=False)
        self.assertEqual(result[:3], ("failed", "", ""))
        self.assertFalse(json.loads(Path(result[3]).read_bytes())["export_verified"])
        fixed = repair_glb(self.inputs, self.out, source.name)
        self.assertEqual(fixed[0], "ready")
        self.assertNotEqual(result[3], fixed[3])
        self.assertEqual(source.read_bytes(), original)

    def test_image_type_correction_is_separate_from_pair_approval(self):
        path = self.inputs / "asset.glb"
        for seam in (False, True):
            asset = parse(textured_sample(seam=seam))
            asset.header["images"][0]["mimeType"] = "image/jpeg"
            path.write_bytes(encode(asset.header, bytes(asset.binary)))
            blocked = repair_glb(self.inputs, self.out, path.name, fix_image_types=False)
            self.assertEqual(blocked[:3], ("needs_review", "", ""))
            checked = repair_glb(self.inputs, self.out, path.name)
            data = json.loads(Path(checked[3]).read_bytes())
            self.assertEqual(data["geometry_copy"]["render"]["image_types_fixed"], 1)
            if seam:
                self.assertEqual(checked[0], "ready")
            else:
                self.assertTrue(data["geometry_copy"]["render_path"])
                self.assertEqual(checked[:3], ("needs_review", "", ""))

    def test_artifact_and_verdict_drift_stop_the_handoff(self):
        path = self.inputs / "seam.glb"
        path.write_bytes(textured_sample(seam=True))
        _, geometry, render, report = repair_glb(self.inputs, self.out, path.name)
        directory = Path(report).parent
        result = json.loads(Path(report).read_bytes())
        with self.assertRaisesRegex(ValueError, "saved Auto"):
            _outputs(dict(result, export_verified=False), path, directory)
        Path(render).write_bytes(Path(geometry).read_bytes())
        with self.assertRaisesRegex(ValueError, "render file"):
            _outputs(result, path, directory)

    def test_refuse_paths_and_untrusted_switches(self):
        bad = ("../a.glb", "/a.glb", "a/b.glb", r"a\b.glb", "C:a.glb", "CON.glb",
               "a.glb:stream.glb", "nonexistent.glb", "x.gltf", None, "a\0.glb")
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                repair_glb(self.inputs, self.out, value)
        with self.assertRaises(ValueError):
            repair_glb(self.inputs, self.out, "@demo", untangle="false")
        self.assertFalse(self.out.exists())

    def test_refuse_input_and_output_links(self):
        source = self.root / "outside.glb"
        source.write_bytes(textured_sample(seam=True))
        try:
            (self.inputs / "alias.glb").symlink_to(source)
        except OSError:
            self.skipTest("Symlink creation unavailable")
        with self.assertRaises(ValueError):
            repair_glb(self.inputs, self.out, "alias.glb")
        self.out.mkdir()
        (self.out / "meshrepair").symlink_to(self.inputs, target_is_directory=True)
        with self.assertRaises(ValueError):
            repair_glb(self.inputs, self.out, "@demo")
        self.assertEqual(len(list(self.inputs.iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
