#pragma once

// 朝歌之路 · AdventureNext 私有玩法实现（仅由 ThreeBodyGameModeBox.inl 包含，随 ThreeBodyGameMode.cpp 编译）。
// 约束：
//  - 不新增 UCLASS/USTRUCT/UENUM/UPROPERTY/UFUNCTION，不改任何头文件与类布局，适配 UE5.9 常驻编辑器 Live Coding；
//  - 不新增全局/静态对象或静态析构；所有运行期状态保存在现有 ThreeBodyBoxObs::FState::Adv 中，
//    随既有 GStates（按 World 的 FObjectKey 索引）创建与清理，字段只含值类型/FString/TArray/FVector，不保存 UObject 或裸指针；
//  - 仅使用工程现有数据（Generated/ThreeBodyWorldData）、现有角色/导演 API、现有 JSON 模块与引擎数学类型；
//  - 玩法数值、交互点与对话全部从 Content/Data/threebody-adventure-next.json 读取，文件缺失时回退到内置安全默认点。

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ThreeBody.h"
#include "ThreeBodyTypes.h"
#include "ThreeBodyMath.h"

namespace ThreeBodyAdventureNext
{
	// 复用现有 EThreeBodyInteract 枚举（不改 ThreeBodyTypes.h），用特殊 Index 区分 AdventureNext 上下文。
	inline constexpr int32 IdxCustomBase = 9100;
	inline constexpr int32 IdxC_HANDOFF = 9101;
	inline constexpr int32 IdxC_Lakeshelf = 9102;
	inline constexpr int32 Idx_LOWER_KINDLING = 9103;
	inline constexpr int32 Idx_LADDER = 9104;
	inline constexpr int32 Idx_UPPER_ANCHOR = 9105;
	inline constexpr int32 Idx_F_OBSERVE = 9106;
	inline constexpr int32 Idx_F_PATROL_CLIMB = 9107;
	inline constexpr int32 Idx_G_REPORT = 9108;
	inline constexpr int32 Idx_H_CELEBRATION = 9109;
	inline constexpr int32 Idx_G_FINAL_AUDIENCE = 9110;

	struct FDialogueLine
	{
		FString Speaker;
		FString Text;
		float Hold = 3.6f;
	};

	struct FGateDef
	{
		int32 PendulumIndex = 0;
		FVector2D Normal = FVector2D(0.0, 1.0);
		float HalfWidthM = 2.6f;
		float RangeM = 8.0f;
	};

	struct FIceZoneDef
	{
		FVector CenterCm = FVector::ZeroVector;
		float RadiusCm = 280.0f;
	};

	struct FCheckpoint
	{
		FString Session;
		bool bValid = false;
		FVector GroundCm = FVector::ZeroVector;
		float YawDeg = 0.0f;
		int32 Region = -1;
		EThreeBodySky Sky = EThreeBodySky::Dusk;
		float Warmth = 100.0f;
		float Heat = 0.0f;
		bool bHeadCovered = false;
	};

	struct FRunConfig
	{
		bool bValid = false;

		// ---- 数值起点（与策划案及离线校验报告一致）----
		float ShadeHoldSeconds = 2.0f;
		float CAidHeatScale = 0.75f;
		float CShadeOldRadiusM = 3.2f;
		float CShadeNewRadiusM = 3.2f;
		float COverheadWaitSeconds = 4.5f;
		float COverheadHeatPause = 65.0f;
		float COverheadHeatResume = 50.0f;
		float IceCrackSeconds = 1.5f;
		float IceAidExtraSeconds = 0.9f;
		float IceFailWarmthLoss = 8.0f;
		float LadderTraverseSeconds = 3.2f;
		float VaultTraverseSeconds = 0.85f;
		float ClimbTraverseSeconds = 1.05f;
		float PatrolClimbSeconds = 0.9f;
		float LakeSoakSeconds = 2.8f;
		float LakeCoolPerSec = 14.0f;
		float LakeTriggerRadiusM = 26.0f;
		float LakeZoneRadiusM = 175.0f;
		float LakeHeatRateScale = 0.75f;
		float WetClothesSeconds = 12.0f;
		float WetDrainScale = 2.0f;
		float PatrolLowHoldSeconds = 0.35f;
		float GateTransitSeconds = 2.0f;
		float ProphecyCooldownSeconds = 0.75f;
		float PressDebounceSeconds = 0.3f;
		float DialogueHoldSeconds = 3.6f;
		float PendulumDustRadiusCm = 150.0f;
		float PendulumDustCooldownSeconds = 0.9f;
		float CheckpointSampleSeconds = 0.3f;
		int32 ReviveScrollsRequired = 2;
		int32 PendulumFailsForAid = 2;

		// ---- 交互点（厘米，Z 为地形高度；静态导出地形，运行期不批量加载资产）----
		FVector CPreShadeCm;
		FVector CShadeOldCm;
		FVector CShadeNewCm;
		FVector CHandoffCm;
		FVector CNewSunDirUE = FVector(0.36f, -0.83f, 0.42f).GetSafeNormal();

		FVector UpperAnchor1Cm;
		FVector UpperAnchor1ToCm;
		FVector UpperAnchor2Cm;
		FVector UpperAnchor2ToCm;

		FVector LowerDryCheckpointCm;
		FVector LowerKindlingCm;
		FVector LowerExitCm;
		FVector LadderFootCm;
		FVector LadderTopCm;

		FVector LakeShelfCm;
		FVector LakeFollowerCm;
		FVector LakeShallowCm;

		FVector FAlcove1Cm;
		FVector FAlcove2Cm;
		FVector PatrolLowCm;
		FVector PatrolClimbCm;
		FVector PatrolClimbToCm;

		TArray<FGateDef> Gates;
		TArray<FIceZoneDef> IceZones;
	};

	struct FCrossGateRuntime
	{
		int32 PrevSide = 0;
		bool bDone = false;
	};

	struct FRunState
	{
		FRunConfig Config;

		// ---- 开场/对话队列 ----
		bool bBoxDoneSeen = false;
		bool bBFireLitSeen = false;
		FString WenwangTalkKey;
		int32 WenwangTalkCursor = 0;
		FString QueueSnapshot;
		int32 QueuedCount=0;
		float LineTimer = 0.0f;

		// ---- 通用冷却 ----
		float PressCooldown = 0.0f;
		float ProphecyCooldown = 0.0f;
		float GateActionCooldown = 0.0f;
		float HReviveCooldown = 0.0f;
		float FinalAudienceCooldown = 0.0f;
		float HintCooldown = 0.0f;
		float CMessageCooldown = 0.0f;

		// ---- 检查点 ----
		FCheckpoint Checkpoint;
		float CheckpointSampleTimer = 0.0f;

		// ---- C 缩影岩换影与交接 ----
		int32 CPhase = 0; // 0 未开始, 1 旧影 2 秒, 2 等过顶, 3 新影 2 秒, 4 岩脚交接, 5 已持卷
		bool bCHeatStarted = false;
		float COverheadTimer = 0.0f;
		bool bCOverheadAnnounced = false;
		float CNewShadeHold = 0.0f;
		int32 CShadeFails = 0;
		bool bCAid = false;
		int32 CHandoffStep = 0;
		bool bScrollWithPlayer = false;
		bool bScrollStored = false;

		// ---- C–D 断层双路 / 薄冰 / 绳梯 / 攀越 ----
		int32 RiftRoute = 0; // 0 未选, 1 上层, 2 下层, 3 绳梯捷径
		bool bUpperStepDone = false;
		bool bUpperClimbDone = false;
		bool bLowerIceCleared = false;
		bool bLadderUnlocked = false;
		bool bLadderUsed = false;
		bool bLowerKindlingTaken = false;
		uint32 IceZonesCrossed = 0;
		int32 CurrentIceZone = -1;
		float ThinIceTimer = 0.0f;
		int32 LowerIceFails = 0;
		bool bLowerIceAid = false;

		// ---- 受控攀行（E 翻越/上攀/绳梯/检修台）：平滑移动而非瞬移 ----
		int32 TraverseKind = 0; // 1 上层岩阶, 2 上层抓边, 3 绳梯上, 4 绳梯下, 5 检修台
		float TraverseTime = 0.0f;
		float TraverseDuration = 0.0f;
		TArray<FVector> TraversePoints;
		float TraverseYawStart = 0.0f;
		float TraverseYawEnd = 0.0f;

		// ---- D–E 避热湖岸 ----
		int32 LakeStage = 0; // 0 未开始, 1 安置并浅水避热, 2 暴热已退待取回, 3 完成
		bool bFollowerOnShelf = false;
		bool bBoxOnShelf = false;
		bool bLakeSoaked = false;
		float LakeSoakTimer = 0.0f;
		int32 LakeFails = 0;
		bool bLakeAid = false;
		float WetTimer = 0.0f;
		float LakeZoneWarnCooldown = 0.0f;

		// ---- E 双星 ----
		bool bStarDialogDone = false;

		// ---- F 巨摆阵 ----
		bool bPendulumObserved = false;
		bool bPendulumPassed = false;
		int32 PendulumCrossCount = 0;
		FCrossGateRuntime Gates[2];
		bool bPatrolLowDone = false;
		bool bPatrolClimbDone = false;
		bool bPatrolTaken = false;
		float PatrolLowTimer = 0.0f;
		float PendulumRecentHit = 0.0f;
		float PendulumDustCooldown = 0.0f;
		int32 PendulumFails = 0;
		bool bPendulumAid = false;

		// ---- G 王宫洞门 / 殿内占卜 ----
		int32 GateStage = 0; // 0 待通报, 1 已通报可入殿, 2 殿内占卜, 3 待退出, 4 已退出
		int32 GateReportStep = 0;
		float GateTransitTimer = 0.0f;
		bool bGateInsideIntroSeen = false;

		// ---- H 干仓湖岸 / 第八夜 / 回殿 ----
		int32 SoakDay = 0;
		int32 HReviveStage = 0;
		bool bCelebrationDone = false;
		int32 FinalAudienceStep = 0;
	};

	// ========================================================================
	// 基础几何 / 坐标
	// ========================================================================

	inline FVector GroundCmAt(float Xm, float Zm)
	{
		const float Ym = ThreeBody::TerrainHeightM(Xm, Zm);
		return FVector(static_cast<double>(Xm) * 100.0, static_cast<double>(Zm) * 100.0, static_cast<double>(Ym) * 100.0);
	}

	inline float Dist2DCm(const FVector& A, const FVector& B) {
		return static_cast<float>(FVector::Dist2D(A, B));
	}

	inline bool IsInIceZone(const FRunConfig& Cfg, const FVector& HeroLocCm, int32& OutZone)
	{
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("mode"),TEXT("ice"));
		TArray<TSharedPtr<FJsonValue>> Hero, Centers;
		Hero.Add(MakeShared<FJsonValueNumber>(HeroLocCm.X));
		Hero.Add(MakeShared<FJsonValueNumber>(HeroLocCm.Y));
		for (const auto& Ice : Cfg.IceZones)
		{
			Centers.Add(MakeShared<FJsonValueNumber>(Ice.CenterCm.X));
			Centers.Add(MakeShared<FJsonValueNumber>(Ice.CenterCm.Y));
			Centers.Add(MakeShared<FJsonValueNumber>(Ice.RadiusCm));
		}
		Input->SetArrayField(TEXT("hero"), Hero);
		Input->SetArrayField(TEXT("centers"), Centers);
		FString Index;
		OutZone=INDEX_NONE;
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("zones"),Input,Index)
			&& LexTryParseString(OutZone,*Index) && Cfg.IceZones.IsValidIndex(OutZone);
	}

	inline bool IsShallowHotWaterFeet(const FVector& FeetCm)
	{
		using namespace ThreeBodyWorldData;
		const float X = static_cast<float>(FeetCm.X * 0.01);
		const float Z = static_cast<float>(FeetCm.Y * 0.01);
		const float G = ThreeBody::TerrainHeightM(X, Z);
		const float Q = ThreeBody::LakeQ(HotWater, X, Z);
		const float Depth = G - HotWater.Y;
		auto Input = MakeShared<FJsonObject>();
		Input->SetNumberField(TEXT("q"), Q);
		Input->SetNumberField(TEXT("depth"), Depth);
		Input->SetBoolField(TEXT("deep"), ThreeBody::IsDeepWater(X, Z, G));
		Input->SetStringField(TEXT("mode"),TEXT("shallow"));
		FString Reply;
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("routestate"),Input,Reply) && Reply == TEXT("1");
	}

	inline bool IsOutsideLakeZone(const FVector& HeroLocCm, const FRunConfig& Cfg)
	{
		using namespace ThreeBodyWorldData;
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("mode"),TEXT("lake"));
		TArray<TSharedPtr<FJsonValue>> Hero, Center;
		Hero.Add(MakeShared<FJsonValueNumber>(HeroLocCm.X));
		Hero.Add(MakeShared<FJsonValueNumber>(HeroLocCm.Y));
		Center.Add(MakeShared<FJsonValueNumber>(static_cast<double>(HotWater.X) * 100.0));
		Center.Add(MakeShared<FJsonValueNumber>(static_cast<double>(HotWater.Z) * 100.0));
		Input->SetArrayField(TEXT("hero"), Hero);
		Input->SetArrayField(TEXT("center"), Center);
		Input->SetNumberField(TEXT("radius"),Cfg.LakeZoneRadiusM);
		FString Reply;
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("zones"),Input,Reply) && Reply==TEXT("1");
	}

	inline bool IsRiftRouteDone(const FRunState& S)
	{
		auto Input = MakeShared<FJsonObject>();
		Input->SetBoolField(TEXT("step"), S.bUpperStepDone);
		Input->SetBoolField(TEXT("climb"), S.bUpperClimbDone);
		Input->SetBoolField(TEXT("ice"), S.bLowerIceCleared);
		Input->SetBoolField(TEXT("ladder"), S.bLadderUsed);
		Input->SetNumberField(TEXT("route"),S.RiftRoute);
		Input->SetStringField(TEXT("mode"),TEXT("rift"));
		float Flags[1];
		return ThreeBodyRuleQuery::Read(TEXT("routestate"),Input,Flags) && (static_cast<int32>(Flags[0]) & 4);
	}

	inline bool ParseRunStateReply(const FString& Reply, TSharedPtr<FJsonObject>& OutRoot, TSharedPtr<FJsonObject>& OutState)
	{
		if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Reply), OutRoot) || !OutRoot.IsValid()) return false;
		bool bOk = false;
		if (!OutRoot->TryGetBoolField(TEXT("ok"), bOk) || !bOk) return false;
		const TSharedPtr<FJsonObject>* State = nullptr;
		if (!OutRoot->TryGetObjectField(TEXT("state"), State) || !State || !State->IsValid()) return false;
		OutState = *State;
		return true;
	}

	inline void ApplyRunStateSnapshot(FRunState& S, const TSharedPtr<FJsonObject>& Obj)
	{
		if (!Obj.IsValid()) return;
		auto Bool = [&](const TCHAR* Key, bool& Value) { bool X = false; if (Obj->TryGetBoolField(Key, X)) Value = X; };
		auto Int = [&](const TCHAR* Key, int32& Value) { double X = 0; if (Obj->TryGetNumberField(Key, X)) Value = static_cast<int32>(FMath::RoundToInt(X)); };
		auto Flt = [&](const TCHAR* Key, float& Value) { double X = 0; if (Obj->TryGetNumberField(Key, X)) Value = static_cast<float>(X); };
		auto U32 = [&](const TCHAR* Key, uint32& Value) { double X = 0; if (Obj->TryGetNumberField(Key, X)) Value = static_cast<uint32>(X); };
		auto Str = [&](const TCHAR* Key, FString& Value) { FString X; if (Obj->TryGetStringField(Key, X)) Value = X; };

		Bool(TEXT("bBoxDoneSeen"), S.bBoxDoneSeen);
		Bool(TEXT("bBFireLitSeen"), S.bBFireLitSeen);
		Str(TEXT("WenwangTalkKey"), S.WenwangTalkKey);
		Int(TEXT("WenwangTalkCursor"), S.WenwangTalkCursor);
		Flt(TEXT("LineTimer"), S.LineTimer);
		Flt(TEXT("PressCooldown"), S.PressCooldown);
		Flt(TEXT("ProphecyCooldown"), S.ProphecyCooldown);
		Flt(TEXT("GateActionCooldown"), S.GateActionCooldown);
		Flt(TEXT("HReviveCooldown"), S.HReviveCooldown);
		Flt(TEXT("FinalAudienceCooldown"), S.FinalAudienceCooldown);
		Flt(TEXT("HintCooldown"), S.HintCooldown);
		Flt(TEXT("CMessageCooldown"), S.CMessageCooldown);
		Int(TEXT("CPhase"), S.CPhase);
		Bool(TEXT("bCHeatStarted"), S.bCHeatStarted);
		Flt(TEXT("COverheadTimer"), S.COverheadTimer);
		Bool(TEXT("bCOverheadAnnounced"), S.bCOverheadAnnounced);
		Flt(TEXT("CNewShadeHold"), S.CNewShadeHold);
		Int(TEXT("CShadeFails"), S.CShadeFails);
		Bool(TEXT("bCAid"), S.bCAid);
		Int(TEXT("CHandoffStep"), S.CHandoffStep);
		Bool(TEXT("bScrollWithPlayer"), S.bScrollWithPlayer);
		Bool(TEXT("bScrollStored"), S.bScrollStored);
		Int(TEXT("RiftRoute"), S.RiftRoute);
		Bool(TEXT("bUpperStepDone"), S.bUpperStepDone);
		Bool(TEXT("bUpperClimbDone"), S.bUpperClimbDone);
		Bool(TEXT("bLowerIceCleared"), S.bLowerIceCleared);
		Bool(TEXT("bLadderUnlocked"), S.bLadderUnlocked);
		Bool(TEXT("bLadderUsed"), S.bLadderUsed);
		Bool(TEXT("bLowerKindlingTaken"), S.bLowerKindlingTaken);
		U32(TEXT("IceZonesCrossed"), S.IceZonesCrossed);
		Int(TEXT("CurrentIceZone"), S.CurrentIceZone);
		Flt(TEXT("ThinIceTimer"), S.ThinIceTimer);
		Int(TEXT("LowerIceFails"), S.LowerIceFails);
		Bool(TEXT("bLowerIceAid"), S.bLowerIceAid);
		Int(TEXT("TraverseKind"), S.TraverseKind);
		Flt(TEXT("TraverseTime"), S.TraverseTime);
		Flt(TEXT("TraverseDuration"), S.TraverseDuration);
		Flt(TEXT("TraverseYawStart"), S.TraverseYawStart);
		Flt(TEXT("TraverseYawEnd"), S.TraverseYawEnd);
		Int(TEXT("LakeStage"), S.LakeStage);
		Bool(TEXT("bFollowerOnShelf"), S.bFollowerOnShelf);
		Bool(TEXT("bBoxOnShelf"), S.bBoxOnShelf);
		Bool(TEXT("bLakeSoaked"), S.bLakeSoaked);
		Flt(TEXT("LakeSoakTimer"), S.LakeSoakTimer);
		Int(TEXT("LakeFails"), S.LakeFails);
		Bool(TEXT("bLakeAid"), S.bLakeAid);
		Flt(TEXT("WetTimer"), S.WetTimer);
		Flt(TEXT("LakeZoneWarnCooldown"), S.LakeZoneWarnCooldown);
		Bool(TEXT("bStarDialogDone"), S.bStarDialogDone);
		Bool(TEXT("bPendulumObserved"), S.bPendulumObserved);
		Bool(TEXT("bPendulumPassed"), S.bPendulumPassed);
		Int(TEXT("PendulumCrossCount"), S.PendulumCrossCount);
		Bool(TEXT("gate0"), S.Gates[0].bDone);
		Bool(TEXT("gate1"), S.Gates[1].bDone);
		Int(TEXT("gate0Prev"), S.Gates[0].PrevSide);
		Int(TEXT("gate1Prev"), S.Gates[1].PrevSide);
		Bool(TEXT("bPatrolLowDone"), S.bPatrolLowDone);
		Bool(TEXT("bPatrolClimbDone"), S.bPatrolClimbDone);
		Bool(TEXT("bPatrolTaken"), S.bPatrolTaken);
		Flt(TEXT("PatrolLowTimer"), S.PatrolLowTimer);
		Flt(TEXT("PendulumRecentHit"), S.PendulumRecentHit);
		Flt(TEXT("PendulumDustCooldown"), S.PendulumDustCooldown);
		Int(TEXT("PendulumFails"), S.PendulumFails);
		Bool(TEXT("bPendulumAid"), S.bPendulumAid);
		Int(TEXT("GateStage"), S.GateStage);
		Int(TEXT("GateReportStep"), S.GateReportStep);
		Flt(TEXT("GateTransitTimer"), S.GateTransitTimer);
		Bool(TEXT("bGateInsideIntroSeen"), S.bGateInsideIntroSeen);
		Int(TEXT("SoakDay"), S.SoakDay);
		Int(TEXT("HReviveStage"), S.HReviveStage);
		Bool(TEXT("bCelebrationDone"), S.bCelebrationDone);
		Int(TEXT("FinalAudienceStep"), S.FinalAudienceStep);
	}

	inline bool RunStateMode(FRunState& S, const TCHAR* Mode, const TSharedRef<FJsonObject>& Body, TSharedPtr<FJsonObject>* OutState = nullptr)
	{
		Body->SetStringField(TEXT("session"), S.Checkpoint.Session);
		Body->SetStringField(TEXT("mode"), Mode);
		FString Reply;
		TSharedPtr<FJsonObject> Root, State;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"), Body, Reply)
			|| !ParseRunStateReply(Reply, Root, State)) return false;
		ApplyRunStateSnapshot(S, State);
		if (OutState) *OutState = State;
		return true;
	}

	inline bool PatchRunState(FRunState& S, const TSharedRef<FJsonObject>& Fields)
	{
		auto Input = MakeShared<FJsonObject>();
		Input->SetObjectField(TEXT("fields"), Fields);
		return RunStateMode(S, TEXT("apply"), Input);
	}

	inline void ClearTransientGateSides(FRunState& S)
	{
		auto Input = MakeShared<FJsonObject>();
		if (!RunStateMode(S, TEXT("clearGates"), Input))
			UE_LOG(LogThreeBody, Warning, TEXT("[RunState] clearGates unavailable"));
	}

	// 直接撞击会清空尚未完成的穿摆进度（外层尘浪不清）；已走通巡道/摆阵后不撤销通行状态。
	inline void ResetPendulumCrossingAfterHit(FRunState& S)
	{
		auto Input = MakeShared<FJsonObject>();
		if (!RunStateMode(S, TEXT("resetCrossing"), Input))
			UE_LOG(LogThreeBody, Warning, TEXT("[RunState] resetCrossing unavailable"));
	}

	// 检查点不得落在任何巨摆扫掠带（摆球半径 + 胶囊半径 + 尘浪缓冲区）内。
	// 摆球在各自 (X, Z) 处沿 X 方向摆动，平面 Z=P.Z 固定；与 WorldDirector 的实时摆球同相。
	inline bool IsSafePendulumCheckpointCm(const FRunState& S, const FVector& GroundCm)
	{
		using namespace ThreeBodyWorldData;
		auto Input = MakeShared<FJsonObject>();
		Input->SetBoolField(TEXT("valid"), S.Config.bValid);
		Input->SetNumberField(TEXT("dust"), S.Config.PendulumDustRadiusCm);
		Input->SetNumberField(TEXT("heroX"), static_cast<float>(GroundCm.X * 0.01));
		Input->SetNumberField(TEXT("heroZ"), static_cast<float>(GroundCm.Y * 0.01));
		Input->SetNumberField(TEXT("amplitude"), PendulumAmplitude);
		TArray<TSharedPtr<FJsonValue>> PendulumRows;
		for (int32 I = 0; I < NumPendulums; ++I)
		{
			const FPendulumDef& P = Pendulums[I];
			PendulumRows.Add(MakeShared<FJsonValueNumber>(P.X));
			PendulumRows.Add(MakeShared<FJsonValueNumber>(P.Z));
			PendulumRows.Add(MakeShared<FJsonValueNumber>(P.BobRadius));
			PendulumRows.Add(MakeShared<FJsonValueNumber>(P.BobLocalY));
		}
		Input->SetArrayField(TEXT("pendulums"), PendulumRows);
		Input->SetStringField(TEXT("mode"),TEXT("checkpoint"));
		FString Reply;
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("routestate"),Input,Reply) && Reply == TEXT("1");
	}

	// 只在安全条件下保存检查点；由 GameMode 决定何时调用。
	inline void SaveCheckpoint(FCheckpoint& Cp, const FVector& FeetLocCm, float YawDeg, int32 Region,
		EThreeBodySky Sky, float Warmth, float Heat, bool bHeadCovered)
	{
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("session"),Cp.Session);
		TArray<TSharedPtr<FJsonValue>> Fields;
		const double Sample[]={FeetLocCm.X,FeetLocCm.Y,FeetLocCm.Z,YawDeg,static_cast<double>(Region),
			static_cast<double>(Sky),Warmth,Heat,bHeadCovered?1.:0.};
		for (double X : Sample) Fields.Add(MakeShared<FJsonValueNumber>(X));
		Input->SetArrayField(TEXT("point"),Fields);
		FString Snapshot;
		TArray<TSharedPtr<FJsonValue>> Out;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runCheckpoint"),Input,Snapshot)
			|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Snapshot),Out) || Out.Num()!=9) return;
		Cp.GroundCm=FVector(Out[0]->AsNumber(),Out[1]->AsNumber(),Out[2]->AsNumber());
		Cp.YawDeg=static_cast<float>(Out[3]->AsNumber());
		Cp.Region=static_cast<int32>(Out[4]->AsNumber());
		Cp.Sky=static_cast<EThreeBodySky>(static_cast<int32>(Out[5]->AsNumber()));
		Cp.Warmth=static_cast<float>(Out[6]->AsNumber());
		Cp.Heat=static_cast<float>(Out[7]->AsNumber());
		Cp.bHeadCovered=Out[8]->AsNumber()!=0;
		Cp.bValid=true;
	}

	// ========================================================================
	// 对话队列与查表
	// ========================================================================

	inline FString FormatDialogueLine(const FDialogueLine& L)
	{
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("speaker"), L.Speaker);
		Request->SetStringField(TEXT("text"), L.Text);
		FString Line;
		if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("dialogue"), Request, Line) && !Line.IsEmpty()) return Line;
		return L.Text;
	}

	inline bool DialogueExchange(FRunState& S, TSharedRef<FJsonObject> Request, FDialogueLine* Out=nullptr,
		int32* OutAdded=nullptr, bool* OutApplied=nullptr)
	{
		Request->SetStringField(TEXT("session"),S.Checkpoint.Session);
		Request->SetStringField(TEXT("snapshot"),S.QueueSnapshot);
		FString Reply;
		TSharedPtr<FJsonObject> Result;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("narrative"),Request,Reply)
			|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Reply),Result)
			|| !Result.IsValid() || !Result->GetBoolField(TEXT("ok"))) return false;
		S.QueueSnapshot=Result->GetStringField(TEXT("snapshot"));
		S.QueuedCount=static_cast<int32>(Result->GetNumberField(TEXT("count")));
		if (Out)
		{
			Out->Speaker=Result->GetStringField(TEXT("speaker"));
			Out->Text=Result->GetStringField(TEXT("text"));
			Out->Hold=static_cast<float>(Result->GetNumberField(TEXT("hold")));
		}
		if (OutAdded) *OutAdded=static_cast<int32>(Result->GetNumberField(TEXT("added")));
		if (OutApplied) *OutApplied=Result->GetNumberField(TEXT("applied"))!=0;
		return true;
	}

	// Dialogue groups live in managed AdventureConfig. Reload the normalized data after a
	// managed assembly reload so lookups and enqueueing keep working during PIE.
	inline bool EnsureAdventureConfig();

	inline bool RawGetGroupLine(const FString& Key, int32 Index, FDialogueLine& Out)
	{
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"), TEXT("line"));
		Request->SetStringField(TEXT("key"), Key);
		Request->SetNumberField(TEXT("index"), Index);
		FString Reply;
		TSharedPtr<FJsonObject> Root;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("adventure"), Request, Reply)
			|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Reply), Root) || !Root.IsValid()) return false;
		bool bOk = false;
		if (!Root->TryGetBoolField(TEXT("ok"), bOk) || !bOk) return false;
		Out = FDialogueLine();
		Out.Speaker = Root->GetStringField(TEXT("speaker"));
		Out.Text = Root->GetStringField(TEXT("text"));
		Out.Hold = static_cast<float>(Root->GetNumberField(TEXT("hold")));
		return true;
	}

	inline int32 RawGetGroupLineCount(const FString& Key)
	{
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"), TEXT("count"));
		Request->SetStringField(TEXT("key"), Key);
		FString Reply;
		int32 Count = 0;
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("adventure"), Request, Reply)
			&& LexTryParseString(Count, *Reply) && Count >= 0 ? Count : 0;
	}

	inline int32 EnqueueGroup(FRunState& S, const FString& Key, bool bReplace=true, int32 Start=0)
	{
		if (!EnsureAdventureConfig()) return 0;
		auto Request=MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"),TEXT("enqueueGroup"));
		Request->SetStringField(TEXT("key"),Key);
		Request->SetBoolField(TEXT("replace"),bReplace);
		Request->SetNumberField(TEXT("start"),Start);
		int32 Added=0;
		bool bApplied=false;
		if (!DialogueExchange(S,Request,nullptr,&Added,&bApplied)) return 0;
		if (bReplace && bApplied)
		{
			auto Patch=MakeShared<FJsonObject>();
			Patch->SetNumberField(TEXT("LineTimer"), 0.0);
			PatchRunState(S, Patch);
		}
		return Added;
	}

	inline bool GetGroupLine(const FString& Key, int32 Index, FDialogueLine& Out)
	{
		return EnsureAdventureConfig() && RawGetGroupLine(Key, Index, Out);
	}

	inline int32 GetGroupLineCount(const FString& Key)
	{
		return EnsureAdventureConfig() ? RawGetGroupLineCount(Key) : 0;
	}

	inline int32 GetSoakDayCount()
	{
		if (!EnsureAdventureConfig()) return 0;
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"), TEXT("dayCount"));
		FString Reply;
		int32 Count = 0;
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("adventure"), Request, Reply)
			&& LexTryParseString(Count, *Reply) && Count >= 0 ? Count : 0;
	}

	inline FString GetSoakDayLine(int32 Index)
	{
		if (!EnsureAdventureConfig()) return FString();
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"), TEXT("dayLine"));
		Request->SetNumberField(TEXT("index"), Index);
		FString Reply;
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("adventure"), Request, Reply) ? Reply : FString();
	}

	inline bool PopQueuedLine(FRunState& S, FDialogueLine& Out)
	{
		auto Request=MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"),TEXT("pop"));
		return DialogueExchange(S,Request,&Out);
	}

	// ========================================================================
	// F 巨摆穿越判定（使用真实 Pendulums 导出坐标与统一摆动相位）
	// ========================================================================

	inline void UpdatePendulumGateCrossings(FRunState& S, const FVector& HeroLocCm)
	{
		const int32 NumGates = FMath::Min(S.Config.Gates.Num(), 2);
		const double HeroX = HeroLocCm.X * 0.01, HeroZ = HeroLocCm.Y * 0.01;
		for (int32 I = 0; I < NumGates; ++I)
		{
			FCrossGateRuntime& RT = S.Gates[I];
			if (RT.bDone) continue;
			const FGateDef& Def = S.Config.Gates[I];
			const int32 PIdx = FMath::Clamp(Def.PendulumIndex, 0, ThreeBodyWorldData::NumPendulums - 1);
			const ThreeBodyWorldData::FPendulumDef& P = ThreeBodyWorldData::Pendulums[PIdx];
			auto Input = MakeShared<FJsonObject>();
			Input->SetStringField(TEXT("session"), S.Checkpoint.Session);
			Input->SetStringField(TEXT("mode"), TEXT("gate"));
			Input->SetNumberField(TEXT("gate"), I);
			Input->SetNumberField(TEXT("heroX"), HeroX);
			Input->SetNumberField(TEXT("heroZ"), HeroZ);
			Input->SetNumberField(TEXT("pendulumX"), P.X);
			Input->SetNumberField(TEXT("pendulumZ"), P.Z);
			Input->SetNumberField(TEXT("normalX"), Def.Normal.X);
			Input->SetNumberField(TEXT("normalZ"), Def.Normal.Y);
			Input->SetNumberField(TEXT("width"), Def.HalfWidthM);
			Input->SetNumberField(TEXT("range"), Def.RangeM);
			Input->SetBoolField(TEXT("hit"), S.PendulumRecentHit > 0.f);
			FString Reply;
			if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("runState"), Input, Reply)) continue;
			TArray<FString> Parts;
			int32 Side = 0, Done = 0, Count = 0;
			if (Reply.ParseIntoArray(Parts, TEXT("|"), false) != 3
				|| !LexTryParseString(Side, *Parts[0]) || Side < -1 || Side > 1
				|| !LexTryParseString(Done, *Parts[1]) || (Done != 0 && Done != 1)
				|| !LexTryParseString(Count, *Parts[2]) || Count < 0 || Count > 2) continue;
			RT.PrevSide = Side;
			if (Done == 1) RT.bDone = true;
			S.PendulumCrossCount = Count;
		}
	}

	// ========================================================================
	// 阶段对话键选择（供通用“与周文王交谈”使用）
	// ========================================================================

	inline FString PickWenwangTalkKey(const FRunState& S, bool bBoxDone, bool bFireLit, bool bShadePassed,
		int32 ObserveCount, bool bProphecyComplete, bool bFollowerRevived, int32 CurrentRegion)
	{
		auto State = MakeShared<FJsonObject>();
		State->SetBoolField(TEXT("box"), bBoxDone);
		State->SetBoolField(TEXT("fire"), bFireLit);
		State->SetBoolField(TEXT("shade"), bShadePassed);
		State->SetNumberField(TEXT("phase"), S.CPhase);
		State->SetBoolField(TEXT("rift"), IsRiftRouteDone(S));
		State->SetNumberField(TEXT("lake"), S.LakeStage);
		State->SetNumberField(TEXT("count"), ObserveCount);
		State->SetNumberField(TEXT("target"), ThreeBodyWorldData::ObserveTarget);
		State->SetBoolField(TEXT("stars"), S.bStarDialogDone);
		State->SetBoolField(TEXT("pendulum"), S.bPendulumPassed);
		State->SetNumberField(TEXT("region"), CurrentRegion);
		State->SetBoolField(TEXT("prophecy"), bProphecyComplete);
		State->SetNumberField(TEXT("gate"), S.GateStage);
		State->SetBoolField(TEXT("revived"), bFollowerRevived);
		State->SetBoolField(TEXT("celebrated"), S.bCelebrationDone);
		State->SetBoolField(TEXT("carrying"), S.bScrollWithPlayer);
		State->SetBoolField(TEXT("stored"), S.bScrollStored);
		FString Reply;
		if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("talk"), State, Reply) && !Reply.IsEmpty()) return Reply;
		return FString();
	}

	// ========================================================================
	// 默认回退数据（与 Content/Data/threebody-adventure-next.json 保持同一坐标/数值）
		// ========================================================================
	// 冒险数据由托管 AdventureConfig 归一化（默认值、校验、钳制、对话组、浸泡日文本）。
	// UE 只通过虚拟文件系统/打包读取源 JSON，并把规范化结果转换为带地形高度的坐标。
	// ========================================================================

	inline bool ReadConfigNum(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, float& Out)
	{
		double V = 0.0;
		if (Obj.IsValid() && Obj->TryGetNumberField(Key, V) && FMath::IsFinite(V))
		{
			Out = static_cast<float>(V);
			return true;
		}
		return false;
	}

	inline bool ReadConfigInt(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, int32& Out)
	{
		double V = 0.0;
		if (Obj.IsValid() && Obj->TryGetNumberField(Key, V) && FMath::IsFinite(V))
		{
			Out = FMath::RoundToInt(V);
			return true;
		}
		return false;
	}

	inline bool ReadConfigPoint(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 2) return false;
		double X = 0.0, Z = 0.0;
		if (!(*Arr)[0]->TryGetNumber(X) || !(*Arr)[1]->TryGetNumber(Z)
			|| !FMath::IsFinite(X) || !FMath::IsFinite(Z)) return false;
		Out = GroundCmAt(static_cast<float>(X), static_cast<float>(Z));
		return true;
	}

	inline bool LoadConfig(FRunConfig& Out)
	{
		Out = FRunConfig();
		const FString Path = FPaths::ProjectContentDir() / TEXT("Data/threebody-adventure-next.json");
		FString Source;
		const bool bPresent = FFileHelper::LoadFileToString(Source, *Path);
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"), TEXT("load"));
		Request->SetBoolField(TEXT("present"), bPresent);
		Request->SetStringField(TEXT("source"), bPresent ? Source : FString());
		FString Reply;
		TSharedPtr<FJsonObject> Root;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("adventure"), Request, Reply)
			|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Reply), Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Error, TEXT("[AdventureNext] 托管配置不可用：%s"), *Path);
			return false;
		}
		bool bOk = false, bLoaded = false;
		if (!Root->TryGetBoolField(TEXT("ok"), bOk) || !bOk)
		{
			UE_LOG(LogThreeBody, Error, TEXT("[AdventureNext] 托管配置响应非法：%s"), *Path);
			return false;
		}
		Root->TryGetBoolField(TEXT("loaded"), bLoaded);
		int32 GroupCount = 0, DayCount = 0;
		Root->TryGetNumberField(TEXT("groups"), GroupCount);
		Root->TryGetNumberField(TEXT("days"), DayCount);
		Out.bValid = bLoaded;

		const TSharedPtr<FJsonObject>* Tuning = nullptr;
		if (Root->TryGetObjectField(TEXT("tuning"), Tuning) && Tuning && Tuning->IsValid())
		{
			ReadConfigNum(*Tuning, TEXT("shade_hold_seconds"), Out.ShadeHoldSeconds);
			ReadConfigNum(*Tuning, TEXT("c_aid_heat_scale"), Out.CAidHeatScale);
			ReadConfigNum(*Tuning, TEXT("c_shade_old_radius_m"), Out.CShadeOldRadiusM);
			ReadConfigNum(*Tuning, TEXT("c_shade_new_radius_m"), Out.CShadeNewRadiusM);
			ReadConfigNum(*Tuning, TEXT("c_overhead_wait_seconds"), Out.COverheadWaitSeconds);
			ReadConfigNum(*Tuning, TEXT("c_overhead_heat_pause"), Out.COverheadHeatPause);
			ReadConfigNum(*Tuning, TEXT("c_overhead_heat_resume"), Out.COverheadHeatResume);
			ReadConfigNum(*Tuning, TEXT("ice_crack_seconds"), Out.IceCrackSeconds);
			ReadConfigNum(*Tuning, TEXT("ice_aid_extra_seconds"), Out.IceAidExtraSeconds);
			ReadConfigNum(*Tuning, TEXT("ice_fail_warmth_loss"), Out.IceFailWarmthLoss);
			ReadConfigNum(*Tuning, TEXT("ladder_traverse_seconds"), Out.LadderTraverseSeconds);
			ReadConfigNum(*Tuning, TEXT("vault_traverse_seconds"), Out.VaultTraverseSeconds);
			ReadConfigNum(*Tuning, TEXT("climb_traverse_seconds"), Out.ClimbTraverseSeconds);
			ReadConfigNum(*Tuning, TEXT("patrol_climb_seconds"), Out.PatrolClimbSeconds);
			ReadConfigNum(*Tuning, TEXT("lake_soak_seconds"), Out.LakeSoakSeconds);
			ReadConfigNum(*Tuning, TEXT("lake_cool_per_sec"), Out.LakeCoolPerSec);
			ReadConfigNum(*Tuning, TEXT("lake_trigger_radius_m"), Out.LakeTriggerRadiusM);
			ReadConfigNum(*Tuning, TEXT("lake_zone_radius_m"), Out.LakeZoneRadiusM);
			ReadConfigNum(*Tuning, TEXT("lake_heat_rate_scale"), Out.LakeHeatRateScale);
			ReadConfigNum(*Tuning, TEXT("wet_clothes_seconds"), Out.WetClothesSeconds);
			ReadConfigNum(*Tuning, TEXT("wet_drain_scale"), Out.WetDrainScale);
			ReadConfigNum(*Tuning, TEXT("patrol_low_hold_seconds"), Out.PatrolLowHoldSeconds);
			ReadConfigNum(*Tuning, TEXT("gate_transit_seconds"), Out.GateTransitSeconds);
			ReadConfigNum(*Tuning, TEXT("prophecy_cooldown_seconds"), Out.ProphecyCooldownSeconds);
			ReadConfigNum(*Tuning, TEXT("press_debounce_seconds"), Out.PressDebounceSeconds);
			ReadConfigNum(*Tuning, TEXT("dialogue_hold_seconds"), Out.DialogueHoldSeconds);
			ReadConfigNum(*Tuning, TEXT("pendulum_dust_radius_cm"), Out.PendulumDustRadiusCm);
			ReadConfigNum(*Tuning, TEXT("pendulum_dust_cooldown_seconds"), Out.PendulumDustCooldownSeconds);
			ReadConfigNum(*Tuning, TEXT("checkpoint_sample_seconds"), Out.CheckpointSampleSeconds);
			ReadConfigInt(*Tuning, TEXT("revive_scrolls_required"), Out.ReviveScrollsRequired);
			ReadConfigInt(*Tuning, TEXT("pendulum_fails_for_aid"), Out.PendulumFailsForAid);
		}

		const TSharedPtr<FJsonObject>* Points = nullptr;
		if (Root->TryGetObjectField(TEXT("points"), Points) && Points && Points->IsValid())
		{
			ReadConfigPoint(*Points, TEXT("c_pre_shade"), Out.CPreShadeCm);
			ReadConfigPoint(*Points, TEXT("c_shade_old"), Out.CShadeOldCm);
			ReadConfigPoint(*Points, TEXT("c_shade_new"), Out.CShadeNewCm);
			ReadConfigPoint(*Points, TEXT("c_handoff"), Out.CHandoffCm);
			ReadConfigPoint(*Points, TEXT("upper_anchor_1"), Out.UpperAnchor1Cm);
			ReadConfigPoint(*Points, TEXT("upper_anchor_1_to"), Out.UpperAnchor1ToCm);
			ReadConfigPoint(*Points, TEXT("upper_anchor_2"), Out.UpperAnchor2Cm);
			ReadConfigPoint(*Points, TEXT("upper_anchor_2_to"), Out.UpperAnchor2ToCm);
			ReadConfigPoint(*Points, TEXT("lower_dry_checkpoint"), Out.LowerDryCheckpointCm);
			ReadConfigPoint(*Points, TEXT("lower_kindling"), Out.LowerKindlingCm);
			ReadConfigPoint(*Points, TEXT("lower_exit"), Out.LowerExitCm);
			ReadConfigPoint(*Points, TEXT("ladder_foot"), Out.LadderFootCm);
			ReadConfigPoint(*Points, TEXT("ladder_top"), Out.LadderTopCm);
			ReadConfigPoint(*Points, TEXT("lake_shelf"), Out.LakeShelfCm);
			ReadConfigPoint(*Points, TEXT("lake_follower"), Out.LakeFollowerCm);
			ReadConfigPoint(*Points, TEXT("lake_shallow"), Out.LakeShallowCm);
			ReadConfigPoint(*Points, TEXT("f_alcove_1"), Out.FAlcove1Cm);
			ReadConfigPoint(*Points, TEXT("f_alcove_2"), Out.FAlcove2Cm);
			ReadConfigPoint(*Points, TEXT("patrol_low"), Out.PatrolLowCm);
			ReadConfigPoint(*Points, TEXT("patrol_climb"), Out.PatrolClimbCm);
			ReadConfigPoint(*Points, TEXT("patrol_climb_to"), Out.PatrolClimbToCm);

			const TArray<TSharedPtr<FJsonValue>>* SunArr = nullptr;
			if ((*Points)->TryGetArrayField(TEXT("c_new_sun_ue"), SunArr) && SunArr && SunArr->Num() >= 3)
			{
				double Sx = 0.0, Sy = 0.0, Sz = 0.0;
				if ((*SunArr)[0]->TryGetNumber(Sx) && (*SunArr)[1]->TryGetNumber(Sy) && (*SunArr)[2]->TryGetNumber(Sz)
					&& FMath::IsFinite(Sx) && FMath::IsFinite(Sy) && FMath::IsFinite(Sz))
				{
					Out.CNewSunDirUE = FVector(Sx, Sy, Sz);
				}
			}
		}

		const TArray<TSharedPtr<FJsonValue>>* GatesArr = nullptr;
		if (Root->TryGetArrayField(TEXT("f_gates"), GatesArr) && GatesArr && GatesArr->Num() > 0)
		{
			TArray<FGateDef> ParsedGates;
			for (const TSharedPtr<FJsonValue>& V : *GatesArr)
			{
				const TSharedPtr<FJsonObject> Obj = V.IsValid() ? V->AsObject() : nullptr;
				if (!Obj.IsValid()) continue;
				FGateDef Def;
				ReadConfigInt(Obj, TEXT("pendulum"), Def.PendulumIndex);
				ReadConfigNum(Obj, TEXT("half_width_m"), Def.HalfWidthM);
				ReadConfigNum(Obj, TEXT("range_m"), Def.RangeM);
				const TArray<TSharedPtr<FJsonValue>>* NArr = nullptr;
				if (Obj->TryGetArrayField(TEXT("normal"), NArr) && NArr && NArr->Num() >= 2)
				{
					double Nx = 0.0, Nz = 0.0;
					if ((*NArr)[0]->TryGetNumber(Nx) && (*NArr)[1]->TryGetNumber(Nz)
						&& FMath::IsFinite(Nx) && FMath::IsFinite(Nz))
					{
						Def.Normal = FVector2D(Nx, Nz);
					}
				}
				ParsedGates.Add(Def);
			}
			if (ParsedGates.Num() > 0) Out.Gates = MoveTemp(ParsedGates);
		}

		const TArray<TSharedPtr<FJsonValue>>* IceArr = nullptr;
		if (Root->TryGetArrayField(TEXT("ice_zones"), IceArr) && IceArr && IceArr->Num() > 0)
		{
			TArray<FIceZoneDef> Parsed;
			for (const TSharedPtr<FJsonValue>& V : *IceArr)
			{
				const TSharedPtr<FJsonObject> Obj = V.IsValid() ? V->AsObject() : nullptr;
				if (!Obj.IsValid()) continue;
				double X = 0.0, Z = 0.0, R = 0.0;
				if (Obj->TryGetNumberField(TEXT("x"), X) && Obj->TryGetNumberField(TEXT("z"), Z) && Obj->TryGetNumberField(TEXT("radius_m"), R))
				{
					FIceZoneDef ZDef;
					ZDef.CenterCm = GroundCmAt(static_cast<float>(X), static_cast<float>(Z));
					ZDef.RadiusCm = static_cast<float>(R) * 100.0f;
					Parsed.Add(ZDef);
				}
			}
			if (Parsed.Num() > 0) Out.IceZones = MoveTemp(Parsed);
		}

		if (bLoaded)
		{
			UE_LOG(LogThreeBody, Log, TEXT("[AdventureNext] 玩法数据已加载：%s（对话组 %d，浸泡日 %d，巨摆闸 %d，冰区 %d）。"),
				*Path, GroupCount, DayCount, Out.Gates.Num(), Out.IceZones.Num());
		}
		else
		{
			FString Reason;
			Root->TryGetStringField(TEXT("reason"), Reason);
			if (Reason == TEXT("missing"))
			{
				UE_LOG(LogThreeBody, Warning, TEXT("[AdventureNext] 玩法数据缺失：%s，使用托管内置回退点与数值（无扩展对话）。"), *Path);
			}
			else
			{
				UE_LOG(LogThreeBody, Warning, TEXT("[AdventureNext] 玩法数据解析失败：%s，使用托管内置回退点与数值。"), *Path);
			}
		}
		return true;
	}

	inline bool EnsureAdventureConfig()
	{
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"), TEXT("ready"));
		FString Reply;
		if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("adventure"), Request, Reply) && Reply == TEXT("1"))
			return true;
		FRunConfig Reloaded;
		return LoadConfig(Reloaded);
	}
}
