# Fab 场景素材利用 · A–B 岩组与营火视觉接入（真实核验版）

> 日期：2026-12-21（本机时间）
> 交付目录：`Tools/FabScene/`（工具 + 清单 + 真实扫描快照）与 `docs/UE5/FAB_SCENE.md`（本文）
> 约束：未修改 `Source/`、`Config/`、`Content/`、`Stage/` 或其它会话目录；未读取凭据/令牌；未联网、未付费、未上传、未提交；**未启动/重启 UE、未触发弹窗、未编译**。
> 结论先行：项目地图是 **PIE 运行时由 C++ 生成**；两个 Fab 目标包在本机 **0 个真实文件**（仅 Launcher 目录缓存）；已落地真实材质与引擎内置网格已可用于 A–B 岩组视觉叠加；Perfect Fire VFX 未安装，营火接入只做可执行的准备与校验，不伪造特效。

---

## 1. 真实核验结果（不是推测）

所有数据来自 `python -B Tools\FabScene\scan_fab_scene.py --write` 生成的真实快照 `Tools/FabScene/fab_scene_inventory.json`（generated_at `2026-12-21T21:20:57+08:00`），并由 `verify_fab_scene.py` 与实时磁盘重新比对一致。

### 1.1 Fab 目标包：仅目录缓存，无下载文件

| 项目 | 真实状态 |
|---|---|
| `Stage/Fab/` | 4 个文件：`FAB_IMPORT_MANIFEST.md`（11,666 B）、`fab_library_cached_assets.json`（18,725 B）、`FabStaging.uproject`（213 B，EngineAssociation `5.9`，无 Modules，Plugins 空）、`Content/.gitkeep`（183 B）；`Stage/Fab/Content` 资产数 **0** |
| 目录缓存 | `fab_library_cached_assets.json` 共 **91** 条 `type/asset` 目录缓存；`[FREE] Mountain Tops for Unreal Engine 5+` 与 `Perfect Fire VFX` 均在其中（仅标题/卖家/Listing UID/缓存 Item ID） |
| 官方 VaultCache | `C:\ProgramData\Epic\EpicGamesLauncher\VaultCache` 仅 `FabLibrary\listings_v1.db`（53,248 B）；只读 SQLite 查询 `local_listing / listing_acquisition / download_meta / tag / format / catalog` **全部 0 行**；无任何下载素材目录 |
| 其他 VaultCache | `%LOCALAPPDATA%\EpicGames\EpicGamesLauncher\VaultCache`、`%APPDATA%\Epic\UnrealEngineLauncher\VaultCache` 均不存在 |
| Epic 清单 | 仅 3 个 `.item`：`Unreal Engine`（`E:\DevTools\UE_5.9`）、`Quixel Bridge`、`Fab UE Plugin`；全部 `bIsFab=false`，无素材包 |
| 工程 `Content/` | 261 个 `.uasset`（0 个 `.umap`；其中 `Content/Chaoge/Cast` 251 个既有角色资产）；**无**文件名含 mountain / perfectfire / perfect_fire / vefects 的资产 |

两个目标包的元数据核验（与 Stage/Fab 缓存完全一致，仅作为后续发现规则，不代表已下载）：

| 目标包 | 卖家 | Fab Listing UID | 兼容 UE | Stage/Fab 记录的公开规格 | 本机真实文件 |
|---|---|---|---|---|---|
| `[FREE] Mountain Tops for Unreal Engine 5+` | Arghanion's Puzzlebox | `8cdfadfb-5fa6-4b4e-99db-1a02b01295c2` | 5.3 – 5.9 | 32 Unique Meshes / 17,959 顶点 / 10 张贴图（1024²、4096²）/ 素材包自带碰撞；公开接口未返回大小 | **0**（`not_installed_verified_offline`） |
| `Perfect Fire VFX` | Vefects | `d2136c01-8d35-403f-a637-146e8173bdb3` | 4.27 – 5.9 | 15 Unique Effects / 15 Niagara Systems / 6 Niagara Emitters（CPU）/ 7 张贴图；公开接口未返回大小 | **0**（`not_installed_verified_offline`） |

工具严格不把目录缓存当已安装，也没有编造任何目标包内部 `.uasset` 名称/路径；若将来导入真实文件，由 UE `AssetRegistry` 动态发现并写入运行状态。

### 1.2 已安装引擎与真实可用资源

| 位置 | 真实内容 | 工具是否使用 |
|---|---|---|
| `E:\DevTools\UE_5.9` | UE `5.9.0-61469031` / `++UE5+Release-5.9`；`Engine/Content` 5,264 个 uasset/umap；`Engine/Content/Maps/Entry.umap` 存在；`Engine/Source` 存在 | `Entry` 是默认地图证据 |
| `Engine/Content/BasicShapes/` | 9 个文件，包含 `Cube.uasset`、`Sphere.uasset`、`Cylinder.uasset`、`BasicShapeMaterial.uasset` 等 | **直接使用**：Mountain Tops 缺失时 `Cube`/`Sphere` 作为岩组回退几何体 |
| `Engine/Plugins/FX/Niagara` / `NiagaraFluids` | Niagara 1,157 个资产（文件名 token 命中 0）；NiagaraFluids 530 个资产（文件名含 fire/smoke 37 个，多为 `Grid2D/3D` 流体模板与材质） | 未选用：非营火成品，插件挂载/兼容性未确认，不冒充 Perfect Fire VFX |
| `Engine/Plugins/Experimental/PCGBiomeSample` | 235 个资产，含 `PCG_Boulder_01.uasset`、`Child_Boulder.uasset`、`MountainForest` 等 17 个 boulder/rock/mountain 文件名命中 | 未选用：Experimental 插件，当前 `ThreeBody.uproject` 的 Plugins 未列它（扫描时列出 `ProceduralMeshComponent`、`MetaHumanCharacter`、`UnrealSharp`），不假设已挂载 |

### 1.3 项目内真实已落地类似场景素材

全部在工程根 `Content/` 实际存在，大小与 SHA-256 已写入 `fab_scene_inventory.json`，离线验证逐项通过：

| 资产（UE 路径） | 磁盘路径 | 实测大小 | 来源/角色 |
|---|---|---:|---|
| `/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR` | `Content/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.uasset` | 60,556 B | 已落地 Poly Haven CC0 岩石/砾石 PBR 材质（`Stage/World/Surface/import_report.json` 记录导入 ok，`ZoneTint / TintStrength / RockAmount / NormalStrength / RoughnessScale` 参数） |
| `/Game/Chaoge/Surface/Textures/T_Chaoge_Rock_{D,N,R}` | `Content/Chaoge/Surface/Textures/` | 3,442,019 / 3,313,252 / 2,711,292 B | 已落地 `rock_boulder_dry` 2K Diffuse/Normal DX/Rough（CC0） |
| `/Game/Chaoge/Surface/Textures/T_Chaoge_Gravel_{D,N,R}` | `Content/Chaoge/Surface/Textures/` | 4,102,383 / 5,316,166 / 1,736,888 B | 已落地 `sandy_gravel_02` 2K 三图（CC0）；`Stage/World/Surface` 记录 6 图共 20,594,628 B（19.64 MiB） |
| `/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend` | `Content/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend.uasset` | 83,848 B | 已落地运行时可见地表混合材质；本工具只登记，不覆盖 |
| `/Game/Chaoge/Fire/M_ChaogeFlame` | `Content/Chaoge/Fire/M_ChaogeFlame.uasset` | 12,846 B | 已落地火焰材质；现有 `ThreeBodyWorldDirector` 运行时火焰/火星已在用（`Tint/Intensity/OpacityScale`），Perfect Fire VFX 缺失时保持不动 |
| `/Game/Chaoge/Fire/M_ChaogeSmoke` | `Content/Chaoge/Fire/M_ChaogeSmoke.uasset` | 12,706 B | 已落地烟尘材质；现有运行时烟带已在用，保持不动 |

> 说明：`Stage/World/Surface/import_report.json` 等旧报告里的 `surface_dir` 仍写迁移前的 `ThreeBody\...` 路径，属于旧报告文本；本次以根目录真实 `Content/` 文件、大小和哈希为准，没有重新导入或改动这些资产。

---

## 2. 现有地图是否运行时生成：是

真实证据链：

1. `Config/DefaultEngine.ini` 的 `GameDefaultMap=/Engine/Maps/Entry`、`EditorStartupMap=/Engine/Maps/Entry`（扫描器只按白名单读取这两行，不读取配置其余内容）。
2. 工程 `Content/` 中 `.umap` 数量为 **0**；使用的 `/Engine/Maps/Entry` 是引擎自带地图（`Entry.umap` 真实存在）。
3. `Source/ThreeBody/ThreeBodyGameMode.cpp`：`SpawnActor<AThreeBodyWorldDirector>` 后调用 `Director->BuildWorld()`。
4. `Source/ThreeBody/ThreeBodyWorldDirector.cpp`：`AThreeBodyWorldDirector::BuildWorld()` 内依次调用 `BuildTerrain()`、`BuildLandscapeDetail()`（含 `BuildStrataOutcrops()` / `BuildScorchedEarth()` 等）、`BuildFires()`、`BuildPickups()`、`BuildFigures()`、`BuildSkyActors()` 等，全部在运行时拼装；碰撞与 22 个火源也由运行时生成。
5. `Content/Data/chaoge-world.json` 真实数据：22 处火源、314 块巨石、13 棵树、3 捆木柴拾取、10 捆皮卷拾取，金线主路 27 个节点；B 营火为 `fires[0]`：`x=-503, z=86, ground=23.9391, style=camp, styleId=0, region=B, initiallyLit=false, ignitable=true`。

**由此决定接入方式**：不能也不应去编辑/保存 `/Engine/Maps/Entry` 或在编辑器世界摆 Actor（那里没有运行时地形与火源）。`fab_scene_ue.py` 只在 `UnrealEditorSubsystem.get_game_world()` 返回的非空 PIE 游戏世界内生成 **transient** 视觉 Actor；无 PIE 时 `apply` 直接拒绝。不保存关卡、不保存资产、不生成 `.umap`、不触碰编辑器世界。

---

## 3. A–B 岩组与营火锚点设计

### 3.1 锚点（世界米；UE 厘米 = `(x*100, z*100, ground*100)`）

锚点由真实 `Content/Data/chaoge-world.json` 的金线 A→B 前 4 段、`fires[0]`、出生点/树/拾取物/既有巨石数据，以及 `Content/Data/chaoge-terrain.bin`（513×257 Float32-LE，插值公式与 `ThreeBodyMath.h::TerrainHeightM` 一致）联合筛选：

| 岩组 ID | x (m) | z (m) | ground (m) | yaw° | 中心到金线 (m) | 到 B 火塘 (m) | 到最近出生点 (m) | 到最近既有巨石表面 (m) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `AB_rock_group_01` | -640.65 | 178.50 | 14.9607 | 25 | 11.00 | 165.84 | 68.29 | 50.14 |
| `AB_rock_group_02` | -628.51 | 149.70 | 15.7726 | 145 | 7.00 | 140.75 | 92.99 | 28.81 |
| `AB_rock_group_03` | -607.66 | 114.40 | 15.8663 | 260 | 7.26 | 108.44 | 118.21 | 26.23 |
| `AB_rock_group_04` | -586.52 | 118.49 | 15.4514 | 80 | 7.00 | 89.62 | 98.72 | 4.72 |

- 4 组共 24 个确定性岩块（每组 6 件，`seed=20261221` 固定 LCG，`spread=1.55 m`，缩放 `0.55–1.25`，埋深 `sink=0.06 m`，重复计算结果逐字节一致）。
- 对 24 个岩块逐块复核（不是只查中心点）：到金线最小 **5.84 m**（阈值 4.0）、到 B 火塘最小 **88.22 m**（阈值 10.0）、到既有巨石表面最小 **3.26 m**（阈值 1.2）；到树/拾取物/所有火源的净空也全部高于阈值（中心点最近树 27.46 m、最近拾取物 76.62 m）。
- 垂直放置：运行时读取所选网格本地包围盒最低点，将其对齐到 `terrain ground_m - 0.06 m`；不依赖玩法碰撞、也不修改碰撞。

### 3.2 营火锚点与状态策略

- 锚点：`B_campfire_idx0` = `fires[0]`，世界米 `(-503, 86)`、地面 `23.9391 m`，初始 `initiallyLit=false`。
- `--campfire-state auto`（默认）读取真实 `initiallyLit=false` → 解析为 **unlit（隐藏并暂停）**；仅在显式 `lit` 时显示/激活，`unlit` 保持隐藏暂停，便于视觉验收而不改玩法。
- 因为不改 `Source/Config`，工具无法自动挂钩 `SetFireLit` 玩法状态；这是**预览叠加层**的显式限制：点燃后需手动重新 `apply --campfire-state lit`，或将来在获授权的源码接入阶段读取 `FabSceneCampfire_v1` 标签/状态文件来同步。当前没有伪造自动同步。

---

## 4. 可重复、可撤回的视觉接入方案

### 4.1 资产选择顺序（不编造路径）

1. **显式指定**：`rock_mesh`（最多 2 个）或 `fire_system`（1 个）→ 校验真实类与预算（`StaticMesh` 三角数 ≤12,000；`NiagaraSystem`）。
2. **目标包真实安装后自动发现**：`probe/apply` 只读遍历 `/Game` `AssetRegistry`，且只接受工程 `Content/` 真实落盘文件：
   - Mountain Tops：`StaticMesh` 路径含 `mountain / cliff / outcrop / boulder / rock`，必须能取到三角数且 ≤12,000；按三角数升序与路径字典序选最多 2 个。
   - Perfect Fire VFX：`NiagaraSystem` 路径含 `fire / flame / campfire`，排除 `big / huge / explosion / floor`，优先 `camp / medium / small / flame`，最多 1 个。
   - 实际选中路径只来自真实 AssetRegistry 扫描，写进 `Saved/FabScene/fab_scene_state.json` 和日志；当前无真实包，因此**没有填写任何虚构资产名**。
3. **已落地回退（当前本机可实际执行）**：
   - 岩组：引擎真实内置 `/Engine/BasicShapes/Cube.Cube` 与 `/Engine/BasicShapes/Sphere.Sphere`，24 件实例；材质复用已落地 `/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR` 创建 3 个共享 MID（不新建贴图）。
   - MID 档位直接复算自 `Source/ThreeBody/ThreeBodyLandscape.cpp` 的 `RockHex` 与 `LimitTerrainAlbedo(..., 0.50f)` / `ThreeBody::FromHex`，并已由验证工具复算比对一致：

| 档位 | 源码 hex | ZoneTint（线性 RGBA） | TintStrength | 其余参数 |
|---|---|---|---|---|
| 0 | `0x30343A` | `[0.029557, 0.03434, 0.042311, 1.0]` | 0.66 | `RockAmount=1.0, NormalStrength=0.70, RoughnessScale=1.0` |
| 1 | `0x5C5854` | `[0.107023, 0.097587, 0.088656, 1.0]` | 0.548 | 同上 |
| 2 | `0xA4ADB2` | `[0.371238, 0.417885, 0.445201, 1.0]` | 0.38 | 同上 |

   - 营火：Perfect Fire VFX 缺失 → 返回 `prepared_only_missing_target_package`，**不生成替代特效**；现有 C++ 已用真实 `M_ChaogeFlame/M_ChaogeSmoke` 构建 B 营火火焰/烟带/火星，保持原样。若将来发现真实 Niagara 系统，则在 `(-50300, 8600, 2393.91)` 生成 1 个无碰撞 `NiagaraActor`，套用落地视觉策略并按 `auto/lit/unlit` 控制隐藏/暂停。

### 4.2 重复与撤回语义

- 所有临时 Actor 标签：`FabSceneManaged_v1`，组件/用途标签 `FabSceneRock_v1`、`FabSceneCampfire_v1`（再加岩组 ID / 网格槽位标签）。
- `apply`：
  1. 校验 manifest 结构/预算与 PIE 世界；
  2. 先查找并销毁此前带 `FabSceneManaged_v1` 的 Actor（幂等清理，不动其它 Actor）；
  3. 生成 24 块岩组（及目标包可用时的 1 个营火叠加）；全部 `SetActorEnableCollision(False)`、组件 `CollisionEnabled.NO_COLLISION`、`SetGenerateOverlapEvents(False)`、`SetCastShadow(False)`、不接收贴花；
  4. 仅写 `Saved/FabScene/fab_scene_state.json`；异常时销毁本次已创建 Actor 并清状态，不残留半成品。
- `rollback`：
  - PIE 活跃：销毁 PIE 游戏世界中所有带 `FabSceneManaged_v1` 标签的 Actor，回读剩余数应为 0，并删除状态文件；
  - 无 PIE：临时 Actor 不可能跨 PIE 存活，清理遗留状态文件（`stale_state_cleared`），不触碰编辑器世界。
- 即使不手动 `rollback`，PIE 结束也会自然销毁全部临时 Actor；关卡原件从未被修改或保存。

### 4.3 4GB 显存（RX5600 4GB 低配）预算

| 项 | 工具约束 |
|---|---|
| 目标硬件 / 纹理流送池 | 4GB 显存；沿用现有 LowSpec 默认 `r.Streaming.PoolSize 1024`（≤1024 MB） |
| 本叠加层增量预算上限 | 256 MB（保守预算上限，非实测值） |
| 新增贴图 | **0**：不导入/不新建/不保存贴图；回退岩组复用已落地 PBR 材质已加载的 6 张 2K 贴图 |
| 岩组规模 | 4 组 × 6 件 = 最多 24 个实例 + 最多 2 个独立网格 |
| 网格三角面 | 自动发现单网格 ≤12,000 三角；实例化三角面估计总上限 288,000（24×12,000）；显式指定超限直接拒绝 |
| 营火系统 | 最多 1 个 Niagara System（不加载整包 15 个系统）；目标包为 CPU Emitters |
| 绘制调用增量 | 最多 32（24 岩块 + 1 营火 = 25 最坏值） |
| 阴影/碰撞/贴花 | 全部关闭；不新增点光、不改现有 22 火源灯光 |

**坦白说明**：以上是 manifest 与离线验证强制执行的预算上限和结构约束，**不是 UE 内的实测 GPU 显存/帧率**——本会话未启动 UE/PIE。目标包安装后若走“保留素材包自带材质”的回退策略，仍只选 ≤2 个网格且优先套用已落地 PBR MID，避免额外 4K 贴图驻留；实际占用需后续在 PIE 中用引擎统计复核。

---

## 5. 工具与清单文件

| 路径 | 说明 |
|---|---|
| `Tools/FabScene/fab_scene_manifest.json` | 主清单：目标包元数据与发现规则、已落地资产、4 个岩组锚点、B 营火锚点、3 档 MID、预算与安全约束 |
| `Tools/FabScene/fab_scene_inventory.json` | 离线真实扫描快照（含每个已落地文件字节数/SHA-256、Stage/Fab、VaultCache、引擎与插件计数、运行时地图证据） |
| `Tools/FabScene/fab_scene_core.py` | 纯逻辑共用模块：地形采样、确定性摆放、候选筛选、预算/锚点/路径校验（不依赖 `unreal`） |
| `Tools/FabScene/scan_fab_scene.py` | 离线只读扫描器（`--write` 才更新 inventory；`--json` 输出完整 JSON；Config 仅读取两个地图键） |
| `Tools/FabScene/verify_fab_scene.py` | 离线验证器（语法/导入白名单、UE 脚本 AST 禁止保存/删除/编辑器世界 API、清单与实时扫描一致性、净空、预算、纯逻辑单测） |
| `Tools/FabScene/fab_scene_ue.py` | UE 5.9 编辑器内 Python 工具（`status / probe / apply / rollback`） |
| `Tools/FabScene/mock_ue_selftest.py` | 离线 mock 干跑（临时目录 + 假 `unreal` 模块执行 `probe/apply/status/rollback`，自动清理） |
| `Tools/FabScene/README.md` | 简短使用手册 |
| `docs/UE5/FAB_SCENE.md` | 本文 |

复现命令（仓库根 `E:\Projects\ThreeBody`）：

```powershell
python -B Tools\FabScene\scan_fab_scene.py            # 只读摘要
python -B Tools\FabScene\scan_fab_scene.py --write    # 刷新真实快照
python -B Tools\FabScene\verify_fab_scene.py          # 离线验证
python -B Tools\FabScene\mock_ue_selftest.py          # UE 脚本逻辑 mock 干跑
```

在常驻 UE 编辑器内（不新开窗口、不重启编辑器；先处于 Selected Viewport PIE）：

```python
import runpy
m = runpy.run_path(r"E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py", run_name="fab_scene_ue")
print(m["run_command"]("status"))
print(m["run_command"]("probe"))
print(m["run_command"]("apply"))                       # 幂等；营火 auto→unlit
print(m["run_command"]("apply", campfire_state="lit")) # 仅当真实 Niagara 系统可用时才生成叠加
print(m["run_command"]("rollback"))                    # 撤回全部 FabSceneManaged_v1 Actor 并清状态
```

编辑器 Python 命令行形式：

```text
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command status
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command probe
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command apply --campfire-state auto
py E:\Projects\ThreeBody\Tools\FabScene\fab_scene_ue.py --command rollback
```

---

## 6. 本次离线验证实测结果

1. `python -B Tools\FabScene\verify_fab_scene.py`：**通过 62，失败 0**（退出码 0）。覆盖：
   - 5 个工具脚本语法编译与导入白名单；
   - `fab_scene_ue.py` AST 安全策略（无保存/删除资产/关卡 API、无 `EditorLevelLibrary/EditorActorSubsystem/LevelEditorSubsystem/EditorAssetLibrary`、无 `open/eval/exec/compile`、写入仅限 `_write_state/_clear_state`、状态路径固定 `Saved/FabScene/fab_scene_state.json`、必须 `get_game_world` + `NO_COLLISION` + 关阴影/重叠/碰撞 + `destroy_actor`）；
   - 实时扫描与 `fab_scene_inventory.json` 快照全部关键事实一致（目标包状态、VaultCache 6 表全 0 行、Stage/Fab 空、引擎 5.9.0-61469031、已落地资产哈希）；
   - 24 个确定性岩块净空（金线 ≥5.84 m、火塘 ≥88.22 m、既有巨石表面 ≥3.26 m）；
   - 3 档岩石 MID 颜色由源码复算一致；
   - 候选筛选、预算篡改拒绝、状态路径越界 5/5 拒绝等单测。
2. `python -B Tools\FabScene\mock_ue_selftest.py`：**19 项全部通过**，实际执行了：
   - 无 PIE `apply` 被拒绝；
   - 目标包缺失回退：24 岩块 + 已落地 PBR MID + 营火 `prepared_only_missing_target_package`，全部无碰撞/无重叠/无投影，状态仅写临时根 `Saved/FabScene`；
   - 重复 `apply` 幂等（先清旧 24 再建 24）；
   - 模拟目标包候选：`probe` 只读筛掉 99,999 三角的重网格与 `NS_Fire_Big/Floor`，选中 2 个轻量网格 + `NS_Campfire_Medium`；24 实例三角面估计 14,400 ≤ 288,000；`auto` 解析为 unlit 隐藏暂停，`lit` 显示并取消暂停；
   - `rollback` 清除 25 个 Actor 与状态文件；无 PIE 时清理陈旧状态文件。
   - mock 只在 `tempfile.TemporaryDirectory` 中创建假工程与假资源，已自动清理，未写工程目录。

---

## 7. 后续接入真实 Fab 包的步骤（当前未做，需用户手动合法获取）

1. 由用户在有权限的官方 Epic Games Launcher / Fab 界面把 `[FREE] Mountain Tops for Unreal Engine 5+`、`Perfect Fire VFX` 添加到工程（可先导入 `Stage/Fab/FabStaging.uproject`，再把真实资产迁入主工程 `Content/`；或直接添加到主工程）。本会话未下载、未领取、未付款、未操作窗口。
2. 真实文件落盘后运行 `python -B Tools\FabScene\scan_fab_scene.py --write`，目标包状态会从 `not_installed_verified_offline` 变为 `files_detected_needs_ue_asset_registry_probe`；更新 manifest 的 `expected_status_now` 后验证器会继续按新状态核验（这是刻意设计，避免状态悄悄过期）。
3. 在常驻编辑器 PIE 中运行 `probe` 查看真实 AssetRegistry 候选与三角数；必要时用 `--rock-mesh` / `--fire-system` 显式指定更合适的真实资产路径。
4. 运行 `apply` 验收 A–B 岩组与 B 营火叠加；按需 `apply --campfire-state lit` 预览点燃外观，验收后 `rollback`。

---

## 8. 边界与合规声明

- 本次新建文件仅位于 `Tools/FabScene/` 与 `docs/UE5/FAB_SCENE.md`；未编辑或删除 `Source/`、`Config/`、`Content/`、`Stage/`、`.uproject`、`Tools/` 其他目录或其他会话产物。
- 未启动/重启/关闭 UE，未启动独立 `-game` 进程或 `-AllowStandalone`，未弹窗、未触发 PIE、未编译/Live Coding、未保存任何资产或关卡。
- 未读取任何登录凭据/Cookie/令牌文件；VaultCache 仅以只读 SQLite 查询表行数；Epic 清单仅读取白名单字段；`Config/DefaultEngine.ini` 仅按白名单键读取 `GameDefaultMap`、`EditorStartupMap`。
- 未联网、未调用素材站点、未付费、未上传、未提交 git。
- 不宣称已完成 UE 内视觉验收或 GPU 实测：当前可运行性由离线验证 + mock 干跑证明；实际 PIE 画面/帧耗时/显存占用需在允许操作常驻编辑器的后续步骤中复核。
