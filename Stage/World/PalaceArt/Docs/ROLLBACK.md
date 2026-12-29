# 备份、哈希与回滚（ROLLBACK）

## 1. 变更边界

- 本任务**唯一写入根**：`E:\Projects\ThreeBody\Stage\World\PalaceArt\`。除该目录外没有修改任何正式工程/脚本/配置/资产；`Source/`、`Config/`、`Content/`、`Tools/OpenEditor.ps1`、`ThreeBody.uproject` 未改动。
- 因 `Stage/World/PalaceArt` 在任务开始时不存在，无须覆盖备份；仍按“事先备份哈希 + 演练回滚”执行：
  - `Governance/baseline_hashes.json`：记录任务开始前 `Stage/World/PalaceArt` 不存在、15 个受保护关键文件 SHA-256/大小/mtime、`Stage/Fab/DarkRuinsSample` 安装快照（13,803 文件 / 27,339,661,007 B）、`Stage/World/Surface` 与 `Stage/Fab` 顶层状态。
  - `Governance/OWNED_ROOT.json`：自有根标记（schema/root/baseline hash）。
  - `Governance/rollback_drill_report.json`：回滚演练结果 `pass=true`（在 `Build/_rollback_drill` 沙箱内伪造自有根→验证→移除→父目录保留；真实交付未动，沙箱已清理）。
- 未读取/保存任何凭据、Cookie、登录令牌；未上传项目原文或截图到外部；未调用私有接口；未付费、未选许可、未接受新条款。

## 2. 基线哈希复核

```powershell
python -B Stage\World\PalaceArt\Scripts\rollback_palaceart.py --verify-baseline
```

最近结果（详见 `Build/verify_report.json`）：`checked=15, changed=0, missing=0, ok=true`。  
后续任何调度会话若在正式工程做了接入，以上哈希将变化（那是接入补丁的效果，不是本暂存任务所为）；在那之前应始终为 0 改动。

## 3. 回滚工具

`Stage/World/PalaceArt/Scripts/rollback_palaceart.py`（纯标准库，仅操作 `Stage/World/PalaceArt`）：

| 命令 | 行为 |
|---|---|
| `python -B Stage\World\PalaceArt\Scripts\rollback_palaceart.py`（默认/`--plan`） | 只读打印自有根文件数/体积/链接检查 + 受保护文件基线结论 |
| `python -B ... --verify-baseline` | 仅校验 15 个受保护文件哈希，不改任何文件 |
| `python -B ... --drill` | 在 `Stage/World/PalaceArt/Build/_rollback_drill` 沙箱内演练移除自有根，确认父目录与外界不受影响，输出 `Governance/rollback_drill_report.json`，随后清理沙箱 |
| `python -B ... --apply` | **显式撤销**：校验 `OWNED_ROOT.json` 与 `Stage/World/PalaceArt` 名称、无符号链接/重解析点后，**只删除 `Stage/World/PalaceArt`**；不触碰其它目录 |

安全拒绝条件：自有根不是 `Stage/World/PalaceArt`、缺少/伪造 `OWNED_ROOT.json`、检测到符号链接/联接点、目录内出现非自有异常结构时均拒绝执行。

## 4. 误落路径事故与修正

- 早期 `blender_render_previews.py` 把相对 `--out Stage\World\PalaceArt\Build\preview_tests` 解析到了 `C:\Stage\World\PalaceArt\Build\preview_tests`，产生 2 张测试 PNG（`01_day_side_3q.png`、`03_portal_close_dusk.png`）。
- 立即核对 `C:\Stage` 仅含这两张本任务测试图与空目录后：移回 `E:\Projects\ThreeBody\Stage\World\PalaceArt\Build\preview_tests\`，删除 `C:\Stage`；随后修改渲染脚本：相对输出以 `Stage/World/PalaceArt` 为根、解析后必须 `relative_to(ROOT)`，否则退出，不再允许写外部路径。`Build/verify_report.json` 每次核查 `C:\Stage` 不存在。

## 5. UE 侧回滚（若后续调度会话执行导入/补丁）

1. 未应用补丁：本目录完全独立，不导入即无影响。
2. 已按 `Docs/UE_IMPORT_PLAN.md` 导入资产：删除 `/Game/Chaoge/PalaceArt/`（仅本任务新建路径）；如启用了 C++ 补丁，按 `Patches/README.md` 逆序 `git apply -R` 并删除 `Source/ThreeBody/ThreeBodyPalaceArt.inl`，重新 Live Coding/编译，即恢复原程序化 `BuildPyramidAndGate()` 与全部数据/交互。
3. 数据零改动：`ThreeBodyWorldData`、巨摆、Fires、路线、存档/反射结构均未改，无需数据迁移/回滚。
