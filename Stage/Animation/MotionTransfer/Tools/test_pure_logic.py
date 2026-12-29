import json, pathlib, py_compile, sys
TOOLS = pathlib.Path(r'E:\Projects\ThreeBody\Stage\Animation\MotionTransfer\Tools')
sys.path.insert(0, str(TOOLS))
for p in sorted(TOOLS.glob('*.py')):
    if p.name.startswith('_'):
        continue
    py_compile.compile(str(p), doraise=True)
    print('compile ok', p.name)
import ue_ik_retarget as mt

m = json.loads(pathlib.Path(r'E:\Projects\ThreeBody\Stage\Animation\MotionTransfer\Selection\manifest.json').read_text(encoding='utf-8'))
assert mt._manifest_sha() == pathlib.Path(r'E:\Projects\ThreeBody\Stage\Animation\MotionTransfer\Selection\manifest.sha256').read_text().split()[0]
pilot = mt._selected_clips(m, 'pilot')
assert len(pilot) == 22, len(pilot)
assert all(c['pilot'] for c in pilot)
assert len(mt._tier_filter(pilot, 'A')) + len(mt._tier_filter(pilot, 'B')) == 22
assert len(mt._selected_clips(m, 'all')) == 42
for mode in ('manny', 'guard'):
    t = mt._target_cfg(m, mode)
    assert t['output_root'].startswith('/Game/Guard/MotionTransfer/')
# motion metrics synthetic (clearly synthetic, verifies formula only)
samples = []
for i in range(11):
    t = i / 10.0
    samples.append({
        'frame': i, 't': t,
        'bones': {
            'root': [0.0, 0.0, 0.0],
            'pelvis': [0.0, 0.0, 95.0 + (i % 2) * 2.0],
            'foot_l': [0.0, 10.0, 0.0 if i < 5 else 12.0],
            'foot_r': [0.0, -10.0, 0.0 if i >= 5 else 12.0],
        },
        'curves': {'contact_l': 1.0 if i < 5 else 0.0, 'contact_r': 0.0 if i < 5 else 1.0, 'movedata_speed': 150.0},
    })
met = mt._motion_metrics({'id': 'synthetic_test'}, samples, 1.0, 10, 'SYNTHETIC', None)
assert met['root']['drift_max_xy_cm'] == 0.0
assert met['feet']['foot_l']['contact_source'] == 'curve:contact_l'
assert abs(met['feet']['foot_l']['contact_duty'] - 5.0 / 11.0) < 1e-4
assert met['feet']['foot_l']['contact_intervals_sec'] == [[0.0, 0.4]]
assert abs(met['movedata_speed']['avg'] - 150.0) < 1e-6
rms = mt._root_motion_summary([{'frame': i, 't': i / 10.0, 'loc': [i * 10.0, 0.0, 0.0]} for i in range(11)], 1.0)
assert abs(rms['net_xy_cm'] - 100.0) < 1e-6 and abs(rms['avg_speed_cm_s'] - 100.0) < 1e-6
assert mt._result_is_retargeted({'status': 'IKRetargetBatchAssetStatus.RETARGETED', 'retargeted_asset_path': 'x'})
assert not mt._result_is_retargeted({'status': 'IKRetargetBatchAssetStatus.SKIPPED', 'retargeted_asset_path': ''})
print('pure logic checks ok (synthetic motion metrics only verify formulas)')
