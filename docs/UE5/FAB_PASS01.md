# Fab Pass01 · 朝歌 A–B 荒原场景与 Bo 实机优化报告

> 日期：2026-12-22（本机时间）
> 工程：`E:\Projects\ThreeBody`（UE `5.9.0-61469031`）
> 结论先行：**已通过官方 Fab MCP 重新分页检索用户真实库（92 项 / 4 页）并核实所有权；一次一个官方安装已完成 `[FREE] Mountain Tops`（1,257.55 MB）与 `Perfect Fire VFX`（80.91 MB），旧 347 个 Content 文件安装前后 0 覆盖 / 0 删除；两包均已真实接入 A–B 运行时场景并持久化（数据驱动 C++ + JSON），完成 Selected Viewport PIE 实机验收、重进持久性验证、拾柴/营火交互与帧耗时采样。** Bo 保持真实 MetaHuman（非几何假人），追加了头带/束发绳尾、破边布条、做旧顶点色、布料次级运动、Hair Groom 调整与寒颤/烤火运行时表演。未安装 `Light Foliage`（握手阶段遇编辑器外部自动重启，未进入安装工具，未重试），Fab 稀疏植被未接入；`Paragon`/`Free Animations Pack` 等库内候选不适合直接用于 MetaHuman Bo。

---

## 0. 过程异常与执行边界（必须先说明）

1. **常驻编辑器 PID 外部自动续接**：
   - 本轮开始时按约束仅使用 PID **2492**（`--expected-pid 2492`）完成库检索、两包安装、只读核验。
   - 本机日志显示 **00:12:12** 收到外部 `Cmd: CLOSE_SLATE_MAINFRAME` / `QUIT_EDITOR`，旧 PID 2492 正常关闭；**00:12:13** 旧进程自行派生同工程、同低配 unattended 参数的子进程 **PID 29100**（`ParentProcessId=2492`，无额外窗口）。该关闭/重启**不是本轮发起**；本轮未启动、关闭或终止任何 `UnrealEditor` 进程。
   - 29100 就绪后成为唯一常驻实例；本轮在 `status.py` 核对工程/引擎/无 PIE 后，以 `--expected-pid 29100` 执行一次 Live Coding、PIE 验收与最终状态检查，并在 `Content/Guard` 等外部变化出现后仍未触碰额外进程或窗口。
   - 旧 2492 日志 `Saved/Logs/ChaogeUE5.log` 已关闭；PID 29100 的实际日志为 **`Saved/Logs/ChaogeUE5_2.log`**。
2. **外部并行写入 `Content/Guard/`**：最终快照发现 `Content/Guard`（275 个文件）在我方两包安装完成后由外部并行写入；**不是本轮创建、使用、修改或删除的资产**。我方安装的 413 个旧 Content 文件在最终核对中哈希全部保持一致，未受该目录影响。
3. **禁止项执行**：未修改 `Tools/OpenEditor.ps1`、`Config/`、`ChaogeUE5.uproject`、启动脚本；未另行打开编辑器/独立游戏/额外窗口；未打开任何示例关卡；未付费、未领取新许可、未调用 `FabSignIn`、未读取凭据/令牌；未上传项目、未改引擎/系统；未执行 git 提交或清理。
4. **低配预算**：未直接读取 GPU 专用显存计数器；以引擎日志的 Nanite GPU 体量、资源使用数量、进程 WorkingSet 与帧耗时采样作为验证依据（限制见 §7）。

---

## 1. 官方 Fab 库检索与选包（库内 ≠ 已安装 ≠ 已使用）

### 1.1 真实库检索

通过常驻编辑器官方 MCP 工具集 `FabToolset.FabToolset.SearchFabMyLibrary`（日志确认 Fab 会话已登录；未调用 `FabSignIn`）执行：

- 完整库按 `sortBy=newest`、`count=24` **逐页分页**，`nextCursor` 连续翻完 **4 页**（24 + 24 + 24 + 20），去重后 **92 项**真实 `owned=true` 库内条目；原始每页与汇总保存：
  - `Saved/ResidentReview/fab_pass01_library/all_page_01..04.json`
  - `Saved/ResidentReview/fab_pass01_library/all_items.json`（92 项）
- 另做 18 个主题关键词检索（rock/cliff/mountain/desert/wasteland/fire/foliage/grass/ancient/chinese/korean/character/animation/robe/costume/hair/medieval/ruins）；`rock/cliff/desert/wasteland/chinese/grass/character/robe/costume/hair` 返回 0；`mountain` 2、`fire` 1、`foliage` 1、`ancient` 2、`korean` 1、`animation` 2、`medieval` 2、`ruins` 1，均已并入完整库候选评估，不把“前两个候选”作为上限。
- 关键候选详情由 `GetFabListingDetails` 保存至 `Saved/ResidentReview/fab_pass01_library/detail_<listingId>.json`。

| 库内候选（Listing） | Fab URL（工具原文） | 所有权/许可（库+详情核实） | 结论 |
|---|---|---|---|
| `[FREE] Mountain Tops for Unreal Engine 5+`（Arghanion's Puzzlebox） | https://www.fab.com/listings/8cdfadfb-5fa6-4b4e-99db-1a02b01295c2 | 库内 `installable=true`；免费 Personal=True（Professional 付费）；UE5.9 asset_pack | **已安装并实际使用**：真实网格 `SM_Mountain_08/09` + 项目 2K PBR |
| `Perfect Fire VFX`（Vefects） | https://www.fab.com/listings/d2136c01-8d35-403f-a637-146e8173bdb3 | 库内 `installable=true`；免费 Personal=True；UE5.9 asset_pack | **已安装并实际使用**：`NS_Fire_Small_Simple` + `SFX_FireSmall_L` 接入 B 营火 |
| `Light Foliage`（MYTHRA TECH） | https://www.fab.com/listings/30e6c98c-6634-4b7e-b142-2c3cdfde6e1e | 库内 `installable=true`；免费 Personal=True；UE5.6 asset_pack | **库内、未安装**：安装握手阶段因编辑器外部自动关闭被重置，未进入 `InstallFabListing`、无 staging、未重试；稀疏植被保持既有程序化枯草 |
| `Namaqualand Environment and Asset Pack`（Poly Haven） | https://www.fab.com/listings/295ed897-fe78-4711-a583-d9b80fde554a | 库内；CC-BY 免费；UE5.4 | 未选：干旱灌丛/岩石高度契合，但详情含 50+31 植物、18 岩石/崖、10 HDRI、5 材质与高分辨率贴图，整包体积/显存风险高 |
| `Paragon: Wukong`（Epic Games） | https://www.fab.com/listings/27054d0c-c26e-4fe3-b6f9-fa778dfcb8b6 | 库内；免费；含 UE5.9 | 未选：猴王兽人/动物角色，不适合给 Bo 直接换装/动作 |
| `Paragon: Sparrow` / `Paragon: Greystone`（Epic Games） | https://www.fab.com/listings/7d76ddf0-d9ce-4d00-939e-d72793534d01 / https://www.fab.com/listings/122fd7bf-6f12-4304-a930-cccbbacdaebc | 库内；免费；含 UE5.9 | 未选：西方/女性弓手与骑士，非东方古代男性服饰/骨架 |
| `Free Animations Pack`（SoerGame） | https://www.fab.com/listings/9e93d929-36e8-45f9-b925-325db1b9385d | 库内；免费 Personal；UE5.9 | 未选：人造人/人体模型取样的选段 mocap，非 `metahuman_base_skel`，直接接 Bo 需重定向且可能引入高开销 |
| `Ancient Temple Ruins - Modular Environment`（Rasmus Bagner） | https://www.fab.com/listings/460311fc-fd70-4660-ac6f-1d5aac245f5c | 库内但详情 `free=false`（Personal/Professional 付费）；要求 Nanite+Lumen 高配 | 未选：非免费且明确不适合 4GB 低配 |
| `KCISA -HWASEONG HAENGGUNG - Korean Traditional Palace`（kcisa） | https://www.fab.com/listings/079b55e2-a4da-447e-92a6-b2027d4ccbe1 | 库内；CC-BY 免费；UE5.6 | 未选：建筑群而非服饰/毛发/动作，体量与场景不匹配 |
| `Soul: Cave`（Epic Games） | https://www.fab.com/listings/75f42402-40bb-4a1b-b557-18e2c9604273 | 库内；免费；含 UE5.9 | 未选：移动端旧 Demo 岩水合集，非当前 A–B 风化岩最优选择 |

**角色包结论**：真实 92 项库内**没有**可直接用于 MetaHuman Bo 的东方古代男性服饰/毛发/动作包；因此按用户授权“若无合适角色包则利用现有 Bo 资产优化”，未强行安装不兼容角色包。所有被命名的 Listing 均给出工具返回的完整 Fab URL。

### 1.2 安装结果（一次一个，旧资产保护）

安装前对全部 `Content`（含既有 267 个文件）做路径/大小/SHA-256 快照；每个包安装后逐文件复核旧文件。

| 包（Listing ID） | 官方返回 | 真实落盘目录 | 新增文件 | 新增体积 | 旧文件核对 |
|---|---|---|---|---:|---|
| Mountain Tops（`8cdfadfb-5fa6-4b4e-99db-1a02b01295c2`） | `status=handed-to-editor, kind=content`；日志 `Fab workflow completed` | `Content/Iceland_Environment/` | **80**（78 `.uasset` + 2 `.umap`） | **1,257,550,323 B（1,257.55 MB）** | 267 旧文件 **0 缺失 / 0 变更** |
| Perfect Fire VFX（`d2136c01-8d35-403f-a637-146e8173bdb3`） | `status=handed-to-editor, kind=content`；日志 `Fab workflow completed` | `Content/Vefects/Free_Fire/` | **66**（65 `.uasset` + 1 `.umap`） | **80.91 MB** | 347 旧文件 **0 缺失 / 0 变更** |
| Light Foliage（`30e6c98c-6634-4b7e-b142-2c3cdfde6e1e`） | **未调用成功**：客户端 `initialize` 握手 `ConnectionResetError`（对应编辑器重启窗口）；日志无该 Listing 的 `Add listing`，无 staging | 无 | 0 | 0 | 快照 `before_light_foliage.json` 保存 413 文件 |

- 证据：`Saved/ResidentReview/fab_pass01/install_mountain_tops_response.json`、`install_perfect_fire_response.json`、`install_after_mountain_tops.json`、`install_after_perfect_fire.json`、`install_before.json`、`before_perfect_fire.json`、`before_light_foliage.json`。
- 两包自带的示例地图存在磁盘但**从未打开**：`Content/Iceland_Environment/Example_Map/Lv_Mountain_Tops_VT.umap`（179.72 MB）、`Lv_Mountain_Tops_Elevation.umap`、`Content/Vefects/Free_Fire/Demo/Demo.umap`。
- 安装过程中一次只读全量网格检查误载了包内大面积 Nanite 资产（`SM_Iceland_*`），造成一次性慢任务与内存升高；随后已用 UE `collect_garbage()` 释放，编辑器保持响应且未使用/不接入任何 `SM_Iceland_*` 大网格。最终只采用轻量候选。

---

## 2. 已安装 → 实际使用：A–B 运行时接入（持久化、数据驱动）

### 2.1 持久化实现（不再用一次性 PIE 摆放）

- 新增 `Source/ChaogeUE5/ChaogeFabPass01.inl`（26,263 B），并挂接以下既有函数（**不改类头、不改 UCLASS 布局、不改 Build.cs/Config/uproject**）：
  - `ChaogeWorldDirector.cpp::BuildWorld()`：开始 `ChaogeFabPass01::ResetDirector(this)`，末尾 `ChaogeFabPass01::Build(this)`；每次进入 PIE/重建世界自动读取配置并重建。
  - `ChaogeWorldDirector.cpp::UpdateVisuals()`：`ChaogeFabPass01::Tick(...)` 管理营火距离 LOD。
  - `ChaogeWorldDirector.cpp::SetFireLit()`：`ChaogeFabPass01::OnFireLit(this, FireIndex, bLit)` 与真实点燃状态同步。
  - `ChaogeWorldDirectorPrivate.inl`：新增 `bSuppressLegacyVisual` / `SetLegacyFireSuppressed()`，仅在 Niagara 真实挂载后抑制 0 号营火旧的程序化火焰/烟带（余烬/火星与点光保留），避免双火焰；未挂载时自动保留旧表现。
- 新增数据配置 `Content/Data/chaoge-fab-pass01.json`（13,959 B），由 `Tools/FabPass01/build_fab_pass01.py` 从真实世界/地形离散数据确定性生成并做净空校验。
- 新增 MCP 验收工具 `Tools/FabPass01/review_fab_pass01.py`。

### 2.2 风化岩石（`Mountain Tops` 实际使用）

- 只加载 2 个真实 Mesh：
  - `/Game/Iceland_Environment/Static_Meshes/SM_Mountain_08.SM_Mountain_08`（LOD0 9,207 三角，包围盒 10.24 m × 10.24 m × 1.98 m，Nanite）
  - `/Game/Iceland_Environment/Static_Meshes/SM_Mountain_09.SM_Mountain_09`（LOD0 15,200 三角，10.24 m × 10.24 m × 2.90 m，Nanite）
- 材质不采用包内依赖 4K 贴图/RVT 的 `MI_Iceland_Mountains_*`（默认槽为 `WorldGridMaterial`），统一覆盖为已落地 2K 材质 `/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR` 的三档荒原岩石色调（暖灰/褐/冷灰，`ZoneTint/TintStrength/RockAmount/NormalStrength/RoughnessScale`），**运行时新增岩石贴图 0 张**，18 个 MID 共用同一父材质与已有 2K 贴图。
- 运行态实例：**6 个 A–B 岩组 / 18 块岩石**，确定性布置在 A–B 金线外侧（锚点 `AB_FabOutcrop_01–04, 06, 07`）：中心到金线 6.5–11.0 m、距 B 火塘 11.5–165.8 m、距拾柴 ≥5.0 m；逐块净空在生成器校验。
- 低配与碰撞：
  - 可视化 `StaticMeshComponent` 共 18 个，全部 `CollisionEnabled=NO_COLLISION`、`CastShadow` 仅 6 个主石开、`SetCullDistance=15000 cm`；保留 Nanite 虚拟化 LOD（引擎日志显示 2 个唯一网格流送 GPU 体量各约 10.8 MB，LOD0 合计实例三角 219,663）。
  - 低成本碰撞：**12 个 `UBoxComponent`**（每岩组主石 + 次石；第三块纯装饰），`QueryAndPhysics` + `ECC_WorldStatic` + `BlockAll`，无重叠事件、不可见。PIE 内实测第 0 个 Box 半尺寸 `[234.7, 234.7, 53.6] cm`，从上方射线首次命中 z=`1598.7`，恰等于 Box 中心 z `1545.1` + 半高 `53.6`，证明代理碰撞生效。
- 实测日志：`ChaogeFabPass01: BUILD config_ok=1 rocks=18 collision_boxes=12 rock_tris=219663 foliage=0 foliage_tris=0 campfire_vfx=1 audio=1`。

### 2.3 营火（`Perfect Fire VFX` 实际使用）

- 选用低配轻量系统 `/Game/Vefects/Free_Fire/Shared/Particles/NS_Fire_Small_Simple.NS_Fire_Small_Simple`（3.22 MB，4 emitters，预热 1.93 s，CPU 粒子；不加载整包 15 个系统）与循环音效 `/Game/Vefects/Free_Fire/Shared/Audio/SFX_FireSmall_L.SFX_FireSmall_L`（9.98 s，looping）。
- 通过反射加载原生 `/Script/Niagara.NiagaraActor` / `NiagaraComponent` 并调用 `SetAsset`，**未修改 `Build.cs` 增加模块依赖**；无碰撞、无重叠、无阴影、无导航影响，缩放 1.10，固定绑定 `fires[0]`。
- 状态联动与低配：
  - PIE 初始未点燃：`visible=false`、`paused=true`、未激活；旧程序化火焰 0 保留但隐藏，余烬/点光/火星按既有逻辑。
  - 交互第 3 次打火触发真实 `SetFireLit(0,true)`：日志 `CAMPFIRE_STATE fire=0 lit=1 vfx_active=1 audio=1`，Niagara 激活且音效 `playing=true`；旧动态火焰仍被抑制，无双火焰。
  - 玩家距火源超过 `active_radius_cm=9000`（90 m）×1.25 时自动休眠，进入 90 m 内重新激活；重进 PIE 自动回到未燃 `lit=0`。
- **稀疏植被限制**：`Content/Data/chaoge-fab-pass01.json` 的 `foliage=[]`；因 `Light Foliage` 未安装，本场景保留既有程序化稀疏枯草（`ChaogeLandscape.cpp::BuildDryGrass`），未声称接入 Fab 植被。

---

## 3. 真实 MetaHuman Bo 外观/服饰/角色表现优化

**未使用任何几何假人、未替换 Body/Face/骨架、未修改默认服装资产。** Bo 仍由 `/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low` 生成，真实 Body 342 骨 / Face 875 骨（843 面部骨），官方 `AS_MH_Neutral_Stand_Idle_Loop` / `AS_MH_Neutral_Run_Loop_F` 播放并做 UE 骨架重定向。

### 3.1 服饰/毛发/做旧/次级运动（`ChaogeBoWardrobe.inl`、`ChaogeWorldDirectorFollower.inl`）

- 在既有 Wardrobe PMC（`M_BoWardrobe`，不新增贴图/材质/骨架）上追加 312 顶点 / 510 三角：
  - **前额旧皮带 + 粗绳束发环**：绑定真实 `head` 骨槽（关节槽 77→78，`missingJoints=0`），压在侧分刘海/额前，降低现代整齐发型感；
  - 后脑/侧后打结与 **两条粗布绳尾**（随头摆动）；
  - 灰紫短斗篷下缘 3 条破边、腰间两条褪色锈红长布带、灰麻长袍后侧 6 条泥污破布条，均绑定真实 Bo 骨骼并带尾端风摆权重。
- 既有服饰做旧：**4,327 个顶点**叠加下摆/斗篷下缘/腰带/裹缠/兽皮泥灰烟尘顶点色变化；**1,688 个顶点**增加低频阵风 + 轻微高频的次级布料位移（`UpdateCloth` 以 30 Hz 更新，未降低既有 30 Hz 性能档）。
- Hair Groom：仅对真实 `Hair` Groom 通过反射启用长度缩放并设 `HairLengthScale=1.16`（日志 `HAIR_STYLE grooms_tuned=1 length_scale=1.16 names=Hair`），不替换 Groom 资产。
- 最终 Wardrobe 日志：`verts=18298 tris=32205 baseVerts=17986 baseTris=31695 extraVerts=312 extraTris=510 weatherVerts=4327 swayVerts=1688 joints=78 missingJoints=0 ... fallbackMat=0`；默认白 T 服装仍隐藏（`default_outfit_hidden=1`）。

### 3.2 角色表现（真实 Bo 的运行时表演，不造替身）

- `ChaogeWorldDirectorFollower.inl` 在官方 idle/run 切换之上增加：
  - 静止且远离已燃营火：**寒颤/缩肩**（小幅绕前向轴滚动 ±0.65° + 绕竖轴抖动，前倾约 3.8°），日志 `BO_PERF state=cold_brace`；
  - 靠近已燃 B 营火（≤7.8 m）且静止：平滑前倾约 4–5° 向火取暖并轻呼吸，朝向火塘（`BO_PERF state=warm_fire`，实测距火 314 cm、前倾 4.3°、`look_yaw=-15.7`）；
  - 静止且英雄靠近：身体平滑转向英雄（限幅 ±58°），移动时回正；
  - 与跟随/传送兼容：传送保持 idle 不误判跑步；未改动玩法根胶囊/碰撞/交互。
- 限制：没有专用取暖/搓手 skeletal 动画资产，表演为官方动画 + 根级姿态/朝向调整 + 服饰次级运动；未实现手指 IK/面部表情驱动。

---

## 4. 实机验收（同一常驻编辑器 PID 29100，仅 Selected Viewport PIE）

### 4.1 编译与启动

- Live Coding（官方 `LiveCodingToolset.CompileLiveCoding`，PID 29100，无 PIE）：`Result: Success` / `Live coding succeeded`（耗时 480.46 s；报告 `Saved/ResidentReview/hot_reload/compile_20261222_001826.json`）；无编译错误。
- PIE 启动方式始终为 `PlayMode_InViewPort`（`Tools/ResidentReview/start_pie.py --expected-pid 29100`），只出现 `/Engine/Maps/UEDPIE_0_Entry` 一个嵌入 PIE 世界；未打开额外窗口/独立进程。
- PIE 启动日志（每次重建均同样输出）：
  - `ChaogeFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low ...`
  - `ChaogeWardrobe: attached Bo wardrobe verts=18298 tris=32205 ... extraVerts=312 ... joints=78 missingJoints=0 ... fallbackMat=0`
  - `ChaogeFollower: HAIR_STYLE grooms_tuned=1 length_scale=1.16 names=Hair`
  - `ChaogeFabPass01: CAMPFIRE_VFX attached system=/Game/Vefects/Free_Fire/Shared/Particles/NS_Fire_Small_Simple.NS_Fire_Small_Simple ... lit=0 legacy_dynamic_suppressed=1`
  - `ChaogeFabPass01: CAMPFIRE_AUDIO attached sound=.../SFX_FireSmall_L ... lit=0`
  - `ChaogeFabPass01: BUILD config_ok=1 rocks=18 collision_boxes=12 rock_tris=219663 foliage=0 foliage_tris=0 campfire_vfx=1 audio=1`
  - `ChaogeFollower: BO_PERF state=cold_brace real_metahuman=Bo ... wardrobe_secondary=on`

### 4.2 交互与组件核验

- `Tools/ResidentReview/interaction_probe.py --expected-pid 29100`：
  - 木箱 5 次 E：`[1,1,1,1,1]`；
  - 同伴：对话后周文王移动 868.1 cm、**Bo 移动 1015.6 cm**；按 W 后主角 369.0 cm、周文王 319.9 cm、**Bo 450.9 cm**；跟随距离 606.9 cm；
  - 营火 6 次 E（3 捆碎柴 + 3 次打火）：`[1,1,1,1,1,1]`；日志依次记录三捆碎柴/第 1 次火星/第 2 次火星/第 3 次重新燃起；`CAMPFIRE_STATE fire=0 lit=1 vfx_active=1 audio=1`；新 PIE 日志 `Saved/Logs/ChaogeUE5_2.log` 内可见对应日志文本（脚本自带的 `newJournalLines` 为 0 是因为其 `LOG_PATH` 仍指向旧 PID 2492 的 `ChaogeUE5.log`，属日志路径差异，非交互失败）。
- PIE 内只读组件检查（`Saved/ResidentReview/fab_pass01_review_current/pie_fab_inspect_utf16.txt`）：
  - 18 个 Fab 岩石 `StaticMeshComponent`（`NO_COLLISION`，材质 `MID_M_ChaogeTerrain_PBR_*`）；12 个 `BoxComponent`（`QUERY_AND_PHYSICS`）；Box 射线命中 z 精确匹配顶面；
  - `NiagaraActor_0.NiagaraComponent0`：asset 为 `NS_Fire_Small_Simple`、`visible=true`、`paused=false`、`active=true`（点燃后）；
  - `AudioComponent_0`：sound `SFX_FireSmall_L`、`playing=true`；
  - Bo 组件：真实 Body/Face 可见、Hair Groom 可见且 `hair_len_enabled=true`、默认 Outfits `SkeletalMesh` `visible=false`、Wardrobe `ProceduralMeshComponent_0` `visible=true`、材质 `M_BoWardrobe`。
- Bo 取暖表演：将英雄移至火塘东北/西侧引导 Bo 自然跟到火边后，日志记录 `BO_PERF state=warm_fire real_metahuman=Bo dist_fire_cm=314 lean_deg=4.3 ...` 与第二次 `dist_fire_cm=286 lean_deg=4.7`；寒颤态与取暖态均出现。

### 4.3 帧耗时与资源占用（30 FPS 上限下）

| 采样场景 | 样本 | frameMs 均值 / P50 / P95 / Max | GPU P95 | 说明 |
|---|---:|---|---:|---|
| 重进 PIE 后 A / 周文王 / B 三机位（`capture_acceptance.py`） | 3×24 | 33.33–33.34 / 33.33 / 33.33–33.33 ms | — | 定位误差 1.4 / 1.5 / 1.7 cm；`t.MaxFPS 30` 上限 |
| 首次 PIE 三机位（`acceptance_20261222_002907`） | 3×24 | 33.33 / 33.33 / 33.33 ms | — | 同上 |
| 已燃营火 + Bo 取暖近火（独立 30 样本） | 30 | 35.728 / 33.333 / 33.334 / 105.176 ms | 6.436 ms | 中位/P95 在 30 帧上限；单次 105 ms 瞬态尖峰；game P50 15.871 / P95 18.993 ms；render P95 17.272 ms；RHI P95 4.621 ms；GPU 均值 6.304 ms |

- 进程：PID 29100 最终 `Responding=True`，WorkingSet ≈ 4.33 GB（PIE 期间约 4.9–5.0 GB），系统内存 32 GB 充足；无 D3D12 OOM/device removed、无 Fatal error、无 `RequestExitWithStatus`。
- 增量预算（按资产/代码统计，非直接显存读数）：运行时岩石新贴图 0；2 个 Nanite 网格流送 GPU 体量约 21.7 MB；Niagara 仅 1 个 4-emitter 系统；Fire VFX 贴图最大约 512×512；Wardrobe 新增 312 顶点/510 三角且无新贴图；新增绘制源约 18 常规网格 + 12 不可见盒体 + 1 Niagara + 1 音频。

### 4.4 持久性（退出并重进同一编辑器 Selected Viewport PIE）

- 第一次 PIE 结束（官方 `StopPIE`，PID 29100 存活，select viewport 空闲自动结束一次），再次 `start_pie.py --expected-pid 29100` 进入新 `/Engine/Maps/UEDPIE_0_Entry`。
- 新 PIE 自动重建相同 BUILD（18/12/219663/1/1）、Bo Wardrobe 18,298/32,205、Hair 1.16、CAMPFIRE lit=0，并重新记录 `cold_brace`；三机位 `capture_acceptance` 再次通过（mean 33.33–33.34 ms，误差 ≤1.7 cm）。
- 再次 warm 延后另一次空闲 PIE 自动退出后重进，BUILD 再次出现（16:38:16 日志）；最终已官方 `StopPIE`，无 PIE，PID 29100 常驻。

### 4.5 真实截图证据（相对 `E:\Projects\ThreeBody\`）

| 画面 | 路径 | 字节 / SHA-256 前缀 |
|---|---|---:|
| 首次 PIE A 点第三人称（优化后场景） | `Saved/ResidentReview/acceptance_20261222_002907/screenshots/01_A_third_person.png` | 1,404,390 / `9233d2e921e00ae8` |
| 首次 PIE B 火塘未燃场景 | `Saved/ResidentReview/acceptance_20261222_002907/screenshots/03_B_fire_scene.png` | 1,415,264 / `2081bd92dcd11ed6` |
| 重进 PIE A 点（持久化后） | `Saved/ResidentReview/acceptance_20261222_reentry/screenshots/01_A_third_person.png` | 1,404,194 / `0fdff459a93d1899` |
| 重进 PIE 周文王/木箱机位 | `Saved/ResidentReview/acceptance_20261222_reentry/screenshots/02_wenwang_crates.png` | 1,427,453 / `f489dfe76742ddae` |
| 重进 PIE B 火塘未燃（持久化后） | `Saved/ResidentReview/acceptance_20261222_reentry/screenshots/03_B_fire_scene.png` | 1,415,340 / `4881b7cb6810287d` |
| **营火点燃前**（第 3 次打火前） | `Saved/ResidentReview/interaction_20261222_002941/07_fire_00_unlit_side.png` | 1,385,372 / `81a95dbd3e3cf953` |
| **营火点燃后**（Niagara+火星） | `Saved/ResidentReview/interaction_20261222_002941/08_fire_01_lit_side.png` | 1,412,627 / `45d367706f8bf629` |
| 营火稳态（单火焰/无双重叠加） | `Saved/ResidentReview/interaction_20261222_002941/09_fire_02_lit_steady.png` | 1,411,897 / `a15a12a9542438a2` |
| 火边同伴与取暖状态 | `Saved/ResidentReview/fab_pass01_review_current/11_fire_bo_warm.png` | 1,397,822 / `5734f6ee1907ab2b` |
| 火边 Bo/Wenwang 近景 | `Saved/ResidentReview/fab_pass01_review_current/12_bo_warm_close.png` | 1,385,890 / `721192ea914cfcf9` |
| A 点 Bo 近景（真实 MetaHuman） | `Saved/ResidentReview/fab_pass01_review_current/15_bo_A_close_front.png` | 1,317,964 / `5df81b40c7ff4d1b` |
| A 点 Bo 侧脸/头带与披挂细节 | `Saved/ResidentReview/fab_pass01_review_current/17_bo_A_portrait_side.png` | 1,129,597 / `429865a7ca1878aa` |
| 上轮优化前基线（对照） | `Saved/ResidentReview/bo_detail_20261221_231111/bo_23_strafe_a_right.png` | 1,380,476 / `5956c2962a5e1274` |

> 目检备注：A/B 场景中远景/中景可见新增风化岩堆，B 营火点燃后 `NS_Fire_Small_Simple` 火焰/火星清晰、无双火；Bo 为真实 MetaHuman 脸/发/服装层，前额束带与后垂绳尾、做旧破边可见（受火边实时第三人称镜头距离与 HUD 遮挡，极小细节在 1280 宽截图有限）。未对既有 Wenwang 等程序几何人物做替换（不在本轮 Fab 角色库适配范围）。

---

## 5. 本轮改动文件清单

**新增/修改的工程代码与数据：**
- `Source/ChaogeUE5/ChaogeFabPass01.inl`（新增，SHA-256 `1b345f4698825263…`）
- `Source/ChaogeUE5/ChaogeBoWardrobe.inl`（修改，`27810784b461e58e…`）
- `Source/ChaogeUE5/ChaogeWorldDirectorFollower.inl`（修改，`da43a03cdb36de9a…`）
- `Source/ChaogeUE5/ChaogeWorldDirectorPrivate.inl`（修改，`d7c865d042dcc41d…`）
- `Source/ChaogeUE5/ChaogeWorldDirector.cpp`（修改，`e8f5f06d325dbb62…`）
- `Content/Data/chaoge-fab-pass01.json`（新增，13,959 B，`2f6869c903b52f80…`）
- `Tools/FabPass01/build_fab_pass01.py`（新增，8,808 B，`1066d6185f0c8276…`）
- `Tools/FabPass01/review_fab_pass01.py`（新增，11,392 B，`c85ad88ea75a8ba1…`）
- `docs/UE5/FAB_PASS01.md`（本报告）

**安装的新增 Content（仅使用其中子集）：**
- `Content/Iceland_Environment/`（80 文件，1,257.55 MB；仅运行时引用 `SM_Mountain_08/09`，示例地图未打开）
- `Content/Vefects/Free_Fire/`（66 文件，80.91 MB；仅运行时引用 `NS_Fire_Small_Simple` 与 `SFX_FireSmall_L`）

**未改动**：`Tools/OpenEditor.ps1`、`Config/`、`ChaogeUE5.uproject`、`Source/ChaogeUE5/ChaogeUE5.Build.cs`、`Script/`、既有 `Content/Chaoge/` 与 `Content/Data/chaoge-world.json`、引擎/系统/插件文件。未执行 git 提交或清理（`git status` 中大量迁移前既有差异与外部 `Content/Guard` 均未处理）。

---

## 6. 证据索引

- Fab 库分页与详情：`Saved/ResidentReview/fab_pass01_library/all_page_01..04.json`、`all_items.json`、`detail_*.json`、`kw_*_page_01.json`
- 官方安装返回与前后快照：`Saved/ResidentReview/fab_pass01/install_*_response.json`、`install_before.json`、`before_perfect_fire.json`、`before_light_foliage.json`、`install_after_*.json`
- 库/营地检查：`Saved/ResidentReview/fab_pass01/fire_vfx_inspect.json`
- 当前常驻日志：`Saved/Logs/ChaogeUE5_2.log`（旧 2492 关闭日志 `Saved/Logs/ChaogeUE5.log`）
- Live Coding：`Saved/ResidentReview/hot_reload/compile_20261222_001826.json`
- PIE 启停报告：`Saved/ResidentReview/pie/start_20261222_002834.json`、`stop_20261222_003555.json`、`start_20261222_003605.json`、`start_20261222_003814.json`、`stop_20261222_003946.json`
- 验收摘要：`Saved/ResidentReview/acceptance_20261222_002907/summary.json`、`Saved/ResidentReview/acceptance_20261222_reentry/summary.json`、`Saved/ResidentReview/interaction_20261222_002941/summary.json`
- 组件/表演证据：`Saved/ResidentReview/fab_pass01_review_current/*.json`、`pie_fab_inspect_utf16.txt`
- 最终进程状态：唯一 `UnrealEditor.exe` **PID 29100**，Responding=True，PIE=False，Editor world `/Engine/Maps/Entry`；未重启、未关闭、未新开进程/窗口。

## 7. 已知限制与后续建议

1. **Fab 植被未接入**：`Light Foliage` 因外部重启导致的握手重置未安装，`foliage=[]`；现有稀疏枯草为既有程序化实现。若后续获得稳定窗口，可从库内 `Light Foliage` 或经裁剪的 `Namaqualand` 少量灌木/岩石再走同一数据驱动 `foliage` 路径。
2. **库内无适配 Bo 的东方古代角色服饰/毛发/动作包**；Bo 本轮通过现有真实 MetaHuman + Wardrobe + 程序化做旧/次级运动与根级表演优化，没有专用取暖/搓手骨骼动画、手指 IK 或面部表情驱动。
3. **Nanite 与 4GB 显存**：岩石使用 Nanite 源网格（2 个唯一网格、18 实例、6 组），运行时 LOD0 合计 219,663 三角，流送 GPU 体量约 21.7 MB；未直接读取硬件显存占用。30 FPS 上限下 P50/P95 稳定，但单次采样最大 105 ms 尖峰需在更长时压测中复查。若需纯非 Nanite 低模，建议在后续离线流程中派生简化 LOD 资产而非在运行时关闭 Nanite。
4. **18 个独立岩石 MID**：每个实例创建一个共享父材质的 MID（共用同一 2K 贴图、无新贴图）；后续可合并为 3 个色调共享 MID 以减少材质实例/合批开销。
5. **日志路径**：`Tools/ResidentReview/interaction_probe.py` 硬编码 `Saved/Logs/ChaogeUE5.log`，在 PID 29100 下实际日志为 `ChaogeUE5_2.log`，因此其 `newJournalLines` 返回 0；交互结果与截图正常，日志证据需从 `ChaogeUE5_2.log` 读取。
6. **外部事件**：PID 2492 外部自动重启至 29100、外部写入 `Content/Guard` 以及安装时误载 `SM_Iceland_*` 慢任务均已如实记录；未对非我方资产执行删除或覆盖。
