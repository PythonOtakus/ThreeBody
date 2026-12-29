# BoGarmentFit · 合并、实机验收与回退 Runbook

> 本文件由**离线准备阶段**编写，下面所有 UE / PIE / Live Coding 步骤均由**后续调度会话**在唯一常驻编辑器上执行；本阶段未执行、不声称已通过。操作前确认编辑器 PID 与项目目录，严格沿用工程现有官方 resident MCP 与安全约束（不重启/不关闭常驻编辑器、不新开独立窗口/进程、先退出 PIE 再编译）。

## 1. 安装顺序（与 CompanionFlow 可独立合并）

推荐顺序（两者都上时）：

1. 若需要更自然的跟随动作/同帧衣层刷新：先按 `Stage/Animation/CompanionFlow/Docs/MERGE_RUNBOOK.md` 合并其补丁 01（`ThreeBodyWorldDirectorFollower.inl`）与可选补丁 02（`ThreeBodyBoWardrobe.inl`），完成备份/回执。
2. 安装本项（在**退出 PIE** 状态下）：

```powershell
cd E:\Projects\ThreeBody
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\install_bo_garmentfit.py --dry-run
# 预演应显示 state=companionflow_sameframe（已合 CompanionFlow）或 state=baseline（未合），且 sourceAction/dataAction 明确
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\install_bo_garmentfit.py --apply
```

- 安装器会按当前 `Source/ThreeBody/ThreeBodyBoWardrobe.inl` 的 SHA-256 自动选择：
  - 基线 `21c658dc…15127` → 独立候选 `d1bbc725…f12f3dc8`；
  - CompanionFlow 候选 `ff9c34b4…e815558` → 合并候选 `ee1663ba…564d6960`；
  - 已是上述候选 → 幂等跳过源文件；
  - 其它未知内容 → 退出码 3，**零写入**拒绝。
- 安装内容：
  - `Source/ThreeBody/ThreeBodyBoWardrobe.inl`（+136 行加载器）；
  - 新增 `Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin`（15,736B，SHA-256 `3a05de667e9dd55735e4bf452235035b8b89329ec2746d246f8049e4016b5a19`）。
- 任何被覆盖/新增的旧文件先备份到 `Stage/Characters/BoGarmentFit/Backups/<时间戳>/`（含 `manifest.json` 与 `files/` 原字节）。
- **若先装了本项、之后才想合 CompanionFlow 补丁 02**：不能直接对已被本项改过的 `ThreeBodyBoWardrobe.inl` 应用 CompanionFlow 原始 02 补丁；请先 `--restore-backup` 回退本项源文件（数据文件可保留），按 CompanionFlow 合并 01/02 后再重新 `--apply` 本项（将自动选择合并候选）。离线沙箱已验证 `CF02→本补丁` 与 `本补丁→CF02` 均不冲突，但 CompanionFlow 自带安装器只识别其基线，故以“先 CF 后本项”最省事。
- **不合并 CompanionFlow 也可独立运行**：独立候选只增加权重覆写加载器，30Hz Ticker 时序与原版一致。

## 2. 编译（仅一次，调度会话执行）

- 退出 PIE 后，在常驻编辑器按工程既有官方流程执行**一次** Live Coding 编译（不要重启编辑器；不新开独立进程/窗口）。
- 仅 `ThreeBodyBoWardrobe.inl` 增加 136 行纯加载器/日志（2 个 Core 头文件 `Misc/FileHelper.h`、`Misc/Paths.h`），不改结构布局/UCLASS/反射/静态容器/原有绑定与 `BO_FIT_FINAL` 矩阵顺序，适合热补丁；仍需按既有流程确认 `Result: Success` 且无新增告警/错误。
- **以后调权重不再需要编译**：只替换 `bo_garment_weights_v1.bin` 类数据文件即可；加载器启动时读取并校验。

## 3. 实机验收（Selected Viewport PIE，调度会话执行）

### 3.1 日志与加载确认

重新进入 PIE 后检查日志应出现（且无 `rejected`）：

```
ThreeBodyWardrobe: WEIGHT_OVERRIDE applied records=1308 path=<Project>/Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin
ThreeBodyWardrobe: attached Bo wardrobe verts=... baseVerts=17986 baseTris=31695 ... joints=77 missingJoints=0 ... refBones=342 ... fallbackMat=0
```

- 若合并 CompanionFlow 补丁 02，另应见到其 `UPDATE_MODE bone_finalized=1`；两者独立，不要求同时出现。
- 若看到 `WEIGHT_OVERRIDE absent ...; keeping embedded baseline weights`：检查数据文件路径/大小写与实际 `Content/Chaoge/Wardrobe/BoGarmentFit/`；若 `rejected <reason>`：按 reason 核对文件 SHA（`3a05de667e9dd557…`）与完整性。
- 确认 `attached` 字段 `baseVerts=17986 baseTris=31695 joints=77` 不变、材质仍为 `/Game/Chaoge/Wardrobe/M_BoWardrobe`（`fallbackMat=0`）。

### 3.2 画面与交互验收（真实输入，同原有 BO_FIT 流程）

按原 `verify_bo_fit_v2.py` 的流程（或等效人工操作）在 Selected Viewport PIE 中：

1. **静止/交谈近景（保留项）**
   - 环绕 Bo 近景 9 视角（正/左前 3/4/左侧/左后 3/4/后/右侧/上半身×2）：长袍/袖/斗篷/兽皮/腰带/皮囊/火镰/短剑/裹缠/靴子连续贴身；无撕裂、无悬空片；贴图/UV 接缝/法线表现与原版一致；补丁、缝线、破边不脱节。
   - **重点核对前右开衩**：右前/右侧视角仍能看到设计开衩内的右腿；正面视角原先“从腰到膝的大片裸腿”应收敛为正常开衩/布面覆盖（因旧静止图 z≈66–92cm 属连续布面被旧权重放出，见 `Docs/ROOT_CAUSE.md` §1/§3）。若实机觉得开衩露肤幅度与美术预期不符，按 `Docs/IMPLEMENTATION.md` §5 调参（数据文件级，不需重编译）。
   - 腰/骶部无拉伸尖角；腰带、锈红腰带尾、皮囊、短剑位置正常，不与腰布穿插；靴子/裹腿仍完整可见。
2. **E 交谈触发同行（Bo 跑向主角）——核心回归**
   - 真实按 `E` 后连拍 ≥6 帧，覆盖左右腿交替前摆（至少包含 2 个完整步幅/对侧半周期）：长袍前片/侧片随抬腿侧大腿/膝/小腿抬起，**不得再出现裸色大腿/膝从连续布面穿出**（对照旧 `Saved/ResidentReview/bo_fit_20261222/final_run2_reentry_13_following_run_b_hud.png` 右侧裸腿位置）。
   - 前右开衩随时露出右腿属正常；后踢腿时下摆随小腿抬起，脚/靴口/裹腿自抬起下摆下缘露出属正常；极端后踢时下摆内侧翻起可见布内面（材质双面），不应出现皮肤穿过连续布面。
3. **W 随行/持续跑动与急转/停步**
   - 真实按 `W` 持续前进 + 鼠标/输入转向：行走/奔跑/转向/停步全过程中裙身不拖后、不滞后（若合入 CompanionFlow 02，衣层同帧刷新应更稳）。
   - 记录朝向跳变/停步瞬间的 3~4 帧：长袍随腿不甩穿、不撕裂。
   - 查看帧时/帧率（`StatsToolset`/`FrameTimings` 或既有 review 工具）：本次只改 1,308 顶点权重字节，三角数/绘制调用/材质/显存不变；预期帧时与基线同档（RX 5600 OEM 4GB 下仍按既有低配设置验证，若合入 CompanionFlow 02 需评估其每帧刷新成本）。
4. **重进 PIE（幂等/回退路径）**
   - 退出 PIE（`StopPIE` → 编辑器仍存活）→ 重新进入 PIE → 日志再次出现 `WEIGHT_OVERRIDE applied records=1308`，画面正常；`ResetFollower/Detach` 无残留、无崩溃。
5. **数据文件 A/B（可选，不用重编译）**
   - 退出 PIE → 将 `Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin` 改名 `.bak` → 重进 PIE：日志 `WEIGHT_OVERRIDE absent ... keeping embedded baseline weights`，画面回到修复前（可用同一相机对比确认差异来自本数据）→ 退出 PIE 改回文件名重进恢复。
   - 若 PIE 出现任何异常，可先做此 A/B 快速隔离是权重数据还是加载器/其它补丁导致。

### 3.3 建议记录证据

- 日志片段（`WEIGHT_OVERRIDE applied/rejected/absent`、`attached ...`、`UPDATE_MODE`（若合并））。
- 截图/短视频：静止近景（右前/正/左侧）、E 同行跑向主角连拍（至少 2 个完整步幅）、W 随行/转向/停步、重进 PIE 后首帧。
- 帧时/帧率记录（对比基线或现有 review 报告）。
- 与离线证据对照：`Reports/Evidence/compare_following_run_b_front.png`（离线基线/修复）与实机同姿态；记录实机是否与离线一致，如有偏差（角度、LOD、材质、动画相位）回填到本 Stage 报告/后续修正。

## 4. 回退

### 4.1 完整回退（源 + 数据）

```powershell
# 若 PIE 运行中，先用官方工具停止 PIE（不要重启/关闭编辑器）
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\install_bo_garmentfit.py --restore-backup Stage\Characters\BoGarmentFit\Backups\<时间戳>
# 可选预演：加 --dry-run 只打印将恢复/删除的文件
```

- 恢复 `Source/ThreeBody/ThreeBodyBoWardrobe.inl` 到安装前字节（基线或 CompanionFlow 候选），删除新增的 `Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin`（若安装前已有旧文件则还原）。
- 回退后需要按既有流程再做一次 Live Coding（让编辑器去掉加载器代码）；若只是暂时恢复旧外观，可保留加载器仅移除/改名 `.bin`（重进 PIE 即回退权重，无需编译）。
- 备份目录保留不清理，作为可追溯证据。

### 4.2 CompanionFlow 回退

按 `Stage/Animation/CompanionFlow/Docs/MERGE_RUNBOOK.md` 执行；因两者改动文件仅 `ThreeBodyBoWardrobe.inl` 有交集且备份独立，建议回退本项后再回退 CompanionFlow（或使用 CompanionFlow 的 `--restore-backup` 恢复其基线后，本项数据文件仍在但加载器代码随源文件恢复而消失，无副作用）。

## 5. 已知边界（必须随实机结果一并回填）

1. 本阶段**未实机验证**：LBS 离线回放与 Blender 渲染不能替代 PIE 中的真实动画/材质/双面布/阴影/LOD/帧时；加载器 C++ 未在本阶段编译，首次 Live Coding 可能暴露头文件/符号细节问题（静态核对了 `Misc/FileHelper.h`、`Misc/Paths.h`、`FMemory::Memcmp`、`FString::Printf` 等既有 API）。
2. 验证姿态仅 5 个真实抓取（idle/spawn、before_talk、run_a、run_b、after_walk_moving）+ 6 个插值过渡；**未覆盖**右腿前摆半周期（镜像预期同样受控）、左右横移/后退/急转、停步瞬间、长时间随机漫游、蹲伏/受击/其它动作；也未使用 CompanionFlow 的 9 条 BlendSpace 样本逐一渲染。若 PIE 发现新姿态穿模，可基于同一生成器加入实测抓取姿态或调整权重参数（见 `Docs/IMPLEMENTATION.md` §5）。
3. 离线姿态回放仅含抓取的 22 根主骨；`ball/toe` 等未抓取骨按参考 local 补全；运行时它们是真实动画值，但本方案长袍权重不包含 `ball/foot/toe`，故裙摆行为不受其影响；靴/裹腿/脚仍按原样跟随身体，未改动。
4. LBS 非布料：极端折叠处可能有自穿插/折痕/下摆内面可见；三角相交计数未单调下降（见 `Docs/ROOT_CAUSE.md` §3），判断以可见皮肤外露为准，实机需目检确认观感。
5. 静止正面开衩露肤幅度较旧版减少（旧版含 z 66–92cm 连续布面被放出的上大腿）；开衩几何与右侧可见性保留。若美术要求更大静止露肤，属权重调参取舍，不应通过隐藏/删除衣片或身体实现。
6. 未启用身体隐藏面片：引擎既有隐藏面片是构建期几何移除，LOD1 已移除躯干/髋；烘焙皮肤材质无运行时 `HideMask` 参数；若后续 PIE 出现新的“固定被布覆盖皮肤区”外露，需另案评估（涉及新资产/材质改动，超出本次最小补丁）。
7. 数据文件位于 `Content/` 非 `.uasset` 原始数据：编辑器/PIE 可由 `FPaths::ProjectContentDir()` 读取；若未来打包发行（Cook/Stage），需将该文件加入非资产 staging 规则或迁入可打包数据包（本项目当前为常驻编辑器 PIE 运行，不涉及打包；本阶段未改 Config/打包规则）。
