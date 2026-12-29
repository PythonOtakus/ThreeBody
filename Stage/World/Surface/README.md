# ChaogeUE5 Stage Surface — 真实 PBR 地表贴图与 UE5.9 接入包

> **当前状态（2026-12-21 更新）**：
> - 6 张 CC0 Poly Haven 2K 真实贴图已下载并校验（**19.64 MiB / 20,594,628 字节 < 40 MiB**）。
> - **集成会话已在真实 UE 5.9（`5.9.0-61469031+++UE5+Release-5.9`）中执行 `import_surface_ue.py` 并成功**：`import_report.json` 为 `status=ok`，日志 `Success - 0 error(s), 2 warning(s)`（仅显卡驱动版本提示），7 个真实 `.uasset` 已写入 `ChaogeUE5/Content/Chaoge/Surface/`（详见第 8 节）。
> - **C++ 补丁已由集成会话合入当前 `Source/ChaogeUE5/ChaogeLandscape.cpp`**（当前 Source 与补丁后版本完全一致）；本会话始终只在 `Stage/World/Surface/` 写入，未自行运行 UE 或编译。完整工程编译当时仍被其它并行文件（`ChaogeHUD.cpp`、`ChaogeHeroAppearance.cpp`）的错误阻塞，与本补丁无关；剩余步骤是集成会话完成构建与实机截图验收。

## 1. 交付内容

```text
ChaogeUE5/Stage/World/Surface/
├─ README.md                                  # 本说明（接入步骤 / 材质逻辑 / 调参）
├─ CREDITS.md                                 # 来源、CC0 授权链接、逐文件 MD5/大小/原始直链
├─ VALIDATION.md                              # 离线校验 + 真实 UE 导入/构建日志核对记录
├─ manifest.json                              # 机器可读清单：API 链接、哈希、尺寸、导入配置、亮度统计
├─ import_report.json                         # 真实 UE 5.9 执行导入脚本后写出的成功报告（status=ok）
├─ Textures/
│  ├─ sandy_gravel_02_diff_2k.jpg             # 荒漠砂砾 Diffuse（sRGB）
│  ├─ sandy_gravel_02_nor_dx_2k.jpg           # 荒漠砂砾 Normal DX（线性，绿向下）
│  ├─ sandy_gravel_02_rough_2k.jpg            # 荒漠砂砾 Roughness（线性）
│  ├─ rock_boulder_dry_diff_2k.jpg            # 浅色风化岩 Diffuse（sRGB）
│  ├─ rock_boulder_dry_nor_dx_2k.jpg          # 浅色风化岩 Normal DX（线性，绿向下）
│  └─ rock_boulder_dry_rough_2k.jpg           # 浅色风化岩 Roughness（线性）
├─ Scripts/
│  ├─ import_surface_ue.py                    # 【在 UE 5.9 Editor 内运行】导入贴图 + 生成 PBR 材质 uasset
│  ├─ fetch_polyhaven.py                      # 官方 API 重新下载/校验（--verify 可离线复核）
│  └─ check_package.py                        # 本交付包离线总检（哈希/尺寸/预算/脚本/补丁/文档）
├─ Patches/
│  └─ ChaogeLandscape_SurfacePBR.patch        # 仅改 Source/ChaogeUE5/ChaogeLandscape.cpp 的统一 diff
└─ Docs/
   └─ zone_preview_sim.jpg                    # 离线像素模拟的 22 分区样张（非 UE 截图，仅供调色对照）
```

**已由集成会话在真实 UE 5.9 中生成**（本会话未运行 UE；产物位于项目 `Content/`，不属于本会话写入范围）：

```text
ChaogeUE5/Content/Chaoge/Surface/Textures/T_Chaoge_Gravel_D.uasset   (4,102,383 字节)
ChaogeUE5/Content/Chaoge/Surface/Textures/T_Chaoge_Gravel_N.uasset   (5,316,166 字节)
ChaogeUE5/Content/Chaoge/Surface/Textures/T_Chaoge_Gravel_R.uasset   (1,736,888 字节)
ChaogeUE5/Content/Chaoge/Surface/Textures/T_Chaoge_Rock_D.uasset     (3,442,019 字节)
ChaogeUE5/Content/Chaoge/Surface/Textures/T_Chaoge_Rock_N.uasset     (3,313,252 字节)
ChaogeUE5/Content/Chaoge/Surface/Textures/T_Chaoge_Rock_R.uasset     (2,711,292 字节)
ChaogeUE5/Content/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.uasset (60,556 字节)
ChaogeUE5/Stage/World/Surface/import_report.json                            # 真实 UE 写出的导入结果（status=ok）
```

## 2. 资产选择（2 套，2K，D + Normal DX + Rough）

| 套 | Poly Haven 资产 | 作用 | 文件数 / 字节 |
| --- | --- | --- | --- |
| Gravel | [`sandy_gravel_02`](https://polyhaven.com/a/sandy_gravel_02)（Sandy Gravel 02） | 暖砂砾荒漠底材；在冷色分区通过亮度归一化调色去饱和为**灰色冻土/沙砾**（不额外下载第三套） | 3 张 / 11,141,745 字节 |
| Rock | [`rock_boulder_dry`](https://polyhaven.com/a/rock_boulder_dry)（Rock Boulder Dry） | 浅色风化岩：裂隙、剥落、风化壳与粗糙度细节，用于岩层/玄武岩分区 | 3 张 / 9,452,883 字节 |

- 全部来自 Poly Haven 官方公开 API / CDN，**CC0 1.0**，无需密钥、无付费；作者、逐文件 MD5/SHA-256 与原始直链见 [`CREDITS.md`](CREDITS.md)。
- 选择理由：`sandy_gravel_02` 是 Namaqualand 荒漠砂砾，含细砂与散砾；`rock_boulder_dry` 为浅灰米色干风化岩，层理与粗糙度变化强。`gravel_stones` 过暗像沥青，`sandy_gravel` 过于均匀，`ground_grey` 无法提供浅色岩石，均未落盘。
- 灰度冻土/砾石的处理：对 `CoolGravel / Slate / ColdMud / FrostBlue / Frost / Snow` 提高 `TintStrength`（0.82–0.92），用调色板冷灰/霜蓝乘以砂砾贴图自身亮度细节，既保留真实砂砾凹凸细节，又消除褐色底调、保持原地貌冷色分区。

## 3. 快速接入（集成会话执行）

> **当前仓库已完成的步骤**：步骤 1（真实 UE 5.9 导入）与步骤 2（补丁合入 Source）已由集成会话完成；下表保留完整可复现流程。重复执行步骤 1 是幂等的（原地重建材质）；步骤 2 在当前 Source 上应使用 `git apply --check --reverse` 确认“已应用”，不要再次正向 `git apply`。

### 步骤 0：离线复核（不需要 UE）

```powershell
cd E:\Projects\ThreeBody
python ChaogeUE5\Stage\World\Surface\Scripts\fetch_polyhaven.py --verify
python ChaogeUE5\Stage\World\Surface\Scripts\check_package.py
```

预期：`VERIFY OK: 6 files, 20594628 bytes (19.64 MiB), 2048x2048, CC0 Poly Haven`；`check_package.py` 全部 PASS。

### 步骤 1：在 UE 5.9 Editor 中运行导入脚本（先生成 uasset）

- **编辑器界面**：打开 `ChaogeUE5.uproject` → `Tools` → `Execute Python Script...` → 选择 `E:\Projects\ThreeBody\ChaogeUE5\Stage\World\Surface\Scripts\import_surface_ue.py`。
- **无界面命令**（引擎已可由集成会话使用时）：

```powershell
& "<UE_ROOT>\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" `
  "E:\Projects\ThreeBody\ChaogeUE5\ChaogeUE5.uproject" `
  -run=pythonscript `
  -script="E:\Projects\ThreeBody\ChaogeUE5\Stage\World\Surface\Scripts\import_surface_ue.py" `
  -AllowCommandletRendering -unattended -nopause -nosplash -stdout -FullStdOutLogOutput
```

脚本行为（幂等，可重复运行）：

1. 对照 `manifest.json` 复核 6 张源文件的大小、MD5（同时等于官方 API MD5）、SHA-256、2048×2048 尺寸与 <40 MiB 预算；失败立即中止，不生成半成品。
2. 导入贴图到 `/Game/Chaoge/Surface/Textures`：`T_Chaoge_{Gravel|Rock}_{D|N|R}`。
   - Diffuse：`sRGB=True`、`TC_DEFAULT`、`TEXTUREGROUP_WORLD`
   - Normal DX：`sRGB=False`、`TC_NORMALMAP`、`TEXTUREGROUP_WORLD_NORMAL_MAP`、`FlipGreenChannel=False`（保持 DirectX 绿向下）、开启 `normalize_normals`
   - Roughness：`sRGB=False`、`TC_MASKS`、`TEXTUREGROUP_WORLD`
3. 创建/复用 `/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR`，重建完整节点图，`recompile_material` 并校验 12 个贴图参数、4 个标量参数、1 个向量参数均存在，最后保存所有资产。
4. 写 `Stage/World/Surface/import_report.json`；日志出现 `[ChaogeSurface] SUCCESS: ...` 且报告 `"status": "ok"` 才算成功。

> 若脚本报错：查看 `import_report.json` 的 `error` / `traceback` 与 UE Output Log 中的 `[ChaogeSurface] FAILED`。不要跳过失败继续接入；脚本不会修改任何源贴图或工程配置。

### 步骤 2：应用 C++ 接入补丁（仅 1 个源文件）

```powershell
cd E:\Projects\ThreeBody
# 未合入时：
git apply --check ChaogeUE5\Stage\World\Surface\Patches\ChaogeLandscape_SurfacePBR.patch
git apply ChaogeUE5\Stage\World\Surface\Patches\ChaogeLandscape_SurfacePBR.patch
# 当前仓库已合入（Source 与补丁后版本一致）时，应看到：
git apply --reverse --check ChaogeUE5\Stage\World\Surface\Patches\ChaogeLandscape_SurfacePBR.patch
```

- 补丁只改 `ChaogeUE5/Source/ChaogeUE5/ChaogeLandscape.cpp`：新增 `#include "Materials/MaterialInterface.h"`、22 分区预设表 `TerrainPBRPreset()`、`BuildVisualTerrain()` 开头载入母材质，以及把各 Section 的材质赋值从纯色 `GetMaterialHex()` 改为 PBR 动态实例（创建失败/资产缺失时自动回退 `GetMaterialHex()`）。
- **不改** `ChaogeWorldDirector.h/.cpp`、`ChaogeLandscape.h`、`ChaogeUE5.Build.cs`、`Config`、碰撞地形、玩法、路线、火源或 HUD；不需要新增 UPROPERTY（MID 加入既有 `MaterialRoots` 强引用，局部 `TerrainMIDs` 仅作查找缓存）。
- 如果集成期间 `ChaogeLandscape.cpp` 被其它分工修改导致补丁拒绝：按 `Patches/ChaogeLandscape_SurfacePBR.patch` 的 4 处 hunk 手工合入即可（include、`TerrainPBRPreset` 表、函数入口载入、Section 材质赋值）；逻辑不依赖行号。
- 注意：`Stage/World/Land/Source/ChaogeLandscape.cpp` 是早期副本，**不是**本补丁目标；当前真实源文件是 `Source/ChaogeUE5/ChaogeLandscape.cpp`。

### 步骤 3：编译并运行（集成会话）

按项目现有构建流程重编 Editor 模块并启动（`-game`）。启动后检查日志：

- 成功：`Land PBR 地表已启用：M_ChaogeTerrain_PBR（绝对世界 XY 双尺度 + 22 分区实例调色）。`
- 若出现 `Land 未找到 /Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR...`：说明步骤 1 未成功或资产路径不对，此时地表仍显示原纯色，不会崩溃。

### 步骤 4：实机验收清单

1. **真实 PBR 细节**：近景地表可见砂砾颗粒与法线起伏，岩石陡坡可见裂隙/风化壳，不再是平涂色块。
2. **地貌分区保持**：A 区灰白霜/霜蓝/冷泥仍在；B 区暖赭褐与不规则焦土仍在；中东部冷灰砾原呈冷灰砂砾；陡坡层理岩带呈浅色/灰/玄武岩质感。
3. **去平铺/去条纹**：不出现沿世界 X 轴的水平条带；远处不出现明显的 3.125 m 重复网格。
4. **法线强度**：砂砾与岩石受光有细节但不“塑料/油炸”；若过强，按第 6 节降低 `NormalStrength`。
5. **无回归**：无接缝开裂/闪烁；脚底碰撞、脚印带、金线、火塘、水面、层岩/碎石实例位置与原先一致；日志无材质缺失/编译错误。
6. **性能**：记录帧率/`stat unit` 与显存；低配内部约 858×482 下应无显著掉帧（见第 5 节）。

## 4. 材质与 C++ 接入逻辑

### 4.1 母材质 `M_ChaogeTerrain_PBR`

- 类型：Opaque / DefaultLit / Tangent-space Normal；无 WPO、无 Tessellation、无 Translucency、无移动端专门分支。97 个表达式，**12 个纹理采样**（2 套 × D/N/R × 近/远双尺度）。
- **绝对世界 XY UV**：`WorldPosition.xy`（单位 cm，朝歌地形位于世界 XY 平面），不依赖网格 UV0；现有 `BuildVisualTerrain` 写入的 `UV0 = (X*0.08, Z*0.08)` 保持不动。
- **旋转双尺度去平铺**：`UV = Rot(θ) · WorldXY_cm · scale + offset`。
  源贴图 `sandy_gravel_02` 的行均值起伏明显大于列均值（有水平沉积/风蚀带），若近远尺度同向对齐世界轴，会放大成横向重复条纹；因此近/远尺度采用不同旋转角并加相位偏移：

| 套 | 近尺度重复 / 旋转 | 远尺度重复 / 旋转 / 相位偏移 | 远尺度权重 `MACRO_MIX` |
| --- | --- | --- | --- |
| Gravel | 3.125 m（`0.0032 /cm`），`+28°` | 11.765 m（`0.00085 /cm`），`-34°`，`(0.37, 0.61)` | 0.38 |
| Rock | 3.704 m（`0.0027 /cm`），`+17°` | 15.873 m（`0.00063 /cm`），`-46°`，`(0.19, 0.43)` | 0.38 |

- **反照率（保留 22 分区调色）**：

```text
G_D = lerp(GravelD_near, GravelD_far, 0.38)
R_D = lerp(RockD_near,   RockD_far,   0.38)
D_raw = lerp(G_D, R_D, RockAmount)
LumaNorm = lerp( dot(G_D, 0.2126/0.7152/0.0722) / 0.198,
                 dot(R_D, 0.2126/0.7152/0.0722) / 0.345, RockAmount )
BaseColor = saturate( lerp(D_raw, ZoneTint * LumaNorm, TintStrength) )
```

  - `0.198` / `0.345` 是两套 Diffuse 的实测平均线性亮度（`manifest.json` 的 `statistics.mean_linear_luma` 为 0.19791 / 0.34545）。
  - `TintStrength=0` 为原始照片色；`1` 为完全采用调色板色相/明度但保留照片亮度细节。暖区取 0.58–0.74 保留砂砾原色，冷区取 0.82–0.92 转为冷灰冻土/砾石，浅岩取 0.28 保留风化岩原色，深岩/玄武岩/焦土取 0.66–0.88 压暗。
  - `ZoneTint` 由 C++ 用 `Chaoge::FromHex(PaletteHex(Pal))` 写入（sRGB→线性）；现有 `PaletteHex` 调整会自动跟随。
- **法线**：4 张 normal DX 采样各自 `RGB*2-1` 解码并归一化 → 先各自近/远混合 → 再按 `RockAmount` 混合 → 提取切空间 XY 乘以 `NormalStrength`，与原 Z 经 `AppendVector` 重组后再归一化。默认 `NormalStrength=0.78`，C++ 预设 0.68–0.88（适度，不压过几何法线）。
- **粗糙度**：近/远双尺度混合 → 按 `RockAmount` 混合 → 乘 `RoughnessScale` → `max(..., 0.30)`、`min(..., 0.96)`；Specular 固定 0.35（干燥低光泽非金属）。
- **无额外贴图通道**：仅使用遮罩表列出的 6 个文件；未下载/未引用 ARM、Displacement、AO。

### 4.2 C++ 动态实例（现有分区机制的直接延伸）

现有 `BuildVisualTerrain` 已经按 `PickTerrainPalette()` 把每个瓦片拆成 22 个调色板 Section。补丁保留这一结构，只把每个 Section 原先的 `GetMaterialHex(PaletteHex(Pal))` 替换为 `UMaterialInstanceDynamic::Create(TerrainPBR, this)`：

```cpp
Mat->SetVectorParameterValue(FName(TEXT("ZoneTint")), Chaoge::FromHex(PaletteHex(Pal)));
Mat->SetScalarParameterValue(FName(TEXT("TintStrength")), Preset.TintStrength);
Mat->SetScalarParameterValue(FName(TEXT("RockAmount")), Preset.RockAmount);
Mat->SetScalarParameterValue(FName(TEXT("NormalStrength")), Preset.NormalStrength);
Mat->SetScalarParameterValue(FName(TEXT("RoughnessScale")), Preset.RoughnessScale);
MaterialRoots.Add(Mat);     // 既有 UPROPERTY 强引用，防 GC
TerrainMIDs.Add(Pal, Mat);  // 单次 BuildVisualTerrain 内 22 个分区共用
```

- 3 块可见地表共用同一批 22 个 MID；远处粗网格与 A–B 精修层重叠带由精修层抬升 2.2 cm（既有逻辑），不会争抢材质。
- 材质 uasset 缺失时 `if (!Mat) Mat = GetMaterialHex(...)` 回退旧纯色，因此 C++ 可先编译，但**推荐先跑导入脚本再启动游戏**。

### 4.3 22 分区预设表（`Patches/ChaogeLandscape_SurfacePBR.patch` 中 `TerrainPBRPreset`）

| # | 调色板枚举 | 色值 | TintStrength | RockAmount | NormalStrength | RoughnessScale | 预期观感 |
| ---: | --- | --- | ---: | ---: | ---: | ---: | --- |
| 0 | P_Sand | `#C39A69` | 0.58 | 0.00 | 0.72 | 1.00 | 暖砂砾，保留较多原色 |
| 1 | P_Ochre | `#A97B52` | 0.60 | 0.00 | 0.74 | 1.00 | 赭黄砂砾 |
| 2 | P_Rust | `#95613F` | 0.64 | 0.00 | 0.76 | 1.00 | 锈赭土 |
| 3 | P_Sienna | `#7D533D` | 0.64 | 0.00 | 0.76 | 1.00 | 赭褐土 |
| 4 | P_Umber | `#61483A` | 0.68 | 0.00 | 0.78 | 1.00 | 深赭褐土 |
| 5 | P_DarkEarth | `#47372F` | 0.72 | 0.00 | 0.78 | 1.02 | 暗土 |
| 6 | P_WarmGrey | `#817569` | 0.68 | 0.00 | 0.74 | 1.00 | 暖灰砾 |
| 7 | P_WarmSlate | `#6E6258` | 0.74 | 0.00 | 0.78 | 1.00 | 暖板岩灰砾 |
| 8 | P_CoolGravel | `#6A7075` | 0.82 | 0.00 | 0.82 | 1.00 | 冷灰砾（砂砾去饱和） |
| 9 | P_Slate | `#525B64` | 0.84 | 0.00 | 0.82 | 1.00 | 板岩灰砾 |
| 10 | P_ColdMud | `#6D7982` | 0.86 | 0.00 | 0.80 | 1.00 | 冷灰冻土/砾石 |
| 11 | P_FrostBlue | `#A5B7C3` | 0.88 | 0.00 | 0.74 | 1.00 | 霜蓝冻土 |
| 12 | P_Frost | `#CEDADF` | 0.90 | 0.00 | 0.72 | 1.02 | 霜白地表 |
| 13 | P_Snow | `#E6ECEF` | 0.92 | 0.00 | 0.68 | 1.04 | 雪白微起伏 |
| 14 | P_RockLight | `#8A7F71` | 0.28 | 1.00 | 0.84 | 1.00 | 浅色风化岩（照片本色为主） |
| 15 | P_RockMid | `#5F5B56` | 0.42 | 1.00 | 0.88 | 1.00 | 中灰层岩 |
| 16 | P_RockDark | `#3C3B3C` | 0.66 | 1.00 | 0.88 | 1.00 | 深灰岩 |
| 17 | P_Basalt | `#30343A` | 0.78 | 1.00 | 0.86 | 1.00 | 玄武岩 |
| 18 | P_Scorch | `#272220` | 0.84 | 0.15 | 0.80 | 1.02 | 焦土混入少量岩屑 |
| 19 | P_Char | `#342922` | 0.88 | 0.20 | 0.82 | 1.04 | 炭化土，稍粗糙 |
| 20 | P_Ash | `#4A4038` | 0.80 | 0.10 | 0.74 | 1.06 | 灰烬，最粗糙 |
| 21 | P_DryOlive | `#6D694D` | 0.72 | 0.00 | 0.76 | 1.02 | 枯橄榄土 |

![22 分区离线调色模拟（非 UE 截图）](Docs/zone_preview_sim.jpg)

> 上图为**离线像素公式模拟**（同一材质公式 + 真实 2K 贴图/旋转双尺度 + 表中参数），仅供集成方对照分区色相与明暗，不代表最终 UE 光照/截图效果，也不是引擎生成的预览。

## 5. 低性能预算与打包注意事项

- **绘制调用不增加**：仍是原 `BuildVisualTerrain` 的 3 块网格、原 Section 划分与三角形数，仅把 Section 材质从 BasicShapeMaterial 换成 PBR MID；无新增组件/实例/投影/碰撞。
- **着色成本**：单个 Opaque DefaultLit 材质，每像素 **12 次纹理采样** + 97 节点图（含 6 次法线归一化等算术）；无 WPO、无位移、无透明、无逐帧参数更新。对 RX5600 4GB 的 LowSpec 默认内部分辨率（1280×720 × 67% ≈ 858×482）属于可控开销；若原生 1080p 且同屏其它效果吃紧，优先按项目既有画质开关或降低远尺度法线/粗糙度采样支路（需改脚本，去平铺效果略降）。
- **贴图显存估算**：6 张 2K 压缩后约 18.7 MiB（2×Diffuse BC1 + 2×Normal BC5 + 2×Masks），含 mip 约 25 MiB；纹理按需流送，`never_stream=False`，不占 1024 MiB 流送池的主要份额。
- **打包提示（重要）**：C++ 用 `LoadObject` 字符串路径载入材质，未建立硬引用。本工程当前用 `-game` 直接读 `Content/` 不受影响；若未来执行 Cook/打包，请把 `/Game/Chaoge/Surface` 加入 `DirectoriesToAlwaysCook`（项目设置或 `DefaultGame.ini`，由集成/打包会话处理），否则打包版可能缺少这两个目录并回退纯色。

## 6. 调参与排错

- **调分区观感**：改 `Patches/ChaogeLandscape_SurfacePBR.patch` 合入后的 `TerrainPBRPreset` 表，重编 C++：
  - 某分区太“照片原色/太灰”：调该行 `TintStrength`（越高越贴近 `PaletteHex` 的色相/明度）。
  - 想让某土色分区混入岩屑：提高 `RockAmount`（0–1）。
  - 法线过强/过弱：调该行 `NormalStrength`（0.65–0.90 为适度区）。
  - 太亮/太暗先调 `TintStrength`（照片本色亮度与 `PaletteHex` 亮度不同）；`RoughnessScale` 只改高光宽窄，不改变颜色。
- **调材质结构**（改 `Scripts/import_surface_ue.py` 后重跑步骤 1，材质原地重建）：
  - `UV_SPECS`：近/远重复尺度、旋转角、远尺度相位偏移；若近景砂砾太糊可把 Gravel `near_scale` 从 `0.0032` 增到约 `0.0038`（2.63 m 重复），远尺度随之调整。
  - `MACRO_MIX`：远尺度权重（默认 0.38；增到 0.45 可加强去平铺但细节略软）。
  - `GRAVEL_REF_LUMA` / `ROCK_REF_LUMA`：换贴图时用 `manifest.json` 里新的实测平均线性亮度替换。
  - `SCALAR_PARAMS`：材质默认预览值；实际运行时由 C++ 每个 MID 覆盖。
  - Roughness 夹取范围在 `build_material()` 的 `0.30` / `0.96` 两个常量。
- **常见问题**：
  - `import_report.json` 显示 preflight 失败 → 源贴图被改动/损坏，运行 `fetch_polyhaven.py` 重新从官方 API 拉取。
  - 材质参数校验失败或节点连接失败 → 查看报告 traceback 的节点类/候选引脚；脚本会动态读取 UE 返回的输入引脚名，报错会列出实际引脚列表，便于适配具体 5.9 小版本。
  - 日志出现回退警告 → 确认 `Content/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.uasset` 存在且步骤 1 的 `status` 为 `ok`。

## 7. 本会话已做校验与未做事项

**本会话已做（离线；不修改 Source/引擎/系统，不自行运行 UE/编译）**

- 官方 API 拉取并落盘 6 张 2K JPG；实测 2048×2048、非空、总 20,594,628 字节 < 40 MiB；MD5 同时匹配下载前 API 返回值，SHA-256 入清单。
- 目检 6 张平面图与源贴图统计；离线像素模拟发现 `sandy_gravel_02` 的水平条带，已在材质 UV 中加入近/远独立旋转与相位偏移消除，并输出模拟样张 `Docs/zone_preview_sim.jpg`。
- `import_surface_ue.py`：`py_compile` 通过；在临时目录用模拟 `unreal` 模块端到端干跑两次（首次创建 + 复用重建），得到 6 张贴图、97 个表达式、4 条材质输出连接、12 贴图参数/4 标量/1 向量参数，报告 `status=ok`。
- `ChaogeLandscape_SurfacePBR.patch`：在补丁生成时 `git apply --check` 通过；补丁只触及 `Source/ChaogeUE5/ChaogeLandscape.cpp`，预设表 22 项与 `P_Count` 对齐，C++ 写入的参数名与脚本逐一核对一致。
- `fetch_polyhaven.py --verify` 与 `check_package.py` 通过（当前 `check_package.py` 对已合入的 Source 使用反向检查判定通过）。

**集成会话已在真实 UE 5.9 中执行（不是本会话进程）**

- 2026-12-21 16:08（本地时间）真实 UE 5.9 成功运行 `import_surface_ue.py`：`import_report.json` `status=ok`、`engine_version=5.9.0-61469031+++UE5+Release-5.9`、97 个表达式、12 个采样、`pin_resolution_fallbacks=0`；6 张贴图的 `srgb / compression_settings / flip_green_channel / size_after_import` 全部回读正确；日志汇总 `Success - 0 error(s), 2 warning(s)`（仅 GPU 驱动版本警告），无材质/着色器错误；7 个 `.uasset` 已保存。详见 `VALIDATION.md`。
- 集成会话已把补丁合入 `Source/ChaogeUE5/ChaogeLandscape.cpp`（当前 Source 文本与补丁后版本一致）。当时完整工程构建日志 `Saved/Logs/lowSpec-build-final.log` 在 `ChaogeHUD.cpp`、`ChaogeHeroAppearance.cpp` 报编译错误（其它并行分工，本包未改动），因此**整包最终可执行文件、实机 PBR 画面截图与帧率尚未由本包验证**。

**剩余事项（集成会话）**

- 待其它并行文件编译修复后完成整包构建与实机截图验收（按步骤 4 清单）；如实机观感需要微调，按第 6 节改预设表或脚本后重跑即可。

## 8. 真实 UE 5.9 执行记录（集成会话，2026-12-21 16:08 本地时间）

- 命令形式（见 `Saved/Logs/surface-import.log` 第 32 行）：`ChaogeUE5.uproject -run=pythonscript -script=E:\Projects\ThreeBody\ChaogeUE5\Stage\World\Surface\Scripts\import_surface_ue.py -AllowCommandletRendering -unattended -nopause -nosplash`；日志给出 `Python script executed successfully` 与 `[ChaogeSurface] SUCCESS`。
- 贴图构建格式：Diffuse 与 Rough 为 `TFO_DXT1`，Normal 为 `TFO_BC5`，全部 2048×2048；材质保存前按预期触发了 SM5 着色器映射编译，未出现编译错误。
- 产物清单与大小见第 1 节；`import_report.json` 为真实 UE 写出的原始报告（本会话未改动）。
- 同时段完整构建日志的失败点属于 `ChaogeHUD.cpp` / `ChaogeHeroAppearance.cpp`；`ChaogeLandscape.cpp` 在失败后仍进入编译队列（日志 `[5/11] Compile [x64] ChaogeLandscape.cpp`），没有发现针对本补丁的编译诊断。
