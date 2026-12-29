# Bo 追随者正式服饰与青铜短剑接入（Wardrobe → 真实 MetaHuman Bo）

- 日期：2026-12-21
- 工程根：`E:\Projects\ThreeBody`（`ChaogeUE5.uproject`）
- 范围：只新增服装相关 `.inl`、修改 `Source/ChaogeUE5/ChaogeWorldDirectorFollower.inl`、补充专属文档与服装导入脚本；**未改**其它 `Source/`、`Config/`、`.uproject`、`Build.cs`、C#、`Tools/`、Stage 原资产或现有 `Content/` 资产。
- 本轮约束执行情况：**未编译 UE、未启动/操作/关闭 UE、未调用官方 MCP、未动 git/系统/云服务**。编译与 Live Coding 由并行会话负责；材质导入脚本已准备好由随后常驻 UE 通过官方 MCP 执行。

## 1. 本轮落盘文件

| 文件 | 状态 | 说明 |
|---|---|---|
| `Source/ChaogeUE5/ChaogeBoWardrobe.inl` | 新增 | 从 `Stage/Characters/Wardrobe/Source/ChaogeBoWardrobe.inl` 适配而来：接入真实 Bo Body 官方骨架、分材质外扩贴合、性能控制、失败降级、统一 `LogChaoge` 日志。 |
| `Source/ChaogeUE5/ChaogeBoWardrobeData.inl` | 新增 | 与 `Stage/Characters/Wardrobe/Source/ChaogeBoWardrobeData.inl` **逐字节一致**（912,417 B；17,986 verts / 31,695 tris / 77 joint slots；SHA-256 `95daecf8aece141b...`）。 |
| `Source/ChaogeUE5/ChaogeWorldDirectorFollower.inl` | 修改 | 引入 `ChaogeBoWardrobe.inl`；把空占位钩子替换为 `TryApplyBoWardrobe`；成功后隐藏默认白 T 恤/短裤，失败保持默认服装；`ResetFollower` 先 `ChaogeWardrobe::Detach`；新增日志。 |
| `Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py` | 修改 | 保持 `py` 直接运行兼容；核对实际项目根路径，报告新增 `project_dir/stage_dir`。 |
| `Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_via_mcp.py` | 新增 | 官方 MCP `execute_python` 入口包装：按 `unreal.Paths.project_dir()` 定位并校验 `E:/Projects/ThreeBody` 下各路径，再调用原导入脚本并读取报告。 |
| `docs/UE5/WARDROBE_BO.md` | 新增 | 本说明文档。 |

未改动：`ChaogeWorldDirector.cpp`（已包含 Follower.inl）、`ChaogeGameMode.*`、`ChaogeUE5.Build.cs`、`ChaogeUE5.uproject`、`Config/`、`Stage/Characters/Wardrobe/Source/`、`Stage/Characters/Wardrobe/Assets/`、`Content/` 下任何既有资产、`Tools/`。

## 2. 接入实现（真实 Bo Body 官方骨架，非假人）

### 2.1 随动与骨架

- `BuildRealFollower` 仍加载正式 `BP_Bo_UE_Optimized_Low`，识别真实 `Body = SKM_MHC_Bo_Candidate_BodyMesh`、`Face`、默认 `Outfits = MHC_Bo_Candidate_Outfits`；`TryApplyBoWardrobe(BoActor, Body, Outfits, HookLog)` 在动画与 LOD 配置之后调用。
- `ChaogeBoWardrobe.inl` **只读**使用 `Body` 的官方 `ReferenceSkeleton`（`metahuman_base_skel`，342 骨）和实时 `GetComponentSpaceTransforms()`：
  - 启动时校验真实骨架：骨骼数 ≥100，且必须存在 `pelvis / spine_01 / spine_03 / spine_05 / neck_01 / head / clavicle_l/r / upperarm_l/r / lowerarm_l/r / hand_l/r / thigh_l/r / calf_l/r / foot_l/r`；
  - 解析数据内 77 个关节槽映射到 Bo 骨架骨索引；核心骨缺失、缺失槽 >16、数据大小/顶点权重/索引异常时 `AttachToBo` 直接失败返回 `false`；
  - 每顶点最多 4 骨线性混合蒙皮（LBS），绑定姿态逆矩阵由真实 Bo 骨架计算，不依赖代理 DNA。
- 服饰/短剑是挂在真实 `Body` 下、相对变换为单位阵的**单个 `UProceduralMeshComponent`**（1 Section / 1 Draw Call；145 个部件合并；含长袍、灰紫短斗篷+卷领、兽皮披肩、腰带/皮囊/火镰、右腰挂带鞘青铜短剑、裹缠、旧靴）。
- 不替换 `Body / Face / Outfits` 的资产引用，不新建骨架/身体/头部，不拼装假人。服饰挂载失败时只是不显示 Wardrobe 层，真实 Bo 仍保留其默认服装。
- 不参与碰撞/Overlap/物理/重力/导航；`SetCastShadow(true)`、`bUseAsyncCooking=false`、`SetBoundsScale(2.0f)`。

### 2.2 性能控制

| 项 | 默认/实现 |
|---|---|
| 更新频率 | 30 Hz（`ChaogeFollower::WardrobeUpdateRateHz = 30.0f`；Core `FTSTicker` 累加器节流） |
| 运行时调速 | `ChaogeWardrobe::SetUpdateRateHz(World, Hz)`（0 = 每 Ticker 帧，钳制 0..120） |
| 暂停 / 显隐 | `SetPaused(World, true/false)`、`SetVisible(World, true/false)`；不可见/暂停不跑 LBS，恢复强制刷新一次 |
| 自动跳过 | Leader 组件不可见时跳过蒙皮，重新可见后强制刷新 |
| 内存/分配 | 姿态矩阵缓冲 `SkinM` 与顶点/索引/UV/切线数组在初始化时分配并复用；更新循环不做动态容器分配 |
| 首帧贴合 | Attach 末尾立即执行一次 `UpdateCloth()`，避免首帧停在绑定姿态 |
| 重建清理 | `ResetFollower` 先 `ChaogeWardrobe::Detach(World)` 销毁 PMC 与 Ticker；Ticker 检测到 World/Leader/Proc 失效也会自清理 |

若需进一步降负载：把 `WardrobeUpdateRateHz` 降到 15–20，或在镜头外/冻结时调用 `ChaogeWardrobe::SetPaused(World, true)` / `SetVisible`。不要重复挂第二套（同一 World 再次 `AttachToBo` 会先替换旧运行时）。

### 2.3 贴合与防皮肤穿模

1. **隐藏默认服装**：Wardrobe 成功挂载后，`Outfits->SetVisibility(false, true)` 隐藏 Bo 自带白 T 恤/短裤，避免领口、下摆、裤脚从长袍/开衩/袖口穿出；`Body / Face / Groom` 不动。
2. **分图集分区的绑定空间法线外扩**（避免真实 Bo 皮肤从衣层穿出；青铜/深色硬件保持不变，防止短剑/扣件膨胀）：
   - 图集 4×2 分区（`v=0` 顶部）：0 Robe、1 Cloak、2 Hide、3 Leather、4 Wraps、5 Sash、6 Bronze、7 Dark。
   - 默认 `WardrobeShellOffsetCm = 1.0f` 为最大布料外扩量（cm），实际外扩 = 1.0 cm × 分区倍率：

| Tile | 部位 | 倍率 | 默认外扩 |
|---|---|---:|---:|
| 0 Robe | 灰麻长袍/袖 | 0.50 | 0.50 cm |
| 1 Cloak | 灰紫短斗篷/卷领 | 1.00 | 1.00 cm |
| 2 Hide | 右肩兽皮/毛簇/绑带 | 0.85 | 0.85 cm |
| 3 Leather | 皮带/靴/囊/外箍 | 0.40 | 0.40 cm |
| 4 Wraps | 前臂/小腿裹缠（已离体 6–9 mm） | 0.25 | 0.25 cm |
| 5 Sash | 锈红布腰带 | 0.50 | 0.50 cm |
| 6 Bronze | 青铜扣/剑护手/箍/圆首等硬件 | 0.00 | 0.00 cm |
| 7 Dark | 缠柄/鞘身/燧石等深色件 | 0.00 | 0.00 cm |

   运行时可用 `ChaogeWardrobe::SetShellOffsetCm(World, Cm)` 调整（0..2 cm，0 关闭）。默认值基于 Stage 对 Bo 标定代理的拟合报告做了保守外扩，**仍需真实 Bo 实机目检**；若局部仍露皮肤可小幅升到 1.2–1.4 cm，若斗篷/兽皮显蓬松可降到 0.7–0.8 cm。

### 2.4 失败降级与日志（统一 `LogChaoge`）

| 场景 | 行为 | 关键日志 |
|---|---|---|
| 正常挂载 | Wardrobe PMC 随真实 Bo 骨架更新；隐藏默认 Outfits | `ChaogeWardrobe: attached Bo wardrobe verts=17986 tris=31695 joints=77 missingJoints=0 skeleton=... refBones=... shellMaxCm=1.00 clothVerts=... rigidVerts=... updateHz=30.0 material=... fallbackMat=0`；`ChaogeFollower: WARDROBE_HOOK wardrobe_attached ... default_outfit_hidden=1 fallback=off` |
| 材质未导入 | 退回 `/Engine/BasicShapes/BasicShapeMaterial` 暖暗色，几何仍可见；建议导入后重启 PIE | `ChaogeWardrobe: MATERIAL_FALLBACK primary=/Game/Chaoge/Wardrobe/M_BoWardrobe.M_BoWardrobe fallback=... reason=primary_missing run_import_script=...` |
| 挂载失败（Body 无效/骨架非官方/关键骨缺失/数据异常） | `AttachToBo` 返回 false；**不隐藏**默认 Outfits（明确置为可见）；真实 Bo 保留默认服装，不生成假人 | `ChaogeWardrobe: AttachToBo failed reason=... body=...`；`ChaogeFollower: WARDROBE_HOOK wardrobe_attach_failed fallback=default_bo_outfit body=... default_outfit_visible=1` |
| 部分辅助关节槽缺失（≤16） | 缺失槽回退到 `pelvis`，继续运行并告警 | `ChaogeWardrobe: N wardrobe joint slots missing from Bo body skeleton; fallback=pelvis slots=...` |
| 运行时失效（World/Leader/Proc 被销毁） | Ticker 返回 false、销毁 PMC 并移除运行时（引擎退出时不刷告警） | `ChaogeWardrobe: runtime invalid world=... leader=... proc=...; detaching` |
| Reset/重建 | 先 Detach 再销毁旧 Bo Actor | `ChaogeWardrobe: detached world=...` |

> 注意：`ChaogeWorldDirector.cpp` 原有的"真实 Bo 整体加载失败才保留旧几何人防软锁"逻辑未改动；Wardrobe 层自身永不创建任何身体/替身。

## 3. 如何导入材质（随后常驻 UE 经官方 MCP 执行）

前置：常驻 UE 5.9 编辑器已打开且项目目录为 `E:/Projects/ThreeBody/`；**不要**为导入重启/关闭编辑器，也**不要**新开独立游戏窗口。

### 3.1 只读确认常驻编辑器与真实 PID

在仓库根 `E:\Projects\ThreeBody` 执行：

```powershell
python Tools\ResidentReview\status.py --expected-pid <实际常驻PID>
```

- 预期输出包含 `editor_pid=<实际常驻PID>`、`project=E:/Projects/ThreeBody/`、`engine=5.9.0-...`。
- 仓库记录的默认 PID 可能随会话变化；若 `status.py` 报 PID mismatch，先用 `status.py --json`/任务管理器确认当前常驻实例的真实 PID，再用 `--expected-pid`（客户端会校验 PID + 项目目录，不会误连其他编辑器）。

### 3.2 通过官方 MCP 执行导入（推荐）

```powershell
python Tools\Cast\run_via_resident_mcp.py --expected-pid <实际常驻PID> `
  --script Stage\Characters\Wardrobe\Scripts\import_bo_wardrobe_via_mcp.py --timeout 180
```

包装脚本会在编辑器内：
1. 读取 `unreal.Paths.project_dir()` 并校验 `ChaogeUE5.uproject`、`Stage/Characters/Wardrobe`、`Stage/Characters/Wardrobe/Assets/Textures`、`import_bo_wardrobe_ue.py` 存在（不依赖 `__file__`，适配 MCP `execute_python`）；
2. 动态加载并运行 `import_bo_wardrobe_ue.py`（幂等：已有贴图/材质复用）；
3. 输出编辑器日志 `[ChaogeWardrobe][MCP] paths ...` / `report success=...`。

也可在编辑器控制台直接执行：

```powershell
py "E:/Projects/ThreeBody/Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py"
```

### 3.3 预期结果与核对

- 新建/复用资产：
  - `/Game/Chaoge/Wardrobe/Textures/T_BoWardrobe_BC`（sRGB，`TC_DEFAULT`）
  - `/Game/Chaoge/Wardrobe/Textures/T_BoWardrobe_N`（`TC_NORMALMAP`，DX 绿向下，不翻绿）
  - `/Game/Chaoge/Wardrobe/Textures/T_BoWardrobe_ORM`（`TC_MASKS`，R=AO / G=roughness / B=metallic）
  - `/Game/Chaoge/Wardrobe/M_BoWardrobe`（Two Sided、Opaque、Default Lit；顶点色线性乘子 + BC/ORM/Normal）
- 报告文件：`E:/Projects/ThreeBody/Stage/Characters/Wardrobe/Docs/import_bo_wardrobe_report.json`，`success: true`、`material_path`、`imported`、`reader_material_path`、`project_dir/stage_dir`；失败时报告含 `error` 堆栈且日志出现 `[ChaogeWardrobe][MCP] import failed` / `FAILED`。
- 只写 `/Game/Chaoge/Wardrobe` 新资产与该报告，不覆盖 `Cast/` 目录。
- 若此前已导入过且贴图源已更新：当前脚本对已存在资产采取"复用"，需先在编辑器删除旧贴图/材质或走项目既有重导流程后再运行。
- 材质导入应发生在进入 PIE 之前；若在 PIE 中后补导入，请重开 PIE（重新 BuildWorld/AttachToBo）让 `LoadObject` 重新解析材质。

## 4. 编译、试玩与验收（并行会话执行编译）

1. 由并行编译会话按项目约定触发 Live Coding 或构建（不要因本功能重启/关闭常驻编辑器）。本功能已在 `ChaogeUE5.Build.cs` 现有依赖内（`ProceduralMeshComponent` 已存在），**无需改 `.uproject` / `Build.cs` / 其它 `.cpp`**。
2. 确认材质导入报告 `success: true` 后进入已有 PIE（Selected Viewport）。
3. 查日志 `Saved/Logs/ChaogeUE5.log` 依次确认：
   - `ChaogeFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low ...`
   - `ChaogeWardrobe: attached Bo wardrobe verts=17986 tris=31695 joints=77 missingJoints=0 ... refBones=342 ... fallbackMat=0`
   - `ChaogeFollower: WARDROBE_HOOK wardrobe_attached ... default_outfit_hidden=1 fallback=off`
   - 无 `MATERIAL_FALLBACK` / `AttachToBo failed` / `wardrobe_attach_failed` 警告。
4. 画面验收：
   - [ ] Bo 站姿：灰麻长袍/交领/破袖破摆、灰紫短斗篷+卷领+青铜扣、右肩兽皮披肩、锈红布腰带+皮腰带+皮囊+火镰、右腰带鞘青铜短剑、前臂/小腿裹缠、旧靴完整可见；
   - [ ] 默认白 T 恤/短裤已隐藏，领口/下摆/袖口/开衩无白衣或皮肤穿出；
   - [ ] 跟随移动/奔跑/转向/远距传送各 3 秒：衣袖、下摆、斗篷、兽皮、腰带、剑鞘无明显穿插/撕裂/悬空，脚部不穿地；
   - [ ] 近景检查颈/肩/肘/膝/手：无皮肤穿出衣层（如有局部，按 §2.3 调 `WardrobeShellOffsetCm` 或运行时 `ChaogeWardrobe::SetShellOffsetCm(World, Cm)` 后复核）；
   - [ ] 材质 PBR 正常：旧青铜/铜绿可辨、兽皮毛簇与斗篷破边层次可读，三人配色可区分；
   - [ ] 结束 PIE 重进/重建世界：仅一套 Wardrobe、无 Ticker 残留/崩溃（`ResetFollower` 日志 `detached`，不应叠加第二套衣服）；
   - [ ] 帧耗时：用现有 `Tools/ResidentReview/capture_acceptance.py` / `StatsToolset.GetFrameTimings` 对比；若偏高，优先试 `SetUpdateRateHz(15~20)` 或镜头外 `SetPaused`。

### 4.1 静态验证（本轮已做，零 UE 执行）

- `ChaogeBoWardrobeData.inl` 与 Stage 原件逐字节一致（912,417 B，SHA-256 `95daecf8aece141b...`）。
- 两个 `.inl` 去注释/字符串后括号全部闭合；`LogTemp`/旧占位符 `WardrobeFollowerOutfitAssetPath`/`TryApplyWardrobeOutfit` 已清除；`LogChaoge`、`GetComponentSpaceTransforms`、`GetRefBonePose`、`GetBoneIndex`、`CreateMeshSection_LinearColor`、`UpdateMeshSection_LinearColor` 等关键标记存在。
- Python `ast.parse` 通过：`import_bo_wardrobe_ue.py`、`import_bo_wardrobe_via_mcp.py`；沿用 Stage mock `run_import_mock` 流程结果 `success=True, node_count=15, texture_params=[BaseColorTex, NormalTex, OrmTex], imported_textures=3`，且不会遗留伪造报告。
- 路径存在性已核对：见 §5。

## 5. 路径核对表

| 用途 | 路径 | 状态 |
|---|---|---|
| 工程文件 | `E:/Projects/ThreeBody/ChaogeUE5.uproject` | 存在 |
| 运行时源码 | `E:/Projects/ThreeBody/Source/ChaogeUE5/ChaogeBoWardrobe.inl` | 新增 |
| 嵌入数据 | `E:/Projects/ThreeBody/Source/ChaogeUE5/ChaogeBoWardrobeData.inl` | 新增（与 Stage 一致） |
| 追随者接入 | `E:/Projects/ThreeBody/Source/ChaogeUE5/ChaogeWorldDirectorFollower.inl` | 已改（由 `ChaogeWorldDirector.cpp` 包含） |
| 导入贴图 | `E:/Projects/ThreeBody/Stage/Characters/Wardrobe/Assets/Textures/T_BoWardrobe_BC.png`、`T_BoWardrobe_N.png`、`T_BoWardrobe_ORM.png` | 存在 |
| 编辑器内导入脚本 | `E:/Projects/ThreeBody/Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py` | 已改 |
| 官方 MCP 包装入口 | `E:/Projects/ThreeBody/Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_via_mcp.py` | 新增 |
| 导入报告 | `E:/Projects/ThreeBody/Stage/Characters/Wardrobe/Docs/import_bo_wardrobe_report.json` | 运行导入后生成 |
| 官方 MCP 运行器 | `E:/Projects/ThreeBody/Tools/Cast/run_via_resident_mcp.py` | 存在（未改） |
| MCP 客户端/状态检查 | `E:/Projects/ThreeBody/Tools/ResidentReview/resident_mcp.py`、`status.py` | 存在（未改；期望项目目录 `E:/Projects/ThreeBody/`） |
| UE 资产落点 | `/Game/Chaoge/Wardrobe/Textures/T_BoWardrobe_{BC,N,ORM}`、`/Game/Chaoge/Wardrobe/M_BoWardrobe` | 运行导入后生成 |

## 6. 回滚

1. 删除 `Source/ChaogeUE5/ChaogeBoWardrobe.inl`、`Source/ChaogeUE5/ChaogeBoWardrobeData.inl`。
2. 将 `Source/ChaogeUE5/ChaogeWorldDirectorFollower.inl` 恢复为接入前版本（移除 `#include "ChaogeBoWardrobe.inl"`、`TryApplyBoWardrobe` 调用/定义与 `ResetFollower` 中的 `ChaogeWardrobe::Detach`；或把 `TryApplyBoWardrobe` 改为空操作并保留默认 Outfits 可见）。
3. 可选：删除 `/Game/Chaoge/Wardrobe` 下新资产与导入报告/包装脚本；Bo 默认白 T 恤/短裤从未被修改。
