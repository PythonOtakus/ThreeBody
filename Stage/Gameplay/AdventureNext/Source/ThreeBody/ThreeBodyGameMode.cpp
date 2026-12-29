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
#include "GameFramework/CharacterMovementComponent.h"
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

	/** AdventureNext 运行期状态（挂在既有木箱 FState 上；按 World 生命周期创建/清理）。 */
	ThreeBodyAdventureNext::FRunState* GetAdv(const UWorld* World)
	{
		ThreeBodyBoxObs::FState* S = ThreeBodyBoxObs::FindState(World);
		return S ? &S->Adv : nullptr;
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
	// 跨 PIE 复位同伴前景避让缓存（只含指针身份与偏移；避免旧 World 地址被复用后沿用偏移）。
	GCompanionAvoidCache = FCompanionAvoidCache();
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

	if (ThreeBodyBoxObs::FState* BoxState = ThreeBodyBoxObs::FindState(GetWorld()))
	{
		BoxState->Adv = ThreeBodyAdventureNext::FRunState();
		ThreeBodyAdventureNext::LoadConfig(BoxState->Adv.Config);
		ThreeBodyAdventureNext::SaveCheckpoint(
			BoxState->Adv.Checkpoint, Director->SpawnGroundCm(0), GetSpawnYawDeg(0), 0, Sky, Warmth, Heat, false);
	}

	SetToast(TEXT("朝歌之路 · 沿脚印追上同伴，按 E 开箱/交谈；M 地图 / E 交互 / C 俯身 / 空格跳跃"), 6.4f);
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
	using namespace ThreeBodyWorldData;
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	const bool bBoxDone = ThreeBodyBoxObs::IsDone(GetWorld());

	// A 开场：先看完五层流沙木箱，再与周文王交谈同行；避免玩家先去 B 后目标跳过木箱。
	if (!bBoxDone)
	{
		const FString BoxObjective = ThreeBodyBoxObs::GetObjectiveText(GetWorld());
		if (!BoxObjective.IsEmpty()) return BoxObjective;
		return TEXT("A 灰白曙光：到周文王身旁的五层流沙木箱旁按 E，逐步卸带、开箱观察五层流沙。");
	}
	if (!bCompanionsFollowing)
	{
		return TEXT("A 灰白曙光：与周文王交谈，三人同行（E）。");
	}

	// B 枯树火场：完整保留既有拾柴/三次打火/靠火回暖目标。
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

	if (!Adv)
	{
		if (!bShadeChallengePassed) return TEXT("C 缩影岩：烈日下按 E 蒙皮遮头，进入岩影并停留 2 秒完成换影。");
		if (ObserveCount < ObserveTarget) return FString::Printf(TEXT("E 双星台地：在观测石台旁按 E 并保持静止，完成两次观测（%d/2）。"), ObserveCount);
		if ((VisitedMask & (1 << 6)) == 0) return TEXT("F–G：观察同步巨摆并穿过摆阵，抵达 G 王宫洞门。");
		if (!bProphecyComplete) return FString::Printf(TEXT("G 王宫洞门：按 C 俯身靠近矮门，按 E 推进六段占卜验证（%d/6）。"), ProphecyStage);
		if (!bFollowerRevived) return FString::Printf(TEXT("H 干仓湖岸：搬卷入仓（%d/10），在湖边按 E 复苏追随者。"), DeliveredScrolls);
		return TEXT("首章完成 · 可自由探索、继续搬完十捆皮卷、切天象或飞行观景。");
	}

	// C 缩影岩 · 两段换影（旧影 → 过顶 → 新影）与断粮交接。
	if (!bShadeChallengePassed)
	{
		if (Adv->CPhase == 0)
		{
			return TEXT("C 缩影岩：沿金线前往低岩投影，靠近岩体触发烈日换影。");
		}
		if (Adv->CPhase == 1)
		{
			return bHeadCovered
				? TEXT("C 缩影岩：蒙皮已遮头，进入低岩旧影并停留 2 秒。")
				: TEXT("C 缩影岩：按 E 蒙皮遮头，进入低岩旧影并停留 2 秒。");
		}
		if (Adv->CPhase == 2)
		{
			return TEXT("C 缩影岩：留在旧影里降温，等待太阳过顶（热值高于 50 会自动延后）。");
		}
		if (Adv->CPhase == 3)
		{
			return TEXT("C 缩影岩：太阳过顶！绕到岩体另一侧的新影并停留 2 秒（按 C 俯身可更稳）。");
		}
	}
	if (Adv->CPhase == 4)
	{
		return TEXT("C 缩影岩：到岩脚听追随者与周文王谈断粮与承诺，按 E 分 4 段接过皮卷。");
	}

	// C→D 断层双路：上层岩缝（翻越/抓边）或下层冰沟（薄冰/绳梯）。
	if (!ThreeBodyAdventureNext::IsRiftRouteDone(*Adv))
	{
		if (Adv->RiftRoute == 2)
		{
			if (!Adv->bLowerIceCleared)
			{
				return TEXT("C→D 下层冰沟：沿蓝灰线下到谷底，别在薄冰上停步（约 1.5 秒崩裂）；或到谷底绳梯处攀上中层台地。");
			}
		}
		else if (Adv->RiftRoute == 1)
		{
			if (!Adv->bUpperStepDone) return TEXT("C→D 上层岩缝：到岩阶处按空格起跳或按 E 翻越。");
			if (!Adv->bUpperClimbDone) return TEXT("C→D 上层岩缝：到抓边处按空格起跳或按 E 上攀。");
		}
		return TEXT("C→D 断层：沿金线走上层岩缝（起跳/攀越），或走蓝灰线下层冰沟（薄冰与绳梯）。");
	}

	// D 石窗营地 → E 避暑湖岸：卸下追随者/木箱/皮卷，浅水避热后再取回。
	if (Adv->LakeStage < 3)
	{
		if (Adv->LakeStage == 0)
		{
			return TEXT("D→E 避暑湖岸：沿金线南岸或从 E 折回，走到避暑湖岸干石架附近（进入 26 m 内热浪压来）。");
		}
		if (Adv->LakeStage == 1)
		{
			if (!Adv->bFollowerOnShelf) return TEXT("D→E 避暑湖岸：到干石架把追随者安置在高处（E）。");
			if (!Adv->bBoxOnShelf) return TEXT("D→E 避暑湖岸：在干石架卸下周文王的木箱与皮卷（E）。");
			const float Progress = FMath::Clamp(Adv->LakeSoakTimer / FMath::Max(0.1f, Adv->Config.LakeSoakSeconds), 0.0f, 1.0f);
			return FString::Printf(TEXT("D→E 避暑湖岸：走入湖岸浅水保持 %.1f 秒避热（%d%%）。"),
				Adv->Config.LakeSoakSeconds, FMath::RoundToInt(Progress * 100.0f));
		}
		if (Adv->LakeStage == 2)
		{
			return TEXT("D→E 避暑湖岸：暴热已退，回干石架取回皮卷与木箱（E）再离开湖区。");
		}
	}

	// E 双星台地：两次观测 + 原著飞星对话。
	if (ObserveCount < ObserveTarget)
	{
		return FString::Printf(TEXT("E 双星台地：在观测石台旁按 E 并保持静止，完成两次观测（%d/2）。"), ObserveCount);
	}
	if (!Adv->bStarDialogDone)
	{
		return TEXT("E 双星台地：与周文王交谈，听两颗飞星与朝歌的预言（E 续句）。");
	}

	// F 巨摆外环：直接穿两道摆线，或走南侧外围巡道（低洞 + 检修台）。
	if (!Adv->bPendulumPassed)
	{
		if (Adv->bPatrolLowDone && !Adv->bPatrolClimbDone)
		{
			return TEXT("F 外围巡道：到前方检修台按 E 攀上，俯瞰十三座同步巨摆。");
		}
		if (Adv->bPatrolClimbDone && !Adv->bPatrolLowDone)
		{
			return TEXT("F 外围巡道：到南侧撑木低洞按 C 低身穿过（巡检台已可随时复核）。");
		}
		if (Adv->PendulumCrossCount >= 1)
		{
			return TEXT("F 巨摆外环：穿过第二道巨摆线（等摆球荡开再冲过；或改走南侧外围巡道）。");
		}
		if (!Adv->bPendulumObserved)
		{
			return TEXT("F 巨摆外环：到第一道塔脚凹室按 E 静听号子与节律，再穿过摆阵或走南侧巡道。");
		}
		return TEXT("F 巨摆外环：穿过两道巨摆线（趁摆球荡向两侧冲过；或走南侧巡道按 C 过低洞、按 E 攀检修台）。");
	}

	// G 王宫洞门：门卫通报 → 俯身入殿 → 六段占卜 → 原路退出。
	if (Adv->GateStage < 4)
	{
		if (Adv->GateStage == 0)
		{
			return TEXT("G 王宫洞门：到殿前向门卫/纣王通报来意（靠近殿前按 E）。");
		}
		if (Adv->GateStage == 1)
		{
			return TEXT("G 王宫洞门：按 C 俯身，再按 E 穿过矮门沿长隧入殿。");
		}
		if (Adv->GateStage == 2)
		{
			if (Adv->GateTransitTimer > 0.0f)
			{
				return TEXT("G 王宫洞门：长隧中……火炬一盏盏退到身后，前方是鼎火与阴阳图。");
			}
			return FString::Printf(TEXT("G 王宫殿内：观察阴阳图与鼎火，按 E 推进占卜验证（%d/6）。"), ProphecyStage);
		}
		if (Adv->GateStage == 3)
		{
			return TEXT("G 王宫洞门：浸泡令下——按 C 俯身，再按 E 沿原路退出矮门。");
		}
	}

	// H 干仓湖岸：搬运（八日观察）、复苏追随者、庆典、回殿复命并与长夜结局。
	if (!bFollowerRevived)
	{
		if (DeliveredScrolls < Adv->Config.ReviveScrollsRequired)
		{
			return FString::Printf(TEXT("H 干仓湖岸：先帮干仓搬运皮卷（%d/10，至少 %d 捆），再查看湖边带双结的皮卷。"),
				DeliveredScrolls, Adv->Config.ReviveScrollsRequired);
		}
		if (Adv->HReviveStage == 0)
		{
			return FString::Printf(TEXT("H 干仓湖岸：到湖边查看带双结的皮卷与追随者（E 查看）。"));
		}
		return TEXT("H 干仓湖岸：按 E 扶起追随者，喂下清水让他复苏。");
	}
	if (!Adv->bCelebrationDone)
	{
		return TEXT("H 干仓湖岸：到干仓广场中央参加第八夜庆典，等候日出（E）。");
	}
	if (!bEndingSeen)
	{
		return TEXT("回殿复命：沿原路返回 G 王宫洞门，向纣王禀报第八夜（靠近殿前按 E）。");
	}
	return TEXT("首章完成 · 长夜四十八年：可自由探索、继续搬完十捆皮卷、切天象或飞行观景。");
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

	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (Hero->IsFlying())
	{
		if (bObserving) { bObserving = false; ObserveTimer = 0.0f; }
		if (Adv && Adv->TraverseKind != 0)
		{
			Adv->TraverseKind = 0;
			Adv->TraverseTime = 0.0f;
			Adv->TraverseDuration = 0.0f;
			Adv->TraversePoints.Reset();
			if (UCharacterMovementComponent* Move = Hero->GetCharacterMovement()) Move->SetMovementMode(MOVE_Falling);
		}
		return;
	}

	UpdateObserving(DeltaSeconds, Hero);
	UpdateShadeAndHeat(DeltaSeconds, Hero);
	UpdateWarmth(DeltaSeconds, Hero);
	UpdatePendulumCollision(DeltaSeconds, Hero);
	UpdateCompanions(DeltaSeconds, Hero);

	if (!Adv) return;
	const ThreeBodyAdventureNext::FRunConfig& Cfg = Adv->Config;

	// ---- 冷却与一次性计时 ----
	Adv->PressCooldown = FMath::Max(0.0f, Adv->PressCooldown - DeltaSeconds);
	Adv->ProphecyCooldown = FMath::Max(0.0f, Adv->ProphecyCooldown - DeltaSeconds);
	Adv->GateActionCooldown = FMath::Max(0.0f, Adv->GateActionCooldown - DeltaSeconds);
	Adv->HReviveCooldown = FMath::Max(0.0f, Adv->HReviveCooldown - DeltaSeconds);
	Adv->FinalAudienceCooldown = FMath::Max(0.0f, Adv->FinalAudienceCooldown - DeltaSeconds);
	Adv->HintCooldown = FMath::Max(0.0f, Adv->HintCooldown - DeltaSeconds);
	Adv->CMessageCooldown = FMath::Max(0.0f, Adv->CMessageCooldown - DeltaSeconds);
	Adv->LakeZoneWarnCooldown = FMath::Max(0.0f, Adv->LakeZoneWarnCooldown - DeltaSeconds);
	Adv->PendulumRecentHit = FMath::Max(0.0f, Adv->PendulumRecentHit - DeltaSeconds);
	Adv->PendulumDustCooldown = FMath::Max(0.0f, Adv->PendulumDustCooldown - DeltaSeconds);
	Adv->WetTimer = FMath::Max(0.0f, Adv->WetTimer - DeltaSeconds);
	if (Adv->GateTransitTimer > 0.0f) Adv->GateTransitTimer = FMath::Max(0.0f, Adv->GateTransitTimer - DeltaSeconds);

	// ---- 事件对话队列：逐行写入日志与 Toast（不锁移动，不打断第三人称操控）----
	if (Adv->LineTimer > 0.0f) Adv->LineTimer = FMath::Max(0.0f, Adv->LineTimer - DeltaSeconds);
	if (Adv->LineTimer <= 0.0f && Adv->LineQueue.Num() > 0)
	{
		ThreeBodyAdventureNext::FDialogueLine Line;
		if (ThreeBodyAdventureNext::PopQueuedLine(*Adv, Line))
		{
			const FString Full = ThreeBodyAdventureNext::FormatDialogueLine(Line);
			AddJournal(Full);
			SetToast(Full, Line.Hold);
			Adv->LineTimer = Line.Hold;
		}
	}

	// ---- A 木箱看完：推进目标并把检查点落在 A 安全处 ----
	if (ThreeBodyBoxObs::IsDone(GetWorld()) && !Adv->bBoxDoneSeen)
	{
		Adv->bBoxDoneSeen = true;
		AddJournal(TEXT("A 灰白曙光：五层流沙与两次光向已记入日志。与周文王交谈后三人同行。"));
		SetToast(TEXT("A 五层流沙已看完 · 与周文王交谈，三人同行（E）"), 4.2f);
		ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Hero->GetFeetLocation(), static_cast<float>(Hero->GetActorRotation().Yaw), CurrentRegion, Sky, Warmth, Heat, bHeadCovered);
	}
	// 玩家先与周文王交谈再开箱时，确保同行开始后仍能拿到 A 开场多轮台词。
	if (bCompanionsFollowing && Adv->bBoxDoneSeen && Adv->WenwangTalkKey.IsEmpty())
	{
		Adv->WenwangTalkKey = TEXT("a_follow");
		Adv->WenwangTalkCursor = 0;
	}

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
	if (Adv->TraverseKind != 0 && Adv->TraversePoints.Num() >= 2)
	{
		if (HeroMove) HeroMove->StopMovementImmediately();
		Adv->TraverseTime += DeltaSeconds;
		const float Dur = FMath::Max(0.1f, Adv->TraverseDuration);
		const float Alpha = FMath::Clamp(Adv->TraverseTime / Dur, 0.0f, 1.0f);
		const float E = Alpha * Alpha * (3.0f - 2.0f * Alpha);
		const int32 SegCount = Adv->TraversePoints.Num() - 1;
		const float SegF = FMath::Clamp(E * static_cast<float>(SegCount), 0.0f, static_cast<float>(SegCount) - 1.0e-4f);
		const int32 Seg = FMath::FloorToInt(SegF);
		const float T = SegF - static_cast<float>(Seg);
		const FVector Ground = FMath::Lerp(Adv->TraversePoints[Seg], Adv->TraversePoints[Seg + 1], static_cast<double>(T));
		const float Half = Hero->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
		const FVector Loc(Ground.X, Ground.Y, Ground.Z + static_cast<double>(Half) + 4.0);
		const float Yaw = FMath::Lerp(Adv->TraverseYawStart, Adv->TraverseYawEnd, E);
		Hero->SetActorLocation(Loc, false, nullptr, ETeleportType::TeleportPhysics);
		Hero->SetActorRotation(FRotator(0.0f, Yaw, 0.0f));
		if (Alpha >= 1.0f)
		{
			const int32 DoneKind = Adv->TraverseKind;
			Adv->TraverseKind = 0;
			Adv->TraverseTime = 0.0f;
			Adv->TraverseDuration = 0.0f;
			Adv->TraversePoints.Reset();
			if (HeroMove) HeroMove->SetMovementMode(MOVE_Falling);
			const FVector EndGround(Ground.X, Ground.Y, Ground.Z);
			if (DoneKind == 1)
			{
				Adv->bUpperStepDone = true;
				if (Adv->RiftRoute == 0) Adv->RiftRoute = 1;
				AddJournal(TEXT("C→D 上层岩缝：翻过窄岩阶，脚下碎石滚落。"));
				SetToast(TEXT("翻越成功 · 继续沿岩唇到抓边处（空格起跳或按 E 上攀）"), 4.0f);
				SaveCp(EndGround, Adv->TraverseYawEnd);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_upper_1"));
			}
			else if (DoneKind == 2)
			{
				Adv->bUpperClimbDone = true;
				if (Adv->RiftRoute == 0) Adv->RiftRoute = 1;
				AddJournal(TEXT("C→D 上层岩缝：抓住岩缝上攀到上层台地。"));
				SetToast(TEXT("上攀成功 · 沿上层台地前往 D 石窗营地"), 4.0f);
				SaveCp(EndGround, Adv->TraverseYawEnd);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, ThreeBodyAdventureNext::IsUpperRiftDone(*Adv) ? TEXT("c_upper_done") : TEXT("c_upper_2"));
			}
			else if (DoneKind == 3 || DoneKind == 4)
			{
				Adv->bLadderUsed = true;
				if (Adv->RiftRoute == 0 || Adv->RiftRoute == 1) Adv->RiftRoute = 3;
				AddJournal(TEXT("C→D 绳梯：沿绳梯攀过崖壁，连上上下两层。"));
				SetToast(TEXT("绳梯已连通上下层 · 沿中层台地前往 D 石窗营地"), 4.2f);
				SaveCp(EndGround, Adv->TraverseYawEnd);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_ladder_done"));
			}
			else if (DoneKind == 5)
			{
				Adv->bPatrolClimbDone = true;
				AddJournal(TEXT("F 外围巡道：登上检修台，记下十三座巨摆同步转向的节拍（摆阵号子记录）。"));
				SaveCp(EndGround, Adv->TraverseYawEnd);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("f_patrol_climb"));
				if (Adv->bPatrolLowDone && !Adv->bPendulumPassed)
				{
					Adv->bPendulumPassed = true;
					Adv->bPatrolTaken = true;
					AddJournal(TEXT("F 巨摆外环：外围巡道走通，鼓号与巨摆节拍已记入日志。"));
					SetToast(TEXT("外围巡道走通 · 前往 G 王宫洞门（靠近殿前向门卫通报）"), 4.6f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("f_passed"));
				}
				else
				{
					SetToast(TEXT("检修台观察完成 · 还需按 C 低身穿过南侧巡道撑木低洞"), 4.2f);
				}
			}
		}
		return;
	}

	// ---- C 缩影岩：过顶计时切阶段（两段阴影判定在 UpdateShadeAndHeat 中完成）----
	if (Adv->CPhase == 2 && !bShadeChallengePassed)
	{
		if (!Adv->bCOverheadAnnounced)
		{
			if (Adv->COverheadTimer <= 0.001f && Heat > Cfg.COverheadHeatResume)
			{
				if (Adv->CMessageCooldown <= 0.0f)
				{
					SetToast(TEXT("热值高于 50：先在旧影里降温，太阳才会过顶。"), 2.8f);
					Adv->CMessageCooldown = 2.4f;
				}
			}
			else
			{
				Adv->COverheadTimer += DeltaSeconds;
				if (Adv->COverheadTimer >= Cfg.COverheadWaitSeconds)
				{
					Adv->bCOverheadAnnounced = true;
					Adv->CPhase = 3;
					ShadeHoldSeconds = 0.0f;
					Adv->CNewShadeHold = 0.0f;
					AddJournal(TEXT("C 缩影岩：太阳过顶，旧影缩短！新的影子在岩体另一侧出现。"));
					SetToast(TEXT("太阳过顶！按 C 俯身或保持遮头，绕到岩体另一侧的新影并停留 2 秒"), 4.8f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_overhead"));
				}
			}
		}
	}

	// ---- C→D 断层：上层跳跃/攀越检测、下层薄冰/干台/绳梯与出口 ----
	if (!ThreeBodyAdventureNext::IsRiftRouteDone(*Adv) && Adv->CPhase >= 5)
	{
		const bool bJumping = !bGrounded || Hero->GetVelocity().Z > 55.0;
		if (!Adv->bUpperStepDone && ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.UpperAnchor1Cm) < 350.0f && bJumping)
		{
			Adv->bUpperStepDone = true;
			if (Adv->RiftRoute == 0) Adv->RiftRoute = 1;
			AddJournal(TEXT("C→D 上层岩缝：你起跳翻过窄岩阶，在岩唇上稳稳落地。"));
			SetToast(TEXT("翻越成功 · 继续沿岩唇到抓边处（空格起跳或按 E 上攀）"), 4.0f);
			SaveCp(Cfg.UpperAnchor1ToCm, -29.0f);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_upper_1"));
		}
		if (!Adv->bUpperClimbDone && Adv->bUpperStepDone && ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.UpperAnchor2Cm) < 350.0f && bJumping)
		{
			Adv->bUpperClimbDone = true;
			Adv->RiftRoute = 1;
			AddJournal(TEXT("C→D 上层岩缝：你抓住岩缝上攀，落到上层台地。"));
			SetToast(TEXT("上攀成功 · 沿上层台地前往 D 石窗营地"), 4.0f);
			SaveCp(Cfg.UpperAnchor2ToCm, 31.0f);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, ThreeBodyAdventureNext::IsUpperRiftDone(*Adv) ? TEXT("c_upper_done") : TEXT("c_upper_2"));
		}

		if (ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.UpperAnchor1Cm) < 2600.0f && Adv->RiftRoute == 0) Adv->RiftRoute = 1;
		if (ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LowerDryCheckpointCm) < 1400.0f)
		{
			if (Adv->RiftRoute != 1) Adv->RiftRoute = 2;
			SaveCp(Cfg.LowerDryCheckpointCm, HeroYaw);
		}
		if (ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LadderFootCm) < 2200.0f || ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LadderTopCm) < 2200.0f)
		{
			if (Adv->RiftRoute == 0) Adv->RiftRoute = 2;
		}

		int32 IceZone = -1;
		if (ThreeBodyAdventureNext::IsInIceZone(Cfg, HeroLoc, IceZone))
		{
			Adv->RiftRoute = 2;
			if (Adv->CurrentIceZone != IceZone)
			{
				Adv->CurrentIceZone = IceZone;
				Adv->ThinIceTimer = 0.0f;
				AddJournal(TEXT("C→D 下层冰沟：踩上薄冰，脚下先发出裂响，细纹正在扩散。"));
				SetToast(TEXT("薄冰裂响！约 1.5 秒后会崩裂，别停步，快向干石跑！"), 3.0f);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_lower_ice"));
			}
			if (bGrounded) Adv->ThinIceTimer += DeltaSeconds;
			const float Window = Cfg.IceCrackSeconds + (Adv->bLowerIceAid ? Cfg.IceAidExtraSeconds : 0.0f);
			if (Adv->ThinIceTimer >= Window)
			{
				Adv->CurrentIceZone = -1;
				Adv->ThinIceTimer = 0.0f;
				Adv->LowerIceFails++;
				Warmth = FMath::Max(0.0f, Warmth - Cfg.IceFailWarmthLoss);
				if (Adv->LowerIceFails >= 2)
				{
					Adv->bLowerIceAid = true;
					AddJournal(TEXT("C→D 下层冰沟：第二次失足，你记住了冰面纹路——之后薄冰崩裂会慢 0.9 秒。"));
					SetToast(TEXT("薄冰二次崩裂 · 裂纹扩散变慢，已回到干台（再试一次）"), 3.8f);
				}
				else
				{
					AddJournal(TEXT("C→D 下层冰沟：薄冰崩裂，你失足抓住冰边撑起，回到最近干台。"));
					SetToast(TEXT("薄冰崩裂 · 抓住冰边回到干台，皮卷仍在身上"), 3.4f);
				}
				if (Adv->Checkpoint.bValid)
				{
					TeleportHeroToGround(Adv->Checkpoint.GroundCm, Adv->Checkpoint.YawDeg);
					SetSky(Adv->Checkpoint.Sky, false);
				}
				else
				{
					TeleportHeroToGround(Director->SpawnGroundCm(2), GetSpawnYawDeg(2));
				}
				return;
			}
		}
		else if (Adv->CurrentIceZone >= 0)
		{
			if (Adv->ThinIceTimer > 0.02f && Adv->CurrentIceZone < 32)
			{
				Adv->IceZonesCrossed |= (1u << Adv->CurrentIceZone);
				AddJournal(TEXT("C→D 下层冰沟：你抢在冰面崩裂前踏上了干石。"));
			}
			Adv->CurrentIceZone = -1;
			Adv->ThinIceTimer = 0.0f;
			const uint32 AllMask = Cfg.IceZones.Num() >= 31 ? 0x7fffffffu : ((1u << Cfg.IceZones.Num()) - 1u);
			if (Cfg.IceZones.Num() > 0 && (Adv->IceZonesCrossed & AllMask) == AllMask && !Adv->bLowerIceCleared)
			{
				Adv->bLowerIceCleared = true;
				AddJournal(TEXT("C→D 下层冰沟：连续跨过薄冰，前方坡道通向 D 石窗营地。"));
				SetToast(TEXT("下层冰沟通过 · 沿蓝灰线路前往 D 石窗营地"), 4.0f);
				SaveCp(Cfg.LowerDryCheckpointCm, HeroYaw);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_lower_done"));
			}
		}
		if (Adv->RiftRoute == 2 && !Adv->bLowerIceCleared && ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LowerExitCm) < 1200.0f)
		{
			Adv->bLowerIceCleared = true;
			AddJournal(TEXT("C→D 下层冰沟：绕过薄冰，沿谷底坡道回到 D 石窗营地。"));
			SetToast(TEXT("下层冰沟通过 · 前方就是 D 石窗营地"), 4.0f);
			SaveCp(Cfg.LowerExitCm, HeroYaw);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_lower_done"));
		}
	}

	// ---- D→E 避暑湖岸：起始触发 + 湖区边界约束 + 浅水避热 ----
	if (Adv->CPhase >= 5 && bShadeChallengePassed && Adv->bScrollWithPlayer && ThreeBodyAdventureNext::IsRiftRouteDone(*Adv) && Adv->LakeStage == 0)
	{
		// 湖岸 26 m 内才触发烈日事件，保证负重步行沿旱岸（约 24 m）也能在热暴露 100 前抵达干石架。
		if (ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.LakeShelfCm) < Cfg.LakeTriggerRadiusM * 100.0f)
		{
			Adv->LakeStage = 1;
			Adv->bFollowerOnShelf = false;
			Adv->bBoxOnShelf = false;
			Adv->bLakeSoaked = false;
			Adv->LakeSoakTimer = 0.0f;
			SetSky(EThreeBodySky::Heat, false);
			AddJournal(TEXT("D→E 避暑湖：暴热压来。先在干石架安置追随者、卸下木箱与皮卷，再入浅水避热。"));
			SetToast(TEXT("大太阳临湖 · 前往避暑湖岸干石架安置追随者（E）"), 4.8f);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("d_lake_start"));
			ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Cfg.LakeShelfCm, 180.0f, 3, Sky, Warmth, Heat, bHeadCovered);
		}
	}
	if (Adv->LakeStage >= 1 && Adv->LakeStage < 3)
	{
		if (ThreeBodyAdventureNext::IsOutsideLakeZone(HeroLoc, Cfg))
		{
			if (Adv->LakeZoneWarnCooldown <= 0.0f)
			{
				AddJournal(TEXT("D→E 避暑湖：皮卷与木箱还在干石架，不能空手离开湖区。"));
				SetToast(TEXT("皮卷与木箱还在干石架，不能离开湖区！"), 3.0f);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("d_lake_gate"));
				Adv->LakeZoneWarnCooldown = 1.6f;
			}
			TeleportHeroToGround(Cfg.LakeShelfCm, 180.0f);
			return;
		}
		if (Adv->LakeStage == 1 && Adv->bFollowerOnShelf && Adv->bBoxOnShelf)
		{
			if (ThreeBodyAdventureNext::IsShallowHotWaterFeet(HeroFeet) && bGrounded)
			{
				Adv->LakeSoakTimer += DeltaSeconds;
				if (Sky == EThreeBodySky::Heat)
				{
					Heat = FMath::Max(0.0f, Heat - Cfg.LakeCoolPerSec * DeltaSeconds);
				}
				if (Adv->LakeSoakTimer >= Cfg.LakeSoakSeconds)
				{
					Adv->bLakeSoaked = true;
					Adv->LakeStage = 2;
					Adv->WetTimer = Cfg.WetClothesSeconds;
					Adv->LakeSoakTimer = 0.0f;
					SetSky(EThreeBodySky::Dusk, false);
					AddJournal(TEXT("D–E 避暑湖：暴热退去，水位线以下仍泥泞，北脊风口已开始结霜；皮卷与木箱还在干石架。"));
					SetToast(TEXT("避热完成 · 回干石架取回皮卷与木箱（E），再前往 E 双星台地"), 4.4f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("d_lake_done"));
					ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Cfg.LakeShelfCm, 180.0f, 3, Sky, Warmth, Heat, bHeadCovered);
				}
			}
			else
			{
				Adv->LakeSoakTimer = FMath::Max(0.0f, Adv->LakeSoakTimer - DeltaSeconds * 0.5f);
			}
		}
	}

	// ---- F 巨摆外环：真实摆线穿越检测 + 南侧巡道低洞/检修台 + 凹室检查点 ----
	if (Adv->CPhase >= 5 && !Adv->bPendulumPassed)
	{
		const int32 OldCross = Adv->PendulumCrossCount;
		ThreeBodyAdventureNext::UpdatePendulumGateCrossings(*Adv, HeroLoc);
		if (Adv->PendulumCrossCount > OldCross)
		{
			if (Adv->PendulumCrossCount == 1)
			{
				AddJournal(TEXT("F 巨摆外环：穿过第一道同步巨摆线，第二道方向更斜。"));
				SetToast(TEXT("第一道巨摆线已穿过 · 冲向第二道（或改走南侧外围巡道）"), 3.8f);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("f_cross_1"));
			}
			// 穿越闸门线时角色正位于摆动扫掠带中心，不能把这里写成检查点；只记录安全位置。
			if (ThreeBodyAdventureNext::IsSafePendulumCheckpointCm(*Adv, HeroFeet)) SaveCp(HeroFeet, HeroYaw);
		}
		if (Adv->PendulumCrossCount >= 2 && !Adv->bPendulumPassed)
		{
			Adv->bPendulumPassed = true;
			AddJournal(TEXT("F 巨摆外环：穿过两道同步巨摆线，塔影间的宫门火点就在前方。"));
			SetToast(TEXT("穿过摆阵 · 前往 G 王宫洞门"), 4.2f);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("f_cross_2"));
			if (ThreeBodyAdventureNext::IsSafePendulumCheckpointCm(*Adv, HeroFeet)) SaveCp(HeroFeet, HeroYaw);
		}
		if (!Adv->bPatrolLowDone)
		{
			if (ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.PatrolLowCm) < 520.0f)
			{
				if (Hero->IsCrouchActive() && bGrounded)
				{
					Adv->PatrolLowTimer += DeltaSeconds;
					if (Adv->PatrolLowTimer >= Cfg.PatrolLowHoldSeconds)
					{
						Adv->bPatrolLowDone = true;
						Adv->bPatrolTaken = true;
						AddJournal(TEXT("F 外围巡道：按 C 低身穿过撑木低洞，沿南侧巡道绕行。"));
						if (Adv->bPatrolClimbDone && !Adv->bPendulumPassed)
						{
							// 玩家可能先攀上检修台、再回来低身过低洞；两种顺序都必须能走通巡道。
							Adv->bPendulumPassed = true;
							AddJournal(TEXT("F 巨摆外环：外围巡道走通，鼓号与巨摆节拍已记入日志。"));
							SetToast(TEXT("外围巡道走通 · 前往 G 王宫洞门（靠近殿前向门卫通报）"), 4.6f);
							ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("f_passed"));
						}
						else
						{
							SetToast(TEXT("已低身穿入巡道 · 到前方检修台按 E 攀上"), 3.8f);
							ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("f_patrol_low"));
						}
						SaveCp(Cfg.PatrolLowCm, HeroYaw);
					}
				}
				else
				{
					Adv->PatrolLowTimer = 0.0f;
					if (Adv->HintCooldown <= 0.0f)
					{
						SetToast(TEXT("南侧巡道撑木太低：按 C 俯身才能穿过低洞。"), 2.4f);
						Adv->HintCooldown = 2.6f;
					}
				}
			}
			else
			{
				Adv->PatrolLowTimer = 0.0f;
			}
		}
		if (ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.FAlcove1Cm) < 460.0f && bGrounded && Adv->PendulumRecentHit <= 0.0f)
		{
			SaveCp(Cfg.FAlcove1Cm, HeroYaw);
		}
		if (ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.FAlcove2Cm) < 460.0f && bGrounded && Adv->PendulumRecentHit <= 0.0f)
		{
			SaveCp(Cfg.FAlcove2Cm, HeroYaw);
		}
	}

	// ---- G 门卫：洞内长隧过渡提示 + 占卜完成后原路退出（按 E 或走出洞门均可触发）----
	if (Adv->GateStage == 2 && Adv->GateTransitTimer <= 0.0f && !Adv->bGateInsideIntroSeen)
	{
		Adv->bGateInsideIntroSeen = true;
		SetToast(TEXT("已入殿 · 黑衣伏羲立于阴影，鼎火在角落跳动；按 E 推进占卜验证（1/6）"), 4.4f);
	}
	if (Adv->GateStage == 3)
	{
		float Forward = 0.0f, Lateral = 0.0f;
		Director->PortalLocalMeters(HeroLoc, Forward, Lateral);
		if (Forward > 3.0f && FMath::Abs(Lateral) < 3.2f)
		{
			Adv->GateStage = 4;
			Thaw = 1.0f;
			SetSky(EThreeBodySky::Blue, false);
			MoveFollowerToH();
			AddJournal(TEXT("G 王宫洞门：你退出矮门，洞外已是晴昼；浸泡湖的冰面化开了。"));
			SetToast(TEXT("洞外已从黑夜化作晴昼 · 前往 H 干仓湖岸（搬运皮卷并复苏追随者）"), 4.6f);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("g_exit"));
			SaveCp(HeroFeet, HeroYaw);
		}
	}

	// ---- 通用安全采样检查点：稳定地面、非摆区、非曝光/薄冰/受控攀行、非湖中 ----
	if (bGrounded && HeroMove && HeroMove->IsMovingOnGround()
		&& !(Adv->CPhase >= 1 && Adv->CPhase <= 3 && !bShadeChallengePassed)
		&& !(Adv->LakeStage >= 1 && Adv->LakeStage < 3)
		&& Adv->CurrentIceZone < 0
		&& Adv->PendulumRecentHit <= 0.0f
		&& Sky != EThreeBodySky::Heat
		&& ThreeBodyAdventureNext::IsSafePendulumCheckpointCm(*Adv, HeroLoc))
	{
		Adv->CheckpointSampleTimer += DeltaSeconds;
		if (Adv->CheckpointSampleTimer >= Cfg.CheckpointSampleSeconds)
		{
			Adv->CheckpointSampleTimer = 0.0f;
			bool bNearPendulum = false;
			for (int32 I = 0; I < ThreeBodyWorldData::NumPendulums; ++I)
			{
				const float SafeDist = Director->PendulumBobRadiusCm(I) + 420.0f;
				if (FVector::DistSquared(HeroLoc, Director->PendulumBobCm(I)) < static_cast<double>(SafeDist) * SafeDist
					|| FVector::DistSquared(HeroLoc, Director->PendulumPrevBobCm(I)) < static_cast<double>(SafeDist) * SafeDist)
				{
					bNearPendulum = true;
					break;
				}
			}
			const float Xm = static_cast<float>(HeroLoc.X * 0.01);
			const float Zm = static_cast<float>(HeroLoc.Y * 0.01);
			const float G = ThreeBody::TerrainHeightM(Xm, Zm);
			if (!bNearPendulum && ThreeBody::WalkableMeters(Xm, Zm, G))
			{
				SaveCp(HeroFeet, HeroYaw);
			}
		}
	}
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

	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (Best == 2 && !bAutoHeatTriggered && !bShadeChallengePassed)
	{
		bAutoHeatTriggered = true;
		SetSky(EThreeBodySky::Heat, false);
		if (Adv)
		{
			Adv->bCHeatStarted = true;
			if (Adv->CPhase == 0) Adv->CPhase = 1;
			Adv->COverheadTimer = 0.0f;
			Adv->bCOverheadAnnounced = false;
			Adv->CNewShadeHold = 0.0f;
			ShadeHoldSeconds = 0.0f;
			ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Adv->Config.CPreShadeCm,
				GetSpawnYawDeg(2), 2, EThreeBodySky::Dusk, Warmth, 0.0f, false);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_arrive"));
		}
		SetToast(TEXT("大太阳临空 · 按 E 蒙皮遮头，躲入低岩旧影停留 2 秒；日头过顶后绕到另一侧新影！"), 5.2f);
		AddJournal(TEXT("C 缩影岩：大太阳临空，热暴露开始上升；按 E 蒙皮遮头，进入低岩旧影停留 2 秒。"));
	}
	else if (Best == 3)
	{
		if (Adv && Adv->CPhase >= 5 && Adv->bScrollWithPlayer && ThreeBodyAdventureNext::IsRiftRouteDone(*Adv) && Adv->LakeStage == 0)
		{
			SetToast(TEXT("D 石窗营地 · 热浪将起，前往避暑湖岸干石架（E 安置）"), 4.2f);
		}
		else
		{
			SetToast(TEXT("D 石窗营地 · 石窗后的火点与避暑湖浅滩就在前方。"), 3.8f);
		}
	}
	else if (Best == 4)
	{
		if (Adv && Adv->LakeStage < 3)
		{
			SetToast(TEXT("E 双星台地：先回避暑湖岸完成干石架安置、浅水避热与取回皮卷木箱。"), 4.6f);
		}
		else
		{
			SetToast(TEXT("E 双星台地 · 到观测石台旁按 E 保持静止，完成两次观测。"), 4.0f);
		}
	}
	else if (Best == 5)
	{
		if (Adv && !Adv->bPendulumPassed)
		{
			SetToast(TEXT("巨摆外环 · 13 座同步，8 秒一轮；到第一道塔脚凹室按 E 听号子，再穿两道摆线或走南侧巡道。"), 5.0f);
		}
		else
		{
			SetToast(TEXT("巨摆外环 · 塔影间的宫门火点就在前方。"), 3.6f);
		}
	}
	else if (Best == 6)
	{
		if (Adv && Adv->GateStage == 0)
		{
			SetToast(TEXT("王宫洞门 · 到殿前向门卫/纣王通报来意（E）；入殿需按 C 俯身穿过矮门。"), 4.8f);
		}
		else if (Adv && Adv->GateStage == 1)
		{
			SetToast(TEXT("王宫洞门 · 按 C 俯身，再按 E 穿过矮门沿长隧入殿。"), 4.2f);
		}
		else if (ProphecyStage == 0)
		{
			SetToast(TEXT("王宫洞门 · 按 C 俯身靠近矮门，走到暖光前按 E 占卜。"), 4.2f);
		}
	}
	else if (Best == 7 && bProphecyComplete && !bFollowerRevived)
	{
		SetToast(TEXT("干仓湖岸 · 浸泡湖已解冻：搬运皮卷入仓并记录八日，再到湖边复苏追随者。"), 4.6f);
	}
	else if (Best == 7 && Adv && Adv->bCelebrationDone && !bEndingSeen)
	{
		SetToast(TEXT("干仓湖岸 · 第八夜太阳没有升起，回 G 王宫洞门向纣王复命。"), 4.4f);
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
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (ObserveCount == 1)
	{
		AddJournal(TEXT("第一次观测：把固定星点刻进基线，两个亮盘的位置与先前不同。"));
		SetToast(TEXT("第一次观测完成 · 按 E 再观测一次，叠合两组记录。"), 4.0f);
		if (Adv)
		{
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("e_observe_1"));
			ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Hero->GetFeetLocation(), static_cast<float>(Hero->GetActorRotation().Yaw), CurrentRegion, Sky, Warmth, Heat, bHeadCovered);
		}
	}
	else
	{
		ObserveCount = ObserveTarget;
		AddJournal(TEXT("两次观测叠合：固定星点重合，两个亮盘已经移位。短恒纪元开始，昼夜约十八小时。"));
		SetToast(TEXT("双星对齐完成 · 短恒纪元开始；与周文王交谈听飞星与朝歌（E）"), 4.8f);
		SetSky(EThreeBodySky::Blue, false);
		if (Adv)
		{
			Adv->bStarDialogDone = false;
			Adv->WenwangTalkKey.Reset();
			Adv->WenwangTalkCursor = 0;
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("e_observe_2"));
			ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, Hero->GetFeetLocation(), static_cast<float>(Hero->GetActorRotation().Yaw), CurrentRegion, Sky, Warmth, Heat, bHeadCovered);
		}
	}
}

bool AThreeBodyGameMode::ComputeShadeByRay(const AThreeBodyCharacter* Hero) const
{
	using namespace ThreeBodyWorldData;
	FVector ToSun;
	const ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (Adv && Adv->CPhase == 3 && !bShadeChallengePassed)
	{
		// C 过顶后新影：使用另一组世界太阳方向，与同一批实心几何体做三射线判定（仍为实时线迹，不依赖阴影贴图）。
		ToSun = Adv->Config.CNewSunDirUE.GetSafeNormal();
	}
	else
	{
		const int32 SkyIdx = FMath::Clamp(static_cast<int32>(Sky), 0, NumSkies - 1);
		const FSkyDef& S = Skies[SkyIdx];
		// 数据 sunDir=[x, yUp, zSouth] → UE (X=x, Y=zSouth, Z=yUp)
		ToSun = FVector(S.SunDirX, S.SunDirZ, S.SunDirY).GetSafeNormal();
	}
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

	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	const FVector HeroLoc = Hero->GetActorLocation();
	const FVector HeroFeet = Hero->GetFeetLocation();
	const bool bCChallenge = Adv && Adv->CPhase >= 1 && Adv->CPhase <= 3 && !bShadeChallengePassed;
	bool bEffectiveShade = bInShade;
	if (bCChallenge)
	{
		const ThreeBodyAdventureNext::FRunConfig& Cfg = Adv->Config;
		if (Adv->CPhase == 1)
		{
			bEffectiveShade = bInShade && ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.CShadeOldCm) <= Cfg.CShadeOldRadiusM * 100.0f;
		}
		else if (Adv->CPhase == 3)
		{
			bEffectiveShade = bInShade && ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg.CShadeNewCm) <= Cfg.CShadeNewRadiusM * 100.0f;
		}
	}

	if (Sky == EThreeBodySky::Heat)
	{
		if (bCChallenge)
		{
			const ThreeBodyAdventureNext::FRunConfig& Cfg = Adv->Config;
			const float CScale = Adv->bCAid ? Cfg.CAidHeatScale : 1.0f;
			if (bEffectiveShade)
			{
				// 保持既有冷却速率与 2.0 秒入影门槛（策划案 C 判定：10 Hz 采样 + 0.2 秒迟滞已在上方完成）。
				Heat -= 16.0f * DeltaSeconds;
				if (Adv->CPhase != 2)
				{
					ShadeHoldSeconds += DeltaSeconds;
					if (Adv->CPhase == 1 && ShadeHoldSeconds >= 2.0f && !bShadeChallengePassed)
					{
						Adv->CPhase = 2;
						Adv->COverheadTimer = 0.0f;
						Adv->bCOverheadAnnounced = false;
						ShadeHoldSeconds = 0.0f;
						AddJournal(TEXT("C 缩影岩：旧影里热浪暂退。太阳还没过顶，旧影即将缩短。"));
						SetToast(TEXT("旧影暂避成功 · 留在影中降温，等太阳过顶后绕到另一侧新影"), 4.2f);
						ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_old_shade"));
					}
					else if (Adv->CPhase == 3 && ShadeHoldSeconds >= 2.0f && !bShadeChallengePassed)
					{
						bShadeChallengePassed = true;
						Adv->CPhase = 4;
						Adv->CNewShadeHold = ShadeHoldSeconds;
						AddJournal(TEXT("C 缩影岩：新影里热浪退去。你学会了在太阳下换影，但大汗淋漓，日落后仍闷热。"));
						SetToast(TEXT("换影成功 · 日落后仍闷热；到岩脚接过周文王卷好的皮卷（E，共 4 段）"), 4.8f);
						ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_new_shade"));
						SetSky(EThreeBodySky::Dusk, false);
						ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, HeroFeet, static_cast<float>(Hero->GetActorRotation().Yaw), 2, Sky, Warmth, Heat, bHeadCovered);
					}
				}
			}
			else
			{
				Heat += (bHeadCovered ? 3.0f : 10.0f) * DeltaSeconds * CScale;
				ShadeHoldSeconds = 0.0f;
			}
		}
		else
		{
			const float HeatScale = (Adv && (Adv->LakeStage == 1 || Adv->LakeStage == 2) && Adv->bLakeAid) ? Adv->Config.LakeHeatRateScale : 1.0f;
			if (bInShade)
			{
				Heat -= 16.0f * DeltaSeconds;
				ShadeHoldSeconds += DeltaSeconds;
				if (ShadeHoldSeconds >= 2.0f && !bShadeChallengePassed)
				{
					bShadeChallengePassed = true;
					AddJournal(TEXT("缩影岩的阴影里，热浪暂时退去。你学会了在太阳下换影。"));
					SetToast(TEXT("换影成功 · 热暴露开始下降。"), 4.0f);
				}
			}
			else
			{
				Heat += (bHeadCovered ? 3.0f : 10.0f) * DeltaSeconds * HeatScale;
				ShadeHoldSeconds = 0.0f;
			}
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
		if (Adv && bCChallenge)
		{
			Adv->CShadeFails++;
			Adv->CPhase = 1;
			Adv->COverheadTimer = 0.0f;
			Adv->bCOverheadAnnounced = false;
			Adv->CNewShadeHold = 0.0f;
			Warmth = FMath::Max(Warmth, 62.0f);
			if (bHeadCovered)
			{
				bHeadCovered = false;
				Hero->SetHeadCovered(false);
			}
			SetSky(EThreeBodySky::Heat, false);
			const ThreeBodyAdventureNext::FRunConfig& Cfg = Adv->Config;
			const FVector RespawnGround = Adv->Checkpoint.bValid ? Adv->Checkpoint.GroundCm : Cfg.CPreShadeCm;
			const float RespawnYaw = Adv->Checkpoint.bValid ? Adv->Checkpoint.YawDeg : GetSpawnYawDeg(2);
			TeleportHeroToGround(RespawnGround, RespawnYaw);
			if (Adv->CShadeFails >= 2)
			{
				Adv->bCAid = true;
				AddJournal(TEXT("热暴露达到 100：你在缩影岩前醒来。第二次失手后，烈日灼身增速降低（×0.75）。"));
				SetToast(TEXT("热暴露过度 · 已在缩影前复位；烈日稍缓，可先遮头再绕岩"), 4.2f);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_fail_2"));
			}
			else
			{
				AddJournal(TEXT("热暴露达到 100：你在缩影岩前醒来，皮卷仍在怀中。"));
				SetToast(TEXT("热暴露过度 · 已复位到缩影岩前（第 2 次失败会延长窗口）"), 3.8f);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_fail_once"));
			}
			return;
		}
		if (Adv && (Adv->LakeStage == 1 || Adv->LakeStage == 2))
		{
			Adv->LakeFails++;
			Adv->LakeSoakTimer = 0.0f;
			const ThreeBodyAdventureNext::FRunConfig& Cfg = Adv->Config;
			const FVector RespawnGround = Adv->Checkpoint.bValid ? Adv->Checkpoint.GroundCm : Cfg.LakeShelfCm;
			const float RespawnYaw = Adv->Checkpoint.bValid ? Adv->Checkpoint.YawDeg : 180.0f;
			if (Adv->LakeFails >= 2)
			{
				Adv->bLakeAid = true;
				AddJournal(TEXT("热暴露达到 100：你退回避暑湖岸干石架。第二次失手后，烈日灼身增速降低。"));
				SetToast(TEXT("热暴露过度 · 退回干石架；烈日稍缓，快入浅水"), 3.8f);
			}
			else
			{
				AddJournal(TEXT("热暴露达到 100：你退回避暑湖岸干石架，皮卷与木箱仍安放在原处。"));
				SetToast(TEXT("热暴露过度 · 退回干石架（先安置追随者与木箱再入浅水）"), 3.8f);
			}
			TeleportHeroToGround(RespawnGround, RespawnYaw);
			if (Adv->Checkpoint.bValid) SetSky(Adv->Checkpoint.Sky, false);
			return;
		}
		const int32 R = FindNearestRegion(HeroLoc);
		if (Adv && Adv->Checkpoint.bValid)
		{
			TeleportHeroToGround(Adv->Checkpoint.GroundCm, Adv->Checkpoint.YawDeg);
			SetSky(Adv->Checkpoint.Sky, false);
			Warmth = FMath::Max(Warmth, 45.0f);
			if (bHeadCovered != Adv->Checkpoint.bHeadCovered)
			{
				bHeadCovered = Adv->Checkpoint.bHeadCovered;
				Hero->SetHeadCovered(bHeadCovered);
			}
			AddJournal(TEXT("热暴露达到 100：你脱力倒下，在最近安全检查点醒来，皮卷仍随身携带。"));
			SetToast(TEXT("热暴露过度 · 已在最近安全点恢复"), 3.8f);
		}
		else
		{
			AddJournal(TEXT("热暴露达到 100：你脱力倒下，在最近安全点醒来。"));
			SetToast(TEXT("热暴露过度 · 已送回最近安全点"), 3.8f);
			TeleportHeroToGround(Director->SpawnGroundCm(R), GetSpawnYawDeg(R));
		}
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
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (Rate < 0.0f && Adv && Adv->WetTimer > 0.0f && Adv->Config.bValid)
	{
		// 湿衣前 12 秒散热加倍（策划案生存规则）；靠近火源时仍由火源正速率覆盖。
		Rate *= Adv->Config.WetDrainScale;
	}

	Warmth = FMath::Clamp(Warmth + Rate * DeltaSeconds, 0.0f, 100.0f);
	if (Warmth <= 0.01f)
	{
		if (RescueRemaining <= 0.0f) RescueRemaining = 6.0f;
		RescueRemaining -= DeltaSeconds;
		if (RescueRemaining <= 0.0f)
		{
			RescueRemaining = 0.0f;
			Warmth = 45.0f;
			Heat = FMath::Max(0.0f, Heat - 30.0f);
			bObserving = false;
			if (Adv && Adv->Checkpoint.bValid)
			{
				TeleportHeroToGround(Adv->Checkpoint.GroundCm, Adv->Checkpoint.YawDeg);
				SetSky(Adv->Checkpoint.Sky, false);
				Adv->WetTimer = 0.0f;
				AddJournal(TEXT("严寒夺走了最后一点体温……你在最近安全检查点醒来，皮卷仍在。"));
				SetToast(TEXT("失温昏迷 6 秒 · 已在检查点苏醒"), 3.8f);
			}
			else
			{
				const int32 R = FindNearestRegion(HeroLoc);
				AddJournal(TEXT("严寒夺走了最后一点体温……你在最近的安全点醒来。"));
				SetToast(TEXT("失温昏迷 6 秒 · 已在最近安全点苏醒"), 3.8f);
				TeleportHeroToGround(Director->SpawnGroundCm(R), GetSpawnYawDeg(R));
			}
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
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	const FVector HeroLoc = Hero->GetActorLocation();
	const float Half = Hero->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const FVector HeroA = HeroLoc - FVector(0.0f, 0.0f, Half * 0.82f);
	const FVector HeroB = HeroLoc + FVector(0.0f, 0.0f, Half * 0.82f);
	const float DustRadius = (Adv && Adv->Config.bValid) ? Adv->Config.PendulumDustRadiusCm : 0.0f;
	for (int32 I = 0; I < ThreeBodyWorldData::NumPendulums; ++I)
	{
		if (FVector::DistSquared2D(HeroLoc, Director->PendulumPivotCm(I)) > 3800.0f * 3800.0f) continue;
		const FVector Prev = Director->PendulumPrevBobCm(I);
		const FVector Curr = Director->PendulumBobCm(I);
		const float Dist = SweptBobDistance(Prev, Curr, HeroA, HeroB);
		const float HitDist = Director->PendulumBobRadiusCm(I) + Hero->GetCapsuleComponent()->GetScaledCapsuleRadius() * 0.82f;
		if (Dist >= HitDist + DustRadius) continue;
		if (Dist >= HitDist)
		{
			// 外层冲击尘浪：先被逼退，不累计直接撞击 Streak，也不扣体温；与近摆/绳队共用同一相位。
			if (Adv && Adv->PendulumDustCooldown <= 0.0f && PendulumHitCooldown <= 0.0f)
			{
				Adv->PendulumDustCooldown = FMath::Max(0.2f, Adv->Config.PendulumDustCooldownSeconds);
				FVector PushDust = HeroLoc - Curr;
				PushDust.Z = 0.0f;
				if (PushDust.IsNearlyZero(1.0f)) PushDust = FVector(1.0f, 0.0f, 0.0f);
				Hero->ApplyKnockback(PushDust, 540.0f);
				SetToast(TEXT("摆锤掠过的冲击尘浪把你推回石墩！"), 2.0f);
			}
			break;
		}
		if (PendulumHitCooldown > 0.0f) break;

		PendulumHitCooldown = 1.15f;
		PendulumStreakTimer = 4.2f;
		PendulumHitStreak++;
		if (Adv)
		{
			Adv->PendulumRecentHit = 1.6f;
			ThreeBodyAdventureNext::ResetPendulumCrossingAfterHit(*Adv);
		}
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
			if (Adv)
			{
				Adv->PendulumFails++;
				if (Adv->PendulumFails >= FMath::Max(1, Adv->Config.PendulumFailsForAid) && !Adv->bPendulumAid)
				{
					Adv->bPendulumAid = true;
					SetToast(TEXT("连续两次被摆锤击中 · 已回安全凹室；可改走南侧外围巡道"), 4.2f);
					AddJournal(TEXT("F 巨摆外环：连续两次被摆锤击中，你回到安全凹室；南侧外围巡道可作为替代路线。"));
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("f_fail_aid"));
				}
				else
				{
					AddJournal(TEXT("连续两次被摆锤击中：你被送回最近的安全凹室，可等摆球荡开再走或改走巡道。"));
					SetToast(TEXT("连续被摆锤击中 · 已回到最近安全凹室"), 3.8f);
				}
				const bool bSafeCp = Adv->Checkpoint.bValid
					&& ThreeBodyAdventureNext::IsSafePendulumCheckpointCm(*Adv, Adv->Checkpoint.GroundCm);
				if (bSafeCp)
				{
					TeleportHeroToGround(Adv->Checkpoint.GroundCm, Adv->Checkpoint.YawDeg);
					SetSky(Adv->Checkpoint.Sky, false);
				}
				else
				{
					// 若旧检查点不在安全凹室/安全距离，强制回到安全凹室，避免复活即被摆球扫中。
					const float D1 = ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Adv->Config.FAlcove1Cm);
					const float D2 = ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Adv->Config.FAlcove2Cm);
					const FVector SafeGround = (D1 <= D2) ? Adv->Config.FAlcove1Cm : Adv->Config.FAlcove2Cm;
					TeleportHeroToGround(SafeGround, static_cast<float>(Hero->GetActorRotation().Yaw));
				}
			}
			else
			{
				AddJournal(TEXT("连续两次被摆锤击中：你被送回最近的安全凹室。"));
				SetToast(TEXT("连续被摆锤击中 · 已送回最近安全凹室"), 3.8f);
				TeleportHeroToGround(Director->SpawnGroundCm(R), GetSpawnYawDeg(R));
			}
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
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(World);
	if (Adv && Adv->bFollowerOnShelf && Director)
	{
		// D–E 湖岸避热：追随者暂留干石架，不跟随入水，不重生成第二名追随者。
		FollowerGroundCm = Adv->Config.LakeFollowerCm;
		Director->PlaceFigure(EThreeBodyFigure::Follower, FollowerGroundCm, 155.0f);
	}
	else if (!bFollowerAtH)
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
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (Adv && Adv->bFollowerOnShelf && Director)
	{
		FollowerGroundCm = Adv->Config.LakeFollowerCm;
		Director->PlaceFigure(EThreeBodyFigure::Follower, FollowerGroundCm, 155.0f);
	}
	else if (!bFollowerAtH)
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
	if (ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld()))
	{
		// 传送/复位只清瞬态动作，不清 A–H 进度、已解锁捷径或随身皮卷。
		Adv->TraverseKind = 0;
		Adv->TraverseTime = 0.0f;
		Adv->TraverseDuration = 0.0f;
		Adv->TraversePoints.Reset();
		Adv->CurrentIceZone = -1;
		Adv->ThinIceTimer = 0.0f;
		Adv->PatrolLowTimer = 0.0f;
		ThreeBodyAdventureNext::ClearTransientGateSides(*Adv);
	}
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
	const ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (Adv && Adv->TraverseKind != 0)
	{
		OutPrompt = TEXT("正在攀行…");
		return false;
	}
	if (bObserving)
	{
		OutPrompt = TEXT("观测中… 保持站立");
		return false;
	}
	const FVector HeroLoc = Hero->GetActorLocation();
	const FVector HeroFeet = Hero->GetFeetLocation();

	// 0) 终局回殿复命：庆典后在王宫洞门/纣王附近优先于入殿与普通交互。
	if (Adv && Adv->bCelebrationDone && !bEndingSeen && Adv->GateStage >= 4)
	{
		const FVector KingLoc = Director->FigureGroundCm(EThreeBodyFigure::King);
		if (FVector::Dist2D(HeroLoc, KingLoc) < 1100.0f)
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyAdventureNext::Idx_G_FINAL_AUDIENCE;
			if (Adv->FinalAudienceStep == 0) OutPrompt = TEXT("回殿复命 · 向纣王禀报第八夜（E）");
			else if (Adv->FinalAudienceStep == 1) OutPrompt = TEXT("回殿复命 · 听周文王最后的推演（E）");
			else OutPrompt = TEXT("回殿复命 · 见证三颗飞星与脱水令（E）");
			return true;
		}
	}

	// 1) 王宫洞门 / 门卫 / 殿内占卜
	{
		float Forward = 0.0f, Lateral = 0.0f;
		Director->PortalLocalMeters(HeroLoc, Forward, Lateral);
		const float FeetY = HeroFeet.Z;
		const bool bAtPortal = FMath::Abs(Lateral) < 2.2f && Forward > 0.30f && Forward < 2.30f
			&& FMath::Abs(FeetY - PyramidGround * 100.0f) < 900.0f;
		if (bAtPortal)
		{
			const int32 GateStage = Adv ? Adv->GateStage : 1;
			if (GateStage == 0)
			{
				OutKind = EThreeBodyInteract::OpenPortal;
				OutPrompt = TEXT("王宫矮门 · 先到殿前向门卫/纣王通报（E）");
				return true;
			}
			if (GateStage == 1)
			{
				OutKind = EThreeBodyInteract::OpenPortal;
				OutPrompt = !Hero->IsCrouchActive()
					? TEXT("王宫矮门 · 按 C 俯身，再按 E 入殿")
					: TEXT("俯身穿过矮门，沿长隧入殿（E）");
				return true;
			}
			if (GateStage == 2)
			{
				OutKind = EThreeBodyInteract::OpenPortal;
				if (Adv && Adv->GateTransitTimer > 0.0f)
				{
					OutPrompt = TEXT("长隧中… 火把一盏盏退到身后");
				}
				else if (ProphecyStage < 6)
				{
					OutPrompt = FString::Printf(TEXT("殿内 · 观察阴阳图与鼎火，推进占卜验证 %d/6（E）"), ProphecyStage + 1);
				}
				else
				{
					OutPrompt = TEXT("浸泡令下 · 按 C 俯身原路退出矮门（E）");
				}
				return true;
			}
			if (GateStage == 3)
			{
				OutKind = EThreeBodyInteract::OpenPortal;
				OutPrompt = !Hero->IsCrouchActive()
					? TEXT("浸泡令下 · 按 C 俯身，再按 E 原路退出矮门")
					: TEXT("俯身沿长隧原路退出矮门（E）");
				return true;
			}
		}
		// 门卫/纣王通报：GateStage==0 时靠近殿前纣王或洞口守卫。
		if (Adv && Adv->GateStage == 0)
		{
			const FVector KingLoc = Director->FigureGroundCm(EThreeBodyFigure::King);
			const bool bNearKing = FVector::Dist2D(HeroLoc, KingLoc) < 780.0f;
			const bool bNearPortalOuter = Forward > 1.2f && Forward < 12.0f && FMath::Abs(Lateral) < 4.0f
				&& FMath::Abs(FeetY - PyramidGround * 100.0f) < 900.0f;
			if (bNearKing || bNearPortalOuter)
			{
				OutKind = EThreeBodyInteract::TalkWenwang;
				OutIndex = ThreeBodyAdventureNext::Idx_G_REPORT;
				OutPrompt = Adv->bPendulumPassed
					? TEXT("向门卫与纣王通报来意（E）")
					: TEXT("向门卫询问入城（需先走通 F 巨摆阵或外围巡道）（E）");
				return true;
			}
		}
	}

	// 2) E 双星观测（先完成避暑湖岸事件才可开始）
	if (ObserveCount < ObserveTarget && FVector::Dist2D(HeroLoc, Director->StarPlatformCenterCm()) < 1750.0f)
	{
		OutKind = EThreeBodyInteract::ObserveStars;
		if (Adv && Adv->LakeStage < 3)
		{
			OutPrompt = TEXT("避暑湖岸尚未完成：先安置干石架、入浅水避热并取回皮卷木箱");
		}
		else if (!bShadeChallengePassed)
		{
			OutPrompt = TEXT("先在 C 缩影岩完成两段换影");
		}
		else
		{
			OutPrompt = (ObserveCount == 0) ? TEXT("观测双星 · 第一次（E）") : TEXT("观测双星 · 第二次（E）");
		}
		return true;
	}

	// 3) H 干仓：卸下皮卷 / 搬起皮卷（原逻辑保留）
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

	// 4) H 湖岸：复苏追随者（占卜完成并退出洞门/湖面解冻后；先搬入至少 2 捆皮卷，两段查看/扶起）
	if (bProphecyComplete && (!Adv || Adv->GateStage >= 4) && !bFollowerRevived && FVector::Dist2D(HeroLoc, Director->FollowerHGroundCm()) < 560.0f)
	{
		OutKind = EThreeBodyInteract::ReviveFollower;
		if (Adv && DeliveredScrolls < Adv->Config.ReviveScrollsRequired)
		{
			OutPrompt = FString::Printf(TEXT("先帮干仓搬入至少 %d 捆皮卷（当前 %d/10），再查看湖边双结皮卷"),
				Adv->Config.ReviveScrollsRequired, DeliveredScrolls);
		}
		else if (Adv && Adv->HReviveStage == 0)
		{
			OutPrompt = TEXT("查看湖边带双结的皮卷与追随者（E）");
		}
		else
		{
			OutPrompt = TEXT("扶起追随者并喂下清水（E）");
		}
		return true;
	}

	// 4b) H 第八夜庆典：干仓广场中央。
	if (Adv && bFollowerRevived && !Adv->bCelebrationDone && !bCarryingScroll && FVector::Dist2D(HeroLoc, PlazaCenter) < 720.0f)
	{
		OutKind = EThreeBodyInteract::TalkWenwang;
		OutIndex = ThreeBodyAdventureNext::Idx_H_CELEBRATION;
		OutPrompt = TEXT("第八夜庆典 · 在干仓广场中央等候日出（E）");
		return true;
	}

	// 5a) A 周文王身旁的五层流沙木箱（保留原优先级与提示）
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

	// 7) B 营火（保留原打火流程与提示；点燃后不再出现打火交互）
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

	// 8) C 缩影岩：换影前/中蒙皮遮头；交接后不再抢占岩脚 E 键。
	if (Adv && Adv->CPhase >= 1 && Adv->CPhase <= 3 && !bShadeChallengePassed
		&& FVector::Dist2D(HeroLoc, FVector(-298.5f * 100.0f, 149.0f * 100.0f, 0.0f)) < 3400.0f)
	{
		OutKind = EThreeBodyInteract::ToggleHeadCover;
		OutPrompt = bHeadCovered ? TEXT("放下蒙皮遮头（E）") : TEXT("蒙皮遮头，减缓烈日灼晒（E）");
		return true;
	}

	// 8b) C 岩脚交接皮卷（日落后三人在岩旁，范围内可按 E 分段听承诺并交接）
	if (Adv && Adv->CPhase == 4 && !Adv->bScrollWithPlayer && FVector::Dist2D(HeroLoc, Adv->Config.CHandoffCm) < 1150.0f)
	{
		OutKind = EThreeBodyInteract::TalkWenwang;
		OutIndex = ThreeBodyAdventureNext::IdxC_HANDOFF;
		OutPrompt = (Adv->CHandoffStep >= 3)
			? TEXT("接过周文王卷好的皮卷（E）")
			: FString::Printf(TEXT("岩脚 · 听断粮与承诺（第 %d/4 段，E）"), FMath::Clamp(Adv->CHandoffStep + 1, 1, 4));
		return true;
	}
	if (bShadeChallengePassed && Adv && Adv->CPhase >= 4 && !Adv->bScrollWithPlayer && !Adv->bScrollStored
		&& FVector::Dist2D(HeroLoc, Adv->Config.CHandoffCm) < 1150.0f)
	{
		OutKind = EThreeBodyInteract::TalkWenwang;
		OutIndex = ThreeBodyAdventureNext::IdxC_HANDOFF;
		OutPrompt = TEXT("岩脚 · 听周文王交代并接过皮卷（E）");
		return true;
	}

	// 8c) D–E 避暑湖岸干石架：安置追随者 / 卸下木箱皮卷 / 取回
	if (Adv && FVector::Dist2D(HeroLoc, Adv->Config.LakeShelfCm) < 520.0f)
	{
		if (Adv->LakeStage == 1 && !(Adv->bFollowerOnShelf && Adv->bBoxOnShelf))
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyAdventureNext::IdxC_Lakeshelf;
			OutPrompt = !Adv->bFollowerOnShelf
				? TEXT("把追随者安置到高于水位的干石架（E）")
				: TEXT("卸下周文王的木箱与皮卷（E）");
			return true;
		}
		if (Adv->LakeStage == 2 && Adv->bBoxOnShelf)
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyAdventureNext::IdxC_Lakeshelf;
			OutPrompt = TEXT("从干石架取回皮卷与木箱（E）");
			return true;
		}
	}

	// 8d) 下层冰沟干柴束
	if (Adv && !Adv->bLowerKindlingTaken && FVector::Dist2D(HeroLoc, Adv->Config.LowerKindlingCm) < 340.0f)
	{
		OutKind = EThreeBodyInteract::TalkWenwang;
		OutIndex = ThreeBodyAdventureNext::Idx_LOWER_KINDLING;
		OutPrompt = TEXT("拾起下路干燥的柴束（E）");
		return true;
	}

	// 8e) 绳梯上下端：拉开卡住的绳梯 / 放下绳梯 / 攀上（下）
	if (Adv)
	{
		const bool bNearFoot = FVector::Dist2D(HeroLoc, Adv->Config.LadderFootCm) < 380.0f;
		const bool bNearTop = FVector::Dist2D(HeroLoc, Adv->Config.LadderTopCm) < 380.0f;
		if (bNearFoot || bNearTop)
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyAdventureNext::Idx_LADDER;
			if (!Adv->bLadderUnlocked)
			{
				OutPrompt = bNearFoot ? TEXT("拉开卡在谷底崖壁的绳梯（E）") : TEXT("从上层放下卡住的绳梯（E）");
			}
			else
			{
				OutPrompt = bNearFoot ? TEXT("攀绳梯上到中层台地（E）") : TEXT("沿绳梯下到冰沟谷底（E）");
			}
			return true;
		}
	}

	// 8f) C–D 上层岩缝：岩阶翻越 / 抓边上攀（也可在附近按空格起跳完成）
	if (Adv && Adv->CPhase >= 5 && !ThreeBodyAdventureNext::IsRiftRouteDone(*Adv))
	{
		if (!Adv->bUpperStepDone && FVector::Dist2D(HeroLoc, Adv->Config.UpperAnchor1Cm) < 360.0f)
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyAdventureNext::Idx_UPPER_ANCHOR;
			OutPrompt = TEXT("上层岩阶 · 按 E 翻越（或按空格起跳）");
			return true;
		}
		if (!Adv->bUpperClimbDone && FVector::Dist2D(HeroLoc, Adv->Config.UpperAnchor2Cm) < 360.0f)
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyAdventureNext::Idx_UPPER_ANCHOR;
			OutPrompt = TEXT("上层抓边 · 按 E 上攀（或按空格起跳）");
			return true;
		}
	}

	// 8g) F 塔脚凹室听号子 / 南侧巡道检修台
	if (Adv)
	{
		if (!Adv->bPendulumObserved && FVector::Dist2D(HeroLoc, Adv->Config.FAlcove1Cm) < 460.0f)
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyAdventureNext::Idx_F_OBSERVE;
			OutPrompt = TEXT("在塔脚安全凹室静听摆阵号子与节律（E）");
			return true;
		}
		if (!Adv->bPatrolClimbDone && FVector::Dist2D(HeroLoc, Adv->Config.PatrolClimbCm) < 440.0f)
		{
			OutKind = EThreeBodyInteract::TalkWenwang;
			OutIndex = ThreeBodyAdventureNext::Idx_F_PATROL_CLIMB;
			OutPrompt = TEXT("借撑木攀上检修台俯瞰同步巨摆（E）");
			return true;
		}
	}

	// 9) 周文王：多轮对话 / 同行（兜底优先级，保证不抢占火场/木箱/岩脚等具体交互）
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
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (Adv && Adv->ProphecyCooldown > 0.0f)
	{
		SetToast(TEXT("先看清鼎火与顶孔光斑的变化，稍候再继续占卜。"), 1.4f);
		return;
	}
	if (ProphecyStage >= 6)
	{
		SetToast(TEXT("占卜已验证：长恒纪元三年九个月；浸泡令已下。按 C 俯身沿原路退出矮门。"), 4.2f);
		if (Adv) Adv->GateStage = 3;
		return;
	}
	const int32 Cur = ProphecyStage;
	ProphecyStage++;
	if (Adv)
	{
		Adv->ProphecyCooldown = FMath::Max(0.2f, Adv->Config.ProphecyCooldownSeconds);
		const FString Key = FString::Printf(TEXT("g_prophecy_%d"), ProphecyStage);
		ThreeBodyAdventureNext::FDialogueLine First;
		if (ThreeBodyAdventureNext::GetGroupLine(Adv->Config, Key, 0, First))
		{
			const FString Text = ThreeBodyAdventureNext::FormatDialogueLine(First);
			AddJournal(Text);
			SetToast(Text, 5.0f);
			Adv->LineQueue.Reset();
			const int32 Count = ThreeBodyAdventureNext::GetGroupLineCount(Adv->Config, Key);
			for (int32 I = 1; I < Count; ++I)
			{
				ThreeBodyAdventureNext::FDialogueLine L;
				if (ThreeBodyAdventureNext::GetGroupLine(Adv->Config, Key, I, L)) Adv->LineQueue.Add(L);
			}
			Adv->LineTimer = 3.4f;
		}
		else
		{
			const FString Line = FString::Printf(TEXT("纣王案前 · %s"), GProphecyLines[Cur]);
			AddJournal(Line);
			SetToast(Line, 5.0f);
		}
	}
	else
	{
		const FString Line = FString::Printf(TEXT("纣王案前 · %s"), GProphecyLines[Cur]);
		AddJournal(Line);
		SetToast(Line, 5.0f);
	}
	if (ProphecyStage >= 6)
	{
		bProphecyComplete = true;
		AddJournal(TEXT("六段预测全部印证：乱41日、恒5日、乱23日、恒18日、乱8日后，长恒纪元三年九个月；浸泡令下。"));
		SetToast(TEXT("占卜验证完成 · 浸泡令下：按 C 俯身，沿原路退出矮门（E）"), 5.4f);
		if (Adv)
		{
			Adv->GateStage = 3;
			Adv->GateActionCooldown = 0.5f;
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("g_prophecy_done"));
			Adv->LineTimer = 3.2f;
		}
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
	SetSky(EThreeBodySky::Night, false);
	AddJournal(TEXT("终局：庆典之后的第八夜，太阳再也没有升起来；计时器指向的日出时刻已过，地平线仍漆黑一片。"));
	AddJournal(TEXT("终局：周文王跪求纣王，大臣跌撞入殿高呼天上有三颗飞星；周文王说那意味着能把石头冻成粉末的漫长严寒。"));
	AddJournal(TEXT("终局：纣王下令『脱水——』，又无力地说『用文火』；洞门上方亮起 exit 标志，众人穿过长隧来到大雪纷飞的洞外。"));
	AddJournal(TEXT("终局：十天后下起干冰，又过十天下起淡蓝色固态氧氮；雪埋住了金字塔：下层水的雪，中层干冰的雪，上层固态氧、氮的雪。"));
	AddJournal(TEXT("终局：这一夜持续了四十八年，第 137 号文明在严寒中毁灭了，该文明进化至战国层次。文明的种子仍在，它将重新启动，欢迎您再次登录。"));
	SetToast(TEXT("长夜降临 · 第 137 号文明 · 四十八年（首章完成）"), 7.0f);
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
	ThreeBodyAdventureNext::FRunState* Adv = GetAdv(GetWorld());
	if (Adv && Adv->TraverseKind != 0)
	{
		SetToast(TEXT("正在攀行…"), 1.2f);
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

	const FVector HeroLoc = Hero->GetActorLocation();
	const FVector HeroFeet = Hero->GetFeetLocation();
	const float HeroYaw = static_cast<float>(Hero->GetActorRotation().Yaw);
	const ThreeBodyAdventureNext::FRunConfig* Cfg = Adv ? &Adv->Config : nullptr;
	auto ShowKeyLine = [&](const FString& Key, int32 LineIdx) -> bool
	{
		if (!Adv) return false;
		ThreeBodyAdventureNext::FDialogueLine L;
		if (!ThreeBodyAdventureNext::GetGroupLine(Adv->Config, Key, LineIdx, L)) return false;
		const FString Text = ThreeBodyAdventureNext::FormatDialogueLine(L);
		AddJournal(Text);
		SetToast(Text, L.Hold);
		return true;
	};
	auto ShowGroupAll = [&](const FString& Key) -> bool
	{
		if (!Adv) return false;
		const int32 Count = ThreeBodyAdventureNext::GetGroupLineCount(Adv->Config, Key);
		if (Count <= 0) return false;
		for (int32 I = 0; I < Count; ++I)
		{
			ThreeBodyAdventureNext::FDialogueLine L;
			if (ThreeBodyAdventureNext::GetGroupLine(Adv->Config, Key, I, L)) AddJournal(ThreeBodyAdventureNext::FormatDialogueLine(L));
		}
		return true;
	};
	auto SyncCarryVisual = [&]()
	{
		const bool bCanon = Adv && Adv->bScrollWithPlayer && !Adv->bScrollStored;
		Hero->SetCarryingScroll(bCarryingScroll || bCanon);
	};
	auto SaveCpHere = [&]()
	{
		if (Adv) ThreeBodyAdventureNext::SaveCheckpoint(Adv->Checkpoint, HeroFeet, HeroYaw, CurrentRegion, Sky, Warmth, Heat, bHeadCovered);
	};
	auto StartTraverse = [&](const FVector& EndGround, int32 Kind, float Duration, float YawEndDeg)
	{
		if (!Adv) return;
		Adv->TraverseKind = Kind;
		Adv->TraverseDuration = FMath::Max(0.15f, Duration);
		Adv->TraverseTime = 0.0f;
		Adv->TraversePoints.Reset();
		Adv->TraversePoints.Add(HeroFeet);
		Adv->TraversePoints.Add(EndGround);
		Adv->TraverseYawStart = HeroYaw;
		Adv->TraverseYawEnd = YawEndDeg;
		if (UCharacterMovementComponent* Move = Hero->GetCharacterMovement())
		{
			Move->StopMovementImmediately();
			Move->SetMovementMode(MOVE_None);
		}
	};
	auto CustomDebounce = [&]() -> bool
	{
		if (!Adv) return true;
		if (Adv->PressCooldown > 0.0f) return false;
		Adv->PressCooldown = Cfg ? Cfg->PressDebounceSeconds : 0.3f;
		return true;
	};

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
			AddJournal(TEXT("枯树下的营火重新燃起，暖意驱散了寒气，追随者却提出烧脱水者取暖。"));
			SetToast(TEXT("第 3 次打火点燃引火物！转身背火、按 C 蹲下或到背风侧（火堆东南）回暖更快"), 5.2f);
			if (Adv)
			{
				if (!Adv->bBFireLitSeen)
				{
					Adv->bBFireLitSeen = true;
					const bool bFireLineIdle = (Adv->LineQueue.Num() == 0 && Adv->LineTimer <= 0.0f);
					const int32 AddedLines = ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("b_fire_lit"), false);
					if (bFireLineIdle && AddedLines > 0) Adv->LineTimer = 2.8f;
				}
				SaveCpHere();
			}
		}
		break;
	}

	case EThreeBodyInteract::TalkWenwang:
	{
		if (Index == ThreeBodyBoxObs::BoxInteractIndex)
		{
			const ThreeBodyBoxObs::FAction BoxAction = ThreeBodyBoxObs::Press(GetWorld());
			if (!BoxAction.Journal.IsEmpty()) AddJournal(BoxAction.Journal);
			if (!BoxAction.Toast.IsEmpty()) SetToast(BoxAction.Toast, BoxAction.ToastSeconds);
			break;
		}
		if (Index >= ThreeBodyAdventureNext::IdxCustomBase)
		{
			if (!Adv) break;
			if (!CustomDebounce()) break;
			switch (Index)
			{
			case ThreeBodyAdventureNext::IdxC_HANDOFF:
			{
				if (!Cfg || (Adv->CPhase == 5 && Adv->bScrollWithPlayer)) break;
				const int32 Step = FMath::Clamp(Adv->CHandoffStep, 0, 3);
				ShowKeyLine(TEXT("c_handoff"), Step);
				if (Step < 3)
				{
					Adv->CHandoffStep = Step + 1;
					AddJournal(TEXT("C 缩影岩：追随者确认断粮，追问脱水后会不会被丢下；周文王许下带他到朝歌的承诺。"));
				}
				else
				{
					Adv->CHandoffStep = 4;
					Adv->CPhase = 5;
					Adv->bScrollWithPlayer = true;
					Adv->bScrollStored = false;
					SyncCarryVisual();
					AddJournal(TEXT("C 缩影岩：你接住周文王卷好的皮卷（追随者脱水后的轻卷），负重使平地速度变为 86%。"));
					SetToast(TEXT("皮卷已交接 · 负重 ×0.86；前往 D 石窗营地（上层岩缝或下层冰沟）"), 4.8f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_handoff_done"));
					Adv->LineTimer = 2.8f;
					SaveCpHere();
				}
				break;
			}
			case ThreeBodyAdventureNext::IdxC_Lakeshelf:
			{
				if (Adv->LakeStage == 1)
				{
					if (!Adv->bFollowerOnShelf)
					{
						Adv->bFollowerOnShelf = true;
						FollowerGroundCm = Cfg->LakeFollowerCm;
						Director->PlaceFigure(EThreeBodyFigure::Follower, FollowerGroundCm, 155.0f);
						AddJournal(TEXT("D→E 避暑湖：你把追随者安顿在高出水位的干石架上。"));
						SetToast(TEXT("追随者已安置 · 按 E 卸下周文王的木箱与皮卷"), 3.8f);
						SaveCpHere();
					}
					else if (!Adv->bBoxOnShelf)
					{
						Adv->bBoxOnShelf = true;
						Adv->bScrollStored = true;
						Adv->bScrollWithPlayer = false;
						SyncCarryVisual();
						AddJournal(TEXT("D→E 避暑湖：周文王在干石架卸下木箱，你把卷好的皮卷放稳在一旁。"));
						SetToast(TEXT("木箱与皮卷已安放 · 走入湖岸浅水保持 2.8 秒避热"), 4.0f);
						SaveCpHere();
					}
				}
				else if (Adv->LakeStage == 2 && Adv->bBoxOnShelf)
				{
					Adv->bBoxOnShelf = false;
					Adv->bFollowerOnShelf = false;
					Adv->bScrollStored = false;
					Adv->bScrollWithPlayer = true;
					Adv->LakeStage = 3;
					SyncCarryVisual();
					AddJournal(TEXT("D→E 避暑湖：你从干石架取回皮卷与木箱，追随者重新跟上，水退后的泥地仍湿冷。"));
					SetToast(TEXT("皮卷与木箱已取回 · 前往 E 双星台地（在观测石台旁按 E）"), 4.4f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("d_lake_retrieve"));
					Adv->LineTimer = 2.8f;
					SaveCpHere();
				}
				break;
			}
			case ThreeBodyAdventureNext::Idx_LOWER_KINDLING:
			{
				if (!Adv->bLowerKindlingTaken)
				{
					Adv->bLowerKindlingTaken = true;
					Warmth = FMath::Min(100.0f, Warmth + 6.0f);
					ShowKeyLine(TEXT("c_lower_kindling"), 0);
					AddJournal(TEXT("C→D 下层冰沟：拾起一束未受潮的干柴（支线探索回报，垫在背风处挡寒，体温 +6）。"));
					SaveCpHere();
				}
				break;
			}
			case ThreeBodyAdventureNext::Idx_LADDER:
			{
				const bool bNearFoot = ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg->LadderFootCm) < 380.0f;
				const bool bNearTop = ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg->LadderTopCm) < 380.0f;
				if (!bNearFoot && !bNearTop) break;
				if (!Adv->bLadderUnlocked)
				{
					Adv->bLadderUnlocked = true;
					AddJournal(bNearFoot
						? TEXT("C→D 下层冰沟：你拉开卡在崖壁的绳梯，绳梯垂到谷底，连上中层台地。")
						: TEXT("C→D 上层：你从崖口放下卡住的绳梯，绳梯一直垂到冰沟谷底。"));
					SetToast(TEXT("绳梯已连通上下层 · 在梯端按 E 攀上或下到谷底"), 4.2f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("c_ladder_unlock"));
					Adv->LineTimer = 2.8f;
					SaveCpHere();
				}
				else
				{
					const FVector EndGround = bNearFoot ? Cfg->LadderTopCm : Cfg->LadderFootCm;
					StartTraverse(EndGround, bNearFoot ? 3 : 4, Cfg->LadderTraverseSeconds, bNearFoot ? 100.0f : 280.0f);
					SetToast(TEXT("攀住绳梯，沿崖壁向上/向下…"), 2.0f);
				}
				break;
			}
			case ThreeBodyAdventureNext::Idx_UPPER_ANCHOR:
			{
				if (!Cfg) break;
				if (!Adv->bUpperStepDone && ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg->UpperAnchor1Cm) < 360.0f)
				{
					StartTraverse(Cfg->UpperAnchor1ToCm, 1, Cfg->VaultTraverseSeconds, -29.0f);
					SetToast(TEXT("撑住岩唇翻越…"), 1.8f);
				}
				else if (!Adv->bUpperClimbDone && ThreeBodyAdventureNext::Dist2DCm(HeroLoc, Cfg->UpperAnchor2Cm) < 360.0f)
				{
					StartTraverse(Cfg->UpperAnchor2ToCm, 2, Cfg->ClimbTraverseSeconds, 31.0f);
					SetToast(TEXT("抓住岩缝上攀…"), 1.8f);
				}
				break;
			}
			case ThreeBodyAdventureNext::Idx_F_OBSERVE:
			{
				if (!Adv->bPendulumObserved)
				{
					Adv->bPendulumObserved = true;
					AddJournal(TEXT("F 巨摆外环：号子记录——绳队约四秒一次合力，巨摆八秒一轮；等摆球荡向两侧再穿过两柱之间。"));
					SetToast(TEXT("号子节律已记下 · 等摆球荡开后穿过第一道巨摆线（或走南侧巡道）"), 4.8f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("f_rhythm_done"));
					Adv->LineTimer = 2.8f;
					SaveCpHere();
				}
				break;
			}
			case ThreeBodyAdventureNext::Idx_F_PATROL_CLIMB:
			{
				if (!Adv->bPatrolClimbDone)
				{
					StartTraverse(Cfg->PatrolClimbToCm, 5, Cfg->PatrolClimbSeconds, -71.0f);
					SetToast(TEXT("借撑木攀上检修台…"), 1.8f);
				}
				break;
			}
			case ThreeBodyAdventureNext::Idx_G_REPORT:
			{
				if (!Adv->bPendulumPassed)
				{
					SetToast(TEXT("门卫：摆阵的号子尚未走通——先回 F 穿过两道巨摆线，或走南侧外围巡道。"), 4.0f);
					break;
				}
				if (Adv->GateReportStep < 3)
				{
					const int32 Step = Adv->GateReportStep;
					ShowKeyLine(TEXT("g_report"), Step);
					Adv->GateReportStep++;
					if (Adv->GateReportStep >= 3)
					{
						Adv->GateStage = 1;
						AddJournal(TEXT("G 王宫洞门：纣王准你入殿占卜，门卫侧身让路，矮门上方的半落石闸只留一道低缝。"));
						SetToast(TEXT("已通报入殿 · 按 C 俯身，再按 E 穿过矮门沿长隧入殿"), 4.6f);
						ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("g_report_done"));
						Adv->LineTimer = 2.8f;
						SaveCpHere();
					}
				}
				break;
			}
			case ThreeBodyAdventureNext::Idx_H_CELEBRATION:
			{
				if (bFollowerRevived && !Adv->bCelebrationDone)
				{
					Adv->bCelebrationDone = true;
					Adv->SoakDay = 8;
					SetSky(EThreeBodySky::Night, false);
					AddJournal(TEXT("H 干仓湖岸：第八夜，大地上的篝火比天上的星星都密，所有人彻夜狂欢，迎接日出后的新生活。"));
					AddJournal(TEXT("H 干仓湖岸：但太阳再也没有升起来；各个方向的地平线仍是漆黑一片，寒冷在暗夜里压向大地。"));
					SetToast(TEXT("第八夜太阳没有升起 · 回 G 王宫洞门向纣王复命（E）"), 5.0f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("h_celebrate"));
					Adv->LineTimer = 2.8f;
					SaveCpHere();
				}
				break;
			}
			case ThreeBodyAdventureNext::Idx_G_FINAL_AUDIENCE:
			{
				if (Adv->bCelebrationDone && !bEndingSeen)
				{
					if (Adv->FinalAudienceCooldown > 0.0f) break;
					Adv->FinalAudienceCooldown = 0.65f;
					const int32 Step = FMath::Clamp(Adv->FinalAudienceStep, 0, 2);
					if (Step == 0)
					{
						if (!ShowGroupAll(TEXT("h_final_1"))) AddJournal(TEXT("周文王跪求纣王相信太阳会升起；纣王只叹道：『还是把鼎烧上吧。』"));
						SetToast(TEXT("回殿复命（1/3）· 周文王跪求纣王（E 继续）"), 4.4f);
					}
					else if (Step == 1)
					{
						if (!ShowGroupAll(TEXT("h_final_2"))) AddJournal(TEXT("大臣高呼天上有三颗飞星！周文王说这意味着漫长严寒；纣王下令『脱水——』。"));
						SetToast(TEXT("回殿复命（2/3）· 三颗飞星与脱水令（E 继续）"), 4.4f);
					}
					else
					{
						if (!ShowGroupAll(TEXT("h_final_3"))) AddJournal(TEXT("洞门上方出现 exit 标志，你穿过长隧来到大雪纷飞的洞外。"));
						TriggerEnding();
					}
					Adv->FinalAudienceStep = Step + 1;
				}
				break;
			}
			default:
				break;
			}
			break;
		}
		// 通用 / 原著多轮对话：未同行则开始同行并播放 a_follow；同行后按当前阶段选对话组，E 续句。
		if (!bCompanionsFollowing)
		{
			bCompanionsFollowing = true;
			DialogueCursor = 0;
			FString Line;
			bool bShown = false;
			if (Adv)
			{
				Adv->WenwangTalkKey = Adv->bBoxDoneSeen ? TEXT("a_follow") : TEXT("a_box_help");
				Adv->WenwangTalkCursor = 0;
				ThreeBodyAdventureNext::FDialogueLine L;
				if (ThreeBodyAdventureNext::GetGroupLine(Adv->Config, Adv->WenwangTalkKey, 0, L))
				{
					Line = ThreeBodyAdventureNext::FormatDialogueLine(L);
					Adv->WenwangTalkCursor = 1;
					bShown = true;
				}
			}
			if (!bShown)
			{
				Line = Adv->bBoxDoneSeen
					? TEXT("周文王：『沙漏每翻一次八小时，三次为一天。先学会躲开太阳，再谈朝歌。』")
					: TEXT("周文王：『先看木箱里的五层流沙，再谈同行。别把太阳当作方位。』");
			}
			AddJournal(Line);
			SetToast(Line, 4.8f);
			if (Adv && ThreeBodyAdventureNext::GetGroupLineCount(Adv->Config, Adv->WenwangTalkKey) > 1 && Adv->LineTimer <= 0.0f)
			{
				for (int32 I = 1; I < ThreeBodyAdventureNext::GetGroupLineCount(Adv->Config, Adv->WenwangTalkKey); ++I)
				{
					ThreeBodyAdventureNext::FDialogueLine L;
					if (ThreeBodyAdventureNext::GetGroupLine(Adv->Config, Adv->WenwangTalkKey, I, L)) Adv->LineQueue.Add(L);
				}
				Adv->LineTimer = 3.2f;
			}
			break;
		}
		if (Adv && Cfg)
		{
			const FString Key = ThreeBodyAdventureNext::PickWenwangTalkKey(*Adv, Adv->bBoxDoneSeen, IsFireLit(), bShadeChallengePassed,
				ObserveCount, bProphecyComplete, bFollowerRevived, CurrentRegion);
			if (Key != Adv->WenwangTalkKey)
			{
				Adv->WenwangTalkKey = Key;
				Adv->WenwangTalkCursor = 0;
			}
			const int32 Count = ThreeBodyAdventureNext::GetGroupLineCount(*Cfg, Key);
			if (Count > 0)
			{
				const int32 Idx = FMath::Clamp(Adv->WenwangTalkCursor, 0, Count - 1);
				ThreeBodyAdventureNext::FDialogueLine L;
				if (ThreeBodyAdventureNext::GetGroupLine(*Cfg, Key, Idx, L))
				{
					const FString Text = ThreeBodyAdventureNext::FormatDialogueLine(L);
					AddJournal(Text);
					SetToast(Text, L.Hold);
					Adv->WenwangTalkCursor++;
					if (Adv->WenwangTalkCursor >= Count && Key == TEXT("e_stars"))
					{
						Adv->bStarDialogDone = true;
						AddJournal(TEXT("E 双星台地：飞星与朝歌的预言已记入日志，队伍向巨摆外环进发。"));
					}
				}
				break;
			}
		}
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
	}

	case EThreeBodyInteract::ToggleHeadCover:
	{
		const bool bNew = !bHeadCovered;
		bHeadCovered = bNew;
		Hero->SetHeadCovered(bNew);
		SetToast(bNew ? TEXT("已用蒙皮遮头：烈日下热暴露 +3/s（阴影中仍会下降）") : TEXT("已放下蒙皮：烈日下热暴露 +10/s"), 2.8f);
		break;
	}

	case EThreeBodyInteract::ObserveStars:
	{
		if (!bShadeChallengePassed)
		{
			SetToast(TEXT("先在 C 缩影岩完成两段换影（旧影→过顶→新影），再观测双星。"), 3.2f);
			break;
		}
		if (Adv && Adv->LakeStage < 3)
		{
			SetToast(TEXT("先在 D→E 避暑湖岸安置追随者与木箱、入浅水避热并取回皮卷木箱。"), 3.8f);
			break;
		}
		if (ObserveCount >= ObserveTarget) break;
		bObserving = true;
		ObserveTimer = 0.0f;
		SetToast(TEXT("观测中… 保持站立 2 秒（移动会中断）"), 1.8f);
		break;
	}

	case EThreeBodyInteract::OpenPortal:
	{
		if (!Adv)
		{
			if (!Hero->IsCrouchActive())
			{
				SetToast(TEXT("门楣太低：按 C 俯身（蹲伏）后再按 E。"), 3.0f);
			}
			else
			{
				AdvanceProphecy();
			}
			break;
		}
		const int32 Stage = Adv->GateStage;
		if (Stage == 0)
		{
			SetToast(TEXT("门卫拦住去路：先到殿前向纣王/门卫通报来意（靠近殿前按 E）。"), 3.4f);
		}
		else if (Stage == 1)
		{
			if (!Hero->IsCrouchActive())
			{
				SetToast(TEXT("门楣太低：按 C 俯身（蹲伏）后再按 E。"), 3.0f);
				break;
			}
			if (Adv->GateActionCooldown > 0.0f) break;
			Adv->GateActionCooldown = 0.45f;
			Adv->GateStage = 2;
			Adv->GateTransitTimer = Cfg ? Cfg->GateTransitSeconds : 2.0f;
			Adv->ProphecyCooldown = 0.0f;
			ProphecyStage = 0;
			SetSky(EThreeBodySky::Night, false);
			AddJournal(TEXT("G 王宫洞门：你俯身钻过矮门，长隧窄而黑，间隔很远才有一枝火炬；身后只剩一小块亮斑。"));
			SetToast(TEXT("正在穿过长隧入殿…（稍候抵达鼎火与阴阳图）"), 3.0f);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("g_inside_intro"));
			Adv->LineTimer = 1.8f;
		}
		else if (Stage == 2)
		{
			if (Adv->GateTransitTimer > 0.0f)
			{
				SetToast(TEXT("长隧中……火把一盏盏退到身后。"), 1.4f);
				break;
			}
			if (ProphecyStage < 6)
			{
				AdvanceProphecy();
			}
			else
			{
				SetToast(TEXT("浸泡令已下：按 C 俯身，再按 E 沿原路退出矮门。"), 2.8f);
			}
		}
		else if (Stage == 3)
		{
			if (!Hero->IsCrouchActive())
			{
				SetToast(TEXT("门楣太低：按 C 俯身（蹲伏）后再按 E 沿原路退出矮门。"), 3.2f);
				break;
			}
			if (Adv->GateActionCooldown > 0.0f) break;
			Adv->GateActionCooldown = 0.45f;
			Adv->GateStage = 4;
			Thaw = 1.0f;
			SetSky(EThreeBodySky::Blue, false);
			MoveFollowerToH();
			AddJournal(TEXT("G 王宫洞门：浸泡令下，你俯身退出矮门。洞外已从黑夜化作晴昼，冰湖化开，干仓坡道挤满了人。"));
			SetToast(TEXT("洞外已从黑夜化作晴昼 · 前往 H 干仓湖岸（搬卷入仓、复苏追随者）"), 4.8f);
			ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("g_exit"));
			Adv->LineTimer = 2.8f;
			SaveCpHere();
		}
		else
		{
			SetToast(TEXT("浸泡令已下，干仓湖岸在等你（H）。"), 2.6f);
		}
		break;
	}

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
			SyncCarryVisual();
			DeliveredScrolls++;
			FString DayLine;
			if (Adv && Adv->SoakDay < DeliveredScrolls && DeliveredScrolls <= 8
				&& Adv->Config.SoakDayLines.IsValidIndex(DeliveredScrolls - 1))
			{
				Adv->SoakDay = DeliveredScrolls;
				DayLine = Adv->Config.SoakDayLines[DeliveredScrolls - 1];
				AddJournal(DayLine);
			}
			if (!bTransportUnlocked)
			{
				bTransportUnlocked = true;
				Director->SetTransportRouteVisible(true);
				AddJournal(TEXT("第一车皮卷入仓：推开石阶顶端的坍石，H ↔ F 运卷道开启。"));
				SetToast(TEXT("皮卷已入仓 · 解锁 H↔F 运卷道（地图白点线）"), 4.2f);
			}
			else
			{
				if (!DayLine.IsEmpty()) SetToast(DayLine, 4.4f);
				else SetToast(FString::Printf(TEXT("皮卷已入仓（%d / %d）"), DeliveredScrolls, ScrollTarget), 2.6f);
				if (DeliveredScrolls >= ScrollTarget) AddJournal(TEXT("十捆皮卷全部入仓，追随者一路看着你搬完最后一捆。"));
			}
			SaveCpHere();
		}
		break;

	case EThreeBodyInteract::ReviveFollower:
		if (!bFollowerRevived)
		{
			if (Adv)
			{
				if (Adv->GateStage < 4)
				{
					SetToast(TEXT("先按 C 俯身原路退出王宫矮门，回到晴昼下的 H 湖岸再复苏追随者。"), 3.4f);
					break;
				}
				const int32 Need = Cfg ? Cfg->ReviveScrollsRequired : 2;
				if (DeliveredScrolls < Need)
				{
					SetToast(FString::Printf(TEXT("先帮干仓搬入至少 %d 捆皮卷（当前 %d/10），再回来查看追随者。"), Need, DeliveredScrolls), 3.2f);
					break;
				}
				if (Adv->HReviveCooldown > 0.0f) break;
				Adv->HReviveCooldown = 0.35f;
				if (Adv->HReviveStage == 0)
				{
					Adv->HReviveStage = 1;
					AddJournal(TEXT("H 干仓湖岸：岸边那卷带双结的皮卷是周文王的追随者，干裂的卷皮仍有一丝起伏。"));
					SetToast(TEXT("已查看带双结的皮卷 · 按 E 喂下清水，扶起追随者"), 3.8f);
					ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("h_inspect"));
					Adv->LineTimer = 2.8f;
					break;
				}
				bFollowerRevived = true;
				Adv->HReviveStage = 2;
				AddJournal(TEXT("H 干仓湖岸：你把清水送到他嘴边，追随者重新抓住岸石，睁开眼睛。"));
				SetToast(TEXT("追随者已复苏 · 第八夜：到干仓广场中央参加庆典（E）"), 4.6f);
				ThreeBodyAdventureNext::EnqueueGroup(*Adv, TEXT("h_revive"));
				Adv->LineTimer = 2.8f;
				SaveCpHere();
			}
			else
			{
				bFollowerRevived = true;
				TriggerEnding();
			}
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
