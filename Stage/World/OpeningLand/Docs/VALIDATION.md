# OpeningLand 离线验证记录

> 执行环境：`E:\Projects\ThreeBody`，Windows，Python + Pillow + numpy；**未启动/操作 UE、未编译、未 PIE、未使用 UE MCP**。
> 机器可读明细：`Reports/verification.json`；控制台摘录：`Reports/verify_console.txt`；mock 双跑：`Reports/mock_import_report.json`。

## 1. 总结果

```text
python Stage\World\OpeningLand\Scripts\verify_offline.py
=== RESULT: PASS  passed=272 failed=0 ===
```

| 层 | 覆盖 | 结果 |
|---|---|---|
| A. 基线与补丁范围 | 现用 `ThreeBodyLandscape.cpp` 与基线 hash 一致；补丁仅 1 个文件 / 9 hunks；`git apply --check` 通过；`BuildDryGrass`、`BuildScorchedEarth`、`BuildLandscapeDetail` 函数体逐字节不变；无反射声明；大括号平衡；旧程序化岩石 helper 符号清除；HISM/Decal 关键调用存在 | PASS |
| B. 扫描资产/预算 | 13 件扫描（4 现有 + 9 新增）逐文件 SHA-256；现有 4 件与样例字节一致；新 9 件 ≤2 MiB/个，总 8.20 MiB；每个新包引用对应 relay MI；无 `M_MS_CustomGeneral`/Smart/MSVT/VirtualTexture 字符串；新目标路径安装前不存在；`inl` 中 13 条网格路径 + 13 条 relay 路径与清单一致 | PASS |
| C. 真实数据布局 | `chaoge-terrain.bin` sha 与 plan 一致；`inl` 与 `layout_plan.json` 逐项一致（39 主岩 + 340 碎砾，各 11/8 字段）；39 + 340 全部通过独立复算的路线/脚印带/出生点/人物/树/拾取物/22 火源/B 火塘/路标堆/旧 314 岩/两湖净空；路线净空主岩 ≥3.72m、碎砾 ≥1.55m；脚印带净空主岩 ≥1.96m、碎砾 ≥1.75m；A 前场左侧 S<55 主岩 0；前场右侧 4 件；11 件 `wall_*` 投影落于可见壁带；HISM 组 21+12 | PASS |
| D. 脚印掩码/贴花 | 2 张 512×2048 RGB 掩码尺寸/覆盖 3.6%/4.1%/峰值 ≥0.95/周期边界无缝；墨迹范围在 0.84m 带内且两侧留透明边；两串不同；19 vs 22 印/16m、步幅 0.842 vs 0.727m；含淡印/拖痕/缺印；`GTrailPhaseM[2][4]` 与 plan 一致，8 块直段贴花首尾 0.06m 邻域在真实掩码中均为空白行（无切印）；相邻段端盖仅共点相接、无外延重叠；8 块贴花段带全程不压金线 2.5m 色带；直段贴花 + 掩码墨迹在正弦偏移下仍 <0.42m 半宽（Leader/Follower 余量校验通过）；参考截图三个 ROI 基线量化 | PASS |
| E. 编辑器脚本/工具 | 8 个脚本 `py_compile` 通过；离线 UE API mock 首跑创建 2 母材质（76 / 25 表达式）、14 MI、导入 2 掩码；二跑全部复用（0 新资产、0 重复导入）且重新写入 MI 成功；地形 6 个参数与 15 个贴图参数名、贴花 5 标量+1 向量+2 贴图参数名与 C++ 对齐；9 个 relay MI 路径与清单一致；脚本无样例主材质/VT、无关卡/窗口操作；`audit_opening_land_ue.py` 只读（无保存/设置/删除）；安装器默认 dry-run 退出 0、不改任何现用文件、报告 9 to copy + `git apply --check: OK`；不存在伪装的真实 `import_report.json` | PASS |

## 2. 关键哈希（SHA-256）

| 文件 | SHA-256 |
|---|---|
| `Baseline/ThreeBodyLandscape.cpp` = 当前现用 | `0749f97dbc42f7583939767a24ea882b8094dc28c785d2418b50225d9ebdfdc2` |
| `Source/ThreeBodyLandscape.cpp`（补丁后参考） | `8b3d03c6e0a50de0d79d16152b933293db5b215804188e2cc1468c9a117991bd` |
| `Patches/01_ThreeBodyLandscape_OpeningLand.patch` | `ac3ce79ccce170ab3c386456b1b334a2d1a0a1b484fee9de36b042347120932c` |
| `Source/OpeningLandRocks.inl` | `789b8bbccced86243b1245567f9ecc48a75b8ee9352a48c3512acc20244208aa` |
| `Data/layout_plan.json` | `a299c9087d49fa296484a274f0e2038d95a493d0e3681fc01af20a9d9f63f732` |
| `Data/assets_manifest.json` | `0e231d6accbbff2633e988ae5f2188f6def3f798a09de7c46f5c37fb833ba109` |
| `Textures/T_OpeningLand_Footprint_Leader.png` | `013b3b47e326bce7d0342e82a091085e79044db5c33b23b6a9401315828949a8` |
| `Textures/T_OpeningLand_Footprint_Follower.png` | `f5396d0ee37f6cfb769141593bfc56b6000d6b4063f687ff2c91db278f3038db` |

> 若后续修改任一脚本/布点并重生成产物，请以重新运行后的 `Reports/verification.json → key_hashes` 为准。

## 3. 参考截图基线量化（before，非 after）

来源 `Saved/ResidentReview/portrait_light_final/screenshots/01_default_spawn_hud_B_on.png`（1280×772）：

| ROI | mean luma | std | mean gradient | mean Laplacian | mean saturation |
|---|---:|---:|---:|---:|---:|
| 近景右地表 `760,600–1230,730` | 0.5960 | 0.0890 | 0.0109 | 0.0216 | 0.1322 |
| 中景地表 `900,420–1230,560` | 0.7330 | 0.0232 | 0.0046 | 0.0104 | 0.0910 |
| 背景坡面 `760,110–900,170` | 0.7439 | 0.0243 | 0.0038 | 0.0069 | 0.1524 |

这些数值只证明“问题存在/基线状态”，**不能**当作修复后的实机画质指标；修复后的亮度、对比、法线细节须由常驻 UE PIE 截图实测。

## 4. 已执行的真实数据检查（非 mock 部分）

- 真实工程数据：`Content/Data/chaoge-terrain.bin`（513×257 高度）、`Content/Data/chaoge-world.json`（8 区域/出生点、7 路线、13 树、3 木柴+10 皮卷、22 火源、314 旧岩、2 湖、2 星台）；`chaoge-world.json`/生成表均未改。
- 真实素材文件：9 个新网格源逐字节哈希 + 包内 relay 引用检查；现有 4 个网格与样例逐字节比对；现有 6 张 2K + 3 张 1K 雪贴图路径存在性检查（mock 内登记；真实加载在编辑器脚本）。
- 真实参考截图：读取像素并量测上表；输出两张离线构图叠加图。
- 脚本真实执行：`generate_footprint_masks.py` 生成并验证 PNG；`generate_layout.py` 在真实地形上做净空拒绝采样并生成 `.inl`/JSON；`verify_offline.py` 独立复算；`install_opening_land.py` 默认 dry-run 实际运行且前后哈希/文件数不变。

## 5. 离线 mock 的能力与明确局限

`mock_ue_check.py` 模拟了 `EditorAssetLibrary / AssetTools / MaterialEditingLibrary / 各 MaterialExpression 子类 / 枚举 / AssetImportTask`，
验证内容：

- 材质表达式连线完整（每个表达式全部必需输入均已连接）；
- 自定义 HLSL 括号/圆括号平衡、`return` 存在、3 个输出 (`return` / `NormalOut` / `RoughnessOut`) 均被赋值并被材质属性引用；
- 贴花 `MD_DEFERRED_DECAL + BLEND_TRANSLUCENT` 且连接 BaseColor/Roughness/Opacity；
- 参数名/参数类型校验（MI 赋值的每个标量/向量/贴图参数都在根材质中存在，包括 relay MI → 色调 MI → `M_ChaogeDarkRuinsRock` 的父链）；
- 第二遍运行幂等：材质 `reused_existing`、MI `updated_own_mi`、不重复导入贴图、不新建资产。

**未验证（必须实机）**：

1. HLSL 在 UE 5.9 真实材质编译器中的编译结果（`TextureSampleParameter2D` 的 `R`/`RGB` 输出 pin 与 `sampler_type` 在引擎中的实际接受度；
   贴花 DBuffer 模式与 `DecalSize` 投影方向/尺度；`NoiseFunction` 枚举等）。
2. 9 个新扫描网格的真实包围盒/轴心/LOD/三角数/材质槽解析（由 `audit_opening_land_ue.py` 在编辑器内补测）。
3. PIE 下默认镜头第一眼、脚印贴花可见度、岩体与坡面穿插、阴影/照明观感、帧时间。
4. 与另一会话并行改动后的合并/回退（脚本只提供安全门，实际冲突需集成会话按 Runbook 合）。

## 6. 复现命令

```powershell
python Stage\World\OpeningLand\Scripts\generate_footprint_masks.py
python Stage\World\OpeningLand\Scripts\generate_layout.py
python Stage\World\OpeningLand\Scripts\preview_layout.py
python Stage\World\OpeningLand\Scripts\mock_ue_check.py
python Stage\World\OpeningLand\Scripts\verify_offline.py
python Stage\World\OpeningLand\Scripts\install_opening_land.py        # 默认 dry-run，不写现用工程
```
