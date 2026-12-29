# CourtCast · UE 5.9 导入 / 合入 / 实机验收 / 回滚清单

> **重要边界**：本文件描述的是**后续有权限会话**在**同一个常驻 UE 编辑器 PID 11876** 内执行的精确清单。`Stage/Characters/CourtCast` 本阶段**没有**执行下列任何 UE/导入/编译/PIE 操作，也没有调用编辑器 MCP/桌面/进程控制；所有实机结论均待后续验收。执行时必须遵守根目录 `AGENTS.md`：不启动第二个编辑器/独立游戏/Standalone，不关闭/重启/结束 `UnrealEditor`，用户正在操作时不打断，仅 Selected Viewport PIE，收尾只停止自己启动的 PIE 并保持原编辑器常驻，不 `git commit/clean`。

## 0. 产物与预期哈希（合入前先核对）

| 文件 | 当前 SHA-256（前 16 位） | 说明 |
|---|---|---|
| `Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.bundle.json` | `6772466e693fbf9a` | 拉绳循环 bundle（完整值见 `.bundle.sha256`） |
| `Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.bundle.sha256` | — | 首字段即 bundle sha256 |
| `Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.validation.json` | 以文件为准 | 离线 Blender 指标，非引擎结果 |
| `Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.fbx` | 以文件为准 | 1,254,476 B（本次生成） |
| `Stage/Characters/CourtCast/Overlay/Source/ThreeBody/ThreeBodyCourtCast.inl` | `2e5d44a74d52b58c` | 新增运行时 inl（纯 ASCII，无反射） |
| `Stage/Characters/CourtCast/Overlay/Source/ThreeBody/ThreeBodyWorldDirector.cpp` | `abb3453bc0cb196f` | 相对基线 13 行 diff |
| `Stage/Characters/CourtCast/Baseline/Source/ThreeBody/ThreeBodyWorldDirector.cpp` | `c993cd7bdef39ed9` | 基线备份（合入前应核对正式文件仍是此哈希） |
| `Stage/Characters/CourtCast/Patches/CourtCast_combined.patch` | `1600ef259aa7c80b` | 已沙箱 apply/回滚演练 |
| `Stage/Characters/CourtCast/Selection/source_manifest.json` | 以文件为准 | 资产来源/权属/依赖/实际用途/哈希 |

> 若正式 `Source/ThreeBody/ThreeBodyWorldDirector.cpp` 的当前哈希已不等于基线 `c993cd7b…`，说明其它会话/用户已改动，**停止并人工合并**，不要覆盖。所有备份/日志/临时文件仍只写到 `Stage/Characters/CourtCast/` 下。

---

## 1. 前置检查（只读 / 不操作 UE 进程）

1. 宿主 shell 离线自检（不触碰 UE）：
   ```powershell
   cd E:\Projects\ThreeBody
   python -X utf8 Stage\Characters\CourtCast\Tools\verify_offline.py
   ```
   预期 `CourtCast offline verify: PASS 65/65`，并生成/更新 `Stage/Characters/CourtCast/Reports/offline_verify.json`。
2. 进程身份/状态只允许用既有 `Tools/ResidentReview` 或官方 MCP 核实（**不要**用 PowerShell 枚举/杀进程，**不要**执行 `OpenEditor.ps1`）。由后续调度者在空闲时确认：
   ```powershell
   python -B Tools\ResidentReview\status.py --expected-pid 11876
   ```
   要求 `PID=11876`、`pie_running=False`（或先按既有规则由用户/调度者优雅停止自己之前的 PIE；不要打断用户正在操作的 PIE）、同一工程/引擎版本。
3. 正式文件未变更自基线：
   ```powershell
   Get-FileHash Source\ThreeBody\ThreeBodyWorldDirector.cpp -Algorithm SHA256
   Test-Path Source\ThreeBody\ThreeBodyCourtCast.inl   # 应为 False
   ```
   若 cpp 哈希不是 `c993cd7b…` 或新 inl 已存在，停止，人工合并。

---

## 2. 低开销导入 `CC_RopePull_Loop`（后续在常驻 UE 内执行，本阶段未执行）

程序：`Stage/Characters/CourtCast/Tools/ue_import_ropepull.py`（默认 `preflight`，`apply` 必须显式 `CC_MODE=apply`）。**只能在已运行的常驻 UE 5.9 Python 环境（官方 MCP Python 工具）中执行**；不要从系统 Python/shell 运行（无 `unreal` 模块会报错），不要为此启动任何进程/编辑器。

### 2.1 精确清单
- 输入 bundle：`Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.bundle.json`（校验 `.sha256`；93 骨 = 91 raw + 2 virtual；121 keys / 120 帧 / 30fps / 4.0s）。
- 读取且仅读取已存在管线资产：
  - `/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin`（源骨架，已存在）
  - `/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin`（源网格）
  - `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Manny_Simple`（目标网格）
  - `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin`（目标骨架）
  - `/Game/Guard/MotionTransfer/Rigs/RTG_UEFN_to_Manny`（既有重定向器）
- 只创建（均位于 `/Game/Guard/CourtCast/`）：
  - 临时干净源 AnimSequence：`/Game/Guard/CourtCast/_Src/RopePull_Loop`（UEFN 骨架）
  - 目标输出 AnimSequence：`/Game/Guard/CourtCast/Anims/CC_RopePull_Loop`（`SK_Mannequin` 骨架，`CC_` 前缀由 retarget batch 生成）
- 输出后处理：删除 notify tracks、删除 `root` 骨动画轨、`bEnableRootMotion=false`、`bForceRootLock=true`、RootMotionRootLock=`ZERO`。
- 验证：输出 120 帧/4.0s、无 root track、无 notify、0 条 float curve、root 姿态 max abs <0.1cm；目标骨架手高 70–130cm（排除 T-pose：双手横向间距 ≤45cm）、foot z<25cm、pelvis 55–115cm；峰值帧相对 0 帧 `hand_l.y` 后移 < -3cm、`pelvis.y` 后移 < -2cm（证明拉绳行程经过二级重定向保留）。
- 清理：验证通过后删除自己创建的 `_Src/RopePull_Loop`（`CC_KEEP_SOURCE=1` 可保留临时源）；任何一步失败时保留 ledger 供 `cleanup` 模式精确删除自己创建的资产。
- 报告/台账（写入 Stage/Characters/CourtCast/Reports，不写工程正式源码/配置）：
  - `ue_import_preflight_<tag>.json`
  - `ue_import_apply_<tag>.json`
  - `ue_import_ledger_<tag>.json`

### 2.2 官方 MCP Python 工具内执行方式（后续会话）
在官方常驻编辑器 Python 工具中执行（`__name__` 设为非 `__main__`，显式调用 `run(mode)`；不要用 shell 执行）：

```python
import os, pathlib
p = r"E:/Projects/ThreeBody/Stage/Characters/CourtCast/Tools/ue_import_ropepull.py"
ns = {"__name__": "courtcast_import", "__file__": p}
exec(compile(open(p, encoding="utf-8").read(), p, "exec"), ns)

# 1) 只读预检：确认 ok=True，无 collisions，retargeter validation is_ready=True
os.environ["CC_MODE"] = "preflight"
pre = ns["run"]("preflight")
print(pre.get("ok"), pre.get("errors"))

# 2) 仅在预检通过且用户已授权后执行一次 apply
if pre.get("ok"):
    os.environ["CC_MODE"] = "apply"
    res = ns["run"]("apply")
    print(res.get("ok"), res.get("errors"), res.get("report_path"))
```

成功判据：
- 控制台出现 `CourtCast_SOURCE_OK pkg=/Game/Guard/CourtCast/_Src/RopePull_Loop`、`CourtCast_OUTPUT_OK pkg=/Game/Guard/CourtCast/Anims/CC_RopePull_Loop frames=120 len=4.0`、`CourtCast_SOURCE_CLEANUP ok=1`、`CourtCast_IMPORT_APPLY ok=True`。
- `Content/Guard/CourtCast/Anims/CC_RopePull_Loop.uasset` 生成；`Content/Guard/CourtCast/_Src/RopePull_Loop.uasset` 已删除（除非 `CC_KEEP_SOURCE=1`）。
- 磁盘仅新增 `/Game/Guard/CourtCast/Anims/CC_RopePull_Loop.uasset`（及可能空目录 `_Src`）；既有 `/Game/Guard` 其它资产未改动。
- 若 apply 失败/需回退导入资产：设置 `CC_MODE=cleanup`、`CC_LEDGER=<上一步 ledger 绝对路径>`，用同一脚本 `run("cleanup")`；它只删除 ledger 中 `owned=True` 且位于 `/Game/Guard/CourtCast/` 的资产。

---

## 3. 最小补丁合入（带备份；本阶段未执行）

```powershell
cd E:\Projects\ThreeBody
# 0) 再次确认正式基线未变
(Get-FileHash Source\ThreeBody\ThreeBodyWorldDirector.cpp -Algorithm SHA256).Hash
Test-Path Source\ThreeBody\ThreeBodyCourtCast.inl   # 必须 False

# 1) 合入前备份（只写 Stage/Characters/CourtCast/Backups）
$ts = Get-Date -Format yyyyMMdd_HHmmss
$bk = "Stage\Characters\CourtCast\Backups\$ts"
New-Item -ItemType Directory -Path $bk -Force | Out-Null
Copy-Item Source\ThreeBody\ThreeBodyWorldDirector.cpp "$bk\ThreeBodyWorldDirector.cpp"
Get-FileHash Source\ThreeBody\ThreeBodyWorldDirector.cpp -Algorithm SHA256 | Out-File "$bk\ThreeBodyWorldDirector.cpp.sha256"

# 2) 干跑与合入
git apply --check Stage\Characters\CourtCast\Patches\CourtCast_combined.patch
git apply         Stage\Characters\CourtCast\Patches\CourtCast_combined.patch
Get-FileHash Source\ThreeBody\ThreeBodyWorldDirector.cpp, Source\ThreeBody\ThreeBodyCourtCast.inl -Algorithm SHA256
```

期望哈希：cpp=`abb3453bc0cb196fa68a624bcae334a1760a9cc6ffd213bed9e15edef1a1c014`，inl=`2e5d44a74d52b58c89206caf976d48a41868b1ec0c237a5c77bbfedcc5ec2bce`。随后由后续调度者在常驻 PID 11876 非 PIE 时用既有官方 Live Coding 流程热编译（本阶段不执行、不重启编辑器、不启动独立进程）；补丁无反射/头文件/`Build.cs` 改动，Live Coding 兼容。若编译失败：立即按第 6 节回滚补丁并再次热编译，保留失败日志到 Stage/Characters/CourtCast/Reports。

---

## 4. 实机验收清单（后续 Selected Viewport PIE；不在本阶段执行）

### 4.1 加载/结构日志（`Saved/Logs/ThreeBody.log`，只读）
1. 无资产时（仅合入补丁、未导入动画）：靠近拉绳区应看到真实 `SK_Guard` 守兵待机（非旧几何），并有 `ThreeBodyCourtCast: ROPE_ANIM_MISSING ... fallback=...MM_Idle`；导入后该警告必须消失。
2. 导入并合入后：
   - `ThreeBodyCourtCast: LOAD_SHARED ... loaded=1 ... rope_custom=1 ... body_lods=1 ...`（仅一次；含 `body_slots=(...)`、`head_slots=(keep=...,micro=...)`）。
   - `STATION_BUILT` ×7（含 `guards=4 mother=1 followers=3 grooms=0`、每站 `rope_lat_cm=(...)`/`rope_h_delta_cm=(...)`）。
   - `PULLERS_BUILT placed=28 built=28 stations=7/7 mothers=7 followers=21 source_anim_components=7 grooms_pullers=0 cloth_sim=0 morph_updates=0 shared_assets=1`。
   - `WAREHOUSE_BUILT ... grooms=2 ... head_slots=all body_mats=original cloth_sim=0 anim=idle`（单人完整外观；如 Groom 类缺失会明确警告）。
   - `FULL_ROSTER pullers=28 warehouse=1 total=29 real_sk_guard_meshes=1 shared=1`。
   - 靠近时 `STATION_ACTIVE`、`WAREHOUSE_ACTIVE`；远离时隐藏/停 tick；再次进入重新激活。
   - 无 `LOAD_INCOMPLETE`、无 `STATION_SKIP`、无 `WAREHOUSE_SKIP`。
3. 未靠近拉绳区/干仓（A–B 远处）：应出现一次 `DEFERRED cluster_dist... assets_loaded=0` 且无任何 `LOAD_SHARED`/组件绘制；靠近才加载。
4. 退出/重进 PIE：应看到 `RELEASE destroy=... world_cleanup=...`；重建世界再次正常加载，无跨世界引用/崩溃/残影。

### 4.2 画面验收（远 / 中 / 近，仅 Selected Viewport PIE + 官方截图）
- **拉绳 7 站 × 4 人**：全部为真实带甲人物（非胶囊/锥体/球拼人）；沿既有绳线排布；前手托绳、后手压绳，手位在绳轴附近（≈1.05m）；动作呈“蓄势→后倾拉→保持→放松”，与巨摆极值节拍同步；7 站间存在轻微错拍/相位差（非机械齐步，也非完全杂乱）；无 T-pose、无滑步、无穿地。
- **远/中景**：站外仍有完整人形轮廓与衣甲材质，无假人；不出现 28 套重 Groom/布料导致的帧率崩塌。
- **近景**：手/腕与绳的高度、朝向正确（离线目标绳轴 105cm、半径 3.4cm；若地形导致 `rope_h_delta_cm` 偏差过大或重定向后手位偏差，见 4.4 调整，不靠运行时假姿势掩盖）。
- **干仓守兵 1 人**：位置仍为 `(502,-265)` 原根/朝向；完整真实守兵 + 双 Groom 关闭模拟 + 原色材质 + 待机；不是旧 Style 2、不抢玩家/洞门资产。
- **洞门守兵 2 人**：仍由既有 GuardPass01 真实守兵提供（`GuardGateL/R`、G 预览照常），不得出现第 3/4 个重复守兵；`ThreeBodyCourtCast` 不创建洞门守兵。
- **纣王 / 文王 / Bo / 玩家**：纣王旧 Style 2 坐标/外观未变；文王与 Bo 未变；玩家（HeroNext）发式、成品材质、布料、兜帽/皮卷配件未变；拉绳队无 Groom、土褐调色衣甲与玩家形成区分。
- **巨摆/绳/滑轮**：位置、数量、摆动相位与既有行为一致；仅守兵视觉对齐绳线，装置结构未改。

### 4.3 性能验收（4GB 显存 / 32GB 内存 / LowSpec，用官方 MCP Perf/Stats 工具，后续会话）
- 记录位置：拉绳区集群中心、第 0/3/6 站近景、干仓近景、A–B 远处基线；每处用官方 `PerfToolset.StatsToolset.GetFrameTimings` 30+ 样本，记录 frameMs P50/P95、gameThread、render、GPU、WorkingSet/显存。
- 预期：A–B 远处 0 加载/0 draw（仅一次 deferred 日志）；拉绳区同时激活 1–3 个站（4–12 人可见），而非 28 人全开；7 个源动画 + 21 个 LeaderPose 跟随者；拉绳队 0 Groom/0 布料/0 Morph；干仓单人 2 Groom（模拟关/无投影）。
- 建议门槛（实际数据为准，不伪报）：30 FPS 限制下 P50/P95 尽量保持 33.33ms；GPU P95 不高于本机基线（GuardPass01 历史记录 GPU P95 ≈8.3–8.7ms，仅作参考）；无持续 >33.3ms 的帧；首次进入按需加载允许一次性卡顿（DDC 已热时显著更小）；不得因 28 人导致显存溢出或 WorkingSet 失控。
- 若 P95 超标：优先降低 `kStationActiveRadiusCm`（如 10000→8000）或每站激活数（已按站整体隐藏），检查阴影/材质段；不要改为旧几何或缩放假人；如需更低真实 LOD，后续在 DCC/UE 生成真实减面 LOD 资产（`SK_Guard` 原包仅 LOD0）。

### 4.4 若手/绳有偏差（后续迭代，不改正式文件直至再验证）
- 先看每站 `rope_lat_cm` 与 `rope_h_delta_cm` 日志：横向由 `ComputeRopeAlignmentCm` 自动对齐，高度固定 105cm 对应绳视觉高度 1.02–1.12m 随地形变化。
- 调高度/手位：修改 `Stage/Characters/CourtCast/Tools/build_ropepull_animation.py` 的 `rope_z`、`palm_y_l/r`、腕/掌偏移等，重跑 Blender（CPU 后台）→ 更新 bundle sha256 → 重跑 `verify_offline.py` → 用导入脚本重新导入（先 cleanup 旧 `CC_RopePull_Loop` 或递增资产名并同步 `kRopeAnimPath`）→ PIE 复验。不要用运行时硬编码改姿态/手 IK。
- 若用户后续选择 Fab 免费 `Free Sample Animation Set` 拉绳动作：需用户自行通过官方 Fab 流程零元加库并确认许可，再导入为 SK_Mannequin 兼容资产，替换 `kRopeAnimPath`/重新生成补丁；本阶段未获取、未使用该包。

---

## 5. 数据/资产验收补充
- `/Game/Guard/CourtCast/Anims/CC_RopePull_Loop`：满足 4.0s/120 帧/30fps、`SK_Mannequin` 骨架、rootless/forced ZERO lock、无 notify、无 float curve、无 root track；命名/路径与运行时 `kRopeAnimPath` 完全一致（`/Game/Guard/CourtCast/Anims/CC_RopePull_Loop.CC_RopePull_Loop`）。
- `/Game/Guard/CourtCast/_Src/RopePull_Loop` 不应残留（除非显式 `CC_KEEP_SOURCE=1`）。
- 既有 `/Game/Guard` 其他资产、`ABP_Guard`、`RTG_Guard`、`IK_Guard`、`SK_Guard`、`SK_Guard_Head` 哈希/尺寸不变。

---

## 6. 回滚步骤（任一步失败或用户要求撤回）

### 6.1 补丁回滚（恢复正式源码）
```powershell
cd E:\Projects\ThreeBody
git apply --check -R Stage\Characters\CourtCast\Patches\CourtCast_combined.patch
git apply         -R Stage\Characters\CourtCast\Patches\CourtCast_combined.patch
# 或：从 Stage\Characters\CourtCast\Backups\<时间戳>\ThreeBodyWorldDirector.cpp 复制回正式路径，
#     并仅删除本任务新增的 Source\ThreeBody\ThreeBodyCourtCast.inl
Get-FileHash Source\ThreeBody\ThreeBodyWorldDirector.cpp -Algorithm SHA256   # 应回到 c993cd7b...
Test-Path Source\ThreeBody\ThreeBodyCourtCast.inl   # 应 False
```
随后由后续会话在常驻 PID 11876 非 PIE 时热编译恢复；不重启编辑器、不触碰用户其它改动。

### 6.2 导入资产回滚（只删自己创建的 `/Game/Guard/CourtCast/`）
在常驻 UE Python 工具中：
```python
import os
os.environ["CC_MODE"] = "cleanup"
os.environ["CC_LEDGER"] = r"E:/Projects/ThreeBody/Stage/Characters/CourtCast/Reports/ue_import_ledger_<tag>.json"
ns = {"__name__": "courtcast_import", "__file__": r"E:/Projects/ThreeBody/Stage/Characters/CourtCast/Tools/ue_import_ropepull.py"}
exec(compile(open(ns["__file__"], encoding="utf-8").read(), ns["__file__"], "exec"), ns)
print(ns["run"]("cleanup"))
```
或经官方 API 仅删除自己创建的 `CC_RopePull_Loop` 与 `_Src/RopePull_Loop`；**绝不删除** `/Game/Guard` 其它既有资产。也可只回滚资产不回滚补丁：补丁会退回 `ROPE_ANIM_MISSING` + `MM_Idle` 真实守兵待机（非旧几何）。
