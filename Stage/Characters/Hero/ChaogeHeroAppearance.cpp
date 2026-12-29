#include "ChaogeHeroAppearance.h"
#include "ChaogeCharacter.h"
#include "ChaogeMath.h"
#include "ChaogeUE5.h"

#include "ProceduralMeshComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/World.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/UObjectGlobals.h"

// 独立命名空间：unity build 会把多个 cpp 合并到同一翻译单元，匿名命名空间不能阻止重名冲突。
namespace ChaogeHeroDetail
{
	constexpr float K_PI = 3.14159265358979323846f;
	constexpr float K_TWO_PI = 6.28318530717958647692f;
	constexpr float K_RAD2DEG = 57.2957795130823208768f;
	constexpr float K_DEG2RAD = 0.01745329251994329577f;

	// 行旅者配色：深青外袍 / 赭红披肩 / 朱红发带与垂带 / 皮革与旧铜 / 暖色蒙皮。
	namespace Col
	{
		constexpr uint32 Coat = 0x244A56;
		constexpr uint32 CoatLining = 0x142B33;
		constexpr uint32 Mantle = 0x8F4C32;
		constexpr uint32 MantleLining = 0x4B2B22;
		constexpr uint32 Tunic = 0x8B7962;
		constexpr uint32 TunicLining = 0x463B30;
		constexpr uint32 Cowl = 0xB29B77;
		constexpr uint32 Sash = 0xA27646;
		constexpr uint32 SashRed = 0xA54531;
		constexpr uint32 SashRedLining = 0x55261E;
		constexpr uint32 LeatherDark = 0x3A281E;
		constexpr uint32 LeatherMid = 0x5B3E2A;
		constexpr uint32 LeatherLight = 0x765337;
		constexpr uint32 Brass = 0xB68A4D;
		constexpr uint32 Skin = 0xC18F6B;
		constexpr uint32 SkinShade = 0xA8785C;
		constexpr uint32 Hair = 0x1D1614;
		constexpr uint32 HairCoil = 0x30231D;
		constexpr uint32 EyeWhite = 0xDFD2BD;
		constexpr uint32 EyeDark = 0x1B120F;
		constexpr uint32 Trousers = 0x2B2C31;
		constexpr uint32 Boot = 0x35251C;
		constexpr uint32 BootSole = 0x1B1613;
		constexpr uint32 LegWrap = 0x9B886C;
		constexpr uint32 Blanket = 0x8C7552;
		constexpr uint32 Parchment = 0xC6AC84;
		constexpr uint32 ParchmentDark = 0x8B6E4E;
		constexpr uint32 Hide = 0x92704F;
		constexpr uint32 HideLining = 0x55402F;
	}

	FORCEINLINE float Smooth01(float X)
	{
		X = FMath::Clamp(X, 0.0f, 1.0f);
		return X * X * (3.0f - 2.0f * X);
	}

	FORCEINLINE float Damp(float Current, float Target, float Dt, float Rate)
	{
		const float A = 1.0f - FMath::Exp(-Rate * FMath::Max(0.0f, Dt));
		return Current + (Target - Current) * A;
	}

	FORCEINLINE FVector DampVector(const FVector& Current, const FVector& Target, float Dt, float Rate)
	{
		const float A = 1.0f - FMath::Exp(-Rate * FMath::Max(0.0f, Dt));
		return Current + (Target - Current) * A;
	}

	FORCEINLINE float SignedPow(float X, float E)
	{
		return (X >= 0.0f ? 1.0f : -1.0f) * FMath::Pow(FMath::Abs(X), E);
	}

	FORCEINLINE float AngleDeltaDeg(float FromDeg, float ToDeg)
	{
		float D = FMath::Fmod(ToDeg - FromDeg + 540.0f, 360.0f);
		if (D < 0.0f) D += 360.0f;
		return D - 180.0f;
	}

	// ============================================================================
	// 基础网格构建器。UE5.9 的正面绕序以 GenerateBoxMesh 为准：
	// 正面三角形法线 = Cross(P[C]-P[A], P[B]-P[A])（从外侧看为顺时针）。所有三角形按外法线提示自动定向。
	// ============================================================================

	struct FMeshBuilder
	{
		TArray<FVector> Pos;
		TArray<int32> Tris;
		TArray<FVector> Normals;
		TArray<FVector2D> UVs;
		TArray<FLinearColor> Colors;
		TArray<FProcMeshTangent> Tangents;

		int32 AddV(const FVector& P, const FVector2D& UV = FVector2D::ZeroVector)
		{
			const int32 Index = Pos.Add(P);
			UVs.Add(UV);
			return Index;
		}

		void AddTri(int32 A, int32 B, int32 C, const FVector& Outward)
		{
			if (A == B || B == C || A == C) return;
			const FVector P0 = Pos[A];
			const FVector FrontN = FVector::CrossProduct(Pos[C] - P0, Pos[B] - P0);
			if (FrontN.SizeSquared() < 1.0e-12f) return;
			if (FVector::DotProduct(FrontN, Outward) < 0.0f)
			{
				Swap(B, C);
			}
			Tris.Add(A);
			Tris.Add(B);
			Tris.Add(C);
		}

		void AddQuad(int32 A, int32 B, int32 C, int32 D, const FVector& Outward)
		{
			AddTri(A, B, C, Outward);
			AddTri(A, C, D, Outward);
		}

		void Finalize()
		{
			Normals.Init(FVector::ZeroVector, Pos.Num());
			for (int32 I = 0; I + 2 < Tris.Num(); I += 3)
			{
				const int32 A = Tris[I], B = Tris[I + 1], C = Tris[I + 2];
				const FVector N = FVector::CrossProduct(Pos[C] - Pos[A], Pos[B] - Pos[A]);
				Normals[A] += N;
				Normals[B] += N;
				Normals[C] += N;
			}
			for (FVector& N : Normals)
			{
				if (!N.Normalize())
				{
					N = FVector::UpVector;
				}
			}
			Colors.Init(FLinearColor::White, Pos.Num());
			Tangents.Init(FProcMeshTangent(1.0f, 0.0f, 0.0f), Pos.Num());
		}
	};

	struct FLoftRing
	{
		float Z = 0.0f;
		float Rx = 0.1f;
		float Ry = 0.1f;
		float Cx = 0.0f;
		float Cy = 0.0f;
		float FoldAmp = 0.0f;
		float FoldPhase = 0.0f;
	};

	struct FFootRing
	{
		float X = 0.0f;
		float Cy = 0.0f;
		float Cz = 0.0f;
		float Ry = 0.04f;
		float Rz = 0.04f;
		float FoldAmp = 0.0f;
	};

	void AddVerticalLoft(FMeshBuilder& B, const TArray<FLoftRing>& Rings, int32 Segments, float FoldFreq, bool bCapTop = false, bool bCapBottom = false)
	{
		const int32 NumRings = Rings.Num();
		if (NumRings < 2 || Segments < 3) return;
		const int32 Cols = Segments + 1;
		TArray<FVector> Hints;
		Hints.Reserve(NumRings * Cols);
		for (int32 R = 0; R < NumRings; ++R)
		{
			const FLoftRing& Ring = Rings[R];
			for (int32 J = 0; J < Cols; ++J)
			{
				const float A = K_TWO_PI * static_cast<float>(J) / static_cast<float>(Segments);
				const float Fold = 1.0f + Ring.FoldAmp * FMath::Sin(FoldFreq * A + Ring.FoldPhase);
				const FVector P(Ring.Cx + FMath::Cos(A) * Ring.Rx * Fold, Ring.Cy + FMath::Sin(A) * Ring.Ry * Fold, Ring.Z);
				B.AddV(P, FVector2D(static_cast<float>(J) / Segments, static_cast<float>(R) / (NumRings - 1)));
				Hints.Add(FVector(FMath::Cos(A), FMath::Sin(A), 0.0f));
			}
		}
		for (int32 R = 0; R + 1 < NumRings; ++R)
		{
			for (int32 J = 0; J < Segments; ++J)
			{
				const int32 A = R * Cols + J;
				const int32 Bv = A + 1;
				const int32 C = Bv + Cols;
				const int32 D = A + Cols;
				const FVector H = (Hints[A] + Hints[Bv] + Hints[C] + Hints[D]).GetSafeNormal();
				B.AddQuad(A, Bv, C, D, H.IsNearlyZero() ? FVector::UpVector : H);
			}
		}
		// 封口法线按“末环相对相邻环 / 首环相对相邻环”的实际方向判定，兼容环倒序（肩→肘、腕→指尖）排列。
		if (bCapTop)
		{
			const FLoftRing& Last = Rings.Last();
			const FLoftRing& Prev = Rings[NumRings - 2];
			FVector CapDir(Last.Cx - Prev.Cx, Last.Cy - Prev.Cy, Last.Z - Prev.Z);
			if (!CapDir.Normalize()) CapDir = FVector::UpVector;
			const int32 Center = B.AddV(FVector(Last.Cx, Last.Cy, Last.Z), FVector2D(0.5f, 0.5f));
			const int32 RowStart = (NumRings - 1) * Cols;
			for (int32 J = 0; J < Segments; ++J)
			{
				B.AddTri(Center, RowStart + J, RowStart + J + 1, CapDir);
			}
		}
		if (bCapBottom)
		{
			const FLoftRing& First = Rings[0];
			const FLoftRing& Next = Rings[1];
			FVector CapDir(First.Cx - Next.Cx, First.Cy - Next.Cy, First.Z - Next.Z);
			if (!CapDir.Normalize()) CapDir = FVector(0.0f, 0.0f, -1.0f);
			const int32 Center = B.AddV(FVector(First.Cx, First.Cy, First.Z), FVector2D(0.5f, 0.5f));
			for (int32 J = 0; J < Segments; ++J)
			{
				B.AddTri(Center, J, J + 1, CapDir);
			}
		}
	}

	void AddLoftAlongX(FMeshBuilder& B, const TArray<FFootRing>& Rings, int32 Segments, float FoldFreq, bool bCapStart, bool bCapEnd)
	{
		const int32 NumRings = Rings.Num();
		if (NumRings < 2 || Segments < 3) return;
		const int32 Cols = Segments + 1;
		TArray<FVector> Hints;
		Hints.Reserve(NumRings * Cols);
		const float XMin = Rings[0].X;
		const float XMax = Rings.Last().X;
		const float XSpan = FMath::Max(0.001f, XMax - XMin);
		for (int32 R = 0; R < NumRings; ++R)
		{
			const FFootRing& Ring = Rings[R];
			for (int32 J = 0; J < Cols; ++J)
			{
				const float A = K_TWO_PI * static_cast<float>(J) / static_cast<float>(Segments);
				const float Fold = 1.0f + Ring.FoldAmp * FMath::Sin(FoldFreq * A + Ring.X * 21.0f);
				const FVector P(Ring.X, Ring.Cy + FMath::Cos(A) * Ring.Ry * Fold, Ring.Cz + FMath::Sin(A) * Ring.Rz * Fold);
				B.AddV(P, FVector2D((Ring.X - XMin) / XSpan, static_cast<float>(J) / Segments));
				Hints.Add(FVector(0.0f, FMath::Cos(A), FMath::Sin(A)));
			}
		}
		for (int32 R = 0; R + 1 < NumRings; ++R)
		{
			for (int32 J = 0; J < Segments; ++J)
			{
				const int32 A = R * Cols + J;
				const int32 Bv = A + 1;
				const int32 C = Bv + Cols;
				const int32 D = A + Cols;
				const FVector H = (Hints[A] + Hints[Bv] + Hints[C] + Hints[D]).GetSafeNormal();
				B.AddQuad(A, Bv, C, D, H.IsNearlyZero() ? FVector::UpVector : H);
			}
		}
		if (bCapStart)
		{
			const FFootRing& F = Rings[0];
			const int32 Center = B.AddV(FVector(F.X, F.Cy, F.Cz), FVector2D(0.0f, 0.5f));
			for (int32 J = 0; J < Segments; ++J)
			{
				B.AddTri(Center, J, J + 1, FVector(-1.0f, 0.0f, 0.0f));
			}
		}
		if (bCapEnd)
		{
			const FFootRing& L = Rings.Last();
			const int32 Center = B.AddV(FVector(L.X, L.Cy, L.Cz), FVector2D(1.0f, 0.5f));
			const int32 RowStart = (NumRings - 1) * Cols;
			for (int32 J = 0; J < Segments; ++J)
			{
				B.AddTri(Center, RowStart + J, RowStart + J + 1, FVector(1.0f, 0.0f, 0.0f));
			}
		}
	}

	/** 超椭球：ExpXY=ExpZ=1 为椭球；0.42~0.5 为圆角皮袋/皮囊。 */
	void AddSuperEllipsoid(FMeshBuilder& B, const FVector& Center, const FVector& Radii, const FRotator& Rot, int32 Segments, int32 Rings, float ExpXY = 1.0f, float ExpZ = 1.0f)
	{
		if (Segments < 3 || Rings < 2) return;
		const int32 Cols = Segments + 1;
		TArray<FVector> Hints;
		Hints.Reserve((Rings + 1) * Cols);
		for (int32 I = 0; I <= Rings; ++I)
		{
			const float Lat = -0.5f * K_PI + K_PI * static_cast<float>(I) / static_cast<float>(Rings);
			const float Cl = FMath::Cos(Lat);
			const float Sl = FMath::Sin(Lat);
			for (int32 J = 0; J < Cols; ++J)
			{
				const float Lon = K_TWO_PI * static_cast<float>(J) / static_cast<float>(Segments);
				const float Ux = Cl * FMath::Cos(Lon);
				const float Uy = Cl * FMath::Sin(Lon);
				const float Uz = Sl;
				const FVector Local(SignedPow(Ux, ExpXY) * Radii.X, SignedPow(Uy, ExpXY) * Radii.Y, SignedPow(Uz, ExpZ) * Radii.Z);
				B.AddV(Center + Rot.RotateVector(Local), FVector2D(static_cast<float>(J) / Segments, static_cast<float>(I) / Rings));
				FVector Hint = Rot.RotateVector(FVector(Ux, Uy, Uz));
				Hints.Add(Hint.IsNearlyZero() ? FVector::UpVector : Hint.GetSafeNormal());
			}
		}
		for (int32 I = 0; I < Rings; ++I)
		{
			for (int32 J = 0; J < Segments; ++J)
			{
				const int32 A = I * Cols + J;
				const int32 Bv = A + 1;
				const int32 C = Bv + Cols;
				const int32 D = A + Cols;
				FVector H = (Hints[A] + Hints[Bv] + Hints[C] + Hints[D]);
				if (!H.Normalize()) H = FVector::UpVector;
				B.AddQuad(A, Bv, C, D, H);
			}
		}
	}

	void AddEllipsoid(FMeshBuilder& B, const FVector& Center, const FVector& Radii, const FRotator& Rot, int32 Segments = 8, int32 Rings = 5)
	{
		AddSuperEllipsoid(B, Center, Radii, Rot, Segments, Rings, 1.0f, 1.0f);
	}

	void AddCylinderBetween(FMeshBuilder& B, const FVector& P0, const FVector& P1, float R0, float R1, int32 Sides, bool bCap0 = true, bool bCap1 = true)
	{
		if (Sides < 3) return;
		FVector Axis = P1 - P0;
		if (!Axis.Normalize()) return;
		const FVector Ref = FMath::Abs(Axis.Z) < 0.9f ? FVector(0.0f, 0.0f, 1.0f) : FVector(0.0f, 1.0f, 0.0f);
		FVector U = FVector::CrossProduct(Axis, Ref);
		if (!U.Normalize()) U = FVector(1.0f, 0.0f, 0.0f);
		const FVector V = FVector::CrossProduct(Axis, U).GetSafeNormal();
		const int32 Cols = Sides + 1;
		TArray<int32> Ring0;
		TArray<int32> Ring1;
		Ring0.Reserve(Cols);
		Ring1.Reserve(Cols);
		TArray<FVector> Hints;
		Hints.Reserve(Cols * 2);
		for (int32 J = 0; J < Cols; ++J)
		{
			const float A = K_TWO_PI * static_cast<float>(J) / static_cast<float>(Sides);
			const FVector Radial = U * FMath::Cos(A) + V * FMath::Sin(A);
			Ring0.Add(B.AddV(P0 + Radial * R0, FVector2D(static_cast<float>(J) / Sides, 0.0f)));
			Ring1.Add(B.AddV(P1 + Radial * R1, FVector2D(static_cast<float>(J) / Sides, 1.0f)));
			Hints.Add(Radial);
			Hints.Add(Radial);
		}
		for (int32 J = 0; J < Sides; ++J)
		{
			const FVector H = (Hints[J * 2] + Hints[J * 2 + 1]).GetSafeNormal();
			B.AddQuad(Ring0[J], Ring0[J + 1], Ring1[J + 1], Ring1[J], H.IsNearlyZero() ? FVector::UpVector : H);
		}
		if (bCap0)
		{
			const int32 Center = B.AddV(P0, FVector2D(0.5f, 0.0f));
			for (int32 J = 0; J < Sides; ++J) B.AddTri(Center, Ring0[J], Ring0[J + 1], -Axis);
		}
		if (bCap1)
		{
			const int32 Center = B.AddV(P1, FVector2D(0.5f, 1.0f));
			for (int32 J = 0; J < Sides; ++J) B.AddTri(Center, Ring1[J], Ring1[J + 1], Axis);
		}
	}

	struct FMeshSectionData
	{
		uint32 Hex = 0;
		FMeshBuilder Mesh;
	};

	FMeshBuilder& GetSection(TArray<FMeshSectionData>& Sections, uint32 Hex)
	{
		for (FMeshSectionData& S : Sections)
		{
			if (S.Hex == Hex) return S.Mesh;
		}
		FMeshSectionData& NewSection = Sections.AddDefaulted_GetRef();
		NewSection.Hex = Hex;
		return NewSection.Mesh;
	}

	// ============================================================================
	// 程序化布料：固定拓扑 + 每帧顶点更新。每块布为双面壳体（外层布料 / 内衬），
	// 用阻尼后的速度、风、步幅弹跳与波相驱动，禁止向身体内部穿插。开销约 500 顶点/帧。
	// ============================================================================

	struct FClothVert
	{
		FVector BasePos = FVector::ZeroVector;
		FVector BaseN = FVector::UpVector;
		float U = 0.0f;
		float V = 0.0f;
		float W = 0.0f;
		float Piece = 0.0f;
	};

	struct FClothPiece
	{
		TArray<FClothVert> Verts;
		TArray<int32> OuterTris;
		TArray<int32> InnerTris;
		TArray<FVector2D> UVs;
		TArray<FLinearColor> Colors;
		TArray<FProcMeshTangent> Tangents;
		TArray<FVector> WorkPos;
		TArray<FVector> WorkN;
		TArray<FVector> WorkInnerPos;
		TArray<FVector> WorkInnerN;
		UProceduralMeshComponent* Comp = nullptr;

		float TrailGain = 0.045f;
		float WindGain = 0.07f;
		float LiftGain = 0.35f;
		float WaveAmp = 0.011f;
		float WaveSpeed = 1.0f;
		float WaveFreqU = 6.0f;
		float WaveFreqV = 2.0f;
		float TangentialAmp = 0.0f;
		float Seed = 0.0f;
		float InnerOffset = 0.007f;
		bool bClampForScroll = false;
	};

	struct FClothContext
	{
		FVector VelLocal = FVector::ZeroVector;
		FVector WindLocal = FVector::ZeroVector;
		float CarryAlpha = 0.0f;
		float SpeedNorm = 0.0f;
		float GaitPhase = 0.0f;
		float WavePhase = 0.0f;
	};

	void AddClothTri(FClothPiece& P, int32 A, int32 B, int32 C, const FVector& Hint)
	{
		if (A == B || B == C || A == C) return;
		const FVector P0 = P.Verts[A].BasePos;
		const FVector FrontN = FVector::CrossProduct(P.Verts[C].BasePos - P0, P.Verts[B].BasePos - P0);
		if (FrontN.SizeSquared() < 1.0e-12f) return;
		if (FVector::DotProduct(FrontN, Hint) < 0.0f)
		{
			Swap(B, C);
		}
		P.OuterTris.Add(A);
		P.OuterTris.Add(B);
		P.OuterTris.Add(C);
	}

	template <typename FEvaluate>
	void AddClothGrid(FClothPiece& P, int32 NumU, int32 NumV, FEvaluate&& Evaluate)
	{
		const int32 Start = P.Verts.Num();
		TArray<FVector> Hints;
		Hints.Reserve(NumU * NumV);
		for (int32 IV = 0; IV < NumV; ++IV)
		{
			for (int32 IU = 0; IU < NumU; ++IU)
			{
				FClothVert Vtx;
				FVector Hint(0.0f, 0.0f, 1.0f);
				Evaluate(IU, IV, Vtx, Hint);
				P.Verts.Add(Vtx);
				Hints.Add(Hint.IsNearlyZero() ? FVector::UpVector : Hint.GetSafeNormal());
			}
		}
		for (int32 IV = 0; IV + 1 < NumV; ++IV)
		{
			for (int32 IU = 0; IU + 1 < NumU; ++IU)
			{
				const int32 A = IV * NumU + IU;
				const int32 Bv = A + 1;
				const int32 D = A + NumU;
				const int32 C = D + 1;
				const FVector H = (Hints[A] + Hints[Bv] + Hints[C] + Hints[D]);
				const FVector HintN = H.IsNearlyZero() ? FVector::UpVector : H.GetSafeNormal();
				AddClothTri(P, Start + A, Start + Bv, Start + C, HintN);
				AddClothTri(P, Start + A, Start + C, Start + D, HintN);
			}
		}
	}

	void AccumulateNormals(const TArray<FVector>& Pos, const TArray<int32>& Tris, TArray<FVector>& OutNormals)
	{
		OutNormals.Init(FVector::ZeroVector, Pos.Num());
		for (int32 I = 0; I + 2 < Tris.Num(); I += 3)
		{
			const int32 A = Tris[I], B = Tris[I + 1], C = Tris[I + 2];
			const FVector N = FVector::CrossProduct(Pos[C] - Pos[A], Pos[B] - Pos[A]);
			OutNormals[A] += N;
			OutNormals[B] += N;
			OutNormals[C] += N;
		}
	}

	void EvaluateClothBuffers(FClothPiece& P, const FClothContext& Ctx)
	{
		const int32 Num = P.Verts.Num();
		TArray<FVector> BasePos;
		BasePos.SetNumUninitialized(Num);
		for (int32 I = 0; I < Num; ++I)
		{
			const FClothVert& Vtx = P.Verts[I];
			BasePos[I] = Vtx.BasePos;
			const float W = Vtx.W;
			const FVector N = Vtx.BaseN;
			FVector Disp = FVector::ZeroVector;

			FVector Trail = -Ctx.VelLocal * (P.TrailGain * W);
			const float TrailN = FVector::DotProduct(Trail, N);
			if (TrailN < 0.0f) Trail -= N * (TrailN * 0.94f);
			Disp += Trail;

			FVector Wind = Ctx.WindLocal * (P.WindGain * W);
			const float WindN = FVector::DotProduct(Wind, N);
			if (WindN < 0.0f) Wind -= N * (WindN * 0.88f);
			Disp += Wind;

			const float FwdSpeed = FMath::Max(0.0f, Ctx.VelLocal.X);
			float Lift = P.LiftGain * W * W * (FwdSpeed * FwdSpeed * 0.012f + FMath::Max(0.0f, -Ctx.VelLocal.Z) * 0.030f);
			if (P.bClampForScroll)
			{
				Lift *= (1.0f - 0.65f * Ctx.CarryAlpha);
			}
			Disp.Z += Lift;

			const float T = Ctx.WavePhase;
			const float Phase = P.Seed + Vtx.Piece * 1.7f;
			const float Wv1 = FMath::Sin(P.WaveFreqU * Vtx.U + P.WaveFreqV * Vtx.V - T * P.WaveSpeed + Phase);
			const float Wv2 = FMath::Sin(P.WaveFreqU * 1.83f * Vtx.U - P.WaveFreqV * 1.37f * Vtx.V - T * P.WaveSpeed * 1.57f + Phase * 1.3f + 1.1f);
			float Wave = P.WaveAmp * W * (0.55f + 0.75f * Ctx.SpeedNorm) * (Wv1 + 0.42f * Wv2);
			Wave += P.WaveAmp * 0.55f * W * Ctx.SpeedNorm * FMath::Sin(2.0f * Ctx.GaitPhase - Vtx.V * 3.2f + Phase);
			Disp += N * Wave;

			if (P.TangentialAmp > 0.0f)
			{
				FVector Tan = FVector::CrossProduct(FVector::UpVector, N).GetSafeNormal();
				if (Tan.IsNearlyZero()) Tan = FVector(0.0f, 1.0f, 0.0f);
				const float SideWave = FMath::Sin(P.WaveFreqU * 0.7f * Vtx.U + Vtx.V * 3.0f - T * 1.15f + Phase)
					+ 0.4f * FMath::Sin(Vtx.V * 5.5f - T * 1.9f + Phase);
				Disp += Tan * (P.TangentialAmp * W * (0.4f + Ctx.SpeedNorm) * SideWave);
			}

			FVector Out = Vtx.BasePos + Disp;
			if (P.bClampForScroll && Ctx.CarryAlpha > 0.001f)
			{
				// 负重皮卷斜绑在背后 x ≈ -0.335、半径 0.056；披肩中央向后飘时压在皮卷内侧，避免穿入。
				const float ClampedX = FMath::Max(Out.X, -0.271f);
				Out.X = FMath::Lerp(Out.X, ClampedX, Ctx.CarryAlpha);
			}
			P.WorkPos[I] = Out;
		}

		TArray<FVector> Normals;
		AccumulateNormals(P.WorkPos, P.OuterTris, Normals);
		for (int32 I = 0; I < Num; ++I)
		{
			FVector N = Normals[I];
			if (!N.Normalize())
			{
				N = P.Verts[I].BaseN;
				if (!N.Normalize()) N = FVector::UpVector;
			}
			P.WorkN[I] = N;
			P.WorkInnerPos[I] = P.WorkPos[I] - N * P.InnerOffset;
			P.WorkInnerN[I] = -N;
		}
	}

	void UpdateClothBuffers(FClothPiece& P, const FClothContext& Ctx)
	{
		if (!P.Comp) return;
		EvaluateClothBuffers(P, Ctx);
		P.Comp->UpdateMeshSection_LinearColor(0, P.WorkPos, P.WorkN, P.UVs, P.Colors, P.Tangents, false);
		P.Comp->UpdateMeshSection_LinearColor(1, P.WorkInnerPos, P.WorkInnerN, P.UVs, P.Colors, P.Tangents, false);
	}

// ============================================================================
// 私有实现
// ============================================================================

struct FHeroImpl
{
	enum EClothId
	{
		Cloth_Mantle = 0,
		Cloth_Robe,
		Cloth_Tunic,
		Cloth_Sash,
		Cloth_HairRibbon,
		Cloth_HeadCover,
		Cloth_Count
	};

	AChaogeCharacter* Owner = nullptr;
	USceneComponent* VisualRoot = nullptr;
	USceneComponent* RigRoot = nullptr;
	USceneComponent* Pelvis = nullptr;
	USceneComponent* BodyRoot = nullptr;
	USceneComponent* HeadRoot = nullptr;
	USceneComponent* ArmPivot[2] = { nullptr, nullptr };
	USceneComponent* ElbowPivot[2] = { nullptr, nullptr };
	USceneComponent* HipPivot[2] = { nullptr, nullptr };
	USceneComponent* KneePivot[2] = { nullptr, nullptr };
	USceneComponent* FootPivot[2] = { nullptr, nullptr };
	USceneComponent* BagPivot = nullptr;

	UProceduralMeshComponent* HeadCoverComp = nullptr;
	UProceduralMeshComponent* HairRibbonComp = nullptr;
	UProceduralMeshComponent* CarryScrollComp = nullptr;

	TArray<FClothPiece> Cloth;
	int32 TotalTris = 0;
	int32 TotalSections = 0;

	// 运动平滑状态
	float PrevYaw = 0.0f;
	FVector PrevVelLocal = FVector::ZeroVector;
	FVector AccelLocal = FVector::ZeroVector;
	float YawRateS = 0.0f;
	float MoveBlend = 0.0f;
	float RunBlend = 0.0f;
	float AirBlend = 0.0f;
	float CrouchBlend = 0.0f;
	float CarryBlend = 0.0f;
	float Exertion = 0.0f;
	float GaitPhase = 0.0f;
	float WavePhase = 0.0f;
	float BreathPhase = 0.0f;
	FVector ClothVelLocal = FVector::ZeroVector;
	FVector WindLocal = FVector::ZeroVector;
	float LandOffset = 0.0f;
	float LandVel = 0.0f;
	float LastVertVel = 0.0f;
	bool bWasAirborne = false;

	// ---- 节点 / 网格辅助 ----
	USceneComponent* MakeNode(UChaogeHeroAppearance* App, USceneComponent* Parent, const FVector& LocM, const FRotator& Rot = FRotator::ZeroRotator)
	{
		USceneComponent* Node = NewObject<USceneComponent>(Owner);
		Node->SetMobility(EComponentMobility::Movable);
		Node->SetupAttachment(Parent);
		Node->RegisterComponent();
		Node->SetRelativeLocation(LocM);
		Node->SetRelativeRotation(Rot);
		App->RegisterOwnedVisual(Node);
		return Node;
	}

	UProceduralMeshComponent* MakeMesh(USceneComponent* Parent, bool bCastShadow)
	{
		UProceduralMeshComponent* C = NewObject<UProceduralMeshComponent>(Owner);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(Parent);
		C->RegisterComponent();
		C->bUseAsyncCooking = false;
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCastShadow(bCastShadow);
		return C;
	}

	UProceduralMeshComponent* CommitRigid(UChaogeHeroAppearance* App, USceneComponent* Parent, TArray<FMeshSectionData>& Sections, bool bCastShadow)
	{
		UProceduralMeshComponent* C = MakeMesh(Parent, bCastShadow);
		int32 SectionIndex = 0;
		for (FMeshSectionData& S : Sections)
		{
			FMeshBuilder& B = S.Mesh;
			if (B.Pos.Num() < 3 || B.Tris.Num() < 3) continue;
			B.Finalize();
			C->CreateMeshSection_LinearColor(SectionIndex, B.Pos, B.Tris, B.Normals, B.UVs, B.Colors, B.Tangents, false, false);
			if (UMaterialInstanceDynamic* MID = App->GetMaterial(S.Hex))
			{
				C->SetMaterial(SectionIndex, MID);
			}
			TotalTris += B.Tris.Num() / 3;
			TotalSections += 1;
			SectionIndex += 1;
		}
		App->RegisterOwnedVisual(C);
		return C;
	}

	// ---- 骨架节点 ----
	void BuildRig(UChaogeHeroAppearance* App)
	{
		VisualRoot = NewObject<USceneComponent>(Owner);
		VisualRoot->SetMobility(EComponentMobility::Movable);
		VisualRoot->SetupAttachment(Owner->GetCapsuleComponent());
		VisualRoot->RegisterComponent();
		VisualRoot->SetRelativeLocation(FVector(0.0f, 0.0f, -88.0f));
		App->RegisterOwnedVisual(VisualRoot);

		RigRoot = MakeNode(App, VisualRoot, FVector::ZeroVector);
		RigRoot->SetRelativeScale3D(FVector(100.0f));

		Pelvis = MakeNode(App, RigRoot, FVector(0.0f, 0.0f, 0.912f));
		BodyRoot = MakeNode(App, Pelvis, FVector(0.0f, 0.0f, 0.045f));
		HeadRoot = MakeNode(App, BodyRoot, FVector(0.0f, 0.0f, 0.50f));

		for (int32 I = 0; I < 2; ++I)
		{
			const float Side = I == 0 ? -1.0f : 1.0f;
			ArmPivot[I] = MakeNode(App, BodyRoot, FVector(0.0f, Side * 0.200f, 0.412f));
			ElbowPivot[I] = MakeNode(App, ArmPivot[I], FVector(0.0f, 0.0f, -0.29f));
			HipPivot[I] = MakeNode(App, Pelvis, FVector(0.0f, Side * 0.098f, -0.015f));
			KneePivot[I] = MakeNode(App, HipPivot[I], FVector(0.0f, 0.0f, -0.412f));
			FootPivot[I] = MakeNode(App, KneePivot[I], FVector(0.0f, 0.0f, -0.412f));
		}
		BagPivot = MakeNode(App, Pelvis, FVector(-0.0214f, 0.2139f, -0.045f), FRotator(0.0f, 96.0f, 0.0f));
	}

	// ---- 躯干 / 兜帽围脖 / 斜挎皮带 ----
	void BuildTorso(UChaogeHeroAppearance* App)
	{
		const TArray<FLoftRing> TorsoRings = {
			{ -0.060f, 0.128f, 0.168f, 0.0f, 0.0f, 0.010f, 0.2f },
			{  0.000f, 0.120f, 0.157f, 0.0f, 0.0f, 0.012f, 0.5f },
			{  0.090f, 0.129f, 0.169f, 0.0f, 0.0f, 0.018f, 0.9f },
			{  0.210f, 0.141f, 0.191f, 0.0f, 0.0f, 0.022f, 0.3f },
			{  0.330f, 0.146f, 0.207f, 0.004f, 0.0f, 0.020f, 1.2f },
			{  0.415f, 0.138f, 0.214f, 0.002f, 0.0f, 0.016f, 0.8f },
			{  0.470f, 0.110f, 0.184f, 0.0f, 0.0f, 0.012f, 0.4f },
			{  0.515f, 0.080f, 0.098f, 0.0f, 0.0f, 0.008f, 0.1f }
		};

		TArray<FMeshSectionData> S;
		S.Reserve(12);
		FMeshBuilder& CoatB = GetSection(S, Col::Coat);
		FMeshBuilder& CowlB = GetSection(S, Col::Cowl);
		FMeshBuilder& LeDarkB = GetSection(S, Col::LeatherDark);
		FMeshBuilder& LeMidB = GetSection(S, Col::LeatherMid);
		FMeshBuilder& BrassB = GetSection(S, Col::Brass);

		AddVerticalLoft(CoatB, TorsoRings, 16, 5.0f);

		const TArray<FLoftRing> CowlRings = {
			{ 0.490f, 0.102f, 0.125f, -0.006f, 0.0f, 0.050f, 0.3f },
			{ 0.512f, 0.108f, 0.132f, -0.006f, 0.0f, 0.068f, 1.0f },
			{ 0.532f, 0.096f, 0.115f, -0.005f, 0.0f, 0.060f, 1.8f },
			{ 0.546f, 0.083f, 0.097f, -0.004f, 0.0f, 0.042f, 2.5f },
			{ 0.553f, 0.058f, 0.064f, -0.002f, 0.0f, 0.012f, 0.4f }
		};
		AddVerticalLoft(CowlB, CowlRings, 14, 5.0f);

		auto TorsoAtZ = [&TorsoRings](float Z, float& OutRx, float& OutRy, float& OutCx)
		{
			if (Z <= TorsoRings[0].Z)
			{
				OutRx = TorsoRings[0].Rx; OutRy = TorsoRings[0].Ry; OutCx = TorsoRings[0].Cx;
				return;
			}
			for (int32 I = 0; I + 1 < TorsoRings.Num(); ++I)
			{
				if (Z <= TorsoRings[I + 1].Z)
				{
					const float A = FMath::Clamp((Z - TorsoRings[I].Z) / (TorsoRings[I + 1].Z - TorsoRings[I].Z), 0.0f, 1.0f);
					OutRx = FMath::Lerp(TorsoRings[I].Rx, TorsoRings[I + 1].Rx, A);
					OutRy = FMath::Lerp(TorsoRings[I].Ry, TorsoRings[I + 1].Ry, A);
					OutCx = FMath::Lerp(TorsoRings[I].Cx, TorsoRings[I + 1].Cx, A);
					return;
				}
			}
			const FLoftRing& L = TorsoRings.Last();
			OutRx = L.Rx; OutRy = L.Ry; OutCx = L.Cx;
		};

		auto StrapPoint = [&TorsoAtZ](float SideX, float T, float YTop, float YBot, float ZTop, float ZBot) -> FVector
		{
			const float Y = FMath::Lerp(YTop, YBot, T);
			const float Z = FMath::Lerp(ZTop, ZBot, T);
			float Rx, Ry, Cx;
			TorsoAtZ(Z, Rx, Ry, Cx);
			const float K = FMath::Clamp(Y / FMath::Max(Ry, 0.05f), -0.96f, 0.96f);
			const float X = Cx + SideX * (Rx * FMath::Sqrt(FMath::Max(0.02f, 1.0f - K * K)) + 0.007f);
			return FVector(X, Y, Z);
		};

		auto AddStrap = [&StrapPoint](FMeshBuilder& B, float SideX, float YTop, float YBot, float ZTop, float ZBot, float HalfWidth)
		{
			const int32 Rows = 9, Cols = 3;
			const FVector NApprox = FVector(SideX, 0.0f, 0.14f).GetSafeNormal();
			TArray<int32> Grid;
			Grid.Reserve(Rows * Cols);
			for (int32 R = 0; R < Rows; ++R)
			{
				const float T = static_cast<float>(R) / (Rows - 1);
				const FVector P = StrapPoint(SideX, T, YTop, YBot, ZTop, ZBot);
				const FVector T1 = StrapPoint(SideX, FMath::Min(1.0f, T + 0.02f), YTop, YBot, ZTop, ZBot);
				const FVector T0 = StrapPoint(SideX, FMath::Max(0.0f, T - 0.02f), YTop, YBot, ZTop, ZBot);
				const FVector Tan = (T1 - T0).GetSafeNormal();
				FVector Across = FVector::CrossProduct(NApprox, Tan).GetSafeNormal();
				if (Across.IsNearlyZero()) Across = FVector(0.0f, 1.0f, 0.0f);
				for (int32 C = 0; C < Cols; ++C)
				{
					const float A = static_cast<float>(C) / (Cols - 1);
					const float Ridge = 0.0032f * FMath::Sin(K_PI * A);
					const FVector Pos = P + Across * ((A - 0.5f) * 2.0f * HalfWidth) + NApprox * Ridge;
					Grid.Add(B.AddV(Pos, FVector2D(A, T)));
				}
			}
			for (int32 R = 0; R + 1 < Rows; ++R)
			{
				for (int32 C = 0; C + 1 < Cols; ++C)
				{
					const int32 A = Grid[R * Cols + C];
					const int32 Bv = A + 1;
					const int32 D = A + Cols;
					const int32 Cc = D + 1;
					B.AddQuad(A, Bv, Cc, D, NApprox);
				}
			}
		};

		// 左肩斜挎至右腰：前后各一条，斗篷下摆露出后段，前襟露出胸前段。
		AddStrap(LeDarkB, -1.0f, -0.150f, 0.150f, 0.490f, 0.010f, 0.024f);
		AddStrap(LeDarkB, 1.0f, -0.150f, 0.150f, 0.490f, 0.010f, 0.024f);

		// 胸前铜扣与内嵌皮革扣芯。
		{
			const FVector P = StrapPoint(1.0f, 0.50f, -0.150f, 0.150f, 0.490f, 0.010f) + FVector(0.010f, 0.0f, 0.0f);
			const FRotator Rot(0.0f, -6.0f, 0.0f);
			AddSuperEllipsoid(BrassB, P, FVector(0.012f, 0.034f, 0.036f), Rot, 8, 5, 0.45f, 0.45f);
			AddSuperEllipsoid(LeMidB, P + FVector(0.007f, 0.0f, 0.0f), FVector(0.007f, 0.018f, 0.020f), Rot, 8, 4, 0.45f, 0.45f);
			for (int32 I = 0; I < 2; ++I)
			{
				const float T = I == 0 ? 0.36f : 0.40f;
				const FVector PB = StrapPoint(1.0f, T, -0.150f, 0.150f, 0.490f, 0.010f) + FVector(0.008f, 0.0f, 0.0f);
				AddEllipsoid(BrassB, PB, FVector(0.006f, 0.007f, 0.007f), FRotator::ZeroRotator, 6, 4);
			}
		}
		// 后背皮带铆钉。
		for (int32 I = 0; I < 2; ++I)
		{
			const float T = I == 0 ? 0.61f : 0.80f;
			const FVector P = StrapPoint(-1.0f, T, -0.150f, 0.150f, 0.490f, 0.010f) + FVector(-0.006f, 0.0f, 0.0f);
			AddEllipsoid(BrassB, P, FVector(0.006f, 0.008f, 0.008f), FRotator::ZeroRotator, 6, 4);
		}

		CommitRigid(App, BodyRoot, S, true);
	}

	// ---- 腰封 / 皮带 / 皮囊 / 腰结 ----
	void BuildWaist(UChaogeHeroAppearance* App)
	{
		TArray<FMeshSectionData> S;
		S.Reserve(12);
		FMeshBuilder& SashB = GetSection(S, Col::Sash);
		FMeshBuilder& LeDarkB = GetSection(S, Col::LeatherDark);
		FMeshBuilder& LeMidB = GetSection(S, Col::LeatherMid);
		FMeshBuilder& BrassB = GetSection(S, Col::Brass);

		const TArray<FLoftRing> SashRings = {
			{ 0.137f, 0.127f, 0.163f, 0.0f, 0.0f, 0.015f, 0.2f },
			{ 0.112f, 0.141f, 0.181f, 0.0f, 0.0f, 0.032f, 0.9f },
			{ 0.082f, 0.146f, 0.186f, 0.0f, 0.0f, 0.042f, 1.8f },
			{ 0.052f, 0.140f, 0.180f, 0.0f, 0.0f, 0.032f, 2.7f },
			{ 0.030f, 0.130f, 0.167f, 0.0f, 0.0f, 0.018f, 3.5f }
		};
		AddVerticalLoft(SashB, SashRings, 16, 6.0f);

		const TArray<FLoftRing> BeltRings = {
			{ 0.078f, 0.149f, 0.189f, 0.0f, 0.0f, 0.008f, 0.4f },
			{ 0.092f, 0.151f, 0.191f, 0.0f, 0.0f, 0.012f, 1.0f },
			{ 0.108f, 0.147f, 0.186f, 0.0f, 0.0f, 0.008f, 1.6f }
		};
		AddVerticalLoft(LeDarkB, BeltRings, 16, 8.0f);

		auto BeltPoint = [](float AngleDeg, float Z, float Extra) -> FVector
		{
			const float A = AngleDeg * K_DEG2RAD;
			return FVector(FMath::Cos(A) * (0.151f + Extra), FMath::Sin(A) * (0.191f + Extra), Z);
		};

		// 前右铜带扣。
		{
			const float A = 32.0f * K_DEG2RAD;
			const FVector Radial(FMath::Cos(A), FMath::Sin(A), 0.0f);
			const FVector P = BeltPoint(32.0f, 0.092f, 0.004f);
			const FRotator Rot(0.0f, 32.0f, 0.0f);
			AddSuperEllipsoid(BrassB, P, FVector(0.012f, 0.036f, 0.032f), Rot, 8, 5, 0.45f, 0.45f);
			AddSuperEllipsoid(LeDarkB, P + Radial * 0.008f, FVector(0.007f, 0.019f, 0.017f), Rot, 8, 4, 0.45f, 0.45f);
		}
		// 腰带铜钉。
		for (int32 I = 0; I < 6; ++I)
		{
			const float Angle = 150.0f + 22.0f * I; // 避开正前带扣，环绕后腰
			const FVector P = BeltPoint(Angle, 0.092f, 0.005f);
			AddEllipsoid(BrassB, P, FVector(0.008f, 0.011f, 0.011f), FRotator(0.0f, Angle, 0.0f), 6, 4);
		}

		// 两只随身皮囊（右前 / 左前）。
		{
			const float A1 = 42.0f * K_DEG2RAD;
			const FVector R1(FMath::Cos(A1), FMath::Sin(A1), 0.0f);
			const FVector C1(FMath::Cos(A1) * 0.193f, FMath::Sin(A1) * 0.232f, 0.014f);
			const FRotator Rot1(0.0f, 42.0f, 0.0f);
			AddSuperEllipsoid(LeMidB, C1, FVector(0.040f, 0.056f, 0.068f), Rot1, 10, 6, 0.46f, 0.48f);
			AddSuperEllipsoid(LeDarkB, C1 + R1 * 0.018f + FVector(0.0f, 0.0f, 0.040f), FVector(0.020f, 0.059f, 0.036f), Rot1, 10, 5, 0.46f, 0.48f);
			AddEllipsoid(BrassB, C1 + R1 * 0.041f + FVector(0.0f, 0.0f, 0.010f), FVector(0.008f, 0.010f, 0.010f), Rot1, 6, 4);

			const float A2 = 322.0f * K_DEG2RAD;
			const FVector R2(FMath::Cos(A2), FMath::Sin(A2), 0.0f);
			const FVector C2(FMath::Cos(A2) * 0.186f, FMath::Sin(A2) * 0.225f, -0.005f);
			const FRotator Rot2(0.0f, 322.0f, 0.0f);
			AddSuperEllipsoid(LeDarkB, C2, FVector(0.036f, 0.048f, 0.058f), Rot2, 10, 6, 0.46f, 0.48f);
			AddSuperEllipsoid(LeMidB, C2 + R2 * 0.016f + FVector(0.0f, 0.0f, 0.036f), FVector(0.018f, 0.051f, 0.031f), Rot2, 10, 5, 0.46f, 0.48f);
			AddEllipsoid(BrassB, C2 + R2 * 0.036f + FVector(0.0f, 0.0f, 0.008f), FVector(0.007f, 0.009f, 0.009f), Rot2, 6, 4);
		}

		// 左后腰封结（朱红垂带的锚点）。
		{
			const FVector K1(-0.150f, -0.062f, 0.084f);
			const FRotator Rot(0.0f, 198.0f, 0.0f);
			AddEllipsoid(SashB, K1, FVector(0.035f, 0.050f, 0.038f), Rot, 8, 5);
			AddEllipsoid(SashB, K1 + FVector(0.012f, -0.022f, -0.014f), FVector(0.026f, 0.036f, 0.028f), Rot, 8, 5);
		}

		CommitRigid(App, Pelvis, S, true);
	}

	// ---- 右髋皮革行囊 + 卷毯（独立枢轴，随髋部摆动）----
	void BuildSatchel(UChaogeHeroAppearance* App)
	{
		TArray<FMeshSectionData> S;
		S.Reserve(12);
		FMeshBuilder& LeDarkB = GetSection(S, Col::LeatherDark);
		FMeshBuilder& LeMidB = GetSection(S, Col::LeatherMid);
		FMeshBuilder& LeLightB = GetSection(S, Col::LeatherLight);
		FMeshBuilder& BrassB = GetSection(S, Col::Brass);
		FMeshBuilder& BlanketB = GetSection(S, Col::Blanket);

		// BagPivot：本地 +X 指向右后外侧，+Y 为宽度，+Z 向上。
		AddSuperEllipsoid(LeDarkB, FVector(0.042f, 0.0f, -0.005f), FVector(0.060f, 0.135f, 0.130f), FRotator::ZeroRotator, 12, 8, 0.45f, 0.48f);
		AddSuperEllipsoid(LeMidB, FVector(0.088f, 0.0f, -0.045f), FVector(0.022f, 0.090f, 0.062f), FRotator::ZeroRotator, 10, 6, 0.50f, 0.50f);
		AddSuperEllipsoid(LeMidB, FVector(0.072f, 0.0f, 0.035f), FVector(0.032f, 0.142f, 0.104f), FRotator::ZeroRotator, 12, 7, 0.48f, 0.50f);
		AddSuperEllipsoid(LeLightB, FVector(0.094f, 0.0f, -0.035f), FVector(0.012f, 0.140f, 0.028f), FRotator::ZeroRotator, 10, 5, 0.45f, 0.45f);

		for (int32 I = 0; I < 2; ++I)
		{
			const float Y = I == 0 ? -0.052f : 0.052f;
			AddSuperEllipsoid(LeDarkB, FVector(0.101f, Y, -0.022f), FVector(0.012f, 0.017f, 0.088f), FRotator::ZeroRotator, 8, 6, 0.45f, 0.45f);
			AddSuperEllipsoid(BrassB, FVector(0.115f, Y, -0.058f), FVector(0.009f, 0.024f, 0.026f), FRotator::ZeroRotator, 8, 5, 0.45f, 0.45f);
			const float SY = I == 0 ? -0.094f : 0.094f;
			AddEllipsoid(BrassB, FVector(0.094f, SY, 0.070f), FVector(0.008f, 0.011f, 0.011f), FRotator::ZeroRotator, 6, 4);
		}

		// 顶部卷毯及束带。
		const FVector RollA(0.018f, -0.138f, 0.150f);
		const FVector RollB(0.018f, 0.138f, 0.150f);
		AddCylinderBetween(BlanketB, RollA, RollB, 0.037f, 0.037f, 10, true, true);
		AddCylinderBetween(LeDarkB, FVector(0.018f, -0.085f, 0.150f), FVector(0.018f, -0.062f, 0.150f), 0.040f, 0.040f, 10, true, true);
		AddCylinderBetween(LeDarkB, FVector(0.018f, 0.062f, 0.150f), FVector(0.018f, 0.085f, 0.150f), 0.040f, 0.040f, 10, true, true);

		CommitRigid(App, BagPivot, S, true);
	}

	// ---- 头部：写实比例颅面、五官、短须、发髻、束带、铜簪 ----
	void BuildHead(UChaogeHeroAppearance* App)
	{
		TArray<FMeshSectionData> S;
		S.Reserve(12);
		FMeshBuilder& SkinB = GetSection(S, Col::Skin);
		FMeshBuilder& SkinShadeB = GetSection(S, Col::SkinShade);
		FMeshBuilder& HairB = GetSection(S, Col::Hair);
		FMeshBuilder& CoilB = GetSection(S, Col::HairCoil);
		FMeshBuilder& TieB = GetSection(S, Col::SashRed);
		FMeshBuilder& BrassB = GetSection(S, Col::Brass);
		FMeshBuilder& EyeWhiteB = GetSection(S, Col::EyeWhite);
		FMeshBuilder& EyeDarkB = GetSection(S, Col::EyeDark);

		// 颈部。
		const TArray<FLoftRing> NeckRings = {
			{ -0.040f, 0.061f, 0.065f, -0.004f, 0.0f, 0.0f, 0.0f },
			{  0.010f, 0.056f, 0.061f, -0.004f, 0.0f, 0.0f, 0.0f },
			{  0.064f, 0.063f, 0.069f, 0.004f, 0.0f, 0.0f, 0.0f }
		};
		AddVerticalLoft(SkinB, NeckRings, 12, 1.0f);

		// 头部主体（下颌→颧骨→额→颅顶）。
		const TArray<FLoftRing> HeadRings = {
			{ 0.055f, 0.048f, 0.047f, 0.024f, 0.0f, 0.0f, 0.0f },
			{ 0.074f, 0.072f, 0.062f, 0.014f, 0.0f, 0.0f, 0.0f },
			{ 0.104f, 0.088f, 0.074f, 0.008f, 0.0f, 0.0f, 0.0f },
			{ 0.138f, 0.099f, 0.081f, 0.004f, 0.0f, 0.0f, 0.0f },
			{ 0.172f, 0.104f, 0.084f, 0.002f, 0.0f, 0.0f, 0.0f },
			{ 0.205f, 0.105f, 0.085f, 0.000f, 0.0f, 0.0f, 0.0f },
			{ 0.235f, 0.098f, 0.080f, -0.004f, 0.0f, 0.0f, 0.0f },
			{ 0.256f, 0.078f, 0.068f, -0.010f, 0.0f, 0.0f, 0.0f },
			{ 0.269f, 0.044f, 0.040f, -0.014f, 0.0f, 0.0f, 0.0f },
			{ 0.274f, 0.004f, 0.004f, -0.016f, 0.0f, 0.0f, 0.0f }
		};
		AddVerticalLoft(SkinB, HeadRings, 16, 1.0f);

		auto HeadAtZ = [&HeadRings](float Z, float& OutRx, float& OutRy, float& OutCx)
		{
			if (Z <= HeadRings[0].Z) { OutRx = HeadRings[0].Rx; OutRy = HeadRings[0].Ry; OutCx = HeadRings[0].Cx; return; }
			for (int32 I = 0; I + 1 < HeadRings.Num(); ++I)
			{
				if (Z <= HeadRings[I + 1].Z)
				{
					const float A = FMath::Clamp((Z - HeadRings[I].Z) / (HeadRings[I + 1].Z - HeadRings[I].Z), 0.0f, 1.0f);
					OutRx = FMath::Lerp(HeadRings[I].Rx, HeadRings[I + 1].Rx, A);
					OutRy = FMath::Lerp(HeadRings[I].Ry, HeadRings[I + 1].Ry, A);
					OutCx = FMath::Lerp(HeadRings[I].Cx, HeadRings[I + 1].Cx, A);
					return;
				}
			}
			const FLoftRing& L = HeadRings.Last();
			OutRx = L.Rx; OutRy = L.Ry; OutCx = L.Cx;
		};

		// 鼻梁 / 鼻尖 / 鼻翼。
		AddEllipsoid(SkinB, FVector(0.101f, 0.0f, 0.188f), FVector(0.014f, 0.015f, 0.035f), FRotator(-18.0f, 0.0f, 0.0f), 8, 5);
		AddEllipsoid(SkinB, FVector(0.119f, 0.0f, 0.157f), FVector(0.019f, 0.019f, 0.018f), FRotator::ZeroRotator, 8, 5);
		AddEllipsoid(SkinB, FVector(0.109f, -0.015f, 0.149f), FVector(0.014f, 0.012f, 0.011f), FRotator::ZeroRotator, 6, 4);
		AddEllipsoid(SkinB, FVector(0.109f, 0.015f, 0.149f), FVector(0.014f, 0.012f, 0.011f), FRotator::ZeroRotator, 6, 4);

		// 耳朵与左耳铜环。
		for (int32 SideI = 0; SideI < 2; ++SideI)
		{
			const float Side = SideI == 0 ? -1.0f : 1.0f;
			AddEllipsoid(SkinB, FVector(-0.002f, Side * 0.087f, 0.165f), FVector(0.028f, 0.012f, 0.043f), FRotator(0.0f, 0.0f, Side * 10.0f), 8, 5);
			AddEllipsoid(SkinShadeB, FVector(0.002f, Side * 0.095f, 0.163f), FVector(0.014f, 0.008f, 0.025f), FRotator(0.0f, 0.0f, Side * 10.0f), 6, 4);
		}
		AddEllipsoid(BrassB, FVector(-0.006f, -0.098f, 0.132f), FVector(0.009f, 0.006f, 0.015f), FRotator::ZeroRotator, 6, 4);

		// 眼睛、瞳孔、眉毛、八字须。
		for (int32 SideI = 0; SideI < 2; ++SideI)
		{
			const float Side = SideI == 0 ? -1.0f : 1.0f;
			const FRotator EyeRot(0.0f, Side * 22.0f, 0.0f);
			const FVector Fwd = EyeRot.RotateVector(FVector(1.0f, 0.0f, 0.0f));
			const FVector EyeC(0.0890f, Side * 0.041f, 0.189f);
			AddEllipsoid(EyeWhiteB, EyeC, FVector(0.007f, 0.0175f, 0.0085f), EyeRot, 8, 5);
			AddEllipsoid(EyeDarkB, EyeC + Fwd * 0.0060f, FVector(0.0055f, 0.0085f, 0.0078f), EyeRot, 8, 5);
			AddEllipsoid(HairB, FVector(0.0915f, Side * 0.042f, 0.211f), FVector(0.0065f, 0.026f, 0.0065f), FRotator(0.0f, Side * 20.0f, Side * 8.0f), 6, 4);
			AddEllipsoid(HairB, FVector(0.100f, Side * 0.019f, 0.132f), FVector(0.010f, 0.024f, 0.008f), FRotator(-12.0f, Side * 18.0f, Side * 10.0f), 6, 4);
			AddEllipsoid(HairB, FVector(0.030f, Side * 0.078f, 0.160f), FVector(0.030f, 0.013f, 0.054f), FRotator(0.0f, Side * 10.0f, Side * 6.0f), 6, 5);
		}

		// 下颌短须壳（沿下颌线到两鬓）。
		{
			const int32 Rows = 5, Cols = 11;
			const float Zs[Rows] = { 0.112f, 0.094f, 0.076f, 0.062f, 0.050f };
			TArray<int32> Grid;
			Grid.Reserve(Rows * Cols);
			for (int32 R = 0; R < Rows; ++R)
			{
				float Rx, Ry, Cx;
				HeadAtZ(Zs[R], Rx, Ry, Cx);
				for (int32 C = 0; C < Cols; ++C)
				{
					const float A = FMath::Lerp(-105.0f, 105.0f, static_cast<float>(C) / (Cols - 1)) * K_DEG2RAD;
					const float Scale = 1.035f + 0.006f * (1.0f - static_cast<float>(R) / (Rows - 1));
					const FVector P(Cx + FMath::Cos(A) * Rx * Scale, FMath::Sin(A) * Ry * Scale, Zs[R] - 0.004f * (R == Rows - 1 ? 1.0f : 0.0f));
					Grid.Add(HairB.AddV(P, FVector2D(static_cast<float>(C) / (Cols - 1), static_cast<float>(R) / (Rows - 1))));
				}
			}
			for (int32 R = 0; R + 1 < Rows; ++R)
			{
				for (int32 C = 0; C + 1 < Cols; ++C)
				{
					const float A = FMath::Lerp(-105.0f, 105.0f, (static_cast<float>(C) + 0.5f) / (Cols - 1)) * K_DEG2RAD;
					const FVector H(FMath::Cos(A), FMath::Sin(A), 0.10f);
					const int32 V0 = Grid[R * Cols + C], V1 = V0 + 1, V2 = V1 + Cols, V3 = V0 + Cols;
					HairB.AddQuad(V0, V1, V2, V3, H);
				}
			}
		}

		// 发冠（前额发际高、两鬓与后脑渐低）。
		{
			const int32 Segs = 14, Rows = 7;
			const FVector Center(-0.006f, 0.0f, 0.172f);
			const FVector Radii(0.112f, 0.091f, 0.124f);
			TArray<int32> Grid;
			TArray<FVector> Hints;
			Grid.Reserve((Segs + 1) * Rows);
			for (int32 R = 0; R < Rows; ++R)
			{
				const float T = static_cast<float>(R) / (Rows - 1);
				for (int32 C = 0; C <= Segs; ++C)
				{
					const float Az = K_TWO_PI * static_cast<float>(C) / static_cast<float>(Segs);
					const float FrontBack = 0.5f * (1.0f + FMath::Cos(Az)); // 1=正前, 0.5=两鬓, 0=后脑
					// 前额发际高（55°）、两鬓 108°、后脑 128°：留出额头，同时包住耳上与后枕。
					const float PolarMax = (128.0f - 7.0f * FrontBack - 66.0f * FrontBack * FrontBack) * K_DEG2RAD;
					const float Polar = PolarMax * T;
					const float Sp = FMath::Sin(Polar), Cp = FMath::Cos(Polar);
					const FVector P = Center + FVector(Radii.X * Sp * FMath::Cos(Az), Radii.Y * Sp * FMath::Sin(Az), Radii.Z * Cp);
					Grid.Add(HairB.AddV(P, FVector2D(static_cast<float>(C) / Segs, T)));
					Hints.Add(FVector(Sp * FMath::Cos(Az), Sp * FMath::Sin(Az), Cp));
				}
			}
			for (int32 R = 0; R + 1 < Rows; ++R)
			{
				for (int32 C = 0; C < Segs; ++C)
				{
					const int32 H0 = R * (Segs + 1) + C;
					const int32 H1 = H0 + 1;
					const int32 H3 = H0 + Segs + 1;
					const int32 H2 = H3 + 1;
					const int32 A = Grid[H0], Bv = Grid[H1], V3 = Grid[H3], V2 = Grid[H2];
					const FVector H = (Hints[H0] + Hints[H1] + Hints[H2] + Hints[H3]);
					HairB.AddQuad(A, Bv, V2, V3, H.IsNearlyZero() ? FVector::UpVector : H);
				}
			}
		}

		// 发髻、盘绕高光、朱红束带、铜簪。
		AddEllipsoid(HairB, FVector(-0.040f, 0.0f, 0.291f), FVector(0.052f, 0.052f, 0.050f), FRotator(0.0f, 25.0f, 0.0f), 10, 6);
		AddEllipsoid(CoilB, FVector(-0.052f, 0.012f, 0.305f), FVector(0.038f, 0.039f, 0.025f), FRotator(12.0f, 28.0f, -10.0f), 8, 5);
		AddEllipsoid(CoilB, FVector(-0.026f, -0.012f, 0.302f), FVector(0.030f, 0.033f, 0.022f), FRotator(-8.0f, 18.0f, 14.0f), 8, 5);
		AddEllipsoid(TieB, FVector(-0.040f, 0.0f, 0.264f), FVector(0.058f, 0.058f, 0.014f), FRotator(-6.0f, -10.0f, 0.0f), 12, 4);
		AddCylinderBetween(BrassB, FVector(-0.022f, -0.108f, 0.300f), FVector(-0.060f, 0.112f, 0.286f), 0.0045f, 0.0045f, 6, true, true);
		AddEllipsoid(BrassB, FVector(-0.022f, -0.112f, 0.300f), FVector(0.009f, 0.009f, 0.009f), FRotator::ZeroRotator, 6, 4);
		AddEllipsoid(BrassB, FVector(-0.060f, 0.116f, 0.286f), FVector(0.007f, 0.007f, 0.007f), FRotator::ZeroRotator, 6, 4);

		CommitRigid(App, HeadRoot, S, true);
	}

	// ---- 双臂：袖管褶皱、皮护腕、绑带、手 ----
	void BuildArms(UChaogeHeroAppearance* App)
	{
		for (int32 SideI = 0; SideI < 2; ++SideI)
		{
			const float Side = SideI == 0 ? -1.0f : 1.0f;

			// 上臂。
			{
				TArray<FMeshSectionData> S;
				S.Reserve(12);
				FMeshBuilder& CoatB = GetSection(S, Col::Coat);
				FMeshBuilder& LeMidB = GetSection(S, Col::LeatherMid);
				FMeshBuilder& BrassB = GetSection(S, Col::Brass);

				const TArray<FLoftRing> SleeveRings = {
					{  0.088f, 0.020f, 0.020f, 0.0f, 0.0f, 0.000f, 0.0f },
					{  0.078f, 0.042f, 0.040f, 0.0f, 0.0f, 0.010f, 0.2f },
					{  0.060f, 0.058f, 0.056f, 0.0f, 0.0f, 0.025f, 0.5f },
					{  0.030f, 0.067f, 0.065f, 0.0f, 0.0f, 0.040f, 0.8f },
					{ -0.055f, 0.066f, 0.063f, 0.0f, 0.0f, 0.050f, 1.4f },
					{ -0.145f, 0.062f, 0.059f, 0.0f, 0.0f, 0.060f, 2.3f },
					{ -0.225f, 0.057f, 0.055f, 0.0f, 0.0f, 0.070f, 0.5f },
					{ -0.275f, 0.054f, 0.052f, 0.0f, 0.0f, 0.050f, 1.9f },
					{ -0.300f, 0.048f, 0.046f, 0.0f, 0.0f, 0.030f, 0.1f }
				};
				AddVerticalLoft(CoatB, SleeveRings, 10, 4.0f, true, true);

				const TArray<FLoftRing> BandRings = {
					{ -0.158f, 0.0635f, 0.0605f, 0.0f, 0.0f, 0.010f, 0.2f },
					{ -0.176f, 0.0645f, 0.0615f, 0.0f, 0.0f, 0.014f, 1.0f },
					{ -0.196f, 0.0615f, 0.0585f, 0.0f, 0.0f, 0.010f, 1.8f }
				};
				AddVerticalLoft(LeMidB, BandRings, 10, 5.0f);
				AddEllipsoid(BrassB, FVector(0.0f, Side * 0.063f, -0.177f), FVector(0.012f, 0.008f, 0.012f), FRotator::ZeroRotator, 6, 4);

				CommitRigid(App, ArmPivot[SideI], S, true);
			}

			// 前臂、护腕与手。
			{
				TArray<FMeshSectionData> S;
				S.Reserve(12);
				FMeshBuilder& CoatB = GetSection(S, Col::Coat);
				FMeshBuilder& LinenB = GetSection(S, Col::Cowl);
				FMeshBuilder& LeMidB = GetSection(S, Col::LeatherMid);
				FMeshBuilder& LeDarkB = GetSection(S, Col::LeatherDark);
				FMeshBuilder& SkinB = GetSection(S, Col::Skin);

				const TArray<FLoftRing> CuffRings = {
					{  0.040f, 0.052f, 0.050f, 0.0f, 0.0f, 0.035f, 0.3f },
					{  0.010f, 0.057f, 0.055f, 0.0f, 0.0f, 0.060f, 1.2f },
					{ -0.018f, 0.058f, 0.056f, 0.0f, 0.0f, 0.055f, 2.1f },
					{ -0.042f, 0.053f, 0.051f, 0.0f, 0.0f, 0.035f, 0.5f }
				};
				AddVerticalLoft(CoatB, CuffRings, 10, 4.0f, false, true);

				const TArray<FLoftRing> LinenRings = {
					{ -0.015f, 0.057f, 0.055f, 0.0f, 0.0f, 0.045f, 0.4f },
					{ -0.050f, 0.054f, 0.052f, 0.0f, 0.0f, 0.050f, 1.3f }
				};
				AddVerticalLoft(LinenB, LinenRings, 10, 5.0f);

				const TArray<FLoftRing> BracerRings = {
					{ -0.040f, 0.056f, 0.054f, 0.0f, 0.0f, 0.025f, 0.2f },
					{ -0.075f, 0.052f, 0.050f, 0.0f, 0.0f, 0.035f, 1.1f },
					{ -0.120f, 0.047f, 0.045f, 0.0f, 0.0f, 0.035f, 2.0f },
					{ -0.170f, 0.043f, 0.041f, 0.0f, 0.0f, 0.030f, 0.7f },
					{ -0.215f, 0.040f, 0.038f, 0.0f, 0.0f, 0.030f, 1.6f },
					{ -0.232f, 0.037f, 0.035f, 0.0f, 0.0f, 0.020f, 0.3f }
				};
				AddVerticalLoft(LeMidB, BracerRings, 10, 5.0f);

				const TArray<FLoftRing> StrapA = {
					{ -0.088f, 0.0535f, 0.0515f, 0.0f, 0.0f, 0.010f, 0.4f },
					{ -0.074f, 0.0555f, 0.0535f, 0.0f, 0.0f, 0.012f, 1.0f },
					{ -0.060f, 0.0555f, 0.0535f, 0.0f, 0.0f, 0.010f, 1.6f }
				};
				AddVerticalLoft(LeDarkB, StrapA, 10, 6.0f);
				const TArray<FLoftRing> StrapB = {
					{ -0.182f, 0.0455f, 0.0435f, 0.0f, 0.0f, 0.010f, 0.2f },
					{ -0.168f, 0.0475f, 0.0455f, 0.0f, 0.0f, 0.012f, 0.8f },
					{ -0.154f, 0.0475f, 0.0455f, 0.0f, 0.0f, 0.010f, 1.4f }
				};
				AddVerticalLoft(LeDarkB, StrapB, 10, 6.0f);

				const TArray<FLoftRing> HandRings = {
					{ -0.226f, 0.032f, 0.024f, 0.000f, 0.0f, 0.0f, 0.0f },
					{ -0.255f, 0.038f, 0.025f, 0.002f, 0.0f, 0.0f, 0.0f },
					{ -0.285f, 0.043f, 0.026f, 0.004f, 0.0f, 0.0f, 0.0f },
					{ -0.320f, 0.041f, 0.024f, 0.007f, 0.0f, 0.0f, 0.0f },
					{ -0.352f, 0.034f, 0.020f, 0.012f, 0.0f, 0.0f, 0.0f },
					{ -0.375f, 0.024f, 0.015f, 0.016f, 0.0f, 0.0f, 0.0f },
					{ -0.386f, 0.010f, 0.008f, 0.018f, 0.0f, 0.0f, 0.0f }
				};
				AddVerticalLoft(SkinB, HandRings, 8, 1.0f, true, false);
				AddEllipsoid(SkinB, FVector(0.048f, -Side * 0.012f, -0.292f), FVector(0.017f, 0.015f, 0.036f), FRotator(-18.0f, 0.0f, Side * 12.0f), 8, 5);

				CommitRigid(App, ElbowPivot[SideI], S, true);
			}
		}
	}

	// ---- 双腿：裤管、绑腿、靴筒与皮靴 ----
	void BuildLegs(UChaogeHeroAppearance* App)
	{
		for (int32 SideI = 0; SideI < 2; ++SideI)
		{
			// 大腿（裤管）。
			{
				TArray<FMeshSectionData> S;
				FMeshBuilder& TrouserB = GetSection(S, Col::Trousers);
				const TArray<FLoftRing> ThighRings = {
					{  0.045f, 0.085f, 0.081f, 0.0f, 0.0f, 0.030f, 0.2f },
					{  0.005f, 0.089f, 0.085f, 0.0f, 0.0f, 0.035f, 0.9f },
					{ -0.090f, 0.082f, 0.078f, 0.0f, 0.0f, 0.050f, 1.4f },
					{ -0.200f, 0.073f, 0.068f, 0.0f, 0.0f, 0.055f, 2.2f },
					{ -0.310f, 0.066f, 0.062f, 0.0f, 0.0f, 0.060f, 0.6f },
					{ -0.390f, 0.062f, 0.058f, 0.0f, 0.0f, 0.050f, 1.8f },
					{ -0.430f, 0.055f, 0.052f, 0.0f, 0.0f, 0.030f, 0.1f }
				};
				AddVerticalLoft(TrouserB, ThighRings, 10, 4.0f, true, false);
				CommitRigid(App, HipPivot[SideI], S, true);
			}

			// 小腿：裤脚 + 亚麻绑腿 + 皮靴筒与束口。
			{
				TArray<FMeshSectionData> S;
				S.Reserve(12);
				FMeshBuilder& TrouserB = GetSection(S, Col::Trousers);
				FMeshBuilder& WrapB = GetSection(S, Col::LegWrap);
				FMeshBuilder& BootB = GetSection(S, Col::Boot);
				FMeshBuilder& LeMidB = GetSection(S, Col::LeatherMid);

				const TArray<FLoftRing> KneeTrouser = {
					{  0.040f, 0.064f, 0.060f, 0.0f, 0.0f, 0.035f, 0.4f },
					{ -0.020f, 0.068f, 0.064f, 0.0f, 0.0f, 0.060f, 1.3f },
					{ -0.075f, 0.062f, 0.058f, 0.0f, 0.0f, 0.050f, 2.2f },
					{ -0.120f, 0.058f, 0.055f, 0.0f, 0.0f, 0.040f, 0.5f }
				};
				AddVerticalLoft(TrouserB, KneeTrouser, 10, 4.0f, false, true);

				const TArray<FLoftRing> WrapRings = {
					{ -0.100f, 0.064f, 0.060f, 0.0f, 0.0f, 0.050f, 0.2f },
					{ -0.140f, 0.061f, 0.057f, 0.0f, 0.0f, 0.070f, 1.3f },
					{ -0.175f, 0.057f, 0.053f, 0.0f, 0.0f, 0.050f, 2.4f },
					{ -0.215f, 0.054f, 0.050f, 0.0f, 0.0f, 0.070f, 0.7f },
					{ -0.250f, 0.051f, 0.047f, 0.0f, 0.0f, 0.050f, 1.8f },
					{ -0.290f, 0.049f, 0.045f, 0.0f, 0.0f, 0.070f, 2.9f },
					{ -0.325f, 0.049f, 0.046f, 0.0f, 0.0f, 0.050f, 0.9f },
					{ -0.360f, 0.052f, 0.049f, 0.0f, 0.0f, 0.040f, 1.5f }
				};
				AddVerticalLoft(WrapB, WrapRings, 10, 5.0f);

				const TArray<FLoftRing> BootShaft = {
					{ -0.295f, 0.060f, 0.057f, 0.0f, 0.0f, 0.035f, 0.4f },
					{ -0.335f, 0.058f, 0.055f, 0.0f, 0.0f, 0.040f, 1.3f },
					{ -0.385f, 0.055f, 0.052f, 0.0f, 0.0f, 0.035f, 2.1f },
					{ -0.430f, 0.054f, 0.051f, 0.0f, 0.0f, 0.025f, 0.3f }
				};
				AddVerticalLoft(BootB, BootShaft, 10, 4.0f);

				const TArray<FLoftRing> CuffBand = {
					{ -0.282f, 0.060f, 0.057f, 0.0f, 0.0f, 0.012f, 0.2f },
					{ -0.302f, 0.063f, 0.060f, 0.0f, 0.0f, 0.016f, 0.9f },
					{ -0.324f, 0.061f, 0.058f, 0.0f, 0.0f, 0.012f, 1.6f }
				};
				AddVerticalLoft(LeMidB, CuffBand, 10, 5.0f);

				CommitRigid(App, KneePivot[SideI], S, true);
			}

			// 靴子（脚踝枢轴，本地 Z=0 为踝心）。
			{
				TArray<FMeshSectionData> S;
				S.Reserve(12);
				FMeshBuilder& BootB = GetSection(S, Col::Boot);
				FMeshBuilder& LeMidB = GetSection(S, Col::LeatherMid);
				FMeshBuilder& SoleB = GetSection(S, Col::BootSole);

				const TArray<FFootRing> BootRings = {
					{ -0.078f, 0.0f, -0.048f, 0.030f, 0.038f, 0.015f },
					{ -0.055f, 0.0f, -0.032f, 0.044f, 0.056f, 0.015f },
					{ -0.015f, 0.0f, -0.020f, 0.051f, 0.068f, 0.015f },
					{  0.030f, 0.0f, -0.025f, 0.055f, 0.064f, 0.015f },
					{  0.085f, 0.0f, -0.036f, 0.058f, 0.052f, 0.015f },
					{  0.145f, 0.0f, -0.047f, 0.060f, 0.040f, 0.015f },
					{  0.188f, 0.0f, -0.055f, 0.050f, 0.030f, 0.012f },
					{  0.212f, 0.0f, -0.060f, 0.024f, 0.018f, 0.010f }
				};
				AddLoftAlongX(BootB, BootRings, 10, 4.0f, true, true);

				const TArray<FLoftRing> AnkleBand = {
					{  0.040f, 0.055f, 0.052f, 0.004f, 0.0f, 0.020f, 0.2f },
					{  0.012f, 0.059f, 0.056f, 0.004f, 0.0f, 0.025f, 0.8f },
					{ -0.012f, 0.057f, 0.054f, 0.002f, 0.0f, 0.020f, 1.4f }
				};
				AddVerticalLoft(LeMidB, AnkleBand, 10, 5.0f);

				AddSuperEllipsoid(SoleB, FVector(0.062f, 0.0f, -0.074f), FVector(0.146f, 0.064f, 0.014f), FRotator::ZeroRotator, 12, 5, 0.42f, 0.45f);

				CommitRigid(App, FootPivot[SideI], S, true);
			}
		}
	}

	// ---- 背负皮卷（负重时显示，斜跨后腰外侧）----
	void BuildCarryScroll(UChaogeHeroAppearance* App)
	{
		TArray<FMeshSectionData> S;
		S.Reserve(12);
		FMeshBuilder& ParchB = GetSection(S, Col::Parchment);
		FMeshBuilder& ParchDarkB = GetSection(S, Col::ParchmentDark);
		FMeshBuilder& LeDarkB = GetSection(S, Col::LeatherDark);
		FMeshBuilder& LeMidB = GetSection(S, Col::LeatherMid);
		FMeshBuilder& BrassB = GetSection(S, Col::Brass);

		const FVector P0(-0.333f, -0.212f, 0.238f);
		const FVector P1(-0.336f, 0.212f, 0.048f);
		const FVector Dir = (P1 - P0).GetSafeNormal();

		AddCylinderBetween(ParchB, P0, P1, 0.056f, 0.056f, 12, true, true);
		AddCylinderBetween(ParchDarkB, P0 + Dir * 0.055f, P0 + Dir * 0.075f, 0.0575f, 0.0575f, 12, true, true);
		AddCylinderBetween(ParchDarkB, P1 - Dir * 0.075f, P1 - Dir * 0.055f, 0.0575f, 0.0575f, 12, true, true);
		AddCylinderBetween(LeDarkB, P0 - Dir * 0.038f, P0 + Dir * 0.012f, 0.062f, 0.060f, 12, true, true);
		AddCylinderBetween(LeDarkB, P1 - Dir * 0.012f, P1 + Dir * 0.038f, 0.060f, 0.062f, 12, true, true);
		for (int32 I = 0; I < 2; ++I)
		{
			const float T = I == 0 ? 0.27f : 0.73f;
			const FVector A = FMath::Lerp(P0, P1, T);
			AddCylinderBetween(LeMidB, A - Dir * 0.018f, A + Dir * 0.018f, 0.061f, 0.061f, 12, true, true);
		}
		AddEllipsoid(BrassB, P0 - Dir * 0.046f, FVector(0.026f, 0.026f, 0.026f), FRotator::ZeroRotator, 8, 5);
		AddEllipsoid(BrassB, P1 + Dir * 0.046f, FVector(0.022f, 0.022f, 0.022f), FRotator::ZeroRotator, 8, 5);
		// 束带垂尾。
		const FVector A2 = FMath::Lerp(P0, P1, 0.73f) + Dir * 0.018f;
		AddCylinderBetween(LeMidB, A2, A2 + FVector(0.035f, -0.040f, -0.085f), 0.009f, 0.006f, 5, true, true);

		CarryScrollComp = CommitRigid(App, BodyRoot, S, true);
		CarryScrollComp->SetVisibility(false);
	}

	// ---- 布料数据：披肩、分层袍摆、腰封垂带、发带、遮头蒙皮 ----
	void FinalizeCloth(UChaogeHeroAppearance* App, int32 Id, USceneComponent* Parent, uint32 OuterHex, uint32 InnerHex, bool bCastShadow)
	{
		FClothPiece& P = Cloth[Id];
		const int32 Num = P.Verts.Num();
		TArray<FVector> BasePos;
		BasePos.SetNumUninitialized(Num);
		P.UVs.SetNumUninitialized(Num);
		P.Colors.Init(FLinearColor::White, Num);
		P.Tangents.Init(FProcMeshTangent(1.0f, 0.0f, 0.0f), Num);
		for (int32 I = 0; I < Num; ++I)
		{
			BasePos[I] = P.Verts[I].BasePos;
			P.UVs[I] = FVector2D(P.Verts[I].U, P.Verts[I].V);
		}
		TArray<FVector> BaseNormals;
		AccumulateNormals(BasePos, P.OuterTris, BaseNormals);
		for (int32 I = 0; I < Num; ++I)
		{
			FVector N = BaseNormals[I];
			if (!N.Normalize()) N = FVector::UpVector;
			P.Verts[I].BaseN = N;
		}
		P.InnerTris.Reserve(P.OuterTris.Num());
		for (int32 I = 0; I + 2 < P.OuterTris.Num(); I += 3)
		{
			P.InnerTris.Add(P.OuterTris[I]);
			P.InnerTris.Add(P.OuterTris[I + 2]);
			P.InnerTris.Add(P.OuterTris[I + 1]);
		}
		P.WorkPos.SetNumZeroed(Num);
		P.WorkN.SetNumZeroed(Num);
		P.WorkInnerPos.SetNumZeroed(Num);
		P.WorkInnerN.SetNumZeroed(Num);

		UProceduralMeshComponent* C = MakeMesh(Parent, bCastShadow);
		P.Comp = C;
		const FClothContext ZeroCtx;
		EvaluateClothBuffers(P, ZeroCtx);
		C->CreateMeshSection_LinearColor(0, P.WorkPos, P.OuterTris, P.WorkN, P.UVs, P.Colors, P.Tangents, false, false);
		C->CreateMeshSection_LinearColor(1, P.WorkInnerPos, P.InnerTris, P.WorkInnerN, P.UVs, P.Colors, P.Tangents, false, false);
		if (UMaterialInstanceDynamic* OuterMat = App->GetMaterial(OuterHex)) C->SetMaterial(0, OuterMat);
		if (UMaterialInstanceDynamic* InnerMat = App->GetMaterial(InnerHex)) C->SetMaterial(1, InnerMat);
		App->RegisterOwnedVisual(C);
		TotalTris += (P.OuterTris.Num() + P.InnerTris.Num()) / 3;
		TotalSections += 2;
	}

	void BuildMantleCloth(UChaogeHeroAppearance* App)
	{
		FClothPiece& P = Cloth[Cloth_Mantle];
		P.TrailGain = 0.040f;
		P.WindGain = 0.072f;
		P.LiftGain = 0.36f;
		P.WaveAmp = 0.011f;
		P.WaveSpeed = 1.0f;
		P.WaveFreqU = 7.0f;
		P.WaveFreqV = 2.2f;
		P.TangentialAmp = 0.008f;
		P.Seed = 0.35f;
		P.InnerOffset = 0.008f;
		P.bClampForScroll = true;

		const int32 Cols = 11, Rows = 9;
		AddClothGrid(P, Cols, Rows, [Cols, Rows](int32 IU, int32 IV, FClothVert& Out, FVector& Hint)
		{
			const float u = -1.0f + 2.0f * static_cast<float>(IU) / (Cols - 1);
			const float v = static_cast<float>(IV) / (Rows - 1);
			const float Theta = K_PI - u * (150.0f * K_DEG2RAD);
			const float AbsU = FMath::Abs(u);
			const float HemZ = 0.045f + 0.295f * FMath::Pow(AbsU, 1.30f) + 0.030f * u * FMath::Sin(K_PI * AbsU);
			const float TopZ = 0.532f;
			const float Ease = FMath::Pow(v, 1.30f);
			const float Z = TopZ + (HemZ - TopZ) * Ease + 0.008f * v * FMath::Sin(5.0f * Theta + 2.5f);
			// 先贴合颈→肩坡爬到肩宽，再随下摆外扩；保证肩头被披肩包住而非陷入躯干。
			const float ShoulderT = Smooth01(FMath::Min(1.0f, v / 0.32f));
			const float Rx = FMath::Lerp(0.090f, 0.165f, ShoulderT) + 0.065f * FMath::Pow(v, 1.20f);
			const float Ry = FMath::Lerp(0.102f, 0.242f, ShoulderT) + 0.045f * FMath::Pow(v, 1.20f);
			const float Fold = 1.0f + 0.038f * v * FMath::Sin(7.0f * Theta + 2.2f * v + 0.4f) + 0.011f * v * FMath::Sin(12.0f * Theta - 4.0f * v);
			Out.BasePos = FVector(FMath::Cos(Theta) * Rx * Fold, FMath::Sin(Theta) * Ry * Fold, Z);
			Out.U = static_cast<float>(IU) / (Cols - 1);
			Out.V = v;
			Out.W = 0.95f * FMath::Pow(v, 1.35f);
			Out.Piece = 0.0f;
			Hint = FVector(FMath::Cos(Theta), FMath::Sin(Theta), 0.9f - 1.2f * v);
		});
		FinalizeCloth(App, Cloth_Mantle, BodyRoot, Col::Mantle, Col::MantleLining, true);
	}

	void BuildRobeCloth(UChaogeHeroAppearance* App)
	{
		FClothPiece& P = Cloth[Cloth_Robe];
		P.TrailGain = 0.044f;
		P.WindGain = 0.064f;
		P.LiftGain = 0.28f;
		P.WaveAmp = 0.010f;
		P.WaveSpeed = 1.05f;
		P.WaveFreqU = 6.0f;
		P.WaveFreqV = 2.4f;
		P.TangentialAmp = 0.012f;
		P.Seed = 1.2f;
		P.InnerOffset = 0.007f;

		struct FPanelDef { float A; float B; float Drop; float Seed; };
		// 正面留出约 116° 开口，袒露内搭与绑腿：既避免奔跑抬膝时大腿穿透前片，也让后视长袍层次更清楚。
		const FPanelDef Panels[4] = {
			{  98.0f, 174.0f, 0.555f, 0.4f }, // 右后长片
			{ 186.0f, 262.0f, 0.625f, 1.9f }, // 左后长片（更长，形成不对称下摆）
			{ 278.0f, 302.0f, 0.495f, 3.1f }, // 左侧短衩片
			{  58.0f,  82.0f, 0.445f, 4.6f }  // 右侧短衩片（位于行囊内侧）
		};
		for (int32 Pi = 0; Pi < 4; ++Pi)
		{
			const int32 Cols = 5, Rows = 7;
			const FPanelDef Def = Panels[Pi];
			const float PieceIndex = static_cast<float>(Pi);
			AddClothGrid(P, Cols, Rows, [Def, PieceIndex, Cols, Rows](int32 IU, int32 IV, FClothVert& Out, FVector& Hint)
			{
				const float u = static_cast<float>(IU) / (Cols - 1);
				const float v = static_cast<float>(IV) / (Rows - 1);
				const float Theta = FMath::Lerp(Def.A, Def.B, u) * K_DEG2RAD;
				const float Rt = FMath::Pow(v, 0.84f);
				const float Rx = FMath::Lerp(0.124f, 0.225f, Rt);
				const float Ry = FMath::Lerp(0.158f, 0.262f, Rt);
				const float Drop = Def.Drop * (0.965f + 0.035f * FMath::Sin(K_PI * u));
				const float Z = 0.075f - Drop * v + 0.012f * v * FMath::Sin(3.0f * K_PI * u + Def.Seed);
				const float Fold = 1.0f + (0.036f + 0.018f * v) * v * FMath::Sin(3.0f * K_PI * u + Def.Seed) + 0.012f * v * FMath::Sin(6.0f * K_PI * u + Def.Seed * 1.7f);
				Out.BasePos = FVector(FMath::Cos(Theta) * Rx * Fold, FMath::Sin(Theta) * Ry * Fold, Z);
				Out.U = u;
				Out.V = v;
				Out.W = FMath::Pow(v, 1.4f);
				Out.Piece = PieceIndex;
				Hint = FVector(FMath::Cos(Theta), FMath::Sin(Theta), 0.08f);
			});
		}

		FinalizeCloth(App, Cloth_Robe, Pelvis, Col::Coat, Col::CoatLining, true);
	}

	// 内层亚麻衬袍：侧后半围（62°→298°），前中敞开；透过外袍开衩与后中缝可见，颜色与深青外袍分层。
	void BuildTunicCloth(UChaogeHeroAppearance* App)
	{
		FClothPiece& P = Cloth[Cloth_Tunic];
		P.TrailGain = 0.024f;
		P.WindGain = 0.040f;
		P.LiftGain = 0.12f;
		P.WaveAmp = 0.006f;
		P.WaveSpeed = 0.95f;
		P.WaveFreqU = 5.0f;
		P.WaveFreqV = 2.2f;
		P.TangentialAmp = 0.005f;
		P.Seed = 1.85f;
		P.InnerOffset = 0.006f;

		const int32 Cols = 11, Rows = 5;
		AddClothGrid(P, Cols, Rows, [Cols, Rows](int32 IU, int32 IV, FClothVert& Out, FVector& Hint)
		{
			const float u = static_cast<float>(IU) / (Cols - 1);
			const float v = static_cast<float>(IV) / (Rows - 1);
			const float Theta = FMath::Lerp(62.0f, 298.0f, u) * K_DEG2RAD;
			const float Rt = FMath::Pow(v, 0.85f);
			const float Rx = FMath::Lerp(0.119f, 0.180f, Rt);
			const float Ry = FMath::Lerp(0.151f, 0.202f, Rt);
			const float Fold = 1.0f + 0.030f * v * FMath::Sin(5.0f * K_PI * u + 2.0f * v + 0.6f) + 0.010f * v * FMath::Sin(2.0f * K_PI * u);
			const float Z = 0.065f - 0.440f * FMath::Pow(v, 1.05f) + 0.008f * v * FMath::Sin(4.0f * K_PI * u + 1.1f);
			Out.BasePos = FVector(FMath::Cos(Theta) * Rx * Fold, FMath::Sin(Theta) * Ry * Fold, Z);
			Out.U = u;
			Out.V = v;
			Out.W = 0.52f * FMath::Pow(v, 1.4f);
			Out.Piece = 0.0f;
			Hint = FVector(FMath::Cos(Theta), FMath::Sin(Theta), 0.05f);
		});
		FinalizeCloth(App, Cloth_Tunic, Pelvis, Col::Tunic, Col::TunicLining, true);
	}

	void BuildSashCloth(UChaogeHeroAppearance* App)
	{
		FClothPiece& P = Cloth[Cloth_Sash];
		P.TrailGain = 0.032f;
		P.WindGain = 0.062f;
		P.LiftGain = 0.20f;
		P.WaveAmp = 0.016f;
		P.WaveSpeed = 1.25f;
		P.WaveFreqU = 3.2f;
		P.WaveFreqV = 1.7f;
		P.TangentialAmp = 0.045f;
		P.Seed = 2.1f;
		P.InnerOffset = 0.006f;

		auto AddTail = [&P](float Theta0Deg, float ThetaDriftDeg, float Rx0, float Rx1, float Ry0, float Ry1, float Z0, float Drop, float Width, float Ridge, float Twist, float PieceIdx)
		{
			const int32 Cols = 3, Rows = 8;
			AddClothGrid(P, Cols, Rows, [&](int32 IU, int32 IV, FClothVert& Out, FVector& Hint)
			{
				const float u = static_cast<float>(IU) / (Cols - 1);
				const float v = static_cast<float>(IV) / (Rows - 1);
				const float Theta = (Theta0Deg + ThetaDriftDeg * v) * K_DEG2RAD;
				const float Rt = FMath::Pow(v, 0.85f);
				const float Rx = FMath::Lerp(Rx0, Rx1, Rt);
				const float Ry = FMath::Lerp(Ry0, Ry1, Rt);
				// Z 相对腰结枢轴（0.083 m）：蹲伏时组件纵向压缩仍保持带顶锚定在腰结。
				const FVector Center(FMath::Cos(Theta) * Rx, FMath::Sin(Theta) * Ry, (Z0 - 0.083f) - Drop * FMath::Pow(v, 1.05f));
				FVector Normal(FMath::Cos(Theta) / FMath::Max(Rx, 0.01f), FMath::Sin(Theta) / FMath::Max(Ry, 0.01f), 0.0f);
				if (!Normal.Normalize()) Normal = FVector(-1.0f, 0.0f, 0.0f);
				FVector Tangent = FVector::CrossProduct(FVector::UpVector, Normal).GetSafeNormal();
				if (Tangent.IsNearlyZero()) Tangent = FVector(0.0f, 1.0f, 0.0f);
				const float RidgeOff = Ridge * FMath::Sin(K_PI * u) + Twist * FMath::Sin(K_PI * (v * 1.4f + 0.2f)) * (u - 0.5f) * 2.0f;
				Out.BasePos = Center + Tangent * ((u - 0.5f) * Width) + Normal * RidgeOff;
				Out.U = u;
				Out.V = v;
				Out.W = FMath::Pow(v, 1.25f);
				Out.Piece = PieceIdx;
				Hint = Normal + FVector(0.0f, 0.0f, 0.10f);
			});
		};

		// 两条朱红腰封垂带，压在左后袍摆外侧。
		AddTail(198.0f, 12.0f, 0.145f, 0.265f, 0.180f, 0.305f, 0.083f, 0.455f, 0.058f, 0.007f, 0.012f, 0.0f);
		AddTail(191.0f, -10.0f, 0.146f, 0.252f, 0.182f, 0.292f, 0.080f, 0.375f, 0.050f, 0.006f, 0.010f, 1.0f);

		FinalizeCloth(App, Cloth_Sash, Pelvis, Col::SashRed, Col::SashRedLining, false);
		if (P.Comp) P.Comp->SetRelativeLocation(FVector(0.0f, 0.0f, 0.083f));
	}

	void BuildHairRibbonCloth(UChaogeHeroAppearance* App)
	{
		FClothPiece& P = Cloth[Cloth_HairRibbon];
		P.TrailGain = 0.022f;
		P.WindGain = 0.044f;
		P.LiftGain = 0.13f;
		P.WaveAmp = 0.011f;
		P.WaveSpeed = 1.35f;
		P.WaveFreqU = 3.0f;
		P.WaveFreqV = 1.9f;
		P.TangentialAmp = 0.030f;
		P.Seed = 0.8f;
		P.InnerOffset = 0.004f;

		auto AddStrip = [&P](const FVector Pts[4], float Width, float Bulge, float PieceIdx)
		{
			const int32 Cols = 3, Rows = 7;
			const FVector ApproxN = FVector(-0.90f, 0.0f, 0.35f).GetSafeNormal();
			const FVector P0 = Pts[0], P1 = Pts[1], P2 = Pts[2], P3 = Pts[3];
			AddClothGrid(P, Cols, Rows, [&](int32 IU, int32 IV, FClothVert& Out, FVector& Hint)
			{
				const float u = static_cast<float>(IU) / (Cols - 1);
				const float v = static_cast<float>(IV) / (Rows - 1);
				const float Mt = 1.0f - v;
				const FVector Center = P0 * (Mt * Mt * Mt) + P1 * (3.0f * Mt * Mt * v) + P2 * (3.0f * Mt * v * v) + P3 * (v * v * v);
				FVector Tan = (P1 - P0) * (Mt * Mt) + (P2 - P1) * (2.0f * Mt * v) + (P3 - P2) * (v * v);
				if (!Tan.Normalize()) Tan = FVector(0.0f, 0.0f, -1.0f);
				FVector Across = FVector::CrossProduct(ApproxN, Tan).GetSafeNormal();
				if (Across.IsNearlyZero()) Across = FVector(0.0f, 1.0f, 0.0f);
				const float RidgeOff = Bulge * FMath::Sin(K_PI * u) + 0.006f * FMath::Sin(K_PI * (v * 1.3f + 0.25f)) * (u - 0.5f);
				Out.BasePos = Center + Across * ((u - 0.5f) * Width) + ApproxN * RidgeOff;
				Out.U = u;
				Out.V = v;
				Out.W = FMath::Pow(v, 1.30f);
				Out.Piece = PieceIdx;
				Hint = ApproxN;
			});
		};

		const FVector RibbonA[4] = {
			FVector(-0.078f, -0.016f, 0.272f),
			FVector(-0.122f, -0.032f, 0.168f),
			FVector(-0.168f, -0.038f, 0.048f),
			FVector(-0.206f, -0.022f, -0.070f)
		};
		const FVector RibbonB[4] = {
			FVector(-0.073f, 0.020f, 0.268f),
			FVector(-0.116f, 0.038f, 0.188f),
			FVector(-0.156f, 0.050f, 0.094f),
			FVector(-0.186f, 0.042f, 0.004f)
		};
		AddStrip(RibbonA, 0.032f, 0.004f, 0.0f);
		AddStrip(RibbonB, 0.028f, 0.004f, 1.0f);

		FinalizeCloth(App, Cloth_HairRibbon, HeadRoot, Col::SashRed, Col::SashRedLining, false);
		HairRibbonComp = P.Comp;
	}

	void BuildHeadCoverCloth(UChaogeHeroAppearance* App)
	{
		FClothPiece& P = Cloth[Cloth_HeadCover];
		P.TrailGain = 0.032f;
		P.WindGain = 0.055f;
		P.LiftGain = 0.20f;
		P.WaveAmp = 0.010f;
		P.WaveSpeed = 0.90f;
		P.WaveFreqU = 6.0f;
		P.WaveFreqV = 1.8f;
		P.TangentialAmp = 0.015f;
		P.Seed = 0.6f;
		P.InnerOffset = 0.008f;
		P.bClampForScroll = true; // 遮头蒙皮与负重皮卷同时出现时不穿入皮卷

		const int32 Cols = 12, Rows = 9;
		AddClothGrid(P, Cols, Rows, [Cols, Rows](int32 IU, int32 IV, FClothVert& Out, FVector& Hint)
		{
			const float u = static_cast<float>(IU) / (Cols - 1);
			const float v = static_cast<float>(IV) / (Rows - 1);
			const float Theta = (40.0f + 280.0f * u) * K_DEG2RAD;
			const float W = FMath::Abs(u - 0.5f) * 2.0f;
			const float HemZ = 0.225f + 0.205f * FMath::Pow(W, 1.2f) + 0.012f * FMath::Sin(3.0f * K_PI * u);
			const float TopZ = 0.852f;
			float Z = TopZ + (HemZ - TopZ) * v + 0.010f * v * FMath::Sin(5.0f * Theta + 1.3f);
			const float Tr = FMath::Pow(v, 0.60f);
			const float Rx = 0.272f * Tr;
			const float Ry = 0.305f * Tr;
			const float Fold = 1.0f + 0.048f * v * FMath::Sin(6.0f * Theta + 2.5f * v + 0.9f) + 0.018f * v * FMath::Sin(11.0f * Theta - 4.0f * v);
			const float Cx = -0.030f * FMath::Pow(1.0f - v, 1.5f);
			Out.BasePos = FVector(Cx + FMath::Cos(Theta) * Rx * Fold, FMath::Sin(Theta) * Ry * Fold, Z);
			Out.U = u;
			Out.V = v;
			Out.W = 0.85f * FMath::Pow(v, 1.40f);
			Out.Piece = 0.0f;
			Hint = FVector(FMath::Cos(Theta), FMath::Sin(Theta), 0.5f - 0.7f * v);
		});

		FinalizeCloth(App, Cloth_HeadCover, BodyRoot, Col::Hide, Col::HideLining, true);
		HeadCoverComp = P.Comp;
	}

	// ---- 总装 ----
	void BuildAll(UChaogeHeroAppearance* App, AChaogeCharacter* InOwner)
	{
		Owner = InOwner;
		Cloth.SetNum(Cloth_Count);
		BuildRig(App);
		BuildTorso(App);
		BuildWaist(App);
		BuildSatchel(App);
		BuildHead(App);
		BuildArms(App);
		BuildLegs(App);
		BuildCarryScroll(App);
		BuildMantleCloth(App);
		BuildRobeCloth(App);
		BuildTunicCloth(App);
		BuildSashCloth(App);
		BuildHairRibbonCloth(App);
		BuildHeadCoverCloth(App);
		ResetState();
	}

	void ResetState()
	{
		PrevYaw = Owner ? Owner->GetActorRotation().Yaw : 0.0f;
		PrevVelLocal = FVector::ZeroVector;
		AccelLocal = FVector::ZeroVector;
		YawRateS = 0.0f;
		MoveBlend = 0.0f;
		RunBlend = 0.0f;
		AirBlend = 0.0f;
		CrouchBlend = 0.0f;
		CarryBlend = 0.0f;
		Exertion = 0.0f;
		GaitPhase = 0.0f;
		WavePhase = 0.0f;
		BreathPhase = 0.0f;
		ClothVelLocal = FVector::ZeroVector;
		WindLocal = FVector::ZeroVector;
		LandOffset = 0.0f;
		LandVel = 0.0f;
		LastVertVel = 0.0f;
		bWasAirborne = false;
	}

	// ---- 每帧更新 ----
	void UpdateAll(UChaogeHeroAppearance* App, float DeltaSeconds, float TimeSeconds, bool bCrouched, bool bAirborne, float VerticalVelocity, bool bCarrying, bool bHeadCovered)
	{
		if (!Owner || !VisualRoot || !RigRoot || !Pelvis || !BodyRoot || !HeadRoot) return;
		const float Dt = FMath::Clamp(DeltaSeconds, 0.0f, 0.05f);

		// 1) 输入与平滑：速度/风/加速度/转向全部带滞后，保证走停、转向、冲刺自然过渡。
		const FRotator ActorRot = Owner->GetActorRotation();
		const FVector VelCm = Owner->GetVelocity();
		const FVector VelLocalRaw = ActorRot.UnrotateVector(VelCm * 0.01f);
		const float Speed = VelCm.Size2D() * 0.01f;
		const float CurYaw = ActorRot.Yaw;

		const float TargetRun = FMath::Clamp((Speed - 4.35f) / 3.75f, 0.0f, 1.0f);
		const float TargetMove = FMath::Clamp(Speed / 1.1f, 0.0f, 1.0f);
		MoveBlend = Damp(MoveBlend, TargetMove, Dt, 8.0f);
		RunBlend = Damp(RunBlend, TargetRun, Dt, 4.5f);
		CrouchBlend = Damp(CrouchBlend, bCrouched ? 1.0f : 0.0f, Dt, 10.0f);
		AirBlend = Damp(AirBlend, bAirborne ? 1.0f : 0.0f, Dt, 11.0f);
		CarryBlend = Damp(CarryBlend, bCarrying ? 1.0f : 0.0f, Dt, 5.0f);
		Exertion = Damp(Exertion, FMath::Clamp(RunBlend + 0.22f * MoveBlend, 0.0f, 1.0f), Dt, 0.55f);

		if (Dt > 1.0e-4f)
		{
			FVector AccelRaw = (VelLocalRaw - PrevVelLocal) / Dt;
			if (AccelRaw.SizeSquared() > 3600.0f) AccelRaw = AccelRaw.GetSafeNormal() * 60.0f;
			AccelLocal = DampVector(AccelLocal, AccelRaw, Dt, 7.0f);
			const float YawRate = FMath::Clamp(AngleDeltaDeg(PrevYaw, CurYaw) / Dt, -360.0f, 360.0f);
			YawRateS = Damp(YawRateS, YawRate, Dt, 5.0f);
		}
		PrevVelLocal = VelLocalRaw;
		PrevYaw = CurYaw;

		// 2) 落脚检测与阻尼弹簧（落地时髋部下沉、躯干前折，脚仍由 IK 钉在地面）。
		if (bAirborne)
		{
			LastVertVel = VerticalVelocity;
		}
		else if (bWasAirborne)
		{
			const float Impact = FMath::Clamp(-LastVertVel / 650.0f, 0.12f, 1.25f);
			LandVel -= 0.85f * Impact;
			LastVertVel = 0.0f;
		}
		bWasAirborne = bAirborne;
		if (Dt > 0.0f)
		{
			const int32 SubSteps = Dt > 0.016f ? 2 : 1;
			const float H = Dt / static_cast<float>(SubSteps);
			for (int32 Step = 0; Step < SubSteps; ++Step)
			{
				LandVel += (-150.0f * LandOffset - 17.0f * LandVel) * H;
				LandOffset += LandVel * H;
			}
			LandOffset = FMath::Clamp(LandOffset, -0.075f, 0.035f);
			if (!bAirborne && FMath::Abs(LandOffset) < 0.0002f && FMath::Abs(LandVel) < 0.001f)
			{
				LandOffset = 0.0f;
				LandVel = 0.0f;
			}
		}

		// 3) 步态相位只由实际位移推进（防止脚底打滑）；布料波相/呼吸随速度推进。
		//    步幅受 0.824 m 腿长约束，采用“前脚 ~0.21 m、后蹬 ~0.29–0.36 m”的非对称支撑行程；
		//    等效步幅 = 支撑行程 / 支撑相占比，支撑相内脚相对根节点精确后移速度 = 实际速度。
		const float SpeedNorm = FMath::Clamp(Speed / 8.1f, 0.0f, 1.0f);
		const float StanceFrac = FMath::Lerp(0.30f, 0.21f, RunBlend);
		const float ReachFront = FMath::Lerp(0.205f, 0.228f, RunBlend) * FMath::Lerp(1.0f, 0.82f, CrouchBlend);
		const float ReachBack = FMath::Lerp(0.290f, 0.360f, RunBlend) * FMath::Lerp(1.0f, 0.80f, CrouchBlend);
		const float Travel = ReachFront + ReachBack;
		const float VisualStride = Travel / FMath::Max(StanceFrac, 0.08f);
		if (Dt > 0.0f)
		{
			const float Advance = K_TWO_PI * (Speed / FMath::Max(VisualStride, 1.0f)) * Dt * MoveBlend;
			GaitPhase = FMath::Fmod(GaitPhase + Advance, K_TWO_PI);
			if (GaitPhase < 0.0f) GaitPhase += K_TWO_PI;

			// 不按 2π 整数倍回绕：次级谐波含 1.57/1.15 等非整数倍速率，回绕会产生可见跳变；浮点精度足够连续运行数小时。
			WavePhase += Dt * FMath::Lerp(2.4f, 8.2f, SpeedNorm) * (0.70f + 0.50f * Exertion + 0.15f * MoveBlend);

			BreathPhase = FMath::Fmod(BreathPhase + K_TWO_PI * Dt * (0.24f + 0.20f * Exertion + 0.02f * CrouchBlend), K_TWO_PI);

			// 默认（角色朝向 +X）风从前方偏右吹向后方，披肩与发带在站立时也有轻微向后鼓动。
			const FVector WindWorld(
				-(1.15f + 0.85f * FMath::Sin(TimeSeconds * 0.37f + 0.4f) + 0.35f * FMath::Sin(TimeSeconds * 1.13f + 1.7f)),
				0.60f + 0.55f * FMath::Sin(TimeSeconds * 0.29f + 2.1f) + 0.20f * FMath::Sin(TimeSeconds * 0.97f + 0.3f),
				0.04f);
			const FVector WindTarget = ActorRot.UnrotateVector(WindWorld);
			WindLocal = DampVector(WindLocal, WindTarget, Dt, 1.6f);
			ClothVelLocal = DampVector(ClothVelLocal, VelLocalRaw, Dt, 4.2f);
		}

		const float BreathAmp = 0.80f + 0.45f * Exertion + 0.20f * CrouchBlend;
		const float BreathS = BreathAmp * FMath::Sin(BreathPhase);
		const float Phase = GaitPhase;
		const float CosP = FMath::Cos(Phase);
		const float SinP = FMath::Sin(Phase);

		// 4) 脚落地根节点（随蹲伏胶囊半高变化仍贴地）。
		const float HalfHeight = Owner->GetCapsuleComponent() ? Owner->GetCapsuleComponent()->GetScaledCapsuleHalfHeight() : 88.0f;
		VisualRoot->SetRelativeLocation(FVector(0.0f, 0.0f, -HalfHeight));

		// 5) 骨盆：步幅起伏、左右移重、落地弹簧、深蹲（下降 0.55 m、后移 0.125 m）。
		const float EffLand = LandOffset * (1.0f - 0.35f * CrouchBlend); // 蹲伏时减小落地压缩，避免膝/袍摆触地
		const float SwayAmp = FMath::Lerp(0.010f, 0.020f, RunBlend) * MoveBlend * (1.0f - AirBlend);
		const float BobAmp = FMath::Lerp(0.020f, 0.040f, RunBlend) * MoveBlend * (1.0f - 0.30f * CrouchBlend) * (1.0f - AirBlend);
		const float BobZ = -BobAmp * (0.5f + 0.5f * FMath::Cos(2.0f * Phase));
		const float AccelX = FMath::Clamp(AccelLocal.X, -12.0f, 12.0f);
		const float AccelY = FMath::Clamp(AccelLocal.Y, -12.0f, 12.0f);
		const float PelvisX = -0.125f * CrouchBlend - 0.0020f * AccelX;
		const float PelvisY = -SinP * SwayAmp - 0.0015f * AccelY;
		const float PelvisZ = 0.912f - 0.550f * CrouchBlend + BobZ + EffLand - 0.0006f * BreathS;
		const float PelvisYawDeg = FMath::Lerp(4.0f, 7.0f, RunBlend) * CosP * MoveBlend * (1.0f - AirBlend) * (1.0f - 0.45f * CrouchBlend);
		const FVector PelvisLoc(PelvisX, PelvisY, PelvisZ);
		Pelvis->SetRelativeLocation(PelvisLoc);
		Pelvis->SetRelativeRotation(FRotator(0.0f, PelvisYawDeg, 0.0f));

		// 6) 躯干：前倾随速度，加减速带来后仰/前扑惯性，转向带入弯侧倾；胸腔随呼吸扩张。
		//    蹲伏时深前倾 69° 并收拢头部（见下），配合 0.8 m 蹲伏胶囊穿过王宫矮门。
		const float AirLean = FMath::Clamp(-VerticalVelocity * 0.006f, -2.5f, 5.0f) * AirBlend;
		float LeanFwdDeg = (1.3f * MoveBlend + 4.0f * RunBlend + 1.8f * CarryBlend * (1.0f - 0.6f * CrouchBlend) + 69.0f * CrouchBlend) * (1.0f - 0.45f * AirBlend)
			+ AirLean + FMath::Max(0.0f, -EffLand) * 35.0f * (1.0f - 0.4f * CrouchBlend);
		const float InertiaPitchDeg = FMath::Clamp(AccelLocal.X * 0.55f, -6.0f, 6.0f) * (1.0f - 0.5f * AirBlend);
		const float BodyPitchDeg = -LeanFwdDeg + InertiaPitchDeg;
		// 正 Roll：躯干顶部倒向 +Y（右）。向右加速时上身后仰向左 → 负 roll；右转入弯时向心内倾向右 → 正 roll。
		const float BodyRollDeg = -FMath::Clamp(AccelLocal.Y * 0.50f, -5.0f, 5.0f) * (1.0f - 0.5f * AirBlend)
			+ FMath::Clamp(YawRateS * Speed * 0.008f, -3.0f, 3.0f) * MoveBlend * (1.0f - AirBlend);
		const float BodyYawDeg = -0.75f * PelvisYawDeg + FMath::Clamp(YawRateS * 0.012f, -2.5f, 2.5f) * (1.0f - 0.5f * MoveBlend);
		BodyRoot->SetRelativeLocation(FVector(0.0f, 0.0f, 0.045f + 0.0025f * BreathS));
		BodyRoot->SetRelativeRotation(FRotator(BodyPitchDeg, BodyYawDeg, BodyRollDeg));
		BodyRoot->SetRelativeScale3D(FVector(1.0f + 0.010f * BreathS, 1.0f + 0.016f * BreathS, 1.0f + 0.006f * BreathS));

		// 7) 头部：站立/移动时主动稳定并轻微张望；深蹲时跟随躯干收拢（避免头顶超出 0.8 m 蹲伏胶囊）。
		const float IdleLook = (1.0f - MoveBlend) * (1.0f - 0.8f * CrouchBlend);
		const float LookYawDeg = IdleLook * (5.5f * FMath::Sin(TimeSeconds * 0.21f) + 2.0f * FMath::Sin(TimeSeconds * 0.37f + 1.1f))
			+ 2.2f * FMath::Sin(TimeSeconds * 0.17f + 0.4f) * (1.0f - IdleLook) * (1.0f - CrouchBlend);
		float LookPitchDeg = IdleLook * 1.6f * FMath::Sin(TimeSeconds * 0.16f + 0.5f) - 0.8f * RunBlend + 1.0f * CrouchBlend + 1.8f * AirBlend;
		LookPitchDeg += AirBlend * FMath::Clamp(VerticalVelocity * 0.004f, -2.0f, 2.0f);
		const float HeadCounter = FMath::Lerp(0.58f, 0.10f, CrouchBlend);
		const float HeadRelYaw = -0.78f * (PelvisYawDeg + BodyYawDeg) + LookYawDeg;
		const float HeadRelPitch = -HeadCounter * BodyPitchDeg + LookPitchDeg + 0.7f * BreathS + FMath::Max(0.0f, -EffLand) * 18.0f * (1.0f - 0.4f * CrouchBlend);
		const float HeadRelRoll = -0.62f * BodyRollDeg + IdleLook * 1.2f * FMath::Sin(TimeSeconds * 0.13f + 2.0f);
		HeadRoot->SetRelativeLocation(FVector(0.0f, 0.0f, 0.50f + 0.0020f * BreathS - 0.003f * CrouchBlend));
		HeadRoot->SetRelativeRotation(FRotator(HeadRelPitch, HeadRelYaw, HeadRelRoll));

		// 8) 双腿：解析式两段 IK。支撑相脚相对根节点匀速后移，离地相抬起并甩到前方；
		//    脚掌俯仰在脚跟着地→放平→蹬地间过渡，自动补偿脚踝高度；蹲伏/滞空/落地共用同一求解器。
		const float L1 = 0.412f, L2 = 0.412f;
		const float MaxLen = L1 + L2 - 0.003f;
		const float LiftH = FMath::Lerp(0.085f, 0.230f, RunBlend) * (1.0f - 0.35f * CrouchBlend);
		const float HeelPitch = FMath::Lerp(11.0f, 6.0f, RunBlend) * K_DEG2RAD;
		const float PushPitch = FMath::Lerp(20.0f, 32.0f, RunBlend) * K_DEG2RAD;
		const float PushComp = FMath::Lerp(0.205f, 0.185f, RunBlend); // 蹬地时踝部额外抬升，保持鞋尖贴地
		const FRotator InvPelvisRot(0.0f, -PelvisYawDeg, 0.0f);
		const float PhaseNorm = Phase / K_TWO_PI;
		const float Rise = FMath::Clamp(VerticalVelocity / 550.0f, -1.0f, 1.0f);

		for (int32 SideI = 0; SideI < 2; ++SideI)
		{
			const float Side = SideI == 0 ? -1.0f : 1.0f;
			float P = FMath::Fmod(PhaseNorm + (Side > 0.0f ? 0.5f : 0.0f), 1.0f);
			if (P < 0.0f) P += 1.0f;

			float GX = 0.0f, GLift = 0.0f, GPitch = 0.0f;
			if (P < StanceFrac)
			{
				const float T = P / FMath::Max(StanceFrac, 0.05f);
				GX = ReachFront - Travel * T;
				if (T < 0.16f) GPitch = FMath::Lerp(HeelPitch, 0.0f, Smooth01(T / 0.16f));
				else if (T > 0.66f) GPitch = FMath::Lerp(0.0f, -PushPitch, Smooth01((T - 0.66f) / 0.34f));
			}
			else
			{
				const float U = (P - StanceFrac) / FMath::Max(1.0f - StanceFrac, 0.05f);
				GX = FMath::Lerp(-ReachBack, ReachFront, Smooth01(U));
				GLift = LiftH * FMath::Pow(FMath::Max(0.0f, FMath::Sin(K_PI * U)), 1.10f);
				GPitch = FMath::Lerp(-PushPitch, HeelPitch, Smooth01(U));
			}

			const float IdleX = (Side < 0.0f ? 0.030f : -0.025f) + 0.010f * CrouchBlend;
			const float IdleOutDeg = Side * 5.0f;
			const float Xg = FMath::Lerp(IdleX, GX, MoveBlend);
			float Yg = FMath::Lerp(Side * 0.118f, Side * 0.108f, MoveBlend);
			Yg = FMath::Lerp(Yg, Side * 0.128f, CrouchBlend);
			const float PitchG = GPitch * MoveBlend;
			const float CompG = FMath::Max(0.0f, PitchG) * 0.070f + FMath::Max(0.0f, -PitchG) * PushComp;
			const FVector GroundTargetRig(Xg, Yg, 0.085f + CompG + GLift * MoveBlend);

			// 滞空姿态：前脚略抬、后脚收踢，随升降速度张合。
			const float AirLift = FMath::Max(0.02f, (Side < 0.0f ? 0.135f : 0.065f) + Rise * (Side < 0.0f ? 0.045f : 0.025f));
			const float AirPitch = (-18.0f - (Side < 0.0f ? 0.0f : 8.0f)) * K_DEG2RAD;
			const float AirComp = FMath::Max(0.0f, AirPitch) * 0.070f + FMath::Max(0.0f, -AirPitch) * PushComp;
			const FVector AirTargetRig(Side < 0.0f ? 0.105f : -0.085f, Side * 0.112f, 0.085f + AirComp + AirLift);

			const FVector TargetRig = FMath::Lerp(GroundTargetRig, AirTargetRig, AirBlend);
			const float DesiredPitch = FMath::Lerp(PitchG, AirPitch, AirBlend);
			const float FootYawDeg = -PelvisYawDeg + IdleOutDeg * (1.0f - MoveBlend) * (1.0f - AirBlend);

			const FVector TargetLocal = InvPelvisRot.RotateVector(TargetRig - PelvisLoc);
			const float Dx = TargetLocal.X;
			const float Dz = TargetLocal.Z + 0.015f; // 减去髋关节本地高度 -0.015
			const float Dist = FMath::Clamp(FMath::Sqrt(Dx * Dx + Dz * Dz), 0.16f, MaxLen); // 下限允许深蹲时小腿完全折叠
			const float Theta = FMath::Atan2(Dx, -Dz);
			const float CosAlpha = FMath::Clamp((L1 * L1 + Dist * Dist - L2 * L2) / (2.0f * L1 * Dist), -1.0f, 1.0f);
			const float Alpha = FMath::Acos(CosAlpha);
			const float ThighPitch = Theta + Alpha;
			const float CosKnee = FMath::Clamp((L1 * L1 + L2 * L2 - Dist * Dist) / (2.0f * L1 * L2), -1.0f, 1.0f);
			const float KneeFlex = K_PI - FMath::Acos(CosKnee);
			const float ShinGlobal = ThighPitch - KneeFlex;
			const float FootLocal = DesiredPitch - ShinGlobal;

			HipPivot[SideI]->SetRelativeRotation(FRotator(ThighPitch * K_RAD2DEG, 0.0f, 0.0f));
			KneePivot[SideI]->SetRelativeRotation(FRotator(-KneeFlex * K_RAD2DEG, 0.0f, 0.0f));
			FootPivot[SideI]->SetRelativeRotation(FRotator(FootLocal * K_RAD2DEG, FootYawDeg, 0.0f));
		}

		// 9) 双臂：与对侧腿反相摆动，肘部随前摆加深；负重时收幅前抱，奔跑时抬肘，滞空时外展保持平衡。
		for (int32 SideI = 0; SideI < 2; ++SideI)
		{
			const float Side = SideI == 0 ? -1.0f : 1.0f;
			const float ArmSwingAmp = FMath::Lerp(20.0f, 44.0f, RunBlend) * MoveBlend * (1.0f - 0.30f * CarryBlend) * (1.0f - 0.50f * CrouchBlend) * (1.0f - 0.65f * AirBlend);
			// 蹲伏时上身前倾 69°，双臂相对躯干前摆约 56° 以在胸腹前自然垂落并向前探路。
			const float BasePitch = 2.5f + 9.0f * CarryBlend + 56.0f * CrouchBlend + 4.0f * AirBlend;
			const float ArmPitch = BasePitch + Side * ArmSwingAmp * FMath::Cos(Phase - 0.12f * RunBlend) + AirBlend * (Side > 0.0f ? 5.0f : -5.0f);
			// 正 Roll 使下垂手臂倒向 -Y，所以右臂外展用负 roll、左臂外展用正 roll。
			const float ArmRoll = -Side * (5.0f + 2.5f * RunBlend + 0.8f * BreathS * (0.6f + 0.4f * MoveBlend) + 20.0f * AirBlend - 3.0f * CarryBlend - 1.5f * CrouchBlend);
			const float ShoulderZ = 0.412f + 0.0030f * BreathS + 0.006f * CrouchBlend + 0.006f * CarryBlend;
			ArmPivot[SideI]->SetRelativeLocation(FVector(0.006f * CarryBlend, Side * (0.200f - 0.005f * CarryBlend), ShoulderZ));
			ArmPivot[SideI]->SetRelativeRotation(FRotator(ArmPitch, 0.0f, ArmRoll));

			float ElbowBase = FMath::Lerp(12.0f, 20.0f, MoveBlend) + 44.0f * RunBlend + 28.0f * CarryBlend + 58.0f * CrouchBlend + 14.0f * AirBlend;
			float ElbowPitch = ElbowBase + MoveBlend * (1.0f - 0.5f * AirBlend) * Side * (8.0f + 6.0f * RunBlend) * FMath::Cos(Phase - 0.35f);
			if (Side > 0.0f) ElbowPitch += 8.0f * CarryBlend;
			ElbowPitch = FMath::Clamp(ElbowPitch, 4.0f, 105.0f);
			ElbowPivot[SideI]->SetRelativeRotation(FRotator(ElbowPitch, 0.0f, 0.0f));
		}

		// 10) 布料：披肩 / 袍摆 / 垂带每帧更新；遮头蒙皮与发带按可见性更新，省掉不可见开销。
		FClothContext Ctx;
		Ctx.VelLocal = ClothVelLocal;
		Ctx.WindLocal = WindLocal;
		Ctx.CarryAlpha = CarryBlend;
		Ctx.SpeedNorm = SpeedNorm;
		Ctx.GaitPhase = Phase;
		Ctx.WavePhase = WavePhase;
		if (Cloth.Num() == Cloth_Count)
		{
			// 蹲伏时袍摆/衬袍/垂带纵向压褶到 38%、横向略撑开，随骨盆下降而不拖地；垂带枢轴锚在腰结处。
			const float ClothZ = FMath::Lerp(1.0f, 0.38f, CrouchBlend);
			const float ClothXY = FMath::Lerp(1.0f, 1.10f, CrouchBlend);
			const FVector ClothScale(ClothXY, ClothXY, ClothZ);
			if (Cloth[Cloth_Robe].Comp) Cloth[Cloth_Robe].Comp->SetRelativeScale3D(ClothScale);
			if (Cloth[Cloth_Tunic].Comp) Cloth[Cloth_Tunic].Comp->SetRelativeScale3D(ClothScale);
			if (Cloth[Cloth_Sash].Comp) Cloth[Cloth_Sash].Comp->SetRelativeScale3D(ClothScale);
			UpdateClothBuffers(Cloth[Cloth_Mantle], Ctx);
			UpdateClothBuffers(Cloth[Cloth_Robe], Ctx);
			UpdateClothBuffers(Cloth[Cloth_Tunic], Ctx);
			UpdateClothBuffers(Cloth[Cloth_Sash], Ctx);
			if (!bHeadCovered)
			{
				UpdateClothBuffers(Cloth[Cloth_HairRibbon], Ctx);
			}
			if (bHeadCovered)
			{
				UpdateClothBuffers(Cloth[Cloth_HeadCover], Ctx);
			}
		}
	}
};

} // namespace ChaogeHeroDetail

// 头文件中仅前向声明的嵌套实现类型，在此继承独立命名空间内的实际实现。
struct UChaogeHeroAppearance::FImpl : public ChaogeHeroDetail::FHeroImpl
{
};

// ============================================================================
// UChaogeHeroAppearance
// ============================================================================

UChaogeHeroAppearance::UChaogeHeroAppearance()
	: Impl(new FImpl())
{
}

void UChaogeHeroAppearance::BeginDestroy()
{
	delete Impl;
	Impl = nullptr;
	bBuilt = false;
	Super::BeginDestroy();
}

void UChaogeHeroAppearance::RegisterOwnedVisual(UActorComponent* Comp)
{
	if (Comp)
	{
		OwnedVisuals.Add(Comp);
	}
}

UMaterialInstanceDynamic* UChaogeHeroAppearance::GetMaterial(uint32 HexRGB)
{
	if (!BaseMaterial) return nullptr;
	UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(BaseMaterial, this);
	if (MID)
	{
		MID->SetVectorParameterValue(FName(TEXT("Color")), Chaoge::FromHex(HexRGB));
		MaterialInstances.Add(MID);
	}
	return MID;
}

void UChaogeHeroAppearance::Build(AChaogeCharacter* InOwner)
{
	if (bBuilt || !InOwner || !Impl) return;
	Owner = InOwner;
	if (!BaseMaterial)
	{
		BaseMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
		if (!BaseMaterial)
		{
			UE_LOG(LogChaoge, Warning, TEXT("行旅者外观未找到 BasicShapeMaterial，将使用默认材质。"));
		}
	}
	Impl->BuildAll(this, InOwner);
	VisualRoot = Impl->VisualRoot;
	bBuilt = true;
	ApplyExternalVisibility();
	Impl->UpdateAll(this, 0.0f, 0.0f, false, false, 0.0f, bDesiredCarrying, bDesiredHeadCovered);
}

void UChaogeHeroAppearance::Update(float DeltaSeconds, float TimeSeconds, bool bCrouched, bool bAirborne, float VerticalVelocity, bool bCarryingScroll, bool bHeadCovered)
{
	if (!bBuilt || !Impl || !Owner) return;
	if (bHeadCovered != bDesiredHeadCovered) SetHeadCovered(bHeadCovered);
	if (bCarryingScroll != bDesiredCarrying) SetCarryingScroll(bCarryingScroll);
	Impl->UpdateAll(this, DeltaSeconds, TimeSeconds, bCrouched, bAirborne, VerticalVelocity, bDesiredCarrying, bDesiredHeadCovered);
}

void UChaogeHeroAppearance::ResetMotion()
{
	if (Impl)
	{
		Impl->ResetState();
	}
}

void UChaogeHeroAppearance::ApplyExternalVisibility()
{
	if (!Impl) return;
	if (Impl->HeadCoverComp)
	{
		Impl->HeadCoverComp->SetVisibility(bShown && bDesiredHeadCovered);
	}
	if (Impl->HairRibbonComp)
	{
		Impl->HairRibbonComp->SetVisibility(bShown && !bDesiredHeadCovered);
	}
	if (Impl->CarryScrollComp)
	{
		Impl->CarryScrollComp->SetVisibility(bShown && bDesiredCarrying);
	}
}

void UChaogeHeroAppearance::SetHeadCovered(bool bCovered)
{
	bDesiredHeadCovered = bCovered;
	if (bBuilt) ApplyExternalVisibility();
}

void UChaogeHeroAppearance::SetCarryingScroll(bool bCarry)
{
	bDesiredCarrying = bCarry;
	if (bBuilt) ApplyExternalVisibility();
}

void UChaogeHeroAppearance::SetShown(bool bInShown)
{
	bShown = bInShown;
	if (VisualRoot)
	{
		VisualRoot->SetVisibility(bShown, true);
	}
	if (bBuilt) ApplyExternalVisibility();
}

int32 UChaogeHeroAppearance::GetVisualTriangleCount() const
{
	return Impl ? Impl->TotalTris : 0;
}

int32 UChaogeHeroAppearance::GetVisualSectionCount() const
{
	return Impl ? Impl->TotalSections : 0;
}
