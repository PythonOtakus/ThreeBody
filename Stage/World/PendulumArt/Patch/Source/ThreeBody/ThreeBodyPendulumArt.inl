#pragma once

// 朝歌巨摆阵 PendulumArt：以真实扫描/Blender 精修资产替换巨摆石塔、横梁、吊索与滑轮拉绳的视觉表现。
// 仅由 ThreeBodyWorldDirector.cpp 包含；不修改头文件/UCLASS 布局/反射声明/Config/工程文件；Live Coding 友好。
// 配置：Content/Data/threebody-pendulum-art.json（副本见 Stage/PendulumArt/Config/）。
// 设计边界：
//   * 不改玩法：摆角/周期/同步相位、BobLocalY、BobRadius、PendulumVisuals 成员布局与碰撞全部沿用原实现；
//     原石塔碰撞盒仍由 BuildPendulums 创建（仅隐藏渲染），摆锤命中判定仍使用原 PendulumBobCm/PrevBobCm/Radius。
//   * 视觉网格组件：StaticMeshComponent 纯外观，无碰撞/无重叠事件/无物理/无导航/不接收贴花；显式 CullDistance。
//   * 顶点/贴图预算：每组巨摆 2 座石塔 + 横梁 + 吊索吊兜 + 摆锤共享同一批网格与 6 套 2K PBR 贴图；材质槽命名固定。
//   * 资源缺失或配置无效时 CanUseArt 返回 false，BuildPendulums 走原内置几何回退（BuildWorkerRig 返回 false 同理）。
//   * 退出 PIE / 重建世界：ResetDirector 销毁本模块创建的组件；OnWorldCleanup 释放运行时表与 FGCObject 引用。

#include "Engine/World.h"
#include "Engine/StaticMesh.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "GameFramework/Actor.h"
#include "UObject/GCObject.h"
#include "UObject/UObjectGlobals.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/PlatformTime.h"
#include "Math/RotationMatrix.h"
#include "ThreeBodyWorldDirector.h"
#include "ThreeBodyMath.h"
#include "Generated/ThreeBodyWorldData.h"

namespace ThreeBodyPendulumArt
{
	struct FConfig
	{
		bool bValid = false;
		bool bEnabled = true;
		FString SourcePath;
		// mesh object paths
		FString Bob, TowerA, TowerB, Lintel, SwingRig, Pulley, Anchor, PullShort, PullLong;
		// nominal design contract (must match Stage/PendulumArt asset frame)
		float NominalH = 20.0f;
		float TowerHeight = 20.9f;
		float TowerXFactor = 0.28f;     // tower centres at +/-(0.28*H)
		float LintelBottom = 0.10f;     // lintel bottom above pivot (nominal metres)
		// worker pulley station contract
		float SheaveExitTop = 1.343f;   // pulley rope exit height above station ground
		float PullShortNominal = 2.02f;
		float PullLongNominal = 2.71f;
		// perf
		float CullTower = 16000.0f, CullLintel = 14000.0f, CullBob = 12000.0f, CullSwing = 12000.0f;
		float CullPulley = 6500.0f, CullAnchor = 4500.0f, CullRope = 4500.0f;
		bool bShadowTower = true, bShadowLintel = true, bShadowBob = true, bShadowSwing = false;
		bool bShadowPulley = true, bShadowAnchor = false, bShadowRope = false;
	};

	struct FGCHolder : public FGCObject
	{
		TArray<TObjectPtr<UObject>> Objects;
		virtual void AddReferencedObjects(FReferenceCollector& Collector) override
		{
			for (TObjectPtr<UObject>& Obj : Objects)
			{
				if (Obj) Collector.AddReferencedObject(Obj);
			}
		}
		virtual FString GetReferencerName() const override { return TEXT("ThreeBodyPendulumArtGC"); }
		void ResetObjects() { Objects.Empty(); }
	};

	struct FRuntime
	{
		TWeakObjectPtr<AThreeBodyWorldDirector> Director;
		TWeakObjectPtr<UWorld> World;
		FConfig Config;
		FGCHolder GC;
		TMap<FString, UStaticMesh*> Meshes;
		TArray<TWeakObjectPtr<UStaticMeshComponent>> Comps;
		bool bAssetsRequested = false;
		bool bAssetsReady = false;
		int32 MissingAssets = 0;
		int32 PendulumsBuilt = 0;
		int32 StationsBuilt = 0;
		int32 CompCount = 0;
		float MinScale = 1.0e9f;
		float MaxScale = 0.0f;
		float MinBobRadiusM = 1.0e9f;
		float MaxBobRadiusM = 0.0f;
	};

	inline TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>>& RuntimeMap()
	{
		static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>> Map;
		return Map;
	}

	inline TSharedPtr<FRuntime> FindRuntime(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return nullptr;
		TSharedPtr<FRuntime>* Found = RuntimeMap().Find(TWeakObjectPtr<AThreeBodyWorldDirector>(Director));
		return Found ? *Found : nullptr;
	}

	inline bool ReadStr(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FString& Out)
	{
		return Obj.IsValid() && Obj->TryGetStringField(Key, Out);
	}

	inline bool ReadNum(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, float& Out)
	{
		double V = 0.0;
		if (Obj.IsValid() && Obj->TryGetNumberField(Key, V))
		{
			Out = static_cast<float>(V);
			return true;
		}
		return false;
	}

	inline bool ReadBool(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, bool& Out)
	{
		return Obj.IsValid() && Obj->TryGetBoolField(Key, Out);
	}

	inline FString NormalizeObjectPath(const FString& InPath)
	{
		FString P = InPath;
		if (P.IsEmpty()) return P;
		const int32 Slash = P.Find(TEXT("/"), ESearchCase::IgnoreCase, ESearchDir::FromEnd);
		const FString Leaf = (Slash != INDEX_NONE) ? P.Mid(Slash + 1) : P;
		if (!Leaf.Contains(TEXT("."))) P = P + TEXT(".") + Leaf;
		return P;
	}

	inline bool LoadConfig(FConfig& Out)
	{
		Out = FConfig();
		Out.SourcePath = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("Data/threebody-pendulum-art.json"));
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Out.SourcePath))
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPendulumArt: PA_CONFIG missing path=%s (fallback=original_primitives)"), *Out.SourcePath);
			return false;
		}
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyPendulumArt: PA_CONFIG parse_failed path=%s (fallback=original_primitives)"), *Out.SourcePath);
			return false;
		}
		ReadBool(Root, TEXT("enabled"), Out.bEnabled);

		const TSharedPtr<FJsonObject>* AssetsObj = nullptr;
		if (!Root->TryGetObjectField(TEXT("assets"), AssetsObj) || !AssetsObj || !AssetsObj->IsValid()) return false;
		const TSharedPtr<FJsonObject>& A = *AssetsObj;
		ReadStr(A, TEXT("bob"), Out.Bob);
		ReadStr(A, TEXT("towerA"), Out.TowerA);
		ReadStr(A, TEXT("towerB"), Out.TowerB);
		ReadStr(A, TEXT("lintel"), Out.Lintel);
		ReadStr(A, TEXT("swingRig"), Out.SwingRig);
		ReadStr(A, TEXT("pulley"), Out.Pulley);
		ReadStr(A, TEXT("anchor"), Out.Anchor);
		ReadStr(A, TEXT("pullRopeShort"), Out.PullShort);
		ReadStr(A, TEXT("pullRopeLong"), Out.PullLong);
		Out.Bob = NormalizeObjectPath(Out.Bob);
		Out.TowerA = NormalizeObjectPath(Out.TowerA);
		Out.TowerB = NormalizeObjectPath(Out.TowerB);
		Out.Lintel = NormalizeObjectPath(Out.Lintel);
		Out.SwingRig = NormalizeObjectPath(Out.SwingRig);
		Out.Pulley = NormalizeObjectPath(Out.Pulley);
		Out.Anchor = NormalizeObjectPath(Out.Anchor);
		Out.PullShort = NormalizeObjectPath(Out.PullShort);
		Out.PullLong = NormalizeObjectPath(Out.PullLong);

		const TSharedPtr<FJsonObject>* NomObj = nullptr;
		if (Root->TryGetObjectField(TEXT("nominal"), NomObj) && NomObj && NomObj->IsValid())
		{
			ReadNum(*NomObj, TEXT("height_m"), Out.NominalH);
			ReadNum(*NomObj, TEXT("tower_height_m"), Out.TowerHeight);
			ReadNum(*NomObj, TEXT("tower_x_factor"), Out.TowerXFactor);
			ReadNum(*NomObj, TEXT("lintel_bottom_m"), Out.LintelBottom);
		}
		const TSharedPtr<FJsonObject>* WorkObj = nullptr;
		if (Root->TryGetObjectField(TEXT("worker"), WorkObj) && WorkObj && WorkObj->IsValid())
		{
			ReadNum(*WorkObj, TEXT("rope_exit_top_m"), Out.SheaveExitTop);
			ReadNum(*WorkObj, TEXT("pull_rope_short_m"), Out.PullShortNominal);
			ReadNum(*WorkObj, TEXT("pull_rope_long_m"), Out.PullLongNominal);
		}
		const TSharedPtr<FJsonObject>* PerfObj = nullptr;
		if (Root->TryGetObjectField(TEXT("perf"), PerfObj) && PerfObj && PerfObj->IsValid())
		{
			ReadNum(*PerfObj, TEXT("cull_tower_cm"), Out.CullTower);
			ReadNum(*PerfObj, TEXT("cull_lintel_cm"), Out.CullLintel);
			ReadNum(*PerfObj, TEXT("cull_bob_cm"), Out.CullBob);
			ReadNum(*PerfObj, TEXT("cull_swing_cm"), Out.CullSwing);
			ReadNum(*PerfObj, TEXT("cull_pulley_cm"), Out.CullPulley);
			ReadNum(*PerfObj, TEXT("cull_anchor_cm"), Out.CullAnchor);
			ReadNum(*PerfObj, TEXT("cull_rope_cm"), Out.CullRope);
			ReadBool(*PerfObj, TEXT("cast_shadow_tower"), Out.bShadowTower);
			ReadBool(*PerfObj, TEXT("cast_shadow_lintel"), Out.bShadowLintel);
			ReadBool(*PerfObj, TEXT("cast_shadow_bob"), Out.bShadowBob);
			ReadBool(*PerfObj, TEXT("cast_shadow_swing"), Out.bShadowSwing);
			ReadBool(*PerfObj, TEXT("cast_shadow_pulley"), Out.bShadowPulley);
			ReadBool(*PerfObj, TEXT("cast_shadow_anchor"), Out.bShadowAnchor);
			ReadBool(*PerfObj, TEXT("cast_shadow_rope"), Out.bShadowRope);
		}
		Out.CullTower = FMath::Clamp(Out.CullTower, 2000.0f, 30000.0f);
		Out.CullLintel = FMath::Clamp(Out.CullLintel, 2000.0f, 30000.0f);
		Out.CullBob = FMath::Clamp(Out.CullBob, 2000.0f, 30000.0f);
		Out.CullSwing = FMath::Clamp(Out.CullSwing, 2000.0f, 30000.0f);
		Out.CullPulley = FMath::Clamp(Out.CullPulley, 1500.0f, 20000.0f);
		Out.CullAnchor = FMath::Clamp(Out.CullAnchor, 1000.0f, 20000.0f);
		Out.CullRope = FMath::Clamp(Out.CullRope, 1000.0f, 20000.0f);
		Out.NominalH = FMath::Max(Out.NominalH, 1.0f);
		Out.TowerHeight = FMath::Max(Out.TowerHeight, 1.0f);
		Out.SheaveExitTop = FMath::Clamp(Out.SheaveExitTop, 0.5f, 3.0f);
		Out.PullShortNominal = FMath::Max(Out.PullShortNominal, 0.5f);
		Out.PullLongNominal = FMath::Max(Out.PullLongNominal, 0.5f);

		const bool bAllPaths = !Out.Bob.IsEmpty() && !Out.TowerA.IsEmpty() && !Out.TowerB.IsEmpty() && !Out.Lintel.IsEmpty()
			&& !Out.SwingRig.IsEmpty() && !Out.Pulley.IsEmpty() && !Out.Anchor.IsEmpty() && !Out.PullShort.IsEmpty() && !Out.PullLong.IsEmpty();
		Out.bValid = bAllPaths;
		return Out.bValid;
	}

	inline void ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector> Key, bool bDestroyVisuals);

	inline void EnsureWorldCleanupDelegate()
	{
		static FDelegateHandle Handle;
		if (Handle.IsValid()) return;
		Handle = FWorldDelegates::OnWorldCleanup.AddLambda([](UWorld* CleanedWorld, bool, bool)
		{
			if (!CleanedWorld) return;
			TArray<TWeakObjectPtr<AThreeBodyWorldDirector>> ToRelease;
			for (auto& Pair : RuntimeMap())
			{
				if (Pair.Value.IsValid() && Pair.Value->World.Get() == CleanedWorld) ToRelease.Add(Pair.Key);
			}
			for (const TWeakObjectPtr<AThreeBodyWorldDirector>& Key : ToRelease)
			{
				ReleaseRuntime(Key, false);
			}
		});
	}

	inline void ResetRuntimeTable(FRuntime& RT)
	{
		RT.Comps.Reset();
		RT.Meshes.Reset();
		RT.GC.ResetObjects();
		RT.bAssetsRequested = false;
		RT.bAssetsReady = false;
		RT.MissingAssets = 0;
	}

	inline void ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector> Key, bool bDestroyVisuals)
	{
		TSharedPtr<FRuntime> RT;
		if (!RuntimeMap().RemoveAndCopyValue(Key, RT) || !RT.IsValid()) return;
		if (bDestroyVisuals)
		{
			for (const TWeakObjectPtr<UStaticMeshComponent>& CompPtr : RT->Comps)
			{
				if (UStaticMeshComponent* Comp = CompPtr.Get())
				{
					if (IsValid(Comp)) Comp->DestroyComponent();
				}
			}
		}
		const int32 Built = RT->PendulumsBuilt;
		const int32 Stations = RT->StationsBuilt;
		const int32 Comps = RT->CompCount;
		ResetRuntimeTable(*RT);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPendulumArt: PA_RELEASE destroy=%d world_cleanup=%d pendulums=%d stations=%d comps=%d"),
			bDestroyVisuals ? 1 : 0, bDestroyVisuals ? 0 : 1, Built, Stations, Comps);
	}

	inline void ResetDirector(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), true);
	}

	inline void Build(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		EnsureWorldCleanupDelegate();
		// rebuild safety: drop any previous runtime for this director first
		ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), true);
		TSharedPtr<FRuntime> RT = MakeShared<FRuntime>();
		RT->Director = Director;
		RT->World = Director->GetWorld();
		const bool bCfg = LoadConfig(RT->Config);
		RuntimeMap().Add(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), RT);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPendulumArt: PA_BUILD config_ok=%d enabled=%d path=%s"),
			bCfg ? 1 : 0, RT->Config.bEnabled ? 1 : 0, *RT->Config.SourcePath);
	}

	inline void EnsureAssetsLoaded(FRuntime& RT)
	{
		if (RT.bAssetsRequested) return;
		RT.bAssetsRequested = true;
		const double Start = FPlatformTime::Seconds();
		struct FSpec { const TCHAR* Id; const FString* Path; };
		const FSpec Specs[] = {
			{ TEXT("bob"), &RT.Config.Bob }, { TEXT("towerA"), &RT.Config.TowerA }, { TEXT("towerB"), &RT.Config.TowerB },
			{ TEXT("lintel"), &RT.Config.Lintel }, { TEXT("swingRig"), &RT.Config.SwingRig },
			{ TEXT("pulley"), &RT.Config.Pulley }, { TEXT("anchor"), &RT.Config.Anchor },
			{ TEXT("pullRopeShort"), &RT.Config.PullShort }, { TEXT("pullRopeLong"), &RT.Config.PullLong },
		};
		int64 TotalTris = 0;
		for (const FSpec& Spec : Specs)
		{
			UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, **Spec.Path);
			if (!Mesh)
			{
				++RT.MissingAssets;
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyPendulumArt: PA_ASSET_MISSING id=%s path=%s"), Spec.Id, **Spec.Path);
				continue;
			}
			RT.Meshes.Add(Spec.Id, Mesh);
			RT.GC.Objects.AddUnique(Mesh);
			TotalTris += static_cast<int64>(Mesh->GetNumTriangles(0));
		}
		RT.bAssetsReady = (RT.MissingAssets == 0) && (RT.Meshes.Num() == 9);
		const double ElapsedMs = (FPlatformTime::Seconds() - Start) * 1000.0;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPendulumArt: PA_ASSETS loaded=%d/9 missing=%d tris_lod0_total=%lld elapsed_ms=%.1f ready=%d"),
			RT.Meshes.Num(), RT.MissingAssets, static_cast<long long>(TotalTris), ElapsedMs, RT.bAssetsReady ? 1 : 0);
	}

	inline UStaticMesh* GetMesh(FRuntime& RT, const TCHAR* Id)
	{
		UStaticMesh** Found = RT.Meshes.Find(Id);
		return Found ? *Found : nullptr;
	}

	inline UStaticMeshComponent* MakeComp(AThreeBodyWorldDirector* Director, FRuntime& RT, UStaticMesh* Mesh, USceneComponent* Parent,
		const TCHAR* Tag, int32 Index, const FVector& RelLocCm, const FRotator& RelRot, const FVector& RelScale, float CullCm, bool bCastShadow)
	{
		if (!Director || !Mesh || !Parent) return nullptr;
		const FName CompName(*FString::Printf(TEXT("PA_%s_%02d"), Tag, Index));
		UStaticMeshComponent* Comp = NewObject<UStaticMeshComponent>(Director, CompName);
		if (!Comp) return nullptr;
		Comp->SetMobility(EComponentMobility::Movable);
		Comp->SetupAttachment(Parent);
		Comp->SetStaticMesh(Mesh);
		Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Comp->SetGenerateOverlapEvents(false);
		Comp->SetSimulatePhysics(false);
		Comp->SetEnableGravity(false);
		Comp->SetCanEverAffectNavigation(false);
		Comp->SetReceivesDecals(false);
		Comp->bAffectDistanceFieldLighting = false;
		Comp->bAffectDynamicIndirectLighting = false;
		Comp->SetCastShadow(bCastShadow);
		Comp->SetCullDistance(CullCm);
		Comp->RegisterComponent();
		Comp->SetRelativeLocationAndRotation(RelLocCm, RelRot);
		Comp->SetRelativeScale3D(RelScale);
		RT.Comps.Add(Comp);
		++RT.CompCount;
		return Comp;
	}

	inline bool CanUseArt(AThreeBodyWorldDirector* Director)
	{
		TSharedPtr<FRuntime> RT = FindRuntime(Director);
		if (!RT.IsValid()) return false;
		if (!RT->Config.bValid || !RT->Config.bEnabled) return false;
		EnsureAssetsLoaded(*RT);
		return RT->bAssetsReady;
	}

	inline UStaticMeshComponent* SpawnBetween(AThreeBodyWorldDirector* Director, FRuntime& RT, UStaticMesh* Mesh,
		const FVector& StartM, const FVector& EndM, float NominalLenM, const TCHAR* Tag, int32 Index, float CullCm, bool bCastShadow)
	{
		const FVector Delta = EndM - StartM;
		const float LenM = static_cast<float>(Delta.Size());
		if (LenM < 0.05f || !Mesh) return nullptr;
		const FRotator Rot = FRotationMatrix::MakeFromZ(Delta).Rotator();
		const FVector Scale(1.0f, 1.0f, LenM / FMath::Max(NominalLenM, 0.05f));
		return MakeComp(Director, RT, Mesh, Director->GetRootComponent(), Tag, Index, StartM * ThreeBody::M2U, Rot, Scale, CullCm, bCastShadow);
	}

	/** Build all visual parts of one pendulum (towers, lintel, swing harness, bob) and return the bob component.
	 *  Original tower collision boxes are kept separately by BuildPendulums (hidden primitive boxes). */
	inline UStaticMeshComponent* BuildPendulumDecor(AThreeBodyWorldDirector* Director, int32 Index,
		const ThreeBodyWorldData::FPendulumDef& P, USceneComponent* SceneParent, USceneComponent* SwingRoot)
	{
		TSharedPtr<FRuntime> RT = FindRuntime(Director);
		if (!RT.IsValid() || !RT->Config.bValid || !RT->Config.bEnabled || !RT->bAssetsReady) return nullptr;
		if (!SceneParent || !SwingRoot) return nullptr;
		const FConfig& Cfg = RT->Config;
		const float H = P.H;
		const float S = H / Cfg.NominalH;              // uniform scale (nominal H=20)
		const float Gy = P.Ground;
		const float PivotZ = Gy + H;

		// --- towers: 2 load-bearing ashlar towers, A/B swapped by pendulum parity ---
		for (int32 Side = -1; Side <= 1; Side += 2)
		{
			const float Px = P.X + Side * H * Cfg.TowerXFactor;
			const bool bLeft = (Side < 0);
			const bool bUseA = (bLeft == ((Index & 1) == 0));
			UStaticMesh* TowerMesh = GetMesh(*RT, bUseA ? TEXT("towerA") : TEXT("towerB"));
			// base z such that scaled tower top (TowerHeight*S) meets lintel underside (PivotZ + LintelBottom*S)
			const float TowerBaseZ = PivotZ + Cfg.LintelBottom * S - Cfg.TowerHeight * S;
			MakeComp(Director, *RT, TowerMesh, SceneParent, bLeft ? TEXT("TowerL") : TEXT("TowerR"), Index,
				FVector(Px * ThreeBody::M2U, P.Z * ThreeBody::M2U, TowerBaseZ * ThreeBody::M2U),
				FRotator::ZeroRotator, FVector(S), Cfg.CullTower, Cfg.bShadowTower);
		}

		// --- lintel / coarse coil / bearing cheeks / iron axle hanger: pivot = origin ---
		MakeComp(Director, *RT, GetMesh(*RT, TEXT("lintel")), SceneParent, TEXT("Lintel"), Index,
			FVector(P.X * ThreeBody::M2U, P.Z * ThreeBody::M2U, PivotZ * ThreeBody::M2U),
			FRotator::ZeroRotator, FVector(S), Cfg.CullLintel, Cfg.bShadowLintel);

		// --- swing harness (top eye + 8 tension ropes + girth wraps + under-stone cradle slings) under SwingRoot ---
		MakeComp(Director, *RT, GetMesh(*RT, TEXT("swingRig")), SwingRoot, TEXT("SwingRig"), Index,
			FVector::ZeroVector, FRotator::ZeroRotator, FVector(S), Cfg.CullSwing, Cfg.bShadowSwing);

		// --- real scanned/sculpted boulder: native local UV0, radius 1m mesh scaled by BobRadius (m), at BobLocalY (m) ---
		UStaticMeshComponent* BobComp = MakeComp(Director, *RT, GetMesh(*RT, TEXT("bob")), SwingRoot, TEXT("Bob"), Index,
			FVector(0.0f, 0.0f, P.BobLocalY * ThreeBody::M2U), FRotator::ZeroRotator,
			FVector(P.BobRadius), Cfg.CullBob, Cfg.bShadowBob);
		++RT->PendulumsBuilt;
		RT->MinScale = FMath::Min(RT->MinScale, S);
		RT->MaxScale = FMath::Max(RT->MaxScale, S);
		RT->MinBobRadiusM = FMath::Min(RT->MinBobRadiusM, P.BobRadius);
		RT->MaxBobRadiusM = FMath::Max(RT->MaxBobRadiusM, P.BobRadius);
		if (RT->PendulumsBuilt == ThreeBodyWorldData::NumPendulums)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPendulumArt: PA_DECOR_DONE pendulums=%d comps=%d scale_range=[%.3f..%.3f] bob_radius_m_range=[%.3f..%.3f]"),
				RT->PendulumsBuilt, RT->CompCount, RT->MinScale, RT->MaxScale, RT->MinBobRadiusM, RT->MaxBobRadiusM);
		}
		return BobComp;
	}

	/** Build worker station pulley rig (stand + twist pull ropes + ground anchor).
	 *  Returns false when config/assets unavailable so BuildPendulums keeps original primitive rods/box. */
	inline bool BuildWorkerRig(AThreeBodyWorldDirector* Director, int32 StationIndex,
		const ThreeBodyWorldData::FWorkerStation& W, const FVector& PulleyM, const FVector& HandM, const FVector& EndM)
	{
		TSharedPtr<FRuntime> RT = FindRuntime(Director);
		if (!RT.IsValid() || !RT->Config.bValid || !RT->Config.bEnabled || !RT->bAssetsReady) return false;
		USceneComponent* SceneParent = Director->GetRootComponent();
		if (!SceneParent) return false;
		const FConfig& Cfg = RT->Config;
		const FVector PullF = HandM - PulleyM;
		const float YawDeg = FMath::RadiansToDegrees(FMath::Atan2(PullF.Y, PullF.X));
		const FRotator StandRot(0.0f, YawDeg, 0.0f);

		// pulley stand: sheave centre at local z=1.12 -> placed at station ground (W.Ground)
		UStaticMeshComponent* Stand = MakeComp(Director, *RT, GetMesh(*RT, TEXT("pulley")), SceneParent, TEXT("Pulley"), StationIndex,
			FVector(W.X * ThreeBody::M2U, W.Z * ThreeBody::M2U, W.Ground * ThreeBody::M2U), StandRot, FVector(1.0f),
			Cfg.CullPulley, Cfg.bShadowPulley);
		if (!Stand) return false;

		// dynamic pull-rope segments: start at sheave top exit (ground + 1.343 m) -> Hand -> End
		const FVector ExitM(PulleyM.X, PulleyM.Y, W.Ground + Cfg.SheaveExitTop);
		UStaticMeshComponent* ShortSeg = SpawnBetween(Director, *RT, GetMesh(*RT, TEXT("pullRopeShort")), ExitM, HandM,
			Cfg.PullShortNominal, TEXT("RopeA"), StationIndex, Cfg.CullRope, Cfg.bShadowRope);
		UStaticMeshComponent* LongSeg = SpawnBetween(Director, *RT, GetMesh(*RT, TEXT("pullRopeLong")), HandM, EndM,
			Cfg.PullLongNominal, TEXT("RopeB"), StationIndex, Cfg.CullRope, Cfg.bShadowRope);

		// ground anchor under rope end, eye oriented toward Hand
		const float EndGround = ThreeBody::TerrainHeightM(EndM.X, EndM.Y);
		const FVector BackF = HandM - EndM;
		const float AnchorYaw = FMath::RadiansToDegrees(FMath::Atan2(BackF.Y, BackF.X));
		UStaticMeshComponent* Anchor = MakeComp(Director, *RT, GetMesh(*RT, TEXT("anchor")), SceneParent, TEXT("Anchor"), StationIndex,
			FVector(EndM.X * ThreeBody::M2U, EndM.Y * ThreeBody::M2U, EndGround * ThreeBody::M2U),
			FRotator(0.0f, AnchorYaw, 0.0f), FVector(1.0f), Cfg.CullAnchor, Cfg.bShadowAnchor);
		if (!Anchor || !ShortSeg || !LongSeg)
		{
			// partial failure unlikely once assets are ready; keep deterministic fallback
			return false;
		}
		++RT->StationsBuilt;
		if (RT->StationsBuilt == ThreeBodyWorldData::NumWorkerStations)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPendulumArt: PA_STATIONS_DONE stations=%d comps=%d"), RT->StationsBuilt, RT->CompCount);
		}
		return true;
	}
}
