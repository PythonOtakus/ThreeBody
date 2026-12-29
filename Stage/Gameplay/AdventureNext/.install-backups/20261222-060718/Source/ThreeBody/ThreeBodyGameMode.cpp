#include "ThreeBodyGameMode.h"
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
#include "Camera/PlayerCameraManager.h"
#include "Components/CapsuleComponent.h"
#include "DynamicRHI.h"
#include "UnrealClient.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"

namespace
{
	FString RegionLetter(TCHAR C)
	{
		FString S;
		S.AppendChar(C);
		return S;
	}

	float PointToSegmentDist(const FVector& P, const FVector& A, const FVector& B)
	{
		const FVector AB = B - A;
		const float L2 = AB.SizeSquared();
		const float T = L2 > 1.0e-4f ? FMath::Clamp(static_cast<float>(FVector::DotProduct(P - A, AB)) / L2, 0.0f, 1.0f) : 0.0f;
		return FVector::Dist(P, A + AB * T);
	}

	/** 用 9 个采样点逼近摆球球心在前后两帧间对角色胶囊线段的连续扫掠距离（采样间距远小于球半径 + 胶囊半径）。 */
	float SweptBobDistance(const FVector& PrevBob, const FVector& CurrBob, const FVector& HeroA, const FVector& HeroB)
	{
		float Best = 1.0e9f;
		for (int32 I = 0; I <= 8; ++I)
		{
			const FVector P = FMath::Lerp(PrevBob, CurrBob, static_cast<float>(I) / 8.0f);
			Best = FMath::Min(Best, PointToSegmentDist(P, HeroA, HeroB));
		}
		return Best;
	}

	const TCHAR* GProphecyLines[6] = {
		TEXT("占卜一：乱纪元，四十一日。"),
		TEXT("占卜二：恒纪元，五日。"),
		TEXT("占卜三：乱纪元，二十三日。"),
		TEXT("占卜四：恒纪元，十八日。"),
		TEXT("占卜五：乱纪元，八日。"),
		TEXT("占卜六：长恒纪元，三年九个月——浸泡令下。")
	};

	// 同伴前景避让平滑状态（单一常驻 PIE 世界；切换世界/传送时清零，不改 GameMode 类布局）
	struct FCompanionAvoidCache
	{
		const UWorld* World = nullptr;
		FVector Offset[2] = { FVector::ZeroVector, FVector::ZeroVector };
	};
	FCompanionAvoidCache GCompanionAvoidCache;

	float AvoidSmoothStep(float A, float B, float X)
	{
		const float T = FMath::Clamp((X - A) / FMath::Max(1.0e-4f, B - A), 0.0f, 1.0f);
		return T * T * (3.0f - 2.0f * T);
	}
}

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

float AThreeBodyGameMode::GetSpawnYawDeg(int32 RegionIndex) const
{
	using namespace ThreeBodyWorldData;
	const int32 R = FMath::Clamp(RegionIndex, 0, NumRegions - 1);
	const float Sx = Spawns[R].X, Sz = Spawns[R].Z;
	const FRouteDef& Gold = Routes[0];
	int32 Best = 0;
	float BestD = 1.0e18f;
	for (int32 I = 0; I < Gold.NumPoints; ++I)
	{
		const FColoredPoint& P = RoutePoints[Gold.FirstPoint + I];
		const float D = (P.X - Sx) * (P.X - Sx) + (P.Z - Sz) * (P.Z - Sz);
		if (D < BestD) { BestD = D; Best = I; }
	}
	float Dx = 1.0f, Dz = -0.4f;
	if (Best < Gold.NumPoints - 1)
	{
		const FColoredPoint& A = RoutePoints[Gold.FirstPoint + Best];
		const FColoredPoint& B = RoutePoints[Gold.FirstPoint + Best + 1];
		Dx = B.X - A.X; Dz = B.Z - A.Z;
	}
	else
	{
		const FColoredPoint& A = RoutePoints[Gold.FirstPoint + Best - 1];
		const FColoredPoint& B = RoutePoints[Gold.FirstPoint + Best];
		Dx = B.X - A.X; Dz = B.Z - A.Z;
	}
	if (FMath::Abs(Dx) + FMath::Abs(Dz) < 0.001f) { Dx = 1.0f; Dz = -0.4f; }
	return FMath::RadiansToDegrees(FMath::Atan2(Dz, Dx));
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

void AThreeBodyGameMode::StartPlay()
{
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
	RationCount = 2;
	Warmth = 100.0f;
	Heat = 0.0f;
	Thaw = 0.0f;
	ProphecyStage = 0;
	PendulumHitCooldown = 1.5f;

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

	Sky = EThreeBodySky::Dusk;
	Director->ApplySky(Sky);
	Director->SetTransportRouteVisible(false);
	TeleportHeroToGround(Director->SpawnGroundCm(0), GetSpawnYawDeg(0));
	if (PC) PC->CloseMap();

	ThreeBodyBoxObs::EnsureWorld(GetWorld(), WenwangGroundCm, Director->SpawnGroundCm(0));

	SetToast(TEXT("朝歌之路 · 沿金线前往 B 枯树火场。M 地图 / T 天象 / V 飞行 / E 交互"), 6.0f);
	AddJournal(TEXT("A 灰白曙光：两串脚印伸向东北方的枯树，远处有雷声。"));
	AddJournal(TEXT("A 灰白曙光：周文王身旁立着半人高的五层流沙木箱，走近按 E 可逐步卸带开箱。"));
	UE_LOG(LogThreeBody, Log, TEXT("朝歌之路已启动：内容哈希 %s"), ExportContentSha256);
}

void AThreeBodyGameMode::SetToast(const FString& Text, float Seconds)
{
	ToastText = Text;
	ToastRemaining = Seconds;
}

void AThreeBodyGameMode::AddJournal(const FString& Line)
{
	Journal.Add(Line);
	if (Journal.Num() > 30) Journal.RemoveAt(0);
	UE_LOG(LogThreeBody, Log, TEXT("[日志] %s"), *Line);
}

FString AThreeBodyGameMode::GetJournalLine(int32 BackIndex) const
{
	const int32 Idx = Journal.Num() - 1 - BackIndex;
	return Journal.IsValidIndex(Idx) ? Journal[Idx] : FString();
}

FString AThreeBodyGameMode::GetSkyLabel() const
{
	return FString(ThreeBodyWorldData::Skies[FMath::Clamp(static_cast<int32>(Sky), 0, ThreeBodyWorldData::NumSkies - 1)].Label);
}

void AThreeBodyGameMode::SetSky(EThreeBodySky NewSky, bool bShowToast)
{
	const int32 Idx = FMath::Clamp(static_cast<int32>(NewSky), 0, static_cast<int32>(EThreeBodySky::Count) - 1);
	Sky = static_cast<EThreeBodySky>(Idx);
	if (Director) Director->ApplySky(Sky);
	if (bShowToast)
	{
		SetToast(FString::Printf(TEXT("天象 · %s"), *GetSkyLabel()), 2.8f);
	}
}

void AThreeBodyGameMode::CycleSky()
{
	const int32 Next = (static_cast<int32>(Sky) + 1) % static_cast<int32>(EThreeBodySky::Count);
	SetSky(static_cast<EThreeBodySky>(Next), true);
}

void AThreeBodyGameMode::ToggleHud()
{
	bHudHidden = !bHudHidden;
}

float AThreeBodyGameMode::GetPendulumPhase01() const
{
	const float Cycle = 2.0f * PI;
	const float Ph = FMath::Fmod(GameTime * ThreeBodyWorldData::PendulumOmega, Cycle);
	return (Ph < 0.0f ? Ph + Cycle : Ph) / Cycle;
}

float AThreeBodyGameMode::GetPendulumDanger01() const
{
	const float Angle = FMath::Abs(ThreeBody::PendulumAngle(GameTime));
	const float SafeAngle = ThreeBodyWorldData::PendulumAmplitude * 0.60f;
	return 1.0f - FMath::Clamp(Angle / SafeAngle, 0.0f, 1.0f);
}

float AThreeBodyGameMode::GetPendulumTimeToCenter() const
{
	const float Ph = FMath::Fmod(GameTime * ThreeBodyWorldData::PendulumOmega, PI);
	const float Rem = Ph < 0.0f ? Ph + PI : Ph;
	return (PI - Rem) / ThreeBodyWorldData::PendulumOmega;
}

FString AThreeBodyGameMode::GetObjectiveText() const
{
	// A 开场引导：仅在 A 区域、尚未与周文王同行且未开始 B 火场时提示木箱；文本随卸带/开箱/流沙/两次曙光逐阶段同步。
	if (!IsFireLit() && CurrentRegion <= 0 && !bCompanionsFollowing && FireState.StrikeCount == 0
		&& FireState.WoodCarried == 0)
	{
		const FString BoxObjective = ThreeBodyBoxObs::GetObjectiveText(GetWorld());
		if (!BoxObjective.IsEmpty()) return BoxObjective;
		return TEXT("A 灰白曙光：到周文王身旁的五层流沙木箱旁按 E，逐步卸带、开箱观察五层流沙。");
	}
	if (!IsFireLit())
	{
		if (FireState.WoodCarried < FFirePlayState::RequiredWood)
		{
			return FString::Printf(TEXT("B 枯树火场：在枯树下拾取 3 捆碎柴（%d/3，E），再到营火旁打火。"), FireState.WoodCarried);
		}
		if (FireState.IsStriking())
		{
			return TEXT("B 枯树火场：火星未落，稍候再擦火镰（E）。");
		}
		return FString::Printf(TEXT("B 枯树火场：到营火旁按 E 打火（前两次只溅火星，第 3 次点燃；已打火 %d/3）。"), FireState.StrikeCount);
	}
	if (!bShadeChallengePassed) return TEXT("C 缩影岩：烈日下按 E 蒙皮遮头，进入岩影并停留 2 秒完成换影。");
	if (ObserveCount < ThreeBodyWorldData::ObserveTarget) return FString::Printf(TEXT("E 双星台地：在观测石台旁按 E 并保持静止，完成两次观测（%d/2）。"), ObserveCount);
	if ((VisitedMask & (1 << 6)) == 0) return TEXT("F–G：观察同步巨摆并穿过摆阵，抵达 G 王宫洞门。");
	if (!bProphecyComplete) return FString::Printf(TEXT("G 王宫洞门：按 C 俯身靠近矮门，按 E 推进六段占卜验证（%d/6）。"), ProphecyStage);
	if (!bFollowerRevived) return FString::Printf(TEXT("H 干仓湖岸：搬卷入仓（%d/10），在湖边按 E 复苏追随者。"), DeliveredScrolls);
	return TEXT("首章完成 · 可自由探索、继续搬完十捆皮卷、切天象或飞行观景。");
}

// ============================================================================
// 主循环
// ============================================================================

void AThreeBodyGameMode::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bSmokeTestActive)
	{
		TickSmokeTest(DeltaSeconds);
	}
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero || !Director) return;

	GameTime += DeltaSeconds;
	if (ToastRemaining > 0.0f) ToastRemaining = FMath::Max(0.0f, ToastRemaining - DeltaSeconds);

	Director->UpdateVisuals(GameTime, DeltaSeconds, Sky, Hero->GetActorLocation(), Thaw);
	UpdateRegion(Hero);
	// 火场输入锁 / 火星与点燃过渡计时始终推进（即使飞行或切图），随后执行可选自检。
	TickFireSelfTest();
	UpdateFirePresentation(DeltaSeconds);
	{
		ThreeBodyBoxObs::FTickEvents BoxEvents;
		ThreeBodyBoxObs::TickWorld(GetWorld(), DeltaSeconds, BoxEvents);
		if (!BoxEvents.Journal.IsEmpty()) AddJournal(BoxEvents.Journal);
		if (!BoxEvents.Toast.IsEmpty()) SetToast(BoxEvents.Toast, BoxEvents.ToastSeconds);
	}

	if (Hero->IsFlying())
	{
		if (bObserving) { bObserving = false; ObserveTimer = 0.0f; }
		return;
	}

	UpdateObserving(DeltaSeconds, Hero);
	UpdateShadeAndHeat(DeltaSeconds, Hero);
	UpdateWarmth(DeltaSeconds, Hero);
	UpdatePendulumCollision(DeltaSeconds, Hero);
	UpdateCompanions(DeltaSeconds, Hero);
}

void AThreeBodyGameMode::UpdateRegion(AThreeBodyCharacter* Hero)
{
	using namespace ThreeBodyWorldData;
	const FVector Loc = Hero->GetActorLocation();
	const float X = Loc.X * 0.01f, Z = Loc.Y * 0.01f;
	int32 Best = -1;
	float BestD = 1.0e18f;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		const float Dx = X - Regions[I].X, Dz = Z - Regions[I].Z;
		const float D = FMath::Sqrt(Dx * Dx + Dz * Dz);
		if (D <= Regions[I].Radius && D < BestD) { BestD = D; Best = I; }
	}
	if (Best == CurrentRegion) return;
	CurrentRegion = Best;
	if (Best < 0) return;
	const int32 Bit = 1 << Best;
	if ((VisitedMask & Bit) != 0) return;
	VisitedMask |= Bit;
	const FString RegionId = RegionLetter(Regions[Best].Id);
	const FString Arrive = FString::Printf(TEXT("抵达 %s · %s"), *RegionId, Regions[Best].Name);
	AddJournal(FString::Printf(TEXT("%s：%s"), *RegionId, Regions[Best].Desc));
	SetToast(Arrive, 3.2f);

	if (Best == 2 && !bAutoHeatTriggered && !bShadeChallengePassed)
	{
		bAutoHeatTriggered = true;
		SetSky(EThreeBodySky::Heat, false);
		SetToast(TEXT("大太阳临空 · 热暴露上升：躲进缩影岩阴影，按 E 可蒙皮遮头。"), 4.8f);
	}
	else if (Best == 5)
	{
		SetToast(TEXT("巨摆外环 · 13 座同步，8 秒一轮；留意摆球节律，按巡道绕行更安全。"), 4.2f);
	}
	else if (Best == 6 && ProphecyStage == 0)
	{
		SetToast(TEXT("王宫洞门 · 按 C 俯身穿过矮门，走到暖光前按 E 占卜。"), 4.2f);
	}
	else if (Best == 7 && bProphecyComplete && !bFollowerRevived)
	{
		SetToast(TEXT("干仓湖岸 · 浸泡湖已解冻：搬卷入仓，并去湖边复苏追随者。"), 4.2f);
	}
}

void AThreeBodyGameMode::UpdateObserving(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	if (!bObserving) return;
	using namespace ThreeBodyWorldData;
	const FVector HeroLoc = Hero->GetActorLocation();
	const bool bTooFar = FVector::Dist2D(HeroLoc, Director->StarPlatformCenterCm()) > 1850.0f;
	// 0.45 秒停步缓冲：按下 E 后角色制动滑行不会被立刻判为“移动中断”；缓冲后速度阈值 1.6 m/s。
	const bool bMoving = ObserveTimer > 0.45f && Hero->GetVelocity().Size2D() > 160.0f;
	if (bTooFar || bMoving)
	{
		bObserving = false;
		ObserveTimer = 0.0f;
		SetToast(TEXT("观测中断：站在石台旁保持不动 2 秒。"), 2.8f);
		return;
	}
	ObserveTimer += DeltaSeconds;
	if (ObserveTimer < ObserveSeconds) return;
	ObserveTimer = 0.0f;
	bObserving = false;
	ObserveCount++;
	if (ObserveCount == 1)
	{
		AddJournal(TEXT("第一次观测：把固定星点刻进基线，两个亮盘的位置与先前不同。"));
		SetToast(TEXT("第一次观测完成 · 按 E 再观测一次，叠合两组记录。"), 4.0f);
	}
	else
	{
		ObserveCount = ObserveTarget;
		AddJournal(TEXT("两次观测叠合：固定星点重合，两个亮盘已经移位。短恒纪元开始。"));
		SetToast(TEXT("双星对齐完成 · 进入短恒纪元（仍可按 T 切换天象）"), 4.5f);
		SetSky(EThreeBodySky::Blue, false);
	}
}

bool AThreeBodyGameMode::ComputeShadeByRay(const AThreeBodyCharacter* Hero) const
{
	using namespace ThreeBodyWorldData;
	const int32 SkyIdx = FMath::Clamp(static_cast<int32>(Sky), 0, NumSkies - 1);
	const FSkyDef& S = Skies[SkyIdx];
	// 数据 sunDir=[x, yUp, zSouth] → UE (X=x, Y=zSouth, Z=yUp)
	const FVector ToSun = FVector(S.SunDirX, S.SunDirZ, S.SunDirY).GetSafeNormal();
	const FVector Feet = Hero->GetFeetLocation();
	const float Heights[3] = { 1.72f, 1.22f, 0.80f };
	int32 Blocked = 0;
	FCollisionQueryParams Params(FName(TEXT("ThreeBodyShadeRay")), false, Hero);
	for (int32 I = 0; I < 3; ++I)
	{
		const FVector Start = Feet + FVector(0.0f, 0.0f, Heights[I] * 100.0f);
		const FVector End = Start + ToSun * 65000.0f;
		FHitResult Hit;
		if (GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Params))
		{
			++Blocked;
		}
	}
	return Blocked >= 2;
}

void AThreeBodyGameMode::UpdateShadeAndHeat(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	ShadeSampleTimer += DeltaSeconds;
	if (ShadeSampleTimer >= 0.1f)
	{
		ShadeSampleTimer = FMath::Fmod(ShadeSampleTimer, 0.1f);
		const bool bNewShade = ComputeShadeByRay(Hero);
		if (bNewShade != bRawShade)
		{
			bRawShade = bNewShade;
			ShadePendingTimer = 0.0f;
		}
		else
		{
			ShadePendingTimer += 0.1f;
			if (bInShade != bRawShade && ShadePendingTimer >= 0.2f - 1.0e-4f)
			{
				bInShade = bRawShade;
				ShadePendingTimer = 0.0f;
			}
		}
	}

	if (Sky == EThreeBodySky::Heat)
	{
		if (bInShade)
		{
			Heat -= 16.0f * DeltaSeconds;
			ShadeHoldSeconds += DeltaSeconds;
			if (ShadeHoldSeconds >= 2.0f && !bShadeChallengePassed)
			{
				bShadeChallengePassed = true;
				AddJournal(TEXT("缩影岩的阴影里，热浪暂时退去。你学会了在太阳下换影。"));
				SetToast(TEXT("换影成功 · 热暴露开始下降。可按 T 或前往 E 双星台地。"), 4.0f);
			}
		}
		else
		{
			Heat += (bHeadCovered ? 3.0f : 10.0f) * DeltaSeconds;
			ShadeHoldSeconds = 0.0f;
		}
	}
	else
	{
		Heat -= 9.0f * DeltaSeconds;
		ShadeHoldSeconds = 0.0f;
	}
	Heat = FMath::Clamp(Heat, 0.0f, 100.0f);

	if (Heat >= 99.9f)
	{
		Heat = 35.0f;
		ShadeHoldSeconds = 0.0f;
		bObserving = false;
		const int32 R = FindNearestRegion(Hero->GetActorLocation());
		AddJournal(TEXT("热暴露达到 100：你脱力倒下，在最近安全点醒来。"));
		SetToast(TEXT("热暴露过度 · 已送回最近安全点"), 3.8f);
		TeleportHeroToGround(Director->SpawnGroundCm(R), GetSpawnYawDeg(R));
	}
}

void AThreeBodyGameMode::UpdateWarmth(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	using namespace ThreeBodyWorldData;
	const FVector HeroLoc = Hero->GetActorLocation();

	// A–B 枯树火场：B 火塘（索引 0）单独按“朝向 / 蹲下 / 背风”评估；其余 21 处已点燃火源沿用 +8.0/s。
	const FVector Fire0 = Director->FireLocationCm(0);
	bool bNearB = FVector::Dist2D(HeroLoc, Fire0) < 750.0f;
	bool bNearOtherLit = false;
	for (int32 I = 1; I < NumFires; ++I)
	{
		if (Director->IsFireLit(I) && FVector::Dist2D(HeroLoc, Director->FireLocationCm(I)) < 750.0f)
		{
			bNearOtherLit = true;
			break;
		}
	}
	// 回暖几何（朝向 / 背风）与档位评分：UnrealSharp 可用时交给纯 C# 规则，否则原生回退。
	const float HeroYawDeg = static_cast<float>(Hero->GetActorRotation().Yaw);
	const bool bCrouched = Hero->IsCrouchActive();
	FireWarmth = FireBridge.EvaluateWarmthAtHero(bNearB, IsFireLit(), bNearOtherLit, HeroLoc, Fire0, HeroYawDeg, bCrouched);

	// 环境基准速率（与旧版一致）：靠近已点燃火源时由火源回暖速率覆盖。
	float Rate = -0.25f;
	if (Sky == EThreeBodySky::Night) Rate = -1.2f;
	else if (Sky == EThreeBodySky::Heat) Rate = -0.10f;
	else if (Sky == EThreeBodySky::Blue) Rate = 0.15f;
	if (FireWarmth.RatePerSec > 0.05f) Rate = FireWarmth.RatePerSec;

	Warmth = FMath::Clamp(Warmth + Rate * DeltaSeconds, 0.0f, 100.0f);
	if (Warmth <= 0.01f)
	{
		if (RescueRemaining <= 0.0f) RescueRemaining = 6.0f;
		RescueRemaining -= DeltaSeconds;
		if (RescueRemaining <= 0.0f)
		{
			RescueRemaining = 0.0f;
			const int32 R = FindNearestRegion(Hero->GetActorLocation());
			Warmth = 45.0f;
			Heat = FMath::Max(0.0f, Heat - 30.0f);
			bObserving = false;
			AddJournal(TEXT("严寒夺走了最后一点体温……你在最近的安全点醒来。"));
			SetToast(TEXT("失温昏迷 6 秒 · 已在最近安全点苏醒"), 3.8f);
			TeleportHeroToGround(Director->SpawnGroundCm(R), GetSpawnYawDeg(R));
		}
	}
	else
	{
		RescueRemaining = 0.0f;
	}
}

void AThreeBodyGameMode::UseRation()
{
	if (RationCount <= 0)
	{
		SetToast(TEXT("随身鱼干已吃完。"), 2.4f);
		return;
	}
	if (Warmth >= 99.5f)
	{
		SetToast(TEXT("体温已满，无需进食。"), 2.2f);
		return;
	}
	RationCount--;
	Warmth = FMath::Min(100.0f, Warmth + 45.0f);
	SetToast(FString::Printf(TEXT("吃下随身鱼干：体温 +45（剩余 %d 份）"), RationCount), 2.8f);
}

// ============================================================================
// 巨摆连续扫掠碰撞（只对站在摆阵附近的角色检测；与视觉共用同一相位）
// ============================================================================

void AThreeBodyGameMode::UpdatePendulumCollision(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	if (PendulumHitCooldown > 0.0f) PendulumHitCooldown -= DeltaSeconds;
	if (PendulumStreakTimer > 0.0f)
	{
		PendulumStreakTimer -= DeltaSeconds;
		if (PendulumStreakTimer <= 0.0f) PendulumHitStreak = 0;
	}
	const FVector HeroLoc = Hero->GetActorLocation();
	const float Half = Hero->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const FVector HeroA = HeroLoc - FVector(0.0f, 0.0f, Half * 0.82f);
	const FVector HeroB = HeroLoc + FVector(0.0f, 0.0f, Half * 0.82f);
	for (int32 I = 0; I < ThreeBodyWorldData::NumPendulums; ++I)
	{
		if (FVector::DistSquared2D(HeroLoc, Director->PendulumPivotCm(I)) > 3800.0f * 3800.0f) continue;
		const FVector Prev = Director->PendulumPrevBobCm(I);
		const FVector Curr = Director->PendulumBobCm(I);
		const float Dist = SweptBobDistance(Prev, Curr, HeroA, HeroB);
		const float HitDist = Director->PendulumBobRadiusCm(I) + Hero->GetCapsuleComponent()->GetScaledCapsuleRadius() * 0.82f;
		if (Dist >= HitDist) continue;
		if (PendulumHitCooldown > 0.0f) break;

		PendulumHitCooldown = 1.15f;
		PendulumStreakTimer = 4.2f;
		PendulumHitStreak++;
		FVector Push = HeroLoc - Curr;
		Push.Z = 0.0f;
		if (Push.IsNearlyZero(1.0f)) Push = FVector(1.0f, 0.0f, 0.0f);
		Hero->ApplyKnockback(Push, 880.0f);
		Warmth = FMath::Max(0.0f, Warmth - 12.0f);
		AddJournal(TEXT("石球擦过身体：号子、绳响与摆锤同相，冲击尘浪把你推了回来。"));
		SetToast(TEXT("被巨摆击中！"), 2.4f);
		if (PendulumHitStreak >= 2)
		{
			PendulumHitStreak = 0;
			PendulumStreakTimer = 0.0f;
			PendulumHitCooldown = 1.8f;
			const int32 R = FindNearestRegion(HeroLoc);
			Warmth = FMath::Max(Warmth, 45.0f);
			Heat = FMath::Max(0.0f, Heat - 20.0f);
			AddJournal(TEXT("连续两次被摆锤击中：你被送回最近的安全凹室。"));
			SetToast(TEXT("连续被摆锤击中 · 已送回最近安全凹室"), 3.8f);
			TeleportHeroToGround(Director->SpawnGroundCm(R), GetSpawnYawDeg(R));
		}
		break;
	}
}

// ============================================================================
// 同伴跟随（周文王与尚未移至 H 的追随者）
// ============================================================================

void AThreeBodyGameMode::UpdateCompanions(float DeltaSeconds, AThreeBodyCharacter* Hero)
{
	if (!bCompanionsFollowing || !Director) return;
	UWorld* World = GetWorld();
	const FVector HeroLoc = Hero->GetActorLocation();
	const float Xm = HeroLoc.X * 0.01f, Zm = HeroLoc.Y * 0.01f;
	const FVector HeroGround(HeroLoc.X, HeroLoc.Y, ThreeBody::TerrainHeightM(Xm, Zm) * 100.0f);
	const float HeroYaw = Hero->GetActorRotation().Yaw;
	const FVector Fwd = FRotator(0.0f, HeroYaw, 0.0f).Vector();
	const FVector Right(-Fwd.Y, Fwd.X, 0.0f);

	// 取当前真实渲染镜头（含木箱近景机位），用于同伴贴近前景时柔和侧移避让
	FVector CamLoc = HeroLoc - Fwd * 700.0f + FVector(0.0f, 0.0f, 150.0f);
	FVector CamFwd = Fwd;
	float HalfFovRad = FMath::DegreesToRadians(27.5f);
	if (World)
	{
		if (APlayerController* PC = World->GetFirstPlayerController())
		{
			if (PC->PlayerCameraManager)
			{
				CamLoc = PC->PlayerCameraManager->GetCameraLocation();
				CamFwd = FRotator(0.0f, PC->PlayerCameraManager->GetCameraRotation().Yaw, 0.0f).Vector();
				HalfFovRad = FMath::DegreesToRadians(FMath::Clamp(PC->PlayerCameraManager->GetFOVAngle(), 30.0f, 100.0f) * 0.5f);
			}
		}
	}
	const FVector CamRight(-CamFwd.Y, CamFwd.X, 0.0f);
	if (GCompanionAvoidCache.World != World)
	{
		GCompanionAvoidCache.World = World;
		GCompanionAvoidCache.Offset[0] = FVector::ZeroVector;
		GCompanionAvoidCache.Offset[1] = FVector::ZeroVector;
	}

	auto FollowOne = [&](FVector& State, EThreeBodyFigure Which, int32 AvoidSlot, float BackCm, float SideCm, float SpeedCms, float MinDistCm, float WarpDistCm, float PreferredSide)
	{
		const FVector Target = HeroGround - Fwd * BackCm + Right * SideCm;
		const FVector2D Cur(State.X, State.Y);
		const FVector2D Tgt(Target.X, Target.Y);
		const FVector2D Delta = Tgt - Cur;
		const float Dist = Delta.Size();
		if (Dist > 1.0f)
		{
			if (Dist > WarpDistCm)
			{
				double Tx = Tgt.X * 0.01, Tz = Tgt.Y * 0.01;
				float G = ThreeBody::TerrainHeightM(static_cast<float>(Tx), static_cast<float>(Tz));
				if (ThreeBody::WalkableMeters(static_cast<float>(Tx), static_cast<float>(Tz), G))
				{
					State = FVector(Tgt.X, Tgt.Y, G * 100.0f);
				}
			}
			else if (Dist > MinDistCm)
			{
				const FVector2D Dir = Delta / Dist;
				const float Step = FMath::Min(Dist - MinDistCm, SpeedCms * DeltaSeconds);
				const FVector2D Next = Cur + Dir * Step;
				const float Nx = static_cast<float>(Next.X * 0.01), Nz = static_cast<float>(Next.Y * 0.01);
				const float G = ThreeBody::TerrainHeightM(Nx, Nz);
				if (ThreeBody::WalkableMeters(Nx, Nz, G))
				{
					State = FVector(Next.X, Next.Y, G * 100.0f);
				}
			}
		}
		const float Facing = (Dist > 10.0f) ? FMath::RadiansToDegrees(FMath::Atan2(static_cast<float>(Delta.Y), static_cast<float>(Delta.X))) : HeroYaw;

		// 前景避让：仅当同伴落在镜头前近景扇形内时，沿镜头横向平滑让到画外；威胁消失后平滑归位。
		const FVector D2D(State.X - CamLoc.X, State.Y - CamLoc.Y, 0.0f);
		const float Along = static_cast<float>(FVector::DotProduct(D2D, CamFwd));
		const float Lateral = static_cast<float>(FVector::DotProduct(D2D, CamRight));
		const float AbsLat = FMath::Abs(Lateral);
		const float FrontW = AvoidSmoothStep(-35.0f, 55.0f, Along) * (1.0f - AvoidSmoothStep(300.0f, 680.0f, Along));
		const float FrustumHalf = FMath::Max(55.0f, Along * FMath::Tan(HalfFovRad));
		const float TargetLat = FMath::Clamp(FrustumHalf * 1.30f + 85.0f, 200.0f, 520.0f);
		const float SideW = 1.0f - AvoidSmoothStep(TargetLat * 0.72f, TargetLat * 1.02f, AbsLat);
		const float Weight = FrontW * SideW;
		const float SideSign = (AbsLat > 18.0f) ? ((Lateral >= 0.0f) ? 1.0f : -1.0f) : PreferredSide;
		const float Push = FMath::Max(0.0f, TargetLat - AbsLat) * SideSign;
		const FVector WantOffset = CamRight * (Push * Weight);
		FVector& CurOffset = GCompanionAvoidCache.Offset[AvoidSlot];
		CurOffset = FMath::VInterpTo(CurOffset, WantOffset, DeltaSeconds, 6.2f);
		if (WantOffset.IsNearlyZero() && CurOffset.SizeSquared() < 1.0f) CurOffset = FVector::ZeroVector;

		FVector PlaceLoc = State;
		if (!CurOffset.IsNearlyZero())
		{
			bool bPlaced = false;
			const float TryScales[5] = { 1.0f, 0.80f, 0.60f, 0.40f, 0.20f };
			for (int32 K = 0; K < 5; ++K)
			{
				const FVector Cand = State + CurOffset * TryScales[K];
				const float Cx = static_cast<float>(Cand.X * 0.01), Cz = static_cast<float>(Cand.Y * 0.01);
				const float Cg = ThreeBody::TerrainHeightM(Cx, Cz);
				if (ThreeBody::WalkableMeters(Cx, Cz, Cg))
				{
					PlaceLoc = FVector(Cand.X, Cand.Y, Cg * 100.0f);
					bPlaced = true;
					break;
				}
			}
			if (!bPlaced) PlaceLoc = State;
		}
		Director->PlaceFigure(Which, PlaceLoc, Facing);
	};

	// MinDist 仅作队位停靠容差；不再用 4m+ 大死区，避免同伴停在主角身旁重叠或落后数米不动。
	FollowOne(WenwangGroundCm, EThreeBodyFigure::Wenwang, 0, 430.0f, 120.0f, 440.0f, 50.0f, 4200.0f, 1.0f);
	if (!bFollowerAtH)
	{
		FollowOne(FollowerGroundCm, EThreeBodyFigure::Follower, 1, 620.0f, -120.0f, 435.0f, 70.0f, 4600.0f, -1.0f);
	}
}

void AThreeBodyGameMode::PlaceCompanionsNearHero(const FVector& HeroGroundCm, float HeroYawDeg)
{
	if (GCompanionAvoidCache.World == GetWorld())
	{
		GCompanionAvoidCache.Offset[0] = FVector::ZeroVector;
		GCompanionAvoidCache.Offset[1] = FVector::ZeroVector;
	}
	if (!Director || !bCompanionsFollowing) return;
	const float YawRad = FMath::DegreesToRadians(HeroYawDeg);
	const FVector Fwd(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0f);
	const FVector Right(-Fwd.Y, Fwd.X, 0.0f);

	auto PlaceOne = [&](FVector& State, EThreeBodyFigure Which, float BackCm, float SideCm)
	{
		FVector Target = HeroGroundCm - Fwd * BackCm + Right * SideCm;
		float X = static_cast<float>(Target.X * 0.01), Z = static_cast<float>(Target.Y * 0.01);
		float G = ThreeBody::TerrainHeightM(X, Z);
		if (!ThreeBody::WalkableMeters(X, Z, G))
		{
			Target = HeroGroundCm - Fwd * (BackCm * 0.45f);
			X = static_cast<float>(Target.X * 0.01); Z = static_cast<float>(Target.Y * 0.01);
			G = ThreeBody::TerrainHeightM(X, Z);
		}
		State = FVector(Target.X, Target.Y, G * 100.0f);
		Director->PlaceFigure(Which, State, HeroYawDeg);
	};
	PlaceOne(WenwangGroundCm, EThreeBodyFigure::Wenwang, 440.0f, 120.0f);
	if (!bFollowerAtH)
	{
		PlaceOne(FollowerGroundCm, EThreeBodyFigure::Follower, 640.0f, -120.0f);
	}
}

int32 AThreeBodyGameMode::FindNearestRegion(const FVector& WorldCm) const
{
	using namespace ThreeBodyWorldData;
	const float X = WorldCm.X * 0.01f, Z = WorldCm.Y * 0.01f;
	int32 Best = 0;
	float BestD = 1.0e18f;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		const float Dx = X - Spawns[I].X, Dz = Z - Spawns[I].Z;
		const float D = Dx * Dx + Dz * Dz;
		if (D < BestD) { BestD = D; Best = I; }
	}
	return Best;
}

void AThreeBodyGameMode::TeleportHeroToGround(const FVector& GroundCm, float YawDeg)
{
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero) return;
	// 传送只解除火镰输入锁并清掉在途火星，不清打火进度、不熄已点燃的火（防软锁 / 防状态倒退）。
	ResetFireTransientOnTeleport();
	// 若正处于木箱近景镜头，先无混合回收到角色镜头并恢复角色显示，再执行传送与新朝向。
	ThreeBodyBoxObs::NotifyTeleport(GetWorld());
	bObserving = false;
	ObserveTimer = 0.0f;
	ShadePendingTimer = 0.0f;
	PendulumHitStreak = 0;
	PendulumStreakTimer = 0.0f;
	PendulumHitCooldown = 1.4f;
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
	SetToast(FString::Printf(TEXT("抵达 %s · %s"), *RegionId, Regions[RegionIndex].Name), 3.0f);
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
	if (Hero->IsFlying())
	{
		OutPrompt = TEXT("飞行观景中 · 按 V 返回角色");
		return false;
	}
	if (bObserving)
	{
		OutPrompt = TEXT("观测中… 保持站立");
		return false;
	}
	const FVector HeroLoc = Hero->GetActorLocation();

	// 1) 王宫洞门：仅在矮门局部区域（外法线 0.30–2.30 m，横向 ±2.2 m）
	{
		float Forward = 0.0f, Lateral = 0.0f;
		Director->PortalLocalMeters(HeroLoc, Forward, Lateral);
		const float FeetY = Hero->GetFeetLocation().Z;
		if (FMath::Abs(Lateral) < 2.2f && Forward > 0.30f && Forward < 2.30f && FMath::Abs(FeetY - PyramidGround * 100.0f) < 900.0f)
		{
			OutKind = EThreeBodyInteract::OpenPortal;
			if (!Hero->IsCrouchActive())
			{
				OutPrompt = TEXT("王宫矮门 · 按 C 俯身，再按 E 进入");
			}
			else if (ProphecyStage < 6)
			{
				OutPrompt = FString::Printf(TEXT("俯身进入洞门 · 占卜验证 %d/6（E）"), ProphecyStage + 1);
			}
			else
			{
				OutPrompt = TEXT("回望洞门内的火光（E）");
			}
			return true;
		}
	}

	// 2) E 双星观测
	if (ObserveCount < ObserveTarget && FVector::Dist2D(HeroLoc, Director->StarPlatformCenterCm()) < 1750.0f)
	{
		OutKind = EThreeBodyInteract::ObserveStars;
		OutPrompt = (ObserveCount == 0) ? TEXT("观测双星 · 第一次（E）") : TEXT("观测双星 · 第二次（E）");
		return true;
	}

	// 3) H 干仓：御下皮卷 / 搬起皮卷
	const FVector PlazaCenter(512.0f * 100.0f, -272.0f * 100.0f, 0.0f);
	if (bCarryingScroll && FVector::Dist2D(HeroLoc, PlazaCenter) < 720.0f)
	{
		OutKind = EThreeBodyInteract::DeliverScroll;
		OutPrompt = TEXT("把皮卷卸入干仓广场（E）");
		return true;
	}
	if (!bCarryingScroll)
	{
		int32 Best = -1;
		float BestD = 350.0f;
		for (int32 I = 0; I < NumScrollPickups; ++I)
		{
			if (ScrollTaken.IsValidIndex(I) && ScrollTaken[I]) continue;
			const float D = FVector::Dist2D(HeroLoc, Director->PickupGroundCm(true, I));
			if (D < BestD) { BestD = D; Best = I; }
		}
		if (Best >= 0)
		{
			OutKind = EThreeBodyInteract::PickScroll;
			OutIndex = Best;
			OutPrompt = TEXT("搬起皮卷（E）");
			return true;
		}
	}

	// 4) H 湖岸：复苏追随者（占卜完成且湖面解冻后）
	if (bProphecyComplete && !bFollowerRevived && FVector::Dist2D(HeroLoc, Director->FollowerHGroundCm()) < 560.0f)
	{
		OutKind = EThreeBodyInteract::ReviveFollower;
		OutPrompt = TEXT("复苏浸泡湖岸的追随者（E）");
		return true;
	}

	// 5a) A 周文王身旁的五层流沙木箱：靠近箱体且明显比周文王更近时优先；站在周文王前仍触发原对话/同行。
	{
		const float WenwangDist = FVector::Dist2D(HeroLoc, Director->FigureGroundCm(EThreeBodyFigure::Wenwang));
		const float BoxDist = ThreeBodyBoxObs::DistToBoxCm(GetWorld(), HeroLoc);
		if (ThreeBodyBoxObs::IsBoxBuilt(GetWorld()) && BoxDist < ThreeBodyBoxObs::InteractRadiusCm && BoxDist + 28.0f < WenwangDist)
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyBoxObs::BoxInteractIndex;
			OutPrompt = ThreeBodyBoxObs::GetPrompt(GetWorld());
			return true;
		}
	}

	// 6) B 拾柴
	{
		int32 Best = -1;
		float BestD = 330.0f;
		for (int32 I = 0; I < NumWoodPickups; ++I)
		{
			if (WoodTaken.IsValidIndex(I) && WoodTaken[I]) continue;
			const float D = FVector::Dist2D(HeroLoc, Director->PickupGroundCm(false, I));
			if (D < BestD) { BestD = D; Best = I; }
		}
		if (Best >= 0)
		{
			OutKind = EThreeBodyInteract::PickWood;
			OutIndex = Best;
			OutPrompt = TEXT("拾取碎柴（E）");
			return true;
		}
	}

	// 7) B 营火（数据索引 0，初始未点燃）：三次打火流程；点燃后不再出现打火交互，杜绝重复触发。
	if (!IsFireLit() && FVector::Dist2D(HeroLoc, Director->FireLocationCm(0)) < 580.0f)
	{
		OutKind = EThreeBodyInteract::IgniteCampfire;
		OutIndex = 0;
		if (FireState.IsStriking())
		{
			OutPrompt = (FireState.StrikeCount >= 2)
				? TEXT("火星未落… 稍候再打第 3 次火（E）")
				: FString::Printf(TEXT("火星未落… 稍候再打第 %d 次火（E）"), FireState.StrikeCount + 1);
		}
		else if (FireState.WoodCarried >= FFirePlayState::RequiredWood)
		{
			const int32 NextStrike = FireState.StrikeCount + 1;
			OutPrompt = (NextStrike >= FFirePlayState::StrikesToIgnite)
				? TEXT("火镰第 3 次打火 · 点燃引火物（E）")
				: FString::Printf(TEXT("火镰第 %d 次打火 · 只溅火星（E）"), FMath::Clamp(NextStrike, 1, FFirePlayState::StrikesToIgnite));
		}
		else
		{
			OutPrompt = FString::Printf(TEXT("营火需要 3 捆碎柴（当前 %d/3）"), FireState.WoodCarried);
		}
		return true;
	}

	// 8) C 缩影岩：蒙皮遮头
	if (FVector::Dist2D(HeroLoc, FVector(-298.5f * 100.0f, 149.0f * 100.0f, 0.0f)) < 3400.0f)
	{
		OutKind = EThreeBodyInteract::ToggleHeadCover;
		OutPrompt = bHeadCovered ? TEXT("放下蒙皮遮头（E）") : TEXT("蒙皮遮头，减缓烈日灼晒（E）");
		return true;
	}

	// 9) 周文王：对话 / 同行（兜底优先级）。同伴同行时会贴近主角；放到所有具体交互之后，
	//    避免在 B 拾柴/营火与 C 遮头旁被周文王对话抢占 E 键。
	if (FVector::Dist2D(HeroLoc, Director->FigureGroundCm(EThreeBodyFigure::Wenwang)) < 650.0f)
	{
		OutKind = EThreeBodyInteract::TalkWenwang;
		OutIndex = -1;
		OutPrompt = bCompanionsFollowing ? TEXT("与周文王交谈（E）") : TEXT("与周文王交谈并同行（E）");
		return true;
	}
	return false;
}

FString AThreeBodyGameMode::GetInteractPrompt() const
{
	EThreeBodyInteract Kind;
	int32 Index;
	FString Prompt;
	FindInteractContext(Kind, Index, Prompt);
	return Prompt;
}

void AThreeBodyGameMode::AdvanceProphecy()
{
	if (ProphecyStage >= 6)
	{
		SetToast(TEXT("占卜已验证：长恒纪元三年九个月；浸泡令已下。前往 H 湖岸。"), 4.2f);
		return;
	}
	const FString Line = FString::Printf(TEXT("纣王案前 · %s"), GProphecyLines[ProphecyStage]);
	ProphecyStage++;
	AddJournal(Line);
	SetToast(Line, 5.0f);
	if (ProphecyStage >= 6)
	{
		bProphecyComplete = true;
		Thaw = 1.0f;
		AddJournal(TEXT("六段预测全部印证：浸泡令下，浸泡湖解冻，干仓坡道挤满人。"));
		SetSky(EThreeBodySky::Blue, false);
		SetToast(TEXT("占卜验证完成 · 浸泡湖解冻，前往 H 干仓湖岸复苏追随者。"), 5.2f);
		MoveFollowerToH();
	}
}

void AThreeBodyGameMode::MoveFollowerToH()
{
	if (!Director) return;
	FollowerGroundCm = Director->FollowerHGroundCm();
	Director->PlaceFigure(EThreeBodyFigure::Follower, FollowerGroundCm, -115.0f);
	bFollowerAtH = true;
}

void AThreeBodyGameMode::TriggerEnding()
{
	bEndingSeen = true;
	AddJournal(TEXT("你扶起追随者。八夜之后，三颗飞星挂在没有日出的天空。"));
	AddJournal(TEXT("第 137 号文明的长夜，将持续四十八年。"));
	SetSky(EThreeBodySky::Night, false);
	SetToast(TEXT("追随者已复苏 · 长夜降临（第 137 号文明，四十八年）"), 6.0f);
}

void AThreeBodyGameMode::Interact()
{
	using namespace ThreeBodyWorldData;
	AThreeBodyCharacter* Hero = GetHero();
	if (!Hero || !Director) return;
	if (Hero->IsFlying())
	{
		SetToast(TEXT("飞行观景中：按 V 返回角色后再交互。"), 2.4f);
		return;
	}
	if (bObserving)
	{
		SetToast(TEXT("观测中… 保持站立。"), 1.4f);
		return;
	}
	EThreeBodyInteract Kind = EThreeBodyInteract::None;
	int32 Index = -1;
	FString Prompt;
	if (!FindInteractContext(Kind, Index, Prompt))
	{
		SetToast(TEXT("附近没有可交互的目标。"), 1.6f);
		return;
	}

	switch (Kind)
	{
	case EThreeBodyInteract::PickWood:
		if (WoodTaken.IsValidIndex(Index) && !WoodTaken[Index] && FireState.WoodCarried < FFirePlayState::RequiredWood)
		{
			WoodTaken[Index] = true;
			FireBridge.AddWood(FireState, 1);
			Director->SetPickupVisible(false, Index, false);
			SetToast(FString::Printf(TEXT("拾取碎柴 %d / 3"), FireState.WoodCarried), 2.4f);
			if (FireState.WoodCarried >= FFirePlayState::RequiredWood) AddJournal(TEXT("三捆碎柴已在手：回到营火旁按 E 打火（前两次只溅火星，第三次点燃）。"));
		}
		break;

	case EThreeBodyInteract::IgniteCampfire:
	{
		// 防重复：已点燃或非 0 号火塘直接忽略；输入锁内连按只给短提示，不推进次数。
		if (IsFireLit() || Index != 0) break;
		if (FireState.IsStriking())
		{
			SetToast(TEXT("火镰刚擦过，等火星落下再打下一次。"), 1.4f);
			break;
		}
		float WarmthBonus = 0.0f;
		const EFireStrikeOutcome Outcome = FireBridge.TryStrike(FireState, &WarmthBonus);
		if (Outcome == EFireStrikeOutcome::Ignored) break;
		if (Outcome == EFireStrikeOutcome::NeedMoreWood)
		{
			SetToast(TEXT("碎柴不足：在火场周围拾取 3 捆碎柴。"), 2.6f);
			break;
		}

		// 每次有效打火都迸出短促火星：第 1、2 次是一小簇火星，第 3 次是更密火星 + 点燃辉光。
		if (FireFX && Director)
		{
			const FVector SparkOrigin = Director->FireLocationCm(0) + FVector(0.0f, 0.0f, 48.0f);
			if (Outcome == EFireStrikeOutcome::SparkOnly) FireFX->TriggerSparks(SparkOrigin, FireState.StrikeCount, 1.0f);
			else FireFX->TriggerIgnition(SparkOrigin, 1.0f);
		}

		if (Outcome == EFireStrikeOutcome::SparkOnly)
		{
			if (FireState.StrikeCount <= 1)
			{
				SetToast(TEXT("火镰第 1 次打火：只迸出几粒火星，引火物没着（再按 E 打一次）"), 3.2f);
				AddJournal(TEXT("B 枯树火场：第一次打火只溅火星，枯枝受了潮。"));
			}
			else
			{
				SetToast(TEXT("火镰第 2 次打火：火星一闪即灭——只差最后一次！"), 3.2f);
				AddJournal(TEXT("B 枯树火场：第二次打火仍只溅火星，掌心已攥紧火镰。"));
			}
		}
		else if (Outcome == EFireStrikeOutcome::Ignited)
		{
			Director->SetFireLit(0, true);
			Warmth = FMath::Min(100.0f, Warmth + WarmthBonus);
			AddJournal(TEXT("枯树下的营火重新燃起，暖意驱散了寒气。周文王摊开皮卷。"));
			SetToast(TEXT("第 3 次打火点燃引火物！转身背火、按 C 蹲下或到背风侧（火堆东南）回暖更快"), 5.2f);
		}
		break;
	}

	case EThreeBodyInteract::TalkWenwang:
		if (Index == ThreeBodyBoxObs::BoxInteractIndex)
		{
			const ThreeBodyBoxObs::FAction BoxAction = ThreeBodyBoxObs::Press(GetWorld());
			if (!BoxAction.Journal.IsEmpty()) AddJournal(BoxAction.Journal);
			if (!BoxAction.Toast.IsEmpty()) SetToast(BoxAction.Toast, BoxAction.ToastSeconds);
		}
		else if (!bCompanionsFollowing)
		{
			bCompanionsFollowing = true;
			SetToast(TEXT("周文王与追随者开始同行。"), 3.2f);
			AddJournal(TEXT("周文王合上五层沙漏：『先学会躲开太阳，再谈朝歌。』"));
		}
		else
		{
			static const TCHAR* TalkLines[4] = {
				TEXT("周文王：『沙漏每翻一次八小时，三次为一天。别把太阳当成方位。』"),
				TEXT("追随者：『低岩只遮得住一面。太阳爬过岩顶前，先选好新的影子。』"),
				TEXT("周文王：『巨摆八秒一轮，四秒一隙。号子、绳响和摆锤回程共用相位。』"),
				TEXT("周文王：『把两次观测叠在同一块石刻基线上，再看两个亮盘。』")
			};
			const FString Line = TalkLines[DialogueCursor % 4];
			DialogueCursor++;
			AddJournal(Line);
			SetToast(Line, 4.2f);
		}
		break;

	case EThreeBodyInteract::ToggleHeadCover:
	{
		const bool bNew = !bHeadCovered;
		bHeadCovered = bNew;
		Hero->SetHeadCovered(bNew);
		SetToast(bNew ? TEXT("已用蒙皮遮头：烈日下热暴露 +3/s（阴影中仍会下降）") : TEXT("已放下蒙皮：烈日下热暴露 +10/s"), 2.8f);
		break;
	}

	case EThreeBodyInteract::ObserveStars:
		bObserving = true;
		ObserveTimer = 0.0f;
		SetToast(TEXT("观测中… 保持站立 2 秒（移动会中断）"), 1.8f);
		break;

	case EThreeBodyInteract::OpenPortal:
		if (!Hero->IsCrouchActive())
		{
			SetToast(TEXT("门楣太低：按 C 俯身（蹲伏）后再按 E。"), 3.0f);
		}
		else
		{
			AdvanceProphecy();
		}
		break;

	case EThreeBodyInteract::PickScroll:
		if (ScrollTaken.IsValidIndex(Index) && !ScrollTaken[Index])
		{
			ScrollTaken[Index] = true;
			bCarryingScroll = true;
			Hero->SetCarryingScroll(true);
			Director->SetPickupVisible(true, Index, false);
			SetToast(TEXT("搬起皮卷：移动速度 ×0.86，送往干仓圆形广场。"), 3.2f);
		}
		break;

	case EThreeBodyInteract::DeliverScroll:
		if (bCarryingScroll)
		{
			bCarryingScroll = false;
			Hero->SetCarryingScroll(false);
			DeliveredScrolls++;
			if (!bTransportUnlocked)
			{
				bTransportUnlocked = true;
				Director->SetTransportRouteVisible(true);
				AddJournal(TEXT("第一车皮卷入仓：推开石阶顶端的坍石，H ↔ F 运卷道开启。"));
				SetToast(TEXT("皮卷已入仓 · 解锁 H↔F 运卷道（地图白点线）"), 4.2f);
			}
			else
			{
				SetToast(FString::Printf(TEXT("皮卷已入仓（%d / %d）"), DeliveredScrolls, ScrollTarget), 2.6f);
				if (DeliveredScrolls >= ScrollTarget) AddJournal(TEXT("十捆皮卷全部入仓，追随者一路看着你搬完最后一捆。"));
			}
		}
		break;

	case EThreeBodyInteract::ReviveFollower:
		if (!bFollowerRevived)
		{
			bFollowerRevived = true;
			TriggerEnding();
		}
		break;

	default:
		break;
	}
}

// ============================================================================
// A–B 枯树火场：HUD 提示、瞬态过渡与验收入口（Fire 分工新增）
// ============================================================================

FString AThreeBodyGameMode::GetFireWarmthTip() const
{
	const FFireWarmthBreakdown& B = FireWarmth;
	if (B.RatePerSec <= 0.05f) return FString();
	if (B.Tier == EFireWarmthTier::OtherFire)
	{
		return FString::Printf(TEXT("其他火源旁：%s"), *DescribeFireWarmthRate(B.RatePerSec));
	}
	FString State = FString::Printf(TEXT("%s %s · 背火:%s 蹲下:%s 背风:%s"),
		*DescribeFireWarmthTier(B.Tier), *DescribeFireWarmthRate(B.RatePerSec),
		B.bBackToFire ? TEXT("是") : TEXT("否"),
		B.bCrouched ? TEXT("是") : TEXT("否"),
		B.bLeeward ? TEXT("是") : TEXT("否"));
	TArray<FString> Next;
	if (!B.bBackToFire) Next.Add(TEXT("挪步转身背对火堆"));
	if (!B.bCrouched) Next.Add(TEXT("按 C 蹲下"));
	if (!B.bLeeward) Next.Add(TEXT("移到火堆东南侧（背风）"));
	if (Next.Num() > 0) State += TEXT(" · 可再加速：") + FString::Join(Next, TEXT(" / "));
	return State;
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
	if (FireFX) FireFX->StopAll();
}

void AThreeBodyGameMode::TickFireSelfTest()
{
	if (!bFireSelfTestActive || bSmokeTestActive || bFireSelfTestDone) return;
	FireSelfTestTime += FMath::Min(GameTime > 0.0f ? GetWorld()->GetDeltaSeconds() : 0.0f, 0.1f);
	if (FireSelfTestTime < 0.25f) return; // 等待 EndPlay / 角色 / 导演首帧稳定
	bFireSelfTestDone = true;

	FString Report;
	bool bOk = RunFireLogicSelfTests(Report);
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
	FireState.Tick(FFirePlayState::StrikeLockSeconds + 0.05f);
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
	const FVector2D Wind = FireWindDir2D(); // 风吹向：东南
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
	Warmth = 40.0f;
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
	Warmth = 50.0f;
	{
		const FVector OtherFireLoc = Director->FireLocationCm(3);
		TeleportHeroToGround(FVector(OtherFireLoc.X + 150.0f, OtherFireLoc.Y, OtherFireLoc.Z), 180.0f);
	}
	UpdateWarmth(0.0f, Hero);
	const FFireWarmthBreakdown OtherB = FireWarmth;
	Check(TEXT("runtime.other_fire_legacy_rate"),
		OtherB.Tier == EFireWarmthTier::OtherFire && FMath::IsNearlyEqual(OtherB.RatePerSec, FFirePlayState::OtherFireRate, 0.02f),
		FString::Printf(TEXT("tier=%s rate=%.2f"), *DescribeFireWarmthTier(OtherB.Tier), OtherB.RatePerSec));

	// 12) 规则后端：检测到托管桥接类时，末次真实规则调用必须由 C# 完成且确有托管调用；未启用 UnrealSharp 时允许纯 C++ 回退。
	//    （不要求全程 fallbackCalls==0，避免启动早期类尚未加载或人工热重载期间的一次回退误判。）
	const bool bManagedExpected = FireBridge.IsManagedClassPresent();
	Check(TEXT("runtime.fire_backend"),
		bManagedExpected ? (FireBridge.IsManagedActive() && FireBridge.GetManagedCallCount() > 0) : true,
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
