#include "ThreeBodyPlayerController.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyGameMode.h"
#include "ThreeBodyHUD.h"
#include "ThreeBody.h"
#include "ThreeBodyFireBridge.h"

#include "Components/InputComponent.h"
#include "Engine/World.h"
#include "InputCoreTypes.h"
extern bool ThreeBodyChartInput(AThreeBodyPlayerController*,bool,bool);
extern bool ThreeBodyFrontActive(const APlayerController*);
extern float ThreeBodyLookScale(const APlayerController*,bool);

#if !UE_BUILD_SHIPPING
#include "Generated/ThreeBodyWorldData.h"
#include "ThreeBodyGM.inl"
#endif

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
	if (auto* Hero=GetHero()) Hero->MoveForwardAxis(bMapOpen ? Hero->ForwardInput(TEXT("mapForward"),Value) : Value);
}

void AThreeBodyPlayerController::OnMoveRight(float Value)
{
	if (auto* Hero=GetHero()) Hero->MoveRightAxis(bMapOpen ? Hero->ForwardInput(TEXT("mapRight"),Value) : Value);
}

void AThreeBodyPlayerController::OnTurn(float Value)
{
	if (auto* Hero=GetHero()) Hero->ForwardInput(bMapOpen ? TEXT("mapLook") : TEXT("turn"),Value*ThreeBodyLookScale(this,false));
}

void AThreeBodyPlayerController::OnLookUp(float Value)
{
	if (auto* Hero=GetHero()) Hero->ForwardInput(bMapOpen ? TEXT("mapLook") : TEXT("look"),Value*ThreeBodyLookScale(this,true));
}

namespace
{
	// Sample on discrete presses only. Releases must always reach the engine.
	FString ManagedInput(const AThreeBodyPlayerController* PC, const TCHAR* Key,
		bool Map, bool Fly=false, bool Hidden=false)
	{
		if (ThreeBodyFrontActive(PC)) return TEXT("block");
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("mode"),TEXT("input"));
		Input->SetStringField(TEXT("key"),Key);
		Input->SetBoolField(TEXT("map"),Map);
		Input->SetBoolField(TEXT("fly"),Fly);
		Input->SetBoolField(TEXT("hidden"),Hidden);
#if !UE_BUILD_SHIPPING
		Input->SetBoolField(TEXT("panel"),ThreeBodyGM::IsOpen(PC));
#else
		Input->SetBoolField(TEXT("panel"),false);
#endif
		FString Effect;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("panel"),Input,Effect)) return TEXT("block");
		return Effect;
	}
}

void AThreeBodyPlayerController::OnJumpPressed()
{
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	const FString Effect=ManagedInput(this,TEXT("jump"),bMapOpen,Hero->IsFlying());
	if (Effect==TEXT("ascend")) Hero->SetFlyUpActive(true);
	else if (Effect==TEXT("jump")) Hero->ForwardInput(TEXT("jump"));
}

void AThreeBodyPlayerController::OnJumpReleased()
{
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	if (Hero->IsFlying()) Hero->SetFlyUpActive(false);
	else Hero->ForwardInput(TEXT("release"));
}

void AThreeBodyPlayerController::OnCPressed()
{
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	const FString Effect=ManagedInput(this,TEXT("crouch"),bMapOpen,Hero->IsFlying());
	if (Effect==TEXT("descend")) Hero->SetFlyDownActive(true);
	else if (Effect==TEXT("crouch")) Hero->ToggleCrouchAction();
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
	if (ManagedInput(this,TEXT("sprint"),bMapOpen)!=TEXT("sprint")) return;
	if (AThreeBodyCharacter* Hero = GetHero()) Hero->SetSprintHeld(true);
}

void AThreeBodyPlayerController::OnSprintReleased()
{
	if (AThreeBodyCharacter* Hero = GetHero()) Hero->SetSprintHeld(false);
}

void AThreeBodyPlayerController::OnInteract()
{
	if (ManagedInput(this,TEXT("interact"),bMapOpen)!=TEXT("interact")) return;
	if (AThreeBodyGameMode* GM = GetGM()) GM->Interact();
}

void AThreeBodyPlayerController::OnCycleSky()
{
	if (ManagedInput(this,TEXT("sky"),bMapOpen)!=TEXT("sky")) return;
	if (AThreeBodyGameMode* GM = GetGM()) GM->CycleSky();
}

void AThreeBodyPlayerController::OnToggleMap()
{
	if (bMapOpen && WasInputKeyJustPressed(EKeys::Tab) && !ThreeBodyFrontActive(this) && ThreeBodyChartInput(this,true,false)) return;
	const FString Effect=ManagedInput(this,TEXT("map"),bMapOpen);
	if (Effect==TEXT("close")) CloseMap();
	else if (Effect==TEXT("open")) OpenMap();
}

namespace
{
	FString ManagedText(const TCHAR* Key)
	{
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("task"),TEXT("message"));
		Input->SetStringField(TEXT("key"),Key);
		FString Reply;
		FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gmRuntime"),Input,Reply);
		return Reply;
	}
}

void AThreeBodyPlayerController::OnToggleFly()
{
	if (ManagedInput(this,TEXT("fly"),bMapOpen)!=TEXT("fly")) return;
	if (AThreeBodyCharacter* Hero = GetHero())
	{
		Hero->ToggleFly();
		if (AThreeBodyGameMode* GM = GetGM())
		{
			GM->SetToast(Hero->IsFlying() ? ManagedText(TEXT("flyToastOn")) : ManagedText(TEXT("flyToastOff")), 3.0f);
		}
	}
}

void AThreeBodyPlayerController::OnToggleHud()
{
	if (AThreeBodyGameMode* GM = GetGM())
	{
		const FString Effect=ManagedInput(this,TEXT("hud"),bMapOpen,false,GM->IsHudHidden());
		if (Effect!=TEXT("hud") && Effect!=TEXT("hideClose")) return;
		GM->ToggleHud();
		// 隐藏 HUD 时若地图还开着，必须同时退出地图输入模式，避免角色被锁住移动。
		if (Effect==TEXT("hideClose")) CloseMap();
	}
}

void AThreeBodyPlayerController::OnUseRation()
{
	if (ManagedInput(this,TEXT("ration"),bMapOpen)!=TEXT("ration")) return;
	if (AThreeBodyGameMode* GM = GetGM()) GM->UseRation();
}

void AThreeBodyPlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);
	if (ThreeBodyFrontActive(this)) return;
#if !UE_BUILD_SHIPPING
	if (ThreeBodyGM::Tick(this)) return;
#endif
	if (!bMapOpen && WasInputKeyJustPressed(EKeys::Enter))
		if (auto* Mode=GetGM()) Mode->SkipVoice();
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

	if (bMapOpen && WasInputKeyJustPressed(EKeys::RightMouseButton)) ThreeBodyChartInput(this,false,true);
	// Both layers require a second selection before travel.
	if (bMapOpen && WasInputKeyJustPressed(EKeys::LeftMouseButton)) ThreeBodyChartInput(this,false,false);
}
