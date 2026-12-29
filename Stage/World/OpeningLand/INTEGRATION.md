# OpeningLand 常驻编辑器合并 / 验收 / 回退 Runbook

> 给后续调度会话执行。全程使用**同一个常驻 UE 编辑器**；不重启编辑器、不结束 `UnrealEditor`、不新开独立游戏窗口。
> 本包不修改 `Config/`、`Tools/`、`.uproject`、`Build.cs`、任何头文件/反射类型。

## 0. 前置检查（1 分钟，只读）

```powershell
cd E:\Projects\ThreeBody
# 当前现用源必须与补丁基线一致；若这里失败，说明别的会话改过 ThreeBodyLandscape.cpp
python -c "import hashlib,pathlib;print(hashlib.sha256(pathlib.Path('Source/ThreeBody/ThreeBodyLandscape.cpp').read_bytes()).hexdigest())"
# 期望：0749f97dbc42f7583939767a24ea882b8094dc28c785d2418b50225d9ebdfdc2

# 默认 dry-run：应显示 9 to copy + git apply --check: OK + nothing written
python Stage\World\OpeningLand\Scripts\install_opening_land.py
```

前置条件（本包已离线核验，真机仍需确认）：

- `Content/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock.uasset`、`Content/Chaoge/Surface/Textures/T_Chaoge_{Gravel,Rock}_{D,N,R}.uasset` 存在（已有）。
- `Content/Iceland_Environment/Textures/Snow/T_snow_02_{diff,nor,rough}_1k.uasset` 存在（已有）。
- `Content/MS/3D` 已有 4 个旧扫描件（`Quarry_Cliff_ubhubhyda`、`Cracked_Nordic_Beach_Cliff_ulypfbkqa`、`Nordic_Beach_Rock_vgjjbfvmw`、`Nordic_Beach_Rock_vgjicivmw`）；新增 9 个目标路径当前不存在。
- `Stage/Fab/DarkRuinsSample` 仍在（安装脚本只读取其中 9 个网格源文件并校验 SHA-256）。

## 1. 增量复制 9 个扫描网格（不重开编辑器，约 1 秒）

```powershell
python Stage\World\OpeningLand\Scripts\install_opening_land.py --apply-content
```

- 只新增 `Content/MS/3D/` 下 9 个 `.uasset`（8.20 MiB）；已存在的 4 个旧扫描件/任何旧文件不覆盖。
- 写入 `Stage/World/OpeningLand/install_manifest.json`，记录每个新增文件的 SHA-256（供回退只删这些）。
- 复制来源：`Stage/Fab/DarkRuinsSample/Content/MS/3D/` 保留原 `/Game/MS/3D/...` 包路径。
  没有恢复该目录时不要执行本步；若文件已在（上次安装）会报 `already_installed` 不会重复写。

## 2. 在常驻编辑器里创建材质 / MI / 导入 2 张掩码（不重启，无需编译）

在**唯一常驻 UE 5.9 编辑器**（非 PIE 状态）执行：

`Tools → Execute Python Script… → E:\Projects\ThreeBody\Stage\World\OpeningLand\Scripts\create_opening_land_assets_ue.py`

脚本幂等且只新增/更新自己的资产：

- 新增 `Content/Chaoge/OpeningLand/Textures/T_OpeningLand_Footprint_{Leader,Follower}.uasset`
  （从 `Stage/World/OpeningLand/Textures/*.png` 导入；不可压缩线性掩码，512×2048，Wrap，无新增大贴图）。
- 新增 `M_OpeningLand_Terrain`（15 采样：现有 Gravel/Rock 2K 双尺度 12 采样 + 现有 Snow 1K 3 采样，76 表达式）。
- 新增 `M_OpeningLand_Footprint_Decal`（`MD_DeferredDecal` + `BLEND_Translucent`；BaseColor/Roughness/Opacity；
  UE 5.9 按已连接输出自动走 DBuffer Color/Roughness；25 表达式）。
- 新增 14 个 MI：`MI_OpeningLand_Rock_{Buff,Cold,Dark}`（父=现有 `M_ChaogeDarkRuinsRock`）、2 个足迹 MI（父=贴花材质）、
  9 个新扫描网格的 relay MI（仅位于这 9 个新包的 `/Game/MS/3D/...` 空路径下，父=对应色调 MI）。
- 不修改旧 `M_ChaogeTerrain_Blend`、`M_ChaogeTerrain_PBR`、`M_ChaogeDarkRuinsRock`、旧 2K 贴图或旧 4 个网格。
- 产物报告：`Stage/World/OpeningLand/import_report.json`，必须 `"status": "ok"`；同时日志 `[ThreeBodyOpeningLand] SUCCESS`。
- 若已存在同路径资产，脚本默认**复用不重建**并校验参数；绝不覆盖旧贴图/旧材质。

> 如编辑器脚本菜单尚未刷新新增的 mesh 文件，无需重启：下一步 C++ 使用 `LoadObject` 按完整对象路径直接加载；
> 材质/MI 是脚本直接创建保存的，路径固定。

## 3. 合入源码补丁 + 新 `.inl`（约 1 分钟）

```powershell
# 再确认源未被并行修改
python Stage\World\OpeningLand\Scripts\install_opening_land.py
python Stage\World\OpeningLand\Scripts\install_opening_land.py --apply-source
```

- 先 `git apply --check`，再复制 `Stage/World/OpeningLand/Source/OpeningLandRocks.inl → Source/ThreeBody/OpeningLandRocks.inl`，
  再 `git apply Patches/01_ThreeBodyLandscape_OpeningLand.patch`（仅 `Source/ThreeBody/ThreeBodyLandscape.cpp`，9 hunks）。
- 补丁修改的锚点：
  1. 顶部 include 增加 HISM / Decal 头与 `#include "OpeningLandRocks.inl"`；
  2. 匿名命名空间新增 `OpeningTerrainMaterialPath` / `OpeningRockParentPath` 两个路径常量；
  3. 旧程序化岩石 helper 块（`FRockSection` … `AlignedRockRotator`）整体替换为贴地/归一/HISM 新 helper；
  4. `BuildVisualTerrain` 顶部材质选择 + `CommitTerrain` 的 `SetReceivesDecals(true)`；
  5. section 2–4：`BuildStrataOutcrops` / `BuildClusteredGravel` / `BuildFootprintTrails` 三个函数体。
- **不触碰**：`BuildDryGrass`、`BuildScorchedEarth`、`BuildLandscapeDetail`、所有共享查询/地形高度/路线函数、头文件、
  `ThreeBodyWorldDirector.*`、`ThreeBodyGameMode.*`、任何 UPROPERTY/UCLASS。
- 在常驻编辑器等待 Live Coding（Ctrl+Alt+F11 或自动）成功；只改了 `.cpp`+新增 `.inl`，无需 UHT、无需重启编辑器。

### 3.1 与另一会话（木箱/枯树/柴/草）并行时的合并规则

- 若 `git apply --check` 失败：**不要**整文件覆盖 `ThreeBodyLandscape.cpp`。按 `git apply --reject` 生成的 `.rej` 只合入上述 5 类锚点；
  重点确认 `BuildDryGrass` 与 section 5 注释行保持对方版本，`BuildScorchedEarth` 不动。
- 若对方新增了公共 helper 或 `#include`：保留对方行，再补 HISM/Decal include 与 `OpeningLandRocks.inl`。
- 若对方修改了 `TrailS0/TrailS1/TrailLat*` 或路线数据：本包的 8 块贴花按其新值自动计算，但需复跑
  `Scripts/verify_offline.py`（会按新 `chaoge-world.json` 重新校验净空与贴花带）；如路线宽度变化导致 0.84m 带压线，
  需调小 `BandHalfM` 并按 `GENERATE_FOOTPRINT_MASKS` 重新生成掩码。
- 对方若占用了 `Content/MS/3D/` 下同名 9 个新目录并放了不同内容：安装脚本会按哈希报冲突拒绝覆盖；应改由其统一导入或停用冲突项。

## 4. 编辑器中可选只读审计（强烈建议 PIE 前跑一次）

`Tools → Execute Python Script… → Stage\World\OpeningLand\Scripts\audit_opening_land_ue.py`

只读、不保存任何资产；输出 `Stage/World/OpeningLand/Reports/ue_audit_report.json`：

- 13 个扫描网格的真实 `get_bounds()`（m）、`num_lods`、`tris_lod0`、slot0 材质与父级；
- 2 个材质是否存在/参数集合/属性连接；14 个 MI 的父级；2 个掩码贴图的 srgb/压缩/尺寸/寻址。
- 用真实 `bounds_extent_m` 更新 `layout_plan.json` 中的预算（可选）；离线 `MaxRadius` 硬上限已在 C++ 中生效，
  即使网格原生尺寸与预期差异大也不会超界/放大成巨物。

## 5. 默认主游戏 PIE 验收（唯一最终判据）

在同一常驻编辑器内进入**主游戏 Selected Viewport PIE**（不启动独立游戏、不改代码内相机/照明/玩法）：

### 5.1 日志断言（Output Log）

应出现（均 `LogThreeBody`，无对应 `Warning`/`Error`）：

```text
Land Opening 冻土地表已启用：M_OpeningLand_Terrain（Gravel/Rock 2K 双尺度扫描 PBR + 斑驳霜壳；亮雪不再整片铺白）。
Land Opening 扫描岩群：39/39 实例，21 个 HISM（含投影 ...），扫描网格 13/13，缺失/跳过 0；无碰撞。
Land Opening 扫描碎砾：340/340 实例，12 个 HISM，扫描小石 4/4，跳过 0；无碰撞/无投影。
Land Opening 脚印贴花：8 块 Deferred Decal（2 串 × 金线分段，16m 周期条带；无多边形靴印/无碰撞）。
```

数量可能因对另一会话的路线/布点调整而变；关键断言：
- `扫描网格 13/13`、`跳过 0`、无 `Land Opening ... 缺失` 警告；
- 无 `Failed to compile Material` / `Sampler type mismatch` / `Missing ... parameter`（`TrailVOffset`, `TrailVScale`, `SnowCoverage`, `AlbedoScale`, `MicroContrast`）；
- 无 `Gbuffer`/`DBuffer`/Decal 相关警告；若 Decal 不显示，先确认 `r.DBuffer` 未在运行时被关闭（默认 1）并检查 `ReceivesDecals=true`；
- 退出 PIE 后无残留日志/崩溃；再次进入 PIE 无重复实例叠加（`InstancedRoots`/`MaterialRoots` 随 Director 销毁）。

### 5.2 画面验收（默认 A 出生点 + 沿 A–B 走）

1. **第一眼（A，HUD 正常）**
   - 近景地面不再是大片匀色白：应看到冷灰褐冻土 + 2K 砂砾颗粒/细砾法线 + 不规则斑驳浅霜/雪斑，亮雪不整片过曝；
   - 右侧原“白坡/假地平线”被 11 件冷灰/浅褐扫描岩体打散；左侧木箱、周文王、追随者、主角剪影保持清晰留白；
   - 前场右侧 4 件小/中扫描落石有真实断口与细节，不挡路、不遮人物；无多面体橙白小石头。
2. **A→B 路径**
   - 两串脚印为贴地投影、边缘自然渐隐、深浅/朝向/步幅略有差异的冷褐土印，不是等距棕色饼、不悬浮、不遮住金线色带；
   - 既有 `M_OpeningLand_Terrain` 贴花接收正常；沿路经过的崖脚/壁面岩群、半埋板岩、碎石裙呈真实扫描轮廓与 HISM LOD 切换，
     无悬空、无穿地露底、无巨型岩体挤进路线；
   - 到 B 枯树火场：焦土/灰烬纹理、拾柴/三次打火/火源时序、拾取与地标位置与改前一致。
3. **功能回归**：路线可达、主角/同伴/箱子交互提示正常、默认光照与阴影无明显阶跃/闪烁；观察 30–60 秒帧时间（记录 P50/P95），
   与改前 `Saved/ResidentReview/portrait_light_final/frame_timings.json` 对照，RX5600 4GB 目标不显著恶化。
4. **可复现截图**：默认 A 出生点 F9/HUD-on 截图（与参考同名场景 `01_default_spawn_hud` 对照），另截 A→B 中段脚印近景、
   右侧岩群、B 火塘各 1 张，写回验收报告；本包 `Docs/preview_*` 仅作离线构图参照，不代替截图。

### 5.3 常见实机偏差与首个调参旋钮

| 现象 | 首要检查 | 低风险调整（只改一处再验） |
|---|---|---|
| 地面仍偏白/偏平 | 材质是否真的加载；`MaxAlbedoLuma` / `AlbedoScale` / `SnowCoverage` 实际值 | 降 `MaxAlbedoLuma` 0.46→0.42 或 `SnowCoverage` 0.55→0.46；增 `NormalStrength` 0.92→1.0（C++ 中 `CreateTerrainBlendInstance` 初值或材质默认） |
| 地面过暗/发蓝 | 固定曝光下 `AlbedoScale` / 冷土乘色 | 提 `AlbedoScale` 0.92→1.0，降 `MicroContrast` 1.35→1.15 |
| 坡面岩体太显眼/太低 | 看 `wall_*` 布置是否过高遮挡上方 HUD | 降对应 `HeightM` 15–20% 或 `MaxRadiusM`；无需改碰撞（无碰撞） |
| 扫描岩体浮空/露底 | 看 audit 的 `bounds_extent_m` 与坡面，HISM 是否按最低环贴地 | 增对应条目的 `SinkFrac`（0.26→0.32）或减 `FootprintScale` 0.62→0.54；更新 `generate_layout.py` 重生成 inl/补丁 |
| 岩体过小/过大 | C++ 按高度与半径上限的 `min` 归一，可能被半径或高度限制 | 调整该条 `HeightM/MaxRadiusM`；重跑 `generate_layout.py`，勿手改 inl |
| 脚印太淡/太深 | 贴花 MI 的 `MudOpacity`（0.44 / 0.38） | 在 MI 上调 0.36–0.52；若完全不可见先查 DBuffer/`ReceivesDecals`/贴图 sRGB 与压缩 |
| 材质编译失败 | 看日志 pin/节点名（`Custom` 输出、`SamplerType`） | 先确认现用 `T_snow_02_rough_1k` 的 `compression_settings`：脚本按实际属性选 sampler；若报错把对应 `sampler_type_for_texture` 分支与真实属性对齐后重启该脚本（删自建材质→重跑） |

> 调参后：修改 `Scripts/create_opening_land_assets_ue.py` 只影响新建材质；已有材质默认复用不重建。需要重建**自建**
> 材质时可把 `REBUILD_OWN_MATERIALS=True` 仅用于本 Stage 副本，或先在编辑器删除
> `M_OpeningLand_Terrain` / `M_OpeningLand_Footprint_Decal`（均属本包自建）后重跑脚本；**不要删旧材质/旧贴图**。

## 6. 回退（只回退本包创建的内容；检测到漂移即拒绝）

```powershell
# 默认 dry-run，确认当前可反向应用、列出待删 inl
python Stage\World\OpeningLand\Scripts\install_opening_land.py --rollback-source

# 执行源码回退（恢复 Landscape.cpp 到基线并删除 OpeningLandRocks.inl）
python Stage\World\OpeningLand\Scripts\install_opening_land.py --rollback-source --apply

# 回退 9 个新增网格（只有当前哈希与安装清单一致的才删；先 dry-run 再 --apply）
python Stage\World\OpeningLand\Scripts\install_opening_land.py --rollback-content
python Stage\World\OpeningLand\Scripts\install_opening_land.py --rollback-content --apply
```

- 若另一会话已改动同一 `ThreeBodyLandscape.cpp` 区域导致反向 `git apply` 失败：脚本不会强删/不覆盖，按第 3.1 节
  手工撤销本包 5 类锚点并删除 `Source/ThreeBody/OpeningLandRocks.inl`。
- 新建的 2 个材质、14 个 MI、2 个掩码贴图均为本包独占路径 `/Game/Chaoge/OpeningLand/...`；源码回退后它们不再被本包引用，
  可留在工程（无副作用）或由集成会话在编辑器内确认后仅删除该目录素材。**不要删** `M_ChaogeDarkRuinsRock`、
  `T_Chaoge_*`、`M_ChaogeTerrain_*`、旧 4 个 `Content/MS` 网格或 `Stage/Fab/DarkRuinsSample`。
- 源码回退后 Live Coding 重编译，再在 PIE 确认 `Land 连续混合地表已启用`（旧材质回退）与 `Land 地表细节完成`。

## 7. 打包提示（本包不碰 Config）

工程当前 `Config/DefaultGame.ini` 未把 `/Game/Chaoge/...` 加入 `DirectoriesToAlwaysCook`（旧资源亦靠运行时字符串加载）。
本次验收为编辑器 PIE，不受影响；若后续要 Cook 打包，请由集成会话按项目既有打包策略统一补充 `/Game/Chaoge`、`/Game/MS`、
`/Game/Iceland_Environment/Textures/Snow` 等 Cook 目录——**不属于本包修改范围**。
