# CompanionFlow · Bo 跟随动作原生循环混合 + 衣层同帧刷新（离线备选 Stage/Animation/CompanionFlow）

> **本阶段严格离线**：仅写入 `Stage/Animation/CompanionFlow/`。未启动/操作 UE、未使用 UE MCP、未编译/Live Coding、未进入 PIE、未改现用 `Source/Content/Script/Config/Tools`、未碰其他会话、未上传/付费、未清理或提交 git。
> **未声称已实机通过**：所有实机结论待调度会话按 `Docs/MERGE_RUNBOOK.md` 与 `Docs/MEASUREMENT_PLAN.md` 在唯一常驻编辑器中验证。

## 1. 结论摘要（TL;DR）

| 问题 | 已有实证根因 | 交付 |
|---|---|---|
| Bo 静止→行走→奔跑/急转/停步僵硬 | 现用 Bo 只有 `AnimationSingleNode` 硬切 `Idle(10s)↔Run_Loop_F(2.5s)`（每次 `SetPosition(0)` 重置）；`MovingHold` 停步后仍以约 1.036 全速原地跑约 0.19s 再硬切；根朝向每帧 `SetWorldRotation` 瞬间跳变（`PlaceFigure`）；无 Walk/B/L/R 方向循环 | **补丁 01（核心）**：`ThreeBodyWorldDirectorFollower.inl` 改用运行时临时原生 `UBlendSpace` 混合 9 条 MetaHuman 自带循环（Idle + Walk/Run F/B/L/R），540°/s 朝向平滑、2600/3200 速度斜坡、步速同步、原生权重插值；旧单节点完整保留回退；保留 G 守卫/暖火/注视/寒颤/发束/服装/身份/对话/照明 |
| Bo 跑动时衣层跟随“慢半拍/僵硬” | Wardrobe 由 Core `FTSTicker` 帧末 30Hz 刷新并读本帧骨姿态，PMC 改动下一帧才渲染 → 至少滞后 1 帧（高帧率 2+ 帧）；次级风摆是绝对时间正弦，不随步频 | **补丁 02（可选、独立）**：`ThreeBodyBoWardrobe.inl` 注册引擎原生 `OnBoneTransformsFinalized` 委托，同帧骨姿态完成后刷新衣层；不动 `BO_FIT_FINAL` 蒙皮数学/权重/几何/外扩 |
| Bo 跑动时腿从长袍穿出 | 已解码真实数据：长袍 z<60cm 560 顶点平均腿权重 56.5%（最大 68.2%），仅 thigh/pelvis/spine，无 calf/foot/布料模拟；旧实机截图 `final_run1_12/13_following_run_*` 可见大腿/膝从袍前穿出 | **不手写几何/权重，不假修**；定量证据见 `Docs/ROOT_CAUSE.md` §3，列为已确认未解决项 |

## 2. 最小合并面

- **修改** `Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl`（补丁 01，约 +377/−48 行，含中文注释）
- **可选修改** `Source/ThreeBody/ThreeBodyBoWardrobe.inl`（补丁 02，约 +51/−2 行；`--skip-wardrobe` 可只合并 Bo 动作）
- **不新增** 任何文件到现用目录；不改头文件/UCLASS/USTRUCT/UPROPERTY/UFUNCTION/类布局/静态容器/析构；不改 `Content/`、`Config/`、`.uproject`、`Build.cs`、`Tools/`、`ThreeBodyGuardPass01.inl`、`ThreeBodyGameMode.cpp`、`ThreeBodyWorldDirector.cpp/.h`。

## 3. 交付物（全部在 `Stage/Animation/CompanionFlow/`）

| 路径 | 作用 |
|---|---|
| `Baseline/Source/ThreeBody/*.inl`, `Baseline/baseline_hashes.json` | 改前基线副本 + 基线/控制文件哈希快照 |
| `Candidate/Source/ThreeBody/*.inl` | 两个候选实现（UTF-8 无 BOM、LF） |
| `Patches/01_ThreeBodyWorldDirectorFollower.loco.patch` | 核心补丁（原生 BlendSpace 跟随动作） |
| `Patches/02_ThreeBodyBoWardrobe.sameframe.patch` | 可选补丁（衣层同帧刷新） |
| `Patches/CompanionFlow_combined.patch` | 两补丁合并；已在 Stage 沙箱 `git apply` 逐字节回放通过 |
| `Tools/CompanionFlow/verify_companionflow.py` | 综合离线校验（运行前先看本节命令） |
| `Tools/CompanionFlow/install_companionflow.py` | 安全合并器：默认 `--dry-run`；`--apply` 先备份到 `Backups/<时间戳>/`；目标与基线不一致时退出码 3 拒绝；`--restore-backup` 恢复 |
| `Tools/CompanionFlow/measure_bo_follow.py` | 后续常驻 PIE 官方 MCP 实机测量（真实输入 W/A/S/E；采样骨骼/动画资产/PlayRate/日志/截图；不启停 PIE） |
| `Tools/CompanionFlow/{audit_assets,audit_wardrobe,simulate_loco,make_patches}.py` + `uasset_motion.py` | 只读真实资产审计、衣层数据解码统计、控制模型仿真、补丁生成与回放 |
| `Reports/asset_audit.json` | 25 条 `UEFNAnimPreset/Locomotion` 真实 uasset 解析；选中 9 条校验；Bo 资产存在性；23 项 UE 5.9 API/时序源码校验 |
| `Reports/wardrobe_audit.json` | 17,986 顶点/31,695 三角/77 槽解码校验 + 长袍下摆腿权重统计 + Wardrobe 补丁检查 |
| `Reports/loco_simulation.json` | 30/60/72fps 控制模型仿真（**非实机**）：起停、90/180° 转、Idle 朝向跳变、PlayRate、步速同步重心验证与旧逻辑对照 |
| `Reports/patch_replay.json` | 补丁在 Stage 沙箱逐个/合并 `git apply` 并逐字节比对候选 |
| `Reports/install_dryrun.json` / `installer_sandbox.json` / `offline_report.json` | 干跑、沙箱备份/冲突拒绝/恢复、综合离线校验明细 |
| `Docs/ROOT_CAUSE.md` | 根因、真实资产/摘要证据、旧实拍引用、取舍理由 |
| `Docs/IMPLEMENTATION_NOTES.md` | 代码设计、样本表、API/时序、安全/生命周期、限制与调参 |
| `Docs/MERGE_RUNBOOK.md` | 调度会话合并/Live Coding/实机验收/回退步骤 |
| `Docs/MEASUREMENT_PLAN.md` | 实机场景、指标、初版阈值、截图目检、调参与回填 |

## 4. 离线校验（本阶段已实际运行，仅写 Stage）

```powershell
cd E:\Projects\ThreeBody
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\verify_companionflow.py
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\install_companionflow.py --dry-run
```
- 最近结果详见 `Reports/offline_report.json`（本阶段最后一次运行：全部检查 PASS，见该文件 `passed/total/result`；无 UE 操作）。
- 关键真实数据：引擎 Locomotion 目录 25 条资产解析；选 9 条全部 `metahuman_base_skel`、30fps、`bEnableRootMotion=False`、AAT_None；循环标记 L/R 循环兼容；Bo 蓝图/身体/服装/骨架/材质路径全部存在；衣层数据 17,986/31,695/77 权重与索引合法。
- 控制模型仿真（30fps，非实机）：候选起步到 Run 0.10s、停步到 Idle 0.133s、180° 朝向收敛 0.40s、90° 0.233s、Idle 180° 跳变收敛 0.40s、最大朝向速率 540°/s、PlayRate 1.0–1.0357；旧逻辑停步后全速原地跑 0.1667s（30fps 采样帧量化；解析值约 0.19s）、朝向单帧 5400°/s（30fps 下 180°/帧）、起步硬切 Run 0 帧。
- 未做（不得声称通过）：任何 UE 加载/编译/Live Coding/PIE/截图/帧时/显存/骨架重定向表现；`measure_bo_follow.py` 尚未实机运行。

## 5. 安全合并与实机验收

```powershell
# 见 Docs/MERGE_RUNBOOK.md（由调度会话执行；本阶段未执行）
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\install_companionflow.py --dry-run
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\install_companionflow.py --apply          # 或加 --skip-wardrobe
# 常驻编辑器单次官方 Live Coding（不重启/不关编辑器）
# 重进嵌入 Selected Viewport PIE 后：
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\measure_bo_follow.py --expected-pid <PID> --tag cf_candidate
# 回退：
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\install_companionflow.py --restore-backup Stage\Animation\CompanionFlow\Backups\<时间戳>
```

## 6. 取舍与后续（简要）

- “少量动捕混合”采用引擎自带 `UEFNAnimPreset/Locomotion` 的 9 条 MetaHuman 原生动作（Idle + Walk/Run F/B/L/R）由 `UBlendSpace` 原生混合；**不使用** Start/Stop/Pivot 单次片段（单节点无法与底循环原生交叉淡入淡出，使用它们需新 AnimBP 资产或手写姿态混合，超出本阶段最小安全约束）。
- 临时 BlendSpace 的 `AddSample` 在 UE5.9 为 `#if WITH_EDITOR` 且标 6.0 弃用；已用 `#if !WITH_EDITOR` 安全回退旧单节点（非编辑器构建不会自动获得新效果），并加 `PRAGMA_DISABLE_DEPRECATION_WARNINGS` 避免编译告警。
- Bo 腿部与长袍相穿未修（不手写几何/权重）；若后续批准，应在现有 `Stage/Characters/Wardrobe` 数据生成流程重做下摆权重/原生布料并单独验收。
