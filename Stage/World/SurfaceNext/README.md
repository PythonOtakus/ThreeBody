# ChaogeUE5 Stage/World/SurfaceNext — 地表第二轮专项（A 三角马赛克 / B 圆饼焦痕）

> 本目录只包含第二轮地表接入物。**未改动 `Source/`、`Content/`、旧 `Stage/World/Surface/`、`Config/` 或任何已有材质/贴图**；本会话未运行 UE、未编译、未联网、未重启编辑器。真实编辑器执行与构建由集成会话完成。

## 交付文件

```text
ChaogeUE5/Stage/World/SurfaceNext/
├─ README.md                                         # 本说明
├─ Scripts/
│  ├─ import_surface_next_ue.py                      # 在常驻 UE5.9 编辑器内执行：只读已有 6 贴图，生成独立新材质
│  └─ check_surface_next.py                          # 离线 mock 干跑 + 副本/补丁静态校验（不启动 UE）
├─ Patches/
│  └─ ChaogeLandscape_SurfaceNext.patch              # 仅修改 Source/ChaogeUE5/ChaogeLandscape.cpp 的统一补丁
└─ Source/ChaogeUE5/
   └─ ChaogeLandscape.cpp                            # 基于 2026-12-21 17:25:49 原版生成的完整副本（保留其并行改动）
```

- 补丁/副本基线：`Source/ChaogeUE5/ChaogeLandscape.cpp`，SHA-256 `2dfbf07bf232861861a27a2d887da2ca58ed365eb157d41e08109456c3a9c976`（67,524 字节，17:25:49；已含并行会话对焦土色值/圆片数量/抖动系数的后续修改）。
- 新材质资产（由脚本在编辑器内生成，本目录不预置 uasset）：`/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend`。
- 旧材质 `/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR` 原样保留，继续供露头岩/碎石小件使用；脚本不会重建、清空或保存它。
- 6 张已有 uasset（`/Game/Chaoge/Surface/Textures/T_Chaoge_{Gravel,Rock}_{D,N,R}`）只读加载，不导入、不改设置、不重复贴图、不保存。

## 接入步骤（集成会话）

### 1）在常驻编辑器中生成独立新材质

1. 保持当前常驻 UE 5.9 编辑器；`Tools → Execute Python Script...` 选择
   `E:\Projects\ThreeBody\ChaogeUE5\Stage\World\SurfaceNext\Scripts\import_surface_next_ue.py`。
   （或用现有 `-run=pythonscript` 流程调用同一脚本；无需重启编辑器。）
2. 成功标志：Output Log 出现 `[ChaogeSurfaceNext] SUCCESS` 且 `Stage/World/SurfaceNext/import_report.json` 中 `"status": "ok"`、`material.status = "created"`。
3. 脚本是幂等的且默认**不重建已存在材质**：再次运行会报告 `material.status = "reused_existing"`、`rebuilt = false`，不改动任何节点/贴图。若确需调整脚本后重生成新材质，请先手动删除新材质资产（不要动旧 `M_ChaogeTerrain_PBR`），或在副本中显式把 `REBUILD_OWN_MATERIAL` 改为 `True`（仍只清理自己的新材质）。

### 2）合入仅 `ChaogeLandscape.cpp` 的补丁（二选一）

```powershell
cd E:\Projects\ThreeBody
# 推荐：只读检查后应用补丁（仅 1 个文件）
git apply --check ChaogeUE5\Stage\World\SurfaceNext\Patches\ChaogeLandscape_SurfaceNext.patch
git apply ChaogeUE5\Stage\World\SurfaceNext\Patches\ChaogeLandscape_SurfaceNext.patch
```

若集成时 `ChaogeLandscape.cpp` 在 17:25:49 之后又被并行修改导致 `git apply` 拒绝：不要整文件覆盖丢失并行改动；按补丁的 17 个 hunks 合入即可（核心为 4 个区域：连续场量/辅助块、`BuildVisualTerrain`、`BuildFootprintTrails`、`BuildScorchedEarth`，其余为对应节注释）。只有确认没有更新并行改动时才直接用副本覆盖 `Source/ChaogeUE5/ChaogeLandscape.cpp`。

- 不新增头文件、不改 `ChaogeUE5.Build.cs`、不改 `ChaogeWorldDirector.h`、不改碰撞/路线/火源/玩法/HUD/Config；`MaterialRoots` 直接持有新 MID。
- 集成会话按现有流程 Live Coding/编译后，在编辑器 Selected Viewport PIE 复核 A/B 画面。若未来 Cook 打包，请把 `/Game/Chaoge/SurfaceNext` 加入 `DirectoriesToAlwaysCook`（本次不改 Config）。

### 3）回滚

```powershell
cd E:\Projects\ThreeBody
git apply --reverse ChaogeUE5\Stage\World\SurfaceNext\Patches\ChaogeLandscape_SurfaceNext.patch
```

旧材质/旧贴图始终未动；新材质 `/Game/Chaoge/SurfaceNext` 目录可留可删（删除只影响新地表，C++ 会自动回退）。

## 问题根因与修复对应

| 验收画面问题 | 根因（旧版） | 本轮修复 |
| --- | --- | --- |
| A 点大面积硬边三角色块 | 每个三角形取三顶点平均后量化到 40 级色阶（22 土霜雪 + 14 岩 + 4 焦土），再拆成独立 Section + 40 个 MID 按面选离散材质 | 彻底移除按面色阶/MID。粗/精修地形各 **1 个 Section**、共用 **1 个新材质 MID**；顶点色写入连续线性掩码（8-bit），跨共享顶点线性插值 |
| A 点霜/雪像白纸、过曝 | 雪色亮、`ZoneTint` 亮度上限 0.56，高 TintStrength 压平照片细节 | 雪/霜改为低饱和冷灰蓝线性色带（雪 stops `#A6B3BC→#B6C2C8`），保留照片亮度细节；材质末段按 `MaxAlbedoLuma=0.44` 限幅（只压不抬），降低雪地曝光并保住层次 |
| 霜/岩/碎石过渡仍受网格影响 | 只有顶点/面级色阶与 dither | 顶点掩码之外叠加 3 层**世界坐标连续噪声**（约 38 m / 6.9 m / 0.95 m，单层 ALU，无纹理采样），在材质内实时扰动冷度/岩性/焦土边界，与网格三角形完全解耦 |
| 缺少可信细颗粒法线 | 旧脚本对 `SAMPLERTYPE_NORMAL` 采样结果又做 `RGB*2-1`，等于二次解码；且被离散色阶与高亮雪色压住 | 新材质直接使用 Normal 采样器已解码的切线法线（仅归一化/混叠，无 `*2-1`），近/远双尺度 + 砾/岩连续混合，XY 乘 `NormalStrength=0.80` 后重组归一化；雪/焦土略降法线强度。绝对世界 XY UV 旋转双尺度，消除平铺与拉伸 |
| B 点黑色圆盘/悬空叠片 | `BuildScorchedEarth` 用 `CylinderMesh` ISM 叠 26 片椭圆圆盘 + 射线烟炱条（并行会话调暖色/减数量后仍是圆片叠层） | **删除全部 Cylinder 圆片、放射烟炱条和 `AddDisc` 逻辑**。焦土/灰烬/碎炭斑改由地形顶点 `BurnWeight/BurnTone`（多瓣 + 缺口 + 零散远斑）+ 新材质世界噪声阈值生成；焦土色带为炭黑→焦褐→暗灰→暖灰→浅灰，叠碎炭/灰烬细斑（不规则边界、非圆盘、非纯黑） |
| B 点“悬空平面”/接地感差 | 贴片按 `VisualHeightM` 悬浮在 2 m 精修网格上，有高差 | 不创建贴片；仅保留 24 段短碎炭（Cube ISM，无碰撞/无投影），按 `FineRenderedHeightM` 沿表面法线半埋，只露约 0.3–0.8 cm |
| 脚印太黑太整齐 | 3 个 Section 纯色 `#241C18/#1D2227` 靴底 + `#7B7368` 土缘，规则轮廓、抬起 0.8/1.6 cm | 整串合成 **1 个 Section**，共用新材质；顶点冷度取 0.16–0.33（暖暗土/灰褐土，不再纯黑），土缘 0.35–0.45；每步径向/前后轮廓抖动、朝向 ±0.11 rad、尺寸 ±10%、横向 ±2 cm 抖动；步幅不变（周文王 0.86 m / 追随者 0.72 m，仍可追踪），微抬降至 0.5/1.0 cm |

## 材质与顶点语义（对接要点）

- **PMC 顶点色 sRGB**：`CreateMeshSection_LinearColor(..., bSRGBConversion=false)`，`FLinearColor` 掩码经 `QuantizeRound` 写成原始字节；UE 材质 `VertexColor` 直接把字节/255 当线性值读取。**不要**改成 `true`，也不需要材质端再做 gamma/linear 转换。
- **通道定义（地形粗/精修 + 焦土）**：
  - `R` = 冷/霜/雪指数（0 暖干土 → 1 雪）
  - `G` = 岩性权重（0 砂砾 → 1 风化岩）
  - `B` = 焦土权重（0 无 → 1 炭化核心）
  - `A` = 岩层层理色阶；`B` 高时平滑切换为焦土灰/炭色阶
- **脚印**：`R` 低冷度土色（0.16–0.33 靴底、0.35–0.45 土缘），`G=0`，`B=0.02`（材质阈值门控确保不会长出焦土斑），`A=0.5`。
- **新材质节点（约 110 个表达式，12 次纹理采样）**：
  - 已有 6 贴图：Gravel/Rock × D/N/R，各近/远 2 次采样 = 12；UV 为绝对世界 XY 旋转双尺度（Gravel 3.125 m@+28° / 11.76 m@-34°；Rock 3.70 m@+17° / 15.87 m@-46°）。
  - 3 个单层 ALU `Noise`（Gradient/Gradient/Value，Levels=1、Quality=1）直接吃 WorldPosition。
  - 1 个紧凑 `Custom` 节点（HLSL）：连续线性土/霜/雪、风化岩、焦土灰烬色带 + 不规则边界/碎炭斑 + 输出 `RockMask/BurnMask/ColdMask/PaletteMix`。无数组、无循环、无纹理采样。
  - 反照率：`lerp(原始照片RGB, 连续调色板 * 照片亮度细节, PaletteMix)`，再按 `MaxAlbedoLuma` 限幅；粗糙度来自真实 R 贴图 + 冷/焦土微调并夹取 `[0.30, 0.96]`；Specular 0.32。
  - 可调标量参数：`NormalStrength=0.80`、`RoughnessScale=1.0`、`MaxAlbedoLuma=0.44`（C++ 建一个 MID 时写入；也可在材质实例里直接预览调整）。
- **回退链**：新材质缺失 → 旧 `M_ChaogeTerrain_PBR` 单一暖砂 MID（无三角马赛克、无按面材质，但无顶点混合/焦土）；旧材质也缺失 → 单一暖砂纯色。新材质存在后旧材质仅用于岩板/碎石小件，互不影响。

## 开销变化

- 可见地形 Section/MID：旧 40 个色阶 Section（+每块同）→ **粗 1 + 精修 1 个 Section，共用 1 个 MID**；构建期不再做 40 桶三角形分类/重映射。
- 脚印：3 Section → **1 Section**；焦土：**26 个 Cylinder 实例（4 个 ISM）全部删除**，保留 24 个半埋 Cube 碎炭（2 个 ISM，无投影/无碰撞）。
- 每像素：12 次原贴图采样（与旧版相同）+ 3 个单层 ALU 噪声 + 1 个自定义色带节点（编译后纯 ALU）；无 WPO、无位移/细分、无透明、无每帧参数更新、无新纹理/RT。
- 旧露头岩/碎石/枯草的构建代码与材质使用保持原样。

## 已做校验与未做事项

已做（离线、只读/临时目录）：
- `Scripts/check_surface_next.py`：**86 项全部 PASS**（mock `unreal` 模块干跑两次：首次生成新材质，第二次复用不重建；旧材质和 6 贴图未被修改/保存；12 采样对应 6 张已有贴图各 2 次；3 个世界噪声、1 个 Custom 节点、3 个标量参数、4 个材质输出；法线链无二次解码；C++ 副本锚点/括号/UTF-8 BOM 检查）。
- `git apply --check ChaogeUE5/Stage/World/SurfaceNext/Patches/ChaogeLandscape_SurfaceNext.patch` 通过（只读，针对当前 Source 基线）。
- 人工核对引擎 5.9 源码：PMC `CreateMeshSection_LinearColor` 默认 `bSRGBConversion=false` 与 `FLinearColor::ToFColor(false)→QuantizeRound`；材质 `SAMPLERTYPE_Normal` 已 `UnpackNormalMap`；`MaterialExpressionCustom::RebuildOutputs` 注册附加输出名；官方 Python 单测中的 `add_custom_input/add_custom_output` 用法；`Noise` 节点 `Position*Scale` 语义与 PCG 脚本枚举名。

未做（按分工禁止/留给集成会话）：
- 未在真实 UE 编辑器执行脚本、未编译 C++、未实机截图；因此真实 Custom HLSL 编译结果、节点实际观感与帧时间为**待集成验收项**。若实机需微调：优先只改材质实例参数（`MaxAlbedoLuma` 0.40–0.48、`NormalStrength` 0.70–0.86）或 `EvaluateTerrainField` 的冷度/焦土范围；改脚本重生成需先删除新材质资产（或副本中显式开启 `REBUILD_OWN_MATERIAL`）。
