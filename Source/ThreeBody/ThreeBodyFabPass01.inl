#pragma once

// 朝歌 Fab Pass01：数据驱动的 A–B 运行时环境接入（真实 Fab 网格 / Niagara / 稀疏植被）。
// 仅由 ThreeBodyWorldDirector.cpp 包含；不修改头文件/类布局，Live Coding 友好。
// 配置：Content/Data/chaoge-fab-pass01.json。
// 约束：不保存/不新建资产，不打开示例关卡；全部对象挂在 WorldDirector 下随 BuildWorld/PIE 生命周期创建销毁。
// 低配策略：岩石使用自带凸包碰撞（复杂网格不参与物理），植被 ISM 关阴影/关碰撞/带剔除距离，
// Niagara 仅在 B 营火已点燃且玩家距离内激活；缺失资源自动回退旧场景并输出警告。

#include "Components/BoxComponent.h"
#include "Components/AudioComponent.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundWave.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

namespace ThreeBodyFabPass01
{
	struct FRockSpec
	{
		FString Id;
		FString MeshPath;
		FString MaterialPath;
		float X = 0.0f, Z = 0.0f, YawDeg = 0.0f;
		float Scale = 1.0f, ScaleX = 1.0f, ScaleY = 1.0f, ScaleZ = 1.0f;
		float SinkCm = 8.0f;
		float CullDistCm = 18000.0f;
		bool bCollision = false;
		bool bCastShadow = true;
		int32 Triangles = 0;
		bool bHasTint = false;
		FLinearColor Tint = FLinearColor::White;
		float TintStrength = 0.55f;
		float RockAmount = 1.0f;
		float NormalStrength = 0.80f;
		float RoughnessScale = 1.0f;
	};

	struct FFoliageInstance
	{
		float X = 0.0f, Z = 0.0f, YawDeg = 0.0f, Scale = 1.0f;
	};

	struct FFoliageGroup
	{
		FString MeshPath;
		FString MaterialPath;
		float SinkCm = 2.0f;
		float CullStartCm = 3500.0f;
		float CullEndCm = 9000.0f;
		bool bCastShadow = false;
		int32 Triangles = 0;
		TArray<FFoliageInstance> Instances;
	};

	struct FConfig
	{
		bool bValid = false;
		FString SourcePath;
		TArray<FRockSpec> Rocks;
		TArray<FFoliageGroup> Foliage;
		int32 FireIndex = 0;
		FString FireSystemPath;
		FString FireSoundPath;
		float FireScale = 1.0f;
		FVector FireOffsetCm = FVector::ZeroVector;
		float FireActiveRadiusCm = 9000.0f;
		float FireSoundVolume = 0.55f;
		bool bSuppressLegacyFire0 = true;
	};

	struct FRuntime
	{
		TWeakObjectPtr<AThreeBodyWorldDirector> Director;
		TWeakObjectPtr<UWorld> World;
		TArray<TWeakObjectPtr<UActorComponent>> Components;
		TArray<TWeakObjectPtr<UMaterialInstanceDynamic>> MIDs;
		TWeakObjectPtr<AActor> NiagaraActor;
		TWeakObjectPtr<UActorComponent> NiagaraComp;
		TWeakObjectPtr<USceneComponent> NiagaraScene;
		TWeakObjectPtr<UAudioComponent> AudioComp;
		FVector FireWorldLocCm = FVector::ZeroVector;
		float ActiveRadiusCm = 9000.0f;
		int32 FireIndex = 0;
		int32 RockCount = 0;
		int32 RockCollisionCount = 0;
		int64 RockTriangles = 0;
		int32 FoliageCount = 0;
		int64 FoliageTriangles = 0;
		bool bHasFabVfx = false;
		bool bFireLit = false;
		bool bVfxActive = false;
		bool bHasAudio = false;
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
			Out = static_cast<int32>(FMath::RoundToInt(V));
			return true;
		}
		return false;
	}

	inline bool ReadBool(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, bool& Out)
	{
		if (Obj.IsValid() && Obj->TryGetBoolField(Key, Out)) return true;
		return false;
	}

	inline bool ReadStr(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FString& Out)
	{
		if (Obj.IsValid() && Obj->TryGetStringField(Key, Out)) return true;
		return false;
	}

	inline bool ReadVec3(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!Obj.IsValid() || !Obj->TryGetArrayField(Key, Arr) || !Arr || Arr->Num() < 3) return false;
		const double X = (*Arr)[0]->AsNumber();
		const double Y = (*Arr)[1]->AsNumber();
		const double Z = (*Arr)[2]->AsNumber();
		Out = FVector(X, Y, Z);
		return true;
	}

	inline bool LoadConfig(AThreeBodyWorldDirector* Director, FConfig& Out)
	{
		Out = FConfig();
		const FString Path = FPaths::ProjectContentDir() / ThreeBodyScene::AssetPath(TEXT("chaoge-fab-pass01"));
		Out.SourcePath = FPaths::ConvertRelativePathToFull(Path);
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFabPass01: CONFIG missing path=%s fallback=legacy_scene_only"), *Out.SourcePath);
			return false;
		}
		TSharedPtr<FJsonObject> Root;
		if (!ThreeBodyScene::Prepare(TEXT("fab"),Text)) return false;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFabPass01: CONFIG parse_failed path=%s fallback=legacy_scene_only"), *Out.SourcePath);
			return false;
		}

		// ---- 营火 VFX ----
		const TSharedPtr<FJsonObject>* FireObj = nullptr;
		if (Root->TryGetObjectField(TEXT("campfire_vfx"), FireObj) && FireObj && FireObj->IsValid())
		{
			ReadInt(*FireObj, TEXT("fireIndex"), Out.FireIndex);
			ReadStr(*FireObj, TEXT("system"), Out.FireSystemPath);
			ReadStr(*FireObj, TEXT("sound"), Out.FireSoundPath);
			ReadNum(*FireObj, TEXT("scale"), Out.FireScale);
			ReadVec3(*FireObj, TEXT("offset_cm"), Out.FireOffsetCm);
			ReadNum(*FireObj, TEXT("active_radius_cm"), Out.FireActiveRadiusCm);
			ReadNum(*FireObj, TEXT("sound_volume"), Out.FireSoundVolume);
			ReadBool(*FireObj, TEXT("suppress_legacy_fire0"), Out.bSuppressLegacyFire0);
		}

		// ---- 风化岩石 ----
		const TArray<TSharedPtr<FJsonValue>>* RockArr = nullptr;
		if (Root->TryGetArrayField(TEXT("rocks"), RockArr) && RockArr)
		{
			for (const TSharedPtr<FJsonValue>& Val : *RockArr)
			{
				const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
				if (!Obj.IsValid()) continue;
				FRockSpec R;
				ReadStr(Obj, TEXT("id"), R.Id);
				ReadStr(Obj, TEXT("mesh"), R.MeshPath);
				ReadStr(Obj, TEXT("material"), R.MaterialPath);
				ReadNum(Obj, TEXT("x"), R.X);
				ReadNum(Obj, TEXT("z"), R.Z);
				ReadNum(Obj, TEXT("yaw"), R.YawDeg);
				ReadNum(Obj, TEXT("scale"), R.Scale);
				ReadNum(Obj, TEXT("scale_x"), R.ScaleX);
				ReadNum(Obj, TEXT("scale_y"), R.ScaleY);
				ReadNum(Obj, TEXT("scale_z"), R.ScaleZ);
				ReadNum(Obj, TEXT("sink_cm"), R.SinkCm);
				ReadNum(Obj, TEXT("cull_cm"), R.CullDistCm);
				ReadBool(Obj, TEXT("collision"), R.bCollision);
				ReadBool(Obj, TEXT("cast_shadow"), R.bCastShadow);
				ReadInt(Obj, TEXT("triangles"), R.Triangles);
				FVector Tint(1.0f, 1.0f, 1.0f);
				if (ReadVec3(Obj, TEXT("tint"), Tint))
				{
					R.bHasTint = true;
					R.Tint = FLinearColor(Tint.X, Tint.Y, Tint.Z, 1.0f);
				}
				ReadNum(Obj, TEXT("tint_strength"), R.TintStrength);
				ReadNum(Obj, TEXT("rock_amount"), R.RockAmount);
				ReadNum(Obj, TEXT("normal_strength"), R.NormalStrength);
				ReadNum(Obj, TEXT("roughness_scale"), R.RoughnessScale);
				Out.Rocks.Add(MoveTemp(R));
			}
		}

		// ---- 稀疏植被（ISM） ----
		const TArray<TSharedPtr<FJsonValue>>* FolArr = nullptr;
		if (Root->TryGetArrayField(TEXT("foliage"), FolArr) && FolArr)
		{
			for (const TSharedPtr<FJsonValue>& Val : *FolArr)
			{
				const TSharedPtr<FJsonObject> Obj = Val.IsValid() ? Val->AsObject() : nullptr;
				if (!Obj.IsValid()) continue;
				FFoliageGroup G;
				ReadStr(Obj, TEXT("mesh"), G.MeshPath);
				ReadStr(Obj, TEXT("material"), G.MaterialPath);
				ReadNum(Obj, TEXT("sink_cm"), G.SinkCm);
				ReadNum(Obj, TEXT("cull_start_cm"), G.CullStartCm);
				ReadNum(Obj, TEXT("cull_end_cm"), G.CullEndCm);
				ReadBool(Obj, TEXT("cast_shadow"), G.bCastShadow);
				ReadInt(Obj, TEXT("triangles"), G.Triangles);
				const TArray<TSharedPtr<FJsonValue>>* InstArr = nullptr;
				if (Obj->TryGetArrayField(TEXT("instances"), InstArr) && InstArr)
				{
					for (const TSharedPtr<FJsonValue>& IV : *InstArr)
					{
						const TSharedPtr<FJsonObject> IO = IV.IsValid() ? IV->AsObject() : nullptr;
						if (!IO.IsValid()) continue;
						FFoliageInstance Inst;
						ReadNum(IO, TEXT("x"), Inst.X);
						ReadNum(IO, TEXT("z"), Inst.Z);
						ReadNum(IO, TEXT("yaw"), Inst.YawDeg);
						ReadNum(IO, TEXT("scale"), Inst.Scale);
						G.Instances.Add(Inst);
					}
				}
				Out.Foliage.Add(MoveTemp(G));
			}
		}
		Root->TryGetBoolField(TEXT("valid"), Out.bValid);
		return Out.bValid;
	}

	inline void SetNiagaraPaused(UActorComponent* NiagaraComp, bool bPaused)
	{
		if (!NiagaraComp) return;
		if (UFunction* Fn = NiagaraComp->FindFunction(FName(TEXT("SetPaused"))))
		{
			uint8 Params[32];
			FMemory::Memzero(Params, sizeof(Params));
			Params[0] = bPaused ? 1 : 0;
			NiagaraComp->ProcessEvent(Fn, Params);
		}
	}

	inline void SetNiagaraAssetByReflection(UActorComponent* NiagaraComp, UObject* System)
	{
		if (!NiagaraComp || !System) return;
		if (UFunction* Fn = NiagaraComp->FindFunction(FName(TEXT("SetAsset"))))
		{
			uint8 Params[64];
			FMemory::Memzero(Params, sizeof(Params));
			*reinterpret_cast<UObject**>(Params) = System;
			if (Fn->ParmsSize > static_cast<int32>(sizeof(UObject*)))
			{
				Params[sizeof(UObject*)] = 1; // bResetExistingOverrideParameters
			}
			NiagaraComp->ProcessEvent(Fn, Params);
			return;
		}
		// 兜底：直接写反射属性 Asset（通常已由 SetAsset 覆盖）。
		if (FObjectPropertyBase* Prop = FindFProperty<FObjectPropertyBase>(NiagaraComp->GetClass(), FName(TEXT("Asset"))))
		{
			Prop->SetObjectPropertyValue_InContainer(NiagaraComp, System);
		}
	}

	inline void SetVfxActive(FRuntime& R, bool bActive, bool bReset)
	{
		UActorComponent* NC = R.NiagaraComp.Get();
		USceneComponent* NS = R.NiagaraScene.Get();
		if (!NC || !NS) return;
		if (bActive)
		{
			SetNiagaraPaused(NC, false);
			NS->SetVisibility(true, true);
			NC->Activate(bReset);
		}
		else
		{
			NC->Deactivate();
			SetNiagaraPaused(NC, true);
			NS->SetVisibility(false, true);
		}
		R.bVfxActive = bActive;
	}

	inline void ResetDirector(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		auto& Map = RuntimeMap();
		for (auto It = Map.CreateIterator(); It; ++It)
		{
			if (!It.Key().IsValid() || It.Key().Get() == Director)
			{
				if (!IsEngineExitRequested())
				{
					if (TSharedPtr<FRuntime> R = It.Value())
					{
						if (AActor* NA = R->NiagaraActor.Get())
						{
							if (IsValid(NA)) NA->Destroy();
						}
						for (const TWeakObjectPtr<UActorComponent>& WC : R->Components)
						{
							if (UActorComponent* C = WC.Get())
							{
								if (IsValid(C)) C->DestroyComponent();
							}
						}
						if (UAudioComponent* AC = R->AudioComp.Get())
						{
							if (IsValid(AC)) AC->DestroyComponent();
						}
					}
				}
				It.RemoveCurrent();
			}
		}
	}

	inline void Build(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		ResetDirector(Director);
		UWorld* World = Director->GetWorld();
		USceneComponent* Root = Cast<USceneComponent>(Director->GetRootComponent());
		if (!World || !Root) return;

		FConfig Config;
		const bool bConfigOk = LoadConfig(Director, Config);
		TSharedPtr<FRuntime> Runtime = MakeShared<FRuntime>();
		Runtime->Director = Director;
		Runtime->World = World;
		Runtime->FireIndex = Config.FireIndex;
		Runtime->ActiveRadiusCm = Config.FireActiveRadiusCm;
		RuntimeMap().Add(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), Runtime);

		// ---------------- 风化岩石（单组件 + 低成本盒体代理碰撞） ----------------
		for (const FRockSpec& Spec : Config.Rocks)
		{
			const FString MeshPath = Spec.MeshPath;
			UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *MeshPath);
			if (!Mesh)
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFabPass01: ROCK_SKIP missing_mesh id=%s path=%s"), *Spec.Id, *MeshPath);
				continue;
			}
			const FBoxSphereBounds B = Mesh->GetBounds();
			const FVector Scale(Spec.Scale * Spec.ScaleX, Spec.Scale * Spec.ScaleY, Spec.Scale * Spec.ScaleZ);
			const FRotator Rot(0.0f, Spec.YawDeg, 0.0f);
			const float GroundCm = ThreeBodyLand::VisualHeightM(Spec.X, Spec.Z) * 100.0f;
			const float BottomLocal = B.Origin.Z - B.BoxExtent.Z;
			const float LocZ = GroundCm - Spec.SinkCm - BottomLocal * Scale.Z;
			const FVector OffsetXY = Rot.RotateVector(FVector(B.Origin.X * Scale.X, B.Origin.Y * Scale.Y, 0.0f));
			const FVector Loc(Spec.X * 100.0f - OffsetXY.X, Spec.Z * 100.0f - OffsetXY.Y, LocZ);

			UStaticMeshComponent* MeshComp = NewObject<UStaticMeshComponent>(Director);
			MeshComp->SetMobility(EComponentMobility::Movable);
			MeshComp->SetStaticMesh(Mesh);
			MeshComp->SetupAttachment(Root);
			MeshComp->RegisterComponent();
			MeshComp->SetRelativeTransform(FTransform(Rot, Loc, Scale));
			MeshComp->SetCollisionObjectType(ECC_WorldStatic);
			MeshComp->SetCollisionResponseToAllChannels(ECR_Block);
			MeshComp->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
			MeshComp->SetGenerateOverlapEvents(false);
			MeshComp->SetCanEverAffectNavigation(false);
			MeshComp->SetCastShadow(Spec.bCastShadow);
			MeshComp->SetReceivesDecals(false);
			MeshComp->SetCullDistance(Spec.CullDistCm);

			bool bMatApplied = false;
			if (!Spec.MaterialPath.IsEmpty())
			{
				const FString MatPath = Spec.MaterialPath;
				if (UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, *MatPath))
				{
					if (MatPath.Contains(TEXT("M_ChaogeTerrain_PBR")))
						if (auto* DoubleSided = LoadObject<UMaterialInterface>(nullptr, *ThreeBodyScene::AssetPath(TEXT("MI_RockBack_Upland"))))
							Mat = DoubleSided;
					if (Spec.bHasTint && MatPath.Contains(TEXT("M_ChaogeTerrain_PBR")))
					{
						if (UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Mat, Director))
						{
							MID->SetVectorParameterValue(FName(TEXT("ZoneTint")), Spec.Tint);
							MID->SetScalarParameterValue(FName(TEXT("TintStrength")), Spec.TintStrength);
							MID->SetScalarParameterValue(FName(TEXT("RockAmount")), Spec.RockAmount);
							MID->SetScalarParameterValue(FName(TEXT("NormalStrength")), Spec.NormalStrength);
							MID->SetScalarParameterValue(FName(TEXT("RoughnessScale")), Spec.RoughnessScale);
							Runtime->MIDs.Add(MID);
							for (int32 S = 0; S < MeshComp->GetNumMaterials(); ++S) MeshComp->SetMaterial(S, MID);
							bMatApplied = true;
						}
					}
					else
					{
						for (int32 S = 0; S < MeshComp->GetNumMaterials(); ++S) MeshComp->SetMaterial(S, Mat);
						bMatApplied = true;
					}
				}
			}
			Runtime->Components.Add(MeshComp);
			++Runtime->RockCount;
			Runtime->RockTriangles += (int64)Spec.Triangles;

			++Runtime->RockCollisionCount;
			UE_LOG(LogThreeBody, Verbose, TEXT("ThreeBodyFabPass01: ROCK id=%s mesh=%s tris=%d collision=%d box=%d mat=%d x=%.1f z=%.1f scale=%.2f"),
				*Spec.Id, *MeshPath, Spec.Triangles, 1, 0, bMatApplied ? 1 : 0, Spec.X, Spec.Z, Spec.Scale);
		}

		// ---------------- 稀疏植被（实例化，低配无碰撞/无阴影/带剔除） ----------------
		for (const FFoliageGroup& G : Config.Foliage)
		{
			const FString MeshPath = G.MeshPath;
			UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *MeshPath);
			if (!Mesh)
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFabPass01: FOLIAGE_SKIP missing_mesh path=%s"), *MeshPath);
				continue;
			}
			const FBoxSphereBounds B = Mesh->GetBounds();
			const float BottomLocal = B.Origin.Z - B.BoxExtent.Z;
			UInstancedStaticMeshComponent* ISM = NewObject<UInstancedStaticMeshComponent>(Director);
			ISM->SetMobility(EComponentMobility::Movable);
			ISM->SetStaticMesh(Mesh);
			ISM->SetupAttachment(Root);
			ISM->RegisterComponent();
			ISM->SetRelativeTransform(FTransform::Identity);
			ISM->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			ISM->SetGenerateOverlapEvents(false);
			ISM->SetCanEverAffectNavigation(false);
			ISM->SetCastShadow(G.bCastShadow);
			ISM->SetReceivesDecals(false);
			ISM->SetCullDistances(FMath::RoundToInt(G.CullStartCm), FMath::RoundToInt(G.CullEndCm));
			if (!G.MaterialPath.IsEmpty())
			{
				if (UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, *G.MaterialPath))
				{
					for (int32 S = 0; S < ISM->GetNumMaterials(); ++S) ISM->SetMaterial(S, Mat);
				}
			}
			int32 Added = 0;
			for (const FFoliageInstance& Inst : G.Instances)
			{
				const float GroundCm = ThreeBodyLand::VisualHeightM(Inst.X, Inst.Z) * 100.0f;
				const float LocZ = GroundCm - G.SinkCm - BottomLocal * Inst.Scale;
				const FRotator Rot(0.0f, Inst.YawDeg, 0.0f);
				const FVector OffXY = Rot.RotateVector(FVector(B.Origin.X * Inst.Scale, B.Origin.Y * Inst.Scale, 0.0f));
				ISM->AddInstance(FTransform(Rot, FVector(Inst.X * 100.0f - OffXY.X, Inst.Z * 100.0f - OffXY.Y, LocZ), FVector(Inst.Scale)), false);
				++Added;
			}
			Runtime->Components.Add(ISM);
			Runtime->FoliageCount += Added;
			Runtime->FoliageTriangles += (int64)G.Triangles * Added;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFabPass01: FOLIAGE mesh=%s instances=%d tris_each=%d tris_total=%lld cull=%.0f..%.0f shadow=%d"),
				*MeshPath, Added, G.Triangles, (long long)((int64)G.Triangles * Added), G.CullStartCm, G.CullEndCm, G.bCastShadow ? 1 : 0);
		}

		// ---------------- B 营火 Niagara（反射加载，不改 Build.cs） ----------------
		if (bConfigOk && Config.FireIndex >= 0 && Config.FireIndex < ThreeBodyWorldData::NumFires && !Config.FireSystemPath.IsEmpty())
		{
			const FString SysPath = Config.FireSystemPath;
			UObject* System = LoadObject<UObject>(nullptr, *SysPath);
			if (!System || !System->GetClass()->GetName().Contains(TEXT("NiagaraSystem")))
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFabPass01: CAMPFIRE_VFX missing_or_wrong_class path=%s"), *SysPath);
			}
			else
			{
				UClass* NiagaraActorClass = LoadClass<AActor>(nullptr, TEXT("/Script/Niagara.NiagaraActor"));
				if (!NiagaraActorClass) NiagaraActorClass = FindObject<UClass>(nullptr, TEXT("/Script/Niagara.NiagaraActor"));
				if (!NiagaraActorClass)
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFabPass01: CAMPFIRE_VFX missing_niagara_actor_class"));
				}
				else
				{
					const FVector FireLoc = Director->FireLocationCm(Config.FireIndex);
					Runtime->FireWorldLocCm = FireLoc;
					const FTransform SpawnXf(FRotator::ZeroRotator, FireLoc + Config.FireOffsetCm, FVector(Config.FireScale));
					FActorSpawnParameters SP;
					SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
					SP.Owner = Director;
					AActor* NAActor = World->SpawnActor<AActor>(NiagaraActorClass, SpawnXf, SP);
					UActorComponent* NComp = nullptr;
					if (NAActor)
					{
						TArray<UActorComponent*> NComps;
						NAActor->GetComponents(NComps);
						for (UActorComponent* AC : NComps)
						{
							if (AC && AC->GetClass()->GetName().Contains(TEXT("NiagaraComponent")))
							{
								NComp = AC;
								break;
							}
						}
					}
					USceneComponent* NScene = Cast<USceneComponent>(NComp);
					if (!NAActor || !NComp || !NScene)
					{
						UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFabPass01: CAMPFIRE_VFX spawn_or_component_failed actor=%s"), NAActor ? TEXT("ok") : TEXT("null"));
						if (NAActor && IsValid(NAActor) && !IsEngineExitRequested()) NAActor->Destroy();
					}
					else
					{
						NAActor->AttachToActor(Director, FAttachmentTransformRules::KeepWorldTransform);
						SetNiagaraAssetByReflection(NComp, System);
						if (UPrimitiveComponent* Prim = Cast<UPrimitiveComponent>(NComp))
						{
							Prim->SetCollisionEnabled(ECollisionEnabled::NoCollision);
							Prim->SetGenerateOverlapEvents(false);
							Prim->SetCastShadow(false);
							Prim->SetReceivesDecals(false);
							Prim->SetCanEverAffectNavigation(false);
						}
						Runtime->NiagaraActor = NAActor;
						Runtime->NiagaraComp = NComp;
						Runtime->NiagaraScene = NScene;
						Runtime->bHasFabVfx = true;
						Runtime->bFireLit = Director->IsFireLit(Config.FireIndex);
						SetVfxActive(*Runtime, false, false);
						if (Runtime->bFireLit)
						{
							SetVfxActive(*Runtime, true, true);
						}
						if (Config.bSuppressLegacyFire0 && Config.FireIndex == 0)
						{
							ThreeBodyDirectorPrivate::SetLegacyFireSuppressed(Director, 0, true);
						}
						UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFabPass01: CAMPFIRE_VFX attached system=%s actor=%s fire=%d scale=%.2f active_radius_cm=%.0f lit=%d legacy_dynamic_suppressed=%d"),
							*SysPath, *NAActor->GetName(), Config.FireIndex, Config.FireScale, Config.FireActiveRadiusCm,
							Runtime->bFireLit ? 1 : 0, (Config.bSuppressLegacyFire0 && Config.FireIndex == 0) ? 1 : 0);
					}
				}
			}
		}

		// ---------------- 可选营火循环音效（随点燃状态播放/停止） ----------------
		if (bConfigOk && Config.FireIndex >= 0 && Config.FireIndex < ThreeBodyWorldData::NumFires && !Config.FireSoundPath.IsEmpty())
		{
			const FString SoundPath = Config.FireSoundPath;
			if (USoundBase* Sound = LoadObject<USoundBase>(nullptr, *SoundPath))
			{
				const FVector FireLoc = Director->FireLocationCm(Config.FireIndex);
				UAudioComponent* Audio = NewObject<UAudioComponent>(Director);
				Audio->SetMobility(EComponentMobility::Movable);
				Audio->SetupAttachment(Root);
				Audio->SetAutoActivate(false);
				Audio->RegisterComponent();
				Audio->SetWorldLocation(FireLoc);
				FSoundAttenuationSettings Falloff;
				Falloff.bAttenuate = true;
				Falloff.bSpatialize = true;
				Falloff.AttenuationShape = EAttenuationShape::Sphere;
				Falloff.AttenuationShapeExtents = FVector(160.f,0.f,0.f);
				Falloff.FalloffDistance = 1040.f;
				Audio->AdjustAttenuation(Falloff);
				Runtime->FireWorldLocCm = FireLoc;
				Runtime->FireIndex = Config.FireIndex;
				Runtime->bFireLit = Director->IsFireLit(Config.FireIndex);
				Audio->SetSound(Sound);
				Audio->SetVolumeMultiplier(Config.FireSoundVolume);
				Runtime->AudioComp = Audio;
				Runtime->bHasAudio = true;
				// Start only when the listener enters range.
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFabPass01: CAMPFIRE_AUDIO attached sound=%s volume=%.2f lit=%d"),
					*SoundPath, Config.FireSoundVolume, Director->IsFireLit(Config.FireIndex) ? 1 : 0);
			}
			else
			{
				UE_LOG(LogThreeBody, Verbose, TEXT("ThreeBodyFabPass01: CAMPFIRE_AUDIO skip missing sound=%s"), *SoundPath);
			}
		}

		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFabPass01: BUILD config_ok=%d rocks=%d collision_boxes=%d rock_tris=%lld foliage=%d foliage_tris=%lld campfire_vfx=%d audio=%d"),
			bConfigOk ? 1 : 0, Runtime->RockCount, Runtime->RockCollisionCount, (long long)Runtime->RockTriangles,
			Runtime->FoliageCount, (long long)Runtime->FoliageTriangles, Runtime->bHasFabVfx ? 1 : 0, Runtime->bHasAudio ? 1 : 0);
	}

	inline void OnFireLit(AThreeBodyWorldDirector* Director, int32 FireIndex, bool bLit)
	{
		TSharedPtr<FRuntime> R = FindRuntime(Director);
		if (!R.IsValid() || FireIndex != R->FireIndex) return;
		if (R->bFireLit == bLit) return;
		R->bFireLit = bLit;
		if (bLit)
		{
			SetVfxActive(*R, true, true);
		}
		else
		{
			SetVfxActive(*R, false, false);
		}
		if (R->bHasAudio && R->AudioComp.IsValid())
		{
			if (!bLit) R->AudioComp->Stop();
		}
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFabPass01: CAMPFIRE_STATE fire=%d lit=%d vfx_active=%d audio=%d"), FireIndex, bLit ? 1 : 0,
			R->bVfxActive ? 1 : 0, R->bHasAudio ? 1 : 0);
	}

	inline void Tick(AThreeBodyWorldDirector* Director, float Time, float DeltaTime, const FVector& FocusCm)
	{
		TSharedPtr<FRuntime> R = FindRuntime(Director);
		if (!R.IsValid()) return;
		if (UAudioComponent* AC = R->AudioComp.Get())
		{
			const double Distance = FVector::Dist(FocusCm, R->FireWorldLocCm);
			if (AC->IsPlaying())
			{
				if (!R->bFireLit || Distance >= 1200.) AC->Stop();
			}
			else if (R->bFireLit && Distance < 1100.) AC->FadeIn(.28f);
		}
		if (!R->bHasFabVfx) return;
		auto Request=ThreeBodyScene::Request(TEXT("campfire"));
		Request->SetBoolField(TEXT("lit"),R->bFireLit);
		Request->SetBoolField(TEXT("active"),R->bVfxActive);
		Request->SetNumberField(TEXT("distance"),FVector::Dist2D(FocusCm,R->FireWorldLocCm));
		Request->SetNumberField(TEXT("radius"),R->ActiveRadiusCm);
		float Plan[1];
		if (!ThreeBodyRuleQuery::Read(TEXT("sceneRuntime"), Request,Plan)) return;
		const bool bTarget=Plan[0]!=0;
		if (R->bVfxActive!=bTarget) SetVfxActive(*R,bTarget,bTarget);
	}
}
