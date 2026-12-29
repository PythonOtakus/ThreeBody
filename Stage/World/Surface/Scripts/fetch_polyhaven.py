#!/usr/bin/env python3
"""Download and verify the CC0 Poly Haven texture sets for ChaogeUE5 Surface.

Pure standard library (PIL is optional and only used for mean-luma statistics).
No API key, no paid tier, no third-party mirror: every URL comes from the official
Poly Haven public API (https://api.polyhaven.com) and points at dl.polyhaven.org.

Usage:
    python Scripts/fetch_polyhaven.py            # download missing files + rebuild manifest
    python Scripts/fetch_polyhaven.py --verify   # offline re-hash / re-check only
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SURFACE_DIR = Path(__file__).resolve().parents[1]
TEXTURE_DIR = SURFACE_DIR / "Textures"
MANIFEST_PATH = SURFACE_DIR / "manifest.json"
RESOLUTION = "2k"
SIZE_LIMIT_BYTES = 40 * 1024 * 1024
API_BASE = "https://api.polyhaven.com"
USER_AGENT = "ChaogeUE5-SurfaceProduction/1.0 (Poly Haven CC0 asset fetch; contact: local build)"

SELECTION = [
    {
        "key": "Gravel",
        "asset_id": "sandy_gravel_02",
        "role": "Desert sandy gravel base for warm ochre/sienna zones; cool-grey tints in the UE material cover frozen soil / cold gravel zones.",
        "maps": {
            "D": {"source_map": "Diffuse"},
            "N": {"source_map": "nor_dx", "normal_convention": "DirectX (green down); import with FlipGreenChannel=False"},
            "R": {"source_map": "Rough"},
        },
    },
    {
        "key": "Rock",
        "asset_id": "rock_boulder_dry",
        "role": "Pale weathered rock for cliff strata, rock outcrops and basalt re-tints.",
        "maps": {
            "D": {"source_map": "Diffuse"},
            "N": {"source_map": "nor_dx", "normal_convention": "DirectX (green down); import with FlipGreenChannel=False"},
            "R": {"source_map": "Rough"},
        },
    },
]


def http_json(url: str, timeout: int = 45) -> dict:
    last_err = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - retry transient CDN/API failures
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to GET {url}: {last_err}")


def download(url: str, dst: Path, expected_md5: str, expected_size: int, timeout: int = 120) -> None:
    if dst.exists():
        if md5_of(dst) == expected_md5 and dst.stat().st_size == expected_size:
            return
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    last_err = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as fh:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
            got_md5 = md5_of(tmp)
            got_size = tmp.stat().st_size
            if got_md5 != expected_md5 or got_size != expected_size:
                raise ValueError(
                    f"integrity mismatch for {dst.name}: md5 {got_md5} vs {expected_md5}, "
                    f"size {got_size} vs {expected_size}"
                )
            os.replace(tmp, dst)
            return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"Failed to download {url}: {last_err}")


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def jpeg_size(path: Path) -> tuple[int, int]:
    """Read JPEG SOF dimensions without any third-party package."""
    with open(path, "rb") as fh:
        if fh.read(2) != b"\xff\xd8":
            raise ValueError(f"{path.name} is not a JPEG (missing SOI)")
        while True:
            byte = fh.read(1)
            if not byte:
                raise ValueError(f"{path.name}: no SOF marker found")
            if byte != b"\xff":
                continue
            marker = fh.read(1)
            while marker == b"\xff":
                marker = fh.read(1)
            if not marker:
                raise ValueError(f"{path.name}: truncated JPEG marker")
            code = marker[0]
            if code in (0xD8, 0xD9) or 0xD0 <= code <= 0xD7:
                continue
            seg_len_raw = fh.read(2)
            if len(seg_len_raw) != 2:
                raise ValueError(f"{path.name}: truncated JPEG segment")
            seg_len = struct.unpack(">H", seg_len_raw)[0]
            if code in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                precision, height, width = struct.unpack(">BHH", fh.read(5))
                if precision != 8:
                    raise ValueError(f"{path.name}: unexpected JPEG precision {precision}")
                return width, height
            fh.seek(seg_len - 2, 1)


def optional_mean_luma(path: Path) -> dict | None:
    """Optional statistics used to calibrate the UE material's luma normalisation."""
    try:
        from PIL import Image  # type: ignore
    except Exception:  # pragma: no cover - PIL is optional
        return None
    im = Image.open(path).convert("RGB").resize((256, 256))
    px = list(im.getdata())
    n = len(px)

    def lin(c: float) -> float:
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    sr = sum(r for r, _, _ in px) / (n * 255.0)
    sg = sum(g for _, g, _ in px) / (n * 255.0)
    sb = sum(b for _, _, b in px) / (n * 255.0)
    lin_sum = 0.0
    for r, g, b in px:
        lin_sum += 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
    return {
        "mean_srgb_rgb": [round(sr, 4), round(sg, 4), round(sb, 4)],
        "mean_linear_luma": round(lin_sum / n, 5),
        "note": "Downsampled 256x256 statistics of the sRGB JPG; linear luma = Rec.709 dot of linearised channels.",
    }


def verify_texture_dir() -> list[str]:
    errors: list[str] = []
    if not MANIFEST_PATH.exists():
        return [f"manifest missing: {MANIFEST_PATH}"]
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    total = 0
    for aset in manifest.get("sets", []):
        for key, m in aset.get("maps", {}).items():
            p = SURFACE_DIR / m["file"]
            if not p.exists():
                errors.append(f"missing file: {m['file']}")
                continue
            size = p.stat().st_size
            total += size
            if size <= 0:
                errors.append(f"empty file: {m['file']}")
            if size != m["bytes"]:
                errors.append(f"size changed: {m['file']} {size} != {m['bytes']}")
            if md5_of(p) != m["md5"]:
                errors.append(f"md5 mismatch: {m['file']}")
            if sha256_of(p) != m["sha256"]:
                errors.append(f"sha256 mismatch: {m['file']}")
            if m.get("api_md5") and m["md5"] != m["api_md5"]:
                errors.append(f"official API md5 mismatch: {m['file']}")
            try:
                w, h = jpeg_size(p)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"dimension check failed for {m['file']}: {exc}")
                continue
            if (w, h) != (m["width"], m["height"]):
                errors.append(f"dimension changed: {m['file']} {(w, h)} != {(m['width'], m['height'])}")
        # cross-check expected map metadata as well
    if total != manifest.get("budget", {}).get("actual_bytes"):
        errors.append(f"total bytes changed: {total} != {manifest.get('budget', {}).get('actual_bytes')}")
    if total >= SIZE_LIMIT_BYTES:
        errors.append(f"texture budget exceeded: {total} bytes >= {SIZE_LIMIT_BYTES}")
    return errors


def build_manifest() -> dict:
    sets_out = []
    total_bytes = 0
    for sel in SELECTION:
        asset_id = sel["asset_id"]
        info = http_json(f"{API_BASE}/info/{asset_id}")
        files = http_json(f"{API_BASE}/files/{asset_id}")
        maps_out = {}
        for key, spec in sel["maps"].items():
            source_map = spec["source_map"]
            node = files[source_map][RESOLUTION]["jpg"]
            url = node["url"]
            dst = TEXTURE_DIR / os.path.basename(url)
            download(url, dst, node["md5"], node["size"])
            w, h = jpeg_size(dst)
            luma = optional_mean_luma(dst) if key == "D" else None
            entry = {
                "source_map": source_map,
                "ue_asset": f"T_Chaoge_{sel['key']}_{key}",
                "file": dst.relative_to(SURFACE_DIR).as_posix(),
                "source_url": url,
                "api_md5": node["md5"],
                "md5": md5_of(dst),
                "sha256": sha256_of(dst),
                "bytes": dst.stat().st_size,
                "width": w,
                "height": h,
                "format": "JPEG",
                "source_color_space": "sRGB" if key == "D" else "linear",
                "import": {
                    "srgb": key == "D",
                    "compression_settings": {"D": "TC_DEFAULT", "N": "TC_NORMALMAP", "R": "TC_MASKS"}[key],
                    "flip_green_channel": False,
                    "lod_group": "TEXTUREGROUP_WORLD_NORMAL_MAP" if key == "N" else "TEXTUREGROUP_WORLD",
                },
            }
            if spec.get("normal_convention"):
                entry["normal_convention"] = spec["normal_convention"]
            if luma is not None:
                entry["statistics"] = luma
            maps_out[key] = entry
            total_bytes += entry["bytes"]
        sets_out.append(
            {
                "key": sel["key"],
                "role": sel["role"],
                "asset_id": asset_id,
                "name": info.get("name"),
                "page_url": f"https://polyhaven.com/a/{asset_id}",
                "license": "CC0",
                "authors": info.get("authors", {}),
                "dimensions_m": info.get("dimensions", []),
                "categories": info.get("categories", []),
                "tags": info.get("tags", []),
                "api_info_url": f"{API_BASE}/info/{asset_id}",
                "api_files_url": f"{API_BASE}/files/{asset_id}",
                "maps": maps_out,
            }
        )
    if total_bytes >= SIZE_LIMIT_BYTES:
        raise RuntimeError(f"texture budget exceeded: {total_bytes} bytes")
    return {
        "schema": 1,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project": "ChaogeUE5",
        "stage": "Surface",
        "provider": "Poly Haven",
        "provider_site": "https://polyhaven.com",
        "provider_api": API_BASE,
        "license": {
            "name": "CC0 1.0 Universal (Public Domain Dedication)",
            "polyhaven_license_url": "https://polyhaven.com/license",
            "cc0_deed_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "attribution_required": False,
            "note": "All Poly Haven assets are CC0; author/source records are kept as good practice.",
        },
        "selection_rationale": {
            "sandy_gravel_02": "Dusty desert sandy gravel (Namaqualand collection), warm tan/brown natural tone, 2K detail for warm ochre/sienna zones and as a detail donor tinted cool grey for frozen soil/gravel.",
            "rock_boulder_dry": "Dry pale weathered boulder with erosion, chips and cracks; drives rock strata, outcrops and dark basalt re-tints.",
            "rejected_examples": [
                "gravel_stones: too dark/asphalt-like for desert zones.",
                "sandy_gravel: flat uniform beige, weak pebble detail.",
                "ground_grey: good grey tone but no pale rock; kept out to stay within 2 sets / 40 MB.",
            ],
        },
        "budget": {
            "resolution": f"{RESOLUTION.upper()} (2048x2048 JPG sources)",
            "map_set": "Diffuse + normal DX + Rough per set",
            "sets": len(sets_out),
            "files": sum(len(s["maps"]) for s in sets_out),
            "limit_bytes": SIZE_LIMIT_BYTES,
            "limit_mb": 40,
            "actual_bytes": total_bytes,
            "actual_mb": round(total_bytes / (1024 * 1024), 2),
            "under_limit": total_bytes < SIZE_LIMIT_BYTES,
        },
        "ue_import": {
            "texture_destination": "/Game/Chaoge/Surface/Textures",
            "material_destination": "/Game/Chaoge/Surface/Materials",
            "material_asset": "M_ChaogeTerrain_PBR",
            "material_object_path": "/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.M_ChaogeTerrain_PBR",
            "script": "Scripts/import_surface_ue.py",
        },
        "sets": sets_out,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="offline verify manifest + files without network")
    args = parser.parse_args()
    if args.verify:
        errors = verify_texture_dir()
        if errors:
            print("VERIFY FAILED")
            for e in errors:
                print(" -", e)
            return 1
        m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        print(f"VERIFY OK: {m['budget']['files']} files, {m['budget']['actual_bytes']} bytes "
              f"({m['budget']['actual_mb']} MiB), 2048x2048, CC0 Poly Haven")
        return 0
    manifest = build_manifest()
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    errors = verify_texture_dir()
    if errors:
        print("DOWNLOAD FINISHED BUT VERIFY FAILED")
        for e in errors:
            print(" -", e)
        return 1
    print(f"OK: {manifest['budget']['files']} files, {manifest['budget']['actual_bytes']} bytes "
          f"({manifest['budget']['actual_mb']} MiB) -> {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
