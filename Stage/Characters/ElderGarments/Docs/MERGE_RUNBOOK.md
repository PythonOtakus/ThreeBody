# 周文王高阶衣装合入/验证 Runbook（ElderGarments）

> 仅准备步骤与回退说明；本离线任务未执行 UE、未安装 Source、未导入资产。

## 0. 门禁（由调度/恢复会话确认）

- 常驻编辑器已恢复且官方状态显示非 PIE；若 `Stage/Characters/AssemblyBudget/ASSEMBLY_ACTIVE.flag` 存在，等待其撤除。
- 不在 PIE 中导入/编译；不启动独立游戏或第二个编辑器；不改 `Tools/OpenEditor.ps1`、系统/引擎。

## 1. 导入本衣装资产（编辑器空闲）

1. 确认真实 Walter 组装体状态：`/Game/Chaoge/Cast/MH_Wenwang_Optimized/.../SKM_MHC_Wenwang_Candidate_BodyMesh` 是否存在（当前不存在，原因为 OOM）。
2. 如存在且需要精确重绑：先在官方 MCP 执行 `Stage/Characters/ElderGarments/Tools/ue/readonly_export_wenwang_body.py`（只读导出 Body FBX 到 `Work/actual_walter/`，不保存任何 `.uasset`），对比实际骨架与 `m_tal_nrw` 代理的关节位置/包围盒；若差异在容忍范围内可直接继续，否则离线重绑/重导后再导入。
3. 执行 `Stage/Characters/ElderGarments/Tools/ue/import_elder_garments_ue.py`（官方 MCP Python）；仅写 `/Game/Chaoge/WenwangCast/ElderGarments/`。检查 `Reports/ue_import_report.json` 的 `success=true`、槽位映射（Hemp/FurPelt/Leather/Rope/Bronze/Wood）和 18 张贴图导入成功。
4. 若导入脚本因 UE 小版本 Python 枚举/节点 API 报错，只做脚本内最小修正并重跑；不要改已有材质/引擎。

## 2. 接入最小补丁

```powershell
# 默认 dry-run：只检查，不写 Source
python -B Stage\Characters\ElderGarments\Tools\install_elder_garments.py
# 真实合入（仅在 WenwangCast 运行时已合入且用户/调度批准后）
python -B Stage\Characters\ElderGarments\Tools\install_elder_garments.py --apply
```

- 前置：`Source/ThreeBody/ThreeBodyWenwang.inl` 必须已由 `Stage/Characters/WenwangCast/Patches/01_real_wenwang_runtime.patch` 建立；否则安装器拒绝（退出码 3）。
- 安装后只需官方 Live Coding 一次（新增 `ThreeBodyWenwangElderGarments.inl` + `ThreeBodyWenwang.inl` 4 处挂接，无反射/无头文件/无持久结构变化）。

## 3. PIE 验收（由调度会话执行）

- 日志检查：
  - `ThreeBodyWenwangElder: ATTACHED ... bones=342 matched_core=25/25 material_slots=6 ... mode=LeaderPose`；
  - 若失败：`ThreeBodyWenwangElder: SKIP reason=...; keeping procedural wardrobe fallback.`，确认旧 Wardrobe 与 Wenwang 仍正常。
- 目检：正面/侧面/背面/肩部特写；兽皮披肩是否为完整覆盖的破毛皮而非 Bo 灰紫斗篷改色；旧袍褶、领口、袖口、腰绳粗结、侧腰宽短青铜剑、下摆/腿裹/靴；无露肉/露 T 恤。
- 木箱：与木箱任务联合检查背面中央通道（约 0.32 m 宽）与 4 个 D 环/双肩带位置；箱体落位不得顶穿兽皮或滑入袍内。
- 动作：播放游戏 Idle/Run，确认 LeaderPose 衣装随 Body 同帧；观察袖口/手腕、肩部兽皮、裙摆/膝、靴口。
- 性能：记录 GPU 显存/帧时间；如超预算，先降低贴图分辨率/生成 LOD1，不改角色骨架。
- 退出 PIE：仅调度会话通过官方 MCP 停止自己启动的 PIE，保留同一编辑器常驻。

## 4. 回退

```powershell
python -B Stage\Characters\ElderGarments\Tools\install_elder_garments.py --restore-backup Stage\Characters\ElderGarments\Backups\<stamp>
```

- 恢复 `ThreeBodyWenwang.inl` 备份字节；仅删除本任务新增 `ThreeBodyWenwangElderGarments.inl`。
- 编辑器空闲时删除 `/Game/Chaoge/WenwangCast/ElderGarments/`（仅本任务目录）；Live Coding 还原后重进 PIE 验证旧 Wardrobe 正常。

## 5. 当前离线验证证据

- `Reports/patch_rollback_drill.json`：WenwangCast 补丁 01 + 本补丁顺序应用、反向回退、沙盒外 Source 哈希未变（全部通过）。
- `Reports/installer_dryrun.json`：真实 Source 当前无 `ThreeBodyWenwang.inl`，dry-run 按预期返回 3，不写入任何文件。
- `Reports/offline_verify.json`：静态检查结果（贴图/清单/语法/补丁/产物/预览/动作验证）。
- `Reports/motion_validation.json`：144 帧连续关键帧离线蒙皮/穿模检查。
- `Previews/`：正/侧/背/3/4、肩部/腰部/下摆/兽皮/背箱通道特写与动作 contact sheet。
