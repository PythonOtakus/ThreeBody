# Wenwang MetaHuman 组装内存预算方案（离线准备，尚未执行）

- 日期：2026-12-22（本机时间）
- 范围：仅离线研究、准备脚本/验证路径/回滚；**未运行 UE/MCP、未打开任何窗口、未构建、未改正式工程 Content/Config/Source/uproject/Tools/OpenEditor.ps1**。
- 目标：在不修改引擎、全局配置文件、Bo、其它角色、已保存源候选 `MHC_Wenwang_Candidate` 的前提下，用最少内存完成 Walter 的同一官方 `UE Optimized / Low` 资产装配（`/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low`）。
- 结论：**8192×8192 `T_Body_N_VT` 不是源纹理，而是默认 Low 管线对 Body 烘焙输出的 8K Virtual Texture**；用项目内复制的专属 Low 管线 + 两个烘焙设置副本即可把本次输出强制限到 2K 非 VT，并配合官方 cvar 串行化/限制烘焙并发。脚本、只读验证与回滚已全部准备在 `Stage/Characters/AssemblyBudget/`。

---

## 1. 结论摘要

| 问题 | 离线核查结论 |
|---|---|
| 8192 `T_Body_N_VT` 真正来源 | Walter 候选的源纹理确实全部是 2K（面部 9 键 + 身体 11 键均 2048×2048，见 `Saved/WenwangMHC/step4_readback_textures.json`）。8192×8192 是官方 `BP_DefaultLegacyPipeline_Low` 的 **Body 烘焙输出**：`T_Body_N`/`T_Body_SRMF` 通过 `EditorPipeline.MaterialBakingOptions.BodyBakingOptions.TextureResolutionsOverrides` 走 8K，`T_Body_BC` 走 `BodyDefaultMaterialBakingSettings_sRGB` 的 8K 默认输出；`_VT` 后缀来自该设置资产的 `OutputVirtualTextureName`，并因编辑器设置 `bUseVirtualTextures=true` 实际走 VT 分支。 |
| 4.6GB 峰值是什么 | 是引擎 TextureDerivedData 的 **构建内存估算**，不是源纹理常驻：`T_Body_BC_VT` 4481 MiB、`T_Body_N_VT` 4609 MiB、`T_Body_SRMF_VT` 4609 MiB；Bo 成功日志里还有每个 VT 资源 2987.666666 MiB 的额外记录，说明 VT 路径同时对三张 8K 身体纹理做多份构建/资源。估算函数为 `GetVirtualTextureRequiredMemoryEstimate`（`TextureBuildUtilities.cpp:487+`）。 |
| 为何 Bo 成功、Walter OOM | 两次调用参数完全相同、都走默认 Low 管线，Bo 日志也打印完全相同的 8192 `T_Body_BC_VT`/`T_Body_N_VT`/`T_Body_SRMF_VT` 与 4480.999983/4608.999984 MB 估算（`Saved/Logs/ChaogeUE5-backup-2026.12.21-12.13.58.log` 第 4602–4635 行）；Bo 当时资产编译可用内存约 3.5 GiB 并成功（第 4351–4352、4661–4731 行）。Walter 在 19:27:30 可用降到 1250 MiB、19:27:35 降到 280.9 MiB；随即 `T_Body_N_VT` 4609 MiB 估算 + 1 GiB 分配失败（`Saved/Logs/ThreeBody.log` 第 219651–219732 行），`AvailablePhysical` 仅 0.84 GiB、`AvailableVirtual`（提交余量）仅 0.36 GiB，`页面文件太小`。根因是**默认 Low 的 Body 8K VT 峰值 + 宿主提交余量不足**共同触发。 |
| 能否把本次输出强制限 2K | **能**。官方管线字段 `FMetaHumanMaterialBakingOptions.TextureResolutionsOverrides` 按 `OutputTextureName` 直接覆盖 TextureGraph 输出宽高（`MetaHumanDefaultEditorPipelineBase.cpp:2828–2845`）；`MaxTextureResolutions.Face` 可在生成后把面部合成源纹理降采样（`cpp:885–899`）。复制到项目内的专属管线设置这些字段只影响本次装配。 |
| 能否禁用 VT 而不改全局配置 | **能**。`TryBakeMaterials` 中所有 VT 分支都要同时满足 `bUseVirtualTextures`（全局 `MetaHumanCharacterEditorSettings`）和设置资产里的单输出/单材质标志：`OutputTexture.bOutputsVirtualTexture` / `BakedMaterial.bOutputsMaterialWithVirtualTextures`（`cpp:2528`、`2595`、`2813`、`2860`、`2873`）。把**复制到项目内的** `BodyDefaultMaterialBakingSettings_sRGB` / `FaceDefaultMaterialBakingSettings_sRGB` 副本里所有输出与材质的这两个标志设为 `false`，即可在完全不改 `bUseVirtualTextures`（也不写 Config）的情况下强制非 VT 输出（输出原名 `T_Body_BC`/`T_Body_N`/…，非 VT `MI_*_Baked`）。仅设全局 `bUseVirtualTextures=false` 既改全局设置，又不能把 8K 变 2K，单独不够。 |
| 专属 pipeline 如何选择 | 官方 C++ 有 `FMetaHumanCharacterEditorBuildParameters::PipelineOverride`，但它在 UE 5.9 是裸 `UPROPERTY()`（`MetaHumanCharacterBuild.h:84–85`），Python 的 `to_dict()`/`set_editor_property` 不暴露它（Bo 的 `Saved/ResidentReview/mhc_step3_build_optimized_low.json` 里 `build_params` 仅 7 个字段，无 `pipeline_override`；Python 5.9 属性写入按 `CPF_Edit|BlueprintVisible` 门禁）。`build_meta_human` 在 `PipelineOverride` 为空时用 `UMetaHumanCharacterPaletteProjectSettings.DefaultCharacterLegacyPipelines[Low]` 取类（`MetaHumanCharacterEditorSubsystem.cpp:2473–2511`、`MetaHumanCharacterBuild.cpp:1297–1345`）。该配置类本身没有 `BlueprintType/PythonType`，`unreal.MetaHumanCharacterPaletteProjectSettings` 在 5.9 中**不存在于 Python 模块**（已有证据 `Saved/ResidentReview/mhc_api_docs.json:141` 与 `mhc_prebuild_check.json:12` 为 `false`）；脚本因此通过官方 `unreal.load_class/find_object/load_object` 取得其 CDO 对象，并用反射原始属性名 `DefaultCharacterLegacyPipelines`（该属性为 `Config, EditAnywhere`，可读可写）访问；探针先只读验证该访问路径。仅在该**单次 `build_meta_human` 调用的进程内窗口**把 Low 项临时指向 `/Game/Chaoge/Cast/AssemblyBudget/BP_Wenwang_BudgetLow2K` 生成的类，调用后立即在 `finally` 还原并校验；不调用 `save_config`，Config 文件哈希前后逐字节比对。**这不是持久全局配置改动**；若要求连进程内临时映射切换也绝对禁止，则只能改用 C++/手工编辑器操作，超出本次不触碰源码/引擎的 Python-only 范围（已在脚本中以强校验与日志明确标注）。 |
| 纹理异步并发/压缩 | 用官方 cvar 在单次 build 窗口内临时设置并在 `finally` 还原：`Editor.AsyncTextureCompilationMaxConcurrency=1`、`Editor.AsyncAssetCompilationMaxConcurrency=1`、`Editor.AsyncAssetCompilationMaxMemoryUsage=2`（GB，`AssetCompilingManager.cpp:68–72`、`146–196`）、`mh.Assembly.EnableGCOnTextureBaking=1`（默认 true，`MetaHumanDefaultEditorPipelineBase.cpp:93–101`、`2898–2903`）。无任何 Config 落盘。 |
| 单步/分步组装 | 引擎没有暴露把 `build_meta_human` 拆成 Body/Face/烘焙多步的官方参数或 API；官方 `FMetaHumanCharacterEditorBuild::BuildMetaHumanCharacter` 一次完成全部装配，唯一扩展点是 `PipelineOverride`。未使用源码补丁、线程注入、私有接口。 |
| 结果 | 准备脚本在 `Stage/Characters/AssemblyBudget/`；离线 AST 语法检查全通过、宿主只读预检通过、回滚沙盒演练通过；**尚未在当前正式工程执行任何 UE 侧脚本或创建任何 `Content` 文件**。 |

---

## 2. 真正的来源、峰值与 Bo 对照证据

### 2.1 源纹理 ≠ 8K 烘焙纹理

- Walter 候选保存/回读证据：`Saved/WenwangMHC/step4_readback_textures.json`、`docs/UE5/MH_WENWANG.md` §4。
  - 源纹理面部 9 键、身体 11 键全部为 **2048×2048**；候选 146,662,465 B，SHA-256 `b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09`。
- 默认 Low 管线资产（引擎只读）：`E:\DevTools\UE_5.9\Engine\Plugins\MetaHuman\MetaHumanCharacter\Content\BuildPipeline\BP_DefaultLegacyPipeline_Low.uasset`
  - 资产类型为 Blueprint，父类 `MetaHumanDefaultPipelineLegacy`，其 `EditorPipeline` 为 `MetaHumanDefaultEditorPipelineLegacy`。
  - 资产字符串表包含 `BodyBakingOptions`、`FaceBakingOptions`、`MaterialBakingOptions`、`MaxTextureResolutions`、`TextureResolutionsOverrides`，Body 键包含 `T_Body_N`、`T_Body_SRMF`（`T_Body_BC` 不在覆盖表，走 graph 默认 8K），眼/牙键为低档覆盖。
  - 烘焙设置资产只读字符串：`Content\TextureGraphs\BodyDefaultMaterialBakingSettings_sRGB.uasset` 输出 `T_Body_BC`/`T_Body_BC_VT`、`T_Body_N`/`T_Body_N_VT`、`T_Body_SRMF`/`T_Body_SRMF_VT`、`T_Body_Scatter`/`T_Body_Scatter_VT`，烘焙材质 `MI_Body_Baked`/`MI_Body_Baked_VT`，含 `bOutputsVirtualTexture`、`OutputVirtualTextureName`、`bOutputsMaterialWithVirtualTextures`；`FaceDefaultMaterialBakingSettings_sRGB.uasset` 含 `T_Head_LOD5to7_*` 等（Low 实测为 1K/256）与眼/牙输出。
- 代码确认：
  - `MetaHumanDefaultEditorPipelineBase.h:105–123`：`FMetaHumanOutputTextureProperties` 的 `bOutputsVirtualTexture`、`OutputVirtualTextureName`、`OutputMaterialParameterNameVT`。
  - `MetaHumanDefaultEditorPipelineBase.h:194–202`：`EMetaHumanBuildTextureResolution`（256…8192）。
  - `MetaHumanDefaultEditorPipelineBase.h:430–464`：`FMetaHumanMaterialBakingOptions.BakingSettings` + `TextureResolutionsOverrides`（key = `OutputTextureName`）。
  - `MetaHumanDefaultEditorPipelineBase.h:469–477`：`MaxTextureResolutions.Face`；`571–577`：`MaxTextureResolutions`、`LODProperties`；`540–553`：`bBakeMaterials`、`MaterialBakingOptions`。
  - `MetaHumanDefaultEditorPipelineBase.cpp:2486–2500`：`TryBakeMaterials` 取 `UMetaHumanCharacterEditorSettings::ShouldUseVirtualTextures()`。
  - `MetaHumanDefaultEditorPipelineBase.cpp:2528–2535`、`2594–2598`：`bOutputsMaterialWithVirtualTextures && bUseVirtualTextures` 才用 VT 材质名，否则用非 VT `Material` 与 `OutputMaterialName`。
  - `MetaHumanDefaultEditorPipelineBase.cpp:2500`、`2780–2886`：仅当 `bUseVirtualTextures && OutputTexture.bOutputsVirtualTexture` 才用 `OutputVirtualTextureName` 作为 `OutputSettings->BaseName`、VT 材质参数并 `bSetToVirtual=true`；否则用 `OutputTextureName`、非 VT 参数、`bSetToVirtual=false`。
  - `MetaHumanDefaultEditorPipelineBase.cpp:2828–2845`：`TextureResolutionsOverrides.Find(OutputTexture.OutputTextureName)` 直接把 `OutputSettings->Width/Height` 设为覆盖枚举值。
  - `MetaHumanDefaultEditorPipelineBase.cpp:885–899`：`MaxTextureResolutions.Face` 在生成后调用 `DownsizeTexture` 降采样面部合成源纹理。
  - `MetaHumanDefaultEditorPipelineBase.cpp:2889–2903`：每个 TextureGraph 用 `UTG_AsyncExportTask` 同步阻塞执行；若 `mh.Assembly.EnableGCOnTextureBaking` 为 true 则逐 graph 触发 GC 降低峰值。
  - `MetaHumanCharacterEditorSettings.h:252–258` / `.cpp:278–289`：`bUseVirtualTextures` 注释与 `ShouldUseVirtualTextures()`（要求平台支持 VT、设置开启、且未启用静态光照）；本项目 `r.AllowStaticLighting=False`，所以默认生效。我们**不修改**该设置。
- 内存估算来源：
  - `TextureDerivedDataTask.cpp:1234–1271`：`GetBuildRequiredMemoryEstimate` 区分 `bVirtualStreamable`（VT）与 physical（非 VT）。
  - `TextureBuildUtilities.cpp:412+`（源数据字节）、`487+`（VT 估算，包含全 mip 源、RGBA32F 中间、tile/RDO 工作区、1024×1024 固定开销）、`707+`（非 VT 估算）。
  - 日志里的 `LogTexture ... 预估显存: 4608.999984 MB` 与 `LogAsyncCompilation ... [TextureDerivedData] ... + 4609.000 MiB` 正是这个估算，不是实际一直占用的显存。

### 2.2 Walter OOM 原始日志（只读证据）

`E:\Projects\ThreeBody\Saved\Logs\ThreeBody.log`（19:22:14 发起，UTC 日志 11:22–11:28）：

| 行号/时间 | 事件 |
|---|---|
| 219651 / 19:27:29.817 | `Exporting As UAsset: T_Body_BC_VT [Width: 8192 Height: 8192]` |
| 219659 / 19:27:30.426 | `T_Body_BC_VT (TFO_AutoDXT, 8192x8192 x1x1x1)` 预估 4480.999983 MB |
| 219656 / 19:27:30.301 | `LogAsyncCompilation ... [TextureDerivedData] ... +4481.000 MiB, 内存可用 = 1250.027344 MiB` |
| 219668–219670 / 19:27:33 | 同时 `Exporting As UAsset: T_Body_N_VT [8192x8192]` 与 `T_Body_SRMF_VT [8192x8192]` |
| 219673 / 19:27:35.009 | `[TextureDerivedData] ... +4609.000 MiB, 内存可用 = 280.855469 MiB` |
| 219676 / 19:27:35.141 | `T_Body_N_VT (TFO_BC5, 8192x8192 x1x1x1)` 预估 4608.999984 MB |
| 219677–219685 / 19:27:35.143 | `Freeing 32 MiB from backup pool`；`LogMemory MemoryStats: AvailablePhysical 899850240 (0.84 GiB); AvailableVirtual 387239936 (0.36 GiB); UsedPhysical 16148123648 (15.04 GiB); UsedVirtual 24749989888 (23.05 GiB)`；`Ran out of memory allocating 1073741824 (1024.0 MiB) ... 页面文件太小` |
| 219732–219744 / 19:28:40–44 | `Critical error` / `RequestExit` |

固定摘要也见 `Saved/WenwangMHC/incident_build_oom.json`、`docs/UE5/MH_WENWANG.md` §5–§6。19:22:14 发起时 `LogAsyncCompilation` 显示资产编译可用约 3127–3167 MiB；到 19:27:30 降到 1250 MiB、19:27:35 降到 280 MiB，而两张 8K VT 正在并行导出/编译。

### 2.3 Bo 成功日志对照（同一默认 Low 管线）

`E:\Projects\ThreeBody\Saved\Logs\ChaogeUE5-backup-2026.12.21-12.13.58.log`（UTC 日志 11:46–11:52，对应本机 19:46–19:52；`Saved/ResidentReview/mhc_step3_build_optimized_low.json`）：

| 行号/时间 | Bo（成功） | Walter（OOM） |
|---|---|---|
| 调用/参数 | 19:46:20 `build_meta_human`，`OPTIMIZED` + `LOW`，目标 `/Game/Chaoge/Cast/MH_Bo_Optimized`，`name_override=Bo_UE_Optimized_Low` | 19:22:14 同参数，目标 `/Game/Chaoge/Cast/MH_Wenwang_Optimized`，`name_override=Wenwang_UE_Optimized_Low` |
| 开始资产编译可用内存 | 行 4351–4352：约 3512–3522 MiB | 19:22:42：约 3127–3167 MiB；19:27:30：1250 MiB；19:27:35：280.9 MiB |
| 8K 身体烘焙 | 行 4602–4635：`T_Body_BC_VT` 8192 4480.999983 MB；`T_Body_N_VT` 8192 4608.999984 MB；`T_Body_SRMF_VT` 8192 4608.999984 MB；三张 VT 资源各 2987.666666 MB | 到 `T_Body_N_VT` 8192 4608.999984 MB 时 1 GiB 分配失败，未见完成 SRMF/VT 阶段 |
| 结果 | 行 4730–4731：19:52:18.689“MetaHuman角色组装成功”（358.108s）；250 个资产 493,912,128 B | 19:28:40 致命错误并退出；组装目录/蓝图未产生 |
| 结论 | 默认 Low 的 8K VT Body 烘焙确实能在本机 32GB/4GB 显存环境完成，但需要约 3.5 GiB 可用头寸并且遇过非致命 ControlRig 提示 | 同一烘焙在可用头寸崩溃到 0.36 GiB 提交余量时失败；单纯把问题归因于“源纹理太大”不成立，也不应重复云请求/改源候选 |

补充：Bo 的 `T_Body_BC_VT`、`T_Body_N_VT`、`T_Body_SRMF_VT` 与 Walter 完全同名同尺寸同估算，直接证明两者的 8192 输出来自同一默认 Low pipeline 路径而非角色差异。Bo 日志中面/眼/牙烘焙为 `T_Head_LOD5to7_N_VT` 1024、`T_Head_LOD5to7_BC_VT` 1024、`T_Head_LOD5to7_SRMF` 1024、Scatter 256/512，进一步证实 Low 默认只有 Body 是 8K 峰值。

---

## 3. 准备的专属修复（只针对本次角色）

### 3.1 将新建的资产（仅在操作员运行 `ue_prepare_budget_pipeline.py` 时创建）

全部位于独立的 `/Game/Chaoge/Cast/AssemblyBudget/`（磁盘 `Content/Chaoge/Cast/AssemblyBudget/`），与候选、Bo、其它角色隔离：

1. `/Game/Chaoge/Cast/AssemblyBudget/Wenwang_BodyBaking_2K_NoVT`
   - 复制自 `/MetaHumanCharacter/TextureGraphs/BodyDefaultMaterialBakingSettings_sRGB`。
   - 遍历 `texture_graphs[]`：
     - `output_textures[]`：`outputs_virtual_texture = false`（保留原输出名/文件夹/槽位/图节点）；
     - `baked_materials[]`：`outputs_material_with_virtual_textures = false`（保留非 VT `material` 源，脚本校验非空）。
   - 结果：Body 烘焙输出名字不带 `_VT`，使用官方非 VT baked material 与参数，无需改全局 `bUseVirtualTextures`。
2. `/Game/Chaoge/Cast/AssemblyBudget/Wenwang_FaceBaking_2K_NoVT`
   - 复制自 `/MetaHumanCharacter/TextureGraphs/FaceDefaultMaterialBakingSettings_sRGB`，同样把全部面部/眼/牙输出与材质的 VT 标志设为 false；Face 仍使用官方非 VT 烘焙设置（保持 Low 原有的 1K/512/256 低档图）。
3. `/Game/Chaoge/Cast/AssemblyBudget/BP_Wenwang_BudgetLow2K`
   - 复制自 `/MetaHumanCharacter/BuildPipeline/BP_DefaultLegacyPipeline_Low`（保留其 `MetaHumanDefaultEditorPipelineLegacy`、LOD 设置、骨骼/模板/材质引用等全部官方 Low 结构）。
   - 修改其生成类 CDO 的 `editor_pipeline`：
     - `material_baking_options.face_baking_options.baking_settings` → `/Game/.../AssemblyBudget/Wenwang_FaceBaking_2K_NoVT`
     - `material_baking_options.body_baking_options.baking_settings` → `/Game/.../AssemblyBudget/Wenwang_BodyBaking_2K_NoVT`
     - `body_baking_options.texture_resolutions_overrides`（保留原有键，新增/覆盖）：
       - `T_Body_BC` = `RES2048`
       - `T_Body_N` = `RES2048`
       - `T_Body_SRMF` = `RES2048`
       - `T_Body_Scatter` = `RES512`
     - `face_baking_options.texture_resolutions_overrides`（保留原 Low 眼/牙低档覆盖，新增/覆盖）：
       - `T_Head_LOD5to7_BC` = `RES1024`
       - `T_Head_LOD5to7_N` = `RES1024`
       - `T_Head_LOD5to7_SRMF` = `RES1024`
       - `T_Head_LOD5to7_Scatter` = `RES256`
     - `max_texture_resolutions.face`：保留 Low 原有更低值，任何 >2048 的条目 cap 到 `RES2048`（“Head 中间/合成源”上限 2K）。
     - `bBakeMaterials` 保持 `true`；`LODProperties`、`MaterialBakingOptions` 其它字段、骨骼/材质/质量结构全部保留。
   - 输出蓝图/网格/骨架/DNA/Common/蓝图名与路径仍为原计划：
     - 蓝本：`/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/BP_Wenwang_UE_Optimized_Low`
     - 目标目录：`/Game/Chaoge/Cast/MH_Wenwang_Optimized`
     - 角色名：`Wenwang_UE_Optimized_Low`
     - 共享依赖：`/Game/Chaoge/Cast/MH_Wenwang_Optimized/Common`
   - 注意：这是**预算档**，不是 Bo 默认 8K 输出的逐像素复刻：Body 主纹理从 8K VT 变为 2K 非 VT；Blueprint 结构仍是同一官方 Low 装配。输出资产名/依赖中会少掉 `_VT` 后缀（例如 `T_Body_N` 而非 `T_Body_N_VT`），这是预期结果，核验脚本会按新名/尺寸/非 VT 检查。

### 3.2 构建时的临时进程内参数（脚本自动还原，不落盘）

`ue_build_wenwang_budget.py` 在单次 `build_meta_human` 调用窗口内：

| 项 | 设置 | 依据/还原 |
|---|---|---|
| 专属 Low 管线选择 | 通过 `unreal.load_class`/`find_object`/`load_object` 取得 `UMetaHumanCharacterPaletteProjectSettings` CDO；进程内把原始反射属性 `DefaultCharacterLegacyPipelines[LOW]` 临时指向 `BP_Wenwang_BudgetLow2K.BP_Wenwang_BudgetLow2K_C` | `GetDefaultPipelineClass` 从该映射取类（`MetaHumanCharacterBuild.cpp:1297–1345`）；该类未导出到 `unreal` 模块（`mhc_api_docs.json:141=false`），脚本对 CDO 先试 snake 名再试原始 C++ 名 `DefaultCharacterLegacyPipelines`；该属性带 `CPF_Edit`，可写。调用后 `finally` 用原映射恢复并校验回读等于 `BP_DefaultLegacyPipeline_Low`；不使用 `save_config`，脚本对比 `Config/*.ini` 前后 SHA-256。仅对本次 build 生效；编辑器若崩溃，内存变化随进程消失，Config 未写。 |
| `mh.Assembly.EnableGCOnTextureBaking` | `1` | 默认 true，确保每个 TextureGraph 后 GC（`MetaHumanDefaultEditorPipelineBase.cpp:2898–2903`）。 |
| `Editor.AsyncTextureCompilationMaxConcurrency` | `1` | 官方标准纹理异步编译并发 cvar（`TextureCompiler.cpp:27–35,69–81`；`AsyncCompilationHelpers.cpp:365–391`），强制纹理编译串行，避免 N/SRMF 两张同时占峰值。 |
| `Editor.AsyncAssetCompilationMaxConcurrency` | `1` | 官方资产编译并发 cvar（`AssetCompilingManager.cpp:47–52`），让后续骨骼/网格编译也单任务。 |
| `Editor.AsyncAssetCompilationMaxMemoryUsage` | `2`（GB） | 官方硬内存预算 cvar（`AssetCompilingManager.cpp:68–72,146–196`）；单任务超过限制时仍会单任务运行并告警，不会死锁。 |

运行时脚本会校验全部 cvar 读回值和映射还原；`temporary_state_restored`、`config_unchanged` 不通过则整体 `success=false`。

### 3.3 为何不用其它官方选项单独解决

- **全局 `MetaHumanCharacterEditorSettings.bUseVirtualTextures=false`**：官方选项但属于全局编辑器设置（且 `defaultconfig`），单独使用仍不能改变 Low 管线里 Body 的 8K `TextureResolutionsOverrides`/graph 输出；8K 非 VT 纹理构建估算仍是数 GiB，且全局设置可能影响其它角色/预览；本方案不修改它。
- **`FMetaHumanCharacterEditorBuildParameters::PipelineOverride`**：官方 C++ 字段，本应是逐次 build 最干净的选择；但 5.9 中裸 `UPROPERTY()` 不向 Python 暴露，`to_dict()` 无此键，且 Python 属性写门禁（`PropertyAccessUtil.cpp` 要求 `CPF_Edit|CPF_BlueprintVisible|CPF_BlueprintAssignable`；`FWriteScope`/`PyWrapperStruct.cpp`）会拒绝写入。未使用任何反射内存 hack/私有接口；改为上述短窗口官方 CDO 映射切换。
- **修改默认管线/烘焙设置插件资产**：属于修改引擎内容，禁止；改为项目内复制。
- **直接改 `Config/*.ini` / Project Settings**：禁止且不可接受；未做。
- **单步组装 / 分步烘焙**：引擎没有公开的分步 `build_meta_human` 参数（`MetaHumanCharacterBuild.cpp:1389+` 一次完成全部）；`assemble_for_preview` 只做预览集合、不是输出资产；未使用非官方拆分。
- **重复云请求/重启/杀进程/改虚拟内存**：全部未做，也不在修复脚本中。

---

## 4. 可定量预检的提交/物理内存余量建议

`preflight_host.py` 只读 `GlobalMemoryStatusEx`（物理 + 提交），并按引擎无硬限制时的公式计算：

```text
asset_compile_available = min(AvailablePhysical, AvailableCommit) - 64 MiB
```

阈值（依据：实测 8K VT 单张 Body 纹理构建估算 4481–4609 MiB；8192→2048 像素数 1/16，非 VT 2K 每张估算约 0.3–0.55 GiB；构建脚本把纹理/资产编译串行并把异步编译硬上限设为 2 GB；Bo 在资产编译可用约 3.5 GiB 时成功；Walter 在提交余量 0.36 GiB / 资产编译可用 0.28 GiB 时失败）：

| 等级 | 条件 | 行动 |
|---|---|---|
| **GREEN_RECOMMENDED** | `AvailablePhysical >= 4 GiB` 且 `AvailableCommit >= 4 GiB` 且 `asset_compile_available >= 2 GiB` | 推荐执行；4 GiB 约 8× 单张 2K 纹理估算，且不低于 Bo 成功的 3.5 GiB 可用头寸。 |
| **YELLOW_OPERATOR_ACK_REQUIRED** | 满足硬下限但未达 GREEN（即物理/提交 ≥2 GiB 且资产编译可用 ≥2 GiB，但有任一项 <4 GiB） | 仅预算档可执行，需操作员知情确认；先请用户/管理员释放其它程序内存；**不要自动关闭/终止任何进程**。 |
| **RED_DO_NOT_BUILD** | `AvailablePhysical < 2 GiB` 或 `AvailableCommit < 2 GiB` 或 `asset_compile_available < 2 GiB` | 禁止发起 build；保留现场等待内存条件改善。2 GiB 硬下限约 4× 单张 2K 纹理估算。 |

离线只读快照（`Stage/Characters/AssemblyBudget/Reports/host_preflight_readonly.json`，2026-12-22 20:31 记录）：`AvailablePhysical=16.375 GiB`、`AvailableCommit=9.065 GiB`、`asset_compile_available=9218.6 MiB` → 内存等级 `GREEN_RECOMMENDED`；但 `budget_assets_prepared=false`、`ready_for_budget_build=false`（因为尚未运行 prepare，AssemblyBudget 资产未创建，这是离线准备态应有的结果）。操作员在重启/使用常驻编辑器后必须**重新运行** preflight：编辑器自身会占内存，且其它程序可能变化。 

建议每次 build 前连续记录 2 次（间隔 10–15 秒）均达到目标；预检还会核对候选/Bo/Config/Source/uproject/OpenEditor 哈希并确认 `build_root_exists=false`、预算资产已就绪；任一受保护路径不符即不 build。

---

## 5. 操作员执行步骤（唯一常驻编辑器操作员使用）

> 全部命令只通过已有常驻编辑器的官方本地 MCP（`Tools/ResidentReview/resident_mcp.py`）和 Stage 脚本执行；`run_resident_script.py` 每次校验 MCP 报告的真实 PID/项目目录、拒绝 PIE，日志写 `Saved/AssemblyBudget/mcp_logs/`。**不自动启动/关闭/重启/终止编辑器或独立游戏，不打开预览窗口。**
> 将 `<PID>` 替换为当前常驻 `UnrealEditor.exe` 的真实 PID；不要沿用旧 PID 11876/24160。先运行：
> ```powershell
> python Tools\ResidentReview\status.py --expected-pid <PID> --json
> ```
> 预期 `editorPid=<PID>`、`projectDirectory=E:/Projects/ThreeBody/`、`pieRunning=false`、`pieWorldCount=0`。
> 以下均在项目根目录 `E:\Projects\ThreeBody` 执行。

### 5.1 只读预检 + 探针（不改任何资产）

```powershell
# 宿主只读：内存门槛 + 受保护哈希；写报告到 Saved/AssemblyBudget/
python Stage\Characters\AssemblyBudget\preflight_host.py --json --output Saved\AssemblyBudget\host_preflight_pre_<stamp>.json

# 编辑器只读探针：输出默认 Low 管线当前值/烘焙设置/VT 标志/候选状态/cvars
python Stage\Characters\AssemblyBudget\run_resident_script.py --expected-pid <PID> --script Stage\Characters\AssemblyBudget\ue_probe_assembly_budget.py --label probe_budget --timeout 120
```
确认返回/报告 `Saved\AssemblyBudget\probe_latest.json`：候选磁盘哈希/体积正确、`has_face_dna_blendshapes=true`、`has_high_resolution_textures=true`、`budget_root_exists_ue=false`、`build_root_exists_ue=false`、默认 Low 管线存在，并记录默认 Body/Face override 与设置输出名供对照；同时确认 `palette_settings_access.cdo_found=true` 且记录了 `default_character_legacy_pipelines` 中 Low 的类路径。注意：只读探针不会 `try_add_object_to_edit`，所以新开编辑器里可能出现 `is_object_added_for_editing=false`、`can_build_meta_human=false`，这是只读状态的正常现象；真正的就绪检查由 build 脚本在 `try_add_object_to_edit` 后执行。该步骤不保存/不创建资产。

### 5.2 创建专属预算管线与烘焙设置（首次应用改动）

```powershell
python Stage\Characters\AssemblyBudget\run_resident_script.py --expected-pid <PID> --script Stage\Characters\AssemblyBudget\ue_prepare_budget_pipeline.py --label prepare_budget --timeout 180

# 只读核对专属资产标志、override、候选/Bo/Config 未变
python Stage\Characters\AssemblyBudget\run_resident_script.py --expected-pid <PID> --script Stage\Characters\AssemblyBudget\ue_verify_budget_pipeline.py --label verify_budget_pipeline --timeout 120
```
- `ue_prepare_budget_pipeline.py` 在创建前写独立哈希清单 `Saved/AssemblyBudget/backup_manifest_pre_prepare_<stamp>.json`，拒绝覆盖已存在路径/注册资产；仅新增 `Content/Chaoge/Cast/AssemblyBudget/` 下 3 个 `.uasset`；`Saved/AssemblyBudget/prepare_budget_pipeline_latest.json` 记录前后哈希。
- 期望 `verify_budget_pipeline.json` 中 `success=true`、所有 `checks=true`；若任一失败，不要 build，先看报告/回滚。

### 5.3 重新预检 + 预算构建 + 自动落盘

```powershell
# 再次做内存门禁（此时 budget_assets_prepared 应为 true、build_root_absent 应为 true）
python Stage\Characters\AssemblyBudget\preflight_host.py --json --output Saved\AssemblyBudget\host_preflight_build_<stamp>.json

# 单次官方 build_meta_human + 自动 save_directory；timeout 设为 900s
python Stage\Characters\AssemblyBudget\run_resident_script.py --expected-pid <PID> --script Stage\Characters\AssemblyBudget\ue_build_wenwang_budget.py --label build_budget_low --timeout 900
```
- 仅在内存等级 GREEN（或操作员明确确认 YELLOW 且不低于硬下限）时运行。
- 脚本内部会：守卫候选/目标目录/预算资产 → 进程内临时切换 Low 管线类 → 临时设置 4 个 cvar → 调用一次 `build_meta_human` → **立即在 `finally` 还原映射与 cvar 并校验** → 检查内存中资产 → `save_directory` 落盘 → 计算文件清单 → 校验候选/Bo/Config 哈希未变。Bo/Walter 同款 ControlRig 非致命提示会被捕获记录为 `build_exception`，只要内存资产非空且保存成功仍继续，不重试。
- 产物报告：`Saved/AssemblyBudget/build_budget_low_latest.json`、`Saved/AssemblyBudget/built_files_manifest_budget_<stamp>.json`。期望 `success=true`、`temporary_state_restored=true`、`candidate_intact=true`、`bo_intact=true`、`config_unchanged=true`、`on_disk_asset_count>0`、`metahumans_dir_exists=false`。
- 若失败/OOM：**不要关闭/重启进程、不要杀进程、不要重复云请求**；保留日志，按 §8 回滚；此时若编辑器已退出，只读日志/磁盘状态后由用户/管理员决定何时重新打开常驻编辑器。

### 5.4 只读验收 + 释放编辑态 + 后置宿主校验

```powershell
python Stage\Characters\AssemblyBudget\run_resident_script.py --expected-pid <PID> --script Stage\Characters\AssemblyBudget\ue_verify_budget_assembly.py --label verify_budget_assembly --timeout 300

# 可选：只读复核原 Wenwang step7 脚本（若存在）
python Stage\Characters\AssemblyBudget\run_resident_script.py --expected-pid <PID> --script Saved\WenwangMHC\ue_step7_verify_asset.py --label verify_legacy_step7 --timeout 180

# 释放候选编辑态（不保存/不关闭编辑器/不打开窗口）
python Stage\Characters\AssemblyBudget\run_resident_script.py --expected-pid <PID> --script Saved\WenwangMHC\ue_step8_release_editing.py --label release_editing --timeout 120

# 后置只读哈希/内存报告
python Stage\Characters\AssemblyBudget\preflight_host.py --json --output Saved\AssemblyBudget\host_preflight_post_<stamp>.json
```
（后置报告中 `budget_root_exists`/`build_root_exists` 会为 `true`，`ready_for_budget_build=false` 属预期；重点确认 `all_protected_checks_ok=true`、候选/Bo/Config 哈希与预检快照一致。）
- `ue_verify_budget_assembly.py` 只读加载资产（不打开预览），验证蓝图 `MHExportQuality=Low`/`BS_UP_TO_DATE`、身体/面部/服装网格与骨骼、DNA 三 flags、ControlRig、Groom 数、Body 2K 非 VT 纹理（`T_Body_BC/N/SRMF` ≤2048，`T_Body_Scatter` ≤512）、Head 1K 非 VT（`T_Head_LOD5to7_BC/N/SRMF` ≤1024，Scatter ≤256）、输出无 `*_VT`、预算设置/管线完好、Low 管线查找已恢复默认、候选/Bo/Config 未变、无 `/Game/MetaHumans`。报告：`Saved/AssemblyBudget/verify_budget_assembly.json`，期望 `success=true` 且所有 `checks=true`。
- 注意：若旧 `ue_step7_verify_asset.py` 检查 `dependencies_include_plugin_metahuman_content` 或名称假定 `_VT` 可能与预算非 VT 输出不同；以 `ue_verify_budget_assembly.py` 的预算验收为准，step7 仅作为参考记录。
- Python 反射说明：`UMetaHumanMaterialBakingSettings`、`FMetaHumanTextureGraphOutputProperties`、`FMetaHumanOutputTextureProperties`、`FMetaHumanBakedMaterialProperties` 等自定义类/结构体在 5.9 未带 `BlueprintType/PythonType`，不会作为 `unreal.XXX` 模块属性出现；脚本统一使用 `get_editor_property`/`set_editor_property` 的原始 C++ 属性名（如 `TextureGraphs`、`bOutputsVirtualTexture`）并进行逐项读回断言，避免依赖 Python 自动 snake_case 映射。若版本差异导致任何属性不存在，脚本会在修改/构建前失败并给出 traceback，不会静默继续。
- **不要运行旧的 `Saved\WenwangMHC\rollback.py` 作为本次回滚**（它会删除已保存候选 `MHC_Wenwang_Candidate.uasset`）；本次只用 §8 的 `rollback_assembly_budget.py`。

---

## 6. 精确只读验证路径清单

### 6.1 文件系统/哈希（宿主只读）

| 检查对象 | 精确路径 | 预期/当前基线 |
|---|---|---|
| Walter 源候选（禁止改） | `Content\Chaoge\Cast\MHC_Wenwang_Candidate.uasset` | 146,662,465 B；SHA-256 `b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09` |
| Bo 候选（禁止改） | `Content\Chaoge\Cast\MHC_Bo_Candidate.uasset` | 146,489,824 B；SHA-256 `7b0078923378b8a19287b48d71cb36ed9af7f374a9e2d6f560283013e6963e5a` |
| Bo 组装（禁止改） | `Content\Chaoge\Cast\MH_Bo_Optimized\` | 250 文件，493,912,128 B（预检记录 combined SHA-256；前后一致） |
| 本次预算管线/设置（新增，可回滚） | `Content\Chaoge\Cast\AssemblyBudget\BP_Wenwang_BudgetLow2K.uasset`、`Wenwang_BodyBaking_2K_NoVT.uasset`、`Wenwang_FaceBaking_2K_NoVT.uasset` | 执行 prepare 前不存在；执行后 3 文件，哈希见 `Saved\AssemblyBudget\prepare_budget_pipeline_latest.json` |
| 本次预算组装（新增，可回滚） | `Content\Chaoge\Cast\MH_Wenwang_Optimized\` | 执行 build 前不存在；执行后由 `verify_budget_assembly.json` 与 `built_files_manifest_budget_*.json` 记录 |
| 全局配置（禁止改） | `Config\DefaultEngine.ini`、`Config\DefaultGame.ini`、`Config\DefaultInput.ini`、`Config\DefaultUnrealSharp.ini` | 预检当前 SHA-256 见 `Stage\Characters\AssemblyBudget\Reports\host_preflight_readonly.json`；prepare/build/verify 前后逐文件对比 |
| 工程/工具（禁止改） | `ThreeBody.uproject`、`Tools\OpenEditor.ps1` | 当前 SHA-256 见 `Reports\host_preflight_readonly.json` |
| 源码/原 Stage（禁止改） | `Source\`（42 文件，3,516,351 B）、`Stage\Characters\WenwangCast\`（26 文件，20,392,667 B） | 预检树摘要见 `Reports\host_preflight_readonly.json` |
| 事故证据 | `Saved\WenwangMHC\incident_build_oom.json`、`Saved\WenwangMHC\baseline_diff_final.json`、`Saved\WenwangMHC\baseline_manifest.json`、`Saved\WenwangMHC\step4_readback_textures.json` | 基线 `ok=true`；候选源 9+11 键 2048×2048 |
| 日志证据 | `Saved\Logs\ThreeBody.log`（第 219651–219732 行）、`Saved\Logs\ChaogeUE5-backup-2026.12.21-12.13.58.log`（第 4351–4352、4602–4635、4661–4731 行）、`Saved\ResidentReview\mhc_step3_build_optimized_low.json`、`Saved\ResidentReview\mhc_final_hashes.json` | 见 §2 |

### 6.2 UE 资产路径（只读）

- 源候选：`/Game/Chaoge/Cast/MHC_Wenwang_Candidate`（`has_face_dna_blendshapes`、`has_high_resolution_textures`、`can_build_meta_human` 均应为 true；不被保存/修改）。
- 专属预算资产（prepare 后）：`/Game/Chaoge/Cast/AssemblyBudget/BP_Wenwang_BudgetLow2K`、`/Game/Chaoge/Cast/AssemblyBudget/Wenwang_BodyBaking_2K_NoVT`、`/Game/Chaoge/Cast/AssemblyBudget/Wenwang_FaceBaking_2K_NoVT`。
- 组装产物（build 后）：
  - 蓝图：`/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/BP_Wenwang_UE_Optimized_Low`
  - 身体网格：`.../Wenwang_UE_Optimized_Low/Body/SKM_MHC_Wenwang_Candidate_BodyMesh`
  - 面部网格：`.../Wenwang_UE_Optimized_Low/Face/SKM_MHC_Wenwang_Candidate_FaceMesh`
  - 服装：`.../Wenwang_UE_Optimized_Low/Clothing/MHC_Wenwang_Candidate_Outfits`
  - DNA/骨骼/ControlRig 预期路径同 `Saved/WenwangMHC/ue_step7_verify_asset.py` 常量（`.../Common/Face/...` 等）。
  - 期望 Body 烘焙纹理（非 VT 名）：`.../Body/Baked/T_Body_BC`、`T_Body_N`、`T_Body_SRMF`（2048×2048，`virtual_texture_streaming=false`）、`T_Body_Scatter`（512）；Face：`.../Face/Baked/T_Head_LOD5to7_BC/N/SRMF`（1024）、`T_Head_LOD5to7_Scatter`（256）；输出目录不应存在 `*_VT` 纹理。实际数据以 `Saved\AssemblyBudget\verify_budget_assembly.json` 的 `texture_checks` 为准。
- 防污染：`/Game/MetaHumans` 与磁盘 `Content\MetaHumans` 必须不存在；`/Game/Chaoge/Cast/MH_Bo_Optimized` 与 `MHC_Bo_Candidate` 不变。

### 6.3 引擎只读源码依据（`E:\DevTools\UE_5.9`）

- `Engine\Plugins\MetaHuman\MetaHumanCharacter\Source\MetaHumanCharacterEditor\Public\Subsystem\MetaHumanCharacterBuild.h:25–86`（`FMetaHumanCharacterEditorBuildParameters`，`PipelineOverride` 为裸 `UPROPERTY()`）。
- `...\MetaHumanCharacterEditor\Private\MetaHumanCharacterEditorSubsystem.cpp:2473–2511`（`build_meta_human` 默认管线解析入口）。
- `...\MetaHumanCharacterEditor\Private\Subsystem\MetaHumanCharacterBuild.cpp:1297–1345`（`DefaultCharacterLegacyPipelines`）、`1389–1467`（一次完成组装，`PipelineOverride` 设置 `Collection->SetPipeline`）。
- `...\MetaHumanDefaultEditorPipeline\Public\MetaHumanDefaultEditorPipelineBase.h:37–124,193–202,427–477,536–577`。
- `...\MetaHumanDefaultEditorPipeline\Private\MetaHumanDefaultEditorPipelineBase.cpp:93–101,885–899,1002–1013,2486–2500,2528–2535,2594–2598,2813–2873,2828–2845,2889–2903`。
- `...\MetaHumanCharacter\Public\MetaHumanCharacterAssemblySettings.h:23–62`（`AssemblySettings` 只暴露类型/质量/路径/名称，纹理分辨率在 pipeline）。
- `...\MetaHumanCharacterEditor\Public\MetaHumanCharacterEditorSettings.h:252–258`、`...\Private\MetaHumanCharacterEditorSettings.cpp:278–289`（`bUseVirtualTextures` / `ShouldUseVirtualTextures`）。
- `...\MetaHumanCharacterPalette\Public\MetaHumanCharacterPaletteProjectSettings.h`（`DefaultCharacterLegacyPipelines` 是 `Config, EditAnywhere` 的 `TMap<EMetaHumanQualityLevel, TSoftClassPtr<UMetaHumanCollectionPipeline>>`）。
- `Engine\Source\Developer\TextureBuildUtilities\Private\TextureBuildUtilities.cpp:412+,487+,707+`；`Engine\Source\Runtime\Engine\Private\TextureDerivedDataTask.cpp:1234–1271`。
- `Engine\Source\Runtime\Engine\Private\AssetCompilingManager.cpp:47–72,146–196`；`Engine\Source\Runtime\Engine\Private\AsyncCompilationHelpers.cpp:365–391`；`Engine\Source\Runtime\Engine\Private\TextureCompiler.cpp:27–35,69–81`。
- `Engine\Source\Runtime\CoreUObject\Private\UObject\PropertyAccessUtil.cpp`（`CanSetPropertyValue` 的 `CPF_Edit|CPF_BlueprintVisible|CPF_BlueprintAssignable` 门禁）与 `Engine\Plugins\Experimental\PythonScriptPlugin\Source\PythonScriptPlugin\Private\PyWriteScope.cpp`（Python 写门禁）。
- 默认资产只读：`Engine\Plugins\MetaHuman\MetaHumanCharacter\Content\BuildPipeline\BP_DefaultLegacyPipeline_Low.uasset`、`Content\TextureGraphs\BodyDefaultMaterialBakingSettings_sRGB.uasset`、`FaceDefaultMaterialBakingSettings_sRGB.uasset`。

---

## 7. `Stage/Characters/AssemblyBudget/` 文件清单与实现说明

| 文件 | 用途 |
|---|---|
| `README.md` | 本报告。 |
| `preflight_host.py` | 宿主只读内存门槛（物理/提交/资产编译可用）+ 候选/Bo/Config/Source/uproject/OpenEditor 哈希 + 路径状态；不启动 UE/MCP。 |
| `run_resident_script.py` | 通用宿主 runner：显式 `--expected-pid`，经 `Tools/ResidentReview/resident_mcp.py` 校验 PID/项目目录/拒绝 PIE，执行 UE Python 并写 `Saved/AssemblyBudget/mcp_logs/`。 |
| `ue_probe_assembly_budget.py` | 只读探针：候选状态/默认 Low 管线结构/默认烘焙设置/输出名/VT 标志/当前 cvars；写 `Saved/AssemblyBudget/probe_latest.json`。 |
| `ue_prepare_budget_pipeline.py` | 创建 3 个专属预算资产并保存；创建前写独立 `backup_manifest_pre_prepare_<stamp>.json`；只读回读/受保护哈希校验；写 `prepare_budget_pipeline_latest.json`。 |
| `ue_verify_budget_pipeline.py` | 只读验证专属资产：VT 全关、Body 2K/512、Head 1K/256、Face 源≤2K、软引用指向副本、受保护未变；写 `verify_budget_pipeline.json`。 |
| `ue_build_wenwang_budget.py` | 守卫 → 进程内临时换 Low 管线映射与 4 个官方 cvar → 单次 `build_meta_human` → `finally` 恢复并校验 → `save_directory` → 写 `build_budget_low_latest.json` 与 `built_files_manifest_budget_<stamp>.json`。 |
| `ue_verify_budget_assembly.py` | 只读验收：蓝图/网格/骨骼/DNA/ControlRig/Groom/关键路径、2K 非 VT 纹理尺寸与无 `_VT`、预算资产完好、配置/候选/Bo 未变、Low 管线查找已恢复；写 `verify_budget_assembly.json`。 |
| `rollback_assembly_budget.py` | 删除新增专用路径的回滚；默认 dry-run；拒绝 baseline/Bo/候选/Config/Source/uproject/Stage/Characters/WenwangCast；保留日志除非 `--include-logs`；日志报告 `--output`。 |
| `rollback_drill.py` | 在临时沙盒演练 rollback（不碰正式工程）；写 `Reports/rollback_drill.json`。 |
| `Reports/syntax_check.json` | 全部脚本纯 AST 语法检查结果（9/9 ok）。 |
| `Reports/host_preflight_readonly.json` | 离线只读预检快照（内存/哈希/路径/门槛；当前非执行态）。 |
| `Reports/rollback_drill.json` | 回滚沙盒演练结果（dry-run 不删、execute 仅删新增、受保护全部保留）。 |
| `Reports/prepared_files_manifest.json` | 本目录准备文件清单与 SHA-256（见文末）。 |

---

## 8. 还原方式与回滚保证

### 8.1 自动/临时状态还原

- **进程内管线映射与 4 个 cvar**：`ue_build_wenwang_budget.py` 的 `finally` 在 `build_meta_human` 返回或抛异常后立即恢复：把 `DefaultCharacterLegacyPipelines` 原快照写回并回读确认是 `BP_DefaultLegacyPipeline_Low`，把 cvar 恢复原值并回读；记录 `temporary_state_restored`、`project_settings_pipeline_restore_readback`、`cvars_after`、`restore_errors`。不调用 `save_config`；若编辑器进程在 build 中崩溃，进程内状态随进程消失，`Config/*.ini` 仍未被写入。
- **配置/候选/Bo**：prepare/build/verify 都对比 `Config` 文件哈希、候选 SHA-256（`b0309c…`）、Bo 候选 SHA-256（`7b007892…`）；不通过则报告 `success=false`。所有写操作只允许出现在新增的 `Content/Chaoge/Cast/AssemblyBudget/` 和 `Content/Chaoge/Cast/MH_Wenwang_Optimized/`，以及日志 `Saved/AssemblyBudget/`。

### 8.2 手工回滚命令

```powershell
# 默认 dry-run，只打印将删除项
python Stage\Characters\AssemblyBudget\rollback_assembly_budget.py --targets all

# 仅删除本次预算管线/烘焙设置副本（保留 build 输出用于分析）
python Stage\Characters\AssemblyBudget\rollback_assembly_budget.py --targets pipeline --execute

# 仅删除 build 输出（保留预算管线，便于条件改善后重试且无需重新 prepare）
python Stage\Characters\AssemblyBudget\rollback_assembly_budget.py --targets build --execute

# 完整删除本次新增的预算资产 + 构建输出（保留候选、Bo、Config、Stage 脚本与日志）
python Stage\Characters\AssemblyBudget\rollback_assembly_budget.py --targets all --execute

# 如确实要连 Saved/AssemblyBudget 日志一并清除，需显式加 --include-logs（不建议，日志是证据）
```
- 回滚脚本会拒绝 `Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset`、`MHC_Bo_Candidate.uasset`、`MH_Bo_Optimized/**`、`Config/`、`Source/`、`Tools/OpenEditor.ps1`、`Stage/Characters/WenwangCast/`、`Stage/Characters/AssemblyBudget/`、`ThreeBody.uproject`；也拒绝删除 baseline manifest 中任何路径。
- 回滚后再次运行 `python Stage\Characters\AssemblyBudget\preflight_host.py --json`，核对候选/Bo/Config 哈希与初始相同（文件 `Reports\host_preflight_readonly.json` 为初始快照对照）。
- **切勿使用旧 `Saved\WenwangMHC\rollback.py`** 做本次预算回滚；它按旧任务定义会删除候选文件。
- 若希望恢复成“从未准备过预算资产”的状态：`--targets all --execute`；若只 build 失败需要重试：`--targets build --execute`，保留已准备管线；**不要重复任何云端绑定/纹理请求**（候选已完整保存）。

---

## 9. 离线验证结果与边界声明

- 已执行（全部非 UE、非 MCP、非窗口、非构建）：
  - Python AST 语法解析：9 个脚本全部 `ok=true`，见 `Stage\Characters\AssemblyBudget\Reports\syntax_check.json`。
  - 宿主只读预检：候选/Bo/Config/Source/uproject/OpenEditor 哈希全部符合预期，`build_root_exists=false`、`budget_root_exists=false`，内存 `GREEN_RECOMMENDED`；见 `Stage\Characters\AssemblyBudget\Reports\host_preflight_readonly.json`。
  - 回滚沙盒演练：dry-run 不删除；execute 仅删除模拟新增目录；受保护文件全部保留；见 `Stage\Characters\AssemblyBudget\Reports\rollback_drill.json`。
- 未执行/未验证（留待唯一编辑器操作员）：
  - 未运行任何 UE Python、未调用 MCP、未打开任何资产编辑器/角色预览、未构建、未启动/关闭/重启/终止任何 UE/独立游戏进程、未改 Source/Config/uproject/Tools/OpenEditor.ps1/Stage/Characters/WenwangCast/Bo/候选。
  - Python 属性写入/蓝图 CDO 修改/进程内 CDO 映射切换等 UE 侧行为尚未在编辑器中实跑；所有脚本均内置读回断言、路径/哈希守卫与详细 JSON 日志，任何失败会中止或标 `success=false`，不静默覆盖。操作员应先跑步骤 5.1 探针、5.2 prepare+verify，再在内存 GREEN 时 build；若某个属性读写与 5.9 小版本补丁有差异，日志会定位，回滚脚本可只删除新增资产。
  - 非 VT 预算档输出为 2K Body / 1K Head，视觉上会低于 Bo 默认 8K VT Body；这是为 4GB 显存/32GB 内存/提交余量受限环境做的有意限额，不改变角色身份、绑定、骨架、DNA、服装/发须引用、蓝图路径或官方装配流程；装配后需按项目原有实机验收流程确认外观/材质表现（本次不打开预览）。
  - 当前本机 32GB 物理内存在离线快照时可用 18.7GiB、提交余量 7.8GiB；重新打开常驻编辑器并加载资源后可用提交余量会下降，请以 build 前实时 preflight 为准，禁止通过改虚拟内存/杀进程来绕过 RED/YELLOW 门槛。

---

## 10. 准备文件哈希（生成于离线准备完成时）

见 `Stage\Characters\AssemblyBudget\Reports\prepared_files_manifest.json`（包含本 README、全部脚本与 Reports 其它文件的 SHA-256/字节数，清单自身除外；运行 `preflight_host.py` 不会改变本目录以外的任何项目文件）。
