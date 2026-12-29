#pragma once

// 行旅者（海人）外观 Next：以 /Game/Guard 的 Chinese Ancient Guard 成品作为独立行旅者变体。
// 仅由 ThreeBodyHeroAppearance.cpp 包含；不含任何反射类型/头文件布局改动，Live Coding 友好。
// 配置：Content/Data/threebody-hero-next.json。
// 约束：
//   - 不改 ThreeBodyGuardPass01、Bo、文王、GameMode、PlayerController、Config、uproject；
//   - 所有 UObject 仅由本实例的 FGCObject 持有，异步回调只捕获 TWeakObjectPtr，无全局静态缓存；
//   - 4GB 显存：异步加载 21 个轻量主选引用（不含整包/示例关卡/ABP_Unarmed/ControlRig），
//     关闭 ChaosCloth 与 Groom 模拟/投影，运行时 RenderTarget 仅用于 4 个衣料槽的低开销重着色；
//   - 禁止 T 姿：隐藏源网格复用 GuardPass01 已验证的 UE 原生 AnimationSingleNode 播放既有示例动作，
//     经 ABP_Guard 重定向到守卫骨架；不做手工姿态采样/混合、不写组件空间姿态、不做程序化姿态叠加/腿 IK。

#include "CoreMinimal.h"
#include "ThreeBody.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyGameMode.h"
#include "ThreeBodyHeroAppearance.h"
#include "Engine/World.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkinnedAssetCommon.h"
#include "Engine/Texture.h"
#include "Engine/TextureRenderTarget2D.h"
#include "TextureResource.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkeletalMeshLODRenderData.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimationAsset.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Animation/AnimMontage.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimTypes.h"
#include "AnimationRuntime.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Components/CapsuleComponent.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstance.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialParameters.h"
#include "ProceduralMeshComponent.h"
#include "CanvasItem.h"
#include "CanvasTypes.h"
#include "Engine/StreamableManager.h"
#include "UObject/GCObject.h"
#include "UObject/Object.h"
#include "UObject/SoftObjectPath.h"
#include "UObject/UObjectGlobals.h"
#include "UObject/UnrealType.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/App.h"
#include "HAL/PlatformTime.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"

namespace ThreeBodyHeroGuard
{
	// ------------------------------------------------------------------ 基础数学
	FORCEINLINE float Smooth01(float X)
	{
		X = FMath::Clamp(X, 0.0f, 1.0f);
		return X * X * (3.0f - 2.0f * X);
	}

	FORCEINLINE float Damp(float Current, float Target, float Dt, float Rate)
	{
		return Current + (Target - Current) * (1.0f - FMath::Exp(-FMath::Max(0.0f, Rate) * FMath::Max(0.0f, Dt)));
	}

	FORCEINLINE float WrapDeg180(float AngleDeg)
	{
		float A = FMath::Fmod(AngleDeg + 180.0f, 360.0f);
		if (A < 0.0f) A += 360.0f;
		return A - 180.0f;
	}

	inline int32 ActionKindFromKey(const FString& Key)
	{
		if (Key == TEXT("pickup")) return 1;
		if (Key == TEXT("strike")) return 2;
		if (Key == TEXT("bow")) return 3;
		if (Key == TEXT("cover")) return 4;
		return 0;
	}

	FORCEINLINE FString NormalizeObjectPath(const FString& InPath)
	{
		FString P = InPath;
		if (P.IsEmpty()) return P;
		const int32 Slash = P.Find(TEXT("/"), ESearchCase::IgnoreCase, ESearchDir::FromEnd);
		const FString Leaf = (Slash != INDEX_NONE) ? P.Mid(Slash + 1) : P;
		if (!Leaf.Contains(TEXT(".")))
		{
			P = P + TEXT(".") + Leaf;
		}
		return P;
	}

	// ------------------------------------------------------------------ JSON 辅助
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

	inline bool ReadColor(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FLinearColor& Out, bool bRequireAlpha = false)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 3) return false;
		const float R = FMath::Clamp(static_cast<float>((*Arr)[0]->AsNumber()), 0.0f, 2.5f);
		const float G = FMath::Clamp(static_cast<float>((*Arr)[1]->AsNumber()), 0.0f, 2.5f);
		const float B = FMath::Clamp(static_cast<float>((*Arr)[2]->AsNumber()), 0.0f, 2.5f);
		const float A = (Arr->Num() >= 4) ? FMath::Clamp(static_cast<float>((*Arr)[3]->AsNumber()), 0.0f, 2.0f) : 1.0f;
		if (bRequireAlpha && Arr->Num() < 4) return false;
		Out = FLinearColor(R, G, B, A);
		return true;
	}

	inline bool ReadVec3(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 3) return false;
		Out = FVector((*Arr)[0]->AsNumber(), (*Arr)[1]->AsNumber(), (*Arr)[2]->AsNumber());
		return true;
	}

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
		float FallbackNaturalSpeed = 0.0f;
	};

	struct FParamScalar
	{
		FName Name;
		float Value = 0.0f;
	};

	struct FParamVector
	{
		FName Name;
		FLinearColor Value = FLinearColor::White;
	};

	struct FBodySlotSpec
	{
		FString Slot;
		FString Label;
		FString Base;
		FLinearColor Tint = FLinearColor::White;
		int32 Resolution = 1024;
	};

	struct FHiddenSlotSpec
	{
		FString Slot;
		FString Label;
	};

	struct FHeadSlotSpec
	{
		FString Slot;
		FString Label;
		FString Base;
		TArray<FParamScalar> Scalars;
		TArray<FParamVector> Vectors;
	};

	struct FHairMatSpec
	{
		FString Base;
		TArray<FParamScalar> Scalars;
		TArray<FParamVector> Vectors;
	};

	struct FAccMatSpec
	{
		FString Base;
		FLinearColor Tint = FLinearColor::White;
		int32 Resolution = 256;
	};

	struct FExprConfig
	{
		bool bEnabled = true;
		float BlinkInterval = 4.8f;
		float BlinkSeconds = 0.13f;
		float BrowDown = 0.015f;
		float EyeSquint = 0.010f;
		float MouthPress = 0.008f;
		float ActionGain = 1.8f;
	};

	struct FAnimConfig
	{
		int32 CalibrateSamples = 24;
		float CalibrateStanceHeightCm = 6.0f;
		float WalkFallback = 170.0f;
		float JogFallback = 450.0f;
		float NaturalMin = 60.0f;
		float NaturalMax = 1100.0f;
		float IdleSpeedIn = 90.0f;
		float WalkToJogLo = 250.0f;
		float WalkToJogHi = 435.0f;
		float WalkRateMin = 0.60f;
		float WalkRateMax = 2.20f;
		float JogRateMin = 0.65f;
		float JogRateMax = 2.10f;
		float JumpToFallVel = -60.0f;
		float AirBlendRate = 12.0f;
		float AirCrossfadeSec = 0.12f;
		float AnimSpeedDampRate = 10.0f;
		float LandFadeStart = 0.58f;
		float LandFadeEnd = 0.95f;
		float CrouchBlendRate = 10.0f;
		float CrouchDrop = 54.0f;
		float CrouchLeanDeg = 48.0f;
		float CrouchBack = 9.0f;
		float CrouchWiden = 6.0f;
		float MaxCrouchDrop = 58.0f;
		float PickupDrop = 34.0f;
		float PickupLeanDeg = 58.0f;
		float PickupDuration = 0.85f;
		float StrikeDrop = 14.0f;
		float StrikeLeanDeg = 24.0f;
		float StrikeDuration = 0.70f;
		float BowLeanDeg = 16.0f;
		float BowDuration = 0.65f;
		float CoverDuration = 0.55f;
		float ActionBlendIn = 0.14f;
		float ActionBlendOut = 0.20f;
	};

	struct FActionAnimSpec
	{
		FString AnimPath;
		FString Slot;
		float BlendIn = 0.12f;
		float BlendOut = 0.18f;
		float PlayRate = 1.0f;
	};

	struct FNativeAbpConfig
	{
		FString AssetPath;
		FString ClassPath;
		FString ControlRigAssetPath;
		FString ControlRigClassPath;
		FString SlotName = TEXT("DefaultSlot");
	};

	struct FBlendSpaceConfig
	{
		FString AssetPath;
		int32 DirectionAxis = 0;
		int32 SpeedAxis = 1;
		float DirectionMin = -180.0f;
		float DirectionMax = 180.0f;
		float SpeedMin = 0.0f;
		float SpeedMax = 600.0f;
		float DirectionDampRate = 14.0f;
		float SpeedDampRate = 10.0f;
	};

	struct FMotionConfig
	{
		bool bLoaded = false;
		FString SourcePath;
		FString Driver = TEXT("legacy");
		TArray<FString> Prefer;
		FNativeAbpConfig NativeAbp;
		FBlendSpaceConfig BlendSpace;
		TMap<int32, TArray<FActionAnimSpec>> ActionCandidates;
	};

	enum class EMotionDriver : uint8
	{
		Legacy = 0,
		SingleBlendSpace = 1,
		NativeAbp = 2
	};

	inline const TCHAR* MotionDriverName(EMotionDriver D)
	{
		switch (D)
		{
		case EMotionDriver::NativeAbp: return TEXT("native_abp");
		case EMotionDriver::SingleBlendSpace: return TEXT("single_node_blendspace");
		default: return TEXT("legacy");
		}
	}

	struct FPerfConfig
	{
		bool bAsyncLoad = true;
		int32 BodyForcedLod = 2;
		int32 HeadForcedLod = 2;
		bool bBodyCastShadow = true;
		bool bHeadCastShadow = true;
		bool bGroomCastShadow = false;
		bool bDisableCloth = true;
		bool bGroomSimulation = false;
		bool bHideUntilReady = true;
		int32 MaxTintResolution = 1024;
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
		FString AnimBlueprintAsset;
		TArray<FGroomSpec> Grooms;
		TMap<FString, FAnimSpec> Anims;
		TMap<FString, FString> MaterialBases;
		FString ComponentPrefix = TEXT("HeroNext");
		float Scale = 1.0f;
		float SourceYawOffsetDeg = -90.0f;
		bool bTintEnabled = true;
		TArray<FBodySlotSpec> BodySlots;
		TArray<FHiddenSlotSpec> HiddenBodySlots;
		TArray<FHeadSlotSpec> HeadSlots;
		FHairMatSpec HairMat;
		FAccMatSpec CowlMat;
		FAccMatSpec ScrollWrapMat;
		FAccMatSpec ScrollStrapMat;
		FVector CowlPivotOffset = FVector(0.0f, -1.0f, 2.0f);
		FVector ScrollPivotOffset = FVector(0.0f, -16.0f, 0.0f);
		bool bCowlCastShadow = false;
		bool bScrollCastShadow = true;
		FPerfConfig Perf;
		FExprConfig Expr;
		FAnimConfig Anim;
		FMotionConfig Motion;
	};

	inline void ReadScalars(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, TArray<FParamScalar>& Out)
	{
		const TSharedPtr<FJsonObject>* Child = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetObjectField(Key, Child) || !Child || !Child->IsValid()) return;
		for (const auto& Pair : (*Child)->Values)
		{
			const float V = static_cast<float>(Pair.Value.IsValid() ? Pair.Value->AsNumber() : 0.0f);
			FParamScalar P;
			P.Name = FName(*Pair.Key);
			P.Value = V;
			Out.Add(P);
		}
	}

	inline void ReadVectors(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, TArray<FParamVector>& Out)
	{
		const TSharedPtr<FJsonObject>* Child = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetObjectField(Key, Child) || !Child || !Child->IsValid()) return;
		for (const auto& Pair : (*Child)->Values)
		{
			const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
			if (!Pair.Value.IsValid() || !Pair.Value->TryGetArray(Arr) || !Arr || Arr->Num() < 3) continue;
			FParamVector P;
			P.Name = FName(*Pair.Key);
			P.Value = FLinearColor(
				FMath::Clamp(static_cast<float>((*Arr)[0]->AsNumber()), 0.0f, 2.5f),
				FMath::Clamp(static_cast<float>((*Arr)[1]->AsNumber()), 0.0f, 2.5f),
				FMath::Clamp(static_cast<float>((*Arr)[2]->AsNumber()), 0.0f, 2.5f),
				Arr->Num() >= 4 ? FMath::Clamp(static_cast<float>((*Arr)[3]->AsNumber()), 0.0f, 2.0f) : 1.0f);
			Out.Add(P);
		}
	}

	inline void ReadAccMat(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FAccMatSpec& Out)
	{
		const TSharedPtr<FJsonObject>* Child = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetObjectField(Key, Child) || !Child || !Child->IsValid()) return;
		ReadStr(*Child, TEXT("base"), Out.Base);
		ReadColor(*Child, TEXT("tint_color"), Out.Tint);
		ReadInt(*Child, TEXT("tint_resolution"), Out.Resolution);
		Out.Resolution = FMath::Clamp(Out.Resolution, 64, 2048);
	}

	inline void ReadStrArray(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, TArray<FString>& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr) return;
		for (const TSharedPtr<FJsonValue>& V : *Arr)
		{
			if (!V.IsValid()) continue;
			const FString S = V->AsString();
			if (!S.IsEmpty()) Out.Add(S);
		}
	}

	inline void LoadMotionConfig(FMotionConfig& Out)
	{
		Out = FMotionConfig();
		const FString Path = FPaths::ProjectContentDir() / TEXT("Data/threebody-hero-motion.json");
		Out.SourcePath = FPaths::ConvertRelativePathToFull(Path);
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_MOTION_CFG missing path=%s fallback=legacy"), *Out.SourcePath);
			return;
		}
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MOTION_CFG parse_failed path=%s fallback=legacy"), *Out.SourcePath);
			return;
		}
		FString Pass;
		ReadStr(Root, TEXT("pass"), Pass);
		if (Pass != TEXT("HERO_NEXT_MOTION"))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MOTION_CFG invalid_pass=%s expected=HERO_NEXT_MOTION fallback=legacy"), *Pass);
			return;
		}
		ReadStr(Root, TEXT("driver"), Out.Driver);
		if (Out.Driver.IsEmpty()) Out.Driver = TEXT("auto");
		ReadStrArray(Root, TEXT("prefer"), Out.Prefer);
		if (Out.Prefer.Num() == 0)
		{
			Out.Prefer.Add(TEXT("native_abp"));
			Out.Prefer.Add(TEXT("single_node_blendspace"));
			Out.Prefer.Add(TEXT("legacy"));
		}
		const TSharedPtr<FJsonObject>* Drivers = nullptr;
		if (Root->TryGetObjectField(TEXT("drivers"), Drivers) && Drivers && Drivers->IsValid())
		{
			const TSharedPtr<FJsonObject>* Abp = nullptr;
			if ((*Drivers)->TryGetObjectField(TEXT("native_abp"), Abp) && Abp && Abp->IsValid())
			{
				FNativeAbpConfig& A = Out.NativeAbp;
				ReadStr(*Abp, TEXT("asset"), A.AssetPath);
				ReadStr(*Abp, TEXT("class"), A.ClassPath);
				ReadStr(*Abp, TEXT("control_rig_asset"), A.ControlRigAssetPath);
				ReadStr(*Abp, TEXT("control_rig_class"), A.ControlRigClassPath);
				ReadStr(*Abp, TEXT("slot"), A.SlotName);
				if (A.SlotName.IsEmpty()) A.SlotName = TEXT("DefaultSlot");
			}
			const TSharedPtr<FJsonObject>* Bs = nullptr;
			if ((*Drivers)->TryGetObjectField(TEXT("single_node_blendspace"), Bs) && Bs && Bs->IsValid())
			{
				FBlendSpaceConfig& B = Out.BlendSpace;
				ReadStr(*Bs, TEXT("asset"), B.AssetPath);
				ReadInt(*Bs, TEXT("direction_axis"), B.DirectionAxis);
				ReadInt(*Bs, TEXT("speed_axis"), B.SpeedAxis);
				if (B.DirectionAxis < 0 || B.DirectionAxis > 2) B.DirectionAxis = 0;
				if (B.SpeedAxis < 0 || B.SpeedAxis > 2) B.SpeedAxis = 1;
				if (B.DirectionAxis == B.SpeedAxis) { B.DirectionAxis = 0; B.SpeedAxis = 1; }
				ReadNum(*Bs, TEXT("direction_min"), B.DirectionMin);
				ReadNum(*Bs, TEXT("direction_max"), B.DirectionMax);
				ReadNum(*Bs, TEXT("speed_min"), B.SpeedMin);
				ReadNum(*Bs, TEXT("speed_max"), B.SpeedMax);
				B.SpeedMax = FMath::Clamp(B.SpeedMax, 60.0f, 2000.0f);
				B.SpeedMin = FMath::Clamp(B.SpeedMin, 0.0f, B.SpeedMax - 10.0f);
				if (B.DirectionMax <= B.DirectionMin + 20.0f)
				{
					B.DirectionMin = -180.0f;
					B.DirectionMax = 180.0f;
				}
			}
		}
		const TSharedPtr<FJsonObject>* InputObj = nullptr;
		if (Root->TryGetObjectField(TEXT("input"), InputObj) && InputObj && InputObj->IsValid())
		{
			ReadNum(*InputObj, TEXT("direction_damp_rate"), Out.BlendSpace.DirectionDampRate);
			ReadNum(*InputObj, TEXT("speed_damp_rate"), Out.BlendSpace.SpeedDampRate);
			Out.BlendSpace.DirectionDampRate = FMath::Clamp(Out.BlendSpace.DirectionDampRate, 1.0f, 30.0f);
			Out.BlendSpace.SpeedDampRate = FMath::Clamp(Out.BlendSpace.SpeedDampRate, 1.0f, 30.0f);
		}
		const TSharedPtr<FJsonObject>* Actions = nullptr;
		if (Root->TryGetObjectField(TEXT("actions"), Actions) && Actions && Actions->IsValid())
		{
			for (const auto& Pair : (*Actions)->Values)
			{
				const FString KindKey(*Pair.Key);
				const int32 Kind = ActionKindFromKey(KindKey);
				if (Kind == 0 || !Pair.Value.IsValid()) continue;
				const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
				if (!Pair.Value->TryGetArray(Arr) || !Arr) continue;
				for (const TSharedPtr<FJsonValue>& Val : *Arr)
				{
					const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
					if (!Obj.IsValid()) continue;
					FActionAnimSpec S;
					ReadStr(Obj, TEXT("anim"), S.AnimPath);
					if (S.AnimPath.IsEmpty()) continue;
					ReadStr(Obj, TEXT("slot"), S.Slot);
					if (S.Slot.IsEmpty()) S.Slot = Out.NativeAbp.SlotName;
					ReadNum(Obj, TEXT("blend_in"), S.BlendIn);
					ReadNum(Obj, TEXT("blend_out"), S.BlendOut);
					ReadNum(Obj, TEXT("play_rate"), S.PlayRate);
					S.BlendIn = FMath::Clamp(S.BlendIn, 0.02f, 0.6f);
					S.BlendOut = FMath::Clamp(S.BlendOut, 0.02f, 0.8f);
					S.PlayRate = FMath::Clamp(S.PlayRate, 0.25f, 2.0f);
					Out.ActionCandidates.FindOrAdd(Kind).Add(MoveTemp(S));
				}
			}
		}
		Out.bLoaded = true;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_MOTION_CFG loaded path=%s driver=%s prefer=%d abp_asset=%d abp_class=%d cr_asset=%d bs=%d action_kinds=%d"),
			*Out.SourcePath, *Out.Driver, Out.Prefer.Num(), Out.NativeAbp.AssetPath.IsEmpty() ? 0 : 1, Out.NativeAbp.ClassPath.IsEmpty() ? 0 : 1,
			Out.NativeAbp.ControlRigAssetPath.IsEmpty() ? 0 : 1, Out.BlendSpace.AssetPath.IsEmpty() ? 0 : 1, Out.ActionCandidates.Num());
	}

	inline bool LoadConfig(FConfig& Out)
	{
		Out = FConfig();
		const FString Path = FPaths::ProjectContentDir() / TEXT("Data/threebody-hero-next.json");
		Out.SourcePath = FPaths::ConvertRelativePathToFull(Path);
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyHeroNext: CFG_ERR missing path=%s"), *Out.SourcePath);
			return false;
		}
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyHeroNext: CFG_ERR parse_failed path=%s"), *Out.SourcePath);
			return false;
		}
		FString PassName;
		ReadStr(Root, TEXT("pass"), PassName);
		if (PassName != TEXT("HERO_NEXT"))
		{
			UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyHeroNext: CFG_ERR pass=%s expected=HERO_NEXT"), *PassName);
			return false;
		}

		const TSharedPtr<FJsonObject>* AssetsObj = nullptr;
		if (!Root->TryGetObjectField(TEXT("assets"), AssetsObj) || !AssetsObj || !AssetsObj->IsValid()) return false;
		ReadStr(*AssetsObj, TEXT("source_mesh"), Out.SourceMesh);
		ReadStr(*AssetsObj, TEXT("source_fallback_mesh"), Out.SourceFallbackMesh);
		ReadStr(*AssetsObj, TEXT("body_mesh"), Out.BodyMesh);
		ReadStr(*AssetsObj, TEXT("head_mesh"), Out.HeadMesh);
		ReadStr(*AssetsObj, TEXT("anim_blueprint"), Out.AnimBlueprint);
		ReadStr(*AssetsObj, TEXT("anim_blueprint_asset"), Out.AnimBlueprintAsset);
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
		const TCHAR* AnimNames[] = { TEXT("idle"), TEXT("walk"), TEXT("jog"), TEXT("jump"), TEXT("fall"), TEXT("land") };
		const TSharedPtr<FJsonObject>* AllAnimsObj = nullptr;
		if ((*AssetsObj)->TryGetObjectField(TEXT("animations"), AllAnimsObj) && AllAnimsObj && AllAnimsObj->IsValid())
		{
			for (const TCHAR* Key : AnimNames)
			{
				const TSharedPtr<FJsonObject>* AObj = nullptr;
				if (!(*AllAnimsObj)->TryGetObjectField(Key, AObj) || !AObj || !AObj->IsValid()) continue;
				FAnimSpec S;
				S.Key = Key;
				ReadStr(*AObj, TEXT("label"), S.Label);
				ReadStr(*AObj, TEXT("path"), S.Path);
				ReadBool(*AObj, TEXT("loop"), S.bLoop);
				ReadNum(*AObj, TEXT("natural_speed_cm_s"), S.FallbackNaturalSpeed);
				if (!S.Path.IsEmpty())
				{
					const FString KeyCopy = S.Key;
					Out.Anims.Add(KeyCopy, MoveTemp(S));
				}
			}
		}
		const TSharedPtr<FJsonObject>* BaseObj = nullptr;
		if ((*AssetsObj)->TryGetObjectField(TEXT("material_bases"), BaseObj) && BaseObj && BaseObj->IsValid())
		{
			for (const auto& Pair : (*BaseObj)->Values)
			{
				const FString P = Pair.Value.IsValid() ? Pair.Value->AsString() : FString();
				if (!P.IsEmpty()) Out.MaterialBases.Add(FString(*Pair.Key), P);
			}
		}

		const TSharedPtr<FJsonObject>* AppObj = nullptr;
		if (Root->TryGetObjectField(TEXT("appearance"), AppObj) && AppObj && AppObj->IsValid())
		{
			ReadStr(*AppObj, TEXT("component_prefix"), Out.ComponentPrefix);
			ReadNum(*AppObj, TEXT("scale"), Out.Scale);
			ReadNum(*AppObj, TEXT("source_mesh_yaw_offset_deg"), Out.SourceYawOffsetDeg);
			Out.Scale = FMath::Clamp(Out.Scale, 0.90f, 1.10f);
			Out.SourceYawOffsetDeg = FMath::Clamp(Out.SourceYawOffsetDeg, -180.0f, 180.0f);
			if (Out.ComponentPrefix.IsEmpty()) Out.ComponentPrefix = TEXT("HeroNext");

			const TSharedPtr<FJsonObject>* MatObj = nullptr;
			if ((*AppObj)->TryGetObjectField(TEXT("materials"), MatObj) && MatObj && MatObj->IsValid())
			{
				ReadBool(*MatObj, TEXT("tint_enabled"), Out.bTintEnabled);
				int32 DefaultRes = 1024;
				ReadInt(*MatObj, TEXT("tint_resolution_default"), DefaultRes);

				const TArray<TSharedPtr<FJsonValue>>* BodyArr = nullptr;
				if ((*MatObj)->TryGetArrayField(TEXT("body_slots"), BodyArr) && BodyArr)
				{
					for (const TSharedPtr<FJsonValue>& Val : *BodyArr)
					{
						const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
						if (!Obj.IsValid()) continue;
						FBodySlotSpec S;
						ReadStr(Obj, TEXT("slot"), S.Slot);
						ReadStr(Obj, TEXT("label"), S.Label);
						ReadStr(Obj, TEXT("base"), S.Base);
						ReadColor(Obj, TEXT("tint_color"), S.Tint);
						S.Resolution = DefaultRes;
						ReadInt(Obj, TEXT("tint_resolution"), S.Resolution);
						S.Resolution = FMath::Clamp(S.Resolution, 64, 2048);
						if (!S.Slot.IsEmpty() && !S.Base.IsEmpty()) Out.BodySlots.Add(MoveTemp(S));
					}
				}
				const TArray<TSharedPtr<FJsonValue>>* HideArr = nullptr;
				if ((*MatObj)->TryGetArrayField(TEXT("hidden_body_slots"), HideArr) && HideArr)
				{
					for (const TSharedPtr<FJsonValue>& Val : *HideArr)
					{
						const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
						if (!Obj.IsValid()) continue;
						FHiddenSlotSpec S;
						ReadStr(Obj, TEXT("slot"), S.Slot);
						ReadStr(Obj, TEXT("label"), S.Label);
						if (!S.Slot.IsEmpty()) Out.HiddenBodySlots.Add(MoveTemp(S));
					}
				}
				const TArray<TSharedPtr<FJsonValue>>* HeadArr = nullptr;
				if ((*MatObj)->TryGetArrayField(TEXT("head_slots"), HeadArr) && HeadArr)
				{
					for (const TSharedPtr<FJsonValue>& Val : *HeadArr)
					{
						const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
						if (!Obj.IsValid()) continue;
						FHeadSlotSpec S;
						ReadStr(Obj, TEXT("slot"), S.Slot);
						ReadStr(Obj, TEXT("label"), S.Label);
						ReadStr(Obj, TEXT("base"), S.Base);
						ReadScalars(Obj, TEXT("scalars"), S.Scalars);
						ReadVectors(Obj, TEXT("vectors"), S.Vectors);
						if (!S.Slot.IsEmpty() && !S.Base.IsEmpty()) Out.HeadSlots.Add(MoveTemp(S));
					}
				}
				const TSharedPtr<FJsonObject>* HairObj = nullptr;
				if ((*MatObj)->TryGetObjectField(TEXT("hair_groom"), HairObj) && HairObj && HairObj->IsValid())
				{
					ReadStr(*HairObj, TEXT("base"), Out.HairMat.Base);
					ReadScalars(*HairObj, TEXT("scalars"), Out.HairMat.Scalars);
					ReadVectors(*HairObj, TEXT("vectors"), Out.HairMat.Vectors);
				}
				const TSharedPtr<FJsonObject>* AccMatObj = nullptr;
				if ((*MatObj)->TryGetObjectField(TEXT("accessories"), AccMatObj) && AccMatObj && AccMatObj->IsValid())
				{
					ReadAccMat(*AccMatObj, TEXT("cowl"), Out.CowlMat);
					ReadAccMat(*AccMatObj, TEXT("scroll_wrap"), Out.ScrollWrapMat);
					ReadAccMat(*AccMatObj, TEXT("scroll_strap"), Out.ScrollStrapMat);
				}
			}
			const TSharedPtr<FJsonObject>* AccObj = nullptr;
			if ((*AppObj)->TryGetObjectField(TEXT("accessories"), AccObj) && AccObj && AccObj->IsValid())
			{
				const TSharedPtr<FJsonObject>* CowlObj = nullptr;
				if ((*AccObj)->TryGetObjectField(TEXT("cowl"), CowlObj) && CowlObj && CowlObj->IsValid())
				{
					ReadVec3(*CowlObj, TEXT("pivot_offset_cm"), Out.CowlPivotOffset);
					ReadBool(*CowlObj, TEXT("cast_shadow"), Out.bCowlCastShadow);
				}
				const TSharedPtr<FJsonObject>* ScrollObj = nullptr;
				if ((*AccObj)->TryGetObjectField(TEXT("scroll"), ScrollObj) && ScrollObj && ScrollObj->IsValid())
				{
					ReadVec3(*ScrollObj, TEXT("pivot_offset_cm"), Out.ScrollPivotOffset);
					ReadBool(*ScrollObj, TEXT("cast_shadow"), Out.bScrollCastShadow);
				}
			}
		}

		const TSharedPtr<FJsonObject>* PerfObj = nullptr;
		if (Root->TryGetObjectField(TEXT("performance"), PerfObj) && PerfObj && PerfObj->IsValid())
		{
			ReadBool(*PerfObj, TEXT("async_load"), Out.Perf.bAsyncLoad);
			ReadInt(*PerfObj, TEXT("body_forced_lod"), Out.Perf.BodyForcedLod);
			ReadInt(*PerfObj, TEXT("head_forced_lod"), Out.Perf.HeadForcedLod);
			ReadBool(*PerfObj, TEXT("body_cast_shadow"), Out.Perf.bBodyCastShadow);
			ReadBool(*PerfObj, TEXT("head_cast_shadow"), Out.Perf.bHeadCastShadow);
			ReadBool(*PerfObj, TEXT("groom_cast_shadow"), Out.Perf.bGroomCastShadow);
			ReadBool(*PerfObj, TEXT("disable_cloth"), Out.Perf.bDisableCloth);
			ReadBool(*PerfObj, TEXT("groom_simulation"), Out.Perf.bGroomSimulation);
			ReadBool(*PerfObj, TEXT("hide_until_ready"), Out.Perf.bHideUntilReady);
			ReadInt(*PerfObj, TEXT("max_tint_resolution"), Out.Perf.MaxTintResolution);
			Out.Perf.BodyForcedLod = FMath::Clamp(Out.Perf.BodyForcedLod, 0, 8);
			Out.Perf.HeadForcedLod = FMath::Clamp(Out.Perf.HeadForcedLod, 0, 8);
			Out.Perf.MaxTintResolution = FMath::Clamp(Out.Perf.MaxTintResolution, 64, 2048);
		}

		const TSharedPtr<FJsonObject>* ExprObj = nullptr;
		if (Root->TryGetObjectField(TEXT("expression"), ExprObj) && ExprObj && ExprObj->IsValid())
		{
			ReadBool(*ExprObj, TEXT("enabled"), Out.Expr.bEnabled);
			ReadNum(*ExprObj, TEXT("blink_interval_sec"), Out.Expr.BlinkInterval);
			ReadNum(*ExprObj, TEXT("blink_seconds"), Out.Expr.BlinkSeconds);
			ReadNum(*ExprObj, TEXT("brow_down"), Out.Expr.BrowDown);
			ReadNum(*ExprObj, TEXT("eye_squint"), Out.Expr.EyeSquint);
			ReadNum(*ExprObj, TEXT("mouth_press"), Out.Expr.MouthPress);
			ReadNum(*ExprObj, TEXT("action_gain"), Out.Expr.ActionGain);
			Out.Expr.BlinkInterval = FMath::Clamp(Out.Expr.BlinkInterval, 1.0f, 20.0f);
			Out.Expr.BlinkSeconds = FMath::Clamp(Out.Expr.BlinkSeconds, 0.04f, 0.6f);
			Out.Expr.ActionGain = FMath::Clamp(Out.Expr.ActionGain, 1.0f, 4.0f);
		}

		const TSharedPtr<FJsonObject>* AnimCfg = nullptr;
		if (Root->TryGetObjectField(TEXT("animation"), AnimCfg) && AnimCfg && AnimCfg->IsValid())
		{
			FAnimConfig& A = Out.Anim;
			ReadInt(*AnimCfg, TEXT("calibrate_samples"), A.CalibrateSamples);
			ReadNum(*AnimCfg, TEXT("calibrate_stance_height_cm"), A.CalibrateStanceHeightCm);
			ReadNum(*AnimCfg, TEXT("walk_natural_speed_fallback"), A.WalkFallback);
			ReadNum(*AnimCfg, TEXT("jog_natural_speed_fallback"), A.JogFallback);
			ReadNum(*AnimCfg, TEXT("natural_speed_min_cm_s"), A.NaturalMin);
			ReadNum(*AnimCfg, TEXT("natural_speed_max_cm_s"), A.NaturalMax);
			ReadNum(*AnimCfg, TEXT("idle_speed_in_cm_s"), A.IdleSpeedIn);
			ReadNum(*AnimCfg, TEXT("walk_to_jog_speed_lo_cm_s"), A.WalkToJogLo);
			ReadNum(*AnimCfg, TEXT("walk_to_jog_speed_hi_cm_s"), A.WalkToJogHi);
			ReadNum(*AnimCfg, TEXT("walk_playrate_min"), A.WalkRateMin);
			ReadNum(*AnimCfg, TEXT("walk_playrate_max"), A.WalkRateMax);
			ReadNum(*AnimCfg, TEXT("jog_playrate_min"), A.JogRateMin);
			ReadNum(*AnimCfg, TEXT("jog_playrate_max"), A.JogRateMax);
			ReadNum(*AnimCfg, TEXT("jump_to_fall_velocity_cm_s"), A.JumpToFallVel);
			ReadNum(*AnimCfg, TEXT("air_blend_rate"), A.AirBlendRate);
			ReadNum(*AnimCfg, TEXT("air_crossfade_sec"), A.AirCrossfadeSec);
			ReadNum(*AnimCfg, TEXT("anim_speed_damp_rate"), A.AnimSpeedDampRate);
			ReadNum(*AnimCfg, TEXT("land_fade_start_ratio"), A.LandFadeStart);
			ReadNum(*AnimCfg, TEXT("land_fade_end_ratio"), A.LandFadeEnd);
			ReadNum(*AnimCfg, TEXT("crouch_blend_rate"), A.CrouchBlendRate);
			ReadNum(*AnimCfg, TEXT("crouch_drop_cm"), A.CrouchDrop);
			ReadNum(*AnimCfg, TEXT("crouch_lean_deg"), A.CrouchLeanDeg);
			ReadNum(*AnimCfg, TEXT("crouch_back_cm"), A.CrouchBack);
			ReadNum(*AnimCfg, TEXT("crouch_widen_cm"), A.CrouchWiden);
			ReadNum(*AnimCfg, TEXT("max_crouch_drop_cm"), A.MaxCrouchDrop);
			ReadNum(*AnimCfg, TEXT("pickup_drop_cm"), A.PickupDrop);
			ReadNum(*AnimCfg, TEXT("pickup_lean_deg"), A.PickupLeanDeg);
			ReadNum(*AnimCfg, TEXT("pickup_duration"), A.PickupDuration);
			ReadNum(*AnimCfg, TEXT("strike_drop_cm"), A.StrikeDrop);
			ReadNum(*AnimCfg, TEXT("strike_lean_deg"), A.StrikeLeanDeg);
			ReadNum(*AnimCfg, TEXT("strike_duration"), A.StrikeDuration);
			ReadNum(*AnimCfg, TEXT("bow_lean_deg"), A.BowLeanDeg);
			ReadNum(*AnimCfg, TEXT("bow_duration"), A.BowDuration);
			ReadNum(*AnimCfg, TEXT("cover_duration"), A.CoverDuration);
			ReadNum(*AnimCfg, TEXT("action_blend_in"), A.ActionBlendIn);
			ReadNum(*AnimCfg, TEXT("action_blend_out"), A.ActionBlendOut);
			A.CalibrateSamples = FMath::Clamp(A.CalibrateSamples, 8, 64);
			A.CalibrateStanceHeightCm = FMath::Clamp(A.CalibrateStanceHeightCm, 1.0f, 20.0f);
			A.CrouchBlendRate = FMath::Clamp(A.CrouchBlendRate, 1.0f, 25.0f);
			A.AirBlendRate = FMath::Clamp(A.AirBlendRate, 1.0f, 30.0f);
			A.AirCrossfadeSec = FMath::Clamp(A.AirCrossfadeSec, 0.02f, 0.6f);
			A.AnimSpeedDampRate = FMath::Clamp(A.AnimSpeedDampRate, 1.0f, 30.0f);
			if (A.WalkToJogHi < A.WalkToJogLo + 20.0f) A.WalkToJogHi = A.WalkToJogLo + 20.0f;
			if (A.MaxCrouchDrop < 10.0f) A.MaxCrouchDrop = 58.0f;
			if (A.PickupDuration < 0.3f) A.PickupDuration = 0.85f;
			if (A.StrikeDuration < 0.3f) A.StrikeDuration = 0.70f;
			if (A.BowDuration < 0.3f) A.BowDuration = 0.65f;
			if (A.CoverDuration < 0.3f) A.CoverDuration = 0.55f;
		}

		LoadMotionConfig(Out.Motion);
		const bool bCore = !Out.SourceMesh.IsEmpty() && !Out.BodyMesh.IsEmpty() && !Out.HeadMesh.IsEmpty()
			&& !Out.AnimBlueprint.IsEmpty() && Out.Anims.Contains(TEXT("idle"))
			&& Out.Anims.Contains(TEXT("walk")) && Out.Anims.Contains(TEXT("jog"))
			&& Out.MaterialBases.Num() > 0;
		Out.bValid = bCore;
		return Out.bValid;
	}

	// ------------------------------------------------------------------ 静态参考骨 / 日志辅助
	inline bool GetRefBoneComponentTransform(const USkeletalMesh* Mesh, FName BoneName, FTransform& OutTransform)
	{
		if (!Mesh || BoneName.IsNone()) return false;
		const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
		const int32 Bone = Ref.FindBoneIndex(BoneName);
		if (Bone == INDEX_NONE) return false;
		const TArray<FTransform>& RefPose = Ref.GetRefBonePose();
		TArray<FTransform> CS;
		CS.SetNum(RefPose.Num());
		FAnimationRuntime::FillUpComponentSpaceTransforms(Ref, TArrayView<const FTransform>(RefPose.GetData(), RefPose.Num()), CS);
		if (!CS.IsValidIndex(Bone)) return false;
		OutTransform = CS[Bone];
		return true;
	}

	inline const TCHAR* ActionKindName(int32 Kind)
	{
		switch (Kind)
		{
		case 1: return TEXT("pickup");
		case 2: return TEXT("strike");
		case 3: return TEXT("bow");
		case 4: return TEXT("cover");
		default: return TEXT("none");
		}
	}

	// ------------------------------------------------------------------ 运行时实现
	struct FGroomLoaded
	{
		FString Name;
		FString AssetPath;
		FString BindingPath;
		UObject* GroomAsset = nullptr;
		UObject* BindingAsset = nullptr;
	};

	struct FActionAnimRuntime
	{
		int32 Kind = 0;
		FString AnimPath;
		FString SlotName;
		float BlendIn = 0.12f;
		float BlendOut = 0.18f;
		float PlayRate = 1.0f;
		UAnimSequence* Seq = nullptr;
		UAnimMontage* Montage = nullptr;
	};

	struct FLoadedAssets
	{
		USkeletalMesh* SourceMesh = nullptr;
		USkeletalMesh* BodyMesh = nullptr;
		USkeletalMesh* HeadMesh = nullptr;
		UClass* AnimBlueprintClass = nullptr;
		UObject* AnimBlueprintAsset = nullptr;
		TArray<FGroomLoaded> Grooms;
		TMap<FString, UAnimSequence*> Anims;
		TMap<FString, UMaterialInterface*> MaterialBases;
		UObject* MotionAbpAsset = nullptr;
		UClass* MotionAbpClass = nullptr;
		UObject* MotionControlRigAsset = nullptr;
		UClass* MotionControlRigClass = nullptr;
		UAnimationAsset* MotionBlendSpace = nullptr;
		TArray<FActionAnimRuntime> ActionAnims;
	};

	struct FGMSnapshot
	{
		bool bValid = false;
		int32 JournalNum = 0;
		int32 Wood = 0;
		int32 Strikes = 0;
		bool bFireLit = false;
		bool bCarrying = false;
		int32 Delivered = 0;
		bool bHeadCovered = false;
		int32 Prophecy = 0;
		int32 Observe = 0;
		bool bFollowerRevived = false;
	};

	inline FGMSnapshot ReadGameModeSnapshot(UWorld* World)
	{
		FGMSnapshot S;
		if (!World) return S;
		AThreeBodyGameMode* GM = Cast<AThreeBodyGameMode>(World->GetAuthGameMode());
		if (!GM) return S;
		S.bValid = true;
		S.JournalNum = GM->GetJournal().Num();
		S.Wood = GM->GetWoodCount();
		S.Strikes = GM->GetFireStrikeCount();
		S.bFireLit = GM->IsFireLit();
		S.bCarrying = GM->IsCarryingScroll();
		S.Delivered = GM->GetDeliveredScrolls();
		S.bHeadCovered = GM->IsHeadCovered();
		S.Prophecy = GM->GetProphecyStage();
		S.Observe = GM->GetObserveCount();
		S.bFollowerRevived = GM->IsFollowerRevived();
		return S;
	}

	inline void HeroOnAsyncLoadComplete(UThreeBodyHeroAppearance* App);

	struct FHeroImpl : public FGCObject
	{
		AThreeBodyCharacter* Owner = nullptr;
		UWorld* World = nullptr;
		FConfig Config;
		FLoadedAssets Assets;
		TArray<TObjectPtr<UObject>> GCObjects;
		TSharedPtr<FStreamableHandle> LoadHandle;
		FStreamableManager Streamable;

		USceneComponent* VisualRoot = nullptr;
		USkeletalMeshComponent* Source = nullptr;
		USkeletalMeshComponent* Body = nullptr;
		USkeletalMeshComponent* Head = nullptr;
		UProceduralMeshComponent* Cowl = nullptr;
		UProceduralMeshComponent* Scroll = nullptr;
		TArray<USceneComponent*> Grooms;
		UMaterialInstanceDynamic* HairMID = nullptr;
		UMaterialInstanceDynamic* CowlMID = nullptr;
		UMaterialInstanceDynamic* ScrollWrapMID = nullptr;
		UMaterialInstanceDynamic* ScrollStrapMID = nullptr;

		bool bInitialized = false;
		bool bLoadRequested = false;
		bool bLoadDone = false;
		bool bAssetsReady = false;
		bool bVisualBuilt = false;
		bool bDestroyed = false;
		bool bLoggedReadyWait = false;

		float NaturalWalk = 170.0f;
		float NaturalJog = 450.0f;
		float JumpLen = 0.6f;
		float FallLen = 0.8f;
		float LandLen = 0.6f;
		int32 VisualTriCount = 0;
		int32 VisualSectionCount = 0;

		// 运动状态（仅驱动原生单节点序列选择与日志）
		float JumpTime = 0.0f;
		float FallTime = 0.0f;
		float LandTime = 0.0f;
		float AirWeight = 0.0f;
		int32 AirMode = 0; // 0 ground, 1 jump, 2 fall, 3 land
		FString CurrentAnimKey;
		float CurrentAnimRate = 1.0f;
		float AnimSpeed = 0.0f;
		float CrouchAlpha = 0.0f;
		int32 ActionKind = 0;
		float ActionTime = 0.0f;
		float ActionDuration = 0.0f;
		bool bWasAirborne = false;
		bool bGMInit = false;
		FGMSnapshot LastGM;
		FString LastStateKey;
		bool bLastCrouched = false;
		bool bLastCovered = false;
		bool bLastCarrying = false;
		bool bLoggedCrouchState = false;
		bool bLoggedCoverState = false;
		bool bLoggedCarryState = false;

		// 动作驱动（原生 ABP / 单节点 BlendSpace / 旧单节点回退）
		EMotionDriver PendingDriver = EMotionDriver::Legacy;
		EMotionDriver ActiveDriver = EMotionDriver::Legacy;
		bool bBSActive = false;
		float LastBSPhase = 0.0f;
		float MotionDirectionDeg = 0.0f;
		float MotionBlendSpeed = 0.0f;
		bool bHasMotionDirection = false;
		bool bActionSeqActive = false;
		FString ActionSeqKey;
		float ActionSeqRemaining = 0.0f;
		UAnimMontage* ActiveActionMontage = nullptr;
		int32 ActiveActionKind = 0;
		int32 ActionCursor[5] = { 0, 0, 0, 0, 0 };
		float LastActionTriggerSeconds = -1000.0f;
		FString LastMotionKey;

		// 表情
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

		virtual ~FHeroImpl() override = default;

		virtual void AddReferencedObjects(FReferenceCollector& Collector) override
		{
			for (TObjectPtr<UObject>& Obj : GCObjects)
			{
				if (Obj) Collector.AddReferencedObject(Obj);
			}
		}

		virtual FString GetReferencerName() const override
		{
			return TEXT("ThreeBodyHeroNextGC");
		}

		template <typename T>
		T* LoadAsset(const FString& Path)
		{
			if (Path.IsEmpty()) return nullptr;
			T* Obj = LoadObject<T>(nullptr, *NormalizeObjectPath(Path));
			if (Obj) GCObjects.AddUnique(static_cast<UObject*>(Obj));
			return Obj;
		}

		// ---------------------------------------------------------------- 生命周期
		bool Initialize(UThreeBodyHeroAppearance* App, AThreeBodyCharacter* InOwner)
		{
			if (bInitialized) return true;
			Owner = InOwner;
			World = InOwner ? InOwner->GetWorld() : nullptr;
			if (!LoadConfig(Config))
			{
				UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyHeroNext: INIT_FAILED config_invalid"));
				return false;
			}
			bInitialized = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: INIT prefix=%s body=%s head=%s source=%s grooms=%d anims=%d tint=%d async=%d"),
				*Config.ComponentPrefix, *Config.BodyMesh, *Config.HeadMesh, *Config.SourceMesh, Config.Grooms.Num(), Config.Anims.Num(),
				Config.bTintEnabled ? 1 : 0, Config.Perf.bAsyncLoad ? 1 : 0);
			RequestLoad(App);
			return true;
		}

		FString ComponentName(const TCHAR* Suffix) const
		{
			return FString::Printf(TEXT("%s_%s"), *Config.ComponentPrefix, Suffix);
		}

		void RequestLoad(UThreeBodyHeroAppearance* App)
		{
			if (bLoadRequested || !Config.bValid) return;
			bLoadRequested = true;
			const double Start = FPlatformTime::Seconds();
			TArray<FSoftObjectPath> Paths;
			auto AddPath = [&Paths](const FString& Path)
			{
				if (Path.IsEmpty()) return;
				Paths.AddUnique(FSoftObjectPath(NormalizeObjectPath(Path)));
			};
			AddPath(Config.SourceMesh);
			AddPath(Config.BodyMesh);
			AddPath(Config.HeadMesh);
			AddPath(Config.AnimBlueprintAsset);
			for (const FGroomSpec& G : Config.Grooms)
			{
				AddPath(G.AssetPath);
				AddPath(G.BindingPath);
			}
			for (const auto& Pair : Config.Anims)
			{
				AddPath(Pair.Value.Path);
			}
			for (const auto& Pair : Config.MaterialBases)
			{
				AddPath(Pair.Value);
			}
			if (Config.Motion.bLoaded)
			{
				AddPath(Config.Motion.NativeAbp.AssetPath);
				AddPath(Config.Motion.NativeAbp.ClassPath);
				AddPath(Config.Motion.NativeAbp.ControlRigAssetPath);
				AddPath(Config.Motion.NativeAbp.ControlRigClassPath);
				AddPath(Config.Motion.BlendSpace.AssetPath);
				for (const auto& Pair : Config.Motion.ActionCandidates)
				{
					for (const FActionAnimSpec& Spec : Pair.Value)
					{
						AddPath(Spec.AnimPath);
					}
				}
			}
			LoadStartSeconds = Start;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_LOAD_REQUEST async=%d targets=%d config=%s"),
				Config.Perf.bAsyncLoad ? 1 : 0, Paths.Num(), *Config.SourcePath);
			if (Config.Perf.bAsyncLoad)
			{
				TWeakObjectPtr<UThreeBodyHeroAppearance> WeakApp(App);
				LoadHandle = Streamable.RequestAsyncLoad(Paths, [WeakApp]()
				{
					if (WeakApp.IsValid())
					{
						HeroOnAsyncLoadComplete(WeakApp.Get());
					}
				}, 0, false, false, TEXT("ThreeBodyHeroNext"));
			}
			if (!LoadHandle.IsValid())
			{
				// 极端兜底：异步管理器不可用时同步加载，仅发生一次；正常路径不会进入。
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_ASYNC_UNAVAILABLE fallback=sync"));
				OnAsyncLoadComplete(App);
			}
		}

		double LoadStartSeconds = 0.0;

		void OnAsyncLoadComplete(UThreeBodyHeroAppearance* App)
		{
			(void)App;
			if (bDestroyed || bLoadDone) return;
			bLoadDone = true;
			const double ElapsedMs = (FPlatformTime::Seconds() - LoadStartSeconds) * 1000.0;
			Assets = FLoadedAssets();
			USkeletalMesh* SourceMesh = LoadAsset<USkeletalMesh>(Config.SourceMesh);
			if (SourceMesh)
			{
				const FReferenceSkeleton& Ref = SourceMesh->GetRefSkeleton();
				const bool bUsable = Ref.GetRawBoneNum() >= 20 && Ref.FindBoneIndex(FName(TEXT("pelvis"))) != INDEX_NONE
					&& Ref.FindBoneIndex(FName(TEXT("spine_03"))) != INDEX_NONE && Ref.FindBoneIndex(FName(TEXT("hand_l"))) != INDEX_NONE
					&& Ref.FindBoneIndex(FName(TEXT("head"))) != INDEX_NONE;
				if (!bUsable)
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_SOURCE_UNUSABLE primary=%s trying_fallback=%s"), *Config.SourceMesh, *Config.SourceFallbackMesh);
					SourceMesh = nullptr;
				}
			}
			if (!SourceMesh && !Config.SourceFallbackMesh.IsEmpty())
			{
				SourceMesh = LoadAsset<USkeletalMesh>(Config.SourceFallbackMesh);
			}
			Assets.SourceMesh = SourceMesh;
			Assets.BodyMesh = LoadAsset<USkeletalMesh>(Config.BodyMesh);
			Assets.HeadMesh = LoadAsset<USkeletalMesh>(Config.HeadMesh);
			Assets.AnimBlueprintAsset = LoadAsset<UObject>(Config.AnimBlueprintAsset);
			Assets.AnimBlueprintClass = LoadClass<UAnimInstance>(nullptr, *NormalizeObjectPath(Config.AnimBlueprint));
			if (Assets.AnimBlueprintClass) GCObjects.AddUnique(static_cast<UObject*>(Assets.AnimBlueprintClass));

			for (const FGroomSpec& Spec : Config.Grooms)
			{
				FGroomLoaded G;
				G.Name = Spec.Name;
				G.AssetPath = Spec.AssetPath;
				G.BindingPath = Spec.BindingPath;
				G.GroomAsset = LoadAsset<UObject>(Spec.AssetPath);
				G.BindingAsset = LoadAsset<UObject>(Spec.BindingPath);
				if (G.GroomAsset && G.BindingAsset) Assets.Grooms.Add(MoveTemp(G));
				else UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GROOM_MISSING name=%s"), *Spec.Name);
			}
			for (const auto& Pair : Config.Anims)
			{
				UAnimSequence* Seq = LoadAsset<UAnimSequence>(Pair.Value.Path);
				if (Seq)
				{
					Assets.Anims.Add(Pair.Key, Seq);
					UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ANIM_READY key=%s anim=%s length=%.3fs loop=%d"),
						*Pair.Key, *Seq->GetPathName(), Seq->GetPlayLength(), Pair.Value.bLoop ? 1 : 0);
				}
				else
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_ANIM_MISSING key=%s path=%s"), *Pair.Key, *Pair.Value.Path);
				}
			}
			for (const auto& Pair : Config.MaterialBases)
			{
				UMaterialInterface* MI = LoadAsset<UMaterialInterface>(Pair.Value);
				if (MI) Assets.MaterialBases.Add(Pair.Key, MI);
				else UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MI_MISSING key=%s path=%s"), *Pair.Key, *Pair.Value);
			}
			if (Config.Motion.bLoaded)
			{
				Assets.MotionAbpAsset = LoadAsset<UObject>(Config.Motion.NativeAbp.AssetPath);
				if (!Config.Motion.NativeAbp.ClassPath.IsEmpty())
				{
					Assets.MotionAbpClass = LoadClass<UAnimInstance>(nullptr, *NormalizeObjectPath(Config.Motion.NativeAbp.ClassPath));
					if (Assets.MotionAbpClass) GCObjects.AddUnique(static_cast<UObject*>(Assets.MotionAbpClass));
				}
				Assets.MotionControlRigAsset = LoadAsset<UObject>(Config.Motion.NativeAbp.ControlRigAssetPath);
				if (!Config.Motion.NativeAbp.ControlRigClassPath.IsEmpty())
				{
					Assets.MotionControlRigClass = LoadObject<UClass>(nullptr, *NormalizeObjectPath(Config.Motion.NativeAbp.ControlRigClassPath));
					if (Assets.MotionControlRigClass) GCObjects.AddUnique(static_cast<UObject*>(Assets.MotionControlRigClass));
				}
				if (!Config.Motion.BlendSpace.AssetPath.IsEmpty())
				{
					UObject* BsObj = LoadAsset<UObject>(Config.Motion.BlendSpace.AssetPath);
					if (BsObj && BsObj->IsA(UAnimationAsset::StaticClass()))
					{
						Assets.MotionBlendSpace = static_cast<UAnimationAsset*>(BsObj);
					}
					else
					{
						UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MOTION_BS_INVALID path=%s"), *Config.Motion.BlendSpace.AssetPath);
					}
				}
				for (const auto& Pair : Config.Motion.ActionCandidates)
				{
					for (const FActionAnimSpec& Spec : Pair.Value)
					{
						UAnimSequence* Seq = LoadAsset<UAnimSequence>(Spec.AnimPath);
						if (!Seq)
						{
							UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MOTION_ANIM_MISSING kind=%s path=%s"), ActionKindName(Pair.Key), *Spec.AnimPath);
							continue;
						}
						FActionAnimRuntime Runtime;
						Runtime.Kind = Pair.Key;
						Runtime.AnimPath = Spec.AnimPath;
						Runtime.SlotName = Spec.Slot;
						Runtime.BlendIn = Spec.BlendIn;
						Runtime.BlendOut = Spec.BlendOut;
						Runtime.PlayRate = Spec.PlayRate;
						Runtime.Seq = Seq;
						if (!Spec.Slot.IsEmpty())
						{
							UAnimMontage* Montage = UAnimMontage::CreateSlotAnimationAsDynamicMontage(Seq, FName(*Spec.Slot), Spec.BlendIn, Spec.BlendOut, 1.0f, 1);
							if (Montage)
							{
								GCObjects.AddUnique(static_cast<UObject*>(Montage));
								Runtime.Montage = Montage;
							}
							else
							{
								UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MOTION_MONTAGE_FAIL kind=%s anim=%s slot=%s"), ActionKindName(Pair.Key), *Seq->GetPathName(), *Spec.Slot);
							}
						}
						Assets.ActionAnims.Add(MoveTemp(Runtime));
					}
				}
			}

			const bool bBodyOk = Assets.BodyMesh && Assets.BodyMesh->GetRefSkeleton().GetRawBoneNum() >= 50
				&& Assets.BodyMesh->GetRefSkeleton().FindBoneIndex(FName(TEXT("head"))) != INDEX_NONE;
			const bool bHeadOk = Assets.HeadMesh && Assets.HeadMesh->GetRefSkeleton().GetRawBoneNum() >= 50;
			const bool bSourceOk = Assets.SourceMesh != nullptr;
			bAssetsReady = bBodyOk && bHeadOk && bSourceOk && Assets.AnimBlueprintClass != nullptr
				&& Assets.Anims.Contains(TEXT("idle")) && Assets.Anims.Contains(TEXT("walk")) && Assets.Anims.Contains(TEXT("jog"));
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_LOAD_DONE elapsed_ms=%.1f ready=%d source=%s source_bones=%d body=%s body_bones=%d body_lods=%d head=%s head_bones=%d head_lods=%d head_morphs=%d abp=%s grooms=%d/%d anims=%d mi_bases=%d"),
				ElapsedMs, bAssetsReady ? 1 : 0,
				Assets.SourceMesh ? *Assets.SourceMesh->GetPathName() : TEXT("None"), Assets.SourceMesh ? Assets.SourceMesh->GetRefSkeleton().GetRawBoneNum() : 0,
				Assets.BodyMesh ? *Assets.BodyMesh->GetPathName() : TEXT("None"), Assets.BodyMesh ? Assets.BodyMesh->GetRefSkeleton().GetRawBoneNum() : 0, Assets.BodyMesh ? Assets.BodyMesh->GetLODNum() : 0,
				Assets.HeadMesh ? *Assets.HeadMesh->GetPathName() : TEXT("None"), Assets.HeadMesh ? Assets.HeadMesh->GetRefSkeleton().GetRawBoneNum() : 0, Assets.HeadMesh ? Assets.HeadMesh->GetLODNum() : 0,
				Assets.HeadMesh ? Assets.HeadMesh->GetMorphTargets().Num() : 0,
				Assets.AnimBlueprintClass ? *Assets.AnimBlueprintClass->GetPathName() : TEXT("None"),
				Assets.Grooms.Num(), Config.Grooms.Num(), Assets.Anims.Num(), Assets.MaterialBases.Num());
			if (!bAssetsReady)
			{
				UE_LOG(LogThreeBody, Error, TEXT("ThreeBodyHeroNext: HERO_LOAD_ERROR body_ok=%d head_ok=%d source_ok=%d abp_ok=%d"), bBodyOk ? 1 : 0, bHeadOk ? 1 : 0, bSourceOk ? 1 : 0, Assets.AnimBlueprintClass ? 1 : 0);
				return;
			}

			// 解析动作驱动优先级：原生 ABP 状态机 -> 单节点原生 BlendSpace -> 旧单节点六序列回退。
			PendingDriver = EMotionDriver::Legacy;
			ActiveDriver = EMotionDriver::Legacy;
			if (Config.Motion.bLoaded)
			{
				TArray<FString> Order;
				if (Config.Motion.Driver == TEXT("auto")) Order = Config.Motion.Prefer;
				else Order.Add(Config.Motion.Driver);
				for (const FString& Want : Order)
				{
					if (Want == TEXT("native_abp"))
					{
						const bool bAbpOk = Assets.MotionAbpAsset != nullptr && Assets.MotionAbpClass != nullptr;
						const bool bCrConfigured = !Config.Motion.NativeAbp.ControlRigAssetPath.IsEmpty() || !Config.Motion.NativeAbp.ControlRigClassPath.IsEmpty();
						const bool bCrOk = !bCrConfigured || (Assets.MotionControlRigAsset != nullptr && Assets.MotionControlRigClass != nullptr);
						if (bAbpOk && bCrOk)
						{
							PendingDriver = EMotionDriver::NativeAbp;
							break;
						}
						UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MOTION_SKIP driver=native_abp abp=%d/%d cr=%d/%d"),
							Assets.MotionAbpAsset ? 1 : 0, Assets.MotionAbpClass ? 1 : 0, Assets.MotionControlRigAsset ? 1 : 0, Assets.MotionControlRigClass ? 1 : 0);
					}
					else if (Want == TEXT("single_node_blendspace"))
					{
						if (Assets.MotionBlendSpace)
						{
							PendingDriver = EMotionDriver::SingleBlendSpace;
							break;
						}
						UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MOTION_SKIP driver=single_node_blendspace missing_blendspace"));
					}
					else if (Want == TEXT("legacy"))
					{
						PendingDriver = EMotionDriver::Legacy;
						break;
					}
				}
			}
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_MOTION_CALIB pending_driver=%s cfg=%d prefer=%d abp_asset=%d abp_class=%d cr_asset=%d cr_class=%d bs=%d action_seqs=%d"),
				MotionDriverName(PendingDriver), Config.Motion.bLoaded ? 1 : 0, Config.Motion.Prefer.Num(),
				Assets.MotionAbpAsset ? 1 : 0, Assets.MotionAbpClass ? 1 : 0, Assets.MotionControlRigAsset ? 1 : 0,
				Assets.MotionControlRigClass ? 1 : 0, Assets.MotionBlendSpace ? 1 : 0, Assets.ActionAnims.Num());

			// 复用 GuardPass01 已验证的源网格原生单节点播放：不手工采样/混合姿态，不写组件空间姿态。
			NaturalWalk = FMath::Clamp(Config.Anim.WalkFallback, Config.Anim.NaturalMin, Config.Anim.NaturalMax);
			NaturalJog = FMath::Clamp(Config.Anim.JogFallback, Config.Anim.NaturalMin, Config.Anim.NaturalMax);
			if (UAnimSequence* JumpSeq = Assets.Anims.FindRef(FString(TEXT("jump")))) JumpLen = FMath::Max(0.05f, JumpSeq->GetPlayLength());
			if (UAnimSequence* FallSeq = Assets.Anims.FindRef(FString(TEXT("fall")))) FallLen = FMath::Max(0.05f, FallSeq->GetPlayLength());
			if (UAnimSequence* LandSeq = Assets.Anims.FindRef(FString(TEXT("land")))) LandLen = FMath::Max(0.05f, LandSeq->GetPlayLength());
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_CALIB walk_natural_cm_s=%.1f jog_natural_cm_s=%.1f jump_len=%.2fs fall_len=%.2fs land_len=%.2fs mode=fallback_native"),
				NaturalWalk, NaturalJog, JumpLen, FallLen, LandLen);
			// 组件装配与 RenderTarget 调色留到下一次角色 Tick 中执行，避免在加载回调内重入渲染资源。
		}

		// ---------------------------------------------------------------- 材质
		inline bool TrySetScalar(UMaterialInstanceDynamic* MID, FName Name, float Value)
		{
			if (!MID || Name.IsNone()) return false;
			const FHashedMaterialParameterInfo Info(Name);
			float Old = 0.0f;
			if (!MID->GetScalarParameterValue(Info, Old)) return false;
			MID->SetScalarParameterValue(Name, Value);
			return true;
		}

		inline bool TrySetVector(UMaterialInstanceDynamic* MID, FName Name, const FLinearColor& Value)
		{
			if (!MID || Name.IsNone()) return false;
			const FHashedMaterialParameterInfo Info(Name);
			FLinearColor Old = FLinearColor::White;
			if (!MID->GetVectorParameterValue(Info, Old)) return false;
			MID->SetVectorParameterValue(Name, Value);
			return true;
		}

		UTextureRenderTarget2D* MakeTintedBaseColor(UThreeBodyHeroAppearance* App, UTexture* SrcTex, const FLinearColor& Tint, int32 Res, const TCHAR* Label)
		{
			if (!App || !SrcTex || !World || !FApp::CanEverRender()) return nullptr;
			FTextureResource* SrcRes = SrcTex->GetResource();
			if (!SrcRes) return nullptr;
			const int32 Size = FMath::Clamp(Res, 64, FMath::Clamp(Config.Perf.MaxTintResolution, 64, 2048));
			UTextureRenderTarget2D* RT = NewObject<UTextureRenderTarget2D>(App);
			if (!RT) return nullptr;
			RT->RenderTargetFormat = RTF_RGBA8_SRGB;
			RT->ClearColor = FLinearColor::Black;
			RT->bAutoGenerateMips = false;
			RT->InitAutoFormat(Size, Size);
			RT->UpdateResourceImmediate(true);
			FTextureRenderTargetResource* RTRes = RT->GameThread_GetRenderTargetResource();
			if (!RTRes)
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_TINT_FAIL label=%s reason=rt_resource"), Label);
				return nullptr;
			}
			FCanvas Canvas(RTRes, nullptr, World, World->GetFeatureLevel());
			FCanvasTileItem Tile(FVector2D(0.0f, 0.0f), SrcRes, FVector2D(Size, Size), FVector2D(0.0f, 0.0f), FVector2D(1.0f, 1.0f), Tint);
			Tile.BlendMode = SE_BLEND_Opaque;
			Canvas.DrawItem(Tile);
			Canvas.Flush_GameThread();
			GCObjects.AddUnique(static_cast<UObject*>(RT));
			return RT;
		}

		UMaterialInstanceDynamic* CreateVariantMID(UThreeBodyHeroAppearance* App, const FString& BaseKey, const FLinearColor* Tint, int32 Res, const TCHAR* Label, bool bAllowTint)
		{
			UMaterialInterface** FoundBase = Assets.MaterialBases.Find(BaseKey);
			UMaterialInterface* Base = FoundBase ? *FoundBase : nullptr;
			if (!Base)
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MAT_MISSING base=%s label=%s"), *BaseKey, Label);
				return nullptr;
			}
			if (!App) return nullptr;
			UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Base, App);
			if (!MID) return nullptr;
			GCObjects.AddUnique(static_cast<UObject*>(MID));
			App->MaterialInstances.AddUnique(MID);
			if (bAllowTint && Config.bTintEnabled && Tint)
			{
				UTexture* SrcTex = nullptr;
				const FHashedMaterialParameterInfo BaseInfo(FName(TEXT("B")));
				if (MID->GetTextureParameterValue(BaseInfo, SrcTex) && SrcTex)
				{
					if (UTextureRenderTarget2D* RT = MakeTintedBaseColor(App, SrcTex, *Tint, Res, Label))
					{
						MID->SetTextureParameterValue(FName(TEXT("B")), RT);
						UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_TINT label=%s base=%s res=%d color=(%.2f,%.2f,%.2f) src=%s"),
							Label, *Base->GetName(), FMath::Clamp(Res, 64, Config.Perf.MaxTintResolution), Tint->R, Tint->G, Tint->B, *SrcTex->GetName());
						return MID;
					}
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_TINT_FALLBACK label=%s base=%s reason=rt_unavailable"), Label, *Base->GetName());
				}
				else
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_TINT_FALLBACK label=%s base=%s reason=basecolor_param_B_missing"), Label, *Base->GetName());
				}
			}
			return MID;
		}

		inline int32 FindMaterialSlot(const USkeletalMesh* Mesh, const FString& Needle) const
		{
			if (!Mesh) return INDEX_NONE;
			const TArray<FSkeletalMaterial>& Mats = Mesh->GetMaterials();
			for (int32 I = 0; I < Mats.Num(); ++I)
			{
				const FString MatName = Mats[I].MaterialInterface ? Mats[I].MaterialInterface->GetName() : FString();
				const FString SlotName = Mats[I].MaterialSlotName.ToString();
				if (MatName.Contains(Needle, ESearchCase::IgnoreCase) || SlotName.Contains(Needle, ESearchCase::IgnoreCase))
				{
					return I;
				}
			}
			return INDEX_NONE;
		}

		void SetupBodyMaterials(UThreeBodyHeroAppearance* App)
		{
			if (!Body || !Assets.BodyMesh || !App) return;
			for (const FBodySlotSpec& Spec : Config.BodySlots)
			{
				const int32 Slot = FindMaterialSlot(Assets.BodyMesh, Spec.Slot);
				if (Slot == INDEX_NONE)
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MAT_SKIP target=Body slot=%s reason=not_found"), *Spec.Slot);
					continue;
				}
				const FLinearColor Tint = Spec.Tint;
				if (UMaterialInstanceDynamic* MID = CreateVariantMID(App, Spec.Base, &Tint, Spec.Resolution, *Spec.Label, true))
				{
					Body->SetMaterial(Slot, MID);
					UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_MAT target=Body slot=%s index=%d mid=%s base=%s"), *Spec.Slot, Slot, *MID->GetName(), *Spec.Base);
				}
			}
			for (const FHiddenSlotSpec& Hide : Config.HiddenBodySlots)
			{
				const int32 Slot = FindMaterialSlot(Assets.BodyMesh, Hide.Slot);
				if (Slot == INDEX_NONE)
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_HIDDEN_SLOT_MISS label=%s slot=%s"), *Hide.Label, *Hide.Slot);
					continue;
				}
				const FSkeletalMeshLODInfo* LODInfo = Assets.BodyMesh->GetLODInfo(0);
				if (LODInfo && LODInfo->LODMaterialMap.Num() > 0)
				{
					for (int32 S = 0; S < LODInfo->LODMaterialMap.Num(); ++S)
					{
						const int32 Mapped = LODInfo->LODMaterialMap[S];
						if (Mapped == INDEX_NONE || Mapped == Slot)
						{
							Body->ShowMaterialSection(Slot, S, false, 0);
						}
					}
				}
				else
				{
					Body->ShowMaterialSection(Slot, 0, false, 0);
				}
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_HIDDEN_SLOT target=Body label=%s index=%d hidden=1"), *Hide.Label, Slot);
			}
		}

		void SetupHeadAndHairMaterials(UThreeBodyHeroAppearance* App)
		{
			if (!Head || !Assets.HeadMesh || !App) return;
			for (const FHeadSlotSpec& Spec : Config.HeadSlots)
			{
				const int32 Slot = FindMaterialSlot(Assets.HeadMesh, Spec.Slot);
				if (Slot == INDEX_NONE)
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MAT_SKIP target=Head slot=%s reason=not_found"), *Spec.Slot);
					continue;
				}
				UMaterialInstanceDynamic* MID = CreateVariantMID(App, Spec.Base, nullptr, 64, *Spec.Label, false);
				if (!MID) continue;
				int32 AppliedS = 0;
				for (const FParamScalar& P : Spec.Scalars)
				{
					if (TrySetScalar(MID, P.Name, P.Value)) ++AppliedS;
				}
				int32 AppliedV = 0;
				for (const FParamVector& P : Spec.Vectors)
				{
					if (TrySetVector(MID, P.Name, P.Value)) ++AppliedV;
				}
				Head->SetMaterial(Slot, MID);
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_MAT target=Head slot=%s index=%d mid=%s base=%s scalars=%d/%d vectors=%d/%d"),
					*Spec.Slot, Slot, *MID->GetName(), *Spec.Base, AppliedS, Spec.Scalars.Num(), AppliedV, Spec.Vectors.Num());
			}
			if (!Config.HairMat.Base.IsEmpty())
			{
				HairMID = CreateVariantMID(App, Config.HairMat.Base, nullptr, 64, TEXT("Hair"), false);
				if (HairMID)
				{
					int32 AppliedS = 0;
					for (const FParamScalar& P : Config.HairMat.Scalars)
					{
						if (TrySetScalar(HairMID, P.Name, P.Value)) ++AppliedS;
					}
					int32 AppliedV = 0;
					for (const FParamVector& P : Config.HairMat.Vectors)
					{
						if (TrySetVector(HairMID, P.Name, P.Value)) ++AppliedV;
					}
					int32 Assigned = 0;
					for (USceneComponent* G : Grooms)
					{
						UPrimitiveComponent* GPrim = Cast<UPrimitiveComponent>(G);
						if (!GPrim) continue;
						const int32 NumMats = FMath::Max(1, GPrim->GetNumMaterials());
						for (int32 M = 0; M < NumMats; ++M)
						{
							GPrim->SetMaterial(M, HairMID);
							++Assigned;
						}
					}
					UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_MAT target=Hair mid=%s base=%s scalars=%d/%d vectors=%d/%d slots=%d"),
						*HairMID->GetName(), *Config.HairMat.Base, AppliedS, Config.HairMat.Scalars.Num(), AppliedV, Config.HairMat.Vectors.Num(), Assigned);
				}
			}
		}

		// ---------------------------------------------------------------- 配件（兜帽 / 皮卷）
		struct FMeshSection
		{
			TArray<FVector> Verts;
			TArray<int32> Tris;
			TArray<FVector> Hints;
			TArray<FVector2D> UVs;
		};

		static void AddTriOriented(FMeshSection& S, int32 A, int32 B, int32 C, const FVector& Outward)
		{
			if (A == B || B == C || A == C) return;
			const FVector P0 = S.Verts[A];
			const FVector Front = FVector::CrossProduct(S.Verts[C] - P0, S.Verts[B] - P0);
			if (Front.SizeSquared() < 1.0e-10f) return;
			if (FVector::DotProduct(Front, Outward) < 0.0f) Swap(B, C);
			S.Tris.Add(A); S.Tris.Add(B); S.Tris.Add(C);
		}

		static void AddQuadOriented(FMeshSection& S, int32 A, int32 B, int32 C, int32 D, const FVector& Outward)
		{
			AddTriOriented(S, A, B, C, Outward);
			AddTriOriented(S, A, C, D, Outward);
		}

		static void AddCylinderSection(FMeshSection& S, const FVector& P0, const FVector& P1, float R0, float R1, int32 Sides, float UOffset = 0.0f)
		{
			FVector Axis = P1 - P0;
			if (!Axis.Normalize()) return;
			const FVector Ref = FMath::Abs(Axis.Z) < 0.9f ? FVector::UpVector : FVector::RightVector;
			FVector U = FVector::CrossProduct(Axis, Ref);
			if (!U.Normalize()) U = FVector::ForwardVector;
			const FVector V = FVector::CrossProduct(Axis, U).GetSafeNormal();
			const int32 Base = S.Verts.Num();
			for (int32 J = 0; J <= Sides; ++J)
			{
				const float A = (2.0f * UE_PI) * static_cast<float>(J) / static_cast<float>(Sides);
				const FVector Radial = U * FMath::Cos(A) + V * FMath::Sin(A);
				const float Uv = static_cast<float>(J) / static_cast<float>(Sides);
				S.Verts.Add(P0 + Radial * R0);
				S.UVs.Add(FVector2D(UOffset + Uv, 0.0f));
				S.Hints.Add(Radial);
				S.Verts.Add(P1 + Radial * R1);
				S.UVs.Add(FVector2D(UOffset + Uv, 1.0f));
				S.Hints.Add(Radial);
			}
			for (int32 J = 0; J < Sides; ++J)
			{
				const int32 A = Base + J * 2;
				const int32 Bv = A + 1;
				const int32 C = A + 3;
				const int32 D = A + 2;
				const FVector H = (S.Hints[A] + S.Hints[Bv] + S.Hints[C] + S.Hints[D]).GetSafeNormal();
				AddQuadOriented(S, A, Bv, C, D, H);
			}
			const int32 Cap0 = S.Verts.Num();
			S.Verts.Add(P0); S.UVs.Add(FVector2D(UOffset + 0.5f, 0.5f)); S.Hints.Add(-Axis);
			for (int32 J = 0; J < Sides; ++J)
			{
				const int32 A = Base + J * 2;
				const int32 Bv = Base + ((J + 1) % Sides) * 2;
				AddTriOriented(S, Cap0, A, Bv, -Axis);
			}
			const int32 Cap1 = S.Verts.Num();
			S.Verts.Add(P1); S.UVs.Add(FVector2D(UOffset + 0.5f, 0.5f)); S.Hints.Add(Axis);
			for (int32 J = 0; J < Sides; ++J)
			{
				const int32 A = Base + J * 2 + 1;
				const int32 Bv = Base + ((J + 1) % Sides) * 2 + 1;
				AddTriOriented(S, Cap1, A, Bv, Axis);
			}
		}

		static int32 CountMeshTriangles(const USkeletalMesh* Mesh)
		{
			if (!Mesh) return 0;
			const FSkeletalMeshRenderData* RD = Mesh->GetResourceForRendering();
			if (!RD || RD->LODRenderData.Num() <= 0) return 0;
			int32 Tris = 0;
			for (const FSkelMeshRenderSection& Sec : RD->LODRenderData[0].RenderSections)
			{
				Tris += static_cast<int32>(Sec.NumTriangles);
			}
			return Tris;
		}

		static void FinalizeSectionMesh(const FMeshSection& S, TArray<FVector>& OutVerts, TArray<int32>& OutTris, TArray<FVector>& OutNormals,
			TArray<FVector2D>& OutUVs, TArray<FLinearColor>& OutColors, TArray<FProcMeshTangent>& OutTangents, int32& InOutTris)
		{
			OutVerts = S.Verts;
			OutTris = S.Tris;
			OutUVs = S.UVs;
			OutNormals.Init(FVector::ZeroVector, OutVerts.Num());
			for (int32 I = 0; I + 2 < OutTris.Num(); I += 3)
			{
				const int32 A = OutTris[I], B = OutTris[I + 1], C = OutTris[I + 2];
				const FVector N = FVector::CrossProduct(OutVerts[C] - OutVerts[A], OutVerts[B] - OutVerts[A]);
				OutNormals[A] += N; OutNormals[B] += N; OutNormals[C] += N;
			}
			for (FVector& N : OutNormals)
			{
				if (!N.Normalize()) N = FVector::UpVector;
			}
			OutColors.Init(FLinearColor::White, OutVerts.Num());
			OutTangents.Init(FProcMeshTangent(1.0f, 0.0f, 0.0f), OutVerts.Num());
			InOutTris += OutTris.Num() / 3;
		}

		void CommitSection(UProceduralMeshComponent* Comp, int32 SectionIdx, const FMeshSection& S, UMaterialInterface* Mat)
		{
			if (!Comp || S.Verts.Num() < 3 || S.Tris.Num() < 3) return;
			TArray<FVector> Verts, Normals;
			TArray<int32> Tris;
			TArray<FVector2D> UVs;
			TArray<FLinearColor> Colors;
			TArray<FProcMeshTangent> Tangents;
			FinalizeSectionMesh(S, Verts, Tris, Normals, UVs, Colors, Tangents, VisualTriCount);
			Comp->CreateMeshSection_LinearColor(SectionIdx, Verts, Tris, Normals, UVs, Colors, Tangents, false, false);
			if (Mat) Comp->SetMaterial(SectionIdx, Mat);
			++VisualSectionCount;
		}

		UProceduralMeshComponent* MakeAccessoryComponent(const FString& Name, USceneComponent* Parent, FName SocketName, bool bCastShadow)
		{
			if (!Owner || !Parent) return nullptr;
			UProceduralMeshComponent* C = NewObject<UProceduralMeshComponent>(Owner, FName(*Name));
			if (!C) return nullptr;
			C->SetMobility(EComponentMobility::Movable);
			C->SetupAttachment(Parent, SocketName);
			C->bUseAsyncCooking = false;
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetGenerateOverlapEvents(false);
			C->SetSimulatePhysics(false);
			C->SetEnableGravity(false);
			C->SetCanEverAffectNavigation(false);
			C->SetCastShadow(bCastShadow);
			C->SetReceivesDecals(false);
			C->RegisterComponent();
			C->AttachToComponent(Parent, FAttachmentTransformRules::KeepRelativeTransform, SocketName);
			AppOwnedAdd(C);
			return C;
		}

		TArray<UActorComponent*> PendingOwned; // 仅用于构建期临时收集，Build 结束写入 App->OwnedVisuals
		void AppOwnedAdd(UActorComponent* Comp) { if (Comp) PendingOwned.Add(Comp); }

		void BuildAccessories(UThreeBodyHeroAppearance* App)
		{
			if (!App || !Body || !Head || !Owner) return;
			const FLinearColor CowlTint = Config.CowlMat.Tint;
			CowlMID = CreateVariantMID(App, Config.CowlMat.Base, &CowlTint, Config.CowlMat.Resolution, TEXT("Cowl"), true);
			const FLinearColor WrapTint = Config.ScrollWrapMat.Tint;
			ScrollWrapMID = CreateVariantMID(App, Config.ScrollWrapMat.Base, &WrapTint, Config.ScrollWrapMat.Resolution, TEXT("ScrollWrap"), true);
			const FLinearColor StrapTint = Config.ScrollStrapMat.Tint;
			ScrollStrapMID = CreateVariantMID(App, Config.ScrollStrapMat.Base, &StrapTint, Config.ScrollStrapMat.Resolution, TEXT("ScrollStrap"), true);

			// 兜帽：围绕头部的后侧/顶部斗篷壳，正面留脸；外层+内衬双面壳。
			Cowl = MakeAccessoryComponent(ComponentName(TEXT("Cowl")), Head, FName(TEXT("head")), Config.bCowlCastShadow);
			if (Cowl)
			{
				const int32 Cols = 13, Rows = 8;
				const float Radius[Rows] = { 4.2f, 10.5f, 14.5f, 16.0f, 17.0f, 21.0f, 25.5f, 28.0f };
				const float Zs[Rows] = { 35.0f, 31.0f, 22.0f, 10.0f, -3.0f, -12.0f, -21.0f, -28.0f };
				const float RyMul[Rows] = { 1.0f, 1.08f, 1.08f, 1.06f, 1.08f, 1.08f, 1.04f, 1.0f };
				FMeshSection OuterSec, InnerSec;
				auto BuildShell = [&](FMeshSection& S, float Offset, bool bReverse)
				{
					const int32 Base = S.Verts.Num();
					TArray<FVector> NormalsHint;
					NormalsHint.Reserve(Cols * Rows);
					for (int32 R = 0; R < Rows; ++R)
					{
						const float V = static_cast<float>(R) / static_cast<float>(Rows - 1);
						const float GapDeg = FMath::Lerp(10.0f, 62.0f, Smooth01((V - 0.12f) / 0.48f));
						const float StartDeg = 90.0f + GapDeg;
						const float EndDeg = 90.0f + 360.0f - GapDeg;
						for (int32 C = 0; C < Cols; ++C)
						{
							const float U = static_cast<float>(C) / static_cast<float>(Cols - 1);
							const float Theta = FMath::DegreesToRadians(FMath::Lerp(StartDeg, EndDeg, U));
							const float Rx = Radius[R] + Offset;
							const float Ry = Radius[R] * RyMul[R] + Offset;
							const FVector P(FMath::Cos(Theta) * Rx, FMath::Sin(Theta) * Ry, Zs[R]);
							S.Verts.Add(P);
							S.UVs.Add(FVector2D(U * 2.0f, V * 2.0f));
							NormalsHint.Add(FVector(FMath::Cos(Theta), FMath::Sin(Theta), 0.25f).GetSafeNormal());
							S.Hints.Add(NormalsHint.Last());
						}
					}
					for (int32 R = 0; R + 1 < Rows; ++R)
					{
						for (int32 C = 0; C + 1 < Cols; ++C)
						{
							const int32 A = Base + R * Cols + C;
							const int32 Bv = A + 1;
							const int32 D = A + Cols;
							const int32 Cc = D + 1;
							const FVector H = (S.Hints[A] + S.Hints[Bv] + S.Hints[Cc] + S.Hints[D]).GetSafeNormal();
							if (bReverse) AddQuadOriented(S, A, D, Cc, Bv, -H);
							else AddQuadOriented(S, A, Bv, Cc, D, H);
						}
					}
				};
				BuildShell(OuterSec, 0.0f, false);
				BuildShell(InnerSec, -0.35f, true);
				CommitSection(Cowl, 0, OuterSec, CowlMID);
				CommitSection(Cowl, 1, InnerSec, CowlMID);
				// 以 build 时头骨参考位置为锚，放到头部骨上；之后随头部/身体动画运动。
				FTransform HeadRef = FTransform::Identity;
				const bool bHeadRefOk = GetRefBoneComponentTransform(Assets.HeadMesh, FName(TEXT("head")), HeadRef);
				const FVector PivotComp = (bHeadRefOk ? HeadRef.GetLocation() : FVector::ZeroVector) + Config.CowlPivotOffset;
				const FVector WorldLoc = Head->GetComponentTransform().TransformPosition(PivotComp);
				Cowl->SetWorldLocationAndRotation(WorldLoc, Head->GetComponentRotation(), false, nullptr, ETeleportType::TeleportPhysics);
				Cowl->SetVisibility(false, true);
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ACCESSORY name=Cowl sections=%d tris=%d parent=%s socket=head"),
					Cowl->GetNumSections(), VisualTriCount, *Head->GetName());
			}

			// 背负皮卷：斜跨后腰/肩背的卷体 + 两道束带；仅 bCarryingScroll 时显示。
			Scroll = MakeAccessoryComponent(ComponentName(TEXT("Scroll")), Body, FName(TEXT("spine_04")), Config.bScrollCastShadow);
			if (Scroll)
			{
				FMeshSection WrapSec, StrapSec;
				const FVector P0(-20.0f, -2.0f, 18.0f);
				const FVector P1(20.0f, -2.0f, -14.0f);
				const FVector Dir = (P1 - P0).GetSafeNormal();
				AddCylinderSection(WrapSec, P0, P1, 4.6f, 4.6f, 10);
				AddCylinderSection(StrapSec, P0 + Dir * 12.0f - Dir * 1.6f, P0 + Dir * 12.0f + Dir * 1.6f, 4.95f, 4.95f, 10);
				AddCylinderSection(StrapSec, P0 + Dir * 28.0f - Dir * 1.6f, P0 + Dir * 28.0f + Dir * 1.6f, 4.95f, 4.95f, 10);
				CommitSection(Scroll, 0, WrapSec, ScrollWrapMID);
				CommitSection(Scroll, 1, StrapSec, ScrollStrapMID);
				FTransform SpineRef = FTransform::Identity;
				const bool bSpineRefOk = GetRefBoneComponentTransform(Assets.BodyMesh, FName(TEXT("spine_04")), SpineRef);
				const FVector PivotComp = (bSpineRefOk ? SpineRef.GetLocation() : FVector::ZeroVector) + Config.ScrollPivotOffset;
				const FVector WorldLoc = Body->GetComponentTransform().TransformPosition(PivotComp);
				Scroll->SetWorldLocationAndRotation(WorldLoc, Body->GetComponentRotation(), false, nullptr, ETeleportType::TeleportPhysics);
				Scroll->SetVisibility(false, true);
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ACCESSORY name=Scroll sections=%d tris=%d parent=%s socket=spine_04"),
					Scroll->GetNumSections(), VisualTriCount, *Body->GetName());
			}
		}

		// ---------------------------------------------------------------- 组装
		static UClass* FindGroomComponentClass()
		{
			UClass* Cls = FindObject<UClass>(nullptr, TEXT("/Script/HairStrandsCore.GroomComponent"));
			if (!Cls) Cls = LoadObject<UClass>(nullptr, TEXT("/Script/HairStrandsCore.GroomComponent"));
			return Cls;
		}

		int32 ApplyForcedLod(USkeletalMeshComponent* Comp, int32 Requested, const TCHAR* Label)
		{
			if (!Comp) return 0;
			const int32 NumLods = FMath::Max(1, Comp->GetNumLODs());
			int32 Applied = 0;
			if (Requested > 0)
			{
				Applied = FMath::Clamp(Requested, 1, NumLods);
				Comp->SetForcedLOD(Applied);
			}
			else
			{
				Comp->SetForcedLOD(0);
			}
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_LOD comp=%s lods=%d requested=%d applied=%d"), Label, NumLods, Requested, Applied);
			return Applied;
		}

		static FName FindMorphName(USkeletalMesh* Mesh, const FString& Suffix)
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

		void ResolveMorphs()
		{
			bMorphResolved = false;
			if (!Head || !Assets.HeadMesh) return;
			MorphBlinkL = FindMorphName(Assets.HeadMesh, TEXT("EyeBlinkLeft"));
			MorphBlinkR = FindMorphName(Assets.HeadMesh, TEXT("EyeBlinkRight"));
			MorphBrowL = FindMorphName(Assets.HeadMesh, TEXT("BrowDownLeft"));
			MorphBrowR = FindMorphName(Assets.HeadMesh, TEXT("BrowDownRight"));
			MorphSquintL = FindMorphName(Assets.HeadMesh, TEXT("EyeSquintLeft"));
			MorphSquintR = FindMorphName(Assets.HeadMesh, TEXT("EyeSquintRight"));
			MorphMouthL = FindMorphName(Assets.HeadMesh, TEXT("MouthPressLeft"));
			MorphMouthR = FindMorphName(Assets.HeadMesh, TEXT("MouthPressRight"));
			int32 Resolved = 0;
			for (FName N : { MorphBlinkL, MorphBlinkR, MorphBrowL, MorphBrowR, MorphSquintL, MorphSquintR, MorphMouthL, MorphMouthR })
			{
				if (N != NAME_None) ++Resolved;
			}
			bMorphResolved = Resolved > 0;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_EXPR_SETUP resolved=%d/8 head_morphs=%d"), Resolved, Assets.HeadMesh->GetMorphTargets().Num());
		}

		// ---------------------------------------------------------------- 动作驱动（原生 ABP / 原生 BlendSpace / 序列）
		void UpdateMotionInputs(float Dt)
		{
			if (!Owner) return;
			const FVector Vel = Owner->GetVelocity();
			const FVector Local = Owner->GetActorRotation().UnrotateVector(Vel);
			const float Speed2D = FMath::Clamp(static_cast<float>(FMath::Sqrt(Local.X * Local.X + Local.Y * Local.Y)), 0.0f, 2000.0f);
			const float RateS = Config.Motion.BlendSpace.SpeedDampRate;
			const float RateD = Config.Motion.BlendSpace.DirectionDampRate;
			MotionBlendSpeed = Damp(MotionBlendSpeed, Speed2D, Dt, RateS);
			if (Speed2D > 8.0f)
			{
				const float TargetDir = FMath::RadiansToDegrees(FMath::Atan2(static_cast<float>(Local.Y), static_cast<float>(Local.X)));
				if (!bHasMotionDirection)
				{
					bHasMotionDirection = true;
					MotionDirectionDeg = WrapDeg180(TargetDir);
				}
				else
				{
					const float Delta = WrapDeg180(TargetDir - MotionDirectionDeg);
					const float Alpha = 1.0f - FMath::Exp(-FMath::Max(0.0f, RateD) * FMath::Max(0.0f, Dt));
					MotionDirectionDeg = WrapDeg180(MotionDirectionDeg + Delta * Alpha);
				}
			}
		}

		bool PlayBlendSpaceAsset(bool bRestorePhase, bool bLog)
		{
			if (!Source || !Assets.MotionBlendSpace || bDestroyed) return false;
			if (bBSActive) return true;
			Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Source->PlayAnimation(Assets.MotionBlendSpace, true);
			CurrentAnimKey = TEXT("bs");
			CurrentAnimRate = 1.0f;
			bBSActive = true;
			const float Phase = FMath::Clamp(LastBSPhase, 0.0f, 0.999f);
			if (bRestorePhase)
			{
				if (UAnimSingleNodeInstance* SN = Source->GetSingleNodeInstance())
				{
					SN->SetPosition(Phase, false);
				}
			}
			if (bLog)
			{
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ANIM key=bs driver=single_node_blendspace anim=%s loop=1 rate=1.00 length=0.00 phase=%.3f"),
					*Assets.MotionBlendSpace->GetPathName(), bRestorePhase ? Phase : 0.0f);
			}
			return true;
		}

		void PushBlendSpaceInput()
		{
			if (!Source || !bBSActive) return;
			UAnimSingleNodeInstance* SN = Source->GetSingleNodeInstance();
			if (!SN) return;
			const float Dir = FMath::Clamp(MotionDirectionDeg, Config.Motion.BlendSpace.DirectionMin, Config.Motion.BlendSpace.DirectionMax);
			const float Spd = FMath::Clamp(MotionBlendSpeed, Config.Motion.BlendSpace.SpeedMin, Config.Motion.BlendSpace.SpeedMax);
			FVector BlendInput(0.0, 0.0, 0.0);
			BlendInput[Config.Motion.BlendSpace.DirectionAxis] = static_cast<double>(Dir);
			BlendInput[Config.Motion.BlendSpace.SpeedAxis] = static_cast<double>(Spd);
			SN->SetBlendSpacePosition(BlendInput);
			float Rate = 1.0f;
			if (MotionBlendSpeed > Config.Motion.BlendSpace.SpeedMax && Config.Motion.BlendSpace.SpeedMax > 1.0f)
			{
				Rate = FMath::Clamp(MotionBlendSpeed / Config.Motion.BlendSpace.SpeedMax, 1.0f, 1.5f);
			}
			if (!FMath::IsNearlyEqual(CurrentAnimRate, Rate, 0.005f))
			{
				CurrentAnimRate = Rate;
				SN->SetPlayRate(Rate);
			}
			LastBSPhase = FMath::Clamp(SN->GetCurrentTime(), 0.0f, 0.999f);
		}

		float ComputeOverdriveRate() const
		{
			const float MaxSpd = Config.Motion.BlendSpace.SpeedMax;
			if (MaxSpd <= 1.0f || MotionBlendSpeed <= MaxSpd) return 1.0f;
			return FMath::Clamp(MotionBlendSpeed / MaxSpd, 1.0f, 1.5f);
		}

		FActionAnimRuntime* SelectActionRuntime(int32 Kind, int32& OutIndex, int32& OutTotal)
		{
			OutIndex = INDEX_NONE;
			OutTotal = 0;
			if (Kind <= 0) return nullptr;
			for (const FActionAnimRuntime& R : Assets.ActionAnims)
			{
				if (R.Kind == Kind && R.Seq) ++OutTotal;
			}
			if (OutTotal <= 0) return nullptr;
			const int32 Cursor = (Kind >= 0 && Kind < 5) ? ActionCursor[Kind] : 0;
			const int32 Want = ((Cursor % OutTotal) + OutTotal) % OutTotal;
			if (Kind >= 0 && Kind < 5) ActionCursor[Kind] = Want + 1;
			int32 Seen = 0;
			for (FActionAnimRuntime& R : Assets.ActionAnims)
			{
				if (R.Kind == Kind && R.Seq)
				{
					if (Seen == Want)
					{
						OutIndex = Seen;
						return &R;
					}
					++Seen;
				}
			}
			return nullptr;
		}

		void TriggerActionAnim(int32 Kind, const FString& Why, float Duration, bool bAirborne, bool bRepeat, float TimeSeconds)
		{
			if (Kind <= 0 || bDestroyed || ActiveDriver == EMotionDriver::Legacy) return;
			int32 CandIndex = INDEX_NONE;
			int32 CandTotal = 0;
			FActionAnimRuntime* R = SelectActionRuntime(Kind, CandIndex, CandTotal);
			if (!R || !Source) return;
			const float Rate = FMath::Clamp(R->PlayRate, 0.25f, 2.0f);
			const bool bRapid = bRepeat || (LastActionTriggerSeconds >= 0.0f && (TimeSeconds - LastActionTriggerSeconds) < FMath::Max(0.15f, Duration * 0.9f));
			if (ActiveDriver == EMotionDriver::NativeAbp && R->Montage)
			{
				if (UAnimInstance* Anim = Source->GetAnimInstance())
				{
					if (ActiveActionMontage && Anim->Montage_IsPlaying(ActiveActionMontage))
					{
						Anim->Montage_Stop(FMath::Clamp(R->BlendOut, 0.02f, 0.5f), ActiveActionMontage);
					}
					const float Len = Anim->Montage_Play(R->Montage, Rate);
					if (Len > 0.0f)
					{
						ActiveActionMontage = R->Montage;
						ActiveActionKind = Kind;
						LastActionTriggerSeconds = TimeSeconds;
						UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ACTION_ANIM driver=native_abp kind=%s why=%s cand=%d/%d anim=%s slot=%s blend_in=%.2f blend_out=%.2f play_rate=%.2f repeat=%d rapid=%d montage_len=%.3f state_dur=%.2f"),
							ActionKindName(Kind), *Why, CandIndex + 1, CandTotal, *R->AnimPath, *R->SlotName, R->BlendIn, R->BlendOut, Rate,
							bRepeat ? 1 : 0, bRapid ? 1 : 0, Len, Duration);
						return;
					}
				}
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_ACTION_ANIM_FAIL driver=native_abp kind=%s anim=%s reason=montage_unavailable"), ActionKindName(Kind), *R->AnimPath);
			}
			if (ActiveDriver == EMotionDriver::SingleBlendSpace && !bAirborne)
			{
				if (bBSActive)
				{
					if (UAnimSingleNodeInstance* SN = Source->GetSingleNodeInstance())
					{
						LastBSPhase = FMath::Clamp(SN->GetCurrentTime(), 0.0f, 0.999f);
					}
				}
				bBSActive = false;
				Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
				Source->PlayAnimation(R->Seq, false);
				Source->SetPlayRate(Rate);
				CurrentAnimKey = FString::Printf(TEXT("action_%s"), ActionKindName(Kind));
				CurrentAnimRate = Rate;
				bActionSeqActive = true;
				ActionSeqKey = CurrentAnimKey;
				ActionSeqRemaining = FMath::Max(0.05f, R->Seq->GetPlayLength() / Rate);
				LastActionTriggerSeconds = TimeSeconds;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ACTION_ANIM driver=single_node_blendspace kind=%s why=%s cand=%d/%d anim=%s slot=%s blend_in=%.2f blend_out=%.2f play_rate=%.2f repeat=%d rapid=%d seq_len=%.3f state_dur=%.2f phase_keep=%.3f"),
					ActionKindName(Kind), *Why, CandIndex + 1, CandTotal, *R->AnimPath, *R->SlotName, R->BlendIn, R->BlendOut, Rate,
					bRepeat ? 1 : 0, bRapid ? 1 : 0, R->Seq->GetPlayLength(), Duration, LastBSPhase);
			}
		}

		void StopActionAnim(float BlendOut)
		{
			if (ActiveDriver == EMotionDriver::NativeAbp && Source && ActiveActionMontage)
			{
				if (UAnimInstance* Anim = Source->GetAnimInstance())
				{
					if (Anim->Montage_IsPlaying(ActiveActionMontage))
					{
						Anim->Montage_Stop(FMath::Clamp(BlendOut, 0.02f, 0.5f), ActiveActionMontage);
					}
				}
			}
			ActiveActionMontage = nullptr;
			ActiveActionKind = 0;
			bActionSeqActive = false;
			ActionSeqKey.Reset();
			ActionSeqRemaining = 0.0f;
		}

		void TryBuildVisuals(UThreeBodyHeroAppearance* App)
		{
			if (bVisualBuilt || !bAssetsReady || bDestroyed || !Owner || !World || !App) return;
			const double Start = FPlatformTime::Seconds();
			PendingOwned.Reset();
			VisualTriCount = CountMeshTriangles(Assets.BodyMesh) + CountMeshTriangles(Assets.HeadMesh);
			VisualSectionCount = (Assets.BodyMesh ? Assets.BodyMesh->GetMaterials().Num() : 0) + (Assets.HeadMesh ? Assets.HeadMesh->GetMaterials().Num() : 0);

			UCapsuleComponent* Capsule = Owner->GetCapsuleComponent();
			VisualRoot = NewObject<USceneComponent>(Owner, FName(*ComponentName(TEXT("VisualRoot"))));
			VisualRoot->SetMobility(EComponentMobility::Movable);
			if (Capsule) VisualRoot->SetupAttachment(Capsule);
			VisualRoot->RegisterComponent();
			VisualRoot->SetRelativeLocation(FVector(0.0f, 0.0f, -(Capsule ? Capsule->GetScaledCapsuleHalfHeight() : 88.0f)));
			PendingOwned.Add(VisualRoot);

			Source = NewObject<USkeletalMeshComponent>(Owner, FName(*ComponentName(TEXT("Source"))));
			Source->SetMobility(EComponentMobility::Movable);
			Source->SetupAttachment(VisualRoot);
			Source->SetSkeletalMeshAsset(Assets.SourceMesh);
			Source->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator(0.0f, Config.SourceYawOffsetDeg, 0.0f));
			Source->SetRelativeScale3D(FVector(Config.Scale, Config.Scale, Config.Scale));
			Source->bAllowClothActors = false;
			Source->bDisableClothSimulation = true;
			Source->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Source->SetGenerateOverlapEvents(false);
			Source->SetSimulatePhysics(false);
			Source->SetEnableGravity(false);
			Source->SetCanEverAffectNavigation(false);
			Source->SetReceivesDecals(false);
			Source->SetCastShadow(false);
			Source->bEnableUpdateRateOptimizations = false;
			Source->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
			Source->RegisterComponent();
			Source->SetVisibility(false, false);
			Source->SetHiddenInGame(true, false);
			PendingOwned.Add(Source);

			ActiveDriver = EMotionDriver::Legacy;
			bBSActive = false;
			if (PendingDriver == EMotionDriver::NativeAbp && Assets.MotionAbpClass)
			{
				Source->SetAnimInstanceClass(Assets.MotionAbpClass);
				UAnimInstance* MotionAnim = Source->GetAnimInstance();
				if (MotionAnim && MotionAnim->IsA(Assets.MotionAbpClass))
				{
					ActiveDriver = EMotionDriver::NativeAbp;
				}
				else
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_MOTION_FALLBACK driver=native_abp reason=anim_instance_unavailable"));
				}
			}
			if (ActiveDriver != EMotionDriver::NativeAbp)
			{
				Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
				if (PendingDriver == EMotionDriver::SingleBlendSpace && Assets.MotionBlendSpace)
				{
					ActiveDriver = EMotionDriver::SingleBlendSpace;
				}
				else
				{
					ActiveDriver = EMotionDriver::Legacy;
				}
			}
			Source->GlobalAnimRateScale = 1.0f;

			Body = NewObject<USkeletalMeshComponent>(Owner, FName(*ComponentName(TEXT("Body"))));
			Body->SetMobility(EComponentMobility::Movable);
			Body->SetupAttachment(Source);
			Body->SetSkeletalMeshAsset(Assets.BodyMesh);
			Body->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
			Body->bAllowClothActors = !Config.Perf.bDisableCloth;
			Body->bDisableClothSimulation = Config.Perf.bDisableCloth;
			Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Body->SetGenerateOverlapEvents(false);
			Body->SetSimulatePhysics(false);
			Body->SetEnableGravity(false);
			Body->SetCanEverAffectNavigation(false);
			Body->SetReceivesDecals(false);
			Body->SetCastShadow(Config.Perf.bBodyCastShadow);
			Body->bEnableUpdateRateOptimizations = false;
			Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
			Body->RegisterComponent();
			Body->AddTickPrerequisiteActor(Owner);
			Body->AddTickPrerequisiteComponent(Source);
			Body->SetAnimInstanceClass(Assets.AnimBlueprintClass);
			PendingOwned.Add(Body);
			const int32 BodyForced = ApplyForcedLod(Body, Config.Perf.BodyForcedLod, TEXT("Body"));

			Head = NewObject<USkeletalMeshComponent>(Owner, FName(*ComponentName(TEXT("Head"))));
			Head->SetMobility(EComponentMobility::Movable);
			Head->SetupAttachment(Body);
			Head->SetSkeletalMeshAsset(Assets.HeadMesh);
			Head->SetRelativeLocationAndRotation(FVector::ZeroVector, FRotator::ZeroRotator);
			Head->bAllowClothActors = false;
			Head->bDisableClothSimulation = true;
			Head->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Head->SetGenerateOverlapEvents(false);
			Head->SetSimulatePhysics(false);
			Head->SetEnableGravity(false);
			Head->SetCanEverAffectNavigation(false);
			Head->SetReceivesDecals(false);
			Head->SetCastShadow(Config.Perf.bHeadCastShadow);
			Head->bEnableUpdateRateOptimizations = false;
			Head->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
			Head->RegisterComponent();
			Head->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Head->SetAnimation(nullptr);
			Head->SetLeaderPoseComponent(Body, true, true);
			Head->AddTickPrerequisiteComponent(Body);
			PendingOwned.Add(Head);
			const int32 HeadForced = ApplyForcedLod(Head, Config.Perf.HeadForcedLod, TEXT("Head"));

			Grooms.Reset();
			UClass* GroomClass = FindGroomComponentClass();
			if (GroomClass)
			{
				FObjectPropertyBase* GroomAssetProp = FindFProperty<FObjectPropertyBase>(GroomClass, FName(TEXT("GroomAsset")));
				FObjectPropertyBase* BindingProp = FindFProperty<FObjectPropertyBase>(GroomClass, FName(TEXT("BindingAsset")));
				for (int32 I = 0; I < Assets.Grooms.Num(); ++I)
				{
					const FGroomLoaded& SrcGroom = Assets.Grooms[I];
					USceneComponent* Groom = NewObject<USceneComponent>(Owner, GroomClass, FName(*FString::Printf(TEXT("%s_Groom%d"), *Config.ComponentPrefix, I)));
					if (!Groom) continue;
					Groom->SetMobility(EComponentMobility::Movable);
					Groom->SetupAttachment(Head);
					if (GroomAssetProp) GroomAssetProp->SetObjectPropertyValue_InContainer(Groom, SrcGroom.GroomAsset);
					if (BindingProp) BindingProp->SetObjectPropertyValue_InContainer(Groom, SrcGroom.BindingAsset);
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
								EnableProp->SetPropertyValue_InContainer(SolverPtr, Config.Perf.bGroomSimulation);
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
						Prim->SetCastShadow(Config.Perf.bGroomCastShadow);
					}
					Groom->RegisterComponent();
					Groom->AddTickPrerequisiteComponent(Head);
					Grooms.Add(Groom);
					PendingOwned.Add(Groom);
				}
			}
			else
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GROOM_CLASS_MISSING /Script/HairStrandsCore.GroomComponent"));
			}

			SetupBodyMaterials(App);
			SetupHeadAndHairMaterials(App);
			BuildAccessories(App);
			ResolveMorphs();
			ExprSeed = 0.37f;

			for (UActorComponent* Comp : PendingOwned) App->OwnedVisuals.AddUnique(Comp);
			PendingOwned.Reset();
			App->VisualRoot = VisualRoot;
			bVisualBuilt = true;

			// 初始化动作驱动：原生 ABP 状态机 / 原生 BlendSpace / 旧单节点六序列。
			CurrentAnimKey.Reset();
			CurrentAnimRate = 1.0f;
			LastMotionKey.Reset();
			LastBSPhase = 0.0f;
			bBSActive = false;
			bActionSeqActive = false;
			bHasMotionDirection = false;
			MotionDirectionDeg = 0.0f;
			MotionBlendSpeed = 0.0f;
			if (ActiveDriver == EMotionDriver::NativeAbp)
			{
				CurrentAnimKey = TEXT("idle");
				LastMotionKey = TEXT("idle");
				Source->GlobalAnimRateScale = 1.0f;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ANIM key=idle driver=native_abp anim=%s loop=1 rate=1.00 length=0.00"),
					Assets.MotionAbpAsset ? *Assets.MotionAbpAsset->GetPathName() : TEXT("None"));
			}
			else if (ActiveDriver == EMotionDriver::SingleBlendSpace && Assets.MotionBlendSpace)
			{
				LastMotionKey = TEXT("bs");
				PlayBlendSpaceAsset(false, true);
				PushBlendSpaceInput();
			}
			else
			{
				ActiveDriver = EMotionDriver::Legacy;
				ApplyNativeAnimation(TEXT("idle"), 1.0f, true);
			}
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_MOTION driver=%s pending=%s cfg=%d abp_asset=%d abp_class=%d cr_asset=%d bs=%d action_seqs=%d slot=%s"),
				MotionDriverName(ActiveDriver), MotionDriverName(PendingDriver), Config.Motion.bLoaded ? 1 : 0,
				Assets.MotionAbpAsset ? 1 : 0, Assets.MotionAbpClass ? 1 : 0, Assets.MotionControlRigAsset ? 1 : 0,
				Assets.MotionBlendSpace ? 1 : 0, Assets.ActionAnims.Num(), *Config.Motion.NativeAbp.SlotName);
			ApplyVisibility(App);

			const double ElapsedMs = (FPlatformTime::Seconds() - Start) * 1000.0;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_BUILD built_ms=%.1f prefix=%s root=%s source=%s source_visible=0 body=%s body_lods=%d body_forced=%d cloth_disabled=%d head=%s leader=%s head_morphs=%d grooms=%d groom_sim=%d variant=%s"),
				ElapsedMs, *Config.ComponentPrefix,
				*VisualRoot->GetName(), *Source->GetName(),
				*Body->GetName(), Body->GetNumLODs(), BodyForced,
				(Body->bDisableClothSimulation && !Body->bAllowClothActors) ? 1 : 0,
				*Head->GetName(), Head->LeaderPoseComponent.IsValid() ? *Head->LeaderPoseComponent->GetName() : TEXT("None"),
				Assets.HeadMesh ? Assets.HeadMesh->GetMorphTargets().Num() : 0,
				Grooms.Num(), Config.Perf.bGroomSimulation ? 1 : 0, TEXT("traveler_variant"));
		}

		// ---------------------------------------------------------------- 可见性
		void ApplyVisibility(UThreeBodyHeroAppearance* App)
		{
			if (!App || !bVisualBuilt) return;
			const bool bShown = App->bShown;
			const bool bCovered = App->bDesiredHeadCovered;
			const bool bCarrying = App->bDesiredCarrying;
			if (VisualRoot) VisualRoot->SetVisibility(bShown, true);
			if (Source)
			{
				// 源网格始终隐藏，只作为重定向源 tick；显示时启用原生动画求值，隐藏/飞行观景时停 tick。
				Source->SetVisibility(false, false);
				Source->SetHiddenInGame(true, false);
				Source->SetComponentTickEnabled(bShown);
			}
			if (Body)
			{
				Body->SetVisibility(bShown, true);
				Body->SetComponentTickEnabled(bShown);
			}
			if (Head)
			{
				Head->SetVisibility(bShown, true);
				Head->SetComponentTickEnabled(bShown);
			}
			for (USceneComponent* G : Grooms)
			{
				if (!G) continue;
				G->SetVisibility(bShown && !bCovered, true);
				G->SetComponentTickEnabled(bShown && !bCovered);
			}
			if (Cowl) Cowl->SetVisibility(bShown && bCovered, true);
			if (Scroll) Scroll->SetVisibility(bShown && bCarrying, true);
			if (bShown != bLastShownLogged)
			{
				bLastShownLogged = bShown;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_SHOWN shown=%d"), bShown ? 1 : 0);
			}
			if (bCovered != bLastCovered)
			{
				bLastCovered = bCovered;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_HEAD_COVER on=%d cowl=%d grooms_visible=%d"), bCovered ? 1 : 0, (Cowl && bShown && bCovered) ? 1 : 0, (bShown && !bCovered) ? 1 : 0);
			}
			if (bCarrying != bLastCarrying)
			{
				bLastCarrying = bCarrying;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_CARRY on=%d scroll=%d"), bCarrying ? 1 : 0, (Scroll && bShown && bCarrying) ? 1 : 0);
			}
		}
		bool bLastShownLogged = true;

		// ---------------------------------------------------------------- 状态更新 / 原生单节点动作切换
		void ResetState()
		{
			JumpTime = 0.0f; FallTime = 0.0f; LandTime = 0.0f;
			AirWeight = 0.0f; AirMode = 0; AnimSpeed = 0.0f; CrouchAlpha = 0.0f;
			ActionKind = 0; ActionTime = 0.0f; ActionDuration = 0.0f;
			bWasAirborne = false; bGMInit = false; LastGM = FGMSnapshot();
			LastStateKey.Reset();
			bLastCrouched = false; bLastCovered = false; bLastCarrying = false;
			bLoggedCrouchState = false; bLoggedCoverState = false; bLoggedCarryState = false;
			StopActionAnim(0.05f);
			CurrentAnimKey.Reset();
			CurrentAnimRate = 1.0f;
			LastMotionKey.Reset();
			LastBSPhase = 0.0f;
			bBSActive = false;
			bHasMotionDirection = false;
			MotionDirectionDeg = 0.0f;
			MotionBlendSpeed = 0.0f;
			ActionSeqKey.Reset();
			ActionSeqRemaining = 0.0f;
			LastActionTriggerSeconds = -1000.0f;
			for (int32 I = 0; I < 5; ++I) ActionCursor[I] = 0;
			if (Source)
			{
				Source->GlobalAnimRateScale = 1.0f;
				if (ActiveDriver == EMotionDriver::SingleBlendSpace)
				{
					Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
				}
			}
		}

		// 复用 GuardPass01 已验证路径：源网格只做 UE 原生 AnimationSingleNode 播放既有 AnimSequence，
		// 由源网格自身 tick 求值、ABP_Guard 重定向；不构造/复制/混合 FCompactPose，不写组件空间姿态。
		bool ApplyNativeAnimation(const FString& DesiredKey, float PlayRate, bool bLog)
		{
			if (!Source || bDestroyed) return false;
			FString Key = DesiredKey;
			UAnimSequence* const* Found = Assets.Anims.Find(Key);
			UAnimSequence* Seq = (Found && *Found) ? *Found : nullptr;
			if (!Seq)
			{
				Key = TEXT("idle");
				Found = Assets.Anims.Find(Key);
				Seq = (Found && *Found) ? *Found : nullptr;
			}
			if (!Seq) return false;
			const FAnimSpec* Spec = Config.Anims.Find(Key);
			const bool bLoop = Spec ? Spec->bLoop : (Key != TEXT("jump") && Key != TEXT("land"));
			const float Rate = FMath::Clamp(PlayRate, 0.1f, 4.0f);
			const bool bChanged = (Key != CurrentAnimKey);
			if (bChanged)
			{
				Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
				Source->PlayAnimation(Seq, bLoop);
				Source->SetPlayRate(Rate);
				CurrentAnimKey = Key;
				CurrentAnimRate = Rate;
				if (bLog)
				{
					UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ANIM key=%s anim=%s loop=%d rate=%.2f length=%.2fs"),
						*Key, *Seq->GetPathName(), bLoop ? 1 : 0, Rate, Seq->GetPlayLength());
				}
			}
			else if (!FMath::IsNearlyEqual(CurrentAnimRate, Rate, 0.01f))
			{
				CurrentAnimRate = Rate;
				Source->SetPlayRate(Rate);
			}
			return bChanged;
		}

		void Update(UThreeBodyHeroAppearance* App, float DeltaSeconds, float TimeSeconds, bool bCrouched, bool bAirborne, float VerticalVelocity, bool bCarrying, bool bHeadCovered)
		{
			if (bDestroyed || !App || !Owner) return;
			if (!bLoadDone)
			{
				if (!bLoggedReadyWait)
				{
					bLoggedReadyWait = true;
					UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_WAIT_LOAD async_pending hide_until_ready=1"));
				}
				return;
			}
			if (!bAssetsReady) return;
			if (!bVisualBuilt)
			{
				TryBuildVisuals(App);
				if (!bVisualBuilt) return;
			}
			const float Dt = FMath::Clamp(DeltaSeconds, 0.0f, 0.05f);
			if (ActiveDriver != EMotionDriver::Legacy) UpdateMotionInputs(Dt);

			// 脚底根节点随胶囊半高调整：蹲伏时胶囊中心下移但脚底保持在地面。
			if (VisualRoot)
			{
				const float HalfH = Owner->GetCapsuleComponent() ? Owner->GetCapsuleComponent()->GetScaledCapsuleHalfHeight() : 88.0f;
				VisualRoot->SetRelativeLocation(FVector(0.0f, 0.0f, -HalfH));
			}

			// 运动学输入
			const FVector Vel = Owner->GetVelocity();
			const float Speed = Vel.Size2D();
			AnimSpeed = Damp(AnimSpeed, Speed, Dt, Config.Anim.AnimSpeedDampRate);
			const float JumpThreshold = FMath::Max(20.0f, -Config.Anim.JumpToFallVel);

			// 空中状态机（仅选择原生单节点 AnimSequence；不做手工姿态混合）
			if (bAirborne && !bWasAirborne)
			{
				AirMode = (VerticalVelocity > JumpThreshold) ? 1 : 2;
				JumpTime = 0.0f; FallTime = 0.0f;
			}
			else if (!bAirborne && bWasAirborne)
			{
				AirMode = 3; LandTime = 0.0f; AirWeight = 1.0f;
				FString Msg = FString::Printf(TEXT("ThreeBodyHeroNext: HERO_STATE key=land speed=%.1f air_weight=%.2f"), Speed, AirWeight);
				UE_LOG(LogThreeBody, Log, TEXT("%s"), *Msg);
			}
			if (bAirborne)
			{
				AirWeight = Damp(AirWeight, 1.0f, Dt, Config.Anim.AirBlendRate);
				if (AirMode == 1)
				{
					JumpTime += Dt;
					if (JumpTime >= JumpLen * 0.78f || VerticalVelocity < Config.Anim.JumpToFallVel)
					{
						AirMode = 2; FallTime = 0.0f;
					}
				}
				else if (AirMode == 2)
				{
					FallTime = FMath::Fmod(FallTime + Dt, FallLen);
					if (FallTime < 0.0f) FallTime += FallLen;
				}
				else
				{
					AirMode = 2; FallTime = 0.0f;
				}
			}
			else
			{
				if (AirMode == 3)
				{
					LandTime += Dt;
					const float FadeEnd = LandLen * FMath::Clamp(Config.Anim.LandFadeEnd, 0.2f, 1.0f);
					if (LandTime >= FadeEnd)
					{
						AirMode = 0; AirWeight = 0.0f; LandTime = 0.0f;
					}
				}
				else
				{
					AirWeight = Damp(AirWeight, 0.0f, Dt, Config.Anim.AirBlendRate);
					if (AirWeight < 0.01f) { AirWeight = 0.0f; AirMode = 0; }
				}
			}
			bWasAirborne = bAirborne;

			// 蹲伏平滑（保留状态/日志；视觉由原生动画与胶囊半高驱动）
			CrouchAlpha = Damp(CrouchAlpha, bCrouched ? 1.0f : 0.0f, Dt, Config.Anim.CrouchBlendRate);
			if (bCrouched != bLastCrouched)
			{
				bLastCrouched = bCrouched;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_CROUCH on=%d"), bCrouched ? 1 : 0);
			}

			// 交互事件触发（只读现有 GameMode 状态，保留动作状态/日志，不修改玩法）
			const FGMSnapshot Snap = ReadGameModeSnapshot(World);
			if (Snap.bValid)
			{
				if (!bGMInit)
				{
					bGMInit = true;
					LastGM = Snap;
				}
				else
				{
					int32 NewKind = 0;
					FString Why;
					if (Snap.bCarrying && !LastGM.bCarrying) { NewKind = 1; Why = TEXT("carry_scroll"); }
					else if (Snap.Wood > LastGM.Wood) { NewKind = 1; Why = TEXT("pick_wood"); }
					else if (Snap.Delivered != LastGM.Delivered) { NewKind = 1; Why = TEXT("deliver_scroll"); }
					else if (Snap.Strikes != LastGM.Strikes || (Snap.bFireLit && !LastGM.bFireLit)) { NewKind = 2; Why = TEXT("fire_strike"); }
					else if (Snap.bHeadCovered != LastGM.bHeadCovered) { NewKind = 4; Why = TEXT("head_cover"); }
					else if (Snap.JournalNum != LastGM.JournalNum || Snap.Prophecy != LastGM.Prophecy || Snap.Observe != LastGM.Observe || Snap.bFollowerRevived != LastGM.bFollowerRevived)
					{
						NewKind = 3; Why = TEXT("interact");
					}
					LastGM = Snap;
					if (NewKind != 0)
					{
						const int32 PrevActionKind = ActionKind;
						const float PrevActionTime = ActionTime;
						const bool bRepeatTrigger = (PrevActionKind == NewKind) || (PrevActionKind != 0 && PrevActionTime > 0.05f);
						ActionKind = NewKind;
						ActionTime = 0.0f;
						switch (NewKind)
						{
						case 1: ActionDuration = Config.Anim.PickupDuration; break;
						case 2: ActionDuration = Config.Anim.StrikeDuration; break;
						case 3: ActionDuration = Config.Anim.BowDuration; break;
						default: ActionDuration = Config.Anim.CoverDuration; break;
						}
						UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ACTION kind=%s why=%s duration=%.2f"), ActionKindName(NewKind), *Why, ActionDuration);
						TriggerActionAnim(NewKind, Why, ActionDuration, bAirborne, bRepeatTrigger, TimeSeconds);
					}
				}
			}
			else
			{
				bGMInit = false;
			}
			if (ActionKind != 0)
			{
				ActionTime += Dt;
				if (ActionTime >= ActionDuration)
				{
					ActionKind = 0; ActionTime = 0.0f; ActionDuration = 0.0f;
				}
			}

			// 步态权重与原生序列选择（保留原有速度带阈值；不做手工姿态混合）
			const float IdleIn = Smooth01(AnimSpeed / FMath::Max(1.0f, Config.Anim.IdleSpeedIn));
			const float JogIn = Smooth01((AnimSpeed - Config.Anim.WalkToJogLo) / FMath::Max(1.0f, Config.Anim.WalkToJogHi - Config.Anim.WalkToJogLo));
			const float JogW = JogIn;
			const float WalkW = (1.0f - JogIn) * IdleIn;
			const float IdleW = 1.0f - IdleIn;

			FString Key = TEXT("idle");
			float PlayRate = 1.0f;
			if (AirMode == 1)
			{
				Key = TEXT("jump");
			}
			else if (AirMode == 2)
			{
				Key = TEXT("fall");
			}
			else if (AirMode == 3)
			{
				Key = TEXT("land");
			}
			else if (JogW > 0.5f)
			{
				Key = TEXT("jog");
				PlayRate = FMath::Clamp(AnimSpeed / FMath::Max(1.0f, NaturalJog), Config.Anim.JogRateMin, Config.Anim.JogRateMax);
			}
			else if (WalkW > 0.25f)
			{
				Key = TEXT("walk");
				PlayRate = FMath::Clamp(AnimSpeed / FMath::Max(1.0f, NaturalWalk), Config.Anim.WalkRateMin, Config.Anim.WalkRateMax);
			}
			if (ActiveDriver == EMotionDriver::NativeAbp)
			{
				if (Source)
				{
					const float Overdrive = ComputeOverdriveRate();
					if (!FMath::IsNearlyEqual(Source->GlobalAnimRateScale, Overdrive, 0.005f))
					{
						Source->GlobalAnimRateScale = Overdrive;
					}
				}
				if (Key != LastMotionKey)
				{
					LastMotionKey = Key;
					CurrentAnimKey = Key;
					UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ANIM key=%s driver=native_abp anim=%s loop=%d rate=1.00 length=0.00 overdrive=%.2f"),
						*Key, Assets.MotionAbpAsset ? *Assets.MotionAbpAsset->GetPathName() : TEXT("None"),
						(Key != TEXT("jump") && Key != TEXT("land")) ? 1 : 0, ComputeOverdriveRate());
				}
			}
			else if (ActiveDriver == EMotionDriver::SingleBlendSpace)
			{
				if (AirMode != 0)
				{
					if (bActionSeqActive)
					{
						bActionSeqActive = false;
						ActionSeqKey.Reset();
						ActionSeqRemaining = 0.0f;
					}
					if (bBSActive)
					{
						if (Source)
						{
							if (UAnimSingleNodeInstance* SN = Source->GetSingleNodeInstance())
							{
								LastBSPhase = FMath::Clamp(SN->GetCurrentTime(), 0.0f, 0.999f);
							}
						}
						bBSActive = false;
					}
					if (Key != LastMotionKey)
					{
						LastMotionKey = Key;
						ApplyNativeAnimation(Key, PlayRate, true);
					}
				}
				else if (bActionSeqActive)
				{
					ActionSeqRemaining -= Dt;
					if (ActionSeqRemaining <= 0.0f)
					{
						bActionSeqActive = false;
						ActionSeqKey.Reset();
						ActionSeqRemaining = 0.0f;
						bBSActive = false;
						CurrentAnimKey.Reset();
					}
				}
				else
				{
					if (!bBSActive)
					{
						if (PlayBlendSpaceAsset(true, true))
						{
							LastMotionKey = TEXT("bs");
						}
					}
					PushBlendSpaceInput();
				}
			}
			else
			{
				ApplyNativeAnimation(Key, PlayRate, false);
				LastMotionKey = Key;
			}

			// 状态日志（供离线/实机探针验证动作切换）
			if (Key != LastStateKey)
			{
				LastStateKey = Key;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_STATE key=%s speed=%.1f air=%d air_w=%.2f idle_w=%.2f walk_w=%.2f jog_w=%.2f crouch=%.2f action=%s(%.2f)"),
					*Key, Speed, bAirborne ? 1 : 0, AirWeight, IdleW, WalkW, JogW, CrouchAlpha, ActionKindName(ActionKind), ActionTime);
			}

			// 表情 Morph（原生 MorphTarget）
			UpdateExpression(TimeSeconds);
		}

		void UpdateExpression(float TimeSeconds)
		{
			if (!Config.Expr.bEnabled || !Head || !bMorphResolved) return;
			const float Gain = (ActionKind != 0) ? Config.Expr.ActionGain : 1.0f;
			const float Brow = FMath::Clamp(Config.Expr.BrowDown * Gain, 0.0f, 0.6f);
			const float Squint = FMath::Clamp(Config.Expr.EyeSquint * Gain, 0.0f, 0.45f);
			const float Mouth = FMath::Clamp(Config.Expr.MouthPress * Gain, 0.0f, 0.5f);
			const float Period = FMath::Max(1.0f, Config.Expr.BlinkInterval);
			const float Local = FMath::Fmod(FMath::Max(0.0f, TimeSeconds + ExprSeed), Period);
			float Blink = 0.0f;
			if (Local < Config.Expr.BlinkSeconds)
			{
				const float T = Local / FMath::Max(0.02f, Config.Expr.BlinkSeconds);
				Blink = FMath::Clamp(FMath::Sin(UE_PI * T), 0.0f, 1.0f);
			}
			if (MorphBlinkL != NAME_None) Head->SetMorphTarget(MorphBlinkL, Blink, false);
			if (MorphBlinkR != NAME_None) Head->SetMorphTarget(MorphBlinkR, Blink, false);
			if (MorphBrowL != NAME_None) Head->SetMorphTarget(MorphBrowL, Brow, false);
			if (MorphBrowR != NAME_None) Head->SetMorphTarget(MorphBrowR, Brow, false);
			if (MorphSquintL != NAME_None) Head->SetMorphTarget(MorphSquintL, Squint, false);
			if (MorphSquintR != NAME_None) Head->SetMorphTarget(MorphSquintR, Squint, false);
			if (MorphMouthL != NAME_None) Head->SetMorphTarget(MorphMouthL, Mouth, false);
			if (MorphMouthR != NAME_None) Head->SetMorphTarget(MorphMouthR, Mouth, false);
			if (!bLoggedExprBlink && Blink > 0.55f)
			{
				bLoggedExprBlink = true;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_EXPR_BLINK time=%.2f blink=%.2f brow=%.3f squint=%.3f mouth=%.3f action=%s"),
					TimeSeconds, Blink, Brow, Squint, Mouth, ActionKindName(ActionKind));
			}
		}

		void Shutdown(UThreeBodyHeroAppearance* App)
		{
			if (bDestroyed) return;
			bDestroyed = true;
			const bool bHadHandle = LoadHandle.IsValid();
			if (LoadHandle.IsValid())
			{
				LoadHandle->CancelHandle();
				LoadHandle->ReleaseHandle();
				LoadHandle.Reset();
			}
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_RELEASE built=%d objects=%d async_handle=%d"),
				bVisualBuilt ? 1 : 0, GCObjects.Num(), bHadHandle ? 1 : 0);
			ActiveActionMontage = nullptr;
			ActiveActionKind = 0;
			bActionSeqActive = false;
			bBSActive = false;
			LastBSPhase = 0.0f;
			LastMotionKey.Reset();
			ActionSeqKey.Reset();
			ActionSeqRemaining = 0.0f;
			ActiveDriver = EMotionDriver::Legacy;
			PendingDriver = EMotionDriver::Legacy;
			GCObjects.Reset();
			Assets = FLoadedAssets();
			PendingOwned.Reset();
			CurrentAnimKey.Reset();
			CurrentAnimRate = 1.0f;
			VisualRoot = nullptr; Source = nullptr; Body = nullptr; Head = nullptr; Cowl = nullptr; Scroll = nullptr;
			Grooms.Reset();
			HairMID = nullptr; CowlMID = nullptr; ScrollWrapMID = nullptr; ScrollStrapMID = nullptr;
			Owner = nullptr; World = nullptr;
			if (App)
			{
				App->VisualRoot = nullptr;
			}
		}
	};
} // namespace ThreeBodyHeroGuard
