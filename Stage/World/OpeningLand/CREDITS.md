# OpeningLand 素材来源与许可记录

> 本包不联网、不调用 Fab/商店、不申请新许可、不上传项目；只读取仓库既有文件与 `Stage/Fab/DarkRuinsSample`。
> 下列许可说明沿用工程既有记录；集成/发布前如需公开分发，请由项目方按原许可条款复核。

## 1. 扫描网格（13 件，全部 Megascans 扫描，无程序化建模）

### 1.1 新增复制的 9 件（源：`Stage/Fab/DarkRuinsSample/Content/MS/3D/`）

- 来源包：**Dark Ruins Megascans Sample**（Quixel / Epic Fab 示例工程；项目文档 `docs/UE5/DARK_RUINS_PASS01.md` 记录为已入库
  `owned=true, licenses=["personal"]`）。仅作为工程内本地只读资产源，保留原 `/Game/MS/3D/...` 路径。
- 复制内容：仅 9 个 `SM_*.uasset` 网格本体（合计 8,602,125 B），逐文件 SHA-256 见 `Data/assets_manifest.json`。
- **未复制**：任何 `T_*` 贴图、4K/8K 源、示例主材质（`M_MS_CustomGeneral` / Smart 主材质）、材质函数、虚拟纹理、示例关卡/地图。
  新网格引用的 relay MI 由 `Scripts/create_opening_land_assets_ue.py` 在空路径新建，父级为本包轻量 MI/工程既有
  `M_ChaogeDarkRuinsRock`。

| 资产 | 源包内路径（相对 `DarkRuinsSample/Content/`） | 文件字节 |
|---|---|---:|
| `iceland_assembly` | `MS/3D/Icelandic_Rock_Assembly_tdbmcflda/SM_Icelandic_Rock_Assembly_tdbmcflda_N1.uasset` | 1,085,231 |
| `iceland_plates` | `MS/3D/Icelandic_Rock_Plates_skxfS/SM_Icelandic_Rock_Plates_skxfS_N1.uasset` | 1,397,866 |
| `boulder_a` | `MS/3D/Beach_Boulder_ukopeijs/SM_Beach_Boulder_ukopeijs_01_N1.uasset` | 911,834 |
| `boulder_b` | `MS/3D/Beach_Boulder_ukopeess/SM_Beach_Boulder_ukopeess_01_N1.uasset` | 1,027,606 |
| `boulder_c` | `MS/3D/Beach_Boulder_uisjbbis/SM_Beach_Boulder_uisjbbis_01_N1.uasset` | 813,736 |
| `pebble_c` | `MS/3D/Beach_Rock_wenobjws/SM_Beach_Rock_wenobjws_01_N1.uasset` | 108,952 |
| `pebble_d` | `MS/3D/Nordic_Beach_Rock_uknnfet/SM_Nordic_Beach_Rock_uknnfet_02_N1.uasset` | 53,714 |
| `quarry_ridge` | `MS/3D/Quarry_Cliff_ubjuddqda/Smart/SM_ubjuddqda_Smart_00_N1.uasset` | 1,519,077 |
| `coastal_cliff` | `MS/3D/Huge_Nordic_Coastal_Cliff_venrdcgga/SM_Huge_Nordic_Coastal_Cliff_venrdcgga_03_N1.uasset` | 1,684,109 |

### 1.2 复用的 4 个工程现有扫描件（`Content/MS/3D`，零复制零改动）

`quarry_cliff`（Quarry_Cliff_ubhubhyda / Smart）、`cracked_cliff`（Cracked_Nordic_Beach_Cliff_ulypfbkqa）、
`rock_a`（Nordic_Beach_Rock_vgjjbfvmw）、`rock_b`（Nordic_Beach_Rock_vgjicivmw）。与 `Stage/Fab/DarkRuinsSample` 对应源文件字节一致，
许可来源同上（Dark Ruins Megascans Sample）。

### 1.3 明确未采用

`Limestone_Rocks_ubordbyda`（SM 141 MB）、`Limestone_Rubble_ubxbejwda`（SM 284 MB）、`Limestone_Slab_ubxbadpda`（SM 142 MB）、
`Quarry_Cliff_ub5tefsda`（SM 286 MB）等 4K/8K + VT 重件未复制（显存/包体不适合 4 GB RX5600）。

## 2. PBR 贴图（全部复用工程既有，无新增下载/无大贴图复制）

| 用途 | 既有资产 | 来源/许可记录 |
|---|---|---|
| 地表/贴花砂砾细节（2K D/N/R） | `/Game/Chaoge/Surface/Textures/T_Chaoge_Gravel_{D,N,R}` | Poly Haven `sandy_gravel_02`，**CC0 1.0**（见 `Stage/World/Surface/manifest.json`；作者 Dario Barresi，按 CC0 无需署名，保留记录） |
| 地表岩性/岩石 MI（2K D/N/R） | `/Game/Chaoge/Surface/Textures/T_Chaoge_Rock_{D,N,R}` | Poly Haven `rock_boulder_dry`，**CC0 1.0**（见 `Stage/World/Surface/manifest.json`） |
| 霜/雪斑块层（1K D/N/R） | `/Game/Iceland_Environment/Textures/Snow/T_snow_02_{diff,nor,rough}_1k` | 工程既有 `Iceland_Environment` 自然素材，随项目原样复用，不复制/不修改/不重新分发源文件；具体条款以项目原来源记录为准 |

本包仅**读取**上述贴图；`create_opening_land_assets_ue.py` 不修改其设置/像素，也不导入新的地表或岩石贴图。

## 3. 工程既有材质（复用，不覆盖）

- `/Game/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock`：工程前序阶段自建轻量 UV0 岩石材质（父材质给本包 3 个色调 MI
  与 9 个 relay MI），本包不改其文件，只新建子 MI。
- 旧 `/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend`、`/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR`、
  `M_ChaogeFlame`、`M_ChaogeSmoke` 均未修改，仅作为缺失回退/既有系统保留。

## 4. 本包原创产物

- `Textures/T_OpeningLand_Footprint_Leader.png`、`T_OpeningLand_Footprint_Follower.png`：由本仓库脚本
  `Scripts/generate_footprint_masks.py` 以 numpy/Pillow 确定性生成的线性透明度掩码（非扫描/非第三方），归项目所有。
- `M_OpeningLand_Terrain`、`M_OpeningLand_Footprint_Decal`、全部 `MI_OpeningLand_*`：由 `Scripts/create_opening_land_assets_ue.py`
  在编辑器内创建（本包只提供脚本，实际生成由集成会话在常驻编辑器运行）。
- `Source/OpeningLandRocks.inl`、`layout_plan.json`、补丁、工具与文档：为本包原创。

## 5. 未做事项

未下载任何外部资源，未读取任何凭据/令牌，未付费/订阅，未上传项目，未调用外部生成服务。
