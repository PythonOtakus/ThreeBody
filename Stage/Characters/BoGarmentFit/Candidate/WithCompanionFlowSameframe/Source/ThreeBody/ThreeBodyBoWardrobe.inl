// ThreeBody · Bo（周文王追随者）正式服饰与青铜短剑运行时（接入 ThreeBodyWorldDirectorFollower.inl）
// 由 ThreeBodyWorldDirectorFollower.inl 在文件作用域 #include（最终仅由 ThreeBodyWorldDirector.cpp 编译，不参与 UHT）。
// 约束：
//  * 只做真实 MetaHuman Bo 身体之外的服饰/带鞘短剑层，绝不创建或拼装假人/替身网格。
//  * 使用真实 Bo 身体 USkeletalMeshComponent 的官方 ReferenceSkeleton（metahuman_base_skel）与
//    当前 GetComponentSpaceTransforms() 做 4 骨 LBS 随动；不依赖代理 DNA，不复制骨架资产。
//  * 单个 UProceduralMeshComponent（1 Section / 1 Draw Call），无碰撞/无 Overlap/无物理/不影响导航。
//  * 性能可控：Core FTSTicker 默认 30Hz（SetUpdateRateHz 可调，0=每帧），支持 SetPaused / SetVisible，
//    不可见时跳过 LBS，恢复时强制刷新；每帧复用成员缓冲，不重复分配矩阵数组。
//  * 贴合：在绑定空间沿法线做分材质外扩（布袍/斗篷/兽皮/裹缠/腰带/皮革不同倍率，青铜/深色硬件为 0），
//    避免真实 Bo 皮肤从衣层穿出；默认最大外扩 1.0 cm（斗篷），可 SetShellOffsetCm 调整。
//  * 失败降级：材质缺失退回 /Engine/BasicShapes/BasicShapeMaterial 暖暗色；骨架/数据不合法时 AttachToBo 返回 false，
//    调用方保持 Bo 默认服装可见；绝不降级成假人。
//  * 日志统一使用工程 LogThreeBody 类别，前缀 ThreeBodyWardrobe:。

#ifndef THREEBODY_BO_WARDROBE_INL
#define THREEBODY_BO_WARDROBE_INL

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "Engine/World.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/Skeleton.h"
#include "ReferenceSkeleton.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Components/SceneComponent.h"
#include "ProceduralMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "GameFramework/Actor.h"
#include "ThreeBody.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

#include "ThreeBodyBoWardrobeData.inl"

namespace ThreeBodyWardrobe
{
	namespace Internal
	{
		static const TCHAR* const MaterialPath = TEXT("/Game/Chaoge/Wardrobe/M_BoWardrobe.M_BoWardrobe");
		static const TCHAR* const FallbackMaterialPath = TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial");
		static const int32 VertexRecordBytes = 26;
		static const float DefaultShellOffsetCm = 1.0f;
		static const int32 MaxMissingJointSlots = 16;

		// ---- 可选外部专属权重覆写（Stage/BoGarmentFit，数据驱动，不改几何/UV/三角/关节布局）----
		static const TCHAR* const WeightOverrideRelativePath = TEXT("Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin");
		static const uint32 WeightOverrideVersion = 1;
		static const int32 WeightOverrideHeaderBytes = 40;
		static const int32 WeightOverrideRecordBytes = 12;

		inline uint32 ReadU32LE(const uint8* P)
		{
			return static_cast<uint32>(P[0]) | (static_cast<uint32>(P[1]) << 8) | (static_cast<uint32>(P[2]) << 16) | (static_cast<uint32>(P[3]) << 24);
		}

		inline uint64 ReadU64LE(const uint8* P)
		{
			return static_cast<uint64>(ReadU32LE(P)) | (static_cast<uint64>(ReadU32LE(P + 4)) << 32);
		}

		inline uint64 Fnv1a64(const uint8* Data, int32 Num)
		{
			uint64 Hash = 1469598103934665603ULL;
			for (int32 I = 0; I < Num; ++I)
			{
				Hash ^= static_cast<uint64>(Data[I]);
				Hash *= 1099511628211ULL;
			}
			return Hash;
		}

		/** 读取专属权重覆写文件并原子替换 Verts[].J/W（仅关节槽/权重字节）。
		 *  文件：Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin；头部 40B：
		 *  "BOGFIT01" + u32 版本/顶点数/关节槽数/记录数/记录字节(12) + u64 载荷 FNV-1a + u32 保留；
		 *  记录 12B：u32 顶点索引（严格递增）+ u8 关节槽[4] + u8 权重[4]（权重和=255）。
		 *  先全量校验（头/长度/FNV/索引/槽/权重和）再写入；缺失或非法时不改动内嵌基线权重。
		 *  bOutFilePresent: 文件是否存在；返回 true 表示已成功应用覆写。 */
		inline bool TryApplyWeightOverride(TArray<FBoVertex>& Verts, int32 ExpectedVerts, int32 ExpectedSlots, bool& bOutFilePresent, FString& OutDetail)
		{
			bOutFilePresent = false;
			const FString Path = FPaths::ProjectContentDir() / WeightOverrideRelativePath;
			TArray<uint8> Bytes;
			if (!FFileHelper::LoadFileToArray(Bytes, *Path))
			{
				OutDetail = FString::Printf(TEXT("absent path=%s"), *Path);
				return false;
			}
			bOutFilePresent = true;
			if (Bytes.Num() < WeightOverrideHeaderBytes || FMemory::Memcmp(Bytes.GetData(), "BOGFIT01", 8) != 0)
			{
				OutDetail = FString::Printf(TEXT("invalid_header path=%s bytes=%d"), *Path, Bytes.Num());
				return false;
			}
			const uint8* H = Bytes.GetData();
			const uint32 FileVersion = ReadU32LE(H + 8);
			const uint32 FileNumVerts = ReadU32LE(H + 12);
			const uint32 FileNumSlots = ReadU32LE(H + 16);
			const uint32 FileNumRecords = ReadU32LE(H + 20);
			const uint32 FileRecordSize = ReadU32LE(H + 24);
			const uint64 FilePayloadHash = ReadU64LE(H + 28);
			const int64 FileExpectedBytes = static_cast<int64>(WeightOverrideHeaderBytes) + static_cast<int64>(FileNumRecords) * static_cast<int64>(WeightOverrideRecordBytes);
			if (FileVersion != WeightOverrideVersion
				|| FileNumVerts != static_cast<uint32>(ExpectedVerts)
				|| FileNumSlots != static_cast<uint32>(ExpectedSlots)
				|| FileRecordSize != static_cast<uint32>(WeightOverrideRecordBytes)
				|| FileNumRecords > static_cast<uint32>(ExpectedVerts)
				|| FileExpectedBytes != static_cast<int64>(Bytes.Num()))
			{
				OutDetail = FString::Printf(TEXT("header_mismatch version=%u verts=%u slots=%u records=%u recBytes=%u fileBytes=%d"), FileVersion, FileNumVerts, FileNumSlots, FileNumRecords, FileRecordSize, Bytes.Num());
				return false;
			}
			const int32 PayloadBytes = Bytes.Num() - WeightOverrideHeaderBytes;
			if (Fnv1a64(H + WeightOverrideHeaderBytes, PayloadBytes) != FilePayloadHash)
			{
				OutDetail = FString::Printf(TEXT("hash_mismatch path=%s"), *Path);
				return false;
			}
			int32 PrevIndex = -1;
			for (uint32 R = 0; R < FileNumRecords; ++R)
			{
				const uint8* P = H + WeightOverrideHeaderBytes + static_cast<int32>(R) * WeightOverrideRecordBytes;
				const uint32 VertexIndex = ReadU32LE(P);
				if (VertexIndex >= static_cast<uint32>(ExpectedVerts) || static_cast<int32>(VertexIndex) <= PrevIndex)
				{
					OutDetail = FString::Printf(TEXT("bad_vertex_order record=%u vertex=%u"), R, VertexIndex);
					return false;
				}
				PrevIndex = static_cast<int32>(VertexIndex);
				int32 WeightSum = 0;
				for (int32 K = 0; K < 4; ++K)
				{
					const uint8 Slot = P[4 + K];
					const uint8 Weight = P[8 + K];
					if (Weight > 0 && static_cast<int32>(Slot) >= ExpectedSlots)
					{
						OutDetail = FString::Printf(TEXT("bad_slot record=%u slot=%u"), R, static_cast<uint32>(Slot));
						return false;
					}
					WeightSum += static_cast<int32>(Weight);
				}
				if (WeightSum != 255)
				{
					OutDetail = FString::Printf(TEXT("bad_weight_sum record=%u sum=%d"), R, WeightSum);
					return false;
				}
			}
			for (uint32 R = 0; R < FileNumRecords; ++R)
			{
				const uint8* P = H + WeightOverrideHeaderBytes + static_cast<int32>(R) * WeightOverrideRecordBytes;
				FBoVertex& V = Verts[static_cast<int32>(ReadU32LE(P))];
				for (int32 K = 0; K < 4; ++K)
				{
					V.J[K] = P[4 + K];
					V.W[K] = P[8 + K];
				}
			}
			OutDetail = FString::Printf(TEXT("records=%u path=%s"), FileNumRecords, *Path);
			return true;
		}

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
			TArray<FVector> ClearanceDir;   // BaseNormal * per-tile clearance scale
			TArray<FVector2D> UVs;
			TArray<FLinearColor> Colors;
			TArray<FProcMeshTangent> Tangents;
			TArray<int32> Tris;
			TArray<float> VertexSway;      // 0 = 贴身不动，1 = 布尾/腰带/兜帽绳全幅风动
			TArray<uint8> VertexTile;      // 图集分区（0 长袍 / 1 斗篷 / 2 兽皮 / 3 皮革 / 4 裹缠 / 5 腰带）

			TArray<int32> BoneIndex;       // joint slot -> Bo skeleton bone index
			TArray<int32> MissingSlots;    // joint slots not found in the Bo skeleton
			TArray<FMatrix> InvRefM;       // bone index -> inverse component-space reference matrix (Bo skeleton)
			TArray<FMatrix> SkinM;         // per-update scratch buffer (reused, no per-tick allocation)

			FTSTicker::FDelegateHandle TickerHandle;
			FDelegateHandle BoneFinalizedHandle; // 原生骨骼最终化委托：同一帧姿态完成后刷新衣层（消除 CoreTicker 末帧刷新导致的一帧滞后）
			float Accum = 0.0f;
			float UpdateHz = 30.0f;
			float ShellOffsetCm = DefaultShellOffsetCm;
			float AnimTime = 0.0f;
			bool bForceUpdate = true;
			bool bNeedsRefreshOnVisible = false;
			bool bVisible = true;
			bool bPaused = false;
			bool bInitialized = false;
			bool bUsingFallbackMaterial = false;
			int32 ClothVertexCount = 0;
			int32 RigidVertexCount = 0;
			int32 ExtraVertexCount = 0;
			int32 ExtraTriCount = 0;
			int32 WeatherVertexCount = 0;
			int32 SwayVertexCount = 0;
			int32 ExtraHeadSlot = -1;
			FString SkeletonPath;
			int32 RefBoneCount = 0;
			FString Error;

			// ---- 追加细节几何（同一 PMC / 同一材质 / 同一套 Bo 骨骼蒙皮）----
			int32 AppendExtraVertex(const FVector& Pos, const FVector& Nrm, const FVector2D& UV,
				const FLinearColor& Col, uint8 Slot, float Sway, uint8 Tile)
			{
				const int32 Idx = BasePos.Num();
				const FVector SafeN = Nrm.IsNearlyZero() ? FVector::UpVector : Nrm.GetSafeNormal();
				BasePos.Add(Pos);
				BaseNormal.Add(SafeN);
				ClearanceDir.Add(FVector::ZeroVector);
				CurPos.Add(Pos);
				CurNormal.Add(SafeN);
				UVs.Add(UV);
				Colors.Add(Col);
				VertexSway.Add(Sway);
				VertexTile.Add(Tile);
				FBoVertex V;
				V.Pos = Pos;
				V.Normal = SafeN;
				V.J[0] = Slot; V.J[1] = 0; V.J[2] = 0; V.J[3] = 0;
				V.W[0] = 255; V.W[1] = 0; V.W[2] = 0; V.W[3] = 0;
				Verts.Add(V);
				return Idx;
			}

			void AppendExtraTri(int32 A, int32 B, int32 C)
			{
				if (!BasePos.IsValidIndex(A) || !BasePos.IsValidIndex(B) || !BasePos.IsValidIndex(C)) return;
				// ProceduralMesh 数据约定：Cross(C-A, B-A) 朝外。
				const FVector WindingN = FVector::CrossProduct(BasePos[C] - BasePos[A], BasePos[B] - BasePos[A]);
				const FVector HintN = (BaseNormal[A] + BaseNormal[B] + BaseNormal[C]);
				if (FVector::DotProduct(WindingN, HintN) < 0.0f)
				{
					Swap(B, C);
				}
				Tris.Add(A); Tris.Add(B); Tris.Add(C);
			}

			static FVector2D TileUV(uint8 Tile, float S, float T)
			{
				const int32 Col = Tile & 3;
				const int32 Row = (Tile >> 2) & 1;
				return FVector2D((Col + 0.06f + 0.88f * S) * 0.25f, (Row + 0.06f + 0.88f * T) * 0.5f);
			}

			/** 绕头部/腰身的环形细带（矩形截面，4 面闭合），用于束发皮带与粗绳。 */
			void AddEllipseBand(const FVector& Center, float Rx, float Ry, float HalfH, float HalfT, int32 Segs,
				uint8 Tile, const FLinearColor& Col, uint8 Slot, float Sway)
			{
				Segs = FMath::Max(8, Segs);
				TArray<int32> RingIdx;
				RingIdx.Reserve(Segs * 4);
				for (int32 I = 0; I < Segs; ++I)
				{
					const float A = 2.0f * PI * static_cast<float>(I) / static_cast<float>(Segs);
					const float Ca = FMath::Cos(A), Sa = FMath::Sin(A);
					const FVector RDir(Ca, Sa, 0.0f);
					const FVector P(Center.X + Ca * Rx, Center.Y + Sa * Ry, Center.Z);
					const FVector Corners[4] = {
						P + RDir * HalfT + FVector(0.0f, 0.0f, HalfH),
						P + RDir * HalfT - FVector(0.0f, 0.0f, HalfH),
						P - RDir * HalfT - FVector(0.0f, 0.0f, HalfH),
						P - RDir * HalfT + FVector(0.0f, 0.0f, HalfH) };
					const FVector Ns[4] = {
						(RDir + FVector(0.0f, 0.0f, 0.85f)).GetSafeNormal(),
						(RDir - FVector(0.0f, 0.0f, 0.85f)).GetSafeNormal(),
						(-RDir - FVector(0.0f, 0.0f, 0.85f)).GetSafeNormal(),
						(-RDir + FVector(0.0f, 0.0f, 0.85f)).GetSafeNormal() };
					for (int32 K = 0; K < 4; ++K)
					{
						const float S = static_cast<float>(I) / static_cast<float>(Segs);
						const float Tt = static_cast<float>(K) / 4.0f;
						RingIdx.Add(AppendExtraVertex(Corners[K], Ns[K], TileUV(Tile, S, Tt), Col, Slot, Sway, Tile));
					}
				}
				for (int32 I = 0; I < Segs; ++I)
				{
					const int32 I1 = (I + 1) % Segs;
					for (int32 K = 0; K < 4; ++K)
					{
						const int32 K1 = (K + 1) % 4;
						const int32 A = RingIdx[I * 4 + K];
						const int32 B = RingIdx[I * 4 + K1];
						const int32 C = RingIdx[I1 * 4 + K];
						const int32 D = RingIdx[I1 * 4 + K1];
						AppendExtraTri(A, B, C);
						AppendExtraTri(B, D, C);
					}
				}
			}

			/** 悬垂破边布条/绳尾：双面材质单层薄带，尾端风摆权重递增，并随高度略变暗做旧。 */
			void AddHangingStrip(const FVector& Root, const TArray<FVector>& Offsets, float W0, float W1,
				uint8 Tile, const FLinearColor& Col, uint8 Slot, float SwayMax, const FVector& FacingHint)
			{
				const int32 Rows = Offsets.Num();
				if (Rows < 2) return;
				TArray<int32> L, R;
				L.Reserve(Rows); R.Reserve(Rows);
				const FVector Face = FacingHint.IsNearlyZero() ? FVector(0.0f, -1.0f, 0.0f) : FacingHint.GetSafeNormal();
				for (int32 I = 0; I < Rows; ++I)
				{
					const float T = static_cast<float>(I) / static_cast<float>(Rows - 1);
					const FVector P = Root + Offsets[I];
					const FVector Prev = (I == 0) ? P : (Root + Offsets[I - 1]);
					const FVector Next = (I == Rows - 1) ? P : (Root + Offsets[I + 1]);
					FVector Dir = (Next - Prev).GetSafeNormal();
					FVector Lat = FVector::CrossProduct(Face, Dir).GetSafeNormal();
					if (Lat.IsNearlyZero()) Lat = FVector(1.0f, 0.0f, 0.0f);
					const float W = FMath::Lerp(W0, W1, T) * 0.5f;
					const float Wob = 1.0f + 0.08f * FMath::Sin(T * 9.0f + P.X * 0.3f);
					const float Dark = 1.0f - 0.26f * T;
					const FLinearColor Cc(Col.R * Dark, Col.G * Dark, Col.B * Dark, Col.A);
					const float Sway = SwayMax * FMath::Pow(T, 1.35f);
					L.Add(AppendExtraVertex(P - Lat * W * Wob, Face, TileUV(Tile, T, 0.15f), Cc, Slot, Sway, Tile));
					R.Add(AppendExtraVertex(P + Lat * W * Wob, Face, TileUV(Tile, T, 0.85f), Cc, Slot, Sway, Tile));
				}
				for (int32 I = 0; I < Rows - 1; ++I)
				{
					AppendExtraTri(L[I], R[I], L[I + 1]);
					AppendExtraTri(R[I], R[I + 1], L[I + 1]);
				}
			}

			/** 束发皮带 + 粗绳、额后绳尾、披风/腰带/袍摆破边：全部绑定真实 Bo 骨骼槽。 */
			void AppendCharacterDetails(int32 HeadSlot)
			{
				const int32 StartVerts = BasePos.Num();
				const int32 StartTris = Tris.Num() / 3;
				const uint8 HS = static_cast<uint8>(FMath::Clamp(HeadSlot, 0, 255));

				// 1) 额前压住侧分刘海的旧皮带 + 粗绳（由 head 骨驱动）
				AddEllipseBand(FVector(0.0f, 1.0f, 168.8f), 10.9f, 12.6f, 0.80f, 0.45f, 24, 3,
					FLinearColor(0.56f, 0.46f, 0.36f, 1.0f), HS, 0.05f);
				AddEllipseBand(FVector(0.0f, 1.0f, 167.1f), 11.1f, 12.8f, 0.52f, 0.50f, 24, 4,
					FLinearColor(0.48f, 0.40f, 0.32f, 1.0f), HS, 0.08f);

				// 2) 后脑/侧后打结与两条粗布绳尾（压住现代发型轮廓）
				AddEllipseBand(FVector(-7.4f, -10.3f, 168.0f), 1.8f, 1.8f, 1.2f, 1.0f, 8, 3,
					FLinearColor(0.45f, 0.36f, 0.28f, 1.0f), HS, 0.10f);
				{
					TArray<FVector> TailA = {
						FVector(-1.0f, -0.9f, -1.8f), FVector(-2.0f, -2.0f, -8.5f),
						FVector(-3.8f, -2.1f, -16.0f), FVector(-4.8f, -0.8f, -23.5f) };
					AddHangingStrip(FVector(-7.4f, -10.3f, 167.3f), TailA, 2.0f, 0.65f, 4,
						FLinearColor(0.50f, 0.41f, 0.33f, 1.0f), HS, 1.55f, FVector(-0.55f, -0.83f, 0.0f));
					TArray<FVector> TailB = {
						FVector(1.0f, -0.8f, -1.9f), FVector(2.1f, -1.9f, -7.2f),
						FVector(3.4f, -2.2f, -14.0f), FVector(3.8f, -1.2f, -20.2f) };
					AddHangingStrip(FVector(-6.2f, -10.5f, 167.3f), TailB, 1.75f, 0.55f, 4,
						FLinearColor(0.46f, 0.38f, 0.31f, 1.0f), HS, 1.35f, FVector(-0.35f, -0.94f, 0.0f));
				}

				// 3) 灰紫短斗篷下缘破边（随胸背骨 slot 3）
				{
					const FLinearColor CloakDust(0.42f, 0.40f, 0.47f, 1.0f);
					TArray<FVector> S0 = { FVector(0.0f, -0.4f, -1.5f), FVector(-1.0f, -1.3f, -8.5f), FVector(-2.0f, -1.0f, -17.0f) };
					TArray<FVector> S1 = { FVector(0.0f, -0.5f, -1.5f), FVector(0.7f, -1.8f, -10.0f), FVector(0.4f, -2.0f, -19.5f) };
					TArray<FVector> S2 = { FVector(0.0f, -0.3f, -1.5f), FVector(1.1f, -1.0f, -7.5f), FVector(2.0f, -0.6f, -14.5f) };
					AddHangingStrip(FVector(-15.0f, -10.5f, 94.0f), S0, 2.8f, 0.9f, 1, CloakDust, 3, 1.25f, FVector(-0.4f, -0.9f, 0.0f));
					AddHangingStrip(FVector(-2.0f, -14.5f, 92.5f), S1, 3.1f, 1.0f, 1, CloakDust, 3, 1.40f, FVector(0.0f, -1.0f, 0.0f));
					AddHangingStrip(FVector(11.0f, -12.2f, 93.0f), S2, 2.6f, 0.8f, 1, CloakDust, 3, 1.15f, FVector(0.4f, -0.9f, 0.0f));
				}

				// 4) 腰间两条褪色锈红布带长尾（随骨盆，风动幅度最大）
				{
					const FLinearColor SashDust(0.64f, 0.43f, 0.33f, 1.0f);
					TArray<FVector> T0 = {
						FVector(-0.6f, -0.4f, -1.2f), FVector(-1.6f, -1.4f, -11.0f),
						FVector(-2.8f, -1.9f, -24.0f), FVector(-3.8f, -1.2f, -36.0f), FVector(-4.6f, -2.4f, -44.0f) };
					TArray<FVector> T1 = {
						FVector(0.5f, -0.3f, -1.2f), FVector(1.5f, -1.5f, -9.0f),
						FVector(2.6f, -2.1f, -20.5f), FVector(3.0f, -1.4f, -31.0f) };
					AddHangingStrip(FVector(-13.5f, -10.8f, 91.0f), T0, 3.4f, 1.0f, 5, SashDust, 0, 1.85f, FVector(-0.65f, -0.76f, 0.0f));
					AddHangingStrip(FVector(13.2f, -10.8f, 90.5f), T1, 3.0f, 0.9f, 5, SashDust, 0, 1.55f, FVector(0.65f, -0.76f, 0.0f));
				}

				// 5) 灰麻长袍下摆后侧破布条（泥污做旧，随骨盆/步态）
				{
					const FLinearColor HemDust(0.46f, 0.41f, 0.36f, 1.0f);
					const float Ang[6] = { 196.0f, 222.0f, 248.0f, 272.0f, 296.0f, 318.0f };
					const float LenScale[6] = { 0.82f, 1.08f, 0.92f, 1.18f, 0.88f, 0.78f };
					for (int32 I = 0; I < 6; ++I)
					{
						const float A = FMath::DegreesToRadians(Ang[I]);
						const float Ca = FMath::Cos(A), Sa = FMath::Sin(A);
						const FVector Root(Ca * 17.0f, Sa * 21.5f, 19.0f);
						const float Wob = (I & 1) ? 1.0f : -0.7f;
						TArray<FVector> Off = {
							FVector(Ca * 0.2f, Sa * 0.2f, -1.2f),
							FVector(Ca * 1.3f + Wob * 0.5f, Sa * 1.4f, -5.8f * LenScale[I]),
							FVector(Ca * 2.1f + Wob * 1.1f, Sa * 2.2f, -11.2f * LenScale[I]) };
						AddHangingStrip(Root, Off, 2.5f, 0.75f, 0, HemDust, 0, 1.35f * LenScale[I], FVector(Ca, Sa, 0.0f));
					}
				}

				ExtraVertexCount = BasePos.Num() - StartVerts;
				ExtraTriCount = (Tris.Num() / 3) - StartTris;
			}

			virtual ~FBoWardrobeRuntime()
			{
				Shutdown();
			}

			bool Init(AActor* InOwner, USkeletalMeshComponent* InLeader, float InShellOffsetCm)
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

				const USkeletalMesh* LeaderMesh = InLeader->GetSkeletalMeshAsset();
				if (!LeaderMesh)
				{
					Error = TEXT("leader has no skeletal mesh asset");
					return false;
				}
				const USkeleton* LeaderSkeleton = LeaderMesh->GetSkeleton();
				SkeletonPath = LeaderSkeleton ? LeaderSkeleton->GetPathName() : FString(TEXT("None"));

				// ---- validate the ACTUAL Bo official reference skeleton ----
				const FReferenceSkeleton& Ref = LeaderMesh->GetRefSkeleton();
				RefBoneCount = Ref.GetRefBonePose().Num();
				if (RefBoneCount < 100)
				{
					Error = FString::Printf(TEXT("leader reference skeleton too small bones=%d (expected official MetaHuman Bo body skeleton)"), RefBoneCount);
					return false;
				}
				static const TCHAR* const CriticalBones[] = {
					TEXT("pelvis"), TEXT("spine_01"), TEXT("spine_03"), TEXT("spine_05"), TEXT("neck_01"), TEXT("head"),
					TEXT("clavicle_l"), TEXT("clavicle_r"), TEXT("upperarm_l"), TEXT("upperarm_r"),
					TEXT("lowerarm_l"), TEXT("lowerarm_r"), TEXT("hand_l"), TEXT("hand_r"),
					TEXT("thigh_l"), TEXT("thigh_r"), TEXT("calf_l"), TEXT("calf_r"), TEXT("foot_l"), TEXT("foot_r")
				};
				FString MissingCritical;
				for (const TCHAR* BoneName : CriticalBones)
				{
					if (InLeader->GetBoneIndex(FName(BoneName)) == INDEX_NONE)
					{
						if (!MissingCritical.IsEmpty()) MissingCritical += TEXT(",");
						MissingCritical += BoneName;
					}
				}
				if (!MissingCritical.IsEmpty())
				{
					Error = FString::Printf(TEXT("leader skeleton missing critical bones: %s"), *MissingCritical);
					return false;
				}

				ShellOffsetCm = FMath::Clamp(InShellOffsetCm, 0.0f, 2.0f);

				// ---- decode embedded geometry ----
				TArray<uint8> VertexBytes;
				TArray<uint8> IndexBytes;
				DecodeBase64(ThreeBodyWardrobeData::VertexDataB64, VertexBytes);
				DecodeBase64(ThreeBodyWardrobeData::IndexDataB64, IndexBytes);
				const int32 N = ThreeBodyWardrobeData::NumVerts;
				const int32 NT = ThreeBodyWardrobeData::NumTris;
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
				ClearanceDir.SetNumUninitialized(N);
				UVs.SetNumUninitialized(N);
				Colors.SetNumUninitialized(N);
				VertexSway.SetNumUninitialized(N);
				VertexTile.SetNumUninitialized(N);
				ClothVertexCount = 0;
				RigidVertexCount = 0;
				WeatherVertexCount = 0;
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
					uint32 WeightSum = 0;
					for (int32 K = 0; K < 4; ++K)
					{
						V.J[K] = P[18 + K];
						V.W[K] = P[22 + K];
						WeightSum += V.W[K];
					}
					if (WeightSum == 0)
					{
						Error = FString::Printf(TEXT("vertex %d has zero skin weight"), I);
						return false;
					}
					BasePos[I] = Pos;
					BaseNormal[I] = Nrm;
					const FVector2D UV(ReadU16BE(P + 10) / 65535.0, ReadU16BE(P + 12) / 65535.0);
					UVs[I] = UV;
					Colors[I] = FLinearColor(P[14] / 255.0f, P[15] / 255.0f, P[16] / 255.0f, P[17] / 255.0f);

					// Atlas layout: 4 columns x 2 rows, v=0 top (texture_atlas_layout.json).
					// Cloth / fur / leather get modest outward clearance; rigid bronze/dark hardware stays exact.
					const int32 TileCol = FMath::Clamp(FMath::FloorToInt(static_cast<float>(UV.X) * 4.0f), 0, 3);
					const int32 TileRow = FMath::Clamp(FMath::FloorToInt(static_cast<float>(UV.Y) * 2.0f), 0, 1);
					const int32 Tile = TileRow * 4 + TileCol;
					VertexTile[I] = static_cast<uint8>(Tile);
					float ClearanceScale = 0.0f;
					switch (Tile)
					{
					case 0: ClearanceScale = 0.50f; break; // Robe
					case 1: ClearanceScale = 1.00f; break; // Cloak / cowl (loose outer cloth, largest proxy penetration)
					case 2: ClearanceScale = 0.85f; break; // Hide / fur mantle
					case 3: ClearanceScale = 0.40f; break; // Leather (belt, straps, pouch, boots)
					case 4: ClearanceScale = 0.25f; break; // Wraps (already 6-9 mm off body; keep tight)
					case 5: ClearanceScale = 0.50f; break; // Sash
					default: ClearanceScale = 0.0f; break; // 6 Bronze, 7 Dark (rigid sword/scabbard/fittings)
					}
					ClearanceDir[I] = Nrm * ClearanceScale;
					if (ClearanceScale > 0.0f) ++ClothVertexCount; else ++RigidVertexCount;

					// 荒原做旧：下摆/斗篷下缘/腰带尾/裹缠/兽皮以顶点色叠加泥灰与烟尘，纹理与材质不变。
					float Sway = 0.0f;
					switch (Tile)
					{
					case 0: Sway = 0.55f * FMath::Clamp((44.0f - Pos.Z) / 32.0f, 0.0f, 1.0f); break;
					case 1: Sway = 0.90f * FMath::Clamp((116.0f - Pos.Z) / 28.0f, 0.0f, 1.0f); break;
					case 2: Sway = 0.42f * FMath::Clamp((112.0f - Pos.Z) / 22.0f, 0.0f, 1.0f); break;
					case 4: Sway = 0.10f * FMath::Clamp((40.0f - Pos.Z) / 26.0f, 0.0f, 1.0f); break;
					case 5: Sway = 0.85f * FMath::Clamp((102.0f - Pos.Z) / 42.0f, 0.0f, 1.0f); break;
					default: break;
					}
					VertexSway[I] = Sway;
					if (Sway > 0.02f) ++SwayVertexCount;
					if (Tile <= 5)
					{
						float Hem = FMath::Clamp((30.0f - Pos.Z) / 20.0f, 0.0f, 1.0f);
						if (Tile == 1) Hem = FMath::Max(Hem, FMath::Clamp((103.0f - Pos.Z) / 16.0f, 0.0f, 1.0f) * 0.55f);
						if (Tile == 5) Hem = FMath::Max(Hem, FMath::Clamp((92.0f - Pos.Z) / 30.0f, 0.0f, 1.0f) * 0.80f);
						if (Tile == 4) Hem = FMath::Max(Hem, FMath::Clamp((36.0f - Pos.Z) / 24.0f, 0.0f, 1.0f) * 0.72f);
						const float Hash = FMath::Frac(FMath::Abs(FMath::Sin(Pos.X * 12.9898f + Pos.Y * 78.233f + Pos.Z * 37.719f) * 43758.5453f));
						const float Mottle = 0.82f + 0.18f * Hash;
						float Dirt = Hem * (0.55f + 0.45f * Hash);
						if (Tile == 2) Dirt = FMath::Max(Dirt, 0.10f + 0.10f * Hash); // 兽皮披肩浮尘
						Dirt = FMath::Clamp(Dirt, 0.0f, 0.86f);
						if (Dirt > 0.025f)
						{
							FLinearColor& C = Colors[I];
							C.R = FMath::Clamp(C.R * FMath::Lerp(1.0f, 0.62f * Mottle, Dirt), 0.0f, 1.0f);
							C.G = FMath::Clamp(C.G * FMath::Lerp(1.0f, 0.57f * Mottle, Dirt), 0.0f, 1.0f);
							C.B = FMath::Clamp(C.B * FMath::Lerp(1.0f, 0.50f * Mottle, Dirt), 0.0f, 1.0f);
							++WeatherVertexCount;
						}
					}
					CurPos[I] = Pos + ClearanceDir[I] * ShellOffsetCm;
					CurNormal[I] = Nrm;
				}
				Tris.SetNumUninitialized(NT * 3);
				const uint8* IB = IndexBytes.GetData();
				for (int32 T = 0; T < NT * 3; ++T)
				{
					Tris[T] = static_cast<int32>(ReadU16BE(IB + T * 2));
				}
				for (int32 T = 0; T < NT; ++T)
				{
					if (!BasePos.IsValidIndex(Tris[T * 3 + 0]) || !BasePos.IsValidIndex(Tris[T * 3 + 1]) || !BasePos.IsValidIndex(Tris[T * 3 + 2]))
					{
						Error = FString::Printf(TEXT("triangle %d references out-of-range vertex"), T);
						return false;
					}
				}

				// ---- resolve joint slots against the ACTUAL Bo reference skeleton ----
				const TArray<FTransform>& RefLocal = Ref.GetRefBonePose();
				TArray<FTransform> RefComp;
				RefComp.SetNumUninitialized(RefBoneCount);
				InvRefM.SetNumUninitialized(RefBoneCount);
				for (int32 B = 0; B < RefBoneCount; ++B)
				{
					const int32 Parent = Ref.GetParentIndex(B);
					RefComp[B] = (Parent != INDEX_NONE) ? (RefLocal[B] * RefComp[Parent]) : RefLocal[B];
					InvRefM[B] = RefComp[B].Inverse().ToMatrixWithScale();
				}
				const int32 PelvisBone = InLeader->GetBoneIndex(FName(TEXT("pelvis")));
				if (PelvisBone == INDEX_NONE)
				{
					Error = TEXT("leader skeleton missing pelvis bone");
					return false;
				}
				BoneIndex.SetNumUninitialized(ThreeBodyWardrobeData::NumJointSlots);
				MissingSlots.Reset();
				for (int32 S = 0; S < ThreeBodyWardrobeData::NumJointSlots; ++S)
				{
					const int32 B = InLeader->GetBoneIndex(FName(ThreeBodyWardrobeData::JointNames[S]));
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
				if (MissingSlots.Num() > MaxMissingJointSlots)
				{
					Error = FString::Printf(TEXT("leader skeleton missing too many wardrobe joint slots missing=%d max=%d (expected official Bo skeleton)"),
						MissingSlots.Num(), MaxMissingJointSlots);
					return false;
				}
				// 可选专属权重覆写：只替换部分顶点关节槽/权重字节（数据文件见 Stage/BoGarmentFit）。
				{
					bool bWeightOverrideFile = false;
					FString WeightOverrideDetail;
					const bool bWeightOverrideApplied = TryApplyWeightOverride(Verts, N, ThreeBodyWardrobeData::NumJointSlots, bWeightOverrideFile, WeightOverrideDetail);
					if (bWeightOverrideApplied)
					{
						UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWardrobe: WEIGHT_OVERRIDE applied %s"), *WeightOverrideDetail);
					}
					else if (bWeightOverrideFile)
					{
						UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWardrobe: WEIGHT_OVERRIDE rejected %s; keeping embedded baseline weights"), *WeightOverrideDetail);
					}
					else
					{
						UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWardrobe: WEIGHT_OVERRIDE %s; keeping embedded baseline weights"), *WeightOverrideDetail);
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

				// 追加细节使用真实 head 骨槽（附着头带/束发绳尾）；若缺 head 则回退到 neck_01/骨盆槽。
				const int32 HeadBoneIdx = InLeader->GetBoneIndex(FName(TEXT("head")));
				if (HeadBoneIdx != INDEX_NONE)
				{
					ExtraHeadSlot = BoneIndex.Add(HeadBoneIdx);
				}
				else
				{
					ExtraHeadSlot = BoneIndex.IsValidIndex(6) ? 6 : PelvisBone;
				}
				AppendCharacterDetails(ExtraHeadSlot);
				const int32 TotalN = BasePos.Num();
				const int32 TotalTris = Tris.Num() / 3;

				// ---- static vertex tangents from UV derivatives ----
				TArray<FVector> TanAcc;
				TArray<FVector> BitAcc;
				TanAcc.Init(FVector::ZeroVector, TotalN);
				BitAcc.Init(FVector::ZeroVector, TotalN);
				for (int32 T = 0; T < TotalTris; ++T)
				{
					const int32 I0 = Tris[T * 3 + 0], I1 = Tris[T * 3 + 1], I2 = Tris[T * 3 + 2];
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
				Tangents.SetNumUninitialized(TotalN);
				for (int32 I = 0; I < TotalN; ++I)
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
				NewProc->bAutoActivate = false;
				NewProc->bUseAsyncCooking = false;
				NewProc->SetCanEverAffectNavigation(false);
				NewProc->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				NewProc->SetGenerateOverlapEvents(false);
				NewProc->SetSimulatePhysics(false);
				NewProc->SetEnableGravity(false);
				NewProc->SetNotifyRigidBodyCollision(false);
				NewProc->SetCastShadow(true);
				NewProc->SetVisibility(bVisible);
				NewProc->CreateMeshSection_LinearColor(0, CurPos, Tris, CurNormal, UVs, Colors, Tangents, false, false);
				(void)NewProc->SetBoundsScale(2.0f);

				UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, MaterialPath);
				if (!Mat)
				{
					bUsingFallbackMaterial = true;
					if (UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, FallbackMaterialPath))
					{
						UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Base, InOwner);
						if (MID)
						{
							MID->SetVectorParameterValue(FName(TEXT("Color")), FLinearColor(0.17f, 0.14f, 0.11f, 1.0f));
							Mat = MID;
						}
					}
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWardrobe: MATERIAL_FALLBACK primary=%s fallback=%s reason=primary_missing run_import_script=Stage/Wardrobe/Scripts/import_bo_wardrobe_ue.py"),
						MaterialPath, FallbackMaterialPath);
				}
				if (Mat)
				{
					NewProc->SetMaterial(0, Mat);
				}
				Proc = NewProc;
				SkinM.SetNumUninitialized(BoneIndex.Num());
				TickerHandle = FTSTicker::GetCoreTicker().AddTicker(TEXT("ThreeBodyBoWardrobe"), 0.0f,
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
				// 同一帧跟随：注册在真实 Body 骨骼最终化之后（SkeletalMeshComponent::FinalizeBoneTransform -> OnBoneTransformsFinalizedMC），
				// 衣层使用与本帧渲染完全一致的组件空间骨姿态，不再被 CoreTicker 拖到帧末/下一帧。
				BoneFinalizedHandle = InLeader->RegisterOnBoneTransformsFinalizedDelegate(
					FOnBoneTransformsFinalizedMultiCast::FDelegate::CreateLambda([Weak = AsWeak()]()
					{
						if (TSharedPtr<FBoWardrobeRuntime> P = Weak.Pin())
						{
							P->OnBoneTransformsFinalized();
						}
					}));
				bInitialized = true;
				// Immediate first pose sync so the first rendered frame is already attached to the idle pose,
				// never the bind/reference pose.
				UpdateCloth(0.0f);
				FString MissingNames;
				for (int32 S = 0; S < MissingSlots.Num() && S < 12; ++S)
				{
					if (S > 0) MissingNames += TEXT(",");
					MissingNames += ThreeBodyWardrobeData::JointNames[MissingSlots[S]];
				}
				const FString AppliedMaterialPath = Mat ? Mat->GetPathName() : FString(TEXT("None"));
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWardrobe: attached Bo wardrobe verts=%d tris=%d baseVerts=%d baseTris=%d extraVerts=%d extraTris=%d weatherVerts=%d swayVerts=%d joints=%d missingJoints=%d skeleton=%s refBones=%d shellMaxCm=%.2f clothVerts=%d rigidVerts=%d updateHz=%.1f material=%s fallbackMat=%d update_mode=%s"),
					TotalN, TotalTris, N, NT, ExtraVertexCount, ExtraTriCount, WeatherVertexCount, SwayVertexCount,
					BoneIndex.Num(), MissingSlots.Num(), *SkeletonPath, RefBoneCount,
					ShellOffsetCm, ClothVertexCount, RigidVertexCount, UpdateHz, *AppliedMaterialPath, bUsingFallbackMaterial ? 1 : 0,
					BoneFinalizedHandle.IsValid() ? TEXT("bone_finalized") : TEXT("ticker_fallback"));
				UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWardrobe: UPDATE_MODE bone_finalized=%d ticker_fallback=%d updateHz=%.1f"),
					BoneFinalizedHandle.IsValid() ? 1 : 0, BoneFinalizedHandle.IsValid() ? 0 : 1, UpdateHz);
				if (MissingSlots.Num() > 0)
				{
					UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWardrobe: %d wardrobe joint slots missing from Bo body skeleton; fallback=pelvis slots=%s"),
						MissingSlots.Num(), *MissingNames);
				}
				return true;
			}

			bool Tick(float DeltaTime)
			{
				if (!bInitialized || !World.IsValid() || !Leader.IsValid() || !Proc.IsValid())
				{
					if (!IsEngineExitRequested())
					{
						UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWardrobe: runtime invalid world=%s leader=%s proc=%s; detaching"),
							World.IsValid() ? TEXT("ok") : TEXT("lost"),
							Leader.IsValid() ? TEXT("ok") : TEXT("lost"),
							Proc.IsValid() ? TEXT("ok") : TEXT("lost"));
					}
					return false;
				}
				USkeletalMeshComponent* L = Leader.Get();
				if (!L->IsVisible())
				{
					bNeedsRefreshOnVisible = true;
					return true;
				}
				if (!bVisible || bPaused)
				{
					return true;
				}
				AnimTime += FMath::Clamp(DeltaTime, 0.0f, 0.1f);
				if (BoneFinalizedHandle.IsValid())
				{
					// 衣层由 OnBoneTransformsFinalized 每帧同帧刷新；Ticker 只负责推进 AnimTime 与生命周期/可见性检查。
					return true;
				}
				if (bNeedsRefreshOnVisible)
				{
					bNeedsRefreshOnVisible = false;
					bForceUpdate = true;
					Accum = 0.0f;
				}
				const float Interval = (UpdateHz > 0.0f) ? (1.0f / UpdateHz) : 0.0f;
				Accum += FMath::Clamp(DeltaTime, 0.0f, 0.1f);
				if (!bForceUpdate && Interval > 0.0f && Accum < Interval)
				{
					return true;
				}
				Accum = 0.0f;
				bForceUpdate = false;
				UpdateCloth(AnimTime);
				return true;
			}

			/** 真实 Body 本帧骨骼姿态最终化后的回调：与渲染用骨姿态同帧刷新衣层。 */
			void OnBoneTransformsFinalized()
			{
				if (!bInitialized || bPaused || !bVisible) return;
				USkeletalMeshComponent* L = Leader.Get();
				if (!L || !L->IsVisible())
				{
					bNeedsRefreshOnVisible = true;
					return;
				}
				bNeedsRefreshOnVisible = false;
				bForceUpdate = false;
				Accum = 0.0f;
				UpdateCloth(AnimTime);
			}

			void UpdateCloth(float TimeSeconds)
			{
				USkeletalMeshComponent* L = Leader.Get();
				UProceduralMeshComponent* P = Proc.Get();
				if (!L || !P) return;
				const TArray<FTransform>& Pose = L->GetComponentSpaceTransforms();
				const int32 NB = Pose.Num();
				if (NB <= 0 || InvRefM.Num() == 0) return;
				const int32 NumSlots = BoneIndex.Num();
				if (SkinM.Num() != NumSlots)
				{
					SkinM.SetNumUninitialized(NumSlots);
				}
				for (int32 S = 0; S < NumSlots; ++S)
				{
					const int32 B = BoneIndex[S];
					if (B >= 0 && B < NB && B < InvRefM.Num() && !Pose[B].ContainsNaN())
					{
						// UE FMatrix is row-vector: bind -> bone local -> current pose = InvRef * Pose
						// (engine SkeletalRender.cpp: ReferenceToLocal = RefBasesInvMatrix * ComponentTransform).
						SkinM[S] = InvRefM[B] * Pose[B].ToMatrixWithScale();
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
					const FVector SrcPos = BasePos[I] + ClearanceDir[I] * ShellOffsetCm;
					FVector OutP = FVector::ZeroVector;
					FVector OutN = FVector::ZeroVector;
					for (int32 K = 0; K < 4; ++K)
					{
						const uint8 Wb = V.W[K];
						if (Wb == 0) continue;
						const float Wf = Wb * (1.0f / 255.0f);
						const FMatrix& M = SkinM[V.J[K]];
						OutP += M.TransformPosition(SrcPos) * Wf;
						OutN += M.TransformVector(V.Normal) * Wf;
					}
					if (VertexSway.IsValidIndex(I) && VertexSway[I] > 0.001f)
					{
						const float S = VertexSway[I];
						const float Ph = BasePos[I].X * 0.07f + BasePos[I].Y * 0.05f + BasePos[I].Z * 0.11f;
						// 低频阵风 + 轻微高频抖动：下摆/斗篷/腰带尾/束发绳尾随 Bo 姿态次级运动。
						OutP.X += S * (0.95f * FMath::Sin(TimeSeconds * 1.65f + Ph) + 0.30f * FMath::Sin(TimeSeconds * 3.20f + Ph * 1.7f));
						OutP.Y += S * (0.60f * FMath::Sin(TimeSeconds * 1.10f + Ph * 0.8f + 1.2f));
						OutP.Z += S * (0.20f * FMath::Sin(TimeSeconds * 2.40f + Ph * 1.3f));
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
				if (bVisible != bInVisible)
				{
					bVisible = bInVisible;
					bForceUpdate = true;
					Accum = 0.0f;
				}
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

			void SetShellOffsetCm(float InCm)
			{
				ShellOffsetCm = FMath::Clamp(InCm, 0.0f, 2.0f);
				bForceUpdate = true;
				Accum = 0.0f;
			}

			void Shutdown()
			{
				if (BoneFinalizedHandle.IsValid())
				{
					if (!IsEngineExitRequested())
					{
						if (USkeletalMeshComponent* L = Leader.Get())
						{
							if (IsValid(L))
							{
								L->UnregisterOnBoneTransformsFinalizedDelegate(BoneFinalizedHandle);
							}
						}
					}
					BoneFinalizedHandle.Reset();
				}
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

		// Definition used by the ticker lambda (declared above in the same namespace).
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

	/** 将 Bo 服饰与带鞘青铜短剑挂到真实 MetaHuman Bo 身体骨架网格上。成功返回 true。
	 *  ShellOffsetCm 为最大布料外扩量（默认 1.0cm，按图集分区缩放；铜/深色硬件为 0）。 */
	inline bool AttachToBo(AActor* OwnerActor, USkeletalMeshComponent* BoBodyMesh, float ShellOffsetCm = 1.0f)
	{
		if (!OwnerActor || !BoBodyMesh || !BoBodyMesh->GetWorld())
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWardrobe: AttachToBo failed reason=invalid_owner_body_or_world owner=%s body=%s"),
				OwnerActor ? TEXT("ok") : TEXT("null"), BoBodyMesh ? TEXT("ok") : TEXT("null"));
			return false;
		}
		const uint32 WorldId = BoBodyMesh->GetWorld()->GetUniqueID();
		Internal::DetachId(WorldId);
		TSharedPtr<Internal::FBoWardrobeRuntime> Runtime = MakeShared<Internal::FBoWardrobeRuntime>();
		if (!Runtime->Init(OwnerActor, BoBodyMesh, ShellOffsetCm))
		{
			UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWardrobe: AttachToBo failed reason=%s body=%s"), *Runtime->Error, *BoBodyMesh->GetName());
			Runtime->Shutdown();
			return false;
		}
		Internal::GetRuntimes().Add(WorldId, Runtime);
		return true;
	}

	/** 分离并销毁本世界 Bo 的服饰组件（幂等）。 */
	inline void Detach(UWorld* World)
	{
		if (!World) return;
		const uint32 WorldId = World->GetUniqueID();
		const bool bHad = Internal::GetRuntimes().Contains(WorldId);
		Internal::DetachId(WorldId);
		if (bHad && !IsEngineExitRequested())
		{
			UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWardrobe: detached world=%s"), *World->GetName());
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
		if (TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID()))
		{
			R->SetVisible(bVisible);
		}
	}

	/** 暂停/恢复逐帧蒙皮更新（角色静止/被冻结时省 CPU）。 */
	inline void SetPaused(UWorld* World, bool bPaused)
	{
		if (!World) return;
		if (TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID()))
		{
			R->SetPaused(bPaused);
		}
	}

	/** 修改蒙皮刷新率（默认 30Hz；0 表示每帧 Ticker 都刷新）。 */
	inline void SetUpdateRateHz(UWorld* World, float Hz)
	{
		if (!World) return;
		if (TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID()))
		{
			R->SetUpdateRateHz(Hz);
		}
	}

	/** 调整贴合外扩最大量（cm，0=关闭；默认 1.0，按布料/皮革/金属分区缩放；越界自动钳制 0..2）。 */
	inline void SetShellOffsetCm(UWorld* World, float Cm)
	{
		if (!World) return;
		if (TSharedPtr<Internal::FBoWardrobeRuntime> R = Internal::GetRuntimes().FindRef(World->GetUniqueID()))
		{
			R->SetShellOffsetCm(Cm);
		}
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

#endif // THREEBODY_BO_WARDROBE_INL
