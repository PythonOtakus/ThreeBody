using UnrealBuildTool;

public class ThreeBody : ModuleRules
{
	public ThreeBody(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		// 迁移修复：UBT 仅默认加入 Source/，而 Generated/ThreeBodyWorldData.cpp 使用 "Generated/ThreeBodyWorldData.h"。
		// 将模块目录加入私有包含路径，保证从 Generated 子目录内也能解析到项目头文件（不修改生成器输出）。
		PrivateIncludePaths.Add(ModuleDirectory);

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"InputCore",
			"RHI",
			"ProceduralMeshComponent",
			"Json"
		});
	}
}
