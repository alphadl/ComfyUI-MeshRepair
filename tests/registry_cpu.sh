#!/usr/bin/env bash
# Use only in the disposable ComfyUI checkout created by the CPU workflow.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && -d ComfyUI/custom_nodes ]]
pack="$PWD/ComfyUI/custom_nodes/comfyui-meshrepair"
[[ ! -e "$pack" ]]

verify() {
    local release=$1 core=$2 ref=$3
    local out="$RUNNER_TEMP/queue-$release"
    local zip="$RUNNER_TEMP/node-$release.zip"
    curl --fail --location --retry 2 --output "$zip" \
        "https://cdn.comfy.org/alphadl/comfyui-meshrepair/$release/node.zip"
    sha256sum "$zip"
    # Verify all executable inputs against the published source before loading them.
    python - "$zip" "$ref" "$release" "$pack" <<'PY'
from pathlib import Path
import subprocess
import sys
import tomllib
from zipfile import ZipFile

path, ref, release, folder = sys.argv[1:]
with ZipFile(path) as archive:
    names = archive.namelist()
    expected = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", ref], text=True)
    required = {x for x in expected.splitlines() if not x.startswith((".","tests/"))}
    if len(set(names)) != len(names) or not required <= set(names):
        raise ValueError(f"Unexpected archive layout: {names}")
    for name in sorted(required):
        data = archive.read(name)
        original = subprocess.check_output(["git", "show", f"{ref}:{name}"])
        if data != original:
            raise ValueError(f"Registry content mismatch in {name}")
        target = Path(folder, name)
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(data)
    if tomllib.loads(archive.read("pyproject.toml").decode())["project"]["version"] != release:
        raise ValueError("Wrong Registry version")
    print(f"Verified {len(required)} release files for {release}")
PY
    python -m pip install -r "$pack/requirements.txt" "mesh-repair-mcp==$core"
    python -m pip check
    python - "$release" "$core" <<'PY'
from importlib.metadata import version
from packaging.version import Version
import sys

assert version("mesh-repair-mcp") == sys.argv[2]
if sys.argv[1] == "0.1.2":
    assert Version("4.4.2") <= Version(version("trimesh")) < Version("5")
    assert Version(version("numpy")).major == 2
PY
    python -m pip list | grep -Ei 'mesh-repair|trimesh|pillow|torch|numpy'
    python "$pack/examples/validate_workflows.py"
    python "$pack/examples/run_geometry_demo.py" --output "$out-demo"
    python ComfyUI/main.py --cpu --listen 127.0.0.1 --disable-auto-launch \
        --output-directory "$out" >"$out.log" 2>&1 &
    host=$!
    trap 'kill "$host" 2>/dev/null || true' EXIT
    if ! python tests/check_host.py --plugin-dir "$pack" --output-dir "$out"; then
        tail -100 "$out.log"
        exit 1
    fi
    kill "$host"
    wait "$host" || true
    trap - EXIT
}

if [[ $1 == upgrade ]]; then
    verify 0.1.1 0.7.1 57c1037a01df1fd2a76f81548c606e18960cc7c8
    mv "$pack" "$RUNNER_TEMP/previous-pack"
    # Recreate an existing installation allowed by 0.1.1 before updating the pack.
    python -m pip install --no-deps "trimesh==4.0.0"
    python -c 'from importlib.metadata import version; assert version("trimesh") == "4.0.0"'
fi
verify 0.1.2 0.7.1 7c69bb65e5ff2b7d6d8e62d3c88b2f39184c6388
