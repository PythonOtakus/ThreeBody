#include "ThreeBodyCharacter.h"
#include "UObject/StructOnScope.h"
#include "UObject/UnrealType.h"
#include "ThreeBodyFireBridge.h"
#include "ThreeBodyHeroAppearance.h"
#include "ThreeBodyMath.h"
#include "ThreeBody.h"

#include "Camera/CameraComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "Components/CapsuleComponent.h"
#include "Engine/World.h"
#include "ProceduralMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/PlayerController.h"
#include "ThreeBodyLandscape.h"
float ThreeBodyFrozenSurface(const FVector& Ground);
#include "ThreeBodyShore.inl"

AThreeBodyCharacter::AThreeBodyCharacter()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->InitCapsuleSize(34.0f, 88.0f);
	GetCapsuleComponent()->SetCollisionProfileName(TEXT("Pawn"));

	bUseControllerRotationPitch = false;
	bUseControllerRotationYaw = false;
	bUseControllerRotationRoll = false;

	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->bOrientRotationToMovement = true;
	Move->RotationRate = FRotator(0.0f, 620.0f, 0.0f);
	Move->MaxWalkSpeed = 435.0f;      // 4.35 m/s
	Move->MaxWalkSpeedCrouched = 230.0f;
	Move->JumpZVelocity = 550.0f;     // 5.5 m/s
	Move->GravityScale = 1.0f;        // 工程重力 -1500 cm/s² = 15 m/s²
	Move->MaxAcceleration = 2400.0f;
	Move->BrakingDecelerationWalking = 1800.0f;
	Move->GroundFriction = 8.0f;
	Move->AirControl = 0.40f;
	Move->MaxStepHeight = 55.0f;
	Move->SetWalkableFloorAngle(53.0f);
	Move->NavAgentProps.bCanCrouch = true;
	Move->bCanWalkOffLedgesWhenCrouching = true;

	SpringArm = CreateDefaultSubobject<USpringArmComponent>(TEXT("SpringArm"));
	SpringArm->SetupAttachment(GetCapsuleComponent());
	SpringArm->SetRelativeLocation(FVector::ZeroVector);
	SpringArm->TargetArmLength = 740.0f; // 7.4 m，网页版朝歌默认镜头距离
	SpringArm->bUsePawnControlRotation = true;
	SpringArm->bDoCollisionTest = true;
	SpringArm->ProbeSize = 14.0f;
	SpringArm->ProbeChannel = ECC_Camera;
	SpringArm->SocketOffset = FVector(0.0f, 42.0f, 0.0f); // 过肩偏移 0.42 m
	SpringArm->TargetOffset = FVector(0.0f, 0.0f, 58.0f); // 视点约在胸口上方 1.46 m
	SpringArm->bEnableCameraLag = true;
	SpringArm->CameraLagSpeed = 9.0f;
	SpringArm->bEnableCameraRotationLag = false;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(SpringArm, USpringArmComponent::SocketName);
	Camera->bUsePawnControlRotation = false;
	Camera->SetFieldOfView(55.0f);
	CurrentFov = 55.0f;
}

void AThreeBodyCharacter::BeginPlay()
{
	Super::BeginPlay();
	BuildHeroVisual();
	if (HeroAppearance)
	{
		HeroAppearance->SetCarryingScroll(bCarrying);
		HeroAppearance->SetHeadCovered(bHeadCovered);
	}
}

// ============================================================================
// 主角外观（委托 UThreeBodyHeroAppearance：程序化分层布衣 / 发髻束带 / 皮革行具）
// ============================================================================

void AThreeBodyCharacter::BuildHeroVisual()
{
	if (HeroAppearance) return;
	HeroAppearance = NewObject<UThreeBodyHeroAppearance>(this);
	HeroAppearance->Build(this);
}

void AThreeBodyCharacter::UpdateHeroVisual(float DeltaSeconds, float TimeSeconds)
{
	if (!HeroAppearance) return;
	const UCharacterMovementComponent* Move = GetCharacterMovement();
	const bool bAirborne = Move && Move->IsFalling();
	HeroAppearance->Update(DeltaSeconds, TimeSeconds, bIsCrouched, bAirborne, GetVelocity().Z, bCarrying, bHeadCovered);
}

// ============================================================================
// 输入与状态
// ============================================================================

// Resolve by reflected property type, without assuming C# parameter packing or caching
// native pointers to a managed assembly across a hot reload.
float AThreeBodyCharacter::ForwardInput(const TCHAR* Action,float Amount)
{
	static TWeakObjectPtr<UFunction> Binding;
	UFunction* Fn=Binding.Get();
	if (!Fn)
	{
		UClass* Class=FindObject<UClass>(nullptr,TEXT("/Script/UnrealSharp.ThreeBodyFireRulesBridge_C"));
		Fn=Class ? Class->FindFunctionByName(TEXT("RoutePlayerInput")) : nullptr;
		if (!Fn)
		{
			static bool Warned=false;
			if (!Warned) UE_LOG(LogThreeBody,Warning,TEXT("RoutePlayerInput unavailable"));
			Warned=true;
			return 0.f;
		}
		Binding=Fn;
	}
	FStructOnScope Params(Fn);
	uint8* Memory=Params.GetStructMemory();
	FFloatProperty* Result=nullptr;
	int32 Inputs=0;
	for (TFieldIterator<FProperty> It(Fn);It;++It)
	{
		FProperty* Field=*It;
		if (!Field->HasAnyPropertyFlags(CPF_Parm)) continue;
		if (Field->HasAnyPropertyFlags(CPF_ReturnParm)) { Result=CastField<FFloatProperty>(Field); continue; }
		if (auto* Obj=CastField<FObjectPropertyBase>(Field)) Obj->SetObjectPropertyValue_InContainer(Memory,this);
		else if (auto* Str=CastField<FStrProperty>(Field)) Str->SetPropertyValue_InContainer(Memory,FString(Action));
		else if (auto* Num=CastField<FFloatProperty>(Field)) Num->SetPropertyValue_InContainer(Memory,Amount);
		else if (auto* Flag=CastField<FBoolProperty>(Field)) Flag->SetPropertyValue_InContainer(Memory,bFlying);
		else return 0.f;
		++Inputs;
	}
	if (!Result || Inputs!=4) return 0.f;
	Fn->GetOuterUClass()->GetDefaultObject()->ProcessEvent(Fn,Memory);
	return Result->GetPropertyValue_InContainer(Memory);
}

void AThreeBodyCharacter::MoveForwardAxis(float Value)
{
	FlyForward=ForwardInput(TEXT("forward"),Value);
}

void AThreeBodyCharacter::MoveRightAxis(float Value)
{
	FlyRight=ForwardInput(TEXT("right"),Value);
}

static int32 ReadPostureCommand(const TCHAR* Mode, bool Flying, bool Crouched, float& Vertical)
{
	auto Input=MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("mode"),Mode);
	Input->SetBoolField(TEXT("flying"),Flying);
	Input->SetBoolField(TEXT("crouched"),Crouched);
	float Plan[2];
	if (!ThreeBodyRuleQuery::Read(TEXT("posture"),Input,Plan)) return 0;
	Vertical=Plan[1];
	return static_cast<int32>(Plan[0]);
}

void AThreeBodyCharacter::ToggleCrouchAction()
{
	ForwardInput(TEXT("crouch"));
}

void AThreeBodyCharacter::ZoomCamera(float Steps)
{
	auto Input=MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("mode"),TEXT("zoom"));
	Input->SetBoolField(TEXT("flying"),bFlying);
	Input->SetNumberField(TEXT("steps"),Steps);
	Input->SetNumberField(TEXT("current"),TargetZoomCm);
	Input->SetNumberField(TEXT("min"),ThreeBodyWorldData::CameraMinM*100.f);
	Input->SetNumberField(TEXT("max"),ThreeBodyWorldData::CameraMaxM*100.f);
	float Zoom[1];
	if (ThreeBodyRuleQuery::Read(TEXT("intent"),Input,Zoom)) TargetZoomCm=Zoom[0];
}

void AThreeBodyCharacter::SetHeadCovered(bool bCovered)
{
	bHeadCovered = bCovered;
	if (HeroAppearance) HeroAppearance->SetHeadCovered(bHeadCovered);
}

void AThreeBodyCharacter::SetCarryingScroll(bool bCarry)
{
	bCarrying = bCarry;
	if (HeroAppearance) HeroAppearance->SetCarryingScroll(bCarrying);
}

void AThreeBodyCharacter::EnterFlightInternal()
{
	float Vertical=0;
	const int32 Command=ReadPostureCommand(TEXT("flight"),bFlying,bIsCrouched,Vertical);
	if (!(Command & 4)) return;
	if (Command & 1) UnCrouch();
	bFlying = true;
	bFlyUpActive = bFlyDownActive = false;
	FlyForward = FlyRight = 0.0f;
	GetCharacterMovement()->StopMovementImmediately();
	GetCharacterMovement()->SetMovementMode(MOVE_None);
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	if (HeroAppearance) HeroAppearance->SetShown(false);
	if (SpringArm)
	{
		SpringArm->TargetArmLength = 0.0f;
		SpringArm->bDoCollisionTest = false;
		SpringArm->bEnableCameraLag = false;
	}
	if (Camera) Camera->SetFieldOfView(55.0f);
}

void AThreeBodyCharacter::ExitFlightInternal(bool bRestoreCamera)
{
	if (!bFlying) return;
	bFlying = false;
	bFlyUpActive = bFlyDownActive = false;
	FlyForward = FlyRight = 0.0f;
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	GetCapsuleComponent()->SetCollisionProfileName(TEXT("Pawn"));
	GetCharacterMovement()->SetMovementMode(MOVE_Falling);
	if (HeroAppearance) HeroAppearance->SetShown(true);
	if (bRestoreCamera && SpringArm)
	{
		SpringArm->TargetArmLength = TargetZoomCm;
		SpringArm->bDoCollisionTest = true;
		SpringArm->bEnableCameraLag = true;
	}
}

void AThreeBodyCharacter::ToggleFly()
{
	if (!bFlying)
	{
		EnterFlightInternal();
		UE_LOG(LogThreeBody, Verbose, TEXT("进入飞行观景：WASD 平移，空格上升，C 下降，Shift 加速，V 返回。"));
		return;
	}

	// 退出飞行：落点必须可站立，否则回到最近安全点
	const FVector Cur = GetActorLocation();
	const float X = Cur.X * 0.01f, Z = Cur.Y * 0.01f;
	const float G = ThreeBody::TerrainHeightM(X, Z);
	FVector GroundMeters(X, Z, G);
	auto Input=MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("mode"),TEXT("exit"));
	Input->SetBoolField(TEXT("walkable"),ThreeBody::WalkableMeters(X,Z,G));
	Input->SetBoolField(TEXT("safe"),bHasSafeLocation);
	FString Destination;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("intent"),Input,Destination)) return;
	if (Destination==TEXT("safe"))
	{
		GroundMeters = FVector(LastSafeLocation.X * 0.01f, LastSafeLocation.Y * 0.01f, ThreeBody::TerrainHeightM(LastSafeLocation.X * 0.01f, LastSafeLocation.Y * 0.01f));
	}
	ExitFlightInternal(true);
	const float Half = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const FVector Loc = GroundMeters * 100.0f + FVector(0.0f, 0.0f, Half + 4.0f);
	GetCharacterMovement()->StopMovementImmediately();
	SetActorLocation(Loc, false, nullptr, ETeleportType::TeleportPhysics);
	if (HeroAppearance) HeroAppearance->ResetMotion();
	LastSafeLocation = Loc;
	bHasSafeLocation = true;
}

void AThreeBodyCharacter::TeleportToGroundCm(const FVector& GroundCm, float YawDeg, float PitchDeg)
{
	extern void ThreeBodyCoverTravel(UWorld*);
	ThreeBodyCoverTravel(GetWorld());
	ExitFlightInternal(true);
	UCharacterMovementComponent* Move = GetCharacterMovement();
	if (Move)
	{
		Move->StopMovementImmediately();
		Move->SetMovementMode(MOVE_Falling);
	}
	const float Half = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const FVector Loc(GroundCm.X,GroundCm.Y,ThreeBodyFrozenSurface(GroundCm)+Half+4.0f);
	SetActorLocation(Loc, false, nullptr, ETeleportType::TeleportPhysics);
	LastSafeLocation = Loc;
	bHasSafeLocation = true;
	SafeSampleTimer = 0.0f;
	if (Controller)
	{
		Controller->SetControlRotation(FRotator(PitchDeg, YawDeg, 0.0f));
	}
	SetActorRotation(FRotator(0.0f, YawDeg, 0.0f));
	if (HeroAppearance) HeroAppearance->ResetMotion();
	if (SpringArm) SpringArm->TargetArmLength = TargetZoomCm;
}

void AThreeBodyCharacter::ApplyKnockback(const FVector& DirXY, float StrengthCm)
{
	float Vertical=0;
	const int32 Command=ReadPostureCommand(TEXT("impact"),bFlying,bIsCrouched,Vertical);
	if (!(Command & 8)) return;
	if (Command & 1) UnCrouch();
	const FVector Launch = DirXY.GetSafeNormal2D() * StrengthCm + FVector(0.0f, 0.0f, Vertical);
	LaunchCharacter(Launch, true, true);
}

FVector AThreeBodyCharacter::GetFeetLocation() const
{
	return GetActorLocation() - FVector(0.0f, 0.0f, GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
}

// ============================================================================
// 可通行兜底：地图边界、深水回退到最近安全点；越界掉落兜底（逻辑与基线一致）
// ============================================================================

namespace
{
	struct FMovementSpeeds { float Walk = 0, Fly = 0, Swim = 0; double Until = 0; };
	FMovementSpeeds ReadMotion(bool Crouch, bool Sprint, bool Carry)
	{
		static FMovementSpeeds Cache[8];
		auto& Entry = Cache[int(Crouch) + 2*int(Sprint) + 4*int(Carry)];
		const double Now = FPlatformTime::Seconds();
		if (Now < Entry.Until) return Entry;
		auto Request = MakeShared<FJsonObject>();
		Request->SetBoolField(TEXT("crouch"), Crouch);
		Request->SetBoolField(TEXT("sprint"), Sprint);
		Request->SetBoolField(TEXT("carry"), Carry);
		FString Reply;
		TArray<FString> Parts;
		FMovementSpeeds Next;
		if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("motion"), Request, Reply)
			&& Reply.ParseIntoArray(Parts,TEXT("|"),false)==3
			&& LexTryParseString(Next.Walk,*Parts[0]) && LexTryParseString(Next.Fly,*Parts[1])
			&& LexTryParseString(Next.Swim,*Parts[2]) && Next.Walk > 0 && Next.Walk < 5000
			&& Next.Fly > 0 && Next.Fly < 10000 && Next.Swim > 0 && Next.Swim < 5000)
			Entry = Next;
		Entry.Until = Now + (Entry.Walk > 0 ? 1. : 0.1);
		return Entry;
	}
}

void AThreeBodyCharacter::UpdateWalkableGuard(float DeltaSeconds)
{
	UCharacterMovementComponent* Move = GetCharacterMovement();
	if (!Move) return;
	const FVector Loc = GetActorLocation();
	const float X = Loc.X * 0.01f, Z = Loc.Y * 0.01f;
	const float G = ThreeBody::TerrainHeightM(X, Z);
	const float Half = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const float FootZ = Loc.Z - Half;
	const bool InLake=ThreeBodyShore::For(this).Tick(this,DeltaSeconds,ThreeBodyLand::RenderedGroundCm(Loc),FootZ,ReadMotion(bIsCrouched,bSprinting,bCarrying).Swim);
	auto Input = MakeShared<FJsonObject>();
	Input->SetNumberField(TEXT("x"), X);
	Input->SetNumberField(TEXT("z"), Z);
	Input->SetNumberField(TEXT("depth"), G * 100.f - FootZ);
	Input->SetNumberField(TEXT("timer"), SafeSampleTimer);
	Input->SetNumberField(TEXT("dt"), DeltaSeconds);
	Input->SetBoolField(TEXT("lake"), InLake);
	Input->SetBoolField(TEXT("ground"), Move->IsMovingOnGround());
	Input->SetBoolField(TEXT("walkable"), ThreeBody::WalkableMeters(X, Z, G));
	Input->SetBoolField(TEXT("safe"), bHasSafeLocation);
	float Travel[2];
	if (!ThreeBodyRuleQuery::Read(TEXT("travel"), Input, Travel) || Travel[0]<0 || Travel[0]>7) return;
	const int32 Flags = static_cast<int32>(Travel[0]);
	SafeSampleTimer = Travel[1];
	if ((Flags & 1) && bHasSafeLocation)
	{
		Move->StopMovementImmediately();
		SetActorLocation(LastSafeLocation, false, nullptr, ETeleportType::TeleportPhysics);
		return;
	}
	if (Flags & 2)
	{
		LastSafeLocation = Loc;
		bHasSafeLocation = true;
	}
	if (Flags & 4)
	{
		Move->StopMovementImmediately();
		SetActorLocation(FVector(Loc.X, Loc.Y, G * 100.0f + Half + 4.0f), false, nullptr, ETeleportType::TeleportPhysics);
	}
}

void AThreeBodyCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Time = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0f;
	UCharacterMovementComponent* Move = GetCharacterMovement();

	if (bFlying)
	{
		if (Controller)
		{
			const FRotator CR = Controller->GetControlRotation();
			const FRotationMatrix RM(CR);
			const FVector Fwd = RM.GetUnitAxis(EAxis::X);
			const FVector Right = RM.GetUnitAxis(EAxis::Y);
			FVector Delta = Fwd * FlyForward + Right * FlyRight;
			Delta += FVector(0.0f, 0.0f, (bFlyUpActive ? 1.0f : 0.0f) - (bFlyDownActive ? 1.0f : 0.0f));
			auto Query=MakeShared<FJsonObject>();
			const FVector Origin=GetActorLocation();
			Query->SetStringField(TEXT("mode"),TEXT("fly"));
			Query->SetNumberField(TEXT("x"),Origin.X);
			Query->SetNumberField(TEXT("y"),Origin.Y);
			Query->SetNumberField(TEXT("z"),Origin.Z);
			Query->SetNumberField(TEXT("dx"),Delta.X);
			Query->SetNumberField(TEXT("dy"),Delta.Y);
			Query->SetNumberField(TEXT("dz"),Delta.Z);
			Query->SetNumberField(TEXT("speed"),ReadMotion(bIsCrouched,bSprinting,bCarrying).Fly);
			Query->SetNumberField(TEXT("dt"),DeltaSeconds);
			float Flight[4],Height[1];
			if (ThreeBodyRuleQuery::Read(TEXT("viewFrame"),Query,Flight) && Flight[0]!=0.f)
			{
				Query->SetStringField(TEXT("mode"),TEXT("floor"));
				Query->SetNumberField(TEXT("z"),Flight[3]);
				Query->SetNumberField(TEXT("ground"),ThreeBody::GroundZCm(Flight[1],Flight[2]));
				if (ThreeBodyRuleQuery::Read(TEXT("viewFrame"),Query,Height))
					SetActorLocation(FVector(Flight[1],Flight[2],Height[0]),false,nullptr,ETeleportType::TeleportPhysics);
			}
		}
		if (SpringArm) SpringArm->TargetArmLength = 0.0f;
		if (Camera) Camera->SetFieldOfView(55.0f);
		return;
	}

	// 行走 / 奔跑 / 负重 / 蹲伏速度
	const auto Speeds = ReadMotion(bIsCrouched,bSprinting,bCarrying);
	if (Move && Speeds.Walk > 0)
	{
		Move->MaxWalkSpeed = Speeds.Walk;
		Move->MaxWalkSpeedCrouched = Speeds.Walk;
	}

	UpdateWalkableGuard(DeltaSeconds);
	UpdateHeroVisual(DeltaSeconds, Time);

	// 相机：FOV 随奔跑略增，滚轮缩放平滑
	auto View=MakeShared<FJsonObject>();
	View->SetStringField(TEXT("mode"),TEXT("walk"));
	View->SetNumberField(TEXT("speed"),GetVelocity().Size2D()*.01);
	View->SetNumberField(TEXT("dt"),DeltaSeconds);
	View->SetNumberField(TEXT("fov"),CurrentFov);
	View->SetNumberField(TEXT("zoom"),TargetZoomCm);
	View->SetNumberField(TEXT("arm"),SpringArm ? SpringArm->TargetArmLength : 0.f);
	float NextView[2];
	if (!ThreeBodyRuleQuery::Read(TEXT("viewFrame"),View,NextView)) return;
	CurrentFov=NextView[0];
	if (Camera) Camera->SetFieldOfView(CurrentFov);
	if (SpringArm) SpringArm->TargetArmLength=NextView[1];
}

namespace ThreeBody
{
	static FString QueryTerrainSurface(float X, float Z, float GroundY)
	{
		using namespace ThreeBodyWorldData;
		auto Input = MakeShared<FJsonObject>();
		Input->SetNumberField(TEXT("x"), X);
		Input->SetNumberField(TEXT("z"), Z);
		Input->SetNumberField(TEXT("y"), GroundY);
		Input->SetNumberField(TEXT("hotQ"), LakeQ(HotWater,X,Z));
		Input->SetNumberField(TEXT("hotY"), HotWater.Y);
		Input->SetNumberField(TEXT("soakQ"), LakeQ(SoakWater,X,Z));
		Input->SetNumberField(TEXT("soakY"), SoakWater.Y);
		Input->SetNumberField(TEXT("origin"), TerrainOriginX);
		Input->SetNumberField(TEXT("slope"), SlopeAt(X,Z));
		Input->SetStringField(TEXT("mode"),TEXT("surface"));
		FString Result;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("terrain"),Input,Result)) return FString();
		return Result;
	}

	bool WalkableMeters(float X, float Z, float GroundY)
	{
		return QueryTerrainSurface(X,Z,GroundY)==TEXT("walk");
	}

	bool IsDeepWater(float X, float Z, float GroundY)
	{
		return QueryTerrainSurface(X,Z,GroundY)==TEXT("deep");
	}
}
