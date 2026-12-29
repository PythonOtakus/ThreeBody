#include "ThreeBodyPlayerController.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyGameMode.h"
#include "ThreeBodyHUD.h"
#include "ThreeBody.h"

#include "Components/InputComponent.h"
#include "Engine/World.h"
#include "InputCoreTypes.h"

AThreeBodyPlayerController::AThreeBodyPlayerController()
{
	PrimaryActorTick.bCanEverTick = true;
	bShowMouseCursor = false;
	bEnableClickEvents = false;
	bEnableMouseOverEvents = false;
}

void AThreeBodyPlayerController::BeginPlay()
{
	Super::BeginPlay();
	bShowMouseCursor = false;
	SetInputMode(FInputModeGameOnly());
}

AThreeBodyCharacter* AThreeBodyPlayerController::GetHero() const
{
	return Cast<AThreeBodyCharacter>(GetPawn());
}

AThreeBodyGameMode* AThreeBodyPlayerController::GetGM() const
{
	return GetWorld() ? Cast<AThreeBodyGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
}

AThreeBodyHUD* AThreeBodyPlayerController::GetThreeBodyHUD() const
{
	return Cast<AThreeBodyHUD>(GetHUD());
}

void AThreeBodyPlayerController::OpenMap()
{
	if (bMapOpen) return;
	bMapOpen = true;
	if (AThreeBodyCharacter* Hero = GetHero())
	{
		Hero->MoveForwardAxis(0.0f);
		Hero->MoveRightAxis(0.0f);
	}
	bShowMouseCursor = true;
	FInputModeGameAndUI Mode;
	Mode.SetHideCursorDuringCapture(false);
	SetInputMode(Mode);
}

void AThreeBodyPlayerController::CloseMap()
{
	if (!bMapOpen) return;
	bMapOpen = false;
	bShowMouseCursor = false;
	SetInputMode(FInputModeGameOnly());
}

void AThreeBodyPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	if (!InputComponent) return;

	InputComponent->BindAxis(FName(TEXT("MoveForward")), this, &AThreeBodyPlayerController::OnMoveForward);
	InputComponent->BindAxis(FName(TEXT("MoveRight")), this, &AThreeBodyPlayerController::OnMoveRight);
	InputComponent->BindAxis(FName(TEXT("Turn")), this, &AThreeBodyPlayerController::OnTurn);
	InputComponent->BindAxis(FName(TEXT("LookUp")), this, &AThreeBodyPlayerController::OnLookUp);

	InputComponent->BindKey(EKeys::SpaceBar, IE_Pressed, this, &AThreeBodyPlayerController::OnJumpPressed);
	InputComponent->BindKey(EKeys::SpaceBar, IE_Released, this, &AThreeBodyPlayerController::OnJumpReleased);
	InputComponent->BindKey(EKeys::C, IE_Pressed, this, &AThreeBodyPlayerController::OnCPressed);
	InputComponent->BindKey(EKeys::C, IE_Released, this, &AThreeBodyPlayerController::OnCReleased);
	InputComponent->BindKey(EKeys::LeftShift, IE_Pressed, this, &AThreeBodyPlayerController::OnSprintPressed);
	InputComponent->BindKey(EKeys::LeftShift, IE_Released, this, &AThreeBodyPlayerController::OnSprintReleased);
	InputComponent->BindKey(EKeys::E, IE_Pressed, this, &AThreeBodyPlayerController::OnInteract);
	InputComponent->BindKey(EKeys::T, IE_Pressed, this, &AThreeBodyPlayerController::OnCycleSky);
	InputComponent->BindKey(EKeys::M, IE_Pressed, this, &AThreeBodyPlayerController::OnToggleMap);
	InputComponent->BindKey(EKeys::Tab, IE_Pressed, this, &AThreeBodyPlayerController::OnToggleMap);
	InputComponent->BindKey(EKeys::V, IE_Pressed, this, &AThreeBodyPlayerController::OnToggleFly);
	InputComponent->BindKey(EKeys::H, IE_Pressed, this, &AThreeBodyPlayerController::OnToggleHud);
	InputComponent->BindKey(EKeys::R, IE_Pressed, this, &AThreeBodyPlayerController::OnUseRation);
}

void AThreeBodyPlayerController::OnMoveForward(float Value)
{
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	if (bMapOpen)
	{
		Hero->MoveForwardAxis(0.0f);
		return;
	}
	Hero->MoveForwardAxis(Value);
}

void AThreeBodyPlayerController::OnMoveRight(float Value)
{
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	if (bMapOpen)
	{
		Hero->MoveRightAxis(0.0f);
		return;
	}
	Hero->MoveRightAxis(Value);
}

void AThreeBodyPlayerController::OnTurn(float Value)
{
	if (bMapOpen || FMath::Abs(Value) < 1.0e-4f) return;
	FRotator R = GetControlRotation();
	R.Yaw += Value * 1.65f;
	R.Roll = 0.0f;
	SetControlRotation(R);
}

void AThreeBodyPlayerController::OnLookUp(float Value)
{
	if (bMapOpen || FMath::Abs(Value) < 1.0e-4f) return;
	FRotator R = GetControlRotation();
	R.Pitch = FMath::Clamp(static_cast<float>(R.Pitch) + Value * 1.45f, -35.0f, 72.0f);
	R.Roll = 0.0;
	SetControlRotation(R);
}

void AThreeBodyPlayerController::OnJumpPressed()
{
	if (bMapOpen) return;
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	if (Hero->IsFlying()) Hero->SetFlyUpActive(true);
	else Hero->Jump();
}

void AThreeBodyPlayerController::OnJumpReleased()
{
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	if (Hero->IsFlying()) Hero->SetFlyUpActive(false);
	else Hero->StopJumping();
}

void AThreeBodyPlayerController::OnCPressed()
{
	if (bMapOpen) return;
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	if (Hero->IsFlying()) Hero->SetFlyDownActive(true);
	else Hero->ToggleCrouchAction();
}

void AThreeBodyPlayerController::OnCReleased()
{
	if (AThreeBodyCharacter* Hero = GetHero())
	{
		Hero->SetFlyDownActive(false);
	}
}

void AThreeBodyPlayerController::OnSprintPressed()
{
	if (AThreeBodyCharacter* Hero = GetHero()) Hero->SetSprintHeld(true);
}

void AThreeBodyPlayerController::OnSprintReleased()
{
	if (AThreeBodyCharacter* Hero = GetHero()) Hero->SetSprintHeld(false);
}

void AThreeBodyPlayerController::OnInteract()
{
	if (bMapOpen) return;
	if (AThreeBodyGameMode* GM = GetGM()) GM->Interact();
}

void AThreeBodyPlayerController::OnCycleSky()
{
	if (AThreeBodyGameMode* GM = GetGM()) GM->CycleSky();
}

void AThreeBodyPlayerController::OnToggleMap()
{
	if (bMapOpen) CloseMap();
	else OpenMap();
}

void AThreeBodyPlayerController::OnToggleFly()
{
	if (AThreeBodyCharacter* Hero = GetHero())
	{
		Hero->ToggleFly();
		if (AThreeBodyGameMode* GM = GetGM())
		{
			GM->SetToast(Hero->IsFlying()
				? TEXT("飞行观景 · WASD 平移 / 空格上升 / C 下降 / Shift 加速 / V 返回")
				: TEXT("已返回随行第三人称镜头"), 3.0f);
		}
	}
}

void AThreeBodyPlayerController::OnToggleHud()
{
	if (AThreeBodyGameMode* GM = GetGM())
	{
		GM->ToggleHud();
		// 隐藏 HUD 时若地图还开着，必须同时退出地图输入模式，避免角色被锁住移动。
		if (GM->IsHudHidden() && bMapOpen) CloseMap();
	}
}

void AThreeBodyPlayerController::OnUseRation()
{
	if (bMapOpen) return;
	if (AThreeBodyGameMode* GM = GetGM()) GM->UseRation();
}

void AThreeBodyPlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;

	if (bMapOpen && WasInputKeyJustPressed(EKeys::Escape))
	{
		CloseMap();
	}

	if (WasInputKeyJustPressed(EKeys::MouseScrollUp)) Hero->ZoomCamera(1.0f);
	if (WasInputKeyJustPressed(EKeys::MouseScrollDown)) Hero->ZoomCamera(-1.0f);

	// 1–8 地标跳转（与网页版一致）
	const FKey DigitKeys[8] = { EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four, EKeys::Five, EKeys::Six, EKeys::Seven, EKeys::Eight };
	for (int32 I = 0; I < 8; ++I)
	{
		if (WasInputKeyJustPressed(DigitKeys[I]))
		{
			if (AThreeBodyGameMode* GM = GetGM()) GM->TeleportToRegion(I);
			break;
		}
	}

	// 路线图鼠标点击：点击地图上的地标圆圈或右侧列表项直接传送
	if (bMapOpen && WasInputKeyJustPressed(EKeys::LeftMouseButton))
	{
		float Mx = 0.0f, My = 0.0f;
		if (GetMousePosition(Mx, My))
		{
			if (AThreeBodyHUD* HUD = GetThreeBodyHUD())
			{
				int32 Region = -1;
				if (HUD->HitTestMap(FVector2D(Mx, My), Region))
				{
					if (AThreeBodyGameMode* GM = GetGM()) GM->TeleportToRegion(Region);
				}
			}
		}
	}
}
