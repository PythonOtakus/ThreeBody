#!/usr/bin/env python3
"""Offline preflight for the Stage/World/Surface delivery (no unreal import required).

Checks:
  * manifest.json schema basics + CC0 license links
  * six real texture files: non-empty, MD5/SHA-256, JPEG SOF size == 2048x2048, total < 40 MiB
  * import_surface_ue.py compiles as Python and contains the agreed asset/material/parameter names
  * C++ patch exists, carries the expected anchors, and git apply --check passes (or is already applied)
  * README.md / CREDITS.md exist and cite the source pages and license URLs
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

SURFACE_DIR = Path(__file__).resolve().parents[1]
ROOT = SURFACE_DIR.parents[2]
MANIFEST = SURFACE_DIR / "manifest.json"
IMPORT_SCRIPT = SURFACE_DIR / "Scripts" / "import_surface_ue.py"
PATCH = SURFACE_DIR / "Patches" / "ChaogeLandscape_SurfacePBR.patch"
EXPECTED_TEX_PARAMS = [
    "T_Gravel_D_Near", "T_Gravel_D_Far", "T_Gravel_N_Near", "T_Gravel_N_Far", "T_Gravel_R_Near", "T_Gravel_R_Far",
    "T_Rock_D_Near", "T_Rock_D_Far", "T_Rock_N_Near", "T_Rock_N_Far", "T_Rock_R_Near", "T_Rock_R_Far",
]
EXPECTED_SCALARS = ["TintStrength", "RockAmount", "NormalStrength", "RoughnessScale"]

results = []


def check(cond, label, detail=""):
    results.append((bool(cond), label, detail))
    print(("PASS  " if cond else "FAIL  ") + label + ((" — " + detail) if detail else ""))
    return bool(cond)


def md5_of(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def sha256_of(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def jpeg_size(p: Path):
    with open(p, "rb") as f:
        if f.read(2) != b"\xff\xd8":
            raise ValueError("not JPEG")
        while True:
            b = f.read(1)
            if not b:
                raise ValueError("no SOF")
            if b != b"\xff":
                continue
            m = f.read(1)
            while m == b"\xff":
                m = f.read(1)
            code = m[0]
            if code in (0xD8, 0xD9) or 0xD0 <= code <= 0xD7:
                continue
            ln = struct.unpack(">H", f.read(2))[0]
            if code in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                precision, height, width = struct.unpack(">BHH", f.read(5))
                return width, height
            f.seek(ln - 2, 1)


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    check(manifest.get("provider") == "Poly Haven", "provider is Poly Haven official")
    lic = manifest.get("license", {})
    check("CC0" in lic.get("name", ""), "license is CC0", lic.get("name", ""))
    check(lic.get("polyhaven_license_url") == "https://polyhaven.com/license", "Poly Haven license link recorded")
    check(lic.get("cc0_deed_url", "").startswith("https://creativecommons.org/publicdomain/zero/1.0"), "CC0 deed link recorded")

    sets = manifest.get("sets", [])
    check(len(sets) == 2, "exactly 2 texture sets selected", ", ".join(s["asset_id"] for s in sets))
    total = 0
    for aset in sets:
        check(aset.get("license") == "CC0", aset["asset_id"] + " marked CC0")
        check(aset.get("page_url", "").startswith("https://polyhaven.com/a/"), aset["asset_id"] + " asset page recorded", aset.get("page_url", ""))
        check(aset.get("api_files_url", "").startswith("https://api.polyhaven.com/files/"), aset["asset_id"] + " official API files URL recorded")
        for k in ("D", "N", "R"):
            m = aset["maps"][k]
            p = SURFACE_DIR / m["file"]
            ok = p.is_file() and p.stat().st_size > 0
            if ok:
                total += p.stat().st_size
                w, h = jpeg_size(p)
                ok = (md5_of(p) == m["md5"] == m.get("api_md5") and sha256_of(p) == m["sha256"]
                      and p.stat().st_size == m["bytes"] and (w, h) == (2048, 2048))
            check(ok, "%s %s valid 2048x2048 / hash / size" % (aset["asset_id"], k), m["file"])
        nm = aset["maps"]["N"]["import"]
        check(nm.get("compression_settings") == "TC_NORMALMAP" and nm.get("srgb") is False and nm.get("flip_green_channel") is False,
              aset["asset_id"] + " normal import metadata is DX-compatible linear")
    limit = manifest["budget"]["limit_bytes"]
    check(total == manifest["budget"]["actual_bytes"], "budget total matches manifest", "%d bytes" % total)
    check(total < limit, "textures under 40 MiB limit", "%.2f MiB < 40 MiB" % (total / (1024 * 1024)))

    # Import script static checks
    src = IMPORT_SCRIPT.read_text(encoding="utf-8")
    try:
        compile(src, str(IMPORT_SCRIPT), "exec")
        py_ok = True
    except SyntaxError as exc:
        py_ok = False
        print("SyntaxError:", exc)
    check(py_ok, "import_surface_ue.py compiles (syntax)")
    check("MAT_OBJECT_PATH = MAT_DEST" in src and 'MAT_NAME = "M_ChaogeTerrain_PBR"' in src, "material asset name/path constants")
    check(all(p in src for p in EXPECTED_TEX_PARAMS), "all 12 texture parameter names present in import script")
    check(all(('"%s"' % p) in src for p in EXPECTED_SCALARS + ["ZoneTint"]), "all C++-driven material parameters present in import script")
    check(all(aset["maps"][k]["ue_asset"] in src for aset in sets for k in ("D", "N", "R")), "all six manifest UE texture names referenced by script")
    check("MaterialExpressionWorldPosition" in src and "MACRO_MIX" in src, "world-XY + dual-scale sampling present")
    check("near_rotation_deg" in src and "math.cos" in src and "swap_xy" in src, "independent near/far UV rotation present")
    check("TC_NORMALMAP" in src and "flip_green_channel" in src, "normal map DX import configuration present")

    # Patch checks
    patch_text = PATCH.read_text(encoding="utf-8")
    check("a/ChaogeUE5/Source/ChaogeUE5/ChaogeLandscape.cpp" in patch_text, "patch targets current Source ChaogeLandscape.cpp")
    check("M_ChaogeTerrain_PBR.M_ChaogeTerrain_PBR" in patch_text, "patch loads M_ChaogeTerrain_PBR")
    for token in ("TerrainPBRPreset", "TMap<int32, UMaterialInstanceDynamic*> TerrainMIDs", "ZoneTint", "TintStrength",
                  "RockAmount", "NormalStrength", "RoughnessScale", "GetMaterialHex(PaletteHex(Pal))"):
        check(token in patch_text, "patch contains " + token)
    entries = re.findall(r"\{ [0-9.]+f, [0-9.]+f, [0-9.]+f, [0-9.]+f \}", patch_text)
    check(len(entries) == 22, "patch preset table has 22 entries (P_Count)", str(len(entries)))
    # Every parameter set by C++ must exist in the material script parameter constants
    for p in EXPECTED_SCALARS + ["ZoneTint"]:
        check(('"%s"' % p) in patch_text, "patch sets " + p)

    git = shutil.which("git")
    if git:
        already = subprocess.run([git, "apply", "-p2", "--reverse", "--check", "--whitespace=nowarn", str(PATCH)],
                                 cwd=str(ROOT), capture_output=True, text=True)
        if already.returncode == 0:
            check(True, "C++ patch already applied to current Source (reverse check OK)")
        else:
            fwd = subprocess.run([git, "apply", "-p2", "--check", "--whitespace=nowarn", str(PATCH)],
                                 cwd=str(ROOT), capture_output=True, text=True)
            check(fwd.returncode == 0, "C++ patch applies cleanly to current Source (git apply --check)", (fwd.stderr or "").strip()[:200])
    else:
        check(False, "git executable found for patch dry-run")

    # Real UE import report + generated uassets (produced by the integration session, optional on clean checkout)
    report_path = SURFACE_DIR / "import_report.json"
    if report_path.is_file():
        rep = json.loads(report_path.read_text(encoding="utf-8"))
        check(rep.get("status") == "ok", "real UE import_report.json status is ok", str(rep.get("engine_version", "")))
        mat = rep.get("material", {})
        check(mat.get("expression_count") == 97 and mat.get("texture_samples") == 12 and mat.get("pin_resolution_fallbacks") == 0,
              "real UE material report: 97 expressions / 12 samples / 0 pin fallbacks")
        check(sorted(mat.get("scalar_parameters", [])) == sorted(EXPECTED_SCALARS) and mat.get("vector_parameters") == ["ZoneTint"],
              "real UE material report matches C++-driven parameters")
        content_surface = ROOT / "Content" / "Chaoge" / "Surface"
        expected_uassets = [
            "Materials/M_ChaogeTerrain_PBR.uasset",
            "Textures/T_Chaoge_Gravel_D.uasset", "Textures/T_Chaoge_Gravel_N.uasset", "Textures/T_Chaoge_Gravel_R.uasset",
            "Textures/T_Chaoge_Rock_D.uasset", "Textures/T_Chaoge_Rock_N.uasset", "Textures/T_Chaoge_Rock_R.uasset",
        ]
        for rel in expected_uassets:
            p = content_surface / rel
            check(p.is_file() and p.stat().st_size > 1024, "generated uasset present and non-empty: " + rel,
                  ("%d bytes" % p.stat().st_size) if p.is_file() else "missing")
    else:
        print("INFO  import_report.json not present yet (run import_surface_ue.py inside UE 5.9)")
        content_surface = ROOT / "Content" / "Chaoge" / "Surface"
        print("INFO  generated uassets %s" % ("present" if content_surface.is_dir() else "not present yet"))

    # Docs / credits
    readme = SURFACE_DIR / "README.md"
    credits = SURFACE_DIR / "CREDITS.md"
    check(readme.is_file() and readme.stat().st_size > 500, "README.md integration guide exists")
    if readme.is_file():
        rt = readme.read_text(encoding="utf-8")
        check("import_surface_ue.py" in rt and "ChaogeLandscape_SurfacePBR.patch" in rt, "README cites import script and patch")
        check("VALIDATION.md" in rt, "README cites VALIDATION.md")
    validation = SURFACE_DIR / "VALIDATION.md"
    check(validation.is_file() and validation.stat().st_size > 500, "VALIDATION.md evidence record exists")
    check(credits.is_file() and credits.stat().st_size > 200, "CREDITS.md exists")
    if credits.is_file():
        ct = credits.read_text(encoding="utf-8")
        check("https://polyhaven.com/license" in ct and "creativecommons.org/publicdomain/zero/1.0" in ct, "CREDITS cites CC0 license links")
        for aset in sets:
            check(aset["page_url"] in ct and aset["api_files_url"] in ct, "CREDITS cites %s page + API URL" % aset["asset_id"])
            for k in ("D", "N", "R"):
                check(aset["maps"][k]["source_url"] in ct, "CREDITS cites %s %s source URL" % (aset["asset_id"], k))

    failed = [r for r in results if not r[0]]
    print("\nSUMMARY: %d checks, %d passed, %d failed" % (len(results), len(results) - len(failed), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
