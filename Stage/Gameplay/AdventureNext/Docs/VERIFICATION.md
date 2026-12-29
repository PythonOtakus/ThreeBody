# AdventureNext 常驻 UE 官方 MCP 验证手册

> 本手册供调度方在合并后、允许操作同一个常驻 UE5.9 编辑器时逐条手动执行。任何脚本都不会启动/停止独立游戏窗口、不会重启或关闭编辑器、不会编译或修改 Source/Config/Content/Tools。

## 1. 概念区分（避免事件测试冒充实际走通）

| 层级 | 工具 | 证明什么 | 不能证明什么 |
|---|---|---|---|
| 离线静态/几何/状态机 | `Tools/verify_offline.py` | C++ 括号/禁止项/无新增反射类/无新静态析构/既有 token 保留、JSON/地形/三射线几何/时序/检查点与状态机自洽 | 不能证明 UE 编译通过、不能证明真实碰撞/输入/镜头走通 |
| 离线断点回归 | `Tools/verify_breakpoints.py` | 真实数据 102 段通路、6 条分支断点（巡道两种顺序/摆线检查点与撞击清零/C/冰/湖失败重试/G/H 门控）、跨 PIE、键位、C# 火堆桥、原著与卫士身份 | 不连接 UE，不能替代真实编译/走通 |
| 官方 MCP 真实路线 `--dry-run` | `mcp_route_automation.py --dry-run` | 计划中的全部米制路点在导出地形上可行走、路段无阻挡采样、按键白名单合法 | 不连接 UE，不证明实机走通 |
| 官方 MCP 真实路线 `route` | `mcp_route_automation.py --suite route --branch ...` | 从全新 PIE A 出生点开始，仅用官方 `InputToolset.ApplyInput` 真实按键（W/Shift/C/Space/E/R）实际走到 A–H 与长夜；每段记录真实位移、按键 `handledTicks`、关键日志与可选截图 | 不是 UE 编译/全量回归；不替代人工手感/画面验收 |
| 官方 MCP 失败恢复 `retry` | `mcp_route_automation.py --suite retry` | 真实走到 C，故意在烈日下两次热倒，验证复位/二次辅助后仍能完成换影与交接 | 非完整 A–H |
| 原始引擎验收入口 | `-ThreeBodySmokeTest` / `-ThreeBodyFireSelfTest`（由原工程工具/调度方自行按既有流程运行） | 既有冒烟与 C# 营火规则 / 运行时回退验收 | 不覆盖本次新增探索/玩法步骤 |

真实路线脚本不会发送 `1–8` 传送、`T` 天象调试、`V` 飞行、`G/F` 卫士预览、`M/Tab` 地图；不会调用任何设置角色位置/旋转/剧情状态的 Python API。`execute_python` 仅用于读取 `hero.get_actor_location()/get_actor_rotation()`、世界时间，以及设置 `PlayerController.set_control_rotation` 让角色朝下一路点走（等价鼠标转镜头）。脚本启动时自检这些护栏并写入 `summary["tamperGuards"]`。

## 2. 合并前只读与合并命令（当前工程根）

```powershell
# 只读检查（默认 mode=check，不写任何文件）
python Stage\Gameplay\AdventureNext\Tools\install_adventure_next.py

# 离线可行性/静态校验（不连接 UE）
python Stage\Gameplay\AdventureNext\Tools\verify_offline.py --report Stage\Gameplay\AdventureNext\Docs\offline_feasibility_report.json
python Stage\Gameplay\AdventureNext\Tools\verify_breakpoints.py --report Stage\Gameplay\AdventureNext\Docs\breakpoints_report.json

# 离线验证真实路线脚本的全部路点/路段时间（不连接 UE）
python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --dry-run --branch upper
python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --dry-run --branch lower
python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --dry-run --branch ladder
python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --dry-run --branch patrol
python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --dry-run --suite retry

# 合并（自动备份到 Stage/Gameplay/AdventureNext/.install-backups/，仅写 4 个文件）
python Stage\Gameplay\AdventureNext\Tools\install_adventure_next.py --mode apply

# 如需回滚
python Stage\Gameplay\AdventureNext\Tools\install_adventure_next.py --mode rollback --backup-id latest
```

## 3. 合并后建议的常驻 UE 验证顺序

1. **Live Coding / 编译**：由调度方在同一常驻 UE 编辑器内允许的流程中编译；确认无 UHT/链接/编译错误。首次加载会在 `StartPlay` 读取 `Content/Data/threebody-adventure-next.json`，日志应出现：
   `[AdventureNext] 玩法数据已加载：...（对话组 65，浸泡日 8，巨摆闸 2，冰区 2）。`
2. **既有回归（建议先做）**：
   - `-ThreeBodyFireSelfTest`（若由调度方按既有独立测试流程执行）：应仍全部 PASS（营火 C# / 回退、木箱、传送清锁等原逻辑未改）。
   - `-ThreeBodySmokeTest`：原冒烟 token 保留，应仍 PASS。
   - `Tools/ResidentReview/interaction_probe.py`（在常驻 PIE 中）：木箱 5 步/同行/营火 3 次打火流程与截图应仍成立；我们的目标文案改为先看箱再同行，但 Box 输入节奏与原有 5 步观察未改变（完整开箱需 12 次 E，自动化脚本已按 12 步执行）。
   - `G`/`F` 卫士预览：在 G 附近按 `G` 应仍进入/退出卫士验收相机，预览中按 `F` 循环动作；`PlayerController`/`WorldDirector`/`ThreeBodyGuardPass01.inl` 完全未改。
3. **离线复跑**：`python Stage\Gameplay\AdventureNext\Tools\verify_offline.py` 与 `verify_breakpoints.py` 应继续全部通过（若修改了 JSON 文案后需 `build_delivery_manifest.py` 刷新清单再检查）。
4. **官方 MCP 真实路线验证**（需先手动 `Tools/ResidentReview/start_pie.py` 启动全新 Selected Viewport PIE，并确认角色在 A 出生点；脚本拒绝非全新出生状态，退出码非 0 时不会假装通过）：
   ```powershell
   # 可选加 --screenshots 采集关键实机截图；--expected-pid 按常驻进程实际 PID 指定
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite route --branch upper --screenshots
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite route --branch lower --screenshots
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite route --branch ladder
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite route --branch patrol
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite retry
   ```
   - 每次运行默认写 `Saved/AdventureNext/<时间戳>/summary.json`（失败写 `error.json`）；包含 `mode=real_walkthrough_official_mcp`、`legs` 每段起止与 `movedM`、`inputs` 每键 `handledTicks`、`markers` 关键日志命中、`screenshots`（若启用）、`forbiddenKeysUsed=[]`、`usedKeys`、`tamperGuards`。
   - 若某段被场景物件（帐篷/箱子/仓库/守卫/石阶）卡住，脚本会报 `walk_to timeout` / `made no progress` 或 `did not reach crossing exit` / `did not clear thin ice`；按报错坐标小步调整脚本路点后重试全新 PIE，不应通过改游戏状态或传送到目标来“过关”。
5. **人工验收清单（按策划案 08 节要点）**：
   - A：先完成五层流沙 12 步再与周文王同行；绕过木箱直接去 B 时目标仍指回 A 木箱。
   - B：营火 C# / 三次打火 / 火星锁 / 背火蹲下背风回暖与失温救援与基线一致；点燃后触发追随者/周文王关于脱水者与破皮卷的多轮对话。
   - C：从 C 区步行到旧影（不冲刺）不会热倒；旧影 2 s → 过顶等待（热值 >50 先降温）→ 绕到新影 2 s 才换影成功；故意热倒两次复位缩影前且第二次热增速降低；岩脚 4 段 E 后皮卷随身且移速 ×0.86。
   - C–D：上层 `E`/空格翻越与上攀（平滑短动作）；下层薄冰冲刺/负重步行可通过、停步 1.5 s 崩裂回干台、第二次后窗口延长；绳梯解锁后 `E` 平滑上下且生成检查点；两条路线都能到 D 并开始避暑湖事件。
   - D–E：在湖岸 26 m 内触发热浪；干石架安置追随者→卸箱/皮卷→浅水 2.8 s 避热→回石架取回；未取回尝试去 E 会被拦回并提示；E 两次观测 + 7 句（按海人/周文王拆分的）飞星/朝歌对话后才指向 F。
   - F：凹室听号子；直接路实际穿过 Pendulum0/2 两处真实摆线（未穿过/被击中时不计数），外层尘浪只推退、直接撞击清空未完成进度并扣体温、连续直接撞击回安全凹室（检查点不得落在摆线扫掠带）；南侧巡道 C 低洞 + E 检修台走通，先 E 检修台再 C 低洞同样可走通；未走通 F 时门卫拒绝通报。
   - G：先 3 段殿前通报；C 俯身 + E 入殿 2 s 长隧；6 段占卜有 0.75 s 冷却与多轮台词；完成后必须 C 俯身 E（或走出洞口）才回晴昼/解冻/追随者到 H；六段文本含 41/5/23/18/8 日与三年九个月。
   - H：搬卷前 8 次逐一显示“浸泡第 N 日”；至少 2 捆后双结皮卷查看+复苏两段；广场庆典后太阳未升起；实际走回 G 殿前 3 段复命显示三颗飞星、脱水令、exit、四十八年与第 137 号文明；`IsEndingSeen` 显示 HUD 长夜条。
   - 镜头/外观/HUD/场景导演/角色移动：未修改文件保持原行为；`G/F` 卫士预览键与木箱近景仍正常。

## 4. 已知未验证项（透明声明）

- 本阶段没有运行 UE 编译、Live Coding、真实 PIE 或任何官方 MCP 调用；`mcp_route_automation.py` 仅通过离线 `--dry-run` 与 Python 语法/白名单自检，不能说已实机走通。
- 静态验证通过（原 `verify_ue_static.py` 本项接入后 1033 项、失败 0；本项接入后真实离线编译与 UAT 托管绑定实测结果见 `docs/UE5/ADVENTURE_NEXT_RESULT.md`）不代表真实 PIE 走通；首次合并若出现编译问题，优先检查新增 inl 的引擎头/API 版本与 JSON 解析调用。
- 自动化路线对物件碰撞/输入时长敏感；真实运行若有卡点请按错误坐标微调路点后重跑，不要用传送或直接改状态规避。
