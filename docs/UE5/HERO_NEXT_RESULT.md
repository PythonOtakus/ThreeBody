# HeroNext 接入结果（ThreeBody / UE 5.9 / PID 11292）

> 最终结果：**未通过，已按精确备份回退本项**。
> 原因：Live Coding 编译在安全修正两处源码错误后成功，但进入同一编辑器 Selected Viewport PIE 时，暂存实现 `ThreeBodyHeroGuardPass.inl` 在 `CopyPoseLocal` 中将同一姿态对象同时作为 `FAnimationRuntime::BlendTwoPosesTogether` 的两个输入，触发引擎断言 `NamedValueArray.h:436`，导致常驻编辑器 PID 11292 崩溃退出。
> 按约束**未自动重开/重启 UE**；当前没有 `UnrealEditor` 进程常驻，需人工决定何时通过 `Tools/OpenEditor.ps1` 重新打开编辑器。
> 未获得任何 PIE 截图；所有实机外观/动作验收项均**未完成**。

---

## 1. 安全前提与预检（安装前）

| 项目 | 实测结果 | 证据 |
|---|---|---|
| 常驻编辑器 | `UnrealEditor` PID **11292**，Responding=True | `Saved/HeroNextIntegration/20261222_050433/manifest.json` |
| MCP 握手 | `unreal-mcp` 5.9.0，实例 PID 11292，项目 `E:/Projects/ThreeBody/` | `status.py --expected-pid 11292` |
| PIE | `pie_running=False`，仅 Editor 世界 `/Engine/Maps/Entry` | 同上 |
| 未保存工作 | `get_dirty_content_packages()=[]`、`get_dirty_map_packages()=[]` | MCP `execute_python` 只读查询 |
| Live Coding | `IsLiveCodingReady=true` | MCP 只读查询 |
| 目标基线 | `Source/ThreeBody/ThreeBodyHeroAppearance.cpp` SHA-256 `00f7ff4c17bf8b3290b90415a6da66c0988ac6d13542aa92b5a138f5395039dd`（85,989 B），与 Stage 基线一致 | `manifest.json` |
| 目标新增路径 | `ThreeBodyHeroGuardPass.inl`、`threebody-hero-next.json`、`Tools/HeroNext`、`docs/UE5/HERO_NEXT.md` 安装前均不存在 | 同上 |
| 控制文件 | `ThreeBodyCharacter.cpp/.h`、`ThreeBodyHeroAppearance.h`、`GuardPass01.inl`、`Build.cs`、`.uproject`、`Config/*.ini`、`Tools/verify_ue_static.py` 哈希已记录 | `manifest.json` -> `control_files_sha256` |
| `/Game/Guard` | 253 个文件，树哈希 `91ff7499dc139f49875925b4de04b21631d3332dec33c617faa684f21cce7a4b` | 同上 |
| 静态基线 | `python Tools\verify_ue_static.py`：通过 1033，失败 0 | 命令输出 |
| Stage 离线校验 | 安装前 `verify_hero_next.py`：234/234 PASS | 命令输出 |

---

## 2. 备份、新增文件与精确回退方式

证据根目录：`Saved/HeroNextIntegration/20261222_050433/`

- 逐相对路径备份：`backup/files/Source/ThreeBody/ThreeBodyHeroAppearance.cpp`（原哈希 `00f7ff4c…`，85,989 B）。
- 清单与精确回退命令：`Saved/HeroNextIntegration/20261222_050433/manifest.json`。
- 安装前不存在、安装时新增的文件：
  - `Source/ThreeBody/ThreeBodyHeroGuardPass.inl`（候选 `79b7a9a2…`，101,469 B）
  - `Content/Data/threebody-hero-next.json`（`5cfb4e6e…`，9,936 B）
  - `Tools/HeroNext/{build_hero_next,verify_hero_next,simulate_motion,review_hero_next,install_hero_next}.py`
  - `docs/UE5/HERO_NEXT.md`
- 安装器自身备份：`Saved/HeroNextIntegration/20261222_050433/installer_backup/20261222_050449/files/Source/ThreeBody/ThreeBodyHeroAppearance.cpp`（哈希 `00f7ff4c…`）及 `install_manifest.json`。
- 回退方式：恢复被覆盖的仅 1 个既有文件；删除所有安装时新建的文件（及本项新建的空目录/缓存），不触碰 `ThreeBodyCharacter.cpp/.h`、`GuardPass01`、`Config`、`.uproject` 或 `/Game/Guard`。

### 隔离副本演练（安装前）

在对真实工程写入前，于 `Saved/HeroNextIntegration/20261222_050433/rehearsal/` 建立两个隔离镜像，分别演练：
1. 官方安装器 `--apply --with-docs` + `--restore-backup`；
2. 按 `manifest.json` 备份文件复制恢复 + 删除全部新建文件。

结果（`rehearsal_result.json`）：两组均满足
- `restored_files_match_initial_exactly=true`
- `restored_dirs_match_initial_exactly=true`
- 安装器备份文件哈希校验通过；恢复后的基线/控制文件与安装前逐字节一致。

---

## 3. 正式安装与离线校验

- `install_hero_next.py --apply --with-docs` 安装 9 个文件成功；逐项哈希与暂存一致。
- 安装后复核：控制文件哈希全部未变；`/Game/Guard` 253 文件树哈希未变。
- `python Tools\HeroNext\verify_hero_next.py`：**234/234 PASS**。
- `python Tools\verify_ue_static.py`：**1034/1034 PASS**。
- 引擎头文件离线核对：`FCanvasTileItem` 6 参构造、`ShowMaterialSection` 4 参、`RequestAsyncLoad`、`GetAnimationPose`/`BlendTwoPosesTogether`/`FillUpComponentSpaceTransforms`、`SetLeaderPoseComponent`、`GetEditableComponentSpaceTransforms`、`GetTextureParameterValue` 等签名均与 UE 5.9 头文件匹配；全部 50 个 inl include 均可解析。

---

## 4. Live Coding 编译记录（官方 MCP，`--expected-pid 11292`）

### 4.1 第一次编译：失败（源码兼容问题）

报告：`Saved/ResidentReview/hot_reload/compile_20261222_050508.json`（耗时 106.376 s，`Result: Failure`）。
SARIF：`Intermediate/Build/Win64/x64/UnrealEditor/Development/ThreeBody/ThreeBodyHeroAppearance.cpp.sarif`。

仅两处错误，均在 `ThreeBodyHeroGuardPass.inl`：
1. 第 428 行 `C2665`：`Out.MaterialBases.Add(Pair.Key, P);` —— UE 5.9 `FJsonObject::Values` 键为 `UE::FSharedString`，不能直接传给 `TMap<FString,FString>::Add`。
2. 第 2465 行 `C2065`：`WriteSourcePose()` 中引用了未声明的 `bAirborne`。

安全修正（不改头文件/反射类型/静态容器/跨帧状态布局）：
- 第 428 行改为 `Out.MaterialBases.Add(FString(*Pair.Key), P);`
- 第 2465 行改为 `if (ActionKind != 0 && ActionDuration > 0.001f && !bWasAirborne)`（`bWasAirborne` 在 Update 调用 `WriteSourcePose()` 前已同步为当前帧 `bAirborne`）
- 同步更新 Stage 暂存 inl、对应新增文件补丁行与文档哈希（临时修正版 inl SHA-256 `139eed5a…`，101,482 B）。

修正后检查：PID 11292 存活、PIE 停止、无脏包、Live Coding 就绪；Stage/安装态离线校验均 234/234 PASS，静态校验 1034 PASS。

### 4.2 第二次编译：成功

报告：`Saved/ResidentReview/hot_reload/compile_20261222_050828.json`
- `pieRunningAtStart=false`，耗时 74.482 s，`Result: Success`，`suspectedFailure=false`。
- 同一编辑器 PID 11292 仍响应，未自动重启。

---

## 5. PIE 启动与崩溃（关键失败证据）

启动命令：`python Tools\ResidentReview\start_pie.py --expected-pid 11292`（Selected Viewport / `PlayMode_InViewPort`）。
MCP 调用返回连接被重置（`[WinError 10054]`）；随后只读检查发现 PID 11292 已不存在，MCP 端口拒绝连接，编辑器进程已退出。

`Saved/Logs/ThreeBody.log` 末尾证据：
- 角色资产已异步加载完成：`HERO_LOAD_DONE elapsed_ms=1938.6 ready=1`，`HERO_CALIB walk_natural_cm_s=291.5 jog_natural_cm_s=526.9`。
- 构建日志：`HERO_LOD Body lods=1 requested=2 applied=1`、`HERO_LOD Head ...`、`HERO_TINT`（4 个衣料槽 + Cowl/ScrollWrap/ScrollStrap RT 调色均执行）、`HERO_MAT`（Body/Head/Hair）、`HERO_HIDDEN_SLOT target=Body label=Weapon index=4 hidden=1`、`HERO_ACCESSORY Cowl/Scroll`、`HERO_EXPR_SETUP resolved=8/8 head_morphs=51`。
- 随后崩溃：
  - `Assertion failed: (void*)&InValueArray0 != (void*)&InValueArray1 [File: .../Engine/Public/Animation/NamedValueArray.h] [Line: 436]`
  - 调用栈：`ThreeBodyHeroGuard::FHeroImpl::WriteSourcePose()'::lambda_1` → `WriteSourcePose`（inl:2424）→ `TryBuildVisuals`（inl:2089）→ `Update`（inl:2176）→ `UThreeBodyHeroAppearance::Update` → `AThreeBodyCharacter::UpdateHeroVisual` → `Tick`
  - 日志随后出现 `LogExit: Executing StaticShutdownAfterError`、`FPlatformMisc::RequestExit(1, 3)`、`Engine exit requested`。
- 根因代码：`CopyPoseLocal`（原暂存 inl 第 663–670 行）：
  ```cpp
  FAnimationPoseData SrcData(const_cast<FCompactPose&>(Src.Pose), const_cast<FBlendedCurve&>(Src.Curve), const_cast<UE::Anim::FStackAttributeContainer&>(Src.Attrs));
  FAnimationPoseData DstData(Dst.Pose, Dst.Curve, Dst.Attrs);
  FAnimationRuntime::BlendTwoPosesTogether(SrcData, SrcData, 0.5f, DstData);
  ```
  同一 `SrcData` 被作为两个输入传入；UE 5.9 `FAnimationRuntime::BlendTwoPosesTogether` 要求两个输入的 `NamedValueArray` 地址不同，断言直接终止进程。
- 影响范围：崩溃发生在 `TryBuildVisuals()` 首次 `WriteSourcePose()`，早于任何相机定位/截图/动作/交互测试；未生成 `Saved/ResidentReview/hero_next_*` 或 `review` 目录。

### 编辑器健康状态（当前）

- PID 11292 已崩溃退出；`tasklist` 无 `UnrealEditor.exe`。
- 按用户约束**未关闭/未重开 UE、未启动独立游戏/新窗口**；当前无编辑器常驻，MCP 不可达。

---

## 6. 回退执行与回退后状态（已完成）

按 `manifest.json` 精确回退：
- 恢复 `Source/ThreeBody/ThreeBodyHeroAppearance.cpp` 自 `backup/files/...` → SHA-256 `00f7ff4c17bf8b3290b90415a6da66c0988ac6d13542aa92b5a138f5395039dd`（85,989 B，与安装前一致）。
- 删除本项新增的工程文件：
  - `Source/ThreeBody/ThreeBodyHeroGuardPass.inl`
  - `Content/Data/threebody-hero-next.json`
  - `Tools/HeroNext/*`（含运行产生的 `__pycache__`，并移除空目录 `Tools/HeroNext`）
  - `docs/UE5/HERO_NEXT.md`
- Stage 暂存恢复到会前内容（并备份原文件于 `fix_backup/`）：
  - `Stage/Characters/HeroNext/Source/ThreeBody/ThreeBodyHeroGuardPass.inl` → `79b7a9a233a9462645e58ea2ed438423590fa9abb557a230bcc4975926ad0e49`
  - `Stage/Characters/HeroNext/Patches/HeroNext_new_files.patch` → `8f155305c213e3d3a53f969b92a4bc3e0fb4571030fe9ea19e9fe6adceb3925e`
  - `Stage/Characters/HeroNext/docs/UE5/HERO_NEXT.md` → `f318f25f9207e6df3e25cec838dca9642340cb0a21f45488fe7ce92b76573f9f`
  - 删除本项校验运行在 `Stage/Characters/HeroNext/Tools/HeroNext/__pycache__` 产生的缓存。
  - `Stage/Characters/HeroNext/docs/OFFLINE_REPORT.json` 由恢复后的 Stage 重新校验生成：`passed=234 failed=0`，基线/候选哈希字段恢复原值；仅 `completedAt` 时间戳随生成时间变化。
- 回退后复核：
  - `Source/ThreeBody/ThreeBodyHeroAppearance.h` `c258eabb…`、`ThreeBodyCharacter.cpp` `d9a0a646…`、`ThreeBodyGuardPass01.inl` `ce8c595e…`、`Build.cs`、`.uproject`、`Config/*.ini`、`Tools/verify_ue_static.py` 均与会前哈希一致。
  - `/Game/Guard` 253 文件树哈希仍为 `91ff7499dc139f49875925b4de04b21631d3332dec33c617faa684f21cce7a4b`。
  - `python Tools\verify_ue_static.py`：通过 **1033**，失败 0。
  - `Stage\Characters\HeroNext\Tools\HeroNext\verify_hero_next.py`：**234/234 PASS**。
- 本项**未执行**：git 提交/清理、系统修改、上传、付费、独立游戏启动、新窗口启动、编辑器重启。
- 说明：`docs/UE5/HERO_NEXT_RESULT.md`（本文件）作为本次结果记录保留；其余本项接入文件均已回退。`Saved/HeroNextIntegration/20261222_050433/` 下证据与备份保留未清理。

---

## 7. 截图与未验项

- **截图：0 张**。PIE 在首次构建/首帧姿态写入阶段即崩溃，未执行相机定位与 `CaptureGameViewport`；`Saved/ResidentReview` 下无 `hero_next_*` 目录，`Saved/HeroNextIntegration/20261222_050433/review` 不存在。
- **未验证项（全部实机项）**：
  - 待机、行走/奔跑、转身、跳跃/滞空/落地、蹲伏、拾取、互动/鞠躬、蒙头、携卷；
  - 发型/Groom/衣甲/材质调色观感与武器槽隐藏效果；
  - 动画过渡、重定向姿态、脚底接触/滑步、穿插；
  - 前后近景与第三人称截图、G 门卫预览切换、Bo/周文王/门卫回归；
  - 4 GB 显存实测占用、帧耗时、PIE 退出清理 `HERO_RELEASE` 日志；
  - 编辑器/PIE 健康与唯一常驻编辑器最终状态（当前编辑器已因崩溃退出）。

---

## 8. 根因结论与后续安全修正建议

1. **运行时阻断根因**：`CopyPoseLocal` 不能用 `BlendTwoPosesTogether(SrcData, SrcData, ...)` 复制姿态。需改为真正的单输入拷贝（直接复制 `FCompactPose` / `FBlendedCurve` / `FStackAttributeContainer`，确保目标与源的 `NamedValueArray` 不共用同一对象；按 UE 5.9 头文件核对拷贝 API），并增加覆盖 `WriteSourcePose` 首帧路径的离线/实机验证。
2. **编译兼容修正**（本次已验证可成功编译，回退时已随 Stage 恢复）：
   - `FJsonObject::Values` 的 UE 5.9 键 `FSharedString` 需显式构造 `FString(*Pair.Key)`；
   - `WriteSourcePose()` 使用同帧成员 `bWasAirborne` 或显式参数替代未声明的 `bAirborne`。
3. 仅修正首个断言并不等于整套 HeroNext 实现已安全：`ABP_Guard` 重定向、运行期 RT 调色、程序化蹲伏/腿 IK、配件渲染、Groom 绑定、PIE 清理等均尚未经过首帧之后验证，需在重新具备常驻编辑器后重新走完整预检 → 隔离演练 → 备份 → Live Coding → Selected Viewport PIE 验收流程。
4. 当前无 `UnrealEditor` 常驻；按“不自动重开 UE”约束未启动编辑器。需要人工通过 `Tools/OpenEditor.ps1` 恢复常驻编辑器后，再决定是否重新接入已修正的 HeroNext 暂存包。

---

## 9. 证据索引

| 证据 | 路径 |
|---|---|
| 安装前 manifest（预检/原始哈希/回退命令） | `Saved/HeroNextIntegration/20261222_050433/manifest.json` |
| 现有文件备份 | `Saved/HeroNextIntegration/20261222_050433/backup/files/Source/ThreeBody/ThreeBodyHeroAppearance.cpp` |
| 安装器备份 | `Saved/HeroNextIntegration/20261222_050433/installer_backup/20261222_050449/` |
| 隔离演练结果 | `Saved/HeroNextIntegration/20261222_050433/rehearsal_result.json` |
| 临时修正前备份（已用于恢复 Stage） | `Saved/HeroNextIntegration/20261222_050433/fix_backup/` |
| 第一次 Live Coding 报告（失败） | `Saved/ResidentReview/hot_reload/compile_20261222_050508.json` |
| 第一次编译 SARIF（两处错误） | `Intermediate/Build/Win64/x64/UnrealEditor/Development/ThreeBody/ThreeBodyHeroAppearance.cpp.sarif` |
| 第二次 Live Coding 报告（成功） | `Saved/ResidentReview/hot_reload/compile_20261222_050828.json` |
| PIE 崩溃与 HeroNext 日志 | `Saved/Logs/ThreeBody.log`（末尾 HERO_* 日志与 `NamedValueArray.h:436` 断言） |
| UBT 日志（两处编译错误与第二次成功） | `C:\Users\Administrator\AppData\Local\UnrealBuildTool\Log.txt` |
| 回退后 Stage 校验报告 | `Stage/Characters/HeroNext/docs/OFFLINE_REPORT.json`（234/234 PASS） |
