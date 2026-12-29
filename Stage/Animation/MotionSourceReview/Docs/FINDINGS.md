# MotionSourceReview 离线调查报告（UE 5.9 / Game Animation Sample 5.9）

> 本报告全部为**离线只读调查与离线工具验证**。本阶段没有启动、操作、附着任何 Unreal Editor/PIE/独立窗口，没有使用 UE MCP，没有编译 UE，没有修改 `Source/Content/Config/Tools/.uproject` 或其它 Stage 目录。后续 UE 内验证清单见同目录 `UE_RESIDENT_RUNBOOK.md`。

## 1. 调查目标与约束

- 目标：确认能否从本地引擎已有公开 API 或项目已授权、未加密未打包的官方 MotionSample 动画数据中，**可靠读取并验证官方选片的原始骨骼关键帧**，并据此准备面向官方 `AnimSequence` DataController 的重建/重定向工具，补齐真正前向 Walk/Run、起停、Pivot、跳跃落地、转向、急停、真实蹲伏静止过渡。
- 约束：不改二进制原包、不造存根、不导入未知插件、不加载缺依赖（PoseSearch/Foley）原包、不处理加密资源、不重开 UE、不占用桌面；只写 `Stage/Animation/MotionSourceReview/`。
- 首选生态：Epic 官方 MotionSample 原始动捕资源 + UE 5.9 官方 `AnimSequenceFactory` / `AnimationDataController` / `AnimationLibrary` / `IKRetargeter` / `IKRetargetBatchOperation` / `AnimPoseExtensions`；已有 `RTG_UEFN_to_Manny` 重定向链继续复用。

## 2. UE 5.9 官方片段原始关键帧实际存在哪里

### 2.1 结论：不是传统 `BoneAnimationTracks` 序列化数组

对官方 `Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/**` 的 `.uasset`（UE5=1018）离线解析发现：

- `AnimSequence` 导出对象只有曲线/压缩设置/`DataModelInterface` 等元数据；`DataModelInterface` 指向 `AnimationSequencerDataModel` 导出。
- `AnimationSequencerDataModel` 只序列化：
  - `LegacyCurveData.FloatCurves`（精确 `FRichCurve` 关键帧，GASP 接触曲线通常为 60 Hz 线性键）；
  - `MovieScene` 指针、曲线元数据 Map、`Signature`。
- `MovieScene` → `MovieSceneControlRigParameterTrack` → `MovieSceneControlRigParameterSection` 中序列化了：
  - **`TransformParameterNamesAndCurves`：88 个 FK 控制通道**（`root_CONTROL`、`pelvis_CONTROL`……每个含 Translation[3]、Rotation[3]、Scale[3] 三组 `FMovieSceneFloatChannel`，多数为 30 Hz 逐帧键）；
  - **`ScalarParameterNamesAndCurves`：浮点曲线控制通道**（`contact_l_CURVE_CONTROL`、`movedata_speed_CURVE_CONTROL` 等，刻度可能是 30 / 240000 等，插值模式含线性、三次与常数阶跃）。
- 核对本地 UE 5.9 源码 `Engine/Plugins/Animation/AnimationData/Source/AnimationData/Private/AnimSequencerDataModel.cpp`：
  - `GetBoneAnimationTracks()` 已弃用并返回空静态数组；`GetNumBoneTracks()` 返回 FK 控制节中的 transform 参数数量；
  - 原始 FBoneAnimationTrack 等价关键帧由 `IterateTransformControlCurve()` 从 FK 控制通道生成：位置 = 通道 Translation，旋转 = `FQuat::MakeFromEuler(Rotation)`（即 `FRotator(Pitch=R[1], Yaw=R[2], Roll=R[0]).Quaternion()`），缩放 = Scale；
  - `GeneratePoseData()` 从 FK 控制骨层级写 local pose，并计算虚拟骨 local = `TargetComponent.GetRelativeTransform(SourceComponent)`。

因此，**“直接读取 FBoneAnimationTrack 原始关键帧”在 UE 5.9 MotionSample 上的正确可靠等价路径，是直接解码这些 FK 控制通道原始键与 LegacyCurveData 原始键，再按 UE 源码语义重建 local 骨骼关键帧。** 本阶段已实现该路径并验证。

### 2.2 通道/骨架语义（离线核实 + 实机证据比对）

1. **FK 语义**：对 91 根原始骨骼，若存在 `<bone>_CONTROL` 通道：
   - 某分量组（Translation/Rotation/Scale）有任意通道数据时，取通道值（缺失的子通道用恒等默认 0/0/1）；
   - 整组无数据时取骨架参考姿态 local 分量（H2 absolute-local-with-ref-fallback）；
   - 无控制通道的 3 根原始骨骼保持参考姿态；
   - 2 根虚拟骨 `VB hand_l_prop_01`、`VB hand_r_prop_01` 按 `GeneratePoseData` 同式由手与 `prop_01` 计算；最终 93 骨。
2. **骨架参考姿态**：从项目现有 `Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset` 的 `USkeleton` 导出二进制 `FReferenceSkeleton`（91 原始骨 80 字节 double FTransform）与 `VirtualBones` 属性只读解析；未改未存。
3. **曲线**：以 `LegacyCurveData.FloatCurves` 的精确 RichCurve 键为准；`ScalarParameterNamesAndCurves` 在各自键时刻与 RichCurve 对照，16 条选片全部最大差 **0.0**。
   - 线性/分片线性曲线：精确保留源关键帧（裁剪时在边界求源曲线值并裁到 play length）。
   - 三次曲线（`enable_warping`、`disable_additiveleans`）：实现 UE `EvalForTwoKeys` 非加权 Bezier 公式离线求值，输出重采样为 120 Hz 线性键（相对精确三次最大误差 ≤0.000922）。
   - 常数阶跃曲线（`enable_turninplacesteering`）：240 Hz 采样为线性键，官方阶跃时刻落在 240 Hz 网格上，输出仅有 ≤4.17 ms 线性边沿；30fps 动画采样帧上精确。
   - 不使用未实机验证的 Python `RichCurveKey` 对象构造；只使用既有已验证官方 API `AnimationLibrary.add_curve` + `add_float_curve_keys`。
4. **Root motion 标志**：源文件 `bEnableRootMotion=True`、`bForceRootLock=True`、`RootMotionRootLock=RefPose`；离线解析 `BoolProperty` 值在 tag flags 0x10。已有 33 条成品的 `RootMotionRootLock` 为枚举 FName `ERootMotionRootLock::Zero`。

## 3. 离线解码验证（全部对照既有已加载实机证据）

证据来自之前会话已加载成功的真实片段与报告，本阶段只读比对：

| 验证 | 数据量 | 结果 |
|---|---:|---|
| `probe_facing.json`（FL/FR/SlideOutCrouch/CrouchBreak01 4 片段 × 5 帧 × 10 骨） | 200 点 | 最大位置误差 **0.0078 cm**；最大 pitch/yaw 误差 0.005° |
| `measure_candidates.json`（23 条已加载源片段：root 轨迹、骨盆高/跨度、全 93 骨接缝、足高、接触占空比、曲线集合） | 23 条 × 全部指标 | root 位置 ≤0.00005 cm，路径 ≤0.00024 cm，骨盆/足/接缝 ≤0.00055 cm，接触占空比 0，曲线名全匹配 |
| 现有 33 条 `MT_*` 成品 uasset 离线重算 vs 两份逐帧报告 JSON | 4,522 个采样点 | 最大骨骼位置误差 **0.000084 cm**，最大曲线误差 5e-6；长度/帧数/曲线/root 锁标志全部一致 |
| 16 条选定官方源片段 bundle 往返（JSON 6 位小数位置 / 8 位小数四元数） | 16 × 93 骨 × 全部帧 | 相对直接解析最大位置误差 **1e-6 cm**、旋转误差 **1e-6°**；输出指标误差 0；帧采样曲线误差 ≤1.8e-7 |

结论：解码与 FK 重建链路在已有真实官方片段及已加载成品上达到数值等价；未验收的是**新建资产在 UE 内的保存/压缩/重定向实现行为**，不是离线算法正确性。

## 4. 临时派生正向跑的真实方向偏差核验

### 4.1 方法

- 离线解码官方 `Run/M_Relaxed_Run_Loop_FL`、`FR`、`F`、`Neutral F`，以及已加载成品 `MT_M_Relaxed_Run_Loop_{F,F_Alt,FL,FR}`。
- 骨盆 local yaw 取每帧四元数→UE Rotator yaw，再做角度展开平均；
- 躯干朝向取 `upperarm_l - upperarm_r` 的侧向向量推导前方朝向（UE 左手坐标：forward = (-lat.y, lat.x)），去 root 后原地姿态平均；
- 用已加载的 FL/FR 成品对（同骨架重定向前后）标定重定向 yaw 偏移：骨盆 FL -0.051°、FR +0.664°（均值 +0.307°）；肩部均值 -0.095°。

### 4.2 实测数值（详见 `Reports/run_direction_audit.json`）

| 片段 | 行进方向 yaw | 骨盆 local yaw 均值 | 原地肩部朝向均值 | 说明 |
|---|---:|---:|---:|---|
| 官方源 FL | 45.0° | 43.333° | 50.595° | 88 键 (2.9s / 87 帧)；行进 +45° 斜向，躯干对齐良好 |
| 官方源 FR | 135.0° | 133.333° | 130.937° | 行进 -45° 斜向 |
| **官方源 F** | **90.0° (+Y)** | **88.333°** | **85.937°** | 真前向；骨盆 -1.67°、肩 -4.06° 自然反向扭转；并非 FL 的刚性旋转（肩朝向增益 35.34°，骨盆增益 45.0°） |
| 源 Neutral F | 90.0° | 96.204° | 89.803° | 500cm/s 快跑风格，仅参考 |
| 现有成品 `MT_..._FL` | — | 43.282° | 50.549° | 去 root 原地姿态 |
| 现有成品 `MT_..._FR` | — | 133.997° | 130.794° | 去 root 原地姿态 |
| **现有派生 `MT_..._F`** | 预期 90° | **43.831°** | **50.510°** | 去 root 后基本等同 FL 原地姿态；相对官方 F 期望（88.639° / 85.843°）偏差 **-44.808° / -35.333°** |
| **现有派生 `MT_..._F_Alt`** | 预期 90° | **133.831°** | **130.920°** | 去 root 后基本等同 FR 原地姿态；偏差 **+45.191° / +45.077°** |

### 4.3 结论与处置

- **确实存在方向偏差**。`derive_forward_run.json` 里只把 `root` 轨旋转 +45°/-45°，重定向时整体世界姿态曾对齐，但后处理 `remove_bone_animation("root")` 后，子骨 local 姿态回到原 FL/FR 朝向；F 与 F_Alt 只是左右相反的 ±45° 偏差，不能当作真正前向跑单独使用。
- 处置：选官方真正前向 `M_Relaxed_Run_Loop_F`（2.9s/87 帧，根位移 +Y 1087.5cm=375cm/s，含 contact_l/r、movedata_speed、enable_warping、phase），经 DataController 重建 + 现有 `RTG_UEFN_to_Manny` 重定向，继续走既有 rootless 零锁后处理。去 root 后它天然面朝 +Y（源片段 in-place 骨盆均值 88.33°、肩 85.94° vs 行进 yaw 90°），不再有 ±45° 偏差。
- 现有 33 条成品**未改动**；建议后续验证通过后再决定是否以 `MSR_M_Relaxed_Run_Loop_F` 取代派生两条。

## 5. 官方选片（16 条）与 root/裁剪策略

详见 `Selection/selection_manifest.json` 与 `Data/bundle_index.json`。root 策略两类：

- `remove_root_zero_lock`（8 条）：后处理移除 root 骨轨道、通知轨，`bEnableRootMotion=false`、强制 `ZERO` 锁，输出 `HasRootMotion()==false`。用于循环/待机/原地过渡/JumpStart/LandCore，兼容现有 `ThreeBodyHeroGait.inl` 的 `PickSequence`（其明确跳过 `HasRootMotion()` 的片段）和已有 33 条成品约定。
- `preserve_root`（8 条）：保留重定向后的 root 轨与官方标志（enable=true、force=true、RefPose），仅清通知。携带官方前进位移/root yaw，需要 root-motion-aware 接入；或后续用 `MSR_POLICY_OVERRIDE=remove_root_zero_lock` 生成原地变体（转向/Pivot 会失去转向，不建议）。

| 角色 (clip_id) | 官方源资产 | 输出名 (`/Game/Guard/MotionSourceReview/Anims/`) | root 策略 | 长度/帧 | 官方源根净位移 cm / 均速 cm/s / root yawΔ | 骨盆均高 cm | 源曲线 | 关键理由 |
|---|---|---|---|---:|---|---:|---|---|
| `Stand_Idle_Relaxed` | `M_Relaxed_Stand_Idle_Loop` | `MSR_M_Relaxed_Stand_Idle_Loop` | rootless | 10.0 / 300 | 0 / 0 / 0 | 92.15 | contact_l/r | Relaxed 系列的精确站立锚点；官方 LookAtPOI 待机 f0 对它有 max 25.08 / avg 5.54cm / 骨盆 0.91cm 差（含 poi 辅助骨，见 6.2） |
| `Walk_Loop_F` | `M_Relaxed_Walk_Loop_F` | `MSR_M_Relaxed_Walk_Loop_F` | rootless | 4.1 / 123 | [0,676.5,0] / 165 / 0° | 89.15 | contact_l/r, movedata_speed, enable_warping, phase | 官方真前向走；去 root 后肩朝向均值 89.38° vs 90° 行进 yaw (-0.63°) |
| `Walk_Start_F_Lfoot` | `M_Relaxed_Walk_Start_F_Lfoot` | `MSR_M_Relaxed_Walk_Start_F_Lfoot` | preserve_root | 3.5 / 105 | [0,535.44,0] / 152.98 / 0° | 88.36 | contact_l/r, movedata_speed, enable_warping, phase | 首帧=Relaxed Stand Idle 0.00cm；末帧=Walk Loop 最佳接缝 max 0.23cm |
| `Walk_Stop_F_Lfoot` | `M_Relaxed_Walk_Stop_F_Lfoot` | `MSR_M_Relaxed_Walk_Stop_F_Lfoot` | preserve_root | 3.7 / 111 | [0,244.74,0] / 66.15 / 0° | 91.17 | enable_turninplacesteering, contact_l/r, movedata_speed, phase, steeringtargettime | 首帧=Walk Loop 最佳接缝 max 0.27cm；末帧=Relaxed Stand Idle 0.00cm；f53 后 root 残余 <0.05cm、f59 归零 |
| `Run_Loop_F` | `M_Relaxed_Run_Loop_F` | `MSR_M_Relaxed_Run_Loop_F` | rootless | 2.9 / 87 | [0,1087.5,0] / 375 / 0° | 88.58 | contact_l/r, movedata_speed, enable_warping, phase | 官方真前向跑，消除派生 ±45° 偏差；源去 root 肩均值偏差 -4.06° |
| `Run_Start_F_Lfoot` | `M_Relaxed_Run_Start_F_Lfoot` | `MSR_M_Relaxed_Run_Start_F_Lfoot` | preserve_root | 3.0 / 90 | [0,998.95,0] / 332.98 / 0° | 85.80 | contact_l/r, movedata_speed, enable_warping, phase | 首帧=Relaxed Stand Idle 0.00cm；末速≈375cm/s；末帧与 Run Loop 最佳 f75 差 max 7.23/avg 2.75cm（短融合） |
| `Run_Stop_F_Lfoot` | `M_Relaxed_Run_Stop_F_Lfoot` | `MSR_M_Relaxed_Run_Stop_F_Lfoot` | preserve_root | 3.833 / 115 | [0,407.70,0] / 106.36 / 0° | 88.88 | enable_turninplacesteering, contact_l/r, movedata_speed, steeringtargettime | 官方急停/停步；首帧=Run Loop f55 max 0.99/avg 0.06cm；末帧=Relaxed Stand Idle max 0.17cm；f44 后 XY 速度 <1cm/s、f50 起 root 归零 |
| `Run_Turn_L_090_Lfoot` | `M_Relaxed_Run_Turn_L_090_Lfoot` | `MSR_M_Relaxed_Run_Turn_L_090_Lfoot` | preserve_root | 3.933 / 118 | [-444.16,1056.95,0] / 369.54 / **-90°** | 86.55 | disable_additiveleans, contact_l/r, movedata_speed, enable_warping, phase, steeringtargettime | 行进 90° 转向；首帧=Run Loop max 0.95/avg 0.07cm；末帧接回循环最佳 max 5.43/avg 2.71cm；root yaw -90° |
| `Run_Pivot_F_B_Lfoot` | `M_Relaxed_Run_Pivot_F_B_Lfoot` | `MSR_M_Relaxed_Run_Pivot_F_B_Lfoot` | preserve_root | 3.9 / 117 | [0,-496.76,0] / 339.8 / 0°（路径全长1325cm，先+Y峰414cm再折返） | 85.10 | contact_l/r, movedata_speed, enable_warping, phase | 官方 Pivot，实测为**backpedal 风格**：root yaw 0、肩朝向变化 +25.2°、头 +2.5°（胸/头仍朝+Y），骨盆 twist 114.4°；首帧=Run Loop f54 骨盆0.00/全身 max 5.13cm |
| `Stand_Turn_090_L` | `M_Relaxed_Stand_Turn_090_L` | `MSR_M_Relaxed_Stand_Turn_090_L` | preserve_root | 2.0 / 60 | [0,0,0] / 0 / **-90°** | 92.14 | enable_turninplacesteering, contact_l/r, steeringtargettime | 原地 90° 转向；首末局部姿态=Relaxed Stand Idle 0.00cm；转向全靠 root yaw，去 root 会失效 |
| `Jump_Start` | `M_Relaxed_Jump_F_Start_Stand_Lfoot` | `MSR_M_Relaxed_Jump_F_Start_Stand_Lfoot` | rootless（源有root Z弧） | 2.833 / 85 | 源根净位移 [0,0,-626.87]；f35 根Z 峰值 +103.30cm | 78.73 | 无 | 首帧=Relaxed Stand Idle 0.00cm；f0-18蓄力、f20 最后接地（f21 root Z +2.99cm 起升）、f35 顶点、之后下落；与现有运行时 `jump_start` 候选路径名一致 |
| `Jump_Land_Core` | `M_Relaxed_Jump_F_Land_Stand_Light_Lfoot`（裁剪 15..115） | `MSR_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot` | rootless | **3.333 / 100**（源 3.833/115） | 源根净位移 [0,168.16,-474.04]；起点 root [0,-168.16,474.04]；f15 接地 root=[0,0,0] | 89.26（全程） | 无 | 官方接地点 f15 为裁剪起点（避免 f0-14 的 0.5s 空中+4.74m 预落段），末帧 f115=Relaxed Stand Idle 0.00cm；与现有运行时 `land` 候选路径名一致 |
| `Stand_to_Crouch` | `M_Relaxed_Transition_Stand_to_Crouch` | `MSR_M_Relaxed_Transition_Stand_to_Crouch` | rootless | 2.5 / 75 | 0 / 0 / 0 | 51.22 | contact_l/r | f0=Relaxed Stand Idle 0.00cm；f75=官方深蹲待机 0.00cm（已加载 `MT_M_Neutral_Crouch_Idle_Break_v01..05` 首帧对深蹲待机 max 0.004cm） |
| `Crouch_to_Stand` | `M_Relaxed_Transition_Crouch_to_Stand` | `MSR_M_Relaxed_Transition_Crouch_to_Stand` | rootless | 2.5 / 75 | 0 / 0 / 0 | 86.59 | contact_l/r | f0=深蹲待机 0.00cm；f75=Relaxed Stand Idle 0.00cm |
| `Crouch_Stop_F_Lfoot` | `M_Neutral_Crouch_Stop_F_Lfoot` | `MSR_M_Neutral_Crouch_Stop_F_Lfoot` | preserve_root | 5.0 / 150 | [0,477.62,0] / 95.52 / 0° | 53.42 | contact_l/r, movedata_speed | 高位半蹲(68cm)→低位深蹲(43cm)的真实减速过渡；首帧与 Neutral Crouch Loop f22 差 max 5.48/avg 1.93cm（需短融合）；末帧=深蹲待机 max 0.101cm；root f66 停 |
| `Crouch_Loop_F` | `M_Neutral_Crouch_Loop_F` | `MSR_M_Neutral_Crouch_Loop_F` | rootless | 3.7 / 111 | [0,832.51,0] / 225 / 0° | 68.38 | contact_l/r, movedata_speed, enable_warping, phase | 官方高位前向蹲行；与已加载 LookAtPOI 蹲行同运动但无面部 LookAt 覆盖且有真实接触/相位曲线；与 Crouch_Stop 同属 Neutral 蹲姿族 |

> 16 条中 8 条 `remove_root_zero_lock`、8 条 `preserve_root`。其中 `Crouch_Stop`、`Run_Pivot`、`Run_Turn` 有曲线/root 组合，后续若使用 `MSR_POLICY_OVERRIDE=remove_root_zero_lock` 强切原地，请只用于试验而非默认接入。

### 5.1 保留候选（已离线调查但默认不输出）

- `M_Relaxed_Run_Start_F_Rfoot`（末帧对 RunLoop max 6.02/avg 2.84cm）、`M_Relaxed_Run_Stop_F_Rfoot`（首帧对 RunLoop max 5.06cm，差于 Lfoot 的 0.99cm）。
- `M_Relaxed_Run_Turn_L_180_Lfoot`：**真正整体 180° 掉头**（4.0s/120 帧，340.62cm/s，root yaw 0→-180°，根净位移 [0,-596.47,0]）；首帧对 Run Loop f55 max 0.947cm，末帧对 Run Loop 最佳 max 5.43cm。用户在 PIE 中若需要真正 180° 转身（而不是 backpedal 式 Pivot），优先扩充该条。
- `M_Relaxed_Run_Pivot_F_B_Rfoot`、`M_Relaxed_Run_Turn_R_090_Lfoot`、`M_Relaxed_Walk_Turn_090_L_Lfoot`、`M_Neutral_Run_Loop_F`（500cm/s 快跑）、Neutral 起跳/落地与 Neutral Stand↔Crouch 版本（与 Neutral 待机闭环，不与 Relaxed 锚点混用）。
- 官方深蹲待机循环 `M_Neutral_Crouch_Idle_Loop`：现有 `MT_M_Neutral_Crouch_Idle_Break_v01..05` 首帧与它 0.004cm 一致，无需重复产出。

## 6. 真实衔接链与已知缺口

完整 40 项检查见 `Reports/continuity_report.json`（`failed_checks` 为空；带 `pass` 规则的项全部为 true，其余为 info / reserve / blend_gap / comparison / limitation 记录项）。

### 6.1 精确闭环（源骨架 93 骨 in-place 位置最大差）

- **Relaxed 站立锚点闭环**：`M_Relaxed_Stand_Idle_Loop` f0 = `Walk_Start_F_Lfoot` f0 = `Run_Start_F_Lfoot` f0 = `Jump_Start` f0 = `Stand_Turn_090_L` f0/f60 = `Walk_Stop_F_Lfoot` f111 = `Run_Stop_F_Lfoot` f115 = `Jump_Land...` f115 = `Stand_to_Crouch` f0 = `Crouch_to_Stand` f75（均 0.00–0.17cm max）。
- **Walk 循环闭环**：`Walk_Start_F_Lfoot` f105 ↔ `Walk_Loop_F` 最佳 f92 max 0.23cm；`Walk_Stop_F_Lfoot` f0 ↔ Walk Loop 最佳 f82 max 0.27cm。
- **Run 起停/转向闭环**：
  - `Run_Stop_F_Lfoot` f0 ↔ `Run_Loop_F` f55 max 0.995cm / avg 0.058cm；`Run_Turn_L_090_Lfoot` f0 ↔ Run Loop f55 max 0.947cm / avg 0.073cm；`Run_Pivot_F_B_Lfoot` f0 ↔ Run Loop f54 骨盆 0.00cm / 全身 max 5.128cm。
  - `Run_Start_F_Lfoot` f90 ↔ Run Loop 最佳 f75 max 7.23cm / avg 2.75cm；`Run_Turn_L_090_Lfoot` f118 ↔ Run Loop 最佳 f53 max 5.43cm / avg 2.71cm —— **需约 0.1–0.2s 短交叉淡化**。
  - `Run_Pivot_F_B_Lfoot` 末尾是后退跑姿态，不与前向 Run Loop 直接同姿态。
- **深蹲静止闭环**：`M_Neutral_Crouch_Idle_Loop` f0 ↔ `M_Neutral_Crouch_Idle_Break_v01..05` f0（max 0.004cm）；`Stand_to_Crouch` f75 ↔ 深蹲待机 f0（0.00cm）；`Crouch_to_Stand` f0 ↔ 深蹲待机 f0（0.00cm）；`Crouch_Stop_F_Lfoot` f150 ↔ 深蹲待机 max 0.101cm。
- **Pivot 语义已纠正**：`Run_Pivot_F_B_Lfoot` 数据上是胸/头保持朝前、骨盆扭转的反向跑（backpedal 式），不是 180° 整体掉头；`Run_Turn_L_090_Lfoot` 与 `Stand_Turn_090_L` 才是身体整体转向（root yaw -90°）。

### 6.2 需要后续 PIE 处理的差异/缺口（如实记录）

1. **既有 LookAtPOI 待机与 Relaxed Stand Idle 不是逐姿态相同**：官方 `LookAtPOI/LookAtPOI_test_relaxed_idle_loop` f0 对 `Idle/M_Relaxed_Stand_Idle_Loop` f0（同 93 骨 UEFN 骨架、in-place）为 max 25.084cm / avg 5.544cm / 骨盆 0.906cm，最大旋转差 90°、平均 12.804°；位置最大差落在 LookAt 辅助骨 `poi`（参考平移约 (0,150,152)cm），该骨局部旋转差 90°。要让上述 Relaxed Start/Stop/Jump/StandTurn/Crouch 过渡 0.00cm 无缝，直接使用本批 `MSR_M_Relaxed_Stand_Idle_Loop` 作锚点，或短融合进出既有 LookAtPOI 待机。
2. **LookAtPOI 行走/蹲行 vs 官方 Walk/Crouch Loop**：骨盆/根运动完全一致（0.000cm），但全 93 骨局部位置 max 36.034cm（行走）/77.014cm（蹲行）、avg 0.387/0.864cm，最大旋转差均为 90°（集中在 LookAt 辅助骨 `poi`，平均旋转差 0.968°/2.522°）。故本批官方 Walk/Crouch Loop 不是现有 LookAtPOI 成品的逐姿态复制，而是更干净、带真实接触/相位曲线且无 LookAt 覆盖的同运动官方版本。
3. **高/低蹲姿高度差**：官方 Crouch Loop 骨盆均高 68.38cm，深蹲静止 43.44cm，差 24.94cm。`Crouch_Stop_F_Lfoot` 可作桥梁（首帧对 Crouch Loop f22 max 5.48/avg 1.93cm，末帧对深蹲 max 0.101cm），但不能直接与深蹲待机零融合；或后续扩充低蹲行走候选（本轮未发现官方干净低位蹲行循环）。
4. **Jump/Fall 衔接**：现有 `MT_M_Relaxed_Jump_Loop_Fall` 与 `Jump_Start` 末帧最佳差 max 33.40/avg 18.21cm（骨盆 18.17cm）；与 `Jump_Land` 接地点最佳差 max 24.88/avg 16.06cm（骨盆 11.41cm）。三者不是同相位，必须做短交叉淡化/选择切换时机；本批 JumpStart 与 LandCore 的 start/end 对 Relaxed Stand Idle 精确 0.00cm，且 LandCore 从官方接地帧 f15 开始，避免 0.5s 悬空预落段。
5. **长尾过渡**：`Run_Stop_F_Lfoot` f44 后 XY 速度已 <1cm/s、f50 起 root 位置完全归零，之后仍缓冲摆动到 f115 才与 idle 精确一致；`Walk_Stop_F_Lfoot` f53 后 root 残余位移 <0.05cm、f59 完全归零，f111 才精确回 idle；`Stand_to_Crouch/Crouch_to_Stand` 官方全片 2.5s 含静止稳定尾；`Crouch_Stop` f65 后位移已 <0.09cm、f66 root 归零，f150 才回到深蹲 idle 0.101cm。工具只交付官方真实帧（JumpLand 仅裁掉明确不可用的接触前 0.5s），**未合成混合或篡改关键帧**；后续可在 ABP 中用交叉淡化提前退出或再授权裁剪。
6. **无专门 Skid/Brake 命名片段**：在 `Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations` 目录树的 2345 个 `.uasset` 文件名中未检出 Skid/Brake/HardStop；选 `M_Relaxed_Run_Stop_F_Lfoot` 作为最贴近急停的真实减速/停步片段。
7. **现有运行时限制**：`Source/ThreeBody/ThreeBodyHeroGait.inl` 的 `PickSequence` 拒绝 `HasRootMotion()` 的片段（用于 crouch_idle/crouch_walk/jump_start/land overlay）。本批 8 条 rootless 可被同规则接受；8 条 preserve_root 需要后续新的运动/状态机接入或单独原地策略，不能直接塞入现有 rootless 角色路径。Pivot/Turn 的 root yaw 与位移必须保留 root motion 才完整。
8. **与原运行时角色名的集成**：`ThreeBodyHeroGait.inl` 已写死 `MT_M_Relaxed_Jump_F_Start_Stand_Lfoot` 与 `MT_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot` 两个候选对象路径（当前 Content 不存在）。本批输出默认在隔离目录 `MSR_*`；提供显式 `promote` 模式用官方 `duplicate_asset` 复制到这两个路径（拒绝覆盖已存在目标），**无需修改 C++/Config**，仅让现有可选 Jump/Land overlay 在用户启用对应 `runtime_tuning` 后可找到候选。其余角色映射/状态机接入留待后续。

## 7. 安全路径与工具设计

### 7.1 离线（本阶段已执行）

- 纯 Python 只读 `.uasset` 字节解析（`msr_uasset.py`），无第三方库、无 UE 调用、无原包写入。
- `build_bundles.py` 提取 16 条官方选片为 JSON：
  - 93 骨完整 local keys（源全帧；positions 6 位、rotations 8 位并归一化、scale 6 位），约 0.6–2.6 MB/条；
  - 曲线保留源键与实际输出线性键（含三次/阶跃重采样说明）；
  - 生成 `output_pose_checks` 期望原地世界坐标（用于 UE 重建源后核验）；
  - 记录源包 SHA-256、依赖审计（16 条均含 PoseSearch 引用、4 条含 PSD 引用；均标记 `raw_loaded_by_resident_tool=false`、`source_bytes_modified=false`，仅记录、不加载）。
- `verify_bundles.py` 独立回读 bundle 与直接解析源包比对，全部通过。
- 工具语法/Mock 干跑：`offline_mock_test.py` 使用内存 mock 跑通 14 个场景：preflight（16 计划）、apply（16 条创建 + 8 批 retarget(2+2+…)+后处理+清理）、promote（2 条）、清理回滚、碰撞拒绝、`MSR_FULL_JUMPLAND=1`、`MSR_POLICY_OVERRIDE=preserve_root`、根路径守卫与不加载脏原包检查。**Mock 只验证 Python 控制流与真实 bundle 数据装载，不代表真实 UE。** mock 临时报告目录已清理，摘要保留在 `Reports/tools_offline_verification.json`。

### 7.2 后续常驻 UE 工具（已准备，未执行）

`Tools/ue_rebuild_retarget.py` 的公开 API 路径：

1. **preflight**：检查官方 API/枚举/retargeter 就绪、bundle sha 与 manifest sha、目标路径冲突；只在 Stage/Reports 写报告，不创建资产。
2. **apply**：
   - 对每条 bundle：`AnimSequenceFactory(target_skeleton=SK_UEFN_Mannequin, preview_skeletal_mesh=SKM_UEFN_Mannequin)` + `AssetTools.create_asset(name, source_root, AnimSequence, factory)` 创建**全新 clean UEFN AnimSequence**（不加载原脏包）；
   - `seq.controller`（标准 `AnimationDataController`）：`open_bracket` → `set_frame_rate(30/1)` → `set_number_of_frames(out_frames)` → 对 93 骨 `add_bone_curve(name)` + `set_bone_track_keys(pos, rot, scale)` → `close_bracket`；`AnimationLibrary.add_curve` + `add_float_curve_keys` 写入曲线；按源标志设置 root motion；保存并重载校验（帧数、长度、曲线名/键数、姿态检查点≤0.5cm）；
   - `IKRetargetBatchOperation.run_batch_retarget_with_results`，每批 ≤2 条，输入为已保存的 clean source `AssetData`，目标 `RTG_UEFN_to_Manny`（只读加载并先 `validate_retargeter`），`target_path=/Game/Guard/MotionSourceReview/Anims`、`prefix=MSR_`、不包含引用、不覆盖；异常自动单条重试；
   - 输出后处理：移除通知轨；`remove_root_zero_lock` 策略再 `remove_bone_animation("root", False, True)` + `set_root_motion_enabled(False)` + `set_is_root_motion_lock_forced(True)` + `RootMotionRootLock.ZERO`；`preserve_root` 策略保留 root 轨并设 enable=true/force=true/RefPose；保存重载；
   - 逐输出校验：帧数/长度、root 锁标志、无通知、曲线集合、root 骨轨道是否存在、COMPRESSED/RAW 姿态采样、preserve_root 的 root 净位移方向/幅值比（0.9–1.2，允许 UEFN→Manny 比例缩放）与 root yaw 改变；
   - 校验通过后 `EditorAssetLibrary.delete_asset` 清理该条 clean source；写逐条报告与总结、账本；
   - 全部新资产只写 `/Game/Guard/MotionSourceReview/_Src` 与 `/Anims`（脚本硬性校验 `MSR_SOURCE_ROOT`/`MSR_OUTPUT_ROOT` 必须在 `/Game/Guard/MotionSourceReview/` 下），既有 live 资产不动；显式禁止 `_load_asset` 加载 `/Game/Characters/UEFN_Mannequin/Animations/...`。
3. **promote**：显式把两条 Jump/Land 输出用 `EditorAssetLibrary.duplicate_asset` 复制到运行时已写死候选路径；复制前必须源存在、目标不存在，复制后校验 class/rootless 标志/无通知/曲线并保存，另写 promote 账本。
4. **cleanup**：只按账本 `owned=true` 且属于守卫目录或 promote 映射目标的资产逐条 `delete_asset`；默认取最新账本，可用 `MSR_LEDGER` 指定。

无 UCLASS/USTRUCT/反射改动、无模块级 UObject 静态缓存、无析构/跨 PIE 引用。

## 8. 未验收事项（必须由后续常驻 UE 验证）

本阶段绝不声称实机完成。以下均待用户在同一常驻 UE 内验收：

1. `AnimSequenceFactory` + `AssetTools.create_asset` 在常驻编辑器 Python 中创建空白 `AnimSequence`、`create_asset` 返回与 `factory.target_skeleton` 生效。
2. 新建标准 `AnimDataModel` 上 `controller.set_frame_rate / set_number_of_frames / add_bone_curve(93 含 2 虚拟骨) / set_bone_track_keys` 的真实执行、保存/压缩/重载；`output_pose_checks` 与 `get_float_keys` 键数是否一致。
3. 临时 clean source 保存后，`IKRetargetBatchOperation.run_batch_retarget_with_results` 是否正常读取新创建（非原 MotionSample 风格）的 `AnimSequence` 并保留曲线/root motion/长度；重定向后真实曲线集合是否与源曲线集合一致（如重定向器丢弃 `enable_warping/steeringtargettime/disable_additiveleans` 等会由脚本校验报错）。
4. `preserve_root` 输出的真实 root 位移比例（预期 Manny 相对 UEFN 约 1.03x，与既有输出一致）、root yaw 是否保持、`HasRootMotion()==true` 对运行时的影响；`remove_root_zero_lock` 输出 `HasRootMotion()==false`、root 轨确实移除。
5. JumpLand 裁剪（f15..115）与 JumpStart/FallLoop 姿态差（需短融合）；长尾过渡和既有 LookAtPOI 待机/行走/蹲行之间的融合；最终在 `SK_Guard`/`ABP_Guard`/GaitStudio 中 PIE 视觉、脚底滑移、穿模、布料与低配显存表现。
6. 既有运行时只读验证：`promote` 后两条 Jump/Land 路径存在且被 `PickSequence` 接受；`runtime_tuning.json` 中 jump/land overlay 默认状态不被本工具修改，需用户单独确认是否启用。
7. 低开销：一次只建/重定向 16 条，batch≤2，无大规模载入；实际 UE 内存/耗时与 DDC/压缩异步行为未测。
8. `get_animation_track_names` 在 `AnimationSequencerDataModel` 输出上的 root 检查若与预期不一致，脚本将报告错误；需按真实返回调整（不静默忽略）。
9. 执行环境安全检查（PIE=false、无脏包、同一常驻进程、按需清理上次遗留环境变量）依赖宿主操作，脚本本身不能强制探测 PIE；若在 PIE 运行中或带有旧 `MSR_ONLY`/`MSR_POLICY_OVERRIDE` 环境变量时执行，可能创建非预期资产（路径守卫仍在隔离目录范围内）。

## 9. 结论

- **原始关键帧可可靠取得**：通过官方 `.uasset` 的 5.9 `AnimationSequencerDataModel` FK 控制通道直接离线解码，已在 200 点 probe、23 条已测源片段、33 条已加载成品上验证到数值等价；不依赖加载脏原包，也不改原包。
- **已具备可重复的官方资产利用路径**：16 条真实官方动作的 JSON 关键帧包 + 只读验证工具 + 常驻 UE 官方 API 重建/重定向/校验/回滚工具 + mock 干跑；后续仅需用户在常驻 UE 中跑 preflight→apply（→按需 promote）并做 PIE/视觉验收。
- **临时派生正向跑偏差已实证**：F/-Alt 分别偏 -44.81°/+45.19°（骨盆）与 -35.33°/+45.08°（肩）；官方 `M_Relaxed_Run_Loop_F` 重建是正解。
- **仍缺/需打磨**：JumpStart/Land 与既有 FallLoop 姿态不连续需短融合；高/低位蹲需 CrouchStop 桥接或后续补低位蹲行；现有 LookAtPOI 片段与 Relaxed 锚点非逐姿态复制；Pivot_F_B 是 backpedal 式并非整体掉头（整体掉头用保留候选 Turn_L_180）；真实 UE 执行与 PIE 视觉均未验收。
