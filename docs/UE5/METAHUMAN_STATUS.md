# MetaHuman 角色接入状态（只读核验）

- 时间：2026-12-21（本机时间）
- 核验对象：常驻 `UnrealEditor.exe` **PID 20956**（`E:\DevTools\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe`）
- 引擎/项目：`5.9.0-61469031`，`E:/Projects/ThreeBody/ChaogeUE5/`
- 核验方式：仅经 `ChaogeUE5/Tools/ResidentReview/resident_mcp.py` 调用本机已启用的官方 MCP（`127.0.0.1:8000/mcp`，已校验 PID/项目）及本机文件只读检查；**未触碰 PIE、未编译、未重启/关闭编辑器、未切窗口、未弹窗、未安装、未改 `Config`/`.uproject`/`Source`、未购买或领取许可、未访问凭据/Fab 账户**。
- 核验期间 `pieRunning = true`（世界 `/Engine/Maps/Entry` + PIE `/Engine/Maps/UEDPIE_0_Entry`），至结束未改变。

## 1. 结论

**当前无法在不重启、不改配置的前提下创建真实 MetaHuman 角色；本轮未创建 `/Game/Chaoge/Cast`，未导入或编造任何模型、拼装身体或人偶替代。**

阻塞原因（三项同时成立）：

1. **MetaHuman Creator 插件未启用**：`MetaHumanCharacter` 当前 `enabled=false`，项目 `ChaogeUE5.uproject` 的 `Plugins` 只列了 `ProceduralMeshComponent`；插件描述符为 `EnabledByDefault: false`、`IsBetaVersion: true`。
2. **MetaHuman Creator Core Data 缺失**：插件内容目录 `E:\DevTools\UE_5.9\Engine\Plugins\MetaHuman\MetaHumanCharacter\Content\Optional` **不存在**，因此官方 `FMetaHumanCharacterEditorModule::IsOptionalMetaHumanContentInstalled()` 会返回 `false`，预设目录 `/MetaHumanCharacter/Optional/Presets`（如源码测试引用的 `Ada`）也不存在。
3. **当前编辑器会话没有 MetaHuman 创建接口**：MCP 128 个 toolset 中 **0 个 MetaHuman 专用 toolset**；`unreal.MetaHumanCharacterEditorSubsystem` / `MetaHumanCharacter` 类在当前会话不存在；`/Game` 内也没有任何可用 SkeletalMesh、角色或 DNA 资产可复用。

## 2. 编辑器/MCP 实测证据

| 检查项 | 只读实测结果 |
|---|---|
| MCP 握手 | `unreal-mcp`，`5.9.0-61469031`，PID **20956**，项目 `E:/Projects/ThreeBody/ChaogeUE5/` |
| PIE 状态 | `EditorAppToolset.IsPIERunning = true`；`ListWorlds` 同时有 Editor 与 PIE 世界（PIE 期间 `AssetToolset` 报 `The Editor is currently in a play mode`，因此资产改用只读 AssetRegistry） |
| 已启用的 MetaHuman 相关插件 | 仅 `MetaHumanSDK`（挂载 `/MetaHumanSDK/`）、`RigLogic`、`Fab`（引擎自带 Fab 插件，无角色资产） |
| 未启用的相关插件 | `MetaHumanCharacter`（MetaHuman Creator）、`MetaHuman`（Animator 插件名）、`MetaHumanCoreTech`、`MetaHumanCoreML`、`MetaHumanLiveLink`、`MetaHumanCrowd`、`MetaHumanCalibrationProcessing`、`MetaHumanAnimationTools`、`MetaHumanGenerator`、`MetaHumanRuntime`、`AllMetaHumanToolsets`、`MetaHumanCharacterUAF` |
| `MetaHumanCharacter` 依赖中当前关闭的插件 | `MetaHuman`、`LiveLink`、`LiveLinkControlRig`、`AppleARKit`、`AppleARKitFaceSupport`、`ChaosOutfitAsset`、`PerformanceCaptureCore`、`ScriptableToolsFramework`（其余依赖已启用：`MeshModelingToolset`、`EditorScriptingUtilities`、`PythonScriptPlugin`、`RigLogic`、`MetaHumanSDK`、`HairStrands`、`Dataflow`、`TextureGraph`、`ChaosClothAsset`、`ChaosClothAssetEditorCore`、`IKRig`、`PluginUtils`、`GeometryScripting`） |
| 当前 `unreal` Python API | 仅 26 个 `MetaHumanSDK` 导入/校验类（如 `MetaHumanImportOptions`、`MetaHumanAssetManager`、`MetaHumanInterchangeDnaTranslator`）；`hasattr(unreal, "MetaHumanCharacterEditorSubsystem") = false`，`search_symbols("MetaHumanCharacterEditorSubsystem")` = 0，`MetaHumanCharacterAsset`/`MetaHumanDefaultPipeline` = 0 |
| 插件源码官方提示 | `MetaHumanCharacterEditorModule.cpp`：`"The MetaHuman Creator plugin requires that the MetaHuman Creator Core Data be installed alongside the Engine. Its functionality will be significantly limited without it."`；视口警告：`"METAHUMAN CREATOR CORE DATA IS MISSING."` |
| 官方核心数据校验位置 | `Plugin->GetContentDir() + "/Optional"`，并检查 `Optional/TextureSynthesis`（需 `*.ar`）与 `Optional/BodyTextures`；当前 `Content/Optional` 不存在（插件 Content 共 772 文件 / 731,005,332 字节，但无 `Optional`） |
| MetaHuman 内容根挂载 | `GetAssetContentRoots(contains="MetaHuman")` 仅返回 `/MetaHumanSDK/`；`/MetaHumanCharacter` 未挂载 |

## 3. 真实角色资产/DNA 盘点（区分“真实文件”与“仅目录/模板”）

| 位置 | 真实内容 | 判定 |
|---|---|---|
| 项目 `/Game`（AssetRegistry 实时） | 共 10 个资产：4 个 Material（`M_ChaogeFlame`、`M_ChaogeSmoke`、`M_ChaogeTerrain_PBR`、`M_ChaogeTerrain_Blend`）+ 6 个 Texture2D（Chaoge_Gravel/Rock D/N/R） | **无 SkeletalMesh、无 Skeleton、无 DNA、无 MetaHuman 角色** |
| `/Game/Chaoge/Cast` | `Exists=false`，磁盘 `Content/Chaoge/Cast` 不存在 | 未创建，无旧文件可直接复用 |
| 引擎磁盘 DNA（共 5 个 `.dna`） | `RigLogic/Content/Test/DNA/rl_unit_behavior_test.dna`（3,374 B，单测）；`MetaHumanCharacter/Content/Body/IdentityTemplate/body_model.dna`（65,123,071 B）；`MetaHumanCoreTechLib/Content/ArchetypeDNA/body_head_combined.dna`（6,722,748 B）、`SKM_Body.dna`（4,192,480 B）、`SKM_Face.dna`（11,200,323 B） | 真实 DNA 文件存在，但均为 RigLogic 测试或 Identity/Archetype **模板/原型数据**，不是可立即使用的官方角色 preset，也不在 `/Game` |
| 引擎磁盘 MetaHuman 模板网格 | `MetaHumanCharacter/Content/Body/IdentityTemplate/SKM_Body.uasset`、`SKM_Body_DNA.uasset`、`Face/IdentityTemplate/SKM_Face.uasset`、`SKM_Face_DNA.uasset`、`Face/IdentityTemplate/Face_Archetype_Skeleton.uasset`；`Female/Medium/NormalWeight/Body/metahuman_base_skel.uasset`（Female 下唯一文件，102,666 B） | 属**模板/原型级**资产；`MetaHumanCharacter` 插件未启用、`/MetaHumanCharacter` 未挂载，无法当作成品角色调用 |
| 引擎内置 SkeletalMesh | 内容根可见的仅有 `ControlRigModules`（7 个 `SKM_*_Template`）、`AnimatorKit`（4 个 `SKM_Phys*`/`SKM_EmptyMesh`）、`ControlRig`（`SKM_Root_Template`）等绑定/动画测试模板及对应 Skeleton | **不是写实角色资产**，不可用作主角/NPC 替代 |
| Fab 本地库（`C:\ProgramData\Epic\EpicGamesLauncher\VaultCache\FabLibrary\listings_v1.db`，53,248 B） | 只读查 SQLite：`local_listing` / `listing_acquisition` / `download_meta` / `tag` / `format` / `catalog` **全部 0 行**；目录中无任何资产文件 | **0 个已下载 Fab 素材**（仅元数据缓存文件） |
| 项目 `ChaogeUE5\Stage\Fab` | 仅 `FAB_IMPORT_MANIFEST.md`、`fab_library_cached_assets.json`、`FabStaging.uproject`、`Content\.gitkeep`（4 文件 / 30,787 B）；`Content` 无资产；清单记录 0 下载 / 0 导入 | **仅清单/空暂存目录**。`fab_library_cached_assets.json` 的 91 条目录缓存中有 2 条相关条目（`MetaHuman Plugin`、`MetaHumans`），只是 Launcher 目录缓存，**不是已下载或已授权可用的资产文件** |
| 其他候选库位置 | `%LOCALAPPDATA%\Fab`、`%LOCALAPPDATA%\EpicGames\Fab`、`%APPDATA%\Fab`、`Documents\Fab`、`E:\Fab`、`E:\DevTools\Fab` 不存在 | 无本地 Fab 角色可导入 |

## 4. 当前可用的官方接口（实测）

- `PluginToolset.PluginToolset.IsEnabled / ListEnabledPlugins / GetPluginInfo`（只读插件状态）
- `EditorToolset.EditorAppToolset.IsPIERunning`、`SceneCaptureToolset.ListWorlds`
- `PythonScriptingTools.execute_python / search_symbols / get_symbol`：可只读访问 `AssetRegistry`（已用于 `/Game` 盘点）；`MetaHumanSDK` 的导入/校验类可见，但**没有** `MetaHumanCharacter`、`MetaHumanCharacterFactoryNew`、`MetaHumanCharacterEditorSubsystem`
- 当前 **不可调用**（仅在插件与 Core Data 就绪后存在）的引擎接口：
  - `UMetaHumanCharacterEditorSubsystem`（Python：`unreal.MetaHumanCharacterEditorSubsystem`）：`TryAddObjectToEdit`、`IsObjectAddedForEditing`、`RemoveObjectToEdit`、`CreateCombinedFaceAndBodyMesh` 等（见 `MetaHumanCharacterEditorSubsystem.h`）
  - 资产创建：`unreal.AssetToolsHelpers.get_asset_tools().create_asset(asset_name=..., package_path=..., asset_class=unreal.MetaHumanCharacter, factory=unreal.new_object(type=unreal.MetaHumanCharacterFactoryNew))`（官方示例 `MetaHumanCharacter/Content/Python/examples/example_create_asset.py`）
  - 官方内置构建管线资产（磁盘已有但当前未挂载）：`BP_DefaultUEFNPipeline_Low/Medium/High`、`BP_DefaultLegacyPipeline_Low/Medium/High`；低负载档可优先核对 `BP_DefaultUEFNPipeline_Low`
- 具体“男性东亚面部/书生形象”的官方 preset **无法在当前本机核实**：`/MetaHumanCharacter/Optional/Presets` 随 Core Data 缺失；本轮未编造 preset 名称或角色结果。

## 5. 最低解锁动作（需用户授权，且不能在“不重启/不改配置”约束内完成）

1. **补齐官方内容**：由有权限的用户在官方渠道（Epic Games Launcher/Fab，与 UE 5.9 匹配）手动安装 **MetaHuman Creator Core Data**，使 `E:\DevTools\UE_5.9\Engine\Plugins\MetaHuman\MetaHumanCharacter\Content\Optional` 实际包含 `TextureSynthesis`（`*.ar`）、`BodyTextures`、`Presets` 等；本会话未安装、未领取许可、未访问账户。
2. **启用插件**：在编辑器 Plugins 中启用 **MetaHuman Creator**（`MetaHumanCharacter`，会一并启用上列当前关闭的依赖；项目 `ChaogeUE5.uproject` 或项目插件配置会被写入），并**重启常驻编辑器**加载插件与内容（当前进程内不能热启用）。无需重新编译引擎/项目源码（引擎自带已编译模块）。
3. **重启后创建并验证独立候选**：确认 `MetaHumanCharacter` 已启用、`unreal.MetaHumanCharacterEditorSubsystem` 存在、`/MetaHumanCharacter/Optional/Presets` 可见；在 `/Game/Chaoge/Cast` 下用官方 `MetaHumanCharacter` 资产与 Factory 新建唯一命名的独立候选（不覆盖旧文件），选择经核实的官方写实男性东亚/书生 preset 与低负载管线，并验证生成的 `MetaHumanCharacter` 资产、SkeletalMesh、DNA/骨骼与实际渲染截图。
4. 若改走现成 Fab 写实角色：目前本地 0 下载；需先由用户在官方 Fab/Launcher 合法获取并导入工程，之后才存在可用的真实 SkeletalMesh。不可把目录缓存条目当作已拥有资产。
