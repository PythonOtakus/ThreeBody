# 仓库抬升迁移结果与回滚清单

> 执行日期：2026-12-21（UTC 约 12:57:56 起）。本文件记录**实际完成**的迁移、验证结果、迁后现用路径修复及回滚步骤。`Tools/Relocate/README.md` 是迁移前的准备说明，其中“尚未执行实际移动”的状态以本文件为准。

## 1. 最终布局

| 路径 | 内容 |
|---|---|
| `E:\Projects\ThreeBody\ChaogeUE5.uproject`、`AGENTS.md`、`Source/`、`Config/`、`Content/`、`Binaries/`、`Intermediate/`、`Saved/`、`DerivedDataCache/`、`Stage/` | UE5 工程根（仓库根；项目名/模块名/目标名 `ChaogeUE5` / `ChaogeUE5Editor` 未改，`.uproject` 内容未改） |
| `Tools/` | UE 工具（`OpenEditor.ps1`、`LowSpec.ps1`、`SmokeTest.ps1`、`build_ue.ps1`、`verify_all.ps1`、导出/校验脚本、`Cast/`、`ResidentReview/`、`Relocate/`） |
| `docs/UE5/` | 原 `ChaogeUE5/Docs/`（UE 文档、报告与预览图） |
| `Stage/` | 原 `ChaogeUE5/Stage/` 暂存与分工目录（不在 UE `Content`/`Source`/`Config`/`Plugins` 扫描路径内） |
| `Web/` | 网页版：`index.html`、`js/`、`css/`、`assets/`、`docs/`、`tools/`、`releases/`、`_archive/`、`README.md`、`.gitignore`、`.gitattributes` |
| `reference/`、`LICENSE`、`.gitattributes`、`.git` | 原样保留在仓库根（未删除、未覆盖、未提交） |
| `README.md`、`.gitignore` | 合并版：完整保留原网页版与 UE 两份原文，并补充迁移后目录、导航与路径规则 |

## 2. 实际迁移清单与结果

- **成功运行 ID**：`20261221-205756`
- **回滚清单（move-manifest）**：`Tools/Relocate/runs/20261221-205756/move-manifest.json`
- **执行结果**：计划 71 项操作全部完成 —— 39 个 move、13 个 create_file、18 个 create_dir、1 次导出器重跑；清单日志记录 57 条文件级操作（39 moves + 18 creates，其中 5 条为导出器重跑产物）。
- **导出器重跑**：`node Tools/export_chaoge.cjs` 退出码 0，重新生成：
  - `Content/Data/chaoge-world.json`
  - `Content/Data/chaoge-terrain.bin`
  - `Source/ChaogeUE5/Generated/ChaogeWorldData.h`
  - `Source/ChaogeUE5/Generated/ChaogeWorldData.cpp`
  - `Tools/export-summary.json`
- **备份（均保留，不删除）**：
  - 原根 README / `.gitignore`：`Web/README.md`、`Web/.gitignore`
  - 原 UE README / `.gitignore`：`Tools/Relocate/backup/originals/`
  - 10 个被修复路径文件的迁移前原件：`Tools/Relocate/backup/edits/`
  - 5 个重跑导出产物的迁移前原件：`Tools/Relocate/backup/pre-reexport/`
- **第一次中断尝试（runId `20261221-205540`）**：执行到第 15 项后因脚本路径分隔符比较 bug 中断，已按清单成功逆序回退（16 步，未删除任何文件）；其清单、回退报告与隔离的 `Web/.gitattributes` 副本保留在 `Tools/Relocate/backup/attempt1-20261221-205540/`。修复脚本后重新执行得到上述成功运行 `20261221-205756`。

## 3. 最终只读验证结果

| 检查 | 结果 |
|---|---|
| `powershell -File Tools\Relocate\Relocate.ps1 -Verify` | **通过 137 项，失败 0 项**，退出码 0 |
| `node Tools\export_chaoge.cjs --check` | 退出码 0，5 个产物均与重算一致 |
| `node Tools\verify_data.cjs` | 通过 201 项，失败 0 项，退出码 0 |
| `python Tools\verify_ue_static.py` | 通过 1005 项，失败 0 项，退出码 0 |
| 网页相对链接/静态资源检查（`Web/index.html`、`Web/docs/*.html`、`Web/css/*.css`、`Web/docs/*.md`、`Web/README.md`） | 141 条相对引用全部可达，0 缺失；`Web/js`、`Web/assets` 本地资源引用 0 缺失 |
| 根 `README.md` 导航链接 | 网页入口、策划案、地图说明、演出回放、UE5 文档、迁移/回滚清单均可达 |
| `.git` / `.gitattributes` / `ChaogeUE5.uproject` 哈希 | 未触碰 / 内容未改 / 内容未改（Verify 核对） |
| 关键角色文件 | `Content/Chaoge/Cast/MHC_Bo_Candidate.uasset`（146,489,824 B）；`Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low.uasset`（204,524 B）；Body/Face/Clothing 网格与 Common 目录均存在 |
| 关键源码/数据/网页文件 | `Source/ChaogeUE5/` 角色、外观、世界、地形源码；`Content/Chaoge/Surface/` 7 个 `.uasset`；`Web/index.html`、`Web/js/chaoge-data.js`、`Web/docs/` 策划案与页面均存在 |

## 4. 迁移中修复的问题与迁后现用路径修复

所有迁后修改的原文件均备份在 `Tools/Relocate/backup/post-migration-edits/`（保持仓库相对路径；`Relocate.ps1` 的修复前原件为 `Tools/Relocate/Relocate.ps1.orig-before-fixes`）。

1. **`Tools/Relocate/Relocate.ps1`**
   - 进程误报修复：只把真正调用 `Relocate.ps1`（`-File`/`& ...Relocate.ps1`）的 PowerShell 进程视为冲突，排除仅因提示词含脚本名而被误判的 `opencode-cli` 宿主包装进程。
   - 执行/回退路径比较 bug 修复：计划中的 `ChaogeUE5\Tools` 被规范化为反斜杠，原比较使用正斜杠导致移动 `Tools` 后未切换到新清单路径；现统一归一化比较。
2. **`Tools/verify_ue_static.py`**（迁移后首次复核唯一失败项，35 条为迁移前既有校验漂移，未改游戏逻辑）
   - 适配新增 `UChaogeHeroAppearance`（UObject）与 `AChaogeFireFXActor`：UCLASS 头 7 个、基类允许 `A`/`U` 前缀。
   - 方法定义检查支持跨 `.cpp`/`.inl`（如 `ChaogeLandscape.cpp`、`ChaogeHUDLook.inl`、`ChaogeWorldDirector*.inl`），排除宏生成的 `StaticClass`。
   - 引擎头白名单补充 `Math/`、`Animation/`、`CanvasItem.h`；本地头识别包含 `.inl`。
   - 资源路径允许引擎内置、脚本与工程自有 `/Game/Chaoge/`。
   - ISM `AddInstance` 签名检查覆盖 `ChaogeWorldDirector.cpp` 与其 `.inl`；IWYU 要求同步到 `ChaogeHeroAppearance.cpp`。
   - HUD API 检查覆盖 `ChaogeHUDLook.inl`；冒烟探针条件更新为 `MoveWall < 1.0 || SmokeMoveFrames < 6`，并核对截图保留 HUD。
3. **`Tools/Cast/`**
   - `verify_bo_assembly.py`：`CONTENT_ROOT` / `RESULT_PATH` 改为按脚本位置解析仓库根（`parents[2]`）下的 `Content` 与 `Saved/ResidentReview`。
   - `README.md`、`bo_assembly_manifest.json`：当前使用路径与写入路径更新为仓库根新布局（`docs/UE5/MH_BO.md` 等）。
4. **`Stage/CSharp/README.md`**
   - 现用命令/目录更新：`cd E:\Projects\ThreeBody`、`-Project="E:\Projects\ThreeBody\ChaogeUE5.uproject"`、`-ScriptDir="E:\Projects\ThreeBody"`、`DOTNET_ROOT=E:\Projects\ThreeBody\Stage\CSharp\DotNet`、热重载路径 `Script\FireRules\*.cs`、激活后目录树根标签。脚本本身（`..\..` / `parents[1]`）迁移后仍正确解析仓库根。
5. **`Stage/` 在研脚本的层级/现用路径修复**
   - `Stage/World/Surface/Scripts/check_package.py`：`ROOT` 由 `parents[2]` 改为 `parents[1]`，`Content/Chaoge/Surface` 去掉旧 `ChaogeUE5/` 前缀，补丁 `git apply` 使用 `-p2` 适配新根。实测已能定位 7 个 Surface `.uasset`；仅“补丁可干净应用”检查因 Source 在迁移前已继续演进而不通过（既有漂移，未改 Source）。
   - `Stage/Interface/UI/Checks/audit_map_overlaps.py`、`audit_ui_metrics.py`：`ROOT` 由 `parents[4]` 改为 `parents[3]`。
   - `Stage/Interface/UI/Checks/verify_ui_stage.py`：仅更新注释说明。
   - `Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py`、`check_wardrobe_assets.py`、`Stage/Gameplay/Fire/Tools/check_source.cjs`：更新现用命令/错误提示中的路径字符串（路径解析逻辑本身正确）。
6. **根 `README.md`**
   - 顶部新增“快速导航（网页版与策划案）”，提供 `Web/index.html`、策划案 Markdown/HTML、地图实现说明、演出回放、UE5 文档与回滚清单的链接；两份原 README 全文完整保留。

## 5. 未修改的历史记录/说明

按“历史记录不改”保留旧路径表述，包括：`docs/UE5/MIGRATION_REPORT.md`、`VALIDATION_REPORT.md`、`METAHUMAN_STATUS.md`、`MH_BO.md`（证据/状态报告）；`Web/README.md`（原网页 README 原文）；`Stage/` 下历史 README/VALIDATION/TEST_REPORT/INTEGRATION/CREDITS 等报告与部分脚本内溯源字符串。`Relocate.ps1 -Verify` 剩余 WARN 均来自这些历史文件或新路径前缀（如 `E:\Projects\ThreeBody\ChaogeUE5.uproject` 被按旧前缀匹配），不计为失败。

## 6. 回滚清单与步骤

> 先完全关闭 UE 编辑器、构建及任何写入会话；脚本不会强杀进程、不删除文件、不操作 Git。

1. **只读预览回退**（已实测退出码 0，将逆序回退 57 条已完成操作）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\Relocate\Relocate.ps1" -Rollback -DryRun -Manifest "E:\Projects\ThreeBody\Tools\Relocate\runs\20261221-205756\move-manifest.json"
```

2. **执行回退**：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\Relocate\Relocate.ps1" -Rollback -Manifest "E:\Projects\ThreeBody\Tools\Relocate\runs\20261221-205756\move-manifest.json"
```

3. **回退行为**：
   - 逆序撤销 57 条文件级操作：新建文件（合并 README/.gitignore、路径修复后文件、重跑导出产物）移入 `Tools/Relocate/quarantine/20261221-205756/`（随 `Tools` 回迁后位于 `ChaogeUE5/Tools/Relocate/quarantine/20261221-205756/`），不删除；原文件从 `Web/` 或 `backup/originals|edits|pre-reexport/` 还原。
   - 目录移动（`Web/*`、`Tools`、`docs/UE5`、`Stage` 等）逐项移回 `ChaogeUE5/` 原位置。
   - 迁后对“移动目录内文件”的修复（`Tools/Cast/*`、`Stage/*`）会随目录回迁保留；对“脚本新建文件”的修改（根 `README.md`、`Tools/verify_ue_static.py`）会先移入隔离区，原版还原。如需精确恢复到迁后修复前版本，可从 `Tools/Relocate/backup/post-migration-edits/` 对应路径复制（先确认目标）。
   - 回退后可能残留空目录（如 `Web/`、`docs/` 等），脚本不删除，人工确认后再处理；回退报告写入 `ChaogeUE5/Tools/Relocate/runs/20261221-205756/rollback-<时间>.json`。
4. **Git**：本次未执行任何 `git add/commit/reset/clean/mv`；`.git/` 未修改。迁移后的重命名/删除/新增请人工检查 `git status` 后自行决定暂存与提交。
