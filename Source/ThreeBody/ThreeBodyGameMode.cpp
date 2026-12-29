#include "ThreeBodyGameMode.h"
#include "ThreeBodyLocalization.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyWorldDirector.h"
#include "ThreeBodyPlayerController.h"
#include "ThreeBodyHUD.h"
#include "ThreeBodyMath.h"
#include "ThreeBody.h"
#include "ThreeBodyFireInteraction.h"
#include "ThreeBodyGameModeBox.inl"

#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/PlayerStart.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/CapsuleComponent.h"
#include "DynamicRHI.h"
#include "UnrealClient.h"
#include "Misc/App.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "ThreeBodyVoice.inl"

namespace
{
	FString RegionLetter(TCHAR C)
	{
		FString S;
		S.AppendChar(C);
		return S;
	}

	float SweptBobDistance(const FVector& PrevBob, const FVector& CurrBob, const FVector& HeroA, const FVector& HeroB)
	{
		FVector Ball, Capsule;
		FMath::SegmentDistToSegmentSafe(PrevBob,CurrBob,HeroA,HeroB,Ball,Capsule);
		return FVector::Distance(Ball,Capsule);
	}



	// 同伴前景避让平滑状态（单一常驻 PIE 世界；切换世界/传送时清零，不改 GameMode 类布局）
	struct FCompanionAvoidCache
	{
		const UWorld* World = nullptr;
		FVector Offset[2] = { FVector::ZeroVector, FVector::ZeroVector };
	};
	struct FCompanionSteering
	{
		float Side[2] = {};
		float Yaw[2] = {};
		bool FacingValid[2] = {};
		float FormationYaw = 0.f;
		bool FormationValid = false;
		float FormationPrevX = 0.f;
		float FormationPrevY = 0.f;
		float FormationTravelX = 0.f;
		float FormationTravelY = 0.f;
	};
	FCompanionAvoidCache GCompanionAvoidCache;
	FCompanionSteering GCompanionSteering;

	/** AdventureNext 运行期状态（挂在既有木箱 FState 上；按 World 生命周期创建/清理）。 */
	ThreeBodyAdventureNext::FRunState* GetAdv(const UWorld* World)
	{
		ThreeBodyBoxObs::FState* S = ThreeBodyBoxObs::FindState(World);
		return S ? &S->Adv : nullptr;
	}
}

#if WITH_EDITOR
static FAutoConsoleCommandWithWorld GThreeBodyClimateSnapshot(
	TEXT("tb.ClimateSnapshot"), TEXT("Read-only survival snapshot for PIE hot reload checks"),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		auto* GM = World ? World->GetAuthGameMode<AThreeBodyGameMode>() : nullptr;
		if (!GM) return;
		const auto* Adv = GetAdv(World);
		UE_LOG(LogThreeBody, Display, TEXT("[ClimateSnapshot] id=%u sky=%d warmth=%.5f heat=%.5f wood=%d strikes=%d lit=%d region=%d phase=%d lake=%d wet=%.3f journal=%d objective=%u"),
			GM->GetUniqueID(), static_cast<int32>(GM->GetSky()), GM->GetWarmth(), GM->GetHeat(), GM->GetWoodCount(),
			GM->GetFireStrikeCount(), GM->IsFireLit(), GM->GetCurrentRegion(), Adv ? Adv->CPhase : -1,
			Adv ? Adv->LakeStage : -1, Adv ? Adv->WetTimer : 0.f, GM->GetJournal().Num(), GetTypeHash(GM->GetObjectiveText()));
	}));
#endif

AThreeBodyGameMode::AThreeBodyGameMode()
{
	PrimaryActorTick.bCanEverTick = true;
	DefaultPawnClass = AThreeBodyCharacter::StaticClass();
	PlayerControllerClass = AThreeBodyPlayerController::StaticClass();
	HUDClass = AThreeBodyHUD::StaticClass();
}

AThreeBodyPlayerController* AThreeBodyGameMode::GetPC() const
{
	UWorld* W = GetWorld();
	return W ? Cast<AThreeBodyPlayerController>(W->GetFirstPlayerController()) : nullptr;
}

AThreeBodyCharacter* AThreeBodyGameMode::GetHero() const
{
	AThreeBodyPlayerController* PC = GetPC();
	return PC ? Cast<AThreeBodyCharacter>(PC->GetPawn()) : nullptr;
}

void AThreeBodyGameMode::ApplyRunStateSnapshot(const TSharedPtr<FJsonObject>& State)
{
	if (!State.IsValid()) return;
	if (auto* Adv = GetAdv(GetWorld()))
		ThreeBodyAdventureNext::ApplyRunStateSnapshot(*Adv, State);
	auto Bool = [&](const TCHAR* Key, bool& Value) { bool X = false; if (State->TryGetBoolField(Key, X)) Value = X; };
	auto Int = [&](const TCHAR* Key, int32& Value) { double X = 0; if (State->TryGetNumberField(Key, X)) Value = static_cast<int32>(FMath::RoundToInt(X)); };
	auto Flt = [&](const TCHAR* Key, float& Value) { double X = 0; if (State->TryGetNumberField(Key, X)) Value = static_cast<float>(X); };
	Flt(TEXT("Thaw"), Thaw);
	Int(TEXT("RationCount"), RationCount);
	Bool(TEXT("bCarryingScroll"), bCarryingScroll);
	Int(TEXT("DeliveredScrolls"), DeliveredScrolls);
	Bool(TEXT("bHeadCovered"), bHeadCovered);
	Bool(TEXT("bShadeChallengePassed"), bShadeChallengePassed);
	Bool(TEXT("bAutoHeatTriggered"), bAutoHeatTriggered);
	Flt(TEXT("ShadeHoldSeconds"), ShadeHoldSeconds);
	Int(TEXT("ObserveCount"), ObserveCount);
	Bool(TEXT("bObserving"), bObserving);
	Flt(TEXT("ObserveTimer"), ObserveTimer);
	Int(TEXT("ProphecyStage"), ProphecyStage);
	Bool(TEXT("bProphecyComplete"), bProphecyComplete);
	Bool(TEXT("bTransportUnlocked"), bTransportUnlocked);
	Bool(TEXT("bFollowerRevived"), bFollowerRevived);
	Bool(TEXT("bFollowerAtH"), bFollowerAtH);
	Bool(TEXT("bEndingSeen"), bEndingSeen);
	Int(TEXT("VisitedMask"), VisitedMask);
	Int(TEXT("CurrentRegion"), CurrentRegion);
	Bool(TEXT("bCompanionsFollowing"), bCompanionsFollowing);
	Int(TEXT("DialogueCursor"), DialogueCursor);
	Flt(TEXT("PendulumHitCooldown"), PendulumHitCooldown);
	Flt(TEXT("PendulumStreakTimer"), PendulumStreakTimer);
	Int(TEXT("PendulumHitStreak"), PendulumHitStreak);
}

bool AThreeBodyGameMode::ApplyRunStateFields(const TSharedRef<FJsonObject>& Fields)
{
	auto Input = MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("session"), ManagedSession);
	Input->SetStringField(TEXT("mode"), TEXT("apply"));
	Input->SetObjectField(TEXT("fields"), Fields);
	FString Reply;
	TSharedPtr<FJsonObject> Root, State;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"), Input, Reply)
		|| !ThreeBodyAdventureNext::ParseRunStateReply(Reply, Root, State))
	{
		UE_LOG(LogThreeBody, Warning, TEXT("[RunState] apply failed: %s"), *Reply.Left(160));
		return false;
	}
	ApplyRunStateSnapshot(State);
	return true;
}

bool AThreeBodyGameMode::PatchRunState(const TFunctionRef<void(TSharedRef<FJsonObject>&)>& Build)
{
	auto Fields = MakeShared<FJsonObject>();
	Build(Fields);
	return ApplyRunStateFields(Fields);
}

void AThreeBodyGameMode::InitRunState(int32 InitialRation, float InitialThaw, int32 InitialProphecy, float InitialCooldown)
{
	auto Fields = MakeShared<FJsonObject>();
	Fields->SetNumberField(TEXT("RationCount"), InitialRation);
	Fields->SetNumberField(TEXT("Thaw"), InitialThaw);
	Fields->SetNumberField(TEXT("ProphecyStage"), InitialProphecy);
	Fields->SetNumberField(TEXT("PendulumHitCooldown"), InitialCooldown);
	auto Input = MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("session"), ManagedSession);
	Input->SetStringField(TEXT("mode"), TEXT("init"));
	Input->SetObjectField(TEXT("fields"), Fields);
	FString Reply;
	TSharedPtr<FJsonObject> Root, State;
	if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"), Input, Reply)
		&& ThreeBodyAdventureNext::ParseRunStateReply(Reply, Root, State))
		ApplyRunStateSnapshot(State);
	else
		UE_LOG(LogThreeBody, Error, TEXT("[RunState] init failed: %s"), *Reply.Left(160));
}

bool AThreeBodyGameMode::ImportRunState(const TSharedPtr<FJsonObject>& Loaded)
{
	auto Input = MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("session"), ManagedSession);
	Input->SetStringField(TEXT("mode"), TEXT("import"));
	Input->SetObjectField(TEXT("state"), Loaded);
	FString Reply;
	TSharedPtr<FJsonObject> Root, State;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"), Input, Reply)
		|| !ThreeBodyAdventureNext::ParseRunStateReply(Reply, Root, State))
	{
		UE_LOG(LogThreeBody, Warning, TEXT("[RunState] import failed: %s"), *Reply.Left(160));
		return false;
	}
	ApplyRunStateSnapshot(State);
	return true;
}

bool AThreeBodyGameMode::ExportRunStateSave(const TSharedRef<FJsonObject>& External, TSharedPtr<FJsonObject>& OutState)
{
	auto Input = MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("session"), ManagedSession);
	Input->SetStringField(TEXT("mode"), TEXT("export"));
	Input->SetObjectField(TEXT("external"), External);
	FString Reply;
	TSharedPtr<FJsonObject> Root;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"), Input, Reply)
		|| !ThreeBodyAdventureNext::ParseRunStateReply(Reply, Root, OutState))
	{
		UE_LOG(LogThreeBody, Warning, TEXT("[RunState] export failed: %s"), *Reply.Left(160));
		return false;
	}
	return true;
}

float AThreeBodyGameMode::GetSpawnYawDeg(int32 RegionIndex) const
{
	using namespace ThreeBodyWorldData;
	const int32 R = FMath::Clamp(RegionIndex, 0, NumRegions - 1);
	const float Sx = Spawns[R].X, Sz = Spawns[R].Z;
	const auto* Adv=GetAdv(GetWorld());
	auto Input = MakeShared<FJsonObject>();
	Input->SetNumberField(TEXT("x"), Sx);
	Input->SetNumberField(TEXT("z"), Sz);
	Input->SetNumberField(TEXT("region"), R);
	Input->SetNumberField(TEXT("phase"), Adv ? Adv->CPhase : -1);
	Input->SetBoolField(TEXT("passed"), bShadeChallengePassed);
	Input->SetNumberField(TEXT("oldX"), Adv ? Adv->Config.CShadeOldCm.X*.01 : 0);
	Input->SetNumberField(TEXT("oldZ"), Adv ? Adv->Config.CShadeOldCm.Y*.01 : 0);
	Input->SetNumberField(TEXT("newX"), Adv ? Adv->Config.CShadeNewCm.X*.01 : 0);
	Input->SetNumberField(TEXT("newZ"), Adv ? Adv->Config.CShadeNewCm.Y*.01 : 0);
	Input->SetStringField(TEXT("mode"),TEXT("yaw"));
	const FRouteDef& Gold = Routes[0];
	TArray<TSharedPtr<FJsonValue>> YawSamples;
	for (int32 I=0; I<Gold.NumPoints; ++I)
	{
		const FColoredPoint& P = ThreeBodyPalaceLayout::Point(Gold.FirstPoint+I);
		YawSamples.Add(MakeShared<FJsonValueNumber>(P.X));
		YawSamples.Add(MakeShared<FJsonValueNumber>(P.Z));
	}
	Input->SetArrayField(TEXT("points"),YawSamples);
	float Facing[1];
	return ThreeBodyRuleQuery::Read(TEXT("spawn"),Input,Facing) ? Facing[0] : 0.f;
}

void AThreeBodyGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
	// 玩家 Pawn 在世界 BeginPlay 之前生成，因此先放一个 A 地标处的 PlayerStart；
	// StartPlay 搭建完地形后会再次精确对齐到地面。
	if (UWorld* W = GetWorld())
	{
		using namespace ThreeBodyWorldData;
		const float X = Spawns[0].X, Z = Spawns[0].Z;
		const FVector Loc(X * 100.0f, Z * 100.0f, ThreeBody::TerrainHeightM(X, Z) * 100.0f + 100.0f);
		const FRotator Rot(0.0f, GetSpawnYawDeg(0), 0.0f);
		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		W->SpawnActor<APlayerStart>(APlayerStart::StaticClass(), Loc, Rot, Params);
	}
}

static FString StoryLine(const TCHAR* Key)
{
	auto Request=MakeShared<FJsonObject>();
	Request->SetStringField(TEXT("key"),Key);
	FString Reply;
	FThreeBodyFireRulesBridge::QueryGameplay(TEXT("storyLine"),Request,Reply);
	return Reply;
}

static FString UiText(TSharedRef<FJsonObject> Request)
{
	FString Reply;
	return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("text"),Request,Reply) ? Reply : FString();
}

static FString SkyToastText(const FString& Name)
{
	auto Request=MakeShared<FJsonObject>();
	Request->SetStringField(TEXT("mode"),TEXT("sky"));
	Request->SetStringField(TEXT("name"),Name);
	return UiText(Request);
}

static FString ArrivalText(const FString& Letter,const FString& Name)
{
	auto Request=MakeShared<FJsonObject>();
	Request->SetStringField(TEXT("mode"),TEXT("arrival"));
	Request->SetStringField(TEXT("letter"),Letter);
	Request->SetStringField(TEXT("name"),Name);
	return UiText(Request);
}

static FString RegionJournalText(const FString& Letter,const FString& Desc)
{
	auto Request=MakeShared<FJsonObject>();
	Request->SetStringField(TEXT("mode"),TEXT("regionJournal"));
	Request->SetStringField(TEXT("letter"),Letter);
	Request->SetStringField(TEXT("desc"),Desc);
	return UiText(Request);
}

static FString ObjectiveFallbackText()
{
	auto Request=MakeShared<FJsonObject>();
	Request->SetStringField(TEXT("mode"),TEXT("objectiveFallback"));
	return UiText(Request);
}

static FString SystemMessage(const TCHAR* Key)
{
	auto Request=MakeShared<FJsonObject>();
	Request->SetStringField(TEXT("task"),TEXT("message"));
	Request->SetStringField(TEXT("key"),Key);
	FString Reply;
	FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gmRuntime"),Request,Reply);
	return Reply;
}

FString AThreeBodyGameMode::RunSlot(const TCHAR* Operation, int32 Slot, bool* Restored)
{
	if (Restored) *Restored=false;
	auto* Box=ThreeBodyBoxObs::FindState(GetWorld());
	auto* PawnActor=GetHero();
	if (!Box || !PawnActor || !Director) return SystemMessage(TEXT("archiveNotReady"));
	auto& A=Box->Adv;
	auto Input=MakeShared<FJsonObject>();
	auto Data=MakeShared<FJsonObject>();
	TSharedPtr<FJsonObject> Loaded;
	FVector Feet=PawnActor->GetFeetLocation();
	double Facing=PawnActor->GetActorRotation().Yaw;
	int32 SkyId=static_cast<int32>(Sky),CpSky=static_cast<int32>(A.Checkpoint.Sky);
	auto Field=[&](const TCHAR* Key,auto& Value)
	{
		using T=std::remove_reference_t<decltype(Value)>;
		if constexpr (std::is_same_v<T,bool>)
		{
			if (Loaded) Value=Loaded->GetBoolField(Key);
			else Data->SetBoolField(Key,Value);
		}
		else if constexpr (std::is_same_v<T,FString>)
		{
			if (Loaded) Value=Loaded->GetStringField(Key);
			else Data->SetStringField(Key,Value);
		}
		else
		{
			if (Loaded) Value=static_cast<T>(Loaded->GetNumberField(Key));
			else Data->SetNumberField(Key,static_cast<double>(Value));
		}
	};
	auto Exchange=[&]()
	{
		Field(TEXT("GameTime"),GameTime);
		Field(TEXT("Warmth"),Warmth);
		Field(TEXT("Heat"),Heat);
		Field(TEXT("RescueRemaining"),RescueRemaining);
		Field(TEXT("JournalSnapshot"),JournalSnapshot);
		Field(TEXT("WoodCarried"),FireState.WoodCarried);
		Field(TEXT("WoodCollected"),FireState.WoodCollected);
		Field(TEXT("StrikeCount"),FireState.StrikeCount);
		Field(TEXT("bLit"),FireState.bLit);
		Field(TEXT("BurnTime"),FireState.BurnTime);
		Field(TEXT("FeedbackSerial"),FireState.FeedbackSerial);
		Field(TEXT("SparkBurstSerial"),FireState.SparkBurstSerial);
		Field(TEXT("BoxStep"),Box->Step);
		Field(TEXT("BoxbDone"),Box->bDone);
		Field(TEXT("BoxSandProgress"),Box->SandProgress);
		Field(TEXT("BoxDialogIndex"),Box->DialogIndex);
		Field(TEXT("BoxLightPhase"),Box->LightPhase);
		Field(TEXT("BoxLightTime"),Box->LightTime);
		Field(TEXT("BoxSecondDelay"),Box->SecondDelay);
		Field(TEXT("BoxCooldown"),Box->Cooldown);
		Field(TEXT("BoxClock"),Box->Clock);
		Field(TEXT("QueueSnapshot"),A.QueueSnapshot);
		auto& Voice=ThreeBodyVoice::Player(GetWorld());
		if (!Loaded) Data->SetStringField(TEXT("P5Voice"),Voice.Resume.IsEmpty()?Voice.Caption:Voice.Resume);
		else
		{
			Voice.Stop();
			Voice.Resume.Reset();
			Loaded->TryGetStringField(TEXT("P5Voice"),Voice.Resume);
		}
		Field(TEXT("QueuedCount"),A.QueuedCount);
		Field(TEXT("CheckpointSampleTimer"),A.CheckpointSampleTimer);
		Field(TEXT("cpbValid"),A.Checkpoint.bValid);
		Field(TEXT("cpYawDeg"),A.Checkpoint.YawDeg);
		Field(TEXT("cpRegion"),A.Checkpoint.Region);
		Field(TEXT("cpWarmth"),A.Checkpoint.Warmth);
		Field(TEXT("cpHeat"),A.Checkpoint.Heat);
		Field(TEXT("cpbHeadCovered"),A.Checkpoint.bHeadCovered);
		Field(TEXT("cpX"),A.Checkpoint.GroundCm.X);
		Field(TEXT("cpY"),A.Checkpoint.GroundCm.Y);
		Field(TEXT("cpZ"),A.Checkpoint.GroundCm.Z);
		Field(TEXT("playerX"),Feet.X);
		Field(TEXT("playerY"),Feet.Y);
		Field(TEXT("playerZ"),Feet.Z);
		Field(TEXT("kingX"),WenwangGroundCm.X);
		Field(TEXT("kingY"),WenwangGroundCm.Y);
		Field(TEXT("kingZ"),WenwangGroundCm.Z);
		Field(TEXT("boX"),FollowerGroundCm.X);
		Field(TEXT("boY"),FollowerGroundCm.Y);
		Field(TEXT("boZ"),FollowerGroundCm.Z);
		Field(TEXT("yaw"),Facing);
		Field(TEXT("sky"),SkyId);
		Field(TEXT("cpSky"),CpSky);
		auto Flags=[&](TArray<bool>& Items,const TCHAR* Prefix)
		{
			for(int32 Index=0;Index<Items.Num();++Index)
			{
				bool Taken=Items[Index];
				Field(*FString::Printf(TEXT("%s%d"),Prefix,Index),Taken);
				if (Loaded) Items[Index]=Taken;
			}
		};
		Flags(WoodTaken,TEXT("wood"));
		Flags(ScrollTaken,TEXT("scroll"));
	};
	Exchange();
	TSharedPtr<FJsonObject> FullState;
	if (!ExportRunStateSave(Data, FullState) || !FullState.IsValid()) return SystemMessage(TEXT("archiveUnavailable"));
	Input->SetObjectField(TEXT("state"),FullState);
	Input->SetNumberField(TEXT("slot"),Slot);
	Input->SetStringField(TEXT("mode"),Operation);
	Input->SetStringField(TEXT("world"),ThreeBodyWorldData::ExportContentSha256);
	Input->SetStringField(TEXT("saved"),FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()));
	Input->SetBoolField(TEXT("busy"),Box->bAnimating || A.TraverseKind!=0 || PawnActor->IsFlying()
		|| !PawnActor->GetCharacterMovement()->IsMovingOnGround() || bObserving);
	FString Reply;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("archive"),Input,Reply)) return SystemMessage(TEXT("archiveUnavailable"));
	UE_LOG(LogThreeBody,Display,TEXT("[RunSlot] %s %s"),Operation,Reply.StartsWith(TEXT("{")) ? TEXT("restore") : *Reply);
	if (Reply==TEXT("fresh")) return {};
	if (Reply==TEXT("saved")) return SystemMessage(TEXT("archiveSaved"));
	if (Reply==TEXT("queued")) return SystemMessage(TEXT("archiveQueued"));
	if (Reply==TEXT("busy")) return SystemMessage(TEXT("archiveBusy"));
	if (Reply==TEXT("missing")) return SystemMessage(TEXT("archiveMissing"));
	if (!Reply.StartsWith(TEXT("{")) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Reply),Loaded)
		|| !Loaded.IsValid()) return SystemMessage(TEXT("archiveIncompatible"));
	TArray<TSharedPtr<FJsonValue>> Rows;
	const FString History=Loaded->GetStringField(TEXT("JournalSnapshot"));
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(History),Rows)) return SystemMessage(TEXT("archiveBadJournal"));
	auto Reset=MakeShared<FJsonObject>();
	Reset->SetStringField(TEXT("session"),ManagedSession);
	FString Ignore;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("closeSession"),Reset,Ignore)) return SystemMessage(TEXT("archiveRestoreFailed"));
	if (!ImportRunState(Loaded)) return SystemMessage(TEXT("archiveRestoreFailed"));
	Exchange();
	Sky=static_cast<EThreeBodySky>(SkyId);
	A.Checkpoint.Sky=static_cast<EThreeBodySky>(CpSky);
	Journal.Reset();
	for (const auto& Row : Rows) Journal.Add(Row->AsString());
	PawnActor->TeleportToGroundCm(Feet,static_cast<float>(Facing),-10.f);
	PawnActor->SetHeadCovered(bHeadCovered);
	PawnActor->SetCarryingScroll(bCarryingScroll || (A.bScrollWithPlayer && !A.bScrollStored));
	Director->ApplySky(Sky);
	Director->SetTransportRouteVisible(bTransportUnlocked);
	Director->SetFireLit(0,FireState.bLit);
	for (int32 I=0;I<WoodTaken.Num();++I) Director->SetPickupVisible(false,I,!WoodTaken[I]);
	for (int32 I=0;I<ScrollTaken.Num();++I) Director->SetPickupVisible(true,I,!ScrollTaken[I]);
	Director->PlaceFigure(EThreeBodyFigure::Wenwang,WenwangGroundCm,static_cast<float>(Facing));
	Director->PlaceFigure(EThreeBodyFigure::Follower,FollowerGroundCm,static_cast<float>(Facing));
	Box->Step=FMath::Max(2,Box->Step);
	Box->PlacementKey=INDEX_NONE;
	Box->AnimKind=0;
	Box->PressLock=0;
	Box->bAnimating=false;
	// Door pose also writes the buckle. Restore the latch last for closed saves.
	for(int32 I : {4,5,3}) ThreeBodyBoxObs::ApplyAnimFrame(*Box,I,I<=Box->Step?1.f:0.f,Box->Clock);
	if (Box->MarkMesh.IsValid()) Box->MarkMesh->SetVisibility(Box->Step>=6);
	Box->bNeedsTick=true;
	ThreeBodyBoxObs::SyncPlacement(GetWorld(),Director,bCompanionsFollowing);
	if (Restored) *Restored=true;
	if (FCString::Strcmp(Operation,TEXT("load"))==0) return SystemMessage(TEXT("archiveRestored"));
	Input->SetStringField(TEXT("mode"),TEXT("ack"));
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("archive"),Input,Ignore) || Ignore!=TEXT("ok"))
		return SystemMessage(TEXT("archiveAckFailed"));
	return SystemMessage(TEXT("archiveRestored"));
}

void AThreeBodyGameMode::StartPlay()
{
	TBLoc::BeginSession();
	// 跨 PIE 复位同伴前景避让缓存（只含指针身份与偏移；避免旧 World 地址被复用后沿用偏移）。
	GCompanionAvoidCache = FCompanionAvoidCache();
	GCompanionSteering = FCompanionSteering();
	bSmokeTestActive = FParse::Param(FCommandLine::Get(), TEXT("ThreeBodySmokeTest"));
	bFireSelfTestActive = !bSmokeTestActive && FParse::Param(FCommandLine::Get(), TEXT("ThreeBodyFireSelfTest"));
	if (bSmokeTestActive)
	{
		// 冒烟探针需要真实推进；即使测试机失焦/外部暂停也保持 GameMode Tick。
		PrimaryActorTick.bTickEvenWhenPaused = true;
		BeginSmokeTest();
	}
	Super::StartPlay();

	using namespace ThreeBodyWorldData;
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	Director = GetWorld()->SpawnActor<AThreeBodyWorldDirector>(AThreeBodyWorldDirector::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (!Director)
	{
		UE_LOG(LogThreeBody, Error, TEXT("无法生成朝歌世界搭建器。"));
		return;
	}
	Director->BuildWorld();

	// A–B 枯树火场：初始化打火状态机（UnrealSharp 可用时由 C# 规则执行并回写状态），生成低开销一次性火星表现 Actor。
	FireBridge.BindSession(ManagedSession);
	FireBridge.ResetAll(FireState);
	FireWarmth = FFireWarmthBreakdown();
	{
		FActorSpawnParameters FXParams;
		FXParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		FireFX = GetWorld()->SpawnActor<AThreeBodyFireFXActor>(AThreeBodyFireFXActor::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, FXParams);
		if (FireFX) FireFX->Init();
	}

	WoodTaken.Init(false, NumWoodPickups);
	ScrollTaken.Init(false, NumScrollPickups);
	auto Opening = MakeShared<FJsonObject>();
	Opening->SetStringField(TEXT("event"),TEXT("begin"));
	float Initial[7];
	if (!ThreeBodyRuleQuery::Read(TEXT("chapter"),Opening,Initial) || Initial[6]<0 || Initial[6]>=static_cast<int32>(EThreeBodySky::Count))
	{
		UE_LOG(LogThreeBody, Error, TEXT("Managed opening state unavailable"));
		return;
	}
	const int32 InitialRation = static_cast<int32>(Initial[0]);
	const float InitialThaw = Initial[3];
	const int32 InitialProphecy = static_cast<int32>(Initial[4]);
	const float InitialCooldown = Initial[5];
	ApplyVitals(TEXT("start"),Initial[1],Initial[2]);
	Sky = static_cast<EThreeBodySky>(static_cast<int32>(Initial[6]));

	AThreeBodyPlayerController* PC = GetPC();
	if (PC && !Cast<AThreeBodyCharacter>(PC->GetPawn()))
	{
		const FVector Ground = Director->SpawnGroundCm(0);
		const FVector Loc = Ground + FVector(0.0f, 0.0f, 92.0f);
		AThreeBodyCharacter* Spawned = GetWorld()->SpawnActor<AThreeBodyCharacter>(AThreeBodyCharacter::StaticClass(), Loc, FRotator(0.0f, GetSpawnYawDeg(0), 0.0f), Params);
		if (Spawned) PC->Possess(Spawned);
	}

	WenwangGroundCm = Director->FigureGroundCm(EThreeBodyFigure::Wenwang);
	FollowerGroundCm = Director->FigureGroundCm(EThreeBodyFigure::Follower);

	ThreeBodyBoxObs::EnsureWorld(GetWorld(), WenwangGroundCm, Director->SpawnGroundCm(0));

	if (ThreeBodyBoxObs::FState* BoxState = ThreeBodyBoxObs::FindState(GetWorld()))
	{
		BoxState->Adv = ThreeBodyAdventureNext::FRunState();
		BoxState->Adv.Checkpoint.Session=ManagedSession;
		if (!ThreeBodyAdventureNext::LoadConfig(BoxState->Adv.Config))
		{
			UE_LOG(LogThreeBody, Error, TEXT("Managed adventure config unavailable"));
		}
		ThreeBodyAdventureNext::SaveCheckpoint(
			BoxState->Adv.Checkpoint, Director->SpawnGroundCm(0), GetSpawnYawDeg(0), 0, Sky, Warmth, Heat, false);
		InitRunState(InitialRation, InitialThaw, InitialProphecy, InitialCooldown);
	}

	Director->ApplySky(Sky);
	Director->SetTransportRouteVisible(false);
	TeleportHeroToGround(Director->SpawnGroundCm(0), GetSpawnYawDeg(0));
	if (PC) PC->CloseMap();

	ApplyChapterEvent(TEXT("cue.intro"));

#if !UE_BUILD_SHIPPING
	auto RegisterSlot=[](const TCHAR* Op)
	{
		return FConsoleCommandWithWorldArgsAndOutputDeviceDelegate::CreateLambda(
			[Op](const TArray<FString>&,UWorld* World,FOutputDevice& Out)
			{
				if (auto* Mode=World ? World->GetAuthGameMode<AThreeBodyGameMode>() : nullptr)
					Out.Log(Mode->RunSlot(Op));
			});
	};
	static FAutoConsoleCommandWithWorldArgsAndOutputDevice SaveRun(TEXT("tb.SaveRun"),TEXT("Save current run"),RegisterSlot(TEXT("save")));
	static FAutoConsoleCommandWithWorldArgsAndOutputDevice ResumeRun(TEXT("tb.ResumeRun"),TEXT("Restore on next play"),RegisterSlot(TEXT("resume")));
	if (!bSmokeTestActive && !bFireSelfTestActive)
	{
		const FString Message=RunSlot(TEXT("start"));
		if (!Message.IsEmpty()) SetToast(Message,3.5f);
	}
#endif
	UE_LOG(LogThreeBody, Log, TEXT("朝歌之路已启动：内容哈希 %s"), ExportContentSha256);
}

void AThreeBodyGameMode::SetToast(const FString& Text, float Seconds)
{
	ThreeBodyVoice::Player(GetWorld()).Play(GetWorld(),Text);
	ToastText = Text;
	ToastRemaining = Seconds;
}

FString AThreeBodyGameMode::GetToastText() const
{
	const auto& Voice=ThreeBodyVoice::Player(GetWorld());
	return Voice.Remaining>0 ? Voice.Caption : ToastText;
}

float AThreeBodyGameMode::GetToastRemaining() const
{
	const auto& Voice=ThreeBodyVoice::Player(GetWorld());
	return Voice.Remaining>0 ? Voice.Remaining : ToastRemaining;
}

bool AThreeBodyGameMode::HasVoice() const
{
	return ThreeBodyVoice::Player(GetWorld()).Remaining>0;
}

void AThreeBodyGameMode::SkipVoice()
{
	auto& Voice=ThreeBodyVoice::Player(GetWorld());
	if (Voice.Remaining<=0) return;
	if (ToastText==Voice.Caption) ToastRemaining=0;
	Voice.Stop();
	PatchRunState([](TSharedRef<FJsonObject>& F){ F->SetNumberField(TEXT("LineTimer"),0); });
}

void AThreeBodyGameMode::AddJournal(const FString& Line)
{
	auto Input=MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("mode"),TEXT("append"));
	Input->SetStringField(TEXT("session"),ManagedSession);
	Input->SetStringField(TEXT("snapshot"),JournalSnapshot);
	Input->SetStringField(TEXT("line"),Line);
	FString Reply;
	TArray<TSharedPtr<FJsonValue>> Rows;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("narrative"),Input,Reply)
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Reply),Rows)) return;
	JournalSnapshot=MoveTemp(Reply);
	Journal.Reset();
	for (const auto& Row : Rows) Journal.Add(Row->AsString());
	UE_LOG(LogThreeBody, Log, TEXT("[日志] %s"), *Line);
}

FString AThreeBodyGameMode::GetJournalLine(int32 BackIndex) const
{
	const int32 Idx = Journal.Num() - 1 - BackIndex;
	return Journal.IsValidIndex(Idx) ? Journal[Idx] : FString();
}

FString AThreeBodyGameMode::GetSkyLabel() const
{
	for (const FName& Tag:Tags)
		if (Tag.ToString().StartsWith(TEXT("TBPreview."))) return Tag.ToString().Mid(12);
	return FString(TBLoc::World(TEXT("sky"),ThreeBodyWorldData::Skies[FMath::Clamp(static_cast<int32>(Sky), 0, ThreeBodyWorldData::NumSkies - 1)].Key,TEXT("name")));
}

void AThreeBodyGameMode::SetSky(EThreeBodySky NewSky, bool bShowToast)
{
	const int32 Idx = FMath::Clamp(static_cast<int32>(NewSky), 0, static_cast<int32>(EThreeBodySky::Count) - 1);
	Tags.RemoveAll([](FName T){return T.ToString().StartsWith(TEXT("TBPreview."));});
	for (FName& Tag:Tags)
		if (Tag.ToString().StartsWith(TEXT("TBPending."))) Tag=FName(*Tag.ToString().Replace(TEXT("TBPending."),TEXT("TBPreview.")));
	Sky = static_cast<EThreeBodySky>(Idx);
	if (Director) Director->ApplySky(Sky);
	if (bShowToast)
	{
		SetToast(SkyToastText(GetSkyLabel()), 2.8f);
	}
}

void AThreeBodyGameMode::CycleSky()
{
	const int32 Current = static_cast<int32>(Sky);
	const int32 Count = static_cast<int32>(EThreeBodySky::Count);
	const int32 Next = FThreeBodyFireRulesBridge::StepRule(TEXT("sky"), Current, Count - 1, INDEX_NONE);
	if (Next == INDEX_NONE) return;
	SetSky(static_cast<EThreeBodySky>(Next), true);
}

void AThreeBodyGameMode::ToggleHud()
{
	bHudHidden = !bHudHidden;
}

float AThreeBodyGameMode::GetPendulumPhase01() const { return ThreeBodyRuleQuery::ReadSwingClock(GameTime, 0); }
float AThreeBodyGameMode::GetPendulumDanger01() const { return ThreeBodyRuleQuery::ReadSwingClock(GameTime, 1); }
float AThreeBodyGameMode::GetPendulumTimeToCenter() const { return ThreeBodyRuleQuery::ReadSwingClock(GameTime, 2); }

int32 AThreeBodyGameMode::GetLocalShadeTarget(FVector& OutCm) const
{
	const auto* Adv = GetAdv(GetWorld());
	if (!Adv) return 0;
	auto Input = MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("mode"),TEXT("target"));
	Input->SetNumberField(TEXT("region"),CurrentRegion);
	Input->SetNumberField(TEXT("phase"),Adv->CPhase);
	float Target[1];
	if (!ThreeBodyRuleQuery::Read(TEXT("routestate"),Input,Target)) return 0;
	const FVector* Points[] = { nullptr, &Adv->Config.CShadeOldCm, &Adv->Config.CShadeOldCm, &Adv->Config.CShadeNewCm, &Adv->Config.CHandoffCm };
	const int32 Index = static_cast<int32>(Target[0]);
	if (Index<=0 || Index>=UE_ARRAY_COUNT(Points)) return 0;
	OutCm = *Points[Index];
	return Index;
}

FString AThreeBodyGameMode::GetObjectiveText() const
{
	using namespace ThreeBodyWorldData;
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	const bool bBoxDone = ThreeBodyBoxObs::IsDone(GetWorld());

	FVector LocalTarget;
	const FString Box = bBoxDone ? FString() : ThreeBodyBoxObs::GetObjectiveText(GetWorld());
	const int32 Values[] = {
		static_cast<int32>(GetLocalShadeTarget(LocalTarget) != 0), // LocalShade
		static_cast<int32>(Adv != nullptr), // HasAdventure
		static_cast<int32>(bBoxDone), // bBoxDone
		static_cast<int32>(bCompanionsFollowing), // bCompanionsFollowing
		static_cast<int32>(IsFireLit()), // Lit
		static_cast<int32>(bShadeChallengePassed), // bShadeChallengePassed
		static_cast<int32>(bHeadCovered), // bHeadCovered
		static_cast<int32>(FireState.WoodCarried), // Wood
		static_cast<int32>(FireState.StrikeCount), // Strike
		static_cast<int32>(FFirePlayState::RequiredWood), // RequiredWood
		static_cast<int32>(FireState.IsStriking()), // Striking
		static_cast<int32>(ObserveCount), // ObserveCount
		static_cast<int32>(ObserveTarget), // ObserveTarget
		static_cast<int32>(VisitedMask), // VisitedMask
		static_cast<int32>(bProphecyComplete), // bProphecyComplete
		static_cast<int32>(ProphecyStage), // ProphecyStage
		static_cast<int32>(bFollowerRevived), // bFollowerRevived
		static_cast<int32>(DeliveredScrolls), // DeliveredScrolls
		static_cast<int32>(Adv && ThreeBodyAdventureNext::IsRiftRouteDone(*Adv)), // RiftDone
		static_cast<int32>(Adv && Adv->GateTransitTimer > 0.f), // InTransit
		static_cast<int32>(Director && Director->Tags.Contains(TEXT("ChaogeHall"))), // InHall
		static_cast<int32>(Adv && Adv->bGateInsideIntroSeen), // GateIntro
		static_cast<int32>(Adv ? Adv->Config.ReviveScrollsRequired : 0), // Required
		static_cast<int32>(bEndingSeen), // bEndingSeen
		static_cast<int32>(Adv ? FMath::RoundToInt(Adv->Config.LakeSoakSeconds * 10.f) : 0), // SoakTenths
		static_cast<int32>(Adv ? FMath::RoundToInt(FMath::Clamp(Adv->LakeSoakTimer / FMath::Max(.1f, Adv->Config.LakeSoakSeconds), 0.f, 1.f) * 100.f) : 0), // Progress
		static_cast<int32>(Adv ? Adv->CPhase : 0), // CPhase
		static_cast<int32>(Adv ? Adv->RiftRoute : 0), // RiftRoute
		static_cast<int32>(Adv ? Adv->bLowerIceCleared : 0), // bLowerIceCleared
		static_cast<int32>(Adv ? Adv->bUpperStepDone : 0), // bUpperStepDone
		static_cast<int32>(Adv ? Adv->bUpperClimbDone : 0), // bUpperClimbDone
		static_cast<int32>(Adv ? Adv->LakeStage : 0), // LakeStage
		static_cast<int32>(Adv ? Adv->bFollowerOnShelf : 0), // bFollowerOnShelf
		static_cast<int32>(Adv ? Adv->bBoxOnShelf : 0), // bBoxOnShelf
		static_cast<int32>(Adv ? Adv->bStarDialogDone : 0), // bStarDialogDone
		static_cast<int32>(Adv ? Adv->bPendulumPassed : 0), // bPendulumPassed
		static_cast<int32>(Adv ? Adv->bPatrolLowDone : 0), // bPatrolLowDone
		static_cast<int32>(Adv ? Adv->bPatrolClimbDone : 0), // bPatrolClimbDone
		static_cast<int32>(Adv ? Adv->PendulumCrossCount : 0), // PendulumCrossCount
		static_cast<int32>(Adv ? Adv->bPendulumObserved : 0), // bPendulumObserved
		static_cast<int32>(Adv ? Adv->GateStage : 0), // GateStage
		static_cast<int32>(Adv ? Adv->HReviveStage : 0), // HReviveStage
		static_cast<int32>(Adv ? Adv->bCelebrationDone : 0), // bCelebrationDone
	};
	static TArray<int32> Previous;
	static FString LastBox, LastResult;
	static double NextCheck = 0.;
	const double Now = FPlatformTime::Seconds();
	if (Now >= NextCheck || LastBox != Box || Previous.Num() != UE_ARRAY_COUNT(Values) ||
		FMemory::Memcmp(Values, Previous.GetData(), sizeof(Values)) != 0)
	{
		Previous.Reset();
		Previous.Append(Values, UE_ARRAY_COUNT(Values));
		LastBox = Box;
		LastResult.Reset();
		NextCheck = Now + 1.;
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("box"), Box);
		TArray<TSharedPtr<FJsonValue>> Array;
		for (int32 V : Values) Array.Add(MakeShared<FJsonValueNumber>(V));
		Request->SetArrayField(TEXT("values"), Array);
		FThreeBodyFireRulesBridge::QueryGameplay(TEXT("objective"), Request, LastResult);
	}
	if (!LastResult.IsEmpty()) return LastResult;
	return ObjectiveFallbackText();
}

// ============================================================================
// 主循环
// ============================================================================

namespace
{
	enum class EChallengeEvent { Paused, Block, Wait, Advance };

	EChallengeEvent UpdateChallenge(const TCHAR* Kind, float& Elapsed, float Delta, float Duration,
		bool Active, float Heat = 0.f, float Resume = 0.f)
	{
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("kind"), Kind);
		Request->SetNumberField(TEXT("elapsed"), Elapsed);
		Request->SetNumberField(TEXT("delta"), Delta);
		Request->SetNumberField(TEXT("duration"), Duration);
		Request->SetBoolField(TEXT("active"), Active);
		Request->SetNumberField(TEXT("heat"), Heat);
		Request->SetNumberField(TEXT("resume"), Resume);
		FString Answer, EventName, Value;
		float Next = 0.f;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("timed"), Request, Answer)
			|| !Answer.Split(TEXT("|"), &EventName, &Value)
			|| !LexTryParseString(Next, *Value) || !FMath::IsFinite(Next) || Next < 0)
			return EChallengeEvent::Paused;
		if (EventName == TEXT("block")) return EChallengeEvent::Block;
		if (EventName != TEXT("advance") && EventName != TEXT("wait")) return EChallengeEvent::Paused;
		Elapsed = Next;
		return EventName == TEXT("advance") ? EChallengeEvent::Advance : EChallengeEvent::Wait;
	}
}

bool AThreeBodyGameMode::ApplyChapterEvent(const TCHAR* EventKey)
{
	auto* Adv=GetAdv(GetWorld());
	auto Input=MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("session"),ManagedSession);
	if (FCString::Strncmp(EventKey,TEXT("cue."),4)==0)
	{
		Input->SetStringField(TEXT("mode"),TEXT("cue"));
		Input->SetStringField(TEXT("event"),EventKey+4);
		FString Reply;
		TSharedPtr<FJsonObject> Root, State;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"),Input,Reply)
			|| !ThreeBodyAdventureNext::ParseRunStateReply(Reply,Root,State)) return false;
		ApplyRunStateSnapshot(State);
		FString JournalOut, ExtraOut, ToastOut, GroupOut;
		Root->TryGetStringField(TEXT("journal"),JournalOut);
		Root->TryGetStringField(TEXT("extra"),ExtraOut);
		Root->TryGetStringField(TEXT("toast"),ToastOut);
		Root->TryGetStringField(TEXT("group"),GroupOut);
		double SecondsValue=0;
		Root->TryGetNumberField(TEXT("seconds"),SecondsValue);
		const float Seconds=static_cast<float>(SecondsValue);
		if (!JournalOut.IsEmpty()) AddJournal(JournalOut);
		if (!ExtraOut.IsEmpty()) AddJournal(ExtraOut);
		if (!ToastOut.IsEmpty()) SetToast(ToastOut,Seconds);
		if (Adv && !GroupOut.IsEmpty()) ThreeBodyAdventureNext::EnqueueGroup(*Adv,GroupOut);
		return true;
	}
	Input->SetStringField(TEXT("mode"),TEXT("chapter"));
	Input->SetStringField(TEXT("event"),EventKey);
	Input->SetNumberField(TEXT("target"),ThreeBodyWorldData::ObserveTarget);
	FString Reply;
	TSharedPtr<FJsonObject> Root, State;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"),Input,Reply)
		|| !ThreeBodyAdventureNext::ParseRunStateReply(Reply,Root,State)) return false;
	ApplyRunStateSnapshot(State);
	double SkyValue=-1;
	Root->TryGetNumberField(TEXT("sky"),SkyValue);
	if (SkyValue>=0)
	{
		const int32 SkyIndex=static_cast<int32>(FMath::RoundToInt(SkyValue));
		if (SkyIndex>=0 && SkyIndex<static_cast<int32>(EThreeBodySky::Count) && SkyIndex!=static_cast<int32>(Sky))
			SetSky(static_cast<EThreeBodySky>(SkyIndex),false);
	}
	return true;
}

#include "ThreeBodyIceGully.inl"
#include "ThreeBodyLakeIce.inl"

void AThreeBodyGameMode::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bSmokeTestActive)
	{
		TickSmokeTest(DeltaSeconds);
	}
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero || !Director) return;


	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	ThreeBodyLakeIce::Tick(Hero,Director,DeltaSeconds,int(Sky));
	if(Adv && ThreeBodyIce::Tick(Hero,Director,*Adv,DeltaSeconds,Sky==EThreeBodySky::Heat))return;
	bool bClimateLocked=false;
#if !UE_BUILD_SHIPPING
	bClimateLocked=ActorHasTag(TEXT("TB.GM.ClimateLock"));
#endif
	auto ControlInput = MakeShared<FJsonObject>();
	ControlInput->SetBoolField(TEXT("flying"), Hero->IsFlying());
	ControlInput->SetBoolField(TEXT("observing"), bObserving);
	ControlInput->SetBoolField(TEXT("traversing"), Adv && Adv->TraverseKind != 0);
	ControlInput->SetBoolField(TEXT("locked"), bClimateLocked);
	ControlInput->SetNumberField(TEXT("dt"), DeltaSeconds);
	ControlInput->SetNumberField(TEXT("toast"), ToastRemaining);
	ControlInput->SetNumberField(TEXT("clock"), GameTime);
	ControlInput->SetBoolField(TEXT("adventure"),Adv!=nullptr);
	ControlInput->SetStringField(TEXT("session"),ManagedSession);
	FString Plan;
	TArray<FString> Commands;
	float Clock,ToastTime,ClimateDt;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("frameSchedule"),ControlInput,Plan)
		|| Plan.ParseIntoArray(Commands,TEXT("|"),false)<3 || !LexTryParseString(Clock,*Commands[0])
		|| !LexTryParseString(ToastTime,*Commands[1]) || !LexTryParseString(ClimateDt,*Commands[2])) return;
	GameTime=Clock;
	ToastRemaining=ToastTime;
	FThreeBodyClimateRates Climate{};
	auto ResetManagedTransient = [&](bool bObserve, bool bTraverse)
	{
		auto ResetInput = MakeShared<FJsonObject>();
		ResetInput->SetStringField(TEXT("session"), ManagedSession);
		ResetInput->SetStringField(TEXT("mode"), TEXT("frameReset"));
		ResetInput->SetBoolField(TEXT("observe"), bObserve);
		ResetInput->SetBoolField(TEXT("traverse"), bTraverse);
		FString Reply;
		TSharedPtr<FJsonObject> Root, State;
		if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"), ResetInput, Reply)
			&& ThreeBodyAdventureNext::ParseRunStateReply(Reply, Root, State))
			ApplyRunStateSnapshot(State);
	};
	for (int32 Index=3;Index<Commands.Num();++Index)
	{
		const FString& Op=Commands[Index];
		if (Op==TEXT("visual")) Director->UpdateVisuals(GameTime,DeltaSeconds,Sky,Hero->GetActorLocation(),Thaw);
		else if (Op==TEXT("region")) UpdateRegion(Hero);
		else if (Op==TEXT("fire")) { TickFireSelfTest(); UpdateFirePresentation(DeltaSeconds); }
		else if (Op==TEXT("box"))
		{
			ThreeBodyBoxObs::FTickEvents BoxEvents;
			ThreeBodyBoxObs::TickWorld(GetWorld(),DeltaSeconds,BoxEvents);
			if (!BoxEvents.Journal.IsEmpty()) AddJournal(BoxEvents.Journal);
			if (!BoxEvents.Toast.IsEmpty()) SetToast(BoxEvents.Toast,BoxEvents.ToastSeconds);
		}
		else if (Op==TEXT("cancelObserve"))
		{
			ResetManagedTransient(true, false);
		}
		else if (Op==TEXT("cancelTraverse") && Adv)
		{
			Adv->TraversePoints.Reset();
			ResetManagedTransient(false, true);
			if (auto* Move=Hero->GetCharacterMovement()) Move->SetMovementMode(MOVE_Falling);
		}
		else if (Op==TEXT("observe")) UpdateObserving(DeltaSeconds,Hero);
		else if (Op==TEXT("shade")) UpdateShadeAndHeat(ClimateDt,Hero,Climate);
		else if (Op==TEXT("warmth")) UpdateWarmth(ClimateDt,Hero);
		else if (Op==TEXT("pendulum")) UpdatePendulumCollision(DeltaSeconds,Hero);
		else if (Op==TEXT("companions")) UpdateCompanions(DeltaSeconds,Hero);
		else if (Op==TEXT("adventure")) RunAdventure(DeltaSeconds,Hero,Climate);
	}
	ThreeBodyBoxObs::SyncPlacement(GetWorld(),Director,bCompanionsFollowing);
}

void AThreeBodyGameMode::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	ThreeBodyVoice::Player(GetWorld()).Stop();
	auto Input=MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("session"),ManagedSession);
	FString Reply;
	FThreeBodyFireRulesBridge::QueryGameplay(TEXT("closeSession"),Input,Reply);
	// Release this world's observation state before a later Live Coding patch can change its layout.
	if (UWorld* World=GetWorld()) ThreeBodyBoxObs::GStates.Remove(FObjectKey(World));
	Super::EndPlay(EndPlayReason);
}

int AThreeBodyGameMode::RunAdventureFlow(AThreeBodyCharacter* Hero, const TSharedRef<FJsonObject>& FlowInput)
{
	auto* Adv = GetAdv(GetWorld());
	if (!Hero) return 0;
	const FVector HeroFeet = Hero->GetFeetLocation();
	const float HeroYaw = static_cast<float>(Hero->GetActorRotation().Yaw);
	FString FlowReply;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("flow"), FlowInput, FlowReply)) return 0;
	if (FlowReply.IsEmpty()) return 1;
	TArray<FString> Lines;
	FlowReply.ParseIntoArray(Lines, TEXT("\n"), true);
	for (const FString& Line : Lines)
	{
		TArray<FString> P;
		Line.ParseIntoArray(P, TEXT("|"), false);
		if (P.IsEmpty()) continue;
		const FString& Op = P[0];
		if (Op == TEXT("fields") && P.Num() == 2)
		{
			TSharedPtr<FJsonObject> Fields;
			if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(P[1]), Fields)
				|| !Fields.IsValid() || !ApplyRunStateFields(Fields.ToSharedRef())) return 0;
			continue;
		}
		if (Op == TEXT("setb") && P.Num() == 3)
		{
			const bool bValue = P[2] == TEXT("1");
			if (!PatchRunState([&](TSharedRef<FJsonObject>& F) { F->SetBoolField(*P[1], bValue); })) return 0;
			continue;
		}
		if (Op == TEXT("setn") && P.Num() == 3)
		{
			double Value = 0;
			if (!LexTryParseString(Value, *P[2]) || !FMath::IsFinite(Value)) return 0;
			if (!PatchRunState([&](TSharedRef<FJsonObject>& F) { F->SetNumberField(*P[1], Value); })) return 0;
			continue;
		}
		if (Op == TEXT("sets") && P.Num() == 3)
		{
			if (!PatchRunState([&](TSharedRef<FJsonObject>& F) { F->SetStringField(*P[1], P[2]); })) return 0;
			continue;
		}
		if (Op == TEXT("ev") && P.Num() == 2)
		{
			if (!ApplyChapterEvent(*P[1])) return 0;
			continue;
		}
		if (Op == TEXT("vitals") && P.Num() >= 2 && P.Num() <= 4)
		{
			float A = 0.f, B = 0.f;
			if (P.Num() >= 3 && (!LexTryParseString(A, *P[2]) || !FMath::IsFinite(A))) return 0;
			if (P.Num() >= 4 && (!LexTryParseString(B, *P[3]) || !FMath::IsFinite(B))) return 0;
			if (ApplyVitals(*P[1], A, B).IsEmpty()) return 0;
			continue;
		}
		if (Op == TEXT("impulse") && P.Num() == 2)
		{
			float Force;
			double X,Y;
			if (!LexTryParseString(Force,*P[1]) || !FMath::IsFinite(Force) || Force<0 || Force>5000
				|| !FlowInput->TryGetNumberField(TEXT("pushX"), X) || !FlowInput->TryGetNumberField(TEXT("pushY"), Y)
				|| !FMath::IsFinite(X) || !FMath::IsFinite(Y)) return 0;
			Hero->ApplyKnockback(FVector(X,Y,0.0), Force);
			continue;
		}
		if (Op == TEXT("tp") && P.Num() == 2 && P[1] == TEXT("nearest"))
		{
			const int32 Region = FindNearestRegion(Hero->GetActorLocation());
			TeleportHeroToGround(Director->SpawnGroundCm(Region), GetSpawnYawDeg(Region));
			continue;
		}
		if (!Adv) return 0;
		const ThreeBodyAdventureNext::FRunConfig& Cfg = Adv->Config;
		auto SaveCp = [&](const FVector& Feet, float Yaw)
		{
			ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Feet, Yaw, CurrentRegion, Sky, Warmth, Heat, bHeadCovered);
		};
		if (Op == TEXT("resetCrossing"))
		{
			ThreeBodyAdventureNext::ResetPendulumCrossingAfterHit(*Adv);
		}
		else if (Op == TEXT("saveHere") && P.Num() == 2)
		{
			int32 Region;
			if (!LexTryParseString(Region,*P[1]) || Region<0 || Region>=ThreeBodyWorldData::NumRegions) return 0;
			ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, HeroFeet, HeroYaw, Region, Sky, Warmth, Heat, bHeadCovered);
		}
		else if (Op == TEXT("preShadeSpawn") && P.Num() == 2)
		{
			int32 Region;
			if (!LexTryParseString(Region,*P[1]) || Region<0 || Region>=ThreeBodyWorldData::NumRegions) return 0;
			TeleportHeroToGround(Cfg.CPreShadeCm, GetSpawnYawDeg(Region));
		}
		else if (Op == TEXT("shelfSpawn") && P.Num() == 2)
		{
			float Yaw;
			if (!LexTryParseString(Yaw,*P[1]) || !FMath::IsFinite(Yaw)) return 0;
			TeleportHeroToGround(Cfg.LakeShelfCm, Yaw);
		}
		else if (Op == TEXT("journal") && P.Num() >= 2)
		{
			AddJournal(P[1]);
		}
		else if (Op == TEXT("toast") && P.Num() == 3)
		{
			float Seconds = 0.f;
			if (!LexTryParseString(Seconds, *P[1]) || !FMath::IsFinite(Seconds)) return 0;
			SetToast(P[2], Seconds);
		}
		else if (Op == TEXT("cp") && P.Num() == 2)
		{
			const FString& Anchor = P[1];
			if (Anchor == TEXT("hero")) SaveCp(HeroFeet, HeroYaw);
			else if (Anchor == TEXT("upper1")) SaveCp(Cfg.UpperAnchor1ToCm, -29.0f);
			else if (Anchor == TEXT("upper2")) SaveCp(Cfg.UpperAnchor2ToCm, 31.0f);
			else if (Anchor == TEXT("lowerDry")) SaveCp(Cfg.LowerDryCheckpointCm, HeroYaw);
			else if (Anchor == TEXT("lowerExit")) SaveCp(Cfg.LowerExitCm, HeroYaw);
			else if (Anchor == TEXT("patrolLow")) SaveCp(Cfg.PatrolLowCm, HeroYaw);
			else if (Anchor == TEXT("alcove1")) SaveCp(Cfg.FAlcove1Cm, HeroYaw);
			else if (Anchor == TEXT("alcove2")) SaveCp(Cfg.FAlcove2Cm, HeroYaw);
			else if (Anchor == TEXT("lakeShelf")) ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Cfg.LakeShelfCm, 180.0f, 3, Sky, Warmth, Heat, bHeadCovered);
			else if (Anchor == TEXT("preShade")) ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Cfg.CPreShadeCm, GetSpawnYawDeg(2), 2, EThreeBodySky::Dusk, Warmth, 0.0f, false);
			else return 0;
		}
		else if (Op == TEXT("grp") && P.Num() >= 2)
		{
			const bool bReplace = P.Num() < 3 || P[2] != TEXT("0");
			int32 Start = 0;
			if (P.Num() >= 4 && !LexTryParseString(Start, *P[3])) return 0;
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, P[1], bReplace, Start);
		}
		else if(Op==TEXT("iceRescue"))
        {
            ThreeBodyIce::Break(Hero,static_cast<int32>(FlowInput->GetNumberField(TEXT("zone"))));
            continue;
        }
        else if (Op == TEXT("tp") && P.Num() == 2)
		{
			const FString& Target = P[1];
			if (Target == TEXT("checkpoint"))
			{
				TeleportHeroToGround(Adv->Checkpoint.GroundCm, Adv->Checkpoint.YawDeg);
				SetSky(Adv->Checkpoint.Sky, false);
			}
			else if (Target == TEXT("checkpointPose")) TeleportHeroToGround(Adv->Checkpoint.GroundCm, Adv->Checkpoint.YawDeg);
			else if (Target == TEXT("first")) TeleportHeroToGround(Cfg.FAlcove1Cm, HeroYaw);
			else if (Target == TEXT("second")) TeleportHeroToGround(Cfg.FAlcove2Cm, HeroYaw);
			else if (Target == TEXT("spawn2")) TeleportHeroToGround(Director->SpawnGroundCm(2), GetSpawnYawDeg(2));
			else if (Target == TEXT("shelf")) TeleportHeroToGround(Cfg.LakeShelfCm, 180.0f);
			else return 0;
		}
		else if (Op == TEXT("followh") && P.Num() == 2)
		{
			float Yaw;
			if (!Director || !LexTryParseString(Yaw, *P[1]) || !FMath::IsFinite(Yaw)) return 0;
			FollowerGroundCm = Director->FollowerHGroundCm();
			Director->PlaceFigure(EThreeBodyFigure::Follower, FollowerGroundCm, Yaw);
		}
		else if (Op == TEXT("placefollower") && P.Num() == 2)
		{
			float Yaw = 0.f;
			if (!LexTryParseString(Yaw, *P[1]) || !FMath::IsFinite(Yaw)) return 0;
			FollowerGroundCm = Cfg.LakeFollowerCm;
			Director->PlaceFigure(EThreeBodyFigure::Follower, FollowerGroundCm, Yaw);
		}
		else if (Op == TEXT("sky") && P.Num() == 2)
		{
			if (P[1] == TEXT("night")) SetSky(EThreeBodySky::Night, false);
			else if (P[1] == TEXT("blue")) SetSky(EThreeBodySky::Blue, false);
			else return 0;
		}
		else if (Op == TEXT("carryvisual"))
		{
			auto CarryInput = MakeShared<FJsonObject>();
			CarryInput->SetStringField(TEXT("mode"), TEXT("CarryVisual"));
			CarryInput->SetStringField(TEXT("stateSession"), ManagedSession);
			FString Carry;
			Hero->SetCarryingScroll(FThreeBodyFireRulesBridge::QueryGameplay(TEXT("flow"), CarryInput, Carry)
				&& Carry == TEXT("1"));
		}
		else if (Op == TEXT("traverse") && P.Num() == 5)
		{
			int32 Kind = 0;
			float Duration = 0.f, YawEnd = 0.f;
			if (!LexTryParseString(Kind, *P[1]) || Kind < 1 || Kind > 5
				|| !LexTryParseString(Duration, *P[2]) || !FMath::IsFinite(Duration) || Duration <= 0
				|| !LexTryParseString(YawEnd, *P[3]) || !FMath::IsFinite(YawEnd)) return 0;
			FVector EndGround;
			if (P[4] == TEXT("ladderTop")) EndGround = Cfg.LadderTopCm;
			else if (P[4] == TEXT("ladderFoot")) EndGround = Cfg.LadderFootCm;
			else if (P[4] == TEXT("upper1To")) EndGround = Cfg.UpperAnchor1ToCm;
			else if (P[4] == TEXT("upper2To")) EndGround = Cfg.UpperAnchor2ToCm;
			else if (P[4] == TEXT("patrolClimbTo")) EndGround = Cfg.PatrolClimbToCm;
			else return 0;
			if (!PatchRunState([&](TSharedRef<FJsonObject>& F)
			{
				F->SetNumberField(TEXT("TraverseKind"), Kind);
				F->SetNumberField(TEXT("TraverseDuration"), Duration);
				F->SetNumberField(TEXT("TraverseTime"), 0.0);
				F->SetNumberField(TEXT("TraverseYawStart"), HeroYaw);
				F->SetNumberField(TEXT("TraverseYawEnd"), YawEnd);
			})) return 0;
			Adv->TraversePoints.Reset();
			Adv->TraversePoints.Add(HeroFeet);
			Adv->TraversePoints.Add(EndGround);
			if (UCharacterMovementComponent* Move = Hero->GetCharacterMovement())
			{
				Move->StopMovementImmediately();
				Move->SetMovementMode(MOVE_None);
			}
		}		else if (Op == TEXT("sethead") && P.Num() == 2)
		{
			Hero->SetHeadCovered(P[1] == TEXT("1"));
		}
		else if (Op == TEXT("pickscroll") && P.Num() == 2)
		{
			int32 PickupIndex = 0;
			if (!LexTryParseString(PickupIndex, *P[1]) || !ScrollTaken.IsValidIndex(PickupIndex)) return 0;
			ScrollTaken[PickupIndex] = true;
			Director->SetPickupVisible(true, PickupIndex, false);
		}
		else if (Op == TEXT("transportvisible"))
		{
			Director->SetTransportRouteVisible(true);
		}		else if (Op == TEXT("firewood") && P.Num() == 2)
		{
			int32 PickupIndex = 0;
			if (!LexTryParseString(PickupIndex, *P[1]) || !WoodTaken.IsValidIndex(PickupIndex) || WoodTaken[PickupIndex]) return 0;
			if (!FireBridge.AddWood(FireState, 1)) return 0;
			WoodTaken[PickupIndex] = true;
			Director->SetPickupVisible(false, PickupIndex, false);
		}
		else if (Op == TEXT("firespark") && P.Num() == 2)
		{
			int32 Count = 0;
			if (!LexTryParseString(Count, *P[1]) || Count < 0) return 0;
			if (FireFX && Director)
				FireFX->TriggerSparks(Director->FireLocationCm(0) + FVector(0.0f, 0.0f, 48.0f), Count, 1.0f);
		}
		else if (Op == TEXT("ignitionfx"))
		{
			if (FireFX && Director)
				FireFX->TriggerIgnition(Director->FireLocationCm(0) + FVector(0.0f, 0.0f, 48.0f), 1.0f);
		}
		else if (Op == TEXT("firelit"))
		{
			if (Director) Director->SetFireLit(0, true);
		}		else if (Op == TEXT("return")) return 2;
		else return 0;
	}
	return 1;
}
void AThreeBodyGameMode::RunAdventure(float DeltaSeconds,AThreeBodyCharacter* Hero,const FThreeBodyClimateRates& Climate)
{
	auto* Adv=GetAdv(GetWorld());
	if (!Adv) return;
	const ThreeBodyAdventureNext::FRunConfig& Cfg = Adv->Config;

	// ---- 冷却与一次性计时 ----
	auto FrameInput = MakeShared<FJsonObject>();
	FrameInput->SetStringField(TEXT("mode"), TEXT("Frame"));
	auto& Voice=ThreeBodyVoice::Player(GetWorld());
	if (!Voice.Resume.IsEmpty())
	{
		Voice.Play(GetWorld(),Voice.Resume);
		Voice.Resume.Reset();
	}
	if (Voice.Remaining>0)
	{
		Voice.Remaining-=DeltaSeconds/FMath::Max(.001f,UGameplayStatics::GetGlobalTimeDilation(GetWorld()));
		if (Voice.Remaining<=0)
		{
			if (ToastText==Voice.Caption) ToastRemaining=0;
			Voice.Stop();
		}
		else FrameInput->SetNumberField(TEXT("voiceRemaining"),Voice.Remaining);
	}
	FrameInput->SetStringField(TEXT("stateSession"), ManagedSession);
	FrameInput->SetNumberField(TEXT("dt"), DeltaSeconds);
	FrameInput->SetNumberField(TEXT("LineTimer"), Adv->LineTimer);
	FrameInput->SetNumberField(TEXT("WetTimer"), Adv->WetTimer);
	FrameInput->SetNumberField(TEXT("dry"), Climate.DryRate);
	FrameInput->SetBoolField(TEXT("box"), ThreeBodyBoxObs::IsDone(GetWorld()));
	FrameInput->SetBoolField(TEXT("bBoxDoneSeen"), Adv->bBoxDoneSeen);
	FrameInput->SetBoolField(TEXT("following"), bCompanionsFollowing);
	FrameInput->SetBoolField(TEXT("empty"), Adv->WenwangTalkKey.IsEmpty());
	FrameInput->SetNumberField(TEXT("TraverseKind"), Adv->TraverseKind);
	FrameInput->SetNumberField(TEXT("points"), Adv->TraversePoints.Num());
	FrameInput->SetNumberField(TEXT("CPhase"), Adv->CPhase);
	FrameInput->SetBoolField(TEXT("shade"), bShadeChallengePassed);
	FrameInput->SetBoolField(TEXT("bCOverheadAnnounced"), Adv->bCOverheadAnnounced);
	FrameInput->SetBoolField(TEXT("riftDone"), ThreeBodyAdventureNext::IsRiftRouteDone(*Adv));
	FrameInput->SetBoolField(TEXT("bPendulumPassed"), Adv->bPendulumPassed);
	FrameInput->SetNumberField(TEXT("GateStage"), Adv->GateStage);
	FrameInput->SetBoolField(TEXT("queued"), Adv->QueuedCount>0);
	FrameInput->SetNumberField(TEXT("CMessageCooldown"), Adv->CMessageCooldown);
	FrameInput->SetNumberField(TEXT("PressCooldown"), Adv->PressCooldown);
	FrameInput->SetNumberField(TEXT("ProphecyCooldown"), Adv->ProphecyCooldown);
	FrameInput->SetNumberField(TEXT("GateActionCooldown"), Adv->GateActionCooldown);
	FrameInput->SetNumberField(TEXT("HReviveCooldown"), Adv->HReviveCooldown);
	FrameInput->SetNumberField(TEXT("FinalAudienceCooldown"), Adv->FinalAudienceCooldown);
	FrameInput->SetNumberField(TEXT("HintCooldown"), Adv->HintCooldown);
	FrameInput->SetNumberField(TEXT("LakeZoneWarnCooldown"), Adv->LakeZoneWarnCooldown);
	FrameInput->SetNumberField(TEXT("PendulumRecentHit"), Adv->PendulumRecentHit);
	FrameInput->SetNumberField(TEXT("PendulumDustCooldown"), Adv->PendulumDustCooldown);
	FrameInput->SetNumberField(TEXT("GateTransitTimer"), Adv->GateTransitTimer);
	FString FrameReply;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("tick"), FrameInput, FrameReply)) return;
	TArray<FString> FrameFields;
	int32 FrameBits;
	float* Timers[] = {
		&Adv->PressCooldown,
		&Adv->ProphecyCooldown,
		&Adv->GateActionCooldown,
		&Adv->HReviveCooldown,
		&Adv->FinalAudienceCooldown,
		&Adv->HintCooldown,
		&Adv->CMessageCooldown,
		&Adv->LakeZoneWarnCooldown,
		&Adv->PendulumRecentHit,
		&Adv->PendulumDustCooldown,
		&Adv->GateTransitTimer,
		&Adv->LineTimer,
		&Adv->WetTimer
	};
	float Values[UE_ARRAY_COUNT(Timers)];
	if (FrameReply.ParseIntoArray(FrameFields,TEXT("|"),false)!=static_cast<int32>(UE_ARRAY_COUNT(Timers))+1
		|| !LexTryParseString(FrameBits,*FrameFields[0]) || FrameBits<0 || FrameBits>511) return;
	for (int32 I=0; I<static_cast<int32>(UE_ARRAY_COUNT(Timers)); ++I)
		if (!LexTryParseString(Values[I],*FrameFields[I+1]) || !FMath::IsFinite(Values[I]) || Values[I]<0) return;
	for (int32 I=0; I<static_cast<int32>(UE_ARRAY_COUNT(Timers)); ++I) *Timers[I]=Values[I];
	if (FrameBits & 1)
	{
		ThreeBodyAdventureNext::FDialogueLine Line;
		if (ThreeBodyAdventureNext::PopQueuedLine(*Adv, Line))
		{
			const FString Full = ThreeBodyAdventureNext::FormatDialogueLine(Line);
			AddJournal(Full);
			SetToast(Full, Line.Hold);
			PatchRunState([&](TSharedRef<FJsonObject>& F) { F->SetNumberField(TEXT("LineTimer"), Line.Hold); });
		}
	}

	// ---- A 木箱看完：推进目标并把检查点落在 A 安全处 ----
	if (FrameBits & 6)
	{
		auto FrameFlow = MakeShared<FJsonObject>();
		FrameFlow->SetStringField(TEXT("mode"), TEXT("Frame"));
		FrameFlow->SetNumberField(TEXT("bits"), FrameBits);
		FrameFlow->SetStringField(TEXT("previous"),Adv->WenwangTalkKey);
		FrameFlow->SetBoolField(TEXT("following"),bCompanionsFollowing);
		const int FrameFlowResult = RunAdventureFlow(Hero, FrameFlow);
		if (FrameFlowResult != 1) return;
	}
	// 玩家先与周文王交谈再开箱时，确保同行开始后仍能拿到 A 开场多轮台词。


	const FVector HeroLoc = Hero->GetActorLocation();
	const FVector HeroFeet = Hero->GetFeetLocation();
	UCharacterMovementComponent* HeroMove = Hero->GetCharacterMovement();
	const bool bGrounded = HeroMove && HeroMove->IsMovingOnGround();
		const float HeroYaw = static_cast<float>(Hero->GetActorRotation().Yaw);
	auto SaveCp = [&](const FVector& Feet, float Yaw)
	{
		ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Feet, Yaw, CurrentRegion, Sky, Warmth, Heat, bHeadCovered);
	};

	// ---- 受控攀行（E 翻越 / 抓边上攀 / 绳梯 / 检修台）：平滑移动，非瞬移 ----
	if (FrameBits & 8)
	{
		if (HeroMove) HeroMove->StopMovementImmediately();
		auto TraverseInput = MakeShared<FJsonObject>();
		TraverseInput->SetStringField(TEXT("mode"), TEXT("Traverse"));
		TraverseInput->SetNumberField(TEXT("TraverseKind"), Adv->TraverseKind);
		TraverseInput->SetNumberField(TEXT("RiftRoute"), Adv->RiftRoute);
		TraverseInput->SetNumberField(TEXT("TraverseTime"), Adv->TraverseTime);
		TraverseInput->SetNumberField(TEXT("dt"), DeltaSeconds);
		TraverseInput->SetNumberField(TEXT("TraverseDuration"), Adv->TraverseDuration);
		TraverseInput->SetBoolField(TEXT("bUpperStepDone"), Adv->bUpperStepDone);
		TraverseInput->SetBoolField(TEXT("bPatrolLowDone"), Adv->bPatrolLowDone);
		TraverseInput->SetBoolField(TEXT("bPendulumPassed"), Adv->bPendulumPassed);
		TraverseInput->SetNumberField(TEXT("yawStart"), Adv->TraverseYawStart);
		TraverseInput->SetNumberField(TEXT("yawEnd"), Adv->TraverseYawEnd);
		TArray<TSharedPtr<FJsonValue>> TraversePoints;
		for (const FVector& Point : Adv->TraversePoints)
		{
			TraversePoints.Add(MakeShared<FJsonValueNumber>(Point.X));
			TraversePoints.Add(MakeShared<FJsonValueNumber>(Point.Y));
			TraversePoints.Add(MakeShared<FJsonValueNumber>(Point.Z));
		}
		TraverseInput->SetArrayField(TEXT("points"), TraversePoints);
		FString TraverseReply;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("tick"), TraverseInput, TraverseReply)) return;
		TArray<FString> TraverseFields;
		float Elapsed, Alpha, PosX, PosY, PosZ, Yaw;
		int32 Route, DoneKind;
		if (TraverseReply.ParseIntoArray(TraverseFields,TEXT("|"),false)!=8
			|| !LexTryParseString(Elapsed,*TraverseFields[0]) || !FMath::IsFinite(Elapsed)
			|| !LexTryParseString(Alpha,*TraverseFields[1]) || !FMath::IsFinite(Alpha) || Alpha<0 || Alpha>1
			|| !LexTryParseString(Route,*TraverseFields[2]) || Route<0 || Route>6
			|| !LexTryParseString(DoneKind,*TraverseFields[3]) || DoneKind<0 || DoneKind>7
			|| !LexTryParseString(PosX,*TraverseFields[4]) || !FMath::IsFinite(PosX)
			|| !LexTryParseString(PosY,*TraverseFields[5]) || !FMath::IsFinite(PosY)
			|| !LexTryParseString(PosZ,*TraverseFields[6]) || !FMath::IsFinite(PosZ)
			|| !LexTryParseString(Yaw,*TraverseFields[7]) || !FMath::IsFinite(Yaw)) return;
		PatchRunState([&](TSharedRef<FJsonObject>& F)
		{
			F->SetNumberField(TEXT("TraverseTime"), Elapsed);
			F->SetNumberField(TEXT("RiftRoute"), Route);
		});
		const FVector Ground(PosX, PosY, PosZ);
		const float Half = Hero->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
		const FVector Loc(Ground.X, Ground.Y, Ground.Z + static_cast<double>(Half) + 4.0);
		Hero->SetActorLocation(Loc, false, nullptr, ETeleportType::TeleportPhysics);
		Hero->SetActorRotation(FRotator(0.0f, Yaw, 0.0f));
		if (DoneKind != 0)
		{
			Adv->TraversePoints.Reset();
			if (HeroMove) HeroMove->SetMovementMode(MOVE_Falling);
			auto TraverseFlow = MakeShared<FJsonObject>();
			TraverseFlow->SetStringField(TEXT("mode"), TEXT("Traverse"));
			TraverseFlow->SetNumberField(TEXT("doneKind"), DoneKind);
			const int TraverseFlowResult = RunAdventureFlow(Hero, TraverseFlow);
			if (TraverseFlowResult != 1) return;
			SaveCp(Ground, Adv->TraverseYawEnd);
		}
		return;
	}

	if (FrameBits & 16)
	{
		float OverheadTimer = Adv->COverheadTimer;
		const auto SunEvent = UpdateChallenge(TEXT("overhead"), OverheadTimer, DeltaSeconds,
			Cfg.COverheadWaitSeconds, true, Heat, Cfg.COverheadHeatResume);
		auto OverheadFlow = MakeShared<FJsonObject>();
		OverheadFlow->SetStringField(TEXT("mode"), TEXT("Overhead"));
		OverheadFlow->SetStringField(TEXT("sunEvent"), SunEvent == EChallengeEvent::Block ? TEXT("block")
			: SunEvent == EChallengeEvent::Advance ? TEXT("advance")
			: SunEvent == EChallengeEvent::Wait ? TEXT("wait") : TEXT("paused"));
		OverheadFlow->SetNumberField(TEXT("timer"), OverheadTimer);
		OverheadFlow->SetBoolField(TEXT("cooldownReady"), (FrameBits & 256) != 0);
		const int OverheadFlowResult = RunAdventureFlow(Hero, OverheadFlow);
		if (OverheadFlowResult != 1) return;
	}

	int32 IceZone = -1;
    for (const auto& Pool:Cfg.IceZones)
    {
        if (FVector::DistSquared2D(HeroLoc,Pool.CenterCm)>FMath::Square(Pool.RadiusCm+10.f))continue;
        ThreeBodyAdventureNext::IsInIceZone(Cfg, HeroLoc, IceZone);
        break;
    }
    if ((FrameBits & 32) || IceZone>=0 || Adv->CurrentIceZone>=0)
    {
		auto RiftInput = MakeShared<FJsonObject>();
		RiftInput->SetStringField(TEXT("mode"), TEXT("Rift"));
		RiftInput->SetBoolField(TEXT("ground"), bGrounded);
        RiftInput->SetBoolField(TEXT("ambient"),(FrameBits & 32)==0);
        RiftInput->SetNumberField(TEXT("thaw"),ThreeBodyIce::View().Pools.IsValidIndex(IceZone)?ThreeBodyIce::View().Pools[IceZone].Thaw:0.f);
		RiftInput->SetNumberField(TEXT("east"),HeroLoc.X*.01);
		RiftInput->SetNumberField(TEXT("south"),HeroLoc.Y*.01);
		RiftInput->SetNumberField(TEXT("heat"),Heat);
		RiftInput->SetBoolField(TEXT("shade"),bInShade);
		RiftInput->SetBoolField(TEXT("hot"),Sky==EThreeBodySky::Heat);
		RiftInput->SetBoolField(TEXT("carrying"),Adv->bScrollWithPlayer);
		RiftInput->SetNumberField(TEXT("vz"), Hero->GetVelocity().Z);
		RiftInput->SetNumberField(TEXT("RiftRoute"), Adv->RiftRoute);
		RiftInput->SetNumberField(TEXT("distUpperAnchor1"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.UpperAnchor1Cm));
		RiftInput->SetBoolField(TEXT("bUpperStepDone"), Adv->bUpperStepDone);
		RiftInput->SetBoolField(TEXT("bUpperClimbDone"), Adv->bUpperClimbDone);
		RiftInput->SetNumberField(TEXT("distUpperAnchor2"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.UpperAnchor2Cm));
		RiftInput->SetNumberField(TEXT("distLowerDryCheckpoint"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LowerDryCheckpointCm));
		RiftInput->SetNumberField(TEXT("distLadderFoot"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LadderFootCm));
		RiftInput->SetNumberField(TEXT("distLadderTop"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LadderTopCm));
		RiftInput->SetNumberField(TEXT("zone"), IceZone);
        auto& IceView=ThreeBodyIce::View();
        if(IceZone>=0 && (Adv->CurrentIceZone!=IceZone || IceView.Reading!=IceZone))
        {
            IceView.Entry=HeroLoc;
            IceView.Reading=IceZone;
        }
        if(Cfg.IceZones.IsValidIndex(Adv->CurrentIceZone))
        {
            const auto& Pool=Cfg.IceZones[Adv->CurrentIceZone];
            RiftInput->SetNumberField(TEXT("span"),IceView.Reading==Adv->CurrentIceZone ?
                FVector::Dist2D(IceView.Entry,HeroLoc)/FMath::Max(1.f,Pool.RadiusCm) : 0.);
        }
		RiftInput->SetNumberField(TEXT("CurrentIceZone"), Adv->CurrentIceZone);
		RiftInput->SetNumberField(TEXT("IceZonesCrossed"), Adv->IceZonesCrossed);
		RiftInput->SetNumberField(TEXT("count"), Cfg.IceZones.Num());
		RiftInput->SetNumberField(TEXT("ThinIceTimer"), Adv->ThinIceTimer);
		RiftInput->SetBoolField(TEXT("bLowerIceCleared"), Adv->bLowerIceCleared);
		RiftInput->SetNumberField(TEXT("distLowerExit"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LowerExitCm));
		RiftInput->SetNumberField(TEXT("crack"), Cfg.IceCrackSeconds);
		RiftInput->SetBoolField(TEXT("bLowerIceAid"), Adv->bLowerIceAid);
		RiftInput->SetNumberField(TEXT("extra"), Cfg.IceAidExtraSeconds);
		RiftInput->SetNumberField(TEXT("warmth"), Warmth);
		RiftInput->SetNumberField(TEXT("loss"), Cfg.IceFailWarmthLoss);
		RiftInput->SetNumberField(TEXT("LowerIceFails"), Adv->LowerIceFails);
		FString RiftReply;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("tick"), RiftInput, RiftReply)) return;
		TArray<FString> RiftFields;
		int32 RiftBits, RiftChoice;
		uint32 CrossedMask;
		float Window, FailWarmth;
		if (RiftReply.ParseIntoArray(RiftFields,TEXT("|"),false)!=5
			|| !LexTryParseString(RiftBits,*RiftFields[0]) || RiftBits<0 || RiftBits>1023
			|| !LexTryParseString(RiftChoice,*RiftFields[1]) || RiftChoice<0 || RiftChoice>6
			|| !LexTryParseString(CrossedMask,*RiftFields[2])
			|| !LexTryParseString(Window,*RiftFields[3]) || !FMath::IsFinite(Window)
			|| !LexTryParseString(FailWarmth,*RiftFields[4]) || !FMath::IsFinite(FailWarmth)) return;
		const bool bRouteChanged = Adv->RiftRoute != RiftChoice || Adv->IceZonesCrossed != CrossedMask;
		FString IceEventName = TEXT("none");
		float IceTimer = Adv->ThinIceTimer;
		if (RiftBits & 8)
		{
			const auto IceEvent = UpdateChallenge(TEXT("ice"), IceTimer, DeltaSeconds, Window, bGrounded);
			IceEventName = IceEvent == EChallengeEvent::Advance ? TEXT("advance")
				: IceEvent == EChallengeEvent::Wait ? TEXT("wait")
				: IceEvent == EChallengeEvent::Block ? TEXT("block") : TEXT("paused");
		}
		auto FlowInput = MakeShared<FJsonObject>();
		FlowInput->SetStringField(TEXT("mode"), TEXT("Rift"));
		FlowInput->SetNumberField(TEXT("bits"), RiftBits);
        FlowInput->SetBoolField(TEXT("ambient"),(FrameBits & 32)==0);
		FlowInput->SetNumberField(TEXT("zone"), IceZone);
		FlowInput->SetBoolField(TEXT("routeChanged"), bRouteChanged);
		if (bRouteChanged) UE_LOG(LogThreeBody,Log,TEXT("[Rift] route=%d mask=%u"),RiftChoice,CrossedMask);
		FlowInput->SetNumberField(TEXT("route"), RiftChoice);
		FlowInput->SetNumberField(TEXT("mask"), CrossedMask);
		FlowInput->SetStringField(TEXT("iceEvent"), IceEventName);
		FlowInput->SetNumberField(TEXT("iceTimer"), IceTimer);
		FlowInput->SetNumberField(TEXT("failWarmth"), FailWarmth);
		FlowInput->SetBoolField(TEXT("hasCheckpoint"), Adv->Checkpoint.bValid);
		const int FlowResult = RunAdventureFlow(Hero, FlowInput);
		if (FlowResult != 1) return;
	}

	auto LakeInput = MakeShared<FJsonObject>();
	LakeInput->SetStringField(TEXT("mode"), TEXT("Lake"));
	LakeInput->SetNumberField(TEXT("LakeStage"), Adv->LakeStage);
	LakeInput->SetNumberField(TEXT("CPhase"), Adv->CPhase);
	LakeInput->SetBoolField(TEXT("shade"), bShadeChallengePassed);
	LakeInput->SetBoolField(TEXT("bScrollWithPlayer"), Adv->bScrollWithPlayer);
	LakeInput->SetBoolField(TEXT("rift"), ThreeBodyAdventureNext::IsRiftRouteDone(*Adv));
	LakeInput->SetNumberField(TEXT("distLakeShelf"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LakeShelfCm));
	LakeInput->SetNumberField(TEXT("radius"), Cfg.LakeTriggerRadiusM);
	LakeInput->SetBoolField(TEXT("outside"), ThreeBodyAdventureNext::IsOutsideLakeZone(HeroLoc, Cfg));
	LakeInput->SetBoolField(TEXT("bFollowerOnShelf"), Adv->bFollowerOnShelf);
	LakeInput->SetBoolField(TEXT("bBoxOnShelf"), Adv->bBoxOnShelf);
	LakeInput->SetBoolField(TEXT("shallow"), ThreeBodyAdventureNext::IsShallowHotWaterFeet(HeroFeet));
	LakeInput->SetBoolField(TEXT("ground"), bGrounded);
	LakeInput->SetNumberField(TEXT("heat"), Heat);
	LakeInput->SetBoolField(TEXT("hot"), Sky == EThreeBodySky::Heat);
	LakeInput->SetNumberField(TEXT("rate"), Climate.CoolPerSecond);
	LakeInput->SetNumberField(TEXT("dt"), DeltaSeconds);
	LakeInput->SetNumberField(TEXT("LakeZoneWarnCooldown"), Adv->LakeZoneWarnCooldown);
	FString LakeReply;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("tick"), LakeInput, LakeReply)) return;
	FString LakeFlag, LakeValue;
	int32 LakeBits = 0;
	float CooledHeat = 0;
	if (!LakeReply.Split(TEXT("|"), &LakeFlag, &LakeValue)
		|| !LexTryParseString(LakeBits,*LakeFlag) || LakeBits<0 || LakeBits>31
		|| !LexTryParseString(CooledHeat,*LakeValue) || !FMath::IsFinite(CooledHeat)) return;
	const bool bBoundary = (LakeBits & 2) != 0;
	const bool InShallows = (LakeBits & 16) != 0;
	FString SoakEventName = TEXT("none");
	float SoakTimer = Adv->LakeSoakTimer;
	if ((LakeBits & 8) && !bBoundary)
	{
		const auto SoakEvent = UpdateChallenge(TEXT("soak"), SoakTimer, DeltaSeconds, Climate.SoakSeconds, InShallows);
		SoakEventName = SoakEvent == EChallengeEvent::Advance ? TEXT("advance")
			: SoakEvent == EChallengeEvent::Wait ? TEXT("wait")
			: SoakEvent == EChallengeEvent::Block ? TEXT("block") : TEXT("paused");
	}
	auto LakeFlow = MakeShared<FJsonObject>();
	LakeFlow->SetStringField(TEXT("mode"), TEXT("Lake"));
	LakeFlow->SetNumberField(TEXT("bits"), LakeBits);
	LakeFlow->SetNumberField(TEXT("cooledHeat"), CooledHeat);
	LakeFlow->SetStringField(TEXT("soakEvent"), SoakEventName);
	LakeFlow->SetNumberField(TEXT("soakTimer"), SoakTimer);
	LakeFlow->SetNumberField(TEXT("wetSeconds"), Climate.WetSeconds);
	const int LakeFlowResult = RunAdventureFlow(Hero, LakeFlow);
	if (LakeFlowResult != 1) return;

	
	if (FrameBits & 64)
	{
		const int32 OldCross = Adv->PendulumCrossCount;
		ThreeBodyAdventureNext::UpdatePendulumGateCrossings(*Adv, HeroLoc);
		auto PatrolInput = MakeShared<FJsonObject>();
		PatrolInput->SetStringField(TEXT("mode"), TEXT("Patrol"));
		PatrolInput->SetNumberField(TEXT("PendulumCrossCount"), Adv->PendulumCrossCount);
		PatrolInput->SetNumberField(TEXT("old"), OldCross);
		PatrolInput->SetBoolField(TEXT("bPatrolLowDone"), Adv->bPatrolLowDone);
		PatrolInput->SetNumberField(TEXT("distPatrolLow"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.PatrolLowCm));
		PatrolInput->SetBoolField(TEXT("ground"), bGrounded);
		PatrolInput->SetBoolField(TEXT("crouched"), Hero->IsCrouchActive());
		PatrolInput->SetNumberField(TEXT("PatrolLowTimer"), Adv->PatrolLowTimer);
		PatrolInput->SetNumberField(TEXT("dt"), DeltaSeconds);
		PatrolInput->SetNumberField(TEXT("duration"), Cfg.PatrolLowHoldSeconds);
		PatrolInput->SetNumberField(TEXT("PendulumRecentHit"), Adv->PendulumRecentHit);
		PatrolInput->SetBoolField(TEXT("safe"), ThreeBodyAdventureNext::IsSafePendulumCheckpointCm(*Adv, HeroFeet));
		PatrolInput->SetBoolField(TEXT("bPatrolClimbDone"), Adv->bPatrolClimbDone);
		PatrolInput->SetNumberField(TEXT("HintCooldown"), Adv->HintCooldown);
		PatrolInput->SetNumberField(TEXT("distFAlcove1"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.FAlcove1Cm));
		PatrolInput->SetNumberField(TEXT("distFAlcove2"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.FAlcove2Cm));
		FString PatrolReply;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("tick"), PatrolInput, PatrolReply)) return;
		FString PatrolFlag, PatrolValue;
		int32 PatrolBits = 0;
		float LowTimer=0.f;
		if (!PatrolReply.Split(TEXT("|"), &PatrolFlag, &PatrolValue)
			|| !LexTryParseString(PatrolBits,*PatrolFlag) || PatrolBits<0 || PatrolBits>255
			|| !LexTryParseString(LowTimer,*PatrolValue) || !FMath::IsFinite(LowTimer) || LowTimer<0) return;
		auto PatrolFlow = MakeShared<FJsonObject>();
		PatrolFlow->SetStringField(TEXT("mode"), TEXT("Patrol"));
		PatrolFlow->SetNumberField(TEXT("bits"), PatrolBits);
		PatrolFlow->SetBoolField(TEXT("timerChanged"), !FMath::IsNearlyEqual(LowTimer, Adv->PatrolLowTimer));
		PatrolFlow->SetNumberField(TEXT("lowTimer"), LowTimer);
		const int PatrolFlowResult = RunAdventureFlow(Hero, PatrolFlow);
		if (PatrolFlowResult != 1) return;
	}

	if (FrameBits & 128)
	{
		float GateForward=0.f,GateSide=0.f;
		Director->PortalLocalMeters(HeroLoc,GateForward,GateSide);
		auto GateLocation = MakeShared<FJsonObject>();
		GateLocation->SetNumberField(TEXT("forward"), GateForward);
		GateLocation->SetNumberField(TEXT("side"), GateSide);
		GateLocation->SetNumberField(TEXT("stage"), Adv->GateStage);
		GateLocation->SetNumberField(TEXT("transit"), Adv->GateTransitTimer);
		GateLocation->SetBoolField(TEXT("seen"), Adv->bGateInsideIntroSeen);
		GateLocation->SetBoolField(TEXT("hall"), Director->Tags.Contains(TEXT("ChaogeHall")));
		FString GateLocationResult;
		GateLocation->SetStringField(TEXT("mode"),TEXT("location"));
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("portal"),GateLocation,GateLocationResult))
			GateLocationResult.Reset();
		if (!GateLocationResult.IsEmpty())
		{
			auto GateFlow = MakeShared<FJsonObject>();
			GateFlow->SetStringField(TEXT("mode"), TEXT("Gate"));
			GateFlow->SetStringField(TEXT("result"), GateLocationResult);
			const int GateFlowResult = RunAdventureFlow(Hero, GateFlow);
			if (GateFlowResult != 1) return;
		}
	}

	// ---- 通用安全采样检查点：稳定地面、非摆区、非曝光/薄冰/受控攀行、非湖中 ----
	auto Sample = MakeShared<FJsonObject>();
	Sample->SetBoolField(TEXT("grounded"), bGrounded && HeroMove && HeroMove->IsMovingOnGround());
	Sample->SetNumberField(TEXT("phase"), Adv->CPhase);
	Sample->SetBoolField(TEXT("shadePassed"), bShadeChallengePassed);
	Sample->SetNumberField(TEXT("lake"), Adv->LakeStage);
	Sample->SetNumberField(TEXT("ice"), Adv->CurrentIceZone);
	Sample->SetNumberField(TEXT("recent"), Adv->PendulumRecentHit);
	Sample->SetBoolField(TEXT("hot"), Sky == EThreeBodySky::Heat);
	Sample->SetBoolField(TEXT("safe"), ThreeBodyAdventureNext::IsSafePendulumCheckpointCm(*Adv, HeroLoc));
	Sample->SetNumberField(TEXT("timer"), Adv->CheckpointSampleTimer);
	Sample->SetNumberField(TEXT("dt"), DeltaSeconds);
	Sample->SetNumberField(TEXT("period"), Cfg.CheckpointSampleSeconds);
	FString SampleResult;
	FString SaveFlag, Remaining;
	float UpdatedTime = 0.f;
	if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("checkpoint"), Sample, SampleResult)
		&& SampleResult.Split(TEXT("|"), &SaveFlag, &Remaining)
		&& LexTryParseString(UpdatedTime,*Remaining) && FMath::IsFinite(UpdatedTime) && UpdatedTime>=0)
	{
		Adv->CheckpointSampleTimer=UpdatedTime;
		if (SaveFlag == TEXT("1"))
		{
			double MinGap = MAX_flt;
			for (int32 I=0; I<ThreeBodyWorldData::NumPendulums; ++I)
			{
				const double Dist=FMath::Min(FVector::Dist(HeroLoc,Director->PendulumBobCm(I)),
					FVector::Dist(HeroLoc,Director->PendulumPrevBobCm(I)));
				MinGap=FMath::Min(MinGap,Dist-Director->PendulumBobRadiusCm(I));
			}
			const float Xm = static_cast<float>(HeroLoc.X * 0.01);
			const float Zm = static_cast<float>(HeroLoc.Y * 0.01);
			const float G = ThreeBody::TerrainHeightM(Xm, Zm);
			auto SaveInput = MakeShared<FJsonObject>();
			SaveInput->SetNumberField(TEXT("clearance"), MinGap);
			SaveInput->SetBoolField(TEXT("walkable"), ThreeBody::WalkableMeters(Xm, Zm, G));
			SaveInput->SetStringField(TEXT("mode"),TEXT("save"));
			FString SaveDecision;
			if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("control"),SaveInput,SaveDecision) && SaveDecision==TEXT("1"))
			{
				SaveCp(HeroFeet, HeroYaw);
			}
		}
	}
}

// Region centers and spawn locations are distinct sets in the world export.
static int32 QueryRegion(const FVector& Location, bool Nearest, int32& Visited, bool& First)
{
	using namespace ThreeBodyWorldData;
	static TArray<TSharedPtr<FJsonValue>> Tables[2];
	auto& Points = Tables[Nearest ? 1 : 0];
	if (Points.IsEmpty())
	{
		for (int32 I=0; I<NumRegions; ++I)
		{
			Points.Add(MakeShared<FJsonValueNumber>(Nearest ? Spawns[I].X : Regions[I].X));
			Points.Add(MakeShared<FJsonValueNumber>(Nearest ? Spawns[I].Z : Regions[I].Z));
			Points.Add(MakeShared<FJsonValueNumber>(Regions[I].Radius));
		}
	}
	auto Request = MakeShared<FJsonObject>();
	Request->SetNumberField(TEXT("x"), Location.X * 0.01f);
	Request->SetNumberField(TEXT("z"), Location.Y * 0.01f);
	Request->SetBoolField(TEXT("nearest"), Nearest);
	Request->SetNumberField(TEXT("visited"), Visited);
	Request->SetArrayField(TEXT("points"), Points);
	FString Reply;
	TArray<FString> Parts;
	int32 Index, Mask, IsFirst;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("region"), Request, Reply)
		|| Reply.ParseIntoArray(Parts,TEXT("|"),false)!=3 || !LexTryParseString(Index,*Parts[0])
		|| !LexTryParseString(Mask,*Parts[1]) || !LexTryParseString(IsFirst,*Parts[2])
		|| Index < -1 || Index>=NumRegions || (Mask & Visited)!=Visited) return -2;
	Visited = Mask;
	First = IsFirst == 1;
	return Index;
}

void AThreeBodyGameMode::UpdateRegion(AThreeBodyCharacter* Hero)
{
	using namespace ThreeBodyWorldData;
	const FVector Loc = Hero->GetActorLocation();
	// Re-evaluate at most 20 Hz for local movement and immediately after teleports.
	static TWeakObjectPtr<AThreeBodyGameMode> RegionSampleOwner;
	static FVector LastPosition;
	static double NextSample=0;
	const double Now=FPlatformTime::Seconds();
	if (RegionSampleOwner.Get()==this && Now<NextSample && FVector::DistSquared2D(Loc,LastPosition)<2500.) return;
	RegionSampleOwner=this;
	LastPosition=Loc;
	NextSample=Now+.05;
	bool First = false;
	int32 Visited = VisitedMask;
	const int32 Best = QueryRegion(Loc, false, Visited, First);
	if (Best == -2) return;
	PatchRunState([&](TSharedRef<FJsonObject>& F)
	{
		F->SetNumberField(TEXT("VisitedMask"), Visited);
		F->SetNumberField(TEXT("CurrentRegion"), Best);
	});
	if (Best < 0 || !First) return;
	const FString RegionId = RegionLetter(Regions[Best].Id);
	AddJournal(RegionJournalText(RegionId, TBLoc::World(TEXT("region"),Regions[Best].Key,TEXT("desc"))));
	SetToast(ArrivalText(RegionId, TBLoc::World(TEXT("region"),Regions[Best].Key,TEXT("name"))), 3.2f);

	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	auto Input = MakeShared<FJsonObject>();
	Input->SetNumberField(TEXT("region"), Best);
	Input->SetNumberField(TEXT("phase"), Adv ? Adv->CPhase : -1);
	Input->SetNumberField(TEXT("lake"), Adv ? Adv->LakeStage : -1);
	Input->SetBoolField(TEXT("heated"), bAutoHeatTriggered);
	Input->SetBoolField(TEXT("shade"), bShadeChallengePassed);
	Input->SetBoolField(TEXT("carrying"), Adv && Adv->bScrollWithPlayer);
	Input->SetBoolField(TEXT("rift"), Adv && ThreeBodyAdventureNext::IsRiftRouteDone(*Adv));
	Input->SetBoolField(TEXT("passed"), Adv && Adv->bPendulumPassed);
	Input->SetNumberField(TEXT("gate"), Adv ? Adv->GateStage : -1);
	Input->SetNumberField(TEXT("prophecy"), ProphecyStage);
	Input->SetBoolField(TEXT("complete"), bProphecyComplete);
	Input->SetBoolField(TEXT("revived"), bFollowerRevived);
	Input->SetBoolField(TEXT("celebrated"), Adv && Adv->bCelebrationDone);
	Input->SetBoolField(TEXT("ending"), bEndingSeen);
	FString Reply;
	TArray<FString> Parts;
	float Duration;
	int32 Phase;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("arrival"), Input, Reply)
		|| Reply.ParseIntoArray(Parts,TEXT("|"),false)!=4
		|| !LexTryParseString(Phase,*Parts[1]) || !LexTryParseString(Duration,*Parts[2])) return;
	SetToast(Parts[3], Duration);
	if (Parts[0] == TEXT("heat"))
	{
		auto RegionFlow = MakeShared<FJsonObject>();
		RegionFlow->SetStringField(TEXT("mode"), TEXT("RegionArrive"));
		RegionFlow->SetNumberField(TEXT("phase"), Phase);
		const int RegionFlowResult = RunAdventureFlow(Hero, RegionFlow);
		(void)RegionFlowResult;
	}
}

void AThreeBodyGameMode::UpdateObserving(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	if (!bObserving) return;
	using namespace ThreeBodyWorldData;
	const FVector HeroLoc = Hero->GetActorLocation();
	const double Distance = FVector::Dist2D(HeroLoc, Director->StarPlatformCenterCm());
	const double Speed = Hero->GetVelocity().Size2D();
	auto Input = MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("stateSession"), ManagedSession);
	Input->SetNumberField(TEXT("distance"), Distance);
	Input->SetNumberField(TEXT("speed"), Speed);
	Input->SetNumberField(TEXT("elapsed"), ObserveTimer);
	Input->SetNumberField(TEXT("delta"), DeltaSeconds);
	Input->SetNumberField(TEXT("duration"), ObserveSeconds);
	Input->SetNumberField(TEXT("count"), ObserveCount);
	FString DecisionReply;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("observe"), Input, DecisionReply))
	{
		return; // Freeze the current observation while the managed assembly reloads.
	}
	TArray<FString> DecisionParts;
	if (DecisionReply.ParseIntoArray(DecisionParts, TEXT("|"), false) != 3) return;
	const FString& Decision = DecisionParts[0];
	if (Decision != TEXT("cancel") && Decision != TEXT("wait") && Decision != TEXT("first") && Decision != TEXT("complete")) return;
	float NewTimer = 0.f;
	int32 NewObserving = 0;
	if (!LexTryParseString(NewTimer, *DecisionParts[1]) || !FMath::IsFinite(NewTimer) || NewTimer < 0
		|| !LexTryParseString(NewObserving, *DecisionParts[2]) || (NewObserving != 0 && NewObserving != 1)) return;
	ObserveTimer = NewTimer;
	bObserving = NewObserving != 0;
	if (Decision == TEXT("wait")) return;
	auto ObserveFlow = MakeShared<FJsonObject>();
	ObserveFlow->SetStringField(TEXT("mode"), TEXT("Observe"));
	ObserveFlow->SetStringField(TEXT("decision"), Decision);
	const int ObserveFlowResult = RunAdventureFlow(Hero, ObserveFlow);
	(void)ObserveFlowResult;
}
FVector ThreeBodyShadeSun(const UWorld* World, EThreeBodySky Sky)
{
	using namespace ThreeBodyWorldData;
	const FSkyDef& S = Skies[FMath::Clamp(static_cast<int32>(Sky), 0, NumSkies - 1)];
	const FVector Base = FVector(S.SunDirX,S.SunDirZ,S.SunDirY).GetSafeNormal();
	const auto* Adv = GetAdv(World);
	if (!Adv) return Base;
	auto SunSample = MakeShared<FJsonObject>();
	SunSample->SetStringField(TEXT("mode"),TEXT("sun"));
	SunSample->SetBoolField(TEXT("hot"), Sky==EThreeBodySky::Heat);
	SunSample->SetNumberField(TEXT("phase"), Adv->CPhase);
	SunSample->SetNumberField(TEXT("left"), Adv->Config.COverheadWaitSeconds-Adv->COverheadTimer);
	FString SunPlan;
	float Blend;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("recovery"), SunSample, SunPlan)
		|| !LexTryParseString(Blend,*SunPlan) || !FMath::IsFinite(Blend) || Blend<=0 || Blend>1) return Base;
	return FMath::Lerp(Base,Adv->Config.CNewSunDirUE,Blend).GetSafeNormal();
}

bool AThreeBodyGameMode::ComputeShadeByRay(const AThreeBodyCharacter* Hero) const
{
	const FVector ToSun = ThreeBodyShadeSun(GetWorld(), Sky);
	const FVector Feet = Hero->GetFeetLocation();
	const float Heights[3] = { 1.72f, 1.22f, 0.80f };
	FVector Second=FVector::ZeroVector;
	for (const FName& Tag:Tags)
	{
		if (!Tag.ToString().StartsWith(TEXT("TBPreview."))) continue;
		const int32 Profile=FCString::Atoi(*Tag.ToString().Mid(10,1));
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("mode"),TEXT("secondary"));
		Input->SetNumberField(TEXT("preview"),Profile);
		float V[3];
		if (ThreeBodyRuleQuery::Read(TEXT("sceneRuntime"),Input,V)) Second=FVector(V[0],V[1],V[2]).GetSafeNormal();
	}
	int32 Blocked = 0;
	FCollisionQueryParams Params(FName(TEXT("ThreeBodyShadeRay")), false, Hero);
	for (int32 I = 0; I < 3; ++I)
	{
		const FVector Start = Feet + FVector(0.0f, 0.0f, Heights[I] * 100.0f);
		const FVector End = Start + ToSun * 65000.0f;
		FHitResult Hit;
		if (GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Params)
			&& (Second.IsNearlyZero() || GetWorld()->LineTraceTestByChannel(Start,Start+Second*65000.,ECC_Visibility,Params)))
		{
			++Blocked;
		}
	}
	auto RaySample = MakeShared<FJsonObject>();
	RaySample->SetStringField(TEXT("mode"),TEXT("shade"));
	RaySample->SetNumberField(TEXT("blocked"),Blocked);
	FString RayPlan;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("recovery"),RaySample,RayPlan)) return bRawShade;
	return RayPlan==TEXT("1");
}

void AThreeBodyGameMode::UpdateShadeAndHeat(float DeltaSeconds, AThreeBodyCharacter* Hero, FThreeBodyClimateRates& Climate)
{
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	const FVector HeroLoc = Hero->GetActorLocation();
	auto ShadeInput = MakeShared<FJsonObject>();
	ShadeInput->SetNumberField(TEXT("timer"), ShadeSampleTimer);
	ShadeInput->SetNumberField(TEXT("pending"), ShadePendingTimer);
	ShadeInput->SetNumberField(TEXT("dt"), DeltaSeconds);
	ShadeInput->SetBoolField(TEXT("raw"), bRawShade);
	ShadeInput->SetBoolField(TEXT("shade"), bInShade);
	ShadeInput->SetNumberField(TEXT("phase"), Adv ? Adv->CPhase : -1);
	ShadeInput->SetNumberField(TEXT("lake"), Adv ? Adv->LakeStage : -1);
	ShadeInput->SetBoolField(TEXT("passed"), bShadeChallengePassed);
	ShadeInput->SetBoolField(TEXT("aid"), Adv && Adv->bCAid);
	ShadeInput->SetBoolField(TEXT("lakeAid"), Adv && Adv->bLakeAid);
	if (Adv)
	{
		ShadeInput->SetNumberField(TEXT("lakeFails"), Adv->LakeFails);
		ShadeInput->SetNumberField(TEXT("shelfDist"), FVector::Dist(Hero->GetFeetLocation(), Adv->Config.LakeShelfCm));
	}
	ShadeInput->SetNumberField(TEXT("oldDist"), Adv ? ThreeBodyAdventureNext::Dist2DCm(HeroLoc,Adv->Config.CShadeOldCm) : 0);
	ShadeInput->SetNumberField(TEXT("newDist"), Adv ? ThreeBodyAdventureNext::Dist2DCm(HeroLoc,Adv->Config.CShadeNewCm) : 0);
	ShadeInput->SetNumberField(TEXT("oldRadius"), Adv ? Adv->Config.CShadeOldRadiusM*100.f : 0);
	ShadeInput->SetNumberField(TEXT("newRadius"), Adv ? Adv->Config.CShadeNewRadiusM*100.f : 0);
	ShadeInput->SetNumberField(TEXT("scale"), Adv ? Adv->Config.CAidHeatScale : 1);
	ShadeInput->SetNumberField(TEXT("lakeScale"), Adv ? Adv->Config.LakeHeatRateScale : 1);
	FString ShadeReply;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("shadesample"),ShadeInput,ShadeReply)) return;
	if (ShadeReply == TEXT("probe"))
	{
		ShadeInput->SetBoolField(TEXT("sample"),ComputeShadeByRay(Hero));
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("shadesample"),ShadeInput,ShadeReply)) return;
	}
	TArray<FString> ShadeParts;
	float ShadePlan[7];
	if (ShadeReply.ParseIntoArray(ShadeParts,TEXT("|"),false)!=7) return;
	for(int32 I=0; I<7; ++I)
		if (!LexTryParseString(ShadePlan[I],*ShadeParts[I]) || !FMath::IsFinite(ShadePlan[I])) return;
	ShadeSampleTimer = ShadePlan[0];
	ShadePendingTimer = ShadePlan[1];
	bRawShade = ShadePlan[2] == 1;
	bInShade = ShadePlan[3] == 1;
	const bool bCChallenge = Adv && ShadePlan[4] == 1;
	const bool bEffectiveShade = ShadePlan[5] == 1;
	const float Aid = ShadePlan[6];
	Climate = FireBridge.EvaluateClimate({Sky == EThreeBodySky::Heat, bEffectiveShade, bHeadCovered,
		Aid, Adv ? Adv->Config.LakeSoakSeconds : 2.8f, Adv ? Adv->Config.LakeCoolPerSec : 14.f,
		Adv ? Adv->Config.WetClothesSeconds : 12.f, Adv ? Adv->Config.ShadeHoldSeconds : 2.f});
	// Preserve the order of multiplication and apply before a shade transition saves a checkpoint.
	auto Exposure = MakeShared<FJsonObject>();
	Exposure->SetNumberField(TEXT("hold"), ShadeHoldSeconds);
	Exposure->SetNumberField(TEXT("delta"), DeltaSeconds);
	Exposure->SetNumberField(TEXT("duration"), Climate.HoldSeconds);
	Exposure->SetNumberField(TEXT("heat"), Heat);
	Exposure->SetNumberField(TEXT("rate"), Climate.Heat);
	Exposure->SetNumberField(TEXT("scale"), Climate.Scale);
	Exposure->SetBoolField(TEXT("hot"), Sky==EThreeBodySky::Heat);
	Exposure->SetBoolField(TEXT("shade"), bEffectiveShade);
	Exposure->SetBoolField(TEXT("challenge"), bCChallenge);
	Exposure->SetBoolField(TEXT("passed"), bShadeChallengePassed);
	Exposure->SetNumberField(TEXT("phase"), Adv ? Adv->CPhase : 0);
	Exposure->SetStringField(TEXT("mode"),TEXT("HeatRecovery"));
	Exposure->SetBoolField(TEXT("adventure"), Adv != nullptr);
	Exposure->SetBoolField(TEXT("checkpoint"),Adv && Adv->Checkpoint.bValid);
	Exposure->SetBoolField(TEXT("covered"),bHeadCovered);
	Exposure->SetBoolField(TEXT("checkpointCovered"),Adv && Adv->Checkpoint.bHeadCovered);
	Exposure->SetNumberField(TEXT("warmth"),Warmth);
	Exposure->SetNumberField(TEXT("lake"),Adv ? Adv->LakeStage : -1);
	Exposure->SetNumberField(TEXT("rockFails"),Adv ? Adv->CShadeFails : 0);
	Exposure->SetNumberField(TEXT("lakeFails"),Adv ? Adv->LakeFails : 0);
	RunAdventureFlow(Hero,Exposure);
}

FString AThreeBodyGameMode::ApplyVitals(const TCHAR* Mode,float A,float B,bool HasCheckpoint)
{
	auto Input = MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("mode"),Mode);
	Input->SetStringField(TEXT("session"),ManagedSession);
	Input->SetNumberField(TEXT("dt"),A);
	Input->SetNumberField(TEXT("rate"),B);
	Input->SetBoolField(TEXT("checkpoint"),HasCheckpoint);
	Input->SetNumberField(TEXT("warmth"),Warmth);
	Input->SetNumberField(TEXT("heat"),Heat);
	Input->SetNumberField(TEXT("a"),A);
	Input->SetNumberField(TEXT("remaining"),RescueRemaining);
	Input->SetNumberField(TEXT("b"),B);
	FString Reply;
	TArray<FString> Parts;
	float Values[3]{};
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("survival"),Input,Reply)
		|| Reply.ParseIntoArray(Parts,TEXT("|"),false)!=4) return {};
	for (int32 I=0; I<3; ++I)
		if (!LexTryParseString(Values[I], *Parts[I]) || !FMath::IsFinite(Values[I]) || Values[I]<0 || Values[I]>100) return {};
	Warmth=Values[0];
	Heat=Values[1];
	RescueRemaining=Values[2];
	return Parts[3];
}

void AThreeBodyGameMode::UpdateWarmth(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	using namespace ThreeBodyWorldData;
	const FVector HeroLoc = Hero->GetActorLocation();

	// A–B 枯树火场：B 火塘（索引 0）单独按“朝向 / 蹲下 / 背风”评估；其余 21 处已点燃火源沿用 +8.0/s。
	const FVector Fire0 = Director->FireLocationCm(0);
	double OtherDistance = 1.e12;
	for (int32 I=1; I<NumFires; ++I)
	{
		if (Director->IsFireLit(I))
			OtherDistance=FMath::Min(OtherDistance, static_cast<double>(FVector::Dist2D(HeroLoc,Director->FireLocationCm(I))));
	}
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	auto FireSample=MakeShared<FJsonObject>();
	FireSample->SetStringField(TEXT("mode"),TEXT("warmth"));
	FireSample->SetNumberField(TEXT("camp"),FVector::Dist2D(HeroLoc,Fire0));
	FireSample->SetNumberField(TEXT("other"),OtherDistance);
	FireSample->SetBoolField(TEXT("configured"),Adv && Adv->Config.bValid);
	FireSample->SetNumberField(TEXT("wet"),Adv ? Adv->WetTimer : 0);
	FireSample->SetNumberField(TEXT("drain"),Adv ? Adv->Config.WetDrainScale : 1.f);
	FString FirePlan, FireFlags, WetValue;
	int32 Proximity = 0;
	float WetScale = 1.f;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("recovery"),FireSample,FirePlan)
		|| !FirePlan.Split(TEXT("|"),&FireFlags,&WetValue)
		|| !LexTryParseString(Proximity,*FireFlags) || Proximity<0 || Proximity>3
		|| !LexTryParseString(WetScale,*WetValue) || !FMath::IsFinite(WetScale)) return;
	const bool bNearB=(Proximity & 1)!=0;
	const bool bNearOtherLit=(Proximity & 2)!=0;
	// 回暖几何（朝向 / 背风）与档位评分：由 C# 计算。
	const float HeroYawDeg = static_cast<float>(Hero->GetActorRotation().Yaw);
	const bool bCrouched = Hero->IsCrouchActive();
	FireWarmth = FireBridge.EvaluateWarmthAtHero(bNearB, IsFireLit(), bNearOtherLit, HeroLoc, Fire0, HeroYawDeg, bCrouched);
	RefreshFireWarmthLabel();

	const float Rate = FireBridge.EvaluateBodyRate(Sky, FireWarmth.RatePerSec, WetScale);

	const FString RecoveryEffect=ApplyVitals(TEXT("cold"),DeltaSeconds,Rate,Adv && Adv->Checkpoint.bValid);
	if (RecoveryEffect==TEXT("awaitRecovery"))
		Tags.AddUnique(TEXT("TB.Rescue.Waiting"));
}

bool AThreeBodyGameMode::ConfirmFreezeRecovery()
{
	const FName Waiting(TEXT("TB.Rescue.Waiting"));
	auto* Hero=GetHero();
	if (!Hero || !Director || !ActorHasTag(Waiting)) return false;
	const auto* Adv=GetAdv(GetWorld());
	const bool HasCheckpoint=Adv && Adv->Checkpoint.bValid;
	const FString RecoveryEffect=ApplyVitals(TEXT("recoveryTarget"),0,0,HasCheckpoint);
	if (RecoveryEffect!=TEXT("checkpoint") && RecoveryEffect!=TEXT("nearest")) return false;
	auto Flow=MakeShared<FJsonObject>();
	Flow->SetStringField(TEXT("mode"),TEXT("FreezeRecovery"));
	Flow->SetStringField(TEXT("effect"),RecoveryEffect);
	Flow->SetBoolField(TEXT("checkpoint"),HasCheckpoint);
	if (!RunAdventureFlow(Hero,Flow)) return false;
	ApplyVitals(TEXT("confirmRecovery"),0,0,HasCheckpoint);
	Tags.Remove(Waiting);
	return true;
}

void AThreeBodyGameMode::UseRation()
{
	auto Flow = MakeShared<FJsonObject>();
	Flow->SetStringField(TEXT("mode"), TEXT("Ration"));
	Flow->SetNumberField(TEXT("count"), RationCount);
	Flow->SetNumberField(TEXT("warmth"), Warmth);
	RunAdventureFlow(GetHero(), Flow);
}
void AThreeBodyGameMode::UpdatePendulumCollision(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	auto ClockInput = MakeShared<FJsonObject>();
	ClockInput->SetStringField(TEXT("stateSession"), ManagedSession);
	ClockInput->SetNumberField(TEXT("cooldown"), PendulumHitCooldown);
	ClockInput->SetNumberField(TEXT("window"), PendulumStreakTimer);
	ClockInput->SetNumberField(TEXT("dt"), DeltaSeconds);
	ClockInput->SetNumberField(TEXT("streak"), PendulumHitStreak);
	float HitClock[3];
	if (!ThreeBodyRuleQuery::Read(TEXT("clock"),ClockInput,HitClock)) return;
	PendulumHitCooldown=HitClock[0];
	PendulumStreakTimer=HitClock[1];
	PendulumHitStreak=static_cast<int32>(HitClock[2]);
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	const FVector HeroLoc = Hero->GetActorLocation();
	const float Half = Hero->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const float Radius = Hero->GetCapsuleComponent()->GetScaledCapsuleRadius();
	const FVector Axis(0,0,FMath::Max(0.f, Half-Radius));
	const FVector HeroA=HeroLoc-Axis, HeroB=HeroLoc+Axis;
	for (int32 I = 0; I < ThreeBodyWorldData::NumPendulums; ++I)
	{
		if (FVector::DistSquared2D(HeroLoc, Director->PendulumPivotCm(I)) > 3800.0f * 3800.0f) continue;
		const FVector Prev = Director->PendulumPrevBobCm(I);
		const FVector Curr = Director->PendulumBobCm(I);
		const float Dist = SweptBobDistance(Prev, Curr, HeroA, HeroB);
		// Use the inscribed radius of the uneven stone. Dust carries no impulse.
		const float HitDist = Director->PendulumBobRadiusCm(I) + Radius;
		auto ContactInput = MakeShared<FJsonObject>();
		ContactInput->SetNumberField(TEXT("gap"), Dist-HitDist);
		ContactInput->SetNumberField(TEXT("cooldown"), PendulumHitCooldown);
		ContactInput->SetStringField(TEXT("mode"),TEXT("hit"));
		FString Contact;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("control"),ContactInput,Contact) || Contact != TEXT("1")) continue;

		auto HitInput = MakeShared<FJsonObject>();
		HitInput->SetNumberField(TEXT("streak"), PendulumHitStreak);
		HitInput->SetNumberField(TEXT("warmth"), Warmth);
		HitInput->SetNumberField(TEXT("heat"), Heat);
		HitInput->SetNumberField(TEXT("fails"), Adv ? Adv->PendulumFails : 0);
		HitInput->SetBoolField(TEXT("aid"), Adv && Adv->bPendulumAid);
		HitInput->SetNumberField(TEXT("threshold"), Adv ? Adv->Config.PendulumFailsForAid : 1);
		FVector Push = HeroLoc - Curr;
		Push.Z = 0.0f;
		if (Push.IsNearlyZero(1.0f)) Push = FVector(1.0f, 0.0f, 0.0f);
		HitInput->SetNumberField(TEXT("pushX"), Push.X);
		HitInput->SetNumberField(TEXT("pushY"), Push.Y);
		HitInput->SetStringField(TEXT("mode"),TEXT("rescue"));
		HitInput->SetBoolField(TEXT("adventure"),Adv != nullptr);
		if (Adv)
		{
			HitInput->SetBoolField(TEXT("valid"), Adv->Checkpoint.bValid);
			HitInput->SetBoolField(TEXT("safe"), Adv->Checkpoint.bValid && ThreeBodyAdventureNext::IsSafePendulumCheckpointCm(*Adv, Adv->Checkpoint.GroundCm));
			HitInput->SetNumberField(TEXT("a"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Adv->Config.FAlcove1Cm));
			HitInput->SetNumberField(TEXT("b"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Adv->Config.FAlcove2Cm));
		}
		RunAdventureFlow(Hero,HitInput);
		break;
	}
}

// ============================================================================
// 同伴跟随（周文王与尚未移至 H 的追随者）
// ============================================================================

void AThreeBodyGameMode::UpdateCompanions(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	if (!Director || !Hero) return;
	UWorld* World=GetWorld();
	if (GCompanionAvoidCache.World!=World)
	{
		GCompanionAvoidCache=FCompanionAvoidCache();
		GCompanionSteering=FCompanionSteering();
		GCompanionAvoidCache.World=World;
	}
	auto Input=MakeShared<FJsonObject>();
	const auto* Adv=GetAdv(World);
	const FVector HeroLoc=Hero->GetActorLocation();
	Input->SetStringField(TEXT("mode"),TEXT("pair"));
	Input->SetBoolField(TEXT("following"),bCompanionsFollowing && ThreeBodyBoxObs::IsDone(GetWorld()));
	Input->SetBoolField(TEXT("shelf"),Adv && Adv->bFollowerOnShelf);
	Input->SetBoolField(TEXT("atH"),bFollowerAtH);
	Input->SetNumberField(TEXT("x"),HeroLoc.X);
	Input->SetNumberField(TEXT("y"),HeroLoc.Y);
	Input->SetNumberField(TEXT("yaw"),Hero->GetActorRotation().Yaw);
	Input->SetNumberField(TEXT("dt"),DeltaSeconds);
	Input->SetNumberField(TEXT("formationYaw"),GCompanionSteering.FormationYaw);
	Input->SetBoolField(TEXT("formationValid"),GCompanionSteering.FormationValid);
	Input->SetNumberField(TEXT("formationPrevX"),GCompanionSteering.FormationPrevX);
	Input->SetNumberField(TEXT("formationPrevY"),GCompanionSteering.FormationPrevY);
	Input->SetNumberField(TEXT("formationTravelX"),GCompanionSteering.FormationTravelX);
	Input->SetNumberField(TEXT("formationTravelY"),GCompanionSteering.FormationTravelY);
	auto Numbers=[](std::initializer_list<double> Values)
	{
		TArray<TSharedPtr<FJsonValue>> Out;
		for (double V:Values) Out.Add(MakeShared<FJsonValueNumber>(V));
		return Out;
	};
	const auto* PC=World ? World->GetFirstPlayerController() : nullptr;
	if (PC && PC->PlayerCameraManager)
	{
		const auto* Camera=PC->PlayerCameraManager.Get();
		const FVector Loc=Camera->GetCameraLocation();
		Input->SetArrayField(TEXT("camera"),Numbers({Loc.X,Loc.Y,Camera->GetCameraRotation().Yaw,Camera->GetFOVAngle()}));
	}
	TArray<TSharedPtr<FJsonValue>> Actors;
	FVector* Positions[]={&WenwangGroundCm,&FollowerGroundCm};
	const EThreeBodyFigure Figures[]={EThreeBodyFigure::Wenwang,EThreeBodyFigure::Follower};
	for (int32 I=0;I<2;++I)
	{
		const FVector& P=*Positions[I];
		const FVector& Offset=GCompanionAvoidCache.Offset[I];
		auto Row=Numbers({P.X,P.Y,Offset.X,Offset.Y,GCompanionSteering.Side[I],GCompanionSteering.Yaw[I]});
		Row.Add(MakeShared<FJsonValueBoolean>(GCompanionSteering.FacingValid[I]));
		Actors.Add(MakeShared<FJsonValueArray>(Row));
	}
	Input->SetArrayField(TEXT("actors"),Actors);
	float Plan[30] = {};
	if (!ThreeBodyRuleQuery::Read(TEXT("companion"),Input,Plan)) return;
	GCompanionSteering.FormationYaw=Plan[24];
	GCompanionSteering.FormationValid=Plan[25]!=0.f;
	GCompanionSteering.FormationPrevX=Plan[26];
	GCompanionSteering.FormationPrevY=Plan[27];
	GCompanionSteering.FormationTravelX=Plan[28];
	GCompanionSteering.FormationTravelY=Plan[29];
	auto TryGround=[](FVector& Out,double X,double Y)
	{
		const float Xm=static_cast<float>(X*.01),Ym=static_cast<float>(Y*.01);
		const float Ground=ThreeBody::TerrainHeightM(Xm,Ym);
		if (!ThreeBody::WalkableMeters(Xm,Ym,Ground)) return false;
		Out=FVector(X,Y,Ground*100.f);
		return true;
	};
	for (int32 I=0;I<2;++I)
	{
		const float* Row=Plan+I*12;
		FVector& State=*Positions[I];
		if (Row[0]==2 && Adv)
		{
			State=Adv->Config.LakeFollowerCm;
			Director->PlaceFigure(Figures[I],State,Row[3]);
			continue;
		}
		if (Row[0]!=1 && Row[0]!=3) continue;
		if (Row[0]==1) TryGround(State,Row[1],Row[2]);
		GCompanionSteering.Yaw[I]=Row[3];
		GCompanionSteering.Side[I]=Row[4];
		GCompanionSteering.FacingValid[I]=true;
		FVector& Offset=GCompanionAvoidCache.Offset[I];
		Offset=FVector(Row[5],Row[6],0.);
		FVector Place=State;
		for (int32 K=7;K<12 && Row[K]>0;++K)
		{
			const FVector Candidate=State+Offset*Row[K];
			if (TryGround(Place,Candidate.X,Candidate.Y)) break;
		}
		Director->PlaceFigure(Figures[I],Place,Row[3]);
	}
}

void AThreeBodyGameMode::PlaceCompanionsNearHero(const FVector& HeroGroundCm, float HeroYawDeg)
{
	GCompanionAvoidCache=FCompanionAvoidCache();
	GCompanionSteering=FCompanionSteering();
	GCompanionAvoidCache.World=GetWorld();
	if (!Director) return;
	const auto* Adv=GetAdv(GetWorld());
	auto Input=MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("mode"),TEXT("place"));
	Input->SetBoolField(TEXT("following"),bCompanionsFollowing && ThreeBodyBoxObs::IsDone(GetWorld()));
	Input->SetBoolField(TEXT("shelf"),Adv && Adv->bFollowerOnShelf);
	Input->SetBoolField(TEXT("atH"),bFollowerAtH);
	Input->SetNumberField(TEXT("x"),HeroGroundCm.X);
	Input->SetNumberField(TEXT("y"),HeroGroundCm.Y);
	Input->SetNumberField(TEXT("yaw"),HeroYawDeg);
	float Plan[12];
	if (!ThreeBodyRuleQuery::Read(TEXT("companion"),Input,Plan)) return;
	FVector* Positions[]={&WenwangGroundCm,&FollowerGroundCm};
	const EThreeBodyFigure Figures[]={EThreeBodyFigure::Wenwang,EThreeBodyFigure::Follower};
	for (int32 I=0;I<2;++I)
	{
		const float* Row=Plan+I*6;
		FVector& State=*Positions[I];
		if (Row[0]==2 && Adv) State=Adv->Config.LakeFollowerCm;
		else if (Row[0]==1)
		{
			float X=Row[1],Y=Row[2];
			float G=ThreeBody::TerrainHeightM(X*.01f,Y*.01f);
			if (!ThreeBody::WalkableMeters(X*.01f,Y*.01f,G))
			{
				X=Row[4];Y=Row[5];
				G=ThreeBody::TerrainHeightM(X*.01f,Y*.01f);
			}
			State=FVector(X,Y,G*100.f);
		}
		else continue;
		Director->PlaceFigure(Figures[I],State,Row[3]);
	}
}

int32 AThreeBodyGameMode::FindNearestRegion(const FVector& WorldCm) const
{
	int32 Ignored = 0;
	bool First = false;
	const int32 Region = QueryRegion(WorldCm,true,Ignored,First);
	return Region >= 0 ? Region : FMath::Max(0, CurrentRegion);
}

void AThreeBodyGameMode::TeleportHeroToGround(const FVector& GroundCm, float YawDeg)
{
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	// 传送只解除火镰输入锁并清掉在途火星，不清打火进度、不熄已点燃的火（防软锁 / 防状态倒退）。
	ResetFireTransientOnTeleport();
	// 若正处于木箱近景镜头，先无混合回收到角色镜头并恢复角色显示，再执行传送与新朝向。
	ThreeBodyBoxObs::NotifyTeleport(GetWorld());
	auto TeleportFlow = MakeShared<FJsonObject>();
	TeleportFlow->SetStringField(TEXT("mode"), TEXT("TeleportReset"));
	TeleportFlow->SetBoolField(TEXT("adventure"), GetAdv(GetWorld()) != nullptr);
	if (RunAdventureFlow(Hero, TeleportFlow) != 1) return;
	ShadePendingTimer = 0.0f;
	Hero->TeleportToGroundCm(GroundCm, YawDeg, -10.0f);
	PlaceCompanionsNearHero(GroundCm, YawDeg);
}

void AThreeBodyGameMode::TeleportToRegion(int32 RegionIndex)
{
	using namespace ThreeBodyWorldData;
	if (RegionIndex < 0 || RegionIndex >= NumRegions || !Director) return;
	const FVector Ground = Director->SpawnGroundCm(RegionIndex);
	const float Yaw = GetSpawnYawDeg(RegionIndex);
	TeleportHeroToGround(Ground, Yaw);
	if (AThreeBodyPlayerController* PC = GetPC()) PC->CloseMap();
	const FString RegionId = RegionLetter(Regions[RegionIndex].Id);
	SetToast(ArrivalText(RegionId, TBLoc::World(TEXT("region"),Regions[RegionIndex].Key,TEXT("name"))), 3.0f);
}

// ============================================================================
// 交互上下文与执行
// ============================================================================

bool AThreeBodyGameMode::FindInteractContext(EThreeBodyInteract& OutKind, int32& OutIndex, FString& OutPrompt) const
{
	using namespace ThreeBodyWorldData;
	OutKind = EThreeBodyInteract::None;
	OutIndex = -1;
	OutPrompt.Reset();
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero || !Director) return false;
	const auto* Adv = GetAdv(GetWorld());
	const FVector HeroLoc = Hero->GetActorLocation();
	float Forward=0, Lateral=0;
	Director->PortalLocalMeters(HeroLoc, Forward, Lateral);
	auto Input = MakeShared<FJsonObject>();
	Input->SetBoolField(TEXT("flying"), Hero->IsFlying());
	Input->SetBoolField(TEXT("traversing"), Adv && Adv->TraverseKind != 0);
	Input->SetBoolField(TEXT("observing"), bObserving);
	Input->SetBoolField(TEXT("adv"), Adv != nullptr);
	Input->SetBoolField(TEXT("hall"), Director->Tags.Contains(TEXT("ChaogeHall")));
	Input->SetBoolField(TEXT("low"), Hero->IsCrouchActive());
	Input->SetBoolField(TEXT("built"), ThreeBodyBoxObs::IsBoxBuilt(GetWorld()));
	Input->SetBoolField(TEXT("lit"), IsFireLit());
	Input->SetBoolField(TEXT("striking"), FireState.IsStriking());
	Input->SetBoolField(TEXT("bEndingSeen"), bEndingSeen);
	Input->SetBoolField(TEXT("bShadeChallengePassed"), bShadeChallengePassed);
	Input->SetBoolField(TEXT("bCarryingScroll"), bCarryingScroll);
	Input->SetBoolField(TEXT("bFollowerRevived"), bFollowerRevived);
	Input->SetBoolField(TEXT("bProphecyComplete"), bProphecyComplete);
	Input->SetBoolField(TEXT("bHeadCovered"), bHeadCovered);
	Input->SetBoolField(TEXT("bCompanionsFollowing"), bCompanionsFollowing);
	Input->SetNumberField(TEXT("ProphecyStage"), ProphecyStage);
	Input->SetNumberField(TEXT("ObserveCount"), ObserveCount);
	Input->SetNumberField(TEXT("ObserveTarget"), ObserveTarget);
	Input->SetNumberField(TEXT("DeliveredScrolls"), DeliveredScrolls);
	Input->SetNumberField(TEXT("forward"), Forward);
	Input->SetNumberField(TEXT("lateral"), Lateral);
	Input->SetNumberField(TEXT("height"), FMath::Abs(Hero->GetFeetLocation().Z - PyramidGround * 100.0f));
	Input->SetNumberField(TEXT("box"), ThreeBodyBoxObs::DistToBoxCm(GetWorld(), HeroLoc));
	Input->SetNumberField(TEXT("radius"), ThreeBodyBoxObs::InteractRadiusCm);
	Input->SetNumberField(TEXT("boxIndex"), ThreeBodyBoxObs::BoxInteractIndex);
	Input->SetNumberField(TEXT("hits"), FireState.StrikeCount);
	Input->SetNumberField(TEXT("fuel"), FireState.WoodCarried);
	Input->SetNumberField(TEXT("required"), FFirePlayState::RequiredWood);
	Input->SetNumberField(TEXT("limit"), FFirePlayState::StrikesToIgnite);
	Input->SetNumberField(TEXT("king"), FVector::Dist2D(HeroLoc, Director->FigureGroundCm(EThreeBodyFigure::King)));
	Input->SetNumberField(TEXT("wen"), FVector::Dist2D(HeroLoc, Director->FigureGroundCm(EThreeBodyFigure::Wenwang)));
	Input->SetNumberField(TEXT("stars"), FVector::Dist2D(HeroLoc, Director->StarPlatformCenterCm()));
	Input->SetNumberField(TEXT("plaza"), FVector::Dist2D(HeroLoc, FVector(51200,-27200,0)));
	Input->SetNumberField(TEXT("shade"), FVector::Dist2D(HeroLoc, FVector(-29850,14900,0)));
	Input->SetNumberField(TEXT("follower"), FVector::Dist2D(HeroLoc, Director->FollowerHGroundCm()));
	Input->SetNumberField(TEXT("fire"), FVector::Dist2D(HeroLoc, Director->FireLocationCm(0)));
	for (bool bScroll : {true, false})
	{
		int32 Best = -1;
		double BestDistance = 1.e12;
		const auto& Taken = bScroll ? ScrollTaken : WoodTaken;
		const int32 Count = bScroll ? NumScrollPickups : NumWoodPickups;
		for (int32 I = 0; I < Count; ++I)
		{
			if (Taken.IsValidIndex(I) && Taken[I]) continue;
			const double D = FVector::Dist2D(HeroLoc, Director->PickupGroundCm(bScroll, I));
			if (D < BestDistance) { BestDistance = D; Best = I; }
		}
		Input->SetNumberField(bScroll ? TEXT("scrollIndex") : TEXT("woodIndex"), Best);
		Input->SetNumberField(bScroll ? TEXT("scroll") : TEXT("wood"), BestDistance);
	}
	if (Adv)
	{
		Input->SetNumberField(TEXT("GateStage"), Adv->GateStage);
		Input->SetNumberField(TEXT("FinalAudienceStep"), Adv->FinalAudienceStep);
		Input->SetNumberField(TEXT("LakeStage"), Adv->LakeStage);
		Input->SetNumberField(TEXT("HReviveStage"), Adv->HReviveStage);
		Input->SetNumberField(TEXT("CPhase"), Adv->CPhase);
		Input->SetNumberField(TEXT("CHandoffStep"), Adv->CHandoffStep);
		Input->SetBoolField(TEXT("bCelebrationDone"), Adv->bCelebrationDone);
		Input->SetBoolField(TEXT("bPendulumPassed"), Adv->bPendulumPassed);
		Input->SetBoolField(TEXT("bScrollWithPlayer"), Adv->bScrollWithPlayer);
		Input->SetBoolField(TEXT("bScrollStored"), Adv->bScrollStored);
		Input->SetBoolField(TEXT("bFollowerOnShelf"), Adv->bFollowerOnShelf);
		Input->SetBoolField(TEXT("bBoxOnShelf"), Adv->bBoxOnShelf);
		Input->SetBoolField(TEXT("bLowerKindlingTaken"), Adv->bLowerKindlingTaken);
		Input->SetBoolField(TEXT("bLadderUnlocked"), Adv->bLadderUnlocked);
		Input->SetBoolField(TEXT("bUpperStepDone"), Adv->bUpperStepDone);
		Input->SetBoolField(TEXT("bUpperClimbDone"), Adv->bUpperClimbDone);
		Input->SetBoolField(TEXT("bPendulumObserved"), Adv->bPendulumObserved);
		Input->SetBoolField(TEXT("bPatrolClimbDone"), Adv->bPatrolClimbDone);
		Input->SetNumberField(TEXT("needed"), Adv->Config.ReviveScrollsRequired);
		Input->SetBoolField(TEXT("rift"), ThreeBodyAdventureNext::IsRiftRouteDone(*Adv));
		Input->SetBoolField(TEXT("transit"), Adv->GateTransitTimer > 0);
		Input->SetNumberField(TEXT("CHandoffCm"), FVector::Dist2D(HeroLoc, Adv->Config.CHandoffCm));
		Input->SetNumberField(TEXT("LakeShelfCm"), FVector::Dist2D(HeroLoc, Adv->Config.LakeShelfCm));
		Input->SetNumberField(TEXT("LowerKindlingCm"), FVector::Dist2D(HeroLoc, Adv->Config.LowerKindlingCm));
		Input->SetNumberField(TEXT("LadderFootCm"), FVector::Dist2D(HeroLoc, Adv->Config.LadderFootCm));
		Input->SetNumberField(TEXT("LadderTopCm"), FVector::Dist2D(HeroLoc, Adv->Config.LadderTopCm));
		Input->SetNumberField(TEXT("UpperAnchor1Cm"), FVector::Dist2D(HeroLoc, Adv->Config.UpperAnchor1Cm));
		Input->SetNumberField(TEXT("UpperAnchor2Cm"), FVector::Dist2D(HeroLoc, Adv->Config.UpperAnchor2Cm));
		Input->SetNumberField(TEXT("FAlcove1Cm"), FVector::Dist2D(HeroLoc, Adv->Config.FAlcove1Cm));
		Input->SetNumberField(TEXT("PatrolClimbCm"), FVector::Dist2D(HeroLoc, Adv->Config.PatrolClimbCm));
	}

	FString Result, KindName, Details, IndexText, Prompt;
	int32 Index = 0;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("interaction"), Input, Result)
		|| !Result.Split(TEXT("|"), &KindName, &Details)
		|| !Details.Split(TEXT("|"), &IndexText, &Prompt)
		|| !LexTryParseString(Index, *IndexText)) return false;
	if (KindName == TEXT("None")) OutKind = EThreeBodyInteract::None;
	else if (KindName == TEXT("PickWood")) OutKind = EThreeBodyInteract::PickWood;
	else if (KindName == TEXT("IgniteCampfire")) OutKind = EThreeBodyInteract::IgniteCampfire;
	else if (KindName == TEXT("TalkWenwang")) OutKind = EThreeBodyInteract::TalkWenwang;
	else if (KindName == TEXT("ToggleHeadCover")) OutKind = EThreeBodyInteract::ToggleHeadCover;
	else if (KindName == TEXT("ObserveStars")) OutKind = EThreeBodyInteract::ObserveStars;
	else if (KindName == TEXT("OpenPortal")) OutKind = EThreeBodyInteract::OpenPortal;
	else if (KindName == TEXT("PickScroll")) OutKind = EThreeBodyInteract::PickScroll;
	else if (KindName == TEXT("DeliverScroll")) OutKind = EThreeBodyInteract::DeliverScroll;
	else if (KindName == TEXT("ReviveFollower")) OutKind = EThreeBodyInteract::ReviveFollower;
	else return false;
	if ((OutKind == EThreeBodyInteract::PickWood && !WoodTaken.IsValidIndex(Index))
		|| (OutKind == EThreeBodyInteract::PickScroll && !ScrollTaken.IsValidIndex(Index)))
	{
		OutKind = EThreeBodyInteract::None;
		return false;
	}
	OutIndex = Index;
	OutPrompt = OutKind == EThreeBodyInteract::TalkWenwang && Index == ThreeBodyBoxObs::BoxInteractIndex
		? ThreeBodyBoxObs::GetPrompt(GetWorld()) : Prompt;
	return OutKind != EThreeBodyInteract::None;
}

FString AThreeBodyGameMode::GetInteractPrompt() const
{
	EThreeBodyInteract Kind;
	int32 Index = 0;
	FString Prompt;
	FindInteractContext(Kind, Index, Prompt);
	return Prompt;
}

void AThreeBodyGameMode::AdvanceProphecy()
{
	auto* Adv = GetAdv(GetWorld());
	auto Flow = MakeShared<FJsonObject>();
	Flow->SetStringField(TEXT("mode"), TEXT("Prophecy"));
	Flow->SetNumberField(TEXT("stage"), ProphecyStage);
	Flow->SetNumberField(TEXT("cooldown"), Adv ? Adv->ProphecyCooldown : 0);
	Flow->SetNumberField(TEXT("delay"), Adv ? Adv->Config.ProphecyCooldownSeconds : 0);
	RunAdventureFlow(GetHero(), Flow);
}
void AThreeBodyGameMode::Interact()
{
	using namespace ThreeBodyWorldData;
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero || !Director) return;
	auto* Adv = GetAdv(GetWorld());
	EThreeBodyInteract Kind = EThreeBodyInteract::None;
	int32 Index = -1;
	FString Prompt;
	FindInteractContext(Kind, Index, Prompt);
	auto Press = MakeShared<FJsonObject>();
	const TCHAR* KindName = TEXT("None");
	switch (Kind)
	{
	case EThreeBodyInteract::PickWood: KindName = TEXT("PickWood"); break;
	case EThreeBodyInteract::IgniteCampfire: KindName = TEXT("IgniteCampfire"); break;
	case EThreeBodyInteract::TalkWenwang: KindName = TEXT("TalkWenwang"); break;
	case EThreeBodyInteract::ToggleHeadCover: KindName = TEXT("ToggleHeadCover"); break;
	case EThreeBodyInteract::OpenPortal: KindName = TEXT("OpenPortal"); break;
	case EThreeBodyInteract::PickScroll: KindName = TEXT("PickScroll"); break;
	case EThreeBodyInteract::DeliverScroll: KindName = TEXT("DeliverScroll"); break;
	case EThreeBodyInteract::ReviveFollower: KindName = TEXT("ReviveFollower"); break;
	case EThreeBodyInteract::ObserveStars: KindName = TEXT("ObserveStars"); break;
	default: break;
	}
	Press->SetStringField(TEXT("kind"), KindName);
    Press->SetBoolField(TEXT("voiced"),ThreeBodyVoice::Player(GetWorld()).Remaining>0);
	Press->SetBoolField(TEXT("flying"), Hero->IsFlying());
	Press->SetBoolField(TEXT("observing"), bObserving);
	Press->SetBoolField(TEXT("traversing"), Adv && Adv->TraverseKind != 0);
	Press->SetBoolField(TEXT("woodAvailable"), WoodTaken.IsValidIndex(Index) && !WoodTaken[Index]);
	Press->SetBoolField(TEXT("lit"), IsFireLit());
	Press->SetBoolField(TEXT("striking"), FireState.IsStriking());
	Press->SetBoolField(TEXT("adv"), Adv != nullptr);
	Press->SetBoolField(TEXT("pendulumObserved"), Adv && Adv->bPendulumObserved);
	Press->SetBoolField(TEXT("withScroll"), Adv && Adv->bScrollWithPlayer);
	Press->SetNumberField(TEXT("phase"), Adv ? Adv->CPhase : 0);
	Press->SetBoolField(TEXT("following"), bCompanionsFollowing);
	Press->SetBoolField(TEXT("boxDone"), Adv && Adv->bBoxDoneSeen);
	Press->SetBoolField(TEXT("covered"), bHeadCovered);
	Press->SetBoolField(TEXT("low"), Hero->IsCrouchActive());
	Press->SetBoolField(TEXT("scrollAvailable"), ScrollTaken.IsValidIndex(Index) && !ScrollTaken[Index]);
	Press->SetBoolField(TEXT("carrying"), bCarryingScroll);
	Press->SetBoolField(TEXT("revived"), bFollowerRevived);
	Press->SetNumberField(TEXT("index"), Index);
	Press->SetNumberField(TEXT("fuel"), FireState.WoodCarried);
	Press->SetNumberField(TEXT("required"), FFirePlayState::RequiredWood);
	Press->SetNumberField(TEXT("hits"), FireState.StrikeCount);
	Press->SetNumberField(TEXT("box"), ThreeBodyBoxObs::BoxInteractIndex);
	Press->SetNumberField(TEXT("customBase"), ThreeBodyAdventureNext::IdxCustomBase);
	Press->SetNumberField(TEXT("cooldown"), Adv ? Adv->PressCooldown : 0.f);
	Press->SetNumberField(TEXT("delay"), Adv ? Adv->Config.PressDebounceSeconds : 0.f);
	Press->SetNumberField(TEXT("delivered"), DeliveredScrolls);
	Press->SetNumberField(TEXT("target"), ScrollTarget);
	FString PressResult;
	TArray<FString> PressParts;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("action"), Press, PressResult)
		|| !PressResult.ParseIntoArray(PressParts, TEXT("|"), false)) return;
	const FString& PressCode = PressParts[0];
	if (PressCode == TEXT("ignore")) return;
	if (PressCode == TEXT("toast"))
	{
		float Hold;
		if (PressParts.Num() == 3 && LexTryParseString(Hold, *PressParts[1]) && FMath::IsFinite(Hold))
			SetToast(PressParts[2], Hold);
		return;
	}

	const FVector HeroLoc = Hero->GetActorLocation();
	const FVector HeroFeet = Hero->GetFeetLocation();
	const float HeroYaw = static_cast<float>(Hero->GetActorRotation().Yaw);
	const ThreeBodyAdventureNext::FRunConfig* Cfg = Adv ? &Adv->Config : nullptr;
	switch (Kind)
	{
	case EThreeBodyInteract::PickWood:
		if (WoodTaken.IsValidIndex(Index) && (PressCode == TEXT("pickup") || PressCode == TEXT("full")))
		{
			auto Flow = MakeShared<FJsonObject>();
			Flow->SetStringField(TEXT("mode"), TEXT("PickWood"));
			Flow->SetStringField(TEXT("pressCode"), PressCode);
			Flow->SetNumberField(TEXT("index"), Index);
			Flow->SetNumberField(TEXT("fuel"), FireState.WoodCarried);
			RunAdventureFlow(Hero, Flow);
		}
		break;

	case EThreeBodyInteract::IgniteCampfire:
	{
		if (PressCode != TEXT("first") && PressCode != TEXT("strike")) break;
		float WarmthBonus = 0.0f;
		const EFireStrikeOutcome Outcome = FireBridge.TryStrike(FireState, &WarmthBonus);
		if (Outcome == EFireStrikeOutcome::Ignored) break;
		auto Flow = MakeShared<FJsonObject>();
		Flow->SetStringField(TEXT("mode"), TEXT("IgniteResult"));
		Flow->SetNumberField(TEXT("outcome"), static_cast<int32>(Outcome));
		Flow->SetStringField(TEXT("pressCode"), PressCode);
		Flow->SetNumberField(TEXT("strikeCount"), FireState.StrikeCount);
		Flow->SetNumberField(TEXT("warmth"), Warmth);
		Flow->SetNumberField(TEXT("bonus"), WarmthBonus);
		Flow->SetBoolField(TEXT("seen"), !Adv || Adv->bBFireLitSeen);
		Flow->SetNumberField(TEXT("lineTimer"), Adv ? Adv->LineTimer : 0.f);
		Flow->SetNumberField(TEXT("queuedLines"), Adv ? Adv->QueuedCount : 0);
		Flow->SetBoolField(TEXT("hasAdv"), Adv != nullptr);
		RunAdventureFlow(Hero, Flow);
		break;
	}
	case EThreeBodyInteract::TalkWenwang:
	{
		if (PressCode == TEXT("box"))
		{
			const ThreeBodyBoxObs::FAction BoxAction = ThreeBodyBoxObs::Press(GetWorld());
			if (!BoxAction.Journal.IsEmpty()) AddJournal(BoxAction.Journal);
			if (!BoxAction.Toast.IsEmpty()) SetToast(BoxAction.Toast, BoxAction.ToastSeconds);
			break;
		}
		if (PressCode == TEXT("custom"))
		{
			float Debounce = 0.f;
			if (!Adv || !Cfg || PressParts.Num() != 2 || !LexTryParseString(Debounce, *PressParts[1])
				|| !FMath::IsFinite(Debounce) || Debounce < 0) break;
			auto CustomFlow = MakeShared<FJsonObject>();
			CustomFlow->SetStringField(TEXT("mode"), TEXT("Custom"));
			CustomFlow->SetNumberField(TEXT("index"), Index);
			CustomFlow->SetNumberField(TEXT("debounce"), Debounce);
			CustomFlow->SetNumberField(TEXT("warmth"), Warmth);
			CustomFlow->SetNumberField(TEXT("gateTransit"), Cfg->GateTransitSeconds);
			CustomFlow->SetNumberField(TEXT("ladderTraverse"), Cfg->LadderTraverseSeconds);
			CustomFlow->SetNumberField(TEXT("vaultTraverse"), Cfg->VaultTraverseSeconds);
			CustomFlow->SetNumberField(TEXT("climbTraverse"), Cfg->ClimbTraverseSeconds);
			CustomFlow->SetNumberField(TEXT("patrolClimb"), Cfg->PatrolClimbSeconds);
			CustomFlow->SetNumberField(TEXT("CHandoffStep"), Adv->CHandoffStep);
			CustomFlow->SetNumberField(TEXT("LakeStage"), Adv->LakeStage);
			CustomFlow->SetBoolField(TEXT("bFollowerOnShelf"), Adv->bFollowerOnShelf);
			CustomFlow->SetBoolField(TEXT("bBoxOnShelf"), Adv->bBoxOnShelf);
			CustomFlow->SetBoolField(TEXT("bLowerKindlingTaken"), Adv->bLowerKindlingTaken);
			CustomFlow->SetBoolField(TEXT("bLadderUnlocked"), Adv->bLadderUnlocked);
			CustomFlow->SetBoolField(TEXT("bUpperStepDone"), Adv->bUpperStepDone);
			CustomFlow->SetBoolField(TEXT("bUpperClimbDone"), Adv->bUpperClimbDone);
			CustomFlow->SetBoolField(TEXT("bPatrolClimbDone"), Adv->bPatrolClimbDone);
			CustomFlow->SetBoolField(TEXT("bPendulumPassed"), Adv->bPendulumPassed);
			CustomFlow->SetNumberField(TEXT("GateReportStep"), Adv->GateReportStep);
			CustomFlow->SetBoolField(TEXT("bFollowerRevived"), bFollowerRevived);
			CustomFlow->SetBoolField(TEXT("bCelebrationDone"), Adv->bCelebrationDone);
			CustomFlow->SetBoolField(TEXT("bEndingSeen"), bEndingSeen);
			CustomFlow->SetNumberField(TEXT("FinalAudienceCooldown"), Adv->FinalAudienceCooldown);
			CustomFlow->SetNumberField(TEXT("FinalAudienceStep"), Adv->FinalAudienceStep);
			CustomFlow->SetNumberField(TEXT("distLadderFoot"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg->LadderFootCm));
			CustomFlow->SetNumberField(TEXT("distLadderTop"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg->LadderTopCm));
			CustomFlow->SetNumberField(TEXT("distUpper1"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg->UpperAnchor1Cm));
			CustomFlow->SetNumberField(TEXT("distUpper2"), ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg->UpperAnchor2Cm));
			RunAdventureFlow(Hero, CustomFlow);
			break;
		}
		if (PressCode == TEXT("join") && PressParts.Num() == 3)
		{
			auto JoinFlow = MakeShared<FJsonObject>();
			JoinFlow->SetStringField(TEXT("mode"), TEXT("Join"));
			JoinFlow->SetStringField(TEXT("key"), PressParts[1]);
			JoinFlow->SetStringField(TEXT("fallbackText"), PressParts[2]);
			JoinFlow->SetNumberField(TEXT("lineTimer"), Adv ? Adv->LineTimer : 0.f);
			if (RunAdventureFlow(Hero, JoinFlow)) Hero->Tags.AddUnique(TEXT("TB.P2.Talk"));
			break;
		}
		if (PressCode != TEXT("talk")) break;
		FString Key;
		if (Adv && Cfg)
		{
			Key = ThreeBodyAdventureNext::PickWenwangTalkKey(*Adv, Adv->bBoxDoneSeen, IsFireLit(), bShadeChallengePassed,
				ObserveCount, bProphecyComplete, bFollowerRevived, CurrentRegion);
			if (Key.IsEmpty()) break;
		}
		auto TalkFlow = MakeShared<FJsonObject>();
		TalkFlow->SetStringField(TEXT("mode"), TEXT("Talk"));
		TalkFlow->SetStringField(TEXT("key"), Key);
		TalkFlow->SetNumberField(TEXT("fallbackCursor"), DialogueCursor);
		TalkFlow->SetStringField(TEXT("previous"), Adv ? Adv->WenwangTalkKey : FString());
		TalkFlow->SetNumberField(TEXT("cursor"), Adv ? Adv->WenwangTalkCursor : 0);
		TalkFlow->SetBoolField(TEXT("done"), Adv && Adv->bStarDialogDone);
		if (RunAdventureFlow(Hero, TalkFlow)) Hero->Tags.AddUnique(TEXT("TB.P2.Talk"));
		break;
	}

	case EThreeBodyInteract::ToggleHeadCover:
	{
		if (PressParts.Num() != 2 || (PressCode != TEXT("on") && PressCode != TEXT("off"))) break;
		auto Flow = MakeShared<FJsonObject>();
		Flow->SetStringField(TEXT("mode"), TEXT("ToggleHead"));
		Flow->SetStringField(TEXT("pressCode"), PressCode);
		Flow->SetStringField(TEXT("text"), PressParts[1]);
		RunAdventureFlow(Hero, Flow);
		break;
	}

	case EThreeBodyInteract::ObserveStars:
	{
		auto Flow = MakeShared<FJsonObject>();
		Flow->SetStringField(TEXT("mode"), TEXT("ObserveStars"));
		Flow->SetBoolField(TEXT("shade"), bShadeChallengePassed);
		Flow->SetNumberField(TEXT("lake"), Adv ? Adv->LakeStage : 3);
		Flow->SetNumberField(TEXT("count"), ObserveCount);
		Flow->SetNumberField(TEXT("target"), ObserveTarget);
		RunAdventureFlow(Hero, Flow);
		break;
	}

	case EThreeBodyInteract::OpenPortal:
	{
		if (PressCode == TEXT("prophecy"))
		{
			AdvanceProphecy();
			break;
		}
		if (!Adv || !Cfg || PressCode != TEXT("portal")) break;
		auto Flow = MakeShared<FJsonObject>();
		Flow->SetStringField(TEXT("mode"), TEXT("Portal"));
		Flow->SetNumberField(TEXT("stage"), Adv->GateStage);
		Flow->SetBoolField(TEXT("crouch"), Hero->IsCrouchActive());
		Flow->SetNumberField(TEXT("transit"), Adv->GateTransitTimer);
		Flow->SetNumberField(TEXT("cooldown"), Adv->GateActionCooldown);
		Flow->SetNumberField(TEXT("prophecy"), ProphecyStage);
		Flow->SetNumberField(TEXT("gateTransit"), Cfg->GateTransitSeconds);
		Flow->SetNumberField(TEXT("prophecyCooldown"), Adv->ProphecyCooldown);
		Flow->SetNumberField(TEXT("prophecyDelay"), Cfg->ProphecyCooldownSeconds);
		RunAdventureFlow(Hero, Flow);
		break;
	}

	case EThreeBodyInteract::PickScroll:
	{
		auto Flow = MakeShared<FJsonObject>();
		Flow->SetStringField(TEXT("mode"), TEXT("PickScroll"));
		Flow->SetStringField(TEXT("pressCode"), PressCode);
		Flow->SetNumberField(TEXT("index"), Index);
		RunAdventureFlow(Hero, Flow);
		break;
	}

	case EThreeBodyInteract::DeliverScroll:
	{
		if (PressCode != TEXT("delivery") && PressCode != TEXT("last")) break;
		auto Flow = MakeShared<FJsonObject>();
		Flow->SetStringField(TEXT("mode"), TEXT("DeliverScroll"));
		Flow->SetStringField(TEXT("pressCode"), PressCode);
		Flow->SetNumberField(TEXT("delivered"), DeliveredScrolls);
		Flow->SetNumberField(TEXT("day"), Adv ? Adv->SoakDay : 0);
		Flow->SetNumberField(TEXT("lines"), Adv ? ThreeBodyAdventureNext::GetSoakDayCount() : 0);
		Flow->SetBoolField(TEXT("unlocked"), bTransportUnlocked);
		Flow->SetNumberField(TEXT("gateTransit"), Cfg ? Cfg->GateTransitSeconds : 0.f);
		RunAdventureFlow(Hero, Flow);
		break;
	}

	case EThreeBodyInteract::ReviveFollower:
	{
		auto Flow = MakeShared<FJsonObject>();
		Flow->SetStringField(TEXT("mode"), TEXT("Revive"));
		Flow->SetStringField(TEXT("pressCode"), PressCode);
		Flow->SetBoolField(TEXT("adventure"), Adv && Cfg);
		if (Adv && Cfg)
		{
			Flow->SetNumberField(TEXT("gate"), Adv->GateStage);
			Flow->SetNumberField(TEXT("delivered"), DeliveredScrolls);
			Flow->SetNumberField(TEXT("need"), Cfg->ReviveScrollsRequired);
			Flow->SetNumberField(TEXT("stage"), Adv->HReviveStage);
			Flow->SetNumberField(TEXT("cooldown"), Adv->HReviveCooldown);
			Flow->SetNumberField(TEXT("gateTransit"), Cfg->GateTransitSeconds);
		}
		RunAdventureFlow(Hero, Flow);
		break;
	}
	default:
		break;
	}
}

// ============================================================================
// A–B 枯树火场：HUD 提示、瞬态过渡与验收入口（Fire 分工新增）
// ============================================================================

void AThreeBodyGameMode::RefreshFireWarmthLabel()
{
	const int32 TierCode = static_cast<int32>(FireWarmth.Tier);
	if (FireWarmthLabelTier == TierCode && FMath::IsNearlyEqual(FireWarmthLabelRate, FireWarmth.RatePerSec)) return;
	FireWarmthLabelTier = TierCode;
	FireWarmthLabelRate = FireWarmth.RatePerSec;
	auto Input = MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("kind"), TEXT("warmthLabel"));
	Input->SetNumberField(TEXT("tierCode"), TierCode);
	Input->SetNumberField(TEXT("rate"), FireWarmth.RatePerSec);
	FString Reply;
	if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("action"), Input, Reply))
		FireWarmthLabel = MoveTemp(Reply);
}

FString AThreeBodyGameMode::GetFireWarmthTip() const
{
	const FFireWarmthBreakdown& B = FireWarmth;
	auto Tip = MakeShared<FJsonObject>();
	Tip->SetStringField(TEXT("kind"), TEXT("warmth"));
	Tip->SetNumberField(TEXT("tierCode"), static_cast<int32>(B.Tier));
	Tip->SetNumberField(TEXT("rate"), B.RatePerSec);
	Tip->SetBoolField(TEXT("other"), B.Tier == EFireWarmthTier::OtherFire);
	Tip->SetBoolField(TEXT("back"), B.bBackToFire);
	Tip->SetBoolField(TEXT("low"), B.bCrouched);
	Tip->SetBoolField(TEXT("lee"), B.bLeeward);
	FString Result;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("action"), Tip, Result)) return FString();
	return Result;
}

void AThreeBodyGameMode::UpdateFirePresentation(float DeltaSeconds)
{
	FireBridge.Tick(FireState, DeltaSeconds);
	// 防软锁兜底：状态机一旦判定已点燃，导演层火焰必须同步为点燃（例如世界表现被外部重置时自动恢复）。
	if (Director && FireState.bLit && !Director->IsFireLit(0))
	{
		Director->SetFireLit(0, true);
	}
}

void AThreeBodyGameMode::ResetFireTransientOnTeleport()
{
	// 只清输入锁 / 在途火星；已拾碎柴、打火次数、已点燃状态全部保留。
	FireBridge.ResetTransient(FireState);
	FireWarmth = FFireWarmthBreakdown();
	FireWarmthLabelTier = -1;
	FireWarmthLabelRate = 0.0f;
	RefreshFireWarmthLabel();
	if (FireFX) FireFX->StopAll();
}

void AThreeBodyGameMode::TickFireSelfTest()
{
	if (!bFireSelfTestActive || bSmokeTestActive || bFireSelfTestDone) return;
	FireSelfTestTime += FMath::Min(GameTime > 0.0f ? GetWorld()->GetDeltaSeconds() : 0.0f, 0.1f);
	if (FireSelfTestTime < 0.25f) return; // 等待 EndPlay / 角色 / 导演首帧稳定
	bFireSelfTestDone = true;

	FString Report;
	// Pure fire rule cases live in the managed offline mirror; runtime checks below exercise the bridge.
	bool bOk = true;
	Report += TEXT("---- runtime (GameMode + WorldDirector + Character) ----\n");
	bOk = RunFireRuntimeSelfTests(Report) && bOk;
	Report += FString::Printf(TEXT("---- backend ----\n%s\n"), *FireBridge.GetBackendSummary());

	TArray<FString> Lines;
	Report.ParseIntoArrayLines(Lines, false);
	for (const FString& L : Lines)
	{
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodyFireTest] %s"), *L);
	}
	UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodyFireTest] RESULT=%s"), bOk ? TEXT("PASS") : TEXT("FAIL"));
	FireSelfTestExitCode = bOk ? 0 : 3;
	FPlatformMisc::RequestExitWithStatus(false, static_cast<uint8>(FireSelfTestExitCode), TEXT("ThreeBodyFireSelfTest"));
}

bool AThreeBodyGameMode::RunFireRuntimeSelfTests(FString& OutReport)
{
	using namespace ThreeBodyWorldData;
	bool bAll = true;
	auto Check = [&](const TCHAR* Name, bool bCond, const FString& Detail = FString())
	{
		OutReport += FString::Printf(TEXT("[%s] %s%s%s\n"), bCond ? TEXT("PASS") : TEXT("FAIL"), Name, Detail.IsEmpty() ? TEXT("") : TEXT(" :: "), *Detail);
		if (!bCond) bAll = false;
	};

	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero || !Director)
	{
		Check(TEXT("runtime.ready"), false, TEXT("hero or director missing"));
		return false;
	}
	if (!Director->IsWorldBuilt())
	{
		Check(TEXT("runtime.world_built"), false);
		return false;
	}

	// 1) 初始基线：B 火塘未燃、无柴、无打火。
	Check(TEXT("runtime.baseline_unlit"),
		!Director->IsFireLit(0) && !IsFireLit() && FireState.StrikeCount == 0 && FireState.WoodCarried == 0 && FireState.SparkBurstSerial == 0,
		FString::Printf(TEXT("lit=%d strike=%d wood=%d"), IsFireLit() ? 1 : 0, FireState.StrikeCount, FireState.WoodCarried));

	// 2) 无柴在火塘边按 E：不计数、不点燃、不迸火星。
	const FVector FireLoc = Director->FireLocationCm(0);
	TeleportToRegion(1);
	TeleportHeroToGround(FVector(FireLoc.X + 160.0f, FireLoc.Y, FireLoc.Z), 180.0f);
	Interact();
	Check(TEXT("runtime.no_wood_no_strike"),
		!IsFireLit() && !Director->IsFireLit(0) && FireState.StrikeCount == 0 && FireState.WoodCarried == 0 && FireState.FeedbackSerial == 0 && !IsFireSparking(),
		GetToastText());

	// 3) 用真实 E 交互逐个拾取三捆碎柴（走 FindInteractContext + Interact 全路径）。
	for (int32 I = 0; I < NumWoodPickups; ++I)
	{
		const FVector P = Director->PickupGroundCm(false, I);
		TeleportHeroToGround(P, 0.0f);
		Interact();
		Check(*FString::Printf(TEXT("runtime.pick_wood_%d"), I + 1),
			FireState.WoodCarried == I + 1 && WoodTaken.IsValidIndex(I) && WoodTaken[I] && FireState.WoodCollected == I + 1,
			FString::Printf(TEXT("wood=%d toast=%s"), FireState.WoodCarried, *GetToastText()));
	}
	// 第 4 次尝试拾柴不会溢出：三堆均已取走，不破坏 3/3。
	Check(TEXT("runtime.wood_capped_at_3"), FireState.WoodCarried == 3 && FireState.WoodCollected == 3);

	// 4) 第 1 次打火：只迸火星，不消耗碎柴、不点燃。
	TeleportHeroToGround(FVector(FireLoc.X + 160.0f, FireLoc.Y, FireLoc.Z), 180.0f);
	const FString Prompt0 = GetInteractPrompt();
	Interact();
	Check(TEXT("runtime.strike1_spark_only"),
		!IsFireLit() && !Director->IsFireLit(0) && FireState.StrikeCount == 1 && FireState.WoodCarried == 3
		&& IsFireSparking() && IsFireStriking() && FireState.SparkBurstSerial == 1 && FireState.FeedbackSerial == 1,
		FString::Printf(TEXT("prompt='%s' toast='%s'"), *Prompt0, *GetToastText()));

	// 5) 输入锁内立刻重复按 E：完全忽略，不推进次数、不重复迸火星。
	Interact();
	Check(TEXT("runtime.strike1_double_press_ignored"),
		FireState.StrikeCount == 1 && FireState.SparkBurstSerial == 1 && FireState.FeedbackSerial == 1 && FireState.WoodCarried == 3 && !IsFireLit());

	// 6) 打火途中被传送（1→A→B）：输入锁被清、进度保留、可立刻继续打第 2 次（无软锁）。
	TeleportToRegion(0);
	const bool bLockCleared = !IsFireStriking() && FireState.StrikeCount == 1 && FireState.WoodCarried == 3;
	TeleportHeroToGround(FVector(FireLoc.X + 160.0f, FireLoc.Y, FireLoc.Z), 180.0f);
	Interact();
	Check(TEXT("runtime.teleport_clears_lock_keeps_progress"),
		bLockCleared && FireState.StrikeCount == 2 && FireState.FeedbackSerial == 2 && !IsFireLit() && FireState.WoodCarried == 3 && IsFireSparking(),
		FString::Printf(TEXT("strike=%d toast='%s'"), FireState.StrikeCount, *GetToastText()));

	// 7) 等待火星落下、输入锁解除后第 3 次打火：点燃并消耗 3 捆碎柴。
	FireBridge.Tick(FireState, FFirePlayState::StrikeLockSeconds + 0.05f);
	Check(TEXT("runtime.lock_expires"), !IsFireStriking() && FireState.CanStrike());
	Interact();
	Check(TEXT("runtime.strike3_ignites"),
		IsFireLit() && Director->IsFireLit(0) && FireState.StrikeCount == 3 && FireState.WoodCarried == 0 && FireState.WoodCollected == 3
		&& FireState.SparkBurstSerial == 3 && FireState.FeedbackSerial == 3 && IsFireIgniteTransition(),
		FString::Printf(TEXT("toast='%s'"), *GetToastText()));

	// 8) 点燃后重复触发无效；目标推进到 C；传送后仍保持点燃。
	Interact();
	TeleportToRegion(0);
	const bool bStillLitA = IsFireLit() && Director->IsFireLit(0);
	TeleportHeroToGround(FVector(FireLoc.X + 160.0f, FireLoc.Y, FireLoc.Z), 180.0f);
	const FString PromptLit = GetInteractPrompt();
	Interact();
	Check(TEXT("runtime.lit_no_retrigger"),
		bStillLitA && IsFireLit() && Director->IsFireLit(0) && FireState.StrikeCount == 3 && FireState.WoodCarried == 0 && FireState.FeedbackSerial == 3
		&& PromptLit.Find(TEXT("火镰")) == INDEX_NONE && PromptLit.Find(TEXT("营火")) == INDEX_NONE,
		FString::Printf(TEXT("prompt='%s'"), *PromptLit));
	Check(TEXT("runtime.objective_advances"), GetObjectiveText().Find(TEXT("B 枯树火场")) == INDEX_NONE, GetObjectiveText());

	// 9) 真实角色朝向 / 背风位下 UpdateWarmth 的速率：迎风位（无背风加成）面向站 = 3.0、背对站 = 7.0；背风 = +2.5；背风背对 = 9.5。
	const FVector2D Wind(0.8f, 0.6f); // 风吹向：东南
	const FVector2D BasePos(FireLoc.X - Wind.X * 160.0f, FireLoc.Y - Wind.Y * 160.0f); // 西北迎风侧，避免背风 +2.5
	const float YawToFireFromBase = FMath::RadiansToDegrees(FMath::Atan2(static_cast<float>(Wind.Y), static_cast<float>(Wind.X)));
	TeleportHeroToGround(FVector(BasePos.X, BasePos.Y, FireLoc.Z), YawToFireFromBase); // 面向火堆
	UpdateWarmth(0.0f, Hero);
	const FFireWarmthBreakdown FaceStand = FireWarmth;
	TeleportHeroToGround(FVector(BasePos.X, BasePos.Y, FireLoc.Z), YawToFireFromBase + 180.0f); // 背对火堆
	UpdateWarmth(0.0f, Hero);
	const FFireWarmthBreakdown BackStand = FireWarmth;
	Check(TEXT("runtime.warmth_facing_chest_only"),
		FaceStand.bNearB && FaceStand.bFacingFire && !FaceStand.bBackToFire && !FaceStand.bLeeward && FaceStand.Tier == EFireWarmthTier::ChestOnly
		&& FMath::IsNearlyEqual(FaceStand.RatePerSec, FFirePlayState::ChestOnlyRate, 0.02f),
		FString::Printf(TEXT("rate=%.2f dot=%.2f"), FaceStand.RatePerSec, FaceStand.FacingDot));
	Check(TEXT("runtime.warmth_back_warmer_than_facing"),
		BackStand.bBackToFire && !BackStand.bLeeward && BackStand.Tier == EFireWarmthTier::BackToFire
		&& FMath::IsNearlyEqual(BackStand.RatePerSec, FFirePlayState::BackToFireRate, 0.02f),
		FString::Printf(TEXT("back=%.2f"), BackStand.RatePerSec));

	const FVector2D LeePos(FireLoc.X + Wind.X * 220.0f, FireLoc.Y + Wind.Y * 220.0f);
	const float YawToFireFromLee = FMath::RadiansToDegrees(FMath::Atan2(static_cast<float>(-Wind.Y), static_cast<float>(-Wind.X)));
	TeleportHeroToGround(FVector(LeePos.X, LeePos.Y, FireLoc.Z), YawToFireFromLee);
	UpdateWarmth(0.0f, Hero);
	const FFireWarmthBreakdown LeeFace = FireWarmth;
	Check(TEXT("runtime.warmth_leeward_bonus"),
		LeeFace.bNearB && LeeFace.bLeeward && LeeFace.bFacingFire
		&& FMath::IsNearlyEqual(LeeFace.RatePerSec, FFirePlayState::ChestOnlyRate + FFirePlayState::LeewardBonus, 0.02f),
		FString::Printf(TEXT("leeFace=%.2f"), LeeFace.RatePerSec));

	const FVector2D WindwardPos(FireLoc.X - Wind.X * 220.0f, FireLoc.Y - Wind.Y * 220.0f);
	const float YawToFireFromWindward = FMath::RadiansToDegrees(FMath::Atan2(static_cast<float>(Wind.Y), static_cast<float>(Wind.X)));
	TeleportHeroToGround(FVector(WindwardPos.X, WindwardPos.Y, FireLoc.Z), YawToFireFromWindward);
	UpdateWarmth(0.0f, Hero);
	Check(TEXT("runtime.warmth_windward_no_leeward_bonus"),
		!FireWarmth.bLeeward && FMath::IsNearlyEqual(FireWarmth.RatePerSec, FFirePlayState::ChestOnlyRate, 0.02f),
		FString::Printf(TEXT("windward=%.2f"), FireWarmth.RatePerSec));

	// 背风 + 背对火堆 = 9.5/s：模拟 1 秒体温从 40 回升到 49.5。
	const float YawBackFromLee = FMath::RadiansToDegrees(FMath::Atan2(static_cast<float>(Wind.Y), static_cast<float>(Wind.X)));
	ApplyVitals(TEXT("probe"),40.f);
	TeleportHeroToGround(FVector(LeePos.X, LeePos.Y, FireLoc.Z), YawBackFromLee);
	UpdateWarmth(1.0f, Hero);
	Check(TEXT("runtime.warmth_recovers_with_lee_back"),
		FMath::IsNearlyEqual(FireWarmth.RatePerSec, FFirePlayState::BackToFireRate + FFirePlayState::LeewardBonus, 0.02f)
		&& FMath::IsNearlyEqual(Warmth, 40.0f + FireWarmth.RatePerSec, 0.05f),
		FString::Printf(TEXT("rate=%.2f warmth=%.2f"), FireWarmth.RatePerSec, Warmth));

	// 10) 软锁兜底：导演层火焰若被外部误熄，状态机仍已点燃时下一帧自动补燃。
	Director->SetFireLit(0, false);
	UpdateFirePresentation(0.0f);
	Check(TEXT("runtime.state_self_heal"), Director->IsFireLit(0) == IsFireLit() && IsFireLit());

	// 11) 其他已点燃火源沿用旧规则：移到 D 石窗营地已点燃火盆（索引 3）旁 1.5 m，速率应为 +8.0/s。
	ApplyVitals(TEXT("probe"),50.f);
	{
		const FVector OtherFireLoc = Director->FireLocationCm(3);
		TeleportHeroToGround(FVector(OtherFireLoc.X + 150.0f, OtherFireLoc.Y, OtherFireLoc.Z), 180.0f);
	}
	UpdateWarmth(0.0f, Hero);
	const FFireWarmthBreakdown OtherB = FireWarmth;
	Check(TEXT("runtime.other_fire_legacy_rate"),
		OtherB.Tier == EFireWarmthTier::OtherFire && FMath::IsNearlyEqual(OtherB.RatePerSec, FFirePlayState::OtherFireRate, 0.02f),
		FString::Printf(TEXT("tier=%d rate=%.2f"), static_cast<int32>(OtherB.Tier), OtherB.RatePerSec));

	// Require a successful managed operation for the runtime test.
	Check(TEXT("runtime.fire_backend"),
		FireBridge.IsManagedActive() && FireBridge.GetManagedCallCount() > 0,
		FireBridge.GetBackendSummary());

	ResetFireTransientOnTeleport();
	return bAll;
}

// ============================================================================
// 可选实机冒烟探针（仅 -ThreeBodySmokeTest 启用；不改变正常游戏逻辑）
// ============================================================================

void AThreeBodyGameMode::BeginSmokeTest()
{
	SmokeStage = 0;
	SmokeExitCode = 0;
	SmokeFrames = 0;
	SmokeMoveFrames = 0;
	SmokeStageTime = 0.0f;
	SmokeTotalTime = 0.0f;
	SmokeMoveDeltaCm = 0.0f;
	SmokeShotStableTime = 0.0f;
	SmokeStageWallStart = 0.0;
	SmokeShotLastWall = 0.0;
	SmokeLastShotSize = 0;
	SmokeStartLocation = FVector::ZeroVector;
	SmokeRhiName.Reset();
	SmokeMapName.Reset();

	SmokeOutDir.Reset();
	FParse::Value(FCommandLine::Get(), TEXT("ThreeBodySmokeOutDir="), SmokeOutDir);
	if (SmokeOutDir.IsEmpty())
	{
		SmokeOutDir = FPaths::ProjectSavedDir() / TEXT("SmokeTests/latest");
	}
	SmokeOutDir = FPaths::ConvertRelativePathToFull(SmokeOutDir);
	IFileManager::Get().MakeDirectory(*SmokeOutDir, true);
	SmokeShotPath = SmokeOutDir / TEXT("chaoge-smoke.png");
	IFileManager::Get().Delete(*SmokeShotPath);
	UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] BEGIN OUT_DIR=%s SHOT=%s"), *SmokeOutDir, *SmokeShotPath);
}

void AThreeBodyGameMode::FinishSmokeTest(bool bPass, const FString& Reason)
{
	if (!bPass)
	{
		UE_LOG(LogThreeBody, Error, TEXT("[ThreeBodySmoke] RESULT=FAIL REASON=%s"), *Reason);
	}
	SmokeExitCode = bPass ? 0 : 3;
	SmokeStage = 4;
	SmokeStageTime = 0.0f;
	SmokeStageWallStart = FPlatformTime::Seconds();
}

void AThreeBodyGameMode::TickSmokeTest(float DeltaSeconds)
{
	if (SmokeStage == 5)
	{
		return;
	}

	const double WallNow = FPlatformTime::Seconds();
	SmokeTotalTime += DeltaSeconds;
	SmokeStageTime += DeltaSeconds;
	++SmokeFrames;
	AThreeBodyCharacter* Hero = GetHero();
	AThreeBodyPlayerController* PC = GetPC();
	UWorld* SmokeWorld = GetWorld();
	if (PC && (SmokeStage == 1 || SmokeStage == 2))
	{
		// 冒烟期间锁定默认第三人称视角（不改变弹簧臂/距离/FOV），避免窗口鼠标捕获漂移导致看图方向随机。
		PC->SetControlRotation(FRotator(-10.0f, GetSpawnYawDeg(0), 0.0f));
	}

	// 若冒烟期间世界被外部因素暂停，立即恢复，保证真实移动与截图推进。
	if (SmokeWorld && SmokeWorld->IsPaused())
	{
		UE_LOG(LogThreeBody, Warning, TEXT("[ThreeBodySmoke] UNPAUSE stage=%d frames=%d dt=%.3f"), SmokeStage, SmokeFrames, DeltaSeconds);
		if (PC)
		{
			PC->SetPause(false);
		}
	}

	if ((SmokeFrames % 60) == 0)
	{
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] HEARTBEAT stage=%d frames=%d moveFrames=%d dt=%.3f total=%.2f paused=%d focus=%d"),
			SmokeStage, SmokeFrames, SmokeMoveFrames, DeltaSeconds, SmokeTotalTime,
			(SmokeWorld && SmokeWorld->IsPaused()) ? 1 : 0, FApp::HasFocus() ? 1 : 0);
	}

	if (SmokeStage == 0)
	{
		if (SmokeTotalTime < 1.0f || SmokeFrames < 10) return;

		const TCHAR* RawRhiName = GDynamicRHI ? GDynamicRHI->GetName() : TEXT("<null>");
		SmokeRhiName = (RawRhiName && *RawRhiName != 0) ? FString(RawRhiName) : FString(TEXT("<null>"));
		const bool bCanRender = FApp::CanEverRender();
		const bool bRealRhi = GDynamicRHI != nullptr && bCanRender && RawRhiName != nullptr && *RawRhiName != 0
			&& !SmokeRhiName.Contains(TEXT("Null"), ESearchCase::IgnoreCase);

		FVector2D ViewportSize(0.0, 0.0);
		UGameViewportClient* ViewportClient = GEngine ? GEngine->GameViewport : nullptr;
		if (ViewportClient)
		{
			ViewportClient->GetViewportSize(ViewportSize);
		}
		const bool bViewportOk = ViewportClient != nullptr && ViewportClient->Viewport != nullptr
			&& ViewportSize.X >= 320.0 && ViewportSize.Y >= 180.0;

		UWorld* World = GetWorld();
		SmokeMapName = World ? World->GetMapName() : FString();
		const FString WorldPath = World ? World->GetPathName() : FString();
		const bool bLevelLoaded = World != nullptr && World->HasBegunPlay() && World->GetAuthGameMode() == this && !SmokeMapName.IsEmpty();
		const bool bDirectorBuilt = Director != nullptr && Director->IsWorldBuilt();
		const bool bPlayerSpawned = PC != nullptr && Hero != nullptr && PC->GetPawn() == Hero;
		const FString PlayerClass = bPlayerSpawned ? Hero->GetClass()->GetName() : FString(TEXT("None"));
		const FVector HeroLoc = bPlayerSpawned ? Hero->GetActorLocation() : FVector::ZeroVector;
		const bool bHudLoaded = PC != nullptr && Cast<AThreeBodyHUD>(PC->GetHUD()) != nullptr;
		const FString HudClass = (PC && PC->GetHUD()) ? PC->GetHUD()->GetClass()->GetName() : FString(TEXT("None"));

		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] RHI_NAME=%s REAL_RHI=%d CAN_RENDER=%d"), *SmokeRhiName, bRealRhi ? 1 : 0, bCanRender ? 1 : 0);
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] VIEWPORT=%dx%d VIEWPORT_OK=%d"), static_cast<int32>(FMath::RoundToInt(ViewportSize.X)), static_cast<int32>(FMath::RoundToInt(ViewportSize.Y)), bViewportOk ? 1 : 0);
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] LEVEL=%s WORLD=%s LEVEL_LOADED=%d"), *SmokeMapName, *WorldPath, bLevelLoaded ? 1 : 0);
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] PLAYER_CLASS=%s PLAYER_SPAWNED=%d DIRECTOR_BUILT=%d HERO_LOC=(%.1f,%.1f,%.1f)"),
			*PlayerClass, bPlayerSpawned ? 1 : 0, bDirectorBuilt ? 1 : 0, HeroLoc.X, HeroLoc.Y, HeroLoc.Z);
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] HUD_CLASS=%s HUD_LOADED=%d"), *HudClass, bHudLoaded ? 1 : 0);

		if (!bRealRhi) { FinishSmokeTest(false, FString(TEXT("REAL_RHI"))); return; }
		if (!bViewportOk) { FinishSmokeTest(false, FString(TEXT("VIEWPORT"))); return; }
		if (!bLevelLoaded) { FinishSmokeTest(false, FString(TEXT("LEVEL_LOADED"))); return; }
		if (!bDirectorBuilt) { FinishSmokeTest(false, FString(TEXT("DIRECTOR_BUILT"))); return; }
		if (!bPlayerSpawned) { FinishSmokeTest(false, FString(TEXT("PLAYER_SPAWNED"))); return; }
		if (!bHudLoaded) { FinishSmokeTest(false, FString(TEXT("HUD_CLASS"))); return; }

		// 固定为默认第三人称出生视角（pitch -10°、朝向沿金线），避免鼠标捕获抖动让截图背离路线。
		if (PC)
		{
			PC->SetControlRotation(FRotator(-10.0f, GetSpawnYawDeg(0), 0.0f));
		}
		if (Hero)
		{
			Hero->SetActorRotation(FRotator(0.0f, GetSpawnYawDeg(0), 0.0f));
		}
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] VIEW_SETUP SPAWN_YAW=%.2f CTRL_YAW=%.2f ACTOR_YAW=%.2f"),
			GetSpawnYawDeg(0), PC ? PC->GetControlRotation().Yaw : 0.0f, Hero ? Hero->GetActorRotation().Yaw : 0.0f);
		SmokeStartLocation = HeroLoc;
		SmokeStage = 1;
		SmokeStageTime = 0.0f;
		SmokeStageWallStart = WallNow;
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] STAGE1_BEGIN MOVE_FRAMES=%d"), SmokeMoveFrames);
		return;
	}

	if (SmokeStage == 1)
	{
		if (Hero)
		{
			Hero->MoveForwardAxis(1.0f);
			if (SmokeMoveFrames == 0)
			{
				const FVector Pending = Hero->GetPendingMovementInputVector();
				UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] MOVE_INPUT PENDING=(%.3f,%.3f,%.3f) CTRL_YAW=%.2f ACTOR_YAW=%.2f"),
					Pending.X, Pending.Y, Pending.Z, PC ? PC->GetControlRotation().Yaw : 0.0f, Hero->GetActorRotation().Yaw);
			}
		}
		++SmokeMoveFrames;
		const double MoveWall = WallNow - SmokeStageWallStart;
		if (MoveWall < 1.0 || SmokeMoveFrames < 6) return;
		if (Hero)
		{
			Hero->MoveForwardAxis(0.0f);
		}
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] STAGE1_DONE MOVE_FRAMES=%d MOVE_WALL=%.2f"), SmokeMoveFrames, MoveWall);
		SmokeStage = 6;
		SmokeStageTime = 0.0f;
		SmokeStageWallStart = WallNow;
		return;
	}

	if (SmokeStage == 6)
	{
		if (WallNow - SmokeStageWallStart < 0.12) return;
		if (Hero)
		{
			const FVector EndLoc = Hero->GetActorLocation();
			SmokeMoveDeltaCm = static_cast<float>(FVector::Dist2D(SmokeStartLocation, EndLoc));
			const float SpeedCms = static_cast<float>(Hero->GetVelocity().Size2D());
			if (SmokeMoveDeltaCm < 50.0f)
			{
				UE_LOG(LogThreeBody, Error, TEXT("[ThreeBodySmoke] MOVE_CHECK=FAIL MOVE_DELTA_CM=%.1f SPEED_CMPS=%.1f"), SmokeMoveDeltaCm, SpeedCms);
				FinishSmokeTest(false, FString(TEXT("MOVE_DELTA")));
				return;
			}
			UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] MOVE_CHECK=PASS MOVE_DELTA_CM=%.1f SPEED_CMPS=%.1f START=(%.1f,%.1f) END=(%.1f,%.1f)"),
				SmokeMoveDeltaCm, SpeedCms, SmokeStartLocation.X, SmokeStartLocation.Y, EndLoc.X, EndLoc.Y);
			const FVector Vel = Hero->GetVelocity();
			UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] MOVE_VEL=(%.1f,%.1f,%.1f) ACTOR_YAW=%.2f"), Vel.X, Vel.Y, Vel.Z, Hero->GetActorRotation().Yaw);
		}
		else
		{
			FinishSmokeTest(false, FString(TEXT("HERO_LOST")));
			return;
		}
		SmokeStage = 2;
		SmokeStageTime = 0.0f;
		SmokeStageWallStart = WallNow;
		return;
	}

	if (SmokeStage == 2)
	{
		if (PC)
		{
			PC->SetControlRotation(FRotator(-10.0f, GetSpawnYawDeg(0), 0.0f));
		}
		if (WallNow - SmokeStageWallStart < 0.4) return;
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] VIEW_FINAL SPAWN_YAW=%.2f CTRL_YAW=%.2f ACTOR_YAW=%.2f"),
			GetSpawnYawDeg(0), PC ? PC->GetControlRotation().Yaw : 0.0f, Hero ? Hero->GetActorRotation().Yaw : 0.0f);
		// 普通截图保留 HUD（与正常游玩一致），确认真实 HUD 类加载并绘制。
		FScreenshotRequest::RequestScreenshot(SmokeShotPath, false, false, false, FIntRect(0, 0, 0, 0), true);
		UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] SHOT_REQUEST=%s"), *SmokeShotPath);
		SmokeStage = 3;
		SmokeStageTime = 0.0f;
		SmokeStageWallStart = WallNow;
		SmokeLastShotSize = 0;
		SmokeShotStableTime = 0.0f;
		SmokeShotLastWall = 0.0;
		return;
	}

	if (SmokeStage == 3)
	{
		const int64 RawSize = IFileManager::Get().FileSize(*SmokeShotPath);
		const int32 FileSize = RawSize > 0 ? static_cast<int32>(RawSize) : 0;
		if (FileSize >= 8192)
		{
			if (FileSize == SmokeLastShotSize)
			{
				if (SmokeShotLastWall > 0.0)
				{
					SmokeShotStableTime += static_cast<float>(WallNow - SmokeShotLastWall);
				}
				SmokeShotLastWall = WallNow;
			}
			else
			{
				SmokeLastShotSize = FileSize;
				SmokeShotStableTime = 0.0f;
				SmokeShotLastWall = WallNow;
				SmokeStageWallStart = WallNow;
			}
			if (SmokeShotStableTime >= 0.35f)
			{
				UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] SHOT_SAVED=%s SIZE=%d"), *SmokeShotPath, FileSize);
				UE_LOG(LogThreeBody, Log, TEXT("[ThreeBodySmoke] RESULT=PASS RHI=%s LEVEL=%s PLAYER_SPAWNED=1 MOVE_DELTA_CM=%.1f SHOT_SIZE=%d"),
					*SmokeRhiName, *SmokeMapName, SmokeMoveDeltaCm, FileSize);
				SmokeStage = 4;
				SmokeStageTime = 0.0f;
				SmokeStageWallStart = WallNow;
				SmokeExitCode = 0;
				return;
			}
		}
		else
		{
			if (FileSize != SmokeLastShotSize)
			{
				SmokeStageWallStart = WallNow;
			}
			SmokeLastShotSize = FileSize;
			SmokeShotStableTime = 0.0f;
			SmokeShotLastWall = WallNow;
		}
		// 截图渲染/回读可能卡顿较久；只在文件持续 30 秒没有新进展时判超时。
		if (WallNow - SmokeStageWallStart >= 30.0)
		{
			FinishSmokeTest(false, FString(TEXT("SCREENSHOT_TIMEOUT")));
		}
		return;
	}

	if (SmokeStage == 4)
	{
		if (WallNow - SmokeStageWallStart >= 0.6)
		{
			SmokeStage = 5;
			FPlatformMisc::RequestExitWithStatus(false, static_cast<uint8>(SmokeExitCode), TEXT("ThreeBodySmokeTest"));
		}
	}
}
