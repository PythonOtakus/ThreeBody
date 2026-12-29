# ThreeBody 制作目录

这里保存资产制作过程、离线规则、工具和导入记录。运行时资源放在项目根目录的 Content，UnrealSharp 监视 Script。

| 目录 | 用途 | 原目录 |
| --- | --- | --- |
| [Characters](./Characters/) | 人物、衣装、面部与造型 | AssemblyBudget、BoGarmentFit、CourtCast、ElderGarments、ElderSkinRescue、Hero、HeroArmFix、HeroNext、PortraitLight、Wardrobe、WenwangCast |
| [Animation](./Animation/) | 步态、重定向、布料运动与动作检查 | CompanionFlow、ContactMotion、GaitStudio、HemDynamics、IdleRescue、MotionAudit、MotionSourceReview、MotionTransfer、SkirtAudit、StridePhase |
| [World](./World/) | 地形、场景、美术与环境材质 | ChaogeHall、Land、OpeningArt、OpeningLand、PalaceArt、PendulumArt、Surface、SurfaceNext、ValleyArt |
| [Gameplay](./Gameplay/) | 冒险流程与营火原型 | AdventureNext、Fire |
| [Interface](./Interface/) | 界面设计与 HUD | HUDNext、UI |
| [CSharp](./CSharp/) | .NET SDK、离线规则库、测试与 UnrealSharp 部署 | 保留原位置 |
| [Fab](./Fab/) | Fab 下载、样例项目和导入清单 | 保留原位置 |

查旧路径时，在 Stage 与原目录名之间插入表中对应的目录。例如原来的 Stage/Hero 现在是 [Stage/Characters/Hero](./Characters/Hero/)。历史日志保留当时的路径。

## 修改规则

维护[离线规则](./CSharp/Source/ThreeBodyFireRules/)时，同步同名文件到[运行目录](../Script/FireRules/)。仅编辑运行目录会在下一次部署时丢失修改。测试项目使用离线规则，PIE 使用运行目录。详见[迁移记录](../docs/UE5/MANAGED_MIGRATION.md)。
