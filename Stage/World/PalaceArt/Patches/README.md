# Patches — 可复核运行时补丁草稿（未应用到主工程、未编译、未实机）

> 目录仅存在于 `Stage/PalaceArt/Patches/`。**没有修改 `Source/`**；`ThreeBodyWorldDirector.cpp` 与 15 个受保护文件哈希仍与基线一致。  
> 本补丁草稿用于后续由用户调度的官方会话在空闲 UE 中复核/编译/验收；本任务未编译、未运行 UE、未用 MCP。

## 文件

| 文件 | 作用 |
|---|---|
| `01_ThreeBodyPalaceArt.inl` | 无反射、无头文件改动的运行时接入辅助（沿用工程 `*Pass01.inl` 模式）：尝试加载 `/Game/Chaoge/PalaceArt/Meshes/` 下 3 个成品静态网格 + 2 个碰撞网格，按 `placement.json` 变换绑定到 `SceneRoot`；缺任一资产时返回 `false`，自动回退原程序化 `BuildPyramidAndGate()`；在 `UpdateVisuals` 中仅当焦点距 G 洞门 ≤140 m 才显示门/隧道/岩翼，A–B 等处不显示。 |
| `02_ThreeBodyWorldDirector.cpp.patch` | 对 `Source/ThreeBody/ThreeBodyWorldDirector.cpp` 的 4 处最小挂接（+include、BuildWorld 重置、替换 `BuildPyramidAndGate()` 调用为条件 TryBuild、UpdateVisuals 调 Tick）。 |

## 补丁内容（4 处）

1. 在 `#include "ThreeBodyPortraitLight.inl"` 后新增 `#include "ThreeBodyPalaceArt.inl"`。
2. `BuildWorld()` 的重置区新增 `ThreeBodyPalaceArt::ResetDirector(this);`（支持同一 Actor 重复 Build/清理，避免组件残留）。
3. 将 `BuildPyramidAndGate();` 替换为：
   ```cpp
   if (!ThreeBodyPalaceArt::TryBuild(this, SceneRoot))
   {
       BuildPyramidAndGate();
   }
   ```
4. `UpdateVisuals(...)` 开头新增 `ThreeBodyPalaceArt::Tick(this, FocusCm);`。

补丁不新增反射类型/`UCLASS`/`UPROPERTY`，不改 `.h`、`Config/`、`.uproject`、数据文件、巨摆/Fires/路线逻辑；`Fires[14..16]` 等火源灯光继续由原逻辑创建。新碰撞为额外注册的隐藏静态网格组件（需按 `Docs/UE_IMPORT_PLAN.md` 给碰撞资产设 `Use Complex as Simple`），渲染组件本身无碰撞。

## 应用前检查（由调度者在恢复窗口后执行，仅建议）

1. 先按 `Docs/UE_IMPORT_PLAN.md` 完成 `/Game/Chaoge/PalaceArt` 贴图/材质/网格/碰撞资产导入并核对包围盒、LOD 与材质槽；缺任一资产时补丁会回退原程序化实现，但不会闪现新视觉。
2. 确认 `Saved/RecoveryWen/RESTORED.md` 已落盘、`Stage/AssemblyBudget/ASSEMBLY_ACTIVE.flag` 不存在、无其它重内存任务。
3. 复制 `01_ThreeBodyPalaceArt.inl` 到 `Source/ThreeBody/ThreeBodyPalaceArt.inl`；在现有 `ThreeBodyWorldDirector.cpp` 上按补丁改动并做 Live Coding / 编译。
4. 官方 MCP 只读/截图核验：G 点四角/门轴/净空、A–B 不加载显示、F/巨摆/守卫/Fires 回归、4GB 显存/帧耗时；再决定是否保留。

## 本目录已执行的安全验证

- 在 `Stage/PalaceArt/Build/patch_dryrun/` 的临时副本上执行 `git apply --check` 与 `git apply`：**rc=0 通过**，随后删除临时目录；**没有触碰原 `Source/` 文件**（原文件字节数 79,664 未变，受保护哈希复核不变）。
- 未对 `.inl` 做 UE 编译验证（本任务禁止接触 UE）；补丁为**可复核草稿**，存在编译/集成风险，需由用户调度的会话审查后在恢复窗口执行。

## 回滚

1. 撤回补丁 4 处（逆序 `git apply -R Stage/PalaceArt/Patches/02_ThreeBodyWorldDirector.cpp.patch` 或恢复 `baseline_hashes.json` 对应原文件哈希）并删除 `Source/ThreeBody/ThreeBodyPalaceArt.inl`。
2. 删除 `/Game/Chaoge/PalaceArt/` 新导入资产（仅本任务新建路径）。
3. 重新编译/Live Coding；原 `BuildPyramidAndGate()` 与全部既有数据逻辑恢复，无存档/数据结构改动。
