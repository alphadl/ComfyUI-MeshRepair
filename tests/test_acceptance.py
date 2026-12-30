"""Exercise the reference checks through real nodes and serialized reports."""

from copy import deepcopy
import json
import tempfile
import unittest

import numpy as np
import trimesh

from comfyui_meshrepair.core import demo_mesh, save_report
from comfyui_meshrepair.nodes import MeshRepairCleanup, MeshRepairGate, MeshRepairInspect


STRICT = {"require_closed": True, "max_surface_distance": 0, "max_normal_angle_degrees": 0}


def equivalent_box(split=False):
    box = demo_mesh("clean_closed_box")
    faces = box.faces.copy()
    extra = box.vertices[faces[0, 0]] if split else [0.125, 0.25, 0.375]
    if split:
        faces[0, 0] = len(box.vertices)
    return trimesh.Trimesh(vertices=np.vstack([box.vertices, extra]), faces=faces, process=False)


class AcceptanceTests(unittest.TestCase):
    def test_exact_cleanup_with_changed_fingerprint_survives_json_and_gate(self):
        contract = json.dumps(dict(STRICT, max_distance_tests=1))
        for split in (False, True):
            with self.subTest(split=split), tempfile.TemporaryDirectory() as directory:
                source = equivalent_box(split)
                vertices, faces = source.vertices.copy(), source.faces.copy()
                output, report, status, text = MeshRepairCleanup().cleanup(source, "clean_and_orient", contract)
                self.assertEqual(status, "ready")
                self.assertEqual(report["report_type"], "comfyui-meshrepair/2")
                self.assertEqual(report["vertex_links"]["positions"]["nonmanifold_vertices"], 0)
                self.assertIs(report["source_geometry_unchanged"], True)
                self.assertNotEqual(report["input_fingerprint"], report["fingerprint"])
                self.assertEqual(len(output.vertices), 8)
                shape = report["events"][0]["shape_change"]
                self.assertIs(shape["sampled"], False)
                self.assertIs(shape["measurement_valid"], True)
                saved = json.loads(save_report(report, directory).read_text(encoding="utf-8"))
                self.assertEqual(saved, json.loads(text))
                evidence = saved["evidence"]
                self.assertEqual(evidence["reference_fingerprint"], report["input_fingerprint"])
                self.assertEqual(evidence["delivery"]["status"], status)
                verification = evidence["verification"]
                metrics = verification["metrics"]["surface_distance"]
                self.assertEqual(metrics["triangles_compared"], 12)
                self.assertTrue(all(d["samples_tested"] == 0 for d in metrics["directions"]))
                self.assertEqual((metrics["max_distance"], metrics["normal_max_angle_degrees"]), (0, 0))
                for name in ("surface_distance", "normal_deviation"):
                    check = verification["checks"][name]
                    self.assertEqual(check["coverage"], "exact_oriented_triangles")
                    self.assertEqual(check["status"], "pass")
                    self.assertIs(check["exact_pass"], True)
                    self.assertIs(check["sampled_pass"], False)
                accepted, decision, verdict, _ = MeshRepairGate().gate(output, saved)
                self.assertEqual(verdict, "ready")
                self.assertIs(decision["gate"]["manual_review_override"], False)
                with self.assertRaisesRegex(ValueError, "different geometry"):
                    MeshRepairGate().gate(source, saved)
                accepted.vertices[0] += 1
                np.testing.assert_array_equal(source.vertices, vertices)
                np.testing.assert_array_equal(source.faces, faces)

    def test_removing_a_duplicate_face_only_gives_sampled_evidence(self):
        output, report, status, _ = MeshRepairCleanup().cleanup(demo_mesh(), "clean", json.dumps(STRICT))
        self.assertEqual(status, "needs_review")
        for name in ("surface_distance", "normal_deviation"):
            check = report["evidence"]["verification"]["checks"][name]
            self.assertEqual(check["status"], "unknown")
            self.assertIs(check["sampled_pass"], True)
            self.assertIs(check["exact_pass"], False)
        with self.assertRaisesRegex(ValueError, "needs_review"):
            MeshRepairGate().gate(output, report)
        _, decision, verdict, _ = MeshRepairGate().gate(output, report, True, "Reviewed duplicate removal")
        self.assertEqual(verdict, "needs_review")
        self.assertEqual(decision["evidence"], report["evidence"])

    def test_exact_reference_does_not_clear_other_checks(self):
        for option, check, expected in [
            ({"max_broadphase_tests": 1}, "self_intersections", "needs_review"),
            ({"min_thickness": 0.1}, "minimum_thickness", "needs_review"),
            ({"expected_genus": 1}, "genus", "failed"),
        ]:
            with self.subTest(check=check):
                output, report, status, _ = MeshRepairCleanup().cleanup(
                    equivalent_box(), "clean", json.dumps({**STRICT, **option}))
                checks = report["evidence"]["verification"]["checks"]
                self.assertIs(checks["surface_distance"]["exact_pass"], True)
                self.assertEqual(checks[check]["status"], "fail" if expected == "failed" else "unknown")
                self.assertEqual(status, expected)
                with self.assertRaisesRegex(ValueError, expected):
                    MeshRepairGate().gate(output, report)
                if expected == "failed":
                    with self.assertRaisesRegex(ValueError, "failed"):
                        MeshRepairGate().gate(output, report, True, "Reviewed")

    def test_inspect_without_reference_and_reversed_winding(self):
        box = demo_mesh("clean_closed_box")
        output, report, status, _ = MeshRepairInspect().inspect(box, json.dumps(STRICT))
        self.assertEqual(status, "needs_review")
        self.assertEqual(report["evidence"]["verification"]["checks"]["reference_constraints"]["status"], "unknown")
        with self.assertRaisesRegex(ValueError, "needs_review"):
            MeshRepairGate().gate(output, report)
        box.faces[0] = box.faces[0, ::-1]
        output, report, status, _ = MeshRepairCleanup().cleanup(box, "orient", json.dumps(STRICT))
        self.assertEqual(status, "failed")
        normal = report["evidence"]["verification"]["checks"]["normal_deviation"]
        self.assertIs(normal["exact_pass"], False)
        self.assertEqual(normal["status"], "fail")
        with self.assertRaisesRegex(ValueError, "failed"):
            MeshRepairGate().gate(output, report, True, "Reviewed")

    def test_gate_rejects_edited_evidence_and_missing_input_guards(self):
        output, report, _, _ = MeshRepairCleanup().cleanup(equivalent_box(), "clean", json.dumps(STRICT))
        for key, value in (("input_fingerprint", report["fingerprint"]),
                           ("source_geometry_unchanged", False), ("events", [])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                MeshRepairGate().gate(output, {**report, key: value})
        partial = deepcopy(report)
        partial["evidence"]["verification"]["checks"].pop("normal_deviation")
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            MeshRepairGate().gate(output, partial)
        inconsistent = deepcopy(report)
        inconsistent["evidence"]["verification"]["checks"]["surface_distance"]["sampled_pass"] = True
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            MeshRepairGate().gate(output, inconsistent)
        output, sampled, _, _ = MeshRepairCleanup().cleanup(demo_mesh())
        sampled["status"] = sampled["evidence"]["delivery"]["status"] = "ready"
        sampled["evidence"]["delivery"]["review_reasons"].clear()
        with self.assertRaises(ValueError):
            MeshRepairGate().gate(output, sampled, True, "Reviewed")
