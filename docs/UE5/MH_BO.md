# MetaHuman Bo 绑定、源纹理下载与 UE Optimized 低开销档组装报告

- 日期：2026-12-21（本机时间）
- 执行者：本次唯一可操作编辑器的执行会话
- 编辑器：常驻 `UnrealEditor.exe` **PID 24160**（`5.9.0-61469031`，项目 `E:/Projects/ThreeBody/ChaogeUE5/`）
- 操作通道：仅经 `ChaogeUE5/Tools/ResidentReview/resident_mcp.py`（官方本地 MCP `http://127.0.0.1:8000/mcp`，每次连接校验真实 PID 与项目目录）
- 范围：仅绑定复核/保存、源纹理下载/核验/保存、正式 UE Optimized 低开销档组装、落盘与只读核验；**未做原著对照**（留给另一会话）
- 详细机器清单：`Tools/Cast/bo_assembly_manifest.json`；只读复核脚本：`Tools/Cast/verify_bo_assembly.py`；原始证据：`Saved/ResidentReview/mhc_*.json`

## 1. 结论摘要

| 项目 | 结果 |
|---|---|
| 已提交的 `JointsAndBlendShapes` 绑定 | **已成功**：登录后自动续跑，19:35:24 完成（211.167s）；19:37:11 复核 `has_face_dna_blendshapes = true` 后**立即保存**（未重复提交绑定） |
| 源纹理下载与核验 | **成功**：19:38:19 提交（report_progress=true, blocking=false），面部 9 张 + 身体 11 张 2K 全套；19:43:50 复核 `has_high_resolution_textures = true`、`can_build_meta_human = true` 并保存 |
| 正式组装（UE Optimized + Low） | **成功**：19:46:20 调用 `build_meta_human`，19:52:18 日志确认组装成功（358.108s）；19:56:05–19:57:23 以 `save_directory` 落盘 |
| 独立新目录 | `/Game/Chaoge/Cast/MH_Bo_Optimized`（角色 `/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low`，共享依赖 `/Game/Chaoge/Cast/MH_Bo_Optimized/Common`） |
| 产物规模 | **250 个 `.uasset` / 493,912,128 字节**；AssetRegistry 磁盘可检索数 250 = 内存数 250 |
| 蓝图 | `BP_Bo_UE_Optimized_Low`：`BS_UP_TO_DATE`，元数据 `MHExportQuality = Low`，18 项依赖全部指向新目录资产或引擎/插件类 |
| 骨骼与面部 | 身体 342 骨 / 2 LOD；面部 875 骨（其中 843 根 `FACIAL_*` 面部绑定骨 + 32 根根/脊柱/颈/头/上肢骨）/ 2 LOD / 4 材质槽；服装 342 骨 / 4 LOD；身体、面部、Common 面部 DNA 均 `load_joints/load_blend_shapes/load_animated_maps = True` |
| 预览截图 | `Saved/ResidentReview/mhc_bo_preview_rigged_textured.png`（1936×1056），显示“纹理源：最新”“绑定状态：关节和混合形状” |
| 源预设/旧资产 | 官方 Bo 预设（9,411,635 B，mtime 19:11:52）、候选 `MHC_Bo_Candidate`（146,489,824 B）及原有内容均保留；未写入 `/Game/MetaHumans` |
| 编辑器状态 | PID 24160 全程存活且响应；未重启/关闭；未新开 UE/游戏进程或窗口；未启动 PIE；未改地图；最终 `pieRunning = false`，世界仅 `/Engine/Maps/Entry` |

## 2. 时间线（本机时间）

| 时间 | 事件 | 证据 |
|---|---|---|
| 19:22:59 | 上轮已将官方 `/MetaHumanCharacter/Optional/Presets/Bo` 复制为 `/Game/Chaoge/Cast/MHC_Bo_Candidate` 并保存（9,399,677 B） | `mhc_duplicate_result.json`、`mhc_open_result.json` |
| 19:30:26 | 上轮提交 `request_auto_rigging`（`JOINTS_AND_BLEND_SHAPES`，report_progress=true，blocking=false）；随后 Epic 设备码登录等待 | `mhc_step1_request_rig.json`、`ChaogeUE5.log` |
| 19:33:06 | 用户在 Edge 完成 Epic 授权，日志 `ContinueLogin FEpicAccountSession` | `ChaogeUE5.log` |
| 19:34:02–19:35:24 | 绑定自动续跑并完成（211.167s）；期间生成 FaceMesh_2 等 | `ChaogeUE5.log` |
| 19:37:11–19:37:12 | **本次**只读复核：`has_face_dna_blendshapes = true`、`can_build_meta_human = false`（缺纹理）；立即保存：9,399,677 → **49,188,218 B**；**未重复提交绑定** | `mhc_rig_status_check.json` |
| 19:38:19 | 提交源纹理请求：面部 2K（Albedo/Normal/Cavity/Anim. Maps），身体 2K（Albedo/Normal/Cavity/Masks）；参数 `report_progress=True, blocking=False` | `mhc_step2_request_textures.json`、`ChaogeUE5.log` |
| 19:42:32 | 身体源纹理完成（242.318s） | `ChaogeUE5.log` |
| 19:42:44 | 面部源纹理完成（252.928s） | `ChaogeUE5.log` |
| 19:43:50–19:43:52 | 复核：`has_high_resolution_textures = true`，面部 9 键、身体 11 键全部就绪，`can_build_meta_human = true`；保存：49,188,218 → **146,489,824 B** | `mhc_texture_status.json` |
| 19:46:20–19:52:18 | 调用 `build_meta_human`（OPTIMIZED + LOW）；日志 19:52:18.689 打印组装成功，耗时 358.108s；内存中生成 250 个资产 | `mhc_step3_build_optimized_low.json`、`mhc_postbuild_inspect.json`、`ChaogeUE5.log` |
| 19:56:05–19:57:23 | `EditorAssetLibrary.save_directory` 保存 `/Game/Chaoge/Cast/MH_Bo_Optimized`：250 个资产全部落盘，493,912,128 B | `mhc_step4_save_built.json` |
| 19:59–20:04 | 只读核验蓝图、骨骼、面部 DNA、ControlRig、路径、哈希；确认 251 个 Cast 资产（1 候选 + 250 组装） | `mhc_step5_verify_built.json`、`mhc_step6_verify_detail.json`、`mhc_step7_verify_bp_bones.json`、`mhc_step8_verify_final.json`、`mhc_final_hashes.json` |
| 20:02:43 | 恢复已有 `MHC_Bo_Candidate` 角色编辑窗口（原为最小化，未新开窗口）并抓取预览截图 | `mhc_bo_preview_rigged_textured.png` |
| 20:03–20:04 | 核对剩余脏包：仅 2 个预览临时 Groom 纹理（不可加载/保存、不在磁盘、不在资产注册表）；无地图脏包 | `mhc_dirty_packages.json`、`mhc_dirty_textures_probe.json` |

## 3. 绑定复核与保存

- 对象：`/Game/Chaoge/Cast/MHC_Bo_Candidate.MHC_Bo_Candidate`（`MetaHumanCharacter`）
- 复核结果（19:37:11，`mhc_rig_status_check.json`）：
  - `is_object_added_for_editing = true`
  - `has_face_dna_blendshapes = true`
  - `can_build_meta_human = false`（此时仅因 `has_high_resolution_textures = false`，日志提示需先下载纹理源）
  - 枚举确认：`MetaHumanRigType.JOINTS_AND_BLEND_SHAPES = 1`；`MetaHumanDefaultPipelineType.OPTIMIZED = 1`；`MetaHumanQualityLevel.LOW = 0`
- 保存：`save_loaded_asset` / `save_asset` 均返回 true；`Content/Chaoge/Cast/MHC_Bo_Candidate.uasset` 9,399,677 → **49,188,218 B**（mtime 19:37:12）。
- 按用户要求：**登录前已提交且登录后成功，未重复提交 `request_auto_rigging`**。

## 4. 源纹理下载、核验与保存

- 请求：`MetaHumanCharacterEditorSubsystem.request_texture_sources(asset, {report_progress: True, blocking: False})`，与官方工具包 `MetaHumanCharacterEditorToolkit::RequestTextureSources` 相同参数（19:38:19）。
- 官方实现共发起 9 个面部请求 + 11 个身体请求，全部 2K 档（`Face: Albedo/Normal/Cavity/Anim. Maps 2k`，`Body: Albedo/Normal/Cavity/Masks 2k`）。
- 完成日志：
  - 19:42:32 身体源纹理完成，242.318 秒
  - 19:42:44 面部源纹理完成，252.928 秒
- 核验（19:43:50，`mhc_texture_status.json`）：
  - `has_high_resolution_textures = true`
  - `can_build_meta_human = true`（`can_build_meta_human(asset, True)` 无错误）
  - 面部 9 键：`Basecolor`、`Basecolor_Animated_CM1..3`、`Normal`、`Normal_Animated_WM1..3`、`Cavity`
  - 身体 11 键：`Body_Basecolor`、`Body_Normal`、`Body_Cavity`、`Body_Underwear_Basecolor/Normal/Mask`、`Chest_Basecolor/Normal/Cavity`、`Chest_Underwear_Basecolor/Normal`
  - `synthesized_face_textures` 与 `body_textures` 均已替换为高分辨率纹理对象
- 保存：49,188,218 → **146,489,824 B**（mtime 19:43:52）。

## 5. 正式组装（UE Optimized 低开销档）

- 调用：`MetaHumanCharacterEditorSubsystem.build_meta_human(asset, params)`
- 参数（`mhc_prebuild_check.json` 确认目标目录干净、`/Game/MetaHumans` 不存在、官方低档管线类可加载）：

| 参数 | 值 |
|---|---|
| `pipeline_type` | `OPTIMIZED`（UE Optimized；对应官方 `BP_DefaultLegacyPipeline_Low_C`） |
| `pipeline_quality` | `LOW` |
| `animation_system_name` | `AnimBP` |
| `absolute_build_path` | `/Game/Chaoge/Cast/MH_Bo_Optimized` |
| `name_override` | `Bo_UE_Optimized_Low` |
| `common_folder_path` | `/Game/Chaoge/Cast/MH_Bo_Optimized/Common` |
| `enable_wardrobe_item_validation` | `true` |

- 结果：19:46:20 开始，19:52:18 日志打印“MetaHuman 角色组装成功”（耗时 358.108s）。组装函数本身不落盘，随后使用官方 `EditorAssetLibrary.save_directory(only_if_is_dirty=False, recursive=True)` 于 19:56:05–19:57:23 保存全部 250 个资产（493,912,128 B）。
- 未创建 `/Game/MetaHumans`；未覆盖或移动任何旧资产。

### 输出路径

| 类别 | UE 路径 | 磁盘（相对 `ChaogeUE5/`） |
|---|---|---|
| 组装根 | `/Game/Chaoge/Cast/MH_Bo_Optimized` | `Content/Chaoge/Cast/MH_Bo_Optimized/` |
| 角色目录 | `/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low` | `Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/` |
| 蓝图 | `/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low` | `.../Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low.uasset`（204,524 B） |
| 身体网格 | `.../Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh` | `.../Body/SKM_MHC_Bo_Candidate_BodyMesh.uasset`（1,202,991 B） |
| 面部网格 | `.../Bo_UE_Optimized_Low/Face/SKM_MHC_Bo_Candidate_FaceMesh` | `.../Face/SKM_MHC_Bo_Candidate_FaceMesh.uasset`（901,318 B） |
| 服装网格 | `.../Bo_UE_Optimized_Low/Clothing/MHC_Bo_Candidate_Outfits` | `.../Clothing/MHC_Bo_Candidate_Outfits.uasset`（4,866,084 B） |
| 身体 DNA | `.../Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh_DNA` | `.../Body/SKM_MHC_Bo_Candidate_BodyMesh_DNA.uasset`（438,475 B） |
| 面部 DNA | `.../Bo_UE_Optimized_Low/Face/SKM_MHC_Bo_Candidate_FaceMesh_DNA` | `.../Face/SKM_MHC_Bo_Candidate_FaceMesh_DNA.uasset`（474,874 B） |
| 身体骨架 | `.../MH_Bo_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel` | `.../Common/Female/Medium/NormalWeight/Body/metahuman_base_skel.uasset`（82,913 B） |
| 面部骨架 | `.../MH_Bo_Optimized/Common/Face/Face_Archetype_Skeleton` | `.../Common/Face/Face_Archetype_Skeleton.uasset`（801,014 B） |
| Common 面部 DNA | `.../MH_Bo_Optimized/Common/Face/SKM_Face_DNA` | `.../Common/Face/SKM_Face_DNA.uasset`（11,048,701 B） |
| 面部 ControlRig | `.../MH_Bo_Optimized/Common/Face/Face_ControlBoard_CtrlRig` | `.../Common/Face/Face_ControlBoard_CtrlRig.uasset`（11,990,285 B） |

## 6. 产物核验

### 6.1 蓝图

- 资产：`/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low`（`Blueprint`）
- 生成类：`.../BP_Bo_UE_Optimized_Low.BP_Bo_UE_Optimized_Low_C`，`cdo_valid = true`，父类 `/Script/Engine.Actor`
- 状态：`BlueprintStatus.BS_UP_TO_DATE`
- 质量元数据：`EditorAssetLibrary.get_metadata_tag(bp, "MHExportQuality") = "Low"`
- 依赖（AssetRegistry 18 项）包含：
  - 新目录内：`Body/SKM_MHC_Bo_Candidate_BodyMesh`、`Face/SKM_MHC_Bo_Candidate_FaceMesh`、`Clothing/MHC_Bo_Candidate_Outfits`、服装 MI、`Grooms/Hair_S_SideSweptFringe` 及其 Binding/MI、`Common/Face/ABP_Face`、`Common/Animation/ABP_Clothing_PostProcess`、`Common/Animation/ABP_MH_LiveLink`
  - 引擎/插件类：`/Engine/EditorBlueprintResources/StandardMacros`、`/Script/HairStrandsCore`、`/Script/LiveLinkAnimationCore`、`/Script/LiveLinkInterface`、`/Script/MetaHumanSDKRuntime`
  - **无** `/MetaHumanCharacter/...` 插件资产依赖
- 说明：该 Legacy 模板蓝图的角色组件由 Construction Script 动态创建（模板变量 `body` / `face` / `root` / `skeletal_mesh`），CDO 上静态组件列表为空属模板机制；蓝图依赖、编译状态与元数据均已核验。

### 6.2 骨骼与网格

| 网格 | 类 | LOD | 骨骼数 | 根骨 | Morph Target | 材质槽 | 引用骨架 | 其他 |
|---|---|---|---|---|---|---|---|---|
| `SKM_MHC_Bo_Candidate_BodyMesh` | SkeletalMesh | 2 | 342 | `root` | 0 | 1（`body_shader_shader` → `MI_Body_Baked_VT`） | `metahuman_base_skel` | 物理资产 `PHYS_MHC_Bo_Candidate`；LOD 设置 `Body_LODSettings_Low` |
| `SKM_MHC_Bo_Candidate_FaceMesh` | SkeletalMesh | 2 | **875**（其中 **843** 根 `FACIAL_*` 面部绑定骨，其余 32 根为 `root`/`pelvis`/`spine_01..05`/`neck_01..02`/`head` 及上肢骨） | `root` | 0 | 4（`teeth_shader_shader`→`MI_Teeth_Baked`、`eyeLeft_shader_shader`→`MI_EyeL_Baked`、`eyeRight_shader_shader`→`MI_EyeR_Baked`、`head_LOD57_shader_shader`→`MI_Face_Skin_Baked_LOD5to7_VT`） | `Face_Archetype_Skeleton` | 物理资产 `PHYS_Face`；LOD 设置 `Face_LODSettings_Low` |
| `MHC_Bo_Candidate_Outfits` | SkeletalMesh | 4 | 342 | `Root` | 0 | 8（衬衫/短裤 MI） | `metahuman_base_skel` | — |

- 身体/服装骨骼链已核验：`root/Root → pelvis → spine_01..05 → neck_01 → neck_02 → head`，并含 `clavicle_l/r`、`upperarm_l/r` 等。
- 骨骼统计来自官方 `SkeletalMeshEditorSubsystem.list_bones`（解析 `SkeletalMeshEditorBoneInfo.name`）。

### 6.3 面部与 DNA

- 面部 Blend Shapes 由 **RigLogic DNA** 驱动，不是 UE SkeletalMesh Morph Target（因此 `morph_target_count = 0` 属官方 MetaHuman 机制）。
- 三个 DNA 资产（类 `DNA`）均加载成功，`rig_logic_configuration` 均为：
  - `load_joints: True`
  - `load_blend_shapes: True`
  - `load_animated_maps: True`
- 面部 ControlRig `Face_ControlBoard_CtrlRig`：加载成功，类 `ControlRigBlueprint`，状态 `BS_UP_TO_DATE`。
- 候选资产 `MHC_Bo_Candidate` 仍保持 `has_face_dna_blendshapes = true`、`has_high_resolution_textures = true`。

### 6.4 预览截图

- 文件：`Saved/ResidentReview/mhc_bo_preview_rigged_textured.png`（1936×1056，901,758 B，SHA-256 `037dce4f…81e8`）
- 画面：官方 MetaHuman Character 编辑器中的 Bo 真实预览，左侧状态显示：
  - “纹理源：最新”
  - “面部：反射率: 2k 法线: 2k 腔体: 2k 动画贴图: 2k”
  - “身体：反射率: 2k 法线: 2k 腔体: 2k 遮罩: 1k”
  - “绑定状态：关节和混合形状”
- 说明：截图取自已有 `MHC_Bo_Candidate` 角色编辑窗口（原为最小化，仅恢复显示，未新开窗口）。为控制内存/GPU 负荷，未再打开蓝图编辑器预览窗口；组装蓝图通过加载、状态、质量标签与依赖关系完成核验。

### 6.5 哈希清单（SHA-256 前 16 位，完整值见 `mhc_final_hashes.json`）

| 文件 | 字节 | SHA-256 前缀 | mtime |
|---|---|---|---|
| `MHC_Bo_Candidate.uasset` | 146,489,824 | `7b0078923378b8a1` | 19:43:52 |
| `BP_Bo_UE_Optimized_Low.uasset` | 204,524 | `a09668a75372f661` | 19:56:05 |
| `SKM_MHC_Bo_Candidate_BodyMesh.uasset` | 1,202,991 | `e7f1dc5222eae9f8` | 19:56:06 |
| `SKM_MHC_Bo_Candidate_FaceMesh.uasset` | 901,318 | `21c00865fdacaafc` | 19:56:05 |
| `MHC_Bo_Candidate_Outfits.uasset` | 4,866,084 | `e5473d562a9f5bfa` | 19:56:06 |
| `SKM_MHC_Bo_Candidate_BodyMesh_DNA.uasset` | 438,475 | `4066bc170e82c526` | 19:56:05 |
| `SKM_MHC_Bo_Candidate_FaceMesh_DNA.uasset` | 474,874 | `6cb9e92525f9a289` | 19:56:06 |
| `metahuman_base_skel.uasset` | 82,913 | `b4e2afa1432c0a08` | 19:56:10 |
| `Face_Archetype_Skeleton.uasset` | 801,014 | `d23a065160f255f4` | 19:56:12 |
| `SKM_Face_DNA.uasset` | 11,048,701 | `9e4f98bb56d5770b` | 19:57:15 |
| `Face_ControlBoard_CtrlRig.uasset` | 11,990,285 | `61946fe3176e53af` | 19:56:57 |
| `mhc_bo_preview_rigged_textured.png` | 901,758 | `037dce4f0e9f3a03` | 20:02:43 |

## 7. 异常与说明（均未阻断结果）

1. **组装函数返回时的 ControlRig 图修复提示**
   - 日志在 19:52:18.689 已打印“MetaHuman 角色组装成功”；随后 Python 调用抛出：
     `MetaHumanCharacterEditorSubsystem: /Game/Chaoge/Cast/MH_Bo_Optimized/Common/Face/Face_ControlBoard_CtrlRig : Cannot break link RerouteNode_19_1.Value -> SetControlVector2D_1_1.Vector.X in package ...`
   - 判定：发生在成功通知之后的非致命提示；250 个资产已在内存完整生成，随后全部保存；`Face_ControlBoard_CtrlRig` 加载成功且状态 `BS_UP_TO_DATE`，`BP_Bo_UE_Optimized_Low` 状态 `BS_UP_TO_DATE`、依赖与元数据正常。
2. **2 条 SM5 材质编译警告**
   - 保存期间日志对非当前激活平台 `PCD3D_SM5` 报 `MF_skin_fuzzApply`、`MF_skin_bakedInputs` 编译警告；无 `PCD3D_SM6` 编译失败。当前项目使用 D3D12/SM6，不影响使用。
3. **剩余 2 个“未保存”临时包**
   - `.../Bo_UE_Optimized_Low/T_PreBakedGroom_Color_LOD5to7` 与 `T_PreBakedGroom_NSR_LOD5to7` 为预览/蓝图加载过程中生成的临时 Groom 预烘焙纹理：`load_asset` 返回无效、`save_asset` 失败、磁盘无对应文件、AssetRegistry 不计入（Cast 资产 251 = 1 候选 + 250 组装）。不属于组装产物，未写入磁盘。
4. **角色编辑窗口恢复**
   - `MHC_Bo_Candidate` 角色编辑窗口此前为最小化状态（位于屏幕外）；为抓取预览截图使用 `ShowWindow(SW_SHOWNOACTIVATE)` 恢复显示，未新建窗口、未切换前台焦点、未关闭窗口。
5. **D3D12 设备移除**
   - 本次全程日志无 `D3D12 device removed` / `DXGI_ERROR`；编辑器 PID 24160 始终响应（最终 WS 约 17.4 GB / Private 约 30.1 GB，空闲物理内存约 1.8 GB）。

## 8. 约束遵守

- 仅使用常驻编辑器 **PID 24160**，通过 `Tools/ResidentReview/resident_mcp.py` 传真实 PID；每次连接校验 PID 与项目目录。
- 未重启、未关闭编辑器；未新开 UE 或游戏进程/窗口；未启动 PIE；未修改当前地图（仅 `/Engine/Maps/Entry`）。
- 未修改 `Config/`、`.uproject`、`Source/`、`Tools/OpenEditor.ps1`。
- 未付费、未代接受任何条款、未读取登录凭据；仅由编辑器插件按官方流程对 Bo 进行绑定与源纹理请求；未上传项目、小说、照片或其他角色数据。
- 保留官方 Bo 源预设、候选资产与项目原有内容；未触碰旧角色/控制器资产。
- 写入范围仅：`ChaogeUE5/Content/Chaoge/Cast/`（候选 + 新组装目录）、`ChaogeUE5/Tools/Cast/`、`ChaogeUE5/Saved/ResidentReview/`、`ChaogeUE5/Docs/MH_BO.md`。
- 未出现需用户确认的弹窗或条款；上轮遗留的“缺失项目设置”通知未点击“启用缺失”（未改配置）。

## 9. 只读复核命令

```powershell
# 在 E:\Projects\ThreeBody\ChaogeUE5 根目录执行（只读，不提交绑定/纹理/组装，不保存）
python Tools\Cast\run_via_resident_mcp.py --expected-pid 24160 --script Tools\Cast\verify_bo_assembly.py --timeout 180
# 结果：Saved\ResidentReview\mhc_final_verify.json
```

## 10. 给另一会话的备注

- 本次只完成绑定、源纹理下载、UE Optimized / Low 组装与工程核验；未对 Bo 的脸型/体型/造型做任何原著对照调整。
- 可直接使用的入口资产：`/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low`；可编辑的绑定/纹理源资产：`/Game/Chaoge/Cast/MHC_Bo_Candidate`（因已绑定，预设/建模操作需先按官方流程解除绑定）。
- 角色目录内已有 `BP_Bo_UE_Optimized_Low`、`Body/`、`Face/`、`Clothing/`、`Grooms/` 及烘焙纹理（Virtual Texture 资源，如 `T_Body_BC_VT`、`T_Head_LOD5to7_BC_VT` 等）；共享依赖全部位于 `.../MH_Bo_Optimized/Common/`，未依赖 `/MetaHumanCharacter` 插件资产。
