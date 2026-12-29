#pragma once

// 朝歌外景私有实现：周文王真实 MetaHuman 接入（失败时由 ThreeBodyWorldDirector.cpp 原子回退旧几何）。
// 仅由 ThreeBodyWorldDirector.cpp 包含，位于 ThreeBodyWorldDirectorFollower.inl 之后；不参与 UHT。
// 约束：
//  * 不修改 UCLASS / 头文件 / 持久结构体布局；状态全部为普通结构 + 弱引用，按 World 清理。
//  * 只加载独立装配的 /Game/Chaoge/Cast/MH_Wenwang_Optimized（绝不复用 Bo / 主角脸或网格）。
//  * 保留原 FigureRoots[Wenwang] 根、位置、朝向、碰撞、跟随/交互；真实角色仅作为其子 Actor。
//  * 衣装：独立 ThreeBodyWenwangWardrobe 运行时 + /Game/Chaoge/WenwangCast/Wardrobe/M_WenwangWardrobe。
//  * 箱体：仅取 ThreeBodyDirectorPrivate::BuildWenwang 的 Box 构建结果（不提交旧人物几何）。
//  * 任何关键步骤（蓝图/骨架/专用衣装材质/衣装挂载/箱体）失败：销毁已建部分并返回 false，旧几何回退。

#include "HAL/IConsoleManager.h"
#include "ThreeBodyWenwangWardrobe.inl"
#include "ThreeBodyWenwangElderGarments.inl"

namespace ThreeBodyWenwang
{
	// ---- 产出资产路径（由 Stage/WenwangCast/Tools/ue/build_optimized_low.py 生成，名称固定）----
	inline const TCHAR* const BlueprintClassPath =
		TEXT("/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/BP_Wenwang_UE_Optimized_Low.BP_Wenwang_UE_Optimized_Low_C");
	inline const TCHAR* const BodyMeshToken = TEXT("SKM_MHC_Wenwang_Candidate_BodyMesh");
	inline const TCHAR* const FaceMeshToken = TEXT("SKM_MHC_Wenwang_Candidate_FaceMesh");
	inline const TCHAR* const OutfitsToken = TEXT("MHC_Wenwang_Candidate_Outfits");
	inline const TCHAR* const WardrobeMaterialPath = TEXT("/Game/Chaoge/WenwangCast/Wardrobe/M_WenwangWardrobe.M_WenwangWardrobe");
	inline const TCHAR* const BasicShapeMaterialPath = TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial");

	// ---- 本地官方模板动作（只读加载；与身体骨架同名骨由 UE SkeletonRemapping 处理）----
	inline const TCHAR* const IdleAnimPath =
		TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Stand_Idle_Loop.AS_MH_Neutral_Stand_Idle_Loop");
	inline const TCHAR* const MoveAnimPath =
		TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Run_Loop_F.AS_MH_Neutral_Run_Loop_F");
	inline const TCHAR* const WalkFallbackAnimPath =
		TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Walk_Loop_F.AS_MH_Neutral_Walk_Loop_F");
	inline const TCHAR* const IdleFallbackAnimPath =
		TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Technical_Loops/Idle/mhc_mh001_fmn_b_idle.mhc_mh001_fmn_b_idle");

	// ---- 原生面部表情循环（十秒级、Face_Archetype_Skeleton、根运动关闭；默认不加载不播放）----
	// 通过控制台变量 tv.wenwang.expr 按需启用：0=中性（默认），1=愤怒，2=恐惧，3=喜悦，4=悲伤，5=惊讶。
	// 常驻 UE 验证时先单独核对 Face 在 leader pose 切换下与 Body 颈/头接缝，再决定是否接剧情节拍。
	struct FExprSpec
	{
		int32 Code = 0;
		const TCHAR* Label = TEXT("");
		const TCHAR* Path = nullptr;
	};

	inline const FExprSpec* FindExprSpec(int32 Code)
	{
		static const FExprSpec Specs[] = {
			{ 1, TEXT("anger"), TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Expression_Loops/AngerB/mhc_mh002_fmn_f_facialloop_angry_m_s001.mhc_mh002_fmn_f_facialloop_angry_m_s001") },
			{ 2, TEXT("fear"), TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Expression_Loops/FearB/mhc_mh002_fmn_f_facialloop_fear_m_s001.mhc_mh002_fmn_f_facialloop_fear_m_s001") },
			{ 3, TEXT("happy"), TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Expression_Loops/HappyB/ue_mh002_fmn_f_facialloop_happy_m_s001.ue_mh002_fmn_f_facialloop_happy_m_s001") },
			{ 4, TEXT("sad"), TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Expression_Loops/SadB/mhc_mh002_fmn_f_facialloop_sad_m_s001.mhc_mh002_fmn_f_facialloop_sad_m_s001") },
			{ 5, TEXT("surprise"), TEXT("/MetaHumanCharacter/Optional/Animation/TemplateAnimations/Expression_Loops/SurpriseB/mhc_mh002_fmn_f_facialloop_surprise_m_s001.mhc_mh002_fmn_f_facialloop_surprise_m_s001") },
		};
		for (const FExprSpec& Spec : Specs)
		{
			if (Spec.Code == Code) return &Spec;
		}
		return nullptr;
	}

	inline const TCHAR* ExprCVarName() { return TEXT("tv.wenwang.expr"); }

	// ---- 参数（常驻 UE 可按实机目检微调；无需重启编辑器）----
	inline const float ActorRelativeYawDeg = -90.0f; // MetaHuman 网格正面 +Y → FigureRoot 正面 +X
	inline const float ActorUniformScale = 1.0f;     // 默认自然尺度；如成片偏高/偏矮，优先在装配预设校准而非拉伸
	inline const float WardrobeShellOffsetCm = 1.0f; // 衣装最大外扩（cm），按图集分区缩放
	inline const float WardrobeUpdateRateHz = 30.0f;
	inline const float IdlePlayRate = 1.0f;
	inline const float MoveSpeedForRateCms = 420.0f;
	inline const float MoveRateMin = 0.82f;
	inline const float MoveRateMax = 1.12f;
	inline const float MoveHoldOn = 0.12f;

	// ---- 弱引用状态（不持有强 UObject 指针；不参与反射/序列化）----
	struct FState
	{
		TWeakObjectPtr<UWorld> World;
		TWeakObjectPtr<AActor> Actor;
		TWeakObjectPtr<USceneComponent> Root;
		TWeakObjectPtr<USkeletalMeshComponent> Body;
		TWeakObjectPtr<USkeletalMeshComponent> Face;
		TWeakObjectPtr<USkeletalMeshComponent> Outfits;
		TWeakObjectPtr<USceneComponent> BoxPivot;
		TWeakObjectPtr<UProceduralMeshComponent> BoxMesh;
		FVector BoxPivotM = FVector::ZeroVector;
		TWeakObjectPtr<UAnimSequence> IdleAnim;
		TWeakObjectPtr<UAnimSequence> MoveAnim;
		FVector LastRootLoc = FVector::ZeroVector;
		float MovingHold = 0.0f;
		float MoveRate = 1.0f;
		float ActTime = 0.0f;
		bool bHasLastRootLoc = false;
		bool bMoving = false;
		int32 ActiveExprCode = 0;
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

	inline void EnsureExprCVar()
	{
		if (!IConsoleManager::Get().FindConsoleVariable(ExprCVarName()))
		{
			IConsoleManager::Get().RegisterConsoleVariable(ExprCVarName(), 0,
				TEXT("Wenwang native face loop: 0=off/neutral, 1=anger, 2=fear, 3=happy, 4=sad, 5=surprise (verification opt-in)."),
				ECVF_Default);
		}
	}

	inline int32 ReadExprCVar()
	{
		if (const IConsoleVariable* CV = IConsoleManager::Get().FindConsoleVariable(ExprCVarName()))
		{
			return FMath::Clamp(CV->GetInt(), 0, 5);
		}
		return 0;
	}

	inline void DestroyBoxVisuals(FState& S)
	{
		if (UProceduralMeshComponent* Mesh = S.BoxMesh.Get())
		{
			if (IsValid(Mesh)) Mesh->DestroyComponent();
		}
		if (USceneComponent* Pivot = S.BoxPivot.Get())
		{
			if (IsValid(Pivot)) Pivot->DestroyComponent();
		}
		S.BoxMesh.Reset();
		S.BoxPivot.Reset();
	}

	/** BuildWorld 重建前清理旧真实角色、衣装运行时与箱体枢轴（可重复调用）。 */
	inline void ResetWenwang(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return;
		const TWeakObjectPtr<AThreeBodyWorldDirector> Key(Director);
		if (FState* S = StateMap().Find(Key))
		{
			if (UWorld* World = S->World.Get())
			{
				ThreeBodyWenwangElderGarments::Detach(World);
				ThreeBodyWenwangWardrobe::Detach(World);
			}
			DestroyBoxVisuals(*S);
			if (AActor* Actor = S->Actor.Get())
			{
				if (IsValid(Actor)) Actor->Destroy();
			}
			StateMap().Remove(Key);
		}
	}

	inline void EnsureWorldCleanupDelegate()
	{
		static FDelegateHandle Handle;
		if (Handle.IsValid()) return;
		Handle = FWorldDelegates::OnWorldCleanup.AddLambda([](UWorld* CleanedWorld, bool, bool)
		{
			if (!CleanedWorld) return;
			bool bHadWenwangWorld = false;
			for (auto It = StateMap().CreateIterator(); It; ++It)
			{
				UWorld* W = It.Value().World.Get();
				if (!It.Key().IsValid() || !W || W == CleanedWorld)
				{
					if (W == CleanedWorld) bHadWenwangWorld = true;
					It.RemoveCurrent();
				}
			}
			if (bHadWenwangWorld)
			{
				ThreeBodyWenwangElderGarments::Detach(CleanedWorld);
				ThreeBodyWenwangWardrobe::Detach(CleanedWorld);
			}
		});
	}

	/** 反射调用现有 GroomComponent 的 UFunction：关闭模拟、锁 LOD1、不投影（不改模块依赖/Build.cs）。 */
	inline void ConfigureGrooms(AActor* Actor, int32& OutGroomCount, int32& OutSimDisabled)
	{
		OutGroomCount = 0;
		OutSimDisabled = 0;
		if (!Actor) return;
		TArray<UActorComponent*> Comps;
		Actor->GetComponents(Comps);
		for (UActorComponent* AC : Comps)
		{
			if (!AC || !AC->GetClass()->GetName().Contains(TEXT("Groom"))) continue;
			++OutGroomCount;
			if (UPrimitiveComponent* Prim = Cast<UPrimitiveComponent>(AC))
			{
				Prim->SetCastShadow(false);
			}
			if (UFunction* FnSim = AC->FindFunction(FName(TEXT("SetEnableSimulation"))))
			{
				uint8 Params[32];
				FMemory::Memzero(Params, sizeof(Params));
				Params[0] = 0;
				AC->ProcessEvent(FnSim, Params);
				++OutSimDisabled;
			}
			if (UFunction* FnLod = AC->FindFunction(FName(TEXT("SetForcedLOD"))))
			{
				uint8 Params[32];
				FMemory::Memzero(Params, sizeof(Params));
				*reinterpret_cast<int32*>(Params) = 1;
				AC->ProcessEvent(FnLod, Params);
			}
		}
	}

	inline UMaterialInstanceDynamic* MakeBoxMaterial(AThreeBodyWorldDirector* Director, uint32 Hex)
	{
		UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, BasicShapeMaterialPath);
		if (!Base) return nullptr;
		UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(Base, Director);
		if (Mid)
		{
			Mid->SetVectorParameterValue(FName(TEXT("Color")), ThreeBody::FromHex(Hex));
		}
		return Mid;
	}

	/** 仅提交旧 BuildWenwang 的 Box 构建结果（五层流沙木箱），不提交旧人物的任何 Section。 */
	inline bool BuildWenwangBox(AThreeBodyWorldDirector* Director, USceneComponent* Root, FState& OutState, int32& OutSections)
	{
		OutSections = 0;
		if (!Director || !Root) return false;
		using namespace ThreeBodyDirectorPrivate;

		// 复用旧构建器的尺寸/配色/铜角/格窗，只取 Out.Box。
		FCompanionBuild Build;
		BuildWenwang(Build);
		if (Build.Box.Secs.Num() == 0) return false;

		USceneComponent* Pivot = NewObject<USceneComponent>(Director);
		if (!Pivot) return false;
		Pivot->SetMobility(EComponentMobility::Movable);
		Pivot->SetupAttachment(Root);
		Pivot->RegisterComponent();
		// 旧链路：ChestPivotM + (BoxPivotM - ChestPivotM) = BoxPivotM（相对 FigureRoot）。
		Pivot->SetRelativeLocation(Build.BoxPivotM * ThreeBody::M2U);
		Pivot->SetRelativeRotation(Build.BoxBaseRot);

		UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(Director);
		if (!PMC)
		{
			Pivot->DestroyComponent();
			return false;
		}
		PMC->SetMobility(EComponentMobility::Movable);
		PMC->SetupAttachment(Pivot);
		PMC->RegisterComponent();
		PMC->bUseAsyncCooking = false;
		PMC->bUseComplexAsSimpleCollision = false;
		PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PMC->SetGenerateOverlapEvents(false);
		PMC->SetCastShadow(true);
		PMC->SetReceivesDecals(false);

		int32 SectionIndex = 0;
		for (const FSection& Sec : Build.Box.Secs)
		{
			if (Sec.Verts.Num() == 0 || Sec.Tris.Num() == 0) continue;
			const int32 VCount = Sec.Verts.Num();
			TArray<FVector> Verts;
			TArray<FVector> Normals;
			TArray<FVector2D> UVs;
			Verts.SetNum(VCount);
			Normals.SetNum(VCount);
			UVs.SetNum(VCount);
			TArray<FLinearColor> Colors;
			Colors.Init(FLinearColor::White, VCount);
			TArray<FProcMeshTangent> Tangents;
			Tangents.Init(FProcMeshTangent(1.0f, 0.0f, 0.0f), VCount);
			for (int32 I = 0; I < VCount; ++I)
			{
				const FVector LocalM = Sec.Verts[I] - Build.BoxPivotM;
				Verts[I] = LocalM * ThreeBody::M2U;
				FVector N = Sec.Normals[I].GetSafeNormal();
				if (N.IsNearlyZero()) N = FVector::UpVector;
				Normals[I] = N;
				UVs[I] = FVector2D(Sec.Verts[I].X * 0.01f, Sec.Verts[I].Y * 0.01f);
			}
			PMC->CreateMeshSection_LinearColor(SectionIndex, Verts, Sec.Tris, Normals, UVs, Colors, Tangents, false, false);
			if (UMaterialInstanceDynamic* Mid = MakeBoxMaterial(Director, Sec.Hex))
			{
				PMC->SetMaterial(SectionIndex, Mid);
			}
			++SectionIndex;
		}
		if (SectionIndex == 0)
		{
			PMC->DestroyComponent();
			Pivot->DestroyComponent();
			return false;
		}

		OutState.BoxPivot = Pivot;
		OutState.BoxMesh = PMC;
		OutState.BoxPivotM = Build.BoxPivotM;
		OutSections = SectionIndex;

		// 复用现有 FFigureRig 的 Box 轻微随动（只设 BoxPivot；其他枢轴为空即跳过）。
		FDirectorExtras& Ex = GetExtras(Director);
		FFigureRig Rig;
		Rig.Style = 1;
		Rig.BoxPivot = Pivot;
		Rig.BoxBaseRot = Build.BoxBaseRot;
		Rig.Phase = Build.Phase;
		Rig.BreathRate = Build.BreathRate;
		Rig.BreathAmp = Build.BreathAmp;
		Rig.HeadScanAmp = 0.0f;
		Ex.Figures.Add(Rig);
		return true;
	}

	/** 原生面部表情循环：默认关闭；显式启用时临时解除 Face 的 leader pose 播完整面部循环，关闭时恢复跟随 Body。 */
	inline void ApplyFaceExpression(FState& S, int32 Code)
	{
		if (S.ActiveExprCode == Code) return;
		USkeletalMeshComponent* Face = S.Face.Get();
		USkeletalMeshComponent* Body = S.Body.Get();
		if (!Face)
		{
			S.ActiveExprCode = Code;
			return;
		}
		if (Code <= 0)
		{
			Face->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Face->SetAnimation(nullptr);
			if (Body) Face->SetLeaderPoseComponent(Body, false, false);
			S.ActiveExprCode = 0;
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwang: FACE_EXPR off code=0 leader_pose_restored=1"));
			return;
		}
		const FExprSpec* Spec = FindExprSpec(Code);
		UAnimSequence* Seq = Spec ? ThreeBodyFollower::LoadUsableAnim(Spec->Path) : nullptr;
		if (!Seq)
		{
			Face->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Face->SetAnimation(nullptr);
			if (Body) Face->SetLeaderPoseComponent(Body, false, false);
			S.ActiveExprCode = 0;
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWenwang: FACE_EXPR_LOAD_FAILED code=%d fallback=neutral"), Code);
			return;
		}
		Face->SetLeaderPoseComponent(nullptr, false, false);
		Face->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Face->PlayAnimation(Seq, true);
		Face->SetPlayRate(1.0f);
		S.ActiveExprCode = Code;
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwang: FACE_EXPR code=%d label=%s clip=%s skel=%s leader_pose=off_for_face_loop verify_head_neck_in_PIE=1"),
			Code, Spec->Label, *Seq->GetName(), Seq->GetSkeleton() ? *Seq->GetSkeleton()->GetPathName() : TEXT("None"));
	}

	/** 逐帧更新：按根位移切换 idle / 移动（沿用 Bo 的模板动作链与重传保护），处理可选原生表情。 */
	inline void UpdateWenwang(AThreeBodyWorldDirector* Director, float Time, float DeltaTime)
	{
		FState* S = FindState(Director);
		if (!S) return;
		USkeletalMeshComponent* Body = S->Body.Get();
		USceneComponent* Root = S->Root.Get();
		if (!Body || !Root) return;

		const float Dt = FMath::Clamp(DeltaTime, 0.0f, 0.1f);
		S->ActTime += Dt;
		const FVector Loc = Root->GetComponentLocation();
		if (!S->bHasLastRootLoc)
		{
			S->LastRootLoc = Loc;
			S->bHasLastRootLoc = true;
		}
		else
		{
			const float Dist = FVector::Dist2D(Loc, S->LastRootLoc);
			S->LastRootLoc = Loc;
			if (Dist > 300.0f)
			{
				// 远距传送/场景重置不触发奔跑；恢复 idle。
				S->MovingHold = 0.0f;
				if (S->bMoving)
				{
					S->bMoving = false;
					S->MoveRate = 1.0f;
					if (UAnimSequence* Idle = S->IdleAnim.Get())
					{
						ThreeBodyFollower::ApplySingleNodePose(Body, Idle, true, IdlePlayRate, 0.0f);
					}
				}
			}
			else if (Dt > 0.0f)
			{
				const float Speed = Dist / FMath::Max(Dt, 0.0001f);
				if (Speed > 120.0f) S->MovingHold = FMath::Min(S->MovingHold + Dt, 0.5f);
				else S->MovingHold = FMath::Max(S->MovingHold - Dt * 2.0f, 0.0f);
				const bool bWantMove = S->MovingHold > MoveHoldOn;
				if (bWantMove && !S->bMoving)
				{
					if (UAnimSequence* Move = S->MoveAnim.Get())
					{
						const float Rate = FMath::Clamp(Speed / MoveSpeedForRateCms, MoveRateMin, MoveRateMax);
						S->bMoving = true;
						S->MoveRate = Rate;
						ThreeBodyFollower::ApplySingleNodePose(Body, Move, true, Rate, 0.0f);
						UE_LOG(LogThreeBody, Verbose, TEXT("ThreeBodyWenwang: ANIM_SWITCH idle->move speed=%.0fcm/s rate=%.2f"), Speed, Rate);
					}
				}
				else if (!bWantMove && S->bMoving)
				{
					if (UAnimSequence* Idle = S->IdleAnim.Get())
					{
						S->bMoving = false;
						S->MoveRate = 1.0f;
						ThreeBodyFollower::ApplySingleNodePose(Body, Idle, true, IdlePlayRate, 0.0f);
						UE_LOG(LogThreeBody, Verbose, TEXT("ThreeBodyWenwang: ANIM_SWITCH move->idle"));
					}
				}
				else if (S->bMoving)
				{
					const float Rate = FMath::Clamp(Speed / MoveSpeedForRateCms, MoveRateMin, MoveRateMax);
					if (FMath::Abs(Rate - S->MoveRate) > 0.08f)
					{
						S->MoveRate = Rate;
						Body->SetPlayRate(Rate);
					}
				}
			}
		}

		const int32 ExprCode = ReadExprCVar();
		if (ExprCode != S->ActiveExprCode)
		{
			ApplyFaceExpression(*S, ExprCode);
		}
	}

	/** 生成并配置真实周文王；任一关键步骤失败则完整清理并返回 false，由调用方保留旧几何防软锁。 */
	inline bool BuildRealWenwang(AThreeBodyWorldDirector* Director, USceneComponent* Root, FString& OutFailureReason)
	{
		OutFailureReason.Reset();
		UWorld* World = Director ? Director->GetWorld() : nullptr;
		if (!World || !Root)
		{
			OutFailureReason = TEXT("no_world_or_wenwang_root");
			return false;
		}
		EnsureWorldCleanupDelegate();
		EnsureExprCVar();

		UClass* BPClass = LoadClass<AActor>(nullptr, BlueprintClassPath);
		if (!BPClass || !BPClass->IsChildOf(AActor::StaticClass()))
		{
			OutFailureReason = FString::Printf(TEXT("blueprint_class_load_failed path=%s"), BlueprintClassPath);
			return false;
		}

		FState Pending;
		AActor* Actor = nullptr;
		auto FailAndCleanup = [&](const FString& Why) -> bool
		{
			OutFailureReason = Why;
			ThreeBodyWenwangWardrobe::Detach(World);
			DestroyBoxVisuals(Pending);
			if (IsValid(Actor)) Actor->Destroy();
			return false;
		};

		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		Params.Owner = Director;
		const FTransform RootXf = Root->GetComponentTransform();
		Actor = World->SpawnActor<AActor>(BPClass, RootXf, Params);
		if (!Actor)
		{
			return FailAndCleanup(FString::Printf(TEXT("spawn_failed class=%s"), *BPClass->GetPathName()));
		}
		if (USceneComponent* ActorRoot = Actor->GetRootComponent())
		{
			ActorRoot->SetMobility(EComponentMobility::Movable);
		}
		if (!Actor->AttachToComponent(Root, FAttachmentTransformRules::KeepWorldTransform))
		{
			return FailAndCleanup(TEXT("attach_to_wenwang_root_failed"));
		}
		// MetaHuman 网格正面 +Y；根正面 +X → 相对偏航 -90°，脚底在网格原点，贴地。
		Actor->SetActorRelativeTransform(FTransform(FRotator(0.0f, ActorRelativeYawDeg, 0.0f), FVector::ZeroVector, FVector(ActorUniformScale)));
		Actor->SetActorTickEnabled(false);

		TArray<USkeletalMeshComponent*> SkelComps;
		Actor->GetComponents(SkelComps);
		USkeletalMeshComponent* Body = nullptr;
		USkeletalMeshComponent* Face = nullptr;
		USkeletalMeshComponent* Outfits = nullptr;
		for (USkeletalMeshComponent* Comp : SkelComps)
		{
			if (!Comp) continue;
			const FString MeshPath = ThreeBodyFollower::SafeMeshPath(Comp->GetSkeletalMeshAsset());
			if (MeshPath.Contains(BodyMeshToken)) Body = Comp;
			else if (MeshPath.Contains(FaceMeshToken)) Face = Comp;
			else if (MeshPath.Contains(OutfitsToken)) Outfits = Comp;
		}
		if (!Body || !Face)
		{
			return FailAndCleanup(FString::Printf(TEXT("real_body_or_face_missing body=%s face=%s"),
				Body ? TEXT("ok") : TEXT("missing"), Face ? TEXT("ok") : TEXT("missing")));
		}
		USkeletalMesh* BodyMesh = Body->GetSkeletalMeshAsset();
		USkeletalMesh* FaceMesh = Face->GetSkeletalMeshAsset();
		const FString BodyPath = ThreeBodyFollower::SafeMeshPath(BodyMesh);
		const FString FacePath = ThreeBodyFollower::SafeMeshPath(FaceMesh);
		if (BodyPath.Contains(TEXT("MH_Bo_Optimized")) || BodyPath.Contains(TEXT("MHC_Bo_Candidate"))
			|| FacePath.Contains(TEXT("MH_Bo_Optimized")) || FacePath.Contains(TEXT("MHC_Bo_Candidate")))
		{
			return FailAndCleanup(FString::Printf(TEXT("shared_bo_asset_rejected body=%s face=%s"), *BodyPath, *FacePath));
		}

		const int32 BodyBones = BodyMesh ? BodyMesh->GetRefSkeleton().GetRawBoneNum() : 0;
		const int32 FaceBones = FaceMesh ? FaceMesh->GetRefSkeleton().GetRawBoneNum() : 0;
		int32 FacialBones = 0;
		if (FaceMesh)
		{
			const FReferenceSkeleton& FaceRef = FaceMesh->GetRefSkeleton();
			for (int32 I = 0; I < FaceRef.GetRawBoneNum(); ++I)
			{
				if (FaceRef.GetBoneName(I).ToString().StartsWith(TEXT("FACIAL"))) ++FacialBones;
			}
		}
		const bool bHasHeadBone = BodyMesh && BodyMesh->GetRefSkeleton().FindBoneIndex(FName(TEXT("head"))) != INDEX_NONE;
		if (BodyBones < 100 || !bHasHeadBone || FaceBones < 100 || FacialBones < 100)
		{
			return FailAndCleanup(FString::Printf(TEXT("not_real_metahuman_body_or_face body_bones=%d head_bone=%s face_bones=%d facial_bones=%d"),
				BodyBones, bHasHeadBone ? TEXT("yes") : TEXT("no"), FaceBones, FacialBones));
		}

		int32 PrimCount = 0;
		int32 GroomCount = 0;
		ThreeBodyFollower::DisableCollisionAndAutoControl(Actor, PrimCount, GroomCount);
		int32 GroomsConfigured = 0;
		int32 GroomsSimDisabled = 0;
		ConfigureGrooms(Actor, GroomsConfigured, GroomsSimDisabled);

		// LOD 与 Bo 同口径：Body/Face/Outfits 统一 LOD1，LODSync 锁定。
		ThreeBodyFollower::ConfigureSkinnedComponent(Body, 1, true);
		ThreeBodyFollower::ConfigureSkinnedComponent(Face, 1, true);
		if (Outfits) ThreeBodyFollower::ConfigureSkinnedComponent(Outfits, 1, true);
		{
			TArray<UActorComponent*> AllComps;
			Actor->GetComponents(AllComps);
			for (UActorComponent* AC : AllComps)
			{
				if (ULODSyncComponent* LODSync = Cast<ULODSyncComponent>(AC))
				{
					LODSync->ForcedLOD = 1;
					LODSync->MinLOD = 1;
				}
			}
		}

		// 默认中性脸：Face/Outfits 只跟随 Body；表情由 tv.wenwang.expr 按需切到原生 Face Loop。
		Face->SetLeaderPoseComponent(Body, false, false);
		Face->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Face->SetAnimation(nullptr);
		if (Outfits)
		{
			Outfits->SetLeaderPoseComponent(Body, false, false);
			Outfits->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Outfits->SetAnimation(nullptr);
		}

		UAnimSequence* IdleAnim = ThreeBodyFollower::LoadUsableAnim(IdleAnimPath);
		if (!IdleAnim) IdleAnim = ThreeBodyFollower::LoadUsableAnim(IdleFallbackAnimPath);
		UAnimSequence* MoveAnim = ThreeBodyFollower::LoadUsableAnim(MoveAnimPath);
		if (!MoveAnim) MoveAnim = ThreeBodyFollower::LoadUsableAnim(WalkFallbackAnimPath);
		if (!IdleAnim) MoveAnim = nullptr;
		if (IdleAnim)
		{
			ThreeBodyFollower::ApplySingleNodePose(Body, IdleAnim, true, IdlePlayRate, 0.0f);
		}
		else
		{
			Body->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Body->SetAnimation(nullptr);
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWenwang: ANIM_FALLBACK no_local_idle_anim; real Wenwang kept with reference pose (no fabricated body)."));
		}

		// 专用衣装材质不存在时直接失败回退，绝不把现代白 T 恤/短裤露到场景里。
		if (!LoadObject<UMaterialInterface>(nullptr, WardrobeMaterialPath))
		{
			return FailAndCleanup(FString::Printf(TEXT("wenwang_wardrobe_material_missing path=%s"), WardrobeMaterialPath));
		}
		const bool bWardrobeAttached = ThreeBodyWenwangWardrobe::AttachToWenwang(Actor, Body, WardrobeShellOffsetCm);
		if (!bWardrobeAttached || !ThreeBodyWenwangWardrobe::IsAttached(World))
		{
			return FailAndCleanup(TEXT("wenwang_wardrobe_attach_failed"));
		}
		ThreeBodyWenwangWardrobe::SetUpdateRateHz(World, WardrobeUpdateRateHz);
		if (Actor->IsHidden()) ThreeBodyWenwangWardrobe::SetVisible(World, false);
		if (Outfits) Outfits->SetVisibility(false, true);

		// 正式 SkeletalMesh 衣装：LeaderPose 跟随真实 MetaHuman Body；资产缺失/不兼容时仅 SKIP，不破坏现有 Wardrobe 与角色回退。
		FString ElderReason;
		if (!ThreeBodyWenwangElderGarments::AttachToWenwang(Actor, Body, &ElderReason))
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwangElder: SKIP reason=%s; keeping procedural wardrobe fallback."), *ElderReason);
		}

		int32 BoxSections = 0;
		if (!BuildWenwangBox(Director, Root, Pending, BoxSections))
		{
			return FailAndCleanup(TEXT("wenwang_hourglass_box_build_failed"));
		}

		Pending.World = World;
		Pending.Root = Root;
		Pending.Actor = Actor;
		Pending.Body = Body;
		Pending.Face = Face;
		Pending.Outfits = Outfits;
		Pending.IdleAnim = IdleAnim;
		Pending.MoveAnim = MoveAnim;
		Pending.ActiveExprCode = 0;
		FState& S = StateMap().FindOrAdd(TWeakObjectPtr<AThreeBodyWorldDirector>(Director));
		S = Pending;

		int32 WardrobeVerts = 0;
		int32 WardrobeTris = 0;
		ThreeBodyWenwangWardrobe::GetStats(World, WardrobeVerts, WardrobeTris);
		const USkeleton* IdleSkel = IdleAnim ? IdleAnim->GetSkeleton() : nullptr;
		const USkeleton* BodySkel = BodyMesh ? BodyMesh->GetSkeleton() : nullptr;
		const bool bSameSkel = (IdleSkel && BodySkel && IdleSkel == BodySkel);

		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwang: ACCEPT real_metahuman=Wenwang_UE_Optimized_Low blueprint=%s actor=%s attach_root=%s rel_yaw=%.1f rel_scale=%.2f ground=feet unique_wenwang=1"),
			*BPClass->GetPathName(), *Actor->GetName(), *Root->GetName(), ActorRelativeYawDeg, ActorUniformScale);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwang: BODY mesh=%s bones=%d head_bone=yes face_bones=%d facial_bones=%d primitives=%d grooms=%d grooms_configured=%d grooms_sim_off=%d lod_forced=1"),
			*BodyPath, BodyBones, FaceBones, FacialBones, PrimCount, GroomCount, GroomsConfigured, GroomsSimDisabled);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwang: FACE mesh=%s leader_pose=%s anim=neutral_ref_only expr_default=off_expr_cvar=%s"),
			*FacePath, *Body->GetName(), ExprCVarName());
		if (IdleAnim)
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwang: ANIM idle=%s len=%.2fs move=%s len=%.2fs anim_skel=%s body_skel=%s retarget=%s"),
				*IdleAnim->GetName(), IdleAnim->GetPlayLength(),
				MoveAnim ? *MoveAnim->GetName() : TEXT("None"), MoveAnim ? MoveAnim->GetPlayLength() : 0.0f,
				IdleSkel ? *IdleSkel->GetPathName() : TEXT("None"),
				BodySkel ? *BodySkel->GetPathName() : TEXT("None"),
				bSameSkel ? TEXT("direct") : TEXT("UE_skeleton_name_remap"));
		}
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwang: WARDROBE attached_mode=wenwang_only material=%s verts=%d tris=%d shell_max_cm=%.2f update_hz=%.1f default_outfit_hidden=%d"),
			WardrobeMaterialPath, WardrobeVerts, WardrobeTris, WardrobeShellOffsetCm, WardrobeUpdateRateHz, Outfits ? 1 : 0);
		UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWenwang: PROP hourglass_box sections=%d source=legacy_BuildWenwang_box_only pivot=(%.2f,%.2f,%.2f) layout=five_layers"),
			BoxSections, Pending.BoxPivotM.X, Pending.BoxPivotM.Y, Pending.BoxPivotM.Z);
		return true;
	}
}
