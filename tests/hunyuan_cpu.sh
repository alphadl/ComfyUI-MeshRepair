#!/usr/bin/env bash
# Only use the isolated checkouts created on the workflow runner.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && -d ComfyUI/custom_nodes ]]
nodes="$PWD/ComfyUI/custom_nodes"
pack="$nodes/comfyui-meshrepair"
mkdir "$pack"
git archive HEAD __init__.py comfyui_meshrepair examples templates pyproject.toml | tar -x -C "$pack"
python examples/validate_workflows.py --hunyuan-node-source "$nodes/ComfyUI-Hunyuan3d-2-1/nodes.py"
cp tests/hunyuan_checker.py "$nodes/"
out="$RUNNER_TEMP/mesh-queue"
python ComfyUI/main.py --cpu --listen 127.0.0.1 --disable-auto-launch \
    --output-directory "$out" >"$out.log" 2>&1 &
host=$!
trap 'kill "$host" 2>/dev/null || true' EXIT
trap 'tail -100 "$out.log"' ERR
python tests/check_host.py --plugin-dir "$pack" --output-dir "$out"
python tests/hunyuan_queue.py --output-dir "$out"
# Keep external-data errors separate from the deterministic fixture results.
asset="$RUNNER_TEMP/house.glb"
curl -fsSL --retry 2 --max-time 120 --max-filesize 100000000 -o "$asset" \
  'https://huggingface.co/datasets/3d-arena/3d-arena/resolve/7ccea51c54a516056d45e089d0436b39dd7d8dd0/outputs/Hunyuan3D-2.1/A_cartoon_house_with_red_roof.glb'
python tests/hunyuan_sample.py "$asset"
python tests/hunyuan_queue.py --output-dir "$out" --sample "$asset"
python tests/hunyuan_whole.py "$asset" "$out"
