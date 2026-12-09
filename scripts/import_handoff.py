#!/usr/bin/env python3
"""Import the exact approved BEI-X handoff. Standard library only."""
import hashlib
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "BEI-X_Work_Handoff.zip"
EXPECTED = "a18a9a6a971db2e38cb0c1f02a858ea3f377e6004e1da7d6b5c8fd9d86575d3e"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    if not ARCHIVE.is_file():
        raise SystemExit("Upload the original BEI-X_Work_Handoff.zip to the repository root first.")
    if sha(ARCHIVE.read_bytes()) != EXPECTED:
        raise SystemExit("Archive SHA-256 mismatch; nothing was imported.")
    with ZipFile(ARCHIVE) as z:
        names = z.namelist()
        if len(names) != 610 or len(set(names)) != len(names) or z.testzip() is not None:
            raise SystemExit("Invalid handoff archive.")
        inv = json.loads(z.read("ASSET_INVENTORY.json"))
        local_inv = json.loads((ROOT / "docs/ASSET_INVENTORY.json").read_text(encoding="utf-8"))
        if local_inv != inv or inv["count"] != 597 or len(inv["files"]) != 597:
            raise SystemExit("Inventory differs from approved handoff.")
        files = {}
        for entry in inv["files"]:
            name = "prototype/" + entry["path"]
            data = z.read(name)
            if len(data) != entry["size"] or sha(data) != entry["sha256"]:
                raise SystemExit("Asset verification failed: " + name)
            files[name] = data
        for name in names:
            if name.startswith("references/"):
                files[name] = z.read(name)
        if len(files) != 606:
            raise SystemExit("Unexpected reference/asset count.")
        # Validate every target before writing; never overwrite changed files.
        for name, data in files.items():
            p = PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts or p.parts[0] not in ("prototype", "references"):
                raise SystemExit("Unsafe path: " + name)
            target = ROOT.joinpath(*p.parts)
            if not target.resolve().is_relative_to(ROOT):
                raise SystemExit("Unsafe target: " + name)
            if target.exists() and (not target.is_file() or target.read_bytes() != data):
                raise SystemExit("Existing modified file: " + name)
        for name, data in files.items():
            target = ROOT / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_bytes(data)
        print("Verified and imported 597 V7 files + 9 design references.")

if __name__ == "__main__":
    main()
