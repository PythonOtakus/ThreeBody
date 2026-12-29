# 集成差异说明（零运行时补丁优先）

## 本阶段的可安全合并差异

- **对现有 `Source/`、`Config/`、`Tools/`、`Content/`、`.uproject`、原有文档：0 字节修改、无统一 diff 需要合并。**
- 本目录的离线准备全部为 `Stage/MotionSourceReview/` 内新增文件；后续可按整个目录审阅/归档或合并入文档库，不会覆盖任何现用文件。
- **没有对二进制原包做任何修改/补丁**；未造存根、未启用插件、未动现有 33 条 `MT_*`。

## 后续 UE 实机阶段的零代码集成路径

现有 `Source/ThreeBody/ThreeBodyHeroGait.inl` 的 `GaitCollectRolePaths()` 已为 `jump_start` / `land` 预留候选对象路径：
- `/Game/Guard/MotionTransfer/Anims/MT_M_Relaxed_Jump_F_Start_Stand_Lfoot`
- `/Game/Guard/MotionTransfer/Anims/MT_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot`

这两个对象目前在 `Content/Guard/MotionTransfer/Anims/` 中**不存在**。后续常驻 UE `apply` 全部通过后，可显式运行：
```
MSR_MODE=promote MSR_RUN_TAG=promote01
```
`ue_rebuild_retarget.py` 用官方 `EditorAssetLibrary.duplicate_asset` 将隔离目录中的两条对应输出复制到上述路径（目标存在则拒绝覆盖），并校验 rootless 标志/通知/曲线。因此：
- **无需修改 C++/ABP/Config** 即可让现有 `PickSequence` 找到这两条 rootless 候选（它只接受 `HasRootMotion()==false`；本工具默认输出的 Jump/Land 正是 rootless）。
- 现有运行时的 Jump/Land overlay 是否启用仍由 `runtime_tuning.json`/运行时调优决定，本阶段**不修改**它；默认开关状态不变。
- `Patches/promotion_map.json` 仅是该两条可选复制的数据清单。

## 其它 14 条与未来接入

- `MSR_M_Relaxed_Stand_Idle_Loop`、`MSR_M_Relaxed_Walk_Loop_F`、`MSR_M_Relaxed_Run_Loop_F`、`MSR_M_Neutral_Crouch_Loop_F`、`MSR_M_Relaxed_Transition_*` 等 rootless 片段在 `/Game/Guard/MotionSourceReview/Anims/` 隔离目录，供后续 GaitStudio/ABP 角色映射或文档授权合并时使用；本阶段不改现有 GaitStudio/ABP 资产。
- 8 条 `preserve_root` 过渡（Start/Stop/Turn/Pivot/CrouchStop）带有真实 root 位移/root yaw，**不能**直接塞进当前拒绝 `HasRootMotion()` 的 `PickSequence` 角色映射；需要后续单独授权的状态机/root-motion 过渡接入或明确的原地播放策略。未提前提供未经实机验证的 C++ 改动，避免引入不可验证的行为差异。

## 建议的合并审查清单（后续）

1. 审阅 `Stage/MotionSourceReview/` 新文件与 `Reports/bundle_verification.json`、`Reports/tools_offline_verification.json`。
2. 在同一常驻 UE 中执行 `preflight → pilot apply → full apply`，审阅 `Reports/resident_*/summary.json` 与逐条 verify。
3. 按需 `promote` 两条 Jump/Land；确认仍无对旧资产的改动（哈希前后一致）。
4. 最后才在独立授权的集成阶段决定：是否以 `MSR_M_Relaxed_Run_Loop_F` 替换派生 `MT_M_Relaxed_Run_Loop_F/_Alt` 的映射，及如何接入 Start/Stop/Turn/Pivot/CrouchTransition。
