# 朝歌卫士 Pass01：Chinese Ancient Guard 持久接入与实机验收

> 日期：2026-12-22（本机时间）
> 工程：`E:\Projects\ThreeBody`（UE `5.9.0-61469031`，PID **11292** 常驻，未重启）
> 结论先行：**已将已安装 `/Game/Guard` 的 Chinese Ancient Guard 以数据驱动 + 非反射 C++ `.inl` 方式持久接入主工程，作为朝歌王宫洞门（关隘/城门）双卫士；不改 Bo、周文王身份，不改 A–B 原著主线，不改 UCLASS 布局/头文件/Config/`.uproject`/`Build.cs`，未保存或新建任何资产。** 最终 Selected Viewport PIE 验收 **54/54 全部通过**；最终 PIE 已官方退出，编辑器 PID 11292 保持常驻（Responding=True，无 PIE）。

---

## 1. 策划定位与不进入 A–B 原著剧情

- 策划案里朝歌后期存在“甲士/王宫守卫/守殿干仓守卫”群体性 NPC；本包为成品古风男性守卫（衣甲、佩剑材质槽、Groom 束发、51 个 ARKit 风格 Morph、裙摆与武器附加骨骼）。
- 本轮把守卫放在 **G 王宫洞门外的前平台两侧**，角色名 `GuardGateL` / `GuardGateR`（王宫洞门卫士·左 / ·右），只作为朝歌城门/关隘守卫，不替换 Bo（`Bo_UE_Optimized_Low`）与周文王，不进入 A–B 荒原/枯树主线情节，也不修改海人。
- **专属验收预览**：任意时刻按 **G** 进入/退出朝歌卫士验收相机（独立 `ACameraActor`，退出恢复原视角目标与主角位置）；预览中按 **F** 循环 `待机 → 巡行 → 疾行 → 戒备劈斩`。预览相机与补光只在 G 预览时激活，不改变主线状态/天象/日志/交互。
- 站位由真实洞门几何与主金线数据离线校验：门前平台顶面 `z=37.88 m`，`depth=2.35 m, lateral=±4.30 m`；距金线分别为 **1.50 m / 5.99 m**，距纣王约 8.34 m，距 G 出生点约 6.2 m；不挡主路线。守卫无碰撞代理，不影响玩法碰撞。

---

## 2. 持久实现（仅代码/数据，非一次性 PIE 摆放）

| 项目 | 路径 | 说明 |
|---|---|---|
| 运行时实现 | `Source/ThreeBody/ThreeBodyGuardPass01.inl` | 仅由 `ThreeBodyWorldDirector.cpp` 包含；普通命名空间 + 结构，无 `UCLASS/USTRUCT/UPROPERTY/UFUNCTION/GENERATED_BODY`，不参与 UHT |
| 挂接点 | `Source/ThreeBody/ThreeBodyWorldDirector.cpp` | 仅函数体内 4 行挂接：`BuildWorld` 开始 `ResetDirector(this)`，末尾 `Build(this)`；`UpdateVisuals` 中 `Tick(this, Time, DeltaTime, FocusCm)`；无头文件改动 |
| 运行配置 | `Content/Data/threebody-guard-pass01.json` | 4,971 B；由生成器从真实地形/洞门/世界数据确定性生成 |
| 生成器 | `Tools/GuardPass01/build_guard_pass01.py` | 计算站位、净空、预览相机、补光；校验资产存在/预算/禁用依赖 |
| 离线校验 | `Tools/GuardPass01/verify_guard_pass01.py` | **80/80 通过**（配置/资源/站位/性能开关/无反射改动/无禁用资源） |
| 实机验收 | `Tools/GuardPass01/review_guard_pass01.py` | 官方 MCP only；产出 summary.json、frame_timings.json、15 张截图 |

### 2.1 轻量资产装配（仅 12 个主选引用，约 59.91 MiB 序列化体量）

- 只用：`SKM_Quinn_Simple`（隐藏演示源）、`SK_Guard`（身体）、`SK_Guard_Head`（头部）、`ABP_Guard_C`（动画蓝图）、`GRM_Guard1/2` + `GRM_Guard1/2_Binding`（两套 Groom 头发）、`MM_Idle`、`MF_Unarmed_Walk_Fwd`、`MF_Unarmed_Jog_Fwd`、`MM_Attack_01`；可选回退源 `SKM_Manny_Simple`（主源不可用时才加载）。
- **未引用/未加载**：`BP_Guard`（含示例相机/输入/`ABP_Unarmed`）、`ABP_Unarmed`、Demo `Input`、`Rigs`（`CR_Mannequin_Body` 等）、`LevelPrototyping`、`OverView` 示例地图与包内任何 `.fbx`。
- 身体/头部直接使用网格自带 `MI_Guard_*` 材质；未新建或修改 `/Game/Guard` 下任何资产。
- 预览补光 `GuardPreviewFillLight` 是运行时 `UPointLightComponent`（无阴影，仅 G 预览时 intensity=950 / radius=1400 cm，退出即归零，不保存资产）。

### 2.2 动画、头身、头发、表情与物理

- **避免 T 姿假人**：隐藏源组件 `SKM_Quinn_Simple` 播放示例序列，守卫本体挂在源组件下，使用 `ABP_Guard_C` 的 `ParentSkeletalMeshComponent` 模式原地重定向；`SK_Guard` 与 `SK_Guard_Head` 共用 `SKEL_Guard`（152 骨）。源组件 `AlwaysTickPoseAndRefreshBones` + `SetHiddenInGame(true)`，不渲染。
- **头身贴合**：`SK_Guard_Head` 通过 `SetLeaderPoseComponent(Body, true, true)` 跟随身体，保留头网格自带 6 个材质槽（头/牙/眼/睫毛/泪液/遮蔽）；头部独立 tick 以刷新 Morph。
- **头发**：`GRM_Guard1/2` 通过反射创建 `UGroomComponent`，挂到 `GuardHead` 并绑定 `GRM_Guard1/2_Binding`；不添加 `HairStrandsCore` 到 `Build.cs`（避免重启与模块改动）。在注册前设置 `SimulationSettings.bOverrideSettings=true` + `SolverSettings.bEnableSimulation=false`，**真正关闭头发模拟**并消除 `LogHairStrands` override 警告；Groom 不投影。
- **表情**：自动解析 8 个 Morph（实际资产名为 `EyeBlinkLeft/Right`、`BrowDownLeft/Right`、`EyeSquintLeft/Right`、`MouthPressLeft/Right`，头网格共 51 Morph，`EXPR_SETUP resolved=8/8`）；待机轻微警觉眉/眯眼/抿唇，攻击动作表情增益 2.65 倍，5.2 s 周期眨眼（0.14 s），日志记录 `EXPR_STATE`/`EXPR_BLINK`。
- **布料/多余模拟**：`SK_Guard` 的 ChaosCloth 关闭（`bAllowClothActors=false; bDisableClothSimulation=true`）；无刚体/物理/碰撞/重力代理；Groom 模拟关闭；源网格不渲染。
- **单 LOD 事实**：包内 `SK_Guard` 与 `SK_Guard_Head` 实测 `lods=1`（仅 LOD0）；配置请求 `body_forced_lod=2` / `head_forced_lod=2` 会被运行时钳制为 `forced=1`（LOD0）。已在配置 `truth`、日志与校验中如实记录，不声称已做 LOD1 减面。
- **按需加载/懒加载**：
  - `BuildWorld` 只创建空根 `GuardGateL_Root` / `GuardGateR_Root`；A/B 等远处仅输出 `DEFERRED_LOAD`，不加载任何 `/Game/Guard` 资产。
  - 距任一守卫或相机 ≤14,000 cm，或按 G 进入预览时才 `EnsureSharedAssets`（共享资产一次加载）；待机序列先加载，`walk/jog/attack` 在 F 切换时逐条加载（`ANIM_LOAD` 日志）。
  - 守卫离主角/相机 >14,000 cm 时根隐藏、Body/Source/Head/Groom 停 tick（回归 PIE 中 A–B 全程 `LOAD_BEGIN=0 / LOAD_TRIGGER=0`）。
  - `FWorldDelegates::OnWorldCleanup` 在 PIE 结束时清理运行时表与 `FGCObject` 引用，不残留跨 PIE 资产引用。

### 2.3 首次加载耗时与改善后的行为

- 本机**首次**在 PIE 触发 G（编辑器从未渲染/构建过该包）：`LOAD_BEGIN → LOAD_SHARED` **elapsed_ms=34,431.7 ms**。日志定位为一次性派生数据/网格/贴图构建：
  - `SKM_Quinn_Simple` 构建 13.02 s（含 LOD 生成）；
  - `SK_Guard` 构建 6.18 s；`SK_Guard_Head` 构建 3.28 s；
  - 2K/8K 贴图压缩构建约 10 s（如 `T_Guard_Head_N` / `T_Guard_Head_SRMF` 8192×8192，`T_Guard_*` 2048×2048）；随后首次渲染 35 个 shader（平均 1.75 s、最长 8.9 s，耗时约 16 s 窗口）。
- 派生数据落入项目 LowSpec DDC 后，**同一编辑器后续新 PIE** 实测 `LOAD_SHARED elapsed_ms=0.2 ms`，按 G 到预览就绪 **0.185–0.214 s**（同一进程/包缓存热；冷进程但 DDC 热未重启编辑器验证，未做重启编辑器实验）。
- 只针对这 12 个主选资产按需加载，未加载示例关卡/整包 253 个文件；未调用 Fab 安装或加载全包（本轮不触碰 Epic 启动器）。

---

## 3. 实机验收结果（最终 Selected Viewport PIE）

- 官方 MCP：`Tools/ResidentReview/livecoding_compile.py --expected-pid 11292` 最终编译成功（`compile_20261222_025002.json`，75.25 s，Result: Success；此前前一轮成功 `compile_20261222_023541.json`）。编译后编辑器 PID 保持 11292。
- 最终验收目录：`Saved/ResidentReview/guard_pass01_20261222_025554/`
  - `summary.json`：**PASS passed=54 failed=0**，`completedAt=2026-12-22T02:56:21`
  - `frame_timings.json`
  - `screenshots/` 15 张 1280×772 PNG（详见 §3.3）
- 验收期间同一 PIE 内完成：A 基线（懒加载）→ G 触发 → 组件/骨骼/动画/表情/头发核验 → 待机与动作截图 → 帧耗时采样 → 退出恢复 → 缓存重入。

### 3.1 组件与动画实测

| 检查项 | 实测结果（两卫士一致） |
|---|---|
| 初始 A 状态 | 仅有 `GuardGateL_Root/GuardGateR_Root`；无 Body/Groom；`DEFERRED_LOAD dist_cm=67493 radius=14000 assets_loaded=0` |
| G 触发 | 预览相机 `CameraActor_0`（tag `ThreeBodyGuardPass01Preview`），PC ViewTarget 切换成功；就绪 0.185–0.214 s（热） |
| 源网格 | `/Game/Guard/Demo/.../SKM_Quinn_Simple`，89 骨，`visible=false`，`AlwaysTickPoseAndRefreshBones` |
| 身体 | `/Game/Guard/Characters/Guard/SK_Guard`，152 骨，1 LOD，`force_lod=1`；`anim_inst=/Game/Guard/Blueprints/ABP_Guard.ABP_Guard_C`；`disable_cloth_simulation=true`、`allow_cloth_actors=false` |
| 头部 | `/Game/Guard/Characters/Guard/SK_Guard_Head`，152 骨，51 Morph，6 材质槽；`leader_pose=GuardGate*_Body` |
| Groom | `GRM_Guard1`+`GRM_Guard1_Binding`、`GRM_Guard2`+`GRM_Guard2_Binding`；均挂在 `GuardGate*_Head`、可见；无 `[Groom] ... override` 警告 |
| 非 T 姿 | 双手间距 58.2–60.2 cm；双手平均高度低于头骨 75.5–75.8 cm；头骨高于脚 160.5 cm；两卫士 0.55 s 姿态位移 1.4–3.2 cm |
| 源动画推进 | 0.55 s 内源 `get_position()` 推进 0.5668 s；`ANIM_LOAD` 依次加载 idle(7.57s)/walk(1.50s)/jog(1.77s)/attack(1.00s) |
| 动作差异 | walk 与 attack 手骨位置差 **32.86 cm**；F 循环及 attack 攻击表情日志命中 |
| 表情 | `EXPR_SETUP resolved=8/8`；`EXPR_STATE` 记录 idle/attack 权重；`EXPR_BLINK` 命中（blink≈0.95） |
| 预览补光 | `PREVIEW_FILL ... intensity=950 radius_cm=1400 shadows=0`；退出后归零 |
| 退出恢复 | PC ViewTarget 恢复 `ThreeBodyCharacter_0`；主角位置 `[-70400,20400,1291.29]` 前后完全一致；两卫士 `root_visible=false`、Body tick=false |
| 缓存重入 | 再次按 G 预览恢复，日志 `LOAD_BEGIN` 计数仍为 **1**（无重复加载） |

### 3.2 性能（LowSpec 30 FPS 上限，官方 `PerfToolset.StatsToolset.GetFrameTimings`，30 样本×0.05s）

| 场景 | frameMs mean / P50 / P95 / Max | gameThread P50/P95 | render P50/P95 | GPU P50/P95 |
|---|---:|---:|---:|---:|
| 预览待机（补光+双卫士+Groom+两套绑定） | 41.08 / **33.3335** / **33.3335** / 265.72 | 16.88 / 25.41 | 15.30 / 20.64 | 7.91 / **8.73** |
| 四动作全部加载后待机 | 41.26 / **33.3335** / **33.3906** / 270.94 | 15.00 / 17.86 | 14.98 / 18.21 | 8.03 / **8.52** |

- 30 FPS 上限下 P50/P95 稳定 33.33 ms；GPU P95 8.52–8.73 ms，render P95 18.2–20.6 ms，余量充足。
- 透明度限制：两轮采样各出现 1 个 265–271 ms 单帧尖峰（均在首样本，gameThread 242–246 ms），导致 mean 略高；P50/P95 不受影响，尖峰未最终归因（可能为采样调用首帧/MCP 交互或一次性同步），原始数据见 `frame_timings.json`，后续长时压测可复查。
- 仅 1 级 LOD，性能优势来自懒加载、远距停 tick、关布料/Groom 模拟、Groom 不投影与低灯光开销（1 个无阴影点光仅预览）。

### 3.3 截图证据（全部官方 `SceneCaptureGameViewport`，1280×772）

目录：`Saved/ResidentReview/guard_pass01_20261222_025554/screenshots/`

| 文件 | 字节 | SHA-256 前 16 | 内容 |
|---|---:|---|---|
| `00_A_default_deferred.png` | 1,405,877 | `4709d2c00c32485f` | A 点默认画面（守卫未加载，Bo/文王/主线正常） |
| `01_overview_idle_clean.png` | 821,469 | `5defbe0a8b1b5f95` | 洞门双卫士待机总览（无 HUD、无旗杆遮挡、左右完整入画） |
| `02_closeup_idle_face_L.png` | 852,918 | `f110529758b31953` | 左卫士面部/瞳孔/眉/领口近景（主光侧） |
| `03_closeup_idle_hair_side_L.png` | 1,037,996 | `6b187cb4be25b978` | 左卫士侧发/束发/鬓角/耳部近景 |
| `04_closeup_idle_body_full_L.png` | 876,665 | `8996868ab7f2a6e4` | 左卫士全身（头到靴、衣甲层次、佩剑、自然站姿与投影） |
| `02b_closeup_idle_face_R_fill.png` | 774,106 | `ec5e4e5a6b9dcb85` | 右卫士（背光侧）面部近景，验证预览补光后仍可读 |
| `04b_closeup_idle_body_full_R_fill.png` | 911,155 | `274fb800c34cb4ac` | 右卫士全身（正面偏中机位，避开旗杆，补光可读） |
| `05_action_walk_overview.png` | 813,511 | `3edd7b5f896fc776` | F 巡行（双卫士行走重定向） |
| `05_action_jog_overview.png` | 817,114 | `dc367edb8acb2faf` | F 疾行 |
| `05_action_attack_overview.png` | 820,586 | `1b23ce8136f498a3` | F 戒备劈斩总览 |
| `06_action_attack_face_L.png` | 735,848 | `a7b995764e21230c` | 攻击动作中面部近景（表情增益） |
| `07_action_attack_body_L.png` | 872,645 | `fc46f43485317c63` | 攻击动作全身动态 |
| `08_overview_idle_after_actions.png` | 818,028 | `f90909f69e11b37b` | 动作循环回待机总览 |
| `09_exit_return_hero_view.png` | 1,409,749 | `abbbf1b280bda8b7` | G 退出后恢复 A 点第三人称+HUD |
| `10_preview_reenter_cached.png` | 871,893 | `75f6991bc17d6630` | 退出后再次 G 缓存重入预览 |

### 3.4 目检修复记录（肉眼问题 → 修复）

1. **首次截图黑/白模型**：拍照时新材质 shader 尚未编译完（18:41:59 才完成 35 个 shader）；等待/缓存后复拍确认实际黑发、肤色、暗纹衣甲与眼部细节正常。最终 DDC/着色器已缓存，验收流程无黑模。
2. **总览边缘裁切/旗杆遮挡**：初始 FOV78 左右卫士贴边；FOV90/3 个偏移机位后左卫士被 depth=5 m、lateral=+3.0 m 旗杆挡住；最终中轴预览相机（depth 8.55 m，FOV94，target depth 2.35 m）对称避开两根旗杆，左右卫士完整入画（`01_overview_idle_clean.png`）。
3. **右卫士背光过暗**：主光为卫士右侧/后方，正面背光；新增**仅预览**无阴影暖色补光（950/1400 cm，位置偏右卫士侧），提高右卫士脸部与全身可读性（`02b`、`04b`），左卫士保持主光侧自然光。预览退出补光归零，不影响主线。
4. **右卫士全身镜头被旗杆挡**：改用平台中心偏右机位（depth 4.30 m / lateral -0.80 m，FOV52），避开旗杆（`04b_closeup_idle_body_full_R_fill.png`）。
5. **Groom override 警告**：初版 `SetEnableSimulation(false)` 因未设置 `bOverrideSettings` 仅产生警告未生效；最终在注册前通过反射写入 `SimulationSettings.bOverrideSettings=true` + `SolverSettings.bEnableSimulation=false`，无警告、真正无毛发模拟日志命中。
6. **单 LOD 误述**：初版配置文档写“LOD1”，实测网格仅 1 LOD；已修正为请求 2 钳制到 1，并保留事实日志 `lods=1 forced=1`。
7. **表情/头身**：头部 LeaderPose + 8 Morph 生效，近景无错位/裂缝；侧发与耳/颈贴合自然；无 T 姿（双手垂放身侧约 58–60 cm 间距）。

---

## 4. 主线、Bo/文王与 C# 回归

在守卫最终验收后，官方停止并重开全新 PIE（A 点）执行既有回归，未触发任何守卫加载：

- **日志**：`FireBridge: UnrealSharp C# 营火规则已接管（类 /Script/UnrealSharp.ThreeBodyFireRulesBridge_C）`、`ThreeBodyFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low`；本 PIE 守卫仅 `BUILD`/`GUARD_PLACED`/`DEFERRED_LOAD`，`LOAD_BEGIN=0 / LOAD_TRIGGER=0 / LOAD_SHARED=0`。
- **`capture_acceptance.py --expected-pid 11292`** → `Saved/ResidentReview/acceptance_20261222_025651/`：
  - 三机位 1280×772：`01_A_third_person.png`（1,405,644 B，mean 33.33 ms，定位误差 1.44 cm）、`02_wenwang_crates.png`（1,426,293 B，33.33 ms，1.46 cm）、`03_B_fire_scene.png`（1,416,114 B，33.33 ms，1.75 cm），均 P95 33.33 ms。
- **`interaction_probe.py --expected-pid 11292`** → `Saved/ResidentReview/interaction_20261222_025709/`：
  - 木箱 5 次 E：`handledTicks=[1,1,1,1,1]`；周文王/Bo 对话后移动 868.1 / 1015.6 cm；按 W 后主角 369.0 cm、文王 319.9 cm、Bo 450.7 cm，跟随距 606.7 cm；
  - 营火 6 次 E（3 捆碎柴 + 3 次打火）`handledTicks=[1,1,1,1,1,1]`；日志依次记录 3 捆碎柴/两次火星/第三次点燃；`newJournalLines=7`（C# 规则路径全程接管）。
- 最终 PIE 官方 `StopPIE`（`stop_20261222_025904.json`）：`PIE stopped; editor still alive: PID 11292`；`status.py --expected-pid 11292`：`pie_running=False (pie_worlds=0)`，仅 Editor 世界 `/Engine/Maps/Entry`；进程 PID 11292 `Responding=True`，WorkingSet≈2,984 MB；最终状态记录 `Saved/ResidentReview/guard_pass01_final_state.json`。

---

## 5. 复现步骤（全部官方 MCP，同一编辑器 PID 11292）

在 `E:\Projects\ThreeBody` 下：

```powershell
# 0) 生成/校验配置（离线）
python -B Tools\GuardPass01\build_guard_pass01.py
python -B Tools\GuardPass01\verify_guard_pass01.py

# 1) 只读状态（非 PIE 时才能编译）
python -B Tools\ResidentReview\status.py --expected-pid 11292
# 若 PIE 活跃先退出：
python -B Tools\ResidentReview\stop_pie.py --expected-pid 11292

# 2) Live Coding（仅在改了 inl/cpp 后需要；本机 PCH 较慢，可能需数分钟）
python -B Tools\ResidentReview\livecoding_compile.py --expected-pid 11292 --ready-wait 10 --timeout 2400

# 3) 内嵌 Selected Viewport PIE
python -B Tools\ResidentReview\start_pie.py --expected-pid 11292
# 4) 守卫验收（A 基线→G→组件/表情/动作/性能/退出→缓存重入）
python -B Tools\GuardPass01\review_guard_pass01.py --expected-pid 11292
# 5) 主线回归（可选，建议新 PIE）
python -B Tools\ResidentReview\stop_pie.py --expected-pid 11292
python -B Tools\ResidentReview\start_pie.py --expected-pid 11292
python -B Tools\ResidentReview\capture_acceptance.py --expected-pid 11292
python -B Tools\ResidentReview\interaction_probe.py --expected-pid 11292
# 6) 退出 PIE，保留编辑器常驻
python -B Tools\ResidentReview\stop_pie.py --expected-pid 11292
python -B Tools\ResidentReview\status.py --expected-pid 11292
```

- 游戏内只读验收：在 PIE 中按 **G** 进入/退出预览，预览中按 **F** 切换动作；不改变主线状态；普通流程到达 G 附近自动加载，A–B 不加载。
- `review_guard_pass01.py` 仅通过官方 `ResidentMcpClient` 校验 PID 11292、`IsPIERunning`、`ListWorlds`、`CaptureGameViewport`、`PerfToolset` 与 `PythonScriptingTools`；不会启动/停止 PIE，不会开独立窗口或重启编辑器。

---

## 6. 改动文件与证据清单

**新增/修改（均通过官方 MCP/Live Coding，无 git 提交/清理）：**

| 路径 | 字节 | SHA-256 前 16 | 说明 |
|---|---:|---|---|
| `Source/ThreeBody/ThreeBodyGuardPass01.inl` | 53,535 | `a7839fa718bb444e` | 运行时实现（非反射） |
| `Source/ThreeBody/ThreeBodyWorldDirector.cpp` | 79,213 | `68ac9e51fa23f9b6` | 挂接 Reset/Build/Tick（仅函数体） |
| `Content/Data/threebody-guard-pass01.json` | 4,971 | `bed6d96c505e0e97` | 数据配置 |
| `Tools/GuardPass01/build_guard_pass01.py` | 12,739 | `72f98e3d5f54a72b` | 离线生成器 |
| `Tools/GuardPass01/review_guard_pass01.py` | 37,560 | `c6d2430cf760d2ed` | PIE 验收脚本 |
| `Tools/GuardPass01/verify_guard_pass01.py` | 8,347 | `96a65c1263251f5f` | 离线校验（80/80） |
| `docs/UE5/GUARD_PASS01.md` | — | — | 本文档 |

**证据文件：**
- 最终守卫验收：`Saved/ResidentReview/guard_pass01_20261222_025554/summary.json`、`frame_timings.json`、`screenshots/*.png`（15 张）
- 最终状态：`Saved/ResidentReview/guard_pass01_final_state.json`
- 主线回归：`Saved/ResidentReview/acceptance_20261222_025651/summary.json`、`Saved/ResidentReview/interaction_20261222_025709/summary.json`
- Live Coding：`Saved/ResidentReview/hot_reload/compile_20261222_025002.json`（成功 75.25 s）、`compile_20261222_023541.json`（成功 247.25 s）；过程失败记录 `compile_20261222_021524/023205/023435.json`（头文件路径/JSON 指针/TMap 重载，均已修复）
- PIE 启停：`Saved/ResidentReview/pie/start_20261222_025547.json`、`stop_20261222_025544.json`、`start_20261222_025644.json`、`stop_20261222_025904.json` 等
- 日志：`Saved/Logs/ThreeBody.log`

**未改动**：`/Game/Guard` 任何资产文件、`Tools/OpenEditor.ps1`、`Config/`、`ThreeBody.uproject`、`Source/ThreeBody/ThreeBody.Build.cs`、所有 UCLASS 头文件布局/反射声明、`Source/ThreeBody` 其他既有逻辑、`Script/`、C# 源码；未新增插件、未改引擎、未保存/新建资产、未调用 Fab/Epic 启动器、未操作桌面输入、未 `git commit`/`git clean`。

---

## 7. 已知限制与后续建议

1. **单 LOD**：`SK_Guard`/`SK_Guard_Head` 资产只有 LOD0；`forced=1` 为实际可用唯一档。若要进一步降面/群演，需要在离线管线派生低模 LOD 资产（本轮不修改资产）；目前靠懒加载、远距停 tick、单帧 2 个可见实例、关布料/Groom 模拟与 Groom 阴影控制开销。
2. **首次冷加载 34.4 s** 来自首次网格/贴图 DDC 构建，后续同工程 DDC 热加载约 0.2 ms–0.2 s；若未来发行包需要完全消除首次卡顿，建议在发行预构建/烘焙阶段把 DDC 随包或把守卫负载改为异步 `FStreamableManager` 预取（本轮未改，以免引入额外流送复杂度/回归）。
3. **动画**：全部来自 Demo Mannequin 动作经 `ABP_Guard` 重定向，非守卫原生动画；待机/行走/慢跑/劈斩足够验收，但无更丰富的古风站岗/抱拳/巡夜动作。
4. **预览补光仅 G 预览**：游戏内到达 G 时右卫士仍偏背光；如希望主线内更亮，可后续考虑把补光并入场景火盆或调整守卫站位/朝向，但会改变现有洞门光影，需谨慎验收。
5. **性能尖峰**：两轮采样的首样本出现单次 265–271 ms 帧尖峰，P50/P95 与 GPU 均正常；建议后续用更长时压测排查是否与 MCP 采样/Python 调用或首次渲染同步相关。
6. **普通到达 G 的加载**：会同步触发资产加载（DDC 热后约 0.2 ms，冷首次需构建）；验收/普通游玩都按距洞门 ≤14,000 cm 触发，A–B 不触发。

---

## 8. 约束遵守说明

- 唯一常驻编辑器 PID **11292**；本轮未关闭/重启/结束/清理任何 `UnrealEditor`，未启动独立游戏/额外窗口，未强制中断进程；所有编译均在非 PIE 下通过官方 `LiveCodingToolset.CompileLiveCoding` 完成；最终 PIE 正常官方停止，编辑器保持常驻。
- 未操作 Epic 启动器（未安装/购买/领取/查询 Fab，不触碰另一会话缓存），未操作桌面输入；验收输入均走官方 MCP `InputToolset.ApplyInput` 作用于当前 PIE。
- 未 `git commit`、未做清理/删除；仅按需读取磁盘与官方 MCP 只读/PIE 验收，未改系统/引擎/插件/PID 状态。


---

## 9. Pass02 光照/构图修订（2026-12-22 04:29 最终验收）

> 详细报告、资产改动、截图与性能证据见 `docs/UE5/DARK_RUINS_PASS01.md`。

- **问题实拍定位**：`Saved/ResidentReview/guard_pass01_20261222_025554/screenshots/02b_closeup_idle_face_R_fill.png` 的背景大面积黑块为未受光的深色金字塔三角网格（`ColPyramid=0x3B4050`，`ProceduralMeshComponent_83`）与暗门体；旧版仅 1 盏 950 cd/1400 cm 预览补光，背光右卫士面部/发丝不足，且旧近景机位正对黑墙。
- **持久修复**：
  - `Source/ThreeBody/ThreeBodyGuardPass01.inl` 升级为配置驱动多灯组（`preview.lights[]`，保留旧 `fill_*` 兼容回退）：5 盏洞门局部环境灯（火盆暖光 22,000 cd/3000 cm、檐口冷天光 9,000/3600、檐口暖补 6,500/1200、左右岩壁洗墙 9,000/8,000 @1500 cm；仅 G 附近 3200 cm 或 G 预览时激活）+ 4 盏 G 预览专用灯（右主光 1,800 cd、右冷辅 900、右发丝/衣甲轮廓 850、左冷辅 900；无阴影、柔光源、零体积雾）；全部无阴影可移动点光，A–B 不创建不点亮，退出后归 0。
  - 新 G 总览机位 depth 8.15 m / 高 1.52 m / FOV 88 / 目标 depth 2.65 m；验收近景改为朝门中心一侧 3/4 机位（双面）+ 岩壁侧三分法全身位（FOV 68），新增右发丝侧景 `03b`；全程官方 Raw Capture，无后期修图。
  - 同步持久接入 Dark Ruins 极小子集（4 扫描网格、3.04 MiB、无 VT/大贴图、20 个无碰撞岩壁/岩板/碎石实例，夹道式位于金字塔平面外）作为洞门两侧近景岩壁与碎石背景（详见 `docs/UE5/DARK_RUINS_PASS01.md`）。
- **最终验收（同一 PID 11292，Selected Viewport PIE）**：
  - 守卫：`Saved/ResidentReview/guard_pass01_20261222_042914/summary.json` **PASS 55/55**、16 张截图；`preview_idle` frame mean/P50/P95 = 33.3335/33.3335/33.3335 ms，GPU P95 8.31 ms；动作全载后 P50/P95 33.3335/33.3336 ms，GPU P95 8.26 ms（单次首样本 300.9 ms 尖峰与既知 265–278 ms 同类）。
  - Dark Ruins：`Saved/ResidentReview/dark_ruins_pass01_20261222_042943/summary.json` **PASS 26/26**、4 张截图；P50/P95 33.3335/33.3336 ms，GPU P95 8.33 ms。
  - 主线回归：`acceptance_20261222_043011`（3 机位 33.33 ms、误差 ≤1.75 cm）、`interaction_20261222_043023`（木箱 5/5、同伴移动 868.1/1015.7/369.0 cm、营火 6/6、newJournalLines=7），A/B PIE 日志 `DR_LOAD_TRIGGER=0`、`ThreeBodyGuardPass01: LOAD_BEGIN=0`，C# `ThreeBodyFireRulesBridge_C` 接管、Bo `ACCEPT real_metahuman=Bo_UE_Optimized_Low` 保持。
  - 最终 PIE 已官方退出：`Saved/ResidentReview/pie/stop_20261222_043133.json`，PID 11292 Responding=True、WorkingSet≈2.54 GB、无 PIE；状态见 `Saved/ResidentReview/dark_ruins_pass01_final_state.json`。
