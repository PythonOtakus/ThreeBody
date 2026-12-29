#pragma once

// 行旅者 GaitStudio 原生运动驱动（非反射、仅由 ThreeBodyHeroGuardPass.inl 在同一编译单元内包含）。
// 架构（不写姿态、不采样/混合 FCompactPose，不新增 UCLASS/USTRUCT/UPROPERTY/UFUNCTION）：
//   - 隐藏 Source(SKM_Quinn_Simple / SKM_Manny_Simple, SK_Mannequin 骨架) 挂载由编辑期脚本生成的
//     /Game/Guard/GaitStudio/ABP_GuardGaitSource_C（继承现有 ABP_Unarmed 的原生状态机/DefaultSlot/FootIK，
//     仅通过官方 AddNodeAssetOverride 替换 BlendSpace、Idle、FallLoop 为 MotionTransfer 重定向后的 GASP 动捕）；
//   - Body(SK_Guard) 继续由现有 ABP_Guard + RTG_Guard 重定向，布料/材质/灯光/Groom/输入全部不变；
//   - 蹲伏 idle/walk：由 C++ 在同一个 DefaultSlot 上播放原生动态 Montage（CreateSlotAnimationAsDynamicMontage），
//     以原生 BlendIn/BlendOut 交叉混合，滞回+去抖防止重复切换；速率按实测自然步速夹紧（0.65..1.35）；
//   - 跳落：FallLoop 已由 GASP 下落循环替换；可选 Jump/Land 原生 Montage 叠加仅在 Saved/GaitStudio/runtime_tuning.json
//     由构建脚本依据 MotionTransfer 实测运动报告确认相位后启用（默认关闭，失败时退回 ABP 原生起跳/落地状态）；
//   - 全部 UObject 由 FHeroImpl::GCObjects 持有，Shutdown 只清空指针，不调用引擎析构/不保留跨 PIE 静态状态；
//   - 任何阶段（配置关闭、资产缺失、ABP 实例创建失败）都自动回退到现有单节点 legacy 路径。

struct FGaitTuning
{
	bool bEnabled = true;
	float CrouchWalkEnterSpeed = 85.0f;
	float CrouchWalkExitSpeed = 55.0f;
	float CrouchSwitchDebounce = 0.12f;
	float CrouchWalkNaturalSpeed = 190.0f;
	float CrouchWalkRateMin = 0.65f;
	float CrouchWalkRateMax = 1.35f;
	float CrouchBlendIn = 0.24f;
	float CrouchBlendOut = 0.28f;
	bool bJumpOverlayEnabled = false;
	float JumpOverlayHold = 0.45f;
	float JumpOverlayBlendOut = 0.14f;
	bool bLandOverlayEnabled = false;
	float LandOverlayHold = 0.75f;
	float LandOverlayBlendOut = 0.25f;
};

enum class EGaitOverlay : uint8
{
	None,
	CrouchIdle,
	CrouchWalk,
	JumpAir,
	Land
};

inline const TCHAR* GaitOverlayName(EGaitOverlay Overlay)
{
	switch (Overlay)
	{
	case EGaitOverlay::CrouchIdle: return TEXT("crouch_idle");
	case EGaitOverlay::CrouchWalk: return TEXT("crouch_walk");
	case EGaitOverlay::JumpAir: return TEXT("jump_air");
	case EGaitOverlay::Land: return TEXT("land");
	default: return TEXT("none");
	}
}

inline FString GaitAbpAssetPath()
{
	return FString(TEXT("/Game/Guard/GaitStudio/ABP_GuardGaitSource.ABP_GuardGaitSource"));
}

inline FString GaitAbpClassPath()
{
	return FString(TEXT("/Game/Guard/GaitStudio/ABP_GuardGaitSource.ABP_GuardGaitSource_C"));
}

inline FString GaitMakeOutputObjectPath(const TCHAR* AssetName)
{
	return FString::Printf(TEXT("/Game/Guard/MotionTransfer/Anims/%s.%s"), AssetName, AssetName);
}

inline void GaitCollectRolePaths(const TCHAR* Role, TArray<FString>& Out)
{
	Out.Reset();
	auto Add = [&Out](const TCHAR* Name)
	{
		Out.AddUnique(GaitMakeOutputObjectPath(Name));
	};
	if (FCString::Strcmp(Role, TEXT("crouch_idle")) == 0)
	{
		Add(TEXT("MT_LookAtPOI_test_crouch_loop"));
		Add(TEXT("MT_M_Neutral_Crouch_Idle_Loop"));
	}
	else if (FCString::Strcmp(Role, TEXT("crouch_walk")) == 0)
	{
		Add(TEXT("MT_M_Neutral_Crouch_Loop_F"));
		Add(TEXT("MT_M_Relaxed_Crouch_Loop_F"));
		Add(TEXT("MT_M_Neutral_Crouch_Loop_FL"));
		Add(TEXT("MT_M_Relaxed_Crouch_Loop_FL"));
	}
	else if (FCString::Strcmp(Role, TEXT("jump_start")) == 0)
	{
		Add(TEXT("MT_M_Relaxed_Jump_F_Start_Stand_Lfoot"));
	}
	else if (FCString::Strcmp(Role, TEXT("land")) == 0)
	{
		Add(TEXT("MT_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot"));
	}
}

inline bool GaitPackageExists(const FString& ObjectPath)
{
	FString Pkg = ObjectPath;
	const int32 Slash = Pkg.Find(TEXT("/"), ESearchCase::CaseSensitive, ESearchDir::FromEnd);
	const int32 Dot = Pkg.Find(TEXT("."), ESearchCase::CaseSensitive, ESearchDir::FromEnd);
	if (Dot != INDEX_NONE && Dot > Slash)
	{
		Pkg = Pkg.Left(Dot);
	}
	return !Pkg.IsEmpty() && FPackageName::DoesPackageExist(Pkg);
}

struct FGaitRuntime
{
	FGaitTuning Tuning;
	FString TuningSource;

	bool bActive = false;
	bool bResolved = false;

	UClass* AbpClass = nullptr;
	UAnimSequence* CrouchIdleSeq = nullptr;
	UAnimSequence* CrouchWalkSeq = nullptr;
	UAnimSequence* JumpSeq = nullptr;
	UAnimSequence* LandSeq = nullptr;

	UAnimMontage* CrouchIdleMontage = nullptr;
	UAnimMontage* CrouchWalkMontage = nullptr;
	UAnimMontage* JumpMontage = nullptr;
	UAnimMontage* LandMontage = nullptr;

	EGaitOverlay ActiveOverlay = EGaitOverlay::None;
	UAnimMontage* ActiveMontage = nullptr;
	float OverlayTime = 0.0f;
	float CrouchPendingTime = 0.0f;
	bool bPrevAirborne = false;
	float LastCrouchWalkRate = -1.0f;
	FString LastLogSignature;

	// ---------------------------------------------------------------- tuning (optional Saved override)
	void LoadTuning()
	{
		Tuning = FGaitTuning();
		TuningSource = TEXT("default");
		const FString Path = FPaths::ProjectSavedDir() / TEXT("GaitStudio/runtime_tuning.json");
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			return;
		}
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<TCHAR>> Reader = TJsonReaderFactory<TCHAR>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GAIT_TUNING_ERR path=%s action=use_defaults"), *Path);
			return;
		}
		ReadBool(Root, TEXT("enabled"), Tuning.bEnabled);
		const TSharedPtr<FJsonObject>* Sub = nullptr;
		if (Root->TryGetObjectField(TEXT("crouch"), Sub) && Sub && Sub->IsValid())
		{
			ReadNum(*Sub, TEXT("walk_enter_speed_cm_s"), Tuning.CrouchWalkEnterSpeed);
			ReadNum(*Sub, TEXT("walk_exit_speed_cm_s"), Tuning.CrouchWalkExitSpeed);
			ReadNum(*Sub, TEXT("switch_debounce_sec"), Tuning.CrouchSwitchDebounce);
			ReadNum(*Sub, TEXT("walk_natural_speed_cm_s"), Tuning.CrouchWalkNaturalSpeed);
			ReadNum(*Sub, TEXT("walk_play_rate_min"), Tuning.CrouchWalkRateMin);
			ReadNum(*Sub, TEXT("walk_play_rate_max"), Tuning.CrouchWalkRateMax);
			ReadNum(*Sub, TEXT("blend_in_sec"), Tuning.CrouchBlendIn);
			ReadNum(*Sub, TEXT("blend_out_sec"), Tuning.CrouchBlendOut);
		}
		if (Root->TryGetObjectField(TEXT("jump_overlay"), Sub) && Sub && Sub->IsValid())
		{
			ReadBool(*Sub, TEXT("enabled"), Tuning.bJumpOverlayEnabled);
			ReadNum(*Sub, TEXT("hold_sec"), Tuning.JumpOverlayHold);
			ReadNum(*Sub, TEXT("blend_out_sec"), Tuning.JumpOverlayBlendOut);
		}
		if (Root->TryGetObjectField(TEXT("land_overlay"), Sub) && Sub && Sub->IsValid())
		{
			ReadBool(*Sub, TEXT("enabled"), Tuning.bLandOverlayEnabled);
			ReadNum(*Sub, TEXT("hold_sec"), Tuning.LandOverlayHold);
			ReadNum(*Sub, TEXT("blend_out_sec"), Tuning.LandOverlayBlendOut);
		}
		Tuning.CrouchWalkEnterSpeed = FMath::Clamp(Tuning.CrouchWalkEnterSpeed, 10.0f, 300.0f);
		Tuning.CrouchWalkExitSpeed = FMath::Clamp(Tuning.CrouchWalkExitSpeed, 0.0f, Tuning.CrouchWalkEnterSpeed - 1.0f);
		Tuning.CrouchSwitchDebounce = FMath::Clamp(Tuning.CrouchSwitchDebounce, 0.0f, 0.5f);
		Tuning.CrouchWalkNaturalSpeed = FMath::Clamp(Tuning.CrouchWalkNaturalSpeed, 40.0f, 600.0f);
		Tuning.CrouchWalkRateMin = FMath::Clamp(Tuning.CrouchWalkRateMin, 0.3f, 1.0f);
		Tuning.CrouchWalkRateMax = FMath::Clamp(Tuning.CrouchWalkRateMax, Tuning.CrouchWalkRateMin, 1.6f);
		Tuning.CrouchBlendIn = FMath::Clamp(Tuning.CrouchBlendIn, 0.02f, 0.6f);
		Tuning.CrouchBlendOut = FMath::Clamp(Tuning.CrouchBlendOut, 0.02f, 0.6f);
		Tuning.JumpOverlayHold = FMath::Clamp(Tuning.JumpOverlayHold, 0.10f, 1.50f);
		Tuning.JumpOverlayBlendOut = FMath::Clamp(Tuning.JumpOverlayBlendOut, 0.02f, 0.5f);
		Tuning.LandOverlayHold = FMath::Clamp(Tuning.LandOverlayHold, 0.20f, 2.0f);
		Tuning.LandOverlayBlendOut = FMath::Clamp(Tuning.LandOverlayBlendOut, 0.02f, 0.6f);
		TuningSource = Path;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_GAIT_TUNING path=%s enabled=%d crouch_enter=%.1f crouch_exit=%.1f natural=%.1f jump_overlay=%d land_overlay=%d"),
			*Path, Tuning.bEnabled ? 1 : 0, Tuning.CrouchWalkEnterSpeed, Tuning.CrouchWalkExitSpeed, Tuning.CrouchWalkNaturalSpeed,
			Tuning.bJumpOverlayEnabled ? 1 : 0, Tuning.bLandOverlayEnabled ? 1 : 0);
	}

	// ---------------------------------------------------------------- async load paths
	void AppendLoadPaths(TArray<FSoftObjectPath>& Paths) const
	{
		if (!Tuning.bEnabled)
		{
			return;
		}
		auto AddPath = [&Paths](const FString& ObjectPath)
		{
			if (ObjectPath.IsEmpty() || !GaitPackageExists(ObjectPath))
			{
				return;
			}
			Paths.AddUnique(FSoftObjectPath(NormalizeObjectPath(ObjectPath)));
		};
		AddPath(GaitAbpAssetPath());
		AddPath(GaitAbpClassPath());
		const TCHAR* Roles[] = { TEXT("crouch_idle"), TEXT("crouch_walk"), TEXT("jump_start"), TEXT("land") };
		for (const TCHAR* Role : Roles)
		{
			TArray<FString> Candidates;
			GaitCollectRolePaths(Role, Candidates);
			for (const FString& Candidate : Candidates)
			{
				AddPath(Candidate);
			}
		}
	}

	// ---------------------------------------------------------------- asset resolution (called from OnAsyncLoadComplete)
	void ResetResolvedPointers()
	{
		AbpClass = nullptr;
		CrouchIdleSeq = nullptr;
		CrouchWalkSeq = nullptr;
		JumpSeq = nullptr;
		LandSeq = nullptr;
		CrouchIdleMontage = nullptr;
		CrouchWalkMontage = nullptr;
		JumpMontage = nullptr;
		LandMontage = nullptr;
		bResolved = false;
	}

	UAnimSequence* PickSequence(const TCHAR* RoleLabel, const USkeleton* SourceSkeleton, TFunctionRef<UObject*(const FString&)> LoadSeq)
	{
		TArray<FString> Candidates;
		GaitCollectRolePaths(RoleLabel, Candidates);
		for (const FString& Path : Candidates)
		{
			if (!GaitPackageExists(Path))
			{
				continue;
			}
			UAnimSequence* Seq = Cast<UAnimSequence>(LoadSeq(Path));
			if (!Seq)
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GAIT_SEQ_SKIP role=%s path=%s reason=load_or_class"), RoleLabel, *Path);
				continue;
			}
			if (SourceSkeleton && Seq->GetSkeleton() != SourceSkeleton)
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GAIT_SEQ_SKIP role=%s path=%s reason=skeleton_mismatch"), RoleLabel, *Path);
				continue;
			}
			if (Seq->GetPlayLength() < 0.05f)
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GAIT_SEQ_SKIP role=%s path=%s reason=length"), RoleLabel, *Path);
				continue;
			}
			if (Seq->HasRootMotion())
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GAIT_SEQ_SKIP role=%s path=%s reason=root_motion_enabled"), RoleLabel, *Path);
				continue;
			}
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_GAIT_SEQ role=%s path=%s len=%.3fs skeleton=%s"), RoleLabel, *Path, Seq->GetPlayLength(),
				Seq->GetSkeleton() ? *Seq->GetSkeleton()->GetName() : TEXT("None"));
			return Seq;
		}
		return nullptr;
	}

	UAnimMontage* MakeMontage(UAnimSequence* Seq, float BlendIn, float BlendOut, TArray<TObjectPtr<UObject>>& GCObjects)
	{
		if (!Seq)
		{
			return nullptr;
		}
		UAnimMontage* Montage = UAnimMontage::CreateSlotAnimationAsDynamicMontage(Seq, FName(TEXT("DefaultSlot")), BlendIn, BlendOut, 1.0f, 1, -1.0f, 0.0f);
		if (Montage)
		{
			GCObjects.AddUnique(static_cast<UObject*>(Montage));
		}
		return Montage;
	}

	void ResolveAssets(USkeletalMesh* SourceMesh, TArray<TObjectPtr<UObject>>& GCObjects, TFunctionRef<UObject*(const FString&, bool)> Loader)
	{
		ResetResolvedPointers();
		if (!Tuning.bEnabled)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_GAIT_LOAD ready=0 reason=disabled_by_tuning"));
			return;
		}
		const USkeleton* SourceSkeleton = SourceMesh ? SourceMesh->GetSkeleton() : nullptr;
		if (GaitPackageExists(GaitAbpClassPath()))
		{
			AbpClass = Cast<UClass>(Loader(GaitAbpClassPath(), true));
			if (AbpClass && !AbpClass->IsChildOf(UAnimInstance::StaticClass()))
			{
				UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GAIT_SKIP abp_class=%s reason=not_anim_instance"), AbpClass ? *AbpClass->GetPathName() : TEXT("None"));
				AbpClass = nullptr;
			}
		}
		auto LoadSeq = [&Loader](const FString& Path) -> UObject* { return Loader(Path, false); };
		CrouchIdleSeq = PickSequence(TEXT("crouch_idle"), SourceSkeleton, LoadSeq);
		CrouchWalkSeq = PickSequence(TEXT("crouch_walk"), SourceSkeleton, LoadSeq);
		JumpSeq = PickSequence(TEXT("jump_start"), SourceSkeleton, LoadSeq);
		LandSeq = PickSequence(TEXT("land"), SourceSkeleton, LoadSeq);
		CrouchIdleMontage = MakeMontage(CrouchIdleSeq, Tuning.CrouchBlendIn, Tuning.CrouchBlendOut, GCObjects);
		CrouchWalkMontage = MakeMontage(CrouchWalkSeq, Tuning.CrouchBlendIn, Tuning.CrouchBlendOut, GCObjects);
		JumpMontage = MakeMontage(JumpSeq, 0.08f, Tuning.JumpOverlayBlendOut, GCObjects);
		LandMontage = MakeMontage(LandSeq, 0.10f, Tuning.LandOverlayBlendOut, GCObjects);
		bResolved = true;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_GAIT_LOAD ready=%d abp=%s crouch_idle=%d crouch_walk=%d jump_seq=%d land_seq=%d montages=%d/%d/%d/%d tuning=%s"),
			AbpClass ? 1 : 0, AbpClass ? *AbpClass->GetPathName() : TEXT("None"),
			CrouchIdleSeq ? 1 : 0, CrouchWalkSeq ? 1 : 0, JumpSeq ? 1 : 0, LandSeq ? 1 : 0,
			CrouchIdleMontage ? 1 : 0, CrouchWalkMontage ? 1 : 0, JumpMontage ? 1 : 0, LandMontage ? 1 : 0, *TuningSource);
	}

	// ---------------------------------------------------------------- activation
	bool TryActivateAbpDriver(USkeletalMeshComponent* Source)
	{
		if (!Tuning.bEnabled)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_GAIT_FALLBACK reason=tuning_disabled path=legacy"));
			return false;
		}
		if (!Source || !AbpClass)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_GAIT_FALLBACK reason=assets_missing abp=%s path=legacy"),
				AbpClass ? *AbpClass->GetPathName() : TEXT("None"));
			return false;
		}
		// SetAnimInstanceClass switches AnimationMode to Blueprint and initializes the anim instance.
		Source->SetAnimInstanceClass(AbpClass);
		UAnimInstance* Inst = Source->GetAnimInstance();
		if (!Inst || !Inst->IsA(AbpClass) || Source->GetAnimationMode() != EAnimationMode::AnimationBlueprint)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GAIT_FALLBACK reason=instance_init_failed abp=%s inst=%s mode=%d path=legacy"),
				*AbpClass->GetPathName(), Inst ? *Inst->GetClass()->GetPathName() : TEXT("None"), static_cast<int32>(Source->GetAnimationMode()));
			Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			return false;
		}
		bActive = true;
		ActiveOverlay = EGaitOverlay::None;
		ActiveMontage = nullptr;
		OverlayTime = 0.0f;
		CrouchPendingTime = 0.0f;
		bPrevAirborne = false;
		LastCrouchWalkRate = -1.0f;
		LastLogSignature.Reset();
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_GAIT_READY driver=abp source_abp=%s crouch_idle_montage=%d crouch_walk_montage=%d jump_overlay=%d land_overlay=%d natural_crouch_speed=%.1f tuning=%s"),
			*AbpClass->GetPathName(), CrouchIdleMontage ? 1 : 0, CrouchWalkMontage ? 1 : 0,
			(Tuning.bJumpOverlayEnabled && JumpMontage) ? 1 : 0, (Tuning.bLandOverlayEnabled && LandMontage) ? 1 : 0,
			Tuning.CrouchWalkNaturalSpeed, *TuningSource);
		// Compatibility log parsed by existing QA scripts (they only require "HERO_ANIM key=idle").
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_ANIM key=idle anim=%s loop=1 rate=1.00 length=0.00"), *GaitAbpAssetPath());
		return true;
	}

	// ---------------------------------------------------------------- montage control
	void ClearOverlayState()
	{
		ActiveOverlay = EGaitOverlay::None;
		ActiveMontage = nullptr;
		OverlayTime = 0.0f;
		CrouchPendingTime = 0.0f;
		LastCrouchWalkRate = -1.0f;
	}

	bool PlayOverlay(UAnimInstance* Inst, EGaitOverlay Kind, UAnimMontage* Montage, float Rate, bool bLoop)
	{
		if (!Inst || !Montage)
		{
			return false;
		}
		// Default bStopAllMontages=true stops any old montage in the same slot group with this blend-in as blend-out.
		const float Played = Inst->Montage_Play(Montage, FMath::Max(0.1f, Rate));
		if (Played <= 0.0f)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyHeroNext: HERO_GAIT_MONTAGE_FAIL kind=%s montage=%s"), GaitOverlayName(Kind), *Montage->GetName());
			return false;
		}
		if (bLoop)
		{
			const FName Section(TEXT("Default"));
			Inst->Montage_SetNextSection(Section, Section, Montage);
		}
		ActiveOverlay = Kind;
		ActiveMontage = Montage;
		OverlayTime = 0.0f;
		CrouchPendingTime = 0.0f;
		if (Kind == EGaitOverlay::CrouchWalk)
		{
			LastCrouchWalkRate = Rate;
		}
		return true;
	}

	void StopOverlay(UAnimInstance* Inst, float BlendOut)
	{
		if (Inst && ActiveMontage && Inst->Montage_IsActive(ActiveMontage))
		{
			Inst->Montage_Stop(FMath::Max(0.0f, BlendOut), ActiveMontage);
		}
		ClearOverlayState();
	}

	// ---------------------------------------------------------------- per-frame runtime (ground/air + crouch/optional overlays)
	// Returns false only when the AnimInstance disappeared; FHeroImpl then falls back to legacy single-node.
	bool UpdateAbp(USkeletalMeshComponent* Source, AActor* Owner, float DeltaSeconds, float Speed, float VerticalVelocity, bool bAirborne, bool bCrouched, float TimeSeconds)
	{
		if (!bActive)
		{
			return false;
		}
		UAnimInstance* Inst = Source ? Source->GetAnimInstance() : nullptr;
		if (!Inst || !Inst->IsA(UAnimInstance::StaticClass()))
		{
			return false;
		}
		const float Dt = FMath::Clamp(DeltaSeconds, 0.0f, 0.05f);
		const bool bJustLanded = !bAirborne && bPrevAirborne;
		const bool bJustJumped = bAirborne && !bPrevAirborne;
		float Direction = 0.0f;
		if (Owner && Speed > 1.0f)
		{
			const FVector Vel = Owner->GetVelocity();
			const FVector Vel2D(Vel.X, Vel.Y, 0.0f);
			if (!Vel2D.IsNearlyZero(0.01f))
			{
				Direction = FMath::Clamp(FRotator::NormalizeAxis(Vel2D.Rotation().Yaw - Owner->GetActorRotation().Yaw), -180.0f, 180.0f);
			}
		}

		bool bStartedOverlayThisFrame = false;
		// 1) Jump/Land optional overlays (only enabled by real motion-report calibration or explicit runtime tuning).
		if (bJustLanded && Tuning.bLandOverlayEnabled && LandMontage && !bCrouched)
		{
			bStartedOverlayThisFrame = PlayOverlay(Inst, EGaitOverlay::Land, LandMontage, 1.0f, false);
		}
		else if (bJustJumped && Tuning.bJumpOverlayEnabled && JumpMontage && !bCrouched && ActiveOverlay != EGaitOverlay::Land)
		{
			bStartedOverlayThisFrame = PlayOverlay(Inst, EGaitOverlay::JumpAir, JumpMontage, 1.0f, false);
		}

		// 2) Advance one-shot overlays and expire them via native blend-out.
		if (!bStartedOverlayThisFrame && ActiveOverlay != EGaitOverlay::None)
		{
			OverlayTime += Dt;
			if (ActiveOverlay == EGaitOverlay::JumpAir)
			{
				if (!bAirborne || OverlayTime >= Tuning.JumpOverlayHold || VerticalVelocity < -95.0f)
				{
					StopOverlay(Inst, Tuning.JumpOverlayBlendOut);
				}
			}
			else if (ActiveOverlay == EGaitOverlay::Land)
			{
				if (bAirborne || OverlayTime >= Tuning.LandOverlayHold)
				{
					StopOverlay(Inst, Tuning.LandOverlayBlendOut);
				}
			}
		}

		// 3) Crouch idle/walk override on the same DefaultSlot, with hysteresis + debounce.
		const bool bJumpOrLandActive = (ActiveOverlay == EGaitOverlay::JumpAir || ActiveOverlay == EGaitOverlay::Land);
		if (!bAirborne && bCrouched && !bJumpOrLandActive)
		{
			EGaitOverlay Desired = EGaitOverlay::CrouchIdle;
			if (CrouchWalkMontage)
			{
				const float EnterSpeed = Tuning.CrouchWalkEnterSpeed;
				const float ExitSpeed = Tuning.CrouchWalkExitSpeed;
				const bool bWantWalk = (ActiveOverlay == EGaitOverlay::CrouchWalk) ? (Speed > ExitSpeed) : (Speed >= EnterSpeed);
				Desired = bWantWalk ? EGaitOverlay::CrouchWalk : EGaitOverlay::CrouchIdle;
			}
			if (ActiveOverlay != EGaitOverlay::CrouchIdle && ActiveOverlay != EGaitOverlay::CrouchWalk)
			{
				// Entering crouch (or landing while still crouched): switch immediately with native blend-in.
				if (Desired == EGaitOverlay::CrouchWalk && CrouchWalkMontage)
				{
					const float Rate = FMath::Clamp(Speed / FMath::Max(40.0f, Tuning.CrouchWalkNaturalSpeed), Tuning.CrouchWalkRateMin, Tuning.CrouchWalkRateMax);
					PlayOverlay(Inst, EGaitOverlay::CrouchWalk, CrouchWalkMontage, Rate, true);
				}
				else if (CrouchIdleMontage)
				{
					PlayOverlay(Inst, EGaitOverlay::CrouchIdle, CrouchIdleMontage, 1.0f, true);
				}
				else if (CrouchWalkMontage)
				{
					const float Rate = FMath::Clamp(Speed / FMath::Max(40.0f, Tuning.CrouchWalkNaturalSpeed), Tuning.CrouchWalkRateMin, Tuning.CrouchWalkRateMax);
					PlayOverlay(Inst, EGaitOverlay::CrouchWalk, CrouchWalkMontage, Rate, true);
				}
				CrouchPendingTime = 0.0f;
			}
			else if (Desired != ActiveOverlay)
			{
				CrouchPendingTime += Dt;
				if (CrouchPendingTime >= Tuning.CrouchSwitchDebounce)
				{
					bool bSwitched = false;
					if (Desired == EGaitOverlay::CrouchWalk && CrouchWalkMontage)
					{
						const float Rate = FMath::Clamp(Speed / FMath::Max(40.0f, Tuning.CrouchWalkNaturalSpeed), Tuning.CrouchWalkRateMin, Tuning.CrouchWalkRateMax);
						bSwitched = PlayOverlay(Inst, EGaitOverlay::CrouchWalk, CrouchWalkMontage, Rate, true);
					}
					else if (CrouchIdleMontage)
					{
						bSwitched = PlayOverlay(Inst, EGaitOverlay::CrouchIdle, CrouchIdleMontage, 1.0f, true);
					}
					if (!bSwitched && CrouchIdleMontage && ActiveOverlay == EGaitOverlay::None)
					{
						PlayOverlay(Inst, EGaitOverlay::CrouchIdle, CrouchIdleMontage, 1.0f, true);
					}
					CrouchPendingTime = 0.0f;
				}
			}
			else
			{
				CrouchPendingTime = 0.0f;
			}
			if (ActiveOverlay == EGaitOverlay::CrouchWalk && ActiveMontage)
			{
				const float Rate = FMath::Clamp(Speed / FMath::Max(40.0f, Tuning.CrouchWalkNaturalSpeed), Tuning.CrouchWalkRateMin, Tuning.CrouchWalkRateMax);
				if (LastCrouchWalkRate < 0.0f || FMath::Abs(Rate - LastCrouchWalkRate) > 0.02f)
				{
					Inst->Montage_SetPlayRate(ActiveMontage, Rate);
					LastCrouchWalkRate = Rate;
				}
			}
		}
		else if (ActiveOverlay == EGaitOverlay::CrouchIdle || ActiveOverlay == EGaitOverlay::CrouchWalk)
		{
			// Uncrouched or airborne: native blend-out back to the ABP base state machine.
			StopOverlay(Inst, Tuning.CrouchBlendOut);
		}

		// 4) Detect auto-ended montages (e.g. one-shot overlays after blend-out) and clear stale state.
		if (ActiveOverlay != EGaitOverlay::None && ActiveMontage && !Inst->Montage_IsActive(ActiveMontage))
		{
			ClearOverlayState();
		}

		bPrevAirborne = bAirborne;
		// Recompute overlay-dependent role string and log only on discrete state/band change.
		const TCHAR* Role = TEXT("idle");
		if (ActiveOverlay == EGaitOverlay::Land) Role = TEXT("land_overlay");
		else if (ActiveOverlay == EGaitOverlay::JumpAir) Role = TEXT("jump_overlay");
		else if (ActiveOverlay == EGaitOverlay::CrouchIdle) Role = TEXT("crouch_idle");
		else if (ActiveOverlay == EGaitOverlay::CrouchWalk) Role = TEXT("crouch_walk");
		else if (bAirborne) Role = (VerticalVelocity > 0.0f) ? TEXT("air_jump") : TEXT("air_fall");
		else if (Speed < 25.0f) Role = TEXT("idle");
		else if (Speed < 300.0f) Role = TEXT("walk");
		else if (Speed < 600.0f) Role = TEXT("run");
		else Role = TEXT("sprint");
		const int32 DirBucket = (Speed > 15.0f) ? FMath::RoundToInt(Direction / 45.0f) : 0;
		const int32 SpeedBucket = (Speed < 25.0f) ? 0 : FMath::Clamp(FMath::RoundToInt(Speed / 100.0f), 1, 10);
		const FString Signature = FString::Printf(TEXT("%s|%d|%d|%s|%d|%d"), Role, bAirborne ? 1 : 0, bCrouched ? 1 : 0, GaitOverlayName(ActiveOverlay), DirBucket, SpeedBucket);
		if (Signature != LastLogSignature)
		{
			LastLogSignature = Signature;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyHeroNext: HERO_GAIT driver=abp role=%s overlay=%s air=%d crouch=%d speed=%.1f dir=%.1f rate=%.2f time=%.2f"),
				Role, GaitOverlayName(ActiveOverlay), bAirborne ? 1 : 0, bCrouched ? 1 : 0, Speed, Direction,
				(ActiveOverlay == EGaitOverlay::CrouchWalk) ? FMath::Max(0.0f, LastCrouchWalkRate) : 1.0f, TimeSeconds);
		}
		return true;
	}

	// ---------------------------------------------------------------- reset / deactivate / shutdown
	void ResetStateFieldsOnly()
	{
		ClearOverlayState();
		bPrevAirborne = false;
		LastLogSignature.Reset();
	}

	void ResetRuntime(USkeletalMeshComponent* Source)
	{
		ResetStateFieldsOnly();
		if (bActive && Source && IsValid(Source))
		{
			if (UAnimInstance* Inst = Source->GetAnimInstance())
			{
				Inst->StopAllMontages(0.0f);
			}
		}
	}

	void Deactivate(USkeletalMeshComponent* Source)
	{
		if (bActive && Source && IsValid(Source))
		{
			if (UAnimInstance* Inst = Source->GetAnimInstance())
			{
				Inst->StopAllMontages(0.0f);
			}
			Source->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		}
		bActive = false;
		ResetStateFieldsOnly();
	}

	// No engine calls here: safe during BeginDestroy / PIE teardown. Objects are released by GCObjects.
	void Shutdown()
	{
		bActive = false;
		bResolved = false;
		AbpClass = nullptr;
		CrouchIdleSeq = nullptr;
		CrouchWalkSeq = nullptr;
		JumpSeq = nullptr;
		LandSeq = nullptr;
		CrouchIdleMontage = nullptr;
		CrouchWalkMontage = nullptr;
		JumpMontage = nullptr;
		LandMontage = nullptr;
		ResetStateFieldsOnly();
	}
};
