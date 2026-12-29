#include "ThreeBodyCharacter.h"
#include "ThreeBodyHeroAppearance.h"
#include "ThreeBodyMath.h"
#include "ThreeBody.h"

#include "Camera/CameraComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "Components/CapsuleComponent.h"
#include "Engine/World.h"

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

void AThreeBodyCharacter::MoveForwardAxis(float Value)
{
	if (bFlying)
	{
		FlyForward = Value;
		return;
	}
	if (FMath::Abs(Value) > 0.001f && Controller)
	{
		const FRotator YawRot(0.0f, Controller->GetControlRotation().Yaw, 0.0f);
		AddMovementInput(FRotationMatrix(YawRot).GetUnitAxis(EAxis::X), Value);
	}
}

void AThreeBodyCharacter::MoveRightAxis(float Value)
{
	if (bFlying)
	{
		FlyRight = Value;
		return;
	}
	if (FMath::Abs(Value) > 0.001f && Controller)
	{
		const FRotator YawRot(0.0f, Controller->GetControlRotation().Yaw, 0.0f);
		AddMovementInput(FRotationMatrix(YawRot).GetUnitAxis(EAxis::Y), Value);
	}
}

void AThreeBodyCharacter::ToggleCrouchAction()
{
	if (bFlying) return;
	if (bIsCrouched) UnCrouch();
	else Crouch();
}

void AThreeBodyCharacter::ZoomCamera(float Steps)
{
	if (bFlying) return;
	TargetZoomCm = FMath::Clamp(TargetZoomCm - Steps * 125.0f, ThreeBodyWorldData::CameraMinM * 100.0f, ThreeBodyWorldData::CameraMaxM * 100.0f);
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
	if (bFlying) return;
	if (bIsCrouched) UnCrouch();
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
	if (!ThreeBody::WalkableMeters(X, Z, G) && bHasSafeLocation)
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
	ExitFlightInternal(true);
	UCharacterMovementComponent* Move = GetCharacterMovement();
	if (Move)
	{
		Move->StopMovementImmediately();
		Move->SetMovementMode(MOVE_Falling);
	}
	const float Half = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const FVector Loc = GroundCm + FVector(0.0f, 0.0f, Half + 4.0f);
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
	if (bFlying) return;
	if (bIsCrouched) UnCrouch();
	const FVector Launch = DirXY.GetSafeNormal2D() * StrengthCm + FVector(0.0f, 0.0f, 330.0f);
	LaunchCharacter(Launch, true, true);
}

FVector AThreeBodyCharacter::GetFeetLocation() const
{
	return GetActorLocation() - FVector(0.0f, 0.0f, GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
}

// ============================================================================
// 可通行兜底：地图边界、深水回退到最近安全点；越界掉落兜底（逻辑与基线一致）
// ============================================================================

void AThreeBodyCharacter::UpdateWalkableGuard(float DeltaSeconds)
{
	UCharacterMovementComponent* Move = GetCharacterMovement();
	if (!Move) return;
	const FVector Loc = GetActorLocation();
	const float X = Loc.X * 0.01f, Z = Loc.Y * 0.01f;
	const float G = ThreeBody::TerrainHeightM(X, Z);
	const float Half = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const float FootZ = Loc.Z - Half;
	const bool bInMap = (X > -756.0f && X < 756.0f && Z > -378.0f && Z < 378.0f);
	const bool bDeep = ThreeBody::IsDeepWater(X, Z, G);
	const bool bBadGround = Move->IsMovingOnGround() && !ThreeBody::WalkableMeters(X, Z, G);

	if (!bInMap || bDeep || bBadGround)
	{
		if (bHasSafeLocation)
		{
			Move->StopMovementImmediately();
			SetActorLocation(LastSafeLocation, false, nullptr, ETeleportType::TeleportPhysics);
			return;
		}
	}
	if (Move->IsMovingOnGround())
	{
		SafeSampleTimer += DeltaSeconds;
		if (SafeSampleTimer >= 0.18f)
		{
			SafeSampleTimer = 0.0f;
			if (ThreeBody::WalkableMeters(X, Z, G))
			{
				LastSafeLocation = Loc;
				bHasSafeLocation = true;
			}
		}
	}
	if (FootZ < G * 100.0f - 350.0f)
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
			if (!Delta.IsNearlyZero(1.0e-4f))
			{
				Delta = Delta.GetClampedToMaxSize(1.0f);
				const float Speed = bSprinting ? 3400.0f : 1300.0f;
				FVector NewLoc = GetActorLocation() + Delta * Speed * DeltaSeconds;
				const float MinZ = ThreeBody::GroundZCm(NewLoc.X, NewLoc.Y) + 120.0f;
				NewLoc.Z = FMath::Clamp<double>(NewLoc.Z, static_cast<double>(MinZ), 260000.0);
				NewLoc.X = FMath::Clamp<double>(NewLoc.X, -160000.0, 160000.0);
				NewLoc.Y = FMath::Clamp<double>(NewLoc.Y, -100000.0, 100000.0);
				SetActorLocation(NewLoc, false, nullptr, ETeleportType::TeleportPhysics);
			}
		}
		if (SpringArm) SpringArm->TargetArmLength = 0.0f;
		if (Camera) Camera->SetFieldOfView(55.0f);
		return;
	}

	// 行走 / 奔跑 / 负重 / 蹲伏速度
	float TargetSpeed = 435.0f;
	if (bIsCrouched) TargetSpeed = 230.0f;
	else if (bSprinting) TargetSpeed = 810.0f;
	if (bCarrying) TargetSpeed *= 0.86f;
	if (Move) Move->MaxWalkSpeed = TargetSpeed;

	UpdateWalkableGuard(DeltaSeconds);
	UpdateHeroVisual(DeltaSeconds, Time);

	// 相机：FOV 随奔跑略增，滚轮缩放平滑
	const float SpeedM = GetVelocity().Size2D() * 0.01f;
	const float RunAlpha = FMath::Clamp((SpeedM - 4.35f) / 3.75f, 0.0f, 1.0f);
	const float TargetFov = 55.0f + 3.4f * RunAlpha;
	CurrentFov = FMath::FInterpTo(CurrentFov, TargetFov, DeltaSeconds, 6.0f);
	if (Camera) Camera->SetFieldOfView(CurrentFov);
	if (SpringArm)
	{
		SpringArm->TargetArmLength = FMath::FInterpTo(SpringArm->TargetArmLength, TargetZoomCm, DeltaSeconds, 10.0f);
	}
}
