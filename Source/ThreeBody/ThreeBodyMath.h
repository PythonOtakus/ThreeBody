#pragma once

#include "CoreMinimal.h"
#include "Generated/ThreeBodyWorldData.h"
// The Web export describes a corner entrance. Keep the export reproducible
// while presenting the centred UE facade consistently to map and route users.
float ThreeBodyIceDepth(const AActor* A);
namespace ThreeBodyPalaceLayout
{
	inline constexpr ThreeBodyWorldData::FPoint2 Corners[] =
	{
		{717.6f,-137.4f}, {605.4f,-166.4f}, {634.4f,-278.6f}, {746.6f,-249.6f}
	};

	inline const ThreeBodyWorldData::FColoredPoint& Point(int32 Index)
	{
		using namespace ThreeBodyWorldData;
		static constexpr FColoredPoint Forecourt{659.f,-142.f,37.6204f};
		static constexpr FColoredPoint WestPass{585.f,-156.f,32.5667f};
		const auto& P=RoutePoints[Index];
		if(P.X==662.f && P.Z==-154.f) return Forecourt;
		if(P.X==598.f && P.Z==-193.f) return WestPass;
		return P;
	}
}


/**
 * 坐标与地形数学层。
 * 导出数据使用网页版引擎坐标（米）：x 向东、z 向南、y 向上。
 * UE5 世界坐标（厘米）：X = x * 100，Y = z * 100，Z = y * 100。
 * 两套坐标系在点的映射上完全一致，旋转与朝向在运行时用 UE 的左手系计算。
 */
namespace ThreeBody
{
	inline constexpr float M2U = 100.0f;

	inline float SmoothStep(float A, float B, float X)
	{
		const float T = FMath::Clamp((X - A) / (B - A), 0.0f, 1.0f);
		return T * T * (3.0f - 2.0f * T);
	}

	inline float Hash2(int32 Ix, int32 Iz)
	{
		uint32 N = static_cast<uint32>(Ix) * 374761393u + static_cast<uint32>(Iz) * 668265263u;
		N = (N ^ (N >> 13)) * 1274126177u;
		return static_cast<float>(N ^ (N >> 16)) / 4294967295.0f;
	}

	inline float VNoise(float X, float Z)
	{
		const int32 Ix = FMath::FloorToInt(X);
		const int32 Iz = FMath::FloorToInt(Z);
		const float Fx = X - Ix;
		const float Fz = Z - Iz;
		const float Ux = Fx * Fx * (3.0f - 2.0f * Fx);
		const float Uz = Fz * Fz * (3.0f - 2.0f * Fz);
		const float A = Hash2(Ix, Iz);
		const float B = Hash2(Ix + 1, Iz);
		const float C = Hash2(Ix, Iz + 1);
		const float D = Hash2(Ix + 1, Iz + 1);
		return A + (B - A) * Ux + (C - A) * Uz + (A - B - C + D) * Ux * Uz;
	}

	inline float Fbm3(float X, float Z)
	{
		return 0.55f * VNoise(X, Z)
			+ 0.28f * VNoise(X * 2.03f + 13.7f, Z * 2.03f - 7.1f)
			+ 0.17f * VNoise(X * 4.07f - 5.3f, Z * 4.07f + 9.2f);
	}

	/** 网页版 js/chaoge-world.js groundY() 的同一三角剖分（对角线 b–d），返回米。 */
	const TArray<float>& IceShelfGrid();
	inline float TerrainHeightM(float X, float Z)
	{
		const int32 NX = ThreeBodyWorldData::TerrainCols - 1;
		const int32 NZ = ThreeBodyWorldData::TerrainRows - 1;
		const float StepX = 1536.0f / static_cast<float>(NX);
		const float StepZ = 768.0f / static_cast<float>(NZ);
		const float U = FMath::Clamp((X + 768.0f) / StepX, 0.0f, static_cast<float>(NX) - 1e-4f);
		const float V = FMath::Clamp((Z + 384.0f) / StepZ, 0.0f, static_cast<float>(NZ) - 1e-4f);
		const int32 Ix = FMath::Clamp(static_cast<int32>(FMath::FloorToFloat(U)), 0, NX - 1);
		const int32 Iz = FMath::Clamp(static_cast<int32>(FMath::FloorToFloat(V)), 0, NZ - 1);
		const float Fx = U - static_cast<float>(Ix);
		const float Fz = V - static_cast<float>(Iz);
		const int32 GX = ThreeBodyWorldData::TerrainCols;
		const int32 I0 = Iz * GX + Ix;
		const auto& Heights = IceShelfGrid();
		const auto& Grid = Heights.Num() == GX * (NZ + 1) ? Heights : ThreeBodyWorldData::TerrainHeights();
		if (!Grid.IsValidIndex(I0 + GX + 1)) return 0.f;
		const float H00 = Grid[I0];
		const float H10 = Grid[I0 + 1];
		const float H01 = Grid[I0 + GX];
		const float H11 = Grid[I0 + GX + 1];
		return (Fx + Fz <= 1.0f)
			? H00 + (H10 - H00) * Fx + (H01 - H00) * Fz
			: H11 + (H01 - H11) * (1.0f - Fx) + (H10 - H11) * (1.0f - Fz);
	}

	inline float GroundZMeters(float X, float Z) { return TerrainHeightM(X, Z); }

	/** 输入 UE 世界厘米，返回地面高度（UE 厘米）。 */
	inline float GroundZCm(float Xcm, float Ycm)
	{
		return TerrainHeightM(Xcm * 0.01f, Ycm * 0.01f) * 100.0f;
	}

	inline FVector ToUE(float X, float Z, float Y)
	{
		return FVector(X * 100.0f, Z * 100.0f, Y * 100.0f);
	}

	inline FVector ToUE(const FVector& XZY_Meters)
	{
		return FVector(XZY_Meters.X * 100.0f, XZY_Meters.Z * 100.0f, XZY_Meters.Y * 100.0f);
	}

	inline FVector FromUEToMeters(const FVector& Cm)
	{
		return FVector(Cm.X * 0.01f, Cm.Z * 0.01f, Cm.Y * 0.01f);
	}

	inline float LakeQ(const ThreeBodyWorldData::FWaterDef& Lk, float X, float Z)
	{
		const float Dx = X - Lk.X;
		const float Dz = Z - Lk.Z;
		const float C = FMath::Cos(Lk.Rot);
		const float S = FMath::Sin(Lk.Rot);
		const float U = (Dx * C - Dz * S) / Lk.Rx;
		const float V = (Dx * S + Dz * C) / Lk.Rz;
		const float A = FMath::Atan2(V, U);
		const float R = FMath::Sqrt(U * U + V * V);
		const float Wobble = 1.0f + 0.085f * FMath::Sin(3.0f * A + 0.7f + Lk.X * 0.01f)
			+ 0.045f * FMath::Sin(5.0f * A + 1.9f) + 0.028f * FMath::Sin(2.0f * A - 0.6f);
		return R / Wobble;
	}

	inline float LakeQMin(float X, float Z)
	{
		return FMath::Min(LakeQ(ThreeBodyWorldData::HotWater, X, Z), LakeQ(ThreeBodyWorldData::SoakWater, X, Z));
	}

	// Query on the game thread only. Terrain and lake geometry stay native.
	bool IsDeepWater(float X, float Z, float GroundY);
	bool WalkableMeters(float X, float Z, float GroundY);

	inline float RouteDist(float X, float Z)
	{
		float Best = 1.0e18f;
		for (int32 R = 0; R < ThreeBodyWorldData::NumRoutes; ++R)
		{
			const ThreeBodyWorldData::FRouteDef& Rt = ThreeBodyWorldData::Routes[R];
			for (int32 I = Rt.FirstPoint; I < Rt.FirstPoint + Rt.NumPoints - 1; ++I)
			{
				const ThreeBodyWorldData::FColoredPoint& A = ThreeBodyPalaceLayout::Point(I);
				const ThreeBodyWorldData::FColoredPoint& B = ThreeBodyPalaceLayout::Point(I + 1);
				const float Ex = B.X - A.X;
				const float Ez = B.Z - A.Z;
				const float L2 = Ex * Ex + Ez * Ez;
				if (L2 < 1e-8f) continue;
				const float U = FMath::Clamp(((X - A.X) * Ex + (Z - A.Z) * Ez) / L2, 0.0f, 1.0f);
				const float Dx = X - (A.X + Ex * U);
				const float Dz = Z - (A.Z + Ez * U);
				Best = FMath::Min(Best, Dx * Dx + Dz * Dz);
			}
		}
		return FMath::Sqrt(Best);
	}

	/** 坡度模长（无量纲，米/米）；与 chaogeSlope 同样用中心差分。 */
	inline float SlopeAt(float X, float Z)
	{
		const float E = 1.5f;
		const float Dx = (TerrainHeightM(X + E, Z) - TerrainHeightM(X - E, Z)) / (2.0f * E);
		const float Dz = (TerrainHeightM(X, Z + E) - TerrainHeightM(X, Z - E)) / (2.0f * E);
		return FMath::Sqrt(Dx * Dx + Dz * Dz);
	}

	/** 与 js/chaoge-data.js cgWalkable 等价的静态可通行判定（不含逐步高差，由 CharacterMovement 处理）。 */
	inline FLinearColor FromRGB(uint8 R, uint8 G, uint8 B)
	{
		return FLinearColor::FromSRGBColor(FColor(R, G, B, 255));
	}

	inline FLinearColor FromHex(uint32 Hex, float Alpha = 1.0f)
	{
		FLinearColor C = FLinearColor::FromSRGBColor(FColor((Hex >> 16) & 255, (Hex >> 8) & 255, Hex & 255, 255));
		C.A = Alpha;
		return C;
	}
}
