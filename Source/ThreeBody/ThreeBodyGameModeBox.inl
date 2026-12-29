#pragma once

// A–B 开场 · 五层流沙木箱私有实现（只被 ThreeBodyGameMode.cpp 包含，不新增 UCLASS / 反射类型）。
// 表现：Blender 木构、铜箍、砂堆与少量流动砂粒；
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
#include "Components/SpotLightComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ObjectKey.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyMath.h"

// AdventureNext：仅新增私有玩法规则 inl（无反射类型/无新全局静态析构），状态随下方 FState 一起创建与清理。
#include "ThreeBodyAdventureNext.inl"

namespace ThreeBodyBoxObs
{
	constexpr int32 NumLayers = 5;
	constexpr float InteractRadiusCm = 205.0f;
	// 复用 EThreeBodyInteract::TalkWenwang，用特殊 Index 与原有周文王对话/同行区分（不改头文件枚举）。
	constexpr int32 BoxInteractIndex = 9001;

	constexpr float LayBaseZ[NumLayers] = { 13.0f, 27.8f, 42.6f, 57.4f, 72.2f };
	constexpr float LayTopZ[NumLayers] = { 25.4f, 40.2f, 55.0f, 69.8f, 84.6f };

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
		TWeakObjectPtr<UStaticMeshComponent> Stand;
		TWeakObjectPtr<USceneComponent> Carrier;
		int32 PlacementKey = INDEX_NONE;
		bool bAtCamp = true;
		TWeakObjectPtr<USceneComponent> DoorPivot;
		TWeakObjectPtr<USceneComponent> LockPivot;
		TWeakObjectPtr<USceneComponent> StrapPivot[2];

		TWeakObjectPtr<UStaticMeshComponent> SandSurface[NumLayers];
		TWeakObjectPtr<UStaticMeshComponent> SandStream[NumLayers];
		TWeakObjectPtr<UStaticMeshComponent> SandGrain[NumLayers * 2];

		TWeakObjectPtr<UStaticMeshComponent> MarkMesh;
		TWeakObjectPtr<USpotLightComponent> Light, Bounce;

		FVector BoxGroundCm = FVector::ZeroVector;
		float BoxYawDeg = 0.0f;
		bool bBuilt = false;
		bool bNeedsTick = false;

		int32 Step = 2;          // 0 卸带前 → 1 右带松 → 2 落稳 → 3 铜扣开 → 4 门开 → 5 流沙看完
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
		UStaticMesh* SandBed = nullptr;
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
	};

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

	// BoxVisuals sends one compact packet in the timeline reply. Loading a saved
	// pose uses the same transform executor without advancing a live session.
	inline bool ApplyVisualPacket(FState& S, const FString& Packet, int32 Phase, bool bTimeline)
	{
		constexpr int32 Header = 22, Stride = 14, Capacity = Header + NumLayers * Stride;
		TArray<FString> Parts;
		const int32 Count = Packet.ParseIntoArray(Parts, TEXT(","), false);
		if (Count != Header && Count != Capacity) return false;
		float V[Capacity]{};
		for (int32 I = 0; I < Count; ++I)
			if (!LexTryParseString(V[I], *Parts[I]) || !FMath::IsFinite(V[I])) return false;
		if (V[0] < 0 || V[0] > 63 || V[9] < 0 || V[9] > 63 || V[10] < 0 ||
			V[18] < 0 || V[19] < 0 || V[19] > 6 || V[20] < 0 || V[20] > 60) return false;
		const int32 Mask = static_cast<int32>(V[0]);
		const int32 Lights = static_cast<int32>(V[9]);
		if (Count != ((Mask & 16) ? Capacity : Header)) return false;
		if (Mask & 1)
		{
			if (USceneComponent* Body = S.BodyRoot.Get())
			{
				Body->SetRelativeLocation(FVector(0,0,V[1]));
				Body->SetRelativeRotation(FRotator(V[2],0,V[3]));
			}
		}
		if (Mask & 2)
		{
			if (USceneComponent* R = S.StrapPivot[0].Get()) R->SetRelativeRotation(FRotator(0,0,V[4]));
			if (USceneComponent* L = S.StrapPivot[1].Get()) L->SetRelativeRotation(FRotator(0,0,V[5]));
		}
		if (Mask & 4)
		{
			if (USceneComponent* Lock = S.LockPivot.Get())
			{
				Lock->SetRelativeLocation(FVector(V[6],0,62.5));
				Lock->SetRelativeRotation(FRotator(0,0,V[7]));
			}
		}
		if (Mask & 8)
			if (USceneComponent* Door = S.DoorPivot.Get()) Door->SetRelativeRotation(FRotator(V[8],0,0));
		if (Mask & 16)
		{
			const bool bFlowing = (Mask & 32) != 0;
			for (int32 I = 0; I < NumLayers; ++I)
			{
				const float* Row = V + Header + I * Stride;
				if (UStaticMeshComponent* Surf = S.SandSurface[I].Get())
				{
					Surf->SetRelativeLocation(FVector(-1,0,Row[0]));
					Surf->SetRelativeScale3D(FVector(.43,.76,Row[1]));
				}
				if (UStaticMeshComponent* Stream = S.SandStream[I].Get())
				{
					Stream->SetVisibility(bFlowing);
					if (bFlowing)
					{
						Stream->SetRelativeLocation(FVector(10,0,Row[3]));
						Stream->SetRelativeScale3D(FVector(Row[4],Row[4],Row[5]));
					}
				}
				for (int32 J = 0; J < 2; ++J)
				{
					UStaticMeshComponent* Grain = S.SandGrain[I * 2 + J].Get();
					if (!Grain) continue;
					Grain->SetVisibility(bFlowing);
					if (!bFlowing) continue;
					const float* G = Row + 6 + J * 4;
					Grain->SetRelativeLocation(FVector(G[0],G[1],G[2]));
					Grain->SetRelativeScale3D(FVector(G[3],G[3],G[3]*1.25f));
				}
			}
		}
		if (!bTimeline) return true;
		S.Clock = V[18];
		S.AnimKind = static_cast<int32>(V[19]);
		S.bAnimating = S.AnimKind != 0;
		S.AnimDuration = V[20];
		if (V[21] >= 0) S.SandProgress = V[21];
		if (Lights & 8)
			if (UStaticMeshComponent* Mark = S.MarkMesh.Get()) Mark->SetVisibility(true);
		if (Lights & 32)
		{
			if (USpotLightComponent* L = S.Light.Get())
			{
				if (Lights & 16)
				{
					L->SetLightColor(FLinearColor(V[11],V[12],V[13]));
					const FVector Source(V[14],V[15],V[16]);
					L->SetRelativeLocationAndRotation(Source,(FVector(0,0,76)-Source).Rotation());
					L->SetAttenuationRadius(V[17]);
				}
				L->SetIntensity(V[10]);
				L->SetVisibility((Lights & 1) != 0);
			}
			S.AppliedLightPhase = Phase;
		}
		return true;
	}

	inline void ApplyAnimFrame(FState& S, int32 Kind, float Alpha, float Clock)
	{
		auto Request = MakeShared<FJsonObject>();
		Request->SetNumberField(TEXT("pose"), Kind);
		Request->SetNumberField(TEXT("alpha"), Alpha);
		Request->SetNumberField(TEXT("clock"), Clock);
		FString Reply;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("boxtimeline"),Request,Reply)
			|| !ApplyVisualPacket(S,Reply,0,false))
			UE_LOG(LogThreeBody, Warning, TEXT("[Box] managed pose unavailable (%d)"), Kind);
	}

	inline void StartAnim(FState& S, int32 Kind, float Duration, int32 TargetStep)
	{
		S.bAnimating = true;
		S.AnimKind = Kind;
		S.AnimTime = 0.0f;
		S.AnimDuration = Duration;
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
		A.Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Chaoge/SurfaceNext/Meshes/SM_Joinery"));
		A.Cylinder = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Chaoge/SurfaceNext/Meshes/SM_Ferrule"));
		A.Sphere = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
		A.SandBed = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Chaoge/SurfaceNext/Meshes/SM_HourglassBed"));
		A.BaseMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
		if (!A.Cube || !A.Cylinder || !A.Sphere || !A.SandBed || !A.BaseMat)
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[流沙木箱] 木箱组件或基础材质缺失，跳过生成。"));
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

		auto Surface=[&](const TCHAR* Path)->UMaterialInterface*
		{
			if (auto* Mat=LoadObject<UMaterialInterface>(nullptr,Path)) return Mat;
			return A.BaseMat;
		};
		auto* Wood=Surface(TEXT("/Game/Chaoge/PendulumArt/Materials/M_PendulumWood"));
		auto* Iron=Surface(TEXT("/Game/Chaoge/PendulumArt/Materials/M_PendulumIron"));
		auto* Bronze=Surface(TEXT("/Game/Chaoge/PalaceArt/Materials/M_Palace_Bronze"));
		auto* Leather=Surface(TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ValleyDarkHide"));
		A.WoodLight = MakeMat(Host, Wood, 0x9E7044);
		A.WoodMid = MakeMat(Host, Wood, 0x7A5532);
		A.WoodDark = MakeMat(Host, Leather, 0x503521);
		A.WoodEdge = MakeMat(Host, Iron, 0x3C291B);
		A.Brass = MakeMat(Host, Bronze, 0xC4974F);
		A.Cavity = MakeMat(Host, A.BaseMat, 0x1C1410);
		auto* SandMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Chaoge/SurfaceNext/Materials/M_HourglassSand"));
		A.Sand = MakeMat(Host, SandMat ? SandMat : A.BaseMat, 0xC39B5C);
		A.SandBright = MakeMat(Host, A.BaseMat, 0xF3D999);
		A.Strap = MakeMat(Host, Leather, 0x4A2F1D);
		A.Base = MakeMat(Host, Wood, 0x3F342A);

		// 基座（Root 子级，不随箱体落稳动画移动）
		S->Stand = AddBox(A, Host, Root, FVector(0.0f, 0.0f, -BaseH * 0.75f), FVector(66.0f, 108.0f, BaseH * 1.5f), A.Base, true);

		// 接续 CG，箱脚已经落稳。
		Root->SetWorldScale3D(FVector(0.64,0.64,0.78));
		USceneComponent* Body = AddScene(Host, Root, FVector::ZeroVector, FRotator::ZeroRotator);
		S->BodyRoot = Body;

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
		AddBox(A, Host, Body, FVector(0.0f, 0.0f, 93.5f), FVector(58.0f, 98.0f, 5.0f), A.WoodDark, true);

		// 顶板包带与黄铜角钉
		for (int32 Sy = -1; Sy <= 1; Sy += 2)
		{
			AddBox(A, Host, Body, FVector(0.0f, static_cast<float>(Sy) * 24.0f, 96.6f), FVector(57.0f, 6.5f, 2.2f), A.WoodEdge, false);
			AddBox(A, Host, Body, FVector(24.0f, static_cast<float>(Sy) * 43.0f, 96.8f), FVector(3.2f, 3.2f, 1.4f), A.Brass, false);
			AddBox(A, Host, Body, FVector(-24.0f, static_cast<float>(Sy) * 43.0f, 96.8f), FVector(3.2f, 3.2f, 1.4f), A.Brass, false);
		}

		// 内部暗腔背板、正面框柱、上下横梁、四道隔板、顶内梁
		AddBox(A, Host, Body, FVector(-23.0f, 0.0f, 50.0f), FVector(1.3f, 84.0f, 76.0f), A.Cavity, false);
		AddBox(A, Host, Body, FVector(24.5f, 41.5f, 52.0f), FVector(5.0f, 9.0f, 82.0f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(24.5f, -41.5f, 52.0f), FVector(5.0f, 9.0f, 82.0f), A.WoodLight, false);
		AddBox(A, Host, Body, FVector(24.5f, 0.0f, 9.5f), FVector(5.0f, 83.0f, 5.0f), A.WoodLight, false);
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

		// 卸下的皮带贴在箱背，不再从箱侧悬挂。
		for (float Y : {-24.f,24.f})
			AddBox(A, Host, Body, FVector(-27.4f,Y,52.f), FVector(1.2f,5.4f,79.f), A.Strap, false);

		// 五层方格：沙面、沙丘、漏口环、细沙流、下落沙粒
		for (int32 I = 0; I < NumLayers; ++I)
		{
			S->SandSurface[I] = AddMeshComp(Host, A.SandBed, Body, FVector(-1,0,LayBaseZ[I]+3),
				FRotator::ZeroRotator, FVector(.43,.76,.06), A.Sand, true);
			// Retaining lip at the open face of each tray.
			AddBox(A,Host,Body,FVector(21.2,0,LayBaseZ[I]+1.25),FVector(1.5,76,2.6),A.WoodDark,true);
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

		// 箱沿旧方位刻痕（记下第一次曙光后显示，第二次亮光时保留）
		{
			UStaticMeshComponent* Mark = AddBox(A, Host, Root, FVector(20.0f, -32.0f, 96.10f), FVector(12.0f, 0.65f, 0.35f), A.Brass, true);
			S->MarkMesh = Mark;
			if (Mark) Mark->SetVisibility(false);
		}

		// 共用局部投影灯，避免改变全局天光
		USpotLightComponent* L = NewObject<USpotLightComponent>(Host);
		L->SetMobility(EComponentMobility::Movable);
		L->SetupAttachment(Root);
		L->RegisterComponent();
		L->SetRelativeLocation(FVector(-72.0f, -82.0f, 92.0f));
		L->SetCastShadows(true);
		L->SetInnerConeAngle(17.f);
		L->SetOuterConeAngle(36.f);
		L->SetSourceRadius(7.f);
		L->SetVolumetricScatteringIntensity(0.65f);
		L->SetAttenuationRadius(440.0f);
		L->SetLightColor(FLinearColor(0.70f, 0.86f, 1.0f));
		L->SetIntensity(0.0f);
		L->SetVisibility(false);
		S->Light = L;

		// Soft reflected sky at the observation angle. Keep the two directional cues dominant.
		auto* Fill = NewObject<USpotLightComponent>(Host);
		Fill->SetMobility(EComponentMobility::Movable);
		Fill->SetupAttachment(Root);
		Fill->SetVisibility(false);
		Fill->SetCastShadows(false);
		Fill->SetInnerConeAngle(24.f);
		Fill->SetOuterConeAngle(43.f);
		Fill->SetAttenuationRadius(235.f);
		Fill->SetSourceRadius(38.f);
		Fill->SetVolumetricScatteringIntensity(0.f);
		Fill->SetLightColor(FLinearColor(.86f,.91f,1.f));
		Fill->SetIntensity(540.f);
		Fill->RegisterComponent();
		S->Bounce = Fill;

		// 初始沙面（Progress=0，无细沙流）
		ApplyAnimFrame(*S, 0, 0.f, 0.f);
		ApplyAnimFrame(*S, 3, 0.f, 0.f);

		S->bBuilt = true;
		S->bNeedsTick = false;
		GStates.Add(Key, S);
		UE_LOG(LogThreeBody, Log, TEXT("[流沙木箱] 已在 A 周文王身旁生成：箱位 (%.0f, %.0f, %.0f)，朝向 %.1f°。"),
			S->BoxGroundCm.X, S->BoxGroundCm.Y, S->BoxGroundCm.Z, YawDeg);
	}

	inline void SyncPlacement(UWorld* World,AActor* Director,bool bFollowing)
	{
		FState* S=FindState(World);
		if (!S || !S->Root.IsValid() || !Director) return;
		auto* Root=S->Root.Get();
		const int32 Key=int32(S->bDone) | (int32(bFollowing)<<1) | (int32(S->Adv.bBoxOnShelf)<<2);
		if (S->PlacementKey==Key && (S->bAtCamp || S->Adv.bBoxOnShelf ||
			(S->Carrier.IsValid() && Root->GetAttachParent()==S->Carrier.Get()))) return;
		auto Request=MakeShared<FJsonObject>();
		Request->SetBoolField(TEXT("placement"),true);
		Request->SetBoolField(TEXT("done"),S->bDone);
		Request->SetBoolField(TEXT("following"),bFollowing);
		Request->SetBoolField(TEXT("shelf"),S->Adv.bBoxOnShelf);
		FString Site;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("boxStep"),Request,Site)) return;
		if (Site==TEXT("back"))
		{
			auto Mounts=Director->GetComponentsByTag(USceneComponent::StaticClass(),TEXT("TB.SandClockPivot"));
			if (Mounts.IsEmpty()) return;
			auto* Mount=CastChecked<USceneComponent>(Mounts.Last());
			if (!Root->AttachToComponent(Mount,FAttachmentTransformRules::KeepWorldTransform)) return;
			Root->SetRelativeLocationAndRotation(FVector(-15,0,-62),FRotator(0,180,0));
			S->Carrier=Mount;
		}
		else if (Site==TEXT("camp") || Site==TEXT("shelf"))
		{
			Root->DetachFromComponent(FDetachmentTransformRules::KeepWorldTransform);
			S->Carrier.Reset();
			Root->SetWorldLocationAndRotation(Site==TEXT("camp") ? S->BoxGroundCm : S->Adv.Config.LakeShelfCm,
				FRotator(0,S->BoxYawDeg,0));
		}
		else return;
		S->PlacementKey=Key;
		S->bAtCamp=Site==TEXT("camp");
		if (auto* Stand=S->Stand.Get()) Stand->SetVisibility(S->bAtCamp);
		if (!S->bAtCamp)
		{
			ApplyAnimFrame(*S,4,0,S->Clock);
			ApplyAnimFrame(*S,3,0,S->Clock);
			if (auto* Mark=S->MarkMesh.Get()) Mark->SetVisibility(false);
			if (auto* L=S->Light.Get()) L->SetVisibility(false);
		}
		UE_LOG(LogThreeBody,Log,TEXT("[SandClock] site=%s step=%d"),*Site,S->Step);
	}

	inline bool IsBoxBuilt(const UWorld* World)
	{
		const FState* S = FindState(World);
		return S && S->bBuilt && S->bAtCamp && S->Host.IsValid() && S->Host->GetWorld() == World;
	}

	inline bool IsDone(const UWorld* World)
	{
		const FState* S = FindState(World);
		return S && S->bDone;
	}

	inline float DistToBoxCm(const UWorld* World, const FVector& HeroLocCm)
	{
		const FState* S = FindState(World);
		if (!S || !S->bBuilt || !S->bAtCamp) return 1.0e9f;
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
		const FVector LocalCam(154.0f, Side * 69.0f, 125.0f);
		const FVector LocalTarget(0.0f, 0.0f, 36.0f);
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
		if (auto* Fill = S.Bounce.Get())
		{
			const FVector View = Fill->GetAttachParent()->GetComponentTransform().InverseTransformPosition(Loc);
			const FVector From(95.,View.Y < 0 ? -95. : 95.,92.);
			Fill->SetRelativeLocationAndRotation(From,(FVector(8,0,52)-From).Rotation());
			Fill->SetVisibility(true);
		}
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
		if (auto* Fill = S.Bounce.Get()) Fill->SetVisibility(false);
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
		const FRotator Ctrl = PC->GetControlRotation();
		auto Request = MakeShared<FJsonObject>();
		Request->SetBoolField(TEXT("camera"),true);
		Request->SetNumberField(TEXT("step"),S.Step);
		Request->SetNumberField(TEXT("anim"),S.bAnimating ? S.AnimKind : 0);
		Request->SetBoolField(TEXT("flying"),Hero->IsFlying());
		Request->SetNumberField(TEXT("travel2"),FVector::DistSquared2D(HeroLoc,S.CamAnchorHeroLoc));
		Request->SetNumberField(TEXT("speed2"),Hero->GetVelocity().SizeSquared());
		Request->SetNumberField(TEXT("distance"),DistToBoxCm(World, HeroLoc));
		Request->SetNumberField(TEXT("radius"),InteractRadiusCm);
		Request->SetBoolField(TEXT("crouched"),Hero->IsCrouchActive());
		Request->SetBoolField(TEXT("entryCrouched"),S.bCamEnteredCrouched);
		Request->SetNumberField(TEXT("ctrlYaw"),Ctrl.Yaw);
		Request->SetNumberField(TEXT("ctrlPitch"),Ctrl.Pitch);
		Request->SetNumberField(TEXT("baseYaw"),S.CamBaseRot.Yaw);
		Request->SetNumberField(TEXT("basePitch"),S.CamBaseRot.Pitch);
		Request->SetNumberField(TEXT("entryYaw"),S.CamEntryCtrlRot.Yaw);
		Request->SetNumberField(TEXT("entryPitch"),S.CamEntryCtrlRot.Pitch);
		FString Reply;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("boxtimeline"),Request,Reply) || Reply==TEXT("leave"))
		{
			StopObsCamera(S, World, true, true);
			return;
		}
		if (!Reply.StartsWith(TEXT("hold|"))) return;
		TArray<FString> Rotation;
		Reply.ParseIntoArray(Rotation,TEXT("|"),false);
		float FinalYaw=0.f,FinalPitch=0.f;
		if (Rotation.Num()!=3 || !LexTryParseString(FinalYaw,*Rotation[1]) || !FMath::IsFinite(FinalYaw)
			|| !LexTryParseString(FinalPitch,*Rotation[2]) || !FMath::IsFinite(FinalPitch)) return;
		FRotator R = S.CamBaseRot;
		R.Yaw = FinalYaw;
		R.Pitch = FinalPitch;
		R.Roll = 0.0f;
		Cam->SetActorLocationAndRotation(S.CamBaseLoc, R, false, nullptr, ETeleportType::None);
	}

	inline void NotifyTeleport(UWorld* World)
	{
		FState* S = FindState(World);
		if (!S) return;
		StopObsCamera(*S, World, false, false);
		S->PressLock = 0.0f;
		if (!S->Adv.Checkpoint.Session.IsEmpty())
		{
			auto Request=MakeShared<FJsonObject>();
			Request->SetStringField(TEXT("session"),S->Adv.Checkpoint.Session);
			FString Response;
			FThreeBodyFireRulesBridge::QueryGameplay(TEXT("releaseBox"),Request,Response);
		}
		S->bNeedsTick = true; // Re-evaluate after the teleport on the next world tick.
	}

	inline void BindBoxSession(const FState& S,const TSharedRef<FJsonObject>& Input)
	{
		Input->SetStringField(TEXT("session"),S.Adv.Checkpoint.Session);
		Input->SetNumberField(TEXT("step"),S.Step);
		Input->SetNumberField(TEXT("line"),S.DialogIndex);
		Input->SetNumberField(TEXT("anim"),S.bAnimating ? S.AnimKind : 0);
		Input->SetNumberField(TEXT("elapsed"),S.AnimTime);
		Input->SetNumberField(TEXT("duration"),S.AnimDuration);
		Input->SetNumberField(TEXT("target"),S.AnimTargetStep);
		Input->SetNumberField(TEXT("phase"),S.LightPhase);
		Input->SetNumberField(TEXT("time"),S.LightTime);
		Input->SetNumberField(TEXT("delay"),S.SecondDelay);
		Input->SetNumberField(TEXT("cooldown"),S.Cooldown);
		Input->SetNumberField(TEXT("lockTime"),S.PressLock);
	}

	inline bool BoxRequest(const FState& S, bool bPress, FString& Out)
	{
		auto Request = MakeShared<FJsonObject>();
		BindBoxSession(S,Request);
		Request->SetBoolField(TEXT("locked"), S.PressLock > 0.f);
		Request->SetBoolField(TEXT("press"), bPress);
		return FThreeBodyFireRulesBridge::QueryGameplay(TEXT("boxStep"), Request, Out);
	}

	inline FString BoxLabel(const UWorld* World, bool bPrompt)
	{
		const FState* S = FindState(World);
		if (!S || !S->bBuilt || !S->bAtCamp) return FString();
		static TWeakObjectPtr<const UWorld> Owner;
		static FString Objective, Hint;
		static double Until = 0;
		static int32 LastStep = -1, LastAnim = -1;
		const double Now = FPlatformTime::Seconds();
		const int32 Anim = S->bAnimating ? S->AnimKind : 0;
		if (Owner.Get() != World || LastStep != S->Step || LastAnim != Anim || Now >= Until)
		{
			Owner = World;
			LastStep = S->Step;
			LastAnim = Anim;
			Until = Now + 0.1;
			FString Reply;
			if (!BoxRequest(*S, false, Reply) || !Reply.Split(TEXT("|"), &Objective, &Hint))
			{
				Objective.Reset();
				Hint.Reset();
			}
		}
		return bPrompt ? Hint : Objective;
	}

	inline FString GetObjectiveText(const UWorld* World) { return BoxLabel(World, false); }
	inline FString GetPrompt(const UWorld* World) { return BoxLabel(World, true); }

	inline FAction Press(UWorld* World)
	{
		FAction A;
		FState* S = FindState(World);
		if (!S || !S->bBuilt || !S->bAtCamp || !S->Host.IsValid() || S->Host->GetWorld() != World)
		{
			auto Fallback = MakeShared<FJsonObject>();
			Fallback->SetStringField(TEXT("mode"), TEXT("key"));
			Fallback->SetStringField(TEXT("key"), TEXT("boxNotReady"));
			FString FallbackText;
			A.Toast = FThreeBodyFireRulesBridge::QueryGameplay(TEXT("text"), Fallback, FallbackText) ? FallbackText : FString();
			A.ToastSeconds = 1.4f;
			return A;
		}
		FString Reply;
		TArray<FString> Fields;
		if (!BoxRequest(*S, true, Reply) || Reply.ParseIntoArray(Fields, TEXT("|"), false) != 14) return A;
		int32 Next, Line, Light, Focus, Motion, Target, Done;
		float Cooldown, Delay, Lock, Duration, Seconds;
		auto IntAt = [&](int32 I, int32& V, int32 Max)
		{
			return LexTryParseString(V, *Fields[I]) && V >= 0 && V <= Max;
		};
		auto TimeAt = [&](int32 I, float& V)
		{
			return LexTryParseString(V, *Fields[I]) && FMath::IsFinite(V) && V >= 0 && V <= 60;
		};
		if (!IntAt(0, Next, 9) || !IntAt(1, Line, 4) || !TimeAt(2, Cooldown)
			|| !IntAt(3, Light, 2) || !TimeAt(4, Delay) || !TimeAt(5, Lock)
			|| !IntAt(6, Focus, 1) || !IntAt(7, Motion, 6) || !TimeAt(8, Duration)
			|| !IntAt(9, Target, 9) || !IntAt(10, Done, 1) || !TimeAt(11, Seconds)) return A;
		A.ToastSeconds = Seconds;
		A.Toast = Fields[12];
		A.Journal = Fields[13];
		if (Lock <= 0) return A;
		S->PressLock = Lock;
		S->bNeedsTick = true;
		if (Focus) StartObsCamera(*S, World);
		S->Step = Next;
		S->DialogIndex = Line;
		S->Cooldown = Cooldown;
		if (Done) S->bDone = true;
		if (Light)
		{
			S->LightPhase = Light;
			S->LightTime = 0.f;
			S->SecondDelay = Delay;
		}
		if (Motion) StartAnim(*S, Motion, Duration, Target);
		return A;
	}

	/** 每帧轻量更新：仅在动画 / 冷却 / 亮光 / 重看期间执行，空闲时首行即返回。 */
	inline void TickWorld(UWorld* World, float DeltaSeconds, FTickEvents& Out)
	{
		FState* S = FindState(World);
		if (!S || !S->bBuilt || !S->bAtCamp || !S->bNeedsTick) return;
		if (!S->Host.IsValid() || S->Host->GetWorld() != World)
		{
			S->bNeedsTick = false;
			return;
		}
		if (S->bCamActive) UpdateObsCamera(*S, World, DeltaSeconds);
		auto Request = MakeShared<FJsonObject>();
		Request->SetBoolField(TEXT("camera"),false);
		Request->SetBoolField(TEXT("active"),S->bCamActive);
		Request->SetNumberField(TEXT("delta"),DeltaSeconds);
		BindBoxSession(*S,Request);
		Request->SetNumberField(TEXT("press"),S->PressLock);
		Request->SetBoolField(TEXT("visuals"),true);
		Request->SetNumberField(TEXT("clock"),S->Clock);
		Request->SetNumberField(TEXT("applied"),S->AppliedLightPhase);
		FString Reply;
		TArray<FString> Fields;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("boxtimeline"),Request,Reply)
			|| Reply.ParseIntoArray(Fields,TEXT("|"),false)!=16) return;
		auto ReadTime = [&](int32 I, float& V)
		{
			return LexTryParseString(V,*Fields[I]) && FMath::IsFinite(V) && V>=0 && V<=60;
		};
		auto ReadIndex = [&](int32 I, int32& V, int32 End)
		{
			return LexTryParseString(V,*Fields[I]) && V>=0 && V<=End;
		};
		int32 DoneKind, Step, Phase, TickAgain, Close;
		float Dt, Cooldown, Lock, Elapsed, Alpha, Delay, LightTime, Seconds;
		if (!ReadTime(0,Dt) || !ReadTime(1,Cooldown) || !ReadTime(2,Lock) || !ReadTime(3,Elapsed)
			|| !ReadTime(4,Alpha) || Alpha>1 || !ReadIndex(5,DoneKind,6) || !ReadIndex(6,Step,9)
			|| !ReadIndex(7,Phase,2) || !ReadTime(8,Delay) || !ReadTime(9,LightTime)
			|| !ReadIndex(10,TickAgain,1) || !ReadIndex(11,Close,1) || !ReadTime(12,Seconds)) return;
		if (!ApplyVisualPacket(*S,Fields[15],Phase,true)) return;
		S->Cooldown = Cooldown;
		S->PressLock = Lock;
		S->AnimTime = Elapsed;
		if (DoneKind)
		{
			Out.ToastSeconds = Seconds;
			Out.Toast = Fields[13];
			Out.Journal = Fields[14];
		}
		if (Close) StopObsCamera(*S, World, true, true);
		S->Step = Step;
		S->LightPhase = Phase;
		S->LightTime = LightTime;
		S->SecondDelay = Delay;
		S->bNeedsTick = TickAgain!=0;
	}
}
