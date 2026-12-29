# 可选独立补丁说明：WorldDirector 火焰渐旺（**非必需**）

Fire 分工的交付**不要求修改 `ChaogeWorldDirector.*` 或 `ChaogeCharacter.*`**，本次也未改这两个文件。
当前“第 3 次点燃”的过渡已由新增 `AChaogeFireFXActor`（16 个内置小球火星 + 1 盏无阴影点光约 1 秒衰减）与 HUD 点燃进度条完成，规则与表现解耦。

如果合并后想让导演层火焰本身也做 1.15 秒的“由小到大”渐入，可在自己的分支按下面最小补丁独立叠加（与 Fire 暂存区无文件冲突，需自行编译验证）：

1. `ChaogeWorldDirector.h` 的 `FFireVisual` 增加：
   ```cpp
   float Growth = 1.0f;   // 0..1，点燃过渡系数
   ```
2. 新增公有方法：
   ```cpp
   void SetFireGrowth(int32 FireIndex, float Growth01);
   ```
   实现：`if (FireVisuals.IsValidIndex(FireIndex)) FireVisuals[FireIndex].Growth = FMath::Clamp(Growth01, 0.0f, 1.0f);`
3. `UpdateVisuals` 的火焰循环中，把 `Fl` 乘以 `FMath::Clamp(F.Growth, 0.05f, 1.0f)`（`FlameOuter/FlameCore` 缩放与 `Light` 强度都乘），仅影响索引 0；其余 21 处火源保持 `Growth = 1.0f` 不变。
4. `SetFireLit` 中：`bLit == true` 且 `FireIndex == 0` 时把 `Growth` 从 0.15f 起步；熄灭时恢复 1.0f。
5. `AChaogeGameMode::UpdateFirePresentation` 每帧追加（`FireState.GetIgniteBlend01()` 在 1.15 秒内从 0 到 1）：
   ```cpp
   if (Director) Director->SetFireGrowth(0, FMath::Lerp(0.15f, 1.0f, FireState.GetIgniteBlend01()));
   ```
   非 0 号火源不受影响；传送不会重置 `IgniteTimer`，因此过渡不会被卡在半途。

注意：不要改动 `SetFireLit` 的可见性与 `IsFireLit(0)` 语义；`AChaogeGameMode::UpdateFirePresentation` 仍会在 `FireState.bLit && !Director->IsFireLit(0)` 时自动补燃，防软锁。
