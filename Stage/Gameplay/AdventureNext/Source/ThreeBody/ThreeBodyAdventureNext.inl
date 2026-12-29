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

	struct FDialogueGroup
	{
		FString Key;
		TArray<FDialogueLine> Lines;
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

		FVector GPortalOutCm;
		FVector GKingCm;

		TArray<FGateDef> Gates;
		TArray<FIceZoneDef> IceZones;
		TArray<FDialogueGroup> DialogueGroups;
		TArray<FString> SoakDayLines;

		const FDialogueGroup* FindGroup(const FString& Key) const
		{
			for (const FDialogueGroup& G : DialogueGroups)
			{
				if (G.Key == Key) return &G;
			}
			return nullptr;
		}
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
		TArray<FDialogueLine> LineQueue;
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

	inline float Dist2DCm(const FVector& A, const FVector& B)
	{
		return static_cast<float>(FVector::Dist2D(A, B));
	}

	inline FVector PortalForwardGroundCm(float ForwardM)
	{
		using namespace ThreeBodyWorldData;
		const float X = PortalX + PortalNormalX * ForwardM;
		const float Z = PortalZ + PortalNormalZ * ForwardM;
		return GroundCmAt(X, Z);
	}

	inline bool IsInIceZone(const FRunConfig& Cfg, const FVector& HeroLocCm, int32& OutZone)
	{
		OutZone = -1;
		for (int32 I = 0; I < Cfg.IceZones.Num(); ++I)
		{
			if (Dist2DCm(HeroLocCm, Cfg.IceZones[I].CenterCm) <= Cfg.IceZones[I].RadiusCm)
			{
				OutZone = I;
				return true;
			}
		}
		return false;
	}

	inline bool IsShallowHotWaterFeet(const FVector& FeetCm)
	{
		using namespace ThreeBodyWorldData;
		const float X = static_cast<float>(FeetCm.X * 0.01);
		const float Z = static_cast<float>(FeetCm.Y * 0.01);
		const float G = ThreeBody::TerrainHeightM(X, Z);
		const float Q = ThreeBody::LakeQ(HotWater, X, Z);
		const float Depth = G - HotWater.Y;
		if (Q >= 1.13f) return false;
		if (Depth >= -0.03f || Depth <= -0.29f) return false;
		if (ThreeBody::IsDeepWater(X, Z, G)) return false;
		return true;
	}

	inline bool IsOutsideLakeZone(const FVector& HeroLocCm, const FRunConfig& Cfg)
	{
		using namespace ThreeBodyWorldData;
		const FVector LakeCenterCm(static_cast<double>(HotWater.X) * 100.0, static_cast<double>(HotWater.Z) * 100.0, 0.0);
		return Dist2DCm(HeroLocCm, LakeCenterCm) > Cfg.LakeZoneRadiusM * 100.0f;
	}

	inline bool IsUpperRiftDone(const FRunState& S)
	{
		return S.bUpperStepDone && S.bUpperClimbDone;
	}

	inline bool IsLowerRiftDone(const FRunState& S)
	{
		return S.bLowerIceCleared || S.bLadderUsed;
	}

	inline bool IsRiftRouteDone(const FRunState& S)
	{
		return IsUpperRiftDone(S) || IsLowerRiftDone(S);
	}

	inline void ClearTransientGateSides(FRunState& S)
	{
		for (int32 I = 0; I < 2; ++I) S.Gates[I].PrevSide = 0;
	}

	// 直接撞击会清空尚未完成的穿摆进度（外层尘浪不清）；已走通巡道/摆阵后不撤销通行状态。
	inline void ResetPendulumCrossingAfterHit(FRunState& S)
	{
		ClearTransientGateSides(S);
		if (!S.bPendulumPassed)
		{
			S.PendulumCrossCount = 0;
			for (int32 I = 0; I < 2; ++I) S.Gates[I].bDone = false;
		}
	}

	// 检查点不得落在任何巨摆扫掠带（摆球半径 + 胶囊半径 + 尘浪缓冲区）内。
	// 摆球在各自 (X, Z) 处沿 X 方向摆动，平面 Z=P.Z 固定；与 WorldDirector 的实时摆球同相。
	inline bool IsSafePendulumCheckpointCm(const FRunState& S, const FVector& GroundCm)
	{
		using namespace ThreeBodyWorldData;
		const float Px = static_cast<float>(GroundCm.X * 0.01);
		const float Pz = static_cast<float>(GroundCm.Y * 0.01);
		const float DustM = S.Config.bValid
			? FMath::Clamp(S.Config.PendulumDustRadiusCm, 0.0f, 400.0f) * 0.01f
			: 1.5f;
		const float MarginM = FMath::Max(0.8f, DustM + 0.34f);
		for (int32 I = 0; I < NumPendulums; ++I)
		{
			const FPendulumDef& P = Pendulums[I];
			const float HalfSpan = FMath::Abs(FMath::Sin(PendulumAmplitude) * P.BobLocalY);
			const float ClampedX = FMath::Clamp(Px, P.X - HalfSpan, P.X + HalfSpan);
			const float Dx = Px - ClampedX;
			const float Dz = Pz - P.Z;
			const float Clearance = FMath::Sqrt(Dx * Dx + Dz * Dz) - P.BobRadius;
			if (Clearance < MarginM) return false;
		}
		return true;
	}

	// 只在安全条件下保存检查点；由 GameMode 决定何时调用。
	inline void SaveCheckpoint(FCheckpoint& Cp, const FVector& FeetLocCm, float YawDeg, int32 Region,
		EThreeBodySky Sky, float Warmth, float Heat, bool bHeadCovered)
	{
		Cp.bValid = true;
		Cp.GroundCm = FeetLocCm;
		Cp.YawDeg = YawDeg;
		Cp.Region = Region;
		Cp.Sky = Sky;
		Cp.Warmth = Warmth;
		Cp.Heat = Heat;
		Cp.bHeadCovered = bHeadCovered;
	}

	// ========================================================================
	// 对话队列与查表
	// ========================================================================

	inline FString FormatDialogueLine(const FDialogueLine& L)
	{
		if (!L.Speaker.IsEmpty())
		{
			const FString Prefix = L.Speaker + TEXT("：");
			if (!L.Text.StartsWith(Prefix)) return Prefix + L.Text;
		}
		return L.Text;
	}

	inline int32 EnqueueGroup(FRunState& S, const FString& Key, bool bReplace = true)
	{
		const FDialogueGroup* G = S.Config.FindGroup(Key);
		if (!G || G->Lines.Num() == 0) return 0;
		if (bReplace)
		{
			S.LineQueue.Reset();
			S.LineTimer = 0.0f;
		}
		for (const FDialogueLine& L : G->Lines) S.LineQueue.Add(L);
		return G->Lines.Num();
	}

	inline bool GetGroupLine(const FRunConfig& Cfg, const FString& Key, int32 Index, FDialogueLine& Out)
	{
		const FDialogueGroup* G = Cfg.FindGroup(Key);
		if (!G || !G->Lines.IsValidIndex(Index)) return false;
		Out = G->Lines[Index];
		return true;
	}

	inline int32 GetGroupLineCount(const FRunConfig& Cfg, const FString& Key)
	{
		const FDialogueGroup* G = Cfg.FindGroup(Key);
		return G ? G->Lines.Num() : 0;
	}

	inline bool PopQueuedLine(FRunState& S, FDialogueLine& Out)
	{
		if (S.LineQueue.Num() == 0) return false;
		Out = S.LineQueue[0];
		S.LineQueue.RemoveAt(0);
		return true;
	}

	// ========================================================================
	// F 巨摆穿越判定（使用真实 Pendulums 导出坐标与统一摆动相位）
	// ========================================================================

	inline void UpdatePendulumGateCrossings(FRunState& S, const FVector& HeroLocCm)
	{
		const int32 NumGates = FMath::Min(S.Config.Gates.Num(), 2);
		const FVector2D HeroM(HeroLocCm.X * 0.01, HeroLocCm.Y * 0.01);
		for (int32 I = 0; I < NumGates; ++I)
		{
			FCrossGateRuntime& RT = S.Gates[I];
			if (RT.bDone) continue;
			const FGateDef& Def = S.Config.Gates[I];
			const int32 PIdx = FMath::Clamp(Def.PendulumIndex, 0, ThreeBodyWorldData::NumPendulums - 1);
			const ThreeBodyWorldData::FPendulumDef& P = ThreeBodyWorldData::Pendulums[PIdx];
			const FVector2D Normal = Def.Normal.GetSafeNormal();
			const double Dx = HeroM.X - static_cast<double>(P.X);
			const double Dz = HeroM.Y - static_cast<double>(P.Z);
			const double Long = Dx * Normal.X + Dz * Normal.Y;
			const double Lat = -Dx * Normal.Y + Dz * Normal.X;
			if (FMath::Abs(Lat) <= static_cast<double>(Def.HalfWidthM) && FMath::Abs(Long) <= static_cast<double>(Def.RangeM))
			{
				const int32 Side = Long >= 0.0 ? 1 : -1;
				if (RT.PrevSide != 0 && Side != RT.PrevSide && S.PendulumRecentHit <= 0.0f)
				{
					RT.bDone = true;
					S.PendulumCrossCount++;
				}
				RT.PrevSide = Side;
			}
			else
			{
				RT.PrevSide = 0;
			}
		}
	}

	// ========================================================================
	// 阶段对话键选择（供通用“与周文王交谈”使用）
	// ========================================================================

	inline FString PickWenwangTalkKey(const FRunState& S, bool bBoxDone, bool bFireLit, bool bShadePassed,
		int32 ObserveCount, bool bProphecyComplete, bool bFollowerRevived, int32 CurrentRegion)
	{
		if (!bBoxDone) return TEXT("a_box_help");
		if (!bFireLit) return TEXT("b_fire_talk");
		if (!bShadePassed)
		{
			if (S.CPhase == 4) return TEXT("c_handoff_help");
			return TEXT("c_before_shade");
		}
		if (!IsRiftRouteDone(S)) return TEXT("c_after_handoff");
		if (S.LakeStage < 3) return TEXT("d_lake_talk");
		if (ObserveCount < ThreeBodyWorldData::ObserveTarget) return TEXT("e_observe_talk");
		if (!S.bStarDialogDone) return TEXT("e_stars");
		if (!S.bPendulumPassed)
		{
			return CurrentRegion == 5 ? TEXT("f_intro") : TEXT("e_after");
		}
		if (!bProphecyComplete)
		{
			if (S.GateStage <= 1) return TEXT("g_outside");
			return TEXT("g_inside_talk");
		}
		if (!bFollowerRevived) return TEXT("h_shore");
		if (!S.bCelebrationDone) return TEXT("h_after_revive");
		if (!S.bScrollWithPlayer && S.bScrollStored) return TEXT("h_shore");
		return TEXT("h_after_celebration");
	}

	// ========================================================================
	// 默认回退数据（与 Content/Data/threebody-adventure-next.json 保持同一坐标/数值）
	// ========================================================================

	inline void BuildFallbackConfig(FRunConfig& Out)
	{
		using namespace ThreeBodyWorldData;
		Out = FRunConfig();

		Out.CPreShadeCm = GroundCmAt(-281.0f, 152.0f);
		Out.CShadeOldCm = GroundCmAt(-295.0f, 158.0f);
		Out.CShadeNewCm = GroundCmAt(-303.0f, 158.0f);
		Out.CHandoffCm = GroundCmAt(-303.0f, 158.0f);
		// Blue 天象的 sunDir=[x, yUp, zSouth] → UE (X=x, Y=zSouth, Z=yUp)
		Out.CNewSunDirUE = FVector(0.36, -0.83, 0.42).GetSafeNormal();

		Out.UpperAnchor1Cm = GroundCmAt(-262.0f, 73.0f);
		Out.UpperAnchor1ToCm = GroundCmAt(-259.8f, 71.7f);
		Out.UpperAnchor2Cm = GroundCmAt(-167.0f, 16.0f);
		Out.UpperAnchor2ToCm = GroundCmAt(-164.8f, 17.4f);

		Out.LowerDryCheckpointCm = GroundCmAt(-117.0f, 150.0f);
		Out.LowerKindlingCm = GroundCmAt(-115.0f, 145.0f);
		Out.LowerExitCm = GroundCmAt(-90.0f, 84.0f);
		Out.LadderFootCm = GroundCmAt(-154.0f, 114.0f);
		Out.LadderTopCm = GroundCmAt(-157.0f, 103.0f);

		Out.LakeShelfCm = GroundCmAt(32.0f, -23.0f);
		Out.LakeFollowerCm = GroundCmAt(31.0f, -22.0f);
		Out.LakeShallowCm = GroundCmAt(34.0f, -26.0f);

		Out.FAlcove1Cm = GroundCmAt(416.0f, -62.0f);
		Out.FAlcove2Cm = GroundCmAt(471.0f, -106.0f);
		Out.PatrolLowCm = GroundCmAt(492.0f, 39.0f);
		Out.PatrolClimbCm = GroundCmAt(611.0f, 3.0f);
		Out.PatrolClimbToCm = GroundCmAt(613.8f, 0.5f);

		Out.GPortalOutCm = PortalForwardGroundCm(1.3f);
		Out.GKingCm = PortalForwardGroundCm(9.5f);

		FGateDef Gate1;
		Gate1.PendulumIndex = 0;
		Gate1.Normal = FVector2D(0.0, 1.0);
		Gate1.HalfWidthM = 2.6f;
		Gate1.RangeM = 8.0f;
		Out.Gates.Add(Gate1);

		FGateDef Gate2;
		Gate2.PendulumIndex = 2;
		Gate2.Normal = FVector2D(0.6, 0.8);
		Gate2.HalfWidthM = 2.8f;
		Gate2.RangeM = 8.0f;
		Out.Gates.Add(Gate2);

		FIceZoneDef Ice1;
		Ice1.CenterCm = GroundCmAt(-110.0f, 133.0f);
		Ice1.RadiusCm = 260.0f;
		Out.IceZones.Add(Ice1);

		FIceZoneDef Ice2;
		Ice2.CenterCm = GroundCmAt(-97.0f, 101.0f);
		Ice2.RadiusCm = 260.0f;
		Out.IceZones.Add(Ice2);

		Out.bValid = false;
	}

	// ========================================================================
	// JSON 读取（只读 Content/Data/threebody-adventure-next.json；失败保留回退值）
	// ========================================================================

	inline bool ReadNumField(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, float& Out)
	{
		double V = 0.0;
		if (Obj.IsValid() && Obj->TryGetNumberField(Key, V))
		{
			Out = static_cast<float>(V);
			return true;
		}
		return false;
	}

	inline bool ReadIntField(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, int32& Out)
	{
		double V = 0.0;
		if (Obj.IsValid() && Obj->TryGetNumberField(Key, V))
		{
			Out = FMath::RoundToInt(V);
			return true;
		}
		return false;
	}

	inline bool ReadBoolField(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, bool& Out)
	{
		return Obj.IsValid() && Obj->TryGetBoolField(Key, Out);
	}

	inline bool ReadStringField(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FString& Out)
	{
		return Obj.IsValid() && Obj->TryGetStringField(Key, Out);
	}

	inline bool ReadPointField(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 2) return false;
		const float X = static_cast<float>((*Arr)[0]->AsNumber());
		const float Z = static_cast<float>((*Arr)[1]->AsNumber());
		Out = GroundCmAt(X, Z);
		return true;
	}

	inline void ParseDialogueLine(const TSharedPtr<FJsonObject>& Obj, float DefaultHold, FDialogueLine& Out)
	{
		Out = FDialogueLine();
		Out.Hold = DefaultHold;
		if (!Obj.IsValid()) return;
		ReadStringField(Obj, TEXT("speaker"), Out.Speaker);
		ReadStringField(Obj, TEXT("text"), Out.Text);
		ReadNumField(Obj, TEXT("hold"), Out.Hold);
		Out.Hold = FMath::Clamp(Out.Hold, 0.8f, 9.0f);
	}

	inline bool LoadConfig(FRunConfig& Out)
	{
		BuildFallbackConfig(Out);
		const FString Path = FPaths::ProjectContentDir() / TEXT("Data/threebody-adventure-next.json");
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[AdventureNext] 玩法数据缺失：%s，使用内置回退点与数值（无扩展对话）。"), *Path);
			return false;
		}
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[AdventureNext] 玩法数据解析失败：%s，使用内置回退点与数值。"), *Path);
			return false;
		}

		const TSharedPtr<FJsonObject>* Tuning = nullptr;
		if (Root->TryGetObjectField(TEXT("tuning"), Tuning) && Tuning && Tuning->IsValid())
		{
			ReadNumField(*Tuning, TEXT("shade_hold_seconds"), Out.ShadeHoldSeconds);
			ReadNumField(*Tuning, TEXT("c_aid_heat_scale"), Out.CAidHeatScale);
			ReadNumField(*Tuning, TEXT("c_shade_old_radius_m"), Out.CShadeOldRadiusM);
			ReadNumField(*Tuning, TEXT("c_shade_new_radius_m"), Out.CShadeNewRadiusM);
			ReadNumField(*Tuning, TEXT("c_overhead_wait_seconds"), Out.COverheadWaitSeconds);
			ReadNumField(*Tuning, TEXT("c_overhead_heat_pause"), Out.COverheadHeatPause);
			ReadNumField(*Tuning, TEXT("c_overhead_heat_resume"), Out.COverheadHeatResume);
			ReadNumField(*Tuning, TEXT("ice_crack_seconds"), Out.IceCrackSeconds);
			ReadNumField(*Tuning, TEXT("ice_aid_extra_seconds"), Out.IceAidExtraSeconds);
			ReadNumField(*Tuning, TEXT("ice_fail_warmth_loss"), Out.IceFailWarmthLoss);
			ReadNumField(*Tuning, TEXT("ladder_traverse_seconds"), Out.LadderTraverseSeconds);
			ReadNumField(*Tuning, TEXT("vault_traverse_seconds"), Out.VaultTraverseSeconds);
			ReadNumField(*Tuning, TEXT("climb_traverse_seconds"), Out.ClimbTraverseSeconds);
			ReadNumField(*Tuning, TEXT("patrol_climb_seconds"), Out.PatrolClimbSeconds);
			ReadNumField(*Tuning, TEXT("lake_soak_seconds"), Out.LakeSoakSeconds);
			ReadNumField(*Tuning, TEXT("lake_cool_per_sec"), Out.LakeCoolPerSec);
			ReadNumField(*Tuning, TEXT("lake_trigger_radius_m"), Out.LakeTriggerRadiusM);
			ReadNumField(*Tuning, TEXT("lake_zone_radius_m"), Out.LakeZoneRadiusM);
			ReadNumField(*Tuning, TEXT("lake_heat_rate_scale"), Out.LakeHeatRateScale);
			ReadNumField(*Tuning, TEXT("wet_clothes_seconds"), Out.WetClothesSeconds);
			ReadNumField(*Tuning, TEXT("wet_drain_scale"), Out.WetDrainScale);
			ReadNumField(*Tuning, TEXT("patrol_low_hold_seconds"), Out.PatrolLowHoldSeconds);
			ReadNumField(*Tuning, TEXT("gate_transit_seconds"), Out.GateTransitSeconds);
			ReadNumField(*Tuning, TEXT("prophecy_cooldown_seconds"), Out.ProphecyCooldownSeconds);
			ReadNumField(*Tuning, TEXT("press_debounce_seconds"), Out.PressDebounceSeconds);
			ReadNumField(*Tuning, TEXT("dialogue_hold_seconds"), Out.DialogueHoldSeconds);
			ReadNumField(*Tuning, TEXT("pendulum_dust_radius_cm"), Out.PendulumDustRadiusCm);
			ReadNumField(*Tuning, TEXT("pendulum_dust_cooldown_seconds"), Out.PendulumDustCooldownSeconds);
			ReadNumField(*Tuning, TEXT("checkpoint_sample_seconds"), Out.CheckpointSampleSeconds);
			ReadIntField(*Tuning, TEXT("revive_scrolls_required"), Out.ReviveScrollsRequired);
			ReadIntField(*Tuning, TEXT("pendulum_fails_for_aid"), Out.PendulumFailsForAid);
		}

		const TSharedPtr<FJsonObject>* Points = nullptr;
		if (Root->TryGetObjectField(TEXT("points"), Points) && Points && Points->IsValid())
		{
			ReadPointField(*Points, TEXT("c_pre_shade"), Out.CPreShadeCm);
			ReadPointField(*Points, TEXT("c_shade_old"), Out.CShadeOldCm);
			ReadPointField(*Points, TEXT("c_shade_new"), Out.CShadeNewCm);
			ReadPointField(*Points, TEXT("c_handoff"), Out.CHandoffCm);
			ReadPointField(*Points, TEXT("upper_anchor_1"), Out.UpperAnchor1Cm);
			ReadPointField(*Points, TEXT("upper_anchor_1_to"), Out.UpperAnchor1ToCm);
			ReadPointField(*Points, TEXT("upper_anchor_2"), Out.UpperAnchor2Cm);
			ReadPointField(*Points, TEXT("upper_anchor_2_to"), Out.UpperAnchor2ToCm);
			ReadPointField(*Points, TEXT("lower_dry_checkpoint"), Out.LowerDryCheckpointCm);
			ReadPointField(*Points, TEXT("lower_kindling"), Out.LowerKindlingCm);
			ReadPointField(*Points, TEXT("lower_exit"), Out.LowerExitCm);
			ReadPointField(*Points, TEXT("ladder_foot"), Out.LadderFootCm);
			ReadPointField(*Points, TEXT("ladder_top"), Out.LadderTopCm);
			ReadPointField(*Points, TEXT("lake_shelf"), Out.LakeShelfCm);
			ReadPointField(*Points, TEXT("lake_follower"), Out.LakeFollowerCm);
			ReadPointField(*Points, TEXT("lake_shallow"), Out.LakeShallowCm);
			ReadPointField(*Points, TEXT("f_alcove_1"), Out.FAlcove1Cm);
			ReadPointField(*Points, TEXT("f_alcove_2"), Out.FAlcove2Cm);
			ReadPointField(*Points, TEXT("patrol_low"), Out.PatrolLowCm);
			ReadPointField(*Points, TEXT("patrol_climb"), Out.PatrolClimbCm);
			ReadPointField(*Points, TEXT("patrol_climb_to"), Out.PatrolClimbToCm);

			const TArray<TSharedPtr<FJsonValue>>* SunArr = nullptr;
			if ((*Points)->TryGetArrayField(TEXT("c_new_sun"), SunArr) && SunArr && SunArr->Num() >= 3)
			{
				const double Sx = (*SunArr)[0]->AsNumber();
				const double SyUp = (*SunArr)[1]->AsNumber();
				const double SzSouth = (*SunArr)[2]->AsNumber();
				Out.CNewSunDirUE = FVector(Sx, SzSouth, SyUp).GetSafeNormal();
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
				ReadIntField(Obj, TEXT("pendulum"), Def.PendulumIndex);
				ReadNumField(Obj, TEXT("half_width_m"), Def.HalfWidthM);
				ReadNumField(Obj, TEXT("range_m"), Def.RangeM);
				const TArray<TSharedPtr<FJsonValue>>* NArr = nullptr;
				if (Obj->TryGetArrayField(TEXT("normal"), NArr) && NArr && NArr->Num() >= 2)
				{
					Def.Normal = FVector2D((*NArr)[0]->AsNumber(), (*NArr)[1]->AsNumber()).GetSafeNormal();
				}
				ParsedGates.Add(Def);
			}
			if (ParsedGates.Num() > 0) Out.Gates = ParsedGates;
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
					ZDef.RadiusCm = FMath::Clamp(static_cast<float>(R), 1.0f, 8.0f) * 100.0f;
					Parsed.Add(ZDef);
				}
			}
			if (Parsed.Num() > 0) Out.IceZones = Parsed;
		}

		Out.DialogueGroups.Reset();
		const TArray<TSharedPtr<FJsonValue>>* DialoguesArr = nullptr;
		if (Root->TryGetArrayField(TEXT("dialogues"), DialoguesArr) && DialoguesArr)
		{
			for (const TSharedPtr<FJsonValue>& GV : *DialoguesArr)
			{
				const TSharedPtr<FJsonObject> GO = GV.IsValid() ? GV->AsObject() : nullptr;
				if (!GO.IsValid()) continue;
				FDialogueGroup Group;
				ReadStringField(GO, TEXT("key"), Group.Key);
				const TArray<TSharedPtr<FJsonValue>>* LinesArr = nullptr;
				if (!Group.Key.IsEmpty() && GO->TryGetArrayField(TEXT("lines"), LinesArr) && LinesArr)
				{
					for (const TSharedPtr<FJsonValue>& LV : *LinesArr)
					{
						const TSharedPtr<FJsonObject> LO = LV.IsValid() ? LV->AsObject() : nullptr;
						if (!LO.IsValid()) continue;
						FDialogueLine Line;
						ParseDialogueLine(LO, Out.DialogueHoldSeconds, Line);
						if (!Line.Text.IsEmpty()) Group.Lines.Add(MoveTemp(Line));
					}
				}
				if (Group.Lines.Num() > 0) Out.DialogueGroups.Add(MoveTemp(Group));
			}
		}

		Out.SoakDayLines.Reset();
		const TArray<TSharedPtr<FJsonValue>>* Days = nullptr;
		if (Root->TryGetArrayField(TEXT("soak_days"), Days) && Days)
		{
			for (const TSharedPtr<FJsonValue>& V : *Days)
			{
				if (V.IsValid() && V->Type == EJson::String)
				{
					const FString S = V->AsString();
					if (!S.IsEmpty()) Out.SoakDayLines.Add(S);
				}
			}
		}

		Out.ShadeHoldSeconds = FMath::Clamp(Out.ShadeHoldSeconds, 0.5f, 5.0f);
		Out.CAidHeatScale = FMath::Clamp(Out.CAidHeatScale, 0.25f, 1.0f);
		Out.CShadeOldRadiusM = FMath::Clamp(Out.CShadeOldRadiusM, 1.0f, 8.0f);
		Out.CShadeNewRadiusM = FMath::Clamp(Out.CShadeNewRadiusM, 1.0f, 8.0f);
		Out.COverheadWaitSeconds = FMath::Clamp(Out.COverheadWaitSeconds, 1.0f, 20.0f);
		Out.IceCrackSeconds = FMath::Clamp(Out.IceCrackSeconds, 0.6f, 4.0f);
		Out.IceAidExtraSeconds = FMath::Clamp(Out.IceAidExtraSeconds, 0.0f, 2.0f);
		Out.LakeSoakSeconds = FMath::Clamp(Out.LakeSoakSeconds, 0.8f, 8.0f);
		Out.LakeTriggerRadiusM = FMath::Clamp(Out.LakeTriggerRadiusM, 12.0f, 60.0f);
		Out.LakeZoneRadiusM = FMath::Clamp(Out.LakeZoneRadiusM, 80.0f, 260.0f);
		Out.PendulumDustRadiusCm = FMath::Clamp(Out.PendulumDustRadiusCm, 0.0f, 400.0f);
		Out.ReviveScrollsRequired = FMath::Clamp(Out.ReviveScrollsRequired, 0, 10);
		Out.PendulumFailsForAid = FMath::Clamp(Out.PendulumFailsForAid, 1, 5);
		Out.bValid = true;
		UE_LOG(LogThreeBody, Log, TEXT("[AdventureNext] 玩法数据已加载：%s（对话组 %d，浸泡日 %d，巨摆闸 %d，冰区 %d）。"),
			*Path, Out.DialogueGroups.Num(), Out.SoakDayLines.Num(), Out.Gates.Num(), Out.IceZones.Num());
		return true;
	}
}
