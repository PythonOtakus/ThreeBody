# StridePhase · 动捕循环步态相位 / 支撑期滑速 / UE5.9 原生 Sync Marker 资产层增强（离线阶段）

> **范围与状态**：仅在 `Stage/Animation/StridePhase/` 写入。**未启动/操作 UE、未使用 UE MCP、未编译/UBT/Live Coding、未进入 PIE、未修改现用 `Source/Content/Script/Config/Tools`、未触碰其它阶段/会话、未改系统、未读凭据、未上传、未付费、未执行 git 清理/提交。**
> 本阶段所有 UE 内资产变更、ABP/BlendSpace 构建、PIE 视觉/帧时/显存验证均**未执行**，由后续调度的常驻编辑器会话按本文第 8 节执行。本文所有“实测”均指对真实 MotionTransfer 报告、真实 UE5.9 引擎源码与真实 GaitStudio 选择清单的离线核对；`offline_verify` 与模拟 UE 演练不代表实机通过。

## 1. 结论摘要

1. **真实 20 条 IK 输出中可识别 7 条干净移动循环**：`LookAtPOI_test_walk_loop`、`LookAtPOI_test_crouch_loop`、`LookAtPOI_test_sprint_loop`、`M_Relaxed_Run_Loop_{FL,FR,BL,BR}`。其余 13 条为静止（idle/手势/受击/长椅/下落等）或非周期移动（滑铲/翻越/avoid 小步）。
2. **当前 7 条循环周期数全部为 4 拍（每拍一个完整 L+R 步态周期，8 次落地）**，L/R 落地相位交替良好（R 相对前一次 L 的间隔为周期 0.475–0.514）。因此**仅就现有 7 条循环两两混合而言，归一化时间同步不会产生 180° 反相**；但**片段起点相位不同**：LookAt walk/crouch/sprint 起点约在 L 落地后 0.02–0.04 周期，Run FL/FR 起点在 L 落地前约 0.03 周期（0.971），Run BL/BR 起点在 L 落地前约 0.19 周期（0.811）。这导致：
   - 默认归一化时间混合时，`walk ↔ Run BL/BR` 相位 RMS **81.3°**（起点相位差约 0.22 周期），`sprint ↔ Run FL/FR` **28.6°**，`walk ↔ Run FL/FR` **23.8°**；
   - 若后续新增片段周期数不同（例如 3 拍 vs 4 拍），归一化时间同步会让相位在整段内漂移一整圈，必然出现反相混合。
3. **UE5.9 原生 Sync Marker 方案有效**：给所有移动循环每只脚落地/支撑开始处加 `L_Foot` / `R_Foot` 交替标记（每条 8 个，共 7 条 56 个；静止/非周期片段不加）。UE5.9 `UBlendSpace::ValidateSampleData_Internal` 只要求“**有标记的样本**”两两循环模式匹配；纯 `[L,R]*N` 模式在**任意周期数 N/M** 下都能循环匹配（已按引擎 `FSyncPattern::DoesPatternMatch` 精确复刻并单测 4 拍 vs 3 拍、起点旋转），混合时 follower 按 leader 落地标记对齐。**推荐 GaitStudio 计划内全部 15 个片段对（其中 7 对为 grid 直接邻居）的相位 RMS 从 45.35° 降至 9.76°，平均最坏接触状态不一致比例从 0.48 降至 0.24**；`walk↔BL/BR` 从 81.28°→11.98°，`sprint↔FL/FR` 从 28.55°→11.57°，`walk↔FL/FR` 从 23.76°→3.93°。9 个 idle 样本保持无标记（引擎明确忽略无标记样本，且无标记 follower 走正常长度缩放）。
4. **比“只加标记”更值钱的步态/映射调整（已量化）**：
   - **修正 run 斜向/后向映射**：把 `run_fr/run_bl/run_br` 指向已存在的 `MT_M_Relaxed_Run_Loop_FR/BL/BR`，而不是回退到正向 sprint。当前映射 5 个 run 行里有 3 个用正向 sprint 播放 45°/135° 方向，按本地支撑脚速度 + 角色期望速度预测，其足尖残差高达 **346.9 / 849.0 / 857.3 cm/s**（方向误差 45°/135°）；修正后仅 **44.7 / 1.9 / 4.2 cm/s**。整个 BS 样本平均足尖残差 **353.91 → 199.88 cm/s**，方向错配样本 **9 → 6**（剩余 6 个是尚无干净资源的 walk 斜向与 sprint 斜向回退）。
   - **`run_f` 回退 sprint 的 RateScale 截断**：LookAtPOI sprint 自然速度 723.14 cm/s，在 run 行 435 cm/s 需要 0.6015×，但 GaitStudio 下限 0.75 截断为 0.75×。预测足尖支撑残差 54.3 cm/s（沿轨迹偏后），改成 0.6015× 为 44.5 cm/s，按支撑脚速匹配 0.668× 为 10.2 cm/s（但步频降到约 160 spm、步幅拉长到 ~163 cm/步）。**最佳解法是等待/纳入另一会话正在补充的正向慢跑循环**；本阶段分析器可用 `--extra-report-dir` + `--assign run_f=<clip>` 自动纳入并生成标记。
   - **`crouch_idle` 误用移动片段**：GaitStudio 资产映射把 `LookAtPOI_test_crouch_loop`（实测根速 232.44 cm/s、步频 129.7 spm、骨盆均高 69.42 cm 比站立 idle 低 20.97 cm）同时挂到 `crouch_idle` 与（应挂到）`crouch_walk`。若蹲伏静止时播放该片段会原地踏步/滑步；推荐映射 `crouch_walk → LookAtPOI_test_crouch_loop`，`crouch_idle` 置空直到干净静止蹲 idle 输出出现（分析器自动识别：根速≈0、骨盆比站立低 ≥8 cm、名称含 crouch）。
   - **Run 对角片段步频/滑速不对称**：同根速 387.39 cm/s，FL/FR 周期 0.725 s（165.5 spm，足尖支撑残差 39.9/40.9、踝 92–93 cm/s），BL/BR 周期 0.650 s（184.6 spm，足尖残差 14.0/18.5、踝 29.9–35.6 cm/s）。标记同步能对齐落地相位，但不能消除片段内支撑期本身的残余滑移与周期差异；如需进一步压低，可对 FL/FR 尝试支撑期匹配 RateScale≈1.24–1.25（435 行）或补充重采样副本，但会加快步频，须 PIE 目视确认。
5. **不需要写任何运行时姿态系统/源码补丁**：全部为资产层 UE 原生 API（`AnimationLibrary.add_animation_sync_marker`、`BlendSpaceScriptingLibrary.setup`），无 UCLASS/USTRUCT/持久布局改动、无静态状态/析构/跨 PIE 引用。工具支持原地加标记、副本加标记（不改源资产）、可选裁剪副本（实验性）与账本回退。

## 2. 输入资料与离线口径

| 输入 | 用途 |
|---|---|
| `Saved/MotionTransfer/Reports/mt_clean_v3_20261222/raw_motion_evidence.json` + 20 个 `<clip_id>.json` | 真实 20 条输出逐帧骨架（30 fps，root/pelvis/foot_l/foot_r/ball_l/ball_r）与曲线、前置根轨迹（`pre_root_samples`、`pre_root_motion`） |
| `docs/UE5/MOTION_TRANSFER_RESULT.md`、`docs/UE5/MOTION_TRANSFER_ASSETS.json` | 输出资产清单、骨架/曲线/根漂移验证事实、语义角色与 override 提示 |
| `docs/UE5/LOCOMOTION_BASELINE.md` | 改前运行时基准：慢跑支撑脚滑移 146–172 cm/s、冲刺 394 cm/s、蹲行 242 cm/s、蹲行视觉站立、帧率/显存环境（RX5600 4GB / 32GB） |
| `Stage/Animation/GaitStudio/Docs/GaitStudio.md`、`Tools/GaitStudio/{gait_plan,build_gait_assets}.py`、`Selection/gait_asset_map.json` | 当前 GaitStudio 平面：BS 轴/方向/速度锚点/采样角色/回退与 RateScale 夹紧 0.75–1.35、2D BlendSpace 构建方式、10 条额外源选片 |
| 本地 `E:/DevTools/UE_5.9/Engine/Source/**` | UE5.9 真实头文件与源码：Marker API、BlendSpace marker 校验、follower 相位映射、BlendSpaceScriptingLibrary、动画数据控制器 |

**离线步态口径**（实现见 `Tools/StridePhase/gait_metrics.py`，全部参数可在报告 `geometry_params` 查到）：
- **接地判定**：有源 `contact_l/contact_r` 曲线的 Run 循环以 `曲线 > 0.5` 为准；无接触曲线的 LookAtPOI walk/sprint/crouch 使用几何口径：`ball_*` 骨高度 ≤ 该足最低高度 + 4.0 cm **且** 足尖本地 XY 速度在根运动方向投影 ≤ −0.20 × 根均速（即确实向后支撑）。30 fps 逐帧线性插值落地时刻（精度约 ±1 帧 ≈ 0.033 s；几何法亚帧精度有限）。
- **周期/步频**：同脚相邻落地间隔（含循环首尾跨接）取均值；`cycles` 取每脚落地次数（要求左右相等、交替、圆弧周期与 `L/T` 一致）；步频 = `120 / period`（一个周期含左右两步）。
- **支撑期滑速**：对支撑区间内部帧（相邻帧也在支撑内）做中心差分求 `foot_*`（踝）与 `ball_*`（足尖）本地 XY 速度，分解为沿根方向后退速度 `back`、横向分量与自然回放残差 `|v_local + V_root|`（`V_root = root_speed × root_dir`）。**踝骨残差大于足尖**（脚跟抬起/脚踝滚动导致踝骨本身位移不等于触地点位移），因此同时给出两者，以足尖（更接近触地点）为主参考。
- **BlendSpace 样本残差预测**：以片段本地支撑期平均速度向量 `v_local` 按样本 `RateScale` 缩放，加上角色在 BS 坐标（方向 θ、锚点速度 U）下的期望速度 `U × (-sinθ, cosθ)`（与真实输出一致：0°=+Y、−45°=FL(+X,+Y)、+45°=FR(−X,+Y)、−135°=BL(+X,−Y)、+135°=BR(−X,−Y)），得到移动方向上的沿轨迹/横向世界残差。它能同时反映速度倍率错配与**方向回退错配**。
- **局限**：离线片段残差只反映“片段本地支撑运动 vs 角色匀速移动”的差异；不含引擎 RootMotion 提取、ControlRig FootIK、碰撞/坡地、加减速/转向过渡、观测采样误差。LocomotionQA 基线（15–18 Hz 采样）测得的运行时滑移还包含角色运动积分/动画切换因素，二者量级对照需 PIE 验证。Sprint LookAtPOI 支撑帧较少（中心差分每侧仅 2–4 帧），其支撑滑速为低置信参考值。

## 3. 真实 20 条输出实测结果

### 3.1 7 条移动循环（全部 4 拍 / 8 次落地 / 8 个候选标记）

| 输出片段 | 长度 s / 帧 | 根速=自然速 cm/s | 周期 s | 步频 spm | 周期步幅 / 半步 cm | R−L 间隔 s（周期比） | 起点相对 L 落地相位 | 标记数 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `LookAtPOI_test_walk_loop` | 4.100 / 123 | 170.45 | 1.025 | 117.07 | 174.71 / 87.36 | 0.513（0.501） | 0.035 | 8 |
| `LookAtPOI_test_crouch_loop` | 3.700 / 111 | 232.44 | 0.925 | 129.73 | 215.01 / 107.50 | 0.467（0.505） | 0.0225 | 8 |
| `LookAtPOI_test_sprint_loop` | 2.000 / 60 | 723.14 | 0.500 | 240.00 | 361.57 / 180.78 | 0.257（0.514） | 0.039 | 8 |
| `M_Relaxed_Run_Loop_FL` | 2.900 / 87 | 387.39 | 0.725 | 165.52 | 280.86 / 140.43 | 0.367（0.506） | 0.971 | 8 |
| `M_Relaxed_Run_Loop_FR` | 2.900 / 87 | 387.39 | 0.725 | 165.52 | 280.86 / 140.43 | 0.367（0.506） | 0.971 | 8 |
| `M_Relaxed_Run_Loop_BL` | 2.600 / 78 | 387.39 | 0.650 | 184.62 | 251.80 / 125.90 | 0.309（0.475） | 0.811 | 8 |
| `M_Relaxed_Run_Loop_BR` | 2.600 / 78 | 387.39 | 0.650 | 184.62 | 251.80 / 125.90 | 0.309（0.475） | 0.811 | 8 |

> 起点相位定义：以 L 落地为周期 0，片段 t=0 所在周期相位。FL/FR 起点在最接近 L 落地前 0.029 周期；BL/BR 在 L 落地前 0.189 周期；LookAt 三条起点在落地后 0.02–0.04 周期。

### 3.2 同一支撑期滑速（逐侧踝/足尖，自然回放 1×；残差=本地+根速）

| 片段 | 左踝 后速/残差 cm/s | 右踝 后速/残差 | 左足尖 后速/残差 | 右足尖 后速/残差 | 足尖后速/根速（L / R） |
|---|---:|---:|---:|---:|---:|
| LookAtPOI walk | 147.2 / 24.0 | 148.0 / 24.8 | 159.5 / 13.6 | 160.2 / 15.4 | 0.936 / 0.940 |
| LookAtPOI crouch | 171.9 / 61.8 | 180.9 / 55.0 | 198.4 / 34.8 | 207.8 / 26.9 | 0.853 / 0.894 |
| LookAtPOI sprint（低置信：内部支撑帧仅 2/4） | 634.9 / 95.4 | 556.5 / 176.2 | 703.0 / 40.7 | 624.7 / 108.0 | 0.972 / 0.864 |
| Run FL | 291.2 / 97.5 | 303.5 / 86.5 | 344.3 / 44.9 | 354.4 / 35.0 | 0.889 / 0.915 |
| Run FR | 293.4 / 95.5 | 297.7 / 90.6 | 344.7 / 43.8 | 350.6 / 38.0 | 0.890 / 0.905 |
| Run BL | 367.8 / 24.4 | 358.5 / 35.4 | 394.6 / 13.5 | 388.5 / 14.5 | 1.019 / 1.003 |
| Run BR | 367.5 / 30.2 | 358.0 / 40.9 | 393.9 / 14.0 | 386.1 / 22.9 | 1.017 / 0.997 |

- 左右脚在各自支撑期滑速差：walk 踝差 0.8、足尖差 0.7 cm/s；crouch 踝差 9.0、足尖差 9.4；FL 踝差 12.3、足尖差 10.1；BL 踝差 9.3、足尖差 6.1；BR 踝差 4.5、足尖差 8.9 cm/s；均无明显单侧漂移。
- **片段间差异大**：FL/FR 的足尖残差约为 BL/BR 的 2–3 倍，踝残差约 3 倍；脚踝残差普遍比足尖高 20–60 cm/s（滚动/抬跟所致），这是为什么单纯看 MotionTransfer 报告单一 `contact_slide_speed_avg`（踝骨、混合接触阈值）不足以定位真正触地点滑移。
- 接地占空比（主口径）：walk L/R 0.508/0.476，crouch 0.384/0.482，sprint 0.180/0.180，Run FL/FR 0.227/0.239，Run BL/BR 0.203/0.266。walk 为双支撑步行，Run/Sprint 为短支撑+腾空跑动，混合时接触占空比不同会保留部分“单脚支撑状态不一致”，这是步态固有时序差异，标记同步只能对齐落地相位、不能把 walk 支撑时长变成跑步支撑时长。

### 3.3 其余 13 条（不生成标记）

- **静止（8 条）**：`LookAtPOI_test_relaxed_idle_loop`、`M_Neutral_Stand_Idle_Break_v01`、3 个 LookAtPOI 手势、`M_interaction_bench_idle_loop`、`M_Relaxed_Jump_Loop_Fall`、`M_relaxed_ragdoll_shove_stand_F_A`（后两者根速 0，无周期步态；Fall 为空中循环）。根速≈0，标记会引入无意义同步点，全部不加。
- **非周期移动（5 条）**：`M_Neutral_avoid_idle_move_0_6m_F_Rfoot`（根速 21.88，L/R 落地 1/2 次不构成周期环）、`M_Relaxed_Traversal_Vault_1_0_stand_F_Lfoot`（300.52，单次翻越）、`M_Neutral_Slide_FootOut_Into_Lfoot`（471.4）、`M_Neutral_Slide_FootOut_Loop`（464.87，接触曲线全 0，非步态循环）、`M_Neutral_Slide_FootOut_Out_Idle_Stand`（38.74）。不纳入 Sync Marker（避免非周期模式破坏 BS 循环模式校验）。
- 循环接缝参考（报告 `loop_seam_cm`）：7 条循环骨盆首尾差 10.5–25.7 cm、脚首尾差 20.8–45.2 cm（片段首尾姿态并不强制闭合，属于拼接时的混合输入，非本轮标记改动范围；PIE 可观察硬切/循环混合观感）。

## 4. UE5.9 原生 Sync Marker / BlendSpace 同步方案与引擎依据

### 4.1 引擎源码事实（本地 `E:/DevTools/UE_5.9/Engine/Source`）

| 事实 | 位置 |
|---|---|
| `UAnimationBlueprintLibrary` 的 Python 脚本名是 `AnimationLibrary`（`UCLASS(..., meta=(ScriptName="AnimationLibrary"))`），提供 `AddAnimationSyncMarker(seq, FName MarkerName, float Time, FName NotifyTrackName)`、`GetAnimationSyncMarkers`、`RemoveAllAnimationSyncMarkers`、`GetAnimationNotifyTrackNames`、`AddAnimationNotifyTrack`；`AnimationBlueprintLibrary` 在常驻编辑器 Python 未暴露（MotionTransfer 阶段已实测） | `Editor/AnimationBlueprintLibrary/Public/AnimationBlueprintLibrary.h` |
| `AddAnimationSyncMarker` 要求 Notify Track 已存在且时间在 `[0, PlayLength]`；成功时追加到 `AuthoredSyncMarkers`、挂到对应 `AnimNotifyTracks[TrackIndex].SyncMarkers`，随后 `RefreshSyncMarkerDataFromAuthored()` 与 `RefreshCacheData()` | `Private/AnimationBlueprintLibrary.cpp` L491–532 |
| `RemoveAllAnimationNotifyTracks` 只清空并 `AnimNotifyTracks.SetNum(1)`，保留 1 条默认空轨道；当前 20 条输出 verify 报告 `notify_tracks=['1']`、`notify_events=[]` | `AnimationBlueprintLibrary.cpp` L1236–1260；`raw_motion_evidence.json` |
| `RefreshSyncMarkerDataFromAuthored()` 更新 `UniqueMarkerNames`/`MarkerDataUpdateCounter`，并遍历已加载的 `UBlendSpace` 调用 `RuntimeValidateMarkerData()` 重新校验 Pattern | `Runtime/Engine/Private/Animation/AnimSequence.cpp` L3344–3385 |
| `bAllowMarkerBasedSync` 默认 **true**，`bShouldMatchSyncPhases` 默认 **false**，`bLoop` 默认 true；`ValidateSampleData_Internal` 仅对 `AuthoredSyncMarkers.Num()>0` 的样本收集 MarkerName 序列，全部循环匹配时 `SampleIndexWithMarkers = 第一个有标记样本索引`，否则 `INDEX_NONE`（整个 BlendSpace 关闭 Marker Sync）；无标记样本（idle/fall）不参与 Pattern 校验 | `Classes/Animation/BlendSpace.h` L966–976；`Private/Animation/BlendSpace.cpp` L1901–2061 |
| `FSyncPattern::DoesPatternMatch` 对 MarkerName 序列做循环逐项匹配（模各自长度直到同时回到起点）：`[L,R]*N` 与 `[L,R]*M` 任意 N/M 均匹配，旋转起点（如 `[R,L]*4` vs `[L,R]*4`）也匹配；非纯周期（如 4L+3R）不匹配 | `Private/Animation/BlendSpaceUtilities.cpp` L14–53 |
| BlendSpace tick：`bCanDoMarkerSync = (SampleIndexWithMarkers != INDEX_NONE) && (Context.IsSingleAnimationContext() || (Instance.bCanUseMarkerSync && Context.CanUseMarkerPosition()))`；leader 取当前权重最高的有标记样本，按 `TickByMarkerAsLeader` 推进；follower 对 `AuthoredSyncMarkers.Num()>0` 执行 `TickByMarkerAsFollower`，把 leader 的“前后标记+区间内比例”映射到 follower 同名标记之间；无标记 follower 在后续循环按归一化时间×自身长度推进 | `BlendSpace.cpp` L402–500、L656–900、L930–990；`AnimSequence.cpp` L3634–3694、L4012–4156、L4278–4375 |
| 结论：只要 **所有有标记样本** 使用相同的循环交替 `L_Foot/R_Foot` 模式（无论周期数是否一致），BlendSpace 即启用 Marker Sync；idle/fall 保持无标记即可，不会拖垮校验 | 同上 + 本阶段离线模拟校验 |

### 4.2 标记放置与计划

- 标记名：`L_Foot`（左脚落地/支撑开始）与 `R_Foot`（右脚）。每条 4 拍循环 8 个标记，按时间严格排序；不把标记放在 `PlayLength` 端点重复（避免首尾重复事件）。寻轨策略：优先使用序列现有 Notify Track（真实 `MT_*` 为 `'1'`）；若为空才用官方 `add_animation_notify_track(seq, "Sync")` 新建。
- 完整 56 个时间点见 `Selection/stride_plan.json` → `marker_targets[].markers`，附录 A 给出可读表。
- 标记来源：LookAtPOI walk/crouch/sprint 来自足尖几何接地（ball 高度阈值 + 向后速度），Run 四条来自源 `contact_l/r` 曲线 >0.5 的上升沿线性插值。
- 标记目标为全部 7 条干净移动循环（含当前不在 BS 样本行内、但供 GaitStudio 蹲伏 Montage/后续扩展使用的 `LookAtPOI_test_crouch_loop`）；UE 应用时可用 `clip_ids` 只选 BS 实际引用的 6 条。

### 4.3 当前 / 推荐 BlendSpace 样本计划（`Reports/bs_*_plan.json`）

- 22 个样本（9 个 idle 方向点无标记 + 13 个移动样本有标记），`marker_validation.expected_sample_index_with_markers = 9`、`marker_sync_will_activate=true`（当前与推荐计划均是）。
- **当前 GaitStudio 映射**（只按现有 20 条输出解析，`gait_asset_map.json` 未改）选中的角色：`idle`、`walk_f`、`run_fl` 用干净片段；`run_fr/run_bl/run_br` 解析为空 → BS 样本通过 `fallback_role=run_f` 回退到正向 `LookAtPOI_test_sprint_loop`；`run_f` 回退 sprint；`sprint_fl/fr` 回退 sprint；`crouch_walk` 无可用（Tier B 未重定向），`crouch_idle` 误指移动的 LookAtPOI crouch。
- **推荐角色覆盖**（`Reports/gaitstudio_role_overrides_suggested.json`，仅交接建议，未改 Stage/Animation/GaitStudio）：

| 角色 | 当前解析 | 推荐覆盖 | 依据 |
|---|---|---|---|
| `run_fr` | 无（BS 回退 sprint） | `M_Relaxed_Run_Loop_FR`（已存在） | 方向匹配 + 387.39 cm/s |
| `run_bl` | 无（BS 回退 sprint） | `M_Relaxed_Run_Loop_BL`（已存在） | 同上 |
| `run_br` | 无（BS 回退 sprint） | `M_Relaxed_Run_Loop_BR`（已存在） | 同上 |
| `crouch_walk` | 无 | `LookAtPOI_test_crouch_loop`（干净前向蹲行 232.44 cm/s；有 Tier-B/额外干净蹲行输出时自动优先） | 实测根位移 +Y 232.44 cm/s、骨盆降 20.97 cm |
| `crouch_idle` | `LookAtPOI_test_crouch_loop`（移动！） | 置空，直到出现静止蹲 idle（自动检测） | 不能把 232 cm/s 行走片段当静止待机 |
| `run_f` | `LookAtPOI_test_sprint_loop`（0.75 截断） | 有正向慢跑输出时自动改用（`--assign run_f=<id>` 或 id 含 Run_Loop_F 且方向≈0°/速 250–620）；否则保留并标注速率截断风险 | 见 §5.2 |

- 推荐计划 13 个移动样本预测（RateScale 与方向对齐后，足尖/踝残差 cm/s；0.75 截断仅剩 `run_f` 1 个样本）：

| 行 | 方向° | 锚速 | 角色 | 实际片段 | RateScale | 方向误差° | 锚定步频 spm | 足尖残差（沿/横） | 踝残差 |
|---|---:|---:|---|---|---:|---:|---:|---:|---:|
| walk | −135 | 230 | walk_bl | LookAtPOI walk（回退） | 1.3494 | 135 | 158.0 | 412.5（+383.8/−151.2） | 397.2 |
| walk | −45 | 230 | walk_fl | LookAtPOI walk（回退） | 1.3494 | 45 | 158.0 | 172.8（+78.8/−153.8） | 167.9 |
| walk | 0 | 230 | walk_f | LookAtPOI walk | 1.3494 | 0 | 158.0 | 14.4（+14.3/−1.8） | 30.8 |
| walk | +45 | 230 | walk_fr | LookAtPOI walk（回退） | 1.3494 | 45 | 158.0 | 169.4（+76.2/+151.2） | 165.5 |
| walk | +135 | 230 | walk_br | LookAtPOI walk（回退） | 1.3494 | 135 | 158.0 | 411.1（+381.2/+153.8） | 396.2 |
| run | −135 | 435 | run_bl | Run BL | 1.1229 | 0 | 207.3 | 4.2（−3.8/−1.7） | 29.1 |
| run | −45 | 435 | run_fl | Run FL | 1.1229 | 0 | 185.9 | 43.0（+42.5/+6.0） | 101.4 |
| run | 0 | 435 | run_f | LookAtPOI sprint（回退，截断） | 0.7500 | 0 | 180.0 | 54.3（−53.1/−11.4） | 16.8 |
| run | +45 | 435 | run_fr | Run FR | 1.1229 | 0 | 185.9 | 44.7（+44.5/−4.0） | 103.3 |
| run | +135 | 435 | run_br | Run BR | 1.1229 | 0 | 207.3 | 1.9（−1.9/+0.1） | 30.6 |
| sprint | −45 | 810 | sprint_fl | LookAtPOI sprint（回退） | 1.1201 | 45 | 268.8 | 610.1（+306.6/−527.5） | 602.9 |
| sprint | 0 | 810 | sprint_f | LookAtPOI sprint | 1.1201 | 0 | 268.8 | 82.8（+81.0/−17.0） | 159.3 |
| sprint | +45 | 810 | sprint_fr | LookAtPOI sprint（回退） | 1.1201 | 45 | 268.8 | 577.3（+282.5/+503.4） | 553.7 |

- 当前计划对应全部 13 个非 idle 移动样本（5 walk + 5 run + 3 sprint）。当前与推荐计划对比（`Reports/analysis_summary.json`）：

| 指标 | 当前 GaitStudio 映射 | 推荐映射（同 20 条输出） |
|---|---:|---:|
| 方向错配（>10°）移动样本数 / 最大方向误差 | 9 / 135° | **6 / 135°**（仅余无干净源的 walk 斜向、sprint 斜向） |
| 平均方向误差 | 58.85° | 34.62° |
| 移动样本平均足尖残差 / 最大 | 353.91 / 857.26 cm/s | **199.88 / 610.13 cm/s** |
| 移动样本平均踝残差 / 最大 | 347.82 / 812.11 cm/s | 211.91 / 602.93 cm/s |
| RateScale 被截断样本数 | 4 | **1**（run_f 回退 sprint） |

### 4.4 标记同步对混合相位的定量收益（`Reports/pair_sync_metrics.json`）

方法：每对片段取 120 个归一化时间采样，比较①普通归一化时间同步；②按引擎 follower 语义把 leader 时间按前后同名标记比例映射到 follower 的标记同步。接触状态取主接地 flags。
- **推荐计划 15 个片段对总体**：相位 RMS 45.35° → **9.76°**；平均接触状态不一致（any foot）0.48 → **0.24**（leader 两个方向取最坏）。
- **关键邻居对**：

| 片段对（推荐计划 grid 邻居） | 归一化相位 RMS° | 标记同步相位 RMS° | 接触不一致（无标记→标记最坏） |
|---|---:|---:|---:|
| LookAtPOI walk ↔ LookAtPOI sprint | 10.21 | 8.46 | 0.683 → 0.650（步行双支撑 vs 冲刺短支撑固有差异） |
| LookAtPOI sprint ↔ Run FL / FR | 28.55 | **11.57** | 0.350 → **0.158** |
| LookAtPOI walk ↔ Run FL / FR | 23.76 | **3.93** | 0.517 → 0.533（支撑占空比差异抵消相位收益） |
| LookAtPOI walk ↔ Run BL / BR | 81.28 | **11.98** | 0.508 → 0.525 |

> 说明：标记同步保证**落地事件对齐**（每对片段起点相位差在标记处归零），但不同速度/步态片段的支撑占空比（walk≈0.5 vs sprint≈0.18）不同，过渡中接触状态不一致比例不会归零；要减少接触状态不一致需靠速度行/方向行平顺过渡（GaitStudio 已有 2D 权重插值）与 PIE 调参，不能靠标记本身。当前 GaitStudio 映射仅用到 3 对相邻片段（相位 RMS 20.84°→7.99°）；推荐映射引入 BL/BR 后标记收益显著放大（45.35°→9.76°）。

## 5. 比“只加标记”更值得做的步态调整

### 5.1 方向回退泄漏（高优先级，已量化）
当前 `run_fr/run_bl/run_br` 无可用候选，BS 用 `fallback_role=run_f` 把正向 sprint 放到 45°/135° 方向点；预测足尖残差 346.9 / 849.0 / 857.3 cm/s（当前计划最大 857.26）。直接把已有 `MT_M_Relaxed_Run_Loop_FR/BL/BR` 加进 `gait_asset_map.json` 候选首位即可消除（推荐计划中 44.7 / 1.9 / 4.2 cm/s）。walk 斜向（−45/+45/−135/+135）与 sprint 斜向（±45）当前仍只能回退正向片段（残差 169–610 cm/s），需后续提供干净斜向 Walk/Sprint 输出（GaitStudio 额外 10 条已暂存的 Tier-A 斜向片段在完成 MotionTransfer 重定向后，分析器会自动纳入）。**注意：这些回退会导致横向“滑步/月球步”，比缺少同步标记严重得多，应优先修正。**

### 5.2 `run_f` 回退 sprint 的 RateScale 截断
LookAtPOI sprint 自然 723.14 cm/s，run 行 435 cm/s 理论速率 0.6015 被 GaitStudio `rate_scale_clamp=[0.75,1.35]` 截断：
- 0.75×：步频 180 spm、足尖残差 54.3 cm/s（沿轨迹偏后），踝残差 16.8 cm/s（踝骨后速 582.6×0.75≈437 恰好接近 435，说明只测踝骨会掩盖足尖滑动）；
- 0.6015×：步频 144.4 spm、足尖残差 44.5 cm/s（沿轨迹偏前），踝残差 85.6 cm/s；
- 支撑期匹配 0.6684×：足尖残差降到 10.2 cm/s，但踝残差 47.9 cm/s（足尖/踝骨速度本身相差约 10%，无法同时归零），步频约 160.4 spm、周期步幅约 325.4 cm（步幅明显拉长）。
- **最佳**：使用另一会话即将补充的正向慢跑循环（自然速度接近 435，RateScale≈1）并通过 `--extra-report-dir`/`--assign run_f=<clip>` 自动纳入本计划；在它到位前，若必须保留 sprint 回退，建议将 run_f 单样本的 RateScale 下限单独放宽到 0.60–0.65 或把 run 速度锚点按实际自然速度重新标定，并在 PIE 目视确认步幅/弹跳观感。

### 5.3 蹲伏映射修正
- `crouch_idle` 不能用移动的 `LookAtPOI_test_crouch_loop`（232.44 cm/s、129.7 spm，站立不动时脚会原地迈步/滑步）。推荐计划已禁用该角色；当干净静止蹲 idle 输出进入报告语料时，分析器自动识别（根速≈0、名称含 crouch、骨盆均高 ≤ 站立 idle−8 cm）并覆盖 `crouch_idle`。
- `crouch_walk` 当前映射为空，推荐回退到 `LookAtPOI_test_crouch_loop`（骨盆均高 69.42 cm 比站立 90.39 低 20.97 cm，230 cm/s 锚点 RateScale≈0.99，预测足尖残差 28.7 cm/s）。有 Tier-B/额外干净蹲行输出并成功重定向后，分析器/推荐覆盖会自动优先它们。

### 5.4 Run 对角片段周期/滑速不对称
FL/FR 与 BL/BR 同为 387.39 cm/s 根速，但周期 0.725 vs 0.650 s、步频 165.5 vs 184.6 spm、足尖残差 39.9/40.9 vs 14.0/18.5 cm/s。可选进一步措施：
- 支撑期匹配 RateScale（在 435 行 FL/FR 约 1.245–1.251、BL/BR 约 1.113–1.118）：可令预测沿轨迹残差近零，但 FL/FR 步频升到约 206 spm、步幅缩短约 10%，可能改变观感；**本阶段不默认修改**，作为 PIE 对比选项。
- 用运动重采样/离线 TimeWarp 统一周期（属于 MotionTransfer/资产再加工，不是本轮 Sync Marker 范围），需保持 foot 接触曲线与根速度同步。

## 6. 交付工具与用法

### 6.1 文件清单（全部在 `Stage/Animation/StridePhase/`）

| 路径 | 作用 |
|---|---|
| `Tools/StridePhase/gait_metrics.py` | 纯 Python（不导入 unreal）：证据加载（支持额外报告目录/额外 evidence/自动扫描）、接地/落地检测、周期步频、支撑滑速、标记计划、Trim 窗口、BlendSpace 样本计划与残差预测、片段对相位/接触同步指标、`FSyncPattern::DoesPatternMatch` 精确复刻 |
| `Tools/StridePhase/stride_analyze.py` | 离线分析 CLI：生成 `Selection/stride_plan.json` 与 `Reports/*`；参数 `--extra-evidence`、`--extra-report-dir`、`--auto-scan-newer`、`--role-map`、`--assign`、`--trim-mode common_cycles --target-cycles N`、`--ignore-content-existence` |
| `Tools/StridePhase/ue_stride_sync.py` | **可导入常驻编辑器 UE5.9 Python**：`probe`（只读）、`apply(mode="markers_inplace"|"duplicate"|"trim_duplicate", clip_ids=..., dry_run=..., overwrite=..., rebind_blendspace=...)`、`verify(run_id=...)`、`rollback(run_id)`；账本/备份写 `Saved/StridePhase/`；副本资产仅写 `/Game/Guard/StridePhase/Anims/MT_*_SP` |
| `Tools/StridePhase/offline_mock_unreal.py` | 离线模拟 `unreal` 最小子集（仅自测/演练用，不运行 UE 动画求值） |
| `Tools/StridePhase/test_gait_metrics.py` | 11 项离线单测：引擎模式匹配语义、真实 20 条指标、当前/推荐 BS 计划、额外输出自动纳入（合成 3 拍正向慢跑 + 静止蹲 idle）、模拟 UE 原地加标记/副本+重绑/裁剪副本/verify/rollback |
| `Tools/StridePhase/verify_offline.py` | 综合离线校验（75 项）：真实数据不变量、UE5.9 头文件/源码关键 token 与语义、计划校验、受保护文件哈希、单元测试；输出 `Reports/offline_verify.json` |
| `Selection/stride_plan.json` | 可供 UE 脚本直接读取的完整计划（7 目标 56 标记、当前/推荐 BS 样本、标记校验、可选 trim 窗口、回退说明） |
| `Reports/clip_metrics.{json,csv}` | 20 条逐片段完整指标（接地区间、落地时刻、支撑滑速、周期/步频、标记、接缝、问题） |
| `Reports/analysis_summary.json`、`Reports/bs_{current,recommended}_plan.json`、`Reports/bs_*_samples.csv` | 汇总与 BS 样本明细 |
| `Reports/pair_sync_metrics.json` | 当前/推荐计划 15 对片段相位/接触指标及 grid 邻居证据 |
| `Reports/gait_adjustments.json`、`Reports/gaitstudio_role_overrides_suggested.json` | 步态调整证据与 GaitStudio 映射覆盖交接建议 |
| `Reports/offline_verify.json` | 75/75 PASS 离线校验报告（含引擎文件行号与单测输出） |
| `README.md`、`Docs/StridePhase.md` | 速览与完整手册（本文） |

### 6.2 离线命令（只写 `Stage/Animation/StridePhase/`）

```powershell
cd E:\Projects\ThreeBody

# 重新生成基准 20 条分析与计划（写 Stage/Animation/StridePhase/Reports 与 Selection/stride_plan.json）
python Stage\Animation\StridePhase\Tools\StridePhase\stride_analyze.py

# 自动纳入后续动捕会话的新输出（report 目录可重复；可用 --auto-scan-newer 扫描更新时间更晚的目录）
python Stage\Animation\StridePhase\Tools\StridePhase\stride_analyze.py `
  --extra-report-dir Saved\MotionTransfer\Reports\<新run_id> `
  --assign run_f=<正向慢跑clip_id> --assign crouch_idle=<静止蹲idle_clip_id> `
  --out-dir Stage\Animation\StridePhase\Reports\with_new_outputs `
  --plan-out Stage\Animation\StridePhase\Selection\stride_plan_with_new_outputs.json

# 可选生成“裁剪副本”窗口计划（默认不启用；只生成数据，不改任何资产）
python Stage\Animation\StridePhase\Tools\StridePhase\stride_analyze.py `
  --trim-mode common_cycles --target-cycles 2 `
  --out-dir Stage\Animation\StridePhase\Reports\trim_plan `
  --plan-out Stage\Animation\StridePhase\Selection\stride_plan_trim.json

# 离线自检与综合校验（不启动 UE）
python Stage\Animation\StridePhase\Tools\StridePhase\test_gait_metrics.py
python Stage\Animation\StridePhase\Tools\StridePhase\verify_offline.py
```

> 带 `--ignore-content-existence` 可在输出 `.uasset` 尚未拷入 `Content` 时先生成计划（例如接收方只拿到报告）；正式 UE 应用前需确认 `Content/Guard/MotionTransfer/Anims/MT_*` 存在。`--assign`/`--role-map` 优先级高于自动识别；`--extra-report-dir` 支持标准 MotionTransfer 报告目录（`raw_motion_evidence.json` 或 `<clip_id>.json` + `motion_summary.json` + `<clip_id>.verify.json`）。

### 6.3 常驻编辑器内执行（后续调度会话；本阶段未运行）

在已运行的唯一常驻 UE 编辑器 Python 执行器中**模块调用**（不要直接跑命令行；UE 内不会触发进程重启/编译）：

```python
import sys
sys.path.insert(0, r"E:/Projects/ThreeBody/Stage/Animation/StridePhase/Tools/StridePhase")
import ue_stride_sync as sp

# 0) 只读探测：API、7 条 MT_* 资产、当前曲线/根开关/已有标记、BS 状态
r = sp.run("probe")
print(r["ok"], r["errors"], r.get("blendspace"))

# 方案 A（最小改动、低显存）：对现有 MT_* 原地加 Sync Marker（只新增 marker 元数据）
r = sp.run("apply", mode="markers_inplace")          # 可加 clip_ids=[...] 只处理子集
print(r["ok"], r["run_id"], r["errors"])             # 记下 run_id
v = sp.run("verify", run_id=r["run_id"])
print(v["ok"], v["errors"], v.get("blendspace"))
# 回退（删除本次加的 markers，核对曲线/根开关恢复；不删除任何 MT_* 资产）：
# rb = sp.run("rollback", run_id="<上面的 run_id>")

# 方案 B（完全不改现有 MT_* 资产；需 GaitStudio BS 已存在时可同步重绑）：
# r = sp.run("apply", mode="duplicate", rebind_blendspace="/Game/Guard/GaitStudio/BS_GuardGaitStand")
#   副本位于 /Game/Guard/StridePhase/Anims/MT_*_SP；rebind 用 BlendSpaceScriptingLibrary.setup 按推荐计划重建 22 样本
# 回退：sp.run("rollback", run_id="<run_id>") → 先恢复 BS 指向原始 MT_*，再仅删除账本内 /Game/Guard/StridePhase/ 副本

# 方案 C（实验性，仅在需要把某条循环副本裁剪到更少周期时）：
# 需先用 stride_analyze.py --trim-mode common_cycles --target-cycles N 生成含 optional_trim_plan 的 plan
# r = sp.run("apply", mode="trim_duplicate",
#            plan_path=r"E:/.../stage/.../stride_plan_trim.json",
#            clip_ids=["LookAtPOI_test_walk_loop"], rebind_blendspace=None)
# 注意：裁剪走 AnimSequence.data_model_interface/controller 的 UAnimDataController，
# 真实 UE5.9 Python 绑定未在本阶段实机验证；任何一步失败会自动删除本轮副本并清除本轮 markers。
```

- `apply` 默认写账本 `Saved/StridePhase/Runs/<run_id>/ledger.json`、报告 `Saved/StridePhase/Reports/<run_id>/apply.json`、原地模式备份原始 `.uasset` 到 `Saved/StridePhase/Backups/<run_id>/`；重复执行同一 `markers_inplace` 对已匹配计划的目标幂等跳过（`already_applied_idempotent`），不重复添加。
- 若原地模式目标已有“不同内容”的 Sync Marker 且未传 `replace_existing_markers=True`，工具直接拒绝，避免误删其它系统标记；当前 20 条输出基线 markers 均为 0。
- `apply` 任一步失败会自动清理本轮已加的 markers/已建副本/已重绑的 BS（`cleanup` 字段记录），不留下半成品。
- `verify` 校验：标记数量/名字/时间回读一致（容差 0.002 s）、曲线集合未变、根运动关闭/强制 Zero lock、BS `sample_index_with_markers != -1`（若 BS 存在；仅当本轮为无重绑的副本模式时允许 `-1` 警告）、副本模式下原 MT_* 标记快照未变。
- 若 BS 尚未构建：先执行方案 A（给 MT_* 加标记）→ 由 GaitStudio 会话用其 `build_gait_assets.py apply` 构建 `BS_GuardGaitStand`（构建时 `BlendSpaceScriptingLibrary.setup` 会按含标记的样本校验 Pattern，`sample_index_with_markers` 应为 9）→ 再 `sp.run("verify")` 确认 BS `sample_index_with_markers != -1`。若 BS 已构建：方案 A 添加标记时引擎 `RefreshSyncMarkerDataFromAuthored` 会通知已加载 BlendSpace 重新校验（本阶段源码确认），`verify` 复读确认；或方案 B 一步完成副本标记 + BS 重绑。
- **不重开 UE**：全部为编辑器 Python 资产 API；无需 Live Coding/重启/新插件。

### 6.4 与后续动捕/MotionTransfer 接入者配合
- 新输出进入 `Saved/MotionTransfer/Reports/<run_id>/` 后，只需把该目录传给 `stride_analyze.py --extra-report-dir`（或 `motion_summary.json` + 逐片段 `<id>.json` 所在目录）；若输出包名/角色不在 GaitStudio 原映射名中，只需 `--assign role=clip_id`（如 `run_f=...`、`crouch_idle=...`），分析器会：
  1. 自动纳入新片段到 `marker_targets`（若为周期移动循环且左右交替）或 `unmarked_clips`（静止/非周期）；
  2. 自动生成其 Sync Marker 时间（曲线优先，缺失 `contact_l/r` 时用几何接地）；
  3. 更新推荐 BS 计划与 `blendspace_*_marker_validation`（验证与现有 4 拍片段及任意 N 拍新片段的循环模式兼容性）；
  4. 把推荐角色覆盖写入报告，供下次 UE `probe/apply` 只对新增目标补标记（已有的幂等跳过）。
- 对 GaitStudio 接入者：参考 `Reports/gaitstudio_role_overrides_suggested.json` 更新 `Stage/Animation/GaitStudio/Selection/gait_asset_map.json`（本阶段未改动该目录），把 run 斜向映射/蹲伏映射修正后再构建 BS；BS 样本顺序若保持 `walk/run/sprint` 行序，`SampleIndexWithMarkers` 仍为首个移动样本索引（通常 9），即便顺序变化，只要所有有标记样本模式兼容，`verify` 只要求 `>=0`。

## 7. 收益、风险与未验证项

### 收益
- **相位同步**：推荐计划移动片段对相位 RMS 45.35°→9.76°；`walk↔BL/BR` 81.28°→11.98°；`sprint↔FL/FR` 28.55°→11.57°；落地时刻严格对齐。
- **防止未来反相**：不同周期数片段（如 3 拍正向慢跑 vs 4 拍旧循环）只要同为交替 `L/R` 标记模式，混合时仍按落地相位同步，不会出现归一化时间整圈漂移；单测/合成测试已验证 3 拍与 4 拍模式匹配并自动纳入计划。
- **显存/性能友好**：`markers_inplace` 不新增资产/AnimInstance/材质/网格/插件，仅 56 个 FAnimSyncMarker 元数据；`duplicate` 仅增 7 个约 1 MB 的序列副本（合计约 7 MB 磁盘，运行时只加载 BS 引用到的副本，约与源单个序列相当）；RX5600 4GB 无额外显存压力。运行期仅 BlendSpace 内部按标记对齐，无自定义节点/ControlRig/后处理。
- **最小接入面**：不写 C++/UCLASS/持久结构/配置/ABP；支持原地/副本两种模式与账本回退；GaitStudio 构建脚本代码无需改动（原地模式；角色映射修正以交接建议 JSON 形式提供，由 GaitStudio 会话应用）。
- **附带高价值发现**：方向回退泄漏、run_f 速率截断、crouch_idle 误用移动片段，均有可执行修正与量化收益（平均预测足尖残差 353.9→199.9 cm/s）。

### 风险与缓解
| 风险 | 说明/缓解 |
|---|---|
| **未在真实 UE 执行** | 本阶段未运行 UE/PIE；`ue_stride_sync.py` 的 API 名称/签名/语义已对 UE5.9 头文件与源码核对、`offline_mock_unreal` 演练通过，但真实编辑器 Python 绑定细节（如 `get_animation_sync_markers` 返回形态、`AnimationLibrary` 方法暴露、资产保存）仍需下次会话先 `probe` 验证；`probe` 只读，不会改资产。 |
| **BlendSpace Marker Sync 未真正激活** | UE5.9 要求所有有标记样本 Pattern 循环匹配，否则 `SampleIndexWithMarkers=INDEX_NONE` 整体退回归一化时间同步；本阶段按计划精确校验（7 条全部 `[L,R]` 交替、idle 无标记、推荐/当前均匹配），但若 GaitStudio 后续修改 BS 采样集合/加入未按本计划加标记的新移动片段，会导致整个 BS marker sync 失效。缓解：新增片段一律走 `stride_analyze.py --extra-report-dir` 更新计划 → `apply` → `verify`；`verify` 报 `sample_index_with_markers == -1` 时立刻回退。 |
| **ABP Sync Group/上下文** | 引擎 `bCanDoMarkerSync` 还要求 `Context.IsSingleAnimationContext()` 或 `Instance.bCanUseMarkerSync && Context.CanUseMarkerPosition()`；若未来 ABP 把该 BlendSpace 放进不兼容 Sync Group，标记同步可能不生效。需 PIE/日志（`LogAnimMarkerSync`）确认 `bCanDoMarkerSync` 生效。 |
| **原地模式修改现有资产** | `markers_inplace` 会在现有 `MT_*` 上 save，uasset 字节变化（仅新增 marker；曲线/根开关逐项核对，备份保存在 `Saved/StridePhase/Backups/<run_id>/`）。回退为语义回退（删 marker + 核对曲线/根开关/轨道），不保证字节与备份完全相同；若需完全零修改原始资产，用 `duplicate` 模式。 |
| **Trim 副本未实机验证** | `trim_duplicate` 依赖 `AnimSequence` 暴露 `data_model_interface`/`controller` 及 `FBoneAnimationTrack` 键数组可切片；真实 UE Python 可能不暴露或键布局不固定（工具检查 `keys == frames+1`，不满足会拒绝并删除副本）。当前 7 条全是 4 拍，默认无需裁剪；标记同步已支持不同周期数，**不建议默认启用裁剪**，仅在额外片段周期不整/需固定周期数时作为可选实验。 |
| **标记不能解决源片段滑步/方向错配** | FL/FR 支撑足尖残差 ~40 cm/s、sprint ~74 cm/s（低置信）、walk/crouch ~14–31 cm/s 属片段自身；方向回退（walk/sprint 斜向）、run_f 0.75 截断、crouch_idle 误映射需要按 §5 调整映射/速率/补源。 |
| **混合接触占空比固有差异** | walk(≈0.5) 与 sprint(≈0.18) 混合时接触状态不一致 0.65，标记只对齐落地，不会消除支撑时长差异；冲刺/步行过渡需 PIE 目视与速度行平滑调参。 |
| **30 fps 采样/几何阈值误差** | LookAtPOI 片段无源 contact 曲线，标记由 ball 高度+后退速度推导，时间精度约 ±1 帧（sprint 周期 0.5 s 时约 ±6% 周期），支撑滑速为有限差分估计（sprint 仅 2–4 内部帧低置信）。标记在 PIE 中可按实际观感微调（改计划 JSON 中 marker times 重新 apply），或优先采用后续带 `contact_l/r` 曲线的干净重定向版本。 |
| **GaitStudio/其它会话冲突** | 本阶段不动 Stage/Animation/GaitStudio；后续合并时按 `gaitstudio_role_overrides_suggested.json` 人工/独立补丁修改其资产映射，避免与本阶段工具互相覆盖。 |

## 8. 后续常驻编辑器验证步骤（本阶段未执行，供调度会话）

1. **状态确认**：按既有流程确认常驻编辑器 PID/版本/无脏资产；不要重启或新开窗口。先跑 `sp.run("probe")`，确认 7 条 MT_* 存在、API 检查全过、`plan_semantics.ok=true`。
2. **应用标记（推荐先 A）**：`sp.run("apply", mode="markers_inplace")`；记录 `run_id`；`sp.run("verify", run_id=...)` 应 `ok=true`；如已有 `BS_GuardGaitStand`，确认其 `sample_index_with_markers != -1`（当前计划应为 9）且 `allow_marker_based_sync=true`。
3. **GaitStudio 接入（由 GaitStudio 会话按其流程）**：先应用推荐角色覆盖（或至少 run 斜向/蹲伏修正）并构建 `BS_GuardGaitStand`/`ABP_GuardGaitSource`；若采用 B 方案（副本+重绑）则在 BS 构建后 `apply(mode="duplicate", rebind_blendspace="/Game/Guard/GaitStudio/BS_GuardGaitStand")`；再 `sp.run("verify", run_id=...)`。
4. **PIE 验证**（Selected Viewport，按 `Stage/Animation/GaitStudio/Docs/GaitStudio.md` 与 `Tools/LocomotionQA`）：
   - LocomotionQA candidate 采集（如安装 GaitStudio QACompat）；重点看 `footSlideMeanCmS` 是否相对基线 146–172/394/242 cm/s 下降、步频/步长是否自洽、急转/加减速是否不再 Jog↔Walk 振荡。
   - 专项观察：原地转向/45° 斜向与 −90° 侧向混合时是否不再出现左右脚反相“交叉打滑”；walk↔run 过渡落地是否对齐；慢跑–冲刺 `run_f` 速率观感；蹲伏 idle/walk 映射修正后的姿态与脚步；衣摆穿模/逆光另属其它阶段。
   - 查看日志 `LogAnimMarkerSync` 是否无 `bCanDoMarkerSync == false` 回退（若启用详细日志）；确认 RX5600 4GB 帧时/显存无回退。
5. **按需回退**：`sp.run("rollback", run_id="<run_id>")`；验证 markers 清空、曲线/根开关恢复、副本删除、BS 恢复引用原始 MT_*。
6. **后续新输出**：另一会话产出正向慢跑/蹲 idle 等后，重跑 `stride_analyze.py --extra-report-dir ... --assign ...`，把新计划交给 `probe/apply/verify`，即可自动纳入新标记与角色。

## 9. 离线校验结果（`Reports/offline_verify.json`）

- **75/75 PASS**：引擎头文件/源码 token 与语义 55 项、真实数据不变量 6 项、计划/同步收益 6 项、受保护哈希与范围 7 项、单元测试 1 项（内含 11 个测试全部通过）。
- 受保护文件（Stage/Animation/GaitStudio `Baseline/baseline_hashes.json` 的 16 项 + `raw_motion_evidence.json` + `gait_asset_map.json`）逐字节哈希一致；`Saved/StridePhase` 不存在；未生成/改动任何 `Content`、`Source`、`Config`、`Tools` 或其它 Stage 文件。
- 模拟 UE 演练（`offline_mock_unreal.py`，非真实 UE）：原地加标记 7 目标 → verify (`sample_index_with_markers=9`) → 幂等重跑 → rollback 清空且曲线/根开关/资产保留；副本+重绑 7 副本 → verify → rollback 删副本且 BS 恢复引用原始 MT_*；裁剪副本 `trim_duplicate` 把 walk 2 拍副本（4 标记、曲线重写）→ verify → rollback 删除副本，原源序列 4.1 s/0 标记不变。

## 附录 A：7 条循环的 Sync Marker 时间（秒；完整 JSON 见 `Selection/stride_plan.json`）

| 片段 | 标记序列（`R@` / `L@`） |
|---|---|
| `LookAtPOI_test_walk_loop` | R@0.4833, L@1.0034, R@1.5167, L@2.0167, R@2.5167, L@3.0028, R@3.5437, L@4.0833 |
| `LookAtPOI_test_crouch_loop` | R@0.4500, L@0.9167, R@1.3833, L@1.8167, R@2.2718, L@2.7500, R@3.2167, L@3.6833 |
| `LookAtPOI_test_sprint_loop` | R@0.2223, L@0.4757, R@0.7325, L@1.0051, R@1.2471, L@1.4716, R@1.7592, L@1.9694 |
| `M_Relaxed_Run_Loop_FL` | L@0.0455, R@0.3788, L@0.7545, R@1.1212, L@1.4455, R@1.8122, L@2.1878, R@2.5545 |
| `M_Relaxed_Run_Loop_FR` | L@0.0455, R@0.3788, L@0.7545, R@1.1212, L@1.4455, R@1.8122, L@2.1878, R@2.5545 |
| `M_Relaxed_Run_Loop_BL` | L@0.1122, R@0.4212, L@0.7788, R@1.0545, L@1.4545, R@1.7212, L@2.0455, R@2.3788 |
| `M_Relaxed_Run_Loop_BR` | L@0.1122, R@0.4212, L@0.7788, R@1.0545, L@1.4545, R@1.7212, L@2.0455, R@2.3788 |

> LookAt 三条起始标记为 `R`（因 t=0 落在 L 支撑中段，最近一次 L 落地在片段末尾附近），`M_Relaxed_Run_Loop_*` 起始标记为 `L`；引擎 `FSyncPattern::DoesPatternMatch` 按循环旋转匹配，二者兼容（`verify_offline` 已按真实序列校验）。
