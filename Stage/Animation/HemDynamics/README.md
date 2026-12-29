# Stage/Animation/HemDynamics · 行旅者 ChaosCloth 长袍下摆运行时调优（离线准备，待合并/实机验证）

> 独占目录：`Stage/Animation/HemDynamics/`。**本阶段只做离线准备与离线校验**：未启动/操作 UE，未使用 UE MCP，未运行 PIE，未编译或 Live Coding，未打开任何独立窗口，未修改 `Source/`、`Content/`、`Script/`、`Config/`、`Tools/`、`Stage/Animation/SkirtAudit/` 或 `ThreeBody.uproject`，未碰其它会话、系统、凭据，未上传/付费，未 git 清理/提交。
> 核心性质：**每实例、非反射、零新链接依赖的 ChaosCloth 运行时交互器调优**。默认档 `balanced`（零风阻/升力 + 点阻尼 0.12 + 迭代 1）等于另一执行者已在常驻编辑器 fresh-PIE 实测通过、截图无上翻的方案；本阶段把它做成可由 JSON 分档、可回退、可验证的工程模块。

## 1. 结论（TL;DR）

| 项 | 内容 |
|---|---|
| 原包为何上翻 | `SK_Guard` 内嵌 `Wuxia_Clothing` 的 `Drag/Lift` 有效均为 Low=0.035（无权重图），跑动时相对气流沿裙面法线产生约 0.20g（435cm/s）/ 0.69g（810cm/s）的升力（按真实 1.076m² / 0.376kg 网格与 UE5.9 公式估算），轻质外裙被吹翻；`tune_wind0` 截图中上翻消失，证据链闭合 |
| 30fps 实际参数 | UE5.9 `SolverFrequency=60Hz`、`Iterations=Round(60*dt*IterationCount)`：原包 30fps 实际 **4 次迭代**（`8.43ms`）；设为 1 后实际 **2 次**（`5.60ms`，-33.6%），`substeps=1` 未变，30fps 帧时仍为 `33.34ms/29.99fps` |
| 推荐默认 | sidecar `Content/Data/threebody-hem-dynamics.json` 的 `preset: "balanced"`：`SetWind` 四向 Drag/Lift 均置 0 + `SetDamping(0.12, 0)` + `SetNumIterations(1)`；其余原包参数（CCD=true、厚度 3cm、AnimDrive 0.4、速度缩放 0.75、重力 1）保持不变 |
| 接入方式 | 新增 `Source/ThreeBody/ThreeBodyHemDynamics.inl` + sidecar JSON；`ThreeBodyHeroGuardPass.inl` 仅加 **1 行 include + 1 行 `ThreeBodyHemDynamics::Apply(Body);`**（一次函数调用点，不改任何 UCLASS/USTRUCT/持久布局，不改 `FHeroImpl` 成员，不加静态状态/UObject 持有） |
| 插件/重启风险 | 已确认现用 `UnrealEditor-ThreeBody.dll` 只链接 `Engine/Core/CoreUObject` 等，**未链接** `ChaosCloth.lib` / `ClothingSystemRuntimeInterface.lib`；因此模块不改 `Build.cs`、不直接调用未链接符号，通过 UE 自带 `FindFunction` + `ProcessEvent` 调用 BlueprintCallable 交互器方法，失败只记日志不崩溃（Python 工具可独立运行时调参） |
| 分档 | `asset_default`（回退原包）/ `minimal`（仅零风）/ `balanced`（**推荐默认，fresh-PIE 已验证**）/ `fast`（balanced + 关 CCD，仅同会话观察，需 fresh-PIE 复核）/ `robust`（2 子步+4.5cm 厚度+摩擦+AnimDrive 增强，后续动捕候选，**未验证**） |
| 真实穿透度量 | 已内置可选 `Sample()` 钩子（默认不合并、默认 inert）：开启诊断时低开销逐帧读取 `GetCurrentClothingData_GameThread()`，将粒子经 `Data->Transform` 转世界后与 `PHYS_Guard` 4 条腿胶囊求有符号距离，写 `Saved/HemDynamics/hem_cloth_diag.ndjson`，配套 `hem_diag.py` 输出最大穿透/逐腿统计 |
| 已验证/未验证 | 离线：**49/49 PASS**（真实资产/胶囊/风阻量级/30fps 公式/既有实机证据/补丁最小性/安装器沙箱/工具自测/控制文件哈希）。**未验证**：合并后的 C++ 在 UE 内编译与首次运行、反射调用结果的实机日志、`fast`/`robust` fresh-PIE、真实布粒子穿透数值、4GB 显存；均需后续常驻编辑器会话执行，本阶段不声称实机通过 |

## 2. 交付文件（全部位于 `Stage/Animation/HemDynamics/`）

| 文件 | 合并后位置 | 作用 |
|---|---|---|
| `Source/ThreeBody/ThreeBodyHemDynamics.inl` | 同路径新增 | 独立非反射模块：JSON 读取/clamp、`ProcessEvent` 反射调用 interactor、`Apply(Body)`、可选诊断 `Sample()` |
| `Content/Data/threebody-hem-dynamics.json` | 同路径新增 | 分档参数 sidecar（`asset_default/minimal/balanced/fast/robust`、`preset`、`diagnostics.enable`） |
| `Patches/01_hemdynamics_core.patch` | — | 核心最小 diff：新增 inl + 新增 JSON + `ThreeBodyHeroGuardPass.inl` 2 行；`git apply --check` 已过 |
| `Patches/02_hemdynamics_diag_optional.patch` | — | 可选诊断 diff：`Update()` 末尾再加 1 行 `Sample()`；默认不装 |
| `Tools/HemDynamics/install_hemdynamics.py` | 可选复制到 `Tools/HemDynamics/`（本阶段未复制） | 增量安装器：默认 dry-run、哈希备份、冲突拒绝、幂等、`--with-diagnostics`、`--restore-backup`；沙箱测试通过 |
| `Tools/HemDynamics/hemdynamics_rt.py` | 同左（运行期工具可放 stage 运行） | 常驻编辑器官方 MCP 只读 inspect / 临时 `--apply` preset / 离线 `--list-presets`/`--print-calls`/`--self-test`；**不启动/停止 PIE** |
| `Tools/HemDynamics/hem_diag.py` | 同左 | 离线分析诊断 NDJSON；同时支持 `--self-test` |
| `Tools/HemDynamics/verify_hemdynamics.py` | — | 主离线验证器，刷新 `Docs/OFFLINE_EVIDENCE.json` 与 `Docs/OFFLINE_REPORT.json`；当前 **49/49 PASS** |
| `Docs/HEM_DYNAMICS.md` | 可选复制到 `docs/UE5/` | 完整技术报告：UE5.9 源码结论、根因证据、30fps 参数、档位、验证与回退 |
| `Docs/OFFLINE_EVIDENCE.json` | 不安装 | 真实资产解析、胶囊 local 常量、风阻量级、30fps 表、既有 LocomotionQA 证据 |
| `Docs/OFFLINE_REPORT.json` | 不安装 | 最近一次离线验证 49 项检查完整结果 |
| `Baseline/control_hashes.json` | 不安装 | 本阶段开工时 12 个控制/资产文件的 SHA-256 基线（校验未触碰现用目录） |
| `README.md` | 不安装 | 本文件 |

## 3. 合并（由后续集成会话执行；本阶段未执行）

```powershell
cd E:\Projects\ThreeBody

# 0) 离线复核（只读现用目录，仅刷新 Stage/Animation/HemDynamics/Docs/OFFLINE_*.json）
python Stage\Animation\HemDynamics\Tools\HemDynamics\verify_hemdynamics.py

# 1A) 推荐：先 dry-run 看计划（不写任何文件）
python Stage\Animation\HemDynamics\Tools\HemDynamics\install_hemdynamics.py --dry-run
# 正式安装（自动备份到 Stage\Animation\HemDynamics\Backups\<时间戳>\）
python Stage\Animation\HemDynamics\Tools\HemDynamics\install_hemdynamics.py --apply

# 1B) 或手动补丁（全部 --check 通过后再 apply）
git apply --check Stage\Animation\HemDynamics\Patches\01_hemdynamics_core.patch
git apply Stage\Animation\HemDynamics\Patches\01_hemdynamics_core.patch
```

合并后：
1. 由常驻编辑器会话按现有流程做**一次**编译/Live Coding（不新增 `.cpp`/`Build.cs` 依赖；`.inl` 由已有 `ThreeBodyHeroAppearance.cpp` 包含），**不要重启/关闭编辑器**。
   - **与动捕会话（Stage/Animation/GaitStudio）合并顺序**：建议先安装/合并 GaitStudio 候选，再运行本安装器（锚点式加 2 行、保留 GaitStudio 改动）；离线验证器已确认 GaitStudio 候选里本包 3 个锚点各唯一存在且无 hunk 重叠。
2. 退出并重新进入 PIE；查看日志：`HEM_DYN_CFG preset=balanced source=json ...`、`HEM_DYN_APPLY preset=balanced ... applied=3 failed=0 iterations_req=1 effective_iterations_30fps=2`；用 `hemdynamics_rt.py --expected-pid <PID> --inspect` 核对 `num_cloths=1 / kinematic=481 / dynamic=1871 / num_iterations=2 / num_substeps=1`。
3. 跑既有 `Tools/LocomotionQA/locomotion_qa.py --expected-pid <PID> --tag hem_balanced`（不修改该工具）确认 58/58 与截图；再用 `hemdynamics_rt.py --apply ... --inspect` 做档位 A/B。
4. 之后改档/回退**只需改 sidecar JSON 的 `preset` 或 `enabled`，退出重进 PIE**，无需重新编译或重启编辑器。

> 回退：`preset` 改为 `"asset_default"`（或 `"enabled": false`）后重进 PIE 即回到原包参数；或 `python Stage\Animation\HemDynamics\Tools\HemDynamics\install_hemdynamics.py --restore-backup Stage\Animation\HemDynamics\Backups\<时间戳>`；或 `git apply -R` 逆序撤销补丁。不要用“删除 sidecar JSON”来回退——文件缺失时模块会安全回退到内置 `balanced`。

## 4. 诊断穿透度量（可选，短时使用）

1. 合并核心补丁后，再应用可选诊断补丁（或安装时加 `--with-diagnostics`）：
   ```powershell
   git apply --check Stage\Animation\HemDynamics\Patches\02_hemdynamics_diag_optional.patch
   git apply Stage\Animation\HemDynamics\Patches\02_hemdynamics_diag_optional.patch
   ```
2. 将 sidecar 的 `diagnostics.enable` 改为 `true`（会设置 `Body->bWaitForParallelClothTask = true`，只在诊断期间开；会略增 game-thread 等待），重进 PIE；运行走/跑/冲刺短片。
3. 离线分析（本阶段未运行 UE，故当前无真实 NDJSON）：
   ```powershell
   python Stage\Animation\HemDynamics\Tools\HemDynamics\hem_diag.py Saved\HemDynamics\hem_cloth_diag.ndjson --out Stage\Animation\HemDynamics\Docs\DIAG_REPORT.json
   ```
   输出 `worst_depth_cm / frames_with_penetration_lt_0 / per_leg_max_inside_particles` 等，与截图对照。测完把 `diagnostics.enable` 改回 `false`（最好以后移除可选诊断调用）。
4. 指标语义：物理布料粒子到 `PHYS_Guard` 4 条腿胶囊表面的有符号距离（负=进入胶囊）；不是渲染三角面与裤子的精确相交，也不含 pelvis 胶囊，需与截图/视觉共同判定。

> 注意纠正：`Stage/Animation/SkirtAudit/Docs/CLOTH_DIAG_DRAFT.md` 误写 `FClothSimulData::Positions` 为世界空间。UE5.9 `ChaosClothingSimulation.cpp::AppendSimulationData()` 实际将其变换到 reference bone（pelvis）局部空间；本模块用 `Data->Transform.TransformPosition(Pos)` 转回世界。

## 5. 离线校验状态与边界

- **已执行（全部离线，49/49 PASS，见 `Docs/OFFLINE_REPORT.json`）**：基线/控制文件哈希一致；sidecar schema/档位/范围/禁用项检查；模块无反射类型/静态状态/未链接直接调用，括号平衡；补丁最小性（核心 2 行 + 2 新文件）与 `git apply --check`；真实 `SK_Guard/PHYS_Guard` 解析（2352 点/4400 三角/1.076m²/0.376kg/胶囊 local 常量误差 <1e-6cm/静止净空 +1.90cm 0 穿入/风阻量级/配置值）；30fps 公式与实测迭代对照；既有 5 组 LocomotionQA 证据解析；`hem_diag.py --self-test`、`hemdynamics_rt.py --self-test`；安装器沙箱（dry-run/apply/幂等/restore/diagnostics/冲突拒绝）。
- **未执行（不得声称已实机通过）**：合并后 UE 编译/Live Coding、模块首次运行日志、反射调用在 UE 中的实际返回值、`fast`/`robust` fresh-PIE、真实布粒子诊断 NDJSON、4GB 显存/显存占用实测、后续动捕动作。当前“实机证据”是另一执行者在常驻编辑器上通过**运行时 Python interactor**得到的临时参数结果，不是本模块 C++ 的运行结果。
