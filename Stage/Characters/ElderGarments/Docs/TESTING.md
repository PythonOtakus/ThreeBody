# ElderGarments 离线验证记录（静态 + 补丁沙盒 + 资产 + 连续动作）

> 本文件为结果索引；精确数值见 `Reports/*.json` 与 `Previews/`。所有验证均在离线环境完成，未运行 UE/MCP/桌面；**不等同于实机 PIE 验收**。

## 1. 静态验证（`python -B Stage/Characters/ElderGarments/Tools/verify_offline.py`）

| 检查 | 结果 |
|---|---|
| 未安装任何文件到 `Source/`、`OpenEditor.ps1`/`.uproject`/`Config/` 未改 | 见 `Reports/offline_verify.json` 与 `Reports/protected_baseline.json` |
| 39 个源素材复制件 SHA-256 与 `SourceAssets/SOURCES.json` 一致 | 通过 |
| 6 套 PBR 贴图（BC/N/N_GL/ORM）齐全、尺寸 2K/1K 符合 | 通过 |
| 所有 Python 工具语法编译通过（含 UE 导入/只读导出脚本，不执行） | 通过 |
| 新增 C++ inl：无 UCLASS/USTRUCT/UPROPERTY/UFUNCTION/ProceduralMesh；使用官方 `SetLeaderPoseComponent` + `AttachToComponent`；资产路径常量正确 | 通过 |
| 最小挂接：1 处 Attach（失败仅 SKIP）、2 处 Detach | 通过 |
| 补丁沙盒回放 + 字节精确回退 | 通过（`Reports/patch_rollback_drill.json`） |
| 安装器 dry-run（真实 Source 无 WenwangCast 运行时，应拒绝写入并返回 3） | 通过（`Reports/installer_dryrun.json`） |

## 2. 补丁沙盒演练（`Reports/patch_rollback_drill.json`）

1. 在 `Stage/Characters/ElderGarments/Sandbox/patch_drill/` 复制当前 `Source/ThreeBody/ThreeBodyWorldDirector.cpp`（未触碰真实 Source）。
2. 用 `git -c core.autocrlf=false apply` 应用 `Stage/Characters/WenwangCast/Patches/01_real_wenwang_runtime.patch`（前置 WenwangCast 运行时）→ 通过。
3. 应用 `Stage/Characters/ElderGarments/Patches/01_ThreeBodyWenwang.elder_garments.patch` → 通过；`ThreeBodyWenwangElderGarments.inl` 生成，`ThreeBodyWenwang.inl` 含 1 处 Attach + 2 处 Detach。
4. 反向回退两个补丁 → 沙盒 `ThreeBodyWorldDirector.cpp` 恢复原始 SHA-256，新增文件全部移除；真实 `Source/` 哈希前后一致。
5. 安装器真实合入时使用字节备份恢复（不依赖 git 反向补丁，避免 CRLF 转换差异）。

## 3. 资产构建与预览（Blender 5.2.2 后台 factory-startup，CPU 4 线程）

- 构建脚本：`Tools/build_elder_garments.py`（约 17–21 s）；产物：`Assets/Blend/ElderGarments_Wenwang.blend`（11,369,443 B）、`Assets/Export/SK_Wenwang_ElderGarments.fbx`（6,771,180 B）、`Reports/build_report.json`。
- 最终资产统计：**50 个可编辑分件，84,109 顶点，138,488 三角**；FBX 合并网格 84,109 顶点 / 108,125 多边形，6 个材质槽（`M_Elder_Hemp`、`M_Elder_Leather`、`M_Elder_Rope`、`M_Elder_Bronze`、`M_Elder_FurPelt`、`M_Elder_Wood`），342 骨 MetaHuman 代理骨架。
- 预览/连续动作脚本：`Tools/validate_and_preview.py`（最终 26–30 samples、720×980 / 820×820、4 线程，约 6 分钟）；产物：`Previews/01_front.png`、`02_three_quarter.png`、`03_side.png`、`04_back.png`、`05_shoulder_closeup.png`、`06_waist_knot_sword_closeup.png`、`07_hem_boots_closeup.png`、`08_fur_back_closeup.png`、`09_box_mount_channel.png`、`Previews/00_contact_sheet.jpg`、`Previews/Motion/`、`Reports/motion_validation.json`。
- FBX 独立回读审计（`Tools/check_fbx_reimport.py` → `Reports/fbx_reimport_check.json`，`ok=true`）：重新导入空场景后 1 个 342 骨 Armature、1 个 `SK_Wenwang_ElderGarments` 网格（84,109 顶点 / 138,488 三角）、6 个材质槽、`Col` 顶点色属性、Armature 修改器绑定、0 个未加权顶点、权重和异常 0、最大 4 骨。
- 独立手提裸剑：`Tools/export_bare_sword.py` → `Assets/Export/SK_Wenwang_BronzeSword_Bare.fbx`（112,204 B）与 `.glb`（20,943,088 B，内嵌贴图）；不随衣装 FBX 合并。
- 说明：预览中的身体为官方 `m_tal_nrw` 深色人台代理（无真实 Walter 脸/发须/皮肤），不是成品角色截图。

## 4. 连续动作验证设计（`Reports/motion_validation.json`）

- 144 帧 @ 24 fps（6.0 s）连续关键帧片段：步行节奏骨盆起伏/重心左右移动、脊柱前屈+扭转、颈/头转动、左右上臂交替摆动、肘部弯曲、左右腿交替前摆/屈膝/踝摆；每 4 帧关键帧（快速模式 8 帧），线性插值。
- 逐采样帧用 Blender 依赖图评估真实 Armature 修改器（LBS）后的网格顶点；对身体代理构建 BVH，对覆盖核心层（外袍、背片、内胸、袖延展、裙片、裤、靴、臂/腿裹、兽皮、腰封）抽样检测“位于代理体内超过 4 mm”的顶点数与最大深度；同时统计各对象最大顶点位移证明动作实际驱动。
- 权重审计：所有 `EG_*` 分件逐顶点检查非空、权重和≈1、影响骨数 ≤4。
- 阈值：`inside_fraction < 0.012` 且 `worst_depth > -0.025 m` 且最大位移 > 0.05 m 且权重审计通过。最终数值以 JSON 为准；若个别阈值因美术造型需放宽，会在报告中逐条列出原因，不隐藏失败项。

## 5. 最终实测（`Reports/motion_validation.json`，完整模式）

| 指标 | 实测 | 判定 |
|---|---|---|
| 采样帧 | 36 帧（1..141，每 4 帧；片段 144 帧 @24fps = 6.0 s） | 通过 |
| 权重审计 | 84,109 顶点；unweighted=0；bad_sum=0；max_influences=4 | 通过 |
| 代理体穿模（抽样 774,402 顶点） | 体内超过 4 mm：300 个（0.0387%）；最大深度 −0.0130 m；仅 `EG_Fur_Mantle_L/R` 在摆臂极限帧擦入上臂（其余核心层 0 个超 4 mm） | 通过（阈值 fraction<1.2%、worst>−2.5 cm） |
| 动作驱动 | 最大顶点位移：靴 0.250 m、袖延展 0.224 m、腿裹 0.216 m、臂裹 0.196 m；裙/裤/兽皮均随骨架连续变形 | 通过 |
| 整体 `ok` | `true` | 通过 |

> 局限：这是离线 4 骨 LBS + 代理体（`m_tal_nrw`）的连续关键帧验证，不是 UE 实机、真实 Walter 骨架或布料物理解算；大步幅/极端姿态仍可能有少量毛皮/裙片擦碰。
