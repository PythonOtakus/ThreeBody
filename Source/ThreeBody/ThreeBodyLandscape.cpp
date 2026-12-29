#include "ThreeBodyLandscape.h"
#include "ThreeBodyWorldDirector.h"
#include "ThreeBodyMath.h"
#include "ThreeBody.h"
#include "Generated/ThreeBodyWorldData.h"

#include "ProceduralMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Engine/StaticMesh.h"
#include "UObject/UObjectGlobals.h"

using namespace ThreeBodyWorldData;
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

// Resolve the same 3 m vertices for collision, visual terrain and gameplay probes.
const TArray<float>& ThreeBody::IceShelfGrid()
{
 static TArray<float> ShelfData;
 if (ShelfData.Num() == TerrainCols * TerrainRows) return ShelfData;
 ShelfData=[](){
  TArray<float> Grid=ThreeBodyWorldData::TerrainHeights();
  if (Grid.Num()!=TerrainCols * TerrainRows) return Grid;
  FString Raw;
  TSharedPtr<FJsonObject> Root;
  const TArray<TSharedPtr<FJsonValue>>* Zones=nullptr;
  if(!FFileHelper::LoadFileToString(Raw,*(FPaths::ProjectContentDir()/TEXT("Data/threebody-adventure-next.json"))) ||
     !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Raw),Root) || !Root ||
     !Root->TryGetArrayField(TEXT("ice_zones"),Zones)) return Grid;
  for(auto& Item:*Zones){
   auto O=Item->AsObject();
   double X,Y,R;
   if(!O || !O->TryGetNumberField(TEXT("x"),X) || !O->TryGetNumberField(TEXT("z"),Y) ||
      !O->TryGetNumberField(TEXT("radius_m"),R) || R<=0 || R>8 || FMath::Abs(X)>750 || FMath::Abs(Y)>366)continue;
   int32 A=FMath::RoundToInt((X+768)/3.),B=FMath::RoundToInt((Y+384)/3.);
   float Level=Grid[B*TerrainCols+A];
   for(int j=B-5;j<=B+5;++j) for(int i=A-5;i<=A+5;++i){
    const float D=FVector2D(i*3-768-X,j*3-384-Y).Size();
    float& Z=Grid[j*TerrainCols+i];
    Z=FMath::Lerp(Level,Z,FMath::SmoothStep(float(R)+3.9f,float(R)+10.f,D));
   }
  }
  return Grid;
 }();
 return ShelfData;
}
using namespace ThreeBodyLand;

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
	const float E = 3.0f;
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
			const FColoredPoint& A = ThreeBodyPalaceLayout::Point(I);
			const FColoredPoint& B = ThreeBodyPalaceLayout::Point(I + 1);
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
			const FColoredPoint& A = ThreeBodyPalaceLayout::Point(I);
			const FColoredPoint& B = ThreeBodyPalaceLayout::Point(I + 1);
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
			const FColoredPoint& A = ThreeBodyPalaceLayout::Point(I);
			const FColoredPoint& B = ThreeBodyPalaceLayout::Point(I + 1);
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

	// 脚印与草甸净空共用两条步行线，随路线自然收拢和分开。
	float TrailLatWenwang(float S)
	{
		return -0.70f + 0.38f * FMath::Sin(S * 0.139f + 0.7f) + 0.17f * FMath::Sin(S * 0.47f);
	}

	float TrailLatFollower(float S)
	{
		return 0.34f + 0.32f * FMath::Sin(S * 0.139f + 1.65f) + 0.20f * FMath::Sin(S * 0.38f + 0.3f);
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
	const TCHAR* const TerrainBlendMaterialPath = TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_FrostPlain.M_ChaogeTerrain_FrostPlain");
	const TCHAR* const TerrainBlendFallbackPath = TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Yanyun.M_ChaogeTerrain_Yanyun");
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

		float Warm = 0.50f - (X + 768.0f) * 0.00036f + (Z + 384.0f) * 0.00012f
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
		// Wind along A -> B. Reuse the slope samples and 12 m depression field.
		const float Along = FMath::Clamp(((X+704.f)*208.f-(Z-204.f)*112.f)/55808.f,0.f,1.f);
		const float DistAB = FVector2f(X+704.f-208.f*Along,Z-204.f+112.f*Along).Size();
		const float DriftZone = 1.f-ThreeBody::SmoothStep(57.f,143.f,DistAB);
		const float Lee = FMath::Clamp((-.88f*DhDx+.475f*DhDz)*2.6f,-1.f,1.f);
		const float Deposit = .56f+.24f*Lee+.32f*Concave-.36f*Slope+.24f*(NMid-.5f)+.12f*(Streak-.5f);
		F.SoilCold = FMath::Clamp(FMath::Lerp(Frost,Deposit,DriftZone),0.f,1.f);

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

	/** 脚印顶点色：低冷度=暖暗土，中等冷度=灰褐土；G=0、B 极低，不带焦土斑。 */
	FLinearColor MakeFootprintMaskColor(float Cold)
	{
		return FLinearColor(FMath::Clamp(Cold, 0.0f, 1.0f), 0.0f, 0.02f, 0.5f);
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
	// 自然断口岩石几何（构建期一次性生成，合并进 PMC 批量绘制；不改动碰撞）
	// ------------------------------------------------------------------------
	struct FRockSection
	{
		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<int32> Tris;
	};

	void AddRockTri(FRockSection& Sec, FVector A, FVector B, FVector C, const FVector& Interior)
	{
		FVector N = FVector::CrossProduct(C - A, B - A).GetSafeNormal();
		const FVector Centroid = (A + B + C) * (1.0f / 3.0f);
		if (FVector::DotProduct(N, Centroid - Interior) < 0.0f)
		{
			Swap(B, C);
			N = FVector::CrossProduct(C - A, B - A).GetSafeNormal();
		}
		if (N.IsNearlyZero()) return;
		const int32 Base = Sec.Verts.Num();
		Sec.Verts.Add(A);
		Sec.Verts.Add(B);
		Sec.Verts.Add(C);
		Sec.Normals.Add(N);
		Sec.Normals.Add(N);
		Sec.Normals.Add(N);
		Sec.Tris.Add(Base);
		Sec.Tris.Add(Base + 1);
		Sec.Tris.Add(Base + 2);
	}

	/** 细碎砾石：不规则双锥/腰环 8 面（平直断口法线），用于近景砂砾与成簇碎屑。 */
	void AppendGravelRock(FRockSection& Sec, const FVector& CenterCm, const FRotator& Rot, const FVector& RadiiCm, int32 Seed)
	{
		FRandomStream R(Seed);
		const float Phase = R.FRandRange(0.0f, 2.0f * PI);
		FVector Local[6];
		for (int32 I = 0; I < 4; ++I)
		{
			const float Ang = Phase + (2.0f * PI * static_cast<float>(I)) / 4.0f + R.FRandRange(-0.24f, 0.24f);
			const float Radius = 0.78f + 0.46f * R.FRand();
			Local[I] = FVector(FMath::Cos(Ang) * Radius, FMath::Sin(Ang) * Radius, R.FRandRange(-0.16f, 0.16f));
		}
		Local[4] = FVector(R.FRandRange(-0.20f, 0.20f), R.FRandRange(-0.20f, 0.20f), 0.58f + 0.24f * R.FRand());
		Local[5] = FVector(R.FRandRange(-0.20f, 0.20f), R.FRandRange(-0.20f, 0.20f), -0.50f);
		FVector W[6];
		for (int32 I = 0; I < 6; ++I)
		{
			W[I] = CenterCm + Rot.RotateVector(FVector(Local[I].X * RadiiCm.X, Local[I].Y * RadiiCm.Y, Local[I].Z * RadiiCm.Z));
		}
		for (int32 I = 0; I < 4; ++I)
		{
			const int32 J = (I + 1) % 4;
			AddRockTri(Sec, W[4], W[I], W[J], CenterCm);
			AddRockTri(Sec, W[5], W[J], W[I], CenterCm);
		}
	}

	/** 中大型断口岩块：扰动二十面体（20 个平直断面），彻底取代方盒与规则圆柱。 */
	void AppendBoulderRock(FRockSection& Sec, const FVector& CenterCm, const FRotator& Rot, const FVector& RadiiCm, int32 Seed)
	{
		const float T = 1.6180339887f;
		const FVector Base[12] = {
			FVector(-1.0f, T, 0.0f), FVector(1.0f, T, 0.0f), FVector(-1.0f, -T, 0.0f), FVector(1.0f, -T, 0.0f),
			FVector(0.0f, -1.0f, T), FVector(0.0f, 1.0f, T), FVector(0.0f, -1.0f, -T), FVector(0.0f, 1.0f, -T),
			FVector(T, 0.0f, -1.0f), FVector(T, 0.0f, 1.0f), FVector(-T, 0.0f, -1.0f), FVector(-T, 0.0f, 1.0f)
		};
		static const int32 Faces[20][3] = {
			{0, 11, 5}, {0, 5, 1}, {0, 1, 7}, {0, 7, 10}, {0, 10, 11},
			{1, 5, 9}, {5, 11, 4}, {11, 10, 2}, {10, 7, 6}, {7, 1, 8},
			{3, 9, 4}, {3, 4, 2}, {3, 2, 6}, {3, 6, 8}, {3, 8, 9},
			{4, 9, 5}, {2, 4, 11}, {6, 2, 10}, {8, 6, 7}, {9, 8, 1}
		};
		FRandomStream R(Seed);
		FVector W[12];
		for (int32 I = 0; I < 12; ++I)
		{
			const float Perturb = 0.72f + 0.56f * R.FRand();
			FVector V = Base[I].GetSafeNormal() * Perturb;
			V.X += R.FRandRange(-0.12f, 0.12f);
			V.Y += R.FRandRange(-0.12f, 0.12f);
			V.Z += R.FRandRange(-0.09f, 0.09f);
			W[I] = CenterCm + Rot.RotateVector(FVector(V.X * RadiiCm.X, V.Y * RadiiCm.Y, V.Z * RadiiCm.Z));
		}
		for (int32 F = 0; F < 20; ++F)
		{
			AddRockTri(Sec, W[Faces[F][0]], W[Faces[F][1]], W[Faces[F][2]], CenterCm);
		}
	}

	/** 露头岩板/断裂岩柱：上下不规则多边形环 + 偏移顶部断口棱线，取代叠层圆盘与方盒台阶。 */
	void AppendOutcropRock(FRockSection& Sec, const FVector& CenterCm, const FRotator& Rot, const FVector& RadiiCm, int32 Seed, int32 SideCount)
	{
		FRandomStream R(Seed);
		const int32 N = FMath::Clamp(SideCount, 5, 8);
		const float Phase = R.FRandRange(0.0f, 2.0f * PI);
		FVector Bot[8];
		FVector Top[8];
		for (int32 I = 0; I < N; ++I)
		{
			const float Ang = Phase + (2.0f * PI * static_cast<float>(I)) / static_cast<float>(N) + R.FRandRange(-0.18f, 0.18f);
			const float RB = 0.78f + 0.42f * R.FRand();
			const float RT = 0.48f + 0.46f * R.FRand();
			const float AngT = Ang + R.FRandRange(-0.20f, 0.20f);
			const FVector LB(FMath::Cos(Ang) * RB, FMath::Sin(Ang) * RB, -0.36f + R.FRandRange(-0.08f, 0.08f));
			const FVector LT(FMath::Cos(AngT) * RT + R.FRandRange(-0.12f, 0.12f), FMath::Sin(AngT) * RT + R.FRandRange(-0.12f, 0.12f),
				0.28f + R.FRandRange(-0.12f, 0.16f));
			Bot[I] = CenterCm + Rot.RotateVector(FVector(LB.X * RadiiCm.X, LB.Y * RadiiCm.Y, LB.Z * RadiiCm.Z));
			Top[I] = CenterCm + Rot.RotateVector(FVector(LT.X * RadiiCm.X, LT.Y * RadiiCm.Y, LT.Z * RadiiCm.Z));
		}
		const FVector LApex(R.FRandRange(-0.24f, 0.24f), R.FRandRange(-0.24f, 0.24f), 0.66f + 0.16f * R.FRand());
		const FVector Apex = CenterCm + Rot.RotateVector(FVector(LApex.X * RadiiCm.X, LApex.Y * RadiiCm.Y, LApex.Z * RadiiCm.Z));
		for (int32 I = 0; I < N; ++I)
		{
			const int32 J = (I + 1) % N;
			if (((I + N) & 1) == 0)
			{
				AddRockTri(Sec, Bot[I], Top[I], Top[J], CenterCm);
				AddRockTri(Sec, Bot[I], Top[J], Bot[J], CenterCm);
			}
			else
			{
				AddRockTri(Sec, Bot[I], Top[I], Bot[J], CenterCm);
				AddRockTri(Sec, Top[I], Top[J], Bot[J], CenterCm);
			}
			AddRockTri(Sec, Top[I], Apex, Top[J], CenterCm);
		}
		for (int32 I = 1; I < N - 1; ++I)
		{
			AddRockTri(Sec, Bot[0], Bot[I], Bot[I + 1], CenterCm);
		}
	}

	/** 依附地形法线的岩石朝向；倾角抖动让岩面不完全水平，避免“台阶”重复感。 */
	FRotator AlignedRockRotator(float X, float Z, float YawRad, float TiltJitter)
	{
		const float E = 1.5f;
		const float Gx = (ThreeBody::TerrainHeightM(X + E, Z) - ThreeBody::TerrainHeightM(X - E, Z)) / (2.0f * E);
		const float Gz = (ThreeBody::TerrainHeightM(X, Z + E) - ThreeBody::TerrainHeightM(X, Z - E)) / (2.0f * E);
		FVector N = FVector(-Gx, -Gz, 1.0f).GetSafeNormal();
		N += FVector(
			ThreeBody::VNoise(X * 0.37f + 1.7f, Z * 0.37f - 3.1f) - 0.5f,
			ThreeBody::VNoise(X * 0.37f - 5.3f, Z * 0.37f + 2.9f) - 0.5f,
			0.0f) * TiltJitter;
		N.Normalize();
		const FVector Fwd0(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0f);
		FVector Fwd = Fwd0 - N * FVector::DotProduct(Fwd0, N);
		if (Fwd.SizeSquared() < 1.0e-4f) Fwd = FVector(1.0f, 0.0f, 0.0f);
		Fwd.Normalize();
		return FRotationMatrix::MakeFromZX(N, Fwd).Rotator();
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
	// Scanned outcrops and gravel are batched in ThreeBodyRouteArt::Populate.
	BuildFootprintTrails();
	// OpeningArt and RouteArt supply grass. The ground shader already bakes the scorched earth mask.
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
	UMaterialInterface* TerrainBlend = LoadObject<UMaterialInterface>(nullptr, TerrainBlendMaterialPath);
	if (!TerrainBlend) TerrainBlend = LoadObject<UMaterialInterface>(nullptr, TerrainBlendFallbackPath);
	UMaterialInstanceDynamic* TerrainMat = CreateTerrainBlendInstance(this, TerrainBlend, 0.36f, 1.0f, 0.34f);
	if (TerrainMat)
	{
		RegisterPlainSurface(TerrainMat);
		MaterialRoots.Add(TerrainMat);
		UE_LOG(LogThreeBody, Log, TEXT("Land 连续混合地表已启用：M_ChaogeTerrain_FrostPlain（暖冷分层调色 + 连续噪声 + 双尺度 PBR；缺失时回退 Yanyun）。"));
	}
	else
	{
		UE_LOG(LogThreeBody, Warning, TEXT("Land 未找到 /Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend，尝试回退旧 PBR 单材质；请先运行 Stage/World/SurfaceNext/Scripts/import_surface_next_ue.py。"));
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
		if (!TerrainMat)
		{
			TerrainMat = GetMaterialHex(PaletteHex(P_Sand));
			UE_LOG(LogThreeBody, Warning, TEXT("Land 新旧 PBR 母材质均缺失：可见地表整块回退暖砂纯色（无三角马赛克，但无 PBR/焦土混合）。"));
		}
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
		PMC->SetReceivesDecals(false);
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
	CommitTerrain(Coarse, false);
	// Separate broad terrain shadows from the grazing-angle triangles at the shoreline.
	// A recessed six-metre grid casts only, without participating in depth or collision.
	FTerrainBuffer Shadow;
	AppendTile(Shadow,-768.f,-384.f,768.f,384.f,6.f,0.f);
	for (FVector& P:Shadow.Verts)
	{
		const float X=P.X*.01f,Y=P.Y*.01f;
		const float Average=.25f*(ThreeBody::TerrainHeightM(X-3,Y)+ThreeBody::TerrainHeightM(X+3,Y)
			+ThreeBody::TerrainHeightM(X,Y-3)+ThreeBody::TerrainHeightM(X,Y+3));
		P.Z=FMath::Min(P.Z,double(Average*100.f))-78.;
	}
	if (auto* Caster=CommitTerrain(Shadow,true))
	{
		Caster->SetCastHiddenShadow(true);
		Caster->SetHiddenInGame(true);
		Caster->SetRenderInMainPass(false);
		Caster->SetRenderInDepthPass(false);
	}
	CommitTerrain(Fine, false);
}

// ============================================================================
// 2. 风蚀露头：沿坡半埋的自然断口岩板 + 错位断口岩块 + 坡脚碎屑簇，单个多 Section PMC。
//    取代旧版叠层 Cylinder/Cube 的“台阶重复”；PBR 岩石实例共享同一母材质，无碰撞、一次性构建。
// ============================================================================

void AThreeBodyWorldDirector::BuildStrataOutcrops()
{
	UMaterialInterface* TerrainPBR = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.M_ChaogeTerrain_PBR"));
	const uint32 RockHex[6] = { 0x30343Au, 0x3E3F42u, 0x5C5854u, 0x7D766Cu, 0x91887Bu, 0xA4ADB2u };
	UMaterialInstanceDynamic* RockMIDs[6] = { nullptr, nullptr, nullptr, nullptr, nullptr, nullptr };
	for (int32 I = 0; I < 6; ++I)
	{
		const float V = static_cast<float>(I) / 5.0f;
		FTonePreset Preset;
		Preset.Tint = LimitTerrainAlbedo(ThreeBody::FromHex(RockHex[I]), 0.50f);
		Preset.TintStrength = FMath::Lerp(0.66f, 0.38f, V);
		Preset.RockAmount = 1.0f;
		Preset.NormalStrength = 0.70f;
		Preset.RoughnessScale = 1.0f;
		UMaterialInstanceDynamic* Mat = CreateTerrainToneMID(this, TerrainPBR, Preset);
		if (Mat)
		{
			MaterialRoots.Add(Mat);
			RockMIDs[I] = Mat;
		}
		else
		{
			RockMIDs[I] = GetMaterialHex(RockHex[I]);
		}
	}
	FRockSection Sections[6];
	FRandomStream Rng(0x51A7E);
	int32 RockCount = 0;

	auto RockToneAt = [&](float Cold, float X, float Z, float H, float Slope) -> int32
	{
		const float Strata = 0.5f + 0.5f * FMath::Sin((H * 0.21f + 0.60f * ThreeBody::VNoise(X * 0.033f + 8.1f, Z * 0.033f - 3.3f)
			+ X * 0.006f - Z * 0.004f) * 6.2831853f);
		const float T = FMath::Clamp(0.12f + 0.48f * Strata + 0.30f * Cold
			+ 0.14f * ThreeBody::SmoothStep(0.35f, 1.1f, Slope) + 0.12f * (Rng.FRand() - 0.5f), 0.0f, 1.0f);
		return FMath::Clamp(FMath::RoundToInt(T * 5.0f), 0, 5);
	};

	auto AddRockPiece = [&](int32 Sec, float X, float Z, float LenM, float WidM, float HgtM, float YawRad, int32 Kind, float Sink)
	{
		if (X < TerrainOriginX + 3.0f || X > 763.0f || Z < TerrainOriginZ + 3.0f || Z > 379.0f) return;
		if (!IsDryLand(X, Z, 1.03f)) return;
		if (ThreeBody::RouteDist(X, Z) < 3.2f) return;
		if (DistToBurnPit(X, Z) < 8.2f) return;
		if (IsNearAnyTree(X, Z, 1.2f)) return;
		if (IsNearPickup(X, Z, 1.5f)) return;
		if (IsNearFigureOrSpawn(X, Z, 2.8f)) return;
		const FRotator Rot = AlignedRockRotator(X, Z, YawRad, 0.26f);
		// 沿长轴取 3 点最低地面，让岩体半埋进坡面，斜地上也不悬空露底
		const float Cx = FMath::Cos(YawRad);
		const float Cz = FMath::Sin(YawRad);
		const float HalfLen = LenM * 0.42f;
		float G = ThreeBodyLand::VisualHeightM(X, Z);
		G = FMath::Min(G, ThreeBodyLand::VisualHeightM(X + Cx * HalfLen, Z + Cz * HalfLen));
		G = FMath::Min(G, ThreeBodyLand::VisualHeightM(X - Cx * HalfLen, Z - Cz * HalfLen));
		const FVector CenterCm(X * 100.0f, Z * 100.0f, (G + HgtM * Sink) * 100.0f);
		const FVector RadiiCm(LenM * 50.0f, WidM * 50.0f, HgtM * 100.0f);
		const int32 Seed = Rng.RandRange(1, 0x7FFFFFF0);
		if (Kind == 0)
		{
			AppendOutcropRock(Sections[Sec], CenterCm, Rot, RadiiCm, Seed, 5 + (Seed % 3));
		}
		else
		{
			AppendBoulderRock(Sections[Sec], CenterCm, Rot, RadiiCm, Seed);
		}
		++RockCount;
	};

	struct FCluster
	{
		float X;
		float Z;
		float Width;
		int32 LayerCount;
		float Cold;
	};

	auto PlaceCluster = [&](const FCluster& C)
	{
		const float E = 1.8f;
		const float Gx = (ThreeBody::TerrainHeightM(C.X + E, C.Z) - ThreeBody::TerrainHeightM(C.X - E, C.Z)) / (2.0f * E);
		const float Gz = (ThreeBody::TerrainHeightM(C.X, C.Z + E) - ThreeBody::TerrainHeightM(C.X, C.Z - E)) / (2.0f * E);
		const float Slope = FMath::Sqrt(Gx * Gx + Gz * Gz);
		float DownX = FMath::Cos(Rng.FRandRange(0.0f, 2.0f * PI));
		float DownZ = FMath::Sin(Rng.FRandRange(0.0f, 2.0f * PI));
		if (Slope > 0.04f)
		{
			DownX = Gx / Slope;
			DownZ = Gz / Slope;
		}
		const float ContourX = -DownZ;
		const float ContourZ = DownX;
		const float ContourYaw = FMath::Atan2(ContourZ, ContourX);
		const float W = C.Width;
		// 主岩板：沿等高线拉长、贴坡半埋，层理由连续岩色与断面表现，不再叠成台阶
		AddRockPiece(RockToneAt(C.Cold, C.X, C.Z, ThreeBody::TerrainHeightM(C.X, C.Z), Slope),
			C.X, C.Z, W * Rng.FRandRange(0.95f, 1.25f), W * Rng.FRandRange(0.52f, 0.74f),
			Rng.FRandRange(0.42f, 0.72f) * (0.82f + 0.10f * W),
			ContourYaw + Rng.FRandRange(-0.22f, 0.22f), 0, Rng.FRandRange(0.22f, 0.34f));

		// 并列断口岩块：错位、不同朝向与倾斜，打破重复节奏
		const int32 Companions = 2 + ((C.LayerCount >= 5) ? 1 : 0);
		for (int32 K = 0; K < Companions; ++K)
		{
			const float Side = (K == 0) ? 1.0f : ((K == 1) ? -0.55f : 0.35f);
			const float AlongOff = W * Rng.FRandRange(-0.26f, 0.26f) + W * 0.16f * ((K == 2) ? -1.0f : 1.0f);
			const float SideOff = Side * W * Rng.FRandRange(0.28f, 0.52f);
			const float Px = C.X + ContourX * AlongOff + DownX * SideOff + Rng.FRandRange(-0.35f, 0.35f);
			const float Pz = C.Z + ContourZ * AlongOff + DownZ * SideOff + Rng.FRandRange(-0.35f, 0.35f);
			const int32 Sec = RockToneAt(C.Cold, Px, Pz, ThreeBody::TerrainHeightM(Px, Pz), Slope);
			if (Rng.FRand() < 0.45f)
			{
				AddRockPiece(Sec, Px, Pz, W * Rng.FRandRange(0.38f, 0.64f), W * Rng.FRandRange(0.34f, 0.56f),
					Rng.FRandRange(0.32f, 0.58f), Rng.FRandRange(0.0f, 2.0f * PI), 1, Rng.FRandRange(0.14f, 0.24f));
			}
			else
			{
				AddRockPiece(Sec, Px, Pz, W * Rng.FRandRange(0.60f, 0.98f), W * Rng.FRandRange(0.34f, 0.56f),
					Rng.FRandRange(0.26f, 0.50f), ContourYaw + Rng.FRandRange(-0.55f, 0.55f), 0, Rng.FRandRange(0.22f, 0.34f));
			}
		}

		// 坡脚成簇碎屑：顺下坡散落、尺寸递减
		const int32 Chips = 2 + ((Rng.FRand() < 0.5f) ? 1 : 0) + ((Rng.FRand() < 0.25f) ? 1 : 0);
		for (int32 K = 0; K < Chips; ++K)
		{
			const float T = Rng.FRand();
			const float Trail = W * (0.42f + 0.72f * T);
			const float SideJit = Rng.FRandRange(-0.55f, 0.55f) * W * 0.35f;
			const float Px = C.X + DownX * Trail + ContourX * SideJit;
			const float Pz = C.Z + DownZ * Trail + ContourZ * SideJit;
			const int32 Sec = RockToneAt(C.Cold, Px, Pz, ThreeBody::TerrainHeightM(Px, Pz), Slope);
			const float SizeM = FMath::Lerp(0.55f, 0.20f, T) * Rng.FRandRange(0.8f, 1.2f);
			AddRockPiece(Sec, Px, Pz, SizeM * 1.3f, SizeM, SizeM * 0.7f, Rng.FRandRange(0.0f, 2.0f * PI), 1, Rng.FRandRange(0.12f, 0.20f));
		}
	};

	TArray<FCluster> Clusters;
	auto TryAdd = [&](float X, float Z, float Width, int32 LayerCount, float Cold)
	{
		if (X < TerrainOriginX + 10.0f || X > 758.0f || Z < TerrainOriginZ + 10.0f || Z > 374.0f) return;
		if (!IsDryLand(X, Z, 1.06f)) return;
		if (ThreeBody::RouteDist(X, Z) < 3.8f) return;
		if (DistToBurnPit(X, Z) < 8.8f) return;
		if (IsNearAnyTree(X, Z, 1.6f)) return;
		if (IsNearPickup(X, Z, 1.8f)) return;
		if (IsNearFigureOrSpawn(X, Z, 3.2f)) return;
		Clusters.Add(FCluster{ X, Z, Width, LayerCount, Cold });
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
			if (ThreeBody::LakeQ(W, X, Z) < 1.04f) continue;
			if ((K & 1) == 0) TryAdd(X, Z, 3.2f + 0.5f * static_cast<float>(K % 3), 4 + (K % 2), 0.60f);
		}
	}

	// 全图陡坡/坡折带确定性散布（略提高陡崖覆盖率，遮住俯视投影拉伸）
	for (float Gz = -340.0f; Gz < 350.0f; Gz += 46.0f)
	{
		for (float Gx = -740.0f; Gx < 740.0f; Gx += 52.0f)
		{
			if (Rng.FRand() > 0.36f) continue;
			const float Jx = Gx + Rng.FRandRange(-19.0f, 19.0f);
			const float Jz = Gz + Rng.FRandRange(-19.0f, 19.0f);
			const float Slope = ThreeBody::SlopeAt(Jx, Jz);
			if (Slope < 0.30f || Slope > 1.25f) continue;
			const float Cold = FMath::Clamp(0.25f + 0.55f * (Jx + 768.0f) / 1536.0f + (Jz < 0.0f ? 0.10f : 0.0f), 0.0f, 1.0f);
			TryAdd(Jx, Jz, 3.0f + Rng.FRandRange(0.0f, 2.2f), 4 + ((Rng.FRand() < 0.4f) ? 1 : 0), Cold);
		}
	}

	for (const FCluster& C : Clusters)
	{
		PlaceCluster(C);
	}

	UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(this);
	if (PMC)
	{
		PMC->SetMobility(EComponentMobility::Movable);
		PMC->SetupAttachment(SceneRoot);
		PMC->RegisterComponent();
		PMC->bUseAsyncCooking = false;
		PMC->bUseComplexAsSimpleCollision = true;
		PMC->SetCollisionObjectType(ECC_WorldStatic);
		PMC->SetCollisionResponseToAllChannels(ECR_Block);
		PMC->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
		PMC->SetGenerateOverlapEvents(false);
		PMC->SetCastShadow(true);
		PMC->SetReceivesDecals(false);
		MeshRoots.Add(PMC);
		int32 Section = 0;
		for (int32 I = 0; I < 6; ++I)
		{
			FRockSection& Sec = Sections[I];
			if (Sec.Tris.Num() == 0) continue;
			TArray<FVector2D> LUVs;
			LUVs.SetNumZeroed(Sec.Verts.Num());
			TArray<FLinearColor> LColors;
			LColors.Init(FLinearColor::White, Sec.Verts.Num());
			TArray<FProcMeshTangent> LTangents;
			LTangents.Reserve(Sec.Verts.Num());
			for (int32 V = 0; V < Sec.Verts.Num(); ++V)
			{
				LTangents.Add(TerrainTangent(Sec.Normals[V]));
			}
			PMC->CreateMeshSection_LinearColor(Section, Sec.Verts, Sec.Tris, Sec.Normals, LUVs, LColors, LTangents, true, false);
			if (RockMIDs[I])
			{
				PMC->SetMaterial(Section, RockMIDs[I]);
			}
			++Section;
		}
	}
	UE_LOG(LogThreeBody, Verbose, TEXT("Land 自然断口露头：%d 簇 / %d 块断口岩石。"), Clusters.Num(), RockCount);
}

// ============================================================================
// 3. 自然成簇碎屑：幂律大小 + 顺坡尾迹 + 不规则断口/砾石面片，半埋贴地，
//    避开路线色带、两串脚印、火塘、树与拾取物；单个多 Section PMC，无方盒、无碰撞。
// ============================================================================

void AThreeBodyWorldDirector::BuildClusteredGravel()
{
	UMaterialInterface* TerrainPBR = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.M_ChaogeTerrain_PBR"));
	const uint32 GravelHex[8] = { 0x7A5E47u, 0x8E6C50u, 0x9F7E5Bu, 0x83786Au, 0x6C7277u, 0x565F68u, 0x45474Au, 0x98A6AFu };
	UMaterialInstanceDynamic* GravelMIDs[8] = { nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr };
	for (int32 I = 0; I < 8; ++I)
	{
		const float Cold = static_cast<float>(I) / 7.0f;
		FTonePreset Preset;
		Preset.Tint = LimitTerrainAlbedo(ThreeBody::FromHex(GravelHex[I]), 0.50f);
		Preset.TintStrength = FMath::Lerp(0.64f, 0.80f, ThreeBody::SmoothStep(0.35f, 1.0f, Cold));
		Preset.RockAmount = FMath::Lerp(0.05f, 0.22f, Cold); // 以砂砾照片纹理为主，仅用 ZoneTint 调冷暖
		Preset.NormalStrength = 0.72f;
		Preset.RoughnessScale = 1.02f;
		UMaterialInstanceDynamic* Mat = CreateTerrainToneMID(this, TerrainPBR, Preset);
		if (Mat)
		{
			MaterialRoots.Add(Mat);
			GravelMIDs[I] = Mat;
		}
		else
		{
			GravelMIDs[I] = GetMaterialHex(GravelHex[I]);
		}
	}
	FRockSection Sections[8];
	FRandomStream Rng(0x6A2E1);
	int32 RockCount = 0;

	auto ColdAt = [](float X)
	{
		return FMath::Clamp((X + 768.0f) / 1536.0f + 0.15f, 0.0f, 1.0f);
	};
	auto ToneAt = [](float Cold, float Roll)
	{
		return FMath::Clamp(FMath::RoundToInt(FMath::Clamp(Cold * 0.82f + 0.24f * Roll - 0.10f, 0.0f, 1.0f) * 7.0f), 0, 7);
	};

	auto SpawnCluster = [&](float Cx, float Cz, float Radius, int32 Count, float ColdBias)
	{
		const float E = 1.5f;
		const float Gx = (ThreeBody::TerrainHeightM(Cx + E, Cz) - ThreeBody::TerrainHeightM(Cx - E, Cz)) / (2.0f * E);
		const float Gz = (ThreeBody::TerrainHeightM(Cx, Cz + E) - ThreeBody::TerrainHeightM(Cx, Cz - E)) / (2.0f * E);
		const float Slope = FMath::Sqrt(Gx * Gx + Gz * Gz);
		float DriftX = FMath::Cos(Rng.FRandRange(0.0f, 2.0f * PI));
		float DriftZ = FMath::Sin(Rng.FRandRange(0.0f, 2.0f * PI));
		if (Slope > 0.04f && Rng.FRand() < 0.75f)
		{
			DriftX = Gx / Slope;
			DriftZ = Gz / Slope;
		}
		const float PerpX = -DriftZ;
		const float PerpZ = DriftX;
		for (int32 K = 0; K < Count; ++K)
		{
			float OffX = 0.0f;
			float OffZ = 0.0f;
			float TrailT = 0.0f;
			if (K == 0)
			{
				OffX = Rng.FRandRange(-0.10f, 0.10f) * Radius;
				OffZ = Rng.FRandRange(-0.10f, 0.10f) * Radius;
			}
			else if ((K % 3) != 1)
			{
				// 成簇碎屑顺着坡向/风向拉出短尾迹，不全挤成圆饼
				TrailT = Rng.FRandRange(0.15f, 1.20f);
				const float Lateral = Rng.FRandRange(-0.42f, 0.42f) * Radius * (0.35f + 0.55f * TrailT);
				OffX = DriftX * Radius * TrailT + PerpX * Lateral + Rng.FRandRange(-0.12f, 0.12f) * Radius;
				OffZ = DriftZ * Radius * TrailT + PerpZ * Lateral + Rng.FRandRange(-0.12f, 0.12f) * Radius;
			}
			else
			{
				const float A = Rng.FRandRange(0.0f, 2.0f * PI);
				const float R = Radius * FMath::Sqrt(Rng.FRand()) * 0.70f;
				OffX = FMath::Cos(A) * R;
				OffZ = FMath::Sin(A) * R;
			}
			const float X = Cx + OffX;
			const float Z = Cz + OffZ;
			if (X < TerrainOriginX + 4.0f || X > 764.0f || Z < TerrainOriginZ + 4.0f || Z > 380.0f) continue;
			if (!IsDryLand(X, Z, 1.04f)) continue;
			if (ThreeBody::RouteDist(X, Z) < 1.35f) continue;
			if (ThreeBodyLand::DistanceToTrail(X, Z) < 0.58f) continue;
			if (DistToBurnPit(X, Z) < 6.4f) continue;
			if (IsNearAnyTree(X, Z, 0.35f)) continue;
			if (IsNearPickup(X, Z, 0.7f)) continue;
			if (IsNearFigureOrSpawn(X, Z, 1.0f)) continue;

			const float SizeRoll = FMath::Pow(Rng.FRand(), 2.35f);
			float HalfM = FMath::Lerp(0.035f, 0.24f, SizeRoll);
			if (K == 0)
			{
				HalfM *= 1.45f;
			}
			else
			{
				HalfM *= FMath::Clamp(1.05f - 0.30f * TrailT - 0.03f * static_cast<float>(K), 0.52f, 1.05f);
			}
			if (SizeRoll > 0.78f && HalfM < 0.22f)
			{
				HalfM = Rng.FRandRange(0.20f, 0.34f);
			}
			const float G = ThreeBodyLand::VisualHeightM(X, Z);
			const int32 Seed = Rng.RandRange(1, 0x7FFFFFF0);
			const float PatchCold = FMath::Clamp(ColdBias + (ThreeBody::VNoise(X * 0.09f + 4.7f, Z * 0.09f - 2.3f) - 0.5f) * 0.30f, 0.0f, 1.0f);
			const int32 Tone = ToneAt(PatchCold, Rng.FRand());
			if (HalfM < 0.085f || (HalfM < 0.125f && Rng.FRand() < 0.55f))
			{
				// 小砾石：不规则 8 面双锥断口，自由翻滚并半埋
				const FRotator Rot(Rng.FRandRange(-30.0f, 30.0f), Rng.FRandRange(0.0f, 360.0f), Rng.FRandRange(-30.0f, 30.0f));
				const float SzM = HalfM * Rng.FRandRange(0.55f, 0.90f);
				const FVector CenterCm(X * 100.0f, Z * 100.0f, (G + SzM * 0.16f) * 100.0f);
				const FVector RadiiCm(HalfM * Rng.FRandRange(85.0f, 125.0f), HalfM * Rng.FRandRange(70.0f, 110.0f), SzM * 100.0f);
				AppendGravelRock(Sections[Tone], CenterCm, Rot, RadiiCm, Seed);
			}
			else
			{
				// 中大型碎块：沿坡对齐、取四向低地面半埋，混合二十面断口与不规则露头面片
				const FRotator Rot = AlignedRockRotator(X, Z, Rng.FRandRange(0.0f, 2.0f * PI), 0.30f);
				const float SzM = HalfM * Rng.FRandRange(0.55f, 0.85f);
				const float SideM = HalfM * 0.7f;
				float GMin = G;
				GMin = FMath::Min(GMin, ThreeBodyLand::VisualHeightM(X + SideM, Z));
				GMin = FMath::Min(GMin, ThreeBodyLand::VisualHeightM(X - SideM, Z));
				GMin = FMath::Min(GMin, ThreeBodyLand::VisualHeightM(X, Z + SideM));
				GMin = FMath::Min(GMin, ThreeBodyLand::VisualHeightM(X, Z - SideM));
				const FVector CenterCm(X * 100.0f, Z * 100.0f, (GMin + SzM * 0.22f) * 100.0f);
				const FVector RadiiCm(HalfM * Rng.FRandRange(90.0f, 125.0f), HalfM * Rng.FRandRange(65.0f, 95.0f), SzM * 100.0f);
				if (Rng.FRand() < 0.55f)
				{
					AppendBoulderRock(Sections[Tone], CenterCm, Rot, RadiiCm, Seed);
				}
				else
				{
					AppendOutcropRock(Sections[Tone], CenterCm, Rot, RadiiCm, Seed, 5 + (Seed % 3));
				}
			}
			++RockCount;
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
			if (ThreeBody::SlopeAt(X, Z) > 0.95f) continue;
			if (!IsDryLand(X, Z, 1.03f)) continue;
			if (ThreeBody::RouteDist(X, Z) < 1.45f) continue;
			if (DistToBurnPit(X, Z) < 6.8f) continue;
			SpawnCluster(X, Z, Rng.FRandRange(0.55f, 1.5f), 4 + ((Rng.FRand() < 0.45f) ? 1 : 0) + ((Rng.FRand() < 0.2f) ? 1 : 0), ColdAt(X));
		}
	}

	UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(this);
	if (PMC)
	{
		PMC->SetMobility(EComponentMobility::Movable);
		PMC->SetupAttachment(SceneRoot);
		PMC->RegisterComponent();
		PMC->bUseAsyncCooking = false;
		PMC->bUseComplexAsSimpleCollision = false;
		PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PMC->SetGenerateOverlapEvents(false);
		PMC->SetCastShadow(false);
		PMC->SetReceivesDecals(false);
		MeshRoots.Add(PMC);
		int32 Section = 0;
		for (int32 I = 0; I < 8; ++I)
		{
			FRockSection& Sec = Sections[I];
			if (Sec.Tris.Num() == 0) continue;
			TArray<FVector2D> LUVs;
			LUVs.SetNumZeroed(Sec.Verts.Num());
			TArray<FLinearColor> LColors;
			LColors.Init(FLinearColor::White, Sec.Verts.Num());
			TArray<FProcMeshTangent> LTangents;
			LTangents.Reserve(Sec.Verts.Num());
			for (int32 V = 0; V < Sec.Verts.Num(); ++V)
			{
				LTangents.Add(TerrainTangent(Sec.Normals[V]));
			}
			PMC->CreateMeshSection_LinearColor(Section, Sec.Verts, Sec.Tris, Sec.Normals, LUVs, LColors, LTangents, false, false);
			if (GravelMIDs[I])
			{
				PMC->SetMaterial(Section, GravelMIDs[I]);
			}
			++Section;
		}
	}
	UE_LOG(LogThreeBody, Verbose, TEXT("Land 自然成簇碎屑：%d 颗不规则砂砾/碎块。"), RockCount);
}

// ============================================================================
// 4. 两串可追踪脚印：周文王（步幅大、暖暗土印）+ 追随者（步幅小、灰褐土印）
//    每步轮廓/朝向/尺寸确定性抖动并贴合精细地表；整串单 Section 共用 M_ChaogeTerrain_Blend，
//    顶点线性掩码取低冷度土色（非纯黑纯色），整体更淡、边缘不规则，仍沿金线外侧指向 B 火场。
// ============================================================================

void AThreeBodyWorldDirector::BuildFootprintTrails()
{
	// 单块无碰撞 PMC、单 Section：脚印不再使用离散黑/灰纯色分区，而是把连续顶点掩码交给
	// M_ChaogeTerrain_Blend 的同一套土/霜色带与细颗粒 PBR，整体更淡、随世界噪声自然斑驳。
	UMaterialInterface* TerrainBlend = LoadObject<UMaterialInterface>(nullptr, TerrainBlendMaterialPath);
	if (!TerrainBlend) TerrainBlend = LoadObject<UMaterialInterface>(nullptr, TerrainBlendFallbackPath);
	UMaterialInstanceDynamic* TrailMat = CreateTerrainBlendInstance(this, TerrainBlend, 0.36f, 1.0f, 0.34f);
	if (TrailMat) { RegisterPlainSurface(TrailMat); TrailMat->SetScalarParameterValue(TEXT("TrackOverlay"),1.f); MaterialRoots.Add(TrailMat); }
	if (!TrailMat)
	{
		TrailMat = GetMaterialHex(0x6E5A49u); // 新母材质缺失时回退单一淡土色，避免退回纯黑靴印
	}

	struct FTrailBuffer
	{
		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<FVector2D> UVs;
		TArray<FLinearColor> Colors;
		TArray<FProcMeshTangent> Tangents;
		TArray<int32> Tris;
	};
	FTrailBuffer Trail;

	// 靴底轮廓（单位米）：前掌宽、足弓收、后跟圆；每个顶点再叠加确定性径向抖动，使每步轮廓不同。
	static const float Outline[14][2] = {
		{ 0.215f, 0.000f }, { 0.195f, 0.060f }, { 0.130f, 0.085f }, { 0.050f, 0.080f },
		{ -0.015f, 0.050f }, { -0.070f, 0.062f }, { -0.135f, 0.045f }, { -0.160f, 0.000f },
		{ -0.135f, -0.045f }, { -0.070f, -0.062f }, { -0.015f, -0.050f }, { 0.050f, -0.080f },
		{ 0.130f, -0.085f }, { 0.195f, -0.060f }
	};

	FRandomStream Rng(0x0F0075);
	auto AppendPrint = [&](const FVector2D& Center, const FVector2D& Fwd2D, const FVector2D& Nrm2D, float Scale, float LiftM,
		const FLinearColor& CenterColor, const FLinearColor& EdgeColor)
	{
		const int32 Base = Trail.Verts.Num();
		auto AddVert = [&](float LocalF, float LocalL, const FLinearColor& Color) -> int32
		{
			const float Px = Center.X + (Fwd2D.X * LocalF + Nrm2D.X * LocalL) * Scale;
			const float Pz = Center.Y + (Fwd2D.Y * LocalF + Nrm2D.Y * LocalL) * Scale;
			// 统一按真实可见地表采样：A–B 焦点区自动取精修网格，其余区域取粗网格，避免 C→D 分岔脚印悬空。
			const float G = ThreeBodyLand::RenderedGroundCm(FVector(Px * 100.0f, Pz * 100.0f, 0.0f)) * 0.01f + LiftM;
			const FVector P(Px * 100.0f, Pz * 100.0f, G * 100.0f);
			const FVector N = ThreeBodyLand::VisualNormal(Px, Pz);
			const int32 Idx = Trail.Verts.Num();
			Trail.Verts.Add(P);
			Trail.Normals.Add(N);
			Trail.UVs.Add(FVector2D(0.5f + LocalF, 0.5f + LocalL));
			Trail.Colors.Add(Color);
			Trail.Tangents.Add(TerrainTangent(N));
			return Idx;
		};
		AddVert(0.0f, 0.0f, CenterColor);
		for (int32 I = 0; I < 14; ++I)
		{
			// 每步独立径向/前后抖动：不规则靴印边缘，不再像规则椭圆贴片
			const float EdgeJitter = 1.0f + Rng.FRandRange(-0.17f, 0.15f);
			const float FwdJitter = 0.010f * Rng.FRandRange(-1.0f, 1.0f);
			FLinearColor C = EdgeColor;
			C.R = FMath::Clamp(C.R + 0.035f * Rng.FRandRange(-1.0f, 1.0f), 0.0f, 1.0f);
			AddVert(Outline[I][0] * EdgeJitter + FwdJitter, Outline[I][1] * EdgeJitter, C);
		}
		for (int32 I = 0; I < 14; ++I)
		{
			// 朝上靴印在 UE 中需顺时针正面：cross 指向地面（负 Z）。
			Trail.Tris.Add(Base);
			Trail.Tris.Add(Base + 1 + ((I + 1) % 14));
			Trail.Tris.Add(Base + 1 + I);
		}
	};

	int32 PrintCount = 0;
	auto EmitTrail = [&](bool bWenwang)
	{
		const float Stride = bWenwang ? 0.86f : 0.72f; // 步幅差保留两串脚印可区分
		const float Scale = bWenwang ? 0.88f : 0.76f;   // 略收小，避免大块黑斑感
		// 冷度：周文王=暖暗土（冷度低），追随者=偏灰褐土（冷度略高）；整体比旧纯黑靴印淡得多
		const FLinearColor SoleCenter = bWenwang ? MakeFootprintMaskColor(0.035f) : MakeFootprintMaskColor(0.068f);
		const FLinearColor SoleEdge = bWenwang ? MakeFootprintMaskColor(0.080f) : MakeFootprintMaskColor(0.115f);
		const FLinearColor RimCenter = bWenwang ? MakeFootprintMaskColor(0.35f) : MakeFootprintMaskColor(0.38f);
		const FLinearColor RimEdge = bWenwang ? MakeFootprintMaskColor(0.43f) : MakeFootprintMaskColor(0.45f);
		int32 Step = 0;
		for (float S = TrailS0() + (bWenwang ? 0.f : 1.35f); S <= TrailS1(); S += Stride * Rng.FRandRange(.84f, 1.13f), ++Step)
		{
			const FGoldPathSample PS = SampleGoldPrefix(S);
			const FVector2D Nrm(-PS.Tan.Y, PS.Tan.X);
			const float Side = ((Step & 1) == 0) ? 1.0f : -1.0f;
			const float FootLat = Side * (bWenwang ? 0.097f : 0.078f) + Rng.FRandRange(-0.03f, 0.03f);
			const float TrailLat = (bWenwang ? TrailLatWenwang(S) : TrailLatFollower(S)) + FootLat;
			FVector2D Center(PS.Pos.X + Nrm.X * TrailLat, PS.Pos.Y + Nrm.Y * TrailLat);
			// Preserve alternating gait through patches of wind-erased prints.
			if (Rng.FRand() < .12f + .18f * FMath::Max(0.f,FMath::Sin(.46f*S))) continue;
			const float YawJit = Side * .092f + Rng.FRandRange(-.12f,.12f);
			const float Cy = FMath::Cos(YawJit);
			const float Sy = FMath::Sin(YawJit);
			const FVector2D FwdJ(PS.Tan.X * Cy - PS.Tan.Y * Sy, PS.Tan.X * Sy + PS.Tan.Y * Cy);
			const FVector2D NrmJ(-FwdJ.Y, FwdJ.X);
			const float ScaleJit = Scale * Rng.FRandRange(0.90f, 1.04f);
			// 仅 0.5 cm 土缘 / 1.0 cm 靴底微抬，避免悬空与 z-fighting；比旧版更低
			AppendPrint(Center, FwdJ, NrmJ, ScaleJit * 1.16f, 0.005f, RimCenter, RimEdge);
			AppendPrint(Center, FwdJ, NrmJ, ScaleJit, 0.010f, SoleCenter, SoleEdge);
			++PrintCount;
		}
	};
	EmitTrail(true);
	EmitTrail(false);

	// C→D 分岔与营地前缘：两股脚印在下层垭口汇合，近距离交代上行/营地来路方向。
	// 使用与 A–B 相同的单 Section 地表土色掩码，只是沿新路径分段铺印，不叠新地表。
	auto EmitPathTrail = [&](const TArray<FVector2D>& Points, float Stride, float FootLat, float Scale,
		const FLinearColor& SC, const FLinearColor& SE, const FLinearColor& RC, const FLinearColor& RE)
	{
		for (int32 Seg = 0; Seg + 1 < Points.Num(); ++Seg)
		{
			const FVector2D A = Points[Seg], B = Points[Seg + 1];
			const FVector2D V = B - A;
			const float L = V.Size();
			if (L < 0.05f) continue;
			const FVector2D Dir = V / L;
			const FVector2D Nrm(-Dir.Y, Dir.X);
			int32 Step = 0;
			for (float D = 0.42f; D < L - 0.25f; D += Stride, ++Step)
			{
				const float Side = ((Step & 1) == 0) ? 1.0f : -1.0f;
				const FVector2D Center = A + Dir * D + Nrm * (Side * FootLat + Rng.FRandRange(-0.028f, 0.028f));
				const float YawJit = Rng.FRandRange(-0.12f, 0.12f);
				const float Cy = FMath::Cos(YawJit), Sy = FMath::Sin(YawJit);
				const FVector2D FwdJ(Dir.X * Cy - Dir.Y * Sy, Dir.X * Sy + Dir.Y * Cy);
				const FVector2D NrmJ(-FwdJ.Y, FwdJ.X);
				const float ScaleJit = Scale * Rng.FRandRange(0.90f, 1.05f);
				AppendPrint(Center, FwdJ, NrmJ, ScaleJit * 1.14f, 0.006f, RC, RE);
				AppendPrint(Center, FwdJ, NrmJ, ScaleJit, 0.012f, SC, SE);
				++PrintCount;
			}
		}
	};
	const FLinearColor ForkSC = MakeFootprintMaskColor(0.10f), ForkSE = MakeFootprintMaskColor(0.18f);
	const FLinearColor ForkRC = MakeFootprintMaskColor(0.26f), ForkRE = MakeFootprintMaskColor(0.34f);
	EmitPathTrail({ FVector2D(-95.0f, 72.0f), FVector2D(-87.0f, 63.0f), FVector2D(-79.0f, 54.0f),
		FVector2D(-71.0f, 45.0f), FVector2D(-63.0f, 37.0f), FVector2D(-57.5f, 30.5f) },
		0.84f, 0.17f, 0.82f, ForkSC, ForkSE, ForkRC, ForkRE);
	EmitPathTrail({ FVector2D(-87.0f, 50.0f), FVector2D(-80.0f, 47.0f), FVector2D(-73.0f, 43.5f),
		FVector2D(-66.5f, 40.0f), FVector2D(-61.5f, 36.0f), FVector2D(-57.5f, 30.5f) },
		0.88f, 0.15f, 0.78f, ForkSC, ForkSE, ForkRC, ForkRE);
	// 皮帐迎风侧（西北侧）绕行旧足迹：色更淡、步幅略窄，集中在帐外弯道，不压入口正前方。
	const FLinearColor OldSC = MakeFootprintMaskColor(0.30f), OldSE = MakeFootprintMaskColor(0.38f);
	const FLinearColor OldRC = MakeFootprintMaskColor(0.42f), OldRE = MakeFootprintMaskColor(0.49f);
	EmitPathTrail({ FVector2D(-77.0f, 12.0f), FVector2D(-74.5f, 11.0f), FVector2D(-72.0f, 9.6f),
		FVector2D(-69.0f, 8.2f), FVector2D(-66.0f, 7.2f), FVector2D(-63.0f, 7.6f), FVector2D(-61.0f, 9.5f) },
		0.76f, 0.16f, 0.72f, OldSC, OldSE, OldRC, OldRE);

	// A: a short detour from the caravan tracks to the sand clock.
	// Shorten the last strides and turn both feet towards the latch.
	{
		const FGoldPathSample Junction = SampleGoldPrefix(16.f);
		const FVector2D Start = Junction.Pos + FVector2D(-Junction.Tan.Y,Junction.Tan.X)*TrailLatWenwang(16.f);
		const FVector2D Stop(-692.27,194.84), Box(-693.04,194.);
		const FVector2D Control = (Start+Stop)*.5 + FVector2D(1.1,-.42);
		const int32 Steps = FMath::Clamp(FMath::RoundToInt((Stop-Start).Size()/.62),3,16);
		for (int32 I=1; I<=Steps+1; ++I)
		{
			const double T = FMath::Min(1.,double(I)/Steps);
			const double Q = T*(1.25-.25*T);
			const FVector2D P = Start*((1-Q)*(1-Q))+Control*(2*Q*(1-Q))+Stop*(Q*Q);
			const FVector2D Dir = I>=Steps ? (Box-Stop).GetSafeNormal() :
				((Control-Start)*(1-Q)+(Stop-Control)*Q).GetSafeNormal();
			const FVector2D Across(-Dir.Y,Dir.X);
			const FVector2D FootPos = P+Across*((I%2 ? 1. : -1.)*(I>=Steps ? .166 : .102))
				+Dir*(I>Steps ? -.085 : 0.);
			AppendPrint(FootPos,Dir,Across,.98f,.005f,ForkRC,ForkRE);
			AppendPrint(FootPos,Dir,Across,.86f,.010f,ForkSC,ForkSE);
			++PrintCount;
		}
	}

	// D 营地火塘顺风灰烬拖痕：西北风 → 东南（+X,+Y），沿下风向铺出多股长宽/偏角不等的灰带。
	// 顶点色 B/A 驱动既有地表混合材质的焦土/灰烬色带；外缘退到接近地表土色，避免形成硬边贴片。
	auto AppendAshSmear = [&](float FireX, float FireZ, float Length, float HalfBase, float AngleOffsetDeg,
		float StartOffset, float LateralOffset, uint32 Seed)
	{
		FRandomStream AR(Seed);
		const float Ang = 0.78539816f + FMath::DegreesToRadians(AngleOffsetDeg);
		const FVector2D F(FMath::Cos(Ang), FMath::Sin(Ang)), N(-F.Y, F.X);
		constexpr int32 Rows = 9, Cols = 5;
		int32 RowIdx[Rows][Cols];
		auto AddAshVert = [&](double X, double Y, const FLinearColor& Color, float Lift)
		{
			const float G = ThreeBodyLand::RenderedGroundCm(FVector(X * 100.0, Y * 100.0, 0.0)) * 0.01f;
			const FVector P(X * 100.0, Y * 100.0, (G + Lift) * 100.0);
			const FVector Nrm = ThreeBodyLand::VisualNormal(X, Y);
			Trail.Verts.Add(P);
			Trail.Normals.Add(Nrm);
			Trail.UVs.Add(FVector2D(X * 0.35f, Y * 0.35f));
			Trail.Colors.Add(Color);
			Trail.Tangents.Add(TerrainTangent(Nrm));
			return Trail.Verts.Num() - 1;
		};
		for (int32 R = 0; R < Rows; ++R)
		{
			const float T = static_cast<float>(R) / static_cast<float>(Rows - 1);
			const float Dist = StartOffset + Length * T + 0.12f * FMath::Sin(T * 6.4f + Seed * 0.37f);
			const float Envelope = FMath::Pow(FMath::Max(0.0f, FMath::Sin(PI * FMath::Min(1.0f, 0.07f + T * 0.88f))), 0.62f);
			const float HalfW = FMath::Max(0.06f, HalfBase * Envelope * (0.74f + 0.34f * FMath::Sin(T * 10.7f + Seed * 0.53f)));
			const FVector2D Ctr = FVector2D(FireX, FireZ) + F * Dist
				+ N * (LateralOffset + 0.40f * FMath::Sin(T * 5.1f + Seed * 0.19f) + 0.15f * AR.FRandRange(-1.0f, 1.0f));
			for (int32 C = 0; C < Cols; ++C)
			{
				const float U = -1.0f + 2.0f * static_cast<float>(C) / static_cast<float>(Cols - 1);
				const float Core = 1.0f - FMath::Abs(U);
				const float Jag = 0.86f + 0.28f * AR.FRand();
				const FVector2D P = Ctr + N * (U * HalfW * Jag);
				const FLinearColor Col(0.31f + 0.04f * FMath::Abs(U), 0.05f, 0.04f + 0.78f * FMath::Pow(Core, 1.15f), 0.47f - 0.21f * Core);
				RowIdx[R][C] = AddAshVert(P.X, P.Y, Col, 0.008f + 0.002f * Core);
			}
		}
		for (int32 R = 0; R + 1 < Rows; ++R)
		{
			for (int32 C = 0; C + 1 < Cols; ++C)
			{
				const int32 A = RowIdx[R][C], B = RowIdx[R][C + 1];
				const int32 D = RowIdx[R + 1][C], E = RowIdx[R + 1][C + 1];
				// 顺时针正面朝上（与靴印相同约定）。
				Trail.Tris.Add(A); Trail.Tris.Add(B); Trail.Tris.Add(E);
				Trail.Tris.Add(A); Trail.Tris.Add(E); Trail.Tris.Add(D);
			}
		}
	};
	// D 营地火塘 #3（皮帐前营火）与 #2（石窗内火点）：主灰带 + 两侧细碎分流。
	AppendAshSmear(-64.5f, 27.5f, 4.4f, 0.82f, 0.0f, 0.95f, 0.0f, 17u);
	AppendAshSmear(-64.5f, 27.5f, 2.8f, 0.38f, -14.0f, 0.82f, 0.34f, 23u);
	AppendAshSmear(-64.5f, 27.5f, 2.3f, 0.32f, 16.0f, 0.90f, -0.42f, 29u);
	AppendAshSmear(-44.2f, 3.2f, 3.0f, 0.58f, 0.0f, 0.90f, 0.0f, 31u);
	AppendAshSmear(-44.2f, 3.2f, 2.0f, 0.28f, 12.0f, 0.82f, 0.24f, 37u);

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
	if (Trail.Verts.Num() > 0 && Trail.Tris.Num() > 0)
	{
		PMC->CreateMeshSection_LinearColor(0, Trail.Verts, Trail.Tris, Trail.Normals, Trail.UVs, Trail.Colors, Trail.Tangents, false, false);
		if (TrailMat) PMC->SetMaterial(0, TrailMat);
	}
	MeshRoots.Add(PMC);
	UE_LOG(LogThreeBody, Verbose, TEXT("Land 两串脚印：%d 步（周文王 + 追随者；单 Section 连续土色 + 不规则轮廓）。"), PrintCount);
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
