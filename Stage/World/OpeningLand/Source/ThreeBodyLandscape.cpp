#include "ThreeBodyLandscape.h"
#include "ThreeBodyWorldDirector.h"
#include "ThreeBodyMath.h"
#include "ThreeBody.h"
#include "Generated/ThreeBodyWorldData.h"

#include "ProceduralMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/DecalComponent.h"
#include "Components/SceneComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Engine/StaticMesh.h"
#include "UObject/UObjectGlobals.h"

using namespace ThreeBodyWorldData;
using namespace ThreeBodyLand;
#include "OpeningLandRocks.inl"

// ============================================================================
// ThreeBodyLand 公共查询：调色板 / 视觉地表高度与法线 / 脚印带净空
// ============================================================================

uint32 ThreeBodyLand::PaletteHex(int32 Index)
{
	static const uint32 Hex[P_Count] = {
		0xC39A69u, // P_Sand
		0xA97B52u, // P_Ochre
		0x95613Fu, // P_Rust
		0x7D533Du, // P_Sienna
		0x61483Au, // P_Umber
		0x47372Fu, // P_DarkEarth
		0x817569u, // P_WarmGrey
		0x6E6258u, // P_WarmSlate
		0x6A7075u, // P_CoolGravel
		0x525B64u, // P_Slate
		0x6D7982u, // P_ColdMud
		0xA5B7C3u, // P_FrostBlue
		0xCEDADFu, // P_Frost
		0xE6ECEFu, // P_Snow
		0x8A7F71u, // P_RockLight
		0x5F5B56u, // P_RockMid
		0x3C3B3Cu, // P_RockDark
		0x30343Au, // P_Basalt
		0x272220u, // P_Scorch
		0x342922u, // P_Char
		0x4A4038u, // P_Ash
		0x6D694Du  // P_DryOlive
	};
	return Hex[FMath::Clamp(Index, 0, static_cast<int32>(P_Count) - 1)];
}

float ThreeBodyLand::VisualHeightM(float X, float Z)
{
	const float Base = ThreeBody::TerrainHeightM(X, Z);
	// 只做 0~5 cm 的细碎粗糙起伏：宽缓沙纹 + 中尺度砂砾 + 近景细颗粒，不改变碰撞。
	const float Micro = 0.030f * ThreeBody::VNoise(X * 0.38f + 13.7f, Z * 0.38f - 5.9f)
		+ 0.014f * ThreeBody::VNoise(X * 1.05f - 8.3f, Z * 1.05f + 4.1f)
		+ 0.006f * ThreeBody::VNoise(X * 3.35f + 2.7f, Z * 3.35f - 6.1f);
	const bool bFine = (X >= FineX0 && X <= FineX1 && Z >= FineZ0 && Z <= FineZ1);
	return Base + Micro + (bFine ? FineLift : 0.0f);
}

FVector ThreeBodyLand::VisualNormal(float X, float Z)
{
	// 较宽中心差分跨过 2~3 m 网格折线，得到连续缓变的地表法线；细颗粒法线交给 PBR 法线贴图。
	const float E = 1.10f;
	const float Dx = (VisualHeightM(X + E, Z) - VisualHeightM(X - E, Z)) / (2.0f * E);
	const float Dz = (VisualHeightM(X, Z + E) - VisualHeightM(X, Z - E)) / (2.0f * E);
	return FVector(-Dx, -Dz, 1.0f).GetSafeNormal();
}

namespace
{
	constexpr int32 NumPrefixSegs = 4; // 金线前 4 段：A 出生点 → B 枯树火场

	struct FGoldPathSample
	{
		FVector2D Pos = FVector2D::ZeroVector;
		FVector2D Tan = FVector2D(1.0f, 0.0f);
	};

	float GoldPrefixLength()
	{
		float Total = 0.0f;
		for (int32 I = 0; I < NumPrefixSegs; ++I)
		{
			const FColoredPoint& A = RoutePoints[I];
			const FColoredPoint& B = RoutePoints[I + 1];
			const float Dx = B.X - A.X;
			const float Dz = B.Z - A.Z;
			Total += FMath::Sqrt(Dx * Dx + Dz * Dz);
		}
		return Total;
	}

	FGoldPathSample SampleGoldPrefix(float S)
	{
		FGoldPathSample Out;
		float Acc = 0.0f;
		for (int32 I = 0; I < NumPrefixSegs; ++I)
		{
			const FColoredPoint& A = RoutePoints[I];
			const FColoredPoint& B = RoutePoints[I + 1];
			const float Dx = B.X - A.X;
			const float Dz = B.Z - A.Z;
			const float L = FMath::Sqrt(Dx * Dx + Dz * Dz);
			if (L < 1e-4f) continue;
			if (S <= Acc + L || I == NumPrefixSegs - 1)
			{
				const float T = FMath::Clamp((S - Acc) / L, 0.0f, 1.0f);
				Out.Pos = FVector2D(A.X + Dx * T, A.Z + Dz * T);
				Out.Tan = FVector2D(Dx / L, Dz / L);
				return Out;
			}
			Acc += L;
		}
		return Out;
	}

	float NearestOnGoldPrefix(float X, float Z, float& OutS, float& OutLat)
	{
		float BestD2 = 1.0e18f;
		OutS = 0.0f;
		OutLat = 0.0f;
		float Acc = 0.0f;
		for (int32 I = 0; I < NumPrefixSegs; ++I)
		{
			const FColoredPoint& A = RoutePoints[I];
			const FColoredPoint& B = RoutePoints[I + 1];
			const float Dx = B.X - A.X;
			const float Dz = B.Z - A.Z;
			const float L2 = Dx * Dx + Dz * Dz;
			if (L2 < 1e-6f) continue;
			const float L = FMath::Sqrt(L2);
			const float U = FMath::Clamp(((X - A.X) * Dx + (Z - A.Z) * Dz) / L2, 0.0f, 1.0f);
			const float Px = A.X + Dx * U;
			const float Pz = A.Z + Dz * U;
			const float Ex = X - Px;
			const float Ez = Z - Pz;
			const float D2 = Ex * Ex + Ez * Ez;
			if (D2 < BestD2)
			{
				BestD2 = D2;
				OutS = Acc + L * U;
				OutLat = Ex * (-Dz / L) + Ez * (Dx / L);
			}
			Acc += L;
		}
		return FMath::Sqrt(BestD2);
	}

	// 两串脚印都在金线色带（半宽 1.25 m）外侧的左带，既不被路线色带遮住，也不压在路面上。
	float TrailLatWenwang(float S)
	{
		return -2.74f + 0.12f * FMath::Sin(S * 0.055f + 0.7f) + 0.05f * FMath::Sin(S * 0.17f);
	}

	float TrailLatFollower(float S)
	{
		return -1.90f + 0.10f * FMath::Sin(S * 0.066f + 2.1f) + 0.045f * FMath::Sin(S * 0.21f + 0.3f);
	}

	float TrailS0()
	{
		return 10.0f;
	}

	float TrailS1()
	{
		return FMath::Max(40.0f, GoldPrefixLength() - 12.0f);
	}

	bool IsDryLand(float X, float Z, float Margin)
	{
		const float H = ThreeBody::TerrainHeightM(X, Z);
		if (ThreeBody::LakeQ(HotWater, X, Z) < Margin && H < HotWater.Y + 0.35f) return false;
		if (ThreeBody::LakeQ(SoakWater, X, Z) < Margin && H < SoakWater.Y + 0.35f) return false;
		return true;
	}

	float DistToBurnPit(float X, float Z)
	{
		const float Dx = X + 503.0f;
		const float Dz = Z - 86.0f;
		return FMath::Sqrt(Dx * Dx + Dz * Dz);
	}

	bool IsNearAnyTree(float X, float Z, float Pad)
	{
		for (int32 I = 0; I < NumTrees; ++I)
		{
			const float Dx = X - Trees[I].X;
			const float Dz = Z - Trees[I].Z;
			const float R = Trees[I].CollideRadius + Pad;
			if (Dx * Dx + Dz * Dz < R * R) return true;
		}
		return false;
	}

	bool IsNearPickup(float X, float Z, float Pad)
	{
		for (int32 I = 0; I < NumWoodPickups; ++I)
		{
			const float Dx = X - WoodPickups[I].X;
			const float Dz = Z - WoodPickups[I].Z;
			if (Dx * Dx + Dz * Dz < Pad * Pad) return true;
		}
		for (int32 I = 0; I < NumScrollPickups; ++I)
		{
			const float Dx = X - ScrollPickups[I].X;
			const float Dz = Z - ScrollPickups[I].Z;
			if (Dx * Dx + Dz * Dz < Pad * Pad) return true;
		}
		return false;
	}

	bool IsNearFigureOrSpawn(float X, float Z, float Pad)
	{
		const float Pad2 = Pad * Pad;
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const float Dx = X - Spawns[I].X;
			const float Dz = Z - Spawns[I].Z;
			if (Dx * Dx + Dz * Dz < Pad2) return true;
		}
		// 初始两人站位（与 BuildFigures 一致）
		const float Wx = X + 692.0f, Wz = Z - 195.0f;
		if (Wx * Wx + Wz * Wz < Pad2) return true;
		const float Fx = X + 686.0f, Fz = Z - 198.0f;
		if (Fx * Fx + Fz * Fz < Pad2) return true;
		return false;
	}

	// ========================================================================
	// 连续地表混合：顶点线性掩码（R 冷/霜/雪、G 岩性、B 焦土、A 层理/焦土色阶）交由
	// M_ChaogeTerrain_Blend 与绝对世界坐标连续噪声/PBR 双尺度贴图实时混合，彻底取消按面离散材质。
	// 顶点色由 PMC 以 bSRGBConversion=false 写入线性权重（8-bit 量化后仍连续插值）。
	// ========================================================================
	const TCHAR* const OpeningTerrainMaterialPath = TEXT("/Game/Chaoge/OpeningLand/Materials/M_OpeningLand_Terrain.M_OpeningLand_Terrain");
	const TCHAR* const OpeningRockParentPath = TEXT("/Game/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock.M_ChaogeDarkRuinsRock");
	const TCHAR* const TerrainBlendMaterialPath = TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend.M_ChaogeTerrain_Blend");
	const TCHAR* const LegacyTerrainMaterialPath = TEXT("/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.M_ChaogeTerrain_PBR");

	FLinearColor LimitTerrainAlbedo(const FLinearColor& In, float MaxLuma)
	{
		const float Luma = 0.2126f * In.R + 0.7152f * In.G + 0.0722f * In.B;
		if (Luma <= MaxLuma || Luma <= 1.0e-4f) return In;
		const float Scale = MaxLuma / Luma;
		return FLinearColor(In.R * Scale, In.G * Scale, In.B * Scale, 1.0f);
	}

	/** 旧 M_ChaogeTerrain_PBR 实例参数：仅供露头岩/碎石小件继续复用既有材质，不重建、不改动旧 uasset。 */
	struct FTonePreset
	{
		FLinearColor Tint = FLinearColor::White;
		float TintStrength = 0.62f;
		float RockAmount = 0.0f;
		float NormalStrength = 0.74f;
		float RoughnessScale = 1.0f;
	};

	UMaterialInstanceDynamic* CreateTerrainToneMID(UObject* Outer, UMaterialInterface* Parent, const FTonePreset& Preset)
	{
		if (!Parent) return nullptr;
		UMaterialInstanceDynamic* Mat = UMaterialInstanceDynamic::Create(Parent, Outer);
		if (!Mat) return nullptr;
		Mat->SetVectorParameterValue(FName(TEXT("ZoneTint")), Preset.Tint);
		Mat->SetScalarParameterValue(FName(TEXT("TintStrength")), Preset.TintStrength);
		Mat->SetScalarParameterValue(FName(TEXT("RockAmount")), Preset.RockAmount);
		Mat->SetScalarParameterValue(FName(TEXT("NormalStrength")), Preset.NormalStrength);
		Mat->SetScalarParameterValue(FName(TEXT("RoughnessScale")), Preset.RoughnessScale);
		return Mat;
	}

	/** 新地表/焦土/脚印共用同一母材质；只创建少量常量参数实例，不逐面/逐色阶建材质。 */
	UMaterialInstanceDynamic* CreateTerrainBlendInstance(UObject* Outer, UMaterialInterface* Parent, float NormalStrength, float RoughnessScale, float MaxAlbedoLuma)
	{
		if (!Parent) return nullptr;
		UMaterialInstanceDynamic* Mat = UMaterialInstanceDynamic::Create(Parent, Outer);
		if (!Mat) return nullptr;
		Mat->SetScalarParameterValue(FName(TEXT("NormalStrength")), NormalStrength);
		Mat->SetScalarParameterValue(FName(TEXT("RoughnessScale")), RoughnessScale);
		Mat->SetScalarParameterValue(FName(TEXT("MaxAlbedoLuma")), MaxAlbedoLuma);
		return Mat;
	}

	/** 每顶点连续地表场量（不做逐三角形离散量化）。 */
	struct FTerrainField
	{
		float SoilCold = 0.5f;
		float RockWeight = 0.0f;
		float RockTone = 0.5f;
		float BurnWeight = 0.0f;
		float BurnTone = 0.5f;
	};

	FTerrainField EvaluateTerrainField(float X, float Z, float H)
	{
		FTerrainField F;
		const float E = 1.6f;
		const float DhDx = (ThreeBody::TerrainHeightM(X + E, Z) - ThreeBody::TerrainHeightM(X - E, Z)) / (2.0f * E);
		const float DhDz = (ThreeBody::TerrainHeightM(X, Z + E) - ThreeBody::TerrainHeightM(X, Z - E)) / (2.0f * E);
		const float Slope = FMath::Sqrt(DhDx * DhDx + DhDz * DhDz);
		const float North = FMath::Clamp(DhDz * 1.7f / FMath::Sqrt(1.0f + Slope * Slope) + 0.08f, -0.3f, 1.0f);

		const float NLow = ThreeBody::Fbm3(X * 0.0062f + 17.3f, Z * 0.0062f - 9.1f);
		const float NMid = ThreeBody::Fbm3(X * 0.027f - 4.2f, Z * 0.027f + 6.8f);
		const float NHi = ThreeBody::VNoise(X * 0.115f + 3.1f, Z * 0.115f - 7.7f);
		const float NGrit = ThreeBody::VNoise(X * 0.56f - 9.4f, Z * 0.56f + 5.2f);
		const float Grain = ThreeBody::Hash2(FMath::FloorToInt(X * 0.83f + 97.0f), FMath::FloorToInt(Z * 0.83f - 41.0f));

		const float DBx = X + 496.0f;
		const float DBz = Z - 96.0f;
		const float BWeight = 1.0f - ThreeBody::SmoothStep(30.0f, 110.0f, FMath::Sqrt(DBx * DBx + DBz * DBz));

		float Warm = 0.60f - (X + 768.0f) * 0.00036f + (Z + 384.0f) * 0.00012f
			+ 0.55f * (NLow - 0.5f) + 0.30f * (NMid - 0.5f) + 0.10f * (NGrit - 0.5f);

		float AS = 0.0f;
		float ALat = 0.0f;
		const float ADist = NearestOnGoldPrefix(X, Z, AS, ALat);
		const float AWeight = (AS <= 150.0f) ? (1.0f - ThreeBody::SmoothStep(26.0f, 112.0f, ADist)) : 0.0f;
		Warm = Warm * (1.0f - 0.48f * AWeight) + 0.10f * AWeight + 0.20f * BWeight;
		Warm = FMath::Clamp(Warm, 0.0f, 1.0f);

		// 沟谷：12 m 凹地 + 两级脊状噪声形成连续冲沟，低处更暗更湿、不易挂霜
		const float HAvg = 0.25f * (
			ThreeBody::TerrainHeightM(X + 12.0f, Z) + ThreeBody::TerrainHeightM(X - 12.0f, Z)
			+ ThreeBody::TerrainHeightM(X, Z + 12.0f) + ThreeBody::TerrainHeightM(X, Z - 12.0f));
		const float Concave = FMath::Clamp((HAvg - H) / 2.6f, -1.0f, 1.0f);
		const float RidgeA = 1.0f - FMath::Abs(2.0f * ThreeBody::VNoise(X * 0.021f + 31.7f, Z * 0.021f - 11.3f) - 1.0f);
		const float RidgeB = 1.0f - FMath::Abs(2.0f * ThreeBody::VNoise(X * 0.048f - 7.9f, Z * 0.048f + 4.6f) - 1.0f);
		const float Gully = RidgeA * (0.55f + 0.45f * RidgeB);
		const float GullyWet = FMath::Clamp(Gully * 0.78f + Concave * 0.58f - 0.16f, 0.0f, 1.0f);

		// 霜雪/冷土场：宏观冷区 + A 区曙光霜 + 朝北坡 + 凹地 + 高海拔 + 风蚀条纹 - 陡坡 - 沟谷湿土
		const float Alt = ThreeBody::SmoothStep(14.0f, 92.0f, H);
		const float Streak = ThreeBody::VNoise(X * 0.017f + Z * 0.048f + 9.0f, Z * 0.010f - X * 0.004f + 2.0f);
		const float Cold = 1.0f - Warm;
		const float Frost = Cold * 0.58f + AWeight * 0.72f + North * 0.14f + Concave * 0.14f + Alt * 0.22f
			+ 0.22f * (NMid - 0.5f) + 0.16f * (NLow - 0.5f) + 0.20f * (Streak - 0.5f)
			+ 0.10f * (NGrit - 0.5f) + 0.06f * (Grain - 0.5f)
			- Slope * 0.55f - GullyWet * 0.22f;
		F.SoilCold = FMath::Clamp(Frost, 0.0f, 1.0f);

		// 岩性权重：坡度主导、高海拔与噪声连续过渡；陡坡直接进入岩石材质，避免砂砾纹理被拉长
		const float RockDrive = Slope * 1.15f + Alt * 0.34f + 0.55f * (NMid - 0.5f) + 0.34f * (NLow - 0.5f)
			+ 0.22f * (NGrit - 0.5f) - 0.36f;
		F.RockWeight = ThreeBody::SmoothStep(0.24f, 0.68f, RockDrive);

		// 岩色：沿高度/位置层理相位与冷度连续变化的正弦带，取代硬阈值分带
		const float BandPhase = H * 0.21f + 0.65f * ThreeBody::VNoise(X * 0.033f + 8.1f, Z * 0.033f - 3.3f)
			+ 0.38f * ThreeBody::VNoise(X * 0.105f - 2.2f, Z * 0.105f + 6.4f) + X * 0.006f - Z * 0.004f
			+ 0.22f * (NGrit - 0.5f);
		const float Strata = 0.5f + 0.5f * FMath::Sin(BandPhase * 6.2831853f);
		F.RockTone = FMath::Clamp(0.12f + 0.48f * Strata + 0.24f * Cold + 0.20f * Alt + 0.18f * North
			+ 0.16f * (NMid - 0.5f), 0.0f, 1.0f);

		// B 枯树火塘焦土：多瓣不规则核心 + 边缘缺口 + 外围零散灰烬/炭斑（材质再叠加世界坐标噪声细化）
		const float Bx = X + 503.0f;
		const float Bz = Z - 86.0f;
		const float DistB = FMath::Sqrt(Bx * Bx + Bz * Bz);
		const float Ang = FMath::Atan2(Bz, Bx);
		const float BurnR = 5.7f
			+ 1.80f * FMath::Sin(Ang * 3.0f + 0.7f)
			+ 1.10f * FMath::Sin(Ang * 7.0f - 1.2f)
			+ 0.55f * FMath::Sin(Ang * 11.0f + 2.1f)
			+ 1.50f * (NMid - 0.5f)
			+ 0.80f * (NGrit - 0.5f);
		const float BurnDist = DistB + 0.75f * (NMid - 0.5f) + 0.45f * (NGrit - 0.5f) + 0.25f * (NHi - 0.5f);
		const float Core = 1.0f - ThreeBody::SmoothStep(BurnR * 0.76f, BurnR * 1.12f, BurnDist);
		const float HaloBand = (1.0f - ThreeBody::SmoothStep(BurnR * 0.92f, BurnR * 1.50f, BurnDist)) * BWeight;
		const float Speck = ThreeBody::SmoothStep(0.50f, 0.72f, NMid) * ThreeBody::SmoothStep(0.38f, 0.66f, NHi);
		F.BurnWeight = FMath::Clamp(FMath::Max(Core, HaloBand * (0.22f + 0.58f * Speck)), 0.0f, 1.0f);
		F.BurnTone = FMath::Clamp(0.06f + 0.26f * Grain + 0.50f * ThreeBody::SmoothStep(0.16f, 1.04f, DistB / FMath::Max(BurnR, 1.0f))
			+ 0.24f * (NMid - 0.5f) + 0.14f * (NGrit - 0.5f) + 0.20f * Speck * (1.0f - Core), 0.0f, 1.0f);
		const float NearBurn = 1.0f - ThreeBody::SmoothStep(8.0f, 17.0f, DistB);
		if (NearBurn > 0.08f && Slope < 0.42f)
		{
			const float FarSpeck = ThreeBody::SmoothStep(0.58f, 0.74f, NMid) * ThreeBody::SmoothStep(0.54f, 0.72f, NHi) * NearBurn;
			if (FarSpeck > 0.04f)
			{
				F.BurnWeight = FMath::Max(F.BurnWeight, FarSpeck * 0.62f);
				F.BurnTone = FMath::Max(F.BurnTone, 0.52f + 0.28f * Grain);
			}
		}
		return F;
	}

	/** 顶点色：R=冷/霜/雪，G=岩性权重，B=焦土权重，A=层理/焦土色阶；线性写入、不经过 sRGB。 */
	FLinearColor MakeTerrainMaskColor(const FTerrainField& F)
	{
		const float Cold = FMath::Clamp(F.SoilCold, 0.0f, 1.0f);
		const float Rock = FMath::Clamp(F.RockWeight, 0.0f, 1.0f);
		const float Burn = FMath::Clamp(F.BurnWeight, 0.0f, 1.0f);
		const float ToneBlend = ThreeBody::SmoothStep(0.04f, 0.35f, Burn);
		const float Tone = FMath::Clamp(FMath::Lerp(F.RockTone, F.BurnTone, ToneBlend), 0.0f, 1.0f);
		return FLinearColor(Cold, Rock, Burn, Tone);
	}

	/** 按精细地表网格的真实三角剖分取高度，让足迹严格贴合渲染地面而不是悬在连续噪声上。 */
	float FineRenderedHeightM(float X, float Z)
	{
		const int32 NX = FMath::Max(1, FMath::RoundToInt((FineX1 - FineX0) / FineStep));
		const int32 NZ = FMath::Max(1, FMath::RoundToInt((FineZ1 - FineZ0) / FineStep));
		const float U = FMath::Clamp((X - FineX0) / FineStep, 0.0f, static_cast<float>(NX) - 1.0e-4f);
		const float V = FMath::Clamp((Z - FineZ0) / FineStep, 0.0f, static_cast<float>(NZ) - 1.0e-4f);
		const int32 Ix = FMath::Clamp(FMath::FloorToInt(U), 0, NX - 1);
		const int32 Iz = FMath::Clamp(FMath::FloorToInt(V), 0, NZ - 1);
		const float Fx = U - static_cast<float>(Ix);
		const float Fz = V - static_cast<float>(Iz);
		const float X0 = FineX0 + static_cast<float>(Ix) * FineStep;
		const float Z0 = FineZ0 + static_cast<float>(Iz) * FineStep;
		// 精细网格自身再抬 FineLift（与 BuildVisualTerrain 的 Fine 层 Lift 一致），返回最终可见地表高度
		const float H00 = ThreeBodyLand::VisualHeightM(X0, Z0) + FineLift;
		const float H10 = ThreeBodyLand::VisualHeightM(X0 + FineStep, Z0) + FineLift;
		const float H01 = ThreeBodyLand::VisualHeightM(X0, Z0 + FineStep) + FineLift;
		const float H11 = ThreeBodyLand::VisualHeightM(X0 + FineStep, Z0 + FineStep) + FineLift;
		return (Fx + Fz <= 1.0f)
			? H00 + (H10 - H00) * Fx + (H01 - H00) * Fz
			: H11 + (H01 - H11) * (1.0f - Fx) + (H10 - H11) * (1.0f - Fz);
	}

	/** 与连续法线一致的切线基（正交化 +X 到坡面），避免陡坡上切线空间法线错切/拉伸。 */
	FProcMeshTangent TerrainTangent(const FVector& N)
	{
		FVector T = FVector(1.0f, 0.0f, 0.0f) - N * N.X;
		if (T.SizeSquared() < 1.0e-4f)
		{
			T = FVector(0.0f, 1.0f, 0.0f) - N * N.Y;
		}
		T.Normalize();
		return FProcMeshTangent(T, false);
	}

	// ------------------------------------------------------------------------
	// OpeningLand 运行时栅格贴地 / 扫描岩体归一 / HISM 构造（无碰撞、非反射）
	// ------------------------------------------------------------------------
	/** 粗网格（3 m）三角剖分的可见高度（米）：与 AppendTile 的三角对角线一致。 */
	float CoarseRenderedHeightM(float X, float Z)
	{
		const float Step = TerrainCellM;
		const float MaxCol = static_cast<float>(TerrainCols - 1);
		const float MaxRow = static_cast<float>(TerrainRows - 1);
		const float U = FMath::Clamp((X - TerrainOriginX) / Step, 0.0f, MaxCol - 1.0e-4f);
		const float V = FMath::Clamp((Z - TerrainOriginZ) / Step, 0.0f, MaxRow - 1.0e-4f);
		const int32 Ix = FMath::Clamp(FMath::FloorToInt(U), 0, static_cast<int32>(MaxCol) - 1);
		const int32 Iz = FMath::Clamp(FMath::FloorToInt(V), 0, static_cast<int32>(MaxRow) - 1);
		const float Fx = U - static_cast<float>(Ix);
		const float Fz = V - static_cast<float>(Iz);
		const float X0 = TerrainOriginX + static_cast<float>(Ix) * Step;
		const float Z0 = TerrainOriginZ + static_cast<float>(Iz) * Step;
		const float H00 = ThreeBodyLand::VisualHeightM(X0, Z0);
		const float H10 = ThreeBodyLand::VisualHeightM(X0 + Step, Z0);
		const float H01 = ThreeBodyLand::VisualHeightM(X0, Z0 + Step);
		const float H11 = ThreeBodyLand::VisualHeightM(X0 + Step, Z0 + Step);
		return (Fx + Fz <= 1.0f)
			? H00 + (H10 - H00) * Fx + (H01 - H00) * Fz
			: H11 + (H01 - H11) * (1.0f - Fx) + (H10 - H11) * (1.0f - Fz);
	}

	/** 可见地表高度（米）：焦点精修层优先，其余用粗网格真实三角剖分，供落石/砾石贴地。 */
	float RenderedGroundHeightM(float X, float Z)
	{
		if (X >= FineX0 && X <= FineX1 && Z >= FineZ0 && Z <= FineZ1)
		{
			return FineRenderedHeightM(X, Z);
		}
		return CoarseRenderedHeightM(X, Z);
	}

	/** 扫描岩体统一按真实 AABB 归一：目标高度 + 水平 MaxRadius 硬上限；底面按最低落地点贴地。 */
	bool ComputeOpeningRockTransform(const FBoxSphereBounds& Bounds, float X, float Z, float YawDeg,
		float HeightM, float MaxRadiusM, float SinkFrac, float FootRadiusM, FTransform& OutTransform)
	{
		const float ExtX = FMath::Max(static_cast<float>(Bounds.BoxExtent.X), 0.0f);
		const float ExtY = FMath::Max(static_cast<float>(Bounds.BoxExtent.Y), 0.0f);
		const float ExtZ = FMath::Max(static_cast<float>(Bounds.BoxExtent.Z), 1.0f);
		const float Horiz = FMath::Max(FMath::Sqrt(ExtX * ExtX + ExtY * ExtY), 1.0f);
		const float ScaleFromHeight = HeightM * 100.0f / (2.0f * ExtZ);
		const float ScaleFromRadius = MaxRadiusM * 100.0f / Horiz;
		const float Scale = FMath::Min(ScaleFromHeight, ScaleFromRadius);
		if (!(Scale > 1.0e-4f) || !FMath::IsFinite(Scale)) return false;
		const float BottomLocalZ = (static_cast<float>(Bounds.Origin.Z) - static_cast<float>(Bounds.BoxExtent.Z)) * Scale;
		float GroundMinM = RenderedGroundHeightM(X, Z);
		if (FootRadiusM > 0.02f)
		{
			const float R = FMath::Clamp(FootRadiusM, 0.02f, 30.0f);
			for (int32 K = 0; K < 8; ++K)
			{
				const float Ang = (2.0f * PI * static_cast<float>(K)) / 8.0f;
				GroundMinM = FMath::Min(GroundMinM, RenderedGroundHeightM(X + FMath::Cos(Ang) * R, Z + FMath::Sin(Ang) * R));
			}
		}
		const float CenterZcm = GroundMinM * 100.0f + SinkFrac * HeightM * 100.0f - BottomLocalZ;
		if (!FMath::IsFinite(CenterZcm)) return false;
		// 归一后包围盒中心落在 (X,Z)，补偿非居中轴心（水平随 Yaw 旋转；Z 轴心已计入 CenterZcm）。
		const float YawRad = FMath::DegreesToRadians(YawDeg);
		const float Cy = FMath::Cos(YawRad);
		const float Sy = FMath::Sin(YawRad);
		const float Pix = static_cast<float>(Bounds.Origin.X) * Scale;
		const float Piy = static_cast<float>(Bounds.Origin.Y) * Scale;
		const float OffX = Pix * Cy - Piy * Sy;
		const float OffY = Pix * Sy + Piy * Cy;
		OutTransform = FTransform(FRotator(0.0f, YawDeg, 0.0f), FVector(X * 100.0f - OffX, Z * 100.0f - OffY, CenterZcm), FVector(Scale));
		return true;
	}

	/** 新建并注册纯视觉 HISM：无碰撞/无重叠/无导航/无物理，材质按色调实例覆盖。 */
	UHierarchicalInstancedStaticMeshComponent* NewOpeningRockHISM(AActor* Owner, USceneComponent* Root,
		UStaticMesh* Mesh, UMaterialInterface* Material, bool bCastShadow)
	{
		if (!Owner || !Root || !Mesh) return nullptr;
		UHierarchicalInstancedStaticMeshComponent* H = NewObject<UHierarchicalInstancedStaticMeshComponent>(Owner);
		if (!H) return nullptr;
		H->SetMobility(EComponentMobility::Movable);
		H->SetupAttachment(Root);
		H->SetStaticMesh(Mesh);
		if (Material) H->SetMaterial(0, Material);
		H->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		H->SetGenerateOverlapEvents(false);
		H->SetSimulatePhysics(false);
		H->SetEnableGravity(false);
		H->SetCanEverAffectNavigation(false);
		H->SetReceivesDecals(false);
		H->SetCastShadow(bCastShadow);
		H->bAffectDistanceFieldLighting = false;
		H->bAffectDynamicIndirectLighting = false;
		H->RegisterComponent();
		return H;
	}
}

float ThreeBodyLand::DistanceToTrail(float X, float Z)
{
	float S = 0.0f;
	float Lat = 0.0f;
	NearestOnGoldPrefix(X, Z, S, Lat);
	if (S < TrailS0() - 1.5f || S > TrailS1() + 1.5f) return 99.0f;
	const float Dw = FMath::Abs(Lat - TrailLatWenwang(S));
	const float Df = FMath::Abs(Lat - TrailLatFollower(S));
	return FMath::Min(Dw, Df);
}

// ============================================================================
// 总入口
// ============================================================================

void AThreeBodyWorldDirector::BuildLandscapeDetail()
{
	BuildVisualTerrain();
	BuildStrataOutcrops();
	BuildClusteredGravel();
	BuildFootprintTrails();
	BuildDryGrass();
	BuildScorchedEarth();
	UE_LOG(LogThreeBody, Log, TEXT("Land 地表细节完成：程序化网格 %d，实例化组件 %d。"), MeshRoots.Num(), InstancedRoots.Num());
}

// ============================================================================
// 1. 可见地表：粗网格 2 块合并（3 m）+ A–B 焦点精修覆盖层 1 块（2 m）
//    连续法线/切线 + 每顶点线性连续掩码（R 冷/霜/雪、G 岩性、B 焦土、A 层理/焦土色阶），
//    粗/精修各仅 1 个 Section，共用 M_ChaogeTerrain_Blend 单实例（世界 XY 连续大中尺度噪声 +
//    双尺度 PBR）；彻底取消按面选离散色阶材质。不创建碰撞；原 72 块碰撞地形不动。
// ============================================================================

void AThreeBodyWorldDirector::BuildVisualTerrain()
{
	UMaterialInstanceDynamic* TerrainMat = nullptr;
	if (UMaterialInterface* OpeningTerrain = LoadObject<UMaterialInterface>(nullptr, OpeningTerrainMaterialPath))
	{
		// OpeningLand: 真实 2K Gravel/Rock 扫描 + 世界坐标斑驳霜壳；更高法线权重、压低霜面亮度上限。
		TerrainMat = CreateTerrainBlendInstance(this, OpeningTerrain, 0.92f, 1.0f, 0.46f);
		if (TerrainMat)
		{
			TerrainMat->SetScalarParameterValue(FName(TEXT("SnowCoverage")), 0.55f);
			TerrainMat->SetScalarParameterValue(FName(TEXT("AlbedoScale")), 0.92f);
			TerrainMat->SetScalarParameterValue(FName(TEXT("MicroContrast")), 1.35f);
			MaterialRoots.Add(TerrainMat);
			UE_LOG(LogThreeBody, Log, TEXT("Land Opening 冻土地表已启用：M_OpeningLand_Terrain（Gravel/Rock 2K 双尺度扫描 PBR + 斑驳霜壳；亮雪不再整片铺白）。"));
		}
	}
	if (!TerrainMat)
	{
		UE_LOG(LogThreeBody, Warning, TEXT("Land Opening 母材质缺失：回退 M_ChaogeTerrain_Blend；请先在编辑器运行 Stage/World/OpeningLand/Scripts/create_opening_land_assets_ue.py。"));
		if (UMaterialInterface* TerrainBlend = LoadObject<UMaterialInterface>(nullptr, TerrainBlendMaterialPath))
		{
			TerrainMat = CreateTerrainBlendInstance(this, TerrainBlend, 0.80f, 1.0f, 0.44f);
			if (TerrainMat) MaterialRoots.Add(TerrainMat);
		}
	}
	if (!TerrainMat)
	{
		UE_LOG(LogThreeBody, Warning, TEXT("Land 连续混合地表也缺失：尝试回退旧 PBR 单材质。"));
		if (UMaterialInterface* LegacyPBR = LoadObject<UMaterialInterface>(nullptr, LegacyTerrainMaterialPath))
		{
			FTonePreset FallbackPreset;
			FallbackPreset.Tint = ThreeBody::FromHex(PaletteHex(P_Sand));
			FallbackPreset.TintStrength = 0.62f;
			FallbackPreset.RockAmount = 0.0f;
			FallbackPreset.NormalStrength = 0.74f;
			FallbackPreset.RoughnessScale = 1.0f;
			TerrainMat = CreateTerrainToneMID(this, LegacyPBR, FallbackPreset);
			if (TerrainMat) MaterialRoots.Add(TerrainMat);
		}
	}
	if (!TerrainMat)
	{
		TerrainMat = GetMaterialHex(PaletteHex(P_Sand));
		UE_LOG(LogThreeBody, Warning, TEXT("Land 新旧 PBR 母材质均缺失：可见地表整块回退暖砂纯色（无三角马赛克，但无 PBR/焦土混合）。"));
	}

	struct FTerrainBuffer
	{
		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<FVector2D> UVs;
		TArray<FLinearColor> Colors;
		TArray<int32> Tris;
	};
	FTerrainBuffer Coarse;
	FTerrainBuffer Fine;

	auto AppendTile = [](FTerrainBuffer& Buf, float X0, float Z0, float X1, float Z1, float Step, float Lift)
	{
		const int32 NX = FMath::Max(1, FMath::RoundToInt((X1 - X0) / Step));
		const int32 NZ = FMath::Max(1, FMath::RoundToInt((Z1 - Z0) / Step));
		const int32 W = NX + 1;
		const int32 H = NZ + 1;
		const int32 BaseVert = Buf.Verts.Num();
		Buf.Verts.Reserve(BaseVert + W * H);
		Buf.Normals.Reserve(BaseVert + W * H);
		Buf.UVs.Reserve(BaseVert + W * H);
		Buf.Colors.Reserve(BaseVert + W * H);
		Buf.Tris.Reserve(Buf.Tris.Num() + NX * NZ * 6);
		for (int32 Iz = 0; Iz < H; ++Iz)
		{
			const float Z = Z0 + (Z1 - Z0) * static_cast<float>(Iz) / static_cast<float>(NZ);
			for (int32 Ix = 0; Ix < W; ++Ix)
			{
				const float X = X0 + (X1 - X0) * static_cast<float>(Ix) / static_cast<float>(NX);
				const float Y = ThreeBodyLand::VisualHeightM(X, Z) + Lift;
				Buf.Verts.Add(FVector(X * 100.0f, Z * 100.0f, Y * 100.0f));
				Buf.Normals.Add(ThreeBodyLand::VisualNormal(X, Z));
				Buf.UVs.Add(FVector2D(X * 0.08f, Z * 0.08f));
				Buf.Colors.Add(MakeTerrainMaskColor(EvaluateTerrainField(X, Z, ThreeBody::TerrainHeightM(X, Z))));
			}
		}
		for (int32 Iz = 0; Iz < NZ; ++Iz)
		{
			for (int32 Ix = 0; Ix < NX; ++Ix)
			{
				const int32 A = BaseVert + Iz * W + Ix;
				const int32 B = A + 1;
				const int32 C = A + W;
				const int32 D = C + 1;
				// UE 正面绕序：地表朝上可见要求 cross(B-A, C-A).Z < 0（与引擎 BasicShapes 顶面一致）。
				Buf.Tris.Add(A);
				Buf.Tris.Add(C);
				Buf.Tris.Add(B);
				Buf.Tris.Add(B);
				Buf.Tris.Add(C);
				Buf.Tris.Add(D);
			}
		}
	};
	// 粗网格两块仍合入同一 PMC；A–B 焦点 2 m 精修层单独一块，但材质/顶点语义完全一致。
	AppendTile(Coarse, -768.0f, -384.0f, 0.0f, 384.0f, 3.0f, 0.0f);
	AppendTile(Coarse, 0.0f, -384.0f, 768.0f, 384.0f, 3.0f, 0.0f);
	AppendTile(Fine, FineX0, FineZ0, FineX1, FineZ1, FineStep, FineLift);

	auto CommitTerrain = [this, TerrainMat](FTerrainBuffer& Buf, bool bCastShadow) -> UProceduralMeshComponent*
	{
		UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(this);
		if (!PMC) return nullptr;
		PMC->SetMobility(EComponentMobility::Movable);
		PMC->SetupAttachment(SceneRoot);
		PMC->RegisterComponent();
		PMC->bUseAsyncCooking = false;
		PMC->bUseComplexAsSimpleCollision = false;
		PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PMC->SetGenerateOverlapEvents(false);
		PMC->SetCastShadow(bCastShadow);
		// OpeningLand 脚印改用 Deferred Decal 投射在可见地表上；只开接收，不改碰撞/材质槽。
		PMC->SetReceivesDecals(true);
		MeshRoots.Add(PMC);
		if (Buf.Verts.Num() == 0 || Buf.Tris.Num() == 0) return PMC;

		TArray<FProcMeshTangent> Tangents;
		Tangents.Reserve(Buf.Normals.Num());
		for (const FVector& N : Buf.Normals)
		{
			Tangents.Add(TerrainTangent(N));
		}
		// 顶点色为线性连续掩码：PMC 的 bSRGBConversion=false（材质 VertexColor 直接读原始字节，不做 sRGB 解码）。
		PMC->CreateMeshSection_LinearColor(0, Buf.Verts, Buf.Tris, Buf.Normals, Buf.UVs, Buf.Colors, Tangents, false, false);
		if (TerrainMat)
		{
			PMC->SetMaterial(0, TerrainMat);
		}
		return PMC;
	};
	CommitTerrain(Coarse, true);
	CommitTerrain(Fine, false);
}

// ============================================================================
// 2. 风蚀扫描群岩：真实 Megascans 扫描网格（HISM）替换程序化多面体岩体。
//    运行时按 UStaticMesh::GetBounds() 归一为目标高度 + 水平半径硬上限；取足印
//    环最低可见地表半埋；无碰撞、无反射成员、一次性构建；缺失则跳过不退回多面体。
// ============================================================================

void AThreeBodyWorldDirector::BuildStrataOutcrops()
{
	using namespace ThreeBodyOpeningLand;
	UMaterialInterface* ParentRock = LoadObject<UMaterialInterface>(nullptr, OpeningRockParentPath);
	UMaterialInterface* ToneMI[OT_Count] = { nullptr, nullptr, nullptr };
	for (int32 T = 0; T < OT_Count; ++T)
	{
		ToneMI[T] = LoadObject<UMaterialInterface>(nullptr, GToneMIPaths[T]);
		if (!ToneMI[T]) ToneMI[T] = ParentRock;
	}

	UStaticMesh* Meshes[OA_Count] = {};
	int32 LoadedMeshes = 0;
	for (int32 A = 0; A < static_cast<int32>(OA_Count); ++A)
	{
		Meshes[A] = LoadObject<UStaticMesh>(nullptr, GRockMeshPaths[A]);
		if (Meshes[A])
		{
			++LoadedMeshes;
		}
		else
		{
			UE_LOG(LogThreeBody, Warning, TEXT("Land Opening 扫描岩石缺失 #%d path=%s（跳过其布置；不退回程序化多面体）。"), A, GRockMeshPaths[A]);
		}
	}

	TMap<uint32, UHierarchicalInstancedStaticMeshComponent*> Groups;
	int32 Built = 0;
	int32 Skipped = 0;
	int32 ShadowGroups = 0;
	for (const FOpeningRockSpec& Spec : GRockSpecs)
	{
		if (Spec.Asset >= static_cast<uint8>(OA_Count) || Spec.Tone >= static_cast<uint8>(OT_Count)) { ++Skipped; continue; }
		UStaticMesh* Mesh = Meshes[Spec.Asset];
		if (!Mesh) { ++Skipped; continue; }
		const float FootRadiusM = Spec.MaxRadiusM * Spec.FootprintScale;
		FTransform InstanceTransform;
		if (!ComputeOpeningRockTransform(Mesh->GetBounds(), Spec.X, Spec.Z, Spec.YawDeg, Spec.HeightM,
			Spec.MaxRadiusM, Spec.SinkFrac, FootRadiusM, InstanceTransform))
		{
			++Skipped;
			continue;
		}
		const uint32 Key = static_cast<uint32>(Spec.Asset) * 16u + static_cast<uint32>(Spec.Tone) * 2u
			+ (Spec.bCastShadow ? 1u : 0u);
		UHierarchicalInstancedStaticMeshComponent** Found = Groups.Find(Key);
		UHierarchicalInstancedStaticMeshComponent* H = Found ? *Found : nullptr;
		if (!H)
		{
			H = NewOpeningRockHISM(this, SceneRoot, Mesh, ToneMI[Spec.Tone], Spec.bCastShadow != 0);
			if (!H) { ++Skipped; continue; }
			Groups.Add(Key, H);
			InstancedRoots.Add(H);
			if (Spec.bCastShadow) ++ShadowGroups;
		}
		H->AddInstance(InstanceTransform, false);
		++Built;
	}
	UE_LOG(LogThreeBody, Log, TEXT("Land Opening 扫描岩群：%d/%d 实例，%d 个 HISM（含投影 %d），扫描网格 %d/%d，缺失/跳过 %d；无碰撞。"),
		Built, GNumRockSpecs, Groups.Num(), ShadowGroups, LoadedMeshes, static_cast<int32>(OA_Count), Skipped);
}

// ============================================================================
// 3. 自然成簇碎砾：真实扫描卵石/小石（4 个 Megascans 小件 + HISM LOD），只放在
//    路线两侧、岩脚与坡脚，保留等距步道与脚印带净空；无程序化多面体、无碰撞。
// ============================================================================

void AThreeBodyWorldDirector::BuildClusteredGravel()
{
	using namespace ThreeBodyOpeningLand;
	UMaterialInterface* ParentRock = LoadObject<UMaterialInterface>(nullptr, OpeningRockParentPath);
	UMaterialInterface* ToneMI[OT_Count] = { nullptr, nullptr, nullptr };
	for (int32 T = 0; T < OT_Count; ++T)
	{
		ToneMI[T] = LoadObject<UMaterialInterface>(nullptr, GToneMIPaths[T]);
		if (!ToneMI[T]) ToneMI[T] = ParentRock;
	}

	const int32 PebbleAssets[4] = { OA_rock_a, OA_rock_b, OA_pebble_c, OA_pebble_d };
	UStaticMesh* Meshes[4] = { nullptr, nullptr, nullptr, nullptr };
	int32 LoadedMeshes = 0;
	for (int32 I = 0; I < 4; ++I)
	{
		Meshes[I] = LoadObject<UStaticMesh>(nullptr, GRockMeshPaths[PebbleAssets[I]]);
		if (Meshes[I])
		{
			++LoadedMeshes;
		}
		else
		{
			UE_LOG(LogThreeBody, Warning, TEXT("Land Opening 扫描碎砾缺失 #%d path=%s（跳过其布置）。"), PebbleAssets[I], GRockMeshPaths[PebbleAssets[I]]);
		}
	}

	TMap<uint32, UHierarchicalInstancedStaticMeshComponent*> Groups;
	int32 Built = 0;
	int32 Skipped = 0;
	for (const FOpeningPebbleSpec& Spec : GPebbleSpecs)
	{
		int32 Slot = INDEX_NONE;
		for (int32 I = 0; I < 4; ++I)
		{
			if (Spec.Asset == PebbleAssets[I]) { Slot = I; break; }
		}
		if (Slot == INDEX_NONE || Spec.Tone >= static_cast<uint8>(OT_Count) || !Meshes[Slot]) { ++Skipped; continue; }
		FTransform InstanceTransform;
		if (!ComputeOpeningRockTransform(Meshes[Slot]->GetBounds(), Spec.X, Spec.Z, Spec.YawDeg, Spec.HeightM,
			Spec.MaxRadiusM, Spec.SinkFrac, 0.0f, InstanceTransform))
		{
			++Skipped;
			continue;
		}
		const uint32 Key = static_cast<uint32>(Slot) * 8u + static_cast<uint32>(Spec.Tone);
		UHierarchicalInstancedStaticMeshComponent** Found = Groups.Find(Key);
		UHierarchicalInstancedStaticMeshComponent* H = Found ? *Found : nullptr;
		if (!H)
		{
			H = NewOpeningRockHISM(this, SceneRoot, Meshes[Slot], ToneMI[Spec.Tone], false);
			if (!H) { ++Skipped; continue; }
			Groups.Add(Key, H);
			InstancedRoots.Add(H);
		}
		H->AddInstance(InstanceTransform, false);
		++Built;
	}
	UE_LOG(LogThreeBody, Log, TEXT("Land Opening 扫描碎砾：%d/%d 实例，%d 个 HISM，扫描小石 %d/4，跳过 %d；无碰撞/无投影。"),
		Built, GNumPebbleSpecs, Groups.Num(), LoadedMeshes, Skipped);
}

// ============================================================================
// 4. 两串可追踪脚印：Deferred Decal 贴花（2 条 16 m 周期条带 × 金线 4 段 = 8 块）。
//    每块沿路线切向/横向投射在可见地表（ReceivesDecals=true，0.84 m 窄带居中贴地；每段相位取掩码
//    空白带，首尾不切印、折点不叠画），不再创建悬空多边形靴印；
//    周文王步幅约 0.842 m、追随者约 0.727 m；仅调 TrailVOffset/TrailVScale，不改玩法。
// ============================================================================

void AThreeBodyWorldDirector::BuildFootprintTrails()
{
	using namespace ThreeBodyOpeningLand;
	UMaterialInterface* BaseMI[2] = {
		LoadObject<UMaterialInterface>(nullptr, GFootprintMIPaths[0]),
		LoadObject<UMaterialInterface>(nullptr, GFootprintMIPaths[1])
	};
	if (!BaseMI[0] || !BaseMI[1])
	{
		UE_LOG(LogThreeBody, Warning, TEXT("Land Opening 脚印贴花材质缺失（Leader=%d Follower=%d）：跳过脚印；请先在编辑器运行 Stage/World/OpeningLand/Scripts/create_opening_land_assets_ue.py。"),
			BaseMI[0] ? 1 : 0, BaseMI[1] ? 1 : 0);
		return;
	}
	const float TileM = 16.0f;
	const float BandHalfM = 0.42f;
	float SegStartS[NumPrefixSegs];
	float SegLen[NumPrefixSegs];
	float Acc = 0.0f;
	for (int32 I = 0; I < NumPrefixSegs; ++I)
	{
		SegStartS[I] = Acc;
		const FColoredPoint& A = RoutePoints[I];
		const FColoredPoint& B = RoutePoints[I + 1];
		SegLen[I] = FMath::Sqrt(FMath::Square(B.X - A.X) + FMath::Square(B.Z - A.Z));
		Acc += SegLen[I];
	}
	const float TrailBegin = TrailS0();
	const float TrailEnd = FMath::Min(TrailS1(), Acc - 0.5f);
	if (TrailEnd <= TrailBegin + 0.5f) return;

	int32 DecalCount = 0;
	for (int32 TrailIdx = 0; TrailIdx < 2; ++TrailIdx)
	{
		for (int32 Seg = 0; Seg < NumPrefixSegs; ++Seg)
		{
			const float SegStart = SegStartS[Seg];
			const float SegEnd = SegStart + SegLen[Seg];
			if (SegLen[Seg] < 0.5f) continue;
			const float Cut0 = FMath::Max(TrailBegin, SegStart);
			const float Cut1 = FMath::Min(TrailEnd, SegEnd);
			if (Cut1 - Cut0 < 0.5f) continue;
			const FColoredPoint& A = RoutePoints[Seg];
			const FColoredPoint& B = RoutePoints[Seg + 1];
			const float TanX = (B.X - A.X) / SegLen[Seg];
			const float TanZ = (B.Z - A.Z) / SegLen[Seg];
			const float NrmX = -TanZ;
			const float NrmZ = TanX;
			// 不在折点前后外延重叠：每段用 GTrailPhaseM 把贴图首尾对齐到掩码空白带，避免折角双画/切印。
			const float SpanStart = Cut0;
			const float SpanEnd = Cut1;
			const float SpanLen = SpanEnd - SpanStart;
			const float MidS = 0.5f * (SpanStart + SpanEnd);
			const float MidT = MidS - SegStart;
			const float LatM = (TrailIdx == 0) ? TrailLatWenwang(MidS) : TrailLatFollower(MidS);
			const float CenterX = A.X + TanX * MidT + NrmX * LatM;
			const float CenterZ = A.Z + TanZ * MidT + NrmZ * LatM;
			float MinH = 1.0e9f;
			float MaxH = -1.0e9f;
			for (int32 Along = -2; Along <= 2; ++Along)
			{
				for (int32 Across = -1; Across <= 1; ++Across)
				{
					const float AlongM = (static_cast<float>(Along) * 0.25f) * SpanLen;
					const float AcrossM = static_cast<float>(Across) * BandHalfM;
					const float Px = CenterX + TanX * AlongM + NrmX * AcrossM;
					const float Pz = CenterZ + TanZ * AlongM + NrmZ * AcrossM;
					const float H = RenderedGroundHeightM(Px, Pz);
					MinH = FMath::Min(MinH, H);
					MaxH = FMath::Max(MaxH, H);
				}
			}
			const float MidH = 0.5f * (MinH + MaxH);
			const float DepthHalfM = 0.5f * (MaxH - MinH) + 2.0f;
			// Decal 本地 X=向下投射方向，本地 Y=路线右法向，Z=X×Y 即路线切向（U=切向/V=横带）。
			const FVector XAxis(0.0f, 0.0f, -1.0f);
			const FVector YAxis(NrmX, NrmZ, 0.0f);
			const FRotator Rot = FRotationMatrix::MakeFromXY(XAxis, YAxis).Rotator();
			UMaterialInstanceDynamic* TrailMID = UMaterialInstanceDynamic::Create(BaseMI[TrailIdx], this);
			if (!TrailMID) continue;
			TrailMID->SetScalarParameterValue(FName(TEXT("TrailVOffset")), GTrailPhaseM[TrailIdx][Seg] / TileM);
			TrailMID->SetScalarParameterValue(FName(TEXT("TrailVScale")), SpanLen / TileM);
			UDecalComponent* Decal = NewObject<UDecalComponent>(this);
			if (!Decal) continue;
			Decal->SetMobility(EComponentMobility::Movable);
			Decal->SetupAttachment(SceneRoot);
			Decal->DecalSize = FVector(DepthHalfM * 100.0f, BandHalfM * 100.0f, SpanLen * 50.0f);
			Decal->SetDecalMaterial(TrailMID);
			Decal->SetFadeScreenSize(0.0005f);
			Decal->SetSortOrder(2);
			Decal->RegisterComponent();
			Decal->SetWorldLocationAndRotation(FVector(CenterX * 100.0f, CenterZ * 100.0f, MidH * 100.0f), Rot);
			MaterialRoots.Add(TrailMID);
			++DecalCount;
		}
	}
	UE_LOG(LogThreeBody, Log, TEXT("Land Opening 脚印贴花：%d 块 Deferred Decal（2 串 × 金线分段，16m 周期条带；无多边形靴印/无碰撞）。"), DecalCount);
}

// ============================================================================
// 5. 稀疏枯草：每簇 4~6 片细长叶片，风偏倾斜，低饱和枯黄/灰绿
// ============================================================================

void AThreeBodyWorldDirector::BuildDryGrass()
{
	const uint32 Hex[4] = { 0xA8946Au, 0xBFAF86u, 0x7C7252u, 0x6B6048u };
	UInstancedStaticMeshComponent* ISM[4] = { nullptr, nullptr, nullptr, nullptr };
	// 细长 CubeMesh 叶片（12 三角形/片），低配下约 1.2 千片也只有约 1.5 万三角形。
	for (int32 I = 0; I < 4; ++I) ISM[I] = NewISM(CubeMesh, Hex[I], false);

	FRandomStream Rng(0x9A551);
	int32 TuftCount = 0;
	int32 BladeCount = 0;

	auto AddTuft = [&](float Cx, float Cz)
	{
		if (Cx < TerrainOriginX + 5.0f || Cx > 763.0f || Cz < TerrainOriginZ + 5.0f || Cz > 379.0f) return;
		if (!IsDryLand(Cx, Cz, 1.05f)) return;
		if (ThreeBody::SlopeAt(Cx, Cz) > 0.42f) return;
		if (DistToBurnPit(Cx, Cz) < 7.2f) return;
		if (ThreeBody::RouteDist(Cx, Cz) < 1.55f) return;
		if (ThreeBodyLand::DistanceToTrail(Cx, Cz) < 0.58f) return;
		if (IsNearAnyTree(Cx, Cz, 0.5f)) return;
		if (IsNearPickup(Cx, Cz, 0.6f)) return;
		if (IsNearFigureOrSpawn(Cx, Cz, 1.2f)) return;

		const int32 Blades = 4 + ((Rng.FRand() < 0.55f) ? 1 : 0) + ((Rng.FRand() < 0.20f) ? 1 : 0);
		const float TuftHeight = Rng.FRandRange(0.26f, 0.58f);
		const float TuftRadius = Rng.FRandRange(0.07f, 0.17f);
		const float CIRoll = Rng.FRand();
		const int32 BaseCI = (CIRoll < 0.38f) ? 0 : ((CIRoll < 0.62f) ? 1 : ((CIRoll < 0.85f) ? 2 : 3));
		for (int32 B = 0; B < Blades; ++B)
		{
			const float A = Rng.FRandRange(0.0f, 2.0f * PI);
			const float R = TuftRadius * FMath::Sqrt(Rng.FRand());
			const float X = Cx + FMath::Cos(A) * R;
			const float Z = Cz + FMath::Sin(A) * R;
			const float G = ThreeBodyLand::VisualHeightM(X, Z) - 0.01f;
			const float Hgt = TuftHeight * Rng.FRandRange(0.62f, 1.15f) * ((B == 0) ? 1.25f : 1.0f);
			const float Wid = Rng.FRandRange(0.018f, 0.034f);
			const float Thk = Rng.FRandRange(0.004f, 0.007f);
			const float TiltPitch = Rng.FRandRange(-24.0f, 24.0f) + 8.0f;
			const float TiltRoll = Rng.FRandRange(-24.0f, 24.0f) - 6.0f;
			const FRotator Rot(TiltPitch, Rng.FRandRange(0.0f, 360.0f), TiltRoll);
			const FVector Axis = Rot.RotateVector(FVector(0.0f, 0.0f, 1.0f));
			const FVector Center(X * 100.0f, Z * 100.0f, G * 100.0f + Axis.Z * Hgt * 50.0f);
			const int32 CI = FMath::Clamp(BaseCI + ((Rng.FRand() < 0.25f) ? 1 : 0), 0, 3);
			if (ISM[CI])
			{
				ISM[CI]->AddInstance(FTransform(Rot, Center, FVector(Wid, Thk, Hgt)), false);
				++BladeCount;
			}
		}
		++TuftCount;
	};

	// A–B 焦点区：偏潮湿/凹地噪声带内成簇，保持稀疏
	for (int32 Attempt = 0; Attempt < 460 && TuftCount < 110; ++Attempt)
	{
		const float X = Rng.FRandRange(-760.0f, -380.0f);
		const float Z = Rng.FRandRange(16.0f, 292.0f);
		const float Moist = ThreeBody::VNoise(X * 0.034f + 5.3f, Z * 0.034f - 2.7f);
		if (Moist < 0.50f) continue;
		AddTuft(X, Z);
		if (Rng.FRand() < 0.35f)
		{
			const float A = Rng.FRandRange(0.0f, 2.0f * PI);
			AddTuft(X + FMath::Cos(A) * Rng.FRandRange(0.35f, 0.65f), Z + FMath::Sin(A) * Rng.FRandRange(0.35f, 0.65f));
		}
	}

	// 全图其余区域：稀疏点缀
	for (float Gz = -360.0f; Gz < 370.0f && TuftCount < 230; Gz += 22.0f)
	{
		for (float Gx = -750.0f; Gx < 750.0f && TuftCount < 230; Gx += 24.0f)
		{
			if (Rng.FRand() > 0.30f) continue;
			const float X = Gx + Rng.FRandRange(-9.0f, 9.0f);
			const float Z = Gz + Rng.FRandRange(-9.0f, 9.0f);
			const float Moist = ThreeBody::VNoise(X * 0.03f - 3.1f, Z * 0.03f + 8.4f);
			if (Moist < 0.46f) continue;
			AddTuft(X, Z);
		}
	}
	UE_LOG(LogThreeBody, Verbose, TEXT("Land 稀疏枯草：%d 簇 / %d 片。"), TuftCount, BladeCount);
}

// ============================================================================
// 6. B 枯树火场焦土：焦土/灰烬/碎炭斑由地形顶点连续掩码（BurnWeight/BurnTone）+ 新母材质
//    世界坐标连续大中尺度噪声生成；不创建任何 Cylinder 圆片、悬空叠片或放射烟炱条，
//    仅保留 24 段半埋 3D 碎炭（无碰撞/无投影）作为接地实物细节。
// ============================================================================

void AThreeBodyWorldDirector::BuildScorchedEarth()
{
	// B 火塘焦土/灰烬/碎炭斑已完全写入地形顶点连续掩码（BurnWeight/BurnTone），由
	// M_ChaogeTerrain_Blend 按世界坐标连续大中尺度噪声生成不规则焦土、灰烬与碎炭屑；
	// 此处不再创建任何 Cylinder 圆片、悬空叠片或放射烟炱条，只保留少量半埋 3D 碎炭接地。
	const float FireX = -503.0f;
	const float FireZ = 86.0f;
	UInstancedStaticMeshComponent* CharISM[2] = { nullptr, nullptr };
	CharISM[0] = NewISM(CubeMesh, 0x2C221Cu, false);
	CharISM[1] = NewISM(CubeMesh, 0x403023u, false);

	FRandomStream Rng(0x0B5C0);
	int32 CharCount = 0;
	for (int32 I = 0; I < 24; ++I)
	{
		const float A = Rng.FRandRange(0.0f, 2.0f * PI);
		const float R = 0.8f + 5.6f * FMath::Sqrt(Rng.FRand());
		const float X = FireX + FMath::Cos(A) * R;
		const float Z = FireZ + FMath::Sin(A) * R;
		const float Len = Rng.FRandRange(0.18f, 0.62f);
		const float Thk = Rng.FRandRange(0.026f, 0.058f);
		const float G = FineRenderedHeightM(X, Z);
		const FVector N = ThreeBodyLand::VisualNormal(X, Z);
		const float Yaw = A + Rng.FRandRange(-1.15f, 1.15f);
		FVector Fwd(FMath::Cos(Yaw), FMath::Sin(Yaw), 0.0f);
		Fwd = (Fwd - N * FVector::DotProduct(Fwd, N)).GetSafeNormal();
		if (Fwd.SizeSquared() < 0.5f) Fwd = FVector(1.0f, 0.0f, 0.0f);
		const FRotator Rot = FRotationMatrix::MakeFromZX(N, Fwd).Rotator();
		// 半埋进精细地表：沿法向只露约 0.3~0.8 cm，避免看似悬空
		const FVector Center = FVector(X * 100.0f, Z * 100.0f, G * 100.0f) + N * (Thk * 10.0f);
		if (UInstancedStaticMeshComponent* ISM = CharISM[I % 2])
		{
			ISM->AddInstance(FTransform(Rot, Center, FVector(Len, Thk, Thk * 0.45f)), false);
			++CharCount;
		}
	}
	UE_LOG(LogThreeBody, Verbose, TEXT("Land 焦土：顶点/材质连续焦土灰烬 + %d 段半埋碎炭（0 圆片 / 0 悬空叠片）。"), CharCount);
}
