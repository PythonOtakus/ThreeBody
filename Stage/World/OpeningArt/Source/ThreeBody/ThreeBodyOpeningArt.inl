#pragma once

// 朝歌开场美术 · OpeningArt 专属私有实现（非反射；不新增 UCLASS / UPROPERTY / 静态 UObject）。
// 仅由 ThreeBodyGameModeBox.inl（木箱外观）与 ThreeBodyWorldDirector.cpp（枯树/枯枝/拾柴/枯草）包含。
// 资产：/Game/Chaoge/OpeningArt/{Meshes,Textures,Materials}（由 Stage/World/OpeningArt/Scripts/import_opening_art_ue.py 导入）。
// 约束：
//   - 只替换可见外观；木箱五层流沙状态机、近景镜头、交互半径、拾柴/火场/碰撞与玩法数据全部不变。
//   - 任意外部资产缺失/尺寸异常时返回 false，调用方保留原程序化几何（零软锁）。
//   - 运行时组件均由 NewObject 创建并挂到现有 Actor 根/木箱 BodyRoot/拾柴 Root 下随 World 销毁；
//     不使用静态 UObject 指针、静态析构或跨 PIE 缓存。
//   - 不触碰 Land/SurfaceNext 负责的地表、脚印、岩壁内容。

#include "Engine/World.h"
#include "Engine/StaticMesh.h"
#include "Components/StaticMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "GameFramework/Actor.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ThreeBody.h"
#include "ThreeBodyMath.h"
#include "ThreeBodyLandscape.h"
#include "ThreeBodyWorldDirector.h"
#include "Generated/ThreeBodyWorldData.h"

namespace ThreeBodyOpeningArt
{
	inline const FName ManagedTag() { return FName(TEXT("OpeningArtManaged")); }
	inline const FName LegacyGrassColorParam() { return FName(TEXT("Color")); }

	inline UStaticMesh* LoadOpeningMesh(const TCHAR* Name)
	{
		const FString Path = FString::Printf(TEXT("/Game/Chaoge/OpeningArt/Meshes/%s.%s"), Name, Name);
		return LoadObject<UStaticMesh>(nullptr, *Path);
	}

	inline UMaterialInterface* LoadOpeningMaterial(const TCHAR* Name)
	{
		const FString Path = FString::Printf(TEXT("/Game/Chaoge/OpeningArt/Materials/%s.%s"), Name, Name);
		return LoadObject<UMaterialInterface>(nullptr, *Path);
	}

	inline float MeshHeightCm(const UStaticMesh* Mesh)
	{
		if (!Mesh) return 0.0f;
		return static_cast<float>(Mesh->GetBoundingBox().GetSize().Z);
	}

	/** 按旋转+等比缩放后网格的包围盒求最低点 Z（相对组件原点，单位 cm）。 */
	inline float MinRotatedBoundsZ(const UStaticMesh* Mesh, const FRotator& Rot, float UniformScale)
	{
		if (!Mesh) return 0.0f;
		const FBox B = Mesh->GetBoundingBox();
		float MinZ = 1.0e9f;
		for (int32 I = 0; I < 8; ++I)
		{
			const FVector P((I & 1) ? B.Max.X : B.Min.X,
				(I & 2) ? B.Max.Y : B.Min.Y,
				(I & 4) ? B.Max.Z : B.Min.Z);
			const FVector R = Rot.RotateVector(P) * UniformScale;
			MinZ = FMath::Min(MinZ, static_cast<float>(R.Z));
		}
		return MinZ;
	}

	inline void ConfigureVisualPrimitive(UPrimitiveComponent* Prim, bool bCastShadow, float CullDistanceCm)
	{
		if (!Prim) return;
		Prim->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Prim->SetGenerateOverlapEvents(false);
		Prim->SetCanEverAffectNavigation(false);
		Prim->SetReceivesDecals(false);
		Prim->SetCastShadow(bCastShadow);
		Prim->SetAffectDistanceFieldLighting(false);
		Prim->SetAffectDynamicIndirectLighting(false);
		if (CullDistanceCm > 0.0f) Prim->SetCullDistance(CullDistanceCm);
	}

	inline UStaticMeshComponent* MakeScanMeshComp(AActor* Owner, USceneComponent* Parent, UStaticMesh* Mesh, UMaterialInterface* Mat, bool bCastShadow)
	{
		if (!Owner || !Parent || !Mesh) return nullptr;
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Owner);
		if (!C) return nullptr;
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(Parent);
		C->SetStaticMesh(Mesh);
		C->RegisterComponent();
		if (Mat)
		{
			const int32 NumSlots = FMath::Max(1, C->GetNumMaterials());
			for (int32 S = 0; S < NumSlots; ++S) C->SetMaterial(S, Mat);
		}
		C->SetSimulatePhysics(false);
		C->SetEnableGravity(false);
		ConfigureVisualPrimitive(C, bCastShadow, 0.0f);
		C->ComponentTags.Add(ManagedTag());
		return C;
	}

	inline UInstancedStaticMeshComponent* MakeScanISM(AActor* Owner, USceneComponent* Parent, UStaticMesh* Mesh, UMaterialInterface* Mat,
		bool bCastShadow, int32 CullStartCm, int32 CullEndCm)
	{
		if (!Owner || !Parent || !Mesh) return nullptr;
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(Owner);
		if (!C) return nullptr;
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(Parent);
		C->SetStaticMesh(Mesh);
		C->RegisterComponent();
		if (Mat)
		{
			const int32 NumSlots = FMath::Max(1, C->GetNumMaterials());
			for (int32 S = 0; S < NumSlots; ++S) C->SetMaterial(S, Mat);
		}
		C->SetSimulatePhysics(false);
		C->SetEnableGravity(false);
		ConfigureVisualPrimitive(C, bCastShadow, 0.0f);
		// SetCullDistances 是 UInstancedStaticMeshComponent 专有 API（非 UPrimitiveComponent）。
		if (CullStartCm > 0 && CullEndCm > CullStartCm) C->SetCullDistances(CullStartCm, CullEndCm);
		else if (CullEndCm > 0) C->SetCullDistance(static_cast<float>(CullEndCm));
		C->ComponentTags.Add(ManagedTag());
		return C;
	}

	/** 重建前清理：仅销毁本模块标记的组件（不动其它分工/原场景组件）。 */
	inline void Reset(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		UWorld* World = Director->GetWorld();
		TArray<USceneComponent*> ToDestroy;
		if (USceneComponent* RootComp = Director->GetRootComponent())
		{
			TArray<USceneComponent*> Children;
			RootComp->GetChildrenComponents(true, Children);
			for (USceneComponent* C : Children)
			{
				if (C && C->ComponentHasTag(ManagedTag())) ToDestroy.AddUnique(C);
			}
		}
		TArray<UActorComponent*> Owned;
		Director->GetComponents(Owned);
		for (UActorComponent* AC : Owned)
		{
			if (!AC || !AC->ComponentHasTag(ManagedTag())) continue;
			if (USceneComponent* SC = Cast<USceneComponent>(AC)) ToDestroy.AddUnique(SC);
			else if (AC->GetWorld() == World) AC->DestroyComponent();
		}
		for (int32 I = ToDestroy.Num() - 1; I >= 0; --I)
		{
			USceneComponent* C = ToDestroy[I];
			if (IsValid(C) && (!World || C->GetWorld() == World)) C->DestroyComponent();
		}
	}

	// ========================================================================
	// 1. 开场五层流沙木箱 · 扫描木箱外壳（坐标与 ThreeBodyGameModeBox.inl 完全对齐）
	// ========================================================================
	inline bool AttachCrateShell(AActor* Host, USceneComponent* BodyRoot, UMaterialInterface*& OutTrimMaterial)
	{
		OutTrimMaterial = nullptr;
		if (!Host || !BodyRoot) return false;

		UStaticMesh* Mesh = LoadOpeningMesh(TEXT("SM_OpeningArt_CrateShell"));
		UMaterialInterface* ShellMat = LoadOpeningMaterial(TEXT("MI_OpeningArt_CrateShell"));
		if (!Mesh || !ShellMat)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 木箱扫描外壳资产缺失（SM_OpeningArt_CrateShell / MI_OpeningArt_CrateShell），保留原程序木箱外观。"));
			return false;
		}
		const FVector Size = Mesh->GetBoundingBox().GetSize();
		// 期望厘米尺寸约 55.9 × 98.0 × 99.4；尺寸异常（导入比例/轴错误）时安全回退。
		if (Size.X < 38.0 || Size.X > 82.0 || Size.Y < 72.0 || Size.Y > 128.0 || Size.Z < 72.0 || Size.Z > 132.0)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 木箱扫描外壳尺寸异常 (%.1f, %.1f, %.1f)cm，跳过并回退原外观。"), Size.X, Size.Y, Size.Z);
			return false;
		}

		UStaticMeshComponent* Comp = MakeScanMeshComp(Host, BodyRoot, Mesh, ShellMat, true);
		if (!Comp)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 木箱扫描外壳组件创建失败，保留原程序木箱外观。"));
			return false;
		}
		Comp->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
		Comp->SetRelativeScale3D(FVector(1.0f));
		Comp->SetCullDistance(14000.0f);

		OutTrimMaterial = LoadOpeningMaterial(TEXT("MI_OpeningArt_CrateTrim"));
		UE_LOG(LogThreeBody, Log, TEXT("[OpeningArt] 木箱扫描外壳已挂载：size=(%.1f, %.1f, %.1f)cm slots=%d trim=%d"),
			Size.X, Size.Y, Size.Z, Comp->GetNumMaterials(), OutTrimMaterial ? 1 : 0);
		return true;
	}

	// ========================================================================
	// 2. 拾柴（B 火场 3 捆碎柴）· 扫描枯枝捆绑（挂在原 Root 下，位置/朝向/可见性切换不变）
	// ========================================================================
	inline bool AttachWoodPickup(AActor* Host, USceneComponent* Root, float ExtraLiftM, float Scale)
	{
		if (!Host || !Root) return false;
		UStaticMesh* MeshA = LoadOpeningMesh(TEXT("SM_OpeningArt_BranchA"));
		UStaticMesh* MeshB = LoadOpeningMesh(TEXT("SM_OpeningArt_BranchB"));
		UMaterialInterface* MatA = LoadOpeningMaterial(TEXT("MI_OpeningArt_BranchA"));
		UMaterialInterface* MatB = LoadOpeningMaterial(TEXT("MI_OpeningArt_BranchB"));
		if (!MeshA || !MeshB || !MatA || !MatB)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 拾柴扫描枯枝资产缺失，保留原程序碎柴捆。"));
			return false;
		}
		const FVector SizeA = MeshA->GetBoundingBox().GetSize();
		const FVector SizeB = MeshB->GetBoundingBox().GetSize();
		if (SizeA.X < 78.0 || SizeA.X > 132.0 || SizeA.Z < 45.0 || SizeA.Z > 88.0 || SizeB.X < 28.0 || SizeB.X > 62.0 || SizeB.Z < 52.0 || SizeB.Z > 96.0)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 枯枝扫描网格尺寸异常 A=(%.1f,%.1f,%.1f) B=(%.1f,%.1f,%.1f)，保留原程序碎柴捆。"),
				SizeA.X, SizeA.Y, SizeA.Z, SizeB.X, SizeB.Y, SizeB.Z);
			return false;
		}

		// Keep the existing pickup-scale convention (wood uses 0.85); bundle is a compact pile of
		// two original scan branches + one original scan root/branch section, no new geometry.
		const float S = FMath::Clamp(Scale / 0.85f, 0.55f, 1.35f);
		const float LiftBase = ExtraLiftM * 100.0f;
		int32 Attached = 0;

		struct FPiece
		{
			UStaticMesh* Mesh;
			UMaterialInterface* Mat;
			float Xcm, Ycm, YawDeg, RollDeg, Scale, LiftCm;
		};
		const FPiece Pieces[3] = {
			{ MeshA, MatA,  2.0f, -5.0f,  14.0f,   0.0f, 0.64f * S, LiftBase + 0.8f },
			{ MeshA, MatA, -6.0f,  6.0f, -34.0f,   0.0f, 0.52f * S, LiftBase + 4.6f },
			{ MeshB, MatB,  4.0f,  2.0f,  76.0f, -84.0f, 0.52f * S, LiftBase + 0.6f },
		};
		for (const FPiece& P : Pieces)
		{
			UStaticMeshComponent* C = MakeScanMeshComp(Host, Root, P.Mesh, P.Mat, true);
			if (!C) continue;
			const FRotator Rot(0.0f, P.YawDeg, P.RollDeg);
			const float MinZ = MinRotatedBoundsZ(P.Mesh, Rot, P.Scale);
			C->SetRelativeLocationAndRotation(FVector(P.Xcm, P.Ycm, P.LiftCm - MinZ), Rot);
			C->SetRelativeScale3D(FVector(P.Scale));
			C->SetCullDistance(9000.0f);
			++Attached;
		}
		return Attached >= 2;
	}

	// ========================================================================
	// 3. B 火场枯枝簇 · 扫描枯枝（ISM 实例；位置围绕原 (-491, 82)m 中心，无碰撞）
	// ========================================================================
	inline bool BuildDryBranchCluster(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return false;
		USceneComponent* Root = Director->GetRootComponent();
		if (!Root) return false;

		UStaticMesh* MeshA = LoadOpeningMesh(TEXT("SM_OpeningArt_BranchA"));
		UStaticMesh* MeshB = LoadOpeningMesh(TEXT("SM_OpeningArt_BranchB"));
		UMaterialInterface* MatA = LoadOpeningMaterial(TEXT("MI_OpeningArt_BranchA"));
		UMaterialInterface* MatB = LoadOpeningMaterial(TEXT("MI_OpeningArt_BranchB"));
		if (!MeshA || !MeshB || !MatA || !MatB)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 枯枝簇扫描资产缺失，回退原程序枯枝堆。"));
			return false;
		}
		const FVector SizeA = MeshA->GetBoundingBox().GetSize();
		const FVector SizeB = MeshB->GetBoundingBox().GetSize();
		if (SizeA.X < 78.0 || SizeA.X > 132.0 || SizeB.Z < 52.0 || SizeB.Z > 96.0)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 枯枝簇扫描网格尺寸异常，回退原程序枯枝堆。"));
			return false;
		}

		UInstancedStaticMeshComponent* ISMA = MakeScanISM(Director, Root, MeshA, MatA, true, 4500, 22000);
		UInstancedStaticMeshComponent* ISMB = MakeScanISM(Director, Root, MeshB, MatB, true, 4500, 22000);
		if (!ISMA || !ISMB) return false;

		struct FPiece { int32 Variant; float Xm, Zm, YawDeg, RollDeg, Scale, SinkCm; };
		// 原枯枝堆中心 (-491, 82)m，Spread 2.35m；保持同一区域与低矮铺地感，不挡路、无碰撞。
		const FPiece Pieces[] = {
			{ 0, -492.6f, 81.2f,  14.0f,   0.0f, 0.80f, 2.0f },
			{ 0, -490.4f, 83.1f, 116.0f,   0.0f, 0.74f, 2.0f },
			{ 0, -493.3f, 83.6f, -36.0f,   0.0f, 0.66f, 2.0f },
			{ 0, -489.1f, 80.9f, 202.0f,   0.0f, 0.58f, 2.0f },
			{ 1, -491.6f, 80.3f,  34.0f, -84.0f, 0.76f, 2.2f },
			{ 1, -489.8f, 84.6f, 142.0f, -80.0f, 0.68f, 2.2f },
			{ 1, -493.8f, 81.9f, 248.0f, -87.0f, 0.60f, 2.2f },
		};
		int32 Added = 0;
		for (const FPiece& P : Pieces)
		{
			UStaticMesh* Mesh = (P.Variant == 0) ? MeshA : MeshB;
			UInstancedStaticMeshComponent* ISM = (P.Variant == 0) ? ISMA : ISMB;
			const FRotator Rot(0.0f, P.YawDeg, P.RollDeg);
			const float GroundZ = ThreeBodyLand::VisualHeightM(P.Xm, P.Zm) * 100.0f;
			const float MinZ = MinRotatedBoundsZ(Mesh, Rot, P.Scale);
			const FVector Loc(P.Xm * 100.0f, P.Zm * 100.0f, GroundZ - P.SinkCm - MinZ);
			ISM->AddInstance(FTransform(Rot, Loc, FVector(P.Scale)), false);
			++Added;
		}
		UE_LOG(LogThreeBody, Log, TEXT("[OpeningArt] B 枯枝簇已替换为扫描枯枝：%d 实例（ISM×2，无碰撞/无玩法改动）。"), Added);
		return Added > 0;
	}

	// ========================================================================
	// 4. 枯树 · 原扫描枯树（ISM；原隐藏主干碰撞体由 WorldDirector 原循环照旧生成）
	// ========================================================================
	inline bool BuildDeadTrees(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return false;
		USceneComponent* Root = Director->GetRootComponent();
		if (!Root) return false;
		using namespace ThreeBodyWorldData;
		if (NumTrees <= 0) return false;

		UStaticMesh* MeshA = LoadOpeningMesh(TEXT("SM_OpeningArt_DeadTreeA"));
		UStaticMesh* MeshB = LoadOpeningMesh(TEXT("SM_OpeningArt_DeadTreeB"));
		UMaterialInterface* MatA = LoadOpeningMaterial(TEXT("MI_OpeningArt_DeadTreeA"));
		UMaterialInterface* MatB = LoadOpeningMaterial(TEXT("MI_OpeningArt_DeadTreeB"));
		if (!MeshA || !MeshB || !MatA || !MatB)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 枯树扫描资产缺失，回退原程序枯树。"));
			return false;
		}
		const float HeightA = MeshHeightCm(MeshA);
		const float HeightB = MeshHeightCm(MeshB);
		if (HeightA < 450.0f || HeightA > 800.0f || HeightB < 700.0f || HeightB > 1150.0f)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 枯树扫描网格高度异常 A=%.1f B=%.1f cm，回退原程序枯树。"), HeightA, HeightB);
			return false;
		}

		// DeadTreeA: 12 outlying trees; fully visible within 80m (covers B fire ring and the two A-side
		// trees at 38m/65m), fading out 80-220m to save triangles.
		// DeadTreeB: B hero tree; fully visible within 280m so it still reads from A spawn (≈239m).
		UInstancedStaticMeshComponent* ISMA = MakeScanISM(Director, Root, MeshA, MatA, true, 8000, 22000);
		UInstancedStaticMeshComponent* ISMB = MakeScanISM(Director, Root, MeshB, MatB, true, 28000, 42000);
		if (!ISMA || !ISMB) return false;

		int32 CountA = 0, CountB = 0;
		for (int32 I = 0; I < NumTrees; ++I)
		{
			const FTreeDef& T = Trees[I];
			const bool bHero = (I == 0);
			UStaticMesh* Mesh = bHero ? MeshB : MeshA;
			UInstancedStaticMeshComponent* ISM = bHero ? ISMB : ISMA;
			const float MeshH = FMath::Max(1.0f, bHero ? HeightB : HeightA);
			const float TargetH = FMath::Clamp(T.H * 100.0f, 200.0f, 1300.0f);
			const float Sc = TargetH / MeshH;
			const float GroundZ = ThreeBodyLand::VisualHeightM(T.X, T.Z) * 100.0f;
			const float Sink = bHero ? 9.0f : 5.0f;
			const float MinZ = Mesh->GetBoundingBox().Min.Z * Sc;
			float YawDeg;
			if (bHero)
			{
				// Lean the hero scan toward the B campfire area (west-northwest of the tree).
				YawDeg = 230.0f;
			}
			else
			{
				YawDeg = FMath::Fmod(37.0f + I * 67.3f + T.X * 0.37f + T.Z * 0.53f, 360.0f);
				if (YawDeg < 0.0f) YawDeg += 360.0f;
			}
			const FVector Loc(T.X * 100.0f, T.Z * 100.0f, GroundZ - Sink - MinZ);
			ISM->AddInstance(FTransform(FRotator(0.0f, YawDeg, 0.0f), Loc, FVector(Sc)), false);
			if (bHero) ++CountB; else ++CountA;
		}
		UE_LOG(LogThreeBody, Log, TEXT("[OpeningArt] 枯树已替换为扫描网格：主树 %d（DeadTreeB H=%.0fcm）+ 外围 %d（DeadTreeA H=%.0fcm）；主干碰撞保持原样。"),
			CountB, HeightB, CountA, HeightA);
		return (CountA + CountB) > 0;
	}

	// ========================================================================
	// 5. 旧低模枯草识别（清空实例并隐藏，不销毁组件、不改 Landscape.cpp）
	// ========================================================================
	inline int32 HideLegacyDryGrass(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return 0;
		UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
		if (!Cube) return 0;
		const uint32 LegacyHex[4] = { 0xA8946Au, 0xBFAF86u, 0x7C7252u, 0x6B6048u };
		FLinearColor Targets[4];
		for (int32 I = 0; I < 4; ++I) Targets[I] = ThreeBody::FromHex(LegacyHex[I]);

		TArray<UInstancedStaticMeshComponent*> Candidates;
		TArray<UActorComponent*> Owned;
		Director->GetComponents(Owned);
		for (UActorComponent* AC : Owned)
		{
			if (UInstancedStaticMeshComponent* ISM = Cast<UInstancedStaticMeshComponent>(AC)) Candidates.AddUnique(ISM);
		}
		if (USceneComponent* RootComp = Director->GetRootComponent())
		{
			TArray<USceneComponent*> Children;
			RootComp->GetChildrenComponents(true, Children);
			for (USceneComponent* C : Children)
			{
				if (UInstancedStaticMeshComponent* ISM = Cast<UInstancedStaticMeshComponent>(C)) Candidates.AddUnique(ISM);
			}
		}

		int32 Hidden = 0;
		for (UInstancedStaticMeshComponent* ISM : Candidates)
		{
			if (!ISM || ISM->GetStaticMesh() != Cube || ISM->ComponentHasTag(ManagedTag())) continue;
			UMaterialInstanceDynamic* MID = Cast<UMaterialInstanceDynamic>(ISM->GetMaterial(0));
			if (!MID) continue;
			const FLinearColor C = MID->K2_GetVectorParameterValue(LegacyGrassColorParam());
			bool bMatch = false;
			for (int32 I = 0; I < 4; ++I)
			{
				const FLinearColor& T = Targets[I];
				if (FMath::Abs(C.R - T.R) < 0.004f && FMath::Abs(C.G - T.G) < 0.004f && FMath::Abs(C.B - T.B) < 0.004f)
				{
					bMatch = true;
					break;
				}
			}
			if (!bMatch) continue;
			ISM->ClearInstances();
			ISM->SetVisibility(false, true);
			++Hidden;
		}
		return Hidden;
	}

	// ========================================================================
	// 6. A–B 焦点区枯草 · 原扫描枯草 LOD1（ISM 实例；低开销、无碰撞/无投影/带剔除）
	// ========================================================================
	inline int32 BuildDryGrass(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return 0;
		USceneComponent* Root = Director->GetRootComponent();
		if (!Root) return 0;

		const TCHAR* MeshNames[4] = {
			TEXT("SM_OpeningArt_GrassA"), TEXT("SM_OpeningArt_GrassB"),
			TEXT("SM_OpeningArt_GrassC"), TEXT("SM_OpeningArt_GrassD")
		};
		const float ExpectedMinH[4] = { 26.0f, 24.0f, 20.0f, 5.0f };
		const float ExpectedMaxH[4] = { 42.0f, 36.0f, 30.0f, 10.0f };
		UMaterialInterface* Mat = LoadOpeningMaterial(TEXT("MI_OpeningArt_Grass"));
		if (!Mat)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 枯草材质缺失（MI_OpeningArt_Grass），保留原低模枯草。"));
			return 0;
		}
		UStaticMesh* Meshes[4] = { nullptr, nullptr, nullptr, nullptr };
		UInstancedStaticMeshComponent* ISMs[4] = { nullptr, nullptr, nullptr, nullptr };
		for (int32 V = 0; V < 4; ++V)
		{
			Meshes[V] = LoadOpeningMesh(MeshNames[V]);
			if (!Meshes[V]) continue;
			const float H = MeshHeightCm(Meshes[V]);
			if (H < ExpectedMinH[V] || H > ExpectedMaxH[V])
			{
				UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 枯草网格 %s 高度异常 %.1fcm，跳过该变体。"), MeshNames[V], H);
				Meshes[V] = nullptr;
				continue;
			}
			ISMs[V] = MakeScanISM(Director, Root, Meshes[V], Mat, false, 2600, 11000);
		}
		int32 Available = 0;
		for (int32 V = 0; V < 4; ++V) if (ISMs[V]) ++Available;
		if (Available == 0)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 枯草扫描网格全部缺失，保留原低模枯草。"));
			return 0;
		}

		using namespace ThreeBodyWorldData;
		const float BoxX = -693.04f, BoxZ = 194.00f; // EnsureWorld 木箱近似中心（仅用于草散布避让）

		auto IsClearForGrass = [&](float X, float Zm) -> bool
		{
			if (X < -752.0f || X > -425.0f || Zm < 18.0f || Zm > 288.0f) return false;
			if (ThreeBody::LakeQMin(X, Zm) < 1.28f) return false;
			if (ThreeBody::SlopeAt(X, Zm) > 0.36f) return false;
			if (ThreeBody::RouteDist(X, Zm) < 2.10f) return false;
			if (ThreeBodyLand::DistanceToTrail(X, Zm) < 0.72f) return false;
			for (int32 I = 0; I < NumTrees; ++I)
			{
				const FTreeDef& T = Trees[I];
				const float Dx = X - T.X, Dz = Zm - T.Z;
				const float R = FMath::Max(0.80f, T.CollideRadius + 0.45f);
				if (Dx * Dx + Dz * Dz < R * R) return false;
			}
			for (int32 I = 0; I < NumWoodPickups; ++I)
			{
				const FPickupDef& P = WoodPickups[I];
				const float Dx = X - P.X, Dz = Zm - P.Z;
				if (Dx * Dx + Dz * Dz < 1.0f * 1.0f) return false;
			}
			for (int32 I = 0; I < NumFires; ++I)
			{
				const FFireDef& F = Fires[I];
				const float Dx = X - F.X, Dz = Zm - F.Z;
				const float R = (F.StyleId == 0) ? 2.25f : 1.20f;
				if (Dx * Dx + Dz * Dz < R * R) return false;
			}
			auto NearPoint = [&](float Px, float Pz, float R) -> bool
			{
				const float Dx = X - Px, Dz = Zm - Pz;
				return Dx * Dx + Dz * Dz < R * R;
			};
			if (NearPoint(-704.0f, 204.0f, 2.8f)) return false; // A 出生点
			if (NearPoint(-692.0f, 195.0f, 2.6f)) return false; // 周文王
			if (NearPoint(-686.0f, 198.0f, 2.4f)) return false; // 追随者
			if (NearPoint(BoxX, BoxZ, 2.3f)) return false;       // 五层流沙木箱
			if (NearPoint(-492.0f, 90.0f, 1.8f)) return false;   // B 出生点/金线交汇
			return true;
		};

		FRandomStream Rng(0x0A71A27);
		int32 Placed = 0;
		int32 PerVariant[4] = { 0, 0, 0, 0 };
		TArray<FVector> Recent;
		Recent.Reserve(256);

		auto PickVariant = [&]() -> int32
		{
			const float R = Rng.FRand();
			int32 Want = (R < 0.32f) ? 0 : ((R < 0.58f) ? 1 : ((R < 0.83f) ? 2 : 3));
			for (int32 K = 0; K < 4; ++K)
			{
				const int32 V = (Want + K) % 4;
				if (ISMs[V]) return V;
			}
			return -1;
		};

		auto TryPlace = [&](float X, float Zm, float SMin, float SMax, bool bCluster) -> bool
		{
			if (Placed >= 230) return false;
			if (!IsClearForGrass(X, Zm)) return false;
			for (const FVector& Q : Recent)
			{
				const float Dx = static_cast<float>(X - Q.X), Dz = static_cast<float>(Zm - Q.Y);
				if (Dx * Dx + Dz * Dz < 0.22f * 0.22f) return false;
			}
			const int32 V = PickVariant();
			if (V < 0 || !ISMs[V]) return false;
			const float GroundZ = ThreeBodyLand::VisualHeightM(X, Zm) * 100.0f - 1.6f;
			const float Sc = Rng.FRandRange(SMin, SMax);
			const float Yaw = Rng.FRandRange(0.0f, 360.0f);
			ISMs[V]->AddInstance(FTransform(FRotator(0.0f, Yaw, 0.0f), FVector(X * 100.0f, Zm * 100.0f, GroundZ), FVector(Sc)), false);
			Recent.Add(FVector(X, Zm, 0.0f));
			++PerVariant[V];
			++Placed;
			if (bCluster && Placed < 230 && Rng.FRand() < 0.45f)
			{
				const float A = Rng.FRandRange(0.0f, 2.0f * PI);
				const float D = Rng.FRandRange(0.22f, 0.55f);
				const float X2 = X + FMath::Cos(A) * D, Z2 = Zm + FMath::Sin(A) * D;
				bool bTooClose = false;
				for (const FVector& Q : Recent)
				{
					const float Dx = static_cast<float>(X2 - Q.X), Dz = static_cast<float>(Z2 - Q.Y);
					if (Dx * Dx + Dz * Dz < 0.30f * 0.30f) { bTooClose = true; break; }
				}
				if (!bTooClose && IsClearForGrass(X2, Z2))
				{
					const int32 V2 = PickVariant();
					if (V2 >= 0 && ISMs[V2])
					{
						const float G2 = ThreeBodyLand::VisualHeightM(X2, Z2) * 100.0f - 1.6f;
						ISMs[V2]->AddInstance(FTransform(FRotator(0.0f, Rng.FRandRange(0.0f, 360.0f), 0.0f),
							FVector(X2 * 100.0f, Z2 * 100.0f, G2), FVector(Rng.FRandRange(SMin, SMax))), false);
						Recent.Add(FVector(X2, Z2, 0.0f));
						++PerVariant[V2];
						++Placed;
					}
				}
			}
			return true;
		};

		// A. A 出生点 / 周文王四周（避开箱子、双人、出生点、脚印与金线）
		for (int32 Attempt = 0; Attempt < 420 && Placed < 52; ++Attempt)
		{
			const float A = Rng.FRandRange(0.0f, 2.0f * PI);
			const float R = 26.0f * FMath::Sqrt(Rng.FRand());
			TryPlace(-694.0f + FMath::Cos(A) * R, 199.0f + FMath::Sin(A) * R, 0.88f, 1.36f, true);
		}

		// B. A→B 金线走廊两侧（沿金线前 4 段散开 2.3–8.0m，草簇围着路外缘走）
		const FPoint2 Gold[5] = {
			{ -704.0f, 204.0f }, { -656.0f, 183.0f }, { -610.0f, 104.0f },
			{ -538.0f, 126.0f }, { -496.0f, 92.0f }
		};
		const int32 BeforeCorridor = Placed;
		for (int32 Attempt = 0; Attempt < 1000 && Placed < 146; ++Attempt)
		{
			const int32 Seg = Rng.RandRange(0, 3);
			const float T = Rng.FRand();
			const float Ax = Gold[Seg].X, Az = Gold[Seg].Z;
			const float Bx = Gold[Seg + 1].X, Bz = Gold[Seg + 1].Z;
			float Tx = Bx - Ax, Tz = Bz - Az;
			const float Len = FMath::Sqrt(Tx * Tx + Tz * Tz);
			if (Len < 0.01f) continue;
			Tx /= Len; Tz /= Len;
			const float Side = (Rng.FRand() < 0.5f) ? -1.0f : 1.0f;
			const float Lat = Side * Rng.FRandRange(2.3f, 8.0f);
			const float X = Ax + Tx * Len * T - Tz * Lat;
			const float Zm = Az + Tz * Len * T + Tx * Lat;
			TryPlace(X, Zm, 0.86f, 1.34f, true);
		}
		const int32 CorridorCount = Placed - BeforeCorridor;

		// C. B 枯树火场四周（避开火塘石圈、主树根部、3 捆碎柴与道路）
		for (int32 Attempt = 0; Attempt < 650 && Placed < 214; ++Attempt)
		{
			const float A = Rng.FRandRange(0.0f, 2.0f * PI);
			const float R = 27.0f * FMath::Sqrt(Rng.FRand());
			TryPlace(-496.0f + FMath::Cos(A) * R, 91.0f + FMath::Sin(A) * R, 0.90f, 1.38f, true);
		}

		if (Placed == 0) return 0;
		const int32 Hidden = HideLegacyDryGrass(Director);
		UE_LOG(LogThreeBody, Log, TEXT("[OpeningArt] A–B 枯草已替换为扫描枯草 LOD1：%d 株（A区 %d / 走廊 %d / 火场 %d；变体 %d/%d/%d/%d）；旧低模草 ISM 隐藏 %d 个。"),
			Placed, BeforeCorridor, CorridorCount, Placed - BeforeCorridor - CorridorCount,
			PerVariant[0], PerVariant[1], PerVariant[2], PerVariant[3], Hidden);
		if (Hidden == 0)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[OpeningArt] 未匹配到旧低模枯草 ISM（可能已由其它分工替换）；扫描枯草已追加。"));
		}
		return Placed;
	}

	/** BuildWorld 末尾调用：只负责 A–B 扫描枯草与隐藏旧低模草；树/枝/拾柴由对应钩子在各搭建位置调用。 */
	inline void Build(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		BuildDryGrass(Director);
	}
}
