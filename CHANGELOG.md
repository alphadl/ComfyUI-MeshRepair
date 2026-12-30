# Changelog

## 0.2.0

- Use Mesh Repair MCP 0.12.0 for the nodes and test environments.
- Report indexed and exact-position vertex links for TRIMESH outputs. Recheck them at Gate. Existing node sockets are unchanged.
- Regenerate 0.1.x reports before gating. The new report includes required vertex evidence.

## 0.1.2

- Require trimesh 4.4.2 or later in the 4.x series. Older installations using trimesh 4.0.0 could fail on NumPy 2 when creating a demo mesh or setting vertices.
- Test dependency upgrades with NumPy 1 and 2. Core requirements, sockets and report formats are unchanged.

## 0.1.1

- Require Mesh Repair MCP 0.7.x. Cleanup can verify zero surface and face-normal deviation when the oriented triangles match exactly, including multiplicity.
- Check the reference fingerprint, event count and evidence checksum before saving a report or passing Gate. Sampled deviation checks with no observed violations still require review. Manual approval retains the original verdict.
- Keep the existing node sockets and report format. The duplicate-face demo still requires review.
- Document the merged ComfyUI-Manager catalog entry and the upgrade steps for 0.1.0 users.

## 0.1.0

- Published the initial [Registry package](https://github.com/alphadl/ComfyUI-MeshRepair/actions/runs/51389072427) with inspection, cleanup, saved reports, a geometry-bound gate and a demo fixture.
