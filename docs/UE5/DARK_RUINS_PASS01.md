# Dark Ruins Pass01 + 朝歌卫士光照/构图 Pass02 验收报告

> 日期：2026-12-22（本机时间，UTC+8；编辑器日志时间戳为 UTC，相差 8 小时）
> 工程：`E:\Projects\ThreeBody`（UE `5.9.0-61469031`）
> 常驻编辑器：**唯一 `UnrealEditor.exe` PID 11292**（`ThreeBody.uproject`，全程未重启/关闭/结束；最终 Responding=True，WorkingSet≈2.54 GB，PIE 已退出）
> 结论先行：
> 1. **Dark Ruins 示例复制完整**：`Stage/Fab/DarkRuinsSample/Content` 13,798 个文件、27,339,598,713 B 与源目录逐文件一致，全量 SHA-256 核验 0 不一致（源/目标 27.3 GB 各一遍）；仅示例 `Config/` 与 `.uproject` 在 03:36:31 被外部监控会话改名/瘦身（非本会话，见 §1）。
> 2. **只取 4 个扫描网格（共 3.04 MiB）**：`Quarry_Cliff_ubhubhyda`（风化岩壁）、`Cracked_Nordic_Beach_Cliff_ulypfbkqa`（开裂岩板）、`Nordic_Beach_Rock_vgjjbfvmw`、`Nordic_Beach_Rock_vgjicivmw`（2K 碎石 A/B）。保留原 `/Game/MS/3D/...` 路径；**未复制任何示例贴图、VT、软件主材质、示例关卡或整包**（0 张新贴图、0 虚拟纹理）。
> 3. **工程内新建轻量 UV0 PBR 岩石材质与 4 个中继 MI**（复用已有 2K `T_Chaoge_Rock_D/N/R`），并在朝歌王宫洞门（G）两侧**持久接入夹道式风化岩壁 2 片 + 崩落岩板 2 块 + 崖脚碎石 16 块**（20 个纯视觉 `StaticMeshComponent`，无碰撞/无导航/12 个投影）；仅在 G 附近或 G 预览时懒加载，**A–B 主线日志 `DR_LOAD_TRIGGER=0 / assets_loaded=0`**。
> 4. **朝歌双卫士光照/构图 Pass02**：定位 `02b_closeup_idle_face_R_fill.png` 背景黑块实为未受光的深色金字塔面（`ColPyramid=0x3B4050`，`ProceduralMeshComponent_83`）与单盏 950cd 补光不足；改为**配置驱动多灯组**（洞门局部环境 5 灯 + 预览专用 4 灯，全无阴影/无体积雾/零后期曝光修改）并重设 G 总览与验收机位。最终 Selected Viewport PIE：**守卫验收 55/55 PASS**、**Dark Ruins 验收 26/26 PASS**、**A/B 主线与 C# 营火回归通过**；30 FPS 上限下 P50/P95 均 33.33 ms，GPU P95 ≈ 8.3 ms。
> 5. 所有资产/配置/工具改动均已记录哈希与回滚工具（`Tools/DarkRuinsPass01/rollback_dark_ruins_pass01.py`）；未 `git commit`/`git clean`，未改 `Config/`、`ThreeBody.uproject`、`Build.cs`、`OpenEditor.ps1`、插件或引擎。

---

## 1. Dark Ruins 复制完整性核实

- 源：`E:/Epic/VaultCache/DarkRuinac4b642bf8b9V1/data`（13,803 文件，27,339,661,459 B，其中 `Content/` 13,798 文件 27,339,598,713 B，`Config/` 4 文件，`DarkRuins.uproject` 337 B）。
- 目标：`E:/Projects/ThreeBody/Stage/Fab/DarkRuinsSample`（复制于 03:16–03:32 自行完成，文件数到 13,803、字节数到 27,339,661,459 与源一致后开始核验）。
- **逐文件 SHA-256 核验**（03:33–04:10，保留过程输出）：`Config/` 4 文件 + `Content/` 全部 13,798 文件 = **13,802 个文件字节级一致，0 不一致**。核验脚本最后在 `DarkRuins.uproject` 处报不存在而中止——该文件已被外部监控会话于 **03:36:31** 改名为 `DarkRuinsSample.uproject`。
- 当前状态（04:34 复核，写入 `Saved/ResidentReview/dark_ruins_pass01_copy_verify.json`）：
  - `Content/`：源 13,798 文件 27,339,598,713 B = 目标 13,798 文件 27,339,598,713 B，相对路径/大小全同（哈希已核）。
  - `Config/`：外部监控会话为防误开示例工程做了瘦身——`DefaultEngine.ini` 19,200→18,752 B、`DefaultGame.ini` 206→202 B（共 -452 B）；`DarkRuins.uproject`→`DarkRuinsSample.uproject`（337 B）；空 `stage/` 目录移除。**非本会话改动，本会话未读写该示例 Config/uproject，未打开示例工程**。
  - 说明：目标目录仅作**离线只读资产源**使用，未启动/打开 `DarkRuinsSample.uproject` 或任何示例 `.umap`。

---

## 2. 离线选型与依赖隔离

### 2.1 为何不用示例原生材质

对候选资产做离线二进制字符串/依赖追踪（未加载示例）：

- 所有 Megascans 3D 资产的原生 MI 父材质为 `/Game/Materials/Custom/M_MS_CustomGeneral` 或 `/Game/Smart/Materials/MasterMaterials/Assets/M_Smart_Master_02`；前者依赖 14+ 个 `/Game/Materials/Custom/Functions/MF_*`、`/Game/Materials/Custom/Textures/T_Noise_RGB_03`、4 个 `/Game/MSPresets/MSVTTextures/T_*Placeholder`（名称含 VT），并引用 `RuntimeVirtualTexture`；Smart 主材质依赖 10+ 个 MF、十余张纹理及 `/Game/Textures/Detail/...`。
- 这些原生贴图单张普遍 15–66 MB（多为 4K/8K；例如 `T_Cracked_Nordic_Beach_Cliff_ulypfbkqa_N.uasset` 63.27 MB、`T_ubhubhyda_Substance_NRH.uasset` 33.77 MB），且材质包含 VT/软件全局材质链路，在 4 GB 显存低配（Lumen/阴影系统关闭）下有崩溃与显存风险，**全部不复制**。
- 只复制网格 `.uasset`（实测均为 Nanite 开启、带 4–5 级 LOD），以工程内 2K 材质 + 原 `/Game/MS/3D/...` 路径下的轻量中继 MI 替换原生材质引用，既保证 4 个网格的材质导入 100% 可解析，又不引入任何示例大贴图/VT/主材质。

### 2.2 实际复制进工程的 4 个网格（3,186,228 B = 3.04 MiB）

| ID | 源/目标 `/Game` 路径（保留原路径） | 字节 | 实测 LOD / LOD0 三角 | 说明 |
|---|---|---:|---:|---|
| `quarry_cliff` | `/Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/SM_ubhubhyda_Smart_N1` | 1,750,879 | 4 / 4,615 | 采石场风化岩壁段，网格 13.8 m × 5.6 m × 6.6 m；Nanite 开启（原开关未改） |
| `cracked_cliff` | `/Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/SM_Cracked_Nordic_Beach_Cliff_ulypfbkqa_01_N1` | 1,326,654 | 5 / 5,574 | 开裂岩板/崩落块 3.2 m × 5.7 m × 1.0 m；Nanite 开启 |
| `rock_a` | `/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1` | 51,322 | 4 / 446 | 2K 扫描碎石 A（24×21×15 cm），运行时按 2.4–4.0× 缩放；Nanite 开启 |
| `rock_b` | `/Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/SM_Nordic_Beach_Rock_vgjicivmw_01_N1` | 57,373 | 4 / 490 | 2K 扫描碎石 B（27×19×17 cm）；Nanite 开启 |

- 4 个网格与 `Stage/Fab/DarkRuinsSample/Content` 源文件**字节一致**（`verify_dark_ruins_pass01.py` 逐文件比对通过），未覆盖任何既有工程文件（`Content/MS` 原先不存在）。
- 未复制：示例 `T_*` 大贴图（0 个）、`M_MS_CustomGeneral`/`Smart` 主材质与函数（0 个）、任何 `.umap`/外部 Actor（0 个）、FBX（0 个）。

---

## 3. 工程内轻量材质与中继 MI（全部新建，无覆盖）

通过官方 MCP `PythonScriptingTools.execute_python` 在同一编辑器 PID 11292、非 PIE 下运行 `Tools/DarkRuinsPass01/create_rock_material_ue.py` 创建并保存：

| 资产路径 | 类型 | 字节 | SHA-256 前 16 | 说明 |
|---|---|---:|---|---|
| `/Game/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock` | Material | 28,468 | `c61fd8963d03cdd3` | 29 个表达式；UV0×`UVScale` 采样工程已有 2K `T_Chaoge_Rock_D/N/R`；`ZoneTint/TintStrength/Brightness/NormalStrength/RoughnessScale` 可调；法线按引擎已解码结果缩放 XY 再归一；粗糙度来自已有 R 贴图并夹 [0.35,0.98]；Specular 0.32；无 VT/无新贴图 |
| `/Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/MI_ubhubhyda_Smart` | MaterialInstanceConstant | 13,811 | `1a46de26c16110d7` | 中继 MI（父材质 = 上述工程材质）：`UVScale=1.6, TintStrength=0.50, Brightness=0.80, NormalStrength=1.0, ZoneTint=(0.78,0.62,0.48)` |
| `/Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/MI_Cracked_Nordic_Beach_Cliff_ulypfbkqa` | MI | 14,489 | `50d50f99e49a5a57` | 中继 MI：`UVScale=1.2, TintStrength=0.42, Brightness=0.90, ZoneTint=(0.62,0.66,0.73)` |
| `/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/MI_Nordic_Beach_Rock_vgjjbfvmw` | MI | 14,333 | `f6722988ad9ba831` | 中继 MI：`UVScale=1.0, TintStrength=0.38, Brightness=1.0, ZoneTint=(0.78,0.70,0.60)` |
| `/Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/MI_Nordic_Beach_Rock_vgjicivmw` | MI | 14,302 | `fde92497f9ddbf88` | 中继 MI：`UVScale=1.0, TintStrength=0.36, Brightness=1.0, ZoneTint=(0.64,0.66,0.70)` |

- **新增贴图 0 张**：复用项目已有 2K 岩石贴图（`T_Chaoge_Rock_D` 3,442,019 B / `_N` 3,313,252 B / `_R` 2,711,292 B），不引入虚拟纹理。
- 参数迭代记录：初版 `UVScale=1.0/Brightness=0.95` 在近景偏软偏亮；试过 `UVScale=3.2` 出现明显重复花纹；最终 `1.6/0.80` 兼顾纹理清晰度、自然度与人物/背景明暗分离。`create_rock_material_ue.py` 幂等：材质已存在则复用不重建；只更新父材质为 `M_ChaogeDarkRuinsRock` 的这 4 个中继 MI。
- 中继 MI 位于网格引用的原路径，因此 4 个网格加载时材质引用 100% 解析；最终 PIE `DR_ASSET` 日志逐条确认 `mat0=/Game/MS/3D/.../MI_*.MI_*`，无 `M_MS_CustomGeneral` / `Smart` / `VirtualTexture` 警告。

---

## 4. 运行时持久接入（代码 + 数据，非一次性摆放）

| 文件 | 字节 | SHA-256 前 16 | 作用 |
|---|---:|---|---|
| `Source/ThreeBody/ThreeBodyDarkRuinsPass01.inl` | 15,073 | `55962835c037ab57` | 非反射命名空间实现：配置解析、按需加载、组件构建、可见性/Tick、清理/GC |
| `Source/ThreeBody/ThreeBodyWorldDirector.cpp` | 79,406 | `0a86f848f85f2385` | 仅函数体内挂接（包含 inl 1 行；`ResetDirector(this)` / `Build(this)` / `Tick(...)` 各 1 行） |
| `Content/Data/threebody-dark-ruins-pass01.json` | 13,556 | `5cc6eef1c0e4a296` | 由 `Tools/DarkRuinsPass01/build_dark_ruins_pass01.py` 确定性生成：4 资产 + 20 布点 + 校验统计 |
| `Tools/DarkRuinsPass01/build_dark_ruins_pass01.py` | 20,246 | `1b73c7bd1e4467e1` | 离线生成 + 定向包围盒净空校验 |
| `Tools/DarkRuinsPass01/verify_dark_ruins_pass01.py` | 10,336 | `1ae09d00c82a140e` | 离线校验 **69/69 PASS**（子集/无 VT 链/无大贴图/网格字节一致/净空/代码静态检查） |
| `Tools/DarkRuinsPass01/review_dark_ruins_pass01.py` | 22,150 | `94d58a9fac93e793` | 官方 MCP 的 PIE 验收（26 项 + 4 截图 + 帧耗时） |
| `Tools/DarkRuinsPass01/create_rock_material_ue.py` | 14,990 | `590a522637d94f32` | 编辑器内创建材质/中继 MI（幂等） |
| `Tools/DarkRuinsPass01/rollback_dark_ruins_pass01.py` | 2,672 | `d4d24726fbb15807` | 可回滚（默认 dry-run，仅删除哈希匹配的 9 个新建内容文件） |

### 4.1 布局：“夹道式风化岩壁 + 崖脚碎石”

- 以朝歌王宫洞门为原点建立洞门局部坐标系：`depth` 沿外法线 `(-0.25, 0.9683)`，`lateral` 沿 `(-0.9683, -0.25)`（左卫士 lat +4.3，右卫士 lat -4.3）。平台范围 depth 0.7–5.1 m、|lat| ≤ 4.9 m、顶面 37.88 m。
- **岩壁 2 片**：`quarry_cliff` 缩放 (1.50, 1.12, 1.46)，中心 depth 1.5 m、|lat| 10.1 m，沿外法线外张 ±0.30（约 ±16.7°），局部 -Y 雕刻面朝向走廊（首轮正/背面试错后翻转 180° 修正，单面材质背面剔除会导致不可见）；两片覆盖 depth ≈ -8.4…11.4 m、内侧面在卫士平面（depth 2.35）约 |lat| 7.0–7.2 m、平台前缘约 5.9–6.2 m，前伸至预览相机两侧（depth 8.15 处内侧约 8.0 m）。岩壁完全位于金字塔平面之外（depth≥0 的可见段），**不再与金字塔/门体穿插**（首版把岩壁埋在金字塔内导致深色金字塔三角面穿出形成黑色尖片，已废弃并重写生成器与校验）。
- **开裂岩板 2 块**：`cracked_cliff` 半埋于两侧岩壁脚（右 depth 6.30 / lat −9.35；左 depth 4.40 / lat +9.90），小角度倾斜，作为崩落石板。
- **崖脚碎石 16 块**：`rock_a`/`rock_b` 各 8 块，缩放 2.4–4.2（对应 0.3–1.1 m 量级），沿两侧岩壁脚 |lat| 5.8–7.6、depth 0.8–4.5 半埋布置，交替朝向/俯仰/滚转；投影仅 12 个（2 岩壁 + 2 岩板 + 8 块较大碎石），其余 8 块不投影。
- **离线净空实测**：定向包围盒采样相对平台最小间隙 **0.53 m**、金线最小净空 **1.65 m**（金线标准 1.45 m）、距卫士最小 **1.40 m**（标准 ≥0.75 m）；全部位于 G 区域（距 A/B 营火 >70 m）；无碰撞代理、无重叠事件、不参与导航、无物理/贴花。
- 网格实例 LOD0 三角合计 27,866（配置统计）；组件 `CullDistance=16000 cm`。

### 4.2 懒加载/隐藏/清理

- `Build` 只解析 JSON 并登记运行时（不加载网格/不建组件）；A–B 处 Tick 仅记录一次 `DR_DEFERRED dist_cm≈67828 assets_loaded=0`。
- 主角/相机距洞门中心 ≤14,000 cm **或** G 卫兵预览激活时：`DR_LOAD_TRIGGER → DR_LOAD_BEGIN → 4 网格 LoadObject → 20 组件注册 → DR_LOAD_DONE`；实测热加载 **elapsed_ms=2.8 ms**（built=20/20, assets=4, missing=0）。随后可见并记录 `DR_VISIBLE visible=1 comps=20`。
- 离开范围且非预览：根组件 `SetVisibility(false)`（子组件保持不渲染）；退出 PIE 经 `FWorldDelegates::OnWorldCleanup → DR_RELEASE destroy=0 world_cleanup=1` 释放运行时表与 `FGCObject` 引用，无跨 PIE 残留。
- 与卫兵模块解耦：仅调用 `ThreeBodyGuardPass01::IsPreviewActive(Director)` 以在 G 预览时显示岩壁。

---

## 5. 朝歌卫士光照/构图 Pass02（`GUARD_PASS01` 增强）

### 5.1 问题定位（实看 `02b_closeup_idle_face_R_fill.png` 与离线/射线诊断）

- 原右脸近景背景中占比巨大的深蓝黑色块经屏幕射线命中确认是 **`ThreeBodyWorldDirector` 的 `ProceduralMeshComponent_83`（金字塔网格，`ColPyramid=0x3B4050`，线性约 0.044/0.051/0.080）** 以及门楼深色玄武岩块（`0x2B2E39`）；低配启动关闭 Lumen/GI（`r.DynamicGlobalIlluminationMethod 0` 等），背光竖直面仅有微弱天光/补光，几乎全黑。
- 旧版仅 1 盏 `GuardPreviewFillLight`：950 cd、半径 1400 cm、放在洞门中线偏左（距右卫士约 3.55 m），对背光右卫士面部贡献不足；旧近景机位（右上偏移 55 cm）正对黑墙；旧总览/全身机位也存在旗杆遮挡或黑背景。

### 5.2 多灯组实现（配置驱动，`ThreeBodyGuardPass01.inl`）

- 新增 `FLightSpec` / `FActiveLight`：`preview.lights[]` 每项含 `name / mode(preview|environment) / loc_cm / intensity / radius_cm / color / source_radius_cm / specular_scale / pulse / phase`；保留旧 `fill_*` 字段作为缺省兼容回退。
- `EnsureGuardLights`：仅在需要时懒创建（首次进入 G 预览或主角/相机距 `env_center_cm` ≤3200 cm），`UPointLightComponent` 全部 `Movable`、`CastShadows=false`、`SourceRadius` 柔光源、`SpecularScale` 可调、`VolumetricScatteringIntensity=0`、`IndirectLightingIntensity=0`；不保存任何资产。
- `UpdateGuardLights`：环境灯在 `bEnvNear || bPreview` 时激活（带细微 `pulse` 模拟火光呼吸），预览灯仅在 G 预览时激活（0.15 s 风格平滑开启/退出渐灭）；A–B 不创建组件、不点亮。日志 `PREVIEW_LIGHTS / PREVIEW_FILL（每个灯，shadows=0）/ PREVIEW_LIGHT_RIG active=1|0`。
- 实现细节：`FMath::FInterpTo` 为逐帧线性衰减，低帧率/空闲节流时余辉尾巴可跨数秒；最终在 `CurrentIntensity<0.5` 时吸附到 0，验收脚本轮询至全部灯 `<1.0` 后再判定。

| 灯名 | 模式 | 位置（洞门/卫士局部） | 强度 cd | 半径 cm | 颜色 (R,G,B) | 柔光/高光 | 作用 |
|---|---|---|---:|---:|---|---|---|
| `EnvGateWarm` | environment | portal depth 5.2, lat 0, z 41.4 m | 22,000 | 3,000 | 1.00, 0.60, 0.34 | 25 / 0.15 | 洞门火盆暖环境主光（照亮平台、卫士、门柱与岩壁暖调，带 4.5% 脉搏） |
| `EnvGateCool` | environment | depth 6.4, lat 0, z 43.6 m | 9,000 | 3,600 | 0.50, 0.64, 0.95 | 40 / 0.06 | 檐口冷天光，提供冷暖对比与顶部层次 |
| `EnvLintelWarm` | environment | depth 3.6, lat 0, z 42.5 m | 6,500 | 1,200 | 1.00, 0.65, 0.42 | 18 / 0.12 | 门楣/门柱上半暖补，抬升黑门楼暗部并给卫士顶部暖轮廓 |
| `EnvWallWashR` | environment | depth −1.1, lat −5.1, z 40.9 m | 9,000 | 1,500 | 0.92, 0.78, 0.62 | 20 / 0.10 | 右翼岩壁洗墙 + 右卫士暖轮廓 |
| `EnvWallWashL` | environment | depth −1.1, lat +5.1, z 40.9 m | 8,000 | 1,500 | 0.95, 0.72, 0.46 | 20 / 0.10 | 左翼岩壁洗墙（夕阳反弹调） |
| `PreviewKeyR` | preview | 右卫士头 + 前 1.15 m / 右 0.40 m / 上 0.30 m | 1,800 | 650 | 1.00, 0.86, 0.74 | 10 / 0.30 | 右卫士面部主光（定位在相机侧近距柔光；试过 9,000 过曝发白，1,800–3,000 区间保留肤色/眉骨层次） |
| `PreviewFillR` | preview | 右卫士头 + 前 1.05 m / 左 0.85 m / 下 0.10 m | 900 | 600 | 0.58, 0.70, 1.00 | 14 / 0.15 | 右卫士冷辅光，提亮背光侧眼窝/发丝暗部而不抹平明暗 |
| `PreviewRimR` | preview | 右卫士头后 0.55 m / 右 0.25 m / 上 0.95 m | 850 | 450 | 1.00, 0.78, 0.58 | 8 / 0.50 | 发丝/肩甲轮廓光，分离深色头发与岩壁背景 |
| `PreviewFillL` | preview | 左卫士头 + 前 1.05 m / 左 0.72 m / 上 0.05 m | 900 | 600 | 0.62, 0.74, 1.00 | 12 / 0.15 | 左卫士阴影侧补光 |

- **无截图后期**：全部验收截图由官方 `SceneCaptureToolset.CaptureGameViewport` 直接输出 PNG；未改曝光/色调/对比度/亮部或做任何图像处理，仅在 PIE 内移动预览相机、隐藏/恢复 HUD（`H` 键）及使用灯光/环境本身。

### 5.3 构图调整

| 镜头 | 旧设置 | 新设置 | 目的 |
|---|---|---|---|
| G 总览（`preview.camera_*`） | depth 8.55 m, z=terrain+1.62, FOV 94, target depth 2.35 m | depth 8.15 m, z=平台顶+1.52 m, FOV 88, target depth 2.65 m / z=平台顶+1.06 m | 画面更紧凑，双卫士完整入画且左右岩壁夹道形成框架 |
| 左/右脸近景（`02`/`02b`） | fwd 140/145 cm，右偏 +48/+55 cm；FOV 34 | 靠洞门中心一侧 3/4：fwd 140 cm，横向 ±95 cm（左卫士 −95、右卫士 +95，朝平台中心侧），上 8 cm；FOV 34 | 人物居三分线附近，背景由死黑金字塔转到受光夹道岩壁，保留鼻梁/眼窝/颧骨自然阴影 |
| 右发丝侧景（新增 `03b`） | 无 | 右卫士外侧 20 cm 前 / 100 cm 侧 / 上 10 cm，FOV 34（与左 `03` 对称） | 验证右卫士暗侧发丝/耳颈/轮廓光 |
| 全身（`04`/`04b`） | 旧右 04b 固定 depth 4.30 / lat −0.80 FOV 52；旧左 04 fwd 400 常被旗杆挡 | 以头骨为基准 前 250 cm / 朝中心侧 95 cm / 上 27 cm，瞄准点向岩壁侧平移 55 cm，FOV 68 | 全身头脚完整入画；旗杆在相机后方不入画；黑门柱滑出画外；背景为暖光岩壁 + 碎石，人物居三分线 |
| 攻击面部/全身 | 复用旧 L 机位 | 复用新 L 镜头；头部表情与出拳姿态清晰 | 动作不退化验证 |

---

## 6. 最终实机验收结果（同一 PID 11292，Selected Viewport PIE）

### 6.1 编译

- 唯一一次 Live Coding：`python -B Tools\ResidentReview\livecoding_compile.py --expected-pid 11292 --ready-wait 10 --timeout 2400` → `Saved/ResidentReview/hot_reload/compile_20261222_034749.json`，`Result: Success` / `Live coding succeeded`（工具等待 1208.49 s，其中日志显示编译前编辑器等待期间每 30 s 出现一次无关的 `HTTP request timed out ... google.com/generate_204`，实际 UbaCli/链接在 20:07:56–57 UTC 约 1 s 完成；期间无编译错误、未重启编辑器）。

### 6.2 守卫验收（最终目录 `Saved/ResidentReview/guard_pass01_20261222_042914/`）

- `summary.json`：**PASS passed=55 failed=0**，completedAt `2026-12-22T04:29:43`；16 张 1280×772 PNG；`frame_timings.json`。
- 核心断言保留：A 默认守卫延迟加载（`DEFERRED_LOAD assets_loaded=0`）；G 触发就绪 0.213 s（热缓存）；`SK_Guard`/`SK_Guard_Head` 骨 152、头 LeaderPose、51 Morph 解析 8/8；双 Groom 可见+绑定；非 T 姿（双手距 58–60 cm、低于头骨 75 cm、头高 160 cm）；源动画推进 0.567 s/0.55 s；表情 `EXPR_SETUP/EXPR_STATE/EXPR_BLINK`；F 切换 walk/jog/attack 且手骨跨动作差异 33.22 cm；退出恢复 `ThreeBodyCharacter_0`、主角位置 `[-70400, 20400, 1291.29]` 不变；二次 G 重入不重复 `ThreeBodyGuardPass01: LOAD_BEGIN`（计数 1）。
- 新增断言：`PREVIEW_FILL` 每灯 `shadows=0`、`PREVIEW_LIGHT_RIG active=1 preview_lights=4 env_lights=5 total=9 shadows=0`、退出后 `PREVIEW_LIGHT_RIG active=0` 且 9 灯强度全部衰减到 0。

**最终截图（`guard_pass01_20261222_042914/screenshots/`，官方 Captures，1280×772）：**

| 文件 | 字节 | SHA-256 前 16 | 目检结论 |
|---|---:|---|---|
| `00_A_default_deferred.png` | 1,398,897 | `931e23372dbc92f3` | A 点默认，无守卫/岩壁加载 |
| `01_overview_idle_clean.png` | 979,888 | `9be57b2c2eb91cef` | 双卫士+火盆+暖光门楼+左右受光岩壁，无 HUD |
| `02_closeup_idle_face_L.png` | 1,383,067 | `151552c5138cc346` | 左卫士 3/4 脸：眉眼/鼻唇/束发/衣领清晰，背景暖调岩壁，保留侧光明暗 |
| `02b_closeup_idle_face_R_fill.png` | **1,412,360** | `db28d9afd102f828` | **右卫士背光侧脸**：原黑块消失，改为全幅受光风化岩壁；五官（眉/眼/鼻/唇）、发丝高光、灰白立领与暗纹衣甲均清晰，眼窝/颊侧保留柔和阴影 |
| `03_closeup_idle_hair_side_L.png` | 1,059,787 | `e4f9653cdf4b2e6e` | 左卫士侧后发丝/耳/侧脸，火焰盆虚化 |
| `03b_closeup_idle_hair_side_R_fill.png` | 947,424 | `84ecbacda4af4ddc` | 右卫士侧发/束发/耳/侧脸，冷辅光+暖轮廓可读 |
| `04_closeup_idle_body_full_L.png` | 1,428,018 | `4f8fbd9d8eeb58ef` | 左卫士全身头脚完整，岩壁+碎石背景，人物居右三分线，仅右缘窄门柱边 |
| `04b_closeup_idle_body_full_R_fill.png` | 1,457,586 | `e5e0a2594034983a` | 右卫士全身头脚完整，脸/衣甲腰带/护臂/裙甲/佩剑/靴可读；背景岩壁+碎石，左缘仅窄暗边 |
| `05_action_walk_overview.png` / `05_action_jog_overview.png` / `05_action_attack_overview.png` | 971,524 / 969,515 / 970,068 | `23a569bbb6c2b025` / `619607ac5a195a5e` / `219193cc442848ba` | F 巡行/疾行/戒备劈斩总览，夹道岩壁+暖光稳定 |
| `06_action_attack_face_L.png` | 1,362,477 | `796bacf1feacdf2b` | 攻击中左脸/出拳表情可读 |
| `07_action_attack_body_L.png` | 1,488,169 | `e058b5195c3b87fe` | 攻击动作上身动态、发丝/护臂/岩壁背景可读 |
| `08_overview_idle_after_actions.png` | 964,227 | `0f85ae0d9aa4bb54` | 动作循环后回待机总览 |
| `09_exit_return_hero_view.png` | 1,410,195 | `681ab9df66d7159e` | G 退出恢复 A 点第三人称+HUD |
| `10_preview_reenter_cached.png` | 1,017,050 | `dd28a432a9e12247` | 缓存重入预览，岩壁/灯光重建一致 |

### 6.3 Dark Ruins 验收（最终目录 `Saved/ResidentReview/dark_ruins_pass01_20261222_042943/`）

- `summary.json`：**PASS passed=26 failed=0**，completedAt `2026-12-22T04:29:58`；4 张 1280×772 PNG（隐藏 HUD）+ `frame_timings.json`。
- 关键断言：`DR_BUILD / DR_DEFERRED(assets_loaded=0) / DR_LOAD_TRIGGER(reason=guard_preview) / DR_LOAD_DONE built=20/20 assets=4 tris_lod0=27866 shadows=12 collision=0`；20 组件全部 `NO_COLLISION`、`CullDistance=16000`；网格仅 4 个选中子集；材质路径仅为中继 MI 且无 `M_MS_CustomGeneral/Smart/VirtualTexture`；9 灯创建（5 环境+4 预览）、全无阴影且体积散射 0；A 点（退出预览后）岩石隐藏且 9 灯强度归 0、`PREVIEW_LIGHT_RIG active=0`；主角位置不变；无 Dark Ruins 报错/缺资产/VT 警告。G 预览时实测灯强：EnvGateWarm 21,863 / EnvGateCool 8,879 / EnvLintelWarm 6,620 / EnvWallWashL 7,895 / EnvWallWashR 8,800 / PreviewKeyR 1,800 / PreviewFillR 900 / PreviewRimR 850 / PreviewFillL 900 cd（含脉搏波动）。
- `DR_LOAD_DONE elapsed_ms=2.8`。

**最终截图（`dark_ruins_pass01_20261222_042943/screenshots/`）：**

| 文件 | 字节 | SHA-256 前 16 | 内容 |
|---|---:|---|---|
| `01_rocks_overview_preview.png` | 965,339 | `dc37091cc9a0a757` | G 总览：暖光门楼居中，左右夹道风化岩壁 + 崖脚碎石 + 暖补光 |
| `02_rocks_R_flank_closeup.png` | 1,460,948 | `cfa2af53c700aceb` | 右翼（右卫士侧）岩壁与 2K 碎石近景，纹理/法线/阴影层次可读 |
| `03_rocks_L_flank_closeup.png` | 1,473,353 | `135dc661e05c3131` | 左翼岩壁脚 + 半埋碎石群（暖色调，阳光斜照） |
| `04_rocks_rubble_closeup.png` | 1,464,655 | `27c70e0b327aebbe` | 碎石/岩板贴近地面特写，无穿插/悬空/黑片 |

---

## 7. 性能与显存预算

### 7.1 帧耗时（LowSpec `t.MaxFPS 30` 上限，官方 `PerfToolset.StatsToolset.GetFrameTimings`，30 样本×0.05 s）

| 场景 | 目录 | frameMs mean / P50 / P95 / Max | gameThread P50/P95 | render P50/P95 | GPU P50/P95/Max |
|---|---|---:|---:|---:|---:|
| G 预览待机（5 环境灯+4 预览灯+双卫士+20 岩石组件） | `guard_pass01_20261222_042914` | 33.3335 / **33.3335** / **33.3335** / 33.3336 | 15.04 / 18.98 | 15.19 / 20.66 | 7.91 / **8.31** / 8.43 |
| 四动作全部加载后待机（同上+4 动画） | 同上 | 42.2518 / **33.3335** / **33.3336** / 300.88 | 16.48 / 22.61 | 14.68 / 19.62 | 7.94 / **8.26** / 8.73 |
| Dark Ruins 预览（双卫士+20 岩石+9 灯） | `dark_ruins_pass01_20261222_042943` | 42.2097 / **33.3335** / **33.3336** / 299.62 | 15.46 / 19.64 | 15.38 / 19.88 | 8.10 / **8.33** / 8.72 |

- 30 FPS 上限下 P50/P95 稳定 33.33 ms；GPU P95 8.26–8.33 ms、render P95 19.6–20.7 ms，与 Pass01 旧数据（GPU P95 8.52–8.73 ms）持平略好。
- 两轮涉及“动作后/岩石”采样各出现一次约 300 ms 的首样本单帧尖峰（gameThread 270–273 ms），与上一轮已记录的 265–278 ms 首样本尖峰同类（采样开始/同步瞬态），P50/P95 不受影响；原始逐样本数据见各目录 `frame_timings.json`。
- 对比 Pass01 首轮 `preview_idle`：本次该轮甚至无尖峰（max 33.33 ms）。

### 7.2 资源与 4 GB 显存预算（按资产/代码统计，非直接显存计数器读数）

- Dark Ruins 新增内容资产共 **9 个文件 / 3,271,631 B（≈3.12 MiB）**：4 网格 3,186,228 B + 材质/4 MI 85,403 B。运行时仅加载 4 个 `UStaticMesh` + 1 材质 + 4 MI（后者被网格引用）。**新增贴图 0、VT 0、大图 0**；复用已有 2K 岩石贴图（磁盘 2.7–3.4 MB/张，共 3 张）。
- 20 个 `StaticMeshComponent`：12 投影、8 不投影；无碰撞/无导航/无物理；CullDistance 16,000 cm；LOD0 三角统计 27,866（4–5 级 LOD/Nanite 保留）。
- 灯光：9 盏无阴影可移动点光（5 环境仅 G 3200 cm 内或预览开启；4 预览仅 G 预览；`VolumetricScatteringIntensity=0`，无额外阴影贴图/后期体积）。预览结束/远离 G 后强度归 0。
- 进程 WorkingSet：最终 PIE 停止后 PID 11292 ≈ 2,544,283,648 B（≈2.37 GiB），Responding=True；全程无 D3D12 OOM/device removed、无 Fatal、无崩溃或自动重启。
- 限制：未直接读取 GPU 专用显存占用计数器；依赖网格/材质体量、无新贴图/无 VT、GPU P95 8.3 ms 与 WorkingSet 作为低配证据。

---

## 8. 主线回归（全新 PIE，A–B 不触发守卫/岩壁加载）

- `capture_acceptance.py --expected-pid 11292` → `Saved/ResidentReview/acceptance_20261222_043011/`：
  - 3 张 1280×772：`01_A_third_person.png`（1,402,903 B，SHA `9a0de0409cde5456`）、`02_wenwang_crates.png`（1,426,760 B，`936bae4e803cf3e1`）、`03_B_fire_scene.png`（1,415,003 B，`4c5403a8679767ec`）；定位误差 1.44 / 1.458 / 1.745 cm；三机位帧耗时均值 33.33 ms、P95 33.33 ms（脚本输出）。
- `interaction_probe.py --expected-pid 11292` → `Saved/ResidentReview/interaction_20261222_043023/`：
  - 木箱 5 次 E：`handledTicks=[1,1,1,1,1]`；对话后周文王移动 868.1 cm、Bo 1015.7 cm；按 W 后主角 369.0 cm、周文王 319.9 cm、Bo 451.1 cm，跟随距 545.0 / 607.1 cm。
  - 营火 6 次 E（3 捆碎柴 + 3 次打火）：`handledTicks=[1,1,1,1,1,1]`；`newJournalLines=7`；新增日志依次为木箱/沙漏/文王对话 + 三捆碎柴/第一次火星/第二次火星/营火重新燃起。
  - 13 张交互截图保存于同目录。
- 日志证据（A/B PIE 段：`DR_BUILD` 起至末尾，512 行）：
  - `ThreeBodyDarkRuinsPass01: DR_BUILD ... assets=4 rocks=20 ... lazy_load=1`；
  - `DR_DEFERRED dist_cm=67828 ... assets_loaded=0`；**`DR_LOAD_TRIGGER=0`**；
  - `ThreeBodyGuardPass01: DEFERRED_LOAD ... assets_loaded=0`；**`ThreeBodyGuardPass01: LOAD_BEGIN=0 / LOAD_TRIGGER=0`**；
  - `ThreeBodyFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low`（20:30:08.915 UTC，在 `DR_BUILD` 行前 35 ms）、`ThreeBodyWardrobe: attached Bo wardrobe verts=18298 tris=32205 ... fallbackMat=0`、`HAIR_STYLE grooms_tuned=1 length_scale=1.16`、`BO_PERF state=cold_brace real_metahuman=Bo`；
  - `[FireBridge] UnrealSharp C# 营火规则已接管（类 /Script/UnrealSharp.ThreeBodyFireRulesBridge_C）`；`CAMPFIRE_STATE fire=0 lit=1 vfx_active=1 audio=1`；
  - PIE 结束时 `DR_RELEASE destroy=0 world_cleanup=1` / `ThreeBodyGuardPass01: RELEASE destroy=0 world_cleanup=1`。

---

## 9. 可撤回/回滚

1. **内容资产**：`python -B Tools\DarkRuinsPass01\rollback_dark_ruins_pass01.py`（默认 dry-run，列出 8 个 `delete` 项 + 1 个已不存在/`already_absent`；仅当 SHA-256 与 `Saved/ResidentReview/dark_ruins_pass01_manifest.json` 一致且加 `--execute` 时才删除新建的 4 网格副本 + 4 中继 MI + 1 新建材质）。不触碰任何既有工程文件。
2. **运行时优雅降级**：删除上述内容文件后，`ThreeBodyDarkRuinsPass01::Build` 仍读 JSON，但加载网格时 `DR_ASSET_MISSING` 并不建组件/不崩溃；删 `Content/Data/threebody-dark-ruins-pass01.json` 则 `DR_BUILD skipped config_invalid`。彻底移除代码：删除 `ThreeBodyWorldDirector.cpp` 中 `#include "ThreeBodyDarkRuinsPass01.inl"` 与 `ResetDirector/Build/Tick` 3 行调用，并删除 inl 文件。
3. **配置级回退**：Dark Ruins 全部布点在 JSON `rocks[]` 中，可删减/移动后重跑生成器；守卫灯光/机位在 `threebody-guard-pass01.json` 的 `preview.lights[]`、`camera_*`、`fov_deg` 中，可经 `build_guard_pass01.py` 调整后无需重新编译。
4. **Git 边界**：未 `git commit`/`git clean`/`git reset`，未删除任何既有内容。

---

## 10. 风险、限制与后续建议

1. **仅 4 星（8 个网格实例）未全部剪下**：只取了 4 个网格（2 岩壁实例 + 2 岩板 + 16 碎石）；未复制原生 33–66 MB 法线/4K–8K 贴图与 Megascans Smart/VT 主材质，因此成品材质为工程内 2K 岩石贴图（D/N/R 已有资源）UV0 映射，近看（<0.5 m）不如原生扫描贴图细腻；已通过 `UVScale=1.6` 与 2K 法线/粗糙度获得稳定质感，避免 4 GB 显存与 VT 风险。
2. **Nanite 开启**：4 个网格资产本身为 Nanite 开启（未修改资产）；虽然 LOD0 三角/包体很小且实测 GPU P95 ≈ 8.3 ms，但 4 GB 显存设备上的 Nanite 流送余量未用专用显存计数器直接验证；低配启动已关闭 Lumen/VSM，未新增任何 Nanite 关闭/修改设置。
3. **岩壁无碰撞**：为不干扰玩法/路线，20 个岩石组件全部 `NoCollision` 且不参与导航；玩家若离开平台/路线可从岩石内部穿过（视觉可穿模），但平台、金线净空 ≥1.65 m、卫士净空 ≥1.40 m，主线交互与路径不受影响。
4. **仅覆盖 G 洞门近景，未改 A–B 山体**：按“A–B 山坳或朝歌王宫洞门卫士场景”二选一，本轮集中在朝歌洞门（同时服务第二项卫士近景）；A–B 仍使用既有 Fab Mountain Tops 岩石，未改动。
5. **试错废弃的首版布局**：早前把岩壁半埋进金字塔导致深色金字塔三角穿出形成黑色尖片（见诊断目录 `guard_pass01_try1`、`dark_ruins_pass01_try1` 等，非最终版）；最终版夹道岩壁位于金字塔平面外，最终 16+4 张截图无该尖片。早期 `try*` 目录仅作过程留存，不应当作最终证据。
6. **灯光衰减尾与帧率**：`FInterpTo` 逐帧衰减，PIE 空闲节流时余辉归零需数秒；已在 `<0.5 cd` 吸附为 0，并在验收中轮询等待。G 预览退出/远离后 9 灯全 0、岩石隐藏；不应在未到达 G 或预览时产生额外 9 灯开销。
7. **3 盏环境灯常驻 G 范围的轻度性能影响**：主角走近 G（3200 cm 内）即使不按 G 预览也会开启 5 盏环境灯（无阴影点光）与岩壁显示，旨在改善普通到达时的洞门可读性；A–B 实测不创建/不加载。若极低配仍吃紧，可把 `env_active_radius_cm` 调小或把 `env_*` 灯改 `mode=preview`（仅配置改动）。
8. **单次样本首帧尖峰**：两轮采样各有一次 ~300 ms 首样本尖峰（gameThread 270 ms），历史 Pass01 同类；P50/P95 稳定，长时压测仍建议复查是否与 MCP 采样/同步首帧有关。
9. **外部监控会话对示例工程的改动**：03:36:31 将 `Stage/Fab/DarkRuinsSample` 的 `DarkRuins.uproject` 改名 `DarkRuinsSample.uproject`、瘦身 `Config/DefaultEngine.ini`(-448 B) 与 `DefaultGame.ini`(-4 B) 并移除空 `stage/`；非本会话改动，Content 13,798 文件完整且哈希一致；本会话从未打开示例工程。
10. **中继 MI 与原路径**：新建的 4 个中继 MI 占用了原 `/Game/MS/3D/.../MI_*` 路径；若将来迁入完整示例/其他素材包，应先合并这些路径避免覆盖（同路径同名但内容不同）。4 个网格 `.uasset` 与示例完全相同。
11. **光照主观参数**：主光 1800 cd/辅光 900 cd/轮廓 850 cd、环境 6500–22000 cd 由多轮实拍（9,000 过曝→2,200→1,800；UV 3.2 重复→1.6；门柱滑出画外等）确定；若更换天象/时段或曝光策略需重新目检。

---

## 11. 本轮改动文件与最终哈希

### 11.1 新建内容资产（9 个，共 3,271,631 B；详见 `Saved/ResidentReview/dark_ruins_pass01_manifest.json`）

| 路径 | 字节 | SHA-256 前 16 |
|---|---:|---|
| `Content/MS/3D/Quarry_Cliff_ubhubhyda/Smart/SM_ubhubhyda_Smart_N1.uasset` | 1,750,879 | `080eca1a5ee9e46e` |
| `Content/MS/3D/Quarry_Cliff_ubhubhyda/Smart/MI_ubhubhyda_Smart.uasset` | 13,811 | `1a46de26c16110d7` |
| `Content/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/SM_Cracked_Nordic_Beach_Cliff_ulypfbkqa_01_N1.uasset` | 1,326,654 | `239065e6c2f597cb` |
| `Content/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/MI_Cracked_Nordic_Beach_Cliff_ulypfbkqa.uasset` | 14,489 | `50d50f99e49a5a57` |
| `Content/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1.uasset` | 51,322 | `e27112da52ccd8ab` |
| `Content/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/MI_Nordic_Beach_Rock_vgjjbfvmw.uasset` | 14,333 | `f6722988ad9ba831` |
| `Content/MS/3D/Nordic_Beach_Rock_vgjicivmw/SM_Nordic_Beach_Rock_vgjicivmw_01_N1.uasset` | 57,373 | `48b7a8653983723f` |
| `Content/MS/3D/Nordic_Beach_Rock_vgjicivmw/MI_Nordic_Beach_Rock_vgjicivmw.uasset` | 14,302 | `fde92497f9ddbf88` |
| `Content/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock.uasset` | 28,468 | `c61fd8963d03cdd3` |

### 11.2 新增源码/配置/工具

| 路径 | 字节 | SHA-256 前 16 |
|---|---:|---|
| `Source/ThreeBody/ThreeBodyDarkRuinsPass01.inl` | 15,073 | `55962835c037ab57` |
| `Content/Data/threebody-dark-ruins-pass01.json` | 13,556 | `5cc6eef1c0e4a296` |
| `Tools/DarkRuinsPass01/build_dark_ruins_pass01.py` | 20,246 | `1b73c7bd1e4467e1` |
| `Tools/DarkRuinsPass01/verify_dark_ruins_pass01.py` | 10,336 | `1ae09d00c82a140e` |
| `Tools/DarkRuinsPass01/create_rock_material_ue.py` | 14,990 | `590a522637d94f32` |
| `Tools/DarkRuinsPass01/review_dark_ruins_pass01.py` | 22,150 | `94d58a9fac93e793` |
| `Tools/DarkRuinsPass01/rollback_dark_ruins_pass01.py` | 2,672 | `d4d24726fbb15807` |
| `docs/UE5/DARK_RUINS_PASS01.md` | — | 本文档 |

### 11.3 修改既有文件

| 路径 | 字节 | SHA-256 前 16 |
|---|---:|---|
| `Source/ThreeBody/ThreeBodyGuardPass01.inl` | 59,942 | `ce8c595ec5415861` |
| `Source/ThreeBody/ThreeBodyWorldDirector.cpp` | 79,406 | `0a86f848f85f2385` |
| `Content/Data/threebody-guard-pass01.json` | 9,782 | `e9ffa9cd0203ca49` |
| `Tools/GuardPass01/build_guard_pass01.py` | 17,176 | `17b5e37de5776290` |
| `Tools/GuardPass01/verify_guard_pass01.py` | 11,217 | `389d0db4dd05aeaa` |
| `Tools/GuardPass01/review_guard_pass01.py` | 39,181 | `169e797fcf17c484` |
| `docs/UE5/GUARD_PASS01.md` | — | 追加 Pass02 光照/构图修订索引 |

### 11.4 新增/更新证据

- 复制核验：`Saved/ResidentReview/dark_ruins_pass01_copy_verify.json`；网格复制：`dark_ruins_pass01_mesh_copy.json`
- 资产清单/哈希/回滚基准：`Saved/ResidentReview/dark_ruins_pass01_manifest.json`
- 最终验收：`Saved/ResidentReview/guard_pass01_20261222_042914/`（`summary.json`、`frame_timings.json`、`screenshots/*.png` 16 张）、`Saved/ResidentReview/dark_ruins_pass01_20261222_042943/`（`summary.json`、`frame_timings.json`、`screenshots/*.png` 4 张）
- 主线回归：`Saved/ResidentReview/acceptance_20261222_043011/`（3 截图）、`Saved/ResidentReview/interaction_20261222_043023/`（13 截图）
- Live Coding：`Saved/ResidentReview/hot_reload/compile_20261222_034749.json`
- PIE 启停：`start_20261222_042909.json` / `stop_20261222_043006.json`（守卫+Dark Ruins）、`start_20261222_043007.json` / `stop_20261222_043133.json`（A–B 回归）
- 最终状态：`Saved/ResidentReview/dark_ruins_pass01_final_state.json`
- 过程试错截图/日志：`Saved/ResidentReview/guard_pass01_try1..8`、`dark_ruins_pass01_try1..9`、`guard_pass01_diag_20261222`（非最终证据）

---

## 12. 复现步骤（全部官方 MCP，同一编辑器 PID 11292）

```powershell
cd E:\Projects\ThreeBody
# 0) 离线生成/校验 + 回滚演练（只读）
python -B Tools\DarkRuinsPass01\build_dark_ruins_pass01.py
python -B Tools\DarkRuinsPass01\verify_dark_ruins_pass01.py      # 69/69
python -B Tools\GuardPass01\build_guard_pass01.py
python -B Tools\GuardPass01\verify_guard_pass01.py               # 126/126
python -B Tools\DarkRuinsPass01\rollback_dark_ruins_pass01.py    # dry-run

# （仅首次新建/调整中继 MI 参数时，非 PIE 下经官方 MCP 执行）
# Tools\DarkRuinsPass01\create_rock_material_ue.py

# 1) 如需重新编译（仅改 inl/cpp 后）
python -B Tools\ResidentReview\livecoding_compile.py --expected-pid 11292 --ready-wait 10 --timeout 2400

# 2) 最终守卫 + Dark Ruins 验收（全新 PIE）
python -B Tools\ResidentReview\start_pie.py --expected-pid 11292
python -B Tools\GuardPass01\review_guard_pass01.py --expected-pid 11292          # 55/55
python -B Tools\DarkRuinsPass01\review_dark_ruins_pass01.py --expected-pid 11292 # 26/26

# 3) 主线回归（全新 PIE）
python -B Tools\ResidentReview\stop_pie.py --expected-pid 11292
python -B Tools\ResidentReview\start_pie.py --expected-pid 11292
python -B Tools\ResidentReview\capture_acceptance.py --expected-pid 11292
python -B Tools\ResidentReview\interaction_probe.py --expected-pid 11292
python -B Tools\ResidentReview\stop_pie.py --expected-pid 11292
python -B Tools\ResidentReview\status.py --expected-pid 11292
```

---

## 13. 约束遵守说明

- 全程仅操作同一常驻官方 MCP 编辑器 **PID 11292**；仅用 `start_pie.py/stop_pie.py`（`PlayMode_InViewPort`，Selected Viewport PIE）、官方 `SceneCaptureToolset.CaptureGameViewport`、`PerfToolset`、`InputToolset.ApplyInput`、`PythonScriptingTools` 与 Live Coding；未开新编辑器/独立游戏/额外窗口，未接管桌面，未重启/关闭/结束任何编辑器进程。
- 未打开或运行示例工程/整图；对 `Stage/Fab/DarkRuinsSample` 仅做离线文件/字符串读取与 4 个网格 + 必要中继资产复制；未批量 `load_asset`（仅针对 4 个选中网格读取包围盒/三角数，并逐个确认）。
- 未改 `Tools/OpenEditor.ps1`、`Config/`、`ThreeBody.uproject`、`Build.cs`、类头文件/UCLASS 布局、插件/引擎/系统；未付费、未领取许可、未联网上传/下载、未调用 Fab/Launcher 登录、未读取凭据。
- 未执行 `git commit`/`git clean`/`git reset` 或任何删除既有文件操作；仅追加/创建 §11 所列新建资产与文件并修改列出的源码/工具/文档。
- 最终已官方 `StopPIE`，`status.py`：`pie_running=False (pie_worlds=0)`，仅 Editor 世界 `/Engine/Maps/Entry`；`UnrealEditor.exe` 仅 PID 11292，Responding=True，WorkingSet≈2.54 GB；证据 `Saved/ResidentReview/dark_ruins_pass01_final_state.json`。
