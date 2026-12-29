"""Download the small CC0 Poly Haven texture subsets used by Bo's wardrobe.

Run only when refreshing source textures:
    python fetch_polyhaven_cc0.py
Every URL is the official Poly Haven CDN (dl.polyhaven.org), linked from the
public API https://api.polyhaven.com/files/<asset>. No project data is uploaded.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "Assets" / "Source" / "PolyHaven"
ASSETS = ["hessian_230", "rough_linen", "brown_leather", "green_metal_rust", "curly_teddy_natural"]
UA = "ChaogeWardrobeAssetPrep/1.0 (local offline game asset build)"


def fetch(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"license": "CC0 1.0 Universal (public domain dedication)",
                "source": "Poly Haven", "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "assets": []}
    for asset in ASSETS:
        info = json.loads(fetch(f"https://api.polyhaven.com/info/{asset}").decode("utf-8"))
        files = json.loads(fetch(f"https://api.polyhaven.com/files/{asset}").decode("utf-8"))
        adir = OUT / asset
        adir.mkdir(exist_ok=True)
        entry = {
            "asset": asset,
            "page": f"https://polyhaven.com/a/{asset}",
            "api_info": f"https://api.polyhaven.com/info/{asset}",
            "api_files": f"https://api.polyhaven.com/files/{asset}",
            "name": info.get("name"), "authors": info.get("authors"),
            "categories": info.get("categories"), "license": "CC0",
            "maps": []
        }
        wanted = [("Diffuse", "diff"), ("nor_gl", "nor_gl"), ("arm", "arm"), ("Displacement", "disp")]
        for key, short in wanted:
            node = files.get(key, {}).get("1k", {}).get("jpg")
            if not node:
                continue
            url = node["url"]
            dest = adir / f"{asset}_{short}_1k.jpg"
            if not dest.exists() or dest.stat().st_size != node.get("size"):
                data = fetch(url)
                dest.write_bytes(data)
            data = dest.read_bytes()
            entry["maps"].append({
                "map": short, "polyhaven_key": key, "resolution": "1k", "format": "jpg",
                "url": url, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                "local": str(dest.relative_to(ROOT)).replace("\\", "/")
            })
            print(asset, short, len(data), dest.name)
        manifest["assets"].append(entry)
    (OUT / "sources.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WROTE", OUT / "sources.json")


if __name__ == "__main__":
    main()
