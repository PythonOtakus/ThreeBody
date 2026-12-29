# Bo 服装撕裂错位修复最终记录（BO_FIT_FINAL）

- 日期：2026-12-22（本机时间）
- 工程：`E:\Projects\ThreeBody`（UE `5.9.0-61469031`）
- 常驻编辑器：唯一 `UnrealEditor.exe` **PID 11876**（08:41 退出 PIE 后仍健康存活）
- 范围：**仅处理 Bo 服装撕裂/错位这一项**。未动主角、文王、玩法、地形、动画图/姿态混合、类布局、头文件、静态容器、反射类型或任何资产文件。
- 结论：根因是 `Source/ThreeBody/ThreeBodyBoWardrobe.inl` 的 `UpdateCloth()` 中 LBS 蒙皮矩阵乘法顺序与 UE 行向量约定相反。改为 `InvRefM[B] * Pose[B].ToMatrixWithScale()` 后，单次官方 MCP Live Coding 编译成功（`Result: Success`），同一常驻编辑器 Selected Viewport PIE 连续两轮（首次 + 重进）各 **35/35 PASS**，默认出生镜头、近景、交谈同行、W 随行/跑动、回望同框均无撕裂悬空；PIE 已退出，编辑器仍为 PID 11876 常驻。

---

## 1. 安全前提、备份与隔离演练

### 1.1 修改前检查（全部通过）

| 检查项 | 结果 | 证据 |
|---|---|---|
| 常驻编辑器 PID | `11876`（`UnrealEditor`，响应正常，启动于 06:13:19） | `Tools/ResidentReview/status.py --expected-pid 11876` |
| 项目目录 | `E:/Projects/ThreeBody/` | 同上 |
| 初始 PIE 状态 | `pie_running=False`，仅 `/Engine/Maps/Entry` | 同上 |
| 未保存工作 | 脏内容包 `[]`（0），脏地图包 `[]`（0） | 官方 MCP `execute_python` 只读查询 `EditorLoadingAndSavingUtils.get_dirty_content_packages/get_dirty_map_packages` |
| 低配/显存硬件 | AMD Radeon RX 5600 OEM（4GB 级），未新开进程/未改低配设置 | `Win32_VideoController` 查询；编辑器进程内存 ~2.7GB WS |

### 1.2 原始哈希与按相对路径备份

- 待修改文件（修改前）：`Source/ThreeBody/ThreeBodyBoWardrobe.inl`
  - 字节数：`39031`
  - SHA-256：`634240fd19d3224218ffe22561af85268d79bcc08e01e3da5c1b66081dd2e76a`
  - 编码：UTF-8 无 BOM，LF-only（1006 行）
- 备份（相对路径完整保留）：
  - `Saved/ResidentReview/bo_fit_20261222/backup/Source/ThreeBody/ThreeBodyBoWardrobe.inl`
  - 备份 SHA-256 与原始一致（见上）。
- 待新增文件：`docs/UE5/BO_FIT_FINAL.md`（仅在验证通过后创建；本文件）。
- 清单与精确回退：`Saved/ResidentReview/bo_fit_20261222/backup_manifest.json`（含原始/新哈希、隔离演练、编译报告、验证结果与回退命令）。
- 参考基线哈希（全程未变）：`ThreeBodyBoWardrobeData.inl`、`ThreeBodyWorldDirectorFollower.inl`、`ThreeBodyWorldDirector.cpp`、Bo 身体/默认服装/蓝图资产及 `M_BoWardrobe.uasset` 均与备份时记录一致（`final_evidence.json` 中 `referenceHashes` 全部 `unchanged=true`）。

### 1.3 隔离副本安装/回退演练（无损）

- 副本：`Saved/ResidentReview/bo_fit_20261222/isolated/Source/ThreeBody/ThreeBodyBoWardrobe.inl`
- 演练安装：只替换目标 1 行并加 2 行说明注释；`bytes=39214`、无 BOM、LF-only（1008 行未变），安装后 SHA-256 `21c658dc5e05b222bdb05878ef2ab7de2fbf9b2d17ff433b52716ec8e4d15127`。
- 演练回退：用备份覆盖后 `bytes=39031`，SHA-256 回到 `634240fd…dd2e76a`，与原始逐字节一致（`matches_original=True`）。
- 之后才修改真实源文件，真实文件与原子的 diff 仅为同一处。

---

## 2. 复现与根因排查

### 2.1 复现

- 既有截图：`Saved/ResidentReview/hero_armfix_20261222_081150/screenshots/extra_01_default_hud_spawn_thirdperson.png`，右侧 Bo 左袖/前臂/披风侧片整块悬空飞出。
- 本次修复前 PIE 复现：`Saved/ResidentReview/bo_fit_20261222/repro_before_default_spawn.png`（状态 `repro_before_state.json`）；局部放大 `Saved/ResidentReview/bo_crop_before.png`。
- 修复前实机状态：Bo 服饰 PMC 正常挂载（唯一 PMC、1 Section、`M_BoWardrobe`、父级 `Body`），日志 `ThreeBodyWardrobe: attached ... verts=18298 tris=32205 ... joints=78 missingJoints=0 ... refBones=342 ... fallbackMat=0`，默认 Outfits 已隐藏。

### 2.2 逐项排查结论

| 排查项 | 结果 |
|---|---|
| LOD | Body 2 档，`SetForcedLOD(2)` 对应 1-based LOD1（日志 `forced_lod=1`，运行时 `get_predicted_lod_level=1`）；LOD 设置正常，问题在姿态/矩阵而非丢骨或 LOD 异常。 |
| 骨骼映射 | 77 个数据关节槽全部能在真实 `metahuman_base_skel`（342 骨）按名找到，`missingJoints=0`；追加头饰槽 `joints=78` 也解析成功。 |
| 绑定姿势 | 参考骨架由 `LeaderMesh->GetRefSkeleton().GetRefBonePose()` 逐级 `RefLocal * Parent` 计算组件空间，逆矩阵正确；随动读取真实 `GetComponentSpaceTransforms()`。 |
| 权重/索引 | 解码 17,986 顶点：权重和 255（17,986/17,986），最大槽 76 < 77，三角索引合法；左右权重分布对称（左袖 `upperarm_l 0.49 / lowerarm_l 0.40 / clavicle_l 0.08`，右袖对称），无错槽/漏槽。 |
| 动作变形 | Idle 姿态与参考 A-pose 的手臂/脊柱差异较大；错误顺序会把绑定顶点按姿态矩阵先绕组件原点旋转再逆绑定，袖片/躯干被甩到远处。 |
| 初始化时序 | `AttachToBo` 末尾立即 `UpdateCloth(0)`，PMC 相对变换单位阵、父级 Body；初始化无异常，问题持续到每帧 `UpdateCloth`。 |

### 2.3 真正根因（矩阵乘法顺序）

- `ThreeBodyBoWardrobe.inl` 修改前第 775 行：

```cpp
SkinM[S] = Pose[B].ToMatrixWithScale() * InvRefM[B];
```

- UE `FMatrix` 为行向量约定：`TransformPosition(v)` 等价 `v * M`，`A * B` 表示先 `A` 后 `B`。正确蒙皮应为“绑定空间 → 骨骼局部（逆参考矩阵）→ 当前组件姿态”，即 `InvRef * Pose`。
- 引擎自身实现吻合（`Engine/Source/Runtime/Engine/Private/SkeletalRender.cpp` 第 567 行）：

```cpp
VectorMatrixMultiply(&ReferenceToLocal[ThisBoneIndex], &(*RefBasesInvMatrix)[ThisBoneIndex], &ReferenceToLocal[ThisBoneIndex]);
// ReferenceToLocal = RefBasesInvMatrix * ComponentTransform
```

- 原代码写成 `Pose * InvRef`（反向），在 Idle 与 A-pose 差异大的左臂/袖片/裹臂与躯干处造成 26–80cm 拉伸或反向旋转，画面即悬空撕裂。
- 用实机姿态数值复算（绑定左袖样例 `Robe_Sleeve_l[+200]`，数据顶点 2796）：
  - 绑定位置 `[26.3, -1.3, 122.6]`；
  - 正确 `InvRef * Pose`：`[20.5, 1.1, 119.3]`，紧贴左臂；
  - 当前错误 `Pose * InvRef`：`[73.2, 44.1, 92.7]`，与正确位置相差 **73.0 cm**。
  - 整只左袖（400 顶点）正确包围盒 `[12.7,-4.7,94.8]..[40.0,19.4,150.8]`；错误顺序被甩到 `[32.0,2.8,55.6]..[109.2,61.8,137.0]`（质心 x≈78cm），与复现截图悬空块位置一致。

---

## 3. 修改内容（仅一处映射函数）

文件：`Source/ThreeBody/ThreeBodyBoWardrobe.inl`（第 773–778 行）

```diff
 					if (B >= 0 && B < NB && B < InvRefM.Num() && !Pose[B].ContainsNaN())
 					{
-						SkinM[S] = Pose[B].ToMatrixWithScale() * InvRefM[B];
+						// UE FMatrix is row-vector: bind -> bone local -> current pose = InvRef * Pose
+						// (engine SkeletalRender.cpp: ReferenceToLocal = RefBasesInvMatrix * ComponentTransform).
+						SkinM[S] = InvRefM[B] * Pose[B].ToMatrixWithScale();
 					}
```

- 未改类/结构体字段、头文件、静态容器、反射类型、动画图/姿态混合、`ThreeBodyBoWardrobeData.inl`、Stage 数据、角色/玩法/地形/Config/`.uproject`。
- 无新增造型代码或替代几何；未剥衣/裸露替代；默认服装仍仅在 Wardrobe 成功时隐藏（失败兜底保持原逻辑）。
- 新文件 SHA-256：`21c658dc5e05b222bdb05878ef2ab7de2fbf9b2d17ff433b52716ec8e4d15127`（39214 B）。

---

## 4. 官方 MCP Live Coding 编译（单次编译）

- 均经 `Tools/ResidentReview` 官方本机 MCP（`http://127.0.0.1:8000/mcp`），每次连接校验 `processId=11876` 与项目目录 `E:/Projects/ThreeBody/`。
- 编译前：PIE 已停止、脏内容/地图包均为 0、原文件备份与隔离演练完成。
- 第 1 次调用（`compile_20261222_082615.json`）：`IsLiveCodingReady=false`（此会话启动时 Live Coding 关闭），脚本按设计在未就绪时**未调用编译**（`compileElapsedSeconds=null`，`error="Live Coding broker not ready"`）。
- 第 2 次按官方文档使用 `--enable`（`LiveCodingToolset.EnableLiveCoding` 启动本次会话 Broker/Agent），随后**只调用一次** `CompileLiveCoding`：
  - 报告：`Saved/ResidentReview/hot_reload/compile_20261222_082701.json`
  - 结果：`Result: Success` / `Live coding succeeded`，耗时 **49.684 s**，无失败/错误标记（`suspectedFailure=false`）。
  - 日志：`LogLiveCoding: Display: Live coding succeeded`、`LogLiveCodingToolset: CompileLiveCoding: Result: Success`。
  - 新增补丁二进制：`Binaries/Win64/UnrealEditor-ThreeBody.patch_0.*`。
- 说明：`EnableLiveCoding` 由引擎官方工具自动启动了 Live Coding 辅助进程 `LiveCodingConsole`（PID 22656，标题 `ThreeBody - Live Coding`，08:27:32 启动）；未手动开关/杀任何进程，`UnrealEditor` PID 11876 全程未重启/关闭。

---

## 5. Selected Viewport PIE 验收（同一编辑器 PID 11876）

### 5.1 方式与顺序

- 仅使用同一编辑器 `EditorToolset.EditorAppToolset.StartPIE`（`PlayMode_InViewPort`，Selected Viewport，`bSimulate=false`）与 `StopPIE`。
- 全程官方 MCP：`InputToolset.ApplyInput`（真实 `E`/`W`/`H` 键）、`PythonScriptingTools.execute_python`（只读状态/临时使用主角现有 `CameraComponent` 做近景，不新增 Actor/资产）、`SceneCaptureToolset.CaptureGameViewport`（1280 宽截图）。
- 验收顺序：默认出生镜头 → （按 E 前无同伴镜头避让）隐藏 HUD 用主角现有相机拍 Bo 9 张近景（正/3-4/左/右/后/上半身）→ 恢复相机与 HUD → 传送到文王旁按真实 E 开启同行并抓跑动帧 → 真实 W 随行 → 恢复视角/HUD → 默认相机回望主角+文王+Bo 同框。
- 验证脚本：`Saved/ResidentReview/bo_fit_20261222/verify_bo_fit_v2.py`。
- 验证轮次：
  1. `final_run1`（新 PIE，08:38:22 挂载）：`final_run1_summary.json`，**PASS 35/35**；
  2. 退出 PIE（08:39:46）→ 检查编辑器存活/无脏包 → 重进全新 PIE（08:40:01 挂载）：`final_run2_reentry_summary.json`，**PASS 35/35**。

### 5.2 关键实测指标（两轮一致）

| 指标 | final_run1 | final_run2_reentry |
|---|---|---|
| 运行时面板 `Wardrobe PMC` | 唯一 1 个，父级 `Body`，1 Section，可见，材质 `/Game/Chaoge/Wardrobe/M_BoWardrobe` | 同左 |
| 默认服装 `Outfits` | 隐藏（`outfitVisible=false`）；真实 Body 2 档 / forced=2（LOD1）/ predicted=1 | 同左 |
| 近景稳定性（无避让） | Bo 根最大位移 **0.21 cm** | **0.18 cm** |
| 真实 E 交谈 | `handledTicks=1`，Bo 随后移动 **1542.7 cm** 到主角后方同行位 | `handledTicks=1`，Bo 移动 **1542.6 cm** |
| 真实 W 前进 | `handledTicks=36`，主角移动 **497.1 cm**，Bo 随行 **365.3 cm**，随行距离 **705.8 cm** | 同左 |
| 相机/HUD 恢复 | `viewTarget=ThreeBodyCharacter_0`，SpringArm=740，FOV=55，无额外 CameraActor，HUD 已恢复 | 同左 |
| 日志 | 两轮均 `ThreeBodyWardrobe: attached ... missingJoints=0 ... fallbackMat=0`；无 `MATERIAL_FALLBACK`/`AttachToBo failed`/`wardrobe_attach_failed` | 同左 |

### 5.3 截图与目检

全部原始截图（每轮 18 张，共 36 张）、尺寸、字节数与 SHA-256 均记录在对应 `*_summary.json` 的 `screenshots` 数组；核心证据：

- 修复前后默认出生镜头对比图：`Saved/ResidentReview/bo_fit_20261222/bo_before_after_default_spawn.png`
  - 左：修复前 `extra_01_default_hud_spawn_thirdperson.png`（悬空撕裂）；
  - 中：`final_run1_01_default_spawn_hud.png`（修复后正常）；
  - 右：`final_run2_reentry_01_default_spawn_hud.png`（重进 PIE 正常）。
- 近景（HUD 隐藏、Bo 位置稳定）：
  - `final_run1_02_closeup_front_full.png`、`03_closeup_front_left_3q.png`、`04_closeup_left_side.png`、`05_closeup_back_left_3q.png`、`06_closeup_back_full.png`、`07_closeup_right_side.png`、`08_closeup_front_upper.png`、`09_closeup_back_upper.png`、`10_closeup_left_upper.png`；
  - 重进轮 `final_run2_reentry_02..10_*` 同名对应。
  - 目检：长袍/双袖/袖口破边、灰紫斗篷+卷领、右肩兽皮、腰带/皮囊/火镰、右腰短剑、前臂与小腿裹缠、旧靴均连续贴身随骨；左袖与裹臂不再脱离，无悬空片/拉伸条。
- 同行/随行（默认 HUD 可见，真实交互）：
  - `final_run1_11_before_talk_hud.png`、`12_following_run_a_hud.png`、`13_following_run_b_hud.png`、`14_following_after_talk_hud.png`、`15_following_while_moving_hud.png`、`16_following_settled_hud.png`、`17_lookback_followers_hud.png`、`18_restored_default_thirdperson_hud.png`；
  - 重进轮 `final_run2_reentry_11..18_*`。
  - 目检：Bo 跑向主角的两帧跑动姿态服装完整随动；回望同框（主角、文王、Bo）Bo 站位自然、无撕裂；恢复后回到默认第三人称镜头与 HUD。
- 关键证据哈希：`Saved/ResidentReview/bo_fit_20261222/final_evidence.json`。

---

## 6. 退出 PIE 与编辑器健康

- 官方 `Tools/ResidentReview/stop_pie.py --expected-pid 11876`：`PIE stopped; editor still alive: PID 11876`（08:41:08，报告 `Saved/ResidentReview/pie/stop_20261222_084108.json`）。
- 退出后复核：
  - `status.py`：`editor_pid=11876`、`pie_running=False (pie_worlds=0)`、仅编辑器世界 `/Engine/Maps/Entry`；
  - 脏内容包=0、脏地图包=0；
  - 唯一 `UnrealEditor` PID 11876 响应正常；未新开独立游戏/第二编辑器/资产编辑器窗口。
  - 进程列表另有引擎自动启动的 `LiveCodingConsole`（PID 22656，官方 Live Coding 辅助控制台）与既有 `UnrealTraceServer`；未手动关闭/结束/清理任何进程。
- 修改后文件扫描（`Source/Config/docs/Content/Stage/Tools` 中晚于备份时间的文件）：除 `Source/ThreeBody/ThreeBodyBoWardrobe.inl` 外无其他变更；随后仅新增本文件 `docs/UE5/BO_FIT_FINAL.md`，其余产出均位于 `Saved/ResidentReview/` 与本项备份目录。

---

## 7. 未验项与限制

1. 仅验证本场景默认 `Idle`、交谈触发同行及 `W` 随行/跑动切换与重进 PIE；未遍历湖岸复苏后的后续剧情站位、远距传送、长时自动漫游或其它角色动作（Bo 当前只使用本地 idle/run 单节点动画）。
2. 未做长时间（分钟级）显存/帧耗时曲线采样；仅保持 4GB 级 RX 5600 OEM 与现有低配设置在常驻编辑器内完成两轮 PIE，未改动低配参数/资产规模。
3. 未使用离屏 `SceneCaptureToolset.Capture` 做近景（在 PIE 下调用等待超时并被客户端取消，编辑器仍健康）；近景改用主角现有相机完成，不改变默认镜头与前/后对比截图。
4. 目检发现 Bo 头部原有“额前皮带/粗绳”造型在部分角度压到眼部，这是既有头饰造型位置问题，不属于本次“服装撕裂/悬空错位”，按范围约束未改动。
5. 未修改也未重新验证主角、文王、玩法、地形或动画图/姿态混合（本项无相关改动）。

---

## 8. 精确回退说明

本项验证已成功，**未执行回退**；如需回退仅需恢复以下两项：

1. 若 PIE 运行中，先官方停止 PIE（不关闭/重启编辑器）：
   ```powershell
   python Tools\ResidentReview\stop_pie.py --expected-pid 11876
   ```
2. 用备份按原相对路径覆盖 `Source/ThreeBody/ThreeBodyBoWardrobe.inl`：
   ```powershell
   python -c "import shutil,hashlib; shutil.copyfile(r'Saved\ResidentReview\bo_fit_20261222\backup\Source\ThreeBody\ThreeBodyBoWardrobe.inl', r'Source\ThreeBody\ThreeBodyBoWardrobe.inl'); print(hashlib.sha256(open(r'Source\ThreeBody\ThreeBodyBoWardrobe.inl','rb').read()).hexdigest())"
   ```
   预期输出原始哈希：`634240fd19d3224218ffe22561af85268d79bcc08e01e3da5c1b66081dd2e76a`（39031 B）。
3. 删除本新增文档：`docs/UE5/BO_FIT_FINAL.md`。
4. 如需要让编辑器恢复旧逻辑，需在检查通过后按同样流程执行一次单独 Live Coding 编译（Live Coding 可用官方 `livecoding_compile.py --expected-pid 11876`；仍不得重启/关闭编辑器）。`Saved/ResidentReview/bo_fit_20261222/` 下的备份/证据保留，不清理。
5. 完整机器清单与哈希见 `Saved/ResidentReview/bo_fit_20261222/backup_manifest.json` 与 `final_evidence.json`。

---

## 9. 证据索引

| 内容 | 路径 |
|---|---|
| 备份、清单、隔离副本 | `Saved/ResidentReview/bo_fit_20261222/`（`backup_manifest.json`、`backup/…`、`isolated/…`） |
| 修复前复现截图/状态 | `Saved/ResidentReview/bo_fit_20261222/repro_before_default_spawn.png`、`repro_before_state.json`、`Saved/ResidentReview/bo_crop_before.png` |
| 编译报告（未就绪/成功） | `Saved/ResidentReview/hot_reload/compile_20261222_082615.json`、`compile_20261222_082701.json` |
| 验证汇总（两轮） | `Saved/ResidentReview/bo_fit_20261222/final_run1_summary.json`、`final_run2_reentry_summary.json` |
| 全部截图哈希与文件 | 上述两份 summary 的 `screenshots`；对比图 `bo_before_after_default_spawn.png` |
| 最终证据总表 | `Saved/ResidentReview/bo_fit_20261222/final_evidence.json` |
| PIE 启停报告 | `Saved/ResidentReview/pie/start_20261222_082838.json`、`stop_20261222_083814.json`、`start_20261222_083821.json`、`stop_20261222_083946.json`、`start_20261222_084000.json`、`stop_20261222_084108.json` |
| 验证脚本 | `Saved/ResidentReview/bo_fit_20261222/verify_bo_fit_v2.py` |
