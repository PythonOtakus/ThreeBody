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

// UI text lives in managed TextRules; native only lays out and rasterizes it.
FString UiLabel(const TCHAR* Key)
{
	static TMap<FString, FString> Cache;
	static uint32 Version=0;
	if (Version!=TBLoc::Generation()) { Cache.Reset(); Version=TBLoc::Generation(); }
	if (const FString* Found = Cache.Find(Key)) return *Found;
	auto Request = MakeShared<FJsonObject>();
	Request->SetStringField(TEXT("mode"), TEXT("key"));
	Request->SetStringField(TEXT("key"), Key);
	FString Reply;
	if (FThreeBodyFireRulesBridge::QueryGameplay(TEXT("text"), Request, Reply) && !Reply.IsEmpty())
	{
		Cache.Add(Key, Reply);
		return Reply;
	}
	UE_LOG(LogThreeBody, Warning, TEXT("[HUD] missing managed text key %s"), Key);
	Cache.Add(Key, FString());
	return FString();
}

inline FString UiInt(int32 Value) { return FString::FromInt(Value); }
inline FString UiTextArg(const TCHAR* Value) { return FString(Value ? Value : TEXT("")); }
inline FString UiTextArg(const FString& Value) { return Value; }
inline FString UiFixed0(double Value)
{
	const int64 Rounded = static_cast<int64>(Value >= 0.0 ? Value + 0.5 : Value - 0.5);
	return FString::Printf(TEXT("%lld"), Rounded);
}
inline FString UiFixed1(double Value)
{
	const bool bNeg = Value < 0.0;
	const int64 Rounded = static_cast<int64>(FMath::Abs(Value) * 10.0 + 0.5);
	FString Out = FString::FromInt(static_cast<int32>(Rounded / 10)) + TEXT(".") + FString::FromInt(static_cast<int32>(Rounded % 10));
	return bNeg ? TEXT("-") + Out : Out;
}
inline FString UiFixed2(double Value)
{
	const bool bNeg = Value < 0.0;
	const int64 Rounded = static_cast<int64>(FMath::Abs(Value) * 100.0 + 0.5);
	const int32 Frac = static_cast<int32>(Rounded % 100);
	FString Out = FString::FromInt(static_cast<int32>(Rounded / 100)) + TEXT(".") + (Frac < 10 ? TEXT("0") : TEXT("")) + FString::FromInt(Frac);
	return bNeg ? TEXT("-") + Out : Out;
}
inline FString UiFormat(const FString& Template, TArray<FString> Values)
{
	FString Out;
	Out.Reserve(Template.Len() + 32);
	int32 ArgIndex = 0;
	const int32 Len = Template.Len();
	for (int32 I = 0; I < Len; ++I)
	{
		const TCHAR C = Template[I];
		if (C != TEXT('%') || I + 1 >= Len)
		{
			Out.AppendChar(C);
			continue;
		}
		if (Template[I + 1] == TEXT('%'))
		{
			Out.AppendChar(TEXT('%'));
			++I;
			continue;
		}
		int32 J = I + 1;
		while (J < Len && !FChar::IsAlpha(Template[J])) ++J;
		if (J >= Len) break;
		if (ArgIndex < Values.Num()) Out += Values[ArgIndex++];
		I = J;
	}
	return Out;
}

// A single scoped snapshot feeds the normal overlay and the atlas during DrawHUD.
struct FManagedDisplay
{
	int32 Mask = 0;
	FString Tone, Status, Fire, Next, Tip, Swing;
	bool Has(int32 Bit) const { return (Mask & Bit) != 0; }
};
FManagedDisplay DisplayFrame;
FManagedDisplay QueryDisplay(AThreeBodyGameMode* GM, AThreeBodyCharacter* Hero)
{
	const auto& B = GM->GetFireWarmthBreakdown();
	const FVector P = Hero->GetActorLocation() * .01;
	const float Dx = static_cast<float>(P.X) - ThreeBodyWorldData::Fires[0].X;
	const float Dy = static_cast<float>(P.Y) - ThreeBodyWorldData::Fires[0].Z;
	auto Input = MakeShared<FJsonObject>();
	Input->SetNumberField(TEXT("sky"), static_cast<int32>(GM->GetSky()));
	Input->SetNumberField(TEXT("rescue"), GM->GetRescueRemaining());
	Input->SetNumberField(TEXT("heat"), GM->GetHeat());
	Input->SetNumberField(TEXT("warmth"), GM->GetWarmth());
	Input->SetNumberField(TEXT("x"), P.X);
	Input->SetNumberField(TEXT("y"), P.Y);
	Input->SetNumberField(TEXT("region"), GM->GetCurrentRegion());
	Input->SetNumberField(TEXT("fireDistance2"), Dx*Dx + Dy*Dy);
	Input->SetNumberField(TEXT("danger"), GM->GetPendulumDanger01());
	Input->SetNumberField(TEXT("wood"), GM->GetWoodCount());
	Input->SetNumberField(TEXT("required"), FFirePlayState::RequiredWood);
	Input->SetNumberField(TEXT("thaw"), GM->GetThaw());
	Input->SetBoolField(TEXT("shade"), GM->IsInShade());
	Input->SetBoolField(TEXT("covered"), GM->IsHeadCovered());
	Input->SetBoolField(TEXT("flying"), Hero->IsFlying());
	Input->SetBoolField(TEXT("near"), B.bNearB);
	Input->SetBoolField(TEXT("back"), B.bBackToFire);
	Input->SetBoolField(TEXT("crouched"), B.bCrouched);
	Input->SetBoolField(TEXT("leeward"), B.bLeeward);
	Input->SetBoolField(TEXT("lock"), GM->IsFireStriking());
	FString Reply;
	TArray<FString> Parts;
	int32 Mask;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("display"), Input, Reply)
		|| Reply.ParseIntoArray(Parts,TEXT("|"),false)!=7
		|| !LexTryParseString(Mask,*Parts[0]) || Mask<0 || Mask>511) return {};
	return {Mask,Parts[1],Parts[2],Parts[3],Parts[4],Parts[5],Parts[6]};
}

// ---- 调色：Star Wars Jedi: Fallen Order 风格（深空蓝黑 + 冰白细字 + 铜橙高亮 + 全息青蓝 + 薄荷状态条）----
// 语义沿用旧常量名，确保全 HUD/舆图/提示一次切换到统一视觉系统。
const FLinearColor ColInkDeep = ThreeBody::FromHex(0x05090F);      // 深空蓝黑底
const FLinearColor ColInk = ThreeBody::FromHex(0x0B131C);          // 半透明面板底
const FLinearColor ColOutline = ThreeBody::FromHex(0x020407);      // 描边/投影
const FLinearColor ColIvory = ThreeBody::FromHex(0xE8EEF2);        // 冰白主文字
const FLinearColor ColIvoryDim = ThreeBody::FromHex(0xC0CFDA);     // 冷灰蓝次文字
const FLinearColor ColGold = ThreeBody::FromHex(0xB9875C);         // 铜/青铜线
const FLinearColor ColGoldBright = ThreeBody::FromHex(0xF0B274);   // 琥珀高亮
const FLinearColor ColGoldText = ThreeBody::FromHex(0xE2A772);     // 暖铜文字
const FLinearColor ColCyan = ThreeBody::FromHex(0x7FD8F2);         // 全息青
const FLinearColor ColCyanDeep = ThreeBody::FromHex(0x2C7FA6);     // 深全息蓝
const FLinearColor ColPatina = ThreeBody::FromHex(0x4D9EC0);       // 蓝青节点
const FLinearColor ColGood = ThreeBody::FromHex(0x8FD9C4);         // 薄荷状态条（JFO 生命条）
const FLinearColor ColWarn = ThreeBody::FromHex(0xE5A45A);         // 橙琥珀警示
const FLinearColor ColDanger = ThreeBody::FromHex(0xE05A45);       // 珊瑚红危险
const FLinearColor ColWarmBronze = ThreeBody::FromHex(0x84563A);   // 铜影
const FLinearColor ColHolo = ThreeBody::FromHex(0x336B94);         // 靛青
const FLinearColor ColHoloCyan = ThreeBody::FromHex(0x6AD8FF);     // 全息亮青
const FLinearColor ColPanel = ThreeBody::FromHex(0x0B131C);        // 面板填充
const FLinearColor ColHairline = ThreeBody::FromHex(0x3A4A58);     // 冷灰细线
const FLinearColor ColAmber = ThreeBody::FromHex(0xE2A064);        // 铜橙强调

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
	case EThreeBodySky::Night: return ColHoloCyan;
	case EThreeBodySky::Heat: return ColAmber;
	case EThreeBodySky::Blue: return MixColor(ColHoloCyan, ColIvory, 0.35f);
	default: return ColAmber;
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

	// 1) SoftBox：锐利圆角矩形 SDF（1px 抗锯齿，非羽化），用于 JFO 风格键帽/胶囊/细边面板。
	// 9 宫格角区 24px（贴图内圆角半径 22px + 1px 内缩），中心带恒为 1。
	for (int32 Y = 0; Y < Sz; ++Y)
	{
		for (int32 X = 0; X < Sz; ++X)
		{
			const float Fx = static_cast<float>(X) + 0.5f - 32.0f;
			const float Fy = static_cast<float>(Y) + 0.5f - 32.0f;
			const float Qx = FMath::Abs(Fx) - 9.0f;
			const float Qy = FMath::Abs(Fy) - 9.0f;
			const float D = FMath::Sqrt(FMath::Square(FMath::Max(Qx, 0.0f)) + FMath::Square(FMath::Max(Qy, 0.0f)))
				+ FMath::Min(FMath::Max(Qx, Qy), 0.0f) - 22.0f;
			const float Alpha = Clamp01(0.5f - D);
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
		// Fallen Order 风格：等线（DengXian）几何无衬线，细字宽字距；缺字仍回退复合字体。
		const TCHAR* RegularCands[] = { TEXT("Dengl.ttf"), TEXT("Deng.ttf"), TEXT("msyhl.ttc"), TEXT("msyh.ttc"), TEXT("simhei.ttf"), TEXT("msjh.ttc") };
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
		const TCHAR* BoldCands[] = { TEXT("Dengb.ttf"), TEXT("msyhbd.ttc"), TEXT("simhei.ttf"), TEXT("msyh.ttc") };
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
		if (!CanDraw(Alpha) || !Canvas->Canvas || ThickPx<=0.f) return;
		const float Dx=X2-X1, Dy=Y2-Y1;
		const float Length=FMath::Sqrt(Dx*Dx+Dy*Dy);
		if (Length<.001f) return;

		// Each row stores the integral of a one-pixel filter across a stroke.
		// Use one bilinear atlas for every direction, including subpixel hairlines.
		constexpr int32 Resolution=64;
		static UTexture2D* Coverage=[]()
		{
			TArray<FColor> Pixels;
			Pixels.Reserve(Resolution*Resolution);
			for(int32 J=0;J<Resolution;++J)
			{
				const float Width=(J+1)*.125f;
				for(int32 I=0;I<Resolution;++I)
				{
					const float Distance=FMath::Abs((I+.5f)/Resolution-.5f)*(Width+2.f);
					const float Inner=FMath::Max(-Width*.5f,Distance-.5f);
					const float Outer=FMath::Min( Width*.5f,Distance+.5f);
					Pixels.Emplace(255,255,255,FMath::RoundToInt(255.f*FMath::Max(0.f,Outer-Inner)));
				}
			}
			return MakeUiShapeTexture(Pixels,Resolution,Resolution);
		}();
		FTexture* Texture=Coverage ? Coverage->GetResource() : nullptr;
		const FLinearColor Tint=Mul(C,Alpha);
		if (!Texture)
		{
			Hud->DrawLine(X1,Y1,X2,Y2,Tint,ThickPx);
			return;
		}
		const float Width=FMath::Max(.125f,ThickPx);
		const float Row=(FMath::Min(8.f,Width)*8.f-.5f)/Resolution;
		const float Extent=(Width*.5f+1.f)/Length;
		const float Nx=-Dy*Extent,Ny=Dx*Extent;
		auto* Batch=Canvas->Canvas->GetBatchedElements(FCanvas::ET_Triangle,nullptr,Texture,SE_BLEND_Translucent);
		const auto Proxy=Canvas->Canvas->GetHitProxyId();
		const int32 A=Batch->AddVertexf(FVector4f(X1-Nx,Y1-Ny,0,1),FVector2f(0,Row),Tint,Proxy);
		const int32 B=Batch->AddVertexf(FVector4f(X2-Nx,Y2-Ny,0,1),FVector2f(0,Row),Tint,Proxy);
		const int32 D=Batch->AddVertexf(FVector4f(X1+Nx,Y1+Ny,0,1),FVector2f(1,Row),Tint,Proxy);
		const int32 E=Batch->AddVertexf(FVector4f(X2+Nx,Y2+Ny,0,1),FVector2f(1,Row),Tint,Proxy);
		Batch->AddTriangle(A,B,D,Texture,SE_BLEND_Translucent);
		Batch->AddTriangle(D,B,E,Texture,SE_BLEND_Translucent);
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

	UFont* RasterFont(UFont* Base,float& Scale) const
	{
		if (!Base || Base->FontCacheType!=EFontCacheType::Runtime || Base->LegacyFontSize!=10) return Base;
		// Keep the atlas close to two source texels per screen pixel. Small CJK
		// strokes use the regular face while display titles retain the light cut.
		const bool Body=Scale<1.5f && Base!=FontBold;
		if(Body)
		{
			static UFont* Regular=MakeRuntimeChineseFont(FPlatformMisc::GetEnvironmentVariable(TEXT("WINDIR")) / TEXT("Fonts/Deng.ttf"),Base);
			if(Regular) Base=Regular;
		}
		const int32 Size=FMath::Clamp(FMath::RoundToInt(Scale*10.f)*2,12,144);
		static TMap<int32,TStrongObjectPtr<UFont>> Faces;
		auto& Face=Faces.FindOrAdd(Size+(Base==FontBold?256:Body?512:0));
		if(!Face.IsValid())
		{
			Face.Reset(NewObject<UFont>(GetTransientPackage(),NAME_None,RF_Transient));
			Face->FontCacheType=EFontCacheType::Runtime;
			Face->LegacyFontSize=Size;
			Face->LegacyFontName=Base->LegacyFontName;
			Face->GetMutableInternalCompositeFont()=Base->GetInternalCompositeFont();
		}
		Scale*=10.f/Size;
		return Face.Get();
	}

	FVector2D MeasureWith(const FString& T, float Scale, UFont* UseFont) const
	{
		if (!Hud || !UseFont || T.IsEmpty()) return FVector2D::ZeroVector;
		UseFont=RasterFont(UseFont,Scale);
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
		return FMath::Max(4.0f, static_cast<float>(Measure(UiLabel(TEXT("hud.fontSample")), Scale).Y));
	}

	/** 白字暗描边 + 轻投影；Align：0 左，1 居中，2 右。返回测量尺寸。 */
	FVector2D DrawTextEx(const FString& T, float X, float Y, const FLinearColor& C, float Scale, int32 Align, bool bShadow, float Alpha, bool bBold) const
	{
		if (!CanDraw(Alpha) || T.IsEmpty()) return FVector2D::ZeroVector;
		UFont* UseFont = (bBold && FontBold) ? FontBold : Font;
		if (!UseFont || !Canvas) return FVector2D::ZeroVector;
		UseFont=RasterFont(UseFont,Scale);
		float TW = 0.0f;
		float TH = 0.0f;
		Hud->GetTextSize(T, TW, TH, UseFont, Scale);
		float Px = X;
		if (Align == 1) Px -= TW * 0.5f;
		else if (Align == 2) Px -= TW;
		const FLinearColor Edge = Mul(ColOutline, 0.43f * Alpha);
		const FVector2D ShadowOffset(0.0f, FMath::Max(1.0f, 1.4f * U));
		Canvas->K2_DrawText(UseFont, T, FVector2D(FMath::RoundToFloat(Px), FMath::RoundToFloat(Y)), FVector2D(Scale, Scale), Mul(C, Alpha),
			0.0f, Mul(ColOutline, bShadow ? 0.69f * Alpha : 0.f), ShadowOffset, false, false, bShadow && TH>22.f, Edge);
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
		UFont* MeasureFont=RasterFont(Font,Scale);
		float W = 0.0f;
		float H = 0.0f;
		for (int32 I = 0; I < T.Len(); ++I)
		{
			FString One;
			One.AppendChar(T[I]);
			float CW = 0.0f;
			float CH = 0.0f;
			Hud->GetTextSize(One, CW, CH, MeasureFont, Scale);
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
		UseFont=RasterFont(UseFont,Scale);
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
		const FLinearColor Edge = Mul(ColOutline, 0.43f * Alpha);
		const FVector2D ShadowOffset(0.0f, FMath::Max(1.0f, 1.4f * U));
		for (int32 I = 0; I < T.Len(); ++I)
		{
			FString One;
			One.AppendChar(T[I]);
			float CW = 0.0f;
			float CH = 0.0f;
			Hud->GetTextSize(One, CW, CH, UseFont, Scale);
			Canvas->K2_DrawText(UseFont, One, FVector2D(FMath::RoundToFloat(CurX), FMath::RoundToFloat(Y)), FVector2D(Scale, Scale), Mul(C, Alpha),
				0.0f, Mul(ColOutline, bShadow ? 0.69f * Alpha : 0.f), ShadowOffset, false, false, bShadow && CH>22.f, Edge);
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
		return FMath::Max(19.0f * U, static_cast<float>(MeasureBold(Key, Scale).X) + 12.0f * U);
	}

	float KeyCapHeight(float Scale) const
	{
		return LineHeight(Scale) + 3.5f * U;
	}

	/** Text bounds include font leading. Centre the visible ink, not the line box. */
	float KeyCap(float X,float Y,const FString& Key,const FLinearColor&,float Scale,float Alpha=1.f,float BoxH=0.f,float BoxW=0.f) const
	{
		const float W=BoxW>0 ? BoxW : KeyCapWidth(Key,Scale);
		const float H=BoxH>0 ? BoxH : KeyCapHeight(Scale);
		const float Left=FMath::RoundToFloat(X),Top=FMath::RoundToFloat(Y);
		const float Width=FMath::RoundToFloat(W),Height=FMath::RoundToFloat(H);
		Pill(Left,Top,Width,Height,FMath::Min(4.f*U,Height*.23f),FLinearColor::White,Alpha);
		const auto Bounds=MeasureBold(Key,Scale);
		const float Fit=Scale*FMath::Min(1.f,(Width-4*U)/FMath::Max(1.f,float(Bounds.X)));
		TextBold(Key,Left+Width*.5f,Top+Height*.5f-6.8f*Fit,ColInkDeep,Fit,1,false,Alpha);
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

// ============================================================================
// JFO 视觉系统通用装饰：几何字形条（对应参考图地名下的小符号行）、天体仪背景线、锐利描边面板
// ============================================================================
// ============================================================================
// 《三体》母题：八卦/六十四卦爻象字形条（周文王青铜剑刻卦的界面转译，替代通用 Aurebesh 风几何条）
// ============================================================================
void DrawGlyphStrip(const FUI& Ui, float X, float Y, float W, float H, int32 Seed, const FLinearColor& C, float Alpha = 1.0f)
{
	if (!Ui.CanDraw(Alpha) || W <= 2.0f || H <= 1.5f) return;
	const float U = Ui.U;
	const float CellW = FMath::Max(6.0f * U, H * 1.42f);
	const int32 Cells = FMath::Clamp(FMath::FloorToInt(W / (CellW + 4.0f * U)), 4, 16);
	const float Step = W / static_cast<float>(Cells);
	const float RowH = H / 3.0f;
	const float Thick = FMath::Max(0.72f, FMath::Min(1.05f * U, RowH * 0.52f));
	const float BarW = FMath::Min(Step * 0.62f, CellW);
	const int32 Base = (Seed % 8 + 8) % 8;
	for (int32 I = 0; I < Cells; ++I)
	{
		// 八卦：乾☰ 兑☱ 离☲ 震☳ 巽☴ 坎☵ 艮☶ 坤☷（从上到下三爻，实线=阳，断线=阴）
		const int32 Tri = (Base + I) % 8;
		static const int32 Lines[8][3] = {
			{1,1,1}, // 乾
			{0,1,1}, // 兑
			{1,0,1}, // 离
			{0,0,1}, // 震
			{1,1,0}, // 巽
			{0,1,0}, // 坎
			{1,0,0}, // 艮
			{0,0,0}  // 坤
		};
		const float Cx = X + (static_cast<float>(I) + 0.5f) * Step;
		const float A = Alpha * (0.78f + 0.20f * ThreeBody::Hash2(I * 7 + Seed, I * 3 + 2));
		for (int32 K = 0; K < 3; ++K)
		{
			const float Ly = Y + RowH * (static_cast<float>(K) + 0.5f);
			if (Lines[Tri][K])
			{
				Ui.Line(Cx - BarW * 0.5f, Ly, Cx + BarW * 0.5f, Ly, C, Thick, A);
			}
			else
			{
				const float Gap = BarW * 0.20f;
				Ui.Line(Cx - BarW * 0.5f, Ly, Cx - Gap, Ly, C, Thick, A);
				Ui.Line(Cx + Gap, Ly, Cx + BarW * 0.5f, Ly, C, Thick, A);
			}
		}
	}
}

void DrawOrreryBackdrop(const FUI& Ui, float Cx, float Cy, float R, const FLinearColor& C, float Alpha)
{
	if (!Ui.CanDraw(Alpha) || R <= 8.0f) return;
	const float U = Ui.U;
	for (int32 I = 0; I < 6; ++I)
	{
		const float Rr = R * (0.52f + 0.095f * static_cast<float>(I));
		Ui.Ring(Cx, Cy, Rr, C, 0.65f, Alpha * ((I % 2 == 0) ? 0.30f : 0.18f), 64);
	}
	Ui.Ring(Cx, Cy, R * 1.12f, C, 0.62f, Alpha * 0.18f, 72);
	for (int32 I = 0; I < 24; ++I)
	{
		const float A = static_cast<float>(I) * (2.0f * PI / 24.0f) + 0.13f;
		const float R0 = R * 0.53f;
		const float R1 = R * ((I % 3 == 0) ? 1.10f : 0.96f);
		Ui.Line(Cx + FMath::Cos(A) * R0, Cy + FMath::Sin(A) * R0, Cx + FMath::Cos(A) * R1, Cy + FMath::Sin(A) * R1,
			C, 0.6f, Alpha * ((I % 3 == 0) ? 0.16f : 0.09f));
		if (I % 2 == 0)
		{
			const float H = ThreeBody::Hash2(I, 7);
			const float Rn = R * (0.72f + 0.27f * H);
			Ui.Disc(Cx + FMath::Cos(A) * Rn, Cy + FMath::Sin(A) * Rn, ((I % 4 == 0) ? 1.8f : 1.1f) * U, C, Alpha * 0.42f);
		}
	}
	for (int32 I = 0; I < 72; ++I)
	{
		const float A = static_cast<float>(I) * (2.0f * PI / 72.0f);
		const float R0 = R * 1.12f;
		const float R1 = R0 + ((I % 6 == 0) ? 7.0f : 3.2f) * U;
		Ui.Line(Cx + FMath::Cos(A) * R0, Cy + FMath::Sin(A) * R0, Cx + FMath::Cos(A) * R1, Cy + FMath::Sin(A) * R1,
			C, 0.6f, Alpha * ((I % 6 == 0) ? 0.30f : 0.18f));
	}
}

void DrawJfoPanel(const FUI& Ui, float X, float Y, float W, float H, float Corner, float FillAlpha, const FLinearColor& Border, float BorderAlpha)
{
	if (W <= 1.0f || H <= 1.0f) return;
	const float B = FMath::Max(1.0f, 1.0f * Ui.U);
	if (Ui.CanDraw(BorderAlpha)) Ui.Plate(X, Y, W, H, Corner, Border, BorderAlpha);
	if (Ui.CanDraw(FillAlpha) && W > 2.0f * B && H > 2.0f * B)
	{
		Ui.Plate(X + B, Y + B, W - 2.0f * B, H - 2.0f * B, FMath::Max(1.0f, Corner - B), ColPanel, FillAlpha);
	}
}

// 太极阴阳双弧（火光年轮中心母题）：细线刻纹，不填重色
void DrawTaijiDisc(const FUI& Ui, float Cx, float Cy, float R, const FLinearColor& C, float Alpha = 1.0f)
{
	if (!Ui.CanDraw(Alpha) || R <= 2.0f) return;
	Ui.Ring(Cx, Cy, R, C, 0.95f, Alpha * 0.84f, 40);
	Ui.Ring(Cx, Cy, R * 0.90f, C, 0.62f, Alpha * 0.30f, 32);
	Ui.Arc(Cx, Cy - R * 0.5f, R * 0.5f, Deg(-90.0f), Deg(90.0f), C, 0.95f, Alpha * 0.86f, 18);
	Ui.Arc(Cx, Cy + R * 0.5f, R * 0.5f, Deg(90.0f), Deg(270.0f), C, 0.95f, Alpha * 0.86f, 18);
	Ui.Disc(Cx, Cy - R * 0.5f, R * 0.115f, C, Alpha * 0.86f);
	Ui.Ring(Cx, Cy + R * 0.5f, R * 0.15f, C, 0.8f, Alpha * 0.86f, 14);
	Ui.Disc(Cx, Cy + R * 0.5f, R * 0.05f, C, Alpha * 0.7f);
}

// 五层流沙刻度：目标/观星/求援/失温倒计时统一用“分层流沙”而非圆点胶囊
void DrawSandPips(const FUI& Ui, float X, float Y, float W, float H, float Frac, int32 Layers, const FLinearColor& On, const FLinearColor& Off, float Alpha = 1.0f)
{
	if (!Ui.CanDraw(Alpha) || W <= 2.0f || H <= 0.5f) return;
	const int32 N = FMath::Clamp(Layers, 1, 8);
	const float Gap = FMath::Max(1.8f * Ui.U, H * 0.9f);
	const float CellW = FMath::Max(1.0f, (W - Gap * static_cast<float>(N - 1)) / static_cast<float>(N));
	const float F = Clamp01(Frac) * static_cast<float>(N);
	for (int32 I = 0; I < N; ++I)
	{
		const float Cx0 = X + static_cast<float>(I) * (CellW + Gap);
		Ui.Rect(Off, Cx0, Y, CellW, H, 0.52f * Alpha);
		const float Fill = Clamp01(F - static_cast<float>(I));
		if (Fill > 0.02f)
		{
			Ui.Rect(On, Cx0, Y, FMath::Max(H, CellW * Fill), H, 0.96f * Alpha);
		}
	}
}

// 左下生存列宽度：与提示/字幕安全区共用同一公式，改版后避免互相覆盖
float VitalsColumnWidth(const FUI& Ui)
{
	return FMath::Clamp(Ui.SW * 0.25f, 244.0f * Ui.U, 330.0f * Ui.U);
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
	// JFO 无衬底：只用极低透明冷黑柔光托住文字可读性，不再画圆角卡片。
	if (!Ui.CanDraw(Alpha) || W <= 0.0f || H <= 0.0f) return;
	Ui.Glow(X + W * 0.5f, Y + H * 0.5f, W * 1.42f, H * 2.35f, 0.30f * Alpha, ColInkDeep);
}

/** 右下常驻键位（M 舆图 · H 隐界）的总宽；键位绘制与字幕安全区共用。 */
float HudKeyHintsWidth(const FUI& Ui)
{
	const float U = Ui.U;
	const float K1W = Ui.KeyCapWidth(TEXT("M"), 0.76f * U);
	const float L1W = static_cast<float>(Ui.Measure(UiLabel(TEXT("hud.key.map")), 0.84f * U).X);
	const float K2W = Ui.KeyCapWidth(TEXT("H"), 0.70f * U);
	const float L2W = static_cast<float>(Ui.Measure(UiLabel(TEXT("hud.key.hide")), 0.76f * U).X);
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
			// A letter immediately followed by its region name is a map label.
			if(Ch>=TEXT('A') && Ch<=TEXT('H') && S.Mid(I+1).TrimStart().StartsWith(TBLoc::World(TEXT("region"),ThreeBodyWorldData::Regions[Ch-TEXT('A')].Key,TEXT("name"))))
			{
				Buf.AppendChar(Ch);
				continue;
			}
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
bool ExtractObjectiveProgress(const FString& Text, int32& OutN, int32& OutM)
{
	static FString Last;
	static int32 N=0, M=0;
	static double Until=0;
	const double Now=FPlatformTime::Seconds();
	if (Text!=Last || Now>=Until)
	{
		auto Request=MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("text"),Text);
		FString Response, Value, Max;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("progress"),Request,Response)
			|| !Response.Split(TEXT("|"),&Value,&Max) || !LexTryParseString(N,*Value)
			|| !LexTryParseString(M,*Max)) return false;
		Last=Text;
		Until=Now+1.;
	}
	OutN=N;
	OutM=M;
	return M>0 && N>=0 && N<=M;
}

int32 ManagedWaypoint(const AThreeBodyGameMode* GM, const FVector& Position, bool Ordered)
{
	using namespace ThreeBodyWorldData;
	if (!GM) return INDEX_NONE;
	static TArray<TSharedPtr<FJsonValue>> Coordinates;
	if (Coordinates.IsEmpty())
	{
		for (int32 I=0; I<NumRegions; ++I)
		{
			const auto& Location=Regions[I];
			Coordinates.Add(MakeShared<FJsonValueNumber>(Location.X));
			Coordinates.Add(MakeShared<FJsonValueNumber>(Location.Z));
		}
	}
	struct FSample { int32 Region=-2, Visited=-1, Result=-1; double Until=0; FVector Pos=FVector::ZeroVector; };
	static FSample Cache[2];
	auto& Entry=Cache[Ordered?1:0];
	const double Now=FPlatformTime::Seconds();
	if (Entry.Region==GM->GetCurrentRegion() && Entry.Visited==GM->GetVisitedMask()
		&& Now<Entry.Until && FVector::DistSquared2D(Entry.Pos,Position)<10000.) return Entry.Result;
	auto Request=MakeShared<FJsonObject>();
	Request->SetBoolField(TEXT("ordered"),Ordered);
	Request->SetNumberField(TEXT("current"),GM->GetCurrentRegion());
	Request->SetNumberField(TEXT("visited"),GM->GetVisitedMask());
	Request->SetNumberField(TEXT("x"),Position.X*.01);
	Request->SetNumberField(TEXT("z"),Position.Y*.01);
	Request->SetArrayField(TEXT("points"),Coordinates);
	FString Reply;
	int32 Index;
	if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("waypoint"),Request,Reply)
		|| !LexTryParseString(Index,*Reply) || Index< -1 || Index>=NumRegions) return INDEX_NONE;
	Entry={GM->GetCurrentRegion(),GM->GetVisitedMask(),Index,Now+.15,Position};
	return Index;
}

int32 NextRegionByOrder(const AThreeBodyGameMode* GM) { return ManagedWaypoint(GM,FVector::ZeroVector,true); }
int32 PickWaypointRegion(const AThreeBodyGameMode* GM,const FVector& HeroLocCm) { return ManagedWaypoint(GM,HeroLocCm,false); }

// ============================================================================
// 普通 HUD：三体天象仪（三条轨道 + 三颗太阳 + 十三刻度；显示“乱纪元 · 暮 / 恒纪元 · 蓝日”）
// ============================================================================
float DrawSundial(FUI& Ui, const AThreeBodyGameMode* GM, const AThreeBodyCharacter* Hero)
{
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	const float Top = (OverlayPlan.HudTopMargin-7.f) * U;
	const EThreeBodySky Sky = GM->GetSky();
	const FLinearColor SkyC = SkyTone(Sky);
	const float OrbitCx = Cx - 46.0f * U;
	const float Ecy = Top + 35.0f * U;
	Ui.Glow(OrbitCx, Ecy, 190.0f * U, 104.0f * U, 0.42f, ColInkDeep);

	const float Rx[3] = { 56.0f * U, 47.0f * U, 38.0f * U };
	const float Ry[3] = { 21.0f * U, 26.0f * U, 15.0f * U };
	const float RotDeg[3] = { -14.0f, 22.0f, -4.0f };
	const FLinearColor OrbitC[3] = { ColHairline, ColPatina, ColHoloCyan };
	const float OrbitA[3] = { 0.59f, 0.36f, 0.22f };
	for (int32 I = 0; I < 3; ++I)
	{
		const float Rot = Deg(RotDeg[I]);
		const float Cr = FMath::Cos(Rot);
		const float Sr = FMath::Sin(Rot);
		FVector2D Prev(0.0f, 0.0f);
		for (int32 K = 0; K <= 48; ++K)
		{
			const float Ang = static_cast<float>(K) * (2.0f * PI / 48.0f);
			const float Ex = FMath::Cos(Ang) * Rx[I];
			const float Ey = FMath::Sin(Ang) * Ry[I];
			const FVector2D P(OrbitCx + Ex * Cr - Ey * Sr, Ecy + Ex * Sr + Ey * Cr);
			if (K > 0)
			{
				Ui.Line(static_cast<float>(Prev.X), static_cast<float>(Prev.Y), static_cast<float>(P.X), static_cast<float>(P.Y), OrbitC[I], 0.78f, OrbitA[I]);
			}
			Prev = P;
		}
	}
	// 十三刻度弧（下沿）
	for (int32 I = 0; I <= 12; ++I)
	{
		const float A = Deg(204.0f + 132.0f * static_cast<float>(I) / 12.0f);
		const bool bMajor = (I % 3 == 0);
		const float R0 = 47.0f * U;
		const float R1 = R0 + (bMajor ? 5.0f : 2.7f) * U;
		Ui.Line(OrbitCx + FMath::Cos(A) * R0 * 1.10f, Ecy + FMath::Sin(A) * R0 * 0.68f,
			OrbitCx + FMath::Cos(A) * R1 * 1.10f, Ecy + FMath::Sin(A) * R1 * 0.68f,
			bMajor ? ColIvory : ColHairline, bMajor ? 0.9f : 0.72f, bMajor ? 0.82f : 0.62f);
	}
	// 三颗太阳
	const FLinearColor SunC[3] = { SkyC, MixColor(ColIvory, ColHoloCyan, 0.40f), ColAmber };
	const float Spd[3] = { 0.42f, -0.27f, 0.61f };
	const float Off[3] = { 0.4f, 2.3f, 4.4f };
	for (int32 I = 0; I < 3; ++I)
	{
		const float Ang = Ui.Time * Spd[I] + Off[I] + 0.5f * static_cast<float>(Sky);
		const float Ex = FMath::Cos(Ang) * Rx[I];
		const float Ey = FMath::Sin(Ang) * Ry[I];
		const float Rot = Deg(RotDeg[I]);
		const float Px = OrbitCx + Ex * FMath::Cos(Rot) - Ey * FMath::Sin(Rot);
		const float Py = Ecy + Ex * FMath::Sin(Rot) + Ey * FMath::Cos(Rot);
		const float SR = (I == 0 ? 3.6f : 2.6f) * U;
		Ui.Glow(Px, Py, SR * 9.0f, SR * 9.0f, 0.50f, SunC[I]);
		Ui.Disc(Px, Py, SR, SunC[I], 0.99f);
		Ui.Ring(Px, Py, SR + 2.6f * U, SunC[I], 0.8f, 0.48f, 14);
	}

	// 天象纪年标签（如“乱纪元 · 暮 / 恒纪元 · 蓝日”）
	const FString Label = FString(GM->GetSkyLabel());
	const float LabelScale = 1.0f * U;
	const float LabelTrack = 1.8f * U;
	const float LabelLH = Ui.LineHeight(LabelScale);
	const float LabelX = Cx + 42.0f * U;
	const float LabelY = Ecy - LabelLH * 0.5f - 1.0f * U;
	Ui.Diamond(LabelX - 10.0f * U, Ecy - 1.0f * U, 2.5f * U, ColAmber, 0.85f, 0.92f);
	Ui.DrawTracked(Label, LabelX, LabelY, ColIvory, LabelScale, LabelTrack, 0, true, 0.96f);
	Ui.Line(LabelX, LabelY + LabelLH + 1.0f * U, LabelX + 58.0f * U, LabelY + LabelLH + 1.0f * U, ColGold, 0.85f, 0.55f);
	Ui.Disc(LabelX + 61.5f * U, LabelY + LabelLH + 1.0f * U, 1.5f * U, ColAmber, 0.72f);

	float Bottom = Ecy + 29.5f * U;
	if (Hero->IsFlying())
	{
		const float FS = 0.86f * U;
		const float KS = 0.78f * U;
		TArray<FRichRun> Runs;
		BuildPromptRuns(UiLabel(TEXT("hud.flyHint")), Runs);
		const float FY = Bottom + 3.0f * U;
		DrawRichRuns(Ui, Runs, Cx, FY, FS, KS, ColIvoryDim, ColIvoryDim, ColIvoryDim, 0.94f, 1);
		Bottom = FY + Ui.LineHeight(FS) + 2.0f * U;
	}
	return Bottom;
}

// ============================================================================
// 普通 HUD：探索导航 · 行路针（极简铜线 + 琥珀菱形 + 白键帽地标字母 + 距离）
// ============================================================================
float DrawWayfinder(FUI& Ui, const AThreeBodyGameMode* GM, const AThreeBodyCharacter* Hero, const AThreeBodyPlayerController* PC, float TopY)
{
	using namespace ThreeBodyWorldData;
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	FVector ShadePoint;
	const int32 Phase = GM->GetLocalShadeTarget(ShadePoint);
	const int32 Target = Phase ? 2 : PickWaypointRegion(GM, Hero->GetActorLocation());
	if (Target < 0)
	{
		const float S = 0.82f * U;
		Ui.Text(UiLabel(TEXT("hud.freeExplore")), Cx, TopY + 1.0f * U, ColIvoryDim, S, 1, true, 0.86f);
		return TopY + 1.0f * U + Ui.LineHeight(S) + 2.0f * U;
	}

	const FVector Loc = Hero->GetActorLocation();
	const float Hx = static_cast<float>(Loc.X * 0.01);
	const float Hy = static_cast<float>(Loc.Y * 0.01);
	const float Dx = (Phase ? float(ShadePoint.X * .01) : Regions[Target].X) - Hx;
	const float Dyz = (Phase ? float(ShadePoint.Y * .01) : Regions[Target].Z) - Hy;
	const float DistM = FMath::Sqrt(Dx * Dx + Dyz * Dyz);
	const float TargetYaw = FMath::RadiansToDegrees(FMath::Atan2(Dyz, Dx));
	const float CamYaw = PC ? PC->GetControlRotation().Yaw : TargetYaw;
	const float Rel = FMath::FindDeltaAngleDegrees(CamYaw, TargetYaw);

	const float HalfW = 112.0f * U;
	const float BaseY = TopY + 8.0f * U;
	Ui.Line(Cx - HalfW, BaseY, Cx + HalfW, BaseY, ColOutline, 2.2f, 0.30f);
	Ui.Line(Cx - HalfW, BaseY, Cx + HalfW, BaseY, ColHairline, 0.85f, 0.78f);
	for (int32 I = 0; I < 5; ++I)
	{
		const float TX = Cx + (static_cast<float>(I - 2) / 2.0f) * HalfW;
		const bool bCenter = I == 2;
		const float TH = bCenter ? 3.6f * U : 2.0f * U;
		Ui.Line(TX, BaseY - TH * 0.5f, TX, BaseY + TH * 0.5f, bCenter ? ColIvory : ColHairline, bCenter ? 0.85f : 0.68f, bCenter ? 0.80f : 0.68f);
	}
	auto DrawTurnArrow = [&](float Ax, bool bRight)
	{
		const float S = bRight ? 1.0f : -1.0f;
		const float Wd = 3.2f * U;
		const float Hd = 3.0f * U;
		Ui.Line(Ax - S * Wd, BaseY - Hd, Ax + S * 1.0f * U, BaseY, ColAmber, 1.0f, 0.86f);
		Ui.Line(Ax - S * Wd, BaseY + Hd, Ax + S * 1.0f * U, BaseY, ColAmber, 1.0f, 0.86f);
	};
	if (Rel > 72.0f) DrawTurnArrow(Cx + HalfW + 6.0f * U, true);
	else if (Rel < -72.0f) DrawTurnArrow(Cx - HalfW - 6.0f * U, false);

	const float Clamped = FMath::Clamp(Rel / 72.0f, -1.0f, 1.0f);
	const float Nx = Cx + Clamped * HalfW;
	const float Ahead = 1.0f - Clamp01(FMath::Abs(Rel) / 72.0f);
	const float NearPulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 3.6f);
	Ui.Glow(Nx, BaseY, 22.0f * U, 22.0f * U, 0.20f + 0.16f * Ahead, ColAmber);
	Ui.Diamond(Nx, BaseY, 4.0f * U, ColAmber, 1.1f, 0.98f);
	Ui.Disc(Nx, BaseY, 1.5f * U, ColIvory, 0.98f);
	if (Ahead > 0.82f) Ui.Ring(Nx, BaseY, 6.0f * U, ColAmber, 0.8f, (0.40f + 0.32f * NearPulse) * Ahead, 14);

	const FString P1 = Phase ? UiLabel(TEXT("hud.shade.prefix")) : UiLabel(TEXT("hud.next.prefix"));
	const FString P2 = Phase ? (Phase == 4 ? UiLabel(TEXT("hud.shade.handoff")) : Phase == 3 ? UiLabel(TEXT("hud.shade.new")) : UiLabel(TEXT("hud.shade.old"))) : FString(TBLoc::World(TEXT("region"),Regions[Target].Key,TEXT("name")));
	const FString P3 = FString::Printf(TEXT("  %.0f m"), DistM);
	const FString KeyLetter = Phase ? FString() : LetterOf(Regions[Target].Id);
	const float S1 = 0.86f * U;
	const float S2 = 1.0f * U;
	const float S3 = 0.88f * U;
	const float KS = 0.80f * U;
	const float KeyW = KeyLetter.IsEmpty() ? 0.0f : Ui.KeyCapWidth(KeyLetter, KS) + 5.0f * U;
	const float W1 = static_cast<float>(Ui.Measure(P1, S1).X);
	const float W2 = KeyW + static_cast<float>(Ui.Measure(P2, S2).X);
	const float W3 = static_cast<float>(Ui.Measure(P3, S3).X);
	const float MaxW = FMath::Min(Ui.SW * 0.36f, 440.0f * U);
	float Fit = 1.0f;
	if (W1 + W2 + W3 > MaxW) Fit = FMath::Max(0.72f, MaxW / FMath::Max(1.0f, W1 + W2 + W3));
	const float TX = Cx - (W1 + W2 + W3) * Fit * 0.5f;
	const float TY = BaseY + 12.f * U;
	const float L2H = Ui.LineHeight(S2 * Fit);
	Ui.Text(P1, TX, TY + (L2H - Ui.LineHeight(S1 * Fit)) * 0.5f, ColIvoryDim, S1 * Fit, 0, true, 0.86f);
	float CurX = TX + W1 * Fit;
	if (!KeyLetter.IsEmpty())
	{
		const float C=CurX+9.f*U*Fit,Mid=TY+L2H*.5f;
		Ui.Disc(C,Mid,9.f*U*Fit,ColInkDeep,.8f);
		Ui.Ring(C,Mid,9.f*U*Fit,ColPatina,1,.92f,24);
		Ui.Text(KeyLetter,C,Mid-6.8f*KS*Fit,ColIvory,KS*Fit,1,false);
		CurX += KeyW * Fit;
	}
	Ui.Text(P2, CurX, TY, ColIvory, S2 * Fit, 0, true, 0.97f);
	Ui.Text(P3, CurX + static_cast<float>(Ui.Measure(P2, S2 * Fit).X), TY + (L2H - Ui.LineHeight(S3 * Fit)) * 0.5f, ColHoloCyan, S3 * Fit, 0, true, 0.94f);
	return TY + L2H + 2.0f * U;
}

// ============================================================================
// 普通 HUD：左上地点（紧凑条 + 抵达揭示卡）。
// 返回左上信息块底边 Y，用于让火塘面板顺延并在揭示卡淡出时平滑回缩。
// ============================================================================
float DrawRegionIdentity(FUI& Ui, const AThreeBodyGameMode* GM, float BannerAlpha, float BannerAge)
{
	using namespace ThreeBodyWorldData;
	const float U = Ui.U;
	const float X = OverlayPlan.HudSideMargin * U;
	const float Y = OverlayPlan.HudTopMargin * U;
	const int32 Reg = GM->GetCurrentRegion();
	const int32 Visited = GM->GetVisitedMask();
	int32 VisitedCount = 0;
	for (int32 I = 0; I < NumRegions; ++I)
	{
		if ((Visited & (1 << I)) != 0) ++VisitedCount;
	}
	const bool bFollow = GM->IsCompanionsFollowing();
	const float MaxColW = OverlayPlan.LeftColumn;
	const FString Name = Reg >= 0 ? FString(TBLoc::World(TEXT("region"),Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Key,TEXT("name"))) : UiLabel(TEXT("hud.wilderness"));
	FString Meta = Reg >= 0
		? UiFormat(UiLabel(TEXT("hud.meta.visited")), { UiInt(VisitedCount), UiInt(NumRegions), UiFixed0(Regions[FMath::Clamp(Reg, 0, NumRegions - 1)].Elev) })
		: UiLabel(TEXT("hud.meta.road"));
	if (bFollow) Meta += UiLabel(TEXT("hud.meta.follow"));

	// ---- 紧凑常驻：JFO 地点卡（小字眉题 → 冰白宽距大字 → 几何字形条 → 数据行），无圆徽/无卡片底 ----
	const float EyebrowS = 0.82f * U;
	const float EyebrowTrack = 1.6f * U;
	const float EyebrowH = Ui.LineHeight(EyebrowS);
	const float NameScale0 = 2.18f * U;
	const float NameFit = Ui.FitScale(Name, NameScale0, MaxColW - 8.0f * U, 1.2f * U);
	const float NameH = Ui.LineHeight(NameFit);
	const float GlyphH = 7.2f * U;
	const float MetaS = 0.95f * U;
	const float MetaH = Ui.LineHeight(MetaS);
	const float EyebrowY = Y + 2.0f * U;
	const float NameY = EyebrowY + EyebrowH + 11.f * U;
	const float GlyphY = NameY + NameH + 10.f * U;
	const float MetaY = GlyphY + GlyphH + 12.f * U;
	const float CompactBottom = MetaY + MetaH + 1.5f * U;
	// Split the fade at one threshold so two title sizes never draw together.
	const float CompactA = (Reg >= 0) ? (1.f-FMath::SmoothStep(0.f,.30f,BannerAlpha)) : 1.f;
	BannerAlpha=FMath::SmoothStep(.30f,.89f,BannerAlpha);
	if (CompactA > 0.004f)
	{
		const FString Eyebrow = Reg >= 0
			? UiFormat(UiLabel(TEXT("hud.banner.eyebrow")), { UiInt(Reg + 1), UiInt(NumRegions) })
			: UiLabel(TEXT("hud.meta.road"));
		Ui.Glow(X + MaxColW * 0.32f, Y + (CompactBottom - Y) * 0.5f, MaxColW * 1.35f, (CompactBottom - Y) * 2.7f, 0.55f * CompactA, ColInkDeep);
		Ui.Line(X, Y + 0.8f * U, X + 16.0f * U, Y + 0.8f * U, ColAmber, 1.0f, 0.90f * CompactA);
		Ui.DrawTracked(Eyebrow, X, EyebrowY, ColIvoryDim, EyebrowS, EyebrowTrack, 0, true, 0.88f * CompactA);
		Ui.DrawTracked(Name, X, NameY, ColIvory, NameFit, 0.8f * U, 0, true, 0.99f * CompactA);
		DrawGlyphStrip(Ui, X, GlyphY, FMath::Min(MaxColW * 0.58f, 230.0f * U), GlyphH, Reg >= 0 ? Reg + 11 : 23, ColIvory, 0.52f * CompactA);
		Ui.Text(Meta, X, MetaY, ColIvoryDim, MetaS, 0, true, 0.92f * CompactA);
	}

	// ---- 抵达揭示卡：JFO 教程式主标题（铜线+菱形端点+字幕+字形条+两行描述），无大圆徽/无羽化底板 ----
	float BannerBottom = CompactBottom;
	const bool bArchiveReveal = (Reg == 1 || Reg == 5); // B 枯树火塘 / F 巨摆外环 由文明档案教学卡揭示
	if (Reg >= 0 && BannerAlpha > 0.004f && !bArchiveReveal)
	{
		const FRegionDef& R = Regions[FMath::Clamp(Reg, 0, NumRegions - 1)];
		const float W = MaxColW;
		const float In = EaseOutCubic(Clamp01(BannerAge / 0.42f));
		const float BX = X - (1.0f - In) * 8.0f * U;
		const float EyebrowScale = 0.86f * U;
		const float EyebrowY2 = Y + 8.0f * U;
		const float EyebrowLH = Ui.LineHeight(EyebrowScale);
		const float TitleScale0 = 3.0f * U;
		const float TitleScale = Ui.FitScale(FString(TBLoc::World(TEXT("region"),R.Key,TEXT("name"))), TitleScale0, W - 10.0f * U, 1.9f * U);
		const float TitleH = Ui.LineHeight(TitleScale);
		const float TitleY = EyebrowY2 + EyebrowLH + 8.0f * U;
		const float RuleY = TitleY + TitleH + 7.0f * U;
		const float SubScale = 1.0f * U;
		const float SubH = Ui.LineHeight(SubScale);
		const float SubY = RuleY + 8.0f * U;
		const float GlyphH2 = 8.6f * U;
		const float GlyphY2 = SubY + SubH + 6.0f * U;
		const float DescScale = 1.04f * U;
		const float DescY = GlyphY2 + GlyphH2 + 11.0f * U;
		const TArray<FString> DescLines = Ui.WrapLines(FString(TBLoc::World(TEXT("region"),R.Key,TEXT("desc"))), W - 2.0f * U, DescScale, 2);
		const float DescStep = Ui.LineHeight(DescScale) + 4.0f * U;
		const float DescBottom = DescY + static_cast<float>(DescLines.Num()) * DescStep - 4.0f * U;
		const float MetaScaleB = 0.86f * U;
		const float MetaY2 = DescBottom + 9.0f * U;
		const float MetaLH = Ui.LineHeight(MetaScaleB);
		const float CardH = (MetaY2 + MetaLH + 10.0f * U) - Y;
		BannerBottom = Y + CardH + 2.0f * U;

		const float E1 = EaseOutCubic(Clamp01((BannerAge - 0.04f) / 0.34f));
		const float E2 = EaseOutCubic(Clamp01((BannerAge - 0.12f) / 0.38f));
		const float E4 = EaseOutCubic(Clamp01((BannerAge - 0.32f) / 0.42f));
		Ui.Glow(BX + W * 0.42f, Y + CardH * 0.5f, W * 1.48f, CardH * 1.9f, 0.58f * BannerAlpha, ColInkDeep);

		const FString Eyebrow = UiFormat(UiLabel(TEXT("hud.banner.eyebrow")), { UiInt(Reg + 1), UiInt(NumRegions) });
		Ui.Line(BX, EyebrowY2 + EyebrowLH * 0.5f, BX + 20.0f * U, EyebrowY2 + EyebrowLH * 0.5f, ColAmber, 1.0f, 0.88f * BannerAlpha * E1);
		Ui.DrawTracked(Eyebrow, BX + 27.0f * U, EyebrowY2, ColIvoryDim, EyebrowScale, 1.3f * U, 0, true, 0.95f * BannerAlpha * E1);

		Ui.DrawTracked(FString(TBLoc::World(TEXT("region"),R.Key,TEXT("name"))), BX, TitleY + (1.0f - E2) * 6.0f * U, ColIvory, TitleScale, 2.2f * U, 0, true, 0.99f * BannerAlpha * E2);

		// JFO 教程式铜线 + 菱形端点（左侧对齐，长度随列宽收束）
		const float RuleLen = FMath::Min(W * 0.78f, 250.0f * U);
		Ui.Line(BX, RuleY, BX + RuleLen - 8.0f * U, RuleY, ColGold, 1.0f, 0.82f * BannerAlpha * E2);
		Ui.Diamond(BX + RuleLen, RuleY, 2.4f * U, ColAmber, 0.85f, 0.94f * BannerAlpha * E2);
		Ui.Disc(BX + RuleLen + 6.5f * U, RuleY, 1.1f * U, ColAmber, 0.72f * BannerAlpha * E2);

		const float SubFit = Ui.FitScale(FString(TBLoc::World(TEXT("region"),R.Key,TEXT("sub"))), SubScale, W - 6.0f * U, 0.78f * U);
		Ui.DrawTracked(FString(TBLoc::World(TEXT("region"),R.Key,TEXT("sub"))), BX, SubY + (1.0f - E2) * 4.0f * U, ColHoloCyan, SubFit, 0.9f * U, 0, true, 0.94f * BannerAlpha * E2);
		DrawGlyphStrip(Ui, BX, GlyphY2, FMath::Min(W * 0.62f, 250.0f * U), GlyphH2, Reg + 19, ColIvory, 0.52f * BannerAlpha * E2);

		for (int32 I = 0; I < DescLines.Num(); ++I)
		{
			const float LE = EaseOutCubic(Clamp01((BannerAge - 0.22f - static_cast<float>(I) * 0.06f) / 0.36f));
			Ui.Text(DescLines[I], BX, DescY + static_cast<float>(I) * DescStep + (1.0f - LE) * 4.0f * U, ColIvoryDim, DescScale, 0, true, 0.94f * BannerAlpha * LE);
		}

		const float EM = BannerAlpha * E4;
		Ui.Diamond(BX + 3.5f * U, MetaY2 + MetaLH * 0.5f, 2.4f * U, ColCyan, 0.8f, 0.86f * EM);
		FString BannerMeta = UiFormat(UiLabel(TEXT("hud.banner.meta")), { UiFixed0(R.Elev), UiInt(VisitedCount), UiInt(NumRegions) });
		if (bFollow) BannerMeta += UiLabel(TEXT("hud.meta.follow"));
		const float BannerMetaS = Ui.FitScale(BannerMeta, MetaScaleB, W - 20.0f * U, 0.68f * U);
		Ui.Text(BannerMeta, BX + 13.0f * U, MetaY2, ColIvoryDim, BannerMetaS, 0, true, 0.94f * EM);
	}
	return FMath::Lerp(CompactBottom, BannerBottom, Reg >= 0 ? Clamp01(BannerAlpha) : 0.0f);
}

bool DrawObjective(FUI& Ui, const AThreeBodyGameMode* GM, float ObjPulse)
{
	const float U = Ui.U;
	const float RX = Ui.SW - OverlayPlan.HudSideMargin * U;
	const float Top = OverlayPlan.HudTopMargin * U;
	const float W = FMath::Clamp(Ui.SW * 0.28f, 292.0f * U, 376.0f * U);
	const float X = RX - W;
	const float CW = W - 6.0f * U;
	const float Pulse = Clamp01(ObjPulse);

	// ---- 结局已见：右上改为“文明档案 · 三颗飞星”摘要（无卡片底，JFO 档案式层级）----
	if (GM->IsEndingSeen())
	{
		const float HeadS = 0.82f * U;
		const float HeadTrack = 1.8f * U;
		const float HeadH = Ui.LineHeight(HeadS);
		Ui.Glow(X + W * 0.5f, Top + 60.0f * U, W * 1.45f, 200.0f * U, 0.38f, ColInkDeep);
		const FString Head = UiLabel(TEXT("hud.archive.endingHead"));
		const float HeadW = static_cast<float>(Ui.MeasureTracked(Head, HeadS, HeadTrack).X);
		Ui.Line(X, Top + HeadH * 0.5f, X + 22.0f * U, Top + HeadH * 0.5f, ColAmber, 1.0f, 0.88f);
		Ui.Diamond(X + 26.0f * U, Top + HeadH * 0.5f, 2.4f * U, ColAmber, 0.85f, 0.92f);
		Ui.DrawTracked(Head, X + 34.0f * U, Top, ColAmber, HeadS, HeadTrack, 0, true, 0.95f);
		(void)HeadW;
		const float TitleY = Top + HeadH + 8.0f * U;
		const float TitleS = 1.5f * U;
		const float TitleH = Ui.LineHeight(TitleS);
		for (int32 I = 0; I < 3; ++I)
		{
			const float Sx = X + (5.0f + static_cast<float>(I) * 12.0f) * U;
			const float Sy = TitleY + TitleH * 0.5f + (I == 1 ? -2.0f : 2.0f) * U;
			const FLinearColor SC = I == 1 ? ColDanger : (I == 0 ? ColAmber : ColIvory);
			Ui.Line(Sx - 9.0f * U, Sy + 4.5f * U, Sx, Sy, SC, 0.9f, 0.74f);
			IconStar4(Ui, Sx, Sy, 4.4f * U, SC, 0.96f);
		}
		const FString Title = UiLabel(TEXT("hud.archive.endingTitle"));
		Ui.DrawTracked(Title, X + 46.0f * U, TitleY, ColIvory, Ui.FitScale(Title, TitleS, CW - 48.0f * U, 1.0f * U), 1.6f * U, 0, true, 0.98f);
		const float BodyY = TitleY + TitleH + 7.0f * U;
		const TArray<FString> BodyLines = Ui.WrapLines(UiLabel(TEXT("hud.archive.endingBody")), CW, 0.94f * U, 2);
		const float BodyStep = Ui.LineHeight(0.94f * U) + 3.0f * U;
		for (int32 I = 0; I < BodyLines.Num(); ++I)
		{
			Ui.Text(BodyLines[I], X, BodyY + static_cast<float>(I) * BodyStep, ColIvoryDim, 0.94f * U, 0, true, 0.92f);
		}
		const float MetaY = BodyY + static_cast<float>(BodyLines.Num()) * BodyStep + 3.0f * U;
		Ui.Diamond(X + 3.5f * U, MetaY + Ui.LineHeight(0.82f * U) * 0.5f, 2.2f * U, ColHoloCyan, 0.75f, 0.84f);
		const FString EndText = UiLabel(TEXT("hud.ending"));
		Ui.Text(EndText, X + 12.0f * U, MetaY, ColHoloCyan, Ui.FitScale(EndText, 0.82f * U, CW - 16.0f * U, 0.64f * U), 0, true, 0.86f);
		return true;
	}

	const FString Full = GM->GetObjectiveText();
	static FString SourceText, CachedTag, CachedBody;
	static double Expire = 0;
	const double Now = FPlatformTime::Seconds();
	if (SourceText != Full || Now >= Expire)
	{
		SourceText = Full;
		Expire = Now + 1.;
		auto Request = MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("text"), Full);
		FString Reply;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("hud"), Request, Reply)
			|| !Reply.Split(TEXT("\n"), &CachedTag, &CachedBody))
		{
			CachedTag.Reset();
			CachedBody = Full;
		}
	}
	const FString& Tag = CachedTag;
	const FString& Body = CachedBody;

	int32 ProgN = 0;
	int32 ProgM = 0;
	const bool bHasProg = ExtractObjectiveProgress(Full, ProgN, ProgM);

	// JFO：右上“当前目标”左对齐块——铜线+菱形+眉题 → 大标题 → 单行说明 → 五层流沙进度
	const float HeadS = 0.82f * U;
	const float HeadTrack = 1.8f * U;
	const float HeadH = Ui.LineHeight(HeadS);
	const float TagS0 = 1.34f * U;
	const float BodyS = 0.94f * U;
	const float BodyLH = Ui.LineHeight(BodyS);
	float CurY = Top;

	Ui.Glow(X + W * 0.5f, Top + 44.0f * U, W * 1.45f, 150.0f * U, 0.38f + 0.08f * Pulse, ColInkDeep);
	const FString HeadText = UiLabel(TEXT("hud.objective.title"));
	const float HeadW = static_cast<float>(Ui.MeasureTracked(HeadText, HeadS, HeadTrack).X);
	Ui.Line(X, CurY + HeadH * 0.5f, X + 20.0f * U, CurY + HeadH * 0.5f, ColAmber, 1.0f, 0.88f + 0.12f * Pulse);
	Ui.Diamond(X + 24.0f * U, CurY + HeadH * 0.5f, 2.3f * U, ColAmber, 0.85f, 0.92f + 0.08f * Pulse);
	Ui.DrawTracked(HeadText, X + 32.0f * U, CurY, ColAmber, HeadS, HeadTrack, 0, true, 0.90f + 0.10f * Pulse);
	const float RestLineL = X + 32.0f * U + HeadW + 10.0f * U;
	if (RX - RestLineL > 18.0f * U)
	{
		Ui.Line(RestLineL, CurY + HeadH * 0.5f, RX - 4.0f * U, CurY + HeadH * 0.5f, ColHairline, 0.75f, 0.42f);
	}
	CurY += HeadH + 12.f * U;

	if (!Tag.IsEmpty())
	{
		const float TagS = Ui.FitScale(Tag, TagS0, CW, 1.0f * U);
		const float TagLH = Ui.LineHeight(TagS);
		Ui.Text(Tag, X, CurY, MixColor(ColIvory, ColAmber, 0.15f * Pulse), TagS, 0, true, 0.99f);
		CurY += TagLH + 9.f * U;
	}
	if (!Body.IsEmpty())
	{
		FString One = Body;
		One.ReplaceInline(TEXT("\r"), TEXT(""));
		One.ReplaceInline(TEXT("\n"), TEXT("  ·  "));
		TArray<FRichRun> Runs;
		BuildPromptRuns(One,Runs);
		const float KS=.81f*U;
		float Fit=FMath::Max(.76f,FMath::Min(1.f,CW/FMath::Max(1.f,MeasureRichRuns(Ui,Runs,BodyS,KS))));
		if(MeasureRichRuns(Ui,Runs,BodyS*Fit,KS*Fit)>CW)
			BuildPromptRuns(Ui.Ellipsize(One,CW-28*U,BodyS*Fit),Runs);
		DrawRichRuns(Ui,Runs,X,CurY,BodyS*Fit,KS*Fit,ColIvoryDim,ColIvory,ColIvory,.96f);
		CurY += FMath::Max(BodyLH,Ui.KeyCapHeight(KS*Fit));
	}
	if (bHasProg)
	{
		const float BarsY = CurY + 7.0f * U;
		const float BarsW = FMath::Min(CW * 0.62f, 180.0f * U);
		const float Frac = ProgM > 0 ? static_cast<float>(ProgN) / static_cast<float>(ProgM) : 0.0f;
		DrawSandPips(Ui, X, BarsY, BarsW, 3.2f * U, Frac, 5, ColAmber, ColHairline, 0.94f);
		const FString CountText = FString::Printf(TEXT("%d / %d"), ProgN, ProgM);
		Ui.Text(CountText, X + BarsW + 9.0f * U, BarsY - Ui.LineHeight(0.78f * U) * 0.5f + 1.5f * U, ColHoloCyan, 0.78f * U, 0, true, 0.86f);
		CurY = BarsY + 3.2f * U;
	}
	if (Pulse > 0.02f)
	{
		const float BarH = (CurY - Top + 4.0f * U) * EaseOutCubic(Pulse);
		Ui.Line(X - 6.0f * U, Top + 1.0f * U, X - 6.0f * U, Top + 1.0f * U + BarH, ColAmber, 1.4f, 0.72f * Pulse);
	}
	return !Tag.IsEmpty() || !Body.IsEmpty();
}

// ============================================================================
// 普通 HUD：左下生存与行囊（JFO 极简生存条：热暴露细条 + 薄荷体温条 + 浸润/脱水语义 + 行囊）
// ============================================================================
float DrawVitals(FUI& Ui, const AThreeBodyGameMode* GM, const AThreeBodyCharacter* Hero)
{
	using namespace ThreeBodyWorldData;
	(void)Hero;
	const float U = Ui.U;
	const float X = OverlayPlan.HudSideMargin * U;
	const float Bottom = Ui.SH - OverlayPlan.HudBottomMargin * U;
	const float W = VitalsColumnWidth(Ui);
	const float RX = X + W;
	const float LabelS = 0.84f * U;
	const float LabelH = Ui.LineHeight(LabelS);
	const float StateS = 0.92f * U;
	const float SLH = Ui.LineHeight(StateS);
	const float SupS0 = 0.88f * U;
	const float SupLH = Ui.LineHeight(SupS0);
	const float HeatBarH = 3.0f * U;
	const float WarmBarH = 6.0f * U;
	const float GapLabelBar = 5.0f * U;
	const float GapHeatWarm = 16.f * U;
	const float GapWarmState = 15.f * U;
	const float GapStateSup = 11.f * U;
	const float H = 5.0f * U + LabelH + GapLabelBar + HeatBarH + GapHeatWarm + LabelH + GapLabelBar + WarmBarH + GapWarmState + SLH + GapStateSup + SupLH + 4.0f * U;
	const float Top = Bottom - H;

	Ui.Glow(X + W * 0.40f, Top + H * 0.5f, W * 1.42f, H * 1.85f, 0.38f, ColInkDeep);

	const float Warmth = FMath::Clamp(GM->GetWarmth(), 0.0f, 100.0f);
	const float WFrac = Warmth / 100.0f;
	const float LowPulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 4.6f);
	const bool bLow = DisplayFrame.Has(8);
	const FLinearColor WTone = bLow ? MixColor(ColDanger, ColIvory, 0.22f * LowPulse) : ColGood;

	auto Track = [&](float Bx, float By, float Bw, float Bh)
	{
		const float Cr = Bh * 0.5f;
		Ui.Pill(Bx - 1.0f * U, By - 1.0f * U, Bw + 2.0f * U, Bh + 2.0f * U, Cr + 1.0f * U, ColHairline, 0.55f);
		Ui.Pill(Bx, By, Bw, Bh, Cr, ColOutline, 0.78f);
	};

	// ---- 热暴露：JFO 极细标题行 + 细条 ----
	const float Y0 = Top + 5.0f * U;
	const float Heat = FMath::Clamp(GM->GetHeat(), 0.0f, 100.0f);
	const FLinearColor HTone = Heat > 65.0f ? ColDanger : (Heat > 30.0f ? ColAmber : ColHoloCyan);
	IconSun(Ui, X + 4.4f * U, Y0 + LabelH * 0.5f, 4.2f * U, HTone, 0.95f);
	Ui.Text(UiLabel(TEXT("hud.heat")), X + 12.0f * U, Y0, ColIvoryDim, LabelS, 0, true, 0.90f);
	const FString HeatVal = FString::Printf(TEXT("%02d / 100"), FMath::RoundToInt(Heat));
	Ui.Text(HeatVal, RX, Y0 + (LabelH - Ui.LineHeight(LabelS)) * 0.5f, Heat > 30.0f ? HTone : ColIvory, LabelS, 2, true, 0.92f);
	const float HeatBarY = Y0 + LabelH + GapLabelBar;
	Track(X, HeatBarY, W, HeatBarH);
	const float HFrac = Heat / 100.0f;
	if (HFrac > 0.004f)
	{
		const float FillW = FMath::Max(HeatBarH, W * HFrac);
		if (DisplayFrame.Has(16)) Ui.Glow(X + W * HFrac, HeatBarY + HeatBarH * 0.5f, 42.0f * U, 18.0f * U, 0.26f, HTone);
		Ui.Pill(X, HeatBarY, FillW, HeatBarH, HeatBarH * 0.5f, HTone, 0.96f);
	}

	// ---- 体温：JFO 薄荷粗条 + 脱水/浸泡语义 ----
	const float Y1 = HeatBarY + HeatBarH + GapHeatWarm;
	const int32 Wv = FMath::RoundToInt(Warmth);
	IconFlame(Ui, X + 4.4f * U, Y1 + LabelH * 0.5f, 4.4f * U, WTone, 0.96f);
	const FString WarmLabel = UiLabel(TEXT("hud.warmth"));
	Ui.Text(WarmLabel, X + 12.0f * U, Y1, ColIvory, LabelS, 0, true, 0.94f);
	const FString BodyState = UiLabel(bLow ? TEXT("hud.state.dehydrate") : TEXT("hud.state.soak"));
	const float WarmLabelW = static_cast<float>(Ui.Measure(WarmLabel, LabelS).X);
	const float BodyStateS = 0.78f * U;
	Ui.DrawTracked(BodyState, X + 12.0f * U + WarmLabelW + 8.0f * U, Y1 + (LabelH - Ui.LineHeight(BodyStateS)) * 0.5f + 0.5f * U,
		bLow ? MixColor(ColDanger, ColIvory, 0.25f * LowPulse) : ColGood, BodyStateS, 1.0f * U, 0, true, 0.88f);
	const FString WStr = FString::Printf(TEXT("%d"), Wv);
	Ui.Text(WStr, RX, Y1 + (LabelH - Ui.LineHeight(LabelS)) * 0.5f, bLow ? MixColor(ColDanger, ColIvory, 0.3f * LowPulse) : ColIvory, 1.0f * U, 2, true, 0.98f);
	const float WarmBarY = Y1 + LabelH + GapLabelBar;
	Track(X, WarmBarY, W, WarmBarH);
	if (WFrac > 0.004f)
	{
		const float FillW = FMath::Max(WarmBarH, W * FMath::Clamp(WFrac, 0.008f, 1.0f));
		if (bLow) Ui.Glow(X + FillW * 0.5f, WarmBarY + WarmBarH * 0.5f, FillW + 30.0f * U, 20.0f * U, 0.28f * LowPulse, ColDanger);
		Ui.Pill(X, WarmBarY, FillW, WarmBarH, WarmBarH * 0.5f, WTone, bLow ? LowPulse : 0.98f);
		Ui.Pill(X + 2.0f * U, WarmBarY + 1.4f * U, FMath::Max(2.0f * U, FillW - 4.0f * U), 1.6f * U, 0.8f * U, ColIvory, 0.22f);
	}

	// ---- 气候 / 身体语义行 ----
	const float StateY = WarmBarY + WarmBarH + GapWarmState;
	const FString& State = DisplayFrame.Status;
	const bool bDangerState = DisplayFrame.Tone == TEXT("danger");
	const FLinearColor StateC = bDangerState ? ColDanger :
		DisplayFrame.Tone == TEXT("cool") ? ColHoloCyan :
		DisplayFrame.Tone == TEXT("warn") ? ColAmber : ColIvoryDim;
	const float StateDotPulse = bDangerState ? (0.65f + 0.35f * FMath::Sin(Ui.Time * 5.4f)) : 1.0f;
	if (bDangerState) Ui.Glow(X + 3.0f * U, StateY + SLH * 0.5f, 16.0f * U, 16.0f * U, 0.22f * StateDotPulse, StateC);
	Ui.Disc(X + 3.0f * U, StateY + SLH * 0.5f, 2.2f * U, StateC, 0.94f * StateDotPulse);
	const float StateFit = Ui.FitScale(State, StateS, W - 11.0f * U, 0.72f * U);
	Ui.Text(State, X + 10.5f * U, StateY, StateC, StateFit, 0, true, 0.94f);

	// ---- 行囊行 ----
	const float RowTop = StateY + SLH + GapStateSup;
	const float RowCy = RowTop + SupLH * 0.5f;
	const FString FishLbl = UiFormat(UiLabel(TEXT("hud.ration")), { UiInt(GM->GetRationCount()) });
	const FString WoodLbl = UiFormat(UiLabel(TEXT("hud.wood")), { UiInt(GM->GetWoodCount()), UiInt(WoodTarget) });
	const bool bCarry = GM->IsCarryingScroll();
	const FString ScrollLbl = bCarry ? UiLabel(TEXT("hud.scroll.carry")) : UiLabel(TEXT("hud.scroll.empty"));
	float SS = SupS0;
	float KS = 0.68f * U;
	float Gap = 11.0f * U;
	auto SupplyW = [&](const FString& Lbl, bool bHasKey) -> float
	{
		return 12.0f * U + static_cast<float>(Ui.Measure(Lbl, SS).X) + (bHasKey ? (4.0f * U + Ui.KeyCapWidth(TEXT("R"), KS)) : 0.0f);
	};
	{
		const float RawW = SupplyW(FishLbl, true) + SupplyW(WoodLbl, false) + SupplyW(ScrollLbl, false);
		if (RawW + Gap * 2.0f > W)
		{
			if (RawW + 4.0f * U * 2.0f <= W)
			{
				Gap = FMath::Max(4.0f * U, (W - RawW) * 0.5f);
			}
			else
			{
				const float Shrink = W / (RawW + 8.0f * U);
				SS *= Shrink;
				KS *= Shrink;
				Gap = 4.0f * U;
			}
		}
	}
	const bool bNoRation = GM->GetRationCount() <= 0;
	float CurX = X;
	auto DrawSupply = [&](int32 Kind, const FString& Lbl, const FString& Key, const FLinearColor& ToneC, float Alpha)
	{
		const float LH = Ui.LineHeight(SS);
		const float TY = RowCy - LH * 0.5f;
		if (Kind == 0) IconFish(Ui, CurX + 5.0f * U, RowCy, 7.8f * U, ToneC, Alpha);
		else if (Kind == 1) IconWood(Ui, CurX + 5.0f * U, RowCy, 5.4f * U, ToneC, Alpha);
		else IconScroll(Ui, CurX + 5.0f * U, RowCy, 5.4f * U, ToneC, Alpha);
		Ui.Text(Lbl, CurX + 12.0f * U, TY, ToneC, SS, 0, true, Alpha);
		float NextX = CurX + 12.0f * U + static_cast<float>(Ui.Measure(Lbl, SS).X);
		if (!Key.IsEmpty())
		{
			const float KH = Ui.KeyCapHeight(KS);
			NextX += 4.0f * U;
			Ui.KeyCap(NextX, RowCy - KH * 0.5f, Key, ColIvory, KS, 1.f);
			NextX += Ui.KeyCapWidth(Key, KS);
		}
		CurX = NextX + Gap;
	};
	DrawSupply(0, FishLbl, TEXT("R"), bNoRation ? ColIvoryDim : ColIvory, bNoRation ? 0.68f : 0.94f);
	DrawSupply(1, WoodLbl, FString(), GM->GetWoodCount() > 0 ? ColIvory : ColIvoryDim, 0.92f);
	DrawSupply(2, ScrollLbl, FString(), bCarry ? ColAmber : ColIvoryDim, bCarry ? 0.96f : 0.80f);
	return Top;
}

// ============================================================================
// 普通 HUD：枯树火塘情境条（不再左侧大卡）——底部中央细长条：
// 三枚流沙刻度（打火/火星/点燃）+ 背火/蹲下/背风 + 风向 + 下一档提示
// ============================================================================
float DrawFirePanel(FUI& Ui, const AThreeBodyGameMode* GM, float BottomY, float Alpha)
{
	if (!GM || Alpha <= 0.004f) return BottomY;
	const float U = Ui.U;
	const float W = FMath::Clamp(Ui.SW * 0.44f, 380.0f * U, 580.0f * U);
	const float Cx = Ui.SW * 0.5f;
	const float X = Cx - W * 0.5f;
	const float RX = X + W;
	const bool bLit = GM->IsFireLit();
	const int32 Strikes = GM->GetFireStrikeCount();
	const int32 Needed = FMath::Max(1, GM->GetFireStrikesNeeded());
	const bool bLock = GM->IsFireStriking();
	const bool bSpark = GM->IsFireSparking();
	const bool bIgniting = GM->IsFireIgniteTransition();
	const FLinearColor ToneC = bLit ? ColGoldBright : ((bLock || bSpark) ? ColWarn : ColGold);
	const float TitleS = 0.90f * U;
	const float InfoS = 0.78f * U;
	const float HintS = 0.80f * U;
	const float TitleLH = Ui.LineHeight(TitleS);
	const float InfoLH = Ui.LineHeight(InfoS);
	const float HintLH = Ui.LineHeight(HintS);
	const float TopPad = 5.0f * U;
	const float Gap1 = 3.0f * U;
	const float Gap2 = 2.0f * U;
	const float BotPad = 7.0f * U;
	const float H = TopPad + TitleLH + Gap1 + InfoLH + Gap2 + HintLH + BotPad;
	const float Top = BottomY - H;

	Ui.Glow(Cx, Top + H * 0.5f, W * 1.32f, H * 2.4f, 0.34f * Alpha, ColInkDeep);
	// 顶部细铜线 + 菱形端点
	const float RuleY = Top + 1.0f * U;
	Ui.Line(X, RuleY, Cx - 6.0f * U, RuleY, ToneC, 0.8f, 0.62f * Alpha);
	Ui.Line(Cx + 6.0f * U, RuleY, RX, RuleY, ToneC, 0.8f, 0.62f * Alpha);
	Ui.Diamond(Cx, RuleY, 2.0f * U, ToneC, 0.75f, 0.86f * Alpha);

	// Row 1：标题 + 打火流沙刻度 + 状态
	const float Row1Y = Top + TopPad + 1.0f * U;
	const float Row1Mid = Row1Y + TitleLH * 0.5f;
	IconFlame(Ui, X + 5.0f * U, Row1Mid, 4.8f * U, ToneC, 0.98f * Alpha);
	const FString Title = UiLabel(TEXT("hud.fire.title"));
	Ui.Text(Title, X + 13.5f * U, Row1Y, ColIvory, TitleS, 0, true, 0.97f * Alpha);
	const float TitleW = static_cast<float>(Ui.Measure(Title, TitleS).X);

	FString HeadText;
	FLinearColor HeadCol = ColIvoryDim;
	if (bLit) { HeadText = bIgniting ? UiLabel(TEXT("hud.fire.igniting")) : UiLabel(TEXT("hud.fire.lit")); HeadCol = ColGood; }
	else if (bLock) { HeadText = UiLabel(TEXT("hud.fire.lock")); HeadCol = ColWarn; }
	else if (Strikes > 0) { HeadText = UiLabel(TEXT("hud.fire.spark")); HeadCol = ColWarn; }
	else { HeadText = UiLabel(TEXT("hud.fire.unlit")); }
	const float HeadS = Ui.FitScale(HeadText, 0.82f * U, W * 0.34f, 0.60f * U);
	Ui.Text(HeadText, RX, Row1Y + (TitleLH - Ui.LineHeight(HeadS)) * 0.5f, HeadCol, HeadS, 2, true, 0.96f * Alpha);

	// 三枚打火/点燃刻度（五层流沙语义）+ 计数
	const float PipsX = X + 13.5f * U + TitleW + 14.0f * U;
	const float PipsW = FMath::Min(60.0f * U, FMath::Max(30.0f * U, W - (PipsX - X) - W * 0.40f));
	const float PipsY = Row1Mid - 1.6f * U;
	const float Spark01 = bSpark ? Clamp01(GM->GetFireSpark01()) : 0.0f;
	float PipFrac = 0.0f;
	FLinearColor PipC = ColWarn;
	if (bLit) { PipFrac = 1.0f; PipC = ColGood; }
	else if (bLock) { PipFrac = 1.0f - Clamp01(GM->GetFireStrikeLock01()); PipC = ColWarn; }
	else if (bSpark) { PipFrac = Clamp01((static_cast<float>(Strikes) + Spark01) / static_cast<float>(Needed)); PipC = ColAmber; }
	else { PipFrac = static_cast<float>(Strikes) / static_cast<float>(Needed); PipC = ColAmber; }
	DrawSandPips(Ui, PipsX, PipsY, PipsW, 3.2f * U, PipFrac, Needed, PipC, ColHairline, 0.96f * Alpha);
	const FString StrikeLbl = UiFormat(UiLabel(TEXT("hud.fire.strikes")), { UiInt(Strikes), UiInt(Needed) });
	Ui.Text(StrikeLbl, PipsX + PipsW + 6.0f * U, Row1Y + (TitleLH - InfoLH) * 0.5f, ColIvoryDim, InfoS, 0, true, 0.92f * Alpha);

	// Row 2：旗标（已燃）或规则（未燃） ｜ 风向
	const float Row2Y = Row1Y + TitleLH + Gap1;
	const FString Wind = UiLabel(TEXT("hud.fire.wind"));
	const float WindS = Ui.FitScale(Wind, 0.76f * U, W * 0.32f, 0.60f * U);
	const float WindW = static_cast<float>(Ui.Measure(Wind, WindS).X);
	const float WindX = RX - WindW;
	Ui.Text(Wind, WindX, Row2Y + (InfoLH - Ui.LineHeight(WindS)) * 0.5f, ColHoloCyan, WindS, 0, true, 0.90f * Alpha);
	Ui.Diamond(WindX - 6.0f * U, Row2Y + InfoLH * 0.5f, 1.5f * U, ColHoloCyan, 0.7f, 0.58f * Alpha);
	const float LeftAvail = FMath::Max(100.0f * U, WindX - 12.0f * U - X);

	if (bLit)
	{
		const FFireWarmthBreakdown& B = GM->GetFireWarmthBreakdown();
		struct FFlagDef { FString Name; bool bOn; };
		const FFlagDef Flags[3] = { { UiLabel(TEXT("hud.flag.back")), B.bBackToFire }, { UiLabel(TEXT("hud.flag.crouch")), B.bCrouched }, { UiLabel(TEXT("hud.flag.lee")), B.bLeeward } };
		const float FlagS0 = 0.78f * U;
		auto FlagW = [&](float S) -> float
		{
			float Sum = 0.0f;
			for (int32 I = 0; I < 3; ++I)
			{
				const FString Val = Flags[I].bOn ? UiLabel(TEXT("hud.yes")) : UiLabel(TEXT("hud.no"));
				Sum += 9.0f * U + static_cast<float>(Ui.Measure(Flags[I].Name, S).X) + 3.0f * U + static_cast<float>(Ui.Measure(Val, S).X) + (I < 2 ? 9.0f * U : 0.0f);
			}
			return Sum;
		};
		float FlagS = FlagS0;
		const float FlagW0 = FlagW(FlagS0);
		if (FlagW0 > LeftAvail) FlagS = FMath::Max(0.60f * U, FlagS0 * LeftAvail / FlagW0);
		float Fx = X;
		for (int32 I = 0; I < 3; ++I)
		{
			const float MidY = Row2Y + InfoLH * 0.5f;
			if (Flags[I].bOn) Ui.Disc(Fx + 2.6f * U, MidY, 2.2f * U, ColGood, 0.98f * Alpha);
			else Ui.Ring(Fx + 2.6f * U, MidY, 2.0f * U, ColIvoryDim, 0.75f, 0.54f * Alpha, 10);
			Ui.Text(Flags[I].Name, Fx + 8.5f * U, Row2Y, ColIvoryDim, FlagS, 0, true, 0.94f * Alpha);
			float Nx = Fx + 8.5f * U + static_cast<float>(Ui.Measure(Flags[I].Name, FlagS).X) + 3.0f * U;
			const FString Val = Flags[I].bOn ? UiLabel(TEXT("hud.yes")) : UiLabel(TEXT("hud.no"));
			Ui.Text(Val, Nx, Row2Y, Flags[I].bOn ? ColGood : ColIvoryDim, FlagS, 0, true, Flags[I].bOn ? 0.96f * Alpha : 0.70f * Alpha);
			Nx += static_cast<float>(Ui.Measure(Val, FlagS).X) + 9.0f * U;
			Fx = Nx;
		}
		// Row 3：下一档建议（冰白/暖金）
		const float Row3Y = Row2Y + InfoLH + Gap2;
		const bool bBest = DisplayFrame.Has(256);
		const float NextS = Ui.FitScale(DisplayFrame.Next, HintS, W, 0.62f * U);
		Ui.Text(DisplayFrame.Next, X, Row3Y, (bBest || bIgniting) ? ColGoldText : ColIvory, NextS, 0, true, 0.94f * Alpha);
	}
	else
	{
		const float Row3Y = Row2Y + InfoLH + Gap2;
		const bool bNeedWood = DisplayFrame.Has(128);
		const FString Rule = UiLabel(TEXT("hud.fire.rule"));
		const float RuleS = Ui.FitScale(Rule, HintS, W, 0.62f * U);
		Ui.Text(Rule, X, Row3Y, bNeedWood ? ColWarn : ColIvoryDim, RuleS, 0, true, 0.92f * Alpha);
		Ui.Text(DisplayFrame.Tip, RX, Row3Y + (HintLH - Ui.LineHeight(Ui.FitScale(DisplayFrame.Tip, HintS, W * 0.46f, 0.60f * U))) * 0.5f + 0.5f * U,
			bNeedWood ? ColWarn : ColCyan, Ui.FitScale(DisplayFrame.Tip, HintS, W * 0.46f, 0.60f * U), 2, true, 0.92f * Alpha);
	}
	return Top;
}

// ============================================================================
// 普通 HUD：正下情境交互（无底衬：铜线 + 菱形端点 + 白键帽 + 冰白字）与观星进度胶囊
// ============================================================================
float DrawPromptAndObserve(FUI& Ui, const AThreeBodyGameMode* GM, const FString& Prompt, float PromptAlpha, float ObserveAlpha, float BottomY)
{
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	float StackTop = BottomY;
	bool bObserveAtBottom = false;

	// ---- 观星定盘：JFO 深蓝描边胶囊 + 全息青进度（五层流沙刻度） ----
	if (ObserveAlpha > 0.01f)
	{
		const float OScale = 0.92f * U;
		const float Frac = FMath::Clamp(GM->GetObserveProgress01(), 0.0f, 1.0f);
		const FString Label = UiLabel(TEXT("hud.observe.label"));
		const FString Pct = UiFormat(UiLabel(TEXT("hud.prompt.percent")), { UiInt(FMath::RoundToInt(Frac * 100.0f)) });
		const float PadX = 18.0f * U;
		const float PadY = 9.0f * U;
		const float IconW = 14.0f * U;
		const float LW = static_cast<float>(Ui.Measure(Label, OScale).X);
		const float PW = static_cast<float>(Ui.Measure(Pct, OScale).X);
		const float InnerW = FMath::Max(FMath::Clamp(Ui.SW * 0.26f, 190.0f * U, 300.0f * U), LW + PW + IconW + 18.0f * U);
		const float PillW = InnerW + PadX * 2.0f;
		const float LabelH = Ui.LineHeight(OScale);
		const float PillH = PadY + LabelH + 8.0f * U + 6.0f * U + PadY;
		const float In = EaseOutCubic(Clamp01(ObserveAlpha));
		const float PillY = BottomY - PillH - (1.0f - In) * 5.0f * U;
		const float PillX = Cx - PillW * 0.5f;
		DrawJfoPanel(Ui, PillX, PillY, PillW, PillH, FMath::Min(10.0f * U, PillH * 0.5f), 0.88f * ObserveAlpha, ColHairline, 0.88f * ObserveAlpha);

		const float RowY = PillY + PadY;
		IconStar4(Ui, PillX + PadX + 5.0f * U, RowY + LabelH * 0.5f, 4.0f * U, ColAmber, 0.94f * ObserveAlpha);
		Ui.Text(Label, PillX + PadX + IconW, RowY, ColIvory, OScale, 0, true, 0.96f * ObserveAlpha);
		Ui.Text(Pct, PillX + PillW - PadX, RowY + (LabelH - Ui.LineHeight(OScale)) * 0.5f, ColHoloCyan, OScale, 2, true, 0.96f * ObserveAlpha);

		const float BX0 = Cx - InnerW * 0.5f;
		const float BY = RowY + LabelH + 8.0f * U;
		DrawSandPips(Ui, BX0, BY - 1.4f * U, InnerW, 2.8f * U, Frac, 5, ColHoloCyan, ColHairline, 0.96f * ObserveAlpha);
		const float Kx = BX0 + InnerW * Frac;
		Ui.Glow(Kx, BY, 18.0f * U, 18.0f * U, 0.30f * ObserveAlpha, ColAmber);
		Ui.Diamond(Kx, BY, 3.8f * U, ColAmber, 1.0f, ObserveAlpha);
		Ui.Disc(Kx, BY, 1.3f * U, ColInkDeep, 0.9f * ObserveAlpha);
		StackTop = PillY - 5.0f * U;
		bObserveAtBottom = true;
	}

	// ---- 情境交互提示：无底板，铜线+菱形端点夹持白键帽与冰白文字（JFO 教程提示语法）----
	const bool bPromptIsObserving = Prompt.Find(*UiLabel(TEXT("hud.observe.match"))) != INDEX_NONE;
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
		float PScale = 1.02f * U;
		float KScale = 0.86f * U;
		const float VitalsW = VitalsColumnWidth(Ui);
		const float LeftSafe = OverlayPlan.HudSideMargin * U + VitalsW + 5.0f * U + 10.0f * U;
		const float RightSafe = Ui.SW - OverlayPlan.HudSideMargin * U - HudKeyHintsWidth(Ui) - 10.0f * U;
		const float CentreHalf = FMath::Max(110.0f * U, FMath::Min(Cx - LeftSafe, RightSafe - Cx));
		const float MaxTotal = FMath::Min(FMath::Min(Ui.SW * 0.62f, 720.0f * U), CentreHalf * 2.0f);
		const float RuleGap = 12.0f * U;
		const float RuleMin = 24.0f * U;
		float ContentW = MeasureRichRuns(Ui, Runs, PScale, KScale);
		const float MaxContent = FMath::Max(120.0f * U, MaxTotal - (RuleMin + RuleGap) * 2.0f);
		if (ContentW > MaxContent)
		{
			const float Fit = FMath::Max(0.68f, MaxContent / FMath::Max(1.0f, ContentW));
			PScale *= Fit;
			KScale *= Fit;
			ContentW = MeasureRichRuns(Ui, Runs, PScale, KScale);
		}
		const float RuleLen = FMath::Clamp((MaxTotal - ContentW) * 0.30f, RuleMin, 96.0f * U);
		const float TotalW = ContentW + 2.0f * (RuleLen + RuleGap);
		const float StartX = Cx - TotalW * 0.5f;
		const float TextLH = Ui.LineHeight(PScale);
		const float KeyLH = Ui.KeyCapHeight(KScale);
		const float RowH = FMath::Max(TextLH, KeyLH);
		const float In = EaseOutCubic(Clamp01(PromptA));
		const float PromptBottomY = bObserveAtBottom ? (StackTop - 4.0f * U) : BottomY;
		const float RowY = PromptBottomY - RowH + (1.0f - In) * 4.0f * U;
		const float MidY = RowY + RowH * 0.5f;
		const bool bFireBusy = GM->IsFireStriking() || GM->IsFireSparking();
		const FLinearColor RuleC = bFireBusy ? ColWarn : (bHasKey ? ColAmber : ColHoloCyan);

		Ui.Glow(Cx, MidY, TotalW + 90.0f * U, RowH * 3.4f, 0.34f * PromptA, ColInkDeep);

		const float LX1 = Cx - ContentW * 0.5f - RuleGap;
		const float LX0 = LX1 - RuleLen;
		const float RX0 = Cx + ContentW * 0.5f + RuleGap;
		const float RX1 = RX0 + RuleLen;
		Ui.Line(LX0 + 5.0f * U, MidY, LX1 - 7.0f * U, MidY, RuleC, 0.95f, 0.78f * PromptA);
		Ui.Diamond(LX1, MidY, 2.6f * U, RuleC, 0.85f, 0.94f * PromptA);
		Ui.Disc(LX0, MidY, 1.4f * U, RuleC, 0.68f * PromptA);
		Ui.Line(RX0 + 7.0f * U, MidY, RX1 - 5.0f * U, MidY, RuleC, 0.95f, 0.78f * PromptA);
		Ui.Diamond(RX0, MidY, 2.6f * U, RuleC, 0.85f, 0.94f * PromptA);
		Ui.Disc(RX1, MidY, 1.4f * U, RuleC, 0.68f * PromptA);

		const float TX = Cx - ContentW * 0.5f;
		const float TY = RowY + (RowH - TextLH) * 0.5f;
		DrawRichRuns(Ui, Runs, TX, TY, PScale, KScale, ColIvory, ColIvory, ColIvory, PromptA, 0);

		if (GM->IsFireSparking())
		{
			const float SparkW = FMath::Min(ContentW, 300.0f * U);
			const float BY = RowY + RowH + 5.0f * U;
			const float SparkFrac = Clamp01(GM->GetFireSpark01());
			Ui.Pill(Cx - SparkW * 0.5f, BY - 1.0f * U, SparkW, 2.0f * U, 1.0f * U, ColHairline, 0.52f * PromptA);
			if (SparkFrac > 0.005f)
			{
				Ui.Pill(Cx - SparkW * 0.5f, BY - 1.0f * U, FMath::Max(2.0f * U, SparkW * SparkFrac), 2.0f * U, 1.0f * U, ColAmber, 0.96f * PromptA);
			}
		}
		StackTop = RowY - 4.5f * U;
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

float DrawToast(FUI& Ui, float BottomY, float Alpha, float ToastAge, float ToastRemaining, const FString& OutText, const FString& InText, bool bTopAnchor = false, bool bVoice = false)
{
	if (Alpha <= 0.01f) return BottomY;
	const float U = Ui.U;
	const float Cx = Ui.SW * 0.5f;
	const float VitalsW = VitalsColumnWidth(Ui);
	float LeftEdge = OverlayPlan.HudSideMargin * U + VitalsW + 9.0f * U + 12.0f * U;
	float RightEdge = Ui.SW - OverlayPlan.HudSideMargin * U - HudKeyHintsWidth(Ui) - 12.0f * U;
	if (bTopAnchor)
	{
		const float LeftColW = OverlayPlan.LeftColumn;
		LeftEdge = OverlayPlan.HudSideMargin * U + LeftColW + 15.0f * U;
		const float ObjW = FMath::Clamp(Ui.SW * 0.25f, 256.0f * U, 344.0f * U);
		RightEdge = Ui.SW - OverlayPlan.HudSideMargin * U - ObjW - 18.0f * U;
	}
	const float SafeHalf = FMath::Max(140.0f * U, FMath::Min(Cx - LeftEdge, RightEdge - Cx));
	const float BandPadX = 18.0f * U;
	const float MaxBandW = SafeHalf * 2.0f;
	const float MaxW = FMath::Min(FMath::Max(160.0f * U, MaxBandW - BandPadX * 2.0f - 4.0f * U), 640.0f * U);
	const bool bTrans = ToastAge < 0.0f;
	const float T = bTrans ? Clamp01(-ToastAge / OverlayPlan.ToastCrossSeconds) : 1.0f;
	const float FadeOut = EaseInOut(Clamp01(ToastRemaining / 0.45f));
	const float BaseScale = 1.04f * U;
	float Scale = BaseScale;

	// 对白字幕自动拆分“说话人：正文”，说话人以冷青宽字距独立小标呈现
	auto SplitSpeaker = [](const FString& Raw, FString& OutSpeaker, FString& OutBody)
	{
		OutSpeaker.Reset();
		OutBody = Raw;
		int32 Colon = INDEX_NONE;
		const bool bHasColon = Raw.FindChar(TEXT('：'), Colon) || Raw.FindChar(TEXT(':'), Colon);
		if (bHasColon && Colon >= 2 && Colon <= 6)
		{
			const FString Pre = Raw.Left(Colon);
			if (Pre.Find(TEXT(" ")) == INDEX_NONE && Pre.Find(TEXT("，")) == INDEX_NONE && Pre.Find(TEXT("。")) == INDEX_NONE && Pre.Find(TEXT("·")) == INDEX_NONE)
			{
				OutSpeaker = Pre;
				OutBody = Raw.Mid(Colon + 1).TrimStartAndEnd();
			}
		}
	};

	FString Speaker, BodyText;
	if (!bTrans) SplitSpeaker(OutText, Speaker, BodyText);
	const float SpeakerS = 0.78f * U;
	const float SpeakerH = (!bTrans && !Speaker.IsEmpty()) ? (Ui.LineHeight(SpeakerS) + 2.0f * U) : 0.0f;

	{
		const FString& MainText = bTrans ? InText : BodyText;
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
	InLines = WrapSubtitleBalanced(Ui, bTrans ? InText : BodyText, Scale, MaxW);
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
	if (SpeakerH > 0.0f) LW = FMath::Max(LW, static_cast<float>(Ui.MeasureTracked(Speaker, SpeakerS, 1.2f * U).X));
	const float TotalH = SpeakerH + BlockH;
	const float OrnH = 10.0f * U;
	const float BandW = FMath::Min(FMath::Max(LW + BandPadX * 2.0f, 200.0f * U), MaxBandW);
	const float Top = bTopAnchor ? BottomY : (BottomY - TotalH);
	const float BandX = Cx - BandW * 0.5f;
	const float BandY = Top - 6.0f * U;
	const float BandH = TotalH + 12.0f * U;
	const float Age = FMath::Max(0.0f, ToastAge);
	const float PanelA = (bTrans ? 1.0f : EaseInOut(Clamp01(Age / OverlayPlan.ToastInSeconds))) * FadeOut;
	Ui.Glow(Cx, BandY + BandH * 0.5f, BandW * 1.28f, BandH * 2.35f, 0.34f * PanelA, ColInkDeep);

	const float OrnY = Top - 9.0f * U;
	const float RuleHalf = FMath::Min(FMath::Max(BandW * 0.42f, 86.0f * U), 210.0f * U);
	// 爻象刻度：字幕上方的八卦签
	DrawGlyphStrip(Ui, Cx - 28.0f * U, OrnY - 7.5f * U, 56.0f * U, 3.0f * U, 23, ColIvoryDim, 0.42f * PanelA);
	Ui.Line(Cx - RuleHalf, OrnY, Cx - 10.0f * U, OrnY, ColOutline, 2.2f, 0.24f * PanelA);
	Ui.Line(Cx + 10.0f * U, OrnY, Cx + RuleHalf, OrnY, ColOutline, 2.2f, 0.24f * PanelA);
	Ui.Line(Cx - RuleHalf, OrnY, Cx - 10.0f * U, OrnY, ColGold, 1.0f, 0.86f * PanelA);
	Ui.Line(Cx + 10.0f * U, OrnY, Cx + RuleHalf, OrnY, ColGold, 1.0f, 0.86f * PanelA);
	Ui.Diamond(Cx, OrnY, 2.4f * U, ColAmber, 0.85f, 0.94f * PanelA);
	Ui.Diamond(Cx - RuleHalf, OrnY, 1.8f * U, ColGold, 0.75f, 0.80f * PanelA);
	Ui.Diamond(Cx + RuleHalf, OrnY, 1.8f * U, ColGold, 0.75f, 0.80f * PanelA);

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
		const float Slide = (1.0f - EaseOutCubic(Clamp01(Age / OverlayPlan.ToastInSeconds))) * 5.0f * U;
		if (SpeakerH > 0.0f)
		{
			const float SpW = static_cast<float>(Ui.MeasureTracked(Speaker, SpeakerS, 1.2f * U).X);
			if (bVoice && SafeHalf > 142.f*U)
			{
				const float K=Ui.KeyCapWidth(TEXT("Enter"),.72f*U);
				const float X=Cx+FMath::Clamp(RuleHalf,136.f*U,SafeHalf)-Ui.Measure(TBLoc::Get(TEXT("cg.202")),SpeakerS).X;
				Ui.KeyCap(X-K-6*U,Top+Slide+.5f*Ui.LineHeight(SpeakerS)-8*U,TEXT("Enter"),ColIvory,.72f*U,.82f*PanelA,16*U);
				Ui.Text(TBLoc::Get(TEXT("cg.202")),X,Top+Slide,ColIvory,SpeakerS,0,true,.84f*PanelA);
			}
			Ui.DrawTracked(Speaker, Cx - SpW * 0.5f, Top + Slide, ColHoloCyan, SpeakerS, 1.2f * U, 0, true, 0.92f * PanelA);
			Ui.Line(Cx - SpW * 0.5f - 14.0f * U, Top + Slide + Ui.LineHeight(SpeakerS) * 0.55f, Cx - SpW * 0.5f - 5.0f * U, Top + Slide + Ui.LineHeight(SpeakerS) * 0.55f, ColHoloCyan, 0.75f, 0.62f * PanelA);
			Ui.Line(Cx + SpW * 0.5f + 5.0f * U, Top + Slide + Ui.LineHeight(SpeakerS) * 0.55f, Cx + SpW * 0.5f + 14.0f * U, Top + Slide + Ui.LineHeight(SpeakerS) * 0.55f, ColHoloCyan, 0.75f, 0.62f * PanelA);
		}
		const float YIn = Top + SpeakerH + Slide;
		for (int32 I = 0; I < InLines.Num(); ++I)
		{
			Ui.Text(InLines[I], Cx, YIn + static_cast<float>(I) * Step, ColIvory, Scale, 1, true, PanelA);
		}
	}
	return bTopAnchor ? (Top + TotalH + 2.0f * U) : (Top - OrnH);
}

// ============================================================================
// Retinal countdown. A moving excitation leaves a persistent, stationary trace.
void DrawRescue(FUI& Ui, const AThreeBodyGameMode* GM, float Alpha)
{
	if (Alpha<=.01f) return;
	const float U=Ui.U, Cx=Ui.SW*.5f, Cy=Ui.SH*.5f;
	const float Left=FMath::Max(0.f,GM->GetRescueRemaining());
	const int32 Tick=FMath::CeilToInt(Left*10.f);
	const float S=FMath::Min(1.95f*U,Ui.SW/220.f);
	const FLinearColor Silver(.73f,.86f,1.f);
	const FLinearColor Pearl(.98f,.99f,1.f);
	// Continuous cubic splines in optical, tabular numeral space. Flatten once.
	using V=FVector2D;
	static const TArray<TArray<V>> Figures=[]()
	{
		TArray<TArray<V>> Result;
		Result.SetNum(10);
		int32 N=0;
		auto Move=[&](int32 D,double X,double Y){N=D; Result[N].Emplace(X,Y);};
		auto Line=[&](double X,double Y)
		{
			const V A=Result[N].Last(),Delta=V(X,Y)-A;
			const int32 Steps=FMath::Max(1,FMath::CeilToInt(Delta.Size()/1.6));
			for(int32 J=1;J<=Steps;++J) Result[N].Add(A+Delta*(double(J)/Steps));
		};
		auto Curve=[&](double X1,double Y1,double X2,double Y2,double X3,double Y3)
		{
			const V A=Result[N].Last(),B(X1,Y1),C(X2,Y2),D(X3,Y3);
			for(int32 J=1;J<=9;++J)
			{
				const double T=J/9., R=1.-T;
				Result[N].Add(A*(R*R*R)+B*(3.*T*R*R)+C*(3.*T*T*R)+D*(T*T*T));
			}
		};
		Move(0,0,-10); Curve(4.4,-10,5.5,-5.3,5.5,0); Curve(5.5,5.3,4.4,10,0,10);
		Curve(-4.4,10,-5.5,5.3,-5.5,0); Curve(-5.5,-5.3,-4.4,-10,0,-10);
		Move(1,-4,-6.5); Line(.8,-10); Line(.8,10);
		Move(2,-5.4,-5.1); Curve(-5.1,-11.9,5.4,-11.7,5.4,-5.1);
		Curve(5.4,-.8,-1.1,4.1,-5.6,9.8); Line(5.8,9.8);
		Move(3,-5,-6.2); Curve(-3.5,-12.2,5.1,-10.6,5.1,-5.5);
		Curve(5.1,-2,2.6,-.6,-1,-.6); Curve(3,-.6,5.7,.8,5.7,4.4);
		Curve(5.7,11,-3.8,12,-5.7,5.9);
		Move(4,3,10); Line(3,-10); Line(-6.5,4); Line(6.4,4);
		Move(5,5,-9.8); Line(-4.1,-9.8); Line(-5,-.4);
		Curve(-.7,-4.6,5.5,-2.3,5.5,3.6); Curve(5.5,11.4,-3.6,12,-5.5,6);
		Move(6,4.7,-7.6); Curve(1,-13,-5.7,-9.6,-5.7,1);
		Curve(-5.7,13.8,5.6,11.5,5.6,3.8); Curve(5.6,-3.7,-4.1,-4.3,-5.6,2.5);
		Move(7,-5.8,-9.8); Line(5.8,-9.8); Line(-2.8,10);
		Move(8,0,-.6); Curve(-7,-.6,-6.7,-10,0,-10); Curve(6.7,-10,7,-.6,0,-.6);
		Curve(-7.9,-.6,-7.9,10,0,10); Curve(7.9,10,7.9,-.6,0,-.6);
		for(const V& P:Result[6]) Result[9].Add(-P);
		return Result;
	}();
	const int32 Digits[]={0,0,0,(Tick/10)%10,Tick%10};
	const float Centers[]={-45,-27,-1,17,42};
	// Arc length gives the same exposure speed to straight and curved strokes.
	static const TArray<TArray<float>> Distance=[]()
	{
		TArray<TArray<float>> Table;
		for(const auto& Path:Figures)
		{
			auto& D=Table.AddDefaulted_GetRef();
			D.Add(0.f);
			for(int32 J=1;J<Path.Num();++J) D.Add(D.Last()+float((Path[J]-Path[J-1]).Size()));
			const float Total=D.Last();
			for(float& Value:D) Value/=Total;
		}
		return Table;
	}();
	// Reconstruct the previous exposure from the countdown, not frame history.
	// The first 6.0 lasts one tenth; the units change at 5.9, 4.9, etc.
	const float Elapsed=FMath::Clamp(6.f-Left,0.f,6.f);
	const float TenthAge=FMath::Clamp(Tick*.1f-Left,0.f,.1f);
	const float SecondAge=Tick==60 ? Elapsed : (9-Tick%10)*.1f+TenthAge;
	for(int32 I=0;I<5;++I)
	{
		const V Origin(Cx+Centers[I]*S,Cy);
		const bool Fast=I==4;
		const float Period=Fast?.1f:I==3?.5f:.84f;
		const float Write=Fast?.061f:I==3?.24f:.28f;
		const float Age=Fast?TenthAge:I==3?FMath::Fmod(SecondAge,Period):FMath::Fmod(Elapsed+(3-I)*.28f,Period);
		const float SinceChange=Fast?TenthAge:SecondAge;
		const float Fade=Fast?.062f:.16f;
		const bool Changed=I>=3 && Tick<60;
		Ui.Glow(Origin.X,Cy,25*S,38*S,.14f*Alpha,ColInkDeep);
		for(int32 Old=Changed && SinceChange<Fade ? 1:0;Old>=0;--Old)
		{
			const int32 Digit=Old?(Digits[I]+1)%10:Digits[I];
			const auto& Path=Figures[Digit];
			const auto& D=Distance[Digit];
			const float Clock=Old?Period+SinceChange:Age;
			for(int32 J=1;J<Path.Num();++J)
			{
				const float Along=(D[J-1]+D[J])*.5f;
				float Trail=Clock-Write*Along;
				if(Trail<0.f)
				{
					if(Changed && SinceChange<Write) continue;
					Trail+=Period;
				}
				// The start fades first. The last stroke survives the rollover briefly.
				float Power=.27f+.73f*FMath::Exp(-2.7f*Trail/Period);
				if(I>=3)
				{
					const float End=Old ? -SinceChange : (Fast?.1f:Tick==60?.1f:1.f)-SinceChange;
					const float FadeStart=Fade*(-1.05f+.95f*Along);
					Power*=1.f-FMath::SmoothStep(FadeStart,FadeStart+Fade,-End);
				}
				if(Power<.01f) continue;
				const V A=Origin+Path[J-1]*double(S),B=Origin+Path[J]*double(S);
				Ui.Line(A.X,A.Y,B.X,B.Y,ColInkDeep,3.4f,.43f*Alpha*Power);
				Ui.Line(A.X,A.Y,B.X,B.Y,Silver,2.7f,.29f*Alpha*Power*Power);
				Ui.Line(A.X,A.Y,B.X,B.Y,Pearl,1.18f,Alpha*Power);
			}
			if(!Old && Age<Write)
			{
				const float Head=Age/Write;
				int32 K=1;
				while(K+1<D.Num() && D[K]<Head) ++K;
				const float T=(Head-D[K-1])/FMath::Max(.0001f,D[K]-D[K-1]);
				const V P=Origin+(Path[K-1]+(Path[K]-Path[K-1])*double(T))*double(S);
				const float E=Alpha*FMath::SmoothStep(0.f,.08f,FMath::Min(Head,1.f-Head));
				Ui.Glow(P.X,P.Y,22*U,15*U,.52f*E,Silver);
				Ui.Disc(P.X,P.Y,1.16f*U,Pearl,E);
			}
		}
	}
	for(const V Dot:{V(-14,-4),V(-14,5),V(29.5,9.5)})
	{
		const float X=Cx+Dot.X*S,Y=Cy+Dot.Y*S;
		Ui.Disc(X,Y,1.95f*U,ColInkDeep,.46f*Alpha);
		Ui.Disc(X,Y,1.16f*U,Pearl,Alpha);
	}
	const float Y=Cy+10*S+30*U;
	Ui.Glow(Cx,Y+10*U,460*U,70*U,.68f*Alpha,ColInkDeep);
	TArray<FRichRun> Runs;
	BuildPromptRuns(UiLabel(TEXT("hud.rescue.action")),Runs);
	const float AS=.91f*U, KS=.82f*U;
	const FString Title=UiLabel(TEXT("hud.rescue.title"));
	const float TitleW=Ui.MeasureTracked(Title,AS,1.4f*U).X;
	const float X=Cx-(TitleW+18*U+MeasureRichRuns(Ui,Runs,AS,KS))*.5f;
	Ui.DrawTracked(Title,X,Y,MixColor(ColIvory,ColDanger,.55f),AS,1.4f*U,0,true,Alpha);
	DrawRichRuns(Ui,Runs,X+TitleW+18*U,Y,AS,KS,ColIvory,ColIvory,ColIvory,Alpha,0);
}

// ============================================================================
// 普通 HUD：巨摆节律（仅在 F 区/危险时出现）——底部中央无卡片条：
// 十三枚同步摆针 + 中线危险带 + 8 秒一轮 / 4 秒一隙 + 距中线秒数
// ============================================================================
float DrawPendulum(FUI& Ui, const AThreeBodyGameMode* GM, float BottomY, float Alpha)
{
	if (Alpha <= 0.01f) return BottomY;
	const float U = Ui.U;
	const float W = FMath::Clamp(Ui.SW * 0.44f, 380.0f * U, 580.0f * U);
	const float Cx = Ui.SW * 0.5f;
	const float X = Cx - W * 0.5f;
	const float Phase = FMath::Clamp(GM->GetPendulumPhase01(), 0.0f, 1.0f);
	const float Ttc = GM->GetPendulumTimeToCenter();
	const bool bDanger = DisplayFrame.Has(64);
	const float Pulse = 0.72f + 0.28f * FMath::Sin(Ui.Time * 6.0f);
	const FLinearColor DC = bDanger ? ColDanger : ColHoloCyan;
	const FString TitleText = UiLabel(TEXT("hud.pendulum.title"));
	const FString TtcStr = UiFormat(UiLabel(TEXT("hud.pendulum.ttc")), { UiFixed1(Ttc) });
	const FString CycleText = UiLabel(TEXT("hud.pendulum.cycle"));
	const float TitleS = 0.84f * U;
	const float SmallS = 0.74f * U;
	const float StateS = 0.82f * U;
	const float Row1H = Ui.LineHeight(TitleS);
	const float Row3H = Ui.LineHeight(StateS);
	const float PlotH = 32.0f * U;
	const float H = Row1H + 4.0f * U + PlotH + 2.0f * U + Row3H + 4.0f * U;
	const float Top = BottomY - H;

	Ui.Glow(Cx, Top + H * 0.5f, W * 1.30f, H * 2.4f, 0.34f * Alpha, ColInkDeep);
	// 顶部细线 + 中心菱形
	Ui.Line(X, Top + 0.8f * U, Cx - 6.0f * U, Top + 0.8f * U, bDanger ? ColDanger : ColHairline, 0.8f, (bDanger ? 0.72f * Pulse : 0.55f) * Alpha);
	Ui.Line(Cx + 6.0f * U, Top + 0.8f * U, X + W, Top + 0.8f * U, bDanger ? ColDanger : ColHairline, 0.8f, (bDanger ? 0.72f * Pulse : 0.55f) * Alpha);
	Ui.Diamond(Cx, Top + 0.8f * U, 2.0f * U, bDanger ? ColDanger : ColAmber, 0.75f, 0.86f * Alpha);

	// Row 1：标题 + 距中线秒数
	Ui.Diamond(X + 4.0f * U, Top + Row1H * 0.5f + 1.0f * U, 2.2f * U, bDanger ? ColDanger : ColAmber, 0.85f, 0.90f * Alpha);
	Ui.Text(TitleText, X + 11.0f * U, Top + 1.0f * U, ColIvory, TitleS, 0, true, 0.94f * Alpha);
	const float TtcS = 0.84f * U;
	Ui.Text(TtcStr, X + W, Top + 1.0f * U + (Row1H - Ui.LineHeight(TtcS)) * 0.5f, DC, TtcS, 2, true, 0.97f * Alpha);

	// 十三枚同步摆针（像大地上竖立的一座座走动的钟表）
	const float PlotTop = Top + 1.0f * U + Row1H + 4.0f * U;
	const float PivotY = PlotTop + 4.5f * U;
	const float RodLen = 20.0f * U;
	const float BaseY = PivotY + RodLen;
	const float X0 = X + 10.0f * U;
	const float X1 = X + W - 10.0f * U;
	const float Stroke = FMath::Sin(Phase * 2.0f * PI);
	const bool bInZone = FMath::Abs(Stroke) < 0.30f;
	const float BandHalf = (X1 - X0) * 0.085f;
	Ui.Line(X0, BaseY + 3.0f * U, X1, BaseY + 3.0f * U, ColHairline, 0.75f, 0.52f * Alpha);
	Ui.Line(Cx, PlotTop, Cx, BaseY + 4.0f * U, ColDanger, 0.8f, (bInZone ? 0.62f + 0.20f * Pulse : 0.32f) * Alpha);
	Ui.Line(X0 + (X1 - X0) * 0.125f, BaseY + 3.0f * U, X0 + (X1 - X0) * 0.875f, BaseY + 3.0f * U, ColIvoryDim, 0.65f, 0.22f * Alpha);
	for (int32 I = 0; I < 13; ++I)
	{
		const float Tx = X0 + (X1 - X0) * (static_cast<float>(I) + 0.5f) / 13.0f;
		if (FMath::Abs(Tx - Cx) < BandHalf)
		{
			Ui.Line(Tx, PlotTop, Tx, BaseY + 2.5f * U, ColDanger, 0.65f, 0.20f * Alpha);
		}
		Ui.Disc(Tx, PivotY, 1.55f * U, ColIvoryDim, 0.86f * Alpha);
		const float Ang = Stroke * 0.74f;
		const float Bx = Tx + FMath::Sin(Ang) * RodLen;
		const float By = PivotY + FMath::Cos(Ang) * RodLen;
		const FLinearColor RodC = (bDanger || bInZone) ? ColDanger : ColHoloCyan;
		Ui.Line(Tx, PivotY, Bx, By, RodC, 1.05f, 0.84f * Alpha);
		Ui.Disc(Bx, By, 2.3f * U, RodC, 0.94f * Alpha);
		if (I == 6) Ui.Ring(Bx, By, 4.4f * U, RodC, 0.75f, 0.46f * Alpha, 12);
	}

	// Row 3：状态（左） + 8 秒一轮 / 4 秒一隙（右）
	const float Row3Y = PlotTop + PlotH + 1.0f * U;
	if (bDanger) Ui.Disc(X + 3.0f * U, Row3Y + Row3H * 0.5f, 2.5f * U, DC, Pulse * Alpha);
	else Ui.Diamond(X + 3.0f * U, Row3Y + Row3H * 0.5f, 2.0f * U, DC, 0.8f, 0.86f * Alpha);
	const float StateS2 = Ui.FitScale(DisplayFrame.Swing, StateS, W * 0.54f, 0.66f * U);
	Ui.Text(DisplayFrame.Swing, X + 10.0f * U, Row3Y, DC, StateS2, 0, true, 0.94f * Alpha);
	Ui.Text(CycleText, X + W, Row3Y + (Row3H - Ui.LineHeight(SmallS)) * 0.5f, ColIvoryDim, SmallS, 2, true, 0.86f * Alpha);
	return Top;
}

// ============================================================================
// 普通 HUD：左下“行记”对话/履迹条（位于生命面板上方；新条目自上而下衔接，旧句短暂回声）
// Pulse 来自 DrawHUD 的 JournalPulse（1 → 0）；HideAlpha 在失温求援时淡出以让出危机焦点。
// ============================================================================
float DrawChronicle(FUI& Ui, const AThreeBodyGameMode* GM, float BottomY, float Pulse, float HideAlpha)
{
	const float Alpha = Clamp01(HideAlpha)*FMath::SmoothStep(0.f,.13f,Pulse);
	if (Alpha <= 0.01f) return BottomY;
	const FString Latest = GM->GetJournalLine(0);
	if (Latest.IsEmpty()) return BottomY;
	const FString Prev = GM->GetJournalLine(1);
	const float U = Ui.U;
	const float X = OverlayPlan.HudSideMargin * U;
	const float W = FMath::Min(Ui.SW * 0.27f, 420.0f * U);
	const float Scale = 0.86f * U;
	const float Indent = 14.0f * U;
	const float LH = Ui.LineHeight(Scale);
	const float Step = LH + 6.f * U;
	const float P = Clamp01((Pulse-.70f)/.30f);
	const bool bHasPrev = !Prev.IsEmpty();
	const TArray<FString> Lines = Ui.WrapLines(Latest, W - Indent, Scale, 2);
	const float CurH = Lines.Num() > 0 ? static_cast<float>(Lines.Num()) * Step - 6.f * U : 0.0f;
	if (CurH <= 0.0f) return BottomY;
	const float EchoS = 0.80f * U;
	const float EchoStep = Ui.LineHeight(EchoS) + 3.0f * U;
	const float CurTop = BottomY - CurH;
	const float BlockTop = CurTop - (bHasPrev ? EchoStep + 4.0f * U : 0.0f);
	const float BlockH = CurH + (bHasPrev ? EchoStep + 4.0f * U : 0.0f);
	const float NewA = bHasPrev ? Clamp01((1.0f - P) / 0.24f) : 1.0f;
	const float EchoA = bHasPrev ? P * 0.46f : 0.0f;

	// JFO：无卡片衬底，仅极低透明冷黑晕 + 左侧细全息青线/小菱形（对话履迹）
	const float ScrimTop = (bHasPrev && EchoA > 0.01f) ? BlockTop : CurTop;
	const float ScrimH = (CurTop + CurH) - ScrimTop;
	Ui.Glow(X + W * 0.42f, ScrimTop + ScrimH * 0.5f, W * 1.25f, FMath::Max(40.0f * U, ScrimH * 2.4f + 12.0f * U), 0.30f * Alpha, ColInkDeep);

	const float LineX = X + 3.0f * U;
	Ui.Line(LineX, ScrimTop + 2.0f * U, LineX, CurTop - 2.0f * U, ColHairline, 0.75f, (0.50f + 0.30f * P) * Alpha);
	Ui.Line(LineX, CurTop + 2.0f * U, LineX, CurTop + FMath::Max(CurH - 2.0f * U, LH * 0.5f + 2.0f * U), ColHoloCyan, 0.9f, (0.55f + 0.30f * P) * Alpha);
	Ui.Diamond(LineX, CurTop + LH * 0.5f, 2.7f * U, ColHoloCyan, 0.85f, (0.78f + 0.20f * P) * Alpha * FMath::Max(NewA, 0.25f));
	Ui.Disc(LineX, CurTop + LH * 0.5f, 1.0f * U, ColHoloCyan, 0.92f * Alpha * FMath::Max(NewA, 0.25f));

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
			Ui.Text(Lines[I], X + Indent, CurTop + static_cast<float>(I) * Step + SlideIn, ColIvoryDim, Scale, 0, true, 0.94f * Alpha * NewA);
		}
	}
	return ScrimTop - 4.0f * U;
}

// ============================================================================
// 普通 HUD：右下常驻键位（M 舆图 + 次要 H 隐界；完整键位表仍在舆图页脚）
// ============================================================================
void DrawKeyHints(FUI& Ui)
{
	const float U = Ui.U;
	const float RX = Ui.SW - OverlayPlan.HudSideMargin * U;
	const float Bottom = Ui.SH - OverlayPlan.HudBottomMargin * U;
	const float KeyScale = 0.76f * U;
	const float LblScale = 0.84f * U;
	const float KH = Ui.KeyCapHeight(KeyScale);
	const float RowTop = Bottom - KH;

	const FString Key1 = TEXT("M");
	const FString Lbl1 = UiLabel(TEXT("hud.key.map"));
	const float K1W = Ui.KeyCapWidth(Key1, KeyScale);
	const float L1W = static_cast<float>(Ui.Measure(Lbl1, LblScale).X);
	const FString Key2 = TEXT("H");
	const FString Lbl2 = UiLabel(TEXT("hud.key.hide"));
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

	// JFO 底右键位：浅色键帽 + 冷灰标签，无底板
	Ui.Glow(RX - TotalW * 0.5f + 2.0f * U, RowTop + KH * 0.5f, TotalW + 64.0f * U, 50.0f * U, 0.34f, ColInkDeep);
	Ui.KeyCap(X0, RowTop, Key1, ColIvory, KeyScale, 1.f);
	Ui.Text(Lbl1, X0 + K1W + GapKeyLbl, RowTop + (KH - Ui.LineHeight(LblScale)) * 0.5f, ColIvory, LblScale, 0, true, 0.92f);
	Ui.Disc(X0 + W1 + GapGroup * 0.5f, RowTop + KH * 0.5f, 1.0f * U, ColIvoryDim, 0.45f);
	const float X2 = X0 + W1 + GapGroup;
	Ui.KeyCap(X2, RowTop + (KH - K2H) * 0.5f, Key2, ColIvoryDim, Key2Scale, 1.f);
	Ui.Text(Lbl2, X2 + K2W + GapKeyLbl, RowTop + (KH - Ui.LineHeight(Lbl2Scale)) * 0.5f, ColIvoryDim, Lbl2Scale, 0, true, 0.76f);
}

// ============================================================================
// 普通 HUD：危机边缘氛围（低透明四角/底缘暗涌；只在失温/低体温/高热时出现，不挡视线）
// ============================================================================
void DrawCrisisAtmosphere(FUI& Ui, const AThreeBodyGameMode* GM)
{
	const float Warmth = GM->GetWarmth();
	const float Heat = GM->GetHeat();
	float Strength = 0.0f;
	FLinearColor C = ColDanger;
	if (DisplayFrame.Has(4))
	{
		C = ColDanger;
		Strength = 0.20f * (0.82f + 0.18f * FMath::Sin(Ui.Time * 6.2f));
	}
	else if (DisplayFrame.Has(8))
	{
		C = ColDanger;
		Strength = 0.12f * Clamp01((25.0f - Warmth) / 25.0f) * (0.78f + 0.22f * FMath::Sin(Ui.Time * 4.4f));
	}
	else if (DisplayFrame.Has(16))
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

// ============================================================================
// 文明档案教学/结局卡（JFO 双栏百科卡 × 三体长夜纪事）：
// 左侧程序化线稿：五层流沙木箱 / 十三巨摆 / 三颗飞星；右侧纪年标题+铜线+原文口吻说明。
// Kind: 0=B 枯树火塘（五层流沙） 1=F 巨摆外环（十三巨摆） 2=长夜结局（三颗飞星）
// ============================================================================
void DrawArchiveCard(FUI& Ui, int32 Kind, float Alpha, float Age)
{
	if (!Ui.CanDraw(Alpha) || Alpha <= 0.01f) return;
	// Archive artwork uses a 1920 x 1080 design grid. Fit the whole dial even in a narrow PIE viewport.
	const float U = FMath::Min(Ui.SW / 1920.f, Ui.SH / 1080.f);
	const float OX = (Ui.SW - 1920.f * U) * .5f;
	const float OY = (Ui.SH - 1080.f * U) * .5f;
	const float X = OX + 352*U, Y = OY + 215*U, W = 1216*U, H = 650*U;
	const float Split = OX + 943*U, ArtCx = OX + 642*U, ArtCy = OY + 540*U, ArtR = 148*U;
	static TStrongObjectPtr<UTexture2D> Plate(LoadObject<UTexture2D>(nullptr, TEXT("/Game/ThreeBody/UI/T_ArchivePlate.T_ArchivePlate")));
	if (Plate.IsValid())
	{
		// Sample only artwork. Replace type and the reference's inactive key with adjacent paper.
		auto Slice = [&](float L, float T, float R, float B, float SrcT = -1.f, float SrcL = -1.f, float SrcH = -1.f, float SrcW = -1.f)
		{
			const float Left = FMath::RoundToFloat(OX + L*U), Top = FMath::RoundToFloat(OY + T*U);
			Ui.TexTile(Plate.Get(), Left, Top, FMath::RoundToFloat(OX + R*U)-Left, FMath::RoundToFloat(OY + B*U)-Top,
				(SrcL < 0 ? L : SrcL)/1920.f, (SrcT < 0 ? T : SrcT)/1080.f,
				(SrcW<0 ? R-L : SrcW)/1920.f, (SrcH<0 ? B-T : SrcH)/1080.f, FLinearColor::White, Alpha);
		};
		// Extend only the dark margins beyond the design grid, preserving circular artwork.
		if (OX > .5f)
		{
			Slice(-OX/U,0,0,1080,0,0,1080,28);
			Slice(1920,0,1920+OX/U,1080,0,1892,1080,28);
		}
		if (OY > .5f)
		{
			Slice(0,-OY/U,1920,0,0,0,28);
			Slice(0,1080,1920,1080+OY/U,1052,0,28);
		}
		if (Kind == 0) Slice(0,0,984,963);
		else
		{
			Slice(0,0,984,351);
			Slice(0,351,570,659);
			Slice(570,351,716,659,441,752,119);
			Slice(716,351,984,659);
			Slice(0,659,984,963);
			// Continue the upper rim across the clock cutout and cap its axis.
			const float DialY = OY+702*U;
			for (int32 Band=0; Band<3; ++Band)
			{
				const float A = (159+Band*33)*U, B = (66+Band*15)*U;
				for (int32 K=-10; K<10; ++K)
				{
					const float L = .052f*K, R = .052f*(K+1);
					Ui.Line(ArtCx+A*FMath::Sin(L),DialY-B*FMath::Cos(L),
						ArtCx+A*FMath::Sin(R),DialY-B*FMath::Cos(R),
						Band==0 ? ColGold : ColHolo,.75f,Alpha*(Band==0 ? .50f : .22f));
				}
			}
			Ui.Diamond(ArtCx,OY+659*U,6*U,ColGoldBright,1,Alpha);
			Ui.Glow(ArtCx,OY+659*U,56*U,28*U,.45f*Alpha,ColAmber);
			Ui.Glow(ArtCx,ArtCy-85*U,501*U,388*U,.14f*Alpha,ColHolo);
		}
		Slice(1526,0,1920,963);
		Slice(984,0,1526,292);
		Slice(984,292,1526,326,255);
		Slice(984,326,1526,351);
		Slice(984,351,1526,425,272,984,22);
		Slice(984,425,1526,489);
		Slice(984,489,1526,688,580,984,95);
		Slice(984,688,1526,760);
		Slice(984,760,1165,813);
		Slice(1165,760,1344,813,729,1165,30);
		Slice(1344,760,1526,813);
		Slice(984,813,1526,963);
		Slice(0,963,785,1008);
		Slice(785,963,1140,1008,917);
		Slice(1140,963,1920,1008);
		Slice(0,1008,1920,1080);
		Ui.Glow(ArtCx,OY+702*U,125*U,48*U,(.19f+.06f*FMath::Sin(Age*3))*Alpha,ColAmber);
	}
	else
	{
		Ui.Rect(ColInkDeep,0,0,Ui.SW,Ui.SH,.93f*Alpha);
		DrawJfoPanel(Ui,X,Y,W,H,6*U,.95f*Alpha,ColHairline,.88f*Alpha);
	}
	if (Kind == 0 && Plate.IsValid())
	{
		Ui.Glow(OX+477*U,OY+355*U,46*U,36*U,.28f*Alpha,ColHoloCyan);
	}
	else if (Kind == 0)
	{
		// 五层流沙木箱 + 火光年轮
		const float Ty = ArtCy - ArtR * 1.32f;
		const float BoxW = FMath::Min(W * 0.087f, 82.0f * U);
		const float BoxH = FMath::Min(H * 0.088f, 31.0f * U);
		const float BoxGap = 5.0f * U;
		Ui.Glow(ArtCx, Ty + BoxH * 2.5f + BoxGap * 2.0f, BoxW * 2.0f, BoxH * 9.0f, 0.26f * Alpha, ColAmber);
		for (int32 I = 0; I < 5; ++I)
		{
			const float By = Ty + static_cast<float>(I) * (BoxH + BoxGap);
			const float D=BoxW*.24f, Right=ArtCx+BoxW*.5f;
			for(float EdgeY:{By,By+BoxH})
			{
				Ui.Line(Right,EdgeY,Right+D,EdgeY-D*.45f,ColGoldBright,.85f,.64f*Alpha);
				Ui.Line(ArtCx-BoxW*.5f,EdgeY,ArtCx-BoxW*.5f+D,EdgeY-D*.45f,ColGold,.8f,.4f*Alpha);
				Ui.Line(ArtCx-BoxW*.5f+D,EdgeY-D*.45f,Right+D,EdgeY-D*.45f,ColGold,.85f,.43f*Alpha);
			}
			Ui.Line(Right+D,By-D*.45f,Right+D,By+BoxH-D*.45f,ColGoldBright,1,.83f*Alpha);
			Ui.Line(ArtCx - BoxW * 0.5f, By, ArtCx + BoxW * 0.5f, By, ColIvory, 0.9f, 0.78f * Alpha);
			Ui.Line(ArtCx - BoxW * 0.5f, By + BoxH, ArtCx + BoxW * 0.5f, By + BoxH, ColIvory, 0.9f, 0.78f * Alpha);
			Ui.Line(ArtCx - BoxW * 0.5f, By, ArtCx - BoxW * 0.5f, By + BoxH, ColIvory, 0.9f, 0.78f * Alpha);
			Ui.Line(ArtCx + BoxW * 0.5f, By, ArtCx + BoxW * 0.5f, By + BoxH, ColIvory, 0.9f, 0.78f * Alpha);
			// 层内流沙（越往下越满）
			const float Fill = 0.22f + 0.16f * static_cast<float>(I);
			const float SandH = BoxH * 0.62f * Fill;
			Ui.Rect(ColAmber, ArtCx - BoxW * 0.5f + 4.0f * U, By + BoxH - 2.0f * U - SandH, BoxW - 8.0f * U, SandH, 0.62f * Alpha);
			Ui.Line(ArtCx - BoxW * 0.5f + 6.0f * U, By + BoxH - 2.0f * U - SandH, ArtCx, By + BoxH - 2.0f * U - SandH * 0.45f, ColAmber, 0.75f, 0.72f * Alpha);
			Ui.Line(ArtCx + BoxW * 0.5f - 6.0f * U, By + BoxH - 2.0f * U - SandH, ArtCx, By + BoxH - 2.0f * U - SandH * 0.45f, ColAmber, 0.75f, 0.72f * Alpha);
		}
		// 中央落沙
		for (int32 K = 0; K < 20; ++K)
		{
			Ui.Disc(ArtCx, Ty + BoxH * 0.5f + static_cast<float>(K) * (BoxH + BoxGap) * 0.25f, 1.05f * U, ColGoldText, 0.68f * Alpha);
		}
		// 火光年轮 + 太极
		const float RingY = ArtCy + ArtR * 0.82f;
		const float RingRx = ArtR * 1.55f;
		const float RingRy = ArtR * 0.56f;
		for (int32 K = 0; K < 48; ++K)
		{
			const float A0 = static_cast<float>(K) * (2.0f * PI / 48.0f);
			const float A1 = static_cast<float>(K + 1) * (2.0f * PI / 48.0f);
			const float Ax0 = ArtCx + FMath::Cos(A0) * RingRx, Ay0 = RingY + FMath::Sin(A0) * RingRy;
			const float Ax1 = ArtCx + FMath::Cos(A1) * RingRx, Ay1 = RingY + FMath::Sin(A1) * RingRy;
			Ui.Line(Ax0, Ay0, Ax1, Ay1, ColGold, 0.8f, (K % 3 == 0 ? 0.62f : 0.30f) * Alpha);
			if (K % 3 == 0)
			{
				Ui.Line(ArtCx + FMath::Cos(A0) * RingRx * 1.10f, RingY + FMath::Sin(A0) * RingRy * 1.16f,
					ArtCx + FMath::Cos(A0) * RingRx * 1.18f, RingY + FMath::Sin(A0) * RingRy * 1.30f, ColAmber, 0.75f, 0.68f * Alpha);
			}
		}
		DrawTaijiDisc(Ui, ArtCx, RingY, ArtR * 0.62f, ColAmber, 0.86f * Alpha);
	}
	else if (Kind == 1)
	{
		// 十三座同步巨摆 + 火光年轮
		const float BeamY = ArtCy - ArtR * 1.12f;
		const float RodLen = ArtR * 1.67f;
		const float SpanW = FMath::Min(W * 0.30f, 336.0f * U);
		const float Swing = FMath::Sin(Ui.Time * (PI / 4.f)) * 0.34f;
		Ui.Line(ArtCx - SpanW * 0.5f, BeamY, ArtCx + SpanW * 0.5f, BeamY, ColIvory, 1.0f, 0.82f * Alpha);
		Ui.Line(ArtCx - SpanW * 0.5f, BeamY - 3.0f * U, ArtCx + SpanW * 0.5f, BeamY - 3.0f * U, ColIvory, 0.75f, 0.44f * Alpha);
		for (int32 I = 0; I < 13; ++I)
		{
			const float Tx = ArtCx - SpanW * 0.5f + SpanW * (static_cast<float>(I) + 0.5f) / 13.0f;
			Ui.Disc(Tx, BeamY, 1.6f * U, ColIvoryDim, 0.86f * Alpha);
			const float Bx = Tx + FMath::Sin(Swing) * RodLen;
			const float By = BeamY + FMath::Cos(Swing) * RodLen;
			Ui.Line(Tx, BeamY, Bx, By, ColHoloCyan, 0.95f, 0.76f * Alpha);
			Ui.Glow(Bx, By, 14.0f * U, 14.0f * U, 0.26f * Alpha, ColAmber);
			Ui.Disc(Bx,By,8*U,ColInkDeep,Alpha);
			Ui.Ring(Bx,By,8*U,ColGoldBright,.9f,.89f*Alpha,20);
			Ui.Arc(Bx,By,5*U,Deg(188.f),Deg(290.f),ColIvory,.8f,.91f*Alpha,8);
			Ui.Line(Tx,BeamY,Tx,BeamY+RodLen,ColGold,.5f,.15f*Alpha);
			if (I == 6) Ui.Arc(Tx, BeamY, RodLen + 5.0f * U, Deg(60.0f), Deg(120.0f), ColAmber, 0.75f, 0.42f * Alpha, 14);
		}
	}
	else
	{
		// 三颗飞星 + 长夜星野 + 火光年轮
		for (int32 I = 0; I < 26; ++I)
		{
			const float H0 = ThreeBody::Hash2(I * 11 + 5, 3);
			const float H1 = ThreeBody::Hash2(I * 7 + 2, 13);
			Ui.Disc(X + 22.0f * U + H0 * (Split - X - 44.0f * U), Y + 22.0f * U + H1 * (H - 44.0f * U),
				(0.8f + 1.0f * ThreeBody::Hash2(I, 5)) * U, ColIvoryDim, (0.18f + 0.20f * H0)*Alpha);
		}
		for (int32 I = 0; I < 3; ++I)
		{
			const float Sx = ArtCx + (-0.30f + 0.34f * static_cast<float>(I)) * W * 0.20f;
			const float Sy = ArtCy - ArtR * (0.72f - 0.26f * static_cast<float>(I));
			const FLinearColor SC = I == 1 ? ColDanger : (I == 0 ? ColAmber : ColIvory);
			const float Drift = FMath::Fmod(Ui.Time * 2.4f + static_cast<float>(I) * 0.7f, 1.0f);
			const float Tail = (34.0f + 12.0f * static_cast<float>(I)) * U * (0.85f + 0.15f * Drift);
			Ui.Line(Sx - Tail, Sy + Tail * 0.52f, Sx - Tail * 0.25f, Sy + Tail * 0.13f, SC, 2.2f, 0.20f * Alpha);
			Ui.Line(Sx - Tail * 0.8f, Sy + Tail * 0.42f, Sx - Tail * 0.16f, Sy + Tail * 0.08f, SC, 1.25f, 0.55f * Alpha);
			Ui.Line(Sx - Tail * 0.5f, Sy + Tail * 0.26f, Sx - Tail * 0.06f, Sy + Tail * 0.03f, SC, 0.9f, 0.9f * Alpha);
			Ui.Glow(Sx, Sy, 30.0f * U, 30.0f * U, 0.40f * Alpha, SC);
			Ui.Disc(Sx, Sy, (I == 1 ? 4.0f : 3.0f) * U, SC, 0.98f * Alpha);
			IconStar4(Ui, Sx, Sy, (I == 1 ? 8.0f : 6.0f) * U, SC, 0.90f * Alpha);
		}
	}

	FString TitleKey, BodyKey;
	if (Kind == 1) { TitleKey = TEXT("hud.archive.pendulumTitle"); BodyKey = TEXT("hud.archive.pendulumBody"); }
	else if (Kind == 2) { TitleKey = TEXT("hud.archive.endingTitle"); BodyKey = TEXT("hud.archive.endingBody"); }
	else { TitleKey = TEXT("hud.archive.fireTitle"); BodyKey = TEXT("hud.archive.fireBody"); }
	const float RX = OX+995*U, RW = 518*U;
	auto Label = [&](const FString& Str, float AtX, float MidY, float Size, float Tracking, FColor Ink, int32 Align)
	{
		const float BaseWidth = Ui.MeasureTracked(Str,Size*U,Tracking*U).X;
		const float Fit = FMath::Min(1.f,RW/FMath::Max(1.f,BaseWidth));
		const float Scale = Size*U*Fit;
		Ui.DrawTracked(Str,AtX,OY+MidY*U-Ui.LineHeight(Scale)*.5f,FLinearColor::FromSRGBColor(Ink),Scale,Tracking*U*Fit,Align,false,Alpha);
	};
	Label(UiLabel(TEXT("hud.archive.eyebrow")),RX,311,1.46f,9.6f,FColor(135,154,175),0);
	Label(UiLabel(*TitleKey),RX,388,3.95f,5,FColor(232,237,242),0);
	Label(UiLabel(TEXT("hud.archive.foot")),Ui.SW*.5f,983,1.42f,5,FColor(112,135,155),1);
	const float BodyS = (Kind == 1 ? 1.30f : 1.46f)*U;
	const auto Lines = Ui.WrapLines(UiLabel(*BodyKey),RW,BodyS,6);
	for (int32 I=0; I<Lines.Num(); ++I)
	{
		Ui.Text(Lines[I],RX,OY+(522+33*I)*U-Ui.LineHeight(BodyS)*.5f,
			FLinearColor::FromSRGBColor(FColor(185,202,217)),BodyS,0,false,Alpha);
	}

	const float Remain = 1-Clamp01(Age/(Kind==2 ? 9.f : 5.f));
	const float CY = OY+784*U, CX = RX+RW*.5f, Radius = 91*U;
	const float Spark = CX+Radius*(2*Remain-1);
	Ui.Line(CX-Radius,CY,CX+Radius,CY,ColHairline,1,.7f*Alpha);
	Ui.Line(CX-Radius,CY,Spark,CY,ColGold,1,.85f*Alpha);
	Ui.Glow(Spark,CY,46*U,22*U,.44f*Alpha,ColAmber);
	Ui.Diamond(Spark,CY,4*U,ColGoldBright,1,Alpha);
}
