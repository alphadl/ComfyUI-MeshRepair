# ComfyUI Mesh Repair

Already have a textured GLB? **Auto Repair GLB** checks it for local
self-intersections and tries a small repair on a copy. It keeps the original
file and saves a report. [Try the workflow](templates/mesh_repair_glb.json)
or [compare two real cat exports](examples/textured_glb.md).

Still generating a mesh? The `TRIMESH` workflow checks the shape before UV wrapping
in Hunyuan3D. It can inspect a mesh, clean a copy and check it
against a geometry contract before the next step.

The repair and verification engine is
[Mesh Repair MCP](https://github.com/alphadl/mesh-repair-mcp), called directly
through its Python API. An MCP client, network service, model weights, GPU and
Blender are not needed for these nodes.

## Install

ComfyUI-Manager merged the [catalog entry in PR #3797](https://github.com/Comfy-Org/ComfyUI-Manager/pull/3797)
in [`ee7fd26`](https://github.com/Comfy-Org/ComfyUI-Manager/commit/ee7fd26a7a60a1f7d8d7f45a828e1735ee86addc).
Search for **ComfyUI Mesh Repair** in an up-to-date Manager catalog.

Find the node pack on
[Comfy Registry](https://registry.comfy.org/publishers/alphadl/nodes/comfyui-meshrepair)
under publisher `alphadl`. With Comfy CLI configured for your ComfyUI installation:

```sh
comfy node install comfyui-meshrepair
```

For manual installation, clone this repository into your ComfyUI `custom_nodes` directory, install
`requirements.txt` with **the Python used by ComfyUI**, then restart ComfyUI.

```sh
git clone https://github.com/alphadl/ComfyUI-MeshRepair.git ComfyUI/custom_nodes/ComfyUI-MeshRepair
python -m pip install -r ComfyUI/custom_nodes/ComfyUI-MeshRepair/requirements.txt
```

For ComfyUI Windows Portable, run from its root:

```powershell
python_embeded\python.exe -m pip install -r ComfyUI\custom_nodes\ComfyUI-MeshRepair\requirements.txt
```

This checkout requires `mesh-repair-mcp[untangle]==0.14.1`, `trimesh>=4.4.2,<5`
and `pillow>=11.2`. The extra installs SciPy, libigl and threadpoolctl for the
local solver. When updating from [an older version](CHANGELOG.md), update the
node pack and its dependencies together, then restart ComfyUI. For a manual
install, rerun the requirements command above. The nodes never install
packages at runtime.

**NumPy 2 and older installations.** If a workflow reports that `ptp` was
removed from `ndarray`, an older trimesh may still be installed. Registry
0.1.1 allowed trimesh 4.0.0. Run this with ComfyUI's Python and restart
ComfyUI. You can keep your current NumPy version.

```sh
python -m pip install "trimesh>=4.4.2,<5"
```

## Repair a textured GLB

1. Open [mesh_repair_glb.json](templates/mesh_repair_glb.json) in ComfyUI.
   Leave `filename` set to `@demo` and click **Run**. This example uses two
   small textured shells that intersect in three triangle pairs.
2. Open the latest `output/meshrepair/glb_*/checked/report.html`. The demo
   should go from three crossings to zero. Each run gets a fresh folder.
3. Copy a static GLB into ComfyUI's input directory. Replace `@demo` with its
   file name, such as `cat.glb`, and run again. Subfolders, links and absolute
   paths are refused. Use the original GLB so the node can read UVs and image
   bytes directly.

**Auto Repair GLB** returns four strings. `status` gives the Auto verdict.
Only a verified `ready` pair fills `geometry_path` (closed geometry for checks)
and `render_path` (the copy with materials and textures). A `failed` or
`needs_review` result leaves both empty, including when a separate review
file exists. `report_path` points to the JSON beside the HTML report. A
completed ComfyUI job can still need review.

Turn off `untangle` to disallow local vertex moves. Turn off `fix_image_types`
to keep the original image declarations. When enabled, this option verifies
embedded JPEG and PNG images before correcting a mismatched type. It never
re-encodes the texture. Surface edits can still change the rendered pixels.

The file node handles a [limited set of static GLBs](https://github.com/alphadl/mesh-repair-mcp/blob/v0.14.1/docs/glb.md)
up to 256 MiB. It makes no printability or appearance guarantee. It doesn't
take a TRIMESH contract or a manual override. See the [API prompt](examples/mesh_repair_glb_api.json)
and [Hunyuan3D and TRELLIS.2 examples](examples/textured_glb.md).

## TRIMESH nodes

| Node | Behavior |
| --- | --- |
| **Inspect Mesh** | Checks triangle topology, intersections and the supplied contract. Returns an independent copy including its copyable appearance attributes. |
| **Geometry Cleanup** | Explicit optional exact cleanup and/or face orientation; verifies the candidate again. Accepts only meshes without UVs, textures, colors or custom vertex/face attributes. |
| **Save Mesh Report** | Saves JSON to `ComfyUI/output/meshrepair/` using a unique filename. Its report output can feed Gate so a failed run still has saved evidence. |
| **Verified Mesh Gate** | Requires a report matching the connected mesh. Blocks `failed`; blocks `needs_review` unless explicitly allowed with a review note. |
| **Mesh Repair Demo Fixture** | Creates a small clean, dirty or open box to try the nodes without generation models. |

Inspect, Cleanup and Gate return the status and full report as `STRING`
sockets. The report contains before/after measurements, accepted or rejected
actions, verification coverage, search limits, fingerprints and review reasons.

### Vertex checks

Inspect and Cleanup report the output geometry in `vertex_links`. The
`indexed` view uses the TRIMESH vertex IDs. The `positions` view groups
exactly equal XYZ coordinates in memory. No vertex is welded or moved.
Both views count non-manifold vertices on nonzero-area triangles.
Two closed boxes touching at one corner can have zero boundary and
overfull edges in both views, yet go from zero to one non-manifold vertex.
See [the example](https://liamding.cc/mesh-repair-mcp/verification/#vertex-links).

A null count means the check was incomplete. A positive or incomplete
count requires review even if the upstream checks pass. Failed checks stay
failed. Gate recomputes the vertex counts on its input. Rerun Inspect or
Cleanup to regenerate older reports before using Gate.

## TRIMESH workflow

Load [`templates/mesh_repair_demo.json`](templates/mesh_repair_demo.json) for a
model-free example. It creates a box with a duplicate face and an unused vertex,
then saves the original and cleaned reports. Removing the duplicate changes
the triangle count. Shape preservation is sampled, so this example still
produces **needs_review**.

The [Chrome test](.github/workflows/comfy-frontend.yml) loads this file in the
ComfyUI 0.50.0 frontend and clicks **Run**. It compares the submitted five-node
graph with the API example and verifies the original and cleaned reports.
[Recorded run with Mesh Repair MCP 0.7.1](https://github.com/alphadl/ComfyUI-MeshRepair/actions/runs/51804027903).

For Hunyuan3D, insert the nodes **after shape generation/postprocessing and
before UV wrapping/texturing**:

1. Connect the generated `TRIMESH` to Inspect, or to Geometry Cleanup if you want
   its specific operations.
2. Connect the mesh and report to Gate, routing the report through Save Report
   first if you want evidence saved before a blocked run.
3. Connect Gate's mesh output to the existing UV wrapping, paint or export node.
4. If the result needs review, inspect the JSON and mesh. Only then enable the
   override and record what you reviewed. Save Gate's report output to retain
   that decision. Its status remains `needs_review`.

[`templates/hunyuan21_mesh_qa.json`](templates/hunyuan21_mesh_qa.json) is an
opt-in example for
[visualbruno/ComfyUI-Hunyuan3d-2-1](https://github.com/visualbruno/ComfyUI-Hunyuan3d-2-1).
It has the wrapper's generation prerequisites; choose an input image and your
installed checkpoints. It uses Inspect, a saved report and Gate before UV wrapping
and export.
The source workflow and tested scope are documented in
[`examples/hunyuan21.md`](examples/hunyuan21.md).

## TRIMESH acceptance contract and scope

`contract_json` is validated by Mesh Repair MCP. The default requires a closed
mesh. For an intentionally open surface, use `{"require_closed": false}`.
An optional design contract can assert topology without guessing design intent:

```json
{
  "require_closed": true,
  "expected_components": 1,
  "expected_genus": 1,
  "expected_euler_characteristic": 0
}
```

This describes one closed surface with one handle, such as a collar with a
through-bore. Set the contract to your intended object; it is not a universal
quality preset. Dimensions and tolerances use the input mesh's coordinate
units. Search budgets such as `max_tests` and `max_broadphase_tests` can also be
specified using the upstream
[verification options](https://github.com/alphadl/mesh-repair-mcp/blob/main/docs/tools.md).

| Status | Meaning |
| --- | --- |
| `ready` | Declared geometry checks passed within the reported methods and limits. |
| `needs_review` | A required observation is incomplete, or a review reason remains. A smaller search budget may produce this result even for a valid mesh. |
| `failed` | A contract check failed or a requested repair was rejected/failed. Gate never overrides this. |

Removing only unused vertices can produce `ready`
even when the mesh fingerprint changes. Cleanup compares the candidate against
the original. Exact equality requires matching coordinates, winding and
multiplicity for every triangle. Vertex labels and face order can differ.
Set `max_surface_distance` and `max_normal_angle_degrees` to `0` to request
both checks. Look for `exact_pass: true` and `coverage: "exact_oriented_triangles"`
in the corresponding checks under `evidence.verification.checks`.

An accepted operation or a passing sample alone cannot authorize delivery.
Inspect has no reference mesh, so these deviation limits require review there.
Incomplete intersection or thickness checks still require review, even with
exact surface evidence. Gate uses `evidence.delivery.status` and checks the
report against the connected mesh. Save Report and Gate also check the
upstream evidence checksum for accidental edits.

Cleanup removes exact duplicate/zero-area faces, exact duplicate vertices and
unused vertices, and can orient face winding. It does not fill holes, infer
which components should be deleted, remove inner shells, remesh or decimate.
It recomputes normals. Run it before adding appearance attributes. Geometry
Cleanup does not transfer UVs, textures, colors or custom attributes through edits.
Inspection can check an attributed mesh without altering it. Each input must
be one `trimesh.Trimesh`, not a scene, file path or rigged asset.

Verification uses floating-point predicates and bounded searches. A ready
result is not a printability, exact-geometry, thickness, texture-quality or
manufacturing certificate. This CPU adapter limits each input to one million
vertices and one million faces; large meshes may exhaust verification budgets
and correctly remain `needs_review`.

## Run the geometry demo and tests

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python examples/run_geometry_demo.py --output demo-output
```

The demo requires a new output directory. It saves the original/candidate PLY,
before/after reports, an explicit fixture review decision and a real reopened
mesh check. Tests exercise actual repair, source preservation, a designed bore,
multiple components, attribute rejection, incomplete searches, stale reports,
node contracts and safe report filenames. GLB tests cover texture readback,
artifact changes, blocked output paths, image type correction and the two
solver settings. [Repeat the 100-file comparison](examples/textured_glb.md#repeat-the-comparison)
to check the file adapter against the upstream MCP results.

[Registry CPU tests](https://github.com/alphadl/ComfyUI-MeshRepair/actions/runs/51748228779)
covered both a fresh 0.1.1 install and an upgrade from 0.1.0 to 0.1.1 with
Mesh Repair MCP **0.7.1**. All five nodes loaded. Seven queue cases per
install checked cleanup, saved evidence, review decisions and stale reports.

Earlier model-free API prompt and gate cases ran with Mesh Repair MCP **0.7.0** on a real
ComfyUI **0.50.0 CPU** server (commit `0044fea85e9e7d1bfadddbcae4140d52c21fbdcc`).
An unused-vertex cleanup passed Gate with exact evidence. Limiting the
intersection search on the same input blocked Gate. A failed open box
stayed blocked, and an explicit review override on the duplicate-face demo
kept `needs_review` in the saved report.

The [Hunyuan3D-2.1 checks](examples/hunyuan21.md#reproduce-the-cpu-checks)
queue the wrapper's UV and export nodes on CPU. They verify blocked cases,
reopen successful GLBs and compare geometry, UVs and synthetic texture pixels.
[The CPU run](https://github.com/alphadl/ComfyUI-MeshRepair/actions/runs/51803722565)
includes a connected 24-triangle patch from a pinned 3D Arena output. A separate
[preflight](https://github.com/alphadl/ComfyUI-MeshRepair/actions/runs/51803722564)
checks dependency imports, model metadata and conversion of synthetic PBR maps.
These CPU checks do not generate a new shape or texture with model weights.
Separate [GPU instructions](examples/hunyuan21.md#optional-shape-and-texture-inference)
cover actual model inference and label any ungated baseline explicitly.

## Contributing

Include a small reproducible mesh or fixture and the contract that expresses
the intended result. Keep unknown and failed verdicts visible. A new repair
operation must preserve the input and document attribute handling. Run the
tests above and add a regression test for a changed decision or geometry path.

## Registry publishing

This repository is usable as a git-installed ComfyUI node pack. Its Registry
publisher is [alphadl](https://registry.comfy.org/publishers/alphadl).
The **Publish to Comfy Registry** Actions workflow runs the portable tests and
publishes the checked-out version only when manually dispatched on `main`.
It needs the publisher's key in the repository secret `REGISTRY_ACCESS_TOKEN`;
never commit a key. See the [official publishing guide](https://docs.comfy.org/registry/publishing).
See [publishing runs](https://github.com/alphadl/ComfyUI-MeshRepair/actions/workflows/publish-registry.yml)
for the source revision and test results of each release.
