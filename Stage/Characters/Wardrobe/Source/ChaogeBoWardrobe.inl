// ChaogeUE5 · Bo（周文王追随者）正式服饰与青铜短剑运行时热更新代码
// 私有 .inl：由集成方复制 ChaogeBoWardrobe.inl + ChaogeBoWardrobeData.inl 到
// ChaogeUE5/Source/ChaogeUE5/，在任一现有 .cpp（如 ChaogeGameMode.cpp）文件作用域末尾：
//     #include "ChaogeBoWardrobe.inl"
// 并在 Bo 角色（真实 MetaHuman 骨骼网格）生成后调用：
//     ChaogeWardrobe::AttachToBo(BoActor, BoBodyMeshComponent);
// 不新增 .uproject 插件、不改 Build.cs、不修改原有角色/GameMode 类布局。
//
// 设计：
//  * 几何来自 Wardrobe/Assets 中真实 MetaHuman 男性身体拓扑上的连续服装网格
//    （离线贴合 + 由真实 MetaHuman DNA 权重传递），打包在 ChaogeBoWardrobeData.inl。
//  * 运行时以 Bo 本体 USkeletalMeshComponent 的真实 ReferenceSkeleton 与当前
//    GetComponentSpaceTransforms() 做 4 骨 LBS；不依赖 Bo 的原始 DNA/代理坐标。
//  * 单个 UProceduralMeshComponent（1 Section / 1 Draw Call），不参与碰撞、
//    不参与相机探针、不接收 Decal、不拥有 Tick 依赖；由 Core FTSTicker 驱动（默认 30Hz 可调）。
//  * 材质优先 /Game/Chaoge/Wardrobe/M_BoWardrobe（由 import_bo_wardrobe_ue.py 创建），
//    若尚未导入则退回 /Engine/BasicShapes/BasicShapeMaterial 暖暗色，保证轮廓可用。
//
// 真机集成后请按 Wardrobe/Docs/TEST_REPORT.md 的未测清单在编辑器内复核一次（本文件受约束未编译未运行）。

#ifndef CHAOGE_BO_WARDROBE_INL
#define CHAOGE_BO_WARDROBE_INL

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "Engine/World.h"
#include "Engine/SkeletalMesh.h"
#include "ReferenceSkeleton.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SceneComponent.h"
#include "ProceduralMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "GameFramework/Actor.h"

#include "ChaogeBoWardrobeData.inl"

namespace ChaogeWardrobe
{
	namespace Internal
	{
		static const TCHAR* const MaterialPath = TEXT("/Game/Chaoge/Wardrobe/M_BoWardrobe.M_BoWardrobe");
		static const TCHAR* const FallbackMaterialPath = TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial");
		static const int32 VertexRecordBytes = 26;

		inline bool DecodeBase64(const char* In, TArray<uint8>& Out)
		{
			Out.Reset();
			uint32 Val = 0;
			int32 Valb = -8;
			for (const char* P = In; *P; ++P)
			{
				const char C = *P;
				int32 D = -1;
				if (C >= 'A' && C <= 'Z') D = C - 'A';
				else if (C >= 'a' && C <= 'z') D = C - 'a' + 26;
				else if (C >= '0' && C <= '9') D = C - '0' + 52;
				else if (C == '+') D = 62;
				else if (C == '/') D = 63;
				else if (C == '=') break;
				if (D < 0) continue;
				Val = (Val << 6) | static_cast<uint32>(D);
				Valb += 6;
				if (Valb >= 0)
				{
					Out.Add(static_cast<uint8>((Val >> Valb) & 0xFF));
					Valb -= 8;
				}
			}
			return true;
		}

		inline uint16 ReadU16BE(const uint8* P)
		{
			return static_cast<uint16>((static_cast<uint16>(P[0]) << 8) | static_cast<uint16>(P[1]));
		}

		inline int16 ReadI16BE(const uint8* P)
		{
			return static_cast<int16>(ReadU16BE(P));
		}

		struct FBoWardrobeRuntime;
		inline TMap<uint32, TSharedPtr<FBoWardrobeRuntime>>& GetRuntimes();
		inline void EraseById(uint32 InWorldId);

		struct FBoVertex
		{
			FVector Pos = FVector::ZeroVector;
			FVector Normal = FVector::UpVector;
			uint8 J[4] = { 0, 0, 0, 0 };
			uint8 W[4] = { 0, 0, 0, 0 };
		};

		struct FBoWardrobeRuntime : public TSharedFromThis<FBoWardrobeRuntime>
		{
			uint32 WorldId = 0;
			TWeakObjectPtr<UWorld> World;
			TWeakObjectPtr<AActor> Owner;
			TWeakObjectPtr<USkeletalMeshComponent> Leader;
			TWeakObjectPtr<UProceduralMeshComponent> Proc;

			TArray<FBoVertex> Verts;
			TArray<FVector> BasePos;
			TArray<FVector> BaseNormal;
			TArray<FVector> CurPos;
			TArray<FVector> CurNormal;
			TArray<FVector2D> UVs;
			TArray<FLinearColor> Colors;
			TArray<FProcMeshTangent> Tangents;
			TArray<int32> Tris;

			TArray<int32> BoneIndex;       // joint slot -> Bo skeleton bone index
			TArray<int32> MissingSlots;    // joint slots not found in the Bo skeleton
			TArray<FMatrix> InvRefM;       // bone index -> inverse component-space reference matrix (Bo skeleton)

			FTSTicker::FDelegateHandle TickerHandle;
			float Accum = 0.0f;
			float UpdateHz = 30.0f;
			bool bForceUpdate = true;
			bool bVisible = true;
			bool bPaused = false;
			bool bInitialized = false;
			FString Error;

			virtual ~FBoWardrobeRuntime()
			{
				Shutdown();
			}

			bool Init(AActor* InOwner, USkeletalMeshComponent* InLeader)
			{
				Owner = InOwner;
				Leader = InLeader;
				World = InLeader ? InLeader->GetWorld() : nullptr;
				WorldId = World.IsValid() ? World->GetUniqueID() : 0;
				if (!InOwner || !InLeader || !World.IsValid())
				{
					Error = TEXT("invalid owner/leader/world");
					return false;
				}

				// ---- decode embedded geometry ----
				TArray<uint8> VertexBytes;
				TArray<uint8> IndexBytes;
				DecodeBase64(ChaogeWardrobeData::VertexDataB64, VertexBytes);
				DecodeBase64(ChaogeWardrobeData::IndexDataB64, IndexBytes);
				const int32 N = ChaogeWardrobeData::NumVerts;
				const int32 NT = ChaogeWardrobeData::NumTris;
				if (VertexBytes.Num() != N * VertexRecordBytes || IndexBytes.Num() != NT * 6 || N < 3 || NT < 1)
				{
					Error = FString::Printf(TEXT("embedded data size mismatch verts=%d tris=%d"), VertexBytes.Num(), IndexBytes.Num());
					return false;
				}
				Verts.SetNumUninitialized(N);
				BasePos.SetNumUninitialized(N);
				BaseNormal.SetNumUninitialized(N);
				CurPos.SetNumUninitialized(N);
				CurNormal.SetNumUninitialized(N);
				UVs.SetNumUninitialized(N);
				Colors.SetNumUninitialized(N);
				const uint8* VB = VertexBytes.GetData();
				for (int32 I = 0; I < N; ++I)
				{
					const uint8* P = VB + I * VertexRecordBytes;
					const FVector Pos(ReadI16BE(P) * 0.01, ReadI16BE(P + 2) * 0.01, ReadI16BE(P + 4) * 0.01);
					FVector Nrm(static_cast<int8>(P[6]) / 127.0, static_cast<int8>(P[7]) / 127.0, static_cast<int8>(P[8]) / 127.0);
					if (!Nrm.Normalize())
					{
						Nrm = FVector::UpVector;
					}
					FBoVertex& V = Verts[I];
					V.Pos = Pos;
					V.Normal = Nrm;
					for (int32 K = 0; K < 4; ++K)
					{
						V.J[K] = P[18 + K];
						V.W[K] = P[22 + K];
					}
					BasePos[I] = Pos;
					BaseNormal[I] = Nrm;
					CurPos[I] = Pos;
					CurNormal[I] = Nrm;
					UVs[I] = FVector2D(ReadU16BE(P + 10) / 65535.0, ReadU16BE(P + 12) / 65535.0);
					Colors[I] = FLinearColor(P[14] / 255.0f, P[15] / 255.0f, P[16] / 255.0f, P[17] / 255.0f);
				}
				Tris.SetNumUninitialized(NT * 3);
				const uint8* IB = IndexBytes.GetData();
				for (int32 T = 0; T < NT * 3; ++T)
				{
					Tris[T] = static_cast<int32>(ReadU16BE(IB + T * 2));
				}

				// ---- resolve joint slots against the ACTUAL Bo reference skeleton ----
				const FReferenceSkeleton& Ref = InLeader->GetRefSkeleton();
				const TArray<FTransform>& RefLocal = Ref.GetRefBonePose();
				const int32 NumBones = RefLocal.Num();
				if (NumBones <= 0)
				{
					Error = TEXT("leader has no reference skeleton");
					return false;
				}
				TArray<FTransform> RefComp;
				RefComp.SetNumUninitialized(NumBones);
				InvRefM.SetNumUninitialized(NumBones);
				for (int32 B = 0; B < NumBones; ++B)
				{
					const int32 Parent = Ref.GetParentIndex(B);
					RefComp[B] = (Parent != INDEX_NONE) ? (RefLocal[B] * RefComp[Parent]) : RefLocal[B];
					InvRefM[B] = RefComp[B].Inverse().ToMatrixWithScale();
				}
				const int32 PelvisBone = InLeader->GetBoneIndex(FName(TEXT("pelvis")));
				BoneIndex.SetNumUninitialized(ChaogeWardrobeData::NumJointSlots);
				MissingSlots.Reset();
				for (int32 S = 0; S < ChaogeWardrobeData::NumJointSlots; ++S)
				{
					const int32 B = InLeader->GetBoneIndex(FName(ChaogeWardrobeData::JointNames[S]));
					if (B == INDEX_NONE)
					{
						MissingSlots.Add(S);
						BoneIndex[S] = PelvisBone;
					}
					else
					{
						BoneIndex[S] = B;
					}
				}
				for (int32 I = 0; I < N; ++I)
				{
					for (int32 K = 0; K < 4; ++K)
					{
						if (Verts[I].W[K] > 0 && !BoneIndex.IsValidIndex(Verts[I].J[K]))
						{
							Error = FString::Printf(TEXT("vertex %d references bad joint slot %d"), I, Verts[I].J[K]);
							return false;
						}
					}
				}

				// ---- static vertex tangents from UV derivatives ----
				TArray<FVector> TanAcc;
				TArray<FVector> BitAcc;
				TanAcc.Init(FVector::ZeroVector, N);
				BitAcc.Init(FVector::ZeroVector, N);
				for (int32 T = 0; T < NT; ++T)
				{
					const int32 I0 = Tris[T * 3 + 0], I1 = Tris[T * 3 + 1], I2 = Tris[T * 3 + 2];
					if (!BasePos.IsValidIndex(I0) || !BasePos.IsValidIndex(I1) || !BasePos.IsValidIndex(I2)) continue;
					const FVector E1 = BasePos[I1] - BasePos[I0];
					const FVector E2 = BasePos[I2] - BasePos[I0];
					const FVector2D D1 = UVs[I1] - UVs[I0];
					const FVector2D D2 = UVs[I2] - UVs[I0];
					const double Det = D1.X * D2.Y - D2.X * D1.Y;
					if (FMath::Abs(Det) < 1.0e-14) continue;
					const double R = 1.0 / Det;
					const FVector Sdir = (E1 * D2.Y - E2 * D1.Y) * R;
					const FVector Tdir = (E2 * D1.X - E1 * D2.X) * R;
					TanAcc[I0] += Sdir; TanAcc[I1] += Sdir; TanAcc[I2] += Sdir;
					BitAcc[I0] += Tdir; BitAcc[I1] += Tdir; BitAcc[I2] += Tdir;
				}
				Tangents.SetNumUninitialized(N);
				for (int32 I = 0; I < N; ++I)
				{
					const FVector& Nrm = BaseNormal[I];
					FVector T = TanAcc[I] - Nrm * FVector::DotProduct(Nrm, TanAcc[I]);
					if (!T.Normalize())
					{
						FVector Alt = FVector::CrossProduct(Nrm, FVector::UpVector);
						if (!Alt.Normalize())
						{
							Alt = FVector::CrossProduct(Nrm, FVector::ForwardVector);
						}
						T = Alt;
					}
					const bool bFlipY = FVector::DotProduct(FVector::CrossProduct(Nrm, T), BitAcc[I]) < 0.0;
					Tangents[I] = FProcMeshTangent(T, bFlipY);
				}

				// ---- component ----
				UProceduralMeshComponent* NewProc = NewObject<UProceduralMeshComponent>(InOwner, NAME_None, RF_Transient);
				if (!NewProc)
				{
					Error = TEXT("failed to allocate ProceduralMeshComponent");
					return false;
				}
				NewProc->SetMobility(EComponentMobility::Movable);
				NewProc->SetupAttachment(InLeader);
				NewProc->RegisterComponent();
				NewProc->SetRelativeTransform(FTransform::Identity);
				NewProc->bUseAsyncCooking = false;
				NewProc->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				NewProc->SetGenerateOverlapEvents(false);
				NewProc->SetCastShadow(true);
				NewProc->SetVisible(bVisible);
				NewProc->CreateMeshSection_LinearColor(0, CurPos, Tris, CurNormal, UVs, Colors, Tangents, false, false);
				(void)NewProc->SetBoundsScale(2.0f);

				UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, MaterialPath);
				if (!Mat)
				{
					if (UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, FallbackMaterialPath))
					{
						UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Base, InOwner);
						if (MID)
						{
							MID->SetVectorParameterValue(FName(TEXT("Color")), FLinearColor(0.17f, 0.14f, 0.11f, 1.0f));
							Mat = MID;
						}
					}
					UE_LOG(LogTemp, Warning, TEXT("ChaogeWardrobe: %s not found, loaded fallback material. Run import_bo_wardrobe_ue.py for PBR atlas."), MaterialPath);
				}
				if (Mat)
				{
					NewProc->SetMaterial(0, Mat);
				}
				Proc = NewProc;
				TickerHandle = FTSTicker::GetCoreTicker().AddTicker(TEXT("ChaogeBoWardrobe"), 0.0f,
					[Weak = AsWeak()](float DeltaTime) -> bool
					{
						TSharedPtr<FBoWardrobeRuntime> P = Weak.Pin();
						if (!P.IsValid())
						{
							return false;
						}
						if (!P->Tick(DeltaTime))
						{
							const uint32 Id = P->WorldId;
							P->Shutdown();
							// P keeps this instance alive until lambda return; erase the map entry.
							EraseById(Id);
							return false;
						}
						return true;
					});
				bInitialized = true;
				UE_LOG(LogTemp, Log, TEXT("ChaogeWardrobe: attached Bo wardrobe verts=%d tris=%d joints=%d missingJoints=%d (%.1f KB embedded)"),
					N, NT, ChaogeWardrobeData::NumJointSlots, MissingSlots.Num(), (VertexBytes.Num() + IndexBytes.Num()) / 1024.0f);
				if (MissingSlots.Num() > 0)
				{
					UE_LOG(LogTemp, Warning, TEXT("ChaogeWardrobe: %d wardrobe joint slots missing from leader skeleton; fallback to pelvis."), MissingSlots.Num());
				}
				return true;
			}

			bool Tick(float DeltaTime)
			{
				if (!bInitialized || !World.IsValid() || !Leader.IsValid() || !Proc.IsValid())
				{
					return false;
				}
				if (!bVisible || bPaused)
				{
					return true;
				}
				const float Interval = (UpdateHz > 0.0f) ? (1.0f / UpdateHz) : 0.0f;
				Accum += FMath::Clamp(DeltaTime, 0.0f, 0.1f);
				if (!bForceUpdate && Interval > 0.0f && Accum < Interval)
				{
					return true;
				}
				Accum = 0.0f;
				bForceUpdate = false;
				UpdateCloth();
				return true;
			}

			void UpdateCloth()
			{
				USkeletalMeshComponent* L = Leader.Get();
				UProceduralMeshComponent* P = Proc.Get();
				if (!L || !P) return;
				const TArray<FTransform>& Pose = L->GetComponentSpaceTransforms();
				const int32 NB = Pose.Num();
				if (NB <= 0 || InvRefM.Num() == 0) return;
				// Guard against a half-initialized pose array (fall back to identity -> bind pose).
				const int32 NumSlots = BoneIndex.Num();
				TArray<FMatrix> SkinM;
				SkinM.SetNumUninitialized(NumSlots);
				for (int32 S = 0; S < NumSlots; ++S)
				{
					const int32 B = BoneIndex[S];
					if (B >= 0 && B < NB && B < InvRefM.Num())
					{
						SkinM[S] = Pose[B].ToMatrixWithScale() * InvRefM[B];
					}
					else
					{
						SkinM[S] = FMatrix::Identity;
					}
				}
				const int32 N = Verts.Num();
				for (int32 I = 0; I < N; ++I)
				{
					const FBoVertex& V = Verts[I];
					FVector OutP = FVector::ZeroVector;
					FVector OutN = FVector::ZeroVector;
					for (int32 K = 0; K < 4; ++K)
					{
						const uint8 Wb = V.W[K];
						if (Wb == 0) continue;
						const float Wf = Wb * (1.0f / 255.0f);
						const FMatrix& M = SkinM[V.J[K]];
						OutP += M.TransformPosition(V.Pos) * Wf;
						OutN += M.TransformVector(V.Normal) * Wf;
					}
					CurPos[I] = OutP;
					if (!OutN.Normalize())
					{
						OutN = V.Normal;
					}
					CurNormal[I] = OutN;
				}
				P->UpdateMeshSection_LinearColor(0, CurPos, CurNormal, UVs, Colors, Tangents, false);
			}

			void SetVisible(bool bInVisible)
			{
				bVisible = bInVisible;
				if (UProceduralMeshComponent* P = Proc.Get())
				{
					P->SetVisibility(bVisible, true);
				}
				bForceUpdate = true;
				Accum = 0.0f;
			}

			void SetPaused(bool bInPaused)
			{
				bPaused = bInPaused;
				bForceUpdate = true;
				Accum = 0.0f;
			}

			void SetUpdateRateHz(float InHz)
			{
				UpdateHz = FMath::Clamp(InHz, 0.0f, 120.0f);
			}

			void Shutdown()
			{
				if (UProceduralMeshComponent* P = Proc.Get())
				{
					if (!IsEngineExitRequested())
					{
						P->DestroyComponent();
					}
				}
				Proc.Reset();
				Leader.Reset();
				Owner.Reset();
				World.Reset();
				bInitialized = false;
				TickerHandle.Reset();
			}
		};

		// Runtime map intentionally never runs a static destructor that touches UObjects.
		inline TMap<uint32, TSharedPtr<FBoWardrobeRuntime>>& GetRuntimes()
		{
			static TMap<uint32, TSharedPtr<FBoWardrobeRuntime>>* Map = new TMap<uint32, TSharedPtr<FBoWardrobeRuntime>>();
			return *Map;
		}

		// Definition used by the ticker lambda (declared extern inside Init above in the same namespace).
		inline void EraseById(uint32 InWorldId)
		{
			GetRuntimes().Remove(InWorldId);
		}

		inline void DetachId(uint32 InWorldId)
		{
			TSharedPtr<FBoWardrobeRuntime> Old;
			if (GetRuntimes().RemoveAndCopyValue(InWorldId, Old) && Old.IsValid())
			{
				if (Old->TickerHandle.IsValid())
				{
					FTSTicker::GetCoreTicker().RemoveTicker(Old->TickerHandle);
					Old->TickerHandle.Reset();
				}
				Old->Shutdown();
			}
		}
	}

	/** 将 Bo 服饰与短剑挂到真实 MetaHuman 角色骨骼网格上。成功返回 true。 */
	inline bool AttachToBo(AActor* OwnerActor, USkeletalMeshComponent* BoBodyMesh)
	{
		if (!OwnerActor || !BoBodyMesh || !BoBodyMesh->GetWorld())
		{
			UE_LOG(LogTemp, Warning, TEXT("ChaogeWardrobe: AttachToBo ignored (invalid OwnerActor/BodyMesh)."));
			return false;
		}
		const uint32 WorldId = BoBodyMesh->GetWorld()->GetUniqueID();
		Internal::DetachId(WorldId);
		TSharedPtr<Internal::FBoWardrobeRuntime> Runtime = MakeShared<Internal::FBoWardrobeRuntime>();
		if (!Runtime->Init(OwnerActor, BoBodyMesh))
		{
			UE_LOG(LogTemp, Warning, TEXT("ChaogeWardrobe: AttachToBo failed: %s"), *Runtime->Error);
			Runtime->Shutdown();
			return false;
		}
		Internal::GetRuntimes().Add(WorldId, Runtime);
		return true;
	}

	/** 分离并销毁本世界 Bo 的服饰组件（幂等）。 */
	inline void Detach(UWorld* World)
	{
		if (World)
		{
			Internal::DetachId(World->GetUniqueID());
		}
	}

	/** 清理所有世界的运行时（关卡切换/退出时可选调用）。 */
	inline void DetachAll()
	{
		auto& Map = Internal::GetRuntimes();
		TArray<uint32> Keys;
		Map.GetKeys(Keys);
		for (uint32 K : Keys)
		{
			Internal::DetachId(K);
		}
	}

	inline bool IsAttached(const UWorld* World)
	{
		if (!World) return false;
		TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID());
		return R.IsValid() && R->bInitialized;
	}

	/** 角色以皮卷状态出现或被隐藏时调用 false；恢复人形后调用 true。 */
	inline void SetVisible(UWorld* World, bool bVisible)
	{
		if (!World) return;
		TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID());
		if (R.IsValid()) R->SetVisible(bVisible);
	}

	/** 暂停/恢复逐帧蒙皮更新（角色静止/被冻结时省 CPU）。 */
	inline void SetPaused(UWorld* World, bool bPaused)
	{
		if (!World) return;
		TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID());
		if (R.IsValid()) R->SetPaused(bPaused);
	}

	/** 修改蒙皮刷新率（默认 30Hz；0 表示每帧 Ticker 都刷新）。 */
	inline void SetUpdateRateHz(UWorld* World, float Hz)
	{
		if (!World) return;
		TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID());
		if (R.IsValid()) R->SetUpdateRateHz(Hz);
	}

	/** 诊断：返回当前嵌入几何的顶点/三角数，未挂载返回 false。 */
	inline bool GetStats(UWorld* World, int32& OutVerts, int32& OutTris)
	{
		OutVerts = 0; OutTris = 0;
		if (!World) return false;
		TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID());
		if (!R.IsValid() || !R->bInitialized) return false;
		OutVerts = R->Verts.Num();
		OutTris = R->Tris.Num() / 3;
		return true;
	}
}

#endif // CHAOGE_BO_WARDROBE_INL
