# Stage/Gameplay/AdventureNext · 朝歌之路 A–H 至长夜（待合并交付）

> 本目录**只做独立落地产出**：未改动现用 `Source/ Script/ Config/ Content/ Tools/`，未启动/操作 UE，未 Live Coding，未编译，未联网，未上传，未提交/清理 git。后续由调度方合并后在常驻 UE5.9 同一编辑器内 Live Coding / 编译并用官方 MCP 实测。

## 1. 交付目标与边界

- 依据：`Web/docs/朝歌之路-箱庭式动作冒险策划案.md` 与项目内原著第 7、8 章《三体、周文王、长夜(1)(2)》。
- 打通 A 灰白曙光 → B 枯树火场 → C 缩影岩 → C–D 断层 → D/E 避暑湖岸与双星台地 → F 巨摆外环 → G 王宫洞门/殿内占卜 → H 干仓湖岸/第八夜 → 回殿复命/长夜终局。
- **仅修改/新增允许范围**：`ThreeBodyGameMode.cpp`、`ThreeBodyGameModeBox.inl`、独立新 `ThreeBodyAdventureNext.inl` 与玩法数据 `Content/Data/threebody-adventure-next.json`。
- **未修改**：`ThreeBodyGameMode.h`、`ThreeBodyPlayerController.cpp/.h`（现有输入绑定已足够且保留 `G/F` 卫士预览键）、`ThreeBodyCharacter.*`、`ThreeBodyHUD.*`、`ThreeBodyHUDLook.inl`、`ThreeBodyWorldDirector.*`、`ThreeBodyTypes.h`、`ThreeBodyFire*`、`Script/` 营火 C# 规则、`Config/`、`.uproject`、`Tools/`。
- **UE5.9 Live Coding 安全**：不新增 `UCLASS/USTRUCT/UENUM/UINTERFACE/UPROPERTY/UFUNCTION`，不改任何头文件或类布局；不新增全局/静态对象或静态析构；运行期状态只放在既有 `ThreeBodyBoxObs::FState::Adv`（随现有 per-world `GStates` 创建/清理），只包含 `FVector/FString/TArray` 等值成员，不含任何 `UObject` 或裸指针，不跨 PIE。
- **现有资产与性能**：不新增模型/贴图/actor/几何拼人或代码造景；只用现有地形碰撞、三层缩影岩碰撞体、22 处火源、木箱、皮卷/碎柴、原有人物/守卫资产、巨摆与角色移动系统；只读取一个小型 JSON（约 25 KB，一次加载），每帧仅少量标量/13 座巨摆距离与线段计算，无批量 load，4 GB 显存友好。
- **既有机制保留**：B 火场 C# 规则桥与 `-ThreeBodyFireSelfTest` / `-ThreeBodySmokeTest` 路径未改；`ThreeBodyGameModeBox.inl` 仅在头部增加 `#include "ThreeBodyAdventureNext.inl"` 与 `FState::Adv` 字段，木箱 12 步/近景相机/五层流沙/两次曙光全部原样保留；`AThreeBodyPlayerController` 未改，`G/F` 仍由原 `ThreeBodyGuardPass01.inl` 在 `WorldDirector` 中响应。

## 2. 文件清单

| 路径（相对 `Stage/Gameplay/AdventureNext/`） | 合并去向 | 说明 |
|---|---|---|
| `Source/ThreeBody/ThreeBodyGameMode.cpp` | 覆盖 `Source/ThreeBody/ThreeBodyGameMode.cpp` | 接入 A–H 阶段目标/交互/检查点/失败重试/多轮对话/结局；保留全部既有 Fire/Box/Smoke/Guard 逻辑 |
| `Source/ThreeBody/ThreeBodyGameModeBox.inl` | 覆盖 `Source/ThreeBody/ThreeBodyGameModeBox.inl` | 仅新增 include 与 `FState::Adv`；木箱实现零改动 |
| `Source/ThreeBody/ThreeBodyAdventureNext.inl` | 新增到 `Source/ThreeBody/` | 私有规则 inl：JSON 读取、状态机/几何工具、薄冰/巨摆闸门/对话表辅助，无反射声明 |
| `Content/Data/threebody-adventure-next.json` | 新增到 `Content/Data/` | 玩法数据：调参、交互点、巨摆闸门、薄冰区、8 日浸泡文本、65 组对话（含第 7/8 章台词） |
| `Baseline/Source/ThreeBody/ThreeBodyGameMode.cpp` | 不复制 | 改前原文件快照（SHA-256 记录于 `Baseline/baseline_hashes.json`） |
| `Baseline/Source/ThreeBody/ThreeBodyGameModeBox.inl` | 不复制 | 改前原文件快照 |
| `Baseline/Source/ThreeBody/ThreeBodyPlayerController.cpp` | 不复制 | 改前原文件快照（本次不改，供三方对比/确认保护） |
| `Baseline/baseline_hashes.json` | 不复制 | 改前 3 个源文件 SHA-256 |
| `install_manifest.json` | 不复制 | 增量安装清单：4 个目标文件、基线/Overlay 哈希、适用条件 |
| `Patches/01_ThreeBodyGameMode.patch` | 可选 | 基于改前内容的 unified diff（主渠道为安装工具） |
| `Patches/02_ThreeBodyGameModeBox.patch` | 可选 | 同上（仅两处最小接入） |
| `Patches/03_ThreeBodyAdventureNext_inl.patch` | 可选 | 新文件补丁 |
| `Patches/04_threebody-adventure-next_json.patch` | 可选 | 新玩法数据补丁 |
| `Tools/install_adventure_next.py` | 不复制（工具留 Stage） | 安全增量安装/回滚：默认只读 `check`，`apply` 校验基线哈希并备份，`rollback` 恢复 |
| `Tools/verify_offline.py` | 不复制 | 离线静态 + 地形/射线/时序/状态机可行性校验（不连接 UE） |
| `Tools/verify_breakpoints.py` | 不复制 | 可复现断点回归：102 段真实地形通路、六条分支状态机、跨 PIE/键位/C# 火堆/检查点/原著与卫士身份（不连接 UE） |
| `Tools/build_delivery_manifest.py` | 不复制 | 从 Baseline/Overlay 重建 `install_manifest.json` 与 `Patches/*.patch` |
| `Tools/mcp_route_automation.py` | 不复制 | 面向常驻 UE 官方 MCP 的真实按键路线自动化（含 `--dry-run` 离线路径自检、`route` 完整通关、`retry` 失败恢复） |
| `Docs/offline_feasibility_report.json` | 不复制 | 离线校验报告（含各节数据与 4 分支状态机模拟） |
| `Docs/dryrun_summary_*.json` | 不复制 | 四个路线分支 + retry 套件离线 dry-run 路径摘要 |
| `Docs/VERIFICATION.md` | 不复制 | UE 常驻官方 MCP 实测步骤、事件/实际走通区分与验收清单 |
| `README.md` | 不复制 | 本文件 |

## 3. 适用条件与安全合并

1. 适用于**改前基线**：`ThreeBodyGameMode.cpp` SHA-256 `A2A2A3D4...`，`ThreeBodyGameModeBox.inl` SHA-256 `4360AD8C...`（完整值见 `Baseline/baseline_hashes.json` 与 `install_manifest.json`）。
2. 若其他会话已修改这两个文件，安装器 `check/apply` 会拒绝覆盖并要求人工三方合并（或显式 `--force`，仍会先备份）。`ThreeBodyAdventureNext.inl` 与 `Content/Data/threebody-adventure-next.json` 为新增文件；若已存在不同内容同样会拒绝。
3. 合并前只读检查：
   ```powershell
   python Stage\Gameplay\AdventureNext\Tools\install_adventure_next.py
   ```
4. 合并（会先备份到 `Stage/Gameplay/AdventureNext/.install-backups/<时间戳>/`，只写 4 个文件）：
   ```powershell
   python Stage\Gameplay\AdventureNext\Tools\install_adventure_next.py --mode apply
   ```
5. 回滚：
   ```powershell
   python Stage\Gameplay\AdventureNext\Tools\install_adventure_next.py --mode rollback --backup-id latest
   ```
6. 也可用 `Patches/*.patch` 人工应用；主推荐安装工具（带哈希校验、备份、回滚）。安装器不编译、不启动 UE，合并后请由调度方在常驻 UE 编辑器内 Live Coding/编译并手动验收。
7. 若改了 `Baseline/` 或 Overlay 后，运行 `python Stage\Gameplay\AdventureNext\Tools\build_delivery_manifest.py` 刷新清单/补丁。

## 4. 实际可玩内容补齐（逐段对照策划案）

### A 灰白曙光
- 保留五层流沙木箱完整 12 段 E 过程与近景机位；目标改为必须先看完木箱再与周文王交谈同行，防止跳箱。
- 新增 `a_follow/a_box_help` 等第 7 章多轮对话（身份、乱纪元/恒纪元、沙漏、不得把太阳当方位）；木箱完成后写入检查点。

### B 枯树火场
- 完整保留 C# 规则桥、三捆碎柴、三次打火 0.62 s 输入锁、火星/点燃过渡、靠火朝向/蹲下/背风回暖与环境失温逻辑。
- 新增点火后的原著多轮对话（追随者提议烧脱水者/路旁破皮卷只作记认，周文王斥责；前暖背冷/转身背火）；点火后写入检查点。

### C 缩影岩（两段换影 + 断粮交接）
- 进入 C 触发 Heat 与检查点（缩影前）；新增真实两段换影：
  1) 旧影区（真实三射线在 Heat 太阳方向下遮挡）停 2.0 s；
  2) 等待太阳过顶 4.5 s（热值高于 50 先在旧影降温，防止过顶瞬间无解）；
  3) 过顶后射线判定切换到另一套太阳方向（蓝日 sunDir），在新影区（另一侧世界碰撞体）再停 2.0 s；
- 保留 10 Hz 采样、0.2 s 迟滞、+10/+3/−16 数值；失败立即回缩影前检查点，第二次失败开启 `bCAid`（热增速 ×0.75）并播报；
- 换影成功后进入岩脚 4 段对话交接（断粮→询问会否被丢下→承诺→交卷），交接完成才刷新负重（`SetCarryingScroll(true)`，速度 ×0.86）。

### C–D 断层（双路/攀越跳跃/薄冰/绳梯）
- **上层岩缝**：金线 `(-262,73)` 岩阶翻越与 `(-167,16)` 抓边上攀均可用 `E` 平滑受控攀行（0.85 s / 1.05 s，非瞬移），也可在锚点按空格真实起跳完成；完成后写入检查点与多轮台词。
- **下层冰沟**：干台检查点、可选干柴束（+6 体温与日志）、两处薄冰区（真实薄冰踩上裂响，1.5 s 崩裂；负重步行跨直径 1.39 s < 1.5 s，冲刺更稳）；失足抓住冰边回干台，第二次失足后裂纹窗口延长 0.9 s；通过后目标转 D。
- **绳梯捷径**：谷底 `(-154,114)` 可拉开卡住的绳梯（或上层 `(-157,103)` 放下）；在梯端按 `E` 沿约 26 m 高差的绳梯平滑攀上/下（3.2 s 受控攀行），连通上下层并设置检查点。
- 失败重试检查点不回收剧情皮卷；全程目标明确提示两条路线与替代方案。

### D–E 避暑湖岸与双星台地
- 沿金线南岸进入避暑湖岸干石架 26 m 内触发 Heat（避开从 D 营地就远距暴晒导致不可达）；旧仓脊线不会直接触发，目标提示折回湖岸完成；
- 干石架 3 步：安置追随者（`Follower` 暂留干石架不再跟随入水，仍唯一）→ 卸下周文王木箱与皮卷（卷暂存干石架，解除负重）→ 走入湖岸浅水（真实地形浅水带，非深水）保持 2.8 s；水中净热暴露下降，暴热退去、衣物湿冷 12 s 散热加倍；
- 暴热退去后必须先回干石架取回皮卷与木箱（`LakeStage 2→3`）；未取回就离开湖区半径会被拦回并提示，完成后才允许去 E；
- 取回后进入 E 台地：两次观测（每次静止 2 s；移动中断），第二次观测后进入短恒纪元（蓝日），并与周文王进行 7 句第 7–8 章飞星/朝歌/万年历对话（按海人/周文王说话人拆分），完成才转 F；观测与对话前后有检查点。

### F 巨摆外环（真实穿摆或外围巡道）
- 第一道塔脚凹室按 `E` 听号子记录（4 秒一隙/8 秒一轮）；实际巨摆碰撞按真实摆球扫掠距离区分**外层冲击尘浪**（只逼退、不扣体温/不计连续失败）与**直接撞击**（扣体温、清穿摆进度，连续两次回最近安全凹室检查点，≤3 s 恢复操控；第二次失败后提示改走南侧巡道）；
- **直接路**：使用导出 13 座巨摆真实坐标与统一相位，必须实际按侧别穿过 Pendulum0 与 Pendulum2 两条摆线（校验竖向穿越与横向宽度；直接撞击清空未完成进度，外层尘浪不计失败/不清进度），两次完成才放行 G；仅等待安全窗（约 2.65 s）冲刺通过，摆球/号子/碰撞共用相位；摆线中心危险带不写入检查点，安全凹室/安全距离才保存；
- **南侧外围巡道**：按 `C` 低身穿过 `(492,39)` 撑木低洞 0.35 s，再到 `(611,3)` 检修台按 `E` 平滑攀上，完成后同样算走通并记录“摆阵号子记录”奖励；先攀检修台再低身穿洞的逆序也能走通；目标与反馈会动态引导；
- 到达 G 后门卫会检查是否走通摆阵/巡道，未通过会提示返回 F。

### G 王宫洞门/门卫/殿内验证与原路返回
- 到达殿前（金线终点/纣王附近）先按 `E` 完成 3 段门卫/纣王通报对话，才准许入殿；
- 矮门必须按 `C` 俯身并在门洞局部区域按 `E` 进入：2.0 s 长隧过渡（窄暗、稀疏火把日志/对话），入殿后夜空与鼎火氛围切换；
- 6 段占卜各带 0.75 s 冷却与 2 行多轮对话（乱 41 日、恒 5 日、乱 23 日、恒 18 日、乱 8 日、长恒 3 年 9 个月；沙漏/方孔/伏羲黑衣/青铜鼎/浸泡令），按 `E` 续句；
- 占卜完成后必须按 `C` 俯身原路退出矮门（按 `E` 或走出洞口均可）：洞外从黑夜变晴昼、`Thaw=1.0`、浸泡湖解冻、追随者移至 H 岸边；写入检查点与晴昼台词。

### H 干仓湖岸/八日浸泡/第八夜/回殿终局
- 保留 10 捆皮卷拾取/交付与首次交付解锁 H↔F 运卷道；前 8 次交付逐一写入“浸泡第 N 日”岸上观察（火塘渐密、复活人群、双结皮卷、第八夜篝火比星密）；
- 至少搬入 2 捆后，湖边追随者分两段交互：先查看带双结的皮卷，再喂水扶起复苏（0.35 s 防连按重复领取）；沿用唯一追随者；
- 复苏后目标改为到干仓广场中央参加第八夜庆典（`E`）：天空入夜、太阳未升起；再要求**实际走回 G 王宫洞门**（不走传送）；
- 殿前 3 段复命：周文王跪求/纣王烧鼎→三颗飞星/脱水令→exit/长隧外大雪；`TriggerEnding()` 依次写入干冰、淡蓝色固态氧氮、雪埋金字塔、四十八年/第 137 号文明/重启提示，`IsEndingSeen` 驱动既有 HUD 长夜条。

### 检查点与失败恢复
- 通用安全采样：稳定着地、可行走、非薄冰/非摆球危险区/非曝光/非湖中/非受控攀行时每 0.3 s 记录位置、朝向、天气、体温、热暴露、遮头状态；另在 A 木箱、B 火场、C 两段换影/交接、断层锚点/干台/绳梯、湖区干石架/完成、E 观测、F 凹室/穿摆、G 通报/退出、H 搬运/复苏/庆典等里程碑显式保存。
- 热倒/失温/薄冰/巨摆失败均回最近检查点并恢复对应天气/同伴位置；皮卷不丢失；目标从失误到重获操控立即恢复（巨摆硬直/冷却 ≤1.8 s + 去抖 0.3 s <3 s；失温沿用既有 6 s 求援期）。

## 5. 验证状态（严禁把离线结果当 UE 实测）

### 已执行（本阶段离线，无 UE / 无编译 / 无联网）

1. `python Stage\Gameplay\AdventureNext\Tools\verify_offline.py --report Stage\Gameplay\AdventureNext\Docs\offline_feasibility_report.json`
   - 610 项离线检查全部通过（静态平衡/BOM/禁止项/无新增反射类/无新增全局静态析构/既有 tokens 保留/Box 最小 diff/数据坐标与地形/三层椭球三点遮挡模型/薄冰与巨摆时序/湖区触发与步行热预算/对话组与母题/4 条分支状态机模拟/工具与清单自检/新增断点安全锚点）。
   - 关键数值：C 步行到旧影热值 35.01/100，新影到达 18.39/100；负重步行跨薄冰 1.39 s < 1.5 s；巨摆真实安全窗 2.647 s / 2.671 s，冲刺穿 10 m 1.44 s；湖区触发点至干石架旱岸最短约 26.6 m，负重步行热值 71.2/100（余量充足）；金线南岸距干石架最近 22.2 m，旧仓脊线最近 99.8 m。
   - `python Stage\Gameplay\AdventureNext\Tools\verify_breakpoints.py`：**350/350 通过**，用真实地形/湖/巨摆/门洞数据验证 102 段通路与 6 条断点分支（含巡道两种顺序、直接撞击清进度、摆线检查点安全、C/冰/湖失败重试、跨 PIE 复位、键位、C# 火堆桥与原著/卫士身份）。
2. `python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --dry-run`（`upper/lower/ladder/patrol` 与 `retry` 全部 exit 0）
   - 离线验证全部路点/路段可行走性与按键白名单（仅 `C,E,LeftShift,W` 等真实按键），输出计划摘要至 `Docs/dryrun_summary_*.json`；不连接 UE。
3. 临时沙盒（复制当前 Source/Config/Tools/docs 到临时目录）运行：
   - `install_adventure_next.py --mode check/apply/check/rollback/apply` 全通过（哈希校验、备份、恢复、新增文件删除均正确）；
   - 原工程 `Tools/verify_ue_static.py` 在应用本 Overlay 后通过 `1033` 项、失败 `0`（仅静态扫描，不等同 UE 编译/运行）；
   - `verify_offline.py --project-root <sandbox>` 通过。
4. `build_delivery_manifest.py` 重建 `install_manifest.json` 与 `Patches/*.patch`；`verify_offline.py` 校验清单哈希与当前 Overlay 同步。

### 尚未执行 / 需要合并后在常驻 UE 官方 MCP 实测

- **未编译 UE、未 Live Coding、未启动或操作 UE、未真实游玩**。本阶段未伪称 UE 实测。
- 合并后需由调度方：① 在常驻 UE 编辑器内对同一项目 Live Coding/编译（若需，遵循现有常驻流程）；② 手动启动全新 Selected Viewport PIE（`Tools/ResidentReview/start_pie.py`）；③ 运行 `mcp_route_automation.py --suite route --branch upper`（或 lower/ladder/patrol）以及 `--suite retry` 做真实走通与失败恢复；④ 参考 `Docs/VERIFICATION.md` 逐项核对截图/日志/手感，再决定是否微调点位或节奏。
- 真实路线自动化脚本中 `execute_python` 仅用于读取角色/世界时间与设置 `PlayerController` 控制朝向辅助瞄准（等价鼠标转镜头）；移动/交互/蹲伏/跳跃全部由官方 `InputToolset.ApplyInput` 真实按键驱动，不传送、不改位置/剧情状态、不使用 `1–8/T/V/G/F/M`；脚本内置 API 与按键白名单防篡改护栏并写入 summary。

## 6. 已知注意点（合并/实测时优先看）

- 自动路线依赖 `threebody-adventure-next.json` 与 `chaoge-world.json` 同时存在；缺失 JSON 时代码回退到内置默认点/数值，但扩展对话为空且不满足完整内容验收。
- 真实 PIE 路线自动化对物体碰撞（帐篷/木箱/仓库墙/守卫/台阶）敏感；已按导出的路线点与地形选点并 `--dry-run` 验证地形，但未在 UE 中实跑；若某段被场景物件卡住，脚本会明确报 `walk_to timeout/made no progress`，按报错坐标微调脚本路点即可（不影响游戏规则）。
- C 过顶后新影判定使用蓝日太阳方向对同一批碰撞体作三射线判定（未改 `WorldDirector` 的天空/灯光资产）；若实测希望视觉光源同步转向，需要另行修改场景导演（本分工禁止）。
- 巨摆直接路需要玩家离开金线主路进入塔阵中线；目标文本已写明“第一道塔脚凹室/两道巨摆线”，南侧巡道明确标出 `C` 低洞与 `E` 检修台；若实测可读性不足，可只调整 `threebody-adventure-next.json` 文本/半径/阈值，不必改结构。
- 未修改 `ThreeBodyGameMode.h`，因此 HUD 不能新增独立阶段面板；全部新进度通过既有 `GetObjectiveText/GetInteractPrompt/Toast/Journal/GetSky/GetThaw/IsEndingSeen` 呈现。
