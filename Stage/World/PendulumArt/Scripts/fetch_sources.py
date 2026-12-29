#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fetch CC0 PBR source assets into Stage/World/PendulumArt/SourceAssets only.

* ambientCG: 2K-JPG material archives (CC0 1.0). Public download endpoint.
* Copies the already-present ASSETMCP library ambientCG Wood051 1K textures
  (read-only source) into SourceAssets/ASSETMCP/Wood051 for provenance.
No UE/editor/launcher interaction; no credentials; all writes stay in Stage/World/PendulumArt.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import shutil
import time
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[4]
STAGE = ROOT / "Stage" / "World" / "PendulumArt"
SRC = STAGE / "SourceAssets"
UA = {"User-Agent": "ThreeBody-PendulumArt-offline/1.0 (CC0 PBR staging)"}

AMBIENTCG = [
    ("Rope001", "2K-JPG", "tarred/sisal-like fiber rope strands; pendulum rope bundle, wraps, pull ropes"),
    ("Rope003", "2K-JPG", "darker aged fiber rope strands; alternate wrap/knot accent"),
    ("Metal041B", "2K-JPG", "rusted forged iron; axle straps, hanger irons, pins, wedges"),
    ("Wood051", "2K-JPG", "dark hardwood; pulley sheave cheeks, saddle timber inserts"),
]


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def fetch(url: str, dest: pathlib.Path, timeout: float = 180.0) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return {"url": url, "path": str(dest.relative_to(STAGE)).replace("\\", "/"), "bytes": dest.stat().st_size, "sha256": sha256(dest), "cached": True}
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r, tmp.open("wb") as f:
                while True:
                    b = r.read(1024 * 1024)
                    if not b:
                        break
                    f.write(b)
            tmp.replace(dest)
            return {"url": url, "path": str(dest.relative_to(STAGE)).replace("\\", "/"), "bytes": dest.stat().st_size, "sha256": sha256(dest), "cached": False}
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * attempt)
    raise RuntimeError("unreachable")


def do_amb(aid: str, attr: str, use: str) -> dict:
    zip_path = SRC / "ambientCG" / "zips" / f"{aid}_{attr}.zip"
    url = f"https://ambientcg.com/get?file={aid}_{attr}.zip"
    r = fetch(url, zip_path, timeout=240.0)
    out_dir = SRC / "ambientCG" / aid
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            target = (out_dir / n).resolve()
            if not str(target).startswith(str(out_dir.resolve())):
                raise RuntimeError("zip-slip blocked")
        z.extractall(out_dir)
    files = []
    for p in sorted(out_dir.rglob("*")):
        if p.is_file():
            files.append({"name": p.name, "rel": str(p.relative_to(STAGE)).replace("\\", "/"), "bytes": p.stat().st_size, "sha256": sha256(p)})
    return {
        "provider": "ambientCG", "id": aid, "license": "CC0 1.0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/", "attribution_required": False,
        "source_page": f"https://ambientcg.com/a/{aid}", "format": attr, "actual_use": use,
        "download": r, "files": files, "extracted_count": len(files),
    }


def copy_assetmcp_wood() -> dict:
    src_dir = pathlib.Path(r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051")
    dst_dir = SRC / "ASSETMCP" / "Wood051"
    dst_dir.mkdir(parents=True, exist_ok=True)
    names = ["Wood051_1K-JPG_Color.jpg", "Wood051_1K-JPG_NormalDX.jpg", "Wood051_1K-JPG_Roughness.jpg", "Wood051_1K-JPG_Displacement.jpg"]
    files = []
    for n in names:
        s = src_dir / n
        d = dst_dir / n
        if not d.exists():
            shutil.copy2(s, d)
        files.append({"name": n, "rel": str(d.relative_to(STAGE)).replace("\\", "/"), "bytes": d.stat().st_size, "sha256": sha256(d), "source": str(s), "source_sha256": sha256(s)})
    return {
        "provider": "ASSETMCP local library (ambientCG Wood051)", "id": "Wood051", "license": "CC0 1.0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/", "attribution_required": False,
        "source_page": "https://ambientcg.com/a/Wood051",
        "local_source": r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051",
        "format": "1K-JPG copied read-only", "actual_use": "pulley sheave, timber inserts, knot blocks", "files": files,
    }


def main() -> int:
    manifest = {
        "schema": "pendulumart_sources_v1",
        "fetched_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "download_root": "Stage/World/PendulumArt/SourceAssets",
        "ambientcg": [], "assetmcp_local": [], "errors": [],
    }
    for aid, attr, use in AMBIENTCG:
        try:
            r = do_amb(aid, attr, use)
            manifest["ambientcg"].append(r)
            print("OK ambientCG", aid, r["download"]["bytes"], "files", r["extracted_count"])
        except Exception as e:  # noqa
            manifest["errors"].append({"task": aid, "error": repr(e)})
            print("ERR ambientCG", aid, repr(e))
    try:
        r = copy_assetmcp_wood()
        manifest["assetmcp_local"].append(r)
        print("OK ASSETMCP Wood051", len(r["files"]), "files")
    except Exception as e:  # noqa
        manifest["errors"].append({"task": "ASSETMCP Wood051", "error": repr(e)})
        print("ERR ASSETMCP", repr(e))
    meta = SRC / "metadata"
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "sources_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("DONE errors=%d" % len(manifest["errors"]))
    return 0 if not manifest["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
