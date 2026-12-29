#!/usr/bin/env python3
"""
朝歌 UE5 静态校验（无 UE5 环境时尽可能发现工程配置、UHT/链接与 C++ 语法级错误）。
覆盖：
  * .uproject / Build.cs / Target.cs / Config 关键项
  * 模块 API 宏、UCLASS/GENERATED_BODY/generated.h 顺序、头文件自包含
  * 头文件声明的成员函数是否都有定义（避免链接错误）
  * 生成的 ThreeBodyWorldData 符号是否都在头文件中声明
  * 本地 #include 是否存在；是否只引用 /Engine/ 内置资源、无联网
  * 源文件 UTF-8 BOM、括号/花括号平衡、常见笔误与 LWC double/float 模板推导错误
  * 输入轴与 DefaultInput.ini 的一一对应、GameMode 类路径、按键绑定
  * HUD API 调用参数数量、交互/玩法状态覆盖
用法：python Tools/verify_ue_static.py
"""
from __future__ import annotations
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "Source" / "ThreeBody"
CONFIG = ROOT / "Config"
passes, failures, warnings = 0, [], []


def check(cond, name, detail=""):
    global passes
    if cond:
        passes += 1
    else:
        failures.append(name + (" — " + str(detail) if detail else ""))


def read(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8-sig")


def strip_comments_strings(code: str) -> str:
    """移除注释、字符串和字符字面量，供括号匹配与结构扫描。"""
    out = []
    i, n = 0, len(code)
    while i < n:
        c = code[i]
        if c == "/" and i + 1 < n and code[i + 1] == "/":
            while i < n and code[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and code[i + 1] == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
            continue
        if c == '"':
            i += 1
            while i < n:
                if code[i] == "\\":
                    i += 2
                    continue
                if code[i] == '"':
                    i += 1
                    break
                i += 1
            out.append('""')
            continue
        if c == "'":
            i += 1
            while i < n:
                if code[i] == "\\":
                    i += 2
                    continue
                if code[i] == "'":
                    i += 1
                    break
                i += 1
            out.append("''")
            continue
        out.append(c)
        i += 1
    return "".join(out)


cpp_files = sorted(p for p in SRC.glob("*.cpp"))
h_files = sorted(p for p in SRC.glob("*.h"))
inl_files = sorted(p for p in SRC.glob("*.inl"))
cs_files = sorted((ROOT / "Source").glob("*.cs")) + sorted(SRC.glob("*.cs"))
all_cpp = {p.name: read(p) for p in cpp_files}
all_h = {p.name: read(p) for p in h_files}
all_inl = {p.name: read(p) for p in inl_files}
all_impl_text = "\n".join(list(all_cpp.values()) + list(all_inl.values()))
gen_cpp_path = SRC / "Generated" / "ThreeBodyWorldData.cpp"
gen_h_path = SRC / "Generated" / "ThreeBodyWorldData.h"

# ---------------------------------------------------------------------------
# 1. 工程 / 构建配置
# ---------------------------------------------------------------------------
uproj_path = ROOT / "ThreeBody.uproject"
check(uproj_path.exists(), "ThreeBody.uproject 存在")
uproj = json.loads(read(uproj_path)) if uproj_path.exists() else {}
mods = [m.get("Name") for m in uproj.get("Modules", [])]
check(mods == ["ThreeBody"], "uproject 模块 = ThreeBody", mods)
check(any(p.get("Name") == "ProceduralMeshComponent" and p.get("Enabled") for p in uproj.get("Plugins", [])), "启用内置 ProceduralMeshComponent 插件")
check(isinstance(uproj.get("EngineAssociation"), str) and len(uproj.get("EngineAssociation", "")) > 0, "EngineAssociation 已设置", uproj.get("EngineAssociation"))
check((ROOT / "Source" / "ThreeBody.Target.cs").exists() and (ROOT / "Source" / "ThreeBodyEditor.Target.cs").exists(), "Game/Editor Target.cs 存在")
build_cs = read(SRC / "ThreeBody.Build.cs") if (SRC / "ThreeBody.Build.cs").exists() else ""
for dep in ["Core", "CoreUObject", "Engine", "InputCore", "RHI", "ProceduralMeshComponent"]:
    check('"' + dep + '"' in build_cs, "Build.cs 依赖 " + dep)
check("ModuleRules" in build_cs and "ThreeBody" in build_cs, "Build.cs 类名/模块名")
for tf in ["ThreeBody.Target.cs", "ThreeBodyEditor.Target.cs"]:
    t = read(ROOT / "Source" / tf) if (ROOT / "Source" / tf).exists() else ""
    check("ExtraModuleNames.Add(\"ThreeBody\")" in t and "BuildSettingsVersion.Latest" in t and "EngineIncludeOrderVersion.Latest" in t, tf + " 配置（Latest，跨 5.x 版本）")

eng_ini = read(CONFIG / "DefaultEngine.ini") if (CONFIG / "DefaultEngine.ini").exists() else ""
game_ini = read(CONFIG / "DefaultGame.ini") if (CONFIG / "DefaultGame.ini").exists() else ""
input_ini = read(CONFIG / "DefaultInput.ini") if (CONFIG / "DefaultInput.ini").exists() else ""
check("GameDefaultMap=/Engine/Maps/Entry" in eng_ini, "默认地图 /Engine/Maps/Entry")
check("GlobalDefaultGameMode=/Script/ThreeBody.ThreeBodyGameMode" in eng_ini, "默认 GameMode 指向 C++ 类")
check("DefaultGravityZ=-1500.000000" in eng_ini, "工程重力 -1500 cm/s²")
check("r.DefaultFeature.AutoExposure=False" in eng_ini, "关闭自动曝光以固定四天象光照")
check("+DirectoriesToAlwaysCook=(Path=\"/Engine/BasicShapes\")" in game_ini and "+MapsToCook=(FilePath=\"/Engine/Maps/Entry\")" in game_ini, "打包包含内置基础网格与 Entry 地图")
check("bEnableLegacyInputScales=True" in input_ini, "启用旧式轴灵敏度")
axes = re.findall(r'\+AxisMappings=\(AxisName="([^"]+)",Scale=([-0-9.]+),Key=([^)]+)\)', input_ini)
axis_names = {a[0] for a in axes}
for ax in ["MoveForward", "MoveRight", "Turn", "LookUp"]:
    check(ax in axis_names, "DefaultInput.ini 轴映射 " + ax)
px = [a for a in axes if a[0] == "MoveForward"]
check(any(a[1] == "1.000000" and a[2] == "W" for a in px) and any(a[1] == "-1.000000" and a[2] == "S" for a in px), "W/S → MoveForward ±1")
rx = [a for a in axes if a[0] == "MoveRight"]
check(any(a[1] == "1.000000" and a[2] == "D" for a in rx) and any(a[1] == "-1.000000" and a[2] == "A" for a in rx), "D/A → MoveRight ±1")
lx = [a for a in axes if a[0] == "LookUp"]
check(len(lx) == 1 and lx[0][2] == "MouseY" and lx[0][1] == "1.000000", "LookUp 使用 MouseY 且同号（物理鼠标上移→Pitch 增大→仰视）")
check("Sensitivity=0.070000" in input_ini, "鼠标灵敏度设置")

# ---------------------------------------------------------------------------
# 2. 模块 / UHT 结构
# ---------------------------------------------------------------------------
impl = all_cpp.get("ThreeBody.cpp", "")
check('IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, ThreeBody, "ThreeBody")' in impl, "IMPLEMENT_PRIMARY_GAME_MODULE")
api_macro = "THREEBODY_API"
uclass_headers = []
for name, text in all_h.items():
    if "UCLASS(" in text:
        uclass_headers.append(name)
        incs = [l.strip() for l in text.splitlines() if l.strip().startswith("#include")]
        check(bool(incs) and incs[-1] == '#include "' + name[:-2] + '.generated.h"', name + ": generated.h 是最后一个 include", incs[-1] if incs else "")
        check(text.find('#include "' + name[:-2] + '.generated.h"') < text.find("UCLASS("), name + ": generated.h 位于 UCLASS 之前")
        check("GENERATED_BODY()" in text, name + ": GENERATED_BODY")
        check(api_macro in text or name == "ThreeBodyTypes.h", name + ": 模块 API 宏")
        check(re.search(r'class\s+' + api_macro + r'\s+[AU]\w+\s*:\s*public\s+[AU]\w+', text) is not None, name + ": 继承自 UE 基类")
check(len(uclass_headers) == 7, "7 个 UCLASS 头（核心 5 + FireFX + HeroAppearance）", uclass_headers)
core_uclass = {"ThreeBodyCharacter.h", "ThreeBodyGameMode.h", "ThreeBodyHUD.h", "ThreeBodyPlayerController.h", "ThreeBodyWorldDirector.h"}
check(core_uclass.issubset(set(uclass_headers)), "核心 5 个 UCLASS 头存在", uclass_headers)
mods_h = all_h.get("ThreeBody.h", "")
check("DECLARE_LOG_CATEGORY_EXTERN(LogThreeBody" in mods_h and "DEFINE_LOG_CATEGORY(LogThreeBody)" in impl, "LogThreeBody 日志分类声明/定义")

# 括号平衡、BOM
for p in cpp_files + h_files:
    if p.name == "ThreeBody.cpp" or p.name == "ThreeBody.h":
        # 纯 ASCII 文件可不带 BOM
        pass
    text = read(p)
    stripped = strip_comments_strings(text)
    for o, c in (("{", "}"), ("(", ")"), ("[", "]")):
        check(stripped.count(o) == stripped.count(c), f"{p.name}: {o}{c} 平衡", f"{stripped.count(o)} vs {stripped.count(c)}")
    raw = p.read_bytes()
    if any(b > 0x7F for b in raw):
        check(raw.startswith(b"\xEF\xBB\xBF"), f"{p.name}: 含中文且带 UTF-8 BOM")
    else:
        check(True, f"{p.name}: ASCII 源文件")

for p in [gen_h_path, gen_cpp_path]:
    raw = p.read_bytes()
    check(raw.startswith(b"\xEF\xBB\xBF"), p.name + ": UTF-8 BOM")

# ---------------------------------------------------------------------------
# 3. 头文件声明 → cpp 定义完整性（粗粒度但覆盖所有类）
# ---------------------------------------------------------------------------
def class_names(header_text: str):
    return re.findall(r'class\s+' + api_macro + r'\s+([AU]\w+)\s*:\s*public', header_text)

def _extract_sig_name(sig: str):
    s = sig.strip()
    s = re.sub(r'^(?:(?:public|private|protected)\s*:\s*)+', '', s).strip()
    if not s or "UPROPERTY" in s or s.startswith("#"):
        return None
    s = re.sub(r'^(?:UFUNCTION|UPROPERTY|GENERATED_BODY|static|virtual|inline|explicit|FORCEINLINE|FORCENOINLINE)\s*(?:\([^)]*\))?\s*', '', s, flags=re.S).strip()
    m = re.match(r'^(?:[A-Za-z_][\w:<>*&,\s]*?\s+)?(~?A\w+|\w+)\s*\((.*)\)\s*(const)?\s*(override)?\s*(final)?$', s, flags=re.S)
    if not m:
        return None
    name = m.group(1)
    if name in ("UPROPERTY", "UFUNCTION", "GENERATED_BODY") or "=" in s.split("(")[0]:
        return None
    return name


def declared_methods(header_text: str, cls: str):
    """返回 (需要在 cpp 定义的成员函数名, 带内联函数体的成员函数名)。"""
    header_text = re.sub(r'/\*.*?\*/', '', header_text, flags=re.S)
    start = header_text.find("class " + api_macro + " " + cls)
    if start < 0:
        return [], []
    # 类体起点是 class 声明行末尾的 {（GENERATED_BODY() 之后已有内联成员函数体，不能从它之后找）
    body_start = header_text.find("{", start)
    depth, i, n = 0, body_start, len(header_text)
    body_end = None
    while i < n:
        if header_text[i] == "{":
            depth += 1
        elif header_text[i] == "}":
            depth -= 1
            if depth == 0:
                body_end = i
                break
        i += 1
    body = header_text[body_start + 1:body_end]
    # 抽取内联函数签名，并把函数体替换为 ;（嵌套结构体/枚举体一并跳过）
    cleaned, inline_names, i, n = [], [], 0, len(body)
    while i < n:
        if body.startswith("//", i):
            while i < n and body[i] != "\n":
                i += 1
            continue
        if body[i] == "{":
            # 当前语句（上一个 ; 之后到 { 之前）若像函数声明，即为内联函数
            joined = "".join(cleaned)
            sig = joined.rsplit(";", 1)[-1]
            nm = _extract_sig_name(sig)
            if nm:
                inline_names.append(nm)
            d, i = 1, i + 1
            while i < n and d:
                if body[i] == "{":
                    d += 1
                elif body[i] == "}":
                    d -= 1
                i += 1
            # 内联函数体之后加分隔符；若是构造函数初始化列表后的函数体，也在此结束
            cleaned.append(";")
            continue
        cleaned.append(body[i])
        i += 1
    clean = "".join(cleaned)
    names = []
    for stmt in clean.split(";"):
        s = stmt.strip()
        if not s:
            continue
        nm = _extract_sig_name(s)
        if nm and nm not in inline_names:
            names.append(nm)
    return names, inline_names

def has_definition(cpp_text: str, cls: str, method: str) -> bool:
    return re.search(r'\b' + re.escape(cls) + r'::' + re.escape(method) + r'\s*\(', cpp_text) is not None

for hname, htext in all_h.items():
    for cls in class_names(htext):
        dms, inls = declared_methods(htext, cls)
        for m in dms:
            check(has_definition(all_impl_text, cls, m), f"{cls}::{m} 在源码（cpp/inl）中有定义")
        # 类外定义的每个 Class::method 是否在头文件声明过（含内联）；StaticClass 等由 UCLASS 宏生成
        for m in set(re.findall(r'\b' + cls + r'::(~?\w+)\s*\(', all_impl_text)):
            if m in {"StaticClass", "GetPrivateStaticClass"}:
                continue
            check(m in dms or m in inls, f"{cls}::{m} 已声明于 {hname}")

# ---------------------------------------------------------------------------
# 4. 生成符号 / include / 资源 / 联网检查
# ---------------------------------------------------------------------------
gen_h = read(gen_h_path) if gen_h_path.exists() else ""
gen_cpp = read(gen_cpp_path) if gen_cpp_path.exists() else ""
gen_summary = json.loads(read(ROOT / "Tools" / "export-summary.json"))
for hname, text in all_h.items():
    if hname.startswith("ThreeBodyWorldData"):
        continue
    for sym in ["TerrainCols", "NumRegions", "NumRoutes", "NumPendulums", "NumFires", "NumFloes", "NumPoles", "NumTrees", "NumWoodPickups", "NumScrollPickups", "NumSkies", "NumPyramidIndices"]:
        pass
# 收集所有 `ThreeBodyWorldData::Symbol` 引用，必须出现在生成头文件声明中
symbols_used = set()
for name, text in list(all_h.items()) + list(all_cpp.items()):
    if name.startswith("ThreeBodyWorldData"):
        continue
    symbols_used |= set(re.findall(r'ThreeBodyWorldData::(\w+)', text))
for sym in sorted(symbols_used):
    check(re.search(r'\b' + re.escape(sym) + r'\b', gen_h) is not None, "ThreeBodyWorldData::" + sym + " 已在生成头文件声明")
# 生成 cpp 里的每个函数体符号定义
for sym in ["Regions", "Spawns", "Routes", "RoutePoints", "RiftLine", "HotWater", "SoakWater", "LakeHotOutline", "LakeSoakOutline", "Floes", "Pendulums", "WorkerStations", "Fires", "Poles", "Trees", "WoodPickups", "ScrollPickups", "FollowerH", "StarSites", "Boulders", "Skies", "PyramidVertices", "PyramidIndices", "PyramidCorners", "TerrainHeights", "MapColors", "TerrainChunkColors", "ExportContentSha256", "ExportSourceSha256"]:
    check(re.search(r'\b' + sym + r'\b', gen_h) is not None and re.search(r'\b' + sym + r'\b', gen_cpp) is not None, "生成符号定义/声明 " + sym)
check(gen_summary["contentSha256"] in gen_cpp, "生成 cpp 含最新内容哈希")

# 本地 include 存在性 + 外部资源限制
local_headers = {p.name for p in SRC.iterdir() if p.is_file()}
engine_root_headers = {"CoreMinimal.h", "TextureResource.h", "InputCoreTypes.h", "ProceduralMeshComponent.h", "DynamicRHI.h", "UnrealClient.h", "CanvasItem.h"}
for name, text in list(all_h.items()) + list(all_cpp.items()):
    for inc in re.findall(r'#include\s+"([^"]+)"', text):
        if inc.startswith("Generated/"):
            check((SRC / inc).exists(), f"{name}: include {inc} 存在")
        elif "/" not in inc:
            check(inc in local_headers or inc in engine_root_headers or inc.endswith(".generated.h"), f"{name}: 头文件 include {inc} 可解析")
        elif inc.startswith(("Engine/", "GameFramework/", "Components/", "Camera/", "Materials/", "Modules/", "UObject/", "InputCore", "Misc/", "HAL/", "Math/", "Animation/", "Dom/", "Policies/", "Serialization/")):
            pass
        else:
            check(False, f"{name}: 未预期的引擎头路径 {inc}")
    for bad in ["http://", "https://", "TODO", "FIXME", "PLACEHOLDER"]:
        check(bad not in text, f"{name}: 不含 {bad}")
    # 资产路径只能是引擎内置、脚本或工程自有 /Game/Chaoge/
    for asset in re.findall(r'/(?:Game|Engine|Script)/[A-Za-z0-9_./]+', text):
        check(asset.startswith(("/Engine/", "/Script/", "/Game/Chaoge/")), f"{name}: 资源路径仅限内置或工程 /Game/Chaoge/ {asset}")

# ---------------------------------------------------------------------------
# 5. 常见 C++ / API 静态陷阱
# ---------------------------------------------------------------------------
for name, text in list(all_h.items()) + list(all_cpp.items()):
    if name.startswith("ThreeBodyWorldData"):
        continue
    # 逐条检查 LWC（UE5 FVector/FRotator 成员为 double）下已知的 FMath::Clamp 混合类型问题
    for expr in re.findall(r'FMath::Clamp\([^;\n]*?\)', text):
        if re.search(r'\b(NewLoc|R)\.(?:X|Y|Z|Pitch|Yaw|Roll)\b', expr) and "static_cast<float>" not in expr and "static_cast<double>" not in expr:
            failures.append(f"{name}: FMath::Clamp 混用 double 成员与 float 字面量: {expr[:90]}")

# 关键 override 签名逐项检查
check("void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;" in all_h["ThreeBodyGameMode.h"], "GameMode::InitGame override 签名")
check("virtual void StartPlay() override;" in all_h["ThreeBodyGameMode.h"] and "virtual void Tick(float DeltaSeconds) override;" in all_h["ThreeBodyGameMode.h"], "GameMode::StartPlay / Tick override 签名")
check("virtual void BeginPlay() override;" in all_h["ThreeBodyCharacter.h"] and "virtual void Tick(float DeltaSeconds) override;" in all_h["ThreeBodyCharacter.h"], "Character::BeginPlay / Tick override 签名")
check("virtual void DrawHUD() override;" in all_h["ThreeBodyHUD.h"], "HUD::DrawHUD override 签名")
check("virtual void SetupInputComponent() override;" in all_h["ThreeBodyPlayerController.h"] and "virtual void PlayerTick(float DeltaTime) override;" in all_h["ThreeBodyPlayerController.h"], "PlayerController 输入/Tick override 签名")

# 显式检查已知易错点（含 UE5.9 头路径与非 Unity 显式 include）
check("IsObservatingForHud" not in all_cpp.get("ThreeBodyHUD.cpp", ""), "HUD 不调用不存在的 IsObservatingForHud")
check("GM->SetToast" in all_cpp.get("ThreeBodyPlayerController.cpp", "") and "void SetToast(const FString& Text, float Seconds = 3.2f);" in all_h.get("ThreeBodyGameMode.h", ""), "SetToast 为 public 且 PC 可调用")
gm_h_public = all_h["ThreeBodyGameMode.h"].split("private:")[0]
check("void SetToast" in gm_h_public, "GameMode::SetToast 位于 public 区")
check('SkyLightActor->GetLightComponent()' in all_cpp["ThreeBodyWorldDirector.cpp"] and "SetLightColor(HemiCol)" in all_cpp["ThreeBodyWorldDirector.cpp"], "天光颜色/强度设置")
check("#include \"Components/CapsuleComponent.h\"" in all_cpp["ThreeBodyGameMode.cpp"], "GameMode.cpp 包含 CapsuleComponent")
check("SetupAttachment" in all_cpp["ThreeBodyWorldDirector.cpp"] and "SetupAttachment" in all_cpp["ThreeBodyCharacter.cpp"], "运行时组件先挂接后注册")
check("CreateMeshSection_LinearColor(0, VertsCm, Tris, SafeNormals, UVs, Colors, Tangents, bCollision, true)" in all_cpp["ThreeBodyWorldDirector.cpp"], "PMC CreateMeshSection_LinearColor 5.9 九参数签名")
director_tu = all_cpp["ThreeBodyWorldDirector.cpp"] + "\n" + all_inl.get("ThreeBodyWorldDirectorPrivate.inl", "") + "\n" + all_inl.get("ThreeBodyWorldDirectorFollower.inl", "")
director_add_instance_lines = [line for line in director_tu.splitlines() if "AddInstance(" in line]
check(len(director_add_instance_lines) >= 3 and all(line.rstrip().endswith(", false);") for line in director_add_instance_lines), "ISM AddInstance 显式传 bWorldSpace=false（5.9 签名）")
check("AddTopTri" in all_cpp["ThreeBodyWorldDirector.cpp"], "程序化水面/路线使用朝上绕序校正")
check("bUseComplexAsSimpleCollision" in all_cpp["ThreeBodyWorldDirector.cpp"], "PMC 碰撞使用复杂三角网")
check("base = P.length;" in read(ROOT / "Tools" / "export_chaoge.cjs"), "金字塔顶点索引用 P.length 修复")

# 非 Unity 编译：每个 cpp 自己显式包含所需引擎头，不能依赖其它 cpp 或 Unity 拼接。
iwyu_requirements = {
    "ThreeBody.cpp": ["Modules/ModuleManager.h"],
    "ThreeBodyCharacter.cpp": [
        "GameFramework/Controller.h",
        "GameFramework/CharacterMovementComponent.h",
        "GameFramework/SpringArmComponent.h",
        "Camera/CameraComponent.h",
        "Components/CapsuleComponent.h",
        "Engine/World.h",
    ],
    "ThreeBodyHeroAppearance.cpp": [
        "ProceduralMeshComponent.h",
        "Components/CapsuleComponent.h",
        "Components/SceneComponent.h",
        "Engine/World.h",
        "GameFramework/CharacterMovementComponent.h",
        "Materials/MaterialInterface.h",
        "Materials/MaterialInstanceDynamic.h",
        "UObject/UObjectGlobals.h",
    ],
    "ThreeBodyPlayerController.cpp": [
        "Components/InputComponent.h",
        "Engine/World.h",
        "InputCoreTypes.h",
    ],
    "ThreeBodyGameMode.cpp": [
        "Engine/World.h",
        "Engine/Engine.h",
        "Engine/GameViewportClient.h",
        "GameFramework/PlayerStart.h",
        "Components/CapsuleComponent.h",
        "DynamicRHI.h",
        "UnrealClient.h",
        "Misc/App.h",
        "Misc/CommandLine.h",
        "Misc/Parse.h",
        "Misc/Paths.h",
        "HAL/FileManager.h",
        "HAL/PlatformMisc.h",
    ],
    "ThreeBodyHUD.cpp": [
        "Engine/Canvas.h",
        "Engine/Engine.h",
        "Engine/Font.h",
        "Engine/Texture.h",
        "Engine/Texture2D.h",
        "TextureResource.h",
        "Engine/World.h",
    ],
    "ThreeBodyWorldDirector.cpp": [
        "ProceduralMeshComponent.h",
        "Engine/World.h",
        "Engine/StaticMesh.h",
        "Engine/DirectionalLight.h",
        "Engine/SkyLight.h",
        "Engine/ExponentialHeightFog.h",
        "Components/DirectionalLightComponent.h",
        "Components/SkyLightComponent.h",
        "Components/ExponentialHeightFogComponent.h",
        "Components/SkyAtmosphereComponent.h",
        "Components/LightComponent.h",
        "Components/PointLightComponent.h",
        "Components/StaticMeshComponent.h",
        "Components/InstancedStaticMeshComponent.h",
        "Components/SceneComponent.h",
        "Materials/MaterialInstanceDynamic.h",
        "UObject/ConstructorHelpers.h",
        "UObject/UObjectGlobals.h",
    ],
}
for cpp_name, headers in iwyu_requirements.items():
    cpp_text = all_cpp.get(cpp_name, "")
    for header in headers:
        check('#include "' + header + '"' in cpp_text, f"非Unity include: {cpp_name} 显式包含 {header}")
check('#include "Engine/SkyAtmosphere.h"' not in all_cpp.get("ThreeBodyWorldDirector.cpp", ""), "不引用不存在的 Engine/SkyAtmosphere.h（ASkyAtmosphere 在 SkyAtmosphereComponent.h）")
check("IsWorldBuilt" in all_h.get("ThreeBodyWorldDirector.h", "") and "bWorldBuilt = true;" in all_cpp.get("ThreeBodyWorldDirector.cpp", ""), "WorldDirector 记录世界搭建成功状态")
check("SmokeFrames < 10" in all_cpp.get("ThreeBodyGameMode.cpp", ""), "冒烟启动检查等待多个真实帧")
check("ASkyAtmosphere::StaticClass()" in all_cpp.get("ThreeBodyWorldDirector.cpp", ""), "天空大气 Actor 使用引擎类")
# HUD 关键 API（DrawHUD 绘制实现在 ThreeBodyHUDLook.inl，随 ThreeBodyHUD.cpp 一起编译）
hud_tu = all_cpp["ThreeBodyHUD.cpp"] + "\n" + all_inl.get("ThreeBodyHUDLook.inl", "")
for api in ["DrawRect(", "DrawLine(", "DrawText(", "DrawTexture(", "GetTextSize(", "CreateTransient(", "GetPlatformData()"]:
    check(api in hud_tu, "HUD 使用 AHUD/Texture API " + api)
check("GM->IsHudHidden()" in hud_tu, "HUD 遵循 GameMode 隐藏状态")
check("DrawTexture(MapTexture, Mx, My, Mw, Mh, 0.0f, 0.0f, 1.0f, 1.0f)" in all_cpp["ThreeBodyHUD.cpp"], "地图底图纹理 9 参数 DrawTexture")
# 输入绑定
pc_cpp = all_cpp["ThreeBodyPlayerController.cpp"]
for key in ["EKeys::SpaceBar", "EKeys::C", "EKeys::LeftShift", "EKeys::E", "EKeys::T", "EKeys::M", "EKeys::Tab", "EKeys::V", "EKeys::H", "EKeys::R", "EKeys::One", "EKeys::Eight", "EKeys::Escape", "EKeys::LeftMouseButton", "EKeys::MouseScrollUp", "EKeys::MouseScrollDown"]:
    check(key in pc_cpp, "输入按键绑定 " + key)
for axis in ["MoveForward", "MoveRight", "Turn", "LookUp"]:
    check('BindAxis(FName(TEXT("' + axis + '")), this' in pc_cpp, "BindAxis " + axis)
# 玩法覆盖关键点
gm_cpp = all_cpp["ThreeBodyGameMode.cpp"]
for token, label in [
    ("ComputeShadeByRay", "三射线换影遮挡"), ("Heights[3]", "头/胸/髋三点遮挡"), ("0.2f", "0.2 秒迟滞"),
    ("ShadeHoldSeconds >= 2.0f", "入影 2 秒换影成功"), ("(bHeadCovered ? 3.0f : 10.0f)", "烈日 +10/s 与遮头 +3/s"), ("Heat -= 16.0f * DeltaSeconds", "岩影 -16/s"),
    ("SweptBobDistance", "巨摆连续扫掠碰撞"), ("ObserveTarget", "双星两次观测"), ("AdvanceProphecy", "六段占卜"), ("Thaw = 1.0f", "浸泡湖解冻"),
    ("SetTransportRouteVisible(true)", "皮卷入仓解锁运卷道"), ("TriggerEnding", "长夜结局"), ("bFollowerAtH", "唯一追随者移至 H"), ("UseRation", "鱼干恢复体温"),
]:
    check(token in gm_cpp, "GameMode 机制：" + label)
director_cpp = all_cpp["ThreeBodyWorldDirector.cpp"]
for token, label in [
    ("BuildTerrain", "72 块地形"), ("BuildApron", "远山裙边"), ("BuildWater", "双湖水面"), ("BuildRoutes", "贴地路线带"),
    ("BuildPyramidAndGate", "金字塔与洞门"), ("BuildPendulums", "13 座巨摆/拉绳队"), ("BuildFires", "22 处火源"), ("BuildPickups", "碎柴/皮卷拾取物"),
    ("BuildFigures", "NPC 人物"), ("BuildSkyActors", "光照/雾/天空"), ("PendulumAngle(Time)", "同步相位"), ("FloeMeshes[1]->SetVisibility", "解冻浮冰消隐"),
    ("PortalBlock(3.30f, 2.95f", "半落石闸矮门"), ("CreateMeshSection_LinearColor", "程序化网格"),
]:
    check(token in director_cpp, "WorldDirector 内容：" + label)
char_cpp = all_cpp["ThreeBodyCharacter.cpp"]
for token, label in [("MaxWalkSpeed = 435.0f", "步行 4.35 m/s"), ("JumpZVelocity = 550.0f", "跳跃 5.5 m/s"), ("SetWalkableFloorAngle(53.0f)", "53° 可行走坡度"), ("810.0f", "奔跑 8.1 m/s"), ("0.86f", "负重 ×0.86"), ("SpringArm->bDoCollisionTest = true", "镜头扫掠避障"), ("TargetArmLength = 740.0f", "默认镜头 7.4 m"), ("Crouch()", "蹲伏"), ("ToggleFly", "飞行观景")]:
    check(token in char_cpp, "Character 内容：" + label)

# 首帧/字符串安全：FRegionDef::Id 是单个 TCHAR，不能直接作为 %s 指针传入 varargs。
check("RegionLetter(Regions[Best].Id)" in gm_cpp and "RegionLetter(Regions[RegionIndex].Id)" in gm_cpp, "区域单字符 Id 经 FString 转换后再传给 Printf")
check(re.search(r'FString::Printf\([^\n;]*\.Id\b', gm_cpp) is None, "Printf 不把单字符 TCHAR Id 当作 %s 指针")
check("const FString RegionId = RegionLetter" in gm_cpp, "区域文案使用 FString RegionId")

# 可重复、有限时的真实进程冒烟探针（默认游戏逻辑不启用）
for token, label in [
    ('FParse::Param(FCommandLine::Get(), TEXT("ThreeBodySmokeTest"))', "命令行开关 -ThreeBodySmokeTest"),
    ('TEXT("ThreeBodySmokeOutDir=")', "可选证据输出目录参数"),
    ("GDynamicRHI", "读取真实 RHI"),
    ("FApp::CanEverRender()", "检查可渲染状态"),
    ('!SmokeRhiName.Contains(TEXT("Null"), ESearchCase::IgnoreCase)', "拒绝 NullRHI"),
    ("GetViewportSize(ViewportSize)", "检查真实游戏视口尺寸"),
    ("World->HasBegunPlay()", "检查关卡已加载/BeginPlay"),
    ("Director->IsWorldBuilt()", "检查运行时世界搭建完成"),
    ("Hero->MoveForwardAxis(1.0f)", "驱动玩家角色真实移动"),
    ("MoveWall < 1.0 || SmokeMoveFrames < 6", "要求至少 1 秒且至少 6 帧移动输入，避免卡顿首帧误判"),
    ("SmokeStage == 6", "停止输入后等待一帧再测位移"),
    ("FVector::Dist2D(SmokeStartLocation, EndLoc)", "测量玩家位移"),
    ("SmokeMoveDeltaCm < 50.0f", "要求最小移动距离"),
    ("FScreenshotRequest::RequestScreenshot(SmokeShotPath, false, false, false, FIntRect(0, 0, 0, 0), true)", "请求保存真实 PNG 截图"),
    ("SHOT_SAVED=", "日志记录截图文件与大小"),
    ("RESULT=PASS", "日志输出总结果"),
    ("FPlatformMisc::RequestExitWithStatus(false, static_cast<uint8>(SmokeExitCode), TEXT(\"ThreeBodySmokeTest\"))", "探针自动退出（不依赖外部杀进程）"),
    ("[ThreeBodySmoke] RHI_NAME=", "RHI 日志证据"),
    ("[ThreeBodySmoke] LEVEL=", "关卡日志证据"),
    ("[ThreeBodySmoke] PLAYER_CLASS=", "玩家出生日志证据"),
    ("[ThreeBodySmoke] MOVE_CHECK=PASS", "移动日志证据"),
]:
    check(token in gm_cpp or token in all_h.get("ThreeBodyGameMode.h", ""), "冒烟探针：" + label)
check("bHudHidden = true;" not in gm_cpp, "冒烟截图保留 HUD（与正常游玩一致）")

# LowSpec 低负载与并发硬上限
lowspec = read(ROOT / "Tools" / "LowSpec.ps1")
check("[ValidateRange(1, 4)]" in lowspec and "[int]$MaxParallelActions = 4" in lowspec, "LowSpec MaxParallelActions 校验范围 1..4，默认 4")
check('"-MaxParallelActions=$MaxParallelActions"' in lowspec, "LowSpec 向 UBT 传递 -MaxParallelActions")
for token, label in [
    ("r.DynamicGlobalIlluminationMethod 0", "关闭 Lumen GI"),
    ("r.ReflectionMethod 0", "关闭 Lumen 反射"),
    ("r.Lumen.DiffuseIndirect.Allow 0", "关闭 Lumen 漫反射间接光"),
    ("r.Lumen.Reflections.Allow 0", "关闭 Lumen 反射允许项"),
    ("r.Shadow.Virtual.Enable 0", "关闭虚拟阴影"),
    ('"r.Streaming.PoolSize $TexturePoolMB"', "纹理流送池限制"),
    ('"r.ScreenPercentage $ScreenPercentage"', "3D 分辨率百分比"),
    ('"t.MaxFPS $FpsCap"', "帧率上限"),
    ("[ValidateRange(25, 100)]", "ScreenPercentage 校验"),
    ("[ValidateRange(1, 240)]", "FpsCap 校验"),
    ("'-windowed'", "窗口化运行"),
    ("-NoSplash", "无启动画面"),
    ("UE-LocalDataCachePath", "仅子进程本地 DDC 环境"),
    ("UE-SharedDataCachePath", "仅子进程共享 DDC 环境"),
]:
    check(token in lowspec, "LowSpec 低开销：" + label)
for bad in ["-MaxParallelActions=8", "-MaxParallelActions=16", "setx ", "New-ItemProperty", "Register-ItemProperty"]:
    check(bad not in lowspec, "LowSpec 不含越界并发/全局写入：" + bad)

# 冒烟测试 PowerShell 入口：限时、隔离证据、只清理自身进程
smoke_path = ROOT / "Tools" / "SmokeTest.ps1"
check(smoke_path.exists(), "Tools/SmokeTest.ps1 存在")
smoke = read(smoke_path) if smoke_path.exists() else ""
for token, label in [
    ("[ValidateRange(30, 600)]", "超时上限 30..600 秒（硬上限 600 秒）"),
    ("[int]$TimeoutSeconds = 180", "默认超时 180 秒"),
    ("[int]$ResX = 1024", "默认窗口宽 1024"),
    ("[int]$ResY = 576", "默认窗口高 576"),
    ("[int]$ScreenPercentage = 50", "默认 3D 分辨率 50%"),
    ("[int]$TexturePoolMB = 768", "默认纹理池 768 MB"),
    ("[int]$FpsCap = 30", "默认 30 FPS 上限"),
    ("'-windowed'", "窗口模式启动"),
    ("'-ThreeBodySmokeTest'", "传递冒烟开关"),
    ('"-AbsLog=$logPath"', "日志写入隔离证据目录"),
    ("r.DynamicGlobalIlluminationMethod 0", "冒烟运行关闭 Lumen GI"),
    ("r.ReflectionMethod 0", "冒烟运行关闭反射"),
    ("r.Shadow.Virtual.Enable 0", "冒烟运行关闭虚拟阴影"),
    ("$deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)", "墙钟超时"),
    ("New-Object System.Diagnostics.Process", "仅使用自己创建的 Process 对象"),
    ("[void]$newProc.Start()", "启动本次拥有的进程"),
    ("$proc = $newProc", "跟踪本次启动的进程对象"),
    ("$proc.CloseMainWindow()", "超时先尝试优雅关闭自己的进程"),
    ("$proc.Kill()", "超时仅终止本次拥有的进程"),
    ("RHI_NAME=(\\S+) REAL_RHI=1 CAN_RENDER=1", "校验非 NullRHI 日志"),
    ("LEVEL_LOADED=1", "校验关卡加载日志"),
    ("PLAYER_CLASS=(\\S+) PLAYER_SPAWNED=1 DIRECTOR_BUILT=1", "校验玩家出生与世界搭建日志"),
    ("MOVE_CHECK=PASS MOVE_DELTA_CM=", "校验玩家移动日志"),
    ("System.Drawing.Bitmap", "读取真实截图验证非空画面"),
    ("screenshot_nonblank", "校验截图非纯色/非黑屏"),
    ("summary.json", "写入机器可读证据摘要"),
    ("$preExistingPids", "只读记录已有进程 PID 且不操作它们"),
]:
    check(token in smoke, "冒烟脚本：" + label)
for bad in ["Stop-Process", "taskkill", "TerminateProcess", "kill -9", "-NullRHI", "-nullrhi", "Invoke-Expression", "Start-Process"]:
    check(bad not in smoke, "冒烟脚本不误杀已有进程/不启用 NullRHI：" + bad)
check("ProcessStartInfo" in smoke and "UseShellExecute = $false" in smoke, "冒烟脚本直接创建子进程，不经过 shell")
check((ROOT / "docs" / "UE5" / "SmokeTest.md").exists(), "docs/UE5/SmokeTest.md 使用与证据说明存在")

# JSON 数据与代码常量一致
world = json.loads(read(ROOT / "Content" / "Data" / "chaoge-world.json"))
check(world["interaction"]["walkSpeed"] == 4.35 and world["interaction"]["sprintSpeed"] == 8.1 and world["interaction"]["gravity"] == 15, "导出交互参数与 Character 实现一致")
check(len(world["pyramid"]["indices"]) == len(world["pyramid"]["vertices"]) and all(world["pyramid"]["indices"][i] == i for i in range(len(world["pyramid"]["indices"]))), "修复后的金字塔索引为 140 个独立面")

print("=== 朝歌 UE5 静态校验 ===")
print(f"通过 {passes} 项，失败 {len(failures)} 项，提示 {len(warnings)} 项")
if warnings:
    print("提示（需人工复核）：")
    for w in warnings:
        print("  ? " + w)
if failures:
    print("失败项：")
    for f in failures:
        print("  - " + f)
    sys.exit(1)
print("全部静态校验通过（注意：静态校验不能替代 UE5 编译与运行测试）。")
