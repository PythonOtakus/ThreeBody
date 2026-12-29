#!/usr/bin/env python3
"""Download CC0 source assets into Stage/World/PalaceArt/Source only.

ambientCG: CC0 PBR texture archives (2K-PNG/JPG).
Poly Haven: CC0 scanned rock/cliff/boulder glTF sets (2K textures).
Discovery endpoints mirror E:/Projects/ASSETMCP/src/assetmcp/providers/builtin.py
(read-only), but downloads are written inside this staging folder only.
"""
from __future__ import annotations
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Source"
META = SRC / "metadata"
UA = {"User-Agent": "ThreeBody-PalaceArt-offline/1.0 (CC0 asset staging)"}
AMB = [
    ("Rock031", "2K-PNG", "black cliff dark grey rock; primary pyramid basalt"),
    ("Rock035", "2K-PNG", "black cave cliff grey rock; tunnel interior stone"),
    ("Rock063", "2K-PNG", "aged cracked damaged eroded cliff; portal/lintel weathering"),
    ("PavingStones127", "2K-PNG", "dark stone paving blocks; threshold/tunnel/plaza floor"),
    ("Rock062", "2K-JPG", "cracked eroded natural cliff; flank/outcrop accent"),
]
PH = [
    ("rock_face_01", "2k", "scanned eroded rock face; gate flank cliff A"),
    ("rock_face_02", "2k", "scanned eroded rock face; gate flank cliff B"),
    ("namaqualand_boulder_04", "2k", "scanned weathered boulder; gateway flank/hero rubble"),
    ("namaqualand_boulder_03", "2k", "scanned boulder; gateway flank/rubble"),
    ("rock_09", "2k", "scanned rock; scattered rubble"),
    ("rock_07", "2k", "scanned boulder; scattered rubble"),
    ("boulder_01", "2k", "scanned moss/lichen boulder; large outer flank"),
    ("namaqualand_cliff_01", "2k", "scanned cliff outcrop; secondary outer rock mass"),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def fetch(url: str, dest: Path, timeout: float = 180.0) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return {"url": url, "path": str(dest.relative_to(ROOT)).replace("\\", "/"), "bytes": dest.stat().st_size, "sha256": sha256(dest), "cached": True}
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
            return {"url": url, "path": str(dest.relative_to(ROOT)).replace("\\", "/"), "bytes": dest.stat().st_size, "sha256": sha256(dest), "cached": False}
        except Exception as e:  # noqa
            if attempt == 3:
                raise
            time.sleep(2 * attempt)
    raise RuntimeError("unreachable")


def get_json(url: str, timeout: float = 45.0):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def do_amb(task):
    aid, attr, use = task
    zip_path = SRC / "ambientCG" / "zips" / f"{aid}_{attr}.zip"
    url = f"https://ambientcg.com/get?file={aid}_{attr}.zip"
    r = fetch(url, zip_path, timeout=240.0)
    out_dir = SRC / "ambientCG" / aid
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        for n in names:
            # prevent zip-slip
            target = (out_dir / n).resolve()
            if not str(target).startswith(str(out_dir.resolve())):
                raise RuntimeError("zip-slip blocked")
        z.extractall(out_dir)
    files = []
    for p in sorted(out_dir.rglob("*")):
        if p.is_file():
            files.append({"name": p.name, "rel": str(p.relative_to(ROOT)).replace("\\", "/"), "bytes": p.stat().st_size})
    return {
        "provider": "ambientCG", "id": aid, "license": "CC0 1.0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "attribution_required": False, "source_page": f"https://ambientcg.com/a/{aid}", "format": attr, "actual_use": use,
        "download": r, "files": files, "extracted_count": len(files),
    }


def do_ph(task):
    aid, res, use = task
    files_json = get_json(f"https://api.polyhaven.com/files/{aid}")
    info = get_json(f"https://api.polyhaven.com/info/{aid}")
    out_dir = SRC / "PolyHaven" / aid
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []
    gltf_info = files_json["gltf"][res]["gltf"]
    # gltf JSON itself
    gltf_rel = f"{aid}.gltf"
    gltf_url = gltf_info["url"]
    r = fetch(gltf_url, out_dir / gltf_rel)
    downloaded.append(r)
    for rel, inc in (gltf_info.get("include") or {}).items():
        # keep relative include paths under out_dir
        dest = (out_dir / rel).resolve()
        if not str(dest).startswith(str(out_dir.resolve())):
            raise RuntimeError("include path escape blocked")
        rr = fetch(inc["url"], dest)
        rr["rel"] = rel
        downloaded.append(rr)
    total = sum(x["bytes"] for x in downloaded)
    return {
        "provider": "Poly Haven", "id": aid, "name": info.get("name"), "authors": sorted((info.get("authors") or {}).keys()),
        "license": "CC0 1.0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/", "attribution_required": False,
        "source_page": f"https://polyhaven.com/a/{aid}", "resolution": res, "actual_use": use,
        "dimensions_mm": info.get("dimensions"), "tags": info.get("tags"), "gltf": str((out_dir / gltf_rel).relative_to(ROOT)).replace("\\", "/"),
        "download_bytes": total, "files": downloaded,
    }


def main():
    META.mkdir(parents=True, exist_ok=True)
    manifest = {"schema": "palaceart_sources_v1", "fetched_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                "download_root": "Stage/World/PalaceArt/Source", "ambientcg": [], "polyhaven": [], "errors": []}
    tasks = [("amb", x) for x in AMB] + [("ph", x) for x in PH]
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(do_amb if k == "amb" else do_ph, v): (k, v) for k, v in tasks}
        for fut in cf.as_completed(futs):
            k, v = futs[fut]
            try:
                res = fut.result()
                manifest["ambientcg" if k == "amb" else "polyhaven"].append(res)
                print("OK", k, v[0], res.get("download", {}).get("bytes") or res.get("download_bytes"))
            except Exception as e:
                manifest["errors"].append({"task": v, "error": repr(e)})
                print("ERR", k, v[0], repr(e))
    manifest["ambientcg"].sort(key=lambda x: x["id"])
    manifest["polyhaven"].sort(key=lambda x: x["id"])
    (META / "sources_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DONE errors=", len(manifest["errors"]), "amb=", len(manifest["ambientcg"]), "ph=", len(manifest["polyhaven"]))
    return 0 if not manifest["errors"] else 2


if __name__ == "__main__":
    sys.exit(main())
