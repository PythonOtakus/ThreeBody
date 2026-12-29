# Stage/Characters/BoGarmentFit · 追随者 MetaHuman Bo 走跑长袍下摆/膝腿区穿模修复（Blender 数据传递 + 专属权重覆写数据）

> **严格离线暂存阶段**：本目录是唯一写入范围。**未**启动/操作/关闭 UE，**未**使用 UE MCP，**未**编译或 Live Coding，**未**进入 PIE，**未**触碰常驻编辑器/其它会话，**未**修改现用 `Source/`、`Content/`、`Config/`、`Tools/`、`Stage/Animation/CompanionFlow/` 或原资产。
> 全部“实机/画面”结论均为**离线 LBS 回放 + 真实抓取姿态 + Blender CPU 渲染**，**不是实机通过结论**；最终以调度会话在常驻编辑器的 PIE 验收为准（见 [`Docs/MERGE_RUNBOOK.md`](Docs/MERGE_RUNBOOK.md)）。

## 1. 结论摘要

| 项 | 内容 |
|---|---|
| 真实问题 | `Source/ThreeBody/ThreeBodyBoWardrobeData.inl` 中长袍下摆/裙身仅用 `pelvis + spine_01 + thigh_l/R` 对称线性混合，几乎不含小腿权重（z<60cm：pelvis 32.6% / thigh_l 27.8% / thigh_r 28.8% / calf+foot 0%）；跑步抬膝时大腿/膝从长袍前片穿出（`Saved/ResidentReview/bo_fit_20261222/final_run2_reentry_13_following_run_b_hud.png` 右侧裸腿） |
| 修复方式 | **真实 Bo 身体 LOD1 腿部蒙皮 → Blender 原生 DataTransfer（顶点组、`POLYINTERP_NEAREST`）→ 现有 `Robe_Body` 网格**；再做 2 次网格平滑、z 84–100cm 腰部渐变回原权重、下摆破边/补丁/缝线按长袍表面重心插值绑定、top-4/255 量化 |
| 只改数据 | 只替换 1,308 个既有顶点的**关节槽+权重字节**（长袍主体 1,008 + 下摆饰片 300；z ≤ 97.5cm）；顶点位置/法线/UV/顶点色/三角形/77 关节槽全部逐字节不变；默认服装/脸/骨架/骨数/绑定布局不变；`BO_FIT_FINAL` 的 `SkinM[S] = InvRefM[B] * Pose[B].ToMatrixWithScale();` 原样保留 |
| 最小代码差量 | `Patches/01_ThreeBodyBoWardrobe.weight_override.patch`：**纯增 136 行**（2 个 include + 1 个只读校验/应用函数 + 1 处调用/日志），无反射/无持久结构字段/无静态容器/无析构/无 LBS 矩阵改动 |
| 专属数据文件 | `Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin`（15,736 B = 40B 头 + 1,308×12B 记录；`BOGFIT01` + FNV-1a 64 校验）；运行时先全量校验再原子覆写；缺失/非法自动回退内嵌基线权重；**后续调权重只改此文件，无需再编译** |
| 兼容 CompanionFlow | 与 `Stage/Animation/CompanionFlow` 的补丁 01（原生 BlendSpace 跟随动作）完全无交集；与补丁 02（衣层同帧刷新）在 `ThreeBodyBoWardrobe.inl` 的不同区段，**两种应用顺序均 `git apply` 逐字节回放通过**，另备合并候选与 `Patches/02_...on_CompanionFlow_sameframe.patch` |
| 兼容原时序 | 权重在 `Init()` 里一次加载，`UpdateCloth()` / `OnBoneTransformsFinalized` / 30Hz Ticker 的蒙皮路径与公式零改动；因此与同帧刷新（更自然动作/更低延迟）天然兼容 |
| 离线结果 | 11 个姿态（5 个真实抓取：spawn/before_talk/run_a/run_b/after_walk_moving + 6 个真实姿态间 SLERP/LERP 过渡）Blender ID 渲染：正面裙区可见裸腿像素合计 **45,776 → 742（−98.4%）**，8 视角裙区合计 **165,426 → 24,442（−85.2%）**；与截图同姿态 `run_b` 正面 **5,623 → 9 px（−99.8%）**；静止 `spawn` 正面 **1,389 → 0 px** |
| 内层身体遮罩 | **评估后未启用**：MetaHuman 隐藏面片是构建期几何移除（`TryRemoveHiddenGeometry` / `T_BodyHideMask`），Bo 身体 LOD1 已无躯干/髋部（只余腿管/脚/前臂手 12 个部件）；烘焙皮肤材质 `M_skin_unified_baked` 无运行时 `HideMaskTexture` 通路；修复后离线 11 姿态已无“被布覆盖区皮肤外露”，残余可见皮肤均位于设计开衩或抬腿后的下摆下方/靴口；额外遮罩会新增资产/材质改动并有误遮开衩/靴子风险（详见 `Docs/ROOT_CAUSE.md` §4） |

## 2. 交付物（全部位于 `Stage/Characters/BoGarmentFit/`）

| 路径 | 作用 |
|---|---|
| `Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin` | 安装到工程 `Content/Chaoge/Wardrobe/BoGarmentFit/` 的专属权重覆写数据（15,736 B，`BOGFIT01`） |
| `Baseline/Source/ThreeBody/ThreeBodyBoWardrobe.inl`、`Baseline/baseline_hashes.json` | 改前基线副本与只读控制文件/真实资产哈希快照 |
| `Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl` | 独立候选（基线 + 权重覆写加载器）；SHA-256 `d1bbc725b1ba31d3aee95cee57e39723407b9ff6c2c23cf7a9285ea3f12f3dc8` |
| `Candidate/WithCompanionFlowSameframe/Source/ThreeBody/ThreeBodyBoWardrobe.inl` | 与 CompanionFlow 同帧刷新补丁合并的候选；SHA-256 `ee1663ba8fe9c0b279bc7fa59c6976ac911f33b7b176c93d34ed9ad3564d6960` |
| `Patches/01_ThreeBodyBoWardrobe.weight_override.patch` | 基线 → 独立候选；纯插入；SHA-256 `3602220933f68b3e9585b9e101c36c779082260daae0dc384958ac54b6d82f2f` |
| `Patches/02_ThreeBodyBoWardrobe.weight_override_on_CompanionFlow_sameframe.patch` | CompanionFlow 候选 → 合并候选；SHA-256 `6467961b4c8b55048a5d5fed5b3687cc9d756af1381505d80c10f40da1ca6859` |
| `Tools/BoGarmentFit/bo_asset_reader.py` | 只读 UE 5.9 包解析：Bo 骨架、身体 LOD0/LOD1（顶点/蒙皮权重/UV/三角形）、衣层数据、真实姿态读取、LBS/姿态混合数学 |
| `Tools/BoGarmentFit/blender_transfer.py` | **Blender 5.2.2 后台数据传递**：真实 Bo 腿管顶点组 → `Robe_Body` 网格（原生 `DataTransfer` 修改器） |
| `Tools/BoGarmentFit/build_garment_fit.py` | 一键离线生成器：基线快照 → 调 Blender → 后处理 → 写 `.bin`/候选/补丁/报告 |
| `Tools/BoGarmentFit/verify_garment_fit.py` | 一键离线校验器：数据/补丁/兼容回放/安装器沙箱/LBS/ID 渲染指标/证据预览（只写 `Reports/`） |
| `Tools/BoGarmentFit/install_bo_garmentfit.py` | 安全安装/回退器：默认 dry-run；`--apply` 先备份；冲突退出码 3 拒绝；`--restore-backup` 恢复；自动识别基线/CompanionFlow/已安装三种源状态 |
| `Tools/BoGarmentFit/blender_mask_render.py`、`blender_preview_render.py` | 离线证据渲染（ID 像素统计 / 着色预览，仅 Cycles CPU） |
| `Reports/build_report.json`、`weight_override_manifest.json` | 构建数据、权重分区统计、`.bin` 头/哈希/记录清单 |
| `Reports/garment_fit_metrics.json`、`offline_report.json` | 11 姿态 × 旧/新 × 8 视角 ID 指标、三角相交计数、LBS 恒等误差、逐项 PASS/FAIL 校验 |
| `Reports/patch_replay.json`、`installer_sandbox.json` | `git apply` 沙箱回放（独立/双序合并/补丁 02）与安装器干跑/安装/幂等/回退/冲突拒绝结果 |
| `Reports/Evidence/` | 离线预览：`compare_*.png`（左基线 / 右修复）及各姿态分视角图（非实机截图） |
| `Docs/ROOT_CAUSE.md`、`Docs/IMPLEMENTATION.md`、`Docs/MERGE_RUNBOOK.md` | 根因与真实数据、实现/数据格式/调参、合并/Live Coding/PIE 实机验收/回退/已知边界 |

## 3. 最快使用路径

```powershell
cd E:\Projects\ThreeBody

# 1) 离线复核（不触碰工程文件；约 2~3 分钟，含 Blender CPU 渲染）
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\verify_garment_fit.py

# 2) 安装预演（默认不发任何写操作）
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\install_bo_garmentfit.py --dry-run

# 3) 由调度会话在“退出 PIE”后执行安装（自动备份到 Stage\Characters\BoGarmentFit\Backups\<时间戳>\）
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\install_bo_garmentfit.py --apply
#    随后仅需在常驻编辑器做一次官方 Live Coding 编译（仅加载器 136 行），重进 PIE；
#    以后调权重只替换 Content\Chaoge\Wardrobe\BoGarmentFit\bo_garment_weights_v1.bin，无需再编译。

# 4) 回退（恢复安装前字节并移除新增数据文件）
python -B Stage\Characters\BoGarmentFit\Tools\BoGarmentFit\install_bo_garmentfit.py --restore-backup Stage\Characters\BoGarmentFit\Backups\<时间戳>
```

> 与 CompanionFlow 的协作：若同时合并 `Stage/Animation/CompanionFlow`，建议**先**按 `Stage/Animation/CompanionFlow/Docs/MERGE_RUNBOOK.md` 合并其补丁 01/02，**再**运行本安装器：它会识别当前 `ThreeBodyBoWardrobe.inl` 为 CompanionFlow 候选并自动安装合并候选（`ee1663ba…`）。先装本项再合并 CompanionFlow 亦可：`02_ThreeBodyBoWardrobe.weight_override_on_CompanionFlow_sameframe.patch` 与回放测试已覆盖（顺序无关）。

## 4. 边界声明（务必先读）

1. **未在真实 UE / PIE 验证**：本阶段未编译、未启动/操作 UE、未使用 MCP；加载器 C++ 为离线静态审查 + Python 镜像校验，首次合入需调度会话进行一次 Live Coding 并观察日志 `ThreeBodyWardrobe: WEIGHT_OVERRIDE applied records=1308 ...`。
2. **真实姿态覆盖范围**：仅使用既有实机抓取的 5 个 Bo 姿态（22 根主骨，`final_run2_reentry_summary.json`）与它们之间的 6 个插值过渡；未逐帧覆盖完整 Run/Walk 对侧步幅（右腿前摆半周期）、左右横移/后退/急转/蹲伏。权重左右对称，对侧半周期预期同样受控，但**必须 PIE 实测**。
3. **LBS 非物理布料**：长袍仍是既有单层双面布 + 4 骨 LBS，无碰撞/无布料模拟；极端姿态下下摆/补丁在膝弯处仍可能有少量自穿插或折痕（三角相交计数 run 姿态未单调下降，属贴身折叠擦碰）；本修复解决的是“腿从布面穿出”的可见穿模。
4. **静止外观变化**：原基线在静止正面就存在的“腰到膝大片裸腿”（z≈66–92cm 为连续布面，见 `Docs/ROOT_CAUSE.md` §2.3）修复后被布面正确覆盖；**真正开衩（z≤66cm 的面片开口）仍然存在**，从右前/右侧可见（ID 渲染 `spawn` 3q_fr≈513 px、side_r≈521 px）。若实机目检认为静止开衩露肤幅度需调整，属美术取向调参（见 `Docs/IMPLEMENTATION.md` §5）。
5. **不写 `ThreeBodyBoWardrobeData.inl`**：内嵌 912KB 原始数据逐字节未改；修复值仅在专属 `.bin` 中；删除/改名该文件即回到基线权重（无需重编译），便于实机 A/B。
6. **未启用身体隐藏面片**：理由与核查见 `Docs/ROOT_CAUSE.md` §4；若 PIE 仍发现个别被不透明布覆盖的固定皮肤区穿出，可再按该节记录的方式评估（需要新资产/材质改动，不在本次最小差量内）。
