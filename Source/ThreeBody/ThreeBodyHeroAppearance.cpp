#include "ThreeBodyHeroAppearance.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyFireBridge.h"
#include "ThreeBodyMath.h"
#include "ThreeBody.h"

// 保持既有静态校验要求的显式 IWYU 头（ProceduralMesh 仅用于兜帽/皮卷小配件，不用于拼人）。
#include "ProceduralMeshComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/World.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/UObjectGlobals.h"

// 非反射实现（普通命名空间 + 结构，仅本编译单元包含；无新 UCLASS/USTRUCT/UPROPERTY，Live Coding 友好）。
#include "ThreeBodyHeroGuardPass.inl"

// 头文件中仅前向声明的嵌套实现类型，在此继承独立命名空间内的实际实现。
struct UThreeBodyHeroAppearance::FImpl : public ThreeBodyHeroGuard::FHeroImpl
{
};

namespace ThreeBodyHeroGuard
{
	inline void HeroOnAsyncLoadComplete(UThreeBodyHeroAppearance* App)
	{
		if (App && App->Impl)
		{
			App->Impl->OnAsyncLoadComplete(App);
		}
	}
}

// ============================================================================
// UThreeBodyHeroAppearance
// ============================================================================

UThreeBodyHeroAppearance::UThreeBodyHeroAppearance()
	: Impl(new FImpl())
{
}

void UThreeBodyHeroAppearance::BeginDestroy()
{
	if (Impl)
	{
		Impl->Shutdown(this);
		delete Impl;
		Impl = nullptr;
	}
	bBuilt = false;
	Super::BeginDestroy();
}

UMaterialInstanceDynamic* UThreeBodyHeroAppearance::GetMaterial(uint32 HexRGB)
{
	// 兼容旧接口：仅作为外部显式调用时的兜底色块材质，不再用于主角人体。
	if (!BaseMaterial)
	{
		BaseMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	}
	if (!BaseMaterial) return nullptr;
	UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(BaseMaterial, this);
	if (MID)
	{
		MID->SetVectorParameterValue(FName(TEXT("Color")), ThreeBody::FromHex(HexRGB));
		MaterialInstances.Add(MID);
	}
	return MID;
}

void UThreeBodyHeroAppearance::Build(AThreeBodyCharacter* InOwner)
{
	if (bBuilt || !InOwner || !Impl) return;
	Owner = InOwner;
	bBuilt = Impl->Initialize(this, InOwner);
	if (!bBuilt)
	{
		UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyHeroNext: BUILD_SKIPPED check Content/Data/threebody-hero-next.json and installed Guard assets"));
	}
}

void UThreeBodyHeroAppearance::Update(float DeltaSeconds, float TimeSeconds, bool bCrouched, bool bAirborne, float VerticalVelocity, bool bCarryingScroll, bool bHeadCovered)
{
	if (!bBuilt || !Impl || !Owner) return;
	if (bHeadCovered != bDesiredHeadCovered) SetHeadCovered(bHeadCovered);
	if (bCarryingScroll != bDesiredCarrying) SetCarryingScroll(bCarryingScroll);
	Impl->Update(this, DeltaSeconds, TimeSeconds, bCrouched, bAirborne, VerticalVelocity, bDesiredCarrying, bDesiredHeadCovered);
}

void UThreeBodyHeroAppearance::ResetMotion()
{
	if (Impl)
	{
		Impl->ResetState();
	}
}

void UThreeBodyHeroAppearance::ApplyExternalVisibility()
{
	if (Impl)
	{
		Impl->ApplyVisibility(this);
	}
}

void UThreeBodyHeroAppearance::SetHeadCovered(bool bCovered)
{
	bDesiredHeadCovered = bCovered;
	if (bBuilt) ApplyExternalVisibility();
}

void UThreeBodyHeroAppearance::SetCarryingScroll(bool bCarry)
{
	bDesiredCarrying = bCarry;
	if (bBuilt) ApplyExternalVisibility();
}

void UThreeBodyHeroAppearance::SetShown(bool bInShown)
{
	bShown = bInShown;
	if (VisualRoot)
	{
		VisualRoot->SetVisibility(bShown, true);
	}
	if (bBuilt) ApplyExternalVisibility();
}

int32 UThreeBodyHeroAppearance::GetVisualTriangleCount() const
{
	return Impl ? Impl->VisualTriCount : 0;
}

int32 UThreeBodyHeroAppearance::GetVisualSectionCount() const
{
	return Impl ? Impl->VisualSectionCount : 0;
}
