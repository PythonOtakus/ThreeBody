#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Stage/Interface/HUDNext 安全增量安装 / 回滚工具（只操作 ThreeBodyHUD.cpp 与 ThreeBodyHUDLook.inl，不触碰 UE/头文件/配置/资产）。

默认行为 = 干跑（不写入任何工程文件）：
  python Stage/Interface/HUDNext/Scripts/install_hud_next.py

确认干跑输出 “READY” 后由集成会话显式应用：
  python Stage/Interface/HUDNext/Scripts/install_hud_next.py --apply

冲突时（现用 Source/ThreeBody/ThreeBodyHUD*.{cpp,inl} 已不等于本工具适用基线）：
  - 默认拒绝覆盖并退出码 2，给出适用条件与建议（用 Patches/ThreeBodyHUD_HUDNext.patch 手工三方合并）；
  - 确需覆盖时先自行备份，再加 --force（仍会拒绝修改 ThreeBodyHUD.h，且自动把当前文件备份到 Stage/Interface/HUDNext/Backups/）。

回滚（从某次 apply 生成的备份目录恢复安装前文件）：
  python Stage/Interface/HUDNext/Scripts/install_hud_next.py --revert Stage/Interface/HUDNext/Backups/<timestamp>

说明：本工具不会运行 UE、不会编译、不会执行 git 提交/清理；仅做哈希校验、备份与两文件原子替换。
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
STAGE_REL = os.path.join('Stage', 'Interface', 'HUDNext')
TARGETS = [
    'Source/ThreeBody/ThreeBodyHUD.cpp',
    'Source/ThreeBody/ThreeBodyHUDLook.inl',
]
HEADER = 'Source/ThreeBody/ThreeBodyHUD.h'
BASELINE_SHA = {
    'Source/ThreeBody/ThreeBodyHUD.cpp': '20bb174c42886d16a368b8637c54e52c60d989968495deed6797e4563abce1cc',
    'Source/ThreeBody/ThreeBodyHUDLook.inl': '9c495d9c92d866dad2f6ddb3c10b0f12bcb67f9087eaaa9346fc2c182efa6b23',
    'Source/ThreeBody/ThreeBodyHUD.h': '9e6962540a5e0221e1cd849b01ae2c4f50bc63cd90d2da907dfaa5aa9b191f70',
}
PATCH_REL = 'Patches/ThreeBodyHUD_HUDNext.patch'


def sha_file(path):
    if not os.path.exists(path):
        return None
    h = __import__('hashlib').sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(stage):
    p = os.path.join(stage, 'Docs', 'manifest.json')
    if not os.path.exists(p):
        return {}
    try:
        return json.loads(io.open(p, encoding='utf-8-sig').read())
    except Exception:
        return {}


def overlay_sha(stage, rel):
    f = os.path.join(stage, 'Overlay', rel.replace('/', os.sep))
    return sha_file(f)


def analyze(root, stage, manifest):
    base = dict(BASELINE_SHA)
    for rel, h in (manifest.get('baseline_sha256') or {}).items():
        base[rel.replace('\\', '/')] = h
    ov = {}
    for rel in TARGETS:
        ov[rel] = (manifest.get('overlay_sha256') or {}).get(rel) or overlay_sha(stage, rel)
    res = {'root': root, 'files': {}, 'blockers': [], 'warnings': [], 'ready': False, 'already': False, 'conflict': False}
    # 头文件条件：必须与基线一致（禁止头文件布局/反射变化）
    hp = os.path.join(root, HEADER.replace('/', os.sep))
    h_cur = sha_file(hp)
    res['header'] = {'path': HEADER, 'current_sha256': h_cur, 'baseline_sha256': base.get(HEADER), 'ok': h_cur == base.get(HEADER)}
    if h_cur is None:
        res['blockers'].append('缺少 ' + HEADER)
    elif h_cur != base.get(HEADER):
        res['blockers'].append('ThreeBodyHUD.h 与适用基线不同（本阶段禁止头文件布局/反射改动；请先人工核对或由调度方处理）')
    # Overlay 文件与 manifest 一致性
    res['overlay'] = {}
    for rel in TARGETS:
        op = os.path.join(stage, 'Overlay', rel.replace('/', os.sep))
        cur = sha_file(op)
        ok = cur is not None and cur == ov[rel]
        res['overlay'][rel] = {'path': 'Stage/Interface/HUDNext/Overlay/' + rel, 'sha256': cur, 'expected_sha256': ov[rel], 'ok': ok}
        if cur is None:
            res['blockers'].append('缺少 Overlay 文件：' + rel)
        elif not ok:
            res['blockers'].append('Overlay 文件与 manifest 不一致（请重跑 make_manifest.py / check_hud_next.py）：' + rel)
    # 现用 Source 状态
    all_base = True
    all_ov = True
    for rel in TARGETS:
        tp = os.path.join(root, rel.replace('/', os.sep))
        cur = sha_file(tp)
        if cur is None:
            state = 'missing'
        elif cur == base.get(rel):
            state = 'baseline'
        elif cur == ov[rel]:
            state = 'overlay'
        else:
            state = 'modified'
        all_base = all_base and state == 'baseline'
        all_ov = all_ov and state == 'overlay'
        res['files'][rel] = {'current_sha256': cur, 'baseline_sha256': base.get(rel), 'overlay_sha256': ov[rel], 'state': state}
    res['already'] = all_ov
    res['conflict'] = not (all_base or all_ov)
    if res['conflict']:
        res['warnings'].append('现用 HUD 源文件不是本工具适用基线（可能有并行会话改动）；默认拒绝覆盖，建议改用 git apply --check ' + PATCH_REL + ' 后三方合并')
    res['ready'] = (not res['blockers']) and all_base
    # 补丁只读可应用性（仅当处于基线时）
    res['patch_check'] = None
    patch_path = os.path.join(stage, PATCH_REL.replace('/', os.sep))
    if all_base and os.path.exists(patch_path):
        try:
            r = subprocess.run(['git', '-C', root, 'apply', '--check', patch_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            res['patch_check'] = {'returncode': r.returncode, 'stderr': (r.stderr or b'').decode('utf-8', 'ignore').strip()[:300]}
            if r.returncode != 0:
                res['warnings'].append('git apply --check 未通过（仍可人工检查后用 Overlay 文件复制）；' + res['patch_check']['stderr'])
        except Exception as e:
            res['warnings'].append('git 不可用，未执行 git apply --check：%s' % e)
    return res


def print_report(res):
    status = 'BLOCKED' if res['blockers'] else ('READY (dry-run, no files written)' if res['ready'] else ('ALREADY INSTALLED' if res['already'] else 'NOT APPLICABLE / CONFLICT'))
    print('== Stage/Interface/HUDNext installer = ' + status)
    h = res['header']
    print('  [header] %s  current=%s  baseline=%s  %s' % (h['path'], (h['current_sha256'] or 'MISSING')[:16], (h['baseline_sha256'] or '')[:16], 'OK' if h['ok'] else 'BLOCK'))
    for rel in TARGETS:
        f = res['files'][rel]
        print('  [target] %-42s state=%-8s current=%s overlay=%s' % (rel, f['state'], (f['current_sha256'] or 'MISSING')[:16], (f['overlay_sha256'] or '')[:16]))
    for rel in TARGETS:
        o = res['overlay'][rel]
        print('  [overlay] %s sha=%s %s' % (rel, (o['sha256'] or 'MISSING')[:16], 'OK' if o['ok'] else 'MISMATCH'))
    if res.get('patch_check') is not None:
        print('  [patch] git apply --check rc=%d %s' % (res['patch_check']['returncode'], res['patch_check']['stderr']))
    for b in res['blockers']:
        print('  [BLOCK] ' + b)
    for w in res['warnings']:
        print('  [WARN] ' + w)


def atomic_copy(src, dst):
    tmp = dst + '.hudnext_tmp'
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def do_apply(root, stage, manifest, force=False):
    res = analyze(root, stage, manifest)
    print_report(res)
    if res['blockers']:
        print('  APPLY ABORTED: 阻断条件优先（头文件 / Overlay / manifest）。')
        return 2
    if res['already']:
        print('  已安装（两文件均等于 Overlay 哈希），无需重复复制。')
        return 0
    if res['conflict'] and not force:
        print('  APPLY ABORTED: 现用文件与适用基线不一致；确认要覆盖请先自行备份并显式加 --force，或用补丁手工合并。')
        return 2
    # 备份当前两份文件 + 安装前哈希
    stamp = time.strftime('%Y%m%d-%H%M%S', time.localtime())
    bdir = os.path.join(stage, 'Backups', stamp)
    k = 1
    while os.path.exists(bdir):
        bdir = os.path.join(stage, 'Backups', stamp + '-%d' % k)
        k += 1
    os.makedirs(os.path.join(bdir, 'Source', 'ThreeBody'), exist_ok=True)
    meta = {'tool': 'install_hud_next.py', 'time': stamp, 'root': root, 'forced': bool(force and res['conflict']), 'files': {}}
    for rel in TARGETS:
        tp = os.path.join(root, rel.replace('/', os.sep))
        cur = sha_file(tp)
        if cur is not None:
            shutil.copyfile(tp, os.path.join(bdir, rel.replace('/', os.sep)))
        meta['files'][rel] = {'pre_sha256': cur, 'overlay_sha256': res['overlay'][rel]['sha256']}
    io.open(os.path.join(bdir, 'backup_meta.json'), 'w', encoding='utf-8').write(json.dumps(meta, ensure_ascii=False, indent=2))
    # 原子覆盖两文件
    for rel in TARGETS:
        src = os.path.join(stage, 'Overlay', rel.replace('/', os.sep))
        dst = os.path.join(root, rel.replace('/', os.sep))
        atomic_copy(src, dst)
    # 校验结果
    post_ok = all(sha_file(os.path.join(root, rel.replace('/', os.sep))) == res['overlay'][rel]['sha256'] for rel in TARGETS)
    meta['post_sha256'] = {rel: sha_file(os.path.join(root, rel.replace('/', os.sep))) for rel in TARGETS}
    meta['post_ok'] = bool(post_ok)
    io.open(os.path.join(bdir, 'backup_meta.json'), 'w', encoding='utf-8').write(json.dumps(meta, ensure_ascii=False, indent=2))
    docs = os.path.join(stage, 'Docs')
    os.makedirs(docs, exist_ok=True)
    io.open(os.path.join(docs, 'last_install.json'), 'w', encoding='utf-8').write(json.dumps({
        'event': 'apply', 'time': stamp, 'backup_dir': os.path.relpath(bdir, root).replace('\\', '/'),
        'forced': meta['forced'], 'post_ok': bool(post_ok), 'files': TARGETS,
    }, ensure_ascii=False, indent=2))
    print('  APPLIED: %s  (backup: %s, post_ok=%s)' % (', '.join(TARGETS), os.path.relpath(bdir, root), post_ok))
    print('  回滚：python Stage/Interface/HUDNext/Scripts/install_hud_next.py --revert ' + os.path.relpath(bdir, root).replace('\\', '/'))
    return 0 if post_ok else 3


def do_revert(root, stage, backup_dir, force=False):
    bdir = backup_dir if os.path.isabs(backup_dir) else os.path.join(root, backup_dir)
    meta_path = os.path.join(bdir, 'backup_meta.json')
    if not os.path.exists(meta_path):
        print('  REVERT ABORTED: 找不到 backup_meta.json：' + meta_path)
        return 2
    meta = json.loads(io.open(meta_path, encoding='utf-8-sig').read())
    ok = True
    for rel in TARGETS:
        info = (meta.get('files') or {}).get(rel) or {}
        src = os.path.join(bdir, rel.replace('/', os.sep))
        dst = os.path.join(root, rel.replace('/', os.sep))
        if not os.path.exists(src):
            print('  REVERT ABORTED: 备份缺少 ' + rel)
            return 2
        cur = sha_file(dst)
        ov = info.get('overlay_sha256')
        if cur != ov and not force:
            print('  REVERT BLOCKED: %s 当前内容不等于安装后哈希（可能又被修改）；请人工核对或加 --force。' % rel)
            ok = False
            continue
        atomic_copy(src, dst)
        if sha_file(dst) != info.get('pre_sha256'):
            print('  REVERT VERIFY FAILED: ' + rel)
            ok = False
    if ok:
        docs = os.path.join(stage, 'Docs')
        os.makedirs(docs, exist_ok=True)
        io.open(os.path.join(docs, 'last_install.json'), 'w', encoding='utf-8').write(json.dumps({
            'event': 'revert', 'time': time.strftime('%Y%m%d-%H%M%S', time.localtime()),
            'backup_dir': os.path.relpath(bdir, root).replace('\\', '/'), 'ok': True, 'files': TARGETS,
        }, ensure_ascii=False, indent=2))
        print('  REVERTED from ' + os.path.relpath(bdir, root))
        return 0
    return 2


def main():
    ap = argparse.ArgumentParser(description='Stage/Interface/HUDNext safe incremental installer (dry-run by default)')
    ap.add_argument('--root', default=DEFAULT_ROOT)
    ap.add_argument('--apply', action='store_true', help='真正写入两文件（先自动备份到 Stage/Interface/HUDNext/Backups）')
    ap.add_argument('--force', action='store_true', help='允许在冲突/回滚目标已被他改时覆盖（仍拒绝改头文件）')
    ap.add_argument('--revert', default='', metavar='BACKUP_DIR', help='从某次 apply 备份目录恢复')
    ap.add_argument('--json', action='store_true', help='干跑时输出 JSON 报告')
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    stage = os.path.join(root, STAGE_REL)
    manifest = load_manifest(stage)
    if args.revert:
        return do_revert(root, stage, args.revert, force=args.force)
    if args.apply:
        return do_apply(root, stage, manifest, force=args.force)
    res = analyze(root, stage, manifest)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print_report(res)
        if res['ready']:
            print('  适用条件满足：头文件与基线一致；现用 cpp/inl 均等于基线；Overlay 与 manifest 一致。可执行 --apply。')
        elif res['already']:
            print('  两文件已是 Overlay 版本，无需操作。')
        elif res['conflict']:
            print('  存在冲突：请用 Patches/ThreeBodyHUD_HUDNext.patch 人工三方合并，或确认后 --force。')
    return 0 if (not res['blockers']) and (res['ready'] or res['already']) else 2


if __name__ == '__main__':
    sys.exit(main())
