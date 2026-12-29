// ============================================================================
// 朝歌之路 · HUD 视觉层（私有实现，由 ThreeBodyHUD.cpp 在匿名命名空间内包含）
// 说明：
//  - 仅 C++/Canvas 实现，不新增头文件成员/资产/配置；Live Coding 随 ThreeBodyHUD.cpp 一起热更。
//  - 字体：首次使用时从系统字体目录加载真实中文字体（微软雅黑，缺失时依次回退等线/黑体/宋体，
//    最终回退引擎内置字体），渲染走 Slate 运行时字形缓存，密集白字 + 细暗描边 + 轻投影。
//  - 形状：圆饼、柔光、九宫格羽化圆角底均由 64x64 程序化贴图绘制，替换旧版会画出多边形/方块的
//    “10 段粗弧圆”和 4x4 矩形拼接角部衬底。
//  - 信息层级：常驻只保留 地点 · 天象 · 当前目标 · 生存/行囊 · 情境提示（火塘/巨摆/观星/求援）。
//    区域长文只在抵达时短暂揭示；履迹/日志、完整键位表收进舆图（M / Tab）。
// ============================================================================

// ---- 调色：暖象牙白文字 + 矿金/冷青点色；文字色整体提亮，适应雪地与逆光 ----
const FLinearColor ColInkDeep = ThreeBody::FromHex(0x04090A);
const FLinearColor ColInk = ThreeBody::FromHex(0x0A1516);
const FLinearColor ColOutline = ThreeBody::FromHex(0x050D0D);
const FLinearColor ColIvory = ThreeBody::FromHex(0xF7F2E7);
const FLinearColor ColIvoryDim = ThreeBody::FromHex(0xE6E0D4);
const FLinearColor ColGold = ThreeBody::FromHex(0xC9A15F);
const FLinearColor ColGoldBright = ThreeBody::FromHex(0xF0D496);
const FLinearColor ColGoldText = ThreeBody::FromHex(0xF6DFAE);
const FLinearColor ColCyan = ThreeBody::FromHex(0x9FDDE2);
const FLinearColor ColCyanDeep = ThreeBody::FromHex(0x4D959C);
const FLinearColor ColPatina = ThreeBody::FromHex(0x7FB5AB);
const FLinearColor ColGood = ThreeBody::FromHex(0xB4E3C4);
const FLinearColor ColWarn = ThreeBody::FromHex(0xF2B566);
const FLinearColor ColDanger = ThreeBody::FromHex(0xFF8E74);
const FLinearColor ColWarmBronze = ThreeBody::FromHex(0x8B6A3E);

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

FLinearColor SkyTone(EThreeBodySky Sky)
{
	switch (Sky)
	{
	case EThreeBodySky::Night: return ColCyan;
	case EThreeBodySky::Heat: return ColWarn;
	case EThreeBodySky::Blue: return MixColor(ColCyan, ColIvory, 0.35f);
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

// ============================================================================
// 程序化界面资源（字体 + 三种基础形状贴图）。静态缓存并 AddToRoot，跨 PIE 复用，不改头文件。
// ============================================================================
enum class EUiShape : uint8
{
	SoftBox = 0, // 64x64 羽化圆角底（9 宫格）
	Glow = 1,    // 64x64 椭圆柔光/墨晕（单张拉伸）
	Disc = 2     // 64x64 平滑实心圆（半径 30.5px + 抗锯齿边）
};

struct FUiAssets
{
	UFont* Font = nullptr;
	UFont* FontBold = nullptr;
	UTexture2D* Shape[3] = { nullptr, nullptr, nullptr };
	TArray<FString> FontNotes;
	bool bInit = false;
};

UFont* FindCompositeBaseFont()
{
	UFont* Base = nullptr;
	if (GEngine)
	{
		UFont* Cands[4] = { GEngine->GetMediumFont(), GEngine->GetLargeFont(), GEngine->GetSmallFont(), GEngine->GetTinyFont() };
		for (UFont* C : Cands)
		{
			if (C && C->FontCacheType == EFontCacheType::Runtime && C->GetInternalCompositeFont().DefaultTypeface.Fonts.Num() > 0)
			{
				Base = C;
				break;
			}
		}
	}
	if (!Base)
	{
		// 引擎内置 Roboto UFont 资产自带完整复合字体与 DroidSansFallback 缺字回退（只读加载，不新增资产）
		Base = LoadObject<UFont>(nullptr, TEXT("/Engine/EngineFonts/Roboto.Roboto"));
		if (Base && Base->GetInternalCompositeFont().DefaultTypeface.Fonts.Num() == 0) Base = nullptr;
	}
	return Base;
}

/**
 * 用系统中文 TTF 生成运行时 UFont。
 * 本模块的 Build.cs 未直接依赖 SlateCore（本轮不改构建配置），因此不在本编译单元直接调用 FFontData 的构造函数，
 * 而是：复制引擎默认复合字体（保留其缺字回退 DroidSansFallback 等配置）→ 在运行时从已加载的 SlateCore 模块解析
 * FFontData 构造函数 → 就地替换 Regular 项的字体文件。解析不到（例如无 SlateCore 导出的单体环境）则返回空，回退引擎字体。
 */
UFont* MakeRuntimeChineseFont(const FString& File, UFont* BaseFont)
{
	if (File.IsEmpty() || !IFileManager::Get().FileExists(*File) || !BaseFont) return nullptr;

	using FFontDataCtorFn = void (__cdecl *)(void* Self, FString InFilename, EFontHinting InHinting, EFontLoadingPolicy InLoadingPolicy, int32 InSubFaceIndex);
	static FFontDataCtorFn CtorFn = nullptr;
	static bool bResolved = false;
	if (!bResolved)
	{
		bResolved = true;
#if PLATFORM_WINDOWS
		static void* SlateCoreHandle = nullptr;
		const TCHAR* DllNames[] = { TEXT("UnrealEditor-SlateCore.dll"), TEXT("SlateCore.dll") };
		for (const TCHAR* Dll : DllNames)
		{
			void* H = FPlatformProcess::GetDllHandle(Dll);
			if (!H) continue;
			// FFontData::FFontData(FString, EFontHinting, EFontLoadingPolicy, int32)
			void* Sym = FPlatformProcess::GetDllExport(H, TEXT("??0FFontData@@QEAA@VFString@@W4EFontHinting@@W4EFontLoadingPolicy@@H@Z"));
			if (Sym)
			{
				SlateCoreHandle = H;
				CtorFn = reinterpret_cast<FFontDataCtorFn>(Sym);
				break;
			}
		}
		(void)SlateCoreHandle;
#endif
	}
	if (!CtorFn) return nullptr;

	UFont* Font = NewObject<UFont>(GetTransientPackage(), NAME_None, RF_Transient);
	if (!Font) return nullptr;
	Font->FontCacheType = EFontCacheType::Runtime;
	Font->LegacyFontSize = 10;
	Font->GetMutableInternalCompositeFont() = BaseFont->GetInternalCompositeFont();
	FCompositeFont& CF = Font->GetMutableInternalCompositeFont();
	CF.SubTypefaces.Reset();

	FTypeface& TF = CF.DefaultTypeface;
	if (TF.Fonts.Num() == 0) return nullptr;
	int32 Idx = 0;
	const FName RegularName(TEXT("Regular"));
	for (int32 I = 0; I < TF.Fonts.Num(); ++I)
	{
		if (TF.Fonts[I].Name == RegularName) { Idx = I; break; }
	}
	const FName EntryName = TF.Fonts[Idx].Name;
	FFontData* FD = &TF.Fonts[Idx].Font;
	FD->~FFontData();
	CtorFn(FD, File, EFontHinting::Default, EFontLoadingPolicy::LazyLoad, 0);
	Font->LegacyFontName = EntryName;
	Font->AddToRoot();
	return Font;
}

UTexture2D* MakeUiShapeTexture(const TArray<FColor>& Pixels, int32 W, int32 H)
{
	UTexture2D* Tex = UTexture2D::CreateTransient(W, H, PF_B8G8R8A8);
	if (!Tex) return nullptr;
	Tex->SRGB = true;
	Tex->Filter = TF_Bilinear;
	Tex->AddressX = TA_Clamp;
	Tex->AddressY = TA_Clamp;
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
	Tex->AddToRoot();
	return Tex;
}

void BuildUiShapeTextures(FUiAssets& A)
{
	const int32 Sz = 64;
	TArray<FColor> Px;
	Px.SetNumUninitialized(Sz * Sz);

	// 1) SoftBox：圆角矩形 SDF（半边长 22，圆角 14），边界向外 10px 平滑羽化。
	// 9 宫格角区 24px：靠外 10px 为羽化、靠内 14px 为实心；中心带恒为 1。
	for (int32 Y = 0; Y < Sz; ++Y)
	{
		for (int32 X = 0; X < Sz; ++X)
		{
			const float Fx = static_cast<float>(X) + 0.5f - 32.0f;
			const float Fy = static_cast<float>(Y) + 0.5f - 32.0f;
			const float Qx = FMath::Abs(Fx) - 8.0f;
			const float Qy = FMath::Abs(Fy) - 8.0f;
			const float D = FMath::Sqrt(FMath::Square(FMath::Max(Qx, 0.0f)) + FMath::Square(FMath::Max(Qy, 0.0f)))
				+ FMath::Min(FMath::Max(Qx, Qy), 0.0f) - 14.0f;
			const float Alpha = 1.0f - EaseInOut(Clamp01(D / 10.0f));
			const uint8 A8 = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt(Alpha * 255.0f), 0, 255));
			Px[Y * Sz + X] = FColor(255, 255, 255, A8);
		}
	}
	A.Shape[static_cast<int32>(EUiShape::SoftBox)] = MakeUiShapeTexture(Px, Sz, Sz);

	// 2) Glow：径向平滑衰减（中心 1，边缘 0 且切线平缓）。
	for (int32 Y = 0; Y < Sz; ++Y)
	{
		for (int32 X = 0; X < Sz; ++X)
		{
			const float Fx = (static_cast<float>(X) + 0.5f - 32.0f) / 32.0f;
			const float Fy = (static_cast<float>(Y) + 0.5f - 32.0f) / 32.0f;
			const float R2 = Fx * Fx + Fy * Fy;
			const float F = FMath::Clamp(1.0f - R2, 0.0f, 1.0f);
			const float Alpha = F * F;
			const uint8 A8 = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt(Alpha * 255.0f), 0, 255));
			Px[Y * Sz + X] = FColor(255, 255, 255, A8);
		}
	}
	A.Shape[static_cast<int32>(EUiShape::Glow)] = MakeUiShapeTexture(Px, Sz, Sz);

	// 3) Disc：实心圆（半径 30.5px，1.2px 抗锯齿）。
	for (int32 Y = 0; Y < Sz; ++Y)
	{
		for (int32 X = 0; X < Sz; ++X)
		{
			const float Fx = static_cast<float>(X) + 0.5f - 32.0f;
			const float Fy = static_cast<float>(Y) + 0.5f - 32.0f;
			const float Dist = FMath::Sqrt(Fx * Fx + Fy * Fy);
			const float Alpha = FMath::Clamp((30.5f - Dist) / 1.2f + 0.5f, 0.0f, 1.0f);
			const uint8 A8 = static_cast<uint8>(FMath::Clamp(FMath::RoundToInt(Alpha * 255.0f), 0, 255));
			Px[Y * Sz + X] = FColor(255, 255, 255, A8);
		}
	}
	A.Shape[static_cast<int32>(EUiShape::Disc)] = MakeUiShapeTexture(Px, Sz, Sz);
}

FUiAssets& GetUiAssets()
{
	static FUiAssets A;
	if (!A.bInit)
	{
		A.bInit = true;

		FString WinDir = FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR"));
		if (WinDir.IsEmpty()) WinDir = TEXT("C:/Windows");
		const FString FontDir = WinDir / FString(TEXT("Fonts"));

		UFont* BaseFont = FindCompositeBaseFont();
		const TCHAR* RegularCands[] = { TEXT("msyh.ttc"), TEXT("Deng.ttf"), TEXT("simhei.ttf"), TEXT("simsun.ttc"), TEXT("msjh.ttc") };
		for (const TCHAR* Name : RegularCands)
		{
			const FString Path = FontDir / FString(Name);
			A.Font = MakeRuntimeChineseFont(Path, BaseFont);
			if (A.Font)
			{
				A.FontNotes.Add(Path);
				break;
			}
		}
		const TCHAR* BoldCands[] = { TEXT("msyhbd.ttc"), TEXT("Dengb.ttf"), TEXT("simhei.ttf"), TEXT("msyh.ttc") };
		for (const TCHAR* Name : BoldCands)
		{
			const FString Path = FontDir / FString(Name);
			A.FontBold = MakeRuntimeChineseFont(Path, BaseFont);
			if (A.FontBold)
			{
				A.FontNotes.Add(Path);
				break;
			}
		}
		if (!A.Font && GEngine)
		{
			A.Font = GEngine->GetMediumFont();
			if (!A.Font) A.Font = GEngine->GetLargeFont();
			if (!A.Font) A.Font = GEngine->GetSmallFont();
		}
		if (!A.FontBold) A.FontBold = A.Font;

		BuildUiShapeTextures(A);

		if (A.FontNotes.Num() > 0)
		{
			UE_LOG(LogThreeBody, Log, TEXT("[HUD] 界面中文字体已就绪：%s"), *FString::Join(A.FontNotes, TEXT(" | ")));
		}
		else
		{
			UE_LOG(LogThreeBody, Warning, TEXT("[HUD] 未加载系统中文运行时字体（文件缺失或 SlateCore 符号不可用），回退引擎默认字体"));
		}
	}
	return A;
}

// ============================================================================
// FUI：Canvas 薄封装（接口与旧版兼容，舆图绘制函数无需改写即可受益）
// 所有颜色透明度 = 颜色自身 A * 元素 Alpha * GAlpha。
// ============================================================================
struct FUI
{
	AHUD* Hud = nullptr;
	UCanvas* Canvas = nullptr;
	UFont* Font = nullptr;
	UFont* FontBold = nullptr;
	float SW = 1280.0f;
	float SH = 720.0f;
	float U = 1.0f;
	float GAlpha = 1.0f;
	float Time = 0.0f;
	TMap<FString, TArray<FString>>* WrapCache = nullptr;
	FUiAssets* Assets = nullptr;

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
		Assets = &GetUiAssets();
		Font = Assets->Font;
		FontBold = Assets->FontBold ? Assets->FontBold : Font;
		if (!Font && GEngine)
		{
			Font = GEngine->GetMediumFont();
			if (!Font) Font = GEngine->GetLargeFont();
			if (!Font) Font = GEngine->GetSmallFont();
			FontBold = Font;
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

	UTexture2D* Shape(int32 Kind) const
	{
		return (Assets && Kind >= 0 && Kind < 3) ? Assets->Shape[Kind] : nullptr;
	}

	/** 单张纹理块（UV 以左上为原点）。 */
	void TexTile(UTexture2D* Tex, float X, float Y, float W, float H, float U0, float V0, float UW, float VH, const FLinearColor& C, float Alpha) const
	{
		if (!Tex || !Canvas || W <= 0.05f || H <= 0.05f || UW <= 0.0001f || VH <= 0.0001f) return;
		Canvas->K2_DrawTexture(Tex, FVector2D(X, Y), FVector2D(W, H), FVector2D(U0, V0), FVector2D(UW, VH),
			Mul(C, Alpha), BLEND_Translucent, 0.0f, FVector2D::ZeroVector);
	}

	/** 椭圆柔光/墨晕：四边自然淡出，用来替代会切出方块的角部衬底。 */
	void Glow(float Cx, float Cy, float W, float H, float Strength, const FLinearColor& C, float Alpha = 1.0f) const
	{
		if (!CanDraw(Alpha) || Strength <= 0.0f || W <= 0.5f || H <= 0.5f) return;
		TexTile(Shape(static_cast<int32>(EUiShape::Glow)), Cx - W * 0.5f, Cy - H * 0.5f, W, H, 0.0f, 0.0f, 1.0f, 1.0f, C, Strength * Alpha);
	}

	/** 九宫格羽化圆角底：局部柔和暗底，边缘渐隐，不做僵硬直角矩形。 */
	void SoftBox(float X, float Y, float W, float H, float Corner, const FLinearColor& C, float Alpha = 1.0f) const
	{
		if (!CanDraw(Alpha) || W <= 0.1f || H <= 0.1f || C.A <= 0.002f) return;
		UTexture2D* T = Shape(static_cast<int32>(EUiShape::SoftBox));
		if (!T)
		{
			Rect(C, X, Y, W, H, Alpha);
			return;
		}
		const float Cpx = FMath::Clamp(Corner, 2.0f * U, FMath::Min(W, H) * 0.5f);
		const float S[4] = { 0.0f, 24.0f / 64.0f, 40.0f / 64.0f, 1.0f };
		const float DX[4] = { X, X + Cpx, X + W - Cpx, X + W };
		const float DY[4] = { Y, Y + Cpx, Y + H - Cpx, Y + H };
		for (int32 Iy = 0; Iy < 3; ++Iy)
		{
			const float TH = DY[Iy + 1] - DY[Iy];
			const float VH = S[Iy + 1] - S[Iy];
			if (TH <= 0.05f) continue;
			for (int32 Ix = 0; Ix < 3; ++Ix)
			{
				const float TW = DX[Ix + 1] - DX[Ix];
				if (TW <= 0.05f) continue;
				TexTile(T, DX[Ix], DY[Iy], TW, TH, S[Ix], S[Iy], S[Ix + 1] - S[Ix], VH, C, Alpha);
			}
		}
	}

	/** 面板/暗底（柔边圆角）。 */
	void Plate(float X, float Y, float W, float H, float Corner, const FLinearColor& C, float Alpha = 1.0f) const
	{
		SoftBox(X, Y, W, H, Corner, C, Alpha);
	}

	/** 胶囊 / 圆角小件底；Corner 取半高时得到柔和胶囊。 */
	void Pill(float X, float Y, float W, float H, float Corner, const FLinearColor& C, float Alpha = 1.0f) const
	{
		SoftBox(X, Y, W, H, Corner, C, Alpha);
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

	/** 在亮底（雪地/浅岩）上画浅色线时的暗色垫线。 */
	void UnderLine(float X1, float Y1, float X2, float Y2, float Thick = 2.0f, float Alpha = 0.36f) const
	{
		Line(X1, Y1, X2, Y2, ColOutline, Thick + 1.3f, Alpha);
	}

	void Arc(float Cx, float Cy, float R, float A0, float A1, const FLinearColor& C, float Thick = 1.2f, float Alpha = 1.0f, int32 Segments = 0) const
	{
		if (!CanDraw(Alpha) || R <= 0.0f) return;
		const float Span = FMath::Abs(A1 - A0);
		if (Span < 0.0005f) return;
		const int32 N = Segments > 0 ? Segments : FMath::Clamp(FMath::CeilToInt(Span / (2.0f * PI) * 32.0f), 4, 48);
		FVector2D Prev(Cx + FMath::Cos(A0) * R, Cy + FMath::Sin(A0) * R);
		for (int32 I = 1; I <= N; ++I)
		{
			const float A = A0 + (A1 - A0) * static_cast<float>(I) / static_cast<float>(N);
			const FVector2D P(Cx + FMath::Cos(A) * R, Cy + FMath::Sin(A) * R);
			Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(P.X), static_cast<float>(P.Y), C, Thick, Alpha);
			Prev = P;
		}
	}

	void Ring(float Cx, float Cy, float R, const FLinearColor& C, float Thick = 1.2f, float Alpha = 1.0f, int32 Segments = 30) const
	{
		Arc(Cx, Cy, R, 0.0f, 2.0f * PI, C, Thick, Alpha, Segments);
	}

	/** 平滑实心圆：单张抗锯齿圆贴图，不再出现多边形黑饼。 */
	void Disc(float Cx, float Cy, float R, const FLinearColor& C, float Alpha = 1.0f) const
	{
		if (!CanDraw(Alpha) || R <= 0.25f) return;
		UTexture2D* T = Shape(static_cast<int32>(EUiShape::Disc));
		if (T)
		{
			const float Sz = R * (64.0f / 30.5f); // 贴图内实心半径 30.5/64
			TexTile(T, Cx - Sz * 0.5f, Cy - Sz * 0.5f, Sz, Sz, 0.0f, 0.0f, 1.0f, 1.0f, C, Alpha);
			return;
		}
		const FLinearColor CA = Mul(C, Alpha);
		if (R <= 2.3f)
		{
			Hud->DrawLine(Cx - R, Cy, Cx + R, Cy, CA, R * 1.6f);
			Hud->DrawLine(Cx, Cy - R, Cx, Cy + R, CA, R * 1.6f);
		}
		else
		{
			Arc(Cx, Cy, R * 0.84f, 0.0f, 2.0f * PI, C, (R * 1.82f) / FMath::Max(0.75f, U), Alpha, 24);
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

	/** 兼容旧接口：改为单张柔和墨晕（不再用方格拼接）。 */
	void CornerScrim(float X, float Y, float W, float H, bool bRight, bool bBottom, float Strength) const
	{
		(void)bRight;
		(void)bBottom;
		Glow(X + W * 0.5f, Y + H * 0.5f, W * 1.15f, H * 1.15f, Strength, ColInkDeep);
	}

	/** 兼容旧接口：四边羽化暗底（九宫格柔边圆角）。Y 为顶边，Cx 为水平中心。 */
	void SoftBand(float Cx, float Y, float W, float H, float Strength, const FLinearColor& C, float Alpha = 1.0f) const
	{
		if (!CanDraw(Alpha) || Strength <= 0.0f || W <= 0.0f || H <= 0.0f) return;
		SoftBox(Cx - W * 0.5f, Y, W, H, FMath::Min(20.0f * U, FMath::Min(W, H) * 0.5f), C, Strength * Alpha);
	}

	FVector2D MeasureWith(const FString& T, float Scale, UFont* UseFont) const
	{
		if (!Hud || !UseFont || T.IsEmpty()) return FVector2D::ZeroVector;
		float W = 0.0f;
		float H = 0.0f;
		Hud->GetTextSize(T, W, H, UseFont, Scale);
		return FVector2D(W, H);
	}

	FVector2D Measure(const FString& T, float Scale) const
	{
		return MeasureWith(T, Scale, Font);
	}

	FVector2D MeasureBold(const FString& T, float Scale) const
	{
		return MeasureWith(T, Scale, FontBold ? FontBold : Font);
	}

	float LineHeight(float Scale) const
	{
		return FMath::Max(4.0f, static_cast<float>(Measure(TEXT("朝歌Ag"), Scale).Y));
	}

	/** 白字暗描边 + 轻投影；Align：0 左，1 居中，2 右。返回测量尺寸。 */
	FVector2D DrawTextEx(const FString& T, float X, float Y, const FLinearColor& C, float Scale, int32 Align, bool bShadow, float Alpha, bool bBold) const
	{
		if (!CanDraw(Alpha) || T.IsEmpty()) return FVector2D::ZeroVector;
		UFont* UseFont = (bBold && FontBold) ? FontBold : Font;
		if (!UseFont || !Canvas) return FVector2D::ZeroVector;
		float TW = 0.0f;
		float TH = 0.0f;
		Hud->GetTextSize(T, TW, TH, UseFont, Scale);
		float Px = X;
		if (Align == 1) Px -= TW * 0.5f;
		else if (Align == 2) Px -= TW;
		const FLinearColor Edge = Mul(ColOutline, 0.94f * Alpha);
		const FVector2D ShadowOffset(0.0f, FMath::Max(1.0f, 1.1f * U));
		Canvas->K2_DrawText(UseFont, T, FVector2D(Px, Y), FVector2D(Scale, Scale), Mul(C, Alpha),
			0.0f, Edge, ShadowOffset, false, false, bShadow, Edge);
		return FVector2D(TW, TH);
	}

	FVector2D Text(const FString& T, float X, float Y, const FLinearColor& C, float Scale, int32 Align = 0, bool bShadow = true, float Alpha = 1.0f) const
	{
		return DrawTextEx(T, X, Y, C, Scale, Align, bShadow, Alpha, false);
	}

	FVector2D TextBold(const FString& T, float X, float Y, const FLinearColor& C, float Scale, int32 Align = 0, bool bShadow = true, float Alpha = 1.0f) const
	{
		return DrawTextEx(T, X, Y, C, Scale, Align, bShadow, Alpha, true);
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

	float FitScaleBold(const FString& T, float Scale, float MaxW, float MinScale = 0.72f) const
	{
		const float W = static_cast<float>(MeasureBold(T, Scale).X);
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
		return FMath::Max(19.0f * U, static_cast<float>(Measure(Key, Scale).X) + 11.0f * U);
	}

	float KeyCapHeight(float Scale) const
	{
		return LineHeight(Scale) + 3.5f * U;
	}

	/** 圆角键帽（柔边深墨底 + 顶部细高光 + 白字描边），返回宽度。Y 为键帽顶。 */
	float KeyCap(float X, float Y, const FString& Key, const FLinearColor& ToneColor, float Scale, float Alpha = 1.0f, float BoxH = 0.0f) const
	{
		const float W = KeyCapWidth(Key, Scale);
		const float H = BoxH > 1.0f ? BoxH : KeyCapHeight(Scale);
		SoftBox(X, Y, W, H, FMath::Min(8.0f * U, H * 0.46f), ColInkDeep, 0.74f * Alpha);
		Line(X + W * 0.26f, Y + 0.9f * U, X + W * 0.74f, Y + 0.9f * U, ToneColor, 0.8f, 0.55f * Alpha);
		const float TX = static_cast<float>(Measure(Key, Scale).X);
		Text(Key, X + (W - TX) * 0.5f, Y + (H - LineHeight(Scale)) * 0.5f, ToneColor, Scale, 0, true, Alpha * 0.98f);
		return W;
	}
};

// ============================================================================
// 程序化原创纹样与符号图标（细线，无外部资产）
// ============================================================================
void DrawWindEtch(FUI& Ui, float X, float Y, float Len, float AngleRad, int32 Seed, const FLinearColor& C, float Alpha)
{
	const float Ca = FMath::Cos(AngleRad);
	const float Sa = FMath::Sin(AngleRad);
	for (int32 I = 0; I < 4; ++I)
	{
		const float Off = (static_cast<float>(I) - 1.5f) * 1.55f * Ui.U;
		const float H0 = static_cast<float>(ThreeBody::Hash2(Seed * 13 + 3, I * 7 + 1));
		const float H1 = static_cast<float>(ThreeBody::Hash2(Seed * 13 + 5, I * 11 + 2));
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
		const float H = static_cast<float>(ThreeBody::Hash2(Seed * 17 + I, I * 5 + Seed));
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
	Ui.Ring(Cx, Cy, R * 0.55f, C, 1.05f, Alpha, 14);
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
	Ui.Ring(Cx - 0.72f * R, Cy, 0.42f * R, C, 1.0f, Alpha, 10);
	Ui.Ring(Cx + 0.72f * R, Cy, 0.42f * R, C, 1.0f, Alpha, 10);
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

// ============================================================================
// 普通 HUD：正上日晷天象（柔光托底，白字描边）
// ============================================================================
void DrawSundial(FUI& Ui, const AThreeBodyGameMode* GM, const AThreeBodyCharacter* Hero)
{
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	const float Top = 14.0f * U;
	const float R = 20.0f * U;
	const float Cy = Top + R;
	const EThreeBodySky Sky = GM->GetSky();
	const FLinearColor SkyC = SkyTone(Sky);

	// 柔和局部暗底（椭圆墨晕托住日晷；天象文字另有小胶囊暗底）
	Ui.Glow(Cx, Top + 22.0f * U, R * 6.6f, 80.0f * U, 0.36f, ColInkDeep);

	// 星轨双翼
	Ui.Arc(Cx, Cy, R * 1.42f, Deg(190.0f), Deg(238.0f), ColCyanDeep, 0.9f, 0.58f, 12);
	Ui.Arc(Cx, Cy, R * 1.42f, Deg(302.0f), Deg(350.0f), ColCyanDeep, 0.9f, 0.58f, 12);
	const float StarAng[4] = { Deg(202.0f), Deg(224.0f), Deg(316.0f), Deg(338.0f) };
	for (int32 I = 0; I < 4; ++I)
	{
		const float Tw = 0.62f + 0.38f * FMath::Sin(Ui.Time * 0.9f + static_cast<float>(I) * 1.6f);
		const float Px = Cx + FMath::Cos(StarAng[I]) * R * 1.42f;
		const float Py = Cy + FMath::Sin(StarAng[I]) * R * 1.42f;
		Ui.Disc(Px, Py, (I % 2 == 0 ? 2.0f : 1.5f) * U, I % 2 == 0 ? ColGoldBright : ColCyan, 0.8f * Tw);
	}

	// 日晷基线与上下弧
	Ui.Line(Cx - R * 1.26f, Cy + 0.6f * U, Cx + R * 1.26f, Cy + 0.6f * U, ColOutline, 2.6f, 0.34f);
	Ui.Line(Cx - R * 1.26f, Cy, Cx + R * 1.26f, Cy, ColGold, 1.25f, 0.90f);
	Ui.Diamond(Cx - R * 1.40f, Cy, 2.1f * U, ColGoldBright, 0.8f, 0.82f);
	Ui.Diamond(Cx + R * 1.40f, Cy, 2.1f * U, ColGoldBright, 0.8f, 0.82f);
	Ui.Arc(Cx, Cy, R, PI, 2.0f * PI, ColGold, 1.7f, 0.95f, 24);
	Ui.Arc(Cx, Cy, R * 0.78f, PI + Deg(10.0f), 2.0f * PI - Deg(10.0f), ColPatina, 1.0f, 0.62f, 18);

	// 十三刻度（十三座同步巨摆的节律母题）
	for (int32 I = 0; I <= 12; ++I)
	{
		const float A = PI + PI * static_cast<float>(I) / 12.0f;
		const float Major = (I % 3 == 0) ? 1.0f : 0.55f;
		const float R0 = R * 0.88f;
		const float R1 = R0 + (3.0f + 2.4f * Major) * U;
		Ui.Line(Cx + FMath::Cos(A) * R0, Cy + FMath::Sin(A) * R0, Cx + FMath::Cos(A) * R1, Cy + FMath::Sin(A) * R1,
			I % 3 == 0 ? ColGoldBright : ColGold, 0.95f, 0.55f + 0.4f * Major);
	}

	// 晷针：随世界历法缓慢转动，并按天象换色
	const float Phase = FMath::Fmod(GM->GetGameTime() * 0.045f + 0.16f * static_cast<float>(static_cast<int32>(Sky)), 1.0f);
	const float Ang = PI + Phase * PI;
	const float Px = Cx + FMath::Cos(Ang) * R * 0.72f;
	const float Py = Cy + FMath::Sin(Ang) * R * 0.72f;
	Ui.Line(Cx, Cy, Px, Py, ColOutline, 3.0f, 0.36f);
	Ui.Line(Cx, Cy, Px, Py, ColIvory, 1.4f, 0.94f);
	Ui.Disc(Cx, Cy, 4.2f * U, ColInkDeep, 0.90f);
	Ui.Ring(Cx, Cy, 3.4f * U, ColGoldBright, 1.1f, 0.96f, 16);
	Ui.Disc(Cx, Cy, 1.3f * U, SkyC, 0.98f);
	Ui.Disc(Px, Py, 5.4f * U, ColInkDeep, 0.84f);
	Ui.Disc(Px, Py, 2.6f * U, SkyC, 0.98f);
	Ui.Ring(Px, Py, 5.6f * U, SkyC, 0.9f, 0.55f, 16);

	// 天象名称
	const float LabelScale = 0.98f * U;
	const FString Label = FString::Printf(TEXT("天象 · %s"), *GM->GetSkyLabel());
	const float LW = static_cast<float>(Ui.MeasureBold(Label, LabelScale).X);
	const float LH = Ui.LineHeight(LabelScale);
	const float LY = Cy + 10.0f * U;
	const float LabelTotalW = LW + 15.0f * U;
	const float LX = Cx - LabelTotalW * 0.5f;
	Ui.Pill(Cx - (LabelTotalW + 22.0f * U) * 0.5f, LY - 4.0f * U, LabelTotalW + 22.0f * U, LH + 8.0f * U, 12.0f * U, ColInkDeep, 0.46f);
	const float IconCx = LX + 5.0f * U;
	const float IconCy = LY + LH * 0.5f;
	if (Sky == EThreeBodySky::Night) IconCrescent(Ui, IconCx, IconCy, 5.2f * U, SkyC, 0.96f);
	else IconSun(Ui, IconCx, IconCy, 5.2f * U, SkyC, 0.96f);
	Ui.TextBold(Label, LX + 15.0f * U, LY, ColIvory, LabelScale, 0, true, 0.99f);

	// 飞行观景状态：只在需要时出现
	if (Hero->IsFlying())
	{
		const FString Fly = TEXT("飞行观景 · 按 V 落地");
		const float FS = 0.86f * U;
		const float FW = static_cast<float>(Ui.Measure(Fly, FS).X);
		const float FY = LY + LH + 4.0f * U;
		Ui.Pill(Cx - (FW + 22.0f * U) * 0.5f, FY - 2.0f * U, FW + 22.0f * U, Ui.LineHeight(FS) + 5.0f * U, 10.0f * U, ColInkDeep, 0.46f);
		Ui.Text(Fly, Cx, FY, ColCyan, FS, 1, true, 0.98f);
	}
}

// ============================================================================
// 普通 HUD：左上地点。常驻仅“小圆徽 + 地名 + 一行元信息”；长描述只在抵达揭示卡短暂出现。
// 返回左上信息块底边 Y（用于让火塘面板顺延，不再与揭示卡重叠；随揭示卡淡出平滑回缩）。
// ============================================================================
float DrawRegionIdentity(FUI& Ui, const AThreeBodyGameMode* GM, float BannerAlpha, float BannerAge)
{
	using namespace ThreeBodyWorldData;
	const float U = Ui.U;
	const float X = 24.0f * U;
	const float Y = 18.0f * U;
	const int32 Reg = GM->GetCurrentRegion();
	const int32 Visited = GM->GetVisitedMask();
	int32 VisitedCount = 0;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		if ((Visited & (1 << I)) != 0) ++VisitedCount;
	}

	// ---- 紧凑常驻尺寸（先量） ----
	const float MR = 15.0f * U;
	const float Cx = X + MR;
	const float Cy = Y + MR + 1.0f * U;
	const float TX = X + MR * 2.0f + 11.0f * U;
	const FString Name = Reg >= 0 ? FString(Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Name) : FString(TEXT("朝歌荒原"));
	const float NameScale0 = 1.24f * U;
	const float NameFit = Ui.FitScaleBold(Name, NameScale0, FMath::Min(Ui.SW * 0.24f, 240.0f * U), 0.86f * U);
	const float NameY = Y + 0.5f * U;
	const bool bFollow = GM->IsCompanionsFollowing();
	FString Meta = Reg >= 0
		? FString::Printf(TEXT("朝歌之路 · 已访 %d/%d · 海拔 +%.0f m"), VisitedCount, NumRegions, Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Elev)
		: FString(TEXT("朝歌之路 · 沿金线土路前往下一处地标"));
	if (bFollow) Meta += TEXT(" · 同伴同行");
	const float MetaScale = 0.80f * U;
	const float MetaY = NameY + Ui.LineHeight(NameFit) + 0.5f * U;
	const float CompactBottom = FMath::Max(Cy + MR, MetaY + Ui.LineHeight(MetaScale)) + 2.0f * U;

	// ---- 紧凑常驻：先画在底层，随揭示卡淡入淡出而交叉淡化（不会在揭示卡结束时突然跳出） ----
	const float CompactA = (Reg >= 0) ? (1.0f - Clamp01(BannerAlpha * 1.45f)) : 1.0f;
	if (CompactA > 0.004f)
	{
		const float NameW = static_cast<float>(Ui.MeasureBold(Name, NameFit).X);
		const float MetaW = static_cast<float>(Ui.Measure(Meta, MetaScale).X);
		const float PlateX = X - 9.0f * U;
		const float PlateY = Y - 5.0f * U;
		const float PlateW = (TX - PlateX) + FMath::Max(NameW, MetaW) + 9.0f * U;
		const float PlateH = (CompactBottom + 2.0f * U) - PlateY;
		Ui.Glow(PlateX + PlateW * 0.5f, PlateY + PlateH * 0.5f, PlateW * 1.30f, PlateH * 2.5f, 0.24f * CompactA, ColInkDeep);
		Ui.Plate(PlateX, PlateY, PlateW, PlateH, 17.0f * U, ColInkDeep, 0.56f * CompactA);

		const float Breathe = 0.5f + 0.5f * FMath::Sin(Ui.Time * 1.7f);
		Ui.Disc(Cx, Cy, MR, ColInkDeep, 0.74f * CompactA);
		if (Reg >= 0)
		{
			Ui.Ring(Cx, Cy, MR, ColGold, 1.35f, 0.96f * CompactA, 26);
			Ui.Arc(Cx, Cy, MR + 3.0f * U, Deg(204.0f), Deg(248.0f), ColCyan, 1.0f, (0.55f + 0.3f * Breathe) * CompactA, 8);
			const float LetS = 1.0f * U;
			Ui.TextBold(LetterOf(Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Id), Cx, Cy - Ui.LineHeight(LetS) * 0.5f + 0.5f * U, ColGoldBright, LetS, 1, true, 0.99f * CompactA);
		}
		else
		{
			Ui.Ring(Cx, Cy, MR, ColGold, 1.1f, 0.82f * CompactA, 20);
			IconStar4(Ui, Cx, Cy, 6.0f * U, ColGoldBright, 0.95f * CompactA);
		}
		Ui.TextBold(Name, TX, NameY, ColIvory, NameFit, 0, true, CompactA);
		Ui.Text(Meta, TX, MetaY, Reg >= 0 ? ColIvory : ColCyan, MetaScale, 0, true, 0.95f * CompactA);
	}

	// ---- 抵达揭示卡（约 4 秒，淡入淡出一次；盖在紧凑块之上同位交叉淡化） ----
	float BannerBottom = CompactBottom;
	if (Reg >= 0 && BannerAlpha > 0.004f)
	{
		const FRegionDef& R = Regions[FMath::Clamp(Reg, 0, NumRegions - 1)];
		const float In = EaseOutCubic(Clamp01(BannerAge / 0.42f));
		const float BX = X - (1.0f - In) * 9.0f * U;
		const float W = FMath::Clamp(Ui.SW * 0.33f, 304.0f * U, 392.0f * U);
		const float PadX = 15.0f * U;
		const float EyebrowScale = 0.82f * U;
		const float EyebrowY = Y + 11.0f * U;
		const float EyebrowLH = Ui.LineHeight(EyebrowScale);
		const float MainTop = EyebrowY + EyebrowLH + 5.0f * U;
		const float TitleScale0 = 1.78f * U;
		const float SubScale = 0.92f * U;
		const float DescScale = 0.88f * U;
		const float MetaScaleB = 0.80f * U;
		const float MedR = 21.0f * U;
		const float NameH = Ui.LineHeight(TitleScale0);
		const float SubH = Ui.LineHeight(SubScale);
		const float MainH = FMath::Max(MedR * 2.0f, NameH + SubH - 2.0f * U);
		const float DescY = MainTop + MainH + 7.0f * U;
		const TArray<FString> DescLines = Ui.WrapLines(FString(R.Desc), W - PadX * 2.0f, DescScale, 2);
		const float DescStep = Ui.LineHeight(DescScale) + 1.8f * U;
		const float DescBottom = DescY + static_cast<float>(DescLines.Num()) * DescStep - 1.8f * U;
		const float MetaY2 = DescBottom + 6.0f * U;
		const float MetaLH = Ui.LineHeight(MetaScaleB);
		const float MetaLineY = MetaY2 + MetaLH * 0.5f;
		const float CardH = (MetaY2 + MetaLH + 11.0f * U) - Y;
		BannerBottom = Y + CardH + 2.0f * U;

		// 柔和暗底：外圈墨晕 + 九宫格羽化圆角底（无方块拼接）
		Ui.Glow(BX + W * 0.46f, Y + CardH * 0.52f, W * 1.50f, CardH * 2.20f, 0.34f * BannerAlpha, ColInkDeep);
		Ui.Plate(BX - 5.0f * U, Y - 3.0f * U, W + 10.0f * U, CardH + 10.0f * U, 18.0f * U, ColInkDeep, 0.58f * BannerAlpha);

		// 眉题 + 细金线
		const FString Eyebrow = FString::Printf(TEXT("朝歌之路 · 地标 %d / %d"), Reg + 1, NumRegions);
		const float EyebrowW = static_cast<float>(Ui.MeasureBold(Eyebrow, EyebrowScale).X);
		Ui.TextBold(Eyebrow, BX + PadX, EyebrowY, ColGoldText, EyebrowScale, 0, true, 0.96f * BannerAlpha);
		const float LineX0 = BX + PadX + EyebrowW + 10.0f * U;
		const float LineX1 = BX + W - PadX;
		if (LineX1 > LineX0 + 12.0f * U)
		{
			Ui.Line(LineX0, EyebrowY + EyebrowLH * 0.52f, LineX1, EyebrowY + EyebrowLH * 0.52f, ColGold, 0.85f, 0.52f * BannerAlpha);
		}

		// 大圆徽（平滑圆 + 细环 + 呼吸弧光）
		const float MedCx = BX + PadX + MedR;
		const float MedCy = MainTop + MainH * 0.5f;
		const float Breathe = 0.5f + 0.5f * FMath::Sin(Ui.Time * 1.8f);
		Ui.Glow(MedCx, MedCy, MedR * 4.4f, MedR * 4.4f, 0.26f * BannerAlpha, ColCyanDeep);
		Ui.Disc(MedCx, MedCy, MedR, ColInkDeep, 0.62f * BannerAlpha);
		Ui.Ring(MedCx, MedCy, MedR, ColGold, 1.5f, 0.96f * BannerAlpha, 28);
		Ui.Arc(MedCx, MedCy, MedR + 3.4f * U, Deg(202.0f), Deg(250.0f), ColCyan, 1.05f, (0.55f + 0.3f * Breathe) * BannerAlpha, 10);
		Ui.Arc(MedCx, MedCy, MedR - 4.2f * U, PI + Deg(30.0f), 2.0f * PI - Deg(30.0f), ColPatina, 0.85f, 0.52f * BannerAlpha, 14);
		const float LetScale = 1.72f * U;
		Ui.TextBold(LetterOf(R.Id), MedCx, MedCy - Ui.LineHeight(LetScale) * 0.5f + 0.5f * U, ColGoldBright, LetScale, 1, true, 0.99f * BannerAlpha);

		// 地名与副题
		const float TX2 = MedCx + MedR + 11.0f * U;
		const float MaxTW = BX + W - PadX - TX2;
		const float TitleScale = Ui.FitScaleBold(FString(R.Name), TitleScale0, MaxTW, 1.12f * U);
		Ui.TextBold(FString(R.Name), TX2, MainTop - 1.0f * U, ColIvory, TitleScale, 0, true, 0.99f * BannerAlpha);
		const float SubY = MainTop + NameH - 3.0f * U;
		const float SubFit = Ui.FitScale(FString(R.Sub), SubScale, MaxTW, 0.76f * U);
		Ui.Text(FString(R.Sub), TX2, SubY, ColCyan, SubFit, 0, true, 0.97f * BannerAlpha);

		// 描叙（最多两行）与元信息
		Ui.TextBlock(DescLines, BX + PadX, DescY, DescScale, ColIvoryDim, 1.8f * U, 0, true, 0.96f * BannerAlpha);
		Ui.Line(BX + PadX, MetaLineY, BX + PadX + 26.0f * U, MetaLineY, ColGoldBright, 1.1f, 0.82f * BannerAlpha);
		Ui.Diamond(BX + PadX - 0.5f * U, MetaLineY, 1.8f * U, ColGoldBright, 0.75f, 0.88f * BannerAlpha);
		FString BannerMeta = FString::Printf(TEXT("海拔 +%.0f m · 已访 %d / %d"), R.Elev, VisitedCount, NumRegions);
		if (bFollow) BannerMeta += TEXT(" · 同伴同行");
		const float BannerMetaS = Ui.FitScale(BannerMeta, MetaScaleB, W - PadX * 2.0f - 32.0f * U, 0.66f * U);
		Ui.Text(BannerMeta, BX + PadX + 32.0f * U, MetaY2, ColGoldText, BannerMetaS, 0, true, 0.96f * BannerAlpha);
	}

	return FMath::Lerp(CompactBottom, BannerBottom, Reg >= 0 ? Clamp01(BannerAlpha) : 0.0f);
}

// ============================================================================
// 普通 HUD：右上当前目标（拆成“地点标签 + 行动句”，不再堆叠履迹/日志；日志进舆图）
// ============================================================================
void DrawObjective(FUI& Ui, const AThreeBodyGameMode* GM, float ObjPulse)
{
	const float U = Ui.U;
	const float RX = Ui.SW - 24.0f * U;
	const float Top = 18.0f * U;
	const float PadX = 15.0f * U;
	const float W = FMath::Clamp(Ui.SW * 0.30f, 286.0f * U, 398.0f * U);
	const float X = RX - W;
	const float CX = X + PadX;
	const float CW = W - PadX * 2.0f;
	const float Pulse = Clamp01(ObjPulse);

	const FString Full = GM->GetObjectiveText();
	FString Tag;
	FString Body = Full;
	int32 Split = INDEX_NONE;
	if (Full.FindChar(TEXT('：'), Split) || Full.FindChar(TEXT(':'), Split))
	{
		Tag = TrimSpaces(Full.Left(Split));
		Body = TrimSpaces(Full.Mid(Split + 1));
	}
	while (Body.Len() > 0 && Body[Body.Len() - 1] == TEXT('。'))
	{
		Body.LeftChopInline(1);
	}

	const float HeadScale = 0.82f * U;
	const float HeadH = Ui.LineHeight(HeadScale);
	const float TagScale0 = 1.06f * U;
	const float BodyScale = 1.0f * U;
	const float BodyGap = 2.2f * U;

	float CurY = Top;
	const float HeadY = CurY;
	CurY += HeadH + 2.0f * U;

	float TagY = -1.0f;
	float TagScale = TagScale0;
	FVector2D TagSz = FVector2D::ZeroVector;
	if (!Tag.IsEmpty())
	{
		TagY = CurY;
		TagScale = Ui.FitScaleBold(Tag, TagScale0, CW - 14.0f * U, 0.82f * U);
		TagSz = Ui.MeasureBold(Tag, TagScale);
		CurY += static_cast<float>(TagSz.Y) + 1.0f * U;
	}

	const TArray<FString> BodyLines = Ui.WrapLines(Body, CW, BodyScale, 3);
	const float BodyY = CurY;
	const float BodyStep = Ui.LineHeight(BodyScale) + BodyGap;
	const float BodyH = static_cast<float>(BodyLines.Num()) * BodyStep - BodyGap;
	CurY = BodyY + BodyH;

	float EndY = -1.0f;
	float EndScale = 0.80f * U;
	const FString EndText = TEXT("长夜纪事 · 第 137 号文明 · 四十八年");
	if (GM->IsEndingSeen())
	{
		EndY = CurY + 6.0f * U;
		EndScale = Ui.FitScale(EndText, 0.80f * U, CW - 24.0f * U, 0.66f * U);
		CurY = EndY + Ui.LineHeight(EndScale);
	}
	const float ContentBottom = CurY;

	// 柔和暗底 + 外圈墨晕（脉冲时微亮）
	const float PlateX = X - 5.0f * U;
	const float PlateY = Top - 2.0f * U;
	const float PlateW = W + 10.0f * U;
	const float PlateH = (ContentBottom + 12.0f * U) - PlateY;
	Ui.Glow(X + W * 0.60f, PlateY + PlateH * 0.52f, W * 1.42f, PlateH * 2.2f, 0.28f + 0.08f * Pulse, ColInkDeep);
	Ui.Plate(PlateX, PlateY, PlateW, PlateH, 18.0f * U, ColInkDeep, 0.55f + 0.10f * Pulse);

	// 标题行：右对齐 + 细金线 + 脉冲菱形
	const FString HeadText = TEXT("当前目标");
	const float HeadW = static_cast<float>(Ui.MeasureBold(HeadText, HeadScale).X);
	Ui.TextBold(HeadText, RX - PadX, HeadY, ColGoldText, HeadScale, 2, true, 0.90f + 0.10f * Pulse);
	const float HeadMid = HeadY + HeadH * 0.5f;
	const float LineR = RX - PadX - HeadW - 8.0f * U;
	const float LineL = CX + 14.0f * U;
	if (LineR > LineL + 8.0f * U)
	{
		Ui.Line(LineL, HeadMid, LineR, HeadMid, ColOutline, 2.4f, 0.30f);
		Ui.Line(LineL, HeadMid, LineR, HeadMid, ColGold, 0.95f, 0.46f + 0.34f * Pulse);
		Ui.Diamond(LineL - 7.0f * U, HeadMid, 2.4f * U, ColGoldBright, 0.85f, 0.75f + 0.25f * Pulse);
	}

	// 地点标签（粗体金白 + 菱形标点）
	if (!Tag.IsEmpty())
	{
		const float TagMid = TagY + static_cast<float>(TagSz.Y) * 0.5f;
		Ui.Disc(CX + 3.5f * U, TagMid, 4.2f * U, ColGoldBright, 0.92f);
		Ui.Disc(CX + 3.5f * U, TagMid, 1.6f * U, ColInkDeep, 0.95f);
		Ui.TextBold(Tag, CX + 13.0f * U, TagY, MixColor(ColGoldText, ColIvory, 0.22f * Pulse), TagScale, 0, true, 0.99f);
	}

	// 行动句
	float BY = BodyY;
	for (int32 I = 0; I < BodyLines.Num(); ++I)
	{
		Ui.Text(BodyLines[I], CX, BY, ColIvory, BodyScale, 0, true, 0.96f + 0.04f * Pulse);
		BY += BodyStep;
	}

	if (EndY > 0.0f)
	{
		const float MidY = EndY + Ui.LineHeight(EndScale) * 0.5f;
		for (int32 I = 0; I < 3; ++I)
		{
			Ui.Disc(CX + 3.5f * U + static_cast<float>(I) * 6.0f * U, MidY, 1.9f * U, I == 1 ? ColGoldBright : ColCyan, 0.92f);
		}
		Ui.Text(EndText, CX + 25.0f * U, EndY, ColGoldText, EndScale, 0, true, 0.96f);
	}

	// 目标更新时的细光条（短促扫入后消散）
	if (Pulse > 0.02f)
	{
		const float BarH = (ContentBottom - Top + 8.0f * U) * EaseOutCubic(Pulse);
		Ui.Line(PlateX + 7.0f * U, Top + 1.0f * U, PlateX + 7.0f * U, Top + 1.0f * U + BarH, ColGoldBright, 1.9f, 0.72f * Pulse);
	}
}

// ============================================================================
// 普通 HUD：左下生存与行囊（刻度盘 + 热暴露标尺 + 气候语义 + 三件行囊；移除重复的打火/履迹摘要）
// ============================================================================
void DrawVitals(FUI& Ui, const AThreeBodyGameMode* GM, const AThreeBodyCharacter* Hero)
{
	using namespace ThreeBodyWorldData;
	(void)Hero;
	const float U = Ui.U;
	const float X = 24.0f * U;
	const float Bottom = Ui.SH - 16.0f * U;
	const float Row1S = 0.98f * U;
	const float StateS = 0.96f * U;
	const float SupS0 = 0.98f * U;
	const float LH1 = Ui.LineHeight(Row1S);
	const float LHS = Ui.LineHeight(StateS);
	const float LHSup = Ui.LineHeight(SupS0);
	const float PadTop = 4.0f * U;
	const float H = PadTop + LH1 + 6.5f * U + 7.5f * U + LHS + 8.0f * U + LHSup + 5.0f * U;
	const float Top = Bottom - H;

	const float R = 22.0f * U;
	const float Cx = X + R + 2.0f * U;
	const float Cy = Top + 31.0f * U;
	const float ColX = Cx + R + 14.0f * U;
	const float W = FMath::Clamp(Ui.SW * 0.29f, 272.0f * U, 372.0f * U);
	const float RX = X + W;
	const float ColW = FMath::Max(80.0f * U, RX - ColX);

	// 柔和局部暗底（外圈墨晕 + 九宫格羽化圆角底）
	Ui.Glow(X + W * 0.46f, Top + H * 0.52f, W * 1.40f, H * 2.6f, 0.32f, ColInkDeep);
	Ui.Plate(X - 9.0f * U, Top - 3.0f * U, W + 14.0f * U, H + 12.0f * U, 18.0f * U, ColInkDeep, 0.50f);

	// ---- 体温刻度盘 ----
	const float Warmth = FMath::Clamp(GM->GetWarmth(), 0.0f, 100.0f);
	const float A0 = Deg(135.0f);
	const float Sweep = Deg(270.0f);
	const float WFrac = Warmth / 100.0f;
	const float LowPulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 4.6f);
	const FLinearColor WTone = WarmTone(Warmth);

	for (int32 I = 0; I <= 12; ++I)
	{
		const float A = A0 + Sweep * static_cast<float>(I) / 12.0f;
		const float R0 = R * 1.12f;
		const float R1 = R0 + ((I % 3 == 0) ? 3.0f : 1.7f) * U;
		Ui.Line(Cx + FMath::Cos(A) * R0, Cy + FMath::Sin(A) * R0, Cx + FMath::Cos(A) * R1, Cy + FMath::Sin(A) * R1, ColIvoryDim, 0.8f, 0.66f);
	}
	Ui.Arc(Cx, Cy, R, A0, A0 + Sweep, ColOutline, 4.8f, 0.36f, 30);
	Ui.Arc(Cx, Cy, R, A0, A0 + Sweep, ColIvoryDim, 2.3f, 0.30f, 30);
	const float FillSpan = Sweep * FMath::Clamp(WFrac, 0.008f, 1.0f);
	Ui.Arc(Cx, Cy, R, A0, A0 + FillSpan, ColOutline, 5.2f, 0.34f, 30);
	Ui.Arc(Cx, Cy, R, A0, A0 + FillSpan, WTone, 2.9f, Warmth < 25.0f ? LowPulse : 1.0f, 30);
	{
		const float EA = A0 + FillSpan;
		const float Ex = Cx + FMath::Cos(EA) * R;
		const float Ey = Cy + FMath::Sin(EA) * R;
		Ui.Disc(Ex, Ey, 3.6f * U, ColInkDeep, 0.88f);
		Ui.Disc(Ex, Ey, 2.1f * U, WTone, 0.99f);
	}

	const int32 Wv = FMath::RoundToInt(Warmth);
	const float VScale = Wv >= 100 ? 1.02f * U : 1.22f * U;
	const FString WStr = FString::Printf(TEXT("%d"), Wv);
	const FLinearColor WValCol = Warmth < 25.0f ? MixColor(ColDanger, ColIvory, 0.3f * LowPulse) : ColIvory;
	Ui.TextBold(WStr, Cx, Cy - Ui.LineHeight(VScale) * 0.5f + 0.5f * U, WValCol, VScale, 1, true, 1.0f);

	const float CapY = Cy + R * 1.12f + 7.0f * U;
	const float CapS = 0.88f * U;
	const FString Cap = TEXT("体温");
	const float CapW = static_cast<float>(Ui.Measure(Cap, CapS).X);
	const float CapGroup = CapW + 13.0f * U;
	IconFlame(Ui, Cx - CapGroup * 0.5f + 3.5f * U, CapY + Ui.LineHeight(CapS) * 0.5f, 4.2f * U, WTone, 0.98f);
	Ui.Text(Cap, Cx - CapGroup * 0.5f + 11.0f * U, CapY, ColIvoryDim, CapS, 0, true, 0.96f);

	// ---- 热暴露标尺 ----
	const float Heat = FMath::Clamp(GM->GetHeat(), 0.0f, 100.0f);
	const FLinearColor HTone = HeatTone(Heat);
	const float Row1Y = Top + PadTop;
	IconSun(Ui, ColX + 5.5f * U, Row1Y + LH1 * 0.5f, 5.2f * U, HTone, 0.98f);
	Ui.Text(TEXT("热暴露"), ColX + 14.0f * U, Row1Y, ColIvoryDim, Row1S, 0, true, 0.96f);
	const FString HeatVal = FString::Printf(TEXT("%02d / 100"), FMath::RoundToInt(Heat));
	Ui.TextBold(HeatVal, RX, Row1Y + (LH1 - Ui.LineHeight(Row1S)) * 0.5f, Heat > 30.0f ? HTone : ColIvory, Row1S, 2, true, 0.98f);

	const float GY = Row1Y + LH1 + 6.5f * U;
	const float HFrac = Heat / 100.0f;
	Ui.Line(ColX, GY, RX, GY, ColOutline, 4.4f, 0.34f);
	Ui.Line(ColX, GY, RX, GY, ColIvoryDim, 2.2f, 0.34f);
	const float TickFrac[3] = { 0.30f, 0.65f, 1.0f };
	for (int32 I = 0; I < 3; ++I)
	{
		const float TX = ColX + ColW * TickFrac[I];
		Ui.Line(TX, GY - 3.0f * U, TX, GY + 3.0f * U, ColOutline, 2.6f, 0.30f);
		Ui.Line(TX, GY - 2.6f * U, TX, GY + 2.6f * U, I == 0 ? ColWarn : (I == 1 ? ColDanger : ColIvoryDim), 1.0f, 0.88f);
	}
	if (HFrac > 0.004f)
	{
		const float FX = ColX + ColW * HFrac;
		Ui.Line(ColX, GY, FX, GY, HTone, 2.8f, 0.98f);
		Ui.Disc(FX, GY, 4.2f * U, ColInkDeep, 0.90f);
		Ui.Disc(FX, GY, 2.5f * U, HTone, 0.99f);
	}

	// ---- 气候 / 身体语义行（火塘细节交给火塘面板，避免左右重复） ----
	const float StateY = GY + 7.5f * U;
	FString State;
	FLinearColor StateC = ColIvoryDim;
	if (GM->GetRescueRemaining() > 0.0f) { State = TEXT("失温求援 · 立即取暖"); StateC = ColDanger; }
	else if (Heat > 65.0f) { State = TEXT("灼热 · 速寻岩影"); StateC = ColDanger; }
	else if (GM->GetSky() == EThreeBodySky::Heat && GM->IsInShade()) { State = TEXT("岩影 · 热暴露下降"); StateC = ColCyan; }
	else if (GM->IsHeadCovered()) { State = TEXT("蒙皮遮头 · 烈日 +3/s"); StateC = ColWarn; }
	else if (GM->GetSky() == EThreeBodySky::Heat) { State = TEXT("烈日 · 热暴露上升"); StateC = ColWarn; }
	else if (GM->GetSky() == EThreeBodySky::Night) { State = TEXT("寒夜 · 留意体温"); StateC = ColCyan; }
	else if (GM->GetSky() == EThreeBodySky::Blue) { State = TEXT("蓝日 · 气候温和"); StateC = ColCyan; }
	else { State = TEXT("暮色 · 气候平稳"); StateC = ColGoldText; }
	const float StateFit = Ui.FitScale(State, StateS, ColW, 0.70f * U);
	Ui.Text(State, ColX, StateY, StateC, StateFit, 0, true, 0.96f);

	// ---- 行囊行：鱼干 / 碎柴 / 皮卷（按实测宽度排布，先收间距再等比缩放，不互相叠压） ----
	const float RowTop = StateY + LHS + 8.0f * U;
	const float RowCy = RowTop + LHSup * 0.5f;
	const FString FishLbl = FString::Printf(TEXT("鱼干 %d"), GM->GetRationCount());
	const FString WoodLbl = FString::Printf(TEXT("碎柴 %d/%d"), GM->GetWoodCount(), WoodTarget);
	const bool bCarry = GM->IsCarryingScroll();
	const FString ScrollLbl = bCarry ? FString(TEXT("皮卷 搬运中")) : FString(TEXT("皮卷 未持"));
	float SS = SupS0;
	float KS = 0.72f * U;
	float Gap = 10.0f * U;
	auto SupplyW = [&](const FString& Lbl, bool bHasKey) -> float
	{
		return 13.0f * U + static_cast<float>(Ui.Measure(Lbl, SS).X) + (bHasKey ? (4.0f * U + Ui.KeyCapWidth(TEXT("R"), KS)) : 0.0f);
	};
	{
		const float RawW = SupplyW(FishLbl, true) + SupplyW(WoodLbl, false) + SupplyW(ScrollLbl, false);
		if (RawW + Gap * 2.0f > ColW)
		{
			if (RawW + 4.0f * U * 2.0f <= ColW)
			{
				Gap = FMath::Max(4.0f * U, (ColW - RawW) * 0.5f);
			}
			else
			{
				const float Shrink = ColW / (RawW + 8.0f * U);
				SS *= Shrink;
				KS *= Shrink;
				Gap = 4.0f * U;
			}
		}
	}
	float CurX = ColX;
	auto DrawSupply = [&](int32 Kind, const FString& Lbl, const FString& Key, const FLinearColor& ToneC, float Alpha)
	{
		const float LH = Ui.LineHeight(SS);
		const float TY = RowCy - LH * 0.5f;
		if (Kind == 0) IconFish(Ui, CurX + 5.5f * U, RowCy, 8.4f * U, ToneC, Alpha);
		else if (Kind == 1) IconWood(Ui, CurX + 5.5f * U, RowCy, 5.8f * U, ToneC, Alpha);
		else IconScroll(Ui, CurX + 5.5f * U, RowCy, 5.6f * U, ToneC, Alpha);
		Ui.Text(Lbl, CurX + 13.0f * U, TY, ToneC, SS, 0, true, Alpha);
		float NextX = CurX + 13.0f * U + static_cast<float>(Ui.Measure(Lbl, SS).X);
		if (!Key.IsEmpty())
		{
			const float KH = Ui.KeyCapHeight(KS);
			NextX += 4.0f * U;
			Ui.KeyCap(NextX, RowCy - KH * 0.5f, Key, ColGoldText, KS, Alpha * 0.96f);
			NextX += Ui.KeyCapWidth(Key, KS);
		}
		CurX = NextX + Gap;
	};
	const bool bNoRation = GM->GetRationCount() <= 0;
	DrawSupply(0, FishLbl, TEXT("R"), bNoRation ? ColIvoryDim : ColIvory, bNoRation ? 0.74f : 0.98f);
	DrawSupply(1, WoodLbl, FString(), ColGoldText, 0.98f);
	DrawSupply(2, ScrollLbl, FString(), bCarry ? ColGoldText : ColIvory, bCarry ? 0.98f : 0.94f);
}

// ============================================================================
// 普通 HUD：A–B 枯树火塘面板（靠近火场或身处 B 时显示在左上地点块下方）
// 保留全部语义：三次打火 / 引火物未燃 / 碎柴不足 / 火星输入锁 / 点燃过渡 / 背火·蹲下·背风 / 风向 / 下一档加速建议
// ============================================================================
void DrawFirePanel(FUI& Ui, const AThreeBodyGameMode* GM, float X, float Y, float W, float Alpha)
{
	if (!GM) return;
	const float U = Ui.U;
	const bool bLit = GM->IsFireLit();
	const int32 Strikes = GM->GetFireStrikeCount();
	const int32 Needed = FMath::Max(1, GM->GetFireStrikesNeeded());
	const bool bLock = GM->IsFireStriking();
	const bool bSpark = GM->IsFireSparking();
	const bool bIgniting = GM->IsFireIgniteTransition();
	const FLinearColor ToneC = bLit ? ColGoldBright : ((bLock || bSpark) ? ColWarn : ColGold);
	const float PadX = 14.0f * U;
	const float InnerW = W - PadX * 2.0f;
	const float TitleS = 1.0f * U;
	const float TitleLH = Ui.LineHeight(TitleS);
	const float RowBS = 0.92f * U;
	const float RowBLH = Ui.LineHeight(RowBS);
	const float HintS = 0.86f * U;
	const float HintLH = Ui.LineHeight(HintS);
	const float TopPad = 11.0f * U;

	// ---- 先量尺寸 ----
	const float RowAY = Y + TopPad;
	const float RowBY = RowAY + TitleLH + 7.5f * U;
	const float H1Y = RowBY + RowBLH + 6.0f * U;
	const float H2Y = H1Y + HintLH + 2.5f * U;
	const bool bShowBar = bSpark || bLock || (bLit && bIgniting);
	const float BottomPad = bShowBar ? 12.5f * U : 9.0f * U;
	const float H = (H2Y + HintLH + BottomPad) - Y;

	// ---- 柔和暗底 ----
	Ui.Glow(X + W * 0.50f, Y + H * 0.52f, W * 1.42f, H * 2.35f, 0.30f * Alpha, ColInkDeep);
	Ui.Plate(X - 5.0f * U, Y - 2.0f * U, W + 10.0f * U, H + 6.0f * U, 17.0f * U, ColInkDeep, 0.55f * Alpha);

	// ---- 标题行 ----
	IconFlame(Ui, X + PadX + 5.0f * U, RowAY + TitleLH * 0.5f, 5.4f * U, ToneC, 0.98f * Alpha);
	const FString Title = TEXT("B 枯树火塘");
	Ui.TextBold(Title, X + PadX + 15.0f * U, RowAY, ColGoldText, TitleS, 0, true, 0.98f * Alpha);
	const float TitleW = static_cast<float>(Ui.MeasureBold(Title, TitleS).X);
	FString HeadText;
	FLinearColor HeadCol = ColIvoryDim;
	if (bLit)
	{
		HeadText = bIgniting ? TEXT("营火已燃 · 火势渐旺") : TEXT("营火已燃 · 回暖中");
		HeadCol = ColGood;
	}
	else if (bLock)
	{
		HeadText = TEXT("火星刚溅起 · 引火物未燃");
		HeadCol = ColWarn;
	}
	else if (Strikes > 0)
	{
		HeadText = TEXT("火星已起 · 引火物未燃");
		HeadCol = ColWarn;
	}
	else
	{
		HeadText = TEXT("引火物未燃");
	}
	const float HeadS = Ui.FitScale(HeadText, 0.86f * U, FMath::Max(60.0f * U, W - PadX * 2.0f - TitleW - 30.0f * U), 0.66f * U);
	Ui.Text(HeadText, X + W - PadX, RowAY + (TitleLH - Ui.LineHeight(HeadS)) * 0.5f, HeadCol, HeadS, 2, true, 0.97f * Alpha);

	// ---- 三次打火小格 + 当前主状态 ----
	const float PipW = 21.0f * U;
	const float PipH = 6.6f * U;
	const float PipGap = 3.6f * U;
	const float PipsW = static_cast<float>(Needed) * (PipW + PipGap) - PipGap;
	const float PipsY = RowBY + (RowBLH - PipH) * 0.5f;
	const float Spark01 = bSpark ? Clamp01(GM->GetFireSpark01()) : 0.0f;
	for (int32 I = 0; I < Needed; ++I)
	{
		const float Px0 = X + PadX + static_cast<float>(I) * (PipW + PipGap);
		float Frac = 0.0f;
		FLinearColor FillC = ColWarn;
		if (bLit)
		{
			Frac = 1.0f;
			FillC = (I == Needed - 1) ? ColGoldBright : ColWarn;
		}
		else if (I < Strikes)
		{
			Frac = 1.0f;
			FillC = ColWarn;
		}
		else if (I == Strikes && bSpark)
		{
			Frac = Spark01;
			FillC = ColWarn;
		}
		Ui.Pill(Px0, PipsY, PipW, PipH, PipH * 0.5f, ColInkDeep, 0.80f * Alpha);
		Ui.Line(Px0 + PipH * 0.5f, PipsY + 0.5f * U, Px0 + PipW - PipH * 0.5f, PipsY + 0.5f * U, ColIvoryDim, 0.75f, 0.36f * Alpha);
		Ui.Line(Px0 + PipH * 0.5f, PipsY + PipH - 0.5f * U, Px0 + PipW - PipH * 0.5f, PipsY + PipH - 0.5f * U, ColIvoryDim, 0.75f, 0.24f * Alpha);
		if (Frac > 0.02f)
		{
			const float Wf = FMath::Max(PipH, PipW * Clamp01(Frac));
			Ui.Pill(Px0, PipsY, Wf, PipH, PipH * 0.5f, FillC, 0.97f * Alpha);
		}
	}
	const FString StrikeLbl = FString::Printf(TEXT("打火 %d/%d"), Strikes, Needed);
	const float LabelS = RowBS;
	const float LabelW = static_cast<float>(Ui.Measure(StrikeLbl, LabelS).X);
	const float LabelX = X + PadX + PipsW + 7.0f * U;
	Ui.Text(StrikeLbl, LabelX, RowBY, ColIvory, LabelS, 0, true, 0.97f * Alpha);

	FString MainText;
	FLinearColor MainCol = ColIvory;
	if (bLit)
	{
		const FFireWarmthBreakdown& B = GM->GetFireWarmthBreakdown();
		MainText = FString::Printf(TEXT("%s %s"), *DescribeFireWarmthTier(B.Tier), *DescribeFireWarmthRate(B.RatePerSec));
		MainCol = B.Tier == EFireWarmthTier::ChestOnly ? ColWarn : ColGood;
	}
	else if (GM->GetWoodCount() < FFirePlayState::RequiredWood)
	{
		MainText = TEXT("碎柴不足 · 先拾满 3 捆");
		MainCol = ColWarn;
	}
	else if (bLock)
	{
		MainText = TEXT("火星未落 · 稍候再打");
		MainCol = ColWarn;
	}
	else
	{
		MainText = TEXT("按 E 打火 · 第 3 次点燃");
	}
	const float MainAvail = FMath::Max(64.0f * U, (X + W - PadX) - (LabelX + LabelW + 8.0f * U));
	const float MainS = Ui.FitScale(MainText, 0.88f * U, MainAvail, 0.62f * U);
	Ui.Text(MainText, X + W - PadX, RowBY + (RowBLH - Ui.LineHeight(MainS)) * 0.5f, MainCol, MainS, 2, true, 0.97f * Alpha);

	// ---- 两行紧凑提示（保留全部教程语义） ----
	const FString Wind = TEXT("西北风 → 东南");
	const float WindS = Ui.FitScale(Wind, 0.78f * U, W * 0.34f, 0.62f * U);
	const float WindW = static_cast<float>(Ui.Measure(Wind, WindS).X);
	Ui.Text(Wind, X + W - PadX, H1Y + (HintLH - Ui.LineHeight(WindS)) * 0.5f, ColCyan, WindS, 2, true, 0.94f * Alpha);

	if (bLit)
	{
		const FFireWarmthBreakdown& B = GM->GetFireWarmthBreakdown();
		struct FFlagDef { const TCHAR* Name; bool bOn; };
		const FFlagDef Flags[3] = { { TEXT("背火"), B.bBackToFire }, { TEXT("蹲下"), B.bCrouched }, { TEXT("背风"), B.bLeeward } };
		auto FlagPairW = [&](float S, int32 I) -> float
		{
			const FString Val = Flags[I].bOn ? TEXT("是") : TEXT("否");
			return static_cast<float>(Ui.Measure(Flags[I].Name, S).X) + 3.0f * U + static_cast<float>(Ui.Measure(Val, S).X);
		};
		const float SepW = 15.0f * U;
		const float FlagS0 = 0.86f * U;
		const float FlagAreaW = FMath::Max(80.0f * U, InnerW - WindW - 12.0f * U);
		float FlagS = FlagS0;
		const float FlagsW0 = FlagPairW(FlagS0, 0) + FlagPairW(FlagS0, 1) + FlagPairW(FlagS0, 2) + 2.0f * SepW;
		if (FlagsW0 > FlagAreaW) FlagS = FMath::Max(0.64f * U, FlagS0 * FlagAreaW / FlagsW0);
		const float FlagsW = FlagPairW(FlagS, 0) + FlagPairW(FlagS, 1) + FlagPairW(FlagS, 2) + 2.0f * SepW;
		float Fx = X + W - PadX - WindW - 12.0f * U - FlagsW;
		if (Fx < X + PadX) Fx = X + PadX;
		const float FlagY = H1Y + (HintLH - Ui.LineHeight(FlagS)) * 0.5f;
		for (int32 I = 0; I < 3; ++I)
		{
			const FString Val = Flags[I].bOn ? TEXT("是") : TEXT("否");
			const float NW = static_cast<float>(Ui.Measure(Flags[I].Name, FlagS).X);
			Ui.Text(Flags[I].Name, Fx, FlagY, ColIvoryDim, FlagS, 0, true, 0.95f * Alpha);
			Ui.Text(Val, Fx + NW + 3.0f * U, FlagY, Flags[I].bOn ? ColGood : ColIvoryDim, FlagS, 0, true, 0.98f * Alpha);
			Fx += FlagPairW(FlagS, I);
			if (I < 2)
			{
				Ui.Disc(Fx + SepW * 0.5f, FlagY + Ui.LineHeight(FlagS) * 0.5f, 1.3f * U, ColIvoryDim, 0.55f * Alpha);
				Fx += SepW;
			}
		}

		FString NextHint;
		if (!B.bBackToFire) NextHint = TEXT("再加速：挪步转身背对火堆");
		else if (!B.bCrouched) NextHint = TEXT("再加速：按 C 蹲下");
		else if (!B.bLeeward) NextHint = TEXT("再加速：移到火堆东南侧背风");
		else NextHint = TEXT("已达最佳回暖：背火 + 蹲下 + 背风");
		const bool bBest = B.bBackToFire && B.bCrouched && B.bLeeward;
		const float NextS = Ui.FitScale(NextHint, HintS, InnerW, 0.66f * U);
		Ui.Text(NextHint, X + PadX, H2Y, (bBest || bIgniting) ? ColGoldText : ColIvory, NextS, 0, true, 0.96f * Alpha);
	}
	else
	{
		const FString Rule = TEXT("前两次只溅火星，第 3 次点燃");
		const float RuleS = Ui.FitScale(Rule, HintS, FMath::Max(80.0f * U, InnerW - WindW - 10.0f * U), 0.66f * U);
		Ui.Text(Rule, X + PadX, H1Y + (HintLH - Ui.LineHeight(RuleS)) * 0.5f, ColIvory, RuleS, 0, true, 0.96f * Alpha);
		const bool bNeedWood = GM->GetWoodCount() < FFirePlayState::RequiredWood;
		const FString Tip = bNeedWood
			? FString(TEXT("碎柴不足：先在枯树下按 E 拾柴（需 3 捆）"))
			: FString(TEXT("打火后：背火 / 蹲下 / 背风可叠加回暖 · 背风面在东南侧"));
		const float TipS = Ui.FitScale(Tip, HintS, InnerW, 0.64f * U);
		Ui.Text(Tip, X + PadX, H2Y, bNeedWood ? ColWarn : ColCyan, TipS, 0, true, 0.95f * Alpha);
	}

	// ---- 底部细进度条：火星 / 输入锁 / 点燃过渡 ----
	if (bShowBar)
	{
		const float BarY = Y + H - 6.5f * U;
		float BarFrac = 0.0f;
		FLinearColor BarCol = ColWarn;
		if (bSpark)
		{
			BarFrac = GM->GetFireSpark01();
			BarCol = FLinearColor(1.0f, 0.62f, 0.20f, 0.98f);
		}
		else if (bLit && bIgniting)
		{
			BarFrac = GM->GetFireIgniteBlend01();
			BarCol = ColGoldBright;
		}
		else if (bLock)
		{
			BarFrac = 1.0f - GM->GetFireStrikeLock01();
			BarCol = MixColor(ColWarn, ColWarmBronze, 0.30f);
		}
		BarFrac = Clamp01(BarFrac);
		Ui.Line(X + PadX, BarY, X + W - PadX, BarY, ColOutline, 4.2f, 0.32f * Alpha);
		Ui.Line(X + PadX, BarY, X + W - PadX, BarY, ColIvoryDim, 2.0f, 0.28f * Alpha);
		if (BarFrac > 0.005f)
		{
			const float Fx1 = X + PadX + InnerW * BarFrac;
			Ui.Line(X + PadX, BarY, Fx1, BarY, BarCol, 2.8f, 0.98f * Alpha);
			Ui.Disc(Fx1, BarY, 3.4f * U, ColInkDeep, 0.88f * Alpha);
			Ui.Disc(Fx1, BarY, 2.0f * U, BarCol, 0.99f * Alpha);
		}
	}
}

// ============================================================================
// 普通 HUD：正下情境交互与观星进度（柔和胶囊底 + 平滑圆键徽）
// ============================================================================
void DrawPromptAndObserve(FUI& Ui, const AThreeBodyGameMode* GM, const FString& Prompt, float PromptAlpha, float ObserveAlpha)
{
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	const float Anchor = Ui.SH - 112.0f * U; // 交互提示底边锚点（贴近底边，不压角色躯干）
	float StackBottom = Anchor;

	if (PromptAlpha > 0.01f && !Prompt.IsEmpty())
	{
		const float PScale = 1.02f * U;
		const float KR = 12.5f * U;
		const float Gap = 9.0f * U;
		const float PadX = 12.0f * U;
		const float PadY = 8.0f * U;
		const float MaxPillW = FMath::Min(Ui.SW * 0.52f, 560.0f * U);
		const float TextMaxW = FMath::Max(100.0f * U, MaxPillW - PadX * 2.0f - KR * 2.0f - Gap);
		const TArray<FString> Lines = Ui.WrapLines(Prompt, TextMaxW, PScale, 2);
		float TextW = 0.0f;
		for (const FString& L : Lines) TextW = FMath::Max(TextW, static_cast<float>(Ui.Measure(L, PScale).X));
		const float LH = Ui.LineHeight(PScale);
		const float Step = LH + 1.6f * U;
		const float TextH = static_cast<float>(Lines.Num()) * Step - 1.6f * U;
		const float RowH = FMath::Max(KR * 2.0f, TextH);
		const float ContentW = KR * 2.0f + Gap + TextW;
		const float PillW = ContentW + PadX * 2.0f;
		const float PillH = RowH + PadY * 2.0f;
		const float In = EaseOutCubic(Clamp01(PromptAlpha));
		const float PillY = Anchor - PillH - 4.0f * U + (1.0f - In) * 6.0f * U;
		const float PillX = Cx - PillW * 0.5f;
		const bool bFireBusy = GM->IsFireStriking() || GM->IsFireSparking();
		const FLinearColor PromptEdge = bFireBusy ? ColWarn : ColGoldBright;

		Ui.Glow(Cx, PillY + PillH * 0.5f, PillW * 1.30f, PillH * 3.2f, 0.32f * PromptAlpha, ColInkDeep);
		Ui.Plate(PillX, PillY, PillW, PillH, FMath::Min(20.0f * U, PillH * 0.5f), ColInkDeep, 0.62f * PromptAlpha);

		// 顶部细金引线 + 菱形
		const float OrnY = PillY - 2.4f * U;
		const float HalfGap = 8.0f * U;
		Ui.Line(PillX + PillW * 0.28f, OrnY, Cx - HalfGap, OrnY, ColOutline, 2.4f, 0.30f * PromptAlpha);
		Ui.Line(Cx + HalfGap, OrnY, PillX + PillW * 0.72f, OrnY, ColOutline, 2.4f, 0.30f * PromptAlpha);
		Ui.Line(PillX + PillW * 0.28f, OrnY, Cx - HalfGap, OrnY, PromptEdge, 0.95f, 0.62f * PromptAlpha);
		Ui.Line(Cx + HalfGap, OrnY, PillX + PillW * 0.72f, OrnY, PromptEdge, 0.95f, 0.62f * PromptAlpha);
		Ui.Diamond(Cx, OrnY, 2.3f * U, PromptEdge, 0.8f, 0.92f * PromptAlpha);

		// 圆形 E 键徽
		const float BCx = PillX + PadX + KR;
		const float BCy = PillY + PillH * 0.5f;
		Ui.Disc(BCx, BCy, KR, ColInkDeep, 0.84f * PromptAlpha);
		Ui.Ring(BCx, BCy, KR, PromptEdge, 1.5f, 0.96f * PromptAlpha, 24);
		Ui.Arc(BCx, BCy, KR + 3.0f * U, Deg(200.0f), Deg(252.0f), bFireBusy ? ColWarn : ColCyan, 1.0f, 0.80f * PromptAlpha, 8);
		const float ES = 1.04f * U;
		Ui.TextBold(TEXT("E"), BCx, BCy - Ui.LineHeight(ES) * 0.5f + 0.5f * U, PromptEdge, ES, 1, true, PromptAlpha);

		// 提示文本（最多两行）
		const float TX = BCx + KR + Gap;
		const float TY = PillY + (PillH - TextH) * 0.5f;
		for (int32 I = 0; I < Lines.Num(); ++I)
		{
			Ui.Text(Lines[I], TX, TY + static_cast<float>(I) * Step, ColIvory, PScale, 0, true, PromptAlpha);
		}

		// 短促火星进度（0.46s）：与表现层迸溅同源
		if (GM->IsFireSparking())
		{
			const float SparkW = FMath::Min(PillW * 0.86f, 340.0f * U);
			const float BY = Anchor - 1.2f * U;
			const float SparkFrac = Clamp01(GM->GetFireSpark01());
			Ui.Line(Cx - SparkW * 0.5f, BY, Cx + SparkW * 0.5f, BY, ColOutline, 4.0f, 0.34f * PromptAlpha);
			Ui.Line(Cx - SparkW * 0.5f, BY, Cx + SparkW * 0.5f, BY, ColIvoryDim, 1.8f, 0.28f * PromptAlpha);
			if (SparkFrac > 0.005f)
			{
				const float Fx = Cx - SparkW * 0.5f + SparkW * SparkFrac;
				Ui.Line(Cx - SparkW * 0.5f, BY, Fx, BY, FLinearColor(1.0f, 0.62f, 0.20f, 0.98f), 2.6f, 0.96f * PromptAlpha);
				Ui.Disc(Fx, BY, 3.2f * U, ColInkDeep, 0.86f * PromptAlpha);
				Ui.Disc(Fx, BY, 1.9f * U, FLinearColor(1.0f, 0.62f, 0.20f, 0.98f), 0.99f * PromptAlpha);
			}
		}
		StackBottom = PillY - 5.0f * U;
	}

	if (ObserveAlpha > 0.01f)
	{
		const float OScale = 0.96f * U;
		const float Frac = FMath::Clamp(GM->GetObserveProgress01(), 0.0f, 1.0f);
		const FString Label = FString::Printf(TEXT("观星定盘 · 保持伫立  %d%%"), FMath::RoundToInt(Frac * 100.0f));
		const float LabelW = static_cast<float>(Ui.Measure(Label, OScale).X);
		const float LabelH = Ui.LineHeight(OScale);
		const float BarW = FMath::Clamp(LabelW * 0.82f, 180.0f * U, 300.0f * U);
		const float PillW = FMath::Max(LabelW, BarW) + 40.0f * U;
		const float PadY = 8.0f * U;
		const float PillH = LabelH + 11.0f * U + PadY * 2.0f;
		const float PillY = StackBottom - PillH - 2.0f * U;
		const float PillX = Cx - PillW * 0.5f;
		Ui.Glow(Cx, PillY + PillH * 0.5f, PillW * 1.3f, PillH * 3.0f, 0.28f * ObserveAlpha, ColInkDeep);
		Ui.Plate(PillX, PillY, PillW, PillH, FMath::Min(18.0f * U, PillH * 0.5f), ColInkDeep, 0.56f * ObserveAlpha);
		Ui.Text(Label, Cx, PillY + PadY, ColCyan, OScale, 1, true, 0.98f * ObserveAlpha);
		const float BY = PillY + PadY + LabelH + 6.5f * U;
		const float BX0 = Cx - BarW * 0.5f;
		const float BX1 = Cx + BarW * 0.5f;
		Ui.Line(BX0, BY, BX1, BY, ColOutline, 4.0f, 0.32f * ObserveAlpha);
		Ui.Line(BX0, BY, BX1, BY, ColIvoryDim, 2.2f, 0.30f * ObserveAlpha);
		for (int32 I = 1; I < 4; ++I)
		{
			const float TX = BX0 + BarW * static_cast<float>(I) / 4.0f;
			Ui.Line(TX, BY - 2.2f * U, TX, BY + 2.2f * U, ColCyanDeep, 0.85f, 0.78f * ObserveAlpha);
		}
		if (Frac > 0.005f)
		{
			Ui.Line(BX0, BY, BX0 + BarW * Frac, BY, ColCyan, 2.6f, 0.98f * ObserveAlpha);
		}
		const float Kx = BX0 + BarW * Frac;
		Ui.Disc(Kx, BY, 5.0f * U, ColInkDeep, 0.88f * ObserveAlpha);
		IconStar4(Ui, Kx, BY, 4.0f * U, ColGoldBright, ObserveAlpha);
	}
}

// ============================================================================
// 普通 HUD：失温求援（最高优先级，柔和胶囊暗底 + 危险色引线）
// ============================================================================
void DrawRescue(FUI& Ui, const AThreeBodyGameMode* GM, float BottomY, float Alpha)
{
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	const float Scale = 1.04f * U;
	const float MaxW = FMath::Min(Ui.SW * 0.56f, 600.0f * U);
	const float Pulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 5.4f);
	const FString Txt = FString::Printf(TEXT("失温求援 %.1f 秒 · 近火源取暖或按 R 进食"), GM->GetRescueRemaining());
	const TArray<FString> Lines = Ui.WrapLines(Txt, MaxW - 36.0f * U, Scale, 2);
	float TW = 0.0f;
	for (const FString& L : Lines) TW = FMath::Max(TW, static_cast<float>(Ui.Measure(L, Scale).X));
	const float Step = Ui.LineHeight(Scale) + 2.0f * U;
	const float TH = static_cast<float>(Lines.Num()) * Step - 2.0f * U;
	const float PadX = 20.0f * U;
	const float PadY = 10.0f * U;
	const float PillW = FMath::Min(TW + PadX * 2.0f, Ui.SW - 32.0f * U);
	const float PillH = TH + PadY * 2.0f;
	const float PillY = BottomY - PillH;
	const float PillX = Cx - PillW * 0.5f;

	Ui.Glow(Cx, PillY + PillH * 0.5f, PillW * 1.3f, PillH * 3.2f, 0.34f * Alpha, ColInkDeep);
	Ui.Plate(PillX, PillY, PillW, PillH, FMath::Min(20.0f * U, PillH * 0.5f), ColInkDeep, 0.62f * Alpha);
	Ui.Line(Cx - TW * 0.32f, PillY - 3.0f * U, Cx + TW * 0.32f, PillY - 3.0f * U, ColOutline, 2.8f, 0.34f * Alpha);
	Ui.Line(Cx - TW * 0.32f, PillY - 3.0f * U, Cx + TW * 0.32f, PillY - 3.0f * U, ColDanger, 1.3f, Alpha * (0.72f + 0.28f * Pulse));
	Ui.Diamond(Cx, PillY - 3.0f * U, 2.4f * U, ColGoldBright, 0.85f, Alpha * Pulse);
	const FLinearColor TC = MixColor(ColDanger, ColIvory, 0.30f + 0.12f * Pulse);
	Ui.TextBlock(Lines, Cx, PillY + PadY, Scale, TC, 2.0f * U, 1, true, Alpha);
}

// ============================================================================
// 普通 HUD：巨摆节律波形（靠近 F 或身处 F 时出现）
// ============================================================================
void DrawPendulum(FUI& Ui, const AThreeBodyGameMode* GM, float Y, float Alpha)
{
	const float U = Ui.U;
	const float W = FMath::Min(440.0f * U, Ui.SW * 0.46f);
	const float H = 78.0f * U;
	const float X = (Ui.SW - W) * 0.5f;
	const float Cx = Ui.SW * 0.5f;
	const float Danger = FMath::Clamp(GM->GetPendulumDanger01(), 0.0f, 1.0f);
	const float Phase = FMath::Clamp(GM->GetPendulumPhase01(), 0.0f, 1.0f);
	const float Ttc = GM->GetPendulumTimeToCenter();
	const bool bDanger = Danger > 0.55f;
	const FLinearColor DC = bDanger ? ColDanger : ColCyan;

	Ui.Glow(Cx, Y + H * 0.5f, W * 1.30f, H * 2.4f, 0.28f * Alpha, ColInkDeep);
	Ui.Plate(X, Y, W, H, 17.0f * U, ColInkDeep, 0.55f * Alpha);

	const float PadX = 16.0f * U;
	const float TitleS = 0.92f * U;
	const float Row1Y = Y + 7.0f * U;
	const float TitleLH = Ui.LineHeight(TitleS);
	Ui.TextBold(TEXT("巨摆律 · 十三座同相"), X + PadX, Row1Y, ColGoldText, TitleS, 0, true, 0.96f * Alpha);
	const FString TtcStr = FString::Printf(TEXT("距中线 %.1f 秒"), Ttc);
	Ui.TextBold(TtcStr, X + W - PadX, Row1Y + (TitleLH - Ui.LineHeight(0.90f * U)) * 0.5f, bDanger ? ColDanger : ColIvory, 0.90f * U, 2, true, 0.97f * Alpha);

	const float X0 = X + PadX + 2.0f * U;
	const float X1 = X + W - PadX - 2.0f * U;
	const float PlotW = X1 - X0;
	const float BaseY = Y + 38.0f * U;
	const float Amp = 8.2f * U;

	Ui.Line(X0, BaseY, X1, BaseY, ColOutline, 3.4f, 0.30f * Alpha);
	Ui.Line(X0, BaseY, X1, BaseY, ColIvoryDim, 1.0f, 0.36f * Alpha);
	for (int32 I = 1; I < 24; ++I)
	{
		const float TX = X0 + PlotW * static_cast<float>(I) / 24.0f;
		Ui.Line(TX, BaseY - 1.5f * U, TX, BaseY + 1.5f * U, ColIvoryDim, 0.75f, 0.30f * Alpha);
	}
	Ui.Dashed(X0, BaseY - Amp * 0.45f, X1, BaseY - Amp * 0.45f, ColDanger, 0.8f, 4.0f * U, 4.0f * U, 0.42f * Alpha);
	Ui.Dashed(X0, BaseY + Amp * 0.45f, X1, BaseY + Amp * 0.45f, ColDanger, 0.8f, 4.0f * U, 4.0f * U, 0.36f * Alpha);

	// 正弦波：先暗色垫线，再金色主线
	FVector2D Prev(X0, BaseY);
	for (int32 I = 1; I <= 48; ++I)
	{
		const float P = static_cast<float>(I) / 48.0f;
		const FVector2D Q(X0 + PlotW * P, BaseY - FMath::Sin(P * 2.0f * PI) * Amp);
		Ui.Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(Q.X), static_cast<float>(Q.Y), ColOutline, 3.0f, 0.30f * Alpha);
		Prev = Q;
	}
	Prev = FVector2D(X0, BaseY);
	for (int32 I = 1; I <= 48; ++I)
	{
		const float P = static_cast<float>(I) / 48.0f;
		const FVector2D Q(X0 + PlotW * P, BaseY - FMath::Sin(P * 2.0f * PI) * Amp);
		Ui.Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(Q.X), static_cast<float>(Q.Y), ColGold, 1.35f, 0.86f * Alpha);
		Prev = Q;
	}

	// 当前位置指针
	const float MarkerX = X0 + PlotW * Phase;
	const float MarkerY = BaseY - FMath::Sin(Phase * 2.0f * PI) * Amp;
	Ui.Line(MarkerX, BaseY - Amp - 3.5f * U, MarkerX, BaseY + Amp + 3.5f * U, ColOutline, 2.8f, 0.30f * Alpha);
	Ui.Line(MarkerX, BaseY - Amp - 3.5f * U, MarkerX, BaseY + Amp + 3.5f * U, DC, 1.1f, 0.74f * Alpha);
	Ui.Disc(MarkerX, MarkerY, 6.0f * U, ColInkDeep, 0.92f * Alpha);
	Ui.Ring(MarkerX, MarkerY, 4.6f * U, DC, 1.4f, 0.99f * Alpha, 16);
	Ui.Disc(MarkerX, MarkerY, 1.8f * U, DC, 0.99f * Alpha);

	const float Row3S = 0.88f * U;
	const float Row3Y = Y + 53.5f * U;
	Ui.Diamond(X + PadX + 4.0f * U, Row3Y + Ui.LineHeight(Row3S) * 0.5f, 2.4f * U, DC, 0.9f, 0.95f * Alpha);
	const FString State = bDanger ? TEXT("危险 · 摆球过中线，退至巡道") : TEXT("安全间隙 · 目标至少 2.2 秒");
	const float StateS = Ui.FitScale(State, Row3S, W - PadX * 2.0f - 14.0f * U, 0.68f * U);
	Ui.Text(State, X + PadX + 14.0f * U, Row3Y, DC, StateS, 0, true, 0.97f * Alpha);
}

// ============================================================================
// 普通 HUD：右下常驻仅保留“M 舆图”；其余键位说明收进舆图页脚（短暂按需）
// ============================================================================
void DrawKeyHints(FUI& Ui)
{
	const float U = Ui.U;
	const float RX = Ui.SW - 24.0f * U;
	const float KeyScale = 0.78f * U;
	const float LblScale = 0.86f * U;
	const float KH = Ui.KeyCapHeight(KeyScale);
	const float RowTop = Ui.SH - 16.0f * U - KH;
	const FString Key = TEXT("M");
	const FString Lbl = TEXT("舆图");
	const float KW = Ui.KeyCapWidth(Key, KeyScale);
	const float LW = static_cast<float>(Ui.Measure(Lbl, LblScale).X);
	const float TotalW = KW + 4.0f * U + LW;
	const float X0 = RX - TotalW;

	Ui.Glow(RX - TotalW * 0.5f + 3.0f * U, RowTop + KH * 0.5f, TotalW + 70.0f * U, 60.0f * U, 0.44f, ColInkDeep);
	Ui.KeyCap(X0, RowTop, Key, ColGoldText, KeyScale, 0.98f);
	Ui.Text(Lbl, X0 + KW + 4.0f * U, RowTop + (KH - Ui.LineHeight(LblScale)) * 0.5f, ColIvory, LblScale, 0, true, 0.97f);
}

// ============================================================================
// 普通 HUD：顶部居中的短讯 Toast（柔和胶囊底，淡入淡出）
// ============================================================================
void DrawToast(FUI& Ui, float ToastY, float Alpha, float ToastAge, const FString& Text)
{
	if (Alpha <= 0.01f || Text.IsEmpty()) return;
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	const float Scale = 1.0f * U;
	const float MaxW = FMath::Min(Ui.SW * 0.50f, 620.0f * U);
	const TArray<FString> Lines = Ui.WrapLines(Text, MaxW, Scale, 3);
	float LW = 0.0f;
	for (const FString& L : Lines) LW = FMath::Max(LW, static_cast<float>(Ui.Measure(L, Scale).X));
	const float Step = Ui.LineHeight(Scale) + 2.0f * U;
	const float TH = static_cast<float>(Lines.Num()) * Step - 2.0f * U;
	const float Y = ToastY + (1.0f - EaseOutCubic(Clamp01(ToastAge / 0.28f))) * 6.0f * U;
	const float PadX = 20.0f * U;
	const float PadY = 9.0f * U;
	const float OrnH = 12.0f * U;
	const float PillW = FMath::Min(LW + PadX * 2.0f, Ui.SW - 32.0f * U);
	const float PillH = TH + PadY * 2.0f + OrnH;
	const float PillX = Cx - PillW * 0.5f;
	const float PillY = Y - PadY - OrnH + 2.0f * U;

	Ui.Glow(Cx, PillY + PillH * 0.5f, PillW * 1.35f, PillH * 2.8f, 0.30f * Alpha, ColInkDeep);
	Ui.Plate(PillX, PillY, PillW, PillH, FMath::Min(18.0f * U, PillH * 0.5f), ColInkDeep, 0.58f * Alpha);

	const float OrnY = Y - 3.5f * U;
	Ui.Line(Cx - 34.0f * U, OrnY, Cx - 9.0f * U, OrnY, ColOutline, 2.4f, 0.28f * Alpha);
	Ui.Line(Cx + 9.0f * U, OrnY, Cx + 34.0f * U, OrnY, ColOutline, 2.4f, 0.28f * Alpha);
	Ui.Line(Cx - 34.0f * U, OrnY, Cx - 9.0f * U, OrnY, ColGold, 1.0f, 0.80f * Alpha);
	Ui.Line(Cx + 9.0f * U, OrnY, Cx + 34.0f * U, OrnY, ColGold, 1.0f, 0.80f * Alpha);
	Ui.Diamond(Cx, OrnY, 2.5f * U, ColGoldBright, 0.85f, 0.95f * Alpha);
	Ui.TextBlock(Lines, Cx, Y, Scale, ColIvory, 2.0f * U, 1, true, Alpha);
}
