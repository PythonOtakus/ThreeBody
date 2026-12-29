# HeroArmFix 接入结果（ThreeBody / UE 5.9 / PID 11876）

> 最终结果：**通过**。仅接入 `Stage/Characters/HeroArmFix` 这一项纯数据修复及其校验/安装工具；在独占的常驻编辑器 PID **11876** 中通过官方 MCP 完成 Selected Viewport PIE 实机验证，缺臂恢复、材质自然、动画与走跑跳互动无退化，并追加了默认 HUD、实际第三人称镜头与正常主光清晰近景截图。
> PIE 已退出，常驻编辑器 PID **11876** 保持存活；**未改 C++，未 Live Coding，未编译，未重开/关闭编辑器，未启动独立窗口，未做引擎/系统变动，未付费上传，未执行 git 清理/提交**。

---

## 1. 安装前核对与预检

| 项目 | 实测结果 | 证据 |
|---|---|---|
| 常驻编辑器 | `UnrealEditor` PID **11876**，MCP `editorPid=11876`、工程 `E:/Projects/ThreeBody/`、引擎 `5.9.0-61469031` | `Tools\ResidentReview\status.py --expected-pid 11876 --json` |
| PIE 初始状态 | `pie_running=False`，仅 Editor 世界 `/Engine/Maps/Entry` | 同上 |
| 4 个覆盖目标 | 全部与 `Stage/Characters/HeroArmFix/Baseline/baseline_hashes.json` 基线一致（未合并态）：`threebody-hero-next.json d8662c7d…`、`build_hero_next.py f5808145…`、`verify_hero_next.py fd918fec…`、`review_hero_next.py 88f16b90…` | 安装前 SHA-256 比对 |
| C++ 控制文件 | `ThreeBodyHeroGuardPass.inl f7ce359a…`、`ThreeBodyHeroAppearance.cpp/.h`、`ThreeBodyCharacter.cpp/.h` 均与基线一致 | 同上 |
| 关键资产/配置控制项 | `ThreeBodyGuardPass01.inl`、`threebody-guard-pass01.json`、`SK_Guard`、`SK_Guard_Head`、`MI_Guard_Head/Hair/Face_Eyelashes`、`M_skin_Base`、`MF_skin_globalAdjustmentsPostBake`、`ThreeBody.uproject` 全部哈希一致 | 同上 |
| Stage 离线自检 | `python Stage\Characters\HeroArmFix\Tools\HeroArmFix\verify_hero_armfix.py`：**136/136 PASS** | 命令输出 |
| 安装预演 | `install_hero_armfix.py --dry-run`：4 个 `replace-baseline` + 3 个 `create`，共 7 个文件，无冲突、不写文件 | 命令输出 |

安装前已实看旧截图 `Saved/ResidentReview/hero_next_20261222_061640/screenshots/02_idle_front_near.png` 与 `05_idle_threequarter.png`：前者逆光近剪影、袖口到手之间前臂缺失；后者同样前臂消失、脸发红、发色偏黄。

---

## 2. 安装、备份、回退预演与离线复核

### 2.1 正式安装（仅 7 个文件，不含可选文档）

执行：`python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --apply`

- 覆盖 4 个文件：
  - `Content/Data/threebody-hero-next.json`（`dfb585cc…`）
  - `Tools/HeroNext/build_hero_next.py`（`d4a69289…`）
  - `Tools/HeroNext/verify_hero_next.py`（`3c4136d2…`）
  - `Tools/HeroNext/review_hero_next.py`（`4224f2a2…`）
- 新增 3 个工具文件：
  - `Tools/HeroArmFix/uasset_evidence.py`（`bda7b053…`）
  - `Tools/HeroArmFix/install_hero_armfix.py`（`891103be…`）
  - `Tools/HeroArmFix/verify_hero_armfix.py`（`e6a2439d…`）
- 未安装可选的 `docs/UE5/HERO_ARMFIX.md`；未改任何 `Source/`、`Config/`、`Content/Guard/`、`ThreeBody.uproject`、`Tools/ResidentReview/`、`Stage/Characters/HeroNext/` 或其它文件。

### 2.2 备份哈希

- 备份目录：`Stage/Characters/HeroArmFix/Backups/20261222_081121/`
- 清单：`Stage/Characters/HeroArmFix/Backups/20261222_081121/install_manifest.json`
- 4 个被覆盖文件的备份副本均与清单 `beforeSha256` 及 `Baseline/baseline_hashes.json` 逐项一致（`ALL_BACKUP_HASHES_OK=True`）；7 个安装后文件均与清单 `installedHash`/Stage 候选逐字节一致。

精确回退命令（如需）：

```powershell
python Tools\HeroArmFix\install_hero_armfix.py --restore-backup Stage\Characters\HeroArmFix\Backups\20261222_081121
```

### 2.3 回退预演（真实备份 + 临时沙箱副本）

在 `C:\Users\Administrator\AppData\Local\Temp\opencode\` 临时沙箱复制安装后文件并调用真实备份执行 `--restore-backup`：

- 4 个被覆盖文件全部恢复为基线 SHA-256：`d8662c7d…` / `f5808145…` / `fd918fec…` / `88f16b90…`（`RESTORED_OK` ×4）；
- 3 个新增工具文件全部删除，`Tools/HeroArmFix/` 空目录同步清除（`REMOVED_OK` ×3，`NEW_TOOL_DIR_GONE=True`）；
- 现用工程未被此预演触碰；预演结果 **PASS**。

### 2.4 安装后离线复核

- `python Tools\HeroArmFix\verify_hero_armfix.py`（installed 模式）：**144/144 PASS**。
- `python Tools\HeroNext\verify_hero_next.py`：**248/248 PASS**（含静态、动画、崩溃路径回归与旧补丁/安装器沙箱）。
- 复查：全部 C++ 源文件/控制资产哈希未变；7 个安装文件与 Stage 候选逐字节一致。

---

## 3. Selected Viewport PIE 实机验证（官方 MCP，PID 11876）

启动：`python Tools\ResidentReview\start_pie.py --expected-pid 11876 --wait-world 20`
- 嵌入 Selected Viewport PIE（`PlayMode_InViewPort`）正常启动，世界 `UEDPIE_0_Entry.Entry`，常驻编辑器 PID 11876 存活。
- 启动报告：`Saved/ResidentReview/pie/start_20261222_081146.json`。

### 3.1 `review_hero_next.py` 结构与动作验收

执行：`python Tools\HeroNext\review_hero_next.py --expected-pid 11876 --out-dir Saved\ResidentReview\hero_armfix_20261222_081150`
- 输出：`summary.json`，截图 19 张，`frame_timings.json`。
- 探针结果：**41 PASS / 4 FAIL**。4 个 FAIL 均为探针日志切片问题：`Probe` 在 PIE 启动完成后才记录 `log_start`，因此 BeginPlay 早期的 `HERO_LOAD_DONE/ready=1`、`HERO_CALIB`、`HERO_BUILD`、`HERO_EXPR_SETUP resolved=8/8`、`HERO_ANIM key=idle`、`HERO_EXPR_BLINK` 落在切片之前；这些行在同一次 PIE 的完整 `Saved/Logs/ThreeBody.log` 中全部存在且无错误。为避免偏离本项安装候选，未改探针脚本，按完整日志复核为**假阴性**，不代表运行时问题。

关键实机数据（来自 `summary.json` 与完整 PIE 日志）：

| 验收项 | 实测结果 |
|---|---|
| 外观构建 | `HERO_LOAD_DONE ready=1 ... body_bones=152 head_bones=152 head_morphs=51 grooms=2/2 anims=6 mi_bases=7`；`HERO_BUILD`、`HERO_CALIB`、`HERO_EXPR_SETUP resolved=8/8` 均出现 |
| Body 材质 | 6 槽均为成品：`MI_Guard_Skirt / M_Transparent / MI_Guard_Pants / MI_Guard_Clo / MI_Guard_Weapon / MI_Guard_Misc`；`material_classes` 无 `MaterialInstanceDynamic`；`shown_slots=[true,true,true,true,true,true]`（槽 4 未隐藏） |
| Head 材质 | 6 槽均为成品：`MI_Guard_Teeth / MI_Guard_EyeR_Baked / MI_eye_lacrimal_fluid_unified / MI_eye_occlusion_unified / MI_Guard_Face_Eyelashes / MI_Guard_Head`，无 MID |
| Groom 材质 | Groom0/Groom1 均为 `MI_Guard_Hair`，无 MID |
| 旧覆盖日志 | 当前 PIE 会话中 `HERO_HIDDEN_SLOT`、`HERO_MAT target=Body/Head/Hair`、`HERO_LOAD_ERROR`、`HERO_MAT_MISSING` 均为 **0** |
| 姿态/骨架 | 自然站姿：双手距 `57.23 cm`、手平均低于头 `76.0 cm`、头高于脚 `160.41 cm`；0.55 s 姿态位移 `3.8004 cm`（待机动画运行）；头身骨对齐 `0.0 cm` |
| 蹲伏 | `C` 触发 `HERO_CROUCH on=1`，胶囊半高 `88.0 → 40.0`，再按恢复 `on=0` |
| 跳跃/下落/落地 | `HERO_STATE key=jump/fall/land` 全部记录；离地且最终 `isFalling=False` 落地回归 |
| 行走/奔跑 | `HERO_STATE key=walk/jog` 记录；实测速度 `181.93 / 383.6 cm/s` |
| 交互 | 拾取木柴 `pick_wood`、周文王互动 `bow`、兜帽切换 `HEAD_COVER on=1/0`（Cowl 可见/Groom 隐藏并恢复）、携带皮卷 `carry_scroll`（Scroll 可见）全部 PASS |
| G 视角切换 | 进入卫士预览相机 `CameraActor_0`，退出恢复 `ThreeBodyCharacter_0`；主角可见、Body 继续 tick、Bo/director 保留 |
| 性能样本 | `idle_front_far` 帧时 mean/p95 `33.33 ms`，GPU p95 `7.12 ms`（非严格样本记录） |

### 3.2 实机截图实看结论（`Saved/ResidentReview/hero_armfix_20261222_081150/screenshots/`）

- `02_idle_front_near.png`、`05_idle_threequarter.png`：与旧基线同机位对照，前臂/护臂/手已连续完整；`02` 仍为逆光角度故整体偏暗（场景光照/机位，不再有红脸黄发与几何缺失）；`05` 侧光下脸为自然肤色、发色深棕、护臂与手完整。
- `05b_idle_front_near_lit.png`、`05c_idle_threequarter_lit.png`：正常主光正面/侧前 3/4，肤色自然、深棕头发、双前臂护臂与手掌连续，非黑剪影。
- `09_walk.png`、`10_jog_run.png`、`07_jump_air.png`、`12_interact_bow.png`：走/跑/跳/互动动态截图实看无退化，前臂护臂随动作保持连续。
- `15_guard_preview_G.png`、`16_after_G_exit_hero.png`：G 预览与退出后主角外观正常。

---

## 4. 追加验证：默认 HUD、实际第三人称镜头、正常主光清晰近景

`review_hero_next.py` 会临时调整相机属性并隐藏 HUD；为验证真实默认状态，退出该次 PIE（清理日志 PASS）后重新以 Selected Viewport 启动干净 PIE（最终启动报告 `Saved/ResidentReview/pie/start_20261222_081800.json`），运行仅存放于运行产物目录的补拍探针：
`python Saved\ResidentReview\hero_armfix_20261222_081150\extra_probe.py --expected-pid 11876 --out-dir Saved\ResidentReview\hero_armfix_20261222_081150` → **11/11 PASS**（`extra_summary.json`）。

### 4.1 默认 HUD 与实际第三人称相机核对

- 视角目标 `ThreeBodyCharacter_0` 为玩家角色；默认弹簧臂实测：`targetArmLength=740.0`、`socketOffset=[0,42,0]`、`targetOffset=[0,0,58]`、`doCollisionTest=True`、`enableCameraLag=True`、`usePawnControlRotation=True`、`cameraLagSpeed=9.0`、`probeSize=14.0`、相机 `FOV=55.0`（未采用探针改写的 near/FOV 参数）。
- `extra_01_default_hud_spawn_thirdperson.png`：出生点默认 HUD（左上罗盘/区域、顶部天象条、右上目标、左下状态条、键位提示）完整显示 + 实际第三人称背后镜头；主角后视可见双臂护臂与手完整、背面衣料细节正常。
- `extra_02_default_hud_sunlit_front_thirdperson.png`：同一默认第三人称相机与默认 HUD，主角位于受光测试点面向主光，正面肤色、深棕头发、护臂与手完整清晰。
- `extra_03_default_hud_sunlit_threequarter_thirdperson.png`：默认 HUD + 实际第三人称侧前 3/4，同样材质/手臂正常。

### 4.2 正常主光清晰近景（仅实拍时隐藏 HUD，测后恢复）

用真实 `H` 输入隐藏 HUD 后，为清晰展示细节，临时将主角自身 `CameraComponent` 设为绝对世界变换进行近距离取景（FOV 保持游戏当前 55°，不生成 Actor、不改资产/源码）；拍完即恢复绝对标志、原相对变换与默认 HUD。最终状态检查：`viewTarget=ThreeBodyCharacter_0`、弹簧臂 `740`、相机距主角 `747.48 cm`、FOV `55`、弹簧臂默认参数全部恢复。

- `extra_04_lit_closeup_full_body.png`：正常主光全身清晰近景，完整头顶与双脚，双前臂护臂+手连续，衣料纹理与配色自然，无黑剪影。
- `extra_05_lit_closeup_upper_body.png`：上半身近景，脸部正常肤色、深棕头发、护臂甲片与衣料细节清晰。
- `extra_06_lit_closeup_forearms_hands.png`：双前臂/护臂/手部特写，袖口→护臂甲片→手腕→手掌手指完整连续，双手手指形态正常，无透明缺失。
- `extra_07_lit_closeup_face_hair.png`：脸与头发特写，自然肤色/五官、深棕发丝层次正常，不再是旧基线的亮红脸或黄发。

---

## 5. 退出 PIE、清理日志与最终状态

- 最终退出：`python Tools\ResidentReview\stop_pie.py --expected-pid 11876 --wait 20`
  - 报告：`Saved/ResidentReview/pie/stop_20261222_081845.json`；`PIE stopped; editor still alive: PID 11876`。
- 清理日志：`python Tools\HeroNext\review_hero_next.py --cleanup-log`
  - `[PASS] cleanup log: release=True release_after_build=True errors=0`（当前会话 `HERO_RELEASE` 在最后一次 `HERO_BUILD` 之后，无错误）。
- 最终编辑器状态：`status.py --expected-pid 11876 --json` 显示 `editorPid=11876`、`engineVersion=5.9.0-61469031`、`pieRunning=false`、`pieWorldCount=0`，仅 Editor 世界 `/Engine/Maps/Entry`。
- 变更边界复核：全部 `Source/` 控制文件与关键 `/Game/Guard` 资产/配置哈希未变；安装的 7 个文件与 `Stage/Characters/HeroArmFix` 候选逐字节一致；未安装可选 `docs/UE5/HERO_ARMFIX.md`；未执行任何 Live Coding/编译/进程重启/独立窗口/上传/git 清理或提交。

---

## 6. 证据索引与已知边界

- 主评审：`Saved/ResidentReview/hero_armfix_20261222_081150/summary.json`、`frame_timings.json`、`screenshots/01…16*.png`。
- 追加验证：`Saved/ResidentReview/hero_armfix_20261222_081150/extra_summary.json`、`screenshots/extra_01…07*.png`、`extra_probe.py`（仅运行产物，未安装到 `Tools/`）。
- PIE 报告：`Saved/ResidentReview/pie/start_20261222_081146.json`、`start_20261222_081800.json`、`stop_20261222_081845.json`（及中间重入报告）。
- 日志：`Saved/Logs/ThreeBody.log`。
- 备份/回退：`Stage/Characters/HeroArmFix/Backups/20261222_081121/install_manifest.json`；离线报告：`Stage/Characters/HeroArmFix/Docs/OFFLINE_REPORT.json`。
- 已知边界（与本项说明一致）：槽 4 `MI_Guard_Weapon` 同时承载武器与前臂护臂，本修复优先恢复前臂完整并沿用已完成验证的 Guard 成品材质，因此主角会显示该槽的剑；行旅者专属衣料 RT 调色按本修复设计回归成品 `MI_Guard_*`（节省 16 MiB RT）；逆光机位 `02` 仍偏暗属场景/机位光照，受光效果以 `05b/05c` 与 `extra_02…07` 为准；兜帽状态 `13_head_cover.png` 的既有偏暗表现不在本项范围。本次无需回退，未再调整任何本项数据。
