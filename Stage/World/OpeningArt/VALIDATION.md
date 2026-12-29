# 离线校验记录与限制（Stage/World/OpeningArt）

- 记录日期：2026-12-22
- 环境：Windows；工程 `E:\Projects\ThreeBody`（`ThreeBody.uproject`，UE 5.9）；Python 3 + Pillow + NumPy；Blender 5.2.2 LTS 仅以 `-b --factory-startup` 无窗口运行源网格导出/壳裁切/离线预览。
- 约束遵守：**未编译 UE、未启动/操作任何 UE 编辑器或独立窗口、未使用 UE MCP、未写入 `Stage/World/OpeningArt/` 之外任何文件、未提交/清理 git、未访问网络或凭据**。`Source/ThreeBody/ThreeBodyGameModeBox.inl` 与 `ThreeBodyWorldDirector.cpp` 保持补丁前基线（SHA-256 与 `Evidence/patch_anchors.json` 一致）。

## 1. 复现命令与结果

```powershell
cd E:\Projects\ThreeBody
python -B Stage\World\OpeningArt\Scripts\mock_import_test.py
# -> MOCK_IMPORT_OK textures=18 meshes=9 parents=3 mis=7 assets=37 (report cleared, mock copy in Evidence/)

python -B Stage\World\OpeningArt\Scripts\validate_opening_art.py
# -> SUMMARY 62/62 passed, failed=0   （报告写入 Stage/World/OpeningArt/Evidence/validation_report.json）

git apply --check Stage\World\OpeningArt\Patches\OpeningArt_GameModeBox.patch     # exit 0
git apply --check Stage\World\OpeningArt\Patches\OpeningArt_WorldDirector.patch   # exit 0
```

`Evidence/mock_import_report.json` 明确带 `"mock": true` 与 `engine_version: "MOCK-OFFLINE-NOT-UE (dry-run only)"`；离线阶段 `Stage/World/OpeningArt/import_report.json` **不存在**（真实导入由后续常驻编辑器会话写出）。

## 2. 校验项明细（62/62）

### 2.1 源贴图（18 PNG）

- 数量/尺寸/模式：18/18 符合 2K/1K 计划；D/N 为 RGB，R 为 L 灰度。
  - 2K：`Crate_D/N`、`DeadTreeA/B_D/N`、`BranchA_D/N`；
  - 1K：`Crate_R`、`DeadTreeA/B_R`、`BranchA_R`、`BranchB_D/N`、`Grass_D/N`；
  - 512：`BranchB_R`、`Grass_R`。
- 源 PNG 总大小：**69,206,251 字节 = 66.00 MiB**（< 80 MiB 预算）。
- 压缩显存估算（D/R 0.5 B/px、N 1 B/px，含 4/3 mip 链）：**≈39.00 MiB**（< 64 MiB 预算）。
- `Evidence/texture_source_report.json` 列出全部 18 项，且全部可追溯到 `Stage/Fab/DarkRuinsSample/Content/MS/3D`（`Crate_R` 为 `T_OpeningArt_Crate_D` 派生）。

### 2.2 源网格与木箱裁切几何（GLB 实测）

- 11 个源 GLB（导入子集 9 个）全部存在、无材质、含 `POSITION/NORMAL/TEXCOORD_0`，三角数与交付设计一致：
  `CrateShell 14,104`、`Crate 7,999`、`CrateLid 2,600`、`DeadTreeA 29,734`、`DeadTreeB 38,507`、`BranchA 3,200`、`BranchB 2,400`、`GrassA 1,106`、`GrassB 851`、`GrassC 412`、`GrassD 488`。
- `CrateShell` 包围盒实测（UE 米）：`X 0.55862 × Y 0.97965 × Z 0.99439`，`Zmin≈0.0013`，与现用木箱体量吻合。
- 门洞几何硬校验（对最终 GLB 三角形/拓扑边界直接计算）：
  - 门洞矩形 `|Y|<39.5cm, 13.1<Z<88.5cm, X>15cm` 内剩余扫描三角形 = **0**；
  - 可见开口内（`X>16cm` 沙盘前平面之前、`|Y|<37cm`、`13.2<Z<87.5cm`）扫描三角形 = **0**；
  - 扫描壳前面/开口裁切边界顶点（`X>15cm, |Y|≤47cm`，共 64 个）100% 被补丁后的前框柱（`|Y| 37–47cm, Z 11–93cm`）、底横梁（`|Y|≤47cm, Z 3.0–13.2cm`）和上横梁（`|Y|≤41.5cm, Z 87.5–92.5cm`）覆盖：**未覆盖 = 0**（即使门完全打开也不露裁切毛边）；
  - 仅 4 个边界顶点位于 `|Y|≈48.0–48.5cm` 的扫描外壳侧壁，属于原扫描侧板接缝（位于前框外侧，非本次裁切边）。
- 木箱局部布局/交接（离线源数据核对）：
  - 外壳局部范围 `X[-29.94, 25.93]cm, Y[-48.97, 48.99]cm, Z[0.13, 99.57]cm`；门板 `X 27.4–31.0cm`、门洞净空覆盖；底横梁/前框更新尺寸互不穿模（横梁 `X 22–27cm` 在门板 `X≥27.4cm` 之后）。
  - 内腔清理仅删除“全部顶点都在 `X[-23.5,30]cm, |Y|≤43.5cm, Z[12.5,89.5]cm`”内的扫描三角形；外壳侧/背/盖与角撑保留。

### 2.3 C++ 补丁与专属 inl 静态检查

- `Source/ThreeBody/ThreeBodyOpeningArt.inl`（27,125 字节）：括号/花括号配对；注释/字符串剥离后无 `UCLASS/USTRUCT/UPROPERTY/UFUNCTION/GENERATED_BODY`，无 `static` 声明/静态 UObject；8 个钩子符号全部存在。
- 两份补丁只触及 `Source/ThreeBody/ThreeBodyGameModeBox.inl` 与 `Source/ThreeBody/ThreeBodyWorldDirector.cpp`；不含 `ThreeBodyLandscape.*`、`BuildTerrain/BuildVisualTerrain/BuildFootprintTrails/BuildScorchedEarth` 等 Land 分工符号，不含 `Config/`、`.uproject`、`Build.cs`。
- `git apply --check` 两份补丁均通过；`Reference/Patched/*` 为补丁后全文且括号平衡。
- 补丁后源码确认包含各钩子及原实现回退分支，且保留原枯树隐藏圆柱碰撞循环（位置/半径/高度不变）。
- 新代码/补丁中无 `VirtualTexture`、`MSVT`、`M_MS_CustomGeneral`、`M_MS_CustomFoliage` 依赖。
- 手工对照 UE 5.9 头文件核对（只读）：
  - `UInstancedStaticMeshComponent::SetCullDistances(int32,int32)` 为 ISM 专有 API；inl 仅在 `UInstancedStaticMeshComponent*` 上调用，未在 `UPrimitiveComponent*` 上调用；
  - 使用 `UPrimitiveComponent::SetAffectDistanceFieldLighting(false)` / `SetAffectDynamicIndirectLighting(false)` 公开 setter；
  - `UActorComponent::SetCanEverAffectNavigation`、`UPrimitiveComponent::SetReceivesDecals/SetCullDistance`、`UInstancedStaticMeshComponent::AddInstance/ClearInstances`、`UMaterialInstanceDynamic::K2_GetVectorParameterValue` 均在引擎头文件中确认；
  - `ThreeBodyWorldData::FPoint2`（字段 `X,Z`）、`FTreeDef::CollideRadius`、`FFireDef::StyleId`、`Trees/WoodPickups/Fires`、`ThreeBody::LakeQMin/SlopeAt/RouteDist/FromHex`、`ThreeBodyLand::VisualHeightM/DistanceToTrail` 均与现有声明一致；
  - `BuildLandscapeDetail()`（含旧 `BuildDryGrass()`）在 `BuildWorld` 中先于 `ThreeBodyOpeningArt::Build(this)` 调用；旧草 ISM 由 `NewISM`（`NewObject<UInstancedStaticMeshComponent>(this)`，挂 `SceneRoot`）创建、材质 `Color` 参数由 `ThreeBody::FromHex` 写入，可被 `HideLegacyDryGrass` 以 0.004 容差匹配。

### 2.4 导入脚本与离线 mock

- Python AST 解析通过（全部 15 个脚本）；`import_opening_art_ue.py` 仅导入标准库（`__future__/hashlib/json/pathlib/time/traceback`）+ `unreal`。
- 无进程/网络/动态执行 API（`subprocess/os.system/urllib/socket/requests/eval/exec/__import__` 等）；仅允许写 `Stage/World/OpeningArt/import_report.json`（`write_text` 仅 2 处，均在报告写入处），其余写入都是 `/Game/Chaoge/OpeningArt/` 下的 UE 资产。
- 规格核对：18 张贴图 / 9 个网格 / 7 个 MI；脚本内预期三角数与磁盘 GLB 实测完全一致；导入目标目录限定 `/Game/Chaoge/OpeningArt/{Textures,Meshes,Materials}`。
- 母材质计划核对：`M_OpeningArt_UV`、`M_OpeningArt_Foliage`、`M_OpeningArt_Trim`（三平面：`WorldPosition - ObjectPositionWS`、`|VertexNormalWS|^4` 权重、6 次采样、无 `SAMPLERTYPE_NORMAL`）；`MI_OpeningArt_CrateTrim` 父材质为 `M_OpeningArt_Trim`（不是 UV 图集父材质）。
- Mock 干跑（假 `unreal` 模块）：成功生成 18 贴图 + 9 网格 + 3 母材质 + 7 MI = 37 个模拟资产路径，无异常；报告标注 `mock=true`。
- 对照 UE 5.9 头文件/项目已验证脚本核对：贴图枚举 `TC_DEFAULT/TC_NORMALMAP/TC_MASKS`、`TEXTUREGROUP_WORLD/TEXTUREGROUP_WORLD_NORMAL_MAP`、`TMGS_FROM_TEXTURE_GROUP`、`virtual_texture_streaming` 等；`InterchangeGenericAssetsPipeline` 的 `bUseSourceNameForAsset/AssetName/MeshPipeline/MaterialPipeline`，`InterchangeGenericMeshPipeline` 的 `bImportStaticMeshes/bBuildNanite/bCollision`，`InterchangeGenericMaterialPipeline` 的 `bImportMaterials/bCreateNewMaterials`，`UInterchangePipelineStackOverride::AddPipeline`；`MaterialEditingLibrary` 的节点/连接/参数查询/实例参数设置 API 均在 UE 5.9 头文件中确认。

### 2.5 文档/边界

- 本离线会话仅写 `Stage/World/OpeningArt/`；`Stage/World/OpeningArt/.work/`（约 424 MiB 的中间 raw GLB、Blender 临时文件等）已清理，归档报告/预览保留在 `Evidence/`。
- `Stage/World/OpeningArt/manifest.json` 由 `Scripts/build_manifest.py` 从磁盘重算（所有源文件/补丁/证据哈希、尺寸、三角数、材质参数、预算）。
- `CREDITS.md` 记录全部原扫描 `.uasset` 来源与处理链。

## 3. 未在本次离线阶段验证的项目（需常驻编辑器会话）

1. **真实 UE 导入**：`import_opening_art_ue.py` 首次在 UE 5.9 中执行（Interchange 管线属性实际写入、CrateShell 导入后尺寸/朝向/三角数、母材质编译与 MI 参数生效、`import_report.json status=ok`）。脚本已设计为关键设置失败即抛错并写 traceback，不会静默降级。
2. **C++ 编译/Live Coding**：inl 与补丁尚未在编译器下验证（离线仅做源码静态/头文件签名核对）；需在常驻编辑器完成 Live Coding 或模块构建。
3. **PIE 实机观感**：
   - 扫描壳 + 三平面 Trim 前框/门/内板与扫描木材的色调/明暗/粗糙度衔接；可能需要微调 `MI_OpeningArt_*` 的 `Brightness/Tint/RoughnessScale/Specular` 或 `MI_OpeningArt_CrateTrim` 的 `UVScale`；
   - 门打开时五层流沙/沙丘/漏口与箱内壁遮挡关系（`M_OpeningArt_Trim` 为组件相对世界轴三平面，门板翻转期间纹理在旋转瞬间可能轻微滑移）；
   - 扫描草在真实地形上的密度/避让（依赖 `VisualHeightM/SlopeAt/RouteDist/DistanceToTrail` 实际值，离线仅按同一数据与阈值设计，未实际运行 `BuildDryGrass` 得到最终 `Placed` 数量与截图）；
   - B 主树远景可见性（cull `(280m,420m)` 已在设计上覆盖 A 出生点 ≈239m 距离，但仍需实机确认雾/曝光下的轮廓）；
   - 性能实测（RX 5600 OEM 4GB）：贴图显存估算 39 MiB、三角数预算已列于 README 第 5 节，最终显存/帧率需实机确认。
4. **回退冒烟**：需在 PIE 中缺失资产验证原程序视觉回退与 `[OpeningArt]` 警告日志。
5. **已知源数据小项**：`Evidence/mesh_source_report.json` 记录的是最初 4 个百万三角扫描的提取明细；全部 10 个最终源 GLB 的导出/减面前后统计见 `Evidence/source_mesh_export_report.json`。木箱扫描壳内层木板在 `Z≈46cm` 后部仍有少量三角位于沙层 2 盒体内部/暗腔后（被不透明沙面盒与暗腔背板遮挡，离线预览为空壳时可见），实机开启门时应确认无可见穿插。
