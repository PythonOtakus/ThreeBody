// PalaceArt runtime integration DRAFT COPY — NOT APPLIED, NOT COMPILED, NOT RUN IN UE.
// Only for user/scheduler review after importing /Game/Chaoge/PalaceArt assets per Docs/UE_IMPORT_PLAN.md.
// Non-reflective, header-free helper (same pattern as existing *Pass01.inl files).
// Intentionally uses only official public UE reflection/runtime APIs.
#pragma once

#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Components/StaticMeshComponent.h"
#include "UObject/UObjectGlobals.h"

namespace ThreeBodyPalaceArt
{
	struct FState
	{
		TWeakObjectPtr<UStaticMeshComponent> Pyramid;
		TWeakObjectPtr<UStaticMeshComponent> GateTunnel;
		TWeakObjectPtr<UStaticMeshComponent> GateFlanks;
		TWeakObjectPtr<UStaticMeshComponent> ColPyramid;
		TWeakObjectPtr<UStaticMeshComponent> ColGateTunnel;
		bool bBuilt = false;
	};

	inline TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FState>& States()
	{
		static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FState> Map;
		return Map;
	}

	inline void DestroyStateComponents(FState& S)
	{
		UStaticMeshComponent* Comps[] = { S.Pyramid.Get(), S.GateTunnel.Get(), S.GateFlanks.Get(), S.ColPyramid.Get(), S.ColGateTunnel.Get() };
		for (UStaticMeshComponent* C : Comps)
		{
			if (C)
			{
				C->DestroyComponent();
			}
		}
		S = FState();
	}

	inline void ResetDirector(AThreeBodyWorldDirector* Director)
	{
		if (!Director)
		{
			return;
		}
		const TWeakObjectPtr<AThreeBodyWorldDirector> Key(Director);
		if (FState* Found = States().Find(Key))
		{
			DestroyStateComponents(*Found);
			States().Remove(Key);
		}
	}

	inline UStaticMeshComponent* MakeComp(AThreeBodyWorldDirector* Director, USceneComponent* Root, UStaticMesh* Mesh,
		const FVector& LocCm, float YawDeg, bool bCollision)
	{
		if (!Director || !Mesh)
		{
			return nullptr;
		}
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Director);
		if (!C)
		{
			return nullptr;
		}
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Mesh);
		if (Root)
		{
			C->SetupAttachment(Root);
		}
		C->RegisterComponent();
		C->SetRelativeLocation(LocCm);
		C->SetRelativeRotation(FRotator(0.0f, YawDeg, 0.0f));
		C->SetRelativeScale3D(FVector(1.0f, 1.0f, 1.0f));
		C->SetGenerateOverlapEvents(false);
		if (bCollision)
		{
			// Imported collision mesh must use Complex As Simple collision (see Docs/UE_IMPORT_PLAN.md).
			C->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
			C->SetCollisionObjectType(ECC_WorldStatic);
			C->SetCollisionResponseToAllChannels(ECR_Block);
			C->SetVisibility(false);
			C->SetHiddenInGame(true);
			C->SetCastShadow(false);
			C->bUseAsOccluder = false;
		}
		else
		{
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetCastShadow(true);
		}
		Director->AddInstanceComponent(C);
		return C;
	}

	// Returns true when all PalaceArt static meshes were loaded and registered; false => caller runs original procedural BuildPyramidAndGate().
	inline bool TryBuild(AThreeBodyWorldDirector* Director, USceneComponent* Root)
	{
		ResetDirector(Director);
		UStaticMesh* Pyr = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Chaoge/PalaceArt/Meshes/SM_Palace_BlackPyramid.SM_Palace_BlackPyramid"));
		UStaticMesh* Gate = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Chaoge/PalaceArt/Meshes/SM_Palace_GateTunnel.SM_Palace_GateTunnel"));
		UStaticMesh* Flanks = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Chaoge/PalaceArt/Meshes/SM_Palace_GateFlanks.SM_Palace_GateFlanks"));
		UStaticMesh* ColPyr = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Chaoge/PalaceArt/Meshes/Collision/SM_Palace_BlackPyramid_Col.SM_Palace_BlackPyramid_Col"));
		UStaticMesh* ColGate = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Chaoge/PalaceArt/Meshes/Collision/SM_Palace_GateTunnel_Col.SM_Palace_GateTunnel_Col"));
		if (!Pyr || !Gate || !Flanks || !ColPyr || !ColGate)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[PalaceArt] Static meshes missing under /Game/Chaoge/PalaceArt; falling back to procedural pyramid/gate."));
			return false;
		}

		// All PalaceArt meshes share the same pivot: portal centre at PyramidGround (37.60 m).
		// Local +X = inward (portal -> centre), local +Y = lateral (LatX,LatZ). Yaw below maps +X to (0.25024,-0.96818).
		const FVector OriginCm(66150.0f, -15190.0f, 3760.0f);
		const float YawDeg = -75.5081f;

		FState S;
		S.Pyramid = MakeComp(Director, Root, Pyr, OriginCm, YawDeg, false);
		S.GateTunnel = MakeComp(Director, Root, Gate, OriginCm, YawDeg, false);
		S.GateFlanks = MakeComp(Director, Root, Flanks, OriginCm, YawDeg, false);
		S.ColPyramid = MakeComp(Director, Root, ColPyr, OriginCm, YawDeg, true);
		S.ColGateTunnel = MakeComp(Director, Root, ColGate, OriginCm, YawDeg, true);
		S.bBuilt = S.Pyramid.IsValid() && S.GateTunnel.IsValid() && S.GateFlanks.IsValid() && S.ColPyramid.IsValid() && S.ColGateTunnel.IsValid();
		if (!S.bBuilt)
		{
			DestroyStateComponents(S);
			UE_LOG(LogThreeBody, Warning, TEXT("[PalaceArt] Component creation failed; falling back to procedural pyramid/gate."));
			return false;
		}
		States().Add(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), S);
		UE_LOG(LogThreeBody, Log, TEXT("[PalaceArt] Static pyramid/gate/flanks registered at portal origin (66150,-15190,3760), yaw %.4f."), YawDeg);
		return true;
	}

	// Called from UpdateVisuals: gate/tunnel + flank scans stay hidden outside 140 m of the portal (A-B never shows/streams them).
	inline void Tick(AThreeBodyWorldDirector* Director, const FVector& FocusCm)
	{
		if (!Director)
		{
			return;
		}
		FState* S = States().Find(TWeakObjectPtr<AThreeBodyWorldDirector>(Director));
		if (!S || !S->bBuilt)
		{
			return;
		}
		const FVector PortalCm(66150.0f, -15190.0f, 3760.0f);
		const bool bNearPortal = FVector::DistSquared(FocusCm, PortalCm) <= FMath::Square(14000.0f);
		if (UStaticMeshComponent* C = S->GateTunnel.Get())
		{
			C->SetVisibility(bNearPortal, true);
		}
		if (UStaticMeshComponent* C = S->GateFlanks.Get())
		{
			C->SetVisibility(bNearPortal, true);
		}
	}
}
