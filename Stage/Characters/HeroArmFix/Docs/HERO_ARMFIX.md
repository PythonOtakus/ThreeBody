# HeroArmFix：主角（行旅者）缺臂与过暗问题诊断 / 数据修复 / 合并回退说明

- 日期：2026-12-22
- 范围：仅 `HeroArmFix` 一项（玩家行旅者外观的材质槽 / 材质数据配置）；不触碰 `ThreeBodyGuardPass01`、Bo、周文王、HUD、Adventure、主线逻辑、动画、骨骼、姿态、Config、uproject、Build.cs、`/Game/Guard` 资产。
- 阶段约束：本阶段只在 `Stage/Characters/HeroArmFix/` 产出；**未启动/操作 UE、未 Live Coding、未运行 PIE、未编译、未上传/付费、未 git 清理/提交**。以下修复效果均来自离线代码/数据/资产/日志/截图分析，**尚未经 UE 实机验证**，合并后需由调度会话在常驻编辑器中实测确认。
- 修复性质：**纯数据（JSON）+ 同步工具更新，C++ 源码零改动**。合并后无需 Live Coding / 重新编译；退出并重进 PIE 即可让 `UThreeBodyHeroAppearance::Build()` 重新读取 `Content/Data/threebody-hero-next.json`。

---

## 1. 结论摘要

| 现象 | 直接根因 | 最小修复 |
|---|---|---|
| 两边袖口到手之间透明缺失（前臂消失，手还在） | `threebody-hero-next.json` 的 `hidden_body_slots` 隐藏 `Guard_Weapon`；`SK_Guard` 的材质槽 4（`MI_Guard_Weapon` / 槽名 `M_weapon10`）同时承载**武器与前臂护臂**网格，`ShowMaterialSection(4, …, false)` 按材质索引整体隐藏，连前臂护臂一起隐藏 | 数据改为 `hidden_body_slots: []`，不再调用隐藏；完整沿用 `/Game/Guard` 成品材质槽（与已验证 GuardPass01 一致），前臂护臂/手/袖口恢复连续 |
| 脸在背光图漆黑、在阳光图鲜红（“过暗”） | 头部 MID 覆盖 `MI_Guard_Head` 的 `Basecolor Global Saturation Post-Bake: 0.95`；实际材质函数 `MF_skin_globalAdjustmentsPostBake` 中该参数**默认值 0.0**（偏移语义，不是 1.0 倍率），+0.95 导致肤色极端过饱和发红；红色反照率在蓝调天光阴影里又几乎全黑 | 数据改为 `head_slots: []`，头部 6 槽保留真实成品 `MI_Guard_Head` / `MI_Guard_Face_Eyelashes` 等（与卫士一致） |
| 头发发黄 | Groom 发丝 MID 覆盖 `MI_Guard_Hair` 的 `Color=(0.05,0.036,0.027,1)`，而成品 `MI_Guard_Hair` 的 `Color=(0.012286,0.006995,0.004025,1)`，逐通道亮 4.07× / 5.15× / 6.71× 且更偏暖；另覆盖 `RoughnessN=0.38`（成品 0.541）；睫毛 MID 把 `HairMelanin` 从成品 0.3 改为 0.9（更浅更黄） | 数据改为 `hair_groom.base=""`（关闭发丝 MID，Groom 默认 `MI_Guard_Hair`）与 `head_slots` 清空（睫毛回成品 MI） |
| 是否骨骼/动作问题 | **否**。英雄与 GuardPass01 共用同一 `SK_Guard`（152 骨）+ `SK_Guard_Head`（152 骨、51 Morph）+ `ABP_Guard` 重定向 + 同一隐藏源 `SKM_Quinn_Simple`（89 骨）；旧 PIE 摘要中自然站姿、骨骼动画、头身对齐检查均通过 | 不触碰任何动画/姿态代码；`ThreeBodyHeroGuardPass.inl` 与改前逐字节一致 |

另外，旧配置对 Body 4 个衣料槽使用运行时 RT 重新着色（`MID_MI_Guard_Clo/Misc/Pants/Skirt`），使衣料偏暗并额外占用约 16 MiB 显存；本次一并回归成品 `MI_Guard_*`，与已验证的卫士材质路径完全一致。

---

## 2. 实看截图与运行证据

### 2.1 截图（只读查看）

- `Saved/ResidentReview/hero_next_20261222_061640/screenshots/02_idle_front_near.png`、`05_idle_threequarter.png`
  - 主角逆光侧近乎剪影：脸黑、头发呈黄褐色；袖口与手掌之间前臂整段透明缺失，双手仍在。
- `Saved/ResidentReview/overnight_validation/hero_extra/front_near_lit.png`、`front_threequarter_lit.png`（主会话后续让主角面向阳光的正面补拍）
  - 阳光下衣服可见（青绿/棕色、有纹理），但**脸与颈部皮肤呈纯亮红色**；前臂仍缺失，仅上臂短袖与悬空手掌可见 → 证明不是单纯背光，而是头/发材质被改坏 + 前臂几何被整槽隐藏。
- 对照 `Saved/ResidentReview/guard_pass01_20261222_025554/screenshots/04_closeup_idle_body_full_L.png`、`02_closeup_idle_face_L.png`
  - 已验收卫士：前臂长袖 + 护臂 + 手完整连续；肤色自然、头发深棕；说明 `SK_Guard` 成品网格/材质/骨骼本身完整。

### 2.2 旧 PIE 评审摘要与日志

`Saved/ResidentReview/hero_next_20261222_061640/summary.json`（旧实现运行结果）：

- `phases.initial.hub.Body.materials`（6 槽）：
  `[MID_MI_Guard_Skirt_0, /Game/Guard/Materials/M_Transparent.M_Transparent, MID_MI_Guard_Pants_0, MID_MI_Guard_Clo_0, /Game/Guard/Materials/MI_Guard_Weapon.MI_Guard_Weapon, MID_MI_Guard_Misc_0]`
  `material_classes = [MaterialInstanceDynamic, Material, MaterialInstanceDynamic, MaterialInstanceDynamic, MaterialInstanceConstant, MaterialInstanceDynamic]`
- `phases.initial.hub.Head.materials`（6 槽）：前 4 槽为真实 MI，第 4/5 槽被 `MID_MI_Guard_Face_Eyelashes_0` / `MID_MI_Guard_Head_0` 覆盖。
- `Groom0/Groom1.materials = [MID_MI_Guard_Hair_0]`。
- 姿态/骨架检查通过：自然站姿 `hands_dist_cm=62.79`、`hand_avg_z_minus_head_z_cm=-74.76`、`head_height_above_feet_cm=160.69`；0.55 s 姿态位移 2.90 cm；头身骨对齐 0.0 cm → 缺臂不是骨骼/重定向/姿态问题。

`Saved/ResidentReview/overnight_validation/hero_log_full.txt`（UTF-16LE PIE 日志片段）关键行：

```
HERO_LOAD_DONE ... body_bones=152 head_bones=152 head_morphs=51 ... grooms=2/2 anims=6 mi_bases=7
HERO_LOD comp=Body lods=1 requested=2 applied=1
HERO_TINT label=Clo ... src=T_Guard_Clo_B / HERO_MAT target=Body slot=Guard_Clo index=3 ...
HERO_TINT label=Misc ... / HERO_MAT target=Body slot=Guard_Misc index=5 ...
HERO_TINT label=Pants ... / HERO_MAT target=Body slot=Guard_Pants index=2 ...
HERO_TINT label=Skirt ... / HERO_MAT target=Body slot=Guard_Skirt index=0 ...
HERO_HIDDEN_SLOT target=Body label=Weapon index=4 hidden=1
HERO_MAT target=Head slot=Guard_Face_Eyelashes index=4 ... scalars=2/2 vectors=0/1
HERO_MAT target=Head slot=Guard_Head index=5 ... scalars=2/4 vectors=0/0
HERO_MAT target=Hair ... scalars=0/1 vectors=1/2 slots=2
HERO_BUILD ... leader=HeroNext_Body head_morphs=51 grooms=2 groom_sim=0 variant=traveler_variant
```

GuardPass01 评审摘要 `Saved/ResidentReview/guard_pass01_20261222_025554/summary.json`：

- Body 6 槽为成品默认：`[MI_Guard_Skirt, M_Transparent, MI_Guard_Pants, MI_Guard_Clo, MI_Guard_Weapon, MI_Guard_Misc]`，`material_classes` 全为 `MaterialInstanceConstant/Material`，无 MID。
- Head 6 槽为成品默认：`MI_Guard_Teeth / MI_Guard_EyeR_Baked / MI_eye_lacrimal_fluid_unified / MI_eye_occlusion_unified / MI_Guard_Face_Eyelashes / MI_Guard_Head`，无 MID。
- `ThreeBodyGuardPass01.inl` 中不存在 `SetMaterial` / `ShowMaterialSection` 调用；卫士完全使用网格默认材质。

---

## 3. 离线资产与代码证据

由 `Tools/HeroArmFix/uasset_evidence.py` 只读解析 `.uasset`（不启动 UE），可一键复现：

### 3.1 `SK_Guard.uasset` 材质槽与 LODMaterialMap

| 槽索引 | 材质接口 | 槽名（MaterialSlotName） |
|---:|---|---|
| 0 | `MI_Guard_Skirt` | `M_skirt8` |
| 1 | `M_Transparent` | `M_skirt_004` |
| 2 | `MI_Guard_Pants` | `M_pants10` |
| 3 | `MI_Guard_Clo` | `M_clo10` |
| 4 | `MI_Guard_Weapon` | `M_weapon10` |
| 5 | `MI_Guard_Misc` | `M_misc10` |

- `LODInfo[0].LODMaterialMap` 为空数组（`[]`）。
- 代码 `ThreeBodyHeroGuardPass.inl` L1076-1120 `SetupBodyMaterials()`：隐藏槽时因 `LODMaterialMap.Num()==0` 走 L1116 `Body->ShowMaterialSection(Slot=4, 0, false, 0)`。
- 引擎语义（UE5.9 `SkinnedMeshComponent.cpp:4188-4221`）：`ShowMaterialSection` 只按 **材质索引** 写 `HiddenMaterials[UseMaterialIndex] = true`（`LODMaterialMap` 为空时 `UseMaterialIndex = MaterialID = 4`）；`SkeletalMeshSceneProxy.cpp:625/736` 按 `UseMaterialIndex` 跳过该材质索引下**所有分段**。
- 结论：槽 4 覆盖武器与前臂护臂；隐藏它必然让前臂整段消失（手属于其他槽所以仍可见）。英雄与卫士唯一的 Body 几何差异就是这次 `ShowMaterialSection` 调用（卫士/英雄 LOD 均实测为 1、布料关闭、骨骼/动画一致）。

### 3.2 `MI_Guard_Head` 与皮肤参数默认值

- `MI_Guard_Head`：Parent=`M_skin_Base`；贴图覆盖 `Basecolor Baked→T_Guard_Head_B`、`Normal Baked→T_Guard_Head_N`、`SRMF Baked→T_Guard_Head_SRMF`、`Scatter Baked→T_Guard_Head_Scatter`；标量覆盖仅 `Roughness Global Multiply Post-Bake=1.0`、`Micro Skin Tiling=44.0`、`Micro Skin Cavity Specular Multiply=0.6`、`Micro Skin Normal Strength=0.7`、`Micro MaskA Strength=0.0`、`Micro MaskC Strength=0.0`。**不覆盖** `Basecolor Global Saturation/Value Post-Bake`。
- 材质函数 `MF_skin_globalAdjustmentsPostBake.uasset` 中对应参数表达式默认值：
  - `Basecolor Global Hue Post-Bake`：未写 DefaultValue → **0.0**
  - `Basecolor Global Saturation Post-Bake`：未写 DefaultValue → **0.0**（偏移语义）
  - `Basecolor Global Value Post-Bake`：**1.0**
  - `Basecolor Global Multiply Post-Bake`（Vector）：(1,1,1,1)
  - `Use Global Adjustments Post-Bake`（StaticSwitch）：True
- 旧配置 `head_slots[Guard_Head].scalars` 写入 `Basecolor Global Saturation Post-Bake=0.95`、`Basecolor Global Value Post-Bake=1.03`。`TrySetScalar` 通过 `GetScalarParameterValue` 查到了基础材质参数并覆盖成功（日志 `scalars=2/4`；另两个 HairMelanin/HairRedness 在 MI_Guard_Head 上不存在，未生效）。把偏移量从 0.0 拉到 0.95 → 肤色极端过饱和发红；在阴影/背光下红反照率几乎不反射蓝调天光 → 看起来漆黑。

### 3.3 `MI_Guard_Hair` 与 `MI_Guard_Face_Eyelashes`

- `MI_Guard_Hair`：Parent=`HairDefaultMaterial`；覆盖 `Color=(0.012286, 0.006995, 0.004025, 1.0)`、`colorn=0.01`、`RoughnessN=0.541`。
- 旧配置 `hair_groom.vectors.Color=(0.05, 0.036, 0.027, 1.0)`，逐通道为成品的 4.07× / 5.15× / 6.71×；`RoughnessN=0.38`（日志 `vectors=1/2` 表明 Color 覆盖生效，`colorn`/`RoughnessN` 未被识别）。头发因此明显变亮、偏暖发黄。
- `MI_Guard_Face_Eyelashes`：Parent=`M_Eyelashes_Base`；`HairMelanin=0.3`、`Roughness=0.25`、`Texture=T_Guard_Eyelash`。旧配置改为 `HairMelanin=0.9`、`HairRedness=0.15`（`scalars=2/2`），使睫毛/眼周更浅更黄，加重“头发发黄”观感。

### 3.4 其他成品 MI

- `MI_Guard_Clo`：Parent=`M_Guard_Base`，无贴图/标量覆盖（使用 `M_Guard_Base` 默认 `T_Guard_Clo_B/N/ORM`）。
- `MI_Guard_Misc / Pants / Skirt`：Parent=`M_Guard_Base`，均覆盖 `B/N/ARM` 为各自 `T_Guard_*` PBR 贴图。
- 以上均原样可用，无需也不应另建 MID/RT。

---

## 4. 最小修复内容

只改 `Content/Data/threebody-hero-next.json` 的 `truth` 说明与 `appearance.materials`（由同步更新的 `Tools/HeroNext/build_hero_next.py` 确定性生成）：

```json
"materials": {
  "mode": "finished_guard_defaults",
  "tint_enabled": true,
  "tint_resolution_default": 1024,
  "body_slots": [],
  "hidden_body_slots": [],
  "head_slots": [],
  "hair_groom": { "base": "", "scalars": {}, "vectors": {} },
  "accessories": { "...保持原样，仅兜帽/皮卷使用小尺寸 MID/RT..." }
}
```

- 其余 `assets`（22 个 `/Game/Guard` 引用、7 个 material_bases）、`appearance` 其他字段、`performance`、`expression`、`animation`、`review` 全部与基线相同（离线校验逐字段对比通过）。
- `SetupBodyMaterials()` / `SetupHeadAndHairMaterials()` 在空列表/空 `base` 下不执行 `Body->SetMaterial`、`ShowMaterialSection`、`Head->SetMaterial`、`CreateVariantMID`、Groom `SetMaterial`；Body/Head/Grooms 保留网格与资产的默认成品材质：Body 6 槽、Head 6 槽、双 Groom `MI_Guard_Hair`，与 GuardPass01 完全一致。
- 兜帽/皮卷（`BuildAccessories`，仅在 `bHeadCovered` / `bCarryingScroll` 状态显示）保持原实现与配色，仅它们继续创建 3 个 MID/RT（512²+256²+256²→ **1.5 MiB**）。
- 显存/性能：Body 4 张 1024² RGBA8 RT 移除，新增 RT 内存由基线 **18,350,080 B（17.5 MiB）** 降至 **1,572,864 B（1.5 MiB）**，节省 **16,777,216 B（16 MiB）** 并少 4 次装配期 Canvas RT 绘制；异步加载对象仍为 22 个，无新增批量加载。
- `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` **零改动**：无新反射类/UPROPERTY/头文件布局变更、无全局静态析构/旧指针、无姿态/动画逻辑改动；合并时不需要 Live Coding 或编译。

---

## 5. 文件清单

本包位于 `Stage/Characters/HeroArmFix/`；合并后写入路径如下：

| 本包文件 | 合并后位置 | 说明 |
|---|---|---|
| `Content/Data/threebody-hero-next.json` | 同路径（覆盖） | 修复后的数据配置（finished Guard materials） |
| `Tools/HeroNext/build_hero_next.py` | 同路径（覆盖） | 同步的确定性生成器（再运行不会回退修复） |
| `Tools/HeroNext/verify_hero_next.py` | 同路径（覆盖） | 兼容新材质契约；保留静态/动画/崩溃路径回归检查，原补丁/安装器自检仍可跑 |
| `Tools/HeroNext/review_hero_next.py` | 同路径（覆盖） | 实机验收检查改为校验成品材质/无隐藏槽/无 MID；新增 `05b_idle_front_near_lit.png`、`05c_idle_threequarter_lit.png` 受光正面截图 |
| `Tools/HeroArmFix/uasset_evidence.py` | 新增 | 只读 `.uasset` 证据提取器（材质槽顺序/LODMaterialMap/MI 参数/材质函数默认值） |
| `Tools/HeroArmFix/install_hero_armfix.py` | 新增 | 可预演、带哈希备份与回滚的增量安装器 |
| `Tools/HeroArmFix/verify_hero_armfix.py` | 新增 | 本项主离线验证器（stage / installed 双模式） |
| `Docs/HERO_ARMFIX.md`（可选 `--with-docs`） | `docs/UE5/HERO_ARMFIX.md` | 本说明 |
| `Baseline/` | 不安装 | 改前文件快照与 `baseline_hashes.json`（适用性/冲突检测/回滚依据） |
| `Patches/01…05*.patch` | 不安装 | 基于改前内容的 unified diff；`05_hero_armfix_tools.patch` 为新增 3 个工具文件 |
| `README.md`（本包） | 不安装 | 交付索引、合并/回退命令、离线结果 |
| `Docs/OFFLINE_REPORT.json` | 不安装 | 最近一次离线验证报告（哈希/通过数/证据） |

**不在安装清单内、本项从未修改**：`Source/`、`Script/`、`Config/`、`Content/Guard/` 与任何其他 `Content/` 资产、`Tools/verify_ue_static.py`、`Tools/HeroNext/simulate_motion.py`、`Tools/HeroNext/install_hero_next.py`、`Tools/ResidentReview/*`、`Stage/Characters/HeroNext/*`、`.uproject`、`ThreeBody.Build.cs`、`docs/UE5/HERO_NEXT.md`。

---

## 6. 适用条件

1. 工程为 `E:\Projects\ThreeBody`，`/Game/Guard` 的 `SK_Guard` / `SK_Guard_Head` / `MI_Guard_*` / Groom / `ABP_Guard` 保持 `Baseline/baseline_hashes.json` 中登记的关键资产哈希（`SK_Guard.uasset` 等不变）。
2. 以下 4 个目标文件当前与 `Baseline/` 哈希一致（未合并态）或已等于候选（已合并态）；若被其他会话改过，安装器会以退出码 3 拒绝（除非人工核对后 `--force`，仍会完整备份）：
   - `Content/Data/threebody-hero-next.json`（基线 SHA-256 `d8662c7d866ea449…`）
   - `Tools/HeroNext/build_hero_next.py`（`f5808145bf2e71a3…`）
   - `Tools/HeroNext/verify_hero_next.py`（`fd918feca99803ea…`）
   - `Tools/HeroNext/review_hero_next.py`（`88f16b90b819127d…`）
3. `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 仍与基线哈希 `f7ce359aee835f04…` 一致（本包不修改它；若其他会话改了它，请先人工合并核对，本包不覆盖）。
4. 迁移脚本/补丁均**不依赖网络、不调用 UE、不调用 git 写操作**；仅需本机 Python 3.10+（已在 Python 3.14 实测）。

---

## 7. 安全合并方式（二选一）

### A. 增量安装器（推荐）

```powershell
cd E:\Projects\ThreeBody

# 1) 离线自检（只读）
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\verify_hero_armfix.py

# 2) 预演（不写任何文件、不建备份目录）
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --dry-run

# 3) 正式安装（默认备份到 Stage\Characters\HeroArmFix\Backups\<时间戳>\；可 --backup-dir 指定）
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --apply
#    可选：同时写入 docs\UE5\HERO_ARMFIX.md
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --apply --with-docs

# 4) 安装后离线复核（installed 模式）
python Tools\HeroArmFix\verify_hero_armfix.py
python Tools\HeroNext\verify_hero_next.py
```

安装器只写清单中的 7 个文件（+ 可选 docs 1 个），冲突自动拒绝；重复执行幂等；安装完成会打印 `restoreCommand`。

### B. 手动补丁（标准 unified diff）

```powershell
cd E:\Projects\ThreeBody
git apply --check Stage\Characters\HeroArmFix\Patches\01_threebody-hero-next.json.patch
git apply --check Stage\Characters\HeroArmFix\Patches\02_build_hero_next.py.patch
git apply --check Stage\Characters\HeroArmFix\Patches\03_verify_hero_next.py.patch
git apply --check Stage\Characters\HeroArmFix\Patches\04_review_hero_next.py.patch
git apply --check Stage\Characters\HeroArmFix\Patches\05_hero_armfix_tools.patch
git apply Stage\Characters\HeroArmFix\Patches\01_threebody-hero-next.json.patch Stage\Characters\HeroArmFix\Patches\02_build_hero_next.py.patch `
          Stage\Characters\HeroArmFix\Patches\03_verify_hero_next.py.patch Stage\Characters\HeroArmFix\Patches\04_review_hero_next.py.patch `
          Stage\Characters\HeroArmFix\Patches\05_hero_armfix_tools.patch
# 可选：复制 Stage\Characters\HeroArmFix\Docs\HERO_ARMFIX.md 到 docs\UE5\HERO_ARMFIX.md
```

> 若目标文件已被其他会话修改，`git apply` 会失败；请勿强推，保留其改动并人工合并到 JSON 的 `appearance.materials`（保持 `body_slots/hidden_body_slots/head_slots` 为空、`hair_groom.base` 为空）。

---

## 8. 回退方式

- **安装器自动回退（推荐，逐字节校验备份哈希）**：

```powershell
python Tools\HeroArmFix\install_hero_armfix.py --restore-backup Stage\Characters\HeroArmFix\Backups\<时间戳>
# 或从暂存目录执行（未安装 Tools/HeroArmFix 时）：
python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --restore-backup Stage\Characters\HeroArmFix\Backups\<时间戳>
```

  回退会恢复 4 个被覆盖文件的改前字节（含 `docs/UE5/HERO_ARMFIX.md` 若安装过则恢复/删除），删除新增的 `Tools/HeroArmFix/` 3 个文件并只清理因此变空的目录；保留任何无关文件。
- **手动回退**：`git apply -R` 逆序撤销 5 个补丁，或把 `Baseline/` 下 4 个改前文件复制回原位、删除 `Tools/HeroArmFix/`（及可选 `docs/UE5/HERO_ARMFIX.md`），并核对 `Baseline/baseline_hashes.json`。
- 运行时回退：只要恢复 `Content/Data/threebody-hero-next.json` 并重进 PIE，角色即回到修复前材质配置；工具文件可独立保留/恢复。

---

## 9. 离线自测结果（本阶段实际执行）

全部离线，无 UE 进程，不修改现用工程：

1. `verify_hero_armfix.py`（stage 模式）：全部通过；含基线/控制哈希、配置最小 diff、生成器逐字节复现、模拟材质装配 0 覆盖/0 隐藏、C++ 控制文件哈希不变、崩溃姿态 token 全缺失、原生 `AnimationSingleNode` 路径保留、uasset 资产证据（`SK_Guard` 6 槽/空 `LODMaterialMap`、`MI_Guard_Head/Hair/Face_Eyelashes` 参数、`MF_skin_globalAdjustmentsPostBake` 默认值）、旧 PIE 证据对照、5 个补丁在临时 git 仓库逐字节回放、安装器沙箱（预演不写、应用逐字节一致、无关文件不动、备份/幂等/回退/冲突拒绝/`--force` 备份恢复/`--with-docs` 安装与回退）、更新后的 `verify_hero_next.py` 全量通过。最近一次结果与计数见 `Docs/OFFLINE_REPORT.json`。
2. 隔离“安装后模式”沙箱工程（临时目录 + 只读目录联接 `Content/Guard`、`Saved/ResidentReview`）：安装 → `Tools/HeroArmFix/verify_hero_armfix.py`（installed 模式）→ `Tools/HeroNext/verify_hero_next.py`（installed 模式，248 项）→ `install_hero_armfix.py --restore-backup` 全部通过，回退后目标文件与 `Baseline/` 逐字节一致、新增文件/空目录清除、控制标记文件未动。
3. 旧 `verify_hero_next.py` 更新为兼容新材质契约后：stage 引用校验全过；installed 模式沿用原 Stage/Characters/HeroNext 的静态/动画/崩溃路径回归与旧补丁/旧安装器沙箱校验全部通过。

**未执行（须由调度会话在常驻编辑器实测，不得视为已通过）**：
- 重启/进入 PIE 后的真实渲染（肤色、发色、前臂/护臂完整性、阴影下观感）、G 视角切换回归、旧存档/旧 PIE 重入（`HERO_RELEASE` 清理日志）、4GB 显存实测/帧时。本阶段未启动或操作任何 UE 进程，未 Live Coding，未编译，未运行 PIE，未截图。

---

## 10. 合并后实机验收建议（由调度会话执行）

1. 合并前先离线执行 `python Stage\Characters\HeroArmFix\Tools\HeroArmFix\verify_hero_armfix.py` 与 `python Stage\Characters\HeroArmFix\Tools\HeroArmFix\install_hero_armfix.py --dry-run`，确认 7 个目标处于 baseline/already-installed、无冲突。
2. `install_hero_armfix.py --apply [--with-docs]`；再跑 `python Tools\HeroArmFix\verify_hero_armfix.py`（installed 模式）与 `python Tools\HeroNext\verify_hero_next.py`。
3. **无需 Live Coding / 编译**：`ThreeBodyHeroGuardPass.inl` 未改。若常驻编辑器仍有旧 PIE 在运行，先退出 PIE 再重新进入（`Tools/ResidentReview/stop_pie.py` → `start_pie.py`），让 BeginPlay 重新读取新 JSON；不要结束/重启编辑器进程。
4. 在 PIE 中运行更新后的验收：
   `python Tools\HeroNext\review_hero_next.py --expected-pid <PID>`
   重点核对：
   - `Body` 6 个材质均为 `/Game/Guard/Materials/MI_Guard_*` / `M_Transparent`（无 `MID_`），`is_material_section_shown` 6 槽全为 True（槽 4 不隐藏）；
   - `Head` 6 槽均为成品 `MI_Guard_* / MI_eye_*`（无 `MID_`）；双 Groom 材质为 `MI_Guard_Hair`（无 `MID_`）；
   - 日志不再出现 `HERO_HIDDEN_SLOT`、`HERO_MAT target=Body/Head/Hair`（仅保留 `HERO_LOAD_DONE/HERO_BUILD/HERO_STATE/...`，兜帽/皮卷配件仍可有 `HERO_TINT label=Cowl/Scroll*`）；
   - 查看 `02/05/05b/05c` 截图：袖口到手掌连续有前臂护臂；受光正面（05b/05c）脸部为正常肤色、头发深棕；若原始 `02/05` 逆光角度仍偏暗，请以 05b/05c 为准（该角度太阳在角色正面）；如需逆光下更亮，属场景补光/展示机位调整，不在本数据修复范围内。
5. 退出 PIE 后执行 `python Tools\HeroNext\review_hero_next.py --cleanup-log` 检查 `HERO_RELEASE` 与无错误；确认编辑器仍保持常驻。
6. 如需回退：`python Tools\HeroArmFix\install_hero_armfix.py --restore-backup Stage\Characters\HeroArmFix\Backups\<时间戳>`，重进 PIE 并复核恢复。

---

## 11. 取舍、风险与未覆盖项

1. **武器保留**：`SK_Guard` 的槽 4（`MI_Guard_Weapon` / `M_weapon10`）同时包含武器与前臂护臂，且 `LODMaterialMap` 为空、引擎只支持按材质索引隐藏；在不改 `/Game/Guard` 资产、不新增资产的前提下无法只隐藏剑而保留护臂。本修复优先“手臂完整 + 与已验证卫士同材质路径”，因此主角会显示卫士的剑与护臂。若后续必须“不配青铜剑”，需要单独的美术资产工作在 `SK_Guard` 中拆分剑/护臂分段或提供独立材质槽，不在本阶段范围。
2. **行旅者专属衣料配色暂时取消**：Body 4 槽改用成品 MI_Guard_*（原 RT 调色会压暗衣料且多占 16 MiB 显存，并曾与红脸/黄发叠加造成“过暗”观感）。主角外观将与已验证卫士基本一致（另有表情、兜帽/皮卷状态与独立实例）；如后续确需不同配色，请使用真实可验证的 MI/材质实例参数（先只读解析参数默认值语义，再实机验证），不要直接复刻旧的 `Saturation=0.95` 或提亮 `Hair Color` 覆盖。
3. **兜帽/皮卷配件保持原样**：本阶段只修缺臂和过暗，未改 `BuildAccessories`。旧验收截图 `13_head_cover.png` 几乎全黑（疑似兜帽壳体/机位遮挡，仅 `bHeadCovered` 状态触发），属既有配件表现问题，未在本任务内处理，建议另开任务用独立相机复核。
4. **旧评审工具日志失败项**：旧 `summary.json` 中 6 个 FAIL 多为旧评审脚本仅从日志切片读取导致（材质/动画日志行落在切片外），不代表动画逻辑异常；更新后的 `review_hero_next.py` 改为直接检查组件材质/分区可见性。
5. **实机未验证**：本阶段严格未启动/操作 UE，未编译、未 Live Coding、未 PIE、未截图；以上修复的最终视觉效果、4GB 显存/帧时、G 视角与清理日志需按第 10 节实测确认。
