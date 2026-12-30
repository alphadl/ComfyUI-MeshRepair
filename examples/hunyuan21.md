# Hunyuan3D-2.1 geometry QA example

Use this optional workflow with
[visualbruno/ComfyUI-Hunyuan3d-2-1](https://github.com/visualbruno/ComfyUI-Hunyuan3d-2-1)
and ComfyUI Mesh Repair installed. It follows the wrapper's shape-generation
path, then places an inspection and evidence gate before UV wrapping and export.

## Run in ComfyUI

1. Install the Hunyuan wrapper and its existing model/runtime dependencies.
2. Install ComfyUI Mesh Repair and its `requirements.txt`, then restart ComfyUI.
3. Load `templates/hunyuan21_mesh_qa.json`.
4. Choose an image in Load Image with Transparency and select your installed
   shape and VAE checkpoints. The saved checkpoint names are examples.
5. Queue the workflow. Read the JSON under `output/meshrepair/`. Gate blocks
   failed or uncertain results before UV wrapping. If manual review justifies
   continuing a `needs_review` result, enable its explicit override and fill in
   the review note; the verdict stays `needs_review`.

The graph is:

`Image + shape model + VAE → generated mesh → existing postprocess → Inspect → Gate → UV wrap → export`

Save Report lies on the report-to-Gate dependency so that evidence is written
before a blocked gate. A second report node records the gate decision when it
passes. Geometry Cleanup can replace Inspect if its exact cleanup/orientation
operations are desired, keeping the same four output sockets. It rejects
attributed inputs and must remain before UV/texturing.

The default acceptance contract only requires closed triangle geometry. It does
not assert a component count or genus that may be wrong for the generated
object. Change the contract when design intent is known. The verifier's bounded
intersection search may be incomplete on large meshes; that produces
`needs_review`, not a fabricated success.

## Compatibility and validation scope

The wrapper node names and sockets were checked against commit
`b93761b8c1d48e92d58280fe286d023603df71f7`. This example uses the registered
`Hy3D21MeshGenerator` name and the export node's current three outputs. It does
not require the Meshlib decimator used by some other wrapper examples.

Validate the graph and the included API prompt against a wrapper checkout:

```sh
python examples/validate_workflows.py --hunyuan-node-source ../ComfyUI-Hunyuan3d-2-1/nodes.py
```

This checks registered names, required API inputs, socket types and reciprocal
links. The model-free geometry demo separately exercises the Mesh Repair
nodes and reopens the saved mesh.

## Reproduce the CPU checks

The [CPU workflow](../.github/workflows/hunyuan-queue.yml) starts a disposable
ComfyUI 0.50.0 server on loopback. It queues the wrapper's actual UV and GLB
nodes with xatlas 0.0.11 and mesh-repair-mcp 0.12.0. The clean box must pass.
An open box, a deliberately tiny intersection budget and a cleanup awaiting
review must all block export. Only the duplicate-face demo has a documented
review override. Its saved decision must preserve the original verdict.

The workflow also verifies the LFS digest of a pinned
[3D Arena Hunyuan3D-2.1 house](https://huggingface.co/datasets/3d-arena/3d-arena/blob/7ccea51c54a516056d45e089d0436b39dd7d8dd0/outputs/Hunyuan3D-2.1/A_cartoon_house_with_red_roof.glb).
It discards appearance references in memory. A connected patch of 24
original triangles is tested under two explicit contracts. Requiring a solid
must fail. Allowing an open surface must pass.

The [whole-house test](../tests/hunyuan_whole.py) also loads all 40,000
triangles through the wrapper, records the inspection, then runs the strict
graph with the same input and no review override. In the [recorded run](https://github.com/alphadl/ComfyUI-MeshRepair/actions/runs/51804765871),
the imported mesh failed the closed-solid and topology checks, with 200
vertices reported as non-manifold. Intersection coverage was limited.
Gate blocked the export, saved the diagnostic report and left the input
unchanged. Index splits at seams can affect topology, so this result alone
cannot identify the cause or establish that the asset needs filling.
This tests a previously generated asset without model inference.

Each successful export is reopened to compare oriented triangles, finite
UVs in the unit square and positive per-face UV area. The patch and reviewed
fixture also carry a 16 × 16 synthetic checker that must survive pixel for
pixel. These checks run without model weights or a browser.

## Optional shape and texture inference

The [preflight workflow](../.github/workflows/hunyuan-preflight.yml) checks
the pinned upstream sources, demo image, public model metadata, dependency
imports and five API prompts on CPU. It does not download model weights or
start a GPU job.

Use an empty, disposable Linux container with an NVIDIA L40S, root access,
the PyTorch image `pytorch/pytorch:2.8.0-cuda12.8-cudnn9-devel` and a fresh
checkout of this repository. Review the applicable model licenses and allow
space for the public weights, CUDA compilation and temporary model files.
The following command installs system and Python dependencies **in that
container** and runs real inference. Set an outer job timeout too, as GPU
time may be billable.

```sh
timeout -k 30s 80m bash tests/gpu_l40s.sh
```

The runner uses the pinned upstream demo PNG and seed 42. For a bounded
integration test it requests 25 shape steps, octree resolution 128 and a
4,000-face postprocessing target. It saves the shape, reopens that GLB,
runs the closed-geometry contract and checks the recorded gate decision.
It then requests six views at 512 px, 10 paint steps and 1,024 px textures.

- `gate_approved` sends a ready mesh through Gate and UV wrap into painting.
- `baseline_ungated` is a separate diagnostic on the original source GLB
  following a refusal. The strict graph must have produced **no** GLB and no
  approval. This baseline never changes the verdict or enables an override.

Inspect the JSON log stages `inspection`, `strict_gate` and `reopened_glb`.
The last checks UVs, distinct base-color and metallic-roughness maps and
prints hashes of both maps and the final file. A completed baseline only
demonstrates the texture path. The report and meshes stay in
`ComfyUI/output/` inside the container, so an ephemeral runner may discard
them on exit. The test does not automate the browser UI or judge appearance.

For the original example, set image and checkpoint names in
`examples/hunyuan21_mesh_qa_api.json` before submitting the prompt to your
own ComfyUI server.
