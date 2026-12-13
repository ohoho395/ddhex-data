#!/usr/bin/env python3
"""Build .pack.xz bundle matching lolhex.data.public.pack/unpack format and verify SHA-256."""

from __future__ import annotations

import hashlib
import json
import lzma
from pathlib import Path

PACK_FORMAT = "aramhex-pack-1"


def dump_json(obj) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def build_one(root: Path, manifest_path: Path) -> None:
    if not manifest_path.is_file():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rel_dir = str(manifest.get("path") or "").strip("/")
    if not rel_dir or ".." in rel_dir:
        raise ValueError(f"Invalid manifest path: {rel_dir!r}")
    folder = root / rel_dir
    files = {}
    for name in manifest["files"]:
        obj = json.loads((folder / name).read_text(encoding="utf-8"))
        if name.endswith("hero_augments.json"):
            obj = {
                h: [[int(a), s["games"], s["wins"], 1 if s.get("low_sample") else 0] for a, s in sorted(d.items())]
                for h, d in obj.items()
            }
        files[name] = obj
    raw = json.dumps({"format": PACK_FORMAT, "files": files}, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    blob = lzma.compress(raw.encode("utf-8"), preset=6)

    # Round-trip verify every file's SHA-256 against manifest
    unpacked = json.loads(lzma.decompress(blob))
    for name, meta in manifest["files"].items():
        obj = unpacked["files"][name]
        if name.endswith("hero_augments.json"):
            obj = {
                h: {
                    str(a): {"games": g, "low_sample": bool(low), "win_rate": round(w / g, 6) if g else 0.0, "wins": w}
                    for a, g, w, low in rows
                }
                for h, rows in obj.items()
            }
        body = dump_json(obj)
        digest = hashlib.sha256(body).hexdigest()
        if digest != meta["sha256"]:
            raise ValueError(f"SHA-256 mismatch after pack/unpack for {name}: {digest} != {meta['sha256']}")

    out_path = root / f"{rel_dir}.pack.xz"
    out_path.write_bytes(blob)
    print(f"Built and verified {out_path.relative_to(root)} ({len(blob) / 1048576:.2f} MiB, {len(manifest['files'])} files)")


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    build_one(root, root / "latest.json")
    for event_manifest in sorted((root / "events").glob("*/latest.json")) if (root / "events").is_dir() else []:
        build_one(root, event_manifest)


if __name__ == "__main__":
    main()
