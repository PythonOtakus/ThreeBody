#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 Stage/Interface/HUDNext/Docs/manifest.json（基线/Overlay/补丁哈希、适用条件、文件清单）。只读工程。"""
import hashlib
import io
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE = os.path.abspath(os.path.join(HERE, '..'))
ROOT = os.path.abspath(os.path.join(STAGE, '..', '..'))
FILES = {
    'cpp': 'Source/ThreeBody/ThreeBodyHUD.cpp',
    'inl': 'Source/ThreeBody/ThreeBodyHUDLook.inl',
    'hdr': 'Source/ThreeBody/ThreeBodyHUD.h',
}


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    with open(p, 'rb') as f:
        return sha_bytes(f.read())


def main():
    base_dir = os.path.join(STAGE, 'Baseline')
    over_dir = os.path.join(STAGE, 'Overlay')
    manifest = {
        'stage': 'Stage/Interface/HUDNext',
        'task': 'Third-person adventure HUDNext detail redesign (ThreeBodyHUD.cpp / ThreeBodyHUDLook.inl)',
        'generated_local': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime()),
        'ue_tested': False,
        'header_modified': False,
        'compiled_or_ran_ue': False,
        'baseline_sha256': {},
        'baseline_bytes': {},
        'overlay_sha256': {},
        'overlay_bytes': {},
        'overlay_files_same_structure_as_project': True,
        'allowed_overlay_files': ['Source/ThreeBody/ThreeBodyHUD.cpp', 'Source/ThreeBody/ThreeBodyHUDLook.inl'],
        'not_modified_live_paths': ['Source/', 'Config/', 'Content/', 'Tools/', 'Web/', 'Script/', 'ThreeBody.uproject'],
        'no_new_assets_or_dependencies': True,
        'live_coding_guards': [
            'ThreeBodyHUD.h unchanged (sha256 equals baseline)',
            'no UCLASS/USTRUCT/UENUM/UPROPERTY/UFUNCTION/GENERATED_BODY',
            'no new static storage/destructors; FUiAssets/EUiShape/FUI fields unchanged',
            'no new textures/fonts/materials/UMG/Content uassets; shape atlas remains 3x 64x64',
            'all new helpers live in anonymous namespace inside ThreeBodyHUD.cpp translation unit',
            'HUD state only reuses existing AThreeBodyHUD fields (ToastAge negative = cross-fade phase)',
        ],
        'applicable_conditions': [
            'Source/ThreeBody/ThreeBodyHUD.h sha256 equals baseline 9e696254…b191f70 (unchanged)',
            'Source/ThreeBody/ThreeBodyHUD.cpp sha256 equals baseline 20bb174c…abce1cc',
            'Source/ThreeBody/ThreeBodyHUDLook.inl sha256 equals baseline 9c495d9c…efa6b23',
            'If conflicts: use Patches/ThreeBodyHUD_HUDNext.patch with manual 3-way merge; installer refuses overwrite without --force',
        ],
        'merge_options': {
            'patch': 'git apply --check Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch && git apply Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch',
            'installer_dry_run': 'python Stage/Interface/HUDNext/Scripts/install_hud_next.py',
            'installer_apply': 'python Stage/Interface/HUDNext/Scripts/install_hud_next.py --apply',
            'rollback_patch': 'git apply --reverse Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch',
            'rollback_installer': 'python Stage/Interface/HUDNext/Scripts/install_hud_next.py --revert Stage/Interface/HUDNext/Backups/<timestamp>',
        },
        'verification_commands': [
            'python Stage/Interface/HUDNext/Scripts/check_hud_next.py --report Stage/Interface/HUDNext/Docs/check_report.json',
            'python Stage/Interface/HUDNext/Scripts/check_hud_next.py --preview Stage/Interface/HUDNext/Docs/preview --report Stage/Interface/HUDNext/Docs/check_report.json',
            'python Stage/Interface/HUDNext/Scripts/install_hud_next.py',
        ],
    }
    for k, rel in FILES.items():
        p = os.path.join(base_dir, rel)
        manifest['baseline_sha256'][rel] = sha_file(p)
        manifest['baseline_bytes'][rel] = os.path.getsize(p)
        if k in ('cpp', 'inl'):
            op = os.path.join(over_dir, rel)
            manifest['overlay_sha256'][rel] = sha_file(op)
            manifest['overlay_bytes'][rel] = os.path.getsize(op)
    # 补丁信息
    patch = os.path.join(STAGE, 'Patches', 'ThreeBodyHUD_HUDNext.patch')
    if os.path.exists(patch):
        raw = io.open(patch, encoding='utf-8').read()
        ins = sum(1 for l in raw.splitlines() if l.startswith('+') and not l.startswith('+++'))
        dels = sum(1 for l in raw.splitlines() if l.startswith('-') and not l.startswith('---'))
        manifest['patch'] = {
            'path': 'Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch',
            'sha256': sha_file(patch),
            'files_changed': 2,
            'insertions': ins,
            'deletions': dels,
            'note': 'UTF-8 (with BOM char preserved in first context line); LF; paths a/Source/ThreeBody/... -> b/Source/ThreeBody/...',
        }
    # 本阶段交付文件清单（不含临时/报告/备份）
    deliverables = []
    for rel in manifest['allowed_overlay_files']:
        deliverables.append('Stage/Interface/HUDNext/Baseline/' + rel)
        deliverables.append('Stage/Interface/HUDNext/Overlay/' + rel)
    deliverables += [
        'Stage/Interface/HUDNext/Baseline/' + FILES['hdr'],
        'Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch',
        'Stage/Interface/HUDNext/Scripts/check_hud_next.py',
        'Stage/Interface/HUDNext/Scripts/hud_layout_model.py',
        'Stage/Interface/HUDNext/Scripts/install_hud_next.py',
        'Stage/Interface/HUDNext/Scripts/make_manifest.py',
        'Stage/Interface/HUDNext/README.md',
    ]
    man_files = []
    for rel in deliverables:
        p = os.path.join(ROOT, rel.replace('/', os.sep))
        if os.path.exists(p):
            man_files.append({'path': rel, 'bytes': os.path.getsize(p), 'sha256': sha_file(p)})
    manifest['deliverable_files'] = man_files
    # 离线预览/报告存在则登记
    extra = []
    for rel in ('Docs/preview/preview_1280x720_explore.png',
                'Docs/preview/preview_1280x720_fire_arrival.png', 'Docs/preview/preview_1024x576_fire_arrival.png',
                'Docs/preview/preview_1280x720_fire_lit.png', 'Docs/preview/preview_1280x720_crisis.png'):
        p = os.path.join(STAGE, rel)
        if os.path.exists(p):
            extra.append({'path': 'Stage/Interface/HUDNext/' + rel, 'bytes': os.path.getsize(p), 'sha256': sha_file(p)})
    manifest['verification_outputs'] = extra
    out = os.path.join(STAGE, 'Docs', 'manifest.json')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    io.open(out, 'w', encoding='utf-8', newline='\n').write(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print('wrote manifest:', out, 'deliverables:', len(man_files), 'overlay:', manifest['overlay_sha256'])


if __name__ == '__main__':
    main()
