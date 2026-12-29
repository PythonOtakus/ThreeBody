# CLOTH PASS01 · 行旅者 SK_Guard 原成品 ChaosCloth 接线与实机验证（ThreeBody / UE 5.9 / PID 11876）

> 范围：只做玩家行旅者 `SK_Guard` 布料这一项。已按备份预演后合并 `Stage/Animation/SkirtAudit` 的纯数据修复与同步工具（`performance.disable_cloth: false`，启用 `SK_Guard` 原成品 `Wuxia_Clothing` + `ChaosCloth` + `PHYS_Guard` 腿胶囊），在**同一常驻编辑器 PID 11876 的嵌入 Selected Viewport PIE**中完成真机验证、重进 PIE 与帧时实测、同机位 `Tools/LocomotionQA` 对比与每实例运行时调参验证。
> **未修改** `Source/`、`Config/`、`Content/Guard/` 原包、动画、照明、`.uproject`、`Tools/OpenEditor.ps1` 或任何持久化反射/布局；**未编译 / 未 Live Coding / 未重启或关闭编辑器 / 未启动独立窗口/进程**；未改系统级参数、未上传/付费、未读凭据、未 git 清理/提交。验证结束已退出 PIE，PID 11876 保持常驻。

---

## 1. 结论摘要（TL;DR）

| 项 | 结论 |
|---|---|
| 原成品布料是否真实运行 | **是**，不是只看开关：`Body` 上存在 `ChaosClothingSimulationInteractor`，`get_clothing_interactor("Wuxia_Clothing_0")` 为真实 `ChaosClothingInteractor`；`num_cloths=1`、动态粒子 **1871**、运动学粒子 **481**（总计 2352）、`substeps=1`、`simulation_time` 随阶段变化（默认约 8.0–8.4 ms @30fps，walk/jog/audit 均为正）；实拍可见裙摆独立于骨盆骨垂坠、让腿、停步回落，而非刚性随动。 |
| 原装参数直接启用的结果 | **有真实视觉与性能问题**：① 奔跑/冲刺时气动 Drag/Lift=0.035 把长袍薄片吹得乱飞、外翻成尖刺，正面大面积掀开露裤腿；② 30fps 下时间相关迭代自动升到 4 次，帧时上升：cap30 仍约 30fps，但 cap60 59.95→44.85fps、不限帧率 72.07→46.46fps。 |
| 安全临时调参最佳值（仅运行时每实例，不落盘） | `Drag=(0,1)` / `Lift=(0,1)`（保留其余风参数原值，AirDensity=1.225e-6 kg/cm³ 旧单位）+ `Damping=0.12/0.0` + `IterationCount=1`（`SetNumIterations(1)`，Max=10、Substeps=1、碰撞厚度 3cm/Friction 0/**保持 CCD=true**）。视觉恢复自然垂坠/包裹腿、尖刺乱飞消失；cap60 升至 **48.51fps**、不限帧率升至 **55.76fps**（仍低于无布料基准 72.07fps），cap30 **29.99fps** 达成 30fps 目标。 |
| 残留问题 | 冲刺/前跑时前片仍会随迈步/开衩向两侧掀开露出裤腿（布料是正常碰撞/垂坠而非穿帮尖刺）；后摆抬脚露鞋底；不限帧率仍有约 +4.06ms/帧布料开销（-22.6% fps）。**不掩盖**：已记录根因与进一步修复细节（见 §6）。 |
| 最终工程状态 | `Content/Data/threebody-hero-next.json` 的 `performance.disable_cloth=false` 已合并启用；临时调参值**未持久化**（现有数据字段/C++ 只暴露 `disable_cloth`，未改 C++），重进 PIE 会回到原装参数并重现上述原装问题。 |

---

## 2. 写入前核对、备份、回退预演与合并内容

### 2.1 写入前状态（2026-12-22 14:07 左右）
- 常驻编辑器 `status.py --expected-pid 11876 --json`：`editorPid=11876`、`engineVersion=5.9.0-61469031`、`pieRunning=false`、仅 Editor 世界 `/Engine/Maps/Entry`。
- 目标 4 文件与 `Stage/Animation/SkirtAudit/Baseline/baseline_hashes.json` **全部一致**（未合并态）；全部 controls（Source/Guard 资产/MI_Head/Hair/Eyelashes/uproject/OpenEditor 等）哈希一致；`verify_hero_next.py` 基线为 248/248 PASS。
- `Stage/Animation/SkirtAudit/Tools/SkirtAudit/verify_skirtaudit.py --report ...` 离线自检 **89/89 PASS**（报告另存 `Saved/ClothPass01/stage_verify_report.json`）。
- `install_skirtaudit.py --dry-run`：4 个 `replace-baseline` + 4 个 `create`，无冲突。

### 2.2 精确备份与副本回退演练
- 独立备份目录：`Saved/ClothPass01/backup_20261222_140727/`
  - `backup_manifest.json`：写入前逐文件 SHA-256/字节数（7 个将修改现有文件：4 个 HeroNext/配置 + `Tools/LocomotionQA/{locomotion_qa.py,qa_analysis.py,README.md}`）、6 个计划新增文件（4 个 SkirtAudit 工具 + `docs/UE5/SKIRTAUDIT.md` + 本文）、controls 哈希、核心目录树哈希、git 只读状态摘要、Stage 候选哈希。
  - `files/`：7 个现有文件逐字节副本；`rollback.py`：哈希校验后恢复/删除新增文件、清理空目录、冲突拒绝（无 `--force` 时拒绝覆盖用户新改动）。
  - `rehearsal_result.json`：在 `C:/Users/Administrator/AppData/Local/Temp/opencode/clothpass01_rehearsal_*/` 临时沙箱演练完成（**ok=true**）：冲突拒绝有效、dry-run 不改文件、7 个修改文件按哈希逐字节恢复、6 个新增文件全部删除且 `Tools/SkirtAudit` 空目录清理、`Source/.../ThreeBodyHeroGuardPass.inl`、`SK_Guard.uasset`、`Tools/Other/unrelated.txt`、`docs/UE5/HERO_ARMFIX_RESULT.md`、`Saved/LocomotionQA/evidence.txt`、`Tools/LocomotionQA/qa_common.py` 等哨兵文件无损。
- 正式安装器自带备份（指向 Saved）：`Saved/ClothPass01/installer_backups/20261222_140835/install_manifest.json`。
- 回退命令（仅撤销本项代码/配置；保留 Saved 证据）：
  ```powershell
  python Saved\ClothPass01\backup_20261222_140727\rollback.py --dry-run
  python Saved\ClothPass01\backup_20261222_140727\rollback.py
  # 或安装器回退：
  python Tools\SkirtAudit\install_skirtaudit.py --restore-backup Saved\ClothPass01\installer_backups\20261222_140835
  ```
- 真实工程回退 **dry-run** 结果见 `Saved/ClothPass01/post_write_verification.json`（只核对未回退，最终保持已启用）。

### 2.3 实际合并/修改文件
- 通过 `Stage/Animation/SkirtAudit/Tools/SkirtAudit/install_skirtaudit.py --apply --with-docs --backup-dir Saved\ClothPass01\installer_backups` 写入 9 个文件：
  - 覆盖 4：`Content/Data/threebody-hero-next.json`（仅 `performance.disable_cloth: true→false` 与 `truth.cloth_fix_reason` 两处差异）、`Tools/HeroNext/build_hero_next.py`、`Tools/HeroNext/verify_hero_next.py`、`Tools/HeroNext/review_hero_next.py`。
  - 新增 5：`Tools/SkirtAudit/{uasset_cloth,gait_probe,install_skirtaudit,verify_skirtaudit}.py`、`docs/UE5/SKIRTAUDIT.md`。
- 已安装 `Tools/SkirtAudit/verify_skirtaudit.py` 做了一处 installed 模式路径判断修正（原版把项目根当 Stage 根，误报 `stage overlay carries no Source files` 与 `SkirtAudit docs + README present` / `optional cloth particle diagnostic draft present` 3 项；修正为在 installed 模式检查 `docs/UE5/SKIRTAUDIT.md`、`Stage/Animation/SkirtAudit/README.md` 与 `Stage/Animation/SkirtAudit/Docs/CLOTH_DIAG_DRAFT.md`、`Stage/Animation/SkirtAudit/Source`）。修正后 `python Tools\SkirtAudit\verify_skirtaudit.py` **89/89 PASS**（`Saved/ClothPass01/installed_verify_report.json`）；`Stage/Animation/SkirtAudit/` 原件未改。
- 最小、向后兼容地修改 `Tools/LocomotionQA/`（仅为布料启用后的同口径复测，不改动画/照明/C++/Guard 包）：
  - `locomotion_qa.py`：`comp_info` 采集 `clothing_interactor_info`（cloths/动态/运动学粒子/迭代/子步/simulation_time）；运行时布料检查由“硬编码必须关闭”改为按 hero 配置判定（配置 true 要求关闭；false 要求 `allow=true/disable=false` 且交互器 `num_cloths>=1`、动态粒子>0、模拟时间>0），并保留原 `disable_cloth_*` 字段。
  - `qa_analysis.py`：`HERO_BUILD cloth_disabled` 与配置一致性检查（兼容基线 `log=1` 与改后 `log=0`）；`analysis.json`/`metrics.json` 增加 `cloth` 运行时/交互器遥测块；更新局限说明。
  - `README.md`：同步说明布料状态动态审计与遥测。
  - 兼容性验证：在临时基线副本上重析 `--analyze-only` 仍 **PASS**（`cloth.configDisableCloth=true`、交互器 null 正确记录），原基准目录未改。
- 未改 `Source/**`、`Config/**`、`Content/**`（除 Data JSON）、`Content/Guard/**`、`Tools/HeroNext/{install,simulate}_*.py`、`Tools/ResidentReview/**`、`Tools/OpenEditor.ps1`、`ThreeBody.uproject`、`docs/UE5/HERO_ARMFIX_RESULT.md` 等（哈希核对见 `post_write_verification.json`）。

---

## 3. 实机验证证据（同一常驻编辑器 PID 11876，嵌入 Selected Viewport PIE）

### 3.1 `review_hero_next.py`（默认原装布料；`Saved/ResidentReview/cloth_pass01_review_20261222/summary.json`）
- PIE 启动：`start_pie.py --expected-pid 11876 --wait-world 30`（报告 `Saved/ResidentReview/pie/start_20261222_141104.json`）。
- 结果：**42 PASS / 6 FAIL**。6 个 FAIL 经完整日志核对均为探针假阴性/时序，非布料或本项回归：
  1. `Head morph setup resolved=8/8`、`Calibration and async load logs present`、`HERO_BUILD logs cloth_disabled=0`：探针在 PIE 启动完成后才取日志切片，早于切片的 BeginPlay 日志被排除；同一次 PIE 的完整 `Saved/Logs/ThreeBody.log`（切片存 `Saved/ClothPass01/review_full_log_hero_lines.txt`）明确含 `HERO_LOAD_DONE ready=1 ... body_bones=152 head_bones=152 head_morphs=51 grooms=2/2 anims=6 mi_bases=7`、`HERO_CALIB ... mode=fallback_native`、`HERO_BUILD built_ms=2664.4 ... cloth_disabled=0 ... groom_sim=0`、`HERO_EXPR_SETUP resolved=8/8`、`HERO_EXPR_BLINK time=4.47 ...`（与 `HERO_ARMFIX_RESULT.md` §3.1 记录的探针切片问题同类）。
  2. `Native single-node source animation active`：实际枚举字符串为 `<VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES: 0>`，检查子串 `AlwaysTickPose` 大小写不匹配（tick_enabled=True）。
  3. `Jump/fall/land states logged`：本次短跳 `fall_air` 快照采样时角色已落地（`isFalling=false`），未在切片内抓到 `HERO_STATE key=fall`；完整日志该 PIE 后续存在 `HERO_STATE key=fall`（如 06:11:44/55），属时序。
- 关键**布料通过项**：
  - `Body cloth simulation enabled ...` PASS：`allow_cloth_actors=True`、`disable_cloth_simulation=False`、`interactor.class=ChaosClothingSimulationInteractor`、`num_cloths=1`、`kinematic_particles=481`、`dynamic_particles=1871`、`num_iterations=4`、`num_substeps=1`、`simulation_time_ms=8.1968`。
  - `Wuxia_Clothing cloth asset slice active` PASS（`num_cloths=1`，动态+运动学=2352）。
  - `Cloth interactor active through walk/jog phases` PASS：walk `simulation_time_ms=8.1101`、jog `8.4371`，1 cloth / 1871 动态 / 481 运动学持续存在。
  - Body/Head 6 槽成品材质、双 Groom 成品材质、无 MID/隐藏槽、自然站姿、蹲伏胶囊 88→40→88、跳落状态机、走/跑速度、交互/G 预览/退出等全部 PASS；`frame_timings.json` idle 帧时 mean 33.3335ms（30 上限）、GPU p95 7.18ms。

### 3.2 `gait_probe.py`（默认原装布料；`Saved/ResidentReview/skirtaudit_20261222_1415/gait_report*.json`）
- idle 24 帧 / walk 74 帧 / jog 62 帧连续采样；`cloth_runtime_active=true`；交互器同 §3.1：`ChaosClothingSimulationInteractor`，1 cloth，kinematic 481 / dynamic 1871，`num_iterations=4`，`num_substeps=1`，`simulation_time_ms≈8.0075`。
- 注意：`gait_report_summary.json` 中 `cloth_enabled_log=false`/`hero_build_lines=[]` 是该工具日志切片同样未覆盖 BeginPlay 早期 `HERO_BUILD` 行，不代表开关未生效；运行时 `allow_cloth_actors=true/disable_cloth_simulation=false/cloth_blend_weight=1.0` 已直接读回。
- 报告中的 `skinned_pen_ratio` 是**关闭布料后的 CPU 蒙皮基线**量化（按工具设计），不是真实布料表面穿模；真实布面以 LocomotionQA 真帧为准。

### 3.3 运行时数据与离线资产证据的对账（重要）
- **1871 动态 / 481 运动学**：离线对 `Wuxia_Clothing` 统计 `MaxDistance==0` 为 273 运动学/2079 动态；UE5.9 `ChaosClothingSimulationCloth.cpp` L297-301 的运动学判定实际是 `MaxDistances < 0.1`（非严格 0），即 0<w<0.1 的 208 个点也归为运动学，故运行时 481/1871、总数 2352 完全自洽。
- **运行时迭代 4 次 vs 资产 `IterationCount=2`**：UE5.9 `ChaosClothingSimulationSolver.cpp` L2247-2251 使用时间相关迭代 `round(SolverFrequency * DeltaTime * ConfigNumIterations)`；`IterationCount=2` 表示 60fps 下 2 次，30fps 时自动变 4 次（60fps 下 2 次、约 46fps 下 3 次），解释了模拟耗时与帧率耦合。
- **交互器名字陷阱**：`get_clothing_interactor(unreal.Name("Wuxia_Clothing"))` 会返回基类 `UClothingInteractor` CDO（只有 UObject 通用方法，无 `set_wind` 等）；正确 key 为 **`Wuxia_Clothing_0`**，返回真实 `ChaosClothingInteractor`，具备 `set_wind/set_damping/set_collision/set_anim_drive/set_velocity_scale/set_num_iterations...`（基础交互器 `ChaosClothingSimulationInteractor` 提供 `set_num_iterations/set_max_num_iterations/set_num_substeps`）。探针记录：`Saved/ClothPass01/cloth_interactor_inspect2.json`。
- **衣摆骨距骨盆仍 0.02cm 的解释**：`ChaosCloth` 通过 cloth deformer 驱动 Section0 顶点位置，不移动 `skirt_*` 骨骼；LocomotionQA 的 `pelvisDistanceRangeCm` 是骨-骨指标，不能用来判断布料是否在动（真实动态由交互器遥测 + 多帧画面证明）。

---

## 4. 同机位 LocomotionQA 对比（真实输入，基准目录 `Saved/LocomotionQA/baseline_20261222_135410/`）

> 真实输入经官方 MCP `ApplyInput` 注入 W/S/A/D/LeftShift/Space/C/H/滚轮；同 QA 机位 `(-68800,21200)`、同跟随相机/轮滚缩放/临时 TargetOffset Z=18、同主光。第一次在 `review_hero_next.py` 之后同 PIE 跑的候选（`candidate_20261222_141305`）因 review 探针未恢复相机 socket/lag/collision（起始检查 FAIL 1 项）**作废不作为对比**；随后经官方 `stop_pie/start_pie` 两次重进干净 PIE 得到有效结果：
> - 默认原装布料：`Saved/LocomotionQA/clothpass01_20261222_141633/`（采集 23/23 + 分析全 PASS，summary **58/58 PASS**）
> - 推荐临时调参：`Saved/LocomotionQA/clothpass01_tuned_20261222_143126/`（采集 23/23 + 分析全 PASS，summary **58/58 PASS**）
> - 基准：归档 summary 93/93 PASS（含旧补丁记录）；更新后工具对其副本重析 PASS。同口径对比 JSON 分别在各候选目录 `compare_to_baseline_20261222_135410.json`，汇总另存 `Saved/ClothPass01/tuning_summary.json`。

### 4.1 三档帧时（`t.MaxFPS` 仅内存，结束恢复 30；无截图独立回放）
| 配置 | cap30 帧时/折算 FPS | cap60 帧时/折算 FPS | 不限帧率 帧时/折算 FPS | 备注 |
|---|---:|---:|---:|---|
| 基准（无布料） | 33.3335ms / **30.00** | 16.6799ms / **59.95** | 13.8753ms / **72.07** | game 15.51/13.31/13.78ms；GPU 7.24/7.24/7.28ms |
| 原装布料（默认参数） | 33.3990ms / **29.94** | 22.2983ms / **44.85** | 21.5262ms / **46.46** | 运行时 4 iter@30fps，sim≈8.43ms；game 17.80/15.86/15.84ms；render 15.19/11.73/12.20ms；GPU 7.37/7.34/7.35ms |
| **推荐临时调参** | 33.3404ms / **29.99** | 20.6148ms / **48.51** | 17.9346ms / **55.76** | 运行时 2 iter@30fps，sim≈5.60ms；game 17.17/17.19/15.02ms；render 16.00/13.84/13.12ms；GPU 7.36/7.28/7.31ms |

- 30fps 目标（旧低配文档目标）在推荐值下保持 29.99fps；cap60 推荐值比原装 +3.66fps；不限帧率 +9.30fps，但仍比无布料基准低 16.31fps（+4.06ms/帧）。GPU 时间基本不变，增量主要来自 CPU 布料求解/任务等待与部分 render；无显存崩溃/掉驱动/错误日志。
- 三档下推荐值步态仍正确（速度 435cm/s；cadence 约 198–202 steps/min、步长约 129–131cm），`HERO_BUILD ... cloth_disabled=0` 与配置一致。

### 4.2 衣摆骨-腿指标与穿模观察（辅助，最终以真帧为准）
- 骨-腿最小距离（`hemLegMinDistCm`，cm，越大仅表示骨距更远，不等同布面）推荐值 vs 基准：jog_back 0.88→1.97、jog_side_R 1.41→3.04、jog_front 0.83→0.88、jog_side_L 1.48→1.46、crouch_walk_back 1.64→3.37、sprint_back 2.80→2.66、sprint_front 4.56→3.32（冲刺差异主要来自步态采样相位变化，不足以单独定性）。
- 实看多帧（`contact_sheets/hem_*.jpg`、`sheet_*.jpg` 与原始 `screenshots/`，已看正/背/两侧走跑、冲刺正背、蹲行、90°/180° 急转、跳落及 idle/HUD/逆光）：
  - **原装布料（默认）**：慢跑左侧 `hem_jog_side_L` #03–#08 裙片被甩成三角尖刺/翻折、整段大腿与裤管外露；正面 `hem_jog_front` #03–#10 裙片像条状物横向飞散、前片整片掀开露出整条裤腿；冲刺正/背 `hem_sprint_*` 大片外翻、拖尾拉尖；背/侧多帧出现“片状分离”观感；蹲行/转身/落地较稳但体积感夸张。视觉上比无布料基准（刚性筒裙穿腿） Motion 更丰富，但**新引入明显翻折/拉伸尖刺，不能判定为通过**。
  - **推荐临时调参（Drag/Lift=0 + Damping0.12 + Iter1）**：`hem_jog_side_L` 裙摆自然垂坠并包裹大腿/膝部，不再出现尖刺乱飞；`hem_jog_side_R/back` 连贯流动，后摆抬脚时鞋底从下摆开衩露出；`hem_jog_front` 前片垂坠、迈步时开衩打开露裤腿；`hem_sprint_front` #03 前片自然包住前腿、后续侧片向后飘但不成尖刺；`hem_sprint_back` 后片随摆腿张开、鞋底可见，无尖刺；`hem_crouch_walk_back` 裙摆随步态小幅摆动、腿在开衩处可见；`sheet_turn_90/180` 转身裙摆摆动自然；`sheet_jump` 滞空/落地裙摆收拢无拉伸尖刺；idle/HUD 外观与材质无回归（脸/发/护臂/武器正常；逆光仍与基准同类偏暗，属未动的照明项）。
  - 结论：推荐临时值**解决/显著减轻**原装布料的乱飞、翻折尖刺与过度气动掀开；**仍存在**前跑/冲刺前开衩露裤腿、后摆抬脚露鞋底、疾跑极薄片拖尾略尖的问题（详见 §6）。

---

## 5. 原因分析与临时调参试验记录（官方 MCP 运行时交互器，不改资产/源码）

### 5.1 根因
1. **气动 Drag/Lift 过高（主视觉根因）**：离线有效参数 `Drag={Low:0.035,High:1}`、`Lift={Low:0.035,High:1}`（无 Drag/Lift 权重图，仅 Low 生效）、`AirDensity=1.225 kg/m³`、`LinearVelocityScale=0.75`、`AnimDriveStiffness={0.4,1.0}`、`Tether={1,1}`、`CollisionThickness=3`、无自碰撞。在 435–810 cm/s 相对风速下，长袍薄条/前片受到较强气动拖拽+升力，叠加腿部胶囊顶推，产生外翻尖刺与整片掀开。将 Drag/Lift 置 0（其余不变）后视觉立即从“尖刺乱飞”变为自然垂坠，证明气动是主导因素；腿部碰撞/重力/惯性仍让裙子真实让腿、停步回摆（不是假关闭）。
2. **性能根因**：时间相关迭代使 `IterationCount=2` 在 30fps 升为 4 次（60fps 为 2 次），1871 动态粒子 + 23 collider + CCD + 5× cloth deformer 映射，实测 `simulation_time` 约 8.4ms@30fps；cap30 被帧上限掩盖仍 30fps，但 cap60/不限帧率下降。
3. **模型/参数固有残留**：长袍前片本身有开衩/薄片结构，前摆大腿抬起时胶囊会把前片向两侧推；3cm 碰撞厚度+单层无自碰撞使前片难始终闭合遮腿；后摆抬脚必然从后下摆露出；更高迭代/更硬动画驱动虽可能压住掀开，但会与碰撞对抗并可能回归穿腿/刚性。

### 5.2 已实测组合（均为每实例 `UChaosClothingInteractor` / `UClothingSimulationInteractor` 队列命令，命令于下次 Sync 生效、退出 PIE 即消失）
| 组合 | 关键命令/值 | 交互器遥测（30fps） | 视觉结论（同机位截图/表） | 聚焦帧时（cap30/60/0） | 证据目录 |
|---|---|---|---|---|---|
| 原装默认 | 资产原值 | iter 4，sim≈8.4ms | 尖刺乱飞/翻折/前片大掀，不合格 | 29.94 / 44.85 / 46.46 fps | `Saved/LocomotionQA/clothpass01_20261222_141633`；`Saved/ResidentReview/cloth_pass01_review_20261222`；`skirtaudit_20261222_1415` |
| `wind0` | `cloth.set_wind(drag=(0,1), lift=(0,1), air_density=1.225e-6, wind_velocity=(0,0,0), outer_drag=(0.035,1), outer_lift=(0.035,1))` | iter 4（未动迭代） | 大幅改善：侧视自然垂坠包腿，尖刺乱飞消失；正面开衩仍露裤腿 | 未测三档（只测视觉，capture 17/17 PASS） | `Saved/LocomotionQA/tune_wind0_20261222_142419/`；`Saved/ClothPass01/tune_apply_wind0.json` |
| **`wind0+damp0.12+iter1`（推荐）** | 上述 + `cloth.set_damping(damping_coefficient=0.12, local_damping_coefficient=0.0)` + `main.set_num_iterations(num_iterations=1)`；碰撞保持 `SetCollision(3,0,use_ccd=True,self=2)` | iter 2，sim≈5.60ms（新 PIE 复测 5.5965ms；刚应用 6.95ms） | 自然垂坠/包裹腿，无尖刺；残留前开衩露裤腿、后摆露鞋底 | 29.99 / **48.51** / **55.76** fps（完整新 PIE 复测；聚焦轮 29.99/50.54/48.96 有 PIE 内漂移） | `Saved/LocomotionQA/clothpass01_tuned_20261222_143126/`；`tune_wind0_damp_iter1_20261222_142648/`；`Saved/ClothPass01/tune_apply_final_preset_fresh_pie.json` |
| `wind0+damp0.12+iter1+CCD off` | 上述 + `cloth.set_collision(3.0, 0.0, use_ccd=False, 2.0)` | iter 2，sim≈2.91ms@30fps（单次读回 3.79ms，省约 1.5ms） | 聚焦图未见尖刺/新增明显穿腿，但 810cm/s 下关闭 CCD 有穿透风险，**不作为推荐** | 30.00 / **57.55** / 49.11 fps（同 PIE 聚焦轮，波动大） | `Saved/LocomotionQA/tune_noccd_20261222_142906/`；`Saved/ClothPass01/tune_apply_collision_noccd.json` |

> 局部调参运行用 `LocomotionQA --only <子集>`，`summary` 因缺阶段分析检查 FAIL 5 项属预期，采集检查均全 PASS（17/17 或 20/20）；仅作调参对比，不当作完整验收。完整验收以 `clothpass01_*` 两次全流程为准。
> 复现探针：`Saved/ClothPass01/cloth_rt.py`（仅用官方 MCP `PythonScriptingTools.execute_python`，列出/应用预设与读取遥测，不启动/停止 PIE、不改工程文件）。

### 5.3 最佳临时值（记录，供后续持久化实现）
```
# 1) 基础交互器 UChaosClothingSimulationInteractor
SetNumIterations(1)              # 资产 MaxIterationCount=10, SubdivisionCount=1 保持不变
# 2) 布料交互器 ChaosClothingInteractor（FName key 必须为 "Wuxia_Clothing_0"）
SetWind(Drag=(0.0, 1.0), Lift=(0.0, 1.0), AirDensity=1.225e-6, WindVelocity=(0,0,0),
        OuterDrag=(0.035, 1.0), OuterLift=(0.035, 1.0))
SetDamping(DampingCoefficient=0.12, LocalDampingCoefficient=0.0)
# 3) 碰撞保持原资产值：CollisionThickness=3.0, FrictionCoefficient=0.0, bUseCCD=true, SelfCollisionThickness=2.0
```
- 说明：`SetWind` 必须 6 个参数都传，否则 Python 会用函数默认值覆盖 OuterDrag/OuterLift/AirDensity；`AirDensity` 参数是旧单位 kg/cm³，1.225e-6 对应资产默认 1.225 kg/m³；OuterDrag/Lift 在 `bEnableOuterDrag/Lift=false` 下不生效，仍按原值传入避免副作用。
- 该值仅在 PIE 会话内通过官方 API 生效，**未写入 Source/Config/JSON/资产**；新 PIE 恢复原装值（`Saved/ClothPass01/tune_apply_final_preset_fresh_pie.json` 记录同一新 PIE 应用前后：迭代 4→2、sim 8.81→6.95ms）。

---

## 6. 残留问题与进一步修复细节（本阶段不越界修改）

1. **持久化最佳临时值**：需在 `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 中 `Body->RegisterComponent()` 之后（**仅在布料启用且仅玩家 Body**，不影响 GuardPass01 守卫仍禁用布料）通过官方公开 API 对每实例交互器下发上述 3 组命令（必须等 `get_clothing_interactor` 真正可用后执行/或下一 Tick 队列；通过实际 ClothingAsset 名称发现 key，不要硬编码猜测 `Wuxia_Clothing_0` 在其它实例可能变化；不要改反射类/持久布局/全局静态缓存）。这需要**先退出 PIE 再用官方 Live Coding 小范围热编译并重进 PIE 验证**，本阶段明确未做。
2. **前片开衩露裤腿/后摆露鞋底**：属透视/开衩与腿胶囊顶推的残留观感，并非原装乱飞尖刺；若要进一步改善需资产级调参或权重/碰撞体方案（例如评估前片刚度/AnimDrive 权重、碰撞厚度 2–3cm 权衡、增加前片专用碰撞/自碰撞、或调整裙片绑定），建议先接入 `Stage/Animation/SkirtAudit/Docs/CLOTH_DIAG_DRAFT.md` 的真实粒子诊断做定量穿透/间距统计，避免仅凭骨距或单帧判断。不要用隐藏腿/裁裙/吸腿等掩盖。
3. **性能进一步优化**：当前 30fps 目标可达（cap30 29.99）；若需稳定 60fps，可评估 `CCD off`（实测 cap60 57.55fps、sim省约1.5ms）但必须先用真实粒子/高速冲刺落地穿刺验证；或评估资产侧 Cloth LOD/更新率/迭代与碰撞体精简。**不建议**改系统/引擎级 CVar 或关闭整个布料。
4. **验证工具小问题（未改，仅记录）**：`review_hero_next.py` 日志切片起点晚于 BeginPlay（4 个日志类检查假阴性）、`AlwaysTickPose` 大小写敏感、fall 采样时机偶发错过；`gait_probe.py` 同类日志切片缺 `HERO_BUILD`。这些不影响运行时遥测/画面结论，但后续可改为读取本次 PIE 完整会话日志、枚举检查忽略大小写、轮询等待 fall 状态。
5. **基准/候选检查项数量差异**：归档 baseline summary 93/93（含 `baselineSummaryPatch` 与重复分析条目）；新跑 `clothpass01_*` summary 为 58/58 唯一检查全 PASS（23 采集 + 35 分析）；`--compare` 两者均显示 PASS。

---

## 7. 离线复核、文件清单与最终状态

- 离线复核：
  - `python Tools\SkirtAudit\verify_skirtaudit.py --report Saved\ClothPass01\installed_verify_report.json` → **89/89 PASS**。
  - `python Tools\HeroNext\verify_hero_next.py` → **268/268 PASS**（含真实资产证据、生成器/补丁/安装器沙箱）。
  - `python -m py_compile Tools/LocomotionQA/locomotion_qa.py Tools/LocomotionQA/qa_analysis.py Tools/HeroNext/build_hero_next.py Tools/HeroNext/verify_hero_next.py Tools/HeroNext/review_hero_next.py` → PASS。
  - `Saved/ClothPass01/post_write_verification.json`：写入后 13 个动作文件哈希登记、controls/目录树哈希与写前 `backup_manifest.json` 全一致、`rollback.py --dry-run` 预检通过（未实际回退）。
- 代码/文档写入清单（相对工程根）：
  - 修改：`Content/Data/threebody-hero-next.json`、`Tools/HeroNext/{build,verify,review}_hero_next.py`、`Tools/LocomotionQA/{locomotion_qa.py,qa_analysis.py,README.md}`。
  - 新增：`Tools/SkirtAudit/{uasset_cloth,gait_probe,install_skirtaudit,verify_skirtaudit}.py`（`verify_skirtaudit.py` 含 installed 模式路径修正）、`docs/UE5/SKIRTAUDIT.md`、`docs/UE5/CLOTH_PASS01.md`。
- 运行证据（不删，可回溯）：
  - `Saved/ClothPass01/`（备份/回退/演练/调参探针与摘要/各阶段报告/完整日志 HERO 行）
  - `Saved/ResidentReview/cloth_pass01_review_20261222/`、`Saved/ResidentReview/skirtaudit_20261222_1415/`
  - `Saved/LocomotionQA/clothpass01_20261222_141633/`（原装默认布料完整复测）、`clothpass01_tuned_20261222_143126/`（推荐临时值完整复测）、`tune_wind0_20261222_142419/`、`tune_wind0_damp_iter1_20261222_142648/`、`tune_noccd_20261222_142906/`、`candidate_20261222_141305/`（作废：同 PIE 接 review 后相机状态不同）
  - `Saved/ResidentReview/pie/start_20261222_141104.json`、`start_20261222_141623.json`、`start_20261222_143110.json`、`stop_20261222_141617.json`、`stop_20261222_143101.json`、`stop_20261222_143702.json`
- 最终状态：PIE 已通过官方 `EditorAppToolset.StopPIE` 退出；`status.py --expected-pid 11876 --json` 确认 `editorPid=11876`、`engineVersion=5.9.0-61469031`、`pieRunning=false`、`pieWorldCount=0`。全程未关闭/重启编辑器、未启动任何独立 UE/游戏窗口、未编译/Live Coding、未改动动画/照明/C++/`/Game/Guard` 原包/系统参数、未执行 git 清理或提交。
