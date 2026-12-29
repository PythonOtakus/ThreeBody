# 资产来源与归属（ThreeBody / Stage / OpeningArt）

本交付包**未从网络下载任何素材、未使用付费内容、未读取任何凭据**。全部贴图与网格均派生自工程内已有的本地示例包：

- 源目录：`Stage/Fab/DarkRuinsSample/Content/MS/3D/`
- 示例工程名（`Stage/Fab/DarkRuinsSample/Config/DefaultGame.ini`）：**Dark Ruins Megascans Sample**
- 提供方/归属：**Epic Games（Quixel Megascans / Fab）**；`Megascans`、`Quixel`、`Epic Games`、`Fab` 等名称与商标归其各自权利人所有。
- 授权说明：原扫描资产沿用 `Stage/Fab/DarkRuinsSample` 示例包所附带的 Epic/Fab 授权条款（以该示例包/Fab 资产页的许可与 EULA 为准）。本包仅在**本工程内部**按该授权范围使用，并对原扫描做只读解析、分辨率降采样（2K/1K）与 LOD 优化/裁切；**未公开再分发、未单独售卖、未声称为自有原创资产**。若后续需要对外分发本包或包含其派生素材的构建，请先按 Fab/Epic 许可核对再分发条款。
- 资产来源追溯保持原样：未删除/篡改 `Stage/Fab/DarkRuinsSample` 中任何文件；所有派生文件集中在 `Stage/World/OpeningArt/`，并在 `manifest.json` 的 `source_assets.*[].source_asset` 中逐项记录原始 `.uasset` 路径与 SHA-256。
- 处理后形成的 UE 资产（由后续常驻编辑器会话通过 `Scripts/import_opening_art_ue.py` 生成到 `/Game/Chaoge/OpeningArt/`）属于上述源素材的引擎内派生资产，归属与许可约束不变。

## 1. 源资产 → 派生资产映射

### 1.1 贴图（18 张 PNG）

| 源原扫描 uasset（只读） | 派生 PNG（`SourceAssets/Textures/`） | 尺寸 | 解码/处理 |
| --- | --- | --- | --- |
| `Old_Wooden_Crate_vkgrchzga/T_Old_Wooden_Crate_vkgrchzga_D.uasset` | `T_OpeningArt_Crate_D.png` | 2048² | RGBA16F 线性→sRGB，盒式降采样/转 8bit |
| `Old_Wooden_Crate_vkgrchzga/T_Old_Wooden_Crate_vkgrchzga_N.uasset` | `T_OpeningArt_Crate_N.png` | 2048² | RGBA16F 标准法线（DX）降采样并归一化 |
| （无原 R 图；派生自 `T_OpeningArt_Crate_D`） | `T_OpeningArt_Crate_R.png` | 1024² | 由原扫描反照率亮度离线派生：`clamp(0.95 - 0.20*luma, 0.70, 0.97)`（线性灰度） |
| `Dead_Tree_qlEtl/T_Dead_Tree_qlEtl_D.uasset` | `T_OpeningArt_DeadTreeA_D.png` | 2048² | JPEG sRGB→PNG |
| `Dead_Tree_qlEtl/T_Dead_Tree_qlEtl_N.uasset` | `T_OpeningArt_DeadTreeA_N.png` | 2048² | RGBA16F 标准法线→PNG |
| `Dead_Tree_qlEtl/T_Dead_Tree_qlEtl_DpR.uasset` | `T_OpeningArt_DeadTreeA_R.png` | 1024² | DpR JPEG 的 G 通道（粗糙度，R 为位移噪声不使用） |
| `Dead_Tree_rlthg/T_Dead_Tree_rlthg_D.uasset` | `T_OpeningArt_DeadTreeB_D.png` | 2048² | JPEG sRGB→PNG |
| `Dead_Tree_rlthg/T_Dead_Tree_rlthg_N.uasset` | `T_OpeningArt_DeadTreeB_N.png` | 2048² | RGBA16F 标准法线→PNG |
| `Dead_Tree_rlthg/T_Dead_Tree_rlthg_DpR.uasset` | `T_OpeningArt_DeadTreeB_R.png` | 1024² | DpR G 通道→灰度 |
| `Tree_Branch_pcsvQ/T_Tree_Branch_pcsvQ_D.uasset` | `T_OpeningArt_BranchA_D.png` | 2048² | BGRA8→RGB 盒式降采样 |
| `Tree_Branch_pcsvQ/T_Tree_Branch_pcsvQ_N.uasset` | `T_OpeningArt_BranchA_N.png` | 2048² | RGBA16F 法线→PNG |
| `Tree_Branch_pcsvQ/T_TreeBranch_pcsvQ_DpR.uasset` | `T_OpeningArt_BranchA_R.png` | 1024² | DpR G 通道→灰度 |
| `Tree_Branch_pbbau/T_Tree_Branch_pbbau_D.uasset` | `T_OpeningArt_BranchB_D.png` | 1024² | BGRA8→RGB（原图 1K） |
| `Tree_Branch_pbbau/T_Tree_Branch_pbbau_N.uasset` | `T_OpeningArt_BranchB_N.png` | 1024² | RGBA16F 法线→PNG |
| `Tree_Branch_pbbau/T_TreeBranch_pbbau_DpR.uasset` | `T_OpeningArt_BranchB_R.png` | 512² | DpR G 通道→灰度 |
| `Dry_Grass_tbbqejqr/T_Dry_Grass_tbbqejqr_D.uasset` | `T_OpeningArt_Grass_D.png` | 1024² | RGBA16F 线性→sRGB |
| `Dry_Grass_tbbqejqr/T_Dry_Grass_tbbqejqr_N.uasset` | `T_OpeningArt_Grass_N.png` | 1024² | RGBA16F 法线→PNG |
| `Dry_Grass_tbbqejqr/T_DryGrass_tbbqejqr_ART.uasset` | `T_OpeningArt_Grass_R.png` | 512² | ART G 通道作为粗糙度 |

- 以上源 uasset 均为 UE5.9 未 cook 编辑器包（`ue4=522, ue5=1013`），以纯 Python 只读解析包尾 `PackageTrailer` + `FCompressedBuffer` + 本机 UE 自带 Oodle（`oo2core.dll`，仅用于解码，不随包分发）提取原图像载荷。
- **未复制** DarkRuins 示例的 `M_MS_CustomGeneral`、`M_MS_CustomFoliage` 等母材质，也未复制 8K 或虚拟纹理（VT）源。所有输出 PNG 为 2K/1K/512，逐文件字节数与 SHA-256 见 `manifest.json`。

### 1.2 网格（11 个源 GLB，其中 9 个导入 UE）

| 源原扫描 uasset（只读） | 源扫描原始规模 | 派生 GLB（`SourceAssets/Meshes/`） | 最终 tris | 处理说明 |
| --- | --- | --- | ---: | --- |
| `Old_Wooden_Crate_vkgrchzga/SM_Old_Wooden_Crate_vkgrchzga_01_N1.uasset`（LOD0） | ~1,000,000 tris | `SM_OpeningArt_Crate.glb`（中间件） | 7,999 | Blender 无窗口 weld + Quadric Decimate(Collapse)，保留 UV/法线（42° 锐边），仅做原扫描 LOD 优化，不建模 |
| `Old_Wooden_Crate_vkgrchzga/SM_Old_Wooden_Crate_vkgrchzga_02_N1.uasset`（LOD0） | ~1,000,000 tris | `SM_OpeningArt_CrateLid.glb`（中间件） | 2,600 | 同上（原扫描木板箱盖） |
| （由上述 Crate ×2 + CrateLid 合成） | — | `SM_OpeningArt_CrateShell.glb`（导入） | 14,104 | 按现用木箱局部坐标叠放（下箱+上箱+箱盖），裁除门洞矩形（`|Y|<39.5cm, 13.1<Z<88.5cm, X>15cm`）内全部前面板三角形，并按全顶点内腔条件清除扫描中隔板/内撑（避免与五层沙盘穿插）；保留外壳侧/背/盖板与原始 UV，无新建几何 |
| `Dead_Tree_qlEtl/SM_Dead_Tree_qlEtl_01_N1.uasset`（LOD0） | 29,734 tris | `SM_OpeningArt_DeadTreeA.glb`（导入） | 29,734 | 直接使用原扫描 LOD0，焊接/重导出，无减面 |
| `Dead_Tree_rlthg/SM_Dead_Tree_rlthg_01_N1.uasset`（LOD0） | 38,507 tris | `SM_OpeningArt_DeadTreeB.glb`（导入） | 38,507 | 直接使用原扫描 LOD0，无减面 |
| `Tree_Branch_pcsvQ/SM_Tree_Branch_pcsvQ_00_N1.uasset`（LOD0） | ~1,000,000 tris | `SM_OpeningArt_BranchA.glb`（导入） | 3,200 | weld + Decimate(Collapse)（70° 锐边），保留 UV |
| `Tree_Branch_pbbau/SM_Tree_Branch_pbbau_00_N1.uasset`（LOD0） | ~1,000,000 tris | `SM_OpeningArt_BranchB.glb`（导入） | 2,400 | 同上 |
| `Dry_Grass_tbbqejqr/SM_Dry_Grass_tbbqejqr_01_N1.uasset`（LOD1） | 1,106 tris | `SM_OpeningArt_GrassA.glb`（导入） | 1,106 | 直接使用原扫描 LOD1（payload 1），无减面 |
| `Dry_Grass_tbbqejqr/SM_Dry_Grass_tbbqejqr_02_N1.uasset`（LOD1） | 851 tris | `SM_OpeningArt_GrassB.glb`（导入） | 851 | 同上 |
| `Dry_Grass_tbbqejqr/SM_Dry_Grass_tbbqejqr_03_N1.uasset`（LOD1） | 412 tris | `SM_OpeningArt_GrassC.glb`（导入） | 412 | 同上 |
| `Dry_Grass_tbbqejqr/SM_Dry_Grass_tbbqejqr_04_N1.uasset`（LOD1） | 488 tris | `SM_OpeningArt_GrassD.glb`（导入） | 488 | 同上 |

- 所有网格 GLB 均不含材质（`materials: []`），仅含 `POSITION/NORMAL/TEXCOORD_0`，UV 来自原扫描。
- 没有使用任何纯代码建模或程序生成几何替换扫描网格；`ThreeBodyOpeningArt.inl` 仅做实例摆放与组件挂载。
- 原始提取/优化记录见 `Evidence/mesh_source_report.json`、`Evidence/source_mesh_export_report.json`、`Evidence/crate_shell_report.json`。

## 2. 工具与依赖（仅作离线处理/校验，不随包分发）

- 本机 UE 5.9 安装中的 Oodle 解码库（`oo2core.dll`）——仅用于读取原 uasset 压缩载荷，未复制进交付包。
- Blender 5.2.2 LTS（`E:\Blender\blender.exe`，`-b --factory-startup` 无窗口运行）——仅用于原扫描 LOD 焊接/减面/导出、箱壳合成裁切与离线源资产预览；Blender 自身 GPL 许可仅约束工具，不改变源资产归属。
- Python 3 + Pillow + NumPy——离线 PNG 编解码、GLB 解析、校验与 manifest 生成。
- 上述工具仅用于生成/校验，未向工程引入新的第三方运行库或插件依赖。

## 3. 落盘校验

- 18 张 PNG 与 11 个源 GLB 的字节数、SHA-256、尺寸/三角数见 `manifest.json` 与 `Evidence/validation_report.json`。
- 源资产的原始 `.uasset` 路径与逐文件哈希记录在 `manifest.json`，便于后续核对归属与可追溯性。
- 本包未删除/修改 `Stage/Fab/DarkRuinsSample` 中任何文件。
