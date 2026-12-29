# MotionTransfer · Epic UEFN_Mannequin → 项目 SK_Mannequin 精选动画迁入与 IK 重定向工具

> 范围：**仅写入 `Stage/Animation/MotionTransfer/`**。本阶段未启动/操作 UE、未使用 UE MCP、未编译、未进入 PIE、未修改现用 `Source/ Content/ Script/ Config/ Tools/`、未触碰其他会话、未提交/清理 git、未上传或读取凭据。
> 所有 UE 内加载、重定向质量、根锁定、足部指标与 PIE 生效结论**尚未实机验证**，待调度会话在唯一常驻编辑器中按 `Docs/MERGE_RUNBOOK.md` 执行。

## 1. 目标与路线

- 来源：Epic 官方 Game Animation Sample（UE 5.9）只读缓存 `E:/Epic/VaultCache/GameAnimationSample_5.9/data/Content`，角色骨架 `SK_UEFN_Mannequin`（男性 UEFN Mannequin，`M_*` 动画）。
- 目标骨架：项目现有 `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin`（`SKM_Manny_Simple` 与 `SKM_Quinn_Simple` 共用）。
- 现有链路：`RTG_Guard` = 源 IK Rig `IK_SKM_Manny_Simple` → 目标 IK Rig `IK_Guard`；`ABP_Guard` 通过 `AnimGraphNode_RetargetPoseFromMesh` 把源网格姿态重定向到 `SK_Guard`。
- 方案：用**引擎已加载的官方 IKRig Python 接口**在常驻编辑器中把 UEFN 动画重定向到项目 `SK_Mannequin`；重定向产物落在独立新目录 `/Game/Guard/MotionTransfer/Anims/MT_*`。主线 `Content/Data/threebody-hero-next.json` 的 6 个动画槽（idle/walk/jog/jump/fall/land）改指向新资产后，无需改主线代码即可通过 `ABP_Guard + RTG_Guard` 生效。多方向/蹲/交互等扩展片段作为资产与清单保留，后续按需接入。
- 不要求启用插件或重启：常驻日志已确认加载 `IKRig`、`IKRigEditor`、`ControlRig`、`FullBodyIK`、`PythonScriptPlugin`、`EditorScriptingUtilities`、`Interchange`、`AnimationData`、`AnimationModifiers`；**`PoseSearch` 未加载**，本方案不启用它。
- 重启前后无需重新挂载：不建 junction/符号链接、不做运行时挂载；合并阶段只把 `StagedContent` 以原始 `/Game` 相对路径新增复制进项目 `Content`（add-only），重定向产物保存为真实 `.uasset`。临时源副本与通知存根在 UE 运行结束时清理。

## 2. 交付物

| 路径 | 作用 |
|---|---|
| `Selection/selection_plan.json` | 人工可编辑选片计划：22 个试点 + 20 个扩展、角色/类别/分层/备注、目标映射与配置优先级 |
| `Selection/manifest.json` | 真实清单：42 条动画（长度/帧数/根运动/曲线/骨架/依赖/通知/PoseSearch/分层）、15 个支撑资产闭包、目标既有资产哈希、排除依赖、运行时计划、总数与哈希 |
| `Selection/manifest.sha256` | `manifest.json` 的 SHA-256 |
| `StagedContent/**` | 从只读缓存复制的最小精选集合（57 个文件，约 78.3 MiB；保持原 `/Game` 相对路径） |
| `Tools/mt_uasset.py` | 纯 Python 只读 UE 5.9 uasset 解析器（兼容 UE5 1012 旧包头） |
| `Tools/build_manifest.py` | 扫描/校验选片、解析依赖闭包、复制并校验暂存文件、生成清单 |
| `Tools/install_assets.py` | 安全安装器：默认干跑、默认 `--scope pilot`（22 试点+15 支撑=37 文件）；`--apply` 只新增、绝不覆盖既有文件；扩展需 `--scope expansion`；`--restore` 按账本回滚 |
| `Tools/ue_ik_retarget.py` | **常驻 UE 内** Python 工具：默认只读 probe；apply 执行官方 IK 批重定向（小批次+单件回退）、通知存根、源清理、去根漂移、足接触/高度提取、账本与回滚 |
| `Tools/make_config_patch.py` | 生成 6 槽数据补丁（只在 Stage 内写候选 JSON + unified diff；支持读取实测速度报告自动选主/回退片段） |
| `Tools/offline_verify.py` | 离线综合校验（哈希/依赖/安全静态检查/配置补丁可应用性/主线未改动）→ `Reports/offline_verify.json` |
| `Patches/01_threebody-hero-next.motiontransfer.patch` | 数据配置候选补丁（未应用；实机后可带 `--motion-report` 重新生成） |
| `Selection/threebody-hero-next.motiontransfer.json` | 上述补丁对应的候选配置 |
| `Reports/cache_scan.json` | 2345 个 UEFN 动画包的真实只读扫描结果（依赖/分层证据） |
| `Reports/manifest_build.json` | 暂存哈希校验与试点分批明细 |
| `Reports/offline_verify.json` | 离线校验明细（全部通过才建议合并） |
| `Reports/config_patch_report.json` | 配置补丁映射与校验结果 |
| `Docs/ANALYSIS.md` | 真实工程/引擎/插件/资产/依赖证据与选片理由 |
| `Docs/RETARGET_PIPELINE.md` | UE 侧流程、小批次与回退、去根漂移、足接触相位/高度提取、回滚与低开销说明 |
| `Docs/MERGE_RUNBOOK.md` | 调度会话的安装、常驻 probe、apply、PIE 验收、配置补丁与回滚步骤 |

## 3. 当前离线状态

- 清单与暂存：42 条动画 + 15 个支撑资产（IK Rig ×3、骨架、UEFN 预览网格及其材质/贴图/PA/PostProcess/姿态动画、曲线压缩设置），共 57 文件 82,149,021 B（78.34 MiB）；全部源/暂存 SHA-256 已校验。
- 试点 22 条（6 个小批次，每批 ≤4）：25 条 Tier A（无 `/Script/PoseSearch`，仅需 5 个运行时 `AnimNotify` 存根蓝图），17 条 Tier B（导入 PoseSearch 通知或 PSD，apply 时经加载预检门，失败自动跳过并由 Tier A 回退）。
- **未做**：未安装到项目 `Content`、未在常驻 UE 运行 probe/apply、未生成实测速度、未应用配置补丁、未做 PIE 或视觉验收。
- 运行 `python Stage\Animation\MotionTransfer\Tools\offline_verify.py` 查看离线校验结果；最近一次结果见 `Reports/offline_verify.json`。
