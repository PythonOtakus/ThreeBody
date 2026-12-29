# Stage/Animation/SkirtAudit · 行旅者长袍下摆穿模修复（数据开关，待合并）

> 独占目录：`Stage/Animation/SkirtAudit/`。**仅离线准备/校验**：未启动或操作 UE，未使用 UE MCP，未运行 PIE，未 Live Coding/编译，未开独立窗口，未修改现用 `Source/`、`Script/`、`Config/`、`Content/`、`Tools/`、`Stage/Characters/HeroNext/` 或 `.uproject`，未上传/付费、未 git 清理/提交。
> 修复性质：**纯数据（JSON）+ 同步工具更新**；`Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 与全部资产/动画/灯光逐字节不变；合并后**无需编译、无需 Live Coding、无需重启编辑器**，只需退出并重进 PIE 读取新 JSON。
> 实机效果须由后续常驻编辑器会话按 [`Docs/SKIRTAUDIT.md`](Docs/SKIRTAUDIT.md) 第 6 节验收；本阶段不声称已实机通过。

## 1. 问题与结论（TL;DR）

| 项 | 内容 |
|---|---|
| 现象 | 行旅者（海人）主角走/跑时，Guard 长袍外层裙摆与腿部严重穿模 |
| 根因 | `performance.disable_cloth: true` → `Body->bAllowClothActors=false; bDisableClothSimulation=true`，原包 `SK_Guard` 内嵌的 `Wuxia_Clothing` ChaosCloth 被完全禁用；`RTG_Guard`/`IK_Guard` 不重定向 skirt/front 裙骨，关闭布料后外层裙只随 pelvis 刚性摆动，没有腿部碰撞避让 |
| 最小修复 | `performance.disable_cloth: false`（现有 C++ 已映射到 `bAllowClothActors=true; bDisableClothSimulation=false`；在 `RegisterComponent()` 前设置，自动走原包 `Wuxia_Clothing` + `PHYS_Guard` 腿胶囊 + ChaosCloth） |
| 真实资产证据 | `SK_Guard` LOD0 6 段/77,632 顶点/125,362 三角；Section0 `MI_Guard_Skirt` 11,218 顶点/18,966 三角绑定 `Wuxia_Clothing` GUID/LOD0 + 56,090 条（5×）cloth 映射；物理网格 2,352 顶点/4,400 三角/78 骨，MaxDistance 0..100（273 固定/2,079 动态）；`PHYS_Guard` 22 bodies/23 shapes 含 4 条大腿/小腿胶囊；静止位布料 min +1.90cm、Section0 min +0.98cm、0 个在腿胶囊内（详见 `Docs/OFFLINE_EVIDENCE.json`） |
| 为什么之前关闭 | 旧注释/文档把关闭 ChaosCloth 作为 4GB 显存低开销策略，未记录引擎崩溃/缺陷；开启仅新增主角一个 cloth 实例（原资产已随 `SK_Guard` 加载，无新增资产/RT，无自碰撞），实际帧时/显存需后续 PIE 实测；GuardPass01 守卫仍禁用 cloth |
| 不采用的假修复 | 不隐藏/裁剪长袍、不隐藏腿、不缩角色、不禁走跑、不规避角度；不改共享 Guard 资产/动画/灯光/反射类型/持久结构/静态状态 |

## 2. 交付文件（全部位于 `Stage/Animation/SkirtAudit/`）

| 文件 | 合并后位置 | 作用 |
|---|---|---|
| `Content/Data/threebody-hero-next.json` | 同路径覆盖 | `performance.disable_cloth=false` + `truth.cloth_fix_reason`（相对基线仅此两处差异） |
| `Tools/HeroNext/build_hero_next.py` | 同路径覆盖 | 默认 `disable_cloth=False`，重跑生成器不会覆盖回 true |
| `Tools/HeroNext/verify_hero_next.py` | 同路径覆盖 | 更新 cloth 断言 + 真实资产证据校验（SK_Guard/Wuxia_Clothing/PHYS_Guard/ChaosClothConfig） |
| `Tools/HeroNext/review_hero_next.py` | 同路径覆盖 | 实机验收检查 cloth 启用与 `UClothingSimulationInteractor`（num_cloths/dynamic/kinematic/sim_time）及 `HERO_BUILD cloth_disabled=0` |
| `Tools/SkirtAudit/uasset_cloth.py` | 新增 | 只读解析真实 Guard 资产（纯标准库） |
| `Tools/SkirtAudit/gait_probe.py` | 新增 | 连续步态穿透采样（官方 MCP + Slate 逐帧采样；CPU 蒙皮基线穿透 + 布料交互器遥测 + 可选真实布料粒子 ingest + 自测） |
| `Tools/SkirtAudit/install_skirtaudit.py` | 新增 | 增量安装器（dry-run/apply/with-docs/force/restore-backup，哈希备份、冲突拒绝、幂等） |
| `Tools/SkirtAudit/verify_skirtaudit.py` | 新增 | 主离线验证器（基线/最小 diff/证据/自测/补丁 git apply 回放/安装器沙箱） |
| `Docs/SKIRTAUDIT.md`（`--with-docs`） | `docs/UE5/SKIRTAUDIT.md` | 诊断、证据、风险、合并/回退、实机验收计划 |
| `Docs/CLOTH_DIAG_DRAFT.md` | 不安装 | 可选真实布料粒子诊断 C++ 草案 + 帧格式（未编译/未应用，与核心修复分离） |
| `Docs/OFFLINE_EVIDENCE.json` / `Docs/OFFLINE_REPORT.json` | 不安装 | 真实资产解析证据 / 最近离线验证报告 |
| `Baseline/` | 不安装 | 改前快照 + `baseline_hashes.json`（含控制文件与 Guard 资产哈希） |
| `Patches/01…05*.patch` | 不安装 | 4 个覆盖文件 + 1 个新增工具包的 unified diff（无 Source/资产改动） |
| `README.md` | 不安装 | 本文件 |

## 3. 合并与回退

```powershell
cd E:\Projects\ThreeBody

# 离线自检（只读工程；刷新 Stage\Animation\SkirtAudit\Docs\OFFLINE_REPORT.json）
python Stage\Animation\SkirtAudit\Tools\SkirtAudit\verify_skirtaudit.py

# 预演（不写文件）
python Stage\Animation\SkirtAudit\Tools\SkirtAudit\install_skirtaudit.py --dry-run

# 安装（备份到 Stage\Animation\SkirtAudit\Backups\<时间戳>\；可加 --with-docs）
python Stage\Animation\SkirtAudit\Tools\SkirtAudit\install_skirtaudit.py --apply

# 合并后离线复核
python Tools\SkirtAudit\verify_skirtaudit.py
python Tools\HeroNext\verify_hero_next.py
```
手动补丁：`git apply --check Stage\Animation\SkirtAudit\Patches\01…05*.patch` 全部通过后再逐个 `git apply`。
回退：`python Tools\SkirtAudit\install_skirtaudit.py --restore-backup Stage\Animation\SkirtAudit\Backups\<时间戳>`，或只把 `disable_cloth` 改回 `true` 并重进 PIE。

## 4. 合并后实机验收（由后续常驻编辑器会话执行；本阶段未做）

1. **无需编译 / Live Coding / 重启编辑器**；只需退出并重新进入常驻编辑器的 PIE（新 JSON 在 BeginPlay 构建时读取）。
2. 跑 `python Tools\HeroNext\review_hero_next.py --expected-pid <PID>`：确认 `HERO_BUILD ... cloth_disabled=0`、Body `allow_cloth_actors=True`、`disable_cloth_simulation=False`、交互器 `num_cloths=1` 且动态/运动学粒子约 2,079/273、`simulation_time_ms>0`；重点对比 `09_walk.png`、`10_jog_run.png` 与 `15_guard_preview_G.png`。
3. 跑连续步态采样：`python Tools\SkirtAudit\gait_probe.py --expected-pid <PID> --out-dir Saved\ResidentReview\skirtaudit_<stamp>`，查看 `gait_report_summary.json` 的 cloth 遥测、步态窗口/周期、蒙皮基线穿模（量化关闭布料时的问题）与帧时；真实模拟布粒子的定量穿透可选按 `Docs/CLOTH_DIAG_DRAFT.md` 另案导出（当前官方 Python 不暴露布粒子位置，采样工具同时支持该 ingest 格式）。
4. 退出 PIE 后 `python Tools\HeroNext\review_hero_next.py --cleanup-log` 确认 `HERO_RELEASE`、无错误、编辑器常驻；若性能/视觉异常，把 `disable_cloth` 改回 `true` 重进 PIE 即回退。

## 5. 离线自测状态与边界

- 已离线验证（全部 PASS，详见 `Docs/OFFLINE_REPORT.json`）：基线/控制哈希、配置最小 diff、生成器逐字节复现、C++ 控制文件 hash 不变与原生开关顺序、真实资产解析证据、更新后的 `verify_hero_next.py` stage 模式全量通过、`gait_probe.py --self-test`、5 个补丁 `git apply` 逐字节回放、安装器沙箱（dry-run/apply+docs/幂等/冲突拒绝/force+restore/回退）。
- **未执行（不得声称已通过）**：UE 编辑器操作、MCP 实机采样、PIE 截图肉眼验收、编译/Live Coding、GPU 布料变形视觉、4GB 显存与帧时实测。
- 已知边界：离线证据证明资产具备原生避让机制且静止位无穿模；动态布料效果/性能必须实机确认。旧 `docs/UE5/HERO_NEXT*.md` 未改动，仍记录旧状态。
