"""Check public checkpoint metadata. Download only with explicit --download."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import time
from urllib.request import urlopen

from huggingface_hub import HfApi, get_hf_file_metadata, hf_hub_url, snapshot_download

TENCENT = "tencent/Hunyuan3D-2.1"
DINO = "facebook/dinov2-giant"
REVISION = "0b94677654c57bb9a6b6845cd7b704ccf551d327"
SAMPLE = "https://raw.githubusercontent.com/Tencent-Hunyuan/Hunyuan3D-2.1/cb8965df64dd1b462fd77cbe86d7728e6b2e23ef/assets/demo.png"
SAMPLE_BLOB = "00fda1dc914c0b085459d824ed20bc5cbf1233e7"
SHAPE = {
    "hunyuan3d-dit-v2-1/model.fp16.ckpt": "diffusion_models/hunyuan3d-dit-v2-1.ckpt",
    "hunyuan3d-vae-v2-1/model.fp16.ckpt": "vae/hunyuan3d-vae-v2-1.ckpt",
}
PAINT = "hunyuan3d-paintpbr-v2-1/"
ESSENTIAL = [
    "feature_extractor/preprocessor_config.json", "model_index.json", "scheduler/scheduler_config.json",
    "text_encoder/config.json", "text_encoder/pytorch_model.bin", "tokenizer/merges.txt",
    "tokenizer/vocab.json", "tokenizer/special_tokens_map.json", "tokenizer/tokenizer_config.json",
    "unet/attn_processor.py", "unet/config.json", "unet/diffusion_pytorch_model.bin", "unet/modules.py",
    "vae/config.json", "vae/diffusion_pytorch_model.bin",
]


def retry(function):
    for attempt in range(3):
        try:
            return function()
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def snapshot(repo, expected, required, download):
    info = retry(lambda: HfApi(token=False).model_info(repo))
    if info.sha != expected:
        raise RuntimeError(f"Unexpected {repo} revision: {info.sha}")
    names = {f.rfilename for f in info.siblings}
    missing = set(required) - names
    if missing:
        raise RuntimeError(f"Missing {repo} assets: {missing}")

    def metadata(name):
        url = hf_hub_url(repo, name, revision=info.sha)
        item = retry(lambda: get_hf_file_metadata(url=url, token=False, timeout=30))
        if item.commit_hash != info.sha or not item.size:
            raise RuntimeError(f"Invalid {name} metadata")
        print(f"OK {name} ({item.size} bytes)", flush=True)
        return item.size

    with ThreadPoolExecutor(max_workers=4) as pool:
        total = sum(pool.map(metadata, required))
    print(f"Verified {repo} at {info.sha}: {total} bytes", flush=True)
    if download:
        # The upstream wrapper reads offline snapshots by default branch.
        path = Path(retry(lambda: snapshot_download(repo, token=False, max_workers=4,
                                                  allow_patterns=required)))
        if path.name != info.sha or not all((path / n).is_file() for n in required):
            raise RuntimeError("Downloaded revision differs from preflight")
        return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", type=Path, metavar="COMFYUI")
    args = parser.parse_args()
    data = retry(lambda: urlopen(SAMPLE, timeout=25).read(2_000_000))
    if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != SAMPLE_BLOB:
        raise RuntimeError("Demo image does not match the upstream Git blob")
    print("Verified upstream demo image", flush=True)
    files = list(SHAPE) + [PAINT + p for p in ESSENTIAL + [
        "unet/model.py", "image_encoder/config.json", "image_encoder/model.safetensors",
    ]]
    root = snapshot(TENCENT, REVISION, files, args.download)
    snapshot(DINO, "611a9d42f2335e0f921f1e313ad3c1b7178d206d", ["config.json", "preprocessor_config.json", "model.safetensors"], args.download)
    if args.download:
        for name, target in SHAPE.items():
            dst = args.download / "models" / target
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to((root / name).resolve())
        (args.download / "input").mkdir(exist_ok=True)
        with (args.download / "input" / "hunyuan_demo.png").open("xb") as stream:
            stream.write(data)


if __name__ == "__main__":
    main()
