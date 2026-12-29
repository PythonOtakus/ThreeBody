#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AdventureNext 增量安全安装/回滚工具（不编译、不启动 UE、不联网）。

安全条件：
  - 默认 --mode check 只读检查，不写任何文件；
  - --mode apply 仅在目标工程中两个既有文件与改前 Baseline 哈希完全一致（或显式 --force）时合并；
    新增文件不存在或内容已一致；写入前自动备份到 Stage/Gameplay/AdventureNext/.install-backups/<时间戳>/；
  - 只写入 install_manifest.json 中的 4 个文件：ThreeBodyGameMode.cpp、ThreeBodyGameModeBox.inl、
    ThreeBodyAdventureNext.inl、Content/Data/threebody-adventure-next.json；
  - 绝不修改 HUD / WorldDirector / Character / GameMode.h / PlayerController / Config / Tools / .uproject；
  - --mode rollback 从备份目录恢复本次安装前状态。

用法（在工程根 E:/Projects/ThreeBody 下）：
  python Stage/Gameplay/AdventureNext/Tools/install_adventure_next.py
  python Stage/Gameplay/AdventureNext/Tools/install_adventure_next.py --mode apply
  python Stage/Gameplay/AdventureNext/Tools/install_adventure_next.py --mode rollback --backup-id latest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys
import time
from typing import Any, Dict, List

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
DEFAULT_ROOT = STAGE.parents[2]
MANIFEST_PATH = STAGE / "install_manifest.json"
BACKUP_ROOT = STAGE / ".install-backups"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def sha256_file(p: pathlib.Path) -> str:
    return sha256_bytes(p.read_bytes())


def load_manifest(stage: pathlib.Path) -> Dict[str, Any]:
    mp = stage / "install_manifest.json"
    return json.loads(mp.read_text(encoding="utf-8-sig"))


def inspect(root: pathlib.Path, stage: pathlib.Path, manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for t in manifest["targets"]:
        overlay = stage / t["overlay"]
        dest = root / t["dest"]
        row: Dict[str, Any] = {"dest": t["dest"], "overlay": t["overlay"], "kind": t.get("kind", "replace"), "problems": []}
        if not overlay.exists():
            row["problems"].append("overlay 缺失")
            rows.append(row)
            continue
        ov_sha = sha256_file(overlay)
        row["overlay_sha256"] = ov_sha
        if t.get("overlay_sha256") and ov_sha != t["overlay_sha256"].upper():
            row["problems"].append("overlay 内容与 manifest 哈希不一致")
        row["dest_exists"] = dest.exists()
        row["dest_sha256"] = sha256_file(dest) if dest.exists() else ""
        if t["kind"] == "replace":
            base_sha = (t.get("baseline_sha256") or "").upper()
            if not dest.exists():
                row["problems"].append("目标文件缺失（不是改前基线工程）")
            elif row["dest_sha256"] == ov_sha:
                row["status"] = "already-applied"
            elif base_sha and row["dest_sha256"] != base_sha:
                row["problems"].append("目标文件与改前基线哈希不一致（可能被其他改动修改，需人工三方合并或 --force）")
                row["status"] = "conflict"
            else:
                row["status"] = "mergeable"
        else:
            if not dest.exists():
                row["status"] = "new-file"
            elif row["dest_sha256"] == ov_sha:
                row["status"] = "already-applied"
            else:
                row["problems"].append("新增目标已存在且内容不同（需人工确认或 --force）")
                row["status"] = "conflict"
        rows.append(row)
    return rows


def do_check(root: pathlib.Path, stage: pathlib.Path, manifest: Dict[str, Any]) -> int:
    rows = inspect(root, stage, manifest)
    ok = True
    print("=== AdventureNext 增量安装检查（只读，不写入）===")
    for r in rows:
        status = r.get("status", "invalid")
        if r["problems"]:
            ok = False
        print(f"[{status}] {r['dest']}")
        if r.get("dest_sha256"):
            print(f"    target sha256={r['dest_sha256']}")
        if r.get("overlay_sha256"):
            print(f"    overlay sha256={r['overlay_sha256']}")
        for p in r["problems"]:
            print("    ! " + p)
    print("结论：" + ("可以安全合并（~4 个文件）" if ok else "存在冲突/不满足条件，拒绝直接合并"))
    return 0 if ok else 1


def latest_backup(stage: pathlib.Path) -> pathlib.Path:
    backup_root = stage / ".install-backups"
    if not backup_root.exists():
        return None
    dirs = sorted([p for p in backup_root.iterdir() if p.is_dir()], key=lambda p: p.name)
    return dirs[-1] if dirs else None


def do_apply(root: pathlib.Path, stage: pathlib.Path, manifest: Dict[str, Any], force: bool) -> int:
    rows = inspect(root, stage, manifest)
    conflicts = [r for r in rows if r["problems"]]
    if conflicts and not force:
        print("REFUSED: 存在冲突，未写入任何文件；可先 --mode check 查看，或人工三方合并/显式 --force。")
        for r in conflicts:
            print(f"  {r['dest']}: {'; '.join(r['problems'])}")
        return 1
    pending = [r for r in rows if r.get("status") in ("mergeable", "new-file") or (force and r.get("status", "").startswith("conflict"))]
    if not pending:
        print("已是目标状态（全部 already-applied），无需写入。")
        return 0
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_root = stage / ".install-backups"
    backup_dir = backup_root / stamp
    # 避免同一秒重复覆盖备份目录
    suffix = 1
    while backup_dir.exists():
        backup_dir = backup_root / (stamp + f"-{suffix}")
        suffix += 1
    backup_dir.mkdir(parents=True, exist_ok=False)
    backup_manifest: Dict[str, Any] = {"timestamp": stamp, "files": []}
    for r in pending:
        dest = root / r["dest"]
        existed = dest.exists()
        entry: Dict[str, Any] = {"dest": r["dest"], "existedBefore": existed, "sha256Before": r.get("dest_sha256", "")}
        if existed:
            bp = backup_dir / r["dest"]
            bp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, bp)
        backup_manifest["files"].append(entry)
    (backup_dir / "backup_manifest.json").write_text(json.dumps(backup_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    for r in pending:
        src = stage / r["overlay"]
        dest = root / r["dest"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".adventurenext.tmp")
        shutil.copyfile(src, tmp)
        tmp.replace(dest)
        if sha256_file(dest) != r["overlay_sha256"]:
            print(f"ERROR: 写入后哈希不一致 {r['dest']}")
            return 2
        print(f"APPLIED {r['dest']} <- {r['overlay']}")
    print(f"完成：写入 {len(pending)} 个文件；备份目录 {backup_dir}")
    print("后续：请由调度方在允许编译时 Live Coding/编译，并运行离线/官方 MCP 验收；本工具不编译、不启动 UE。")
    return 0


def do_rollback(root: pathlib.Path, stage: pathlib.Path, manifest: Dict[str, Any], backup_id: str) -> int:
    backup_root = stage / ".install-backups"
    if backup_id == "latest":
        bdir = latest_backup(stage)
    else:
        bdir = pathlib.Path(backup_id)
        if not bdir.is_absolute():
            bdir = backup_root / backup_id if (backup_root / backup_id).exists() else pathlib.Path(backup_id)
    if bdir is None or not bdir.exists():
        print("REFUSED: 找不到备份目录，可用 --backup-id 指定。")
        return 1
    bm = bdir / "backup_manifest.json"
    if not bm.exists():
        print("REFUSED: 备份目录缺少 backup_manifest.json")
        return 1
    data = json.loads(bm.read_text(encoding="utf-8"))
    allowed = {t["dest"] for t in manifest["targets"]}
    for entry in data.get("files", []):
        dest_rel = entry["dest"]
        if dest_rel not in allowed:
            print("REFUSED: 备份含非 manifest 文件 " + dest_rel)
            return 1
    for entry in data.get("files", []):
        dest = root / entry["dest"]
        if entry.get("existedBefore"):
            src = bdir / entry["dest"]
            if not src.exists():
                print("ERROR: 备份文件缺失 " + str(src))
                return 2
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".rollback.tmp")
            shutil.copyfile(src, tmp)
            tmp.replace(dest)
            print("RESTORED " + entry["dest"])
        else:
            if dest.exists():
                dest.unlink()
                print("REMOVED_CREATED " + entry["dest"])
    print(f"已从 {bdir} 回滚 {len(data.get('files', []))} 个文件。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AdventureNext incremental safe installer")
    parser.add_argument("--project-root", default=str(DEFAULT_ROOT))
    parser.add_argument("--stage-dir", default="")
    parser.add_argument("--mode", choices=["check", "apply", "rollback"], default="check")
    parser.add_argument("--force", action="store_true", help="apply 时允许覆盖与基线不一致的目标（仍会先备份）")
    parser.add_argument("--backup-id", default="latest")
    args = parser.parse_args()

    root = pathlib.Path(args.project_root).resolve()
    stage = pathlib.Path(args.stage_dir).resolve() if args.stage_dir else (root / "Stage" / "Gameplay" / "AdventureNext")
    if not stage.exists():
        stage = STAGE
    manifest = load_manifest(stage)
    if args.mode == "check":
        return do_check(root, stage, manifest)
    if args.mode == "apply":
        return do_apply(root, stage, manifest, args.force)
    return do_rollback(root, stage, manifest, args.backup_id)


if __name__ == "__main__":
    sys.exit(main())
