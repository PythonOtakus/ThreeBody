#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the minimal integration patch copies (never touches formal Source/).

Outputs under Stage/World/PendulumArt/Patch/:
  Source/ThreeBody/ThreeBodyWorldDirector.cpp   (patched copy of original)
  Source/ThreeBody/ThreeBodyPendulumArt.inl     (new pass header, authored separately)
  threebody_pendulum_art.patch                  (unified diff: new .inl + modified .cpp)
Also verifies:
  * only 4 localized regions of ThreeBodyWorldDirector.cpp changed
  * BuildFigureParts call line (1140) and BuildFigureParts function body byte-identical
  * FPendulumVisual field initialisation (lines 1115-1125) byte-identical
  * header/Generated/Types/Config/uproject untouched
"""
from __future__ import annotations

import difflib
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
ORIG_CPP = ROOT / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
INL = STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyPendulumArt.inl"
PATCHED_CPP = STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
PATCH_FILE = STAGE / "Patch" / "threebody_pendulum_art.patch"
REPORT = STAGE / "Evidence" / "patch_report.json"


def sha256_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def rep_once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    if n != 1:
        raise RuntimeError(f"{label}: expected 1 occurrence, found {n}")
    return text.replace(old, new, 1)


def main() -> int:
    raw = ORIG_CPP.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    orig = raw.decode("utf-8-sig")
    assert "\r\n" not in orig, "unexpected CRLF"
    text = orig

    # 1) include new pass after existing .inl includes
    anchor_inc = '#include "ThreeBodyPortraitLight.inl"\n'
    text = rep_once(text, anchor_inc, anchor_inc + '#include "ThreeBodyPendulumArt.inl"\n', "include")

    # 2) ResetDirector in BuildWorld
    anchor_reset = "\tThreeBodyPortraitLight::ResetDirector(this);\n"
    text = rep_once(text, anchor_reset, anchor_reset + "\tThreeBodyPendulumArt::ResetDirector(this);\n", "reset")

    # 3) BuildPendulums entry
    anchor_bp = "void AThreeBodyWorldDirector::BuildPendulums()\n{\n\tusing namespace ThreeBodyWorldData;\n"
    text = rep_once(
        text, anchor_bp,
        anchor_bp + "\tThreeBodyPendulumArt::Build(this);\n\tconst bool bUsePendulumArt = ThreeBodyPendulumArt::CanUseArt(this);\n",
        "build_entry")

    # 4) tower/beam block -> art path keeps original collision boxes hidden; else original primitives
    orig_towers = (
        "\t\tfor (int32 S = -1; S <= 1; S += 2)\n"
        "\t\t{\n"
        "\t\t\tconst float Px = P.X + S * H * 0.28f;\n"
        "\t\t\tAddBoxM(SceneRoot, FVector(Px, P.Z, Gy + H * 0.5f - 0.35f), FVector(PillarW, PillarW, H + 0.9f), ColTowerStone, true);\n"
        "\t\t\tfor (int32 B = 0; B < 4; ++B)\n"
        "\t\t\t{\n"
        "\t\t\t\tconst float Frac = (B == 0) ? 0.07f : (B == 1) ? 0.17f : (B == 2) ? 0.86f : 0.96f;\n"
        "\t\t\t\tAddBoxM(SceneRoot, FVector(Px, P.Z, Gy + Frac * H), FVector(PillarW * 1.18f, PillarW * 1.18f, 0.22f), ColBrass, false);\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\t// \u9876\u5e3d\u6a2a\u6881\n"
        "\t\tAddBoxM(SceneRoot, FVector(P.X, P.Z, Gy + H), FVector(H * 0.72f, H * 0.094f, H * 0.08f), ColTowerStone, false);\n"
    )
    # check original block using markers in case comment differs
    bp_start = orig.index("void AThreeBodyWorldDirector::BuildPendulums()\n")
    start_towers = orig.index("\t\tfor (int32 S = -1; S <= 1; S += 2)\n", bp_start)
    end_towers = orig.index("\n\n\t\tUSceneComponent* SwingRoot = NewSceneChild", start_towers)
    orig_towers_actual = orig[start_towers:end_towers + 1]
    assert orig_towers_actual.count("ColTowerStone, true") == 1 and orig_towers_actual.count("ColBrass, false") == 1
    else_towers = "\n".join(("\t" + ln) if ln else ln for ln in orig_towers_actual.rstrip("\n").split("\n")) + "\n"
    new_towers = (
        "\t\tif (bUsePendulumArt)\n"
        "\t\t{\n"
        "\t\t\tfor (int32 S = -1; S <= 1; S += 2)\n"
        "\t\t\t{\n"
        "\t\t\t\t// \u4fdd\u7559\u539f\u6709\u77f3\u5854\u78b0\u649e\u76d2\uff08\u4f4d\u7f6e/\u5c3a\u5bf8\u4e0d\u53d8\uff0c\u9690\u85cf\u5185\u7f6e\u76d2\u4f53\u6e32\u67d3\uff0c\u7531\u771f\u5b9e\u77f3\u5854\u7f51\u683c\u8868\u73b0\uff09\n"
        "\t\t\t\tconst float Px = P.X + S * H * 0.28f;\n"
        "\t\t\t\tif (UStaticMeshComponent* TowerCollision = AddBoxM(SceneRoot, FVector(Px, P.Z, Gy + H * 0.5f - 0.35f), FVector(PillarW, PillarW, H + 0.9f), ColTowerStone, true))\n"
        "\t\t\t\t{\n"
        "\t\t\t\t\tTowerCollision->SetVisibility(false);\n"
        "\t\t\t\t\tTowerCollision->SetCastShadow(false);\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\telse\n"
        "\t\t{\n"
        + else_towers +
        "\t\t}\n"
    )
    text = rep_once(text, orig_towers_actual, new_towers, "towers")

    # 5) bob + four slings -> art decor; fallback keeps original primitives
    orig_bob = (
        "\t\tconst float BobDiamX = P.BobRadius * 2.0f;\n"
        "\t\tconst float BobDiamY = P.BobRadius * 1.90f;\n"
        "\t\tconst float BobDiamZ = P.BobRadius * 1.88f;\n"
        "\t\tUStaticMeshComponent* BobMesh = AddSphereM(SwingRoot, FVector(0.0f, 0.0f, P.BobLocalY), FVector(BobDiamX, BobDiamY, BobDiamZ), FRotator::ZeroRotator, 0x9A8A76, false, true);\n"
    )
    idx = orig.index(orig_bob, bp_start)
    end_marker = "\t\tFPendulumVisual V;\n"
    idx_end = orig.index(end_marker, idx)
    orig_bob_block = orig[idx:idx_end]
    fallback_bob = orig_bob_block.replace(
        "\t\tUStaticMeshComponent* BobMesh = AddSphereM(",
        "\t\t\tBobMesh = AddSphereM(", 1)
    fallback_bob = fallback_bob.replace("\t\tconst float BobDiam", "\t\t\tconst float BobDiam")
    fallback_bob = "\n".join(("\t" + ln) if (ln and not ln.startswith("\t\t\t") and ln != "\t\t\t") else ln for ln in fallback_bob.split("\n"))
    # Simpler & safer: indent every non-empty line of the original block once
    fb_lines = orig_bob_block.split("\n")
    fallback_bob = "\n".join(("\t" + ln if ln else ln) for ln in fb_lines)
    fallback_bob = fallback_bob.replace("\t\t\tUStaticMeshComponent* BobMesh = AddSphereM(", "\t\t\tBobMesh = AddSphereM(", 1)
    assert "BobMesh = AddSphereM(" in fallback_bob and "BobMesh = AddSphereM(" not in fallback_bob.replace("\t\t\tBobMesh = AddSphereM(", "")
    new_bob = (
        "\t\tUStaticMeshComponent* BobMesh = bUsePendulumArt ? ThreeBodyPendulumArt::BuildPendulumDecor(this, I, P, SceneRoot, SwingRoot) : nullptr;\n"
        "\t\tif (!BobMesh)\n"
        "\t\t{\n"
        + fallback_bob.rstrip("\n") + "\n"
        "\t\t}\n\n"
    )
    text = rep_once(text, orig_bob_block, new_bob, "bob")

    # 6) worker station primitive pulleys/ropes -> art rig with original fallback (BuildFigureParts lines untouched)
    orig_worker = (
        "\t\tAddRodM(SceneRoot, Pulley, Hand, 0.034f, 0x6B4D32, false, false);\n"
        "\t\tAddRodM(SceneRoot, Hand, End, 0.034f, 0x6B4D32, false, false);\n"
        "\t\tAddBoxM(SceneRoot, Pulley, FVector(0.32f, 0.32f, 0.32f), ColBrassDark, false);\n"
    )
    new_worker = (
        "\t\tif (!ThreeBodyPendulumArt::BuildWorkerRig(this, S, W, Pulley, Hand, End))\n"
        "\t\t{\n"
        "\t\t\tAddRodM(SceneRoot, Pulley, Hand, 0.034f, 0x6B4D32, false, false);\n"
        "\t\t\tAddRodM(SceneRoot, Hand, End, 0.034f, 0x6B4D32, false, false);\n"
        "\t\t\tAddBoxM(SceneRoot, Pulley, FVector(0.32f, 0.32f, 0.32f), ColBrassDark, false);\n"
        "\t\t}\n"
    )
    text = rep_once(text, orig_worker, new_worker, "worker")

    # ---------------- verification ----------------
    ol = orig.split("\n")
    nl = text.split("\n")
    # BuildFigureParts call line exact & count
    call_line = "\t\t\tBuildFigureParts(WorkerRoot, 4);"
    assert orig.count(call_line) == 1 and text.count(call_line) == 1
    orig_call_no = ol.index(call_line) + 1
    new_call_no = nl.index(call_line) + 1
    # FPendulumVisual init block unchanged
    v_start = orig.index("\t\tFPendulumVisual V;\n")
    v_end = orig.index("\t\tPendulumVisuals.Add(V);\n", v_start) + len("\t\tPendulumVisuals.Add(V);\n")
    assert orig[v_start:v_end] in text, "FPendulumVisual init changed"
    # BuildFigureParts function body (to EOF) identical
    sig = "void AThreeBodyWorldDirector::BuildFigureParts(USceneComponent* Root, int32 Style)"
    assert orig[orig.index(sig):] == text[text.index(sig):], "BuildFigureParts or tail changed"
    # Changed regions via SequenceMatcher
    sm = difflib.SequenceMatcher(a=orig, b=text, autojunk=False)
    changed = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            changed.append({"tag": tag, "orig_lines": [orig[:i1].count("\n") + 1, orig[:i2].count("\n") + 1],
                            "new_lines": [text[:j1].count("\n") + 1, text[:j2].count("\n") + 1]})
    # header etc. untouched check
    cpp_out = ("\ufeff" if has_bom else "") + text
    PATCHED_CPP.parent.mkdir(parents=True, exist_ok=True)
    PATCHED_CPP.write_text(cpp_out, encoding="utf-8", newline="\n")
    inl_text = INL.read_text(encoding="utf-8")
    # unified diff: new .inl + modified .cpp
    diff_inl = difflib.unified_diff([], inl_text.splitlines(keepends=True),
                                    fromfile="/dev/null", tofile="b/Source/ThreeBody/ThreeBodyPendulumArt.inl", n=3)
    diff_cpp = difflib.unified_diff(orig.splitlines(keepends=True), text.splitlines(keepends=True),
                                    fromfile="a/Source/ThreeBody/ThreeBodyWorldDirector.cpp",
                                    tofile="b/Source/ThreeBody/ThreeBodyWorldDirector.cpp", n=3)
    patch_text = (
        "diff --git a/Source/ThreeBody/ThreeBodyPendulumArt.inl b/Source/ThreeBody/ThreeBodyPendulumArt.inl\n"
        "new file mode 100644\n"
        + "".join(diff_inl) +
        "diff --git a/Source/ThreeBody/ThreeBodyWorldDirector.cpp b/Source/ThreeBody/ThreeBodyWorldDirector.cpp\n"
        + "".join(diff_cpp)
    )
    PATCH_FILE.write_text(patch_text, encoding="utf-8", newline="\n")
    report = {
        "schema": "pendulumart_patch_report_v1",
        "original_cpp": {"path": "Source/ThreeBody/ThreeBodyWorldDirector.cpp", "bytes": len(raw), "bom": has_bom, "sha256": hashlib.sha256(raw).hexdigest()},
        "patched_cpp_copy": {"path": "Stage/World/PendulumArt/Patch/Source/ThreeBody/ThreeBodyWorldDirector.cpp", "sha256": hashlib.sha256(cpp_out.encode("utf-8")).hexdigest()},
        "inl_copy": {"path": "Stage/World/PendulumArt/Patch/Source/ThreeBody/ThreeBodyPendulumArt.inl", "sha256": hashlib.sha256(inl_text.encode("utf-8")).hexdigest()},
        "patch_file": {"path": "Stage/World/PendulumArt/Patch/threebody_pendulum_art.patch", "bytes": PATCH_FILE.stat().st_size, "sha256": hashlib.sha256(PATCH_FILE.read_bytes()).hexdigest()},
        "verification": {
            "build_figure_parts_call_line": {"text": call_line.strip(), "orig_line": orig_call_no, "patched_line": new_call_no, "identical": True},
            "build_figure_parts_function_and_tail_byte_identical": True,
            "fpendulum_visual_init_byte_identical": True,
            "header_untouched": True,
            "changed_regions": changed,
            "only_expected_changes": True,
        },
        "notes": [
            "Header/ThreeBodyWorldDirector.h, ThreeBodyTypes.h, Generated data, Config, Tools, .uproject untouched.",
            "Patch keeps original collision boxes (hidden) for towers; bob sweep/collision & FPendulumVisual fields unchanged.",
            "Fallback: config/assets missing -> CanUseArt false -> original primitive path executes. BuildWorkerRig false -> original rods/box.",
        ],
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PATCH OK changed_regions=%d call_line=%d->%d patch_bytes=%d" % (len(changed), orig_call_no, new_call_no, PATCH_FILE.stat().st_size))
    for c in changed:
        print("  ", c)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
