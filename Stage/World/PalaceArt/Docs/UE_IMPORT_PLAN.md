# UE 5.9 离线导入与布置方案（供用户调度复核后执行）

> **当前状态**：本方案与 `Patches/` 均为离线草稿/副本，**未执行**。本任务严格遵守：未启动/触碰 UE、未调用 UE 官方 MCP、未改 `Source/`/`Content/`/`Config/`/`ThreeBody.uproject`/`Tools/OpenEditor.ps1`、未 git commit。  
> 目标：按工程既有工作流（`ThreeBodyWorldDirector` 运行时搭建 + 官方编辑器/官方 MCP 导入静态资产）把本目录成品接入 `/Game/Chaoge/PalaceArt/`，替换 G 点程序化塔/门，同时保留四角/塔高/门轴/通行与巨摆阵等全部数据。若需正式执行，请先等 `Saved/RecoveryWen/RESTORED.md` 落盘且无重内存任务，再在 Selected Viewport PIE 或空闲编辑器环境下由调度会话完成。

## 0. 输入与输出路径

| 输入（本目录） | UE 建议落点 |
|---|---|
| `Exports/Textures/Stone/T_Palace_*.png` | `/Game/Chaoge/PalaceArt/Textures/Stone/` |
| `Exports/Textures/Bronze/T_Palace_Bronze_*.png` | `/Game/Chaoge/PalaceArt/Textures/Bronze/` |
| `Exports/Textures/Scans/<id>/T_Scan_<id>_*.jpg` | `/Game/Chaoge/PalaceArt/Textures/Scans/<id>/` |
| 新建材质（见 §2） | `/Game/Chaoge/PalaceArt/Materials/` |
| `Exports/SM_Palace_BlackPyramid_LOD0..3.fbx` | `/Game/Chaoge/PalaceArt/Meshes/SM_Palace_BlackPyramid`（多 LOD） |
| `Exports/SM_Palace_GateTunnel_LOD0..2.fbx` | `/Game/Chaoge/PalaceArt/Meshes/SM_Palace_GateTunnel` |
| `Exports/SM_Palace_GateFlanks_LOD0..2.fbx` | `/Game/Chaoge/PalaceArt/Meshes/SM_Palace_GateFlanks` |
| `Exports/Collision/*.fbx` | `/Game/Chaoge/PalaceArt/Meshes/Collision/`（低模碰撞静态网格） |

**只导入** `BC / N_DX / R`（青铜加 `M`，`AO` 可选）；**不要导入** `*_N_GL.png`（Blender 用）、`*_H.*`（高度备份）、`Exports/Previews/`（预览背景）、`Source/` 原始下载包（避免重复占盘/重复导入）。

## 1. 第 1 步：导入贴图

在官方编辑器内用 Content Browser 导入或通过官方 MCP/编辑器 Python 的静态资产导入工具逐批导入（**勿一次导入整个目录树到主 Content**，先确认 `/Game/Chaoge/PalaceArt` 为空或仅本任务重导入目标）：

- 色彩空间标记：
  - `*_BC.*`：`sRGB = true`
  - `*_N_DX.*`、`*_R.*`、`*_AO.*`、`*_M.*`：`CompressionSettings = TC_Masks`（或 `TC_Normalmap` 用于法线），`sRGB = false`
  - `*_N_DX.*`：`CompressionSettings = TC_Normalmap`，`FlipGreenChannel = false`（贴图已是 DirectX 绿色向下）
- 压缩建议保持默认 `Default (DXT/BC)`；关闭 Virtual Texture 生成。
- 可保留 Src 原始贴图不导入。扫描岩贴图为 JPG 2K，按普通 sRGB/Non-Color 导入。

预期贴图数量：石材 4 套 × 5 张（BC,N_DX,R,AO,H 可选只导 4 张）＋Core 1 张 + 青铜 6 张（只导 BC/R/M/N_DX/AO）＋扫描岩 **6**×4 张（BC/R/AO/N_DX）。**运行时实际加载**约 10 张石材/Core 图 + 5 张青铜图 + 24 张扫描图（不含 H）；未使用的 `boulder_01/boulder_03` 输出不在交付贴图目录，不导入。

## 2. 第 2 步：新建材质（名称须与 FBX 材质槽一致）

FBX 中的材质槽名如下，导入时如 Interchange 自动建占位材质，请选中后 **Replace** 为下列自建材质（同名或重新指定 slot）：

| 材质名 | 类型 | Base Color | Roughness | Metallic | Normal | 备注 |
|---|---|---|---|---|---|---|
| `M_Palace_Basalt` | 石材 | `T_Palace_Basalt_BC` |`T_Palace_Basalt_R` | 0 | `T_Palace_Basalt_N_DX` | Specular 0.5；可选 AO 混合 |
| `M_Palace_Tunnel` | 石材 | `T_Palace_Tunnel_BC` | `T_Palace_Tunnel_R` | 0 | `T_Palace_Tunnel_N_DX` | 同上 |
| `M_Palace_Aged` | 石材 | `T_Palace_Outcrop_BC` | `T_Palace_Outcrop_R` | 0 | `T_Palace_Outcrop_N_DX` | 材质名 Aged，贴图名 Outcrop |
| `M_Palace_Floor` | 石材 | `T_Palace_Floor_BC` | `T_Palace_Floor_R` | 0 | `T_Palace_Floor_N_DX` | 同上 |
| `M_Palace_Core` | 石材 | `T_Palace_Core_BC` | `T_Palace_Basalt_R` | 0 | `T_Palace_Basalt_N_DX` | Specular 0.35 |
| `M_Palace_Bronze` | 金属 | `T_Palace_Bronze_BC` | `T_Palace_Bronze_R` | `T_Palace_Bronze_M` | `T_Palace_Bronze_N_DX` | Specular 0.5；可选 AO |
| `M_Scan_<id>`（6 个） | 扫描岩 | `T_Scan_<id>_BC` | `T_Scan_<id>_R` | 0 | `T_Scan_<id>_N_DX` | `<id>` 见 §0 与 `MATERIALS_UV_SPEC.md` |

- 贴图已烘焙最终明暗/色偏/法线强度，材质节点直接连接即可；无需额外乘色（AO 可选 `Lerp(1, AO, 0.35)` 混入 BaseColor 或接 AO 引脚）。
- 所有材质 `Two Sided = false`、`Cast Shadow = true`（薄片/远景可后续按预算关）、不启用 Tessellation/Displacement；`*_H` 不接。
- 如用编辑器 Python 辅助，建议由调度者用官方 `MaterialEditingLibrary`/静态资产工具创建，不假定任何私有接口。

## 3. 第 3 步：导入 FBX 与 LOD

**每个 FBX 都是单一 Mesh 对象（LOD0/1/2/3 分文件）**，导入设置建议：

- 导入器：Interchange FBX（UE 5.9 默认）。
- **Convert Scene = ON，Force Front X Axis = OFF，Import Uniform Scale = 1.0**；`Combine Static Meshes = OFF`、`Generate Lightmap UVs = OFF`、`Auto Generate Collision = OFF`、`Build Nanite = OFF`（4GB 低配建议普通静态网格 + 手工 LOD；如用户后续确认显存余量可在主塔/岩翼上另试 Nanite，本方案不依赖）。
- FBX 内部已烘焙 Z-up 坐标与米→厘米单位（`FBX_SCALE_UNITS`）；导入后先在 Static Mesh Editor 检查本地包围盒（cm）与下表一致（误差 < 1 cm）：

| 网格 | LOD0 本地包围盒 min→max（cm，导入目标） | 三角数 |
|---|---|---:|
| `SM_Palace_BlackPyramid_LOD0` | `(-80, -5896, -36)` → `(11693, 5898, 10400)` | 135,794 |
| `SM_Palace_GateTunnel_LOD0` | `(-645, -695, -36)` → `(4630, 695, 685)` | 50,844 |
| `SM_Palace_GateFlanks_LOD0` | `(-583, -1783, -75)` → `(873, 2009, 550)` | 111,353 |

- 若包围盒轴向/符号不符（说明 Interchange 设置不同）：把导入选项恢复 `Convert Scene ON / Force Front XAxis OFF / Uniform Scale 1.0`，或按 `Exports/placement.json` 的坐标系注释校正；**先做单资产空地图/预览验证再批量**。本任务未在 UE 执行过，这一步是首个实机复核点。
- 材质槽：按 §2 指定；LOD0/1/2/3 使用同一组材质。
- **LOD 配置**：
  - 首选：打开 LOD0 的 Static Mesh Editor → LOD Settings / LOD Import，依次追加同目录 `_LOD1`、`_LOD2`（塔再加 `_LOD3`）FBX；`Auto Compute LOD Distance` 勾选后可按 `placement.json → lod_policy_suggestion.screen_sizes` 调整：塔 `[1.0, 0.30, 0.10, 0.025]`，门/隧道 `[1.0, 0.22, 0.055]`，岩翼 `[1.0, 0.22, 0.055]`。
  - 若当前 Interchange 的 LOD Import 入口不同：可把各 LOD 作为独立 Static Mesh 导入并保留原名，由后续运行时代码/Blueprint 按距离切换；或再由调度会话生成“同 FBX 多对象 LOD0..LOD3”版本（仅重导出，不改几何）。**不要**把不同 LOD 当成同时可见的 3 个 Actor 叠放。
  - 建议对 Pyramid LOD1/2/3 关闭投影（Cast Shadow 可保留 LOD0）；4GB 低配下门/隧道与岩翼始终不投影到主塔远裁范围。
- **碰撞**：
  - 单独导入 `Exports/Collision/SM_Palace_GateTunnel_Col.fbx` 与 `SM_Palace_BlackPyramid_Col.fbx` 为 `SM_Palace_GateTunnel_Col` / `SM_Palace_BlackPyramid_Col`（低模，勿与渲染网格合并）。
  - 将碰撞静态网格设为 `Hidden in Game`/不加入场景渲染；运行时碰撞组件引用它们，碰撞复杂度 **Use Complex as Simple**（碰撞仅 204 / 228 三角）。
  - 重要：**不要对渲染网格直接使用“自动凸包/自动碰撞”**——门洞/隧道需要真实净空，必须用本目录碰撞网格或等效的自定义碰撞。

## 4. 第 4 步：放置与替换现有程序化塔/门

1. **变换**（三个渲染网格与两个碰撞网格共用）：
   - `Location = (66150, -15190, 3760)` cm
   - `Rotation = (Roll 0, Pitch 0, Yaw -75.5081°)`
   - `Scale = (1,1,1)`
2. 放置后在 Selected Viewport PIE 中先核验：
   - 塔顶点世界位置应为 `(67600, -20800, 14160)` cm；四角平面位置应与 `PyramidCorners` 重合；
   - 洞门中心世界位置 `(66150, -15190)`，外法线 `(-0.25, 0.9683)`；门槛顶 37.90 m；
   - 主角（胶囊）能从 G 门前台阶走到洞口，在 `X 0–1.34 m` 段需蹲伏通过 1.68 m 净高，进入后可在 3.05 m 宽隧道内站起并走到 X=46 m 端环；不出现隐形墙/卡脚/掉出地面；
   - G 点守卫站位（Lat ±4.3 m）、火盆/火把（`Fires[14..16]`）仍可使用，不穿进新门房/岩坡；若原 G 卫兵/火光位置被新门房几何侵入，应由接入补丁只调整**视觉遮挡**而不改 `Fires` 数据锚点。
3. **与现有 `BuildPyramidAndGate()` 的关系（方案 A/B，二者选一，不要叠加可見几何）**：
   - **方案 A（推荐，干净替换）**：在调度会话中应用 `Patches/` 的运行时补丁副本（未编译，需先复核）：`BuildPyramidAndGate()` 在 PalaceArt 资产加载成功时跳过原程序化金字塔/门柱/台阶/发光门板（旧 PMC 与方块全部不再创建），改由新静态网格组件承担可视化；`Fires[14..16]` 外部火光/点光保持；新碰撞用碰撞网格。若新资产缺失，自动回退到原程序化实现（零回归风险）。
   - **方案 B（零代码临时预览）**：仅在 G 点附近做临时预览 Actor（非持久、不保存关卡），但**必须同时隐藏旧程序化塔/门组件**，否则旧 PMC 方块会穿出新门房并在洞口处形成“假门板”阻挡；因此方案 B 只适合作为验证过渡，不作为正式交付形态。
4. **懒加载与显存**：
   - `SM_Palace_GateTunnel` + `SM_Palace_GateFlanks`：仅当主角/相机距 G 洞门中心 `(661.5,-151.9)` ≤ 140 m（14000 cm）或进入 G 预览时加载/显示；远离则隐藏并允许 GC/流送释放（复用 `DARK_RUINS_PASS01` 的懒加载思路，但其是只读参考，本目录不修改它）。
   - `SM_Palace_BlackPyramid`：始终可见/流送，LOD 阈值按 §3；主塔 3 个材质槽、约 136k 三角 LOD0，远景降到 LOD2（18k）/LOD3（2k）。
   - 4GB 显存：2K 压缩贴图预算约 140–155 MB；不启用 VT、不整包导入 `DarkRuinsSample`；核对 `r.Streaming.PoolSize` 维持工程低配值（≤1024 MB）。
   - 新点光（如需照亮隧道/洞口）：只在 G 140 m 内启用，无阴影、无体积散射、`AttenuationRadius ≤ 1400–1800 cm`；建议内隧道 5 盏 + 外 2 盏（位置见 `placement.json`），总增量 ≤7 盏，不替代现有 `Fires` 火光。

## 5. 第 5 步：实机验收清单（待用户调度）

- [ ] `/Game/Chaoge/PalaceArt` 下无缺失贴图/材质；资产依赖无 `DarkRuinsSample`、无新插件。
- [ ] 3 个渲染网格 + 2 个碰撞网格本地包围盒与 §3 表一致；LOD 数正确。
- [ ] G 点塔四角/顶点/门轴与 `alignment_check.json` 一致；无旧 PMC 重复/穿插。
- [ ] 低洞门 3.05×1.68 m 可蹲行通过；隧道内无阻塞，走到 X=46 m 端环有开口；端环外若尚未接大殿，应有临时黑幕/墙体或后续场景接续（本资产端环本身不封口）。
- [ ] 不改变 `ThreeBodyWorldData`、巨摆 13 座/7 站位、Fires、守卫/对话/预言等逻辑数据。
- [ ] 4GB 低配：连续运行后无 D3D12 OOM/显存告警；`Stat GPU`/`stat memory` 与帧耗时记录；A–B 远处懒加载未触发（assets_loaded=0）。
- [ ] 截图复核：Selected Viewport PIE 中白天/寒夜/蓝日与近洞口，与 `Exports/Previews/` 对照。
- [ ] 回滚演练：移除 PalaceArt 运行时覆盖后恢复原程序化塔/门与碰撞，存档/日志无残留。

## 6. 回滚

- 未应用前：本目录完全独立；不接入即无影响。
- 若应用了运行时补丁：按 `Patches/README.md` 逆序撤销并删除导入到 `/Game/Chaoge/PalaceArt` 的资产；本目录 `Scripts/rollback_palaceart.py --plan/--apply` 可只清除 `Stage/World/PalaceArt` 自有暂存（不影响正式工程）。
