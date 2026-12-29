#pragma once

// PortraitLight: character-only soft sky/bounce fill + near-shot soft reflector fill.
// Included only by ThreeBodyWorldDirector.cpp. No UCLASS/USTRUCT/UPROPERTY/UHeader changes.
// - Characters (hero, Bo, Wenwang, King, guards, grooms, wardrobe/accessories) are switched to
//   lighting channels (0=on, 1=on, 2=off); all new fill lights are channel (0=off, 1=on, 2=off).
//   World geometry stays channel 0 only, so the fill cannot wash terrain/ground/props/fog.
// - Three movable, shadowless, non-volumetric, indirect=0 lights: camera-hemisphere sky wrap,
//   camera-hemisphere ground bounce (both directional, channel 1 only) and one bounded soft
//   point reflector that follows the nearest in-frame character at a fixed camera-side stand-off.
// - All tint profiles are neutral/cool by design (never red-dominant), scaled per sky so night
//   and blue day stay moody while eyes/hair/dark cloth remain readable. No emissive/material edits.
// - Runtime state is a heap-backed function-local TMap keyed by weak director pointers, released
//   through FWorldDelegates::OnWorldCleanup; lights/components are owned by the Director actor.
//   No static destructors, no raw UObject caches across PIE, no per-frame allocations.

#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/ActorComponent.h"
#include "Components/SceneComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/IConsoleManager.h"
#include "ThreeBody.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyMath.h"
#include "Generated/ThreeBodyWorldData.h"

namespace ThreeBodyPortraitLight
{
	// ------------------------------------------------------------------ config
	struct FSkyPortraitProfile
	{
		float AmbientSky = 0.62f;
		float AmbientBounce = 0.26f;
		float LocalIntensity = 1400.0f;
		FLinearColor SkyColor = FLinearColor(0.80f, 0.87f, 1.00f, 1.0f);
		FLinearColor BounceColor = FLinearColor(0.92f, 0.90f, 0.86f, 1.0f);
		FLinearColor LocalColor = FLinearColor(0.88f, 0.92f, 1.00f, 1.0f);
	};

	struct FConfig
	{
		bool bEnabled = true;
		FString SourcePath;

		// Ambient directional sky wrap / ground bounce (camera-hemisphere reflector dome).
		float AmbientFollowRate = 3.2f;
		float SkyTowardCameraWeight = 0.55f;
		float SkyUpWeight = 0.75f;
		float BounceTowardCameraWeight = 0.45f;
		float BounceDownWeight = 0.55f;
		float SkySpecularScale = 0.02f;
		float BounceSpecularScale = 0.015f;
		float DirectionalSourceAngleDeg = 12.0f;

		// Near-shot bounded point reflector (camera-side soft bounce card).
		float LocalTowardCameraCm = 140.0f;
		float LocalRightCm = 35.0f;
		float LocalUpCm = 30.0f;
		float LocalRadiusCm = 650.0f;
		float LocalFadeStartCm = 1100.0f;
		float LocalFadeEndCm = 1600.0f;
		float LocalSourceRadiusCm = 38.0f;
		float LocalSoftSourceRadiusCm = 76.0f;
		float LocalSpecularScale = 0.05f;
		float LocalFollowRate = 10.0f;
		float LocalSnapDistanceCm = 220.0f;
		float LocalFocusFadeRate = 8.0f;
		float LocalMinFacingDot = 0.15f;
		float LocalSwitchOffIntensity = 1.5f;
		float HeroPriorityBiasCm = 400.0f;

		// Global smoothing / lifecycle.
		float IntensityFadeRate = 4.0f;
		float ColorFollowRate = 3.2f;
		bool bSuppressInGuardPreview = true;

		// Optional warm response near already-lit fire lights (no red cast; fire stays the key).
		float FireBoostRadiusCm = 520.0f;
		float FireBoostMax = 0.10f;
		float FireWarmMix = 0.10f;
		FLinearColor FireWarmColor = FLinearColor(1.00f, 0.84f, 0.70f, 1.0f);

		FSkyPortraitProfile Skies[4];
	};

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

	inline FLinearColor ClampColor(const FVector& V)
	{
		return FLinearColor(
			FMath::Clamp(static_cast<float>(V.X), 0.0f, 2.0f),
			FMath::Clamp(static_cast<float>(V.Y), 0.0f, 2.0f),
			FMath::Clamp(static_cast<float>(V.Z), 0.0f, 2.0f), 1.0f);
	}

	inline void SetProfile(FSkyPortraitProfile& P, float Sky, float Bounce, float Local,
		const FLinearColor& SkyColor, const FLinearColor& BounceColor, const FLinearColor& LocalColor)
	{
		P.AmbientSky = Sky;
		P.AmbientBounce = Bounce;
		P.LocalIntensity = Local;
		P.SkyColor = SkyColor;
		P.BounceColor = BounceColor;
		P.LocalColor = LocalColor;
	}

	inline void SetDefaultConfig(FConfig& C)
	{
		C = FConfig();
		// Order matches EThreeBodySky: 0 Dusk (white dawn), 1 Night, 2 Heat (big sun), 3 Blue (blue sun).
		SetProfile(C.Skies[0], 0.62f, 0.26f, 1400.0f,
			FLinearColor(0.80f, 0.87f, 1.00f, 1.0f), FLinearColor(0.92f, 0.90f, 0.86f, 1.0f), FLinearColor(0.88f, 0.92f, 1.00f, 1.0f));
		SetProfile(C.Skies[1], 0.58f, 0.24f, 720.0f,
			FLinearColor(0.46f, 0.60f, 0.96f, 1.0f), FLinearColor(0.50f, 0.58f, 0.80f, 1.0f), FLinearColor(0.58f, 0.72f, 1.00f, 1.0f));
		SetProfile(C.Skies[2], 0.50f, 0.21f, 1300.0f,
			FLinearColor(0.84f, 0.91f, 1.00f, 1.0f), FLinearColor(0.89f, 0.88f, 0.83f, 1.0f), FLinearColor(0.86f, 0.91f, 1.00f, 1.0f));
		SetProfile(C.Skies[3], 0.50f, 0.22f, 850.0f,
			FLinearColor(0.64f, 0.82f, 1.00f, 1.0f), FLinearColor(0.68f, 0.78f, 0.94f, 1.0f), FLinearColor(0.70f, 0.86f, 1.00f, 1.0f));
	}

	inline bool LoadConfig(FConfig& Out)
	{
		SetDefaultConfig(Out);
		Out.SourcePath = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("Data/threebody-portrait-light.json"));
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Out.SourcePath))
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_CONFIG missing path=%s fallback=defaults"), *Out.SourcePath);
			return false;
		}
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyPortraitLight: PL_CONFIG parse_failed path=%s fallback=defaults"), *Out.SourcePath);
			return false;
		}

		ReadBool(Root, TEXT("enabled"), Out.bEnabled);

		const TSharedPtr<FJsonObject>* AmbientObj = nullptr;
		if (Root->TryGetObjectField(TEXT("ambient"), AmbientObj) && AmbientObj && AmbientObj->IsValid())
		{
			const TSharedPtr<FJsonObject>& A = *AmbientObj;
			ReadNum(A, TEXT("direction_follow_rate"), Out.AmbientFollowRate);
			ReadNum(A, TEXT("sky_toward_camera_weight"), Out.SkyTowardCameraWeight);
			ReadNum(A, TEXT("sky_up_weight"), Out.SkyUpWeight);
			ReadNum(A, TEXT("bounce_toward_camera_weight"), Out.BounceTowardCameraWeight);
			ReadNum(A, TEXT("bounce_down_weight"), Out.BounceDownWeight);
			ReadNum(A, TEXT("sky_specular_scale"), Out.SkySpecularScale);
			ReadNum(A, TEXT("bounce_specular_scale"), Out.BounceSpecularScale);
			ReadNum(A, TEXT("directional_source_angle_deg"), Out.DirectionalSourceAngleDeg);
		}

		const TSharedPtr<FJsonObject>* LocalObj = nullptr;
		if (Root->TryGetObjectField(TEXT("local"), LocalObj) && LocalObj && LocalObj->IsValid())
		{
			const TSharedPtr<FJsonObject>& L = *LocalObj;
			ReadNum(L, TEXT("offset_toward_camera_cm"), Out.LocalTowardCameraCm);
			ReadNum(L, TEXT("offset_right_cm"), Out.LocalRightCm);
			ReadNum(L, TEXT("offset_up_cm"), Out.LocalUpCm);
			ReadNum(L, TEXT("attenuation_radius_cm"), Out.LocalRadiusCm);
			ReadNum(L, TEXT("fade_start_cm"), Out.LocalFadeStartCm);
			ReadNum(L, TEXT("fade_end_cm"), Out.LocalFadeEndCm);
			ReadNum(L, TEXT("source_radius_cm"), Out.LocalSourceRadiusCm);
			ReadNum(L, TEXT("soft_source_radius_cm"), Out.LocalSoftSourceRadiusCm);
			ReadNum(L, TEXT("specular_scale"), Out.LocalSpecularScale);
			ReadNum(L, TEXT("position_follow_rate"), Out.LocalFollowRate);
			ReadNum(L, TEXT("teleport_snap_cm"), Out.LocalSnapDistanceCm);
			ReadNum(L, TEXT("focus_switch_fade_rate"), Out.LocalFocusFadeRate);
			ReadNum(L, TEXT("min_facing_dot"), Out.LocalMinFacingDot);
			ReadNum(L, TEXT("switch_off_intensity"), Out.LocalSwitchOffIntensity);
			ReadNum(L, TEXT("hero_priority_bias_cm"), Out.HeroPriorityBiasCm);
		}

		const TSharedPtr<FJsonObject>* GlobalObj = nullptr;
		if (Root->TryGetObjectField(TEXT("global"), GlobalObj) && GlobalObj && GlobalObj->IsValid())
		{
			const TSharedPtr<FJsonObject>& G = *GlobalObj;
			ReadNum(G, TEXT("intensity_fade_rate"), Out.IntensityFadeRate);
			ReadNum(G, TEXT("color_follow_rate"), Out.ColorFollowRate);
			ReadBool(G, TEXT("suppress_in_guard_preview"), Out.bSuppressInGuardPreview);
		}

		const TSharedPtr<FJsonObject>* FireObj = nullptr;
		if (Root->TryGetObjectField(TEXT("fire_response"), FireObj) && FireObj && FireObj->IsValid())
		{
			const TSharedPtr<FJsonObject>& F = *FireObj;
			ReadNum(F, TEXT("radius_cm"), Out.FireBoostRadiusCm);
			ReadNum(F, TEXT("max_boost"), Out.FireBoostMax);
			ReadNum(F, TEXT("warm_mix"), Out.FireWarmMix);
			FVector Warm(1.0f, 0.84f, 0.70f);
			if (ReadVec3D(F, TEXT("warm_color"), Warm)) Out.FireWarmColor = ClampColor(Warm);
		}

		const TSharedPtr<FJsonObject>* SkiesObj = nullptr;
		if (Root->TryGetObjectField(TEXT("skies"), SkiesObj) && SkiesObj && SkiesObj->IsValid())
		{
			const TCHAR* Keys[4] = { TEXT("dusk"), TEXT("night"), TEXT("heat"), TEXT("blue") };
			for (int32 I = 0; I < 4; ++I)
			{
				const TSharedPtr<FJsonObject>* PObj = nullptr;
				if (!(*SkiesObj)->TryGetObjectField(Keys[I], PObj) || !PObj || !PObj->IsValid()) continue;
				const TSharedPtr<FJsonObject>& P = *PObj;
				ReadNum(P, TEXT("ambient_sky"), Out.Skies[I].AmbientSky);
				ReadNum(P, TEXT("ambient_bounce"), Out.Skies[I].AmbientBounce);
				ReadNum(P, TEXT("local_intensity"), Out.Skies[I].LocalIntensity);
				FVector C(0.0f);
				if (ReadVec3D(P, TEXT("sky_color"), C)) Out.Skies[I].SkyColor = ClampColor(C);
				if (ReadVec3D(P, TEXT("bounce_color"), C)) Out.Skies[I].BounceColor = ClampColor(C);
				if (ReadVec3D(P, TEXT("local_color"), C)) Out.Skies[I].LocalColor = ClampColor(C);
			}
		}

		// Clamp safety bounds (config is data-driven but must never produce extreme lighting).
		Out.AmbientFollowRate = FMath::Clamp(Out.AmbientFollowRate, 0.5f, 20.0f);
		Out.SkyTowardCameraWeight = FMath::Clamp(Out.SkyTowardCameraWeight, 0.0f, 2.0f);
		Out.SkyUpWeight = FMath::Clamp(Out.SkyUpWeight, 0.1f, 2.0f);
		Out.BounceTowardCameraWeight = FMath::Clamp(Out.BounceTowardCameraWeight, 0.0f, 2.0f);
		Out.BounceDownWeight = FMath::Clamp(Out.BounceDownWeight, 0.1f, 2.0f);
		Out.SkySpecularScale = FMath::Clamp(Out.SkySpecularScale, 0.0f, 0.25f);
		Out.BounceSpecularScale = FMath::Clamp(Out.BounceSpecularScale, 0.0f, 0.25f);
		Out.DirectionalSourceAngleDeg = FMath::Clamp(Out.DirectionalSourceAngleDeg, 0.1f, 45.0f);
		Out.LocalTowardCameraCm = FMath::Clamp(Out.LocalTowardCameraCm, 60.0f, 240.0f);
		Out.LocalRightCm = FMath::Clamp(Out.LocalRightCm, -100.0f, 100.0f);
		Out.LocalUpCm = FMath::Clamp(Out.LocalUpCm, -40.0f, 120.0f);
		Out.LocalRadiusCm = FMath::Clamp(Out.LocalRadiusCm, 300.0f, 1200.0f);
		Out.LocalFadeStartCm = FMath::Clamp(Out.LocalFadeStartCm, 400.0f, 4000.0f);
		Out.LocalFadeEndCm = FMath::Clamp(Out.LocalFadeEndCm, Out.LocalFadeStartCm + 100.0f, 5000.0f);
		Out.LocalSourceRadiusCm = FMath::Clamp(Out.LocalSourceRadiusCm, 0.0f, 160.0f);
		Out.LocalSoftSourceRadiusCm = FMath::Clamp(Out.LocalSoftSourceRadiusCm, 0.0f, 320.0f);
		Out.LocalSpecularScale = FMath::Clamp(Out.LocalSpecularScale, 0.0f, 0.25f);
		Out.LocalFollowRate = FMath::Clamp(Out.LocalFollowRate, 1.0f, 30.0f);
		Out.LocalSnapDistanceCm = FMath::Clamp(Out.LocalSnapDistanceCm, 80.0f, 800.0f);
		Out.LocalFocusFadeRate = FMath::Clamp(Out.LocalFocusFadeRate, 2.0f, 20.0f);
		Out.LocalMinFacingDot = FMath::Clamp(Out.LocalMinFacingDot, -0.5f, 0.95f);
		Out.LocalSwitchOffIntensity = FMath::Clamp(Out.LocalSwitchOffIntensity, 0.1f, 20.0f);
		Out.HeroPriorityBiasCm = FMath::Clamp(Out.HeroPriorityBiasCm, 0.0f, 900.0f);
		Out.IntensityFadeRate = FMath::Clamp(Out.IntensityFadeRate, 0.5f, 20.0f);
		Out.ColorFollowRate = FMath::Clamp(Out.ColorFollowRate, 0.5f, 20.0f);
		Out.FireBoostRadiusCm = FMath::Clamp(Out.FireBoostRadiusCm, 0.0f, 2000.0f);
		Out.FireBoostMax = FMath::Clamp(Out.FireBoostMax, 0.0f, 0.35f);
		Out.FireWarmMix = FMath::Clamp(Out.FireWarmMix, 0.0f, 0.30f);
		for (int32 I = 0; I < 4; ++I)
		{
			FSkyPortraitProfile& P = Out.Skies[I];
			P.AmbientSky = FMath::Clamp(P.AmbientSky, 0.0f, 2.0f);
			P.AmbientBounce = FMath::Clamp(P.AmbientBounce, 0.0f, 2.0f);
			P.LocalIntensity = FMath::Clamp(P.LocalIntensity, 0.0f, 5000.0f);
		}
		return true;
	}

	// ------------------------------------------------------------------ runtime state
	struct FSubject
	{
		TWeakObjectPtr<AActor> Actor;
		TWeakObjectPtr<USceneComponent> Root;
		FVector CenterOffset = FVector(0.0f, 0.0f, 105.0f);
		FString Label;
		bool bHero = false;
		int32 PrimitiveCount = 0;
	};

	struct FRuntime
	{
		TWeakObjectPtr<AThreeBodyWorldDirector> Director;
		TWeakObjectPtr<UWorld> World;
		FConfig Config;

		TWeakObjectPtr<UDirectionalLightComponent> SkyComp;
		TWeakObjectPtr<UDirectionalLightComponent> BounceComp;
		TWeakObjectPtr<UPointLightComponent> ReflectorComp;

		TArray<FSubject> Subjects;
		float ScanTimer = 0.0f;
		bool bScannedOnce = false;
		int32 TaggedTotal = -1;
		int32 TaggedHero = -1;
		int32 TaggedFigures = -1;
		int32 TaggedGuards = -1;
		int32 SubjectCount = -1;

		// Focus tracking.
		int32 FocusIndex = -1;
		TWeakObjectPtr<AActor> FocusActor;
		TWeakObjectPtr<USceneComponent> FocusRoot;
		FVector FocusOffset = FVector(0.0f, 0.0f, 105.0f);
		FString FocusLabel;
		bool bHasFocus = false;
		bool bLightLocInit = false;
		FVector CurrentLightPos = FVector::ZeroVector;
		FVector LastFocusCenter = FVector::ZeroVector;

		// Smoothed lighting state.
		float CurrentAmbientSky = 0.0f;
		float CurrentAmbientBounce = 0.0f;
		float CurrentLocalIntensity = 0.0f;
		FLinearColor CurrentSkyColor = FLinearColor::White;
		FLinearColor CurrentBounceColor = FLinearColor::White;
		FLinearColor CurrentLocalColor = FLinearColor::White;
		float CurrentEnableBlend = 0.0f;
		FVector CurrentSkyToLight = FVector(0.0f, 0.0f, 1.0f);
		FVector CurrentBounceToLight = FVector(0.0f, 0.0f, -1.0f);
		bool bAmbientDirInit = false;
		FVector AppliedSkyToLight = FVector::ZeroVector;
		FVector AppliedBounceToLight = FVector::ZeroVector;
		float AppliedSkyIntensity = -1.0f;
		float AppliedBounceIntensity = -1.0f;
		float AppliedLocalIntensity = -1.0f;
		FLinearColor AppliedSkyColor = FLinearColor(-1.0f, -1.0f, -1.0f, 1.0f);
		FLinearColor AppliedBounceColor = FLinearColor(-1.0f, -1.0f, -1.0f, 1.0f);
		FLinearColor AppliedLocalColor = FLinearColor(-1.0f, -1.0f, -1.0f, 1.0f);

		// Diagnostics / lifecycle.
		int32 LastLoggedSky = -1;
		bool bLastPreview = false;
		bool bLastCvarEnabled = true;
		bool bLoggedActive = false;
		bool bOwnsCVar = false;
		int32 TickCount = 0;
	};

	inline TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>>& RuntimeMap()
	{
		static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>>* Map =
			new TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>>();
		return *Map;
	}

	inline TSharedPtr<FRuntime> FindRuntime(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return nullptr;
		TSharedPtr<FRuntime>* Found = RuntimeMap().Find(TWeakObjectPtr<AThreeBodyWorldDirector>(Director));
		return Found ? *Found : nullptr;
	}

	inline const TCHAR* CharacterTagName() { return TEXT("PortraitLightCharacter"); }
	inline const TCHAR* FigureRootTagName() { return TEXT("PortraitLightFigureRoot"); }
	inline const TCHAR* ConsoleVarName() { return TEXT("pl.PortraitLight.Enable"); }
	inline void EnsureWorldCleanupDelegate();
	inline const TCHAR* SkyLabel(int32 SkyIdx)
	{
		switch (SkyIdx)
		{
		case 0: return TEXT("dusk");
		case 1: return TEXT("night");
		case 2: return TEXT("heat");
		case 3: return TEXT("blue");
		default: return TEXT("unknown");
		}
	}

	inline bool ColorsClose(const FLinearColor& A, const FLinearColor& B, float Tol)
	{
		return FMath::Abs(A.R - B.R) <= Tol && FMath::Abs(A.G - B.G) <= Tol && FMath::Abs(A.B - B.B) <= Tol;
	}

	// ------------------------------------------------------------------ character tagging / channel setup
	inline bool MarkCharacterPrimitive(UPrimitiveComponent* P)
	{
		if (!P) return false;
		// Character capsules are the only non-visual primitive under the pawn; leave them untouched.
		if (P->GetClass()->GetName().Contains(TEXT("Capsule"))) return false;
		const FName Tag(CharacterTagName());
		if (!P->ComponentTags.Contains(Tag)) P->ComponentTags.AddUnique(Tag);
		// Keep channel 0 (sun/fill/sky/fire/env/preview lights) and add channel 1 (PortraitLight only).
		P->SetLightingChannels(true, true, false);
		return true;
	}

	inline void MarkCharacterTree(USceneComponent* Root, int32& OutPrimitiveCount)
	{
		OutPrimitiveCount = 0;
		if (!Root) return;
		TArray<USceneComponent*> Children;
		Root->GetChildrenComponents(true, Children);
		if (UPrimitiveComponent* RootPrim = Cast<UPrimitiveComponent>(Root))
		{
			if (MarkCharacterPrimitive(RootPrim)) ++OutPrimitiveCount;
		}
		for (USceneComponent* Child : Children)
		{
			if (!Child) continue;
			if (UPrimitiveComponent* Prim = Cast<UPrimitiveComponent>(Child))
			{
				if (MarkCharacterPrimitive(Prim)) ++OutPrimitiveCount;
			}
		}
	}

	/** Called from CreateFigure() right after a figure root is built; tags the full attached tree. */
	inline void TagFigureRoot(USceneComponent* Root, int32 FigureIndex)
	{
		if (!Root) return;
		Root->ComponentTags.AddUnique(FName(FigureRootTagName()));
		const FString RoleTag = FString::Printf(TEXT("PortraitLightFigure_%d"), FigureIndex);
		Root->ComponentTags.AddUnique(FName(*RoleTag));
		int32 Count = 0;
		MarkCharacterTree(Root, Count);
	}

	inline void RefreshSubjects(FRuntime& RT, AThreeBodyWorldDirector* Director, APlayerController* PC)
	{
		const TWeakObjectPtr<AActor> OldFocusActor = RT.FocusActor;
		const TWeakObjectPtr<USceneComponent> OldFocusRoot = RT.FocusRoot;
		const bool bHadFocus = RT.bHasFocus;
		RT.Subjects.Reset();
		int32 Total = 0;
		int32 HeroCount = 0;
		int32 FigureCount = 0;
		int32 GuardCount = 0;

		auto AddSubject = [&RT](TWeakObjectPtr<AActor> Actor, TWeakObjectPtr<USceneComponent> Root,
			const FVector& Offset, const FString& Label, bool bHero, int32 PrimCount)
		{
			FSubject S;
			S.Actor = Actor;
			S.Root = Root;
			S.CenterOffset = Offset;
			S.Label = Label;
			S.bHero = bHero;
			S.PrimitiveCount = PrimCount;
			RT.Subjects.Add(MoveTemp(S));
		};

		// Player hero: components appear asynchronously after BeginPlay, so mark the tree on every scan.
		APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (Pawn)
		{
			int32 Count = 0;
			MarkCharacterTree(Pawn->GetRootComponent(), Count);
			AddSubject(Pawn, Pawn->GetRootComponent(), FVector(0.0f, 0.0f, 18.0f), TEXT("Hero"), true, Count);
			HeroCount += Count;
		}

		TArray<UActorComponent*> Comps;
		Director->GetComponents(Comps);
		TSet<USceneComponent*> SeenRoots;

		// Figures tagged by TagFigureRoot(): Wenwang(0), Follower/Bo(1), King(2).
		for (UActorComponent* AC : Comps)
		{
			USceneComponent* SC = Cast<USceneComponent>(AC);
			if (!SC || SC->GetOwner() != Director) continue;
			if (!SC->ComponentTags.Contains(FName(FigureRootTagName()))) continue;
			if (SeenRoots.Contains(SC)) continue;
			SeenRoots.Add(SC);
			FString Label = TEXT("Figure");
			for (int32 I = 0; I < 4; ++I)
			{
				const FName RoleTag(*FString::Printf(TEXT("PortraitLightFigure_%d"), I));
				if (SC->ComponentTags.Contains(RoleTag))
				{
					Label = (I == 0) ? TEXT("Wenwang") : (I == 1) ? TEXT("FollowerBo") : (I == 2) ? TEXT("King") : TEXT("GuardFigure");
					break;
				}
			}
			int32 Count = 0;
			MarkCharacterTree(SC, Count);
			AddSubject(nullptr, SC, FVector(0.0f, 0.0f, 105.0f), Label, false, Count);
			FigureCount += Count;
		}

		// Guards: SkeletalMesh components named <Id>_Body owned by Director; tag their root subtree once present.
		for (UActorComponent* AC : Comps)
		{
			USkeletalMeshComponent* Skel = Cast<USkeletalMeshComponent>(AC);
			if (!Skel || Skel->GetOwner() != Director) continue;
			if (!Skel->GetName().EndsWith(TEXT("_Body"))) continue;
			USceneComponent* GuardRoot = Skel->GetAttachParent();
			while (GuardRoot && GuardRoot->GetAttachParent() && GuardRoot->GetAttachParent() != Director->GetRootComponent())
			{
				GuardRoot = GuardRoot->GetAttachParent();
			}
			if (!GuardRoot) GuardRoot = Skel;
			if (SeenRoots.Contains(GuardRoot)) continue;
			SeenRoots.Add(GuardRoot);
			FString Id = GuardRoot->GetName();
			Id.RemoveFromEnd(TEXT("_Root"));
			int32 Count = 0;
			MarkCharacterTree(GuardRoot, Count);
			AddSubject(nullptr, GuardRoot, FVector(0.0f, 0.0f, 105.0f), FString::Printf(TEXT("Guard:%s"), *Id), false, Count);
			GuardCount += Count;
		}

		Total = HeroCount + FigureCount + GuardCount;
		const bool bChanged = !RT.bScannedOnce || Total != RT.TaggedTotal || HeroCount != RT.TaggedHero
			|| FigureCount != RT.TaggedFigures || GuardCount != RT.TaggedGuards
			|| RT.Subjects.Num() != RT.SubjectCount;
		RT.bScannedOnce = true;
		RT.TaggedTotal = Total;
		RT.TaggedHero = HeroCount;
		RT.TaggedFigures = FigureCount;
		RT.TaggedGuards = GuardCount;
		RT.SubjectCount = RT.Subjects.Num();
		if (bChanged)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_TAGGED subjects=%d primitives=%d hero=%d figures=%d guards=%d channel=1 preserve_channel0=1"),
				RT.SubjectCount, RT.TaggedTotal, RT.TaggedHero, RT.TaggedFigures, RT.TaggedGuards);
			// Preserve focus across rescans when the same subject is still present (no dip on async load).
			if (bHadFocus)
			{
				int32 NewIdx = -1;
				for (int32 I = 0; I < RT.Subjects.Num(); ++I)
				{
					const FSubject& S = RT.Subjects[I];
					const bool bActorMatch = !OldFocusActor.IsValid() || S.Actor == OldFocusActor;
					const bool bRootMatch = !OldFocusRoot.IsValid() || S.Root == OldFocusRoot;
					if ((OldFocusActor.IsValid() || OldFocusRoot.IsValid()) && bActorMatch && bRootMatch)
					{
						NewIdx = I;
						break;
					}
				}
				if (NewIdx >= 0)
				{
					RT.FocusIndex = NewIdx;
				}
				else
				{
					RT.FocusIndex = -1;
					RT.bHasFocus = false;
				}
			}
		}
	}

	// ------------------------------------------------------------------ light construction
	inline void ConfigureDirectionalLight(UDirectionalLightComponent* D, float SpecularScale, float SourceAngleDeg)
	{
		if (!D) return;
		D->SetCastShadows(false);
		D->SetCastVolumetricShadow(false);
		D->SetAffectReflection(false);
		D->SetAffectGlobalIllumination(false);
		D->SetAtmosphereSunLight(false);
		D->SetDynamicShadowDistanceMovableLight(0.0f);
		D->SetDynamicShadowCascades(0);
		D->SetForwardShadingPriority(0);
		D->SetLightSourceAngle(SourceAngleDeg);
		D->SetVolumetricScatteringIntensity(0.0f);
		D->SetIndirectLightingIntensity(0.0f);
		D->SetSpecularScale(SpecularScale);
		D->SetLightingChannels(false, true, false);
		D->SetLightColor(FLinearColor::White, false);
		D->SetIntensity(0.0f);
	}

	inline void ConfigurePointLight(UPointLightComponent* L, const FConfig& C)
	{
		if (!L) return;
		L->SetCastShadows(false);
		L->SetCastVolumetricShadow(false);
		L->SetAffectReflection(false);
		L->SetAffectGlobalIllumination(false);
		L->SetVolumetricScatteringIntensity(0.0f);
		L->SetIndirectLightingIntensity(0.0f);
		L->SetSpecularScale(C.LocalSpecularScale);
		L->SetAttenuationRadius(C.LocalRadiusCm);
		L->SetSourceRadius(C.LocalSourceRadiusCm);
		L->SetSoftSourceRadius(C.LocalSoftSourceRadiusCm);
		L->SetUseInverseSquaredFalloff(true);
		L->SetLightingChannels(false, true, false);
		L->SetLightColor(FLinearColor::White, false);
		L->SetIntensity(0.0f);
	}

	inline void Build(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		EnsureWorldCleanupDelegate();
		TSharedPtr<FRuntime> RT = MakeShared<FRuntime>();
		const bool bConfigLoaded = LoadConfig(RT->Config);
		RT->Director = Director;
		RT->World = Director->GetWorld();
		RuntimeMap().Add(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), RT);

		USceneComponent* Root = Director->GetRootComponent();
		UDirectionalLightComponent* SkyD = NewObject<UDirectionalLightComponent>(Director, FName(TEXT("PortraitLight_SkyWrap")));
		if (SkyD)
		{
			SkyD->SetMobility(EComponentMobility::Movable);
			SkyD->SetupAttachment(Root);
			SkyD->RegisterComponent();
			ConfigureDirectionalLight(SkyD, RT->Config.SkySpecularScale, RT->Config.DirectionalSourceAngleDeg);
			RT->SkyComp = SkyD;
		}
		UDirectionalLightComponent* BounceD = NewObject<UDirectionalLightComponent>(Director, FName(TEXT("PortraitLight_GroundBounce")));
		if (BounceD)
		{
			BounceD->SetMobility(EComponentMobility::Movable);
			BounceD->SetupAttachment(Root);
			BounceD->RegisterComponent();
			ConfigureDirectionalLight(BounceD, RT->Config.BounceSpecularScale, RT->Config.DirectionalSourceAngleDeg);
			RT->BounceComp = BounceD;
		}
		UPointLightComponent* Reflector = NewObject<UPointLightComponent>(Director, FName(TEXT("PortraitLight_Reflector")));
		if (Reflector)
		{
			Reflector->SetMobility(EComponentMobility::Movable);
			Reflector->SetupAttachment(Root);
			Reflector->RegisterComponent();
			ConfigurePointLight(Reflector, RT->Config);
			Reflector->SetWorldLocation(FVector(0.0f, 0.0f, -10000.0f));
			RT->ReflectorComp = Reflector;
		}

		if (!IConsoleManager::Get().FindConsoleVariable(ConsoleVarName()))
		{
			IConsoleManager::Get().RegisterConsoleVariable(ConsoleVarName(), 1,
				TEXT("ThreeBody character-only portrait fill (1=on default, 0=off for A/B/emergency)."), ECVF_Default);
			RT->bOwnsCVar = true;
		}

		const FSkyPortraitProfile& P0 = RT->Config.Skies[0];
		RT->CurrentSkyColor = P0.SkyColor;
		RT->CurrentBounceColor = P0.BounceColor;
		RT->CurrentLocalColor = P0.LocalColor;

		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_BUILD enabled=%d config_loaded=%d path=%s channel=1 preserve_channel0=1 lights=3 shadows=0 volumetric=0 indirect=0 sky_spec=%.3f bounce_spec=%.3f local_spec=%.3f local_radius_cm=%.0f source_r_cm=%.0f soft_r_cm=%.0f fade_cm=%.0f..%.0f suppress_guard_preview=%d"),
			RT->Config.bEnabled ? 1 : 0, bConfigLoaded ? 1 : 0, *RT->Config.SourcePath,
			RT->Config.SkySpecularScale, RT->Config.BounceSpecularScale, RT->Config.LocalSpecularScale,
			RT->Config.LocalRadiusCm, RT->Config.LocalSourceRadiusCm, RT->Config.LocalSoftSourceRadiusCm,
			RT->Config.LocalFadeStartCm, RT->Config.LocalFadeEndCm, RT->Config.bSuppressInGuardPreview ? 1 : 0);
	}

	// ------------------------------------------------------------------ per-frame update
	inline bool SubjectVisible(const FSubject& S)
	{
		if (S.bHero)
		{
			AActor* Actor = S.Actor.Get();
			if (!Actor) return false;
			if (const AThreeBodyCharacter* Hero = Cast<AThreeBodyCharacter>(Actor))
			{
				if (Hero->IsFlying()) return false;
			}
			return true;
		}
		const USceneComponent* Root = S.Root.Get();
		return Root && Root->IsVisible();
	}

	inline bool SubjectCenter(const FSubject& S, FVector& OutCenter)
	{
		if (const USceneComponent* Root = S.Root.Get())
		{
			OutCenter = Root->GetComponentLocation() + S.CenterOffset;
			return true;
		}
		if (const AActor* Actor = S.Actor.Get())
		{
			OutCenter = Actor->GetActorLocation() + S.CenterOffset;
			return true;
		}
		return false;
	}

	inline float ComputeFireFactor(FRuntime& RT, AThreeBodyWorldDirector* Director, const FVector& Center, float& OutWarmAlpha)
	{
		OutWarmAlpha = 0.0f;
		if (!Director || RT.Config.FireBoostRadiusCm <= 1.0f) return 1.0f;
		float Best = 0.0f;
		const float Radius = RT.Config.FireBoostRadiusCm;
		for (int32 I = 0; I < ThreeBodyWorldData::NumFires; ++I)
		{
			if (!Director->IsFireLit(I)) continue;
			const FVector FirePos = Director->FireLocationCm(I) + FVector(0.0f, 0.0f, 70.0f);
			const float Dist = FVector::Dist(Center, FirePos);
			if (Dist >= Radius) continue;
			const float T = 1.0f - Dist / Radius;
			const float Alpha = T * T * (3.0f - 2.0f * T);
			if (Alpha > Best) Best = Alpha;
		}
		OutWarmAlpha = Best;
		return 1.0f + RT.Config.FireBoostMax * Best;
	}

	inline void Tick(AThreeBodyWorldDirector* Director, float Time, float DeltaTime, const FVector& FocusCm)
	{
		TSharedPtr<FRuntime> RT = FindRuntime(Director);
		if (!RT.IsValid()) return;
		(void)Time;
		(void)FocusCm;
		UWorld* World = Director ? Director->GetWorld() : nullptr;
		if (!World) return;
		APlayerController* PC = World->GetFirstPlayerController();
		if (!PC || !PC->PlayerCameraManager) return;

		const float Dt = FMath::Clamp(DeltaTime, 0.0f, 0.1f);
		const FVector CamLoc = PC->PlayerCameraManager->GetCameraLocation();
		const FRotator CamRot = PC->PlayerCameraManager->GetCameraRotation();
		const FVector CamFwd = CamRot.Vector();
		const FVector Up(0.0f, 0.0f, 1.0f);
		const FConfig& Cfg = RT->Config;

		// ---- periodic subject / component scan ----
		RT->ScanTimer += Dt;
		if (!RT->bScannedOnce || RT->ScanTimer >= 0.35f)
		{
			RT->ScanTimer = 0.0f;
			RefreshSubjects(*RT, Director, PC);
		}

		// ---- sky / cvar / preview state ----
		const int32 SkyIdx = FMath::Clamp(static_cast<int32>(Director->GetAppliedSky()), 0, 3);
		const FSkyPortraitProfile& Profile = Cfg.Skies[SkyIdx];
		bool bCvarEnabled = true;
		if (const IConsoleVariable* CV = IConsoleManager::Get().FindConsoleVariable(ConsoleVarName()))
		{
			bCvarEnabled = CV->GetInt() != 0;
		}
		const bool bPreview = Cfg.bSuppressInGuardPreview && ThreeBodyGuardPass01::IsPreviewActive(Director);
		const bool bWanted = Cfg.bEnabled && bCvarEnabled && !bPreview;

		const float BlendAlpha = 1.0f - FMath::Exp(-Cfg.IntensityFadeRate * Dt);
		RT->CurrentEnableBlend = FMath::Lerp(RT->CurrentEnableBlend, bWanted ? 1.0f : 0.0f, BlendAlpha);
		if (bWanted && RT->CurrentEnableBlend > 0.998f) RT->CurrentEnableBlend = 1.0f;
		if (!bWanted && RT->CurrentEnableBlend < 0.002f) RT->CurrentEnableBlend = 0.0f;

		// Profile values follow sky changes smoothly (no pop when cycling weather).
		const float ValAlpha = 1.0f - FMath::Exp(-Cfg.IntensityFadeRate * Dt);
		const float ColAlpha = 1.0f - FMath::Exp(-Cfg.ColorFollowRate * Dt);
		RT->CurrentAmbientSky = FMath::Lerp(RT->CurrentAmbientSky, Profile.AmbientSky, ValAlpha);
		RT->CurrentAmbientBounce = FMath::Lerp(RT->CurrentAmbientBounce, Profile.AmbientBounce, ValAlpha);
		RT->CurrentSkyColor = FMath::Lerp(RT->CurrentSkyColor, Profile.SkyColor, ColAlpha);
		RT->CurrentBounceColor = FMath::Lerp(RT->CurrentBounceColor, Profile.BounceColor, ColAlpha);
		RT->CurrentLocalColor = FMath::Lerp(RT->CurrentLocalColor, Profile.LocalColor, ColAlpha);

		// ---- focus selection (nearest in-frame character; hero gets a soft priority bias) ----
		int32 BestIdx = -1;
		float BestScore = TNumericLimits<float>::Max();
		float BestDist = 0.0f;
		FVector BestCenter = FVector::ZeroVector;
		if (!bPreview)
		{
			for (int32 I = 0; I < RT->Subjects.Num(); ++I)
			{
				const FSubject& S = RT->Subjects[I];
				if (!SubjectVisible(S)) continue;
				FVector Center;
				if (!SubjectCenter(S, Center)) continue;
				const float Dist = FVector::Dist(CamLoc, Center);
				if (Dist > Cfg.LocalFadeEndCm || Dist < 40.0f) continue;
				const FVector To = (Center - CamLoc) / Dist;
				const float Align = FVector::DotProduct(CamFwd, To);
				if (Align < Cfg.LocalMinFacingDot) continue;
				const float Score = Dist - Align * 80.0f - (S.bHero ? Cfg.HeroPriorityBiasCm : 0.0f);
				if (Score < BestScore)
				{
					BestScore = Score;
					BestIdx = I;
					BestDist = Dist;
					BestCenter = Center;
				}
			}
		}

		// Local intensity damping with a clean cross-fade when the focus subject changes.
		float LocalTarget = Profile.LocalIntensity;
		float LocalRate = Cfg.IntensityFadeRate;
		float WarmAlpha = 0.0f;
		bool bAdoptFocus = false;
		if (bPreview || !bWanted)
		{
			LocalTarget = 0.0f;
			LocalRate = Cfg.LocalFocusFadeRate;
		}
		else if (BestIdx >= 0)
		{
			const bool bSameFocus = RT->bHasFocus && RT->FocusIndex == BestIdx;
			if (bSameFocus)
			{
				const float FadeT = FMath::Clamp((Cfg.LocalFadeEndCm - BestDist) / FMath::Max(1.0f, Cfg.LocalFadeEndCm - Cfg.LocalFadeStartCm), 0.0f, 1.0f);
				const float DistWeight = FadeT * FadeT * (3.0f - 2.0f * FadeT);
				const float FireFactor = ComputeFireFactor(*RT, Director, BestCenter, WarmAlpha);
				LocalTarget = Profile.LocalIntensity * DistWeight * FireFactor;
				LocalRate = Cfg.IntensityFadeRate;
			}
			else
			{
				// Different subject or no focus yet: fade out current light first if still visible.
				if (!RT->bHasFocus || RT->CurrentLocalIntensity <= Cfg.LocalSwitchOffIntensity)
				{
					bAdoptFocus = true;
					LocalTarget = 0.0f;
					LocalRate = Cfg.LocalFocusFadeRate;
				}
				else
				{
					LocalTarget = 0.0f;
					LocalRate = Cfg.LocalFocusFadeRate;
				}
			}
		}
		else
		{
			LocalTarget = 0.0f;
			LocalRate = Cfg.IntensityFadeRate;
			if (RT->CurrentLocalIntensity < 0.05f) RT->bHasFocus = false;
		}

		if (bAdoptFocus && BestIdx >= 0 && RT->Subjects.IsValidIndex(BestIdx))
		{
			const FSubject& S = RT->Subjects[BestIdx];
			RT->FocusIndex = BestIdx;
			RT->FocusActor = S.Actor;
			RT->FocusRoot = S.Root;
			RT->FocusOffset = S.CenterOffset;
			RT->FocusLabel = S.Label;
			RT->bHasFocus = true;
			RT->CurrentLocalIntensity = 0.0f;
			RT->bLightLocInit = false;
			// Recompute target for the newly adopted subject.
			const float FadeT = FMath::Clamp((Cfg.LocalFadeEndCm - BestDist) / FMath::Max(1.0f, Cfg.LocalFadeEndCm - Cfg.LocalFadeStartCm), 0.0f, 1.0f);
			const float DistWeight = FadeT * FadeT * (3.0f - 2.0f * FadeT);
			const float FireFactor = ComputeFireFactor(*RT, Director, BestCenter, WarmAlpha);
			LocalTarget = Profile.LocalIntensity * DistWeight * FireFactor;
			LocalRate = Cfg.IntensityFadeRate;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_FOCUS subject=%s dist_cm=%.0f weight=%.3f local_target=%.1f primitives=%d"),
				*RT->FocusLabel, BestDist, DistWeight, LocalTarget, S.PrimitiveCount);
		}
		RT->CurrentLocalIntensity = FMath::Lerp(RT->CurrentLocalIntensity, LocalTarget, 1.0f - FMath::Exp(-LocalRate * Dt));
		if (RT->CurrentLocalIntensity < 0.02f && LocalTarget <= 0.0f) RT->CurrentLocalIntensity = 0.0f;

		// Resolve current focus center for light / ambient direction.
		FVector FocusCenter = RT->LastFocusCenter;
		bool bFocusValid = false;
		if (RT->bHasFocus)
		{
			if (RT->FocusRoot.IsValid())
			{
				FocusCenter = RT->FocusRoot->GetComponentLocation() + RT->FocusOffset;
				bFocusValid = true;
			}
			else if (RT->FocusActor.IsValid())
			{
				FocusCenter = RT->FocusActor->GetActorLocation() + RT->FocusOffset;
				bFocusValid = true;
			}
		}
		if (bFocusValid) RT->LastFocusCenter = FocusCenter;

		// ---- camera-hemisphere ambient directions ----
		FVector AmbientAnchor = bFocusValid ? FocusCenter : (CamLoc + CamFwd * 400.0f);
		FVector CamToSubject = AmbientAnchor - CamLoc;
		CamToSubject.Z = 0.0f;
		if (!CamToSubject.Normalize())
		{
			CamToSubject = FVector(CamFwd.X, CamFwd.Y, 0.0f);
			if (!CamToSubject.Normalize()) CamToSubject = FVector(1.0f, 0.0f, 0.0f);
		}
		// ToLight vectors: from subject back toward the camera-side hemisphere (sky) / ground (bounce).
		const FVector TargetSkyToLight = (-CamToSubject * Cfg.SkyTowardCameraWeight + Up * Cfg.SkyUpWeight).GetSafeNormal();
		const FVector TargetBounceToLight = (-CamToSubject * Cfg.BounceTowardCameraWeight - Up * Cfg.BounceDownWeight).GetSafeNormal();
		if (!RT->bAmbientDirInit)
		{
			RT->CurrentSkyToLight = TargetSkyToLight;
			RT->CurrentBounceToLight = TargetBounceToLight;
			RT->bAmbientDirInit = true;
		}
		else
		{
			const float DirAlpha = 1.0f - FMath::Exp(-Cfg.AmbientFollowRate * Dt);
			FVector NewSky = FMath::Lerp(RT->CurrentSkyToLight, TargetSkyToLight, DirAlpha);
			FVector NewBounce = FMath::Lerp(RT->CurrentBounceToLight, TargetBounceToLight, DirAlpha);
			RT->CurrentSkyToLight = NewSky.GetSafeNormal();
			RT->CurrentBounceToLight = NewBounce.GetSafeNormal();
			if (RT->CurrentSkyToLight.IsNearlyZero()) RT->CurrentSkyToLight = TargetSkyToLight;
			if (RT->CurrentBounceToLight.IsNearlyZero()) RT->CurrentBounceToLight = TargetBounceToLight;
		}

		// ---- local point reflector position ----
		if (UDirectionalLightComponent* SkyComp = RT->SkyComp.Get())
		{
			const FVector Forward = -RT->CurrentSkyToLight;
			if (!Forward.Equals(RT->AppliedSkyToLight, 1.0e-4f))
			{
				SkyComp->SetWorldRotation(Forward.Rotation());
				RT->AppliedSkyToLight = Forward;
			}
		}
		if (UDirectionalLightComponent* BounceComp = RT->BounceComp.Get())
		{
			const FVector Forward = -RT->CurrentBounceToLight;
			if (!Forward.Equals(RT->AppliedBounceToLight, 1.0e-4f))
			{
				BounceComp->SetWorldRotation(Forward.Rotation());
				RT->AppliedBounceToLight = Forward;
			}
		}
		if (UPointLightComponent* Reflector = RT->ReflectorComp.Get())
		{
			if (bFocusValid)
			{
				FVector ToCam = CamLoc - FocusCenter;
				ToCam.Z = 0.0f;
				FVector ToCamXZ = ToCam.GetSafeNormal();
				if (ToCamXZ.IsNearlyZero()) ToCamXZ = CamToSubject * -1.0f;
				const FVector Right = FVector(-ToCamXZ.Y, ToCamXZ.X, 0.0f);
				const FVector DesiredPos = FocusCenter + ToCamXZ * Cfg.LocalTowardCameraCm + Right * Cfg.LocalRightCm + Up * Cfg.LocalUpCm;
				if (!RT->bLightLocInit || FVector::Dist(RT->CurrentLightPos, DesiredPos) > Cfg.LocalSnapDistanceCm)
				{
					RT->CurrentLightPos = DesiredPos;
					RT->bLightLocInit = true;
				}
				else
				{
					RT->CurrentLightPos = FMath::VInterpTo(RT->CurrentLightPos, DesiredPos, Dt, Cfg.LocalFollowRate);
				}
				Reflector->SetWorldLocation(RT->CurrentLightPos);
			}
			else
			{
				RT->bLightLocInit = false;
			}
		}

		// ---- final intensities / colors (channel 1 only) ----
		const float FinalEnable = RT->CurrentEnableBlend;
		const float SkyI = RT->CurrentAmbientSky * FinalEnable;
		const float BounceI = RT->CurrentAmbientBounce * FinalEnable;
		float LocalI = RT->CurrentLocalIntensity * FinalEnable;
		if (FinalEnable <= 0.0f || (LocalTarget <= 0.0f && RT->CurrentLocalIntensity <= 0.0f)) LocalI = 0.0f;
		if (LocalI < 0.02f) LocalI = 0.0f;

		FLinearColor LocalColor = RT->CurrentLocalColor;
		if (WarmAlpha > 0.0f)
		{
			LocalColor = FMath::Lerp(LocalColor, Cfg.FireWarmColor, Cfg.FireWarmMix * WarmAlpha);
		}

		if (UDirectionalLightComponent* SkyComp = RT->SkyComp.Get())
		{
			if (!ColorsClose(RT->AppliedSkyColor, RT->CurrentSkyColor, 0.0015f))
			{
				SkyComp->SetLightColor(RT->CurrentSkyColor, false);
				RT->AppliedSkyColor = RT->CurrentSkyColor;
			}
			if (FMath::Abs(RT->AppliedSkyIntensity - SkyI) > 0.0005f)
			{
				SkyComp->SetIntensity(SkyI);
				RT->AppliedSkyIntensity = SkyI;
			}
		}
		if (UDirectionalLightComponent* BounceComp = RT->BounceComp.Get())
		{
			if (!ColorsClose(RT->AppliedBounceColor, RT->CurrentBounceColor, 0.0015f))
			{
				BounceComp->SetLightColor(RT->CurrentBounceColor, false);
				RT->AppliedBounceColor = RT->CurrentBounceColor;
			}
			if (FMath::Abs(RT->AppliedBounceIntensity - BounceI) > 0.0005f)
			{
				BounceComp->SetIntensity(BounceI);
				RT->AppliedBounceIntensity = BounceI;
			}
		}
		if (UPointLightComponent* Reflector = RT->ReflectorComp.Get())
		{
			if (!ColorsClose(RT->AppliedLocalColor, LocalColor, 0.0015f))
			{
				Reflector->SetLightColor(LocalColor, false);
				RT->AppliedLocalColor = LocalColor;
			}
			if (FMath::Abs(RT->AppliedLocalIntensity - LocalI) > 0.02f)
			{
				Reflector->SetIntensity(LocalI);
				RT->AppliedLocalIntensity = LocalI;
			}
		}

		// ---- state-change logging (no per-frame spam) ----
		if (RT->LastLoggedSky != SkyIdx)
		{
			RT->LastLoggedSky = SkyIdx;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_SKY sky=%s ambient_sky=%.3f ambient_bounce=%.3f local_intensity=%.1f sky_color=(%.2f,%.2f,%.2f) bounce_color=(%.2f,%.2f,%.2f) local_color=(%.2f,%.2f,%.2f)"),
				SkyLabel(SkyIdx), Profile.AmbientSky, Profile.AmbientBounce, Profile.LocalIntensity,
				Profile.SkyColor.R, Profile.SkyColor.G, Profile.SkyColor.B,
				Profile.BounceColor.R, Profile.BounceColor.G, Profile.BounceColor.B,
				Profile.LocalColor.R, Profile.LocalColor.G, Profile.LocalColor.B);
		}
		if (RT->bLastPreview != bPreview)
		{
			RT->bLastPreview = bPreview;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_SUPPRESS active=%d reason=%s"), bPreview ? 1 : 0, bPreview ? TEXT("guard_preview") : TEXT("none"));
		}
		if (RT->bLastCvarEnabled != bCvarEnabled)
		{
			RT->bLastCvarEnabled = bCvarEnabled;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_CVAR enabled=%d"), bCvarEnabled ? 1 : 0);
		}
		if (!RT->bLoggedActive && (SkyI + BounceI + LocalI) > 0.05f)
		{
			RT->bLoggedActive = true;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_ACTIVE sky=%.3f bounce=%.3f local=%.1f focus=%s subjects=%d primitives=%d channel_mask=0x2 shadows=0"),
				SkyI, BounceI, LocalI, RT->FocusLabel.IsEmpty() ? TEXT("None") : *RT->FocusLabel, RT->SubjectCount, RT->TaggedTotal);
		}
		RT->TickCount++;
	}

	// ------------------------------------------------------------------ lifecycle
	inline void ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector> Key, bool bDestroyVisuals)
	{
		TSharedPtr<FRuntime> RT;
		if (!RuntimeMap().RemoveAndCopyValue(Key, RT) || !RT.IsValid()) return;
		if (bDestroyVisuals)
		{
			if (UDirectionalLightComponent* SkyComp = RT->SkyComp.Get())
			{
				if (IsValid(SkyComp)) SkyComp->DestroyComponent();
			}
			if (UDirectionalLightComponent* BounceComp = RT->BounceComp.Get())
			{
				if (IsValid(BounceComp)) BounceComp->DestroyComponent();
			}
			if (UPointLightComponent* Reflector = RT->ReflectorComp.Get())
			{
				if (IsValid(Reflector)) Reflector->DestroyComponent();
			}
		}
		if (RT->bOwnsCVar)
		{
			if (IConsoleManager::Get().FindConsoleVariable(ConsoleVarName()))
			{
				IConsoleManager::Get().UnregisterConsoleObject(ConsoleVarName(), false);
			}
			RT->bOwnsCVar = false;
		}
		RT->SkyComp.Reset();
		RT->BounceComp.Reset();
		RT->ReflectorComp.Reset();
		RT->Subjects.Reset();
		RT->FocusActor.Reset();
		RT->FocusRoot.Reset();
		RT->Director.Reset();
		RT->World.Reset();
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyPortraitLight: PL_RELEASE destroy=%d world_cleanup=%d"), bDestroyVisuals ? 1 : 0, bDestroyVisuals ? 0 : 1);
	}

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

	inline void ResetDirector(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		ReleaseRuntime(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), true);
	}
}
