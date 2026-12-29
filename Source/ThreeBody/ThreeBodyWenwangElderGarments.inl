#pragma once

// ThreeBody · 周文王高阶正式 SkeletalMesh 衣装（ElderGarments）接入层。
// 由 ThreeBodyWenwang.inl 在 ThreeBodyWenwangWardrobe.inl 之后包含；仅由 ThreeBodyWorldDirector.cpp 编译，不参与 UHT。
// 约束：
//  * 不修改 UCLASS / 头文件 / 反射属性 / 持久结构体布局；状态仅为本文件内的普通弱引用表，按 World 清理。
//  * 只加载经 ElderSkinRescue 逐骨校验并导入独立目录的 /Game/Chaoge/WenwangCast/ElderGarmentsRescue/SK_Wenwang_ElderGarments_Rescue。
//  * 使用官方 USkeletalMeshComponent::SetLeaderPoseComponent 跟随真实周文王 MetaHuman Body（非 ProceduralMesh 贴身）。
//  * 衣装资产/骨架缺失或与 Body 不兼容时只记录 SKIP，不破坏现有 WenwangWardrobe 与角色回退路径。
//  * 不创建碰撞/Overlap/物理/导航影响；强制 LOD0、单节点空动画、关闭 PostProcess Blueprint。

#ifndef THREEBODY_WENWANG_ELDER_GARMENTS_INL
#define THREEBODY_WENWANG_ELDER_GARMENTS_INL

#include "CoreMinimal.h"
#include "HAL/IConsoleManager.h"
#include "Engine/World.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/Skeleton.h"
#include "ReferenceSkeleton.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Materials/MaterialInterface.h"
#include "GameFramework/Actor.h"
#include "ThreeBody.h"

namespace ThreeBodyWenwangElderGarments
{
	namespace Internal
	{
		static const TCHAR* const MeshPath =
			TEXT("/Game/Chaoge/WenwangCast/ElderGarmentsRescue/SK_Wenwang_ElderGarments_Rescue.SK_Wenwang_ElderGarments_Rescue");
		static const TCHAR* const FallbackMaterialPath =
			TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial");

		// 与 MetaHuman 342 骨参考骨架的核心骨名核对（不要求 342 根骨全量一致；LeaderPose 需同序/同名骨架兼容）。
		inline const TCHAR* const* CoreBoneNames(int32& OutCount)
		{
			static const TCHAR* const Names[] = {
				TEXT("root"), TEXT("pelvis"),
				TEXT("spine_01"), TEXT("spine_02"), TEXT("spine_03"), TEXT("spine_04"), TEXT("spine_05"),
				TEXT("neck_01"), TEXT("neck_02"), TEXT("head"),
				TEXT("clavicle_l"), TEXT("clavicle_r"), TEXT("upperarm_l"), TEXT("upperarm_r"),
				TEXT("lowerarm_l"), TEXT("lowerarm_r"), TEXT("hand_l"), TEXT("hand_r"),
				TEXT("thigh_l"), TEXT("thigh_r"), TEXT("calf_l"), TEXT("calf_r"),
				TEXT("foot_l"), TEXT("foot_r"), TEXT("ball_l"), TEXT("ball_r")
			};
			OutCount = UE_ARRAY_COUNT(Names);
			return Names;
		}

		inline int32 CountMatchedCoreBones(const FReferenceSkeleton& Ref, int32& OutRequired)
		{
			int32 Matched = 0;
			int32 Required = 0;
			const TCHAR* const* Names = CoreBoneNames(Required);
			OutRequired = Required;
			for (int32 I = 0; I < Required; ++I)
			{
				if (Ref.FindBoneIndex(FName(Names[I])) != INDEX_NONE) ++Matched;
			}
			return Matched;
		}

		inline TMap<TWeakObjectPtr<AActor>, TWeakObjectPtr<USkeletalMeshComponent>>& Registry()
		{
			static TMap<TWeakObjectPtr<AActor>, TWeakObjectPtr<USkeletalMeshComponent>> Map;
			return Map;
		}

		inline bool MatchesWorld(const TWeakObjectPtr<USkeletalMeshComponent>& WeakComp, const UWorld* World)
		{
			const USkeletalMeshComponent* Comp = WeakComp.Get();
			return Comp && IsValid(Comp) && (!World || Comp->GetWorld() == World);
		}
	}

	/** 挂载正式 SkeletalMesh 衣装；失败返回 false 并写 OutReason，由调用方保留现有 Wardrobe 路径。 */
	inline bool AttachToWenwang(AActor* Actor, USkeletalMeshComponent* Body, FString* OutReason = nullptr)
	{
		auto Fail = [&](const FString& Why) -> bool
		{
			if (OutReason) *OutReason = Why;
			return false;
		};
		if (!Actor || !Body) return Fail(TEXT("actor_or_body_null"));
		UWorld* World = Actor->GetWorld();
		if (!World) return Fail(TEXT("world_null"));

		// 同一 Actor 只挂一次；若已有有效组件直接返回成功。
		if (TWeakObjectPtr<USkeletalMeshComponent>* Existing = Internal::Registry().Find(TWeakObjectPtr<AActor>(Actor)))
		{
			if (Internal::MatchesWorld(*Existing, World)) return true;
			Internal::Registry().Remove(TWeakObjectPtr<AActor>(Actor));
		}

		USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr, Internal::MeshPath);
		if (!Mesh) return Fail(FString::Printf(TEXT("mesh_missing path=%s"), Internal::MeshPath));

		const FReferenceSkeleton& MeshRef = Mesh->GetRefSkeleton();
		const int32 MeshBones = MeshRef.GetRawBoneNum();
		int32 Required = 0;
		const int32 Matched = Internal::CountMatchedCoreBones(MeshRef, Required);
		if (MeshBones < 100 || Matched < Required)
		{
			return Fail(FString::Printf(TEXT("mesh_skeleton_incompatible bones=%d matched_core=%d/%d"), MeshBones, Matched, Required));
		}

		const USkeletalMesh* BodyMesh = Body->GetSkeletalMeshAsset();
		if (!BodyMesh) return Fail(TEXT("leader_body_mesh_missing"));
		const FReferenceSkeleton& BodyRef = BodyMesh->GetRefSkeleton();
		int32 BodyMatched = 0;
		int32 BodyRequired = 0;
		Internal::CountMatchedCoreBones(BodyRef, BodyRequired);
		// 重新按 BodyRef 统计匹配数
		{
			const TCHAR* const* Names = Internal::CoreBoneNames(BodyRequired);
			for (int32 I = 0; I < BodyRequired; ++I)
			{
				if (BodyRef.FindBoneIndex(FName(Names[I])) != INDEX_NONE) ++BodyMatched;
			}
		}
		if (BodyMatched < BodyRequired)
		{
			return Fail(FString::Printf(TEXT("leader_body_not_metahuman_core matched_core=%d/%d"), BodyMatched, BodyRequired));
		}

		USkeletalMeshComponent* Comp = NewObject<USkeletalMeshComponent>(Actor, TEXT("WenwangElderGarments"));
		if (!Comp) return Fail(TEXT("component_alloc_failed"));
		Comp->SetMobility(EComponentMobility::Movable);
		Comp->SetSkeletalMeshAsset(Mesh);
		Comp->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Comp->SetAnimation(nullptr);
		Comp->RegisterComponent();
		Comp->AttachToComponent(Body, FAttachmentTransformRules::KeepRelativeTransform);
		// 轴向兜底：正常 FBX 导入后应为 0；若实机导入轴向/朝向有偏差，可仅通过 CVar 校正而无需重编译（不改资产/骨架）。
		IConsoleManager::Get().RegisterConsoleVariable(TEXT("tv.wenwang.elder.yaw"), 0.0f, TEXT("ElderGarments relative yaw correction (deg) vs MetaHuman body; default 0."), ECVF_Default);
		IConsoleManager::Get().RegisterConsoleVariable(TEXT("tv.wenwang.elder.pitch"), 0.0f, TEXT("ElderGarments relative pitch correction (deg); default 0."), ECVF_Default);
		IConsoleManager::Get().RegisterConsoleVariable(TEXT("tv.wenwang.elder.roll"), 0.0f, TEXT("ElderGarments relative roll correction (deg); default 0."), ECVF_Default);
		auto ReadCVar = [](const TCHAR* Name) -> float
		{
			const IConsoleVariable* CV = IConsoleManager::Get().FindConsoleVariable(Name);
			return CV ? CV->GetFloat() : 0.0f;
		};
		const float FixYaw = ReadCVar(TEXT("tv.wenwang.elder.yaw"));
		const float FixPitch = ReadCVar(TEXT("tv.wenwang.elder.pitch"));
		const float FixRoll = ReadCVar(TEXT("tv.wenwang.elder.roll"));
		Comp->SetRelativeTransform(FTransform(FRotator(FixPitch, FixYaw, FixRoll), FVector::ZeroVector, FVector(1.0f)));
		// 正式 LeaderPose：衣装骨骼不单独播放动画，逐帧跟随真实 MetaHuman Body。
		Comp->SetLeaderPoseComponent(Body, true, true);
		Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Comp->SetGenerateOverlapEvents(false);
		Comp->SetCanEverAffectNavigation(false);
		Comp->bCastDynamicShadow = true;
		Comp->bAffectDistanceFieldLighting = false;
		Comp->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		Comp->SetForcedLOD(1); // 0-based LOD0：ForcedLOD = Index + 1
		Comp->SetDisablePostProcessBlueprint(true);

		UMaterialInterface* Fallback = LoadObject<UMaterialInterface>(nullptr, Internal::FallbackMaterialPath);
		const int32 Slots = Mesh->GetMaterials().Num();
		int32 MissingSlots = 0;
		for (int32 I = 0; I < Slots; ++I)
		{
			if (!Comp->GetMaterial(I))
			{
				++MissingSlots;
				if (Fallback) Comp->SetMaterial(I, Fallback);
			}
		}

		Internal::Registry().Add(TWeakObjectPtr<AActor>(Actor), TWeakObjectPtr<USkeletalMeshComponent>(Comp));
		UE_LOG(LogThreeBody, Log,
			TEXT("ThreeBodyWenwangElder: ATTACHED mesh=%s comp=%s bones=%d matched_core=%d/%d material_slots=%d fallback_slots=%d leader=%s mode=LeaderPose source=formal_SkeletalMesh rel_pyr=(%.1f,%.1f,%.1f)"),
			*Mesh->GetPathName(), *Comp->GetName(), MeshBones, Matched, Required, Slots, MissingSlots, *Body->GetName(), FixPitch, FixYaw, FixRoll);
		return true;
	}

	/** 清理本模块创建的组件（正常随 Actor 销毁；世界清理时兜底）。 */
	inline void Detach(UWorld* World)
	{
		auto& Map = Internal::Registry();
		for (auto It = Map.CreateIterator(); It; ++It)
		{
			USkeletalMeshComponent* Comp = It.Value().Get();
			const bool bWorldMatches = Comp && IsValid(Comp) && (!World || Comp->GetWorld() == World);
			if (bWorldMatches)
			{
				Comp->DestroyComponent();
			}
			if (!Comp || !IsValid(Comp) || bWorldMatches)
			{
				It.RemoveCurrent();
			}
		}
	}

	inline bool IsAttached(const UWorld* World)
	{
		for (const auto& Pair : Internal::Registry())
		{
			if (Internal::MatchesWorld(Pair.Value, World)) return true;
		}
		return false;
	}

	inline int32 GetStats(const UWorld* World, int32& OutVerts, int32& OutTris)
	{
		OutVerts = 0;
		OutTris = 0;
		int32 Count = 0;
		for (const auto& Pair : Internal::Registry())
		{
			const USkeletalMeshComponent* Comp = Pair.Value.Get();
			if (!Comp || !IsValid(Comp) || (World && Comp->GetWorld() != World)) continue;
			if (Comp->GetSkeletalMeshAsset()) ++Count;
		}
		return Count;
	}
}

#endif // THREEBODY_WENWANG_ELDER_GARMENTS_INL
