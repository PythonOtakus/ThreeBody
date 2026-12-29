# ChaogeUE5 仓库抬升迁移工具（Relocate）

> 状态：**只准备与只读验证，尚未执行实际移动**。当前 UE 编辑器仍在运行，且其他会话仍在写入 `Stage/` 等目录；实际迁移必须在全部关闭/停止后，按本说明由人工执行 `-Execute`。

本目录只包含两个文件：

| 文件 | 作用 |
|---|---|
| `Relocate.ps1` | 一次性迁移脚本：默认/显式 `-DryRun` 只读规划；`-Execute` 执行；`-Verify` 迁移后只读复核；`-Rollback -Manifest <json>` 按清单逆序回退 |
| `README.md` | 本说明、路径映射、预检门槛、执行/复核/回退步骤与已知后续项 |

脚本**不会**：启动 UE 或任何编辑器/独立游戏进程；执行 `git add/commit/reset/clean/mv`；修改或删除 `.git/`；删除、清理或覆盖任何用户文件/目录；处理 `ChaogeUE5/Tools/Relocate/` 与 `Tools/Relocate/` 之外的未列入计划路径。

---

## 1. 迁移后的目标布局

| 迁移前 | 迁移后 | 说明 |
|---|---|---|
| 仓库根 `.git/`、`LICENSE`、`.gitattributes` | 原样保留在仓库根 | `.gitattributes` 原文不改，另复制一份到 `Web/.gitattributes` 使 `assets/*.js`、`docs/media/reels14.js` 等相对规则继续作用于 Web 子树 |
| 根 `index.html`、`js/`、`css/`、`assets/` | `Web/index.html`、`Web/js/`、`Web/css/`、`Web/assets/` | 网页版入口和运行素材整体收进 `Web/` |
| 根 `tools/` | `Web/tools/` | 网页端开发/截图/回归脚本；脚本内 `path.resolve(__dirname, '..')` 和 `'../..'` 自动解析到 `Web/` |
| 根 `docs/`（网页页面、共享策划案/地图说明、`media/`、`prompts/`） | `Web/docs/` | 整个目录原样移动，网页页面内 `media/`、`../index.html`、`../js/`、`../tools/` 相对链接全部保持有效；UE 对这两份共享设计资料的引用改到 `Web/docs/` |
| 根 `releases/`、`_archive/` | `Web/releases/`、`Web/_archive/` | **核实归属：网页版历史发布压缩包与历史网页快照/旧脚本/旧截图**，属于网页历史工作；两者原本即被 `.gitignore` 忽略、仅本地保留，整体移入 `Web/` 不丢内容 |
| 根 `reference/` | `reference/` 原样保留 | 原著参考，本地保留并被 `.gitignore` 忽略 |
| 根 `README.md` | 原文件移动到 `Web/README.md`；仓库根新建合并版 `README.md` | 根 README 新文件完整嵌入原网页版 README 与 `ChaogeUE5/README.md` 两份原文（不丢段落），并加迁移后目录/入口总览；原件保留在 `Web/README.md`，`ChaogeUE5/README.md` 原件备份在 `Tools/Relocate/backup/originals/ChaogeUE5-README.md` |
| 根 `.gitignore` | 原文件移动到 `Web/.gitignore`；仓库根新建合并版 `.gitignore` | 新根 `.gitignore` 完整保留两份原文规则，并补上 `/Web/releases/`、`/Web/_archive/`、`/Web/tools/out/` |
| `ChaogeUE5/ChaogeUE5.uproject`、`AGENTS.md`、`Binaries/`、`Config/`、`Content/`、`DerivedDataCache/`、`Intermediate/`、`Saved/`、`Source/` | 同名移到仓库根 | 仓库根成为 UE5 工程根；**项目名/模块名/目标名 `ChaogeUE5`、`ChaogeUE5Editor` 不变**，`.uproject` 内容不变 |
| `ChaogeUE5/Tools/` | `Tools/` | UE 工具升到仓库根；`OpenEditor.ps1`、`LowSpec.ps1`、`SmokeTest.ps1`、`build_ue.ps1`、`verify_all.ps1` 仍按 `$PSScriptRoot` 的上一级解析项目根与 `.uproject`，无需改内容；`ResidentReview/` 的 `UE_ROOT = HERE.parent.parent` 同样落到新项目根 |
| `ChaogeUE5/Docs/` | `docs/UE5/` | 避开 Windows 下根 `docs/` 与 `Docs/` 大小写不敏感冲突；UE 文档统一在 `docs/UE5/` |
| `ChaogeUE5/Stage/` | `Stage/` | 原样移动，**不修改 Stage 内任何正在开发的内容**；仍位于 `Content/`、`Source/`、`Config/`、`Plugins/` 之外，UE 不会把其中 `FabStaging.uproject`、`CSharp/Overlay/ChaogeUE5.uproject`、`Vendor/UnrealSharp/UnrealSharp.uplugin`、Downloads 解压出的重复插件、Baseline/Overlay/Patches 备份当作项目工程/插件扫描 |
| `ChaogeUE5/Tools/Relocate/` | `Tools/Relocate/` | 本工具随 `Tools/` 一起移动；运行清单、备份与回退报告也保留在这里 |

迁移后目录（示意）：

```text
E:\Projects\ThreeBody\
├─ .git\  .gitattributes  .gitignore  LICENSE  README.md
├─ ChaogeUE5.uproject  AGENTS.md
├─ Binaries\ Config\ Content\ DerivedDataCache\ Intermediate\ Saved\ Source\ Stage\
├─ Tools\  (OpenEditor.ps1, LowSpec.ps1, SmokeTest.ps1, build_ue.ps1, verify_all.ps1,
│           export_chaoge.cjs, verify_data.cjs, verify_ue_static.py, render_preview.py,
│           EditorPIE.py, ResidentReview\, Relocate\)
├─ docs\UE5\  (原 ChaogeUE5/Docs 全部文件)
├─ reference\ (原样保留)
├─ Web\
│  ├─ index.html  js\  css\  assets\  tools\  docs\  releases\  _archive\
│  ├─ README.md (原根 README.md)  .gitignore (原根 .gitignore)  .gitattributes (副本)
└─ (ChaogeUE5\ 迁移后为空目录；脚本不删除目录，可在人工确认后自行移除)
```

### 1.1 路径引用修复（只改下列明确文件，旧文件先移入 `Tools/Relocate/backup/edits/` 再写新文件）

| 文件（迁移后路径） | 修改内容 |
|---|---|
| `Tools/export_chaoge.cjs` | `REPO = path.resolve(PROJECT, '..')` 改为 `WEB_ROOT = path.join(PROJECT, 'Web')`，读取 `Web/js/chaoge-data.js`；`meta.source`、`docs.sourceDoc/implDoc`、注释与生成头改为 `Web/js/...`、`Web/docs/...` |
| `Tools/verify_data.cjs` | 同样从 `Web/js/chaoge-data.js` 读取源文件并计算哈希；注释与校验标签同步 |
| `Tools/render_preview.py` | 输出目录 `OUT = ROOT / "docs" / "UE5"`；日志与 SVG 数据源标注同步 |
| `Tools/verify_ue_static.py` | `SmokeTest.md` 存在性检查改为 `ROOT / "docs" / "UE5" / "SmokeTest.md"` |
| `Tools/EditorPIE.py` | 硬编码根 `E:/Projects/ThreeBody/ChaogeUE5` 改为 `E:/Projects/ThreeBody`，注释命令改为 `Tools/EditorPIE.py` |
| `docs/UE5/DATA_FORMAT.md` | `../js/...`、`js/...` 数据源说明改为 `Web/js/...`；示例 `meta.source` 同步 |
| `docs/UE5/CAST_REFERENCE.md` | 共享策划案路径改 `Web/docs/...`；`ChaogeUE5/Stage/...`、`ChaogeUE5/Content/...`、`ChaogeUE5/README.md` 改为迁移后路径 |
| `docs/UE5/LowSpec.md` | 去掉根路径中的旧 `ChaogeUE5\` 前缀（`Tools\LowSpec.ps1`、`Saved\LowSpec` 等） |
| `Tools/ResidentReview/README.md` | 示例/预期路径 `E:/Projects/ThreeBody/ChaogeUE5/`、`ChaogeUE5/Saved/ResidentReview/` 等改为新根；代码本身无需改 |
| `Web/tools/README.md` | 命令执行目录说明改为 `Web/`；忽略路径说明同步 |

说明：`Docs/MIGRATION_REPORT.md`、`Docs/VALIDATION_REPORT.md`、`Docs/METAHUMAN_STATUS.md` 及原 README 中的旧路径属于历史记录/迁移前表述，**不逐段改写**，根 README 顶部已注明新路径以总览与 `Tools/Relocate/README.md` 为准。

### 1.2 导出产物刷新

`export_chaoge.cjs` 自身路径/meta 文本改动会改变 `toolSha256` 与 `contentSha256`。脚本在移动并修复路径后：

1. 将旧 5 个产物（`Content/Data/chaoge-world.json`、`Content/Data/chaoge-terrain.bin`、`Source/ChaogeUE5/Generated/ChaogeWorldData.h/.cpp`、`Tools/export-summary.json`）先移入 `Tools/Relocate/backup/pre-reexport/`（保留旧文件，不覆盖）。
2. 在仓库根以子进程运行 `node Tools/export_chaoge.cjs` 重新生成这 5 个产物（新路径不存在，属于新建；无需 UE）。
3. 只读运行 `node Tools/export_chaoge.cjs --check`、`node Tools/verify_data.cjs`、`python Tools/verify_ue_static.py` 复核。

---

## 2. 脚本安全门槛（任一触发即停止，不写文件）

- 工作区必须是 `E:\Projects\ThreeBody`（规范化绝对路径比较；所有源/目标绝对路径都必须位于该工作区内，拒绝绝对相对混用、`..` 段、越界路径）。
- 固定拓扑检查：根目录必须恰为预期 15 个条目、`ChaogeUE5/` 必须恰为预期 14 个条目、`Tools/Relocate/` 只允许 `Relocate.ps1` 与 `README.md`；出现任何未预期文件/目录（包括遗留 `runs/`、`backup/`、`quarantine/`）即停止。
- `Web/` 或任何预设目标已存在、或按执行顺序出现同名/大小写不敏感冲突（例如根 `docs`/`Docs`、`tools`/`Tools`）即停止；计划阶段用内存虚拟文件系统按顺序模拟，拒绝覆盖。
- 任何根/源顶层条目或 `Tools/Relocate` 为符号链接/重解析点即停止。
- 关键输入文件 SHA-256 与脚本内固定值不符即停止（覆盖两份 README、两份 `.gitignore`、`.gitattributes`、`ChaogeUE5.uproject` 及全部待修改脚本/文档），避免覆盖其他会话刚改的内容。
- 进程检查：存在 `UnrealEditor*`、`ChaogeUE5`、`UnrealBuildTool`、`ShaderCompileWorker`、`UnrealPak`、`UnrealVersionSelector`，或带当前工作区路径的 `dotnet`/`MSBuild`/`cl`/`link`，或另一个 `Relocate.ps1` 进程时停止。
- 静默检查（默认 `-QuietSeconds 120`）：除 `.git/` 与 `*Tools/Relocate/` 外，工作区任何文件在最近 120 秒内被写入即停止并列出最近文件，防止其他会话仍在写文件时搬动目录。可用 `-QuietSeconds 0` 显式关闭，但不建议。
- 文件操作只允许两种：`move` 到虚拟检查为不存在的目标；`create` 虚拟检查为不存在的新文件。脚本不包含 `Remove-Item`、`rm`、`git` 调用，不覆盖、不删除、不清理。

---

## 3. 本次准备阶段只读核验结论（2026-12-21）

- 准备开始时 `UnrealEditor.exe` 正在运行（PID 24160）；准备期间该编辑器进程已退出（非本脚本操作；`Saved/Crashes`、`Saved/Logs` 有更新），最终核验时无 `UnrealEditor` 进程。但 `Stage/CSharp`、`Stage/Characters/Wardrobe` 等其他会话仍在持续写入（最新写入 20:18:58），因此默认 120 秒静默 `-DryRun` 仍按设计阻断（退出码 10）；**未执行** 任何移动或写入（`Web/`、`runs/`、`backup/` 均不存在）。
- 另以 `-DryRun -QuietSeconds 0` 仅做只读规划逻辑核验：计划 39 个 move、13 个 create（含合并 README/.gitignore、`.gitattributes` 复制与 10 个路径修复文件）、18 个新建目录、1 次导出器重跑；虚拟顺序冲突模拟通过，退出码 0（`READY`），仍未写入任何文件。同时已独立只读验证：10 个修复后 JS/Python 文本通过 `node --check -` / `ast.parse`，合并 README 与 `.gitignore` 字节哈希、内容包含两份原文均核对一致。
- 关键冲突已确认：
  - `docs`（根网页/共享文档）与 `Docs`（UE 文档）在 Windows 下冲突 → 分别迁往 `Web/docs/` 与 `docs/UE5/`；
  - `tools`（网页工具）与 `Tools`（UE 工具）冲突 → 根 `tools` 先移入 `Web/tools/` 后，再把 UE `Tools/` 升到根 `Tools/`；
  - 根 `README.md`、`.gitignore` 与 UE 同名文件冲突 → 原件先移走保留，再生成合并版。
- 已扫描全部 `.uproject`/`.uplugin`：工作区内 5 个描述符全部属于 `ChaogeUE5` 主工程或 `Stage/` 暂存目录（`Stage/Fab/FabStaging.uproject`、`Stage/CSharp/Overlay/ChaogeUE5.uproject`、`Stage/CSharp/Vendor/UnrealSharp/UnrealSharp.uplugin`、`Stage/CSharp/Downloads/_extract_unrealsharp/.../UnrealSharp.uplugin`），没有需要合并进根 `Content`/`Source` 的资产。
- 已核对 `OpenEditor.ps1`、`LowSpec.ps1`、`SmokeTest.ps1`、`build_ue.ps1`、`ResidentReview/resident_mcp.py` 均按脚本相对位置解析项目根，迁移后自动指向 `E:\Projects\ThreeBody`；需要改的是上表列出的 10 个路径引用文件。
- 已核对 `Stage/` 不修改内容，但目录抬升后若干在研目录内自检脚本的相对层级/旧 `ChaogeUE5/` 前缀将不再成立，见 §7，留给对应分工会话处理。
- **准备期间新出现的内容（未修改，仅记录）**：约 20:05–20:07 另一会话新建了 `ChaogeUE5/Tools/Cast/`（`README.md`、`run_via_resident_mcp.py`、`verify_bo_assembly.py`、`bo_assembly_manifest.json`，并写入 `Docs/MH_BO.md`）。这些文件会随 `Tools/`、`Docs/` 原样移动，不会丢失；但 `Tools/Cast/verify_bo_assembly.py` 的 `CONTENT_ROOT`/`RESULT_PATH` 硬编码了迁移前 `E:\Projects\ThreeBody\ChaogeUE5\Content`、`...\Saved\ResidentReview`，`Tools/Cast/README.md` 与清单也记录旧路径。按“本次不动正在开发内容”的要求未修改它们；脚本 DryRun/Verify 会在“旧路径引用”提示区列出此类残留，请由 Cast 分工会话在迁移前/后把 `verify_bo_assembly.py` 两处绝对根改为 `E:\Projects\ThreeBody\Content` 与 `E:\Projects\ThreeBody\Saved\ResidentReview`（或改成相对脚本/新根解析）。

---

## 4. 后续精确步骤（关闭编辑器后）

### 4.1 关闭并等待

1. 人工保存并关闭当前 `UnrealEditor`（不要由脚本强杀）；确认任务管理器/`Get-Process UnrealEditor` 无残留，且没有 UBT/独立游戏/Stage 构建或其他分工会话写入（至少静默 120 秒）。
2. 打开新的 PowerShell 窗口（不要在其他会话的同一目录/占用文件进程内执行）。

### 4.2 先只读 DryRun

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\ChaogeUE5\Tools\Relocate\Relocate.ps1" -DryRun
```

- 退出码 `0`：所有预检通过、只读规划完成；逐项核对输出的 move/create 清单与哈希。未写入任何文件。
- 退出码 `10`：DryRun 已完成只读规划，但存在环境阻断（编辑器/构建进程/`QuietSeconds` 内近期写入）；按输出处理后重跑，不要直接执行。
- 退出码 `20`：结构/路径/哈希预检失败，未生成/未执行任何变更；按信息人工核查。

### 4.3 执行迁移（一次性）

DryRun 退出码为 `0` 后执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\ChaogeUE5\Tools\Relocate\Relocate.ps1" -Execute
```

- 执行前再次做进程/静默/结构/哈希检查；通过后创建 `ChaogeUE5\Tools\Relocate\runs\<runId>\move-manifest.json` 并逐项记录操作（含绝对源/目标路径、哈希、备份位置）。
- 脚本随 `Tools/` 移到 `Tools\Relocate\Relocate.ps1`（Windows 允许移动运行中的脚本所在目录；若遇到文件占用会报错并保留清单，不会删除/覆盖）。
- 结束时自动只读复核（导出器 `--check`、数据校验、静态校验、JS/Python/PowerShell 语法、路径与 Stage 隔离检查）；成功退出码 `0`，复核失败退出码 `30`（不自动回退）。
- 运行后人工记录控制台打印的 `<runId>` 与清单绝对路径。

### 4.4 迁移后独立只读复核（可随时重跑）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\Relocate\Relocate.ps1" -Verify
```

退出码 `0` 为全部通过。复核内容包括：预期文件/目录存在；`.git` 未触碰；`.gitattributes`、`ChaogeUE5.uproject` 哈希不变；原两份 README 完整内容在根 README 中；`.gitignore` 关键规则；路径修复内容；`Web/index.html` 相对引用可达；Node/Python/PowerShell 语法；`export_chaoge.cjs --check`、`verify_data.cjs`、`verify_ue_static.py` 只读通过；`Plugins/` 不存在、`Content/Source/Config` 无 Stage 标记、嵌套 `.uproject`/`.uplugin` 仅在根或 `Stage/` 下。

### 4.5 迁移后启动与验证

1. 浏览器打开 `E:\Projects\ThreeBody\Web\index.html`（或其静态服务器地址）确认网页版；网页工具命令在 `Web\` 目录执行，例如 `cd E:\Projects\ThreeBody\Web; node tools\checks\chaoge.cjs final`（本次不运行）。
2. 不要使用旧 `ChaogeUE5/` 下的编辑器进程/旧路径；通过 `powershell -File E:\Projects\ThreeBody\Tools\OpenEditor.ps1` 打开新根项目（或先用 `LowSpec.ps1 -Mode Build` / `build_ue.ps1` 纯构建）。打开一次后让官方 MCP 自报 `projectDirectory = E:/Projects/ThreeBody/`，再运行 `python Tools\ResidentReview\status.py` 只读确认；本次不启动 UE。
3. 确认 `Tools/verify_all.ps1` 可在后续按需运行（它会写 `docs/UE5` 预览图并补 BOM；本次不运行）。
4. 用 `git status --short` 人工检查重命名/删除/新增；脚本未做任何 Git 暂存或提交，按需人工 `git add`/提交。

---

## 5. 移动清单、备份与回退

- 每次 `-Execute` 生成独立 `Tools/Relocate/runs/<runId>/move-manifest.json`，记录 schema、工作区、`runId`、每条已完成 move/create 的相对与绝对路径、SHA-256、字节数、`createdDirs`、外部 `node Tools/export_chaoge.cjs` 命令输出、只读复核结果。
- 被替换的旧文件均保留：
  - 原根 README / `.gitignore`：`Web/README.md`、`Web/.gitignore`；
  - 原 UE README / `.gitignore`：`Tools/Relocate/backup/originals/`；
  - 10 个被修复路径的旧脚本/文档：`Tools/Relocate/backup/edits/`；
  - 5 个被重新生成的导出产物旧版本：`Tools/Relocate/backup/pre-reexport/`。
- 回退（先关闭编辑器与所有写入会话；默认回退不做静默等待，如加 `-QuietSeconds 120` 会额外检查）：

```powershell
# 只读预览回退步骤（不移动）
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\Relocate\Relocate.ps1" -Rollback -DryRun -Manifest "E:\Projects\ThreeBody\Tools\Relocate\runs\<runId>\move-manifest.json"

# 执行回退
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\Relocate\Relocate.ps1" -Rollback -Manifest "E:\Projects\ThreeBody\Tools\Relocate\runs\<runId>\move-manifest.json"
```

- 回退按清单逆序：先处理后续的 create/move（升级/新建文件移入 `Tools/Relocate/quarantine/<runId>/`，不删除），再逐层还原目录移动；最终新建文件保留在 `ChaogeUE5\Tools\Relocate\quarantine\<runId>\`，并写出 `ChaogeUE5\Tools\Relocate\runs\<runId>\rollback-<时间>.json`。
- 回退不删除任何文件；迁移/回退过程中新建的空目录（如 `Web/`、`docs/`、`ChaogeUE5/` 等）可能保留为空目录，人工确认后再决定是否移除。任何一步遇目标已存在/来源缺失即停止，需人工核对。

---

## 6. 明确不做 / 边界

- 不启动 UE、编辑器或游戏进程；不运行会打开窗口的测试。
- 不执行 `git` 命令，不修改 `.git/`，不提交、不重置、不清理。
- 不触碰 `reference/`、`LICENSE`、根 `.gitattributes` 内容。
- 不修改 `Stage/` 内正在开发的任何文件内容（整体目录移动，保留原样）。
- 不修改 UE `Source/`、`Config/`、`.uproject` 内容；项目名/模块名/目标名不变。

---

## 7. `Stage/` 保留与在研脚本注意事项

- `Stage/` 整体移到仓库根 `Stage/`，保留所有内容；与 `Plugins/`、`Content/`、`Source/`、`Config/` 隔离。`Stage/CSharp/OpenEditor-WithUnrealSharp.ps1` 以 `$PSScriptRoot` 的 `..\..` 解析项目根，迁移后仍正确指向 `E:\Projects\ThreeBody`，并调用根 `Tools\OpenEditor.ps1`。
- 因为 `Stage` 相对仓库根的层级少了一层，且旧路径前缀从 `ChaogeUE5/` 改为仓库根，以下**在研/暂存脚本**（本次未修改，遵守不碰开发中内容）后续需由对应分工会话调整：
  - `Stage/World/Surface/Scripts/check_package.py`：`ROOT = SURFACE_DIR.parents[2]` 会多上跳一级到 `E:\Projects`，且仍查 `ROOT / "ChaogeUE5" / "Content"`；应改为新根与根 `Content`。
  - `Stage/Interface/UI/Checks/audit_map_overlaps.py`、`audit_ui_metrics.py`：`parents[4]` 在迁移后落到错误层级（应减少一级）。
  - 其他 Stage README/Docs 中 `ChaogeUE5/Stage/...` 为历史说明路径，按需由对应会话更新。
- 其余运行路径核验：`Stage/CSharp/Build-Rules.ps1`、`OpenEditor-WithUnrealSharp.ps1`、`Stage/World/Surface/Scripts/import_surface_ue.py`、`Stage/World/SurfaceNext/Scripts/import_surface_next_ue.py`、`Stage/Interface/UI/Checks/verify_ui_stage.py` 仍能相对 `Stage/` 与新项目根解析；`Stage/Gameplay/Fire/Tools/check_source.cjs` 相对 `Stage/Gameplay/Fire` 工作。
- `Tools/` 下除 §1.1 明确修改的 10 个文件外，若其他会话新增/更新了含旧根路径的文件（当前已发现 `Tools/Cast/verify_bo_assembly.py`、`Tools/Cast/README.md`、`Tools/Cast/bo_assembly_manifest.json` 等），脚本不会擅自改写；`-DryRun` 与 `-Verify` 会只读列出最多 25 条 `旧路径引用` 提示，`-Verify` 不把这类提示计为失败。需要迁移前由归属会话修正后再人工复核。
