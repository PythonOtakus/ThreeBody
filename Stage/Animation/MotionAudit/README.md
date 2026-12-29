# MotionAudit · 玩家动作自然度离线准备包（Stage/Animation/MotionAudit）

> 范围：**仅玩家行旅者（HeroNext）动作驱动**。本阶段严格只读工程/本地引擎模板/`Saved/ResidentReview`，**只在 `Stage/Animation/MotionAudit/` 写入**。
> **未启动/操作 UE、未使用 UE MCP、未编译/UBT/UAT/Live Coding、未进入 PIE、未修改现用 `Source/Content/Script/Config/Tools`、未触碰其他会话、未提交/清理 git。**
> 所有实机结论待后续在唯一常驻编辑器 PIE 中运行 `measure_motion.py` 验收；本包不声称已实机通过。

## 1. 交付物（全部位于 `Stage/Animation/MotionAudit/`）

| 路径 | 作用 |
|---|---|
| `Baseline/Source/ThreeBody/ThreeBodyHeroGuardPass.inl` | 主工程当前基线副本（sha256 `f7ce359a…`，80,875 B） |
| `Baseline/Content/Data/threebody-hero-next.json` | 主工程当前 HeroArmFix 外观配置副本（sha256 `dfb585cc…`，9,258 B） |
| `Candidate/Source/ThreeBody/ThreeBodyHeroGuardPass.inl` | 候选实现：新增原生动作驱动（无反射/无头文件布局变更） |
| `Candidate/Content/Data/threebody-hero-motion.json` | **新增**独立动作配置（可替换现成资产；不改原材质/外观 JSON） |
| `Patches/01_ThreeBodyHeroGuardPass.inl.patch` | 基于当前主工程基线的 unified diff（已真实 `git apply` 沙箱回放） |
| `Patches/02_threebody-hero-motion.json.patch` | 新增动作配置文件补丁 |
| `Patches/MotionAudit_combined.patch` | 两项合并补丁 |
| `Tools/MotionAudit/uasset_motion.py` | 纯 Python 只读 UE5.9 uasset 解析（AnimSequence/BlendSpace/ABP/依赖） |
| `Tools/MotionAudit/audit_motion.py` | 离线综合审计，生成 `docs/AUDIT_REPORT.json` / `docs/MOTION_AUDIT.md` |
| `Tools/MotionAudit/build_motion_config.py` | 动作配置确定性生成/校验（`--write` / `--check`） |
| `Tools/MotionAudit/metrics_motion.py` | 足锁/滑步、姿态跳变、帧间隙、转向、重复触发指标纯函数 |
| `Tools/MotionAudit/test_metrics.py` | **合成**夹具自测（仅验证公式，非实机数据）→ `docs/METRICS_SELF_TEST.json` |
| `Tools/MotionAudit/verify_motion_audit.py` | 离线综合校验 → `docs/OFFLINE_REPORT.json` |
| `Tools/MotionAudit/install_motion.py` | 增量安装/备份/回滚（默认 dry-run；仅写指定文件） |
| `Tools/MotionAudit/make_patches.py` | 重新生成补丁并在 Stage 沙箱真实 `git apply` 校验 |
| `Tools/MotionAudit/measure_motion.py` | **后续实机多帧测量工具**（仅官方常驻 MCP；不启动/停止 PIE） |
| `docs/MOTION_AUDIT.md` / `AUDIT_REPORT.json` | 真实离线资产/库清单/历史实机记录审计 |
| `docs/IMPLEMENTATION_NOTES.md` | 候选实现细节、生命周期、兼容性与风险 |
| `docs/MEASUREMENT_PLAN.md` | 实机多帧验收方案、场景、指标与临时阈值 |
| `docs/OFFLINE_REPORT.json` | 离线校验明细（全部通过才合并） |
| `docs/METRICS_SELF_TEST.json` | 合成公式自测（10/10，明确标注 synthetic） |

## 2. 最小合并面（仅 2 个文件）

- **修改** `Source/ThreeBody/ThreeBodyHeroGuardPass.inl`
- **新增** `Content/Data/threebody-hero-motion.json`

不改：`ThreeBodyHeroAppearance.cpp/.h`、`ThreeBodyCharacter.cpp/.h`、`Content/Data/threebody-hero-next.json`（保留 HeroArmFix 成品材质/配件/表情/布料参数）、`ThreeBodyGuardPass01.inl`、`Config/`、`ThreeBody.uproject`、`ThreeBody.Build.cs`、`Tools/`、任何 `/Game/Guard` 资产、输入/灯光/材质配置。
无新增 `UCLASS/USTRUCT/UENUM/UPROPERTY/UFUNCTION`、无反射或持久结构体布局变化、无全局静态缓存/析构；新增动态 Montage/ABP/ControlRig/BlendSpace/序列全部由实例 `GCObjects`（`FGCObject::AddReferencedObjects`）持有并在 `Shutdown` 清理/异步回调仍只捕获 `TWeakObjectPtr<UThreeBodyHeroAppearance>`。

## 3. 实现摘要（原生 UE 优先）

- **驱动优先级（`prefer`）**：`native_abp` → `single_node_blendspace` → `legacy`。
  1. `native_abp`：隐藏源网格 `SKM_Quinn_Simple` 挂现有 `ABP_Unarmed`（原生 2D `BS_Idle_Walk_Run` + Idle/WalkRun/Jump/Fall/Land 状态机 0.1–0.5s 原生 crossfade + `DefaultSlot` + `CR_Mannequin_FootIK`）；`ABP_Guard` 继续用 `RTG_Guard` 从父源网格重定向到 `SK_Guard`。
  2. `single_node_blendspace`：ABP/ControlRig 不可用时，`Source` 用原生 `AnimationSingleNode` 播放 `BS_Idle_Walk_Run`，`SetBlendSpacePosition(Direction, Speed, 0)`（轴可配置），自己仅做方向/速度阻尼（不采样/混合姿态），跨空中/动作切换保存/恢复归一化相位 `SetPosition`，速度 >600 用 `SetPlayRate` 补偿冲刺 810。
  3. `legacy`：原 6 条单序列 `ApplyNativeAnimation` 路径原样保留（兼容旧静态校验/回退）。
- **动作**：保留全部任务动作状态/日志/计时与表情增益；`strike` 可用现有 `MM_Attack_01`（`native_abp` 下 `UAnimMontage::CreateSlotAnimationAsDynamicMontage` + `Montage_Play`/`Montage_Stop`，`single_node` 下直接单序列；重复触发先停旧再播新并记录 `repeat/rapid`）。`pickup/bow/cover` 目前无匹配现成动作，候选数组留空，绝不伪造动作或恢复手工姿态/腿 IK。
- **配置可换资产**：新增 `threebody-hero-motion.json` 可改驱动顺序、ABP/ControlRig/BlendSpace 路径、BlendSpace 轴范围/轴序号、阻尼率、动作候选数组（可放多条做轮换）；无需改 C++。
- **明确缺失**：当前点/包内无 turn-in-place / start-stop / crouch / pickup / bow / cover 专属序列；蹲行保持胶囊半高安全降级（无代码姿态）；未来从现成动作包补齐后填 `actions` 数组或替换 BlendSpace/ABP 路径即可。

## 4. 安全合并方式

### A. 安装器（默认干跑；推荐）
```powershell
cd E:\Projects\ThreeBody

# 1) 自查（只读；不写任何文件）
python Stage\Animation\MotionAudit\Tools\MotionAudit\verify_motion_audit.py

# 2) 干跑（默认 --dry-run，不写）
python Stage\Animation\MotionAudit\Tools\MotionAudit\install_motion.py --dry-run

# 3) 正式应用（写入前逐个备份到 Stage\Animation\MotionAudit\Backups\<时间戳>\，记录哈希清单）
python Stage\Animation\MotionAudit\Tools\MotionAudit\install_motion.py --apply
# 如需同时安装实测/校验工具到主工程 Tools\MotionAudit：
python Stage\Animation\MotionAudit\Tools\MotionAudit\install_motion.py --apply --install-tools

# 4) 回滚（恢复原 inl、移除本次新增 motion json 与安装的工具）
python Stage\Animation\MotionAudit\Tools\MotionAudit\install_motion.py --restore-backup Stage\Animation\MotionAudit\Backups\<时间戳>
```

### B. 手动补丁
```powershell
git apply --check Stage\Animation\MotionAudit\Patches\01_ThreeBodyHeroGuardPass.inl.patch
git apply         Stage\Animation\MotionAudit\Patches\01_ThreeBodyHeroGuardPass.inl.patch
git apply --check Stage\Animation\MotionAudit\Patches\02_threebody-hero-motion.json.patch
git apply         Stage\Animation\MotionAudit\Patches\02_threebody-hero-motion.json.patch
```
> 注意：`git apply` 在主仓库根执行；本阶段**没有**在主工程执行任何应用命令。

### 合并后由调度会话执行（本阶段未执行）
```powershell
python Stage\Animation\MotionAudit\Tools\MotionAudit\verify_motion_audit.py
# 兼容性回归（按现有常驻编辑器流程，由调度会话执行）：
python Tools\verify_ue_static.py
# Live Coding（由调度会话用既有脚本对常驻编辑器执行；不要重启编辑器）
# 然后启动/进入既有 Selected Viewport PIE，再运行实机多帧测量：
python Tools\MotionAudit\measure_motion.py --expected-pid <PID> --scenarios walk_stop,jog,sprint,turn_right,jump,crouch_walk,action_pickup,action_headcover_repeat --out-dir Saved\ResidentReview\motion_audit_<stamp>
```
`measure_motion.py` 仅在已有嵌入 PIE 中运行，**不会**启动/停止编辑器或 PIE、不写资产/源码；详细场景/指标/临时阈值见 `docs/MEASUREMENT_PLAN.md`。

## 5. 当前离线校验状态（真实输出见 `docs/`）

- `docs/AUDIT_REPORT.json` / `MOTION_AUDIT.md`：真实资产（26 条 Guard Demo 动画、BS 27 样本/17 动画、ABP CDO `DefaultSlot`、模板资源、Fab 库候选、历史实机失败项与 GuardPass01 等值弱断言）。
- `docs/METRICS_SELF_TEST.json`：合成公式自测 **10/10 PASS（synthetic only）**。
- `docs/OFFLINE_REPORT.json`：静态安全/旧兼容/UE5.9 API/资产依赖/补丁真实回放/文档检查全部通过（以最终运行为准）。
- **未做**：任何 UE 编译、PIE、截图、实机性能/显存或动作观感验收；`measure_motion.py` 的实机路径未在本阶段运行。

## 6. 后续候选动作包（审计事实）

- 已拥有/可安装：**Free Animations Pack**（SoerGame，Personal，UE5.3–5.9，asset_pack；tags 含 `Motioncapture/Female/Male/Mannequin/Animation`），但项目 `Content` **尚未安装**，需用户/调度会话通过官方 Fab 流程安装后再审实际序列名/骨架并补齐映射。
- 已拥有但不可直接加到本工程：**Game Animation Sample**（Epic，`complete_project`，`installable=false`），需独立工程/导出重定向。
- 当前可直接用的最强现成组合仍是 `/Game/Guard` 自带 Demo 动作集 + `ABP_Unarmed` + `BS_Idle_Walk_Run` + `ABP_Guard/RTG_Guard`；无 mocap 标签证据，只能按源 FBX 模板记录其来源（Manny/Feminine），不宣称已核实为真动捕。
