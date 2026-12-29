# HeroNext 离线崩溃修复记录（ThreeBody / UE 5.9 / 仅玩家外观）

- 日期：2026-12-22（本机时间约 05:19–05:30）
- 范围：**仅玩家外观（HeroNext / 行旅者外观）一项**；未改 HUD、冒险（Adventure）、Bo/周文王/门卫 `GuardPass01`、主线玩法、Config、`ThreeBody.uproject`、`Build.cs`、`/Game/Guard` 资产或系统引擎。
- 结论：**离线修复完成并已单独重新应用到主工程，真实离线 UBT/UAT 构建成功，离线回归检查全部通过**。严格遵守禁止事项：**未启动/操作任何 UE 编辑器或游戏进程、未使用 Live Coding、未进入 PIE、未启动独立窗口、未做 git 提交/清理、未修改系统或引擎、未付费/上传**。
- 实机边界：本轮没有可用 UE 进程，也没有做任何实机/Screenshot 验收；外观、材质调色、Groom/配件渲染、原生动作切换观感、ABP_Guard 重定向、PIE 清理与显存/帧时仍需后续人工授权的常驻编辑器验收，**不得视为已实机通过**。

---

## 1. 安全前提与过程状态

| 项目 | 本轮实测 |
|---|---|
| 起始/结束 UE 进程 | `UnrealEditor.exe` / `UnrealEditor-Cmd.exe` 数量 0；`tasklist` / `Get-Process` 只读核对；未结束或清理任何已有 UE 进程 |
| 构建期间进程 | 仅 UBT/UAT 及其 .NET/MSVC 子进程；结束后 `UnrealEditor`/`UnrealBuildTool`/`dotnet`/`MSBuild` 进程数 0 |
| 引擎 | `E:\DevTools\UE_5.9`（只读使用，未修改） |
| 隔离 SDK | `Stage/CSharp/DotNet`（.NET SDK 10.0.405），UBT/UAT 全程仅在当前 PowerShell 进程注入 `Stage/CSharp` 环境 |
| 构建目标 | `ThreeBodyEditor Win64 Development -MaxParallelActions=2`；UAT `BuildUserSolution ... -ExtraArguments=-m:2`（未传 `-ScriptDir`） |
| 禁止项 | 未启动编辑器/游戏、未 Live Coding、未 PIE、未独立窗口、未 git commit/clean、未改系统/引擎、未付费/上传 |

---

## 2. 精确备份、隔离演练与回退清单

证据根目录：`Saved/HeroNextFix/20261222_051902/`

### 2.1 备份内容（写入前完成）

- `backup_manifest.json`：本项精确备份与回退清单，记录：
  - 备份文件 **22 个**（含 sha256/字节数）：`Stage/Characters/HeroNext` 当前全部文件（16 个，含 Baseline/Patches/docs/Tools/README/Source/Content）、主工程基线 `Source/ThreeBody/ThreeBodyHeroAppearance.cpp`、以及现有构建产物（`Binaries/Win64/UnrealEditor-ThreeBody.dll`、`.modules`、`.uclasses`、`Binaries/Managed/net10.0/ThreeBodyGameplay.dll`、`UserCode.LoadOrder.json`）。
  - 预期修改的 Stage 文件列表、主工程覆盖/新增文件列表、本项新建且回退时需移除的文件/目录列表。
  - 不相关控制项哈希：`ThreeBodyCharacter.cpp/.h`、`ThreeBodyHeroAppearance.h`、`ThreeBodyGuardPass01.inl`、`ThreeBodyHUD.cpp/.h`、`ThreeBodyHUDLook.inl`、`ThreeBodyWorldDirector.*`、`ThreeBodyGameMode.*`、`ThreeBody.Build.cs`、`ThreeBody.uproject`、`Tools/verify_ue_static.py`、`Tools/OpenEditor.ps1`、`docs/UE5/HERO_NEXT_RESULT.md`、`Config/` 树、`Source/ThreeBody/Generated/` 树、`Content/Guard/` 树（253 文件）、`Stage/Gameplay/AdventureNext/` 树、`Stage/Interface/HUDNext/` 树。
- `backup/files/...`：逐字节备份副本，创建时逐项校验复制后哈希与原件一致。
- `installer_backup/20261222_052620/`：官方 `install_hero_next.py --apply --with-docs` 安装器自身备份（覆盖的基线 `ThreeBodyHeroAppearance.cpp` 原件 + `install_manifest.json`）。

### 2.2 隔离小样本回退演练（修改真实工程前）

脚本：`rehearse_backup_rollback.py`；结果：`rehearsal_result.json`（`ok=true`）。在 `rehearsal/` 独立小样本中分别演练并逐字节比较：

1. 官方安装器路径：`--apply --with-docs` 成功写入 9 个文件且与暂存一致；`--restore-backup` 恢复后所有初始文件哈希逐字节一致、无额外文件残留、无关标记文件（HUD/Adventure/HUDNext/Unrelated）未被触碰。
2. 本项精确清单路径：模拟修改全部预期 Stage/主工程文件并创建全部新文件后，运行 `restore_backup.py --root <rehearsal/root>`：恢复 22 个备份文件、移除 19 个新建文件/空目录、所有初始哈希逐字节一致、演练中额外添加的无关文件未被删除。

### 2.3 正式应用与回退方式

- 正式应用（已执行）：`python Stage/Characters/HeroNext/Tools/HeroNext/install_hero_next.py --apply --with-docs --backup-dir Saved/HeroNextFix/20261222_051902/installer_backup`，写入 9 个文件；`docs/UE5/HERO_NEXT_FIX.md` 随后作为本项记录单独写入（同样列入回退清单）。
- 本项精确回退命令（未执行，仅作失败/撤销用）：

```powershell
python Saved\HeroNextFix\20261222_051902\restore_backup.py
```

- 回退脚本行为：先校验 `backup/files` 每个文件哈希，再恢复 22 个备份文件并逐个校验目标哈希；只删除 `backup_manifest.json` 中列出的本项新建文件（`Source/ThreeBody/ThreeBodyHeroGuardPass.inl`、`Content/Data/threebody-hero-next.json`、`Tools/HeroNext/*`、`docs/UE5/HERO_NEXT.md`、`docs/UE5/HERO_NEXT_FIX.md`、`Stage/Characters/HeroNext/docs/UE5/HERO_NEXT_FIX.md` 及本项 pycache），并在确认为空时移除对应空目录；**不触碰 HUD、Adventure、Character/Header、GuardPass01、Config、uproject、Build.cs、`/Game/Guard` 或任何无关文件**。构建产物可按备份恢复，或回退源码后重新离线 UBT 重建。
- 回退后可再次运行 `python Tools\verify_ue_static.py` 与 `python Stage\Characters\HeroNext\Tools\HeroNext\verify_hero_next.py` 复核回退状态。

---

## 3. 根因、全面审计结论与安全方案

### 3.1 三个已知问题

1. **`CopyPoseLocal` 崩溃断言（`NamedValueArray.h:436`）**
   - 原实现：
     ```cpp
     FAnimationPoseData SrcData(const_cast<FCompactPose&>(Src.Pose), ...);
     FAnimationPoseData DstData(Dst.Pose, Dst.Curve, Dst.Attrs);
     FAnimationRuntime::BlendTwoPosesTogether(SrcData, SrcData, 0.5f, DstData);
     ```
   - 同一个 `SrcData` 同时作为 `BlendTwoPosesTogether` 两个输入，UE 5.9 `FBlendedCurve::Lerp` → `TNamedValueArray::Union` 检查 `&InValueArray0 != &InValueArray1` 断言退出。
   - **修复方式**：按“无法确信安全则改为复用 GuardPass01 原生单节点动画播放”的约束，**整条手工姿态链路已移除**（不再存在 `CopyPoseLocal`/`BlendTwoPosesTogether`/手工姿态构造、复制、混合或写回），不是仅把 `SrcData` 改成一个新变量。
2. **`FJsonObject::Values` 键类型（UE 5.9）**
   - 原代码 `Out.MaterialBases.Add(Pair.Key, P)` 中 `Pair.Key` 为 `UE::FSharedString`，不能直接匹配 `TMap<FString,FString>::Add`（Live Coding `C2665`）。
   - 已改为 `Out.MaterialBases.Add(FString(*Pair.Key), P)`（`FSharedString::operator*` 返回 `const TCHAR*`，显式构造 `FString`）。`ReadScalars`/`ReadVectors` 的 `FName(*Pair.Key)` 仍按 UE 5.9 头文件核对可用。
3. **`WriteSourcePose` 引用未声明 `bAirborne`（`C2065`）**
   - 原 `WriteSourcePose()` 中 `!bAirborne` 越出 `Update` 参数作用域；该函数及整条手工姿态写回路径已移除。现仅 `Update(... bool bAirborne ...)` 内使用该参数，离线 UBT 编译通过。

### 3.2 姿态别名 / 曲线初始化 / 索引 / 生命周期全面排查

- **姿态别名**：除 `CopyPoseLocal` 的同源双输入外，旧链路还存在 `EvalSeqLocal`/`BlendPosesLocal` 复用 `FPoseBuffer`、`FAnimationPoseData` 构造/输出可能与输入邻接、`FCompactPose`/`FBlendedCurve`/`FStackAttributeContainer` 使用 `FAnimStackAllocator`（`FMemMark` 管理内存）等高风险组合；`FAnimationRuntime::BlendTwoPosesTogether` 要求输入/输出及两个输入均不重叠。本轮已把 `FPoseBuffer`、`EvalSeqLocal`、`CopyPoseLocal`、`BlendPosesLocal`、`PoseToComponentSpace`、`WriteSourcePose`、`FMemMark` 以及相关动画头全部移除；运行时不再存在任何 `FAnimationPoseData` / `FCompactPose` / `FBlendedCurve` / `FStackAttributeContainer` / `BlendTwoPosesTogether` 调用。
- **曲线初始化**：核对 UE 5.9 `AnimCurveTypes.cpp` 发现 `FBlendedCurve::InitFrom(const FBoneContainer&)` 只调用 `SetFilter(&BoneContainer.GetCurveFilter())`，**不会清空已有 `Elements`**；`UAnimSequence::EvaluateCurveData_Lockless` 与 `EvaluateAttributes` 对传入 Curve/Attributes 也不会自动清空。旧链路在复用 `Sample` 缓冲时存在旧曲线/旧属性残留风险。由于整条手工采样/混合路径已删除，该风险不再存在于运行时；新路径由原生 `AnimSingleNode` 引擎求值管理自身曲线/属性。
- **索引**：核对旧 `FillRawToCompact`/`PoseToComponentSpace` 的 compact↔raw 映射后，其本身在“全骨骼、RAW 顺序”下可对应，但依赖手工容器规模与源骨架一致性；已随手工路径整体移除。保留的唯一静态参考骨辅助 `GetRefBoneComponentTransform` 仅用 `Ref.FindBoneIndex` + `RefPose` 长度 + `CS.IsValidIndex(Bone)` 保护，用于 Cowl/Scroll 初始挂点，不参与逐帧姿态。
- **生命周期**：
  - 异步加载仍为单次 `FStreamableManager::RequestAsyncLoad`，回调只捕获 `TWeakObjectPtr<UThreeBodyHeroAppearance>`；`Shutdown` 取消并释放 `FStreamableHandle`、清空 `GCObjects` 与 `Assets` 裸指针并置空组件/材质指针，`BeginDestroy` 调用 `Shutdown` 后删除 `Impl`。
  - 本轮修正：原生 Source 设为 `AlwaysTickPoseAndRefreshBones`，`ApplyVisibility` 在显示/隐藏时同步启停 Source tick（Source 始终隐藏），Body/Head/Groom 仍保持隐藏/飞行观景停 tick；`ResetState`/`ResetMotion` 清空 `CurrentAnimKey` 使下一次更新重新安全播放原生序列；`Shutdown` 增加清空 `PendingOwned`、`CurrentAnimKey`、`CurrentAnimRate`。
  - 所有 UObject 仍由实例 `FGCObject` + 既有 `App->OwnedVisuals`/`App->MaterialInstances` UPROPERTY 持有；无文件级静态缓存/全局清理句柄/旧指针跨 PIE。
  - 另修正：`GetRefBoneComponentTransform` 仅在装配期使用静态参考姿势，不与逐帧姿态/曲线容器共享内存。

### 3.3 安全方案选择（为什么回退到原生单节点）

1. 本轮禁止启动 UE/PIE/Live Coding，无法运行验证手工写 Source 组件空间姿态、ABP_Guard `RetargetPoseFromMesh` 读取、程序化 IK/叠加与清理的最终运行时行为；上一个失败已证明手工姿态链路存在首帧致命断言。
2. 按任务约束优先 UE 自带动画系统、禁止纯代码建模/姿态冒险：新实现 **逐段复用 `GuardPass01` 已实机验证的原生路径**：
   - `Source->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones`
   - `Source->SetAnimationMode(EAnimationMode::AnimationSingleNode)`
   - `Source->PlayAnimation(Seq, bLoop)` + `Source->SetPlayRate(Rate)`
   - `ABP_Guard` / `ParentSkeletalMeshComponent` 重定向，Head LeaderPose、双 Groom、材质/配件/表情逻辑保持不变。
3. 安全状态切换：`ApplyNativeAnimation` 仅在原生序列 key 变化时调用 `PlayAnimation`，key 不变时只更新 `SetPlayRate`；`Update` 按原速度带选择 `idle/walk/jog`，按空中状态机选择 `jump/fall/land`，Walk/Jog 播放率用配置 fallback 自然速度（170/450 cm/s）夹紧，不做运行时姿态采样标定。
4. 明确降级（安全优先）：蹲伏仅保留胶囊/状态/日志，不再程序化压低姿态；拾取/打击/鞠躬/蒙头仅保留只读 GameMode 状态触发的 `HERO_ACTION` 日志与计时（及表情增益），不再用手工姿态/腿 IK 模拟动作。后续如需蹲伏/动作观感，应优先引入/复用 UE 原生动画资产。

---

## 4. 修改文件与最终哈希

主工程安装文件与 `Stage/Characters/HeroNext` 对应文件逐字节一致（`state_check.json` `installedMatchesStage=true`）。关键最终 SHA-256：

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `Source/ThreeBody/ThreeBodyHeroAppearance.cpp`（=Stage 候选，未改） | 3,868 | `759dee788152f5f6ac97db2b10ff1cc43c7c2e794a266f1dc74c0903d8d8d122` |
| `Source/ThreeBody/ThreeBodyHeroGuardPass.inl`（=Stage） | 80,875 | `f7ce359aee835f0469956bd6eab614785289e7d973886aad1f7fa9f8bf60a237` |
| `Content/Data/threebody-hero-next.json`（=Stage） | 10,154 | `d8662c7d866ea4497e100e5bae3a959a210727b2cffdb04c8b85ddf0eb1d5d42` |
| `Tools/HeroNext/build_hero_next.py` | 14,341 | `f5808145bf2e71a3aad9d1ce26a90d4c911936a37f1d4c3648aa29a149a581c3` |
| `Tools/HeroNext/verify_hero_next.py` | 44,110 | `fd918feca99803ead1a67c945cb625862e19c13af812edf6a1be0650d617a24b` |
| `Tools/HeroNext/simulate_motion.py` | 7,653 | `b54915ce19c0241e0da5f819a8b0d56642c93a8f33f59a99f3b38e343717ebf6` |
| `Tools/HeroNext/review_hero_next.py` | 44,568 | `88f16b90b819127d056f3314765a21c06f25fba286199d1a305501eca176032c` |
| `Tools/HeroNext/install_hero_next.py`（未改） | 9,318 | `64ae19ca7fa2c2f0850c74abef96deb98b479e8ee93cdf628abe6f6ca9651406` |
| `docs/UE5/HERO_NEXT.md`（=Stage） | 28,512 | `942184b5196c26a47e976ba81e6650e4fc07d28a3c641077e665ed3d8b888ddc` |
| `Stage/Characters/HeroNext/Patches/HeroNext_new_files.patch` | 93,805 | `b9733ee45416fd30733e356e5d1a3eff20a5f0b4867946cdff0d8de239738da4` |
| `Stage/Characters/HeroNext/docs/OFFLINE_REPORT.json` | 1,023 | `013c4a371fcf21923b8c7affcc27d50c9e57de4415193fed737b0869c5a32805` |

说明：`ThreeBodyHeroAppearance.cpp.patch` 未变；`HeroNext_new_files.patch` 已按修正后的 JSON/inl 重新生成（真实 `git apply` 回放逐字节一致）。`docs/UE5/HERO_NEXT_FIX.md` 及 Stage 副本为本项新增记录，纳入回退清单。

**未改动（对照 `backup_manifest.json` 及 `state_check.json` 全部一致）**：`ThreeBodyCharacter.cpp/.h`、`ThreeBodyHeroAppearance.h`、`ThreeBodyGuardPass01.inl`、`ThreeBodyHUD.cpp/.h`、`ThreeBodyHUDLook.inl`、`ThreeBodyWorldDirector.*`、`ThreeBodyGameMode.*`、`ThreeBody.Build.cs`、`ThreeBody.uproject`、`Config/`（4 文件树哈希 `b29690e7…`）、`Source/ThreeBody/Generated/`（`efabc41f…`）、`Content/Guard/`（253 文件树哈希 `bf1436e0…`，按本项清单同一树哈希算法复核未变）、`Stage/Gameplay/AdventureNext/`（25 文件 `2030ef65…`）、`Stage/Interface/HUDNext/`（18 文件 `bfa5bec5…`）、`docs/UE5/HERO_NEXT_RESULT.md`、`Tools/OpenEditor.ps1`。

---

## 5. 离线校验与真实构建结果

| 验证 | 命令/环境 | 结果 |
|---|---|---|
| 隔离备份/回退演练 | `python Saved\HeroNextFix\20261222_051902\rehearse_backup_rollback.py` | `ok=true`：两条回退路径文件逐字节恢复、新建文件清理、无关文件未动 |
| 脚本语法 | `python -m py_compile Stage\Characters\HeroNext\Tools\HeroNext\*.py` | 全部通过（0 错误） |
| 原生状态模拟 | `python Stage\Characters\HeroNext\Tools\HeroNext\simulate_motion.py` | `MOTION_SIM: PASS`；`idle→jump→fall→land→idle`、播放率夹紧、动作计时通过 |
| Stage 离线综合校验 | `python Stage\Characters\HeroNext\Tools\HeroNext\verify_hero_next.py` | **252/252 PASS**（含崩溃路径回归、补丁真实 `git apply`、安装器沙箱、静态镜像） |
| 主工程安装后校验 | `python Tools\HeroNext\verify_hero_next.py`（安装后模式） | **252/252 PASS** |
| 既有静态校验 | `python Tools\verify_ue_static.py` | **通过 1034，失败 0，跳过 0** |
| 真实离线 UBT | `E:\DevTools\UE_5.9\Engine\Build\BatchFiles\Build.bat ThreeBodyEditor Win64 Development -Project=E:\Projects\ThreeBody\ThreeBody.uproject -WaitMutex -FromMsBuild -MaxParallelActions=2`；隔离 SDK `Stage/CSharp/DotNet` 10.0.405 | **退出码 0**（44.2 s）；`Result: Succeeded`；编译 `ThreeBodyHeroAppearance.cpp` 并链接 `UnrealEditor-ThreeBody.dll`；日志 `Saved/HeroNextFix/20261222_051902/ubt_build.log` |
| 真实离线 UAT 托管绑定 | `RunUAT.bat BuildUserSolution -ScriptsForProject=... -Project=... -OutputPath=...\Binaries\Managed\net10.0 -TargetConfiguration=Development -TargetType=Editor -TargetPlatform=Win64 -ExtraArguments=-m:2` | **退出码 0**（16.2 s）；`BUILD SUCCESSFUL`；发布 `ThreeBodyGameplay.dll`（22,016 B，`050ce8cfb132885ac6c7e4fee0cf4a9ecb625ce3bb6ee3667c6e78cc41a36bc7`）与 `UserCode.LoadOrder.json`（91 B，`2372a83a4286321dc8183486589d4d2e0a327eda420becd58b6ce18316c92676`）；日志 `Saved/HeroNextFix/20261222_051902/uat_build.log` |
| 构建产物 | `Binaries/Win64/UnrealEditor-ThreeBody.dll` | 2,972,672 B，`47b53428d8bad811656d8b11f4af66f251397d4e30b8437800602f9df2357600` |

UBT/UAT 均在隔离 SDK 环境变量（`DOTNET_ROOT`、`PATH` 前置、`UE_USE_SYSTEM_DOTNET=1`、`UE5Rules_DefineConstants=UE_5_8_OR_LATER`、`DOTNET_CLI_HOME`、`NUGET_PACKAGES`、关闭遥测/多级查找、`MSBUILDDISABLENODEREUSE=1`）下执行；未修改系统环境或引擎文件。

---

## 6. 新增离线回归检查（覆盖此次崩溃触发路径）

已在 `Stage/Characters/HeroNext/Tools/HeroNext/verify_hero_next.py` 与 `simulate_motion.py` 中加入并在 Stage/主工程安装态均执行：

1. **禁止手工姿态旧链路**：可执行代码中不得出现 `FAnimationPoseData`、`FCompactPose`、`FBlendedCurve`、`FStackAttributeContainer`、`GetAnimationPose`、`BlendTwoPosesTogether`、`CopyPoseLocal`、`EvalSeqLocal`、`BlendPosesLocal`、`PoseToComponentSpace`、`WriteSourcePose`、`FMemMark`、`SetComponentSpaceTransformsDoubleBuffering`、`GetEditableComponentSpaceTransforms`。
2. **禁止同源双输入**：对 `BlendTwoPosesTogether` 的增加正则检查，确保不存在同变量既是第一输入又作为第二输入（原 `CopyPoseLocal` 崩溃模式）；并要求 `ApplyProceduralOverlay`/`SolveLegIKCS`/`RotateSubtreeCS` 不存在（禁止纯代码姿态建模/腿 IK）。
3. **要求安全原生路径**：必须存在 `SetAnimationMode(EAnimationMode::AnimationSingleNode)`、`Source->PlayAnimation(Seq, bLoop)`、`Source->SetPlayRate(Rate)`、`AlwaysTickPoseAndRefreshBones`、`Source->SetComponentTickEnabled(bShown)`、`ApplyNativeAnimation`、`HERO_ANIM`、`HERO_CALIB ... mode=fallback_native`。
4. **两个已知编译问题回归**：要求 `Out.MaterialBases.Add(FString(*Pair.Key), P)`；要求 `WriteSourcePose` 不存在且 `bAirborne` 来自合法 `Update` 参数；六个动画 key 全部使用。
5. **状态/播放率模拟**：纯 Python 模拟验证 `idle→jump→fall→land→idle` 原生单节点 key 序列、Walk/Jog 播放率上下限夹紧、循环标志与动作计时；不再模拟已删除的腿 IK/程序化姿态。
6. 既有补丁/安装器/静态镜像/静态校验/UBT/UAT 全部重跑通过，见 §5。

---

## 7. 未执行项与后续授权建议

- **未做（禁止/无编辑器）**：启动/重开编辑器、Live Coding、PIE、实机截图、G 门卫预览回归、Bo/文王回归、4GB 显存实测、帧耗时、PIE 退出 `HERO_RELEASE` 实机日志验证。没有生成任何实机截图；所有实机观感/动作/清理项均保持“未实机验证”。
- **后续**：待用户另行授权恢复唯一常驻编辑器后，再按 `Stage/Characters/HeroNext/README.md` / `docs/UE5/HERO_NEXT.md` §5 流程做离线复核 → 编辑器/PIE 验收；如后续希望恢复蹲伏/拾取/互动专属观感，优先使用/引入 UE 原生动画资产，不要重新启用手工姿态混合/IK。

---

## 8. 证据索引

| 证据 | 路径 |
|---|---|
| 本项备份清单/控制项哈希/树哈希 | `Saved/HeroNextFix/20261222_051902/backup_manifest.json` |
| 本项精确备份文件（22 个） | `Saved/HeroNextFix/20261222_051902/backup/files/` |
| 隔离样本回退演练结果 | `Saved/HeroNextFix/20261222_051902/rehearsal_result.json` |
| 精确回退脚本 | `Saved/HeroNextFix/20261222_051902/restore_backup.py` |
| 安装器备份 | `Saved/HeroNextFix/20261222_051902/installer_backup/20261222_052620/` |
| 最终一致性/哈希核验 | `Saved/HeroNextFix/20261222_051902/state_check.json` |
| UBT 日志 | `Saved/HeroNextFix/20261222_051902/ubt_build.log` |
| UAT 日志 | `Saved/HeroNextFix/20261222_051902/uat_build.log` |
| Stage 离线报告（252/252） | `Stage/Characters/HeroNext/docs/OFFLINE_REPORT.json` |
| 修复后的暂存实现 | `Stage/Characters/HeroNext/Source/ThreeBody/ThreeBodyHeroGuardPass.inl` |
| 修复后的配置/工具 | `Stage/Characters/HeroNext/Content/Data/threebody-hero-next.json`、`Stage/Characters/HeroNext/Tools/HeroNext/` |
| 之前失败记录（保留未改） | `docs/UE5/HERO_NEXT_RESULT.md` |
