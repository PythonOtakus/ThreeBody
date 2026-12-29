# MotionAudit 离线审计与实现报告（Stage/Animation/MotionAudit）

- 时间：2026-12-22 13:16:38；范围：仅离线读取工程/本地引擎模板/`Saved/ResidentReview`，候选仅写入 `Stage/Animation/MotionAudit/`。
- **未启动或操作 UE、未使用 UE MCP、未编译、未运行 PIE、未修改现用 Source/Content/Script/Config/Tools，未触碰其他会话。**
- 结论边界：全部资产/配置/历史记录为真实离线数据；实机自然度（足锁/滑步/跳帧/转向/重复触发）**尚未实测**，需后续调度常驻编辑器 PIE 运行 `Tools/MotionAudit/measure_motion.py`。

## 1. 现用资产盘点（/Game/Guard Demo）
- 动画序列总数：**26**，总序列化大小 14,947,893 B，骨架：`SK_Mannequin`。
- 分类计数：`attack`=4，`dash`=1，`fall_loop`=1，`idle`=1，`jog`=8，`jump`=1，`land`=1，`walk`=8，`walljump`=1
- 性别/来源：男 `MM_*` 10 条（Manny FBX），女 `MF_*` 16 条（Feminine FBX）；共用 `SK_Mannequin`。
- 覆盖：idle=1；walk_directions=8；jog_directions=8；jump_fall_land=3；attacks=4；dash_walljump=2；start_stop_turn=0；crouch=0；pickup_interact_bow_cover=0
- **缺失**：
  - `turn_in_place`：no separate turn/pivot sequence in project animation set
  - `start_stop_transition`：no start/stop transition sequence; ABP Idle<->WalkRun crossfades only
  - `crouch`：no crouch/sneak sequence; capsule+state fallback retained
  - `interaction_actions`：no pickup/bow/cover/interact sequence; only strike maps to MM_Attack_01

| 序列 | 长度 s | 帧@fps | 循环属性 | 根运动 | 来源/体型 |
|---|---:|---:|---|---|---|
| `MM_Attack_01` | 1.0 | 30@30.00 | None | True | male_source(MM/Manny) |
| `MM_Attack_02` | 1.0 | 30@30.00 | None | True | male_source(MM/Manny) |
| `MM_Attack_03` | 1.666667 | 50@30.00 | None | True | male_source(MM/Manny) |
| `MM_ChargedAttack` | 1.833333 | 55@30.00 | None | True | male_source(MM/Manny) |
| `MF_Unarmed_Jog_Bwd` | 1.5 | 45@30.00 | None | True | female_source(MF/Quinn) |
| `MF_Unarmed_Jog_Bwd_Left` | 1.5 | 45@30.00 | None | True | female_source(MF/Quinn) |
| `MF_Unarmed_Jog_Bwd_Right` | 1.5 | 45@30.00 | None | True | female_source(MF/Quinn) |
| `MF_Unarmed_Jog_Fwd` | 1.766667 | 53@30.00 | None | False | female_source(MF/Quinn) |
| `MF_Unarmed_Jog_Fwd_Left` | 1.766667 | 53@30.00 | None | True | female_source(MF/Quinn) |
| `MF_Unarmed_Jog_Fwd_Right` | 1.766667 | 53@30.00 | None | True | female_source(MF/Quinn) |
| `MF_Unarmed_Jog_Left` | 1.533333 | 46@30.00 | None | True | female_source(MF/Quinn) |
| `MF_Unarmed_Jog_Right` | 1.733333 | 52@30.00 | None | True | female_source(MF/Quinn) |
| `MM_Dash` | 0.966667 | 29@30.00 | None | True | male_source(MM/Manny) |
| `MM_Fall_Loop` | 3.0 | 90@30.00 | None | False | male_source(MM/Manny) |
| `MM_Jump` | 0.866667 | 26@30.00 | None | False | male_source(MM/Manny) |
| `MM_Land` | 0.866667 | 26@30.00 | None | False | male_source(MM/Manny) |
| `MM_WallJump` | 0.466667 | 14@30.00 | None | False | male_source(MM/Manny) |
| `MM_Idle` | 7.566667 | 227@30.00 | None | False | male_source(MM/Manny) |
| `MF_Unarmed_Walk_Bwd` | 2.133333 | 64@30.00 | True | False | female_source(MF/Quinn) |
| `MF_Unarmed_Walk_Bwd_Left` | 2.133333 | 64@30.00 | True | True | female_source(MF/Quinn) |
| `MF_Unarmed_Walk_Bwd_Right` | 2.133333 | 64@30.00 | True | True | female_source(MF/Quinn) |
| `MF_Unarmed_Walk_Fwd` | 1.5 | 45@30.00 | True | True | female_source(MF/Quinn) |
| `MF_Unarmed_Walk_Fwd_Left` | 1.5 | 45@30.00 | True | True | female_source(MF/Quinn) |
| `MF_Unarmed_Walk_Fwd_Right` | 1.5 | 45@30.00 | True | True | female_source(MF/Quinn) |
| `MF_Unarmed_Walk_Left` | 1.533333 | 46@30.00 | True | True | female_source(MF/Quinn) |
| `MF_Unarmed_Walk_Right` | 1.533333 | 46@30.00 | True | True | female_source(MF/Quinn) |

## 2. 现成原生 BlendSpace：`BS_Idle_Walk_Run`
- 轴顺序 **['Direction', 'Speed']**；Direction [-180.0, 180.0]°，Speed 0..600.0 cm/s；样本 **27**（17 条唯一动画），RateScale=[1.0]。
- 方向覆盖：[-180.0, -135.0, -90.0, -45.0, 0.0, 45.0, 90.0, 135.0, 180.0]；速度覆盖：[0.0, 300.0, 600.0]。
- 全部样本动画文件存在：True；BS 样本由 9 个 MM_Idle 角度样本 + 8 方向 MF_Unarmed_Walk + 8 方向 MF_Unarmed_Jog 组成；Walk/Jog 元数据来自 Feminine FBX，Idle/Jump/Land/Attack 来自 Manny FBX，共用 SK_Mannequin 骨架。
- 角色实际速度：MaxWalk=435.0，Sprint=810.0，Crouch=230.0；**冲刺 810 > 轴上限 600**，候选实现对 ABP 用 `GlobalAnimRateScale`、对单节点用 `SetPlayRate` 做 `clamp(speed/600, 1.0, 1.5)` 补偿（待 PIE 验证）。

## 3. 现成原生 ABP / ControlRig / 重定向链
- `ABP_Unarmed`：390,374 B；骨架 `['SK_Mannequin']`；引用动画 ['MM_Fall_Loop', 'MM_Idle', 'MM_Jump', 'MM_Land']，BlendSpace ['BS_Idle_Walk_Run']。
- CDO 中 `DefaultSlot` 命中：**True**（CDO `Default__ABP_Unarmed_C` 偏移 26138）；图节点 token：['AnimGraphNode_BlendSpacePlayer', 'AnimGraphNode_ControlRig', 'AnimGraphNode_Slot', 'AnimGraphNode_StateMachine', 'AnimStateTransitionNode', 'BS_Idle_Walk_Run', 'MM_Idle', 'MM_Jump', 'MM_Fall_Loop', 'MM_Land', 'CR_Mannequin_FootIK', 'DefaultSlot', 'CalculateDirection']。
- 状态机 transition 数：8，crossfade：[0.1, 0.15, 0.3, 0.3, 0.4, 0.4, 0.5] 秒（原生平滑过渡）。
- `CR_Mannequin_FootIK`：537,545 B，依赖缺失=[]，ControlRig 插件默认启用=True。
- 包依赖缺失：[]；重定向链：hidden Source(SKM_Quinn_Simple) -> ABP_Unarmed/legacy single-node pose -> Body ABP_Guard RetargetPoseFromMesh(ParentSkeletalMeshComponent + RTG_Guard/IK_Guard) -> SK_Guard; Head leader-posed to Body。

## 4. 候选实现与配置（保持最小合并面）
- 仅修改 `Source/ThreeBody/ThreeBodyHeroGuardPass.inl`，新增 `Content/Data/threebody-hero-motion.json`；**不改** `threebody-hero-next.json`、`ThreeBodyHeroAppearance.cpp/.h`、`ThreeBodyCharacter.*`、材质/外观/表情/布料/灯光/输入/Config/uproject。
- 配置：`Stage/Animation/MotionAudit/Candidate/Content/Data/threebody-hero-motion.json`（3008 B，sha256 `b54e0079d336769f…`），校验有效=True，warnings=[]。
- 驱动优先级：`['native_abp', 'single_node_blendspace', 'legacy']`；新增依赖文件 4 个，序列化体量 +1,738,230 B（1.658 MiB；未实测显存/内存/帧时）。
- 动作映射：`strike -> MM_Attack_01` 经原生 `UAnimMontage::CreateSlotAnimationAsDynamicMontage` + `DefaultSlot`（native_abp），单节点回退直接单序列；`pickup/bow/cover` 当前无匹配现成动作，保留原任务状态/计时/表情并留空候选数组。
- 回退顺序：`native_abp` → `single_node_blendspace`（`BS_Idle_Walk_Run` + 相位恢复 + 冲刺播放率）→ `legacy`（原 6 序列单节点）。
- 约束：无新 UCLASS/USTRUCT/UPROPERTY/UFUNCTION、无反射/头文件布局变更、无全局静态缓存；无手工姿态采样/混合/IK（旧崩溃模式全部禁用）。

## 5. 本地引擎模板实际动画资产（只读）
- 模板资源根：`E:\DevTools\UE_5.9\Templates\TemplateResources`；分类计数：{'Unarmed/anim_bp': 1, 'Unarmed/blendspace': 1, 'Unarmed/idle': 1, 'Unarmed/attack': 4, 'Unarmed/jog': 8, 'Unarmed/dash': 1, 'Unarmed/fall_loop': 1, 'Unarmed/jump': 1, 'Unarmed/land': 1, 'Unarmed/walljump': 1, 'Unarmed/walk': 8, 'ThirdPersonTemplateAnimations': 19}；其他模板动画目录：{'High/Characters/Content/Mannequins/Anims/Pistol': 29, 'High/Characters/Content/Mannequins/Anims/Rifle': 39, 'Standard/Variant_Combat/Content/Anims': 6, 'Standard/Variant_Platforming/Content/Anims': 3, 'Standard/Variant_Shooter/Content/Anims': 7}。
- 模板仅为引擎安装目录资源，**未挂载为工程 `/Game` 资产**，当前补丁不引用、不复制。
- 已解析模板样例：
  - `High/Characters/Content/Mannequins/Anims/Unarmed/MM_Idle.uasset`：AnimSequence / len=7.566667 / skeleton=SK_Mannequin / axes=[] / samples=None
  - `High/Characters/Content/Mannequins/Anims/Unarmed/Walk/MF_Unarmed_Walk_Fwd.uasset`：AnimSequence / len=1.5 / skeleton=SK_Mannequin / axes=[] / samples=None
  - `High/Characters/Content/Mannequins/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd.uasset`：AnimSequence / len=1.766667 / skeleton=SK_Mannequin / axes=[] / samples=None
  - `High/Characters/Content/Mannequins/Anims/Unarmed/Jump/MM_Jump.uasset`：AnimSequence / len=0.866667 / skeleton=SK_Mannequin / axes=[] / samples=None
  - `High/Characters/Content/Mannequins/Anims/Unarmed/Jump/MM_Fall_Loop.uasset`：AnimSequence / len=3.0 / skeleton=SK_Mannequin / axes=[] / samples=None
  - `High/Characters/Content/Mannequins/Anims/Unarmed/Jump/MM_Land.uasset`：AnimSequence / len=0.866667 / skeleton=SK_Mannequin / axes=[] / samples=None
  - `High/Mannequin/Content/Animations/ThirdPerson_IdleRun_2D.uasset`：unparsed / len=None / skeleton=None / axes=[] / samples=None
  - `High/Mannequin/Content/Animations/ThirdPerson_WalkRun_1D.uasset`：unparsed / len=None / skeleton=None / axes=[] / samples=None
  - `High/Mannequin/Content/Animations/ThirdPersonIdle.uasset`：unparsed / len=None / skeleton=None / axes=[] / samples=None
  - `High/Mannequin/Content/Animations/ThirdPersonWalk.uasset`：unparsed / len=None / skeleton=None / axes=[] / samples=None
  - `High/Mannequin/Content/Animations/ThirdPersonRun.uasset`：unparsed / len=None / skeleton=None / axes=[] / samples=None
  - `High/Mannequin/Content/Animations/ThirdPersonJump_Start.uasset`：unparsed / len=None / skeleton=None / axes=[] / samples=None
  - `High/Mannequin/Content/Animations/ThirdPersonJump_Loop.uasset`：unparsed / len=None / skeleton=None / axes=[] / samples=None
  - `High/Mannequin/Content/Animations/ThirdPersonJump_End.uasset`：unparsed / len=None / skeleton=None / axes=[] / samples=None
- 模板中存在 Jump Start/Loop/End、Walk/Run 1D/2D、Pistol/Rifle 动作等，但按文件名未见 crouch/pickup/bow/cover/turn-in-place 专属序列。

## 6. Saved/ResidentReview 库清单与可兼容候选
- `fab_pass01_library/all_items.json`：92 项；Stage Fab 缓存：count=91；Content 顶层目录：['Chaoge', 'Collections', 'Data', 'Developers', 'Guard', 'Iceland_Environment', 'MS', 'Vefects', '__ExternalActors__', '__ExternalObjects__']。
- **Game Animation Sample** / Epic Games / type=tutorials-examples / owned=True / acquiredVia=acquired / installable=False / UE=['UE_5.4', 'UE_5.5', 'UE_5.6', 'UE_5.7', 'UE_5.8', 'UE_5.9'] / licenses=['personal']
  - 不可直接安装原因：Its Unreal Engine format is a complete project, which is created as a new project rather than added to this one.
- **Free Animations Pack** / SoerGame / type=animation / owned=True / acquiredVia=acquired / installable=True / UE=['UE_5.3', 'UE_5.4', 'UE_5.5', 'UE_5.6', 'UE_5.7', 'UE_5.8', 'UE_5.9'] / licenses=['personal']
  - tags：['Character', 'Female', 'Fight', 'Fighting', 'Magic', 'Male', 'Mannequin', 'Motioncapture', 'Animation']
- 候选#1 **Free Animations Pack**：owned=true/acquiredVia=acquired; listingType=animation; tags include Motioncapture/Female/Male/Mannequin/Animation; UE_5.3..5.9; installable via UE_5.9 asset_pack; personal license; description names selected animations from Female/Fighting/Social/etc packs；阻碍：not installed in project Content (only library metadata present); installation/import must be scheduled by user; then retarget to SK_Mannequin/SKEL_Guard and audit actual sequence names (cannot claim which moves it contains from listing tags alone)
- 候选#2 **Game Animation Sample**：owned=true/acquired=true; UE_5.4..5.8/5.9 listed; large Epic locomotion sample；阻碍：distributionMethod=complete_project, installable=false (complete project not directly addable to this project); would need separate project/export/retarget with user approval
- 候选#3 **Current /Game/Guard Demo Unarmed set (already present)**：26 SK_Mannequin AnimSequences + BS_Idle_Walk_Run 2D 27 samples + ABP_Unarmed state machine + CR_Mannequin_FootIK, all offline-verified on disk, zero new download; male MM_* idle/jump/land/attack and female MF_* walk/jog sources share SK_Mannequin；阻碍：no turn-in-place/start-stop/crouch/pickup/bow/cover sequences; not explicitly tagged mocap in uasset registry (Epic UE5 demo templates; provenance not re-verified as captured mocap); mixed male idle + female locomotion source shapes before retarget
- 当前项目 `Content` 未发现已安装的 Free Animations Pack / Game Animation Sample 内容；本阶段不能声称这些候选包内具体动作已可用。

## 7. 历史实机记录审计（只读，不沿用过去姿态断言）
- `hero_next_20261222_061640`：passed=37 failed=6 result=FAIL；失败项：['Traveler variant mounted (Head/Hair material overrides + hidden Weapon + fade tint logs)', 'Head morph setup resolved=8/8', 'Calibration and async load logs present', 'Native single-node source animation active', 'Jump/fall/land states logged', 'Expression blink morph evidence logged']；
  - 记录速度：{'walk': {'speed2D': 181.93, 'isFalling': False, 'capsuleHalfHeight': 88.0}, 'jog_run': {'speed2D': 383.6, 'isFalling': False, 'capsuleHalfHeight': 88.0}, 'jump_air': {'speed2D': 0.0, 'isFalling': True, 'capsuleHalfHeight': 88.0}, 'fall_air': {'speed2D': 0.0, 'isFalling': False, 'capsuleHalfHeight': 88.0}, 'crouch': {'speed2D': 0.0, 'isFalling': False, 'capsuleHalfHeight': 40.0}}
- `hero_armfix_20261222_081150`：passed=41 failed=4 result=FAIL；失败项：['Head morph setup resolved=8/8', 'Calibration and async load logs present', 'Native single-node source animation active', 'Expression blink morph evidence logged']；
  - 记录速度：{'walk': {'speed2D': 181.93, 'isFalling': False, 'capsuleHalfHeight': 88.0}, 'jog_run': {'speed2D': 383.6, 'isFalling': False, 'capsuleHalfHeight': 88.0}, 'jump_air': {'speed2D': 0.0, 'isFalling': True, 'capsuleHalfHeight': 88.0}, 'fall_air': {'speed2D': 0.0, 'isFalling': False, 'capsuleHalfHeight': 88.0}, 'crouch': {'speed2D': 0.0, 'isFalling': False, 'capsuleHalfHeight': 40.0}}
- `guard_pass01_20261222_025554`：passed=54 failed=0 result=PASS；失败项：[]；
  - **弱/无效断言**：[{'name': 'retargeted pose differs across walk vs attack', 'detail': [32.86, 32.86], 'why': 'both reported values are identical; assertion text does not prove differing poses'}]
- `guard_pass01_20261222_042914`：passed=55 failed=0 result=PASS；失败项：[]；
  - **弱/无效断言**：[{'name': 'retargeted pose differs across walk vs attack', 'detail': [33.33, 33.33], 'why': 'both reported values are identical; assertion text does not prove differing poses'}]
- `GuardPass01` 仅单节点固定速率 `PlayAnimation`、Attack loop=true，无 BlendSpace/无相位匹配/无多帧足锁或滑步量化；历史 `retargeted pose differs ... [x, x]` 等值断言不可作为差异证据。
- `HERO_NEXT_FIX.md` 明确上一轮无 UE/PIE 验收；本阶段同样未实机。

## 8. 兼容性与风险
- `SKM_Quinn_Simple`（SkeletalMesh）：compatible=True；hidden retarget Source
- `SKM_Manny_Simple`（SkeletalMesh fallback）：compatible=True；loaded only if primary invalid
- `26 Guard Demo AnimSequences`（AnimSequence）：compatible=True；all share source skeleton
- `BS_Idle_Walk_Run`（BlendSpace 2D）：compatible=True；27 samples / 17 unique animations
- `ABP_Unarmed`（AnimBlueprint）：compatible=True；state machine + DefaultSlot + FootIK ControlRig
- `CR_Mannequin_FootIK`（ControlRig Blueprint）：compatible=True；PBIK/foot traces; optional via driver=config
- `MM_Attack_01 (strike candidate)`（AnimSequence）：compatible=True；dynamic montage on DefaultSlot; root motion True needs PIE drift check
- `ABP_Guard / RTG_Guard / IK_Guard`（Retarget chain）：compatible=True；unchanged; ParentSkeletalMeshComponent reads Source pose
- `SK_Guard + SK_Guard_Head + Grooms + materials`（Appearance）：compatible=True；untouched by this patch
- **待 PIE 验证项**：ABP_Unarmed 在隐藏 Source（SKM_Quinn_Simple）上的驱动/重定向、ControlRig FootIK 行为与开销、Attack montage root motion 是否引起位移、冲刺 810 的 overdrive 补偿、单节点回退 `SetBlendSpacePosition` 轴输入与 `SetPosition` 相位恢复、重复触发 Montage 停止/重播、全部材质/布料/表情不受影响。
