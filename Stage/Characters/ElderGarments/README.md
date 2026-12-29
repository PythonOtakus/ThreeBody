# Stage/Characters/ElderGarments · 周文王高阶独立衣装（破毛兽皮外披 + 旧麻袍 + 粗绳结 + 侧腰宽短青铜剑）

> **严格离线暂存阶段**：唯一写入范围 `Stage/Characters/ElderGarments/`。**未**运行 UE/编辑器/MCP/桌面、**未**启动或关闭任何进程、**未**修改 `Source/Content/Config/Tools/OpenEditor.ps1/ThreeBody.uproject`、其它 Stage、引擎或 `E:\Projects\ASSETMCP`、**未** `git commit/clean`、**未**下载付费或来源不明素材。
> 资产基于已拥有 Fab `Chinese Ancient Guard`（`/Game/Guard`）布袍/裙片/裤/靴/腰带网格与项目已有 `Bo_BronzeSword.glb` 重制，PBR 来自 CC0（Poly Haven / ambientCG，经 `E:\Projects\ASSETMCP` 与本地 Stage 只读复制）；使用官方 `m_tal_nrw.dna`（342 骨）作离线代理体型/骨架。真实 Walter 组装体因宿主 OOM 未落盘（`Saved/WenwangMHC/result.json`），合入前需按 `Docs/MERGE_RUNBOOK.md` 核对/必要时重绑。

![正面预览](Previews/01_front.png)

## 1. 交付摘要

| 项 | 路径 | 状态 |
|---|---|---|
| 可编辑源场景 | `Assets/Blend/ElderGarments_Wenwang.blend`（11.37 MB） | 50 个可编辑分件 + 342 骨代理骨架 + 深色人台代理 + 6 套 PBR 材质 + 预览灯相机 + 隐藏 `PROP_SWORD_BARE` 裸剑 |
| 正式 SkeletalMesh 导入源 | `Assets/Export/SK_Wenwang_ElderGarments.fbx`（6.77 MB） | 合并 84,109 顶点 / 108,125 多边形（138,488 三角）+ 342 骨 + 6 材质槽（Hemp/Leather/Rope/Bronze/FurPelt/Wood）+ 顶点色 |
| 独立手提裸剑（可选道具） | `Assets/Export/SK_Wenwang_BronzeSword_Bare.fbx`（112 KB）/ `.glb`（20.9 MB，含贴图） | 同一青铜短剑重制网格，本地未变换姿态；供后续手持/掉落使用，不随衣装合并 |
| 独立 PBR 贴图 | `Assets/Textures/T_WenwangElder_*` | 6 组：Hemp/Fur/Leather 2K，Rope/Bronze/Wood 1K（BC/N/N_GL/ORM） |
| 预览 | `Previews/01_front.png`、`02_three_quarter.png`、`03_side.png`、`04_back.png`、`05_shoulder_closeup.png`、`06_waist_knot_sword_closeup.png`、`07_hem_boots_closeup.png`、`08_fur_back_closeup.png`、`09_box_mount_channel.png`、`00_contact_sheet.jpg`、`Previews/Motion/00_motion_contact_sheet.jpg` | Cycles CPU 真实渲染（代理体为深色人台，不是成品 Walter 头/皮肤） |
| 连续动作验证 | `Reports/motion_validation.json` | 144 帧 @24fps 连续关键帧，36 帧采样：权重审计 0 异常（84,109 顶点，最大 4 骨）；774,402 抽样中代理体内超 4 mm 仅 300（0.0387%），最大深度 −1.3 cm，`ok=true` |
| 最小接入补丁副本 | `Patches/01_ThreeBodyWenwang.elder_garments.patch` + `Overlay/Source/ThreeBody/ThreeBodyWenwangElderGarments.inl` | 非反射 LeaderPose；需先应用 Stage/Characters/WenwangCast 补丁 01；沙盒回放/回退通过 |
| UE 导入/只读导出脚本 | `Tools/ue/import_elder_garments_ue.py`、`Tools/ue/readonly_export_wenwang_body.py` | 已准备，**未执行** |
| 清单/来源/报告 | `Docs/ASSET_MANIFEST.json`、`Docs/ASSET_SOURCES.md`、`Reports/*.json` | 全部产物哈希与验证结果 |

## 2. 造型与材质要点（明显区别于 Bo）

- **轮廓**：两肩到腰侧的破毛兽皮大披（从 Guard 后裙片真实褶皱/破洞几何改形，分左右两片，中央留出约 0.32 m 背箱安装通道），不是 Bo 的灰紫单肩斗篷改色；外袍为土赭褐粗麻 + 灰麻内领/内胸衬 + 层叠旧裙片（加长、外扩、真实 V 形撕裂与抽丝毛边）。
- **近景层次**：交领外袍褶皱、内领滚边、领口/下摆粗线锁边、前臂长袖延展 + 双层脏布裹腕 + 旧皮腕箍、粗麻腰封 + 双圈粗绳 + 左前粗结/垂绳毛边 + 旧皮腰带与素青铜带扣、裤/靴/小腿双层裹布与皮扎带。
- **破毛兽皮**：2K 定向毛流 PBR + 约千余根几何毛簇（表面/下摆/边缘/领口，根深梢浅、顺毛流 UV、顶点色尘污），保留原裙片的破洞与褴褛边。
- **青铜短剑**：以项目已有 Bo 短剑网格拆分刃/格/握柄/首，加宽刃身、重展 UV、重做旧青铜（铜绿+磨亮）/木柄/皮缠，左侧腰后斜挂（约 52 cm、宽刃短身），双皮环挂带固定；另在 `.blend` 的 `PROP_SWORD_BARE` 集合保留裸剑手提版（不随衣装导出）。
- **背箱安装位**：背部中央不铺兽皮主体，仅旧袍背片；双旧皮肩带（±0.10–0.12 m）+ 上下两对青铜 D 环（共 4 个）+ 旧皮腰带，留给木箱任务对接（`Previews/09_box_mount_channel.png`）。

## 3. 素材来源与权属（详见 `Docs/ASSET_SOURCES.md`）

- CC0 PBR：Poly Haven `hessian_230`、`rough_linen`、`brown_leather`、`curly_teddy_natural`、`green_metal_rust`；ambientCG `Fabric028`、`Wood051`、`Rope001`（均来自本地 `E:\Projects\ASSETMCP` 或项目 Stage 已登记副本，逐文件 SHA-256 在 `SourceAssets/SOURCES.json`）。
- 基础网格：已拥有 Fab `Chinese Ancient Guard`（`Content/Guard/.../SK_Guard.uasset`，个人许可项目内使用）；`Stage/Characters/Wardrobe/Assets/Export/Bo_BronzeSword.glb`（项目内部资产）；官方 MetaHuman DNA `m_tal_nrw.dna`（离线代理，不对外分发）。
- 未使用 Fab 付费/新条款/来源不明/AI 生成素材；未上传任何项目原文、隐私或截图。

## 4. 常用命令

```powershell
# 纯静态检查（不启动 Blender/UE）
python -B Stage\Characters\ElderGarments\Tools\verify_offline.py
# 沙盒补丁回放/回退演练（只写 Stage/Characters/ElderGarments/Sandbox）
python -B Stage\Characters\ElderGarments\Tools\drill_patch_rollback.py
# 安装器干跑（默认不写 Source；当前无 WenwangCast 运行时，按预期返回 3）
python -B Stage\Characters\ElderGarments\Tools\install_elder_garments.py
# 重新生成贴图（CPU 单线程 numpy，约 1 分钟）
python -B Stage\Characters\ElderGarments\Tools\make_textures.py
# 重新构建资产（仅在恢复门禁 RESTORED.md 落盘且无其它 Blender 忙时，低并发 4 线程）
& 'E:\Blender\blender.exe' -b --factory-startup -t 4 --python Stage\Characters\ElderGarments\Tools\build_elder_garments.py
# 预览 + 连续动作验证（同上，低峰运行）
& 'E:\Blender\blender.exe' -b --factory-startup -t 4 --python Stage\Characters\ElderGarments\Tools\validate_and_preview.py
# 生成最终清单/来源文档
python -B Stage\Characters\ElderGarments\Tools\make_manifest.py
```

## 5. 合入、回退与已知边界

见 `Docs/INTEGRATION.md`、`Docs/MERGE_RUNBOOK.md`、`Docs/OPTIMIZATION_AND_COMPAT.md`。核心边界：真实 Walter 组装体尚未落盘，离线代理为 `m_tal_nrw`；本阶段不宣称实机通过，LeaderPose 接入层失败仅 SKIP 并保留旧 Wardrobe；回退以字节备份恢复，不依赖 git 反向补丁。
