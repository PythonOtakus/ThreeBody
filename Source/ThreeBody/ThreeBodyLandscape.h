#pragma once

#include "CoreMinimal.h"

/**
 * 朝歌地表视觉升级（Land 分工）。
 * 只负责可见外观：不创建碰撞、不改 ThreeBodyWorldData 与任何玩法查询。
 * 全部颜色通过 /Engine/BasicShapes/BasicShapeMaterial 的 Color 参数显示，
 * 不依赖顶点色或外部贴图，保证在现有工程里真实可见。
 */
namespace ThreeBodyLand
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

	// Match the two visible terrain meshes, including their B-C triangle split.
	// Only visual roots use this height. Collision and gameplay stay on the original grid.
	inline float RenderedGroundCm(const FVector& WorldPoint)
	{
		const float X = WorldPoint.X * .01;
		const float Z = WorldPoint.Y * .01;
		auto Sample = [X, Z](float X0, float Z0, float Step, float Lift)
		{
			const float U = (X-X0)/Step, V = (Z-Z0)/Step;
			const float I = FMath::FloorToFloat(U), J = FMath::FloorToFloat(V);
			const float Fx = U-I, Fz = V-J;
			const float A = X0+Step*I, B = Z0+Step*J;
			const float H10 = VisualHeightM(A+Step, B);
			const float H01 = VisualHeightM(A, B+Step);
			if (Fx+Fz <= 1.f)
				return Lift + VisualHeightM(A, B)*(1.f-Fx-Fz) + H10*Fx + H01*Fz;
			return Lift + VisualHeightM(A+Step, B+Step)*(Fx+Fz-1.f) + H01*(1.f-Fx) + H10*(1.f-Fz);
		};
		float H = Sample(-768.f, -384.f, 3.f, 0.f);
		if (X >= FineX0 && X <= FineX1 && Z >= FineZ0 && Z <= FineZ1)
			H = FMath::Max(H, Sample(FineX0, FineZ0, FineStep, FineLift));
		return H*100.f;
	}

	inline float FootingLiftCm(const FVector& Feet, float Sole, float Previous, float Dt)
	{
		const float Gap = RenderedGroundCm(Feet) - Feet.Z;
		// Preserve elevated platforms and authored placements away from terrain.
		const float Target = Sole + (FMath::Abs(Gap) < 24.f ? Gap : 0.f);
		if (FMath::Abs(Previous-Target) > 9.f) return Target;
		return FMath::FInterpTo(Previous, Target, Dt, 24.f);
	}


	/** 视觉地表法线（与 VisualHeightM 的起伏一致）。 */
	FVector VisualNormal(float X, float Z);

	/** 到两串脚印中心线的最小横向距离（米）；远离 A–B 脚印段时返回较大值。 */
	float DistanceToTrail(float X, float Z);
}
