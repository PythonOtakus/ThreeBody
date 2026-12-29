# CompanionFlow · 实机验收方案（后续常驻编辑器 PIE）

> 本阶段未运行过 UE/MCP/PIE；下列脚本与阈值是**待调度会话实机执行**的验收方案，不是已通过结论。
> 原则：只用同一常驻 `UnrealEditor` 的嵌入 Selected Viewport PIE；不重启/关闭编辑器、不新开独立窗口；不写资产/源码；真实输入用官方 `InputToolset.ApplyInput`。

## 1. 前置与命令

```powershell
cd E:\Projects\ThreeBody
python Tools\ResidentReview\status.py --expected-pid <PID> --json
python Tools\ResidentReview\start_pie.py --expected-pid <PID> --wait-world 30
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\measure_bo_follow.py --expected-pid <PID> --tag cf_candidate
python Tools\ResidentReview\stop_pie.py --expected-pid <PID> --wait 20
python Tools\ResidentReview\status.py --expected-pid <PID> --json
```

- **建议改前基准**：在合并候选前，用同一工具对旧代码跑一次 `--tag cf_baseline`（旧代码会缺少 `LOCO_BLEND` 等新日志，其 candidate 专属检查会 FAIL，但采样速度/朝向跳变/PlayRate/足底代理/截图仍会写出，可用于同口径对比；不要拿它的 FAIL 当功能回归）。
- `measure_bo_follow.py` 不启停 PIE；从**新 PIE 出生点**开始（它按既有 `verify_bo_fit_v2.py` 流程传送到文王旁并真实按 `E` 开启同行；如当前 PIE 已不是新会话，请由调度会话退出重进 PIE 后重跑）。
- 输出目录：`Saved\ResidentReview\<tag>_<时间戳>\`，包含 `summary.json`、`log_slice.txt`、`shots/*.png`。

## 2. 场景与真实输入（脚本内自动执行）

| 场景 | 真实输入/流程 | 观测 |
|---|---|---|
| `follow_start_arrival` | 传送到 `(-69584,19788)`（既有 Bo 验收机位）→ 按 `E`（同行）→ 采样 3.4s + 等待停稳 | Bo 从静止/远处追随主角启动：真实根位移、朝向变化、PlayRate、日志 `LOCO_STATE` 起始序列 |
| `start_run_stop` | 真实 `W` 2.0s → 释放等待 1.2s；约 1.05s 摄 `A_steady_run.png`，约 2.95s 摄 `A_stopped_settled.png` | 静止→行走→奔跑→停步；稳态速度/PlayRate、停步收敛时间、姿态/衣层跟随画面 |
| `turn_180` | 真实 `W` 1.2s 后紧接 `S` 1.4s → 等待 1.0s；中途/停稳截图 `B_turn180_*.png` | 180° 折返：根 yaw 瞬间反转时视觉朝向变化率、方向桶（B/L/R→F）、画面无朝向硬跳/滑步 |
| `turn_90_lateral` | 真实 `W` 1.2s 后紧接 `A` 1.2s → 等待 1.0s；截图 `C_turn90_mid.png` | 90° 侧转：方向桶 L/R/F 混合、侧移/回正自然度、衣层跟随 |

每次采样约 15–18Hz 读取：Bo Actor 世界位置/朝向（`actor_yaw+90` 作为 Bo 正向）、Body 当前单节点动画资产路径/类名/PlayRate、世界空间骨骼（root、pelvis、spine_05、head、thigh_l/r、calf_l/r、foot_l/r、ball_l/r）、Wardrobe PMC 挂载状态。真实输入全部通过官方 MCP `ApplyInput` 低层映射注入，不触碰物理键鼠。

## 3. 通过标准（初版，按实机调整）

1. **候选已生效**：
   - 当前 PIE 最近一次 `ACCEPT` 之后日志存在 `ThreeBodyFollower: LOCO_BLEND native=1 samples=9 axes_set=1 ... marker_sample>=0 idle_len=10.00 walk_f_len=4.00 run_f_len=2.50`；
   - 无 `LOCO_FALLBACK`；`WARDROBE_HOOK wardrobe_attached ... default_outfit_hidden=1 fallback=off` 仍存在；
   - 场景采样中单节点动画资产类名为 `BlendSpace`（临时 Transient 对象），不再出现 `AS_MH_Neutral_*` 单序列；`PlayRate` 始终在 0.85–1.35，稳态跑（Bo 根速 380–480cm/s）中位约 1.036（0.95–1.10）。
2. **朝向不再硬跳**：`follow_start_arrival/start_run_stop/turn_180/turn_90_lateral` 中测得最大视觉朝向变化率 ≤700°/s（候选 540°/s 上限 + 采样误差；旧基线为单帧 90°/180°，实测会达到数千°/s）。180°/90° 视觉朝向应分别在约 0.40s/0.23s 左右收敛（模型预测，允许实机采样误差）。
3. **起停/步态过渡**：`LOCO_STATE` 日志在整轮中出现 `gait=idle/walk/run` 三种步态与 `dir=Idle/F/B/L/R`（至少 F 与 B/L/R 之一）；`start_run_stop` 停步后 ≤0.8s 内回到低速（<25cm/s）与 `rate<=1.02`；`follow_start_arrival` 有 >200cm/s 追随移动。
4. **姿态/交流/服饰保留**：`BO_PERF` 暖火/寒颤、`LookYaw` 注视、`Hair`、服饰 PMC 1 个 Section/材质 `M_BoWardrobe`/parent=Body/Outfits 隐藏均正常；无 `MATERIAL_FALLBACK`、`AttachToBo failed`、`wardrobe_attach_failed`、脚本错误。
5. **衣层同帧（若合并 Wardrobe 补丁）**：日志有 `ThreeBodyWardrobe: UPDATE_MODE bone_finalized=1 ticker_fallback=0`；`summary.wardrobeBoneFinalizedMode=true`；PIE 退出/重进无残留报错；对比 `frameTimingsEnd`（以及既有 `Tools\LocomotionQA`/`review_hero_next.py` 帧时）无不可接受回退（目标 30fps，RX5600 OEM 4GB）。
6. **目检截图**（人工）：`A_steady_run.png`、`A_stopped_settled.png`、`B_turn180_mid.png`、`B_turn180_settled.png`、`C_turn90_mid.png`、`C_turn90_settled.png`：
   - 起停无姿态瞬跳/原地全速跑残余；急转时 Bo 朝向连续旋转并自然经过后退/侧移步态；
   - 长袍/斗篷/袖/短剑不撕裂、不悬空（BO_FIT 回归）；**腿部与长袍相穿为已知未解决项**（参见 `Docs/ROOT_CAUSE.md` §3），不应当作本补丁已修复；需记录是否与基线同量级或受动作影响加重，必要时按 ROOT_CAUSE 后续方案另行处理。
   - 若 Wardrobe 补丁合并，重点看跑动中袖口/下摆/腰带是否比基线更贴合身体姿态而非“慢半拍”。

## 4. 指标提取口径（`summary.json` 内）

- `max_facing_step_deg` / `max_facing_rate_deg_s`：相邻采样（0.02≤dt≤0.25s）的朝向差与 /Δt；包含 180°/90° 转向与停步。
- `steady_speed_median_cm_s` / `steady_play_rate_median`：Bo 根速度在 380–480cm/s 的采样中位数。
- `stop_settle_s`：最后一个 >200cm/s 采样到之后首次 <25cm/s 且 PlayRate≤1.02 的时间差。
- `foot_stance_proxy_cm_s`：稳态期（Bo 根速>300）左右脚骨世界 XY 速度最低四分位/中位数——仅作**近似支撑脚滑移代理**（非物理接触力；采样约 15Hz，冲刺/高步频精度有限），用于同口径改前/改后与调 170/420 常量参考。
- `animAssetsSeen`、`wardrobeBoneFinalizedMode`、`locoStateLines`、`wardrobeLines`、`spawnLogSlice`、`frameTimingsEnd`。

## 5. 若实机指标不理想（调参路径，仍由调度会话执行）

| 现象 | 调整 |
|---|---|
| 稳态跑有明显滑步（足底代理偏高或目检明显） | 用一段匀速跟随采样量实际“步幅/步时”校正 `BoWalkNaturalSpeedCmS`/`BoRunNaturalSpeedCmS`（现 170/420 只是初值）；只改 Follower 顶部两行常量后重新 Live Coding |
| 起步/停步仍显急 | 降 `BoLocoAccelCmS2`/`BoLocoDecelCmS2`（例如 1800/2400），代价是短暂位移/足底滑移增大；或提高 `BoLocoTargetWeightSpeedPerSec`（更利落）到 14–16 |
| 急转时朝向追得太慢/太快 | 调 `BoLocoFacingTurnDegPerSec`（建议 420–600）与 `BoLocoFacingEasePerSec`（14–24）；保持 `DisplayYaw` 与局部速度输入联动即可经过方向动作 |
| 临时 BlendSpace 构建失败（`LOCO_FALLBACK`） | 读取 `reason=`（缺失资产名/骨架不一致/root motion/样本无效/编辑器宏）；此时旧单节点仍可用，不软锁。不要原地手改引擎插件资产；先确认资产路径与引擎版本 |
| 4GB 显存/帧时回退 | 先不合并 Wardrobe 补丁对比帧时；本补丁只增加临时 BlendSpace 采样权重，无新增贴图/RT/资产；帧时数据由 `frameTimingsEnd`/既有性能工具复核 |

## 6. 实机完成后需回填

- 将 `summary.json` 与关键截图归档（建议保留原路径，不覆盖旧证据）。
- 若修改过任何常量/候选文件：同步更新 `Candidate/`、重新运行 `make_patches.py`/`verify_companionflow.py`，记录新哈希与实机结论；不要把未实机验证的改动写成已通过。
