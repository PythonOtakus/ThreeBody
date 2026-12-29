#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "ThreeBodyPlayerController.generated.h"

class AThreeBodyCharacter;
class AThreeBodyGameMode;
class AThreeBodyHUD;

/**
 * 输入控制器：WASD/方向键随镜头移动，Shift 奔跑，空格跳跃/飞行上升，C 蹲伏/飞行下降，
 * 鼠标视角（带 ±35°..72° 俯仰限制），E 交互，T 天象，M/Tab 地图，V 飞行，H 隐藏 HUD，R 鱼干，1–8 地标传送。
 * 采用 C++ BindKey + DefaultInput.ini 轴映射，不依赖 EnhancedInput 资产文件。
 */
UCLASS()
class THREEBODY_API AThreeBodyPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AThreeBodyPlayerController();

	virtual void BeginPlay() override;
	virtual void SetupInputComponent() override;
	virtual void PlayerTick(float DeltaTime) override;

	void OpenMap();
	void CloseMap();
	bool IsMapOpen() const { return bMapOpen; }

private:
	bool bMapOpen = false;

	void OnMoveForward(float Value);
	void OnMoveRight(float Value);
	void OnTurn(float Value);
	void OnLookUp(float Value);
	void OnJumpPressed();
	void OnJumpReleased();
	void OnCPressed();
	void OnCReleased();
	void OnSprintPressed();
	void OnSprintReleased();
	void OnInteract();
	void OnCycleSky();
	void OnToggleMap();
	void OnToggleFly();
	void OnToggleHud();
	void OnUseRation();

	AThreeBodyCharacter* GetHero() const;
	AThreeBodyGameMode* GetGM() const;
	AThreeBodyHUD* GetThreeBodyHUD() const;
};
