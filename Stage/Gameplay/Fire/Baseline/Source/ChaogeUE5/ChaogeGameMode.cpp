#include "ChaogeGameMode.h"
#include "ChaogeCharacter.h"
#include "ChaogeWorldDirector.h"
#include "ChaogePlayerController.h"
#include "ChaogeHUD.h"
#include "ChaogeMath.h"
#include "ChaogeUE5.h"

#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/PlayerStart.h"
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
}

AChaogeGameMode::AChaogeGameMode()
{
	PrimaryActorTick.bCanEverTick = true;
	DefaultPawnClass = AChaogeCharacter::StaticClass();
	PlayerControllerClass = AChaogePlayerController::StaticClass();
	HUDClass = AChaogeHUD::StaticClass();
}

AChaogePlayerController* AChaogeGameMode::GetPC() const
{
	UWorld* W = GetWorld();
	return W ? Cast<AChaogePlayerController>(W->GetFirstPlayerController()) : nullptr;
}

AChaogeCharacter* AChaogeGameMode::GetHero() const
{
	AChaogePlayerController* PC = GetPC();
	return PC ? Cast<AChaogeCharacter>(PC->GetPawn()) : nullptr;
}

float AChaogeGameMode::GetSpawnYawDeg(int32 RegionIndex) const
{
	using namespace ChaogeWorldData;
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

void AChaogeGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
	// 玩家 Pawn 在世界 BeginPlay 之前生成，因此先放一个 A 地标处的 PlayerStart；
	// StartPlay 搭建完地形后会再次精确对齐到地面。
	if (UWorld* W = GetWorld())
	{
		using namespace ChaogeWorldData;
		const float X = Spawns[0].X, Z = Spawns[0].Z;
		const FVector Loc(X * 100.0f, Z * 100.0f, Chaoge::TerrainHeightM(X, Z) * 100.0f + 100.0f);
		const FRotator Rot(0.0f, GetSpawnYawDeg(0), 0.0f);
		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		W->SpawnActor<APlayerStart>(APlayerStart::StaticClass(), Loc, Rot, Params);
	}
}

void AChaogeGameMode::StartPlay()
{
	bSmokeTestActive = FParse::Param(FCommandLine::Get(), TEXT("ChaogeSmokeTest"));
	if (bSmokeTestActive)
	{
		// 冒烟探针需要真实推进；即使测试机失焦/外部暂停也保持 GameMode Tick。
		PrimaryActorTick.bTickEvenWhenPaused = true;
		BeginSmokeTest();
	}
	Super::StartPlay();

	using namespace ChaogeWorldData;
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	Director = GetWorld()->SpawnActor<AChaogeWorldDirector>(AChaogeWorldDirector::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (!Director)
	{
		UE_LOG(LogChaoge, Error, TEXT("无法生成朝歌世界搭建器。"));
		return;
	}
	Director->BuildWorld();

	WoodTaken.Init(false, NumWoodPickups);
	ScrollTaken.Init(false, NumScrollPickups);
	RationCount = 2;
	Warmth = 100.0f;
	Heat = 0.0f;
	Thaw = 0.0f;
	ProphecyStage = 0;
	PendulumHitCooldown = 1.5f;

	AChaogePlayerController* PC = GetPC();
	if (PC && !Cast<AChaogeCharacter>(PC->GetPawn()))
	{
		const FVector Ground = Director->SpawnGroundCm(0);
		const FVector Loc = Ground + FVector(0.0f, 0.0f, 92.0f);
		AChaogeCharacter* Spawned = GetWorld()->SpawnActor<AChaogeCharacter>(AChaogeCharacter::StaticClass(), Loc, FRotator(0.0f, GetSpawnYawDeg(0), 0.0f), Params);
		if (Spawned) PC->Possess(Spawned);
	}

	WenwangGroundCm = Director->FigureGroundCm(EChaogeFigure::Wenwang);
	FollowerGroundCm = Director->FigureGroundCm(EChaogeFigure::Follower);

	Sky = EChaogeSky::Dusk;
	Director->ApplySky(Sky);
	Director->SetTransportRouteVisible(false);
	TeleportHeroToGround(Director->SpawnGroundCm(0), GetSpawnYawDeg(0));
	if (PC) PC->CloseMap();

	SetToast(TEXT("朝歌之路 · 沿金线前往 B 枯树火场。M 地图 / T 天象 / V 飞行 / E 交互"), 6.0f);
	AddJournal(TEXT("A 灰白曙光：两串脚印伸向东北方的枯树，远处有雷声。"));
	UE_LOG(LogChaoge, Log, TEXT("朝歌之路已启动：内容哈希 %s"), ExportContentSha256);
}

void AChaogeGameMode::SetToast(const FString& Text, float Seconds)
{
	ToastText = Text;
	ToastRemaining = Seconds;
}

void AChaogeGameMode::AddJournal(const FString& Line)
{
	Journal.Add(Line);
	if (Journal.Num() > 30) Journal.RemoveAt(0);
	UE_LOG(LogChaoge, Log, TEXT("[日志] %s"), *Line);
}

FString AChaogeGameMode::GetJournalLine(int32 BackIndex) const
{
	const int32 Idx = Journal.Num() - 1 - BackIndex;
	return Journal.IsValidIndex(Idx) ? Journal[Idx] : FString();
}

FString AChaogeGameMode::GetSkyLabel() const
{
	return FString(ChaogeWorldData::Skies[FMath::Clamp(static_cast<int32>(Sky), 0, ChaogeWorldData::NumSkies - 1)].Label);
}

void AChaogeGameMode::SetSky(EChaogeSky NewSky, bool bShowToast)
{
	const int32 Idx = FMath::Clamp(static_cast<int32>(NewSky), 0, static_cast<int32>(EChaogeSky::Count) - 1);
	Sky = static_cast<EChaogeSky>(Idx);
	if (Director) Director->ApplySky(Sky);
	if (bShowToast)
	{
		SetToast(FString::Printf(TEXT("天象 · %s"), *GetSkyLabel()), 2.8f);
	}
}

void AChaogeGameMode::CycleSky()
{
	const int32 Next = (static_cast<int32>(Sky) + 1) % static_cast<int32>(EChaogeSky::Count);
	SetSky(static_cast<EChaogeSky>(Next), true);
}

void AChaogeGameMode::ToggleHud()
{
	bHudHidden = !bHudHidden;
}

float AChaogeGameMode::GetPendulumPhase01() const
{
	const float Cycle = 2.0f * PI;
	const float Ph = FMath::Fmod(GameTime * ChaogeWorldData::PendulumOmega, Cycle);
	return (Ph < 0.0f ? Ph + Cycle : Ph) / Cycle;
}

float AChaogeGameMode::GetPendulumDanger01() const
{
	const float Angle = FMath::Abs(Chaoge::PendulumAngle(GameTime));
	const float SafeAngle = ChaogeWorldData::PendulumAmplitude * 0.60f;
	return 1.0f - FMath::Clamp(Angle / SafeAngle, 0.0f, 1.0f);
}

float AChaogeGameMode::GetPendulumTimeToCenter() const
{
	const float Ph = FMath::Fmod(GameTime * ChaogeWorldData::PendulumOmega, PI);
	const float Rem = Ph < 0.0f ? Ph + PI : Ph;
	return (PI - Rem) / ChaogeWorldData::PendulumOmega;
}

FString AChaogeGameMode::GetObjectiveText() const
{
	if (!bFireLit) return TEXT("B 枯树火场：收集 3 捆碎柴（E），在营火旁按 E 点燃。");
	if (!bShadeChallengePassed) return TEXT("C 缩影岩：烈日下按 E 蒙皮遮头，进入岩影并停留 2 秒完成换影。");
	if (ObserveCount < ChaogeWorldData::ObserveTarget) return FString::Printf(TEXT("E 双星台地：在观测石台旁按 E 并保持静止，完成两次观测（%d/2）。"), ObserveCount);
	if ((VisitedMask & (1 << 6)) == 0) return TEXT("F–G：观察同步巨摆并穿过摆阵，抵达 G 王宫洞门。");
	if (!bProphecyComplete) return FString::Printf(TEXT("G 王宫洞门：按 C 俯身靠近矮门，按 E 推进六段占卜验证（%d/6）。"), ProphecyStage);
	if (!bFollowerRevived) return FString::Printf(TEXT("H 干仓湖岸：搬卷入仓（%d/10），在湖边按 E 复苏追随者。"), DeliveredScrolls);
	return TEXT("首章完成 · 可自由探索、继续搬完十捆皮卷、切天象或飞行观景。");
}

// ============================================================================
// 主循环
// ============================================================================

void AChaogeGameMode::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bSmokeTestActive)
	{
		TickSmokeTest(DeltaSeconds);
	}
	AChaogeCharacter* Hero = GetHero();
	if (!Hero || !Director) return;

	GameTime += DeltaSeconds;
	if (ToastRemaining > 0.0f) ToastRemaining = FMath::Max(0.0f, ToastRemaining - DeltaSeconds);

	Director->UpdateVisuals(GameTime, DeltaSeconds, Sky, Hero->GetActorLocation(), Thaw);
	UpdateRegion(Hero);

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

void AChaogeGameMode::UpdateRegion(AChaogeCharacter* Hero)
{
	using namespace ChaogeWorldData;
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
		SetSky(EChaogeSky::Heat, false);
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

void AChaogeGameMode::UpdateObserving(float DeltaSeconds, AChaogeCharacter* Hero)
{
	if (!bObserving) return;
	using namespace ChaogeWorldData;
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
		SetSky(EChaogeSky::Blue, false);
	}
}

bool AChaogeGameMode::ComputeShadeByRay(const AChaogeCharacter* Hero) const
{
	using namespace ChaogeWorldData;
	const int32 SkyIdx = FMath::Clamp(static_cast<int32>(Sky), 0, NumSkies - 1);
	const FSkyDef& S = Skies[SkyIdx];
	// 数据 sunDir=[x, yUp, zSouth] → UE (X=x, Y=zSouth, Z=yUp)
	const FVector ToSun = FVector(S.SunDirX, S.SunDirZ, S.SunDirY).GetSafeNormal();
	const FVector Feet = Hero->GetFeetLocation();
	const float Heights[3] = { 1.72f, 1.22f, 0.80f };
	int32 Blocked = 0;
	FCollisionQueryParams Params(FName(TEXT("ChaogeShadeRay")), false, Hero);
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

void AChaogeGameMode::UpdateShadeAndHeat(float DeltaSeconds, AChaogeCharacter* Hero)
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

	if (Sky == EChaogeSky::Heat)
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

void AChaogeGameMode::UpdateWarmth(float DeltaSeconds, AChaogeCharacter* Hero)
{
	bool bNearFire = false;
	for (int32 I = 0; I < ChaogeWorldData::NumFires; ++I)
	{
		if (Director->IsFireLit(I) && FVector::Dist2D(Hero->GetActorLocation(), Director->FireLocationCm(I)) < 750.0f)
		{
			bNearFire = true;
			break;
		}
	}
	float Rate = -0.25f;
	if (bNearFire) Rate = 8.0f;
	else if (Sky == EChaogeSky::Night) Rate = -1.2f;
	else if (Sky == EChaogeSky::Heat) Rate = -0.10f;
	else if (Sky == EChaogeSky::Blue) Rate = 0.15f;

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

void AChaogeGameMode::UseRation()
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

void AChaogeGameMode::UpdatePendulumCollision(float DeltaSeconds, AChaogeCharacter* Hero)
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
	for (int32 I = 0; I < ChaogeWorldData::NumPendulums; ++I)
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

void AChaogeGameMode::UpdateCompanions(float DeltaSeconds, AChaogeCharacter* Hero)
{
	if (!bCompanionsFollowing || !Director) return;
	const FVector HeroLoc = Hero->GetActorLocation();
	const float Xm = HeroLoc.X * 0.01f, Zm = HeroLoc.Y * 0.01f;
	const FVector HeroGround(HeroLoc.X, HeroLoc.Y, Chaoge::TerrainHeightM(Xm, Zm) * 100.0f);
	const float HeroYaw = Hero->GetActorRotation().Yaw;
	const FVector Fwd = FRotator(0.0f, HeroYaw, 0.0f).Vector();
	const FVector Right(-Fwd.Y, Fwd.X, 0.0f);

	auto FollowOne = [&](FVector& State, EChaogeFigure Which, float BackCm, float SideCm, float SpeedCms, float MinDistCm, float WarpDistCm)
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
				float G = Chaoge::TerrainHeightM(static_cast<float>(Tx), static_cast<float>(Tz));
				if (Chaoge::WalkableMeters(static_cast<float>(Tx), static_cast<float>(Tz), G))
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
				const float G = Chaoge::TerrainHeightM(Nx, Nz);
				if (Chaoge::WalkableMeters(Nx, Nz, G))
				{
					State = FVector(Next.X, Next.Y, G * 100.0f);
				}
			}
		}
		const float Facing = (Dist > 10.0f) ? FMath::RadiansToDegrees(FMath::Atan2(static_cast<float>(Delta.Y), static_cast<float>(Delta.X))) : HeroYaw;
		Director->PlaceFigure(Which, State, Facing);
	};

	FollowOne(WenwangGroundCm, EChaogeFigure::Wenwang, 430.0f, 120.0f, 440.0f, 430.0f, 4200.0f);
	if (!bFollowerAtH)
	{
		FollowOne(FollowerGroundCm, EChaogeFigure::Follower, 620.0f, -120.0f, 430.0f, 540.0f, 4600.0f);
	}
}

void AChaogeGameMode::PlaceCompanionsNearHero(const FVector& HeroGroundCm, float HeroYawDeg)
{
	if (!Director || !bCompanionsFollowing) return;
	const float YawRad = FMath::DegreesToRadians(HeroYawDeg);
	const FVector Fwd(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0f);
	const FVector Right(-Fwd.Y, Fwd.X, 0.0f);

	auto PlaceOne = [&](FVector& State, EChaogeFigure Which, float BackCm, float SideCm)
	{
		FVector Target = HeroGroundCm - Fwd * BackCm + Right * SideCm;
		float X = static_cast<float>(Target.X * 0.01), Z = static_cast<float>(Target.Y * 0.01);
		float G = Chaoge::TerrainHeightM(X, Z);
		if (!Chaoge::WalkableMeters(X, Z, G))
		{
			Target = HeroGroundCm - Fwd * (BackCm * 0.45f);
			X = static_cast<float>(Target.X * 0.01); Z = static_cast<float>(Target.Y * 0.01);
			G = Chaoge::TerrainHeightM(X, Z);
		}
		State = FVector(Target.X, Target.Y, G * 100.0f);
		Director->PlaceFigure(Which, State, HeroYawDeg);
	};
	PlaceOne(WenwangGroundCm, EChaogeFigure::Wenwang, 440.0f, 120.0f);
	if (!bFollowerAtH)
	{
		PlaceOne(FollowerGroundCm, EChaogeFigure::Follower, 640.0f, -120.0f);
	}
}

int32 AChaogeGameMode::FindNearestRegion(const FVector& WorldCm) const
{
	using namespace ChaogeWorldData;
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

void AChaogeGameMode::TeleportHeroToGround(const FVector& GroundCm, float YawDeg)
{
	AChaogeCharacter* Hero = GetHero();
	if (!Hero) return;
	bObserving = false;
	ObserveTimer = 0.0f;
	ShadePendingTimer = 0.0f;
	PendulumHitStreak = 0;
	PendulumStreakTimer = 0.0f;
	PendulumHitCooldown = 1.4f;
	Hero->TeleportToGroundCm(GroundCm, YawDeg, -10.0f);
	PlaceCompanionsNearHero(GroundCm, YawDeg);
}

void AChaogeGameMode::TeleportToRegion(int32 RegionIndex)
{
	using namespace ChaogeWorldData;
	if (RegionIndex < 0 || RegionIndex >= NumRegions || !Director) return;
	const FVector Ground = Director->SpawnGroundCm(RegionIndex);
	const float Yaw = GetSpawnYawDeg(RegionIndex);
	TeleportHeroToGround(Ground, Yaw);
	if (AChaogePlayerController* PC = GetPC()) PC->CloseMap();
	const FString RegionId = RegionLetter(Regions[RegionIndex].Id);
	SetToast(FString::Printf(TEXT("抵达 %s · %s"), *RegionId, Regions[RegionIndex].Name), 3.0f);
}

// ============================================================================
// 交互上下文与执行
// ============================================================================

bool AChaogeGameMode::FindInteractContext(EChaogeInteract& OutKind, int32& OutIndex, FString& OutPrompt) const
{
	using namespace ChaogeWorldData;
	OutKind = EChaogeInteract::None;
	OutIndex = -1;
	OutPrompt.Reset();
	AChaogeCharacter* Hero = GetHero();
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
			OutKind = EChaogeInteract::OpenPortal;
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
		OutKind = EChaogeInteract::ObserveStars;
		OutPrompt = (ObserveCount == 0) ? TEXT("观测双星 · 第一次（E）") : TEXT("观测双星 · 第二次（E）");
		return true;
	}

	// 3) H 干仓：御下皮卷 / 搬起皮卷
	const FVector PlazaCenter(512.0f * 100.0f, -272.0f * 100.0f, 0.0f);
	if (bCarryingScroll && FVector::Dist2D(HeroLoc, PlazaCenter) < 720.0f)
	{
		OutKind = EChaogeInteract::DeliverScroll;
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
			OutKind = EChaogeInteract::PickScroll;
			OutIndex = Best;
			OutPrompt = TEXT("搬起皮卷（E）");
			return true;
		}
	}

	// 4) H 湖岸：复苏追随者（占卜完成且湖面解冻后）
	if (bProphecyComplete && !bFollowerRevived && FVector::Dist2D(HeroLoc, Director->FollowerHGroundCm()) < 560.0f)
	{
		OutKind = EChaogeInteract::ReviveFollower;
		OutPrompt = TEXT("复苏浸泡湖岸的追随者（E）");
		return true;
	}

	// 5) A 周文王：对话 / 同行
	if (FVector::Dist2D(HeroLoc, Director->FigureGroundCm(EChaogeFigure::Wenwang)) < 650.0f)
	{
		OutKind = EChaogeInteract::TalkWenwang;
		OutPrompt = bCompanionsFollowing ? TEXT("与周文王交谈（E）") : TEXT("与周文王交谈并同行（E）");
		return true;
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
			OutKind = EChaogeInteract::PickWood;
			OutIndex = Best;
			OutPrompt = TEXT("拾取碎柴（E）");
			return true;
		}
	}

	// 7) B 营火（数据索引 0，初始未点燃）
	if (!Director->IsFireLit(0) && FVector::Dist2D(HeroLoc, Director->FireLocationCm(0)) < 580.0f)
	{
		OutKind = EChaogeInteract::IgniteCampfire;
		OutIndex = 0;
		OutPrompt = (WoodCount >= WoodTarget)
			? TEXT("点燃枯树下的营火（E）")
			: FString::Printf(TEXT("营火需要 3 捆碎柴（当前 %d/3）"), WoodCount);
		return true;
	}

	// 8) C 缩影岩：蒙皮遮头
	if (FVector::Dist2D(HeroLoc, FVector(-298.5f * 100.0f, 149.0f * 100.0f, 0.0f)) < 3400.0f)
	{
		OutKind = EChaogeInteract::ToggleHeadCover;
		OutPrompt = bHeadCovered ? TEXT("放下蒙皮遮头（E）") : TEXT("蒙皮遮头，减缓烈日灼晒（E）");
		return true;
	}
	return false;
}

FString AChaogeGameMode::GetInteractPrompt() const
{
	EChaogeInteract Kind;
	int32 Index;
	FString Prompt;
	FindInteractContext(Kind, Index, Prompt);
	return Prompt;
}

void AChaogeGameMode::AdvanceProphecy()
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
		SetSky(EChaogeSky::Blue, false);
		SetToast(TEXT("占卜验证完成 · 浸泡湖解冻，前往 H 干仓湖岸复苏追随者。"), 5.2f);
		MoveFollowerToH();
	}
}

void AChaogeGameMode::MoveFollowerToH()
{
	if (!Director) return;
	FollowerGroundCm = Director->FollowerHGroundCm();
	Director->PlaceFigure(EChaogeFigure::Follower, FollowerGroundCm, -115.0f);
	bFollowerAtH = true;
}

void AChaogeGameMode::TriggerEnding()
{
	bEndingSeen = true;
	AddJournal(TEXT("你扶起追随者。八夜之后，三颗飞星挂在没有日出的天空。"));
	AddJournal(TEXT("第 137 号文明的长夜，将持续四十八年。"));
	SetSky(EChaogeSky::Night, false);
	SetToast(TEXT("追随者已复苏 · 长夜降临（第 137 号文明，四十八年）"), 6.0f);
}

void AChaogeGameMode::Interact()
{
	using namespace ChaogeWorldData;
	AChaogeCharacter* Hero = GetHero();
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
	EChaogeInteract Kind = EChaogeInteract::None;
	int32 Index = -1;
	FString Prompt;
	if (!FindInteractContext(Kind, Index, Prompt))
	{
		SetToast(TEXT("附近没有可交互的目标。"), 1.6f);
		return;
	}

	switch (Kind)
	{
	case EChaogeInteract::PickWood:
		if (WoodTaken.IsValidIndex(Index) && !WoodTaken[Index])
		{
			WoodTaken[Index] = true;
			WoodCount++;
			Director->SetPickupVisible(false, Index, false);
			SetToast(FString::Printf(TEXT("拾取碎柴 %d / 3"), WoodCount), 2.4f);
			if (WoodCount >= WoodTarget) AddJournal(TEXT("三捆碎柴已在手：回到营火旁按 E 生火。"));
		}
		break;

	case EChaogeInteract::IgniteCampfire:
		if (WoodCount >= WoodTarget)
		{
			WoodCount -= WoodTarget;
			Director->SetFireLit(0, true);
			bFireLit = true;
			Warmth = FMath::Min(100.0f, Warmth + 35.0f);
			AddJournal(TEXT("枯树下的营火重新燃起，暖意驱散了寒气。周文王摊开皮卷。"));
			SetToast(TEXT("营火已点燃 · 靠近任何火源持续回暖（R 可吃鱼干）"), 4.0f);
		}
		else
		{
			SetToast(TEXT("碎柴不足：在火场周围拾取 3 捆碎柴。"), 2.8f);
		}
		break;

	case EChaogeInteract::TalkWenwang:
		if (!bCompanionsFollowing)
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

	case EChaogeInteract::ToggleHeadCover:
	{
		const bool bNew = !bHeadCovered;
		bHeadCovered = bNew;
		Hero->SetHeadCovered(bNew);
		SetToast(bNew ? TEXT("已用蒙皮遮头：烈日下热暴露 +3/s（阴影中仍会下降）") : TEXT("已放下蒙皮：烈日下热暴露 +10/s"), 2.8f);
		break;
	}

	case EChaogeInteract::ObserveStars:
		bObserving = true;
		ObserveTimer = 0.0f;
		SetToast(TEXT("观测中… 保持站立 2 秒（移动会中断）"), 1.8f);
		break;

	case EChaogeInteract::OpenPortal:
		if (!Hero->IsCrouchActive())
		{
			SetToast(TEXT("门楣太低：按 C 俯身（蹲伏）后再按 E。"), 3.0f);
		}
		else
		{
			AdvanceProphecy();
		}
		break;

	case EChaogeInteract::PickScroll:
		if (ScrollTaken.IsValidIndex(Index) && !ScrollTaken[Index])
		{
			ScrollTaken[Index] = true;
			bCarryingScroll = true;
			Hero->SetCarryingScroll(true);
			Director->SetPickupVisible(true, Index, false);
			SetToast(TEXT("搬起皮卷：移动速度 ×0.86，送往干仓圆形广场。"), 3.2f);
		}
		break;

	case EChaogeInteract::DeliverScroll:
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

	case EChaogeInteract::ReviveFollower:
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
// 可选实机冒烟探针（仅 -ChaogeSmokeTest 启用；不改变正常游戏逻辑）
// ============================================================================

void AChaogeGameMode::BeginSmokeTest()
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
	FParse::Value(FCommandLine::Get(), TEXT("ChaogeSmokeOutDir="), SmokeOutDir);
	if (SmokeOutDir.IsEmpty())
	{
		SmokeOutDir = FPaths::ProjectSavedDir() / TEXT("SmokeTests/latest");
	}
	SmokeOutDir = FPaths::ConvertRelativePathToFull(SmokeOutDir);
	IFileManager::Get().MakeDirectory(*SmokeOutDir, true);
	SmokeShotPath = SmokeOutDir / TEXT("chaoge-smoke.png");
	IFileManager::Get().Delete(*SmokeShotPath);
	UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] BEGIN OUT_DIR=%s SHOT=%s"), *SmokeOutDir, *SmokeShotPath);
}

void AChaogeGameMode::FinishSmokeTest(bool bPass, const FString& Reason)
{
	if (!bPass)
	{
		UE_LOG(LogChaoge, Error, TEXT("[ChaogeSmoke] RESULT=FAIL REASON=%s"), *Reason);
	}
	SmokeExitCode = bPass ? 0 : 3;
	SmokeStage = 4;
	SmokeStageTime = 0.0f;
	SmokeStageWallStart = FPlatformTime::Seconds();
}

void AChaogeGameMode::TickSmokeTest(float DeltaSeconds)
{
	if (SmokeStage >= 5)
	{
		return;
	}

	const double WallNow = FPlatformTime::Seconds();
	SmokeTotalTime += DeltaSeconds;
	SmokeStageTime += DeltaSeconds;
	++SmokeFrames;
	AChaogeCharacter* Hero = GetHero();
	AChaogePlayerController* PC = GetPC();
	UWorld* SmokeWorld = GetWorld();

	// 若冒烟期间世界被外部因素暂停，立即恢复，保证真实移动与截图推进。
	if (SmokeWorld && SmokeWorld->IsPaused())
	{
		UE_LOG(LogChaoge, Warning, TEXT("[ChaogeSmoke] UNPAUSE stage=%d frames=%d dt=%.3f"), SmokeStage, SmokeFrames, DeltaSeconds);
		if (PC)
		{
			PC->SetPause(false);
		}
	}

	if ((SmokeFrames % 60) == 0)
	{
		UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] HEARTBEAT stage=%d frames=%d moveFrames=%d dt=%.3f total=%.2f paused=%d focus=%d"),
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

		UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] RHI_NAME=%s REAL_RHI=%d CAN_RENDER=%d"), *SmokeRhiName, bRealRhi ? 1 : 0, bCanRender ? 1 : 0);
		UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] VIEWPORT=%dx%d VIEWPORT_OK=%d"), static_cast<int32>(FMath::RoundToInt(ViewportSize.X)), static_cast<int32>(FMath::RoundToInt(ViewportSize.Y)), bViewportOk ? 1 : 0);
		UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] LEVEL=%s WORLD=%s LEVEL_LOADED=%d"), *SmokeMapName, *WorldPath, bLevelLoaded ? 1 : 0);
		UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] PLAYER_CLASS=%s PLAYER_SPAWNED=%d DIRECTOR_BUILT=%d HERO_LOC=(%.1f,%.1f,%.1f)"),
			*PlayerClass, bPlayerSpawned ? 1 : 0, bDirectorBuilt ? 1 : 0, HeroLoc.X, HeroLoc.Y, HeroLoc.Z);

		if (!bRealRhi) { FinishSmokeTest(false, FString(TEXT("REAL_RHI"))); return; }
		if (!bViewportOk) { FinishSmokeTest(false, FString(TEXT("VIEWPORT"))); return; }
		if (!bLevelLoaded) { FinishSmokeTest(false, FString(TEXT("LEVEL_LOADED"))); return; }
		if (!bDirectorBuilt) { FinishSmokeTest(false, FString(TEXT("DIRECTOR_BUILT"))); return; }
		if (!bPlayerSpawned) { FinishSmokeTest(false, FString(TEXT("PLAYER_SPAWNED"))); return; }

		SmokeStartLocation = HeroLoc;
		SmokeStage = 1;
		SmokeStageTime = 0.0f;
		SmokeStageWallStart = WallNow;
		UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] STAGE1_BEGIN MOVE_FRAMES=%d"), SmokeMoveFrames);
		return;
	}

	if (SmokeStage == 1)
	{
		if (Hero)
		{
			Hero->MoveForwardAxis(1.0f);
		}
		++SmokeMoveFrames;
		const double MoveWall = WallNow - SmokeStageWallStart;
		if (MoveWall < 1.0 || SmokeMoveFrames < 6) return;
		if (Hero)
		{
			Hero->MoveForwardAxis(0.0f);
		}
		UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] STAGE1_DONE MOVE_FRAMES=%d MOVE_WALL=%.2f"), SmokeMoveFrames, MoveWall);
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
				UE_LOG(LogChaoge, Error, TEXT("[ChaogeSmoke] MOVE_CHECK=FAIL MOVE_DELTA_CM=%.1f SPEED_CMPS=%.1f"), SmokeMoveDeltaCm, SpeedCms);
				FinishSmokeTest(false, FString(TEXT("MOVE_DELTA")));
				return;
			}
			UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] MOVE_CHECK=PASS MOVE_DELTA_CM=%.1f SPEED_CMPS=%.1f START=(%.1f,%.1f) END=(%.1f,%.1f)"),
				SmokeMoveDeltaCm, SpeedCms, SmokeStartLocation.X, SmokeStartLocation.Y, EndLoc.X, EndLoc.Y);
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
		if (WallNow - SmokeStageWallStart < 0.4) return;
		// 截图前隐藏 HUD，确保 PNG 证据反映的是真实 3D 世界画面。
		bHudHidden = true;
		FScreenshotRequest::RequestScreenshot(SmokeShotPath, false, false, false, FIntRect(0, 0, 0, 0), true);
		UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] SHOT_REQUEST=%s"), *SmokeShotPath);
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
			}
			if (SmokeShotStableTime >= 0.35f)
			{
				UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] SHOT_SAVED=%s SIZE=%d"), *SmokeShotPath, FileSize);
				UE_LOG(LogChaoge, Log, TEXT("[ChaogeSmoke] RESULT=PASS RHI=%s LEVEL=%s PLAYER_SPAWNED=1 MOVE_DELTA_CM=%.1f SHOT_SIZE=%d"),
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
			SmokeLastShotSize = FileSize;
			SmokeShotStableTime = 0.0f;
			SmokeShotLastWall = WallNow;
		}
		if (WallNow - SmokeStageWallStart >= 15.0)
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
			FPlatformMisc::RequestExitWithStatus(false, static_cast<uint8>(SmokeExitCode), TEXT("ChaogeSmokeTest"));
		}
	}
}
