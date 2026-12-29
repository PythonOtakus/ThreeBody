#pragma once

// 朝歌外景私有实现（非反射；仅由 ThreeBodyWorldDirector.cpp 包含，不参与 UHT，不单独编译）。
// 内容：低开销分层程序网格（周文王 / 追随者）、B 营火碎岩环与焦木余烬、枯树分叉，
// 以及仅供 UpdateVisuals 使用的少量运行时姿态 / 火星状态（静态表按 WorldDirector 弱引用索引）。
// 不改变任何头文件、类布局、碰撞体或玩法数据。

namespace ThreeBodyDirectorPrivate
{
	// ========================================================================
	// 基础工具与低频曲线
	// ========================================================================

	inline float Frac(float V)
	{
		return V - FMath::FloorToFloat(V);
	}

	inline FVector SafeNormal(const FVector& V, const FVector& Fallback = FVector::UpVector)
	{
		const FVector N = V.GetSafeNormal();
		return N.IsNearlyZero() ? Fallback : N;
	}

	/** 篝火共用低频亮度包络（策划案：火光、火焰、余烬与火星共用同一条低频曲线，不逐帧随机闪烁）。 */
	inline float FireEnvelope(float Time, float Phase)
	{
		return 0.90f
			+ 0.070f * FMath::Sin(Time * 1.35f + Phase)
			+ 0.038f * FMath::Sin(Time * 2.75f + Phase * 1.7f + 0.6f)
			+ 0.022f * FMath::Sin(Time * 5.10f + Phase * 0.4f + 1.9f);
	}

	/** 低频阵风（-1..1）：用于火舌偏移、余烬呼吸与火星漂移，与亮度包络分开避免机械同步。 */
	inline float FireGust(float Time, float Phase)
	{
		return 0.50f * FMath::Sin(Time * 0.43f + Phase * 0.37f)
			+ 0.32f * FMath::Sin(Time * 0.81f + Phase * 1.30f + 1.1f)
			+ 0.18f * FMath::Sin(Time * 1.55f + Phase * 0.80f + 2.3f);
	}

	// ========================================================================
	// 网格构建器（所有坐标为米；提交时再转厘米并减去组件枢轴原点）
	// ========================================================================

	struct FSection
	{
		uint32 Hex = 0;
		TArray<FVector> Verts;
		TArray<FVector> Normals;
		TArray<int32> Tris;
	};

	struct FBuilder
	{
		TArray<FSection> Secs;

		int32 Section(uint32 Hex)
		{
			for (int32 I = 0; I < Secs.Num(); ++I)
			{
				if (Secs[I].Hex == Hex) return I;
			}
			FSection S;
			S.Hex = Hex;
			return Secs.Add(MoveTemp(S));
		}

		int32 AddVert(int32 S, const FVector& P)
		{
			FSection& Sec = Secs[S];
			Sec.Verts.Add(P);
			Sec.Normals.Add(FVector::ZeroVector);
			return Sec.Verts.Num() - 1;
		}
	};

	/** 按外法线提示自动校正 UE 正面绕序（可见法线 = -Cross(V1-V0, V2-V0)），并累加平滑法线。 */
	inline void AddTriHint(FBuilder& B, int32 S, int32 IA, int32 IB, int32 IC, const FVector& OutHint)
	{
		FSection& Sec = B.Secs[S];
		if (!Sec.Verts.IsValidIndex(IA) || !Sec.Verts.IsValidIndex(IB) || !Sec.Verts.IsValidIndex(IC)) return;
		const FVector& A = Sec.Verts[IA];
		const FVector& Bv = Sec.Verts[IB];
		const FVector& C = Sec.Verts[IC];
		FVector CrossV = FVector::CrossProduct(Bv - A, C - A);
		if (CrossV.SizeSquared() < 1e-14f) return;
		int32 V1 = IB, V2 = IC;
		if (FVector::DotProduct(CrossV, OutHint) > 0.0f)
		{
			Swap(V1, V2);
			CrossV = -CrossV;
		}
		Sec.Tris.Add(IA);
		Sec.Tris.Add(V1);
		Sec.Tris.Add(V2);
		const FVector N = -CrossV;
		Sec.Normals[IA] += N;
		Sec.Normals[V1] += N;
		Sec.Normals[V2] += N;
	}

	/** 硬边平面三角形（碎岩 / 包边用，独立顶点 + 面法线）。 */
	inline void AddFlatTri(FBuilder& B, int32 S, const FVector& P0, const FVector& P1, const FVector& P2, const FVector& OutHint)
	{
		FVector CrossV = FVector::CrossProduct(P1 - P0, P2 - P0);
		if (CrossV.SizeSquared() < 1e-14f) return;
		FVector A = P0, Bv = P1, C = P2;
		if (FVector::DotProduct(CrossV, OutHint) > 0.0f)
		{
			Swap(Bv, C);
			CrossV = -CrossV;
		}
		const FVector N = SafeNormal(-CrossV);
		const int32 I0 = B.AddVert(S, A);
		const int32 I1 = B.AddVert(S, Bv);
		const int32 I2 = B.AddVert(S, C);
		FSection& Sec = B.Secs[S];
		Sec.Tris.Add(I0);
		Sec.Tris.Add(I1);
		Sec.Tris.Add(I2);
		Sec.Normals[I0] = N;
		Sec.Normals[I1] = N;
		Sec.Normals[I2] = N;
	}

	inline void AddBoxAxes(FBuilder& B, int32 S, const FVector& C, const FVector& AX, const FVector& AY, const FVector& AZ)
	{
		const FVector Axes[3] = { AX, AY, AZ };
		for (int32 F = 0; F < 3; ++F)
		{
			const FVector& N = Axes[F];
			const FVector& U = Axes[(F + 1) % 3];
			const FVector& V = Axes[(F + 2) % 3];
			for (int32 Sign = -1; Sign <= 1; Sign += 2)
			{
				const FVector Fc = C + N * static_cast<float>(Sign);
				const int32 I0 = B.AddVert(S, Fc - U - V);
				const int32 I1 = B.AddVert(S, Fc + U - V);
				const int32 I2 = B.AddVert(S, Fc + U + V);
				const int32 I3 = B.AddVert(S, Fc - U + V);
				const FVector Hint = N * static_cast<float>(Sign);
				AddTriHint(B, S, I0, I1, I2, Hint);
				AddTriHint(B, S, I0, I2, I3, Hint);
			}
		}
	}

	inline void AddBox(FBuilder& B, int32 S, const FVector& C, const FVector& HalfExt, const FRotator& Rot = FRotator::ZeroRotator)
	{
		const FVector AX = Rot.RotateVector(FVector(HalfExt.X, 0.0f, 0.0f));
		const FVector AY = Rot.RotateVector(FVector(0.0f, HalfExt.Y, 0.0f));
		const FVector AZ = Rot.RotateVector(FVector(0.0f, 0.0f, HalfExt.Z));
		AddBoxAxes(B, S, C, AX, AY, AZ);
	}

	/** 竖向放样环（躯干 / 裙摆 / 头骨 / 发冠 / 腰带）：FoldAmp 产生垂褶。 */
	struct FLoftRing
	{
		float Z = 0.0f;
		float Cx = 0.0f;
		float Cy = 0.0f;
		float Rx = 0.1f;
		float Ry = 0.1f;
		float FoldAmp = 0.0f;
		float FoldFreq = 0.0f;
		float FoldPhase = 0.0f;
	};

	inline FVector LoftPoint(const FLoftRing& Ring, float Ang)
	{
		const float Mod = 1.0f + Ring.FoldAmp * FMath::Sin(Ring.FoldFreq * Ang + Ring.FoldPhase);
		return FVector(Ring.Cx + FMath::Cos(Ang) * Ring.Rx * Mod, Ring.Cy + FMath::Sin(Ang) * Ring.Ry * Mod, Ring.Z);
	}

	inline void AddLoftZ(FBuilder& B, int32 S, const TArray<FLoftRing>& Rings, int32 Sides, bool bCapBottom, bool bCapTop)
	{
		const int32 R = Rings.Num();
		if (R < 2 || Sides < 3) return;
		TArray<int32> Idx;
		Idx.Reserve(R * Sides);
		for (int32 J = 0; J < R; ++J)
		{
			for (int32 K = 0; K < Sides; ++K)
			{
				const float Ang = 2.0f * PI * static_cast<float>(K) / static_cast<float>(Sides);
				Idx.Add(B.AddVert(S, LoftPoint(Rings[J], Ang)));
			}
		}
		for (int32 J = 0; J < R - 1; ++J)
		{
			const FVector AxisC(
				0.5f * (Rings[J].Cx + Rings[J + 1].Cx),
				0.5f * (Rings[J].Cy + Rings[J + 1].Cy),
				0.5f * (Rings[J].Z + Rings[J + 1].Z));
			for (int32 K = 0; K < Sides; ++K)
			{
				const int32 K1 = (K + 1) % Sides;
				const int32 A = Idx[J * Sides + K];
				const int32 Bv = Idx[J * Sides + K1];
				const int32 C = Idx[(J + 1) * Sides + K];
				const int32 D = Idx[(J + 1) * Sides + K1];
				const TArray<FVector>& V = B.Secs[S].Verts;
				const FVector H1 = (V[A] + V[C] + V[Bv]) / 3.0f - AxisC;
				const FVector H2 = (V[Bv] + V[C] + V[D]) / 3.0f - AxisC;
				AddTriHint(B, S, A, C, Bv, H1);
				AddTriHint(B, S, Bv, C, D, H2);
			}
		}
		if (bCapBottom)
		{
			const int32 CI = B.AddVert(S, FVector(Rings[0].Cx, Rings[0].Cy, Rings[0].Z));
			for (int32 K = 0; K < Sides; ++K)
			{
				const int32 K1 = (K + 1) % Sides;
				AddTriHint(B, S, CI, Idx[K], Idx[K1], FVector(0.0f, 0.0f, -1.0f));
			}
		}
		if (bCapTop)
		{
			const int32 Base = (R - 1) * Sides;
			const int32 CI = B.AddVert(S, FVector(Rings[R - 1].Cx, Rings[R - 1].Cy, Rings[R - 1].Z));
			for (int32 K = 0; K < Sides; ++K)
			{
				const int32 K1 = (K + 1) % Sides;
				AddTriHint(B, S, CI, Idx[Base + K], Idx[Base + K1], FVector(0.0f, 0.0f, 1.0f));
			}
		}
	}

	inline void AddEllipsoid(FBuilder& B, int32 S, const FVector& C, const FVector& R, const FRotator& Rot = FRotator::ZeroRotator, int32 LatSegs = 6, int32 LonSegs = 10)
	{
		const int32 Lat = FMath::Clamp(LatSegs, 2, 24);
		const int32 Lon = FMath::Clamp(LonSegs, 3, 32);
		const int32 Rings = Lat - 1;
		TArray<int32> RingIdx;
		RingIdx.Reserve(Rings * Lon);
		for (int32 I = 1; I < Lat; ++I)
		{
			const float LatA = -PI * 0.5f + PI * static_cast<float>(I) / static_cast<float>(Lat);
			const float Cl = FMath::Cos(LatA), Sl = FMath::Sin(LatA);
			for (int32 K = 0; K < Lon; ++K)
			{
				const float LonA = 2.0f * PI * static_cast<float>(K) / static_cast<float>(Lon);
				const FVector Local(Cl * FMath::Cos(LonA) * R.X, Cl * FMath::Sin(LonA) * R.Y, Sl * R.Z);
				RingIdx.Add(B.AddVert(S, C + Rot.RotateVector(Local)));
			}
		}
		const int32 South = B.AddVert(S, C + Rot.RotateVector(FVector(0.0f, 0.0f, -R.Z)));
		const int32 North = B.AddVert(S, C + Rot.RotateVector(FVector(0.0f, 0.0f, R.Z)));
		auto RingI = [&](int32 Ring, int32 K) -> int32
		{
			return RingIdx[(Ring - 1) * Lon + (K % Lon)];
		};
		// 南极帽
		for (int32 K = 0; K < Lon; ++K)
		{
			const FVector P0 = B.Secs[S].Verts[RingI(1, K)];
			const FVector P1 = B.Secs[S].Verts[RingI(1, K + 1)];
			const FVector Hint = (P0 + P1) * 0.5f - C + FVector(0.0f, 0.0f, -R.Z * 0.5f);
			AddTriHint(B, S, South, RingI(1, K), RingI(1, K + 1), Hint);
		}
		// 中间带
		for (int32 Ring = 1; Ring < Rings; ++Ring)
		{
			for (int32 K = 0; K < Lon; ++K)
			{
				const int32 A = RingI(Ring, K);
				const int32 Bv = RingI(Ring, K + 1);
				const int32 Cc = RingI(Ring + 1, K);
				const int32 D = RingI(Ring + 1, K + 1);
				const FVector Mid = (B.Secs[S].Verts[A] + B.Secs[S].Verts[Bv] + B.Secs[S].Verts[Cc] + B.Secs[S].Verts[D]) * 0.25f;
				const FVector Hint = Mid - C;
				AddTriHint(B, S, A, Cc, Bv, Hint);
				AddTriHint(B, S, Bv, Cc, D, Hint);
			}
		}
		// 北极帽
		for (int32 K = 0; K < Lon; ++K)
		{
			const FVector P0 = B.Secs[S].Verts[RingI(Rings, K)];
			const FVector P1 = B.Secs[S].Verts[RingI(Rings, K + 1)];
			const FVector Hint = (P0 + P1) * 0.5f - C + FVector(0.0f, 0.0f, R.Z * 0.5f);
			AddTriHint(B, S, North, RingI(Rings, K), RingI(Rings, K + 1), Hint);
		}
	}

	/** 沿折线的椭圆截面圆管（平行输运标架，端点封口）：用于四肢、袖、须发、树枝、焦木。 */
	inline void AddTubeR(FBuilder& B, int32 S, const TArray<FVector>& Pts, const TArray<float>& RA, const TArray<float>& RB, int32 Sides, bool bCaps = true, float StartAng = 0.0f)
	{
		const int32 N = Pts.Num();
		if (N < 2 || RA.Num() != N || RB.Num() != N || Sides < 3) return;
		TArray<FVector> Tan;
		Tan.SetNum(N);
		for (int32 I = 0; I < N; ++I)
		{
			const FVector D = Pts[FMath::Min(I + 1, N - 1)] - Pts[FMath::Max(I - 1, 0)];
			Tan[I] = SafeNormal(D, FVector::UpVector);
		}
		const FVector Ref = FMath::Abs(Tan[0].Z) < 0.85f ? FVector::UpVector : FVector::ForwardVector;
		FVector Nrm = SafeNormal(Ref - Tan[0] * FVector::DotProduct(Ref, Tan[0]), FVector::ForwardVector);
		TArray<int32> RingIdx;
		RingIdx.Reserve(N * Sides);
		for (int32 I = 0; I < N; ++I)
		{
			if (I > 0)
			{
				Nrm = SafeNormal(Nrm - Tan[I] * FVector::DotProduct(Nrm, Tan[I]), FVector::ForwardVector);
			}
			const FVector Bin = SafeNormal(FVector::CrossProduct(Tan[I], Nrm), FVector::RightVector);
			for (int32 K = 0; K < Sides; ++K)
			{
				const float A = StartAng + 2.0f * PI * static_cast<float>(K) / static_cast<float>(Sides);
				const FVector P = Pts[I] + Nrm * (FMath::Cos(A) * RA[I]) + Bin * (FMath::Sin(A) * RB[I]);
				RingIdx.Add(B.AddVert(S, P));
			}
		}
		for (int32 I = 0; I < N - 1; ++I)
		{
			const FVector Mid = (Pts[I] + Pts[I + 1]) * 0.5f;
			const TArray<FVector>& V = B.Secs[S].Verts;
			for (int32 K = 0; K < Sides; ++K)
			{
				const int32 K1 = (K + 1) % Sides;
				const int32 A0 = RingIdx[I * Sides + K];
				const int32 A1 = RingIdx[I * Sides + K1];
				const int32 B0 = RingIdx[(I + 1) * Sides + K];
				const int32 B1 = RingIdx[(I + 1) * Sides + K1];
				const FVector H1 = (V[A0] + V[A1] + V[B0]) / 3.0f - Mid;
				const FVector H2 = (V[A1] + V[B1] + V[B0]) / 3.0f - Mid;
				AddTriHint(B, S, A0, A1, B0, H1);
				AddTriHint(B, S, A1, B1, B0, H2);
			}
		}
		if (bCaps)
		{
			const int32 C0 = B.AddVert(S, Pts[0]);
			const int32 C1 = B.AddVert(S, Pts[N - 1]);
			for (int32 K = 0; K < Sides; ++K)
			{
				const int32 K1 = (K + 1) % Sides;
				AddTriHint(B, S, C0, RingIdx[K], RingIdx[K1], -Tan[0]);
				AddTriHint(B, S, C1, RingIdx[(N - 1) * Sides + K], RingIdx[(N - 1) * Sides + K1], Tan[N - 1]);
			}
		}
	}

	inline void AddTubeLinear(FBuilder& B, int32 S, const TArray<FVector>& Pts, float R0, float R1, int32 Sides, bool bCaps = true)
	{
		const int32 N = Pts.Num();
		if (N < 2) return;
		TArray<float> RA;
		RA.SetNum(N);
		for (int32 I = 0; I < N; ++I)
		{
			RA[I] = FMath::Lerp(R0, R1, static_cast<float>(I) / static_cast<float>(N - 1));
		}
		TArray<float> RB = RA;
		AddTubeR(B, S, Pts, RA, RB, Sides, bCaps, 0.0f);
	}

	inline void AddTubeRList(FBuilder& B, int32 S, const TArray<FVector>& Pts, const TArray<float>& Radii, int32 Sides, bool bCaps = true)
	{
		if (Radii.Num() != Pts.Num()) return;
		TArray<float> RB = Radii;
		AddTubeR(B, S, Pts, Radii, RB, Sides, bCaps, 0.0f);
	}

	/** 贴身扁平带（交领、缘边、腰带、背带、披风系带）：矩形截面沿路径放样，可逐点给外法线提示。 */
	inline void AddRibbonNH(FBuilder& B, int32 S, const TArray<FVector>& Path, float HalfWidth, float HalfThick,
		const TArray<FVector>& NormalHints, bool bCaps = true)
	{
		const int32 N = Path.Num();
		if (N < 2) return;
		TArray<int32> RingIdx;
		RingIdx.Reserve(N * 4);
		for (int32 I = 0; I < N; ++I)
		{
			const FVector T = SafeNormal(Path[FMath::Min(I + 1, N - 1)] - Path[FMath::Max(I - 1, 0)], FVector::ForwardVector);
			const FVector NH = NormalHints.IsValidIndex(I) ? NormalHints[I] : FVector::UpVector;
			FVector Nv = NH - T * FVector::DotProduct(NH, T);
			if (Nv.SizeSquared() < 1e-8f)
			{
				const FVector Alt = FMath::Abs(T.Z) < 0.85f ? FVector::UpVector : FVector::ForwardVector;
				Nv = Alt - T * FVector::DotProduct(Alt, T);
			}
			Nv = SafeNormal(Nv, FVector::UpVector);
			const FVector Bv = SafeNormal(FVector::CrossProduct(T, Nv), FVector::RightVector);
			RingIdx.Add(B.AddVert(S, Path[I] - Bv * HalfWidth - Nv * HalfThick));
			RingIdx.Add(B.AddVert(S, Path[I] + Bv * HalfWidth - Nv * HalfThick));
			RingIdx.Add(B.AddVert(S, Path[I] + Bv * HalfWidth + Nv * HalfThick));
			RingIdx.Add(B.AddVert(S, Path[I] - Bv * HalfWidth + Nv * HalfThick));
		}
		for (int32 I = 0; I < N - 1; ++I)
		{
			const FVector Mid = (Path[I] + Path[I + 1]) * 0.5f;
			const TArray<FVector>& V = B.Secs[S].Verts;
			for (int32 K = 0; K < 4; ++K)
			{
				const int32 K1 = (K + 1) % 4;
				const int32 A = RingIdx[I * 4 + K];
				const int32 Bq = RingIdx[I * 4 + K1];
				const int32 C = RingIdx[(I + 1) * 4 + K];
				const int32 D = RingIdx[(I + 1) * 4 + K1];
				const FVector H1 = (V[A] + V[Bq] + V[C]) / 3.0f - Mid;
				const FVector H2 = (V[Bq] + V[D] + V[C]) / 3.0f - Mid;
				AddTriHint(B, S, A, Bq, C, H1);
				AddTriHint(B, S, Bq, D, C, H2);
			}
		}
		if (bCaps)
		{
			const FVector T0 = SafeNormal(Path[1] - Path[0], FVector::ForwardVector);
			const FVector T1 = SafeNormal(Path[N - 1] - Path[N - 2], FVector::ForwardVector);
			for (int32 End = 0; End < 2; ++End)
			{
				const int32 Base = (End == 0) ? 0 : (N - 1) * 4;
				const FVector Hint = (End == 0) ? -T0 : T1;
				AddTriHint(B, S, RingIdx[Base + 0], RingIdx[Base + 1], RingIdx[Base + 2], Hint);
				AddTriHint(B, S, RingIdx[Base + 0], RingIdx[Base + 2], RingIdx[Base + 3], Hint);
			}
		}
	}

	inline void AddRibbon(FBuilder& B, int32 S, const TArray<FVector>& Path, float HalfWidth, float HalfThick, const FVector& NormalHint, bool bCaps = true)
	{
		TArray<FVector> Hints;
		Hints.Init(NormalHint, Path.Num());
		AddRibbonNH(B, S, Path, HalfWidth, HalfThick, Hints, bCaps);
	}

	/** 不规则碎岩：低面数经纬体 + 径向抖动 + 底部削平，逐面独立顶点形成崩裂硬面。 */
	inline void AddFacetedRock(FBuilder& B, int32 S, const FVector& Center, const FVector& Radii, float YawRad, FRandomStream& Rng, int32 Rings = 3, int32 Segs = 7)
	{
		const int32 Rows = Rings + 1;
		TArray<FVector> Local;
		Local.Reserve(Rows * Segs);
		for (int32 R = 0; R < Rows; ++R)
		{
			const float Lat = -PI * 0.5f + PI * static_cast<float>(R) / static_cast<float>(Rings);
			const float Cl = FMath::Cos(Lat), Sl = FMath::Sin(Lat);
			for (int32 K = 0; K < Segs; ++K)
			{
				const float Lon = 2.0f * PI * static_cast<float>(K + ((R & 1) ? 0.5f : 0.0f)) / static_cast<float>(Segs);
				const float Jit = Rng.FRandRange(0.80f, 1.16f);
				FVector V(Cl * FMath::Cos(Lon) * Radii.X * Jit, Cl * FMath::Sin(Lon) * Radii.Y * Jit, Sl * Radii.Z * (0.72f + 0.34f * Jit));
				if (Sl < -0.35f) V.Z = FMath::Max(V.Z, -Radii.Z * 0.58f);
				Local.Add(V);
			}
		}
		const FRotator YawRot(0.0f, FMath::RadiansToDegrees(YawRad), 0.0f);
		auto WP = [&](int32 R, int32 K) -> FVector
		{
			return Center + YawRot.RotateVector(Local[R * Segs + (K % Segs)]);
		};
		for (int32 R = 0; R < Rows - 1; ++R)
		{
			for (int32 K = 0; K < Segs; ++K)
			{
				const FVector P00 = WP(R, K), P01 = WP(R, K + 1), P10 = WP(R + 1, K), P11 = WP(R + 1, K + 1);
				const FVector H1 = (P00 + P01 + P10) / 3.0f - Center;
				const FVector H2 = (P01 + P11 + P10) / 3.0f - Center;
				AddFlatTri(B, S, P00, P01, P10, H1);
				AddFlatTri(B, S, P01, P11, P10, H2);
			}
		}
	}

	/** 风化棱面岩：经纬体径向/竖向抖动 + 扭转剪切 + 平切底部，逐面独立顶点形成硬朗风蚀棱面。 */
	inline void AddWeatheredRock(FBuilder& B, int32 S, const FVector& Center, const FVector& Radii, float YawRad,
		float ShearX, float ShearY, FRandomStream& Rng, int32 Rings = 3, int32 Segs = 7, float Jitter = 0.20f, float BaseCut = 0.55f)
	{
		const int32 Rows = Rings + 1;
		TArray<FVector> Local;
		Local.Reserve(Rows * Segs);
		for (int32 R = 0; R < Rows; ++R)
		{
			const float Lat = -PI * 0.5f + PI * static_cast<float>(R) / static_cast<float>(Rings);
			const float Cl = FMath::Cos(Lat), Sl = FMath::Sin(Lat);
			for (int32 K = 0; K < Segs; ++K)
			{
				const float Lon = 2.0f * PI * static_cast<float>(K + ((R & 1) ? 0.5f : 0.0f)) / static_cast<float>(Segs);
				const float Jit = 1.0f + Rng.FRandRange(-Jitter, Jitter);
				const float ZScale = 1.0f + Rng.FRandRange(-Jitter * 0.55f, Jitter * 0.50f);
				FVector V(Cl * FMath::Cos(Lon) * Radii.X * Jit, Cl * FMath::Sin(Lon) * Radii.Y * Jit, Sl * Radii.Z * ZScale);
				if (Sl < -0.20f) V.Z = FMath::Max(V.Z, -Radii.Z * BaseCut);
				if (Sl > 0.55f) V.Z += Radii.Z * 0.09f * FMath::Sin(Lon * 2.0f + YawRad * 3.0f + static_cast<float>(K));
				const float Nz = FMath::Clamp((V.Z + Radii.Z * BaseCut) / FMath::Max(0.001f, Radii.Z * 2.0f), 0.0f, 1.0f);
				V.X += ShearX * Radii.Z * Nz;
				V.Y += ShearY * Radii.Z * Nz;
				Local.Add(V);
			}
		}
		const FRotator YawRot(0.0f, FMath::RadiansToDegrees(YawRad), 0.0f);
		auto WP = [&](int32 R, int32 K) -> FVector
		{
			return Center + YawRot.RotateVector(Local[R * Segs + (K % Segs)]);
		};
		for (int32 R = 0; R < Rows - 1; ++R)
		{
			for (int32 K = 0; K < Segs; ++K)
			{
				const FVector P00 = WP(R, K), P01 = WP(R, K + 1), P10 = WP(R + 1, K), P11 = WP(R + 1, K + 1);
				const FVector H1 = (P00 + P01 + P10) / 3.0f - Center;
				const FVector H2 = (P01 + P11 + P10) / 3.0f - Center;
				AddFlatTri(B, S, P00, P01, P10, H1);
				AddFlatTri(B, S, P01, P11, P10, H2);
			}
		}
	}

	/** B 火场枯枝堆：弯曲渐细主干 + 分叉断枝 + 半埋落枝，沿地表起伏贴地，不使用直圆柱。 */
	inline void BuildDryBranchCluster(FBuilder& B, float CenterXm, float CenterZm, float SpreadM, float ScaleM, int32 Seed)
	{
		const uint32 Barks[4] = { 0x4A3324, 0x5E4430, 0x735844, 0x36251B };
		const int32 Secs[4] = { B.Section(Barks[0]), B.Section(Barks[1]), B.Section(Barks[2]), B.Section(Barks[3]) };
		FRandomStream Rng(Seed);
		auto EmitBranch = [&](int32 Sec, const TArray<FVector2D>& XY, const TArray<float>& Lift, float R0, float R1, int32 Sides)
		{
			const int32 N = XY.Num();
			if (N < 2) return;
			TArray<FVector> Pts;
			TArray<float> RA, RB;
			Pts.SetNum(N); RA.SetNum(N); RB.SetNum(N);
			for (int32 I = 0; I < N; ++I)
			{
				const float T = static_cast<float>(I) / static_cast<float>(N - 1);
				const float Px = static_cast<float>(XY[I].X), Pz = static_cast<float>(XY[I].Y);
				const float Gy = ThreeBody::TerrainHeightM(Px, Pz);
				Pts[I] = FVector(Px, Pz, Gy + Lift[I]);
				const float Taper = FMath::Lerp(R0, R1, FMath::Pow(T, 0.80f));
				const float Bark = 1.0f + 0.11f * FMath::Sin(T * 11.0f + Seed * 0.1f + I * 1.3f);
				const float Knot = 1.0f + 0.14f * FMath::Exp(-FMath::Square((T - 0.42f) * 8.0f));
				RA[I] = FMath::Max(0.006f, Taper * Bark * Knot);
				RB[I] = FMath::Max(0.005f, Taper * (0.86f + 0.12f * FMath::Sin(T * 7.0f + Seed * 0.3f)));
			}
			AddTubeR(B, Sec, Pts, RA, RB, Sides, true, Rng.FRandRange(0.0f, 2.0f * PI));
		};
		const int32 NumMain = 5;
		for (int32 I = 0; I < NumMain; ++I)
		{
			const float Ang = I * (2.0f * PI / NumMain) + Rng.FRandRange(-0.45f, 0.45f) + 0.35f;
			const float DirX = FMath::Cos(Ang), DirY = FMath::Sin(Ang);
			const float StartR = Rng.FRandRange(0.28f, 0.95f) * SpreadM;
			const FVector2D Start(CenterXm + DirX * StartR, CenterZm + DirY * StartR);
			const float Len = (I == 0) ? (Rng.FRandRange(1.95f, 2.45f) * ScaleM) : (Rng.FRandRange(1.30f, 2.15f) * ScaleM);
			const float Bend = Rng.FRandRange(-0.34f, 0.34f);
			const float BaseR = (I == 0) ? (0.102f * ScaleM) : (Rng.FRandRange(0.060f, 0.090f) * ScaleM);
			const int32 Sec = (I % 3 == 0) ? Secs[3] : Secs[I % 2];
			const float LiftAmt = Rng.FRandRange(0.030f, 0.085f);
			TArray<FVector2D> XY;
			TArray<float> Lift;
			const int32 N = 6;
			for (int32 J = 0; J < N; ++J)
			{
				const float T = static_cast<float>(J) / static_cast<float>(N - 1);
				const float Side = Bend * FMath::Sin(T * PI) * Len * 0.35f + 0.10f * Len * T * T * FMath::Sin(Ang * 2.7f + I);
				const float Wobble = 0.12f * FMath::Sin(T * 4.0f + I);
				const FVector2D P(Start.X + DirX * Len * T - DirY * (Side + Wobble),
					Start.Y + DirY * Len * T + DirX * (Side + Wobble));
				const float RLocal = FMath::Lerp(BaseR, BaseR * 0.28f, FMath::Pow(T, 0.8f));
				const float Arch = LiftAmt * (0.40f + 0.95f * FMath::Sin(T * PI) + 0.20f * FMath::Sin(T * 7.0f + I));
				XY.Add(P);
				Lift.Add(RLocal * 0.68f + Arch);
			}
			EmitBranch(Sec, XY, Lift, BaseR, BaseR * 0.24f, 6);
			// 两处自然分叉断枝（一高一低，不平行）
			for (int32 Fk = 0; Fk < 2; ++Fk)
			{
				const float T0 = Rng.FRandRange(0.30f, 0.68f);
				const int32 J0 = FMath::Clamp(FMath::FloorToInt(T0 * (N - 1)), 1, N - 2);
				const FVector2D FStart = XY[J0];
				const float FAng = Ang + (Fk == 0 ? 1.0f : -1.0f) * Rng.FRandRange(0.42f, 0.82f) + Rng.FRandRange(-0.2f, 0.2f);
				const float FLen = Len * Rng.FRandRange(0.26f, 0.46f);
				const float FBaseR = BaseR * Rng.FRandRange(0.42f, 0.55f);
				TArray<FVector2D> FXY;
				TArray<float> FLift;
				for (int32 J = 0; J < 4; ++J)
				{
					const float T = static_cast<float>(J) / 3.0f;
					const float FCurve = 0.12f * FLen * FMath::Sin(T * 2.4f + Fk);
					const FVector2D P(FStart.X + (FMath::Cos(FAng) * T - FMath::Sin(FAng) * 0.28f * T * T) * FLen - FMath::Sin(FAng) * FCurve,
						FStart.Y + (FMath::Sin(FAng) * T + FMath::Cos(FAng) * 0.28f * T * T) * FLen + FMath::Cos(FAng) * FCurve);
					FXY.Add(P);
					FLift.Add(FBaseR * 0.64f + 0.03f + 0.13f * T + 0.03f * FMath::Sin(T * 5.0f + J0));
				}
				EmitBranch((Fk == 0) ? Secs[2] : Secs[1], FXY, FLift, FBaseR, 0.010f, 5);
			}
		}
		// 四段贴地短枯枝（半埋，不悬浮）
		for (int32 K = 0; K < 4; ++K)
		{
			const float Ang = Rng.FRandRange(0.0f, 2.0f * PI);
			const float R = Rng.FRandRange(0.55f, 1.15f) * SpreadM * 0.65f;
			const float Len = Rng.FRandRange(0.32f, 0.62f) * ScaleM;
			const FVector2D S(CenterXm + FMath::Cos(Ang) * R, CenterZm + FMath::Sin(Ang) * R + 0.25f * SpreadM);
			const float A2 = Ang + Rng.FRandRange(1.1f, 1.9f);
			TArray<FVector2D> XY;
			TArray<float> Lift;
			for (int32 J = 0; J < 3; ++J)
			{
				const float T = static_cast<float>(J) / 2.0f;
				const float Curve = 0.10f * Len * FMath::Sin(T * PI + K);
				XY.Add(FVector2D(S.X + FMath::Cos(A2) * Len * T - FMath::Sin(A2) * Curve, S.Y + FMath::Sin(A2) * Len * T + FMath::Cos(A2) * Curve));
				Lift.Add(0.012f + 0.016f * T + 0.010f * FMath::Sin(T * 4.0f + K));
			}
			EmitBranch((K & 1) ? Secs[2] : Secs[1], XY, Lift, Rng.FRandRange(0.022f, 0.032f) * ScaleM, 0.009f, 5);
		}
	}

	/** 双层曲面壳（披风 / 兜帽）：外表面 + 内衬 + 四周包边，避免从正面看穿。 */
	struct FGridShell
	{
		TArray<TArray<FVector>> Outer;
		TArray<TArray<FVector>> Inner;
		TArray<FVector> RowCenters;
	};

	inline void AddShellFromGrid(FBuilder& B, int32 SecOut, int32 SecIn, int32 SecRim, const FGridShell& Shell)
	{
		const int32 Rows = Shell.Outer.Num();
		if (Rows < 2 || Shell.Inner.Num() != Rows) return;
		const int32 Cols = Shell.Outer[0].Num();
		if (Cols < 2) return;
		FVector Center = FVector::ZeroVector;
		int32 Count = 0;
		for (int32 R = 0; R < Rows; ++R)
		{
			if (Shell.Outer[R].Num() != Cols || Shell.Inner[R].Num() != Cols) return;
			for (int32 C = 0; C < Cols; ++C)
			{
				Center += Shell.Outer[R][C];
				++Count;
			}
		}
		if (Count > 0) Center /= static_cast<float>(Count);
		TArray<int32> OIdx, IIdx;
		OIdx.SetNum(Rows * Cols);
		IIdx.SetNum(Rows * Cols);
		for (int32 R = 0; R < Rows; ++R)
		{
			for (int32 C = 0; C < Cols; ++C)
			{
				OIdx[R * Cols + C] = B.AddVert(SecOut, Shell.Outer[R][C]);
				IIdx[R * Cols + C] = B.AddVert(SecIn, Shell.Inner[R][C]);
			}
		}
		for (int32 R = 0; R < Rows - 1; ++R)
		{
			const FVector C0 = Shell.RowCenters.IsValidIndex(R) ? Shell.RowCenters[R] : Center;
			const FVector C1 = Shell.RowCenters.IsValidIndex(R + 1) ? Shell.RowCenters[R + 1] : Center;
			const FVector RowMid = (C0 + C1) * 0.5f;
			for (int32 C = 0; C < Cols - 1; ++C)
			{
				const int32 A = R * Cols + C, Bq = R * Cols + C + 1, Cc = (R + 1) * Cols + C, D = (R + 1) * Cols + C + 1;
				const FVector GOut = (Shell.Outer[R][C] + Shell.Outer[R][C + 1] + Shell.Outer[R + 1][C] + Shell.Outer[R + 1][C + 1]) * 0.25f;
				const FVector HOut = GOut - RowMid;
				AddTriHint(B, SecOut, OIdx[A], OIdx[Bq], OIdx[Cc], HOut);
				AddTriHint(B, SecOut, OIdx[Bq], OIdx[D], OIdx[Cc], HOut);
				const FVector GIn = (Shell.Inner[R][C] + Shell.Inner[R][C + 1] + Shell.Inner[R + 1][C] + Shell.Inner[R + 1][C + 1]) * 0.25f;
				const FVector HIn = RowMid - GIn;
				AddTriHint(B, SecIn, IIdx[A], IIdx[Bq], IIdx[Cc], HIn);
				AddTriHint(B, SecIn, IIdx[Bq], IIdx[D], IIdx[Cc], HIn);
			}
		}
		auto RimQuad = [&](const FVector& O0, const FVector& O1, const FVector& I0, const FVector& I1)
		{
			const FVector G = (O0 + O1 + I0 + I1) * 0.25f;
			const FVector H = G - Center;
			AddFlatTri(B, SecRim, O0, O1, I1, H);
			AddFlatTri(B, SecRim, O0, I1, I0, H);
		};
		for (int32 C = 0; C < Cols - 1; ++C)
		{
			RimQuad(Shell.Outer[0][C], Shell.Outer[0][C + 1], Shell.Inner[0][C], Shell.Inner[0][C + 1]);
			RimQuad(Shell.Outer[Rows - 1][C], Shell.Outer[Rows - 1][C + 1], Shell.Inner[Rows - 1][C], Shell.Inner[Rows - 1][C + 1]);
		}
		for (int32 R = 0; R < Rows - 1; ++R)
		{
			RimQuad(Shell.Outer[R][0], Shell.Outer[R + 1][0], Shell.Inner[R][0], Shell.Inner[R + 1][0]);
			RimQuad(Shell.Outer[R][Cols - 1], Shell.Outer[R + 1][Cols - 1], Shell.Inner[R][Cols - 1], Shell.Inner[R + 1][Cols - 1]);
		}
	}

	/** 将分层构建结果提交为一个多 Section 的 ProceduralMesh（不创建碰撞、不投影遮挡）。 */
	template <typename TGetMat, typename TRegister>
	UProceduralMeshComponent* CommitBuilder(UObject* Outer, USceneComponent* Parent, const FBuilder& B, const FVector& OriginM,
		const FVector& RelativeLocCm, const FRotator& RelRot, bool bCastShadow, TGetMat&& GetMat, TRegister&& Register)
	{
		if (!Outer || !Parent || B.Secs.Num() == 0) return nullptr;
		UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(Outer);
		if (!PMC) return nullptr;
		PMC->SetMobility(EComponentMobility::Movable);
		PMC->SetupAttachment(Parent);
		PMC->RegisterComponent();
		PMC->bUseAsyncCooking = false;
		PMC->bUseComplexAsSimpleCollision = false;
		PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PMC->SetGenerateOverlapEvents(false);
		PMC->SetCastShadow(bCastShadow);
		PMC->SetReceivesDecals(false);
		PMC->SetRelativeLocation(RelativeLocCm);
		PMC->SetRelativeRotation(RelRot);

		int32 SectionIndex = 0;
		for (const FSection& Sec : B.Secs)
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
				const FVector LocalM = Sec.Verts[I] - OriginM;
				Verts[I] = LocalM * ThreeBody::M2U;
				FVector N = Sec.Normals[I].GetSafeNormal();
				if (N.IsNearlyZero()) N = FVector::UpVector;
				Normals[I] = N;
				UVs[I] = FVector2D(Sec.Verts[I].X * 0.01f, Sec.Verts[I].Y * 0.01f);
			}
			PMC->CreateMeshSection_LinearColor(SectionIndex, Verts, Sec.Tris, Normals, UVs, Colors, Tangents, false, false);
			if (UMaterialInstanceDynamic* Mat = GetMat(Sec.Hex))
			{
				PMC->SetMaterial(SectionIndex, Mat);
			}
			++SectionIndex;
		}
		if (SectionIndex == 0)
		{
			PMC->DestroyComponent();
			return nullptr;
		}
		Register(PMC);
		return PMC;
	}

	// ========================================================================
	// A / B 同伴分层几何：周文王（Style 1）与追随者（Style 3）
	// ========================================================================

	struct FCompanionBuild
	{
		FBuilder Lower;
		FBuilder Chest;
		FBuilder Head;
		FBuilder Cloak;
		FBuilder Box;
		FBuilder ShieldArm;
		FVector LowerOriginM = FVector::ZeroVector;
		FVector ChestPivotM = FVector(0.0f, 0.0f, 0.98f);
		FRotator ChestBaseRot = FRotator::ZeroRotator;
		FVector HeadPivotM = FVector(0.0f, 0.0f, 1.48f);
		FRotator HeadBaseRot = FRotator::ZeroRotator;
		FVector CloakPivotM = FVector::ZeroVector;
		FRotator CloakBaseRot = FRotator::ZeroRotator;
		FVector BoxPivotM = FVector::ZeroVector;
		FRotator BoxBaseRot = FRotator::ZeroRotator;
		FVector ShieldArmPivotM = FVector::ZeroVector;
		FRotator ShieldArmBaseRot = FRotator::ZeroRotator;
		float Phase = 0.4f;
		float BreathRate = 1.25f;
		float BreathAmp = 1.0f;
		float CloakWindAmp = 0.0f;
		float ArmWindAmp = 0.0f;
		float HeadScanAmp = 1.0f;
	};

	/** 周文王：旧麻深衣（交领右衽、宽袖、腰带垂绦）、肩背兽皮、灰白长须、铜发冠与五层方格背箱。 */
	inline void BuildWenwang(FCompanionBuild& Out)
	{
		const uint32 WRobe = 0x9A8465;
		const uint32 WRobeDk = 0x6B5741;
		const uint32 WInner = 0xD2C6AE;
		const uint32 WSash = 0x594434;
		const uint32 WLeather = 0x38291F;
		const uint32 WSkin = 0xB88C69;
		const uint32 WHair = 0x2A2522;
		const uint32 WBeard = 0x918B83;
		const uint32 WBeard2 = 0x6F6A64;
		const uint32 WBrass = 0x9F7C3F;
		const uint32 WHide = 0x79614A;
		const uint32 WHideDk = 0x5C4937;
		const uint32 WBoxWood = 0x6E4E31;
		const uint32 WBoxDark = 0x45301E;
		const uint32 WBoxBrass = 0xA57F46;
		const uint32 WBoxSand = 0xCAB58C;

		Out.ChestPivotM = FVector(0.0f, 0.0f, 0.99f);
		Out.ChestBaseRot = FRotator(-1.5f, 0.0f, 0.0f);
		Out.HeadPivotM = FVector(0.050f, 0.0f, 1.500f);
		Out.HeadBaseRot = FRotator(-4.0f, -3.0f, 0.0f);
		Out.BoxPivotM = FVector(-0.200f, 0.0f, 1.440f);
		Out.BoxBaseRot = FRotator(3.5f, 0.0f, -2.0f);
		Out.Phase = 0.40f;
		Out.BreathRate = 1.25f;
		Out.BreathAmp = 1.0f;
		Out.HeadScanAmp = 1.0f;

		// ---------------- 下身：深衣下裳、腰带、蔽膝垂绦、履 ----------------
		{
			FBuilder& Lo = Out.Lower;
			const int32 LoRobe = Lo.Section(WRobe);
			const int32 LoRobeDk = Lo.Section(WRobeDk);
			const int32 LoSash = Lo.Section(WSash);
			const int32 LoLeather = Lo.Section(WLeather);
			const int32 LoBrass = Lo.Section(WBrass);

			TArray<FLoftRing> Rings = {
				{ 0.035f, -0.020f, 0.0f, 0.292f, 0.342f, 0.052f, 6.0f, 0.7f },
				{ 0.200f, -0.015f, 0.0f, 0.260f, 0.310f, 0.036f, 6.0f, 0.7f },
				{ 0.470f, -0.006f, 0.0f, 0.216f, 0.256f, 0.028f, 5.0f, 0.3f },
				{ 0.780f,  0.000f, 0.0f, 0.186f, 0.216f, 0.018f, 4.0f, 0.2f },
				{ 0.970f,  0.000f, 0.0f, 0.168f, 0.195f, 0.008f, 3.0f, 0.0f }
			};
			AddLoftZ(Lo, LoRobe, Rings, 16, false, true);
			TArray<FLoftRing> Hem = {
				{ 0.028f, -0.020f, 0.0f, 0.298f, 0.348f, 0.052f, 6.0f, 0.7f },
				{ 0.108f, -0.018f, 0.0f, 0.291f, 0.341f, 0.050f, 6.0f, 0.7f }
			};
			AddLoftZ(Lo, LoRobeDk, Hem, 16, false, false);
			// 深衣前襟叠压边
			TArray<FVector> Flap = { FVector(0.160f, -0.060f, 0.955f), FVector(0.200f, -0.070f, 0.640f), FVector(0.243f, -0.076f, 0.330f), FVector(0.280f, -0.082f, 0.085f) };
			AddRibbon(Lo, LoRobeDk, Flap, 0.017f, 0.007f, FVector(1.0f, 0.0f, 0.12f));

			// 腰带、革带与铜扣
			TArray<FLoftRing> Sash = {
				{ 0.925f, 0.0f, 0.0f, 0.180f, 0.208f },
				{ 0.968f, 0.0f, 0.0f, 0.185f, 0.214f },
				{ 1.022f, 0.0f, 0.0f, 0.178f, 0.205f }
			};
			AddLoftZ(Lo, LoSash, Sash, 16, false, false);
			TArray<FLoftRing> Belt = {
				{ 0.972f, 0.0f, 0.0f, 0.190f, 0.220f },
				{ 0.998f, 0.0f, 0.0f, 0.189f, 0.219f }
			};
			AddLoftZ(Lo, LoLeather, Belt, 16, false, false);
			AddBox(Lo, LoBrass, FVector(0.193f, 0.0f, 0.986f), FVector(0.012f, 0.042f, 0.032f));
			AddBox(Lo, LoLeather, FVector(0.199f, 0.0f, 0.986f), FVector(0.006f, 0.022f, 0.016f));
			// 腰带结与垂绦
			AddEllipsoid(Lo, LoSash, FVector(0.186f, 0.062f, 0.952f), FVector(0.034f, 0.044f, 0.038f), FRotator::ZeroRotator, 4, 8);
			TArray<FVector> Tail1 = { FVector(0.190f, 0.068f, 0.945f), FVector(0.212f, 0.086f, 0.790f), FVector(0.225f, 0.078f, 0.610f), FVector(0.220f, 0.088f, 0.520f) };
			AddRibbon(Lo, LoSash, Tail1, 0.026f, 0.006f, FVector(1.0f, 0.1f, 0.25f));
			TArray<FVector> Tail2 = { FVector(0.186f, 0.082f, 0.940f), FVector(0.202f, 0.104f, 0.800f), FVector(0.208f, 0.100f, 0.670f) };
			AddRibbon(Lo, LoRobeDk, Tail2, 0.022f, 0.006f, FVector(1.0f, 0.15f, 0.2f));

			// 履与绑腿
			for (int32 S = -1; S <= 1; S += 2)
			{
				const float Sy = S * 0.098f;
				AddEllipsoid(Lo, LoLeather, FVector(0.048f, Sy, 0.052f), FVector(0.132f, 0.055f, 0.052f), FRotator(0.0f, S * 4.0f, 0.0f), 4, 10);
				AddEllipsoid(Lo, LoLeather, FVector(0.145f, Sy, 0.060f), FVector(0.052f, 0.046f, 0.040f), FRotator(0.0f, S * 6.0f, 8.0f), 3, 8);
				TArray<FVector> Ankle = { FVector(0.012f, Sy, 0.045f), FVector(0.010f, Sy, 0.150f), FVector(0.006f, Sy, 0.250f) };
				AddTubeLinear(Lo, LoLeather, Ankle, 0.056f, 0.062f, 8, true);
				AddBox(Lo, LoLeather, FVector(0.055f, Sy, 0.014f), FVector(0.125f, 0.052f, 0.013f), FRotator(0.0f, S * 4.0f, 0.0f));
			}
		}

		// ---------------- 上身：胸背、交领、宽袖手臂、兽皮披肩、背箱带 ----------------
		{
			FBuilder& Ch = Out.Chest;
			const int32 ChRobe = Ch.Section(WRobe);
			const int32 ChRobeDk = Ch.Section(WRobeDk);
			const int32 ChInner = Ch.Section(WInner);
			const int32 ChSkin = Ch.Section(WSkin);
			const int32 ChLeather = Ch.Section(WLeather);
			const int32 ChHide = Ch.Section(WHide);
			const int32 ChHideDk = Ch.Section(WHideDk);

			// 上躯干（肩宽胸厚，略前倾以平衡背箱）
			TArray<FLoftRing> Torso = {
				{ 0.930f, 0.000f, 0.0f, 0.125f, 0.175f },
				{ 1.020f, 0.004f, 0.0f, 0.128f, 0.180f },
				{ 1.140f, 0.010f, 0.0f, 0.134f, 0.196f },
				{ 1.270f, 0.016f, 0.0f, 0.138f, 0.218f },
				{ 1.380f, 0.022f, 0.0f, 0.124f, 0.232f },
				{ 1.445f, 0.028f, 0.0f, 0.096f, 0.200f },
				{ 1.490f, 0.036f, 0.0f, 0.076f, 0.108f }
			};
			AddLoftZ(Ch, ChRobe, Torso, 16, true, true);

			// 中衣立领与交领右衽缘边
			TArray<FLoftRing> Collar = {
				{ 1.455f, 0.038f, 0.0f, 0.090f, 0.120f },
				{ 1.500f, 0.043f, 0.0f, 0.076f, 0.100f },
				{ 1.525f, 0.046f, 0.0f, 0.070f, 0.092f }
			};
			AddLoftZ(Ch, ChInner, Collar, 14, false, false);
			TArray<FVector> Under = { FVector(0.060f, -0.076f, 1.472f), FVector(0.132f, -0.066f, 1.425f), FVector(0.158f, -0.030f, 1.350f), FVector(0.166f, 0.010f, 1.285f) };
			AddRibbon(Ch, ChInner, Under, 0.021f, 0.008f, FVector(1.0f, 0.0f, 0.12f));
			TArray<FVector> Over = { FVector(0.108f, 0.060f, 1.480f), FVector(0.138f, 0.070f, 1.430f), FVector(0.166f, 0.028f, 1.345f), FVector(0.165f, -0.032f, 1.245f), FVector(0.152f, -0.086f, 1.135f), FVector(0.130f, -0.108f, 1.030f) };
			AddRibbon(Ch, ChRobeDk, Over, 0.025f, 0.010f, FVector(1.0f, 0.0f, 0.12f));

			// 颈
			TArray<FVector> Neck = { FVector(0.040f, 0.0f, 1.465f), FVector(0.048f, 0.0f, 1.545f), FVector(0.054f, 0.0f, 1.600f) };
			AddTubeLinear(Ch, ChSkin, Neck, 0.062f, 0.056f, 10, true);

			// 左臂（+Y）自然下垂，宽袖垂手
			{
				TArray<FVector> Path = { FVector(0.020f, 0.190f, 1.408f), FVector(0.038f, 0.262f, 1.300f), FVector(0.045f, 0.292f, 1.140f), FVector(0.064f, 0.290f, 0.990f), FVector(0.082f, 0.278f, 0.858f) };
				TArray<float> Rad = { 0.086f, 0.088f, 0.084f, 0.086f, 0.100f };
				AddTubeRList(Ch, ChRobe, Path, Rad, 10, true);
				const FVector Dir = SafeNormal(Path[4] - Path[3], FVector::DownVector);
				TArray<FVector> Cuff = { Path[4] - Dir * 0.016f, Path[4] + Dir * 0.040f };
				AddTubeLinear(Ch, ChRobeDk, Cuff, 0.103f, 0.103f, 10, true);
				AddEllipsoid(Ch, ChSkin, FVector(0.090f, 0.276f, 0.800f), FVector(0.036f, 0.028f, 0.056f), FRotator(-8.0f, 0.0f, 0.0f), 4, 8);
				for (int32 K = 0; K < 4; ++K)
				{
					const float Yo = (static_cast<float>(K) - 1.5f) * 0.012f;
					TArray<FVector> Fg = { FVector(0.094f, 0.276f + Yo, 0.760f), FVector(0.100f, 0.276f + Yo * 1.1f, 0.718f), FVector(0.094f, 0.276f + Yo * 0.9f, 0.690f) };
					AddTubeLinear(Ch, ChSkin, Fg, 0.010f, 0.005f, 5, true);
				}
				TArray<FVector> Thumb = { FVector(0.070f, 0.252f, 0.802f), FVector(0.076f, 0.238f, 0.772f), FVector(0.085f, 0.242f, 0.752f) };
				AddTubeLinear(Ch, ChSkin, Thumb, 0.012f, 0.006f, 5, true);
			}

			// 右臂（-Y）屈肘扣住胸前背带
			{
				TArray<FVector> Path = { FVector(0.020f, -0.190f, 1.405f), FVector(0.070f, -0.252f, 1.325f), FVector(0.132f, -0.285f, 1.185f), FVector(0.174f, -0.218f, 1.238f), FVector(0.198f, -0.126f, 1.306f) };
				TArray<float> Rad = { 0.086f, 0.088f, 0.082f, 0.084f, 0.096f };
				AddTubeRList(Ch, ChRobe, Path, Rad, 10, true);
				const FVector Dir = SafeNormal(Path[4] - Path[3], FVector::ForwardVector);
				TArray<FVector> Cuff = { Path[4] - Dir * 0.016f, Path[4] + Dir * 0.038f };
				AddTubeLinear(Ch, ChRobeDk, Cuff, 0.099f, 0.099f, 10, true);
				AddEllipsoid(Ch, ChSkin, FVector(0.198f, -0.078f, 1.336f), FVector(0.036f, 0.042f, 0.050f), FRotator(0.0f, 0.0f, 18.0f), 4, 8);
				for (int32 K = 0; K < 3; ++K)
				{
					const float Zo = (static_cast<float>(K) - 1.0f) * 0.020f;
					TArray<FVector> Fg = { FVector(0.214f, -0.074f, 1.340f + Zo), FVector(0.194f, -0.112f, 1.336f + Zo), FVector(0.168f, -0.118f, 1.330f + Zo) };
					AddTubeLinear(Ch, ChSkin, Fg, 0.010f, 0.006f, 5, true);
				}
				TArray<FVector> Thumb = { FVector(0.196f, -0.052f, 1.360f), FVector(0.186f, -0.064f, 1.378f), FVector(0.174f, -0.082f, 1.380f) };
				AddTubeLinear(Ch, ChSkin, Thumb, 0.011f, 0.006f, 5, true);
			}

			// 左肩与后背兽皮披肩（不规则垂片）
			AddEllipsoid(Ch, ChHide, FVector(0.010f, 0.170f, 1.452f), FVector(0.160f, 0.112f, 0.060f), FRotator(4.0f, 8.0f, -12.0f), 4, 10);
			AddEllipsoid(Ch, ChHideDk, FVector(0.002f, 0.205f, 1.392f), FVector(0.132f, 0.086f, 0.100f), FRotator(0.0f, 12.0f, -14.0f), 4, 10);
			{
				TArray<FVector> Flap = { FVector(0.005f, 0.105f, 1.470f), FVector(-0.105f, 0.125f, 1.445f), FVector(-0.165f, 0.155f, 1.310f), FVector(-0.176f, 0.166f, 1.130f) };
				TArray<FVector> Hints = { FVector(-0.3f, 0.0f, 1.0f), FVector(-1.0f, 0.2f, 0.5f), FVector(-1.0f, 0.2f, 0.0f), FVector(-1.0f, 0.15f, -0.1f) };
				AddRibbonNH(Ch, ChHide, Flap, 0.082f, 0.016f, Hints, true);
				TArray<FVector> Flap2 = { FVector(-0.020f, 0.185f, 1.430f), FVector(-0.130f, 0.202f, 1.360f), FVector(-0.168f, 0.212f, 1.215f), FVector(-0.156f, 0.204f, 1.070f) };
				TArray<FVector> Hints2 = { FVector(-0.2f, 0.5f, 0.9f), FVector(-0.8f, 0.5f, 0.2f), FVector(-0.9f, 0.35f, 0.0f), FVector(-0.9f, 0.3f, -0.1f) };
				AddRibbonNH(Ch, ChHideDk, Flap2, 0.052f, 0.012f, Hints2, true);
			}

			// 背箱双肩皮带
			for (int32 Side = -1; Side <= 1; Side += 2)
			{
				const float Sy = static_cast<float>(Side);
				TArray<FVector> Strap = {
					FVector(-0.205f, Sy * 0.135f, 1.500f),
					FVector(-0.135f, Sy * 0.140f, 1.495f),
					FVector(0.005f, Sy * 0.142f, 1.490f),
					FVector(0.090f, Sy * 0.132f, 1.415f),
					FVector(0.146f, Sy * 0.112f, 1.265f),
					FVector(0.127f, Sy * 0.118f, 1.120f),
					FVector(0.106f, Sy * 0.128f, 1.020f)
				};
				TArray<FVector> Hints = {
					FVector(-0.6f, 0.0f, 1.0f), FVector(-0.2f, 0.0f, 1.0f), FVector(0.0f, 0.0f, 1.0f), FVector(0.7f, Sy * 0.10f, 0.6f),
					FVector(1.0f, Sy * 0.10f, 0.15f), FVector(1.0f, 0.0f, 0.0f), FVector(1.0f, 0.0f, 0.0f)
				};
				AddRibbonNH(Ch, ChLeather, Strap, 0.022f, 0.009f, Hints, true);
				// 肩头铜环
				AddEllipsoid(Ch, ChLeather, FVector(0.098f, Sy * 0.131f, 1.408f), FVector(0.018f, 0.028f, 0.026f), FRotator::ZeroRotator, 3, 7);
			}
		}

		// ---------------- 头部：风霜面容、灰白长须、发髻与铜发冠 ----------------
		{
			FBuilder& Hd = Out.Head;
			const int32 HdSkin = Hd.Section(WSkin);
			const int32 HdHair = Hd.Section(WHair);
			const int32 HdBeard = Hd.Section(WBeard);
			const int32 HdBeard2 = Hd.Section(WBeard2);
			const int32 HdBrass = Hd.Section(WBrass);

			TArray<FLoftRing> Skull = {
				{ 1.535f, 0.086f, 0.0f, 0.052f, 0.052f },
				{ 1.575f, 0.072f, 0.0f, 0.086f, 0.079f },
				{ 1.615f, 0.060f, 0.0f, 0.106f, 0.093f },
				{ 1.655f, 0.050f, 0.0f, 0.116f, 0.099f },
				{ 1.695f, 0.045f, 0.0f, 0.114f, 0.100f },
				{ 1.735f, 0.040f, 0.0f, 0.106f, 0.094f },
				{ 1.775f, 0.033f, 0.0f, 0.084f, 0.076f },
				{ 1.800f, 0.028f, 0.0f, 0.046f, 0.043f }
			};
			AddLoftZ(Hd, HdSkin, Skull, 16, true, true);

			// 鼻梁、鼻翼
			TArray<FVector> NP = { FVector(0.156f, 0.0f, 1.694f), FVector(0.175f, 0.0f, 1.667f), FVector(0.192f, 0.0f, 1.638f), FVector(0.188f, 0.0f, 1.620f) };
			TArray<float> NR = { 0.010f, 0.015f, 0.021f, 0.019f };
			AddTubeRList(Hd, HdSkin, NP, NR, 6, true);
			for (int32 S = -1; S <= 1; S += 2)
			{
				AddEllipsoid(Hd, HdSkin, FVector(0.178f, S * 0.020f, 1.622f), FVector(0.014f, 0.012f, 0.010f), FRotator::ZeroRotator, 3, 6);
				// 眉弓与浓眉
				TArray<FVector> Brow = { FVector(0.156f, S * 0.012f, 1.692f), FVector(0.152f, S * 0.040f, 1.690f), FVector(0.140f, S * 0.072f, 1.682f) };
				AddTubeLinear(Hd, HdSkin, Brow, 0.014f, 0.010f, 6, true);
				TArray<FVector> Ebrow = { FVector(0.170f, S * 0.016f, 1.692f), FVector(0.165f, S * 0.045f, 1.700f), FVector(0.146f, S * 0.070f, 1.692f) };
				AddTubeLinear(Hd, HdHair, Ebrow, 0.009f, 0.004f, 5, true);
				// 眼与上睑
				AddEllipsoid(Hd, HdHair, FVector(0.158f, S * 0.041f, 1.663f), FVector(0.010f, 0.017f, 0.0075f), FRotator(0.0f, S * 8.0f, 0.0f), 4, 8);
				TArray<FVector> Lid = { FVector(0.164f, S * 0.024f, 1.670f), FVector(0.160f, S * 0.043f, 1.672f), FVector(0.153f, S * 0.060f, 1.667f) };
				AddTubeLinear(Hd, HdSkin, Lid, 0.007f, 0.005f, 5, true);
				// 耳与鬓角
				AddEllipsoid(Hd, HdSkin, FVector(0.043f, S * 0.101f, 1.646f), FVector(0.020f, 0.013f, 0.033f), FRotator(0.0f, 0.0f, S * 8.0f), 4, 8);
				TArray<FVector> Burn = { FVector(0.050f, S * 0.094f, 1.700f), FVector(0.074f, S * 0.090f, 1.630f), FVector(0.096f, S * 0.080f, 1.565f) };
				AddTubeLinear(Hd, HdHair, Burn, 0.012f, 0.007f, 5, true);
			}

			// 唇
			AddEllipsoid(Hd, HdSkin, FVector(0.150f, 0.0f, 1.598f), FVector(0.012f, 0.024f, 0.008f), FRotator::ZeroRotator, 3, 8);
			AddEllipsoid(Hd, HdSkin, FVector(0.148f, 0.0f, 1.586f), FVector(0.012f, 0.022f, 0.007f), FRotator::ZeroRotator, 3, 8);

			// 灰白长须：唇髭、颏下三缕、络腮与颌须
			for (int32 S = -1; S <= 1; S += 2)
			{
				TArray<FVector> Mo = { FVector(0.170f, S * 0.007f, 1.608f), FVector(0.164f, S * 0.036f, 1.600f), FVector(0.148f, S * 0.062f, 1.572f), FVector(0.132f, S * 0.060f, 1.540f) };
				TArray<float> MR = { 0.011f, 0.012f, 0.009f, 0.004f };
				AddTubeRList(Hd, HdBeard, Mo, MR, 6, true);
				TArray<FVector> Jaw = { FVector(0.070f, S * 0.080f, 1.575f), FVector(0.098f, S * 0.076f, 1.535f), FVector(0.122f, S * 0.058f, 1.465f), FVector(0.128f, S * 0.046f, 1.385f) };
				TArray<float> JR = { 0.016f, 0.021f, 0.016f, 0.006f };
				AddTubeRList(Hd, HdBeard2, Jaw, JR, 6, true);
				TArray<FVector> Cheek = { FVector(0.108f, S * 0.082f, 1.565f), FVector(0.122f, S * 0.070f, 1.505f), FVector(0.126f, S * 0.050f, 1.440f) };
				TArray<float> CR = { 0.014f, 0.016f, 0.006f };
				AddTubeRList(Hd, HdBeard, Cheek, CR, 6, true);
			}
			for (int32 K = -1; K <= 1; ++K)
			{
				const float Yoff = static_cast<float>(K) * 0.024f;
				TArray<FVector> Lock = {
					FVector(0.142f, Yoff, 1.552f),
					FVector(0.156f, Yoff * 1.15f, 1.475f),
					FVector(0.168f, Yoff * 0.90f, 1.375f),
					FVector(0.178f, Yoff * 0.60f + 0.004f, 1.285f + FMath::Abs(static_cast<float>(K)) * 0.022f)
				};
				TArray<float> LR = { 0.024f, 0.028f, 0.021f, 0.007f };
				AddTubeRList(Hd, (K == 0) ? HdBeard : HdBeard2, Lock, LR, 7, true);
			}

			// 头发、发髻与铜发冠 / 簪
			AddEllipsoid(Hd, HdHair, FVector(0.018f, 0.0f, 1.738f), FVector(0.121f, 0.105f, 0.090f), FRotator::ZeroRotator, 5, 12);
			AddEllipsoid(Hd, HdHair, FVector(-0.036f, 0.0f, 1.660f), FVector(0.072f, 0.096f, 0.098f), FRotator::ZeroRotator, 4, 10);
			AddEllipsoid(Hd, HdHair, FVector(-0.004f, 0.0f, 1.845f), FVector(0.052f, 0.050f, 0.055f), FRotator::ZeroRotator, 4, 10);
			TArray<FLoftRing> Crown = {
				{ 1.800f, -0.002f, 0.0f, 0.064f, 0.060f },
				{ 1.838f, -0.003f, 0.0f, 0.058f, 0.055f },
				{ 1.878f, -0.004f, 0.0f, 0.047f, 0.045f }
			};
			AddLoftZ(Hd, HdBrass, Crown, 12, false, false);
			AddBox(Hd, HdBrass, FVector(0.058f, 0.0f, 1.836f), FVector(0.008f, 0.026f, 0.022f));
			TArray<FVector> Pin = { FVector(-0.004f, -0.118f, 1.846f), FVector(-0.004f, 0.118f, 1.846f) };
			AddTubeLinear(Hd, HdBrass, Pin, 0.0065f, 0.0065f, 6, true);
			AddEllipsoid(Hd, HdBrass, FVector(-0.004f, 0.124f, 1.846f), FVector(0.014f, 0.014f, 0.014f), FRotator::ZeroRotator, 3, 8);
		}

		// ---------------- 五层方格沙漏背箱 ----------------
		{
			FBuilder& Bx = Out.Box;
			const int32 BxWood = Bx.Section(WBoxWood);
			const int32 BxDark = Bx.Section(WBoxDark);
			const int32 BxBrass = Bx.Section(WBoxBrass);
			const int32 BxSand = Bx.Section(WBoxSand);

			const float BoxCx = -0.315f;
			const float BoxZ0 = 0.860f;
			const float BoxZ1 = 1.520f;
			const float BoxMidZ = (BoxZ0 + BoxZ1) * 0.5f;
			const float LayerH = (BoxZ1 - BoxZ0) / 5.0f;

			// 箱体
			AddBox(Bx, BxWood, FVector(BoxCx, 0.0f, BoxMidZ), FVector(0.105f, 0.235f, 0.305f));
			// 五层横档（背板与两侧）
			for (int32 L = 0; L <= 5; ++L)
			{
				const float Z = BoxZ0 + LayerH * static_cast<float>(L);
				const float RailHalfZ = (L == 0 || L == 5) ? 0.022f : 0.012f;
				AddBox(Bx, BxDark, FVector(-0.428f, 0.0f, Z), FVector(0.022f, 0.252f, RailHalfZ));
				AddBox(Bx, BxDark, FVector(BoxCx, 0.245f, Z), FVector(0.115f, 0.016f, RailHalfZ));
				AddBox(Bx, BxDark, FVector(BoxCx, -0.245f, Z), FVector(0.115f, 0.016f, RailHalfZ));
			}
			// 背板中梃与四角立柱 / 铜角
			AddBox(Bx, BxDark, FVector(-0.432f, 0.0f, BoxMidZ), FVector(0.018f, 0.013f, 0.312f));
			for (int32 ColX = 0; ColX < 2; ++ColX)
			{
				const float X = (ColX == 0) ? -0.432f : -0.198f;
				for (int32 Sy = -1; Sy <= 1; Sy += 2)
				{
					AddBox(Bx, BxDark, FVector(X, static_cast<float>(Sy) * 0.243f, BoxMidZ), FVector(0.018f, 0.018f, 0.314f));
					for (int32 Sz = 0; Sz < 2; ++Sz)
					{
						AddBox(Bx, BxBrass, FVector(X, static_cast<float>(Sy) * 0.243f, Sz == 0 ? BoxZ0 : BoxZ1), FVector(0.026f, 0.026f, 0.026f));
					}
				}
			}
			// 五层两列沙漏方格窗（背面 + 两侧面）
			for (int32 L = 0; L < 5; ++L)
			{
				const float Zc = BoxZ0 + LayerH * (static_cast<float>(L) + 0.5f);
				for (int32 Col = -1; Col <= 1; Col += 2)
				{
					const float Cy = static_cast<float>(Col) * 0.112f;
					AddBox(Bx, BxSand, FVector(-0.424f, Cy, Zc), FVector(0.006f, 0.094f, 0.045f));
					AddBox(Bx, BxDark, FVector(-0.431f, Cy, Zc), FVector(0.004f, 0.090f, 0.004f));
					AddBox(Bx, BxSand, FVector(BoxCx, static_cast<float>(Col) * 0.238f, Zc), FVector(0.074f, 0.006f, 0.045f));
					AddBox(Bx, BxDark, FVector(BoxCx, static_cast<float>(Col) * 0.245f, Zc), FVector(0.070f, 0.004f, 0.004f));
				}
			}
			// 顶提梁与上下铜边（略外挑于背板横档，避免被木框遮住）
			AddBox(Bx, BxBrass, FVector(BoxCx, 0.0f, BoxZ1 + 0.016f), FVector(0.016f, 0.236f, 0.014f));
			AddBox(Bx, BxBrass, FVector(-0.444f, 0.0f, BoxZ1), FVector(0.014f, 0.236f, 0.010f));
			AddBox(Bx, BxBrass, FVector(-0.444f, 0.0f, BoxZ0), FVector(0.014f, 0.236f, 0.010f));
		}
	}

	/** 追随者：灰紫深衣与破旧披风兜帽、年轻短须、腰绳垂绦，右臂抬起挡风。 */
	inline void BuildFollower(FCompanionBuild& Out)
	{
		const uint32 FRobe = 0x58566B;
		const uint32 FRobeDk = 0x3E3C4F;
		const uint32 FCloak = 0x5E5B72;
		const uint32 FCloakDk = 0x444156;
		const uint32 FInner = 0xA99C88;
		const uint32 FSash = 0x6A5341;
		const uint32 FLeather = 0x33251D;
		const uint32 FSkin = 0xC29A78;
		const uint32 FHair = 0x211B18;
		const uint32 FBeard = 0x3B2D25;
		const uint32 FBrass = 0x907243;

		Out.ChestPivotM = FVector(0.0f, 0.0f, 0.92f);
		Out.ChestBaseRot = FRotator(-2.0f, 0.0f, 0.0f);
		Out.HeadPivotM = FVector(0.028f, 0.0f, 1.395f);
		Out.HeadBaseRot = FRotator(-7.0f, 4.0f, 0.0f);
		Out.CloakPivotM = FVector(0.0f, 0.0f, 1.360f);
		Out.CloakBaseRot = FRotator::ZeroRotator;
		Out.ShieldArmPivotM = FVector(0.020f, 0.195f, 1.305f);
		Out.ShieldArmBaseRot = FRotator::ZeroRotator;
		Out.Phase = 2.35f;
		Out.BreathRate = 1.55f;
		Out.BreathAmp = 0.85f;
		Out.CloakWindAmp = 1.0f;
		Out.ArmWindAmp = 1.0f;
		Out.HeadScanAmp = 0.8f;

		// ---------------- 下身：灰紫深衣、绳带、绑腿与履 ----------------
		{
			FBuilder& Lo = Out.Lower;
			const int32 LoRobe = Lo.Section(FRobe);
			const int32 LoRobeDk = Lo.Section(FRobeDk);
			const int32 LoSash = Lo.Section(FSash);
			const int32 LoLeather = Lo.Section(FLeather);

			TArray<FLoftRing> Rings = {
				{ 0.055f, -0.010f, 0.0f, 0.238f, 0.292f, 0.047f, 6.0f, 1.6f },
				{ 0.250f, -0.006f, 0.0f, 0.213f, 0.263f, 0.035f, 5.0f, 1.2f },
				{ 0.520f,  0.000f, 0.0f, 0.186f, 0.226f, 0.025f, 5.0f, 0.5f },
				{ 0.800f,  0.004f, 0.0f, 0.164f, 0.198f, 0.015f, 4.0f, 0.2f },
				{ 0.930f,  0.005f, 0.0f, 0.148f, 0.176f, 0.007f, 3.0f, 0.0f }
			};
			AddLoftZ(Lo, LoRobe, Rings, 16, false, true);
			TArray<FLoftRing> Hem = {
				{ 0.046f, -0.010f, 0.0f, 0.244f, 0.298f, 0.047f, 6.0f, 1.6f },
				{ 0.120f, -0.008f, 0.0f, 0.238f, 0.292f, 0.044f, 6.0f, 1.6f }
			};
			AddLoftZ(Lo, LoRobeDk, Hem, 16, false, false);
			TArray<FVector> Flap = { FVector(0.142f, -0.056f, 0.925f), FVector(0.176f, -0.062f, 0.630f), FVector(0.206f, -0.068f, 0.340f), FVector(0.236f, -0.072f, 0.100f) };
			AddRibbon(Lo, LoRobeDk, Flap, 0.015f, 0.006f, FVector(1.0f, 0.0f, 0.12f));

			TArray<FLoftRing> Sash = {
				{ 0.872f, 0.003f, 0.0f, 0.154f, 0.183f },
				{ 0.912f, 0.004f, 0.0f, 0.160f, 0.190f },
				{ 0.952f, 0.005f, 0.0f, 0.154f, 0.182f }
			};
			AddLoftZ(Lo, LoSash, Sash, 16, false, false);
			AddEllipsoid(Lo, LoSash, FVector(0.168f, 0.044f, 0.905f), FVector(0.028f, 0.036f, 0.032f), FRotator::ZeroRotator, 4, 8);
			TArray<FVector> Tail1 = { FVector(0.172f, 0.050f, 0.898f), FVector(0.190f, 0.068f, 0.760f), FVector(0.198f, 0.060f, 0.610f), FVector(0.190f, 0.070f, 0.540f) };
			AddRibbon(Lo, LoSash, Tail1, 0.021f, 0.005f, FVector(1.0f, 0.1f, 0.25f));
			TArray<FVector> Tail2 = { FVector(0.168f, 0.060f, 0.895f), FVector(0.180f, 0.082f, 0.780f), FVector(0.184f, 0.076f, 0.680f) };
			AddRibbon(Lo, LoRobeDk, Tail2, 0.018f, 0.005f, FVector(1.0f, 0.15f, 0.2f));

			for (int32 S = -1; S <= 1; S += 2)
			{
				const float Sy = S * 0.086f;
				AddEllipsoid(Lo, LoLeather, FVector(0.044f, Sy, 0.050f), FVector(0.120f, 0.050f, 0.048f), FRotator(0.0f, S * 4.0f, 0.0f), 4, 10);
				AddEllipsoid(Lo, LoLeather, FVector(0.130f, Sy, 0.056f), FVector(0.048f, 0.042f, 0.038f), FRotator(0.0f, S * 6.0f, 8.0f), 3, 8);
				TArray<FVector> Leg = { FVector(0.010f, Sy, 0.040f), FVector(0.010f, Sy, 0.170f), FVector(0.006f, Sy, 0.320f) };
				AddTubeLinear(Lo, LoRobeDk, Leg, 0.050f, 0.058f, 8, true);
				TArray<FVector> Boot = { FVector(0.008f, Sy, 0.040f), FVector(0.008f, Sy, 0.145f) };
				AddTubeLinear(Lo, LoLeather, Boot, 0.054f, 0.058f, 8, true);
			}
		}

		// ---------------- 上身：灰紫深衣、交领、左臂垂袖 ----------------
		{
			FBuilder& Ch = Out.Chest;
			const int32 ChRobe = Ch.Section(FRobe);
			const int32 ChRobeDk = Ch.Section(FRobeDk);
			const int32 ChInner = Ch.Section(FInner);
			const int32 ChSkin = Ch.Section(FSkin);

			TArray<FLoftRing> Torso = {
				{ 0.865f, 0.004f, 0.0f, 0.120f, 0.150f },
				{ 0.950f, 0.006f, 0.0f, 0.126f, 0.160f },
				{ 1.070f, 0.010f, 0.0f, 0.132f, 0.176f },
				{ 1.190f, 0.015f, 0.0f, 0.136f, 0.192f },
				{ 1.285f, 0.019f, 0.0f, 0.128f, 0.205f },
				{ 1.345f, 0.023f, 0.0f, 0.100f, 0.185f },
				{ 1.398f, 0.028f, 0.0f, 0.076f, 0.106f }
			};
			AddLoftZ(Ch, ChRobe, Torso, 16, true, true);

			TArray<FLoftRing> Collar = {
				{ 1.362f, 0.026f, 0.0f, 0.084f, 0.116f },
				{ 1.402f, 0.030f, 0.0f, 0.072f, 0.096f },
				{ 1.425f, 0.032f, 0.0f, 0.066f, 0.088f }
			};
			AddLoftZ(Ch, ChInner, Collar, 14, false, false);
			TArray<FVector> Under = { FVector(0.058f, -0.076f, 1.382f), FVector(0.122f, -0.066f, 1.342f), FVector(0.146f, -0.030f, 1.275f), FVector(0.152f, 0.010f, 1.220f) };
			AddRibbon(Ch, ChInner, Under, 0.018f, 0.007f, FVector(1.0f, 0.0f, 0.12f));
			TArray<FVector> Over = { FVector(0.100f, 0.060f, 1.392f), FVector(0.130f, 0.066f, 1.348f), FVector(0.155f, 0.026f, 1.275f), FVector(0.158f, -0.030f, 1.185f), FVector(0.144f, -0.080f, 1.085f), FVector(0.122f, -0.100f, 0.960f) };
			AddRibbon(Ch, ChRobeDk, Over, 0.021f, 0.008f, FVector(1.0f, 0.0f, 0.12f));

			TArray<FVector> Neck = { FVector(0.026f, 0.0f, 1.385f), FVector(0.030f, 0.0f, 1.450f), FVector(0.034f, 0.0f, 1.505f) };
			AddTubeLinear(Ch, ChSkin, Neck, 0.052f, 0.047f, 10, true);

			// 自然垂下的手臂（-Y）
			TArray<FVector> Path = { FVector(0.012f, -0.185f, 1.305f), FVector(0.028f, -0.242f, 1.200f), FVector(0.040f, -0.258f, 1.060f), FVector(0.055f, -0.250f, 0.930f), FVector(0.068f, -0.238f, 0.820f) };
			TArray<float> Rad = { 0.078f, 0.080f, 0.076f, 0.079f, 0.090f };
			AddTubeRList(Ch, ChRobe, Path, Rad, 10, true);
			const FVector Dir = SafeNormal(Path[4] - Path[3], FVector::DownVector);
			TArray<FVector> Cuff = { Path[4] - Dir * 0.012f, Path[4] + Dir * 0.040f };
			AddTubeLinear(Ch, ChRobeDk, Cuff, 0.094f, 0.094f, 10, true);
			AddEllipsoid(Ch, ChSkin, FVector(0.076f, -0.228f, 0.762f), FVector(0.034f, 0.026f, 0.052f), FRotator(-6.0f, 0.0f, 0.0f), 4, 8);
			for (int32 K = 0; K < 4; ++K)
			{
				const float Yo = (static_cast<float>(K) - 1.5f) * 0.012f;
				TArray<FVector> Fg = { FVector(0.080f, -0.228f + Yo, 0.722f), FVector(0.086f, -0.228f + Yo * 1.15f, 0.688f), FVector(0.080f, -0.228f + Yo, 0.666f) };
				AddTubeLinear(Ch, ChSkin, Fg, 0.009f, 0.005f, 5, true);
			}
			TArray<FVector> Thumb = { FVector(0.058f, -0.208f, 0.768f), FVector(0.064f, -0.194f, 0.740f), FVector(0.074f, -0.198f, 0.722f) };
			AddTubeLinear(Ch, ChSkin, Thumb, 0.011f, 0.006f, 5, true);
		}

		// ---------------- 头部：年轻面容、短须、散发 ----------------
		{
			FBuilder& Hd = Out.Head;
			const int32 HdSkin = Hd.Section(FSkin);
			const int32 HdHair = Hd.Section(FHair);
			const int32 HdBeard = Hd.Section(FBeard);

			TArray<FLoftRing> Skull = {
				{ 1.445f, 0.062f, 0.0f, 0.047f, 0.047f },
				{ 1.485f, 0.050f, 0.0f, 0.074f, 0.069f },
				{ 1.525f, 0.041f, 0.0f, 0.091f, 0.081f },
				{ 1.565f, 0.034f, 0.0f, 0.101f, 0.086f },
				{ 1.600f, 0.030f, 0.0f, 0.099f, 0.087f },
				{ 1.635f, 0.026f, 0.0f, 0.093f, 0.082f },
				{ 1.675f, 0.020f, 0.0f, 0.070f, 0.063f },
				{ 1.697f, 0.018f, 0.0f, 0.040f, 0.036f }
			};
			AddLoftZ(Hd, HdSkin, Skull, 16, true, true);

			TArray<FVector> NP = { FVector(0.126f, 0.0f, 1.598f), FVector(0.141f, 0.0f, 1.574f), FVector(0.154f, 0.0f, 1.553f), FVector(0.150f, 0.0f, 1.539f) };
			TArray<float> NR = { 0.008f, 0.012f, 0.016f, 0.015f };
			AddTubeRList(Hd, HdSkin, NP, NR, 6, true);
			for (int32 S = -1; S <= 1; S += 2)
			{
				AddEllipsoid(Hd, HdSkin, FVector(0.141f, S * 0.015f, 1.541f), FVector(0.011f, 0.010f, 0.008f), FRotator::ZeroRotator, 3, 6);
				TArray<FVector> Brow = { FVector(0.126f, S * 0.010f, 1.604f), FVector(0.122f, S * 0.036f, 1.603f), FVector(0.111f, S * 0.062f, 1.596f) };
				AddTubeLinear(Hd, HdSkin, Brow, 0.011f, 0.008f, 6, true);
				TArray<FVector> Ebrow = { FVector(0.139f, S * 0.014f, 1.603f), FVector(0.135f, S * 0.038f, 1.606f), FVector(0.121f, S * 0.060f, 1.598f) };
				AddTubeLinear(Hd, HdHair, Ebrow, 0.007f, 0.0035f, 5, true);
				AddEllipsoid(Hd, HdHair, FVector(0.128f, S * 0.034f, 1.576f), FVector(0.009f, 0.015f, 0.007f), FRotator(0.0f, S * 6.0f, 0.0f), 4, 8);
				TArray<FVector> Lid = { FVector(0.133f, S * 0.020f, 1.582f), FVector(0.130f, S * 0.036f, 1.584f), FVector(0.123f, S * 0.050f, 1.580f) };
				AddTubeLinear(Hd, HdSkin, Lid, 0.006f, 0.0045f, 5, true);
				AddEllipsoid(Hd, HdSkin, FVector(0.022f, S * 0.085f, 1.562f), FVector(0.016f, 0.012f, 0.028f), FRotator(0.0f, 0.0f, S * 8.0f), 4, 8);
				TArray<FVector> Burn = { FVector(0.028f, S * 0.080f, 1.610f), FVector(0.046f, S * 0.074f, 1.555f), FVector(0.064f, S * 0.066f, 1.505f) };
				AddTubeLinear(Hd, HdHair, Burn, 0.010f, 0.005f, 5, true);

				// 唇髭
				TArray<FVector> Mo = { FVector(0.142f, S * 0.006f, 1.528f), FVector(0.134f, S * 0.026f, 1.522f), FVector(0.121f, S * 0.040f, 1.507f) };
				TArray<float> MR = { 0.006f, 0.007f, 0.003f };
				AddTubeRList(Hd, HdBeard, Mo, MR, 5, true);
				// 颌缘短须
				TArray<FVector> JawB = { FVector(0.048f, S * 0.062f, 1.495f), FVector(0.082f, S * 0.056f, 1.478f), FVector(0.106f, S * 0.036f, 1.446f) };
				TArray<float> JR = { 0.010f, 0.011f, 0.004f };
				AddTubeRList(Hd, HdBeard, JawB, JR, 5, true);
				// 鬓角短须
				TArray<FVector> SideL = { FVector(0.090f, S * 0.058f, 1.548f), FVector(0.100f, S * 0.044f, 1.480f), FVector(0.098f, S * 0.032f, 1.432f) };
				TArray<float> SR = { 0.012f, 0.013f, 0.005f };
				AddTubeRList(Hd, HdBeard, SideL, SR, 5, true);
			}
			AddEllipsoid(Hd, HdSkin, FVector(0.124f, 0.0f, 1.516f), FVector(0.009f, 0.019f, 0.005f), FRotator::ZeroRotator, 3, 8);
			AddEllipsoid(Hd, HdSkin, FVector(0.123f, 0.0f, 1.506f), FVector(0.010f, 0.021f, 0.006f), FRotator::ZeroRotator, 3, 8);
			// 颏下短须
			TArray<FVector> Chin = { FVector(0.116f, 0.0f, 1.478f), FVector(0.126f, 0.004f, 1.440f), FVector(0.116f, 0.0f, 1.402f) };
			TArray<float> CR = { 0.014f, 0.016f, 0.005f };
			AddTubeRList(Hd, HdBeard, Chin, CR, 6, true);

			// 头发与额前碎发（兜帽下）
			AddEllipsoid(Hd, HdHair, FVector(0.014f, 0.0f, 1.605f), FVector(0.096f, 0.086f, 0.080f), FRotator::ZeroRotator, 4, 10);
			const FVector FringeStart[4] = {
				FVector(0.096f, 0.060f, 1.662f), FVector(0.108f, 0.020f, 1.668f),
				FVector(0.106f, -0.024f, 1.666f), FVector(0.092f, -0.058f, 1.660f)
			};
			for (int32 K = 0; K < 4; ++K)
			{
				const FVector A = FringeStart[K];
				TArray<FVector> L = { A, FVector(A.X + 0.020f, A.Y * 0.92f, A.Z - 0.036f), FVector(A.X + 0.018f, A.Y * 0.86f - 0.006f, A.Z - 0.068f) };
				AddTubeLinear(Hd, HdHair, L, 0.012f, 0.004f, 5, true);
			}
		}

		// ---------------- 披风（双层壳 + 垂褶）与兜帽 ----------------
		{
			FBuilder& Cl = Out.Cloak;
			const int32 ClOut = Cl.Section(FCloak);
			const int32 ClIn = Cl.Section(FCloakDk);
			const int32 ClRim = Cl.Section(FCloakDk);
			const int32 ClBrass = Cl.Section(FBrass);

			// 披风主体
			{
				const int32 Rows = 9;
				const int32 Cols = 17;
				FGridShell Shell;
				Shell.Outer.SetNum(Rows);
				Shell.Inner.SetNum(Rows);
				Shell.RowCenters.SetNum(Rows);
				const float RowZ[9] = { 1.392f, 1.340f, 1.240f, 1.100f, 0.940f, 0.780f, 0.620f, 0.470f, 0.330f };
				const float RowRx[9] = { 0.145f, 0.195f, 0.208f, 0.218f, 0.228f, 0.240f, 0.252f, 0.264f, 0.276f };
				const float RowRy[9] = { 0.180f, 0.280f, 0.322f, 0.352f, 0.368f, 0.382f, 0.394f, 0.408f, 0.424f };
				const float RowCx[9] = { 0.000f, -0.008f, -0.012f, -0.018f, -0.022f, -0.026f, -0.030f, -0.032f, -0.034f };
				const float DeltaMax = 2.03f;
				for (int32 R = 0; R < Rows; ++R)
				{
					Shell.Outer[R].SetNum(Cols);
					Shell.Inner[R].SetNum(Cols);
					const float T = static_cast<float>(R) / static_cast<float>(Rows - 1);
					for (int32 C = 0; C < Cols; ++C)
					{
						const float U = -1.0f + 2.0f * static_cast<float>(C) / static_cast<float>(Cols - 1);
						const float Delta = U * DeltaMax;
						const float Ang = PI + Delta;
						const float Fold = 1.0f
							+ (0.022f + 0.060f * T) * FMath::Sin(Delta * 3.1f + T * 2.2f + 0.6f)
							+ 0.024f * T * FMath::Sin(Delta * 6.3f - T * 1.1f + 1.4f);
						const float HemWave = (R == Rows - 1)
							? (0.038f * FMath::Sin(Delta * 3.3f + 0.8f) + 0.020f * FMath::Sin(Delta * 7.1f) - 0.028f * (1.0f - U * U))
							: 0.0f;
						const float SideDrop = T * (0.015f * FMath::Sin(Delta * 1.15f + 0.4f) + 0.020f * FMath::Sin(Delta * 2.0f + 1.0f));
						const float Z = RowZ[R] + HemWave + SideDrop;
						const float Dx = FMath::Cos(Ang);
						const float Dy = FMath::Sin(Ang);
						const FVector Center(RowCx[R], 0.0f, Z);
						const float Rx = RowRx[R] * Fold;
						const float Ry = RowRy[R] * Fold;
						Shell.Outer[R][C] = Center + FVector(Dx * Rx, Dy * Ry, 0.0f);
						Shell.Inner[R][C] = Center + FVector(Dx * FMath::Max(0.03f, Rx - 0.016f), Dy * FMath::Max(0.03f, Ry - 0.016f), 0.0f);
					}
					Shell.RowCenters[R] = FVector(RowCx[R], 0.0f, RowZ[R]);
				}
				AddShellFromGrid(Cl, ClOut, ClIn, ClRim, Shell);
			}

			// 兜帽（绕后脑的开口壳，厚边包住脸部轮廓）
			{
				const int32 Rows = 7;
				const int32 Cols = 13;
				FGridShell Hood;
				Hood.Outer.SetNum(Rows);
				Hood.Inner.SetNum(Rows);
				Hood.RowCenters.SetNum(Rows);
				const float RowZ[7] = { 1.372f, 1.445f, 1.530f, 1.615f, 1.690f, 1.750f, 1.785f };
				const float RowRx[7] = { 0.150f, 0.150f, 0.148f, 0.140f, 0.120f, 0.076f, 0.032f };
				const float RowRy[7] = { 0.176f, 0.162f, 0.146f, 0.130f, 0.110f, 0.072f, 0.030f };
				const float RowCx[7] = { -0.004f, -0.010f, -0.012f, -0.012f, -0.020f, -0.032f, -0.045f };
				const float DeltaMax = 2.05f;
				for (int32 R = 0; R < Rows; ++R)
				{
					Hood.Outer[R].SetNum(Cols);
					Hood.Inner[R].SetNum(Cols);
					for (int32 C = 0; C < Cols; ++C)
					{
						const float U = -1.0f + 2.0f * static_cast<float>(C) / static_cast<float>(Cols - 1);
						const float Delta = U * DeltaMax;
						const float Ang = PI + Delta;
						const float Dx = FMath::Cos(Ang);
						const float Dy = FMath::Sin(Ang);
						const float Wobble = 1.0f + 0.025f * FMath::Sin(Delta * 2.7f + static_cast<float>(R) * 0.7f);
						const FVector Center(RowCx[R], 0.0f, RowZ[R]);
						const float Rx = RowRx[R] * Wobble;
						const float Ry = RowRy[R] * Wobble;
						Hood.Outer[R][C] = Center + FVector(Dx * Rx, Dy * Ry, 0.0f);
						Hood.Inner[R][C] = Center + FVector(Dx * FMath::Max(0.010f, Rx - 0.012f), Dy * FMath::Max(0.010f, Ry - 0.012f), 0.0f);
					}
					Hood.RowCenters[R] = FVector(RowCx[R], 0.0f, RowZ[R]);
				}
				AddShellFromGrid(Cl, ClOut, ClIn, ClRim, Hood);
			}

			// 披风铜扣与胸前系链
			TArray<FVector> Chain = { FVector(0.058f, 0.145f, 1.388f), FVector(0.112f, 0.070f, 1.360f), FVector(0.132f, 0.000f, 1.348f), FVector(0.112f, -0.070f, 1.360f), FVector(0.058f, -0.145f, 1.388f) };
			AddTubeLinear(Cl, ClBrass, Chain, 0.007f, 0.007f, 6, true);
			AddEllipsoid(Cl, ClBrass, FVector(0.136f, 0.0f, 1.345f), FVector(0.020f, 0.030f, 0.030f), FRotator::ZeroRotator, 4, 8);
		}

		// ---------------- 挡风手臂（抬至眉前，独立枢轴做极小幅度随风晃动） ----------------
		{
			FBuilder& Ar = Out.ShieldArm;
			const int32 ArRobe = Ar.Section(FRobe);
			const int32 ArDk = Ar.Section(FRobeDk);
			const int32 ArSkin = Ar.Section(FSkin);

			TArray<FVector> Path = { FVector(0.020f, 0.195f, 1.305f), FVector(0.090f, 0.222f, 1.336f), FVector(0.160f, 0.230f, 1.372f), FVector(0.181f, 0.155f, 1.470f), FVector(0.196f, 0.074f, 1.566f) };
			TArray<float> Rad = { 0.076f, 0.079f, 0.077f, 0.080f, 0.090f };
			AddTubeRList(Ar, ArRobe, Path, Rad, 10, true);
			// 宽袖垂袋
			AddEllipsoid(Ar, ArRobe, FVector(0.186f, 0.168f, 1.408f), FVector(0.074f, 0.060f, 0.112f), FRotator(0.0f, 0.0f, -18.0f), 4, 9);
			const FVector Dir = SafeNormal(Path[4] - Path[3], FVector::UpVector);
			TArray<FVector> Cuff = { Path[4] - Dir * 0.014f, Path[4] + Dir * 0.038f };
			AddTubeLinear(Ar, ArDk, Cuff, 0.095f, 0.095f, 10, true);
			// 掌与五指（掌面朝前，指尖上收遮在眉前）
			AddEllipsoid(Ar, ArSkin, FVector(0.207f, 0.012f, 1.606f), FVector(0.020f, 0.050f, 0.044f), FRotator(0.0f, -10.0f, 0.0f), 4, 9);
			for (int32 K = 0; K < 4; ++K)
			{
				const float Y0 = 0.034f - 0.017f * static_cast<float>(K);
				const float Z0 = 1.636f + 0.003f * static_cast<float>(K);
				TArray<FVector> Fg = { FVector(0.209f, Y0, Z0), FVector(0.216f, Y0 - 0.017f, Z0 + 0.030f), FVector(0.214f, Y0 - 0.028f, Z0 + 0.056f) };
				AddTubeLinear(Ar, ArSkin, Fg, 0.010f, 0.005f, 5, true);
			}
			TArray<FVector> Thumb = { FVector(0.202f, 0.052f, 1.592f), FVector(0.198f, 0.076f, 1.582f), FVector(0.192f, 0.090f, 1.560f) };
			AddTubeLinear(Ar, ArSkin, Thumb, 0.012f, 0.006f, 5, true);
		}
	}

	// ========================================================================
	// B 营火：不规则碎岩环 + 焦木、细枝、灰烬盘 + 可亮余烬（局部米坐标）
	// ========================================================================

	inline void BuildCampfireGeometry(int32 FireIndex, FBuilder& RingMesh, FBuilder& EmberMesh)
	{
		const uint32 RockA = 0x4D4238;
		const uint32 RockB = 0x5B4D41;
		const uint32 RockC = 0x3B332D;
		const uint32 CharLog = 0x241C18;
		const uint32 BurntWood = 0x35271E;
		const uint32 AshWood = 0x5A5148;
		const uint32 TwigA = 0x3B2C21;
		const uint32 TwigB = 0x2B221D;
		const uint32 AshBed = 0x3A312B;
		const uint32 AshLight = 0x4A4038;
		const uint32 EmberA = 0xFF6A1E;
		const uint32 EmberB = 0xFFB24A;
		const uint32 EmberC = 0xB8320F;

		const int32 SecRock[3] = { RingMesh.Section(RockA), RingMesh.Section(RockB), RingMesh.Section(RockC) };
		const int32 SecChar = RingMesh.Section(CharLog);
		const int32 SecBurnt = RingMesh.Section(BurntWood);
		const int32 SecAshW = RingMesh.Section(AshWood);
		const int32 SecTwigA = RingMesh.Section(TwigA);
		const int32 SecTwigB = RingMesh.Section(TwigB);
		const int32 SecAsh = RingMesh.Section(AshBed);
		const int32 SecAshL = RingMesh.Section(AshLight);
		const int32 SecEmberA = EmberMesh.Section(EmberA);
		const int32 SecEmberB = EmberMesh.Section(EmberB);
		const int32 SecEmberC = EmberMesh.Section(EmberC);

		FRandomStream Rng(0x0C0FFEE + FireIndex * 7919);

		// 灰烬盘：中心微隆、外缘沉入地面（贴地不悬浮）
		auto AddAshDisc = [&](int32 Sec, float Radius, float CenterZ, float RimZ, float SeedAng)
		{
			const int32 Segs = 14;
			const FVector C(0.0f, 0.0f, CenterZ);
			TArray<FVector> Rim;
			Rim.Reserve(Segs);
			for (int32 K = 0; K < Segs; ++K)
			{
				const float A = 2.0f * PI * static_cast<float>(K) / static_cast<float>(Segs);
				const float R = Radius * (0.88f + 0.20f * Rng.FRandRange(0.0f, 1.0f) * 0.5f + 0.12f * FMath::Sin(A * 3.0f + SeedAng));
				Rim.Add(FVector(FMath::Cos(A) * R, FMath::Sin(A) * R, RimZ));
			}
			for (int32 K = 0; K < Segs; ++K)
			{
				const FVector& P0 = Rim[K];
				const FVector& P1 = Rim[(K + 1) % Segs];
				AddFlatTri(RingMesh, Sec, C, P0, P1, FVector(0.0f, 0.0f, 1.0f));
			}
		};
		AddAshDisc(SecAsh, 0.56f, 0.050f, -0.020f, 0.4f + FireIndex * 0.7f);
		AddAshDisc(SecAshL, 0.34f, 0.062f, 0.020f, 2.1f + FireIndex * 1.3f);

		// 不规则碎岩环：13 块主石 + 4 块叠石
		{
			const int32 NumStones = 13;
			for (int32 K = 0; K < NumStones; ++K)
			{
				const float A = 2.0f * PI * static_cast<float>(K) / static_cast<float>(NumStones) + Rng.FRandRange(-0.12f, 0.12f);
				const float RingR = 0.685f + Rng.FRandRange(-0.045f, 0.055f);
				const FVector Radii(Rng.FRandRange(0.090f, 0.145f), Rng.FRandRange(0.072f, 0.112f), Rng.FRandRange(0.066f, 0.108f));
				const FVector Center(FMath::Cos(A) * RingR, FMath::Sin(A) * RingR, 0.036f + Radii.Z * 0.55f);
				const int32 Sec = SecRock[(K + FireIndex) % 3];
				AddFacetedRock(RingMesh, Sec, Center, Radii, A + Rng.FRandRange(-0.5f, 0.5f), Rng, 3, 7);
				if (K % 3 == (FireIndex % 3))
				{
					// 叠在主石外侧的小碎石，打破规则圆周
					const FVector R2(Rng.FRandRange(0.052f, 0.082f), Rng.FRandRange(0.045f, 0.070f), Rng.FRandRange(0.038f, 0.060f));
					const FVector C2(FMath::Cos(A + 0.14f) * (RingR + 0.075f), FMath::Sin(A + 0.14f) * (RingR + 0.075f), 0.030f + R2.Z * 0.55f);
					AddFacetedRock(RingMesh, SecRock[(K + 1) % 3], C2, R2, A + 0.8f, Rng, 2, 6);
				}
			}
			// 环内散落小炭块
			for (int32 K = 0; K < 5; ++K)
			{
				const float A = Rng.FRandRange(0.0f, 2.0f * PI);
				const float R = Rng.FRandRange(0.10f, 0.36f);
				const FVector Radii(Rng.FRandRange(0.035f, 0.062f), Rng.FRandRange(0.030f, 0.050f), Rng.FRandRange(0.020f, 0.032f));
				const FVector Center(FMath::Cos(A) * R, FMath::Sin(A) * R, 0.070f + Radii.Z * 0.35f);
				AddFacetedRock(RingMesh, (K & 1) ? SecChar : SecBurnt, Center, Radii, Rng.FRandRange(0.0f, 2.0f * PI), Rng, 2, 5);
			}
		}

		// 焦木：六根斜搭向中心的炭化柴，两根半埋的残木
		auto AddBranchTubeLocal = [&](int32 Sec, const TArray<FVector>& Pts, float R0, float R1, int32 Sides, float Seed)
		{
			const int32 N = Pts.Num();
			if (N < 2) return;
			TArray<float> RA;
			RA.SetNum(N);
			for (int32 I = 0; I < N; ++I)
			{
				const float T = static_cast<float>(I) / static_cast<float>(N - 1);
				RA[I] = FMath::Max(0.006f, FMath::Lerp(R0, R1, FMath::Pow(T, 0.85f)) * (1.0f + 0.10f * FMath::Sin(T * 8.0f + Seed)));
			}
			TArray<float> RB = RA;
			AddTubeR(RingMesh, Sec, Pts, RA, RB, Sides, true, 0.0f);
		};
		{
			const int32 NumLogs = 6;
			for (int32 K = 0; K < NumLogs; ++K)
			{
				const float A = 2.0f * PI * static_cast<float>(K) / static_cast<float>(NumLogs) + Rng.FRandRange(-0.22f, 0.22f) + 0.3f;
				const float OuterR = Rng.FRandRange(0.46f, 0.56f);
				const float TipR = Rng.FRandRange(0.04f, 0.14f);
				const float TipZ = Rng.FRandRange(0.19f, 0.27f);
				const FVector P0(FMath::Cos(A) * OuterR, FMath::Sin(A) * OuterR, 0.090f);
				const FVector P3(FMath::Cos(A + PI + Rng.FRandRange(-0.5f, 0.5f)) * TipR, FMath::Sin(A + PI + Rng.FRandRange(-0.5f, 0.5f)) * TipR, TipZ);
				const FVector P1 = FMath::Lerp(P0, P3, 0.36f) + FVector(0.0f, 0.0f, 0.035f + 0.025f * Rng.FRand());
				const FVector P2 = FMath::Lerp(P0, P3, 0.72f) + FVector(FMath::Cos(A + 1.2f) * 0.026f, FMath::Sin(A + 1.2f) * 0.026f, 0.018f);
				TArray<FVector> Log = { P0, P1, P2, P3 };
				const int32 Sec = (K % 3 == 0) ? SecBurnt : SecChar;
				AddBranchTubeLocal(Sec, Log, Rng.FRandRange(0.044f, 0.056f), Rng.FRandRange(0.030f, 0.036f), 7, K * 1.3f + FireIndex);
			}
			// 半埋残木（伸出石圈外一点）
			for (int32 K = 0; K < 2; ++K)
			{
				const float A = Rng.FRandRange(0.0f, 2.0f * PI);
				const FVector P0(FMath::Cos(A) * 0.50f, FMath::Sin(A) * 0.50f, 0.072f);
				const FVector P1(FMath::Cos(A + 0.18f) * 0.32f, FMath::Sin(A + 0.18f) * 0.32f, 0.105f);
				const FVector P2(FMath::Cos(A + 0.40f) * 0.12f, FMath::Sin(A + 0.40f) * 0.12f, 0.135f);
				TArray<FVector> Log = { P0, P1, P2 };
				AddBranchTubeLocal((K == 0) ? SecChar : SecBurnt, Log, 0.038f, 0.028f, 6, K * 2.2f);
			}
		}

		// 细枝：散落与搭在焦木上的干枯细枝
		{
			for (int32 K = 0; K < 9; ++K)
			{
				const float A = Rng.FRandRange(0.0f, 2.0f * PI);
				const float R = Rng.FRandRange(0.24f, 0.78f);
				const float Len = Rng.FRandRange(0.24f, 0.46f);
				const float Dir = Rng.FRandRange(0.0f, 2.0f * PI);
				const float Lift = (K < 4) ? Rng.FRandRange(0.11f, 0.17f) : Rng.FRandRange(0.065f, 0.095f);
				const FVector S(FMath::Cos(A) * R, FMath::Sin(A) * R, Lift);
				const FVector D(FMath::Cos(Dir), FMath::Sin(Dir), 0.0f);
				const FVector Mid = S + D * (Len * 0.5f) + FVector(FMath::Cos(Dir + 1.57f) * 0.025f, FMath::Sin(Dir + 1.57f) * 0.025f, -0.012f);
				const FVector End = S + D * Len + FVector(FMath::Cos(Dir + 1.0f) * 0.05f, FMath::Sin(Dir + 1.0f) * 0.05f, -0.02f);
				TArray<FVector> Twig = { S, Mid, End };
				const int32 Sec = (K % 3 == 0) ? SecAshW : ((K & 1) ? SecTwigA : SecTwigB);
				AddBranchTubeLocal(Sec, Twig, Rng.FRandRange(0.010f, 0.016f), 0.004f, 4, K * 1.7f);
			}
		}

		// 余烬：中心 8 块橙红炭火（点燃后显现，熄灭时隐藏）
		{
			for (int32 K = 0; K < 8; ++K)
			{
				const float A = 2.0f * PI * static_cast<float>(K) / 8.0f + Rng.FRandRange(-0.35f, 0.35f);
				const float R = (K < 3) ? Rng.FRandRange(0.04f, 0.11f) : Rng.FRandRange(0.10f, 0.30f);
				const FVector Radii(Rng.FRandRange(0.036f, 0.070f), Rng.FRandRange(0.030f, 0.055f), Rng.FRandRange(0.018f, 0.030f));
				const FVector Center(FMath::Cos(A) * R, FMath::Sin(A) * R, Rng.FRandRange(0.078f, 0.112f));
				const int32 Sec = (K < 3) ? SecEmberB : ((K < 6) ? SecEmberA : SecEmberC);
				AddFacetedRock(EmberMesh, Sec, Center, Radii, A, Rng, 2, 6);
			}
		}
	}

	// ========================================================================
	// 枯树：弯曲主干 + 根盘 + 多级分叉（13 株合并为一个多 Section 网格）
	// ========================================================================

	inline void AddBranchTube(FBuilder& B, int32 S, const TArray<FVector>& Pts, float R0, float R1, int32 Sides, float BendSeed)
	{
		const int32 N = Pts.Num();
		if (N < 2) return;
		TArray<float> RA;
		RA.SetNum(N);
		for (int32 I = 0; I < N; ++I)
		{
			const float T = static_cast<float>(I) / static_cast<float>(N - 1);
			float R = FMath::Lerp(R0, R1, FMath::Pow(T, 0.85f));
			R *= 1.0f + 0.10f * FMath::Sin(T * 9.0f + BendSeed);
			RA[I] = FMath::Max(0.0035f, R);
		}
		TArray<float> RB = RA;
		AddTubeR(B, S, Pts, RA, RB, Sides, true, 0.0f);
	}

	inline void BuildDeadTree(FBuilder& B, int32 TreeIndex, const FVector& BaseM, float HeightM, float TrunkRadiusM, float Seed)
	{
		const int32 SecBark = B.Section(0x5B4637);
		const int32 SecLight = B.Section(0x76614D);
		const int32 SecChar = B.Section(0x30251F);

		FRandomStream Rng(static_cast<int32>(0x7E3300 + TreeIndex * 7919 + FMath::RoundToInt(Seed * 997.0f)));
		const bool bHero = (TreeIndex == 0);
		const float H = FMath::Max(2.0f, HeightM);
		const float R = FMath::Max(0.06f, TrunkRadiusM);
		const float ForkZ = H * (bHero ? 0.50f : Rng.FRandRange(0.40f, 0.48f));
		const float TrunkTopZ = ForkZ * 1.10f;
		const float LeanAng = Rng.FRandRange(0.0f, 2.0f * PI);
		const float LeanAmt = H * Rng.FRandRange(0.020f, 0.045f);
		const float BendAng = LeanAng + Rng.FRandRange(0.6f, 1.4f);
		const float BendAmt = H * Rng.FRandRange(0.030f, 0.055f);

		auto TrunkPos = [&](float T) -> FVector
		{
			const float Z = FMath::Lerp(-0.12f, TrunkTopZ, T);
			const float Bend = FMath::Sin(T * PI * 1.1f + 0.35f) * BendAmt * T;
			return BaseM + FVector(
				FMath::Cos(LeanAng) * LeanAmt * T * 0.55f + FMath::Cos(BendAng) * Bend,
				FMath::Sin(LeanAng) * LeanAmt * T * 0.55f + FMath::Sin(BendAng) * Bend,
				Z);
		};

		// 主干分段：B 主树焦黑下段，其余树皮褐
		{
			const int32 Segs = 7;
			TArray<FVector> Pts;
			TArray<float> Rad;
			for (int32 I = 0; I <= Segs; ++I)
			{
				const float T = static_cast<float>(I) / static_cast<float>(Segs);
				Pts.Add(TrunkPos(T));
				const float Taper = (I == 0) ? 1.58f : ((I == 1) ? 1.02f : FMath::Lerp(0.90f, 0.50f, T));
				Rad.Add(R * Taper * (1.0f + 0.06f * FMath::Sin(T * 11.0f + Seed)));
			}
			AddTubeR(B, bHero ? SecChar : SecBark, Pts, Rad, Rad, bHero ? 9 : 7, true, 0.0f);
		}
		// 根盘
		{
			const int32 NumRoots = bHero ? 6 : 4;
			for (int32 K = 0; K < NumRoots; ++K)
			{
				const float A = 2.0f * PI * static_cast<float>(K) / static_cast<float>(NumRoots) + Rng.FRandRange(-0.35f, 0.35f) + Seed;
				const float RLen = R * Rng.FRandRange(2.1f, 3.4f);
				const FVector D(FMath::Cos(A), FMath::Sin(A), 0.0f);
				TArray<FVector> Pts = {
					BaseM + D * (R * 0.15f) + FVector(0.0f, 0.0f, 0.18f),
					BaseM + D * (RLen * 0.45f) + FVector(0.0f, 0.0f, 0.10f),
					BaseM + D * (RLen * 0.80f) + FVector(0.0f, 0.0f, 0.02f),
					BaseM + D * (RLen * 1.05f) + FVector(0.0f, 0.0f, -0.12f)
				};
				AddBranchTube(B, bHero ? SecChar : SecBark, Pts, R * 0.46f, R * 0.10f, 6, Seed + K * 1.3f);
			}
		}

		// 主枝、二级分叉与末梢细枝
		const int32 NumLimbs = bHero ? 5 : 4;
		const float BaseAng = Rng.FRandRange(0.0f, 2.0f * PI);
		for (int32 L = 0; L < NumLimbs; ++L)
		{
			const float Ang = BaseAng + 2.0f * PI * static_cast<float>(L) / static_cast<float>(NumLimbs) + Rng.FRandRange(-0.32f, 0.32f);
			const float AttachT = Rng.FRandRange(0.58f, 0.94f);
			const FVector Start = TrunkPos(AttachT);
			const float Len = H * (bHero ? Rng.FRandRange(0.30f, 0.43f) : Rng.FRandRange(0.24f, 0.36f));
			const float Spread = Rng.FRandRange(0.58f, 0.88f);
			const float UpT = Rng.FRandRange(0.42f, 0.74f);
			FVector Dir = SafeNormal(FVector(FMath::Cos(Ang) * Spread, FMath::Sin(Ang) * Spread, UpT), FVector::UpVector);
			const float RStart = R * ((AttachT > 0.85f) ? Rng.FRandRange(0.34f, 0.44f) : Rng.FRandRange(0.44f, 0.55f));
			const int32 LimbSec = ((L % 2) == 0) ? SecBark : SecLight;
			const int32 Sides = bHero ? 6 : 5;

			TArray<FVector> Pts;
			Pts.Add(Start);
			FVector Cur = Start;
			FVector D = Dir;
			const int32 Segs = 4;
			for (int32 I = 1; I <= Segs; ++I)
			{
				const float T = static_cast<float>(I) / static_cast<float>(Segs);
				D = SafeNormal(D + FVector(0.0f, 0.0f, 0.16f + 0.22f * T), FVector::UpVector);
				const float Kink = FMath::Sin(T * 4.0f + L * 1.9f + Seed) * 0.18f;
				D = SafeNormal(D + FVector(-D.Y * Kink, D.X * Kink, 0.0f), FVector::UpVector);
				Cur += D * (Len / static_cast<float>(Segs));
				Cur.Z -= Len * 0.030f * T * T;
				Pts.Add(Cur);
			}
			AddBranchTube(B, LimbSec, Pts, RStart, FMath::Max(0.008f, RStart * 0.15f), Sides, L * 1.7f + Seed);

			// 二级分叉 ×2
			for (int32 Sb = 0; Sb < 2; ++Sb)
			{
				const float TAttach = Rng.FRandRange(0.42f, 0.78f);
				const float AF = TAttach * static_cast<float>(Segs);
				const int32 SegI = FMath::Clamp(FMath::FloorToInt(AF), 0, Segs - 1);
				const float Frac = FMath::Clamp(AF - static_cast<float>(SegI), 0.0f, 1.0f);
				const FVector SStart = FMath::Lerp(Pts[SegI], Pts[SegI + 1], Frac);
				const float SideSign = (Sb == 0) ? 1.0f : -1.0f;
				const float Ang2 = Ang + SideSign * Rng.FRandRange(0.55f, 1.05f);
				const float SubLen = Len * Rng.FRandRange(0.42f, 0.62f);
				const float SubSpread = Rng.FRandRange(0.55f, 0.95f);
				FVector SD = SafeNormal(FVector(FMath::Cos(Ang2) * SubSpread, FMath::Sin(Ang2) * SubSpread, Rng.FRandRange(0.50f, 0.88f)), FVector::UpVector);
				const float SubR = FMath::Max(0.011f, RStart * Rng.FRandRange(0.36f, 0.48f));
				const int32 SubSec = (((L + Sb) % 3) == 0) ? LimbSec : SecLight;

				TArray<FVector> SP;
				SP.Add(SStart);
				FVector SC = SStart;
				FVector SDc = SD;
				const int32 SubSegs = 3;
				for (int32 J = 1; J <= SubSegs; ++J)
				{
					const float T = static_cast<float>(J) / static_cast<float>(SubSegs);
					SDc = SafeNormal(SDc + FVector(0.0f, 0.0f, 0.30f * T), FVector::UpVector);
					const float K2 = FMath::Sin(T * 5.0f + Sb * 2.3f + L) * 0.26f;
					SDc = SafeNormal(SDc + FVector(-SDc.Y * K2, SDc.X * K2, 0.0f), FVector::UpVector);
					SC += SDc * (SubLen / static_cast<float>(SubSegs));
					SP.Add(SC);
				}
				AddBranchTube(B, SubSec, SP, SubR, 0.0065f, 4, Sb * 2.1f + L);

				// 末梢细枝 ×2
				for (int32 Tw = 0; Tw < 2; ++Tw)
				{
					const FVector TStart = (Tw == 0) ? FMath::Lerp(SP[0], SP[1], 0.75f) : SP[2];
					const float Ang3 = Ang2 + ((Tw == 0) ? 1.0f : -0.85f) * SideSign + Rng.FRandRange(-0.3f, 0.3f);
					const float TwLen = SubLen * Rng.FRandRange(0.34f, 0.55f);
					FVector TD = SafeNormal(FVector(FMath::Cos(Ang3) * 0.70f, FMath::Sin(Ang3) * 0.70f, Rng.FRandRange(0.45f, 0.90f)), FVector::UpVector);
					const FVector TMid = TStart + TD * (TwLen * 0.55f) + FVector(0.0f, 0.0f, TwLen * 0.06f);
					const FVector TEnd = TMid + SafeNormal(TD + FVector(0.0f, 0.0f, 0.35f), FVector::UpVector) * (TwLen * 0.45f);
					TArray<FVector> TP = { TStart, TMid, TEnd };
					AddBranchTube(B, SecLight, TP, FMath::Max(0.007f, SubR * 0.42f), 0.0038f, 3, Tw * 1.7f + Sb);
				}
			}
		}

		// 顶梢、细枝与折断面短桩
		{
			const FVector Top = TrunkPos(1.0f);
			const float LeaderLen = H * 0.42f;
			const FVector LD = SafeNormal(FVector(FMath::Cos(BendAng) * 0.25f, FMath::Sin(BendAng) * 0.25f, 1.0f), FVector::UpVector);
			const FVector L1 = Top + LD * (LeaderLen * 0.45f);
			const FVector L2 = L1 + SafeNormal(LD + FVector(0.12f * FMath::Cos(LeanAng + 1.2f), 0.12f * FMath::Sin(LeanAng + 1.2f), 0.30f), FVector::UpVector) * (LeaderLen * 0.55f);
			TArray<FVector> LP = { Top, L1, L2 };
			AddBranchTube(B, bHero ? SecLight : SecBark, LP, R * 0.34f, 0.010f, 5, Seed + 9.0f);
			for (int32 Tw = 0; Tw < 3; ++Tw)
			{
				const float A3 = BendAng + 1.2f + (static_cast<float>(Tw) - 1.0f) * 1.1f + Rng.FRandRange(-0.25f, 0.25f);
				const float TLen = H * Rng.FRandRange(0.10f, 0.17f);
				const FVector TS = (Tw == 0) ? Top : L1;
				FVector TD = SafeNormal(FVector(FMath::Cos(A3) * 0.62f, FMath::Sin(A3) * 0.62f, 0.78f), FVector::UpVector);
				const FVector TM = TS + TD * (TLen * 0.55f) + FVector(0.0f, 0.0f, TLen * 0.05f);
				const FVector TE = TM + SafeNormal(TD + FVector(0.0f, 0.0f, 0.42f), FVector::UpVector) * (TLen * 0.45f);
				TArray<FVector> TP = { TS, TM, TE };
				AddBranchTube(B, SecLight, TP, R * 0.12f, 0.0035f, 3, Tw * 1.3f + Seed);
			}
			if (bHero)
			{
				for (int32 St = 0; St < 2; ++St)
				{
					const float StT = (St == 0) ? 0.72f : 0.86f;
					const float StA = BaseAng + 1.35f + static_cast<float>(St) * 2.4f;
					const FVector SS = TrunkPos(StT);
					const FVector SD(FMath::Cos(StA) * 0.80f, FMath::Sin(StA) * 0.80f, 0.42f);
					const float SLen = H * (St == 0 ? 0.10f : 0.075f);
					TArray<FVector> SP2 = { SS, SS + SafeNormal(SD, FVector::UpVector) * SLen };
					AddBranchTube(B, SecBark, SP2, R * 0.20f, R * 0.13f, 5, St * 2.0f + Seed);
				}
			}
		}
	}

	// ========================================================================
	// 运行时表现状态（静态弱引用表；BuildWorld 时清理旧条目）
	// ========================================================================

	struct FFigureRig
	{
		int32 Style = 0;
		TWeakObjectPtr<USceneComponent> ChestPivot;
		TWeakObjectPtr<USceneComponent> HeadPivot;
		TWeakObjectPtr<USceneComponent> CloakPivot;
		TWeakObjectPtr<USceneComponent> BoxPivot;
		TWeakObjectPtr<USceneComponent> ShieldArmPivot;
		FRotator ChestBaseRot = FRotator::ZeroRotator;
		FRotator HeadBaseRot = FRotator::ZeroRotator;
		FRotator CloakBaseRot = FRotator::ZeroRotator;
		FRotator BoxBaseRot = FRotator::ZeroRotator;
		FRotator ShieldArmBaseRot = FRotator::ZeroRotator;
		float Phase = 0.0f;
		float BreathRate = 1.3f;
		float BreathAmp = 1.0f;
		float CloakWindAmp = 0.0f;
		float ArmWindAmp = 0.0f;
		float HeadScanAmp = 1.0f;
	};

	struct FFireExtra
	{
		TWeakObjectPtr<USceneComponent> Root;
		TWeakObjectPtr<USceneComponent> Ember;
		TWeakObjectPtr<UProceduralMeshComponent> FlameMesh;
		TWeakObjectPtr<UProceduralMeshComponent> SmokeMesh;
		TArray<TWeakObjectPtr<UMaterialInstanceDynamic>> EmberMIDs;
		FVector RootLocCm = FVector::ZeroVector;
		FVector EmberBaseLocCm = FVector::ZeroVector;
		float Phase = 0.0f;
		float SizeM = 1.0f;
		float Vis = 0.0f;
		int32 StyleId = 0;
		bool bLit = false;
		bool bHasEmber = false;
		bool bHasDynamicFlame = false;
		bool bHasDynamicSmoke = false;
		bool bSuppressLegacyVisual = false;
	};

	struct FSparkSlot
	{
		int32 InstanceIndex = -1;
		int32 FireIndex = -1;
		float Phase = 0.0f;
		float Speed = 0.4f;
		float RiseM = 1.1f;
		float DriftM = 0.4f;
		float SizeM = 0.025f;
		float RadiusM = 0.05f;
		float Spin = 1.0f;
	};

	struct FDirectorExtras
	{
		TArray<FFigureRig> Figures;
		TArray<FFireExtra> Fires;
		TArray<FSparkSlot> Sparks;
		TWeakObjectPtr<UInstancedStaticMeshComponent> SparkISM;
	};

	inline TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FDirectorExtras>& ExtrasMap()
	{
		static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FDirectorExtras> Map;
		return Map;
	}

	inline FDirectorExtras& GetExtras(AThreeBodyWorldDirector* Director)
	{
		const TWeakObjectPtr<AThreeBodyWorldDirector> Key(Director);
		return ExtrasMap().FindOrAdd(Key);
	}

	inline FDirectorExtras* FindExtras(AThreeBodyWorldDirector* Director)
	{
		if (!Director) return nullptr;
		return ExtrasMap().Find(TWeakObjectPtr<AThreeBodyWorldDirector>(Director));
	}

	inline void ResetExtras(AThreeBodyWorldDirector* Director)
	{
		TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, FDirectorExtras>& Map = ExtrasMap();
		for (auto It = Map.CreateIterator(); It; ++It)
		{
			if (!It.Key().IsValid() || It.Key().Get() == Director)
			{
				It.RemoveCurrent();
			}
		}
		Map.Add(TWeakObjectPtr<AThreeBodyWorldDirector>(Director), FDirectorExtras());
	}

	inline void PrepareFireExtras(AThreeBodyWorldDirector* Director, int32 NumFires)
	{
		FDirectorExtras& Ex = GetExtras(Director);
		Ex.Fires.Reset();
		Ex.Fires.SetNum(NumFires);
		Ex.Sparks.Reset();
		Ex.SparkISM = nullptr;
	}

	inline void RegisterFireExtra(AThreeBodyWorldDirector* Director, int32 FireIndex, USceneComponent* Root, float Phase, float SizeM, bool bLit)
	{
		FDirectorExtras& Ex = GetExtras(Director);
		if (!Ex.Fires.IsValidIndex(FireIndex))
		{
			if (FireIndex < 0) return;
			Ex.Fires.SetNum(FireIndex + 1);
		}
		FFireExtra& F = Ex.Fires[FireIndex];
		F.Root = Root;
		F.RootLocCm = Root ? Root->GetComponentLocation() : FVector::ZeroVector;
		F.Phase = Phase;
		F.SizeM = SizeM;
		F.bLit = bLit;
	}

	inline void RegisterFireEmber(AThreeBodyWorldDirector* Director, int32 FireIndex, USceneComponent* Ember, const FVector& BaseLocCm)
	{
		FDirectorExtras& Ex = GetExtras(Director);
		if (Ex.Fires.IsValidIndex(FireIndex))
		{
			FFireExtra& F = Ex.Fires[FireIndex];
			F.Ember = Ember;
			F.EmberBaseLocCm = BaseLocCm;
			F.bHasEmber = (Ember != nullptr);
		}
	}

	inline void SetLegacyFireSuppressed(AThreeBodyWorldDirector* Director, int32 FireIndex, bool bSuppress)
	{
		if (FDirectorExtras* Ex = FindExtras(Director))
		{
			if (Ex->Fires.IsValidIndex(FireIndex))
			{
				FFireExtra& F = Ex->Fires[FireIndex];
				F.bSuppressLegacyVisual = bSuppress;
				if (bSuppress)
				{
					if (UProceduralMeshComponent* Fl = F.FlameMesh.Get()) Fl->SetVisibility(false);
					if (UProceduralMeshComponent* Sm = F.SmokeMesh.Get()) Sm->SetVisibility(false);
				}
			}
		}
	}

	inline void SetFireEmberVisible(AThreeBodyWorldDirector* Director, int32 FireIndex, bool bLit)
	{
		if (FDirectorExtras* Ex = FindExtras(Director))
		{
			if (Ex->Fires.IsValidIndex(FireIndex))
			{
				FFireExtra& F = Ex->Fires[FireIndex];
				F.bLit = bLit;
				if (USceneComponent* E = F.Ember.Get())
				{
					E->SetVisibility(bLit, true);
					if (bLit) E->SetRelativeLocation(F.EmberBaseLocCm);
				}
			}
		}
	}

	constexpr int32 FireFlameRows = 8;
	constexpr int32 FireSmokeRows = 10;

	inline FVector FireWindDirXY()
	{
		// 与 ThreeBodyFireLogic::FireWindDir2D 一致：西北风 → 东南（+X 东，+Y 南）
		return FVector(0.80f, 0.60f, 0.0f);
	}

	inline int32 FireFlameRibbonCount(int32 StyleId)
	{
		return (StyleId == 0) ? 10 : ((StyleId == 1) ? 6 : 7);
	}

	inline int32 FireSmokeRibbonCount(int32 StyleId)
	{
		return (StyleId == 0) ? 3 : 2;
	}

	inline FLinearColor FireTriColor(float T, const FLinearColor& A, const FLinearColor& B, const FLinearColor& C)
	{
		if (T <= 0.45f) return FMath::Lerp(A, B, FMath::Clamp(T / 0.45f, 0.0f, 1.0f));
		return FMath::Lerp(B, C, FMath::Clamp((T - 0.45f) / 0.55f, 0.0f, 1.0f));
	}

	struct FFireFlameSpec
	{
		float X, Y, HalfW, Height, Lean, Phase;
		bool bCore;
	};

	inline int32 BuildFlameSpecs(int32 StyleId, FFireFlameSpec* Out)
	{
		int32 N = 0;
		auto Add = [&](float X, float Y, float HalfW, float Height, float Lean, float Phase, bool bCore)
		{
			FFireFlameSpec& S = Out[N++];
			S.X = X; S.Y = Y; S.HalfW = HalfW; S.Height = Height; S.Lean = Lean; S.Phase = Phase; S.bCore = bCore;
		};
		if (StyleId == 0)
		{
			// 7 股外焰：中心主焰 + 左右/前后错落副焰 + 低矮火舌，宽窄高低不一，任意机位都有多股轮廓
			Add(0.000f, 0.000f, 0.148f, 1.00f, 0.55f, 0.0f, false);
			Add(0.005f, 0.150f, 0.082f, 0.72f, 0.68f, 1.3f, false);
			Add(-0.005f, -0.150f, 0.086f, 0.79f, 0.48f, 2.6f, false);
			Add(0.150f, 0.010f, 0.084f, 0.65f, 0.75f, 3.7f, false);
			Add(-0.150f, -0.010f, 0.084f, 0.69f, 0.52f, 4.8f, false);
			Add(0.115f, 0.115f, 0.066f, 0.51f, 0.85f, 0.8f, false);
			Add(-0.105f, -0.115f, 0.070f, 0.56f, 0.58f, 5.7f, false);
			// 3 股亮芯：黄白热芯被外焰包裹
			Add(0.000f, 0.010f, 0.075f, 0.75f, 0.30f, 5.1f, true);
			Add(0.038f, -0.032f, 0.054f, 0.53f, 0.48f, 0.4f, true);
			Add(-0.042f, 0.032f, 0.058f, 0.58f, 0.42f, 3.0f, true);
		}
		else if (StyleId == 1)
		{
			Add(0.000f, 0.000f, 0.148f, 1.00f, 0.55f, 0.0f, false);
			Add(0.000f, 0.145f, 0.080f, 0.74f, 0.68f, 1.3f, false);
			Add(0.000f, -0.145f, 0.084f, 0.80f, 0.50f, 2.6f, false);
			Add(0.145f, 0.000f, 0.078f, 0.62f, 0.75f, 3.6f, false);
			Add(0.000f, 0.012f, 0.075f, 0.70f, 0.30f, 5.1f, true);
			Add(0.035f, -0.030f, 0.054f, 0.50f, 0.50f, 0.4f, true);
		}
		else
		{
			Add(0.000f, 0.000f, 0.148f, 1.00f, 0.55f, 0.0f, false);
			Add(0.000f, 0.150f, 0.082f, 0.74f, 0.68f, 1.3f, false);
			Add(0.000f, -0.150f, 0.084f, 0.80f, 0.50f, 2.6f, false);
			Add(0.150f, 0.000f, 0.080f, 0.64f, 0.75f, 3.7f, false);
			Add(-0.150f, 0.000f, 0.080f, 0.68f, 0.52f, 4.8f, false);
			Add(0.000f, 0.010f, 0.075f, 0.73f, 0.30f, 5.1f, true);
			Add(-0.040f, 0.020f, 0.056f, 0.54f, 0.42f, 3.0f, true);
		}
		return N;
	}

	struct FFireSmokeSpec
	{
		float X, Y, Width, Rise, Phase, Lean;
	};

	inline int32 BuildSmokeSpecs(int32 StyleId, FFireSmokeSpec* Out)
	{
		int32 N = 0;
		auto Add = [&](float X, float Y, float Width, float Rise, float Phase, float Lean)
		{
			FFireSmokeSpec& S = Out[N++];
			S.X = X; S.Y = Y; S.Width = Width; S.Rise = Rise; S.Phase = Phase; S.Lean = Lean;
		};
		if (StyleId == 0)
		{
			Add(0.00f, 0.00f, 0.86f, 1.00f, 0.0f, 1.00f);
			Add(0.10f, -0.085f, 0.64f, 0.82f, 2.1f, 0.86f);
			Add(-0.08f, 0.095f, 0.56f, 0.70f, 4.3f, 0.76f);
		}
		else
		{
			Add(0.00f, 0.00f, 0.70f, 0.78f, 0.0f, 1.00f);
			Add(0.05f, -0.035f, 0.50f, 0.58f, 2.6f, 0.84f);
		}
		return N;
	}

	inline UProceduralMeshComponent* CreateFireVisualPMC(UObject* Outer, USceneComponent* Parent, int32 SortPriority)
	{
		if (!Outer || !Parent) return nullptr;
		UProceduralMeshComponent* PMC = NewObject<UProceduralMeshComponent>(Outer);
		if (!PMC) return nullptr;
		PMC->SetMobility(EComponentMobility::Movable);
		PMC->SetupAttachment(Parent);
		PMC->RegisterComponent();
		PMC->bUseAsyncCooking = false;
		PMC->bUseComplexAsSimpleCollision = false;
		PMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PMC->SetGenerateOverlapEvents(false);
		PMC->SetCastShadow(false);
		PMC->SetReceivesDecals(false);
		PMC->SetTranslucentSortPriority(SortPriority);
		PMC->SetRelativeLocation(FVector::ZeroVector);
		return PMC;
	}

	inline void InitFireRibbonMesh(UProceduralMeshComponent* PMC, UMaterialInterface* Mat, int32 NumRibbons, int32 Rows)
	{
		if (!PMC || !Mat) return;
		const int32 RibbonVerts = Rows * 3;
		const int32 VCount = NumRibbons * RibbonVerts;
		TArray<FVector> Verts;
		Verts.SetNumZeroed(VCount);
		TArray<FVector> Normals;
		Normals.Init(FVector(0.0f, 0.0f, 1.0f), VCount);
		TArray<FVector2D> UVs;
		UVs.SetNumZeroed(VCount);
		TArray<FLinearColor> Colors;
		Colors.Init(FLinearColor(1.0f, 1.0f, 1.0f, 0.0f), VCount);
		TArray<FProcMeshTangent> Tangents;
		Tangents.Init(FProcMeshTangent(1.0f, 0.0f, 0.0f), VCount);
		TArray<int32> Tris;
		Tris.Reserve(NumRibbons * (Rows - 1) * 4);
		for (int32 R = 0; R < NumRibbons; ++R)
		{
			const int32 Base = R * RibbonVerts;
			for (int32 Row = 0; Row < Rows - 1; ++Row)
			{
				for (int32 C = 0; C < 2; ++C)
				{
					const int32 A = Base + Row * 3 + C;
					const int32 B = Base + (Row + 1) * 3 + C;
					const int32 Cc = Base + Row * 3 + C + 1;
					const int32 D = Base + (Row + 1) * 3 + C + 1;
					Tris.Add(A); Tris.Add(B); Tris.Add(Cc);
					Tris.Add(Cc); Tris.Add(B); Tris.Add(D);
				}
			}
		}
		PMC->CreateMeshSection_LinearColor(0, Verts, Tris, Normals, UVs, Colors, Tangents, false, false);
		PMC->SetMaterial(0, Mat);
	}

	template <typename TRegister>
	inline void SetupDynamicFire(UObject* Outer, FDirectorExtras& Ex, int32 FireIndex, USceneComponent* Root, int32 StyleId, float SizeM, float Phase, bool bLit,
		UMaterialInterface* FlameMat, UMaterialInterface* SmokeMat, UProceduralMeshComponent* EmberComp, TRegister&& Register)
	{
		if (!Ex.Fires.IsValidIndex(FireIndex) || !Root || !FlameMat) return;
		FFireExtra& F = Ex.Fires[FireIndex];
		F.StyleId = StyleId;
		F.Vis = bLit ? 1.0f : 0.0f;

		UProceduralMeshComponent* FlamePMC = CreateFireVisualPMC(Outer, Root, 8);
		if (FlamePMC)
		{
			InitFireRibbonMesh(FlamePMC, FlameMat, FireFlameRibbonCount(StyleId), FireFlameRows);
			FlamePMC->SetVisibility(bLit);
			Register(FlamePMC);
			F.FlameMesh = FlamePMC;
			F.bHasDynamicFlame = true;
		}
		if (SmokeMat)
		{
			UProceduralMeshComponent* SmokePMC = CreateFireVisualPMC(Outer, Root, 5);
			if (SmokePMC)
			{
				InitFireRibbonMesh(SmokePMC, SmokeMat, FireSmokeRibbonCount(StyleId), FireSmokeRows);
				SmokePMC->SetVisibility(bLit);
				Register(SmokePMC);
				F.SmokeMesh = SmokePMC;
				F.bHasDynamicSmoke = true;
			}
		}
		if (EmberComp && FlameMat)
		{
			const FLinearColor Tints[3] = {
				FLinearColor(1.0f, 0.58f, 0.16f, 1.0f),
				FLinearColor(1.0f, 0.33f, 0.055f, 1.0f),
				FLinearColor(0.72f, 0.12f, 0.025f, 1.0f) };
			for (int32 S = 0; S < 3; ++S)
			{
				UMaterialInstanceDynamic* M = UMaterialInstanceDynamic::Create(FlameMat, Outer);
				if (!M) continue;
				M->SetVectorParameterValue(FName(TEXT("Tint")), Tints[S]);
				M->SetScalarParameterValue(FName(TEXT("Intensity")), 1.45f);
				M->SetScalarParameterValue(FName(TEXT("OpacityScale")), 1.25f);
				EmberComp->SetMaterial(S, M);
				F.EmberMIDs.Add(TWeakObjectPtr<UMaterialInstanceDynamic>(M));
			}
		}
	}

	inline void UpdateFlameMesh(FFireExtra& F, float Time, const FVector& ToCamXY, const FVector& RightXY)
	{
		UProceduralMeshComponent* PMC = F.FlameMesh.Get();
		if (!PMC) return;
		const int32 NumRibbons = FireFlameRibbonCount(F.StyleId);
		const int32 VCount = NumRibbons * FireFlameRows * 3;
		TArray<FVector> Verts; Verts.SetNumUninitialized(VCount);
		TArray<FVector> Normals; Normals.SetNumUninitialized(VCount);
		TArray<FVector2D> UVs; UVs.SetNumUninitialized(VCount);
		TArray<FLinearColor> Colors; Colors.SetNumUninitialized(VCount);
		TArray<FProcMeshTangent> Tangents; Tangents.SetNumUninitialized(VCount);

		FFireFlameSpec Specs[10];
		const int32 NumSpecs = FMath::Min(NumRibbons, BuildFlameSpecs(F.StyleId, Specs));
		const float Scale = F.SizeM / 1.62f;
		const float BaseH = F.SizeM * 0.68f;
		const float BaseZ = (F.StyleId == 0) ? 0.085f : ((F.StyleId == 1) ? 0.025f : 0.055f);
		const float Env = FireEnvelope(Time, F.Phase);
		const float Gust = FireGust(Time, F.Phase);
		const FVector Wind = FireWindDirXY();
		const FVector CamNormal(-ToCamXY.X, -ToCamXY.Y, 0.0f);
		const FLinearColor OutCenter[3] = { FLinearColor(1.00f, 0.68f, 0.22f), FLinearColor(1.00f, 0.38f, 0.06f), FLinearColor(0.88f, 0.16f, 0.02f) };
		const FLinearColor OutEdge[3] = { FLinearColor(1.00f, 0.34f, 0.035f), FLinearColor(0.95f, 0.20f, 0.02f), FLinearColor(0.70f, 0.09f, 0.008f) };
		const FLinearColor CoreCenter[3] = { FLinearColor(1.00f, 0.90f, 0.55f), FLinearColor(1.00f, 0.68f, 0.20f), FLinearColor(1.00f, 0.40f, 0.07f) };
		const FLinearColor CoreEdge[3] = { FLinearColor(1.00f, 0.52f, 0.09f), FLinearColor(1.00f, 0.30f, 0.035f), FLinearColor(0.90f, 0.18f, 0.02f) };
		const float Vis = FMath::Clamp(F.Vis, 0.0f, 1.0f);

		for (int32 R = 0; R < NumSpecs; ++R)
		{
			const FFireFlameSpec& Sp = Specs[R];
			const float Ht = BaseH * Sp.Height * (0.93f + 0.075f * Env + 0.035f * FMath::Sin(Time * 2.9f + F.Phase + Sp.Phase * 0.8f));
			const float OffX = Sp.X * Scale, OffY = Sp.Y * Scale;
			const int32 BaseIdx = R * FireFlameRows * 3;
			for (int32 Row = 0; Row < FireFlameRows; ++Row)
			{
				const float T = static_cast<float>(Row) / static_cast<float>(FireFlameRows - 1);
				const float TPow = FMath::Pow(T, 1.55f);
				const float WindAmp = (0.235f + 0.052f * Gust + 0.025f * FMath::Sin(Time * 1.9f + F.Phase + Sp.Phase)) * Sp.Lean;
				const float SideSway = 0.042f * Ht * (0.70f * FMath::Sin(Time * 2.35f + F.Phase * 1.3f + Sp.Phase * 1.7f + T * 2.3f)
					+ 0.30f * FMath::Sin(Time * 4.10f + F.Phase * 0.7f + Sp.Phase)) * FMath::Pow(T, 1.35f);
				const float Scroll = 0.024f * Ht * FMath::Sin(Time * 3.6f + Sp.Phase * 2.1f + T * 4.2f) * FMath::Pow(T, 1.07f);
				FVector Center(OffX, OffY, BaseZ + Ht * T);
				Center += Wind * (Ht * WindAmp * TPow + Scroll);
				Center += RightXY * SideSway;
				const float Shape = FMath::Sin(PI * FMath::Pow(T, 0.64f));
				const float W = Sp.HalfW * Scale * (0.30f + 0.70f * Shape) * (0.90f + 0.10f * FMath::Sin(Time * 3.3f + Sp.Phase + T * 3.1f));
				const float AlphaProfile = FMath::SmoothStep(0.0f, 0.095f, T) * FMath::Pow(FMath::Max(0.0f, 1.0f - T), 0.72f);
				const float FlickBreath = 0.92f + 0.10f * Env + 0.035f * FMath::Sin(Time * 4.4f + Sp.Phase * 1.9f + T * 5.0f);
				const FLinearColor CenterCol = FireTriColor(T, Sp.bCore ? CoreCenter[0] : OutCenter[0], Sp.bCore ? CoreCenter[1] : OutCenter[1], Sp.bCore ? CoreCenter[2] : OutCenter[2]);
				const FLinearColor EdgeCol = FireTriColor(T, Sp.bCore ? CoreEdge[0] : OutEdge[0], Sp.bCore ? CoreEdge[1] : OutEdge[1], Sp.bCore ? CoreEdge[2] : OutEdge[2]);
				const float CenterA = (Sp.bCore ? 0.92f : 0.70f) * AlphaProfile * FlickBreath * Vis;
				const float EdgeA = (Sp.bCore ? 0.34f : 0.22f) * AlphaProfile * FlickBreath * Vis;
				for (int32 Col = 0; Col < 3; ++Col)
				{
					const float U = static_cast<float>(Col - 1);
					const int32 Idx = BaseIdx + Row * 3 + Col;
					Verts[Idx] = (Center + RightXY * (U * W)) * 100.0f;
					Normals[Idx] = CamNormal;
					UVs[Idx] = FVector2D(static_cast<float>(Col) * 0.5f, T);
					Tangents[Idx] = FProcMeshTangent(RightXY.X, RightXY.Y, 0.0f);
					const FLinearColor ColC = (Col == 1) ? CenterCol : EdgeCol;
					Colors[Idx] = FLinearColor(ColC.R, ColC.G, ColC.B, (Col == 1) ? CenterA : EdgeA);
				}
			}
		}
		PMC->UpdateMeshSection_LinearColor(0, Verts, Normals, UVs, Colors, Tangents, false);
	}

	inline void UpdateSmokeMesh(FFireExtra& F, float Time, const FVector& ToCamXY, const FVector& RightXY)
	{
		UProceduralMeshComponent* PMC = F.SmokeMesh.Get();
		if (!PMC) return;
		const int32 NumRibbons = FireSmokeRibbonCount(F.StyleId);
		const int32 VCount = NumRibbons * FireSmokeRows * 3;
		TArray<FVector> Verts; Verts.SetNumUninitialized(VCount);
		TArray<FVector> Normals; Normals.SetNumUninitialized(VCount);
		TArray<FVector2D> UVs; UVs.SetNumUninitialized(VCount);
		TArray<FLinearColor> Colors; Colors.SetNumUninitialized(VCount);
		TArray<FProcMeshTangent> Tangents; Tangents.SetNumUninitialized(VCount);

		FFireSmokeSpec Specs[3];
		const int32 NumSpecs = FMath::Min(NumRibbons, BuildSmokeSpecs(F.StyleId, Specs));
		const float Scale = F.SizeM / 1.62f;
		const float Rise = F.SizeM * 1.95f;
		const float BaseZ = (F.StyleId == 0) ? 0.085f : ((F.StyleId == 1) ? 0.025f : 0.055f);
		const float StartZ = BaseZ + F.SizeM * 0.68f * 0.94f;
		const float Gust = FireGust(Time, F.Phase);
		const FVector Wind = FireWindDirXY();
		const FVector CamNormal(-ToCamXY.X, -ToCamXY.Y, 0.0f);
		const FLinearColor BottomCol(0.16f, 0.13f, 0.11f, 1.0f);
		const FLinearColor MidCol(0.20f, 0.20f, 0.23f, 1.0f);
		const FLinearColor TopCol(0.32f, 0.34f, 0.38f, 1.0f);
		const float Vis = FMath::Clamp(F.Vis, 0.0f, 1.0f);

		for (int32 R = 0; R < NumSpecs; ++R)
		{
			const FFireSmokeSpec& Sp = Specs[R];
			const float RibbonRise = Rise * Sp.Rise;
			const int32 BaseIdx = R * FireSmokeRows * 3;
			for (int32 Row = 0; Row < FireSmokeRows; ++Row)
			{
				const float T = static_cast<float>(Row) / static_cast<float>(FireSmokeRows - 1);
				const float Drift = RibbonRise * (0.50f + 0.10f * Gust) * Sp.Lean * FMath::Pow(T, 1.05f);
				const float Wave = RibbonRise * 0.145f * Sp.Lean
					* (0.68f * FMath::Sin(Time * 0.72f + F.Phase + Sp.Phase + T * 3.8f)
						+ 0.32f * FMath::Sin(Time * 1.29f + Sp.Phase * 1.9f + F.Phase * 0.5f + T * 6.5f)) * FMath::Pow(T, 1.05f);
				const float Billow = RibbonRise * 0.030f * FMath::Sin(Time * 1.55f + Sp.Phase * 1.7f + T * 5.4f) * T;
				FVector Center(Sp.X * Scale, Sp.Y * Scale, StartZ + RibbonRise * T);
				Center += Wind * (Drift + Billow);
				Center += RightXY * Wave;
				const float W = Scale * Sp.Width * (0.042f + 0.30f * FMath::Pow(T, 0.82f)) * (0.86f + 0.14f * FMath::Sin(Time * 0.85f + Sp.Phase + F.Phase + T * 2.0f));
				const float AlphaProfile = FMath::SmoothStep(0.03f, 0.14f, T) * (1.0f - FMath::SmoothStep(0.62f, 1.0f, T));
				const float Density = FMath::Clamp(0.72f + 0.36f * FMath::Sin(Time * 1.05f + F.Phase * 0.7f + Sp.Phase + T * 8.5f + 0.9f * FMath::Sin(T * 10.0f + Time * 0.33f)), 0.18f, 1.15f);
				const float CenterA = (0.250f + 0.040f * FMath::Sin(Time * 1.25f + Sp.Phase * 1.3f + F.Phase)) * AlphaProfile * Density * Vis;
				const FLinearColor Col = (T < 0.45f)
					? FMath::Lerp(BottomCol, MidCol, FMath::Clamp(T / 0.45f, 0.0f, 1.0f))
					: FMath::Lerp(MidCol, TopCol, FMath::Clamp((T - 0.45f) / 0.55f, 0.0f, 1.0f));
				for (int32 ColIdx = 0; ColIdx < 3; ++ColIdx)
				{
					const float U = static_cast<float>(ColIdx - 1);
					const int32 Idx = BaseIdx + Row * 3 + ColIdx;
					Verts[Idx] = (Center + RightXY * (U * W)) * 100.0f;
					Normals[Idx] = CamNormal;
					UVs[Idx] = FVector2D(static_cast<float>(ColIdx) * 0.5f, T);
					Tangents[Idx] = FProcMeshTangent(RightXY.X, RightXY.Y, 0.0f);
					Colors[Idx] = FLinearColor(Col.R, Col.G, Col.B, (ColIdx == 1) ? CenterA : 0.0f);
				}
			}
		}
		PMC->UpdateMeshSection_LinearColor(0, Verts, Normals, UVs, Colors, Tangents, false);
	}

	inline void SetupSparks(AThreeBodyWorldDirector* Director, UInstancedStaticMeshComponent* ISM, const TArray<int32>& CampfireIndices)
	{
		FDirectorExtras& Ex = GetExtras(Director);
		Ex.SparkISM = ISM;
		Ex.Sparks.Reset();
		if (!ISM) return;
		FRandomStream Rng(0x5FA2C7);
		const FTransform Hidden(FRotator::ZeroRotator, FVector(0.0f, 0.0f, -100000.0f), FVector(0.0001f));
		for (int32 FireIdx : CampfireIndices)
		{
			for (int32 K = 0; K < 18; ++K)
			{
				const int32 Inst = ISM->AddInstance(Hidden, false);
				FSparkSlot Slot;
				Slot.InstanceIndex = Inst;
				Slot.FireIndex = FireIdx;
				Slot.Phase = Rng.FRand();
				Slot.Speed = Rng.FRandRange(0.26f, 0.44f);
				Slot.RiseM = Rng.FRandRange(0.72f, 1.85f);
				Slot.DriftM = Rng.FRandRange(0.24f, 0.68f);
				Slot.SizeM = Rng.FRandRange(0.026f, 0.050f);
				Slot.RadiusM = Rng.FRandRange(0.040f, 0.100f);
				Slot.Spin = Rng.FRandRange(-2.4f, 2.4f);
				Ex.Sparks.Add(Slot);
			}
		}
	}

	/** 动态火焰/烟丝/余烬脉动 + 火星上升（同一 ISM 批量更新，每帧最后标脏一次）。 */
	inline void UpdateFireExtras(FDirectorExtras& Ex, float Time, float DeltaSeconds, const FVector& CamLocCm, bool bHasCamera)
	{
		const float Dt = FMath::Clamp(DeltaSeconds, 0.0f, 0.1f);
		for (FFireExtra& F : Ex.Fires)
		{
			const float TargetVis = F.bLit ? 1.0f : 0.0f;
			F.Vis = FMath::FInterpTo(F.Vis, TargetVis, Dt, F.bLit ? 5.5f : 7.5f);
			if (FMath::Abs(F.Vis - TargetVis) < 0.004f) F.Vis = TargetVis;

			if (F.bHasDynamicFlame || F.bHasDynamicSmoke)
			{
				const bool bShowDynamic = F.Vis > 0.012f && !F.bSuppressLegacyVisual;
				if (UProceduralMeshComponent* Fl = F.FlameMesh.Get())
				{
					if (Fl->IsVisible() != bShowDynamic) Fl->SetVisibility(bShowDynamic);
				}
				if (UProceduralMeshComponent* Sm = F.SmokeMesh.Get())
				{
					const bool bShowSmoke = bShowDynamic && F.Vis > 0.04f;
					if (Sm->IsVisible() != bShowSmoke) Sm->SetVisibility(bShowSmoke);
				}
				if (bShowDynamic && F.Root.IsValid())
				{
					const FVector Cam = bHasCamera ? CamLocCm : (F.RootLocCm + FVector(-620.0f, -120.0f, 180.0f));
					FVector ToCam = Cam - F.RootLocCm;
					ToCam.Z = 0.0f;
					if (!ToCam.Normalize()) ToCam = FVector(-1.0f, 0.0f, 0.0f);
					const FVector RightXY(-ToCam.Y, ToCam.X, 0.0f);
					if (F.bHasDynamicFlame && F.FlameMesh.IsValid()) UpdateFlameMesh(F, Time, ToCam, RightXY);
					if (F.bHasDynamicSmoke && F.Vis > 0.04f && F.SmokeMesh.IsValid()) UpdateSmokeMesh(F, Time, ToCam, RightXY);
				}
			}

			if (F.bHasEmber && F.bLit && F.EmberMIDs.Num() > 0)
			{
				const float EmberPulse = 0.78f + 0.32f * FireEnvelope(Time, F.Phase + 1.7f) + 0.07f * FMath::Sin(Time * 4.9f + F.Phase * 1.3f);
				for (int32 M = 0; M < F.EmberMIDs.Num(); ++M)
				{
					if (UMaterialInstanceDynamic* Mid = F.EmberMIDs[M].Get())
					{
						Mid->SetScalarParameterValue(FName(TEXT("Intensity")), (1.22f + 0.22f * static_cast<float>(M)) * EmberPulse);
					}
				}
			}

			if (!F.bHasEmber) continue;
			USceneComponent* E = F.Ember.Get();
			if (!E) continue;
			if (!F.bLit) continue;
			const float Fl = FireEnvelope(Time, F.Phase + 1.7f);
			const float Gust = FireGust(Time, F.Phase);
			const float S = 1.0f + 0.55f * (Fl - 0.90f) + 0.025f * Gust;
			E->SetRelativeScale3D(FVector(S, S, S * (0.95f + 1.20f * (Fl - 0.86f))));
			E->SetRelativeLocation(F.EmberBaseLocCm + FVector(Gust * 1.2f, -Gust * 0.8f, (Fl - 0.90f) * 8.0f));
		}

		UInstancedStaticMeshComponent* ISM = Ex.SparkISM.Get();
		if (!ISM || Ex.Sparks.Num() == 0) return;
		TArray<FTransform> Xfs;
		Xfs.SetNumUninitialized(Ex.Sparks.Num());
		const FVector WindDir = FireWindDirXY();
		const FVector WindPerp(-WindDir.Y, WindDir.X, 0.0f);
		for (int32 Idx = 0; Idx < Ex.Sparks.Num(); ++Idx)
		{
			const FSparkSlot& S = Ex.Sparks[Idx];
			const bool bValidFire = Ex.Fires.IsValidIndex(S.FireIndex) && Ex.Fires[S.FireIndex].Root.IsValid();
			if (bValidFire && Ex.Fires[S.FireIndex].bLit && Ex.Fires[S.FireIndex].Vis > 0.04f)
			{
				const FFireExtra& F = Ex.Fires[S.FireIndex];
				const float Cycle = Frac(Time * S.Speed + S.Phase);
				const float Life = FMath::Pow(Cycle, 0.88f);
				const float Env = FMath::Pow(FMath::Sin(PI * FMath::Clamp(Life, 0.0f, 1.0f)), 0.65f);
				const float SizeScale = F.SizeM / 1.62f;
				const float Ang = S.Phase * 2.0f * PI + Life * (3.2f + S.Spin) * PI;
				const float Radius = S.RadiusM * (0.55f + 0.85f * Life) * SizeScale;
				FVector Local = WindDir * ((0.05f + S.DriftM * FMath::Pow(Life, 1.45f)) * SizeScale);
				Local += WindPerp * (FMath::Cos(Ang) * Radius * 0.78f + 0.24f * S.DriftM * Life * SizeScale);
				Local += WindDir * (FMath::Sin(Ang) * Radius * 0.25f);
				Local.Z = 0.16f + S.RiseM * Life * SizeScale;
				const float Fl = FireEnvelope(Time, F.Phase);
				const float Sc = FMath::Max(0.0001f, S.SizeM * Env * (0.74f + 0.44f * Fl));
				const FRotator Rot(-38.0f * S.Spin * Life, 36.0f * S.Spin * Life, 22.0f * Life);
				Xfs[Idx] = FTransform(Rot, F.RootLocCm + Local * 100.0f, FVector(Sc, Sc, Sc * (1.5f + 1.2f * (1.0f - Life))));
			}
			else
			{
				const FVector Base = bValidFire ? (Ex.Fires[S.FireIndex].RootLocCm + FVector(0.0f, 0.0f, -40.0f)) : FVector(0.0f, 0.0f, -100000.0f);
				Xfs[Idx] = FTransform(FRotator::ZeroRotator, Base, FVector(0.0001f));
			}
		}
		// 实例按添加顺序 0..N-1 排列，一次批量提交 + 标脏
		ISM->BatchUpdateInstancesTransforms(0, Xfs, true, true, true);
	}

	/** 周文王与追随者的呼吸、巡视与披风 / 挡风手臂姿态（只改躯干以上枢轴，脚底与根节点不动）。 */
	inline void UpdateFigureRigs(FDirectorExtras& Ex, float Time)
	{
		for (FFigureRig& R : Ex.Figures)
		{
			const float Phase = R.Phase;
			const float Breath = FMath::Sin(Time * R.BreathRate + Phase);

			if (USceneComponent* Chest = R.ChestPivot.Get())
			{
				const float PitchBreath = 0.50f * Breath * R.BreathAmp; // 吸气时略挺胸
				const float RollBreath = 0.18f * FMath::Sin(Time * 0.53f + Phase * 0.7f) * R.BreathAmp;
				Chest->SetRelativeRotation(R.ChestBaseRot + FRotator(PitchBreath, 0.0f, RollBreath));
				const float Sxy = 1.0f + 0.0035f * Breath * R.BreathAmp;
				const float Sz = 1.0f + 0.0060f * Breath * R.BreathAmp;
				Chest->SetRelativeScale3D(FVector(Sxy, Sxy, Sz));
			}
			if (USceneComponent* Head = R.HeadPivot.Get())
			{
				const float Nod = (-0.9f * Breath + 0.35f * FMath::Sin(Time * 0.61f + Phase * 1.9f)) * R.BreathAmp;
				const float Scan = (2.4f * FMath::Sin(Time * 0.31f + Phase * 2.1f) + 0.8f * FMath::Sin(Time * 0.73f + Phase)) * R.HeadScanAmp;
				const float Tilt = 0.8f * FMath::Sin(Time * 0.47f + Phase * 1.3f) * R.HeadScanAmp;
				Head->SetRelativeRotation(R.HeadBaseRot + FRotator(Nod, Scan, Tilt));
			}
			if (USceneComponent* Cloak = R.CloakPivot.Get())
			{
				const float W = R.CloakWindAmp;
				const float Pitch = (1.6f + 1.9f * FMath::Sin(Time * 0.82f + Phase * 0.6f) + 0.7f * FMath::Sin(Time * 1.93f + Phase * 1.7f + 0.6f)) * W
					+ 0.45f * Breath * R.BreathAmp;
				const float Roll = (1.0f * FMath::Sin(Time * 0.57f + Phase * 1.2f) + 0.45f * FMath::Sin(Time * 1.41f + Phase * 0.4f)) * W;
				const float Yaw = 0.7f * FMath::Sin(Time * 0.44f + Phase * 1.6f + 1.2f) * W;
				Cloak->SetRelativeRotation(R.CloakBaseRot + FRotator(Pitch, Yaw, Roll));
			}
			if (USceneComponent* Box = R.BoxPivot.Get())
			{
				const float P = 0.5f * Breath * R.BreathAmp + 0.45f * FMath::Sin(Time * 0.91f + Phase);
				const float Rl = 0.75f * FMath::Sin(Time * 1.18f + Phase * 1.4f) + 0.25f * FMath::Sin(Time * 2.3f + Phase);
				Box->SetRelativeRotation(R.BoxBaseRot + FRotator(P, 0.0f, Rl));
			}
			if (USceneComponent* Arm = R.ShieldArmPivot.Get())
			{
				const float W = R.ArmWindAmp;
				const float Pitch = (1.1f * FMath::Sin(Time * 1.36f + Phase * 0.9f) + 0.5f * FMath::Sin(Time * 2.65f + Phase * 1.7f)) * W;
				const float Roll = (0.8f * FMath::Sin(Time * 0.77f + Phase * 1.1f) + 0.35f * FMath::Sin(Time * 1.8f + Phase)) * W;
				Arm->SetRelativeRotation(R.ShieldArmBaseRot + FRotator(Pitch, 0.0f, Roll));
			}
		}
	}
}
