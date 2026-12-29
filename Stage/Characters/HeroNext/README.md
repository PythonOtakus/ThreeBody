# HeroNext · 行旅者（海人）成品外观替换（暂存待合并）

> 独占目录：`Stage/Characters/HeroNext/`。**本阶段没有改动现用 `Source/`、`Script/`、`Config/`、`Content/`、`Tools/`；未启动/操作 UE，未编译，未运行 PIE。**
> **2026-12-22 离线修复**：根据 `docs/UE5/HERO_NEXT_RESULT.md` 复现的首帧 `NamedValueArray.h:436` 断言，已按安全回退方案移除手工姿态采样/混合、组件空间写回、程序化姿态叠加与腿 IK，改为复用 `GuardPass01` 已实机验证的 UE 原生 `AnimationSingleNode + PlayAnimation` 路径（`AlwaysTickPoseAndRefreshBones` + `ABP_Guard` 重定向）；同时修复 UE 5.9 `FSharedString` 键转换与 `bAirborne` 编译问题，并新增覆盖此次崩溃触发路径的离线回归检查。详见 `docs/UE5/HERO_NEXT_FIX.md`。
> 目标：彻底替换玩家常见的旧几何行旅者外观，改用已安装 `/Game/Guard` 的 Chinese Ancient Guard 成品（`SK_Guard` + `SK_Guard_Head` + 双 Groom + `ABP_Guard` 重定向）作为**行旅者独立变体**；Bo 追随者、周文王、王宫门卫 `GuardPass01` 与主线逻辑保持原样。

## 1. 交付物（全部位于 `Stage/Characters/HeroNext/`）

| 文件 | 作用 | 安装位置（合并后） |
|---|---|---|
| `Source/ThreeBody/ThreeBodyHeroAppearance.cpp` | 替换旧程序化几何主角；只保留 `UThreeBodyHeroAppearance` 既有接口实现 | `Source/ThreeBody/ThreeBodyHeroAppearance.cpp`（覆盖基线） |
| `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` | **新增**非反射运行时实现（配置、异步加载、材质变体、原生单节点动作切换、配件、清理；无手工姿态混合/IK） | `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` |
| `Content/Data/threebody-hero-next.json` | 确定性数据配置（资产路径、真实 MI 父级、调色、动作/性能参数） | `Content/Data/threebody-hero-next.json` |
| `Baseline/Source/ThreeBody/ThreeBodyHeroAppearance.cpp` / `ThreeBodyCharacter.cpp` / `ThreeBodyHeroAppearance.h` | 改前快照，供三路合并/回滚/哈希校验 | 不安装 |
| `Patches/ThreeBodyHeroAppearance.cpp.patch` | 基于改前内容的标准 unified diff（仅覆盖该 cpp） | 手动 `git apply` 或安装器二选一 |
| `Patches/HeroNext_new_files.patch` | 新增 inl 与 JSON 的 unified diff（`/dev/null` 新文件） | 手动 `git apply` 或安装器二选一 |
| `Tools/HeroNext/build_hero_next.py` | 离线生成/校验 `threebody-hero-next.json` | `Tools/HeroNext/` |
| `Tools/HeroNext/verify_hero_next.py` | 离线综合校验（基线/资产/静态安全/补丁/安装器/动作模拟/工具语法） | `Tools/HeroNext/` |
| `Tools/HeroNext/simulate_motion.py` | 离线原生单节点状态/权重/播放率/切换模拟 | `Tools/HeroNext/` |
| `Tools/HeroNext/install_hero_next.py` | 可预演、带时间戳备份与回滚的增量安装器 | `Tools/HeroNext/` |
| `Tools/HeroNext/review_hero_next.py` | **实机 MCP 验收工具**（只在已运行的嵌入 PIE 中自动检查+截图） | `Tools/HeroNext/` |
| `docs/UE5/HERO_NEXT.md` | 详细设计、合并/验收/限制说明 | 可选 `--with-docs` 安装 |
| `docs/OFFLINE_REPORT.json` | 最后一次离线校验报告（哈希、通过数） | 不安装 |

**修改边界**：仅替换 `ThreeBodyHeroAppearance.cpp`，新增专用 `ThreeBodyHeroGuardPass.inl` 与数据配置；`ThreeBodyCharacter.cpp` **零改动**（既有 `Update(DeltaSeconds, TimeSeconds, bCrouched, bAirborne, VerticalVelocity, bCarryingScroll, bHeadCovered)`、`SetShown`、`SetHeadCovered`、`SetCarryingScroll`、`ResetMotion` 调用点已足够，无需修改头文件/调用点）。未改 `ThreeBodyHeroAppearance.h`、`ThreeBodyCharacter.h`、`ThreeBodyGuardPass01.inl`、`ThreeBodyWorldDirector.cpp`、任何 `/Game/Guard` 或既有 `/Game/Chaoge` 资产。

## 2. 适用条件（合并前请确认）

1. 工程为 `E:\Projects\ThreeBody`，`/Game/Guard` 的 Chinese Ancient Guard 资产完整（本包配置引用 22 个对象：`SK_Guard`、`SK_Guard_Head`、`SK_Guard_Head` 的 Groom1/2 与绑定、`ABP_Guard`、`MF_Unarmed_Walk_Fwd`/`MF_Unarmed_Jog_Fwd`/`MM_Idle`/`MM_Jump`/`MM_Fall_Loop`/`MM_Land`、7 个真实 `MI_Guard_*` 等）。
2. 合并时 `Source/ThreeBody/ThreeBodyHeroAppearance.cpp` 仍与 `Baseline/` 哈希一致（`00f7ff4c17bf8b32...`）；若其他会话已经改动，请用 `verify_hero_next.py` 检查并人工合并，不要直接覆盖。
3. 同一常驻 UE 5.9 编辑器可直接 Live Coding：无新 `UCLASS/USTRUCT/UENUM/UPROPERTY/UFUNCTION`、无头文件布局变更、无 `Build.cs`/`.uproject` 改动、无新资产、无全局静态析构对象/跨 PIE 旧指针。
4. 首次在编辑器加载 `/Game/Guard` 仍可能触发较久的 DDC/贴图派生构建（Guard Pass01 实测首次约 34 s、DDC 热后 <1 s）；本实现使用 `FStreamableManager` 异步加载并在就绪前保持角色不显示旧几何体。

## 3. 安全合并方式（二选一）

### A. 增量安装器（推荐，含预演/备份/回滚）

```powershell
cd E:\Projects\ThreeBody

# 1) 离线校验（不改工程）
python Stage\Characters\HeroNext\Tools\HeroNext\verify_hero_next.py

# 2) 预演（不写任何文件）
python Stage\Characters\HeroNext\Tools\HeroNext\install_hero_next.py --dry-run

# 3) 正式应用（仅写源文件/配置/工具/可选文档；写入前备份到 Stage/Characters/HeroNext/Backup/<时间戳>/）
python Stage\Characters\HeroNext\Tools\HeroNext\install_hero_next.py --apply
#    如希望把本说明同时放入工程 docs/UE5/：
python Stage\Characters\HeroNext\Tools\HeroNext\install_hero_next.py --apply --with-docs

# 4) 回滚（恢复基线并移除本次新增文件）
python Stage\Characters\HeroNext\Tools\HeroNext\install_hero_next.py --restore-backup Stage\Characters\HeroNext\Backup\<时间戳>
```

安装器会拒绝覆盖与基线/暂存不一致的文件（除非显式 `--force`，仍会先备份）；不修改 `ThreeBodyCharacter.cpp`、`Config/`、`.uproject`、`Tools/OpenEditor.ps1`、`GuardPass01` 或任何 `Content/Guard` 资产，不调用 git/UE。

### B. 手动补丁（标准 unified diff）

```powershell
git apply --check Stage\Characters\HeroNext\Patches\ThreeBodyHeroAppearance.cpp.patch
git apply       Stage\Characters\HeroNext\Patches\ThreeBodyHeroAppearance.cpp.patch
git apply --check Stage\Characters\HeroNext\Patches\HeroNext_new_files.patch
git apply       Stage\Characters\HeroNext\Patches\HeroNext_new_files.patch
# 然后复制 Tools/HeroNext 与（可选）docs/UE5/HERO_NEXT.md
```

### 合并后的验证顺序（由后续调度会话执行；本阶段未执行）

```powershell
# 1) 本包离线复核（安装后从工程 Tools/HeroNext 运行；需保留 Stage/Characters/HeroNext/{Baseline,Patches,Tools}）
python Tools\HeroNext\verify_hero_next.py
python Tools\verify_ue_static.py

# 2) 只读确认常驻编辑器 PID / PIE
python Tools\ResidentReview\status.py --expected-pid <PID>
python Tools\ResidentReview\stop_pie.py --expected-pid <PID>

# 3) 仅在非 PIE 时 Live Coding 编译；再进入嵌入 Selected Viewport PIE
python Tools\ResidentReview\livecoding_compile.py --expected-pid <PID> --timeout 2400
python Tools\ResidentReview\start_pie.py --expected-pid <PID>

# 4) 实机自动验收 + 截图（front/back near/far、站立/蹲伏/跳落/走跑/拾取/互动/G 视角）
python Tools\HeroNext\review_hero_next.py --expected-pid <PID>

# 5) 退出 PIE 后检查清理日志，并保留编辑器常驻
python Tools\ResidentReview\stop_pie.py --expected-pid <PID>
python Tools\HeroNext\review_hero_next.py --cleanup-log
```

## 4. 设计摘要

- **成品外观**：`SK_Guard`（身体）+ `SK_Guard_Head`（LeaderPose 跟随身体）+ `GRM_Guard1/2`（绑定到头部、关闭模拟与投影）+ `ABP_Guard`（`ParentSkeletalMeshComponent` 原地重定向）。
- **独立行旅者变体（区别于门卫）**：`MI_Guard_Clo/Misc/Pants/Skirt` 作为 MID 父级，保留原 `N/ARM` 贴图，仅用运行时 `RenderTarget` 对 `B`（BaseColor）做青/赭/暖皮/冷裤调色；头部与眉眼/发丝使用真实 MI 参数调色（`MI_Guard_Head`、`MI_Guard_Face_Eyelashes`、`MI_Guard_Hair`）；**隐藏 `MI_Guard_Weapon` 材质槽**（海人不配青铜剑）；另附低面数兜帽/皮卷小配件承接 `bHeadCovered` / `bCarryingScroll` 状态。不改共享 MI/Material，因此门卫外观保持原样。
- **动作**：不加载 `ABP_Unarmed`/ControlRig/BP_Guard。复用 `GuardPass01` 已实机验证的原生单节点播放路径：隐藏 `SKM_Quinn_Simple`（失败回退 `SKM_Manny_Simple`）设为 `AlwaysTickPoseAndRefreshBones`，用 UE 原生 `SetAnimationMode(AnimationSingleNode)` + `PlayAnimation` 播放 `MM_Idle` / `MF_Unarmed_Walk_Fwd` / `MF_Unarmed_Jog_Fwd` / `MM_Jump` / `MM_Fall_Loop` / `MM_Land`，由 `ABP_Guard` 经 `ParentSkeletalMeshComponent` 重定向到守卫骨架。按速度带与空中/落地状态安全切换原生序列并按配置自然速度夹紧播放率；**不做**手工 `FCompactPose` 采样/混合、`BlendTwoPosesTogether`、组件空间写回、程序化蹲伏/拾取/互动叠加或腿 IK。蹲伏保留胶囊/状态日志；拾取/打击/鞠躬/蒙头动作保留只读状态触发日志与计时，不再注入代码姿态。
- **G 视角切换**：不改 `ThreeBodyGuardPass01`；共享同一 `/Game/Guard` 资产内存（不重复占用显存/贴图），G 预览/退出仍恢复玩家视点，测试工具会自动验证 G 进入与退出后主角仍正常可见与更新。
- **性能/低配**：单次 `RequestAsyncLoad`（21 个运行时对象，约 63.9 MB / 60.9 MiB 序列化占位；fallback 网格仅在主源不可用时同步回退）；4 GB 显存约束下复用共享贴图，不批量加载整包/示例关卡；每帧仅 1~4 次 89 骨采样 + 轻微姿态数学；关闭布料与 Groom 模拟/投影、强制 LOD 按实际可用档钳制（当前资产仅 1 级 LOD，如实日志记录）；着色 RT 静态约 17.5 MiB。
- **清理**：无全局静态表/句柄；所有 `UObject` 由实例内 `FGCObject` 持有，异步回调仅捕获 `TWeakObjectPtr`；`BeginDestroy` 取消句柄、清空引用并输出 `ThreeBodyHeroNext: HERO_RELEASE`；组件挂在玩家 Actor 下随世界销毁。

## 5. 自测状态（重要）

- **已离线自测**：配置可复现、22 个资产/对象存在与预算、真实 MI 参数名/骨架/槽位/Morph/Groom 绑定/动画资产元数据、静态安全约束（无反射、无头文件改动、无全局静态析构/缓存、异步+弱回调、清理、Guard 日志键隔离、隐藏武器槽、真实 MI→MID→RT 调色）、补丁精确回放（**真实 `git apply` 在临时仓库逐字节还原候选文件且不动 Character.cpp**）、安装器预演/应用/幂等/备份回滚/冲突拒绝（隔离沙箱）、**崩溃触发路径离线回归**（禁止手工姿态/混合/同源双输入/组件空间写回，要求原生单节点 `PlayAnimation` 路径）、原生状态/播放率模拟、安装后模式端到端沙箱、实机脚本语法。最终离线校验见 `Stage/Characters/HeroNext/docs/OFFLINE_REPORT.json`；本项修复的备份/回退演练、真实离线 UBT/UAT 构建记录见 `docs/UE5/HERO_NEXT_FIX.md`。
- **未执行（须由调度会话在 UE 中实测）**：PIE 中的成品外观/材质/调色画质、Groom/配件渲染、原生动作切换观感与滑步、蹲伏/动作状态（已按安全回退降级为原生序列+状态日志）、G 预览/门卫回归、实机截图与帧时。本项修复本轮严格未启动任何 UE 编辑器/游戏、Live Coding 或 PIE。

详细风险与调参说明见 `docs/UE5/HERO_NEXT.md`。
