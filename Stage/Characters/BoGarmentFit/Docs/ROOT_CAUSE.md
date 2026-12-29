# BoGarmentFit · 根因与真实数据证据

> 所有结论来自只读真实资产 + 已有实机记录/抓取姿态 + 离线 Blender CPU 渲染；**不是实机通过结论**。

## 1. 现象与真实资产对应

- 用户指认截图：`Saved/ResidentReview/bo_fit_20261222/final_run2_reentry_13_following_run_b_hud.png`（Bo 跑向主角，长袍正面中段露出大片裸色大腿/膝部）。
- 旧实机记录 `Stage/Animation/CompanionFlow/Docs/ROOT_CAUSE.md` §3 已确认：长袍下摆 z<60cm 共 560 顶点，腿骨权重全部只落在 `thigh_l/thigh_r`（合计约 56.5%），其余为 `pelvis/spine_01`，`calf/foot = 0%`；无小腿/膝跟随、无碰撞/布料。
- 真实衣层数据（`Source/ThreeBody/ThreeBodyBoWardrobeData.inl`，SHA-256 `96c943f0dd200f2d…`，17,986 顶点 / 31,695 三角 / 77 关节槽）复算（`Reports/offline_report.json` → `weights`）：

| 长袍主体 `Robe_Body` 区域 | 基线关节权重 | 修复后关节权重 |
|---|---|---|
| 下摆 `z<40cm`（284 顶点） | `thigh_r` 30.0% + `thigh_l` 29.0% + `pelvis` 30.8% + `spine_01` 10.3%（腿骨合计 59.0%，无 `calf`/`foot`） | `calf_r` 51.5% + `calf_l` 47.4% + `thigh` 1.1%（腿骨 100%） |
| 膝区 `40–60cm`（148 顶点） | `pelvis/spine_01` ≈ 57%，`thigh_l/r` ≈ 43%，`calf/foot` 0% | `calf` 52.7% + `thigh` 47.3%（腿骨 100%） |
| 大腿区 `60–84cm`（288 顶点） | `pelvis+spine_01` ≈ 77.6%，`thigh_l/r` ≈ 20.6%（左右各半，无侧向跟随） | `thigh_l` 48.2% + `thigh_r` 47.6% + `pelvis` 2.6% + `calf` 1.5% |
| 腰区 `84–100cm`（288 顶点） | `pelvis` 64.5% + `spine_01` 31.4% + `spine_02` 1.6% | 与基线按高度渐变混合（z=84 全传递，z≥100 保持原字节） |
| 侧向跟随率（`|x|>8cm, z<84`） | 左/右同侧腿骨权重 **0.415 / 0.418**（左右各半对称混合） | **0.991 / 0.991** |

- 结论：下摆/裙身没有小腿权重且左右大腿对称混合，是 LBS 下“抬膝/屈膝时腿从布面穿出”的直接根因；前右开衩（`build_bo_wardrobe.py`：`slit_top = 0.66m`，只删除 z<0.66m 的该扇区四边形）并未覆盖 z≈66–92cm，**旧静止正面就能看到的大片裸腿包含被该缺陷放出的“不该外露”上大腿**（离线 `spawn` 正面 ID 像素 1,389px，修复后 0px；真正开衩仍在右前/右侧可见）。

## 2. 真实 Bo 身体绑定/姿态数据（为什么必须用身体网格自身数据）

- 身体资产：`Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh.uasset`（1,202,991 B）。
- 身体网格内嵌 `FReferenceSkeleton`（342 骨）才是运行时 `LeaderMesh->GetRefSkeleton()` 使用的真实绑定姿态：`pelvis` 组件位置 z=**91.48cm**、`head` z=**163.14cm**、`thigh_l` (10.38, 3.10, 92.09)、`calf_l` (12.40, 2.20, 48.83)；而独立资产 `metahuman_base_skel.uasset` 只提供骨名/通用参考（pelvis z=87.07、head z=143.36），**不能用于 InvRef**。离线 LBS 使用身体内嵌 RefSkeleton 后：rest 姿态恒等误差 = 2.3e-13cm（衣层）、4.3e-14cm（身体 LOD1）。
- 身体 LOD 结构（项目 `SetForcedLOD(2)` → 1-based LOD1 实际渲染）：
  - LOD0：3,310 顶点 / 5,468 三角 / 91 骨槽 / 最多 7 影响（膝/大腿大量使用 `thigh_twist_*`、`calf_correctiveRoot_*` 等衣层 77 槽中不存在的辅助骨）。
  - **LOD1（实际显示）**：948 顶点 / 1,478 三角 / 32 骨槽 / 最多 4 影响；12 个互不相连部件：2 条腿管（各 126 顶点，z 8.3–77.2cm，共 416 三角/252 顶点）、2 个脚壳、2 个脚掌球壳、2 手（各 2 组指骨）。
  - **LOD1 没有躯干/髋部/臀部几何**（z 78–92cm 中心区域 0 顶点）——这是 MetaHuman 构建期按默认服装隐藏面片移除后的结果；因此抬腿时从袍下露出/顶出的只会是腿管、脚或手/前臂。
  - LOD1 腿管权重为 `thigh_l/r`、`calf_l/r`、`pelvis` 及踝部少量 `foot_l/r`；LOD0 的辅助骨不在衣层 77 槽中且实机未显示，故**数据传递源选真实 LOD1 腿管**，并仅保留 `thigh_l/r、calf_l/r、pelvis`（避免下摆绑到脚掌/脚趾滚动骨）。
- 真实姿态：`Saved/ResidentReview/bo_fit_20261222/final_run2_reentry_summary.json` 中 `spawn / before_talk / following_run_a / following_run_b / after_walk_moving` 等阶段用 `get_socket_transform(b, RTS_COMPONENT)` 抓取了 22 根主骨（root/pelvis/spine_01..05/neck/head/锁骨/上臂/前臂/手/大腿/小腿/脚）的组件空间变换；离线逐骨复现最大误差 8.9e-16。未抓取骨骼按“参考 local 挂在已重建父链下”补齐（不参与所验证区域权重）；`ball/toe` 在离线 LBS 中保持参考 local，真实运行时由动画驱动但长袍修复权重不含它们。

## 3. 离线验证结果（真实姿态 + Blender ID 掩膜渲染）

方法：`verify_garment_fit.py` 用有效权重（内嵌基线 + 覆写文件）对真实身体 LOD1 与衣层做与 `BO_FIT_FINAL` 完全一致的 `InvRef * Pose` LBS；Blender Cycles CPU 1 sample 纯自发光 ID 颜色渲染 8 视角（front/back/side_l/side_r/3q_fl/3q_fr/3q_bl/3q_br），统计裙区（z 0.35–0.80m，|x|≤0.30m）内**非手部腿部皮肤（纯红）**像素。该像素数等价于“玩家能看到的裙区裸腿面积”。

| 姿态（来源） | 正面裙区裸腿 px 基线 → 修复 | 8 视角裙区合计 基线 → 修复 | 腿-袍三角相交对数 基线 → 修复 |
|---|---:|---:|---:|
| `spawn` 真实抓取（静止） | 1,389 → **0** | 4,477 → 1,034 | 32 → 3 |
| `before_talk` 真实抓取 | 1,683 → **0** | 5,227 → 1,022 | 33 → 3 |
| `following_run_a` 真实抓取（左腿前抬、右腿后踢） | 6,064 → **258** | 22,545 → 2,899 | 138 → 252 |
| `following_run_b` 真实抓取（截图同姿态） | 5,623 → **9** | 23,952 → 6,253 | 151 → 178 |
| `after_walk_moving` 真实抓取（随行移动） | 7,649 → **457** | 26,087 → 4,482 | 144 → 235 |
| `blend run_a 25/50/75%`（真实姿态插值） | 2,410/3,264/4,792 → **0/0/18** | 7,964/11,368/18,208 → 1,218/1,696/3,020 | 79/115/119 → 3/3/34 |
| `blend run_b 25/50/75%`（真实姿态插值） | 3,215/4,171/5,516 → **0/0/0** | 10,195/14,607/20,796 → 900/664/1,254 | 47/54/80 → 3/0/20 |
| **11 姿态合计** | **45,776 → 742（−98.4%）** | **165,426 → 24,442（−85.2%）** | — |

- 修复后裙区残余像素的分布已逐视角核对（`Reports/garment_fit_metrics.json`）：
  - `front` 仅在 `run_a`(258px)/`walk`(457px)/过渡帧出现少量像素，均为前右开衩在腿摆动时露出的右侧大腿边缘（设计开衩）；截图同姿态 `run_b` 仅 9px。
  - `side_r / 3q_fr`（右前/右侧，开衩正对方向）在静止/奔跑中均有数百至千余像素，是**有意保留的开衩裸腿/小腿与靴子**；`side_l`（左侧，无开衩）静止为 0。
  - `back / 3q_bl` 的残余出现在后踢腿（`run_a` 右腿、`run_b` 左小腿折回）时：下摆已随小腿抬起，像素位于**抬起下摆边缘之外的脚/踝/靴口与小腿下段**（`leg_skin_px_feet` 另计），不是从连续布面中穿出。极端后踢时下摆内侧面可见（材质为双面），实机 PBR 下应显示布内面纹理而非破洞，需 PIE 目检确认观感。
- 三角相交计数说明：修复后 run 姿态“腿-袍三角对”数量未单调下降（252/178/235），集中在膝弯/下摆的贴身擦碰与开衩边缘；这些位置 ID 渲染无可见皮肤外露。故本方案以**可见皮肤像素**为主验收指标，三角相交仅作诊断记录。
- 结果文件：`Reports/garment_fit_metrics.json`、`Reports/offline_report.json`；预览对比图：`Reports/Evidence/compare_following_run_b_front.png`（截图同姿态，左基线/右修复）、`compare_following_run_b_3q.png`、`compare_following_run_a_back.png` 等 12 张。

## 4. 为什么没有启用“内层身体遮罩”（评估证据）

需求原文：“结合现有 MetaHuman 随装内层身体遮罩（若确实需要仅用于一直被不透明布盖住的皮肤面、保留裸露开口及靴子）”。核查结论：**本修复不需要启用，也不能在不引入新资产/材质改动的条件下直接套用**。

1. 引擎随附机制是**构建期几何移除**，不是运行时可开关的遮罩：
   - `Engine/Plugins/MetaHuman/MetaHumanCharacter/.../MetaHumanGeometryRemoval.cpp/.h`：`TryCombineHiddenFaceMaps`、`RemoveAndShrinkGeometry`、`ShouldHideTriangle` 在生成 MetaHuman 时按 `FHiddenFaceMapSettings` 删除/收缩身体三角形；
   - `MetaHumanDefaultEditorPipelineBase.cpp` 第 763–764 行在组装资产时调用 `TryRemoveHiddenGeometry(GeneratedAssets.BodyMesh, PipelineData.BodyHiddenFaceMaps, …)`；
   - 引擎内容 `T_BodyHideMask.uasset`、`M_GrayTexture_Body.uasset`（`HideMaskBoots/HideMaskPants/HideMaskShirt`）、`MF_body_hider_UI`、`MetaHumanWardrobeItem` 的 `BodyHiddenFaceMapTexture` 属于该构建期/编辑器预览体系。
2. Bo 的实际身体 LOD1 **已经套用了既有随装结果**：948 顶点/12 个孤立部件、无躯干/髋部（见 §2）；它只保留未被默认衬衫/短裤遮住的手臂、手、小腿/膝与脚壳，不能再从身体里“移除躯干/髋”。
3. 运行时皮肤材质链路 `MI_Body_Baked_VT → MI_Head_Baked_LOD0_VT → M_skin_unified_baked` 的资产字段中**没有** `HideMaskTexture / HideMaskMaxCullValue / HideMaskMinKeepValue / HideMaskMaxShrinkDistance` 参数（这些仅出现在 `M_GrayTexture_Body`、`M_skin_unified_UI`、`TextureGraphs/TG_Skin*` 等构建/预览资产）；要在运行时删面只能改身体网格资产（违背“不改原资产/保留三角形/最小差量”）或替换材质并新建贴图资产。
4. 权重修复后，11 个真实/过渡姿态的 ID 渲染显示“连续布面覆盖区”已无皮肤外露（§3）；剩余可见皮肤正是必须保留的开衩、下摆下方小腿/踝/靴口与前臂/手。此时若对腿部皮肤套用遮罩，风险是遮蔽开衩内大腿/小腿或靴口间皮肤，造成洞/缺皮而非修复衣层。
5. 因此本次**不新增/不修改任何 Body 材质、贴图或网格**。若后续 PIE 在未捕获姿态（如大幅下蹲）仍发现固定被布覆盖的皮肤区穿出，可在后续阶段单独评估：生成 body-UV 隐藏面片图 → 仅在身体有 `HideMask` 通路的材质上验证，且必须保留开衩/靴口区域；不在本次最小补丁内。

## 5. 未解决问题/边界

- 见 `README.md` §4 与 `Docs/MERGE_RUNBOOK.md` §6：完整跑走循环对侧步幅、转向/横移/后退、停步、蹲伏、长时间帧时与 4GB 显存均需 PIE 实测。
- 衣层仍是 LBS 单层网格，不是布料模拟；本方案不手写任何动画/物理/几何，仅修订既有顶点权重数据。
