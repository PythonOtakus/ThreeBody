# CameraReview：鼠标上下反向修复与实机验证结果（ThreeBody / UE 5.9 / PID 11876）

> **结论：通过。** 物理鼠标上移对应 UE `MouseY > 0`，而 `FRotator.Pitch` 正值为仰视；本项目原来把 `LookUp` 的 `MouseY` 缩放置为 `-1.000000` 并直接累加到 `Pitch`，导致上下反向。本项仅在 `Config/DefaultInput.ini` 将 `LookUp` 的 `MouseY` 缩放改为 `1.000000`（单源修正），并通过官方 MCP 的 `InputSettings` 公共 API 将当前常驻编辑器内存中的 CDO 同步为同一值；未改 C++、未 Live Coding/编译、未重启或关闭编辑器。
>
> 修复后在**同一个常驻编辑器 PID 11876** 的 Selected Viewport PIE 中完成两次完整验证（含退出后重进），均 **49/49 通过**；修复前基线为 **29/49**（20 项方向/限位/映射符号按预期失败）。PIE 已退出，常驻编辑器 PID 11876 保持存活。左右方向、灵敏度、俯仰限位、相机过渡、地图 UI 阻断均保持不变。

---

## 1. 根因核对（Windows UE 实际鼠标语义与项目输入路径）

### 1.1 引擎源码证据（本机 `E:\DevTools\UE_5.9\Engine\Source`）

| 语义 | 引擎代码位置 | 结论 |
|---|---|---|
| 物理鼠标移动 → Slate/Windows 光标增量 | `Runtime\ApplicationCore\Private\Windows\WindowsApplication.cpp:4848-4851` `ProcessRawMouseInput`：`OutResult.DeltaY = Mouse.lLastY` | Windows 光标坐标 Y 向下：物理鼠标上移产生负的 Y 增量 |
| Slate 光标增量 → UE 轴值 `MouseY` | `Runtime\Engine\Private\Slate\SceneViewport.cpp:928-933`：`MouseDelta.Y -= CursorDelta.Y;`；`:386-390` 分发 `EKeys::MouseY` | 取反后**物理鼠标上移 → `MouseY` 为正** |
| 轴配置/映射缩放 | `Runtime\Engine\Private\UserInterface\PlayerInput.cpp:1237`：`GetKeyValue(Key) * KeyMapping.Scale`；`:2369-2375` 应用 `Sensitivity`（MouseY=0.07）与 `bInvert`（False） | 轴值符号由 `AxisMappings` 的 `Scale` 决定；`MouseY` 的 `AxisConfig.bInvert` 保持 False |
| Pitch 正方向 | `Runtime\Core\Private\Math\UnrealMath.cpp:388-391`：`FVector V = (CP*CY, CP*SY, SP)` | `Z = sin(Pitch)`，**正 Pitch = 仰视**，负 Pitch = 俯视 |
| 项目控制器处理 | `Source\ThreeBody\ThreeBodyPlayerController.cpp:113-129` | `OnTurn`：`R.Yaw += Value * 1.65f`；`OnLookUp`：`R.Pitch = Clamp(R.Pitch + Value * 1.45f, -35.0f, 72.0f)`，直接累加未反号 |

### 1.2 修复前反向链路

`Config/DefaultInput.ini` 原第 94 行：

```ini
+AxisMappings=(AxisName="LookUp",Scale=-1.000000,Key=MouseY)
```

物理鼠标上移 → `CursorDelta.Y < 0` → `SceneViewport` 取反 → `MouseY > 0` → `GetKeyValue × Scale(-1)` → `LookUp < 0` → `OnLookUp` 中 `Pitch + 负值` → **Pitch 减小 → 俯视**。因此用户反馈“鼠标上下移动镜头旋转方向是反的”与实机轴注入基线完全一致（修复前 `MouseY +80 → dPitch = -4.9617°`）。

`MouseX` → `Turn` 的 `Scale=1.000000` 正确：物理鼠标右移 → Yaw 增大，本次未改。`MouseY` 的 `AxisConfig` 为 `Sensitivity=0.070000, bInvert=False`，配置文件与运行 CDO 中均无 `InvertedAxis` 条目；仅在 `LookUp` 映射表这一处改符号，**不存在配置 + 控制器双重翻转**。

### 1.3 覆盖面核对

- `Config/DefaultInput.ini` 是唯一项目输入映射文件；`Saved/Config` 下仅 `ConsoleHistory.ini`、`EditorPerProjectUserSettings.ini`、`Editor.ini`、`GameUserSettings.ini` 等，**不存在覆盖输入映射的 `Input.ini`**；`%LOCALAPPDATA%\ThreeBody\Saved\Config` 不存在。
- 角色 `ThreeBodyCharacter.cpp` 只读取 `Controller->GetControlRotation()` 的 Yaw 做移动/飞行方向，`SpringArm->bUsePawnControlRotation=true`、`bEnableCameraRotationLag=false`；相机 Pitch 跟随控制器 Pitch，本次未改角色/材质/其它游戏逻辑。
- 相机过渡路径（`ThreeBodyGameModeBox.inl` 观测近景相机 `CamEntryCtrlRot` + `SetViewTargetWithBlend`、`ThreeBodyGuardPass01.inl` 预览相机）都基于同一个 `ControlRotation`；本次未改。

---

## 2. 修复内容与单源状态

### 2.1 修改文件（仅本项必要文件，均相对备份只改 1 行）

| 文件 | 修改 | 修改前 SHA-256（字节） | 修改后 SHA-256（字节） |
|---|---|---|---|
| `Config/DefaultInput.ini` 第 94 行 | `LookUp` 的 `MouseY`：`Scale=-1.000000` → `Scale=1.000000` | `87579b228e39df871c4e2d4f82e0c9cb7e561d9dd1d35d02d7f6482300e5153f`（10192） | `9ff123902c8d19fb2da6d250156af6f1414ccbd6f0c10efb743dfd1164b76930`（10191） |
| `README.md` 第 321 行 | 将旧的“取反惯例/若相反改法”说明更新为当前同号方向说明 | `be925ca1930e795048a8b2e0a3a9a2cd166f6df342e64ce395f2f3957ce4b633`（54857） | `49fb03f86eb6b220f3d529f84888378e3d6ccdf33a2fd643d1bf87895d0741af`（54957） |
| `Tools/verify_ue_static.py` 第 132 行 | 静态断言从“LookUp 反相”改为“MouseY 且 `Scale=1.000000` 同号” | `04d0f8a5f7de3b20174baecf940c7736005878ea00a267536ee43c1157193c91`（33953） | `94fb7b9f7cb384c791fb5db04b46d83bb252e07420080a1408a4c0a521fa4c30`（33977） |

字节级差异核对：三个文件相对备份均为**单个目标行**变化（`Config/DefaultInput.ini` 仅第 94 行、`README.md` 仅第 321 行、`Tools/verify_ue_static.py` 仅第 132 行），其余行/编码/换行未动。

新增文件：

- `Tools/CameraReview/camera_y_backup.py`（`43234c2eb7301f0d72841ecd3c7c0bc72c3fe3632c804e6ae7f4a10b80db04fc`）：精确备份、哈希清单、回退、副本回退演练。
- `Tools/CameraReview/camera_y_review.py`（`41bd17586ac1699b8860a507c4f44085c39028e93c88a3c09cd34bb5c1897734`）：PIE 内官方轴注入验收。
- `Tools/CameraReview/camera_y_runtime_mapping.py`（`c4158433bf7c78fa32eccc1bf76a4764a24458e8e91743f332b448f6d241e51c`）：官方公共 API 同步常驻编辑器 CDO 映射。
- `docs/UE5/CAMERA_Y_RESULT.md`（本报告）。

未改动：`Source/**`、`Content/**`、`ThreeBody.uproject`、`Config/` 其余文件、`Tools/OpenEditor.ps1`、角色/材质/其它游戏逻辑。用 `Saved/CameraReview/backup_20261222_124830/baseline_hashes_other.json` 对 46 个 Source/Config/uproject/静态校验文件复核：仅计划内的 `Config/DefaultInput.ini` 与 `Tools/verify_ue_static.py` 哈希变化，其余全部一致（含全部 C++ 源文件）。

### 2.2 当前常驻编辑器即时生效（官方 MCP + 公共 API）

- 工具：官方 MCP `PythonScriptingTools.execute_python`（先调用 `read_me`），调用公开 UFUNCTION API：
  `unreal.InputSettings.get_input_settings()` → `get_axis_mapping_by_name("LookUp")` → `remove_axis_mapping(old, False)` → `add_axis_mapping(new(scale=1.0), True)`（`ForceRebuildKeymaps`）。
- **未调用** `SaveConfig` / `SaveKeyMappings`，不写配置文件；磁盘持久值由上面的精确单行编辑负责，两者数值相同（+1.0）。
- 报告：`Saved/CameraReview/runtime_mapping_20261222_125413.json`
  - `action = updated_via_public_api_remove_add_force_rebuild`，`changed = true`
  - `lookUpBefore = [{"axis":"LookUp","key":"MouseY","scale":-1.0}]` → `lookUpAfter = [{"axis":"LookUp","key":"MouseY","scale":1.0}]`
  - 校验全部 true：`lookUpSingleMouseY / lookUpScaleIsPlusOne / turnUnchanged / mappingCountUnchanged / otherMappingsUnchanged / axisConfigUnchanged / legacyFlagsUnchanged`。
- 全部 PIE 循环结束后再次 `--dry-run` 只读确认：`Saved/CameraReview/runtime_mapping_20261222_125822.json`，`lookUpAfter = +1.0`、`changed=false`、校验全 true。

### 2.3 下次正常启动生效

- 磁盘 `Config/DefaultInput.ini` 第 94 行已是 `+AxisMappings=(AxisName="LookUp",Scale=1.000000,Key=MouseY)`；`UInputSettings` 每次启动从项目 `DefaultInput.ini` 读取映射；已确认无 `Saved/Config` 或用户目录输入覆盖文件，也不存在 `InvertedAxis`。
- 受 `AGENTS.md` 约束**不重启/重开编辑器、不启动新进程**，因此未实际执行“重启后新进程”测试；下次正常启动读取的磁盘配置已持久化为 +1.000000，与当前常驻编辑器内存 CDO 一致。当前常驻编辑器的重进 PIE 已通过两次实机验证。

---

## 3. 备份、回退清单与副本演练

- 备份目录：`Saved/CameraReview/backup_20261222_124830/`
  - `manifest.json`：包含创建时间、目标清单、精确字节长度与 SHA-256、回退命令、计划新增文件、以及写前 MCP 状态快照。
  - `mcp_status_before.json`：`editorPid=11876`、工程 `E:/Projects/ThreeBody/`、引擎 `5.9.0-61469031`、`pieRunning=false`、仅 Editor 世界 `/Engine/Maps/Entry`。
  - `HASHES.sha256`：3 个目标原始文件哈希。
  - `originals/Config/DefaultInput.ini`、`originals/README.md`、`originals/Tools/verify_ue_static.py`：精确原始副本，哈希与清单逐项一致。
  - `baseline_hashes_other.json`：46 个其它受控文件基线哈希。
- 写前副本回退演练：`Saved/CameraReview/rollback_drill_20261222_124842/drill_result.json`
  - 在沙箱副本中模拟 `LookUp Scale -1 → +1`，再用真实备份执行同一回退逻辑；恢复后沙箱 `Config/DefaultInput.ini` 哈希回到 `87579b22…` 且与备份逐字节一致；真实工程文件前后哈希不变（`realProjectUntouched=true`），**PASS**。
- 写后真实产物副本回退演练：`Saved/CameraReview/rollback_drill_20261222_125424/drill_result.json`
  - 将实际修改后的 3 个文件复制到沙箱（3 个均与原始哈希不同），执行同一回退逻辑；3 个沙箱文件全部恢复为原始 SHA-256 且逐字节一致（`bytesMatch=true`）；真实工程未动（`realProjectUntouched=true`），**PASS**。
- 精确回退命令（需要时）：

```powershell
python Tools\CameraReview\camera_y_backup.py restore --backup Saved\CameraReview\backup_20261222_124830
```

  - 只恢复清单中的 3 个文件并逐字节校验 SHA-256；不会触碰其它文件。新增的 3 个 `Tools/CameraReview` 脚本与该报告不会自动删除，可人工确认后移除。
- 工程静态校验：`python Tools\verify_ue_static.py` → **1033 通过，0 失败，0 提示**。

---

## 4. Selected Viewport PIE 实机验证（官方 MCP，同一常驻 PID 11876）

### 4.1 证据层级与输入方式说明（如实标注）

- 全程未生成真实物理鼠标事件、**未操作/移动用户系统鼠标**、未抢焦点。按任务要求使用官方 `InputToolset.InputToolset.ApplyInput` 做**官方底层轴/键注入**：`key.keyName = "MouseY"` 或 `"MouseX"`，`value.x = ±80 / ±200 / ±40 / ±600`（浮点），`durationSeconds = 0.2`；以及真实 `M/E/W` 键注入。
- `ApplyInput` 返回 `entries[0].mappedTo`：`MouseY → ["LookUp","DefaultPawn_LookUp"]`，`MouseX → ["Turn","DefaultPawn_Turn"]`，`bHasHandler=true`，证明注入进入与物理鼠标相同的旧式轴映射 → `AThreeBodyPlayerController::OnLookUp / OnTurn` 路径。
- 测量均为 PIE 内官方 `PythonScriptingTools.execute_python` 只读采样：`PlayerController.get_control_rotation()`（ControlRotation）与 `PlayerCameraManager.get_camera_rotation()`（实际渲染相机 POV），并保存 `ControlRotation` / 相机 POV / 视口截图。角度设置仅用于测试前归位 `set_control_rotation`（不作为输入结果）；方向与幅度均由随后的真实轴注入产生。
- 截图全部由官方 `SceneCaptureToolset.CaptureGameViewport` 抓取 PIE 视口真实画面（含 HUD），PNG SHA-256 记录在 `summary.json`，并已人工实看确认；无日志伪造视觉。
- 轴值理论公式（与实测一致）：`ΔPitch = x × 0.07 × (0.01111 × FOV) × Scale(+1) × 1.45`；`ΔYaw = x × 0.07 × (0.01111 × FOV) × Scale(+1) × 1.65`。FOV=55 时，x=80 对应 `ΔPitch=4.9617°`、`ΔYaw=5.6461°`。

### 4.2 会话与状态

| 会话 | 产物 | 结果 | PIE 启停报告 |
|---|---|---|---|
| 修复前基线 | `Saved/CameraReview/review_pre_fix_20261222_125328/summary.json` | **29/49 通过**；20 项失败全部为方向/限位/映射符号符合反向现状（Mapping Scale=-1；`MouseY +80 → dPitch -4.9617`） | `start_20261222_125317.json` / `stop_20261222_125349.json` |
| 修复后第 1 次（当前编辑器重进 PIE） | `Saved/CameraReview/review_post_fix_s1_final_20261222_125551/summary.json` | **49/49 通过**，`allPassed=true` | `start_20261222_125547.json` / `stop_20261222_125612.json` |
| 修复后第 2 次（退出后再次重进） | `Saved/CameraReview/review_post_fix_reenter_s2_20261222_125626/summary.json` | **49/49 通过**，`allPassed=true`（PIE 起始世界时间 3.101 s，确为新 PIE 会话） | `start_20261222_125621.json` / `stop_20261222_125647.json` |

- 所有 PIE 均为官方 `EditorAppToolset.StartPIE` 的 `PlayMode_InViewPort`（嵌入 Selected Viewport），PIE 世界 `UEDPIE_0_Entry.Entry`；每次都通过官方 `StopPIE` 退出。
- 全程 `UnrealEditor` 仅 PID **11876**（启动时间仍为 6:13:19），MCP 自报 PID 11876 / 工程 `E:/Projects/ThreeBody/` / 引擎 `5.9.0-61469031`；未出现第二个 UE 进程、未开独立窗口、未杀进程。
- 最终状态：`python Tools\ResidentReview\status.py --expected-pid 11876` → `pie_running=False (pie_worlds=0)`，仅 Editor 世界 `/Engine/Maps/Entry`，PID 11876 存活。

### 4.3 关键实测数据（修复前 → 修复后；第 1/2 次修复后数值一致）

| 验收项 | 修复前 | 修复后（s1 / s2 重进） | 期望/判定 |
|---|---|---|---|
| 运行时 CDO / 磁盘映射 | LookUp→MouseY **-1.0** | LookUp→MouseY **+1.0**，Turn→MouseX +1.0；磁盘同值且无 `InvertedAxis` | PASS |
| `MouseY +80`（物理上移语义） | CtrlPitch **-4.9617** / CamPitch **-4.9617** | CtrlPitch **+4.9617** / CamPitch **+4.9617**，Yaw 0、Roll 0 | 期望 +4.9617，**上移→仰起** |
| `MouseY -80`（物理下移语义） | CtrlPitch **+4.9617** / CamPitch **+4.9617** | CtrlPitch **-4.9617** / CamPitch **-4.9617**，Yaw 0、Roll 0 | 期望 -4.9617，**下移→俯视** |
| `MouseX +80`（物理右移语义） | Yaw **+5.6461**（Cam +5.6461，Pitch 0） | Yaw **+5.6461**（Cam +5.6461，Pitch 0） | 与修复前一致 |
| `MouseX -80`（物理左移语义） | Yaw **-5.6461**（Cam -5.6461，Pitch 0） | Yaw **-5.6461**（Cam -5.6461，Pitch 0） | 与修复前一致 |
| 灵敏度：`MouseY +40` | dPitch -2.4809 | dPitch **+2.4809**（=x80 的一半，期望 2.4809） | 线性/灵敏度不变 |
| 灵敏度比例（同 \|x\|=80） | 1.13794 | **1.13794**（期望 1.65/1.45 = 1.13793） | 误差 0.00001，灵敏度不变 |
| 轴配置 | MouseX/MouseY Sensitivity 0.070000、DeadZone 0、Exponent 1、bInvert False、LegacyScales True、FOVScaling True、FOVScale 0.01111、MouseSmoothing False | 完全相同 | 未改 |
| 俯仰上限 +72° | 65° +200 → 52.5957°，再按 → 40.1914° | 65° +200 → **72.0°**（Cam 72.0°），再按 +200 → **72.0° 不变**，Yaw 不变 | 精确限位 |
| 俯仰下限 -35° | -25° -200 → -12.5957°，再按 → -0.1914° | -25° -200 → **-35.0°**（Cam -35.0°），再按 -200 → **-35.0° 不变**，Yaw 不变 | 精确限位 |
| UI 地图打开阻断 | 打开时 `showMouseCursor=True`；输入 `MouseY+200, MouseX+200` 后 Pitch 5.0 / Yaw 10.0 完全不变 | 同左；关闭后 `showMouseCursor=False`，`MouseY +80` → Pitch 5.0→**9.9617**（+4.9617）恢复旋转 | PASS，未改 UI 阻断 |
| 相机过渡（木箱近景 `CameraActor`，FOV 48） | E 后进入 CameraActor（俯仰 -28.3113）；`MouseY +80` 期间 Ctrl/Cam 均 **-4.3302** | 进入 CameraActor（俯仰 -28.3113）；`MouseY +80` 期间 CtrlPitch **+4.3302**、CamPitch **+4.3302**（期望 +4.3302，同号）；W 移动退出后回到 `ThreeBodyCharacter` 且 ControlRotation 恢复为进入时 `pitch -6.0 / yaw 75.0`；退出后 `MouseY +80` → **+4.9617** | PASS，过渡/恢复不变且方向正确 |
| 静止无输入漂移 | 0 | 0（300 ms 内 Pitch/Yaw/CamPitch 均 0 变化） | PASS |
| 视觉角度（轴注入驱动） | 中幅 -15.5054 / +15.5054；限位 2.7871 / 27.2129 | 中幅 **+15.5054 / -15.5054**；限位 **+72.0 / -35.0** | PASS |

### 4.4 截图实看确认（`review_post_fix_s1_final_20261222_125551/screenshots/`，s2 同样 13 张）

| 截图（前缀 `post_fix_s1_final_`） | 实看结论 |
|---|---|
| `01_spawn_default.png` | 出生点默认第三人称与完整 HUD；主角/周文王/追随者/木箱正常，无退化 |
| `03_map_open.png`、`04_map_open_after_mouse_inputs.png` | 打开全屏「朝歌舆图」；注入 `MouseY +200` 与 `MouseX +200` 后画面与玩家标记位置**完全一致**，地图保持打开，证明 UI 阻断生效 |
| `05_map_closed_look_up.png` | 关闭地图后第三人称恢复，画面略微仰起（Pitch 9.96°） |
| `06_look_up_mid_positive_mouseY.png` | `MouseY +250` 后仰视 +15.5°：崖壁/天空占比明显上升、地平线降低，主角背影位于画面中下 |
| `07_look_down_mid_negative_mouseY.png` | `MouseY -250` 后俯视 -15.5°：地面占满画面、角色与 NPC 位于画面上部 |
| `08_look_up_clamped_72.png` | `MouseY +600` 驱动到 +72° 上限：镜头仰向天空，角色披风/背影自下方可见 |
| `09_look_down_clamped_minus35.png` | `MouseY -600` 驱动到 -35° 下限：近乎俯视地面与主角 |
| `11_box_obs_camera_active.png` | 木箱 E 交互后切到 `CameraActor` 近景，箱体正面充满画面（原 0.55 s 混合已完成） |
| `12_box_obs_camera_after_mouseY_up.png` | 观测相机中 `MouseY +80` 后镜头进一步上抬（俯仰 -28.3113→-23.9811，露出更多箱顶），方向为仰起 |
| `13_box_after_exit_restored.png` | 移动打断后平滑恢复第三人称 `ThreeBodyCharacter` 镜头，朝向回到进入前 `pitch -6 / yaw 75` |
| `14_box_after_exit_look_up.png` | 退出过渡后再次 `MouseY +80` 正常仰起（+4.9617°） |

另 `10_box_before_obs_transition.png` 为按 E 前的木箱场景（第三人称、HUD 正常）；未产出编号 02 截图，实际截图编号为 01、03–14 共 13 张，均在 `summary.json` 中有字节数与 SHA-256 记录。

---

## 5. 产物索引

- 备份与回退：`Saved/CameraReview/backup_20261222_124830/`（`manifest.json`、`originals/`、`HASHES.sha256`、`mcp_status_before.json`、`baseline_hashes_other.json`）；回退演练 `Saved/CameraReview/rollback_drill_20261222_124842/drill_result.json`、`Saved/CameraReview/rollback_drill_20261222_125424/drill_result.json`。
- 运行时映射同步：`Saved/CameraReview/runtime_mapping_20261222_125413.json`（执行同步）、`Saved/CameraReview/runtime_mapping_20261222_125822.json`（全部 PIE 后只读复核）。
- 验收脚本与汇总：
  - `Tools/CameraReview/camera_y_backup.py`、`camera_y_review.py`、`camera_y_runtime_mapping.py`
  - `Saved/CameraReview/review_pre_fix_20261222_125328/summary.json` + `screenshots/`（13 张）
  - `Saved/CameraReview/review_post_fix_s1_final_20261222_125551/summary.json` + `screenshots/`（13 张）
  - `Saved/CameraReview/review_post_fix_reenter_s2_20261222_125626/summary.json` + `screenshots/`（13 张）
- PIE 官方启停报告：`Saved/ResidentReview/pie/start_20261222_125317.json` / `stop_20261222_125349.json`、`start_20261222_125547.json` / `stop_20261222_125612.json`、`start_20261222_125621.json` / `stop_20261222_125647.json`。

---

## 6. 边界遵守与后续

- 未关闭/重开/结束任何 UE 进程，未启动独立游戏/新窗口，未运行 `SmokeTest` / `LowSpec` / `build_ue.ps1`，未使用 `-AllowStandalone`；仅在 PID 11876 内使用官方 MCP 的 Selected Viewport PIE。
- 未改 C++ 源码、反射类、已有持久布局、悬挂指针，未进行 Live Coding/编译；未操作角色、材质及其它游戏逻辑；未执行 git 清理或提交。
- 未操作 Epic 启动器、未付款、未上传、未选择许可/同意条款、未读取凭据；未移动或操作用户系统鼠标、未影响用户桌面。
- 回退：执行 `python Tools\CameraReview\camera_y_backup.py restore --backup Saved\CameraReview\backup_20261222_124830` 可将 3 个被改文件恢复为原始字节与 SHA-256；若需让正在运行的编辑器内存 CDO 也回退，可在 PIE 停止后用官方 MCP 公共 API 将 `LookUp/MouseY` 映射恢复为 `-1.0`（本项未执行回退，仅提供回退路径）。
