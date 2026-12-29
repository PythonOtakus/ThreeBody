#pragma once

#include "CoreMinimal.h"

/**
 * 朝歌地表视觉升级（Land 分工）。
 * 只负责可见外观：不创建碰撞、不改 ChaogeWorldData 与任何玩法查询。
 * 全部颜色通过 /Engine/BasicShapes/BasicShapeMaterial 的 Color 参数显示，
 * 不依赖顶点色或外部贴图，保证在现有工程里真实可见。
 */
namespace ChaogeLand
{
	/** 可见地表调色板：暖赭荒原 / 冷灰蓝冻土 / 霜雪 / 层岩 / 焦土。 */
	enum ELandPalette : uint8
	{
		P_Sand = 0,
		P_Ochre,
		P_Rust,
		P_Sienna,
		P_Umber,
		P_DarkEarth,
		P_WarmGrey,
		P_WarmSlate,
		P_CoolGravel,
		P_Slate,
		P_ColdMud,
		P_FrostBlue,
		P_Frost,
		P_Snow,
		P_RockLight,
		P_RockMid,
		P_RockDark,
		P_Basalt,
		P_Scorch,
		P_Char,
		P_Ash,
		P_DryOlive,
		P_Count
	};

	/** A–B 焦点精修覆盖层范围（米，UE 的 X 向东、Y 向南）。 */
	constexpr float FineX0 = -768.0f;
	constexpr float FineX1 = -330.0f;
	constexpr float FineZ0 = 0.0f;
	constexpr float FineZ1 = 300.0f;
	constexpr float FineStep = 2.0f;
	constexpr float FineLift = 0.022f;

	/** 调色板对应的 sRGB 十六进制色。 */
	uint32 PaletteHex(int32 Index);

	/** 视觉地表高度（米）：碰撞高度 + 0~4.6 cm 细碎起伏（焦点区再抬 2.2 cm 避免与粗网格重叠闪烁）。 */
	float VisualHeightM(float X, float Z);

	/** 视觉地表法线（与 VisualHeightM 的起伏一致）。 */
	FVector VisualNormal(float X, float Z);

	/** 到两串脚印中心线的最小横向距离（米）；远离 A–B 脚印段时返回较大值。 */
	float DistanceToTrail(float X, float Z);
}
