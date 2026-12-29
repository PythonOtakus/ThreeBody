# -*- coding: utf-8 -*-
"""ThreeBody FabScene 离线真实核验扫描器（只读，不依赖 unreal）。

用法（在仓库根 E:\\Projects\\ThreeBody 下）：
    python -B Tools\\FabScene\\scan_fab_scene.py            # 打印摘要，不写文件
    python -B Tools\\FabScene\\scan_fab_scene.py --write    # 更新 Tools/FabScene/fab_scene_inventory.json
    python -B Tools\\FabScene\\scan_fab_scene.py --json     # 打印完整 JSON

只扫描本机真实文件与 SQLite 元数据计数：
- 不读取任何登录凭据/令牌/Cookie；Config 只按白名单键取 GameDefaultMap/EditorStartupMap 两行。
- 不联网、不启动 UE、不编译、不写 Source/Config/Content/Stage。
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import datetime as dt
import json
import os
import pathlib
import sqlite3

_HERE = pathlib.Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import fab_scene_core as core  # noqa: E402

MANIFEST_ITEM_KEYS = (
    "AppName",
    "DisplayName",
    "InstallLocation",
    "bIsFab",
    "bIsIncompleteInstall",
    "FormatVersion",
)
VAULT_TABLES = ("local_listing", "listing_acquisition", "download_meta", "tag", "format", "catalog")
TARGET_FILE_TOKENS = {
    "mountain_tops": ("mountain",),
    "perfect_fire_vfx": ("perfectfire", "perfect_fire", "vefects"),
}
EPIC_MANIFEST_DIR = pathlib.Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
OFFICIAL_VAULT = pathlib.Path(r"C:\ProgramData\Epic\EpicGamesLauncher\VaultCache")
ALT_VAULTS = [
    pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "EpicGames" / "EpicGamesLauncher" / "VaultCache",
    pathlib.Path(os.environ.get("APPDATA", "")) / "Epic" / "UnrealEngineLauncher" / "VaultCache",
]


def _rel(root: pathlib.Path, path: pathlib.Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except Exception:
        return path.as_posix()


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _count_assets(root: pathlib.Path, exts=(".uasset", ".umap")) -> dict:
    count = 0
    total_bytes = 0
    umaps = []
    hits = []
    if not root.exists():
        return {"exists": False, "count": 0, "bytes": 0, "umaps": [], "files": []}
    files = []
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            low = f.lower()
            if not low.endswith(exts):
                continue
            p = pathlib.Path(dp) / f
            try:
                sz = p.stat().st_size
            except OSError:
                sz = 0
            count += 1
            total_bytes += sz
            files.append(p)
            if low.endswith(".umap"):
                umaps.append(p.as_posix())
    return {
        "exists": True,
        "count": count,
        "bytes": total_bytes,
        "umaps": umaps,
        "files": files,
    }


def _scan_stage_fab(root: pathlib.Path) -> dict:
    stage_dir = root / "Stage" / "Fab"
    out = {
        "exists": stage_dir.is_dir(),
        "files": [],
        "content_files": [],
        "content_asset_count": 0,
        "catalog_cache": {},
        "target_entries_in_catalog": {},
        "staging_uproject": {},
    }
    if not stage_dir.is_dir():
        return out
    for p in sorted(stage_dir.rglob("*")):
        if p.is_file():
            rel = _rel(root, p)
            out["files"].append({"path": rel, "bytes": p.stat().st_size})
            if "Content" in p.parts:
                out["content_files"].append(rel)
                if p.suffix.lower() in (".uasset", ".umap"):
                    out["content_asset_count"] += 1
    cache_path = stage_dir / "fab_library_cached_assets.json"
    if cache_path.is_file():
        try:
            cache = core.load_json(cache_path)
            assets = cache.get("assets", [])
            out["catalog_cache"] = {
                "path": _rel(root, cache_path),
                "bytes": cache_path.stat().st_size,
                "source": cache.get("source"),
                "note": cache.get("note"),
                "declared_count": cache.get("count"),
                "assets_len": len(assets),
            }
            by_uid = {str(a.get("fabListingUid")): a for a in assets if a.get("fabListingUid")}
            for pid, uid in (
                ("mountain_tops", "8cdfadfb-5fa6-4b4e-99db-1a02b01295c2"),
                ("perfect_fire_vfx", "d2136c01-8d35-403f-a637-146e8173bdb3"),
            ):
                entry = by_uid.get(uid)
                out["target_entries_in_catalog"][pid] = (
                    {
                        "title": entry.get("title"),
                        "developer": entry.get("developer"),
                        "fabListingUid": entry.get("fabListingUid"),
                        "cachedItemId": entry.get("cachedItemId"),
                        "present_in_cache": True,
                    }
                    if entry
                    else {"present_in_cache": False, "expected_fabListingUid": uid}
                )
        except Exception as exc:
            out["catalog_cache"] = {"path": _rel(root, cache_path), "error": repr(exc)}
    uproj = stage_dir / "FabStaging.uproject"
    if uproj.is_file():
        try:
            u = core.load_json(uproj)
            out["staging_uproject"] = {
                "path": _rel(root, uproj),
                "engine_association": u.get("EngineAssociation"),
                "has_modules": bool(u.get("Modules")),
                "plugins_count": len(u.get("Plugins", []) or []),
                "description": u.get("Description"),
            }
        except Exception as exc:
            out["staging_uproject"] = {"path": _rel(root, uproj), "error": repr(exc)}
    md = stage_dir / "FAB_IMPORT_MANIFEST.md"
    if md.is_file():
        out["import_manifest_md"] = {
            "path": _rel(root, md),
            "bytes": md.stat().st_size,
            "sha256": core.sha256_file(md),
        }
    return out


def _scan_vault_cache() -> dict:
    out = {
        "official_vault": OFFICIAL_VAULT.as_posix(),
        "official_vault_exists": OFFICIAL_VAULT.is_dir(),
        "entries": [],
        "fab_library_db": {},
        "downloaded_package_dirs": [],
        "alternate_vaults": [],
    }
    if OFFICIAL_VAULT.is_dir():
        try:
            for p in sorted(OFFICIAL_VAULT.iterdir()):
                out["entries"].append(
                    {"name": p.name, "is_dir": p.is_dir(), "bytes": (p.stat().st_size if p.is_file() else 0)}
                )
        except OSError as exc:
            out["entries_error"] = repr(exc)
        for p in sorted(OFFICIAL_VAULT.iterdir()):
            if p.is_dir() and p.name.lower() != "fablibrary":
                out["downloaded_package_dirs"].append(p.name)
        db = OFFICIAL_VAULT / "FabLibrary" / "listings_v1.db"
        if db.is_file():
            info = {
                "path": db.as_posix(),
                "bytes": db.stat().st_size,
                "read_only": True,
                "table_counts": {},
                "total_rows": None,
            }
            try:
                uri = "file:" + db.as_posix() + "?mode=ro"
                con = sqlite3.connect(uri, uri=True, timeout=2.0)
                try:
                    cur = con.cursor()
                    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")]
                    info["tables"] = tables
                    total = 0
                    for t in tables:
                        try:
                            n = int(cur.execute('SELECT COUNT(*) FROM "%s"' % t.replace('"', '""')).fetchone()[0])
                        except Exception:
                            n = None
                        info["table_counts"][t] = n
                        if n is None:
                            total = None
                        elif total is not None:
                            total += n
                    info["total_rows"] = total
                    info["known_tables"] = {t: info["table_counts"].get(t) for t in VAULT_TABLES}
                finally:
                    con.close()
            except Exception as exc:
                info["error"] = repr(exc)
            out["fab_library_db"] = info
    for alt in ALT_VAULTS:
        try:
            out["alternate_vaults"].append({"path": alt.as_posix(), "exists": alt.is_dir()})
        except Exception:
            out["alternate_vaults"].append({"path": str(alt), "exists": False})
    return out


def _scan_epic_manifests() -> dict:
    out = {"manifest_dir": EPIC_MANIFEST_DIR.as_posix(), "items": [], "engine_install_location": None}
    if not EPIC_MANIFEST_DIR.is_dir():
        return out
    for p in sorted(EPIC_MANIFEST_DIR.glob("*.item")):
        try:
            raw = core.load_json(p)
            item = {k: raw.get(k) for k in MANIFEST_ITEM_KEYS if k in raw}
            item["file"] = p.name
            out["items"].append(item)
            if str(raw.get("AppName", "")).upper().startswith("UE_") and raw.get("InstallLocation"):
                out["engine_install_location"] = str(raw.get("InstallLocation"))
        except Exception as exc:
            out["items"].append({"file": p.name, "error": repr(exc)})
    return out


def _resolve_engine_root(epic_manifests: dict, override=None):
    candidates = []
    if override:
        candidates.append(pathlib.Path(override))
    if epic_manifests.get("engine_install_location"):
        candidates.append(pathlib.Path(epic_manifests["engine_install_location"]))
    candidates.append(pathlib.Path(r"E:\DevTools\UE_5.9"))
    for cand in candidates:
        if (cand / "Engine" / "Build" / "Build.version").is_file():
            return cand
    return None


def _scan_engine(engine_root, manifest: dict) -> dict:
    out = {
        "root": engine_root.as_posix() if engine_root else None,
        "found": bool(engine_root),
        "version": None,
        "content_asset_count": 0,
        "entry_map_exists": False,
        "source_exists": False,
        "basic_shapes": [],
        "plugin_scans": {},
        "landed_engine_files": [],
    }
    if not engine_root:
        return out
    bv = engine_root / "Engine" / "Build" / "Build.version"
    try:
        v = core.load_json(bv)
        out["version"] = {
            "major": v.get("MajorVersion"),
            "minor": v.get("MinorVersion"),
            "patch": v.get("PatchVersion"),
            "changelist": v.get("Changelist"),
            "branch": v.get("BranchName"),
        }
    except Exception as exc:
        out["version_error"] = repr(exc)
    content_dir = engine_root / "Engine" / "Content"
    cnt = _count_assets(content_dir)
    out["content_asset_count"] = cnt["count"]
    out["content_bytes"] = cnt["bytes"]
    out["entry_map_exists"] = (content_dir / "Maps" / "Entry.umap").is_file()
    out["source_exists"] = (engine_root / "Engine" / "Source").is_dir()

    # manifest 声明的引擎内置文件逐个核验（大小 + SHA-256）
    for entry in manifest.get("landed_assets", []):
        if entry.get("kind") != "engine_file_group":
            continue
        checks = []
        for rel in entry.get("engine_rel_paths", []):
            p = engine_root / pathlib.Path(rel)
            checks.append(
                {
                    "rel_path": rel,
                    "exists": p.is_file(),
                    "bytes": p.stat().st_size if p.is_file() else 0,
                    "sha256": core.sha256_file(p) if p.is_file() else None,
                }
            )
        out["landed_engine_files"].append({"id": entry.get("id"), "checks": checks})
    bs_dir = content_dir / "BasicShapes"
    if bs_dir.is_dir():
        out["basic_shapes"] = sorted(
            [{"name": p.name, "bytes": p.stat().st_size} for p in bs_dir.glob("*.uasset")],
            key=lambda x: x["name"],
        )
    return out


def _scan_engine_plugins(engine_root) -> dict:
    if not engine_root:
        return {}
    plugins = engine_root / "Engine" / "Plugins"
    result = {}

    def _scan_dir(label, rel, hit_tokens=()):
        base = plugins / pathlib.Path(rel)
        if not base.is_dir():
            result[label] = {"exists": False, "asset_count": 0, "token_hits": []}
            return
        files = []
        hits = []
        for dp, _dn, fn in os.walk(base):
            for f in fn:
                low = f.lower()
                if not low.endswith((".uasset", ".umap")):
                    continue
                p = pathlib.Path(dp) / f
                files.append(p)
                if hit_tokens and any(t in p.name.lower() for t in hit_tokens):
                    rel_engine = p.resolve().relative_to(engine_root.resolve()).as_posix()
                    hits.append(rel_engine)
        hits.sort()
        result[label] = {
            "exists": True,
            "asset_count": len(files),
            "token_hits": hits[:40],
            "token_hits_total": len(hits),
        }

    _scan_dir("niagara_plugin_content", "FX/Niagara/Content", ("fire", "flame", "campfire"))
    _scan_dir("niagara_fluids_content", "FX/NiagaraFluids/Content", ("fire", "flame", "smoke"))
    _scan_dir("pcg_biome_sample_content", "Experimental/PCGBiomeSample/Content", ("boulder", "rock", "mountain"))
    return result


def _scan_runtime_map(root: pathlib.Path) -> dict:
    """只读取 Config 的地图键两行 + Source 中的运行时搭建证据，不读取其它配置行。"""
    out = {
        "map_keys": {},
        "uproject": {},
        "source_evidence": {},
        "content_umap_count": None,
        "notes": [],
    }
    cfg = root / "Config" / "DefaultEngine.ini"
    if cfg.is_file():
        allowed = ("GameDefaultMap=", "EditorStartupMap=")
        try:
            with open(cfg, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    s = line.strip()
                    for key in allowed:
                        if s.startswith(key):
                            out["map_keys"][key[:-1]] = s[len(key):].strip()
        except OSError as exc:
            out["map_keys_error"] = repr(exc)
    up = root / "ThreeBody.uproject"
    if up.is_file():
        try:
            u = core.load_json(up)
            out["uproject"] = {
                "engine_association": u.get("EngineAssociation"),
                "modules": [m.get("Name") for m in u.get("Modules", [])],
                "plugins": [
                    {"name": p.get("Name"), "enabled": bool(p.get("Enabled"))}
                    for p in u.get("Plugins", [])
                ],
            }
        except Exception as exc:
            out["uproject_error"] = repr(exc)

    def _lines_with(rel, needles):
        p = root / pathlib.Path(rel)
        found = {}
        if not p.is_file():
            return found
        try:
            lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return found
        for needle in needles:
            found[needle] = any(needle in ln for ln in lines)
        return found

    out["source_evidence"]["ThreeBodyGameMode.cpp"] = _lines_with(
        "Source/ThreeBody/ThreeBodyGameMode.cpp",
        ["AThreeBodyWorldDirector", "BuildWorld()", "SpawnActor<AThreeBodyWorldDirector>"],
    )
    out["source_evidence"]["ThreeBodyWorldDirector.cpp"] = _lines_with(
        "Source/ThreeBody/ThreeBodyWorldDirector.cpp",
        ["void AThreeBodyWorldDirector::BuildWorld()", "BuildTerrain()", "BuildLandscapeDetail()", "BuildFires()"],
    )
    out["source_evidence"]["ThreeBodyLandscape.cpp"] = _lines_with(
        "Source/ThreeBody/ThreeBodyLandscape.cpp",
        ["BuildStrataOutcrops()", "BuildScorchedEarth()", "M_ChaogeTerrain_Blend", "M_ChaogeTerrain_PBR"],
    )
    out["notes"].append("Config 仅按白名单键读取 GameDefaultMap=/EditorStartupMap=，未读取其它行。")
    return out


def _scan_data_files(root: pathlib.Path) -> dict:
    out = {}
    data_dir = root / "Content" / "Data"
    for name in ("chaoge-world.json", "chaoge-terrain.bin"):
        p = data_dir / name
        out[name] = {
            "exists": p.is_file(),
            "bytes": p.stat().st_size if p.is_file() else 0,
            "sha256": core.sha256_file(p) if p.is_file() else None,
        }
    if (data_dir / "chaoge-world.json").is_file():
        try:
            w = core.load_json(data_dir / "chaoge-world.json")
            f0 = None
            for f in w.get("fires", []):
                if int(f.get("index", -1)) == 0:
                    f0 = f
                    break
            out["summary"] = {
                "fires": len(w.get("fires", [])),
                "boulders": len(w.get("boulders", [])),
                "trees": len(w.get("trees", [])),
                "wood_pickups": len(w.get("woodPickups", [])),
                "scroll_pickups": len(w.get("scrollPickups", [])),
                "gold_route_points": len(w.get("routes", {}).get("gold", {}).get("points", [])),
                "fire0": f0,
            }
        except Exception as exc:
            out["summary_error"] = repr(exc)
    return out


def _landed_project_assets(root: pathlib.Path, manifest: dict) -> list:
    result = []
    for entry in manifest.get("landed_assets", []):
        if entry.get("kind") != "project_asset":
            continue
        rel = entry.get("disk_path", "")
        p = root / pathlib.Path(rel)
        exists = p.is_file()
        item = {
            "id": entry.get("id"),
            "ue_path": entry.get("ue_path"),
            "disk_path": rel,
            "exists": exists,
            "bytes": p.stat().st_size if exists else 0,
            "sha256": core.sha256_file(p) if exists else None,
            "role": entry.get("role"),
        }
        # 校验 /Game 路径与磁盘位置一致
        ue = str(entry.get("ue_path", ""))
        if ue.startswith("/Game/"):
            expected = "Content/" + ue[len("/Game/"):] + ".uasset"
            item["path_matches_disk"] = (expected == rel)
        result.append(item)
    return result


def scan(root=None, engine_override=None, manifest=None) -> dict:
    root_p = pathlib.Path(root).resolve() if root is not None else core.find_project_root()
    if manifest is None:
        manifest = core.load_manifest(root_p)

    content_dir = root_p / "Content"
    content_scan = _count_assets(content_dir)
    umaps = content_scan.pop("umaps")
    content_files = content_scan.pop("files")
    casts = [p for p in content_files if "Cast" in p.parts]
    landed = _landed_project_assets(root_p, manifest)

    # 工程 Content 中与目标包同名的文件（仅按文件名 token，不假设路径）
    target_matches = {pid: [] for pid in TARGET_FILE_TOKENS}
    for p in content_files:
        low = p.name.lower()
        for pid, tokens in TARGET_FILE_TOKENS.items():
            if any(t in low for t in tokens):
                target_matches[pid].append(_rel(root_p, p))

    stage_fab = _scan_stage_fab(root_p)
    for rel in stage_fab.get("content_files", []):
        low = pathlib.Path(rel).name.lower()
        for pid, tokens in TARGET_FILE_TOKENS.items():
            if any(t in low for t in tokens):
                target_matches[pid].append(rel)

    vault = _scan_vault_cache()
    epic = _scan_epic_manifests()
    engine_root = _resolve_engine_root(epic, engine_override)
    engine = _scan_engine(engine_root, manifest)
    engine["plugin_scans"] = _scan_engine_plugins(engine_root)
    runtime_map = _scan_runtime_map(root_p)
    runtime_map["content_umap_count"] = len(umaps)
    runtime_map["content_umap_files"] = umaps

    db_counts = vault.get("fab_library_db", {}).get("table_counts", {})
    db_total = vault.get("fab_library_db", {}).get("total_rows")
    no_vault_rows = (db_total == 0) and all(v == 0 for v in db_counts.values() if isinstance(v, int)) and bool(db_counts)
    stage_content_count = int(stage_fab.get("content_asset_count", 0))
    downloaded_dirs = len(vault.get("downloaded_package_dirs", []))

    target_status = {}
    for pid in TARGET_FILE_TOKENS:
        if target_matches[pid]:
            status = "files_detected_needs_ue_asset_registry_probe"
            evidence = "在工程 Content 或 Stage/Fab/Content 找到同名文件；离线无法确认 uasset 类型，需 UE AssetRegistry probe。"
        elif no_vault_rows and stage_content_count == 0 and downloaded_dirs == 0:
            status = "not_installed_verified_offline"
            evidence = "VaultCache 数据库所有表 0 行、VaultCache 无下载素材目录、Stage/Fab/Content 0 个资产、工程 Content 无同名文件。"
        else:
            status = "vault_or_stage_has_data_needs_ue_probe"
            evidence = (
                "VaultCache db total_rows=%r、downloaded_dirs=%d、Stage/Fab Content assets=%d；需在 UE 内 probe。"
                % (db_total, downloaded_dirs, stage_content_count)
            )
        target_status[pid] = {
            "status": status,
            "evidence": evidence,
            "file_matches": sorted(target_matches[pid]),
            "in_catalog_cache": bool(
                stage_fab.get("target_entries_in_catalog", {}).get(pid, {}).get("present_in_cache")
            ),
        }

    warnings = []
    if not engine_root:
        warnings.append("未找到 UE 引擎安装（Build.version 缺失）")
    if not stage_fab.get("exists"):
        warnings.append("Stage/Fab 不存在")
    if not vault.get("fab_library_db", {}).get("table_counts"):
        warnings.append("VaultCache FabLibrary SQLite 未读到表计数")

    inv = {
        "schema": 1,
        "generated_at": _now_iso(),
        "tool": "Tools/FabScene/scan_fab_scene.py",
        "scan_scope": [
            "Content/**/*.uasset,*.umap",
            "Stage/Fab/**",
            "Stage/Fab/fab_library_cached_assets.json",
            "C:/ProgramData/Epic/EpicGamesLauncher/VaultCache (dirs + FabLibrary/listings_v1.db read-only counts)",
            "C:/ProgramData/Epic/EpicGamesLauncher/Data/Manifests/*.item (whitelisted fields only)",
            "Engine/Content (counts + BasicShapes + Maps/Entry.umap)",
            "Engine/Plugins/FX/Niagara, FX/NiagaraFluids, Experimental/PCGBiomeSample (content counts/tokens)",
            "Config/DefaultEngine.ini (only GameDefaultMap/EditorStartupMap keys)",
            "ThreeBody.uproject + Source runtime-builder evidence",
            "Content/Data/chaoge-world.json + chaoge-terrain.bin",
        ],
        "project_content": {
            "asset_count": content_scan["count"],
            "bytes": content_scan["bytes"],
            "umap_count": len(umaps),
            "cast_asset_count": len(casts),
            "landed_assets": landed,
            "landed_missing": [x["id"] for x in landed if not x["exists"]],
        },
        "stage_fab": stage_fab,
        "vault_cache": vault,
        "epic_manifests": epic,
        "engine": engine,
        "runtime_map": runtime_map,
        "data": _scan_data_files(root_p),
        "target_packages": target_status,
        "warnings": warnings,
    }
    return inv


def write_inventory(root, inventory: dict) -> pathlib.Path:
    path = core.inventory_path(root)
    core.write_json(path, inventory)
    return path


def _print_summary(root, inv):
    print("=== FabScene 离线真实核验 ===")
    print("工程根: %s" % root)
    print(
        "工程 Content: %d 个 uasset/umap（umap=%d，Cast=%d），落地资产缺失=%s"
        % (
            inv["project_content"]["asset_count"],
            inv["project_content"]["umap_count"],
            inv["project_content"]["cast_asset_count"],
            inv["project_content"]["landed_missing"] or "无",
        )
    )
    sf = inv["stage_fab"]
    print(
        "Stage/Fab: 文件=%d，Content 资产=%d，目录缓存条目=%s，目标包缓存条目=%s"
        % (
            len(sf.get("files", [])),
            sf.get("content_asset_count", 0),
            sf.get("catalog_cache", {}).get("assets_len"),
            {k: v.get("present_in_cache") for k, v in sf.get("target_entries_in_catalog", {}).items()},
        )
    )
    db = inv["vault_cache"].get("fab_library_db", {})
    print(
        "VaultCache: 数据库=%s，table_counts=%s，下载素材目录=%d"
        % (
            "存在" if db.get("bytes") else "缺失",
            db.get("table_counts") or db.get("error"),
            len(inv["vault_cache"].get("downloaded_package_dirs", [])),
        )
    )
    eng = inv["engine"]
    print(
        "引擎: root=%s，版本=%s，Engine/Content 资产=%d，Entry.umap=%s，BasicShapes=%d"
        % (
            eng.get("root"),
            eng.get("version"),
            eng.get("content_asset_count", 0),
            eng.get("entry_map_exists"),
            len(eng.get("basic_shapes", [])),
        )
    )
    rm = inv["runtime_map"]
    print(
        "运行时地图证据: map_keys=%s，Content umap=%s，uproject plugins=%s，GameMode 证据=%s"
        % (
            rm.get("map_keys"),
            rm.get("content_umap_count"),
            [p.get("name") for p in rm.get("uproject", {}).get("plugins", [])],
            rm.get("source_evidence", {}).get("ThreeBodyGameMode.cpp"),
        )
    )
    print(
        "真实世界数据: fires=%s boulders=%s trees=%s fire0=%s"
        % (
            inv["data"].get("summary", {}).get("fires"),
            inv["data"].get("summary", {}).get("boulders"),
            inv["data"].get("summary", {}).get("trees"),
            inv["data"].get("summary", {}).get("fire0"),
        )
    )
    for pid, st in inv["target_packages"].items():
        print("目标包 %-18s -> %s | %s" % (pid, st["status"], st["evidence"]))
    if inv.get("warnings"):
        print("警告: %s" % "; ".join(inv["warnings"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description="ThreeBody FabScene 离线只读扫描")
    parser.add_argument("--root", default=None, help="工程根（默认自动定位）")
    parser.add_argument("--engine-root", default=None, help="显式 UE 引擎根目录")
    parser.add_argument("--write", action="store_true", help="写入 Tools/FabScene/fab_scene_inventory.json")
    parser.add_argument("--json", action="store_true", help="打印完整 JSON")
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve() if args.root else core.find_project_root()
    inv = scan(root, args.engine_root)
    if args.write:
        path = write_inventory(root, inv)
        if not args.json:
            print("已写入: %s" % path)
    if args.json:
        print(json.dumps(inv, ensure_ascii=False, indent=2))
    else:
        _print_summary(root, inv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
