# Bo 服饰与青铜短剑 · 热更新集成说明

本目录不修改任何现有源码；以下 4 步由集成方/后续会话在合并时执行。运行时方案不需要把 FBX/SkeletalMesh 导入 UE，也不需要改 `ChaogeUE5.uproject` 或 `ChaogeUE5.Build.cs`：几何/权重内嵌在私有 `.inl`，只额外导入 3 张贴图 + 1 个材质。

## 1. 复制热更新文件（成对复制）

在仓库根目录执行（PowerShell）：

```powershell
$w = "ChaogeUE5\Stage\Characters\Wardrobe"
$src = "ChaogeUE5\Source\ChaogeUE5"
Copy-Item "$w\Source\ChaogeBoWardrobe.inl","$w\Source\ChaogeBoWardrobeData.inl" $src -Force
```

- 两个文件必须成对更新：`ChaogeBoWardrobe.inl` 依赖 `ChaogeBoWardrobeData.inl` 内的 `ChaogeWardrobeData::NumVerts / NumTris / NumJointSlots / JointNames[] / VertexDataB64[] / IndexDataB64[]`。
- 只在一个 `.cpp` 中包含 `#include "ChaogeBoWardrobe.inl"`（推荐 `ChaogeGameMode.cpp` 文件末尾、最后一个 `#include` 之后；不要放进任何函数/命名空间/`#if` 内）。`.inl` 自带 include guard，且只依赖工程现有模块 `Core / CoreUObject / Engine / InputCore / RHI / ProceduralMeshComponent`。
- 不改任何 UCLASS / 头文件布局；运行时状态存于 `.inl` 内的函数局部静态表，Ticker 使用 `FTSTicker`，不要求 GameMode 或角色新增成员。

## 2. 挂到真实 Bo 角色

在 Bo 的 `AActor` 与其身体 `USkeletalMeshComponent` 已创建并注册之后（例如另一会话的 Bo 角色装配函数末尾，或 `AChaogeGameMode::StartPlay` 中 Bo 生成之后）加一次调用：

```cpp
// 文件作用域（与其它 #include 并列，放在文件末尾最稳妥）
#include "ChaogeBoWardrobe.inl"

// 任意能拿到 Bo Actor 与身体网格组件的函数内（示例名按实际 Bo Actor 变量替换）
if (ChaogeWardrobe::AttachToBo(BoActor, BoBodyMeshComponent))
{
    // 可选：默认 30Hz，静止时可 SetPaused(true)
    ChaogeWardrobe::SetUpdateRateHz(GetWorld(), 30.0f);
}
```

要求与行为：

- `BoBodyMeshComponent` 是真实 Bo 的 `USkeletalMeshComponent`（带 `metahuman_base_skel` 引用骨架，342 骨，包含 `pelvis/spine_01..05/neck_01..02/clavicle_l/r/upperarm_l/r/lowerarm_l/r/thigh_l/r/calf_l/r/foot_l/r` 等；完整 77 个槽名见 `Docs/runtime_data_report.json` 或 `.inl`）。
- `AttachToBo` 会创建一个 `UProceduralMeshComponent` 作为 `BoBodyMeshComponent` 的子组件并附加到同一 Actor；若同世界已有旧实例会先自动 Detach。每个 `UWorld` 只保留一套。
- 同一 `UWorld` 内换角色/重新生成请再次调用 `AttachToBo`；世界销毁/角色销毁时 Ticker 检测到无效会自动清理组件并停止。
- 如需手动清理（非必须）：`ChaogeWardrobe::Detach(GetWorld())` 或 `ChaogeWardrobe::DetachAll()`。

### 2.1 必须处理的默认服装

Bo 装配体自带 `MHC_Bo_Candidate_Outfits`（白 T 恤 + 短裤，`Clothing/MHC_Bo_Candidate_Outfits` SkeletalMesh/对应组件）。本方案**不会**自动隐藏它（不触碰另一会话的角色层级）：

- 挂上 Wardrobe 后，由集成方隐藏该默认服装 SkeletalMeshComponent（或将其 `SetVisibility(false, true)` / 仅隐藏 Shirt 段），否则白 T 恤领口可能从长袍交领 V 口露出、下摆/裤脚可能从开衩或袖口露出。
- 隐藏默认服装后，Bo 的裸露区域只剩头/颈、手、前臂下半（实际被裹缠覆盖）；本服饰已覆盖躯干、上臂至前臂中段、骨盆至小腿、脚。不要隐藏 Bo 的 **身体**、脸部、头发/眉毛/睫毛/桃色绒毛组件。
- 若角色以“皮卷/脱水/未复活/不显示”状态存在，调用 `ChaogeWardrobe::SetVisible(GetWorld(), false)`；恢复人形后 `SetVisible(GetWorld(), true)`。需与 Bo 角色本体显隐同步，避免出现“卷 + 穿袍人”或“只有衣服没有头”。本 Wardrobe 不创建第二个 Bo，也不涉及皮卷道具。

### 2.2 建议生命周期接线点（按实际工程调用点替换）

| 时机 | 调用 |
|---|---|
| Bo 生成、绑定到同行/场景后 | `if (ChaogeWardrobe::AttachToBo(BoActor, BodyComp)) { 隐藏默认 Outfits; }` |
| 追随者脱水成软皮卷 / 暂不显示 / 尚未复苏 | `ChaogeWardrobe::SetVisible(GetWorld(), false);` |
| 复苏/恢复人形并显示 | `ChaogeWardrobe::SetVisible(GetWorld(), true);` |
| 对话/过场冻结、角色不可动且镜头外 | `ChaogeWardrobe::SetPaused(GetWorld(), true/false);`（可选，仅省 LBS 更新） |
| 法线/贴图仍在流送、需要降负载 | `ChaogeWardrobe::SetUpdateRateHz(GetWorld(), 15.0f);`（默认 30；0=每个 Ticker 帧） |
| 角色销毁/切换世界（自动也会清理） | `ChaogeWardrobe::Detach(GetWorld());` 或 `DetachAll()` |
| 排查挂载/统计 | `ChaogeWardrobe::IsAttached(GetWorld())`、`GetStats(GetWorld(), Verts, Tris)` |

注意：本 `.inl` 只负责服饰/短剑的视觉跟随与显隐，不改变 `bFollowerRevived`、跟随 AI、碰撞、相机探针、热暴露或 `MHC_Bo_Candidate` 的任何状态。

## 3. 导入 2K 图集与 `M_BoWardrobe`（在常驻编辑器的 Python 中运行一次）

待编辑器中 Bo 角色已存在或任意时刻均可执行（需要插件 `PythonScriptPlugin`，当前环境已启用）：

```python
py "E:/Projects/ThreeBody/ChaogeUE5/Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py"
```

脚本只创建 `/Game/Chaoge/Wardrobe` 下的新资产，不覆盖 Cast 目录：

- `/Game/Chaoge/Wardrobe/Textures/T_BoWardrobe_BC`（sRGB，`TC_DEFAULT`）
- `/Game/Chaoge/Wardrobe/Textures/T_BoWardrobe_N`（法线，`TC_NORMALMAP`、`srgb=false`、`flip_green_channel=false`——图集法线已是 DirectX 绿向下）
- `/Game/Chaoge/Wardrobe/Textures/T_BoWardrobe_ORM`（线性掩码，`TC_MASKS`，R=AO / G=Roughness / B=Metallic）
- `/Game/Chaoge/Wardrobe/M_BoWardrobe`（Two Sided、Opaque、Default Lit；BaseColor = BC × 顶点色 × AO(0.62..1.0)；Roughness=ORM.G；Metallic=ORM.B；Normal=N）

脚本幂等：已存在的贴图/材质会被复用而不是重建；结束时写 `Stage/Characters/Wardrobe/Docs/import_bo_wardrobe_report.json`（`success:true/false`、材质路径、参数）。若材质创建失败，`ChaogeBoWardrobe.inl` 会退回 `/Engine/BasicShapes/BasicShapeMaterial` 的暖暗色（仅保证几何轮廓，无贴图），日志会打印 `ChaogeWardrobe: ... not found, loaded fallback material`。因此**材质导入应发生在 `AttachToBo` 之前**；若先挂载后导入，请重新 `AttachToBo` 或重启 PIE 让 `LoadObject` 重新解析材质。

> 该脚本在本会话只做了 `py_compile` + mock 流程测试（15 个材质节点），未在真实 UE 中运行。

## 4. 编译 / 热更新 / 回滚

### 首次合入

1. 复制两个 `.inl`（步骤 1），加 include + `AttachToBo`（步骤 2）。
2. 按工程唯一允许的方式让包含该 `.cpp` 的模块重新编译：常驻编辑器优先 **Live Coding**（`Ctrl+Alt+F11`）；如 `.inl` 为新增 include 触发 UBT 依赖变化，由集成方按常驻编辑器约定处理，**不要**为本功能重启已有编辑器进程。
3. 运行材质导入脚本（步骤 3）。
4. 进入 A 点/PIE 验收（见下）。

### 后续热更新（迭代服装/配色/权重）

- **仅改几何/权重/UV/顶点色**：运行 `export_bo_runtime.py` 重新生成 `ChaogeBoWardrobeData.inl`，替换 `Source/ChaogeUE5/ChaogeBoWardrobeData.inl`，触发 Live Coding；`.inl` 代码无需动。数据格式/顶点数改变也不需要改 `.cpp`。
- **仅改贴图/配色**：运行 `make_texture_atlas.py` 覆盖 `Assets/Textures/*`；在编辑器重新运行 `import_bo_wardrobe_ue.py` 前需删除旧的三个贴图资产或改用你方资源刷新流程（当前脚本对已存在资产采取“复用”，不会自动覆盖）。
- **仅改运行时逻辑/API**：更新 `ChaogeBoWardrobe.inl`，保持 `ChaogeWardrobeData` 数据布局（顶点 26 B、索引 uint16 三角）一致即可。
- **材质参数名**：若自建材质，必须保留 `/Game/Chaoge/Wardrobe/M_BoWardrobe` 路径，并约定顶点色为线性乘子（创建 MeshSection 时 `bSRGBConversion=false`，Update 同样 false）。

### 回滚

```powershell
Remove-Item ChaogeUE5\Source\ChaogeUE5\ChaogeBoWardrobe.inl, ChaogeUE5\Source\ChaogeUE5\ChaogeBoWardrobeData.inl -Force
# 并移除为包含/调用添加的两行；/Game/Chaoge/Wardrobe 下资产可选删除
```

原始 `MHC_Bo_Candidate`、`MH_Bo_Optimized` 与其他既有文件从未被本方案修改。

## 5. 运行时内部行为与性能预算

- 初始化（`AttachToBo`）：Base64 解码 657,806 B；解析 17,986 顶点、31,695 三角；读取 `USkeletalMeshComponent::GetRefSkeleton().GetRefBonePose()`，对 Bo 骨架每根骨计算组件空间引用矩阵的逆；把 77 个槽名映射到 Bo 骨架骨索引；创建 1 个 PMC 和 1 个 Section；计算静态切线。缺失的关节槽会记录 Warning 并回退到 `pelvis`（正常 Bo 骨架应为 0 缺失）。
- 每帧更新（默认 30Hz，累加器节流）：读取 `GetComponentSpaceTransforms()`，为 77 个槽预乘 `Pose[b] * InvRef[b]`，逐顶点对最多 4 个影响做位置/法线 LBS，然后一次 `UpdateMeshSection_LinearColor(0, ...)`。UV/顶点色/切线直接复用静态数组，不在运行时分配字典型容器。
- 1 Draw Call、1 Section、1 个 2K 图集材质；不创建碰撞、不触发 Overlap、不挂相机相关碰撞通道；`SetBoundsScale(2.0f)` 扩大包围盒以覆盖一般动作范围，避免逐帧重算 bounds（**大幅位移/飞行时需复核裁剪**）。
- 组件挂载在 `BoBodyMeshComponent` 下且相对变换为单位阵：蒙皮结果来自 Bo 组件空间，直接与 Bo 网格重合；缩放/旋转跟随 Bo Actor。
- 可见性/暂停：`SetVisible(false)` / `SetPaused(true)` 时不跑 LBS；恢复时强制刷新一次。角色销毁/世界切换时 Ticker 返回 false 并自清理。
- 未测项：实际 UE 帧耗时（CPU LBS + 渲染线程拷贝）未测。若需降负载：`SetUpdateRateHz(15~20)`、隐藏时 `SetVisible(false)` 或 `SetPaused(true)`；**不要**同时挂第二份 `AttachToBo`（会自动替换，不是叠加）。

## 6. 实机验收清单（建议贴到合并 PR / 测试记录）

- [ ] Live Coding/编译通过，无 UHT/命名冲突；日志出现 `ChaogeWardrobe: attached Bo wardrobe verts=17986 tris=31695 joints=77 missingJoints=0`。
- [ ] 材质导入报告 `success:true`；无 `fallback material` 警告；材质槽为 `/Game/Chaoge/Wardrobe/M_BoWardrobe`。
- [ ] 截图中 Bo 站姿：长袍/短斗篷/右肩兽皮/锈红腰带/皮囊/火镰/右腰青铜剑齐全；默认白 T 恤与短裤没有露出。
- [ ] 行走/奔跑/转身/蹲伏各 3 秒：袖口、下摆、剑鞘、腰带无明显穿插或大面积撕裂；脚部不穿地/不悬浮。
- [ ] 脱水状态：`SetVisible(false)` 后无残留衣物或第二追随者；复苏/显示后衣物随真实 Bo 恢复。
- [ ] 结束 PIE 后重新开始/切图：不叠加第二套服饰、无 Ticker 残留崩溃（`IsAttached` 仅一套）。
- [ ] 近景：青铜剑/鞘/铜扣在暖光/冷光下不溢光，铜绿可辨；兽皮毛簇与斗篷破边轮廓可读；三人同屏可区分灰紫/灰麻 vs 棕褐 vs 深青赭红。
- [ ] 默认白 T 恤等原始角色资产未被改写；`.uproject`、`Build.cs`、`Config` 无本功能改动。

## 7. 常见问题

| 现象 | 处理 |
|---|---|
| 衣物整体在脚边、旋转 90° 或埋在身体里 | 多半是 `AttachToBo` 拿到的 `BoBodyMeshComponent` 不是最终用于显示的真实身体组件，或 Bo 在该组件之外又对 Actor/Mesh 做了额外相对变换；本组件挂在传入组件下并读取其组件空间。传入实际显示的身体 `USkeletalMeshComponent`，不要传默认服装组件或骨骼资产。 |
| 日志 `missingJoints>0` | Bo 骨架缺少 77 槽中的某些骨（例如脚趾/扭转辅骨）；核心体力/脊柱骨必有。若出现，查看 `Docs/runtime_data_report.json` 的槽名并按 Bo 实际骨名修正生成器权重白名单后重导数据。 |
| 白 T 恤领口露出 | 按 §2.1 隐藏 `MHC_Bo_Candidate_Outfits` 组件。 |
| 没有贴图、整体暖暗色 | 材质脚本尚未成功运行或材质资产路径不一致；检查 `Docs/import_bo_wardrobe_report.json`，修复后重新 `AttachToBo`/重启 PIE。 |
| 真实 Bo 身材更宽出现局部穿插 | 本数据在 `m_med_ovw.dna` 标定代理上拟合（见 TEST_REPORT）；可按“重建”一节替换代理 DNA（如保留 `m_tal_ovw` 等）重生成数据，或由集成方在 `Builder` 里对腰腹/上臂偏置量做 +5–10 mm 调整后重导。 |
| 视图边缘衣物被裁掉 | 增大 `.inl` 中 `SetBoundsScale(2.0f)` 的系数或 `SetBoundsScale(2.5f)`。 |

## 8. 可选预览/外部引用

- `Assets/Export/Bo_Follower_Outfit.glb`、`Bo_BronzeSword.glb` 为 Blender 导出的静态 GLB 预览，仅供查看/图标/其它 DCC 参考，**不是 UE 导入依赖**；运行时 `.inl` 不读取它们。
- 独立全剑 `Bo_BronzeSword.glb`：护手中心在原点，刃朝 +Z、护手/握柄朝 -Z；若后续要“手持拔出”状态，可据此另做手部挂点/动画，当前运行时仅提供右腰带鞘状态（鞘内藏全长剑身）。
