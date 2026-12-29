# Stage/IdleRescue Patches

这里没有可 `git apply` 的 `.uasset` 二进制补丁。真正修复发生在常驻 UE 5.9 编辑器内、仅修改两个新建 GaitStudio 资产：

| 资产 | 修改 | 执行/校验脚本 |
|---|---|---|
| `/Game/Guard/GaitStudio/ABP_GuardGaitSource` | Idle SequencePlayer：`MT_LookAtPOI_test_relaxed_idle_loop` → 原生 `MM_Idle`；保持 Jump/Land/Fall/BlendSpace/ControlRig alpha=0 不变 | `Tools/run_ue_idle_rescue.py --mode apply`（官方 MCP → `Tools/ue_idle_rescue_apply.py`） |
| `/Game/Guard/GaitStudio/BS_GuardGaitStand` | Speed==0 的 9 个样本动画 → 原生 `MM_Idle`；保留 22 样本、方向/速率、其余 13 个 walk/run/sprint 样本、轴、marker sync/index 9 | 同上 |

- `asset_repair_manifest.json`：机器可读的允许修改清单、必须保持不变项、期望回读值与回滚方式，等价于“资产补丁的 diff 规格”。
- `01_runtime_tuning_idle_clip.patch`：**可选、仅元数据**的最小文本差异补丁（`Saved/GaitStudio/runtime_tuning.json` 的 `assets.idle_clip` → `MM_Idle`）。`ThreeBodyHeroGait.inl` 的 `LoadTuning()` 不读取 `assets.*`，所以该补丁不影响运行时行为；帮助后续维护者不误以为 idle 仍来自 MT 片段。
- `expected/runtime_tuning.idle_native.json`：打完上述文本补丁后的期望文件，用于离线校验补丁上下文。
- 为什么不用 ABP 副本：`Source/ThreeBody/ThreeBodyHeroGait.inl` 的 `GaitAbpAssetPath()`/`GaitAbpClassPath()` 硬编码 `/Game/Guard/GaitStudio/ABP_GuardGaitSource`，`runtime_tuning.json` 的 `assets.source_abp_*` 未被 C++ 读取；副本无法在“不改源码、不编译、不重启编辑器”的条件下切换。因此直接修改已新建的 GaitStudio 资产本身。

完整步骤与验收见 `../Docs/IDLE_RESCUE.md`。
