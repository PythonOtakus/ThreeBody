# 朝歌开场主游戏视觉增强包 · OpeningArt

> **当前状态（2026-12-22，离线准备完成）**
> - 全部源资产生成完毕：**18 张 PNG（2K/1K，共 66.00 MiB）**、**11 个源 GLB（其中 9 个导入 UE，共 2.41 MiB）**。
> - 专属私有实现 `Source/ThreeBody/ThreeBodyOpeningArt.inl` 与两份最小统一 diff 已写好；`git apply --check` 均通过，`Source/` 当前文件**未被改动**（SHA-256 仍等于补丁基线）。
> - 离线总校验收敛：`validate_opening_art.py` **62/62 通过**；导入脚本离线 mock 自检通过（37 个新 UE 资产路径）；**未在 UE 内执行真实导入、未编译、未启动/操作任何 UE 或窗口**。
> - 真实导入/编译/Live Coding/实机截图验收留给**常驻 UE 5.9 编辑器会话**（见第 4 节）。本包只写 `Stage/World/OpeningArt/`，未改 `Source/`、`Content/`、`Config/`、`Tools/`、`.uproject` 或其它分工目录。

---

## 1. 替换目标与出厂策略

以 `Saved/ResidentReview/portrait_light_final/screenshots/01_default_spawn_hud_B_on.png` 与 A→B 主线为默认主游戏视觉基准，用 `Stage/Fab/DarkRuinsSample/Content/MS/3D` 中**现成 Megascans 原扫描**替换开场可见低模；只替换外观，**五层流沙木箱状态机、近景镜头、交互距离、拾柴/火源/碰撞与玩法数据全部不变**。

| 对象 | 原程序化低模 | 现扫描表现 | 关键行为 |
| --- | --- | --- | --- |
| 开场五层流沙木箱 | 纯几何木箱/箱板/顶盖 | `SM_OpeningArt_CrateShell`（`Old_Wooden_Crate_01`×2 叠放 + `_02` 原扫木板箱盖，正面门洞裁切，共 **14,104 tris**）+ 前框/门/内板改用 `MI_OpeningArt_CrateTrim`（三平面 D/R 木纹） | 外壳挂原 `BodyRoot`（局部坐标零偏移）；原顶板/顶包带/铜钉在壳模式跳过；方位刻痕抬到 `Z=100.1cm`；五层沙、门、铜扣、肩带、近景机位、射线、基座与交互不变 |
| B 火场枯枝簇 | 程序弯曲枝堆 | 7 件 `SM_OpeningArt_BranchA/B` 实例（ISM×2，围绕原 `(-491,82)m`） | 无碰撞、投影；旧程序枝堆作为缺失回退 |
| 枯树 13 株 | 程序分叉树形 | 0 号主树 `SM_OpeningArt_DeadTreeB`（按数据缩放到 10.5m，yaw≈230° 朝火场）；1–12 号 `SM_OpeningArt_DeadTreeA`（按 `T.H` 缩放） | **原隐藏圆柱碰撞循环原样保留**；旧程序树为回退；主树 ISM cull `(280m, 420m)` 保证 A 出生点（≈239m）可见；外围树 `(80m, 220m)` |
| 3 捆可拾柴 | 三根圆柱 | `SM_OpeningArt_BranchA/B` 三件组合挂到原 `Root` 下 | 沿用 `SetPickupVisible()`、位置/Yaw/Scale、交互距离；皮卷分支完全不动；旧圆柱为回退 |
| 枯草（A–B 焦点区） | 四色 Cube 叶片 ISM（`BuildDryGrass`，`ThreeBodyLandscape.cpp`） | 4 变体扫描枯草 LOD1（`GrassA–D`）ISM，确定性种子 `0x0A71A27`，最多 230 株，覆盖 A 出生点/周文王周边、A→B 走廊两侧、B 火场外围 | 运行时按旧四色（`0xA8946A/BFAF86/7C7252/6B6048`）识别旧 Cube ISM，`ClearInstances()+SetVisibility(false)` 隐藏但**不销毁**（`InstancedRoots` 不悬空）；扫描草无碰撞/无投影/带剔除；资产缺失保留旧草 |

**零软锁回退**：任一扫描资产缺失或包围盒尺寸异常（比例/轴向错误）时，对应钩子返回 `false/0`，保留原程序化视觉并输出 `[OpeningArt]` 警告日志。

### 1.1 不触碰的边界

- 不改 `ThreeBodyLandscape.cpp/.h` 及地表、足迹、岩壁、焦土等 Land 分工内容；不改 `Config/`、`Tools/`、`Content/`、`.uproject`、`Build.cs`。
- 不新增 `UCLASS / USTRUCT / UPROPERTY / UFUNCTION`，不改现有持久结构体布局；不添加静态 UObject 缓存/静态析构/跨 PIE 悬空引用。
- 不改其它会话的 `Stage/World/OpeningLand` 等目录；运行时组件全部 `NewObject` 挂在现有 Actor/`BodyRoot`/拾柴 `Root` 下，并打 `OpeningArtManaged` 标签，`ThreeBodyOpeningArt::Reset(this)` 在 `BuildWorld` 开头按标签幂等清理。

---

## 2. 交付目录结构

```text
Stage/World/OpeningArt/
├─ README.md                                # 本说明（接入 / 调参 / 回退）
├─ CREDITS.md                               # 源资产归属与处理链
├─ VALIDATION.md                            # 离线验证记录、限制与待集成项
├─ manifest.json                            # 机器可读清单（哈希/尺寸/三角数/材质参数/预算/补丁基线）
├─ Config/
│  ├─ blender_lod_plan.json                 # 源 GLB LOD 优化计划
│  └─ preview_plan.json                     # 离线预览渲染计划
├─ Source/ThreeBody/
│  └─ ThreeBodyOpeningArt.inl               # 【待复制】新私有实现（inline only，27,125 字节）
├─ Patches/
│  ├─ OpeningArt_GameModeBox.patch          # 仅改 Source/ThreeBody/ThreeBodyGameModeBox.inl（5,126 字节）
│  └─ OpeningArt_WorldDirector.patch        # 仅改 Source/ThreeBody/ThreeBodyWorldDirector.cpp（3,954 字节）
├─ Reference/Patched/
│  ├─ ThreeBodyGameModeBox.inl              # 合入补丁后的参考全文（手工合并对照）
│  └─ ThreeBodyWorldDirector.cpp            # 合入补丁后的参考全文
├─ Scripts/
│  ├─ import_opening_art_ue.py              # 【在常驻 UE 5.9 内运行】导入 18 贴图 + 9 网格 + 3 母材质 + 7 MI
│  ├─ mock_import_test.py                   # 假 unreal 模块的离线逻辑干跑（非真实 UE）
│  ├─ validate_opening_art.py               # 离线总校验（62 项）
│  ├─ build_manifest.py                     # 从磁盘重算 manifest.json
│  ├─ make_patches.py                       # 从基线生成两份补丁与参考文件
│  ├─ uasset_lite.py / probe_uasset.py / uasset_payload.py / mesh_description.py / inspect_sm.py
│  │                                        # 只读 uasset 解析（Oodle 解压 + MeshDescription 解码）
│  ├─ extract_textures.py                   # 从原扫描 uasset 解出 D/N/R→PNG（派生 Crate_R）
│  ├─ extract_meshes.py                     # 从原扫描 MeshDescription 只读提取中间 GLB
│  ├─ blender_lod_export.py                 # Blender 无窗口 weld/Decimate 源扫描 LOD、导出 GLB
│  ├─ blender_build_crate_shell.py          # 扫描箱体×2 + 箱盖合成外壳并裁切门洞/清内腔
│  └─ blender_preview.py                    # 离线 Cycles CPU 源资产预览（非 UE 截图）
├─ SourceAssets/
│  ├─ Textures/  T_OpeningArt_*.png         # 18 张（2K/1K）源贴图
│  └─ Meshes/    SM_OpeningArt_*.glb        # 11 个源 GLB（9 个导入 UE；Crate/CrateLid 仅作壳合成中间件）
├─ Evidence/
│  ├─ validation_report.json                # 离线校验结果（62/62）
│  ├─ patch_anchors.json                    # 补丁基线/合入后 SHA-256 与替换点
│  ├─ texture_source_report.json            # 原 uasset→PNG 逐张报告
│  ├─ mesh_source_report.json               # 原扫描大网格提取报告（4 个百万三角扫描源）
│  ├─ source_mesh_export_report.json        # Blender LOD 导出最终报告（全部 10 项）
│  ├─ crate_shell_report.json               # 木箱外壳裁切/清内腔报告
│  ├─ preview_report.json                   # 预览文件索引
│  ├─ previews/                             # 14 张 480×480 离线源资产预览
│  ├─ source_texture_contact_sheet.png      # 源贴图联系表
│  ├─ source_mesh_preview_sheet.png         # 源网格预览联系表
│  └─ mock_import_report.json               # mock 干跑报告（明确标 mock=True，不是真实 UE 导入）
└─ （真实 UE 导入成功后由脚本写出 import_report.json；当前离线阶段不存在）
```

`SourceAssets/Textures` + `SourceAssets/Meshes` 共 18 + 11 文件，`Stage/World/OpeningArt` 内不再保留 `.work/` 临时目录（中间 raw GLB 约 424 MiB 已清理；需要时可重跑脚本再生成）。

---

## 3. 资产与材质规格

### 3.1 贴图（18 张 PNG，2K/1K，无 VT）

| UE 资产 | 文件 | 尺寸 | 通道/处理 |
| --- | --- | --- | --- |
| `T_OpeningArt_Crate_D/N` | `T_OpeningArt_Crate_{D,N}.png` | 2048² | 原扫 RGBA16F 线性→sRGB / 标准法线（DX，绿向下）；`Crate_R` 由 D 亮度派生（1K，`clamp(0.95-0.20*luma,0.70,0.97)`） |
| `T_OpeningArt_Crate_R` | `T_OpeningArt_Crate_R.png` | 1024² | 线性灰度（原扫描无 R 图） |
| `T_OpeningArt_DeadTreeA_D/N/R` | `T_OpeningArt_DeadTreeA_{D,N,R}.png` | 2048² / 2048² / 1024² | D=JPEG sRGB，N=RGBA16F 法线，R=`DpR` JPEG G 通道 |
| `T_OpeningArt_DeadTreeB_D/N/R` | `T_OpeningArt_DeadTreeB_{D,N,R}.png` | 2048² / 2048² / 1024² | 同上 |
| `T_OpeningArt_BranchA_D/N/R` | `T_OpeningArt_BranchA_{D,N,R}.png` | 2048² / 2048² / 1024² | D=BGRA8→RGB，N=法线，R=`DpR` G |
| `T_OpeningArt_BranchB_D/N/R` | `T_OpeningArt_BranchB_{D,N,R}.png` | 1024² / 1024² / 512² | 同上 |
| `T_OpeningArt_Grass_D/N/R` | `T_OpeningArt_Grass_{D,N,R}.png` | 1024² / 1024² / 512² | D/N，R=`ART` G 通道 |

UE 导入设置（脚本强制并回读校验）：D=`TC_DEFAULT, sRGB=True, WORLD`；N=`TC_NORMALMAP, sRGB=False, WORLD_NORMAL_MAP, FlipGreenChannel=False, normalize_normals=True`；R=`TC_MASKS, sRGB=False, WORLD`；全部 `VirtualTextureStreaming=False`、`never_stream=False`、`mip_gen_settings=TMGS_FROM_TEXTURE_GROUP`、`compression_no_alpha=True`。

### 3.2 网格（9 个导入 UE）

| UE 资产 | tris | 尺寸（UE 米，X/Y/Z） | 用途 |
| --- | ---: | --- | --- |
| `SM_OpeningArt_CrateShell` | 14,104 | 0.559 × 0.980 × 0.994 | 木箱外壳（下箱×2+箱盖；门洞清空、内腔碎面清除；法线/UV 保留） |
| `SM_OpeningArt_DeadTreeA` | 29,734 | 2.150 × 2.771 × 6.211 | 外围 12 株枯树 ISM（按 `T.H` 缩放到 3.2–5.2m） |
| `SM_OpeningArt_DeadTreeB` | 38,507 | 4.260 × 2.990 × 8.815 | 0 号主树（缩放到 10.5m，yaw 230°） |
| `SM_OpeningArt_BranchA` | 3,200 | 1.046 × 0.180 × 0.659 | 枯枝簇/拾柴 |
| `SM_OpeningArt_BranchB` | 2,400 | 0.438 × 0.240 × 0.726 | 枯枝簇/拾柴 |
| `SM_OpeningArt_GrassA/B/C/D` | 1,106 / 851 / 412 / 488 | 高 0.344 / 0.299 / 0.240 / 0.070 | A–B 扫描枯草 4 变体 ISM |

非导入中间件（保留以便复现壳合成）：`SM_OpeningArt_Crate.glb`（7,999 tris）、`SM_OpeningArt_CrateLid.glb`（2,600 tris）。木箱/枯枝由原扫描约 100 万三角 LOD0 经 Blender 无窗口 weld + Quadric Decimate 减面（非建模，UV 保留）；枯树/枯草直接使用原扫描 LOD。

### 3.3 材质（3 母材质 + 7 材质实例）

| 母材质 | 节点/说明 | 参数（默认） |
| --- | --- | --- |
| `M_OpeningArt_UV` | UV PBR：D/N/R 三采样，NormalStrength 缩放法线 XY 后归一化，Roughness 夹到 [0.28,0.98] | `Tex_D/Tex_N/Tex_R`、`Tint`、`UVScale=1.0`、`Brightness=1.0`、`NormalStrength=0.90`、`RoughnessScale=1.0`、`Specular=0.32` |
| `M_OpeningArt_Foliage` | 同 UV 图，`two_sided=True`（枯草） | 同上 |
| `M_OpeningArt_Trim` | 三平面 D/R（6 采样、**跳过法线**）：`(WorldPosition - ObjectPositionWS) * UVScale * 0.01` 为纹理平铺坐标（`UVScale` = 每米平铺次数）；权重 `abs(VertexNormalWS)^4` 再按分量和归一化；用于前框柱/底横梁/门板/内隔板等程序盒 | `Tint`、`UVScale=1.0`、`Brightness=1.0`、`RoughnessScale=1.0`、`Specular=0.30` |

| 材质实例 | 父材质 | 贴图 | 关键参数（`Tint` / `Brightness` / `NormalStrength` / `Specular`） |
| --- | --- | --- | --- |
| `MI_OpeningArt_CrateShell` | `M_OpeningArt_UV` | Crate D/N/R | (1.00,0.98,0.95) / 1.05 / 0.90 / 0.32 |
| `MI_OpeningArt_CrateTrim` | `M_OpeningArt_Trim` | 内嵌 Crate D/R（三平面） | (0.90,0.86,0.80) / 0.98 / — / 0.30 |
| `MI_OpeningArt_DeadTreeA` | `M_OpeningArt_UV` | DeadTreeA D/N/R | (1.00,0.98,0.95) / 0.98 / 0.90 / 0.28 |
| `MI_OpeningArt_DeadTreeB` | `M_OpeningArt_UV` | DeadTreeB D/N/R | (1.00,0.98,0.95) / 1.00 / 0.90 / 0.28 |
| `MI_OpeningArt_BranchA` | `M_OpeningArt_UV` | BranchA D/N/R | (1.00,0.98,0.95) / 1.05 / 0.90 / 0.28 |
| `MI_OpeningArt_BranchB` | `M_OpeningArt_UV` | BranchB D/N/R | (1.00,0.97,0.93) / 1.05 / 0.90 / 0.28 |
| `MI_OpeningArt_Grass` | `M_OpeningArt_Foliage` | Grass D/N/R | (0.96,0.91,0.82) / 0.86 / 0.70 / 0.22 |

所有 MI `RoughnessScale=1.0`、`UVScale=1.0`（Trim 的 `UVScale` 是每米平铺数；调大=木纹更密）。**未复制** DarkRuins 示例的 `M_MS_CustomGeneral`、8K 或 VT 示例母材质依赖。

---

## 4. 后续接入方式（由常驻 UE 5.9 会话执行）

> 以下步骤只由后续**常驻编辑器会话**在真实 UE 5.9 中执行；本离线会话未运行 UE、未编译。遵循 `AGENTS.md`：仅同一个常驻编辑器、优先 Live Coding、首选 Selected Viewport PIE、禁止自动重启/结束 `UnrealEditor`。

### 步骤 0：离线复核（无需 UE）

```powershell
cd E:\Projects\ThreeBody
python -B Stage\World\OpeningArt\Scripts\validate_opening_art.py
```

预期：`SUMMARY 62/62 passed, failed=0`，并刷新 `Stage/World/OpeningArt/Evidence/validation_report.json`。

### 步骤 1：在常驻 UE 5.9 中导入资产（幂等）

- 通过**官方 MCP `execute_python`** 直接执行 `Stage/World/OpeningArt/Scripts/import_opening_art_ue.py` 全文（脚本不依赖 `__file__`，用 `unreal.Paths.project_dir()/Stage/World/OpeningArt` 定位 PNG/GLB），或在编辑器菜单 `Tools -> Execute Python Script...` 选择该文件。
- 脚本写入的路径全部为新目录：`/Game/Chaoge/OpeningArt/{Textures,Meshes,Materials}`，预计 **37 个资产** = 18 贴图 + 9 网格 + 3 母材质 + 7 实例。
- 关键行为：
  - 贴图用 `AssetImportTask + TextureFactory`，按上表强制配置并回读校验 `sRGB/压缩/VT=False`；
  - GLB 通过 Interchange（`InterchangePipelineStackOverride` + `InterchangeGenericAssetsPipeline`）：`use_source_name_for_asset=False`、`asset_name=<目标名>`、`build_nanite=False`、`collision=False`、`import_materials=False`；**任一关键开关设置失败即抛错**（绝不静默回退到默认参数导致 Nanite/自动碰撞）；
  - 生成 3 个母材质并 `recompile_material`，再创建/更新 7 个 MI；
  - 全流程幂等：已存在资产按路径/类型校验后复用或更新；不触碰 `/Game/Chaoge/OpeningArt/` 以外资产。
- 成功后 `Stage/World/OpeningArt/import_report.json` 写入 `"status": "ok"`，输出日志出现 `[OpeningArtUE] SUCCESS textures=18 meshes=9 parents=3 mis=7`。
- **失败处理**：查看 `import_report.json` 的 `error` / `traceback` 与 Output Log 的 `[OpeningArtUE] FAILED`；修复原因（例如权限/磁盘/资产占用）后可原地重跑。不要跳过失败继续接入。
- 对比：`Stage/World/OpeningArt/import_report.json` 在真实导入前**不存在**；`Evidence/mock_import_report.json` 是离线假 `unreal` 模块的干跑结果（`mock: true`），不替代真实导入报告。

### 步骤 2：合入 C++（新 inl + 两份补丁）

```powershell
cd E:\Projects\ThreeBody
git apply --check Stage\World\OpeningArt\Patches\OpeningArt_GameModeBox.patch
git apply --check Stage\World\OpeningArt\Patches\OpeningArt_WorldDirector.patch
Copy-Item Stage\World\OpeningArt\Source\ThreeBody\ThreeBodyOpeningArt.inl Source\ThreeBody\ThreeBodyOpeningArt.inl
git apply Stage\World\OpeningArt\Patches\OpeningArt_GameModeBox.patch
git apply Stage\World\OpeningArt\Patches\OpeningArt_WorldDirector.patch
# 自检（应返回 0）：
git apply -R --check Stage\World\OpeningArt\Patches\OpeningArt_GameModeBox.patch
git apply -R --check Stage\World\OpeningArt\Patches\OpeningArt_WorldDirector.patch
```

- 补丁基于生成时基线（记录于 `Evidence/patch_anchors.json` / `manifest.json`）：
  - `ThreeBodyGameModeBox.inl` 基线 SHA-256 `84af61c4c0e7766f2ab440dc60a076eeb493d65b1709452076c71a4e6437b4b3`；
  - `ThreeBodyWorldDirector.cpp` 基线 SHA-256 `c993cd7bdef39ed913c626362bf62fc51ed964218d4d6d3495767f5ae9eb4887`。
- 若期间其它分工改过这两个文件导致 `git apply` 拒绝：不要覆盖对方改动；按 `Patches/*.patch` 的少量 hunk 或 `Reference/Patched/*` 手工合入（`ThreeBodyGameModeBox.inl` 5 处、`ThreeBodyWorldDirector.cpp` 6 处）。
- 补丁只做：包含 `ThreeBodyOpeningArt.inl`、木箱 `EnsureWorld` 挂壳/换 Trim MID/跳过程序顶板顶带/前框尺寸覆盖裁边/刻痕高度；`BuildWorld` 首尾 `Reset/Build`、6.2 枝堆钩子、6.8 枯树可见网格钩子（原碰撞循环不动）、`CreateBundleRoot` 非皮卷分支拾柴钩子。

### 步骤 3：Live Coding / 编译与日志

- 在常驻编辑器中触发 **Live Coding**（或按项目现有流程重建 Editor 模块，**不要自动重启编辑器**）。
- PIE（Selected Viewport）启动后检查 Output Log 中 `[OpeningArt]`：
  - `木箱扫描外壳已挂载：size=(55.9, 98.0, 99.4)cm slots=1 trim=1`
  - `B 枯枝簇已替换为扫描枯枝：7 实例...`
  - `枯树已替换为扫描网格：主树 1（DeadTreeB H=882cm）+ 外围 12（DeadTreeA H=621cm）；主干碰撞保持原样。`
  - `A–B 枯草已替换为扫描枯草 LOD1：N 株（A区 x / 走廊 y / 火场 z；变体 ...）；旧低模草 ISM 隐藏 4 个。`
- 若出现 `[OpeningArt] ...资产缺失/尺寸异常...保留原...` 警告：对应项会自动回退原程序化外观（不会软锁），检查步骤 1 导入是否完整。

### 步骤 4：实机验收清单（对照基准截图）

- **A 出生点默认视野**：对照 `Saved/ResidentReview/portrait_light_final/screenshots/01_default_spawn_hud_B_on.png`，确认木箱扫描外观、周文王/追随者、A 侧两株扫描枯树（树 6/7）与附近扫描枯草；主树 0 在远景（≈239m）仍有轮廓。
- **木箱近景/五层流沙**：扫描外壳与门/前框/内板（三平面木纹）颜色/粗糙度衔接自然，无旧程序顶板/包带穿出，方位刻痕落在扫描箱盖顶面；开门后门洞无扫描残片、无露底；五层流沙/漏口/细沙流/铜扣/肩带/近景镜头与交互节奏与改动前一致。
- **B 枯树火场**：主树 10.5m 扫描形态与 56 棵外围树/原碰撞一致；7 件枯枝簇、3 捆扫描拾柴可见且可拾取/隐藏；扫描枯草不压路、不穿火塘/树根/拾柴/箱子；旧四色 Cube 草不再出现。
- **回退冒烟**（可选）：临时隐藏 `/Game/Chaoge/OpeningArt` 或缺失少数资产后 PIE，应看到 `[OpeningArt]` 缺失日志且退回原木箱/树/枝/柴/草，无崩溃。
- **性能**：RX 5600 OEM 4GB 目标下观察显存/帧率；本包预算见第 5 节（贴图压缩估算 ≈39 MiB，无 VT/Nanite；草最多 230 株、树 ISM 带距离剔除）。

### 步骤 5：回退

```powershell
cd E:\Projects\ThreeBody
git apply -R Stage\World\OpeningArt\Patches\OpeningArt_GameModeBox.patch
git apply -R Stage\World\OpeningArt\Patches\OpeningArt_WorldDirector.patch
Remove-Item Source\ThreeBody\ThreeBodyOpeningArt.inl
```

并在 UE 中删除 `/Game/Chaoge/OpeningArt`（或磁盘仅删 `Content/Chaoge/OpeningArt/`）后重新 Live Coding。回退后源码恢复为原程序化木箱/树/枝/柴/草；不影响其它分工内容。`Stage/World/OpeningArt/` 本身可整体保留或删除。

---

## 5. 资源预算（离线实测/估算）

| 项目 | 数值 |
| --- | --- |
| 源 PNG 文件总字节 | 69,206,251 字节 = **66.00 MiB**（18 张） |
| 导入后贴图显存估算（BC1/BC3 风格 D/R 0.5 B/px、BC5 法线 1 B/px，含 4/3 mip 链） | **≈39.00 MiB**（2K 套 ×4、1K 套 ×2、R 1K×4 + 512×2） |
| 源 GLB（11 个） | 2,868,244 字节 = 2.74 MiB；导入子集 9 个 = 2.41 MiB |
| 网格三角数（LOD0） | 壳 14,104；树 A 29,734 ×12 + 树 B 38,507 = 395,315（ISM，全屏近距最坏）；枯枝 3,200/2,400 ×7 件；草 4 变体共最多 230 株（若全为最大 A 变体最坏 254,380 tris） |
| 显存/渲染控制 | 全部贴图 `VirtualTextureStreaming=False`、无 8K、无 VT 母材质；网格无 Nanite、无自动碰撞、无碰撞/重叠/导航/贴花；`bAffectDistanceFieldLighting=false`、`bAffectDynamicIndirectLighting=false`；树/草/枝 ISM 有距离剔除；箱壳 ≤140m、拾柴片 ≤90m |
| 距离剔除（Start,End cm） | 草 (2600, 11000)；枯枝簇 (4500, 22000)；外围树 A (8000, 22000)；主树 B (28000, 42000) |

---

## 6. 离线复现/再生成（可选）

- **只重跑校验**：`python -B Stage\World\OpeningArt\Scripts\validate_opening_art.py`（读磁盘，不改 `Source/`）。
- **重跑 mock 干跑**：`python -B Stage\World\OpeningArt\Scripts\mock_import_test.py`（生成 `Evidence/mock_import_report.json`，删除临时 `import_report.json`；不触碰 UE）。
- **重建补丁/参考**：`python -B Stage\World\OpeningArt\Scripts\make_patches.py`（以当前 `Source/` 为基线重新生成；若 `Source/` 已被其它分工修改，需先停用此命令并手工维护）。
- **重建 manifest**：`python -B Stage\World\OpeningArt\Scripts\build_manifest.py`。
- **从原扫描重新生成源资产**（只读原 uasset，不改 `Source/`/`Content/`）：
  1. `python -B Stage\World\OpeningArt\Scripts\extract_textures.py`（约 30–60 秒，输出 18 PNG 与 `Evidence/texture_source_report.json`）
  2. `python -B Stage\World\OpeningArt\Scripts\extract_meshes.py`（只读解析原 uasset，写 `.work/intermediate_glb/*.raw.glb` 与 `Evidence/mesh_source_report.json`）
  3. `& 'E:\Blender\blender.exe' -b --factory-startup --python Stage\World\OpeningArt\Scripts\blender_lod_export.py -- Stage\World\OpeningArt\Config\blender_lod_plan.json`
  4. `& 'E:\Blender\blender.exe' -b --factory-startup --python Stage\World\OpeningArt\Scripts\blender_build_crate_shell.py`
  5. 可选预览：`& 'E:\Blender\blender.exe' -b --factory-startup --python Stage\World\OpeningArt\Scripts\blender_preview.py -- Config/preview_plan.json`
  - 注意：会重新生成 `.work/`（中间约 400+ MiB）；完成后可重新清理。

---

## 7. 已知限制与待办

- 离线阶段**未编译 C++、未在 UE 中导入/生成 uasset、未 PIE 截图**；实际 API 行为、材质编译、Interchange 导入细节与实机观感需在常驻编辑器会话验证（见 `VALIDATION.md`）。
- 材质亮度/色调/粗糙度为基于源贴图统计的初始值，需对照基准截图微调 `MI_OpeningArt_*` 参数（无需改 C++ 或重导入贴图）。
- 木箱扫描壳在离线预览中为空壳观感（门洞处可见扫描内壁/中间接缝）；实机中箱内五层沙盘/暗腔背板/内隔板/内外侧板会填满门洞后方，只有后部极少量扫描木缘位于沙层盒体内部/暗腔后（不可见）。
- `.work/` 已清理；`Evidence/previews/` 为离线 Blender Cycles 预览，**不是 UE 截图**。
- 许可/归属见 [`CREDITS.md`](CREDITS.md)；逐文件哈希与校验记录见 [`manifest.json`](manifest.json)、[`VALIDATION.md`](VALIDATION.md)。
