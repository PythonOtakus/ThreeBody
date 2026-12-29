#include "ChaogeCharacter.h"
#include "ChaogeMath.h"
#include "ChaogeUE5.h"

#include "Camera/CameraComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/UObjectGlobals.h"

AChaogeCharacter::AChaogeCharacter()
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

void AChaogeCharacter::BeginPlay()
{
	Super::BeginPlay();
	BuildHeroVisual();
}

// ============================================================================
// 主角外观（内置基础几何体；无外部模型 / 贴图）
// ============================================================================

void AChaogeCharacter::BuildHeroVisual()
{
	UStaticMesh* CubeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UStaticMesh* SphereMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	UStaticMesh* CylinderMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	UStaticMesh* ConeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cone.Cone"));
	UMaterialInterface* BaseMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (!CubeMesh || !SphereMesh || !CylinderMesh || !ConeMesh || !BaseMat)
	{
		UE_LOG(LogChaoge, Error, TEXT("主角外观所需的内置基础网格/材质缺失。"));
		return;
	}

	auto MakePivot = [this](USceneComponent* Parent, const FVector& LocM) -> USceneComponent*
	{
		USceneComponent* P = NewObject<USceneComponent>(this);
		P->SetMobility(EComponentMobility::Movable);
		P->SetupAttachment(Parent);
		P->RegisterComponent();
		P->SetRelativeLocation(LocM * Chaoge::M2U);
		return P;
	};
	auto MakePart = [this, BaseMat](UStaticMesh* PartMesh, USceneComponent* Parent, const FVector& LocM, const FVector& ScaleM, const FRotator& Rot, uint32 Hex) -> UStaticMeshComponent*
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(PartMesh);
		C->SetupAttachment(Parent);
		C->RegisterComponent();
		C->SetRelativeLocation(LocM * Chaoge::M2U);
		C->SetRelativeRotation(Rot);
		C->SetRelativeScale3D(ScaleM);
		UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(BaseMat, this);
		if (MID)
		{
			MID->SetVectorParameterValue(FName(TEXT("Color")), Chaoge::FromHex(Hex));
			C->SetMaterial(0, MID);
			HeroMaterials.Add(MID);
		}
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCastShadow(true);
		HeroParts.Add(C);
		return C;
	};

	VisualRoot = NewObject<USceneComponent>(this);
	VisualRoot->SetMobility(EComponentMobility::Movable);
	VisualRoot->SetupAttachment(GetCapsuleComponent());
	VisualRoot->RegisterComponent();
	VisualRoot->SetRelativeLocation(FVector(0.0f, 0.0f, -88.0f));

	const uint32 Robe = 0x2E4756, Wrap = 0x8C6B4D, Skin = 0xC79A74, Hair = 0x241C18, Gold = 0xC99A52, Cloak = 0x6C392C;

	// 腿与手臂独立枢轴（步态摆动）
	LegPivotL = MakePivot(VisualRoot, FVector(0.0f, -0.13f, 0.86f));
	LegPivotR = MakePivot(VisualRoot, FVector(0.0f, 0.13f, 0.86f));
	MakePart(CylinderMesh, LegPivotL, FVector(0.0f, 0.0f, -0.40f), FVector(0.18f, 0.18f, 0.80f), FRotator::ZeroRotator, 0x2B2522);
	MakePart(CylinderMesh, LegPivotR, FVector(0.0f, 0.0f, -0.40f), FVector(0.18f, 0.18f, 0.80f), FRotator::ZeroRotator, 0x2B2522);
	MakePart(CubeMesh, LegPivotL, FVector(0.065f, 0.0f, -0.78f), FVector(0.26f, 0.17f, 0.14f), FRotator::ZeroRotator, 0x1A1512);
	MakePart(CubeMesh, LegPivotR, FVector(0.065f, 0.0f, -0.78f), FVector(0.26f, 0.17f, 0.14f), FRotator::ZeroRotator, 0x1A1512);

	ArmPivotL = MakePivot(VisualRoot, FVector(0.0f, -0.33f, 1.42f));
	ArmPivotR = MakePivot(VisualRoot, FVector(0.0f, 0.33f, 1.42f));
	MakePart(CylinderMesh, ArmPivotL, FVector(0.0f, 0.0f, -0.30f), FVector(0.15f, 0.15f, 0.60f), FRotator::ZeroRotator, Wrap);
	MakePart(CylinderMesh, ArmPivotR, FVector(0.0f, 0.0f, -0.30f), FVector(0.15f, 0.15f, 0.60f), FRotator::ZeroRotator, Wrap);
	MakePart(SphereMesh, ArmPivotL, FVector(0.015f, 0.0f, -0.63f), FVector(0.16f, 0.15f, 0.17f), FRotator::ZeroRotator, Skin);
	MakePart(SphereMesh, ArmPivotR, FVector(0.015f, 0.0f, -0.63f), FVector(0.16f, 0.15f, 0.17f), FRotator::ZeroRotator, Skin);

	// 长袍、胸甲、腰带、披肩、斗篷
	MakePart(ConeMesh, VisualRoot, FVector(0.0f, 0.0f, 0.58f), FVector(0.86f, 0.86f, 1.16f), FRotator::ZeroRotator, Robe);
	MakePart(CylinderMesh, VisualRoot, FVector(0.0f, 0.0f, 1.16f), FVector(0.46f, 0.46f, 0.62f), FRotator::ZeroRotator, Robe);
	MakePart(CubeMesh, VisualRoot, FVector(0.02f, 0.0f, 1.27f), FVector(0.38f, 0.50f, 0.30f), FRotator::ZeroRotator, Wrap);
	MakePart(CylinderMesh, VisualRoot, FVector(0.0f, 0.0f, 0.95f), FVector(0.56f, 0.56f, 0.09f), FRotator::ZeroRotator, Gold);
	MakePart(SphereMesh, VisualRoot, FVector(0.0f, 0.0f, 1.44f), FVector(0.62f, 0.46f, 0.28f), FRotator::ZeroRotator, 0x7C3F2E);
	MakePart(CubeMesh, VisualRoot, FVector(-0.205f, 0.0f, 1.02f), FVector(0.07f, 0.58f, 1.08f), FRotator(-4.0f, 0.0f, 0.0f), Cloak);

	// 头部、发髻、金箍、佩剑
	MakePart(SphereMesh, VisualRoot, FVector(0.03f, 0.0f, 1.68f), FVector(0.31f, 0.28f, 0.33f), FRotator::ZeroRotator, Skin);
	MakePart(SphereMesh, VisualRoot, FVector(-0.01f, 0.0f, 1.81f), FVector(0.34f, 0.31f, 0.21f), FRotator::ZeroRotator, Hair);
	MakePart(SphereMesh, VisualRoot, FVector(-0.14f, 0.0f, 1.90f), FVector(0.15f, 0.15f, 0.15f), FRotator::ZeroRotator, Hair);
	MakePart(CylinderMesh, VisualRoot, FVector(-0.01f, 0.0f, 1.765f), FVector(0.36f, 0.36f, 0.045f), FRotator::ZeroRotator, Gold);
	MakePart(CubeMesh, VisualRoot, FVector(-0.16f, -0.30f, 1.00f), FVector(0.07f, 0.10f, 0.95f), FRotator(-16.0f, -8.0f, 0.0f), 0x3A2E26);

	// 负重皮卷（搬卷时显示）与蒙皮遮头（按 E 开关）
	ScrollMesh = MakePart(CylinderMesh, VisualRoot, FVector(-0.30f, 0.0f, 1.28f), FVector(0.22f, 0.22f, 1.15f), FRotator(90.0f, 0.0f, 32.0f), 0xC6AB8B);
	ScrollMesh->SetVisibility(false);
	HeadCoverMesh = MakePart(SphereMesh, VisualRoot, FVector(0.15f, 0.0f, 1.80f), FVector(0.34f, 0.36f, 0.09f), FRotator(0.0f, 0.0f, 14.0f), 0x9C7A56);
	HeadCoverMesh->SetVisibility(false);
}

void AChaogeCharacter::UpdateHeroVisual(float DeltaSeconds, float TimeSeconds)
{
	if (!VisualRoot) return;
	const float SpeedM = GetVelocity().Size2D() * 0.01f;
	const bool bMoving = SpeedM > 0.25f;
	const float RunBlend = FMath::Clamp((SpeedM - 4.35f) / 3.75f, 0.0f, 1.0f);
	float TargetSwing = 0.0f;
	if (bMoving)
	{
		TargetSwing = FMath::Lerp(27.0f, 45.0f, RunBlend) * FMath::Clamp(SpeedM / 4.35f, 0.45f, 1.12f);
		if (bIsCrouched) TargetSwing *= 0.55f;
		const float Stride = 1.48f + FMath::Clamp((SpeedM - 1.0f) / 2.85f, 0.0f, 1.0f) * 0.88f + RunBlend * 1.05f;
		GaitPhase += DeltaSeconds * (SpeedM / Stride) * 2.0f * PI;
		GaitPhase = FMath::Fmod(GaitPhase, 2.0f * PI);
	}
	const float S = FMath::Sin(GaitPhase);
	if (LegPivotL) LegPivotL->SetRelativeRotation(FRotator(TargetSwing * S, 0.0f, 0.0f));
	if (LegPivotR) LegPivotR->SetRelativeRotation(FRotator(-TargetSwing * S, 0.0f, 0.0f));
	if (ArmPivotL) ArmPivotL->SetRelativeRotation(FRotator(-TargetSwing * 0.76f * S, 0.0f, 0.0f));
	if (ArmPivotR) ArmPivotR->SetRelativeRotation(FRotator(TargetSwing * 0.76f * S, 0.0f, 0.0f));

	const float Bob = bMoving ? FMath::Abs(FMath::Sin(GaitPhase * 2.0f)) * 3.4f : FMath::Sin(TimeSeconds * 1.8f) * 1.1f;
	const float HalfHeight = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	VisualRoot->SetRelativeLocation(FVector(0.0f, 0.0f, -HalfHeight + Bob));
}

// ============================================================================
// 输入与状态
// ============================================================================

void AChaogeCharacter::MoveForwardAxis(float Value)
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

void AChaogeCharacter::MoveRightAxis(float Value)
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

void AChaogeCharacter::ToggleCrouchAction()
{
	if (bFlying) return;
	if (bIsCrouched) UnCrouch();
	else Crouch();
}

void AChaogeCharacter::ZoomCamera(float Steps)
{
	if (bFlying) return;
	TargetZoomCm = FMath::Clamp(TargetZoomCm - Steps * 125.0f, ChaogeWorldData::CameraMinM * 100.0f, ChaogeWorldData::CameraMaxM * 100.0f);
}

void AChaogeCharacter::SetHeadCovered(bool bCovered)
{
	bHeadCovered = bCovered;
	if (HeadCoverMesh) HeadCoverMesh->SetVisibility(bHeadCovered);
}

void AChaogeCharacter::SetCarryingScroll(bool bCarry)
{
	bCarrying = bCarry;
	if (ScrollMesh) ScrollMesh->SetVisibility(bCarrying);
}

void AChaogeCharacter::EnterFlightInternal()
{
	if (bFlying) return;
	if (bIsCrouched) UnCrouch();
	bFlying = true;
	bFlyUpActive = bFlyDownActive = false;
	FlyForward = FlyRight = 0.0f;
	GetCharacterMovement()->StopMovementImmediately();
	GetCharacterMovement()->SetMovementMode(MOVE_None);
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	if (VisualRoot) VisualRoot->SetVisibility(false, true);
	if (SpringArm)
	{
		SpringArm->TargetArmLength = 0.0f;
		SpringArm->bDoCollisionTest = false;
		SpringArm->bEnableCameraLag = false;
	}
	if (Camera) Camera->SetFieldOfView(55.0f);
}

void AChaogeCharacter::ExitFlightInternal(bool bRestoreCamera)
{
	if (!bFlying) return;
	bFlying = false;
	bFlyUpActive = bFlyDownActive = false;
	FlyForward = FlyRight = 0.0f;
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	GetCapsuleComponent()->SetCollisionProfileName(TEXT("Pawn"));
	GetCharacterMovement()->SetMovementMode(MOVE_Falling);
	if (VisualRoot) VisualRoot->SetVisibility(true, true);
	if (bRestoreCamera && SpringArm)
	{
		SpringArm->TargetArmLength = TargetZoomCm;
		SpringArm->bDoCollisionTest = true;
		SpringArm->bEnableCameraLag = true;
	}
}

void AChaogeCharacter::ToggleFly()
{
	if (!bFlying)
	{
		EnterFlightInternal();
		UE_LOG(LogChaoge, Verbose, TEXT("进入飞行观景：WASD 平移，空格上升，C 下降，Shift 加速，V 返回。"));
		return;
	}

	// 退出飞行：落点必须可站立，否则回到最近安全点
	const FVector Cur = GetActorLocation();
	const float X = Cur.X * 0.01f, Z = Cur.Y * 0.01f;
	const float G = Chaoge::TerrainHeightM(X, Z);
	FVector GroundMeters(X, Z, G);
	if (!Chaoge::WalkableMeters(X, Z, G) && bHasSafeLocation)
	{
		GroundMeters = FVector(LastSafeLocation.X * 0.01f, LastSafeLocation.Y * 0.01f, Chaoge::TerrainHeightM(LastSafeLocation.X * 0.01f, LastSafeLocation.Y * 0.01f));
	}
	ExitFlightInternal(true);
	const float Half = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const FVector Loc = GroundMeters * 100.0f + FVector(0.0f, 0.0f, Half + 4.0f);
	GetCharacterMovement()->StopMovementImmediately();
	SetActorLocation(Loc, false, nullptr, ETeleportType::TeleportPhysics);
	LastSafeLocation = Loc;
	bHasSafeLocation = true;
}

void AChaogeCharacter::TeleportToGroundCm(const FVector& GroundCm, float YawDeg, float PitchDeg)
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
	GaitPhase = 0.0f;
	if (Controller)
	{
		Controller->SetControlRotation(FRotator(PitchDeg, YawDeg, 0.0f));
	}
	SetActorRotation(FRotator(0.0f, YawDeg, 0.0f));
	if (SpringArm) SpringArm->TargetArmLength = TargetZoomCm;
}

void AChaogeCharacter::ApplyKnockback(const FVector& DirXY, float StrengthCm)
{
	if (bFlying) return;
	if (bIsCrouched) UnCrouch();
	const FVector Launch = DirXY.GetSafeNormal2D() * StrengthCm + FVector(0.0f, 0.0f, 330.0f);
	LaunchCharacter(Launch, true, true);
}

FVector AChaogeCharacter::GetFeetLocation() const
{
	return GetActorLocation() - FVector(0.0f, 0.0f, GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
}

// ============================================================================
// 可通行兜底：地图边界、深水回退到最近安全点；越界掉落兜底
// ============================================================================

void AChaogeCharacter::UpdateWalkableGuard(float DeltaSeconds)
{
	UCharacterMovementComponent* Move = GetCharacterMovement();
	if (!Move) return;
	const FVector Loc = GetActorLocation();
	const float X = Loc.X * 0.01f, Z = Loc.Y * 0.01f;
	const float G = Chaoge::TerrainHeightM(X, Z);
	const float Half = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const float FootZ = Loc.Z - Half;
	const bool bInMap = (X > -756.0f && X < 756.0f && Z > -378.0f && Z < 378.0f);
	const bool bDeep = Chaoge::IsDeepWater(X, Z, G);
	const bool bBadGround = Move->IsMovingOnGround() && !Chaoge::WalkableMeters(X, Z, G);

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
			if (Chaoge::WalkableMeters(X, Z, G))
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

void AChaogeCharacter::Tick(float DeltaSeconds)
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
				const float MinZ = Chaoge::GroundZCm(NewLoc.X, NewLoc.Y) + 120.0f;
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
