# Check a textured GLB in ComfyUI

A texture seam can look like a hole to a mesh checker. Two versions of the
same cat prompt show why it helps to look at the exported file before
deciding how to fix it.

## Run the examples

1. [Install the node pack](../README.md#install). Open the
   [one-node workflow](../templates/mesh_repair_glb.json) and click **Run**.
   The built-in `@demo` needs no model weights. Open the newest
   `output/meshrepair/glb_*/checked/report.html` and check for three
   crossing pairs before repair and zero afterwards.
2. Choose one of the public [3D Arena](https://huggingface.co/datasets/3d-arena/3d-arena)
   files below. Save it in `ComfyUI/input` under the given name. Using a
   different name for each cat avoids overwriting the other file.
3. Replace `@demo` with that name. Leave both switches on and run once.
   Look at the top-level `status` and `export_verified` in `report.json`.
   A successful queue entry means the node ran. The report tells you whether
   the output passed.

### Hunyuan3D-2.1

Download [the cat as 000.glb](https://huggingface.co/datasets/3d-arena/3d-arena/resolve/7ccea51c54a516056d45e089d0436b39dd7d8dd0/outputs/Hunyuan3D-2.1/a_cat.glb).
The node found 7,881 UV seam pairs and three pairs of crossing faces.
It moved five positions, keeping duplicate seam vertices together. The
verified result kept the original 40,000 triangles in the render copy,
along with the UVs, materials and embedded texture bytes. Use `render.glb`
to inspect appearance and `geometry.glb` to check the closed surface.

Run the same input with `untangle` off. The crossing check now blocks
delivery. The two path sockets stay empty. You can compare the reports
without changing the input file.

[096.glb](https://huggingface.co/datasets/3d-arena/3d-arena/resolve/7ccea51c54a516056d45e089d0436b39dd7d8dd0/outputs/Hunyuan3D-2.1/artificial_intelligence.glb)
shows why zero crossings alone is insufficient. The solver cleared all 74,
but one face turned 43.13° against a 30° limit. The result stays in
`needs_review`. Files prefixed with `review-` are for inspection only.
[See the shape limits and the 096 analysis](https://liamding.cc/mesh-repair-mcp/untangle/).

### TRELLIS.2-4B

Download [the other cat as 001.glb](https://huggingface.co/datasets/3d-arena/3d-arena/resolve/7ccea51c54a516056d45e089d0436b39dd7d8dd0/outputs/TRELLIS.2-4B/a_cat.glb).
Open `geometry_copy.blockers` in the JSON report. This file has
degenerate faces and grouping equal positions exposes non-manifold
geometry. The local solver cannot safely repair these defects.
Expect `needs_review` and empty geometry and render paths.

Try [the statue as 010.glb](https://huggingface.co/datasets/3d-arena/3d-arena/resolve/7ccea51c54a516056d45e089d0436b39dd7d8dd0/outputs/TRELLIS.2-4B/A_photograph_of_a_portrait_of_a_statue_of_a_pharaoh_wearing_steampunk_glasses.glb).
Reconstructing the seams is enough here. The output is `ready` with
`geometry_copy.untangle.status` equal to `not_needed`.

These examples use existing exports. They don't run the generators.
For a workflow before UV wrapping, see [Hunyuan3D mesh QA](hunyuan21.md).

## Use the API prompt

Edit `filename` in a copy of the [API graph](mesh_repair_glb_api.json).
Send the graph as the `prompt` field of a ComfyUI `POST /api/prompt` request.
When the job finishes, fetch `GET /api/history/{prompt_id}` and read
`outputs["1"].text` from the entry keyed by that prompt ID.
It contains four strings in order.

| Index | Field | Use |
| --- | --- | --- |
| 0 | `status` | Require `ready` for automated use. |
| 1 | `geometry_path` | Use the closed copy for geometry checks. |
| 2 | `render_path` | Review appearance with the texture and materials. |
| 3 | `report_path` | Read the JSON on the ComfyUI host. |

The paths are local to the host. Use these exact paths for downstream steps.
The node returns empty strings in slots 1 and 2 whenever the pair is withheld.

## Repeat the comparison

The [0.14.1 Auto MCP run](https://github.com/alphadl/mesh-repair-mcp/blob/v0.14.1/benchmarks/generated/auto-glb.md)
covers 100 pinned inputs. It produced 56 verified pairs, including 20
already closed inputs, 25 seam reconstructions and 11 local repairs.
The remaining 44 needed review. The 12 crossing cases were used to develop
the solver. This comparison measures reproducibility on those files.

From a checkout of this node pack, point the following command at the
[original inputs](https://github.com/alphadl/mesh-repair-mcp/blob/v0.14.1/benchmarks/generated/results.json)
named `000.glb` through `099.glb` and the
[ledger](https://github.com/alphadl/mesh-repair-mcp/blob/v0.14.1/benchmarks/generated/auto-glb-0.14.1.json).

```sh
python tests/replay_glb.py /path/to/originals /path/to/auto-glb-0.14.1.json
```

The node pack's 0.3.0 file adapter matched all 100 verdicts, blocker lists
and 115 GLB digests on Linux CPU with Python 3.12, NumPy 2.6.0, SciPy 1.18.1
and libigl 2.6.3. This includes two review files and a render-only correction.
The offline test calls the Python adapter directly and removes temporary files
after each case. The [browser test](../tests/comfy_frontend.py) separately
checks the bundled demo in the ComfyUI frontend.
