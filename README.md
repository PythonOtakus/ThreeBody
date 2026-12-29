# 三体 · 朝歌之路

UE5 工程位于仓库根目录，网页原型独立保存在 [Web/](Web/README.md)。Git 保存源码、配置、工具、文档和小型数据。**克隆后需另行恢复本地资产，才能完整运行游戏或网页原型。**

## 从克隆到运行

1. 按 [资产说明](Manifests/README.md) 从有权使用的副本恢复资源，保留仓库相对路径。素材出处见 [Fab 记录](ASSET_MANIFEST.json) 与 [署名](CREDITS.md)。
2. 在仓库根目录用 PowerShell 7 运行 `./Tools/AssetInventory.ps1 -Scope Content` 检查 UE 内容，或省略参数核对全部资产。
3. UE 使用 5.9 和 UnrealSharp。首次纯构建用 `./Tools/build_ue.ps1`，编辑器入口为 `./Tools/OpenEditor.ps1`。日常复用常驻编辑器，在 Selected Viewport 内试玩。参见 [工作约定](AGENTS.md) 和 [低配说明](docs/UE5/LowSpec.md)。
4. 网页版恢复 Web 资源后打开 [Web/index.html](Web/index.html)。网页工具在 Web 目录执行，见 [工具说明](Web/tools/README.md)。

## 目录

| 路径 | 用途 |
|---|---|
| [ThreeBody.uproject](ThreeBody.uproject)、[Config/](Config/)、[Source/](Source/) | UE 项目入口、默认配置、C++ 模块 |
| [Script/](Script/)、[Plugins/UnrealSharp/](Plugins/UnrealSharp/) | C# 玩法源码与 UnrealSharp 插件源码 |
| [Content/Data/](Content/Data/) | 运行时数据。大文件和其他 Content 资源按清单恢复 |
| [Stage/](Stage/) | 按领域组织的制作管线、导出脚本、素材来源与阶段记录 |
| [Tools/](Tools/) | 编辑器、构建、导出、校验和实机验收工具 |
| [Manifests/](Manifests/README.md) | Git 外部资源的 SHA-256、字节数与相对路径 |
| [docs/UE5/](docs/UE5/) | UE 策划、技术说明与验收记录 |
| [Web/](Web/README.md) | 独立网页原型、网页文档与工具 |

本机构建输出、缓存、备份和私人参考资料不随仓库分发。工程扫描路径保持不变。不要拿 Web 原始地形导出直接覆盖 UE 已后处理的高度图。

## 常用文档

- [制作路线图](docs/UE5/THREEBODY_ROADMAP.md) · [冻原地编](docs/UE5/CG_FROST_PLAIN.md) · [GM 快速验收](docs/UE5/GM.md)
- [数据格式](docs/UE5/DATA_FORMAT.md) · [冒烟说明](docs/UE5/SmokeTest.md) · [C# 迁移](docs/UE5/MANAGED_MIGRATION.md)
- [网页策划案](Web/docs/朝歌之路-箱庭式动作冒险策划案.md) · [地图说明](Web/docs/朝歌地图-实现说明.md) · [演出回放](Web/docs/演出回放.html)
- [目录迁移记录](Tools/Relocate/MIGRATION_RESULT.md) · [UE 早期交付记录](docs/UE5/MIGRATION_HISTORY.md) · [许可证](LICENSE)
