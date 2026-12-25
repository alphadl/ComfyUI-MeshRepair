"""Fetch a pinned 3D Arena output and remove external appearance references in memory."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
from urllib.request import urlopen


REV = "7ccea51c54a516056d45e089d0436b39dd7d8dd0"
FOLDER = "outputs/Hunyuan3D-2.1"
NAME = FOLDER + "/A_cartoon_house_with_red_roof.glb"


def geometry_glb(data):
    magic, version, size, n, tag = struct.unpack_from("<4sIII4s", data)
    if (magic, version, size, tag) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError("Expected a binary glTF 2.0 file")
    doc = json.loads(data[20:20+n])
    if len(doc["buffers"]) != 1 or "uri" in doc["buffers"][0]:
        raise ValueError("Only a single embedded GLB buffer is supported")
    for key in ("images", "textures", "materials", "samplers"):
        doc.pop(key, None)
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            primitive.pop("material", None)
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    chunk = data[20+n:]
    if chunk[4:8] != b"BIN\x00":
        raise ValueError("Expected an embedded BIN chunk")
    prefix = struct.pack("<4sIII4s", magic, version, 20 + len(header) + len(chunk), len(header), tag)
    return BytesIO(prefix + header + chunk)


def verify_source(path):
    with urlopen(f"https://huggingface.co/api/datasets/3d-arena/3d-arena/tree/{REV}/{FOLDER}?limit=1000",
                 timeout=60) as response:
        item = next(i for i in json.load(response) if i["path"] == NAME)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if item["lfs"]["oid"] != digest:
        raise ValueError("3D Arena source SHA-256 mismatch")
    print(f"Verified {NAME} at {REV}, SHA-256 {digest}")


if __name__ == "__main__":
    verify_source(Path(sys.argv[1]))
