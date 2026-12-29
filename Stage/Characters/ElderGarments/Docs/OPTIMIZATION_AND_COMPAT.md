# 低开销、兼容性与优化方案（ElderGarments）

## 1. 资产预算与 4 GB 显存 / 32 GB 内存适配

| 项目 | 设计/实测目标 | 说明 |
|---|---|---|
| 运行时组件 | 1 个 `USkeletalMeshComponent`（`WenwangElderGarments`） | LeaderPose 跟随真实 Wenwang Body；无独立动画 Tick、无 ProceduralMesh、无物理/碰撞/Overlap/导航影响 |
| 材质槽 | 6 个：Hemp / FurPelt / Leather / Rope / Bronze / Wood | 布袍、内衬、裙片、裹布共用 Hemp 靠顶点色分色；单网格 6 Section，避免每件衣服一个材质 |
| 贴图 | Hemp/Fur/Leather 各 2K×3；Rope/Bronze/Wood 各 1K×3 | 最大未压缩显存约 180 MB（3×3×16 MB + 3×3×4 MB）；支持 BC7/BC5 压缩后更低；`never_stream=True` 避免近景跳 mip 卡顿 |
| 网格 | 目标 8–16 万三角、约 7–10 万顶点（以 `Reports/build_report.json` 实测为准） | 高模只用于主角级近景；群演/远景可在编辑器生成 LOD1 或降低实例可见性 |
| CPU | 离线制作 4 线程；运行时仅 GPU 蒙皮 | 本阶段不运行任何 UE/独立游戏；Blender 仅 `--factory-startup` CPU 低并发 |
| 内存 | 离线单次仅加载一套 2K 贴图与单个 .blend；不批量加载资产 | 制作流程避开宿主 OOM 恢复窗口；大贴图逐材质生成、及时 `gc.collect()` |

## 2. 材质与贴图策略

- **可平铺 PBR + 顶点色染色**：Hemp 采用偏浅的中性旧麻底图（2K），外袍/内领/裹布/线绳通过线性顶点色乘子与下摆泥污梯度区分，避免像 Bo 那样把多个小图块拼进 4×2 图集造成“程序式拼布/改色”观感；2K 平铺保证近景织纹清晰。
- **法线双版本**：`_N_GL.png` 供 Blender 预览；`_N.png` 为 DirectX 绿向下版本供 UE（`flip_green_channel=false`）。两者由同一 GL 法线生成，避免导入翻转。
- **ORM**：R=AO、G=Roughness、B=Metallic；UE 材质用 AO 以 `0.72 + 0.28*AO` 乘入 BaseColor，保持与 Blender 预览一致。
- **毛皮**：底图来自 CC0 卷毛/兽皮 PBR 的定向毛流重制（2K），叠加真实几何毛簇（沿披肩/下摆/领口生长、根深梢浅顶点色、顺毛流 UV）；避免只靠贴图或纯代码低模。毛簇并入同一 FurPelt 材质，不增加材质槽。
- **做旧**：下摆/袖口/靴底顶点色泥污 + 撕裂缺口 + 抽丝布条 + 绳结毛边 + 旧皮磨损/铜绿，全部为几何/材质层实际细节，非仅改颜色。

## 3. 兼容性矩阵

| 场景 | 预期行为 |
|---|---|
| 当前 `Source/`（无 `ThreeBodyWenwang.inl`） | 本任务不安装任何 Source 文件；`install_elder_garments.py` 默认 dry-run 返回 3 并提示先应用 `Stage/Characters/WenwangCast/Patches/01_real_wenwang_runtime.patch` |
| 已应用 WenwangCast 补丁 01 的 Source | 本补丁可干净应用（沙盒实测，见 `Reports/patch_rollback_drill.json`）；仅新增 1 inl + 4 处最小挂接；回退字节精确 |
| 真实 Walter 组装体尚未落盘（当前） | 衣装资产可离线导入到 `/Game/Chaoge/WenwangCast/ElderGarments/`；运行时 `AttachToWenwang` 若被调用会 SKIP，不影响现有 Wardrobe/角色回退 |
| 真实 Walter 组装体落盘后 | 先运行 `readonly_export_wenwang_body.py` 核对骨架/体型；若与 `m_tal_nrw` 代理差异显著，按 `Docs/MERGE_RUNBOOK.md` 重绑/重导后再启用；若一致可直接由 C++ 接入层 LeaderPose 挂载 |
| Bo / Guard / 其它 Stage | 不修改、不共享运行时状态；只读引用 `SK_Guard` 离线提取网格与 `Bo_BronzeSword.glb` 重制剑；不触碰 Bo 资产、`/Game/Guard` 或 `Stage/Characters/WenwangCast` 文件 |
| 回退 | `--restore-backup` 恢复原始字节并删除新增 inl；资产侧仅移除本任务独占的 `/Game/Chaoge/WenwangCast/ElderGarments/` |

## 4. 兼容风险与缓解

1. **代理骨架 vs 实际 Walter 骨架**：LeaderPose 对 rest pose 差异敏感；当前使用官方 `m_tal_nrw` 代理（与 CAST 1.78–1.82 m 瘦实体型一致），未拿到实际 Walter Body。缓解：接入层对骨架核心骨 25/25 检查 + 失败仅 SKIP；恢复后先只读导出真实 Body，必要时重绑/重导；禁止在未核对前宣称实机通过。
2. **手部/颈部露肤**：长袖延伸到腕部 + 前臂/腕部裹缠，内领 + 内胸衬片覆盖领口，裤/靴覆盖全腿脚；手部由 MetaHuman 真实手部显示（非 T 恤/躯干露肤）。实机需检查袖口与手背交叠。
3. **木箱安装位**：披肩在背部中央保留约 0.32 m 宽通道（|x|<0.16 m 不铺兽皮主体），背箱肩带与 4 个青铜 D 环位于 ±0.10–0.12 m；需与木箱任务最终箱体尺寸（宽 0.28–0.34 m）联调，必要时只调肩带位置常量。
4. **布料仿真**：未启用 ChaosCloth/物理，纯 4 骨 LBS；大步幅/抬臂时裙片可能仍有少量穿插，已在离线连续动作里量化并可用 `WardrobeShellOffsetCm`/权重微调；不伪称布料物理解算。
5. **FBX 顶点色/材质槽**：Blender FBX 顶点色导出需在导入 UE 后确认顶点色进入材质；`import_elder_garments_ue.py` 已在节点中接入 `VertexColor * BaseColor * AO`。若个别版本 FBX 顶点色丢失，材质退化为仅贴图底色（仍可读，不露 T 恤），并记录到导入报告后修复。
