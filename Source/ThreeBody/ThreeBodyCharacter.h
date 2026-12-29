#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "ThreeBodyHeroAppearance.h"
#include "ThreeBodyCharacter.generated.h"

class USpringArmComponent;
class UCameraComponent;

/**
 * 第三人称主角（海人 / 行旅者）。
 * 使用 ACharacter + UCharacterMovementComponent 的胶囊碰撞、行走/跳跃/蹲伏；
 * 相机为带球形扫掠避障的弹簧臂；角色外观由 UThreeBodyHeroAppearance 生成（程序化分层布衣与皮革行具）。
 * 步行 4.35 m/s、奔跑 8.10 m/s、负重 ×0.86、跳跃初速 5.5 m/s、重力 15 m/s² 全部与网页版 / 策划案一致。
 */
UCLASS()
class THREEBODY_API AThreeBodyCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AThreeBodyCharacter();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	// ---- 输入（由 PlayerController 调用）----
	float ForwardInput(const TCHAR* Action,float Amount=0.f);
	void MoveForwardAxis(float Value);
	void MoveRightAxis(float Value);
	void SetSprintHeld(bool bHeld) { bSprinting = bHeld; }
	void ToggleCrouchAction();
	void ToggleFly();
	void SetFlyUpActive(bool bActive) { bFlyUpActive = bActive; }
	void SetFlyDownActive(bool bActive) { bFlyDownActive = bActive; }
	void ZoomCamera(float Steps);
	void SetHeadCovered(bool bCovered);

	// ---- 世界 / 规则接口 ----
	void TeleportToGroundCm(const FVector& GroundCm, float YawDeg, float PitchDeg = -10.0f);
	void ApplyKnockback(const FVector& DirXY, float StrengthCm);
	void SetCarryingScroll(bool bCarry);

	bool IsFlying() const { return bFlying; }
	bool IsCrouchActive() const { return bIsCrouched; }
	bool IsHeadCovered() const { return bHeadCovered; }
	bool IsCarryingScroll() const { return bCarrying; }
	bool HasSafeLocation() const { return bHasSafeLocation; }
	FVector GetLastSafeLocation() const { return LastSafeLocation; }
	FVector GetFeetLocation() const;
	float GetTargetZoomCm() const { return TargetZoomCm; }
	float GetCameraFov() const { return CurrentFov; }

private:
	UPROPERTY() TObjectPtr<USpringArmComponent> SpringArm;
	UPROPERTY() TObjectPtr<UCameraComponent> Camera;
	UPROPERTY() TObjectPtr<UThreeBodyHeroAppearance> HeroAppearance;

	// 状态
	bool bSprinting = false;
	bool bFlying = false;
	bool bFlyUpActive = false;
	bool bFlyDownActive = false;
	float FlyForward = 0.0f;
	float FlyRight = 0.0f;
	bool bCarrying = false;
	bool bHeadCovered = false;
	float TargetZoomCm = 740.0f;
	float CurrentFov = 55.0f;
	float SafeSampleTimer = 0.0f;
	FVector LastSafeLocation = FVector::ZeroVector;
	bool bHasSafeLocation = false;

	void BuildHeroVisual();
	void UpdateHeroVisual(float DeltaSeconds, float TimeSeconds);
	void UpdateWalkableGuard(float DeltaSeconds);
	void EnterFlightInternal();
	void ExitFlightInternal(bool bRestoreCamera);
};
