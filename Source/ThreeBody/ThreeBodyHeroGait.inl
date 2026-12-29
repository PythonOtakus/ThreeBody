#pragma once

// 行旅者 GaitStudio 原生运动驱动（非反射、仅由 ThreeBodyHeroGuardPass.inl 在同一编译单元内包含）。
// 架构（不写姿态、不做手工姿态采样/混合，不新增 UCLASS/USTRUCT/UPROPERTY/UFUNCTION）：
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
	bool bEnabled{};
	float CrouchWalkEnterSpeed{};
	float CrouchWalkExitSpeed{};
	float CrouchSwitchDebounce{};
	float CrouchWalkNaturalSpeed{};
	float CrouchWalkRateMin{};
	float CrouchWalkRateMax{};
	float CrouchBlendIn{};
	float CrouchBlendOut{};
	bool bJumpOverlayEnabled{};
	float JumpOverlayHold{};
	float JumpOverlayBlendOut{};
	bool bLandOverlayEnabled{};
	float LandOverlayHold{};
	float LandOverlayBlendOut{};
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

inline void GaitCollectRolePaths(const TCHAR* Role, TArray<FString>& Out)
{
	Out.Reset();
	auto Input=MakeShared<FJsonObject>();
	Input->SetStringField(TEXT("mode"),TEXT("assets"));
	Input->SetStringField(TEXT("role"),Role);
	FString Reply;
	if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gait"),Input,Reply))
		Reply.ParseIntoArray(Out,TEXT("|"),true);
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
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("mode"),TEXT("tune"));
		if (FFileHelper::LoadFileToString(Text,*Path))
		{
			Input->SetStringField(TEXT("source"),Text);
			TuningSource=Path;
		}
		float Options[15];
		if (!ThreeBodyRuleQuery::Read(TEXT("gait"),Input,Options)) return;
		Tuning.bEnabled=Options[0]!=0.f;
		Tuning.CrouchWalkEnterSpeed=Options[1];
		Tuning.CrouchWalkExitSpeed=Options[2];
		Tuning.CrouchSwitchDebounce=Options[3];
		Tuning.CrouchWalkNaturalSpeed=Options[4];
		Tuning.CrouchWalkRateMin=Options[5];
		Tuning.CrouchWalkRateMax=Options[6];
		Tuning.CrouchBlendIn=Options[7];
		Tuning.CrouchBlendOut=Options[8];
		Tuning.bJumpOverlayEnabled=Options[9]!=0.f;
		Tuning.JumpOverlayHold=Options[10];
		Tuning.JumpOverlayBlendOut=Options[11];
		Tuning.bLandOverlayEnabled=Options[12]!=0.f;
		Tuning.LandOverlayHold=Options[13];
		Tuning.LandOverlayBlendOut=Options[14];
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
		const TCHAR* Roles[] = { TEXT("crouch_idle"), TEXT("crouch_walk"), TEXT("jump_start"), TEXT("land"), TEXT("turn"), TEXT("performance") };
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
	bool UpdateAbp(USkeletalMeshComponent* Source, AActor* Owner, float DeltaSeconds, float Speed, float VerticalVelocity, bool bAirborne, bool bCrouched, float TimeSeconds, const FString& PerformanceEvent)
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
		const float Dt = DeltaSeconds;
		auto GaitInput = MakeShared<FJsonObject>();
		GaitInput->SetBoolField(TEXT("air"), bAirborne);
		GaitInput->SetBoolField(TEXT("previous"), bPrevAirborne);
		GaitInput->SetBoolField(TEXT("crouch"), bCrouched);
		GaitInput->SetBoolField(TEXT("landEnabled"), Tuning.bLandOverlayEnabled);
		GaitInput->SetBoolField(TEXT("jumpEnabled"), Tuning.bJumpOverlayEnabled);
		GaitInput->SetBoolField(TEXT("landing"), ActiveOverlay == EGaitOverlay::Land);
		GaitInput->SetBoolField(TEXT("walking"), ActiveOverlay == EGaitOverlay::CrouchWalk);
		GaitInput->SetBoolField(TEXT("canWalk"), CrouchWalkMontage != nullptr);
		GaitInput->SetNumberField(TEXT("speed"), Speed);
		GaitInput->SetNumberField(TEXT("enter"), Tuning.CrouchWalkEnterSpeed);
		GaitInput->SetNumberField(TEXT("exit"), Tuning.CrouchWalkExitSpeed);
		GaitInput->SetNumberField(TEXT("natural"), Tuning.CrouchWalkNaturalSpeed);
		GaitInput->SetNumberField(TEXT("minRate"), Tuning.CrouchWalkRateMin);
		GaitInput->SetNumberField(TEXT("maxRate"), Tuning.CrouchWalkRateMax);
		GaitInput->SetNumberField(TEXT("time"), OverlayTime);
		GaitInput->SetNumberField(TEXT("dt"), Dt);
		GaitInput->SetNumberField(TEXT("jumpHold"), Tuning.JumpOverlayHold);
		GaitInput->SetNumberField(TEXT("landHold"), Tuning.LandOverlayHold);
		GaitInput->SetNumberField(TEXT("vz"), VerticalVelocity);
		GaitInput->SetNumberField(TEXT("pending"), CrouchPendingTime);
		GaitInput->SetNumberField(TEXT("debounce"), Tuning.CrouchSwitchDebounce);
		GaitInput->SetNumberField(TEXT("active"),static_cast<int32>(ActiveOverlay));
		GaitInput->SetNumberField(TEXT("lastRate"),LastCrouchWalkRate);
		GaitInput->SetNumberField(TEXT("crouchOut"),Tuning.CrouchBlendOut);
		GaitInput->SetNumberField(TEXT("landOut"),Tuning.LandOverlayBlendOut);
		GaitInput->SetNumberField(TEXT("jumpOut"),Tuning.JumpOverlayBlendOut);
		GaitInput->SetBoolField(TEXT("canLand"),LandMontage!=nullptr);
		GaitInput->SetBoolField(TEXT("canJump"),JumpMontage!=nullptr);
		GaitInput->SetBoolField(TEXT("canIdle"),CrouchIdleMontage!=nullptr);
		const ACharacter* Character=Cast<ACharacter>(Owner);
		const UCharacterMovementComponent* Move=Character ? Character->GetCharacterMovement() : nullptr;
		const FVector Input=Move ? Move->GetCurrentAcceleration().GetSafeNormal2D() : FVector::ZeroVector;
		UAnimMontage* Playing=Inst->GetCurrentActiveMontage();
		TArray<FString> Turns;
		int32 Clip=Playing ? -2 : -1;
		if (Playing && Playing!=ActiveMontage && Playing->IsDynamicMontage())
		{
			if (const UAnimSequenceBase* Asset=Playing->GetFirstAnimReference())
			{
				GaitCollectRolePaths(TEXT("turn"),Turns);
				const int32 Index=Turns.IndexOfByKey(Asset->GetPathName());
				if (Index!=INDEX_NONE) Clip=Index;
			}
		}
		GaitInput->SetBoolField(TEXT("onFloor"),Move && Move->IsMovingOnGround());
		GaitInput->SetBoolField(TEXT("movingInput"),!Input.IsNearlyZero());
		GaitInput->SetNumberField(TEXT("turnYaw"),Owner ? FRotator::NormalizeAxis(Input.Rotation().Yaw-Owner->GetActorRotation().Yaw) : 0.);
		GaitInput->SetNumberField(TEXT("turnClip"),Clip);
		GaitInput->SetNumberField(TEXT("turnTime"),Clip>=0 ? Inst->Montage_GetPosition(Playing) : 0.);
		GaitInput->SetBoolField(TEXT("leftDown"),Source->GetSocketLocation(TEXT("ball_l")).Z<=Source->GetSocketLocation(TEXT("ball_r")).Z);
		float Plan[10]={};
		if (!ThreeBodyRuleQuery::Read(TEXT("gait"),GaitInput,Plan))
		{
			// Keep existing overlays available during a managed assembly rollback.
			GaitInput->RemoveField(TEXT("turnYaw"));
			float Legacy[7];
			if (!ThreeBodyRuleQuery::Read(TEXT("gait"),GaitInput,Legacy)) return true;
			FMemory::Memcpy(Plan,Legacy,sizeof(Legacy));
		}
		if (Plan[7]<0 && Clip>=0) Inst->Montage_Stop(.18f,Playing);
		if (Plan[7]>0 && !Playing)
		{
			GaitCollectRolePaths(TEXT("turn"),Turns);
			const int32 Index=static_cast<int32>(Plan[7])-1;
			if (Turns.IsValidIndex(Index))
			{
				UAnimSequence* Seq=Cast<UAnimSequence>(FSoftObjectPath(Turns[Index]).ResolveObject());
				if (Seq && Inst->PlaySlotAnimationAsDynamicMontage(Seq,TEXT("DefaultSlot"),.18f,.18f,Plan[9],1,-1.f,Plan[8]))
					UE_LOG(LogThreeBody,Log,TEXT("HERO_TURN %s start=%.3f rate=%.2f"),*Seq->GetName(),Plan[8],Plan[9]);
			}
		}
		// Only the retargeted interaction clips own this branch. Never stop
		// a jump, turn or crouch montage in response to a new dialogue line.
		if((Clip==-2 && Playing!=ActiveMontage) || PerformanceEvent!=TEXT("none"))
		{
			TArray<FString> Gestures;
			GaitCollectRolePaths(TEXT("performance"),Gestures);
			const UAnimSequenceBase* CurrentAsset=Playing && Playing->IsDynamicMontage()?Playing->GetFirstAnimReference():nullptr;
			const int32 ActiveIndex=CurrentAsset?Gestures.IndexOfByKey(CurrentAsset->GetPathName()):INDEX_NONE;
			auto Request=MakeShared<FJsonObject>();
			Request->SetStringField(TEXT("mode"),TEXT("performance"));
			Request->SetStringField(TEXT("event"),PerformanceEvent);
			Request->SetNumberField(TEXT("playing"),Playing && ActiveIndex<0?-2:ActiveIndex);
			Request->SetNumberField(TEXT("position"),Playing?Inst->Montage_GetPosition(Playing):0.f);
			Request->SetNumberField(TEXT("pace"),Speed);
			Request->SetBoolField(TEXT("low"),bCrouched);
			Request->SetBoolField(TEXT("ground"),Move && Move->IsMovingOnGround() && !bAirborne);
			float Cue[4];
			if(ThreeBodyRuleQuery::Read(TEXT("gait"),Request,Cue))
			{
				if(Cue[0]<0 && ActiveIndex>=0) Inst->Montage_Stop(Cue[2],Playing);
				const int32 Idx=int32(Cue[0])-1;
				if(!Playing && Gestures.IsValidIndex(Idx) && Plan[0]==0 && Plan[7]<=0)
				{
					auto* Seq=Cast<UAnimSequence>(FSoftObjectPath(Gestures[Idx]).ResolveObject());
					if(Seq && Source->GetSkeletalMeshAsset() && Seq->GetSkeleton()==Source->GetSkeletalMeshAsset()->GetSkeleton()
						&& Inst->PlaySlotAnimationAsDynamicMontage(Seq,TEXT("DefaultSlot"),Cue[2],.28f,Cue[3],1,-1.f,Cue[1]))
						UE_LOG(LogThreeBody,Log,TEXT("P2_PERFORMANCE %s event=%s"),*Seq->GetName(),*PerformanceEvent);
				}
			}
		}
		UAnimMontage* const Slots[]={nullptr,CrouchIdleMontage,CrouchWalkMontage,JumpMontage,LandMontage};
		const int32 Target=static_cast<int32>(Plan[0]);
		if (Target<0 || Target>=static_cast<int32>(UE_ARRAY_COUNT(Slots)) || Plan[1]<=0.f) return true;
		if (Plan[3]>=0.f) StopOverlay(Inst,Plan[3]);
		OverlayTime=Plan[4];
		CrouchPendingTime=Plan[5];
		if (Slots[Target]) PlayOverlay(Inst,static_cast<EGaitOverlay>(Target),Slots[Target],Plan[1],Plan[2]!=0.f);
		if (Plan[6]>0.f && ActiveMontage)
		{
			Inst->Montage_SetPlayRate(ActiveMontage,Plan[6]);
			LastCrouchWalkRate=Plan[6];
		}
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

		// Detect auto-ended montages (e.g. one-shot overlays after blend-out) and clear stale state.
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
