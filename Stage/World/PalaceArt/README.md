# 朝歌王宫 · 黑色金字塔 / 低洞门 / 狭长隧道外段（PalaceArt 离线成品暂存）

> 项目：`E:\Projects\ThreeBody`（UE 5.9.0-61469031，朝歌 / ThreeBody）  
> 阶段目录：`Stage/World/PalaceArt/`（**唯一新增/修改范围**；未运行或触碰常驻 UE、未打开 GUI、未调用 UE 官方 MCP、未编译、未合并主工程、未 git commit/clean）  
> 目标硬件：RX5600 4GB 显存 / 32GB 内存 · 低开销，贴图统一 2K（青铜 1K），静态网格全部带 LOD/碰撞。  
> 当前状态：几何/PBR/碰撞/FBX/.blend/离线验证均已完成；**四张 1440×900 / 28 spp 最终 Cycles CPU 预览已输出到 `Exports/Previews/`**（详见 `Docs/RENDERS_AND_QA.md`）。`Saved/RecoveryWen/RESTORED.md` 落盘后，确认 `Stage/Characters/AssemblyBudget/ASSEMBLY_ACTIVE.flag` 不存在，并等待无其它 Blender 占用的空档后以 `-t 4` 错峰完成最终重建/出图；始终未触碰恢复中的 UE 或终止其它 Blender 进程。

## 1. 交付物一览

| 类别 | 路径 | 内容 |
|---|---|---|
| 可编辑源场景 | `Blender/Chaoge_PalaceArt.blend` | 含 `01_LOD0_Hero`、`02_LOD1_Mid`、`03_LOD2_Far`、`04_LOD3_Silhouette`、`05_Collision_Hidden`、`90_RenderOnly_HiddenInExport`、`99_SourceScans_Hidden`；贴图相对路径；可继续在 Blender 5.2 编辑 |
| UE 可导入 FBX | `Exports/SM_Palace_BlackPyramid_LOD0..3.fbx` | 黑色阶梯金字塔：基座裙边 + 9 段收分/8 道退台，四角/塔高/中心与 `Generated/ThreeBodyWorldData` 一致 |
| UE 可导入 FBX | `Exports/SM_Palace_GateTunnel_LOD0..2.fbx` | 低洞门（净宽 3.05 m × 净高 1.68 m 矮门）、重砌门房、真实可通行隧道外段（46 m + 端环），氧化青铜承重/拉结件、磨耗门槛/踏步 |
| UE 可导入 FBX | `Exports/SM_Palace_GateFlanks_LOD0..2.fbx` | 门侧/塔脚真实扫描岩体垫坡与碎屑（Poly Haven CC0 实扫，全部下沉埋入地面，不占主通道） |
| 碰撞网格 | `Exports/Collision/SM_Palace_BlackPyramid_Col.fbx`、`SM_Palace_GateTunnel_Col.fbx` | 极简闭体碰撞（塔 228 三角、门/隧道 204 三角）；矮门/隧道净空与铺地连续；复杂碰撞建议 `Use Complex as Simple` |
| PBR 贴图 | `Exports/Textures/`（`Stone/`、`Bronze/`、`Scans/`） | 4 套 2K 石材（Basalt / Tunnel / Aged(Outcrop) / Floor）+ 暗缝芯体 BC + 1K 氧化青铜 6 图 + 6 套 2K 扫描岩 BC/R/AO/N(DX+GL)；清单 `texture_manifest.json` |
| 对齐/放置 | `Exports/placement.json`、`Exports/alignment_check.json` | UE Actor 变换（cm/度）、净空/隧道交接面、灯光/火把建议点、LOD 建议、四角/顶点误差校验（0.000 m） |
| UE 导入与布置 | `Docs/UE_IMPORT_PLAN.md`、`Patches/` | 面向现有 `ThreeBodyWorldDirector` 运行时的离线导入/替换/回滚方案与可复核补丁副本（未应用、未编译） |
| 材质/UV 规格 | `Docs/MATERIALS_UV_SPEC.md` | 贴图来源、烘焙参数、统一世界尺度 UV、材质槽与 UE 节点公式 |
| 对齐依据 | `Docs/ALIGNMENT.md` | 原始生成数据、四角/层高表、局部坐标、洞门/隧道尺寸与净空校验 |
| 渲染与 QA | `Docs/RENDERS_AND_QA.md`、`Build/build_report.json`、`Build/verify_report.json` | 机位/光照、面数/预算、校验结果、已知边界 |
| 候选与来源 | `fab_candidates.md`、`CREDITS.md`、`Source/metadata/` | 4 个指定 Fab 候选的公开页核对（不选许可/不付费/不下载）、素材权属与逐文件哈希 |
| 治理 | `Governance/`、`Docs/ROLLBACK.md`、`Scripts/` | 受保护文件基线哈希、回滚工具与演练（通过） |

## 2. 视觉与技术要点（对应追加美术反馈）

- **暗黑统一体量、无随机亮色补丁**：塔面砌石全部改用 `M_Palace_Basalt`（暗色线性反照率均值约 0.034），退台压顶/收边与基座混用 `M_Palace_Aged`（约 0.031，低对比旧化差异）；远景两面（左亮右暗）+ 角脊 + 底部暖小洞门，对齐 `arrival.png` 的“近黑山体 + 暖洞门”关系。
- **统一真实尺度 UV + 去重复斜纹**：每种材质全局唯一世界铺贴尺度（玄武岩 4.0 m、旧化石 3.4 m、洞内石 3.2 m、铺石 3.4 m、青铜 1.2 m）；每块砌石独立随机 90° UV 旋转 + 随机偏移，完整位图只截取局部，不再每块重复同一条斜向裂纹；法线烘焙降强度（Basalt 0.66 / Aged 0.60 / Tunnel 0.72 / Floor 0.72 / 扫描岩 0.72）保留细节而降低噪点。
- **砌石手工感与旧化**：全部主要砌块带几何崩角/崩边（chips）、不同倒角/斜切/错缝、深浅缝与芯体暗缝；门槛/踏步带几何磨耗、崩边与轻微落面；门房左右新增阶梯扶壁（Wing buttress）、贴门侧扫描垫坡巨石（左 `rock_face_02`、右 `namaqualand_boulder_04`）与 12 块半埋碎屑，填实门房—塔脚—岩坡衔接，不漂浮、不挡通道。
- **承重过梁与氧化青铜**：低洞门过梁为不等长两块高分辨率巨石（含承重裂缝、底缘承压磨耗、缺角），由两端铸造青铜承重垫块/牛腿托座、跨裂缝青铜狗骨拉结、墩身榫形拉结与门柱护角约束；青铜为 1K 全 PBR（铜绿氧化斑、炉烟、拉丝、粗糙度/金属度/法线），不再是纯色亮金浮块。
- **真实可通行**：洞门净空 3.05 m 宽 × 1.68 m 高（第 0–1.34 m 需压低身位）；门内净宽 3.05 m、中心净高 2.35 m、叠涩肩部 2.10/1.36 m；隧道连续 46.3 m，远端 X=46.0 m 留 3.05×2.35 m 开口供后续大殿接续；离线净空扫描 0 违规。

## 3. 关键数字

| 项 | 数值 |
|---|---|
| 金字塔基座四角（官方，运行时 x/z，m） | (661.5,-151.9) / (619.9,-222.5) / (690.5,-264.1) / (732.1,-193.5) |
| 中心 / 地面 / 顶高 | (676,-208) / 37.6 m / **141.6 m（局部 104.0 m）** |
| 洞门中心 / 外法线 / 入内方向 | (661.5,-151.9) / (-0.25, 0.9683) / (0.25024,-0.96818) |
| 局部原点（UE 世界 cm） | `(66150, -15190, 3760)`；所有资产共用 |
| 放置 Yaw（UE，度） | `-75.5081°`（局部 +X → 入内方向；局部 +Y → 横向 (0.9683, 0.25)） |
| LOD 三角数（Pyramid / GateTunnel / Flanks） | LOD0 135,794 / 50,844 / 111,353（合计 **297,991**）；LOD1 36,718 / 12,316 / 41,791（90,825）；LOD2 17,974 / 336 / 8,443（26,753）；LOD3 塔 2,026 |
| 贴图 | 石材 2K×4 套（BC/R/AO/N_DX/选配 N_GL/H），青铜 1K×6，扫描岩 2K×6 套（BC/R/AO/N_DX+N_GL） |
| 贴图显存粗算（UE 压缩后，仅运行时 BC/N/R/AO/M） | 约 128 MB；若未压缩约 0.64 GB；不加载 N_GL / H 时更省 |
| 碰撞 | 门/隧道 17 盒 204 三角；塔体阶梯布尔留洞 228 三角 |

## 4. 事实边界（必须知悉）

1. 本任务**没有启动、关闭、重启或触碰任何 UE 进程/窗口/官方 MCP**；所有校验为离线 Python + Blender 5.2.2 LTS 后台 CPU（`-t 4`）。素材/贴图/几何/预览为离线成品，**未做实机导入、未在 PIE 验收**；`Docs/UE_IMPORT_PLAN.md` 与 `Patches/` 供用户调度复核后执行。
2. Blender 预览为 Cycles CPU 离线渲染；`90_RenderOnly_HiddenInExport` 集合（地面、远景地形、隧道尽头遮挡黑板、相机、灯光）与 `Exports/Previews/Sky_Night_Equirect.png` 仅服务预览，**不在任何 FBX 中**。
3. 调度追加保护：恢复标记落盘前未发起新 Blender/重内存任务；`Saved/RecoveryWen/RESTORED.md` 落盘、`ASSEMBLY_ACTIVE.flag` 不存在后，检查到其它会话 Blender 仍在运行，均未并行抢跑/未终止；等待空档后以 `-t 4` 错峰完成最终重建、低采样检查与 4 张最终渲染。`Build/preview_tests*` 为调光迭代，最终交付预览在 `Exports/Previews/`。
4. 未修改 `Source/`、`Config/`、`Content/`、`Tools/OpenEditor.ps1`、`ThreeBody.uproject` 或任何既有脚本；受保护 15 个文件哈希复核全部未变（见 `Build/verify_report.json`）。唯一路径事故：早期预览脚本把相对 `--out` 解析到了 `C:\Stage\...`（仅 2 张自生测试 PNG），已立即移回本目录并删除 `C:\Stage`，随后脚本改为只允许写入 `Stage/World/PalaceArt` 内绝对路径。
