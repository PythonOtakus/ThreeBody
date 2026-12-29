# 分件素材映射、依赖与实际用途

> 本表对应 `Assets/Blend/ElderGarments_Wenwang.blend` 中 `GARMENT` 集合的分件与 `Assets/Export/SK_Wenwang_ElderGarments.fbx` 合并后的 6 个材质 Section；实际顶点/三角统计以 `Reports/build_report.json` 为准。

| 分件/组（Blender 对象名） | 来源素材与具体文件 | 权属/许可 | 依赖 | 实际用途与加工 |
|---|---|---|---|---|
| `EG_Robe_Upper` | `Content/Guard/Characters/Guard/SK_Guard.uasset` LOD0 第 3 段（MI_Guard_Skirt：交领上身+短宽袖） | 已拥有 Fab 个人许可（项目内使用，不单独再分发） | `SK_Guard_LOD0.npz`（`Tools/extract_guard.py` 离线提取）；`m_tal_nrw` 代理骨架 RBF 贴合；Hemp 2K PBR | 旧袍上身：保留真实交领/衣褶/短袖轮廓；剔除原手部 6 个连通块；改土赭褐旧麻色（顶点色染色+尘污）；领口/袖口加粗线锁边 |
| `EG_Sleeve_L_Ext` / `EG_Sleeve_R_Ext` | 从 `EG_Robe_Upper` 肘部袖口边界环（各 70 顶点真实开口）挤出 7 圈 | 派生自 Guard 基础网格（项目内部） | 同 Hemp；`EG_ArmWrap_*` | 将原短袖延展为至腕部的宽旧袖，带袖褶与参差破边，覆盖前臂避免露肉 |
| `EG_ArmWrap_R_0/1`、`EG_ArmWrap_L_0/1`、`EG_WristCuff_R/L` | Blender 建模：绕前臂螺旋布条 ×2 + 旧皮腕箍 ×1/侧 | 原创（项目内部） | Hemp/Leather 2K PBR；最近体表权重传递 | 前臂双层脏布裹缠 + 旧皮腕箍，遮袖口与手腕接缝，近景层次 |
| `EG_Robe_BackFill` | 官方 `m_tal_nrw.dna` 体表背侧三角片（仅作布料覆盖底） | Epic 官方内容（项目内部离线代理） | Hemp 2K；`body_proxy_m_tal_nrw.npz` | 补齐 Guard 上衣背部大 V 开口，避免露 T 恤/皮肤；中央背箱通道的平滑旧袍底层 |
| `EG_InnerChest` | 官方 `m_tal_nrw.dna` 前胸 V 区三角片 | 同上 | Hemp 2K（浅灰麻顶点色） | 领口交领内层中衣/遮胸，增加内领层次，避免领口漏肤 |
| `EG_InnerCollar` | Blender 建模：绕颈立领布带（闭合 8 边截面） | 原创 | Hemp 2K（浅灰麻） | 颈根内领滚边，遮住外袍领口与代理颈/真实颈部接缝 |
| `EG_Skirt_Outer` | `SK_Guard.uasset` LOD0 第 0 段（MI_Guard_Clo：前中长片+后开衩破洞长裙） | 已拥有 Fab 个人许可 | Hemp 2K；`fn_skirt` 权重（pelvis/spine_01/thigh/calf 渐变 + 体表 30%） | 外层旧袍下摆：保留后片真实破洞；RBF 贴合后加长、外扩、加下摆褶皱/参差；切 3 处 V 形真实撕裂口；下摆泥污顶点色 |
| `EG_Skirt_SidePanels` | `SK_Guard.uasset` LOD0 第 1 段（MI_Guard_Misc：两侧长裙片+前中片） | 同上 | Hemp 2K；`fn_skirt` | 第二层旧袍裙片：略浅土褐、加长/外扩/切 2 处撕裂，形成不对称多层下摆，遮腿防漏 |
| `EG_Trousers` | `SK_Guard.uasset` LOD0 第 2 段（MI_Guard_Pants）中非靴连通块 | 同上 | Hemp 2K（深灰褐裤） | 旧麻裤/内衬，完整覆盖大腿至靴口，与外袍裙片叠层 |
| `EG_Boots` | `SK_Guard.uasset` LOD0 第 2 段中靴连通块 | 同上 | Leather 2K | 旧皮短靴：RBF 后按代理脚包围盒逐侧外扩/前伸以完全包住脚趾，靴底泥污；避免脚趾穿出 |
| `EG_LegWrap_L/R_0/1`、`EG_LegTie_L/R_0/1` | Blender 建模：小腿螺旋裹布 ×2 + 皮扎带 ×2/侧 | 原创 | Hemp/Leather；体表权重传递 | 膝下至踝双层旧布裹腿 + 旧皮扎带，遮裤/靴接缝，强化荒野学者层次 |
| `EG_Sash` | `SK_Guard.uasset` LOD0 第 5 段（M_Transparent：腰带/腰封/垂带，剔除悬浮环与高领带） | 已拥有 Fab 个人许可 | Hemp 2K（深赭褐腰封顶点色） | 宽布腰封/束腰，压住上衣与裙片交界；腰封权重混合体表与腰带骨 |
| `EG_RopeBelt` | Blender 建模：腰围双圈粗麻绳 + 左前粗结（1.25 圈环+束圈）+ 两条垂绳 + 毛边纤维 | 原创 | Rope001 1K PBR（`T_WenwangElder_Rope_*`）；`fn_belt` 权重 | 粗麻绳腰带与左前粗结，是“荒野学者”近景焦点，区别 Bo 的皮腰封+金属扣 |
| `EG_LeatherBelt`、`EG_BeltBuckle_Bronze` | Blender 建模：旧皮腰带（闭合扁截面）+ 素面圆角矩形青铜带扣/扣针 | 原创 | Leather 2K / Bronze 1K；`fn_belt` | 束腰与背箱下固定，低饱和做旧、不夸张甲胄 |
| `EG_BoxStrap_L/R`、`EG_BoxTab_*`、`EG_BoxMountRings_Bronze` | Blender 建模：双肩旧皮背带（沿躯干/兽皮表面 Catmull-Rom 路径）+ 4 个皮革固定耳 + 4 个青铜 D 环 | 原创 | Leather/Bronze；体表权重传递 | 木箱安装位：肩背负重带与上下两对挂环（±0.10–0.12 m，z≈1.34/1.13 m）；中央 |x|<0.16 m 不铺兽皮主体，留半人高五层木箱安装通道 |
| `EG_Fur_Mantle_L/R` | `SK_Guard.uasset` LOD0 第 0 段中两块最大后裙片（各约 945 顶点/1768 三角，带真实破洞与褶皱） | 已拥有 Fab 个人许可（改形为兽皮） | Fur 2K PBR；`fn_fur` 权重（spine_03/04/05 + clavicle/upperarm 渐变） | 破毛兽皮外披主体：原裙片翻转映射为肩→腰侧披挂，左右各外移留 0.32 m 背箱通道；法线鼓包加厚毛皮体量，保留破洞/褴褛边 |
| `EG_Fur_Collar` | Blender 建模：绕颈/肩根 12 边闭合厚毛领管（起伏半径） | 原创 | Fur 2K；`fn_collar` | 肩颈厚毛领，连接左右披肩并遮外袍/兽皮交界 |
| `EG_Fur_Tufts_L/R`、`EG_Fur_Tufts_Collar` | Blender 建模：约 1000+ 根几何毛簇（表面 + 边界毛束，4 段渐细片） | 原创 | Fur 2K；最近父件权重（随披肩/毛领变形） | 破毛兽皮近景/轮廓毛簇：顺毛流 UV、根深梢浅+尘白顶点色，补足兽皮蓬乱剪影 |
| `EG_Trim_Cords` | Blender 建模：领口/袖口/下摆锁边粗线管 + 前片 7 道手缝补线 | 原创 | Hemp 2K（浅麻线顶点色）；最近父件权重 | 锁边/手缝线，增加近景手工感与层次；不替代真实缝线贴图但为可见几何 |
| `EG_RagTendrils`、`EG_Rag_Cuff_L/R` | Blender 建模：裙摆/撕裂边/袖口抽丝布条 | 原创 | Hemp 2K；最近父件权重 | 褴褛破边与抽丝，强化“破旧长袍”剪影，区别于整齐裁片 |
| `EG_Sword_Bronze`、`EG_Sword_Grip`、`EG_Sword_Wrap`、`EG_Sword_Hangers` | `Stage/Characters/Wardrobe/Assets/Export/Bo_BronzeSword.glb`（原 1404 顶点/2648 三角：刃 418、格 344、柄 194、首 181+小件） | 项目内部资产（Stage/Characters/Wardrobe 既有导出，项目内使用） | Bronze 1K / Wood 1K / Leather 2K；`fn_sword` 权重（pelvis 0.65 + spine_01 0.35） | 重制短宽青铜剑：刃加宽 1.18×/厚 1.15×，重展 UV，铜绿/磨亮青铜 PBR；木柄 + 6.5 圈皮缠；左侧腰后斜挂（约 52 cm，宽 7.5 cm 级），双皮环+吊带挂腰带；不夸张甲胄/不发光 |
| `PROP_Wenwang_BronzeSword_Bare_*`（`PROP_SWORD_BARE` 集合） | 同上裸剑重制（未变换的本地剑形） | 同上 | 仅存于 .blend 隐藏集合；已另行导出为 `Assets/Export/SK_Wenwang_BronzeSword_Bare.fbx/.glb`（`Tools/export_bare_sword.py`，`Reports/bare_sword_export.json`） | 预留手提/掉落/替换用的独立裸剑；不随衣装 FBX 合并 |
| `PREVIEW_Wenwang_ProxyBody_m_tal_nrw`（`PREVIEW_BODY` 集合） | `m_tal_nrw.dna` 官方男性正常体重高个基础体 | Epic 官方内容（引擎内只读） | 342 骨代理骨架；不导出、不进入运行时 | 仅离线贴合/蒙皮权重传递/连续动作验证/预览人台；**不是**成品 Walter，不含真实脸/发须/2K 皮肤贴图 |
| `Wenwang_MetaHuman_Rig`（`RIG` 集合） | 由 `m_tal_nrw.dna` 342 骨 neutral rest 生成的 Blender 骨架 | 派生自 Epic 官方 DNA | FBX 导出骨架 | 衣装蒙皮与 FBX SkeletalMesh 骨架（同名同层级 MetaHuman 342 骨）；最终 Walter 落盘后核对/必要时重绑 |

## 依赖关系图

```
SK_Guard.uasset ──extract_guard.py──► Work/guard_extract/SK_Guard_LOD0.npz + skeleton.json
m_tal_nrw.dna ──extract_body_proxy.py──► Work/body_proxy/body_proxy_m_tal_nrw.npz (342 骨 + 体表 + 权重)
CC0 PBR (SourceAssets/PBR) ──make_textures.py──► Assets/Textures/T_WenwangElder_* (6 套)
Bo_BronzeSword.glb ─┐
Guard 基础网格 ─────┼─ build_elder_garments.py ─► Assets/Blend/ElderGarments_Wenwang.blend + Assets/Export/SK_Wenwang_ElderGarments.fbx + Reports/build_report.json
体表/骨架/贴图 ─────┘
.blend ─ validate_and_preview.py ─► Previews/*.png + Previews/Motion/* + Reports/motion_validation.json
```
