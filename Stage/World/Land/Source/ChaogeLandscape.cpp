#include "ChaogeWorldDirector.h"
#include "ChaogeMath.h"
#include "ChaogeLandscape.h"
#include "ChaogeUE5.h"
#include "Generated/ChaogeWorldData.h"

#include "ProceduralMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/StaticMesh.h"
#include "UObject/UObjectGlobals.h"

using namespace ChaogeWorldData;
using namespace ChaogeLand;

// ============================================================================
// ChaogeLand 公共查询：调色板 / 视觉地表高度与法线 / 脚印带净空
// ============================================================================

uint32 ChaogeLand::PaletteHex(int32 Index)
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

float ChaogeLand::VisualHeightM(float X, float Z)
{
	const float Base = Chaoge::TerrainHeightM(X, Z);
	// 只做 0~4.6 cm 的细碎粗糙起伏：打破光滑三角面高光，又不会让脚底明显悬空/陷入。
	const float Micro = 0.032f * Chaoge::VNoise(X * 0.42f + 13.7f, Z * 0.42f - 5.9f)
		+ 0.014f * Chaoge::VNoise(X * 1.15f - 8.3f, Z * 1.15f + 4.1f);
	const bool bFine = (X >= FineX0 && X <= FineX1 && Z >= FineZ0 && Z <= FineZ1);
	return Base + Micro + (bFine ? FineLift : 0.0f);
}

FVector ChaogeLand::VisualNormal(float X, float Z)
{
	const float E = 0.75f;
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
		const float H = Chaoge::TerrainHeightM(X, Z);
		if (Chaoge::LakeQ(HotWater, X, Z) < Margin && H < HotWater.Y + 0.35f) return false;
		if (Chaoge::LakeQ(SoakWater, X, Z) < Margin && H < SoakWater.Y + 0.35f) return false;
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

	/**
	 * 地表三角面的调色板索引。
	 * 输入为三角形质心（米）。综合：大尺度暖/冷分区、A 灰白霜区、B 火场焦土、坡度层理、
	 * 凹地/朝北坡挂霜与风蚀条纹，全部由现有 BasicShapeMaterial 的颜色分区真实显示。
	 */
	int32 PickTerrainPalette(float X, float Z)
	{
		const float H = Chaoge::TerrainHeightM(X, Z);
		const float Slope = Chaoge::SlopeAt(X, Z);
		const float DhDz = (Chaoge::TerrainHeightM(X, Z + 1.5f) - Chaoge::TerrainHeightM(X, Z - 1.5f)) / 3.0f;
		const float Ny = -DhDz; // 法线 Y 分量：北为 -Y，朝北坡 Ny < 0

		const float NLow = Chaoge::Fbm3(X * 0.0062f + 17.3f, Z * 0.0062f - 9.1f);
		const float NMid = Chaoge::Fbm3(X * 0.027f - 4.2f, Z * 0.027f + 6.8f);
		const float NHi = Chaoge::VNoise(X * 0.115f + 3.1f, Z * 0.115f - 7.7f);
		const float Grain = Chaoge::Hash2(FMath::FloorToInt(X * 1.55f + 97.0f), FMath::FloorToInt(Z * 1.55f - 41.0f));

		const float DBx = X + 496.0f;
		const float DBz = Z - 96.0f;
		const float BWeight = 1.0f - Chaoge::SmoothStep(30.0f, 110.0f, FMath::Sqrt(DBx * DBx + DBz * DBz));

		// 1) B 枯树火塘：不规则焦土核心（边缘破碎，不画成规则圆）
		{
			const float Bx = X + 503.0f;
			const float Bz = Z - 86.0f;
			const float Dist = FMath::Sqrt(Bx * Bx + Bz * Bz);
			const float Ang = FMath::Atan2(Bz, Bx);
			const float BurnR = 5.9f + 1.7f * FMath::Sin(Ang * 3.0f + 0.7f) + 1.0f * FMath::Sin(Ang * 7.0f - 1.2f) + 1.6f * (NMid - 0.5f);
			if (Dist < BurnR)
			{
				const float Core = 1.0f - Chaoge::SmoothStep(BurnR * 0.30f, BurnR, Dist);
				const float P = NHi * 0.52f + Grain * 0.48f - Core * 0.22f;
				if (P < 0.34f) return P_Scorch;
				if (P < 0.55f) return P_Char;
				if (P < 0.74f) return P_Ash;
				return P_DarkEarth;
			}
		}

		// 2) A 灰白曙光权重：沿金线前两段（出生点 → 冻土坎）渐弱
		float AS = 0.0f;
		float ALat = 0.0f;
		const float ADist = NearestOnGoldPrefix(X, Z, AS, ALat);
		const float AWeight = (AS <= 150.0f) ? (1.0f - Chaoge::SmoothStep(26.0f, 112.0f, ADist)) : 0.0f;

		// 3) 大尺度暖/冷分区：与 terrain.png 一致，西南偏暖赭，中东部偏冷灰蓝
		float Warm = 0.60f - (X + 768.0f) * 0.00036f + (Z + 384.0f) * 0.00012f
			+ 0.55f * (NLow - 0.5f) + 0.30f * (NMid - 0.5f);
		Warm = Warm * (1.0f - 0.48f * AWeight) + 0.10f * AWeight + 0.20f * BWeight;
		Warm = FMath::Clamp(Warm, 0.0f, 1.0f);

		// 4) 火场外围零散炭斑
		if (BWeight > 0.20f && NMid > 0.60f && NHi > 0.55f && Slope < 0.32f)
		{
			return (Grain > 0.5f) ? P_Char : P_Scorch;
		}

		// 5) 挂霜评分：冷色区 + A 权重 + 朝北坡 + 凹地 + 风蚀吹雪条纹
		const float HAvg = 0.25f * (
			Chaoge::TerrainHeightM(X + 12.0f, Z) + Chaoge::TerrainHeightM(X - 12.0f, Z)
			+ Chaoge::TerrainHeightM(X, Z + 12.0f) + Chaoge::TerrainHeightM(X, Z - 12.0f));
		const float Concave = FMath::Clamp((HAvg - H) / 2.4f, -1.0f, 1.0f);
		const float NorthFace = FMath::Clamp(-Ny * 1.8f + 0.12f, -0.2f, 1.0f);
		const float Streak = Chaoge::VNoise(X * 0.017f + Z * 0.048f + 9.0f, Z * 0.010f - X * 0.004f + 2.0f);
		const float FrostScore = (1.0f - Warm) * 0.78f + 0.36f * AWeight + 0.20f * NorthFace + 0.28f * Concave
			+ 0.40f * (NMid - 0.5f) + 0.22f * (NLow - 0.5f) + 0.26f * (Streak - 0.5f) - Slope * 0.58f;

		// 6) 干枯草地表的灰橄榄土斑
		if (Slope < 0.30f && FrostScore < 0.50f && NMid > 0.54f && NMid < 0.68f && NHi > 0.44f && NHi < 0.68f)
		{
			return P_DryOlive;
		}

		// 7) 陡坡风蚀层理：按高度/噪声分带交替岩色、赭石与挂霜带
		if (Slope > 0.58f + 0.20f * (NMid - 0.5f))
		{
			const float Band = H * 0.46f + NMid * 2.2f + X * 0.013f - Z * 0.009f;
			const float F = Band - FMath::FloorToFloat(Band);
			if (F < 0.15f) return (FrostScore > 0.62f) ? P_Basalt : P_RockDark;
			if (F < 0.29f) return (NHi > 0.52f) ? P_Sienna : P_Ochre;
			if (F < 0.45f) return P_RockMid;
			if (F < 0.60f) return P_RockLight;
			if (F < 0.74f) return (FrostScore > 0.48f) ? P_FrostBlue : P_WarmSlate;
			if (F < 0.87f) return P_Umber;
			return (FrostScore > 0.55f) ? P_Frost : P_RockMid;
		}

		// 8) 平缓地：霜雪 → 霜蓝 → 冻泥 → 暖赭/冷砾
		const float Pick = NHi * 0.60f + Grain * 0.40f + (NMid - 0.5f) * 0.36f;
		if (FrostScore > 0.86f) return (Grain > 0.42f) ? P_Snow : P_Frost;
		if (FrostScore > 0.70f) return (Pick > 0.50f) ? P_Frost : P_FrostBlue;
		if (FrostScore > 0.54f) return (Pick > 0.60f) ? P_FrostBlue : P_ColdMud;

		if (Warm > 0.52f)
		{
			const float W = (Warm - 0.52f) / 0.48f;
			const float T = Pick + 0.20f * (W - 0.5f) - 0.16f * FMath::Clamp(Slope * 1.5f - 0.3f, 0.0f, 0.45f);
			if (T < 0.23f) return P_Sienna;
			if (T < 0.39f) return P_Umber;
			if (T < 0.54f) return P_Rust;
			if (T < 0.68f) return P_Ochre;
			if (T < 0.82f) return P_Sand;
			return (NHi > 0.55f) ? P_WarmGrey : P_Ochre;
		}

		const float T = Pick + 0.16f * (0.52f - Warm);
		if (T < 0.23f) return P_Slate;
		if (T < 0.41f) return P_CoolGravel;
		if (T < 0.57f) return P_ColdMud;
		if (T < 0.71f) return P_WarmSlate;
		if (T < 0.83f) return P_WarmGrey;
		return (Grain > 0.5f) ? P_FrostBlue : P_CoolGravel;
	}
}

float ChaogeLand::DistanceToTrail(float X, float Z)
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

void AChaogeWorldDirector::BuildLandscapeDetail()
{
	BuildVisualTerrain();
	BuildStrataOutcrops();
	BuildClusteredGravel();
	BuildFootprintTrails();
	BuildDryGrass();
	BuildScorchedEarth();
	UE_LOG(LogChaoge, Log, TEXT("Land 地表细节完成：程序化网格 %d，实例化组件 %d。"), MeshRoots.Num(), InstancedRoots.Num());
}

// ============================================================================
// 1. 可见地表：粗网格 2 块（3 m）+ A–B 焦点精修覆盖层 1 块（2 m）
//    每块按调色板拆成多个 PMC Section，每个 Section 使用独立 BasicShapeMaterial 颜色。
//    不创建碰撞；原 72 块碰撞地形仍由 BuildTerrain() 提供。
// ============================================================================

void AChaogeWorldDirector::BuildVisualTerrain()
{
	struct FTileSpec
	{
		float X0;
		float Z0;
		float X1;
		float Z1;
		float Step;
		float Lift;
		bool bCastShadow;
	};
	const FTileSpec Tiles[3] =
	{
		{ -768.0f, -384.0f, 0.0f, 384.0f, 3.0f, 0.0f, true },
		{ 0.0f, -384.0f, 768.0f, 384.0f, 3.0f, 0.0f, true },
		{ FineX0, FineZ0, FineX1, FineZ1, FineStep, FineLift, false }
	};

	for (const FTileSpec& Tile : Tiles)
	{
		const int32 NX = FMath::Max(1, FMath::RoundToInt((Tile.X1 - Tile.X0) / Tile.Step));
		const int32 NZ = FMath::Max(1, FMath::RoundToInt((Tile.Z1 - Tile.Z0) / Tile.Step));
		const int32 W = NX + 1;
		const int32 H = NZ + 1;
		TArray<FVector> GV;
		TArray<FVector> GN;
		TArray<FVector2D> GUV;
		GV.Reserve(W * H);
		GN.Reserve(W * H);
		GUV.Reserve(W * H);
		for (int32 Iz = 0; Iz < H; ++Iz)
		{
			const float Z = Tile.Z0 + (Tile.Z1 - Tile.Z0) * static_cast<float>(Iz) / static_cast<float>(NZ);
			for (int32 Ix = 0; Ix < W; ++Ix)
			{
				const float X = Tile.X0 + (Tile.X1 - Tile.X0) * static_cast<float>(Ix) / static_cast<float>(NX);
				const float Y = ChaogeLand::VisualHeightM(X, Z) + Tile.Lift;
				GV.Add(FVector(X * 100.0f, Z * 100.0f, Y * 100.0f));
				GN.Add(ChaogeLand::VisualNormal(X, Z));
				GUV.Add(FVector2D(X * 0.08f, Z * 0.08f));
			}
		}

		TArray<TArray<int32>> SectionTris;
		SectionTris.SetNum(static_cast<int32>(P_Count));
		for (int32 Iz = 0; Iz < NZ; ++Iz)
		{
			for (int32 Ix = 0; Ix < NX; ++Ix)
			{
				const int32 A = Iz * W + Ix;
				const int32 B = A + 1;
				const int32 C = A + W;
				const int32 D = C + 1;
				const int32 Tri[2][3] = { { A, B, C }, { B, D, C } };
				for (int32 T = 0; T < 2; ++T)
				{
					const FVector& P0 = GV[Tri[T][0]];
					const FVector& P1 = GV[Tri[T][1]];
					const FVector& P2 = GV[Tri[T][2]];
					const float Cx = (P0.X + P1.X + P2.X) * (1.0f / 300.0f);
					const float Cz = (P0.Y + P1.Y + P2.Y) * (1.0f / 300.0f);
					const int32 Pal = PickTerrainPalette(Cx, Cz);
					TArray<int32>& Tris = SectionTris[Pal];
					Tris.Add(Tri[T][0]);
					Tris.Add(Tri[T][1]);
					Tris.Add(Tri[T][2]);
				}
			}
		}

		UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(this);
		if (!PMC) continue;
		PMC->SetMobility(EComponentMobility::Movable);
		PMC->SetupAttachment(SceneRoot);
		PMC->RegisterComponent();
		PMC->bUseAsyncCooking = false;
		PMC->bUseComplexAsSimpleCollision = false;
		PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PMC->SetGenerateOverlapEvents(false);
		PMC->SetCastShadow(Tile.bCastShadow);
		PMC->SetReceivesDecals(false);
		MeshRoots.Add(PMC);

		int32 Section = 0;
		for (int32 Pal = 0; Pal < static_cast<int32>(P_Count); ++Pal)
		{
			const TArray<int32>& Tris = SectionTris[Pal];
			if (Tris.Num() == 0) continue;
			TArray<int32> Remap;
			Remap.Init(-1, GV.Num());
			TArray<FVector> LVerts;
			TArray<FVector> LNormals;
			TArray<FVector2D> LUVs;
			TArray<FLinearColor> LColors;
			TArray<FProcMeshTangent> LTangents;
			TArray<int32> LTris;
			const int32 VCount = Tris.Num();
			LVerts.Reserve(VCount);
			LNormals.Reserve(VCount);
			LUVs.Reserve(VCount);
			LColors.Reserve(VCount);
			LTangents.Reserve(VCount);
			LTris.Reserve(VCount);
			for (int32 K = 0; K < VCount; ++K)
			{
				const int32 G = Tris[K];
				int32 L = Remap[G];
				if (L < 0)
				{
					L = LVerts.Num();
					Remap[G] = L;
					LVerts.Add(GV[G]);
					LNormals.Add(GN[G]);
					LUVs.Add(GUV[G]);
					LColors.Add(FLinearColor::White);
					LTangents.Add(FProcMeshTangent(1.0f, 0.0f, 0.0f));
				}
				LTris.Add(L);
			}
			PMC->CreateMeshSection_LinearColor(Section, LVerts, LTris, LNormals, LUVs, LColors, LTangents, false, false);
			if (UMaterialInstanceDynamic* Mat = GetMaterialHex(PaletteHex(Pal)))
			{
				PMC->SetMaterial(Section, Mat);
			}
			++Section;
		}
	}
}

// ============================================================================
// 2. 风蚀层岩：扁平透镜层片 + 棱角石板交替叠置，贴地并沿等高走向
// ============================================================================

void AChaogeWorldDirector::BuildStrataOutcrops()
{
	const uint32 LensHex[6] = { 0x8A7F71u, 0xA97B52u, 0x5F5B56u, 0x95613Fu, 0x3C3B3Cu, 0xBFCDD4u };
	const uint32 SlabHex[5] = { 0x8A7F71u, 0x9C724Eu, 0x5F5B56u, 0x3B3A3Bu, 0xC7D3D9u };
	UInstancedStaticMeshComponent* LensISM[6] = { nullptr, nullptr, nullptr, nullptr, nullptr, nullptr };
	UInstancedStaticMeshComponent* SlabISM[5] = { nullptr, nullptr, nullptr, nullptr, nullptr };
	// 层片用低面数 Cylinder（压扁的椭圆层片），棱角石板用 Cube（12 三角形），避免大量高面数 Sphere。
	for (int32 I = 0; I < 6; ++I) LensISM[I] = NewISM(CylinderMesh, LensHex[I], true);
	for (int32 I = 0; I < 5; ++I) SlabISM[I] = NewISM(CubeMesh, SlabHex[I], true);

	FRandomStream Rng(0x51A7E);
	int32 InstanceCount = 0;

	auto OneStack = [&](float Cx, float Cz, float Width, int32 Layers, float Cold, float YawRad)
	{
		const float E = 2.2f;
		const float Gx = (Chaoge::TerrainHeightM(Cx + E, Cz) - Chaoge::TerrainHeightM(Cx - E, Cz)) / (2.0f * E);
		const float Gz = (Chaoge::TerrainHeightM(Cx, Cz + E) - Chaoge::TerrainHeightM(Cx, Cz - E)) / (2.0f * E);
		const float GL = FMath::Sqrt(Gx * Gx + Gz * Gz);
		float DownX = FMath::Cos(YawRad);
		float DownZ = FMath::Sin(YawRad);
		if (GL > 0.04f)
		{
			DownX = Gx / GL;
			DownZ = Gz / GL;
		}
		const float ContourX = -DownZ;
		const float ContourZ = DownX;
		const float ContourYaw = FMath::RadiansToDegrees(FMath::Atan2(ContourZ, ContourX));
		float CurY = Chaoge::TerrainHeightM(Cx, Cz) + 0.06f;
		for (int32 L = 0; L < Layers; ++L)
		{
			const float T = (Layers > 1) ? static_cast<float>(L) / static_cast<float>(Layers - 1) : 0.0f;
			const float Thick = FMath::Lerp(0.34f, 0.17f, T) * Rng.FRandRange(0.82f, 1.18f);
			const float Down = (T - 0.30f) * Width * 0.42f + Rng.FRandRange(-0.24f, 0.24f);
			const float Along = Rng.FRandRange(-Width * 0.14f, Width * 0.14f);
			const float Px = Cx + DownX * Down + ContourX * Along;
			const float Pz = Cz + DownZ * Down + ContourZ * Along;
			const float G = ChaogeLand::VisualHeightM(Px, Pz);
			CurY = FMath::Max(CurY, G + 0.03f);
			const float Len = Width * (1.0f - 0.44f * T) * Rng.FRandRange(0.82f, 1.18f);
			const float Dep = Width * FMath::Lerp(0.44f, 0.28f, T) * Rng.FRandRange(0.82f, 1.20f);
			const FRotator Rot(Rng.FRandRange(-3.0f, 3.0f), ContourYaw + Rng.FRandRange(-8.0f, 8.0f), Rng.FRandRange(-4.0f, 4.0f));

			const float Roll = Rng.FRand();
			int32 CI;
			if (L == Layers - 1 && Roll > 0.58f) CI = (Cold > 0.42f) ? 5 : 0;
			else if (Roll < 0.20f) CI = 0;
			else if (Roll < 0.42f) CI = 1;
			else if (Roll < 0.62f) CI = 2;
			else if (Roll < 0.80f) CI = 3;
			else CI = 4;

			if ((L & 1) == 0)
			{
				if (LensISM[CI])
				{
					const float CenterY = CurY + Thick * 0.34f;
					LensISM[CI]->AddInstance(FTransform(Rot, FVector(Px * 100.0f, Pz * 100.0f, CenterY * 100.0f), FVector(Len, Dep, Thick * 1.85f)), false);
					++InstanceCount;
				}
			}
			else
			{
				const int32 SI = (CI <= 2) ? CI : ((CI == 3) ? 1 : ((CI == 4) ? 3 : 4));
				if (SlabISM[SI])
				{
					const float CenterY = CurY + Thick * 0.48f;
					SlabISM[SI]->AddInstance(FTransform(Rot, FVector(Px * 100.0f, Pz * 100.0f, CenterY * 100.0f), FVector(Len * 0.88f, Dep * 0.84f, Thick)), false);
					++InstanceCount;
				}
			}
			CurY += Thick * 0.72f;
		}
	};

	auto AddCluster = [&](float Cx, float Cz, float Width, int32 Layers, float Cold)
	{
		const float Yaw = Rng.FRandRange(0.0f, 2.0f * PI);
		OneStack(Cx, Cz, Width, Layers, Cold, Yaw);
		const float SideX = FMath::Cos(Yaw + 1.57f);
		const float SideZ = FMath::Sin(Yaw + 1.57f);
		const float Off1 = Width * Rng.FRandRange(0.48f, 0.74f);
		OneStack(Cx + SideX * Off1 + Rng.FRandRange(-0.5f, 0.5f), Cz + SideZ * Off1 + Rng.FRandRange(-0.5f, 0.5f),
			Width * Rng.FRandRange(0.50f, 0.68f), FMath::Max(2, Layers - 1 - (Rng.FRand() < 0.4f ? 1 : 0)), Cold, Yaw + Rng.FRandRange(-0.25f, 0.25f));
		if (Width > 3.2f)
		{
			const float Off2 = -Width * Rng.FRandRange(0.42f, 0.68f);
			OneStack(Cx + SideX * Off2, Cz + SideZ * Off2, Width * Rng.FRandRange(0.42f, 0.58f), FMath::Max(2, Layers - 2), Cold, Yaw + Rng.FRandRange(-0.3f, 0.3f));
		}
	};

	struct FCluster
	{
		float X;
		float Z;
		float Width;
		int32 Layers;
		float Cold;
	};
	TArray<FCluster> Clusters;
	auto TryAdd = [&](float X, float Z, float Width, int32 Layers, float Cold)
	{
		if (X < TerrainOriginX + 10.0f || X > 758.0f || Z < TerrainOriginZ + 10.0f || Z > 374.0f) return;
		if (!IsDryLand(X, Z, 1.06f)) return;
		if (Chaoge::RouteDist(X, Z) < 3.8f) return;
		if (DistToBurnPit(X, Z) < 8.8f) return;
		if (IsNearAnyTree(X, Z, 1.6f)) return;
		if (IsNearPickup(X, Z, 1.8f)) return;
		if (IsNearFigureOrSpawn(X, Z, 3.2f)) return;
		Clusters.Add(FCluster{ X, Z, Width, Layers, Cold });
	};

	// A 灰白曙光 → B 枯树火场：手选离路线 4 m 以外的视廊两侧
	TryAdd(-728.0f, 216.0f, 4.6f, 6, 0.85f);
	TryAdd(-714.0f, 176.0f, 3.8f, 5, 0.80f);
	TryAdd(-674.0f, 214.0f, 4.2f, 6, 0.75f);
	TryAdd(-646.0f, 166.0f, 3.4f, 5, 0.55f);
	TryAdd(-636.0f, 136.0f, 3.0f, 4, 0.50f);
	TryAdd(-604.0f, 76.0f, 4.4f, 6, 0.45f);
	TryAdd(-566.0f, 152.0f, 4.0f, 5, 0.55f);
	TryAdd(-534.0f, 158.0f, 3.4f, 5, 0.50f);
	TryAdd(-520.0f, 62.0f, 4.8f, 6, 0.35f);
	TryAdd(-470.0f, 58.0f, 4.2f, 5, 0.35f);
	TryAdd(-460.0f, 118.0f, 3.8f, 5, 0.35f);
	TryAdd(-544.0f, 104.0f, 3.0f, 4, 0.40f);
	TryAdd(-512.0f, 66.0f, 3.4f, 5, 0.35f);

	// C 缩影岩 → 断层两侧的层岩唇
	TryAdd(-236.0f, 142.0f, 4.2f, 5, 0.60f);
	TryAdd(-212.0f, 104.0f, 3.8f, 5, 0.55f);
	TryAdd(-182.0f, 134.0f, 4.4f, 6, 0.55f);
	TryAdd(-164.0f, 94.0f, 3.6f, 5, 0.50f);
	TryAdd(-134.0f, 110.0f, 4.0f, 5, 0.50f);
	TryAdd(-108.0f, 68.0f, 3.8f, 5, 0.45f);
	TryAdd(-84.0f, 46.0f, 3.6f, 4, 0.45f);
	TryAdd(-62.0f, 44.0f, 3.2f, 4, 0.45f);

	// 两片湖岸的层岩露头
	for (int32 LakeIdx = 0; LakeIdx < 2; ++LakeIdx)
	{
		const FWaterDef& W = (LakeIdx == 0) ? HotWater : SoakWater;
		for (int32 K = 0; K < 14; ++K)
		{
			const float A = 2.0f * PI * (static_cast<float>(K) + 0.35f) / 14.0f + LakeIdx * 0.4f;
			const float X = W.X + FMath::Cos(A) * W.Rx * 1.13f;
			const float Z = W.Z + FMath::Sin(A) * W.Rz * 1.13f;
			if (Chaoge::LakeQ(W, X, Z) < 1.04f) continue;
			if ((K & 1) == 0) TryAdd(X, Z, 3.2f + 0.5f * static_cast<float>(K % 3), 4 + (K % 2), 0.60f);
		}
	}

	// 全图陡坡/坡折带确定性散布
	for (float Gz = -340.0f; Gz < 350.0f; Gz += 46.0f)
	{
		for (float Gx = -740.0f; Gx < 740.0f; Gx += 52.0f)
		{
			if (Rng.FRand() > 0.34f) continue;
			const float Jx = Gx + Rng.FRandRange(-19.0f, 19.0f);
			const float Jz = Gz + Rng.FRandRange(-19.0f, 19.0f);
			const float Slope = Chaoge::SlopeAt(Jx, Jz);
			if (Slope < 0.30f || Slope > 1.25f) continue;
			const float Cold = FMath::Clamp(0.25f + 0.55f * (Jx + 768.0f) / 1536.0f + (Jz < 0.0f ? 0.10f : 0.0f), 0.0f, 1.0f);
			TryAdd(Jx, Jz, 3.0f + Rng.FRandRange(0.0f, 2.2f), 4 + ((Rng.FRand() < 0.4f) ? 1 : 0), Cold);
		}
	}

	for (const FCluster& C : Clusters)
	{
		AddCluster(C.X, C.Z, C.Width, C.Layers, C.Cold);
	}
	UE_LOG(LogChaoge, Verbose, TEXT("Land 风蚀层岩：%d 簇 / %d 实例。"), Clusters.Num(), InstanceCount);
}

// ============================================================================
// 3. 自然聚簇碎石：大小幂律分布、半埋贴地，避开路线色带与两串脚印
// ============================================================================

void AChaogeWorldDirector::BuildClusteredGravel()
{
	const uint32 Hex[6] = { 0x8C6E56u, 0x9C7A5Cu, 0x77736Cu, 0x5A6068u, 0xB9C4C9u, 0x4A4642u };
	UInstancedStaticMeshComponent* ISM[6] = { nullptr, nullptr, nullptr, nullptr, nullptr, nullptr };
	// 碎石全部用 12 三角形的 CubeMesh 做随机压扁/倾斜，几千颗也只有约 3 万三角形。
	for (int32 I = 0; I < 6; ++I) ISM[I] = NewISM(CubeMesh, Hex[I], false);

	FRandomStream Rng(0x6A2E1);
	int32 InstanceCount = 0;

	auto ColdAt = [](float X)
	{
		return FMath::Clamp((X + 768.0f) / 1536.0f + 0.15f, 0.0f, 1.0f);
	};

	auto SpawnCluster = [&](float Cx, float Cz, float Radius, int32 Count, float ColdBias)
	{
		for (int32 K = 0; K < Count; ++K)
		{
			const float A = Rng.FRandRange(0.0f, 2.0f * PI);
			const float R = Radius * FMath::Sqrt(Rng.FRand()) * (0.6f + 0.4f * Rng.FRand());
			const float X = Cx + FMath::Cos(A) * R;
			const float Z = Cz + FMath::Sin(A) * R;
			if (X < TerrainOriginX + 4.0f || X > 764.0f || Z < TerrainOriginZ + 4.0f || Z > 380.0f) continue;
			if (!IsDryLand(X, Z, 1.04f)) continue;
			if (Chaoge::RouteDist(X, Z) < 1.35f) continue;
			if (ChaogeLand::DistanceToTrail(X, Z) < 0.58f) continue;
			if (DistToBurnPit(X, Z) < 6.4f) continue;
			if (IsNearAnyTree(X, Z, 0.35f)) continue;
			if (IsNearPickup(X, Z, 0.7f)) continue;
			if (IsNearFigureOrSpawn(X, Z, 1.0f)) continue;

			const float SizeRoll = FMath::Pow(Rng.FRand(), 2.4f);
			const float RadiusM = FMath::Lerp(0.045f, 0.30f, SizeRoll) * ((K == 0) ? 1.45f : 1.0f);
			const float Squash = Rng.FRandRange(0.65f, 1.0f);
			const float HalfHeight = RadiusM * Rng.FRandRange(0.55f, 0.95f);
			const float G = ChaogeLand::VisualHeightM(X, Z);
			const float Y = G + HalfHeight * 0.42f;
			const FRotator Rot(Rng.FRandRange(-12.0f, 12.0f), Rng.FRandRange(0.0f, 360.0f), Rng.FRandRange(-12.0f, 12.0f));

			const float Roll = Rng.FRand();
			int32 CI;
			if (Roll < 0.16f + 0.30f * ColdBias) CI = 4;
			else if (Roll < 0.42f + 0.15f * ColdBias) CI = 3;
			else if (Roll < 0.62f) CI = 2;
			else if (Roll < 0.80f) CI = 0;
			else if (Roll < 0.93f) CI = 1;
			else CI = 5;

			if (ISM[CI])
			{
				ISM[CI]->AddInstance(FTransform(Rot, FVector(X * 100.0f, Z * 100.0f, Y * 100.0f), FVector(RadiusM * 2.0f, RadiusM * 2.0f * Squash, HalfHeight * 2.0f)), false);
				++InstanceCount;
			}
		}
	};

	// A–B 路线两侧的碎石带（脚印在左侧，碎石优先落在右侧或更外侧）
	const float PrefixLen = GoldPrefixLength();
	bool bRightSide = true;
	for (float S = 4.0f; S < PrefixLen - 4.0f; S += 3.8f)
	{
		const FGoldPathSample PS = SampleGoldPrefix(S);
		const FVector2D Nrm(-PS.Tan.Y, PS.Tan.X);
		const float Lat = bRightSide ? Rng.FRandRange(1.55f, 5.2f) : -Rng.FRandRange(3.65f, 6.8f);
		const float X = PS.Pos.X + Nrm.X * Lat + Rng.FRandRange(-0.4f, 0.4f);
		const float Z = PS.Pos.Y + Nrm.Y * Lat + Rng.FRandRange(-0.4f, 0.4f);
		SpawnCluster(X, Z, Rng.FRandRange(0.7f, 1.7f), 5 + (Rng.FRand() < 0.5f ? 1 : 0) + (Rng.FRand() < 0.25f ? 2 : 0), ColdAt(X));
		bRightSide = !bRightSide;
	}

	// A–B 焦点手选碎石群
	const float FocusSpots[][3] = {
		{ -716.0f, 210.0f, 1.6f }, { -694.0f, 186.0f, 1.4f }, { -666.0f, 202.0f, 1.5f },
		{ -640.0f, 172.0f, 1.4f }, { -624.0f, 148.0f, 1.6f }, { -592.0f, 88.0f, 1.5f },
		{ -566.0f, 138.0f, 1.8f }, { -544.0f, 118.0f, 1.5f }, { -524.0f, 74.0f, 1.7f },
		{ -480.0f, 64.0f, 1.6f }, { -462.0f, 102.0f, 1.5f }, { -520.0f, 104.0f, 1.5f },
		{ -534.0f, 84.0f, 1.4f }, { -508.0f, 74.0f, 1.3f }
	};
	for (const auto& Spot : FocusSpots)
	{
		SpawnCluster(Spot[0], Spot[1], Spot[2], 10 + static_cast<int32>(Rng.FRand() * 5.0f), ColdAt(Spot[0]));
	}

	// 全图稀疏碎石群
	for (float Gz = -372.0f; Gz < 372.0f; Gz += 21.0f)
	{
		for (float Gx = -756.0f; Gx < 756.0f; Gx += 21.0f)
		{
			if (Rng.FRand() > 0.18f) continue;
			const float X = Gx + Rng.FRandRange(-8.0f, 8.0f);
			const float Z = Gz + Rng.FRandRange(-8.0f, 8.0f);
			if (Chaoge::SlopeAt(X, Z) > 0.95f) continue;
			if (!IsDryLand(X, Z, 1.03f)) continue;
			if (Chaoge::RouteDist(X, Z) < 1.45f) continue;
			if (DistToBurnPit(X, Z) < 6.8f) continue;
			SpawnCluster(X, Z, Rng.FRandRange(0.55f, 1.5f), 4 + ((Rng.FRand() < 0.45f) ? 1 : 0) + ((Rng.FRand() < 0.2f) ? 1 : 0), ColdAt(X));
		}
	}
	UE_LOG(LogChaoge, Verbose, TEXT("Land 聚簇碎石：%d 实例。"), InstanceCount);
}

// ============================================================================
// 4. 两串可追踪脚印：周文王（步幅大、深褐靴印）+ 追随者（步幅小、冷灰靴印）
//    每只靴印是贴地靴底轮廓多边形（土缘 + 靴底），沿金线外侧并行指向 B 火场。
// ============================================================================

void AChaogeWorldDirector::BuildFootprintTrails()
{
	// 单块无碰撞 PMC、三个颜色分区（土缘 / 周文王靴印 / 追随者靴印）：
	// 每只靴印是贴合视觉地表的靴底轮廓多边形（15 顶点、14 三角形），比叠圆片更清晰且三角形更少。
	struct FSectionData
	{
		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<FVector2D> UVs;
		TArray<FLinearColor> Colors;
		TArray<FProcMeshTangent> Tangents;
		TArray<int32> Tris;
	};
	FSectionData Sections[3];

	// 靴底轮廓（单位米）：前掌宽、足弓收、后跟圆，沿前向 F 与左向 L 逆时针排列。
	static const float Outline[14][2] = {
		{ 0.215f, 0.000f }, { 0.195f, 0.060f }, { 0.130f, 0.085f }, { 0.050f, 0.080f },
		{ -0.015f, 0.050f }, { -0.070f, 0.062f }, { -0.135f, 0.045f }, { -0.160f, 0.000f },
		{ -0.135f, -0.045f }, { -0.070f, -0.062f }, { -0.015f, -0.050f }, { 0.050f, -0.080f },
		{ 0.130f, -0.085f }, { 0.195f, -0.060f }
	};

	auto AppendPrint = [&](FSectionData& Sec, const FVector2D& Center, const FVector2D& Fwd2D, const FVector2D& Nrm2D, float Scale, float LiftM)
	{
		const int32 Base = Sec.Verts.Num();
		auto MakeVert = [&](float F, float L) -> FVector
		{
			const float Px = Center.X + (Fwd2D.X * F + Nrm2D.X * L) * Scale;
			const float Pz = Center.Y + (Fwd2D.Y * F + Nrm2D.Y * L) * Scale;
			const float G = ChaogeLand::VisualHeightM(Px, Pz) + LiftM;
			return FVector(Px * 100.0f, Pz * 100.0f, G * 100.0f);
		};
		Sec.Verts.Add(MakeVert(0.0f, 0.0f));
		Sec.Normals.Add(ChaogeLand::VisualNormal(Center.X, Center.Y));
		Sec.UVs.Add(FVector2D(0.5f, 0.5f));
		Sec.Colors.Add(FLinearColor::White);
		Sec.Tangents.Add(FProcMeshTangent(1.0f, 0.0f, 0.0f));
		for (int32 I = 0; I < 14; ++I)
		{
			const FVector P = MakeVert(Outline[I][0], Outline[I][1]);
			Sec.Verts.Add(P);
			Sec.Normals.Add(ChaogeLand::VisualNormal(P.X * 0.01f, P.Y * 0.01f));
			Sec.UVs.Add(FVector2D(0.5f + Outline[I][0], 0.5f + Outline[I][1]));
			Sec.Colors.Add(FLinearColor::White);
			Sec.Tangents.Add(FProcMeshTangent(1.0f, 0.0f, 0.0f));
		}
		for (int32 I = 0; I < 14; ++I)
		{
			Sec.Tris.Add(Base);
			Sec.Tris.Add(Base + 1 + I);
			Sec.Tris.Add(Base + 1 + ((I + 1) % 14));
		}
	};

	int32 PrintCount = 0;
	auto EmitTrail = [&](bool bWenwang)
	{
		const int32 SoleSec = bWenwang ? 1 : 2;
		const float Stride = bWenwang ? 0.86f : 0.72f; // 步幅差让两串脚印可一眼区分、可追踪
		const float Scale = bWenwang ? 1.0f : 0.86f;
		int32 Step = 0;
		for (float S = TrailS0(); S <= TrailS1(); S += Stride, ++Step)
		{
			const FGoldPathSample PS = SampleGoldPrefix(S);
			const FVector2D Nrm(-PS.Tan.Y, PS.Tan.X);
			const float Side = ((Step & 1) == 0) ? 1.0f : -1.0f;
			const float FootLat = Side * (bWenwang ? 0.145f : 0.125f);
			const float TrailLat = (bWenwang ? TrailLatWenwang(S) : TrailLatFollower(S)) + FootLat;
			FVector2D Center(PS.Pos.X + Nrm.X * TrailLat, PS.Pos.Y + Nrm.Y * TrailLat);
			// 急弯处偏移曲线会向内收：按到金线中心线的实际横向距离外推，确保靴印不压到 1.25 m 半宽的路线色带。
			float ChkS = 0.0f;
			float ChkLat = 0.0f;
			NearestOnGoldPrefix(Center.X, Center.Y, ChkS, ChkLat);
			const float NeededLat = 1.60f;
			if (FMath::Abs(ChkLat) < NeededLat)
			{
				const float Push = NeededLat - FMath::Abs(ChkLat);
				const float Sign = (ChkLat <= 0.0f) ? -1.0f : 1.0f;
				Center.X += Nrm.X * Sign * Push;
				Center.Y += Nrm.Y * Sign * Push;
			}
			AppendPrint(Sections[0], Center, PS.Tan, Nrm, Scale * 1.20f, 0.014f);
			AppendPrint(Sections[SoleSec], Center, PS.Tan, Nrm, Scale, 0.026f);
			++PrintCount;
		}
	};
	EmitTrail(true);
	EmitTrail(false);

	UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(this);
	if (!PMC) return;
	PMC->SetMobility(EComponentMobility::Movable);
	PMC->SetupAttachment(SceneRoot);
	PMC->RegisterComponent();
	PMC->bUseAsyncCooking = false;
	PMC->bUseComplexAsSimpleCollision = false;
	PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	PMC->SetGenerateOverlapEvents(false);
	PMC->SetCastShadow(false);
	PMC->SetReceivesDecals(false);
	const uint32 SectionHex[3] = { 0x7B7368u, 0x241C18u, 0x1D2227u };
	int32 SectionIdx = 0;
	for (int32 I = 0; I < 3; ++I)
	{
		FSectionData& Sec = Sections[I];
		if (Sec.Tris.Num() == 0) continue;
		PMC->CreateMeshSection_LinearColor(SectionIdx, Sec.Verts, Sec.Tris, Sec.Normals, Sec.UVs, Sec.Colors, Sec.Tangents, false, false);
		if (UMaterialInstanceDynamic* Mat = GetMaterialHex(SectionHex[I]))
		{
			PMC->SetMaterial(SectionIdx, Mat);
		}
		++SectionIdx;
	}
	MeshRoots.Add(PMC);
	UE_LOG(LogChaoge, Verbose, TEXT("Land 两串脚印：%d 步（周文王 + 追随者）。"), PrintCount);
}

// ============================================================================
// 5. 稀疏枯草：每簇 4~6 片细长叶片，风偏倾斜，低饱和枯黄/灰绿
// ============================================================================

void AChaogeWorldDirector::BuildDryGrass()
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
		if (Chaoge::SlopeAt(Cx, Cz) > 0.42f) return;
		if (DistToBurnPit(Cx, Cz) < 7.2f) return;
		if (Chaoge::RouteDist(Cx, Cz) < 1.55f) return;
		if (ChaogeLand::DistanceToTrail(Cx, Cz) < 0.58f) return;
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
			const float G = ChaogeLand::VisualHeightM(X, Z) - 0.01f;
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
		const float Moist = Chaoge::VNoise(X * 0.034f + 5.3f, Z * 0.034f - 2.7f);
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
			const float Moist = Chaoge::VNoise(X * 0.03f - 3.1f, Z * 0.03f + 8.4f);
			if (Moist < 0.46f) continue;
			AddTuft(X, Z);
		}
	}
	UE_LOG(LogChaoge, Verbose, TEXT("Land 稀疏枯草：%d 簇 / %d 片。"), TuftCount, BladeCount);
}

// ============================================================================
// 6. B 枯树火场焦土：不规则炭黑/灰烬叠片 + 放射状烟炱 + 散落炭枝（全部贴地无碰撞）
// ============================================================================

void AChaogeWorldDirector::BuildScorchedEarth()
{
	const float FireX = -503.0f;
	const float FireZ = 86.0f;
	const uint32 DiscHex[4] = { 0x231D1Au, 0x32261Fu, 0x4D433Bu, 0x1B1715u }; // 炭黑 / 焦褐 / 灰烬 / 烟炱
	UInstancedStaticMeshComponent* DiscISM[4] = { nullptr, nullptr, nullptr, nullptr };
	for (int32 I = 0; I < 4; ++I) DiscISM[I] = NewISM(CylinderMesh, DiscHex[I], false);
	UInstancedStaticMeshComponent* TwigISM[2] = { nullptr, nullptr };
	TwigISM[0] = NewISM(CubeMesh, 0x241B16u, false);
	TwigISM[1] = NewISM(CubeMesh, 0x3A2A20u, false);

	FRandomStream Rng(0x0B5C0);
	int32 PatchCount = 0;

	auto AddDisc = [&](float X, float Z, float Len, float Wid, float Thick, float YawDeg, int32 CI, float LiftCm)
	{
		if (!DiscISM[CI]) return;
		const FVector N = ChaogeLand::VisualNormal(X, Z);
		const float G = ChaogeLand::VisualHeightM(X, Z);
		const float YawRad = FMath::DegreesToRadians(YawDeg);
		FVector Fwd(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0f);
		Fwd = (Fwd - N * FVector::DotProduct(Fwd, N)).GetSafeNormal();
		const FRotator Rot = FRotationMatrix::MakeFromZX(N, Fwd).Rotator();
		DiscISM[CI]->AddInstance(FTransform(Rot, FVector(X * 100.0f, Z * 100.0f, G * 100.0f) + N * LiftCm, FVector(Len, Wid, Thick)), false);
		++PatchCount;
	};

	// 叠片：中心偏炭黑，外圈偏灰烬，轮廓随火塘多瓣不规则
	for (int32 I = 0; I < 46; ++I)
	{
		const float A = Rng.FRandRange(0.0f, 2.0f * PI);
		const float R = 0.4f + 5.2f * FMath::Sqrt(Rng.FRand());
		const float Lobes = 1.0f + 0.22f * FMath::Sin(A * 3.0f + 0.7f) + 0.12f * FMath::Sin(A * 7.0f - 1.2f);
		if (R > 6.4f * Lobes) continue;
		const float X = FireX + FMath::Cos(A) * R;
		const float Z = FireZ + FMath::Sin(A) * R;
		const float Len = Rng.FRandRange(0.9f, 2.6f) * (1.0f - 0.25f * R / 6.4f);
		const float Wid = Len * Rng.FRandRange(0.45f, 0.82f);
		const float Roll = Rng.FRand();
		int32 CI;
		if (R < 1.7f) CI = (Roll < 0.55f) ? 0 : ((Roll < 0.85f) ? 3 : 1);
		else if (R < 4.2f) CI = (Roll < 0.34f) ? 0 : ((Roll < 0.62f) ? 1 : ((Roll < 0.85f) ? 2 : 3));
		else CI = (Roll < 0.45f) ? 2 : ((Roll < 0.75f) ? 1 : 0);
		AddDisc(X, Z, Len, Wid, 0.016f, FMath::RadiansToDegrees(A) + Rng.FRandRange(-18.0f, 18.0f), CI, 2.0f + 0.6f * Rng.FRand());
	}

	// 放射状烟炱拖痕
	for (int32 I = 0; I < 20; ++I)
	{
		const float A = 2.0f * PI * static_cast<float>(I) / 20.0f + Rng.FRandRange(-0.12f, 0.12f);
		const float R0 = Rng.FRandRange(2.2f, 4.6f);
		const float X = FireX + FMath::Cos(A) * R0;
		const float Z = FireZ + FMath::Sin(A) * R0;
		AddDisc(X, Z, Rng.FRandRange(2.2f, 4.0f), Rng.FRandRange(0.35f, 0.7f), 0.012f, FMath::RadiansToDegrees(A), ((I % 3) == 0) ? 3 : 0, 1.8f);
	}

	// 散落炭枝
	for (int32 I = 0; I < 34; ++I)
	{
		const float A = Rng.FRandRange(0.0f, 2.0f * PI);
		const float R = 0.8f + 5.8f * FMath::Sqrt(Rng.FRand());
		const float X = FireX + FMath::Cos(A) * R;
		const float Z = FireZ + FMath::Sin(A) * R;
		const float G = ChaogeLand::VisualHeightM(X, Z);
		const float Len = Rng.FRandRange(0.28f, 0.85f);
		const float Thk = Rng.FRandRange(0.035f, 0.075f);
		const FRotator Rot(Rng.FRandRange(-7.0f, 7.0f), Rng.FRandRange(0.0f, 360.0f), Rng.FRandRange(-7.0f, 7.0f));
		UInstancedStaticMeshComponent* Twig = TwigISM[I % 2];
		if (Twig)
		{
			Twig->AddInstance(FTransform(Rot, FVector(X * 100.0f, Z * 100.0f, (G + Thk * 0.45f) * 100.0f), FVector(Len, Thk, Thk * 0.8f)), false);
		}
	}
	UE_LOG(LogChaoge, Verbose, TEXT("Land 焦土：%d 叠片 + 34 炭枝。"), PatchCount);
}
