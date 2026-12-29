# WenwangCast · 周文王真实 MetaHuman 离线接入准备

> 范围：仅写入 `Stage/Characters/WenwangCast/`。**本轮未编译 UE、未启动/操作 UE、未调用 UE MCP、未联网上传、未动 `Source/Content/Script/Config/Tools`、未提交或清理 git。**
> 结论先行：A 点周文王已从“程序拼人”改为可无痛合并的**真实独立 MetaHuman 装载器 + 原子回退**；衣装复用现有 77 骨 LBS Wardrobe 数据并生成周文王专用土褐做旧图集。资源未就绪时自动保留旧几何，不软锁、不露白 T 恤。常驻 UE 编译/PIE 验收待后续调度。

## 1. 选角盘点（真实本地数据）

证据图：`Docs/PresetThumbs/shortlist_walter_aoi_sookja.jpg`、`all_presets_headshots.jpg`、`all_presets_face_BC_sheet.jpg`、`candidates_full.jpg`（均从本地引擎官方预设 `.uasset` 内嵌缩略图/BaseColor 贴图只读提取）。

| 候选 | 来源/状态 | 年龄与风霜 | 族裔/性别 | 须发成品 | 体态/衣装适配 | 判定 |
|---|---|---|---|---|---|---|
| **Walter** | 本地引擎 `/MetaHumanCharacter/Optional/Presets/Walter`（9,999,940 B，sha256 `6d7ff0db…`）；未绑定未烘 2K 纹理 | **最佳**：额纹、眼袋、法令纹、老年斑明显，官方“Old man with longer hair” | 白人男性，不似华人脸 | `WI_Hair_S_BobLayered`（中长灰发）+ `WI_Goatee_L_Wavy` + `WI_Goatee_S_SoulpatchStrip` + `WI_Mustache_L_Wavy` | 清瘦；与 Bo 的壮实体型不同，Wardrobe 肩/胸/袖贴合需实机调 `WardrobeShellOffsetCm` | **P0-A 年龄/风霜首选**；若必须华人脸则不选它 |
| **Aoi** | 本地引擎 `/MetaHumanCharacter/Optional/Presets/Aoi`（9,301,192 B，sha256 `9dad2cb4…`）；未绑定未烘 2K 纹理 | 面部有斑点/眼袋但更偏 35–45 岁，风霜感弱于 Walter | **东亚男性** | `WI_Hair_S_UpdoBuns`（发髻）+ `WI_Beard_L_Full` + `WI_Mustache_L_Full`，古风完成度最高 | 偏壮，接近 Bo 体型；Wardrobe 贴合相对更稳 | **P0-B 华人脸/古风须发首选**；需接受年龄偏差，严格 50–65 岁需后续在 MetaHuman Creator 进一步增龄 |
| Sook-ja | 本地预设 | 东亚老年皱纹很强 | 女性 | 短发，无长须 | — | 排除（性别不符） |
| Bo | 已组装 `/Game/Chaoge/Cast/MH_Bo_Optimized` | 圆脸微胖，并非文字旧稿假设的清瘦年轻人 | 男性 | 侧分刘海、薄绒毛、无胡须件 | — | **硬排除**（已定追随者，不得共脸；工具与运行时双重拒绝 Bo） |
| Kellan | `Stage/Fab/MotionSample/Content/MetaHumans/Kellan`（已绑定样例，主工程缺 `/Game/MetaHumans/Common`） | 年轻 | 非华人 | 360 Waves 短发 + 薄 Stubble | 现代休闲装 | 排除（年龄/族裔/依赖均不合，不能冒充高质量周文王） |
| Chinese Ancient Guard | 已落地 `/Game/Guard` | 年轻武者 | 东亚男性 | 发髻 Groom | 衣甲/裙甲/剑槽，非学者 | 排除（`CHINESE_GUARD.md` 明确只作甲士、不占文王/学者） |
| 其余 26 个本地预设 / Stage Fab 样本 | 引擎预设与 Echo/Paragon 等 | 非老年或无古风成品 | — | — | — | 排除 |

**Fab 公开目录只读线索（2026-12-22 仅查公开页；未登录、未领取、未购买、未下载）**：

| 公开条目 | 公开页事实 | 判定 |
|---|---|---|
| `Kung-Fu Master Old Man`（Brownblank Studio，listing `f8c2d687-…`） | 付费（公开报价 46,622 KRW）；UE5 Manny 骨架；约 24,134 顶点；头部仅 3 个基础 LiveLink blendshape（眨眼/张颌）；无动画；武师不是学者 | 排除：非 MetaHuman 原生表情/动捕链、非成品古装学者、付费未拥有 |
| `Ancient Chinese Farmers`（ankagamestudio，listing `5cf7284e-…`） | 付费（公开报价 33,298 KRW）；6 个农夫各 21,824–42,202 顶点；UE5 骨架 + 52 ARKit blendshape；124 张贴图；同一守卫包作者 | 排除：付费未拥有、非 MetaHuman RigLogic、农夫题材不合学者主角 |
| `Metahuman Editable - Elderly Person [Actor Shop]`（listing `35d1ad22-…`） | 付费（公开报价 6,648 KRW）；`.mhpkg`，UE5.6；默认头发/身体模板；未说明东亚脸/胡须；仍需绑定组装 | 低优先，不采用：付费未拥有且不解决华人老者+须发成品 |
| `Old Man - Editable MetaHuman Character Preset`（搜索命中 listing `fd2b3b9c-…`） | 公开页 404，无法核实当前价格/许可；搜索摘要称 `.mhpkg`、UE5.6+ | 不采用：无法核实且需购买/绑定 |

**结论：公开免费资源中没有可直接替代的“成品古代东亚老者”**，本地未绑定官方预设 `Walter`/`Aoi` 仍是唯一授权干净、可复现的 MetaHuman 来源。

**关键可行性**：本地预设与 Bo 源预设同样是未绑定 `MetaHumanCharacter` 源资产；Bo 的实机记录证明该状态 `has_face_dna_blendshapes=false / has_high_resolution_textures=false / can_build=false`。要变成可 Runtime 的 Optimized 成品，必须走一次官方绑定 + 纹理源流程；**此前 Epic 授权只覆盖 Bo，本轮禁止上传/登录，因此本 Stage 不包含任何提交云端请求的代码**。常驻验证脚本只做本地复制、预检、已就绪后的本地组装与只读复核。

## 2. 实际交付物

| 路径 | 内容 |
|---|---|
| `Patches/01_real_wenwang_runtime.patch` | **可直接合并的最小补丁**：`Source/ThreeBody/ThreeBodyWorldDirector.cpp` 仅 5 处（15 行新增/1 行替换）+ 新增 `ThreeBodyWenwang.inl`、`ThreeBodyWenwangWardrobe.inl`；已通过只读 `git apply --check` |
| `Overlay/Source/ThreeBody/ThreeBodyWenwang.inl` | 真实周文王装载器：严格匹配 Wenwang 专属蓝图/网格名、拒绝 Bo 资产；真实骨架校验（Body≥100 骨含 `head`、Face≥100 骨且 `FACIAL*`≥100）；LOD1；Groom 关模拟+不投影；先加载专用衣装材质再挂 77 骨 LBS Wardrobe，成功后隐藏默认服装；只取旧 `BuildWenwang` 的 Box 结果重挂五层沙漏箱（不提交旧人物几何）；任一关键步骤失败销毁已建部分并回退旧几何；全部弱引用 + `OnWorldCleanup` 清理 |
| `Overlay/Source/ThreeBody/ThreeBodyWenwangWardrobe.inl` | 从 `ThreeBodyBoWardrobe.inl` 适配的**独立命名空间/Ticker/材质路径**副本；复用现有 17,986 顶点 / 31,695 三角衣装几何（不新建模），不触碰 Bo 运行时 |
| `Assets/Textures/T_WenwangWardrobe_{BC,N,ORM}.png` + `preview/` | 离线再调的 2048×2048 周文王专用 PBR 图集（实测统计见 `Docs/wardrobe_texture_report.json`）：Robe 灰麻→土褐旧袍（均值 RGB 127/113/93→110/91/72）；Cloak 灰紫→土褐（B 通道 101→49，已去紫）；Sash 锈红→暗褐；Wraps 更脏更暗；**Hide 轻度脏化、Leather/Bronze/Dark 保持不变、Normal 与源逐字节一致**；布类 ORM 粗糙度上调 0.04–0.08 |
| `Tools/generate_wenwang_wardrobe_textures.py` | 上述图集的可复现生成器（读取现有 CC0 来源 Bo 图集，只写本 Stage） |
| `Selection/build_choice.json` | **默认未武装**：`preset=""`、`operator_confirmed=false`；列明 `walter`/`aoi` 真实哈希与装束特征；`cloud_binding.authorized_in_this_stage=false` |
| `Tools/ue/import_wenwang_wardrobe_ue.py` + `_via_mcp.py` | 常驻 UE 本地导入：只写 `/Game/Chaoge/WenwangCast/Wardrobe`，复用已验证的 GraphBuilder/纹理设置，有命名空间保护；无网络 |
| `Tools/ue/preflight_wenwang.py` | 只读预检（预设哈希、引擎须发/动作/表情文件、Wardrobe 资产、候选 flags、Bo 保护）；报告 `Docs/ue_preflight_report.json` |
| `Tools/ue/duplicate_preset_local.py` | 仅在配置已武装后本地复制所选预设到 `/Game/Chaoge/Cast/MHC_Wenwang_Candidate`，拒绝覆盖/拒绝 Bo；**不做也不调用绑定/纹理上传** |
| `Tools/ue/build_optimized_low.py` | 仅当候选已具备 `has_face_dna_blendshapes && has_high_resolution_textures && can_build_meta_human` 时，本地 `OPTIMIZED/LOW` 组装到 `/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low` 并保存、统计；否则明确拒绝并提示等待用户另行授权 |
| `Tools/ue/verify_wenwang_asset.py` | 只读复核 BP Low、Body/Face 骨骼、DNA、Groom、独立于 Bo、Wardrobe 资产；报告 `Docs/ue_verify_asset_report.json` |
| `Tools/make_runtime_patch.py` | 从 Baseline/Overlay 可复现生成补丁；`--check` 验证补丁与当前 Overlay 无漂移 |
| `Tools/verify_offline.py` + `Docs/OFFLINE_REPORT.json` | 118 项离线校验全通过（真实字节/像素/引擎扫描数据 + 沙盒脚本守卫） |
| `Baseline/`、`Overlay/`、`Docs/PresetThumbs/` | 基线/覆盖副本、候选真实证据图；`Docs/wardrobe_texture_report.json`、离线报告 |

### 2.1 运行时行为说明（合并补丁后）

- 位置/朝向/碰撞/跟随/传送/`TalkWenwang` 交互完全沿用原 `FigureRoots[Wenwang]`；真实角色仅作为其子 Actor，Yaw `-90°` 对齐根 +X，脚底贴根。
- 默认中性脸：Face 以 leader pose 跟随 Body，不运行 Face AnimBP/RigLogic 高开销路径；**原生表情默认关闭**。验证时可用控制台变量 `tv.wenwang.expr`: `0=中性`、`1=愤怒`、`2=恐惧`、`3=喜悦`、`4=悲伤`、`5=惊讶`（引擎自带男性 Face Loop，10–12 秒，Face_Archetype_Skeleton、根运动关闭）。启用时临时解除 Face leader pose，关闭恢复；必须先在常驻 UE 核对颈/头接缝再决定是否接入剧情节拍。
- 动捕/模板动作：沿用 Bo 验证过的官方同源链 `AS_MH_Neutral_Stand_Idle_Loop` + `AS_MH_Neutral_Run_Loop_F`（缺失回退 Walk/Idle）；按根位移切 idle/移动，传送 >300 cm 不触发奔跑；移动速率夹在 0.82–1.12 略收老态步频。
- 衣装贴合：`WardrobeShellOffsetCm=1.0`、更新 30 Hz，可在源文件顶部常量按实机目检调整（不改资产）。
- 箱体：旧 `BuildWenwang` 只读取 `Box` 分节；五层格窗/铜角/尺寸/`BoxPivotM=(-0.20,0,1.44) m` 与旧版一致；依旧挂 `FFigureRig` 轻微随动；不挡路线、无碰撞。
- 失败回退：蓝图缺失/类错误、Body/Face 名不符或骨架非真实 MH、误用 Bo 资产、专用衣装材质缺失、衣装挂载失败、箱体为空 → 清理并返回 `false` → 原 `BuildFigureParts(Root, 1)` 旧周文王+旧箱体；日志 `ThreeBodyWenwang: FALLBACK ... legacy_geometry_wenwang=on`。
- 依赖顺序：`ThreeBodyWorldDirector.cpp` 必须先包含 `ThreeBodyWorldDirectorPrivate.inl`、`ThreeBodyWorldDirectorFollower.inl`（提供 `ThreeBodyWardrobeData` 与 Bo 的通用动画/组件辅助函数），再包含 `ThreeBodyWenwang.inl`；补丁已按此排列。

## 3. 后续常驻 UE 流程（不是本轮执行）

1. **用户选择**：`walter`（风霜年长最佳）或 `aoi`（华人脸+发髻全须最佳）；须由用户明确接受相应取舍。若之后要更贴合 50–65 岁东亚男性，建议先在 MetaHuman Creator 里以 Aoi 为基底做增龄/皱纹/灰须调整（仅建议，本 Stage 不操作）。
2. **导入衣装材质**（本地、无网络）：由常驻会话运行 `Tools/Cast/run_via_resident_mcp.py --expected-pid <real_pid> --script Stage/Characters/WenwangCast/Tools/ue/import_wenwang_wardrobe_via_mcp.py --timeout 180`，或编辑器内 `py .../import_wenwang_wardrobe_ue.py`；确认报告 `success=true` 且仅新增 `/Game/Chaoge/WenwangCast/Wardrobe/*`。
3. **预检**：运行 `preflight_wenwang.py`，确认 8 个通用模板动作/表情文件与所选预设的 Groom binding、Walter/Aoi 哈希、Wardrobe 资产和 Bo 保护均正常，且当前 `ready_for_local_duplicate=false`（未武装）。
4. **本地复制预设**：编辑 `Selection/build_choice.json` 设 `preset="walter"` 或 `"aoi"`、`operator_confirmed=true` 后运行 `duplicate_preset_local.py`，生成 `/Game/Chaoge/Cast/MHC_Wenwang_Candidate`（9 MB 左右、未绑定）。**此后 `preflight` 应显示 `candidate_ready_for_local_build=false`，`build_optimized_low.py` 会硬拒绝，属预期安全行为。**
5. **官方绑定 + 纹理源（仅建议，需用户另行明确授权，不在本 Stage 代码中）**：像 Bo 一样由被授权常驻会话在 MetaHuman Creator 对 `MHC_Wenwang_Candidate` 提交 `JointsAndBlendShapes` 绑定、设备码登录、下载 2K 面部/身体纹理源并保存；**不得复用“仅 Bo”的授权，不得自动登录；任何上传前须用户单独同意**。完成后 `has_face_dna_blendshapes=true / has_high_resolution_textures=true`。
6. **本地组装**：运行 `build_optimized_low.py`（建议 MCP 超时 ≥900 s；Bo 首次组装约 6 分钟）→ 保存 `/Game/Chaoge/Cast/MH_Wenwang_Optimized/**`；再运行 `verify_wenwang_asset.py`（应 `success=true`，无 Bo 依赖、Groom ≥2、Wardrobe ready）。
7. **集成**：常驻会话合并补丁、Live Coding/编译（本 Stage 未编译，不保证零编译告警）；**先保留旧回退可运行**，再重进 PIE 验证；若想先合补丁后补资源，也可安全合并——资源未就绪时自动回退旧几何。

## 4. 常驻 UE / PIE 验收清单（本轮未执行，后续勾选）

- [ ] 合并 `01_real_wenwang_runtime.patch` 后编译通过；不改头文件/UCLASS/持久结构体。
- [ ] 资产未就绪时：A 点仍显示旧周文王，日志 `FALLBACK reason=blueprint_class_load_failed ...`，E 对话/木箱/跟随无异常。
- [ ] 资源齐备后：日志 `ACCEPT real_metahuman=Wenwang_UE_Optimized_Low`、`legacy_geometry=skipped`、`unique_wenwang=1`；无 Bo 共享路径/DNA。
- [ ] **近景定妆**：与 Bo、海人对比不共脸；脏皱/眼神/须发成品（Walter 灰须或 Aoi 发髻全须）；默认不露白 T 恤/短裤；胡须/头发贴合下颌/头皮，无穿帮或明显现代发型。
- [ ] **衣装**：土褐旧袍/暗褐腰带/兽皮/裹缠可见，无灰紫残留；正背面肩、披风开口、袖口、手、下摆、膝/靴、左腰青铜短剑无大面积皮肤穿出或悬空；必要时调 `WardrobeShellOffsetCm` 0.7–1.2 并目检。Walter 清瘦体型是最高风险项。
- [ ] **沙漏木箱**：五层格窗、铜角、背带视觉仍在背后正确高度；不穿头/发/肩；携带/卸下/开箱交互与日志保持；箱体轻摆自然。
- [ ] **跟随/移动**：A 点跟随、近距停靠、>4200 cm 传送、H 等重定位后脚底贴地、方向正确；idle↔run/walk 切换不 T-pose、不明显滑步；远距传送不误触奔跑。
- [ ] **原生表情**：默认 `tv.wenwang.expr 0` 中性正常；`1..5` 能驱动原生 Face Loop；切回 0 后头颈接缝恢复、无错位；若接缝不可接受则保持默认关闭，后续改用 Face AnimBP/RigLogic 方案。
- [ ] **Groom 性能/稳定**：日志 `grooms_sim_off` 与数量正确；无 Hair 模拟警告；LOD1 正常；近远景切换不闪黑/消失。
- [ ] **4 GB 显存性能**：记录 A/B 基线帧耗时、显存/材质流送、首次加载耗时（首次编译 shader/DDC 冷启动较慢）；较 Bo 增量可接受；必要时把衣装更新降到 20 Hz 或用 `SetPaused/SetVisible`。
- [ ] **回退演练**：在隔离测试中临时让材质或蓝图不存在，确认自动回退旧几何、不崩溃、不残留第二套衣服/Ticker；恢复后重新进入 PIE 只出现一套 Wenwang。
- [ ] **剧情回归**：E 对话、木箱卸带/开箱、同行、火场、缩影岩皮卷交接、双星、朝歌验历/结局/H 湖岸等原逻辑与位置零改动；三飞星/结局不提前/延后。
- [ ] **与 PortraitLight**：真实角色脸部/须发/衣装/箱体仍进入角色光通道；世界几何不受新灯影响（补光沿用现状）。

## 5. 已知限制与诚实口径

- **本轮没有编译 C++、没有启动 UE、没有真实实机截图**；`OFFLINE_REPORT.json` 只代表离线字节/像素/结构/沙盒守卫检查。C++ 运行时/菜单位置/衣装贴合/表情接缝必须以常驻 UE 结果为准。
- 本地**没有**已完成绑定+烘纹里的“年长且华人男性”周文王成品；`Walter` 偏族裔不合，`Aoi` 偏年轻/壮，均非三全。Kellan/Guard 均主动排除而不是拿来凑数。
- 专用衣装图集是对现有 Wardrobe 几何的颜色/粗糙度再调，不是新雕塑；整体衣型与 Bo 同源，仅靠配色/去紫/做旧、不同体型与须发/箱体区分身份。若实机发现肩部开口或贴合仍像“同一套衣服”，需进一步在独立阶段做专用服饰资产或换用授权素材（本 Stage 未程序化新建人物/服饰）。
- 在线绑定/纹理源需用户另行明确授权；本 Stage 内所有 UE 脚本经离线检查确认不含 `request_auto_rigging` / `request_texture_sources` / 登录 / Fab / 网络调用，默认未武装；`build_optimized_low.py` 在绑定未完成时硬拒绝。
- `ThreeBodyWenwangWardrobe.inl` 依赖 `ThreeBodyWorldDirectorFollower.inl` 先行包含 `ThreeBodyBoWardrobeData.inl`；补丁已固定包含顺序，后续若重排 include 需保持。

## 6. 回滚

1. `git apply -R Stage/Characters/WenwangCast/Patches/01_real_wenwang_runtime.patch`（或在集成副本反向应用；本 Stage 未对现用源码执行）。
2. 删除新增的 `Source/ThreeBody/ThreeBodyWenwang.inl`、`ThreeBodyWenwangWardrobe.inl`（反向补丁已包含）。
3. 如需彻底移除资产：仅在后续用户确认后处理 `/Game/Chaoge/Cast/MHC_Wenwang_Candidate`、`/Game/Chaoge/Cast/MH_Wenwang_Optimized`、`/Game/Chaoge/WenwangCast`（本 Stage 未创建，也未自动删除任何资产）。
