#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "ThreeBodyTypes.h"
#include "ThreeBodyFireBridge.h"
#include "Generated/ThreeBodyWorldData.h"
#include "ThreeBodyGameMode.generated.h"

class AThreeBodyWorldDirector;
class AThreeBodyCharacter;
class AThreeBodyPlayerController;
class AThreeBodyFireFXActor;

/**
 * 朝歌之路规则核心。
 * StartPlay 时在运行时搭建世界，随后管理天象、地标、生存数值、换影遮挡、巨摆扫掠、占卜验证、
 * 皮卷搬运、追随者同行与所有 E 键交互。所有数值与导出数据 / 网页版保持一致或在 HUD 明确说明。
 */
UCLASS()
class THREEBODY_API AThreeBodyGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AThreeBodyGameMode();

	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
	virtual void StartPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	// ---- HUD / 角色读取的状态 ----
	EThreeBodySky GetSky() const { return Sky; }
	FString GetSkyLabel() const;
	float GetWarmth() const { return Warmth; }
	float GetHeat() const { return Heat; }
	float GetRescueRemaining() const { return RescueRemaining; }
	int32 GetWoodCount() const { return FireState.WoodCarried; }
	int32 GetRationCount() const { return RationCount; }
	bool IsCarryingScroll() const { return bCarryingScroll; }
	int32 GetDeliveredScrolls() const { return DeliveredScrolls; }
	int32 GetObserveCount() const { return ObserveCount; }
	bool IsObserving() const { return bObserving; }
	float GetObserveProgress01() const { return bObserving ? FMath::Clamp(ObserveTimer / ThreeBodyWorldData::ObserveSeconds, 0.0f, 1.0f) : 0.0f; }
	bool IsInShade() const { return bInShade; }
	bool IsHeadCovered() const { return bHeadCovered; }
	bool IsTransportUnlocked() const { return bTransportUnlocked; }
	int32 GetVisitedMask() const { return VisitedMask; }
	int32 GetCurrentRegion() const { return CurrentRegion; }
	bool IsHudHidden() const { return bHudHidden; }
	bool IsCompanionsFollowing() const { return bCompanionsFollowing; }
	bool IsFollowerRevived() const { return bFollowerRevived; }
	bool IsProphecyComplete() const { return bProphecyComplete; }
	bool IsEndingSeen() const { return bEndingSeen; }
	int32 GetLocalShadeTarget(FVector& OutCm) const;
	bool IsShadeChallengePassed() const { return bShadeChallengePassed; }
	bool IsFireLit() const { return FireState.bLit; }

	// ---- A–B 枯树火场（Fire 分工）----
	int32 GetFireStrikeCount() const { return FireState.StrikeCount; }
	int32 GetFireStrikesNeeded() const { return FFirePlayState::StrikesToIgnite; }
	bool IsFireStriking() const { return FireState.IsStriking(); }
	bool IsFireSparking() const { return FireState.IsSparking(); }
	bool IsFireIgniteTransition() const { return FireState.IsIgniteTransition(); }
	float GetFireSpark01() const { return FireState.GetSpark01(); }
	float GetFireIgniteBlend01() const { return FireState.GetIgniteBlend01(); }
	float GetFireStrikeLock01() const { return FireState.GetStrikeLock01(); }
	int32 GetFireSparkBurstSerial() const { return FireState.SparkBurstSerial; }
	float GetFireWarmthRate() const { return FireWarmth.RatePerSec; }
	const FFireWarmthBreakdown& GetFireWarmthBreakdown() const { return FireWarmth; }
	const FString& GetFireWarmthLabel() const { return FireWarmthLabel; }
	FString GetFireWarmthTip() const;
	int32 GetProphecyStage() const { return ProphecyStage; }
	float GetThaw() const { return Thaw; }
	float GetGameTime() const { return GameTime; }
	float GetPendulumDanger01() const;
	float GetPendulumTimeToCenter() const;
	float GetPendulumPhase01() const;
	int32 GetPendulumHitStreak() const { return PendulumHitStreak; }
	FString GetObjectiveText() const;
	FString GetToastText() const;
	float GetToastRemaining() const;
	void SkipVoice();
	bool HasVoice() const;
	const TArray<FString>& GetJournal() const { return Journal; }
	FString GetJournalLine(int32 BackIndex) const;
	FString GetInteractPrompt() const;
	AThreeBodyWorldDirector* GetDirector() const { return Director; }

	// ---- 输入 ----
	void Interact();
	void CycleSky();
	void SetSky(EThreeBodySky NewSky, bool bShowToast = true);
	void UseRation();
	void TeleportToRegion(int32 RegionIndex);
	void TeleportHeroToGround(const FVector& GroundCm, float YawDeg);
#if !UE_BUILD_SHIPPING
	bool GMApplyVitals(const TCHAR* Mode) { return !ApplyVitals(Mode).IsEmpty(); }
#endif
	bool ConfirmFreezeRecovery();
	void ToggleHud();
	void SetToast(const FString& Text, float Seconds = 3.2f);

	FString RunSlot(const TCHAR* Operation, int32 Slot=0, bool* Restored=nullptr);
private:
	bool ApplyChapterEvent(const TCHAR* EventKey);
	bool PatchRunState(const TFunctionRef<void(TSharedRef<FJsonObject>&)>& Build);
	bool ApplyRunStateFields(const TSharedRef<FJsonObject>& Fields);
	void ApplyRunStateSnapshot(const TSharedPtr<FJsonObject>& State);
	void InitRunState(int32 InitialRation, float InitialThaw, int32 InitialProphecy, float InitialCooldown);
	bool ImportRunState(const TSharedPtr<FJsonObject>& Loaded);
	bool ExportRunStateSave(const TSharedRef<FJsonObject>& External, TSharedPtr<FJsonObject>& OutState);
	int RunAdventureFlow(AThreeBodyCharacter* Hero, const TSharedRef<FJsonObject>& FlowInput);
	UPROPERTY() TObjectPtr<AThreeBodyWorldDirector> Director;

	// 天象与时间
	EThreeBodySky Sky = EThreeBodySky::Dusk;
	FString ManagedSession=FGuid::NewGuid().ToString();
	void RunAdventure(float DeltaSeconds,AThreeBodyCharacter* Hero,const FThreeBodyClimateRates& Climate);
	float GameTime = 0.0f;
	float Thaw = 0.0f;

	// 生存与携带物
	FString ApplyVitals(const TCHAR* Mode,float A=0.f,float B=0.f,bool HasCheckpoint=false);
	float Warmth = 0.0f;
	float Heat = 0.0f;
	float RescueRemaining = 0.0f;
	int32 RationCount = 0;
	bool bCarryingScroll = false;
	int32 DeliveredScrolls = 0;
	TArray<bool> WoodTaken;
	TArray<bool> ScrollTaken;

	// 换影
	bool bInShade = false;
	bool bRawShade = false;
	bool bHeadCovered = false;
	bool bShadeChallengePassed = false;
	bool bAutoHeatTriggered = false;
	float ShadeSampleTimer = 0.0f;
	float ShadePendingTimer = 0.0f;
	float ShadeHoldSeconds = 0.0f;

	// 观测 / 占卜 / 干仓
	int32 ObserveCount = 0;
	bool bObserving = false;
	float ObserveTimer = 0.0f;
	int32 ProphecyStage = 0;
	bool bProphecyComplete = false;
	bool bTransportUnlocked = false;
	bool bFollowerRevived = false;
	bool bFollowerAtH = false;
	bool bEndingSeen = false;

	// A–B 枯树火场：打火状态机 / 靠火回暖 / 一次性火星表现
	// FireState 保留已提交快照，营火规则由 FireBridge 调用 C# 执行。
	FFirePlayState FireState;
	FThreeBodyFireRulesBridge FireBridge;
	FFireWarmthBreakdown FireWarmth;
	FString FireWarmthLabel;
	int32 FireWarmthLabelTier = -1;
	float FireWarmthLabelRate = 0.0f;
	void RefreshFireWarmthLabel();
	UPROPERTY() TObjectPtr<AThreeBodyFireFXActor> FireFX;

	// 区域 / 同伴
	int32 VisitedMask = 0;
	int32 CurrentRegion = -1;
	bool bCompanionsFollowing = false;
	FVector WenwangGroundCm = FVector::ZeroVector;
	FVector FollowerGroundCm = FVector::ZeroVector;
	int32 DialogueCursor = 0;

	// 巨摆碰撞
	float PendulumHitCooldown = 0.0f;
	float PendulumStreakTimer = 0.0f;
	int32 PendulumHitStreak = 0;

	// HUD 消息
	bool bHudHidden = false;
	FString ToastText;
	float ToastRemaining = 0.0f;
	FString JournalSnapshot;
	TArray<FString> Journal;

	// 内部步骤
	AThreeBodyPlayerController* GetPC() const;
	AThreeBodyCharacter* GetHero() const;
	void AddJournal(const FString& Line);
	void UpdateRegion(AThreeBodyCharacter* Hero);
	void UpdateObserving(float DeltaSeconds, AThreeBodyCharacter* Hero);
	void UpdateShadeAndHeat(float DeltaSeconds, AThreeBodyCharacter* Hero, FThreeBodyClimateRates& Climate);
	void UpdateWarmth(float DeltaSeconds, AThreeBodyCharacter* Hero);
	void UpdateFirePresentation(float DeltaSeconds);
	void ResetFireTransientOnTeleport();
	void UpdatePendulumCollision(float DeltaSeconds, AThreeBodyCharacter* Hero);
	void UpdateCompanions(float DeltaSeconds, AThreeBodyCharacter* Hero);
	bool ComputeShadeByRay(const AThreeBodyCharacter* Hero) const;
	bool FindInteractContext(EThreeBodyInteract& OutKind, int32& OutIndex, FString& OutPrompt) const;
	void AdvanceProphecy();

	float GetSpawnYawDeg(int32 RegionIndex) const;
	int32 FindNearestRegion(const FVector& WorldCm) const;
	void PlaceCompanionsNearHero(const FVector& HeroGroundCm, float HeroYawDeg);

	// 冒烟测试：仅 -ThreeBodySmokeTest 命令行启用，正常游戏不进入。
	void BeginSmokeTest();
	void TickSmokeTest(float DeltaSeconds);
	void FinishSmokeTest(bool bPass, const FString& Reason);
	bool bSmokeTestActive = false;
	int32 SmokeStage = 0;
	int32 SmokeExitCode = 0;
	int32 SmokeFrames = 0;
	int32 SmokeMoveFrames = 0;
	float SmokeStageTime = 0.0f;
	float SmokeTotalTime = 0.0f;
	float SmokeMoveDeltaCm = 0.0f;
	float SmokeShotStableTime = 0.0f;
	double SmokeStageWallStart = 0.0;
	double SmokeShotLastWall = 0.0;
	int32 SmokeLastShotSize = 0;
	FString SmokeOutDir;
	FString SmokeShotPath;
	FString SmokeRhiName;
	FString SmokeMapName;
	FVector SmokeStartLocation = FVector::ZeroVector;

	// 火场验收入口：仅 -ThreeBodyFireSelfTest 命令行启用，运行纯逻辑 + 真实 GameMode/Director 流程后退出。
	void TickFireSelfTest();
	bool RunFireRuntimeSelfTests(FString& OutReport);
	bool bFireSelfTestActive = false;
	bool bFireSelfTestDone = false;
	int32 FireSelfTestExitCode = 0;
	float FireSelfTestTime = 0.0f;
};
