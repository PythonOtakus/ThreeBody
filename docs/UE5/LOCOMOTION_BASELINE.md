# 走跑 / 衣摆 / 逆光改前基准与独立验收工具（ThreeBody / UE 5.9 / PID 11876）

> **本项只做“改前基准与独立验收工具”**：新增 `Tools/LocomotionQA/` 可复用回放/采集/分析/对比工具，产出改前基准运行 `Saved/LocomotionQA/baseline_20261222_135410/` 与本文记录。
> **未修改任何游戏源码、反射类、配置、资产、`.uproject` 或持久布局；未编译 / 未 Live Coding；未启停/重开编辑器或启动独立游戏窗口；未动用户物理键鼠或其它窗口；未上传/付费/读取凭据；未执行 git 清理或提交。**
> 采集与验证在**同一个常驻编辑器 PID 11876** 的嵌入 Selected Viewport PIE（`/Engine/Maps/UEDPIE_0_Entry`）内通过官方本机 MCP 完成，验证结束已退出 PIE，PID 11876 保持常驻。

---

## 1. 结论摘要

1. **工具已落地并通过自检**：`Tools/LocomotionQA/locomotion_qa.py` 在已运行的嵌入 PIE 中只通过官方 MCP（`InputToolset.ApplyInput`、`PythonScriptingTools.execute_python`、`SceneCaptureToolset.CaptureGameViewport`、`PerfToolset.StatsToolset.GetFrameTimings`）执行真实游戏输入回放、真帧采集、骨骼/速度/日志/布料开关/性能记录，并离线生成指标、接触表、衣摆放大表与短 mp4；支持 `--compare` 对改后版本原样对比。
2. **改前基准运行 `baseline_20261222_135410` 全项通过**：采集检查 **23/23** + 分析检查 **70/70** = **93/93 PASS**；105 张真实视口帧、1,473 条骨骼快照（约 15–18 Hz）、28 段回放（含独立帧时回放 3 段）、17 张全帧接触表、7 张衣摆放大表、9 段压缩短片；单次约 **80.2 MB**。
3. **实拍确认三类问题均存在，并定位到具体画面位置**：
   - **逆光严重**：同一机位/姿势下，把相机转向太阳一侧（角色受光面背向主光）后，角色几乎变成纯黑剪影；固定身体 ROI 的平均亮度下降 **23.5–23.8（−19%）**，暗像素(<60)占比由 17–23% 升到 **49.5–50.2%**，P10 亮度从 43–45 降到 **4**。主光方向 `DirectionalLight_0 forward=[0.743,0.492,-0.4535]`、强度 6.4525；补光仅 1.036、天光 0.311。
   - **衣摆与双腿穿模**：前/侧/背面与冲刺/蹲行实拍均见裤腿（大腿、膝）与靴子从袍裙布面直接穿出——侧视和前视抬膝时大腿裤管顶穿裙片；背面/冲刺时后摆腿膝与靴筒/鞋底从后裙片中下部穿出；裙摆始终保持刚性筒状，不随腿让位。量化上 16 根衣摆尖端骨相对骨盆的**距离变化仅 0.02 cm**（刚性随骨盆，无独立裙摆骨动画），且衣摆尖端骨到腿骨轴线最近仅 **0.83–2.80 cm**（多个步态），与画面互穿一致。
   - **动作“僵硬/衔接生硬”的来源不是骨架完全不动**：原生单节点动画的主动关节摆幅很大（慢跑大腿摆动 106–110°、膝屈伸 117–120°、摆臂 135–139°、躯干扭转 41–43°、骨盆起伏 20–26 cm；待机 2 s 骨架摆动达 2.88 cm）。真正可量化的问题是：**支撑脚滑步**（慢跑支撑期脚仍以 146–172 cm/s 移动；蹲行 242 cm/s；冲刺因 15 Hz 采样偏粗为低置信）、**起停过快/距离过短**（慢跑加速 0.23–0.27 s、停步 0.09–0.12 s、滑行 1.5–7.6 cm）、**急转几乎先停住再转**（90° 转向速度掉 77.4% 至 98.2 cm/s、滑移角峰值 49.3°、动画 Jog→Walk→Jog 反复切；180° 折返掉 86.5% 至 58.7 cm/s、滑移角 138.7°、真帧可见背面→正面突变）、**蹲行没有下蹲姿态**（视觉保持站立，仅碰撞胶囊半高 88→40 cm）、**裙摆完全刚性**、以及**逆光**。
4. **不同帧率实跑验证**：仅用内存 CVar 把 `t.MaxFPS` 设为 30 / 60 / 0（原值 30，结束已恢复）并分别做无截图帧时回放与无截图步态回放：实测 **30.0 / 59.95 / 72.07 fps**（帧时均值 33.33 / 16.68 / 13.88 ms；GPU 均值约 7.24–7.28 ms）；同速 435 cm/s 下步频 197.7–203.3 steps/min、步长 128.6–132.1 cm（差异约 ≤3%），支撑脚滑移 130.7–168.0 cm/s（差异约 24%，与 15–18 Hz 采样率及帧节奏有关，方向一致）。

---

## 2. 环境、改前状态与既有审计

| 项目 | 实测 / 核对结果 | 证据 |
|---|---|---|
| 常驻编辑器 | `UnrealEditor` PID **11876**，引擎 `5.9.0-61469031`，工程 `E:/Projects/ThreeBody/`，MCP `serverInfo.name=unreal-mcp` | `python Tools\ResidentReview\status.py --expected-pid 11876 --json`；`summary.json` |
| PIE | 操作前 `pieRunning=false`；本项用官方 MCP `StartPIE(PlayMode_InViewPort, bSimulate=false, warmupSeconds=2.0)` 启动；结束时 `StopPIE` 退出 | 运行记录与最终状态见 §8 |
| 玩家外观 | `Body=HeroNext_Body → /Game/Guard/Characters/Guard/SK_Guard`（152 骨，1 LOD，forced LOD 1）；`Head=HeroNext_Head → SK_Guard_Head`（LeaderPose=Body）；`Source=HeroNext_Source` 隐藏、`SKM_Quinn_Simple` 原生单节点驱动 | `summary.json.appearanceAudit` |
| 材质 | Body 6 槽成品默认：`MI_Guard_Skirt, M_Transparent, MI_Guard_Pants, MI_Guard_Clo, MI_Guard_Weapon, MI_Guard_Misc`，全部 shown，无 MID；Head/Groom 同为成品 MI；Groom `GRM_Guard1/2` 绑定在 Head | 同上；与 `docs/UE5/HERO_ARMFIX_RESULT.md` 审计一致 |
| 布料/发丝模拟 | 运行期 `disable_cloth_simulation=True`、`allow_cloth_actors=False`、`cloth_blend_weight=1.0`；配置 `performance.disable_cloth=true`、`groom_simulation=false`；日志 `HERO_BUILD ... cloth_disabled=1 ... groom_sim=0` | `appearanceAudit.components.Body`、`configPerformance`、`logs/hero_events.json` |
| 裙摆骨骼 | `SK_Guard` 含 67 根裙摆/前襟骨：`skirt_main` + `skirt_1..56` + `front_l/r_1..5`；其中 16 根衣摆尖端骨（`skirt_4,8,…,56`、`front_l_5`、`front_r_5`）被持续采样 | 同上；`qa_common.py` |
| 单节点动画资产 | `MM_Idle`、`MF_Unarmed_Walk_Fwd`、`MF_Unarmed_Jog_Fwd`、`MM_Jump`、`MM_Fall_Loop`、`MM_Land` 均在回放中被实际读到（`get_animation_asset()`）；`HERO_STATE` 六类键齐全 | `pose_samples.csv`、`logs/hero_events.json` |
| 主光/补光 | `DirectionalLight_0`（atmosphere sun）forward `[0.743, 0.4921, -0.4535]`（pitch -26.97 / yaw 33.52），强度 6.4525；`DirectionalLight_1` 强度 1.036；`SkyLight_0` 0.3108 | `appearanceAudit.directionalLights` |
| 既有文档核对 | `docs/UE5/HERO_ARMFIX_RESULT.md`：成品 Guard 外观/材质/前臂修复已验收；`docs/UE5/HERO_NEXT_FIX.md` / `HERO_NEXT.md`：当前动画为原生单节点 `PlayAnimation` + `ABP_Guard` 重定向，**已移除程序化蹲伏/动作姿态与脚 IK**，蹲伏仅保留胶囊半高与 `HERO_CROUCH` 状态，裙摆骨不由源骨架驱动。本基准实测与该已知降级一致 | 文档 + 本次实测 |

输入映射（`Config/DefaultInput.ini`，只读解析）：`MoveForward: W=+1, S=-1`、`MoveRight: D=+1, A=-1`、`Turn: MouseX`、`LookUp: MouseY`。主角默认速度：`W/S` 435 cm/s（jog），`LeftShift+W/S` 810 cm/s（sprint），`C+W` 230 cm/s（crouch walk，胶囊半高 40）；跳跃 `JumpZVelocity 550`、重力 `-1500 cm/s²`；默认跟随相机 `TargetArmLength 740`、`SocketOffset (0,42,0)`、`TargetOffset (0,0,58)`、FOV 55（冲刺随速度升至约 58.4°）、CameraLag 9、碰撞探测开、ProbeSize 14。

---

## 3. 工具与复测方法

工具目录：`Tools/LocomotionQA/`（`locomotion_qa.py`、`qa_analysis.py`、`qa_common.py`、`README.md`）。用法、输出字段与局限详见 `Tools/LocomotionQA/README.md`。核心复测命令：

```powershell
# 操作者在同一常驻编辑器进入嵌入 Selected Viewport PIE（本工具自身不启停 PIE）
python Tools\ResidentReview\start_pie.py --expected-pid 11876 --wait-world 30
# 采集 + 分析（约 70 秒，输出 Saved\LocomotionQA\<tag>_<时间戳>）
python Tools\LocomotionQA\locomotion_qa.py --expected-pid 11876 --tag baseline
# 改后原样跑
python Tools\LocomotionQA\locomotion_qa.py --expected-pid 11876 --tag candidate
# 同口径对比
python Tools\LocomotionQA\locomotion_qa.py --compare Saved\LocomotionQA\baseline_20261222_135410 Saved\LocomotionQA\candidate_<时间戳>
# 离线重析（不连 UE）
python Tools\LocomotionQA\locomotion_qa.py --analyze-only Saved\LocomotionQA\baseline_20261222_135410
# 退出 PIE 并确认编辑器仍存活
python Tools\ResidentReview\stop_pie.py --expected-pid 11876 --wait 20
python Tools\ResidentReview\status.py --expected-pid 11876 --json
```

**采集口径要点**

- **真实游戏输入**：`ApplyInput` 注入 `W/S/A/D`、`LeftShift`、`SpaceBar`、`C`、`H`、`MouseScrollUp/Down`；每个步态场景分“指标回放（纯采样、无截图）”与“视觉回放（截图与采样交替、带真实帧标签）”。没有时间缩放、暂停步进或拿日志当画面。
- **跟随相机/同光照**：全程用主角自己的 `SpringArm + Camera` 跟随相机。用真实鼠标滚轮输入 2 步把游戏内变焦 740→490 cm，另临时设 `TargetOffset Z=18 cm`（结束恢复 58）以把全身/双腿/衣摆纳入画面；`SocketOffset (0,42,0)`、CameraLag、碰撞、控制旋转、游戏 FOV 全部保持默认。QA 机位点 `(-68800, 21200)` 选在 A 区出生点东北约 16 m 的开阔缓坡（四向 10 m 路径坡度较缓）。
- **HUD**：用真实 `H` 键隐藏/恢复；默认 HUD 与恢复证明帧为 1280×772，近景 960×579，次级/转身/跳跃/逆光/帧率帧 800×483（编辑器当前视口纵横比约 1.658）。
- **帧时与截图分开**：`fps` 阶段性能回放期间**不截图、不做姿态快照**，只约 30 Hz 调 `GetFrameTimings`；`t.MaxFPS` 仅运行期内存设置并在结束恢复原值 30。
- **运行期状态恢复**：正常与异常路径均恢复蹲伏、滚轮变焦、`TargetOffset Z=58`、`t.MaxFPS`、HUD；最终帧 `105_restore_99_restored_default_hud_defaultcam.png` 为默认 HUD + 默认跟随相机复原证明，程序化核对相机臂 740/FOV 55/视点 `ThreeBodyCharacter_0`/`t.MaxFPS=30` 全部一致。
- **逆光复拍保护**：对逆光关键静帧比对固定 ROI 亮度，如遇视口滞留导致不够暗自动延时复拍；最终运行 4 张 lit/backlit 对照亮度与画面均符合预期。

---

## 4. 实拍画面发现（屏幕检查结论与精确位置）

运行目录：`Saved/LocomotionQA/baseline_20261222_135410/`（以下相对该目录）。

### 4.1 衣摆/裙摆与双腿穿模（前 / 侧 / 背 / 冲刺 / 蹲行）

- **侧视（最明显）** — `contact_sheets/hem_jog_side_L.jpg`、`hem_jog_side_R.jpg`，原始帧 `screenshots/031_jog_side_L_frame_01.png` … `038_jog_side_L_frame_08.png`：
  - 摆动腿屈膝抬起时，**大腿裤管与膝部直接从裙摆前侧/外侧布面穿出**（如 `hem_jog_side_L.jpg` #02、#04、#05、#06、#08）；前视角度同样可见前摆腿裤管顶穿裙片前缘。
  - 后蹬/后摆腿的靴筒从后下摆切出，下摆边缘在小腿/靴筒处被“切开”，布面没有随腿抬起或摆动——整段动作中裙摆像刚性筒套在骨盆上平移/旋转。
  - 武器/刀鞘与裙片亦随身体转动穿插（次要）。
- **背面** — `hem_jog_back.jpg`、`hem_sprint_back.jpg`、`hem_crouch_walk_back.jpg`，原始帧 `screenshots/008_jog_back_frame_01.png` … `016_jog_back_frame_09.png`、`049_sprint_back_frame_01.png` … `055_sprint_back_frame_07.png`：
  - 慢跑与冲刺时，后摆腿屈膝抬脚，**靴筒/鞋底从后裙片中部与下摆穿出**（如 `hem_jog_back.jpg` #01、#03、#05、#06；`hem_sprint_back.jpg` #01、#03、#04、#06、#07），大腿裤管把后裙片顶出鼓包；冲刺时后摆膝/小腿几乎整个穿透后片。
  - 待机帧（`hem_jog_back.jpg` #10、#11）裙摆下缘仅露靴跟，属正常；跑动时抬脚高度与后片穿插关系随帧翻转，确认为互穿而非正常开衩。
- **正面与冲刺** — `hem_jog_front.jpg`、`hem_sprint_front.jpg`，原始帧 `screenshots/019_jog_front_frame_01.png` … `028_jog_front_frame_10.png`：
  - 慢跑前视 `hem_jog_front.jpg` #06、#08、#09、#10 可见前摆腿膝部/裤管从正面裙片**下半部直接穿出**；冲刺前视 `hem_sprint_front.jpg` #03、#04、#05、#07 前摆腿大腿整段顶穿裙片，两侧裙片被腿顶开成僵硬外翻的“筒裙”，下摆与靴筒/小腿相交。
  - 慢跑正面 #01、#02 裙摆尚能遮住大部分腿；进入摆动相后穿模持续出现，不是单帧偶发。
- **蹲行（`crouch_walk_back`）** — `hem_crouch_walk_back.jpg`，原始帧 `screenshots/064_crouch_walk_back_crouch_idle_back.png`、`065`…`072_crouch_walk_back_frame_*.png`：
  - 按 `C` 后角色**视觉上仍为完全站立**（无屈膝、无重心下降、裙摆高度与站姿相同），仅碰撞胶囊半高 88→40 cm（骨骼快照 `caph=40`、日志 `HERO_CROUCH on=1/0`）；行走时双脚/靴子从裙摆下摆反复穿出（#02–#09）。与 `HERO_NEXT_FIX` 记录的“蹲伏仅保留胶囊与状态、不注入姿态”一致，但对玩家呈现为明显的“蹲行不变姿 + 腿穿下摆”。
- **跳跃/落地（补充观察）** — `sheet_jump.jpg`，原始帧 `screenshots/089_jump_t_016.png` … `093_jump_t_162.png`：起跳/滞空姿态完整，落地为 `MM_Land` 单膝跪蹲（#03、#04），落地瞬间膝/靴与裙摆下缘贴近并部分相交，但本项未把落地单帧穿模列为独立量化项。

**对应量化（指标文件 `analysis.json` / `metrics.json`）**：

- 16 根衣摆尖端骨到骨盆的欧氏距离变化范围在所有步态/冲刺/蹲行中均为 **0.02 cm**（≈完全刚性随骨盆；无独立裙摆骨动画）。
- 衣摆尖端骨到腿骨轴线的最小距离：慢跑 0.83–1.48 cm、蹲行 1.64 cm、冲刺 2.80–4.56 cm（骨-骨近似；实际网格表面穿透由上述真帧直接确认）。

### 4.2 逆光严重

同一 QA 点、同一 490 cm 跟随相机与 `TargetOffset Z=18`、同一待机姿势，仅把相机/角色水平转 180° 使相机朝太阳方向：

| 对照 | 文件 | ROI 平均亮度 (0–255) | 中位亮度 | P10 | 暗像素 <60 占比 | 暗像素 <40 占比 |
|---|---|---:|---:|---:|---:|---:|
| 受光正面 | `screenshots/003_idle_lit_03_idle_front_lit.png` | 123.77 | 116 | 43 | 0.230 | 0.082 |
| 逆光正面 | `screenshots/006_backlight_idle_06_idle_front_BACKLIT.png` | **100.24**（−19.0%） | **71** | **4** | **0.495** | **0.487** |
| 受光背面 | `screenshots/005_idle_lit_05_idle_back_lit.png` | 124.74 | 109 | 45 | 0.172 | 0.079 |
| 逆光背面 | `screenshots/007_backlight_idle_07_idle_back_BACKLIT.png` | **100.95**（−19.1%） | **52** | **4** | **0.502** | **0.497** |

- 实看 `006/007`：角色整体为近纯黑剪影，仅发髻/肩线/刀鞘边缘有细亮描边，脸、衣料纹理、裤腿与裙摆层次基本丢失；`003/005` 受光帧肤色、深棕发色、护臂与袍服细节清晰。对照表：`contact_sheets/sheet_idle_lit.jpg`、`sheet_backlight_idle.jpg`。
- 逆光正常慢跑 5 帧（`screenshots/094`–`098_backlit_jog_front_frame_*.png`、`sheet_backlit_jog_front.jpg`）同样整体偏黑，ROI 平均亮度均值 104.55（受光待机约 124）。
- 光照几何：主光传播方向 yaw 33.52°、pitch −26.97°；受光机位 `control_yaw=33.52°`（相机背对太阳、人物面向相机），逆光机位 `control_yaw=213.52°`（相机朝太阳、人物受光面背向相机）。默认出生相机 `control_yaw=-23.63°` 与主光水平夹角约 57°，处于受光/背光之间偏侧逆光的角度；本 QA 的 180° 对照把逆光效应拉到最强以量化其量级。

### 4.3 “动作僵硬”相关量化：骨架并不僵直，问题在滑步、起停/转向与无次要动态

**各步态稳态指标**（`analysis.json.gait`，`metrics.json.gait`；步频/步长/步幅/周期由支撑脚触地事件计算；滑移为支撑判定期内踝骨世界 XY 速度，主口径 lift=6 cm，另给 lift=3/8 cm 敏感性）：

| 场景 | 速度 cm/s | 采样 Hz | 步频 steps/min | 步长 cm | 步幅(周期) cm | 周期 s | 支撑脚滑移 cm/s (lift6；lift3/8) | 衣摆-腿骨最小 cm |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| jog_back (W) | 435 | 15.38 | 192.3 | 132.6 | 265.8 | 0.624 | 146.1 (175.3 / 147.0) | 0.88 |
| jog_front (S) | 435 | 15.38 | 199.8 | 130.5 | 263.9 | 0.601 | 171.7 (221.1 / 168.3) | 0.83 |
| jog_side_L (A) | 435 | 15.27 | 192.7 | 135.7 | 270.3 | 0.623 | 146.1 (149.7 / 141.3) | 1.48 |
| jog_side_R (D) | 435 | 15.38 | 199.2 | 130.9 | 264.4 | 0.602 | 171.9 (122.4 / 161.0) | 1.41 |
| sprint_back (Shift+W) | 810 | 15.15 | 193.7*（低置信） | 250.6* | 433.1* | 0.620* | 393.7* (— / 251.4) | 2.80 |
| sprint_front (Shift+S) | 810 | 15.38 | 365.9 | 134.1 | 265.2 | 0.328 | 394.2 (409.7 / 320.0) | 4.56 |
| crouch_walk_back (C+W) | 230 | 15.38 | 228.4 | 60.4 | 124.4 | 0.525 | 241.9 (211.9 / 261.4) | 1.64 |

\* `sprint_back` 周期仅约 0.32 s，而串行 MCP 采样约 15.15 Hz（约 5 样本/周期），本次出现 Strike 漏检（步频 193.7、步长 250.6 cm 与同速 `sprint_front` 365.9 steps/min、134.1 cm 明显不一致），**该行冲刺背面步态事件值视为低置信**，只作采样现象记录；`sprint_front` 与画面/速度自洽（134.1 cm × 6.10 步/s ≈ 8.18 m/s）。慢跑与蹲行采样 9–10 样本/周期，步长×步频与 435/230 cm/s 速度自洽（如 jog_back 132.6 cm × 3.205 步/s = 4.25 m/s ≈ 435 cm/s，误差来自触地时刻离散）。

**关节摆幅与衣摆刚性**（`analysis.json.gait.<seq>.jointAnglesDeg / stiffnessIndicators / skirtHem`）：

| 场景 | 大腿摆动° | 膝屈伸° | 肩摆° | 肘屈° | 躯干扭转° | 躯干前倾范围° | 骨盆起伏 cm | 骨盆侧摆 cm | 衣摆-骨盆距离范围 cm |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| jog_back | 107.9 | 118.1 | 139.0 | 28.6 | 42.0 | 7.95 | 23.8 | 6.19 | 0.02 |
| jog_front | 109.8 | 117.6 | 135.8 | 28.8 | 43.0 | 7.88 | 26.0 | 5.62 | 0.02 |
| jog_side_L | 108.4 | 120.2 | 137.4 | 27.6 | 42.0 | 8.29 | 24.3 | 6.10 | 0.02 |
| jog_side_R | 106.5 | 116.6 | 134.9 | 28.0 | 43.2 | 7.95 | 25.3 | 5.75 | 0.02 |
| sprint_back | 109.5 | 120.5 | 133.4 | 28.7 | 41.1 | 7.64 | 26.5 | 5.90 | 0.02 |
| sprint_front | 104.5 | 116.2 | 138.8 | 27.0 | 41.1 | 8.08 | 20.2 | 5.35 | 0.02 |
| crouch_walk_back | 73.1 | 66.4 | 57.5 | 55.3 | 26.5 | 8.03 | 7.6 | 4.43 | 0.02 |

- 左右脚支撑相/腾空相（lift6 判定）：慢跑左/右支撑占比约 0.21–0.29、腾空 0.47–0.54；蹲行 0.45/0.40、腾空 0.15。注意“腾空占比高”是按踝骨-地形间隙阈值判定的运动学现象，可能包含脚尖离地/摆动初期，不等同物理接触力；但同一口径下慢跑与蹲行的支撑脚滑移差异（146–172 vs 242 cm/s）与真帧里的脚底拖滑观感一致。
- 待机（`idle_front`，2.04 s）：速度 0，`MM_Idle`；头/手/脊柱/骨盆最大位移 0.76/2.88/0.22/0.24 cm（左/右手 2.88/2.04 cm），双脚 0.09/0.08 cm——**待机并非冻结**。
- **起停/回待机**（`metrics.json.gait.<seq>` 的 transition）：

| 场景 | 加速到 90% 速度 s | 停到 <20 cm/s s | 停止距离 cm | 回到 Idle 动画延迟 s |
|---|---:|---:|---:|---:|
| jog_back | 0.263 | 0.122 | 7.6 | 0.287 |
| jog_front | 0.266 | 0.118 | 7.6 | 0.284 |
| jog_side_L | 0.234 | 0.120 | 1.5 | 0.286 |
| jog_side_R | 0.265 | 0.091 | 7.2 | 0.325 |
| sprint_back | 0.338 | 0.161 | 46.0 | 0.356 |
| sprint_front | 0.365 | 0.092 | 17.9 | 0.387 |
| crouch_walk_back | 0.162 | 0.053 | 0.0 | 0.219 |

- **急转**（`analysis.json.turns`，`sheet_turn_90.jpg`、`sheet_turn_180.jpg`）：

| 场景 | 实际方向变化（速度/角色 yaw） | yaw 达 90% 时间 s | 最低速度 cm/s（跌幅） | 最大滑移角° | 滑移 <12° 时间 s | 转向期支撑脚滑移均值 cm/s（p95 / 总长） | 采样动画资产顺序 |
|---|---|---:|---:|---:|---:|---|---|
| `turn_90`（W1.2s→A1.5s） | 90° / 90° | 0.184 | 98.2（−77.4%） | 49.3 | 0.184 | 213.8（373.2 / 50.6 cm） | Idle→Walk→Jog→Walk→Jog→Walk→Idle |
| `turn_180`（W1.2s→S1.5s） | 180° / 180° | 0.352 | 58.7（−86.5%） | 138.7 | 0.352 | 315.3（577.1 / 59.8 cm） | 同上（往复切 6 次） |

  `sheet_turn_180.jpg` 实拍 #04（t=1.63 s，速度已掉到 80 cm/s，仍是背面、`Walk`）到 #05（t=1.84 s，已正面朝相机、`Walk` 435）之间直接由背面变正面且动画键在 Walk/Jog 间反复切换，是“急转先急停 + 动画切换抖动”的直接画面。

- **起跳/落地**（`metrics.json.jump`，`sheet_jump.jpg`）：
  - 按压 `SpaceBar` 后 0.097 s 记录到 `isFalling`；`isFalling` 估计滞空 **0.732 s**；最大脚踝净空 **102.2 cm**；最大竖直速度 500 cm/s；骨盆最高离地 221.6 cm；动画资产顺序 `MM_Idle → MM_Jump → MM_Fall_Loop → MM_Land → MM_Idle`；落地到回 Idle 0.799 s。单帧清晰，起跳/滞空/落地状态机工作正常；落地跪姿裙摆与膝部贴近/局部相交未单独量化。

### 4.4 帧率对照（真实输入 + 独立无截图帧时回放）

`t.MaxFPS` 仅运行期内存设置（`before` 回读 30，恢复后 30）；每档 2.2 s 纯 `W` 性能回放（无截图、无骨骼快照）+ 2.8 s 纯 `W` 步态回放 + 1.9 s 视觉对照 2 帧（`screenshots/099`–`104_fps_cap{30,60,0}_frame_*.png`、`contact_sheets/sheet_fps_cap{30,60,0}.jpg`）：

| `t.MaxFPS` | 帧时样本数 | `frameMs` 均值 / p95 | GPU 均值 / p95 | 折算 FPS（均值帧时；fps p05） | 步频 steps/min | 步长 cm | 支撑脚滑移 cm/s (lift6) | 加速 s / 停步 s | 步态采样 Hz |
|---|---:|---|---:|---:|---:|---:|---:|---|---:|
| 30（原值） | 42 | 33.33 / 33.33 ms | 7.24 / 7.44 ms | **30.0**（30.0） | 202.6 | 128.9 | 155.3 | 0.267 / 0.083 | 15.38 |
| 60 | 54 | 16.68 / 16.67 ms | 7.24 / 7.42 ms | **59.95**（59.97） | 203.3 | 128.6 | 168.0 | 0.242 / 0.112 | 16.95 |
| 0（不限） | 62 | 13.88 / 17.19 ms | 7.28 / 7.64 ms | **72.07**（58.17） | 197.7 | 132.1 | 130.7 | 0.261 / 0.090 | 17.86 |

- 帧率上限真实生效（30/60/不限）；相同 435 cm/s 下步频、步长变化 ≤3%，说明游戏移动/动画切换对帧率总体稳定；支撑脚滑移在 30/60 下接近（155–168）、不限帧率下较低（131），差异方向与采样率略升一致，但仅单次短回放、不作为严格性能阈值。
- 帧时原始样本见 `frame_timings.csv` / `perf_samples.json`；与截图完全分离。

---

## 5. 视觉覆盖与证据索引（`Saved/LocomotionQA/baseline_20261222_135410/`）

| 内容 | 文件 |
|---|---|
| 运行总览 / 检查 / 审计 | `summary.json`（93 项检查全 PASS；含 `appearanceAudit`、`cameraSetup`、93 项 `checks`） |
| 完整指标 | `analysis.json`、`metrics.json` |
| 骨骼/速度轨迹 | `pose_samples.csv`（1,473 行；列含 `seq/pass/wall/t_rel/wt/x..yaw..vx..vz/speed2d/fall/crouch/caph/anim/cx..cz/cam_yaw/cam_pitch/fov/gz/gzl/gzr` + 40 根骨世界坐标） |
| 输入事件 | `input_events.json`（每次 ApplyInput 的 keys/duration/start/end/result heldTicks/handledTicks/mappedTo） |
| 日志切片 | `logs/ThreeBody_session_slice.log`、`logs/hero_events.json`（`HERO_STATE` 键：fall/idle/jog/jump/land/walk；`HERO_CROUCH on=1/0`；无 HERO 错误；`HERO_ANIM` 仅初始 idle——当前代码 `Update` 以 `bLog=false` 切换，实际动画资产由 `get_animation_asset()` 每快照读回，6 个资产均实测出现） |
| 默认 HUD + 默认相机 | `screenshots/001_default_hud_01_default_hud_idle_front_defaultcam.png`、`002_..._back_defaultcam.png`、`sheet_default_hud.jpg` |
| 受光待机前/侧/后 | `screenshots/003_idle_lit_03_idle_front_lit.png`、`004_idle_lit_04_idle_side_lit.png`、`005_idle_lit_05_idle_back_lit.png`、`sheet_idle_lit.jpg` |
| 逆光待机前/后 + 逆光跑 | `screenshots/006_backlight_idle_06_idle_front_BACKLIT.png`、`007_..._back_BACKLIT.png`、`094`–`098_backlit_jog_front_frame_*.png`、`sheet_backlight_idle.jpg`、`sheet_backlit_jog_front.jpg` |
| 慢跑多帧（正面/侧面/背面） | `screenshots/008`–`016_jog_back_frame_*.png`、`019`–`028_jog_front_frame_*.png`、`031`–`038_jog_side_L_frame_*.png`、`040`–`047_jog_side_R_frame_*.png`；`sheet_jog_{back,front,side_L,side_R}.jpg`、`hem_jog_{back,front,side_L,side_R}.jpg`；短片 `clips/jog_*.mp4` |
| 冲刺多帧（正面/背面） | `screenshots/049`–`055_sprint_back_frame_*.png`、`056`–`063_sprint_front_frame_*.png`；`sheet_sprint_{back,front}.jpg`、`hem_sprint_{back,front}.jpg`、`clips/sprint_back.mp4` |
| 蹲行 | `screenshots/064_crouch_walk_back_crouch_idle_back.png`、`065`–`072_crouch_walk_back_frame_*.png`、`sheet_crouch_walk_back.jpg`、`hem_crouch_walk_back.jpg`、`clips/crouch_walk_back.mp4` |
| 急转 90°/180° | `screenshots/074`–`080_turn_90_frame_*.png`、`081`–`088_turn_180_frame_*.png`、`sheet_turn_90.jpg`、`sheet_turn_180.jpg`、`clips/turn_90.mp4`、`clips/turn_180.mp4` |
| 起跳/滞空/落地 | `screenshots/089`–`093_jump_t_*.png`、`sheet_jump.jpg`、`clips/jump.mp4` |
| 帧率视觉对照 | `screenshots/099`–`104_fps_cap{30,60,0}_frame_*.png`、`sheet_fps_cap{30,60,0}.jpg` |
| 运行期恢复证明 | `screenshots/105_restore_99_restored_default_hud_defaultcam.png`（默认 HUD 与默认 740 cm 相机已恢复） |
| 单次占用 | 80.22 MB（截图 71.19、接触表 4.78、短片 0.73、日志 1.03、pose csv 1.78、其余 ~0.7） |

> 说明：`shots.json`/`shots_labeled.json` 记录每张帧的索引、分辨率、真实时间、字节数、SHA-256、相对回放起点时刻、最近姿态样本标签与偏差；接触表说明行示例：`#01 t=0.63s v=435 Jog L:down R:up`（`L/R` 状态为最近样本的近似间隙标注）。

---

## 6. 已知局限（与工具 `README.md` 一致）

1. 输入为官方 MCP 的 `ApplyInput` 低层 legacy 键位注入，不是物理键鼠事件；无法评估输入设备延迟，但完整经过游戏 PlayerController/角色移动与动画状态机。
2. 串行 MCP 姿态采样约 15–18 Hz（单次 `execute_python` 往返含 3 次地形 trace 约 60 ms）。慢跑 0.60 s 周期有 9–10 样本、蹲行 0.52 s 有 8–9 样本；冲刺 0.32 s 周期只有约 5 样本，`sprint_back` 出现事件漏检（低置信）；因此验收阈值应优先看慢跑/蹲行/冲刺正面，或未来把姿态采样改为单次调用内缓冲（需另行设计，不属本项）。
3. 接触判定基于踝骨高度与足下地形 trace（阈值 = 稳态最小间隙 + 6 cm；另给 3/8 cm 敏感性），不是引擎 foot IK 事件/物理接触；支撑滑移为踝骨世界水平速度，不含足底滚动细节。
4. 衣摆与腿仅计算“尖端骨到腿骨轴线距离”；网格表面是否互穿以真帧/放大表实看为准。布料模拟在游戏配置中关闭，本工具只记录开关，无法测真实布料物理；衣摆骨距骨盆 0.02 cm 证明当前是刚性随骨盆。
5. 逆光亮度为固定归一化身体 ROI 的 sRGB 灰度统计，ROI 含少量背景；是相对量级证据，不是分割测光。
6. 每次完整采集约 70 s / 约 80 MB；本次为单次基准（未做多轮重复性统计）；`t.MaxFPS` 为运行期内存 CVar。
7. 设备为 RX5600 OEM 4GB / 32GB / 当前编辑器视口；不限帧率下实测约 66–72 fps，帧时仅代表该机该视口。

---

## 7. 后续改后复测与验收建议（不改本项，仅给用法）

- 改后在同一常驻编辑器重新进入嵌入 Selected Viewport PIE，执行 `python Tools\LocomotionQA\locomotion_qa.py --expected-pid 11876 --tag candidate`，要求 `summary.json` 仍 **93/93 PASS**（若新版本新增蹲伏姿态，蹲行胶囊/状态/帧覆盖仍应 PASS）。
- 执行 `python Tools\LocomotionQA\locomotion_qa.py --compare Saved\LocomotionQA\baseline_20261222_135410 Saved\LocomotionQA\candidate_<时间戳>`，重点观察：
  - 衣摆：`hem_jog_*` / `hem_sprint_*` / `hem_crouch_walk_back` 实拍是否仍见大腿/膝/靴穿出；`hemLegMinDistCm` 是否明显增大（仅辅助）；若加入独立裙摆/布料动态，`pelvisDistanceRangeCm` 会由 0.02 cm 增大（正常，说明裙摆不再刚性锁死）。
  - 逆光：`backlight.delta_*` 亮度跌幅与 `darkFrac` 是否缩小；`006/007` 逆光帧角色细节是否可辨。
  - 动作衔接：`turn_90/turn_180` 的 `speedDropPctVsPre`、`slipAngleTurnMaxDeg`、`footSlideDuringTurn`、`animOrder` 切键次数是否改善；慢跑支撑脚滑移 `footSlideMeanCmS` 是否下降；蹲行实拍是否出现真正下蹲姿态与衣摆让位。
  - 帧率：三档 `trace` 与步频/步长/滑移是否保持稳定，且帧时回放仍无截图干扰。
- 详细字段/调试参数见 `Tools/LocomotionQA/README.md`。

---

## 8. 写入边界、备份/回退与最终状态

- **新增文件（仅本项）**：
  - `Tools/LocomotionQA/locomotion_qa.py`、`qa_analysis.py`、`qa_common.py`、`README.md`
  - `docs/UE5/LOCOMOTION_BASELINE.md`（本文）
  - 运行产物与备份：`Saved/LocomotionQA/baseline_20261222_135410/`、`Saved/LocomotionQA/backup_20261222_131749/`
- **写入前核对与精确备份**：`Saved/LocomotionQA/backup_20261222_131749/backup_manifest.json` 记录了写入前 `Tools/LocomotionQA` 与 `docs/UE5/LOCOMOTION_BASELINE.md` 均不存在、只读控制项（`AGENTS.md`、`ThreeBody.uproject`、`docs/UE5/HERO_ARMFIX_RESULT.md`、`Source/**`、`Config/**`、`Content/**`、`Tools/HeroNext/**`、`Tools/ResidentReview/**`）文件数/树哈希、git 状态只读快照，以及写入后需回退的精确文件清单与 SHA-256。
- **回退脚本与副本演练**：`Saved/LocomotionQA/backup_20261222_131749/rollback.py`；写入前已在临时沙箱副本完成回退演练（`rehearsal_result.json`: 5 个模拟新增文件全部按哈希校验删除、空目录移除、`Tools/Other/unrelated.txt`/`docs/UE5/HERO_ARMFIX_RESULT.md`/`Saved/LocomotionQA/evidence.txt` 等无关哨兵文件无损保留，`ok=true`）。写入完成后对真实工程执行一次 **`--dry-run` 回退预检**（只校验哈希与清单，不删文件）。
- **精确回退命令（如需，仅撤销本项代码/文档新增，保留 Saved 证据）**：
  ```powershell
  python Saved\LocomotionQA\backup_20261222_131749\rollback.py --dry-run   # 先核对哈希/清单
  python Saved\LocomotionQA\backup_20261222_131749\rollback.py             # 真正回退（删除本项新增的 5 个代码/文档文件）
  ```
- **未改动的边界核对**：写入/验证前后 `Source/**`、`Config/**`、`Content/**`、`ThreeBody.uproject`、`docs/UE5/HERO_ARMFIX_RESULT.md`、`Tools/HeroNext/**`、`Tools/ResidentReview/**` 的树哈希/控制项与 `backup_manifest.json` 中 `control_snapshot_readonly` 完全一致（复核结果记录在 `Saved/LocomotionQA/backup_20261222_131749/post_write_verification.json`）。
- **编辑器/PIE 最终状态**：验证结束通过官方 MCP `EditorAppToolset.StopPIE` 退出 PIE，随后 `status.py --expected-pid 11876 --json` 确认 `editorPid=11876`、`engineVersion=5.9.0-61469031`、`pieRunning=false`、`pieCurrentWorldCount=0`（仅 Editor 世界 `/Engine/Maps/Entry`）；未重启/关闭编辑器、未启动独立窗口、未结束任何其它进程。运行期改动的 HUD/滚轮变焦/TargetOffset/`t.MaxFPS` 均在退出 PIE 前恢复并经检查。
- **未执行**：任何游戏源码/配置/资产修改、Live Coding 或编译、启动/停止 PIE（由本工具外的手动官方 MCP 调用完成）、git 清理/提交、系统/引擎修改、上传/付费、读取凭据、桌面键鼠自动化、批量加载新包。
