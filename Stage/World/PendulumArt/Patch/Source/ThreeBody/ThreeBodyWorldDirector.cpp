#include "ThreeBodyWorldDirector.h"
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
#include "ThreeBodyWorldDirectorPrivate.inl"
#include "ThreeBodyWorldDirectorFollower.inl"
#include "ThreeBodyFabPass01.inl"
#include "ThreeBodyGuardPass01.inl"
#include "ThreeBodyDarkRuinsPass01.inl"
#include "ThreeBodyPortraitLight.inl"
#include "ThreeBodyPendulumArt.inl"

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
	bWorldBuilt = false;
	ThreeBodyFabPass01::ResetDirector(this);
	ThreeBodyGuardPass01::ResetDirector(this);
	ThreeBodyDarkRuinsPass01::ResetDirector(this);
	ThreeBodyDirectorPrivate::ResetExtras(this);
	ThreeBodyFollower::ResetFollower(this);
	ThreeBodyPortraitLight::ResetDirector(this);
	ThreeBodyPendulumArt::ResetDirector(this);
	SetActorLocation(FVector::ZeroVector);
	EnsureEngineAssets();
	if (!SceneRoot || !CubeMesh || !SphereMesh || !CylinderMesh || !ConeMesh)
	{
		UE_LOG(LogThreeBody, Error, TEXT("基础内置网格缺失，无法搭建朝歌世界。"));
		return;
	}

	BuildTerrain();
	BuildLandscapeDetail();
	BuildApron();
	BuildWater();
	BuildPyramidAndGate();
	BuildLandmarksAndProps();
	BuildRoutes();
	BuildPendulums();
	BuildFires();
	BuildPickups();
	BuildFigures();
	BuildSkyActors();
	ThreeBodyFabPass01::Build(this);
	ThreeBodyGuardPass01::Build(this);
	ThreeBodyDarkRuinsPass01::Build(this);
	ThreeBodyPortraitLight::Build(this);
	ApplySky(EThreeBodySky::Dusk);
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

void AThreeBodyWorldDirector::BuildTerrain()
{
	using namespace ThreeBodyWorldData;
	const int32 CellsX = TerrainCols - 1;
	const int32 CellsZ = TerrainRows - 1;
	auto HAt = [](int32 Ix, int32 Iz) -> float
	{
		Ix = FMath::Clamp(Ix, 0, TerrainCols - 1);
		Iz = FMath::Clamp(Iz, 0, TerrainRows - 1);
		return TerrainHeights[Iz * TerrainCols + Ix];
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
					const float Y = TerrainHeights[Iz * TerrainCols + Ix];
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
			const uint32 Hex = (static_cast<uint32>(TerrainChunkColors[ColIndex]) << 16)
				| (static_cast<uint32>(TerrainChunkColors[ColIndex + 1]) << 8)
				| static_cast<uint32>(TerrainChunkColors[ColIndex + 2]);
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
			return TerrainHeights[Iz * TerrainCols + Ix];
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
		NewProcMesh(Verts, Tris, Normals, 0x666B75, false, false);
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
	using namespace ThreeBodyWorldData;

	auto BuildSurface = [this](const FWaterDef& W, const FColoredPoint* Outline, uint32 Hex, UMaterialInstanceDynamic*& OutMID) -> UProceduralMeshComponent*
	{
		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<int32> Tris;
		Verts.Add(FVector(W.X * 100.0f, W.Z * 100.0f, W.Y * 100.0f));
		for (int32 I = 0; I < LakeOutlineCount; ++I)
		{
			Verts.Add(FVector(Outline[I].X * 100.0f, Outline[I].Z * 100.0f, W.Y * 100.0f));
		}
		Normals.Init(FVector::UpVector, Verts.Num());
		for (int32 I = 0; I < LakeOutlineCount; ++I)
		{
			const int32 A = 1 + I;
			const int32 B = 1 + ((I + 1) % LakeOutlineCount);
			AddTopTri(Tris, Verts, 0, A, B);
		}
		UProceduralMeshComponent* PMC = NewProcMesh(Verts, Tris, Normals, Hex, false, false);
		OutMID = GetMaterialHex(Hex);
		return PMC;
	};
	BuildSurface(HotWater, LakeHotOutline, 0x1F4D60, HotWaterMID);
	BuildSurface(SoakWater, LakeSoakOutline, 0x2A5870, SoakWaterMID);

	const uint32 FloeHex[4] = { 0xEEF6FB, 0xD8E9F3, 0xE2EDF5, 0xE2EDF5 };
	for (int32 Cat = 0; Cat < 4; ++Cat)
	{
		FloeMeshes[Cat] = NewISM(SphereMesh, FloeHex[Cat], false);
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
		const FVector Scale(F.Diameter, F.Diameter, FMath::Max(0.06f, F.Height));
		ISM->AddInstance(FTransform(Rot, LocCm, Scale), false);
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
		if (Key == TEXT("gold")) continue;
		const float HalfW = Def.Width * 0.5f;
		uint32 Hex = Def.ColorHex;
		if (Key == TEXT("gold")) Hex = ColPathGold;
		else if (Key == TEXT("altLower")) Hex = 0x8FC7D4;
		else if (Key == TEXT("altRidge")) Hex = 0x8FA6B4;
		else if (Key == TEXT("altPatrol")) Hex = 0x96A6B2;
		else if (Def.bUnlockable) Hex = 0xEDE8D8;

		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<int32> Tris;
		for (int32 I = Def.FirstPoint; I < Def.FirstPoint + Def.NumPoints - 1; ++I)
		{
			const FColoredPoint& A = RoutePoints[I];
			const FColoredPoint& B = RoutePoints[I + 1];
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

void AThreeBodyWorldDirector::BuildLandmarksAndProps()
{
	using namespace ThreeBodyWorldData;

	// ---- 6.1 A/B 路线石堆路标：棱面风化石错缝垒叠与崩落碎石，替代规则三层光滑球 ----
	{
		ThreeBodyDirectorPrivate::FBuilder CairnMesh;
		FRandomStream CairnRng(0xCA1A5u);
		for (int32 RouteIdx : { 0, 2, 3 })
		{
			const FRouteDef& Rt = Routes[RouteIdx];
			const int32 End = (RouteIdx == 0) ? FMath::Min(24, Rt.NumPoints) : Rt.NumPoints;
			for (int32 J = 1; J < End; ++J)
			{
				const FColoredPoint& Prev = RoutePoints[Rt.FirstPoint + FMath::Max(0, J - 1)];
				const FColoredPoint& Cur = RoutePoints[Rt.FirstPoint + J];
				const FColoredPoint& Next = RoutePoints[Rt.FirstPoint + FMath::Min(Rt.NumPoints - 1, J + 1)];
				float Tx = Next.X - Prev.X, Tz = Next.Z - Prev.Z;
				const float TL = FMath::Sqrt(Tx * Tx + Tz * Tz);
				if (TL < 0.01f) continue;
				Tx /= TL; Tz /= TL;
				const float S = (J % 2 ? 1.0f : -1.0f) * 2.4f;
				const float Px = Cur.X - Tz * S, Pz = Cur.Z + Tx * S;
				const float Gy = ThreeBody::TerrainHeightM(Px, Pz);
				if (ThreeBody::LakeQMin(Px, Pz) < 1.22f && Gy < HotWater.Y + 0.3f) continue;
				if (ThreeBody::IsDeepWater(Px, Pz, Gy)) continue;
				const float Scale = CairnRng.FRandRange(0.92f, 1.08f);
				const float YawRad = CairnRng.FRandRange(0.0f, 2.0f * PI);
				ThreeBodyDirectorPrivate::BuildRouteCairn(CairnMesh, Px, Pz, YawRad, Scale, CairnRng);
			}
		}
		auto GetCairnMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };
		auto RegisterCairnMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };
		ThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, CairnMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetCairnMat, RegisterCairnMesh);
	}

	// ---- 6.2 B 枯树火场：弯曲分叉枯枝堆（沿地表贴地半埋，不再使用直圆柱“原木”）----
	{
		ThreeBodyDirectorPrivate::FBuilder BranchMesh;
		ThreeBodyDirectorPrivate::BuildDryBranchCluster(BranchMesh, -491.0f, 82.0f, 2.35f, 1.0f, 0x0B2F1E);
		auto GetBranchMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };
		auto RegisterBranchMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };
		ThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, BranchMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetBranchMat, RegisterBranchMesh);
	}

	// ---- 6.3 C 缩影岩：三块实际碰撞巨石（供换影射线遮挡）----
	{
		const float Gy = ThreeBody::TerrainHeightM(-297.0f, 149.0f);
		AddSphereM(SceneRoot, FVector(-298.5f, 149.0f, Gy + 3.3f), FVector(21.6f, 16.8f, 13.8f), FRotator(-8.6f, 28.6f, 2.9f), 0x747671, true, true);
		AddSphereM(SceneRoot, FVector(-291.6f, 151.8f, Gy + 1.0f), FVector(8.8f, 7.0f, 4.6f), FRotator(5.7f, 68.8f, 5.7f), 0x747671, true, true);
		AddSphereM(SceneRoot, FVector(-303.4f, 144.1f, Gy + 0.65f), FVector(7.6f, 6.0f, 3.4f), FRotator(0.0f, 120.3f, 0.0f), 0x6F716C, true, true);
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
			AddSphereM(SceneRoot, P, FVector(3.15f * Wobble, 2.75f * Wobble, 2.95f / Wobble), FRotator(0.0f, ArchYawDeg + K * 9.0f, 0.0f), (K % 2 ? 0x6D6F6C : 0x777873), true, true);
		}
		for (int32 S = -1; S <= 1; S += 2)
		{
			AddSphereM(SceneRoot, ArchPoint(S * 4.15f, 0.7f, 0.1f), FVector(3.7f, 3.1f, 3.2f), FRotator(0.0f, ArchYawDeg + S * 14.0f, 0.0f), 0x737572, true, true);
			AddSphereM(SceneRoot, ArchPoint(S * 4.65f, 1.9f, 0.5f), FVector(2.5f, 2.3f, 2.4f), FRotator(0.0f, ArchYawDeg - S * 20.0f, 0.0f), 0x6B6D6A, true, true);
			AddBoxM(SceneRoot, ArchPoint(S * 2.62f, 1.85f, -1.15f), FVector(0.34f, 0.10f, 0.22f), ColBrass, false, FRotator(0.0f, ArchYawDeg, 0.0f), false);
			AddBoxM(SceneRoot, ArchPoint(S * 2.10f, 3.90f, -1.02f), FVector(0.28f, 0.10f, 0.18f), ColBrass, false, FRotator(0.0f, ArchYawDeg, 0.0f), false);
		}

		// 皮帐（A 字双坡）
		const float TTheta = 0.62f;
		const float GyT = ThreeBody::TerrainHeightM(-69.0f, 12.0f);
		const float TCos = FMath::Cos(TTheta), TSin = FMath::Sin(TTheta);
		const float TYawDeg = -FMath::RadiansToDegrees(TTheta);
		auto TentPoint = [&](float Lx, float Ly, float Lz) -> FVector
		{
			return FVector(-69.0f + TCos * Lx + TSin * Lz, 12.0f - TSin * Lx + TCos * Lz, GyT + Ly);
		};
		AddBoxM(SceneRoot, TentPoint(0.0f, 1.42f, 0.80f), FVector(5.2f, 2.65f, 0.07f), 0x6A5240, false, FRotator(0.0f, TYawDeg, -43.0f), true);
		AddBoxM(SceneRoot, TentPoint(0.0f, 1.42f, -0.80f), FVector(5.2f, 2.65f, 0.07f), 0x735A47, false, FRotator(0.0f, TYawDeg, 43.0f), true);
		for (int32 Sx = -1; Sx <= 1; Sx += 2)
		{
			AddRodM(SceneRoot, TentPoint(Sx * 2.35f, 0.0f, 1.3f), TentPoint(Sx * 2.35f, 2.42f, 0.0f), 0.06f, ColWoodDark, false, true);
			AddRodM(SceneRoot, TentPoint(Sx * 2.35f, 0.0f, -1.3f), TentPoint(Sx * 2.35f, 2.42f, 0.0f), 0.06f, ColWoodDark, false, true);
		}
		AddRodM(SceneRoot, TentPoint(-2.48f, 2.42f, 0.0f), TentPoint(2.48f, 2.42f, 0.0f), 0.055f, ColWoodDark, false, true);

		// 木箱
		auto Crate = [&](float X, float Z, float Size, float YawRad)
		{
			const float G = ThreeBody::TerrainHeightM(X, Z);
			const float YawDeg = FMath::RadiansToDegrees(YawRad);
			AddBoxM(SceneRoot, FVector(X, Z, G + Size * 0.5f), FVector(Size, Size, Size), ColWoodDark, true, FRotator(0.0f, YawDeg, 0.0f));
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
		AddCylinderM(SceneRoot, FVector(224.0f, -110.0f, GyE + 0.09f), 11.0f, 0.86f, ColMasonry, true);
		AddRingM(SceneRoot, FVector(224.0f, -110.0f, GyE + 0.56f), 8.0f, 0.20f, 0.07f, ColBrass, 32);
		AddRingM(SceneRoot, FVector(224.0f, -110.0f, GyE + 0.55f), 3.3f, 0.16f, 0.06f, ColBrass, 24);

		for (int32 I = 0; I < NumStarSites; ++I)
		{
			const FStarSiteDef& S = StarSites[I];
			AddSphereM(SceneRoot, FVector(S.SteleX, S.SteleZ, S.SteleGround + 2.5f), FVector(3.70f, 2.60f, 6.20f), FRotator(FMath::RadiansToDegrees(S.Rot), 24.0f, 0.0f), 0x70727A, true, true);
			const float Dx = 224.0f - S.SteleX, Dz = -110.0f - S.SteleZ;
			const float DL = FMath::Sqrt(Dx * Dx + Dz * Dz);
			const float Nx = DL > 0.001f ? Dx / DL : 1.0f;
			const float Nz = DL > 0.001f ? Dz / DL : 0.0f;
			const float YawDisc = FMath::RadiansToDegrees(FMath::Atan2(Nz, Nx));
			const FVector DiskPos(S.DiskX, S.DiskZ, S.DiskY);
			const FVector HaloPos(S.DiskX - Nx * 0.07f, S.DiskZ - Nz * 0.07f, S.DiskY);
			AddCylinderM(SceneRoot, HaloPos, 1.08f, 0.05f, ColBrass, false, FRotator(90.0f, YawDisc, 0.0f), false);
			AddCylinderM(SceneRoot, DiskPos, 0.84f, 0.08f, 0xCDEBFF, false, FRotator(90.0f, YawDisc, 0.0f), false);
		}
		AddBoxM(SceneRoot, FVector(StarSites[0].SlabX, StarSites[0].SlabZ, StarSites[0].SlabGround + 0.46f), FVector(4.0f, 1.9f, 0.24f), ColMasonry, false, FRotator(0.0f, -17.2f, 5.0f));
		AddBoxM(SceneRoot, FVector(StarSites[0].SlabX, StarSites[0].SlabZ, StarSites[0].SlabGround + 0.62f), FVector(3.4f, 0.50f, 0.07f), ColBrass, false, FRotator(0.0f, -17.2f, 0.0f));
	}

	// ---- 6.6 H 干仓湖岸 ----
	{
		const float Hx = 533.0f, Hz = -272.0f;
		const float Gy = ThreeBody::TerrainHeightM(Hx, Hz);
		const float Sx = 1.22f, Sy = 1.26f, Sz = 1.22f;
		auto HallBlock = [&](float X, float Y, float Z, float A, float B, float D, uint32 Hex, bool bCollision) -> UStaticMeshComponent*
		{
			return AddBoxM(SceneRoot, FVector(Hx + X * Sx, Hz + Z * Sz, Gy + Y * Sy), FVector(A * Sx, D * Sz, B * Sy), Hex, bCollision, FRotator::ZeroRotator, true);
		};
		HallBlock(0.0f, -0.35f, 0.0f, 13.4f, 2.1f, 29.4f, ColMasonry, true);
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

		// 广场石台与铜环
		AddCylinderM(SceneRoot, FVector(512.0f, -272.0f, 15.86f), 11.0f, 0.84f, ColMasonry, true, FRotator::ZeroRotator, true);
		AddRingM(SceneRoot, FVector(512.0f, -272.0f, 16.30f), 8.9f, 0.16f, 0.06f, ColBrass, 32);
		// 湖岸宽石阶（6 级入水）
		const float StepBase = ThreeBody::TerrainHeightM(508.0f, -272.0f);
		for (int32 K = 0; K < 6; ++K)
		{
			AddBoxM(SceneRoot, FVector(509.0f - K * 2.05f, -272.0f, StepBase - K * 0.5f - 0.12f), FVector(2.45f, 10.4f, 0.56f), ColMasonry, true);
		}
		for (int32 S = -1; S <= 1; S += 2)
		{
			const float Bx = 511.8f, Bz = -272.0f + S * 5.6f;
			const float By = ThreeBody::TerrainHeightM(Bx, Bz);
			AddBoxM(SceneRoot, FVector(Bx, Bz, By + 0.65f), FVector(1.1f, 1.1f, 1.5f), ColMasonry, true);
			AddSphereM(SceneRoot, FVector(Bx, Bz, By + 1.5f), FVector(0.64f, 0.64f, 0.72f), FRotator::ZeroRotator, ColBrass, false);
		}
	}

	// ---- 6.7 立杆旗帜与巨摆塔身旗帜 ----
	{
		auto AddBanner = [this](const FVector& CenterM, const FVector& SizeM, uint32 Hex, float Phase, const FRotator& BaseRot)
		{
			UStaticMeshComponent* Cloth = AddBoxM(SceneRoot, CenterM, SizeM, Hex, false, BaseRot, true);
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
			AddCylinderM(SceneRoot, FVector(P.X, P.Z, P.Ground + P.H * 0.5f), 0.10f, P.H, ColWoodDark, false, FRotator::ZeroRotator, true);
			AddSphereM(SceneRoot, FVector(P.X, P.Z, P.Ground + P.H + 0.18f), FVector(0.34f, 0.34f, 0.34f), FRotator::ZeroRotator, ColBrass, false, true);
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

	// ---- 6.8 枯树（B 10.5 m 主树及荒原零星）：弯干、根盘与多级分叉合并为一个程序网格 ----
	{
		ThreeBodyDirectorPrivate::FBuilder TreeMesh;
		for (int32 I = 0; I < NumTrees; ++I)
		{
			const FTreeDef& T = Trees[I];
			const float R = T.TrunkRadius;
			// 保留原有主干碰撞体（位置、半径、高度与通道完全不变，仅隐藏其圆柱渲染）
			if (UStaticMeshComponent* TrunkCollision = AddCylinderM(SceneRoot, FVector(T.X, T.Z, T.Ground + T.H * 0.38f), R, T.H * 0.76f, ColBark, true))
			{
				TrunkCollision->SetVisibility(false);
				TrunkCollision->SetCastShadow(false);
			}
			ThreeBodyDirectorPrivate::BuildDeadTree(TreeMesh, I, FVector(T.X, T.Z, T.Ground), T.H, R, T.X * 0.013f + T.Z * 0.017f);
		}
		auto GetTreeMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };
		auto RegisterTreeMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };
		ThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, TreeMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetTreeMat, RegisterTreeMesh);
	}

	// ---- 6.9 确定性散布风化石与裂谷岩块（装饰棱面岩，贴地深埋并带碎石裙；无碰撞）----
	{
		UInstancedStaticMeshComponent* RiftISM = NewISM(CubeMesh, 0x4F535E, true);
		ThreeBodyDirectorPrivate::FBuilder BoulderMesh;
		FRandomStream BoulderRng(0xB0A1D3u);
		const uint32 WarmHex[3] = { 0x6C5847, 0x75614F, 0x5F4E42 };
		const uint32 CoolHex[3] = { 0x4D5562, 0x586170, 0x444C58 };
		for (int32 I = 0; I < NumBoulders; ++I)
		{
			const FBoulderDef& B = Boulders[I];
			const float YawDeg = FMath::RadiansToDegrees(B.Rot);
			if (B.bRift)
			{
				if (RiftISM)
				{
					const FVector Loc(B.X * 100.0f, B.Z * 100.0f, (B.Ground + B.Height * 0.55f) * 100.0f);
					RiftISM->AddInstance(FTransform(FRotator(YawDeg * 0.08f, YawDeg, YawDeg * 0.10f), Loc, FVector(B.Radius * 1.9f, B.Radius * 1.4f, B.Height * 1.9f)), false);
				}
				continue;
			}
			const bool bCold = B.Cold > 0.5f;
			const uint32* Palette = bCold ? CoolHex : WarmHex;
			const float Gy = ThreeBody::TerrainHeightM(B.X, B.Z);
			const float Rz = FMath::Max(0.22f, B.Height * 0.95f);
			const float Rx = FMath::Max(0.26f, B.Radius * 1.03f);
			const float Ry = FMath::Max(0.22f, B.Radius * 0.88f);
			const float BaseCut = 0.55f;
			const float Embed = FMath::Clamp(BoulderRng.FRandRange(0.22f, 0.36f) * Rz, 0.06f, Rz * 0.45f);
			const float CenterZ = Gy + Rz * BaseCut - Embed;
			const int32 Rings = (B.Radius > 1.15f) ? 4 : 3;
			const int32 Segs = (B.Radius > 1.15f) ? 8 : 7;
			const int32 Sec = BoulderMesh.Section(Palette[I % 3]);
			ThreeBodyDirectorPrivate::AddWeatheredRock(BoulderMesh, Sec, FVector(B.X, B.Z, CenterZ), FVector(Rx, Ry, Rz),
				B.Rot + BoulderRng.FRandRange(-0.38f, 0.38f), BoulderRng.FRandRange(-0.34f, 0.34f), BoulderRng.FRandRange(-0.30f, 0.30f), BoulderRng, Rings, Segs, 0.22f, BaseCut);
			// 中大型风化石带 2–4 块半埋碎石裙，压住坡面接缝、消除“圆球悬空”观感
			if (B.Radius >= 0.62f)
			{
				const int32 NumChips = (B.Radius >= 1.20f) ? 4 : 2;
				for (int32 C = 0; C < NumChips; ++C)
				{
					const float A = B.Rot + C * (2.0f * PI / static_cast<float>(NumChips)) + BoulderRng.FRandRange(-0.48f, 0.48f);
					const float Dist = B.Radius * BoulderRng.FRandRange(0.92f, 1.30f);
					const float Cx = B.X + FMath::Cos(A) * Dist, Cz = B.Z + FMath::Sin(A) * Dist;
					const float CyG = ThreeBody::TerrainHeightM(Cx, Cz);
					const float CRz = FMath::Clamp(B.Height * BoulderRng.FRandRange(0.16f, 0.27f), 0.10f, 0.40f);
					const float CRx = CRz * BoulderRng.FRandRange(1.28f, 1.78f);
					const float CRy = CRz * BoulderRng.FRandRange(1.06f, 1.46f);
					const int32 CSec = BoulderMesh.Section(Palette[(I + C + 1) % 3]);
					ThreeBodyDirectorPrivate::AddWeatheredRock(BoulderMesh, CSec, FVector(Cx, Cz, CyG + CRz * BaseCut - CRz * 0.30f), FVector(CRx, CRy, CRz),
						BoulderRng.FRandRange(0.0f, 2.0f * PI), BoulderRng.FRandRange(-0.24f, 0.24f), BoulderRng.FRandRange(-0.22f, 0.22f), BoulderRng, 2, 6, 0.24f, BaseCut);
				}
			}
		}
		auto GetBoulderMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };
		auto RegisterBoulderMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };
		ThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, BoulderMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetBoulderMat, RegisterBoulderMesh);
	}
}

// ============================================================================
// 7. 13 座同步巨摆与 7 组拉绳队
// ============================================================================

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
		V.BobRadiusCm = P.BobRadius * 100.0f;
		V.BobRadiusM = P.BobRadius;
		V.SwingRoot = SwingRoot;
		V.BobMesh = BobMesh;
		V.CurrBobCm = V.PivotCm + FVector(0.0f, 0.0f, V.BobLocalZcm);
		V.PrevBobCm = V.CurrBobCm;
		V.bHasSample = true;
		PendulumVisuals.Add(V);
	}

	// 拉绳队：7 个站位 × 4 名甲士 = 28 人 + 固定滑轮与麻绳
	for (int32 S = 0; S < NumWorkerStations; ++S)
	{
		const FWorkerStation& W = WorkerStations[S];
		for (int32 J = 0; J < 4; ++J)
		{
			const float Wx = W.X + 0.34f;
			const float Wz = W.Z + 1.0f + J * 0.99f;
			const float GyW = ThreeBody::TerrainHeightM(Wx, Wz);
			const float DX = W.X - Wx, DZ = W.Z - Wz;
			const float YawDeg = FMath::RadiansToDegrees(FMath::Atan2(DZ, DX));
			USceneComponent* WorkerRoot = NewSceneChild(SceneRoot, FVector(Wx, Wz, GyW), FRotator(0.0f, YawDeg, 0.0f));
			BuildFigureParts(WorkerRoot, 4);
		}
		const FVector Pulley(W.X, W.Z, W.Ground + 1.12f);
		const FVector Hand(W.X + 0.34f, W.Z + 1.9f, ThreeBody::TerrainHeightM(W.X + 0.34f, W.Z + 1.9f) + 1.08f);
		const FVector End(W.X + 0.34f, W.Z + 4.6f, ThreeBody::TerrainHeightM(W.X + 0.34f, W.Z + 4.6f) + 1.02f);
		if (!ThreeBodyPendulumArt::BuildWorkerRig(this, S, W, Pulley, Hand, End))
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
	UMaterialInterface* FlameMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Chaoge/Fire/M_ChaogeFlame.M_ChaogeFlame"));
	UMaterialInterface* SmokeMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Chaoge/Fire/M_ChaogeSmoke.M_ChaogeSmoke"));
	if (!FlameMat)
	{
		UE_LOG(LogThreeBody, Warning, TEXT("[火焰] 未找到自制火焰材质 M_ChaogeFlame，降级为内置锥体表现。"));
	}
	FireVisuals.Reserve(NumFires);
	for (int32 I = 0; I < NumFires; ++I)
	{
		const FFireDef& F = Fires[I];
		const float BaseY = F.Ground + F.High;
		FFireVisual V;
		V.DataIndex = I;
		V.bLit = F.bInitiallyLit;
		V.StyleId = F.StyleId;
		V.SizeM = (F.StyleId == 0) ? 1.62f : (F.StyleId == 1) ? 0.89f : 1.06f;
		V.Phase = I * 17.223f + 3.4f;
		V.Root = NewSceneChild(SceneRoot, FVector(F.X, F.Z, BaseY));
		UProceduralMeshComponent* EmberComp = nullptr;

		if (F.StyleId == 1)
		{
			// 火把：立杆 + 铜箍 + 火盆
			AddCylinderM(V.Root, FVector(0.0f, 0.0f, -F.High * 0.5f), 0.058f, F.High, 0x45413D, false);
			AddCylinderM(V.Root, FVector(0.0f, 0.0f, -0.07f), 0.17f, 0.15f, ColBrass, false);
		}
		else if (F.StyleId == 2)
		{
			// 火盆：石座 + 铜盆
			AddCylinderM(V.Root, FVector(0.0f, 0.0f, -F.High * 0.45f), 0.34f, F.High * 0.90f, 0x6F6B65, false);
			AddCylinderM(V.Root, FVector(0.0f, 0.0f, -0.08f), 0.50f, 0.24f, ColBrass, false);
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
		const float CenterZ = ExtraLiftM + 0.20f * S;
		AddCylinderM(Root, FVector(0.0f, 0.0f, CenterZ), 0.20f * S, 1.35f * S, 0xC6AB8B, false, FRotator(90.0f, 0.0f, 0.0f), true);
		AddCylinderM(Root, FVector(-0.47f * S, 0.0f, CenterZ), 0.218f * S, 0.085f * S, 0x36251A, false, FRotator(90.0f, 0.0f, 0.0f), true);
		AddCylinderM(Root, FVector(0.47f * S, 0.0f, CenterZ), 0.218f * S, 0.085f * S, 0x36251A, false, FRotator(90.0f, 0.0f, 0.0f), true);
	}
	else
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
		USceneComponent* Root = CreateBundleRoot(FVector(P.X, P.Z, P.Ground + 0.02f), P.Yaw, 0.85f, false, 0.0f);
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

void AThreeBodyWorldDirector::SetPickupVisible(bool bScroll, int32 Index, bool bVisible)
{
	TArray<USceneComponent*>& Arr = bScroll ? ScrollPickupRoots : WoodPickupRoots;
	if (Arr.IsValidIndex(Index) && Arr[Index])
	{
		Arr[Index]->SetVisibility(bVisible, true);
	}
}

FVector AThreeBodyWorldDirector::PickupGroundCm(bool bScroll, int32 Index) const
{
	if (bScroll)
	{
		const ThreeBodyWorldData::FScrollPickupDef& P = ThreeBodyWorldData::ScrollPickups[FMath::Clamp(Index, 0, ThreeBodyWorldData::NumScrollPickups - 1)];
		return FVector(P.X * 100.0f, P.Z * 100.0f, P.Ground * 100.0f);
	}
	const ThreeBodyWorldData::FPickupDef& P = ThreeBodyWorldData::WoodPickups[FMath::Clamp(Index, 0, ThreeBodyWorldData::NumWoodPickups - 1)];
	return FVector(P.X * 100.0f, P.Z * 100.0f, P.Ground * 100.0f);
}

// ============================================================================
// 10. 人物（无骨骼的内置几何人形，支持整体移动与朝向）
// ============================================================================

USceneComponent* AThreeBodyWorldDirector::CreateFigure(EThreeBodyFigure Which, int32 Style, const FVector& GroundM, float YawDeg)
{
	USceneComponent* Root = NewSceneChild(SceneRoot, GroundM, FRotator(0.0f, YawDeg, 0.0f));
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
	if (!bBuiltRealFollower)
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
			CommitBuilder(this, BoxPivot, Build.Box, Build.BoxPivotM, FVector::ZeroVector, FRotator::ZeroRotator, true, GetFigMat, RegisterFigMesh);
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

	// 纣王 / 甲士 / 拉绳队：沿用原内置几何造型（仅 Style 2 与 Style 4 会走到这里）
	uint32 Robe = 0x2E303A, Wrap = 0x4D3D33, Hair = 0x1C1817, Trim = 0xC4954D;
	const uint32 Skin = 0xC79A74, Leather = 0x3A2C22;
	if (Style == 4)
	{
		Robe = 0x4A3628; Wrap = 0x2C2320; Hair = 0x1E1815; Trim = 0x7E6542; // 拉绳甲士
	}

	// 袍摆（圆锥台近似）与躯干
	AddConeM(Root, FVector(0.0f, 0.0f, 0.56f), 0.90f, 1.14f, Robe, false, true);
	AddCylinderM(Root, FVector(0.0f, 0.0f, 1.14f), 0.225f, 0.56f, Robe, false);
	AddSphereM(Root, FVector(0.0f, 0.0f, 1.40f), FVector(0.58f, 0.40f, 0.28f), FRotator::ZeroRotator, Wrap, false);
	// 腿脚
	for (int32 S = -1; S <= 1; S += 2)
	{
		AddCylinderM(Root, FVector(0.03f, S * 0.125f, 0.30f), 0.082f, 0.58f, Leather, false);
		AddBoxM(Root, FVector(0.075f, S * 0.125f, 0.065f), FVector(0.25f, 0.15f, 0.12f), 0x201915, false);
	}
	// 头部与冠帽
	AddSphereM(Root, FVector(0.02f, 0.0f, 1.64f), FVector(0.31f, 0.28f, 0.33f), FRotator::ZeroRotator, Skin, false);
	if (Style == 2)
	{
		AddSphereM(Root, FVector(0.0f, 0.0f, 1.78f), FVector(0.36f, 0.35f, 0.26f), FRotator::ZeroRotator, Trim, false);
		AddBoxM(Root, FVector(-0.02f, 0.0f, 1.98f), FVector(0.07f, 0.09f, 0.24f), Robe, false);
		AddBoxM(Root, FVector(0.15f, 0.0f, 1.75f), FVector(0.08f, 0.27f, 0.05f), Trim, false);
	}
	else
	{
		AddSphereM(Root, FVector(-0.01f, 0.0f, 1.79f), FVector(0.33f, 0.31f, 0.20f), FRotator::ZeroRotator, Hair, false);
		AddCylinderM(Root, FVector(0.0f, 0.0f, 1.83f), 0.19f, 0.14f, 0x51483F, false);
	}
	// 手臂
	for (int32 S = -1; S <= 1; S += 2)
	{
		AddCylinderM(Root, FVector(0.02f, S * 0.325f, 1.12f), 0.076f, 0.58f, Wrap, false, FRotator(0.0f, 0.0f, S * 4.0f));
		AddSphereM(Root, FVector(0.035f, S * 0.36f, 0.80f), FVector(0.15f, 0.14f, 0.17f), FRotator::ZeroRotator, Skin, false);
	}
	// 披风 / 腰间束带
	AddBoxM(Root, FVector(-0.19f, 0.0f, 1.00f), FVector(0.07f, 0.55f, 1.10f), Robe, false, FRotator(-4.0f, 0.0f, 0.0f));
	AddCylinderM(Root, FVector(0.0f, 0.0f, 0.98f), 0.246f, 0.075f, Trim, false);
	// 长矛
	AddRodM(Root, FVector(0.08f, 0.40f, 0.03f), FVector(0.08f, 0.46f, 2.25f), 0.026f, ColWoodDark, false);
	AddConeM(Root, FVector(0.08f, 0.46f, 2.42f), 0.14f, 0.40f, 0xB8B3A6, false);
}

void AThreeBodyWorldDirector::BuildFigures()
{
	using namespace ThreeBodyWorldData;
	const float GyW = ThreeBody::TerrainHeightM(-692.0f, 195.0f);
	CreateFigure(EThreeBodyFigure::Wenwang, 1, FVector(-692.0f, 195.0f, GyW), JsYawToUeDeg(2.05f));

	const float GyF = ThreeBody::TerrainHeightM(-686.0f, 198.0f);
	CreateFigure(EThreeBodyFigure::Follower, 3, FVector(-686.0f, 198.0f, GyF), JsYawToUeDeg(2.35f));

	// 纣王立于洞门外 9.5 m，面向外（与网页版 yaw 一致）
	const float KingX = PortalX + PortalNormalX * 9.5f;
	const float KingZ = PortalZ + PortalNormalZ * 9.5f;
	const float GyK = ThreeBody::TerrainHeightM(KingX, KingZ);
	const float KingYawDeg = FMath::RadiansToDegrees(FMath::Atan2(PortalNormalZ, PortalNormalX));
	CreateFigure(EThreeBodyFigure::King, 2, FVector(KingX, KingZ, GyK), KingYawDeg);

	// 干仓甲士
	const float GyG = ThreeBody::TerrainHeightM(502.0f, -265.0f);
	CreateFigure(EThreeBodyFigure::Guard, 2, FVector(502.0f, -265.0f, GyG), JsYawToUeDeg(-2.3f));
}

// ============================================================================
// 11. 天象：方向光、补光、天光、雾、SkyAtmosphere
// ============================================================================

void AThreeBodyWorldDirector::BuildSkyActors()
{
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
		}
	}
	FogActor = GetWorld()->SpawnActor<AExponentialHeightFog>(AExponentialHeightFog::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (FogActor)
	{
		if (UExponentialHeightFogComponent* Fog = FogActor->GetComponent())
		{
			Fog->SetMobility(EComponentMobility::Movable);
			Fog->SetFogDensity(0.015f);
			Fog->SetFogHeightFalloff(0.08f);
			Fog->SetStartDistance(1500.0f);
		}
	}
	AtmosphereActor = GetWorld()->SpawnActor<ASkyAtmosphere>(ASkyAtmosphere::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, Params);
}

void AThreeBodyWorldDirector::ApplySky(EThreeBodySky Sky)
{
	using namespace ThreeBodyWorldData;
	const int32 Idx = FMath::Clamp(static_cast<int32>(Sky), 0, NumSkies - 1);
	const FSkyDef& S = Skies[Idx];
	AppliedSky = Sky;

	const FLinearColor SunCol = ThreeBody::FromRGB(S.SunR, S.SunG, S.SunB);
	const FLinearColor HemiCol = ThreeBody::FromRGB(S.HemiR, S.HemiG, S.HemiB);
	const FLinearColor FogCol = ThreeBody::FromRGB(S.FogR, S.FogG, S.FogB);
	// 数据 sunDir 为 [x, yUp, zSouth]；UE 方向为 (X=x, Y=zSouth, Z=yUp)。
	const FVector ToSun = FVector(S.SunDirX, S.SunDirZ, S.SunDirY).GetSafeNormal();
	const FVector LightForward = -ToSun;

	// 主光/补光较原先 2.1× 适度收敛：避免雪地、沙地与远山在暮色和大太阳下过曝成白片，同时保留暗部层次。
	float SunMul = 1.45f;
	if (Idx == 1) SunMul = 1.60f;      // 寒夜：略收但保留月光可读性
	else if (Idx == 2) SunMul = 1.32f; // 大太阳：压低最亮段
	else if (Idx == 3) SunMul = 1.50f; // 蓝日
	if (SunLight)
	{
		SunLight->SetActorRotation(FRotationMatrix::MakeFromX(LightForward).Rotator());
		if (ULightComponent* L = SunLight->GetLightComponent())
		{
			L->SetLightColor(SunCol);
			L->SetIntensity(S.SunIntensity * SunMul);
		}
	}
	if (FillLight)
	{
		const FVector FillForward = FVector(-ToSun.X * 0.35f, -ToSun.Y * 0.35f, -1.0f).GetSafeNormal();
		FillLight->SetActorRotation(FRotationMatrix::MakeFromX(FillForward).Rotator());
		if (ULightComponent* L = FillLight->GetLightComponent())
		{
			L->SetLightColor(HemiCol);
			L->SetIntensity(FMath::Max(0.42f, S.HemiIntensity * 1.40f));
		}
	}
	if (SkyLightActor)
	{
		if (USkyLightComponent* SL = Cast<USkyLightComponent>(SkyLightActor->GetLightComponent()))
		{
			SL->SetLightColor(HemiCol);
			SL->SetIntensity(S.HemiIntensity * 0.42f);
		}
	}
	if (FogActor)
	{
		if (UExponentialHeightFogComponent* Fog = FogActor->GetComponent())
		{
			Fog->SetFogDensity(FMath::Clamp(S.FogDensity * 45.0f, 0.004f, 0.075f));
			Fog->SetFogInscatteringColor(FogCol);
		}
	}
	UE_LOG(LogThreeBody, Verbose, TEXT("应用天象：%s"), S.Label);
}

// ============================================================================
// 12. 逐帧表现更新与状态查询
// ============================================================================

void AThreeBodyWorldDirector::UpdateVisuals(float Time, float DeltaTime, EThreeBodySky Sky, const FVector& FocusCm, float Thaw)
{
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
	ThreeBodyFabPass01::Tick(this, Time, DeltaTime, FocusCm);
	ThreeBodyGuardPass01::Tick(this, Time, DeltaTime, FocusCm);
	ThreeBodyDarkRuinsPass01::Tick(this, Time, DeltaTime, FocusCm);
	ThreeBodyPortraitLight::Tick(this, Time, DeltaTime, FocusCm);

	// 巨摆：13 座共用同一相位 angle = sin(t * 0.784) * 0.197；同时记录前后两帧球心用于扫掠碰撞
	const float AngleRad = ThreeBody::PendulumAngle(Time);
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
	if (FloeMeshes[1]) FloeMeshes[1]->SetVisibility(T < 0.40f);
	if (FloeMeshes[3]) FloeMeshes[3]->SetVisibility(T < 0.88f);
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
