#!/usr/bin/env bash
# Disposable Linux container only. Start in a clean plugin checkout.
# Image: pytorch/pytorch:2.8.0-cuda12.8-cudnn9-devel
set -euo pipefail
test -f tests/gpu_run.py && test -f comfyui_meshrepair/core.py
[[ ! -e ComfyUI ]] || { echo "A clean checkout is required"; exit 1; }
export DEBIAN_FRONTEND=noninteractive PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
export HF_HUB_DISABLE_IMPLICIT_TOKEN=1 HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_PROGRESS_BARS=1
export HF_HUB_DOWNLOAD_TIMEOUT=120 HF_HUB_ETAG_TIMEOUT=30 TOKENIZERS_PARALLELISM=false
export TORCH_CUDA_ARCH_LIST=8.9 MAX_JOBS=4 CUDA_HOME=/usr/local/cuda
export PYTHONUNBUFFERED=1
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
python - <<'PY'
import torch
print("PyTorch", torch.__version__, "CUDA", torch.version.cuda, "GPU", torch.cuda.get_device_name())
if torch.__version__.split("+")[0] != "2.8.0" or torch.cuda.get_device_capability() != (8, 9):
    raise RuntimeError("Expected PyTorch 2.8.0 on an L40S")
PY
nvcc --version
apt-get -qq update
apt-get -qq install -y --no-install-recommends git curl ca-certificates build-essential \
    libgl1 libopengl0 libglu1-mesa libglib2.0-0 libxrender1 libxext6 libsm6 libegl1 libxkbcommon0
bash tests/gpu_sources.sh
python -m pip install -q 'setuptools<81' wheel
python -m pip install -q -r ComfyUI/requirements.txt -r requirements.txt -r tests/gpu_requirements.txt
python -m pip check
python tests/gpu_run.py --preflight
paint=ComfyUI/custom_nodes/ComfyUI-Hunyuan3d-2-1/hy3dpaint
python -m pip install -q --no-build-isolation --no-deps "./$paint/custom_rasterizer" "./$paint/DifferentiableRenderer"
python - <<'PY'
import torch
import custom_rasterizer, custom_rasterizer_kernel
from mesh_inpaint_processor import meshVerticeInpaint
print("Loaded CUDA rasterizer and C++ mesh inpainting")
PY
python tests/gpu_imports.py
python tests/gpu_assets.py --download ComfyUI

# All model reads during actual inference must resolve to the checked snapshots.
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export PYTHONPATH="$PWD/ComfyUI/custom_nodes${PYTHONPATH:+:$PYTHONPATH}"
python -u ComfyUI/main.py --listen 127.0.0.1 --disable-auto-launch --disable-xformers >host.log 2>&1 &
host_pid=$!
cleanup() {
    status=$?
    kill "$host_pid" 2>/dev/null || true
    wait "$host_pid" 2>/dev/null || true
    if ((status != 0)); then tail -c 8000 host.log; fi
}
trap cleanup EXIT
python tests/gpu_run.py
