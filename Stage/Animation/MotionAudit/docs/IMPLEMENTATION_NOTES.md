# MotionAudit 实现说明（候选，离线未编译/未实机）

## 1. 改动边界与文件

- 修改候选：`Source/ThreeBody/ThreeBodyHeroGuardPass.inl`（由 `ThreeBodyHeroAppearance.cpp` 单次包含的普通 C++ 命名空间实现；不新增反射类型/UPROPERTY/UFUNCTION，不改任何头文件布局）。
- 新增候选：`Content/Data/threebody-hero-motion.json`；**不改** `Content/Data/threebody-hero-next.json`（主工程当前为 HeroArmFix 成品材质/配件/表情配置，基线哈希 `dfb585cc10594286…`）。采用独立配置可避免触碰外观/材质参数及旧数据校验，同时方便后续只改 JSON 替换动作资产。
- 依赖主工程既有 `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/...` 现成资产：
  - `ABP_Unarmed.ABP_Unarmed` / `_C`（390,374 B）
  - `CR_Mannequin_FootIK.CR_Mannequin_FootIK` / `_C`（537,545 B，ControlRig 插件默认启用）
  - `BS_Idle_Walk_Run.BS_Idle_Walk_Run`（52,588 B）
  - `Attack/MM_Attack_01.MM_Attack_01`（757,723 B，仅 `strike` 触发时加载/播放）
  - 上述共新增约 1.658 MiB 序列化体量（不等于显存/运行时内存实测）。

## 2. 数据流（仅 Action 驱动，不碰姿态数学）

```
AThreeBodyCharacter::Tick
  -> UThreeBodyHeroAppearance::Update(...)
    -> UpdateMotionInputs(Dt)            // 仅由速度/朝向计算方向角、阻尼速度（不写骨骼）
    -> 既有 air/crouch/GameMode action/状态机/表情逻辑保留
    -> Key 选择（原 6 序列逻辑保留用于 legacy/日志）
    -> 驱动分派：
       NativeAbp:
         Source (hidden SKM_Quinn_Simple) = ABP_Unarmed_C (native ABP/BlendSpace/Crossfade/FootIK)
         GlobalAnimRateScale = clamp(MotionBlendSpeed / BS_SpeedMax, 1.0, 1.5) 仅超速时
         Body (SK_Guard, ABP_Guard) 仍通过 ParentSkeletalMeshComponent + RTG_Guard 重定向
         Head (SK_Guard_Head) 仍 LeaderPose 跟随 Body；Groom/材质/配件/表情不变
         action: Montage_Stop(old) -> Montage_Play(dynamic montage, DefaultSlot)
       SingleBlendSpace:
         Source->PlayAnimation(BS_Idle_Walk_Run, true)
         GetSingleNodeInstance()->SetBlendSpacePosition(Direction, Speed, 0)
         GetSingleNodeInstance()->SetPlayRate(clamp(speed/SpeedMax,1,1.5))
         空中/动作前缓存 GetCurrentTime() 归一化相位，回地面/动作后 SetPosition 恢复
         空中仍用既有的原生单节点 Jump/Fall/Land 序列（ApplyNativeAnimation）
         action: 原生单节点播动作序列，结束回到 BS 并恢复相位
       Legacy:
         与基线一致：ApplyNativeAnimation(Key, PlayRate, false)
```

- **绝不调用** `FCompactPose`/`FBlendedCurve`/`FAnimationPoseData`/`BlendTwoPosesTogether`/`CopyPoseLocal` 等旧手工姿态链路；不写组件空间姿态；不做程序化蹲伏/动作叠加/腿 IK。
- 隐藏源组件仍 `AlwaysTickPoseAndRefreshBones + bAllowClothActors=false + bDisableClothSimulation=true + bEnableUpdateRateOptimizations=false`；`ApplyVisibility` 仍按显示/隐藏启停 Source tick。Body 布料/阴影、Groom 模拟/投影与所有材质槽逻辑均未改动。

## 3. 关键实现细节

### 3.1 配置解析（`LoadMotionConfig`）
- 读取 `Content/Data/threebody-hero-motion.json`；文件不存在/解析失败/`pass!="HERO_NEXT_MOTION"` 时仅日志并回退 `legacy`，不影响旧功能和 `bCore` 资产校验。
- 解析字段：`driver`、`prefer[]`、`drivers.native_abp.{asset,class,control_rig_asset,control_rig_class,slot}`、`drivers.single_node_blendspace.{asset,direction_axis,speed_axis,direction_min/max,speed_min/max}`、`input.{direction_damp_rate,speed_damp_rate}`、`actions.{pickup,strike,bow,cover}[].{anim,slot,blend_in,blend_out,play_rate}`。
- `actions` 每个 kind 可配置多个候选（未来直接加数组项，运行时按 `ActionCursor[kind]` 轮换）；`slot` 缺省取 `native_abp.slot`（`DefaultSlot`）。
- 所有数值 clamp，防止异常配置放大范围。

### 3.2 异步加载/解析（`RequestLoad` / `OnAsyncLoadComplete`）
- 新增路径仅追加进现有 `FStreamableManager::RequestAsyncLoad` 列表（ABP/CR/BlendSpace/动作序列），不在 `RequestLoad` 同步加载；`OnAsyncLoadComplete` 原异步回调（仍只捕获 `TWeakObjectPtr<UThreeBodyHeroAppearance>`）中 `LoadAsset`/`LoadClass`。
- 加载校验：
  - `ABP_Unarmed` 资产与生成类；`CR_Mannequin_FootIK` 资产与生成类（配置了 CR 时两者都必须成功）；
  - `MotionBlendSpace` 必须是 `UAnimationAsset`（实际为 `UBlendSpace`）；
  - 动作序列加载失败仅 warning 并跳过该候选，不阻塞基础外观。
  - 在加载回调末尾按 `prefer` 选择 `PendingDriver`；失败逐级回退并写 `HERO_MOTION_SKIP`。
- 装配阶段（`TryBuildVisuals`）确认实际驱动：ABP 实例 `IsA(Assets.MotionAbpClass)` 才启用 `NativeAbp`；否则降级 `SingleBlendSpace`/`Legacy` 并记录 `HERO_MOTION_FALLBACK`。

### 3.3 动作 Montage / 重复触发
- 在 `OnAsyncLoadComplete` 用 `UAnimMontage::CreateSlotAnimationAsDynamicMontage(Seq, SlotName, BlendIn, BlendOut, 1.0f, 1)` 为每个动作候选预创建动态 Montage（`GCObjects.AddUnique` 持有，不引入全局缓存）。注意播放速率由 `Anim->Montage_Play(Montage, PlayRate)` 传入。
- 触发时（main Update 原 `HERO_ACTION` 触发处）：`TriggerActionAnim(NewKind, Why, Duration, bAirborne, bRepeatTrigger, TimeSeconds)`：
  - `NativeAbp`：若旧 `ActiveActionMontage` 仍在播，先 `Montage_Stop(blend_out, old)` 再 `Montage_Play(new, rate)`，因此重复触发**不会叠播/卡死**；日志 `HERO_ACTION_ANIM ... repeat=%d rapid=%d montage_len=%.3f` 记录状态。
  - `SingleBlendSpace`：先缓存 BS 相位，`PlayAnimation(Seq,false)` + `SetPlayRate`，计时 `seqLen/playRate` 结束回到 BS 并恢复相位；空中触发不覆盖空中姿态。
  - `Legacy`：保持原行为（仅状态/日志/表情，不播动作序列）。
  - 找不到候选：保持原 `HERO_ACTION` 状态/计时/表情，不崩不伪造。
- `ResetState`（传送/退出飞行等）会 `StopActionAnim`、清空相位/方向/动作计时与轮换游标并恢复 `GlobalAnimRateScale=1`；`Shutdown` 清空 `ActiveActionMontage` 和驱动状态后再 `GCObjects.Reset()`/清空资产，避免悬空引用。

### 3.4 相位与平滑

| 路径 | 平滑/相位机制 | 边界 |
|---|---|---|
| `NativeAbp` 地面 | 原生 2D BlendSpace 27 样本 + 原生状态机 crossfade（0.1/0.15/0.3/0.4/0.5s）+ Idle↔WalkRun 混合 | 依赖 ABP_Unarmed/ControlRig 真实加载/eval；冲刺用 `GlobalAnimRateScale` 补偿待实测 |
| `NativeAbp` 跳跃/落地 | 原生状态机 Jump→Fall→Land→Locomotion crossfade | 无独立 turn/start/stop/crouch 状态 |
| `SingleBlendSpace` 地面 | 原生 BlendSpace 27 样本；方向/速度按 JSON 阻尼（默认 14/10），`SetBlendSpacePosition` 每帧设轴值；冲刺 `SetPlayRate` 1..1.5 | 无状态机 crossfade；起停/转向依赖 BS 权重插值（待实测） |
| `SingleBlendSpace` 空中/动作返回 | 缓存 BS `GetCurrentTime()` 归一化相位，`SetPosition(phase,false)` 恢复；Jump/Fall/Land 仍单节点硬切（原路径） | 单节点不支持原生 crossfade；仅作 ABP 不可用回退 |
| `Legacy` | 与基线完全一致 | 单节点硬切 |

### 3.5 兼容旧离线检查的保留项
- 保留 `ApplyNativeAnimation` 原函数与完全相同的 `HERO_ANIM key=%s anim=%s loop=%d rate=%.2f length=%.2fs` 日志格式；保留 `HERO_CALIB ... mode=fallback_native`。
- `NativeAbp`/`SingleBlendSpace` 首次初始化也输出 `HERO_ANIM key=idle`（及 `key=bs`）日志并新增 `HERO_MOTION`，使既有 review 脚本的日志关键字仍可匹配；但**原生 ABP 模式下 Source 的 `AnimInstance` 是 ABP_Unarmed 而非 `AnimSingleNodeInstance`**，旧检查若硬编码实例类需按新日志/行为调整。
- 旧 `Stage/Characters/HeroNext/Tools/HeroNext/verify_hero_next.py` 针对旧 Stage 的配置/补丁（22 引用）仍不会被本包改动；本包新配置为独立文件。`Tools/verify_ue_static.py` 未在本阶段运行；合并后由调度会话验证。

## 4. 风险与待实机确认清单

1. **ABP_Unarmed 在隐藏 Source 上的实际行为**：`TryGetPawnOwner`/CharacterMovement 读取、`CalculateDirection`、ControlRig FootIK 在 `SKM_Quinn_Simple` 上的兼容与开销；如 FootIK 报错或 CPU 过高，可把 `driver` 改为 `single_node_blendspace`（只改 JSON 无需重编译）。
2. **Attack Montage 根运动/位移**：`MM_Attack_01` 注册表 `bEnableRootMotion=True`；动态 Montage 在隐藏 Source 播放时需实测角色/相机是否漂移（`measure_motion.py` 会记录 hero 位置/动作日志；如异常可清空 `actions.strike` 或换候选）。
3. **冲刺 overdrive**：810 cm/s > BS SpeedMax 600；`GlobalAnimRateScale`/`SetPlayRate` clamp 1.0–1.5（810→1.35）为假设性补偿，须实机测足滑与步频。
4. **单节点回退相位恢复**：`SetPosition` 归一化相位对 BS 的语义来自引擎 `GetLength()` 返回 1.0f + `SetBlendSpacePosition`；需 PIE 验证无跳变/相位反向。
5. **ABP_Unarmed 源工程遗留预览路径字符串**：包内存在 `SK_MenpaiA_NandiziA` 等旧预览名字符串但非 `/Game` Package 依赖（包依赖 7 个全部存在）；需实机看加载日志是否有无关告警。
6. **未验证编译**：本阶段禁止 UBT/Live Coding；仅按 UE 5.9 本机头文件核对 API 签名，需在常驻编辑器 Live Coding 编译时才最终确认。

## 5. 后续补动作候选（不改 C++）

- 新动作包安装后：把新 BlendSpace/ABP 路径填进 `drivers` 或 `prefer`；把新动作序列按 kind 加入 `actions`（可多条轮换）并设置 `slot`/`blend_in`/`blend_out`/`play_rate`。
- 若新序列为不同骨架，需先用 UE 原生 IK Rig/Retargeter 产出与 `SK_Mannequin` 或 `SKEL_Guard` 兼容资产，本实现不接受手工姿态混合。
- 新增 crouch/turn 等状态需要新的现成 ABP/状态机资产或扩展驱动实现；当前不伪造。
