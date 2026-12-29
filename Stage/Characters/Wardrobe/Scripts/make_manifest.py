"""Write Docs/ASSET_MANIFEST.json with file sizes, sha256 and key metrics."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or p.name == "ASSET_MANIFEST.json":
            continue
        rel = p.relative_to(ROOT).as_posix()
        files.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p)})
    rep = json.loads((ROOT / "Docs" / "runtime_data_report.json").read_text(encoding="utf-8"))
    val = json.loads((ROOT / "Docs" / "validation_metrics.json").read_text(encoding="utf-8"))
    chk = json.loads((ROOT / "Docs" / "check_report.json").read_text(encoding="utf-8"))
    manifest = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "scope": "ChaogeUE5/Stage/Characters/Wardrobe only; no Source/Config/Content/Cast files written",
        "target": {
            "character_asset": "/Game/Chaoge/Cast/MHC_Bo_Candidate (source untouched)",
            "assembled_assets_read_only": "/Game/Chaoge/Cast/MH_Bo_Optimized",
            "skeleton": "/Game/Chaoge/Cast/MH_Bo_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel",
            "bo_landmarks_source": "Saved/ResidentReview/mhc_step7_verify_bp_bones.json (read-only, 67 unique bones sampled)",
            "body_fit_proxy": "m_med_ovw.dna (real MetaHuman fixed-compatibility male overweight body) axially calibrated to Bo's measured landmarks",
        },
        "totals": {"files": len(files), "bytes": sum(f["bytes"] for f in files)},
        "raster": {"atlas": "2048x2048, 4x2 tiles (512x1024)", "maps": ["BC sRGB", "N DirectX (UE)", "N_GL (Blender preview)", "ORM (AO/Roughness/Metallic)"]},
        "runtime": {
            "num_verts": rep["num_verts"], "num_tris": rep["num_tris"], "joint_slots": rep["joint_slots"],
            "binary_bytes": rep["binary_total_bytes"], "data_inl_bytes": rep["inl_bytes"],
            "component": "1 x UProceduralMeshComponent, 1 section, 1 material", "ticker_hz_default": 30,
            "weights_sum_range": [val["weights_sum_min"], val["weights_sum_max"]],
            "lbs_bind_err_cm": val["lbs_bind_max_pos_err_cm"], "lbs_pose_finite": val["lbs_pose_finite"],
            "degenerate_tris": rep["degenerate_tris"], "pm_winding_ok_fraction": rep["pm_winding_ok_fraction"],
        },
        "pieces": [{"name": p["name"], "tile": p["tile"], "verts": p["verts"], "tris": p["tris"]} for p in rep["pieces"]],
        "check_errors": chk["errors"],
        "check_count": len(chk["checks"]),
        "files_list": files,
    }
    (ROOT / "Docs" / "ASSET_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("MANIFEST files", len(files), "bytes", manifest["totals"]["bytes"], "MB", round(manifest["totals"]["bytes"] / 1048576, 2))
    for f in files:
        if f["path"].startswith(("Source/", "Assets/Textures/", "Assets/Export/", "Docs/")) and "/Source/PolyHaven/" not in f["path"] and not f["path"].startswith("Docs/preview/0"):
            print(f["path"], f["bytes"], f["sha256"][:16])


if __name__ == "__main__":
    main()
