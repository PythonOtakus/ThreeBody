# MotionSourceReview — 官方 MotionSample 原始关键帧离线调查与安全重建工具

## 当前状态

- **阶段：离线准备完成；未在 Unreal Editor / UE MCP / PIE 中执行，未接触任何 UE 进程或窗口。**
- 仅写入本目录 `Stage/Animation/MotionSourceReview/`；未修改 `Source/`、`Content/`、`Config/`、`Tools/`、`.uproject`、其它 Stage 目录，未修改任何原始 `.uasset`。
- 协议：不重启/不操作常驻编辑器，不处理加密/未知插件资源，不造通知存根，不破坏性改写二进制原包。

## 一句话结论

1. UE 5.9 MotionSample 的 `AnimSequence` 使用 `AnimationSequencerDataModel`，原始骨骼关键帧不在 `FBoneAnimationTrack` 数组里，而在 `MovieSceneControlRigParameterSection` 的 FK 控制通道 + `LegacyCurveData` 浮点曲线里。离线纯 Python 解码这些通道、按 UE 5.9 公开源码语义重建 93 根骨骼 local keys，**已用已加载实机证据验证到 0.008cm 内**（probe 200 点；23 条已测源片段全部指标 ≤0.001cm；现有 33 条 `MT_*` 与 4522 个离线报告采样点最大误差 0.000084cm）。
2. 现有临时派生 `MT_M_Relaxed_Run_Loop_F` / `_Alt` 在真正移除 root 后**确有方向偏差**：骨盆朝向均值相对官方真前向 `F` 分别偏 **-44.81° / +45.19°**，肩部朝向偏 **-35.33° / +45.08°**（它们分别保留了 FL/FR 的原地朝向）。官方 `M_Relaxed_Run_Loop_F` 重建后可消除此偏差（源片段去 root 后肩朝向均值 85.94° vs +Y 行进 yaw 90° = -4.06°，属自然躯干反向扭转）。
3. 已从官方 5.9 MotionSample 提取 **16 条真实片段**为 93 骨骼 JSON 关键帧包（`Data/bundles/`，覆盖前向 Walk/Run、起停、急停、Pivot、转向、跳跃起跳/落地、高位蹲行、站立↔深蹲过渡、高位蹲行→深蹲急停）。其中 **8 条为 rootless**（去 root 锁 ZERO，含现有运行时已写死候选路径的 JumpStart/Land），**8 条为保留官方 root motion** 的过渡（起停/Pivot/转向/蹲停）；另有 1 条全 180° 掉头保留候选仅记录、默认未输出。每条都有精确的源片段 hash、依赖审计、root 策略、裁剪与连续性数据。
4. 常驻 UE 侧工具 `Tools/ue_rebuild_retarget.py` 已写好但**只做了离线 mock 干跑**：通过官方 `AnimSequenceFactory` + `AnimationDataController` 重建 clean UEFN `AnimSequence`（不加载原脏包），再用现有 `RTG_UEFN_to_Manny` + `IKRetargetBatchOperation.run_batch_retarget_with_results` 小批重定向，最后后处理/校验/清理临时源。**真实 UE 行为、压缩、重定向质量与 PIE 视觉均留待用户在同一常驻 UE 中验收。**

## 目录

| 路径 | 作用 |
|---|---|
| `Docs/FINDINGS.md` | 详细离线调查：5.9 存储格式、通道语义、root 偏差量化、选片与衔接链、限制 |
| `Docs/OFFLINE_VALIDATION.md` | 离线真值核验、连续性与 mock 干跑数值摘要 |
| `Docs/UE_RESIDENT_RUNBOOK.md` | 后续在常驻 UE 执行的步骤、环境变量、验收与回滚 |
| `Selection/selection_manifest.json` | 16 条选片、角色、root 策略、JumpLand 裁剪、promote 映射、保留候选 |
| `Tools/msr_uasset.py` | 只读 UE5.9 uasset 解析：FK 控制通道/曲线/RichCurve/骨架参考姿态 |
| `Tools/msr_metrics.py` | 离线 FK 重建、运动/接触/朝向/接缝指标 |
| `Tools/verify_against_live.py` | 与既有实机证据（probe/23 源测/33 成品逐帧）比对 |
| `Tools/build_bundles.py` | 提取 16 条官方片段为 JSON 关键帧包并生成索引 |
| `Tools/verify_bundles.py` | 独立回读校验 bundle 与直接解析源包的一致性 |
| `Tools/analyze_candidates.py` | 生成选片指标、40 项连续性/语义检查、root 方向偏差审计 |
| `Tools/ue_rebuild_retarget.py` | **后续**在常驻 UE 运行的官方 API 工具（preflight/apply/promote/cleanup） |
| `Tools/offline_mock_unreal.py` / `offline_mock_test.py` | 仅离线干跑工具逻辑用的 mock；**不代表实机验证**（临时 mock 报告目录已清理，结果摘要保留于 `Reports/tools_offline_verification.json`） |
| `Data/bundles/*.json` / `Data/bundle_index.json` / `Data/source_dependency_audit.json` | 16 条完整 93 骨骼关键帧 + 曲线 + 源依赖审计 |
| `Reports/*.json` | 离线验证、连续性、root 偏差、bundle 校验、mock 干跑结果 |
| `Patches/README.md` / `Patches/promotion_map.json` | 零运行时补丁集成路径与仅含 jump/land 的候选映射 |

## 离线复现（不需要 UE）

```powershell
python Stage/Animation/MotionSourceReview/Tools/verify_against_live.py --write
python Stage/Animation/MotionSourceReview/Tools/build_bundles.py
python Stage/Animation/MotionSourceReview/Tools/verify_bundles.py
python Stage/Animation/MotionSourceReview/Tools/analyze_candidates.py
python Stage/Animation/MotionSourceReview/Tools/offline_mock_test.py
```

## 后续常驻 UE 入口（本阶段未执行）

```python
# 由用户后续在已确认 PIE=false 的同一常驻 UE 内通过官方 MCP execute_python 执行：
import os, runpy
os.environ["MSR_MODE"] = "preflight"   # 先 preflight；确认 ok=True 后再改 "apply"
runpy.run_path(r"E:/Projects/ThreeBody/Stage/Animation/MotionSourceReview/Tools/ue_rebuild_retarget.py", run_name="__main__")
```

详见 `Docs/UE_RESIDENT_RUNBOOK.md`。默认输出隔离在 `/Game/Guard/MotionSourceReview/Anims`，不会覆盖现有 33 条 `MT_*`；可选 `promote` 只复制两个已由现有运行时 `ThreeBodyHeroGait.inl` 写死路径的 Jump/Land 候选输出。
