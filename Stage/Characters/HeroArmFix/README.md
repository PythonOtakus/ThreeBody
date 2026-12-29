# Stage/Characters/HeroArmFix · 主角缺臂与过暗修复（数据修复，待合并）

> 独占目录：`Stage/Characters/HeroArmFix/`。**本阶段没有改动现用 `Source/`、`Script/`、`Config/`、`Content/`、`Tools/`、`Stage/Characters/HeroNext/` 或 `.uproject`；未启动/操作 UE、未 Live Coding、未 PIE、未编译、未上传/付费、未 git 清理/提交。**
> 修复性质：**纯数据（JSON）+ 同步工具更新**；`Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 与改前逐字节一致，不改动画/姿态/骨骼/反射类型；合并后**无需编译或 Live Coding**，退出并重进 PIE 即生效。
> 本阶段所有验证均为**离线**（静态/数据/资产解析/补丁回放/安装器沙箱/隔离 installed 模式沙箱）；**尚未在 UE 中实测**，合并后须按下方步骤由调度会话在常驻编辑器中验收。

详细诊断、证据、合并/回退与实机验收步骤见 [`Docs/HERO_ARMFIX.md`](Docs/HERO_ARMFIX.md)（`--with-docs` 会安装到 `docs/UE5/HERO_ARMFIX.md`）。

---

## 1. 问题与结论（TL;DR）

| 现象（已实看截图） | 根因 | 修复（最小） |
|---|---|---|
| 袖口到手之间透明缺失（前臂整段消失、手还在；`02_idle_front_near.png` / `05_idle_threequarter.png` / 受光补拍） | 旧配置 `hidden_body_slots` 隐藏 `Guard_Weapon`；`SK_Guard` 槽 4 = `MI_Guard_Weapon`（槽名 `M_weapon10`，`LODMaterialMap=[]`）同时覆盖武器与前臂护臂；`ShowMaterialSection(4,..,false)` 按材质索引把前臂护臂一起隐藏 | 清空 `hidden_body_slots`（同时清空 Body/Head/Hair 的 MID 覆盖，回归成品材质槽，与 GuardPass01 一致） |
| 脸背光漆黑、阳光下鲜红；整体过暗/脸部异常 | 头部 MID 覆盖 `MI_Guard_Head` 的 `Basecolor Global Saturation Post-Bake = 0.95`；`MF_skin_globalAdjustmentsPostBake` 中该参数默认值 **0.0**（偏移量），+0.95 导致肤色极端过饱和发红（阴影里又几乎全黑） | 清空 `head_slots`，头部 6 槽保留真实 `MI_Guard_Head` / `MI_Guard_Face_Eyelashes` 等（同卫士） |
| 头发发黄（`05` 逆光发丝发黄、受光图偏黄棕） | Groom MID 的 `Color=(0.05,0.036,0.027)` 比成品 `MI_Guard_Hair` 的 `(0.012286,0.006995,0.004025)` 亮 4.07×/5.15×/6.71×，`RoughnessN 0.38→0.541`；睫毛 MID `HairMelanin 0.9→0.3` | `hair_groom.base=""`，关闭发丝 MID；`head_slots` 清空恢复睫毛成品 MI |
| 是否骨骼/动画问题？ | 不是：英雄与 GuardPass01 共用 `SK_Guard`(152 骨)+`SK_Guard_Head`(152 骨/51 Morph)+`ABP_Guard`+`SKM_Quinn_Simple`(89 骨)；旧 PIE 自然站姿/骨骼动画/头身对齐检查全部通过 | 不触碰任何动画/姿态/骨骼代码（`ThreeBodyHeroGuardPass.inl` hash 不变） |

额外收益：Body 4 张 1024² RT 与 Body/Head/Hair 全部 MID 移除，运行时 RT 内存 **17.5 MiB → 1.5 MiB**（节省 16 MiB，仅兜帽/皮卷配件保留 3 张小 RT）；异步加载对象列表不变（仍 22 个 `/Game/Guard` 引用，无新增批量加载）。

---

## 2. 交付文件（全部位于 `Stage/Characters/HeroArmFix/`）

| 文件 | 合并后位置 | 作用 |
|---|---|---|
| `Content/Data/threebody-hero-next.json` | 同路径（覆盖） | 修复后配置：`appearance.materials` 为 finished Guard 材质默认模式（`body_slots/hidden_body_slots/head_slots` 为空、`hair_groom.base=""`，其余与基线一致） |
| `Tools/HeroNext/build_hero_next.py` | 同路径（覆盖） | 同步的确定性配置生成器（再次运行不会回退修复） |
| `Tools/HeroNext/verify_hero_next.py` | 同路径（覆盖） | 更新材质契约后的离线综合校验（保留静态安全/崩溃姿态回归/模拟/旧补丁安装器自检） |
| `Tools/HeroNext/review_hero_next.py` | 同路径（覆盖） | 实机 MCP 验收：改为检查成品材质/无隐藏分区/无 MID；新增两张受光正面截图 `05b_idle_front_near_lit.png`、`05c_idle_threequarter_lit.png` |
| `Tools/HeroArmFix/uasset_evidence.py` | 新增 | 只读 `.uasset` 证据提取器（可独立复现材质槽顺序、`LODMaterialMap`、MI 参数、材质函数默认值） |
| `Tools/HeroArmFix/install_hero_armfix.py` | 新增 | 增量安装器：`--dry-run` / `--apply [--with-docs] [--force]` / `--restore-backup`；冲突拒绝、哈希备份、幂等 |
| `Tools/HeroArmFix/verify_hero_armfix.py` | 新增 | 本项主离线验证器（stage/installed 双模式；基线/最小 diff/资产证据/旧日志证据/补丁回放/安装器沙箱/旧工具兼容） |
| `Docs/HERO_ARMFIX.md`（`--with-docs`） | `docs/UE5/HERO_ARMFIX.md` | 诊断、证据、合并/回退、实机验收与取舍说明 |
| `Docs/OFFLINE_REPORT.json` | 不安装 | 最近一次离线验证完整报告（通过数、哈希、资产/评审证据） |
| `Baseline/` | 不安装 | 9 个改前/控制文件快照 + `baseline_hashes.json`（含关键 Guard 资产哈希） |
| `Patches/01…05*.patch` | 不安装 | 基于改前内容的 unified diff（4 个修改文件 + 1 个新增工具包；**不改任何 Source 文件**） |
| `README.md` | 不安装 | 本文件 |

**明确不改动**：`Source/*`、`Script/*`、`Config/*`、`Content/Guard/*` 及其他 `Content` 资产、`Tools/verify_ue_static.py`、`Tools/HeroNext/{simulate_motion,install_hero_next}.py`、`Tools/ResidentReview/*`、`Stage/Characters/HeroNext/*`、`ThreeBody.uproject`、`ThreeBody.Build.cs`、`docs/UE5/HERO_NEXT*.md`。

---

## 3. 适用条件（合并前确认）

1. 工程根目录 `E:\Projects\ThreeBody`；`/Game/Guard` 中关键资产（`SK_Guard`、`SK_Guard_Head`、`MI_Guard_Head/Hair/Face_Eyelashes/Skirt/Pants/Clo/Misc`、`M_skin_Base`、`MF_skin_globalAdjustmentsPostBake`）与 `Baseline/baseline_hashes.json` 的 `controls` 哈希一致。
2. 4 个目标文件当前为改前基线哈希（`Baseline/baseline_hashes.json.files`）或已是本包候选；若其他会话改过其中任意文件，安装器以退出码 3 拒绝（可人工核对后 `--force`，仍会先备份）。
3. `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 当前哈希等于基线 `f7ce359aee835f04…`（本包不修改；若被其他会话改动，请先人工核对再合并）。
4. 运行时只需 Python 3.10+ 运行离线工具；合并/回退不需要 UE、Live Coding、编译或 git 写操作（手动补丁路线才用 `git apply`）。

---

## 4. 合并与回退（在 `E:\Projects\ThreeBody` 下执行）

### A. 增量安装器（推荐）

```powershell
cd E:\Projects\ThreeBody

# 1) 离线自检（只读；会刷新 Stage\Characters\HeroArmFix\Docs\OFFLINE_REPORT.json）
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\verify_hero_armfix.py

# 2) 预演（不写任何文件、不建备份目录）
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --dry-run

# 3) 正式安装（默认备份到 Stage\Characters\HeroArmFix\Backups\<时间戳>\；可加 --backup-dir）
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --apply
#    可选：同时安装说明到 docs\UE5\HERO_ARMFIX.md
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --apply --with-docs

# 4) 合并后离线复核（installed 模式）
python Tools\HeroArmFix\verify_hero_armfix.py
python Tools\HeroNext\verify_hero_next.py
```

安装器只写 4 个覆盖文件 + 3 个新增工具文件（+可选 docs 1 个）；已安装目标重复执行输出 `already installed`；安装末尾打印 `restoreCommand` 与 manifest 路径。

### B. 手动补丁（unified diff）

```powershell
cd E:\Projects\ThreeBody
git apply --check Stage\Characters\HeroArmFix\Patches\01_threebody-hero-next.json.patch
git apply --check Stage\Characters\HeroArmFix\Patches\02_build_hero_next.py.patch
git apply --check Stage\Characters\HeroArmFix\Patches\03_verify_hero_next.py.patch
git apply --check Stage\Characters\HeroArmFix\Patches\04_review_hero_next.py.patch
git apply --check Stage\Characters\HeroArmFix\Patches\05_hero_armfix_tools.patch
# 确认 --check 全通过后再逐个 git apply（不要带 --reject/--3way 强推）
```

### 回退

```powershell
# 安装器自动回退（恢复被覆盖文件逐字节、删除新增工具与空目录、不动无关文件）
python Tools\HeroArmFix\install_hero_armfix.py --restore-backup Stage\Characters\HeroArmFix\Backups\<时间戳>
# 若当前尚未安装 Tools/HeroArmFix，也可用 stage 内安装器：
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --restore-backup Stage\Characters\HeroArmFix\Backups\<时间戳>
```

手动回退：`git apply -R` 逆序撤销补丁，或用 `Baseline/` 对应文件覆盖回原位并删除 `Tools/HeroArmFix/`（及可选 `docs/UE5/HERO_ARMFIX.md`），再核对 `Baseline/baseline_hashes.json`。运行时只需恢复 `Content/Data/threebody-hero-next.json` 并重进 PIE 即回到旧材质配置。

---

## 5. 合并后实机验收（由调度会话执行；本阶段未做）

1. 安装后先跑离线复核（上节第 4 步），两份校验均应为 PASS；`baseline_hashes.json` 中控制文件（Source/Config/Guard 资产）未变。
2. **无需 Live Coding / 编译**（C++/头文件/构建配置零改动）。若常驻编辑器仍有旧 PIE：仅退出并重新进入 PIE（`Tools/ResidentReview/stop_pie.py` → `start_pie.py`），不要重启/结束编辑器进程；新 JSON 在玩家 `BeginPlay` 构建时读取。
3. PIE 内执行：
   ```powershell
   python Tools\HeroNext\review_hero_next.py --expected-pid <PID>
   ```
   核对要点：
   - `Body` 6 槽均为 `/Game/Guard/Materials/MI_Guard_*` / `M_Transparent`（无 `MID_`），`is_material_section_shown` 6 槽均 `True`（槽 4 未隐藏，前臂护臂恢复）；
   - `Head` 6 槽均为成品 `MI_Guard_*` / `MI_eye_*`（无 `MID_`）；`Groom0/1` 为 `MI_Guard_Hair`（无 `MID_`）；
   - 日志无 `HERO_HIDDEN_SLOT`、`HERO_MAT target=Body/Head/Hair`；仍保留 `HERO_LOAD_DONE/ready=1/HERO_BUILD/HERO_ANIM/HERO_STATE/...`；兜帽/皮卷仍可有 `HERO_TINT label=Cowl/Scroll*`；
   - 查看截图：`02/05`（原机位）+ 新增 `05b_idle_front_near_lit.png` / `05c_idle_threequarter_lit.png`（主角面向太阳的受光正面）：袖口到手掌应连续（前臂护臂），受光图脸为正常肤色、头发深棕；`15_guard_preview_G.png` 卫士应无回归。
4. 退出 PIE 后执行 `python Tools\HeroNext\review_hero_next.py --cleanup-log` 核对 `HERO_RELEASE` 且无错误，确认编辑器仍常驻。

> 若原始逆光机位 `02/05` 仍觉偏暗：该角度太阳在角色背后，属场景光照/机位；本修复已消除红黑肤、黄发、过暗衣料覆盖，受光效果以 `05b/05c` 为准；进一步提亮逆光观感需单独灯光/展示机位任务，不在本次数据修复范围。

---

## 6. 离线自测状态与边界

- **已离线验证（全部 PASS）**：
  - `Tools/HeroArmFix/verify_hero_armfix.py`（stage）：基线/控制哈希、最小配置 diff、生成器逐字节复现、模拟材质装配 `0` 覆盖/`0` 隐藏、RT 内存 17.5→1.5 MiB、C++ 控制文件哈希不变、崩溃姿态 token 全缺失、原生 `AnimationSingleNode` 路径保留、uasset 资产证据（槽顺序/空 `LODMaterialMap`/MI 参数/材质函数默认值）、旧 PIE/Guard 摘要与日志证据、5 个补丁临时 git 仓库逐字节回放、安装器沙箱（dry-run/apply/幂等/冲突拒绝/`--force` 备份恢复/`--with-docs` 安装回退）、更新后的 `verify_hero_next.py` 全量通过。
  - 隔离 **installed 模式** 沙箱工程（临时目录 + 只读联接 `Content/Guard`、`Saved/ResidentReview`）：安装 → `Tools/HeroArmFix/verify_hero_armfix.py`（installed）→ `Tools/HeroNext/verify_hero_next.py`（installed，含旧 Stage/Characters/HeroNext 补丁/安装器兼容检查）→ 安装器回退逐字节恢复；全部通过。
  - 最近一次报告见 `Docs/OFFLINE_REPORT.json`。
- **未执行（不得声称已通过）**：UE 编辑器操作/Live Coding/PIE/实机截图、UBT/UAT 编译（无源码改动）、4GB 显存与帧时实测、G 视角/清理日志实机回归。

---

## 7. 关键取舍与已知未覆盖项

1. **剑会随护臂一起保留**：槽 4（`MI_Guard_Weapon` / `M_weapon10`）同时承载武器与前臂护臂，`LODMaterialMap=[]` 且引擎只支持按材质索引隐藏；不改 `/Game/Guard` 资产/不新增资产就无法只隐藏剑。本修复优先恢复完整前臂，主角外观与已验证卫士一致。若必须隐藏剑，需要美术在 `SK_Guard` 拆分剑/护臂分段或提供独立槽位（超出本阶段范围）。
2. **行旅者专属衣料配色暂时回归成品默认**：旧 RT 调色压暗衣料且多占 16 MiB；如后续要差异化配色，应使用真实存在的 MI/材质参数并先在 PIE 验证语义与默认值，不要再使用 `Saturation=0.95` 或提亮 Hair Color 这类覆盖。
3. **兜帽/皮卷配件未动**：旧截图 `13_head_cover.png` 曾几乎全黑（疑似兜帽壳体/机位遮挡，仅 `bHeadCovered` 状态触发），属既有配件表现问题，不在“缺臂/过暗”范围，建议另案处理。
4. **旧评审摘要 6 个 FAIL** 多为旧评审脚本只读日志切片导致日志行缺失，不代表动作逻辑异常；更新后的 `review_hero_next.py` 直接检查组件材质与分区可见性。
