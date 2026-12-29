# 材质、贴图与 UV 规格（MATERIALS / UV / PBR）

> 机器可读：`Exports/Textures/texture_manifest.json`、`Source/metadata/sources_manifest.json`、`Source/metadata/bronze_generation.json`。  
> 为兼顾 4GB 显存：统一 2K（青铜 1K），UE 运行时只需 BC / N_DX / R（另可选 AO、青铜 M）；`N_GL` 仅供 Blender，`H`/Displacement 仅作可选高度备份，不必导入 UE。

## 1. 石材贴图集（预烘焙最终值，直接 1:1 连入即所见即所得）

| 材质 | 源素材（CC0） | 最终贴图（`Exports/Textures/Stone/`） | BC 线性均值 (R,G,B) | 法线 XY 保留 | 粗糙度（缩放/夹取） | 全局世界尺度（m/UV 重复） |
|---|---|---|---|---|---|---:|
| `M_Palace_Basalt` | ambientCG `Rock031` 2K-PNG | `T_Palace_Basalt_BC.png` / `_N_DX.png` / `_N_GL.png` / `_R.png` / `_AO.png` / `_H.png` | 0.0330, 0.0346, 0.0345 | 0.66 | ×0.92，夹 0.38–0.95 | **4.0** |
| `M_Palace_Tunnel` | ambientCG `Rock035` 2K-PNG | `T_Palace_Tunnel_*` | 0.0151, 0.0243, 0.0287 | 0.72 | ×0.92，夹 0.38–0.94 | **3.2** |
| `M_Palace_Aged` | ambientCG `Rock062` 2K-JPG | `T_Palace_Outcrop_BC.png` / `_N_DX.png` / `_N_GL.png` / `_R.png` / `_AO.png` / `_H.jpg` | 0.0306, 0.0328, 0.0333 | 0.60 | ×0.94，夹 0.42–0.96 | **3.4** |
| `M_Palace_Floor` | ambientCG `PavingStones127` 2K-PNG | `T_Palace_Floor_*` | 0.0493, 0.0497, 0.0506 | 0.72 | ×1.00，夹 0.55–0.95（防塑料高光） | **3.4** |
| `M_Palace_Core` | 由 `Rock031` 派生的暗缝芯体 BC | `T_Palace_Core_BC.png`（N/R/AO 复用 Basalt） | 约 0.012, 0.013, 0.015 | 0.66 | 同 Basalt | **4.0** |
| `M_Palace_Bronze` | 本任务原创氧化青铜（1K） | `Exports/Textures/Bronze/T_Palace_Bronze_BC.png`、`_R.png`、`_M.png`、`_AO.png`、`_N_DX.png`、`_N_GL.png` | 铜基+铜绿/烟熏/拉丝（见下） | 原始（1.0） | 贴图内 0.22–0.88，均值约 0.425 | **1.2** |

- 颜色空间：`BC` sRGB；`N_DX/N_GL/R/AO/M/H` 全部 Non-Color / Linear。
- 石材法线已在 `prepare_textures.py` 中按上表强度缩放切向 XY、重归一化并输出 DX（UE 用）与 GL（Blender 用）两份，避免两端观感差异；**Basalt/Aged 的强裂纹噪声 PASS 已下调**，避免近景细碎噪点。
- 反照率按真实物理黑玄武岩标定（线性均值 0.03–0.05），不是纯黑 0；暗部仍保留冷/暖高光与细微层次。

## 2. UV 规范

1. **统一世界尺度**：所有同材质砌块/构件（塔身、门房、隧道、退台、门槛）共同使用上表唯一 `tile_m`（米 / 1 次 2K 重复）；不按块大小缩放纹理，保证 1 个石面 1.3 m 与 4 m 具有相同真实纹理尺度。
2. **投影**：每个砌块按模板局部轴（宽 X / 高 Y / 深 Z）做盒式投影（按面法线主轴选 UV 轴），因此 UV 沿块面贴合坡面/门面/顶面。
3. **去重复斜纹**：在 `Assembler.add_template` 中每块独立随机选取 0°/90°/180°/270° 旋转并加 2D 随机偏移（随机种子由块序号/计数器确定，可复现）；4.0 m 尺度下 1–2.5 m 块体只取贴图局部，不会每块重复同一裂纹。
4. **扫描岩**：`SM_Palace_GateFlanks_*` 保留 Poly Haven glTF 原始 UV0；仅在减面时保留 UV，不重排。
5. **青铜**：每块模板盒式投影 + `1.2 m` 世界尺度 + 随机 90° 旋转/偏移；渐变/拉丝方向随机分布，不要求手工无缝对齐。
6. **芯体/盒体**：`add_box` 采用世界/局部外盒投影（Core 4.0 m、PreviewGround 12.0 m 仅预览）；接缝内部暗芯不做第二套 UV。
7. UV 层名统一 `UVMap`；FBX 导出不含第二套 UV/顶点色依赖，材质不依赖顶点色。

## 3. 氧化青铜 PBR（1K 原创）

| 贴图 | 通道/色彩 | 说明 |
|---|---|---|
| `T_Palace_Bronze_BC.png` | sRGB | 铜基（线性 0.205,0.118,0.050）+ 铜绿氧化斑（0.042,0.094,0.078）+ 烟灰（0.014,0.014,0.013）+ 磨亮高点（0.325,0.195,0.085）；拉丝/浇铸流纹沿 U 方向 |
| `T_Palace_Bronze_R.png` | Non-Color 灰度 | 基础 0.33，铜绿 +0.36、烟灰 +0.34、磨亮 -0.14，夹 0.22–0.88；均值 0.425 |
| `T_Palace_Bronze_M.png` | Non-Color 灰度 | 铜面 1.0，铜绿 -0.72、烟灰 -0.20，夹 0.22–1.0；均值 0.815 |
| `T_Palace_Bronze_AO.png` | Non-Color 灰度 | 烟灰/凹处轻微压暗（可选连 AO 或乘 BC 0.5 权重） |
| `T_Palace_Bronze_N_DX.png` / `_N_GL.png` | Non-Color RGB | 由细颗粒 + 拉丝 + 铜绿起伏生成的法线（强度 11.0 梯度），DX/GL 两版 |
| 覆盖统计 | — | 铜绿均值 17.2%，烟熏 10.6%，磨亮 2.1%（面积加权）；禁用纯色新建铜材质 |

## 4. 扫描岩贴图（Poly Haven 2K CC0，暗色冷调协调）

- 路径：`Exports/Textures/Scans/<id>/T_Scan_<id>_{BC,R,AO,N_DX,N_GL}.jpg`，用于实际进入 FBX 的 **6 种**：`namaqualand_cliff_01`、`rock_face_01`、`rock_face_02`、`namaqualand_boulder_04`、`rock_09`、`rock_07`。
- BC：线性去饱和 0.72 + ×(0.40,0.43,0.47)（冷暗岩色，与玄武岩协调但仍保留扫描层次）；`R` 来自 ARM.G，`AO` 来自 ARM.R，法线按 0.72 切向强度重烘焙 DX/GL。
- 材质名 `M_Scan_<id>`，每个扫描网格独占 1 槽；`boulder_01` 已下载但未放入最终 FBX（不需导入）。

## 5. 网格材质槽

| 网格类 | LOD0 槽位 | LOD3/LOD2 变化 |
|---|---|---|
| `SM_Palace_BlackPyramid` | `Core`、`Basalt`、`Aged` | 全部保留 `Core/Basalt/Aged`（LOD3 仅 `Core`） |
| `SM_Palace_GateTunnel` | `Floor`、`Aged`、`Basalt`、`Core`、`Tunnel`、`Bronze` | LOD2 无 `Bronze`、其余同槽；LOD1 同 LOD0 |
| `SM_Palace_GateFlanks` | `M_Scan_namaqualand_cliff_01`、`M_Scan_rock_face_01`、`M_Scan_rock_face_02`、`M_Scan_namaqualand_boulder_04`、`M_Scan_rock_09`、`M_Scan_rock_07` | LOD1 少 `rock_07`，LOD2 仅 4 种主岩 |
| 碰撞 `*_Col` | `Basalt` / `Floor` / `Core`（不渲染） | — |

## 6. UE 材质节点建议（离线规格，未在 UE 内建材质）

对于石材（`Basalt / Tunnel / Aged / Floor / Core`）：
```
BaseColor : T_*_BC (sRGB) ──(可选 Lerp 乘 AO^0.35)──> BaseColor
Roughness : T_*_R  (Non-Color, 灰度直接接 Roughness)
Metallic  : 0.0
Specular  : 0.5（Core 可用 0.35）
Normal    : T_*_N_DX (Non-Color) -> NormalFromHeightMap? 否：直接作为 Normal 贴图，强度 1.0
AO        : 可选接 AO 引脚/环境遮蔽或用 BaseColor × lerp(1, AO, 0.35)
```
对于青铜：
```
BaseColor = T_Palace_Bronze_BC (sRGB)
Roughness = T_Palace_Bronze_R (Non-Color)
Metallic  = T_Palace_Bronze_M (Non-Color)
Normal    = T_Palace_Bronze_N_DX (强度 1.0)
AO        = T_Palace_Bronze_AO (可选)
```
对于扫描岩：`M_Scan_<id>` 使用各自 `BC`→BaseColor、`R`→Roughness、`N_DX`→Normal、`AO` 可选；Metal=0、Specular=0.48。  
> 以上参数已烘焙到最终贴图内，除可选 AO 外无需再调色；如希望压暗/提亮可在材质实例上乘统一标量（建议 Basalt 0.9–1.1 范围微调）。

## 7. 4GB 显存与导入策略

- **压缩格式**：BC7/BC5/BC4（或默认自动 DXT/BC），开启虚拟纹理？**不启用 VT**（避免重蹈大型 VT 依赖）；启用 Streaming，池上限沿用工程现状（≤1024 MB）。
- **运行时仅导入** BC、N_DX、R（青铜加 M）与按需 AO；`N_GL`、`H`、`Preview` 不导入 UE。
- **粗算显存**（2K 压缩）：4 套石材 ×(BC 4 + N 4 + R 2 + AO 2 MB)=48 MB；Core 仅 BC 4 MB；青铜 1K 6 图约 3.5 MB；6 套扫描岩 ×(BC 4 + N 4 + R 2 + AO 2)=72 MB；合计约 **128 MB**（未计 Mip/采样器，远低于 4GB）。如全未压缩约 0.64 GB。
- **Mip / LOD**：开启 Mip；远景 `BlackPyramid` LOD2/3 可切更粗 Mip；靠近 G 才加载 `GateTunnel` 与 `GateFlanks`，远离卸载/隐藏（见 `Docs/UE_IMPORT_PLAN.md`）。
