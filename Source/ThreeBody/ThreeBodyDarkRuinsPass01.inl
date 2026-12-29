#pragma once

// 朝歌岩壁 Pass01：Dark Ruins Megascans Sample 极小子集（4 个扫描网格 + 工程内轻量 2K 岩石材质与中继 MI）。
// 仅由 ThreeBodyWorldDirector.cpp 包含；不修改头文件/UCLASS 布局/反射声明/Config/插件，Live Coding 友好。
// 配置：Content/Data/threebody-dark-ruins-pass01.json（由 Tools/DarkRuinsPass01/build_dark_ruins_pass01.py 生成）。
// 策略：
//   - 仅接入朝歌王宫洞门（G）两侧与基座，改善近景光滑金字塔/山体；不进入 A–B 主线场景。
//   - 接近洞门或 G 卫兵预览时按需懒加载；A–B 远处不加载、不创建组件、不产生绘制。
//   - 纯视觉 StaticMeshComponent：无碰撞、无重叠事件、不参与导航、禁止物理与贴花；
//     全部网格仅引用工程内 2K 贴图材质，无大贴图、无虚拟纹理、无 Nanite 强制。
//   - 退出 PIE 经 FWorldDelegates::OnWorldCleanup 释放运行时表与 GC 引用。

#include "Engine/World.h"
#include "Engine/StaticMesh.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "UObject/GCObject.h"
#include "UObject/UObjectGlobals.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/PlatformTime.h"
#include "ThreeBodyWorldDirector.h"

namespace ThreeBodyDarkRuinsPass01
{
	struct FAssetSpec
	{
		FString Id;
		FString MeshPath;
	};

	struct FRockSpec
	{
		FString Id;
		FString Role;
		FString AssetId;
		FVector LocCm = FVector::ZeroVector;
		FRotator Rot = FRotator::ZeroRotator;
		FVector Scale = FVector(1.0f);
		bool bCastShadow = true;
	};

	struct FConfig
	{
		bool bValid = false;
		FString SourcePath;
		FVector PortalCenterCm = FVector::ZeroVector;
		float PreloadRadiusCm = 14000.0f;
		float ActiveRadiusCm = 14000.0f;
		float CullDistanceCm = 16000.0f;
		TArray<FAssetSpec> Assets;
		TArray<FRockSpec> Rocks;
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
		virtual FString GetReferencerName() const override { return TEXT("ThreeBodyDarkRuinsPass01GC"); }
		void ResetObjects() { Objects.Empty(); }
	};

	struct FRuntime
	{
		TWeakObjectPtr<AThreeBodyWorldDirector> Director;
		TWeakObjectPtr<UWorld> World;
		FConfig Config;
		FGCHolder GC;
		TMap<FString, UStaticMesh*> Meshes;
		TArray<TWeakObjectPtr<UStaticMeshComponent>> RockComps;
		TWeakObjectPtr<USceneComponent> Root;
		bool bAttempted = false;
		bool bBuilt = false;
		bool bVisible = false;
		bool bVisibilityInitialized = false;
		bool bLoggedDeferred = false;
		bool bLoggedVisible = false;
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

	inline bool ReadVec3D(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 3) return false;
		Out = FVector((*Arr)[0]->AsNumber(), (*Arr)[1]->AsNumber(), (*Arr)[2]->AsNumber());
		return true;
	}


	inline bool LoadConfig(FConfig& Out)
	{
		Out = FConfig();
		Out.SourcePath = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / ThreeBodyScene::AssetPath(TEXT("threebody-dark-ruins-pass01")));
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Out.SourcePath))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyDarkRuinsPass01: CONFIG missing path=%s"), *Out.SourcePath);
			return false;
		}
		TSharedPtr<FJsonObject> Root;
		if (!ThreeBodyScene::Prepare(TEXT("ruins"),Text)) return false;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyDarkRuinsPass01: CONFIG parse_failed path=%s"), *Out.SourcePath);
			return false;
		}
		if (!ReadVec3D(Root, TEXT("portal_center_cm"), Out.PortalCenterCm)) return false;

		const TSharedPtr<FJsonObject>* PerfObj = nullptr;
		if (Root->TryGetObjectField(TEXT("performance"), PerfObj) && PerfObj && PerfObj->IsValid())
		{
			ReadNum(*PerfObj, TEXT("preload_radius_cm"), Out.PreloadRadiusCm);
			ReadNum(*PerfObj, TEXT("active_radius_cm"), Out.ActiveRadiusCm);
			ReadNum(*PerfObj, TEXT("cull_distance_cm"), Out.CullDistanceCm);
		}

		const TArray<TSharedPtr<FJsonValue>>* AssetArr = nullptr;
		if (Root->TryGetArrayField(TEXT("assets"), AssetArr) && AssetArr)
		{
			for (const TSharedPtr<FJsonValue>& Val : *AssetArr)
			{
				const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
				if (!Obj.IsValid()) continue;
				FAssetSpec A;
				ReadStr(Obj, TEXT("id"), A.Id);
				ReadStr(Obj, TEXT("mesh"), A.MeshPath);
				Out.Assets.Add(MoveTemp(A));
			}
		}
		const TArray<TSharedPtr<FJsonValue>>* RockArr = nullptr;
		if (Root->TryGetArrayField(TEXT("rocks"), RockArr) && RockArr)
		{
			for (const TSharedPtr<FJsonValue>& Val : *RockArr)
			{
				const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
				if (!Obj.IsValid()) continue;
				FRockSpec R;
				ReadStr(Obj, TEXT("id"), R.Id);
				ReadStr(Obj, TEXT("role"), R.Role);
				ReadStr(Obj, TEXT("asset"), R.AssetId);
				ReadVec3D(Obj, TEXT("loc_cm"), R.LocCm);
				FVector RotDeg(0.0f);
				if (ReadVec3D(Obj, TEXT("rot_deg"), RotDeg)) R.Rot = FRotator(RotDeg.X, RotDeg.Y, RotDeg.Z);
				ReadVec3D(Obj, TEXT("scale"), R.Scale);
				ReadBool(Obj, TEXT("cast_shadow"), R.bCastShadow);
				Out.Rocks.Add(MoveTemp(R));
			}
		}
		Root->TryGetBoolField(TEXT("valid"), Out.bValid);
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

	inline void EnsureBuilt(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		if (!Director || RT.bAttempted) return;
		RT.bAttempted = true;
		const double Start = FPlatformTime::Seconds();
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyDarkRuinsPass01: DR_LOAD_BEGIN reason=on_demand assets_cfg=%d rocks_cfg=%d"), RT.Config.Assets.Num(), RT.Config.Rocks.Num());

		for (const FAssetSpec& Spec : RT.Config.Assets)
		{
			UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Spec.MeshPath);
			if (!Mesh)
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyDarkRuinsPass01: DR_ASSET_MISSING id=%s path=%s"), *Spec.Id, *Spec.MeshPath);
				continue;
			}
			RT.GC.Objects.AddUnique(Mesh);
			RT.Meshes.Add(Spec.Id, Mesh);
			UMaterialInterface* Mat0 = Mesh->GetMaterial(0);
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyDarkRuinsPass01: DR_ASSET id=%s mesh=%s lods=%d tris_lod0=%d mat0=%s"),
				*Spec.Id, *Mesh->GetPathName(), Mesh->GetNumLODs(), Mesh->GetNumTriangles(0),
				Mat0 ? *Mat0->GetPathName() : TEXT("None"));
		}
		USceneComponent* Root = NewObject<USceneComponent>(Director, FName(TEXT("DarkRuinsPass01_Root")));
		if (!Root) return;
		Root->SetMobility(EComponentMobility::Movable);
		Root->SetupAttachment(Director->GetRootComponent());
		Root->RegisterComponent();
		Root->SetVisibility(false, true);
		RT.Root = Root;

		int32 BuiltCount = 0;
		int32 MissingCount = 0;
		int64 TotalTris = 0;
		int32 ShadowCount = 0;
		for (const FRockSpec& Spec : RT.Config.Rocks)
		{
			UStaticMesh** Found = RT.Meshes.Find(Spec.AssetId);
			UStaticMesh* Mesh = Found ? *Found : nullptr;
			if (!Mesh) { ++MissingCount; continue; }
			UStaticMeshComponent* Comp = NewObject<UStaticMeshComponent>(Director, FName(*FString::Printf(TEXT("DarkRuins_%s"), *Spec.Id)));
			if (!Comp) { ++MissingCount; continue; }
			Comp->SetMobility(EComponentMobility::Movable);
			Comp->SetupAttachment(Root);
			FVector Pivot = Spec.LocCm, Scale = Spec.Scale;
			const bool Tall = Spec.AssetId == TEXT("quarry_cliff");
			if (Tall || Spec.AssetId == TEXT("cracked_cliff"))
			{
				// Preserve the footprint, replacing open scan sheets with solid boulders.
				auto* Rock = LoadObject<UStaticMesh>(nullptr, Tall ?
					*ThreeBodyScene::AssetPath(TEXT("SM_Beach_Boulder_ukopeess_01_N1")) :
					*ThreeBodyScene::AssetPath(TEXT("SM_Beach_Boulder_uisjbbis_01_N1")));
				if (Rock)
				{
					const auto B=Mesh->GetBounds(), R=Rock->GetBounds();
					FVector Center=Pivot+Spec.Rot.RotateVector(B.Origin*Scale);
					Scale=B.BoxExtent*Scale/R.BoxExtent;
					Center.Z-=R.BoxExtent.Z*Scale.Z*.17;
					Pivot=Center-Spec.Rot.RotateVector(R.Origin*Scale);
					Mesh=Rock;
				}
			}
			Comp->SetStaticMesh(Mesh);
			Comp->SetCollisionObjectType(ECC_WorldStatic);
			Comp->SetCollisionResponseToAllChannels(ECR_Block);
			Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Comp->SetGenerateOverlapEvents(false);
			Comp->SetSimulatePhysics(false);
			Comp->SetEnableGravity(false);
			Comp->SetCanEverAffectNavigation(false);
			Comp->SetReceivesDecals(false);
			Comp->SetCastShadow(Spec.bCastShadow);
			Comp->SetCullDistance(RT.Config.CullDistanceCm);
			Comp->bAffectDistanceFieldLighting = false;
			Comp->bAffectDynamicIndirectLighting = false;
			Comp->RegisterComponent();
			Comp->SetWorldLocationAndRotation(Pivot, Spec.Rot);
			Comp->SetWorldScale3D(Scale);
			Comp->SetVisibility(false, true);
			RT.RockComps.Add(Comp);
			++BuiltCount;
			if (Spec.bCastShadow) ++ShadowCount;
			TotalTris += Mesh->GetNumTriangles(0);
		}
		RT.bBuilt = BuiltCount > 0;
		const double ElapsedMs = (FPlatformTime::Seconds() - Start) * 1000.0;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyDarkRuinsPass01: DR_LOAD_DONE elapsed_ms=%.1f built=%d/%d assets=%d missing=%d tris_lod0=%lld shadows=%d collision=when_visible vt=0 textures=shared2k"),
			ElapsedMs, BuiltCount, RT.Config.Rocks.Num(), RT.Meshes.Num(), MissingCount, (long long)TotalTris, ShadowCount);
	}

	inline void Build(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		EnsureWorldCleanupDelegate();
		TSharedPtr<FRuntime> RT = MakeShared<FRuntime>();
		if (!LoadConfig(RT->Config))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyDarkRuinsPass01: DR_BUILD skipped config_invalid path=%s"), *RT->Config.SourcePath);
			return;
		}
		RT->Director = Director;
		RT->World = Director->GetWorld();
		RuntimeMap().Add(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), RT);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyDarkRuinsPass01: DR_BUILD config=%s assets=%d rocks=%d preload_radius_cm=%.0f active_radius_cm=%.0f cull_cm=%.0f lazy_load=1"),
			*RT->Config.SourcePath, RT->Config.Assets.Num(), RT->Config.Rocks.Num(),
			RT->Config.PreloadRadiusCm, RT->Config.ActiveRadiusCm, RT->Config.CullDistanceCm);
	}

	inline void Tick(AThreeBodyWorldDirector* Director, float Time, float DeltaTime, const FVector& FocusCm)
	{
		TSharedPtr<FRuntime> RT = FindRuntime(Director);
		if (!RT.IsValid()) return;
		UWorld* World = Director ? Director->GetWorld() : nullptr;
		if (!World) return;
		FVector CamCm = FocusCm;
		if (APlayerController* PC = World->GetFirstPlayerController())
		{
			if (PC->PlayerCameraManager) CamCm = PC->PlayerCameraManager->GetCameraLocation();
		}
		const float Dist = FMath::Min(FVector::Dist(FocusCm, RT->Config.PortalCenterCm), FVector::Dist(CamCm, RT->Config.PortalCenterCm));
		const bool bPreview = ThreeBodyGuardPass01::IsPreviewActive(Director);
		auto Request = ThreeBodyScene::Request(TEXT("portal"));
		Request->SetNumberField(TEXT("scene"),Director->GetUniqueID());
		Request->SetNumberField(TEXT("now"),FPlatformTime::Seconds());
		Request->SetNumberField(TEXT("distance"), Dist);
		Request->SetNumberField(TEXT("preload"), RT->Config.PreloadRadiusCm);
		Request->SetNumberField(TEXT("active"), RT->Config.ActiveRadiusCm);
		Request->SetBoolField(TEXT("preview"), bPreview);
		FString Reply;
		int32 Mask;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"), Request, Reply)
			|| !LexTryParseString(Mask,*Reply) || Mask<0 || Mask>3) return;
		const bool bNeed = (Mask & 1) != 0;
		if (!bNeed && !RT->bAttempted && !RT->bLoggedDeferred)
		{
			RT->bLoggedDeferred = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyDarkRuinsPass01: DR_DEFERRED dist_cm=%.0f preload_radius_cm=%.0f assets_loaded=0"), Dist, RT->Config.PreloadRadiusCm);
		}
		if (bNeed && !RT->bAttempted)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyDarkRuinsPass01: DR_LOAD_TRIGGER reason=%s dist_cm=%.0f radius_cm=%.0f"),
				bPreview ? TEXT("guard_preview") : TEXT("proximity"), Dist, RT->Config.PreloadRadiusCm);
			EnsureBuilt(Director, *RT);
		}
		if (!RT->bBuilt) return;
		const bool bWantVisible = (Mask & 2) != 0;
		if (!RT->bVisibilityInitialized || bWantVisible != RT->bVisible)
		{
			RT->bVisibilityInitialized = true;
			RT->bVisible = bWantVisible;
			if (USceneComponent* Root = RT->Root.Get()) Root->SetVisibility(bWantVisible, true);
			for (const auto& WeakRock : RT->RockComps)
				if (auto* Rock = WeakRock.Get())
					Rock->SetCollisionEnabled(bWantVisible ? ECollisionEnabled::QueryOnly : ECollisionEnabled::NoCollision);
			if (bWantVisible)
			{
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyDarkRuinsPass01: DR_VISIBLE visible=1 comps=%d dist_cm=%.0f preview=%d"), RT->RockComps.Num(), Dist, bPreview ? 1 : 0);
			}
			else if (bWantVisible == false && Dist > RT->Config.ActiveRadiusCm)
			{
				UE_LOG(LogThreeBody, Verbose, TEXT("ThreeBodyDarkRuinsPass01: DR_VISIBLE visible=0 dist_cm=%.0f"), Dist);
			}
		}
	}

	inline void ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector> Key, bool bDestroyVisuals)
	{
		TSharedPtr<FRuntime> RT;
		if (!RuntimeMap().RemoveAndCopyValue(Key, RT) || !RT.IsValid()) return;
		if (bDestroyVisuals)
		{
			for (const TWeakObjectPtr<UStaticMeshComponent>& CompPtr : RT->RockComps)
			{
				if (UStaticMeshComponent* Comp = CompPtr.Get())
				{
					if (IsValid(Comp)) Comp->DestroyComponent();
				}
			}
			if (USceneComponent* Root = RT->Root.Get())
			{
				if (IsValid(Root)) Root->DestroyComponent();
			}
		}
		RT->RockComps.Reset();
		RT->Root.Reset();
		RT->Meshes.Reset();
		RT->GC.ResetObjects();
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyDarkRuinsPass01: DR_RELEASE destroy=%d world_cleanup=%d"), bDestroyVisuals ? 1 : 0, bDestroyVisuals ? 0 : 1);
	}

	inline void ResetDirector(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), true);
	}
}
