// ============================================================================
// 朝歌之路 · HUD 视觉层（私有实现，由 ThreeBodyHUD.cpp 在匿名命名空间内包含）
// 说明：
//  - 仅 C++/Canvas 实现，不新增头文件成员/资产/配置/构建依赖；Live Coding 随 ThreeBodyHUD.cpp 一起热更。
//  - 字体：沿用既有机制，首次使用时从系统字体目录加载真实中文字体（微软雅黑粗/常规，缺失时依次回退等线/黑体/宋体，
//    最终回退引擎内置字体），渲染走 Slate 运行时字形缓存；不新增字体/贴图/图集资产。
//  - 形状：圆饼、柔光、九宫格羽化圆角底均由既有 64x64 形状贴图绘制，HUDNext 不改变形状图集布局/数量。
//  - 信息层级：常驻只保留 地点 · 天象与行路针 · 当前目标 · 生存/行囊 · 行记（对话履迹）· 情境提示
//    （火塘/巨摆/观星/求援/字幕）。区域长文只在抵达时短暂揭示；完整键位表与日志收进舆图（M / Tab）。
//  - HUDNext：低透明羽化墨晕、宽字距短标题、行内键帽、连续字幕过渡、均衡换行、危机边缘氛围。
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

// 版面与动画常量（仅本编译单元可见；不新增全局对象/静态析构，不改 HUD 头文件布局）
constexpr float ToastCrossSeconds = 0.18f;   // 上一条/下一条字幕交叉过渡时长
constexpr float ToastInSeconds = 0.24f;      // 字幕淡入时长
constexpr float HudSideMargin = 24.0f;       // 左右安全边距（×U）
constexpr float HudTopMargin = 16.0f;        // 顶部安全边距（×U）
constexpr float HudBottomMargin = 14.0f;     // 底部安全边距（×U）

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

	/** 逐字测量的宽字距短标题（电影感眉题/页题；只在少量标题上使用）。 */
	FVector2D MeasureTracked(const FString& T, float Scale, float Tracking) const
	{
		if (!Hud || !Font || T.IsEmpty()) return FVector2D::ZeroVector;
		float W = 0.0f;
		float H = 0.0f;
		for (int32 I = 0; I < T.Len(); ++I)
		{
			FString One;
			One.AppendChar(T[I]);
			float CW = 0.0f;
			float CH = 0.0f;
			Hud->GetTextSize(One, CW, CH, Font, Scale);
			W += CW;
			H = FMath::Max(H, CH);
			if (I + 1 < T.Len()) W += Tracking;
		}
		return FVector2D(W, H);
	}

	/** 按字距逐字排标题；Align：0 左，1 居中，2 右。返回总宽。 */
	float DrawTracked(const FString& T, float X, float Y, const FLinearColor& C, float Scale, float Tracking,
		int32 Align = 0, bool bShadow = true, float Alpha = 1.0f, bool bBold = false) const
	{
		if (!CanDraw(Alpha) || T.IsEmpty()) return 0.0f;
		UFont* UseFont = (bBold && FontBold) ? FontBold : Font;
		if (!UseFont || !Canvas) return 0.0f;
		float Total = 0.0f;
		for (int32 I = 0; I < T.Len(); ++I)
		{
			FString One;
			One.AppendChar(T[I]);
			float CW = 0.0f;
			float CH = 0.0f;
			Hud->GetTextSize(One, CW, CH, UseFont, Scale);
			Total += CW;
			if (I + 1 < T.Len()) Total += Tracking;
		}
		float CurX = X;
		if (Align == 1) CurX -= Total * 0.5f;
		else if (Align == 2) CurX -= Total;
		const FLinearColor Edge = Mul(ColOutline, 0.94f * Alpha);
		const FVector2D ShadowOffset(0.0f, FMath::Max(1.0f, 1.1f * U));
		for (int32 I = 0; I < T.Len(); ++I)
		{
			FString One;
			One.AppendChar(T[I]);
			float CW = 0.0f;
			float CH = 0.0f;
			Hud->GetTextSize(One, CW, CH, UseFont, Scale);
			Canvas->K2_DrawText(UseFont, One, FVector2D(CurX, Y), FVector2D(Scale, Scale), Mul(C, Alpha),
				0.0f, Edge, ShadowOffset, false, false, bShadow, Edge);
			CurX += CW + Tracking;
		}
		return Total;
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
// 通用排版辅助：细线、低干扰羽化底、行内键帽、进度解析、导航目标选择
// ============================================================================
void DrawHairline(const FUI& Ui, float X1, float Y1, float X2, float Y2, const FLinearColor& C, float Alpha)
{
	if (!Ui.CanDraw(Alpha)) return;
	Ui.Line(X1, Y1, X2, Y2, ColOutline, 2.5f, 0.26f * Alpha);
	Ui.Line(X1, Y1, X2, Y2, C, 0.9f, 0.84f * Alpha);
}

/** 低干扰局部暗底：外圈椭圆墨晕 + 九宫格羽化圆角底；不遮挡人物，只托住文字可读性。 */
void DrawHudScrim(const FUI& Ui, float X, float Y, float W, float H, float Corner, float Alpha)
{
	if (!Ui.CanDraw(Alpha) || W <= 0.0f || H <= 0.0f) return;
	Ui.Glow(X + W * 0.5f, Y + H * 0.5f, W * 1.32f, H * 2.15f, 0.26f * Alpha, ColInkDeep);
	Ui.Plate(X, Y, W, H, Corner, ColInkDeep, 0.42f * Alpha);
}

float HudLeftColumnW(float SW, float U)
{
	return FMath::Clamp(SW * 0.33f, 304.0f * U, 392.0f * U);
}

/** 右下常驻键位（M 舆图 · H 隐界）的总宽；键位绘制与字幕安全区共用。 */
float HudKeyHintsWidth(const FUI& Ui)
{
	const float U = Ui.U;
	const float K1W = Ui.KeyCapWidth(TEXT("M"), 0.76f * U);
	const float L1W = static_cast<float>(Ui.Measure(TEXT("舆图"), 0.84f * U).X);
	const float K2W = Ui.KeyCapWidth(TEXT("H"), 0.70f * U);
	const float L2W = static_cast<float>(Ui.Measure(TEXT("隐界"), 0.76f * U).X);
	return K1W + 4.0f * U + L1W + 12.0f * U + K2W + 4.0f * U + L2W;
}

// ---- 行内键帽：把提示中的 E / C / V / R / M / T / H 排成圆角键帽，避免重复“（E）”与误标 E ----
struct FRichRun
{
	FString Text;
	bool bKey = false;
};

bool IsInlineKeyChar(TCHAR C)
{
	return C == TEXT('E') || C == TEXT('C') || C == TEXT('V') || C == TEXT('R')
		|| C == TEXT('M') || C == TEXT('T') || C == TEXT('H');
}

bool IsAsciiAlpha(TCHAR C)
{
	return (C >= TEXT('A') && C <= TEXT('Z')) || (C >= TEXT('a') && C <= TEXT('z'));
}

void TrimRunLeft(FString& S)
{
	int32 A = 0;
	while (A < S.Len() && (S[A] == TEXT(' ') || S[A] == TEXT('\t'))) ++A;
	if (A > 0) S.RightChopInline(A);
}

void TrimRunRight(FString& S)
{
	int32 B = S.Len();
	while (B > 0 && (S[B - 1] == TEXT(' ') || S[B - 1] == TEXT('\t'))) --B;
	if (B < S.Len()) S.LeftChopInline(S.Len() - B);
}

/**
 * 规范化交互提示并拆成“正文 / 键帽”交替片段：
 *  - 去掉末尾重复的“（E）/（E）”，在行尾补一个行内 [E] 键帽；
 *  - 句中独立的 E/C/V/R/M/T/H 字母（如“按 C 俯身，再按 E 进入”“按 V 返回角色”）改为键帽；
 *  - 键帽两侧的空格收起，由固定 4U 间距接管。
 */
void BuildPromptRuns(const FString& In, TArray<FRichRun>& Out)
{
	Out.Reset();
	FString S = TrimSpaces(In);
	bool bTrailingE = false;
	if (S.EndsWith(FString(TEXT("（E）"))) || S.EndsWith(FString(TEXT("(E)"))))
	{
		S.LeftChopInline(3);
		S = TrimSpaces(S);
		bTrailingE = true;
	}

	FString Buf;
	auto FlushBuf = [&]()
	{
		if (!Buf.IsEmpty())
		{
			FRichRun R;
			R.Text = Buf;
			R.bKey = false;
			Out.Add(MoveTemp(R));
			Buf.Reset();
		}
	};

	for (int32 I = 0; I < S.Len(); ++I)
	{
		const TCHAR Ch = S[I];
		const TCHAR Prev = I > 0 ? S[I - 1] : TEXT(' ');
		const TCHAR Next = I + 1 < S.Len() ? S[I + 1] : TEXT(' ');
		if (IsInlineKeyChar(Ch) && !IsAsciiAlpha(Prev) && !IsAsciiAlpha(Next))
		{
			FlushBuf();
			FRichRun K;
			K.Text.AppendChar(Ch);
			K.bKey = true;
			Out.Add(MoveTemp(K));
		}
		else
		{
			Buf.AppendChar(Ch);
		}
	}
	FlushBuf();

	if (bTrailingE)
	{
		const bool bAlreadyEndsWithE = Out.Num() > 0 && Out.Last().bKey && Out.Last().Text == TEXT("E");
		if (!bAlreadyEndsWithE)
		{
			FRichRun K;
			K.Text = TEXT("E");
			K.bKey = true;
			Out.Add(MoveTemp(K));
		}
	}

	for (int32 I = 0; I < Out.Num(); ++I)
	{
		if (Out[I].bKey) continue;
		if (I > 0 && Out[I - 1].bKey) TrimRunLeft(Out[I].Text);
		if (I + 1 < Out.Num() && Out[I + 1].bKey) TrimRunRight(Out[I].Text);
	}
	Out.RemoveAll([](const FRichRun& R) { return !R.bKey && R.Text.IsEmpty(); });
}

float MeasureRichRuns(const FUI& Ui, const TArray<FRichRun>& Runs, float Scale, float KeyScale)
{
	float W = 0.0f;
	bool bAny = false;
	bool bPrevKey = false;
	const float Gap = 4.0f * Ui.U;
	for (const FRichRun& R : Runs)
	{
		if (bAny && (R.bKey || bPrevKey)) W += Gap;
		if (R.bKey) W += Ui.KeyCapWidth(R.Text, KeyScale);
		else W += static_cast<float>(Ui.Measure(R.Text, Scale).X);
		bAny = true;
		bPrevKey = R.bKey;
	}
	return W;
}

/** 按行内键帽排一行；Align：0 左，1 居中，2 右。返回总宽。 */
float DrawRichRuns(const FUI& Ui, const TArray<FRichRun>& Runs, float X, float Y, float Scale, float KeyScale,
	const FLinearColor& TextC, const FLinearColor& EKeyC, const FLinearColor& OtherKeyC, float Alpha, int32 Align = 0)
{
	const float Total = MeasureRichRuns(Ui, Runs, Scale, KeyScale);
	float CurX = X;
	if (Align == 1) CurX = X - Total * 0.5f;
	else if (Align == 2) CurX = X - Total;
	const float LH = Ui.LineHeight(Scale);
	const float KH = Ui.KeyCapHeight(KeyScale);
	const float Gap = 4.0f * Ui.U;
	bool bAny = false;
	bool bPrevKey = false;
	for (const FRichRun& R : Runs)
	{
		if (bAny && (R.bKey || bPrevKey)) CurX += Gap;
		if (R.bKey)
		{
			const FLinearColor KC = R.Text == TEXT("E") ? EKeyC : OtherKeyC;
			const float KW = Ui.KeyCap(CurX, Y + (LH - KH) * 0.5f + 0.4f * Ui.U, R.Text, KC, KeyScale, Alpha);
			CurX += KW;
		}
		else
		{
			Ui.Text(R.Text, CurX, Y, TextC, Scale, 0, true, Alpha);
			CurX += static_cast<float>(Ui.Measure(R.Text, Scale).X);
		}
		bAny = true;
		bPrevKey = R.bKey;
	}
	return Total;
}

/** 从目标文案中提取（n/m）进度（兼容“（0/3，E）”这类带后缀写法）；m 限制在 2-10。 */
bool ExtractObjectiveProgress(const FString& S, int32& OutN, int32& OutM)
{
	bool bFound = false;
	for (int32 I = 0; I < S.Len(); ++I)
	{
		if (S[I] != TEXT('（') && S[I] != TEXT('(')) continue;
		int32 J = I + 1;
		int32 N = 0;
		int32 Digits = 0;
		while (J < S.Len() && S[J] >= TEXT('0') && S[J] <= TEXT('9') && Digits < 4)
		{
			N = N * 10 + static_cast<int32>(S[J] - TEXT('0'));
			++J;
			++Digits;
		}
		if (Digits == 0 || J >= S.Len() || S[J] != TEXT('/')) continue;
		++J;
		int32 M = 0;
		int32 Digits2 = 0;
		while (J < S.Len() && S[J] >= TEXT('0') && S[J] <= TEXT('9') && Digits2 < 4)
		{
			M = M * 10 + static_cast<int32>(S[J] - TEXT('0'));
			++J;
			++Digits2;
		}
		if (Digits2 == 0) continue;
		// 数字之后同一对括号内允许出现逗号/空格/键位说明，直到右括号
		int32 K = J;
		bool bClosed = false;
		while (K < S.Len() && K - J <= 8)
		{
			if (S[K] == TEXT('）') || S[K] == TEXT(')')) { bClosed = true; break; }
			if (S[K] == TEXT('（') || S[K] == TEXT('(')) break;
			++K;
		}
		if (bClosed && M >= 2 && M <= 10 && N >= 0 && N <= M)
		{
			OutN = N;
			OutM = M;
			bFound = true;
		}
	}
	return bFound;
}

/** 按地标顺序找下一处未访地标；全部已访时返回 -1。 */
int32 NextRegionByOrder(const AThreeBodyGameMode* GM)
{
	using namespace ThreeBodyWorldData;
	if (!GM) return -1;
	const int32 Vis = GM->GetVisitedMask();
	const int32 Cur = GM->GetCurrentRegion();
	if (Cur >= 0)
	{
		for (int32 Step = 1; Step <= NumRegions; ++Step)
		{
			const int32 I = (Cur + Step) % NumRegions;
			if ((Vis & (1 << I)) == 0) return I;
		}
		return -1;
	}
	for (int32 I = 0; I < NumRegions; ++I)
	{
		if ((Vis & (1 << I)) == 0) return I;
	}
	return -1;
}

int32 PickWaypointRegion(const AThreeBodyGameMode* GM, const FVector& HeroLocCm)
{
	using namespace ThreeBodyWorldData;
	if (!GM) return -1;
	if (GM->GetCurrentRegion() >= 0) return NextRegionByOrder(GM);
	const int32 Vis = GM->GetVisitedMask();
	const float Hx = static_cast<float>(HeroLocCm.X * 0.01);
	const float Hy = static_cast<float>(HeroLocCm.Y * 0.01);
	int32 Best = -1;
	float BestD2 = 1.0e18f;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		if ((Vis & (1 << I)) != 0) continue;
		const float Dx = Regions[I].X - Hx;
		const float Dy = Regions[I].Z - Hy;
		const float D2 = Dx * Dx + Dy * Dy;
		if (D2 < BestD2) { BestD2 = D2; Best = I; }
	}
	return Best;
}

// ============================================================================
// 普通 HUD：正上日晷天象（保留十三刻度与晷针母题，精简底托并返回底边 Y）
// ============================================================================
float DrawSundial(FUI& Ui, const AThreeBodyGameMode* GM, const AThreeBodyCharacter* Hero)
{
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	const float Top = 13.0f * U;
	const float R = 20.0f * U;
	const float Cy = Top + R;
	const EThreeBodySky Sky = GM->GetSky();
	const FLinearColor SkyC = SkyTone(Sky);

	Ui.Glow(Cx, Top + 21.0f * U, R * 6.4f, 76.0f * U, 0.30f, ColInkDeep);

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
	// 晷盘基线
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

	// 天象名（细软底托 + 天象色短下划线）
	const float LabelScale = 0.94f * U;
	const FString Label = FString::Printf(TEXT("天象 · %s"), *GM->GetSkyLabel());
	const float LW = static_cast<float>(Ui.MeasureBold(Label, LabelScale).X);
	const float LH = Ui.LineHeight(LabelScale);
	const float LY = Cy + 10.5f * U;
	const float IconW = 13.0f * U;
	const float PillW = LW + IconW + 20.0f * U;
	const float PillX = Cx - PillW * 0.5f;
	Ui.Pill(PillX, LY - 3.5f * U, PillW, LH + 7.0f * U, 11.0f * U, ColInkDeep, 0.38f);
	const float IconCx = PillX + 10.0f * U + 4.8f * U;
	const float IconCy = LY + LH * 0.5f;
	if (Sky == EThreeBodySky::Night) IconCrescent(Ui, IconCx, IconCy, 5.0f * U, SkyC, 0.96f);
	else IconSun(Ui, IconCx, IconCy, 5.0f * U, SkyC, 0.96f);
	Ui.TextBold(Label, PillX + 10.0f * U + IconW, LY, ColIvory, LabelScale, 0, true, 0.98f);
	Ui.Line(Cx - LW * 0.28f, LY + LH + 3.4f * U, Cx + LW * 0.28f, LY + LH + 3.4f * U, SkyC, 0.9f, 0.46f);
	float Bottom = LY + LH + 4.5f * U;

	// 飞行观景状态：行内键帽 V
	if (Hero->IsFlying())
	{
		const float FS = 0.84f * U;
		const float KS = 0.78f * U;
		TArray<FRichRun> Runs;
		BuildPromptRuns(TEXT("飞行观景 · 按 V 落地"), Runs);
		const float FY = Bottom + 3.0f * U;
		const float FW = MeasureRichRuns(Ui, Runs, FS, KS);
		const float FH = Ui.LineHeight(FS);
		Ui.Pill(Cx - (FW + 22.0f * U) * 0.5f, FY - 2.5f * U, FW + 22.0f * U, FH + 5.0f * U, 10.0f * U, ColInkDeep, 0.38f);
		DrawRichRuns(Ui, Runs, Cx, FY, FS, KS, ColCyan, ColCyan, ColCyan, 0.98f, 1);
		Bottom = FY + FH + 3.5f * U;
	}
	return Bottom;
}

// ============================================================================
// 普通 HUD：探索导航 · 行路针（日晷下方的极简罗盘针 + 下一处地标与距离）
// ============================================================================
void DrawWayfinder(FUI& Ui, const AThreeBodyGameMode* GM, const AThreeBodyCharacter* Hero, const AThreeBodyPlayerController* PC, float TopY)
{
	using namespace ThreeBodyWorldData;
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	const int32 Target = PickWaypointRegion(GM, Hero->GetActorLocation());
	if (Target < 0)
	{
		const float S = 0.82f * U;
		Ui.Text(TEXT("八处已访 · 自由探索"), Cx, TopY + 1.0f * U, ColGoldText, S, 1, true, 0.86f);
		return;
	}

	const FVector Loc = Hero->GetActorLocation();
	const float Hx = static_cast<float>(Loc.X * 0.01);
	const float Hy = static_cast<float>(Loc.Y * 0.01);
	const float Dx = Regions[Target].X - Hx;
	const float Dy = Regions[Target].Z - Hy;
	const float DistM = FMath::Sqrt(Dx * Dx + Dy * Dy);
	const float TargetYaw = FMath::RadiansToDegrees(FMath::Atan2(Dy, Dx));
	const float CamYaw = PC ? PC->GetControlRotation().Yaw : TargetYaw;
	const float Rel = FMath::FindDeltaAngleDegrees(CamYaw, TargetYaw); // 正 = 目标在镜头右侧

	const float HalfW = 98.0f * U;
	const float BaseY = TopY + 9.0f * U;
	const float K = 0.92f;

	// 刻度轨：三段羽化基线 + 刻度
	Ui.Line(Cx - HalfW, BaseY, Cx + HalfW, BaseY, ColOutline, 2.6f, 0.24f * K);
	Ui.Line(Cx - HalfW, BaseY, Cx - HalfW * 0.36f, BaseY, ColGold, 0.85f, 0.36f * K);
	Ui.Line(Cx - HalfW * 0.36f, BaseY, Cx + HalfW * 0.36f, BaseY, ColGoldBright, 0.95f, 0.62f * K);
	Ui.Line(Cx + HalfW * 0.36f, BaseY, Cx + HalfW, BaseY, ColGold, 0.85f, 0.36f * K);
	const float TickAngles[5] = { -60.0f, -30.0f, 0.0f, 30.0f, 60.0f };
	for (int32 I = 0; I < 5; ++I)
	{
		const float TX = Cx + (TickAngles[I] / 72.0f) * HalfW;
		const bool bCenter = I == 2;
		const float TH = bCenter ? 4.2f * U : 2.6f * U;
		Ui.Line(TX, BaseY - TH * 0.5f, TX, BaseY + TH * 0.5f, bCenter ? ColGoldBright : ColGold, 0.8f, bCenter ? 0.64f : 0.44f);
	}

	// 超出轨道的目标在端点亮起折角箭头
	auto DrawTurnArrow = [&](float Ax, bool bRight)
	{
		const float S = bRight ? 1.0f : -1.0f;
		const float Wd = 3.6f * U;
		const float Hd = 3.4f * U;
		Ui.Line(Ax - S * Wd, BaseY - Hd, Ax + S * 1.0f * U, BaseY, ColGoldBright, 1.1f, 0.82f);
		Ui.Line(Ax - S * Wd, BaseY + Hd, Ax + S * 1.0f * U, BaseY, ColGoldBright, 1.1f, 0.82f);
	};
	if (Rel > 72.0f) DrawTurnArrow(Cx + HalfW + 6.5f * U, true);
	else if (Rel < -72.0f) DrawTurnArrow(Cx - HalfW - 6.5f * U, false);

	// 指针：角度线性映射到 ±72° 的轨道上滑动；越界钉在端点
	const float Clamped = FMath::Clamp(Rel / 72.0f, -1.0f, 1.0f);
	const float Nx = Cx + Clamped * HalfW;
	const float Ahead = 1.0f - Clamp01(FMath::Abs(Rel) / 72.0f);
	const float NearPulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 3.6f);
	Ui.Glow(Nx, BaseY, 24.0f * U, 24.0f * U, 0.22f + 0.18f * Ahead, ColGoldBright);
	Ui.Disc(Nx, BaseY, 3.6f * U, ColInkDeep, 0.86f);
	Ui.Disc(Nx, BaseY, 2.2f * U, ColGoldBright, 0.98f);
	Ui.Line(Nx, BaseY, Nx, BaseY + 4.6f * U, ColGoldBright, 1.0f, 0.86f);
	if (Ahead > 0.82f) Ui.Ring(Nx, BaseY, 6.2f * U, ColGoldBright, 0.9f, (0.45f + 0.35f * NearPulse) * Ahead, 14);

	// 文本：下一处 · B 枯树火场  214 m
	const FString P1 = TEXT("下一处 · ");
	const FString P2 = FString::Printf(TEXT("%s %s"), *LetterOf(Regions[Target].Id), Regions[Target].Name);
	const FString P3 = FString::Printf(TEXT("  %.0f m"), DistM);
	const float S1 = 0.80f * U;
	const float S2 = 0.88f * U;
	const float S3 = 0.82f * U;
	const float W1 = static_cast<float>(Ui.Measure(P1, S1).X);
	const float W2 = static_cast<float>(Ui.MeasureBold(P2, S2).X);
	const float W3 = static_cast<float>(Ui.Measure(P3, S3).X);
	const float MaxW = FMath::Min(Ui.SW * 0.34f, 420.0f * U);
	float Fit = 1.0f;
	if (W1 + W2 + W3 > MaxW) Fit = FMath::Max(0.72f, MaxW / FMath::Max(1.0f, W1 + W2 + W3));
	const float TX = Cx - (W1 + W2 + W3) * Fit * 0.5f;
	const float TY = BaseY + 8.0f * U;
	Ui.Text(P1, TX, TY + (Ui.LineHeight(S2 * Fit) - Ui.LineHeight(S1 * Fit)) * 0.5f, ColGoldText, S1 * Fit, 0, true, 0.88f);
	Ui.TextBold(P2, TX + W1 * Fit, TY, ColIvory, S2 * Fit, 0, true, 0.98f);
	Ui.Text(P3, TX + (W1 + W2) * Fit, TY + (Ui.LineHeight(S2 * Fit) - Ui.LineHeight(S3 * Fit)) * 0.5f, ColCyan, S3 * Fit, 0, true, 0.94f);
}

// ============================================================================
// 普通 HUD：左上地点（紧凑条 + 抵达揭示卡）。
// 返回左上信息块底边 Y，用于让火塘面板顺延并在揭示卡淡出时平滑回缩。
// ============================================================================
float DrawRegionIdentity(FUI& Ui, const AThreeBodyGameMode* GM, float BannerAlpha, float BannerAge)
{
	using namespace ThreeBodyWorldData;
	const float U = Ui.U;
	const float X = HudSideMargin * U;
	const float Y = HudTopMargin * U;
	const int32 Reg = GM->GetCurrentRegion();
	const int32 Visited = GM->GetVisitedMask();
	int32 VisitedCount = 0;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		if ((Visited & (1 << I)) != 0) ++VisitedCount;
	}
	const bool bFollow = GM->IsCompanionsFollowing();
	const float MaxColW = HudLeftColumnW(Ui.SW, U);

	// ---- 紧凑常驻：竖金线 + 圆徽 + 地名 + 精简元信息 ----
	const float MR = 14.5f * U;
	const float Cx = X + MR + 4.0f * U;
	const float Cy = Y + MR + 2.0f * U;
	const float TX = X + MR * 2.0f + 14.0f * U;
	const FString Name = Reg >= 0 ? FString(Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Name) : FString(TEXT("朝歌荒原"));
	const float NameScale0 = 1.24f * U;
	const float NameFit = Ui.FitScaleBold(Name, NameScale0, FMath::Min(MaxColW - (TX - X) - 4.0f * U, 250.0f * U), 0.86f * U);
	const float NameY = Y + 1.0f * U;
	const float NameH = Ui.LineHeight(NameFit);
	FString Meta = Reg >= 0
		? FString::Printf(TEXT("已访 %d/%d · 海拔 +%.0f m"), VisitedCount, NumRegions, Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Elev)
		: FString(TEXT("沿金线土路前往下一处地标"));
	if (bFollow) Meta += TEXT(" · 同伴同行");
	const float MetaScale = 0.80f * U;
	const float MetaFit = Ui.FitScale(Meta, MetaScale, FMath::Min(MaxColW - (TX - X) - 2.0f * U, 270.0f * U), 0.68f * U);
	const float MetaY = NameY + NameH + 0.5f * U;
	const float CompactBottom = FMath::Max(Cy + MR, MetaY + Ui.LineHeight(MetaFit)) + 2.0f * U;

	const float CompactA = (Reg >= 0) ? (1.0f - Clamp01(BannerAlpha * 1.45f)) : 1.0f;
	if (CompactA > 0.004f)
	{
		const float NameW = static_cast<float>(Ui.MeasureBold(Name, NameFit).X);
		const float MetaW = static_cast<float>(Ui.Measure(Meta, MetaFit).X);
		const float PlateX = X - 10.0f * U;
		const float PlateY = Y - 5.0f * U;
		const float PlateW = (TX - PlateX) + FMath::Max(FMath::Max(NameW, MetaW), MR * 2.0f) + 12.0f * U;
		const float PlateH = (CompactBottom + 3.0f * U) - PlateY;
		DrawHudScrim(Ui, PlateX, PlateY, PlateW, PlateH, 16.0f * U, CompactA * 0.92f);

		// 左侧细金线
		Ui.Line(X - 3.0f * U, Cy - MR - 1.0f * U, X - 3.0f * U, Cy + MR + 1.0f * U, ColGold, 1.25f, 0.72f * CompactA);
		const float Breathe = 0.5f + 0.5f * FMath::Sin(Ui.Time * 1.7f);
		Ui.Disc(Cx, Cy, MR, ColInkDeep, 0.72f * CompactA);
		if (Reg >= 0)
		{
			Ui.Ring(Cx, Cy, MR, ColGold, 1.3f, 0.96f * CompactA, 26);
			Ui.Arc(Cx, Cy, MR + 3.0f * U, Deg(204.0f), Deg(248.0f), ColCyan, 1.0f, (0.5f + 0.3f * Breathe) * CompactA, 8);
			const float LetS = 1.0f * U;
			Ui.TextBold(LetterOf(Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Id), Cx, Cy - Ui.LineHeight(LetS) * 0.5f + 0.5f * U, ColGoldBright, LetS, 1, true, 0.99f * CompactA);
		}
		else
		{
			Ui.Ring(Cx, Cy, MR, ColGold, 1.1f, 0.82f * CompactA, 20);
			IconStar4(Ui, Cx, Cy, 5.8f * U, ColGoldBright, 0.95f * CompactA);
		}
		Ui.TextBold(Name, TX, NameY, ColIvory, NameFit, 0, true, CompactA);
		Ui.Text(Meta, TX, MetaY, ColIvoryDim, MetaFit, 0, true, 0.94f * CompactA);
	}

	// ---- 抵达揭示卡（约 4.5 秒；分层入场 → 淡出回落紧凑块）----
	float BannerBottom = CompactBottom;
	if (Reg >= 0 && BannerAlpha > 0.004f)
	{
		const FRegionDef& R = Regions[FMath::Clamp(Reg, 0, NumRegions - 1)];
		const float W = MaxColW;
		const float In = EaseOutCubic(Clamp01(BannerAge / 0.42f));
		const float BX = X - (1.0f - In) * 8.0f * U;
		const float PadX = 15.0f * U;
		const float EyebrowScale = 0.80f * U;
		const float EyebrowY = Y + 11.0f * U;
		const float EyebrowLH = Ui.LineHeight(EyebrowScale);
		const float MainTop = EyebrowY + EyebrowLH + 5.0f * U;
		const float TitleScale0 = 1.78f * U;
		const float SubScale = 0.92f * U;
		const float DescScale = 0.88f * U;
		const float MetaScaleB = 0.80f * U;
		const float MedR = 21.0f * U;
		const float NameH2 = Ui.LineHeight(TitleScale0);
		const float SubH = Ui.LineHeight(SubScale);
		const float MainH = FMath::Max(MedR * 2.0f, NameH2 + SubH - 2.0f * U);
		const float DescY = MainTop + MainH + 7.0f * U;
		const TArray<FString> DescLines = Ui.WrapLines(FString(R.Desc), W - PadX * 2.0f, DescScale, 2);
		const float DescStep = Ui.LineHeight(DescScale) + 1.8f * U;
		const float DescBottom = DescY + static_cast<float>(DescLines.Num()) * DescStep - 1.8f * U;
		const float MetaY2 = DescBottom + 6.0f * U;
		const float MetaLH = Ui.LineHeight(MetaScaleB);
		const float MetaLineY = MetaY2 + MetaLH * 0.5f;
		const float CardH = (MetaY2 + MetaLH + 11.0f * U) - Y;
		BannerBottom = Y + CardH + 2.0f * U;

		DrawHudScrim(Ui, BX - 6.0f * U, Y - 3.0f * U, W + 12.0f * U, CardH + 9.0f * U, 16.0f * U, BannerAlpha * 0.96f);
		Ui.Line(X - 10.0f * U, Y + 3.0f * U, X - 10.0f * U, Y + CardH - 1.0f * U, ColGold, 1.35f, 0.72f * BannerAlpha);

		// 分层入场：眉题 → 标题 → 描述 → 元信息
		const float E1 = EaseOutCubic(Clamp01((BannerAge - 0.04f) / 0.34f));
		const float E2 = EaseOutCubic(Clamp01((BannerAge - 0.12f) / 0.38f));
		const float E4 = EaseOutCubic(Clamp01((BannerAge - 0.32f) / 0.42f));

		// 眉题 + 细金线
		const FString Eyebrow = FString::Printf(TEXT("朝歌之路 · 地标 %d / %d"), Reg + 1, NumRegions);
		const float EyebrowW = static_cast<float>(Ui.MeasureBold(Eyebrow, EyebrowScale).X);
		Ui.TextBold(Eyebrow, BX + PadX, EyebrowY + (1.0f - E1) * 3.0f * U, ColGoldText, EyebrowScale, 0, true, BannerAlpha * 0.95f * E1);
		const float LineX0 = BX + PadX + EyebrowW + 10.0f * U;
		const float LineX1 = BX + W - PadX;
		if (LineX1 > LineX0 + 12.0f * U)
		{
			Ui.Line(LineX0, EyebrowY + EyebrowLH * 0.52f, LineX1, EyebrowY + EyebrowLH * 0.52f, ColOutline, 2.4f, 0.24f * BannerAlpha);
			Ui.Line(LineX0, EyebrowY + EyebrowLH * 0.52f, LineX1, EyebrowY + EyebrowLH * 0.52f, ColGold, 0.85f, 0.52f * BannerAlpha);
		}

		// 大圆徽 + 地名/副题
		const float MedCx = BX + PadX + MedR;
		const float MedCy = MainTop + MainH * 0.5f;
		const float Breathe = 0.5f + 0.5f * FMath::Sin(Ui.Time * 1.8f);
		Ui.Glow(MedCx, MedCy, MedR * 4.2f, MedR * 4.2f, 0.22f * BannerAlpha * E2, ColCyanDeep);
		Ui.Disc(MedCx, MedCy, MedR, ColInkDeep, 0.60f * BannerAlpha * E2);
		Ui.Ring(MedCx, MedCy, MedR, ColGold, 1.45f, 0.96f * BannerAlpha * E2, 28);
		Ui.Arc(MedCx, MedCy, MedR + 3.4f * U, Deg(202.0f), Deg(250.0f), ColCyan, 1.05f, (0.55f + 0.3f * Breathe) * BannerAlpha * E2, 10);
		Ui.Arc(MedCx, MedCy, MedR - 4.2f * U, PI + Deg(30.0f), 2.0f * PI - Deg(30.0f), ColPatina, 0.85f, 0.52f * BannerAlpha * E2, 14);
		const float LetScale = 1.70f * U;
		Ui.TextBold(LetterOf(R.Id), MedCx, MedCy - Ui.LineHeight(LetScale) * 0.5f + 0.5f * U, ColGoldBright, LetScale, 1, true, 0.99f * BannerAlpha * E2);

		const float TX2 = MedCx + MedR + 12.0f * U;
		const float MaxTW = BX + W - PadX - TX2;
		const float TitleScale = Ui.FitScaleBold(FString(R.Name), TitleScale0, MaxTW, 1.12f * U);
		Ui.TextBold(FString(R.Name), TX2, MainTop - 1.0f * U + (1.0f - E2) * 5.0f * U, ColIvory, TitleScale, 0, true, 0.99f * BannerAlpha * E2);
		const float SubY = MainTop + NameH2 - 3.0f * U + (1.0f - E2) * 5.0f * U;
		const float SubFit = Ui.FitScale(FString(R.Sub), SubScale, MaxTW, 0.76f * U);
		Ui.Text(FString(R.Sub), TX2, SubY, ColCyan, SubFit, 0, true, 0.97f * BannerAlpha * E2);

		// 描述（最多两行，逐行错峰淡入）
		for (int32 I = 0; I < DescLines.Num(); ++I)
		{
			const float LE = EaseOutCubic(Clamp01((BannerAge - 0.22f - static_cast<float>(I) * 0.06f) / 0.36f));
			Ui.Text(DescLines[I], BX + PadX, DescY + static_cast<float>(I) * DescStep + (1.0f - LE) * 4.0f * U, ColIvoryDim, DescScale, 0, true, 0.96f * BannerAlpha * LE);
		}

		// 元信息
		const float EM = BannerAlpha * E4;
		Ui.Line(BX + PadX, MetaLineY, BX + PadX + 26.0f * U, MetaLineY, ColGoldBright, 1.1f, 0.82f * EM);
		Ui.Diamond(BX + PadX - 0.5f * U, MetaLineY, 1.8f * U, ColGoldBright, 0.75f, 0.88f * EM);
		FString BannerMeta = FString::Printf(TEXT("海拔 +%.0f m · 已访 %d / %d"), R.Elev, VisitedCount, NumRegions);
		if (bFollow) BannerMeta += TEXT(" · 同伴同行");
		const float BannerMetaS = Ui.FitScale(BannerMeta, MetaScaleB, W - PadX * 2.0f - 32.0f * U, 0.66f * U);
		Ui.Text(BannerMeta, BX + PadX + 32.0f * U, MetaY2, ColGoldText, BannerMetaS, 0, true, 0.96f * EM);
	}

	return FMath::Lerp(CompactBottom, BannerBottom, Reg >= 0 ? Clamp01(BannerAlpha) : 0.0f);
}

// ============================================================================
// 普通 HUD：右上当前目标（宽字距标题 + 地点标签 + 行动句 + 进度格；更新脉冲）
// ============================================================================
void DrawObjective(FUI& Ui, const AThreeBodyGameMode* GM, float ObjPulse)
{
	const float U = Ui.U;
	const float RX = Ui.SW - HudSideMargin * U;
	const float Top = HudTopMargin * U;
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

	int32 ProgN = 0;
	int32 ProgM = 0;
	const bool bHasProg = ExtractObjectiveProgress(Full, ProgN, ProgM);

	const float HeadScale = 0.80f * U;
	const float HeadTrack = 1.8f * U;
	const float HeadH = Ui.LineHeight(HeadScale);
	const float TagScale0 = 1.06f * U;
	const float BodyScale = 1.0f * U;
	const float BodyGap = 2.4f * U;

	float CurY = Top;
	const float HeadY = CurY;
	CurY += HeadH + 2.5f * U;

	float TagY = -1.0f;
	float TagScale = TagScale0;
	FVector2D TagSz = FVector2D::ZeroVector;
	if (!Tag.IsEmpty())
	{
		TagY = CurY;
		TagScale = Ui.FitScaleBold(Tag, TagScale0, CW - 14.0f * U, 0.82f * U);
		TagSz = Ui.MeasureBold(Tag, TagScale);
		CurY += static_cast<float>(TagSz.Y) + 1.5f * U;
	}

	const TArray<FString> BodyLines = Ui.WrapLines(Body, CW, BodyScale, 3);
	const float BodyY = CurY;
	const float BodyStep = Ui.LineHeight(BodyScale) + BodyGap;
	const float BodyH = static_cast<float>(BodyLines.Num()) * BodyStep - BodyGap;
	CurY = BodyY + BodyH;

	float PipsY = -1.0f;
	if (bHasProg)
	{
		PipsY = CurY + 5.5f * U;
		CurY = PipsY + 3.2f * U;
	}

	float EndY = -1.0f;
	float EndScale = 0.80f * U;
	const FString EndText = TEXT("长夜纪事 · 第 137 号文明 · 四十八年");
	if (GM->IsEndingSeen())
	{
		EndY = CurY + 7.0f * U;
		EndScale = Ui.FitScale(EndText, 0.80f * U, CW - 28.0f * U, 0.66f * U);
		CurY = EndY + Ui.LineHeight(EndScale);
	}
	const float ContentBottom = CurY;

	// 柔化暗底（外圈墨晕 + 低透明羽化底），更新时略提亮
	const float PlateX = X - 6.0f * U;
	const float PlateY = Top - 3.0f * U;
	const float PlateW = W + 12.0f * U;
	const float PlateH = (ContentBottom + 12.0f * U) - PlateY;
	DrawHudScrim(Ui, PlateX, PlateY, PlateW, PlateH, 16.0f * U, 0.92f + 0.08f * Pulse);
	Ui.Line(PlateX + 6.0f * U, PlateY + 1.0f * U, PlateX + PlateW - 8.0f * U, PlateY + 1.0f * U, ColGold, 0.85f, 0.34f + 0.36f * Pulse);

	// 标题行：宽字距“当前目标” + 细金线 + 菱形
	const FString HeadText = TEXT("当前目标");
	const float HeadW = static_cast<float>(Ui.MeasureTracked(HeadText, HeadScale, HeadTrack).X);
	Ui.DrawTracked(HeadText, RX - PadX, HeadY, ColGoldText, HeadScale, HeadTrack, 2, true, 0.90f + 0.10f * Pulse);
	const float HeadMid = HeadY + HeadH * 0.5f;
	const float LineR = RX - PadX - HeadW - 9.0f * U;
	const float LineL = CX + 12.0f * U;
	if (LineR > LineL + 8.0f * U)
	{
		DrawHairline(Ui, LineL, HeadMid, LineR, HeadMid, ColGold, 0.56f + 0.32f * Pulse);
		const float DX = LineL - 7.5f * U;
		Ui.Diamond(DX, HeadMid, 2.4f * U, ColGoldBright, 0.85f, 0.75f + 0.25f * Pulse);
		Ui.Disc(DX, HeadMid, 1.1f * U, ColGoldBright, 0.86f);
	}

	if (!Tag.IsEmpty())
	{
		const float TagMid = TagY + static_cast<float>(TagSz.Y) * 0.5f;
		Ui.Disc(CX + 3.5f * U, TagMid, 3.8f * U, ColGoldBright, 0.94f);
		Ui.Disc(CX + 3.5f * U, TagMid, 1.4f * U, ColInkDeep, 0.96f);
		Ui.TextBold(Tag, CX + 13.0f * U, TagY, MixColor(ColGoldText, ColIvory, 0.22f * Pulse), TagScale, 0, true, 0.99f);
	}

	float BY = BodyY;
	for (int32 I = 0; I < BodyLines.Num(); ++I)
	{
		Ui.Text(BodyLines[I], CX, BY, ColIvory, BodyScale, 0, true, 0.96f + 0.04f * Pulse);
		BY += BodyStep;
	}

	// 文案中的（n/m）进度改成短进度格，状态变化一眼可读
	if (bHasProg)
	{
		const float SegGap = 3.5f * U;
		const float SegW = FMath::Min(18.0f * U, (CW - static_cast<float>(ProgM - 1) * SegGap) / static_cast<float>(ProgM));
		const float SegH = 3.0f * U;
		for (int32 I = 0; I < ProgM; ++I)
		{
			const float Sx = CX + static_cast<float>(I) * (SegW + SegGap);
			const bool bDone = I < ProgN;
			Ui.Pill(Sx, PipsY, SegW, SegH, SegH * 0.5f, ColInkDeep, 0.70f);
			if (bDone)
			{
				Ui.Pill(Sx, PipsY, SegW, SegH, SegH * 0.5f, ColGoldBright, 0.94f + 0.06f * Pulse);
			}
			else
			{
				Ui.Line(Sx + 2.0f * U, PipsY + SegH * 0.5f, Sx + SegW - 2.0f * U, PipsY + SegH * 0.5f, ColIvoryDim, 0.8f, 0.34f);
			}
		}
	}

	if (EndY > 0.0f)
	{
		const float MidY = EndY + Ui.LineHeight(EndScale) * 0.5f;
		for (int32 I = 0; I < 3; ++I)
		{
			IconStar4(Ui, CX + 5.0f * U + static_cast<float>(I) * 7.0f * U, MidY, 3.0f * U, I == 1 ? ColGoldBright : ColCyan, 0.92f);
		}
		Ui.Text(EndText, CX + 28.0f * U, EndY, ColGoldText, EndScale, 0, true, 0.96f);
	}

	// 目标更新脉冲：左侧细光条短促扫入
	if (Pulse > 0.02f)
	{
		const float BarH = (ContentBottom - Top + 8.0f * U) * EaseOutCubic(Pulse);
		Ui.Line(PlateX + 6.5f * U, Top + 1.0f * U, PlateX + 6.5f * U, Top + 1.0f * U + BarH, ColGoldBright, 1.8f, 0.72f * Pulse);
	}
}

// ============================================================================
// 普通 HUD：左下生存与行囊（体温刻度盘 + 热暴露标尺 + 情境语义 + 行囊；返回顶边 Y）
// ============================================================================
float DrawVitals(FUI& Ui, const AThreeBodyGameMode* GM, const AThreeBodyCharacter* Hero)
{
	using namespace ThreeBodyWorldData;
	(void)Hero;
	const float U = Ui.U;
	const float X = HudSideMargin * U;
	const float Bottom = Ui.SH - HudBottomMargin * U;
	const float W = FMath::Clamp(Ui.SW * 0.29f, 272.0f * U, 372.0f * U);
	const float Row1S = 0.98f * U;
	const float StateS = 0.94f * U;
	const float SupS0 = 0.96f * U;
	const float LH1 = Ui.LineHeight(Row1S);
	const float LHS = Ui.LineHeight(StateS);
	const float LHSup = Ui.LineHeight(SupS0);
	const float PadTop = 6.0f * U;
	const float H = PadTop + LH1 + 6.5f * U + 8.0f * U + LHS + 7.5f * U + LHSup + 6.5f * U;
	const float Top = Bottom - H;

	const float R = 21.5f * U;
	const float Cx = X + R + 3.0f * U;
	const float Cy = Top + PadTop + 21.0f * U;
	const float ColX = Cx + R + 13.0f * U;
	const float RX = X + W;
	const float ColW = FMath::Max(80.0f * U, RX - ColX);

	// 柔化局部暗底 + 上缘细金线
	DrawHudScrim(Ui, X - 9.0f * U, Top - 4.0f * U, W + 14.0f * U, H + 11.0f * U, 17.0f * U, 0.94f);
	Ui.Line(X - 1.0f * U, Top - 2.0f * U, X + 46.0f * U, Top - 2.0f * U, ColGold, 1.0f, 0.46f);

	const float Warmth = FMath::Clamp(GM->GetWarmth(), 0.0f, 100.0f);
	const float A0 = Deg(135.0f);
	const float Sweep = Deg(270.0f);
	const float WFrac = Warmth / 100.0f;
	const float LowPulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 4.6f);
	const FLinearColor WTone = WarmTone(Warmth);

	// 低体温：盘后柔光呼吸
	if (Warmth < 25.0f)
	{
		Ui.Glow(Cx, Cy, R * 3.6f, R * 3.6f, 0.20f * LowPulse, ColDanger);
	}

	// 阈值刻线：25 处一小段珊瑚色（与盘弧同一角度）
	{
		const float TA = A0 + Sweep * 0.25f;
		const float R0 = R * 1.04f;
		const float R1 = R * 1.23f;
		Ui.Line(Cx + FMath::Cos(TA) * R0, Cy + FMath::Sin(TA) * R0, Cx + FMath::Cos(TA) * R1, Cy + FMath::Sin(TA) * R1, ColOutline, 2.6f, 0.30f);
		Ui.Line(Cx + FMath::Cos(TA) * R0, Cy + FMath::Sin(TA) * R0, Cx + FMath::Cos(TA) * R1, Cy + FMath::Sin(TA) * R1, ColDanger, 1.1f, 0.86f);
	}
	for (int32 I = 0; I <= 12; ++I)
	{
		const float A = A0 + Sweep * static_cast<float>(I) / 12.0f;
		const float R0 = R * 1.12f;
		const float R1 = R0 + ((I % 3 == 0) ? 3.0f : 1.7f) * U;
		Ui.Line(Cx + FMath::Cos(A) * R0, Cy + FMath::Sin(A) * R0, Cx + FMath::Cos(A) * R1, Cy + FMath::Sin(A) * R1, ColIvoryDim, 0.8f, 0.62f);
	}
	Ui.Arc(Cx, Cy, R, A0, A0 + Sweep, ColOutline, 4.8f, 0.36f, 30);
	Ui.Arc(Cx, Cy, R, A0, A0 + Sweep, ColIvoryDim, 2.3f, 0.28f, 30);
	const float FillSpan = Sweep * FMath::Clamp(WFrac, 0.008f, 1.0f);
	Ui.Arc(Cx, Cy, R, A0, A0 + FillSpan, ColOutline, 5.2f, 0.34f, 30);
	Ui.Arc(Cx, Cy, R, A0, A0 + FillSpan, WTone, 2.8f, Warmth < 25.0f ? LowPulse : 1.0f, 30);
	{
		const float EA = A0 + FillSpan;
		const float Ex = Cx + FMath::Cos(EA) * R;
		const float Ey = Cy + FMath::Sin(EA) * R;
		Ui.Disc(Ex, Ey, 3.6f * U, ColInkDeep, 0.88f);
		Ui.Disc(Ex, Ey, 2.1f * U, WTone, 0.99f);
	}

	const int32 Wv = FMath::RoundToInt(Warmth);
	const float VScale = Wv >= 100 ? 1.04f * U : 1.22f * U;
	const FString WStr = FString::Printf(TEXT("%d"), Wv);
	const FLinearColor WValCol = Warmth < 25.0f ? MixColor(ColDanger, ColIvory, 0.3f * LowPulse) : ColIvory;
	Ui.TextBold(WStr, Cx, Cy - Ui.LineHeight(VScale) * 0.5f + 0.5f * U, WValCol, VScale, 1, true, 1.0f);

	const float CapY = Cy + R * 1.12f + 4.5f * U;
	const float CapS = 0.86f * U;
	const FString Cap = TEXT("体温");
	const float CapW = static_cast<float>(Ui.Measure(Cap, CapS).X);
	const float CapGroup = CapW + 13.0f * U;
	IconFlame(Ui, Cx - CapGroup * 0.5f + 3.5f * U, CapY + Ui.LineHeight(CapS) * 0.5f, 4.0f * U, WTone, 0.98f);
	Ui.Text(Cap, Cx - CapGroup * 0.5f + 11.0f * U, CapY, ColIvoryDim, CapS, 0, true, 0.94f);

	// ---- 热暴露 ----
	const float Heat = FMath::Clamp(GM->GetHeat(), 0.0f, 100.0f);
	const FLinearColor HTone = HeatTone(Heat);
	const float Row1Y = Top + PadTop;
	IconSun(Ui, ColX + 5.5f * U, Row1Y + LH1 * 0.5f, 5.2f * U, HTone, 0.98f);
	Ui.Text(TEXT("热暴露"), ColX + 14.0f * U, Row1Y, ColIvoryDim, Row1S, 0, true, 0.94f);
	const FString HeatVal = FString::Printf(TEXT("%02d / 100"), FMath::RoundToInt(Heat));
	Ui.TextBold(HeatVal, RX, Row1Y + (LH1 - Ui.LineHeight(Row1S)) * 0.5f, Heat > 30.0f ? HTone : ColIvory, Row1S, 2, true, 0.98f);

	const float GY = Row1Y + LH1 + 6.5f * U;
	const float HFrac = Heat / 100.0f;
	Ui.Line(ColX, GY, RX, GY, ColOutline, 4.4f, 0.34f);
	Ui.Line(ColX, GY, RX, GY, ColIvoryDim, 2.2f, 0.30f);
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
		const float HotPulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 5.0f);
		if (Heat > 65.0f) Ui.Glow(FX, GY, 22.0f * U, 22.0f * U, 0.30f * HotPulse, HTone);
		Ui.Line(ColX, GY, FX, GY, HTone, 2.7f, 0.98f);
		Ui.Disc(FX, GY, 4.2f * U, ColInkDeep, 0.90f);
		Ui.Disc(FX, GY, 2.4f * U, HTone, 0.99f);
	}

	// ---- 气候 / 身体语义行（前缀状态点 + 情境文字） ----
	const float StateY = GY + 8.0f * U;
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
	const bool bDangerState = GM->GetRescueRemaining() > 0.0f || Heat > 65.0f;
	const float StateDotPulse = bDangerState ? (0.65f + 0.35f * FMath::Sin(Ui.Time * 5.4f)) : 1.0f;
	if (bDangerState) Ui.Glow(ColX + 3.0f * U, StateY + LHS * 0.5f, 18.0f * U, 18.0f * U, 0.22f * StateDotPulse, StateC);
	Ui.Disc(ColX + 3.0f * U, StateY + LHS * 0.5f, 2.7f * U, StateC, 0.94f * StateDotPulse);
	const float StateFit = Ui.FitScale(State, StateS, ColW - 11.0f * U, 0.68f * U);
	Ui.Text(State, ColX + 11.0f * U, StateY, StateC, StateFit, 0, true, 0.97f);

	// ---- 行囊行：鱼干 [R] / 碎柴 / 皮卷 ----
	const float RowTop = StateY + LHS + 7.5f * U;
	const float RowCy = RowTop + LHSup * 0.5f;
	const FString FishLbl = FString::Printf(TEXT("鱼干 %d"), GM->GetRationCount());
	const FString WoodLbl = FString::Printf(TEXT("碎柴 %d/%d"), GM->GetWoodCount(), WoodTarget);
	const bool bCarry = GM->IsCarryingScroll();
	const FString ScrollLbl = bCarry ? FString(TEXT("皮卷 搬运中")) : FString(TEXT("皮卷 未持"));
	float SS = SupS0;
	float KS = 0.70f * U;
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
		if (Kind == 0) IconFish(Ui, CurX + 5.5f * U, RowCy, 8.2f * U, ToneC, Alpha);
		else if (Kind == 1) IconWood(Ui, CurX + 5.5f * U, RowCy, 5.6f * U, ToneC, Alpha);
		else IconScroll(Ui, CurX + 5.5f * U, RowCy, 5.5f * U, ToneC, Alpha);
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
	DrawSupply(0, FishLbl, TEXT("R"), bNoRation ? ColIvoryDim : ColIvory, bNoRation ? 0.72f : 0.98f);
	DrawSupply(1, WoodLbl, FString(), GM->GetWoodCount() > 0 ? ColGoldText : ColIvoryDim, 0.98f);
	DrawSupply(2, ScrollLbl, FString(), bCarry ? ColGoldBright : ColIvoryDim, bCarry ? 0.99f : 0.82f);
	return Top;
}

// ============================================================================
// 普通 HUD：A–B 枯树火塘面板（靠近火场或身处 B 时显示在左上地点块下方）
// 保留全部语义：三次打火 / 引火物未燃 / 碎柴不足 / 火星输入锁 / 点燃过渡 / 背火·蹲下·背风 / 风向 / 下一档建议
// ============================================================================
void DrawFirePanel(FUI& Ui, const AThreeBodyGameMode* GM, float X, float Y, float W, float Alpha)
{
	if (!GM || Alpha <= 0.004f) return;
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
	const float TitleS = 0.98f * U;
	const float TitleLH = Ui.LineHeight(TitleS);
	const float RowBS = 0.88f * U;
	const float RowBLH = Ui.LineHeight(RowBS);
	const float RowCS = 0.84f * U;
	const float RowCLH = Ui.LineHeight(RowCS);
	const float HintS = 0.86f * U;
	const float HintLH = Ui.LineHeight(HintS);
	const float TopPad = 10.0f * U;
	const float GapA = 6.0f * U;
	const float GapB = 5.5f * U;
	const float GapC = 5.0f * U;
	const bool bShowBar = bSpark || bLock || (bLit && bIgniting);
	const float BottomPad = bShowBar ? 12.0f * U : 9.0f * U;

	const float RowAY = Y + TopPad;
	const float RowBY = RowAY + TitleLH + GapA;
	const float RowCY = RowBY + RowBLH + GapB;
	const float ChipH = RowCLH + 4.0f * U;
	const float RowCH = FMath::Max(RowCLH, ChipH);
	const float HintY = RowCY + RowCH + GapC;
	const float H = (HintY + HintLH + BottomPad) - Y;

	DrawHudScrim(Ui, X - 5.0f * U, Y - 2.0f * U, W + 10.0f * U, H + 6.0f * U, 16.0f * U, Alpha);
	Ui.Line(X - 1.0f * U, Y + 3.0f * U, X - 1.0f * U, Y + H - 3.0f * U, ToneC, 1.3f, 0.70f * Alpha);

	// Row A：标题 + 状态
	const float TitleMid = RowAY + TitleLH * 0.5f;
	IconFlame(Ui, X + PadX + 5.0f * U, TitleMid, 5.2f * U, ToneC, 0.98f * Alpha);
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
	const float HeadS = Ui.FitScale(HeadText, 0.84f * U, FMath::Max(60.0f * U, W - PadX * 2.0f - TitleW - 34.0f * U), 0.64f * U);
	Ui.Text(HeadText, X + W - PadX, RowAY + (TitleLH - Ui.LineHeight(HeadS)) * 0.5f, HeadCol, HeadS, 2, true, 0.97f * Alpha);

	// Row B：三次打火进度格 + 计数 ｜ 当前主状态
	const float PipW = 22.0f * U;
	const float PipH = 5.4f * U;
	const float PipGap = 3.6f * U;
	const float PipsW = static_cast<float>(Needed) * (PipW + PipGap) - PipGap;
	const float PipsY = RowBY + (RowBLH - PipH) * 0.5f;
	const float Spark01 = bSpark ? Clamp01(GM->GetFireSpark01()) : 0.0f;
	for (int32 I = 0; I < Needed; ++I)
	{
		const float Px0 = X + PadX + static_cast<float>(I) * (PipW + PipGap);
		float Frac = 0.0f;
		FLinearColor FillC = ColWarn;
		if (bLit) { Frac = 1.0f; FillC = (I == Needed - 1) ? ColGoldBright : ColWarn; }
		else if (I < Strikes) { Frac = 1.0f; FillC = ColWarn; }
		else if (I == Strikes && bSpark) { Frac = Spark01; FillC = ColWarn; }
		Ui.Pill(Px0, PipsY, PipW, PipH, PipH * 0.5f, ColInkDeep, 0.78f * Alpha);
		Ui.Line(Px0 + PipH * 0.5f, PipsY + 0.5f * U, Px0 + PipW - PipH * 0.5f, PipsY + 0.5f * U, ColIvoryDim, 0.75f, 0.32f * Alpha);
		if (Frac > 0.02f)
		{
			const float Wf = FMath::Max(PipH, PipW * Clamp01(Frac));
			Ui.Pill(Px0, PipsY, Wf, PipH, PipH * 0.5f, FillC, 0.97f * Alpha);
		}
	}
	const FString StrikeLbl = FString::Printf(TEXT("打火 %d/%d"), Strikes, Needed);
	const float LabelW = static_cast<float>(Ui.Measure(StrikeLbl, RowBS).X);
	const float LabelX = X + PadX + PipsW + 7.5f * U;
	Ui.Text(StrikeLbl, LabelX, RowBY + (RowBLH - Ui.LineHeight(RowBS)) * 0.5f, ColIvory, RowBS, 0, true, 0.97f * Alpha);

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
	else if (bLock) { MainText = TEXT("火星未落 · 稍候再打"); MainCol = ColWarn; }
	else { MainText = TEXT("按 E 打火 · 第 3 次点燃"); }
	const float MainAvail = FMath::Max(64.0f * U, (X + W - PadX) - (LabelX + LabelW + 8.0f * U));
	const float MainS = Ui.FitScale(MainText, 0.86f * U, MainAvail, 0.60f * U);
	Ui.Text(MainText, X + W - PadX, RowBY + (RowBLH - Ui.LineHeight(MainS)) * 0.5f, MainCol, MainS, 2, true, 0.97f * Alpha);

	// Row C：规则 / 状态旗标 ｜ 风向
	const FString Wind = TEXT("西北风 → 东南");
	const float WindS = Ui.FitScale(Wind, 0.78f * U, W * 0.34f, 0.62f * U);
	const float WindW = static_cast<float>(Ui.Measure(Wind, WindS).X);
	const float WindX = X + W - PadX - WindW;
	Ui.Text(Wind, WindX, RowCY + (RowCH - Ui.LineHeight(WindS)) * 0.5f, ColCyan, WindS, 0, true, 0.94f * Alpha);
	Ui.Diamond(WindX - 6.0f * U, RowCY + RowCH * 0.5f, 1.6f * U, ColCyan, 0.7f, 0.55f * Alpha);

	const float LeftAvail = FMath::Max(80.0f * U, WindX - 10.0f * U - (X + PadX));
	if (bLit)
	{
		const FFireWarmthBreakdown& B = GM->GetFireWarmthBreakdown();
		struct FFlagDef { const TCHAR* Name; bool bOn; };
		const FFlagDef Flags[3] = { { TEXT("背火"), B.bBackToFire }, { TEXT("蹲下"), B.bCrouched }, { TEXT("背风"), B.bLeeward } };
		const float FlagS0 = 0.80f * U;
		auto ChipW = [&](float S, int32 I) -> float
		{
			const FString Val = Flags[I].bOn ? TEXT("是") : TEXT("否");
			return 13.7f * U + static_cast<float>(Ui.Measure(Flags[I].Name, S).X) + 4.0f * U + static_cast<float>(Ui.Measure(Val, S).X) + 7.0f * U;
		};
		const float ChipGap = 5.0f * U;
		float FlagS = FlagS0;
		const float ChipsW0 = ChipW(FlagS0, 0) + ChipW(FlagS0, 1) + ChipW(FlagS0, 2) + ChipGap * 2.0f;
		if (ChipsW0 > LeftAvail) FlagS = FMath::Max(0.62f * U, FlagS0 * LeftAvail / ChipsW0);
		float Fx = X + PadX;
		const float ChipY = RowCY + (RowCH - ChipH) * 0.5f;
		for (int32 I = 0; I < 3; ++I)
		{
			const float CW = ChipW(FlagS, I);
			Ui.Pill(Fx, ChipY, CW, ChipH, ChipH * 0.5f, Flags[I].bOn ? MixColor(ColGood, ColInkDeep, 0.78f) : ColInkDeep, (Flags[I].bOn ? 0.72f : 0.50f) * Alpha);
			if (Flags[I].bOn) Ui.Line(Fx + 5.0f * U, ChipY + 0.6f * U, Fx + CW - 5.0f * U, ChipY + 0.6f * U, ColGood, 0.8f, 0.5f * Alpha);
			const float DotCx = Fx + 7.0f * U + 2.2f * U;
			const float DotCy = ChipY + ChipH * 0.5f;
			if (Flags[I].bOn) Ui.Disc(DotCx, DotCy, 2.3f * U, ColGood, 0.98f * Alpha);
			else Ui.Ring(DotCx, DotCy, 2.0f * U, ColIvoryDim, 0.8f, 0.55f * Alpha, 10);
			const FString Val = Flags[I].bOn ? TEXT("是") : TEXT("否");
			const float TY = ChipY + (ChipH - Ui.LineHeight(FlagS)) * 0.5f;
			const float NameX = Fx + 13.7f * U;
			Ui.Text(Flags[I].Name, NameX, TY, ColIvoryDim, FlagS, 0, true, 0.95f * Alpha);
			const float ValX = NameX + static_cast<float>(Ui.Measure(Flags[I].Name, FlagS).X) + 4.0f * U;
			Ui.Text(Val, ValX, TY, Flags[I].bOn ? ColGood : ColIvoryDim, FlagS, 0, true, (Flags[I].bOn ? 0.98f : 0.72f) * Alpha);
			Fx += CW + ChipGap;
		}

		FString NextHint;
		if (!B.bBackToFire) NextHint = TEXT("再加速：挪步转身背对火堆");
		else if (!B.bCrouched) NextHint = TEXT("再加速：按 C 蹲下");
		else if (!B.bLeeward) NextHint = TEXT("再加速：移到火堆东南侧背风");
		else NextHint = TEXT("已达最佳回暖：背火 + 蹲下 + 背风");
		const bool bBest = B.bBackToFire && B.bCrouched && B.bLeeward;
		const float NextS = Ui.FitScale(NextHint, HintS, InnerW, 0.64f * U);
		Ui.Text(NextHint, X + PadX, HintY, (bBest || bIgniting) ? ColGoldText : ColIvory, NextS, 0, true, 0.96f * Alpha);
	}
	else
	{
		const FString Rule = TEXT("前两次只溅火星，第 3 次点燃");
		const float RuleS = Ui.FitScale(Rule, RowCS, LeftAvail, 0.62f * U);
		Ui.Text(Rule, X + PadX, RowCY + (RowCH - Ui.LineHeight(RuleS)) * 0.5f, ColIvoryDim, RuleS, 0, true, 0.95f * Alpha);
		const bool bNeedWood = GM->GetWoodCount() < FFirePlayState::RequiredWood;
		const FString Tip = bNeedWood
			? FString(TEXT("碎柴不足：先在枯树下按 E 拾柴（需 3 捆）"))
			: FString(TEXT("打火后：背火 / 蹲下 / 背风可叠加回暖 · 背风面在东南侧"));
		const float TipS = Ui.FitScale(Tip, HintS, InnerW, 0.62f * U);
		Ui.Text(Tip, X + PadX, HintY, bNeedWood ? ColWarn : ColCyan, TipS, 0, true, 0.95f * Alpha);
	}

	// 底部进度条：火星 / 输入锁 / 点燃过渡
	if (bShowBar)
	{
		const float BarY = Y + H - 6.5f * U;
		float BarFrac = 0.0f;
		FLinearColor BarCol = ColWarn;
		if (bSpark) { BarFrac = GM->GetFireSpark01(); BarCol = FLinearColor(1.0f, 0.62f, 0.20f, 0.98f); }
		else if (bLit && bIgniting) { BarFrac = GM->GetFireIgniteBlend01(); BarCol = ColGoldBright; }
		else if (bLock) { BarFrac = 1.0f - GM->GetFireStrikeLock01(); BarCol = MixColor(ColWarn, ColWarmBronze, 0.30f); }
		BarFrac = Clamp01(BarFrac);
		Ui.Line(X + PadX, BarY, X + W - PadX, BarY, ColOutline, 4.2f, 0.32f * Alpha);
		Ui.Line(X + PadX, BarY, X + W - PadX, BarY, ColIvoryDim, 2.0f, 0.26f * Alpha);
		if (BarFrac > 0.005f)
		{
			const float Fx1 = X + PadX + InnerW * BarFrac;
			Ui.Line(X + PadX, BarY, Fx1, BarY, BarCol, 2.6f, 0.98f * Alpha);
			Ui.Disc(Fx1, BarY, 3.3f * U, ColInkDeep, 0.88f * Alpha);
			Ui.Disc(Fx1, BarY, 1.9f * U, BarCol, 0.99f * Alpha);
		}
	}
}

// ============================================================================
// 普通 HUD：正下情境交互与观星进度（行内键帽提示；观星进度独立成卡并返回堆叠顶边）
// ============================================================================
float DrawPromptAndObserve(FUI& Ui, const AThreeBodyGameMode* GM, const FString& Prompt, float PromptAlpha, float ObserveAlpha, float BottomY)
{
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	float StackTop = BottomY;
	bool bObserveAtBottom = false;

	// ---- 观星定盘：先占底部锚点 ----
	if (ObserveAlpha > 0.01f)
	{
		const float OScale = 0.96f * U;
		const float Frac = FMath::Clamp(GM->GetObserveProgress01(), 0.0f, 1.0f);
		const FString Label = TEXT("观星定盘 · 保持伫立");
		const FString Pct = FString::Printf(TEXT("%d%%"), FMath::RoundToInt(Frac * 100.0f));
		const float PadX = 18.0f * U;
		const float PadY = 9.0f * U;
		const float IconW = 14.0f * U;
		const float LW = static_cast<float>(Ui.MeasureBold(Label, OScale).X);
		const float PW = static_cast<float>(Ui.MeasureBold(Pct, OScale).X);
		const float InnerW = FMath::Max(FMath::Clamp(Ui.SW * 0.26f, 190.0f * U, 300.0f * U), LW + PW + IconW + 18.0f * U);
		const float PillW = InnerW + PadX * 2.0f;
		const float LabelH = Ui.LineHeight(OScale);
		const float PillH = PadY + LabelH + 8.0f * U + 6.0f * U + PadY;
		const float In = EaseOutCubic(Clamp01(ObserveAlpha));
		const float PillY = BottomY - PillH - (1.0f - In) * 5.0f * U;
		const float PillX = Cx - PillW * 0.5f;
		DrawHudScrim(Ui, PillX, PillY, PillW, PillH, FMath::Min(16.0f * U, PillH * 0.5f), ObserveAlpha * 0.95f);
		Ui.Line(Cx - InnerW * 0.28f, PillY - 2.6f * U, Cx - 8.0f * U, PillY - 2.6f * U, ColCyan, 0.9f, 0.42f * ObserveAlpha);
		Ui.Line(Cx + 8.0f * U, PillY - 2.6f * U, Cx + InnerW * 0.28f, PillY - 2.6f * U, ColCyan, 0.9f, 0.42f * ObserveAlpha);
		Ui.Diamond(Cx, PillY - 2.6f * U, 2.2f * U, ColGoldBright, 0.8f, 0.9f * ObserveAlpha);

		const float RowY = PillY + PadY;
		IconStar4(Ui, PillX + PadX + 5.0f * U, RowY + LabelH * 0.5f, 4.2f * U, ColGoldBright, 0.94f * ObserveAlpha);
		Ui.TextBold(Label, PillX + PadX + IconW, RowY, ColCyan, OScale, 0, true, 0.98f * ObserveAlpha);
		Ui.TextBold(Pct, PillX + PillW - PadX, RowY + (LabelH - Ui.LineHeight(OScale)) * 0.5f, ColGoldText, OScale, 2, true, 0.98f * ObserveAlpha);

		const float BX0 = Cx - InnerW * 0.5f;
		const float BX1 = Cx + InnerW * 0.5f;
		const float BY = RowY + LabelH + 8.0f * U;
		Ui.Line(BX0, BY, BX1, BY, ColOutline, 4.2f, 0.34f * ObserveAlpha);
		Ui.Line(BX0, BY, BX1, BY, ColIvoryDim, 2.2f, 0.28f * ObserveAlpha);
		for (int32 I = 1; I < 4; ++I)
		{
			const float TX = BX0 + InnerW * static_cast<float>(I) / 4.0f;
			Ui.Line(TX, BY - 2.2f * U, TX, BY + 2.2f * U, ColCyanDeep, 0.85f, 0.72f * ObserveAlpha);
		}
		if (Frac > 0.005f)
		{
			Ui.Line(BX0, BY, BX0 + InnerW * Frac, BY, ColCyan, 2.6f, 0.98f * ObserveAlpha);
		}
		const float Kx = BX0 + InnerW * Frac;
		Ui.Glow(Kx, BY, 18.0f * U, 18.0f * U, 0.34f * ObserveAlpha, ColGoldBright);
		Ui.Disc(Kx, BY, 4.8f * U, ColInkDeep, 0.88f * ObserveAlpha);
		IconStar4(Ui, Kx, BY, 3.8f * U, ColGoldBright, ObserveAlpha);
		StackTop = PillY - 5.0f * U;
		bObserveAtBottom = true;
	}

	// ---- 情境交互提示 ----
	const bool bPromptIsObserving = Prompt.Find(TEXT("观测中")) != INDEX_NONE;
	const float PromptA = PromptAlpha * ((bObserveAtBottom && bPromptIsObserving) ? 0.0f : 1.0f);
	if (PromptA > 0.01f && !Prompt.IsEmpty())
	{
		TArray<FRichRun> Runs;
		BuildPromptRuns(Prompt, Runs);
		bool bHasKey = false;
		for (const FRichRun& R : Runs)
		{
			if (R.bKey) { bHasKey = true; break; }
		}
		float PScale = 1.03f * U;
		float KScale = 0.90f * U;
		const float VitalsW = FMath::Clamp(Ui.SW * 0.29f, 272.0f * U, 372.0f * U);
		const float LeftSafe = HudSideMargin * U + VitalsW + 5.0f * U + 10.0f * U;
		const float RightSafe = Ui.SW - HudSideMargin * U - HudKeyHintsWidth(Ui) - 10.0f * U;
		const float CentreHalf = FMath::Max(110.0f * U, FMath::Min(Cx - LeftSafe, RightSafe - Cx));
		const float MaxPillW = FMath::Min(FMath::Min(Ui.SW * 0.54f, 580.0f * U), CentreHalf * 2.0f);
		const float PadX = 15.0f * U;
		const float PadY = 8.0f * U;
		const float OrnW = 11.0f * U;
		const float MaxContentW = MaxPillW - PadX * 2.0f - OrnW;
		float ContentW = MeasureRichRuns(Ui, Runs, PScale, KScale);
		if (ContentW > MaxContentW)
		{
			const float Fit = FMath::Max(0.70f, MaxContentW / FMath::Max(1.0f, ContentW));
			PScale *= Fit;
			KScale *= Fit;
			ContentW = MeasureRichRuns(Ui, Runs, PScale, KScale);
		}
		const float TextLH = Ui.LineHeight(PScale);
		const float KeyLH = Ui.KeyCapHeight(KScale);
		const float RowH = FMath::Max(TextLH, KeyLH);
		const float PillW = ContentW + OrnW + PadX * 2.0f;
		const float PillH = RowH + PadY * 2.0f;
		const float In = EaseOutCubic(Clamp01(PromptA));
		const float PromptBottomY = bObserveAtBottom ? (StackTop - 4.0f * U) : BottomY;
		const float PillY = PromptBottomY - PillH + (1.0f - In) * 5.0f * U;
		const float PillX = Cx - PillW * 0.5f;
		const bool bFireBusy = GM->IsFireStriking() || GM->IsFireSparking();
		const FLinearColor PromptEdge = bFireBusy ? ColWarn : (bHasKey ? ColGoldBright : ColCyan);

		DrawHudScrim(Ui, PillX, PillY, PillW, PillH, FMath::Min(17.0f * U, PillH * 0.5f), PromptA);
		// 顶部收束引线
		const float OrnY = PillY - 2.2f * U;
		const float HalfGap = 7.0f * U;
		Ui.Line(PillX + PillW * 0.30f, OrnY, Cx - HalfGap, OrnY, ColOutline, 2.4f, 0.26f * PromptA);
		Ui.Line(Cx + HalfGap, OrnY, PillX + PillW * 0.70f, OrnY, ColOutline, 2.4f, 0.26f * PromptA);
		Ui.Line(PillX + PillW * 0.30f, OrnY, Cx - HalfGap, OrnY, PromptEdge, 0.9f, 0.58f * PromptA);
		Ui.Line(Cx + HalfGap, OrnY, PillX + PillW * 0.70f, OrnY, PromptEdge, 0.9f, 0.58f * PromptA);
		Ui.Diamond(Cx, OrnY, 2.2f * U, PromptEdge, 0.8f, 0.9f * PromptA);

		// 左端引导符：有键帽=实心圆点；等待/说明=空心菱形
		const float OrnCx = PillX + PadX + 3.0f * U;
		const float OrnCy = PillY + PillH * 0.5f;
		if (bHasKey)
		{
			Ui.Disc(OrnCx, OrnCy, 3.2f * U, PromptEdge, 0.94f * PromptA);
			Ui.Disc(OrnCx, OrnCy, 1.3f * U, ColInkDeep, 0.96f * PromptA);
		}
		else
		{
			Ui.Diamond(OrnCx, OrnCy, 3.4f * U, PromptEdge, 0.95f, 0.86f * PromptA);
			Ui.Disc(OrnCx, OrnCy, 1.4f * U, PromptEdge, 0.86f * PromptA);
		}
		const float TX = OrnCx + 8.0f * U;
		const float TY = PillY + (PillH - TextLH) * 0.5f;
		DrawRichRuns(Ui, Runs, TX, TY, PScale, KScale, ColIvory, PromptEdge, ColCyan, PromptA, 0);

		// 火星短促进度（0.46s），贴底细线
		if (GM->IsFireSparking())
		{
			const float SparkW = FMath::Min(ContentW, 300.0f * U);
			const float BY = PillY + PillH - 3.6f * U;
			const float SparkFrac = Clamp01(GM->GetFireSpark01());
			const FLinearColor SparkC(1.0f, 0.62f, 0.20f, 0.98f);
			Ui.Line(Cx - SparkW * 0.5f, BY, Cx + SparkW * 0.5f, BY, ColIvoryDim, 1.8f, 0.24f * PromptA);
			if (SparkFrac > 0.005f)
			{
				const float Fx = Cx - SparkW * 0.5f + SparkW * SparkFrac;
				Ui.Line(Cx - SparkW * 0.5f, BY, Fx, BY, SparkC, 2.2f, 0.96f * PromptA);
				Ui.Disc(Fx, BY, 2.8f * U, ColInkDeep, 0.86f * PromptA);
				Ui.Disc(Fx, BY, 1.6f * U, SparkC, 0.99f * PromptA);
			}
		}
		StackTop = PillY - 4.5f * U;
	}
	return StackTop;
}

// ============================================================================
// 普通 HUD：顶部/底部的电影字幕（连续字幕交叉淡入淡出，返回堆叠顶边）
// ToastAge < 0 表示正在从上一条（OutText）过渡到当前条（InText），-ToastAge 为已过渡时长。
// ============================================================================
/** 字幕换行：优先在 86%-100% 字号内保持单行；必须两行时收窄宽度让两行长度均衡，避免孤字尾行。 */
TArray<FString> WrapSubtitleBalanced(const FUI& Ui, const FString& Text, float Scale, float MaxW)
{
	TArray<FString> Lines = Ui.WrapLines(Text, MaxW, Scale, 3);
	if (Lines.Num() == 2)
	{
		const float LastW = static_cast<float>(Ui.Measure(Lines[1], Scale).X);
		if (LastW < MaxW * 0.33f)
		{
			const float NarrowW = FMath::Max(96.0f * Ui.U, MaxW * 0.74f);
			const TArray<FString> Re = Ui.WrapLines(Text, NarrowW, Scale, 3);
			if (Re.Num() == 2 && static_cast<float>(Ui.Measure(Re[1], Scale).X) > LastW + 1.0f)
			{
				Lines = Re;
			}
		}
	}
	return Lines;
}

float DrawToast(FUI& Ui, float BottomY, float Alpha, float ToastAge, float ToastRemaining, const FString& OutText, const FString& InText)
{
	if (Alpha <= 0.01f) return BottomY;
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	// 字幕宽度限制在左下生命面板与右下键位之间的安全区：长句自动换行，绝不压住两侧信息
	const float VitalsW = FMath::Clamp(Ui.SW * 0.29f, 272.0f * U, 372.0f * U);
	const float LeftEdge = HudSideMargin * U + VitalsW + 9.0f * U + 12.0f * U;
	const float RightEdge = Ui.SW - HudSideMargin * U - HudKeyHintsWidth(Ui) - 12.0f * U;
	const float SafeHalf = FMath::Max(140.0f * U, FMath::Min(Cx - LeftEdge, RightEdge - Cx));
	const float BandPadX = 18.0f * U;
	const float MaxBandW = SafeHalf * 2.0f;
	const float MaxW = FMath::Min(FMath::Max(160.0f * U, MaxBandW - BandPadX * 2.0f - 4.0f * U), 640.0f * U);
	const bool bTrans = ToastAge < 0.0f;
	const float T = bTrans ? Clamp01(-ToastAge / ToastCrossSeconds) : 1.0f;
	const float FadeOut = EaseInOut(Clamp01(ToastRemaining / 0.45f));
	const float BaseScale = 1.04f * U;
	float Scale = BaseScale;
	{
		const FString& MainText = bTrans ? InText : OutText;
		const float MainBaseW = static_cast<float>(Ui.Measure(MainText, BaseScale).X);
		const float MinS = BaseScale * 0.86f;
		const bool bOutFits = !bTrans || static_cast<float>(Ui.Measure(OutText, MinS).X) <= MaxW;
		if (MainBaseW > 0.0f && static_cast<float>(Ui.Measure(MainText, MinS).X) <= MaxW && bOutFits)
		{
			Scale = FMath::Clamp(BaseScale * MaxW / FMath::Max(MainBaseW, static_cast<float>(Ui.Measure(OutText, BaseScale).X) * (bTrans ? 1.0f : 0.0f)), MinS, BaseScale);
		}
	}
	const float LH = Ui.LineHeight(Scale);
	const float Step = LH + 2.2f * U;
	const float GapY = 2.2f * U;

	TArray<FString> OutLines;
	TArray<FString> InLines;
	if (bTrans) OutLines = WrapSubtitleBalanced(Ui, OutText, Scale, MaxW);
	InLines = WrapSubtitleBalanced(Ui, bTrans ? InText : OutText, Scale, MaxW);
	auto CalcH = [&](const TArray<FString>& L) { return L.Num() > 0 ? static_cast<float>(L.Num()) * Step - GapY : 0.0f; };
	const float HOut = bTrans ? CalcH(OutLines) : CalcH(InLines);
	const float HIn = CalcH(InLines);
	const float BlockH = FMath::Max(HOut, HIn);
	if (BlockH <= 0.0f) return BottomY;

	float LW = 0.0f;
	for (const FString& S : InLines) LW = FMath::Max(LW, static_cast<float>(Ui.Measure(S, Scale).X));
	if (bTrans)
	{
		for (const FString& S : OutLines) LW = FMath::Max(LW, static_cast<float>(Ui.Measure(S, Scale).X));
	}
	const float OrnH = 9.0f * U;
	const float BandW = FMath::Min(FMath::Max(LW + BandPadX * 2.0f, 200.0f * U), MaxBandW);
	const float Top = BottomY - BlockH;
	const float BandX = Cx - BandW * 0.5f;
	const float BandY = Top - 5.0f * U;
	const float BandH = BlockH + 10.0f * U;
	const float Age = FMath::Max(0.0f, ToastAge);
	const float PanelA = (bTrans ? 1.0f : EaseInOut(Clamp01(Age / ToastInSeconds))) * FadeOut;
	Ui.Glow(Cx, BandY + BandH * 0.5f, BandW * 1.22f, BandH * 2.3f, 0.28f * PanelA, ColInkDeep);
	Ui.Plate(BandX, BandY, BandW, BandH, 14.0f * U, ColInkDeep, 0.34f * PanelA);

	// 顶部菱形与收束短线
	const float OrnY = Top - 7.0f * U;
	Ui.Line(Cx - 32.0f * U, OrnY, Cx - 9.0f * U, OrnY, ColOutline, 2.4f, 0.26f * PanelA);
	Ui.Line(Cx + 9.0f * U, OrnY, Cx + 32.0f * U, OrnY, ColOutline, 2.4f, 0.26f * PanelA);
	Ui.Line(Cx - 32.0f * U, OrnY, Cx - 9.0f * U, OrnY, ColGold, 1.0f, 0.72f * PanelA);
	Ui.Line(Cx + 9.0f * U, OrnY, Cx + 32.0f * U, OrnY, ColGold, 1.0f, 0.72f * PanelA);
	Ui.Diamond(Cx, OrnY, 2.4f * U, ColGoldBright, 0.85f, 0.92f * PanelA);

	if (bTrans)
	{
		const float AOut = (1.0f - EaseInOut(T)) * FadeOut;
		const float AIn = EaseInOut(T) * FadeOut;
		const float YOut = Top - 4.0f * U * EaseInOut(T);
		const float YIn = Top + 5.0f * U * (1.0f - EaseOutCubic(T));
		for (int32 I = 0; I < OutLines.Num(); ++I)
		{
			Ui.Text(OutLines[I], Cx, YOut + static_cast<float>(I) * Step, ColIvory, Scale, 1, true, AOut);
		}
		for (int32 I = 0; I < InLines.Num(); ++I)
		{
			Ui.Text(InLines[I], Cx, YIn + static_cast<float>(I) * Step, ColIvory, Scale, 1, true, AIn);
		}
	}
	else
	{
		const float YIn = Top + (1.0f - EaseOutCubic(Clamp01(Age / ToastInSeconds))) * 5.0f * U;
		for (int32 I = 0; I < InLines.Num(); ++I)
		{
			Ui.Text(InLines[I], Cx, YIn + static_cast<float>(I) * Step, ColIvory, Scale, 1, true, PanelA);
		}
	}
	return Top - OrnH;
}

// ============================================================================
// 普通 HUD：失温求援（最高优先级；倒计时大数字 + 沙漏式时间条 + 行内 R 键帽）
// ============================================================================
float DrawRescue(FUI& Ui, const AThreeBodyGameMode* GM, float BottomY, float Alpha)
{
	if (Alpha <= 0.01f) return BottomY;
	const float U = Ui.U;
	const float W = FMath::Min(Ui.SW * 0.46f, 560.0f * U);
	const float X = (Ui.SW - W) * 0.5f;
	const float Cx = Ui.SW * 0.5f;
	const float PadX = 16.0f * U;
	const float PadY = 10.0f * U;
	const float Pulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 5.4f);
	const float TitleS = 1.14f * U;
	const float ActionS = 0.88f * U;
	const float KeyS = 0.78f * U;
	const float TitleLH = Ui.LineHeight(TitleS);
	const float ActionLH = Ui.LineHeight(ActionS);
	const float MedR = 17.0f * U;
	const float BodyH = FMath::Max(MedR * 2.0f, TitleLH + 2.0f * U + ActionLH);
	const float BarH = 4.2f * U;
	const float BarGap = 8.0f * U;
	const float H = PadY + BodyH + BarGap + BarH + PadY;
	const float Top = BottomY - H;
	const float BodyY = Top + PadY;

	DrawHudScrim(Ui, X, Top, W, H, 16.0f * U, Alpha);
	Ui.Glow(Cx, Top + H * 0.5f, W * 1.22f, H * 2.4f, (0.20f + 0.10f * Pulse) * Alpha, ColDanger);
	Ui.Line(X + PadX, Top - 2.5f * U, X + W - PadX, Top - 2.5f * U, ColOutline, 2.8f, 0.34f * Alpha);
	Ui.Line(X + PadX, Top - 2.5f * U, X + W - PadX, Top - 2.5f * U, ColDanger, 1.2f, (0.72f + 0.28f * Pulse) * Alpha);
	Ui.Diamond(Cx, Top - 2.5f * U, 2.4f * U, ColGoldBright, 0.85f, Alpha * Pulse);

	// 左：呼吸圆徽 + 火焰
	const float MedCx = X + PadX + MedR;
	const float MedCy = BodyY + BodyH * 0.5f;
	Ui.Disc(MedCx, MedCy, MedR, ColInkDeep, 0.74f * Alpha);
	Ui.Ring(MedCx, MedCy, MedR, ColDanger, 1.4f, 0.92f * Alpha, 24);
	Ui.Arc(MedCx, MedCy, MedR + 3.0f * U, Deg(198.0f), Deg(262.0f), ColGoldBright, 1.0f, (0.5f + 0.4f * Pulse) * Alpha, 10);
	IconFlame(Ui, MedCx, MedCy, 6.6f * U, MixColor(ColGoldBright, ColDanger, 0.30f), 0.96f * Alpha);

	// 右：倒计时大数字 + “秒”
	const FString Count = FString::Printf(TEXT("%.1f"), FMath::Max(0.0f, GM->GetRescueRemaining()));
	const float NumS = 1.74f * U;
	const float UnitS = 0.80f * U;
	const float NumW = static_cast<float>(Ui.MeasureBold(Count, NumS).X);
	const float UnitW = static_cast<float>(Ui.Measure(TEXT("秒"), UnitS).X);
	const float RightX0 = X + W - PadX - NumW - 3.0f * U - UnitW;
	const float NumY = BodyY + (BodyH - Ui.LineHeight(NumS)) * 0.5f;
	Ui.TextBold(Count, X + W - PadX - UnitW - 3.0f * U, NumY, MixColor(ColDanger, ColIvory, 0.20f + 0.16f * Pulse), NumS, 2, true, Alpha);
	Ui.Text(TEXT("秒"), X + W - PadX, NumY + Ui.LineHeight(NumS) - Ui.LineHeight(UnitS) - 2.0f * U, ColDanger, UnitS, 2, true, 0.94f * Alpha);

	// 中：标题 + 行动（行内 R 键帽）
	const float TX = MedCx + MedR + 11.0f * U;
	const float MidW = FMath::Max(80.0f * U, RightX0 - 12.0f * U - TX);
	Ui.TextBold(TEXT("失温求援"), TX, BodyY, MixColor(ColDanger, ColIvory, 0.24f + 0.12f * Pulse), TitleS, 0, true, Alpha);
	TArray<FRichRun> Runs;
	BuildPromptRuns(TEXT("近火源取暖，或按 R 进食"), Runs);
	float AS = ActionS;
	float KS = KeyS;
	const float AW0 = MeasureRichRuns(Ui, Runs, AS, KS);
	if (AW0 > MidW)
	{
		const float Fit = FMath::Max(0.68f, MidW / FMath::Max(1.0f, AW0));
		AS *= Fit;
		KS *= Fit;
	}
	DrawRichRuns(Ui, Runs, TX, BodyY + TitleLH + 2.0f * U, AS, KS, ColIvoryDim, ColGoldText, ColGoldText, Alpha * 0.97f, 0);

	// 底部：剩余时间条（6 秒刻度）
	const float BX0 = X + PadX;
	const float BX1 = X + W - PadX;
	const float BW = BX1 - BX0;
	const float BY = BodyY + BodyH + BarGap;
	const float Frac = Clamp01(GM->GetRescueRemaining() / 6.0f);
	Ui.Line(BX0, BY, BX1, BY, ColOutline, 4.4f, 0.34f * Alpha);
	Ui.Line(BX0, BY, BX1, BY, ColIvoryDim, 2.0f, 0.26f * Alpha);
	for (int32 I = 1; I < 6; ++I)
	{
		const float TXt = BX0 + BW * static_cast<float>(I) / 6.0f;
		Ui.Line(TXt, BY - 2.4f * U, TXt, BY + 2.4f * U, ColIvoryDim, 0.8f, 0.32f * Alpha);
	}
	if (Frac > 0.004f)
	{
		const float Fx1 = BX0 + BW * Frac;
		Ui.Line(BX0, BY, Fx1, BY, MixColor(ColDanger, ColGoldBright, 0.3f * Pulse), 2.8f, 0.98f * Alpha);
		Ui.Glow(Fx1, BY, 16.0f * U, 16.0f * U, 0.34f * Alpha, ColDanger);
		Ui.Disc(Fx1, BY, 3.6f * U, ColInkDeep, 0.88f * Alpha);
		Ui.Disc(Fx1, BY, 2.1f * U, MixColor(ColDanger, ColIvory, 0.3f), 0.99f * Alpha);
	}
	return Top - 5.0f * U;
}

// ============================================================================
// 普通 HUD：巨摆节律（按危险度分段的波形 + 标记指针 + 状态行；返回顶边 Y）
// ============================================================================
float DrawPendulum(FUI& Ui, const AThreeBodyGameMode* GM, float BottomY, float Alpha)
{
	if (Alpha <= 0.01f) return BottomY;
	const float U = Ui.U;
	const float W = FMath::Min(440.0f * U, Ui.SW * 0.46f);
	const float PadX = 16.0f * U;
	const float TitleS = 0.92f * U;
	const float Row3S = 0.88f * U;
	const float TitleLH = Ui.LineHeight(TitleS);
	const float Row3LH = Ui.LineHeight(Row3S);
	const float TopPad = 8.0f * U;
	const float PlotH = 28.0f * U;
	const float BottomPad = 8.0f * U;
	const float H = TopPad + TitleLH + 5.0f * U + PlotH + 5.0f * U + Row3LH + BottomPad;
	const float X = (Ui.SW - W) * 0.5f;
	const float Top = BottomY - H;
	const float Danger = FMath::Clamp(GM->GetPendulumDanger01(), 0.0f, 1.0f);
	const float Phase = FMath::Clamp(GM->GetPendulumPhase01(), 0.0f, 1.0f);
	const float Ttc = GM->GetPendulumTimeToCenter();
	const bool bDanger = Danger > 0.55f;
	const float DangerPulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 6.0f);
	const FLinearColor DC = bDanger ? ColDanger : ColCyan;

	DrawHudScrim(Ui, X, Top, W, H, 16.0f * U, Alpha * 0.96f);
	if (bDanger)
	{
		Ui.Line(X + PadX, Top + 1.0f * U, X + W - PadX, Top + 1.0f * U, ColDanger, 1.1f, 0.62f * DangerPulse * Alpha);
	}

	// 标题行
	const float Row1Y = Top + TopPad;
	Ui.Diamond(X + PadX + 3.5f * U, Row1Y + TitleLH * 0.5f, 2.2f * U, bDanger ? ColDanger : ColGoldBright, 0.85f, 0.9f * Alpha);
	Ui.TextBold(TEXT("巨摆律 · 十三座同相"), X + PadX + 11.0f * U, Row1Y, ColGoldText, TitleS, 0, true, 0.96f * Alpha);
	const FString TtcStr = FString::Printf(TEXT("距中线 %.1f 秒"), Ttc);
	Ui.TextBold(TtcStr, X + W - PadX, Row1Y + (TitleLH - Ui.LineHeight(0.90f * U)) * 0.5f, bDanger ? ColDanger : ColIvory, 0.90f * U, 2, true, 0.97f * Alpha);

	// 波形区
	const float X0 = X + PadX + 2.0f * U;
	const float X1 = X + W - PadX - 2.0f * U;
	const float PlotW = X1 - X0;
	const float BaseY = Row1Y + TitleLH + 5.0f * U + PlotH * 0.5f;
	const float Amp = 8.4f * U;
	Ui.Line(X0, BaseY, X1, BaseY, ColOutline, 3.4f, 0.28f * Alpha);
	Ui.Line(X0, BaseY, X1, BaseY, ColIvoryDim, 1.0f, 0.32f * Alpha);
	for (int32 I = 1; I < 24; ++I)
	{
		const float TX = X0 + PlotW * static_cast<float>(I) / 24.0f;
		Ui.Line(TX, BaseY - 1.5f * U, TX, BaseY + 1.5f * U, ColIvoryDim, 0.75f, 0.28f * Alpha);
	}
	Ui.Dashed(X0, BaseY - Amp * 0.45f, X1, BaseY - Amp * 0.45f, ColDanger, 0.8f, 4.0f * U, 4.0f * U, 0.36f * Alpha);
	Ui.Dashed(X0, BaseY + Amp * 0.45f, X1, BaseY + Amp * 0.45f, ColDanger, 0.8f, 4.0f * U, 4.0f * U, 0.30f * Alpha);

	// 正弦波：暗色垫线 + 按危险度分段着色（安全冷青 / 临界金 / 危险珊瑚）
	FVector2D Prev(X0, BaseY);
	for (int32 I = 1; I <= 48; ++I)
	{
		const float P = static_cast<float>(I) / 48.0f;
		const FVector2D Q(X0 + PlotW * P, BaseY - FMath::Sin(P * 2.0f * PI) * Amp);
		Ui.Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(Q.X), static_cast<float>(Q.Y), ColOutline, 3.0f, 0.28f * Alpha);
		Prev = Q;
	}
	Prev = FVector2D(X0, BaseY);
	for (int32 I = 1; I <= 48; ++I)
	{
		const float P = static_cast<float>(I) / 48.0f;
		const float PMid = (static_cast<float>(I) - 0.5f) / 48.0f;
		const float SinMid = FMath::Abs(FMath::Sin(PMid * 2.0f * PI));
		const float LocalDanger = 1.0f - FMath::Min(1.0f, SinMid / 0.60f);
		const FLinearColor SegC = LocalDanger > 0.55f ? ColDanger : (LocalDanger > 0.05f ? ColWarn : ColCyan);
		const FVector2D Q(X0 + PlotW * P, BaseY - FMath::Sin(P * 2.0f * PI) * Amp);
		Ui.Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(Q.X), static_cast<float>(Q.Y), SegC, 1.55f, (bDanger ? 0.96f : 0.84f) * Alpha);
		Prev = Q;
	}

	// 当前相位指针
	const float MarkerX = X0 + PlotW * Phase;
	const float MarkerY = BaseY - FMath::Sin(Phase * 2.0f * PI) * Amp;
	Ui.Line(MarkerX, BaseY - Amp - 3.5f * U, MarkerX, BaseY + Amp + 3.5f * U, ColOutline, 2.8f, 0.30f * Alpha);
	Ui.Line(MarkerX, BaseY - Amp - 3.5f * U, MarkerX, BaseY + Amp + 3.5f * U, DC, 1.1f, 0.78f * Alpha);
	Ui.Glow(MarkerX, MarkerY, 22.0f * U, 22.0f * U, 0.28f * Alpha, DC);
	Ui.Disc(MarkerX, MarkerY, 6.0f * U, ColInkDeep, 0.92f * Alpha);
	Ui.Ring(MarkerX, MarkerY, 4.6f * U, DC, 1.4f, 0.99f * Alpha, 16);
	Ui.Disc(MarkerX, MarkerY, 1.8f * U, DC, 0.99f * Alpha);

	// 状态行
	const float Row3Y = Row1Y + TitleLH + 5.0f * U + PlotH + 5.0f * U;
	if (bDanger) Ui.Glow(X + PadX + 4.0f * U, Row3Y + Row3LH * 0.5f, 18.0f * U, 18.0f * U, 0.24f * DangerPulse * Alpha, DC);
	Ui.Disc(X + PadX + 4.0f * U, Row3Y + Row3LH * 0.5f, 2.7f * U, DC, (bDanger ? DangerPulse : 1.0f) * 0.96f * Alpha);
	const FString State = bDanger ? TEXT("危险 · 摆球过中线，退至巡道") : TEXT("安全间隙 · 目标至少 2.2 秒");
	const float StateS = Ui.FitScale(State, Row3S, W - PadX * 2.0f - 14.0f * U, 0.68f * U);
	Ui.Text(State, X + PadX + 13.0f * U, Row3Y, DC, StateS, 0, true, 0.97f * Alpha);
	return Top;
}

// ============================================================================
// 普通 HUD：左下“行记”对话/履迹条（位于生命面板上方；新条目自上而下衔接，旧句短暂回声）
// Pulse 来自 DrawHUD 的 JournalPulse（1 → 0）；HideAlpha 在失温求援时淡出以让出危机焦点。
// ============================================================================
void DrawChronicle(FUI& Ui, const AThreeBodyGameMode* GM, float BottomY, float Pulse, float HideAlpha)
{
	const float Alpha = Clamp01(HideAlpha);
	if (Alpha <= 0.01f) return;
	const FString Latest = GM->GetJournalLine(0);
	if (Latest.IsEmpty()) return;
	const FString Prev = GM->GetJournalLine(1);
	const float U = Ui.U;
	const float X = HudSideMargin * U;
	const float W = FMath::Min(Ui.SW * 0.27f, 420.0f * U);
	const float Scale = 0.86f * U;
	const float Indent = 14.0f * U;
	const float LH = Ui.LineHeight(Scale);
	const float Step = LH + 1.8f * U;
	const float P = Clamp01(Pulse);
	const bool bHasPrev = !Prev.IsEmpty();
	const TArray<FString> Lines = Ui.WrapLines(Latest, W - Indent, Scale, 2);
	const float CurH = Lines.Num() > 0 ? static_cast<float>(Lines.Num()) * Step - 1.8f * U : 0.0f;
	if (CurH <= 0.0f) return;
	const float EchoS = 0.80f * U;
	const float EchoStep = Ui.LineHeight(EchoS) + 3.0f * U;
	const float CurTop = BottomY - CurH;
	const float BlockTop = CurTop - (bHasPrev ? EchoStep + 4.0f * U : 0.0f);
	const float BlockH = CurH + (bHasPrev ? EchoStep + 4.0f * U : 0.0f);
	const float NewA = bHasPrev ? Clamp01((1.0f - P) / 0.24f) : 1.0f;
	const float EchoA = bHasPrev ? P * 0.46f : 0.0f;

	// 羽化暗底（只压住文字区，不挡人物；回声不可见时底也收窄到当前行）
	const float ScrimTop = (bHasPrev && EchoA > 0.01f) ? BlockTop : CurTop;
	const float ScrimH = (CurTop + CurH) - ScrimTop;
	Ui.Glow(X + W * 0.45f, ScrimTop + ScrimH * 0.5f, W * 1.14f, FMath::Max(40.0f * U, ScrimH * 2.5f + 12.0f * U), 0.20f * Alpha, ColInkDeep);
	Ui.SoftBox(X - 10.0f * U, ScrimTop - 4.0f * U, W + 14.0f * U, ScrimH + 8.0f * U, 12.0f * U, ColInkDeep, 0.26f * Alpha);

	// 左侧行记细线 + 冷青菱形（与舆图日志同符号）
	const float LineX = X + 3.0f * U;
	Ui.Line(LineX, ScrimTop + 2.0f * U, LineX, CurTop - 2.0f * U, ColCyan, 0.85f, (0.30f + 0.30f * P) * Alpha);
	Ui.Line(LineX, CurTop + 2.0f * U, LineX, CurTop + FMath::Max(CurH - 2.0f * U, LH * 0.5f + 2.0f * U), ColGold, 0.95f, (0.42f + 0.30f * P) * Alpha);
	Ui.Diamond(LineX, CurTop + LH * 0.5f, 3.0f * U, ColCyan, 0.85f, (0.78f + 0.20f * P) * Alpha * FMath::Max(NewA, 0.25f));
	Ui.Disc(LineX, CurTop + LH * 0.5f, 1.3f * U, ColCyan, 0.92f * Alpha * FMath::Max(NewA, 0.25f));

	// 上一条回声：更新瞬间出现在当前行上方，淡出并上飘，交代对话衔接
	if (bHasPrev && EchoA > 0.01f)
	{
		const FString Echo = Ui.Ellipsize(Prev, W - Indent, EchoS);
		const float Slide = (1.0f - P) * 4.0f * U;
		Ui.Text(Echo, X + Indent, CurTop - EchoStep - Slide, ColIvoryDim, EchoS, 0, true, EchoA * Alpha);
	}
	// 当前行：新条目自下而上滑入
	if (NewA > 0.01f)
	{
		const float SlideIn = bHasPrev ? Clamp01((P - 0.76f) / 0.24f) * 5.0f * U : 0.0f;
		for (int32 I = 0; I < Lines.Num(); ++I)
		{
			Ui.Text(Lines[I], X + Indent, CurTop + static_cast<float>(I) * Step + SlideIn, ColIvory, Scale, 0, true, 0.94f * Alpha * NewA);
		}
	}
}

// ============================================================================
// 普通 HUD：右下常驻键位（M 舆图 + 次要 H 隐界；完整键位表仍在舆图页脚）
// ============================================================================
void DrawKeyHints(FUI& Ui)
{
	const float U = Ui.U;
	const float RX = Ui.SW - HudSideMargin * U;
	const float Bottom = Ui.SH - 12.0f * U;
	const float KeyScale = 0.76f * U;
	const float LblScale = 0.84f * U;
	const float KH = Ui.KeyCapHeight(KeyScale);
	const float RowTop = Bottom - KH;

	const FString Key1 = TEXT("M");
	const FString Lbl1 = TEXT("舆图");
	const float K1W = Ui.KeyCapWidth(Key1, KeyScale);
	const float L1W = static_cast<float>(Ui.Measure(Lbl1, LblScale).X);
	const FString Key2 = TEXT("H");
	const FString Lbl2 = TEXT("隐界");
	const float Key2Scale = 0.70f * U;
	const float Lbl2Scale = 0.76f * U;
	const float K2W = Ui.KeyCapWidth(Key2, Key2Scale);
	const float K2H = Ui.KeyCapHeight(Key2Scale);
	const float L2W = static_cast<float>(Ui.Measure(Lbl2, Lbl2Scale).X);
	const float GapKeyLbl = 4.0f * U;
	const float GapGroup = 12.0f * U;
	const float W1 = K1W + GapKeyLbl + L1W;
	const float W2 = K2W + GapKeyLbl + L2W;
	const float TotalW = W1 + GapGroup + W2;
	const float X0 = RX - TotalW;

	Ui.Glow(RX - TotalW * 0.5f + 2.0f * U, RowTop + KH * 0.5f, TotalW + 64.0f * U, 56.0f * U, 0.42f, ColInkDeep);
	// 主键 M 舆图
	Ui.KeyCap(X0, RowTop, Key1, ColGoldText, KeyScale, 0.98f);
	Ui.Text(Lbl1, X0 + K1W + GapKeyLbl, RowTop + (KH - Ui.LineHeight(LblScale)) * 0.5f, ColIvory, LblScale, 0, true, 0.96f);
	// 次键 H 隐界
	Ui.Disc(X0 + W1 + GapGroup * 0.5f, RowTop + KH * 0.5f, 1.2f * U, ColIvoryDim, 0.45f);
	const float X2 = X0 + W1 + GapGroup;
	Ui.KeyCap(X2, RowTop + (KH - K2H) * 0.5f, Key2, ColIvoryDim, Key2Scale, 0.86f);
	Ui.Text(Lbl2, X2 + K2W + GapKeyLbl, RowTop + (KH - Ui.LineHeight(Lbl2Scale)) * 0.5f, ColIvoryDim, Lbl2Scale, 0, true, 0.82f);
}

// ============================================================================
// 普通 HUD：危机边缘氛围（低透明四角/底缘暗涌；只在失温/低体温/高热时出现，不挡视线）
// ============================================================================
void DrawCrisisAtmosphere(FUI& Ui, const AThreeBodyGameMode* GM)
{
	const float Warmth = GM->GetWarmth();
	const float Heat = GM->GetHeat();
	const float Rescue = GM->GetRescueRemaining();
	float Strength = 0.0f;
	FLinearColor C = ColDanger;
	if (Rescue > 0.0f)
	{
		C = ColDanger;
		Strength = 0.20f * (0.82f + 0.18f * FMath::Sin(Ui.Time * 6.2f));
	}
	else if (Warmth < 25.0f)
	{
		C = ColDanger;
		Strength = 0.12f * Clamp01((25.0f - Warmth) / 25.0f) * (0.78f + 0.22f * FMath::Sin(Ui.Time * 4.4f));
	}
	else if (Heat > 65.0f)
	{
		C = ColWarn;
		Strength = 0.14f * Clamp01((Heat - 65.0f) / 35.0f) * (0.80f + 0.20f * FMath::Sin(Ui.Time * 5.0f));
	}
	if (Strength <= 0.004f) return;
	const float SW = Ui.SW;
	const float SH = Ui.SH;
	Ui.Glow(0.0f, 0.0f, SW * 0.52f, SH * 0.62f, Strength, C);
	Ui.Glow(SW, 0.0f, SW * 0.52f, SH * 0.62f, Strength, C);
	Ui.Glow(0.0f, SH, SW * 0.44f, SH * 0.50f, Strength * 0.82f, C);
	Ui.Glow(SW, SH, SW * 0.44f, SH * 0.50f, Strength * 0.82f, C);
	Ui.Glow(SW * 0.5f, SH * 1.02f, SW * 0.88f, SH * 0.30f, Strength * 0.58f, C);
}
