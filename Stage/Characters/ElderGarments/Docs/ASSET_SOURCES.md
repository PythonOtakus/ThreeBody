# ElderGarments 素材来源、权属与实际用途

> 所有源文件均从本机只读复制到 `Stage/Characters/ElderGarments/SourceAssets/`，未上传项目原文/隐私/截图/小说，未下载付费或来源不明素材。

## 1. 源素材清单

| 素材 | 类别 | 权属/许可 | 来源页 | 文件数 | 实际用途 |
|---|---|---|---|---:|---|
| ambientCG Fabric028 | PBR fabric | CC0 1.0 | https://ambientcg.com/a/Fabric028 | 5 | 旧麻布/粗织 PBR：Hemp 法线/粗糙度/高度混入（长袍、袍摆、裹布、内领共用材质） |
| ambientCG Wood051 | PBR wood | CC0 1.0 | https://ambientcg.com/a/Wood051 | 5 | 旧木柄 PBR：Bo 短剑握柄重制材质（Wood） |
| Poly Haven hessian_230 | PBR fabric | CC0 1.0 | https://polyhaven.com/a/hessian_230 | 4 | 粗麻平纹 PBR：Hemp 主织纹/法线/ARM（旧袍、裙片、裹缠、内领） |
| Poly Haven rough_linen | PBR fabric | CC0 1.0 | https://polyhaven.com/a/rough_linen | 4 | 粗亚麻 PBR：Hemp 法线细节补充（内领/补缝） |
| Poly Haven brown_leather | PBR leather | CC0 1.0 | https://polyhaven.com/a/brown_leather | 4 | 旧皮革 PBR：靴、皮带、背箱肩带、护腕、剑挂带（Leather） |
| Poly Haven curly_teddy_natural | PBR fur/wool | CC0 1.0 | https://polyhaven.com/a/curly_teddy_natural | 4 | 卷毛/兽皮底 PBR：Fur 基础起伏与法线，叠加定向毛流为破毛兽皮外披 |
| Poly Haven green_metal_rust | PBR patinated metal | CC0 1.0 | https://polyhaven.com/a/green_metal_rust | 4 | 铜绿/锈蚀金属 PBR：旧青铜短剑、带扣、背箱挂环（Bronze） |
| ambientCG Rope001 | PBR rope | CC0 1.0 | https://ambientcg.com/a/Rope001 | 5 | 粗麻绳 PBR：腰间双圈绳带、左前粗结、垂绳与毛边（Rope） |
| Chinese Ancient Guard (owned Fab asset) | base clothing meshes + skeleton reference | Project-owned Fab personal licence asset in /Game/Guard; used internally as base, not redistributed standalone | https://www.fab.com/listings/5afb5897-282e-4e4f-97fc-bba3f14c2392 | 2 | 已入库 Fab 古风守卫 SK_Guard：离线提取 LOD0 布袍上身、袖口、裙片、裤、靴、腰带作基础网格；剔除手/甲胄/原兵器；经 RBF 体型重定向、撕裂/加长/加褶/重做材质，未直接使用其原贴图/原色 |
| Stage/Characters/Wardrobe Bo_BronzeSword.glb (owned project asset) | base short bronze sword mesh (heavily reworked/re-materialed) | Owned project asset (Stage/Characters/Wardrobe); no external download | local:Stage/Characters/Wardrobe/Assets/Export/Bo_BronzeSword.glb | 1 | 项目已有青铜短剑网格作基础：拆分刃/格/握柄/首，加宽刃、重展 UV、重做青铜/木/皮材质并重新挂左侧腰后 |
| Epic official MetaHuman DNA m_tal_nrw (proxy) | official 342-bone male MetaHuman skeleton + body proxy | Engine-installed Epic content; used internally for offline proxy/preview | local:Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Body/FixedCompatibility/m_tal_nrw.dna | 1 | 官方 342 骨男性 MetaHuman 骨架 + 体表代理：离线贴合、蒙皮权重传递、连续动作验证与预览用；最终 Walter 组装体落盘后应只读导出并重绑（工具已备） |

## 2. 输出素材（由上述源素材加工，不单独再分发源文件）

| 输出 | 来源 | 权属/说明 | 路径 | 用途 |
|---|---|---|---|---|
| T_WenwangElder_{Hemp,Fur,Leather,Rope,Bronze,Wood}_{BC,N,N_GL,ORM}.png | 上表 CC0 PBR 经本地混合、调色、定向毛流/铜绿/污渍处理 | 本地派生，CC0 源 + 原创加工 | `Assets/Textures/` | 2K（袍/毛皮/皮）与 1K（绳/青铜/木）可平铺 PBR；BC sRGB、N 为 UE DirectX、N_GL 为 Blender、ORM=R AO/G Rough/B Metal |
| ElderGarments_Wenwang.blend | Guard 基础网格 + CC0 PBR + 本地 Blender 建模 | 项目内部资产；含可编辑分件、材质、342 骨骨架、代理体、预览灯光相机 | `Assets/Blend/` | 可编辑源场景 |
| SK_Wenwang_ElderGarments.fbx | 上列分件合并蒙皮 | 项目内部资产；不单独对外分发 Guard/Bo 源件 | `Assets/Export/` | 正式 UE SkeletalMesh 导入源（LeaderPose） |
| SK_Wenwang_BronzeSword_Bare.fbx / .glb | Bo_BronzeSword ??????????? | ?????? | `Assets/Export/` | ????/??/???????????? FBX ?? |
| Patches/01_ThreeBodyWenwang.elder_garments.patch + Overlay/ | 本任务原创 C++ 接入层 | 项目内部代码 | `Patches/`, `Overlay/` | 最小非反射 LeaderPose 接入（需先应用 Stage/Characters/WenwangCast 补丁 01） |
