#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ThreeBodyTypes.h"
#include "ThreeBodyWorldDirector.generated.h"

class ADirectionalLight;
class ASkyLight;
class AExponentialHeightFog;
class ASkyAtmosphere;
class UStaticMesh;
class UMaterialInterface;
class UMaterialInstanceDynamic;
class UProceduralMeshComponent;
class UStaticMeshComponent;
class UPointLightComponent;
class UInstancedStaticMeshComponent;

/**
 * 朝歌外景运行时搭建器。
 * 所有几何都由 UE5 内置 /Engine/BasicShapes 基础网格 + ProceduralMeshComponent + 动态材质实例生成，
 * 不依赖任何外部 uasset、贴图、模型或联网资源。
 * 该 Actor 只负责“世界与表现”；规则与交互由 AThreeBodyGameMode 负责。
 */
UCLASS()
class THREEBODY_API AThreeBodyWorldDirector : public AActor
{
	GENERATED_BODY()

public:
	AThreeBodyWorldDirector();

	/** 运行时一次性搭建完整世界。 */
	void BuildWorld();

	/** 立即应用一套天象光照 / 雾 / 天空。 */
	void ApplySky(EThreeBodySky Sky);

	/** 每帧更新火焰、巨摆、旗帜、水色与解冻表现；并记录巨摆摆球本帧/上一帧位置供扫掠碰撞使用。 */
	void UpdateVisuals(float Time, float DeltaTime, EThreeBodySky Sky, const FVector& FocusCm, float Thaw);

	// ---- 查询 / 状态修改（供 GameMode 使用）----
	void SetFireLit(int32 FireIndex, bool bLit);
	bool IsFireLit(int32 FireIndex) const;
	void SetPickupVisible(bool bScroll, int32 Index, bool bVisible);
	void SetTransportRouteVisible(bool bVisible);

	FVector FireLocationCm(int32 Index) const;
	FVector PickupGroundCm(bool bScroll, int32 Index) const;
	FVector SpawnGroundCm(int32 RegionIndex) const;
	FVector FollowerHGroundCm() const;
	FVector StarPlatformCenterCm() const;

	FVector PendulumPivotCm(int32 Index) const;
	FVector PendulumBobCm(int32 Index) const;
	FVector PendulumPrevBobCm(int32 Index) const;
	float PendulumBobRadiusCm(int32 Index) const;

	/** 王宫洞门局部坐标（米）：沿外法线向前为正，沿门洞横向为正。 */
	void PortalLocalMeters(const FVector& WorldCm, float& OutForwardM, float& OutLateralM) const;

	void PlaceFigure(EThreeBodyFigure Which, const FVector& GroundCm, float YawDeg);
	FVector FigureGroundCm(EThreeBodyFigure Which) const;

	EThreeBodySky GetAppliedSky() const { return AppliedSky; }
	bool IsWorldBuilt() const { return bWorldBuilt; }

	void RegisterPlainSurface(UMaterialInstanceDynamic* Surface);
private:
	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> PlainSurfaces;
	float PlainMelt = 0.f;
	struct FFireVisual
	{
		int32 DataIndex = -1;
		bool bLit = true;
		int32 StyleId = 0;
		float SizeM = 1.0f;
		float Phase = 0.0f;
		float BaseIntensity = 300.0f;
		USceneComponent* Root = nullptr;
		UStaticMeshComponent* FlameOuter = nullptr;
		UStaticMeshComponent* FlameCore = nullptr;
		UPointLightComponent* Light = nullptr;
	};

	struct FPendulumVisual
	{
		FVector PivotCm = FVector::ZeroVector;
		float BobLocalZcm = 0.0f;
		float BobRadiusCm = 0.0f;
		float BobRadiusM = 0.0f;
		USceneComponent* SwingRoot = nullptr;
		UStaticMeshComponent* BobMesh = nullptr;
		FVector PrevBobCm = FVector::ZeroVector;
		FVector CurrBobCm = FVector::ZeroVector;
		bool bHasSample = false;
	};

	struct FBannerVisual
	{
		UStaticMeshComponent* Cloth = nullptr;
		FRotator BaseRot = FRotator::ZeroRotator;
		float Phase = 0.0f;
	};

	// ---- 组件 / 资源 ----
	UPROPERTY() TObjectPtr<USceneComponent> SceneRoot;
	UPROPERTY() TObjectPtr<ADirectionalLight> SunLight;
	UPROPERTY() TObjectPtr<ADirectionalLight> FillLight;
	UPROPERTY() TObjectPtr<ASkyLight> SkyLightActor;
	UPROPERTY() TObjectPtr<AExponentialHeightFog> FogActor;
	UPROPERTY() TObjectPtr<ASkyAtmosphere> AtmosphereActor;

	UPROPERTY() TObjectPtr<UStaticMesh> CubeMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> SphereMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> CylinderMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> ConeMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> PlaneMesh;
	UPROPERTY() TObjectPtr<UMaterialInterface> BaseShapeMaterial;

	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> MaterialRoots;
	UPROPERTY() TArray<TObjectPtr<UProceduralMeshComponent>> MeshRoots;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> ShapeRoots;
	UPROPERTY() TArray<TObjectPtr<UInstancedStaticMeshComponent>> InstancedRoots;
	UPROPERTY() TArray<TObjectPtr<UPointLightComponent>> LightRoots;
	UPROPERTY() TArray<TObjectPtr<USceneComponent>> FigureRoots;

	// ---- 运行时数据 ----
	TMap<uint32, UMaterialInstanceDynamic*> MaterialCache;
	TArray<FFireVisual> FireVisuals;
	TArray<FPendulumVisual> PendulumVisuals;
	TArray<FBannerVisual> BannerVisuals;
	TArray<USceneComponent*> WoodPickupRoots;
	TArray<USceneComponent*> ScrollPickupRoots;
	UInstancedStaticMeshComponent* FloeMeshes[4] = { nullptr, nullptr, nullptr, nullptr };
	UProceduralMeshComponent* TransportRouteMesh = nullptr;
	UMaterialInstanceDynamic* HotWaterMID = nullptr;
	UMaterialInstanceDynamic* SoakWaterMID = nullptr;
	EThreeBodySky AppliedSky = EThreeBodySky::Dusk;
	float LastThaw = 0.0f;
	bool bWorldBuilt = false;

	// ---- 搭建子步骤 ----
	void EnsureEngineAssets();
	void BuildTerrain();
	// Land 分工：可见地表与地貌细节（均无碰撞，不改动 BuildTerrain 的碰撞体与玩法数据）
	void BuildLandscapeDetail();
	void BuildVisualTerrain();
	void BuildStrataOutcrops();
	void BuildClusteredGravel();
	void BuildFootprintTrails();
	void BuildDryGrass();
	void BuildScorchedEarth();
	void BuildApron();
	void BuildWater();
	void BuildRoutes();
	void BuildPyramidAndGate();
	void BuildLandmarksAndProps();
	void BuildPendulums();
	void BuildFires();
	void BuildPickups();
	void BuildFigures();
	void BuildSkyActors();

	// ---- 组件构造辅助（LocM / ScaleM 均为米；相对 Parent 的局部坐标）----
	UMaterialInstanceDynamic* GetMaterialHex(uint32 HexRGB);
	USceneComponent* NewSceneChild(USceneComponent* Parent, const FVector& LocM, const FRotator& Rot = FRotator::ZeroRotator);
	UStaticMeshComponent* AddShapeM(UStaticMesh* Mesh, USceneComponent* Parent, const FVector& LocM, const FVector& ScaleM, const FRotator& Rot, uint32 HexRGB, bool bCollision, bool bCastShadow = true);
	UStaticMeshComponent* AddBoxM(USceneComponent* Parent, const FVector& CenterM, const FVector& SizeM, uint32 HexRGB, bool bCollision, const FRotator& Rot = FRotator::ZeroRotator, bool bCastShadow = true);
	UStaticMeshComponent* AddCylinderM(USceneComponent* Parent, const FVector& CenterM, float RadiusM, float HeightM, uint32 HexRGB, bool bCollision, const FRotator& Rot = FRotator::ZeroRotator, bool bCastShadow = true);
	UStaticMeshComponent* AddSphereM(USceneComponent* Parent, const FVector& CenterM, const FVector& DiameterM, const FRotator& Rot, uint32 HexRGB, bool bCollision, bool bCastShadow = true);
	UStaticMeshComponent* AddConeM(USceneComponent* Parent, const FVector& CenterM, float DiameterM, float HeightM, uint32 HexRGB, bool bCollision, bool bCastShadow = true);
	UStaticMeshComponent* AddRodM(USceneComponent* Parent, const FVector& StartM, const FVector& EndM, float RadiusM, uint32 HexRGB, bool bCollision, bool bCastShadow = true);
	UStaticMeshComponent* AddRingM(USceneComponent* Parent, const FVector& CenterM, float RadiusM, float ThicknessM, float HeightM, uint32 HexRGB, int32 Segments = 28);
	UInstancedStaticMeshComponent* NewISM(UStaticMesh* Mesh, uint32 HexRGB, bool bCastShadow = false);
	UProceduralMeshComponent* NewProcMesh(const TArray<FVector>& VertsCm, const TArray<int32>& Tris, const TArray<FVector>& Normals, uint32 HexRGB, bool bCollision, bool bCastShadow);
	USceneComponent* CreateFigure(EThreeBodyFigure Which, int32 Style, const FVector& GroundM, float YawDeg);
	void BuildFigureParts(USceneComponent* Root, int32 Style);
	USceneComponent* CreateBundleRoot(const FVector& GroundM, float YawRad, float Scale, bool bScrollStyle, float ExtraLiftM);
};
