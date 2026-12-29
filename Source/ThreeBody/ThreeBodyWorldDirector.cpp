#include "ThreeBodyWorldDirector.h"
#include "ThreeBodyFireBridge.h"
#include "ThreeBodyMath.h"
#include "ThreeBodyLandscape.h"
#include "ThreeBody.h"
#include "Generated/ThreeBodyWorldData.h"

#include "ProceduralMeshComponent.h"
#include "Engine/World.h"
#include "Engine/Scene.h"
#include "Engine/StaticMesh.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/LightComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Components/SceneComponent.h"
#include "Components/LODSyncComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/AnimSequence.h"
#include "Animation/Skeleton.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/PackageName.h"
#include "UObject/ConstructorHelpers.h"
#include "UObject/UObjectGlobals.h"

// 私有非反射实现（仅本编译单元包含，Live Coding 友好；不改头文件与类布局）
#include "Components/MaterialBillboardComponent.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/GameModeBase.h"
#include "Components/PostProcessComponent.h"
namespace ThreeBodyScene
{
	// A separate render cache keeps Live Coding independent of FSkyFrame's layout.
	struct FFrostSky
	{
		TWeakObjectPtr<UStaticMeshComponent> Dome;
		TWeakObjectPtr<UMaterialInstanceDynamic> Material;
		float Coverage=0, Night=0;
	};
	static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FFrostSky> FrostSkies;
	struct FOrbitView
	{
		int32 Preview=0;
		float Time=0.f;
		TWeakObjectPtr<UMaterialBillboardComponent> Disks[3];
	};
	static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>,FOrbitView> Orbits;
	struct FAirSprite
	{
		TWeakObjectPtr<UMaterialBillboardComponent> Card;
		TWeakObjectPtr<UMaterialInstanceDynamic> Material;
		FVector Origin=FVector::ZeroVector, Forward=FVector::ForwardVector;
		float Age=1.f;
		bool Placed=false;
	};
	struct FAirPool
	{
		FAirSprite Slots[6];
		TWeakObjectPtr<USkeletalMeshComponent> Body;
		float Targets[4]{}, BreathPhase=.98f;
	};
	static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>,FAirPool> AirPools;

	// Transient render interpolation and batched scene queries, local to one PIE world.
	struct FSkyFrame
	{
		TArray<float> Current;
		float Seconds=0, Duration=0, ProbeIn=0;
		bool Initialized=false;
		TWeakObjectPtr<UPostProcessComponent> Grade;
		TFunction<void(FSkyFrame&,float)> Fade;
		struct FProbe
		{
			bool Exposed=false, NearFire=false;
			float SunYaw=0, FireYaw=0;
			FVector Fire=FVector::ZeroVector;
		} Probe[2];
	};
	static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FSkyFrame> SkyFrames;
}
#include "ThreeBodyPalaceArt.inl"
#include "ThreeBodyOpeningArt.inl"
#include "ThreeBodyWorldDirectorPrivate.inl"
#include "ThreeBodyWorldDirectorFollower.inl"
#include "ThreeBodyWenwang.inl"
namespace ThreeBodyScene
{
	// The managed manifest is immutable for one world build; UE retains only the resolved strings.
	static TMap<FString,FString> Paths;

	static TSharedRef<FJsonObject> Request(const TCHAR* Mode)
	{
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("mode"),Mode);
		return Input;
	}

	static bool LoadManifest(AThreeBodyWorldDirector* Director)
	{
		auto Input=Request(TEXT("manifest"));
		Input->SetNumberField(TEXT("scene"),Director->GetUniqueID());
		FString Data;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"),Input,Data)) return false;
		TArray<FString> Rows;
		Data.ParseIntoArrayLines(Rows,true);
		TMap<FString,FString> Next;
		for (const FString& Row:Rows)
		{
			FString Key,Path;
			if (!Row.Split(TEXT("|"),&Key,&Path) || Key.IsEmpty() || Path.IsEmpty()) return false;
			Next.Add(Key,Path);
		}
		Paths=MoveTemp(Next);
		return Paths.Num()>0;
	}

	static const FString& AssetPath(const TCHAR* Key)
	{
		if (const FString* Path=Paths.Find(Key)) return *Path;
		UE_LOG(LogThreeBody,Error,TEXT("Missing managed scene asset: %s"),Key);
		static const FString Empty;
		return Empty;
	}

	static bool Prepare(const TCHAR* Section,FString& Json,AThreeBodyWorldDirector* Director=nullptr)
	{
		auto Input=Request(TEXT("config"));
		Input->SetStringField(TEXT("source"),Json);
		Input->SetStringField(TEXT("section"),Section);
		if (Director)
		{
			TArray<TSharedPtr<FJsonValue>> Points;
			for (const auto Slot:{EThreeBodyFigure::King,EThreeBodyFigure::Guard})
			{
				const FVector Feet=Director->FigureGroundCm(Slot);
				for (double Axis:{Feet.X,Feet.Y,Feet.Z}) Points.Add(MakeShared<FJsonValueNumber>(Axis));
			}
			Input->SetArrayField(TEXT("anchors"),Points);
		}
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"),Input,Json) && !Json.IsEmpty();
	}
}

#include "ThreeBodyFabPass01.inl"
#include "ThreeBodyGuardPass01.inl"
#include "ThreeBodyDarkRuinsPass01.inl"
#include "ThreeBodyPortraitLight.inl"
#include "ThreeBodyPendulumArt.inl"
namespace ThreeBodyYanyunArt { inline double PlainDistance(double X,double Y); }
#include "ThreeBodyRouteArt.inl"
#include "ThreeBodyYanyunArt.inl"

#include "Components/PostProcessComponent.h"
#include "Components/BoxComponent.h"
#include "ThreeBodyHall.inl"

namespace
{
	constexpr uint32 ColMasonry = 0x8D8579;
	constexpr uint32 ColTowerStone = 0x55565D;
	constexpr uint32 ColPyramid = 0x3B4050;
	constexpr uint32 ColBasaltDark = 0x17191F;
	constexpr uint32 ColRock = 0x777873;
	constexpr uint32 ColBrass = 0xB88445;
	constexpr uint32 ColWoodDark = 0x33251D;
	constexpr uint32 ColWoodRed = 0x6A3324;
	constexpr uint32 ColBark = 0x5D4637;
	constexpr uint32 ColBrassDark = 0x8C6534;
	constexpr uint32 ColPathGold = 0xD6B16A;

	void AddTopTri(TArray<int32>& Tris, const TArray<FVector>& Verts, int32 A, int32 B, int32 C)
	{
		const FVector N = FVector::CrossProduct(Verts[B] - Verts[A], Verts[C] - Verts[A]);
		// UE 正面绕序与右手 cross 相反（引擎 Box 顶面 cross=-Z）；朝上表面需使 cross.Z < 0。
		if (N.Z > 0.0f)
		{
			Swap(B, C);
		}
		Tris.Add(A);
		Tris.Add(B);
		Tris.Add(C);
	}

	float JsYawToUeDeg(float JsYawRad)
	{
		// 网页版角色 local -Z 为正向：forward = (-sin(yaw), -cos(yaw))（x 东，z 南）。
		const float Dx = -FMath::Sin(JsYawRad);
		const float Dz = -FMath::Cos(JsYawRad);
		return FMath::RadiansToDegrees(FMath::Atan2(Dz, Dx));
	}

}

AThreeBodyWorldDirector::AThreeBodyWorldDirector()
{
	PrimaryActorTick.bCanEverTick = false;

	SceneRoot = CreateDefaultSubobject<USceneComponent>(TEXT("SceneRoot"));
	SceneRoot->SetMobility(EComponentMobility::Movable);
	RootComponent = SceneRoot;

	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeFinder(TEXT("/Engine/BasicShapes/Cube.Cube"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereFinder(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CylinderFinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> ConeFinder(TEXT("/Engine/BasicShapes/Cone.Cone"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> PlaneFinder(TEXT("/Engine/BasicShapes/Plane.Plane"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> MatFinder(TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (CubeFinder.Succeeded()) CubeMesh = CubeFinder.Object;
	if (SphereFinder.Succeeded()) SphereMesh = SphereFinder.Object;
	if (CylinderFinder.Succeeded()) CylinderMesh = CylinderFinder.Object;
	if (ConeFinder.Succeeded()) ConeMesh = ConeFinder.Object;
	if (PlaneFinder.Succeeded()) PlaneMesh = PlaneFinder.Object;
	if (MatFinder.Succeeded()) BaseShapeMaterial = MatFinder.Object;
}

void AThreeBodyWorldDirector::EnsureEngineAssets()
{
	if (!CubeMesh) CubeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (!SphereMesh) SphereMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	if (!CylinderMesh) CylinderMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	if (!ConeMesh) ConeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cone.Cone"));
	if (!PlaneMesh) PlaneMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	if (!BaseShapeMaterial) BaseShapeMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (!BaseShapeMaterial)
	{
		UE_LOG(LogThreeBody, Error, TEXT("BasicShapeMaterial 未找到，场景仍会搭建但使用引擎默认灰材质。"));
	}
}

void AThreeBodyWorldDirector::BuildWorld()
{
	for (auto It=ThreeBodyScene::FrostSkies.CreateIterator();It;++It)
		if (!It.Key().IsValid() || It.Key().Get()==this) It.RemoveCurrent();
	for (auto It=ThreeBodyScene::Orbits.CreateIterator();It;++It)
		if (!It.Key().IsValid() || It.Key().Get()==this) It.RemoveCurrent();
	for (auto It=ThreeBodyScene::AirPools.CreateIterator();It;++It)
		if (!It.Key().IsValid() || It.Key().Get()==this) It.RemoveCurrent();
	for (auto It=ThreeBodyScene::SkyFrames.CreateIterator();It;++It)
		if (!It.Key().IsValid() || It.Key().Get()==this) It.RemoveCurrent();
	ThreeBodyPalaceArt::ResetDirector(this);
	ThreeBodyOpeningArt::Reset(this);
	bWorldBuilt = false;
	ThreeBodyFabPass01::ResetDirector(this);
	ThreeBodyGuardPass01::ResetDirector(this);
	ThreeBodyDarkRuinsPass01::ResetDirector(this);
	ThreeBodyDirectorPrivate::ResetExtras(this);
	ThreeBodyFollower::ResetFollower(this);
	ThreeBodyWenwang::ResetWenwang(this);
	ThreeBodyPortraitLight::ResetDirector(this);
	ThreeBodyPendulumArt::ResetDirector(this);
	SetActorLocation(FVector::ZeroVector);
	if (!ThreeBodyScene::LoadManifest(this)) return;
	EnsureEngineAssets();
	if (!SceneRoot || !CubeMesh || !SphereMesh || !CylinderMesh || !ConeMesh)
	{
		UE_LOG(LogThreeBody, Error, TEXT("基础内置网格缺失，无法搭建朝歌世界。"));
		return;
	}

	auto Request=MakeShared<FJsonObject>();
	FString Plan;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"),Request,Plan)) return;
	TArray<FString> Jobs;
	Plan.ParseIntoArray(Jobs,TEXT("|"),true);
	for (int32 JobIndex=0;JobIndex<Jobs.Num();++JobIndex)
	{
		const FString Job=Jobs[JobIndex];
		if (Job==TEXT("palace"))
		{
			Request->SetBoolField(TEXT("palaceReady"),ThreeBodyPalaceArt::TryBuild(this,SceneRoot));
			if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"),Request,Plan)) return;
			TArray<FString> Remaining;
			Plan.ParseIntoArray(Remaining,TEXT("|"),true);
			Jobs.Append(Remaining);
		}
		else if (Job==TEXT("terrain")) BuildTerrain();
		else if (Job==TEXT("detail")) BuildLandscapeDetail();
		else if (Job==TEXT("apron")) BuildApron();
		else if (Job==TEXT("water")) BuildWater();
		else if (Job==TEXT("hall")) ThreeBodyHall::Build(this, SceneRoot);
		else if (Job==TEXT("gate")) BuildPyramidAndGate();
		else if (Job==TEXT("landmarks")) BuildLandmarksAndProps();
		else if (Job==TEXT("routes")) BuildRoutes();
		else if (Job==TEXT("pendulums")) BuildPendulums();
		else if (Job==TEXT("fires")) BuildFires();
		else if (Job==TEXT("pickups")) BuildPickups();
		else if (Job==TEXT("figures")) BuildFigures();
		else if (Job==TEXT("sky")) BuildSkyActors();
		else if (Job==TEXT("fab")) ThreeBodyFabPass01::Build(this);
		else if (Job==TEXT("guards")) ThreeBodyGuardPass01::Build(this);
		else if (Job==TEXT("ruins")) ThreeBodyDarkRuinsPass01::Build(this);
		else if (Job==TEXT("portrait")) ThreeBodyPortraitLight::Build(this);
		else if (Job==TEXT("opening"))
        {
            // The local PN meadow replaces the yellow cutout tufts, never the firewood or landmark trees.
            if (!FPackageName::DoesPackageExist(TEXT("/Game/PN_GrassLibrary/Meshes/grassMesh/lowGrass_05_01_SM")))
                ThreeBodyOpeningArt::Build(this);
        }
		else if (Job==TEXT("dusk")) ApplySky(EThreeBodySky::Dusk);
		else return;
	}
	bWorldBuilt = true;

	UE_LOG(LogThreeBody, Log, TEXT("朝歌世界搭建完成：地形块 %d，程序化网格 %d，形状组件 %d，实例化组件 %d，火源 %d，巨摆 %d，人物根 %d。"),
		ThreeBodyWorldData::ChunkCols * ThreeBodyWorldData::ChunkRows, MeshRoots.Num(), ShapeRoots.Num(), InstancedRoots.Num(), FireVisuals.Num(), PendulumVisuals.Num(), FigureRoots.Num());
}

// ============================================================================
// 组件 / 材质辅助
// ============================================================================

UMaterialInstanceDynamic* AThreeBodyWorldDirector::GetMaterialHex(uint32 HexRGB)
{
	if (UMaterialInstanceDynamic** Found = MaterialCache.Find(HexRGB))
	{
		return *Found;
	}
	if (!BaseShapeMaterial)
	{
		return nullptr;
	}
	UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(BaseShapeMaterial, this);
	if (MID)
	{
		MID->SetVectorParameterValue(FName(TEXT("Color")), ThreeBody::FromHex(HexRGB));
		MaterialRoots.Add(MID);
		MaterialCache.Add(HexRGB, MID);
	}
	return MID;
}

USceneComponent* AThreeBodyWorldDirector::NewSceneChild(USceneComponent* Parent, const FVector& LocM, const FRotator& Rot)
{
	USceneComponent* C = NewObject<USceneComponent>(this);
	C->SetMobility(EComponentMobility::Movable);
	C->SetupAttachment(Parent ? Parent : SceneRoot.Get());
	C->RegisterComponent();
	C->SetRelativeLocation(LocM * ThreeBody::M2U);
	C->SetRelativeRotation(Rot);
	return C;
}

UStaticMeshComponent* AThreeBodyWorldDirector::AddShapeM(UStaticMesh* Mesh, USceneComponent* Parent, const FVector& LocM, const FVector& ScaleM, const FRotator& Rot, uint32 HexRGB, bool bCollision, bool bCastShadow)
{
	if (!Mesh) return nullptr;
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
	C->SetMobility(EComponentMobility::Movable);
	C->SetStaticMesh(Mesh);
	C->SetupAttachment(Parent ? Parent : SceneRoot.Get());
	C->RegisterComponent();
	C->SetRelativeLocation(LocM * ThreeBody::M2U);
	C->SetRelativeRotation(Rot);
	C->SetRelativeScale3D(ScaleM);
	if (UMaterialInstanceDynamic* Mat = GetMaterialHex(HexRGB))
	{
		C->SetMaterial(0, Mat);
	}
	if (bCollision)
	{
		C->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
		C->SetCollisionObjectType(ECC_WorldStatic);
		C->SetCollisionResponseToAllChannels(ECR_Block);
	}
	else
	{
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	}
	C->SetGenerateOverlapEvents(false);
	C->SetCastShadow(bCastShadow);
	C->SetReceivesDecals(false);
	ShapeRoots.Add(C);
	return C;
}

UStaticMeshComponent* AThreeBodyWorldDirector::AddBoxM(USceneComponent* Parent, const FVector& CenterM, const FVector& SizeM, uint32 HexRGB, bool bCollision, const FRotator& Rot, bool bCastShadow)
{
	return AddShapeM(CubeMesh, Parent, CenterM, SizeM, Rot, HexRGB, bCollision, bCastShadow);
}

UStaticMeshComponent* AThreeBodyWorldDirector::AddCylinderM(USceneComponent* Parent, const FVector& CenterM, float RadiusM, float HeightM, uint32 HexRGB, bool bCollision, const FRotator& Rot, bool bCastShadow)
{
	return AddShapeM(CylinderMesh, Parent, CenterM, FVector(RadiusM * 2.0f, RadiusM * 2.0f, HeightM), Rot, HexRGB, bCollision, bCastShadow);
}

UStaticMeshComponent* AThreeBodyWorldDirector::AddSphereM(USceneComponent* Parent, const FVector& CenterM, const FVector& DiameterM, const FRotator& Rot, uint32 HexRGB, bool bCollision, bool bCastShadow)
{
	return AddShapeM(SphereMesh, Parent, CenterM, DiameterM, Rot, HexRGB, bCollision, bCastShadow);
}

UStaticMeshComponent* AThreeBodyWorldDirector::AddConeM(USceneComponent* Parent, const FVector& CenterM, float DiameterM, float HeightM, uint32 HexRGB, bool bCollision, bool bCastShadow)
{
	return AddShapeM(ConeMesh, Parent, CenterM, FVector(DiameterM, DiameterM, HeightM), FRotator::ZeroRotator, HexRGB, bCollision, bCastShadow);
}

UStaticMeshComponent* AThreeBodyWorldDirector::AddRodM(USceneComponent* Parent, const FVector& StartM, const FVector& EndM, float RadiusM, uint32 HexRGB, bool bCollision, bool bCastShadow)
{
	const FVector Delta = EndM - StartM;
	const float Len = Delta.Size();
	if (Len <= KINDA_SMALL_NUMBER) return nullptr;
	const FVector Center = (StartM + EndM) * 0.5f;
	const FRotator Rot = FRotationMatrix::MakeFromZ(Delta / Len).Rotator();
	return AddShapeM(CylinderMesh, Parent, Center, FVector(RadiusM * 2.0f, RadiusM * 2.0f, Len), Rot, HexRGB, bCollision, bCastShadow);
}

UStaticMeshComponent* AThreeBodyWorldDirector::AddRingM(USceneComponent* Parent, const FVector& CenterM, float RadiusM, float ThicknessM, float HeightM, uint32 HexRGB, int32 Segments)
{
	UStaticMeshComponent* Last = nullptr;
	const float Arc = 2.0f * PI * RadiusM / static_cast<float>(FMath::Max(1, Segments));
	for (int32 I = 0; I < Segments; ++I)
	{
		const float A = 2.0f * PI * static_cast<float>(I) / static_cast<float>(FMath::Max(1, Segments));
		const FVector P = CenterM + FVector(FMath::Cos(A) * RadiusM, FMath::Sin(A) * RadiusM, 0.0f);
		const float YawDeg = FMath::RadiansToDegrees(A) + 90.0f;
		Last = AddBoxM(Parent, P, FVector(Arc * 1.06f, ThicknessM, HeightM), HexRGB, false, FRotator(0.0f, YawDeg, 0.0f), false);
	}
	return Last;
}

UInstancedStaticMeshComponent* AThreeBodyWorldDirector::NewISM(UStaticMesh* Mesh, uint32 HexRGB, bool bCastShadow)
{
	if (!Mesh) return nullptr;
	UInstancedStaticMeshComponent* ISM = NewObject<UInstancedStaticMeshComponent>(this);
	ISM->SetMobility(EComponentMobility::Movable);
	ISM->SetStaticMesh(Mesh);
	ISM->SetupAttachment(SceneRoot);
	ISM->RegisterComponent();
	if (UMaterialInstanceDynamic* Mat = GetMaterialHex(HexRGB))
	{
		ISM->SetMaterial(0, Mat);
	}
	ISM->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	ISM->SetGenerateOverlapEvents(false);
	ISM->SetCastShadow(bCastShadow);
	InstancedRoots.Add(ISM);
	return ISM;
}

UProceduralMeshComponent* AThreeBodyWorldDirector::NewProcMesh(const TArray<FVector>& VertsCm, const TArray<int32>& Tris, const TArray<FVector>& Normals, uint32 HexRGB, bool bCollision, bool bCastShadow)
{
	UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(this);
	PMC->SetMobility(EComponentMobility::Movable);
	PMC->SetupAttachment(SceneRoot);
	PMC->RegisterComponent();
	PMC->bUseAsyncCooking = false;
	PMC->bUseComplexAsSimpleCollision = bCollision;
	if (bCollision)
	{
		PMC->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
		PMC->SetCollisionObjectType(ECC_WorldStatic);
		PMC->SetCollisionResponseToAllChannels(ECR_Block);
	}
	else
	{
		PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	}
	PMC->SetGenerateOverlapEvents(false);
	PMC->SetCastShadow(bCastShadow);

	TArray<FVector> SafeNormals = Normals;
	if (SafeNormals.Num() != VertsCm.Num())
	{
		SafeNormals.Init(FVector::UpVector, VertsCm.Num());
	}
	TArray<FVector2D> UVs;
	UVs.SetNumZeroed(VertsCm.Num());
	for (int32 I = 0; I < VertsCm.Num(); ++I)
	{
		UVs[I] = FVector2D(VertsCm[I].X * 0.01f, VertsCm[I].Y * 0.01f);
	}
	TArray<FLinearColor> Colors;
	Colors.Init(FLinearColor::White, VertsCm.Num());
	TArray<FProcMeshTangent> Tangents;
	Tangents.Init(FProcMeshTangent(1.0f, 0.0f, 0.0f), VertsCm.Num());
	PMC->CreateMeshSection_LinearColor(0, VertsCm, Tris, SafeNormals, UVs, Colors, Tangents, bCollision, true);
	if (UMaterialInstanceDynamic* Mat = GetMaterialHex(HexRGB))
	{
		PMC->SetMaterial(0, Mat);
	}
	MeshRoots.Add(PMC);
	return PMC;
}

// ============================================================================
// 1. 地形：72 块（12 × 6，对应策划案 128 m 逻辑格）× 3 m 网格，逐块带碰撞
// ============================================================================

namespace
{
	struct FHaulGroup
	{
		TWeakObjectPtr<AThreeBodyWorldDirector> Owner;
		TWeakObjectPtr<USkeletalMeshComponent> People[4];
		TWeakObjectPtr<UStaticMeshComponent> Rope[5];
		TWeakObjectPtr<UStaticMeshComponent> BetweenHands[4];
		FVector Exit=FVector::ZeroVector, Anchor=FVector::ZeroVector;
		TWeakObjectPtr<UPointLightComponent> Bounce;
	};
	FHaulGroup HaulGroups[ThreeBodyWorldData::NumWorkerStations];
}

void AThreeBodyWorldDirector::BuildTerrain()
{
	using namespace ThreeBodyWorldData;
	const int32 CellsX = TerrainCols - 1;
	const int32 CellsZ = TerrainRows - 1;
	auto HAt = [](int32 Ix, int32 Iz) -> float
	{
		Ix = FMath::Clamp(Ix, 0, TerrainCols - 1);
		Iz = FMath::Clamp(Iz, 0, TerrainRows - 1);
		return ThreeBody::IceShelfGrid()[Iz * TerrainCols + Ix];
	};

	for (int32 Cz = 0; Cz < ChunkRows; ++Cz)
	{
		const int32 R0 = FMath::RoundToInt(static_cast<float>(Cz * CellsZ) / static_cast<float>(ChunkRows));
		const int32 R1 = FMath::RoundToInt(static_cast<float>((Cz + 1) * CellsZ) / static_cast<float>(ChunkRows));
		for (int32 Cx = 0; Cx < ChunkCols; ++Cx)
		{
			const int32 C0 = FMath::RoundToInt(static_cast<float>(Cx * CellsX) / static_cast<float>(ChunkCols));
			const int32 C1 = FMath::RoundToInt(static_cast<float>((Cx + 1) * CellsX) / static_cast<float>(ChunkCols));
			const int32 W = C1 - C0 + 1;
			const int32 H = R1 - R0 + 1;
			TArray<FVector> Verts;
			TArray<FVector> Normals;
			TArray<int32> Tris;
			Verts.Reserve(W * H);
			Normals.Reserve(W * H);
			Tris.Reserve((W - 1) * (H - 1) * 6);

			for (int32 J = 0; J < H; ++J)
			{
				const int32 Iz = R0 + J;
				const float Z = TerrainOriginZ + Iz * TerrainCellM;
				for (int32 I = 0; I < W; ++I)
				{
					const int32 Ix = C0 + I;
					const float X = TerrainOriginX + Ix * TerrainCellM;
					const float Y = ThreeBody::IceShelfGrid()[Iz * TerrainCols + Ix];
					Verts.Add(FVector(X * 100.0f, Z * 100.0f, Y * 100.0f));
					const int32 Im = FMath::Max(Ix - 1, 0), Ip = FMath::Min(Ix + 1, TerrainCols - 1);
					const int32 Jm = FMath::Max(Iz - 1, 0), Jp = FMath::Min(Iz + 1, TerrainRows - 1);
					const float DhDx = (HAt(Ip, Iz) - HAt(Im, Iz)) / ((Ip - Im) * TerrainCellM);
					const float DhDz = (HAt(Ix, Jp) - HAt(Ix, Jm)) / ((Jp - Jm) * TerrainCellM);
					Normals.Add(FVector(-DhDx, -DhDz, 1.0f).GetSafeNormal());
				}
			}
			for (int32 J = 0; J < H - 1; ++J)
			{
				for (int32 I = 0; I < W - 1; ++I)
				{
					const int32 A = J * W + I;
					const int32 B = A + 1;
					const int32 C = A + W;
					const int32 D = C + 1;
					// UE 正面绕序：cross.Z < 0 才是朝上正面（渲染与复杂碰撞法线均一致）。
					Tris.Add(A); Tris.Add(C); Tris.Add(B);
					Tris.Add(B); Tris.Add(C); Tris.Add(D);
				}
			}
			const int32 ColIndex = (Cz * ChunkCols + Cx) * 3;
			const uint32 Hex = (static_cast<uint32>(TerrainChunkColors()[ColIndex]) << 16)
				| (static_cast<uint32>(TerrainChunkColors()[ColIndex + 1]) << 8)
				| static_cast<uint32>(TerrainChunkColors()[ColIndex + 2]);
			UProceduralMeshComponent* CollisionTerrain = NewProcMesh(Verts, Tris, Normals, Hex, true, true);
			if (CollisionTerrain)
			{
				// 保留原始 3 m 网格、复杂碰撞与对象通道不变；仅关闭可见性，避免纯色光滑三角地面盖住新的多色地表。
				CollisionTerrain->SetVisibility(false);
				CollisionTerrain->SetCastShadow(false);
			}
		}
	}
}

// ============================================================================
// 2. 远山裙边（与 js/chaoge-world.js 相同的四边放样思路，无碰撞）
// ============================================================================

namespace ThreeBody
{
	/** 远山裙边高度，输入米。东西山口在基础高度上单独留出视线。 */
	static float ApronY(float X, float Z)
	{
		const float Dx = FMath::Max(0.0f, FMath::Abs(X) - 768.0f);
		const float Dz = FMath::Max(0.0f, FMath::Abs(Z) - 384.0f);
		const float D = FMath::Sqrt(Dx * Dx + Dz * Dz);
		const float Base = D < 123.0f ? TerrainHeightM(X, Z) : 0.0f;
		const float U = FMath::Clamp(D / 640.0f, 0.0f, 1.0f);
		const float Rise = U * U * (3.0f - 2.0f * U);
		const float R1 = VNoise(X * 0.0032f + 3.1f, Z * 0.0032f - 1.7f);
		const float R2 = VNoise(X * 0.0064f - 4.2f, Z * 0.0064f + 6.3f);
		const float N1 = VNoise(X * 0.0108f + 1.3f, Z * 0.0108f - 2.7f);
		const float Blend = SmoothStep(18.0f, 116.0f, D + 12.0f * (N1 - 0.5f));
		const float Strike = Z * 0.006f + X * 0.0032f + 0.71f * R1 + 0.33f * R2;
		const float Fold = 1.0f - FMath::Abs(2.0f * VNoise(X * 0.0036f - 0.001f * Z + 0.34f * R2, Strike) - 1.0f);
		const float Cut = 1.0f - FMath::Abs(2.0f * VNoise(X * 0.014f - Z * 0.005f + 0.47f * N1, Strike * 1.63f + 0.26f * R2) - 1.0f);
		const float Ridge = Fold * (25.0f + 35.0f * R1) + N1 * 19.0f + Cut * Cut * (6.0f + 12.0f * Fold) + SmoothStep(0.47f, 0.63f, Fold) * 8.0f;
		const float West = 1.0f - SmoothStep(-640.0f, -180.0f, X);
		const float Original = Base * (1.0f - Blend) + Blend * (23.0f + 24.0f * R1 + 16.0f * R2 + Ridge) * (1.0f - 0.37f * West) + Rise * (49.0f + 43.0f * R1);
		if (X > 768.f)
		{
			// Continue the B-to-pyramid bearing beyond the east map edge. Blend
			// across both apron strips, leaving the playable perimeter intact.
			const float Depth = X - 768.f;
			const float Axis = 92.f + (X + 496.f) * (ThreeBodyWorldData::PyramidCenterZ - 92.f)
				/ (ThreeBodyWorldData::PyramidCenterX + 496.f);
			const float Offset = FMath::Abs(Z - Axis);
			const float HalfWidth = 64.f + .075f * Depth;
			const float Opening = SmoothStep(0.f, 102.f, Depth)
				* (1.f - SmoothStep(HalfWidth, HalfWidth + 114.f, Offset));
			const float Saddle = 39.f + 21.f * Fold + 12.f * R2 + 8.f * Cut * Cut + 32.f * Rise;
			return FMath::Lerp(Original, FMath::Min(Original, Saddle), Opening);
		}
        // Lower the non-playable apron behind the pass. Preserve the shared edge
        // exactly, including the north-west corner where the two strips meet.
        const float WestDepth = -X-768.f;
        const float Centre = 236.f+.54f*WestDepth;
        const float Width = 109.f+.32f*FMath::Max(0.f,WestDepth);
        const float Window=SmoothStep(0.f,74.f,WestDepth)
            *(1.f-SmoothStep(Width,Width+102.f,FMath::Abs(Z-Centre)));
        const float Floor=12.f+10.f*R2+9.f*Cut*Cut+4.f*N1
            +SmoothStep(230.f,600.f,WestDepth)*(14.f+Fold*19.f+N1*8.f);
        return FMath::Lerp(Original,FMath::Min(Original,Floor),Window);
	}
}

void AThreeBodyWorldDirector::BuildApron()
{
	using namespace ThreeBodyWorldData;
	// 远山裙边：远圈略加密（不增碰撞/不投影），四边仍为无碰撞单色远山。
	constexpr int32 FarCount = 79;
	TArray<float> XOff, ZOff;
	XOff.Reserve(FarCount);
	ZOff.Reserve(FarCount);
	XOff.Append({ 4.0f, 9.0f, 12.0f });
	ZOff.Append({ 4.0f, 9.0f, 12.0f });
	for (int32 I = 3; I < FarCount; ++I)
	{
		const float T = static_cast<float>(I - 1) / static_cast<float>(FarCount - 2);
		XOff.Add(12.0f + (700.0f - 12.0f) * FMath::Pow(T, 1.28f));
		ZOff.Add(12.0f + (740.0f - 12.0f) * FMath::Pow(T, 1.28f));
	}
	TArray<float> XMain, ZMain;
	for (int32 I = 0; I < TerrainCols; ++I) XMain.Add(TerrainOriginX + I * TerrainCellM);
	for (int32 I = 0; I < TerrainRows; ++I) ZMain.Add(TerrainOriginZ + I * TerrainCellM);

	TArray<float> XLo, XHi, ZLo, ZHi;
	for (int32 I = XOff.Num() - 1; I >= 0; --I) XLo.Add(-768.0f - XOff[I]);
	for (int32 I = 0; I < XOff.Num(); ++I) XHi.Add(768.0f + XOff[I]);
	for (int32 I = ZOff.Num() - 1; I >= 0; --I) ZLo.Add(-384.0f - ZOff[I]);
	for (int32 I = 0; I < ZOff.Num(); ++I) ZHi.Add(384.0f + ZOff[I]);

	auto SampleY = [](float X, float Z) -> float
	{
		if (X >= -768.001f && X <= 768.001f && Z >= -384.001f && Z <= 384.001f)
		{
			const int32 Ix = FMath::Clamp(FMath::RoundToInt((X - TerrainOriginX) / TerrainCellM), 0, TerrainCols - 1);
			const int32 Iz = FMath::Clamp(FMath::RoundToInt((Z - TerrainOriginZ) / TerrainCellM), 0, TerrainRows - 1);
			return ThreeBody::IceShelfGrid()[Iz * TerrainCols + Ix];
		}
		return ThreeBody::ApronY(X, Z);
	};
	// 解析连续高度场梯度 + 略大步长：法线不再随三角网格折线跳变，远山脊线过渡更柔和。
	auto ApronNormal = [](float X, float Z) -> FVector
	{
		const float E = 6.0f;
		const float DhDx = (ThreeBody::ApronY(X + E, Z) - ThreeBody::ApronY(X - E, Z)) / (2.0f * E);
		const float DhDz = (ThreeBody::ApronY(X, Z + E) - ThreeBody::ApronY(X, Z - E)) / (2.0f * E);
		const FVector N(-DhDx, -DhDz, 1.0f);
		const FVector Safe = N.GetSafeNormal();
		return Safe.IsNearlyZero() ? FVector::UpVector : Safe;
	};

	auto Strip = [this, &SampleY, &ApronNormal](const TArray<float>& Xs, const TArray<float>& Zs)
	{
		const int32 C = Xs.Num();
		const int32 R = Zs.Num();
		if (C < 2 || R < 2) return;
		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<int32> Tris;
		Verts.Reserve(C * R);
		Normals.SetNumZeroed(C * R);
		Tris.Reserve((C - 1) * (R - 1) * 6);
		for (int32 J = 0; J < R; ++J)
		{
			const float Z = Zs[J];
			for (int32 I = 0; I < C; ++I)
			{
				const float X = Xs[I];
				const float Y = SampleY(X, Z);
				Verts.Add(FVector(X * 100.0f, Z * 100.0f, Y * 100.0f));
				Normals[J * C + I] = ApronNormal(X, Z);
			}
		}
		// 邻域法线平滑两遍：抹平远山锯齿折面，同时保留大尺度山脊明暗。
		for (int32 Pass = 0; Pass < 2; ++Pass)
		{
			TArray<FVector> Smoothed = Normals;
			for (int32 J = 0; J < R; ++J)
			{
				for (int32 I = 0; I < C; ++I)
				{
					const int32 L = FMath::Max(I - 1, 0), Rr = FMath::Min(I + 1, C - 1);
					const int32 U = FMath::Max(J - 1, 0), D = FMath::Min(J + 1, R - 1);
					const FVector Avg = Normals[J * C + I] * 2.0f
						+ Normals[J * C + L] + Normals[J * C + Rr]
						+ Normals[U * C + I] + Normals[D * C + I];
					const FVector N = Avg.GetSafeNormal();
					Smoothed[J * C + I] = N.IsNearlyZero() ? FVector::UpVector : N;
				}
			}
			Normals = MoveTemp(Smoothed);
		}
		for (int32 J = 0; J < R - 1; ++J)
		{
			for (int32 I = 0; I < C - 1; ++I)
			{
				const int32 A = J * C + I;
				const int32 B = A + 1;
				const int32 Cc = A + C;
				const int32 D = Cc + 1;
				// 朝上裙边：UE 正面需 cross.Z < 0。
				Tris.Add(A); Tris.Add(Cc); Tris.Add(B);
				Tris.Add(B); Tris.Add(Cc); Tris.Add(D);
			}
		}
		if(auto* Rim=NewProcMesh(Verts, Tris, Normals, 0x666B75, false, false))
			if(auto* Mat=LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("M_ChaogeTerrain_Valley")))) Rim->SetMaterial(0,Mat);
	};

	TArray<float> XAll = XLo; XAll.Append(XMain); XAll.Append(XHi);
	TArray<float> ZAll = ZLo; ZAll.Append(ZMain); ZAll.Append(ZHi);
	TArray<float> ZTop = ZLo; ZTop.Add(-384.0f);
	TArray<float> ZBottom; ZBottom.Add(384.0f); ZBottom.Append(ZHi);
	TArray<float> XLeft = XLo; XLeft.Add(-768.0f);
	TArray<float> XRight; XRight.Add(768.0f); XRight.Append(XHi);

	Strip(XAll, ZTop);
	Strip(XAll, ZBottom);
	Strip(XLeft, ZMain);
	Strip(XRight, ZMain);
}

// ============================================================================
// 3. 双湖：不透明水面 + 190 块浮冰（40 避热湖内 / 54 浸泡湖内 / 46+50 岸圈）
// ============================================================================

void AThreeBodyWorldDirector::BuildWater()
{
	LastThaw = -1.f;
	using namespace ThreeBodyWorldData;

	auto BuildSurface = [this](const FWaterDef& W, const FColoredPoint* Outline, uint32 Hex, UMaterialInstanceDynamic*& OutMID) -> UProceduralMeshComponent*
	{
		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<int32> Tris;
		// Sample terrain depth once, in metres. Near-shore rings are denser so
		// the colour transition follows the actual lake bed on both shorelines.
		constexpr int32 Rings=56, N=LakeOutlineCount*2;
		TArray<FLinearColor> Colours;
		TArray<FVector2D> UV;
		auto AddWaterPoint=[&](double X,double Y)
		{
			const float Depth=FMath::Max(0.f,float(W.Y-ThreeBodyRouteArt::Ground(X,Y)));
			const float Noise=ThreeBody::VNoise(X*.19f,Y*.19f);
			Verts.Add(FVector(X,Y,W.Y)*100.);
			UV.Add(FVector2D(X,Y));
			Colours.Add(FLinearColor(FMath::Min(1.f,Depth/3.f),1.f-FMath::SmoothStep(.02f,.63f,Depth),Noise,1));
		};
		AddWaterPoint(W.X,W.Z);
		for(int32 J=1;J<=Rings;++J)
		{
			const double T=double(J)/Rings, F=T*(1.62-.62*T);
			for(int32 I=0;I<N;++I)
			{
				const auto& A=Outline[I/2];
				const auto& B=Outline[((I+1)/2)%LakeOutlineCount];
				AddWaterPoint(W.X+(.5*(A.X+B.X)-W.X)*F,W.Z+(.5*(A.Z+B.Z)-W.Z)*F);
			}
			for(int32 I=0;I<N;++I)
			{
				const int32 Start=1+(J-1)*N, A=Start+I, B=Start+(I+1)%N;
				if(J==1) AddTopTri(Tris,Verts,0,A,B);
				else
				{
					AddTopTri(Tris,Verts,A-N,A,B);
					AddTopTri(Tris,Verts,A-N,B,B-N);
				}
			}
		}
		Normals.Init(FVector::UpVector,Verts.Num());
		auto* PMC=NewObject<UProceduralMeshComponent>(this);
		PMC->SetupAttachment(SceneRoot);
		PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PMC->SetGenerateOverlapEvents(false);
		PMC->SetCastShadow(false);
		TArray<FProcMeshTangent> Tangents;
		Tangents.Init(FProcMeshTangent(1,0,0),Verts.Num());
		PMC->CreateMeshSection_LinearColor(0,Verts,Tris,Normals,UV,Colours,Tangents,false,false);
		PMC->RegisterComponent();
		MeshRoots.Add(PMC);
		OutMID = GetMaterialHex(Hex);
		if (PMC)
		{
			auto* Wind=LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("M_ChaogeLakeDeep")));
			if (!Wind) Wind=LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("M_ChaogeLakeWind")));
			if (Wind)
			{
				OutMID=UMaterialInstanceDynamic::Create(Wind,this);
				PMC->SetMaterial(0,OutMID);
			}
		}
		// The renderer tests this volume against the actual view (including free
		// cameras). The material clips the rectangle to the irregular shoreline.
		if(auto* Under=LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("M_LakeSubmerged"))))
		{
			auto* Bounds=NewObject<UBoxComponent>(this);
			Bounds->SetupAttachment(SceneRoot);
			// UE queries distance to the volume shape, even with all channels ignored.
			Bounds->SetCollisionResponseToAllChannels(ECR_Ignore);
			Bounds->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
			Bounds->SetGenerateOverlapEvents(false);
			Bounds->SetCanEverAffectNavigation(false);
			Bounds->SetRelativeLocationAndRotation(FVector(W.X,W.Z,W.Y-9.9)*100.,FRotator(0,-FMath::RadiansToDegrees(W.Rot),0));
			Bounds->SetBoxExtent(FVector(W.Rx*118.,W.Rz*118.,1000.));
			Bounds->RegisterComponent();
			auto* Filter=NewObject<UPostProcessComponent>(this);
			Filter->SetupAttachment(Bounds);
			Filter->bUnbound=false;
			Filter->BlendRadius=20.f;
			Filter->Priority=12.f;
			auto* WaterView=UMaterialInstanceDynamic::Create(Under,this);
			WaterView->SetVectorParameterValue(TEXT("Lake"),FLinearColor(W.X,W.Z,W.Y,W.Rot));
			WaterView->SetVectorParameterValue(TEXT("Axes"),FLinearColor(W.Rx,W.Rz,0,0));
			Filter->Settings.WeightedBlendables.Array.Add(FWeightedBlendable(1.f,WaterView));
			Filter->RegisterComponent();
		}
		return PMC;
	};
	BuildSurface(HotWater, LakeHotOutline, 0x1F4D60, HotWaterMID);
	BuildSurface(SoakWater, LakeSoakOutline, 0x2A5870, SoakWaterMID);

	// 湖岸不等宽湿线：沿地形与水位的真实交点重建一条贴地窄带，外缘按水位升高量收放，
	// 内缘压入水下少许。复用同一份 M_ChaogeTerrain_Blend 母材质与世界坐标纹理，不叠第二套地表、无碰撞。
	{
		UMaterialInterface* TerrainBlend = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend.M_ChaogeTerrain_Blend"));
		if (TerrainBlend)
		{
			UMaterialInstanceDynamic* WetMat = UMaterialInstanceDynamic::Create(TerrainBlend, this);
			if (WetMat)
			{
				WetMat->SetScalarParameterValue(FName(TEXT("NormalStrength")), 1.04f);
				WetMat->SetScalarParameterValue(FName(TEXT("RoughnessScale")), 0.58f);
				WetMat->SetScalarParameterValue(FName(TEXT("MaxAlbedoLuma")), 0.30f);
				MaterialRoots.Add(WetMat);
				auto BuildWetBand = [&](const FWaterDef& W, const FColoredPoint* Outline)
				{
					constexpr int32 NA = 192;
					TArray<FVector> Verts, Normals;
					TArray<int32> Tris;
					TArray<FVector2D> UVs;
					TArray<FLinearColor> Cols;
					TArray<FProcMeshTangent> Tangents;
					int32 Ring[NA][3];
					bool Valid[NA];
					FMemory::Memzero(Valid, sizeof(Valid));
					auto HeightAt = [&](double X, double Y) -> float
					{
						return ThreeBodyRouteArt::Ground(X, Y);
					};
					const FLinearColor WetInner(0.05f, 1.0f, 0.0f, 0.015f);
					const FLinearColor WetMid(0.12f, 0.68f, 0.0f, 0.10f);
					const FLinearColor WetOuter(0.28f, 0.09f, 0.0f, 0.43f);
					auto AddWetVertex = [&](double X, double Y, const FLinearColor& C)
					{
						const float G = HeightAt(X, Y);
						Verts.Add(FVector(X, Y, (G + 0.012f) * 100.0f));
						const FVector N = ThreeBodyLand::VisualNormal(X, Y);
						Normals.Add(N);
						UVs.Add(FVector2D(X * 0.25f, Y * 0.25f));
						Cols.Add(C);
						FVector T = FVector(1.0f, 0.0f, 0.0f) - N * N.X;
						if (T.SizeSquared() < 1.0e-4f) T = FVector(0.0f, 1.0f, 0.0f) - N * N.Y;
						T.Normalize();
						Tangents.Add(FProcMeshTangent(T.X, T.Y, T.Z));
						return Verts.Num() - 1;
					};
					for (int32 A = 0; A < NA; ++A)
					{
						const float Angle = 2.0f * PI * static_cast<float>(A) / static_cast<float>(NA);
						const double Dx = FMath::Cos(Angle), Dy = FMath::Sin(Angle);
						double RayT = 0.0;
						for (int32 I = 0; I < LakeOutlineCount; ++I)
						{
							const FColoredPoint& P0 = Outline[I];
							const FColoredPoint& P1 = Outline[(I + 1) % LakeOutlineCount];
							const double Ex = P1.X - P0.X, Ey = P1.Z - P0.Z;
							const double Den = Dx * Ey - Dy * Ex;
							if (FMath::Abs(Den) < 1e-7) continue;
							const double Qx = P0.X - W.X, Qy = P0.Z - W.Z;
							const double T = (Qx * Ey - Qy * Ex) / Den;
							const double S = (Qx * Dy - Qy * Dx) / Den;
							if (T > RayT && S >= -0.002 && S <= 1.002) RayT = T;
						}
						if (RayT <= 4.0) continue;
						// 沿射线寻找地形由水下升至水位的第一处交点。
						auto SignedAt = [&](double T) { return HeightAt(W.X + Dx * T, W.Z + Dy * T) - W.Y; };
						if (SignedAt(RayT * 0.15) > -0.01) continue;
						double CrossT = -1.0;
						double PrevT = RayT * 0.15, PrevS = SignedAt(PrevT);
						for (int32 S = 1; S <= 56; ++S)
						{
							const double T = RayT * (0.15 + 1.16 * static_cast<double>(S) / 56.0);
							const double CurS = SignedAt(T);
							if (PrevS < 0.0 && CurS >= 0.0)
							{
								double Lo = PrevT, Hi = T;
								for (int32 K = 0; K < 8; ++K)
								{
									const double Mid = 0.5 * (Lo + Hi);
									if (SignedAt(Mid) >= 0.0) Hi = Mid; else Lo = Mid;
								}
								CrossT = 0.5 * (Lo + Hi);
								break;
							}
							PrevT = T; PrevS = CurS;
						}
						if (CrossT < 0.0) continue;
						const float Wave = 0.5f + 0.28f * FMath::Sin(Angle * 3.0f + 0.7f)
							+ 0.18f * FMath::Sin(Angle * 7.0f - 1.3f) + 0.10f * FMath::Sin(Angle * 13.0f + 2.2f);
						const float WetRise = FMath::Clamp(0.035f + 0.28f * FMath::Clamp(Wave, 0.0f, 1.0f), 0.035f, 0.32f);
						const double ShoreX = W.X + Dx * CrossT, ShoreY = W.Z + Dy * CrossT;
						float LandDist = 0.0f;
						float PrevD = 0.0f, PrevH = 0.0f;
						for (int32 S = 1; S <= 36; ++S)
						{
							const float D = 0.11f * static_cast<float>(S);
							const float H = HeightAt(ShoreX + Dx * D, ShoreY + Dy * D) - W.Y;
							if (H >= WetRise)
							{
								const float Frac = (H > PrevH) ? FMath::Clamp((WetRise - PrevH) / (H - PrevH), 0.0f, 1.0f) : 1.0f;
								LandDist = PrevD + (D - PrevD) * Frac;
								break;
							}
							PrevD = D; PrevH = H;
						}
						if (LandDist <= 0.0f) continue;
						const double InDist = -0.30;
						const double MidDist = static_cast<double>(LandDist) * 0.42;
						const double OutDist = static_cast<double>(LandDist);
						Ring[A][2] = AddWetVertex(ShoreX + Dx * OutDist, ShoreY + Dy * OutDist, WetOuter);
						Ring[A][1] = AddWetVertex(ShoreX + Dx * MidDist, ShoreY + Dy * MidDist, WetMid);
						Ring[A][0] = AddWetVertex(ShoreX + Dx * InDist, ShoreY + Dy * InDist, WetInner);
						Valid[A] = true;
					}
					for (int32 A = 0; A < NA; ++A)
					{
						const int32 B = (A + 1) % NA;
						if (!Valid[A] || !Valid[B]) continue;
						for (int32 R = 0; R < 2; ++R)
						{
							const int32 A0 = Ring[A][R], A1 = Ring[A][R + 1];
							const int32 B0 = Ring[B][R], B1 = Ring[B][R + 1];
							// UE 俯视正面为顺时针：cross(v1-v0, v2-v0) 指向地面。
							Tris.Add(A0); Tris.Add(B1); Tris.Add(A1);
							Tris.Add(A0); Tris.Add(B0); Tris.Add(B1);
						}
					}
					if (Verts.Num() == 0 || Tris.Num() == 0) return;
					auto* PMC = NewObject<UProceduralMeshComponent>(this);
					if (!PMC) return;
					PMC->SetMobility(EComponentMobility::Movable);
					PMC->SetupAttachment(SceneRoot);
					PMC->RegisterComponent();
					PMC->bUseAsyncCooking = false;
					PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					PMC->SetGenerateOverlapEvents(false);
					PMC->SetCastShadow(false);
					PMC->SetReceivesDecals(false);
					PMC->CreateMeshSection_LinearColor(0, Verts, Tris, Normals, UVs, Cols, Tangents, false, false);
					PMC->SetMaterial(0, WetMat);
					MeshRoots.Add(PMC);
				};
				BuildWetBand(HotWater, LakeHotOutline);
				BuildWetBand(SoakWater, LakeSoakOutline);
			}
		}
	}

	const uint32 FloeHex[4] = { 0xEEF6FB, 0xD8E9F3, 0xE2EDF5, 0xE2EDF5 };
	for (int32 Cat = 0; Cat < 4; ++Cat)
	{
		FloeMeshes[Cat] = NewISM(ThreeBodyRouteArt::Asset(Cat%2 ? ThreeBodyRouteArt::Shale : ThreeBodyRouteArt::Chip), FloeHex[Cat], false);
		if (auto* Floe=FloeMeshes[Cat])
		{
			// Groups 2/3 are bank dressing. Keep their original nonblocking behaviour.
			if(Cat<2)
			{
				Floe->SetCollisionObjectType(ECC_WorldStatic);
				Floe->SetCollisionResponseToAllChannels(ECR_Ignore);
				Floe->SetCollisionResponseToChannel(ECC_Pawn,ECR_Block);
				Floe->SetCanEverAffectNavigation(false);
				Floe->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
			}
			if (auto* Ice=LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("M_ChaogeFrostRock"))))
				Floe->SetMaterial(0,Ice);
		}
	}
	for (int32 I = 0; I < NumFloes; ++I)
	{
		const FFloeDef& F = Floes[I];
		const int32 Cat = FMath::Clamp(F.Category, 0, 3);
		UInstancedStaticMeshComponent* ISM = FloeMeshes[Cat];
		if (!ISM) continue;
		// 数据里的 Y 为浮冰顶面；球心下沉半个厚度。
		const FVector LocCm(F.X * 100.0f, F.Z * 100.0f, (F.Y - F.Height * 0.5f) * 100.0f);
		const FRotator Rot(0.0f, FMath::RadiansToDegrees(F.Rot), 0.0f);
		const auto Bounds=ISM->GetStaticMesh()->GetBounds();
		const FVector Scale=FVector(F.Diameter,F.Diameter*.81f,FMath::Max(.06f,F.Height))*50./Bounds.BoxExtent;
		ISM->AddInstance(FTransform(Rot, LocCm-Rot.RotateVector(Scale*Bounds.Origin), Scale), false);
	}
}

// ============================================================================
// 4. 路线贴地色带（主线金 / 替代蓝灰 / 解锁亮石；不可通行的湖面段自动跳过）
// ============================================================================

void AThreeBodyWorldDirector::BuildRoutes()
{
	using namespace ThreeBodyWorldData;
	auto RibbonOK = [](float X, float Z) -> bool
	{
		const float Y = ThreeBody::TerrainHeightM(X, Z);
		if (ThreeBody::LakeQ(HotWater, X, Z) < 1.30f && Y < HotWater.Y + 0.08f) return false;
		if (ThreeBody::LakeQ(SoakWater, X, Z) < 1.30f && Y < SoakWater.Y + 0.08f) return false;
		return true;
	};

	for (int32 R = 0; R < NumRoutes; ++R)
	{
		const FRouteDef& Def = Routes[R];
		if (!Def.bShowIn3D) continue;
		const FString Key(Def.Key);
		// 禁用游戏世界中的黄色调试路线带（主金线）；HUD 舆图路线、脚印、地标与碰撞全部保留。
		if (Key != TEXT("unlockTransport")) continue;
		const float HalfW = 0.10f;
		uint32 Hex = Def.ColorHex;
		if (Key == TEXT("gold")) Hex = ColPathGold;
		else if (Key == TEXT("altLower")) Hex = 0x8FC7D4;
		else if (Key == TEXT("altRidge")) Hex = 0x8FA6B4;
		else if (Key == TEXT("altPatrol")) Hex = 0x96A6B2;
		else if (Def.bUnlockable) Hex = 0x66533F;

		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<int32> Tris;
		for (int32 I = Def.FirstPoint; I < Def.FirstPoint + Def.NumPoints - 1; ++I)
		{
			const FColoredPoint& A = ThreeBodyPalaceLayout::Point(I);
			const FColoredPoint& B = ThreeBodyPalaceLayout::Point(I + 1);
			const float Dx = B.X - A.X, Dz = B.Z - A.Z;
			const float L = FMath::Sqrt(Dx * Dx + Dz * Dz);
			if (L < 0.01f) continue;
			const int32 N = FMath::Max(1, FMath::CeilToInt(L / 6.0f));
			for (int32 K = 0; K < N; ++K)
			{
				const float T0 = static_cast<float>(K) / static_cast<float>(N);
				const float T1 = static_cast<float>(K + 1) / static_cast<float>(N);
				const float X0 = A.X + Dx * T0, Z0 = A.Z + Dz * T0;
				const float X1 = A.X + Dx * T1, Z1 = A.Z + Dz * T1;
				if (!RibbonOK(X0, Z0) || !RibbonOK(X1, Z1)) continue;
				const float Nx = -Dz / L, Nz = Dx / L;
				const float Px[4] = { X0 - Nx * HalfW, X0 + Nx * HalfW, X1 - Nx * HalfW, X1 + Nx * HalfW };
				const float Pz[4] = { Z0 - Nz * HalfW, Z0 + Nz * HalfW, Z1 - Nz * HalfW, Z1 + Nz * HalfW };
				const int32 Base = Verts.Num();
				for (int32 V = 0; V < 4; ++V)
				{
					const float Gy = ThreeBody::TerrainHeightM(Px[V], Pz[V]) + 0.10f;
					Verts.Add(FVector(Px[V] * 100.0f, Pz[V] * 100.0f, Gy * 100.0f));
					Normals.Add(FVector::UpVector);
				}
				AddTopTri(Tris, Verts, Base + 0, Base + 2, Base + 1);
				AddTopTri(Tris, Verts, Base + 1, Base + 2, Base + 3);
			}
		}
		if (Tris.Num() == 0) continue;
		UProceduralMeshComponent* PMC = NewProcMesh(Verts, Tris, Normals, Hex, false, false);
		if (Key == TEXT("unlockTransport"))
		{
			TransportRouteMesh = PMC;
			PMC->SetVisibility(false);
		}
	}
}

// ============================================================================
// 5. 金字塔、八角台基与王宫洞门
// ============================================================================

void AThreeBodyWorldDirector::BuildPyramidAndGate()
{
	using namespace ThreeBodyWorldData;
	const float PyrCx = PyramidCenterX * 100.0f;
	const float PyrCz = PyramidCenterZ * 100.0f;

	// 5.1 精确复算的 8 层收分 + 外挑檐口网格
	TArray<FVector> Verts;
	Verts.Reserve(NumPyramidVertices);
	for (int32 I = 0; I < NumPyramidVertices; ++I)
	{
		const FPyramidVertex& V = PyramidVertices[I];
		Verts.Add(FVector((PyramidCenterX + V.X) * 100.0f, (PyramidCenterZ + V.Z) * 100.0f, V.Y * 100.0f));
	}
	TArray<int32> Tris;
	Tris.Reserve(NumPyramidIndices);
	for (int32 I = 0; I < NumPyramidIndices; ++I) Tris.Add(PyramidIndices[I]);
	// 坐标轴重排后按 UE 正面绕序校正：外观面从外侧可见（cross 指向实体内侧），光照法线仍朝外。
	FVector BoundsMin = Verts.Num() > 0 ? Verts[0] : FVector::ZeroVector;
	FVector BoundsMax = BoundsMin;
	for (const FVector& V : Verts)
	{
		BoundsMin.X = FMath::Min(BoundsMin.X, V.X); BoundsMin.Y = FMath::Min(BoundsMin.Y, V.Y); BoundsMin.Z = FMath::Min(BoundsMin.Z, V.Z);
		BoundsMax.X = FMath::Max(BoundsMax.X, V.X); BoundsMax.Y = FMath::Max(BoundsMax.Y, V.Y); BoundsMax.Z = FMath::Max(BoundsMax.Z, V.Z);
	}
	const FVector PyraCenter = (BoundsMin + BoundsMax) * 0.5f;
	for (int32 T = 0; T + 2 < Tris.Num(); T += 3)
	{
		const FVector& A = Verts[Tris[T]];
		const FVector& B = Verts[Tris[T + 1]];
		const FVector& C = Verts[Tris[T + 2]];
		const FVector N = FVector::CrossProduct(B - A, C - A);
		const FVector Center = (A + B + C) / 3.0f;
		const FVector Out = Center - PyraCenter;
		if (FVector::DotProduct(N, Out) > 0.0f)
		{
			Swap(Tris[T + 1], Tris[T + 2]);
		}
	}
	TArray<FVector> Normals;
	Normals.Init(FVector::ZeroVector, Verts.Num());
	for (int32 T = 0; T + 2 < Tris.Num(); T += 3)
	{
		const int32 IA = Tris[T], IB = Tris[T + 1], IC = Tris[T + 2];
		const FVector N = FVector::CrossProduct(Verts[IB] - Verts[IA], Verts[IC] - Verts[IA]);
		const FVector OutN = -N;
		Normals[IA] += OutN; Normals[IB] += OutN; Normals[IC] += OutN;
	}
	for (FVector& N : Normals)
	{
		N = N.IsNearlyZero() ? FVector::UpVector : N.GetSafeNormal();
	}
	NewProcMesh(Verts, Tris, Normals, ColPyramid, true, true);

	// 5.2 八角台基（半径 79/86 m，顶部与地形几乎齐平）
	AddCylinderM(SceneRoot, FVector(PyramidCenterX, PyramidCenterZ, PyramidGround - 1.42f), 83.0f, 2.8f, 0x807A70, true, FRotator::ZeroRotator, false);

	// 5.3 王宫洞门（局部：外法线 Out、横向 Lateral、竖向 Up；单位米）
	const float Px = PortalX, Pz = PortalZ;
	const float OutX = PortalNormalX, OutZ = PortalNormalZ;
	const float LatX = OutZ, LatZ = -OutX;
	const float PortalYawDeg = FMath::RadiansToDegrees(FMath::Atan2(LatZ, LatX));
	const float PortalBaseY = PyramidGround + 0.2f - 0.05f; // 与 js/chaoge-world.js 的 pyr.base - .05 一致
	auto PortalCenter = [&](float Lateral, float Up, float Depth) -> FVector
	{
		return FVector(Px + OutX * Depth + LatX * Lateral, Pz + OutZ * Depth + LatZ * Lateral, PortalBaseY + Up);
	};
	auto PortalBlock = [&](float W, float H, float D, float Lx, float Uy, float Dz, uint32 Hex, bool bCollision) -> UStaticMeshComponent*
	{
		// 局部 X=横向宽，Y=向外进深，Z=向上高
		return AddBoxM(SceneRoot, PortalCenter(Lx, Uy, Dz), FVector(W, D, H), Hex, bCollision, FRotator(0.0f, PortalYawDeg, 0.0f), true);
	};
	for (int32 S = -1; S <= 1; S += 2)
	{
		PortalBlock(1.95f, 5.1f, 2.9f, S * 2.5f, 2.55f, 0.55f, 0x2B2E39, true);
		for (int32 K = 0; K < 3; ++K)
		{
			PortalBlock(0.28f, 0.36f, 0.10f, S * 2.5f, 1.15f + K * 1.28f, 2.02f, ColBrass, false);
		}
		PortalBlock(0.95f, 0.22f, 0.12f, S * 2.5f, 4.86f, 2.03f, ColBrass, false);
	}
	PortalBlock(7.9f, 1.5f, 3.3f, 0.0f, 5.46f, 0.55f, 0x2B2E39, true);
	PortalBlock(9.3f, 0.68f, 4.0f, 0.0f, 6.5f, 0.78f, 0x2B2E39, true);
	PortalBlock(5.8f, 0.34f, 0.10f, 0.0f, 5.46f, 2.23f, ColBrass, false);
	// 半落石闸：留出 1.68 m 净高，站立胶囊（1.76 m）无法通过，必须按 C 俯身（1.10 m）
	PortalBlock(3.30f, 2.95f, 0.46f, 0.0f, 3.155f, 0.36f, ColBasaltDark, true);
	PortalBlock(3.05f, 0.22f, 0.56f, 0.0f, 1.78f, 0.36f, 0x232631, false);
	// 门内暖光（两层发光面）
	const FRotator PortalGlowRot(0.0f, PortalYawDeg, 0.0f);
	AddBoxM(SceneRoot, PortalCenter(0.0f, 1.08f, 1.20f), FVector(2.70f, 0.08f, 1.95f), 0xFF8A34, false, PortalGlowRot, false);
	AddBoxM(SceneRoot, PortalCenter(0.0f, 0.97f, 1.25f), FVector(1.65f, 0.08f, 1.45f), 0xFFC271, false, PortalGlowRot, false);
	// 门前石阶与门前平台
	for (int32 K = 0; K < 3; ++K)
	{
		PortalBlock(8.8f + K * 0.7f, 0.34f, 1.2f, 0.0f, -0.02f + K * 0.1f, 2.65f + K * 0.8f, ColMasonry, true);
	}
	PortalBlock(9.8f, 1.5f, 4.4f, 0.0f, -0.62f, 2.9f, ColMasonry, true);
}

// ============================================================================
// 6. 地标 A–H、植被、碎石、旗帜、星碑、干仓等
// ============================================================================

namespace ValleyArt
{
	// Authored in metres, imported in centimetres. Keep original interaction roots.
	static UStaticMeshComponent* Add(AThreeBodyWorldDirector* Owner,USceneComponent* Parent,const TCHAR* Asset,
		FVector PosM, FRotator Rot=FRotator::ZeroRotator, FVector Scale=FVector::OneVector, bool Solid=false)
	{
		const FString Path=ThreeBodyScene::AssetPath(Asset);
		auto* Mesh=LoadObject<UStaticMesh>(nullptr,*Path);
		if (!Mesh) return nullptr;
		auto* C=NewObject<UStaticMeshComponent>(Owner);
		C->SetupAttachment(Parent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Mesh);
		C->SetRelativeTransform(FTransform(Rot,PosM*100.,Scale));
		C->SetCollisionObjectType(ECC_WorldStatic);
		C->SetCollisionResponseToAllChannels(ECR_Block);
		C->SetCollisionEnabled(Solid?ECollisionEnabled::QueryOnly:ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
		C->SetCullDistance(Solid?35000.f:18000.f);
		C->RegisterComponent();
		return C;
	}
}

void AThreeBodyWorldDirector::BuildLandmarksAndProps()
{
	using namespace ThreeBodyWorldData;

	// ---- 6.2 B 枯树火场：扫描枯枝簇（资产缺失时回退原程序化弯曲枯枝堆）----
	if (!ThreeBodyOpeningArt::BuildDryBranchCluster(this))
	{
		ThreeBodyDirectorPrivate::FBuilder BranchMesh;
		ThreeBodyDirectorPrivate::BuildDryBranchCluster(BranchMesh, -491.0f, 82.0f, 2.35f, 1.0f, 0x0B2F1E);
		auto GetBranchMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };
		auto RegisterBranchMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };
		ThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, BranchMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetBranchMat, RegisterBranchMesh);
	}

	// C: 缩影岩取景。主岩檐继续覆盖旧/新两处阴影站位；西北挡风主石后移并压低，
	// 不再把大片三角影投到岩檐正面；两侧支石抬高压实檐下接触，中央保持可通行的阴影凹口。
	{
		const double Ground = ThreeBodyRouteArt::Ground(-297,149);
		auto Shelter = [&](int Kind, FVector Centre, FVector Size, double Yaw, double Pitch,
			bool bCastShadow = true, bool bShadowProxy = false)
		{
			auto* Mesh = ThreeBodyRouteArt::Asset(Kind);
			if (!Mesh) return;
			const auto B = Mesh->GetBounds();
			const FVector Scale = Size*50./B.BoxExtent;
			const FQuat Q = FRotator(Pitch,Yaw,0).Quaternion();
			Centre.Z += Ground;
			UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("M_ChaogeStrata")));
			auto* Stone = NewObject<UStaticMeshComponent>(this);
			Stone->SetupAttachment(SceneRoot);
			Stone->SetMobility(EComponentMobility::Movable);
			Stone->SetStaticMesh(Mesh);
			Stone->SetRelativeTransform(FTransform(Q,Centre*100.-Q.RotateVector(Scale*B.Origin),Scale));
			if (Mat) Stone->SetMaterial(0,Mat);
			Stone->ComponentTags.Add(TEXT("ShadeShelter"));
			Stone->SetCollisionObjectType(ECC_WorldStatic);
			Stone->SetCollisionResponseToAllChannels(ECR_Block);
			Stone->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
			Stone->SetGenerateOverlapEvents(false);
			Stone->SetCanEverAffectNavigation(false);
			Stone->SetCastShadow(bCastShadow);
			Stone->RegisterComponent();
			if (bShadowProxy)
			{
				// 扫描岩板内部存在重叠壳层；可见面关闭投影后，用向下游偏移的隐藏副本投影，
				// 避免壳层在掠射光下把三角暗斑打回岩面，同时保留岩檐落地阴影轮廓。
				const FVector ProxyOffset = FVector(0.77f, 0.51f, -0.47f).GetSafeNormal() * 0.42f;
				auto* Proxy = NewObject<UStaticMeshComponent>(this);
				Proxy->SetupAttachment(SceneRoot);
				Proxy->SetMobility(EComponentMobility::Movable);
				Proxy->SetStaticMesh(Mesh);
				Proxy->SetRelativeTransform(FTransform(Q,(Centre+ProxyOffset)*100.-Q.RotateVector(Scale*B.Origin),Scale));
				if (Mat) Proxy->SetMaterial(0,Mat);
				Proxy->ComponentTags.Add(TEXT("ShadeShelterShadow"));
				Proxy->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				Proxy->SetGenerateOverlapEvents(false);
				Proxy->SetCanEverAffectNavigation(false);
				Proxy->RegisterComponent();
				Proxy->SetCastShadow(true);
				Proxy->SetCastHiddenShadow(true);
				Proxy->SetVisibility(false);
			}
		};
		using namespace ThreeBodyRouteArt;
		// 西北挡风主石只提供后层轮廓与碰撞遮挡，不参与投影，避免把低模三角影投到岩檐正面。
		Shelter(Buttress,{-300.8,145.2,2.1},{16.6,10.2,8.6},-9,-6,false,false);
		// 主岩檐：可见面不投影，隐藏下游副本负责落地阴影，岩面保持干净。
		Shelter(Crag,{-295.9,155.65,4.95},{13.4,9.2,3.6},-8,4.5,false,true);
		Shelter(Buttress,{-302.5,152.8,2.0},{7.6,6.4,7.4},10,-7);
		Shelter(Crag,{-292.9,152.2,1.35},{6.6,5.9,5.8},-15,6);
	}

	// ---- 6.4 D 石窗营地：半圆巨石拱、皮帐、木箱 ----
	{
		const float Theta = -0.58f;
		const float Gy = ThreeBody::TerrainHeightM(-41.0f, 7.0f);
		const float CosT = FMath::Cos(Theta), SinT = FMath::Sin(Theta);
		auto ArchPoint = [&](float Lx, float Ly, float Lz) -> FVector
		{
			return FVector(-41.0f + CosT * Lx + SinT * Lz, 7.0f - SinT * Lx + CosT * Lz, Gy + Ly);
		};
		const float ArchYawDeg = -FMath::RadiansToDegrees(Theta);
		for (int32 K = -5; K <= 5; ++K)
		{
			const float A = static_cast<float>(K) / 5.0f * 1.34f;
			const float R = 3.45f + (FMath::Abs(K) % 2) * 0.14f;
			const float Lx = FMath::Sin(A) * R;
			const float Ly = FMath::Cos(A) * R * 1.08f + 0.5f;
			const float Lz = ((K * 37) % 7) * 0.07f;
			const FVector P = ArchPoint(Lx, Ly, Lz);
			const float Wobble = 1.0f + 0.04f * FMath::Sin(K * 1.7f);
			ThreeBodyRouteArt::Dress(AddSphereM(SceneRoot, P, FVector(3.15f * Wobble, 2.75f * Wobble, 2.95f / Wobble), FRotator(0.0f, ArchYawDeg + K * 9.0f, 0.0f), (K % 2 ? 0x6D6F6C : 0x777873), true, true), ThreeBodyRouteArt::Asset(ThreeBodyRouteArt::Crag));
		}
		for (int32 S = -1; S <= 1; S += 2)
		{
			ThreeBodyRouteArt::Dress(AddSphereM(SceneRoot, ArchPoint(S * 4.15f, 0.7f, 0.1f), FVector(3.7f, 3.1f, 3.2f), FRotator(0.0f, ArchYawDeg + S * 14.0f, 0.0f), 0x737572, true, true), ThreeBodyRouteArt::Asset(ThreeBodyRouteArt::Crag));
			ThreeBodyRouteArt::Dress(AddSphereM(SceneRoot, ArchPoint(S * 4.65f, 1.9f, 0.5f), FVector(2.5f, 2.3f, 2.4f), FRotator(0.0f, ArchYawDeg - S * 20.0f, 0.0f), 0x6B6D6A, true, true), ThreeBodyRouteArt::Asset(ThreeBodyRouteArt::Crag));
			ValleyArt::Add(this,SceneRoot,TEXT("SM_SolarDial"),ArchPoint(S*2.62f,1.85f,-1.15f),
				FRotator(90,ArchYawDeg+90,0),FVector(.42));
		}

		// Hide shelter: collision follows sloping panels and leaves the entrance open.
		ValleyArt::Add(this,SceneRoot,TEXT("SM_CampHide"),{-69.,12.,ThreeBodyRouteArt::Ground(-69,12)-.065},
			FRotator(0,144.48,0),FVector::OneVector,true);

		// 皮帐入口：门槛贴地毡垫 + 四角檐脊拉绳地桩。帐篷本体已带侧翼系绳与内侧铺盖，
		// 这里补足迎风/背风四角锚固和门槛到地面的接触，不遮挡入口通道。
		{
			const FVector TentCentre(-69.0, 12.0, ThreeBodyRouteArt::Ground(-69.0, 12.0) - 0.065);
			const FQuat TentQ = FRotator(0.0, 144.48, 0.0).Quaternion();
			auto TentWorld = [&](float Lx, float Ly, float Lz) -> FVector
			{
				return TentCentre + TentQ.RotateVector(FVector(Lx, Ly, Lz));
			};
			auto AddGuyLine = [&](float RoofX, float StakeX, float StakeY)
			{
				const FVector Top = TentWorld(RoofX, 0.0f, 2.34f);
				const FVector Foot = TentWorld(StakeX, StakeY, 0.0f);
				const float FootG = ThreeBodyRouteArt::Ground(Foot.X, Foot.Y);
				const FVector Anchor(Foot.X, Foot.Y, FootG + 0.16f);
				const FVector2D OutDir = FVector2D(StakeX, StakeY).GetSafeNormal();
				const FVector StakeTop = Anchor + TentQ.RotateVector(FVector(OutDir.X * 0.10f, OutDir.Y * 0.10f, 0.30f));
				const FVector StakeBase(Foot.X, Foot.Y, FootG - 0.12f);
				AddRodM(SceneRoot, Top, Anchor, 0.0125f, 0x5A4834u, false, true);
				AddRodM(SceneRoot, StakeBase, StakeTop, 0.032f, 0x3A2C22u, false, true);
			};
			AddGuyLine(2.08f, 3.12f, 2.35f);
			AddGuyLine(2.08f, 3.12f, -2.35f);
			AddGuyLine(-2.08f, -3.10f, 2.28f);
			AddGuyLine(-2.08f, -3.10f, -2.28f);

			// 门槛毡垫：逐点贴合渲染地表，边缘收薄避免悬空；无碰撞、不参与导航。
			const int32 MatRows = 6, MatCols = 7;
			TArray<FVector> MatVerts, MatNormals;
			TArray<int32> MatTris;
			TArray<FVector2D> MatUVs;
			TArray<FLinearColor> MatCols4;
			TArray<FProcMeshTangent> MatTangents;
			for (int32 R = 0; R < MatRows; ++R)
			{
				const float T = static_cast<float>(R) / static_cast<float>(MatRows - 1);
				const float HalfW = 0.66f + 0.10f * FMath::Sin(T * PI) + 0.018f * FMath::Sin(T * 9.0f + 0.6f);
				for (int32 C = 0; C < MatCols; ++C)
				{
					const float U = static_cast<float>(C) / static_cast<float>(MatCols - 1);
					const bool bEdge = (R == 0 || R == MatRows - 1 || C == 0 || C == MatCols - 1);
					const float Corner = FMath::Min(FMath::Min(T, 1.0f - T) * 5.0f, FMath::Min(U, 1.0f - U) * 5.0f);
					const float EdgeScale = 0.78f + 0.22f * FMath::Clamp(Corner, 0.0f, 1.0f);
					const float Lx = 2.44f + 1.24f * T + 0.018f * FMath::Sin(U * 6.283f + T * 3.4f);
					const float Ly = (U * 2.0f - 1.0f) * HalfW * EdgeScale;
					const FVector W = TentWorld(Lx, Ly, 0.0f);
					const float G = ThreeBodyRouteArt::Ground(W.X, W.Y);
					MatVerts.Add(FVector(W.X * 100.0f, W.Y * 100.0f, (G + (bEdge ? 0.010f : 0.034f)) * 100.0f));
					MatNormals.Add(ThreeBodyLand::VisualNormal(W.X, W.Y));
					MatUVs.Add(FVector2D(Lx * 0.9f, Ly * 0.9f));
					MatCols4.Add(FLinearColor::White);
					MatTangents.Add(FProcMeshTangent(1.0f, 0.0f, 0.0f));
				}
			}
			for (int32 R = 0; R < MatRows - 1; ++R)
			{
				for (int32 C = 0; C < MatCols - 1; ++C)
				{
					const int32 A = R * MatCols + C, B = A + 1, D = A + MatCols, E = D + 1;
					MatTris.Add(A); MatTris.Add(B); MatTris.Add(E);
					MatTris.Add(A); MatTris.Add(E); MatTris.Add(D);
				}
			}
			if (UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ValleyDarkHide.M_ValleyDarkHide")))
			{
				auto* MatPMC = NewObject<UProceduralMeshComponent>(this);
				if (MatPMC)
				{
					MatPMC->SetMobility(EComponentMobility::Movable);
					MatPMC->SetupAttachment(SceneRoot);
					MatPMC->RegisterComponent();
					MatPMC->bUseAsyncCooking = false;
					MatPMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					MatPMC->SetGenerateOverlapEvents(false);
					MatPMC->SetCastShadow(true);
					MatPMC->SetReceivesDecals(false);
					MatPMC->CreateMeshSection_LinearColor(0, MatVerts, MatTris, MatNormals, MatUVs, MatCols4, MatTangents, false, false);
					MatPMC->SetMaterial(0, Mat);
					MeshRoots.Add(MatPMC);
				}
			}
		}

		// 木箱
		auto Crate = [&](float X, float Z, float Size, float YawRad)
		{
			const float G = ThreeBody::TerrainHeightM(X, Z);
			const float YawDeg = FMath::RadiansToDegrees(YawRad);
			auto* Volume=AddBoxM(SceneRoot, FVector(X, Z, G + Size * 0.5f), FVector(Size, Size, Size), ColWoodDark, true, FRotator(0.0f, YawDeg, 0.0f));
			if(auto* Shell=ThreeBodyRouteArt::Asset(ThreeBodyRouteArt::Box))
			{
				ThreeBodyRouteArt::Dress(Volume,Shell);
				return;
			}
			AddBoxM(SceneRoot, FVector(X, Z, G + Size - 0.035f), FVector(Size * 1.04f, Size * 1.04f, 0.08f), ColWoodRed, false, FRotator(0.0f, YawDeg, 0.0f));
			for (int32 Sd = -1; Sd <= 1; Sd += 2)
			{
				AddBoxM(SceneRoot, FVector(X, Z, G + Size * 0.5f), FVector(0.07f, Size * 1.03f, Size * 1.02f), ColBrassDark, false, FRotator(0.0f, YawDeg + 90.0f, 0.0f));
				(void)Sd;
			}
		};
		Crate(-62.0f, 22.0f, 0.95f, 0.4f);
		Crate(-60.6f, 24.1f, 0.72f, -0.2f);
		// 营火旁的皮卷捆
		CreateBundleRoot(FVector(-64.4f, 20.4f, ThreeBody::TerrainHeightM(-64.4f, 20.4f)), 0.5f, 0.90f, true, 0.20f);
	}

	// ---- 6.5 E 双星台地：圆形石台、铜环、两座星碑与发光星盘 ----
	{
		const float GyE = ThreeBody::TerrainHeightM(224.0f, -110.0f);
		auto* Deck=AddCylinderM(SceneRoot, FVector(224.f,-110.f,GyE-1.93f),11.f,4.9f,ColMasonry,true);
		if(ThreeBodyHall::Place(this,SceneRoot,*ThreeBodyScene::AssetPath(TEXT("SM_ChaogeTerrace")),FVector(224.,-110.,GyE+.52)*100.,0.f))
		{
			if(Deck){Deck->SetVisibility(false);Deck->SetCastShadow(false);}
		}
		else
		{
		AddRingM(SceneRoot, FVector(224.0f, -110.0f, GyE + 0.56f), 8.0f, 0.20f, 0.07f, ColBrass, 32);
		AddRingM(SceneRoot, FVector(224.0f, -110.0f, GyE + 0.55f), 3.3f, 0.16f, 0.06f, ColBrass, 24);
		}

		for (int32 I = 0; I < NumStarSites; ++I)
		{
			const FStarSiteDef& S = StarSites[I];
			ThreeBodyRouteArt::Dress(AddSphereM(SceneRoot, FVector(S.SteleX, S.SteleZ, S.SteleGround + 2.5f), FVector(3.70f, 2.60f, 6.20f), FRotator(FMath::RadiansToDegrees(S.Rot), 24.0f, 0.0f), 0x70727A, true, true), ThreeBodyRouteArt::Asset(ThreeBodyRouteArt::Buttress));
			const float Dx = 224.0f - S.SteleX, Dz = -110.0f - S.SteleZ;
			const float DL = FMath::Sqrt(Dx * Dx + Dz * Dz);
			const float Nx = DL > 0.001f ? Dx / DL : 1.0f;
			const float Nz = DL > 0.001f ? Dz / DL : 0.0f;
			const float YawDisc = FMath::RadiansToDegrees(FMath::Atan2(Nz, Nx));
			const FVector DiskPos(S.DiskX, S.DiskZ, S.DiskY);
			ValleyArt::Add(this,SceneRoot,TEXT("SM_SolarDial"),DiskPos,FRotator(-90,YawDisc,0),FVector(1.25));
		}
		ValleyArt::Add(this,SceneRoot,TEXT("SM_ObservatoryTable"),
			FVector(StarSites[0].SlabX,StarSites[0].SlabZ,StarSites[0].SlabGround+.31),FRotator(0,-17.2,0),FVector(4,1.9,.56));
		ValleyArt::Add(this,SceneRoot,TEXT("SM_SolarDial"),FVector(StarSites[0].SlabX,StarSites[0].SlabZ,StarSites[0].SlabGround+.65));
	}

	// ---- 6.6 H 干仓湖岸 ----
	{
		const float Hx = 533.0f, Hz = -272.0f;
		const float Gy = ThreeBody::TerrainHeightM(Hx, Hz);
		const float Sx = 1.22f, Sy = 1.26f, Sz = 1.22f;
		auto HallBlock = [&](float X, float Y, float Z, float A, float B, float D, uint32 Hex, bool bCollision) -> UStaticMeshComponent*
		{
			auto* Block = AddBoxM(SceneRoot, FVector(Hx + X * Sx, Hz + Z * Sz, Gy + Y * Sy), FVector(A * Sx, D * Sz, B * Sy), Hex, bCollision, FRotator::ZeroRotator, true);
			if (Block)
			{
				const TCHAR* Path=Hex==ColBrass ? *ThreeBodyScene::AssetPath(TEXT("M_Palace_Bronze")) : *ThreeBodyScene::AssetPath(TEXT("M_Palace_Aged"));
				if (auto* Mat=LoadObject<UMaterialInterface>(nullptr,Path)) Block->SetMaterial(0,Mat);
			}
			return Block;
		};
		ValleyArt::Add(this,SceneRoot,TEXT("SM_WornSteps"),{Hx,Hz,Gy-.35*Sy},
			FRotator::ZeroRotator,FVector(13.4*Sx,29.4*Sz,2.1*Sy),true);
		if(!ThreeBodyHall::Place(this,SceneRoot,*ThreeBodyScene::AssetPath(TEXT("SM_ChaogeStore")),FVector(Hx,Hz,Gy)*100.,0.f))
		{
			for (int32 S = -1; S <= 1; S += 2)
			{
				HallBlock(0.0f, 3.3f, S * 12.6f, 11.6f, 6.6f, 1.1f, 0x857D71, true);
				HallBlock(S * 5.3f, 3.3f, 0.0f, 1.1f, 6.6f, 26.0f, 0x8A8276, true);
				HallBlock(-5.3f, 3.3f, S * 9.05f, 1.15f, 6.6f, 7.1f, ColMasonry, true);
				for (int32 Sz2 = -1; Sz2 <= 1; Sz2 += 2)
				{
					HallBlock(S * 5.55f, 3.45f, Sz2 * 12.85f, 1.55f, 6.9f, 1.55f, 0x7C756A, true);
					HallBlock(S * 5.55f, 7.02f, Sz2 * 12.85f, 1.88f, 0.42f, 1.88f, ColBrass, false);
				}
			}
			HallBlock(-5.3f, 6.0f, 0.0f, 1.25f, 1.25f, 11.2f, ColMasonry, true);
			HallBlock(-3.64f, 3.1f, 0.0f, 0.30f, 5.6f, 11.2f, ColBasaltDark, true); // 门内暗面（不开放室内）
			for (int32 S = -1; S <= 1; S += 2)
			{
				HallBlock(-5.28f, 3.3f, S * 5.55f, 0.36f, 6.2f, 0.36f, ColBrass, false);
				HallBlock(-5.3f, 6.0f, S * 4.1f, 1.34f, 0.2f, 0.36f, ColBrass, false);
			}
			HallBlock(-5.32f, 5.35f, 0.0f, 1.30f, 0.30f, 6.8f, ColBrass, false);
			// 叠涩石屋顶 9 层
			for (int32 J = 0; J < 9; ++J)
			{
				const float W = 13.7f - J * 0.88f;
				HallBlock(0.0f, 6.72f + J * 0.42f, 0.0f, W, 0.42f, 29.9f - J * 0.82f, (J % 3 == 1) ? ColBrass : 0x827A6E, false);
			}
			AddCylinderM(SceneRoot, FVector(Hx, Hz, Gy + 10.95f * Sy), 0.17f * Sx, 23.2f * Sz, ColBrass, false, FRotator(90.0f, 0.0f, 0.0f), true);
		}
		else
		{
			for(int32 J=0;J<4;++J)
				ValleyArt::Add(this,SceneRoot,TEXT("SM_WornSteps"),{Hx-(7.12+J*.54)*Sx,Hz,Gy+(.43-J*.18)*Sy},
					FRotator::ZeroRotator,FVector(.57*Sx,4.2*Sz,.22*Sy),true);
		}

		// 广场石台与铜环
		auto* Deck=AddCylinderM(SceneRoot,FVector(512.f,-272.f,13.83f),11.f,4.9f,ColMasonry,true);
		if(ThreeBodyHall::Place(this,SceneRoot,*ThreeBodyScene::AssetPath(TEXT("SM_ChaogeTerrace")),FVector(51200.,-27200.,1628.),0.f))
		{
			if(Deck){Deck->SetVisibility(false);Deck->SetCastShadow(false);}
		}
		else
			AddRingM(SceneRoot, FVector(512.0f, -272.0f, 16.30f), 8.9f, 0.16f, 0.06f, ColBrass, 32);
		// 湖岸宽石阶（6 级入水）
		const float StepBase = ThreeBody::TerrainHeightM(508.0f, -272.0f);
		for (int32 K = 0; K < 6; ++K)
		{
			ValleyArt::Add(this,SceneRoot,TEXT("SM_WornSteps"),{509.-K*2.05,-272.,StepBase-K*.5-.12},
				FRotator(0,(K%2)*180,0),FVector(2.45,10.4,.56),true);
		}
		for (int32 S = -1; S <= 1; S += 2)
		{
			const float Bx = 511.8f, Bz = -272.0f + S * 5.6f;
			const float By = ThreeBody::TerrainHeightM(Bx, Bz);
			ValleyArt::Add(this,SceneRoot,TEXT("SM_CourtBrazier"),FVector(Bx,Bz,By-.06),FRotator::ZeroRotator,FVector(1.13));
		}
	}

	// ---- 6.7 立杆旗帜与巨摆塔身旗帜 ----
	{
		auto AddBanner = [this](const FVector& CenterM, const FVector& SizeM, uint32 Hex, float Phase, const FRotator& BaseRot)
		{
			UStaticMeshComponent* Cloth=ValleyArt::Add(this,SceneRoot,TEXT("SM_HideBanner"),
				CenterM-FVector(0,0,SizeM.Z*.5),BaseRot,FVector(SizeM.X,SizeM.X,SizeM.Z));
			if (Cloth)
			{
				FBannerVisual B;
				B.Cloth = Cloth;
				B.BaseRot = BaseRot;
				B.Phase = Phase;
				BannerVisuals.Add(B);
			}
		};
		for (int32 I = 0; I < NumPoles; ++I)
		{
			const FPoleDef& P = Poles[I];
			ValleyArt::Add(this,SceneRoot,TEXT("SM_BannerMast"),{P.X,P.Z,P.Ground-.05},FRotator::ZeroRotator,FVector(.25,.25,P.H+.05));
			ValleyArt::Add(this,SceneRoot,TEXT("SM_SolarDial"),{P.X,P.Z,P.Ground+P.H},FRotator(-90,0,0),FVector(.45));
			const float AnchorY = P.Ground + P.H - 0.35f;
			AddBanner(FVector(P.X, P.Z, AnchorY - P.Len * 0.5f), FVector(P.Span, 0.06f, P.Len), (I % 2) ? 0xB45C45 : 0xBD7058, I * 0.7f, FRotator(0.0f, (I % 2) ? 8.0f : -7.0f, 0.0f));
		}
		for (int32 I = 0; I < NumPendulums; ++I)
		{
			const FPendulumDef& P = Pendulums[I];
			const float Sign = P.X >= 0.0f ? 1.0f : -1.0f;
			const float Bx = P.X - Sign * P.H * 0.28f;
			const float Bz = P.Z + 1.0f;
			const float AnchorY = P.Ground + P.H - 0.61f;
			AddBanner(FVector(Bx, Bz, AnchorY - 4.38f * 0.5f), FVector(1.34f, 0.06f, 4.38f), 0xBF6A52, 2.1f + I * 0.9f, FRotator(0.0f, 90.0f, 0.0f));
		}
	}

	// ---- 6.8 枯树：扫描枯树替换可见树形；原隐藏主干碰撞体在冻原区随地形贴地 ----
	{
		for (int32 I = 0; I < NumTrees; ++I)
		{
			const FTreeDef& T = Trees[I];
			const float R = T.TrunkRadius;
			// 保留原有主干碰撞体（冻原区同步树根高度，仅隐藏圆柱渲染）
			if (UStaticMeshComponent* TrunkCollision = AddCylinderM(SceneRoot, FVector(T.X, T.Z, (ThreeBodyYanyunArt::PlainDistance(T.X,T.Z)<108. ? ThreeBodyLand::VisualHeightM(T.X,T.Z) : T.Ground) + T.H * 0.38f), R, T.H * 0.76f, ColBark, true))
			{
				TrunkCollision->SetVisibility(false);
				TrunkCollision->SetCastShadow(false);
			}
		}
		if (!ThreeBodyOpeningArt::BuildDeadTrees(this))
		{
			ThreeBodyDirectorPrivate::FBuilder TreeMesh;
			for (int32 I = 0; I < NumTrees; ++I)
			{
				const FTreeDef& T = Trees[I];
				const float R = T.TrunkRadius;
				ThreeBodyDirectorPrivate::BuildDeadTree(TreeMesh, I, FVector(T.X, T.Z, (ThreeBodyYanyunArt::PlainDistance(T.X,T.Z)<108. ? ThreeBodyLand::VisualHeightM(T.X,T.Z) : T.Ground)), T.H, R, T.X * 0.013f + T.Z * 0.017f);
			}
			auto GetTreeMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };
			auto RegisterTreeMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };
			ThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, TreeMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetTreeMat, RegisterTreeMesh);
		}
	}

	ThreeBodyRouteArt::Populate(this,SceneRoot);
	ThreeBodyYanyunArt::Build(this,SceneRoot);
}

// ============================================================================
// 7. 13 座同步巨摆与 7 组拉绳队
// ============================================================================

// Validate an entire placement row before creating or moving any components.
static bool ReadDirectorRow(TSharedRef<FJsonObject> Request, TArrayView<float> Row)
{
	FString Reply;
	TArray<FString> Fields;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("director"), Request, Reply)
		|| Reply.ParseIntoArray(Fields, TEXT("|"), false) != Row.Num()) return false;
	for (int32 I=0; I<Row.Num(); ++I)
		if (!LexTryParseString(Row[I], *Fields[I]) || !FMath::IsFinite(Row[I])) return false;
	return true;
}

void AThreeBodyWorldDirector::BuildPendulums()
{
	using namespace ThreeBodyWorldData;
	ThreeBodyPendulumArt::Build(this);
	const bool bUsePendulumArt = ThreeBodyPendulumArt::CanUseArt(this);
	PendulumVisuals.Reserve(NumPendulums);
	for (int32 I = 0; I < NumPendulums; ++I)
	{
		const FPendulumDef& P = Pendulums[I];
		const float Gy = P.Ground;
		const float H = P.H;
		const float PillarW = P.PillarWidth;
		if (bUsePendulumArt)
		{
			for (int32 S = -1; S <= 1; S += 2)
			{
				// 保留原有石塔碰撞盒（位置/尺寸不变，隐藏内置盒体渲染，由真实石塔网格表现）
				const float Px = P.X + S * H * 0.28f;
				if (UStaticMeshComponent* TowerCollision = AddBoxM(SceneRoot, FVector(Px, P.Z, Gy + H * 0.5f - 0.35f), FVector(PillarW, PillarW, H + 0.9f), ColTowerStone, true))
				{
					TowerCollision->SetVisibility(false);
					TowerCollision->SetCastShadow(false);
				}
			}
		}
		else
		{
			for (int32 S = -1; S <= 1; S += 2)
			{
				const float Px = P.X + S * H * 0.28f;
				AddBoxM(SceneRoot, FVector(Px, P.Z, Gy + H * 0.5f - 0.35f), FVector(PillarW, PillarW, H + 0.9f), ColTowerStone, true);
				for (int32 B = 0; B < 4; ++B)
				{
					const float Frac = (B == 0) ? 0.07f : (B == 1) ? 0.17f : (B == 2) ? 0.86f : 0.96f;
					AddBoxM(SceneRoot, FVector(Px, P.Z, Gy + Frac * H), FVector(PillarW * 1.18f, PillarW * 1.18f, 0.22f), ColBrass, false);
				}
			}
			// 顶帽横梁
			AddBoxM(SceneRoot, FVector(P.X, P.Z, Gy + H), FVector(H * 0.72f, H * 0.094f, H * 0.08f), ColTowerStone, false);
		}

		USceneComponent* SwingRoot = NewSceneChild(SceneRoot, FVector(P.X, P.Z, Gy + H));
		UStaticMeshComponent* BobMesh = bUsePendulumArt ? ThreeBodyPendulumArt::BuildPendulumDecor(this, I, P, SceneRoot, SwingRoot) : nullptr;
		if (!BobMesh)
		{
			const float BobDiamX = P.BobRadius * 2.0f;
			const float BobDiamY = P.BobRadius * 1.90f;
			const float BobDiamZ = P.BobRadius * 1.88f;
			BobMesh = AddSphereM(SwingRoot, FVector(0.0f, 0.0f, P.BobLocalY), FVector(BobDiamX, BobDiamY, BobDiamZ), FRotator::ZeroRotator, 0x9A8A76, false, true);
			// 四根斜向石球吊索（外观）
			const float TopZ = P.BobLocalY + P.BobRadius * 0.84f;
			for (int32 Sx = -1; Sx <= 1; Sx += 2)
			{
				for (int32 Sy = -1; Sy <= 1; Sy += 2)
				{
					AddRodM(SwingRoot, FVector(Sx * 0.45f, Sy * 0.25f, 0.25f), FVector(Sx * 0.32f, Sy * 0.18f, TopZ), 0.035f, 0x5A4029, false, true);
				}
			}
		}

		FPendulumVisual V;
		V.PivotCm = FVector(P.X * 100.0f, P.Z * 100.0f, (Gy + H) * 100.0f);
		V.BobLocalZcm = P.BobLocalY * 100.0f;
		// Measure local mesh axes rather than the rotation-dependent world AABB.
		V.BobRadiusCm = P.BobRadius * 94.f;
		if (BobMesh && BobMesh->GetStaticMesh())
		{
			const FVector Extent=BobMesh->GetStaticMesh()->GetBounds().BoxExtent * BobMesh->GetComponentScale().GetAbs();
			if (Extent.GetMin()>0.) V.BobRadiusCm=float(Extent.GetMin());
		}
		V.BobRadiusM = V.BobRadiusCm*.01f;
		V.SwingRoot = SwingRoot;
		V.BobMesh = BobMesh;
		V.CurrBobCm = V.PivotCm + FVector(0.0f, 0.0f, V.BobLocalZcm);
		V.PrevBobCm = V.CurrBobCm;
		V.bHasSample = true;
		PendulumVisuals.Add(V);
	}

	// 拉绳队：7 个站位 × 4 名甲士 = 28 人 + 固定滑轮与麻绳
	auto* Suit=LoadObject<USkeletalMesh>(nullptr,*ThreeBodyScene::AssetPath(TEXT("SK_Guard")));
	auto* Face=LoadObject<USkeletalMesh>(nullptr,*ThreeBodyScene::AssetPath(TEXT("SK_Guard_Head")));
	auto* Haul=LoadObject<UAnimSequence>(nullptr,*ThreeBodyScene::AssetPath(TEXT("A_Guard_HaulGrip")));
	auto* Wrap=LoadObject<UStaticMesh>(nullptr,*ThreeBodyScene::AssetPath(TEXT("SM_CrewWrap")));
	auto* Rust=LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("M_ValleyBlood")));
	for (int32 S = 0; S < NumWorkerStations; ++S)
	{
		const FWorkerStation& W = WorkerStations[S];
		auto& Team=HaulGroups[S];
		Team=FHaulGroup();
		Team.Owner=this;
		float Crew[8]{};
		auto CrewRequest=MakeShared<FJsonObject>();
		CrewRequest->SetStringField(TEXT("mode"),TEXT("crew"));
		CrewRequest->SetNumberField(TEXT("station"), S);
		CrewRequest->SetNumberField(TEXT("length"), Haul ? Haul->GetPlayLength() : 0.f);
		const bool bCrewReady=Suit && Face && Haul && ReadDirectorRow(CrewRequest,MakeArrayView(Crew));
		for (int32 J=0; J<4 && bCrewReady; ++J)
		{
			const float Wx=W.X+Crew[0], Wy=W.Z+Crew[1]+J*Crew[2];
			const float H=ThreeBodyRouteArt::Ground(Wx,Wy);
			auto MakePart=[&](USkeletalMesh* Asset,USceneComponent* Parent,const TCHAR* Label)
			{
				auto* Part=NewObject<USkeletalMeshComponent>(this,*FString::Printf(TEXT("Crew_%d_%d_%s"),S,J,Label));
				Part->SetupAttachment(Parent);
				Part->SetMobility(EComponentMobility::Movable);
				Part->SetSkeletalMeshAsset(Asset);
				Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				Part->SetGenerateOverlapEvents(false);
				Part->SetCanEverAffectNavigation(false);
				Part->SetCullDistance(24500.f);
				Part->SetBoundsScale(1.35f);
				Part->bAllowClothActors=false;
				Part->bDisableClothSimulation=true;
				Part->VisibilityBasedAnimTickOption=EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
				Part->SetForcedLOD(2);
				Part->RegisterComponent();
				return Part;
			};
			auto* Body=MakePart(Suit,SceneRoot,TEXT("Body"));
			Body->SetRelativeLocationAndRotation(FVector(Wx,Wy,H)*100.,FRotator(0,180,0));
			Body->SetRelativeScale3D(FVector(.979+.009*((J+S)%3)));
			// The original weapon slot also carries both forearm guards.
			ThreeBodyFootIK::Attach(Body,false);
			// Evaluate once even for an offscreen station. Otherwise the first
			// frame after a camera cut can contain the bind pose.
			Body->VisibilityBasedAnimTickOption=EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
			Body->PlayAnimation(Haul,true);
			Body->SetPosition(Crew[4+J],false);
			Body->SetPlayRate(Crew[3]);
			Team.People[J]=Body;
			auto* Head=MakePart(Face,Body,TEXT("Face"));
			Head->SetLeaderPoseComponent(Body,true,false);
			Head->AddTickPrerequisiteComponent(Body);
			Head->bUseAttachParentBound=true;
			if(Wrap)
			{
				auto* Cap=NewObject<UStaticMeshComponent>(this);
				Cap->SetupAttachment(Body,TEXT("head"));
				Cap->SetStaticMesh(Wrap);
				Cap->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				Cap->SetCanEverAffectNavigation(false);
				Cap->SetCullDistance(24500.f);
				// The wrap was exported in mesh space around the head pivot.
				const auto& Ref=Suit->GetRefSkeleton();
				FQuat Bind=FQuat::Identity;
				for(int B=Ref.FindBoneIndex(TEXT("head"));B>=0;B=Ref.GetParentIndex(B))
					Bind=Ref.GetRefBonePose()[B].GetRotation()*Bind;
				Cap->SetRelativeRotation(Bind.Inverse());
				Cap->SetRelativeScale3D(FVector(.96,.96,.94));
				Cap->SetRelativeLocation(Bind.Inverse().RotateVector(FVector(0,0,-1.1)));
				if(Rust && ((S+J)&1))Cap->SetMaterial(0,Rust);
				Cap->RegisterComponent();
			}
		}
		auto* Bounce=NewObject<UPointLightComponent>(this);
		Bounce->SetMobility(EComponentMobility::Movable);
		Bounce->SetupAttachment(SceneRoot);
		Bounce->SetRelativeLocation(FVector(W.X+2.35,W.Z+1.6,W.Ground+2.75)*100.);
		Bounce->SetCastShadows(false);
		Bounce->SetLightColor(FLinearColor(1.f,.84f,.68f));
		Bounce->SetAttenuationRadius(620.f);
		Bounce->SetIntensity(2600.f);
		Bounce->SetVisibility(false);
		Bounce->RegisterComponent();
		HaulGroups[S].Bounce=Bounce;
		const FVector Pulley(W.X, W.Z, W.Ground + 1.12f);
		const FVector Hand(W.X, W.Z + .58f, ThreeBodyRouteArt::Ground(W.X-.315f,W.Z+1.f)+1.11f);
		const FVector End(W.X, W.Z + 4.6f, ThreeBodyRouteArt::Ground(W.X,W.Z+4.6f)+1.02f);
		Team.Anchor=End*100.;
		if (ThreeBodyPendulumArt::BuildWorkerRig(this, S, W, Pulley, Hand, End))
		{
			for(int I=0;I<5;++I)
			{
				const FString Key=I ? FString::Printf(TEXT("PA_RopeB_%02d"),4*S+I) : FString::Printf(TEXT("PA_RopeA_%02d"),S);
				Team.Rope[I]=FindObjectFast<UStaticMeshComponent>(this,*Key);
				if(I && Team.Rope[I].IsValid())
				{
					auto* Extra=NewObject<UStaticMeshComponent>(this,*FString::Printf(TEXT("CrewGrip_%d_%d"),S,I-1));
					Extra->SetupAttachment(SceneRoot);
					Extra->SetStaticMesh(Team.Rope[I]->GetStaticMesh());
					Extra->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					Extra->SetCanEverAffectNavigation(false);
					Extra->SetCullDistance(24500.f);
					Extra->SetVisibility(false);
					Extra->RegisterComponent();
					Team.BetweenHands[I-1]=Extra;
				}
			}
		}
		else
		{
			AddRodM(SceneRoot, Pulley, Hand, 0.034f, 0x6B4D32, false, false);
			AddRodM(SceneRoot, Hand, End, 0.034f, 0x6B4D32, false, false);
			AddBoxM(SceneRoot, Pulley, FVector(0.32f, 0.32f, 0.32f), ColBrassDark, false);
		}
	}
}

// ============================================================================
// 8. 火源（22 处，实际数据：B 2 / D 4 / E 2 / F 6 / G 3 / H 5；B 营火初始未点燃）
// ============================================================================

void AThreeBodyWorldDirector::BuildFires()
{
	using namespace ThreeBodyWorldData;
	ThreeBodyDirectorPrivate::PrepareFireExtras(this, NumFires);
	TArray<int32> CampfireIndices;
	auto GetFireMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };
	auto RegisterFireMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };
	UMaterialInterface* FlameMat = LoadObject<UMaterialInterface>(nullptr, *ThreeBodyScene::AssetPath(TEXT("M_ChaogeFlame")));
	UMaterialInterface* SmokeMat = LoadObject<UMaterialInterface>(nullptr, *ThreeBodyScene::AssetPath(TEXT("M_ChaogeSmoke")));
	if (!FlameMat)
	{
		UE_LOG(LogThreeBody, Warning, TEXT("[火焰] 未找到自制火焰材质 M_ChaogeFlame，降级为内置锥体表现。"));
	}
	FireVisuals.Reserve(NumFires);
	for (int32 I = 0; I < NumFires; ++I)
	{
		const FFireDef& F = Fires[I];
		// B torch stands on the west shoulder. Flame, stand and warmth use the same anchor.
		const FVector Hearth = (I == 1 && F.StyleId == 1)
			? FVector(-48900.,8200.,0.) : FVector(F.X*100.,F.Z*100.,0);
		const float Floor=ThreeBodyLand::RenderedGroundCm(Hearth);
		const float BaseY = Floor*.01f + F.High - (F.StyleId==1 ? 0.f : .047f);
		FFireVisual V;
		V.DataIndex = I;
		V.bLit = F.bInitiallyLit;
		V.StyleId = F.StyleId;
		V.SizeM = (F.StyleId == 0) ? 1.62f : (F.StyleId == 1) ? 0.89f : 1.06f;
		V.Phase = I * 17.223f + 3.4f;
		V.Root = NewSceneChild(SceneRoot, FVector(Hearth.X*.01, Hearth.Y*.01, BaseY));
		if (V.Root && F.StyleId!=1)
		{
			auto Height=[&](double X,double Y){return ThreeBodyLand::RenderedGroundCm(Hearth+FVector(X,Y,0));};
			const FVector N(Height(-58,0)-Height(58,0),Height(0,-58)-Height(0,58),116.);
			V.Root->SetRelativeRotation(FQuat::FindBetweenNormals(FVector::UpVector,N.GetSafeNormal()));
		}
		UProceduralMeshComponent* EmberComp = nullptr;

		if (F.StyleId == 1)
		{
			auto* Torch=LoadObject<UStaticMesh>(nullptr,*ThreeBodyScene::AssetPath(TEXT("SM_xiwoahf_tier_2")));
			if(Torch)
			{
				auto* Stand=ThreeBodyPalaceArt::MakeComp(this,V.Root,Torch,FVector(0,0,-F.High*100.),0.f,false);
				if(Stand) Stand->SetRelativeScale3D(FVector(F.High/2.25f));
			}
		}
		else if(F.StyleId==2)
		{
			ValleyArt::Add(this,V.Root,TEXT("SM_CourtBrazier"),{0,0,-F.High},FRotator::ZeroRotator,FVector(.88,.88,F.High/1.32f));
		}
		else
		{
			// 营火：不规则碎岩环 + 焦木与细枝 + 贴地灰烬盘 + 可亮余烬（全程序网格、无碰撞）
			ThreeBodyDirectorPrivate::FBuilder RingMesh, EmberMesh;
			ThreeBodyDirectorPrivate::BuildCampfireGeometry(I, RingMesh, EmberMesh);
			if (V.Root)
			{
				ThreeBodyDirectorPrivate::CommitBuilder(this, V.Root, RingMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetFireMat, RegisterFireMesh);
				EmberComp = ThreeBodyDirectorPrivate::CommitBuilder(this, V.Root, EmberMesh, FVector(0.0f, 0.0f, 0.10f), FVector(0.0f, 0.0f, 10.0f), FRotator::ZeroRotator, false, GetFireMat, RegisterFireMesh);
				ThreeBodyDirectorPrivate::RegisterFireEmber(this, I, EmberComp, FVector(0.0f, 0.0f, 10.0f));
				if (EmberComp) EmberComp->SetVisibility(F.bInitiallyLit, true);
			}
			CampfireIndices.Add(I);
		}

		UPointLightComponent* PL = NewObject<UPointLightComponent>(this);
		PL->SetMobility(EComponentMobility::Movable);
		PL->SetupAttachment(V.Root);
		PL->RegisterComponent();
		PL->SetRelativeLocation(FVector(0.0f, 0.0f, V.SizeM * 45.0f));
		PL->SetAttenuationRadius(F.StyleId == 0 ? 1800.0f : 1500.0f);
		PL->SetLightColor(FLinearColor(1.0f, 0.36f, 0.10f));
		PL->SetIntensity(0.0f);
		PL->SetCastShadows(false);
		LightRoots.Add(PL);
		V.Light = PL;
		V.BaseIntensity = (F.StyleId == 0) ? 680.0f * V.SizeM : 300.0f * V.SizeM;
		ThreeBodyDirectorPrivate::RegisterFireExtra(this, I, V.Root, V.Phase, V.SizeM, F.bInitiallyLit);

		if (FlameMat)
		{
			// 自制动态火焰：多股外焰 + 亮芯 + 半透边缘 + 上行烟丝，程序网格逐帧随风弯曲
			ThreeBodyDirectorPrivate::FDirectorExtras& FireEx = ThreeBodyDirectorPrivate::GetExtras(this);
			ThreeBodyDirectorPrivate::SetupDynamicFire(this, FireEx, I, V.Root, F.StyleId, V.SizeM, V.Phase, F.bInitiallyLit,
				FlameMat, SmokeMat, EmberComp, RegisterFireMesh);
		}
		else
		{
			// 兜底：材质缺失时保留原有双锥体与逐帧摆动的降级表现
			const float FlameHeight = V.SizeM * 0.56f;
			const float FlameDiam = V.SizeM * 0.30f;
			V.FlameOuter = AddConeM(V.Root, FVector(0.0f, 0.0f, 0.08f + FlameHeight * 0.5f), FlameDiam, FlameHeight, 0xFF7B2B, false, false);
			V.FlameCore = AddConeM(V.Root, FVector(0.05f, 0.02f, 0.10f + FlameHeight * 0.31f), FlameDiam * 0.58f, FlameHeight * 0.62f, 0xFFD37A, false, false);
		}
		FireVisuals.Add(V);
		SetFireLit(I, F.bInitiallyLit);
	}
	// 火星：所有营火共用 1 个实例化组件（5 处 × 16 颗），自制自发光材质点亮余烬
	UInstancedStaticMeshComponent* SparkISM = NewISM(CubeMesh, 0xFFC46C, false);
	if (SparkISM && FlameMat)
	{
		if (UMaterialInstanceDynamic* SparkMID = UMaterialInstanceDynamic::Create(FlameMat, this))
		{
			SparkMID->SetVectorParameterValue(FName(TEXT("Tint")), FLinearColor(1.0f, 0.34f, 0.055f, 1.0f));
			SparkMID->SetScalarParameterValue(FName(TEXT("Intensity")), 2.1f);
			SparkMID->SetScalarParameterValue(FName(TEXT("OpacityScale")), 1.0f);
			SparkISM->SetMaterial(0, SparkMID);
			MaterialRoots.Add(SparkMID);
		}
	}
	ThreeBodyDirectorPrivate::SetupSparks(this, SparkISM, CampfireIndices);
}

// ============================================================================
// 9. 皮卷 / 碎柴捆
// ============================================================================

USceneComponent* AThreeBodyWorldDirector::CreateBundleRoot(const FVector& GroundM, float YawRad, float Scale, bool bScrollStyle, float ExtraLiftM)
{
	USceneComponent* Root = NewSceneChild(SceneRoot, GroundM, FRotator(0.0f, FMath::RadiansToDegrees(YawRad), 0.0f));
	if (bScrollStyle)
	{
		const float S = Scale;
		ValleyArt::Add(this,Root,TEXT("SM_BoundRolls"),{0,0,ExtraLiftM+.20*S},FRotator(0,90,0),FVector(S));
	}
	else if (!ThreeBodyOpeningArt::AttachWoodPickup(this, Root, ExtraLiftM, Scale))
	{
		const float S = FMath::Max(0.6f, Scale);
		AddCylinderM(Root, FVector(0.0f, -0.11f, ExtraLiftM + 0.13f), 0.10f * S, 1.05f * S, 0x6F5137, false, FRotator(90.0f, 0.0f, 0.0f), true);
		AddCylinderM(Root, FVector(0.0f, 0.11f, ExtraLiftM + 0.13f), 0.095f * S, 1.02f * S, 0x5A3F2B, false, FRotator(90.0f, 0.0f, 0.0f), true);
		AddCylinderM(Root, FVector(0.24f * S, 0.0f, ExtraLiftM + 0.30f), 0.08f * S, 0.95f * S, 0x7B5A3D, false, FRotator(90.0f, 9.0f, 0.0f), true);
	}
	return Root;
}

void AThreeBodyWorldDirector::BuildPickups()
{
	using namespace ThreeBodyWorldData;
	WoodPickupRoots.Reset();
	for (int32 I = 0; I < NumWoodPickups; ++I)
	{
		const FPickupDef& P = WoodPickups[I];
		USceneComponent* Root = CreateBundleRoot(FVector(P.X, P.Z, (ThreeBodyYanyunArt::PlainDistance(P.X,P.Z)<108. ? ThreeBodyLand::VisualHeightM(P.X,P.Z) : P.Ground) + 0.02f), P.Yaw, 0.85f, false, 0.0f);
		WoodPickupRoots.Add(Root);
	}
	ScrollPickupRoots.Reset();
	for (int32 I = 0; I < NumScrollPickups; ++I)
	{
		const FScrollPickupDef& P = ScrollPickups[I];
		const float Lift = P.Stack > 0 ? 0.46f : 0.20f;
		USceneComponent* Root = CreateBundleRoot(FVector(P.X, P.Z, P.Ground), P.Yaw, 0.95f, true, Lift);
		ScrollPickupRoots.Add(Root);
	}
}

#include "Animation/AnimMontage.h"

void AThreeBodyWorldDirector::SetPickupVisible(bool bScroll, int32 Index, bool bVisible)
{
	TArray<USceneComponent*>& Arr = bScroll ? ScrollPickupRoots : WoodPickupRoots;
	if (!Arr.IsValidIndex(Index) || !Arr[Index]) return;
	USceneComponent* const Root = Arr[Index];
	if (bScroll) { Root->SetVisibility(bVisible, true); return; } // 卷轴保持原逻辑

	// 仅拾柴视觉：隐藏请求先挂起等 MT_M_Neutral_Crouch_Idle_Break_v05 起播(<=0.45s)，未起播直接隐藏；
	// 起播后先靠近手部最低点，再收紧左手把枯枝夹到拇指/中指指尖并保持可见 0.35s，随后消隐、自然松指。
	constexpr double WaitSec = 0.45, MoveSec = 0.49, HoldSec = 0.35, ReleaseSec = 0.22, MaxDistCm = 180.0, TeleportCm = 280.0;
	struct FGrip
	{
		TWeakObjectPtr<AThreeBodyWorldDirector> Owner; TWeakObjectPtr<USkeletalMeshComponent> Body, Source; TWeakObjectPtr<USceneComponent> Root;
		EComponentMobility::Type Mobility = EComponentMobility::Movable; FTransform Rel = FTransform::Identity, World = FTransform::Identity;
		FVector HeroStart = FVector::ZeroVector, BranchOffset = FVector::ZeroVector; // BranchOffset: 枝条Bounds.Origin 相对根的地面局部偏移
		double T0 = 0.0, MoveT0 = 0.0, HoldT0 = 0.0, HideT0 = 0.0; int32 Phase = 0; // 0=等动捕 1=飞向手 2=夹住可见 3=松指
		int32 Bone[15] = {}; bool bParked = false, bCancelled = false;
	};
	using FGripPtr = TSharedPtr<FGrip, ESPMode::ThreadSafe>;
	static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FGripPtr> Grips;

	// 动画在 HeroNext_Body 的父组件 HeroNext_Source 上：当前 Montage 的首个动画引用即目标动捕。
	const auto IsBreakPlaying = [](USkeletalMeshComponent* SrcComp)
	{
		UAnimInstance* const AnimInst = SrcComp ? SrcComp->GetAnimInstance() : nullptr;
		UAnimMontage* const ActiveMontage = AnimInst ? AnimInst->GetCurrentActiveMontage() : nullptr;
		const UAnimSequenceBase* const FirstRef = ActiveMontage ? ActiveMontage->GetFirstAnimReference() : nullptr;
		return FirstRef && FirstRef->GetName().StartsWith(TEXT("MT_M_Neutral_Crouch_Idle_Break_v05"));
	};
	// 收尾：注销唯一回调，根组件恢复原始相对变换/移动性并按需显隐，移除记录。
	const auto Finish = [](const FGripPtr& Grip, bool bShowRoot)
	{
		if (!Grip.IsValid()) return;
		Grip->bCancelled = true;
		ThreeBodyFootIK::PostIK.Remove(Grip->Body);
		if (USceneComponent* const FinishRoot = Grip->Root.Get())
		{
			if (!Grip->bParked) FinishRoot->SetRelativeTransform(Grip->Rel);
			FinishRoot->SetVisibility(bShowRoot, true);
			if (FinishRoot->Mobility != Grip->Mobility) FinishRoot->SetMobility(Grip->Mobility);
			Grip->bParked = true;
		}
		if (const FGripPtr* const FoundGrip = Grips.Find(Grip->Owner))
			if (FoundGrip->Get() == Grip.Get()) Grips.Remove(Grip->Owner);
	};

	// 清理已销毁导演/失效记录遗留的握持与回调，避免静态表堆积。
	for (auto PruneIt = Grips.CreateIterator(); PruneIt; ++PruneIt)
	{
		const FGripPtr& OldGrip = PruneIt.Value();
		if (PruneIt.Key().IsValid() && OldGrip.IsValid()) continue;
		if (OldGrip.IsValid())
		{
			ThreeBodyFootIK::PostIK.Remove(OldGrip->Body);
		}
		PruneIt.RemoveCurrent();
	}

	const TWeakObjectPtr<AThreeBodyWorldDirector> Key(this);
	FGripPtr Cur;
	if (const FGripPtr* const FoundCur = Grips.Find(Key)) Cur = *FoundCur;
	if (bVisible) // 初始摆放/读档恢复可见：不触发；若正握持则立即打断并原位显示。
	{
		if (Cur.IsValid() && Cur->Root.Get() == Root) Finish(Cur, true); else Root->SetVisibility(true, true);
		return;
	}
	if (Cur.IsValid()) { const bool bSameRoot = Cur->Root.Get() == Root; Finish(Cur, false); if (bSameRoot) return; } // 重复/新事件先收尾旧视觉

	// 真实拾柴：按玩家 Pawn 上的组件名取 HeroNext_Body，动画载体是其父组件 HeroNext_Source。
	APlayerController* const PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	APawn* const Pawn = PC ? Cast<APawn>(PC->GetPawn()) : nullptr;
	USkeletalMeshComponent* BodyComp = nullptr;
	if (Pawn)
	{
		TInlineComponentArray<USkeletalMeshComponent*> HeroMeshes(Pawn);
		for (USkeletalMeshComponent* HeroMesh : HeroMeshes)
			if (HeroMesh && HeroMesh->GetFName() == FName(TEXT("HeroNext_Body"))) { BodyComp = HeroMesh; break; }
	}
	USkeletalMeshComponent* const SourceComp = BodyComp ? Cast<USkeletalMeshComponent>(BodyComp->GetAttachParent()) : nullptr;
	bool bCanGrip = false;
	if (IsInGameThread() && Pawn && BodyComp && SourceComp && SourceComp->GetFName() == FName(TEXT("HeroNext_Source")) && Root->IsVisible()
		&& GetWorld()->IsGameWorld() && GetWorld()->HasBegunPlay() && GetWorld()->GetTimeSeconds() > 0.25)
		bCanGrip = FVector::DistSquared(Root->GetComponentLocation(), BodyComp->GetComponentLocation()) <= FMath::Square(MaxDistCm);
	if (!bCanGrip) { Root->SetVisibility(false, true); return; } // 初始隐藏/读档/远距离：原逻辑直接隐藏，不注册回调

	FGripPtr NewGrip = MakeShared<FGrip>();
	NewGrip->Owner = Key; NewGrip->Body = TWeakObjectPtr<USkeletalMeshComponent>(BodyComp); NewGrip->Source = TWeakObjectPtr<USkeletalMeshComponent>(SourceComp);
	NewGrip->Root = TWeakObjectPtr<USceneComponent>(Root); NewGrip->Mobility = Root->Mobility;
	NewGrip->Rel = Root->GetRelativeTransform(); NewGrip->World = Root->GetComponentTransform();
	NewGrip->HeroStart = BodyComp->GetComponentLocation(); NewGrip->T0 = GetWorld()->GetTimeSeconds();
	// 根只是地面原点：取第一个有效 UStaticMeshComponent 的 Bounds.Origin 相对根的坐标作为夹持偏移，随旋转/缩放补偿。
	UStaticMeshComponent* BranchComp = Cast<UStaticMeshComponent>(Root);
	if (!BranchComp || !BranchComp->GetStaticMesh())
	{
		BranchComp = nullptr;
		TArray<USceneComponent*> RootKids;
		Root->GetChildrenComponents(true, RootKids);
		for (USceneComponent* Kid : RootKids)
		{
			UStaticMeshComponent* const KidMesh = Cast<UStaticMeshComponent>(Kid);
			if (KidMesh && KidMesh->GetStaticMesh()) { BranchComp = KidMesh; break; }
		}
	}
	if (BranchComp) NewGrip->BranchOffset = NewGrip->World.InverseTransformPosition(BranchComp->Bounds.Origin);

	static const TCHAR* const FingerNames[15] = { TEXT("thumb_01_l"), TEXT("thumb_02_l"), TEXT("thumb_03_l"), TEXT("index_01_l"), TEXT("index_02_l"), TEXT("index_03_l"), TEXT("middle_01_l"), TEXT("middle_02_l"), TEXT("middle_03_l"), TEXT("ring_01_l"), TEXT("ring_02_l"), TEXT("ring_03_l"), TEXT("pinky_01_l"), TEXT("pinky_02_l"), TEXT("pinky_03_l") };
	for (int32 NameIdx = 0; NameIdx < 15; ++NameIdx) NewGrip->Bone[NameIdx] = BodyComp->GetBoneIndex(FName(FingerNames[NameIdx]));
	if (NewGrip->Bone[0] == INDEX_NONE || NewGrip->Bone[1] == INDEX_NONE || NewGrip->Bone[2] == INDEX_NONE
		|| NewGrip->Bone[6] == INDEX_NONE || NewGrip->Bone[7] == INDEX_NONE || NewGrip->Bone[8] == INDEX_NONE)
	{
		Root->SetVisibility(false, true); return; // 缺真实拇指/中指骨骼，不做伪造夹点
	}
	if (Root->Mobility == EComponentMobility::Static) Root->SetMobility(EComponentMobility::Movable);
	Grips.Add(Key, NewGrip);

	// 一次注册在 HeroNext_Body 的骨骼终结回调：收尾/打断/回松结束即注销，同一导演至多一条记录。
	const TWeakObjectPtr<USkeletalMeshComponent> WeakBody(BodyComp);
	ThreeBodyFootIK::PostIK.Add(WeakBody, MakeShared<TFunction<void()>>(
		[WeakBody, NewGrip, IsBreakPlaying, WaitSec, MoveSec, HoldSec, ReleaseSec, TeleportCm]()
	{
		const FGripPtr S = NewGrip; // 本地强引用：回调内自我注销后捕获对象失效也不悬空
		USkeletalMeshComponent* const Mesh = WeakBody.Get();
		USceneComponent* const R = S->Root.Get();
		USkeletalMeshComponent* const Src = S->Source.Get();
		const auto End = [&S]()
		{
			ThreeBodyFootIK::PostIK.Remove(S->Body);
			if (const FGripPtr* const FoundEnd = Grips.Find(S->Owner))
				if (FoundEnd->Get() == S.Get()) Grips.Remove(S->Owner);
		};
		const auto Park = [&S, R]()
		{
			if (!R || S->bParked) return;
			S->bParked = true; R->SetRelativeTransform(S->Rel); R->SetVisibility(false, true);
			if (R->Mobility != S->Mobility) R->SetMobility(S->Mobility);
		};
		UWorld* const W = (Mesh && Mesh->IsRegistered()) ? Mesh->GetWorld() : nullptr;
		const double Now = W ? W->GetTimeSeconds() : 0.0;
		if (!W || !W->IsGameWorld() || !R || !Src || FVector::DistSquared(Mesh->GetComponentLocation(), S->HeroStart) > FMath::Square(TeleportCm) || Now < S->T0 - 0.5)
		{
			Park(); End(); return; // 组件/世界失效、主角瞬移(读档/切场景)或时间回退：打断收尾
		}
		if (S->Phase == 0) // 延迟等目标动捕起播：超时未起播直接隐藏；起播则进入飞向手部阶段。
		{
			if (!IsBreakPlaying(Src)) { if (Now - S->T0 < WaitSec) return; Park(); End(); return; }
			S->Phase = 1; S->MoveT0 = Now;
		}
		else if (!IsBreakPlaying(Src)) { Park(); End(); return; } // 飞行/夹持/松指途中动捕停播或切走：打断收尾

		const USkeletalMesh* const SkAsset = Mesh->GetSkeletalMeshAsset();
		const FReferenceSkeleton* const RefPtr = SkAsset ? &SkAsset->GetRefSkeleton() : nullptr;
		const TArray<FTransform>& PoseConst = Mesh->GetComponentSpaceTransforms();
		if (!RefPtr || PoseConst.Num() < RefPtr->GetNum() || RefPtr->GetNum() < 9) { Park(); End(); return; }
		const FReferenceSkeleton& Ref = *RefPtr;
		const auto Ease = [](double T) { T = FMath::Clamp(T, 0.0, 1.0); return T * T * (3.0 - 2.0 * T); };

		double Wgt = 1.0, MoveA = 0.0;
		bool bMove = false, bHideNow = false;
		if (S->Phase == 1)
		{
			// 飞行阶段：前 68% 先靠近手部最低点，末段 32% 才收紧指节滑入指尖夹点。
			MoveA = FMath::Clamp((Now - S->MoveT0) / MoveSec, 0.0, 1.0);
			bMove = true;
			Wgt = Ease(FMath::Clamp((MoveA - 0.68) / 0.32, 0.0, 1.0));
			if (MoveA >= 1.0) { S->Phase = 2; S->HoldT0 = Now; } // 到达夹点：不消隐，保持可见并继续跟随手部
		}
		else if (S->Phase == 2)
		{
			bMove = true; MoveA = 1.0; Wgt = 1.0;
			bHideNow = (Now - S->HoldT0) >= HoldSec; // 夹住后可见保持满 0.35s 再消隐
		}
		else
		{
			const double RelT = (Now - S->HideT0) / ReleaseSec;
			if (RelT >= 1.0) { Park(); End(); return; } // 指节完全回松：注销回调
			Wgt = 1.0 - Ease(RelT);
		}

		auto& P = const_cast<TArray<FTransform>&>(PoseConst);
		const auto Tip = [&P](int32 DistalIdx, int32 MiddleIdx) { return P[DistalIdx].GetLocation() + (P[DistalIdx].GetLocation() - P[MiddleIdx].GetLocation()) * 0.8f; };
		const FVector Center = (Tip(S->Bone[2], S->Bone[1]) + Tip(S->Bone[8], S->Bone[7])) * 0.5f;
		// 小范围指节收拢：每指 01/02/03 限角屈曲并带动整条子链，朝拇指-中指指尖夹点收拢；每帧从动捕原姿重算不累积。
		static const float MaxDeg[5][3] = { {8,12,14}, {8,12,14}, {10,14,16}, {6,10,12}, {5,8,10} };
		if (Wgt > 0.001) for (int32 F = 0; F < 5; ++F) for (int32 J = 0; J < 3; ++J)
		{
			const int32 B = S->Bone[F * 3 + J];
			const int32 NB = J < 2 ? S->Bone[F * 3 + J + 1] : S->Bone[F * 3 + J - 1];
			if (B == INDEX_NONE || NB == INDEX_NONE || !P.IsValidIndex(B) || !P.IsValidIndex(NB)) continue;
			const FVector O = P[B].GetLocation();
			const FVector Dir = (J < 2 ? P[NB].GetLocation() - O : O - P[NB].GetLocation()).GetSafeNormal();
			const FVector To = (Center - O).GetSafeNormal();
			const FVector Axis = FVector::CrossProduct(Dir, To);
			const double Sin = Axis.Size();
			if (Dir.IsNearlyZero() || To.IsNearlyZero() || Sin < 1e-4) continue;
			const double Ang = FMath::Min(FMath::Atan2(Sin, FVector::DotProduct(Dir, To)), FMath::DegreesToRadians(MaxDeg[F][J] * Wgt));
			if (Ang <= 1e-5) continue;
			const FQuat Q(Axis / Sin, Ang);
			const FTransform Dlt(Q, O - Q.RotateVector(O));
			// UE 的 FTransform 乘法为先左后右：P * Dlt 表示在分量空间绕 O 旋转 Q，整条子链同步不撕裂。
			for (int32 Idx = 0; Idx < P.Num(); ++Idx)
			{
				int32 K = Idx;
				while (K >= 0 && K != B) K = K < Ref.GetNum() ? Ref.GetParentIndex(K) : INDEX_NONE;
				if (K == B) P[Idx] = P[Idx] * Dlt;
			}
		}

		// 真实指尖夹点(拇指/中指 03 指节中点)：枯枝的 Bounds.Origin 最终严格落在此处。
		const FVector ThumbTip = Tip(S->Bone[2], S->Bone[1]);
		const FVector MiddleTip = Tip(S->Bone[8], S->Bone[7]);
		const FVector Pinch = (ThumbTip + MiddleTip) * 0.5f;
		if (bMove)
		{
			const FTransform HX = Mesh->GetComponentTransform();
			const double A = Ease(FMath::Clamp((MoveA-.40)/.60,0.,1.));
			// 目标朝向：枯枝横穿拇指尖-中指尖指圈并随手骨旋转。
			const FVector MD = MiddleTip - P[S->Bone[6]].GetLocation();
			const FVector GX = FVector::CrossProduct(MiddleTip - ThumbTip, MD);
			const FVector XA = GX.GetSafeNormal();
			const FVector ZA = FVector::CrossProduct(XA, MD.GetSafeNormal()).GetSafeNormal();
			FQuat RotTarget = S->World.GetRotation();
			if (!GX.IsNearlyZero() && !MD.IsNearlyZero() && !ZA.IsNearlyZero()) RotTarget = HX.GetRotation() * FRotationMatrix::MakeFromXZ(XA, ZA).ToQuat();
			RotTarget.Normalize();
			FQuat Rot = FQuat::Slerp(S->World.GetRotation(), RotTarget, A);
			Rot.Normalize();
			// 夹持路径：先用枝条实际中心靠近左手最低点，末段再收紧滑入指尖夹点；用 Bounds.Origin 偏移随旋转/缩放补偿根位置。
			const FVector PinchW = HX.TransformPosition(Pinch);
			FVector LowW = HX.TransformPosition(ThumbTip);
			const FVector LowCands[3] = { HX.TransformPosition(MiddleTip), HX.TransformPosition(P[S->Bone[6]].GetLocation()), HX.TransformPosition(P[S->Bone[7]].GetLocation()) };
			for (int32 LI = 0; LI < 3; ++LI) if (LowCands[LI].Z < LowW.Z) LowW = LowCands[LI];
			const FVector AimW = FMath::Lerp(LowW, PinchW, Wgt);
			FVector CenterW = FMath::Lerp(S->World.TransformPosition(S->BranchOffset), AimW, A);
			CenterW.Z += FMath::Sin(A * PI) * 4.0;
			const FVector Loc = CenterW - Rot.RotateVector(S->BranchOffset * S->World.GetScale3D());
			R->SetWorldTransform(FTransform(Rot, Loc, S->World.GetScale3D()), false, nullptr, ETeleportType::TeleportPhysics);
			if (S->bCancelled) return;
		}
		if (bHideNow) { Park(); S->Phase = 3; S->HideT0 = Now; } // 夹持可见保持满 0.35s 后消隐归位，下一帧起松指
	}));
}

FVector AThreeBodyWorldDirector::PickupGroundCm(bool bScroll, int32 Index) const
{
	if (bScroll)
	{
		const ThreeBodyWorldData::FScrollPickupDef& P = ThreeBodyWorldData::ScrollPickups[FMath::Clamp(Index, 0, ThreeBodyWorldData::NumScrollPickups - 1)];
		return FVector(P.X * 100.0f, P.Z * 100.0f, P.Ground * 100.0f);
	}
	const ThreeBodyWorldData::FPickupDef& P = ThreeBodyWorldData::WoodPickups[FMath::Clamp(Index, 0, ThreeBodyWorldData::NumWoodPickups - 1)];
	return FVector(P.X * 100.0f, P.Z * 100.0f, (ThreeBodyYanyunArt::PlainDistance(P.X,P.Z)<108. ? ThreeBodyLand::VisualHeightM(P.X,P.Z) : P.Ground) * 100.0f);
}

// ============================================================================
// 10. 人物（无骨骼的内置几何人形，支持整体移动与朝向）
// ============================================================================

USceneComponent* AThreeBodyWorldDirector::CreateFigure(EThreeBodyFigure Which, int32 Style, const FVector& GroundM, float YawDeg)
{
	USceneComponent* Root = NewSceneChild(SceneRoot, GroundM, FRotator(0.0f, YawDeg, 0.0f));
	bool bBuiltRealWenwang = false;
	if (Which == EThreeBodyFigure::Wenwang)
	{
		// 周文王优先接入独立真实 MetaHuman + 专用衣装/箱体；任一关键步骤失败时保留旧几何防软锁。
		FString FailureReason;
		bBuiltRealWenwang = ThreeBodyWenwang::BuildRealWenwang(this, Root, FailureReason);
		if (!bBuiltRealWenwang)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWenwang: FALLBACK real_wenwang_unavailable reason=%s; legacy_geometry_wenwang=on (softlock guard only)"), *FailureReason);
		}
	}
	bool bBuiltRealFollower = false;
	if (Which == EThreeBodyFigure::Follower)
	{
		// 追随者优先接入已落盘正式 UE Optimized Bo；成功时绝不构建原几何人，确保唯一追随者。
		FString FailureReason;
		bBuiltRealFollower = ThreeBodyFollower::BuildRealFollower(this, Root, FailureReason);
		if (!bBuiltRealFollower)
		{
			// 仅当真实 Bo 加载/识别失败时保留旧几何人以防软锁；明确警告便于验收定位。
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFollower: FALLBACK real_bo_unavailable reason=%s; legacy_geometry_follower=on (softlock guard only)"), *FailureReason);
		}
	}
	if (!bBuiltRealWenwang && !bBuiltRealFollower && Style != 2)
	{
		BuildFigureParts(Root, Style);
	}
	if (FigureRoots.Num() < 4) FigureRoots.SetNum(4);
	FigureRoots[static_cast<int32>(Which)] = Root;
	ThreeBodyPortraitLight::TagFigureRoot(Root, static_cast<int32>(Which));
	return Root;
}

void AThreeBodyWorldDirector::BuildFigureParts(USceneComponent* Root, int32 Style)
{
	if (Style == 1 || Style == 3)
	{
		// A/B 同伴：低开销分层程序网格（深衣 / 披风 / 须髯 / 发冠 / 背箱），仅上身枢轴可动、根节点保持原样
		using namespace ThreeBodyDirectorPrivate;
		FCompanionBuild Build;
		if (Style == 1) BuildWenwang(Build);
		else BuildFollower(Build);

		auto GetFigMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };
		auto RegisterFigMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };

		USceneComponent* ChestPivot = NewSceneChild(Root, Build.ChestPivotM, Build.ChestBaseRot);
		CommitBuilder(this, Root, Build.Lower, Build.LowerOriginM, FVector::ZeroVector, FRotator::ZeroRotator, true, GetFigMat, RegisterFigMesh);
		CommitBuilder(this, ChestPivot, Build.Chest, Build.ChestPivotM, FVector::ZeroVector, FRotator::ZeroRotator, true, GetFigMat, RegisterFigMesh);

		FFigureRig Rig;
		Rig.Style = Style;
		Rig.ChestPivot = ChestPivot;
		Rig.ChestBaseRot = Build.ChestBaseRot;
		Rig.Phase = Build.Phase;
		Rig.BreathRate = Build.BreathRate;
		Rig.BreathAmp = Build.BreathAmp;
		Rig.HeadScanAmp = Build.HeadScanAmp;
		Rig.CloakWindAmp = Build.CloakWindAmp;
		Rig.ArmWindAmp = Build.ArmWindAmp;

		if (Build.Head.Secs.Num() > 0)
		{
			USceneComponent* HeadPivot = NewSceneChild(ChestPivot, Build.HeadPivotM - Build.ChestPivotM, Build.HeadBaseRot);
			CommitBuilder(this, HeadPivot, Build.Head, Build.HeadPivotM, FVector::ZeroVector, FRotator::ZeroRotator, true, GetFigMat, RegisterFigMesh);
			Rig.HeadPivot = HeadPivot;
			Rig.HeadBaseRot = Build.HeadBaseRot;
		}
		if (Build.Cloak.Secs.Num() > 0)
		{
			USceneComponent* CloakPivot = NewSceneChild(ChestPivot, Build.CloakPivotM - Build.ChestPivotM, Build.CloakBaseRot);
			CommitBuilder(this, CloakPivot, Build.Cloak, Build.CloakPivotM, FVector::ZeroVector, FRotator::ZeroRotator, true, GetFigMat, RegisterFigMesh);
			Rig.CloakPivot = CloakPivot;
			Rig.CloakBaseRot = Build.CloakBaseRot;
		}
		if (Build.Box.Secs.Num() > 0)
		{
			USceneComponent* BoxPivot = NewSceneChild(ChestPivot, Build.BoxPivotM - Build.ChestPivotM, Build.BoxBaseRot);
			BoxPivot->ComponentTags.AddUnique(TEXT("TB.SandClockPivot"));
			Rig.BoxPivot = BoxPivot;
			Rig.BoxBaseRot = Build.BoxBaseRot;
		}
		if (Build.ShieldArm.Secs.Num() > 0)
		{
			USceneComponent* ArmPivot = NewSceneChild(ChestPivot, Build.ShieldArmPivotM - Build.ChestPivotM, Build.ShieldArmBaseRot);
			CommitBuilder(this, ArmPivot, Build.ShieldArm, Build.ShieldArmPivotM, FVector::ZeroVector, FRotator::ZeroRotator, true, GetFigMat, RegisterFigMesh);
			Rig.ShieldArmPivot = ArmPivot;
			Rig.ShieldArmBaseRot = Build.ShieldArmBaseRot;
		}
		FDirectorExtras& Ex = GetExtras(this);
		Ex.Figures.Add(Rig);
		return;
	}

	// The court and warehouse use shared guard assets loaded by proximity.
}

void AThreeBodyWorldDirector::BuildFigures()
{
	using namespace ThreeBodyWorldData;
	auto CastRequest=MakeShared<FJsonObject>();
	CastRequest->SetStringField(TEXT("mode"),TEXT("cast"));
	CastRequest->SetNumberField(TEXT("portalX"),PortalX);
	CastRequest->SetNumberField(TEXT("portalZ"),PortalZ);
	CastRequest->SetNumberField(TEXT("normalX"),PortalNormalX);
	CastRequest->SetNumberField(TEXT("normalZ"),PortalNormalZ);
	float Layout[11];
	if (!ReadDirectorRow(CastRequest,MakeArrayView(Layout)))
	{
		UE_LOG(LogThreeBody,Error,TEXT("Cannot load managed cast layout"));
		return;
	}
	auto Position = [&](int32 Offset)
	{
		const float X = Layout[Offset], Z = Layout[Offset+1];
		return FVector(X, Z, ThreeBody::TerrainHeightM(X,Z));
	};
	CreateFigure(EThreeBodyFigure::Wenwang, 1, Position(0), JsYawToUeDeg(Layout[2]));
	CreateFigure(EThreeBodyFigure::Follower, 3, Position(3), JsYawToUeDeg(Layout[5]));
	const float KingYawDeg = FMath::RadiansToDegrees(FMath::Atan2(PortalNormalZ, PortalNormalX));
	CreateFigure(EThreeBodyFigure::King, 2, Position(6), KingYawDeg);
	CreateFigure(EThreeBodyFigure::Guard, 2, Position(8), JsYawToUeDeg(Layout[10]));
}

// ============================================================================
// 11. 天象：方向光、补光、天光、雾、SkyAtmosphere
// ============================================================================

void AThreeBodyWorldDirector::BuildSkyActors()
{
	// Local low-cost reflection and contact pass. No editor or project CVar writes.
	auto* Grade = NewObject<UPostProcessComponent>(this);
	ThreeBodyScene::SkyFrames.FindOrAdd(this).Grade=Grade;
	Grade->SetupAttachment(SceneRoot);
	Grade->bUnbound=true;
	auto& Look=Grade->Settings;
	Look.bOverride_ReflectionMethod=true;
	Look.ReflectionMethod=EReflectionMethod::ScreenSpace;
	Look.bOverride_ScreenSpaceReflectionIntensity=true;
	Look.ScreenSpaceReflectionIntensity=88.f;
	Look.bOverride_ScreenSpaceReflectionQuality=true;
	Look.ScreenSpaceReflectionQuality=46.f;
	Look.bOverride_AmbientOcclusionIntensity=true;
	Look.AmbientOcclusionIntensity=.62f;
	Look.bOverride_BloomIntensity=true;
	Look.BloomIntensity=.22f;
	Look.bOverride_MotionBlurAmount=true;
	Look.MotionBlurAmount=.10f;
	// Yanyun 统一调色：暖侧光 + 冷天光，压高光、托暗部，轻微暗角收束视线。
	Look.bOverride_WhiteTemp=true;
	Look.WhiteTemp=6500.f;
	Look.bOverride_WhiteTint=true;
	Look.WhiteTint=0.f;
	Look.bOverride_ColorSaturation=true;
	Look.ColorSaturation=FVector4(0.97f,0.97f,0.97f,1.0f);
	Look.bOverride_ColorContrast=true;
	Look.ColorContrast=FVector4(1.04f,1.04f,1.04f,1.0f);
	Look.bOverride_ColorGain=true;
	Look.ColorGain=FVector4(1.02f,1.0f,0.97f,1.0f);
	Look.bOverride_ColorSaturationShadows=true;
	Look.ColorSaturationShadows=FVector4(0.94f,0.94f,0.94f,1.0f);
	Look.bOverride_ColorContrastShadows=true;
	Look.ColorContrastShadows=FVector4(1.0f,1.0f,1.0f,1.0f);
	Look.bOverride_ColorGainShadows=true;
	Look.ColorGainShadows=FVector4(0.96f,1.0f,1.05f,1.0f);
	Look.bOverride_ColorGainHighlights=true;
	Look.ColorGainHighlights=FVector4(1.06f,1.01f,0.93f,1.0f);
	Look.bOverride_FilmSlope=true;
	Look.FilmSlope=0.90f;
	Look.bOverride_FilmToe=true;
	Look.FilmToe=0.52f;
	Look.bOverride_FilmShoulder=true;
	Look.FilmShoulder=0.26f;
	Look.bOverride_VignetteIntensity=true;
	Look.VignetteIntensity=0.22f;
	Look.bOverride_AutoExposureMinBrightness=true;
	Look.bOverride_AutoExposureMaxBrightness=true;
	Look.AutoExposureMinBrightness=Look.AutoExposureMaxBrightness=1.f;
	Look.bOverride_AutoExposureBias=true;
	Look.AutoExposureBias=0.18f;
	Look.AmbientOcclusionIntensity=0.72f;
	Look.BloomIntensity=0.30f;
	Grade->RegisterComponent();
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

	SunLight = GetWorld()->SpawnActor<ADirectionalLight>(ADirectionalLight::StaticClass(), FVector::ZeroVector, FRotator(-45.0f, 30.0f, 0.0f), Params);
	if (SunLight)
	{
		if (UDirectionalLightComponent* D = Cast<UDirectionalLightComponent>(SunLight->GetLightComponent()))
		{
			D->SetMobility(EComponentMobility::Movable);
			D->SetAtmosphereSunLight(true);
			D->SetForwardShadingPriority(2);
			D->SetDynamicShadowDistanceMovableLight(20000.0f);
			D->SetDynamicShadowCascades(4);
			D->ContactShadowLengthInWS=true;
			D->ContactShadowLength=11.f;
			D->SetShadowBias(.52f);
			D->SetShadowSlopeBias(.78f);
			D->SetCastShadows(true);
		}
	}
	FillLight = GetWorld()->SpawnActor<ADirectionalLight>(ADirectionalLight::StaticClass(), FVector::ZeroVector, FRotator(-70.0f, 180.0f, 0.0f), Params);
	if (FillLight)
	{
		if (UDirectionalLightComponent* D = Cast<UDirectionalLightComponent>(FillLight->GetLightComponent()))
		{
			D->SetMobility(EComponentMobility::Movable);
			D->SetAtmosphereSunLight(false);
			D->SetForwardShadingPriority(0);
			D->SetCastShadows(false);
		}
	}
	SkyLightActor = GetWorld()->SpawnActor<ASkyLight>(ASkyLight::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (SkyLightActor)
	{
		if (USkyLightComponent* SL = Cast<USkyLightComponent>(SkyLightActor->GetLightComponent()))
		{
			SL->SetMobility(EComponentMobility::Movable);
			SL->SetIntensity(0.6f);
			SL->SetWorldLocation(FVector(0,0,26800));
			SL->SkyDistanceThreshold=8000.f;
		}
	}
	FogActor = GetWorld()->SpawnActor<AExponentialHeightFog>(AExponentialHeightFog::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (FogActor)
	{
		if (UExponentialHeightFogComponent* Fog = FogActor->GetComponent())
		{
			Fog->SetMobility(EComponentMobility::Movable);
			Fog->SetFogDensity(0.015f);
			Fog->SetFogHeightFalloff(0.11f);
			Fog->SetStartDistance(1200.0f);
			Fog->SetFogMaxOpacity(0.88f);
		}
	}
	auto* DomeMesh=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/EngineSky/SM_SkySphere.SM_SkySphere"));
	auto* SkyBase=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Chaoge/SurfaceNext/Materials/M_FrostFirmament.M_FrostFirmament"));
	if (DomeMesh && SkyBase)
	{
		auto& F=ThreeBodyScene::FrostSkies.FindOrAdd(this);
		auto* Dome=NewObject<UStaticMeshComponent>(this);
		Dome->SetMobility(EComponentMobility::Movable);
		Dome->SetupAttachment(SceneRoot);
		Dome->SetStaticMesh(DomeMesh);
		Dome->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Dome->SetGenerateOverlapEvents(false);
		Dome->SetCanEverAffectNavigation(false);
		Dome->SetCastShadow(false);
		Dome->SetReceivesDecals(false);
		Dome->SetTranslucentSortPriority(-100);
		Dome->SetVisibility(false);
		Dome->SetRelativeScale3D(FVector(560000./DomeMesh->GetBounds().SphereRadius));
		Dome->RegisterComponent();
		F.Material=Dome->CreateDynamicMaterialInstance(0,SkyBase);
		F.Dome=Dome;
	}
	AtmosphereActor = GetWorld()->SpawnActor<ASkyAtmosphere>(ASkyAtmosphere::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, Params);
}

void AThreeBodyWorldDirector::ApplySky(EThreeBodySky Sky)
{
	using namespace ThreeBodyWorldData;
	const int32 Idx = FMath::Clamp(static_cast<int32>(Sky), 0, NumSkies - 1);
	const FSkyDef& S = Skies[Idx];
	auto Request = ThreeBodyScene::Request(TEXT("lighting"));
	Request->SetNumberField(TEXT("index"), Idx);
	Request->SetNumberField(TEXT("dirX"), S.SunDirX);
	Request->SetNumberField(TEXT("dirY"), S.SunDirY);
	Request->SetNumberField(TEXT("dirZ"), S.SunDirZ);
	Request->SetNumberField(TEXT("sunR"), S.SunR);
	Request->SetNumberField(TEXT("sunG"), S.SunG);
	Request->SetNumberField(TEXT("sunB"), S.SunB);
	Request->SetNumberField(TEXT("sunIntensity"), S.SunIntensity);
	Request->SetNumberField(TEXT("hemiR"), S.HemiR);
	Request->SetNumberField(TEXT("hemiG"), S.HemiG);
	Request->SetNumberField(TEXT("hemiB"), S.HemiB);
	Request->SetNumberField(TEXT("hemiIntensity"), S.HemiIntensity);
	Request->SetNumberField(TEXT("fogR"), S.FogR);
	Request->SetNumberField(TEXT("fogG"), S.FogG);
	Request->SetNumberField(TEXT("fogB"), S.FogB);
	Request->SetNumberField(TEXT("fogDensity"), S.FogDensity);
	int32 Preview=0;
	if (const auto* GM=GetWorld()->GetAuthGameMode())
		for (const FName& Tag:GM->Tags)
			if (Tag.ToString().StartsWith(TEXT("TBPreview."))) Preview=FCString::Atoi(*Tag.ToString().Mid(10,1));
	Request->SetNumberField(TEXT("preview"),Preview);
	const bool Plain=Tags.Contains(TEXT("TB.FrostPlain"));
	Request->SetBoolField(TEXT("frostPlain"),Plain);
	float P[33];
	if (!ThreeBodyRuleQuery::Read(TEXT("sceneRuntime"),Request,P) || P[28]<=0.f)
	{
		UE_LOG(LogThreeBody,Warning,TEXT("Sky lighting profile unavailable: %d"),Idx);
		return;
	}
	auto& Frame=ThreeBodyScene::SkyFrames.FindOrAdd(this);
	// Keep the persistent map value layout stable when the lighting protocol grows.
	if (Frame.Current.Num()!=UE_ARRAY_COUNT(P))
	{
		Frame.Current.Init(0.f,UE_ARRAY_COUNT(P));
		Frame.Initialized=false;
	}
	auto& Orbit=ThreeBodyScene::Orbits.FindOrAdd(this);
	if (Frame.Initialized && AppliedSky==Sky && Orbit.Preview==Preview && Plain==Tags.Contains(TEXT("TB.FrostLit"))) return;
	if (Plain) Tags.AddUnique(TEXT("TB.FrostLit")); else Tags.Remove(TEXT("TB.FrostLit"));
	for (auto& Disk:Orbit.Disks) if (Disk.IsValid()) Disk->SetVisibility(false);
	Orbit.Preview=Preview;
	Orbit.Time=0;
	if (FillLight)
		if (auto* D=Cast<UDirectionalLightComponent>(FillLight->GetLightComponent()))
		{
			D->SetAtmosphereSunLightIndex(1);
			D->SetAtmosphereSunLight(Preview>=3);
			D->SetLightSourceAngle(Preview>=3 ? 1.18f : .53f);
			D->SetDynamicShadowDistanceMovableLight(5200.f);
			D->SetDynamicShadowCascades(1);
			D->SetCastShadows(Preview>=3);
		}
	AppliedSky=Sky;
	Frame.ProbeIn=0.f;
	// Rays and cast shadows change direction together, independent of the exposure fade.
	const FVector ToSun=ThreeBodyShadeSun(GetWorld(),Sky);
	if (SunLight)
	{
		SunLight->SetActorRotation((-ToSun).Rotation());
		if (auto* Sun=Cast<UDirectionalLightComponent>(SunLight->GetLightComponent()))
			Sun->SetLightSourceAngle(P[22]);
	}
	if (FillLight) FillLight->SetActorRotation(FVector(P[7],P[8],P[9]).Rotation());
	if (AtmosphereActor && AtmosphereActor->GetComponent())
		AtmosphereActor->GetComponent()->SetMieScatteringScale(P[23]);
	// Start from the last displayed values even on rapid GM changes.
	const TArray<float> From(Frame.Current), To(P,UE_ARRAY_COUNT(P));
	Frame.Seconds=0;
	Frame.Duration=P[28];
	Frame.Fade=[this, From, To](ThreeBodyScene::FSkyFrame& State,float Alpha)
	{
		auto& V=State.Current;
		for (int32 I=0;I<V.Num();++I) V[I]=FMath::Lerp(From[I],To[I],Alpha);
		const FLinearColor Key(V[3],V[4],V[5]);
		if (SunLight && SunLight->GetLightComponent())
		{
			SunLight->GetLightComponent()->SetLightColor(Key);
			SunLight->GetLightComponent()->SetIntensity(V[6]);
		}
		if (FillLight && FillLight->GetLightComponent())
		{
			FillLight->GetLightComponent()->SetLightColor(FLinearColor(V[10],V[11],V[12]));
			FillLight->GetLightComponent()->SetIntensity(V[13]);
		}
		if (SkyLightActor && SkyLightActor->GetLightComponent())
		{
			SkyLightActor->GetLightComponent()->SetLightColor(FLinearColor(V[14],V[15],V[16]));
			SkyLightActor->GetLightComponent()->SetIntensity(V[17]);
		}
		if (FogActor && FogActor->GetComponent())
		{
			auto* Fog=FogActor->GetComponent();
			Fog->SetFogDensity(V[21]);
			Fog->SetFogInscatteringColor(FLinearColor(V[18],V[19],V[20]));
			Fog->SetDirectionalInscatteringColor(Key*V[24]);
			Fog->SetDirectionalInscatteringExponent(8.f);
			Fog->SetDirectionalInscatteringStartDistance(V[25]);
		}
		if (auto* Grade=State.Grade.Get())
		{
			Grade->Settings.BloomIntensity=V[26];
			Grade->Settings.AutoExposureBias=V[27];
			Grade->Settings.ColorGainShadows=FVector4(V[29],V[30],V[31],1.f);
			Grade->Settings.ColorSaturationShadows=FVector4(1.f,1.f,1.f,V[32]);
		}
	};
	if (!Frame.Initialized)
	{
		Frame.Fade(Frame,1.f);
		Frame.Fade=nullptr;
		Frame.Initialized=true;
	}
	UE_LOG(LogThreeBody,Log,TEXT("P3 sky=%s sun=%.2f disk=%.2f fog=%.4f transition=%.2f"),S.Label,P[6],P[22],P[21],Frame.Duration);
}

// ============================================================================
// 12. 逐帧表现更新与状态查询
// ============================================================================

void AThreeBodyWorldDirector::RegisterPlainSurface(UMaterialInstanceDynamic* Surface)
{
	if (!Surface) return;
	PlainSurfaces.AddUnique(Surface);
	Surface->SetScalarParameterValue(TEXT("PlainMelt"),PlainMelt);
}

void AThreeBodyWorldDirector::UpdateVisuals(float Time, float DeltaTime, EThreeBodySky Sky, const FVector& FocusCm, float Thaw)
{
	
	if (SunLight && Sky == EThreeBodySky::Heat)
	{
		const FRotator SunRotation = (-ThreeBodyShadeSun(GetWorld(), Sky)).Rotation();
		if (!SunLight->GetActorRotation().Equals(SunRotation, .04f)) SunLight->SetActorRotation(SunRotation);
	}
	// Hysteresis keeps the exposure transition from restarting at the edge of B.
	// Visual blend only. Keep updating off camera to avoid a reset at the corridor edge.
	const float TargetMelt = Sky==EThreeBodySky::Heat ? 1.f : Sky==EThreeBodySky::Blue ? .42f : 0.f;
	const float NextMelt = FMath::FInterpConstantTo(PlainMelt,TargetMelt,DeltaTime,TargetMelt>PlainMelt ? .11f : .068f);
	if (NextMelt!=PlainMelt)
	{
		PlainMelt=NextMelt;
		for (UMaterialInstanceDynamic* Surface : PlainSurfaces)
			if (IsValid(Surface)) Surface->SetScalarParameterValue(TEXT("PlainMelt"),PlainMelt);
	}
	const bool InPlain=Tags.Contains(TEXT("TB.FrostPlain"));
	const bool WantPlain=ThreeBodyYanyunArt::PlainDistance(FocusCm.X*.01,FocusCm.Y*.01)<(InPlain?108.:93.);
	if (WantPlain!=InPlain)
	{
		if (WantPlain) Tags.AddUnique(TEXT("TB.FrostPlain")); else Tags.Remove(TEXT("TB.FrostPlain"));
		ApplySky(Sky);
	}
	if (auto* F=ThreeBodyScene::FrostSkies.Find(this); F && F->Dome.IsValid() && F->Material.IsValid())
	{
		const auto* O=ThreeBodyScene::Orbits.Find(this);
		const bool Dark=Sky==EThreeBodySky::Night;
		const bool Show=WantPlain && (!O || !O->Preview) && (Dark || Sky==EThreeBodySky::Dusk);
		F->Coverage=FMath::FInterpConstantTo(F->Coverage,Show?1.f:0.f,DeltaTime,.65f);
		F->Night=FMath::FInterpConstantTo(F->Night,Dark?1.f:0.f,DeltaTime,.63f);
		F->Dome->SetVisibility(F->Coverage>0.f);
		if (F->Coverage>0.f)
		{
			F->Material->SetScalarParameterValue(TEXT("Coverage"),F->Coverage);
			F->Material->SetScalarParameterValue(TEXT("Night"),F->Night);
		}
	}
	if (auto* Frame=ThreeBodyScene::SkyFrames.Find(this))
	{
		if (Frame->Fade)
		{
			Frame->Seconds+=DeltaTime;
			Frame->Fade(*Frame,FMath::SmoothStep(0.f,Frame->Duration,Frame->Seconds));
			if (Frame->Seconds>=Frame->Duration) Frame->Fade=nullptr;
		}
		if (auto* Orbit=ThreeBodyScene::Orbits.Find(this); Orbit && Orbit->Preview)
		{
			Orbit->Time+=DeltaTime;
			if (auto* PC=GetWorld()->GetFirstPlayerController();PC && PC->PlayerCameraManager)
			{
				const FVector Eye=PC->PlayerCameraManager->GetCameraLocation();
				const bool Stars=Orbit->Preview==2;
				const int32 Count=Stars ? 3 : Orbit->Preview==4 ? 1 : 0;
				for (int32 I=0;I<Count;++I)
				{
					auto* Disk=Orbit->Disks[I].Get();
					if (!Disk)
					{
						auto* M=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Chaoge/Fire/M_P3Celestial.M_P3Celestial"));
						if (!M) break;
						Disk=NewObject<UMaterialBillboardComponent>(this);
						Disk->SetMobility(EComponentMobility::Movable);
						Disk->SetCanEverAffectNavigation(false);
						Disk->SetCollisionEnabled(ECollisionEnabled::NoCollision);
						Disk->SetCastShadow(false);
						Disk->AddElement(UMaterialInstanceDynamic::Create(M,Disk),nullptr,false,6800.f,6800.f,nullptr);
						Disk->RegisterComponent();
						Orbit->Disks[I]=Disk;
					}
					const float T=Orbit->Time;
					const FVector Direction=Stars ? FRotator(32.+I*6.+FMath::Sin(.13*T+I)*2.,-42.+I*14.+T*.48,0).Vector() : FVector(-.034,-.656,.755).GetSafeNormal();
					Disk->SetWorldLocation(Eye+Direction*180000.);
					Disk->SetWorldScale3D(FVector::OneVector);
					if (auto* Mat=Cast<UMaterialInstanceDynamic>(Disk->GetMaterial(0)))
						{
						Mat->SetScalarParameterValue(TEXT("Radius"),Stars?.18f+.04f*I:1.15f);
						Mat->SetVectorParameterValue(TEXT("Radiance"),Stars ? FLinearColor(2.7f,4.f,6.f)*(.84f+.16f*FMath::Sin(T*2+I)) : FLinearColor(48.f,21.f,7.f)*FMath::SmoothStep(2.f,7.f,T));
					}
					Disk->SetVisibility(true);
				}
			}
		}
		Frame->ProbeIn-=DeltaTime;
		if (Frame->ProbeIn<=0.f)
		{
			Frame->ProbeIn=.25f;
			const FVector SunDir=SunLight ? -SunLight->GetActorForwardVector() : FVector::UpVector;
			for (int32 I=0;I<2;++I)
			{
				auto& Probe=Frame->Probe[I];
				const FVector Feet=FigureGroundCm(I==0 ? EThreeBodyFigure::Wenwang : EThreeBodyFigure::Follower);
				const FVector FacePoint=Feet+FVector(0,0,155);
				Probe.SunYaw=SunDir.Rotation().Yaw;
				Probe.Exposed=Sky==EThreeBodySky::Heat && FVector::DistSquared(Feet,FocusCm)<FMath::Square(4000.)
					&& !GetWorld()->LineTraceTestByChannel(FacePoint,FacePoint+SunDir*65000.,ECC_Visibility);
				if (!Probe.Exposed && Sky==EThreeBodySky::Heat && FillLight && FVector::DistSquared(Feet,FocusCm)<FMath::Square(4000.))
				{
					const auto* Orbit=ThreeBodyScene::Orbits.Find(this);
					if (Orbit && Orbit->Preview>=3)
					{
						const FVector Alt=-FillLight->GetActorForwardVector();
						Probe.Exposed=!GetWorld()->LineTraceTestByChannel(FacePoint,FacePoint+Alt*65000.,ECC_Visibility);
						if (Probe.Exposed) Probe.SunYaw=Alt.Rotation().Yaw;
					}
				}
				double Nearest=FMath::Square(780.);
				Probe.NearFire=false;
				for (int32 J=0;J<FireVisuals.Num();++J)
				{
					if (!IsFireLit(J)) continue;
					const FVector Flame=FireLocationCm(J);
					const double D2=FVector::DistSquared(Feet,Flame);
					if (D2>=Nearest) continue;
					Nearest=D2;
					Probe.NearFire=true;
					Probe.Fire=Flame;
					Probe.FireYaw=(Flame-Feet).Rotation().Yaw;
				}
			}
		}
	}
	{
		using namespace ThreeBodyWorldData;
		auto* PC=GetWorld()->GetFirstPlayerController();
		APawn* Pawn=PC ? PC->GetPawn() : nullptr;
		if (Pawn && PC->PlayerCameraManager)
		{
			auto& Pool=ThreeBodyScene::AirPools.FindOrAdd(this);
			auto* SkyFrame=ThreeBodyScene::SkyFrames.Find(this);
			const FVector Camera=PC->PlayerCameraManager->GetCameraLocation();
			const FVector Ahead=PC->PlayerCameraManager->GetCameraRotation().Vector().GetSafeNormal2D();
			auto Water=[](const FVector& P)
			{
				const float X=P.X*.01f, Z=P.Y*.01f;
				return (P.Z<HotWater.Y*100+8 && ThreeBody::LakeQ(HotWater,X,Z)<1.02f)
					|| (P.Z<SoakWater.Y*100+8 && ThreeBody::LakeQ(SoakWater,X,Z)<1.02f);
			};
			if (SkyFrame && SkyFrame->ProbeIn==.25f)
			{
				auto Input=ThreeBodyScene::Request(TEXT("air"));
				if (const auto* Orbit=ThreeBodyScene::Orbits.Find(this)) Input->SetNumberField(TEXT("preview"),Orbit->Preview);
				Input->SetNumberField(TEXT("index"),static_cast<int32>(Sky));
				Input->SetNumberField(TEXT("elapsed"),Time);
				Input->SetNumberField(TEXT("speed"),Pawn->GetVelocity().Size2D());
				Input->SetBoolField(TEXT("frostPlain"),WantPlain);
				Input->SetBoolField(TEXT("immersed"),Water(Camera)||Water(Pawn->GetActorLocation()));
				if (!ThreeBodyRuleQuery::Read(TEXT("sceneRuntime"),Input,Pool.Targets)) FMemory::Memzero(Pool.Targets);
				if (!Pool.Body.IsValid() && Pool.Targets[0]>0)
				{
					TInlineComponentArray<USkeletalMeshComponent*> Parts(Pawn);
					for (auto* Part:Parts)
						if (Part->GetName().Contains(TEXT("HeroNext")) && Part->GetName().Contains(TEXT("Body")) && Part->DoesSocketExist(TEXT("head")))
						{ Pool.Body=Part; break; }
				}
			}
			const float Prior=Pool.BreathPhase;
			Pool.BreathPhase=FMath::Frac(Prior+DeltaTime*Pool.Targets[1]);
			for (int32 I=1;I<6;++I)
			{
				const bool FrostAir=WantPlain && (Sky==EThreeBodySky::Dusk || Sky==EThreeBodySky::Night);
				auto& Slot=Pool.Slots[I];
				const bool Vapor=I<2, Heat=I>=4;
				const float Strength=Pool.Targets[Vapor?0:Heat?3:2];
				auto* Card=Slot.Card.Get();
				if (!Vapor && !Heat && Card && Card->ComponentHasTag(TEXT("FrostDust"))!=FrostAir)
				{
					Card->DestroyComponent();
					Slot=ThreeBodyScene::FAirSprite();
					Card=nullptr;
				}
				const float Life=Vapor ? 1.62f : Heat ? (I%2 ? 5.1f : 6.2f) : (I%2 ? 3.5f : 4.35f);
				
				if (!Vapor && Slot.Placed && SkyFrame && SkyFrame->ProbeIn==.25f)
				{
					if (FVector::DistSquared(Pawn->GetActorLocation(),Slot.Origin)>FMath::Square(2500.))
						Slot.Age=1.f;
					if (Heat && SunLight && GetWorld()->LineTraceTestByChannel(Slot.Origin,Slot.Origin-SunLight->GetActorForwardVector()*65000.,ECC_Visibility))
						Slot.Placed=false;
				}
				const bool Spawn=Vapor ? (Pool.Body.IsValid() && Pool.BreathPhase<Prior) : Slot.Age>=1.f;
				if (Strength<=0.f)
				{
					if (Card && Card->IsVisible()) Card->SetVisibility(false);
					Slot.Placed=false;
					Slot.Age=1.f;
					continue;
				}
				if (Spawn)
				{
					Slot.Age=0;
					if (Vapor)
					{
						Slot.Forward=Pawn->GetActorForwardVector();
						Slot.Origin=Pool.Body->GetSocketLocation(TEXT("head"))+Slot.Forward*10.+FVector(0,0,-3.5);
						Slot.Placed=true;
					}
					else
					{
						const FVector Side=FVector::CrossProduct(FVector::UpVector,Ahead);
						FVector P=Pawn->GetActorLocation()+Ahead*(I%2 ? 1670. : 820.)+Side*((I%2 ? -285. : 195.)+155.*FMath::Sin(Time*.42f+I));
						P.Z=ThreeBody::TerrainHeightM(P.X*.01f,P.Y*.01f)*100.;
						Slot.Origin=P+FVector(0,0,Heat?54.:31.);
						Slot.Placed=!Water(P) && (!Heat || (SunLight && !GetWorld()->LineTraceTestByChannel(Slot.Origin,Slot.Origin-SunLight->GetActorForwardVector()*65000.,ECC_Visibility)));
					}
				}
				Slot.Age=FMath::Min(1.f,Slot.Age+DeltaTime/Life);
				if (!Slot.Placed || Slot.Age>=1.f)
				{
					if (Card && Card->IsVisible()) Card->SetVisibility(false);
					continue;
				}
				if (!Card)
				{
					const TCHAR* Asset=Vapor ? TEXT("/Game/Chaoge/Fire/M_P3Vapor.M_P3Vapor") : Heat ?
						TEXT("/Game/Vefects/Free_Fire/Shared/Materials/MI_VFX_HeatDistortion_Light.MI_VFX_HeatDistortion_Light") : FrostAir ? TEXT("/Game/Chaoge/SurfaceNext/Materials/M_FrostSpindrift.M_FrostSpindrift") : TEXT("/Game/Chaoge/Fire/M_P3Drift.M_P3Drift");
					auto* Base=LoadObject<UMaterialInterface>(nullptr,Asset);
					if (!Base) { Slot.Placed=false; continue; }
					Card=NewObject<UMaterialBillboardComponent>(this);
					if (!Vapor && !Heat && FrostAir) Card->ComponentTags.Add(TEXT("FrostDust"));
					Card->SetMobility(EComponentMobility::Movable);
					Card->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					Card->SetCastShadow(false);
					Card->SetCanEverAffectNavigation(false);
					auto* Mat=UMaterialInstanceDynamic::Create(Base,Card);
					Card->AddElement(Mat,nullptr,false,Vapor?26.f:Heat?100.f:67.f,Vapor?37.f:Heat?370.f:300.f,nullptr);
					Card->RegisterComponent();
					Slot.Card=Card;
					Slot.Material=Mat;
				}
				const float T=Slot.Age;
				FVector Point=Slot.Origin;
				float MouthVisibility=1.f;
				if (Vapor)
				{
					if (!Pool.Body.IsValid()) { Card->SetVisibility(false); Slot.Placed=false; continue; }
					const FVector Head=Pool.Body->GetSocketLocation(TEXT("head"));
					// Keep the source at the mouth during emission, release into world space on the exhale.
					if (T<.42f)
					{
						Slot.Forward=Pawn->GetActorForwardVector();
						Slot.Origin=Head+Slot.Forward*10.+FVector(0,0,-3.5);
					}
					Point=Slot.Origin+Slot.Forward*21.+FVector(0,0,6.);
					// The projected jet collapses into a bright spot along its axis.
					// Fade only on the occipital side, using the actual camera ray.
					const double Facing=FVector::DotProduct((Camera-Head).GetSafeNormal(),Slot.Forward);
					MouthVisibility=FMath::SmoothStep(-.91,-.55,Facing);
					// A moving head can overtake the world-space card after release.
					const double Clearance=FVector::DotProduct(Point-Head,Slot.Forward);
					if (Clearance<=12.) { Slot.Placed=false; Card->SetVisibility(false); continue; }
					MouthVisibility*=FMath::SmoothStep(12.,30.,Clearance);
					const FRotationMatrix View(PC->PlayerCameraManager->GetCameraRotation());
					Slot.Material->SetVectorParameterValue(TEXT("Axis"),FLinearColor(
						FVector::DotProduct(Slot.Forward,View.GetUnitAxis(EAxis::Y)),
						FVector::DotProduct(Slot.Forward,View.GetUnitAxis(EAxis::Z)),
						View.GetUnitAxis(EAxis::Z).Z,1));
				}
				else if (!Heat)
				{
					Point+=FVector(370.,115.,7.)*(T-.5f);
					if (FrostAir) Point.Z=ThreeBody::TerrainHeightM(Point.X*.01,Point.Y*.01)*100.+18.+8.*T;
				}
				Card->SetWorldLocation(Point);
				if (!Card->IsVisible()) Card->SetVisibility(true);
				const float Weight=FMath::SmoothStep(0.f,.18f,T)*(1.f-FMath::SmoothStep(.27f,1.f,T));
				auto* MID=Slot.Material.Get();
				MID->SetScalarParameterValue(Heat?TEXT("Heat_Intensity"):TEXT("Density"),Strength*(Vapor?MouthVisibility*FMath::SmoothStep(0.f,.10f,T)*(1.f-FMath::SmoothStep(.39f,.97f,T)):Weight));
				if (Heat) MID->SetScalarParameterValue(TEXT("DepthFade"),48.f);
				else MID->SetScalarParameterValue(TEXT("Age"),T);
			}
		}
	}
	FVector CamLocCm = FocusCm + FVector(-620.0f, -80.0f, 180.0f);
	bool bHasCamera = false;
	if (UWorld* World = GetWorld())
	{
		if (APlayerController* PC = World->GetFirstPlayerController())
		{
			if (PC->PlayerCameraManager)
			{
				CamLocCm = PC->PlayerCameraManager->GetCameraLocation();
				bHasCamera = true;
			}
		}
	}

	// 火焰、点光、余烬与火星共用低频包络，局部暖光随火势与阵风起伏、色温偏移
	for (FFireVisual& F : FireVisuals)
	{
		if (!F.bLit) continue;
		const float Fl = ThreeBodyDirectorPrivate::FireEnvelope(Time, F.Phase);
		const float Gust = ThreeBodyDirectorPrivate::FireGust(Time, F.Phase);
		const float Flick = FMath::Sin(Time * 5.3f + F.Phase * 1.7f);
		const float LightPulse = FMath::Clamp(0.90f + 0.28f * (Fl - 0.82f) + 0.065f * Gust + 0.035f * Flick, 0.66f, 1.12f);
		if (F.Light)
		{
			F.Light->SetIntensity(F.BaseIntensity * LightPulse);
			const float WarmShift = FMath::Clamp((LightPulse - 0.74f) * 1.5f, 0.0f, 1.0f);
			F.Light->SetLightColor(FLinearColor(1.0f, 0.30f + 0.085f * WarmShift, 0.050f + 0.045f * WarmShift));
			const float Lx = Gust * 2.4f + 1.2f * FMath::Sin(Time * 2.1f + F.Phase);
			const float Ly = -Gust * 1.6f + 1.0f * FMath::Cos(Time * 1.7f + F.Phase * 1.3f);
			const float Lz = F.SizeM * 45.0f + (Fl - 0.86f) * 10.0f + 1.6f * Flick;
			F.Light->SetRelativeLocation(FVector(Lx, Ly, Lz));
		}
		if (F.FlameOuter)
		{
			const float H = F.SizeM * 0.56f;
			F.FlameOuter->SetRelativeLocation(FVector(Gust * 2.0f, -Gust * 1.2f, 0.08f + H * 0.5f + (Fl - 0.90f) * 5.0f));
			F.FlameOuter->SetRelativeScale3D(FVector(F.SizeM * 0.30f * (0.94f + 0.09f * Fl), F.SizeM * 0.30f * (0.94f + 0.09f * Fl), F.SizeM * 0.56f * (0.88f + 0.22f * Fl)));
		}
		if (F.FlameCore)
		{
			F.FlameCore->SetRelativeLocation(FVector(0.05f - Gust * 1.5f, 0.02f + Gust * 1.0f, 0.10f + F.SizeM * 0.56f * 0.31f + (Fl - 0.90f) * 4.0f));
			F.FlameCore->SetRelativeScale3D(FVector(F.SizeM * 0.175f * (0.92f + 0.12f * Fl), F.SizeM * 0.175f * (0.92f + 0.12f * Fl), F.SizeM * 0.35f * (0.86f + 0.26f * Fl)));
		}
	}
	if (ThreeBodyDirectorPrivate::FDirectorExtras* Extras = ThreeBodyDirectorPrivate::FindExtras(this))
	{
		ThreeBodyDirectorPrivate::UpdateFireExtras(*Extras, Time, DeltaTime, CamLocCm, bHasCamera);
		ThreeBodyDirectorPrivate::UpdateFigureRigs(*Extras, Time);
	}
	ThreeBodyFollower::UpdateFollower(this, DeltaTime);
	ThreeBodyWenwang::UpdateWenwang(this, Time, DeltaTime);
	ThreeBodyFabPass01::Tick(this, Time, DeltaTime, FocusCm);
	ThreeBodyGuardPass01::Tick(this, Time, DeltaTime, FocusCm);
	ThreeBodyDarkRuinsPass01::Tick(this, Time, DeltaTime, FocusCm);
	const float SnowBounce = (1.f-PlainMelt)*(1.f-FMath::SmoothStep(52.f,99.f,float(ThreeBodyYanyunArt::PlainDistance(FocusCm.X*.01,FocusCm.Y*.01))));
    ThreeBodyPortraitLight::Tick(this, Time, DeltaTime, FocusCm, SnowBounce);

	// 巨摆：13 座共用同一相位 angle = sin(t * 0.784) * 0.197；同时记录前后两帧球心用于扫掠碰撞
	const float AngleRad = ThreeBodyRuleQuery::ReadSwingClock(Time, 3);
	for (int S=0; S<UE_ARRAY_COUNT(HaulGroups); ++S)
	{
		auto& Team=HaulGroups[S];
		if (Team.Owner.Get()!=this || !Team.Bounce.IsValid()) continue;
		const FVector Source=Team.Bounce->GetComponentLocation();
		const double D=FMath::Min(FVector::Distance(CamLocCm,Source),FVector::Distance(FocusCm,Source));
		Team.Bounce->SetVisibility(D<4200.);
		if(D<4200.) Team.Bounce->SetIntensity(3850.f*(1.f-FMath::SmoothStep(3000.f,4200.f,float(D))));
		if(!Team.Rope[0].IsValid())continue;
		bool UpdateLine=Team.Exit.IsZero();
		for(auto& Weak:Team.People)
		{
			if(auto* Member=Weak.Get())
			{
				UpdateLine|=Member->WasRecentlyRendered(.55f);
				if(Member->VisibilityBasedAnimTickOption==EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones)
				{
					UpdateLine=true;
					const auto Finger=Member->GetSocketLocation(TEXT("middle_01_l"));
					if(FMath::Abs(Finger.X-Member->GetComponentLocation().X-30.)<8.)
						Member->VisibilityBasedAnimTickOption=EVisibilityBasedAnimTickOption::AlwaysTickPose;
				}
			}
		}
		if(!UpdateLine)continue;
		auto Span=[](UStaticMeshComponent* Link,const FVector& A,const FVector& B)
		{
			if(!Link || !Link->GetStaticMesh())return;
			const FVector V=B-A;
			const double Len=V.Size();
			if(Link->IsVisible()!=(Len>1.))Link->SetVisibility(Len>1.);
			if(Len<=1.)return;
			const auto Bounds=Link->GetStaticMesh()->GetBounds();
			const double Scale=(Len+3.)/FMath::Max(1.,2.*Bounds.BoxExtent.Z);
			const FQuat Q=FRotationMatrix::MakeFromZ(V).ToQuat();
			const FVector Origin=(A+B)*.5-Q.RotateVector(FVector(0,0,Bounds.Origin.Z*Scale));
			Link->SetWorldTransform(FTransform(Q,Origin,FVector(.49,.49,Scale)));
		};
		const FVector StartPos=Team.Rope[0]->GetComponentLocation();
		if(Team.Exit.IsZero())Team.Exit=StartPos;
		FVector Start=Team.Exit;
		for(int J=0;J<4;++J)
		{
			auto* Body=Team.People[J].Get();
			if(!Body)break;
			// Both hands stay on the same side of the torso. Never average a
			// releasing hand with the other worker's grip across the body.
			const auto Palm=[&](FName Base,FName Tip,double Reach)
			{
				const FVector Origin=Body->GetComponentLocation();
				const FVector P=(Body->GetSocketLocation(Base)+Body->GetSocketLocation(Tip))*.5;
				if(FMath::Abs(P.X-Team.Exit.X)>6. ||
					FMath::Abs(P.Y-Origin.Y)>70. || P.Z<Origin.Z+78. || P.Z>Origin.Z+142.)
					return FVector(Team.Exit.X,Origin.Y-Reach,Origin.Z+114.-Reach*.11);
				return P;
			};
			const FVector Front=Palm(TEXT("middle_01_l"),TEXT("middle_03_l"),43.);
			const FVector Back=Palm(TEXT("middle_01_r"),TEXT("middle_03_r"),15.);
			Span(Team.Rope[J].Get(),Start,Front);
			Span(Team.BetweenHands[J].Get(),Front,Back);
			Start=Back;
		}
		Span(Team.Rope[4].Get(),Start,Team.Anchor);
	}
	const FRotator SwingRot(FMath::RadiansToDegrees(AngleRad), 0.0f, 0.0f);
	const FQuat SwingQuat = SwingRot.Quaternion();
	for (FPendulumVisual& P : PendulumVisuals)
	{
		if (P.SwingRoot) P.SwingRoot->SetRelativeRotation(SwingRot);
		const FVector Offset = SwingQuat.RotateVector(FVector(0.0f, 0.0f, P.BobLocalZcm));
		P.PrevBobCm = P.CurrBobCm;
		P.CurrBobCm = P.PivotCm + Offset;
	}

	// 旗帜轻摆
	for (FBannerVisual& B : BannerVisuals)
	{
		if (!B.Cloth) continue;
		const FRotator Wave(FMath::Sin(Time * 1.4f + B.Phase * 1.7f) * 2.0f, FMath::Sin(Time * 1.85f + B.Phase) * 9.0f, 0.0f);
		B.Cloth->SetRelativeRotation(B.BaseRot + Wave);
	}

	// 水面颜色随天象变化；浸泡湖随解冻从冰蓝变为开放青绿，浮冰相应隐去
	const int32 SkyIdx = FMath::Clamp(static_cast<int32>(Sky), 0, ThreeBodyWorldData::NumSkies - 1);
	float Tint = 1.0f;
	if (SkyIdx == 1) Tint = 0.42f;
	else if (SkyIdx == 2) Tint = 0.96f;
	else if (SkyIdx == 3) Tint = 0.88f;
	const float T = FMath::Clamp(Thaw, 0.0f, 1.0f);
	if (HotWaterMID)
	{
		FLinearColor C = ThreeBody::FromHex(0x1F4D60);
		HotWaterMID->SetVectorParameterValue(FName(TEXT("Color")), FLinearColor(C.R * Tint, C.G * Tint, C.B * Tint, 1.0f));
	}
	if (SoakWaterMID)
	{
		const FLinearColor Ice = ThreeBody::FromHex(0x2B5870);
		const FLinearColor Open = ThreeBody::FromHex(0x235E68);
		FLinearColor C = FMath::Lerp(Ice, Open, T);
		SoakWaterMID->SetVectorParameterValue(FName(TEXT("Color")), FLinearColor(C.R * Tint, C.G * Tint, C.B * Tint, 1.0f));
	}
	if (LastThaw == T) return;
	auto ThawRequest=MakeShared<FJsonObject>();
	ThawRequest->SetStringField(TEXT("mode"),TEXT("thaw"));
	ThawRequest->SetNumberField(TEXT("progress"),T);
	FString State;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("director"),ThawRequest,State)
		|| (State!=TEXT("frozen") && State!=TEXT("drift") && State!=TEXT("clear"))) return;
	if (auto* Ice=FloeMeshes[1])
	{
		const bool Frozen=State==TEXT("frozen");
		Ice->SetVisibility(Frozen);
		const auto Mode=Frozen ? ECollisionEnabled::QueryOnly : ECollisionEnabled::NoCollision;
		if(Ice->GetCollisionEnabled()!=Mode) Ice->SetCollisionEnabled(Mode);
	}
	if (FloeMeshes[3]) FloeMeshes[3]->SetVisibility(State!=TEXT("clear"));
	LastThaw = T;
}

void AThreeBodyWorldDirector::SetFireLit(int32 FireIndex, bool bLit)
{
	if (!FireVisuals.IsValidIndex(FireIndex)) return;
	FFireVisual& V = FireVisuals[FireIndex];
	V.bLit = bLit;
	if (V.FlameOuter) V.FlameOuter->SetVisibility(bLit);
	if (V.FlameCore) V.FlameCore->SetVisibility(bLit);
	if (V.Light) V.Light->SetIntensity(bLit ? V.BaseIntensity : 0.0f);
	ThreeBodyDirectorPrivate::SetFireEmberVisible(this, FireIndex, bLit);
	ThreeBodyFabPass01::OnFireLit(this, FireIndex, bLit);
}

bool AThreeBodyWorldDirector::IsFireLit(int32 FireIndex) const
{
	return FireVisuals.IsValidIndex(FireIndex) && FireVisuals[FireIndex].bLit;
}

void AThreeBodyWorldDirector::SetTransportRouteVisible(bool bVisible)
{
	if (TransportRouteMesh) TransportRouteMesh->SetVisibility(bVisible);
}

FVector AThreeBodyWorldDirector::FireLocationCm(int32 Index) const
{
	if (FireVisuals.IsValidIndex(Index) && FireVisuals[Index].Root)
	{
		return FireVisuals[Index].Root->GetComponentLocation();
	}
	return FVector::ZeroVector;
}

FVector AThreeBodyWorldDirector::SpawnGroundCm(int32 RegionIndex) const
{
	const int32 I = FMath::Clamp(RegionIndex, 0, ThreeBodyWorldData::NumRegions - 1);
	const float X = ThreeBodyWorldData::Spawns[I].X, Z = ThreeBodyWorldData::Spawns[I].Z;
	return FVector(X * 100.0f, Z * 100.0f, ThreeBody::TerrainHeightM(X, Z) * 100.0f);
}

FVector AThreeBodyWorldDirector::FollowerHGroundCm() const
{
	const float X = ThreeBodyWorldData::FollowerH.X, Z = ThreeBodyWorldData::FollowerH.Z;
	return FVector(X * 100.0f, Z * 100.0f, ThreeBody::TerrainHeightM(X, Z) * 100.0f);
}

FVector AThreeBodyWorldDirector::StarPlatformCenterCm() const
{
	return FVector(224.0f * 100.0f, -110.0f * 100.0f, (ThreeBody::TerrainHeightM(224.0f, -110.0f) + 0.52f) * 100.0f);
}

FVector AThreeBodyWorldDirector::PendulumPivotCm(int32 Index) const
{
	return PendulumVisuals.IsValidIndex(Index) ? PendulumVisuals[Index].PivotCm : FVector::ZeroVector;
}

FVector AThreeBodyWorldDirector::PendulumBobCm(int32 Index) const
{
	return PendulumVisuals.IsValidIndex(Index) ? PendulumVisuals[Index].CurrBobCm : FVector::ZeroVector;
}

FVector AThreeBodyWorldDirector::PendulumPrevBobCm(int32 Index) const
{
	return PendulumVisuals.IsValidIndex(Index) ? PendulumVisuals[Index].PrevBobCm : FVector::ZeroVector;
}

float AThreeBodyWorldDirector::PendulumBobRadiusCm(int32 Index) const
{
	return PendulumVisuals.IsValidIndex(Index) ? PendulumVisuals[Index].BobRadiusCm : 100.0f;
}

void AThreeBodyWorldDirector::PortalLocalMeters(const FVector& WorldCm, float& OutForwardM, float& OutLateralM) const
{
	const float Dx = WorldCm.X * 0.01f - ThreeBodyWorldData::PortalX;
	const float Dz = WorldCm.Y * 0.01f - ThreeBodyWorldData::PortalZ;
	const float OutX = ThreeBodyWorldData::PortalNormalX, OutZ = ThreeBodyWorldData::PortalNormalZ;
	const float LatX = OutZ, LatZ = -OutX;
	OutForwardM = Dx * OutX + Dz * OutZ;
	OutLateralM = Dx * LatX + Dz * LatZ;
}

void AThreeBodyWorldDirector::PlaceFigure(EThreeBodyFigure Which, const FVector& GroundCm, float YawDeg)
{
	const int32 I = static_cast<int32>(Which);
	if (FigureRoots.IsValidIndex(I) && FigureRoots[I])
	{
		FigureRoots[I]->SetWorldLocation(GroundCm);
		FigureRoots[I]->SetWorldRotation(FRotator(0.0f, YawDeg, 0.0f));
	}
}

FVector AThreeBodyWorldDirector::FigureGroundCm(EThreeBodyFigure Which) const
{
	const int32 I = static_cast<int32>(Which);
	if (FigureRoots.IsValidIndex(I) && FigureRoots[I])
	{
		return FigureRoots[I]->GetComponentLocation();
	}
	return FVector::ZeroVector;
}
