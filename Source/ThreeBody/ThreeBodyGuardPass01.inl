#pragma once

// 朝歌卫士 Pass01：真实主工程持久接入 /Game/Guard 的 Chinese Ancient Guard。
// 仅由 ThreeBodyWorldDirector.cpp 包含；不修改头文件/UCLASS 布局/反射类型，Live Coding 友好。
// 配置：Content/Data/threebody-guard-pass01.json。
// 策略：
//   - 王宫洞门平台两侧两名卫士（关隘/城门守卫），不进入 A–B 原著主线；
//   - 仅在接近王宫洞门或按 G 进入专属验收预览时按需懒加载少量 /Game/Guard 子集；
//   - 源网格隐藏播放示例序列，守卫本体用 ABP_Guard 原地重定向（避免 T 姿假人）；
//   - 关闭 ChaosCloth/Groom 模拟、源渲染，守卫强制 LOD1；G 进入/退出验收相机，F 循环动作；
//   - 头部 LeaderPose + ARKit Morph（警惕眉/眯眼/眨眼），双 Groom 绑定 SK_Guard_Head。
//   - 不保存/不新建任何资产，不打开示例地图，不触碰 B/文王/海人与 C# 规则。

#include "Engine/World.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimInstance.h"
#include "Animation/Skeleton.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Components/PointLightComponent.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "UObject/GCObject.h"
#include "UObject/UObjectGlobals.h"
#include "UObject/UnrealType.h"
#include "InputCoreTypes.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/PlatformTime.h"
#include "ThreeBodyPlayerController.h"
#include "ThreeBodyGameMode.h"

namespace ThreeBodyGuardPass01
{
	// ------------------------------------------------------------------ 配置结构
	struct FGroomSpec
	{
		FString Name;
		FString AssetPath;
		FString BindingPath;
	};

	struct FAnimSpec
	{
		FString Key;
		FString Label;
		FString Path;
		bool bLoop = true;
		float Rate = 1.0f;
	};

	struct FGuardSpec
	{
		FString Id;
		FString Role;
		FVector FeetCm = FVector::ZeroVector;
		float YawDeg = 0.0f;
		float MeshYawOffsetDeg = -90.0f;
		float Scale = 1.0f;
		float IdlePhase = 0.0f;
		FString IdleAnim = TEXT("idle");
	};

	struct FPerfConfig
	{
		float PreloadRadiusCm = 14000.0f;
		float ActiveRadiusCm = 14000.0f;
		int32 BodyForcedLod = 2;
		int32 HeadForcedLod = 2;
		bool bBodyCastShadow = true;
		bool bHeadCastShadow = true;
		bool bGroomCastShadow = false;
		bool bDisableCloth = true;
		bool bGroomSimulation = false;
		bool bMorphExpression = true;
		float BlinkIntervalSec = 5.2f;
		float BlinkSeconds = 0.14f;
		float SternBrow = 0.075f;
		float SternSquint = 0.032f;
		float SternMouthPress = 0.038f;
		float GainIdle = 1.0f;
		float GainWalk = 0.55f;
		float GainJog = 1.35f;
		float GainAttack = 2.65f;
	};

	struct FLightSpec
	{
		FString Name;
		FString Mode = TEXT("preview"); // preview | environment
		FVector LocCm = FVector::ZeroVector;
		float Intensity = 0.0f;
		float RadiusCm = 800.0f;
		FLinearColor Color = FLinearColor(1.0f, 0.85f, 0.72f, 1.0f);
		float SourceRadiusCm = 12.0f;
		float SpecularScale = 0.3f;
		float Pulse = 0.0f;
		float Phase = 0.0f;
	};

	struct FConfig
	{
		bool bValid = false;
		FString SourcePath;
		FString SourceMesh;
		FString SourceFallbackMesh;
		FString BodyMesh;
		FString HeadMesh;
		FString AnimBlueprint;
		TArray<FGroomSpec> Grooms;
		TMap<FString, FAnimSpec> Anims;
		TArray<FGuardSpec> Guards;
		FString TriggerKey = TEXT("G");
		FString ActionKey = TEXT("F");
		FString PreviewHint;
		FVector PreviewCamLoc = FVector::ZeroVector;
		FVector PreviewTarget = FVector::ZeroVector;
		float PreviewFov = 78.0f;
		float PreviewBlend = 0.15f;
		// Legacy single-fill fields (fallback only when "lights" is absent/empty).
		float PreviewFillIntensity = 0.0f;
		float PreviewFillRadiusCm = 1100.0f;
		FVector PreviewFillLocCm = FVector::ZeroVector;
		FLinearColor PreviewFillColor = FLinearColor(1.0f, 0.78f, 0.58f, 1.0f);
		// Multi-light rig (preview-only beauty lights + local portal environment lights).
		TArray<FLightSpec> Lights;
		float EnvActiveRadiusCm = 3200.0f;
		FVector EnvCenterCm = FVector::ZeroVector;
		TArray<FString> PreviewActions;
		FPerfConfig Perf;
	};

	// ------------------------------------------------------------------ JSON 读取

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

	inline bool ReadInt(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, int32& Out)
	{
		double V = 0.0;
		if (Obj.IsValid() && Obj->TryGetNumberField(Key, V))
		{
			Out = FMath::RoundToInt(V);
			return true;
		}
		return false;
	}

	inline bool ReadBool(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, bool& Out)
	{
		return Obj.IsValid() && Obj->TryGetBoolField(Key, Out);
	}

	inline bool ReadVec3(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 3) return false;
		Out = FVector((*Arr)[0]->AsNumber(), (*Arr)[1]->AsNumber(), (*Arr)[2]->AsNumber());
		return true;
	}

	inline bool LoadConfig(AThreeBodyWorldDirector* Director, FConfig& Out)
	{
		Out = FConfig();
		const FString Path = FPaths::ProjectContentDir() / ThreeBodyScene::AssetPath(TEXT("threebody-guard-pass01"));
		Out.SourcePath = FPaths::ConvertRelativePathToFull(Path);
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyGuardPass01: CONFIG missing path=%s"), *Out.SourcePath);
			return false;
		}
		TSharedPtr<FJsonObject> Root;
		if (!ThreeBodyScene::Prepare(TEXT("guards"),Text, Director)) return false;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyGuardPass01: CONFIG parse_failed path=%s"), *Out.SourcePath);
			return false;
		}

		const TSharedPtr<FJsonObject>* AssetsObj = nullptr;
		if (!Root->TryGetObjectField(TEXT("assets"), AssetsObj) || !AssetsObj || !AssetsObj->IsValid()) return false;
		ReadStr(*AssetsObj, TEXT("source_mesh"), Out.SourceMesh);
		ReadStr(*AssetsObj, TEXT("source_fallback_mesh"), Out.SourceFallbackMesh);
		ReadStr(*AssetsObj, TEXT("body_mesh"), Out.BodyMesh);
		ReadStr(*AssetsObj, TEXT("head_mesh"), Out.HeadMesh);
		ReadStr(*AssetsObj, TEXT("anim_blueprint"), Out.AnimBlueprint);

		const TArray<TSharedPtr<FJsonValue>>* GroomArr = nullptr;
		if ((*AssetsObj)->TryGetArrayField(TEXT("grooms"), GroomArr) && GroomArr)
		{
			for (const TSharedPtr<FJsonValue>& Val : *GroomArr)
			{
				const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
				if (!Obj.IsValid()) continue;
				FGroomSpec G;
				ReadStr(Obj, TEXT("name"), G.Name);
				ReadStr(Obj, TEXT("asset"), G.AssetPath);
				ReadStr(Obj, TEXT("binding"), G.BindingPath);
				if (!G.AssetPath.IsEmpty() && !G.BindingPath.IsEmpty()) Out.Grooms.Add(MoveTemp(G));
			}
		}

		const TSharedPtr<FJsonObject>* AnimsObj = nullptr;
		if ((*AssetsObj)->TryGetObjectField(TEXT("animations"), AnimsObj) && AnimsObj && AnimsObj->IsValid())
		{
			for (const TCHAR* Key : { TEXT("idle"), TEXT("walk"), TEXT("jog"), TEXT("attack") })
			{
				const TSharedPtr<FJsonObject>* Obj = nullptr;
				if (!(*AnimsObj)->TryGetObjectField(Key, Obj) || !Obj || !Obj->IsValid()) continue;
				FAnimSpec S;
				S.Key = Key;
				ReadStr(*Obj, TEXT("label"), S.Label);
				ReadStr(*Obj, TEXT("path"), S.Path);
				ReadBool(*Obj, TEXT("loop"), S.bLoop);
				ReadNum(*Obj, TEXT("rate"), S.Rate);
				Out.Anims.Add(S.Key, MoveTemp(S));
			}
		}

		const TArray<TSharedPtr<FJsonValue>>* GuardArr = nullptr;
		if (Root->TryGetArrayField(TEXT("guards"), GuardArr) && GuardArr)
		{
			for (const TSharedPtr<FJsonValue>& Val : *GuardArr)
			{
				const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
				if (!Obj.IsValid()) continue;
				FGuardSpec G;
				ReadStr(Obj, TEXT("id"), G.Id);
				ReadStr(Obj, TEXT("role"), G.Role);
				float X = 0.0f, Y = 0.0f, Z = 0.0f;
				ReadNum(Obj, TEXT("x_cm"), X);
				ReadNum(Obj, TEXT("y_cm"), Y);
				ReadNum(Obj, TEXT("z_cm"), Z);
				G.FeetCm = FVector(X, Y, Z);
				ReadNum(Obj, TEXT("yaw_deg"), G.YawDeg);
				ReadNum(Obj, TEXT("mesh_yaw_offset_deg"), G.MeshYawOffsetDeg);
				ReadNum(Obj, TEXT("scale"), G.Scale);
				ReadNum(Obj, TEXT("idle_phase"), G.IdlePhase);
				ReadStr(Obj, TEXT("idle_anim"), G.IdleAnim);
				Out.Guards.Add(MoveTemp(G));
			}
		}

		const TSharedPtr<FJsonObject>* PerfObj = nullptr;
		if (Root->TryGetObjectField(TEXT("performance"), PerfObj) && PerfObj && PerfObj->IsValid())
		{
			ReadNum(*PerfObj, TEXT("preload_radius_cm"), Out.Perf.PreloadRadiusCm);
			ReadNum(*PerfObj, TEXT("active_radius_cm"), Out.Perf.ActiveRadiusCm);
			ReadInt(*PerfObj, TEXT("body_forced_lod"), Out.Perf.BodyForcedLod);
			ReadInt(*PerfObj, TEXT("head_forced_lod"), Out.Perf.HeadForcedLod);
			ReadBool(*PerfObj, TEXT("body_cast_shadow"), Out.Perf.bBodyCastShadow);
			ReadBool(*PerfObj, TEXT("head_cast_shadow"), Out.Perf.bHeadCastShadow);
			ReadBool(*PerfObj, TEXT("groom_cast_shadow"), Out.Perf.bGroomCastShadow);
			ReadBool(*PerfObj, TEXT("disable_cloth"), Out.Perf.bDisableCloth);
			ReadBool(*PerfObj, TEXT("groom_simulation"), Out.Perf.bGroomSimulation);
			ReadBool(*PerfObj, TEXT("morph_expression"), Out.Perf.bMorphExpression);
			ReadNum(*PerfObj, TEXT("blink_interval_sec"), Out.Perf.BlinkIntervalSec);
			ReadNum(*PerfObj, TEXT("blink_seconds"), Out.Perf.BlinkSeconds);
			ReadNum(*PerfObj, TEXT("stern_brow"), Out.Perf.SternBrow);
			ReadNum(*PerfObj, TEXT("stern_squint"), Out.Perf.SternSquint);
			ReadNum(*PerfObj, TEXT("stern_mouth_press"), Out.Perf.SternMouthPress);
			const TSharedPtr<FJsonObject>* GainObj = nullptr;
			if ((*PerfObj)->TryGetObjectField(TEXT("action_expression_gain"), GainObj) && GainObj && GainObj->IsValid())
			{
				double GainV = 0.0;
				if ((*GainObj)->TryGetNumberField(TEXT("idle"), GainV)) Out.Perf.GainIdle = static_cast<float>(GainV);
				if ((*GainObj)->TryGetNumberField(TEXT("walk"), GainV)) Out.Perf.GainWalk = static_cast<float>(GainV);
				if ((*GainObj)->TryGetNumberField(TEXT("jog"), GainV)) Out.Perf.GainJog = static_cast<float>(GainV);
				if ((*GainObj)->TryGetNumberField(TEXT("attack"), GainV)) Out.Perf.GainAttack = static_cast<float>(GainV);
			}
		}

		const TSharedPtr<FJsonObject>* PreviewObj = nullptr;
		if (Root->TryGetObjectField(TEXT("preview"), PreviewObj) && PreviewObj && PreviewObj->IsValid())
		{
			ReadStr(*PreviewObj, TEXT("trigger_key"), Out.TriggerKey);
			ReadStr(*PreviewObj, TEXT("action_key"), Out.ActionKey);
			ReadStr(*PreviewObj, TEXT("hint"), Out.PreviewHint);
			ReadVec3(*PreviewObj, TEXT("camera_location_cm"), Out.PreviewCamLoc);
			ReadVec3(*PreviewObj, TEXT("camera_target_cm"), Out.PreviewTarget);
			ReadNum(*PreviewObj, TEXT("fov_deg"), Out.PreviewFov);
			ReadNum(*PreviewObj, TEXT("blend_seconds"), Out.PreviewBlend);
			ReadNum(*PreviewObj, TEXT("fill_intensity"), Out.PreviewFillIntensity);
			ReadNum(*PreviewObj, TEXT("fill_radius_cm"), Out.PreviewFillRadiusCm);
			ReadVec3(*PreviewObj, TEXT("fill_location_cm"), Out.PreviewFillLocCm);
			FVector FillCol(1.0f, 0.78f, 0.58f);
			if (ReadVec3(*PreviewObj, TEXT("fill_color"), FillCol))
			{
				Out.PreviewFillColor = FLinearColor(static_cast<float>(FillCol.X), static_cast<float>(FillCol.Y),
					static_cast<float>(FillCol.Z), 1.0f);
			}
			const TArray<TSharedPtr<FJsonValue>>* LightArr = nullptr;
			if ((*PreviewObj)->TryGetArrayField(TEXT("lights"), LightArr) && LightArr)
			{
				for (const TSharedPtr<FJsonValue>& Val : *LightArr)
				{
					const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
					if (!Obj.IsValid()) continue;
					FLightSpec L;
					ReadStr(Obj, TEXT("name"), L.Name);
					ReadStr(Obj, TEXT("mode"), L.Mode);
					ReadVec3(Obj, TEXT("loc_cm"), L.LocCm);
					ReadNum(Obj, TEXT("intensity"), L.Intensity);
					ReadNum(Obj, TEXT("radius_cm"), L.RadiusCm);
					FVector Col(1.0f, 0.85f, 0.72f);
					if (ReadVec3(Obj, TEXT("color"), Col))
					{
						L.Color = FLinearColor(static_cast<float>(Col.X), static_cast<float>(Col.Y),
							static_cast<float>(Col.Z), 1.0f);
					}
					ReadNum(Obj, TEXT("source_radius_cm"), L.SourceRadiusCm);
					ReadNum(Obj, TEXT("specular_scale"), L.SpecularScale);
					ReadNum(Obj, TEXT("pulse"), L.Pulse);
					ReadNum(Obj, TEXT("phase"), L.Phase);
					Out.Lights.Add(MoveTemp(L));
				}
			}
			ReadNum(*PreviewObj, TEXT("env_active_radius_cm"), Out.EnvActiveRadiusCm);
			ReadVec3(*PreviewObj, TEXT("env_center_cm"), Out.EnvCenterCm);
			const TArray<TSharedPtr<FJsonValue>>* ActArr = nullptr;
			if ((*PreviewObj)->TryGetArrayField(TEXT("actions"), ActArr) && ActArr)
			{
				for (const TSharedPtr<FJsonValue>& Val : *ActArr)
				{
					const FString Key = Val.IsValid() ? Val->AsString() : FString();
					Out.PreviewActions.Add(Key);
				}
			}
		}

		Root->TryGetBoolField(TEXT("valid"), Out.bValid);
		return Out.bValid;
	}

	// ------------------------------------------------------------------ 运行时状态
	struct FGuardGCHolder : public FGCObject
	{
		TArray<TObjectPtr<UObject>> Objects;

		virtual void AddReferencedObjects(FReferenceCollector& Collector) override
		{
			for (TObjectPtr<UObject>& Obj : Objects)
			{
				if (Obj) Collector.AddReferencedObject(Obj);
			}
		}
		virtual FString GetReferencerName() const override { return TEXT("ThreeBodyGuardPass01GC"); }
		void ResetObjects() { Objects.Empty(); }
	};

	struct FLoadedGroom
	{
		UObject* GroomAsset = nullptr;
		UObject* BindingAsset = nullptr;
		FString AssetPath;
		FString BindingPath;
	};

	struct FLoadedAssets
	{
		bool bAttempted = false;
		bool bLoaded = false;
		USkeletalMesh* SourceMesh = nullptr;
		USkeletalMesh* BodyMesh = nullptr;
		USkeletalMesh* HeadMesh = nullptr;
		UClass* AnimBlueprintClass = nullptr;
		TArray<FLoadedGroom> Grooms;
		TMap<FString, UAnimSequence*> AnimCache;
	};

	struct FGuardState
	{
		FString Id;
		FString Role;
		FVector FeetCm = FVector::ZeroVector;
		float YawDeg = 0.0f;
		float MeshYawOffsetDeg = -90.0f;
		float Scale = 1.0f;
		float IdlePhase = 0.0f;
		FString IdleAnimKey = TEXT("idle");

		TWeakObjectPtr<USceneComponent> Root;
		TWeakObjectPtr<USkeletalMeshComponent> Source;
		TWeakObjectPtr<USkeletalMeshComponent> Body;
		TWeakObjectPtr<USkeletalMeshComponent> Head;
		TArray<TWeakObjectPtr<USceneComponent>> Grooms;

		bool bVisualBuilt = false;
		bool bActive = false;
		bool bVisibilityInitialized = false;
		bool bLoggedActive = false;
		FString CurrentAction;
		FString CurrentAnimPath;

		bool bMorphResolved = false;
		FName MorphBlinkL;
		FName MorphBlinkR;
		FName MorphBrowL;
		FName MorphBrowR;
		FName MorphSquintL;
		FName MorphSquintR;
		FName MorphMouthL;
		FName MorphMouthR;
		float ExprSeed = 0.0f;
		bool bLoggedExprBlink = false;
		bool bLoggedExprState = false;
	};

	struct FActiveLight
	{
		TWeakObjectPtr<UPointLightComponent> Comp;
		FString Name;
		bool bPreviewOnly = true;
		FLinearColor Color = FLinearColor::White;
		float BaseIntensity = 0.0f;
		float RadiusCm = 800.0f;
		float CurrentIntensity = 0.0f;
		float Pulse = 0.0f;
		float Phase = 0.0f;
	};

	struct FRuntime
	{
		TWeakObjectPtr<AThreeBodyWorldDirector> Director;
		TWeakObjectPtr<UWorld> World;
		FConfig Config;
		FGuardGCHolder GC;
		FLoadedAssets Assets;
		TArray<FGuardState> Guards;
		TWeakObjectPtr<ACameraActor> PreviewCamera;
		TArray<FActiveLight> Lights;
		bool bLightsCreated = false;
		bool bLoggedPreviewLightsOn = false;
		TWeakObjectPtr<AActor> SavedViewTarget;
		bool bPreviewActive = false;
		int32 PreviewActionIndex = 0;
		bool bLoggedDeferred = false;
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

	inline bool IsPreviewActive(AThreeBodyWorldDirector* Director)
	{
		TSharedPtr<FRuntime> RT = FindRuntime(Director);
		return RT.IsValid() && RT->bPreviewActive;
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
				if (Pair.Value.IsValid() && Pair.Value->World.Get() == CleanedWorld)
				{
					ToRelease.Add(Pair.Key);
				}
			}
			for (const TWeakObjectPtr<AThreeBodyWorldDirector>& Key : ToRelease)
			{
				ReleaseRuntime(Key, false);
			}
		});
	}

	// ------------------------------------------------------------------ 资源加载辅助
	inline USkeletalMesh* LoadSkeletalMeshAsset(const FString& Path, FGuardGCHolder& GC)
	{
		if (Path.IsEmpty()) return nullptr;
		USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr, *Path);
		if (Mesh) GC.Objects.AddUnique(Mesh);
		return Mesh;
	}

	inline UObject* LoadGenericAsset(const FString& Path, FGuardGCHolder& GC)
	{
		if (Path.IsEmpty()) return nullptr;
		UObject* Obj = LoadObject<UObject>(nullptr, *Path);
		if (Obj) GC.Objects.AddUnique(Obj);
		return Obj;
	}

	inline bool IsUsableSourceMesh(const USkeletalMesh* Mesh)
	{
		if (!Mesh) return false;
		const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
		if (Ref.GetRawBoneNum() < 20) return false;
		return Ref.FindBoneIndex(FName(TEXT("pelvis"))) != INDEX_NONE
			&& Ref.FindBoneIndex(FName(TEXT("spine_03"))) != INDEX_NONE
			&& Ref.FindBoneIndex(FName(TEXT("hand_l"))) != INDEX_NONE
			&& Ref.FindBoneIndex(FName(TEXT("head"))) != INDEX_NONE;
	}

	inline UAnimSequence* GetAnimSequence(FRuntime& RT, const FString& Key)
	{
		if (UAnimSequence** Found = RT.Assets.AnimCache.Find(Key)) return *Found;
		const FAnimSpec* Spec = RT.Config.Anims.Find(Key);
		if (!Spec) return nullptr;
		UAnimSequence* Seq = LoadObject<UAnimSequence>(nullptr, *Spec->Path);
		if (!Seq)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyGuardPass01: ANIM_LOAD_FAILED key=%s path=%s"), *Key, *Spec->Path);
			return nullptr;
		}
		RT.GC.Objects.AddUnique(Seq);
		RT.Assets.AnimCache.Add(Key, Seq);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: ANIM_LOAD key=%s path=%s length=%.2fs loop=%d rate=%.2f skeleton=%s"),
			*Key, *Seq->GetPathName(), Seq->GetPlayLength(), Spec->bLoop ? 1 : 0, Spec->Rate,
			Seq->GetSkeleton() ? *Seq->GetSkeleton()->GetPathName() : TEXT("None"));
		return Seq;
	}

	inline UClass* FindGroomComponentClass()
	{
		UClass* Cls = FindObject<UClass>(nullptr, TEXT("/Script/HairStrandsCore.GroomComponent"));
		if (!Cls) Cls = LoadObject<UClass>(nullptr, TEXT("/Script/HairStrandsCore.GroomComponent"));
		return Cls;
	}

	inline void EnsureSharedAssets(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		if (RT.Assets.bAttempted) return;
		RT.Assets.bAttempted = true;
		const double Start = FPlatformTime::Seconds();
		const FConfig& Cfg = RT.Config;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: LOAD_BEGIN reason=on_demand body=%s head=%s source=%s"),
			*Cfg.BodyMesh, *Cfg.HeadMesh, *Cfg.SourceMesh);

		USkeletalMesh* Source = LoadSkeletalMeshAsset(Cfg.SourceMesh, RT.GC);
		if (!IsUsableSourceMesh(Source) && !Cfg.SourceFallbackMesh.IsEmpty())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyGuardPass01: SOURCE_PRIMARY_UNUSABLE path=%s trying_fallback=%s"), *Cfg.SourceMesh, *Cfg.SourceFallbackMesh);
			Source = LoadSkeletalMeshAsset(Cfg.SourceFallbackMesh, RT.GC);
		}
		if (!IsUsableSourceMesh(Source))
		{
			UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyGuardPass01: LOAD_FAILED source mesh unusable primary=%s fallback=%s"), *Cfg.SourceMesh, *Cfg.SourceFallbackMesh);
			return;
		}
		RT.Assets.SourceMesh = Source;

		RT.Assets.BodyMesh = LoadSkeletalMeshAsset(Cfg.BodyMesh, RT.GC);
		RT.Assets.HeadMesh = LoadSkeletalMeshAsset(Cfg.HeadMesh, RT.GC);
		RT.Assets.AnimBlueprintClass = LoadClass<UAnimInstance>(nullptr, *Cfg.AnimBlueprint);
		if (RT.Assets.AnimBlueprintClass) RT.GC.Objects.AddUnique(RT.Assets.AnimBlueprintClass);

		UClass* GroomClass = FindGroomComponentClass();
		if (GroomClass)
		{
			for (const FGroomSpec& Spec : Cfg.Grooms)
			{
				FLoadedGroom G;
				G.AssetPath = Spec.AssetPath;
				G.BindingPath = Spec.BindingPath;
				G.GroomAsset = LoadGenericAsset(Spec.AssetPath, RT.GC);
				G.BindingAsset = LoadGenericAsset(Spec.BindingPath, RT.GC);
				if (G.GroomAsset && G.BindingAsset)
				{
					RT.Assets.Grooms.Add(G);
				}
				else
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyGuardPass01: GROOM_LOAD_FAILED name=%s asset=%s binding=%s"), *Spec.Name, *Spec.AssetPath, *Spec.BindingPath);
				}
			}
		}
		else
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyGuardPass01: GROOM_CLASS_MISSING /Script/HairStrandsCore.GroomComponent"));
		}

		// 默认只加载待机序列；walk/jog/attack 在验收切换时按需逐条加载。
		UAnimSequence* IdleSeq = GetAnimSequence(RT, TEXT("idle"));

		const USkeletalMesh* Body = RT.Assets.BodyMesh;
		const USkeletalMesh* Head = RT.Assets.HeadMesh;
		const bool bBodyOk = Body && Body->GetRefSkeleton().GetRawBoneNum() >= 50 && Body->GetRefSkeleton().FindBoneIndex(FName(TEXT("head"))) != INDEX_NONE;
		const bool bHeadOk = Head && Head->GetRefSkeleton().GetRawBoneNum() >= 50;
		RT.Assets.bLoaded = bBodyOk && bHeadOk && RT.Assets.AnimBlueprintClass != nullptr;
		const double ElapsedMs = (FPlatformTime::Seconds() - Start) * 1000.0;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: LOAD_SHARED elapsed_ms=%.1f loaded=%d source=%s source_bones=%d body=%s body_bones=%d body_lods=%d head=%s head_bones=%d head_lods=%d head_morphs=%d abp=%s grooms=%d/2 idle_len=%.2fs"),
			ElapsedMs, RT.Assets.bLoaded ? 1 : 0,
			*Source->GetPathName(), Source->GetRefSkeleton().GetRawBoneNum(),
			Body ? *Body->GetPathName() : TEXT("None"), Body ? Body->GetRefSkeleton().GetRawBoneNum() : 0, Body ? Body->GetLODNum() : 0,
			Head ? *Head->GetPathName() : TEXT("None"), Head ? Head->GetRefSkeleton().GetRawBoneNum() : 0, Head ? Head->GetLODNum() : 0,
			Head ? Head->GetMorphTargets().Num() : 0,
			RT.Assets.AnimBlueprintClass ? *RT.Assets.AnimBlueprintClass->GetPathName() : TEXT("None"),
			RT.Assets.Grooms.Num(), IdleSeq ? IdleSeq->GetPlayLength() : 0.0f);
		if (!RT.Assets.bLoaded)
		{
			UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyGuardPass01: LOAD_INCOMPLETE body_ok=%d head_ok=%d abp_ok=%d"), bBodyOk ? 1 : 0, bHeadOk ? 1 : 0, RT.Assets.AnimBlueprintClass ? 1 : 0);
		}
	}

	// ------------------------------------------------------------------ 组件配置/表达式
	inline int32 ApplyForcedLOD(USkeletalMeshComponent* Comp, int32 ForcedLODOneBased, const TCHAR* Label, const TCHAR* GuardId)
	{
		if (!Comp) return 0;
		const int32 NumLODs = FMath::Max(1, Comp->GetNumLODs());
		int32 Applied = 0;
		if (ForcedLODOneBased > 0)
		{
			Applied = FMath::Clamp(ForcedLODOneBased, 1, NumLODs);
			Comp->SetForcedLOD(Applied);
		}
		else
		{
			Comp->SetForcedLOD(0);
		}
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: LOD id=%s comp=%s lods=%d requested=%d applied=%d"),
			GuardId, Label, NumLODs, ForcedLODOneBased, Applied);
		return Applied;
	}

	inline FName FindMorphName(USkeletalMesh* Mesh, const FString& Suffix)
	{
		if (!Mesh) return NAME_None;
		const TArray<FString> Names = Mesh->K2_GetAllMorphTargetNames();
		for (const FString& N : Names)
		{
			if (N.Equals(Suffix, ESearchCase::IgnoreCase) || N.EndsWith(Suffix, ESearchCase::IgnoreCase) || N.Contains(Suffix))
			{
				return FName(*N);
			}
		}
		return NAME_None;
	}

	inline void ResolveGuardMorphs(FRuntime& RT, FGuardState& G)
	{
		G.bMorphResolved = false;
		USkeletalMesh* HeadMesh = RT.Assets.HeadMesh;
		USkeletalMeshComponent* Head = G.Head.Get();
		if (!HeadMesh || !Head) return;
		G.MorphBlinkL = FindMorphName(HeadMesh, TEXT("EyeBlinkLeft"));
		G.MorphBlinkR = FindMorphName(HeadMesh, TEXT("EyeBlinkRight"));
		G.MorphBrowL = FindMorphName(HeadMesh, TEXT("BrowDownLeft"));
		G.MorphBrowR = FindMorphName(HeadMesh, TEXT("BrowDownRight"));
		G.MorphSquintL = FindMorphName(HeadMesh, TEXT("EyeSquintLeft"));
		G.MorphSquintR = FindMorphName(HeadMesh, TEXT("EyeSquintRight"));
		G.MorphMouthL = FindMorphName(HeadMesh, TEXT("MouthPressLeft"));
		G.MorphMouthR = FindMorphName(HeadMesh, TEXT("MouthPressRight"));
		int32 Resolved = 0;
		for (FName N : { G.MorphBlinkL, G.MorphBlinkR, G.MorphBrowL, G.MorphBrowR, G.MorphSquintL, G.MorphSquintR, G.MorphMouthL, G.MorphMouthR })
		{
			if (N != NAME_None) ++Resolved;
		}
		G.bMorphResolved = Resolved > 0;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: EXPR_SETUP id=%s resolved=%d/8 blink=%s,%s brow=%s,%s squint=%s,%s mouth_press=%s,%s head_morphs=%d"),
			*G.Id, Resolved,
			*G.MorphBlinkL.ToString(), *G.MorphBlinkR.ToString(),
			*G.MorphBrowL.ToString(), *G.MorphBrowR.ToString(),
			*G.MorphSquintL.ToString(), *G.MorphSquintR.ToString(),
			*G.MorphMouthL.ToString(), *G.MorphMouthR.ToString(),
			HeadMesh->GetMorphTargets().Num());
	}

	inline bool EvaluateExpression(const FPerfConfig& Perf,const FString& ActionKey,float Time,float (&Out)[5])
	{
		auto Input=ThreeBodyScene::Request(TEXT("expression"));
		Input->SetStringField(TEXT("action"),ActionKey);
		Input->SetNumberField(TEXT("attack"),Perf.GainAttack);
		Input->SetNumberField(TEXT("jog"),Perf.GainJog);
		Input->SetNumberField(TEXT("walk"),Perf.GainWalk);
		Input->SetNumberField(TEXT("idle"),Perf.GainIdle);
		Input->SetNumberField(TEXT("brow"),Perf.SternBrow);
		Input->SetNumberField(TEXT("squint"),Perf.SternSquint);
		Input->SetNumberField(TEXT("mouth"),Perf.SternMouthPress);
		Input->SetNumberField(TEXT("period"),Perf.BlinkIntervalSec);
		Input->SetNumberField(TEXT("duration"),Perf.BlinkSeconds);
		Input->SetNumberField(TEXT("time"),Time);
		return ThreeBodyRuleQuery::Read(TEXT("sceneRuntime"),Input,Out);
	}

	inline void LogExprState(const FConfig& Cfg, const FGuardState& G, const FString& ActionKey)
	{
		if (!Cfg.Perf.bMorphExpression || !G.bMorphResolved) return;
		float Pose[5];
		if (!EvaluateExpression(Cfg.Perf,ActionKey,0.f,Pose)) return;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: EXPR_STATE id=%s action=%s gain=%.2f brow_down=%.3f eye_squint=%.3f mouth_press=%.3f blink_interval=%.2fs blink_seconds=%.2fs"),
			*G.Id, *ActionKey, Pose[0],Pose[1],Pose[2],Pose[3],
			Cfg.Perf.BlinkIntervalSec, Cfg.Perf.BlinkSeconds);
	}

	inline void UpdateGuardExpression(const FConfig& Cfg, FGuardState& G, float Time, float DeltaTime, const FString& ActionKey)
	{
		if (!Cfg.Perf.bMorphExpression) return;
		USkeletalMeshComponent* Head = G.Head.Get();
		if (!Head || !G.bMorphResolved) return;
		float Pose[5];
		if (!EvaluateExpression(Cfg.Perf,ActionKey,Time+G.ExprSeed,Pose)) return;
		const float Brow=Pose[1],Squint=Pose[2],Mouth=Pose[3],Blink=Pose[4];
		if (G.MorphBlinkL != NAME_None) Head->SetMorphTarget(G.MorphBlinkL, Blink, false);
		if (G.MorphBlinkR != NAME_None) Head->SetMorphTarget(G.MorphBlinkR, Blink, false);
		if (G.MorphBrowL != NAME_None) Head->SetMorphTarget(G.MorphBrowL, Brow, false);
		if (G.MorphBrowR != NAME_None) Head->SetMorphTarget(G.MorphBrowR, Brow, false);
		if (G.MorphSquintL != NAME_None) Head->SetMorphTarget(G.MorphSquintL, Squint, false);
		if (G.MorphSquintR != NAME_None) Head->SetMorphTarget(G.MorphSquintR, Squint, false);
		if (G.MorphMouthL != NAME_None) Head->SetMorphTarget(G.MorphMouthL, Mouth, false);
		if (G.MorphMouthR != NAME_None) Head->SetMorphTarget(G.MorphMouthR, Mouth, false);
		if (!G.bLoggedExprBlink && Blink > 0.55f)
		{
			G.bLoggedExprBlink = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: EXPR_BLINK id=%s time=%.2f blink=%.2f brow=%.3f squint=%.3f mouth_press=%.3f action=%s"),
				*G.Id, Time, Blink, Brow, Squint, Mouth, *ActionKey);
		}
	}

	// ------------------------------------------------------------------ 动画切换
	inline bool ApplyGuardAction(FRuntime& RT, FGuardState& G, const FString& DesiredKey, bool bPreview, bool bLog)
	{
		USkeletalMeshComponent* Source = G.Source.Get();
		if (!Source || !G.bVisualBuilt) return false;
		FString Key = DesiredKey;
		const FAnimSpec* Spec = RT.Config.Anims.Find(Key);
		if (!Spec)
		{
			Key = G.IdleAnimKey;
			Spec = RT.Config.Anims.Find(Key);
		}
		if (!Spec) Spec = RT.Config.Anims.Find(TEXT("idle"));
		if (!Spec) return false;
		UAnimSequence* Seq = GetAnimSequence(RT, Spec->Key);
		if (!Seq && Spec->Key != TEXT("idle"))
		{
			Spec = RT.Config.Anims.Find(TEXT("idle"));
			if (Spec) Seq = GetAnimSequence(RT, Spec->Key);
		}
		if (!Seq) return false;

		Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Source->PlayAnimation(Seq, Spec->bLoop);
		Source->SetPlayRate(Spec->Rate);
		float StartPos = 0.0f;
		if (Spec->Key == TEXT("idle"))
		{
			StartPos = FMath::Clamp(G.IdlePhase, 0.0f, 0.999f) * Seq->GetPlayLength();
			if (StartPos > 0.001f) Source->SetPosition(StartPos, false);
		}
		const bool bChanged = G.CurrentAction != Spec->Key;
		G.CurrentAction = Spec->Key;
		G.CurrentAnimPath = Seq->GetPathName();
		if (bLog && bChanged)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: ANIM id=%s action=%s label=%s anim=%s length=%.2fs rate=%.2f loop=%d preview=%d start=%.2fs source_pos=%.2f playing=%d"),
				*G.Id, *Spec->Key, *Spec->Label, *Seq->GetPathName(), Seq->GetPlayLength(), Spec->Rate,
				Spec->bLoop ? 1 : 0, bPreview ? 1 : 0, StartPos, Source->GetPosition(), Source->IsPlaying() ? 1 : 0);
		}
		if (!G.bLoggedExprState)
		{
			G.bLoggedExprState = true;
			LogExprState(RT.Config, G, Spec->Key);
		}
		return bChanged;
	}

	// ------------------------------------------------------------------ 可见性/激活
	inline void SetGuardActive(FGuardState& G, bool bActive)
	{
		if (!G.bVisualBuilt) return;
		if (G.bVisibilityInitialized && G.bActive == bActive) return;
		G.bVisibilityInitialized = true;
		G.bActive = bActive;
		USceneComponent* Root = G.Root.Get();
		USkeletalMeshComponent* Source = G.Source.Get();
		USkeletalMeshComponent* Body = G.Body.Get();
		USkeletalMeshComponent* Head = G.Head.Get();
		if (!bActive)
		{
			if (Root) Root->SetVisibility(false, true);
			for (const TWeakObjectPtr<USceneComponent>& Groom : G.Grooms)
			{
				if (USceneComponent* C = Groom.Get()) C->SetComponentTickEnabled(false);
			}
			if (Head) Head->SetComponentTickEnabled(false);
			if (Body) Body->SetComponentTickEnabled(false);
			if (Source) Source->SetComponentTickEnabled(false);
			UE_LOG(LogThreeBody, Verbose, TEXT("ThreeBodyGuardPass01: ACTIVE id=%s active=0"), *G.Id);
			return;
		}
		if (Root) Root->SetVisibility(true, true);
		if (Source)
		{
			// 源网格始终不可见，仅作为重定向源 tick。
			Source->SetVisibility(false, false);
			Source->SetHiddenInGame(true, false);
			Source->SetComponentTickEnabled(true);
		}
		if (Body)
		{
			Body->SetVisibility(true, true);
			Body->SetComponentTickEnabled(true);
		}
		if (Head)
		{
			Head->SetVisibility(true, true);
			Head->SetComponentTickEnabled(true);
		}
		for (const TWeakObjectPtr<USceneComponent>& Groom : G.Grooms)
		{
			if (USceneComponent* C = Groom.Get())
			{
				C->SetVisibility(true, true);
				C->SetComponentTickEnabled(true);
			}
		}
		if (!G.bLoggedActive)
		{
			G.bLoggedActive = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: ACTIVE id=%s active=1 source_visible=%d body_visible=%d head_visible=%d grooms=%d anim=%s"),
				*G.Id, (Source && Source->IsVisible()) ? 1 : 0, (Body && Body->IsVisible()) ? 1 : 0, (Head && Head->IsVisible()) ? 1 : 0,
				G.Grooms.Num(), *G.CurrentAction);
		}
	}

	// ------------------------------------------------------------------ 守卫装配
	inline void BuildGuardVisual(AThreeBodyWorldDirector* Director, FRuntime& RT, FGuardState& G)
	{
		if (!Director || G.bVisualBuilt || !RT.Assets.bLoaded) return;
		const FConfig& Cfg = RT.Config;
		UWorld* World = Director->GetWorld();
		if (!World) return;
		const double Start = FPlatformTime::Seconds();

		// 1) 隐藏重定向源（示例序列播放于其上，不渲染、不投影）。
		USkeletalMeshComponent* Source = NewObject<USkeletalMeshComponent>(Director, FName(*FString::Printf(TEXT("%s_Source"), *G.Id)));
		Source->SetMobility(EComponentMobility::Movable);
		Source->SetupAttachment(G.Root.Get());
		Source->SetSkeletalMeshAsset(RT.Assets.SourceMesh);
		Source->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator(0.0f, G.MeshYawOffsetDeg, 0.0f));
		Source->bAllowClothActors = false;
		Source->bDisableClothSimulation = true;
		Source->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Source->SetGenerateOverlapEvents(false);
		Source->SetSimulatePhysics(false);
		Source->SetEnableGravity(false);
		Source->SetCanEverAffectNavigation(false);
		Source->SetReceivesDecals(false);
		Source->SetCastShadow(false);
		Source->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
		Source->RegisterComponent();
		Source->SetVisibility(false, false);
		Source->SetHiddenInGame(true, false);
		Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);

		// 2) 守卫本体：SK_Guard + ABP_Guard，父级为隐藏源组件（ParentSkeletalMeshComponent 模式）。
		USkeletalMeshComponent* Body = NewObject<USkeletalMeshComponent>(Director, FName(*FString::Printf(TEXT("%s_Body"), *G.Id)));
		Body->SetMobility(EComponentMobility::Movable);
		Body->SetupAttachment(Source);
		Body->SetSkeletalMeshAsset(RT.Assets.BodyMesh);
		if (G.Id==TEXT("CourtKing"))
		{
			if(auto* Robe=LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("M_CourtClo")))) Body->SetMaterial(3,Robe);
			if(auto* Skirt=LoadObject<UMaterialInterface>(nullptr,*ThreeBodyScene::AssetPath(TEXT("MI_CourtSkirt")))) Body->SetMaterial(0,Skirt);
		}
		Body->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
		Body->bAllowClothActors = !Cfg.Perf.bDisableCloth;
		Body->bDisableClothSimulation = Cfg.Perf.bDisableCloth;
		Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Body->SetGenerateOverlapEvents(false);
		Body->SetSimulatePhysics(false);
		Body->SetEnableGravity(false);
		Body->SetCanEverAffectNavigation(false);
		Body->SetReceivesDecals(false);
		Body->SetCastShadow(Cfg.Perf.bBodyCastShadow);
		Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		Body->RegisterComponent();
		Body->SetAnimInstanceClass(RT.Assets.AnimBlueprintClass);
		Body->AddTickPrerequisiteComponent(Source);
		ApplyForcedLOD(Body, Cfg.Perf.BodyForcedLod, TEXT("Body"), *G.Id);

		// 3) 头部：SK_Guard_Head 跟 Body 的 LeaderPose，保持头身贴合；独立 tick 以便 Morph 表情刷新。
		USkeletalMeshComponent* Head = NewObject<USkeletalMeshComponent>(Director, FName(*FString::Printf(TEXT("%s_Head"), *G.Id)));
		Head->SetMobility(EComponentMobility::Movable);
		Head->SetupAttachment(Body);
		Head->SetSkeletalMeshAsset(RT.Assets.HeadMesh);
		Head->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
		Head->bAllowClothActors = false;
		Head->bDisableClothSimulation = true;
		Head->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Head->SetGenerateOverlapEvents(false);
		Head->SetSimulatePhysics(false);
		Head->SetEnableGravity(false);
		Head->SetCanEverAffectNavigation(false);
		Head->SetReceivesDecals(false);
		Head->SetCastShadow(Cfg.Perf.bHeadCastShadow);
		Head->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		Head->RegisterComponent();
		Head->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Head->SetAnimation(nullptr);
		Head->SetLeaderPoseComponent(Body, true, true);
		ApplyForcedLOD(Head, Cfg.Perf.HeadForcedLod, TEXT("Head"), *G.Id);

		G.Source = Source;
		G.Body = Body;
		G.Head = Head;
		G.Grooms.Reset();

		// 4) 双 Groom 绑定到 Head；通过反射避免改动 Build.cs 模块依赖。
		UClass* GroomClass = FindGroomComponentClass();
		if (GroomClass)
		{
			FObjectPropertyBase* GroomAssetProp = FindFProperty<FObjectPropertyBase>(GroomClass, FName(TEXT("GroomAsset")));
			FObjectPropertyBase* BindingProp = FindFProperty<FObjectPropertyBase>(GroomClass, FName(TEXT("BindingAsset")));
			for (int32 I = 0; I < RT.Assets.Grooms.Num(); ++I)
			{
				const FLoadedGroom& SrcGroom = RT.Assets.Grooms[I];
				USceneComponent* Groom = NewObject<USceneComponent>(Director, GroomClass, FName(*FString::Printf(TEXT("%s_Groom%d"), *G.Id, I)));
				if (!Groom) continue;
				Groom->SetMobility(EComponentMobility::Movable);
				Groom->SetupAttachment(Head);
				if (GroomAssetProp) GroomAssetProp->SetObjectPropertyValue_InContainer(Groom, SrcGroom.GroomAsset);
				if (BindingProp) BindingProp->SetObjectPropertyValue_InContainer(Groom, SrcGroom.BindingAsset);
				// 在注册前通过反射设置组件级 override：真正关闭 Groom 头发模拟（避免默认资产模拟/警告）。
				if (FStructProperty* SimProp = FindFProperty<FStructProperty>(GroomClass, FName(TEXT("SimulationSettings"))))
				{
					void* SimPtr = SimProp->ContainerPtrToValuePtr<void>(Groom);
					if (FBoolProperty* OverrideProp = FindFProperty<FBoolProperty>(SimProp->Struct, FName(TEXT("bOverrideSettings"))))
					{
						OverrideProp->SetPropertyValue_InContainer(SimPtr, true);
					}
					if (FStructProperty* SolverProp = FindFProperty<FStructProperty>(SimProp->Struct, FName(TEXT("SolverSettings"))))
					{
						void* SolverPtr = SolverProp->ContainerPtrToValuePtr<void>(SimPtr);
						if (FBoolProperty* EnableProp = FindFProperty<FBoolProperty>(SolverProp->Struct, FName(TEXT("bEnableSimulation"))))
						{
							EnableProp->SetPropertyValue_InContainer(SolverPtr, Cfg.Perf.bGroomSimulation);
						}
					}
				}
				if (UPrimitiveComponent* Prim = Cast<UPrimitiveComponent>(Groom))
				{
					Prim->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					Prim->SetGenerateOverlapEvents(false);
					Prim->SetSimulatePhysics(false);
					Prim->SetEnableGravity(false);
					Prim->SetCanEverAffectNavigation(false);
					Prim->SetReceivesDecals(false);
					Prim->SetCastShadow(Cfg.Perf.bGroomCastShadow);
				}
				Groom->RegisterComponent();
				G.Grooms.Add(Groom);
			}
		}

		G.bVisualBuilt = true;
		ResolveGuardMorphs(RT, G);
		SetGuardActive(G, false);
		// 初始动画（待机），相位错开；失败仅告警。
		ApplyGuardAction(RT, G, G.IdleAnimKey, false, true);
		// 强制初始化隐藏状态（上面 bVisualBuilt 之后才能设置）。
		if (USceneComponent* Root = G.Root.Get()) Root->SetVisibility(false, true);
		if (Source) Source->SetVisibility(false, false);
		if (Source) Source->SetComponentTickEnabled(false);
		if (Body) Body->SetComponentTickEnabled(false);
		if (Head) Head->SetComponentTickEnabled(false);
		for (const TWeakObjectPtr<USceneComponent>& Groom : G.Grooms)
		{
			if (USceneComponent* C = Groom.Get()) C->SetComponentTickEnabled(false);
		}
		const double ElapsedMs = (FPlatformTime::Seconds() - Start) * 1000.0;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: GUARD_BUILT id=%s role=%s built_ms=%.1f root=%s source=%s source_visible=%d always_tick=%d body=%s body_anim=%s anim_inst=%s body_lods=%d forced=%d cloth_disabled=%d head=%s head_leader=%s head_morphs=%d grooms=%d groom_sim=%d groom_shadow=%d"),
			*G.Id, *G.Role, ElapsedMs,
			G.Root.IsValid() ? *G.Root->GetName() : TEXT("None"),
			*Source->GetName(), Source->IsVisible() ? 1 : 0,
			Source->VisibilityBasedAnimTickOption == EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones ? 1 : 0,
			*Body->GetName(), *RT.Assets.AnimBlueprintClass->GetPathName(),
			Body->GetAnimInstance() ? *Body->GetAnimInstance()->GetClass()->GetPathName() : TEXT("None"),
			Body->GetNumLODs(), Body->GetForcedLOD(), (Body->bDisableClothSimulation && !Body->bAllowClothActors) ? 1 : 0,
			*Head->GetName(), Head->LeaderPoseComponent.IsValid() ? *Head->LeaderPoseComponent->GetName() : TEXT("None"),
			RT.Assets.HeadMesh ? RT.Assets.HeadMesh->GetMorphTargets().Num() : 0,
			G.Grooms.Num(), Cfg.Perf.bGroomSimulation ? 1 : 0, Cfg.Perf.bGroomCastShadow ? 1 : 0);
	}

	// ------------------------------------------------------------------ 验收相机/动作循环
	inline ACameraActor* EnsurePreviewCamera(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		UWorld* World = Director ? Director->GetWorld() : nullptr;
		if (!World) return nullptr;
		if (ACameraActor* Existing = RT.PreviewCamera.Get())
		{
			if (Existing->GetWorld() == World) return Existing;
		}
		const FVector Loc = RT.Config.PreviewCamLoc;
		const FVector Target = RT.Config.PreviewTarget;
		FRotator Rot = (Target - Loc).Rotation();
		Rot.Roll = 0.0f;
		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		Params.Owner = Director;
		ACameraActor* Cam = World->SpawnActor<ACameraActor>(ACameraActor::StaticClass(), Loc, Rot, Params);
		if (!Cam) return nullptr;
#if WITH_EDITOR
		Cam->SetActorLabel(TEXT("ThreeBodyGuardPass01PreviewCamera"));
#endif
		Cam->Tags.Add(FName(TEXT("ThreeBodyGuardPass01Preview")));
		Cam->SetCanBeDamaged(false);
		Cam->SetActorTickEnabled(false);
		if (UCameraComponent* CamComp = Cam->GetCameraComponent())
		{
			CamComp->SetFieldOfView(RT.Config.PreviewFov);
			CamComp->SetConstraintAspectRatio(false);
			CamComp->SetPostProcessBlendWeight(0.0f);
		}
		RT.PreviewCamera = Cam;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: PREVIEW_CAMERA actor=%s loc=(%.1f,%.1f,%.1f) target=(%.1f,%.1f,%.1f) fov=%.1f"),
			*Cam->GetName(), Loc.X, Loc.Y, Loc.Z, Target.X, Target.Y, Target.Z, RT.Config.PreviewFov);
		return Cam;
	}

	// 配置驱动的多灯组：环境灯（洞门常驻局部氛围/岩壁洗墙）+ 预览专用主光/辅光/轮廓光。
	// 全部为无阴影可移动点光，仅在有需求时按需创建；不保存任何资产。
	inline void EnsureGuardLights(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		if (!Director || RT.bLightsCreated) return;
		RT.bLightsCreated = true;
		const FConfig& Cfg = RT.Config;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: PREVIEW_LIGHTS count=%d env_active_radius_cm=%.0f env_center=(%.1f,%.1f,%.1f) shadows=0"),
			Cfg.Lights.Num(), Cfg.EnvActiveRadiusCm, Cfg.EnvCenterCm.X, Cfg.EnvCenterCm.Y, Cfg.EnvCenterCm.Z);
		for (const FLightSpec& Spec : Cfg.Lights)
		{
			UPointLightComponent* L = NewObject<UPointLightComponent>(Director, FName(*FString::Printf(TEXT("GuardLight_%s"), *Spec.Name)));
			if (!L) continue;
			L->SetMobility(EComponentMobility::Movable);
			L->SetupAttachment(Director->GetRootComponent());
			L->RegisterComponent();
			L->SetWorldLocation(Spec.LocCm);
			L->SetAttenuationRadius(Spec.RadiusCm);
			L->SetLightColor(Spec.Color, false);
			L->SetIntensity(0.0f);
			L->SetCastShadows(false);
			L->SetSourceRadius(Spec.SourceRadiusCm);
			L->SetSoftSourceRadius(Spec.SourceRadiusCm * 1.6f);
			L->SetSpecularScale(Spec.SpecularScale);
			L->SetVolumetricScatteringIntensity(0.0f);
			L->SetIndirectLightingIntensity(0.0f);
			FActiveLight A;
			A.Comp = L;
			A.Name = Spec.Name;
			A.bPreviewOnly = Spec.Mode != TEXT("environment");
			A.Color = Spec.Color;
			A.BaseIntensity = Spec.Intensity;
			A.RadiusCm = Spec.RadiusCm;
			A.CurrentIntensity = 0.0f;
			A.Pulse = Spec.Pulse;
			A.Phase = Spec.Phase;
			RT.Lights.Add(MoveTemp(A));
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: PREVIEW_FILL comp=%s name=%s mode=%s loc=(%.1f,%.1f,%.1f) intensity=%.0f radius_cm=%.0f color=(%.2f,%.2f,%.2f) source_radius_cm=%.0f spec=%.2f pulse=%.2f shadows=0"),
				*L->GetName(), *Spec.Name, Spec.Mode == TEXT("environment") ? TEXT("environment") : TEXT("preview"),
				Spec.LocCm.X, Spec.LocCm.Y, Spec.LocCm.Z, Spec.Intensity, Spec.RadiusCm,
				Spec.Color.R, Spec.Color.G, Spec.Color.B, Spec.SourceRadiusCm, Spec.SpecularScale, Spec.Pulse);
		}
	}

	inline void UpdateGuardLights(FRuntime& RT, float Time, float DeltaTime, bool bPreview, bool bEnvNear)
	{
		if (!RT.bLightsCreated) return;
		const bool bAnyActive = bPreview || bEnvNear;
		int32 ActivePreview = 0;
		int32 ActiveEnv = 0;
		for (FActiveLight& A : RT.Lights)
		{
			UPointLightComponent* L = A.Comp.Get();
			if (!L) continue;
			const bool bActive = A.bPreviewOnly ? bPreview : bAnyActive;
			const float Wave = 1.0f + A.Pulse * (0.72f * FMath::Sin(Time * 2.35f + A.Phase) + 0.28f * FMath::Sin(Time * 5.1f + A.Phase * 1.7f));
			const float Target = bActive ? A.BaseIntensity * Wave : 0.0f;
			A.CurrentIntensity = FMath::FInterpTo(A.CurrentIntensity, Target, FMath::Max(0.0f, DeltaTime), bActive ? 6.0f : 4.5f);
			if (!bActive && A.CurrentIntensity < 0.5f) A.CurrentIntensity = 0.0f;
			L->SetIntensity(A.CurrentIntensity);
			if (A.CurrentIntensity > 1.0f)
			{
				if (A.bPreviewOnly) ++ActivePreview; else ++ActiveEnv;
			}
		}
		if (bPreview && !RT.bLoggedPreviewLightsOn)
		{
			RT.bLoggedPreviewLightsOn = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: PREVIEW_LIGHT_RIG active=1 preview_lights=%d env_lights=%d total=%d shadows=0"),
				ActivePreview, ActiveEnv, RT.Lights.Num());
		}
		else if (!bPreview && RT.bLoggedPreviewLightsOn)
		{
			RT.bLoggedPreviewLightsOn = false;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: PREVIEW_LIGHT_RIG active=0 env_lights=%d env_near=%d total=%d"),
				ActiveEnv, bEnvNear ? 1 : 0, RT.Lights.Num());
		}
	}

	inline void ApplyPreviewAction(FRuntime& RT, int32 NewIndex, bool bLog)
	{
		if (!RT.Config.PreviewActions.IsValidIndex(NewIndex)) return;
		RT.PreviewActionIndex = NewIndex;
		const FString Key = RT.Config.PreviewActions[NewIndex];
		int32 Applied = 0;
		for (FGuardState& G : RT.Guards)
		{
			if (!G.bVisualBuilt) continue;
			SetGuardActive(G, true);
			if (ApplyGuardAction(RT, G, Key, true, bLog)) ++Applied;
		}
		if (bLog)
		{
			const FAnimSpec* Spec = RT.Config.Anims.Find(Key);
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: PREVIEW_ACTION index=%d/%d key=%s label=%s applied=%d"),
				NewIndex + 1, RT.Config.PreviewActions.Num(), *Key, Spec ? *Spec->Label : TEXT("?"), Applied);
		}
	}

	inline void BuildAllGuardVisuals(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		EnsureSharedAssets(Director, RT);
		if (!RT.Assets.bLoaded) return;
		for (FGuardState& G : RT.Guards)
		{
			if (!G.bVisualBuilt) BuildGuardVisual(Director, RT, G);
		}
	}

	inline FString GuardText(const TCHAR* Key)
	{
		auto Request = ThreeBodyScene::Request(TEXT("key"));
		Request->SetStringField(TEXT("key"), Key);
		FString Reply;
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("text"), Request, Reply) ? Reply : FString();
	}

	inline void ResetPreviewState(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		auto Request = ThreeBodyScene::Request(TEXT("previewReset"));
		Request->SetNumberField(TEXT("scene"), Director->GetUniqueID());
		FString Reply;
		FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"), Request, Reply);
	}

	inline void ToggleGuardPreview(AThreeBodyWorldDirector* Director, FRuntime& RT)
	{
		UWorld* World = Director ? Director->GetWorld() : nullptr;
		if (!World) return;
		APlayerController* PC = World->GetFirstPlayerController();
		if (!PC) return;
		AThreeBodyGameMode* GM = Cast<AThreeBodyGameMode>(World->GetAuthGameMode());
		if (!RT.bPreviewActive)
		{
			BuildAllGuardVisuals(Director, RT);
			if (!RT.Assets.bLoaded)
			{
				if (GM) GM->SetToast(GuardText(TEXT("guardLoadFailed")), 3.0f);
				return;
			}
			ACameraActor* Cam = EnsurePreviewCamera(Director, RT);
			if (!Cam) return;
			EnsureGuardLights(Director, RT);
			auto Toggle = ThreeBodyScene::Request(TEXT("previewToggle"));
			Toggle->SetNumberField(TEXT("scene"), Director->GetUniqueID());
			Toggle->SetStringField(TEXT("hint"), RT.Config.PreviewHint);
			FString Reply, Active, Toast;
			if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"), Toggle, Reply)
				|| !Reply.Split(TEXT("|"), &Active, &Toast) || Active != TEXT("1")) return;
			RT.SavedViewTarget = PC->GetViewTarget();
			RT.bPreviewActive = true;
			for (FGuardState& G : RT.Guards) SetGuardActive(G, true);
			RT.PreviewActionIndex = 0;
			ApplyPreviewAction(RT, 0, true);
			PC->SetViewTargetWithBlend(Cam, RT.Config.PreviewBlend, VTBlend_Cubic, 2.0f, false);
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: PREVIEW enter=1 camera=%s guards=%d actions=%d hint=%s"),
				*Cam->GetName(), RT.Guards.Num(), RT.Config.PreviewActions.Num(), *RT.Config.PreviewHint);
			if (GM) GM->SetToast(Toast, 4.0f);
		}
		else
		{
			auto Toggle = ThreeBodyScene::Request(TEXT("previewToggle"));
			Toggle->SetNumberField(TEXT("scene"), Director->GetUniqueID());
			FString Reply, Active, Toast;
			if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"), Toggle, Reply)
				|| !Reply.Split(TEXT("|"), &Active, &Toast) || Active == TEXT("1")) return;
			RT.bPreviewActive = false;
			AActor* Restore = RT.SavedViewTarget.IsValid() ? RT.SavedViewTarget.Get() : Cast<AActor>(PC->GetPawn());
			if (Restore) PC->SetViewTargetWithBlend(Restore, RT.Config.PreviewBlend, VTBlend_Cubic, 2.0f, false);
			RT.SavedViewTarget.Reset();
			for (FGuardState& G : RT.Guards)
			{
				if (G.bVisualBuilt) ApplyGuardAction(RT, G, G.IdleAnimKey, false, true);
			}
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: PREVIEW enter=0 restored=%s"), Restore ? *Restore->GetName() : TEXT("None"));
			if (GM) GM->SetToast(Toast, 2.6f);
		}
	}

	// ------------------------------------------------------------------ 生命周期：Reset / Build / Tick
	inline void ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector> Key, bool bDestroyVisuals)
	{
		TSharedPtr<FRuntime> RT;
		if (!RuntimeMap().RemoveAndCopyValue(Key, RT) || !RT.IsValid()) return;
		AThreeBodyWorldDirector* Director = Key.Get();
		ResetPreviewState(Director);
		if (bDestroyVisuals && Director)
		{
			UWorld* World = Director->GetWorld();
			APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
			if (RT->bPreviewActive && PC)
			{
				AActor* Restore = RT->SavedViewTarget.IsValid() ? RT->SavedViewTarget.Get() : Cast<AActor>(PC->GetPawn());
				if (Restore) PC->SetViewTarget(Restore);
			}
			for (FGuardState& G : RT->Guards)
			{
				for (const TWeakObjectPtr<USceneComponent>& GroomPtr : G.Grooms)
				{
					if (USceneComponent* C = GroomPtr.Get()) C->DestroyComponent();
				}
				G.Grooms.Reset();
				if (USkeletalMeshComponent* Head = G.Head.Get()) Head->DestroyComponent();
				if (USkeletalMeshComponent* Body = G.Body.Get()) Body->DestroyComponent();
				if (USkeletalMeshComponent* Source = G.Source.Get()) Source->DestroyComponent();
				if (USceneComponent* Root = G.Root.Get()) Root->DestroyComponent();
			}
			if (ACameraActor* Cam = RT->PreviewCamera.Get())
			{
				if (IsValid(Cam)) Cam->Destroy();
			}
			for (FActiveLight& A : RT->Lights)
			{
				if (UPointLightComponent* L = A.Comp.Get())
				{
					if (IsValid(L)) L->DestroyComponent();
				}
			}
			RT->Lights.Reset();
		}
		RT->PreviewCamera.Reset();
		RT->Lights.Reset();
		RT->bLightsCreated = false;
		RT->bLoggedPreviewLightsOn = false;
		RT->SavedViewTarget.Reset();
		RT->GC.ResetObjects();
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: RELEASE destroy=%d world_cleanup=%d"), bDestroyVisuals ? 1 : 0, bDestroyVisuals ? 0 : 1);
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
		ResetPreviewState(Director);
		TSharedPtr<FRuntime> RT = MakeShared<FRuntime>();
		if (!LoadConfig(Director,RT->Config))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyGuardPass01: BUILD skipped config_invalid path=%s"), *RT->Config.SourcePath);
			return;
		}
		RT->Director = Director;
		RT->World = Director->GetWorld();
		RuntimeMap().Add(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), RT);

		USceneComponent* DirectorRoot = Director->GetRootComponent();
		for (int32 I = 0; I < RT->Config.Guards.Num(); ++I)
		{
			const FGuardSpec& Spec = RT->Config.Guards[I];
			FGuardState G;
			G.Id = Spec.Id;
			G.Role = Spec.Role;
			G.FeetCm = Spec.FeetCm;
			G.YawDeg = Spec.YawDeg;
			G.MeshYawOffsetDeg = Spec.MeshYawOffsetDeg;
			G.Scale = Spec.Scale;
			G.IdlePhase = Spec.IdlePhase;
			G.IdleAnimKey = Spec.IdleAnim;
			G.ExprSeed = 0.73f + I * 1.91f;
			USceneComponent* Root = NewObject<USceneComponent>(Director, FName(*FString::Printf(TEXT("%s_Root"), *G.Id)));
			Root->SetMobility(EComponentMobility::Movable);
			Root->SetupAttachment(DirectorRoot);
			Root->RegisterComponent();
			Root->SetWorldLocationAndRotation(G.FeetCm, FRotator(0.0f, G.YawDeg, 0.0f));
			Root->SetWorldScale3D(FVector(G.Scale));
			G.Root = Root;
			RT->Guards.Add(MoveTemp(G));
		}
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: BUILD config=%s guards=%d grooms=%d preview_actions=%d preload_radius_cm=%.0f active_radius_cm=%.0f body_forced_lod=%d head_forced_lod=%d cloth_disabled=%d groom_sim=%d morph_expr=%d lazy_load=1"),
			*RT->Config.SourcePath, RT->Guards.Num(), RT->Config.Grooms.Num(), RT->Config.PreviewActions.Num(),
			RT->Config.Perf.PreloadRadiusCm, RT->Config.Perf.ActiveRadiusCm, RT->Config.Perf.BodyForcedLod, RT->Config.Perf.HeadForcedLod,
			RT->Config.Perf.bDisableCloth ? 1 : 0, RT->Config.Perf.bGroomSimulation ? 1 : 0, RT->Config.Perf.bMorphExpression ? 1 : 0);
		for (const FGuardState& G : RT->Guards)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: GUARD_PLACED id=%s role=%s loc=(%.1f,%.1f,%.1f) yaw=%.2f mesh_yaw_offset=%.2f scale=%.2f lazy=1"),
				*G.Id, *G.Role, G.FeetCm.X, G.FeetCm.Y, G.FeetCm.Z, G.YawDeg, G.MeshYawOffsetDeg, G.Scale);
		}
	}

	inline void Tick(AThreeBodyWorldDirector* Director, float Time, float DeltaTime, const FVector& FocusCm)
	{
		TSharedPtr<FRuntime> RT = FindRuntime(Director);
		if (!RT.IsValid()) return;
		UWorld* World = Director ? Director->GetWorld() : nullptr;
		if (!World) return;
		APlayerController* PC = World->GetFirstPlayerController();
		AThreeBodyPlayerController* TPC = Cast<AThreeBodyPlayerController>(PC);
		const bool bMapOpen = TPC && TPC->IsMapOpen();
		if (PC && !bMapOpen)
		{
			if (PC->WasInputKeyJustPressed(EKeys::G))
			{
				ToggleGuardPreview(Director, *RT);
			}
			if (RT->bPreviewActive && PC->WasInputKeyJustPressed(EKeys::F))
			{
				auto ActionRequest=ThreeBodyScene::Request(TEXT("previewNext"));
				ActionRequest->SetNumberField(TEXT("scene"),Director->GetUniqueID());
				ActionRequest->SetNumberField(TEXT("count"),RT->Config.PreviewActions.Num());
				TArray<TSharedPtr<FJsonValue>> Labels;
				for (const FString& ActionKey:RT->Config.PreviewActions)
				{
					const FAnimSpec* Spec=RT->Config.Anims.Find(ActionKey);
					Labels.Add(MakeShared<FJsonValueString>(Spec?Spec->Label:ActionKey));
				}
				ActionRequest->SetArrayField(TEXT("labels"),Labels);
				FString Reply,IndexText,Toast;
				if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"),ActionRequest,Reply)
					|| !Reply.Split(TEXT("|"),&IndexText,&Toast)) return;
				int32 Next=INDEX_NONE;
				if (!LexTryParseString(Next,*IndexText) || !RT->Config.PreviewActions.IsValidIndex(Next)) return;
				ApplyPreviewAction(*RT, Next, true);
				AThreeBodyGameMode* GM = Cast<AThreeBodyGameMode>(World->GetAuthGameMode());
				if (GM && !Toast.IsEmpty()) GM->SetToast(Toast, 3.0f);
				if (RT->Config.Anims.Contains(RT->Config.PreviewActions[Next]) && RT->Guards.Num() > 0)
				{
					LogExprState(RT->Config, RT->Guards[0], RT->Config.PreviewActions[Next]);
				}
			}
		}

		FVector CamCm = FocusCm;
		if (PC && PC->PlayerCameraManager) CamCm = PC->PlayerCameraManager->GetCameraLocation();

		// 洞门局部环境灯：仅在主角/相机接近朝歌洞门或 G 预览时激活；A–B 远处不创建、不点亮。
		const float EnvDist = FMath::Min(FVector::Dist(FocusCm, RT->Config.EnvCenterCm), FVector::Dist(CamCm, RT->Config.EnvCenterCm));
		auto Request=ThreeBodyScene::Request(TEXT("guards"));
		Request->SetBoolField(TEXT("preview"),RT->bPreviewActive);
		Request->SetNumberField(TEXT("envDistance"),EnvDist);
		Request->SetNumberField(TEXT("envRadius"),RT->Config.EnvActiveRadiusCm);
		Request->SetNumberField(TEXT("preload"),RT->Config.Perf.PreloadRadiusCm);
		Request->SetNumberField(TEXT("active"),RT->Config.Perf.ActiveRadiusCm);
		TArray<TSharedPtr<FJsonValue>> Actors;
		TArray<float> Distances;
		for (const FGuardState& G:RT->Guards)
		{
			const FVector Center=G.FeetCm+FVector(0.,0.,90.);
			const float Distance=FMath::Min(FVector::Dist(Center,FocusCm),FVector::Dist(Center,CamCm));
			Distances.Add(Distance);
			TArray<TSharedPtr<FJsonValue>> Entry;
			Entry.Add(MakeShared<FJsonValueString>(G.Id));
			Entry.Add(MakeShared<FJsonValueNumber>(Distance));
			Actors.Add(MakeShared<FJsonValueArray>(Entry));
		}
		Request->SetArrayField(TEXT("guards"),Actors);
		FString Reply;
		TArray<FString> Fields;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("sceneRuntime"),Request,Reply)
			|| Reply.ParseIntoArray(Fields,TEXT("|"),false)!=RT->Guards.Num()+1) return;
		TArray<int32> Flags;
		for (const FString& Field:Fields)
		{
			int32 Value;
			if (!LexTryParseString(Value,*Field) || Value<0 || Value>7) return;
			Flags.Add(Value);
		}
		if ((Flags[0]&2) && !RT->bLightsCreated) EnsureGuardLights(Director,*RT);
		UpdateGuardLights(*RT,Time,DeltaTime,RT->bPreviewActive,(Flags[0]&1)!=0);
		for (int32 Index=0;Index<RT->Guards.Num();++Index)
		{
			FGuardState& G=RT->Guards[Index];
			const float Dist=Distances[Index];
			const int32 Mask=Flags[Index+1];
			const bool bNeed=(Mask&1)!=0;
			const bool bGatePreview=(Mask&4)!=0;
			if (!bNeed && !RT->Assets.bAttempted && !RT->bLoggedDeferred)
			{
				RT->bLoggedDeferred = true;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: DEFERRED_LOAD id=%s dist_cm=%.0f radius_cm=%.0f assets_loaded=0"), *G.Id, Dist, RT->Config.Perf.PreloadRadiusCm);
			}
			if (bNeed && !RT->Assets.bAttempted)
			{
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyGuardPass01: LOAD_TRIGGER id=%s reason=%s dist_cm=%.0f radius_cm=%.0f"),
					*G.Id, RT->bPreviewActive ? TEXT("preview_G") : TEXT("proximity"), Dist, RT->Config.Perf.PreloadRadiusCm);
				EnsureSharedAssets(Director, *RT);
			}
			if (bNeed && RT->Assets.bLoaded && !G.bVisualBuilt)
			{
				BuildGuardVisual(Director, *RT, G);
			}
			if (!G.bVisualBuilt) continue;
			const bool bWantActive=(Mask&2)!=0;
			if (bWantActive != G.bActive || !G.bVisibilityInitialized) SetGuardActive(G, bWantActive);
			if (G.bActive)
			{
				const FString Desired = bGatePreview && RT->Config.PreviewActions.IsValidIndex(RT->PreviewActionIndex)
					? RT->Config.PreviewActions[RT->PreviewActionIndex]
					: G.IdleAnimKey;
				if (G.CurrentAction != Desired)
				{
					ApplyGuardAction(*RT, G, Desired, RT->bPreviewActive, true);
				}
				UpdateGuardExpression(RT->Config, G, Time, DeltaTime, G.CurrentAction.IsEmpty() ? TEXT("idle") : G.CurrentAction);
			}
		}
	}
}
