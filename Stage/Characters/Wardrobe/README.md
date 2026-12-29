# Bo（周文王追随者）正式服饰与青铜短剑 · Wardrobe

> 暂存区：`ChaogeUE5/Stage/Characters/Wardrobe/`。只写本目录，未改 `Source/`、`Config/`、`.uproject`、`Content/` 或原角色 `MHC_Bo_Candidate`；未启动/操作 UE 编辑器，未改其他进程；未下载额外软件；未委派。

![成品总览](Docs/preview/00_contact_sheet.jpg)

**当前状态**：全套服饰与带鞘青铜短剑的真实几何、蒙皮权重、2K PBR 图集、运行时热更新 `.inl`（含内嵌数据）、UE 材质导入脚本、GLB 预览资产及校验报告均已生成。**因分工约束未在真实 UE 编辑器内编译/导入/试穿**；文档明确区分“已实测”和“未测”（见 [Docs/TEST_REPORT.md](Docs/TEST_REPORT.md)）。集成方按 [Docs/INTEGRATION.md](Docs/INTEGRATION.md) 复制两个 `.inl`、加一行 include/一行 `AttachToBo` 并在编辑器运行一次材质脚本即可装配到真实 Bo 角色。

## 实现内容

| 部件 | 实现 |
|---|---|
| 破旧灰麻长袍 | 连续环面网格：领口/肩坡、交领（内浅麻领 + 外袍领带）、前右腿不规则开衩、撕裂不规则下摆、16 条磨破垂须、肘下钟形破袖与袖口布须；左右袖与袍身；前/后 2 块带粗缝线的补丁 |
| 灰紫短斗篷与卷领 | 开放前襟（288° 环绕）、肩背短披片、破边与 12 条垂须、后颈贴体卷领、前左肩青铜圆扣（带环+中心凸钉） |
| 污旧兽皮披肩 | 右肩→右背 146° 覆盖，V 形撕裂口、不规则下摆、27 束毛簇（尖端加深）、斜跨皮绑带 + 4 枚铜铆钉 |
| 腰带与腰饰 | 三层锈红粗布腰带 + 左前结/长短板尾与破须；深褐皮腰带（圆角截面、5 个皮环、尾带）；青铜圆角框扣（框/扣针/中梁/凸钉）；左后腰皮囊（鼓形囊体+翻盖+铜钉+挂环）；左前腰火镰（皮环、钢圈、C 形锻铁火镰、燧石） |
| 青铜短剑（右腰带鞘） | 全长约 50 cm：宽叶形短剑身（全长件在 GLB 中，含 2 处缺刃）、叶形宽护手+剑箍、11 cm 螺旋皮缠柄、双铜箍、双面凸钉圆首；深色鞘身 + 喉箍/中箍/鞘尾铜饰 + 悬挂皮带与皮箍。剑/鞘/铜件全部同一刚性腰带权重，随手挂在右髋 |
| 裹缠与旧靴 | 前臂/小腿按真实身体表面生成的贴体布裹壳（斜向缠绕脊线、土色脏污），脚部贴体软底旧皮靴（压平鞋底、脚踝皮带+铜钉） |

材料配色遵循 `Docs/CAST_REFERENCE.md`：追随者灰紫斗篷 `#6D6176`、灰麻长袍 `#8A7A66`、暗褐兽皮 `#4F4338`、褪色锈红腰带 `#7B4A36`、旧青铜 `#776444`，并整体压冷压暗与周文王棕褐、海人深青+赭红区分。

### 预览图（真实 MetaHuman 偏壮男性身体代理 + Bo 骨架标定；非 Bo 真实脸/发型）

- [正视图](Docs/preview/01_front.jpg) · [四分之三](Docs/preview/02_three_quarter.jpg) · [背面](Docs/preview/03_back.jpg) · [背面四分之三](Docs/preview/04_back_three_quarter.jpg) · [上身近景](Docs/preview/05_upper_closeup.jpg) · [下身近景](Docs/preview/06_lower_closeup.jpg)
- 预览中的光头皮肤人体是 **真实 MetaHuman 固定兼容男性偏壮身体**（`m_med_ovw.dna`，经 Bo 实测骨架点标定）仅作试穿参考，最终由真实 Bo 头/身体/动作替换；详见测试报告。

## 关键实测数字

| 项目 | 数值 |
|---|---|
| 服装+带鞘剑部件 | 145 个部件合并成单一连续可变形 PMC Section（1 Draw Call） |
| 顶点 / 三角 | **17,986 verts / 31,695 tris**（导出时已剔除退化三角） |
| 骨骼槽 / 顶点影响 | 77 个 Bo 骨架关节槽；每顶点最多 4 骨，权重和恒为 1.0（量化 255） |
| 运行时几何数据 | 657,806 B 二进制 → Base64 后 `ChaogeBoWardrobeData.inl` **912,417 B**；运行时代码 `ChaogeBoWardrobe.inl` **19,453 B** |
| 顶点格式 | 26 B：int16×3 位置(0.1mm)、int8×3 法线、uint16×2 UV、uint8×4 顶点色、uint8×4 关节、uint8×4 权重 |
| 图集 | 2048×2048，4×2 分区（每区 512×1024），8 种材质共用 1 个材质/1 个 Section |
| 贴图 | BC 9.24 MB、N(DX) 3.79 MB、N_GL 3.79 MB、ORM 6.23 MB（源 CC0 贴图 20 张 12.8 MB 一并保留） |
| LBS 绑定数值测试 | 绑定姿态位置误差 7.7e-6 cm、法线误差 5.1e-3；合成旋转姿态位移 2.56 cm 且有限无 NaN |
| GLB 预览 | `Bo_Follower_Outfit.glb` 2.84 MB；`Bo_BronzeSword.glb` 2.01 MB（内嵌 JPEG 图集，未带顶点色脏污乘子） |
| 本目录总体积 | 约 **42.5 MB / 55 文件**（含源贴图、预览、GLB、文档） |
| 静态/模拟质检 | `check_wardrobe_assets.py` 44 项全部通过、0 错误；材质脚本 mock 流程通过（非真实 UE） |

## 目录

| 路径 | 用途 |
|---|---|
| `Source/ChaogeBoWardrobe.inl` | **热更新运行时**：Bo 骨架解析、Base64 解码、4 骨 LBS、30Hz 可调 Ticker、材质回退、生命周期 API |
| `Source/ChaogeBoWardrobeData.inl` | 生成的内嵌几何/权重/UV/顶点色/关节名表（与 `.inl` 成对复制） |
| `Scripts/import_bo_wardrobe_ue.py` | 集成方在 UE 编辑器 Python 运行：导入 3 张图集、建 `/Game/Chaoge/Wardrobe/M_BoWardrobe`（幂等） |
| `Scripts/build_bo_wardrobe.py` | Blender 后台程序化服装建模：读取真实 DNA/Bo 骨架标定、身体降面壳、连续布料/皮具/短剑 |
| `Scripts/bo_dna.py` `dna_v25.py` | 只读解析 MetaHuman DNA v2.5（真实身体网格/342 骨/权重）及 Bo 骨架标定 |
| `Scripts/make_texture_atlas.py` `fetch_polyhaven_cc0.py` | 从 CC0 1K 贴图生成 2K 8 分区 PBR 图集 / 下载登记脚本 |
| `Scripts/render_bo_wardrobe.py` | Blender Cycles CPU 成品预览渲染（6 视图）+ GLB 导出 |
| `Scripts/export_bo_runtime.py` `bo_export.py` | 量化/打包运行时数据 `.inl`，剔除退化面并统一绕序 |
| `Scripts/validate_wardrobe.py` `check_wardrobe_assets.py` `make_manifest.py` | LBS/穿模实测、静态+模拟质检、清单哈希 |
| `Assets/Textures/` | `T_BoWardrobe_BC.png`、`T_BoWardrobe_N.png`(UE DX)、`T_BoWardrobe_N_GL.png`(Blender)、`T_BoWardrobe_ORM.png`、BC 小预览 |
| `Assets/Source/PolyHaven/` | 5 组官方 CC0 1K 源贴图 + `sources.json`（URL/作者/许可/大小/SHA-256） |
| `Assets/Export/` | `Bo_Follower_Outfit.glb`、`Bo_BronzeSword.glb`（独立全剑，护手在原点、刃朝 +Z，供后续手持/图标） |
| `Docs/INTEGRATION.md` | 复制/包含/挂载/材质导入/状态切换/回滚/验收清单 |
| `Docs/TEXTURE_SOURCES.md` | CC0 来源、处理方式、UE 贴图设置 |
| `Docs/TEST_REPORT.md` | 实测结果、未测清单、代理拟合边界、红线对照 |
| `Docs/ASSET_MANIFEST.json` `check_report.json` `validation_metrics.json` `runtime_data_report.json` `texture_atlas_layout.json` `bo_skeleton_landmarks.json` | 机器可读清单与报告 |

## 30 秒接入

```powershell
# 由集成方在合并时执行（本会话未改 Source）
$w = "ChaogeUE5\Stage\Characters\Wardrobe"; $src = "ChaogeUE5\Source\ChaogeUE5"
Copy-Item "$w\Source\ChaogeBoWardrobe.inl","$w\Source\ChaogeBoWardrobeData.inl" $src -Force
```

```cpp
// 在任一现有 .cpp（例如 ChaogeGameMode.cpp）的文件作用域末尾加一行：
#include "ChaogeBoWardrobe.inl"

// 在 Bo（真实 MetaHuman 角色）已生成并拿到其身体 USkeletalMeshComponent 后调用：
ChaogeWardrobe::AttachToBo(BoActor, BoBodyMeshComponent);
```

随后在编辑器 Python 执行一次 `Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py`（创建材质与贴图），并隐藏 Bo 装配体自带的默认白 T 恤/短裤 `MHC_Bo_Candidate_Outfits`。完整说明、API、状态切换和回滚见 [Docs/INTEGRATION.md](Docs/INTEGRATION.md)。

## 边界与未测（务必先读）

- **未编译/未运行 UE C++**：`.inl` 逐项对照本机 UE 5.9 头文件签名（`CreateMeshSection_LinearColor`、`UpdateMeshSection_LinearColor`、`GetComponentSpaceTransforms`、`FTSTicker` 等）并做括号/标记静态校验，但受“不可操作编辑器/不改 Source/不可另启进程”约束未编译，首次合入需 Live Coding 或完整构建验证。
- **未在真实 UE 运行材质导入脚本**：仅完成 `py_compile` 与 mock 物体流程（15 节点、3 个贴图参数）；真实 `MaterialEditingLibrary` 的引脚名已沿用工程 `Stage/World/SurfaceNext` 的已验证写法，首次运行请查看 `Docs/import_bo_wardrobe_report.json`。即使材质未导入，`.inl` 也会退回 `BasicShapeMaterial` 暖暗色保证几何可见。
- **拟合对象是 Bo 实测骨架 + 同源真实 MetaHuman 偏壮身体代理**：不是直接对 `MHC_Bo_Optimized` 的压缩 Body DNA 拟合（该 DNA 在 `.uasset` 内 Oodle 压缩，未逆向 UE 包）。Bo 的 67 根主骨（含骨盆/脊柱/颈/头/肩/臂/手实测组件位置）来自另一会话只读构建日志，用于把 `m_med_ovw.dna` 身体轴向标定到 Bo（身高 1.829 m）。真实 Bo 体表若更宽/更瘦，可能出现局部穿插，需按测试报告中的清单实机复核；衣袍/斗篷/兽皮均为单层双面布（无布料物理）。
- **未测**：真实 Bo 骨架下的逐帧观感/帧耗时、材质导入后的最终 PBR 观感、PIE/动画/手柄持剑、衣服随蹲伏/奔跑的大幅穿插、默认白 T 恤隐藏由集成方完成、Bo 头/发型未改（参考文档中“降低现代侧分刘海”属头部/发型分工，不在 Wardrobe 范围）。
- **素材合规**：只下载了 Poly Haven 官方 API 指向的 5 组 CC0 贴图（记录于 `sources.json`）；参考了公开的 Epic MetaHuman DNA 格式文档与引擎随附内容；未向外部发送项目/小说/截图，未使用任何未授权素材。

## 重建（可选）

```powershell
python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\make_texture_atlas.py
& E:\Blender\blender.exe -b --factory-startup --python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\export_bo_runtime.py
& E:\Blender\blender.exe -b --factory-startup --python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\render_bo_wardrobe.py
& E:\Blender\blender.exe -b --factory-startup --python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\validate_wardrobe.py
python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\check_wardrobe_assets.py
python ChaogeUE5\Stage\Characters\Wardrobe\Scripts\make_manifest.py
```
