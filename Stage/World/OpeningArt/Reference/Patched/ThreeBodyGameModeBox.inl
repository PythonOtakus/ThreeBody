#pragma once

// A–B 开场 · 五层流沙木箱私有实现（只被 ThreeBodyGameMode.cpp 包含，不新增 UCLASS / 反射类型）。
// 表现：引擎内置 Cube/Cylinder/Sphere/Cone + BasicShapeMaterial 动态实例；
// 全部组件挂在运行时生成的宿主 Actor 上（AStaticMeshActor，自身网格清空、无碰撞、不投影），
// 状态只保存弱引用与基础数值，宿主/组件随 World 销毁，重开 PIE 时由 EnsureWorld 重建。

#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/StaticMeshActor.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ObjectKey.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyMath.h"

// AdventureNext：仅新增私有玩法规则 inl（无反射类型/无新全局静态析构），状态随下方 FState 一起创建与清理。
#include "ThreeBodyAdventureNext.inl"
#include "ThreeBodyOpeningArt.inl"

namespace ThreeBodyBoxObs
{
	constexpr int32 NumLayers = 5;
	constexpr float InteractRadiusCm = 205.0f;
	constexpr float PressDebounceSeconds = 0.22f;
	// 复用 EThreeBodyInteract::TalkWenwang，用特殊 Index 与原有周文王对话/同行区分（不改头文件枚举）。
	constexpr int32 BoxInteractIndex = 9001;

	constexpr float LayBaseZ[NumLayers] = { 13.0f, 27.8f, 42.6f, 57.4f, 72.2f };
	constexpr float LayTopZ[NumLayers] = { 25.4f, 40.2f, 55.0f, 69.8f, 84.6f };
	constexpr float InitRatio[NumLayers] = { 0.26f, 0.40f, 0.54f, 0.68f, 0.82f };
	constexpr float EndRatio[NumLayers] = { 0.76f, 0.66f, 0.56f, 0.46f, 0.34f };
	constexpr float SandBaseCm = 2.0f;
	constexpr float SandSpanCm = 9.2f;

	struct FAction
	{
		FString Toast;
		float ToastSeconds = 2.4f;
		FString Journal;
	};

	struct FTickEvents
	{
		FString Toast;
		float ToastSeconds = 2.4f;
		FString Journal;
	};

	struct FState
	{
		TWeakObjectPtr<UWorld> World;
		TWeakObjectPtr<AActor> Host;
		TWeakObjectPtr<USceneComponent> Root;
		TWeakObjectPtr<USceneComponent> BodyRoot;
		TWeakObjectPtr<USceneComponent> DoorPivot;
		TWeakObjectPtr<USceneComponent> LockPivot;
		TWeakObjectPtr<USceneComponent> StrapPivot[2];

		TWeakObjectPtr<UStaticMeshComponent> SandSurface[NumLayers];
		TWeakObjectPtr<UStaticMeshComponent> SandMound[NumLayers];
		TWeakObjectPtr<UStaticMeshComponent> SandStream[NumLayers];
		TWeakObjectPtr<UStaticMeshComponent> SandGrain[NumLayers * 2];

		TWeakObjectPtr<UStaticMeshComponent> DawnRay;
		TWeakObjectPtr<UStaticMeshComponent> SecondRay;
		TWeakObjectPtr<UStaticMeshComponent> MarkMesh;
		TWeakObjectPtr<UPointLightComponent> Light;

		FVector BoxGroundCm = FVector::ZeroVector;
		float BoxYawDeg = 0.0f;
		bool bBuilt = false;
		bool bNeedsTick = false;

		int32 Step = 0;          // 0 卸带前 → 1 右带松 → 2 落稳 → 3 铜扣开 → 4 门开 → 5 流沙看完
		                         // → 6 等侧后亮光 → 7 同伴对话 → 8 日志回看提示 → 9 完成（可重看）
		bool bDone = false;

		bool bAnimating = false;
		int32 AnimKind = 0;      // 1 右肩带 / 2 左肩带落稳 / 3 铜扣 / 4 箱门 / 5 观察流沙 / 6 重看流沙
		float AnimTime = 0.0f;
		float AnimDuration = 0.0f;
		int32 AnimTargetStep = 0;

		float SandProgress = 0.0f;

		int32 LightPhase = 0;    // 0 无 / 1 第一次曙光（冷白） / 2 侧后亮光（暖金）
		float LightTime = 0.0f;
		float SecondDelay = -1.0f;
		int32 AppliedLightPhase = 0;

		int32 DialogIndex = 0;
		float Cooldown = 0.0f;
		float Clock = 0.0f;
		float PressLock = 0.0f;

		// 开箱/观测近景相机（仅弱引用，随 World 销毁；不改角色/控制器类布局，不改头文件）。
		TWeakObjectPtr<ACameraActor> ViewCam;
		bool bCamActive = false;
		bool bCamHiddenHero = false;
		bool bCamEnteredCrouched = false;
		FVector CamBaseLoc = FVector::ZeroVector;
		FRotator CamBaseRot = FRotator::ZeroRotator;
		FRotator CamEntryCtrlRot = FRotator::ZeroRotator;
		FVector CamAnchorHeroLoc = FVector::ZeroVector;

		// 朝歌之路 A–H 冒险推进状态（纯值类型/字符串/数组；随本 FState 按 World 创建与销毁，不跨 PIE）。
		ThreeBodyAdventureNext::FRunState Adv;
	};

	// 以 World 的 FObjectKey 索引；value 只含 TWeakObjectPtr，不持有任何跨 World 强引用。
	static TMap<FObjectKey, TSharedPtr<FState>> GStates;

	inline void StopObsCamera(FState& S, UWorld* World, bool bBlend, bool bRestoreCtrl);

	struct FAssets
	{
		UStaticMesh* Cube = nullptr;
		UStaticMesh* Cylinder = nullptr;
		UStaticMesh* Sphere = nullptr;
		UStaticMesh* Cone = nullptr;
		UMaterialInterface* BaseMat = nullptr;
		UMaterialInstanceDynamic* WoodLight = nullptr;
		UMaterialInstanceDynamic* WoodMid = nullptr;
		UMaterialInstanceDynamic* WoodDark = nullptr;
		UMaterialInstanceDynamic* WoodEdge = nullptr;
		UMaterialInstanceDynamic* Brass = nullptr;
		UMaterialInstanceDynamic* Cavity = nullptr;
		UMaterialInstanceDynamic* Sand = nullptr;
		UMaterialInstanceDynamic* SandBright = nullptr;
		UMaterialInstanceDynamic* Strap = nullptr;
		UMaterialInstanceDynamic* Base = nullptr;
		UMaterialInstanceDynamic* DawnGlow = nullptr;
		UMaterialInstanceDynamic* WarmGlow = nullptr;
		UMaterialInstanceDynamic* MarkGlow = nullptr;
	};

	inline float Smooth01(float T)
	{
		T = FMath::Clamp(T, 0.0f, 1.0f);
		return T * T * (3.0f - 2.0f * T);
	}

	inline FState* FindState(const UWorld* World)
	{
		if (!World) return nullptr;
		const TSharedPtr<FState>* Found = GStates.Find(FObjectKey(World));
		if (!Found || !Found->IsValid()) return nullptr;
		FState* S = Found->Get();
		if (!S || !S->World.IsValid() || S->World.Get() != World) return nullptr;
		return S;
	}

	inline UMaterialInstanceDynamic* MakeMat(AActor* Host, UMaterialInterface* Base, uint32 Hex)
	{
		if (!Host || !Base) return nullptr;
		UMaterialInstanceDynamic* M = UMaterialInstanceDynamic::Create(Base, Host);
		if (M) M->SetVectorParameterValue(FName(TEXT("Color")), ThreeBody::FromHex(Hex));
		return M;
	}

	inline UStaticMeshComponent* AddMeshComp(AActor* Host, UStaticMesh* Mesh, USceneComponent* Parent,
		const FVector& CenterCm, const FRotator& Rot, const FVector& Scale, UMaterialInterface* Mat, bool bCastShadow)
	{
		if (!Host || !Mesh || !Parent) return nullptr;
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Host);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Mesh);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCastShadow(bCastShadow);
		C->SetReceivesDecals(false);
		C->SetupAttachment(Parent);
		C->RegisterComponent();
		C->SetRelativeLocationAndRotation(CenterCm, Rot);
		C->SetRelativeScale3D(Scale);
		if (Mat) C->SetMaterial(0, Mat);
		return C;
	}

	inline UStaticMeshComponent* AddBox(const FAssets& A, AActor* Host, USceneComponent* Parent,
		const FVector& CenterCm, const FVector& SizeCm, UMaterialInterface* Mat, bool bCastShadow = false,
		const FRotator& Rot = FRotator::ZeroRotator)
	{
		return AddMeshComp(Host, A.Cube, Parent, CenterCm, Rot, SizeCm * 0.01f, Mat, bCastShadow);
	}

	inline UStaticMeshComponent* AddCylinder(const FAssets& A, AActor* Host, USceneComponent* Parent,
		const FVector& CenterCm, float RadiusCm, float HeightCm, UMaterialInterface* Mat, bool bCastShadow = false,
		const FRotator& Rot = FRotator::ZeroRotator)
	{
		return AddMeshComp(Host, A.Cylinder, Parent, CenterCm, Rot,
			FVector(RadiusCm * 0.02f, RadiusCm * 0.02f, HeightCm * 0.01f), Mat, bCastShadow);
	}

	inline UStaticMeshComponent* AddSphere(const FAssets& A, AActor* Host, USceneComponent* Parent,
		const FVector& CenterCm, float DiameterCm, UMaterialInterface* Mat, bool bCastShadow = false)
	{
		return AddMeshComp(Host, A.Sphere, Parent, CenterCm, FRotator::ZeroRotator,
			FVector(DiameterCm * 0.01f, DiameterCm * 0.01f, DiameterCm * 0.01f), Mat, bCastShadow);
	}

	inline UStaticMeshComponent* AddCone(const FAssets& A, AActor* Host, USceneComponent* Parent,
		const FVector& CenterCm, float DiameterCm, float HeightCm, UMaterialInterface* Mat, bool bCastShadow = false)
	{
		return AddMeshComp(Host, A.Cone, Parent, CenterCm, FRotator::ZeroRotator,
			FVector(DiameterCm * 0.01f, DiameterCm * 0.01f, HeightCm * 0.01f), Mat, bCastShadow);
	}

	inline USceneComponent* AddScene(AActor* Host, USceneComponent* Parent, const FVector& RelLoc,
		const FRotator& RelRot = FRotator::ZeroRotator)
	{
		if (!Host || !Parent) return nullptr;
		USceneComponent* C = NewObject<USceneComponent>(Host);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(Parent);
		C->RegisterComponent();
		C->SetRelativeLocationAndRotation(RelLoc, RelRot);
		return C;
	}

	inline float Envelope(float T, float Rise, float Hold, float Fall)
	{
		if (T < Rise) return Smooth01(T / FMath::Max(0.01f, Rise));
		if (T < Rise + Hold) return 1.0f;
		if (T < Rise + Hold + Fall) return 1.0f - Smooth01((T - Rise - Hold) / FMath::Max(0.01f, Fall));
		return 0.0f;
	}

	/** 五层沙面 / 沙丘 / 细沙流 / 下落沙粒。只有 bFlowing 或首次构建时调用，空闲零开销。 */
	inline void UpdateSandVisuals(FState& S, float Progress, bool bFlowing, float Wobble, float Clock, bool bReplayPattern)
	{
		for (int32 I = 0; I < NumLayers; ++I)
		{
			// 顶层先开始漏，向下逐层稍滞后；所有层在 Progress=1 前落定。
			const float Delay = static_cast<float>(NumLayers - 1 - I) * 0.045f;
			const float Local = bReplayPattern ? 1.0f : FMath::Clamp((Progress - Delay) / 0.82f, 0.0f, 1.0f);
			float Ratio = FMath::Lerp(InitRatio[I], EndRatio[I], Smooth01(Local));
			if (bReplayPattern)
			{
				Ratio = EndRatio[I] + Wobble * (I < 2 ? 1.0f : -0.8f);
			}
			Ratio = FMath::Clamp(Ratio, 0.05f, 0.95f);
			const float HCm = SandBaseCm + Ratio * SandSpanCm;
			const float SurfTopZ = LayBaseZ[I] + HCm;

			if (UStaticMeshComponent* Surf = S.SandSurface[I].Get())
			{
				Surf->SetRelativeLocation(FVector(-3.0f, 0.0f, LayBaseZ[I] + HCm * 0.5f));
				Surf->SetRelativeScale3D(FVector(0.38f, 0.71f, HCm * 0.01f));
			}
			if (UStaticMeshComponent* Mound = S.SandMound[I].Get())
			{
				Mound->SetRelativeLocation(FVector(7.0f, 0.0f, SurfTopZ + 1.0f));
			}
			if (UStaticMeshComponent* Stream = S.SandStream[I].Get())
			{
				Stream->SetVisibility(bFlowing);
				if (bFlowing)
				{
					const float FlowTop = LayTopZ[I] - 1.0f;
					const float FlowBottom = SurfTopZ + 0.4f;
					const float Len = FMath::Max(0.9f, FlowTop - FlowBottom);
					const float MidZ = (FlowTop + FlowBottom) * 0.5f;
					const float Pulse = 0.0165f + 0.0035f * FMath::Sin(Clock * 13.0f + static_cast<float>(I) * 1.7f);
					Stream->SetRelativeLocation(FVector(10.0f, 0.0f, MidZ));
					Stream->SetRelativeScale3D(FVector(Pulse, Pulse, Len * 0.01f));
				}
			}
			for (int32 J = 0; J < 2; ++J)
			{
				UStaticMeshComponent* Grain = S.SandGrain[I * 2 + J].Get();
				if (!Grain) continue;
				Grain->SetVisibility(bFlowing);
				if (!bFlowing) continue;
				const float FlowTop = LayTopZ[I] - 1.6f;
				const float FlowBottom = SurfTopZ + 0.25f;
				const float F = FMath::Frac(Clock * 1.85f + static_cast<float>(I) * 0.19f + static_cast<float>(J) * 0.5f);
				const float Z = FMath::Lerp(FlowTop, FlowBottom, F);
				const float Sway = 0.55f * FMath::Sin(Clock * 9.0f + static_cast<float>(I) + static_cast<float>(J) * 2.1f);
				Grain->SetRelativeLocation(FVector(10.0f + Sway, (J == 0 ? -0.35f : 0.35f) + 0.2f * FMath::Cos(Clock * 7.0f + static_cast<float>(I)), Z));
				const float Sc = 0.0115f + 0.0030f * (1.0f - F);
				Grain->SetRelativeScale3D(FVector(Sc, Sc, Sc * 1.25f));
			}
		}
	}

	/** 步骤动画逐帧求值（Alpha 0→1，内部缓动）。 */
	inline void ApplyAnimFrame(FState& S, int32 Kind, float Alpha, float Clock)
	{
		const float E = Smooth01(Alpha);
		USceneComponent* Body = S.BodyRoot.Get();
		switch (Kind)
		{
		case 1:
			if (Body)
			{
				Body->SetRelativeLocation(FVector(0.0f, 0.0f, FMath::Lerp(6.0f, 3.0f, E)));
				Body->SetRelativeRotation(FRotator(FMath::Lerp(-2.0f, -1.0f, E), 0.0f, FMath::Lerp(3.5f, 1.5f, E)));
			}
			if (USceneComponent* R = S.StrapPivot[0].Get()) R->SetRelativeRotation(FRotator(0.0f, 0.0f, 42.0f * E));
			if (USceneComponent* L = S.StrapPivot[1].Get()) L->SetRelativeRotation(FRotator::ZeroRotator);
			break;
		case 2:
			if (Body)
			{
				Body->SetRelativeLocation(FVector(0.0f, 0.0f, FMath::Lerp(3.0f, 0.0f, E)));
				Body->SetRelativeRotation(FRotator(FMath::Lerp(-1.0f, 0.0f, E), 0.0f, FMath::Lerp(1.5f, 0.0f, E)));
			}
			if (USceneComponent* R = S.StrapPivot[0].Get()) R->SetRelativeRotation(FRotator(0.0f, 0.0f, 42.0f));
			if (USceneComponent* L = S.StrapPivot[1].Get()) L->SetRelativeRotation(FRotator(0.0f, 0.0f, -42.0f * E));
			break;
		case 3:
			if (USceneComponent* Lock = S.LockPivot.Get())
			{
				Lock->SetRelativeLocation(FVector(4.8f + 1.8f * E, 0.0f, 62.5f));
				Lock->SetRelativeRotation(FRotator(0.0f, 0.0f, 82.0f * E));
			}
			break;
		case 4:
			if (Body)
			{
				Body->SetRelativeLocation(FVector::ZeroVector);
				Body->SetRelativeRotation(FRotator::ZeroRotator);
			}
			if (USceneComponent* R = S.StrapPivot[0].Get()) R->SetRelativeRotation(FRotator(0.0f, 0.0f, 42.0f));
			if (USceneComponent* L = S.StrapPivot[1].Get()) L->SetRelativeRotation(FRotator(0.0f, 0.0f, -42.0f));
			if (USceneComponent* Lock = S.LockPivot.Get())
			{
				Lock->SetRelativeLocation(FVector(6.6f, 0.0f, 62.5f));
				Lock->SetRelativeRotation(FRotator(0.0f, 0.0f, 82.0f));
			}
			if (USceneComponent* Door = S.DoorPivot.Get()) Door->SetRelativeRotation(FRotator(-94.0f * E, 0.0f, 0.0f));
			break;
		case 5:
			if (Body)
			{
				Body->SetRelativeLocation(FVector::ZeroVector);
				Body->SetRelativeRotation(FRotator::ZeroRotator);
			}
			UpdateSandVisuals(S, E, true, 0.0f, Clock, false);
			break;
		default:
			break;
		}
	}

	inline void StartAnim(FState& S, int32 Kind, float Duration, int32 TargetStep)
	{
		S.bAnimating = true;
		S.AnimKind = Kind;
		S.AnimTime = 0.0f;
		S.AnimDuration = FMath::Max(0.05f, Duration);
		S.AnimTargetStep = TargetStep;
		S.bNeedsTick = true;
	}

	/** StartPlay 时调用：清掉失效 World 的状态，并在周文王右侧生成木箱（无碰撞，不挡路线）。 */
	inline void EnsureWorld(UWorld* World, const FVector& WenwangGroundCm, const FVector& SpawnGroundCm)
	{
		if (!World) return;

		// 清理已销毁 World 的条目：只比较弱引用，绝不触碰旧 World 对象。
		for (auto It = GStates.CreateIterator(); It; ++It)
		{
			if (!It.Value().IsValid() || !It.Value()->World.IsValid())
			{
				It.RemoveCurrent();
			}
		}

		const FObjectKey Key(World);
		if (TSharedPtr<FState>* Old = GStates.Find(Key))
		{
			if (Old->IsValid() && (*Old)->World.IsValid() && (*Old)->World.Get() == World)
			{
				StopObsCamera(**Old, World, false, true);
				if (ACameraActor* OldCam = (*Old)->ViewCam.Get())
				{
					if (OldCam->GetWorld() == World) OldCam->Destroy();
				}
			}
			if (Old->IsValid() && (*Old)->Host.IsValid() && (*Old)->Host->GetWorld() == World)
			{
				(*Old)->Host->Destroy();
			}
			GStates.Remove(Key);
		}

		TSharedPtr<FState> S = MakeShared<FState>();
		S->World = World;

		// 位置：站在周文王右侧略偏前，木箱正面朝出生点来路；周文王原对话仍在旁边可直接触发。
		FVector ToSpawn = SpawnGroundCm - WenwangGroundCm;
		ToSpawn.Z = 0.0f;
		if (ToSpawn.SizeSquared() < 1.0f) ToSpawn = FVector(-100.0f, 0.0f, 0.0f);
		const float YawDeg = FMath::RadiansToDegrees(static_cast<float>(FMath::Atan2(ToSpawn.Y, ToSpawn.X)));
		const float YawRad = FMath::DegreesToRadians(YawDeg);
		const FVector Fwd(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0f);
		const FVector Right(-Fwd.Y, Fwd.X, 0.0f);
		const FVector WantXY = WenwangGroundCm + Right * 142.0f + Fwd * 24.0f;

		// 采样基座范围九点地形，基座顶高出最高角 4cm、底低于最低角 8cm，避免斜坡穿模。
		float MinG = 1.0e9f;
		float MaxG = -1.0e9f;
		for (int32 Ix = -1; Ix <= 1; ++Ix)
		{
			for (int32 Iy = -1; Iy <= 1; ++Iy)
			{
				const FVector Off = Fwd * (static_cast<float>(Ix) * 33.0f) + Right * (static_cast<float>(Iy) * 54.0f);
				const float Gx = static_cast<float>((WantXY.X + Off.X) * 0.01);
				const float Gy = static_cast<float>((WantXY.Y + Off.Y) * 0.01);
				const float G = ThreeBody::TerrainHeightM(Gx, Gy) * 100.0f;
				MinG = FMath::Min(MinG, G);
				MaxG = FMath::Max(MaxG, G);
			}
		}
		const float BaseBottomZ = MinG - 8.0f;
		const float BaseTopWant = MaxG + 4.0f;
		const float BaseH = FMath::Max(10.0f, BaseTopWant - BaseBottomZ);
		const float BaseTopZ = BaseBottomZ + BaseH;
		S->BoxGroundCm = FVector(WantXY.X, WantXY.Y, BaseTopZ);
		S->BoxYawDeg = YawDeg;

		FAssets A;
		A.Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
		A.Cylinder = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
		A.Sphere = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
		A.Cone = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cone.Cone"));
		A.BaseMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
		if (!A.Cube || !A.Cylinder || !A.Sphere || !A.Cone || !A.BaseMat)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[流沙木箱] 内置基础网格或 BasicShapeMaterial 缺失，跳过生成。"));
			return;
		}

		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		AStaticMeshActor* Host = World->SpawnActor<AStaticMeshActor>(AStaticMeshActor::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, Params);
		UStaticMeshComponent* Root = Host ? Host->GetStaticMeshComponent() : nullptr;
		if (!Host || !Root)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[流沙木箱] 宿主 Actor 生成失败。"));
			return;
		}
		Host->SetCanBeDamaged(false);
		Host->SetActorTickEnabled(false);
		Root->SetMobility(EComponentMobility::Movable);
		Root->SetStaticMesh(nullptr);
		Root->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Root->SetGenerateOverlapEvents(false);
		Root->SetCastShadow(false);
		Root->SetReceivesDecals(false);
		Root->SetWorldLocationAndRotation(FVector(WantXY.X, WantXY.Y, BaseTopZ), FRotator(0.0f, YawDeg, 0.0f));
		S->Host = Host;
		S->Root = Root;

		A.WoodLight = MakeMat(Host, A.BaseMat, 0x9E7044);
		A.WoodMid = MakeMat(Host, A.BaseMat, 0x7A5532);
		A.WoodDark = MakeMat(Host, A.BaseMat, 0x503521);
		A.WoodEdge = MakeMat(Host, A.BaseMat, 0x3C291B);
		A.Brass = MakeMat(Host, A.BaseMat, 0xC4974F);
		A.Cavity = MakeMat(Host, A.BaseMat, 0x1C1410);
		A.Sand = MakeMat(Host, A.BaseMat, 0xE2BD76);
		A.SandBright = MakeMat(Host, A.BaseMat, 0xF3D999);
		A.Strap = MakeMat(Host, A.BaseMat, 0x4A2F1D);
		A.Base = MakeMat(Host, A.BaseMat, 0x3F342A);
		A.DawnGlow = MakeMat(Host, A.BaseMat, 0xB8DCFF);
		A.WarmGlow = MakeMat(Host, A.BaseMat, 0xFFAE45);
		A.MarkGlow = MakeMat(Host, A.BaseMat, 0xFFF1CC);

		// 基座（Root 子级，不随箱体落稳动画移动）
		AddBox(A, Host, Root, FVector(0.0f, 0.0f, -BaseH * 0.5f), FVector(66.0f, 108.0f, BaseH), A.Base, true);

		// BoxBody 初始略微抬起、倾斜，卸肩带后分两步落稳。
		USceneComponent* Body = AddScene(Host, Root, FVector(0.0f, 0.0f, 6.0f), FRotator(-2.0f, 0.0f, 3.5f));
		S->BodyRoot = Body;

		// OpeningArt：扫描木箱外壳（_01 箱体×2 + _02 箱盖，裁正面门洞）；缺失时自动回退原程序外观。
		UMaterialInterface* OpeningArtTrim = nullptr;
		const bool bOpeningArtShell = ThreeBodyOpeningArt::AttachCrateShell(Host, Body, OpeningArtTrim);
		if (bOpeningArtShell && OpeningArtTrim)
		{
			if (UMaterialInstanceDynamic* TrimMID = UMaterialInstanceDynamic::Create(OpeningArtTrim, Host))
			{
				A.WoodLight = TrimMID;
				A.WoodMid = TrimMID;
				A.WoodDark = TrimMID;
				A.WoodEdge = TrimMID;
			}
		}

		// 四脚、底板、背板、侧板、顶板
		for (int32 Sx = -1; Sx <= 1; Sx += 2)
		{
			for (int32 Sy = -1; Sy <= 1; Sy += 2)
			{
				AddBox(A, Host, Body, FVector(static_cast<float>(Sx) * 18.0f, static_cast<float>(Sy) * 35.5f, 3.5f), FVector(9.0f, 9.0f, 7.0f), A.WoodDark, false);
			}
		}
		AddBox(A, Host, Body, FVector(0.0f, 0.0f, 10.0f), FVector(56.0f, 96.0f, 6.0f), A.WoodMid, false);
		AddBox(A, Host, Body, FVector(-25.5f, 0.0f, 52.5f), FVector(3.2f, 94.0f, 79.0f), A.WoodMid, false);
		AddBox(A, Host, Body, FVector(0.0f, 45.25f, 52.5f), FVector(54.0f, 3.5f, 79.0f), A.WoodMid, true);
		AddBox(A, Host, Body, FVector(0.0f, -45.25f, 52.5f), FVector(54.0f, 3.5f, 79.0f), A.WoodMid, true);
		// 顶板与顶沿包带：扫描木箱外壳启用时由原扫描箱盖替代，避免与箱盖穿插。
		if (!bOpeningArtShell)
		{
			AddBox(A, Host, Body, FVector(0.0f, 0.0f, 93.5f), FVector(58.0f, 98.0f, 5.0f), A.WoodDark, true);

			// 顶板包带与黄铜角钉
			for (int32 Sy = -1; Sy <= 1; Sy += 2)
			{
				AddBox(A, Host, Body, FVector(0.0f, static_cast<float>(Sy) * 24.0f, 96.6f), FVector(57.0f, 6.5f, 2.2f), A.WoodEdge, false);
				AddBox(A, Host, Body, FVector(24.0f, static_cast<float>(Sy) * 43.0f, 96.8f), FVector(3.2f, 3.2f, 1.4f), A.Brass, false);
				AddBox(A, Host, Body, FVector(-24.0f, static_cast<float>(Sy) * 43.0f, 96.8f), FVector(3.2f, 3.2f, 1.4f), A.Brass, false);
			}
		}

		// 内部暗腔背板、正面框柱、上下横梁、四道隔板、顶内梁
		AddBox(A, Host, Body, FVector(-23.0f, 0.0f, 50.0f), FVector(1.3f, 84.0f, 76.0f), A.Cavity, false);
		// 前框柱/下横梁：扫描外壳启用时略加宽/加高，盖住正面门洞裁切边（门净空与位置不变）。
		const float OpeningFrameColY = bOpeningArtShell ? 42.0f : 41.5f;
		const float OpeningFrameColW = bOpeningArtShell ? 10.0f : 9.0f;
		const float OpeningFrameBottomZ = bOpeningArtShell ? 8.1f : 9.5f;
		const float OpeningFrameBottomH = bOpeningArtShell ? 10.2f : 5.0f;
		const float OpeningFrameBottomW = bOpeningArtShell ? 94.0f : 83.0f;
		AddBox(A, Host, Body, FVector(24.5f, OpeningFrameColY, 52.0f), FVector(5.0f, OpeningFrameColW, 82.0f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(24.5f, -OpeningFrameColY, 52.0f), FVector(5.0f, OpeningFrameColW, 82.0f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(24.5f, 0.0f, OpeningFrameBottomZ), FVector(5.0f, OpeningFrameBottomW, OpeningFrameBottomH), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(24.5f, 0.0f, 90.0f), FVector(5.0f, 83.0f, 5.0f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(-0.5f, 0.0f, 26.6f), FVector(45.0f, 84.0f, 2.4f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(-0.5f, 0.0f, 41.4f), FVector(45.0f, 84.0f, 2.4f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(-0.5f, 0.0f, 56.2f), FVector(45.0f, 84.0f, 2.4f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(-0.5f, 0.0f, 71.0f), FVector(45.0f, 84.0f, 2.4f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(-0.5f, 0.0f, 86.0f), FVector(45.0f, 84.0f, 2.6f), A.WoodMid, false);

		// 侧面横梁与黄铜铆钉
		for (int32 Sy = -1; Sy <= 1; Sy += 2)
		{
			AddBox(A, Host, Body, FVector(0.0f, static_cast<float>(Sy) * 47.9f, 52.0f), FVector(44.0f, 2.4f, 6.4f), A.WoodEdge, false);
			AddBox(A, Host, Body, FVector(18.0f, static_cast<float>(Sy) * 49.4f, 52.0f), FVector(3.6f, 1.1f, 3.6f), A.Brass, false);
			AddBox(A, Host, Body, FVector(-18.0f, static_cast<float>(Sy) * 49.4f, 52.0f), FVector(3.6f, 1.1f, 3.6f), A.Brass, false);
		}

		// 两侧肩带（Pivot 位于箱顶侧沿，Roll 向外松脱）
		for (int32 Side = 0; Side < 2; ++Side)
		{
			const float Sy = (Side == 0) ? 1.0f : -1.0f;
			USceneComponent* P = AddScene(Host, Body, FVector(-6.0f, Sy * 48.4f, 91.0f));
			S->StrapPivot[Side] = P;
			if (P)
			{
				AddBox(A, Host, P, FVector(0.0f, 0.0f, -37.0f), FVector(2.2f, 5.4f, 74.0f), A.Strap, false);
				AddBox(A, Host, P, FVector(0.0f, 0.0f, -2.0f), FVector(3.0f, 7.2f, 5.0f), A.Brass, false);
				AddBox(A, Host, P, FVector(0.0f, 0.0f, -71.0f), FVector(2.8f, 6.4f, 4.0f), A.Brass, false);
			}
		}

		// 五层方格：沙面、沙丘、漏口环、细沙流、下落沙粒
		for (int32 I = 0; I < NumLayers; ++I)
		{
			S->SandSurface[I] = AddBox(A, Host, Body, FVector(-3.0f, 0.0f, LayBaseZ[I] + 3.0f), FVector(38.0f, 71.0f, 6.0f), A.Sand, false);
			S->SandMound[I] = AddCone(A, Host, Body, FVector(7.0f, 0.0f, LayBaseZ[I] + 5.0f), 19.0f, 3.2f, A.SandBright, false);
			AddCylinder(A, Host, Body, FVector(10.0f, 0.0f, LayTopZ[I] - 0.55f), 3.4f, 1.6f, A.Brass, false);
			UStaticMeshComponent* Stream = AddCylinder(A, Host, Body, FVector(10.0f, 0.0f, LayBaseZ[I] + 6.0f), 0.7f, 6.0f, A.SandBright, false);
			S->SandStream[I] = Stream;
			if (Stream) Stream->SetVisibility(false);
			for (int32 J = 0; J < 2; ++J)
			{
				UStaticMeshComponent* Grain = AddSphere(A, Host, Body, FVector(10.0f, 0.0f, LayBaseZ[I] + 8.0f), 1.15f, A.SandBright, false);
				S->SandGrain[I * 2 + J] = Grain;
				if (Grain) Grain->SetVisibility(false);
			}
		}

		// 可翻开箱门（底部铰链，Pitch 负值向 +X 前下方翻开）
		USceneComponent* Door = AddScene(Host, Body, FVector(27.4f, 0.0f, 13.0f));
		S->DoorPivot = Door;
		if (Door)
		{
			AddBox(A, Host, Door, FVector(1.8f, 0.0f, 13.0f), FVector(3.6f, 76.0f, 23.8f), A.WoodLight, true);
			AddBox(A, Host, Door, FVector(1.8f, 0.0f, 38.0f), FVector(3.6f, 76.0f, 23.8f), A.WoodLight, true);
			AddBox(A, Host, Door, FVector(1.8f, 0.0f, 63.0f), FVector(3.6f, 76.0f, 23.8f), A.WoodLight, true);
			AddBox(A, Host, Door, FVector(4.0f, 26.0f, 38.0f), FVector(2.4f, 7.0f, 69.0f), A.WoodDark, false);
			AddBox(A, Host, Door, FVector(4.0f, -26.0f, 38.0f), FVector(2.4f, 7.0f, 69.0f), A.WoodDark, false);
			AddBox(A, Host, Door, FVector(2.4f, 25.0f, 0.5f), FVector(4.2f, 7.0f, 2.8f), A.Brass, false);
			AddBox(A, Host, Door, FVector(2.4f, -25.0f, 0.5f), FVector(4.2f, 7.0f, 2.8f), A.Brass, false);
			AddBox(A, Host, Door, FVector(4.0f, 0.0f, 64.5f), FVector(1.2f, 9.0f, 7.0f), A.WoodEdge, false);

			USceneComponent* Lock = AddScene(Host, Door, FVector(4.8f, 0.0f, 62.5f));
			S->LockPivot = Lock;
			if (Lock)
			{
				AddBox(A, Host, Lock, FVector(0.0f, 0.0f, 0.0f), FVector(2.6f, 17.0f, 4.2f), A.Brass, false);
				AddBox(A, Host, Lock, FVector(1.6f, 0.0f, -3.2f), FVector(2.4f, 4.2f, 4.6f), A.Brass, false);
			}
		}

		// 方位光带：第一次曙光（冷白，箱左后上方）/ 第二次侧后亮光（暖金，箱右后上方）。
		// 光带保持在箱顶以上并落到箱盖，近景侧上方机位下不会被箱体或玩家遮住；水平来向仍与真实世界朝向一致。
		{
			const FVector From(-105.0f, -112.0f, 150.0f);
			const FVector To(6.0f, -10.0f, 99.5f);
			const FVector D = To - From;
			const float Len = static_cast<float>(D.Size());
			const FRotator R = FRotationMatrix::MakeFromX(D.GetSafeNormal()).Rotator();
			UStaticMeshComponent* Ray = AddBox(A, Host, Root, (From + To) * 0.5, FVector(Len, 4.8f, 4.8f), A.DawnGlow, false, R);
			S->DawnRay = Ray;
			if (Ray) Ray->SetVisibility(false);
		}
		{
			const FVector From(-96.0f, 142.0f, 172.0f);
			const FVector To(10.0f, 12.0f, 99.5f);
			const FVector D = To - From;
			const float Len = static_cast<float>(D.Size());
			const FRotator R = FRotationMatrix::MakeFromX(D.GetSafeNormal()).Rotator();
			UStaticMeshComponent* Ray = AddBox(A, Host, Root, (From + To) * 0.5, FVector(Len, 5.6f, 5.6f), A.WarmGlow, false, R);
			S->SecondRay = Ray;
			if (Ray) Ray->SetVisibility(false);
		}

		// 箱沿旧方位刻痕（记下第一次曙光后显示，第二次亮光时保留）
		{
			// 扫描箱盖顶面约 99.6cm；启用扫描外壳时把方位刻痕抬到箱盖顶面，其余情况保持原 96.75cm。
			const float OpeningMarkZ = bOpeningArtShell ? 100.1f : 96.75f;
			UStaticMeshComponent* Mark = AddBox(A, Host, Root, FVector(20.0f, -32.0f, OpeningMarkZ), FVector(14.0f, 2.8f, 1.3f), A.MarkGlow, false);
			S->MarkMesh = Mark;
			if (Mark) Mark->SetVisibility(false);
		}

		// 单盏无阴影可移动点光：两次方位光共用，平时关闭
		UPointLightComponent* L = NewObject<UPointLightComponent>(Host);
		L->SetMobility(EComponentMobility::Movable);
		L->SetupAttachment(Root);
		L->RegisterComponent();
		L->SetRelativeLocation(FVector(-72.0f, -82.0f, 92.0f));
		L->SetCastShadows(false);
		L->SetAttenuationRadius(440.0f);
		L->SetLightColor(FLinearColor(0.70f, 0.86f, 1.0f));
		L->SetIntensity(0.0f);
		L->SetVisibility(false);
		S->Light = L;

		// 初始沙面（Progress=0，无细沙流）
		UpdateSandVisuals(*S, 0.0f, false, 0.0f, 0.0f, false);

		S->bBuilt = true;
		S->bNeedsTick = false;
		GStates.Add(Key, S);
		UE_LOG(LogThreeBody, Log, TEXT("[流沙木箱] 已在 A 周文王身旁生成：箱位 (%.0f, %.0f, %.0f)，朝向 %.1f°。"),
			S->BoxGroundCm.X, S->BoxGroundCm.Y, S->BoxGroundCm.Z, YawDeg);
	}

	inline bool IsBoxBuilt(const UWorld* World)
	{
		const FState* S = FindState(World);
		return S && S->bBuilt && S->Host.IsValid() && S->Host->GetWorld() == World;
	}

	inline bool IsDone(const UWorld* World)
	{
		const FState* S = FindState(World);
		return S && S->bDone;
	}

	inline float DistToBoxCm(const UWorld* World, const FVector& HeroLocCm)
	{
		const FState* S = FindState(World);
		if (!S || !S->bBuilt) return 1.0e9f;
		const double Dx = HeroLocCm.X - S->BoxGroundCm.X;
		const double Dy = HeroLocCm.Y - S->BoxGroundCm.Y;
		return static_cast<float>(FMath::Sqrt(Dx * Dx + Dy * Dy));
	}

	// ========================================================================
	// 开箱/观测近景相机（私有实现，不动 Character / PlayerController 布局）
	// 机位按木箱真实世界朝向（BoxYawDeg）落在箱体正面侧上方，并选在玩家另一侧；
	// 玩家仍可移动/转动视角（鼠标仅小幅偏转机位），移动、离开、传送或流程结束即平滑恢复原镜头。
	// ========================================================================
	inline bool ComputeBoxObsCameraPose(const FState& S, const FVector& HeroLoc, FVector& OutLoc, FRotator& OutRot)
	{
		if (!S.bBuilt) return false;
		const float YawRad = FMath::DegreesToRadians(S.BoxYawDeg);
		const FVector Fwd(FMath::Cos(YawRad), FMath::Sin(YawRad), 0.0f);
		const FVector Right(-Fwd.Y, Fwd.X, 0.0f);
		const FVector RelHero = HeroLoc - S.BoxGroundCm;
		const float HeroLocalY = static_cast<float>(FVector::DotProduct(RelHero, Right));
		const float Side = (HeroLocalY >= 0.0f) ? -1.0f : 1.0f;

		// 本地坐标（厘米，+X 为箱门正面，+Z 相对基座顶）：拉远到约 2.55m，完整容纳箱顶、底座与上下余量。
		const FVector LocalCam(204.0f, Side * 94.0f, 165.0f);
		const FVector LocalTarget(0.0f, 0.0f, 44.0f);
		OutLoc = S.BoxGroundCm + Fwd * LocalCam.X + Right * LocalCam.Y + FVector(0.0, 0.0, LocalCam.Z);
		const FVector Target = S.BoxGroundCm + Fwd * LocalTarget.X + Right * LocalTarget.Y + FVector(0.0, 0.0, LocalTarget.Z);

		// 防穿地：机位至少高出所在位置地形 42cm，再朝向箱体中心。
		const float GroundZ = ThreeBody::GroundZCm(static_cast<float>(OutLoc.X), static_cast<float>(OutLoc.Y));
		if (OutLoc.Z < GroundZ + 42.0f) OutLoc.Z = GroundZ + 42.0f;
		OutRot = (Target - OutLoc).Rotation();
		OutRot.Roll = 0.0f;
		return true;
	}

	inline ACameraActor* EnsureViewCamera(FState& S, UWorld* World, const FVector& Loc, const FRotator& Rot)
	{
		if (!World) return nullptr;
		ACameraActor* Cam = S.ViewCam.Get();
		if (Cam && Cam->GetWorld() == World) return Cam;
		FActorSpawnParameters CamParams;
		CamParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		Cam = World->SpawnActor<ACameraActor>(ACameraActor::StaticClass(), Loc, Rot, CamParams);
		if (!Cam) return nullptr;
		Cam->SetCanBeDamaged(false);
		Cam->SetActorTickEnabled(false);
		if (UCameraComponent* CamComp = Cam->GetCameraComponent())
		{
			CamComp->SetFieldOfView(48.0f);
			CamComp->SetConstraintAspectRatio(false);
		}
		S.ViewCam = Cam;
		return Cam;
	}

	inline void StartObsCamera(FState& S, UWorld* World)
	{
		if (!World || !S.bBuilt || S.bCamActive) return;
		APlayerController* PC = World->GetFirstPlayerController();
		AThreeBodyCharacter* Hero = PC ? Cast<AThreeBodyCharacter>(PC->GetPawn()) : nullptr;
		if (!PC || !Hero || Hero->IsFlying()) return;
		FVector Loc;
		FRotator Rot;
		if (!ComputeBoxObsCameraPose(S, Hero->GetActorLocation(), Loc, Rot)) return;
		ACameraActor* Cam = EnsureViewCamera(S, World, Loc, Rot);
		if (!Cam) return;
		Cam->SetActorLocationAndRotation(Loc, Rot, false, nullptr, ETeleportType::None);
		S.CamBaseLoc = Loc;
		S.CamBaseRot = Rot;
		S.CamEntryCtrlRot = PC->GetControlRotation();
		S.CamAnchorHeroLoc = Hero->GetActorLocation();
		S.bCamEnteredCrouched = Hero->IsCrouchActive();
		S.bCamActive = true;
		S.bCamHiddenHero = false;
		if (!Hero->IsHidden())
		{
			Hero->SetActorHiddenInGame(true);
			S.bCamHiddenHero = true;
		}
		PC->SetViewTargetWithBlend(Cam, 0.55f, VTBlend_Cubic, 2.0f, false);
		S.bNeedsTick = true;
	}

	inline void StopObsCamera(FState& S, UWorld* World, bool bBlend, bool bRestoreCtrl)
	{
		const bool bWasActive = S.bCamActive;
		S.bCamActive = false;
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (PC && Pawn && bWasActive)
		{
			if (bBlend) PC->SetViewTargetWithBlend(Pawn, 0.42f, VTBlend_Cubic, 2.0f, false);
			else PC->SetViewTarget(Pawn);
		}
		if (PC && bRestoreCtrl && bWasActive)
		{
			PC->SetControlRotation(S.CamEntryCtrlRot);
		}
		if (Pawn && S.bCamHiddenHero)
		{
			Pawn->SetActorHiddenInGame(false);
		}
		S.bCamHiddenHero = false;
	}

	inline void UpdateObsCamera(FState& S, UWorld* World, float Dt)
	{
		if (!S.bCamActive) return;
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		ACameraActor* Cam = S.ViewCam.Get();
		AThreeBodyCharacter* Hero = PC ? Cast<AThreeBodyCharacter>(PC->GetPawn()) : nullptr;
		if (!PC || !Hero || !Cam || Cam->GetWorld() != World)
		{
			StopObsCamera(S, World, false, true);
			return;
		}
		const FVector HeroLoc = Hero->GetActorLocation();
		const bool bMoved = FVector::DistSquared2D(HeroLoc, S.CamAnchorHeroLoc) > 16.0f * 16.0f
			|| Hero->GetVelocity().SizeSquared() > 40.0f * 40.0f;
		const bool bFar = DistToBoxCm(World, HeroLoc) > InteractRadiusCm + 85.0f;
		const bool bCrouchChanged = Hero->IsCrouchActive() != S.bCamEnteredCrouched;
		const bool bDoneSequence = S.Step >= 9 && !(S.bAnimating && S.AnimKind == 6);
		if (Hero->IsFlying() || bMoved || bFar || bCrouchChanged || bDoneSequence)
		{
			StopObsCamera(S, World, true, true);
			return;
		}

		// 玩家仍可用鼠标小幅转动：以进入时控制朝向为基准，偏转限幅 ±26° / ±12°。
		const FRotator Ctrl = PC->GetControlRotation();
		const float YawOff = FMath::Clamp(FMath::FindDeltaAngleDegrees(S.CamEntryCtrlRot.Yaw, Ctrl.Yaw), -26.0f, 26.0f);
		const float PitchOff = FMath::Clamp(FMath::FindDeltaAngleDegrees(S.CamEntryCtrlRot.Pitch, Ctrl.Pitch), -12.0f, 12.0f);
		FRotator R = S.CamBaseRot;
		R.Yaw += YawOff;
		R.Pitch = FMath::Clamp(R.Pitch + PitchOff, -68.0f, 5.0f);
		R.Roll = 0.0f;
		Cam->SetActorLocationAndRotation(S.CamBaseLoc, R, false, nullptr, ETeleportType::None);
	}

	inline void NotifyTeleport(UWorld* World)
	{
		FState* S = FindState(World);
		if (!S) return;
		StopObsCamera(*S, World, false, false);
		S->PressLock = 0.0f;
		S->bNeedsTick = S->bAnimating || S->LightPhase > 0 || S->SecondDelay > 0.0f || S->Cooldown > 0.0f;
	}

	inline FString GetObjectiveText(const UWorld* World)
	{
		const FState* S = FindState(World);
		if (!S || !S->bBuilt) return FString();
		if (S->bAnimating)
		{
			switch (S->AnimKind)
			{
			case 1: return TEXT("A 灰白曙光：正在卸下右肩带，木箱微微一沉…");
			case 2: return TEXT("A 灰白曙光：正在卸下另一边肩带，让木箱落稳…");
			case 3: return TEXT("A 灰白曙光：正在扳开正面的铜扣…");
			case 4: return TEXT("A 灰白曙光：正在掀开箱门，五层方格就要露出…");
			case 5: return TEXT("A 灰白曙光：观察五层流沙逐层漏下…");
			case 6: return TEXT("A 灰白曙光：重看五层流沙流动，旧方位刻痕仍在…");
			default: return TEXT("A 灰白曙光：稍候…");
			}
		}
		switch (S->Step)
		{
		case 0: return TEXT("A 灰白曙光：走近五层流沙木箱，按 E 细看并卸下右肩带。");
		case 1: return TEXT("A 灰白曙光：按 E 卸下另一边肩带，让木箱落稳。");
		case 2: return TEXT("A 灰白曙光：按 E 扳开木箱正面的铜扣。");
		case 3: return TEXT("A 灰白曙光：按 E 掀开箱门，露出五层方格。");
		case 4: return TEXT("A 灰白曙光：按 E 观察五层流沙逐层漏下。");
		case 5: return TEXT("A 灰白曙光：按 E 记下此刻第一次曙光的方向。");
		case 6:
			if (S->SecondDelay > 0.05f || (S->LightPhase == 2 && S->LightTime < 0.55f))
				return TEXT("A 灰白曙光：留意侧后方，亮光正移向木箱…");
			if (S->LightPhase == 2) return TEXT("A 灰白曙光：按 E 对照箱沿旧方位与侧后新亮光。");
			return TEXT("A 灰白曙光：按 E 再引出侧后亮光，对照旧方位。");
		case 7:
			return (S->Cooldown > 0.05f)
				? FString(TEXT("A 灰白曙光：先听周文王把这一句说完…"))
				: FString(TEXT("A 灰白曙光：听周文王与追随者谈五层流沙，按 E 续句。"));
		case 8:
			return (S->Cooldown > 0.05f)
				? FString(TEXT("A 灰白曙光：先听最后一句…"))
				: FString(TEXT("A 灰白曙光：按 E 回看日志里的旧曙光与新亮光。"));
		case 9: return TEXT("A 灰白曙光：五层流沙与两次光向已记入日志，可沿金线土路前往 B 枯树火场。");
		default: return FString();
		}
	}

	inline FString GetPrompt(const UWorld* World)
	{
		const FState* S = FindState(World);
		if (!S || !S->bBuilt) return FString();
		if (S->bAnimating)
		{
			switch (S->AnimKind)
			{
			case 1: return TEXT("正在卸下右肩带…");
			case 2: return TEXT("正在卸下另一边肩带，木箱落稳…");
			case 3: return TEXT("正在扳开铜扣…");
			case 4: return TEXT("正在掀开箱门…");
			case 5: return TEXT("五层流沙正逐层漏下…（可小幅转动视角，稍候再记曙光）");
			case 6: return TEXT("细沙正在流动…（可小幅转动视角）");
			default: return TEXT("稍候…");
			}
		}
		switch (S->Step)
		{
		case 0: return TEXT("细看木箱 · 卸下肩带（E）");
		case 1: return TEXT("卸下另一边肩带，让木箱落稳（E）");
		case 2: return TEXT("扳开箱门铜扣（E）");
		case 3: return TEXT("掀开箱门，露出五层方格（E）");
		case 4: return TEXT("观察五层流沙（E）");
		case 5: return TEXT("对准五层流沙，记下此刻曙光的方向（E）");
		case 6:
			if (S->SecondDelay > 0.05f || (S->LightPhase == 2 && S->LightTime < 0.55f))
				return TEXT("留意侧后方… 亮光正移向木箱");
			if (S->LightPhase == 2) return TEXT("对照箱沿旧方位与侧后新亮光（E）");
			return TEXT("再引出侧后亮光，对照旧方位（E）");
		case 7:
			return (S->Cooldown > 0.05f) ? TEXT("听同伴把话说完…") : TEXT("听周文王与追随者谈五层流沙（E）");
		case 8:
			return (S->Cooldown > 0.05f) ? TEXT("先听完最后一句…") : TEXT("回看日志里的旧曙光与新亮光（E）");
		case 9: return TEXT("重看五层流沙与旧方位记录（E）");
		default: return FString();
		}
	}

	inline FAction Press(UWorld* World)
	{
		FAction A;
		FState* S = FindState(World);
		if (!S || !S->bBuilt || !S->Host.IsValid() || S->Host->GetWorld() != World)
		{
			A.Toast = TEXT("木箱还在风里，稍候再看。");
			A.ToastSeconds = 1.4f;
			return A;
		}
		if (S->bAnimating)
		{
			switch (S->AnimKind)
			{
			case 1: A.Toast = TEXT("正在卸下右肩带，等木箱落下一截。"); A.ToastSeconds = 1.8f; break;
			case 2: A.Toast = TEXT("正在卸下另一边肩带，等木箱落稳。"); A.ToastSeconds = 1.8f; break;
			case 3: A.Toast = TEXT("正在扳开铜扣。"); A.ToastSeconds = 1.6f; break;
			case 4: A.Toast = TEXT("箱门正向外翻开…"); A.ToastSeconds = 1.8f; break;
			case 5: A.Toast = TEXT("细沙正逐层漏下，可小幅转动视角，稍候再记曙光。"); A.ToastSeconds = 2.4f; break;
			case 6: A.Toast = TEXT("细沙正在重流，可小幅转动视角。"); A.ToastSeconds = 2.0f; break;
			default: A.Toast = TEXT("稍候…"); A.ToastSeconds = 1.4f; break;
			}
			return A;
		}
		if (S->PressLock > 0.0f)
		{
			A.Toast = TEXT("先看清这一步，稍候再按 E。");
			A.ToastSeconds = 1.0f;
			return A;
		}

		S->PressLock = PressDebounceSeconds;
		S->bNeedsTick = true;
		// 卸带/开箱/观测/曙光/重看时平滑切到侧上方近景；若此前离开/移动已恢复，则再次进入。
		if (S->Step <= 6 || S->Step == 9) StartObsCamera(*S, World);
		switch (S->Step)
		{
		case 0:
			StartAnim(*S, 1, 0.55f, 1);
			A.Toast = TEXT("先卸下右边肩带：箱身微微一沉…"); A.ToastSeconds = 2.0f;
			break;
		case 1:
			StartAnim(*S, 2, 0.65f, 2);
			A.Toast = TEXT("再卸另一边肩带，让木箱稳稳落地…"); A.ToastSeconds = 2.0f;
			break;
		case 2:
			StartAnim(*S, 3, 0.45f, 3);
			A.Toast = TEXT("扳开箱门正面的铜扣…"); A.ToastSeconds = 2.0f;
			break;
		case 3:
			StartAnim(*S, 4, 0.95f, 4);
			A.Toast = TEXT("掀开箱门，露出五层方格…"); A.ToastSeconds = 2.4f;
			break;
		case 4:
			StartAnim(*S, 5, 2.8f, 5);
			A.Toast = TEXT("观察五层流沙：细沙正一层层漏下…（不锁输入，可小幅转动视角）"); A.ToastSeconds = 2.8f;
			break;
		case 5:
			S->Step = 6;
			S->LightPhase = 1;
			S->LightTime = 0.0f;
			S->SecondDelay = 1.55f;
			if (UStaticMeshComponent* Mark = S->MarkMesh.Get()) Mark->SetVisibility(true);
			A.Toast = TEXT("第一次曙光已记下：东方地平线。片刻后留意侧后方的亮光，再按 E 对照。"); A.ToastSeconds = 4.0f;
			A.Journal = TEXT("第一次曙光：方向记为东方地平线，木箱沿刻下一道记号（旧方位保留在日志里）。");
			break;
		case 6:
			if (S->SecondDelay > 0.05f || (S->LightPhase == 2 && S->LightTime < 0.55f))
			{
				A.Toast = TEXT("稍等，亮光正从侧后方移到木箱上…"); A.ToastSeconds = 1.6f;
			}
			else if (S->LightPhase == 2 && S->LightTime >= 0.55f)
			{
				S->Step = 7;
				S->DialogIndex = 0;
				S->Cooldown = 0.35f;
				A.Toast = TEXT("两次光向已对照：旧曙光在东方，新亮光却从侧后方照来。听听同伴怎么说（E）。"); A.ToastSeconds = 4.2f;
				A.Journal = TEXT("第二次亮光从侧后方（木箱右后）照到箱上：与先前记下的东方曙光方向不同。光源会换向，不能把太阳当做方位。");
			}
			else
			{
				S->LightPhase = 2;
				S->LightTime = 0.0f;
				A.Toast = TEXT("侧后方的亮光再次照到木箱上——留意它和箱沿旧刻痕的方向差别。"); A.ToastSeconds = 3.4f;
			}
			break;
		case 7:
			if (S->Cooldown > 0.05f)
			{
				A.Toast = TEXT("先看箱沿那道旧刻痕，听同伴把话说完…"); A.ToastSeconds = 1.4f;
			}
			else
			{
				static const TCHAR* Lines[4] = {
					TEXT("追随者：『光刚才还在东边，转眼就从侧后方压过来……这地方的天，靠不住。』"),
					TEXT("周文王：『所以不能把太阳当作方位。箱沿那道旧刻痕，记的是第一次曙光，不是永远。』"),
					TEXT("追随者：『那五层流沙呢？太阳靠不住时，就靠它计时？』"),
					TEXT("周文王：『细沙逐层漏过五格，翻箱一次八小时，三次为一天。先把旧方位和新亮光记进日志，再谈朝歌。』")
				};
				const int32 LineIdx = FMath::Clamp(S->DialogIndex, 0, 3);
				A.Toast = Lines[LineIdx];
				A.ToastSeconds = 4.8f;
				A.Journal = Lines[LineIdx];
				S->DialogIndex++;
				S->Cooldown = 0.32f;
				if (S->DialogIndex >= 4)
				{
					S->Step = 8;
				}
			}
			break;
		case 8:
			if (S->Cooldown > 0.05f)
			{
				A.Toast = TEXT("先听完最后一句，再回看日志…"); A.ToastSeconds = 1.4f;
				break;
			}
			S->Step = 9;
			S->bDone = true;
			A.Toast = TEXT("日志已记下：按 M 打开舆图可回看最新履迹；靠近木箱按 E 还可重看五层流沙。"); A.ToastSeconds = 4.8f;
			A.Journal = TEXT("日志回看：第一次曙光=东方地平线；第二次亮光=侧后方（木箱右后）；五层流沙每翻一次八小时，三次为一天。");
			break;
		case 9:
			StartAnim(*S, 6, 2.4f, 9);
			A.Toast = TEXT("重看五层流沙：细沙再次滑落，旧方位的刻痕仍在。"); A.ToastSeconds = 2.6f;
			break;
		default:
			break;
		}
		return A;
	}

	/** 每帧轻量更新：仅在动画 / 冷却 / 亮光 / 重看期间执行，空闲时首行即返回。 */
	inline void TickWorld(UWorld* World, float DeltaSeconds, FTickEvents& Out)
	{
		FState* S = FindState(World);
		if (!S || !S->bBuilt || !S->bNeedsTick) return;
		if (!S->Host.IsValid() || S->Host->GetWorld() != World)
		{
			S->bNeedsTick = false;
			return;
		}
		const float Dt = FMath::Clamp(DeltaSeconds, 0.0f, 0.1f);
		S->Clock += Dt;
		if (S->Cooldown > 0.0f) S->Cooldown = FMath::Max(0.0f, S->Cooldown - Dt);
		if (S->PressLock > 0.0f) S->PressLock = FMath::Max(0.0f, S->PressLock - Dt);
		if (S->bCamActive) UpdateObsCamera(*S, World, Dt);

		// 1) 步骤动画与节奏
		if (S->bAnimating)
		{
			S->AnimTime += Dt;
			const float Alpha = FMath::Clamp(S->AnimTime / FMath::Max(0.01f, S->AnimDuration), 0.0f, 1.0f);
			if (S->AnimKind == 6)
			{
				// 重看流沙：沙面在最终比例附近轻缓冲，首尾为零，不瞬切。
				const float Wobble = FMath::Sin(Alpha * PI) * FMath::Sin(Alpha * PI * 4.0f) * 0.022f;
				UpdateSandVisuals(*S, 1.0f, true, Wobble, S->Clock, true);
			}
			else
			{
				ApplyAnimFrame(*S, S->AnimKind, Alpha, S->Clock);
			}

			if (Alpha >= 1.0f)
			{
				const int32 DoneKind = S->AnimKind;
				S->bAnimating = false;
				S->AnimKind = 0;
				S->AnimTime = 0.0f;
				S->AnimDuration = 0.0f;
				if (DoneKind == 5)
				{
					S->SandProgress = 1.0f;
					UpdateSandVisuals(*S, 1.0f, false, 0.0f, S->Clock, false);
				}
				else if (DoneKind == 6)
				{
					UpdateSandVisuals(*S, 1.0f, false, 0.0f, S->Clock, false);
					StopObsCamera(*S, World, true, true);
				}
				else
				{
					ApplyAnimFrame(*S, DoneKind, 1.0f, S->Clock);
				}
				S->Step = S->AnimTargetStep;
				switch (DoneKind)
				{
				case 1:
					Out.Toast = TEXT("右肩带松下，木箱落下一截。按 E 卸下另一边肩带。"); Out.ToastSeconds = 2.8f;
					break;
				case 2:
					Out.Toast = TEXT("木箱已落稳在冻土上。按 E 扳开正面的铜扣。"); Out.ToastSeconds = 2.8f;
					break;
				case 3:
					Out.Toast = TEXT("铜扣已开。按 E 掀开箱门，看五层方格。"); Out.ToastSeconds = 2.8f;
					break;
				case 4:
					Out.Toast = TEXT("箱门打开：五层方格露了出来。按 E 观察五层流沙。"); Out.ToastSeconds = 3.2f;
					Out.Journal = TEXT("木箱打开：半人高的箱身里排列着五层方格，细沙积在每一格里。");
					break;
				case 5:
					Out.Toast = TEXT("五层流沙已看清：细沙逐层漏下。按 E 记下此刻曙光的方向。"); Out.ToastSeconds = 3.8f;
					Out.Journal = TEXT("五层沙漏：细沙逐层漏过五格；每翻一次八小时，三次为一天。");
					break;
				case 6:
					Out.Toast = TEXT("重看完毕：旧曙光=东方；第二次亮光自侧后方。按 M 舆图可回看日志。"); Out.ToastSeconds = 3.8f;
					break;
				default:
					break;
				}
			}
		}

		// 2) 记下第一次曙光后延时引出侧后方亮光（合理的过渡间隔）
		if (S->Step == 6 && S->SecondDelay > 0.0f)
		{
			S->SecondDelay -= Dt;
			if (S->SecondDelay <= 0.0f)
			{
				S->SecondDelay = 0.0f;
				S->LightPhase = 2;
				S->LightTime = 0.0f;
			}
		}

		// 3) 方位亮光包络：冷白曙光 1.55s，暖金侧后亮光 4.5s；平时灯灭、光带隐藏。
		float Env = 0.0f;
		if (S->LightPhase > 0)
		{
			S->LightTime += Dt;
			if (S->LightPhase == 1)
			{
				Env = Envelope(S->LightTime, 0.35f, 0.70f, 0.50f);
				if (S->LightTime >= 1.55f)
				{
					S->LightPhase = 0;
					Env = 0.0f;
				}
			}
			else if (S->LightPhase == 2)
			{
				Env = Envelope(S->LightTime, 0.70f, 2.60f, 1.20f);
				if (S->LightTime >= 4.50f)
				{
					S->LightPhase = 0;
					Env = 0.0f;
				}
			}
		}

		if (S->LightPhase != S->AppliedLightPhase || Env > 0.0f)
		{
			UPointLightComponent* L = S->Light.Get();
			if (S->LightPhase != S->AppliedLightPhase)
			{
				if (L)
				{
					if (S->LightPhase == 1)
					{
						L->SetLightColor(FLinearColor(0.70f, 0.86f, 1.0f));
						L->SetRelativeLocation(FVector(-72.0f, -82.0f, 118.0f));
						L->SetAttenuationRadius(460.0f);
					}
					else if (S->LightPhase == 2)
					{
						L->SetLightColor(FLinearColor(1.0f, 0.62f, 0.22f));
						L->SetRelativeLocation(FVector(-58.0f, 112.0f, 134.0f));
						L->SetAttenuationRadius(500.0f);
					}
				}
				S->AppliedLightPhase = S->LightPhase;
			}
			const float Peak = (S->AppliedLightPhase == 1) ? 2200.0f : ((S->AppliedLightPhase == 2) ? 3000.0f : 0.0f);
			if (L)
			{
				L->SetIntensity(Peak * Env);
				L->SetVisibility(Env > 0.002f && S->AppliedLightPhase != 0);
			}
			if (UStaticMeshComponent* D = S->DawnRay.Get())
			{
				D->SetVisibility(S->AppliedLightPhase == 1 && Env > 0.01f);
			}
			if (UStaticMeshComponent* W = S->SecondRay.Get())
			{
				W->SetVisibility(S->AppliedLightPhase == 2 && Env > 0.01f);
			}
		}

		S->bNeedsTick = S->bAnimating || S->LightPhase > 0 || S->SecondDelay > 0.0f || S->Cooldown > 0.0f
			|| S->PressLock > 0.0f || S->bCamActive;
	}
}
