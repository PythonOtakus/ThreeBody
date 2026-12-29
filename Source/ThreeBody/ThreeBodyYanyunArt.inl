#pragma once

// 朝歌之路 · 整体地编优化（Yanyun Art Pass）
// 仅追加可见外观组件：远景山体环、写实植物群落、全图草甸。
// 不创建碰撞、不改玩法查询、不动既有 P1 地标与任务坐标。
// 所有组件挂到 WorldDirector 根节点并随 World 销毁；资产缺失时自动跳过。

#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/PackageName.h"
#include "ThreeBody.h"
#include "ThreeBodyLandscape.h"
#include "ThreeBodyWorldDirector.h"
#include "Generated/ThreeBodyWorldData.h"

namespace ThreeBodyYanyunArt
{
	using namespace ThreeBodyWorldData;

	// Metres, matching the corridor used by the terrain material.
	inline double PlainDistance(double X,double Y)
	{
		const FVector2D D(X+704.,Y-204.), AB(208.,-112.);
		return (D-AB*FMath::Clamp(FVector2D::DotProduct(D,AB)/AB.SizeSquared(),0.,1.)).Size();
	}

	inline double VisualGroundM(double X, double Z)
	{
		return static_cast<double>(ThreeBodyLand::VisualHeightM(static_cast<float>(X), static_cast<float>(Z)));
	}

	inline double VisualGroundCm(double X, double Z)
	{
		return VisualGroundM(X, Z) * 100.0;
	}

	// ------------------------------------------------------------------------
	// 1. 远景山体环：仅使用完整干净的 SM_Mountain_02..09（8 种写实雪山网格）+ MI_Iceland_Mountains_03/04
	//    已排除有渲染缺陷的网格：SM_Mountain_01（悬空弧带碎片）、SM_Iceland_Plateus_01（悬浮碎石）、
	//    SM_Iceland_Crest（高处可见白色平板顶）、SM_Iceland_Mountain_02（竖向尖刺碎冰感）。
	//    统一 XYZ 缩放（这些网格按 1/100 比例制作：10.24m 宽，缩放 62–76 得 635–778m 宽、高约 125–360m）。
	//    只作不可达背景，无碰撞、不投影；按网格真实最低点落地并整体下沉隐藏底边。
	// ------------------------------------------------------------------------
	inline void BuildBackdrop(AThreeBodyWorldDirector* Owner, USceneComponent* Root)
	{
		if (!Owner || !Root) return;
		constexpr int32 NumBgMeshes = 8;
		const TCHAR* MeshPaths[NumBgMeshes] = {
			TEXT("/Game/Iceland_Environment/Static_Meshes/SM_Mountain_02.SM_Mountain_02"),
			TEXT("/Game/Iceland_Environment/Static_Meshes/SM_Mountain_03.SM_Mountain_03"),
			TEXT("/Game/Iceland_Environment/Static_Meshes/SM_Mountain_04.SM_Mountain_04"),
			TEXT("/Game/Iceland_Environment/Static_Meshes/SM_Mountain_05.SM_Mountain_05"),
			TEXT("/Game/Iceland_Environment/Static_Meshes/SM_Mountain_06.SM_Mountain_06"),
			TEXT("/Game/Iceland_Environment/Static_Meshes/SM_Mountain_07.SM_Mountain_07"),
			TEXT("/Game/Iceland_Environment/Static_Meshes/SM_Mountain_08.SM_Mountain_08"),
			TEXT("/Game/Iceland_Environment/Static_Meshes/SM_Mountain_09.SM_Mountain_09")
		};
		UStaticMesh* Meshes[NumBgMeshes] = { nullptr };
		int32 Loaded = 0;
		for (int32 M = 0; M < NumBgMeshes; ++M)
		{
			Meshes[M] = LoadObject<UStaticMesh>(nullptr, MeshPaths[M]);
			if (Meshes[M]) ++Loaded;
		}
		if (Loaded == 0)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[YanyunArt] Iceland 远景山体缺失，跳过山体环。"));
			return;
		}
		// 原网格材质槽为 WorldGridMaterial；统一改用 Iceland 雪山材质（03 偏岩、04 偏雪）。
		UMaterialInterface* MatRock = LoadObject<UMaterialInterface>(nullptr,
			TEXT("/Game/Iceland_Environment/Materials/MI_Iceland_Mountains_03.MI_Iceland_Mountains_03"));
		UMaterialInterface* MatSnow = LoadObject<UMaterialInterface>(nullptr,
			TEXT("/Game/Iceland_Environment/Materials/MI_Iceland_Mountains_04.MI_Iceland_Mountains_04"));

		struct FBgPlacement
		{
			UStaticMesh* Mesh;
			UMaterialInterface* Mat;
			FTransform Xf;
		};
		TArray<FBgPlacement> Placements;
		Placements.Reserve(36);
		FRandomStream Rng(0x7A9A2026u);
		auto AddBackdrop = [&](int32 MeshIdx, bool bSnowMat, double X, double Z, double Scale, double Yaw, TOptional<double> FootM = {})
		{
			if (MeshIdx < 0 || MeshIdx >= NumBgMeshes || !Meshes[MeshIdx]) return;
			UMaterialInterface* Mat = bSnowMat ? MatSnow : MatRock;
			if (!Mat) Mat = Meshes[MeshIdx]->GetMaterial(0);
			const FBox B = Meshes[MeshIdx]->GetBoundingBox();
			const double BaseZ = FootM.IsSet() ? FootM.GetValue() : VisualGroundM(FMath::Clamp(X, -748.0, 748.0), FMath::Clamp(Z, -372.0, 372.0)) - 14.0;
			const FVector Loc(X * 100.0, Z * 100.0, BaseZ * 100.0 - static_cast<double>(B.Min.Z) * Scale);
			const FQuat Q = FRotator(0.0, Yaw, 0.0).Quaternion();
			// 统一 XYZ 缩放：禁止竖向拉伸，避免尖刺/陡墙。
			Placements.Add({ Meshes[MeshIdx], Mat, FTransform(Q, Loc, FVector(Scale)) });
		};

		// 南北两排外圈：每排 9 座，中心 |Z|=1300–1380m；半宽约 350m，最近边缘距可玩边界约 570m。
		for (int32 Side = -1; Side <= 1; Side += 2)
		{
			const int32 MeshShift = Side < 0 ? 0 : 3;
			for (int32 I = 0; I < 9; ++I)
			{
				const double X = -1320.0 + I * 330.0 + Rng.FRandRange(-35.0, 35.0);
				const double Z = Side * (1300.0 + Rng.FRandRange(0.0, 80.0));
				AddBackdrop((I + MeshShift) % NumBgMeshes, Rng.FRand() < 0.55f, X, Z,
					Rng.FRandRange(62.0, 76.0), Rng.FRandRange(-14.0, 14.0));
			}
		}
		// 东西两列外圈：每侧 5 座，补足侧向地平线。
		for (int32 Side = -1; Side <= 1; Side += 2)
		{
			const int32 MeshShift = Side < 0 ? 1 : 5;
			for (int32 I = 0; I < 5; ++I)
			{
				const double Z = -660.0 + I * 330.0 + Rng.FRandRange(-30.0, 30.0);
				const double X = Side * (1520.0 + Rng.FRandRange(0.0, 80.0));
				AddBackdrop((I + MeshShift) % NumBgMeshes, Rng.FRand() < 0.55f, X, Z,
					Rng.FRandRange(64.0, 76.0), Rng.FRandRange(-14.0, 14.0));
			}
		}
		// 四角补位：填住对角线方向地平线，避免出现天空缺口。
		for (int32 SX = -1; SX <= 1; SX += 2)
		{
			for (int32 SZ = -1; SZ <= 1; SZ += 2)
			{
				const double X = SX * (1420.0 + Rng.FRandRange(0.0, 50.0));
				const double Z = SZ * (1050.0 + Rng.FRandRange(0.0, 50.0));
				AddBackdrop((3 + (SX > 0 ? 2 : 0) + (SZ > 0 ? 4 : 0)) % NumBgMeshes, Rng.FRand() < 0.55f, X, Z,
					Rng.FRandRange(64.0, 72.0), Rng.FRandRange(-14.0, 14.0));
			}
		}

		// Iceland intermediate ridges. At these uniform scales the nearest corner
        // stays west of the playable boundary even after yaw rotation.
        AddBackdrop(5,false,-965.,230.,25.,11.,10.);
        AddBackdrop(3,false,-1035.,449.,32.,-9.,17.);
        AddBackdrop(7,false,-979.,92.,29.,38.,28.);
        AddBackdrop(7,false,-887.,217.,20.,-5.,10.);
        AddBackdrop(1,false,-907.,334.,20.,12.,21.);
        int32 Total = 0;
        for (const FBgPlacement& P : Placements)
		{
			if (!P.Mesh) continue;
			auto* C = NewObject<UStaticMeshComponent>(Owner);
			if (!C) continue;
			C->SetupAttachment(Root);
			C->SetMobility(EComponentMobility::Movable);
			C->SetStaticMesh(P.Mesh);
			if (P.Mat) C->SetMaterial(0, P.Mat);
			C->SetRelativeTransform(P.Xf);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetGenerateOverlapEvents(false);
			C->SetCanEverAffectNavigation(false);
			C->SetCastShadow(false);
			C->SetCullDistance(500000.0f);
			C->ComponentTags.Add(TEXT("YanyunBackdrop"));
			C->RegisterComponent();
			++Total;
		}
		UE_LOG(LogThreeBody, Log, TEXT("[YanyunArt] Iceland 远景山体环完成：%d 座（SM_Mountain_02..09 干净网格 + MI_03/04，统一缩放，无悬空碎片网格）。"), Total);
	}
	// ------------------------------------------------------------------------
	// 2. 写实植物群落：Megaplants（骨骼网格静态展示，关闭动画 Tick 控制开销）
	// ------------------------------------------------------------------------
	// Portal-local metres, matching PalaceArt and the route mesh exclusion.
	inline bool InsidePalace(double X, double Z)
	{
		if (X<592. || Z>-125.) return false;
		const double U=X-661.5, V=Z+151.9;
		const double Along=U*.25024-V*.96818, Side=FMath::Abs(U*.96818+V*.25024);
		return (Along>-1. && Along<117. && Side<59.) ||
			(Along>-10. && Along<=-1. && Side<6.5);
	}

	inline bool IsTreeSpotFree(double X, double Z, double RouteMargin, double TreeGap, double MinLakeQ, double MaxLakeQ = 0.0)
	{
		if (X < -750.0 || X > 750.0 || Z < -372.0 || Z > 372.0) return false;
		if (ThreeBody::SlopeAt(static_cast<float>(X), static_cast<float>(Z)) > 0.43f) return false;
		const float LQ = ThreeBody::LakeQMin(static_cast<float>(X), static_cast<float>(Z));
		if (LQ < MinLakeQ) return false;
		// 滨水植物：只在近岸带（MaxLakeQ>0）且不没入过深水体处落位。
		if (MaxLakeQ > 0.0 && (LQ > MaxLakeQ || VisualGroundM(X, Z) < -0.35)) return false;
		if (ThreeBodyRouteArt::Clear(FVector2D(X, Z)) < RouteMargin) return false;
		// 关键玩法/地标安全区
		if (FVector2D(X + 69.0, Z - 12.0).Size() < 10.0) return false;   // D 皮帐营地
		if (FVector2D(X + 297.0, Z - 149.0).Size() < 11.0) return false; // C 缩影岩
		if (FVector2D(X + 704.0, Z - 204.0).Size() < 9.0) return false;  // A 出生点
		if (FVector2D(X + 496.0, Z - 91.0).Size() < 11.0) return false;  // B 枯树火场
		if (FVector2D(X - 676.0, Z + 208.0).Size() < 22.0) return false; // 金字塔
		if (FVector2D(X - 224.0, Z + 110.0).Size() < 13.0) return false; // E 双星台地
		if (FVector2D(X - 523.0, Z + 272.0).Size() < 15.0) return false; // H 干仓
		if (ThreeBodyLand::DistanceToTrail(static_cast<float>(X), static_cast<float>(Z)) < 1.1f) return false;
		for (int32 I = 0; I < NumFires; ++I)
		{
			const FFireDef& F = Fires[I];
			if (FVector2D(X - F.X, Z - F.Z).Size() < 5.0) return false;
		}
		for (int32 I = 0; I < NumWoodPickups; ++I)
		{
			const FPickupDef& P = WoodPickups[I];
			if (FVector2D(X - P.X, Z - P.Z).Size() < 2.6) return false;
		}
		for (int32 I = 0; I < NumTrees; ++I)
		{
			const FTreeDef& T = Trees[I];
			if (FVector2D(X - T.X, Z - T.Z).Size() < FMath::Max(2.6, static_cast<double>(T.CollideRadius) + TreeGap)) return false;
		}
		for (int32 I = 0; I < NumPendulums; ++I)
		{
			const FPendulumDef& P = Pendulums[I];
			if (FVector2D(X - P.X, Z - P.Z).Size() < 7.5) return false;
		}
		return true;
	}

	struct FCluster
	{
		double X;
		double Z;
		double Spread;
		int32 Count;
	};

	inline bool PlaceSkeletalTree(AThreeBodyWorldDirector* Owner, USceneComponent* Root, USkeletalMesh* Mesh,
		UMaterialInterface* BarkMat, UMaterialInterface* FoliageMat,
		double X, double Z, double Scale, double Yaw, float CullDistance)
	{
		if (!Owner || !Root || !Mesh) return false;
		USkeletalMeshComponent* C = NewObject<USkeletalMeshComponent>(Owner);
		if (!C) return false;
		C->SetupAttachment(Root);
		C->SetMobility(EComponentMobility::Movable);
		C->SetSkinnedAssetAndUpdate(Mesh, true);
		C->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		C->SetAnimation(nullptr);
		// Megaplants 原材质父级依赖实验插件；这里替换为工程自有的树皮/叶片材质。
		const int32 NumSlots = C->GetNumMaterials();
		for (int32 S = 0; S < NumSlots; ++S)
		{
			UMaterialInterface* Orig = C->GetMaterial(S);
			const FString SlotName = Orig ? Orig->GetName() : FString();
			if (SlotName.Contains(TEXT("Foliage")) || SlotName.Contains(TEXT("Decoration")) || SlotName.Contains(TEXT("Leaf")))
			{
				if (FoliageMat) C->SetMaterial(S, FoliageMat);
			}
			else if (BarkMat)
			{
				C->SetMaterial(S, BarkMat);
			}
		}
		C->SetRelativeLocationAndRotation(
			FVector(X * 100.0, Z * 100.0, VisualGroundCm(X, Z) - 9.0),
			FRotator(0.0, Yaw, 0.0));
		C->SetRelativeScale3D(FVector(Scale));
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
		C->SetCastShadow(true);
		C->SetReceivesDecals(false);
		C->SetCullDistance(CullDistance);
		C->ComponentTags.Add(TEXT("YanyunVegetation"));
		C->RegisterComponent();
		C->SetComponentTickEnabled(false);
		return true;
	}

	inline int32 BuildTreeSpecies(AThreeBodyWorldDirector* Owner, USceneComponent* Root,
		const TCHAR* MeshPrefix, const TCHAR* const* Suffix, int32 NumVariants,
		const TCHAR* BarkTexPath, const TCHAR* FoliageTexPath, const FLinearColor& FoliageTint, float FoliageBrightness,
		const TCHAR* const* BranchPaths, int32 NumBranchMeshes, int32 BranchCount,
		double CrownCenter, double CrownRadius, double CrownHeight, double BranchScaleMin, double BranchScaleMax,
		double MinLakeQ, double MaxLakeQ, double SpreadScale,
		const FCluster* Clusters, int32 NumClusters, double MinGap, double MinScale, double MaxScale,
		FRandomStream& Rng, TArray<FVector2D>& Occupied, float CullDistance, bool bTallCanopy = false)
	{
		USkeletalMesh* Meshes[8] = { nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr };
		NumVariants = FMath::Clamp(NumVariants, 0, 8);
		int32 Loaded = 0;
		for (int32 V = 0; V < NumVariants; ++V)
		{
			const FString Pkg = FString::Printf(TEXT("%s%s"), MeshPrefix, Suffix[V]);
			const FString Leaf = FPackageName::GetShortName(Pkg);
			Meshes[V] = LoadObject<USkeletalMesh>(nullptr, *FString::Printf(TEXT("%s.%s"), *Pkg, *Leaf));
			if (Meshes[V]) ++Loaded;
		}
		if (Loaded == 0) return 0;

		// Megaplants 主树只含树干/枝条，叶片枝梢是 Instances 下的独立 StaticMesh。
		// 用 HISM 把静态枝叶簇按树冠体积批量附到每棵树干上，既补全树冠又保持低开销。
		UStaticMesh* BranchMeshes[12] = { nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr };
		TArray<FTransform> BranchItems[12];
		NumBranchMeshes = FMath::Clamp(NumBranchMeshes, 0, 12);
		int32 BranchLoaded = 0;
		for (int32 B = 0; B < NumBranchMeshes; ++B)
		{
			if (!BranchPaths || !BranchPaths[B]) continue;
			const FString Pkg = BranchPaths[B];
			const FString Leaf = FPackageName::GetShortName(Pkg);
			BranchMeshes[B] = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s.%s"), *Pkg, *Leaf));
			if (BranchMeshes[B]) ++BranchLoaded;
		}

		// 用自有母材质 + 该树种已导入的贴图生成树皮/叶片实例，避免缺失的 PVE 插件父材质。
		UMaterialInterface* BarkMaster = LoadObject<UMaterialInterface>(nullptr,
			TEXT("/Game/Chaoge/Yanyun/Materials/M_Yanyun_Bark.M_Yanyun_Bark"));
		UMaterialInterface* FoliageMaster = LoadObject<UMaterialInterface>(nullptr,
			TEXT("/Game/Chaoge/Yanyun/Materials/M_Yanyun_Foliage.M_Yanyun_Foliage"));
		UMaterialInstanceDynamic* FoliageMID = FoliageMaster ? UMaterialInstanceDynamic::Create(FoliageMaster, Owner) : nullptr;
		UMaterialInstanceDynamic* BarkMID = nullptr;
		if (BarkTexPath && *BarkTexPath)
		{
			BarkMID = BarkMaster ? UMaterialInstanceDynamic::Create(BarkMaster, Owner) : nullptr;
			if (BarkMID)
			{
				if (UTexture2D* T = LoadObject<UTexture2D>(nullptr, BarkTexPath)) BarkMID->SetTextureParameterValue(TEXT("BaseTex"), T);
				BarkMID->SetVectorParameterValue(TEXT("Tint"), FLinearColor(1.0f, 0.92f, 0.82f, 1.0f));
				BarkMID->SetScalarParameterValue(TEXT("Brightness"), 1.8f);
			}
		}
		if (FoliageMID)
		{
			if (UTexture2D* T = LoadObject<UTexture2D>(nullptr, FoliageTexPath)) FoliageMID->SetTextureParameterValue(TEXT("BaseTex"), T);
			FoliageMID->SetVectorParameterValue(TEXT("Tint"), FoliageTint);
			FoliageMID->SetScalarParameterValue(TEXT("Brightness"), FoliageBrightness);
		}
		// 蕨类/草本等无独立树皮材质的物种：所有槽位统一使用叶片材质。
		if (!BarkMID) BarkMID = FoliageMID;

		int32 Placed = 0;
		for (int32 C = 0; C < NumClusters; ++C)
		{
			const FCluster& Cl = Clusters[C];
			int32 ClusterPlaced = 0;
			for (int32 Try = 0; Try < Cl.Count * 14 && ClusterPlaced < Cl.Count; ++Try)
			{
				const double A = Rng.FRandRange(0.0, 2.0 * PI);
				const double R = Cl.Spread * SpreadScale * FMath::Sqrt(static_cast<double>(Rng.FRand()));
				const double X = Cl.X + FMath::Cos(A) * R;
				const double Z = Cl.Z + FMath::Sin(A) * R;
				if (!IsTreeSpotFree(X, Z, 4.8, MinGap * 0.7, MinLakeQ, MaxLakeQ)) continue;
				bool bTooClose = false;
				for (const FVector2D& Q : Occupied)
				{
					if (FVector2D(X - Q.X, Z - Q.Y).Size() < MinGap) { bTooClose = true; break; }
				}
				if (bTooClose) continue;
				const int32 V = Rng.RandRange(0, NumVariants - 1);
				USkeletalMesh* Mesh = nullptr;
				for (int32 K = 0; K < NumVariants && !Mesh; ++K)
				{
					Mesh = Meshes[(V + K) % NumVariants];
				}
				if (!Mesh) continue;
				// 大冠幅变体（A/B）略收，小冠幅变体（C/D）略放，统一成林冠层次。
				const double VariantBias = (V <= 1) ? 0.90 : 1.08;
				const double OriginalScale = Rng.FRandRange(MinScale, MaxScale) * VariantBias;
				const double Yaw = Rng.FRandRange(0.0, 360.0);
				// B 外侧风口。仅处理高冠层，保留 C 岩檐下的谷地林和低矮植物。
				double Growth = 1.;
				bool bExposed = false;
				if (bTallCanopy && X > -460. && X < -240. && Z > -50. && Z < 145.)
				{
					const double Fringe = (1. - FMath::SmoothStep(-335., -240., X))
						* (1. - FMath::SmoothStep(55., 145., Z));
					const double Ground = VisualGroundM(X, Z);
					// A → B prevailing wind. A higher upwind bank shelters the root.
					const double Shelter = FMath::SmoothStep(-1., 3., VisualGroundM(X-10.6, Z+5.7) - Ground);
					const double Ridge = FMath::SmoothStep(13., 27., Ground);
					const double Stress = Fringe * (.55 + .45 * Ridge) * (1. - .48 * Shelter);
					// Sample independently of yaw, without advancing the shared placement stream.
					FRandomStream Exposure(Rng.GetCurrentSeed() ^ 0x3158B4A1);
					bExposed = Exposure.FRand() < FMath::SmoothStep(.08, .95, Stress);
					Growth = 1. - .61 * Stress;
					// Keep the crest clear along the sightline from the B fire to the pyramid.
					// Allow lower trees to frame the opening on both sides.
					const double AxisY = 92. + (X + 496.) * (PyramidCenterZ - 92.) / (PyramidCenterX + 496.);
					const double Offset = FMath::Abs(Z - AxisY);
					const double Crest = FMath::SmoothStep(21., 30., Ground);
					bExposed |= Crest > .5 && Offset < 9.;
					Growth *= 1. - .35 * Crest * (1. - FMath::SmoothStep(9., 24., Offset));
				}
				const double Scale = OriginalScale * Growth;
				const double GateOffset = (X-588.)*.675 + (Z+77.)*.738;
				const bool bGateView = bExposed || PlainDistance(X,Z)<104. || InsidePalace(X,Z) || (BranchCount>0 && X>582. && X<667. &&
					GateOffset>-15. && GateOffset<11.);
				if (bGateView || PlaceSkeletalTree(Owner, Root, Mesh, BarkMID, FoliageMID, X, Z, Scale, Yaw, CullDistance))
				{
					Occupied.Add(FVector2D(X, Z));
					if (!bGateView) ++Placed;
					++ClusterPlaced;

					if (BranchLoaded > 0 && BranchCount > 0)
					{
						const FBoxSphereBounds TreeBounds = Mesh->GetBounds();
						const double TreeH = static_cast<double>(TreeBounds.BoxExtent.Z) * 2.0 * Scale;
						const double BaseX = X * 100.0, BaseY = Z * 100.0;
						const double BaseZ = VisualGroundCm(X, Z) - 9.0;
						for (int32 B = 0; B < BranchCount; ++B)
						{
							const double U = Rng.FRandRange(-1.0, 1.0);
							const double Theta = Rng.FRandRange(0.0, 2.0 * PI);
							const double Shell = FMath::Pow(static_cast<double>(Rng.FRand()), 0.32);
							const double Ring = FMath::Sqrt(FMath::Max(0.0, 1.0 - U * U)) * Shell;
							const double Px = FMath::Cos(Theta) * Ring * CrownRadius * TreeH;
							const double Py = FMath::Sin(Theta) * Ring * CrownRadius * TreeH;
							const double Pz = U * Shell * CrownHeight * TreeH + CrownCenter * TreeH;
							const double YawDeg = FMath::RadiansToDegrees(Theta) + Rng.FRandRange(-38.0, 38.0);
							const double PitchDeg = Rng.FRandRange(-64.0, -14.0);
							const double RollDeg = Rng.FRandRange(-24.0, 24.0);
							const double BScale = Rng.FRandRange(BranchScaleMin, BranchScaleMax) * (0.82 + 0.28 * OriginalScale) * Growth;
							int32 BV = Rng.RandRange(0, NumBranchMeshes - 1);
							for (int32 BTry = 0; BTry < NumBranchMeshes && !BranchMeshes[BV]; ++BTry) BV = (BV + 1) % NumBranchMeshes;
							if (bGateView || !BranchMeshes[BV]) continue;
							BranchItems[BV].Emplace(
								FRotator(PitchDeg, YawDeg, RollDeg),
								FVector(BaseX + Px, BaseY + Py, BaseZ + Pz),
								FVector(BScale));
						}
					}
				}
			}
		}

		int32 BranchGroups = 0;
		int32 BranchInstances = 0;
		for (int32 B = 0; B < NumBranchMeshes; ++B)
		{
			if (!BranchMeshes[B] || BranchItems[B].IsEmpty()) continue;
			auto* Group = NewObject<UHierarchicalInstancedStaticMeshComponent>(Owner);
			if (!Group) continue;
			Group->SetupAttachment(Root);
			Group->SetMobility(EComponentMobility::Movable);
			Group->SetStaticMesh(BranchMeshes[B]);
			const int32 Slots = Group->GetNumMaterials();
			for (int32 S = 0; S < Slots; ++S)
			{
				UMaterialInterface* Orig = Group->GetMaterial(S);
				const FString SlotName = Orig ? Orig->GetName() : FString();
				if (SlotName.Contains(TEXT("Foliage")) || SlotName.Contains(TEXT("Leaf")) || SlotName.Contains(TEXT("Decoration")))
				{
					if (FoliageMID) Group->SetMaterial(S, FoliageMID);
				}
				else if (BarkMID)
				{
					Group->SetMaterial(S, BarkMID);
				}
			}
			Group->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Group->SetGenerateOverlapEvents(false);
			Group->SetCanEverAffectNavigation(false);
			Group->SetCastShadow(true);
			Group->SetCullDistances(FMath::RoundToInt(CullDistance * 0.72f), FMath::RoundToInt(CullDistance));
			Group->ComponentTags.Add(TEXT("YanyunFoliage"));
			Group->AddInstances(BranchItems[B], false, false, false);
			Group->RegisterComponent();
			++BranchGroups;
			BranchInstances += BranchItems[B].Num();
		}
		if (Placed > 0)
		{
			UE_LOG(LogThreeBody, Log, TEXT("[YanyunArt]   %s: trunks=%d branches=%d groups=%d"),
				MeshPrefix, Placed, BranchInstances, BranchGroups);
		}
		return Placed;
	}

	inline int32 BuildMegaplants(AThreeBodyWorldDirector* Owner, USceneComponent* Root)
	{
		if (!Owner || !Root) return 0;
		FRandomStream Rng(0x59A1C0DEu);
		TArray<FVector2D> Occupied;
		Occupied.Reserve(160);

		// 银杏：C 岩檐坡脚、D 营地外缘、E 双星台地、H 湖岸的秋季金色主景。
		const FCluster GinkgoClusters[] = {
			{ -332.0, 101.0, 18.0, 8 },
			{ -306.0, 208.0, 16.0, 7 },
			{ -238.0, 131.0, 14.0, 6 },
			{ -132.0, 64.0, 14.0, 6 },
			{ -35.0, 55.0, 14.0, 5 },
			{ 15.0, 45.0, 14.0, 5 },
			{ 55.0, 15.0, 12.0, 4 },
			{ -10.0, 95.0, 14.0, 4 },
			{ 85.0, 15.0, 12.0, 4 },
			{ -48.0, 28.0, 12.0, 4 },
			{ -18.0, 22.0, 12.0, 4 },
			{ 12.0, 20.0, 12.0, 4 },
			{ 34.0, -2.0, 10.0, 3 },
			{ -62.0, 46.0, 12.0, 4 },
			{ 162.0, -122.0, 20.0, 10 },
			{ 262.0, -72.0, 18.0, 8 },
			{ 120.0, -62.0, 14.0, 6 },
			{ 200.0, -165.0, 14.0, 5 },
			{ 392.0, -238.0, 16.0, 6 },
			{ 590.0, -95.0, 12.0, 4 },
			{ -390.0, 55.0, 16.0, 4 }, { -350.0, 25.0, 16.0, 4 }, { -300.0, 45.0, 14.0, 4 }, { -255.0, 85.0, 14.0, 4 }, { -405.0, 5.0, 14.0, 4 },
			{ 330.0, -35.0, 16.0, 4 }, { 385.0, -5.0, 16.0, 4 }, { 455.0, -25.0, 16.0, 4 }, { 505.0, 15.0, 14.0, 4 }, { 425.0, -95.0, 14.0, 4 },
			{ 330.0, -250.0, 16.0, 4 }, { 385.0, -242.0, 14.0, 4 }, { 445.0, -248.0, 14.0, 4 }, { 505.0, -255.0, 14.0, 4 },
			{ 350.0, -335.0, 16.0, 4 }, { 430.0, -340.0, 16.0, 4 }, { 500.0, -338.0, 14.0, 4 },
			{ -25.0, 60.0, 10.0, 4 }, { 25.0, 40.0, 10.0, 4 }, { -5.0, 30.0, 10.0, 4 }, { 50.0, 25.0, 10.0, 4 },
			{ -80.0, 85.0, 10.0, 3 }, { 220.0, -70.0, 12.0, 5 }, { 360.0, -40.0, 12.0, 4 }, { 560.0, -150.0, 12.0, 4 }, { 380.0, -280.0, 12.0, 4 },
			{ -345.0, 150.0, 10.0, 4 }, { -270.0, 185.0, 10.0, 4 }, { 330.0, -115.0, 12.0, 4 }, { 395.0, -145.0, 12.0, 4 },
			{ 620.0, -120.0, 11.0, 4 }, { 660.0, -250.0, 11.0, 3 }, { 330.0, -300.0, 12.0, 4 }, { 520.0, -310.0, 12.0, 4 }
		};
		const TCHAR* GinkgoSuffix[4] = { TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D") };
		const TCHAR* GinkgoBranchPaths[5] = {
			TEXT("/Game/Megaplant_Library/Tree_Ginkgo/Instances/Ginkgo_Branch_01"),
			TEXT("/Game/Megaplant_Library/Tree_Ginkgo/Instances/Ginkgo_Branch_02"),
			TEXT("/Game/Megaplant_Library/Tree_Ginkgo/Instances/Ginkgo_Branch_03"),
			TEXT("/Game/Megaplant_Library/Tree_Ginkgo/Instances/Ginkgo_Branch_04"),
			TEXT("/Game/Megaplant_Library/Tree_Ginkgo/Instances/Ginkgo_Branch_05")
		};
		const int32 Ginkgo = BuildTreeSpecies(Owner, Root,
			TEXT("/Game/Megaplant_Library/Tree_Ginkgo/Tree_Ginkgo_01/Tree_Ginkgo_01_"),
			GinkgoSuffix, 4,
			TEXT("/Game/Megaplant_Library/Tree_Ginkgo/Textures/T_Ginkgo_Trunkmat_C.T_Ginkgo_Trunkmat_C"),
			TEXT("/Game/Megaplant_Library/Tree_Ginkgo/Textures/T_Ginkgo_Foliage_01_CA.T_Ginkgo_Foliage_01_CA"),
			FLinearColor(0.93f, 0.52f, 0.22f, 1.0f), 3.5f,
			GinkgoBranchPaths, 5, 42,
			0.66, 0.40, 0.36, 3.2, 5.0, 1.22, 0.0, 0.72,
			GinkgoClusters, UE_ARRAY_COUNT(GinkgoClusters),
			3.8, 0.95, 1.18, Rng, Occupied, 26000.0f, true);

		// 巨竹：C 岩檐背坡、D 营地后侧、E/F 过渡带与 H 湖南岸的竖向绿色骨架。
		const FCluster BambooClusters[] = {
			{ -326.0, 113.0, 12.0, 10 },
			{ -120.0, 58.0, 12.0, 10 },
			{ -104.0, 52.0, 10.0, 6 },
			{ -55.0, 70.0, 12.0, 6 },
			{ 5.0, 35.0, 12.0, 6 },
			{ 45.0, 5.0, 10.0, 5 },
			{ -5.0, 90.0, 12.0, 4 },
			{ -42.0, 18.0, 10.0, 5 },
			{ -15.0, 30.0, 10.0, 5 },
			{ 18.0, 26.0, 10.0, 4 },
			{ 38.0, 4.0, 10.0, 4 },
			{ 338.0, -70.0, 12.0, 8 },
			{ 198.0, -150.0, 10.0, 6 },
			{ 428.0, -312.0, 12.0, 6 },
			{ 250.0, -30.0, 12.0, 5 },
			{ -395.0, 30.0, 14.0, 5 }, { -355.0, 50.0, 14.0, 5 }, { -310.0, 20.0, 14.0, 5 }, { -270.0, 60.0, 12.0, 4 },
			{ 320.0, -20.0, 14.0, 5 }, { 375.0, 15.0, 14.0, 5 }, { 440.0, -10.0, 14.0, 5 }, { 495.0, -35.0, 14.0, 4 }, { 420.0, -80.0, 12.0, 4 },
			{ 345.0, -255.0, 14.0, 4 }, { 410.0, -242.0, 14.0, 4 }, { 470.0, -250.0, 14.0, 4 }, { 400.0, -338.0, 14.0, 4 }, { 480.0, -335.0, 14.0, 4 },
			{ -35.0, 40.0, 8.0, 5 }, { 20.0, 55.0, 8.0, 5 }, { -75.0, 70.0, 8.0, 5 }, { 280.0, -45.0, 9.0, 5 },
			{ 400.0, -50.0, 9.0, 5 }, { 390.0, -290.0, 9.0, 4 }, { 470.0, -300.0, 9.0, 4 },
			{ -340.0, 135.0, 8.0, 5 }, { -275.0, 170.0, 8.0, 5 }, { 315.0, -100.0, 9.0, 5 }, { 385.0, -135.0, 9.0, 5 }, { 610.0, -155.0, 9.0, 4 }
		};
		const TCHAR* BambooSuffix[4] = { TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D") };
		const TCHAR* BambooBranchPaths[7] = {
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Instances/Branch_Giant_Bamboo_01"),
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Instances/Branch_Giant_Bamboo_02"),
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Instances/Branch_Giant_Bamboo_03"),
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Instances/Branch_Giant_Bamboo_04"),
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Instances/Branch_Giant_Bamboo_05"),
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Instances/Branch_Giant_Bamboo_06"),
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Instances/Branch_Giant_Bamboo_07")
		};
		const int32 Bamboo = BuildTreeSpecies(Owner, Root,
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Tree_Giant_Bamboo_01/Tree_Giant_Bamboo_01_"),
			BambooSuffix, 4,
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Textures/T_Giant_Bamboo_01_Bark_C.T_Giant_Bamboo_01_Bark_C"),
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Textures/T_Giant_Bamboo_01_Foliage_CA.T_Giant_Bamboo_01_Foliage_CA"),
			FLinearColor(0.74f, 0.87f, 0.68f, 1.0f), 2.4f,
			BambooBranchPaths, 7, 32,
			0.66, 0.22, 0.36, 2.2, 3.6, 1.22, 0.0, 0.62,
			BambooClusters, UE_ARRAY_COUNT(BambooClusters),
			2.0, 1.0, 1.25, Rng, Occupied, 22000.0f, true);

		// 日本桧柏：A/B 霜原林缘与 F/G 岩坡的深绿常绿骨架，压住枯树火场的荒凉感。
		const FCluster CypressClusters[] = {
			{ -642.0, 165.0, 18.0, 8 },
			{ -590.0, 130.0, 16.0, 7 },
			{ -540.0, 80.0, 16.0, 7 },
			{ -470.0, 130.0, 14.0, 6 },
			{ -380.0, 150.0, 14.0, 6 },
			{ 430.0, 10.0, 16.0, 6 },
			{ 520.0, -40.0, 14.0, 6 },
			{ 620.0, -220.0, 14.0, 4 },
			{ 350.0, 40.0, 14.0, 5 },
			{ 560.0, -130.0, 14.0, 5 },
			{ 130.0, -40.0, 14.0, 5 },
			{ 280.0, -20.0, 14.0, 5 },
			{ 470.0, -20.0, 14.0, 5 },
			{ 600.0, -150.0, 14.0, 4 },
			{ -360.0, 10.0, 14.0, 4 }, { -280.0, 30.0, 14.0, 4 }, { 340.0, 10.0, 14.0, 4 }, { 460.0, 30.0, 14.0, 4 },
			{ 520.0, 0.0, 14.0, 4 }, { 380.0, -250.0, 14.0, 4 }, { 460.0, -340.0, 14.0, 4 },
			{ 400.0, -90.0, 11.0, 5 }, { 560.0, -60.0, 11.0, 4 }, { 650.0, -150.0, 11.0, 4 },
			{ 200.0, -185.0, 11.0, 4 }, { 300.0, -165.0, 11.0, 4 }, { 400.0, -170.0, 11.0, 4 }, { 470.0, -130.0, 11.0, 4 },
			{ 390.0, 25.0, 11.0, 4 }, { 460.0, 40.0, 11.0, 4 }, { 530.0, 15.0, 11.0, 4 }, { 640.0, -135.0, 11.0, 4 },
			{ 690.0, -235.0, 11.0, 4 }, { -90.0, 105.0, 10.0, 4 }, { -45.0, 108.0, 10.0, 4 }
		};
		const TCHAR* CypressSuffix[7] = { TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D"), TEXT("E"), TEXT("F"), TEXT("G") };
		const TCHAR* CypressBranchPaths[6] = {
			TEXT("/Game/Megaplant_Library/Tree_Japanese_Cypress/Instances/Tree_Japanese_Cypress_Branch_01"),
			TEXT("/Game/Megaplant_Library/Tree_Japanese_Cypress/Instances/Tree_Japanese_Cypress_Branch_02"),
			TEXT("/Game/Megaplant_Library/Tree_Japanese_Cypress/Instances/Tree_Japanese_Cypress_Branch_03"),
			TEXT("/Game/Megaplant_Library/Tree_Japanese_Cypress/Instances/Tree_Japanese_Cypress_Branch_04"),
			TEXT("/Game/Megaplant_Library/Tree_Japanese_Cypress/Instances/Tree_Japanese_Cypress_Branch_05"),
			TEXT("/Game/Megaplant_Library/Tree_Japanese_Cypress/Instances/Tree_Japanese_Cypress_Branch_06")
		};
		const int32 Cypress = BuildTreeSpecies(Owner, Root,
			TEXT("/Game/Megaplant_Library/Tree_Japanese_Cypress/Tree_Japanese_Cypress_01/Tree_Japanese_Cypress_01_"),
			CypressSuffix, 7,
			TEXT("/Game/Megaplant_Library/Tree_Japanese_Cypress/Textures/T_Japanese_Cypress_Bark_01_C.T_Japanese_Cypress_Bark_01_C"),
			TEXT("/Game/Megaplant_Library/Tree_Giant_Bamboo/Textures/T_Giant_Bamboo_01_Foliage_CA.T_Giant_Bamboo_01_Foliage_CA"),
			FLinearColor(0.52f, 0.76f, 0.64f, 1.0f), 2.2f,
			CypressBranchPaths, 6, 46,
			0.56, 0.36, 0.50, 3.4, 5.4, 1.22, 0.0, 0.72,
			CypressClusters, UE_ARRAY_COUNT(CypressClusters),
			3.4, 0.92, 1.15, Rng, Occupied, 28000.0f, true);

		// 垂柳：避热湖/浸泡湖岸线与 D 营地水岸的湿生灌木，补足水边软景与倒影层次。
		const FCluster WillowClusters[] = {
			{ -10.0, -16.0, 12.0, 4 }, { 25.0, -14.0, 12.0, 4 }, { 60.0, -18.0, 12.0, 4 }, { 92.0, -38.0, 12.0, 4 },
			{ 112.0, -70.0, 12.0, 3 }, { 65.0, -114.0, 12.0, 4 }, { 25.0, -116.0, 12.0, 4 }, { -45.0, -88.0, 12.0, 3 },
			{ -60.0, -58.0, 12.0, 3 }, { -70.0, 70.0, 12.0, 3 }, { -95.0, 60.0, 12.0, 3 },
			{ 320.0, -236.0, 12.0, 3 }, { 365.0, -232.0, 12.0, 4 }, { 410.0, -234.0, 12.0, 4 }, { 460.0, -238.0, 12.0, 4 },
			{ 505.0, -246.0, 12.0, 3 }, { 360.0, -342.0, 12.0, 4 }, { 420.0, -344.0, 12.0, 4 }, { 480.0, -340.0, 12.0, 4 },
			{ 520.0, -290.0, 12.0, 3 }, { 292.0, -290.0, 12.0, 3 },
			{ 300.0, -250.0, 9.0, 4 }, { 540.0, -250.0, 9.0, 4 }, { 400.0, -345.0, 9.0, 4 }, { 470.0, -345.0, 9.0, 4 }
		};
		const TCHAR* WillowSuffix[4] = { TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D") };
		const TCHAR* WillowBranchPaths[8] = {
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Instances/Branch_Arroyo_Willow_01"),
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Instances/Branch_Arroyo_Willow_02"),
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Instances/Branch_Arroyo_Willow_03"),
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Instances/Branch_Arroyo_Willow_04"),
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Instances/Branch_Arroyo_Willow_05"),
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Instances/Branch_Arroyo_Willow_06"),
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Instances/Branch_Arroyo_Willow_07"),
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Instances/Branch_Arroyo_Willow_08")
		};
		const int32 Willow = BuildTreeSpecies(Owner, Root,
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Shrub_Arroyo_Willow_01/Shrub_Arroyo_Willow_01_"),
			WillowSuffix, 4,
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Textures/T_Shrub_Arroyo_Willow_01_Bark_C.T_Shrub_Arroyo_Willow_01_Bark_C"),
			TEXT("/Game/Megaplant_Library/Shrub_Arroyo_Willow/Textures/T_Shrub_Arroyo_Willow_01_Foliage_CA.T_Shrub_Arroyo_Willow_01_Foliage_CA"),
			FLinearColor(0.71f, 0.89f, 0.65f, 1.0f), 2.15f,
			WillowBranchPaths, 8, 26,
			0.56, 0.42, 0.38, 2.2, 3.6, 1.06, 1.32, 0.70,
			WillowClusters, UE_ARRAY_COUNT(WillowClusters),
			2.6, 0.95, 1.18, Rng, Occupied, 22000.0f);

		// 欧洲蕨/蕨类：林缘与树下地被，补足近景草石之间的中层叶片。
		const FCluster FernClusters[] = {
			{ -330.0, 100.0, 10.0, 9 }, { -300.0, 190.0, 10.0, 8 }, { -250.0, 140.0, 10.0, 8 }, { -130.0, 60.0, 10.0, 9 },
			{ -35.0, 50.0, 10.0, 9 }, { 15.0, 40.0, 10.0, 8 }, { 55.0, 12.0, 10.0, 8 }, { 160.0, -120.0, 12.0, 10 },
			{ 250.0, -70.0, 12.0, 10 }, { 200.0, -170.0, 10.0, 8 }, { 330.0, -30.0, 10.0, 8 }, { 440.0, -10.0, 10.0, 8 },
			{ 500.0, -90.0, 10.0, 8 }, { 590.0, -95.0, 10.0, 7 }, { 620.0, -200.0, 10.0, 7 }, { 390.0, -238.0, 10.0, 8 },
			{ 450.0, -250.0, 10.0, 8 }, { 350.0, -335.0, 10.0, 8 }, { 480.0, -335.0, 10.0, 8 }, { -640.0, 160.0, 10.0, 7 },
			{ -540.0, 100.0, 10.0, 7 }, { -480.0, 70.0, 10.0, 7 },
			{ -30.0, 60.0, 8.0, 6 }, { 30.0, 50.0, 8.0, 6 }, { 300.0, -60.0, 8.0, 6 }, { 410.0, -50.0, 8.0, 6 }, { 570.0, -150.0, 8.0, 5 },
			{ -90.0, 95.0, 8.0, 6 }, { 250.0, -150.0, 8.0, 6 }, { 420.0, -130.0, 8.0, 6 }, { 620.0, -160.0, 8.0, 5 }
		};
		const TCHAR* FernSuffix[4] = { TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D") };
		const TCHAR* FernBranchPaths[8] = {
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Instances/Branch_Bracken_Fern_01"),
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Instances/Branch_Bracken_Fern_02"),
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Instances/Branch_Bracken_Fern_03"),
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Instances/Branch_Bracken_Fern_04"),
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Instances/Branch_Bracken_Fern_05"),
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Instances/Branch_Bracken_Fern_06"),
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Instances/Branch_Bracken_Fern_07"),
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Instances/Branch_Bracken_Fern_08")
		};
		const int32 Fern = BuildTreeSpecies(Owner, Root,
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Plant_Bracken_Fern_01/Plant_Bracken_Fern_01_"),
			FernSuffix, 4,
			TEXT(""),
			TEXT("/Game/Megaplant_Library/Plant_Bracken_Fern/Textures/T_Bracken_Fern_01_CA.T_Bracken_Fern_01_CA"),
			FLinearColor(0.73f, 0.84f, 0.52f, 1.0f), 1.75f,
			FernBranchPaths, 8, 13,
			0.44, 0.48, 0.36, 1.2, 1.9, 1.22, 0.0, 0.72,
			FernClusters, UE_ARRAY_COUNT(FernClusters),
			1.25, 1.0, 1.55, Rng, Occupied, 14000.0f);

		// 蒲草：双湖浅滩与岸线水草，绿叶与蒲棒成簇。
		const FCluster BulrushClusters[] = {
			{ -10.0, -22.0, 8.0, 8 }, { 15.0, -20.0, 8.0, 8 }, { 55.0, -20.0, 8.0, 8 }, { 85.0, -35.0, 8.0, 7 },
			{ 120.0, -70.0, 8.0, 6 }, { 50.0, -110.0, 8.0, 8 }, { 15.0, -112.0, 8.0, 7 }, { -55.0, -75.0, 8.0, 7 },
			{ 330.0, -242.0, 8.0, 7 }, { 380.0, -238.0, 8.0, 8 }, { 440.0, -240.0, 8.0, 8 }, { 495.0, -248.0, 8.0, 7 },
			{ 370.0, -340.0, 8.0, 8 }, { 440.0, -342.0, 8.0, 8 }, { 500.0, -338.0, 8.0, 7 }, { 525.0, -290.0, 8.0, 6 },
			{ 285.0, -292.0, 8.0, 6 }
		};
		const TCHAR* BulrushSuffix[6] = { TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D"), TEXT("E"), TEXT("F") };
		const TCHAR* BulrushBranchPaths[8] = {
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Instances/Common_Bulrush_Leaf_01"),
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Instances/Common_Bulrush_Leaf_02"),
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Instances/Common_Bulrush_Leaf_03"),
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Instances/Common_Bulrush_Leaf_04"),
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Instances/Common_Bulrush_Leaf_05"),
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Instances/Common_Bulrush_Top_01"),
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Instances/Common_Bulrush_Top_02"),
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Instances/Common_Bulrush_Top_03")
		};
		const int32 Bulrush = BuildTreeSpecies(Owner, Root,
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Plant_Bulrush_01/Plant_Common_Bulrush_01_"),
			BulrushSuffix, 6,
			TEXT(""),
			TEXT("/Game/Megaplant_Library/Plant_Bulrush/Textures/T_Plant_Bulrush_01_CA.T_Plant_Bulrush_01_CA"),
			FLinearColor(0.78f, 0.92f, 0.55f, 1.0f), 2.4f,
			BulrushBranchPaths, 8, 14,
			0.48, 0.20, 0.44, 1.4, 2.3, 0.96, 1.26, 0.70,
			BulrushClusters, UE_ARRAY_COUNT(BulrushClusters),
			0.75, 1.0, 1.45, Rng, Occupied, 14000.0f);

		// 干芦苇：湖岸稍高处与营地水边的金黄枯苇带，与蒲草形成干湿过渡。
		const FCluster DryReedClusters[] = {
			{ -5.0, -12.0, 8.0, 6 }, { 20.0, -10.0, 8.0, 6 }, { 65.0, -12.0, 8.0, 6 }, { 95.0, -30.0, 8.0, 5 },
			{ 70.0, -122.0, 8.0, 6 }, { 20.0, -124.0, 8.0, 6 }, { 315.0, -228.0, 8.0, 5 }, { 375.0, -222.0, 8.0, 6 },
			{ 450.0, -226.0, 8.0, 6 }, { 515.0, -236.0, 8.0, 5 }, { 350.0, -352.0, 8.0, 6 }, { 430.0, -354.0, 8.0, 6 },
			{ 505.0, -350.0, 8.0, 5 }
		};
		const TCHAR* DryReedSuffix[4] = { TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D") };
		const TCHAR* DryReedBranchPaths[12] = {
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_00"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_01"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_02"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_03"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_04"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_05"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_06"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_07"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_08"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Leaf_Dry_Common_Reed_09"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Flower_Dry_Common_Reed_01"),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Instances/Flower_Dry_Common_Reed_02")
		};
		const int32 DryReed = BuildTreeSpecies(Owner, Root,
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Plant_Dry_Common_Reeds_01/Plant_Dry_Common_Reed_"),
			DryReedSuffix, 4,
			TEXT(""),
			TEXT("/Game/Megaplant_Library/Plant_Dry_Common_Reeds/Textures/T_Dry_Common_Reed_Foliage_CA.T_Dry_Common_Reed_Foliage_CA"),
			FLinearColor(1.0f, 0.86f, 0.55f, 1.0f), 2.2f,
			DryReedBranchPaths, 12, 17,
			0.48, 0.22, 0.44, 1.5, 2.5, 0.96, 1.28, 0.70,
			DryReedClusters, UE_ARRAY_COUNT(DryReedClusters),
			0.85, 1.05, 1.55, Rng, Occupied, 15000.0f);

		UE_LOG(LogThreeBody, Log, TEXT("[YanyunArt] Megaplants 写实林境：银杏 %d，巨竹 %d，日本桧柏 %d，垂柳 %d，蕨类 %d，蒲草 %d，干芦苇 %d。"),
			Ginkgo, Bamboo, Cypress, Willow, Fern, Bulrush, DryReed);
		return Ginkgo + Bamboo + Cypress + Willow + Fern + Bulrush + DryReed;
	}
	// ------------------------------------------------------------------------
	// 3. 全图草甸：在线 Fab 免费 Project Nature Grass Library 写实扫描草丛
	// ------------------------------------------------------------------------
	inline bool IsMeadowSpotFree(double X, double Z)
	{
		if (X < -750.0 || X > 750.0 || Z < -374.0 || Z > 374.0) return false;
		if (ThreeBody::SlopeAt(static_cast<float>(X), static_cast<float>(Z)) > 0.40f) return false;
		if (ThreeBody::LakeQMin(static_cast<float>(X), static_cast<float>(Z)) < 1.16f) return false;
		if (ThreeBody::RouteDist(static_cast<float>(X), static_cast<float>(Z)) < 2.05f) return false;
		if (ThreeBodyLand::DistanceToTrail(static_cast<float>(X), static_cast<float>(Z)) < 0.65f) return false;
		if (FVector2D(X + 69.0, Z - 12.0).Size() < 4.5) return false;
		if (FVector2D(X + 297.0, Z - 149.0).Size() < 6.0) return false;
		if (FVector2D(X + 704.0, Z - 204.0).Size() < 2.8) return false;
		if (FVector2D(X + 692.0, Z - 195.0).Size() < 2.2) return false;
		if (FVector2D(X + 686.0, Z - 198.0).Size() < 2.2) return false;
		if (FVector2D(X - 676.0, Z + 208.0).Size() < 14.0) return false;
		if (FVector2D(X - 224.0, Z + 110.0).Size() < 9.0) return false;
		for (int32 I = 0; I < NumFires; ++I)
		{
			const FFireDef& F = Fires[I];
			if (FVector2D(X - F.X, Z - F.Z).Size() < 2.8) return false;
		}
		for (int32 I = 0; I < NumWoodPickups; ++I)
		{
			const FPickupDef& P = WoodPickups[I];
			if (FVector2D(X - P.X, Z - P.Z).Size() < 1.2) return false;
		}
		for (int32 I = 0; I < NumTrees; ++I)
		{
			const FTreeDef& T = Trees[I];
			if (FVector2D(X - T.X, Z - T.Z).Size() < FMath::Max(1.1, static_cast<double>(T.CollideRadius) + 0.6)) return false;
		}
		return true;
	}

	inline int32 BuildMeadow(AThreeBodyWorldDirector* Owner, USceneComponent* Root)
	{
		if (!Owner || !Root) return 0;
		// 在线 Fab 免费 Project Nature Grass Library：18 个低面数扫描草丛（Masked + TwoSidedFoliage + 风动）。
		struct FGrassAsset
		{
			const TCHAR* Path;
			float MinScale;
			float MaxScale;
			bool bLowType;
		};
		const FGrassAsset Assets[] = {
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_01_07_mesh"), 1.75f, 2.45f, true },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_02_07_mesh"), 1.45f, 2.05f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_03_01_mesh"), 1.20f, 1.65f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_04_01_mesh"), 1.35f, 1.95f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_05_01_mesh"), 1.20f, 1.65f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_05_02_mesh"), 1.20f, 1.65f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_06_01_mesh"), 1.45f, 2.05f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_08_02_mesh"), 1.80f, 2.50f, true },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_09_01_mesh"), 1.25f, 1.70f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_09_02_mesh"), 1.25f, 1.70f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_09_03_mesh"), 1.25f, 1.70f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_11_02_mesh"), 1.25f, 1.70f, false },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_12_01_mesh"), 1.95f, 2.70f, true },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_12_02_mesh"), 1.95f, 2.70f, true },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/lowGrass_01_01_SM"), 1.85f, 2.60f, true },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/lowGrass_05_01_SM"), 1.30f, 1.80f, true },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/lowGrass_10_01_SM"), 1.30f, 1.80f, true },
			{ TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/grass_10_01_mesh"), 1.50f, 2.05f, true }
		};
		const int32 NumAssets = UE_ARRAY_COUNT(Assets);
		// 低面数草种加权池（18 种各 1 份 + 24 个 50–360 面草种再加 1 份），平均约 222 面/簇。
		const int32 AssetPool[] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 2, 4, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 4, 5 };
		const int32 PoolCount = UE_ARRAY_COUNT(AssetPool);
		const int32 ShortPool[] = { 0, 7, 12, 13, 14, 17, 3, 6, 1 };
		const int32 ShortCount = UE_ARRAY_COUNT(ShortPool);
		// 贴地草毯只用超低面数草丛：50–356 面，平均约 154 面/簇。
		const int32 CarpetPool[] = { 12, 13, 14, 15, 16, 17 };
		const int32 CarpetCount = UE_ARRAY_COUNT(CarpetPool);
		enum { Pal_Lush = 0, Pal_Frost = 1, Pal_Golden = 2, Pal_Wet = 3, Pal_Rime = 4, NumPalettes = 5 };
		struct FPalette
		{
			FLinearColor Tint;
			float Brightness;
			float Saturation;
			float ColorVar;
		};
		const FPalette Palettes[NumPalettes] = {
			{ FLinearColor(0.86f, 0.98f, 0.70f, 1.0f), 0.98f, 0.95f, 0.08f },
			{ FLinearColor(0.94f, 0.88f, 0.68f, 1.0f), 0.94f, 0.72f, 0.07f },
			{ FLinearColor(1.00f, 0.90f, 0.64f, 1.0f), 0.98f, 0.88f, 0.08f },
			{ FLinearColor(0.80f, 0.95f, 0.68f, 1.0f), 0.96f, 1.00f, 0.08f },
			{ FLinearColor(.74f,.79f,.87f,1.f), .83f, .12f, .04f }
		};

		UStaticMesh* Meshes[24] = { nullptr };
		UMaterialInstanceDynamic* Mats[24][NumPalettes] = {};
		TArray<FTransform> Items[24][NumPalettes];
		int32 Loaded = 0;
		for (int32 I = 0; I < NumAssets; ++I)
		{
			const FString Pkg = Assets[I].Path;
			const FString Leaf = FPackageName::GetShortName(Pkg);
			Meshes[I] = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s.%s"), *Pkg, *Leaf));
			if (!Meshes[I]) continue;
			++Loaded;
			UMaterialInterface* BaseMat = Meshes[I]->GetMaterial(0);
			if (!BaseMat) continue;
			for (int32 P = 0; P < NumPalettes; ++P)
			{
				Mats[I][P] = UMaterialInstanceDynamic::Create(BaseMat, Owner);
				if (!Mats[I][P]) continue;
				Mats[I][P]->SetVectorParameterValue(TEXT("Tint"), Palettes[P].Tint);
				Mats[I][P]->SetScalarParameterValue(TEXT("Brightness"), Palettes[P].Brightness);
				Mats[I][P]->SetScalarParameterValue(TEXT("Saturation"), Palettes[P].Saturation);
				Mats[I][P]->SetScalarParameterValue(TEXT("ColorVariation"), Palettes[P].ColorVar);
			}
		}
		if (Loaded == 0)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[YanyunArt] PN 草地库缺失，跳过草甸。"));
			return 0;
		}

		auto Hash2D = [](int32 IX, int32 IZ) -> float
		{
			uint32 H = static_cast<uint32>(IX) * 374761393u + static_cast<uint32>(IZ) * 668265263u + 0x9E3779B9u;
			H = (H ^ (H >> 13)) * 1274126177u;
			H ^= (H >> 16);
			return static_cast<float>(H & 0xFFFFFFu) / static_cast<float>(0xFFFFFFu);
		};
		auto ValueNoise = [&Hash2D](double X, double Z, double Scale) -> float
		{
			const float FX = static_cast<float>(X / Scale);
			const float FZ = static_cast<float>(Z / Scale);
			const int32 IX = FMath::FloorToInt(FX);
			const int32 IZ = FMath::FloorToInt(FZ);
			const float TX = FX - IX;
			const float TZ = FZ - IZ;
			const float SX = TX * TX * (3.0f - 2.0f * TX);
			const float SZ = TZ * TZ * (3.0f - 2.0f * TZ);
			const float A = Hash2D(IX, IZ);
			const float B = Hash2D(IX + 1, IZ);
			const float C = Hash2D(IX, IZ + 1);
			const float D = Hash2D(IX + 1, IZ + 1);
			return FMath::Lerp(FMath::Lerp(A, B, SX), FMath::Lerp(C, D, SX), SZ);
		};
		auto RegionPalette = [&ValueNoise](double X, double Z, float Patch) -> int32
		{
			const double Margin = PlainDistance(X,Z) + (ValueNoise(X,Z,32.)-.5)*36.;
			if (Margin < 62.+Patch*46.) return Pal_Rime;
			if (Margin < 117.+Patch*46.) return Patch>.54f ? Pal_Golden : Pal_Frost;
			int32 BestReg = 0;
			float BestScore = 1.0e9f;
			for (int32 R = 0; R < NumRegions; ++R)
			{
				const FRegionDef& Reg = Regions[R];
				const float RX = static_cast<float>(X - Reg.X);
				const float RZ = static_cast<float>(Z - Reg.Z);
				const float Score = FMath::Sqrt(RX * RX + RZ * RZ) / FMath::Max(1.0f, Reg.Radius);
				if (Score < BestScore) { BestScore = Score; BestReg = R; }
			}
			const TCHAR RegId = Regions[BestReg].Id;
			const float CN = ValueNoise(X, Z, 9.0);
			switch (RegId)
			{
			case 'A': return (Patch > 0.56f && CN > 0.50f) ? Pal_Golden : Pal_Frost;
			case 'B': return CN > 0.50f ? Pal_Golden : Pal_Frost;
			case 'C': return CN < 0.40f ? Pal_Frost : (CN < 0.80f ? Pal_Lush : Pal_Golden);
			case 'D': return CN > 0.86f ? Pal_Golden : Pal_Lush;
			case 'E': return CN > 0.55f ? Pal_Golden : Pal_Lush;
			case 'F': return CN < 0.20f ? Pal_Lush : Pal_Golden;
			case 'G': return CN < 0.15f ? Pal_Frost : (CN < 0.35f ? Pal_Lush : Pal_Golden);
			case 'H': return CN > 0.35f ? Pal_Wet : Pal_Lush;
			default: return Pal_Lush;
			}
		};

		// 主草层：沿 7 条主/支路走廊，2.05–30m 内近路核心密、外缘疏，噪声形成草甸/裸土呼吸区。
		const double Step = 0.46;
		const double Band = 30.0;
		const double HashCell = 0.25;
		const int32 MaxInstances = 420000;
		FRandomStream Rng(0x6D0A1E5u);
		TSet<uint64> OccupiedCells;
		OccupiedCells.Reserve(260000);
		int32 Placed = 0;
		int32 PerPalette[NumPalettes] = { 0, 0, 0, 0 };
		for (int32 Rt = 0; Rt < NumRoutes && Placed < MaxInstances; ++Rt)
		{
			const FRouteDef& Route = Routes[Rt];
			for (int32 I = Route.FirstPoint; I < Route.FirstPoint + Route.NumPoints - 1 && Placed < MaxInstances; ++I)
			{
				const FColoredPoint& A = ThreeBodyPalaceLayout::Point(I);
				const FColoredPoint& B = ThreeBodyPalaceLayout::Point(I + 1);
				double DX = static_cast<double>(B.X - A.X);
				double DZ = static_cast<double>(B.Z - A.Z);
				const double Len = FMath::Sqrt(DX * DX + DZ * DZ);
				if (Len < 1e-3) continue;
				DX /= Len;
				DZ /= Len;
				const double NX = -DZ;
				const double NZ = DX;
				const int32 NS = FMath::CeilToInt(static_cast<float>(Len / Step));
				const int32 NT = FMath::CeilToInt(static_cast<float>(2.0 * Band / Step));
				for (int32 IS = 0; IS < NS && Placed < MaxInstances; ++IS)
				{
					const double S = (IS + 0.5 + (Rng.FRand() - 0.5) * 0.7) * Step;
					if (S > Len) continue;
					const double PX = A.X + DX * S;
					const double PZ = A.Z + DZ * S;
					for (int32 IT = 0; IT < NT && Placed < MaxInstances; ++IT)
					{
						const double T = (IT + 0.5 + (Rng.FRand() - 0.5) * 0.7) * Step - Band;
						const double D = FMath::Abs(T);
						if (D < 2.05 || D > Band) continue;
						const double X = PX + NX * T;
						const double Z = PZ + NZ * T;
						if (X < -750.0 || X > 750.0 || Z < -374.0 || Z > 374.0) continue;

						const float Patch = 0.62f * ValueNoise(X, Z, 13.0) + 0.38f * ValueNoise(X, Z, 4.2f);
						float Accept = FMath::Clamp((Patch - 0.24f) / 0.46f, 0.08f, 1.0f);
						if (D < 4.5) Accept *= FMath::Lerp(0.30f, 1.0f, FMath::Clamp(static_cast<float>((D - 2.05) / 2.45), 0.0f, 1.0f));
						else if (D < 14.0) Accept *= 1.25f;
						else if (D < 24.0) Accept *= 0.70f;
						else Accept *= 0.30f;
						if (Rng.FRand() > Accept) continue;

						const int32 QX = FMath::FloorToInt(static_cast<float>(X / HashCell));
						const int32 QZ = FMath::FloorToInt(static_cast<float>(Z / HashCell));
						bool bBlocked = false;
						for (int32 QDX = -1; QDX <= 1 && !bBlocked; ++QDX)
						{
							for (int32 QDZ = -1; QDZ <= 1; ++QDZ)
							{
								const uint64 Key = (static_cast<uint64>(static_cast<uint32>(QX + QDX)) << 32) | static_cast<uint32>(QZ + QDZ);
								if (OccupiedCells.Contains(Key)) { bBlocked = true; break; }
							}
						}
						if (bBlocked) continue;
						if (!IsMeadowSpotFree(X, Z)) continue;

						const float RD = ThreeBody::RouteDist(static_cast<float>(X), static_cast<float>(Z));
						float EdgeScale = 1.0f;
						if (RD < 4.2f) EdgeScale = FMath::Lerp(0.55f, 0.95f, FMath::Clamp((RD - 2.05f) / 2.15f, 0.0f, 1.0f));
						const int32 Pal = RegionPalette(X, Z, Patch);

						int32 Idx = 0;
						const bool bPreferShort = (RD < 4.2f) || (Patch < 0.42f);
						if (bPreferShort && Rng.FRand() < 0.82f) Idx = ShortPool[Rng.RandRange(0, ShortCount - 1)];
						else Idx = AssetPool[Rng.RandRange(0, PoolCount - 1)];
						if (!Meshes[Idx]) continue;

						const float PatchScale = FMath::Lerp(0.86f, 1.10f, FMath::Clamp((Patch - 0.30f) / 0.55f, 0.0f, 1.0f));
						const double Sc = Rng.FRandRange(Assets[Idx].MinScale, Assets[Idx].MaxScale) * EdgeScale * PatchScale;
						const FRotator Rot(Rng.FRandRange(-4.0, 4.0), Rng.FRandRange(0.0, 360.0), Rng.FRandRange(-4.0, 4.0));
						Items[Idx][Pal].Emplace(Rot, FVector(X * 100.0, Z * 100.0, VisualGroundCm(X, Z) - 2.0),
				Pal==Pal_Rime ? FVector(.84*Sc,.84*Sc,Sc*(.24+.36*Patch)) : FVector(Sc));
						OccupiedCells.Add((static_cast<uint64>(static_cast<uint32>(QX)) << 32) | static_cast<uint32>(QZ));
						++PerPalette[Pal];
						++Placed;
					}
				}
			}
		}

		// 贴地草毯层：A–H 分区圆盘 + 路缘 2.05–6.5m 带，使用超低面数草丛填充主草层空隙。
		const double CarpetCell = 0.22;
		TSet<uint64> CarpetCells;
		CarpetCells.Reserve(240000);
		auto TryPlaceCarpet = [&](double X, double Z, float DensityMul)
		{
			if (Placed >= MaxInstances) return;
			if (X < -750.0 || X > 750.0 || Z < -374.0 || Z > 374.0) return;
			const float Patch = 0.62f * ValueNoise(X, Z, 13.0) + 0.38f * ValueNoise(X, Z, 4.2f);
			float Accept = FMath::Clamp((Patch - 0.20f) / 0.50f, 0.10f, 1.0f) * DensityMul;
			if (Rng.FRand() > Accept) return;
			const int32 QX = FMath::FloorToInt(static_cast<float>(X / CarpetCell));
			const int32 QZ = FMath::FloorToInt(static_cast<float>(Z / CarpetCell));
			for (int32 QDX = -1; QDX <= 1; ++QDX)
			{
				for (int32 QDZ = -1; QDZ <= 1; ++QDZ)
				{
					const uint64 Key = (static_cast<uint64>(static_cast<uint32>(QX + QDX)) << 32) | static_cast<uint32>(QZ + QDZ);
					if (CarpetCells.Contains(Key)) return;
				}
			}
			if (!IsMeadowSpotFree(X, Z)) return;
			const float RD = ThreeBody::RouteDist(static_cast<float>(X), static_cast<float>(Z));
			float EdgeScale = 1.0f;
			if (RD < 4.2f) EdgeScale = FMath::Lerp(0.55f, 0.95f, FMath::Clamp((RD - 2.05f) / 2.15f, 0.0f, 1.0f));
			const int32 Pal = RegionPalette(X, Z, Patch);
			const int32 Idx = CarpetPool[Rng.RandRange(0, CarpetCount - 1)];
			if (!Meshes[Idx]) return;
			const float PatchScale = FMath::Lerp(0.90f, 1.12f, FMath::Clamp((Patch - 0.30f) / 0.55f, 0.0f, 1.0f));
			const double Sc = Rng.FRandRange(Assets[Idx].MinScale, Assets[Idx].MaxScale) * EdgeScale * PatchScale;
			const FRotator Rot(Rng.FRandRange(-5.0, 5.0), Rng.FRandRange(0.0, 360.0), Rng.FRandRange(-5.0, 5.0));
			Items[Idx][Pal].Emplace(Rot, FVector(X * 100.0, Z * 100.0, VisualGroundCm(X, Z) - 2.0),
				Pal==Pal_Rime ? FVector(.84*Sc,.84*Sc,Sc*(.24+.36*Patch)) : FVector(Sc));
			CarpetCells.Add((static_cast<uint64>(static_cast<uint32>(QX)) << 32) | static_cast<uint32>(QZ));
			++PerPalette[Pal];
			++Placed;
		};
		const double HubStep = 0.42;
		auto PlaceCarpetHub = [&](double CX, double CZ, double HR)
		{
			const int32 HN = FMath::CeilToInt(static_cast<float>(HR / HubStep));
			for (int32 GX = -HN; GX <= HN && Placed < MaxInstances; ++GX)
			{
				for (int32 GZ = -HN; GZ <= HN && Placed < MaxInstances; ++GZ)
				{
					const double LX = (GX + 0.15 + 0.7 * Rng.FRand()) * HubStep;
					const double LZ = (GZ + 0.15 + 0.7 * Rng.FRand()) * HubStep;
					const double D2 = LX * LX + LZ * LZ;
					if (D2 > HR * HR) continue;
					const double DN = FMath::Sqrt(D2) / HR;
					const float HubMul = FMath::Lerp(1.0f, 0.35f, static_cast<float>(DN * DN));
					TryPlaceCarpet(CX + LX, CZ + LZ, HubMul);
				}
			}
		};
		for (int32 R = 0; R < NumRegions && Placed < MaxInstances; ++R)
		{
			const FRegionDef& Reg = Regions[R];
			PlaceCarpetHub(Reg.X, Reg.Z, static_cast<double>(Reg.Radius) * 0.95);
		}
		// F 巨摆入口坡地 + F/G 宫门鞍部：主路线在宫门处改道到 WestPass，这里补两块草毯填谷。
		const FCluster ExtraHubs[] = {
			{ 390.0, -70.0, 62.0, 9 },
			{ 560.0, -150.0, 66.0, 9 }
		};
		for (const FCluster& Hub : ExtraHubs)
		{
			PlaceCarpetHub(Hub.X, Hub.Z, Hub.Spread);
		}
		const double StripStep = 0.44;
		const double StripHalf = 6.5;
		for (int32 Rt = 0; Rt < NumRoutes && Placed < MaxInstances; ++Rt)
		{
			const FRouteDef& Route = Routes[Rt];
			for (int32 I = Route.FirstPoint; I < Route.FirstPoint + Route.NumPoints - 1 && Placed < MaxInstances; ++I)
			{
				const FColoredPoint& A = ThreeBodyPalaceLayout::Point(I);
				const FColoredPoint& B = ThreeBodyPalaceLayout::Point(I + 1);
				double DX = static_cast<double>(B.X - A.X);
				double DZ = static_cast<double>(B.Z - A.Z);
				const double Len = FMath::Sqrt(DX * DX + DZ * DZ);
				if (Len < 1e-3) continue;
				DX /= Len;
				DZ /= Len;
				const double NX = -DZ;
				const double NZ = DX;
				const int32 NS = FMath::CeilToInt(static_cast<float>(Len / StripStep));
				const int32 NT = FMath::CeilToInt(static_cast<float>(2.0 * StripHalf / StripStep));
				for (int32 IS = 0; IS < NS && Placed < MaxInstances; ++IS)
				{
					const double S = (IS + 0.5 + (Rng.FRand() - 0.5) * 0.7) * StripStep;
					if (S > Len) continue;
					const double PX = A.X + DX * S;
					const double PZ = A.Z + DZ * S;
					for (int32 IT = 0; IT < NT && Placed < MaxInstances; ++IT)
					{
						const double T = (IT + 0.5 + (Rng.FRand() - 0.5) * 0.7) * StripStep - StripHalf;
						const double D = FMath::Abs(T);
						if (D < 2.05 || D > StripHalf) continue;
						TryPlaceCarpet(PX + NX * T, PZ + NZ * T, 0.75f);
					}
				}
			}
		}

		int32 Groups = 0;
		for (int32 I = 0; I < NumAssets; ++I)
		{
			if (!Meshes[I]) continue;
			for (int32 P = 0; P < NumPalettes; ++P)
			{
				// Filter after scatter so the seed and all exterior placements are stable.
				const int32 Trimmed=Items[I][P].RemoveAll([&](const FTransform& Instance)
				{
					const FVector Pos=Instance.GetLocation();
					if (P==Pal_Rime)
					{
						const double X=Pos.X*.01,Y=Pos.Y*.01;
						// The upwind ground shelters low grass. Sample once per tuft, never per frame.
						const float Rise = float(VisualGroundM(X-3.52,Y+1.90)-(Pos.Z+2.)*.01);
						const float Shelter=.60f*ValueNoise(X,Y,9.)+.40f*ValueNoise(X,Y,2.4)
							+FMath::Clamp(.21f*Rise,-.21f,.14f);
						if (Shelter < .54f || FMath::Square(X+693.)+FMath::Square(Y-195.) < 8.) return true;
					}
					return InsidePalace(Pos.X*.01,Pos.Y*.01);
				});
				Placed-=Trimmed;
				PerPalette[P]-=Trimmed;
				if (Items[I][P].IsEmpty()) continue;
				auto* Group = NewObject<UHierarchicalInstancedStaticMeshComponent>(Owner);
				if (!Group) continue;
				Group->SetupAttachment(Root);
				Group->SetMobility(EComponentMobility::Movable);
				Group->SetStaticMesh(Meshes[I]);
				if (Mats[I][P]) Group->SetMaterial(0, Mats[I][P]);
				Group->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				Group->SetGenerateOverlapEvents(false);
				Group->SetCanEverAffectNavigation(false);
				Group->SetCastShadow(false);
				if (Assets[I].bLowType) Group->SetCullDistances(9000, 13000);
				else Group->SetCullDistances(11000, 15000);
				Group->ComponentTags.Add(TEXT("YanyunMeadow"));
				Group->AddInstances(Items[I][P], false, false, false);
				Group->RegisterComponent();
				++Groups;
			}
		}
		UE_LOG(LogThreeBody, Log, TEXT("[YanyunArt] PN 写实草甸完成：%d 簇（%d 种扫描草丛，%d 组 HISM；青绿 %d / 霜白 %d / 金橄榄 %d / 湿绿 %d / 冻原 %d）。"),
			Placed, Loaded, Groups, PerPalette[Pal_Lush], PerPalette[Pal_Frost], PerPalette[Pal_Golden], PerPalette[Pal_Wet], PerPalette[Pal_Rime]);
		return Placed;
	}
	inline void Build(AThreeBodyWorldDirector* Owner, USceneComponent* Root)
	{
		if (!Owner || !Root) return;
		BuildBackdrop(Owner, Root);
		BuildMegaplants(Owner, Root);
		BuildMeadow(Owner, Root);
	}
}
