# -*- coding: utf-8 -*-
"""ThreeBody FabScene 离线验证工具（不依赖 unreal、不启动 UE、不联网）。

用法：
    python -B Tools\\FabScene\\verify_fab_scene.py

验证内容：
1. 全部工具脚本语法编译 + 离线模块安全导入白名单
2. fab_scene_ue.py AST 安全策略（禁止保存/删除资产与关卡、禁止编辑器世界写入、仅允许 Saved/FabScene 状态写入）
3. manifest 结构与 4GB 预算约束
4. 真实地图数据复核 A–B 4 个岩组锚点与 24 个确定性岩块净空
5. 实时磁盘扫描与 fab_scene_inventory.json 快照一致性（目标包状态、VaultCache 0 行、Stage/Fab 空、引擎资源、已落地资产哈希）
6. 运行时地图证据（无自建 .umap、/Engine/Maps/Entry、BuildWorld 入口）
7. 纯逻辑单测（确定性摆放、候选筛选、预算篡改检测、状态路径边界）
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
import copy
import json
import math
import pathlib

_HERE = pathlib.Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import fab_scene_core as core  # noqa: E402
import scan_fab_scene as scanner  # noqa: E402

ALLOWED_IMPORTS = {
    "__future__",
    "unreal",  # 仅允许 fab_scene_ue.py 在 try/except 中导入
    "sys",
    "pathlib",
    "json",
    "os",
    "sqlite3",
    "datetime",
    "argparse",
    "traceback",
    "ast",
    "copy",
    "math",
    "hashlib",
    "struct",
    "importlib",
    "shutil",
    "tempfile",
    "types",
    "fab_scene_core",
    "fab_scene_ue",
    "scan_fab_scene",
    "verify_fab_scene",
}

UE_FORBIDDEN_ATTRS = {
    "save_loaded_asset",
    "save_asset",
    "save_directory",
    "save_current_level",
    "save_level",
    "save_package",
    "save_map",
    "save_all",
    "delete_asset",
    "delete_directory",
    "rename_asset",
    "duplicate_asset",
    "import_asset_tasks",
    "create_asset",
    "new_level",
    "new_level_from_template",
    "load_level",
    "set_current_level",
    "get_editor_world",
    "EditorLevelLibrary",
    "EditorActorSubsystem",
    "LevelEditorSubsystem",
    "EditorAssetLibrary",
    "EditorLoadingAndSavingUtils",
    "AssetToolsHelpers",
    "AssetTools",
    "AssetImportTask",
}
UE_FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open"}
WRITE_FUNCS = {"write_text", "write_bytes", "unlink", "mkdir", "rename", "replace"}
WRITE_CALL_FUNCS_ALLOWED = {"_write_state", "_clear_state"}


class Che:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.failures = []

    def check(self, cond, name, detail=""):
        if cond:
            self.passed += 1
            print("[PASS] %s%s" % (name, (" | " + detail) if detail else ""))
        else:
            self.failed += 1
            self.failures.append(name + ((" | " + detail) if detail else ""))
            print("[FAIL] %s%s" % (name, (" | " + detail) if detail else ""))
        return bool(cond)


def _compile_file(path: pathlib.Path, check: Che):
    try:
        src = path.read_text(encoding="utf-8")
        compile(src, str(path), "exec")
        tree = ast.parse(src, filename=str(path))
        check.check(True, "语法编译 %s" % path.name)
        return src, tree
    except Exception as exc:
        check.check(False, "语法编译 %s" % path.name, repr(exc))
        return "", None


def _check_imports(tree: ast.AST, filename: str, check: Che):
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in ALLOWED_IMPORTS:
                    bad.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root and root not in ALLOWED_IMPORTS:
                bad.append(node.module)
    check.check(not bad, "%s 仅导入离线白名单模块" % filename, "禁用导入=%s" % sorted(set(bad)) if bad else "")


def _check_ue_policy(src: str, tree: ast.AST, check: Che):
    name = "fab_scene_ue.py"
    if tree is None:
        check.check(False, "%s AST 安全策略" % name, "无法解析")
        return
    bad_attrs = set()
    bad_calls = set()
    write_outside = []
    func_stack = []

    class Visitor(ast.NodeVisitor):
        def visit_FunctionDef(self, node):
            func_stack.append(node.name)
            self.generic_visit(node)
            func_stack.pop()

        def visit_AsyncFunctionDef(self, node):
            func_stack.append(node.name)
            self.generic_visit(node)
            func_stack.pop()

        def visit_Attribute(self, node):
            if node.attr in UE_FORBIDDEN_ATTRS:
                bad_attrs.add(node.attr)
            self.generic_visit(node)

        def visit_Call(self, node):
            fn = node.func
            fname = None
            if isinstance(fn, ast.Name):
                fname = fn.id
                if fname in UE_FORBIDDEN_CALLS:
                    bad_calls.add(fname)
            elif isinstance(fn, ast.Attribute):
                fname = fn.attr
                if fname in UE_FORBIDDEN_CALLS:
                    bad_calls.add(fname)
            if isinstance(fn, ast.Attribute) and fn.attr in WRITE_FUNCS:
                enclosing = func_stack[-1] if func_stack else "<module>"
                if enclosing not in WRITE_CALL_FUNCS_ALLOWED:
                    write_outside.append("%s@%s" % (fn.attr, enclosing))
            self.generic_visit(node)

    Visitor().visit(tree)
    check.check(not bad_attrs, "%s 禁止保存/删除资产或关卡、禁止编辑器世界 API" % name, "命中=%s" % sorted(bad_attrs) if bad_attrs else "")
    check.check(not bad_calls, "%s 禁止动态执行/文件 open 调用" % name, "命中=%s" % sorted(bad_calls) if bad_calls else "")
    check.check(
        not write_outside,
        "%s 文件写入仅允许位于 _write_state/_clear_state" % name,
        "越界写入=%s" % write_outside if write_outside else "",
    )
    required_tokens = [
        "get_game_world(",
        "set_actor_enable_collision(False)",
        "NO_COLLISION",
        "set_generate_overlap_events(False)",
        "set_cast_shadow(False)",
        "destroy_actor(",
        "core.state_file_path(",
        "core.ensure_safe_state_path(",
        "transient",
        "FabSceneManaged_v1",
    ]
    missing = [t for t in required_tokens if t not in src]
    check.check(not missing, "%s 包含 PIE 世界、无碰撞、可撤回与安全状态路径关键逻辑" % name, "缺失=%s" % missing if missing else "")
    bad_strings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            v = node.value
            if any(tok in v for tok in ("Source/", "Config/", "Content/")) and "fab_scene_manifest" not in v:
                bad_strings.append(v[:80])
            if v.startswith(("http://", "https://")):
                bad_strings.append(v[:80])
    check.check(not bad_strings, "%s 不包含 Source/Config/Content 写入路径或网络 URL 常量" % name, "命中=%s" % bad_strings if bad_strings else "")
    check.check("import unreal" in src and "except Exception" in src, "%s 对 unreal 导入做保护（不依赖 UE 也可编译）" % name)


def _compare_inventory(live: dict, saved: dict, check: Che):
    if not saved:
        check.check(False, "fab_scene_inventory.json 存在且可读")
        return
    check.check(True, "fab_scene_inventory.json 存在且可读", "generated_at=%s" % saved.get("generated_at"))
    check.check(
        saved.get("schema") == scanner.core.SCHEMA == live.get("schema"),
        "inventory schema 一致",
    )

    def pick(inv):
        landed = inv.get("project_content", {}).get("landed_assets", [])
        engine_files = inv.get("engine", {}).get("landed_engine_files", [])
        return {
            "asset_count": inv.get("project_content", {}).get("asset_count"),
            "umap_count": inv.get("project_content", {}).get("umap_count"),
            "landed_missing": inv.get("project_content", {}).get("landed_missing"),
            "landed": [
                (x.get("id"), x.get("exists"), x.get("bytes"), x.get("sha256"), x.get("path_matches_disk"))
                for x in landed
            ],
            "stage_content_asset_count": inv.get("stage_fab", {}).get("content_asset_count"),
            "stage_files": [x.get("path") for x in inv.get("stage_fab", {}).get("files", [])],
            "stage_catalog_len": inv.get("stage_fab", {}).get("catalog_cache", {}).get("assets_len"),
            "stage_targets": inv.get("stage_fab", {}).get("target_entries_in_catalog"),
            "vault_db_counts": inv.get("vault_cache", {}).get("fab_library_db", {}).get("table_counts"),
            "vault_db_total": inv.get("vault_cache", {}).get("fab_library_db", {}).get("total_rows"),
            "vault_downloaded_dirs": inv.get("vault_cache", {}).get("downloaded_package_dirs"),
            "engine_root": inv.get("engine", {}).get("root"),
            "engine_version": inv.get("engine", {}).get("version"),
            "engine_content_count": inv.get("engine", {}).get("content_asset_count"),
            "engine_entry_map": inv.get("engine", {}).get("entry_map_exists"),
            "engine_landed": [
                (g.get("id"), [(c.get("rel_path"), c.get("exists"), c.get("bytes"), c.get("sha256")) for c in g.get("checks", [])])
                for g in engine_files
            ],
            "map_keys": inv.get("runtime_map", {}).get("map_keys"),
            "content_umap_count": inv.get("runtime_map", {}).get("content_umap_count"),
            "source_evidence": inv.get("runtime_map", {}).get("source_evidence"),
            "target_status": {
                k: v.get("status") for k, v in inv.get("target_packages", {}).items()
            },
            "data_hashes": {k: (v.get("sha256"), v.get("bytes")) for k, v in inv.get("data", {}).items() if isinstance(v, dict)},
            "fire0": inv.get("data", {}).get("summary", {}).get("fire0"),
        }

    a, b = pick(saved), pick(live)
    diffs = [k for k in a if a[k] != b[k]]
    check.check(not diffs, "实时扫描与已保存 inventory 快照一致", "差异字段=%s" % diffs if diffs else "全部关键事实一致")


def _check_manifest(root: pathlib.Path, manifest: dict, live: dict, check: Che):
    errs = core.validate_manifest_structure(manifest)
    check.check(not errs, "manifest 结构/字段完整", "; ".join(errs) if errs else "")
    errs = core.validate_budgets(manifest)
    check.check(not errs, "4GB 显存与实例/贴图/绘制调用预算约束", "; ".join(errs) if errs else "")

    # 与 Stage/Fab 目录缓存核对包名/卖家/UID
    cached = live.get("stage_fab", {}).get("target_entries_in_catalog", {})
    for pid, pkg in manifest["target_packages"].items():
        entry = cached.get(pid, {})
        ok = bool(entry.get("present_in_cache"))
        if ok:
            ok = (
                entry.get("title") == pkg["title"]
                and entry.get("fabListingUid") == pkg["fab_listing_uid"]
                and entry.get("developer") == pkg["seller"]
            )
        check.check(ok, "目标包 %s 元数据与 Stage/Fab 缓存一致" % pid, "%s | %s" % (pkg["title"], pkg["fab_listing_uid"]))

    # 目标包状态与真实扫描一致，不允许把缓存当已安装
    for pid, pkg in manifest["target_packages"].items():
        live_status = live.get("target_packages", {}).get(pid, {}).get("status")
        if live_status == "not_installed_verified_offline":
            ok = pkg.get("expected_status_now") == "not_installed_prepare_only"
        else:
            ok = False
        check.check(ok, "目标包 %s 状态如实标记（无真实文件时仅准备）" % pid, "实时状态=%s" % live_status)

    # 已落地项目资产与引擎内置文件
    landed_saved = {x["id"]: x for x in live.get("project_content", {}).get("landed_assets", [])}
    for entry in manifest.get("landed_assets", []):
        if entry.get("kind") == "project_asset":
            item = landed_saved.get(entry["id"], {})
            disk = root / pathlib.Path(entry["disk_path"])
            ok = bool(item.get("exists")) and disk.is_file() and disk.stat().st_size == item.get("bytes") and item.get("sha256")
            ok = ok and bool(item.get("path_matches_disk"))
            check.check(ok, "已落地项目资产 %s 真实存在且已记录哈希" % entry["id"], "%s (%d B)" % (entry["disk_path"], disk.stat().st_size if disk.is_file() else 0))
        elif entry.get("kind") == "engine_file_group":
            group = next((g for g in live.get("engine", {}).get("landed_engine_files", []) if g.get("id") == entry["id"]), None)
            checks = group.get("checks", []) if group else []
            ok = len(checks) == len(entry.get("engine_rel_paths", [])) and all(
                c.get("exists") and c.get("bytes", 0) > 0 and c.get("sha256") for c in checks
            )
            check.check(ok, "引擎内置文件组 %s 真实存在" % entry["id"], "文件数=%d" % len(checks))

    # 运行时地图证据
    rm = live.get("runtime_map", {})
    mk = rm.get("map_keys", {})
    check.check(
        mk.get("GameDefaultMap") == "/Engine/Maps/Entry" and mk.get("EditorStartupMap") == "/Engine/Maps/Entry",
        "默认地图键 = /Engine/Maps/Entry（仅读取该白名单键）",
        str(mk),
    )
    check.check(rm.get("content_umap_count") == 0, "工程 Content 无自建 .umap（地图为运行时生成）", "umap=%s" % rm.get("content_umap_count"))
    ev = rm.get("source_evidence", {})
    gm = ev.get("ThreeBodyGameMode.cpp", {})
    wd = ev.get("ThreeBodyWorldDirector.cpp", {})
    ls = ev.get("ThreeBodyLandscape.cpp", {})
    check.check(
        all(gm.get(k) for k in ("AThreeBodyWorldDirector", "BuildWorld()", "SpawnActor<AThreeBodyWorldDirector>"))
        and all(wd.get(k) for k in ("void AThreeBodyWorldDirector::BuildWorld()", "BuildTerrain()", "BuildLandscapeDetail()", "BuildFires()")),
        "源码证据：GameMode StartPlay 调 WorldDirector::BuildWorld 运行时搭建",
        "GameMode=%s" % gm,
    )
    check.check(
        all(ls.get(k) for k in ("BuildStrataOutcrops()", "BuildScorchedEarth()", "M_ChaogeTerrain_Blend", "M_ChaogeTerrain_PBR")),
        "源码证据：A–B 地表/岩层/焦土与已落地材质路径",
        str(ls),
    )
    check.check(
        manifest["runtime_map"].get("is_runtime_generated") is True
        and manifest["runtime_map"].get("default_map") == "/Engine/Maps/Entry",
        "manifest.runtime_map 与真实证据一致",
    )
    # 目标包缺失证据
    dbc = live.get("vault_cache", {}).get("fab_library_db", {}).get("table_counts", {})
    check.check(
        bool(dbc) and all(v == 0 for v in dbc.values())
        and len(live.get("vault_cache", {}).get("downloaded_package_dirs", [])) == 0
        and live.get("stage_fab", {}).get("content_asset_count") == 0,
        "Fab 真实文件核验：VaultCache 全表 0 行、无下载目录、Stage/Fab/Content 为空",
        "tables=%s" % dbc,
    )
    # 引擎 5.9 真实安装
    eng = live.get("engine", {})
    ver = eng.get("version") or {}
    check.check(
        bool(eng.get("found")) and ver.get("major") == 5 and ver.get("minor") == 9 and bool(eng.get("entry_map_exists")),
        "引擎真实安装与 Entry 地图文件存在",
        "root=%s version=%s content=%d" % (eng.get("root"), ver, eng.get("content_asset_count", 0)),
    )

    # 岩石染色档位与源码一致性
    src_ls = root / "Source" / "ThreeBody" / "ThreeBodyLandscape.cpp"
    src_text = src_ls.read_text(encoding="utf-8", errors="ignore") if src_ls.is_file() else ""
    tone_ok = True
    for tone in manifest.get("rock_tones", []):
        tint = tone.get("tint", [])
        if len(tint) != 4:
            tone_ok = False
            continue
        # 复算 sRGB -> linear + luma cap 0.50，并核对源码 RockHex 中存在该 hex
        hx = tone["hex"]
        r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)

        def _lin(c):
            c = c / 255.0
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

        lin = [_lin(r), _lin(g), _lin(b)]
        luma = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
        if luma > 0.5:
            s = 0.5 / luma
            lin = [lin[0] * s, lin[1] * s, lin[2] * s]
        for i in range(3):
            if abs(lin[i] - float(tint[i])) > 2e-5:
                tone_ok = False
        if ("0x" + hx) not in src_text and ("0x" + hx.lower()) not in src_text.lower():
            tone_ok = False
        if tone.get("rock_amount") != 1.0 or abs(tone.get("normal_strength", 0) - 0.7) > 1e-6:
            tone_ok = False
    check.check(tone_ok, "3 个岩石 MID 染色档位与 ThreeBodyLandscape.cpp RockHex/亮度上限复算一致", "tones=%s" % [t.get("hex") for t in manifest.get("rock_tones", [])])


def _run_unit_tests(manifest: dict, terrain: core.TerrainData, check: Che):
    # 1) 确定性摆放
    g0 = manifest["anchors"]["rock_groups"][0]
    a1 = core.compute_rock_pieces(manifest, g0, terrain, uniform_scale=False)
    a2 = core.compute_rock_pieces(manifest, g0, terrain, uniform_scale=False)
    u1 = core.compute_rock_pieces(manifest, g0, terrain, uniform_scale=True)
    check.check(a1 == a2, "确定性摆放：重复计算完全一致")
    check.check(len(a1) == int(g0["piece_count"]) == 6, "单组件数 = 6")
    spread = float(g0.get("spread_m", manifest["placement"]["spread_m"]))
    max_r = max(math.hypot(p["x_m"] - g0["x_m"], p["z_m"] - g0["z_m"]) for p in a1)
    check.check(max_r <= spread + 1e-3, "岩块位于组内 spread 半径内", "max_r=%.3f <= %.3f" % (max_r, spread))
    lo, hi = manifest["placement"]["scale_range"]
    check.check(all(lo - 1e-6 <= p["scale"] <= hi + 1e-6 for p in a1), "缩放均在 manifest 范围内")
    check.check(all(p["aspect"] == [1.0, 1.0, 1.0] for p in u1), "目标包网格使用等比缩放以保持自然形态")
    check.check(all(p["ground_m"] == round(terrain.height_m(p["x_m"], p["z_m"]), 4) for p in a1), "每块 ground_m 来自真实 terrain.bin 采样")

    # 2) 候选筛选
    rocks = [
        {"object_path": "/Game/X/Mountain_Rock_A", "asset_class": "StaticMesh", "triangles": 300},
        {"object_path": "/Game/X/Mountain_Cliff_B", "asset_class": "StaticMesh", "triangles": 120},
        {"object_path": "/Game/X/Mountain_Rock_Huge", "asset_class": "StaticMesh", "triangles": 50000},
        {"object_path": "/Game/X/Chair", "asset_class": "StaticMesh", "triangles": 50},
        {"object_path": "/Game/X/Mountain_Rock_Tex", "asset_class": "Texture2D", "triangles": 10},
        {"object_path": "/Game/X/Mountain_Rock_NoTri", "asset_class": "StaticMesh", "triangles": None},
    ]
    sel = core.select_rock_candidates(rocks, manifest)
    check.check(
        [x["object_path"] for x in sel] == ["/Game/X/Mountain_Cliff_B", "/Game/X/Mountain_Rock_A"],
        "候选筛选：跳过 5 万三角/非网格/未知三角，按三角数选 2 个",
        str([x["object_path"] for x in sel]),
    )
    fires = [
        {"object_path": "/Game/Fire/NS_Fire_Big_01", "asset_class": "NiagaraSystem"},
        {"object_path": "/Game/Fire/NS_Fire_Floor_01", "asset_class": "NiagaraSystem"},
        {"object_path": "/Game/Fire/NS_Campfire_Medium", "asset_class": "NiagaraSystem"},
        {"object_path": "/Game/Fire/NS_Small_Fire", "asset_class": "NiagaraSystem"},
        {"object_path": "/Game/Fire/M_Fire_Material", "asset_class": "Material"},
    ]
    fsel = core.select_fire_candidates(fires, manifest)
    check.check(
        [x["object_path"] for x in fsel] == ["/Game/Fire/NS_Campfire_Medium"],
        "候选筛选：仅选 1 个中型营火 Niagara，排除 Big/Floor 与材质",
        str([x["object_path"] for x in fsel]),
    )
    check.check(core.select_fire_candidates([], manifest) == [], "候选筛选：无候选时返回空（不编造资产）")

    # 3) 预算篡改检测
    tampered = copy.deepcopy(manifest)
    tampered["budgets"]["max_new_textures"] = 2
    check.check(bool(core.validate_budgets(tampered)), "预算篡改检测：新增贴图被拒绝")
    tampered = copy.deepcopy(manifest)
    tampered["budgets"]["max_fire_systems"] = 15
    check.check(bool(core.validate_budgets(tampered)), "预算篡改检测：加载整包 15 个火系统被拒绝")
    tampered = copy.deepcopy(manifest)
    tampered["budgets"]["max_total_rock_triangles_instanced"] = 9999999
    check.check(bool(core.validate_budgets(tampered)), "预算篡改检测：三角面预算不一致被拒绝")

    # 4) 状态路径边界
    root = terrain.root
    ok_path = core.ensure_safe_state_path(root, core.state_file_path(root))
    check.check(
        ok_path == (root / "Saved" / "FabScene" / "fab_scene_state.json").resolve(),
        "状态文件路径固定为 Saved/FabScene/fab_scene_state.json",
    )
    rejected = 0
    for bad in (
        root / "Source" / "fab_scene_state.json",
        root / "Config" / "fab_scene_state.json",
        root / "Saved" / "FabScene" / "other.json",
        root / "Saved" / "Other" / "fab_scene_state.json",
        root / "Content" / "fab_scene_state.json",
    ):
        try:
            core.ensure_safe_state_path(root, bad)
        except ValueError:
            rejected += 1
    check.check(rejected == 5, "状态路径越界（Source/Config/Content/其他 Saved 子目录）全部拒绝", "拒绝=%d/5" % rejected)


def main(argv=None):
    parser = argparse.ArgumentParser(description="ThreeBody FabScene 离线验证")
    parser.add_argument("--root", default=None)
    parser.add_argument("--engine-root", default=None)
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve() if args.root else core.find_project_root()
    check = Che()
    print("=== FabScene 离线验证 ===")
    print("工程根: %s" % root)

    # 1. 语法 + 导入白名单
    py_files = sorted((root / "Tools" / "FabScene").glob("*.py"))
    trees = {}
    sources = {}
    for p in py_files:
        src, tree = _compile_file(p, check)
        sources[p.name] = src
        trees[p.name] = tree
        if tree is not None:
            _check_imports(tree, p.name, check)
    check.check(
        {
            "fab_scene_core.py",
            "scan_fab_scene.py",
            "verify_fab_scene.py",
            "fab_scene_ue.py",
            "mock_ue_selftest.py",
        }.issubset(set(sources)),
        "工具脚本齐全（core/scan/verify/ue/mock）",
        str(sorted(sources)),
    )

    # 2. UE 脚本安全策略
    _check_ue_policy(sources.get("fab_scene_ue.py", ""), trees.get("fab_scene_ue.py"), check)

    # 3. manifest + 实时扫描 + 快照对比
    try:
        manifest = core.load_manifest(root)
    except Exception as exc:
        check.check(False, "加载 fab_scene_manifest.json", repr(exc))
        manifest = None
    live = scanner.scan(root, args.engine_root, manifest=manifest) if manifest else {}
    saved_path = core.inventory_path(root)
    saved = core.load_json(saved_path) if saved_path.is_file() else {}
    _compare_inventory(live, saved, check)
    if manifest:
        _check_manifest(root, manifest, live, check)

        # 4. 真实地形锚点复核
        try:
            terrain = core.TerrainData(root)
            res = core.validate_anchors(manifest, terrain)
            check.check(res["ok"], "真实地图/地形复核 4 个 A–B 岩组与 24 个岩块净空", "; ".join(res["errors"][:5]) if res["errors"] else "piece_count=%d" % res["piece_count"])
            check.check(res["piece_count"] == 24, "确定性岩块总数 = 24（4 组 × 6 件）", "count=%d" % res["piece_count"])
            if res["groups"]:
                worst_route = min(p["metrics"]["route_gold"] for p in res["pieces"])
                worst_burn = min(p["metrics"]["burn_pit"] for p in res["pieces"])
                worst_boulder = min(p["metrics"]["boulder_surface"] for p in res["pieces"])
                check.check(
                    worst_route >= manifest["placement"]["clearance_m"]["route_gold"]
                    and worst_burn >= manifest["placement"]["clearance_m"]["burn_pit"]
                    and worst_boulder >= manifest["placement"]["clearance_m"]["boulder_surface"],
                    "岩块最小净空满足阈值",
                    "gold>=%.2f burnpit>=%.2f boulder>=%.2f" % (worst_route, worst_burn, worst_boulder),
                )
            # 5. 纯逻辑单测
            _run_unit_tests(manifest, terrain, check)
        except Exception as exc:
            check.check(False, "锚点/纯逻辑单测执行", repr(exc))

    print("---")
    print("总结: 通过 %d，失败 %d" % (check.passed, check.failed))
    if check.failures:
        print("失败项:")
        for f in check.failures:
            print("  - " + f)
    return 0 if check.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
