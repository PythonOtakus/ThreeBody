# ThreeBody 工作约定（用户要求持久化）

## 常驻编辑器优先

- **仅使用同一个常驻 UE 编辑器**，严禁频繁弹出独立游戏窗口或每次重启编辑器。
- 编辑器入口固定为 `Tools/OpenEditor.ps1`（不要修改该脚本）。
- 试玩首选 **编辑器内 Selected Viewport PIE**；C++ 改动在适用时优先使用 **Live Coding**。
- **必要时可重启或恢复编辑器，无需再次请示**。重启前核对保存状态、可用内存和现有实例，保留用户未保存的工作。仍只用上述固定入口，不强杀或清理已有的 `UnrealEditor` 进程。

## 独立启动保护（默认禁止）

- 所有独立游戏 / 冒烟的实际启动必须**显式附加 `-AllowStandalone`** 开关；默认不启动任何独立进程：
  - `Tools/SmokeTest.ps1`：非 `-DryRun` 实际冒烟必须带 `-AllowStandalone`。
  - `Tools/LowSpec.ps1`：`-Mode Run` 与 `-Mode BuildRun` 必须带 `-AllowStandalone`；默认 `Mode=BuildRun` 在缺少该开关时直接拦截，不构建、不启动。
  - `Tools/build_ue.ps1`：`-Run` 必须带 `-AllowStandalone`。
- **用户未另行明确要求时，不要使用 `-AllowStandalone`**。
- 保护不影响：
  - `-DryRun`（`Tools/SmokeTest.ps1 -DryRun`、`Tools/LowSpec.ps1 -DryRun`）；
  - 显式纯构建（`Tools/LowSpec.ps1 -Mode Build`、`Tools/build_ue.ps1` 不带 `-Run`）。
- 未带 `-AllowStandalone` 被拦截时退出码为 `10`，且不创建目录、不构建、不启动进程。

## 改动边界与验证

- 不修改 `Tools/OpenEditor.ps1`、`Source/` 源码、`Config/` 或 `.uproject` 项目配置（除非用户明确要求）。
- 验证脚本改动时只用**只读 PowerShell 语法解析**（如 `[System.Management.Automation.Language.Parser]::ParseFile`），不要运行构建、测试或打开任何窗口。

## OpenCode 任务拆分与审美验收

- 给 OpenCode 安排任务时，拆成可独立验收的小任务。每次只交付一个明确目标，说明改动范围和验收标准。
- 由 Codex 负责审美把控和最终验收。涉及画面或动作时，对照策划案和参考图检查实机效果，发现问题后拆成具体的小任务交给 OpenCode 逐项修正。

## 模型、动画和特效的素材优先顺序

- 模型、动画、特效优先在 Fab 查找可用成品，先核对已入库和已下载的素材，再查 Fab 商店。合适的免费资源可直接入库下载，付费和新条款由用户处理。
- 找不到合适的模型时，先从 Fab 或 `E:\Projects\ASSETMCP` 获取现成纹理，再使用 `E:\Blender` 建模和制作贴图。不得用纯代码拼接的低模代替成品。
- 找不到直接匹配的动画时，寻找其他可用角色的现成动画，通过骨骼重定向适配目标角色。优先复用已有绑定、动画蓝图和动作资源，避免用逐帧硬摆骨骼代替真实动作。
- 特效优先复用 Fab 和 UE 生态已有的 Niagara 系统、材质及纹理，结合场景调整。交付时说明实际采用的资产、适配情况和验证结果。

## 功能交付与 GM 快速验收

- 每次实现或修复游戏功能后，在交付回复中给出可直接复制的 GM 指令、对应的面板入口、必要前置条件、操作步骤和预期现象，方便用户快速验收。涉及场景、角色或交互时优先给出直达验收位置的传送指令。
- 新增验收点时同步维护 GM 面板、指令帮助和验收文档。注明如何返回或恢复改动过的测试状态，区分已实测和未验证的内容。没有可用指令时说明原因和最短替代路径，不编造指令。
