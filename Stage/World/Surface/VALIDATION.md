# 校验记录（Surface）

- 记录时间：2026-12-21（UTC；本地为 UTC+8）
- 本会话写入范围：仅 `ChaogeUE5/Stage/World/Surface/`（外加系统临时目录用于离线干跑，非项目交付）。
- 本会话未运行 UE、未编译、未直接修改 `Source/`、`Content/`、`Config/` 或引擎。下文 B 节为**集成会话**在同一项目上执行引擎后的只读核对记录。

## A. 本会话离线校验

### A1. 源贴图与授权

命令：`python ChaogeUE5/Stage/World/Surface/Scripts/fetch_polyhaven.py --verify`

```text
VERIFY OK: 6 files, 20594628 bytes (19.64 MiB), 2048x2048, CC0 Poly Haven
```

- 2 套 CC0 Poly Haven 资产：`sandy_gravel_02`、`rock_boulder_dry`；每套 Diffuse + normal DX + Rough，共 6 张 JPG。
- 全部非空、JPEG SOF 实测 2048×2048；实测 MD5 同时等于官方 API 返回 MD5；SHA-256 写入 `manifest.json`。
- 总计 20,594,628 字节 = 19.64 MiB < 40 MiB。
- 来源页、作者、逐文件官方直链与 CC0 链接见 `CREDITS.md` 与 `manifest.json`。

### A2. 交付包总检

命令：`python ChaogeUE5/Stage/World/Surface/Scripts/check_package.py`

```text
SUMMARY: 70 checks, 70 passed, 0 failed
```

涵盖：清单/授权链接、6 张贴图哈希与尺寸、40 MiB 预算、导入脚本语法与关键参数、补丁 22 项预设与 C++ 参数名、补丁对当前 Source 的状态（已合入，反向 `git apply --reverse --check` 通过）、真实 `import_report.json` 与 7 个 uasset 存在且非空、README/CREDITS 引用完整。

### A3. Python 导入脚本干跑（非真实 UE，临时目录）

- `python -m py_compile Scripts/import_surface_ue.py` 通过（最终版语法另由 `check_package.py` 的 `compile()` 复核）。
- 在 `C:\Users\Administrator\AppData\Local\Temp\opencode\surface_ue_harness\` 复制本包并用模拟 `unreal` 模块运行 `import_surface_ue.py` 两次：
  - 第 1 次：新建 6 张贴图 + 材质，97 个表达式、12 个纹理采样、4 条材质属性连接（BaseColor / Normal / Roughness / Specular）、12 贴图参数 / 4 标量参数 / 1 向量参数，0 引脚回退，`status=ok`。
  - 第 2 次：复用既有材质、清空旧图后重建，结果一致，`status=ok`（幂等）。
- 该干跑仅验证 Python 流程与图连接逻辑，不替代真实 UE 执行；真实执行见 B 节。

### A4. 源贴图目检与调色模拟

- 6 张 2K 图目检：`sandy_gravel_02` 为暖褐细砂砾（Diffuse 行均值起伏显著，含水平沉积带）；`rock_boulder_dry` 为浅灰米色干风化岩（裂隙/剥落清楚）；法线蓝通道均值 240.3 / 251.6（正常）；粗糙度均值约 0.785 / 0.633。
- 离线像素模拟（真实贴图 + 材质公式）发现：若近/远尺度同向对齐世界轴，`sandy_gravel_02` 的水平带会产生明显横向重复条纹。材质脚本随即改为近/远不同旋转角并加相位偏移（Gravel +28° / −34°；Rock +17° / −46°），复查模拟样张条纹消失。
- 模拟样张保存在 `Docs/zone_preview_sim.jpg`，已明确标注为**离线模拟、非 UE 截图**。

### A5. C++ 补丁

- 补丁仅修改 `Source/ChaogeUE5/ChaogeLandscape.cpp`；无头文件、`Build.cs`、配置或玩法改动。
- 生成时 Source 未合入，`git apply --check` 通过；随后集成会话已合入，当前 `ChaogeLandscape.cpp`（UTF-8 BOM、LF、44,800 字节）的文本内容与“原文件 + 补丁”完全一致，`git apply --reverse --check` 通过。

## B. 真实 UE 5.9 执行记录（集成会话，只读核对）

来源：`ChaogeUE5/Stage/World/Surface/import_report.json`（真实 UE 写出，本会话未改动）与 `ChaogeUE5/Saved/Logs/surface-import.log`。

| 项目 | 实测结果 |
| --- | --- |
| 引擎版本 | `5.9.0-61469031+++UE5+Release-5.9` |
| 导入时间（UTC） | `2026-12-21T08:08:07Z` 开始写报告，材质约 `08:08:48Z` 保存完成 |
| 脚本结果 | `status="ok"`；日志 `Python script executed successfully`、`[ChaogeSurface] SUCCESS`；命令返回 0 |
| 诊断汇总 | `Success - 0 error(s), 2 warning(s)`；两条警告均为 `LogRHI` 显卡驱动版本提示（Adrenalin 25.8.1 vs 建议 26.2.2） |
| 贴图格式 | Diffuse / Rough `TFO_DXT1`；Normal `TFO_BC5`；全部 2048×2048 |
| 贴图回读 | 6/6 `size_after_import=[2048,2048]`；D `srgb=True/TC_DEFAULT`，N `srgb=False/TC_NORMALMAP/FlipGreen=False/TEXTUREGROUP_WORLD_NORMAL_MAP`，R `srgb=False/TC_MASKS` |
| 材质 | 97 个表达式、12 个纹理采样、`pin_resolution_fallbacks=0`；12 贴图参数、4 标量参数（`NormalStrength/RockAmount/RoughnessScale/TintStrength`）、1 向量参数（`ZoneTint`） |
| 着色器 | 保存前触发 SM5 着色器映射编译；导入日志中未见材质/着色器错误 |

### B1. 真实引擎产物（集成会话生成）

| 产物（`ChaogeUE5/Content/Chaoge/Surface/`） | 字节数 | 修改时间（本地） |
| --- | ---: | --- |
| `Textures/T_Chaoge_Gravel_D.uasset` | 4,102,383 | 2026-12-21 16:08:08 |
| `Textures/T_Chaoge_Gravel_N.uasset` | 5,316,166 | 2026-12-21 16:08:09 |
| `Textures/T_Chaoge_Gravel_R.uasset` | 1,736,888 | 2026-12-21 16:08:10 |
| `Textures/T_Chaoge_Rock_D.uasset` | 3,442,019 | 2026-12-21 16:08:11 |
| `Textures/T_Chaoge_Rock_N.uasset` | 3,313,252 | 2026-12-21 16:08:12 |
| `Textures/T_Chaoge_Rock_R.uasset` | 2,711,292 | 2026-12-21 16:08:14 |
| `Materials/M_ChaogeTerrain_PBR.uasset` | 60,556 | 2026-12-21 16:08:48 |

以上 7 个 uasset 合计 20,682,556 字节（约 19.72 MiB），均由真实 UE 5.9 写出。

## C. C++ 合入与完整构建状态（如实记录）

- 集成会话已把补丁合入 `Source/ChaogeUE5/ChaogeLandscape.cpp`（当前文件 44,800 字节，含 UTF-8 BOM、LF，1,165 行）。
- 同期构建日志 `ChaogeUE5/Saved/Logs/lowSpec-build-final.log`（UTF-16 LE，47,772 字节）显示完整构建**当时未成功**，错误全部来自其它并行分工文件：
  - `Source/ChaogeUE5/ChaogeHUD.cpp`（多处语法/名字查找错误，约行 1714–2619）
  - `Source/ChaogeUE5/ChaogeHeroAppearance.cpp`（private 成员访问错误，约行 653–1416）
- 该日志在失败后仍出现 `[5/11] Compile [x64] ChaogeLandscape.cpp`；日志中**没有**针对 `ChaogeLandscape.cpp` 或 Surface 补丁的编译错误。由于整次 UBT 构建未成功，不能据此宣称本补丁已完成整包可执行文件验证；需等待其它并行文件修复后复编。
- 本包未改动上述 HUD/Hero 文件，也不负责其错误。

## D. 尚未验证的事项

- 整包重编成功后的**实机画面截图**（确认真实 PBR 地表观感、分区调色、法线强度、无平铺条纹）。
- 实机帧率 / GPU 占用测量。
- 若实机观感需要微调：按 `README.md` 第 6 节修改 `TerrainPBRPreset` 或脚本常量后重跑；无需更换或重新下载源贴图。
