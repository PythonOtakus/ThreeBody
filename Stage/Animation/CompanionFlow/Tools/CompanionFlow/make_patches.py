#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate CompanionFlow patches + snapshot baseline hashes + replay-verify in a stage sandbox.

Writes ONLY inside Stage/Animation/CompanionFlow/. Never touches Source/Content/Config/Tools or git index/commits.
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent.parent


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists() and (p / "Source").exists():
            return p
    raise RuntimeError("project root not found")


ROOT = find_project_root(HERE)
REL_TARGETS = [
    ("Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl", "01_ThreeBodyWorldDirectorFollower.loco.patch"),
    ("Source/ThreeBody/ThreeBodyBoWardrobe.inl", "02_ThreeBodyBoWardrobe.sameframe.patch"),
]
CONTROL_FILES = [
    "Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl",
    "Source/ThreeBody/ThreeBodyBoWardrobe.inl",
    "Source/ThreeBody/ThreeBodyBoWardrobeData.inl",
    "Source/ThreeBody/ThreeBodyWorldDirector.cpp",
    "Source/ThreeBody/ThreeBodyWorldDirector.h",
    "Source/ThreeBody/ThreeBodyGuardPass01.inl",
    "Source/ThreeBody/ThreeBodyHeroGuardPass.inl",
    "Source/ThreeBody/ThreeBodyGameMode.cpp",
    "Source/ThreeBody/ThreeBody.Build.cs",
    "ThreeBody.uproject",
    "Content/Data/threebody-hero-next.json",
    "Content/Chaoge/Wardrobe/M_BoWardrobe.uasset",
    "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low.uasset",
    "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh.uasset",
    "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Clothing/MHC_Bo_Candidate_Outfits.uasset",
    "Content/Chaoge/Cast/MH_Bo_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel.uasset",
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(p: pathlib.Path) -> str:
    return sha256_bytes(p.read_bytes())


def make_patch(a_path: pathlib.Path, b_path: pathlib.Path, rel: str) -> str:
    a = a_path.read_text(encoding="utf-8").splitlines(keepends=True)
    b = b_path.read_text(encoding="utf-8").splitlines(keepends=True)
    diff = difflib.unified_diff(a, b, fromfile="a/" + rel, tofile="b/" + rel, n=3)
    out = "".join(diff)
    if out and not out.endswith("\n"):
        out += "\n"
    return out


def write_baseline_hashes(refresh: bool):
    out = STAGE / "Baseline/baseline_hashes.json"
    if out.exists() and not refresh:
        return json.loads(out.read_text(encoding="utf-8"))
    data = {
        "tool": "CompanionFlow/make_patches.py",
        "createdAt": datetime.datetime.now().isoformat(timespec="seconds"),
        "projectRoot": str(ROOT),
        "targetBaseline": {},
        "projectControls": {},
    }
    for rel, _ in REL_TARGETS:
        base = STAGE / "Baseline" / rel
        cur = ROOT / rel
        data["targetBaseline"][rel] = {
            "baselineBytes": base.stat().st_size, "baselineSha256": sha256_file(base),
            "projectBytesAtSnapshot": cur.stat().st_size if cur.exists() else None,
            "projectSha256AtSnapshot": sha256_file(cur) if cur.exists() else None,
            "matchesProjectAtSnapshot": cur.exists() and sha256_file(cur) == sha256_file(base),
        }
    for rel in CONTROL_FILES:
        p = ROOT / rel
        data["projectControls"][rel] = {"exists": p.exists(), "bytes": p.stat().st_size if p.exists() else 0,
                                        "sha256": sha256_file(p) if p.exists() else None}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def preview_patch(patch_text: str, rel: str):
    lines = patch_text.splitlines()
    added = sum(1 for l in lines if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in lines if l.startswith("-") and not l.startswith("---"))
    hunks = sum(1 for l in lines if l.startswith("@@"))
    return {"file": rel, "added": added, "removed": removed, "hunks": hunks}


def replay(patch_file: pathlib.Path, sandbox: pathlib.Path, rels):
    """Copy baseline files into sandbox, git apply --check + git apply, compare to candidate bytes."""
    if sandbox.exists():
        shutil.rmtree(sandbox)
    sandbox.mkdir(parents=True, exist_ok=True)
    for rel in rels:
        dst = sandbox / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(STAGE / "Baseline" / rel, dst)
    git = shutil.which("git")
    info = {"patch": str(patch_file.relative_to(STAGE)), "git": git, "files": list(rels)}
    if not git:
        info["ok"] = False
        info["error"] = "git executable not found"
        return info
    env_args = [git, "apply", "--whitespace=nowarn"]
    chk = subprocess.run(env_args + ["--check", str(patch_file)], cwd=str(sandbox), capture_output=True, text=True)
    info["check_returncode"] = chk.returncode
    info["check_stderr"] = chk.stderr.strip()
    if chk.returncode != 0:
        info["ok"] = False
        return info
    ap = subprocess.run(env_args + [str(patch_file)], cwd=str(sandbox), capture_output=True, text=True)
    info["apply_returncode"] = ap.returncode
    info["apply_stderr"] = ap.stderr.strip()
    matches = {}
    for rel in rels:
        got = sandbox / rel
        cand = STAGE / "Candidate" / rel
        same = got.exists() and got.read_bytes() == cand.read_bytes()
        matches[rel] = {"matchesCandidateBytes": same, "sha256": sha256_file(got) if got.exists() else None,
                        "bytes": got.stat().st_size if got.exists() else None}
    info["matches"] = matches
    info["ok"] = ap.returncode == 0 and all(m["matchesCandidateBytes"] for m in matches.values())
    return info


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-baseline", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    patches_dir = STAGE / "Patches"
    patches_dir.mkdir(parents=True, exist_ok=True)
    baseline = write_baseline_hashes(args.refresh_baseline)

    result = {"tool": "CompanionFlow/make_patches.py", "patches": [], "replays": [], "baselineSnapshot": str(STAGE / "Baseline/baseline_hashes.json")}
    combined_parts = []
    for rel, pname in REL_TARGETS:
        a = STAGE / "Baseline" / rel
        b = STAGE / "Candidate" / rel
        text = make_patch(a, b, rel)
        pf = patches_dir / pname
        pf.write_text(text, encoding="utf-8", newline="\n")
        combined_parts.append(text)
        result["patches"].append({"path": str(pf.relative_to(STAGE)), **preview_patch(text, rel),
                                  "sha256": sha256_file(pf), "bytes": pf.stat().st_size})
    combined = "".join(combined_parts)
    cfile = patches_dir / "CompanionFlow_combined.patch"
    cfile.write_text(combined, encoding="utf-8", newline="\n")
    result["patches"].append({"path": str(cfile.relative_to(STAGE)), "combined": True,
                              "sha256": sha256_file(cfile), "bytes": cfile.stat().st_size})

    # individual replay: each patch against its baseline target
    for (rel, pname), p in zip(REL_TARGETS, result["patches"]):
        sb = STAGE / "Reports" / ("sandbox_replay_" + pname.replace(".patch", ""))
        r = replay(patches_dir / pname, sb, [rel])
        r["kind"] = "individual"
        result["replays"].append(r)
    # combined replay against both baseline targets
    sb = STAGE / "Reports/sandbox_replay_combined"
    r = replay(cfile, sb, [rel for rel, _ in REL_TARGETS])
    r["kind"] = "combined"
    result["replays"].append(r)
    # clean sandbox dirs after verification (inside stage only)
    for d in (STAGE / "Reports").glob("sandbox_replay_*"):
        shutil.rmtree(d, ignore_errors=True)
    result["all_replays_ok"] = all(r["ok"] for r in result["replays"])
    out = STAGE / "Reports/patch_replay.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.quiet:
        for p in result["patches"]:
            print("patch:", p)
        for r in result["replays"]:
            print("replay:", r["kind"], r["patch"], "ok=", r["ok"], "matches=", r.get("matches"), "stderr=", r.get("check_stderr") or r.get("apply_stderr") or "")
        print("baseline snapshot matches:", {k: v["matchesProjectAtSnapshot"] for k, v in baseline["targetBaseline"].items()})
        print("report:", out)
    return 0 if result["all_replays_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
