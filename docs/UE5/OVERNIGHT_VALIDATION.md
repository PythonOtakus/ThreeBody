# ThreeBody 常驻 UE 夜间实机验收记录（2026-12-22）

> 结论：**单次启动的低配常驻编辑器 PID 11876 全程未重启/未关闭，已完成主角外观动作、HUD/第三人称截图与帧时、木箱/营火 C#/同伴交互回归、A–H 长夜真实按键推进、C 区失败恢复与门卫/终局实测；最后已退出 PIE，编辑器保持常驻。**
> 实机发现一项重要外观风险：**主角受光正脸/颈部肤色呈亮红色块**（详见 §3）；其余动作/HUD/交互/C#/流程/门卫/失败恢复均实测通过或有真实日志与截图佐证。A–H 通关验证为同一 PIE 连续真实按键进度（自动脚本在 G→H 返程台地小坎/路径处多次中止后，以人工路点修正与真实 `Space` 跳跃继续完成；未用传送/直接改状态冒充通关；夜间长时间卡住时发生过游戏自身失温复位，见 §3）。
> 本轮未改 `Source/`、`Config/`、`Content/`、`Tools/OpenEditor.ps1`、`.uproject`，未 Live Coding，未启动独立游戏/第二编辑器，未批量加载，未改系统/引擎，未删用户存档。

---

## 1. 启动前核对、保护与唯一启动

| 项目 | 结果 / 证据 |
|---|---|
| 起始 UE 进程 | 无 `UnrealEditor`/`UnrealEditor-Cmd`/`LiveCodingConsole`/`UnrealBuildTool`；`Get-Process` 与 `OpenEditor-WithUnrealSharp.ps1 -Unattended -NoWait` 内 `OpenEditor.ps1 -DryRun` 均确认 `READY`、无重复实例 |
| 四文档离线核对 | `docs/UE5/HERO_NEXT_FIX.md`、`HUD_NEXT_RESULT.md`、`ADVENTURE_NEXT_RESULT.md`、`THREEBODY_RENAME_RESULT.md` 与 `Stage/Gameplay/AdventureNext/Docs/VERIFICATION.md` 已读；主角手工姿态链路已移除，HUD/Adventure 已接入，改名后 C#/托管绑定已完成 |
| 源码与构建产物核对 | 以下 SHA-256 均与文档最终值一致：`ThreeBodyHeroAppearance.cpp 759dee78…`、`ThreeBodyHeroGuardPass.inl f7ce359a…`、`ThreeBodyHUD.cpp 9f6c6764…`、`ThreeBodyHUDLook.inl b04b05a2…`、`ThreeBodyGameMode.cpp 18a0dadf…`、`ThreeBodyGameModeBox.inl 84af61c4…`、`ThreeBodyAdventureNext.inl 6029c16c…`、`threebody-adventure-next.json df3c7f96…`、`UnrealEditor-ThreeBody.dll 5188ab65…`（3,098,112 B）、`ThreeBodyGameplay.dll 050ce8cf…`、`ThreeBody.RuntimeGlue.dll e3d3c5f0…`、`ThreeBody.uproject 1d31c85e…`；全部 `Source/ThreeBody` 文件 mtime 早于 DLL（最新源码 06:08:10，DLL 06:08:41），无需重新编译；`verify_ue_static.py` 文档记录 1033/1034 PASS（本轮未重复离线构建） |
| 启动配置保护 | 备份于 `Saved/ResidentReview/overnight_validation/prelaunch_20261222_061300/`（`manifest.json` + 原 `EditorPerProjectUserSettings.ini`、`PackageRestoreData.json` 逐字节副本，SHA-256 已记录）。启动前把 `EditorPerProjectUserSettings.ini` 的 `CleanShutdown=False` 改为 `True`（`RestoreOpenAssetTabsOnRestart=NeverRestore` 已是原值、无 `OpenAssetsAtExit`），把 UTF-16LE `PackageRestoreData.json` 的 `RestoreEnabled=true` 改为 `false`（`Packages=[]`），防止上次 05:10 崩溃后恢复资产页签。未删除任何用户文件 |
| **唯一一次启动** | 实际命令：`powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Stage\CSharp\OpenEditor-WithUnrealSharp.ps1" -Unattended -NoWait`；输出 `Started UnrealEditor.exe PID=11876`，退出码 0。启动时间 **2026-12-22 06:13:19**，参数为项目路径 + 低配 `-ExecCmds` + `-unattended`，无 `-game`/测试开关；**之后未再执行任何编辑器启动命令，未关闭/重启编辑器** |
| 启动后核对 | MCP：`editor_pid=11876`, `project=E:/Projects/ThreeBody/`, `engine=5.9.0-61469031`, 初始 `pie_running=False`，世界 `/Engine/Maps/Entry`；日志加载 `ThreeBody`/`ThreeBodyGameplay`/`ThreeBody.RuntimeGlue` 插件、`C# Hot Reload is ready`、`Starting MCP server on port 8000`；无资产页签恢复记录、无旧 `patch_3` 载入记录、无崩溃/断言 |

> 说明：期间另一个并行任务在 `Stage/Characters/HeroArmFix/` 写入暂存文件（07:00–07:12 时间戳）；本会话未读取/应用/合并它，活动 `Source/Config/Content` 全部哈希在结束时仍与文档一致（见 §5）。

---

## 2. 分阶段实测结果

所有 PIE 均为官方 MCP `EditorToolset.EditorAppToolset.StartPIE(PlayMode_InViewPort)`，通过 `Tools/ResidentReview/start_pie.py --expected-pid 11876` / `stop_pie.py --expected-pid 11876` 启停；每次退出 PIE 后均通过同一 MCP 连接确认 PID 11876 存活。共开启多轮 PIE（同一常驻编辑器内），每次停止日志均出现 `ThreeBodyHeroNext: HERO_RELEASE`（最终清理见 §5）。

### 2.1 主角外观、头发、动作与 G 预览（第一轮 PIE #1）

工具：`python Tools\HeroNext\review_hero_next.py --expected-pid 11876 --samples 12 --interval 0.05`（输出 `Saved/ResidentReview/overnight_validation/hero_review_console.txt`，summary `Saved/ResidentReview/hero_next_20261222_061640/summary.json`）。

- **工具结果：`RESULT: FAIL passed=37 failed=6`**，但**全程无崩溃/无 `Assertion failed`/`NamedValueArray.h` 断言未复现**，HeroNext 原生路径加载正常。6 项失败经完整日志核对为验收工具日志窗口/采样时机伪失败，非功能崩溃：
  - 脚本 `log_start` 设在 PIE 已加载完成后，漏读启动阶段 `HERO_LOAD_DONE ready=1 elapsed_ms=10572.9`、`HERO_CALIB ... mode=fallback_native`、`HERO_EXPR_SETUP resolved=8/8`、`HERO_MAT … Guard_Clo/Head/Hair`、`HERO_TINT …`、`HERO_HIDDEN_SLOT … Weapon hidden=1`、`HERO_ANIM key=idle`（完整日志另存 `Saved/ResidentReview/overnight_validation/hero_log_full.txt`；日志中这些行均真实存在）。
  - `Jump/fall/land states logged`：短跳采样窗口只记录了 `HERO_STATE key=jump` 与 `key=land`，`key=fall` 在同一轮后续自然下坠/传送落地过程中真实出现（`22.17.03/14/20` 多次），非状态机缺失。
  - `Expression blink morph evidence`：`HERO_EXPR_BLINK` 在脚本启动前已输出一次（`22.16.29`）。
- **真实通过项**：`SK_Guard` 成品外观、`SK_Guard_Head` LeaderPose、双 Groom 头发可见且绑定真实资产、材质 4 个 `MaterialInstanceDynamic`、隐藏武器槽、Cowl/Scroll 配件创建、无旧程序化组件、自然站姿（非 T-pose，臂下垂，身高 160.7 cm）、0.55 s 姿态变化 2.9 cm、头身骨对齐 0.0 cm、蹲伏胶囊状态、跳/落/走/跑状态、木柴拾取 `HERO_ACTION kind=pickup`、交谈鞠躬 `kind=bow`、蒙头 Cowl 显隐/Groom 恢复、背卷 Scroll 显隐、G 门卫预览进入/退出恢复主角视点、Bo/导演保留；`idle_front_far` 帧时 mean 33.33 ms / p95 33.33 ms / GPU p95 7.07 ms。
- **截图（17 张，`Saved/ResidentReview/hero_next_20261222_061640/screenshots/`）**：`01_idle_front_far.png`、`02_idle_front_near.png`、`03_idle_back_far.png`、`04_idle_back_near.png`、`05_idle_threequarter.png`、`06_crouch.png`、`07_jump_air.png`、`07b_fall_air.png`、`08_land.png`、`09_walk.png`、`10_jog_run.png`、`11_pickup_wood.png`、`12_interact_bow.png`、`13_head_cover.png`、`14_carry_scroll.png`、`15_guard_preview_G.png`、`16_after_G_exit_hero.png`。
- **补拍受光正脸近景**（官方 MCP `hero_extra_probe.py`，仅截图构图用途）：`Saved/ResidentReview/overnight_validation/hero_extra/front_near_lit.png`、`front_threequarter_lit.png`、`front_far_lit.png`。首轮默认正面机位逆光偏暗；受光近景确认**正脸/下颌/颈部皮肤亮红**（见 §3）。
- 画面观察：背面近景与第三人称背面（`04_idle_back_near.png`、`03_idle_back_far.png`、HUD 截图）头发顶髻、双 Groom、青绿上衣/棕色裙甲、无武器显示正常；`06_crouch.png` 实际仍为站姿（文档已说明蹲伏仅胶囊状态降级）；`13_head_cover.png` 画面全黑（该机位在 C 区被岩体/地形遮挡，仅日志/状态确认蒙头开/关，未获得有效 Cowl 近景）；`07_jump_air.png`/`07b_fall_air.png` 左臂旁可见一小块脱离状暗色附件/布片观感（轻微视觉瑕疵）。

### 2.2 HUD 字幕、第三人称截图与帧耗时（第一轮新 PIE）

工具：`python Tools\ResidentReview\capture_acceptance.py --expected-pid 11876 --out-dir "E:\Projects\ThreeBody\Saved\ResidentReview\overnight_validation\hud_acceptance"`（`summary.json`、`frame_times.csv`、输出 `hud_capture_console.txt`）。

| 点位 | 截图（1280×772） | 字节 | frame mean / p95 | GPU p95 | 定位误差 |
|---|---|---:|---|---:|---:|
| A 灰白曙光第三人称 | `Saved/ResidentReview/overnight_validation/hud_acceptance/screenshots/01_A_third_person.png` | 1,435,978 | 33.33 / 33.33 ms | 8.08 ms | 1.44 cm |
| 周文王 / 五层木箱 | `…/screenshots/02_wenwang_crates.png` | 1,449,774 | 33.33 / 33.33 ms | 7.88 ms | 1.46 cm |
| B 枯树火场 | `…/screenshots/03_B_fire_scene.png` | 1,453,513 | 33.33 / 33.33 ms | 7.58 ms | 1.75 cm |

画面/HUD：正常游戏 HUD 完整显示（左上地标卡、中央天象/行路针、右上当前目标、左下体温/热暴露/行囊、底部行内提示、右下 M/H 键位）；HUD 与主角身体无重叠；字幕/交互提示实际渲染清晰（如“与周文王交谈并同行 E”“营火需要 3 捆碎柴（当前 0/3）”）；帧时稳定在 30FPS 上限 33.33 ms。

### 2.3 交互回归：木箱、营火 C#、同伴（同一全新 PIE）

说明：`interaction_probe` 首跑（`Saved/ResidentReview/interaction_20261222_061821/`）位于外观验收之后的**同一 PIE**，因外观工具传送至 C 区触发了“大太阳·酷热”阶段，导致探针中反复热倒回缩影岩、同伴组件发现为空；该轮仅作为受污染数据保留，不当作失败结论。随后在**全新 PIE**重跑得到干净结果：

- 工具：`python Tools\ResidentReview\interaction_probe.py --expected-pid 11876`，输出 `Saved/ResidentReview/interaction_20261222_062020/`（`summary.json` + 13 张截图）。
- **木箱**：5 次 E `handledTicks=[1,1,1,1,1]`；日志出现“木箱打开…五层方格”“五层沙漏…”“周文王：先看木箱…”；截图 `01_box_00_prompt.png`、`02_box_01_after_e.png`…`02_box_05_after_e.png`、`03_box_06_stream_done.png`。
- **同伴**：与周文王按 E 后同行，`wenwangMoveAfterTalkCm=868.1`、`followerMoveAfterTalkCm=1015.6`；按 W 走 0.9 s 后主角移动 `369.0 cm`、周文王 `319.9 cm`、Bo `451.1 cm`，距离主角 `545.0/607.2 cm`，与改名验收记录一致；截图 `04_companions_00_before_talk.png`、`05_companions_01_following.png`、`06_companions_02_after_walk.png`（其中 `04…` 可见主角侧脸亮红问题）。
- **营火 C#**：3 捆碎柴 + 3 次打火共 6 次 E，全部 `handledTicks=[1,1,1,1,1,1]`；日志 `[FireBridge] UnrealSharp C# 营火规则已接管（类 /Script/UnrealSharp.ThreeBodyFireRulesBridge_C）`，随后“第一次打火只溅火星”→“第二次打火仍只溅火星”→“枯树下的营火重新燃起”，并追加原著对话（“烧些脱水者…”“路旁破损的皮卷只作记认…”）；`CAMPFIRE_STATE fire=0 lit=1 vfx_active=1 audio=1`；截图 `07_fire_00_unlit_side.png`、`08_fire_01_lit_side.png`、`09_fire_02_lit_steady.png`，实际火焰 VFX、HUD 火塘面板、底部字幕均正常显示。新日志 9 条（无热倒/异常）。

### 2.4 A–H 长夜真实按键推进（分阶段与最终结果）

工具：`Stage/Gameplay/AdventureNext/Docs/VERIFICATION.md` 的 `mcp_route_automation.py` 实机路线工具；因原工具存在路点/判定与真实碰撞不符，按该手册允许的“按报错坐标小步调整路点”原则，在 **`Saved/ResidentReview/overnight_validation/`** 生成保留原 Stage 脚本不变的验收副本 `mcp_route_automation_overnight.py`，差异见 `mcp_route_automation_overnight.diff`。所有真实路线只使用官方 `InputToolset.ApplyInput` 按键（`W/A/S/D/LeftShift/C/SpaceBar/E/R`）与 `PlayerController.set_control_rotation` 镜头朝向；`forbiddenKeysUsed=[]`（未用 1–8/T/V/G/F/M/Tab，未传送到目标、未改状态）。

**关键实测进度（均为真实按键与游戏日志）：**

- **A**：从出生点步行到木箱（不冲刺），12 步 E 完成五层流沙/两次光向日志，再与周文王对话同行；截图 `Saved/AdventureNext/overnight_route_upper_v9/01_A_box_done.png`、`02_A_companions.png`。
- **B**：沿金线走到 B，拾取 3 捆碎柴、3 次打火点燃营火并触发原著对话；截图 `03_B_fire_lit.png`。
- **C**：触发“大太阳临空”，在真实岩影点蒙皮遮头停留 2 s 触发“旧影里热浪暂退”，等待“太阳过顶”，绕至新影停留 2 s 触发“新影里热浪退去”，4 段 E 接卷并显示负重×0.86；截图 `04_C_shade_handoff.png`、`05_C_scroll.png`。
- **C→D 上层**：`E` 翻窄岩阶、“抓住岩缝上攀”日志通过，到 D 石窗营地。
- **D–E 避暑湖**：触发“暴热压来”→干石架安置追随者“你把追随者安顿在高出水位的干石架上”→卸下木箱与皮卷→浅水避热“暴热退去”→回干石架取回；截图 `06_lake_soak.png`。
- **E 双星台地**：两次 E 静止观测“第一次观测”“两次观测叠合”，按 `e_stars` 分组逐句 E 完成 7 句飞星/朝歌对话，日志“飞星与朝歌的预言已记入日志”；截图 `07_E_observatory.png`。
- **F 巨摆外环**：塔脚凹室 E 记录号子；真实同步相位冲刺穿过第一/第二道摆线，日志“穿过第一道同步巨摆线”“穿过两道同步巨摆线”（第二道出口位置因摆浪/角色落到名义出口外，验收副本加入了“真实位移≥4 m 且引擎计数日志出现”的兜底确认，仍由真实游戏侧别翻转触发）；截图 `08_F_pendulum.png`。
- **G 王宫洞门（门卫）**：在 G 出生点 (660,-140) 3 次 E；日志门卫“站住。乱纪元里，王宫不是谁都能进的地方。来者何人？”→周文王/纣王 dialogue→“纣王准你入殿占卜，门卫侧身让路”；按 `C` 俯身后 E 进长隧，日志“长隧窄而黑”；6 段占卜（每段间隔 >0.75 s）日志乱41日/恒5日/乱23日/恒18日/乱8日/长恒三年九个月及“六段预测全部印证”；保持俯身 E 退出，日志“洞外已从黑夜化作晴昼”，再按 C 起身；进入 H 阶段；截图 `09_G_prophecy.png`。门卫/守卫外观也由主角验收的 G 预览截图 `15_guard_preview_G.png` 与 `16_after_G_exit_hero.png` 佐证（预览相机可进/可退，主角视点恢复）。
- **H 干仓湖岸（10 捆皮卷/八日/复苏/庆典）**：按真实地形绕开干仓大厅（厅约占 x=524.8..541.2, z=-289.9..-254.1）及圆形广场高台（顶面约 16.28 m，北/东侧低约 1 m，从西北高坡 (506,-261.5) 自然步入广场）：10 次逐捆搬卷入仓（每捆 E 拾取/E 交仓），日志“第一车皮卷入仓”、第 1–8 日浸泡日观察、“十捆皮卷全部入仓”；到湖边 (510,-281) 两次 E：日志“带双结的皮卷…”“重新抓住岸石…”；回广场中央 E：日志“第八夜…太阳再也没有升起来”；截图 `10_H_store_days.png`（HUD 10/10）、`11_H_festival.png`（目标“回殿复命”）。自动路线在该 PIE 的最终返程 (619.6,-147.0) 台地 0.78 m 小坎处超时中止（`overnight_route_upper_v9/error.json`，进度已到 H 庆典完成，41/41 已到标记均通过），**同一 PIE 未重启**；随后通过真实输入 `W+Shift+Space` 0.85 s 跳上 G 台地（从 (619.6,-147.0, 中心高 37.69 m) 落到 (623.3,-146.6, 中心高 38.48 m)），再由 `resume_final.py` 用真实 `W/E` 走到 G 出生点，3 次 E 完成回殿复命：
  - 日志“三颗飞星”“四十八年”、终局“第 137 号文明在严寒中毁灭…重新启动”；HUD 显示“首章完成·长夜四十八年 / 长夜纪事·第 137 号文明·四十八年”及“长夜降临·第 137 号文明·四十八年（首章完成）”。
  - 截图：`Saved/AdventureNext/overnight_route_upper_v9_resumeFinal/12_long_night_ending.png`、`12b_long_night_ending_after.png`（summary 同目录）。
- **完整证据目录**：`Saved/AdventureNext/overnight_route_upper_v9/`（01–11 截图 + error.json，记录 A–H 庆典进度与返程台地中止）、`Saved/AdventureNext/overnight_route_upper_v9_resumeFinal/`（12/12b 截图 + summary.json）。两段为**同一 PIE 连续进度**；没有用传送或直接改状态冒充通关；夜间卡住分析期间游戏自身触发过失温复位（详见 §3）。

**原工具阻塞与验收副本修正（仅保存在 `Saved/ResidentReview/overnight_validation/`，未改 Stage 原工具）：**

1. C 区旧影数据点 `(-295,158)` 在 3.2 m 判定半径内但不在真实三射线岩影内；真实遮挡落在南侧约 2 m（`(-295.5,155.6)` 3 射线全遮挡、距中心 2.47 m），且先绕到区中心再折返会耗尽约 10 s 热暴露窗口 → 副本直接跑到真实旧影点。
2. 湖岸日志检查字符串 `安顿在高于水位的干石架` 与游戏实际日志 `安顿在高出水位的干石架上` 差一字 → 修正匹配串（静态核对全部 46 个标记仅此一处不匹配）。
3. 摆线出口位置判定只看冲刺结束后 0.18 s 瞬间且 2.8 m 容差过严；实际引擎已记录“穿过第一道/两道同步巨摆线”，角色因栽步/摆浪落在名义出口外 → 副本增加 2 s 出口位置轮询，并在位置超差时要求真实位移≥4 m 且引擎穿摆计数日志已出现，已确认标记在本轮内保留。
4. `walk_to` 在起点距容差边界仅 9 mm 时，一次 0.1 s 已进入容差但位移<0.2 m 被误报“无进展” → 改为仅当终点仍在容差外才报。
5. G 洞口直接斜插 `(640,-170)` 会顶到门体/墙体；需先沿洞门外法线走到 G 出生点 `(660,-140)` 再离开/返回。
6. H 干仓大厅/圆形广场与 G 台地存在真实碰撞：副本改为绕大厅北侧 (518,-249)/(556,-245)，广场从西北高坡 (506,-261.5) 进入；H→G 不能反向上 `(594.5,-193)` 的 4.37 m 垂直台地崖（离线地形数据在 G 台地边缘与实测碰撞不一致），需要沿东侧缓坡到 (619.5,-147) 后真实跳跃 0.78 m 小坎上 G 台地，或走南侧远绕缓坡。`SpaceBar` 为允许键。
7. 夜间返程长时间卡住会被游戏低温机制送回最近安全检查点（日志实际出现 `严寒夺走最后一点体温……你在最近安全检查点醒来，皮卷仍在。`，本轮卡点分析期间共出现 10 条；最终存活的回殿与结局截图体温 53/61）。属于真实失败恢复机制，同时提示返程需避免长时间停滞。

### 2.5 失败恢复 suite（C 区两次热倒，新一轮全新 PIE）

工具：`python Saved\ResidentReview\overnight_validation\mcp_route_automation_overnight.py --expected-pid 11876 --suite retry --branch upper --screenshots --max-chunk 1.8 --out-dir "E:\Projects\ThreeBody\Saved\AdventureNext\overnight_retry_final"`。

- 结果：**exit 0，`MODE=real_walkthrough_official_mcp SUITE=retry BRANCH=upper OK legs=17 inputs=91 walkM=644.3 keys=E,LeftShift,W`**；`completed=true`、`forbiddenKeysUsed=[]`（summary：`Saved/AdventureNext/overnight_retry_final/summary.json`）。
- 14 个日志标记全部 True，包含：A 木箱/同行、B 拾柴/营火/原著对话、C `大太阳临空` → 故意在烈日下两次 `热暴露达到 100` + `缩影岩前` 复位 + 第二次 `烈日` 加速恢复提示 → 旧影 `旧影里热浪暂退` → `太阳过顶` → 新影 `新影里热浪退去` → 4 段交接 `接住周文王卷好的皮卷`、`负重使平地速度变为`。
- 截图 5 张：`Saved/AdventureNext/overnight_retry_final/01_A_box_done.png`、`02_A_companions.png`、`03_B_fire_lit.png`、`04_C_shade_handoff.png`、`05_C_scroll.png`。

---

## 3. 风险、未解问题与透明声明

1. **【重要外观风险・未修复】主角正脸/下颌/颈部呈亮红色块**：在受光近景 `Saved/ResidentReview/overnight_validation/hero_extra/front_near_lit.png`、`front_threequarter_lit.png`、`front_far_lit.png` 及同伴对话截图 `Saved/ResidentReview/interaction_20261222_062020/04_companions_00_before_talk.png` 中清晰可见，脸部像被错误红色材质覆盖（疑头部材质覆盖/染色参数或头部槽位问题）。背面/头发/衣服/无武器显示正常；首轮默认 A 正面逆光图偏暗掩盖了该问题。按要求本轮只验证、未改源码/未合并任何修复（并行出现的 `Stage/Characters/HeroArmFix/` 未读取、未应用）。
2. **头部蒙皮 Cowl 近景未获得有效画面**：`13_head_cover.png` 机位在 C 区被岩体遮挡几乎全黑；日志/状态（`HERO_HEAD_COVER on=1 cowl=1 grooms_visible=0`、可关回）通过，但 Cowl 实际观感仍待摄像位补验。
3. **蹲伏无视觉压低**：`06_crouch.png` 与 `HERO_CROUCH on=1` 证明仅胶囊半高 88→40 cm 变化，角色外观仍站立（`HERO_NEXT_FIX.md` 已知降级，需后续原生动画资产）。
4. **动作小瑕疵**：`07_jump_air.png`/`07b_fall_air.png` 左臂附近可见小块脱离状暗色附件/布片观感；`14_carry_scroll.png` 卷轴配件与身体挂点位置偏外；不影响功能但影响观感。
5. **夜间低温与长返程**：H 回 G 夜间路线在卡点停滞会触发失温复位（共 10 条日志记录）；正常顺利返程可存活到终局（截图体温 53/61），但路线较绕且 G 台地小坎需要跳（或走更远的南侧缓坡）。若后续调整关卡地形，建议加明显坡道/台阶。
6. **数据/工具不一致（非源码缺陷）**：C 旧影判定中心数据点在 3.2 m 圆内但不保证射线遮挡，真实岩影偏移约 2 m；H 圆形石台高台无正面踏步，只能从西北坡地步入；G 洞门出口斜向行走会顶墙体；G 台地碰撞高度与导出地形 JSON 在部分边缘不一致（导出地形 34.33 m vs 实测碰撞 37.58 m）。以上已导致原 Stage 路线验收工具在 v1/v2/v3/v4/v5/v6/v7/v8/v9 多轮提前中止，全部修正只保存在 `Saved/ResidentReview/overnight_validation/mcp_route_automation_overnight.py`（diff 同目录），原 `Stage/Gameplay/AdventureNext/Tools/mcp_route_automation.py` 未修改。
7. **验收工具采样问题**：`review_hero_next.py` 只统计脚本启动后的日志，导致启动期材质/校准/表情日志被判缺失，及短跳采样漏 `fall`；建议后续工具把 `log_start` 设为本次 PIE 启动位置并延长跳跃窗口。本轮未改该工具。
8. **受污染首轮交互**：第一轮 interaction_probe 因外观验收传送至 C 已触发酷热状态而异常（热倒/同伴指标 null），不作为结论；已用全新 PIE 干净复验并保留两轮数据路径。
9. **外部并行暂存**：`Stage/Characters/HeroArmFix/` 于本会话期间出现（非本会话创建），未合并；活动 `Source/Config/Content` 结束时仍与文档哈希一致（§5）。
10. **未执行**：未做全部 4 条 C–D 分支（lower/ladder/patrol）的完整通关（仅 upper 完整到长夜终局 + retry 失败恢复；离线 dry-run 通过）；未做完整 `-ThreeBodySmokeTest`/`-ThreeBodyFireSelfTest` 独立进程测试（因禁止独立启动）；未做 4GB 显存硬上限专项（本轮低配实时显存/帧时见 §2.2，无 OOM/崩溃）；未做 Live Coding。

---

## 4. 截图与证据索引

| 类别 | 路径 |
|---|---|
| 启动前保护备份/清单 | `Saved/ResidentReview/overnight_validation/prelaunch_20261222_061300/`（`manifest.json`、两个原文件副本） |
| 主角外观/动作工具输出与摘要 | `Saved/ResidentReview/hero_next_20261222_061640/`（`summary.json`、`screenshots/01…16` 含 `07b`，17 张）、`Saved/ResidentReview/overnight_validation/hero_log_full.txt`、`hero_review_console.txt` |
| 主角受光近景（重要风险证据） | `Saved/ResidentReview/overnight_validation/hero_extra/front_near_lit.png`、`front_threequarter_lit.png`、`front_far_lit.png`、`summary.json` |
| HUD 第三人称 + 帧时 | `Saved/ResidentReview/overnight_validation/hud_acceptance/screenshots/01_A_third_person.png`、`02_wenwang_crates.png`、`03_B_fire_scene.png`、`summary.json`、`frame_times.csv` |
| 干净交互回归（木箱/同伴/营火） | `Saved/ResidentReview/interaction_20261222_062020/`（13 张 PNG + `summary.json`：`01_box_00_prompt.png`、`02_box_01…05_after_e.png`、`03_box_06_stream_done.png`、`04_companions_00_before_talk.png`、`05_companions_01_following.png`、`06_companions_02_after_walk.png`、`07_fire_00_unlit_side.png`、`08_fire_01_lit_side.png`、`09_fire_02_lit_steady.png`） |
| A–H 真实按键最终会话截图 | `Saved/AdventureNext/overnight_route_upper_v9/`：`01_A_box_done.png`…`11_H_festival.png`（及 `error.json` 记录 41/41 标记与台地小坎中止） |
| 长夜终局截图 | `Saved/AdventureNext/overnight_route_upper_v9_resumeFinal/12_long_night_ending.png`、`12b_long_night_ending_after.png`、`summary.json` |
| C 区失败恢复 suite | `Saved/AdventureNext/overnight_retry_final/`（`summary.json`、`01…05` 截图） |
| 验收路点修正副本/差异 | `Saved/ResidentReview/overnight_validation/mcp_route_automation_overnight.py`、`mcp_route_automation_overnight.diff`、`make_route_variant.py`、`resume_h.py`/`resume_h2.py`/`resume_h3.py`/`resume_final.py`、`hero_extra_probe.py` |
| 中间卡点画面与碰撞采样 | `Saved/ResidentReview/overnight_validation/stuck_g_exit.png`、`stuck_h_spawn.png`、`stuck_h_plaza.png`、`stuck_h_return.png`、`stuck_return_cliff.png`、`hg_collision_grid.json` |
| PIE 启停报告 | `Saved/ResidentReview/pie/`（`start_20261222_061613.json` 等各轮、`stop_20261222_080728.json` 最终退出） |
| 最终会话日志 | `Saved/Logs/ThreeBody.log`（PID 11876 会话，约 7.19 MB；本轮全文扫描 0 `Assertion failed`、0 `Fatal error`、0 `LogWindows: Error`、0 `RequestExit`、0 `HERO_LOAD_ERROR/FAILED`；仅启动时 13 条引擎 `LogAutomationTest: Error: Condition failed` 噪声） |
| 新崩溃目录 | `Saved/Crashes/` 无 06:13 之后新增（仍仅旧 4 个目录，最新仍是 05:10:25 旧崩溃） |

---

## 5. 最终状态、清理与可复现操作

**最终状态（验收结束时）：**

- 进程：仅 **`UnrealEditor.exe PID=11876`**（Started 2026-12-22 06:13:19，Responding=True，WorkingSet≈2.38 GB）；无 `UnrealEditor-Cmd`/`LiveCodingConsole`/`UnrealBuildTool`/`AutomationTool`/`MSBuild`。
- 官方 MCP `python Tools\ResidentReview\status.py --expected-pid 11876`：`editor_pid=11876`、`project=E:/Projects/ThreeBody/`、`engine=5.9.0-61469031`、**`pie_running=False (pie_worlds=0)`**，世界仅 `/Engine/Maps/Entry`（不可捕获 PIE 无残留）。
- 清理日志：`python Tools\HeroNext\review_hero_next.py --cleanup-log` → `[PASS] cleanup log: release=True release_after_build=True errors=0`；最终 PIE 退出日志 `[00.07.27] ThreeBodyGuardPass01: RELEASE ...`、`ThreeBodyHeroNext: HERO_RELEASE built=1 objects=39 async_handle=1`。
- 活动文件：`Source/`、`Config/`、`Content/`、`Tools/` 无本会话修改；关键哈希全部与文档一致（§1）；`Stage/Gameplay/AdventureNext/Tools/` 原文件未改（本会话分析导入产生的 `__pycache__` 已清理）。仅 `Saved/` 下产生运行证据/日志/配置备份，以及外部并行产生的 `Stage/Characters/HeroArmFix/`（未触碰）。
- 配置现状：`RestoreOpenAssetTabsOnRestart=NeverRestore`、`PackageRestoreData.RestoreEnabled=false, Packages=[]`；`CleanShutdown` 在编辑器运行态由引擎写回 `False`（常驻运行正常）；恢复页签保护继续有效。

**可复现操作（若后续人工重新验收；请勿在已有 PID 11876 时重复启动编辑器）：**

```powershell
# 0) 只读确认常驻编辑器与 PIE 状态（不要杀进程、不要重启）
python Tools\ResidentReview\status.py --expected-pid 11876
python Tools\ResidentReview\stop_pie.py --expected-pid 11876

# 1) 主角外观/动作/G 预览（需全新 PIE）
python Tools\ResidentReview\start_pie.py --expected-pid 11876 --warmup 3.0
python Tools\HeroNext\review_hero_next.py --expected-pid 11876 --samples 12 --interval 0.05
python Saved\ResidentReview\overnight_validation\hero_extra_probe.py   # 受光正脸补拍

# 2) HUD/第三人称/帧时（同一 PIE）
python Tools\ResidentReview\capture_acceptance.py --expected-pid 11876 --out-dir "E:\Projects\ThreeBody\Saved\ResidentReview\overnight_validation\hud_acceptance"

# 3) 干净交互回归（建议全新 PIE）
python Tools\ResidentReview\stop_pie.py --expected-pid 11876
python Tools\ResidentReview\start_pie.py --expected-pid 11876 --warmup 3.0
python Tools\ResidentReview\interaction_probe.py --expected-pid 11876

# 4) A-H 真实路线（原 Stage 工具不含验收路点修正；以下为修正副本）
python Saved\ResidentReview\overnight_validation\mcp_route_automation_overnight.py --dry-run --suite route --branch upper
python Saved\ResidentReview\stop_pie.py --expected-pid 11876
python Tools\ResidentReview\start_pie.py --expected-pid 11876 --warmup 3.0
python Saved\ResidentReview\overnight_validation\mcp_route_automation_overnight.py --expected-pid 11876 --suite route --branch upper --screenshots --max-chunk 1.8 --out-dir "E:\Projects\ThreeBody\Saved\AdventureNext\overnight_route_upper_v9"

# 5) C 区失败恢复（全新 PIE）
python Tools\ResidentReview\stop_pie.py --expected-pid 11876
python Tools\ResidentReview\start_pie.py --expected-pid 11876 --warmup 3.0
python Saved\ResidentReview\overnight_validation\mcp_route_automation_overnight.py --expected-pid 11876 --suite retry --branch upper --screenshots --max-chunk 1.8 --out-dir "E:\Projects\ThreeBody\Saved\AdventureNext\overnight_retry_final"

# 6) 完成后退出 PIE，保持编辑器常驻
python Tools\ResidentReview\stop_pie.py --expected-pid 11876
python Tools\HeroNext\review_hero_next.py --cleanup-log
python Tools\ResidentReview\status.py --expected-pid 11876
```

**人工继续收尾说明**：如果再次走到 H→G 返程，按 `mcp_route_automation_overnight.py` 路线：广场→高坡入口 (506,-261.5)→西北外侧 (518,-249)→东北外侧 (556,-245)→沿东侧缓坡到 (619.5,-147.0)→真实 `Space+W+Shift` 跳上 0.78 m 台地→(660,-140) 完成 3 段复命；夜间不要长时间停在路上，以免失温回检查点。修好脸部红色材质、Cowl 近景摄像位与回程坡道后再做一次更顺的全自动通关验收会更好。
