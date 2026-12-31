"""Compare file adapter results with the published Auto MCP ledger, offline."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from comfyui_meshrepair.glb import repair_glb


def replay(item):
    root, row = item
    name = f"{row['id']:03}.glb"
    if version("mesh-repair-mcp") != row["package"] or sha256((root / name).read_bytes()).hexdigest() != row["source_sha256"]:
        raise ValueError(f"Core or source drift for {name}")
    with TemporaryDirectory() as out:
        status, geometry, render, report = repair_glb(root, out, name)
        data = json.loads(Path(report).read_bytes())
        expected = status == "ready"
        assets = {p.name: sha256(p.read_bytes()).hexdigest() for p in Path(report).parent.glob("*.glb")}
        if not (status == row["status"] and data["geometry_copy"]["blockers"] == row["blockers"]
                and expected == bool(geometry) == bool(render) == data["export_verified"]
                and data["input_sha256"] == row["source_sha256"] and assets == row["assets"]):
            raise ValueError(f"Verdict, path, source or output drift for {name}")
    print(name, status, flush=True)
    return status, len(assets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("originals", type=Path)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_bytes())
    rows = ledger["rows"]
    if len(rows) != 100 or {r["id"] for r in rows} != set(range(100)):
        raise ValueError("Expected all 100 cases")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(replay, ((args.originals, row) for row in rows)))
    counts = Counter(status for status, _ in results)
    if counts != ledger["totals"]:
        raise ValueError(f"Aggregate drift: {counts}")
    print(f"{dict(counts)}, {sum(n for _, n in results)} matching GLB digests")


if __name__ == "__main__":
    main()
