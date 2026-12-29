using UnrealBuildTool;
using System.Collections.Generic;

public class ThreeBodyEditorTarget : TargetRules
{
	public ThreeBodyEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("ThreeBody");
	}
}
