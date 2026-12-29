#!/usr/bin/env python3
"""朝歌 UE5 · UnrealSharp 暂存完整性校验（只读，不编译 UE、不启动进程）。

用法：python Stage/CSharp/Checks/verify_staging.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import zipfile

STAGE = pathlib.Path(__file__).resolve().parents[1]
PROJECT = STAGE.parents[1]
CHECKS = 0
FAILURES: list[str] = []


def check(cond: bool, name: str, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILURES.append(name + (f" :: {detail}" if detail else ""))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha512_file(path: pathlib.Path) -> str:
    h = hashlib.sha512()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_cpp(code: str) -> str:
    out = []
    i, n = 0, len(code)
    while i < n:
        c, c2 = code[i], code[i + 1] if i + 1 < n else ""
        if c == "/" and c2 == "/":
            while i < n and code[i] != "\n":
                i += 1
        elif c == "/" and c2 == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
        elif c == '"':
            i += 1
            while i < n:
                if code[i] == "\\":
                    i += 2
                elif code[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
            out.append('""')
        elif c == "'":
            i += 1
            while i < n:
                if code[i] == "\\":
                    i += 2
                elif code[i] == "'":
                    i += 1
                    break
                else:
                    i += 1
            out.append("''")
        else:
            out.append(c)
            i += 1
    return "".join(out)


def balanced(code: str) -> bool:
    stack: list[str] = []
    pairs = {")": "(", "]": "[", "}": "{"}
    for ch in strip_cpp(code):
        if ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack.pop() != pairs[ch]:
                return False
    return not stack


def main() -> int:
    manifest_path = STAGE / "manifest.json"
    check(manifest_path.exists(), "manifest.json exists")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    us = manifest.get("unrealSharp", {})
    dn = manifest.get("dotnet", {})

    # 1) 官方 UnrealSharp 归档哈希 + 源码逐文件一致
    archive = STAGE / "Downloads" / "UnrealSharp-2c1d078dd825fcaaec3fbc0fb5bc37b85c524321.zip"
    vendor = STAGE / "Vendor" / "UnrealSharp"
    commit = us.get("pinnedCommit", "")
    check(commit == "2c1d078dd825fcaaec3fbc0fb5bc37b85c524321", "pinned UnrealSharp commit")
    check(archive.exists(), "UnrealSharp archive retained")
    if archive.exists():
        archive_hash = sha256_file(archive)
        check(archive_hash == us.get("archiveSha256"), "UnrealSharp archive SHA256", archive_hash)
        check(archive_hash == "b1ebb524bb023d42ad9f5a4a5dfd75173c51cf87ffabf023583ce1707aa64612", "UnrealSharp archive SHA256 literal")
        sha_file = archive.with_suffix(".zip.sha256")
        check(sha_file.exists() and sha_file.read_text(encoding="ascii").strip().startswith(archive_hash), "UnrealSharp .sha256 sidecar")

        with zipfile.ZipFile(archive) as zf:
            prefix = f"UnrealSharp-{commit}/"
            archive_files = {n[len(prefix):]: zf.read(n) for n in zf.namelist() if not n.endswith("/") and n.startswith(prefix)}
            local_files = {p.relative_to(vendor).as_posix(): p for p in vendor.rglob("*") if p.is_file()}
            check(set(archive_files) == set(local_files), "Vendor file set equals official archive", f"archive={len(archive_files)} local={len(local_files)}")
            mismatched = [rel for rel, data in archive_files.items() if rel in local_files and sha256_bytes(data) != sha256_file(local_files[rel])]
            check(not mismatched, "Vendor bytes identical to official archive (zero modifications)", str(mismatched[:5]))
            check(len(archive_files) > 100, "Vendor archive extracted fully", str(len(archive_files)))

    license_path = vendor / "LICENSE"
    check(license_path.exists(), "UnrealSharp LICENSE exists")
    if license_path.exists():
        lic = license_path.read_text(encoding="utf-8")
        check("MIT License" in lic and "Copyright (c) 2026 UnrealSharp" in lic, "UnrealSharp LICENSE is MIT (2026 UnrealSharp)")
    readme = (vendor / "README.md").read_text(encoding="utf-8") if (vendor / "README.md").exists() else ""
    check("Unreal Engine 5.7 – 5.9" in readme and ".NET 10.0.5 or newer" in readme, "Official README states UE 5.7-5.9 and .NET 10.0.5+")
    netmode = (vendor / "Managed/UnrealSharp/UnrealSharp/NetMode.cs").read_text(encoding="utf-8") if (vendor / "Managed/UnrealSharp/UnrealSharp/NetMode.cs").exists() else ""
    check("UE_5_9_OR_LATER" in netmode, "UE 5.9 conditional present in UnrealSharp source")
    plugin_descriptor = json.loads((vendor / "UnrealSharp.uplugin").read_text(encoding="utf-8")) if (vendor / "UnrealSharp.uplugin").exists() else {}
    check(plugin_descriptor.get("FriendlyName") == "UnrealSharp", "UnrealSharp.uplugin valid")
    check((vendor / "UnrealSharp.Shared.props").exists(), "UnrealSharp.Shared.props present")

    # 2) 项目内隔离 .NET SDK
    dotnet_dir = STAGE / "DotNet"
    check((dotnet_dir / "dotnet.exe").exists(), "project-local dotnet.exe exists")
    check((dotnet_dir / "sdk/10.0.405").is_dir(), "project-local SDK 10.0.405 exists")
    check((dotnet_dir / "shared/Microsoft.NETCore.App/10.0.16").is_dir(), "project-local runtime 10.0.16 exists")
    check((dotnet_dir / "LICENSE.txt").exists() and (dotnet_dir / "ThirdPartyNotices.txt").exists(), ".NET license/notices retained")
    dotnet_zip = STAGE / "Downloads" / "dotnet-sdk-win-x64.zip"
    if dotnet_zip.exists():
        check(dotnet_zip.stat().st_size == dn.get("archiveBytes"), "dotnet archive bytes match manifest")
        check(sha512_file(dotnet_zip) == dn.get("archiveSha512"), "dotnet archive SHA512 matches Microsoft metadata record")
    check(dn.get("sha512VerifiedAgainstMicrosoftMetadata") is True, "dotnet SHA512 verification recorded")
    check(STAGE.joinpath("Downloads/dotnet-10.0-releases.json").exists(), "Microsoft releases.json record retained")
    check(STAGE.joinpath("Downloads/dotnet-install.ps1").exists(), "official dotnet-install.ps1 record retained")

    # 3) 活动工程暂存阶段未被触碰（base hashes + 插件/Script 未创建）
    base_hashes = json.loads((STAGE / "base-hashes.json").read_text(encoding="utf-8"))
    for rel, expected in base_hashes.items():
        path = PROJECT / rel
        check(path.exists() and sha256_file(path) == expected, f"active file unchanged: {rel}")
    check(not (PROJECT / "Plugins").exists(), "active Plugins/ not created during staging")
    check(not (PROJECT / "Script").exists(), "active Script/ not created during staging")

    # 4) 覆盖层结构 / 编码 / 括号 / 协议一致性
    overlay = STAGE / "Overlay"
    uproject = json.loads((overlay / "ChaogeUE5.uproject").read_text(encoding="utf-8-sig"))
    check([m.get("Name") for m in uproject.get("Modules", [])] == ["ChaogeUE5"], "overlay uproject keeps single ChaogeUE5 module")
    plugins = {p.get("Name"): p.get("Enabled") for p in uproject.get("Plugins", [])}
    check(plugins.get("UnrealSharp") is True, "overlay uproject enables UnrealSharp")
    check(plugins.get("ProceduralMeshComponent") is True and plugins.get("MetaHumanCharacter") is True, "existing plugins preserved")
    check("bEnableNamespaceSupport=False" in (overlay / "Config/DefaultUnrealSharp.ini").read_text(encoding="utf-8"), "namespace support pinned False")
    build_cs = (overlay / "Source/ChaogeUE5/ChaogeUE5.Build.cs").read_text(encoding="utf-8-sig")
    check('"Json"' in build_cs and "UnrealSharpCore" not in build_cs, "Build.cs adds Json, avoids hard UnrealSharpCore dependency")

    cpp_files = ["ChaogeFireBridge.h", "ChaogeFireBridge.cpp", "ChaogeGameMode.h", "ChaogeGameMode.cpp"]
    for name in cpp_files:
        raw = (overlay / "Source/ChaogeUE5" / name).read_bytes()
        text = raw.decode("utf-8-sig")
        check(raw.startswith(b"\xef\xbb\xbf"), f"{name}: UTF-8 BOM")
        check(balanced(text), f"{name}: balanced braces/parens/brackets")
        check(not re.search(r"TODO|FIXME|PLACEHOLDER", text), f"{name}: no placeholder tokens")

    bridge_cpp = (overlay / "Source/ChaogeUE5/ChaogeFireBridge.cpp").read_text(encoding="utf-8-sig")
    bridge_h = (overlay / "Source/ChaogeUE5/ChaogeFireBridge.h").read_text(encoding="utf-8-sig")
    gm_cpp = (overlay / "Source/ChaogeUE5/ChaogeGameMode.cpp").read_text(encoding="utf-8-sig")
    gm_h = (overlay / "Source/ChaogeUE5/ChaogeGameMode.h").read_text(encoding="utf-8-sig")
    check("/Script/UnrealSharp.ChaogeFireRulesBridge_C" in bridge_cpp, "C++ bridge class path matches UnrealSharp _C convention")
    check('BridgeFunctionName = TEXT("ApplyCommand")' in bridge_cpp, "C++ bridge function name ApplyCommand")
    check("ProcessEvent(Function, Params.GetData())" in bridge_cpp, "C++ bridge uses UE reflection ProcessEvent")
    bridge_code = strip_cpp(bridge_cpp) + strip_cpp(bridge_h)
    check("UnrealSharpCore" not in bridge_code and '#include "CS' not in bridge_cpp and '#include "UnrealSharp' not in bridge_cpp, "bridge source has no UnrealSharp header/module dependency")
    check("CastField<FStrProperty>" in bridge_cpp and "CPF_ReturnParm" in bridge_cpp, "bridge resolves string args by property flags")
    for decl in ["ResetAll(FFirePlayState& State)", "AddWood(FFirePlayState& State, int32 Count = 1)", "TryStrike(FFirePlayState& State, float* OutWarmthBonus = nullptr)", "Tick(FFirePlayState& State, float DeltaSeconds)", "ResetTransient(FFirePlayState& State)"]:
        check(decl in bridge_h, f"header declares {decl}")
    for method in ["ResetAll", "AddWood", "TryStrike", "Tick", "ResetTransient", "EvaluateWarmthAtHero", "TryInvokeManaged", "ResolveBridgeClass", "EnsureBridgeObject", "ExecuteStateRequest", "RecordManagedSuccess", "RecordFallback", "IsManagedClassPresent", "GetBackendSummary"]:
        check(f"FChaogeFireRulesBridge::{method}(" in bridge_cpp, f"bridge defines {method}")
    check("FireBridge.ResetAll(FireState)" in gm_cpp and "FireBridge.AddWood(FireState, 1)" in gm_cpp and "FireBridge.TryStrike(FireState, &WarmthBonus)" in gm_cpp and "FireBridge.Tick(FireState, DeltaSeconds)" in gm_cpp and "FireBridge.ResetTransient(FireState)" in gm_cpp and "FireBridge.EvaluateWarmthAtHero(" in gm_cpp, "GameMode routes all fire operations through bridge")
    check("FChaogeFireRulesBridge FireBridge;" in gm_h and '#include "ChaogeFireBridge.h"' in gm_h, "GameMode owns bridge and includes header")
    check("runtime.fire_backend" in gm_cpp and "GetBackendSummary()" in gm_cpp, "runtime self-test reports fire backend")

    protocol = (STAGE / "Source/ChaogeFireRules/FireRulesProtocol.cs").read_text(encoding="utf-8")
    bridge_cs = (overlay / "Script/ChaogeFireRulesBridge.cs").read_text(encoding="utf-8")
    for op in ["resetAll", "resetTransient", "addWood", "tick", "strike", "warmth"]:
        check(f'"{op}"' in protocol and f'TEXT("{op}")' in bridge_cpp, f"protocol op wired both sides: {op}")
    for key in ["woodCarried", "woodCollected", "strikeCount", "lit", "strikeCooldown", "sparkTimer", "igniteTimer", "burnTime", "sparkBurstSerial", "feedbackSerial"]:
        check(f'"{key}"' in protocol and f'TEXT("{key}")' in bridge_cpp, f"state field wired both sides: {key}")
    for key in ["nearB", "litB", "otherLitNear", "heroX", "heroY", "fireX", "fireY", "heroYawDeg", "crouched", "warmth", "facingDot", "ratePerSec", "tier", "backToFire", "facingFire", "leeward", "nearOtherLitFire"]:
        check(f'"{key}"' in protocol and f'TEXT("{key}")' in bridge_cpp, f"warmth field wired both sides: {key}")
    check("[UClass]" in bridge_cs and "partial class UChaogeFireRulesBridge : UObject" in bridge_cs, "C# bridge defines partial UClass : UObject")
    check("[UFunction(FunctionFlags.BlueprintCallable)]" in bridge_cs and "public string ApplyCommand(string requestJson)" in bridge_cs, "C# bridge defines BlueprintCallable string ApplyCommand(string)")
    check("FireRulesProtocol.Execute(requestJson)" in bridge_cs, "C# bridge delegates to tested stateless protocol")

    script_dir = overlay / "Script"
    csproj = (script_dir / "ChaogeGameplay.csproj").read_text(encoding="utf-8")
    import_count = len(re.findall(r"<Import\s+Project=\"\.\.\\Plugins\\UnrealSharp\\UnrealSharp\.Shared\.props\"\s*/>", csproj))
    check(import_count == 1, "ChaogeGameplay.csproj imports official UnrealSharp.Shared.props exactly once")
    check("<Compile Include=\"..\\Stage" not in csproj, "gameplay csproj compiles Script-local FireRules (watched for hot reload)")
    rules = sorted((STAGE / "Source/ChaogeFireRules").glob("*.cs"))
    check(len(rules) == 4, "4 pure C# rule source files", str([p.name for p in rules]))
    check((script_dir / "global.json").exists(), "overlay Script/global.json present")

    # 5) 脚本存在且带 BOM
    for script in ["Activate-UnrealSharp.ps1", "Build-Rules.ps1", "OpenEditor-WithUnrealSharp.ps1"]:
        path = STAGE / script
        check(path.exists(), f"{script} exists")
        if path.exists():
            raw = path.read_bytes()
            check(raw.startswith(b"\xef\xbb\xbf"), f"{script}: UTF-8 BOM")
            check(len(raw.decode("utf-8-sig")) > 200, f"{script}: readable non-trivial content")
    act = (STAGE / "Activate-UnrealSharp.ps1").read_text(encoding="utf-8-sig")
    check("exit 20" in act and "UnrealEditor" in act and "DryRun" in act, "activation script guards running editor with exit 20 and supports DryRun")
    check("UE_USE_SYSTEM_DOTNET" in act and "UE5Rules_DefineConstants" in act and "UE_5_8_OR_LATER" in act, "activation script sets installed-engine net10 workaround env")
    check("-MaxParallelActions=2" in act and "-ExtraArguments=-m:2" in act, "activation script caps build concurrency")
    check("BuildUserSolution" in act and "ChaogeGameplay.dll" in act, "activation script verifies user solution build")

    print(f"CHECKS={CHECKS} PASSED={CHECKS - len(FAILURES)} FAILED={len(FAILURES)}")
    if FAILURES:
        for failure in FAILURES:
            print("FAIL:", failure)
        print("RESULT=FAIL")
        return 1
    print("RESULT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
