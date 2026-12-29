#pragma once

// 朝歌外景私有实现：追随者真实 MetaHuman Bo（UE Optimized Low）接入。
// 仅由 ThreeBodyWorldDirector.cpp 包含；不参与 UHT，不单独编译。
// 约束：只读加载正式落盘资产；不修改资产；不拼装人体；不改头文件 / 类布局 / 跟随根 / 节拍 / 碰撞与交互逻辑。
// 服饰与短剑：由 ThreeBodyBoWardrobe.inl 挂在真实 Bo Body 的官方骨架组件之外（单 PMC 4 骨 LBS），不改 Bo 本体。

#include "ThreeBodyBoWardrobe.inl"
#include "UObject/UnrealType.h"
#include "GameFramework/Pawn.h"

namespace ThreeBodyFollower
{
	// 正式落盘资产（见 Docs/MH_BO.md 与 Tools/Cast/bo_assembly_manifest.json）。
	inline const TCHAR* const BoBlueprintClassPath =
		TEXT("/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low.BP_Bo_UE_Optimized_Low_C");

	// 本地合法 MetaHuman 模板动画（MetaHumanCharacter 插件自带；与 Bo 身体同为 metahuman_base_skel 骨名，
	// 运行时由 UE 的 SkeletonRemapping 按骨名/参考姿势安全重定向到 Bo 的独立骨架副本）。
	inline const TCHAR* const BoIdleAnimPath =
		TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Stand_Idle_Loop.AS_MH_Neutral_Stand_Idle_Loop");
	inline const TCHAR* const BoRunAnimPath =
		TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Run_Loop_F.AS_MH_Neutral_Run_Loop_F");
	inline const TCHAR* const BoIdleFallbackAnimPath =
		TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Technical_Loops/Idle/mhc_mh001_fmn_b_idle.mhc_mh001_fmn_b_idle");
	inline const TCHAR* const BoWalkFallbackAnimPath =
		TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Walk_Loop_F.AS_MH_Neutral_Walk_Loop_F");

	// ===== Stage/Wardrobe：Bo 正式服饰 + 带鞘青铜短剑接入 =====
	// ThreeBodyBoWardrobe.inl 读取真实 Bo Body 的官方 metahuman_base_skel / 当前组件空间姿态做 4 骨 LBS；
	// 不替换 Body / Face / Outfits 资产引用，不拼装假人。默认 30Hz，可经 ThreeBodyWardrobe::SetUpdateRateHz /
	// SetPaused / SetVisible / SetShellOffsetCm 调速、暂停、显隐与微调贴合外扩。
	inline const float WardrobeUpdateRateHz = 30.0f;
	inline const float WardrobeShellOffsetCm = 1.0f;

	struct FState
	{
		TWeakObjectPtr<AActor> Actor;
		TWeakObjectPtr<USceneComponent> Root;
		TWeakObjectPtr<USkeletalMeshComponent> Body;
		TWeakObjectPtr<USkeletalMeshComponent> Face;
		TWeakObjectPtr<USkeletalMeshComponent> Outfits;
		TWeakObjectPtr<UAnimSequence> IdleAnim;
		TWeakObjectPtr<UAnimSequence> MoveAnim;
		FVector LastRootLoc = FVector::ZeroVector;
		bool bHasLastRootLoc = false;
		bool bMoving = false;
		float MovingHold = 0.0f;
		float MoveRate = 1.0f;
		float ActTime = 0.0f;
		float WarmBlend = 0.0f;
		float LookYaw = 0.0f;
		bool bLoggedWarm = false;
		bool bLoggedCold = false;
	};

	inline TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FState>& StateMap()
	{
		static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FState> Map;
		return Map;
	}

	inline FState* FindState(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return nullptr;
		return StateMap().Find(TWeakObjectPtr<AThreeBodyWorldDirector>(Director));
	}

	inline FState& GetState(AThreeBodyWorldDirector* Director)
	{
		return StateMap().FindOrAdd(TWeakObjectPtr<AThreeBodyWorldDirector>(Director));
	}

	/** BuildWorld 重建前清理旧 Bo Actor 与状态（不影响其他人物）。 */
	inline void ResetFollower(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		if (UWorld* World = Director->GetWorld())
		{
			// 先拆服饰运行时（销毁 PMC 与 Ticker），避免重建/PIE 结束时残留第二套衣物。
			ThreeBodyWardrobe::Detach(World);
		}
		const TWeakObjectPtr<AThreeBodyWorldDirector> Key(Director);
		if (FState* S = StateMap().Find(Key))
		{
			if (AActor* Actor = S->Actor.Get())
			{
				if (IsValid(Actor))
				{
					Actor->Destroy();
				}
			}
			StateMap().Remove(Key);
		}
	}

	inline void DisableCollisionAndAutoControl(AActor* BoActor, int32& OutPrimitiveCount, int32& OutGroomCount)
	{
		OutPrimitiveCount = 0;
		OutGroomCount = 0;
		if (!BoActor) return;
		TArray<UActorComponent*> Components;
		BoActor->GetComponents(Components);
		for (UActorComponent* AC : Components)
		{
			if (!AC) continue;
			// 关闭自动激活标记（直接写公开位域，避免已注册组件调用 SetAutoActivate 的引擎警告）。
			AC->bAutoActivate = false;
			AC->SetCanEverAffectNavigation(false);
			if (AC->GetClass()->GetName().Contains(TEXT("Groom")))
			{
				++OutGroomCount;
			}
			if (UPrimitiveComponent* Prim = Cast<UPrimitiveComponent>(AC))
			{
				Prim->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				Prim->SetGenerateOverlapEvents(false);
				Prim->SetSimulatePhysics(false);
				Prim->SetEnableGravity(false);
				Prim->SetNotifyRigidBodyCollision(false);
				++OutPrimitiveCount;
			}
		}
	}

	inline void ConfigureSkinnedComponent(USkeletalMeshComponent* Comp, int32 ForcedLODIndex, bool bDisablePostProcess)
	{
		if (!Comp) return;
		Comp->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		const int32 NumLODs = Comp->GetNumLODs();
		const int32 Forced = (ForcedLODIndex >= 0 && ForcedLODIndex < NumLODs) ? (ForcedLODIndex + 1) : 0;
		Comp->SetForcedLOD(Forced);
		if (bDisablePostProcess)
		{
			Comp->SetDisablePostProcessBlueprint(true);
		}
	}

	inline void ApplySingleNodePose(USkeletalMeshComponent* Comp, UAnimSequence* Anim, bool bLoop, float PlayRate, float StartTime)
	{
		if (!Comp) return;
		Comp->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		if (Anim)
		{
			Comp->PlayAnimation(Anim, bLoop);
			Comp->SetPlayRate(PlayRate);
			if (StartTime > 0.0f)
			{
				Comp->SetPosition(StartTime, false);
			}
		}
		else
		{
			Comp->SetAnimation(nullptr);
		}
	}

	inline FString SafeMeshPath(const USkeletalMesh* Mesh)
	{
		return Mesh ? Mesh->GetPathName() : FString(TEXT("None"));
	}

	/** 只调整真实 Bo 的 Hair Groom 参数（长度略增、压住整齐侧分感），不替换/不新建任何毛发或身体资产。 */
	inline void TuneRealBoHair(AActor* BoActor, FString& OutHairLog)
	{
		int32 Tuned = 0;
		FString Names;
		if (BoActor)
		{
			TArray<UActorComponent*> Comps;
			BoActor->GetComponents(Comps);
			for (UActorComponent* AC : Comps)
			{
				if (!AC || !AC->GetClass()->GetName().Contains(TEXT("Groom"))) continue;
				bool bIsHairGroom = false;
				if (FObjectPropertyBase* Prop = FindFProperty<FObjectPropertyBase>(AC->GetClass(), FName(TEXT("GroomAsset"))))
				{
					if (UObject* GroomObj = Prop->GetObjectPropertyValue_InContainer(AC))
					{
						bIsHairGroom = GroomObj->GetName().Contains(TEXT("Hair"));
					}
				}
				if (!bIsHairGroom && (AC->GetName().Contains(TEXT("Hair")) || AC->GetName().Contains(TEXT("SideSwept"))))
				{
					bIsHairGroom = true;
				}
				if (!bIsHairGroom) continue;
				if (UFunction* FnEnable = AC->FindFunction(FName(TEXT("SetHairLengthScaleEnable"))))
				{
					uint8 Params[32];
					FMemory::Memzero(Params, sizeof(Params));
					Params[0] = 1;
					AC->ProcessEvent(FnEnable, Params);
				}
				if (UFunction* FnLen = AC->FindFunction(FName(TEXT("SetHairLengthScale"))))
				{
					uint8 Params[32];
					FMemory::Memzero(Params, sizeof(Params));
					*reinterpret_cast<float*>(Params) = 1.16f;
					AC->ProcessEvent(FnLen, Params);
					++Tuned;
					if (!Names.IsEmpty()) Names += TEXT(",");
					Names += AC->GetName();
				}
			}
		}
		OutHairLog = FString::Printf(TEXT("grooms_tuned=%d length_scale=1.16 names=%s"),
			Tuned, Names.IsEmpty() ? TEXT("none") : *Names);
	}

	inline UAnimSequence* LoadUsableAnim(const TCHAR* Path)
	{
		if (!Path || Path[0] == 0) return nullptr;
		UAnimSequence* Seq = LoadObject<UAnimSequence>(nullptr, Path);
		if (!Seq || !Seq->GetSkeleton() || Seq->IsValidAdditive())
		{
			return nullptr;
		}
		return Seq;
	}

	inline float DesiredMoveRate(const FState& S, float Speed)
	{
		const UAnimSequence* Move = S.MoveAnim.Get();
		const FString MoveName = Move ? Move->GetName() : FString();
		if (MoveName.Contains(TEXT("Walk")))
		{
			return FMath::Clamp(Speed / 170.0f, 0.90f, 2.20f);
		}
		return FMath::Clamp(Speed / 420.0f, 0.85f, 1.35f);
	}

	/** Stage/Wardrobe 服装接入实现：把长袍/短斗篷/兽皮/腰带/带鞘青铜短剑挂到真实 Bo Body 官方骨架。
	 *  成功后隐藏 Bo 默认白 T 恤/短裤 Outfits（防领口/下摆/裤脚从长袍穿出）；失败保持默认服装可见并告警。
	 *  绝不创建替身/假人，也不替换或改写 Bo 的 Body/Face/Skeleton 资产。 */
	inline void TryApplyBoWardrobe(AActor* BoActor, USkeletalMeshComponent* Body, USkeletalMeshComponent* Outfits, FString& OutHookLog)
	{
		if (!BoActor || !Body || !Body->GetWorld())
		{
			OutHookLog = TEXT("wardrobe_skip_invalid_bo_body fallback=default_bo_outfit");
			if (Outfits)
			{
				Outfits->SetVisibility(true, true);
			}
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFollower: WARDROBE_HOOK %s"), *OutHookLog);
			return;
		}

		UWorld* World = Body->GetWorld();
		const bool bAttached = ThreeBodyWardrobe::AttachToBo(BoActor, Body, WardrobeShellOffsetCm);
		if (!bAttached || !ThreeBodyWardrobe::IsAttached(World))
		{
			OutHookLog = TEXT("wardrobe_attach_failed fallback=default_bo_outfit");
			if (Outfits)
			{
				Outfits->SetVisibility(true, true);
			}
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFollower: WARDROBE_HOOK %s body=%s default_outfit_visible=1"),
				*OutHookLog, *Body->GetName());
			return;
		}

		// 只隐藏 Bo 装配体自带的默认服装组件（白 T 恤/短裤），不动 Body / Face / Groom / 骨架。
		int32 HiddenOutfitCount = 0;
		if (Outfits)
		{
			Outfits->SetVisibility(false, true);
			++HiddenOutfitCount;
		}
		ThreeBodyWardrobe::SetUpdateRateHz(World, WardrobeUpdateRateHz);
		if (BoActor->IsHidden())
		{
			ThreeBodyWardrobe::SetVisible(World, false);
		}
		int32 WardrobeVerts = 0;
		int32 WardrobeTris = 0;
		ThreeBodyWardrobe::GetStats(World, WardrobeVerts, WardrobeTris);
		OutHookLog = FString::Printf(TEXT("wardrobe_attached verts=%d tris=%d shell_cm=%.2f update_hz=%.1f default_outfit_hidden=%d fallback=off"),
			WardrobeVerts, WardrobeTris, WardrobeShellOffsetCm, WardrobeUpdateRateHz, HiddenOutfitCount);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: WARDROBE_HOOK %s body=%s outfit_comp=%s"),
			*OutHookLog, *Body->GetName(), Outfits ? *Outfits->GetName() : TEXT("None"));
	}

	/** 生成并配置真实 Bo 追随者；失败时返回 false 并给出原因，由调用方保留旧几何人防软锁。 */
	inline bool BuildRealFollower(AThreeBodyWorldDirector* Director, USceneComponent* Root, FString& OutFailureReason)
	{
		OutFailureReason.Reset();
		UWorld* World = Director ? Director->GetWorld() : nullptr;
		if (!World || !Root)
		{
			OutFailureReason = TEXT("no_world_or_follower_root");
			return false;
		}

		UClass* BPClass = LoadClass<AActor>(nullptr, BoBlueprintClassPath);
		if (!BPClass || !BPClass->IsChildOf(AActor::StaticClass()))
		{
			OutFailureReason = FString::Printf(TEXT("blueprint_class_load_failed path=%s"), BoBlueprintClassPath);
			return false;
		}

		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		Params.Owner = Director;
		const FTransform RootXf = Root->GetComponentTransform();
		AActor* BoActor = World->SpawnActor<AActor>(BPClass, RootXf, Params);
		if (!BoActor)
		{
			OutFailureReason = FString::Printf(TEXT("spawn_failed class=%s"), *BPClass->GetPathName());
			return false;
		}

		if (USceneComponent* BoRoot = BoActor->GetRootComponent())
		{
			BoRoot->SetMobility(EComponentMobility::Movable);
		}
		if (!BoActor->AttachToComponent(Root, FAttachmentTransformRules::KeepWorldTransform))
		{
			OutFailureReason = TEXT("attach_to_follower_root_failed");
			if (IsValid(BoActor)) BoActor->Destroy();
			return false;
		}
		// 地面 / 朝向 / 尺度：Bo 网格正向为 +Y（下巴/脚尖朝 +Y，左侧在 +X），追随者根正向为 +X；
		// 相对偏航 -90° 将 Bo 正面转到根 +X；脚底在网格原点，贴地；自然尺度 1.0。
		BoActor->SetActorRelativeTransform(FTransform(FRotator(0.0f, -90.0f, 0.0f), FVector::ZeroVector, FVector(1.0f, 1.0f, 1.0f)));
		BoActor->SetActorTickEnabled(false);

		TArray<USkeletalMeshComponent*> SkelComps;
		BoActor->GetComponents(SkelComps);
		USkeletalMeshComponent* Body = nullptr;
		USkeletalMeshComponent* Face = nullptr;
		USkeletalMeshComponent* Outfits = nullptr;
		for (USkeletalMeshComponent* Comp : SkelComps)
		{
			if (!Comp) continue;
			const FString MeshPath = SafeMeshPath(Comp->GetSkeletalMeshAsset());
			if (MeshPath.Contains(TEXT("SKM_MHC_Bo_Candidate_BodyMesh")))
			{
				Body = Comp;
			}
			else if (MeshPath.Contains(TEXT("SKM_MHC_Bo_Candidate_FaceMesh")))
			{
				Face = Comp;
			}
			else if (MeshPath.Contains(TEXT("MHC_Bo_Candidate_Outfits")))
			{
				Outfits = Comp;
			}
		}
		if (!Body || !Face)
		{
			OutFailureReason = FString::Printf(TEXT("real_body_or_face_missing body=%s face=%s"),
				Body ? TEXT("ok") : TEXT("missing"), Face ? TEXT("ok") : TEXT("missing"));
			if (IsValid(BoActor)) BoActor->Destroy();
			return false;
		}

		USkeletalMesh* BodyMesh = Body->GetSkeletalMeshAsset();
		USkeletalMesh* FaceMesh = Face->GetSkeletalMeshAsset();
		USkeletalMesh* OutfitMesh = Outfits ? Outfits->GetSkeletalMeshAsset() : nullptr;
		const int32 BodyBones = BodyMesh ? BodyMesh->GetRefSkeleton().GetRawBoneNum() : 0;
		const int32 FaceBones = FaceMesh ? FaceMesh->GetRefSkeleton().GetRawBoneNum() : 0;
		int32 FacialBones = 0;
		if (FaceMesh)
		{
			const FReferenceSkeleton& FaceRef = FaceMesh->GetRefSkeleton();
			for (int32 I = 0; I < FaceRef.GetRawBoneNum(); ++I)
			{
				if (FaceRef.GetBoneName(I).ToString().StartsWith(TEXT("FACIAL")))
				{
					++FacialBones;
				}
			}
		}
		const bool bHasHeadBone = BodyMesh && BodyMesh->GetRefSkeleton().FindBoneIndex(FName(TEXT("head"))) != INDEX_NONE;
		if (BodyBones < 100 || !bHasHeadBone || FaceBones < 100 || FacialBones < 100)
		{
			OutFailureReason = FString::Printf(TEXT("not_real_bo_body_or_face body_bones=%d head_bone=%s face_bones=%d facial_bones=%d"),
				BodyBones, bHasHeadBone ? TEXT("yes") : TEXT("no"), FaceBones, FacialBones);
			if (IsValid(BoActor)) BoActor->Destroy();
			return false;
		}

		int32 PrimCount = 0;
		int32 GroomCount = 0;
		DisableCollisionAndAutoControl(BoActor, PrimCount, GroomCount);

		// LOD：Body/Face 为 2 档、Outfits 为 4 档；统一强制 LOD1，避免 LOD0 高开销；LODSync 也锁定 LOD1。
		ConfigureSkinnedComponent(Body, 1, true);
		ConfigureSkinnedComponent(Face, 1, true);
		ConfigureSkinnedComponent(Outfits, 1, true);
		{
			TArray<UActorComponent*> AllComps;
			BoActor->GetComponents(AllComps);
			for (UActorComponent* AC : AllComps)
			{
				if (ULODSyncComponent* LODSync = Cast<ULODSyncComponent>(AC))
				{
					LODSync->ForcedLOD = 1;
					LODSync->MinLOD = 1;
				}
			}
		}

		// 真实脸与服装只做身体 leader pose 跟随，不再运行 ABP_Face / RigLogic / Clothing PostProcess 高开销路径。
		Face->SetLeaderPoseComponent(Body, false, false);
		Face->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Face->SetAnimation(nullptr);
		if (Outfits)
		{
			Outfits->SetLeaderPoseComponent(Body, false, false);
			Outfits->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Outfits->SetAnimation(nullptr);
		}

		// 本地合法 MetaHuman 动画：优先 UEFNAnimPreset 的 Stand_Idle_Loop / Run_Loop_F，缺失再用模板 Idle / Walk。
		UAnimSequence* IdleAnim = LoadUsableAnim(BoIdleAnimPath);
		if (!IdleAnim) IdleAnim = LoadUsableAnim(BoIdleFallbackAnimPath);
		UAnimSequence* MoveAnim = LoadUsableAnim(BoRunAnimPath);
		if (!MoveAnim) MoveAnim = LoadUsableAnim(BoWalkFallbackAnimPath);
		if (!IdleAnim)
		{
			// 没有 idle 可回退时不启用移动循环，避免静止时停在跑步姿势。
			MoveAnim = nullptr;
		}

		if (IdleAnim)
		{
			ApplySingleNodePose(Body, IdleAnim, true, 1.0f, 0.0f);
		}
		else
		{
			// 保底：真实 Bo 仍保留；仅警告默认参考姿势（A-pose），绝不拼装/退回几何人体。
			Body->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Body->SetAnimation(nullptr);
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyFollower: ANIM_FALLBACK no_local_idle_anim; real Bo kept with reference A-pose (no fabricated body)."));
		}

		FString HookLog;
		TryApplyBoWardrobe(BoActor, Body, Outfits, HookLog);
		FString HairLog;
		TuneRealBoHair(BoActor, HairLog);

		FState& S = GetState(Director);
		S = FState();
		S.Actor = BoActor;
		S.Root = Root;
		S.Body = Body;
		S.Face = Face;
		S.Outfits = Outfits;
		S.IdleAnim = IdleAnim;
		S.MoveAnim = MoveAnim;
		S.bHasLastRootLoc = false;
		S.bMoving = false;
		S.MovingHold = 0.0f;
		S.MoveRate = 1.0f;
		S.ActTime = 0.0f;
		S.WarmBlend = 0.0f;
		S.LookYaw = 0.0f;
		S.bLoggedWarm = false;
		S.bLoggedCold = false;

		const USkeleton* IdleSkel = IdleAnim ? IdleAnim->GetSkeleton() : nullptr;
		const USkeleton* BodySkel = BodyMesh ? BodyMesh->GetSkeleton() : nullptr;
		const bool bSameSkel = (IdleSkel && BodySkel && IdleSkel == BodySkel);

		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low blueprint=%s actor=%s attach_root=%s rel_loc=(0,0,0) rel_yaw=-90 mesh_forward=+Y root_forward=+X rel_scale=1.00 ground=feet"),
			*BPClass->GetPathName(), *BoActor->GetName(), *Root->GetName());
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: BODY comp=%s mesh=%s bones=%d head_bone=yes lod_count=%d forced_lod=1"),
			*Body->GetName(), *SafeMeshPath(BodyMesh), BodyBones, Body->GetNumLODs());
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: FACE comp=%s mesh=%s bones=%d facial_bones=%d leader_pose=%s anim=neutral_ref_only lod_count=%d forced_lod=1"),
			*Face->GetName(), *SafeMeshPath(FaceMesh), FaceBones, FacialBones, *Body->GetName(), Face->GetNumLODs());
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: OUTFIT comp=%s mesh=%s lod_count=%d forced_lod=1 leader_pose=%s"),
			Outfits ? *Outfits->GetName() : TEXT("None"), *SafeMeshPath(OutfitMesh), Outfits ? Outfits->GetNumLODs() : 0, *Body->GetName());
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: COMPONENTS primitives=%d grooms=%d collision=NoCollision overlap=off physics=off auto_activate=off actor_tick=off face_anim_bp=off outfit_post_bp=off lod_sync_forced=1 legacy_geometry=skipped unique_follower=Bo"),
			PrimCount, GroomCount);
		if (IdleAnim)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: ANIM idle=%s len=%.2fs move=%s len=%.2fs pose=A_pose_fixed_by_local_anim anim_skel=%s body_skel=%s retarget=%s"),
				*IdleAnim->GetName(), IdleAnim->GetPlayLength(),
				MoveAnim ? *MoveAnim->GetName() : TEXT("None"), MoveAnim ? MoveAnim->GetPlayLength() : 0.0f,
				IdleSkel ? *IdleSkel->GetPathName() : TEXT("None"),
				BodySkel ? *BodySkel->GetPathName() : TEXT("None"),
				bSameSkel ? TEXT("direct") : TEXT("UE_skeleton_name_remap"));
		}
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: WARDROBE_HOOK %s"), *HookLog);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: HAIR_STYLE %s"), *HairLog);
		return true;
	}

	/** 每帧根据追随者根实际位移在 idle / run（或 walk）间切换；传送与静止保持 idle。 */
	inline void UpdateFollower(AThreeBodyWorldDirector* Director, float DeltaTime)
	{
		FState* S = FindState(Director);
		if (!S) return;
		USkeletalMeshComponent* Body = S->Body.Get();
		USceneComponent* Root = S->Root.Get();
		if (!Body || !Root) return;

		const FVector Loc = Root->GetComponentLocation();
		if (!S->bHasLastRootLoc)
		{
			S->LastRootLoc = Loc;
			S->bHasLastRootLoc = true;
			return;
		}
		const float Dist = FVector::Dist2D(Loc, S->LastRootLoc);
		S->LastRootLoc = Loc;
		if (DeltaTime <= 0.0f)
		{
			return;
		}
		S->ActTime += FMath::Clamp(DeltaTime, 0.0f, 0.1f);

		// 远距传送 / 场景重置不触发跑步动画，避免一帧位移被误判为高速移动。
		if (Dist > 300.0f)
		{
			S->MovingHold = 0.0f;
			S->LookYaw = 0.0f;
			if (S->bMoving)
			{
				S->bMoving = false;
				S->MoveRate = 1.0f;
				if (UAnimSequence* Idle = S->IdleAnim.Get())
				{
					ApplySingleNodePose(Body, Idle, true, 1.0f, 0.0f);
				}
			}
			return;
		}

		const float Speed = Dist / FMath::Max(DeltaTime, 0.0001f);
		if (Speed > 120.0f)
		{
			S->MovingHold = FMath::Min(S->MovingHold + DeltaTime, 0.5f);
		}
		else
		{
			S->MovingHold = FMath::Max(S->MovingHold - DeltaTime * 2.0f, 0.0f);
		}
		const bool bWantMove = S->MovingHold > 0.12f;

		if (bWantMove && !S->bMoving)
		{
			if (UAnimSequence* Move = S->MoveAnim.Get())
			{
				const float Rate = DesiredMoveRate(*S, Speed);
				S->bMoving = true;
				S->MoveRate = Rate;
				ApplySingleNodePose(Body, Move, true, Rate, 0.0f);
				UE_LOG(LogThreeBody, Verbose, TEXT("ThreeBodyFollower: ANIM_SWITCH idle->move speed=%.0fcm/s rate=%.2f"), Speed, Rate);
			}
		}
		else if (!bWantMove && S->bMoving)
		{
			if (UAnimSequence* Idle = S->IdleAnim.Get())
			{
				S->bMoving = false;
				S->MoveRate = 1.0f;
				ApplySingleNodePose(Body, Idle, true, 1.0f, 0.0f);
				UE_LOG(LogThreeBody, Verbose, TEXT("ThreeBodyFollower: ANIM_SWITCH move->idle"));
			}
		}
		else if (S->bMoving)
		{
			const float Rate = DesiredMoveRate(*S, Speed);
			if (FMath::Abs(Rate - S->MoveRate) > 0.08f)
			{
				S->MoveRate = Rate;
				Body->SetPlayRate(Rate);
			}
		}

		// ---- 角色表现层（仍是真实 MetaHuman Bo + 官方 idle/run 动画，不替换网格/骨架）----
		AActor* BoActor = S->Actor.Get();
		UWorld* World = Body->GetWorld();
		if (BoActor && World)
		{
			const float Dt = FMath::Clamp(DeltaTime, 0.0f, 0.1f);
			const FVector BoLoc = Root->GetComponentLocation();
			const FRotator RootRot = Root->GetComponentRotation();
			const bool bFireLit = Director && Director->IsFireLit(0);
			const FVector FireLoc = Director ? Director->FireLocationCm(0) : FVector::ZeroVector;
			const float DistFire = FVector::Dist2D(BoLoc, FireLoc);
			APlayerController* PC = World->GetFirstPlayerController();
			APawn* Hero = PC ? PC->GetPawn() : nullptr;
			const float DistHero = Hero ? FVector::Dist2D(BoLoc, Hero->GetActorLocation()) : 1.0e9f;
			const bool bNearLitFire = bFireLit && DistFire < 780.0f && FireLoc.SizeSquared2D() > 1.0f;
			const bool bIdleNow = !S->bMoving && Speed < 80.0f;

			const float WarmTarget = (bNearLitFire && bIdleNow) ? 1.0f : 0.0f;
			S->WarmBlend = FMath::FInterpTo(S->WarmBlend, WarmTarget, Dt, 3.2f);

			float TargetLook = 0.0f;
			if (bIdleNow)
			{
				FVector LookAt;
				bool bHasLook = false;
				if (bNearLitFire && DistFire > 95.0f)
				{
					LookAt = FireLoc;
					bHasLook = true;
				}
				else if (Hero && DistHero > 90.0f && DistHero < 540.0f)
				{
					LookAt = Hero->GetActorLocation();
					bHasLook = true;
				}
				if (bHasLook)
				{
					const float TargetWorldYaw = FMath::RadiansToDegrees(FMath::Atan2(LookAt.Y - BoLoc.Y, LookAt.X - BoLoc.X));
					TargetLook = FMath::Clamp(FMath::UnwindDegrees(TargetWorldYaw - RootRot.Yaw), -58.0f, 58.0f);
				}
			}
			S->LookYaw = FMath::FInterpTo(S->LookYaw, TargetLook, Dt, 3.0f);

			const float T = S->ActTime;
			const float Cold = 1.0f - S->WarmBlend;
			const float ShiverRoll = bIdleNow ? (Cold * 0.65f * FMath::Sin(T * 11.0f)) : 0.0f;
			const float ShiverYaw = bIdleNow ? (Cold * 0.55f * FMath::Sin(T * 13.7f + 0.6f)) : 0.0f;
			const float LeanDeg = S->bMoving
				? 1.0f
				: (1.8f + 2.0f * Cold + 3.4f * S->WarmBlend + 0.7f * S->WarmBlend * FMath::Sin(T * 1.8f));
			const float BobZ = S->bMoving
				? 0.0f
				: (-0.6f * Cold - 1.8f * S->WarmBlend + 0.35f * S->WarmBlend * FMath::Sin(T * 2.1f)
					+ 0.12f * Cold * FMath::Sin(T * 11.0f));
			// BoActor 相对 Root 的基准为 Yaw=-90（Bo +Y 朝向 Root +X）。Lean 绕父空间 Y 轴向前俯身，Roll 绕 X 轴寒颤。
			const FQuat BaseYawQ(FVector::UpVector, FMath::DegreesToRadians(-90.0f + S->LookYaw + ShiverYaw));
			const FQuat LeanQ(FVector(0.0f, 1.0f, 0.0f), FMath::DegreesToRadians(-LeanDeg));
			const FQuat RollQ(FVector(1.0f, 0.0f, 0.0f), FMath::DegreesToRadians(ShiverRoll));
			BoActor->SetActorRelativeTransform(FTransform(RollQ * LeanQ * BaseYawQ, FVector(0.0f, 0.0f, BobZ), FVector(1.0f)));

			if (S->WarmBlend > 0.72f && !S->bLoggedWarm)
			{
				S->bLoggedWarm = true;
				S->bLoggedCold = false;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: BO_PERF state=warm_fire real_metahuman=Bo dist_fire_cm=%.0f lean_deg=%.1f look_yaw=%.1f warm=%.2f anim=%s wardrobe_secondary=on"),
					DistFire, LeanDeg, S->LookYaw, S->WarmBlend, S->bMoving ? TEXT("move") : TEXT("idle"));
			}
			else if (S->WarmBlend < 0.05f && !S->bLoggedCold)
			{
				S->bLoggedCold = true;
				S->bLoggedWarm = false;
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyFollower: BO_PERF state=cold_brace real_metahuman=Bo dist_hero_cm=%.0f shiver_deg=0.65 anim=%s wardrobe_secondary=on"),
					DistHero, S->bMoving ? TEXT("move") : TEXT("idle"));
			}
		}
	}
}
