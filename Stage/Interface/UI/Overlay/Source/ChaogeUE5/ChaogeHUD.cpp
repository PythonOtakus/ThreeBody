#include "ChaogeHUD.h"
#include "ChaogeGameMode.h"
#include "ChaogeCharacter.h"
#include "ChaogePlayerController.h"
#include "ChaogeMath.h"
#include "Generated/ChaogeWorldData.h"
#include "ChaogeUE5.h"

#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/Texture.h"
#include "Engine/Texture2D.h"
#include "TextureResource.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"

// ============================================================================
// 调色与基础工具：暖象牙白 / 矿金 / 冷青，极少量深墨用于可读性羽化
// ============================================================================
namespace
{
	const FLinearColor ColInkDeep = Chaoge::FromHex(0x050D0F);
	const FLinearColor ColInk = Chaoge::FromHex(0x0B181A);
	const FLinearColor ColIvory = Chaoge::FromHex(0xEFE5CF);
	const FLinearColor ColIvoryDim = Chaoge::FromHex(0xC7BCA4);
	const FLinearColor ColGold = Chaoge::FromHex(0xC9A15F);
	const FLinearColor ColGoldBright = Chaoge::FromHex(0xE9CD92);
	const FLinearColor ColCyan = Chaoge::FromHex(0x8CC9CE);
	const FLinearColor ColCyanDeep = Chaoge::FromHex(0x4D959C);
	const FLinearColor ColPatina = Chaoge::FromHex(0x6CA29A);
	const FLinearColor ColGood = Chaoge::FromHex(0xA6CCB7);
	const FLinearColor ColWarn = Chaoge::FromHex(0xE2A75C);
	const FLinearColor ColDanger = Chaoge::FromHex(0xD97058);
	const FLinearColor ColWarmBronze = Chaoge::FromHex(0x8B6A3E);

	inline float Clamp01(float V) { return FMath::Clamp(V, 0.0f, 1.0f); }
	inline float EaseInOut(float T) { T = Clamp01(T); return T * T * (3.0f - 2.0f * T); }
	inline float EaseOutCubic(float T) { T = Clamp01(T); const float Q = 1.0f - T; return 1.0f - Q * Q * Q; }
	inline float Deg(float D) { return D * (PI / 180.0f); }

	inline FLinearColor Tone(const FLinearColor& C, float Alpha)
	{
		return FLinearColor(C.R, C.G, C.B, C.A * Alpha);
	}

	inline FLinearColor MixColor(const FLinearColor& A, const FLinearColor& B, float T)
	{
		T = Clamp01(T);
		return FLinearColor(FMath::Lerp(A.R, B.R, T), FMath::Lerp(A.G, B.G, T), FMath::Lerp(A.B, B.B, T), FMath::Lerp(A.A, B.A, T));
	}

	FString LetterOf(TCHAR C)
	{
		FString S;
		S.AppendChar(C);
		return S;
	}

	FString TrimSpaces(const FString& S)
	{
		int32 A = 0;
		int32 B = S.Len();
		while (A < B && (S[A] == TEXT(' ') || S[A] == TEXT('\t') || S[A] == TEXT('\r'))) ++A;
		while (B > A && (S[B - 1] == TEXT(' ') || S[B - 1] == TEXT('\t') || S[B - 1] == TEXT('\r'))) --B;
		return S.Mid(A, B - A);
	}

	bool IsAsciiWordChar(TCHAR C)
	{
		return (C >= TEXT('0') && C <= TEXT('9')) || (C >= TEXT('A') && C <= TEXT('Z')) || (C >= TEXT('a') && C <= TEXT('z'))
			|| C == TEXT('+') || C == TEXT('-') || C == TEXT('/') || C == TEXT('.') || C == TEXT('%') || C == TEXT(':') || C == TEXT('_');
	}

	bool IsClosingPunct(TCHAR C)
	{
		return C == TEXT('，') || C == TEXT('。') || C == TEXT('、') || C == TEXT('；') || C == TEXT('：')
			|| C == TEXT('！') || C == TEXT('？') || C == TEXT('）') || C == TEXT('】') || C == TEXT('》') || C == TEXT('”');
	}

	FLinearColor SkyTone(EChaogeSky Sky)
	{
		switch (Sky)
		{
		case EChaogeSky::Night: return ColCyan;
		case EChaogeSky::Heat: return ColWarn;
		case EChaogeSky::Blue: return MixColor(ColCyan, ColIvory, 0.35f);
		default: return ColGoldBright;
		}
	}

	FLinearColor WarmTone(float Warmth)
	{
		if (Warmth < 25.0f) return ColDanger;
		if (Warmth < 55.0f) return ColWarn;
		return ColGoldBright;
	}

	FLinearColor HeatTone(float Heat)
	{
		if (Heat > 65.0f) return ColDanger;
		if (Heat > 30.0f) return ColWarn;
		return ColCyan;
	}

	float ComputeUiScale(float SH)
	{
		return FMath::Clamp(SH / 720.0f, 0.85f, 1.5f);
	}

	// ========================================================================
	// FUI：对 AHUD Canvas 的薄封装。所有颜色透明度 = 颜色自身 A * 元素 Alpha * GAlpha。
	// 线宽按 U 缩放，小分辨率不低于 0.75px，大分辨率保持细线质感。
	// ========================================================================
	struct FUI
	{
		AHUD* Hud = nullptr;
		UCanvas* Canvas = nullptr;
		UFont* Font = nullptr;
		float SW = 1280.0f;
		float SH = 720.0f;
		float U = 1.0f;
		float GAlpha = 1.0f;
		float Time = 0.0f;
		TMap<FString, TArray<FString>>* WrapCache = nullptr;

		void Init(AHUD* InHud, UCanvas* InCanvas, float InAlpha, float InU, float InTime, TMap<FString, TArray<FString>>* InCache)
		{
			Hud = InHud;
			Canvas = InCanvas;
			SW = InCanvas ? static_cast<float>(InCanvas->SizeX) : 1280.0f;
			SH = InCanvas ? static_cast<float>(InCanvas->SizeY) : 720.0f;
			U = FMath::Max(0.5f, InU);
			GAlpha = Clamp01(InAlpha);
			Time = InTime;
			WrapCache = InCache;
			Font = nullptr;
			if (GEngine)
			{
				Font = GEngine->GetMediumFont();
				if (!Font) Font = GEngine->GetLargeFont();
				if (!Font) Font = GEngine->GetSmallFont();
			}
		}

		bool CanDraw(float Alpha) const
		{
			return Hud != nullptr && Canvas != nullptr && Font != nullptr && GAlpha > 0.002f && Alpha > 0.002f;
		}

		FLinearColor Mul(const FLinearColor& C, float Alpha) const
		{
			return FLinearColor(C.R, C.G, C.B, C.A * Alpha * GAlpha);
		}

		void Rect(const FLinearColor& C, float X, float Y, float W, float H, float Alpha = 1.0f) const
		{
			if (!CanDraw(Alpha) || W <= 0.0f || H <= 0.0f) return;
			Hud->DrawRect(Mul(C, Alpha), X, Y, W, H);
		}

		void LinePx(float X1, float Y1, float X2, float Y2, const FLinearColor& C, float ThickPx, float Alpha = 1.0f) const
		{
			if (!CanDraw(Alpha)) return;
			Hud->DrawLine(X1, Y1, X2, Y2, Mul(C, Alpha), FMath::Max(0.5f, ThickPx));
		}

		void Line(float X1, float Y1, float X2, float Y2, const FLinearColor& C, float Thick = 1.0f, float Alpha = 1.0f) const
		{
			LinePx(X1, Y1, X2, Y2, C, FMath::Max(0.75f, Thick * U), Alpha);
		}

		void Arc(float Cx, float Cy, float R, float A0, float A1, const FLinearColor& C, float Thick = 1.2f, float Alpha = 1.0f, int32 Segments = 0) const
		{
			if (!CanDraw(Alpha) || R <= 0.0f) return;
			const float Span = FMath::Abs(A1 - A0);
			if (Span < 0.0005f) return;
			const int32 N = Segments > 0 ? Segments : FMath::Clamp(FMath::CeilToInt(Span / (2.0f * PI) * 28.0f), 4, 48);
			FVector2D Prev(Cx + FMath::Cos(A0) * R, Cy + FMath::Sin(A0) * R);
			for (int32 I = 1; I <= N; ++I)
			{
				const float A = A0 + (A1 - A0) * static_cast<float>(I) / static_cast<float>(N);
				const FVector2D P(Cx + FMath::Cos(A) * R, Cy + FMath::Sin(A) * R);
				Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(P.X), static_cast<float>(P.Y), C, Thick, Alpha);
				Prev = P;
			}
		}

		void Ring(float Cx, float Cy, float R, const FLinearColor& C, float Thick = 1.2f, float Alpha = 1.0f, int32 Segments = 28) const
		{
			Arc(Cx, Cy, R, 0.0f, 2.0f * PI, C, Thick, Alpha, Segments);
		}

		void Disc(float Cx, float Cy, float R, const FLinearColor& C, float Alpha = 1.0f) const
		{
			if (!CanDraw(Alpha) || R <= 0.25f) return;
			const FLinearColor CA = Mul(C, Alpha);
			if (R <= 2.3f)
			{
				Hud->DrawLine(Cx - R, Cy, Cx + R, Cy, CA, R * 1.6f);
				Hud->DrawLine(Cx, Cy - R, Cx, Cy + R, CA, R * 1.6f);
			}
			else
			{
				// 10 段粗弧 + 十字填充即可得到平滑实心圆，避免每个圆徽生成近 20 个线段项
				Arc(Cx, Cy, R * 0.84f, 0.0f, 2.0f * PI, C, (R * 1.82f) / FMath::Max(0.75f, U), Alpha, 10);
				LinePx(Cx - R * 0.72f, Cy, Cx + R * 0.72f, Cy, C, R * 1.5f, Alpha);
				LinePx(Cx, Cy - R * 0.72f, Cx, Cy + R * 0.72f, C, R * 1.5f, Alpha);
			}
		}

		void Polyline(const FVector2D* Pts, int32 Count, const FLinearColor& C, float Thick = 1.2f, float Alpha = 1.0f, bool bClosed = false) const
		{
			if (!Pts || Count < 2) return;
			for (int32 I = 0; I < Count - 1; ++I)
			{
				Line(static_cast<float>(Pts[I].X), static_cast<float>(Pts[I].Y), static_cast<float>(Pts[I + 1].X), static_cast<float>(Pts[I + 1].Y), C, Thick, Alpha);
			}
			if (bClosed)
			{
				Line(static_cast<float>(Pts[Count - 1].X), static_cast<float>(Pts[Count - 1].Y), static_cast<float>(Pts[0].X), static_cast<float>(Pts[0].Y), C, Thick, Alpha);
			}
		}

		void Diamond(float Cx, float Cy, float R, const FLinearColor& C, float Thick = 0.9f, float Alpha = 1.0f) const
		{
			Line(Cx, Cy - R, Cx + R, Cy, C, Thick, Alpha);
			Line(Cx + R, Cy, Cx, Cy + R, C, Thick, Alpha);
			Line(Cx, Cy + R, Cx - R, Cy, C, Thick, Alpha);
			Line(Cx - R, Cy, Cx, Cy - R, C, Thick, Alpha);
		}

		void Dashed(float X1, float Y1, float X2, float Y2, const FLinearColor& C, float Thick, float DashPx, float GapPx, float Alpha = 1.0f) const
		{
			if (!CanDraw(Alpha)) return;
			const float Dx = X2 - X1;
			const float Dy = Y2 - Y1;
			const float L = FMath::Sqrt(Dx * Dx + Dy * Dy);
			if (L < 0.5f) return;
			const float Dash = FMath::Max(0.6f, DashPx);
			const float Gap = FMath::Max(0.6f, GapPx);
			const float Ix = Dx / L;
			const float Iy = Dy / L;
			for (float S = 0.0f; S < L; S += Dash + Gap)
			{
				const float E = FMath::Min(L, S + Dash);
				Line(X1 + Ix * S, Y1 + Iy * S, X1 + Ix * E, Y1 + Iy * E, C, Thick, Alpha);
			}
		}

		/** 锚定在某一屏幕角的羽化墨晕，用于替代常驻大黑框。 */
		void CornerScrim(float X, float Y, float W, float H, bool bRight, bool bBottom, float Strength) const
		{
			if (!CanDraw(1.0f) || Strength <= 0.0f || W <= 0.0f || H <= 0.0f) return;
			const int32 NX = 4;
			const int32 NY = 4;
			const float CW = W / static_cast<float>(NX);
			const float CH = H / static_cast<float>(NY);
			for (int32 Iy = 0; Iy < NY; ++Iy)
			{
				const float Ty = (static_cast<float>(Iy) + 0.5f) / static_cast<float>(NY);
				const float Dy = bBottom ? (1.0f - Ty) : Ty;
				const float Wy = FMath::Pow(FMath::Clamp(1.0f - Dy, 0.0f, 1.0f), 2.0f);
				for (int32 Ix = 0; Ix < NX; ++Ix)
				{
					const float Tx = (static_cast<float>(Ix) + 0.5f) / static_cast<float>(NX);
					const float Dx = bRight ? (1.0f - Tx) : Tx;
					const float Wx = FMath::Pow(FMath::Clamp(1.0f - Dx, 0.0f, 1.0f), 2.0f);
					const float Wgt = Wx * Wy;
					if (Wgt > 0.01f) Rect(ColInkDeep, X + Ix * CW, Y + Iy * CH, CW, CH, Strength * Wgt);
				}
			}
		}

		/** 四边羽化的椭圆状墨晕，用于提示、Toast 等浮动元素的局部衬底。 */
		void SoftBand(float Cx, float Y, float W, float H, float Strength, const FLinearColor& C, float Alpha = 1.0f) const
		{
			if (!CanDraw(Alpha) || Strength <= 0.0f || W <= 0.0f || H <= 0.0f) return;
			const int32 NX = 6;
			const int32 NY = 4;
			const float X0 = Cx - W * 0.5f;
			const float CW = W / static_cast<float>(NX);
			const float CH = H / static_cast<float>(NY);
			for (int32 Iy = 0; Iy < NY; ++Iy)
			{
				const float Ty = (static_cast<float>(Iy) + 0.5f) / static_cast<float>(NY);
				const float Wy = FMath::Pow(FMath::Max(0.0f, FMath::Sin(PI * Ty)), 1.9f);
				for (int32 Ix = 0; Ix < NX; ++Ix)
				{
					const float Tx = (static_cast<float>(Ix) + 0.5f) / static_cast<float>(NX);
					const float Wx = FMath::Pow(FMath::Max(0.0f, FMath::Sin(PI * Tx)), 1.9f);
					const float Wgt = Wx * Wy;
					if (Wgt > 0.012f) Rect(C, X0 + Ix * CW, Y + Iy * CH, CW, CH, Strength * Wgt * Alpha);
				}
			}
		}

		FVector2D Measure(const FString& T, float Scale) const
		{
			if (!Hud || !Font || T.IsEmpty()) return FVector2D::ZeroVector;
			float W = 0.0f;
			float H = 0.0f;
			Hud->GetTextSize(T, W, H, Font, Scale);
			return FVector2D(W, H);
		}

		float LineHeight(float Scale) const
		{
			return FMath::Max(4.0f, static_cast<float>(Measure(TEXT("朝歌Ag"), Scale).Y));
		}

		/** 单行文字，Align：0 左对齐，1 居中，2 右对齐。返回测量尺寸。 */
		FVector2D Text(const FString& T, float X, float Y, const FLinearColor& C, float Scale, int32 Align = 0, bool bShadow = true, float Alpha = 1.0f) const
		{
			if (!CanDraw(Alpha) || T.IsEmpty()) return FVector2D::ZeroVector;
			const FVector2D Sz = Measure(T, Scale);
			float Px = X;
			if (Align == 1) Px -= static_cast<float>(Sz.X) * 0.5f;
			else if (Align == 2) Px -= static_cast<float>(Sz.X);
			if (bShadow)
			{
				const float Off = 1.15f * U;
				Hud->DrawText(T, Mul(ColInkDeep, 0.78f * Alpha), Px + Off, Y + Off, Font, Scale, false);
			}
			Hud->DrawText(T, Mul(C, Alpha), Px, Y, Font, Scale, false);
			return Sz;
		}

		/** 绘制已换行的文本块，返回末行底部 Y。 */
		float TextBlock(const TArray<FString>& Lines, float X, float Y, float Scale, const FLinearColor& C, float GapPx, int32 Align = 0, bool bShadow = true, float Alpha = 1.0f) const
		{
			const float Step = LineHeight(Scale) + GapPx;
			float Cur = Y;
			for (int32 I = 0; I < Lines.Num(); ++I)
			{
				Text(Lines[I], X, Cur, C, Scale, Align, bShadow, Alpha);
				Cur += Step;
			}
			return Lines.Num() > 0 ? Cur - GapPx : Y;
		}

		float FitScale(const FString& T, float Scale, float MaxW, float MinScale = 0.72f) const
		{
			const float W = static_cast<float>(Measure(T, Scale).X);
			if (W <= MaxW || W <= 1.0f) return Scale;
			return FMath::Max(MinScale, Scale * MaxW / W);
		}

		FString Ellipsize(const FString& T, float MaxW, float Scale) const
		{
			if (static_cast<float>(Measure(T, Scale).X) <= MaxW || T.Len() <= 1) return T;
			const FString Tail = TEXT("...");
			FString Out = T;
			while (Out.Len() > 1)
			{
				Out = Out.Left(Out.Len() - 1);
				if (static_cast<float>(Measure(Out + Tail, Scale).X) <= MaxW)
				{
					return TrimSpaces(Out) + Tail;
				}
			}
			return Out;
		}

		/** 按真实字体度量换行；中文逐字，ASCII 单词不拆；结果缓存，文本未变时零额外排版开销。 */
		TArray<FString> WrapLines(const FString& InText, float MaxW, float Scale, int32 MaxLines = 8) const
		{
			if (InText.IsEmpty() || !WrapCache) return TArray<FString>();
			const float W = FMath::Max(12.0f, MaxW);
			const FString Key = FString::Printf(TEXT("%d|%.1f|%.3f|%s"), MaxLines, W, Scale, *InText);
			if (const TArray<FString>* Found = WrapCache->Find(Key))
			{
				return *Found;
			}
			if (WrapCache->Num() > 96) WrapCache->Empty();

			TArray<FString> Lines;
			TArray<FString> Paras;
			InText.ParseIntoArrayLines(Paras, false);
			for (const FString& Para : Paras)
			{
				if (Para.IsEmpty())
				{
					Lines.Add(FString());
					continue;
				}
				TArray<FString> Tokens;
				FString Word;
				for (int32 I = 0; I < Para.Len(); ++I)
				{
					const TCHAR Ch = Para[I];
					if (Ch == TEXT(' '))
					{
						if (!Word.IsEmpty()) { Tokens.Add(Word); Word.Reset(); }
						Tokens.Add(TEXT(" "));
					}
					else if (IsAsciiWordChar(Ch))
					{
						Word.AppendChar(Ch);
					}
					else
					{
						if (!Word.IsEmpty()) { Tokens.Add(Word); Word.Reset(); }
						FString One;
						One.AppendChar(Ch);
						Tokens.Add(One);
					}
				}
				if (!Word.IsEmpty()) Tokens.Add(Word);

				FString Cur;
				auto PushBrokenToken = [&](const FString& Tok)
				{
					FString Part;
					for (int32 I = 0; I < Tok.Len(); ++I)
					{
						const FString Cand = Part + Tok.Mid(I, 1);
						if (!Part.IsEmpty() && static_cast<float>(Measure(Cand, Scale).X) > W)
						{
							Lines.Add(Part);
							Part = Tok.Mid(I, 1);
						}
						else
						{
							Part = Cand;
						}
					}
					Cur = Part;
				};

				for (const FString& Tok : Tokens)
				{
					if (Tok == TEXT(" "))
					{
						if (Cur.IsEmpty()) continue;
						if (static_cast<float>(Measure(Cur + TEXT(" "), Scale).X) <= W) Cur += TEXT(" ");
						else { Lines.Add(TrimSpaces(Cur)); Cur.Reset(); }
						continue;
					}
					if (Cur.IsEmpty())
					{
						Cur = Tok;
						if (static_cast<float>(Measure(Cur, Scale).X) > W) PushBrokenToken(Tok);
						continue;
					}
					const FString Cand = Cur + Tok;
					if (static_cast<float>(Measure(Cand, Scale).X) <= W)
					{
						Cur = Cand;
						continue;
					}
					const bool bClosing = Tok.Len() == 1 && IsClosingPunct(Tok[0]);
					if (bClosing && Cur.Len() > 1)
					{
						const TCHAR LastCh = Cur[Cur.Len() - 1];
						Lines.Add(TrimSpaces(Cur.Left(Cur.Len() - 1)));
						Cur.Reset();
						Cur.AppendChar(LastCh);
						Cur += Tok;
						if (static_cast<float>(Measure(Cur, Scale).X) > W)
						{
							Lines.Add(TrimSpaces(Cur));
							Cur.Reset();
						}
					}
					else
					{
						Lines.Add(TrimSpaces(Cur));
						Cur = Tok;
						if (static_cast<float>(Measure(Cur, Scale).X) > W) PushBrokenToken(Tok);
					}
				}
				if (!Cur.IsEmpty()) Lines.Add(TrimSpaces(Cur));
			}

			if (Lines.Num() == 0) Lines.Add(FString());
			for (int32 I = 0; I < Lines.Num(); ++I)
			{
				if (!Lines[I].IsEmpty() && static_cast<float>(Measure(Lines[I], Scale).X) > W + 0.5f)
				{
					Lines[I] = Ellipsize(Lines[I], W, Scale);
				}
			}
			if (MaxLines > 0 && Lines.Num() > MaxLines)
			{
				Lines.SetNum(MaxLines);
				Lines[MaxLines - 1] = Ellipsize(Lines[MaxLines - 1], W, Scale);
			}
			WrapCache->Add(Key, Lines);
			return Lines;
		}

		float KeyCapWidth(const FString& Key, float Scale) const
		{
			return FMath::Max(18.0f * U, static_cast<float>(Measure(Key, Scale).X) + 10.0f * U);
		}

		float KeyCapHeight(float Scale) const
		{
			return LineHeight(Scale) + 4.0f * U;
		}

		/** 青铜细边键帽，返回宽度。Y 为键帽顶。 */
		float KeyCap(float X, float Y, const FString& Key, const FLinearColor& ToneColor, float Scale, float Alpha = 1.0f, float BoxH = 0.0f) const
		{
			const float W = KeyCapWidth(Key, Scale);
			const float H = BoxH > 1.0f ? BoxH : KeyCapHeight(Scale);
			Rect(ColInkDeep, X, Y, W, H, 0.58f * Alpha);
			Line(X, Y, X + W, Y, ToneColor, 0.9f, 0.65f * Alpha);
			Line(X + W, Y, X + W, Y + H, ToneColor, 0.9f, 0.45f * Alpha);
			Line(X + W, Y + H, X, Y + H, ToneColor, 0.9f, 0.35f * Alpha);
			Line(X, Y + H, X, Y, ToneColor, 0.9f, 0.55f * Alpha);
			Line(X + 2.0f * U, Y + 1.6f * U, X + W - 2.0f * U, Y + 1.6f * U, ColIvory, 0.8f, 0.18f * Alpha);
			const float TX = static_cast<float>(Measure(Key, Scale).X);
			const float TY = Y + (H - static_cast<float>(Measure(Key, Scale).Y)) * 0.5f;
			Text(Key, X + (W - TX) * 0.5f, TY, ToneColor, Scale, 0, false, Alpha * 0.98f);
			return W;
		}
	};

	// ========================================================================
	// 程序化原创纹样：风蚀刻痕、星轨、符号图标（全部为细线，无外部资产）
	// ========================================================================
	void DrawWindEtch(FUI& Ui, float X, float Y, float Len, float AngleRad, int32 Seed, const FLinearColor& C, float Alpha)
	{
		const float Ca = FMath::Cos(AngleRad);
		const float Sa = FMath::Sin(AngleRad);
		for (int32 I = 0; I < 4; ++I)
		{
			const float Off = (static_cast<float>(I) - 1.5f) * 1.55f * Ui.U;
			const float H0 = static_cast<float>(Chaoge::Hash2(Seed * 13 + 3, I * 7 + 1));
			const float H1 = static_cast<float>(Chaoge::Hash2(Seed * 13 + 5, I * 11 + 2));
			const float S = (0.05f + 0.28f * H0) * Len;
			const float E = (0.58f + 0.38f * H1) * Len;
			const float Ox = -Sa * Off;
			const float Oy = Ca * Off;
			const float X1 = X + Ca * S + Ox;
			const float Y1 = Y + Sa * S + Oy;
			const float X2 = X + Ca * E + Ox;
			const float Y2 = Y + Sa * E + Oy;
			Ui.Line(X1, Y1, X2, Y2, C, 0.8f, Alpha * (0.45f + 0.35f * H0));
			if (H1 > 0.48f)
			{
				const float M = FMath::Lerp(S, E, 0.56f);
				Ui.Line(X + Ca * M + Ox, Y + Sa * M + Oy, X + Ca * (M + 3.2f * Ui.U) + Ox, Y + Sa * (M + 3.2f * Ui.U) + Oy, C, 0.75f, Alpha * 0.5f);
			}
		}
	}

	void DrawStarTrail(FUI& Ui, float Cx, float Cy, float R0, float R1, float A0, float A1, int32 Count, int32 Seed, const FLinearColor& C, float Alpha)
	{
		Ui.Arc(Cx, Cy, R0, A0, A1, C, 0.85f, Alpha * 0.6f, 22);
		Ui.Arc(Cx, Cy, R1, A0, A1, C, 0.75f, Alpha * 0.35f, 22);
		for (int32 I = 0; I < Count; ++I)
		{
			const float T = (static_cast<float>(I) + 0.5f) / static_cast<float>(Count);
			const float A = FMath::Lerp(A0, A1, T);
			const float H = static_cast<float>(Chaoge::Hash2(Seed * 17 + I, I * 5 + Seed));
			const float R = FMath::Lerp(R0, R1, 0.12f + 0.76f * H);
			const float Px = Cx + FMath::Cos(A) * R;
			const float Py = Cy + FMath::Sin(A) * R;
			const float Tw = 0.66f + 0.34f * FMath::Sin(Ui.Time * (0.65f + 0.35f * H) + static_cast<float>(I) * 1.7f + Seed);
			Ui.Disc(Px, Py, (0.9f + 1.15f * H) * Ui.U, C, Alpha * Tw);
			if (H > 0.6f)
			{
				const float L = 3.4f * Ui.U;
				Ui.Line(Px - L, Py, Px + L, Py, C, 0.65f, Alpha * Tw * 0.55f);
				Ui.Line(Px, Py - L, Px, Py + L, C, 0.65f, Alpha * Tw * 0.55f);
			}
		}
	}

	void IconFlame(const FUI& Ui, float Cx, float Cy, float R, const FLinearColor& C, float Alpha)
	{
		const FVector2D P[8] = {
			FVector2D(Cx, Cy - 1.38f * R), FVector2D(Cx - 0.52f * R, Cy - 0.28f * R), FVector2D(Cx - 0.86f * R, Cy + 0.42f * R),
			FVector2D(Cx - 0.58f * R, Cy + 1.02f * R), FVector2D(Cx, Cy + 1.28f * R), FVector2D(Cx + 0.58f * R, Cy + 1.02f * R),
			FVector2D(Cx + 0.86f * R, Cy + 0.42f * R), FVector2D(Cx + 0.40f * R, Cy - 0.28f * R)
		};
		Ui.Polyline(P, 8, C, 1.15f, Alpha, true);
		const FVector2D Q[4] = {
			FVector2D(Cx + 0.10f * R, Cy - 0.08f * R), FVector2D(Cx + 0.36f * R, Cy + 0.52f * R),
			FVector2D(Cx, Cy + 0.92f * R), FVector2D(Cx - 0.32f * R, Cy + 0.50f * R)
		};
		Ui.Polyline(Q, 4, C, 0.95f, Alpha * 0.85f, false);
	}

	void IconSun(const FUI& Ui, float Cx, float Cy, float R, const FLinearColor& C, float Alpha)
	{
		Ui.Ring(Cx, Cy, R * 0.55f, C, 1.05f, Alpha, 12);
		for (int32 I = 0; I < 8; ++I)
		{
			const float A = static_cast<float>(I) * (PI * 0.25f);
			const float R0 = R * 0.86f;
			const float R1 = R * (I % 2 == 0 ? 1.3f : 1.1f);
			Ui.Line(Cx + FMath::Cos(A) * R0, Cy + FMath::Sin(A) * R0, Cx + FMath::Cos(A) * R1, Cy + FMath::Sin(A) * R1, C, 0.95f, Alpha);
		}
	}

	void IconFish(const FUI& Ui, float Cx, float Cy, float L, const FLinearColor& C, float Alpha)
	{
		const FVector2D P[8] = {
			FVector2D(Cx - 0.55f * L, Cy), FVector2D(Cx - 0.15f * L, Cy - 0.30f * L), FVector2D(Cx + 0.22f * L, Cy - 0.11f * L),
			FVector2D(Cx + 0.55f * L, Cy - 0.32f * L), FVector2D(Cx + 0.43f * L, Cy), FVector2D(Cx + 0.55f * L, Cy + 0.32f * L),
			FVector2D(Cx + 0.22f * L, Cy + 0.11f * L), FVector2D(Cx - 0.15f * L, Cy + 0.30f * L)
		};
		Ui.Polyline(P, 8, C, 1.05f, Alpha, true);
		Ui.Disc(Cx - 0.28f * L, Cy - 0.02f * L, 1.1f * Ui.U, C, Alpha);
		Ui.Line(Cx - 0.02f * L, Cy - 0.16f * L, Cx - 0.02f * L, Cy + 0.16f * L, C, 0.8f, Alpha * 0.65f);
	}

	void IconWood(const FUI& Ui, float Cx, float Cy, float R, const FLinearColor& C, float Alpha)
	{
		Ui.Line(Cx - 0.56f * R, Cy + 0.9f * R, Cx + 0.12f * R, Cy - 0.9f * R, C, 1.1f, Alpha);
		Ui.Line(Cx - 0.14f * R, Cy + 0.9f * R, Cx + 0.54f * R, Cy - 0.9f * R, C, 1.1f, Alpha);
		Ui.Line(Cx + 0.34f * R, Cy + 0.9f * R, Cx - 0.34f * R, Cy - 0.9f * R, C, 1.1f, Alpha * 0.9f);
		Ui.Line(Cx - 0.58f * R, Cy + 0.16f * R, Cx + 0.58f * R, Cy - 0.06f * R, C, 1.15f, Alpha * 0.95f);
		Ui.Diamond(Cx, Cy + 0.05f * R, 0.22f * R, C, 0.8f, Alpha);
	}

	void IconScroll(const FUI& Ui, float Cx, float Cy, float R, const FLinearColor& C, float Alpha)
	{
		Ui.Ring(Cx - 0.72f * R, Cy, 0.42f * R, C, 1.0f, Alpha, 9);
		Ui.Ring(Cx + 0.72f * R, Cy, 0.42f * R, C, 1.0f, Alpha, 9);
		Ui.Line(Cx - 0.72f * R, Cy - 0.42f * R, Cx + 0.72f * R, Cy - 0.42f * R, C, 1.0f, Alpha);
		Ui.Line(Cx - 0.72f * R, Cy + 0.42f * R, Cx + 0.72f * R, Cy + 0.42f * R, C, 1.0f, Alpha);
		Ui.Line(Cx - 0.34f * R, Cy, Cx + 0.34f * R, Cy, C, 0.85f, Alpha * 0.75f);
	}

	void IconStar4(const FUI& Ui, float Cx, float Cy, float R, const FLinearColor& C, float Alpha)
	{
		Ui.Line(Cx - R, Cy, Cx + R, Cy, C, 0.95f, Alpha);
		Ui.Line(Cx, Cy - R, Cx, Cy + R, C, 0.95f, Alpha);
		Ui.Line(Cx - R * 0.45f, Cy - R * 0.45f, Cx + R * 0.45f, Cy + R * 0.45f, C, 0.75f, Alpha * 0.6f);
		Ui.Line(Cx - R * 0.45f, Cy + R * 0.45f, Cx + R * 0.45f, Cy - R * 0.45f, C, 0.75f, Alpha * 0.6f);
	}

	void IconWave(const FUI& Ui, float Cx, float Cy, float W, const FLinearColor& C, float Alpha)
	{
		const float H = W * 0.24f;
		for (int32 Row = 0; Row < 2; ++Row)
		{
			const float Oy = Cy + (static_cast<float>(Row) - 0.5f) * H * 1.7f;
			FVector2D Prev(Cx - W * 0.5f, Oy);
			for (int32 I = 1; I <= 8; ++I)
			{
				const float T = static_cast<float>(I) / 8.0f;
				const FVector2D P(Cx - W * 0.5f + W * T, Oy + FMath::Sin(T * PI * 2.5f + static_cast<float>(Row) * 1.1f) * H * 0.55f);
				Ui.Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(P.X), static_cast<float>(P.Y), C, 0.9f, Alpha * (Row == 0 ? 1.0f : 0.6f));
				Prev = P;
			}
		}
	}

	void IconCrescent(const FUI& Ui, float Cx, float Cy, float R, const FLinearColor& C, float Alpha)
	{
		Ui.Arc(Cx, Cy, R, Deg(-70.0f), Deg(125.0f), C, 1.15f, Alpha, 16);
		Ui.Arc(Cx + R * 0.34f, Cy - R * 0.12f, R * 0.72f, Deg(-55.0f), Deg(110.0f), C, 0.95f, Alpha * 0.8f, 12);
		IconStar4(Ui, Cx + R * 0.72f, Cy - R * 0.54f, R * 0.30f, C, Alpha * 0.8f);
	}

	// 键位提示页：保留全部操作，每页短行轮播，避免常驻多行调试面板
	struct FKeyHint { const TCHAR* Key; const TCHAR* Label; };
	const FKeyHint GKeyPages[5][4] = {
		{ { TEXT("WASD"), TEXT("移步") }, { TEXT("Shift"), TEXT("奔跑") }, { TEXT("空格"), TEXT("跳跃") }, { TEXT("C"), TEXT("俯身") } },
		{ { TEXT("E"), TEXT("交互") }, { TEXT("R"), TEXT("鱼干") }, { TEXT("鼠标"), TEXT("视角") }, { TEXT("滚轮"), TEXT("缩放") } },
		{ { TEXT("T"), TEXT("天象") }, { TEXT("V"), TEXT("飞行") }, { TEXT("空格"), TEXT("上升") }, { TEXT("C"), TEXT("下降") } },
		{ { TEXT("M / Tab"), TEXT("舆图") }, { TEXT("1-8"), TEXT("传送") }, { TEXT("Esc"), TEXT("合图") }, { TEXT(""), TEXT("") } },
		{ { TEXT("H"), TEXT("隐界") }, { TEXT("左键"), TEXT("点选地标") }, { TEXT(""), TEXT("") }, { TEXT(""), TEXT("") } }
	};
	const int32 GKeyPageCount[5] = { 4, 4, 4, 3, 2 };
	const float GKeyPageSeconds = 4.8f;

	// ========================================================================
	// 普通 HUD：日晷天象（正上）
	// ========================================================================
	void DrawSundial(FUI& Ui, const AChaogeGameMode* GM, const AChaogeCharacter* Hero)
	{
		const float U = Ui.U;
		const float Cx = Ui.SW * 0.5f;
		const float Top = 17.0f * U;
		const float R = 22.0f * U;
		const float Cy = Top + R;
		const EChaogeSky Sky = GM->GetSky();
		const FLinearColor SkyC = SkyTone(Sky);

		// 星轨双翼：低透明度，不占视野
		Ui.Arc(Cx, Cy, R * 1.40f, Deg(190.0f), Deg(238.0f), ColCyanDeep, 0.8f, 0.34f, 12);
		Ui.Arc(Cx, Cy, R * 1.40f, Deg(302.0f), Deg(350.0f), ColCyanDeep, 0.8f, 0.34f, 12);
		const float StarAng[4] = { Deg(202.0f), Deg(224.0f), Deg(316.0f), Deg(338.0f) };
		for (int32 I = 0; I < 4; ++I)
		{
			const float Tw = 0.62f + 0.38f * FMath::Sin(Ui.Time * 0.9f + static_cast<float>(I) * 1.6f);
			const float Px = Cx + FMath::Cos(StarAng[I]) * R * 1.40f;
			const float Py = Cy + FMath::Sin(StarAng[I]) * R * 1.40f;
			Ui.Disc(Px, Py, (I % 2 == 0 ? 2.2f : 1.6f) * U, I % 2 == 0 ? ColGoldBright : ColCyan, 0.72f * Tw);
		}

		// 日晷基线与上下弧
		Ui.Line(Cx - R * 1.26f, Cy, Cx + R * 1.26f, Cy, ColGold, 1.2f, 0.86f);
		Ui.Diamond(Cx - R * 1.38f, Cy, 2.2f * U, ColGold, 0.8f, 0.72f);
		Ui.Diamond(Cx + R * 1.38f, Cy, 2.2f * U, ColGold, 0.8f, 0.72f);
		Ui.Arc(Cx, Cy, R, PI, 2.0f * PI, ColGold, 1.6f, 0.92f, 26);
		Ui.Arc(Cx, Cy, R * 0.78f, PI + Deg(10.0f), 2.0f * PI - Deg(10.0f), ColPatina, 0.95f, 0.58f, 20);

		// 十三刻度，对应十三座同步巨摆的节律母题
		for (int32 I = 0; I <= 12; ++I)
		{
			const float A = PI + PI * static_cast<float>(I) / 12.0f;
			const float Major = (I % 3 == 0) ? 1.0f : 0.55f;
			const float R0 = R * 0.88f;
			const float R1 = R0 + (3.2f + 2.6f * Major) * U;
			Ui.Line(Cx + FMath::Cos(A) * R0, Cy + FMath::Sin(A) * R0, Cx + FMath::Cos(A) * R1, Cy + FMath::Sin(A) * R1,
				I % 3 == 0 ? ColGoldBright : ColGold, 0.9f, 0.5f + 0.4f * Major);
		}

		// 晷针：随世界历法缓慢转动，并按天象换色
		const float Phase = FMath::Fmod(GM->GetGameTime() * 0.045f + 0.16f * static_cast<float>(static_cast<int32>(Sky)), 1.0f);
		const float Ang = PI + Phase * PI;
		const float Px = Cx + FMath::Cos(Ang) * R * 0.72f;
		const float Py = Cy + FMath::Sin(Ang) * R * 0.72f;
		Ui.Line(Cx, Cy, Px, Py, ColIvory, 1.3f, 0.86f);
		Ui.Disc(Cx, Cy, 3.4f * U, ColInkDeep, 0.88f);
		Ui.Ring(Cx, Cy, 3.4f * U, ColGold, 1.0f, 0.92f, 12);
		Ui.Disc(Cx, Cy, 1.1f * U, SkyC, 0.96f);
		Ui.Disc(Px, Py, 3.6f * U, ColInkDeep, 0.75f);
		Ui.Disc(Px, Py, 2.1f * U, SkyC, 0.96f);
		Ui.Ring(Px, Py, 5.2f * U, SkyC, 0.8f, 0.45f, 12);

		// 天象名称
		const float LabelScale = 1.04f * U;
		const FString Label = FString::Printf(TEXT("天象 · %s"), *GM->GetSkyLabel());
		const float LY = Cy + 9.0f * U;
		Ui.Text(Label, Cx, LY, ColIvory, LabelScale, 1, true, 0.95f);
		const FVector2D LSz = Ui.Measure(Label, LabelScale);
		const float Gx = Cx - static_cast<float>(LSz.X) * 0.5f - 13.0f * U;
		const float Gy = LY + static_cast<float>(LSz.Y) * 0.5f;
		if (Sky == EChaogeSky::Night)
		{
			IconCrescent(Ui, Gx, Gy, 5.0f * U, SkyC, 0.94f);
		}
		else
		{
			IconSun(Ui, Gx, Gy, 5.0f * U, SkyC, 0.94f);
		}

		// 飞行观景状态：只在需要时出现
		if (Hero->IsFlying())
		{
			const FString Fly = TEXT("飞行观景 · V 落地");
			const float FS = 0.92f * U;
			const float FW = static_cast<float>(Ui.Measure(Fly, FS).X);
			const float FY = LY + static_cast<float>(LSz.Y) + 2.0f * U;
			Ui.SoftBand(Cx, FY - 3.0f * U, FW + 42.0f * U, Ui.LineHeight(FS) + 10.0f * U, 0.52f, ColInkDeep);
			Ui.Text(Fly, Cx, FY, ColCyan, FS, 1, true, 0.95f);
		}
	}

	// ========================================================================
	// 普通 HUD：左上地标揭示卡与紧凑常驻地名。返回揭示卡底部 Y（供布局参考）
	// ========================================================================
	float DrawRegionIdentity(FUI& Ui, const AChaogeGameMode* GM, float BannerAlpha, float BannerAge)
	{
		using namespace ChaogeWorldData;
		const float U = Ui.U;
		const float X = 26.0f * U;
		const float Y = 20.0f * U;
		const int32 Reg = GM->GetCurrentRegion();
		const int32 Visited = GM->GetVisitedMask();
		int32 VisitedCount = 0;
		for (int32 I = 0; I < NumRegions; ++I)
		{
			if ((Visited & (1 << I)) != 0) ++VisitedCount;
		}
		float BannerBottom = Y + 58.0f * U;
		const float CompactA = 1.0f - BannerAlpha;

		if (CompactA > 0.01f)
		{
			Ui.CornerScrim(0.0f, 0.0f, 305.0f * U, 88.0f * U, false, false, 0.58f * CompactA);

			// 小型日晷日出纹与题名
			Ui.Arc(X + 4.5f * U, Y + 6.0f * U, 4.2f * U, PI + Deg(8.0f), 2.0f * PI - Deg(8.0f), ColGold, 1.15f, 0.88f * CompactA, 8);
			Ui.Line(X - 1.5f * U, Y + 6.0f * U, X + 10.5f * U, Y + 6.0f * U, ColGold, 0.9f, 0.78f * CompactA);
			Ui.Disc(X + 4.5f * U, Y + 6.0f * U, 1.15f * U, ColGoldBright, 0.9f * CompactA);
			Ui.Text(TEXT("朝歌之路"), X + 14.0f * U, Y - 1.0f * U, ColGoldBright, 0.98f * U, 0, true, 0.94f * CompactA);
			DrawWindEtch(Ui, X + 76.0f * U, Y + 5.0f * U, 78.0f * U, Deg(-3.0f), 3, ColGold, 0.5f * CompactA);

			// 紧凑地名：圆徽 + 名称 + 一行小字
			const float MR = 12.5f * U;
			const float Cx = X + MR;
			const float Cy = Y + 31.0f * U;
			Ui.Disc(Cx, Cy, MR, ColInkDeep, 0.48f * CompactA);
			if (Reg >= 0)
			{
				Ui.Ring(Cx, Cy, MR, ColGold, 1.2f, 0.9f * CompactA, 18);
				Ui.Arc(Cx, Cy, MR + 3.0f * U, Deg(200.0f), Deg(250.0f), ColCyan, 1.0f, 0.7f * CompactA, 8);
				const float LS = 1.02f * U;
				Ui.Text(LetterOf(Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Id), Cx, Cy - Ui.LineHeight(LS) * 0.5f, ColGoldBright, LS, 1, true, 0.98f * CompactA);
			}
			else
			{
				Ui.Ring(Cx, Cy, MR, ColGold, 1.0f, 0.7f * CompactA, 16);
				IconStar4(Ui, Cx, Cy, 6.2f * U, ColGoldBright, 0.9f * CompactA);
			}
			const FString Name = Reg >= 0 ? FString(Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Name) : FString(TEXT("朝歌荒原"));
			const float NS = Ui.FitScale(Name, 1.48f * U, 196.0f * U, 0.86f * U);
			Ui.Text(Name, X + 32.0f * U, Y + 20.0f * U, ColIvory, NS, 0, true, 0.96f * CompactA);
			const float SubY = Y + 20.0f * U + Ui.LineHeight(NS) + 1.0f * U;
			if (Reg >= 0)
			{
				const FString Meta = FString::Printf(TEXT("海拔 +%.0f m · 已访 %d / %d"), Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Elev, VisitedCount, NumRegions);
				Ui.Text(Meta, X + 32.5f * U, SubY, ColIvoryDim, 0.86f * U, 0, true, 0.86f * CompactA);
			}
			else
			{
				Ui.Text(TEXT("沿金线土路前往下一处地标"), X + 32.5f * U, SubY, ColCyan, 0.88f * U, 0, true, 0.86f * CompactA);
			}
			BannerBottom = Y + 58.0f * U;
		}

		if (BannerAlpha > 0.01f && Reg >= 0)
		{
			const FRegionDef& R = Regions[FMath::Clamp(Reg, 0, NumRegions - 1)];
			const float In = EaseOutCubic(Clamp01(BannerAge / 0.45f));
			const float BX = X - (1.0f - In) * 11.0f * U;
			const float W = FMath::Clamp(Ui.SW * 0.32f, 286.0f * U, 370.0f * U);
			const float A = BannerAlpha;
			Ui.CornerScrim(0.0f, 0.0f, 470.0f * U, 214.0f * U, false, false, 0.64f * A);

			// 大日晷圆徽
			const float Cx = BX + 28.0f * U;
			const float Cy = Y + 34.0f * U;
			const float MR = 24.0f * U;
			Ui.Disc(Cx, Cy, MR * 1.02f, ColInkDeep, 0.42f * A);
			Ui.Arc(Cx, Cy, MR, Deg(132.0f), Deg(408.0f), ColGold, 1.5f, 0.95f * A, 24);
			Ui.Arc(Cx, Cy, MR - 4.0f * U, PI + Deg(32.0f), 2.0f * PI - Deg(32.0f), ColCyan, 1.0f, 0.72f * A, 14);
			Ui.Diamond(Cx, Cy - MR - 3.0f * U, 2.3f * U, ColGoldBright, 0.8f, 0.9f * A);
			for (int32 I = 0; I < 3; ++I)
			{
				const float TA = Deg(-55.0f + 55.0f * static_cast<float>(I));
				const float R0 = MR * 0.86f;
				const float R1 = MR * 1.08f;
				Ui.Line(Cx + FMath::Cos(TA) * R0, Cy + FMath::Sin(TA) * R0, Cx + FMath::Cos(TA) * R1, Cy + FMath::Sin(TA) * R1, ColGoldBright, 0.9f, 0.65f * A);
			}
			Ui.Text(LetterOf(R.Id), Cx, Cy - Ui.LineHeight(1.92f * U) * 0.5f, ColGoldBright, 1.92f * U, 1, true, 0.98f * A);

			// 文本列
			const float TX = BX + 64.0f * U;
			const float MaxTW = BX + W - TX;
			float TY = Y + 0.5f * U;
			Ui.Text(FString::Printf(TEXT("朝歌之路 · 地标 %d / %d"), Reg + 1, NumRegions), TX, TY, ColGold, 0.94f * U, 0, true, 0.92f * A);

			const FString Name(R.Name);
			const float TitleScale = Ui.FitScale(Name, 2.02f * U, MaxTW, 1.15f * U);
			const float NameY = TY + Ui.LineHeight(0.94f * U) + 3.0f * U;
			const FVector2D NameSz = Ui.Text(Name, TX, NameY, ColIvory, TitleScale, 0, true, 0.98f * A);

			const float SubY = NameY + static_cast<float>(NameSz.Y) + 1.5f * U;
			const TArray<FString> SubLines = Ui.WrapLines(FString(R.Sub), MaxTW, 0.96f * U, 2);
			const float SubBottom = Ui.TextBlock(SubLines, TX, SubY, 0.96f * U, ColCyan, 1.6f * U, 0, true, 0.92f * A);

			const float DescY = SubBottom + 6.0f * U;
			const TArray<FString> DescLines = Ui.WrapLines(FString(R.Desc), MaxTW, 0.93f * U, 2);
			const float DescBottom = Ui.TextBlock(DescLines, TX, DescY, 0.93f * U, ColIvoryDim, 2.0f * U, 0, true, 0.9f * A);

			const float MetaY = DescBottom + 5.0f * U;
			Ui.Line(TX, MetaY + Ui.LineHeight(0.86f * U) * 0.5f, TX + 30.0f * U, MetaY + Ui.LineHeight(0.86f * U) * 0.5f, ColGold, 1.1f, 0.8f * A);
			Ui.Text(FString::Printf(TEXT("海拔 +%.0f m · 已访 %d / %d"), R.Elev, VisitedCount, NumRegions), TX + 36.0f * U, MetaY, ColGoldBright, 0.86f * U, 0, true, 0.9f * A);
			DrawWindEtch(Ui, BX + W - 88.0f * U, MetaY + 4.0f * U, 74.0f * U, Deg(-2.0f), 17, ColGold, 0.35f * A);

			BannerBottom = FMath::Max(Cy + MR + 6.0f * U, MetaY + Ui.LineHeight(0.86f * U) + 4.0f * U);
		}
		return BannerBottom;
	}

	// ========================================================================
	// 普通 HUD：右上当前目标与最近履迹（无黑框，仅右上羽化墨晕）
	// ========================================================================
	void DrawObjective(FUI& Ui, const AChaogeGameMode* GM, float ObjPulse, float JrnPulse)
	{
		const float U = Ui.U;
		const float RX = Ui.SW - 26.0f * U;
		const float TY = 20.0f * U;
		const float W = FMath::Clamp(Ui.SW * 0.30f, 280.0f * U, 420.0f * U);
		const float X = RX - W;

		const FString Obj = GM->GetObjectiveText();
		const float ObjScale = 1.08f * U;
		const float ObjStep = Ui.LineHeight(ObjScale) + 2.4f * U;
		const TArray<FString> ObjLines = Ui.WrapLines(Obj, W, ObjScale, 3);
		const float HeaderH = Ui.LineHeight(0.96f * U);
		const float ObjTop = TY + HeaderH + 5.0f * U;
		const float ObjBottom = ObjTop + static_cast<float>(ObjLines.Num()) * ObjStep - 2.4f * U;

		const FString Jrn = GM->GetJournalLine(0);
		const float JrnScale = 0.94f * U;
		const float JrnStep = Ui.LineHeight(JrnScale) + 1.8f * U;
		TArray<FString> JrnLines;
		if (!Jrn.IsEmpty()) JrnLines = Ui.WrapLines(Jrn, W - 14.0f * U, JrnScale, 2);
		const float DivY = ObjBottom + 7.0f * U;
		const float JrnTop = DivY + 6.0f * U;
		const float JrnBottom = JrnLines.Num() > 0 ? JrnTop + static_cast<float>(JrnLines.Num()) * JrnStep - 1.8f * U : JrnTop;

		const bool bEnding = GM->IsEndingSeen();
		const float EndTop = JrnBottom + (bEnding ? 7.0f * U : 0.0f);
		const float EndBottom = bEnding ? EndTop + Ui.LineHeight(0.93f * U) : JrnBottom;
		const float ScrimH = FMath::Max(164.0f * U, EndBottom + 34.0f * U);
		const float ScrimX = RX - W - 140.0f * U;
		Ui.CornerScrim(ScrimX, 0.0f, Ui.SW - ScrimX, ScrimH, true, false, 0.64f);

		// 标题右对齐，左侧引线随目标变化而微亮
		Ui.Text(TEXT("当前目标"), RX, TY, ColGoldBright, 0.96f * U, 2, true, 0.82f + 0.18f * ObjPulse);
		const FVector2D HdSz = Ui.Measure(TEXT("当前目标"), 0.96f * U);
		const float HeadLineY = TY + HeaderH * 0.52f;
		const float LineX1 = RX - W * 0.48f;
		const float LineX2 = RX - static_cast<float>(HdSz.X) - 9.0f * U;
		if (LineX2 > LineX1 + 6.0f * U)
		{
			Ui.Line(LineX1, HeadLineY, LineX2, HeadLineY, ColGold, 0.85f, 0.38f + 0.34f * ObjPulse);
			Ui.Diamond(LineX1 - 4.0f * U, HeadLineY, 2.0f * U, ColGoldBright, 0.75f, 0.72f + 0.25f * ObjPulse);
		}

		Ui.TextBlock(ObjLines, X, ObjTop, ObjScale, ColIvory, 2.4f * U, 0, true, 0.9f + 0.1f * ObjPulse);
		if (ObjPulse > 0.02f)
		{
			Ui.Line(X - 6.0f * U, ObjTop, X - 6.0f * U, ObjBottom, ColGoldBright, 1.2f, ObjPulse * 0.9f);
		}

		// 细金分隔线
		Ui.Line(X + W * 0.34f, DivY, RX, DivY, ColGold, 0.85f, 0.34f);
		Ui.Line(X + W * 0.34f, DivY, X + W * 0.62f, DivY, ColGoldBright, 1.0f, 0.65f);

		if (JrnLines.Num() > 0)
		{
			Ui.Diamond(X + 3.5f * U, JrnTop + Ui.LineHeight(JrnScale) * 0.5f, 2.6f * U, ColCyan, 0.8f, 0.75f + 0.25f * JrnPulse);
			Ui.TextBlock(JrnLines, X + 13.0f * U, JrnTop, JrnScale, ColCyan, 1.8f * U, 0, true, 0.74f + 0.26f * JrnPulse);
		}

		if (bEnding)
		{
			const float MidY = EndTop + Ui.LineHeight(0.93f * U) * 0.5f;
			for (int32 I = 0; I < 3; ++I)
			{
				Ui.Disc(X + 4.0f * U + static_cast<float>(I) * 6.0f * U, MidY, 1.8f * U, I == 1 ? ColGoldBright : ColCyan, 0.9f);
			}
			const FString EndText = TEXT("长夜纪事 · 第 137 号文明 · 四十八年");
			const float ES = Ui.FitScale(EndText, 0.93f * U, W - 28.0f * U, 0.76f * U);
			Ui.Text(EndText, X + 23.0f * U, EndTop, ColGoldBright, ES, 0, true, 0.95f);
		}
	}

	// ========================================================================
	// 普通 HUD：左下生存与行囊（体温刻度盘 + 热暴露标尺 + 语义状态）
	// ========================================================================
	void DrawVitals(FUI& Ui, const AChaogeGameMode* GM, const AChaogeCharacter* Hero)
	{
		using namespace ChaogeWorldData;
		const float U = Ui.U;
		const float X = 26.0f * U;
		const float BlockH = 112.0f * U;
		const float Top = Ui.SH - 20.0f * U - BlockH;
		const float W = FMath::Clamp(Ui.SW * 0.33f, 330.0f * U, 440.0f * U);
		const float ColX = X + 78.0f * U;
		const float ColW = W - 78.0f * U;
		const float RX = ColX + ColW;

		Ui.CornerScrim(0.0f, Ui.SH - 198.0f * U, W + 150.0f * U, 198.0f * U, false, true, 0.7f);

		// ---- 体温刻度盘 ----
		const float Warmth = FMath::Clamp(GM->GetWarmth(), 0.0f, 100.0f);
		const float R = 27.0f * U;
		const float Cx = X + 34.0f * U;
		const float Cy = Top + 34.0f * U;
		const float A0 = Deg(135.0f);
		const float Sweep = Deg(270.0f);
		const float WFrac = Warmth / 100.0f;
		const float LowPulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 4.6f);
		const FLinearColor WTone = WarmTone(Warmth);

		// 日晷式外刻度
		for (int32 I = 0; I <= 12; ++I)
		{
			const float A = A0 + Sweep * static_cast<float>(I) / 12.0f;
			const float R0 = R * 1.12f;
			const float R1 = R0 + ((I % 3 == 0) ? 3.2f : 1.8f) * U;
			Ui.Line(Cx + FMath::Cos(A) * R0, Cy + FMath::Sin(A) * R0, Cx + FMath::Cos(A) * R1, Cy + FMath::Sin(A) * R1, ColIvoryDim, 0.8f, 0.38f);
		}
		Ui.Arc(Cx, Cy, R, A0, A0 + Sweep, ColIvoryDim, 2.0f, 0.20f, 30);
		Ui.Arc(Cx, Cy, R, A0, A0 + Sweep * FMath::Max(WFrac, 0.006f), WTone, 2.6f, Warmth < 25.0f ? LowPulse : 1.0f, 30);
		Ui.Arc(Cx, Cy, R * 0.82f, PI + Deg(38.0f), 2.0f * PI - Deg(38.0f), ColPatina, 0.85f, 0.35f, 12);

		const int32 Wv = FMath::RoundToInt(Warmth);
		const float VScale = Wv >= 100 ? 1.12f * U : 1.36f * U;
		const float VH = Ui.LineHeight(VScale);
		const FString WStr = FString::Printf(TEXT("%d"), Wv);
		const FLinearColor WValCol = Warmth < 25.0f ? MixColor(ColDanger, ColIvory, 0.35f * LowPulse) : ColIvory;
		Ui.Text(WStr, Cx, Cy - VH * 0.5f, WValCol, VScale, 1, true, 1.0f);

		const float CapY = Top + 68.0f * U;
		const float CapScale = 0.92f * U;
		const FString Cap = TEXT("体温");
		const float CapW = static_cast<float>(Ui.Measure(Cap, CapScale).X);
		const float CapGroup = CapW + 14.0f * U;
		IconFlame(Ui, Cx - CapGroup * 0.5f + 4.0f * U, CapY + Ui.LineHeight(CapScale) * 0.5f, 4.6f * U, WTone, 0.95f);
		Ui.Text(Cap, Cx - CapGroup * 0.5f + 12.0f * U, CapY, ColIvoryDim, CapScale, 0, true, 0.9f);

		// ---- 热暴露标尺 ----
		const float Heat = FMath::Clamp(GM->GetHeat(), 0.0f, 100.0f);
		const FLinearColor HTone = HeatTone(Heat);
		const float LblScale = 0.98f * U;
		const float RY = Top + 4.0f * U;
		IconSun(Ui, ColX + 6.0f * U, RY + Ui.LineHeight(LblScale) * 0.5f, 5.4f * U, HTone, 0.95f);
		Ui.Text(TEXT("热暴露"), ColX + 16.0f * U, RY, ColIvoryDim, LblScale, 0, true, 0.9f);
		const FString HeatVal = FString::Printf(TEXT("%02d / 100"), FMath::RoundToInt(Heat));
		Ui.Text(HeatVal, RX, RY, Heat > 30.0f ? HTone : ColIvory, LblScale, 2, true, 0.96f);

		const float GY = Top + 27.0f * U;
		const float HFrac = Heat / 100.0f;
		Ui.Line(ColX, GY, RX, GY, ColIvoryDim, 1.0f, 0.24f);
		const float TickFrac[3] = { 0.30f, 0.65f, 1.0f };
		for (int32 I = 0; I < 3; ++I)
		{
			const float TX = ColX + ColW * TickFrac[I];
			Ui.Line(TX, GY - 2.6f * U, TX, GY + 2.6f * U, I == 0 ? ColWarn : (I == 1 ? ColDanger : ColIvoryDim), 0.9f, 0.62f);
		}
		if (HFrac > 0.004f)
		{
			const float FX = ColX + ColW * HFrac;
			Ui.Line(ColX, GY, FX, GY, HTone, 2.4f, 0.96f);
			Ui.Disc(FX, GY, 3.2f * U, ColInkDeep, 0.85f);
			Ui.Disc(FX, GY, 2.0f * U, HTone, 0.98f);
		}

		// ---- 环境语义行 ----
		FString State;
		FLinearColor StateC = ColIvoryDim;
		if (GM->GetRescueRemaining() > 0.0f) { State = TEXT("失温求援 · 立即取暖"); StateC = ColDanger; }
		else if (Heat > 65.0f) { State = TEXT("灼热 · 速寻岩影"); StateC = ColDanger; }
		else if (GM->GetSky() == EChaogeSky::Heat && GM->IsInShade()) { State = TEXT("岩影 · 热暴露下降"); StateC = ColCyan; }
		else if (GM->IsHeadCovered()) { State = TEXT("蒙皮遮头 · 烈日 +3/s"); StateC = ColWarn; }
		else if (GM->GetSky() == EChaogeSky::Heat) { State = TEXT("烈日 · 热暴露上升"); StateC = ColWarn; }
		else if (GM->GetSky() == EChaogeSky::Night) { State = TEXT("寒夜 · 留意体温"); StateC = ColCyan; }
		else if (GM->GetSky() == EChaogeSky::Blue) { State = TEXT("蓝日 · 气候温和"); StateC = ColCyan; }
		else { State = TEXT("暮色 · 气候平稳"); StateC = ColGold; }
		Ui.Text(State, ColX, Top + 35.0f * U, StateC, 0.9f * U, 0, true, 0.92f);

		// ---- 行囊行：鱼干 / 碎柴 / 皮卷 ----
		const float RowCy = Top + 63.0f * U;
		float SS = 0.95f * U;
		float KS = 0.80f * U;
		float Gap = 12.0f * U;
		const FString FishLbl = FString::Printf(TEXT("鱼干 %d"), GM->GetRationCount());
		const FString WoodLbl = FString::Printf(TEXT("碎柴 %d/%d"), GM->GetWoodCount(), WoodTarget);
		const bool bCarry = GM->IsCarryingScroll();
		const FString ScrollLbl = bCarry ? FString(TEXT("皮卷 搬运中")) : FString(TEXT("皮卷 未持"));

		auto SupplyW = [&](const FString& Lbl, bool bHasKey, float LabelScale, float KeyScale) -> float
		{
			return 15.0f * U + static_cast<float>(Ui.Measure(Lbl, LabelScale).X) + (bHasKey ? (3.0f * U + Ui.KeyCapWidth(TEXT("R"), KeyScale)) : 0.0f);
		};
		float TotalW = SupplyW(FishLbl, true, SS, KS) + SupplyW(WoodLbl, false, SS, KS) + SupplyW(ScrollLbl, false, SS, KS) + Gap * 2.0f;
		if (TotalW > ColW && TotalW > 1.0f)
		{
			const float Shrink = ColW / TotalW;
			SS *= Shrink;
			KS *= Shrink;
			Gap *= Shrink;
			TotalW = ColW;
		}
		float CurX = ColX;
		auto DrawSupply = [&](int32 Kind, const FString& Lbl, const FString& Key, const FLinearColor& ToneC, float Alpha)
		{
			const float LH = Ui.LineHeight(SS);
			const float TY = RowCy - LH * 0.5f;
			if (Kind == 0) IconFish(Ui, CurX + 6.0f * U, RowCy, 9.0f * U, ToneC, Alpha);
			else if (Kind == 1) IconWood(Ui, CurX + 6.0f * U, RowCy, 6.2f * U, ToneC, Alpha);
			else IconScroll(Ui, CurX + 6.0f * U, RowCy, 6.6f * U, ToneC, Alpha);
			Ui.Text(Lbl, CurX + 15.0f * U, TY, ToneC, SS, 0, true, Alpha);
			float NextX = CurX + 15.0f * U + static_cast<float>(Ui.Measure(Lbl, SS).X);
			if (!Key.IsEmpty())
			{
				const float KH = Ui.KeyCapHeight(KS);
				NextX += 3.0f * U;
				Ui.KeyCap(NextX, RowCy - KH * 0.5f, Key, ColGold, KS, Alpha * 0.94f);
				NextX += Ui.KeyCapWidth(Key, KS);
			}
			CurX = NextX + Gap;
		};
		const bool bNoRation = GM->GetRationCount() <= 0;
		DrawSupply(0, FishLbl, TEXT("R"), bNoRation ? ColIvoryDim : ColIvory, bNoRation ? 0.65f : 0.95f);
		DrawSupply(1, WoodLbl, FString(), ColGoldBright, 0.95f);
		DrawSupply(2, ScrollLbl, FString(), bCarry ? ColGoldBright : ColIvoryDim, bCarry ? 0.95f : 0.78f);

		// ---- 情境进度行：仅在相关地点 / 阶段出现，避免常驻调试数字 ----
		const int32 Reg = GM->GetCurrentRegion();
		const int32 Visited = GM->GetVisitedMask();
		TArray<FString> Parts;
		auto AddPart = [&](const FString& Part)
		{
			if (Part.IsEmpty()) return;
			if (Parts.Num() > 0) Parts.Add(TEXT(" · "));
			Parts.Add(Part);
		};
		if (GM->IsCompanionsFollowing()) AddPart(TEXT("同伴同行"));
		if (GM->GetObserveCount() > 0 || Reg == 4 || (Visited & (1 << 4)) != 0)
		{
			AddPart(FString::Printf(TEXT("双星 %d/%d"), GM->GetObserveCount(), ObserveTarget));
		}
		if (GM->GetProphecyStage() > 0 || Reg == 6 || (Visited & (1 << 6)) != 0 || ((Visited & (1 << 5)) != 0 && !GM->IsProphecyComplete()))
		{
			AddPart(FString::Printf(TEXT("占卜 %d/6"), GM->GetProphecyStage()));
		}
		if (GM->GetProphecyStage() > 0 || GM->GetThaw() > 0.001f || Reg == 7)
		{
			AddPart(FString::Printf(TEXT("浸泡湖 解冻 %d%%"), FMath::RoundToInt(GM->GetThaw() * 100.0f)));
		}
		if (GM->GetDeliveredScrolls() > 0 || GM->IsProphecyComplete() || Reg == 7)
		{
			AddPart(FString::Printf(TEXT("入仓 %d/%d"), GM->GetDeliveredScrolls(), ScrollTarget));
		}
		FString Summary;
		for (const FString& Part : Parts) Summary += Part;
		if (!Summary.IsEmpty())
		{
			const float SumScale = 0.89f * U;
			const TArray<FString> SumLines = Ui.WrapLines(Summary, ColW, SumScale, 2);
			Ui.TextBlock(SumLines, ColX, Top + 81.0f * U, SumScale, ColIvoryDim, 1.4f * U, 0, true, 0.84f);
		}
	}

	// ========================================================================
	// 普通 HUD：正下情境交互与观星进度
	// ========================================================================
	void DrawPromptAndObserve(FUI& Ui, const AChaogeGameMode* GM, const FString& Prompt, float PromptAlpha, float ObserveAlpha)
	{
		const float U = Ui.U;
		const float Cx = Ui.SW * 0.5f;
		const float TopAnchor = Ui.SH - 174.0f * U;
		float BottomUsed = TopAnchor;

		if (PromptAlpha > 0.01f && !Prompt.IsEmpty())
		{
			const float PScale = 1.1f * U;
			const float MaxW = FMath::Min(Ui.SW * 0.52f, 560.0f * U);
			const float KR = 13.0f * U;
			const float Gap = 10.0f * U;
			const TArray<FString> Lines = Ui.WrapLines(Prompt, MaxW - (KR * 2.0f + Gap), PScale, 2);
			float TextW = 0.0f;
			for (const FString& L : Lines) TextW = FMath::Max(TextW, static_cast<float>(Ui.Measure(L, PScale).X));
			const float LH = Ui.LineHeight(PScale);
			const float Step = LH + 1.8f * U;
			const float TextH = static_cast<float>(Lines.Num()) * Step - 1.8f * U;
			const float BlockH = FMath::Max(KR * 2.15f, TextH);
			const float TotalW = KR * 2.0f + Gap + TextW;
			const float Y = TopAnchor + (1.0f - EaseOutCubic(Clamp01(PromptAlpha))) * 7.0f * U;

			Ui.SoftBand(Cx, Y - 9.0f * U, FMath::Min(TotalW + 84.0f * U, Ui.SW - 40.0f * U), BlockH + 20.0f * U, 0.62f, ColInkDeep, PromptAlpha);

			const float Left = Cx - TotalW * 0.5f;
			const float BCx = Left + KR;
			const float BCy = Y + BlockH * 0.5f;
			Ui.Disc(BCx, BCy, KR, ColInkDeep, 0.78f * PromptAlpha);
			Ui.Ring(BCx, BCy, KR, ColGold, 1.5f, 0.95f * PromptAlpha, 20);
			Ui.Arc(BCx, BCy, KR + 3.2f * U, Deg(198.0f), Deg(252.0f), ColCyan, 1.0f, 0.72f * PromptAlpha, 8);
			const float EScale = 1.14f * U;
			Ui.Text(TEXT("E"), BCx, BCy - Ui.LineHeight(EScale) * 0.5f, ColGoldBright, EScale, 1, true, PromptAlpha);

			const float TX = Left + KR * 2.0f + Gap;
			const float TY = Y + (BlockH - TextH) * 0.5f;
			for (int32 I = 0; I < Lines.Num(); ++I)
			{
				Ui.Text(Lines[I], TX, TY + static_cast<float>(I) * Step, ColIvory, PScale, 0, true, PromptAlpha);
			}
			const float UL = Y + BlockH + 6.0f * U;
			Ui.Line(Cx - TotalW * 0.30f, UL, Cx + TotalW * 0.30f, UL, ColGold, 0.9f, 0.55f * PromptAlpha);
			Ui.Diamond(Cx, UL, 2.0f * U, ColGoldBright, 0.75f, 0.82f * PromptAlpha);
			BottomUsed = TopAnchor + BlockH + 10.0f * U;
		}

		if (ObserveAlpha > 0.01f)
		{
			const float OScale = 1.0f * U;
			const float BarW = FMath::Min(290.0f * U, Ui.SW * 0.34f);
			const float LabelH = Ui.LineHeight(OScale);
			const float OY = BottomUsed + 1.0f * U;
			const float OTotalH = LabelH + 12.0f * U;
			const float Frac = FMath::Clamp(GM->GetObserveProgress01(), 0.0f, 1.0f);
			Ui.SoftBand(Cx, OY - 6.0f * U, BarW + 72.0f * U, OTotalH + 14.0f * U, 0.54f, ColInkDeep, ObserveAlpha);

			const FString Label = FString::Printf(TEXT("观星定盘 · 保持伫立  %d%%"), FMath::RoundToInt(Frac * 100.0f));
			Ui.Text(Label, Cx, OY, ColCyan, OScale, 1, true, 0.96f * ObserveAlpha);
			const float BY = OY + LabelH + 6.0f * U;
			const float BX0 = Cx - BarW * 0.5f;
			const float BX1 = Cx + BarW * 0.5f;
			Ui.Line(BX0, BY, BX1, BY, ColIvoryDim, 1.1f, 0.26f * ObserveAlpha);
			for (int32 I = 1; I < 4; ++I)
			{
				const float TX = BX0 + BarW * static_cast<float>(I) / 4.0f;
				Ui.Line(TX, BY - 2.0f * U, TX, BY + 2.0f * U, ColCyanDeep, 0.8f, 0.65f * ObserveAlpha);
			}
			if (Frac > 0.005f)
			{
				Ui.Line(BX0, BY, BX0 + BarW * Frac, BY, ColCyan, 2.4f, 0.96f * ObserveAlpha);
			}
			const float Kx = BX0 + BarW * Frac;
			Ui.Disc(Kx, BY, 4.4f * U, ColInkDeep, 0.86f * ObserveAlpha);
			IconStar4(Ui, Kx, BY, 4.2f * U, ColGoldBright, ObserveAlpha);
		}
	}

	// ========================================================================
	// 普通 HUD：失温求援（最高优先级，居中偏上）
	// ========================================================================
	void DrawRescue(FUI& Ui, const AChaogeGameMode* GM, float BottomY, float Alpha)
	{
		const float U = Ui.U;
		const float Cx = Ui.SW * 0.5f;
		const float Scale = 1.1f * U;
		const float MaxW = FMath::Min(Ui.SW * 0.56f, 580.0f * U);
		const float Pulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 5.4f);
		const FString Text = FString::Printf(TEXT("失温求援 %.1f 秒 · 近火源取暖或按 R 进食"), GM->GetRescueRemaining());
		const TArray<FString> Lines = Ui.WrapLines(Text, MaxW, Scale, 2);
		float TW = 0.0f;
		for (const FString& L : Lines) TW = FMath::Max(TW, static_cast<float>(Ui.Measure(L, Scale).X));
		const float Step = Ui.LineHeight(Scale) + 2.0f * U;
		const float TH = static_cast<float>(Lines.Num()) * Step - 2.0f * U;
		const float Top = BottomY - TH;
		Ui.SoftBand(Cx, Top - 9.0f * U, FMath::Min(TW + 96.0f * U, Ui.SW - 40.0f * U), TH + 22.0f * U, 0.66f, ColInkDeep, Alpha);
		Ui.Line(Cx - TW * 0.34f, Top - 6.0f * U, Cx + TW * 0.34f, Top - 6.0f * U, ColDanger, 1.25f, Alpha * (0.7f + 0.3f * Pulse));
		Ui.Diamond(Cx, Top - 6.0f * U, 2.4f * U, ColGoldBright, 0.8f, Alpha * Pulse);
		const FLinearColor TC = MixColor(ColDanger, ColGoldBright, 0.16f * Pulse);
		Ui.TextBlock(Lines, Cx, Top, Scale, TC, 2.0f * U, 1, true, Alpha);
	}

	// ========================================================================
	// 普通 HUD：巨摆节律波形（靠近 F 或身处 F 时出现）
	// ========================================================================
	void DrawPendulum(FUI& Ui, const AChaogeGameMode* GM, float Y, float Alpha)
	{
		const float U = Ui.U;
		const float W = FMath::Min(430.0f * U, Ui.SW * 0.44f);
		const float H = 70.0f * U;
		const float X = (Ui.SW - W) * 0.5f;
		const float Cx = Ui.SW * 0.5f;
		const float Danger = FMath::Clamp(GM->GetPendulumDanger01(), 0.0f, 1.0f);
		const float Phase = FMath::Clamp(GM->GetPendulumPhase01(), 0.0f, 1.0f);
		const float Ttc = GM->GetPendulumTimeToCenter();
		const bool bDanger = Danger > 0.55f;
		const FLinearColor DC = bDanger ? ColDanger : ColCyan;

		Ui.SoftBand(Cx, Y - 2.0f * U, FMath::Min(W + 36.0f * U, Ui.SW - 40.0f * U), H + 6.0f * U, 0.48f, ColInkDeep, Alpha);

		const float Row1Y = Y + 3.0f * U;
		Ui.Text(TEXT("巨摆律 · 十三座同相"), X + 16.0f * U, Row1Y, ColGoldBright, 0.96f * U, 0, true, 0.94f * Alpha);
		Ui.Text(FString::Printf(TEXT("距中线 %.1f 秒"), Ttc), X + W - 16.0f * U, Row1Y, bDanger ? ColDanger : ColIvory, 0.94f * U, 2, true, 0.93f * Alpha);

		const float X0 = X + 18.0f * U;
		const float X1 = X + W - 18.0f * U;
		const float PlotW = X1 - X0;
		const float BaseY = Y + 37.0f * U;
		const float Amp = 8.6f * U;

		Ui.Line(X0, BaseY, X1, BaseY, ColIvoryDim, 0.75f, 0.22f * Alpha);
		for (int32 I = 1; I < 24; ++I)
		{
			const float TX = X0 + PlotW * static_cast<float>(I) / 24.0f;
			Ui.Line(TX, BaseY - 1.4f * U, TX, BaseY + 1.4f * U, ColIvoryDim, 0.7f, 0.2f * Alpha);
		}
		Ui.Dashed(X0, BaseY - Amp * 0.45f, X1, BaseY - Amp * 0.45f, ColDanger, 0.7f, 4.0f * U, 4.0f * U, 0.34f * Alpha);
		Ui.Dashed(X0, BaseY + Amp * 0.45f, X1, BaseY + Amp * 0.45f, ColDanger, 0.7f, 4.0f * U, 4.0f * U, 0.28f * Alpha);

		// 十三枚小刻点，像拉绳甲士在塔影间同步
		for (int32 I = 0; I < 13; ++I)
		{
			const float TX = X0 + PlotW * (static_cast<float>(I) + 0.5f) / 13.0f;
			Ui.Disc(TX, Y + 22.0f * U, 1.25f * U, ColPatina, 0.55f * Alpha);
		}

		FVector2D Prev(X0, BaseY);
		for (int32 I = 1; I <= 48; ++I)
		{
			const float P = static_cast<float>(I) / 48.0f;
			const FVector2D Q(X0 + PlotW * P, BaseY - FMath::Sin(P * 2.0f * PI) * Amp);
			Ui.Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(Q.X), static_cast<float>(Q.Y), ColGold, 1.2f, 0.72f * Alpha);
			Prev = Q;
		}

		const float MarkerX = X0 + PlotW * Phase;
		const float MarkerY = BaseY - FMath::Sin(Phase * 2.0f * PI) * Amp;
		Ui.Line(MarkerX, BaseY - Amp - 3.0f * U, MarkerX, BaseY + Amp + 3.0f * U, DC, 1.0f, 0.62f * Alpha);
		Ui.Disc(MarkerX, MarkerY, 5.2f * U, ColInkDeep, 0.88f * Alpha);
		Ui.Ring(MarkerX, MarkerY, 4.0f * U, DC, 1.25f, 0.98f * Alpha, 12);
		Ui.Disc(MarkerX, MarkerY, 1.5f * U, DC, 0.98f * Alpha);

		const float Row3Y = Y + 53.0f * U;
		Ui.Diamond(X + 21.0f * U, Row3Y + Ui.LineHeight(0.93f * U) * 0.5f, 2.5f * U, DC, 0.85f, 0.92f * Alpha);
		const FString State = bDanger ? TEXT("危险 · 摆球过中线，退至巡道") : TEXT("安全间隙 · 目标至少 2.2 秒");
		Ui.Text(State, X + 30.0f * U, Row3Y, DC, 0.93f * U, 0, true, 0.95f * Alpha);
	}

	// ========================================================================
	// 普通 HUD：右下轮播键位（保留全部操作，常驻仅两行）
	// ========================================================================
	void DrawKeyHints(FUI& Ui)
	{
		const float U = Ui.U;
		const float RX = Ui.SW - 26.0f * U;
		const float HintW = FMath::Min(320.0f * U, Ui.SW * 0.31f);
		Ui.CornerScrim(FMath::Max(0.0f, RX - HintW - 130.0f * U), Ui.SH - 154.0f * U, FMath::Min(Ui.SW, HintW + 156.0f * U) + 20.0f * U, 154.0f * U, true, true, 0.56f);

		// 当前轮播页
		const float Cyc = FMath::Fmod(Ui.Time + 1.3f, GKeyPageSeconds * 5.0f);
		const int32 Page = FMath::Clamp(FMath::FloorToInt(Cyc / GKeyPageSeconds), 0, 4);
		const float Pt = Cyc - static_cast<float>(Page) * GKeyPageSeconds;
		const float PageIn = EaseInOut(Clamp01(Pt / 0.32f));
		const float PageOut = 1.0f - EaseInOut(Clamp01((Pt - (GKeyPageSeconds - 0.34f)) / 0.34f));
		const float PageAlpha = FMath::Min(PageIn, PageOut);
		const float Slide = (1.0f - PageIn) * 5.0f * U - (1.0f - PageOut) * 5.0f * U;

		// 第 0 行：常驻 M / H + 页码点
		const float KeyScale0 = 0.80f * U;
		const float LabelScale0 = 0.88f * U;
		const float KH0 = Ui.KeyCapHeight(KeyScale0);
		const float Row0Top = Ui.SH - 20.0f * U - KH0;
		const float Gap0 = 11.0f * U;
		const FString Keys0[2] = { TEXT("M"), TEXT("H") };
		const FString Lbls0[2] = { TEXT("舆图"), TEXT("隐界") };
		float Row0W = 0.0f;
		for (int32 I = 0; I < 2; ++I)
		{
			Row0W += Ui.KeyCapWidth(Keys0[I], KeyScale0) + 4.0f * U + static_cast<float>(Ui.Measure(Lbls0[I], LabelScale0).X);
			if (I == 0) Row0W += Gap0;
		}
		float HX = RX - Row0W;
		for (int32 I = 0; I < 2; ++I)
		{
			const float KW = Ui.KeyCap(HX, Row0Top, Keys0[I], ColGold, KeyScale0, 0.96f);
			const float TY = Row0Top + (KH0 - Ui.LineHeight(LabelScale0)) * 0.5f;
			Ui.Text(Lbls0[I], HX + KW + 4.0f * U, TY, ColIvory, LabelScale0, 0, true, 0.92f);
			HX += KW + 4.0f * U + static_cast<float>(Ui.Measure(Lbls0[I], LabelScale0).X) + Gap0;
		}
		// 页码点置于常驻键位左侧，避免与 “M 舆图 / H 隐界” 重叠
		const float DotStart = RX - Row0W - 12.0f * U - 4.0f * 6.5f * U;
		for (int32 I = 0; I < 5; ++I)
		{
			const float Dx = DotStart + static_cast<float>(I) * 6.5f * U;
			const float Dy = Row0Top + KH0 * 0.5f;
			if (I == Page) Ui.Diamond(Dx, Dy, 2.3f * U, ColGoldBright, 0.85f, 0.95f);
			else Ui.Disc(Dx, Dy, 1.2f * U, ColIvoryDim, 0.38f);
		}

		// 第 1 行：当前页键位
		if (PageAlpha > 0.01f)
		{
			float KeyScale = 0.82f * U;
			float LabelScale = 0.93f * U;
			float Gap = 11.0f * U;
			const int32 Count = GKeyPageCount[Page];
			auto PageWidth = [&](float LS, float KS, float GP) -> float
			{
				float Sum = 0.0f;
				for (int32 I = 0; I < Count; ++I)
				{
					Sum += Ui.KeyCapWidth(GKeyPages[Page][I].Key, KS) + 4.0f * U + static_cast<float>(Ui.Measure(GKeyPages[Page][I].Label, LS).X);
					if (I + 1 < Count) Sum += GP;
				}
				return Sum;
			};
			float PW = PageWidth(LabelScale, KeyScale, Gap);
			if (PW > HintW && PW > 1.0f)
			{
				const float Shrink = HintW / PW;
				KeyScale *= Shrink;
				LabelScale *= Shrink;
				Gap *= Shrink;
				PW = PageWidth(LabelScale, KeyScale, Gap);
			}
			const float KH = Ui.KeyCapHeight(KeyScale);
			const float Row1Top = Row0Top - 5.0f * U - KH + Slide;
			float PX = RX - PW;
			for (int32 I = 0; I < Count; ++I)
			{
				const float KW = Ui.KeyCap(PX, Row1Top, GKeyPages[Page][I].Key, ColGoldBright, KeyScale, PageAlpha);
				const float TY = Row1Top + (KH - Ui.LineHeight(LabelScale)) * 0.5f;
				Ui.Text(GKeyPages[Page][I].Label, PX + KW + 4.0f * U, TY, ColIvory, LabelScale, 0, true, 0.93f * PageAlpha);
				PX += KW + 4.0f * U + static_cast<float>(Ui.Measure(GKeyPages[Page][I].Label, LabelScale).X) + Gap;
			}
		}
	}

	// ========================================================================
	// 普通 HUD：电影化角落字幕 Toast（无黑框，顶部居中偏下，自然淡入淡出）
	// ========================================================================
	void DrawToast(FUI& Ui, float ToastY, float Alpha, float ToastAge, const FString& Text)
	{
		if (Alpha <= 0.01f || Text.IsEmpty()) return;
		const float U = Ui.U;
		const float Cx = Ui.SW * 0.5f;
		const float Scale = 1.1f * U;
		const float MaxW = FMath::Min(Ui.SW * 0.52f, 640.0f * U);
		const TArray<FString> Lines = Ui.WrapLines(Text, MaxW, Scale, 3);
		float LW = 0.0f;
		for (const FString& L : Lines) LW = FMath::Max(LW, static_cast<float>(Ui.Measure(L, Scale).X));
		const float Step = Ui.LineHeight(Scale) + 2.0f * U;
		const float TH = static_cast<float>(Lines.Num()) * Step - 2.0f * U;
		const float Y = ToastY + (1.0f - EaseOutCubic(Clamp01(ToastAge / 0.28f))) * 6.0f * U;
		Ui.SoftBand(Cx, Y - 15.0f * U, FMath::Min(LW + 120.0f * U, Ui.SW - 48.0f * U), TH + 36.0f * U, 0.56f, ColInkDeep, Alpha);
		Ui.Line(Cx - 28.0f * U, Y - 7.0f * U, Cx - 6.0f * U, Y - 7.0f * U, ColGold, 0.9f, 0.7f * Alpha);
		Ui.Line(Cx + 6.0f * U, Y - 7.0f * U, Cx + 28.0f * U, Y - 7.0f * U, ColGold, 0.9f, 0.7f * Alpha);
		Ui.Diamond(Cx, Y - 7.0f * U, 2.4f * U, ColGoldBright, 0.8f, 0.95f * Alpha);
		Ui.TextBlock(Lines, Cx, Y, Scale, ColIvory, 2.0f * U, 1, true, Alpha);
	}

	// ========================================================================
	// 全屏舆图：布局、坐标换算与绘制辅助。HitTestMap 与 DrawMap 共用 MakeMapLayout / RegionAtMouse。
	// ========================================================================
	struct FMapLayout
	{
		float SW = 1280.0f;
		float SH = 720.0f;
		float U = 1.0f;
		float MarginX = 36.0f;
		float TopY = 23.0f;
		float HeaderH = 52.0f;
		float FooterH = 22.0f;
		float LegendH = 26.0f;
		float Gap = 16.0f;
		float SideW = 392.0f;
		float SheetX = 36.0f;
		float SheetY = 83.0f;
		float SheetW = 800.0f;
		float SheetH = 400.0f;
		float SideX = 852.0f;
		float SideY = 83.0f;
		float SideH = 546.0f;
		float SideHeaderH = 38.0f;
		float SideFooterH = 44.0f;
		float RowStart = 121.0f;
		float RowH = 40.0f;
		float DetailY = 447.0f;
		float DetailBottom = 586.0f;
		float LegendY = 488.0f;
		float FooterY = 700.0f;
		float MarkerR = 14.0f;
		float MarkerHitR = 21.0f;
	};

	FMapLayout MakeMapLayout(float SW, float SH)
	{
		FMapLayout L;
		L.SW = SW;
		L.SH = SH;
		L.U = ComputeUiScale(SH);
		const float U = L.U;
		L.MarginX = FMath::Clamp(SW * 0.028f, 18.0f * U, 44.0f * U);
		L.TopY = FMath::Clamp(SH * 0.032f, 14.0f * U, 34.0f * U);
		L.HeaderH = 52.0f * U;
		L.FooterH = 22.0f * U;
		L.LegendH = 26.0f * U;
		L.Gap = FMath::Clamp(16.0f * U, 12.0f, 26.0f * U);
		L.SideW = FMath::Clamp(SW * 0.305f, 290.0f * U, 430.0f * U);
		const float ContentBottom = SH - 30.0f * U;
		L.SheetY = L.TopY + L.HeaderH + 8.0f * U;
		const float AvailW = SW - 2.0f * L.MarginX - L.SideW - L.Gap;
		const float AvailH = ContentBottom - L.SheetY - L.LegendH - 6.0f * U;
		L.SheetW = FMath::Max(260.0f * U, FMath::Min(AvailW, AvailH * 2.0f));
		L.SheetH = L.SheetW * 0.5f;
		L.SheetX = L.MarginX;
		L.LegendY = L.SheetY + L.SheetH + 10.0f * U;

		L.SideX = L.SheetX + L.SheetW + L.Gap;
		L.SideY = L.SheetY;
		const float MaxSideH = FMath::Max(300.0f * U, ContentBottom - L.SideY);
		L.SideH = FMath::Clamp(L.SheetH + L.LegendH + 120.0f * U, 470.0f * U, MaxSideH);
		L.SideHeaderH = 38.0f * U;
		L.SideFooterH = 44.0f * U;
		const float DetailMin = 112.0f * U;
		const float RowAvail = L.SideH - L.SideHeaderH - L.SideFooterH - DetailMin - 14.0f * U;
		L.RowH = FMath::Clamp(RowAvail / 8.0f, 25.0f * U, 40.0f * U);
		L.RowStart = L.SideY + L.SideHeaderH;
		L.DetailY = L.RowStart + 8.0f * L.RowH + 6.0f * U;
		L.DetailBottom = L.SideY + L.SideH - L.SideFooterH;
		L.MarkerR = 14.0f * U;
		L.MarkerHitR = 21.0f * U;
		L.FooterY = SH - 20.0f * U;
		return L;
	}

	FVector2D MapToSheet(float WorldX, float WorldZ, const FMapLayout& L)
	{
		return FVector2D(
			L.SheetX + (WorldX + 768.0f) / 1536.0f * L.SheetW,
			L.SheetY + (WorldZ + 384.0f) / 768.0f * L.SheetH);
	}

	bool RegionAtMouse(float MouseX, float MouseY, const FMapLayout& L, int32& OutRegion)
	{
		using namespace ChaogeWorldData;
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const FVector2D P = MapToSheet(Regions[I].X, Regions[I].Z, L);
			const float Dx = MouseX - static_cast<float>(P.X);
			const float Dy = MouseY - static_cast<float>(P.Y);
			if (Dx * Dx + Dy * Dy <= L.MarkerHitR * L.MarkerHitR)
			{
				OutRegion = I;
				return true;
			}
		}
		if (MouseX >= L.SideX && MouseX <= L.SideX + L.SideW
			&& MouseY >= L.RowStart && MouseY < L.RowStart + static_cast<float>(NumRegions) * L.RowH)
		{
			const int32 Row = FMath::Clamp(FMath::FloorToInt((MouseY - L.RowStart) / FMath::Max(1.0f, L.RowH)), 0, NumRegions - 1);
			OutRegion = Row;
			return true;
		}
		return false;
	}

	void DrawLakeOutline(FUI& Ui, const FMapLayout& L, const FWaterDef& W, const FColoredPoint* Outline, const FLinearColor& Tone, float Alpha)
	{
		using namespace ChaogeWorldData;
		// 96 点导出轮廓：主轮廓每 2 点取 1（48 段），柔光每 4 点取 1（24 段），
		// 在 640-1200px 图面上仍平滑，并把双湖总线段数从 384 降至 144。
		for (int32 Pass = 0; Pass < 2; ++Pass)
		{
			const bool bGlow = Pass == 0;
			const int32 Step = bGlow ? 4 : 2;
			for (int32 I = 0; I < LakeOutlineCount; I += Step)
			{
				const FColoredPoint& P0 = Outline[I];
				const FColoredPoint& P1 = Outline[(I + Step) % LakeOutlineCount];
				// 导出轮廓为 q=1.19，这里缩至 q=1.0 水面边界，与旧版地图坐标保持一致
				const FVector2D S0 = MapToSheet(W.X + (P0.X - W.X) / 1.19f, W.Z + (P0.Z - W.Z) / 1.19f, L);
				const FVector2D S1 = MapToSheet(W.X + (P1.X - W.X) / 1.19f, W.Z + (P1.Z - W.Z) / 1.19f, L);
				if (bGlow) Ui.Line(static_cast<float>(S0.X), static_cast<float>(S0.Y), static_cast<float>(S1.X), static_cast<float>(S1.Y), Tone, 2.8f, Alpha * 0.22f);
				else Ui.Line(static_cast<float>(S0.X), static_cast<float>(S0.Y), static_cast<float>(S1.X), static_cast<float>(S1.Y), Tone, 1.25f, Alpha);
			}
		}
	}

	void DrawMapRoute(FUI& Ui, const AChaogeGameMode* GM, const FMapLayout& L, int32 R, float AnimTime)
	{
		using namespace ChaogeWorldData;
		const FRouteDef& Def = Routes[R];
		const FString Key(Def.Key);
		const float U = Ui.U;
		const bool bUnlock = Def.bUnlockable;
		const bool bGold = Key == TEXT("gold");
		const bool bTransport = Key == TEXT("unlockTransport");

		if (bUnlock)
		{
			if (bTransport)
			{
				const bool bOn = GM->IsTransportUnlocked();
				const FLinearColor C = bOn ? ColGoldBright : ColIvoryDim;
				const float A = bOn ? 0.94f : 0.30f;
				for (int32 I = 0; I < Def.NumPoints - 1; ++I)
				{
					const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
					const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
					const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
					const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
					Ui.Dashed(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), C, bOn ? 1.5f : 1.1f, (bOn ? 3.2f : 1.8f) * U, (bOn ? 4.0f : 5.0f) * U, A);
				}
			}
			else
			{
				const FLinearColor C = Key == TEXT("unlockLadder") ? ColCyan : ColIvoryDim;
				const float A = Key == TEXT("unlockLadder") ? 0.42f : 0.28f;
				for (int32 I = 0; I < Def.NumPoints - 1; ++I)
				{
					const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
					const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
					const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
					const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
					Ui.Dashed(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), C, 1.0f, 1.8f * U, 5.0f * U, A);
				}
			}
			return;
		}

		if (bGold)
		{
			for (int32 I = 0; I < Def.NumPoints - 1; ++I)
			{
				const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
				const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
				const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
				const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
				Ui.Line(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), ColInkDeep, 3.8f, 0.55f);
			}
			for (int32 I = 0; I < Def.NumPoints - 1; ++I)
			{
				const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
				const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
				const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
				const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
				Ui.Line(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), ColGoldBright, 2.0f, 0.95f);
			}
			for (int32 I = 0; I < Def.NumPoints - 1; ++I)
			{
				// 金线中央细高光（单独循环，不改变路径）
				const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
				const FColoredPoint& B1 = RoutePoints[Def.FirstPoint + I + 1];
				const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
				const FVector2D SB = MapToSheet(B1.X, B1.Z, L);
				Ui.Line(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), ColIvory, 0.65f, 0.42f);
			}
			// 沿主线缓慢移动的两枚星芒，提示“路在延伸”
			for (int32 G = 0; G < 2; ++G)
			{
				const float T = FMath::Fmod(AnimTime * 0.028f + static_cast<float>(G) * 0.5f, 1.0f);
				const float F = T * static_cast<float>(Def.NumPoints - 1);
				const int32 I0 = FMath::Clamp(FMath::FloorToInt(F), 0, Def.NumPoints - 2);
				const float Frac = F - static_cast<float>(I0);
				const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I0];
				const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I0 + 1];
				const FVector2D P = MapToSheet(FMath::Lerp(A0.X, B0.X, Frac), FMath::Lerp(A0.Z, B0.Z, Frac), L);
				const float Tw = 0.65f + 0.35f * FMath::Sin(AnimTime * 2.2f + static_cast<float>(G) * 2.1f);
				Ui.Disc(static_cast<float>(P.X), static_cast<float>(P.Y), 5.4f * U, ColInkDeep, 0.58f);
				IconStar4(Ui, static_cast<float>(P.X), static_cast<float>(P.Y), 4.3f * U, ColGoldBright, 0.92f * Tw);
			}
			return;
		}

		// 侧径、冰沟、旧仓脊线与避摆巡道：统一虚线，冷青 / 灰青区分
		FLinearColor C = ColIvoryDim;
		float A = 0.55f;
		if (Key == TEXT("altLower")) { C = ColCyan; A = 0.86f; }
		else if (Key == TEXT("altRidge")) { C = Chaoge::FromHex(0x8FA6B4); A = 0.8f; }
		else if (Key == TEXT("altPatrol")) { C = ColPatina; A = 0.84f; }
		for (int32 I = 0; I < Def.NumPoints - 1; ++I)
		{
			const FColoredPoint& A0 = RoutePoints[Def.FirstPoint + I];
			const FColoredPoint& B0 = RoutePoints[Def.FirstPoint + I + 1];
			const FVector2D SA = MapToSheet(A0.X, A0.Z, L);
			const FVector2D SB = MapToSheet(B0.X, B0.Z, L);
			Ui.Dashed(static_cast<float>(SA.X), static_cast<float>(SA.Y), static_cast<float>(SB.X), static_cast<float>(SB.Y), C, 1.2f, 6.5f * U, 4.6f * U, A);
		}
	}

	void DrawMapBackdrop(FUI& Ui)
	{
		const float SW = Ui.SW;
		const float SH = Ui.SH;
		Ui.Rect(ColInkDeep, 0.0f, 0.0f, SW, SH, 0.97f);
		const FLinearColor TopC = Chaoge::FromHex(0x0C1C1E);
		const FLinearColor BotC = Chaoge::FromHex(0x050C0E);
		for (int32 I = 0; I < 8; ++I)
		{
			const float T = (static_cast<float>(I) + 0.5f) / 8.0f;
			Ui.Rect(MixColor(TopC, BotC, T), 0.0f, SH * static_cast<float>(I) / 8.0f, SW, SH / 8.0f + 0.5f, 0.92f);
		}
		Ui.SoftBand(SW * 0.04f, -SH * 0.06f, SW * 0.55f, SH * 0.62f, 0.15f, ColCyanDeep);
		Ui.SoftBand(SW * 0.96f, SH * 0.64f, SW * 0.42f, SH * 0.40f, 0.12f, ColWarmBronze);
		DrawStarTrail(Ui, SW * 0.88f, SH * 0.01f, SH * 0.24f, SH * 0.36f, Deg(112.0f), Deg(174.0f), 10, 1, ColIvory, 0.24f);
		DrawStarTrail(Ui, SW * 0.07f, SH * 1.02f, SH * 0.26f, SH * 0.39f, Deg(205.0f), Deg(268.0f), 9, 2, ColCyan, 0.20f);
	}

	void DrawMapHeader(FUI& Ui, const FMapLayout& L, const AChaogeGameMode* GM)
	{
		using namespace ChaogeWorldData;
		const float U = L.U;
		const float SW = Ui.SW;
		const float TitleScale = 2.02f * U;
		const float TX = L.MarginX + 9.0f * U;
		const float TH = Ui.LineHeight(TitleScale);

		Ui.Arc(SW - L.MarginX - 28.0f * U, L.TopY + 10.0f * U, 62.0f * U, Deg(184.0f), Deg(266.0f), ColGold, 0.8f, 0.24f, 16);
		Ui.Diamond(SW - L.MarginX - 28.0f * U, L.TopY + 10.0f * U, 2.2f * U, ColGoldBright, 0.8f, 0.7f);

		Ui.Line(L.MarginX, L.TopY + 2.0f * U, L.MarginX, L.TopY + 2.0f * U + TH * 0.9f, ColGold, 1.6f, 0.9f);
		Ui.Diamond(L.MarginX, L.TopY + 2.0f * U - 2.6f * U, 2.2f * U, ColGoldBright, 0.8f, 0.9f);
		Ui.Text(TEXT("朝歌舆图"), TX, L.TopY - 3.0f * U, ColIvory, TitleScale, 0, false, 0.98f);
		Ui.Text(TEXT("山河行路录 · 八处地标"), TX, L.TopY - 3.0f * U + TH + 0.2f * U, ColCyan, 0.93f * U, 0, false, 0.82f);

		int32 VisitedCount = 0;
		const int32 Visited = GM->GetVisitedMask();
		for (int32 I = 0; I < NumRegions; ++I)
		{
			if ((Visited & (1 << I)) != 0) ++VisitedCount;
		}
		const FString Info = FString::Printf(TEXT("天象 · %s   |   浸泡湖 解冻 %d%%   |   已访 %d / %d"),
			*GM->GetSkyLabel(), FMath::RoundToInt(GM->GetThaw() * 100.0f), VisitedCount, NumRegions);
		const float IS = Ui.FitScale(Info, 0.96f * U, SW * 0.46f, 0.78f * U);
		const float InfoY = L.TopY + 6.0f * U;
		Ui.Text(Info, SW - L.MarginX, InfoY, ColIvory, IS, 2, false, 0.92f);
		Ui.Text(TEXT("星轨为引 · 步履为墨"), SW - L.MarginX, InfoY + Ui.LineHeight(IS) + 2.0f * U, ColGold, 0.86f * U, 2, false, 0.74f);

		const float HY = L.TopY + L.HeaderH - 4.0f * U;
		const float Cx = SW * 0.5f;
		Ui.Line(L.MarginX, HY, Cx - 12.0f * U, HY, ColGold, 0.85f, 0.34f);
		Ui.Line(Cx + 12.0f * U, HY, SW - L.MarginX, HY, ColGold, 0.85f, 0.34f);
		Ui.Diamond(Cx, HY, 2.6f * U, ColGoldBright, 0.8f, 0.74f);
	}

	void DrawMapFrame(FUI& Ui, const FMapLayout& L)
	{
		const float U = L.U;
		const float Mx = L.SheetX;
		const float My = L.SheetY;
		const float Mw = L.SheetW;
		const float Mh = L.SheetH;
		const float O = 4.5f * U;
		const float X0 = Mx - O;
		const float Y0 = My - O;
		const float X1 = Mx + Mw + O;
		const float Y1 = My + Mh + O;

		Ui.Line(X0, Y0, X1, Y0, ColGold, 1.2f, 0.8f);
		Ui.Line(X1, Y0, X1, Y1, ColGold, 1.2f, 0.8f);
		Ui.Line(X1, Y1, X0, Y1, ColGold, 1.2f, 0.8f);
		Ui.Line(X0, Y1, X0, Y0, ColGold, 1.2f, 0.8f);
		Ui.Line(Mx, My, Mx + Mw, My, ColGoldBright, 0.75f, 0.4f);
		Ui.Line(Mx + Mw, My, Mx + Mw, My + Mh, ColGoldBright, 0.75f, 0.4f);
		Ui.Line(Mx + Mw, My + Mh, Mx, My + Mh, ColGoldBright, 0.75f, 0.4f);
		Ui.Line(Mx, My + Mh, Mx, My, ColGoldBright, 0.75f, 0.4f);

		auto Corner = [&](float Cx, float Cy, float Sx, float Sy)
		{
			Ui.Line(Cx, Cy, Cx + Sx * 22.0f * U, Cy, ColGoldBright, 1.0f, 0.62f);
			Ui.Line(Cx, Cy, Cx, Cy + Sy * 22.0f * U, ColGoldBright, 1.0f, 0.62f);
			Ui.Diamond(Cx + Sx * 7.5f * U, Cy + Sy * 7.5f * U, 2.4f * U, ColGoldBright, 0.8f, 0.82f);
			Ui.Arc(Cx + Sx * 15.0f * U, Cy + Sy * 4.6f * U, 2.6f * U, 0.0f, 2.0f * PI, ColPatina, 0.8f, 0.58f, 8);
		};
		Corner(X0, Y0, 1.0f, 1.0f);
		Corner(X1, Y0, -1.0f, 1.0f);
		Corner(X0, Y1, 1.0f, -1.0f);
		Corner(X1, Y1, -1.0f, -1.0f);

		DrawWindEtch(Ui, Mx + Mw * 0.60f, Y0 - 1.2f * U, 64.0f * U, Deg(-1.2f), 31, ColGold, 0.45f);
		DrawWindEtch(Ui, X0 - 1.5f * U, My + Mh * 0.34f, 44.0f * U, Deg(88.0f), 41, ColGold, 0.38f);
	}

	void DrawMapLegend(FUI& Ui, const FMapLayout& L, const AChaogeGameMode* GM)
	{
		const float U = L.U;
		float LX = L.SheetX + 2.0f * U;
		float LY = L.LegendY;
		const float TxtS = 0.9f * U;
		const float RowStep = Ui.LineHeight(TxtS) + 3.0f * U;
		const float SwW = 26.0f * U;

		auto Item = [&](int32 Kind, const FLinearColor& C, const FString& Txt)
		{
			const float TW = static_cast<float>(Ui.Measure(Txt, TxtS).X);
			const float Need = SwW + 6.0f * U + TW;
			if (LX + Need > L.SheetX + L.SheetW && LX > L.SheetX + 2.0f * U)
			{
				LX = L.SheetX + 2.0f * U;
				LY += RowStep;
			}
			const float SY = LY + Ui.LineHeight(TxtS) * 0.52f;
			if (Kind == 0)
			{
				Ui.Line(LX, SY, LX + SwW, SY, C, 2.4f, 0.95f);
			}
			else if (Kind == 1)
			{
				Ui.Dashed(LX, SY, LX + SwW, SY, C, 1.35f, 6.5f * U, 4.2f * U, 0.9f);
			}
			else if (Kind == 2)
			{
				Ui.Dashed(LX, SY, LX + SwW, SY, C, 1.35f, 2.6f * U, 4.0f * U, 0.9f);
				Ui.Disc(LX + 3.0f * U, SY, 1.7f * U, C, 0.95f);
			}
			else
			{
				Ui.Line(LX, SY, LX + SwW, SY, ColCyan, 2.2f, 0.95f);
				Ui.Line(LX + 3.0f * U, SY - 2.0f * U, LX + SwW - 3.0f * U, SY - 2.0f * U, ColPatina, 0.7f, 0.6f);
			}
			Ui.Text(Txt, LX + SwW + 6.0f * U, LY, ColIvory, TxtS, 0, true, 0.86f);
			LX += Need + 14.0f * U;
		};

		Item(0, ColGoldBright, TEXT("朝歌主线 1946 m"));
		Item(1, ColCyan, TEXT("侧径与巡道"));
		const bool bTrans = GM->IsTransportUnlocked();
		Item(2, bTrans ? ColGoldBright : ColIvoryDim, bTrans ? FString(TEXT("运卷道 已启 / 崖梯")) : FString(TEXT("运卷道 未启 / 崖梯")));
		Item(3, ColCyan, TEXT("双湖 / 裂谷"));
	}

	void DrawMapEnvironmentLabels(FUI& Ui, const FMapLayout& L, const AChaogeGameMode* GM)
	{
		using namespace ChaogeWorldData;
		const float U = L.U;

		// 裂谷（锚点略上移 2 m，文字 0.84U，夹在 D 标注与 C 圆标之间不碰撞）
		{
			const FVector2D RP = MapToSheet(-198.0f, 110.0f, L);
			const float Rx = static_cast<float>(RP.X);
			const float Ry = static_cast<float>(RP.Y);
			const FString T = TEXT("裂谷 · 上层贴壁 / 下层冰沟");
			const float S = Ui.FitScale(T, 0.84f * U, L.SheetW * 0.30f, 0.66f * U);
			Ui.Text(T, Rx, Ry - Ui.LineHeight(S) * 0.5f, ColIvoryDim, S, 1, true, 0.86f);
		}

		// 双湖
		{
			const FVector2D PH = MapToSheet(HotWater.X, HotWater.Z, L);
			const float Phx = static_cast<float>(PH.X);
			const float Phy = static_cast<float>(PH.Y);
			const float S = 0.96f * U;
			const float LH = Ui.LineHeight(S);
			const FString T = TEXT("避热湖");
			const float TW = static_cast<float>(Ui.Measure(T, S).X);
			const float StartX = Phx - (TW + 16.0f * U) * 0.5f;
			IconWave(Ui, StartX + 6.0f * U, Phy, 12.0f * U, ColCyan, 0.92f);
			Ui.Text(T, StartX + 17.0f * U, Phy - LH * 0.5f, ColCyan, S, 0, true, 0.95f);

			const FVector2D PS = MapToSheet(SoakWater.X, SoakWater.Z, L);
			const float Psx = static_cast<float>(PS.X);
			const float Psy = static_cast<float>(PS.Y);
			const bool bThawed = GM->GetThaw() >= 0.5f;
			const FLinearColor LC = bThawed ? MixColor(ColCyan, ColGood, 0.55f) : ColCyan;
			const FString T2 = TEXT("浸泡湖");
			const float TW2 = static_cast<float>(Ui.Measure(T2, S).X);
			const float StartX2 = Psx - (TW2 + 16.0f * U) * 0.5f;
			const float Y2 = Psy - 5.0f * U;
			IconWave(Ui, StartX2 + 6.0f * U, Y2, 12.0f * U, LC, 0.92f);
			Ui.Text(T2, StartX2 + 17.0f * U, Y2 - LH * 0.5f, LC, S, 0, true, 0.95f);
			const FString ST = bThawed ? TEXT("已解冻") : TEXT("冰封");
			Ui.Text(ST, Psx, Y2 + LH * 0.5f + 1.0f * U, bThawed ? ColGood : ColIvoryDim, 0.78f * U, 1, true, 0.86f);
		}

		// 王宫金字塔：标注置于塔尖上方，避开 G 与 H 的标注
		{
			float MinCY = 1.0e9f;
			for (int32 I = 0; I < 4; ++I)
			{
				MinCY = FMath::Min(MinCY, static_cast<float>(MapToSheet(PyramidCorners[I].X, PyramidCorners[I].Z, L).Y));
			}
			const FVector2D PCtr = MapToSheet(PyramidCenterX, PyramidCenterZ, L);
			const float S = 0.9f * U;
			const FString T = TEXT("王宫金字塔");
			const float TW = static_cast<float>(Ui.Measure(T, S).X);
			const float CX = FMath::Clamp(static_cast<float>(PCtr.X), L.SheetX + TW * 0.5f + 6.0f * U, L.SheetX + L.SheetW - TW * 0.5f - 6.0f * U);
			const float LY = FMath::Max(L.SheetY + 5.0f * U, MinCY - Ui.LineHeight(S) - 7.0f * U);
			Ui.Text(T, CX, LY, ColGoldBright, S, 1, true, 0.92f);
		}
	}

	void DrawMapLandmarks(FUI& Ui, const FMapLayout& L, const AChaogeGameMode* GM, float AnimTime)
	{
		using namespace ChaogeWorldData;
		const float U = L.U;
		const int32 Cur = GM->GetCurrentRegion();
		const int32 Vis = GM->GetVisitedMask();
		const float R = L.MarkerR;

		// 圆标：当前冷青呼吸环 / 已访矿金环 / 未访虚线环
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const FVector2D P = MapToSheet(Regions[I].X, Regions[I].Z, L);
			const float Px = static_cast<float>(P.X);
			const float Py = static_cast<float>(P.Y);
			const bool bCur = I == Cur;
			const bool bVis = (Vis & (1 << I)) != 0;
			const float Hov = Clamp01(RegionHover[I]);

			if (bCur)
			{
				const float Pr = R + 4.4f * U + 2.0f * U * FMath::Sin(AnimTime * 2.7f);
				Ui.Ring(Px, Py, Pr, ColCyan, 1.0f, 0.42f, 22);
				Ui.Arc(Px, Py, R + 3.2f * U, Deg(200.0f), Deg(250.0f), ColGoldBright, 1.0f, 0.75f, 8);
				Ui.Arc(Px, Py, R + 3.2f * U, Deg(20.0f), Deg(70.0f), ColGoldBright, 1.0f, 0.75f, 8);
			}
			if (Hov > 0.01f)
			{
				Ui.Ring(Px, Py, R + 5.0f * U, ColGoldBright, 1.2f, 0.72f * Hov, 22);
			}
			Ui.Disc(Px, Py, R, ColInkDeep, bCur ? 0.66f : (bVis ? 0.54f : 0.38f));
			if (bCur)
			{
				Ui.Ring(Px, Py, R, ColCyan, 1.8f, 0.98f, 22);
			}
			else if (bVis)
			{
				Ui.Ring(Px, Py, R, ColGold, 1.35f + 0.3f * Hov, 0.92f, 22);
			}
			else
			{
				for (int32 K = 0; K < 12; ++K)
				{
					const float Ang = static_cast<float>(K) * (PI / 6.0f);
					Ui.Arc(Px, Py, R, Ang + Deg(4.0f), Ang + Deg(22.0f), ColIvoryDim, 1.0f, 0.72f, 2);
				}
			}
			if (bVis || bCur)
			{
				Ui.Diamond(Px, Py - R - 2.3f * U, 1.7f * U, bCur ? ColCyan : ColGoldBright, 0.8f, 0.9f);
			}
			const float LS = 1.2f * U;
			FLinearColor LC = bCur ? ColIvory : (bVis ? ColIvory : ColIvoryDim);
			LC = MixColor(LC, ColGoldBright, Hov);
			Ui.Text(LetterOf(Regions[I].Id), Px, Py - Ui.LineHeight(LS) * 0.5f, LC, LS, 1, true, 0.98f);

			if (Hov > 0.25f)
			{
				const FString KeyS = FString::Printf(TEXT("%d"), I + 1);
				const float KS = 0.74f * U;
				const float KH = Ui.KeyCapHeight(KS);
				const float KW = Ui.KeyCapWidth(KeyS, KS);
				Ui.KeyCap(Px - KW * 0.5f, Py - R - KH - 6.0f * U, KeyS, ColGoldBright, KS, Hov);
			}
		}

		// 标注：第二个循环绘制，保证文字压在圆标与路线之上
		const float LabelS = 0.95f * U;
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const FVector2D P = MapToSheet(Regions[I].X, Regions[I].Z, L);
			const float Px = static_cast<float>(P.X);
			const float Py = static_cast<float>(P.Y);
			const bool bCur = I == Cur;
			const bool bVis = (Vis & (1 << I)) != 0;
			const float Hov = Clamp01(RegionHover[I]);
			FLinearColor LC = bCur ? ColCyan : (bVis ? ColIvory : ColIvoryDim);
			LC = MixColor(LC, ColGoldBright, Hov);
			const float LA = 0.8f + 0.16f * (bVis || bCur ? 1.0f : 0.5f) + 0.04f * Hov;
			const FString L1 = FString::Printf(TEXT("%s +%.0fm"), Regions[I].Name, Regions[I].Elev);

			if (I == 6)
			{
				// G 靠右且压在金字塔南角：标注放左侧并用短引线相连
				const float MaxW = FMath::Max(60.0f * U, Px - R - 10.0f * U - (L.SheetX + 6.0f * U));
				const float S = Ui.FitScale(L1, LabelS, MaxW, 0.74f * U);
				const float TX = Px - R - 10.0f * U;
				const float TY = Py - Ui.LineHeight(S) * 0.5f;
				Ui.Line(TX + 2.0f * U, Py, Px - R - 2.0f * U, Py, LC, 0.8f, 0.42f);
				Ui.Diamond(Px - R - 1.5f * U, Py, 1.5f * U, LC, 0.75f, 0.72f);
				Ui.Text(L1, TX, TY, LC, S, 2, true, LA);
			}
			else
			{
				const float MaxLabelW = L.SheetW * 0.23f;
				const float S = Ui.FitScale(L1, LabelS, MaxLabelW, 0.74f * U);
				const float TW = static_cast<float>(Ui.Measure(L1, S).X);
				const float CX = FMath::Clamp(Px, L.SheetX + TW * 0.5f + 6.0f * U, L.SheetX + L.SheetW - TW * 0.5f - 6.0f * U);
				const float TY = Py + R + 4.5f * U;
				Ui.Text(L1, CX, TY, LC, S, 1, true, LA);
				if (I == 5)
				{
					Ui.Text(TEXT("十三座同相"), CX, TY + Ui.LineHeight(S) + 0.6f * U, ColCyan, 0.8f * U, 1, true, 0.84f);
				}
			}
		}
	}

	void DrawMapPlayerMarker(FUI& Ui, const FMapLayout& L, const AChaogeCharacter* Hero, const AChaogePlayerController* PC, float AnimTime)
	{
		using namespace ChaogeWorldData;
		const float U = L.U;
		const FVector Loc = Hero->GetActorLocation();
		const FVector2D P = MapToSheet(static_cast<float>(Loc.X * 0.01), static_cast<float>(Loc.Y * 0.01), L);
		const float Px = static_cast<float>(P.X);
		const float Py = static_cast<float>(P.Y);
		const float YawRad = FMath::DegreesToRadians(static_cast<float>(PC->GetControlRotation().Yaw));
		const FVector2D Dir(FMath::Cos(YawRad), FMath::Sin(YawRad));
		const FVector2D Perp(-Dir.Y, Dir.X);
		const FVector2D Tip = P + Dir * 15.5f * U;
		const FVector2D Left = P - Dir * 6.5f * U + Perp * 7.0f * U;
		const FVector2D Right = P - Dir * 6.5f * U - Perp * 7.0f * U;
		const FVector2D Tail = P - Dir * 10.5f * U;
		const float Pr = 15.5f * U + 2.0f * U * FMath::Sin(AnimTime * 3.0f);

		Ui.Ring(Px, Py, Pr, ColCyan, 1.0f, 0.30f, 20);
		auto Seg = [&](const FVector2D& A, const FVector2D& B, float Thick, const FLinearColor& C, float Alpha)
		{
			Ui.Line(static_cast<float>(A.X), static_cast<float>(A.Y), static_cast<float>(B.X), static_cast<float>(B.Y), C, Thick, Alpha);
		};
		Seg(Tip, Left, 3.8f, ColInkDeep, 0.84f);
		Seg(Left, Tail, 3.8f, ColInkDeep, 0.84f);
		Seg(Tail, Right, 3.8f, ColInkDeep, 0.84f);
		Seg(Right, Tip, 3.8f, ColInkDeep, 0.84f);
		Seg(Tip, Left, 1.8f, ColCyan, 0.98f);
		Seg(Left, Tail, 1.8f, ColCyan, 0.98f);
		Seg(Tail, Right, 1.8f, ColCyan, 0.98f);
		Seg(Right, Tip, 1.8f, ColCyan, 0.98f);
		Seg(P, Tail, 1.1f, ColCyanDeep, 0.85f);
		Ui.Disc(Px, Py, 4.6f * U, ColInkDeep, 0.9f);
		Ui.Disc(Px, Py, 3.0f * U, ColCyan, 0.98f);
		Ui.Disc(Px, Py, 1.4f * U, ColIvory, 0.98f);

		// 不在已有圆标上重复压字；离开地标后再显示“旅人”
		float MinD = 1.0e9f;
		for (int32 I = 0; I < NumRegions; ++I)
		{
			const FVector2D Q = MapToSheet(Regions[I].X, Regions[I].Z, L);
			const float Dx = Px - static_cast<float>(Q.X);
			const float Dy = Py - static_cast<float>(Q.Y);
			MinD = FMath::Min(MinD, FMath::Sqrt(Dx * Dx + Dy * Dy));
		}
		if (MinD > L.MarkerR * 2.6f)
		{
			Ui.Text(TEXT("旅人"), Px, Py + 12.5f * U, ColCyan, 0.84f * U, 1, true, 0.88f);
		}
	}

	void DrawMapOrientation(FUI& Ui, const FMapLayout& L)
	{
		const float U = L.U;
		const float Mx = L.SheetX;
		const float My = L.SheetY;
		const float Mw = L.SheetW;
		const float Mh = L.SheetH;

		// 指北针放在右下留白处，避免与王宫金字塔和 G 标注重叠
		const float Nx = Mx + Mw - 25.0f * U;
		const float Ny = My + Mh - 26.0f * U;
		const float NR = 11.0f * U;
		Ui.Ring(Nx, Ny, NR, ColGold, 1.0f, 0.72f, 18);
		Ui.Line(Nx, Ny + NR * 0.72f, Nx, Ny - NR * 0.72f, ColIvory, 1.5f, 0.95f);
		Ui.Line(Nx, Ny - NR * 0.72f, Nx - NR * 0.36f, Ny - NR * 0.28f, ColIvory, 1.2f, 0.95f);
		Ui.Line(Nx, Ny - NR * 0.72f, Nx + NR * 0.36f, Ny - NR * 0.28f, ColIvory, 1.2f, 0.95f);
		Ui.Line(Nx - NR * 0.62f, Ny + NR * 0.14f, Nx + NR * 0.62f, Ny + NR * 0.14f, ColGold, 0.9f, 0.7f);
		Ui.Diamond(Nx, Ny - NR * 0.72f - 2.4f * U, 1.5f * U, ColGoldBright, 0.75f, 0.95f);
		Ui.Text(TEXT("北"), Nx, Ny - NR - Ui.LineHeight(0.82f * U) - 1.5f * U, ColIvory, 0.82f * U, 1, true, 0.9f);

		// 比例尺
		const float X0 = Mx + 16.0f * U;
		const float Y0 = My + Mh - 15.0f * U;
		const float Len = Mw * (128.0f / 1536.0f);
		Ui.Line(X0, Y0, X0 + Len, Y0, ColIvory, 1.5f, 0.9f);
		Ui.Line(X0, Y0 - 3.2f * U, X0, Y0 + 3.2f * U, ColIvory, 1.2f, 0.9f);
		Ui.Line(X0 + Len, Y0 - 3.2f * U, X0 + Len, Y0 + 3.2f * U, ColIvory, 1.2f, 0.9f);
		Ui.Line(X0 + Len * 0.5f, Y0 - 2.2f * U, X0 + Len * 0.5f, Y0 + 2.2f * U, ColIvoryDim, 0.9f, 0.7f);
		Ui.Text(TEXT("128 m"), X0 + Len * 0.5f, Y0 - Ui.LineHeight(0.82f * U) - 3.5f * U, ColIvory, 0.82f * U, 1, true, 0.9f);
	}

}

// ============================================================================
// AChaogeHUD
// ============================================================================

AChaogeHUD::AChaogeHUD()
{
	PrimaryActorTick.bCanEverTick = false;
}

void AChaogeHUD::EnsureMapTexture()
{
	if (bTriedMapTexture) return;
	bTriedMapTexture = true;
	using namespace ChaogeWorldData;
	UTexture2D* Tex = UTexture2D::CreateTransient(MapCols, MapRows, PF_B8G8R8A8);
	if (!Tex) return;
	Tex->SRGB = true;
	TArray<FColor> Pixels;
	Pixels.SetNumUninitialized(MapCols * MapRows);
	for (int32 I = 0; I < MapCols * MapRows; ++I)
	{
		Pixels[I] = FColor(MapColors[I * 3], MapColors[I * 3 + 1], MapColors[I * 3 + 2], 255);
	}
	if (Tex->GetPlatformData() && Tex->GetPlatformData()->Mips.Num() > 0)
	{
		FTexture2DMipMap& Mip = Tex->GetPlatformData()->Mips[0];
		void* Dest = Mip.BulkData.Lock(LOCK_READ_WRITE);
		if (Dest)
		{
			FMemory::Memcpy(Dest, Pixels.GetData(), Pixels.Num() * sizeof(FColor));
		}
		Mip.BulkData.Unlock();
		Tex->UpdateResource();
	}
	MapTexture = Tex;
}

void AChaogeHUD::ComputeMapLayout(float& OutX, float& OutY, float& OutW, float& OutH) const
{
	const float SW = Canvas ? static_cast<float>(Canvas->SizeX) : 1280.0f;
	const float SH = Canvas ? static_cast<float>(Canvas->SizeY) : 720.0f;
	const FMapLayout L = MakeMapLayout(SW, SH);
	OutX = L.SheetX;
	OutY = L.SheetY;
	OutW = L.SheetW;
	OutH = L.SheetH;
}

FVector2D AChaogeHUD::MapPoint(float WorldX, float WorldZ, float Mx, float My, float Mw, float Mh) const
{
	return FVector2D(Mx + (WorldX + 768.0f) / 1536.0f * Mw, My + (WorldZ + 384.0f) / 768.0f * Mh);
}

// ============================================================================
// 入口与呈现状态推进
// ============================================================================

void AChaogeHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas || !GEngine) return;
	AChaogePlayerController* PC = Cast<AChaogePlayerController>(GetOwningPlayerController());
	if (!PC) return;
	AChaogeGameMode* GM = GetWorld() ? Cast<AChaogeGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	AChaogeCharacter* Hero = Cast<AChaogeCharacter>(PC->GetPawn());
	if (!GM || !Hero) return;

	const double Now = FPlatformTime::Seconds();
	float Dt = LastFrameSeconds > 0.0 ? static_cast<float>(Now - LastFrameSeconds) : (1.0f / 60.0f);
	Dt = FMath::Clamp(Dt, 0.0f, 0.1f);
	LastFrameSeconds = Now;
	LastDeltaSeconds = Dt;

	if (GM->IsHudHidden())
	{
		NormalAlpha = 0.0f;
		MapAlpha = 0.0f;
		return;
	}
	AnimTime += Dt;

	const bool bMap = PC->IsMapOpen();
	NormalAlpha = FMath::FInterpTo(NormalAlpha, bMap ? 0.0f : 1.0f, Dt, bMap ? 11.0f : 5.5f);
	MapAlpha = FMath::FInterpTo(MapAlpha, bMap ? 1.0f : 0.0f, Dt, 10.0f);
	if (NormalAlpha < 0.004f) NormalAlpha = 0.0f;
	if (MapAlpha < 0.004f) MapAlpha = 0.0f;
	if (NormalAlpha > 0.996f) NormalAlpha = 1.0f;
	if (MapAlpha > 0.996f) MapAlpha = 1.0f;

	// 地标揭示：首次进入与重访均触发约 5 秒的淡入淡出
	const int32 Reg = GM->GetCurrentRegion();
	if (Reg != LastRegion)
	{
		if (Reg >= 0) RegionBannerAge = 0.0f;
		LastRegion = Reg;
	}
	RegionBannerAge = FMath::Min(RegionBannerAge + Dt, 30.0f);

	// 当前目标与履迹更新脉冲
	const FString ObjNow = GM->GetObjectiveText();
	if (ObjNow != LastObjectiveText)
	{
		if (!LastObjectiveText.IsEmpty()) ObjectivePulse = 1.0f;
		LastObjectiveText = ObjNow;
	}
	ObjectivePulse = FMath::Max(0.0f, ObjectivePulse - Dt * 0.55f);
	const FString JrnNow = GM->GetJournalLine(0);
	if (JrnNow != LastJournalLine)
	{
		if (!LastJournalLine.IsEmpty()) JournalPulse = 1.0f;
		LastJournalLine = JrnNow;
	}
	JournalPulse = FMath::Max(0.0f, JournalPulse - Dt * 0.42f);

	// 情境交互提示与观星进度
	const FString PromptNow = GM->GetInteractPrompt();
	const bool bObsNow = GM->IsObserving();
	if (!PromptNow.IsEmpty()) ShownPromptText = PromptNow;
	PromptAlpha = FMath::FInterpTo(PromptAlpha, (!PromptNow.IsEmpty() || bObsNow) ? 1.0f : 0.0f, Dt, 10.0f);
	ObserveAlpha = FMath::FInterpTo(ObserveAlpha, bObsNow ? 1.0f : 0.0f, Dt, 10.0f);
	if (PromptNow.IsEmpty() && !bObsNow && PromptAlpha < 0.025f)
	{
		PromptAlpha = 0.0f;
		ShownPromptText.Reset();
	}
	if (!bObsNow && ObserveAlpha < 0.02f) ObserveAlpha = 0.0f;

	// 巨摆节律：仅在 F 区域或 105 m 内且非飞行时出现
	const FVector HeroLoc = Hero->GetActorLocation();
	const double DistF = FVector::Dist2D(HeroLoc, FVector(510.0 * 100.0, -148.0 * 100.0, 0.0));
	const bool bPendTarget = !Hero->IsFlying() && (Reg == 5 || DistF < 10500.0);
	PendulumAlpha = FMath::FInterpTo(PendulumAlpha, bPendTarget ? 1.0f : 0.0f, Dt, 4.0f);
	if (!bPendTarget && PendulumAlpha < 0.02f) PendulumAlpha = 0.0f;

	// 失温求援
	const bool bRescue = GM->GetRescueRemaining() > 0.0f;
	RescueAlpha = FMath::FInterpTo(RescueAlpha, bRescue ? 1.0f : 0.0f, Dt, 9.0f);
	if (!bRescue && RescueAlpha < 0.02f) RescueAlpha = 0.0f;

	// Toast：按真实剩余时间控制淡出，新消息重置年龄
	ToastAlpha = 0.0f;
	const FString& ToastNow = GM->GetToastText();
	const float ToastRem = GM->GetToastRemaining();
	if (ToastRem > 0.0f && !ToastNow.IsEmpty())
	{
		if (ToastNow != LastToastText || ToastRem > LastToastRemaining + 0.25f)
		{
			LastToastText = ToastNow;
			ToastAge = 0.0f;
		}
		else
		{
			ToastAge += Dt;
		}
		LastToastRemaining = ToastRem;
		ToastAlpha = EaseInOut(Clamp01(ToastAge / 0.24f)) * EaseInOut(Clamp01(ToastRem / 0.55f));
		// 地标揭示卡已显示“抵达 X · 地名”时，不重复绘制同文的抵达 Toast；其他关键 Toast 不受影响
		if (Reg >= 0 && RegionBannerAge < 3.5f)
		{
			using namespace ChaogeWorldData;
			const FRegionDef& RR = Regions[FMath::Clamp(Reg, 0, NumRegions - 1)];
			const FString Arrival = FString::Printf(TEXT("抵达 %s · %s"), *LetterOf(RR.Id), RR.Name);
			if (ToastNow == Arrival) ToastAlpha = 0.0f;
		}
	}
	else
	{
		LastToastRemaining = -1.0f;
		ToastAge = 0.0f;
		LastToastText.Reset();
	}

	// 普通 HUD 与舆图交叉淡入淡出；退出地图输入模式后仍让舆图自然收束
	if (NormalAlpha > 0.004f) DrawNormalHud(GM, Hero, PC);
	if (MapAlpha > 0.004f) DrawMap(GM, Hero, PC);
}

// ============================================================================
// 普通 HUD 编排
// ============================================================================

void AChaogeHUD::DrawNormalHud(AChaogeGameMode* GM, AChaogeCharacter* Hero, AChaogePlayerController* PC)
{
	using namespace ChaogeWorldData;
	(void)PC; // 普通 HUD 只读 GameMode / Character 状态；地图输入由 DrawHUD 与控制器处理
	const float SW = static_cast<float>(Canvas->SizeX);
	const float SH = static_cast<float>(Canvas->SizeY);
	const float U = ComputeUiScale(SH);

	FUI Ui;
	Ui.Init(this, Canvas, NormalAlpha, U, AnimTime, &WrapCache);

	int32 Reg = GM->GetCurrentRegion();
	float BannerAlpha = 0.0f;
	if (Reg >= 0)
	{
		const float In = EaseInOut(Clamp01(RegionBannerAge / 0.45f));
		const float Out = 1.0f - EaseInOut(Clamp01((RegionBannerAge - 4.1f) / 1.0f));
		BannerAlpha = FMath::Min(In, Out);
	}

	DrawRegionIdentity(Ui, GM, BannerAlpha, RegionBannerAge);
	DrawObjective(Ui, GM, ObjectivePulse, JournalPulse);
	DrawSundial(Ui, GM, Hero);
	DrawVitals(Ui, GM, Hero);
	DrawKeyHints(Ui);

	// 正下堆叠：观星/交互贴近底部锚点；巨摆节律与失温求援向其上叠放
	const float CenterTop = SH - 174.0f * U;
	const float PendH = 70.0f * U;
	const float PendY = CenterTop - 8.0f * U - PendH;
	DrawPromptAndObserve(Ui, GM, ShownPromptText, PromptAlpha, ObserveAlpha);

	if (RescueAlpha > 0.01f)
	{
		const float RescueBottom = (PendulumAlpha > 0.02f) ? (PendY - 10.0f * U) : (CenterTop - 10.0f * U);
		DrawRescue(Ui, GM, RescueBottom, RescueAlpha);
	}
	if (PendulumAlpha > 0.01f)
	{
		DrawPendulum(Ui, GM, PendY, PendulumAlpha);
	}

	if (ToastAlpha > 0.01f && !GM->GetToastText().IsEmpty())
	{
		// Toast 始终位于顶部 HUD 之下、画面主体之上，不遮挡地标揭示与目标
		DrawToast(Ui, SH * 0.215f, ToastAlpha, ToastAge, GM->GetToastText());
	}
}

// ============================================================================
// 全屏舆图命中测试：与 DrawMap 共用 MakeMapLayout / RegionAtMouse
// ============================================================================

bool AChaogeHUD::HitTestMap(const FVector2D& MousePos, int32& OutRegion) const
{
	if (!Canvas) return false;
	AChaogePlayerController* PC = Cast<AChaogePlayerController>(GetOwningPlayerController());
	if (!PC || !PC->IsMapOpen()) return false;
	AChaogeGameMode* GM = GetWorld() ? Cast<AChaogeGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	if (GM && GM->IsHudHidden()) return false;
	const FMapLayout L = MakeMapLayout(static_cast<float>(Canvas->SizeX), static_cast<float>(Canvas->SizeY));
	int32 Region = -1;
	if (!RegionAtMouse(static_cast<float>(MousePos.X), static_cast<float>(MousePos.Y), L, Region)) return false;
	OutRegion = Region;
	return true;
}

// ============================================================================
// 全屏舆图主绘制
// ============================================================================

void AChaogeHUD::DrawMap(AChaogeGameMode* GM, AChaogeCharacter* Hero, AChaogePlayerController* PC)
{
	using namespace ChaogeWorldData;
	const float SW = static_cast<float>(Canvas->SizeX);
	const float SH = static_cast<float>(Canvas->SizeY);
	const FMapLayout L = MakeMapLayout(SW, SH);
	const float U = L.U;
	const float Mx = L.SheetX;
	const float My = L.SheetY;
	const float Mw = L.SheetW;
	const float Mh = L.SheetH;
	FUI Ui;
	Ui.Init(this, Canvas, MapAlpha, U, AnimTime, &WrapCache);

	// 鼠标悬停：地标圆标与行路索引共用几何命中
	float MouseX = 0.0f;
	float MouseY = 0.0f;
	int32 Hover = -1;
	if (PC && PC->GetMousePosition(MouseX, MouseY))
	{
		int32 R = -1;
		if (RegionAtMouse(MouseX, MouseY, L, R)) Hover = R;
	}
	for (int32 I = 0; I < NumRegions; ++I)
	{
		RegionHover[I] = FMath::FInterpTo(RegionHover[I], I == Hover ? 1.0f : 0.0f, LastDeltaSeconds, 14.0f);
		if (RegionHover[I] < 0.01f) RegionHover[I] = 0.0f;
	}

	DrawMapBackdrop(Ui);
	DrawMapHeader(Ui, L, GM);

	// ---- 图纸底图 ----
	Ui.Rect(ColInkDeep, Mx - 5.5f * U, My - 5.5f * U, Mw + 11.0f * U, Mh + 11.0f * U, 0.95f);
	Ui.Rect(ColInk, Mx, My, Mw, Mh, 0.98f);
	EnsureMapTexture();
	if (MapTexture)
	{
		// 打开完成时使用标准 9 参数调用；过渡帧以顶点色 Alpha 平滑淡入淡出
		if (MapAlpha >= 0.995f)
		{
			DrawTexture(MapTexture, Mx, My, Mw, Mh, 0.0f, 0.0f, 1.0f, 1.0f);
		}
		else
		{
			DrawTexture(MapTexture, Mx, My, Mw, Mh, 0.0f, 0.0f, 1.0f, 1.0f, FLinearColor(1.0f, 1.0f, 1.0f, MapAlpha));
		}
	}
	else
	{
		// 纹理创建失败时的低开销降级：32x16 采样块，避免逐像素 4608 次绘制
		const int32 FallbackCols = 32;
		const int32 FallbackRows = 16;
		const float Bw = Mw / static_cast<float>(FallbackCols);
		const float Bh = Mh / static_cast<float>(FallbackRows);
		for (int32 Iy = 0; Iy < FallbackRows; ++Iy)
		{
			const int32 Sy = FMath::Clamp(FMath::FloorToInt((static_cast<float>(Iy) + 0.5f) * static_cast<float>(MapRows) / static_cast<float>(FallbackRows)), 0, MapRows - 1);
			for (int32 Ix = 0; Ix < FallbackCols; ++Ix)
			{
				const int32 Sx = FMath::Clamp(FMath::FloorToInt((static_cast<float>(Ix) + 0.5f) * static_cast<float>(MapCols) / static_cast<float>(FallbackCols)), 0, MapCols - 1);
				const int32 O = (Sy * MapCols + Sx) * 3;
				const FLinearColor C = FLinearColor::FromSRGBColor(FColor(MapColors[O], MapColors[O + 1], MapColors[O + 2], 255));
				Ui.Rect(C, Mx + static_cast<float>(Ix) * Bw, My + static_cast<float>(Iy) * Bh, Bw + 0.5f, Bh + 0.5f, 0.98f);
			}
		}
	}

	// 暖铜 / 青绿罩色，让导出底图融入象牙、矿金与冷青的舆图体系
	Ui.Rect(ColInk, Mx, My, Mw, Mh, 0.22f);
	Ui.Rect(ColWarmBronze, Mx, My, Mw, Mh, 0.10f);
	Ui.Rect(ColCyanDeep, Mx, My, Mw, Mh, 0.06f);

	// 72 个 128 m 逻辑格：仅作极淡坐标肌理
	for (int32 I = 0; I <= 12; ++I)
	{
		const float X = Mx + Mw * static_cast<float>(I) / 12.0f;
		Ui.Line(X, My, X, My + Mh, ColIvoryDim, 0.65f, 0.10f);
	}
	for (int32 J = 0; J <= 6; ++J)
	{
		const float Y = My + Mh * static_cast<float>(J) / 6.0f;
		Ui.Line(Mx, Y, Mx + Mw, Y, ColIvoryDim, 0.65f, 0.10f);
	}

	// 图面四周压暗，模拟旧图边缘
	{
		const float BW = Mw * 0.075f / 4.0f;
		const float BH = Mh * 0.10f / 4.0f;
		for (int32 I = 0; I < 4; ++I)
		{
			const float Fade = 1.0f - static_cast<float>(I) * 0.22f;
			Ui.Rect(ColInkDeep, Mx + static_cast<float>(I) * BW, My, BW, Mh, 0.26f * Fade);
			Ui.Rect(ColInkDeep, Mx + Mw - static_cast<float>(I + 1) * BW, My, BW, Mh, 0.26f * Fade);
			Ui.Rect(ColInkDeep, Mx, My + static_cast<float>(I) * BH, Mw, BH, 0.24f * Fade);
			Ui.Rect(ColInkDeep, Mx, My + Mh - static_cast<float>(I + 1) * BH, Mw, BH, 0.24f * Fade);
		}
	}

	// ---- 裂谷 ----
	for (int32 I = 0; I < 6; ++I)
	{
		const FVector2D A = MapToSheet(RiftLine[I].X, RiftLine[I].Z, L);
		const FVector2D B = MapToSheet(RiftLine[I + 1].X, RiftLine[I + 1].Z, L);
		const float Ax = static_cast<float>(A.X);
		const float Ay = static_cast<float>(A.Y);
		const float Bx = static_cast<float>(B.X);
		const float By = static_cast<float>(B.Y);
		Ui.Line(Ax, Ay, Bx, By, ColInkDeep, 4.8f, 0.55f);
		Ui.Dashed(Ax, Ay, Bx, By, ColCyan, 1.05f, 5.0f * U, 4.0f * U, 0.76f);
		const float Dx = Bx - Ax;
		const float Dy = By - Ay;
		const float Len = FMath::Max(1.0f, FMath::Sqrt(Dx * Dx + Dy * Dy));
		const float Ox = -Dy / Len * 2.6f * U;
		const float Oy = Dx / Len * 2.6f * U;
		Ui.Dashed(Ax + Ox, Ay + Oy, Bx + Ox, By + Oy, ColIvoryDim, 0.75f, 3.4f * U, 6.0f * U, 0.28f);
	}

	// ---- 双湖 ----
	const bool bThawed = GM->GetThaw() >= 0.5f;
	DrawLakeOutline(Ui, L, HotWater, LakeHotOutline, ColCyan, 0.95f);
	DrawLakeOutline(Ui, L, SoakWater, LakeSoakOutline, bThawed ? MixColor(ColCyan, ColGood, 0.5f) : ColCyan, bThawed ? 0.96f : 0.84f);

	// ---- 十三座同步巨摆 ----
	{
		const FVector2D Ctr = MapToSheet(520.0f, -140.0f, L);
		const float Rx = 125.0f / 1536.0f * Mw;
		const float Ry = 105.0f / 768.0f * Mh;
		for (int32 K = 0; K < 36; ++K)
		{
			if (K % 4 == 3) continue;
			const float A0 = static_cast<float>(K) * (2.0f * PI / 36.0f);
			const float A1 = static_cast<float>(K + 1) * (2.0f * PI / 36.0f);
			Ui.Line(
				static_cast<float>(Ctr.X) + FMath::Cos(A0) * Rx, static_cast<float>(Ctr.Y) + FMath::Sin(A0) * Ry,
				static_cast<float>(Ctr.X) + FMath::Cos(A1) * Rx, static_cast<float>(Ctr.Y) + FMath::Sin(A1) * Ry,
				ColCyanDeep, 0.95f, 0.34f);
		}
		for (int32 I = 0; I < NumPendulums; ++I)
		{
			const FVector2D P = MapToSheet(Pendulums[I].X, Pendulums[I].Z, L);
			const float Px = static_cast<float>(P.X);
			const float Py = static_cast<float>(P.Y);
			Ui.Line(Px, Py - 6.0f * U, Px, Py + 3.6f * U, ColIvoryDim, 0.95f, 0.62f);
			Ui.Line(Px - 3.0f * U, Py - 6.0f * U, Px + 3.0f * U, Py - 6.0f * U, ColGold, 0.9f, 0.72f);
			Ui.Disc(Px, Py + 3.8f * U, 2.2f * U, ColGoldBright, 0.92f);
		}
	}

	// ---- 路线：先捷径，再侧径，最后金线压在最上层 ----
	for (int32 R = 0; R < NumRoutes; ++R)
	{
		if (Routes[R].bUnlockable) DrawMapRoute(Ui, GM, L, R, AnimTime);
	}
	for (int32 R = 0; R < NumRoutes; ++R)
	{
		if (!Routes[R].bUnlockable && FString(Routes[R].Key) != TEXT("gold")) DrawMapRoute(Ui, GM, L, R, AnimTime);
	}
	for (int32 R = 0; R < NumRoutes; ++R)
	{
		if (FString(Routes[R].Key) == TEXT("gold")) DrawMapRoute(Ui, GM, L, R, AnimTime);
	}

	// ---- 王宫金字塔 ----
	{
		FVector2D Corners[4];
		for (int32 I = 0; I < 4; ++I)
		{
			Corners[I] = MapToSheet(PyramidCorners[I].X, PyramidCorners[I].Z, L);
		}
		const FVector2D Ctr = MapToSheet(PyramidCenterX, PyramidCenterZ, L);
		for (int32 I = 0; I < 4; ++I)
		{
			Ui.Line(static_cast<float>(Corners[I].X), static_cast<float>(Corners[I].Y), static_cast<float>(Ctr.X), static_cast<float>(Ctr.Y), ColIvoryDim, 0.8f, 0.26f);
		}
		const float Tier[3] = { 0.74f, 0.48f, 0.24f };
		const float TierA[3] = { 0.56f, 0.46f, 0.38f };
		for (int32 K = 0; K < 3; ++K)
		{
			for (int32 I = 0; I < 4; ++I)
			{
				const FVector2D A = Ctr + (Corners[I] - Ctr) * Tier[K];
				const FVector2D B = Ctr + (Corners[(I + 1) % 4] - Ctr) * Tier[K];
				Ui.Line(static_cast<float>(A.X), static_cast<float>(A.Y), static_cast<float>(B.X), static_cast<float>(B.Y), ColGold, 1.05f - static_cast<float>(K) * 0.1f, TierA[K]);
			}
		}
		for (int32 I = 0; I < 4; ++I)
		{
			const FVector2D& A = Corners[I];
			const FVector2D& B = Corners[(I + 1) % 4];
			Ui.Line(static_cast<float>(A.X), static_cast<float>(A.Y), static_cast<float>(B.X), static_cast<float>(B.Y), ColGoldBright, 1.35f, 0.92f);
		}
		Ui.Disc(static_cast<float>(Ctr.X), static_cast<float>(Ctr.Y), 4.8f * U, ColInkDeep, 0.82f);
		Ui.Ring(static_cast<float>(Ctr.X), static_cast<float>(Ctr.Y), 3.4f * U, ColGoldBright, 1.1f, 0.95f, 12);
		Ui.Disc(static_cast<float>(Ctr.X), static_cast<float>(Ctr.Y), 1.4f * U, ColGoldBright, 0.96f);
	}

	// ---- 图内标注、地标、旅人、指北与比例尺、青铜蚀刻边框 ----
	DrawMapEnvironmentLabels(Ui, L, GM);
	DrawMapLandmarks(Ui, L, GM, AnimTime);
	DrawMapPlayerMarker(Ui, L, Hero, PC, AnimTime);
	DrawMapOrientation(Ui, L);
	DrawMapFrame(Ui, L);
	DrawMapLegend(Ui, L, GM);

	// ---- 右侧行路索引 ----
	const float Sx = L.SideX;
	const float Sy = L.SideY;
	const float SdW = L.SideW;
	const float SdH = L.SideH;
	const int32 CurReg = GM->GetCurrentRegion();
	const int32 VisMask = GM->GetVisitedMask();
	int32 VisCount = 0;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		if ((VisMask & (1 << I)) != 0) ++VisCount;
	}

	Ui.SoftBand(Sx + SdW * 0.5f, Sy - 16.0f * U, SdW + 92.0f * U, SdH + 32.0f * U, 0.56f, ColInkDeep);
	const float SepX = Sx - L.Gap * 0.5f;
	Ui.Line(SepX, Sy, SepX, Sy + SdH, ColGold, 0.85f, 0.34f);
	Ui.Diamond(SepX, Sy, 2.2f * U, ColGoldBright, 0.8f, 0.7f);
	Ui.Diamond(SepX, Sy + SdH, 2.2f * U, ColGoldBright, 0.8f, 0.7f);

	const float HDX = Sx + 4.0f * U;
	const float HDY = Sy + 4.0f * U;
	const float HScale = 1.12f * U;
	Ui.Text(TEXT("行路索引"), HDX, HDY, ColGoldBright, HScale, 0, true, 0.95f);
	Ui.Text(FString::Printf(TEXT("已访 %d / %d"), VisCount, NumRegions), Sx + SdW - 4.0f * U, HDY + (Ui.LineHeight(HScale) - Ui.LineHeight(0.92f * U)) * 0.5f, ColCyan, 0.92f * U, 2, true, 0.88f);
	Ui.Line(Sx + 4.0f * U, Sy + L.SideHeaderH - 6.0f * U, Sx + SdW - 4.0f * U, Sy + L.SideHeaderH - 6.0f * U, ColGold, 0.8f, 0.28f);

	for (int32 I = 0; I < NumRegions; ++I)
	{
		const float RY = L.RowStart + static_cast<float>(I) * L.RowH;
		const float RH = L.RowH;
		const float MidY = RY + RH * 0.5f;
		const bool bCur = I == CurReg;
		const bool bVis = (VisMask & (1 << I)) != 0;
		const float Hov = Clamp01(RegionHover[I]);

		if (bCur) Ui.Rect(ColGold, Sx + 2.0f * U, RY + 1.0f, SdW - 4.0f * U, RH - 2.0f, 0.12f);
		if (Hov > 0.01f) Ui.Rect(ColGoldBright, Sx + 2.0f * U, RY + 1.0f, SdW - 4.0f * U, RH - 2.0f, 0.12f * Hov);
		const float BarA = bCur ? 0.95f : (Hov > 0.01f ? 0.86f * Hov : (bVis ? 0.44f : 0.0f));
		if (BarA > 0.01f)
		{
			Ui.Line(Sx + 3.5f * U, RY + 5.0f * U, Sx + 3.5f * U, RY + RH - 5.0f * U, bCur ? ColCyan : ColGoldBright, 1.6f, BarA);
		}
		Ui.Line(Sx + 4.0f * U, RY + RH, Sx + SdW - 4.0f * U, RY + RH, ColIvoryDim, 0.7f, 0.12f);

		// 右侧：数字键帽 + 海拔 + 访问状态，从右向左排布
		const FString KeyS = FString::Printf(TEXT("%d"), I + 1);
		const float KeyScale = 0.80f * U;
		const float KeyW = Ui.KeyCapWidth(KeyS, KeyScale);
		const float KeyH = Ui.KeyCapHeight(KeyScale);
		const float KeyX = Sx + SdW - 8.0f * U - KeyW;
		Ui.KeyCap(KeyX, MidY - KeyH * 0.5f, KeyS, bCur ? ColGoldBright : ColGold, KeyScale, bCur ? 1.0f : (0.78f + 0.2f * Hov));

		const float ElScale = 0.9f * U;
		const FString ElStr = FString::Printf(TEXT("+%.0fm"), Regions[I].Elev);
		const float ElW = static_cast<float>(Ui.Measure(ElStr, ElScale).X);
		const float ElX = KeyX - 8.0f * U - ElW;
		Ui.Text(ElStr, ElX, MidY - Ui.LineHeight(ElScale) * 0.5f, ColIvoryDim, ElScale, 0, true, 0.8f);

		const float StScale = 0.9f * U;
		const FString Status = bCur ? TEXT("在此") : (bVis ? TEXT("已访") : TEXT("未访"));
		const float StW = static_cast<float>(Ui.Measure(Status, StScale).X);
		const float StX = ElX - 10.0f * U - StW;
		Ui.Text(Status, StX, MidY - Ui.LineHeight(StScale) * 0.5f, bCur ? ColCyan : (bVis ? ColCyan : ColIvoryDim), StScale, 0, true, (bCur || bVis) ? 0.88f : 0.55f);

		// 左侧：地层圆徽 + 地名
		const float MR = 10.2f * U;
		const float Mx2 = Sx + 21.0f * U;
		Ui.Disc(Mx2, MidY, MR, ColInkDeep, bCur ? 0.64f : 0.42f);
		if (bCur)
		{
			Ui.Ring(Mx2, MidY, MR, ColCyan, 1.35f, 0.96f, 18);
		}
		else if (bVis)
		{
			Ui.Ring(Mx2, MidY, MR, ColGold, 1.15f, 0.86f, 18);
		}
		else
		{
			for (int32 K = 0; K < 8; ++K)
			{
				const float Ang = static_cast<float>(K) * (2.0f * PI / 8.0f);
				Ui.Arc(Mx2, MidY, MR, Ang, Ang + Deg(24.0f), ColIvoryDim, 0.95f, 0.66f, 2);
			}
		}
		const float LetS = 1.0f * U;
		const FLinearColor LetC = MixColor(bCur ? ColIvory : (bVis ? ColGoldBright : ColIvoryDim), ColGoldBright, Hov * 0.5f);
		Ui.Text(LetterOf(Regions[I].Id), Mx2, MidY - Ui.LineHeight(LetS) * 0.5f, LetC, LetS, 1, true, 0.98f);

		const float NameX = Sx + 39.0f * U;
		const float NameMaxW = FMath::Max(24.0f * U, StX - 8.0f * U - NameX);
		const float NScale = 1.02f * U;
		FString Name(Regions[I].Name);
		if (static_cast<float>(Ui.Measure(Name, NScale).X) > NameMaxW)
		{
			Name = Ui.Ellipsize(Name, NameMaxW, NScale);
		}
		FLinearColor NC = bCur ? ColIvory : (bVis ? ColIvory : ColIvoryDim);
		NC = MixColor(NC, ColGoldBright, Hov);
		Ui.Text(Name, NameX, MidY - Ui.LineHeight(NScale) * 0.5f, NC, NScale, 0, true, (bCur || bVis ? 0.96f : 0.76f) + 0.18f * Hov);
	}

	// ---- 地点详情（悬停地点优先，否则当前所在地）----
	{
		const int32 Focus = Hover >= 0 ? Hover : (CurReg >= 0 ? CurReg : 0);
		const FRegionDef& FR = Regions[FMath::Clamp(Focus, 0, NumRegions - 1)];
		const bool bFocusHover = Hover >= 0;
		Ui.Line(Sx + 4.0f * U, L.DetailY - 3.0f * U, Sx + SdW - 4.0f * U, L.DetailY - 3.0f * U, ColGold, 0.8f, 0.3f);
		Ui.Diamond(Sx + 7.5f * U, L.DetailY - 3.0f * U, 2.0f * U, ColGoldBright, 0.75f, 0.82f);

		const float DX = Sx + 4.0f * U;
		const float Wd = SdW - 24.0f * U;
		float Dy = L.DetailY + 2.5f * U;
		const FString FTitle = FString::Printf(TEXT("%s · %s"), *LetterOf(FR.Id), FR.Name);
		const FString Tag = bFocusHover ? FString(TEXT("点击传送")) : (Focus == CurReg ? FString(TEXT("身在此处")) : ((VisMask & (1 << Focus)) != 0 ? FString(TEXT("已访")) : FString(TEXT("未访"))));
		const float TagS = 0.86f * U;
		const float TagW = static_cast<float>(Ui.Measure(Tag, TagS).X);
		const float TScale = Ui.FitScale(FTitle, 1.18f * U, Wd - TagW - 8.0f * U, 0.84f * U);
		Ui.Text(FTitle, DX, Dy, ColGoldBright, TScale, 0, true, 0.96f);
		const FLinearColor TagC = bFocusHover ? ColGoldBright : (Focus == CurReg ? ColCyan : ((VisMask & (1 << Focus)) != 0 ? ColCyan : ColIvoryDim));
		Ui.Text(Tag, Sx + SdW - 6.0f * U, Dy + (Ui.LineHeight(TScale) - Ui.LineHeight(TagS)) * 0.5f, TagC, TagS, 2, true, 0.86f);

		float CurY = Dy + Ui.LineHeight(TScale) + 2.0f * U;
		const float SubS = 0.9f * U;
		const TArray<FString> SubL = Ui.WrapLines(FString(FR.Sub), Wd, SubS, 1);
		CurY = Ui.TextBlock(SubL, DX, CurY, SubS, ColCyan, 1.5f * U, 0, true, 0.84f) + 4.5f * U;

		const float DescS = 0.92f * U;
		const float DescStep = Ui.LineHeight(DescS) + 1.5f * U;
		const float MinJournalH = Ui.LineHeight(0.85f * U) + 6.0f * U;
		const int32 MaxDesc = FMath::Clamp(FMath::FloorToInt((L.DetailBottom - CurY - MinJournalH - 1.0f * U) / FMath::Max(1.0f, DescStep)), 1, 4);
		const TArray<FString> DescL = Ui.WrapLines(FString(FR.Desc), Wd, DescS, MaxDesc);
		CurY = Ui.TextBlock(DescL, DX, CurY, DescS, ColIvoryDim, 1.5f * U, 0, true, 0.88f) + 5.0f * U;

		const FString Journal = GM->GetJournalLine(0);
		const float JScale = 0.85f * U;
		const float JStep = Ui.LineHeight(JScale) + 1.5f * U;
		int32 MaxJ = FMath::Clamp(FMath::FloorToInt((L.DetailBottom - CurY - 2.0f * U) / FMath::Max(1.0f, JStep)), 0, 2);
		if (!Journal.IsEmpty() && MaxJ > 0)
		{
			Ui.Line(DX, CurY - 2.5f * U, Sx + SdW - 4.0f * U, CurY - 2.5f * U, ColGold, 0.7f, 0.22f);
			TArray<FString> JL = Ui.WrapLines(Journal, Wd - 11.0f * U, JScale, MaxJ);
			const int32 FitJ = FMath::Clamp(FMath::FloorToInt((L.DetailBottom - CurY - 1.0f * U) / FMath::Max(1.0f, JStep)), 0, 2);
			if (JL.Num() > FitJ)
			{
				if (FitJ > 0) JL = Ui.WrapLines(Journal, Wd - 11.0f * U, JScale, FitJ);
				else JL.Reset();
			}
			if (JL.Num() > 0)
			{
				Ui.Diamond(DX + 3.5f * U, CurY + Ui.LineHeight(JScale) * 0.5f, 2.2f * U, ColCyan, 0.8f, 0.82f);
				Ui.TextBlock(JL, DX + 11.0f * U, CurY, JScale, ColCyan, 1.5f * U, 0, true, 0.84f);
			}
		}
	}

	// ---- 索引底部操作说明 ----
	{
		const float FY0 = Sy + SdH - L.SideFooterH + 5.0f * U;
		const float FS = 0.86f * U;
		Ui.Line(Sx + 4.0f * U, FY0 - 4.0f * U, Sx + SdW - 4.0f * U, FY0 - 4.0f * U, ColGold, 0.8f, 0.28f);
		const TArray<FString> Help1 = Ui.WrapLines(TEXT("M / Tab / Esc 合图 · 点击圆标或行路索引传送"), SdW - 8.0f * U, FS, 2);
		const float FB = Ui.TextBlock(Help1, Sx + 4.0f * U, FY0, FS, ColIvory, 1.5f * U, 0, true, 0.84f);
		const float FY2 = FB + 2.0f * U;
		if (FY2 + Ui.LineHeight(0.82f * U) <= Sy + SdH)
		{
			Ui.Text(TEXT("数字键 1-8 可直达地标 · 悬停查看地点"), Sx + 4.0f * U, FY2, ColIvoryDim, 0.82f * U, 0, true, 0.68f);
		}
	}

	// ---- 屏幕页脚 ----
	const float FootLineY = L.FooterY - 5.0f * U;
	Ui.Line(L.MarginX, FootLineY, SW - L.MarginX, FootLineY, ColGold, 0.75f, 0.22f);
	Ui.Text(TEXT("朝歌舆图 · 星轨为引，步履为墨"), L.MarginX, L.FooterY, ColIvoryDim, 0.85f * U, 0, false, 0.72f);
	Ui.Text(TEXT("M / Tab / Esc 合图 · 1-8 直达"), SW - L.MarginX, L.FooterY, ColIvoryDim, 0.85f * U, 2, false, 0.72f);
}
