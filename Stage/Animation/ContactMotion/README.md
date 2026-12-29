# Stage/Animation/ContactMotion

玩家主角主动 C 蹲伏腿部穿地（PIE 骨盆 22.89cm、右小腿骨 calf_r -7.31cm）调查与最小接入准备包。
**本阶段纯离线**：未操作 UE/编辑器 MCP/桌面/PIE/进程，未编译，未修改 `Source/`、`Content/`、`Config/`、`Saved/`、`Tools/`、`.uproject`、其它 Stage、引擎或 ASSETMCP；所有产物在 `Stage/Animation/ContactMotion/`。已修复站姿资产样本未动，已准备重建脚本副本与防回退校验。

## 快速结论

- **根因**：现有蹲待机 `MT_M_Neutral_Crouch_Idle_Break_v01` 已被上游重定向压到骨盆 36.54cm/膝 23°/19°/脚抬高 9–15cm；实机 Body 再经 `ABP_Guard + RTG_Guard`（`Run IK Rig` 启用，`IK_Guard` FBIK `RootBone=pelvis / RootBehavior=Free`）把骨盆拉到 21.45cm（均值 22.89）、膝 5.75°/23.88°、calf_r 低于地面 7.31cm。胶囊/VisualRoot 脚底基准本身正确（PIE 站立/蹲伏 `ground_z=1070.796` 一致，root 贴地）。
- **选片**（官方 MotionSourceReview 真动作，rootless/原地）：蹲待机 `CM_M_Neutral_Crouch_Idle_Loop`、蹲行 `CM_M_Neutral_Crouch_Loop_F`（225cm/s 源）、站→蹲 `CM_M_Relaxed_Transition_Stand_to_Crouch`、蹲→站 `CM_M_Relaxed_Transition_Crouch_to_Stand`。`Crouch_Stop_F_Lfoot` 因 preserve_root +477.62cm/5s 不直接接入；蹲停用原生 Montage 0.36s 交叉淡化回深蹲待机。
- **资产/补丁**：`Tools/ue_contact_motion_assets.py` 在 `/Game/Guard/ContactMotion/` 隔离创建 `IK_Guard_ContactMotion`（RootBehavior=PinToInput）、`RTG_Guard_ContactMotion`、`ABP_Guard_ContactMotion`、`RTG_UEFN_to_Manny_ContactMotion`（仅保留 Pelvis Motion+FK+CurveRemap）及 4 条 CM 动画；`Patches/` 只改 `ThreeBodyHeroGait.inl`（原生 Montage 状态机/新角色路径）、HeroNext JSON 2 行（ABP 切换）、runtime_tuning JSON（自然速度 254.25、混合时间），与 `Stage/Animation/HemDynamics` 无锚点冲突。
- **防回退**：`RebuildGuard/` 副本让 `make_plan`/BS/ABP 重建使用原生 `MM_Idle` 并带断言；`verify_no_idle_regression.py` 26/26 PASS（修复后 ABP/BS 哈希未变、旧 MT idle 不再被选中）。
- **验证**：`Tools/verify_static.py`、`Tools/verify_contact_motion_pie.py`（官方 MCP 只读采样 + ApplyInput C/W，不启停 PIE；含站姿回归、蹲下/蹲行/停步/起身、手/剑、路径日志、可选 1.68m 低门）；回滚沙箱演练 PASS。

## 目录

| 路径 | 说明 |
|---|---|
| `Docs/CONTACT_MOTION.md` | 完整技术报告：实测数据、根因链、选片、最小补丁、资产工具、实机判据、回滚、不确定项 |
| `Data/bundles/` | 3 条官方 MotionSourceReview bundle 字节一致副本 + 新提取官方 `M_Neutral_Crouch_Idle_Loop` bundle |
| `Data/asset_plan.json` / `bundle_index.json` | 资产目标路径、重定向设置、bundle 哈希 |
| `Tools/extract_official_bundle.py` | 离线提取/校验官方 bundle |
| `Tools/analyze_evidence.py` | 生成根因/选片实测报告 |
| `Tools/ue_contact_motion_assets.py` | 常驻 UE 官方 API 资产工具（preflight/apply/verify/rollback；本阶段未运行） |
| `Tools/verify_contact_motion_pie.py` | 官方 MCP PIE 实机判据（不启停 PIE） |
| `Tools/apply_patch.py` / `rollback_drill.py` | 文本补丁备份应用/回滚与离线沙箱演练 |
| `Tools/verify_no_idle_regression.py` | 修复后站姿资产与重建副本防回退校验 |
| `Tools/verify_static.py` | 综合离线静态验证 |
| `Patches/` | 3 个最小 unified diff + expected 副本 + `rollback_manifest.json` |
| `RebuildGuard/` | MM_Idle 重建脚本副本 + `asset_plan.MM_Idle.json` |
| `Reports/` | `root_cause_evidence.json`、`selection_metrics.json`、`bundle_verify.json`、`idle_regression_check.json`、`rollback_rehearsal.json`、`offline_verify.json` |
| `Baseline/control_hashes.json` | 开工时正式控制文件 SHA-256 基线 |

## 离线复核

```powershell
python Stage\Animation\ContactMotion\Tools\extract_official_bundle.py
python Stage\Animation\ContactMotion\Tools\analyze_evidence.py
python Stage\Animation\ContactMotion\Tools\verify_no_idle_regression.py
python Stage\Animation\ContactMotion\Tools\apply_patch.py --dry-run
python Stage\Animation\ContactMotion\Tools\rollback_drill.py
python Stage\Animation\ContactMotion\Tools\verify_static.py
```

后续合入/实机步骤见 `Docs/CONTACT_MOTION.md` §4–§6；本阶段未执行任何 UE 操作。
