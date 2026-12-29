#include "TimerManager.h"
#pragma once
#include "Components/PointLightComponent.h"
namespace ThreeBodyHall
{
inline bool Place(AThreeBodyWorldDirector* D,USceneComponent* Root,const TCHAR* Name,FVector Origin,float Yaw)
{
	auto* Mesh=LoadObject<UStaticMesh>(nullptr,Name);
	if(!Mesh)return false;
	auto* C=ThreeBodyPalaceArt::MakeComp(D,Root,Mesh,Origin,Yaw,false);
	if(!C)return false;
	C->SetCollisionObjectType(ECC_WorldStatic);
	C->SetCollisionResponseToAllChannels(ECR_Block);
	C->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	C->SetCullDistance(35000.f);
	return true;
}

inline void Build(AThreeBodyWorldDirector* D,USceneComponent* Root)
{
	const FVector Origin(66150,-15190,3760);
	const FRotator R(0,-75.5081,0);
	if(!Place(D,Root,TEXT("/Game/Chaoge/PalaceArt/Meshes/SM_ChaogeHall"),Origin,R.Yaw)) return;
	D->Tags.AddUnique(TEXT("ChaogeHall"));
	auto* FireClass=LoadClass<USceneComponent>(nullptr,TEXT("/Script/Niagara.NiagaraComponent"));
	auto* Fire=LoadObject<UObject>(nullptr,TEXT("/Game/Vefects/Free_Fire/Shared/Particles/NS_Fire_Small_Simple.NS_Fire_Small_Simple"));
	auto* Torch=LoadObject<UStaticMesh>(nullptr,TEXT("/Game/Fab/Megascans/3D/Historic_Medieval_Farm_Torch_Rusted_xiwoahf/Medium/SM_xiwoahf_tier_2/StaticMeshes/SM_xiwoahf_tier_2"));
	for(int32 I=0;I<10;++I)
	{
		const bool Store=I>=8, Hall=I>=5 && I<8, Sky=I==7;
		const FVector Pos=Sky ? FVector(53,0,5.9) : Hall ? FVector(54.7,I==5 ? 3.48:-3.48,1.58)
			: FVector(8*(I+1),I%2 ? -1.35:1.35,I?1.72:1.6);
		FVector Base=Origin+R.RotateVector(Pos*100.);
		if(Store)
		{
			if(!Torch)continue;
			const double Y=I==8 ? -275.42:-268.58;
			const FVector Foot(52480.,Y*100.,ThreeBodyLand::RenderedGroundCm(FVector(52480.,Y*100.,0))-14.);
			auto* Stand=ThreeBodyPalaceArt::MakeComp(D,Root,Torch,Foot,I==8 ? 90.f:-90.f,false);
			if(!Stand)continue;
			Stand->SetRelativeScale3D(FVector(1.24));
			Stand->SetCullDistance(13500.f);
			Base=Foot+FVector(0,0,279.);
		}
		auto* L=NewObject<UPointLightComponent>(D);
		L->SetupAttachment(Root);
		L->SetMobility(EComponentMobility::Movable);
		L->SetRelativeLocation(Base+FVector(0,0,Sky?0:38));
		L->SetLightColor(Sky ? FLinearColor(.38f,.58f,1.f) : FLinearColor(1.f,.32f,.075f));
		const float Flux=Store ? 9400.f : Sky ? 24000.f : Hall ? 9100.f : 1370.f;
		L->SetIntensity(Flux);
		L->SetAttenuationRadius(Store ? 890.f : Sky ? 930.f : Hall ? 690.f : 430.f);
		L->SetCastShadows(false);
		L->SetVisibility(false);
		L->RegisterComponent();
		USceneComponent* FX=nullptr;
		if(!Sky && FireClass && Fire)
		{
			FX=NewObject<USceneComponent>(D,FireClass);
			FX->SetupAttachment(Root);
			FX->SetAutoActivate(false);
			FX->SetRelativeLocation(Base);
			FX->SetRelativeScale3D(FVector(Store ? .57 : Hall ? .86:.31));
			FX->RegisterComponent();
			ThreeBodyFabPass01::SetNiagaraAssetByReflection(FX,Fire);
		}
		const TWeakObjectPtr<USceneComponent> WeakFX=FX;
		const TWeakObjectPtr<UPointLightComponent> WeakL=L;
		// Visibility follows the local camera. The timer belongs to this PIE world.
		FTimerHandle Timer;
		D->GetWorld()->GetTimerManager().SetTimer(Timer,FTimerDelegate::CreateWeakLambda(D,[D,WeakL,WeakFX,Base,I,Flux,Store,Sky]()
		{
			auto* Light=WeakL.Get();
			auto* PC=D->GetWorld()->GetFirstPlayerController();
			if(!Light || !PC || !PC->PlayerCameraManager)return;
			const double Dist=FVector::DistSquared(PC->PlayerCameraManager->GetCameraLocation(),Base);
			const bool Near=Dist<FMath::Square((Store?8000.:3500.)+(Light->IsVisible()?400.:0.));
			if(Light->IsVisible()!=Near)
			{
				Light->SetVisibility(Near);
				if(auto* F=WeakFX.Get()){ if(Near)F->Activate(true);else F->Deactivate(); }
			}
			if(Near&&!Sky)
			{
				const double T=D->GetWorld()->GetTimeSeconds()+I*1.61;
				Light->SetIntensity(Flux*(.96+.063*FMath::Sin(T*7.)+.041*FMath::Sin(T*15.7)));
			}
		}),.12f,true);
	}
}
}
