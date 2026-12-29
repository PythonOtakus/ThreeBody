using UnrealBuildTool;
using System.Collections.Generic;

public class ThreeBodyTarget : TargetRules
{
	public ThreeBodyTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("ThreeBody");
	}
}
