#pragma once

// ThreeBodyHemDynamics: per-instance ChaosCloth runtime tuning for HeroNext_Body.
//
// Design constraints honored by this file:
//   * No reflection types, no generated headers, no new UObject fields.
//   * No file-level variables, no static state, no destructors, no stored UObject pointers.
//   * No ChaosCloth / ClothingSystemRuntimeInterface link dependency:
//       - Engine already links USkeletalMeshComponent::GetClothingSimulationInteractor().
//       - UClothingSimulationInteractor::ClothingInteractors is header-inline data.
//       - Cloth/solver setters are invoked through existing UE UFUNCTION reflection (ProcessEvent).
//   * Safe to merge into ThreeBodyHeroGuardPass.inl with one include + one call in TryBuildVisuals().
//   * Optional per-frame diagnostic hook (Sample) is inert unless diagnostics enabled via JSON.

#include "CoreMinimal.h"
#include "ThreeBody.h"
#include "Components/SkeletalMeshComponent.h"
#include "ClothingSystemRuntimeTypes.h"
#include "ClothingSimulationInteractor.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "UObject/UnrealType.h"
#include "UObject/Class.h"

namespace ThreeBodyHemDynamics
{
	// ------------------------------------------------------------------ 配置结构（非反射、仅栈上使用）
	struct FPreset
	{
		bool bEnabled = true;
		FString PresetName;
		FString Source;
		FString ClothInteractorName;
		bool bDiagnosticsEnable = false;

		bool bHasWind = false;
		FVector2D Drag = FVector2D(0.0, 0.0);
		FVector2D Lift = FVector2D(0.0, 0.0);
		FVector2D OuterDrag = FVector2D(0.0, 0.0);
		FVector2D OuterLift = FVector2D(0.0, 0.0);
		double AirDensityKgM3 = 1.225;
		FVector WindVelocityCmS = FVector::ZeroVector;

		bool bHasDamping = false;
		float DampingCoefficient = 0.12f;
		float LocalDampingCoefficient = 0.0f;

		bool bHasIterations = false;
		int32 Iterations = 1;
		bool bHasMaxIterations = false;
		int32 MaxIterations = 10;
		bool bHasSubsteps = false;
		int32 Substeps = 1;

		bool bHasCollision = false;
		float CollisionThickness = 3.0f;
		float FrictionCoefficient = 0.0f;
		bool bUseCCD = true;
		float SelfCollisionThickness = 2.0f;

		bool bHasAnimDrive = false;
		FVector2D AnimDriveStiffness = FVector2D(0.4, 1.0);
		FVector2D AnimDriveDamping = FVector2D(0.0, 1.0);

		bool bHasVelocityScale = false;
		FVector LinearVelocityScale = FVector(0.75, 0.75, 0.75);
		float AngularVelocityScale = 0.75f;
		float FictitiousAngularScale = 1.0f;

		bool bHasGravity = false;
		float GravityScale = 1.0f;
		bool bGravityOverride = false;
		FVector GravityOverride = FVector(0.0, 0.0, -980.665);

		bool bHasVelocityClamps = false;
		bool bEnableLinearVelocityClamping = false;
		FVector MaxLinearVelocity = FVector(1000.0, 1000.0, 1000.0);
		bool bEnableLinearAccelerationClamping = false;
		FVector MaxLinearAcceleration = FVector(60000.0, 60000.0, 60000.0);
		bool bEnableAngularVelocityClamping = false;
		float MaxAngularVelocity = 200.0f;
		bool bEnableAngularAccelerationClamping = false;
		float MaxAngularAcceleration = 12000.0f;
	};

	inline FString ConfigPath()
	{
		return FPaths::ProjectContentDir() / TEXT("Data/threebody-hem-dynamics.json");
	}

	inline FString DiagPath()
	{
		return FPaths::ProjectSavedDir() / TEXT("HemDynamics/hem_cloth_diag.ndjson");
	}

	inline FVector2D ClampVec2(const FVector2D& V, double Lo, double Hi)
	{
		return FVector2D(FMath::Clamp(V.X, Lo, Hi), FMath::Clamp(V.Y, Lo, Hi));
	}

	inline FVector ClampVec3(const FVector& V, double Lo, double Hi)
	{
		return FVector(FMath::Clamp(V.X, Lo, Hi), FMath::Clamp(V.Y, Lo, Hi), FMath::Clamp(V.Z, Lo, Hi));
	}

	// ------------------------------------------------------------------ JSON 辅助
	inline bool JsonNumber(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, double& Out)
	{
		return Obj.IsValid() && Obj->TryGetNumberField(Key, Out);
	}

	inline bool JsonVec2(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector2D& Out, bool& bPresent)
	{
		bPresent = false;
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 1) return false;
		double X = 0.0;
		double Y = 0.0;
		if (!(*Arr)[0].IsValid() || !(*Arr)[0]->TryGetNumber(X)) return false;
		if (Arr->Num() >= 2)
		{
			if (!(*Arr)[1].IsValid() || !(*Arr)[1]->TryGetNumber(Y)) return false;
		}
		else
		{
			Y = X;
		}
		Out = FVector2D(X, Y);
		bPresent = true;
		return true;
	}

	inline bool JsonVec3(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector& Out, bool& bPresent)
	{
		bPresent = false;
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 3) return false;
		double X = 0.0;
		double Y = 0.0;
		double Z = 0.0;
		if (!(*Arr)[0].IsValid() || !(*Arr)[0]->TryGetNumber(X)) return false;
		if (!(*Arr)[1].IsValid() || !(*Arr)[1]->TryGetNumber(Y)) return false;
		if (!(*Arr)[2].IsValid() || !(*Arr)[2]->TryGetNumber(Z)) return false;
		Out = FVector(X, Y, Z);
		bPresent = true;
		return true;
	}

	inline bool ParsePresetObject(const TSharedPtr<FJsonObject>& PresetObj, const FString& PresetName, const FString& PreferredCloth, bool bDiagEnable, FPreset& Out)
	{
		Out = FPreset();
		Out.PresetName = PresetName;
		Out.Source = TEXT("json");
		Out.ClothInteractorName = PreferredCloth;
		Out.bDiagnosticsEnable = bDiagEnable;
		if (!PresetObj.IsValid()) return false;

		const TSharedPtr<FJsonObject>* WindObj = nullptr;
		if (PresetObj->TryGetObjectField(TEXT("wind"), WindObj) && WindObj && WindObj->IsValid())
		{
			Out.bHasWind = true;
			bool bPresent = false;
			FVector2D V2 = FVector2D::ZeroVector;
			if (JsonVec2(*WindObj, TEXT("drag"), V2, bPresent)) Out.Drag = ClampVec2(V2, 0.0, 10.0);
			if (JsonVec2(*WindObj, TEXT("lift"), V2, bPresent)) Out.Lift = ClampVec2(V2, 0.0, 10.0);
			if (JsonVec2(*WindObj, TEXT("outer_drag"), V2, bPresent)) Out.OuterDrag = ClampVec2(V2, 0.0, 10.0);
			if (JsonVec2(*WindObj, TEXT("outer_lift"), V2, bPresent)) Out.OuterLift = ClampVec2(V2, 0.0, 10.0);
			double Density = 1.225;
			if (JsonNumber(*WindObj, TEXT("air_density_kg_m3"), Density)) Out.AirDensityKgM3 = FMath::Clamp(Density, 0.0, 10.0);
			FVector V3 = FVector::ZeroVector;
			if (JsonVec3(*WindObj, TEXT("wind_velocity_cm_s"), V3, bPresent))
			{
				Out.WindVelocityCmS = ClampVec3(V3, -2000.0, 2000.0);
			}
		}

		const TSharedPtr<FJsonObject>* DampObj = nullptr;
		if (PresetObj->TryGetObjectField(TEXT("damping"), DampObj) && DampObj && DampObj->IsValid())
		{
			Out.bHasDamping = true;
			double V = 0.0;
			if (JsonNumber(*DampObj, TEXT("coefficient"), V)) Out.DampingCoefficient = static_cast<float>(FMath::Clamp(V, 0.0, 1.0));
			if (JsonNumber(*DampObj, TEXT("local_coefficient"), V)) Out.LocalDampingCoefficient = static_cast<float>(FMath::Clamp(V, 0.0, 1.0));
		}

		const TSharedPtr<FJsonObject>* SolverObj = nullptr;
		if (PresetObj->TryGetObjectField(TEXT("solver"), SolverObj) && SolverObj && SolverObj->IsValid())
		{
			double V = 0.0;
			if (JsonNumber(*SolverObj, TEXT("iterations"), V))
			{
				Out.bHasIterations = true;
				Out.Iterations = FMath::Clamp(FMath::RoundToInt32(static_cast<float>(V)), 1, 16);
			}
			if (JsonNumber(*SolverObj, TEXT("max_iterations"), V))
			{
				Out.bHasMaxIterations = true;
				Out.MaxIterations = FMath::Clamp(FMath::RoundToInt32(static_cast<float>(V)), 1, 16);
			}
			if (JsonNumber(*SolverObj, TEXT("substeps"), V))
			{
				Out.bHasSubsteps = true;
				Out.Substeps = FMath::Clamp(FMath::RoundToInt32(static_cast<float>(V)), 1, 8);
			}
			if (Out.bHasIterations && Out.bHasMaxIterations && Out.MaxIterations < Out.Iterations)
			{
				Out.MaxIterations = Out.Iterations;
			}
		}

		const TSharedPtr<FJsonObject>* CollisionObj = nullptr;
		if (PresetObj->TryGetObjectField(TEXT("collision"), CollisionObj) && CollisionObj && CollisionObj->IsValid())
		{
			Out.bHasCollision = true;
			double V = 0.0;
			if (JsonNumber(*CollisionObj, TEXT("thickness"), V)) Out.CollisionThickness = static_cast<float>(FMath::Clamp(V, 0.0, 50.0));
			if (JsonNumber(*CollisionObj, TEXT("friction"), V)) Out.FrictionCoefficient = static_cast<float>(FMath::Clamp(V, 0.0, 1.0));
			(*CollisionObj)->TryGetBoolField(TEXT("use_ccd"), Out.bUseCCD);
			if (JsonNumber(*CollisionObj, TEXT("self_collision_thickness"), V)) Out.SelfCollisionThickness = static_cast<float>(FMath::Clamp(V, 0.0, 50.0));
		}

		const TSharedPtr<FJsonObject>* AnimObj = nullptr;
		if (PresetObj->TryGetObjectField(TEXT("anim_drive"), AnimObj) && AnimObj && AnimObj->IsValid())
		{
			Out.bHasAnimDrive = true;
			bool bPresent = false;
			FVector2D V2 = FVector2D::ZeroVector;
			if (JsonVec2(*AnimObj, TEXT("stiffness"), V2, bPresent)) Out.AnimDriveStiffness = ClampVec2(V2, 0.0, 1.0);
			if (JsonVec2(*AnimObj, TEXT("damping"), V2, bPresent)) Out.AnimDriveDamping = ClampVec2(V2, 0.0, 1.0);
		}

		const TSharedPtr<FJsonObject>* VelObj = nullptr;
		if (PresetObj->TryGetObjectField(TEXT("velocity_scale"), VelObj) && VelObj && VelObj->IsValid())
		{
			Out.bHasVelocityScale = true;
			bool bPresent = false;
			FVector V3 = FVector::ZeroVector;
			if (JsonVec3(*VelObj, TEXT("linear"), V3, bPresent)) Out.LinearVelocityScale = ClampVec3(V3, 0.0, 1.0);
			double V = 0.0;
			if (JsonNumber(*VelObj, TEXT("angular"), V)) Out.AngularVelocityScale = static_cast<float>(FMath::Clamp(V, 0.0, 1.0));
			if (JsonNumber(*VelObj, TEXT("fictitious_angular"), V)) Out.FictitiousAngularScale = static_cast<float>(FMath::Clamp(V, 0.0, 2.0));
		}

		const TSharedPtr<FJsonObject>* GravObj = nullptr;
		if (PresetObj->TryGetObjectField(TEXT("gravity"), GravObj) && GravObj && GravObj->IsValid())
		{
			Out.bHasGravity = true;
			double V = 0.0;
			if (JsonNumber(*GravObj, TEXT("scale"), V)) Out.GravityScale = static_cast<float>(FMath::Clamp(V, 0.0, 4.0));
			(*GravObj)->TryGetBoolField(TEXT("override"), Out.bGravityOverride);
			bool bPresent = false;
			FVector V3 = FVector::ZeroVector;
			if (JsonVec3(*GravObj, TEXT("override_vector_cm_s2"), V3, bPresent)) Out.GravityOverride = ClampVec3(V3, -4000.0, 4000.0);
		}

		const TSharedPtr<FJsonObject>* ClampObj = nullptr;
		if (PresetObj->TryGetObjectField(TEXT("velocity_clamps"), ClampObj) && ClampObj && ClampObj->IsValid())
		{
			Out.bHasVelocityClamps = true;
			double V = 0.0;
			bool bPresent = false;
			FVector V3 = FVector::ZeroVector;
			(*ClampObj)->TryGetBoolField(TEXT("enable_linear_velocity"), Out.bEnableLinearVelocityClamping);
			if (JsonVec3(*ClampObj, TEXT("max_linear_velocity_cm_s"), V3, bPresent)) Out.MaxLinearVelocity = ClampVec3(V3, 0.0, 1000000.0);
			(*ClampObj)->TryGetBoolField(TEXT("enable_linear_acceleration"), Out.bEnableLinearAccelerationClamping);
			if (JsonVec3(*ClampObj, TEXT("max_linear_acceleration_cm_s2"), V3, bPresent)) Out.MaxLinearAcceleration = ClampVec3(V3, 0.0, 10000000.0);
			(*ClampObj)->TryGetBoolField(TEXT("enable_angular_velocity"), Out.bEnableAngularVelocityClamping);
			if (JsonNumber(*ClampObj, TEXT("max_angular_velocity_rad_s"), V)) Out.MaxAngularVelocity = static_cast<float>(FMath::Clamp(V, 0.0, 100000.0));
			(*ClampObj)->TryGetBoolField(TEXT("enable_angular_acceleration"), Out.bEnableAngularAccelerationClamping);
			if (JsonNumber(*ClampObj, TEXT("max_angular_acceleration_rad_s2"), V)) Out.MaxAngularAcceleration = static_cast<float>(FMath::Clamp(V, 0.0, 10000000.0));
		}

		return true;
	}

	inline FPreset MakeBuiltinBalanced()
	{
		FPreset P;
		P.PresetName = TEXT("balanced");
		P.Source = TEXT("builtin");
		P.bHasWind = true;
		P.Drag = FVector2D(0.0, 0.0);
		P.Lift = FVector2D(0.0, 0.0);
		P.OuterDrag = FVector2D(0.0, 0.0);
		P.OuterLift = FVector2D(0.0, 0.0);
		P.AirDensityKgM3 = 1.225;
		P.WindVelocityCmS = FVector::ZeroVector;
		P.bHasDamping = true;
		P.DampingCoefficient = 0.12f;
		P.LocalDampingCoefficient = 0.0f;
		P.bHasIterations = true;
		P.Iterations = 1;
		return P;
	}

	inline bool LoadPreset(FPreset& Out)
	{
		Out = MakeBuiltinBalanced();
		const FString Path = ConfigPath();
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHemDynamics: HEM_DYN_CFG_MISSING path=%s fallback=builtin_balanced"), *Path);
			return true;
		}
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHemDynamics: HEM_DYN_CFG_INVALID path=%s fallback=builtin_balanced"), *Path);
			return true;
		}

		bool bEnabled = true;
		Root->TryGetBoolField(TEXT("enabled"), bEnabled);
		if (!bEnabled)
		{
			Out = FPreset();
			Out.bEnabled = false;
			Out.PresetName = TEXT("disabled");
			Out.Source = TEXT("json");
			return true;
		}

		FString PresetName = TEXT("balanced");
		Root->TryGetStringField(TEXT("preset"), PresetName);
		FString PreferredCloth;
		Root->TryGetStringField(TEXT("cloth_interactor_name"), PreferredCloth);

		bool bDiagEnable = false;
		const TSharedPtr<FJsonObject>* DiagObj = nullptr;
		if (Root->TryGetObjectField(TEXT("diagnostics"), DiagObj) && DiagObj && DiagObj->IsValid())
		{
			(*DiagObj)->TryGetBoolField(TEXT("enable"), bDiagEnable);
		}

		const TSharedPtr<FJsonObject>* PresetsObj = nullptr;
		const TSharedPtr<FJsonObject>* PresetObj = nullptr;
		if (!Root->TryGetObjectField(TEXT("presets"), PresetsObj) || !PresetsObj || !PresetsObj->IsValid()
			|| !(*PresetsObj)->TryGetObjectField(PresetName, PresetObj) || !PresetObj || !PresetObj->IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHemDynamics: HEM_DYN_PRESET_MISSING preset=%s fallback=builtin_balanced"), *PresetName);
			return true;
		}

		FPreset Parsed;
		if (!ParsePresetObject(*PresetObj, PresetName, PreferredCloth, bDiagEnable, Parsed))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHemDynamics: HEM_DYN_PRESET_PARSE_FAIL preset=%s fallback=builtin_balanced"), *PresetName);
			return true;
		}
		Out = Parsed;
		return true;
	}

	// ------------------------------------------------------------------ UFUNCTION 反射调用（零 ChaosCloth 链接依赖）
	struct FReflectedCall
	{
		alignas(16) uint8 Data[256];
		UFunction* Function = nullptr;
		bool bValid = false;

		FReflectedCall(UObject* Target, const TCHAR* FunctionName)
		{
			Function = Target ? Target->FindFunction(FName(FunctionName)) : nullptr;
			bValid = Function != nullptr
				&& Function->ParmsSize > 0
				&& Function->ParmsSize <= sizeof(Data)
				&& Function->GetReturnProperty() == nullptr;
			if (bValid)
			{
				FMemory::Memzero(Data, sizeof(Data));
			}
		}

		FProperty* FindParam(const TCHAR* ParamName) const
		{
			if (!Function) return nullptr;
			const FName Name(ParamName);
			for (TFieldIterator<FProperty> It(Function); It; ++It)
			{
				FProperty* Prop = *It;
				if (Prop && Prop->GetFName() == Name
					&& (Prop->PropertyFlags & CPF_Parm)
					&& !(Prop->PropertyFlags & CPF_ReturnParm))
				{
					return Prop;
				}
			}
			return nullptr;
		}

		void SetFloat(const TCHAR* Name, float Value)
		{
			if (!bValid) return;
			FFloatProperty* Prop = CastField<FFloatProperty>(FindParam(Name));
			if (!Prop)
			{
				bValid = false;
				return;
			}
			Prop->SetPropertyValue_InContainer(Data, Value);
		}

		void SetInt(const TCHAR* Name, int32 Value)
		{
			if (!bValid) return;
			FIntProperty* Prop = CastField<FIntProperty>(FindParam(Name));
			if (!Prop)
			{
				bValid = false;
				return;
			}
			Prop->SetPropertyValue_InContainer(Data, Value);
		}

		void SetBool(const TCHAR* Name, bool bValue)
		{
			if (!bValid) return;
			FBoolProperty* Prop = CastField<FBoolProperty>(FindParam(Name));
			if (!Prop)
			{
				bValid = false;
				return;
			}
			Prop->SetPropertyValue_InContainer(Data, bValue);
		}

		void SetVec2(const TCHAR* Name, const FVector2D& Value)
		{
			if (!bValid) return;
			FProperty* Prop = FindParam(Name);
			if (!Prop || Prop->GetSize() != static_cast<int32>(sizeof(FVector2D)))
			{
				bValid = false;
				return;
			}
			FMemory::Memcpy(Data + Prop->GetOffset_ForUFunction(), &Value, sizeof(FVector2D));
		}

		void SetVec3(const TCHAR* Name, const FVector& Value)
		{
			if (!bValid) return;
			FProperty* Prop = FindParam(Name);
			if (!Prop || Prop->GetSize() != static_cast<int32>(sizeof(FVector)))
			{
				bValid = false;
				return;
			}
			FMemory::Memcpy(Data + Prop->GetOffset_ForUFunction(), &Value, sizeof(FVector));
		}

		bool Invoke(UObject* Target)
		{
			if (!bValid || !Target || !Function) return false;
			Target->ProcessEvent(Function, Data);
			return true;
		}
	};

	inline UObject* FindChaosClothInteractor(USkeletalMeshComponent* Body, const FString& PreferredName)
	{
		if (!Body) return nullptr;
		UClothingSimulationInteractor* Sim = Body->GetClothingSimulationInteractor();
		if (!Sim) return nullptr;
		UObject* FirstChaos = nullptr;
		const FName PreferredFName = PreferredName.IsEmpty() ? NAME_None : FName(*PreferredName);
		for (const TPair<FName, TObjectPtr<UClothingInteractor>>& Pair : Sim->ClothingInteractors)
		{
			UClothingInteractor* Base = Pair.Value.Get();
			UObject* Obj = Base;
			if (!Obj || !Obj->GetClass()) continue;
			if (Obj->GetClass()->GetFName() != FName(TEXT("ChaosClothingInteractor"))) continue;
			if (PreferredFName != NAME_None && Pair.Key == PreferredFName) return Obj;
			if (!FirstChaos) FirstChaos = Obj;
		}
		return FirstChaos;
	}

	// ------------------------------------------------------------------ 命令封装
	inline bool ApplyWind(UObject* Cloth, const FPreset& P)
	{
		FReflectedCall Call(Cloth, TEXT("SetWind"));
		Call.SetVec2(TEXT("Drag"), P.Drag);
		Call.SetVec2(TEXT("Lift"), P.Lift);
		Call.SetFloat(TEXT("AirDensity"), static_cast<float>(P.AirDensityKgM3 * 1.0e-6)); // kg/m^3 -> legacy kg/cm^3
		Call.SetVec3(TEXT("WindVelocity"), P.WindVelocityCmS);
		Call.SetVec2(TEXT("OuterDrag"), P.OuterDrag);
		Call.SetVec2(TEXT("OuterLift"), P.OuterLift);
		return Call.Invoke(Cloth);
	}

	inline bool ApplyDamping(UObject* Cloth, const FPreset& P)
	{
		FReflectedCall Call(Cloth, TEXT("SetDamping"));
		Call.SetFloat(TEXT("DampingCoefficient"), P.DampingCoefficient);
		Call.SetFloat(TEXT("LocalDampingCoefficient"), P.LocalDampingCoefficient);
		return Call.Invoke(Cloth);
	}

	inline bool ApplyCollision(UObject* Cloth, const FPreset& P)
	{
		FReflectedCall Call(Cloth, TEXT("SetCollision"));
		Call.SetFloat(TEXT("CollisionThickness"), P.CollisionThickness);
		Call.SetFloat(TEXT("FrictionCoefficient"), P.FrictionCoefficient);
		Call.SetBool(TEXT("bUseCCD"), P.bUseCCD);
		Call.SetFloat(TEXT("SelfCollisionThickness"), P.SelfCollisionThickness);
		return Call.Invoke(Cloth);
	}

	inline bool ApplyAnimDrive(UObject* Cloth, const FPreset& P)
	{
		FReflectedCall Call(Cloth, TEXT("SetAnimDrive"));
		Call.SetVec2(TEXT("AnimDriveStiffness"), P.AnimDriveStiffness);
		Call.SetVec2(TEXT("AnimDriveDamping"), P.AnimDriveDamping);
		return Call.Invoke(Cloth);
	}

	inline bool ApplyVelocityScale(UObject* Cloth, const FPreset& P)
	{
		FReflectedCall Call(Cloth, TEXT("SetVelocityScale"));
		Call.SetVec3(TEXT("LinearVelocityScale"), P.LinearVelocityScale);
		Call.SetFloat(TEXT("AngularVelocityScale"), P.AngularVelocityScale);
		Call.SetFloat(TEXT("FictitiousAngularScale"), P.FictitiousAngularScale);
		return Call.Invoke(Cloth);
	}

	inline bool ApplyGravity(UObject* Cloth, const FPreset& P)
	{
		FReflectedCall Call(Cloth, TEXT("SetGravity"));
		Call.SetFloat(TEXT("GravityScale"), P.GravityScale);
		Call.SetBool(TEXT("bIsGravityOverridden"), P.bGravityOverride);
		Call.SetVec3(TEXT("GravityOverride"), P.GravityOverride);
		return Call.Invoke(Cloth);
	}

	inline bool ApplyVelocityClamps(UObject* Cloth, const FPreset& P)
	{
		FReflectedCall Call(Cloth, TEXT("SetVelocityClamps"));
		Call.SetBool(TEXT("bEnableLinearVelocityClamping"), P.bEnableLinearVelocityClamping);
		Call.SetVec3(TEXT("MaxLinearVelocity"), P.MaxLinearVelocity);
		Call.SetBool(TEXT("bEnableLinearAccelerationClamping"), P.bEnableLinearAccelerationClamping);
		Call.SetVec3(TEXT("MaxLinearAcceleration"), P.MaxLinearAcceleration);
		Call.SetBool(TEXT("bEnableAngularVelocityClamping"), P.bEnableAngularVelocityClamping);
		Call.SetFloat(TEXT("MaxAngularVelocity"), P.MaxAngularVelocity);
		Call.SetBool(TEXT("bEnableAngularAccelerationClamping"), P.bEnableAngularAccelerationClamping);
		Call.SetFloat(TEXT("MaxAngularAcceleration"), P.MaxAngularAcceleration);
		return Call.Invoke(Cloth);
	}

	inline bool ApplyNumIterations(UObject* Sim, int32 Iterations)
	{
		FReflectedCall Call(Sim, TEXT("SetNumIterations"));
		Call.SetInt(TEXT("NumIterations"), Iterations);
		return Call.Invoke(Sim);
	}

	inline bool ApplyMaxNumIterations(UObject* Sim, int32 MaxIterations)
	{
		FReflectedCall Call(Sim, TEXT("SetMaxNumIterations"));
		Call.SetInt(TEXT("MaxNumIterations"), MaxIterations);
		return Call.Invoke(Sim);
	}

	inline bool ApplyNumSubsteps(UObject* Sim, int32 Substeps)
	{
		FReflectedCall Call(Sim, TEXT("SetNumSubsteps"));
		Call.SetInt(TEXT("NumSubsteps"), Substeps);
		return Call.Invoke(Sim);
	}

	// ------------------------------------------------------------------ 唯一生产调用点：Body 创建后调用一次
	inline void Apply(USkeletalMeshComponent* Body)
	{
		if (!Body) return;
		if (!IsInGameThread())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHemDynamics: HEM_DYN_SKIP off_game_thread"));
			return;
		}

		FPreset P;
		LoadPreset(P);
		const int32 NumCommands =
			(P.bHasWind ? 1 : 0) + (P.bHasDamping ? 1 : 0) + (P.bHasCollision ? 1 : 0)
			+ (P.bHasAnimDrive ? 1 : 0) + (P.bHasVelocityScale ? 1 : 0) + (P.bHasGravity ? 1 : 0)
			+ (P.bHasVelocityClamps ? 1 : 0) + (P.bHasIterations ? 1 : 0)
			+ (P.bHasMaxIterations ? 1 : 0) + (P.bHasSubsteps ? 1 : 0);

		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHemDynamics: HEM_DYN_CFG preset=%s source=%s enabled=%d commands=%d wind=%d damping=%d iter=%d max_iter=%d substeps=%d collision=%d anim=%d vel=%d gravity=%d clamps=%d diag=%d"),
			*P.PresetName, *P.Source, (P.bEnabled && NumCommands > 0) ? 1 : 0, NumCommands,
			P.bHasWind ? 1 : 0, P.bHasDamping ? 1 : 0, P.bHasIterations ? 1 : 0, P.bHasMaxIterations ? 1 : 0, P.bHasSubsteps ? 1 : 0,
			P.bHasCollision ? 1 : 0, P.bHasAnimDrive ? 1 : 0, P.bHasVelocityScale ? 1 : 0, P.bHasGravity ? 1 : 0,
			P.bHasVelocityClamps ? 1 : 0, P.bDiagnosticsEnable ? 1 : 0);

		if (!P.bEnabled || NumCommands == 0)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHemDynamics: HEM_DYN_SKIP preset=%s reason=no_commands"), *P.PresetName);
			return;
		}

		UObject* Cloth = FindChaosClothInteractor(Body, P.ClothInteractorName);
		UObject* Sim = Body->GetClothingSimulationInteractor();
		if (!Cloth || !Sim)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHemDynamics: HEM_DYN_NO_CLOTH_INTERACTOR preset=%s sim=%d cloth=%d allow=%d disable=%d"),
				*P.PresetName, Sim ? 1 : 0, Cloth ? 1 : 0, Body->bAllowClothActors ? 1 : 0, Body->bDisableClothSimulation ? 1 : 0);
			return;
		}

		if (P.bDiagnosticsEnable)
		{
			Body->bWaitForParallelClothTask = true;
			const FString Path = DiagPath();
			IFileManager::Get().MakeDirectory(*FPaths::GetPath(Path), true);
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHemDynamics: HEM_DYN_DIAG enabled=1 wait_for_parallel_cloth=1 path=%s"), *Path);
		}

		int32 Applied = 0;
		int32 Failed = 0;
		auto Note = [&Applied, &Failed, &P](bool bOk, const TCHAR* Cmd)
		{
			if (bOk)
			{
				++Applied;
			}
			else
			{
				++Failed;
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHemDynamics: HEM_DYN_CMD_FAIL preset=%s cmd=%s"), *P.PresetName, Cmd);
			}
		};

		if (P.bHasWind) Note(ApplyWind(Cloth, P), TEXT("SetWind"));
		if (P.bHasDamping) Note(ApplyDamping(Cloth, P), TEXT("SetDamping"));
		if (P.bHasCollision) Note(ApplyCollision(Cloth, P), TEXT("SetCollision"));
		if (P.bHasAnimDrive) Note(ApplyAnimDrive(Cloth, P), TEXT("SetAnimDrive"));
		if (P.bHasVelocityScale) Note(ApplyVelocityScale(Cloth, P), TEXT("SetVelocityScale"));
		if (P.bHasGravity) Note(ApplyGravity(Cloth, P), TEXT("SetGravity"));
		if (P.bHasVelocityClamps) Note(ApplyVelocityClamps(Cloth, P), TEXT("SetVelocityClamps"));
		if (P.bHasMaxIterations) Note(ApplyMaxNumIterations(Sim, P.MaxIterations), TEXT("SetMaxNumIterations"));
		if (P.bHasIterations) Note(ApplyNumIterations(Sim, P.Iterations), TEXT("SetNumIterations"));
		if (P.bHasSubsteps) Note(ApplyNumSubsteps(Sim, P.Substeps), TEXT("SetNumSubsteps"));

		const int32 EffectiveIterations30 = P.bHasIterations
			? FMath::Clamp(FMath::RoundToInt32(60.0f * (1.0f / 30.0f) * static_cast<float>(P.Iterations)), 1, P.bHasMaxIterations ? P.MaxIterations : 10)
			: -1;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHemDynamics: HEM_DYN_APPLY preset=%s source=%s applied=%d failed=%d iterations_req=%d substeps_req=%d effective_iterations_30fps=%d cloth=%s"),
			*P.PresetName, *P.Source, Applied, Failed, P.bHasIterations ? P.Iterations : -1, P.bHasSubsteps ? P.Substeps : -1,
			EffectiveIterations30, *Cloth->GetName());
	}

	// ------------------------------------------------------------------ 可选诊断采样（只有合并第二个 Update 调用点且 JSON diagnostics=true 时才写文件）
	inline double PointSegmentDistanceSquared(const FVector& P, const FVector& A, const FVector& B)
	{
		const FVector AB = B - A;
		const double Denom = AB.SizeSquared();
		double T = 0.0;
		if (Denom > 1.0e-12)
		{
			T = FMath::Clamp(FVector::DotProduct(P - A, AB) / Denom, 0.0, 1.0);
		}
		const FVector Closest = A + AB * T;
		return FVector::DistSquared(P, Closest);
	}

	inline void Sample(USkeletalMeshComponent* Body, float DeltaSeconds, float TimeSeconds)
	{
		// Inert branch in normal play: bWaitForParallelClothTask stays false unless diagnostics enabled.
		if (!Body || !Body->bWaitForParallelClothTask) return;
		if (!IsInGameThread()) return;

		const TMap<int32, FClothSimulData>& DataMap = Body->GetCurrentClothingData_GameThread();
		const FClothSimulData* Data = DataMap.Find(0);
		if (!Data)
		{
			for (const TPair<int32, FClothSimulData>& Pair : DataMap)
			{
				if (Pair.Value.Positions.Num() > 0)
				{
					Data = &Pair.Value;
					break;
				}
			}
		}
		if (!Data || Data->Positions.Num() == 0) return;

		// PHYS_Guard leg capsules converted from rest component space to bone-local space (cm).
		// Provenance: Content/Guard/Characters/Guard/PHYS_Guard.uasset, sha256 4e907fc7...; verified offline.
		struct FLegCapsule
		{
			const TCHAR* BoneName;
			double Radius;
			FVector LocalA;
			FVector LocalB;
		};
		const FLegCapsule Capsules[4] =
		{
			{ TEXT("thigh_l"), 9.75, FVector(-11.109247, 2.520154, 1.919769), FVector(-35.330032, 3.710150, 1.919769) },
			{ TEXT("calf_l"), 10.0, FVector(5.252364, 2.115257, 0.757275), FVector(-44.246009, 2.099379, 0.356237) },
			{ TEXT("thigh_r"), 9.75, FVector(11.094640, -3.007747, -2.300809), FVector(35.344640, -3.007747, -2.300809) },
			{ TEXT("calf_r"), 10.5, FVector(-2.620535, 0.232609, 0.210519), FVector(41.628011, 0.246803, 0.569022) }
		};

		const TArray<FTransform>& ComponentSpace = Body->GetComponentSpaceTransforms();
		const FTransform ComponentToWorld = Body->GetComponentTransform();
		FVector WorldA[4];
		FVector WorldB[4];
		double WorldR[4] = { 0.0, 0.0, 0.0, 0.0 };
		bool bValidCap[4] = { false, false, false, false };
		for (int32 CapIndex = 0; CapIndex < 4; ++CapIndex)
		{
			const int32 BoneIndex = Body->GetBoneIndex(FName(Capsules[CapIndex].BoneName));
			if (ComponentSpace.IsValidIndex(BoneIndex))
			{
				const FTransform& BoneCS = ComponentSpace[BoneIndex];
				WorldA[CapIndex] = ComponentToWorld.TransformPosition(BoneCS.TransformPosition(Capsules[CapIndex].LocalA));
				WorldB[CapIndex] = ComponentToWorld.TransformPosition(BoneCS.TransformPosition(Capsules[CapIndex].LocalB));
				WorldR[CapIndex] = Capsules[CapIndex].Radius;
				bValidCap[CapIndex] = true;
			}
		}
		if (!bValidCap[0] && !bValidCap[1] && !bValidCap[2] && !bValidCap[3]) return;

		int32 Pen0 = 0;
		int32 Pen1 = 0;
		int32 Pen3 = 0;
		double MaxDepth = 0.0;
		double MinClear = 1.0e9;
		int32 LegInside[4] = { 0, 0, 0, 0 };
		double LegMin[4] = { 1.0e9, 1.0e9, 1.0e9, 1.0e9 };

		// FClothSimulData::Positions is in reference-bone (pelvis) local space after AppendSimulationData();
		// Data->Transform maps it to world space. (UE5.9 ChaosClothingSimulation.cpp, not world-space as sometimes assumed.)
		const FTransform RefToWorld = Data->Transform;
		for (int32 Index = 0; Index < Data->Positions.Num(); ++Index)
		{
			const FVector3f& Local = Data->Positions[Index];
			const FVector LocalPos(static_cast<double>(Local.X), static_cast<double>(Local.Y), static_cast<double>(Local.Z));
			const FVector WorldPos = RefToWorld.TransformPosition(LocalPos);
			double BestSigned = 1.0e9;
			for (int32 CapIndex = 0; CapIndex < 4; ++CapIndex)
			{
				if (!bValidCap[CapIndex]) continue;
				const double D2 = PointSegmentDistanceSquared(WorldPos, WorldA[CapIndex], WorldB[CapIndex]);
				if (!(D2 >= 0.0) || D2 > 1.0e20) continue;
				const double Signed = FMath::Sqrt(D2) - WorldR[CapIndex];
				if (Signed < BestSigned) BestSigned = Signed;
				if (Signed < LegMin[CapIndex]) LegMin[CapIndex] = Signed;
				if (Signed < 0.0) ++LegInside[CapIndex];
			}
			if (BestSigned < 1.0e8)
			{
				if (BestSigned < 0.0) ++Pen0;
				if (BestSigned < 1.0) ++Pen1;
				if (BestSigned < 3.0) ++Pen3;
				if (-BestSigned > MaxDepth) MaxDepth = -BestSigned;
				if (BestSigned < MinClear) MinClear = BestSigned;
			}
		}
		if (MinClear > 1.0e8) MinClear = 0.0;
		auto LegMinOut = [](double V) { return V > 1.0e8 ? 0.0 : V; };

		const FString Line = FString::Printf(
			TEXT("{\"wall\":%.3f,\"wt\":%.3f,\"dt\":%.4f,\"pts\":%d,\"pen0\":%d,\"pen1\":%d,\"pen3\":%d,\"max_depth_cm\":%.3f,\"min_clear_cm\":%.3f,\"leg_inside\":[%d,%d,%d,%d],\"leg_min_cm\":[%.3f,%.3f,%.3f,%.3f]}\n"),
			FPlatformTime::Seconds(), static_cast<double>(TimeSeconds), static_cast<double>(DeltaSeconds), Data->Positions.Num(),
			Pen0, Pen1, Pen3, MaxDepth, MinClear,
			LegInside[0], LegInside[1], LegInside[2], LegInside[3],
			LegMinOut(LegMin[0]), LegMinOut(LegMin[1]), LegMinOut(LegMin[2]), LegMinOut(LegMin[3]));
		FFileHelper::SaveStringToFile(Line, *DiagPath(), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM, &IFileManager::Get(), FILEWRITE_Append);
	}
}
