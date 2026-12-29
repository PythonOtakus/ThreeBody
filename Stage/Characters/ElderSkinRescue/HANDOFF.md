# ElderSkinRescue · 周文王高阶衣装骨架/绑定离线修复交接（短结论 + 可执行步骤）

> 范围：本目录 `Stage/Characters/ElderSkinRescue/` 是本任务唯一写入位置。**未操作 UE/编辑器 MCP/桌面/进程**，未改 `Source/Content/Config/uproject/Tools/OpenEditor.ps1/其它 Stage`；Blender 仅 `-b --factory-startup -t 2` 只读导入 + 离线渲染。旧文件未删改；所有输入哈希见 `Reports/input_hashes*.json`。

## 1. 结论（根因）

1. **当前源 FBX 不是“轴向偏 180°”，而是 Blender 导出的独立骨架与绑定姿势不被 UE Interchange 接受。**
   - 实机日志 `Saved/Logs/ThreeBody.log` 明确报错：
     - `6483`（22:47 重导）：`导入的骨骼存在一些无效的绑定姿势。已使用零时姿势对骨骼网格体蒙皮进行重新绑定。`（22:33 的 `5061`、22:39 的 `5644` 相同）
     - `5859`：`骨骼 metahuman_base_skel is missing bones ... 缺少骨骼名称：Wenwang_MetaHuman_Rig`；`5645`：`无法将骨骼树与现有骨架合并`
     - 旧首版 `3397`：`从FbxCluster与FbxPose获得了2个不同的矩阵`
   - 旧版 FBX 构建器把 `rig.matrix_world` 仅绕 Z 转 180° 后导出：Blender 内看起来与 Body 重合，但 UE 往返导出对比显示衣装骨架相对真实 Body **整体 Z-180**（`Work/actual_walter/compare_ue_exported_rigs.json`：每骨 `orient_angle_deg=180`、位置 X/Y 反号），实机表现为背面朝前（`Saved/WenwangReview/freecam/fc_after_z180_no_leaderpose.png`）。
   - Blender 导出 FBX 带 `Wenwang_MetaHuman_Rig` 额外骨（UE 运行时 `bones=343`），而真实 Body 骨架只有 `root + 341 LimbNodes = 342`；且 GlobalSettings 与 UE Body 导出不同（Blender 左手系、`UnitScaleFactor=100`；UE Body 为右手系、`UnitScaleFactor=1.0`、厘米）。
2. **旧版（21:58 导入、84109 顶点）无 LeaderPose 时外观正常（`fc_elder_no_leaderpose.png`），但它的骨架是 `m_tal_nrw` DNA 代理骨架，不是真实 Walter Body 骨架。** 与真实 Body 静止姿态相比，多骨相对位置差最大 0.96 m、局部骨轴差约 80–180°（`Stage/Characters/ElderGarments/Work/actual_walter/compare_elder_body_rig.json`）。`LeaderPoseComponent` 逐骨复制局部变换 → 每骨错转，衣装折叠到腹部（`fc_clean_pie_after_reimport.png`）。
3. **不存在“不重新导入就修好本衣装”的更优现成路径。**
   - 21:58 好资产已被 22:47 坏资产覆盖（`Content/.../ElderGarments/SK_Wenwang_ElderGarments.uasset` 现 mtime 22:47、sha `3c844055…`，无备份）；且旧好资产骨架本身也不能用 LeaderPose 跟随真实 Body。
   - TestSkel（绑定目标骨架的尝试）同样因上述无效绑定姿势回退 + 缺骨 `Wenwang_MetaHuman_Rig` 合并失败而塌缩（`fc_test_skeleton_front.png`，日志 `5644/5645`）。
   - 运行层唯一零资产变更退路是继续用现有 ProceduralMesh `Wardrobe`（隐藏 `WenwangElderGarments`），不能修好本套 SkeletalMesh 衣装；LeaderPose 没有 per-bone retarget 参数可调，CVar 只改整体相对旋转，对骨轴错配无效。

## 2. 已交付资产（真实可导入 FBX）

| 交付物 | 路径 | 说明 |
|---|---|---|
| **修复 FBX（主交付）** | `Deliver/SK_Wenwang_ElderGarments_Rescue.fbx` | 7,096,146 bytes；sha256 `a21cec8db8753187de9c814554f971d15985d1dd39862ba989458467a41ae1f4` |
| UE 实机导入脚本（仅交付，未由本执行者运行） | `Tools/ue/import_rescue_elder_ue.py` | 默认绑定现有真实目标骨架并替换坏资产；先备份旧 uasset 字节到 `Backups/`；只保存 mesh 资产 |
| 预览（离线 CPU Cycles） | `Previews/rescue_rest_front.png`、`rescue_rest_back.png` | 修复 FBX 直接套在真实 Body FBX 模板上，正/背 rest 姿态对位正常 |
| 构建/验证报告 | `Reports/rescue_build_report.json`、`rescue_verify.json`、`rescue_blender_verify.json` | 全部 `ok=true` |

**构建方式（模板移植，不再让 Blender 写骨架/绑定姿势）：**
- 骨架模板＝真实 UE 官方 Body 只读导出 FBX `Stage/Characters/ElderGarments/Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx`（sha `5aadbc2e…`，来自真实 `/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/Body/SKM_MHC_Wenwang_Candidate_BodyMesh`，目标骨架 `/Game/Chaoge/Cast/MH_Wenwang_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel`）。
- 保留模板原样：`GlobalSettings`（Z-up、FrontAxis=-Y、右手系、`UnitScaleFactor=1.0` 厘米）、`root`（Root 模型）+ 341 LimbNodes 层级/局部变换、Pose/Cluster 约定（`TransformLink == Pose Matrix`、`Transform == inverse(TransformLink)`）、LOD0 绑定关系。
- 仅替换载荷：**87,085 顶点 / 113,711 面**（`Rz(180) + m→cm` 进入 Body 原始帧）；法线同步 Rz180；UV/顶点色/材质索引逐数组与源衣装一致；**103 根有效权重骨**（全部存在于 Body 骨架；每顶点 0 无权重、≤4 影响、权重和=1）；6 槽 `M_Elder_Hemp / Leather / Rope / Bronze / FurPelt / Wood` 按序连接；删除 LOD1 分支；补齐 `neck_01` 的 PoseNode；无 `Wenwang_MetaHuman_Rig`、无额外 `root` LimbNode、无 LOD1。
- 离线验证结果：
  - `Reports/rescue_verify.json`：341 LimbNode/层级/局部变换与 Body 模板 0 差异；103 簇 `TransformLink` 与 Pose 逐位相等（max err 0.0）；103 簇 `Transform=inv(TransformLink)`；0 无权重；max 4 影响；顶点/PVI/UV/色/材质/法线载荷核对全过；无悬空连接；Definitions 计数一致。
  - `Reports/rescue_blender_verify.json`：Blender 导入修复 FBX：341 骨、根骨 `pelvis`、网格 87,085 顶点/113,711 面/103 组/6 材质；与真实 Body 骨架同名同层级、世界位置最大差 **0.0 m**、旋转最大差 **0.00273°**（浮点噪声）；网格世界坐标与源衣装逐点一致（max delta **0.0 m**）、拓扑一致；rest raw vs evaluated 最大差 3.8e-7 m。

## 3. 实机合入（交给驻留 UE 的执行者；PIE 停止后执行一次）

- **无需改 Source**：现网 `Source/ThreeBody/ThreeBodyWenwangElderGarments.inl`（sha `eedcd66f…`，与 `Stage/Characters/ElderGarments/Overlay/...` 一致）继续使用；它用 `LoadObject` 加载 `/Game/Chaoge/WenwangCast/ElderGarments/SK_Wenwang_ElderGarments` 并 `SetLeaderPoseComponent(Body)`，路径/资产名不变即自动生效。现网 `MI_WenwangElder_*` 材质实例沿用。
- 在驻留 UE 编辑器（**先确认 PIE 已停止**）用 MCP `execute_python` 执行：
  ```python
  import importlib.util, pathlib, unreal
  p = pathlib.Path(unreal.Paths.project_dir()).resolve() / "Stage/Characters/ElderSkinRescue/Tools/ue/import_rescue_elder_ue.py"
  spec = importlib.util.spec_from_file_location("elder_rescue_ue", str(p))
  m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.main()
  ```
  脚本行为：校验 FBX sha → 拒绝 PIE 中执行 → 旧 `SK_Wenwang_ElderGarments.uasset` 备份到 `Backups/SK_Wenwang_ElderGarments.pre_rescue_<时间>.uasset` → 以 `metahuman_base_skel` 为目标骨架导入并覆盖原资产 → 按槽名重挂 6 个现有 MI → **只保存 mesh 资产**（不保存/不改 skeleton 资产、不动 TestSkel）→ 写 `Reports/ue_import_rescue_report.json`。
  - 若目标骨架合并仍异常：把脚本顶部 `USE_EXISTING_SKELETON = False` 重跑一次（FBX 自带与真实 Body 相同的 342 参考骨，仍可被 LeaderPose 按名匹配；但首选现有目标骨架）。
- **导入后只读检查期望**：
  ```powershell
  Select-String Saved\Logs\ThreeBody.log -Pattern "无效的绑定姿势|FbxCluster与FbxPose|Wenwang_MetaHuman_Rig|无法将骨骼树|missing bones" | Select-Object -Last 15
  Select-String Saved\Logs\ThreeBody.log -Pattern "ThreeBodyWenwangElder: ATTACHED" | Select-Object -Last 3
  ```
  期望：本次导入时间段**不再新增**上述绑定姿势/缺骨/合并错误；`ATTACHED` 行从旧 `bones=343` 变为 `bones=342 matched_core=26/26`（或目标骨架合并后的 342）；CVar `tv.wenwang.elder.yaw/pitch/roll` 保持 0（如残留非 0 请清零）。`already exists` 的 CVar 重复注册警告是 `.inl` 多次 Attach 导致，与蒙皮无关。
- **实机验收**：重开 PIE，周文王站定/待机/走动/转身：衣装完整在肩、躯干、裙、裤靴、腰带、背带；不再折叠到腹部、不再前后颠倒；关闭 LeaderPose 对照时衣装为自身 rest 姿态（完整不塌）；重启 PIE/回城重进后仍正常。若需回滚：仅将 `Backups/SK_Wenwang_ElderGarments.pre_rescue_<时间>.uasset` 复制回 `Content/Chaoge/WenwangCast/ElderGarments/SK_Wenwang_ElderGarments.uasset`（由实机执行者操作）。

## 4. 产物与复现

- 重建 FBX：`python -B Stage\Characters\ElderSkinRescue\Tools\build_rescue_fbx.py`（依赖 `Work/body_bone_world.json`，由 `Tools/dump_body_bones.py` 从真实 Body FBX 只读导出）。
- 离线校验：`python -B Stage\Characters\ElderSkinRescue\Tools\verify_fbx.py`；Blender 校验：`& 'E:\Blender\blender.exe' -b --factory-startup -t 2 --python Stage\Characters\ElderSkinRescue\Tools\verify_blender.py`；预览：`Tools/render_rescue_preview.py`。
- 只读诊断记录：`Logs/*.log`、`Reports/diag_rigs.json`、`Reports/rescue_verify.json`、`Reports/input_hashes*.json`；交付清单 `Reports/deliver_manifest.json`。
- 安全边界：所有写操作仅在 `Stage/Characters/ElderSkinRescue/`；未修改任何既有项目/Stage/引擎文件；未执行 `git commit/clean`。
