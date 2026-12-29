# GaitStudio · 行旅者 GASP 真动捕原生运动驱动（Stage 候选，离线准备）

> **范围**：仅在 `Stage/Animation/GaitStudio/` 写入。**未启动/操作 UE、未使用 UE MCP、未编译/UBT/Live Coding、未进入 PIE、未修改现用 `Source/Content/Script/Config/Tools`、未触碰其它会话/常驻编辑器、未改系统、未读凭据、未上传、未付费、未执行 git 清理/提交。**
> 所有 UE 内加载、资产生成、ABP 编译、PIE 观感/帧时/显存与实机自然度结论均**未执行**，须由后续调度会话在唯一常驻编辑器中按本文第 5–7 节运行与验收。

## 1. 目标与解决路径

针对 `docs/UE5/LOCOMOTION_BASELINE.md` 实测的：慢跑支撑脚滑移 146–172 cm/s、冲刺 394 cm/s、蹲行 242 cm/s、起停骤切、90°/180° 转向先掉速再反复 Jog↔Walk 切换、蹲行视觉仍站立（胶囊 88→40 但骨盆仅比站立低 6.26 cm）、单节点原地序列硬切等问题，使用已取得的 Epic **Game Animation Sample 5.9**（UEFN Mannequin 真动捕）经 `Stage/Animation/MotionTransfer` 官方 IK 重定向到项目 **SK_Mannequin** 的 `MT_*` 产物，通过 **UE 原生生态**驱动：

```
AThreeBodyCharacter (移动/输入/蹲行胶囊/相机/GameMode 完全不变)
  └─ HeroNext_Source (隐藏, SKM_Quinn_Simple / 回退 SKM_Manny_Simple, skeleton SK_Mannequin)
       ├─ 优先: ABP_GuardGaitSource_C  (派生自现有 ABP_Unarmed, 官方 AddNodeAssetOverride 替换资产)
       │     ├─ 原生 StateMachine + native crossfades (ABP_Unarmed 原有)
       │     ├─ BS_GuardGaitStand 2D BlendSpace (Direction × Speed, 全部 GASP MT_* 样本, 逐样本 RateScale)
       │     ├─ Idle = GASP Stand Idle loop; FallLoop = GASP Fall loop
       │     ├─ Jump/Land = 保留 ABP_Unarmed 模板 0.87s 状态片段 (自动过渡规则依赖该时长；不硬套 2.83/3.83s 片段)
       │     ├─ DefaultSlot 原生动态 Montage: 蹲伏 idle ↔ crouch walk (循环, BlendIn/Out 0.24/0.28s, 滞回+去抖)
       │     ├─ 可选 Jump/Land GASP 单次 Montage 叠加 (仅当真实运动报告可推断安全时机才由构建脚本开启; 默认关闭)
       │     └─ 继承 CR_Mannequin_FootIK 原生 ControlRig 足部 IK
       └─ 回退: 原 6 槽 AnimationSingleNode (Content/Data/threebody-hero-next.json 不改, 与基线一致)
  └─ HeroNext_Body (SK_Guard) 继续由现有 ABP_Guard + RTG_Guard 从 Source 姿态重定向
  └─ HeroNext_Head leader pose / Groom / 材质 / 布料 / 灯光 / 输入 / 胶囊 / 移动全部不变
```

- **不写姿态节点、不做手工姿态采样/混合**：运行时不碰 `FCompactPose/FBlendedCurve/FAnimationPoseData/CopyPoseLocal`，不写组件空间姿态，不新增 UCLASS/USTRUCT/UPROPERTY/UFUNCTION、无头文件/持久结构布局改动、无静态缓存/析构。
- **依赖全部为现有/已加载生态**：`AnimGraph/AnimGraphRuntime`、`BlendSpace`、`AnimMontage`、`ControlRig`、`IKRig`、编辑器 Python；**不启用 PoseSearch 插件、不新增插件、不拷全量 GASP（不拷音频/Foley/PoseSearch/PSD/关卡/示例 ABP）**。
- **低开销**：新增持久资产仅 2 个（一个 BlendSpace、一个派生 AnimBP；均复用现有 `ABP_Unarmed`/`SK_Mannequin` 骨架/ControlRig）；运行时新增只有 1 个 AnimInstance（原隐藏单节点实例的替代）+ 最多 4 个极小的瞬态动态 Montage（由 `GCObjects` 持有）；无额外网格/材质/RT/灯光；4GB RX5600 适用性与帧时需 PIE 实测。
- **角色面向移动方向的现状**：保持 `bOrientRotationToMovement=true`、`RotationRate=620°/s` 与所有速度/输入不变；`ABP_Unarmed` 原生 `Direction = CalculateDirection(Velocity, ActorRotation)` 驱动 BlendSpace 的 X 轴，角色转身滞后期间速度相对朝向落在 ±45°/±135°/180°，由真实 FL/FR/BL/BR/B 样本按权重连续混合（不是原地 Turn 序列硬切）。全部 GASP Turn/Pivot 片段已在 MotionTransfer 去根轨道，故不直接用作转身片段。

## 2. 真实数据依据（离线核对）

| 事实 | 真实来源 |
|---|---|
| 主基线 `ThreeBodyHeroGuardPass.inl` sha256 `f7ce359a…` 与 `Stage/Animation/MotionAudit/Baseline` 完全一致 | `Baseline/baseline_hashes.json` |
| `ABP_Unarmed`：skeleton `SK_Mannequin`；导入 `BS_Idle_Walk_Run, MM_Idle, MM_Jump, MM_Fall_Loop, MM_Land, CR_Mannequin_FootIK`；1 × BlendSpacePlayer、4 × SequencePlayer、`DefaultSlot`、ControlRig、2 层状态机/6 State/8 Transition；Jump→Fall、Land→Locomotion 为自动过渡规则 | `uasset_motion` 离线解析 `Content/Guard/.../ABP_Unarmed.uasset` |
| `BS_Idle_Walk_Run`：`Direction[-180,180] × Speed[0,600]`（2D，27 样本） | 离线解析真实资产 |
| `ABP_Guard`：`ParentSkeletalMeshComponent` + `RTG_Guard` 重定向到 `SKEL_Guard` | 离线解析真实资产 |
| MotionTransfer 选片：42 条（22 pilot + 20 expansion）输出 `/Game/Guard/MotionTransfer/Anims/MT_<source>`，root 轨道移除、root motion 关闭、强制 ZERO root lock、通知轨道清理 | `Stage/Animation/MotionTransfer/Selection/manifest.json`、`Docs/RETARGET_PIPELINE.md` |
| Tier A（无 PoseSearch 导入，Foley 存根可覆盖）：Idle/Walk/Run/Sprint/Crouch/Fall 均有真实回退；但 pilot **缺少前向蹲行 F**（只有斜向 `M_Neutral_Crouch_Loop_FL`），也缺少 Run/Sprint 的右前/后斜向 | 对 GASP 只读缓存 2345 包按 `/Script/PoseSearch` 真实扫描 |
| **扩展 10 条**（见 `Selection/gait_extra_selection.json`）：6 条 Tier A（Walk/Run BL/BR/FR、Sprint FR）+ 4 条 Tier B（Crouch Loop F Neutral/Relaxed、Run F Neutral、Sprint F Neutral） | `StagedContent/` 逐字节拷贝自只读缓存并校验 sha256；配套 `Selection/gait_extra_manifest.json` 结构经 MotionTransfer 真实离线函数校验 |
| 真实基线 LocomotionQA：93/93；慢跑滑移 146–172、冲刺 394、蹲行 242 cm/s；turn_90/turn_180 动画键振荡 6 次；蹲行骨盆仅比站立低 **6.255 cm**（视觉未蹲）；基线 `animAssetOrder` 为单节点 6 资产 | `Saved/LocomotionQA/baseline_20261222_135410/`（由 `gait_analyze.py` 重读） |
| 当前现用 `Content/Data/threebody-hero-next.json` 已被 SkirtAudit 更新为 `disable_cloth:false`（sha256 `1962cb…`）；本包**不修改**它，也不改变 C++ 布料/材质/灯光逻辑 | `Baseline/baseline_hashes.json` + 离线校验 |

> 注：扩展中的 Tier B 片段（含前向蹲行 `M_Neutral_Crouch_Loop_F`）依赖 `/Script/PoseSearch` 导入；常驻编辑器未加载该插件，`ue_ik_retarget.run_apply` 会做加载预检门，失败自动跳过。若 Tier B 前向蹲行加载失败，运行时按优先级回退 pilot Tier A 斜向蹲行 loop `MT_M_Neutral_Crouch_Loop_FL`（真实可加载，但前向步态是斜向资源，属已知质量折衷，需实机确认是否可接受）。

## 3. 资产与角色映射（真实输出包名）

资产映射唯一数据源：`Selection/gait_asset_map.json`（由 `prepare_stage.py` 从真实 MotionTransfer manifest + 扩展清单生成）。运行时不靠猜名字：

- BlendSpace `/Game/Guard/GaitStudio/BS_GuardGaitStand`（2D，轴顺序与原 `BS_Idle_Walk_Run` 一致）：`Direction[-180,180]`（45° 网格），`Speed[0,900]`（anchor 0 / 230 / 435 / 810 cm/s）。
  - Idle 行：`MT_M_Relaxed_Stand_Idle_Loop`（Tier B 优先）→ `MT_LookAtPOI_test_relaxed_idle_loop`（Tier A 保证）在 9 个方向点。
  - Walk 230 行：F=`MT_M_Relaxed_Walk_Loop_F`→`MT_LookAtPOI_test_walk_loop`；FL/FR 来自 pilot Tier A；BL/BR 来自扩展 Tier A；B（±180，可选）来自 expansion `MT_M_Neutral_Walk_Loop_B`。
  - Run 435 行：F=`MT_M_Relaxed_Run_Loop_F`→扩展 `MT_M_Neutral_Run_Loop_F`→`MT_LookAtPOI_test_sprint_loop`（Tier A 保证）→`MT_M_Relaxed_Run_Loop_FL`；FL=pilot；FR/BL/BR=扩展 Tier A；B（可选）=expansion。
  - Sprint 810 行：F=`MT_M_Relaxed_Sprint_Loop_F`（expansion）→扩展 `MT_M_Neutral_Sprint_Loop_F`→`MT_LookAtPOI_test_sprint_loop`（Tier A 保证）→`MT_M_Neutral_Sprint_Loop_FL`；FL=pilot Tier A；FR=扩展 Tier A。**无后向 Sprint 样本**（GASP 本身无 Sprint 后向 loop），180° 折返时由中央 BlendSpace 权重平滑混合，不硬切。
  - 逐步方向样本缺失时：斜向点回退到该速度的 F（`fallback_role`）；可选 B 样本缺省时直接跳过，不用错误方向的片段伪装。
  - **自然频率/速率**：每个样本 `RateScale = clamp(anchor_speed / natural_speed, 0.75, 1.35)`。`natural_speed` 由构建脚本从 MotionTransfer 真实运动报告读取（`movedata_speed.avg` 优先，其次 `pre_root_motion.avg_speed_cm_s`，再次接触脚滑移均值），无报告时用保守默认（walk 175 / run 430 / sprint 650 / crouch 185 cm/s）。**冲刺永不无限提速（最高 1.35×）**。
- ABP 覆盖（`ABP_GuardSource` 派生自 `/Game/Guard/.../ABP_Unarmed_C`）：
  - `BS_Idle_Walk_Run` → `BS_GuardGaitStand`
  - `MM_Idle` → 选中的 GASP Stand Idle（同上优先级）
  - `MM_Fall_Loop` → `MT_M_Relaxed_Jump_Loop_Fall`（Tier A，3.33s 循环）
  - `MM_Jump` / `MM_Land` **不替换**：它们的自动过渡在 0.87s 片段结束/落地条件触发；GASP Jump Start 2.83s、Land 3.83s 直接替换会破坏状态时序。可选 GASP Jump/Land 叠加改为 `DefaultSlot` 原生单次动态 Montage，仅在真实运动报告可算出安全 hold 时由构建脚本开启（`runtime_tuning.json`，默认关闭；失败退回 ABP 原生起跳/落地）。
- 蹲伏：`HeroNext_Source` 的 `DefaultSlot` 原生动态 Montage：
  - crouch idle：`MT_LookAtPOI_test_crouch_loop`（Tier A，3.7s）
  - crouch walk：`MT_M_Neutral_Crouch_Loop_F` → `MT_M_Relaxed_Crouch_Loop_F`（扩展 Tier B）→ `MT_M_Neutral_Crouch_Loop_FL`（pilot Tier A 回退）
  - 进入蹲伏立即用原生 BlendIn 0.24s 覆盖；蹲伏中按滞回（≥85 cm/s 走，≤55 cm/s 回待机）+ 0.12s 去抖切换 idle/walk，BlendOut 0.28s，减少重复切换；`Montage_SetPlayRate = clamp(speed / natural_crouch_speed, 0.65, 1.35)` 匹配 230 cm/s 步速；起身/离地 `Montage_Stop(0.28s)` 原生淡回基座 ABP。
  - 胶囊半高 88→40（原 `ACharacter/Crouch` 逻辑）、移动速度、输入、相机完全不变；`VisualRoot` 仍用 `-HalfH` 贴地。

## 4. 文件清单（全部在 `Stage/Animation/GaitStudio/`）

| 路径 | 作用 |
|---|---|
| `Candidate/Source/ThreeBody/ThreeBodyHeroGuardPass.inl` | 候选主 inl（相对基线仅 11 处锚点 hook，+54/-3 行；保留原 legacy 路径） |
| `Candidate/Source/ThreeBody/ThreeBodyHeroGait.inl` | 新增非反射 include 文件（运行时 ABP 驱动/蒙太奇/回退/日志/tuning） |
| `Patches/01_ThreeBodyHeroGuardPass.inl.patch` / `02_ThreeBodyHeroGait.inl.patch` / `GaitStudio_combined.patch` | 标准 unified diff，可 `git apply --check` 预检 |
| `Tools/GaitStudio/prepare_stage.py` | 只读缓存 → 扩展选片暂存、扩展 manifest、asset map |
| `Tools/GaitStudio/make_candidate.py` / `make_qa_compat.py` | 从基线锚点生成候选 inl/补丁、可选 QACompat 候选（可逐字节复现） |
| `Tools/GaitStudio/gait_plan.py` | 纯逻辑：BlendSpace 采样/回退/速率、运动报告解析、跳落叠加时机推断 |
| `Tools/GaitStudio/build_gait_assets.py` | **常驻编辑器内** Python：probe/apply/rollback 生成 `BS_GuardGaitStand` + `ABP_GuardGaitSource`，写 `Saved/GaitStudio/runtime_tuning.json` |
| `Tools/GaitStudio/install_gaitstudio.py` | 离线主安装器（默认干跑；备份/冲突拒绝/账本/回退；可 `--with-docs --with-tools`） |
| `Tools/GaitStudio/install_extra_sources.py` | 10 条扩展源片段 add-only 安装/回退（给 MotionTransfer 后续 apply 用） |
| `Tools/GaitStudio/gait_analyze.py` | 离线补充分析（读 LocomotionQA 真实产物 + `HERO_GAIT` 日志，量化蹲伏姿态/滑移/转向/跳落对比） |
| `Tools/GaitStudio/test_gait_plan.py` / `verify_gaitstudio.py` | 纯逻辑自测（真实清单+标注合成夹具）与综合离线校验器 |
| `QACompat/Tools/LocomotionQA/{locomotion_qa.py,qa_analysis.py}` + `QACompat/Patches/*.patch` | **可选** LocomotionQA ABP 兼容候选（Stage 内暂存；默认不安装）：修复 `_READY_PROBE`/快照在非 SingleNode AnimInstance 上取不到 `get_animation_asset()` 导致 `wait_ready` 超时的问题，并把两项旧单节点资产名检查改为 ABP-aware（保留 legacy 分支）；仅当调度会话安装 `--with-qa-compat` 时替换现用 Tools 并备份可回退 |
| `Selection/gait_asset_map.json` / `gait_extra_selection.json` / `gait_extra_manifest.json` | 真实角色→输出包映射、扩展清单（MotionTransfer `run_apply(manifest_path=...)` 兼容） |
| `StagedContent/**` | 10 条扩展源 `.uasset`（约 9.46 MiB，来自只读 GASP 5.9 缓存，逐字节哈希校验） |
| `Baseline/**` | 基线 inl 字节副本 + 受保护文件真实哈希 |
| `Reports/offline_verify.json` / `selection_report.json` / `gait_plan_self_test.json` / `baseline_analysis.json` / `candidate_report.json` | 离线真实校验输出 |
| `Docs/GaitStudio.md` / `README.md` | 本手册与速览 |

## 5. 合并/验证步骤（由调度会话执行；本阶段未执行任何 UE/git 操作）

### 5.1 先验离线校验（只读工程；写 Stage 报告）

**合并前**运行（它会核对现用受保护文件/基线哈希；安装后 live inl/Tools 按设计改变，届时再跑会报告控制文件变化，属预期）：

```powershell
cd E:\Projects\ThreeBody
python Stage\Animation\GaitStudio\Tools\GaitStudio\verify_gaitstudio.py
python Stage\Animation\GaitStudio\Tools\GaitStudio\test_gait_plan.py
```

### 5.2 安装源代码（默认干跑；备份到 `Stage/Animation/GaitStudio/Backups/<时间戳>/`）

```powershell
# 预演
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_gaitstudio.py --dry-run --with-docs --with-tools
# 正式安装：只替换/新增 Source/ThreeBody/ThreeBodyHeroGuardPass.inl、新增 ThreeBodyHeroGait.inl（+可选 docs/tools）
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_gaitstudio.py --apply --with-docs --with-tools

# 可选：同时安装 LocomotionQA ABP 兼容候选（会先备份现用两个文件，可用同一账本回退）
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_gaitstudio.py --dry-run --with-docs --with-tools --with-qa-compat
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_gaitstudio.py --apply --with-docs --with-tools --with-qa-compat
```
也可在确认无冲突后手动 `git apply --check Stage\Animation\GaitStudio\Patches\GaitStudio_combined.patch` 再 `git apply`（本阶段未执行）。

安装后由常驻会话 **Live Coding 编译一次**（不重启编辑器；本次未编译，若 Live Coding 不可用再按既有流程处理）。**注意**：合并源代码但尚未生成 GaitStudio 资产时，运行时自动走 legacy 原方案（日志 `HERO_GAIT_FALLBACK reason=assets_missing path=legacy`），不会白模/改变行为。

### 5.3 先确认 MotionTransfer 已有真实输出

由另一会话执行 `Stage/Animation/MotionTransfer/Docs/MERGE_RUNBOOK.md`：安装暂存源 → 常驻编辑器 `probe` → `run_apply(scope="pilot", target_mode="manny")`（建议也跑 `scope="expansion"` 以拿到 `MT_M_Relaxed_Sprint_Loop_F` 与 `MT_M_Neutral_Walk/Run_Loop_B`）。预期输出在 `/Game/Guard/MotionTransfer/Anims/MT_*`。

### 5.4 额外 10 条片段（前向蹲行 + 对称方向 + 前向跑/冲刺备份）

```powershell
# 1) 干跑并安装 10 条额外临时源片段到 Content（add-only，账本在 Stage/Animation/GaitStudio/Backups/extra_sources_<stamp>/）
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_extra_sources.py --dry-run
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_extra_sources.py --apply
```
```python
# 2) 在已运行的唯一常驻 UE 编辑器 Python（例如既有官方 MCP Python 工具）内执行：
import sys, pathlib
sys.path.insert(0, r"E:/Projects/ThreeBody/Stage/Animation/MotionTransfer/Tools")
import ue_ik_retarget as mt
extra_ids = [c["id"] for c in __import__("json").load(open(r"E:/Projects/ThreeBody/Stage/Animation/GaitStudio/Selection/gait_extra_manifest.json", encoding="utf-8"))["clips"]]
s = mt.run_apply(scope="all", target_mode="manny", only_ids=extra_ids,
                 manifest_path=pathlib.Path(r"E:/Projects/ThreeBody/Stage/Animation/GaitStudio/Selection/gait_extra_manifest.json"),
                 run_id="gs_extra_v1", keep_temp=False)
print(s.get("ok"), s.get("counts"), s.get("failed"))
```
- `ue_ik_retarget.run_apply` 的 `finally` 会自动删除本次临时源片段与新增存根；如未运行或异常退出，可用账本 `python Stage\Animation\GaitStudio\Tools\GaitStudio\install_extra_sources.py --restore-ledger <ledger.json>` 清理。
- Tier B 片段（前向蹲行等）若加载失败会记录 `skipped_load_failed` 并继续，不阻断 Tier A；所有输出同样经过去根漂移/root lock ZERO/去通知/运动曲线提取。

### 5.5 在常驻编辑器内 probe / 生成 GaitStudio 资产

在常驻编辑器的 Python 执行环境（官方 MCP Python 工具或编辑器 Python 控制台）中按模块调用，避免 `SystemExit` 影响执行器：

```python
# 只读 probe（默认；不创建/保存/删除任何资产）
import sys
sys.path.insert(0, r"E:/Projects/ThreeBody/Stage/Animation/GaitStudio/Tools/GaitStudio")
import build_gait_assets as gs
r = gs.run("probe")
print(r.get("ok"), r.get("errors"), r.get("selected_roles"))
# 查看 Saved/GaitStudio/Reports/<run_id>/probe.json：selected_roles / validation_details / bs_plan / checks
```
```python
# 确认 probe 无关键错误后 apply（首次 overwrite=False；已有资产需重建时传 overwrite=True）
r = gs.run("apply", overwrite=False)
print(r.get("ok"), r.get("blendspace"), r.get("anim_blueprint"), r.get("runtime_tuning_path"))
# 输出: /Game/Guard/GaitStudio/BS_GuardGaitStand, ABP_GuardGaitSource, Saved/GaitStudio/runtime_tuning.json
```
```python
# 回退本次创建的资产（仅删除账本中位于 /Game/Guard/GaitStudio/ 且非 pre-existing 的项）
r = gs.run_rollback("<apply run_id>")
print(r)
```
> 也可在命令行设置 `GAITSTUDIO_MODE=probe|apply|rollback` 直接运行脚本；但在 UE Python 执行器内推荐用上面的模块调用。
- 生成后**无需重开编辑器即可进入 PIE**（新资产是持久 `.uasset`；若刚完成 Live Coding 编译，按既有流程进出 PIE 读取新类）。
- 如需立刻切回原方案而不删资产/不重编译：写 `Saved/GaitStudio/runtime_tuning.json` 顶层 `"enabled": false`（下次 BeginPlay 读取），日志应出现 `HERO_GAIT_FALLBACK reason=tuning_disabled path=legacy`；或删除生成的 `ABP_GuardGaitSource` 资产（自动 `assets_missing` 回退）。

### 5.6 PIE 验收（后续调度会话执行；本阶段未执行）

1. 用既有 `Tools/ResidentReview/start_pie.py` 进入嵌入 Selected Viewport PIE（不新开进程/窗口）；按既有 `Tools/LocomotionQA/locomotion_qa.py` 采集。
   - **注意（重要）**：未安装可选 `--with-qa-compat` 时，原 `locomotion_qa.py` 的 `_READY_PROBE` 会因 ABP 实例没有 `get_animation_asset()` 而 `anim=None`，导致 `wait_ready` 90s 超时无法开始采集。因此建议安装时加 `--with-qa-compat`（已备份、可回退），其行为：`_READY_PROBE`/快照/audit 对非 SingleNode 实例回退读取 `inst.get_class().get_name()`；`logs` 增加 `gaitReady/gaitFallback/gaitRoles/gaitOverlayTransitions`；两项旧单节点资产名检查在 `gaitReady` 时改为 ABP-aware 检查，legacy 单节点路径逻辑保持原样。
   ```powershell
   python Tools\ResidentReview\start_pie.py --expected-pid <PID> --wait-world 30
   python Tools\LocomotionQA\locomotion_qa.py --expected-pid <PID> --tag candidate
   ```
   - 安装 QACompat 后预期仍 93/93 PASS；若未安装 QACompat 而强行运行，旧工具会卡在 `wait_ready`（属已知工具兼容问题，不是动画驱动失败）。本包 `gait_analyze.py` 无论是否安装 QACompat 都能从已有 `LocomotionQA` 运行目录补充分析 ABP 日志与蹲伏姿态。
2. 离线补充分析 + 同口径对比：
   ```powershell
   python Stage\Animation\GaitStudio\Tools\GaitStudio\gait_analyze.py --run Saved\LocomotionQA\candidate_<时间戳> --baseline Saved\LocomotionQA\baseline_20261222_135410
   ```
   重点检查（均在输出 JSON）：
   - `logs.driver_ready=true`、`logs.driver_fallback=false`、`roles_seen` 覆盖 idle/walk/run/sprint/air_fall/crouch_idle/crouch_walk、`overlay_transitions` 有界、无 `HERO_GAIT_MONTAGE_FAIL`。
   - `crouchPosture.crouchPelvisDropVsIdleCm`：基线 6.255 cm；候选应 ≥14 cm（目标 18–30 cm，以真帧蹲姿/衣摆不穿模为准），且 `caph` 仍 88→40→88。
   - `compareToBaseline.gait.*.footSlideMeanCmS` / `turns.*.speedDropPctVsPre` / `slipAngleTurnMaxDeg` / `animSwitchCount` / `jump.*`：配合 LocomotionQA `--compare` 与接触表/衣摆图/短片检查。
   - 逐帧/短片确认：idle→walk→run→sprint 连续加速无跳变；起停时脚步/身体平滑；90°/180° 急转不出现 Jog↔Walk 振荡与骤停；真实蹲伏 idle+walk；起跳/下落/落地无穿帮。
   - 帧时/GPU：查看 `frame_timings.csv`、`perf_samples.json` 与 RX5600 4GB 显存占用；如 ABP/FootIK 开销高，可先测试禁用可选 jump/land 叠加或切回 legacy 对比。
3. 退出 PIE 并确认同一常驻编辑器存活（`Tools/ResidentReview/stop_pie.py`、`status.py`）。

### 5.7 动画曲线 / 相位 / 足锁 / root motion 的明确验证方法

- **root motion**：MotionTransfer `postprocess` 在每条 `MT_*` 上 `remove_bone_animation(root)`、`set_root_motion_enabled(False)`、`set_is_root_motion_lock_forced(True)`、`LockType=ZERO`；`extract_motion` 输出 `root.drift_max_xy_cm/net_xy_cm/z`。构建脚本 `validate_sequence` 逐条回读 `is_root_motion_enabled/is_root_motion_lock_forced/get_root_motion_lock_type`，异常序列拒绝入选；C++ 侧再次 `Seq->HasRootMotion()` 拒绝带 root motion 的蹲伏/叠加片段。验收看 `Saved/MotionTransfer/Reports/*/motion_summary.json` 与 `build_report.json.validation_details`。
- **曲线/相位**：MotionTransfer 保留并提取真实 GASP 曲线（`contact_l/r`、`movedata_speed`、`phase`、`enable_warping`）到每片段 `<clip_id>.json` 的 `samples[].curves`；无曲线的 LookAtPOI 回退片段在报告里明确标 `contact_source=height_threshold_2.5cm`。构建脚本用真实 `movedata_speed/pre_root` 校准 BS 样本 `RateScale`，并读取 `contact_l/r` 与骨盆/脚高度样本推断可选 Jump/Land 叠加 hold（推断不出则关闭，不伪造时序）。
- **足锁**：① ABP 继承 `CR_Mannequin_FootIK`（原生 ControlRig 足部 IK，ABP_Unarmed 原有）；② BlendSpace 样本按真实自然速度设置 `RateScale`，稳态速度 230/435/810 对应 anchor 完整样本权重；③ PIE 验收使用 LocomotionQA 支撑脚世界 XY 速度（`footSlideMeanCmS`，lift 3/6/8 敏感性）与真帧判断；候选对比基线目标明显下降，但阈值以实机多次采样/帧率稳定性为准（基线已知 30/60/不限帧率差异 ≤24%）。
- **原生频率上限**：BS 样本 `RateScale` 夹紧 0.75–1.35，蹲伏动态播放率夹紧 0.65–1.35；冲刺 810 cm/s 在自然速度不足时最多播放到 1.35×，不允许无限提速。

## 6. 风险与未验证项（如实列出）

| 风险 | 说明 / 缓解 |
|---|---|
| **未在 UE 编译/运行过** | 本阶段禁止编译/PIE。C++ 已核对 5.9 头文件签名，Python 构建脚本已核对官方 API 名称与源码路径，但最终编译/加载仍可能在实机暴露细节问题。 |
| **派生 AnimBlueprint 官方覆盖路径** | 依赖 `AnimBlueprintFactory(ParentClass=ABP_Unarmed_C)` 生成子 AnimBP，再由 `AddNodeAssetOverride` 写 `ParentAssetOverrides` + `CompileBlueprint`。引擎源码已确认 derived 编译会复制 Root 节点数据并用 `GraphNode->OverrideAssets` 打补丁；若实机 `compile_blueprint`/覆盖数校验失败，构建脚本报错且 C++ 自动 legacy 回退，不影响现有外观。 |
| **ABP_Unarmed ControlRig FootIK 在隐藏 Source 上** | 该 ControlRig 为 SK_Mannequin 设计，但原路径未在隐藏 Source 上启用过；若日志报错/性能差，可考虑后续通过官方资产变体禁用或回退 legacy（本包不改共享 ABP_Unarmed，也不自写节点）。 |
| **Tier B 片段可能加载失败** | 主 Idle/Walk/Run/Sprint/Fall/CrouchIdle 均有真实 Tier A 回退；前向蹲行 `MT_M_Neutral_Crouch_Loop_F` 仅扩展 Tier B，失败时回退 pilot Tier A 斜向 `MT_M_Neutral_Crouch_Loop_FL`（方向不理想，需实机决定是否接受或另选资源）。 |
| **Sprint 前向/后向覆盖** | 前向 Sprint 主选 expansion/扩展 Tier B，Tier A 回退 `LookAtPOI_test_sprint_loop`；GASP 无 Sprint 后向 loop，180° 折返时由 BlendSpace 权重插值，观感需实机确认。 |
| **Jump/Land GASP 叠加** | 默认关闭（ABP 原生 0.87s 模板跳/落 + GASP Fall loop）。构建脚本只在 MotionTransfer 真实报告可推断安全 hold 时开启；若实机观感不好，把 `runtime_tuning.json` 对应 `enabled` 改 false 即恢复，无需重编译。 |
| **起停/转向的真实自然度** | 由真实 BS 速度/方向连续混合 + ABP 原生 cubic crossfade（0.1–0.5s）+ 胶囊 `RotationRate=620°/s` 实现，无自定义起停 Montage（避免与 0.1–0.2s 的胶囊减速不匹配）；是否足够自然需 PIE 真帧/短片确认，不能以离线指标替代。 |
| **LocomotionQA 单节点假设** | 现用工具未在本阶段修改；未加 `--with-qa-compat` 时 ABP 下 `get_animation_asset()` 抛异常会让 `_READY_PROBE` 超时（无法采集），且旧资产名/跳跃资产顺序两项检查会 FAIL。Stage 已提供最小可选 QACompat 补丁（`QACompat/`，默认不安装、安装时备份可回退）；`gait_analyze.py` 提供离线 ABP-aware 证据。布料/光照/相机/输入/帧时等其余检查不变。 |
| **4GB 显存/帧时** | 未实测；新增仅 1 个 AnimInstance + 小资产，但仍需看帧时对比，必要时调整强制 LOD 或关闭可选叠加。 |

## 7. 回退清单

1. **只切回原动画驱动（保留源码/资产）**：在 `Saved/GaitStudio/runtime_tuning.json` 设 `"enabled": false`（重新进入 PIE），日志出现 `HERO_GAIT_FALLBACK reason=tuning_disabled path=legacy`；或 `build_gait_assets.py rollback`（`GAITSTUDIO_RUN_ID=<apply run id>`）删除生成的 2 个新资产，运行时自动 `assets_missing` 回退。原 `Content/Data/threebody-hero-next.json` 未被修改，legacy 行为与基线一致。
2. **撤销源码合并**：`python Stage\Animation\GaitStudio\Tools\GaitStudio\install_gaitstudio.py --restore-backup Stage\Animation\GaitStudio\Backups\<时间戳>`（恢复 `ThreeBodyHeroGuardPass.inl` 与可选 QACompat 两个 Tools 文件到基线字节，移除新增 `ThreeBodyHeroGait.inl`/docs/tools；若之后有其它会话改动会拒绝覆盖，需人工核对）。或手动 `git apply -R` 对应补丁（本阶段未执行）。
3. **清理额外源片段**：若 MotionTransfer 扩展 apply 未运行/异常残留，用 `install_extra_sources.py --restore-ledger <ledger.json>` 删除并清理空目录。
4. **删除 GaitStudio 生成资产**：`build_gait_assets.py` rollback，或在编辑器内容浏览器删除 `/Game/Guard/GaitStudio/`（本包不自动删除 pre-existing 资产）。
5. **与 SkirtAudit / PortraitLight 共存**：本包不修改 `threebody-hero-next.json`、材质/灯光/WorldDirector/Config/Tools/`threebody-portrait-light.json`；SkirtAudit（已合并的 `disable_cloth=false` 及工具）与 PortraitLight（WorldDirector + 新 inl）补丁目标与本包不重叠；回退任一其它阶段不影响本包资产/源码，反之亦然。
