#!/usr/bin/env bash
set -euo pipefail
# Run only in a new, standalone checkout.
fetch_source() {
    local repo=$1 sha=$2 dest=$3
    [[ ! -e "$dest" ]]
    mkdir -p "$dest"
    curl -fsSL --retry 3 "https://codeload.github.com/$repo/tar.gz/$sha" | tar -xz --strip-components=1 -C "$dest"
    echo "Loaded $repo@$sha"
}
fetch_source Comfy-Org/ComfyUI 0044fea85e9e7d1bfadddbcae4140d52c21fbdcc ComfyUI
fetch_source visualbruno/ComfyUI-Hunyuan3d-2-1 b93761b8c1d48e92d58280fe286d023603df71f7 ComfyUI/custom_nodes/ComfyUI-Hunyuan3d-2-1
pack=ComfyUI/custom_nodes/comfyui-meshrepair
mkdir "$pack"
cp -R __init__.py comfyui_meshrepair examples templates pyproject.toml "$pack"
