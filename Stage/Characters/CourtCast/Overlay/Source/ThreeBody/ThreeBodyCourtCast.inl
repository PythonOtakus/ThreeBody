#pragma once

// CourtCast: real-asset replacement for the 28 rope-pulling guards and the dry-warehouse guard.
// Included only by ThreeBodyWorldDirector.cpp (private non-reflected implementation, Live Coding friendly).
// - Does not modify ThreeBodyGuardPass01 (cave-gate real guards stay untouched), King Zhou, Wenwang, Bo or Hero.
// - 28 pullers = 7 phase-mother stations x 4 guards. Each station has 1 hidden source + 1 mother body/head
//   (native AnimationSingleNode -> ABP_Guard retarget) and 3 LeaderPose follower bodies/heads (no anim ticks).
// - No Groom, no morph updates and no cloth simulation on any puller. Only the single warehouse guard keeps
//   its original full appearance (including 2 Grooms with simulation disabled, cloth still off).
// - Shared assets are loaded once on demand; runtime state is cleared on ResetDirector and OnWorldCleanup.

#include "CoreMinimal.h"
#include "ThreeBody.h"
#include "Engine/World.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkinnedAsset.h"
#include "Engine/SkinnedAssetCommon.h"
#include "Engine/Texture.h"
#include "Engine/TextureRenderTarget2D.h"
#include "TextureResource.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimInstance.h"
#include "Animation/Skeleton.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstance.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "CanvasItem.h"
#include "CanvasTypes.h"
#include "UObject/GCObject.h"
#include "UObject/UObjectGlobals.h"
#include "Misc/App.h"
#include "HAL/PlatformTime.h"

namespace ThreeBodyCourtCast
{
	static const TCHAR* kSourceMeshPath = TEXT("/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Quinn_Simple.SKM_Quinn_Simple");
	static const TCHAR* kSourceFallbackPath = TEXT("/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Manny_Simple.SKM_Manny_Simple");
	static const TCHAR* kBodyMeshPath = TEXT("/Game/Guard/Characters/Guard/SK_Guard.SK_Guard");
	static const TCHAR* kHeadMeshPath = TEXT("/Game/Guard/Characters/Guard/SK_Guard_Head.SK_Guard_Head");
	static const TCHAR* kAnimBlueprintPath = TEXT("/Game/Guard/Blueprints/ABP_Guard.ABP_Guard_C");
	static const TCHAR* kIdleAnimPath = TEXT("/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle");
	static const TCHAR* kRopeAnimPath = TEXT("/Game/Guard/CourtCast/Anims/CC_RopePull_Loop.CC_RopePull_Loop");
	static const TCHAR* kGroom1Path = TEXT("/Game/Guard/Characters/Guard/GRM_Guard1.GRM_Guard1");
	static const TCHAR* kGroom1BindPath = TEXT("/Game/Guard/Characters/Guard/GRM_Guard1_Binding.GRM_Guard1_Binding");
	static const TCHAR* kGroom2Path = TEXT("/Game/Guard/Characters/Guard/GRM_Guard2.GRM_Guard2");
	static const TCHAR* kGroom2BindPath = TEXT("/Game/Guard/Characters/Guard/GRM_Guard2_Binding.GRM_Guard2_Binding");

	static constexpr int32 kNumStations = 7;
	static constexpr int32 kGuardsPerStation = 4;
	static constexpr int32 kNumPullers = kNumStations * kGuardsPerStation;
	static constexpr float kPreloadRadiusCm = 12500.0f;
	static constexpr float kStationActiveRadiusCm = 10000.0f;
	static constexpr float kStationHysteresisCm = 900.0f;
	static constexpr float kWarehousePreloadRadiusCm = 12500.0f;
	static constexpr float kWarehouseActiveRadiusCm = 11000.0f;
	static constexpr float kTintResolution = 256.0f;

	// Station phase offsets (seconds) and slight rate multipliers relative to the pendulum half-period.
	// Peak pull frame (2.0 s) is aligned with pendulum extremes; offsets create human stagger/off-beat.
	static const float kStationPhaseSec[kNumStations] = { 0.00f, 0.06f, -0.05f, 0.14f, -0.10f, 0.03f, -0.16f };
	static const float kStationRateMul[kNumStations] = { 1.000f, 1.003f, 0.997f, 1.006f, 0.995f, 1.002f, 0.992f };

	inline FString NormPath(const FString& InPath)
	{
		FString P = InPath;
		if (P.IsEmpty()) return P;
		const int32 Slash = P.Find(TEXT("/"), ESearchCase::IgnoreCase, ESearchDir::FromEnd);
		const FString Leaf = (Slash != INDEX_NONE) ? P.Mid(Slash + 1) : P;
		if (!Leaf.Contains(TEXT("."))) P = P + TEXT(".") + Leaf;
		return P;
	}

	struct FGCHolder : public FGCObject
	{
		TArray<TObjectPtr<UObject>> Objects;

		virtual void AddReferencedObjects(FReferenceCollector& Collector) override
		{
			for (TObjectPtr<UObject>& Obj : Objects)
			{
				if (Obj) Collector.AddReferencedObject(Obj);
			}
		}
		virtual FString GetReferencerName() const override { return TEXT("ThreeBodyCourtCastGC"); }
		void ResetObjects() { Objects.Empty(); }
	};

	struct FAssets
	{
		bool bAttempted = false;
		bool bLoaded = false;
		bool bRopeCustom = false;
		USkeletalMesh* SourceMesh = nullptr;
		USkeletalMesh* BodyMesh = nullptr;
		USkeletalMesh* HeadMesh = nullptr;
		UClass* AnimBlueprintClass = nullptr;
		UAnimSequence* IdleSeq = nullptr;
		UAnimSequence* RopeSeq = nullptr;
		FString RopeAnimPath;
		UObject* GroomAssets[2] = { nullptr, nullptr };
		UObject* GroomBindings[2] = { nullptr, nullptr };
		UMaterialInterface* PullerBodyMats[5] = { nullptr, nullptr, nullptr, nullptr, nullptr };
		int32 BodyKeySlots[5] = { INDEX_NONE, INDEX_NONE, INDEX_NONE, INDEX_NONE, INDEX_NONE };
		int32 BodyTransparentSlot = INDEX_NONE;
		int32 HeadKeepSlots[2] = { INDEX_NONE, INDEX_NONE };
		int32 HeadMicroSlots[4] = { INDEX_NONE, INDEX_NONE, INDEX_NONE, INDEX_NONE };
	};

	struct FGuardSlot
	{
		TWeakObjectPtr<USceneComponent> Root;
		TWeakObjectPtr<USkeletalMeshComponent> Body;
		TWeakObjectPtr<USkeletalMeshComponent> Head;
	};

	struct FStationState
	{
		int32 Index = -1;
		FGuardSlot Guards[kGuardsPerStation];
		TWeakObjectPtr<USkeletalMeshComponent> Source;
		TWeakObjectPtr<USkeletalMeshComponent> MotherBody;
		TWeakObjectPtr<USkeletalMeshComponent> MotherHead;
		FVector CenterCm = FVector::ZeroVector;
		float PhaseSec = 0.0f;
		float RateMul = 1.0f;
		float PlayRate = 1.0f;
		float AnimLen = 4.0f;
		bool bBuilt = false;
		bool bActive = false;
		bool bVisibilityInit = false;
		bool bLoggedActive = false;
	};

	struct FWarehouseState
	{
		TWeakObjectPtr<USceneComponent> Root;
		TWeakObjectPtr<USkeletalMeshComponent> Source;
		TWeakObjectPtr<USkeletalMeshComponent> Body;
		TWeakObjectPtr<USkeletalMeshComponent> Head;
		TArray<TWeakObjectPtr<USceneComponent>> Grooms;
		FVector FeetCm = FVector::ZeroVector;
		bool bBuilt = false;
		bool bActive = false;
		bool bVisibilityInit = false;
		bool bLoggedActive = false;
	};

	struct FRuntime
	{
		TWeakObjectPtr<AThreeBodyWorldDirector> Director;
		TWeakObjectPtr<UWorld> World;
		FGCHolder GC;
		FAssets Assets;
		FStationState Stations[kNumStations];
		FWarehouseState Warehouse;
		bool bBuiltPullers = false;
		bool bBuiltWarehouse = false;
		bool bLoggedDeferred = false;
		float LastTickTime = -1.0f;
	};

	inline TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>>& RuntimeMap()
	{
		static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>> Map;
		return Map;
	}

	inline TSharedPtr<FRuntime> FindRuntime(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return nullptr;
		TSharedPtr<FRuntime>* Found = RuntimeMap().Find(TWeakObjectPtr<AThreeBodyWorldDirector>(Director));
		return Found ? *Found : nullptr;
	}

	inline void ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector> Key, bool bDestroyVisuals);

	inline void EnsureWorldCleanupDelegate()
	{
		static FDelegateHandle Handle;
		if (Handle.IsValid()) return;
		Handle = FWorldDelegates::OnWorldCleanup.AddLambda([](UWorld* CleanedWorld, bool, bool)
		{
			if (!CleanedWorld) return;
			TArray<TWeakObjectPtr<AThreeBodyWorldDirector>> ToRelease;
			for (auto& Pair : RuntimeMap())
			{
				if (Pair.Value.IsValid() && Pair.Value->World.Get() == CleanedWorld)
				{
					ToRelease.Add(Pair.Key);
				}
			}
			for (const TWeakObjectPtr<AThreeBodyWorldDirector>& Key : ToRelease)
			{
				ReleaseRuntime(Key, false);
			}
		});
	}

	// ------------------------------------------------------------------ resource helpers
	inline USkeletalMesh* LoadSkel(const FString& Path, FGCHolder& GC)
	{
		if (Path.IsEmpty()) return nullptr;
		USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr, *NormPath(Path));
		if (Mesh) GC.Objects.AddUnique(Mesh);
		return Mesh;
	}

	inline UObject* LoadObj(const FString& Path, FGCHolder& GC)
	{
		if (Path.IsEmpty()) return nullptr;
		UObject* Obj = LoadObject<UObject>(nullptr, *NormPath(Path));
		if (Obj) GC.Objects.AddUnique(Obj);
		return Obj;
	}

	inline UClass* LoadCls(const FString& Path, FGCHolder& GC)
	{
		if (Path.IsEmpty()) return nullptr;
		UClass* Cls = LoadClass<UAnimInstance>(nullptr, *NormPath(Path));
		if (Cls) GC.Objects.AddUnique(Cls);
		return Cls;
	}

	inline bool IsUsableSourceMesh(const USkeletalMesh* Mesh)
	{
		if (!Mesh) return false;
		const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
		if (Ref.GetRawBoneNum() < 20) return false;
		return Ref.FindBoneIndex(FName(TEXT("pelvis"))) != INDEX_NONE
			&& Ref.FindBoneIndex(FName(TEXT("spine_03"))) != INDEX_NONE
			&& Ref.FindBoneIndex(FName(TEXT("hand_l"))) != INDEX_NONE
			&& Ref.FindBoneIndex(FName(TEXT("head"))) != INDEX_NONE;
	}

	inline int32 FindMeshSlot(const USkeletalMesh* Mesh, const TCHAR* Needle)
	{
		if (!Mesh || !Needle) return INDEX_NONE;
		const TArray<FSkeletalMaterial>& Mats = Mesh->GetMaterials();
		for (int32 I = 0; I < Mats.Num(); ++I)
		{
			const FString SlotName = Mats[I].MaterialSlotName.ToString();
			const FString MatName = Mats[I].MaterialInterface ? Mats[I].MaterialInterface->GetName() : FString();
			if (SlotName.Contains(Needle, ESearchCase::IgnoreCase) || MatName.Contains(Needle, ESearchCase::IgnoreCase))
			{
				return I;
			}
		}
		return INDEX_NONE;
	}

	inline void HideMaterialSlot(USkeletalMeshComponent* Comp, int32 Slot)
	{
		if (!Comp || Slot == INDEX_NONE) return;
		const USkeletalMesh* SkelMesh = Cast<USkeletalMesh>(Comp->GetSkinnedAsset());
		if (!SkelMesh) return;
		const FSkeletalMeshLODInfo* LODInfo = SkelMesh->GetLODInfo(0);
		if (LODInfo && LODInfo->LODMaterialMap.Num() > 0)
		{
			for (int32 S = 0; S < LODInfo->LODMaterialMap.Num(); ++S)
			{
				const int32 Mapped = LODInfo->LODMaterialMap[S];
				if (Mapped == INDEX_NONE || Mapped == Slot)
				{
					Comp->ShowMaterialSection(Slot, S, false, 0);
				}
			}
		}
		else
		{
			Comp->ShowMaterialSection(Slot, 0, false, 0);
		}
	}

	inline UMaterialInstanceDynamic* CreateTintedMID(AThreeBodyWorldDirector* Director, FRuntime& RT,
		UMaterialInterface* Base, const FLinearColor& Tint, int32 Res, const TCHAR* Label)
	{
		if (!Director || !Base) return nullptr;
		UWorld* World = Director->GetWorld();
		if (!World || !FApp::CanEverRender())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyCourtCast: TINT_SKIP label=%s reason=no_render"), Label);
			return nullptr;
		}
		UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Base, Director);
		if (!MID) return nullptr;
		RT.GC.Objects.AddUnique(static_cast<UObject*>(MID));
		UTexture* SrcTex = nullptr;
		const FHashedMaterialParameterInfo BaseInfo(FName(TEXT("B")));
		if (!MID->GetTextureParameterValue(BaseInfo, SrcTex) || !SrcTex)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyCourtCast: TINT_FALLBACK label=%s base=%s reason=B_missing"), Label, *Base->GetName());
			return MID;
		}
		FTextureResource* SrcRes = SrcTex->GetResource();
		if (!SrcRes)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyCourtCast: TINT_FALLBACK label=%s base=%s reason=src_resource"), Label, *Base->GetName());
			return MID;
		}
		const int32 Size = FMath::Clamp(Res, 64, 512);
		UTextureRenderTarget2D* RTex = NewObject<UTextureRenderTarget2D>(Director);
		if (!RTex) return MID;
		RTex->RenderTargetFormat = RTF_RGBA8_SRGB;
		RTex->ClearColor = FLinearColor::Black;
		RTex->bAutoGenerateMips = false;
		RTex->InitAutoFormat(Size, Size);
		RTex->UpdateResourceImmediate(true);
		FTextureRenderTargetResource* RTRes = RTex->GameThread_GetRenderTargetResource();
		if (!RTRes) return MID;
		FCanvas Canvas(RTRes, nullptr, World, World->GetFeatureLevel());
		FCanvasTileItem Tile(FVector2D(0.0f, 0.0f), SrcRes, FVector2D(Size, Size), FVector2D(0.0f, 0.0f), FVector2D(1.0f, 1.0f), Tint);
		Tile.BlendMode = SE_BLEND_Opaque;
		Canvas.DrawItem(Tile);
		Canvas.Flush_GameThread();
		RT.GC.Objects.AddUnique(static_cast<UObject*>(RTex));
		MID->SetTextureParameterValue(FName(TEXT("B")), RTex);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: TINT_OK label=%s base=%s res=%d color=(%.2f,%.2f,%.2f)"),
			Label, *Base->GetName(), Size, Tint.R, Tint.G, Tint.B);
		return MID;
	}

	inline UClass* FindGroomComponentClass()
	{
		UClass* Cls = FindObject<UClass>(nullptr, TEXT("/Script/HairStrandsCore.GroomComponent"));
		if (!Cls) Cls = LoadObject<UClass>(nullptr, TEXT("/Script/HairStrandsCore.GroomComponent"));
		return Cls;
	}

	inline void EnsureSharedAssets(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		if (RT.Assets.bAttempted) return;
		RT.Assets.bAttempted = true;
		const double Start = FPlatformTime::Seconds();
		FAssets& A = RT.Assets;

		USkeletalMesh* Source = LoadSkel(kSourceMeshPath, RT.GC);
		if (!IsUsableSourceMesh(Source))
		{
			Source = LoadSkel(kSourceFallbackPath, RT.GC);
		}
		A.SourceMesh = IsUsableSourceMesh(Source) ? Source : nullptr;
		A.BodyMesh = LoadSkel(kBodyMeshPath, RT.GC);
		A.HeadMesh = LoadSkel(kHeadMeshPath, RT.GC);
		A.AnimBlueprintClass = LoadCls(kAnimBlueprintPath, RT.GC);
		A.IdleSeq = Cast<UAnimSequence>(LoadObj(kIdleAnimPath, RT.GC));

		UAnimSequence* Rope = LoadObject<UAnimSequence>(nullptr, *NormPath(kRopeAnimPath));
		if (Rope)
		{
			RT.GC.Objects.AddUnique(static_cast<UObject*>(Rope));
			A.RopeSeq = Rope;
			A.RopeAnimPath = Rope->GetPathName();
			A.bRopeCustom = true;
		}
		else
		{
			A.RopeSeq = A.IdleSeq;
			A.RopeAnimPath = A.IdleSeq ? A.IdleSeq->GetPathName() : FString();
			A.bRopeCustom = false;
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyCourtCast: ROPE_ANIM_MISSING path=%s fallback=%s (import Stage/CourtCast asset before merge for rope motion)"),
				kRopeAnimPath, A.IdleSeq ? kIdleAnimPath : TEXT("None"));
		}

		const USkeletalMesh* Body = A.BodyMesh;
		const USkeletalMesh* Head = A.HeadMesh;
		const bool bBodyOk = Body && Body->GetRefSkeleton().GetRawBoneNum() >= 50 && Body->GetRefSkeleton().FindBoneIndex(FName(TEXT("head"))) != INDEX_NONE;
		const bool bHeadOk = Head && Head->GetRefSkeleton().GetRawBoneNum() >= 50;
		const bool bSourceOk = A.SourceMesh != nullptr;
		const bool bAnimOk = A.AnimBlueprintClass != nullptr && A.IdleSeq != nullptr && A.RopeSeq != nullptr;

		if (Body)
		{
			static const TCHAR* BodyKeys[5] = { TEXT("M_clo"), TEXT("M_misc"), TEXT("M_pants"), TEXT("M_skirt"), TEXT("M_weapon") };
			static const TCHAR* BodyLabels[5] = { TEXT("PullerClo"), TEXT("PullerMisc"), TEXT("PullerPants"), TEXT("PullerSkirt"), TEXT("PullerWeapon") };
			static const FLinearColor Tints[5] = {
				FLinearColor(0.62f, 0.52f, 0.40f), FLinearColor(0.70f, 0.62f, 0.50f), FLinearColor(0.58f, 0.50f, 0.40f),
				FLinearColor(0.66f, 0.55f, 0.42f), FLinearColor(0.62f, 0.58f, 0.50f) };
			const TArray<FSkeletalMaterial>& Mats = Body->GetMaterials();
			for (int32 K = 0; K < 5; ++K)
			{
				const int32 Slot = FindMeshSlot(Body, BodyKeys[K]);
				A.BodyKeySlots[K] = Slot;
				UMaterialInterface* Base = (Slot != INDEX_NONE && Mats.IsValidIndex(Slot)) ? Mats[Slot].MaterialInterface : nullptr;
				if (!Base)
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyCourtCast: BODY_SLOT_MISSING key=%s slot=%d"), BodyKeys[K], Slot);
					continue;
				}
				UMaterialInstanceDynamic* MID = CreateTintedMID(Director, RT, Base, Tints[K], static_cast<int32>(kTintResolution), BodyLabels[K]);
				A.PullerBodyMats[K] = MID ? static_cast<UMaterialInterface*>(MID) : Base;
			}
			A.BodyTransparentSlot = FindMeshSlot(Body, TEXT("Transparent"));
		}
		if (Head)
		{
			A.HeadKeepSlots[0] = FindMeshSlot(Head, TEXT("MI_Guard_Head"));
			if (A.HeadKeepSlots[0] == INDEX_NONE) A.HeadKeepSlots[0] = FindMeshSlot(Head, TEXT("Guard_Head"));
			A.HeadKeepSlots[1] = FindMeshSlot(Head, TEXT("EyeR"));
			A.HeadMicroSlots[0] = FindMeshSlot(Head, TEXT("Teeth"));
			A.HeadMicroSlots[1] = FindMeshSlot(Head, TEXT("Eyelashes"));
			A.HeadMicroSlots[2] = FindMeshSlot(Head, TEXT("occlusion"));
			A.HeadMicroSlots[3] = FindMeshSlot(Head, TEXT("lacrimal"));
		}

		A.GroomAssets[0] = LoadObj(kGroom1Path, RT.GC);
		A.GroomBindings[0] = LoadObj(kGroom1BindPath, RT.GC);
		A.GroomAssets[1] = LoadObj(kGroom2Path, RT.GC);
		A.GroomBindings[1] = LoadObj(kGroom2BindPath, RT.GC);

		A.bLoaded = bSourceOk && bBodyOk && bHeadOk && bAnimOk;
		const double ElapsedMs = (FPlatformTime::Seconds() - Start) * 1000.0;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: LOAD_SHARED elapsed_ms=%.1f loaded=%d source=%s source_bones=%d body=%s body_bones=%d body_lods=%d head=%s head_bones=%d head_lods=%d head_morphs=%d abp=%s rope_custom=%d rope_len=%.3fs idle_len=%.3fs body_slots=(%d,%d,%d,%d,%d,transparent=%d) head_slots=(keep=%d,%d micro=%d,%d,%d,%d) grooms_warehouse=%d/%d"),
			ElapsedMs, A.bLoaded ? 1 : 0,
			A.SourceMesh ? *A.SourceMesh->GetPathName() : TEXT("None"), A.SourceMesh ? A.SourceMesh->GetRefSkeleton().GetRawBoneNum() : 0,
			Body ? *Body->GetPathName() : TEXT("None"), Body ? Body->GetRefSkeleton().GetRawBoneNum() : 0, Body ? Body->GetLODNum() : 0,
			Head ? *Head->GetPathName() : TEXT("None"), Head ? Head->GetRefSkeleton().GetRawBoneNum() : 0, Head ? Head->GetLODNum() : 0,
			Head ? Head->GetMorphTargets().Num() : 0,
			A.AnimBlueprintClass ? *A.AnimBlueprintClass->GetPathName() : TEXT("None"), A.bRopeCustom ? 1 : 0,
			A.RopeSeq ? A.RopeSeq->GetPlayLength() : 0.0f, A.IdleSeq ? A.IdleSeq->GetPlayLength() : 0.0f,
			A.BodyKeySlots[0], A.BodyKeySlots[1], A.BodyKeySlots[2], A.BodyKeySlots[3], A.BodyKeySlots[4], A.BodyTransparentSlot,
			A.HeadKeepSlots[0], A.HeadKeepSlots[1], A.HeadMicroSlots[0], A.HeadMicroSlots[1], A.HeadMicroSlots[2], A.HeadMicroSlots[3],
			(A.GroomAssets[0] && A.GroomBindings[0]) ? 1 : 0, (A.GroomAssets[1] && A.GroomBindings[1]) ? 1 : 0);
		if (!A.bLoaded)
		{
			UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyCourtCast: LOAD_INCOMPLETE source_ok=%d body_ok=%d head_ok=%d abp_ok=%d idle_ok=%d rope_ok=%d"),
				bSourceOk ? 1 : 0, bBodyOk ? 1 : 0, bHeadOk ? 1 : 0, A.AnimBlueprintClass ? 1 : 0, A.IdleSeq ? 1 : 0, A.RopeSeq ? 1 : 0);
		}
	}

	// ------------------------------------------------------------------ mesh/component helpers
	inline void ConfigureSkeletalCommon(USkeletalMeshComponent* C, bool bCastShadow)
	{
		if (!C) return;
		C->bAllowClothActors = false;
		C->bDisableClothSimulation = true;
		C->bEnableUpdateRateOptimizations = false;
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetSimulatePhysics(false);
		C->SetEnableGravity(false);
		C->SetCanEverAffectNavigation(false);
		C->SetReceivesDecals(false);
		C->SetCastShadow(bCastShadow);
	}

	inline void ApplyPullerVisuals(const FRuntime& RT, USkeletalMeshComponent* Body, USkeletalMeshComponent* Head)
	{
		const FAssets& A = RT.Assets;
		if (Body)
		{
			for (int32 K = 0; K < 5; ++K)
			{
				if (A.BodyKeySlots[K] != INDEX_NONE && A.PullerBodyMats[K])
				{
					Body->SetMaterial(A.BodyKeySlots[K], A.PullerBodyMats[K]);
				}
			}
			if (A.BodyTransparentSlot != INDEX_NONE) HideMaterialSlot(Body, A.BodyTransparentSlot);
		}
		if (Head)
		{
			for (int32 K = 0; K < 4; ++K)
			{
				if (A.HeadMicroSlots[K] != INDEX_NONE) HideMaterialSlot(Head, A.HeadMicroSlots[K]);
			}
		}
	}

	inline void ApplyForcedLODOnce(USkeletalMeshComponent* C)
	{
		if (!C) return;
		const int32 NumLODs = FMath::Max(1, C->GetNumLODs());
		C->SetForcedLOD(FMath::Clamp(1, 1, NumLODs));
	}

	inline FString UniqueCompName(AThreeBodyWorldDirector* Director, const FString& Base)
	{
		return MakeUniqueObjectName(Director, USkeletalMeshComponent::StaticClass(), FName(*Base)).ToString();
	}

	// Compute lateral shift to place guard hands on the rope line (row 0 is offset from the rope line).
	inline void ComputeRopeAlignmentCm(const USceneComponent* WorkerRoot, int32 Station, float& OutLateralCm, float& OutHeightDeltaCm)
	{
		OutLateralCm = 0.0f;
		OutHeightDeltaCm = 0.0f;
		if (!WorkerRoot) return;
		const int32 SIdx = FMath::Clamp(Station, 0, ThreeBodyWorldData::NumWorkerStations - 1);
		const ThreeBodyWorldData::FWorkerStation& W = ThreeBodyWorldData::WorkerStations[SIdx];
		const float HandX = W.X + 0.34f;
		const float HandZ = W.Z + 1.9f;
		const float EndZ = W.Z + 4.6f;
		const FVector PCm(W.X * 100.0f, W.Z * 100.0f, (W.Ground + 1.12f) * 100.0f);
		const FVector HCm(HandX * 100.0f, HandZ * 100.0f, (ThreeBody::TerrainHeightM(HandX, HandZ) + 1.08f) * 100.0f);
		const FVector ECm(HandX * 100.0f, EndZ * 100.0f, (ThreeBody::TerrainHeightM(HandX, EndZ) + 1.02f) * 100.0f);
		const FTransform RootT = WorkerRoot->GetComponentTransform();
		const FVector P = RootT.InverseTransformPosition(PCm);
		const FVector H = RootT.InverseTransformPosition(HCm);
		const FVector E = RootT.InverseTransformPosition(ECm);
		const float QueryX = 33.0f; // hand centre forward distance (cm, local +X)
		FVector Best = FVector::ZeroVector;
		float BestScore = TNumericLimits<float>::Max();
		auto Consider = [&](const FVector& A, const FVector& B)
		{
			const float DX = B.X - A.X;
			if (FMath::Abs(DX) < 1e-3f) return;
			const float T = (QueryX - A.X) / DX;
			if (T < 0.0f || T > 1.0f) return;
			const FVector Q = FMath::Lerp(A, B, T);
			const float Score = FMath::Abs(Q.Y) + FMath::Abs(Q.Z - 105.0f) * 0.25f;
			if (Score < BestScore)
			{
				BestScore = Score;
				Best = Q;
			}
		};
		Consider(P, H);
		Consider(H, E);
		if (BestScore < TNumericLimits<float>::Max())
		{
			OutLateralCm = FMath::Clamp(Best.Y, -45.0f, 45.0f);
			OutHeightDeltaCm = Best.Z - 105.0f;
		}
	}

	// ------------------------------------------------------------------ build pullers
	inline void BuildStation(AThreeBodyWorldDirector* Director, FRuntime& RT, FStationState& S)
	{
		if (!Director || S.bBuilt || !RT.Assets.bLoaded) return;
		const FAssets& A = RT.Assets;
		for (int32 R = 0; R < kGuardsPerStation; ++R)
		{
			if (!S.Guards[R].Root.IsValid())
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyCourtCast: STATION_SKIP station=%d missing_root_row=%d"), S.Index, R);
				return;
			}
		}
		float Lat[kGuardsPerStation] = { 0, 0, 0, 0 };
		float HDelta[kGuardsPerStation] = { 0, 0, 0, 0 };
		for (int32 R = 0; R < kGuardsPerStation; ++R)
		{
			ComputeRopeAlignmentCm(S.Guards[R].Root.Get(), S.Index, Lat[R], HDelta[R]);
		}

		// 1) Hidden retarget source on row 0 (native AnimationSingleNode plays CC_RopePull_Loop).
		USkeletalMeshComponent* Source = NewObject<USkeletalMeshComponent>(Director,
			FName(*UniqueCompName(Director, FString::Printf(TEXT("CourtS%d_Source"), S.Index))));
		Source->SetMobility(EComponentMobility::Movable);
		Source->SetupAttachment(S.Guards[0].Root.Get());
		Source->SetRelativeLocationAndRotation(FVector(0.0f, Lat[0], 0.0f), FRotator(0.0f, -90.0f, 0.0f));
		Source->SetSkeletalMeshAsset(A.SourceMesh);
		ConfigureSkeletalCommon(Source, false);
		Source->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
		Source->RegisterComponent();
		Source->SetVisibility(false, false);
		Source->SetHiddenInGame(true, false);
		Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		const float AnimLen = FMath::Max(0.1f, A.RopeSeq ? A.RopeSeq->GetPlayLength() : 1.0f);
		S.AnimLen = AnimLen;
		S.PhaseSec = A.bRopeCustom ? kStationPhaseSec[FMath::Clamp(S.Index, 0, kNumStations - 1)] : 0.0f;
		S.RateMul = A.bRopeCustom ? kStationRateMul[FMath::Clamp(S.Index, 0, kNumStations - 1)] : 1.0f;
		const float HalfPendulum = 0.5f * ThreeBody::PendulumPeriodSeconds();
		S.PlayRate = A.bRopeCustom ? FMath::Clamp((HalfPendulum / AnimLen) * S.RateMul, 0.2f, 3.0f) : 1.0f;
		Source->PlayAnimation(A.RopeSeq, true);
		Source->SetPlayRate(S.PlayRate);
		S.Source = Source;

		// 2) Mother (row 0): real SK_Guard body + SK_Guard_Head leader, ABP_Guard retargets from Source.
		USkeletalMeshComponent* MotherBody = NewObject<USkeletalMeshComponent>(Director,
			FName(*UniqueCompName(Director, FString::Printf(TEXT("CourtS%d_R0_Body"), S.Index))));
		MotherBody->SetMobility(EComponentMobility::Movable);
		MotherBody->SetupAttachment(Source);
		MotherBody->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
		MotherBody->SetSkeletalMeshAsset(A.BodyMesh);
		ConfigureSkeletalCommon(MotherBody, true);
		MotherBody->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		MotherBody->RegisterComponent();
		MotherBody->SetAnimInstanceClass(A.AnimBlueprintClass);
		MotherBody->AddTickPrerequisiteComponent(Source);
		ApplyForcedLODOnce(MotherBody);
		ApplyPullerVisuals(RT, MotherBody, nullptr);
		S.MotherBody = MotherBody;
		S.Guards[0].Body = MotherBody;

		USkeletalMeshComponent* MotherHead = NewObject<USkeletalMeshComponent>(Director,
			FName(*UniqueCompName(Director, FString::Printf(TEXT("CourtS%d_R0_Head"), S.Index))));
		MotherHead->SetMobility(EComponentMobility::Movable);
		MotherHead->SetupAttachment(MotherBody);
		MotherHead->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
		MotherHead->SetSkeletalMeshAsset(A.HeadMesh);
		ConfigureSkeletalCommon(MotherHead, false);
		MotherHead->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		MotherHead->RegisterComponent();
		MotherHead->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		MotherHead->SetAnimation(nullptr);
		MotherHead->SetLeaderPoseComponent(MotherBody, true, false);
		ApplyForcedLODOnce(MotherHead);
		ApplyPullerVisuals(RT, nullptr, MotherHead);
		S.MotherHead = MotherHead;
		S.Guards[0].Head = MotherHead;

		// 3) Followers (rows 1..3): real meshes with official LeaderPose to mother body (no Groom/cloth/morph).
		for (int32 R = 1; R < kGuardsPerStation; ++R)
		{
			USceneComponent* Root = S.Guards[R].Root.Get();
			USkeletalMeshComponent* Body = NewObject<USkeletalMeshComponent>(Director,
				FName(*UniqueCompName(Director, FString::Printf(TEXT("CourtS%d_R%d_Body"), S.Index, R))));
			Body->SetMobility(EComponentMobility::Movable);
			Body->SetupAttachment(Root);
			Body->SetRelativeLocationAndRotation(FVector(0.0f, Lat[R], 0.0f), FRotator(0.0f, -90.0f, 0.0f));
			Body->SetSkeletalMeshAsset(A.BodyMesh);
			ConfigureSkeletalCommon(Body, true);
			Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
			Body->RegisterComponent();
			Body->SetLeaderPoseComponent(MotherBody, true, false);
			ApplyForcedLODOnce(Body);
			ApplyPullerVisuals(RT, Body, nullptr);
			S.Guards[R].Body = Body;

			USkeletalMeshComponent* Head = NewObject<USkeletalMeshComponent>(Director,
				FName(*UniqueCompName(Director, FString::Printf(TEXT("CourtS%d_R%d_Head"), S.Index, R))));
			Head->SetMobility(EComponentMobility::Movable);
			Head->SetupAttachment(Body);
			Head->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
			Head->SetSkeletalMeshAsset(A.HeadMesh);
			ConfigureSkeletalCommon(Head, false);
			Head->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
			Head->RegisterComponent();
			Head->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Head->SetAnimation(nullptr);
			Head->SetLeaderPoseComponent(MotherBody, true, false);
			ApplyForcedLODOnce(Head);
			ApplyPullerVisuals(RT, nullptr, Head);
			S.Guards[R].Head = Head;
		}

		// Start hidden; Tick toggles station significance.
		USkeletalMeshComponent* AllComps[kGuardsPerStation * 2 + 1];
		int32 NumAll = 0;
		AllComps[NumAll++] = Source;
		for (int32 R = 0; R < kGuardsPerStation; ++R)
		{
			if (USkeletalMeshComponent* B = S.Guards[R].Body.Get()) AllComps[NumAll++] = B;
			if (USkeletalMeshComponent* H = S.Guards[R].Head.Get()) AllComps[NumAll++] = H;
		}
		for (int32 I = 0; I < NumAll; ++I)
		{
			AllComps[I]->SetVisibility(false, false);
			AllComps[I]->SetComponentTickEnabled(false);
		}
		Source->SetVisibility(false, false);
		Source->SetHiddenInGame(true, false);
		S.bBuilt = true;
		S.bVisibilityInit = false;
		S.bActive = false;
		S.bLoggedActive = false;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: STATION_BUILT station=%d center=(%.1f,%.1f,%.1f) guards=4 mother=1 followers=3 grooms=0 rope_lat_cm=(%.1f,%.1f,%.1f,%.1f) rope_h_delta_cm=(%.1f,%.1f,%.1f,%.1f) phase_sec=%.2f play_rate=%.4f"),
			S.Index, S.CenterCm.X, S.CenterCm.Y, S.CenterCm.Z, Lat[0], Lat[1], Lat[2], Lat[3],
			HDelta[0], HDelta[1], HDelta[2], HDelta[3], S.PhaseSec, S.PlayRate);
	}

	inline void SetStationActive(FStationState& S, bool bActive)
	{
		if (!S.bBuilt) return;
		if (S.bVisibilityInit && S.bActive == bActive) return;
		S.bVisibilityInit = true;
		S.bActive = bActive;
		if (USkeletalMeshComponent* Source = S.Source.Get())
		{
			Source->SetVisibility(false, false);
			Source->SetHiddenInGame(true, false);
			Source->SetComponentTickEnabled(bActive);
		}
		for (int32 R = 0; R < kGuardsPerStation; ++R)
		{
			if (USkeletalMeshComponent* B = S.Guards[R].Body.Get())
			{
				B->SetVisibility(bActive, true);
				B->SetComponentTickEnabled(bActive);
			}
			if (USkeletalMeshComponent* H = S.Guards[R].Head.Get())
			{
				H->SetVisibility(bActive, true);
				H->SetComponentTickEnabled(bActive);
			}
		}
		if (bActive && !S.bLoggedActive)
		{
			S.bLoggedActive = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: STATION_ACTIVE station=%d active=1 guards=4 source_anim=1 followers_pose=3"), S.Index);
		}
	}

	// ------------------------------------------------------------------ build warehouse guard (single, full look)
	inline void BuildWarehouseGuard(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		FWarehouseState& W = RT.Warehouse;
		if (!Director || W.bBuilt || !RT.Assets.bLoaded) return;
		if (!W.Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyCourtCast: WAREHOUSE_SKIP missing_root"));
			return;
		}
		const FAssets& A = RT.Assets;
		USceneComponent* Root = W.Root.Get();

		USkeletalMeshComponent* Source = NewObject<USkeletalMeshComponent>(Director,
			FName(*UniqueCompName(Director, FString::Printf(TEXT("CourtWarehouse_Source")))));
		Source->SetMobility(EComponentMobility::Movable);
		Source->SetupAttachment(Root);
		Source->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator(0.0f, -90.0f, 0.0f));
		Source->SetSkeletalMeshAsset(A.SourceMesh);
		ConfigureSkeletalCommon(Source, false);
		Source->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
		Source->RegisterComponent();
		Source->SetVisibility(false, false);
		Source->SetHiddenInGame(true, false);
		Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Source->PlayAnimation(A.IdleSeq, true);
		Source->SetPlayRate(1.0f);
		if (A.IdleSeq && A.IdleSeq->GetPlayLength() > 0.1f)
		{
			Source->SetPosition(0.37f * A.IdleSeq->GetPlayLength(), false);
		}
		W.Source = Source;

		USkeletalMeshComponent* Body = NewObject<USkeletalMeshComponent>(Director,
			FName(*UniqueCompName(Director, FString::Printf(TEXT("CourtWarehouse_Body")))));
		Body->SetMobility(EComponentMobility::Movable);
		Body->SetupAttachment(Source);
		Body->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
		Body->SetSkeletalMeshAsset(A.BodyMesh);
		ConfigureSkeletalCommon(Body, true);
		Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		Body->RegisterComponent();
		Body->SetAnimInstanceClass(A.AnimBlueprintClass);
		Body->AddTickPrerequisiteComponent(Source);
		ApplyForcedLODOnce(Body);
		W.Body = Body;

		USkeletalMeshComponent* Head = NewObject<USkeletalMeshComponent>(Director,
			FName(*UniqueCompName(Director, FString::Printf(TEXT("CourtWarehouse_Head")))));
		Head->SetMobility(EComponentMobility::Movable);
		Head->SetupAttachment(Body);
		Head->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
		Head->SetSkeletalMeshAsset(A.HeadMesh);
		ConfigureSkeletalCommon(Head, true);
		Head->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		Head->RegisterComponent();
		Head->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Head->SetAnimation(nullptr);
		Head->SetLeaderPoseComponent(Body, true, false);
		ApplyForcedLODOnce(Head);
		W.Head = Head;

		// Two Grooms only for this single warehouse guard (simulation disabled, no shadows).
		UClass* GroomClass = FindGroomComponentClass();
		if (GroomClass)
		{
			FObjectPropertyBase* GroomAssetProp = FindFProperty<FObjectPropertyBase>(GroomClass, FName(TEXT("GroomAsset")));
			FObjectPropertyBase* BindingProp = FindFProperty<FObjectPropertyBase>(GroomClass, FName(TEXT("BindingAsset")));
			for (int32 I = 0; I < 2; ++I)
			{
				if (!A.GroomAssets[I] || !A.GroomBindings[I]) continue;
				USceneComponent* Groom = NewObject<USceneComponent>(Director, GroomClass,
					FName(*MakeUniqueObjectName(Director, GroomClass, FName(*FString::Printf(TEXT("CourtWarehouse_Groom%d"), I))).ToString()));
				if (!Groom) continue;
				Groom->SetMobility(EComponentMobility::Movable);
				Groom->SetupAttachment(Head);
				if (GroomAssetProp) GroomAssetProp->SetObjectPropertyValue_InContainer(Groom, A.GroomAssets[I]);
				if (BindingProp) BindingProp->SetObjectPropertyValue_InContainer(Groom, A.GroomBindings[I]);
				if (FStructProperty* SimProp = FindFProperty<FStructProperty>(GroomClass, FName(TEXT("SimulationSettings"))))
				{
					void* SimPtr = SimProp->ContainerPtrToValuePtr<void>(Groom);
					if (FBoolProperty* OverrideProp = FindFProperty<FBoolProperty>(SimProp->Struct, FName(TEXT("bOverrideSettings"))))
					{
						OverrideProp->SetPropertyValue_InContainer(SimPtr, true);
					}
					if (FStructProperty* SolverProp = FindFProperty<FStructProperty>(SimProp->Struct, FName(TEXT("SolverSettings"))))
					{
						void* SolverPtr = SolverProp->ContainerPtrToValuePtr<void>(SimPtr);
						if (FBoolProperty* EnableProp = FindFProperty<FBoolProperty>(SolverProp->Struct, FName(TEXT("bEnableSimulation"))))
						{
							EnableProp->SetPropertyValue_InContainer(SolverPtr, false);
						}
					}
				}
				if (UPrimitiveComponent* Prim = Cast<UPrimitiveComponent>(Groom))
				{
					Prim->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					Prim->SetGenerateOverlapEvents(false);
					Prim->SetSimulatePhysics(false);
					Prim->SetEnableGravity(false);
					Prim->SetCanEverAffectNavigation(false);
					Prim->SetReceivesDecals(false);
					Prim->SetCastShadow(false);
				}
				Groom->RegisterComponent();
				W.Grooms.Add(Groom);
			}
		}
		else
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyCourtCast: WAREHOUSE_GROOM_CLASS_MISSING /Script/HairStrandsCore.GroomComponent"));
		}

		Source->SetVisibility(false, false);
		Source->SetHiddenInGame(true, false);
		Body->SetVisibility(false, false);
		Head->SetVisibility(false, false);
		Source->SetComponentTickEnabled(false);
		Body->SetComponentTickEnabled(false);
		Head->SetComponentTickEnabled(false);
		for (const TWeakObjectPtr<USceneComponent>& GPtr : W.Grooms)
		{
			if (USceneComponent* G = GPtr.Get()) { G->SetVisibility(false, false); G->SetComponentTickEnabled(false); }
		}
		W.bBuilt = true;
		W.bVisibilityInit = false;
		W.bActive = false;
		W.bLoggedActive = false;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: WAREHOUSE_BUILT feet=(%.1f,%.1f,%.1f) grooms=%d head_slots=all body_mats=original cloth_sim=0 anim=idle"),
			W.FeetCm.X, W.FeetCm.Y, W.FeetCm.Z, W.Grooms.Num());
	}

	inline void SetWarehouseActive(FWarehouseState& W, bool bActive)
	{
		if (!W.bBuilt) return;
		if (W.bVisibilityInit && W.bActive == bActive) return;
		W.bVisibilityInit = true;
		W.bActive = bActive;
		if (USkeletalMeshComponent* Source = W.Source.Get())
		{
			Source->SetVisibility(false, false);
			Source->SetHiddenInGame(true, false);
			Source->SetComponentTickEnabled(bActive);
		}
		if (USkeletalMeshComponent* Body = W.Body.Get())
		{
			Body->SetVisibility(bActive, true);
			Body->SetComponentTickEnabled(bActive);
		}
		if (USkeletalMeshComponent* Head = W.Head.Get())
		{
			Head->SetVisibility(bActive, true);
			Head->SetComponentTickEnabled(bActive);
		}
		for (const TWeakObjectPtr<USceneComponent>& GPtr : W.Grooms)
		{
			if (USceneComponent* G = GPtr.Get())
			{
				G->SetVisibility(bActive, true);
				G->SetComponentTickEnabled(bActive);
			}
		}
		if (bActive && !W.bLoggedActive)
		{
			W.bLoggedActive = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: WAREHOUSE_ACTIVE active=1 mesh=real_sk_guard grooms=%d"), W.Grooms.Num());
		}
	}

	// ------------------------------------------------------------------ lifecycle / entry points
	inline void DestroyVisuals(FRuntime& RT)
	{
		for (int32 I = 0; I < kNumStations; ++I)
		{
			FStationState& S = RT.Stations[I];
			if (USkeletalMeshComponent* Source = S.Source.Get()) Source->DestroyComponent();
			// Destroy followers before their mother body clears LeaderPose weak references cleanly.
			for (int32 R = kGuardsPerStation - 1; R >= 0; --R)
			{
				if (USkeletalMeshComponent* H = S.Guards[R].Head.Get()) H->DestroyComponent();
				if (USkeletalMeshComponent* B = S.Guards[R].Body.Get()) B->DestroyComponent();
				S.Guards[R].Body.Reset();
				S.Guards[R].Head.Reset();
				S.Guards[R].Root.Reset();
			}
			S.Source.Reset();
			S.MotherBody.Reset();
			S.MotherHead.Reset();
			S.bBuilt = false;
			S.bActive = false;
			S.bVisibilityInit = false;
		}
		FWarehouseState& W = RT.Warehouse;
		for (const TWeakObjectPtr<USceneComponent>& GPtr : W.Grooms)
		{
			if (USceneComponent* G = GPtr.Get()) G->DestroyComponent();
		}
		W.Grooms.Reset();
		if (USkeletalMeshComponent* H = W.Head.Get()) H->DestroyComponent();
		if (USkeletalMeshComponent* B = W.Body.Get()) B->DestroyComponent();
		if (USkeletalMeshComponent* S = W.Source.Get()) S->DestroyComponent();
		W.Root.Reset();
		W.Source.Reset();
		W.Body.Reset();
		W.Head.Reset();
		W.bBuilt = false;
		W.bActive = false;
		W.bVisibilityInit = false;
		RT.bBuiltPullers = false;
		RT.bBuiltWarehouse = false;
		RT.Assets = FAssets();
	}

	inline void ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector> Key, bool bDestroyVisuals)
	{
		TSharedPtr<FRuntime> RT;
		if (!RuntimeMap().RemoveAndCopyValue(Key, RT) || !RT.IsValid()) return;
		if (bDestroyVisuals)
		{
			DestroyVisuals(*RT);
		}
		RT->GC.ResetObjects();
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: RELEASE destroy=%d world_cleanup=%d"), bDestroyVisuals ? 1 : 0, bDestroyVisuals ? 0 : 1);
	}

	inline TSharedPtr<FRuntime> EnsureRuntime(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return nullptr;
		EnsureWorldCleanupDelegate();
		const TWeakObjectPtr<AThreeBodyWorldDirector> Key(Director);
		if (TSharedPtr<FRuntime>* Found = RuntimeMap().Find(Key))
		{
			return *Found;
		}
		TSharedPtr<FRuntime> RT = MakeShared<FRuntime>();
		RT->Director = Director;
		RT->World = Director->GetWorld();
		for (int32 I = 0; I < kNumStations; ++I)
		{
			RT->Stations[I].Index = I;
			RT->Stations[I].PhaseSec = kStationPhaseSec[I];
			RT->Stations[I].RateMul = kStationRateMul[I];
		}
		RuntimeMap().Add(Key, RT);
		return RT;
	}

	inline void ResetDirector(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), true);
	}

	// Called from BuildPendulums at the exact 28-person creation point (replaces BuildFigureParts(..., 4)).
	inline void AddRopeGuard(AThreeBodyWorldDirector* Director, USceneComponent* WorkerRoot, int32 Station, int32 Row)
	{
		if (!Director || !WorkerRoot) return;
		if (Station < 0 || Station >= kNumStations || Row < 0 || Row >= kGuardsPerStation) return;
		TSharedPtr<FRuntime> RT = EnsureRuntime(Director);
		if (!RT.IsValid()) return;
		FStationState& S = RT->Stations[Station];
		S.Index = Station;
		S.Guards[Row].Root = WorkerRoot;
		if (Row == 0)
		{
			S.CenterCm = WorkerRoot->GetComponentLocation();
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: ROPE_STATION_PLACED station=%d root=%s center=(%.1f,%.1f,%.1f)"), Station, *WorkerRoot->GetName(), S.CenterCm.X, S.CenterCm.Y, S.CenterCm.Z);
		}
	}

	// Called from BuildFigures dry-warehouse guard branch (does not touch King Zhou / cave guards).
	inline void AddWarehouseGuard(AThreeBodyWorldDirector* Director, USceneComponent* Root)
	{
		if (!Director || !Root) return;
		TSharedPtr<FRuntime> RT = EnsureRuntime(Director);
		if (!RT.IsValid()) return;
		RT->Warehouse.Root = Root;
		RT->Warehouse.FeetCm = Root->GetComponentLocation();
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: WAREHOUSE_PLACED root=%s feet=(%.1f,%.1f,%.1f)"), *Root->GetName(), RT->Warehouse.FeetCm.X, RT->Warehouse.FeetCm.Y, RT->Warehouse.FeetCm.Z);
	}

	inline void BuildAllPullers(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		if (RT.bBuiltPullers) return;
		RT.bBuiltPullers = true;
		int32 BuiltStations = 0;
		for (int32 I = 0; I < kNumStations; ++I)
		{
			BuildStation(Director, RT, RT.Stations[I]);
			if (RT.Stations[I].bBuilt) ++BuiltStations;
		}
		int32 GuardCount = 0;
		int32 BuiltGuards = 0;
		for (int32 I = 0; I < kNumStations; ++I)
		{
			for (int32 R = 0; R < kGuardsPerStation; ++R)
			{
				if (RT.Stations[I].Guards[R].Root.IsValid()) ++GuardCount;
				if (RT.Stations[I].Guards[R].Body.IsValid()) ++BuiltGuards;
			}
		}
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: PULLERS_BUILT placed=%d built=%d stations=%d/%d mothers=7 followers=21 source_anim_components=7 grooms_pullers=0 cloth_sim=0 morph_updates=0 shared_assets=1"),
			GuardCount, BuiltGuards, BuiltStations, kNumStations);
	}

	inline void SyncStationSource(FStationState& S, UAnimSequence* Seq, float Time)
	{
		USkeletalMeshComponent* Source = S.Source.Get();
		if (!Source || !Seq) return;
		const float AnimLen = FMath::Max(0.1f, S.AnimLen);
		float Raw = FMath::Max(0.0f, Time) * S.PlayRate + S.PhaseSec;
		float Desired = FMath::Fmod(Raw, AnimLen);
		if (Desired < 0.0f) Desired += AnimLen;
		if (!Source->IsPlaying())
		{
			Source->PlayAnimation(Seq, true);
			Source->SetPlayRate(S.PlayRate);
			Source->SetPosition(Desired, false);
			return;
		}
		const float Cur = Source->GetPosition();
		float Drift = FMath::Abs(Cur - Desired);
		Drift = FMath::Min(Drift, FMath::Abs(AnimLen - Drift));
		if (Drift > 0.08f)
		{
			Source->SetPosition(Desired, false);
		}
	}

	inline void Tick(AThreeBodyWorldDirector* Director, float Time, float DeltaTime, const FVector& FocusCm)
	{
		TSharedPtr<FRuntime> RT = FindRuntime(Director);
		if (!RT.IsValid()) return;
		UWorld* World = Director ? Director->GetWorld() : nullptr;
		if (!World) return;
		if (RT->World.IsValid() && RT->World.Get() != World)
		{
			ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), false);
			return;
		}
		FVector CamCm = FocusCm;
		if (APlayerController* PC = World->GetFirstPlayerController())
		{
			if (PC->PlayerCameraManager) CamCm = PC->PlayerCameraManager->GetCameraLocation();
		}

		// Cluster / warehouse proximity trigger.
		float NearestCluster = TNumericLimits<float>::Max();
		for (int32 I = 0; I < kNumStations; ++I)
		{
			const FStationState& S = RT->Stations[I];
			if (!S.Guards[0].Root.IsValid() && !S.Guards[1].Root.IsValid() && !S.Guards[2].Root.IsValid() && !S.Guards[3].Root.IsValid()) continue;
			const float D = FMath::Min(FVector::Dist(S.CenterCm, FocusCm), FVector::Dist(S.CenterCm, CamCm));
			NearestCluster = FMath::Min(NearestCluster, D);
		}
		float NearestWarehouse = TNumericLimits<float>::Max();
		if (RT->Warehouse.Root.IsValid())
		{
			NearestWarehouse = FMath::Min(FVector::Dist(RT->Warehouse.FeetCm, FocusCm), FVector::Dist(RT->Warehouse.FeetCm, CamCm));
		}
		const bool bNearAny = NearestCluster <= kPreloadRadiusCm || NearestWarehouse <= kWarehousePreloadRadiusCm;
		if (!bNearAny && !RT->Assets.bAttempted && !RT->bLoggedDeferred)
		{
			RT->bLoggedDeferred = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: DEFERRED cluster_dist_cm=%.0f warehouse_dist_cm=%.0f cluster_radius_cm=%.0f warehouse_radius_cm=%.0f assets_loaded=0"),
				NearestCluster, NearestWarehouse, kPreloadRadiusCm, kWarehousePreloadRadiusCm);
		}
		if (bNearAny && !RT->Assets.bAttempted)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: LOAD_TRIGGER cluster_dist_cm=%.0f warehouse_dist_cm=%.0f"), NearestCluster, NearestWarehouse);
			EnsureSharedAssets(Director, *RT);
		}
		if (!RT->Assets.bLoaded) return;

		if (!RT->bBuiltPullers)
		{
			BuildAllPullers(Director, *RT);
		}
		if (!RT->bBuiltWarehouse)
		{
			BuildWarehouseGuard(Director, *RT);
			RT->bBuiltWarehouse = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyCourtCast: FULL_ROSTER pullers=28 warehouse=1 total=29 real_sk_guard_meshes=1 shared=1"));
		}

		// Significance per station (mother anim only active near; followers pose via LeaderPose).
		int32 ActiveStations = 0;
		int32 VisibleGuards = 0;
		for (int32 I = 0; I < kNumStations; ++I)
		{
			FStationState& S = RT->Stations[I];
			if (!S.bBuilt) continue;
			const float D = FMath::Min(FVector::Dist(S.CenterCm, FocusCm), FVector::Dist(S.CenterCm, CamCm));
			const float Limit = S.bActive ? (kStationActiveRadiusCm + kStationHysteresisCm) : kStationActiveRadiusCm;
			const bool bWantActive = D <= Limit;
			SetStationActive(S, bWantActive);
			if (bWantActive)
			{
				++ActiveStations;
				VisibleGuards += 4;
				if (RT->Assets.bRopeCustom) SyncStationSource(S, RT->Assets.RopeSeq, Time);
			}
		}
		// Warehouse guard significance.
		{
			FWarehouseState& W = RT->Warehouse;
			if (W.bBuilt)
			{
				const float D = FMath::Min(FVector::Dist(W.FeetCm, FocusCm), FVector::Dist(W.FeetCm, CamCm));
				const float Limit = W.bActive ? (kWarehouseActiveRadiusCm + kStationHysteresisCm) : kWarehouseActiveRadiusCm;
				SetWarehouseActive(W, D <= Limit);
			}
		}
		(void)DeltaTime;
	}

} // namespace ThreeBodyCourtCast
