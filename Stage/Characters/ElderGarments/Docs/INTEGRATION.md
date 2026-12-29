# ElderGarments 接入与回退说明（面向最终合入）

> 本文件描述的是**离线准备好的接入副本**，本任务未执行任何 UE 操作、未安装到 `Source/`、未导入资产、未保存任何 `.uasset`。

## 1. 交付的接入组成

| 项 | 路径 | 说明 |
|---|---|---|
| 正式 SkeletalMesh 导入源 | `Assets/Export/SK_Wenwang_ElderGarments.fbx` | 342 骨 MetaHuman 骨架 + 6 材质槽 + 顶点色；静态/绑定校验见 `Reports/` |
| 可编辑源场景 | `Assets/Blend/ElderGarments_Wenwang.blend` | 分件网格、骨架、代理体、PBR 材质、预览灯相机；不打包进运行时 |
| PBR 贴图 | `Assets/Textures/T_WenwangElder_*` | 6 组（Hemp/Fur/Leather 2K；Rope/Bronze/Wood 1K），BC sRGB、N=UE DX、N_GL=Blender、ORM=R AO/G Rough/B Metal |
| UE 导入脚本 | `Tools/ue/import_elder_garments_ue.py` | 在编辑器 Python 中运行；仅写 `/Game/Chaoge/WenwangCast/ElderGarments/` |
| 只读实机导出脚本 | `Tools/ue/readonly_export_wenwang_body.py` | 仅当真实 Walter 组装体落盘后使用；不保存/不修改 `.uasset`，仅导出 Body FBX 到 `Work/actual_walter/` |
| 最小 C++ 接入层 | `Overlay/Source/ThreeBody/ThreeBodyWenwangElderGarments.inl` | 普通命名空间 + 弱引用表，无反射/UHT/持久布局改动；`USkeletalMeshComponent` + `SetLeaderPoseComponent(Body, true, true)` |
| 最小补丁 | `Patches/01_ThreeBodyWenwang.elder_garments.patch` | 相对 `Stage/Characters/WenwangCast/Overlay/Source/ThreeBody/ThreeBodyWenwang.inl` 基线：1 处 include、1 处 attach（失败仅 SKIP 保留旧 Wardrobe）、2 处 Detach |
| 安装/回退器 | `Tools/install_elder_garments.py` | 默认 dry-run；`--apply` 先备份并写入；`--restore-backup` 按备份字节恢复；前置 `ThreeBodyWenwang.inl` 缺失时退出码 3 拒绝 |

## 2. 前置与合入顺序

1. **先由调度会话合入 WenwangCast 运行时**：当前 `Source/ThreeBody/ThreeBodyWenwang.inl` 尚不存在；`Stage/Characters/WenwangCast/Patches/01_real_wenwang_runtime.patch` 已在沙盒中验证可干净应用到当前 `Source/ThreeBody/ThreeBodyWorldDirector.cpp`。真实 Walter 组装体（`MH_Wenwang_Optimized`）落盘并恢复 `ThreeBodyWenwang.inl` 之前，本衣装不会在游戏中生效。
2. **编辑器空闲且非 PIE 时**，通过官方 MCP 执行 `Tools/ue/import_elder_garments_ue.py`，导入到 `/Game/Chaoge/WenwangCast/ElderGarments/`。若官方环境对 `MaterialEditingLibrary` 的节点/枚举名有差异，以 `Reports/ue_import_report.json` 的 `traceback` 最小修正脚本；不要修改引擎或已有材质。
3. **安装 C++ 接入**：`python -B Stage/Characters/ElderGarments/Tools/install_elder_garments.py --apply`（默认 dry-run 仅检查）。安装器会先备份 `Source/ThreeBody/ThreeBodyWenwang.inl` 到 `Stage/Characters/ElderGarments/Backups/<stamp>/`，复制新 inl，并以 `git -c core.autocrlf=false apply` 应用补丁。
4. 官方 Live Coding（仅新增 1 个 inl + 极少量行；首次合入验证时执行一次），重进 Selected Viewport PIE 目检：
   - 日志：`ThreeBodyWenwangElder: ATTACHED ... mode=LeaderPose source=formal_SkeletalMesh rel_pyr=(0.0,0.0,0.0)`；
   - 若 FBX 导入后朝向有偏差，可仅用控制台变量 `tv.wenwang.elder.yaw/pitch/roll`（度，默认 0）校正并重新进入 PIE，无需改代码/资产；确认数值后再写入 `ThreeBodyWenwangElderGarments.inl` 的默认值；
   - 若资源缺失/骨架不兼容：`ThreeBodyWenwangElder: SKIP reason=...; keeping procedural wardrobe fallback.`，原有 WenwangWardrobe/角色路径不回归；
   - 检查近景：肩背兽皮、领口内衬、袖口、腰绳粗结、侧腰短剑、下摆/腿裹/靴；背箱安装通道（`09_box_mount_channel.png`）应保持无兽皮凸起。
5. 性能：6 材质槽 / 单 SkeletalMesh 组件，LeaderPose 不单独播放动画；强制 LOD0、无碰撞/Overlap/物理/导航影响；2K×3×3 + 1K×3×3 贴图约 180 MB 未压缩显存上限，4 GB 显存可用。若同屏多实例，后续可在编辑器生成 LOD1 或降低远处实例 LOD。

## 3. 回退

- **C++ 回退（推荐，字节精确）**：
  `python -B Stage/Characters/ElderGarments/Tools/install_elder_garments.py --restore-backup Stage/Characters/ElderGarments/Backups/<stamp>`
  恢复 `Source/ThreeBody/ThreeBodyWenwang.inl` 原始字节并仅删除本任务新增的 `Source/ThreeBody/ThreeBodyWenwangElderGarments.inl`；若当前目标哈希既非已安装候选也非备份哈希则拒绝恢复。
- **资产回退**：在编辑器空闲时仅删除 `/Game/Chaoge/WenwangCast/ElderGarments/`（本任务独占目录）并清空 `Stage/Characters/ElderGarments` 中对应 `.uasset`（如由导入脚本复制落盘）；不影响 `/Game/Guard`、Bo、WenwangCast/Wardrobe 或其它 Stage。
- **导入失效回退**：若 FBX 导入失败/骨架不匹配/材质异常，`ThreeBodyWenwangElderGarments::AttachToWenwang` 只返回 false 并 SKIP；不会隐藏或替换现有 Wardrobe，也不会让角色构建失败。

## 4. 已知边界（必须如实告知）

- **实际 Walter 骨架未落盘**：`Saved/WenwangMHC/result.json` 显示 Walter 的 `MHC_Wenwang_Candidate` 已保存绑定与 2K 源纹理（146,662,465 B），但 `build_meta_human` 在 19:27:35 因宿主 OOM 失败且编辑器自行退出；`MH_Wenwang_Optimized` 与真实 Walter Body 网格不存在。本交付离线使用官方 `m_tal_nrw.dna`（1.81 m、正常体重男性、342 骨）作为代理骨架与体型，符合 CAST 参考“约 1.78–1.82 m、瘦而结实”的设定，但不是 Walter 实际组装网格的逐骨复刻。
- **LeaderPose 兼容风险**：MetaHuman 各体型骨架同名同层级但 neutral rest rotation/translation 有差异（实测 `m_med_nrw` 与 `m_tal_nrw` 的局部平移最大差约 4.5 cm、世界旋转最大差约 0.25 rad，集中在腕/指与骨盆高度）。若最终 Walter 体型不是 `m_tal_nrw` 或绑定姿态差异明显，直接 LeaderPose 可能在腕/肩/腰出现错位。**恢复编辑器且真实组装体落盘后，应先运行只读导出脚本，核对真实 Body 骨架/包围盒/关节位置，再决定是否按实机骨架重绑并重跑导入**；在此之前不要宣称实机已验收。
- **本阶段未执行**：未运行 UE/MCP/桌面操作、未启动/关闭/重启编辑器或独立游戏、未加载其它工程、未导入 `.uasset`、未编译、未 `git commit/clean`、未下载付费/来源不明素材、未修改 `Source/Content/Config/Tools/OpenEditor.ps1/.uproject`、引擎或 `E:\Projects\ASSETMCP`。
