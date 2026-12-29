#include "ThreeBodyHUD.h"
#include "ThreeBodyLocalization.h"
#include "ThreeBodyFireBridge.h"
#include "ThreeBodyGameMode.h"
#include "ThreeBodyCharacter.h"
#include "ThreeBodyPlayerController.h"
#include "ThreeBodyMath.h"
#include "Generated/ThreeBodyWorldData.h"
#include "ThreeBody.h"

#include "Engine/Canvas.h"
#include "MediaPlayer.h"
#include "MediaTexture.h"
#include "MediaSoundComponent.h"
#include "Blueprint/GameViewportSubsystem.h"
#include "Blueprint/WidgetLayoutLibrary.h"
#include "Components/TextBlock.h"
#include "Misc/ScopeExit.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/Texture.h"
#include "Engine/Texture2D.h"
#include "TextureResource.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "Misc/Paths.h"
#include "UObject/Package.h"
#include "UObject/UObjectGlobals.h"
#include "CanvasItem.h"
#include "CanvasTypes.h"
#include "BatchedElements.h"
#include "Components/InputComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "AudioDevice.h"
#include "Kismet/GameplayStatics.h"
#include "Engine/LevelStreaming.h"
#if !UE_BUILD_SHIPPING
#include "ThreeBodyGM.h"
#include "Kismet/GameplayStatics.h"
#endif

// 朝歌之路 · Canvas HUD（HUDNext 电影化细节重制）。
// 普通 HUD 与共享绘制层（既有中文字体、程序化形状贴图、行内键帽、宽字距标题、图标）位于私有
// ThreeBodyHUDLook.inl，仍只在 ThreeBodyHUD.cpp 编译单元内；不改 ThreeBodyHUD.h 的类布局、
// 反射声明、构建配置或资源资产，便于同一常驻编辑器 Live Coding 热更新。
// HUDNext 要点：
//  - 轻量化局部羽化墨晕替代厚重圆角面板；顶左紧凑地点 / 顶中日晷与行路针 / 顶右当前目标 /
//    底左体温·热暴露·行囊与“行记”对话履迹 / 底中行内键帽交互·观星·字幕·巨摆·求援 / 底右 M·H 键位。
//  - 探索导航：日晷下方行路针指出下一处未访地标方向与距离；危机氛围只做低透明四角暗涌。
//  - 字幕连续过渡：ToastAge < 0 表示上一条 → 当前条交叉淡入；重复抵达 Toast 仍与揭示卡去重。
namespace
{
	struct FOverlayPlan
	{
		float BannerAlpha;
		float Scale;
		int32 Layers;
		float LeftColumn, ToastCrossSeconds, ToastInSeconds, HudSideMargin, HudTopMargin, HudBottomMargin;
	};
	FOverlayPlan OverlayPlan{};

#include "ThreeBodyHUDLook.inl"

	// ========================================================================
	// Both information layers share a single north-up projection.
	struct FMapLayout
	{
		float SheetX, SheetY, SheetW, SheetH;
	};

	FVector2D MapToSheet(float WorldX, float WorldZ, const FMapLayout& L)
	{
		return FVector2D(
			L.SheetX + (WorldX + 768.0f) / 1536.0f * L.SheetW,
			L.SheetY + (WorldZ + 384.0f) / 768.0f * L.SheetH);
	}

}

// ============================================================================
// AThreeBodyHUD
// ============================================================================

AThreeBodyHUD::AThreeBodyHUD()
{
	PrimaryActorTick.bCanEverTick = false;
}

void AThreeBodyHUD::EnsureMapTexture()
{
	if (bTriedMapTexture) return;
	bTriedMapTexture = true;
	using namespace ThreeBodyWorldData;
	constexpr int32 W=1536,H=768;
	UTexture2D* Tex=UTexture2D::CreateTransient(W,H,PF_B8G8R8A8);
	if (!Tex) return;
	Tex->SRGB=true;
	Tex->Filter=TF_Bilinear;
	TArray<FColor> Pixels;
	Pixels.SetNumUninitialized(W*H);
	// Rasterize from the exported elevation field once, never read back the scene.
	const auto& Z=TerrainHeights();
	if(Z.Num()!=TerrainCols*TerrainRows) return;
	for(int32 J=0;J<H;++J)
	{
		for(int32 I=0;I<W;++I)
		{
			const int32 K=J/3*TerrainCols+I/3;
			const float A=Z[K],B=Z[K+1],C=Z[K+TerrainCols],D=Z[K+TerrainCols+1];
			const float Fx=(I%3+.5f)/3,Fy=(J%3+.5f)/3;
			const float Height=FMath::Lerp(FMath::Lerp(A,B,Fx),FMath::Lerp(C,D,Fx),Fy);
			const float Dx=FMath::Lerp(B-A,D-C,Fy),Dy=FMath::Lerp(C-A,D-B,Fx);
			const float Slope=FMath::Min(1.f,(FMath::Abs(Dx)+FMath::Abs(Dy))*.27f);
			uint32 N=uint32(J*W+I)*747796405u+2891336453u;
			N=((N>>((N>>28)+4))^N)*277803737u;
			const float Grain=float((N^(N>>22))&65535)/65535.f;
			const float X=(I+.5f)/W*2-1,Y=(J+.5f)/H*2-1;
			const float Mask=(1-FMath::SmoothStep(.68f,1.f,FMath::Abs(X)))*(1-FMath::SmoothStep(.61f,1.f,FMath::Abs(Y)));
			auto Iso=[&](float Interval,float Width)
			{
				const float Q=Height/Interval;
				const float Dist=FMath::Abs(Q-FMath::RoundToFloat(Q))*Interval;
				return 1-FMath::SmoothStep(.0f,Width*(.16f+Slope),Dist);
			};
			const float Light=FMath::Clamp(.44f+(Dx-Dy)*.15f,.08f,1.f);
			const float Trace=Iso(12,.98f)*39+Iso(3,.48f)*15;
			const float Etching=(Trace+Slope*Light*(11+Grain*43)+Grain*4)*(.22f+1.30f*Grain);
			const float V=Mask*(.45f+.55f*Light)*(Etching+(Grain>.997f?76*Slope:0));
			Pixels[J*W+I]=FColor(FMath::Min(255.f,3+V*.21f),FMath::Min(255.f,8+V*.75f),FMath::Min(255.f,16+V*1.45f),255);
		}
	}
	// Supersampled lake silhouettes share the survey coordinates. Vary emission with
	// shore distance and local relief so no scanline bars show at modest resolutions.
	for(const auto* Shore:{LakeHotOutline,LakeSoakOutline})
	{
		for(int32 Row=0;Row<H;Row++)
		{
			const float North=Row+.5f-384;
			TArray<float,TInlineAllocator<12>> Cross;
			for(int32 I=0;I<LakeOutlineCount;I++)
			{
				const auto& A=Shore[I]; const auto& B=Shore[(I+1)%LakeOutlineCount];
				if((A.Z>North)!=(B.Z>North))
					Cross.Add(768+A.X+(North-A.Z)*(B.X-A.X)/(B.Z-A.Z));
			}
			Cross.Sort();
			for(int32 N=1;N<Cross.Num();N+=2)
			{
				for(int32 Col=FMath::Max(0,FMath::CeilToInt(Cross[N-1]));Col<W && Col<Cross[N];++Col)
				{
					const float Edge=FMath::Min(Col-Cross[N-1],Cross[N]-Col);
					const float Glint=FMath::Exp(-Edge*.17f);
					const float Frost=FMath::PerlinNoise2D(FVector2D(Col*.015f,Row*.014f));
					const float Dust=((uint32(Col*71+Row*177)*2654435761u)>>24)/255.f;
					const float G=FMath::Clamp(.44f+Frost*.23f+Dust*.21f+Glint*.34f+.055f*FMath::Cos(Row*.76f),.05f,1.f);
					Pixels[Row*W+Col]=FColor(3+64*G+Glint*62,105+137*G,177+75*G,255);
				}
			}
		}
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

// ============================================================================
// 入口与呈现状态推进
// ============================================================================

static uint64 ObjectiveFrame = MAX_uint64;

namespace
{
	struct FFrontView
	{
		TWeakObjectPtr<APlayerController> Owner;
		TStrongObjectPtr<UTexture2D> Art;
		int32 Selected=-1,Pin=-1;
		bool Survey=false;
		bool ChartPlan(float W,float H,float X,float Y,int32 Current,bool Click,bool Mark,float (&Out)[18]) const
		{
			auto R=MakeShared<FJsonObject>();
			R->SetStringField(TEXT("section"),TEXT("chart"));
			R->SetNumberField(TEXT("w"),W); R->SetNumberField(TEXT("h"),H);
			R->SetNumberField(TEXT("mx"),X); R->SetNumberField(TEXT("my"),Y);
			R->SetNumberField(TEXT("current"),Current); R->SetNumberField(TEXT("selected"),Selected);
			R->SetNumberField(TEXT("pin"),Pin); R->SetBoolField(TEXT("select"),Click && !Mark);
			R->SetBoolField(TEXT("mark"),Mark);
			TArray<TSharedPtr<FJsonValue>> Points;
			for(const auto& Region:ThreeBodyWorldData::Regions)
			{
				Points.Add(MakeShared<FJsonValueNumber>(Region.X));
				Points.Add(MakeShared<FJsonValueNumber>(Region.Z));
			}
			R->SetArrayField(TEXT("coords"),Points);
			return ThreeBodyRuleQuery::Read(TEXT("hudRuntime"),R,Out);
		}
		TSharedPtr<FJsonObject> Model;
		FString Page=TEXT("title"), Event, Notice;
		bool Title=true, Open=true, OwnPause=false;
		int32 Row=0,Slot=0,Frames=0;
		float Sensitivity=1,Pitch=1,HudSize=1;
		double Cover=0, Reveal=0, Changed=0;
		FVector2D Mouse=FVector2D(-1,-1);
	};
	FFrontView& FrontView()
	{
		static FFrontView View;
		return View;
	}
}

bool ThreeBodyChartInput(AThreeBodyPlayerController* PC, bool Layer, bool Mark)
{
	auto& F=FrontView();
	if(F.Owner.Get()!=PC) return false;
	if(Layer){F.Survey=!F.Survey;return true;}

	int32 W,H;
	float X,Y;
	PC->GetViewportSize(W,H);
	if(!PC->GetMousePosition(X,Y)) return true;
	float Plan[18];
	if(F.ChartPlan(W,H,X,Y,-1,true,Mark,Plan))
	{
		F.Selected=Plan[4]; F.Pin=Plan[5];
		if(Plan[7]>=0 && Plan[7]<ThreeBodyWorldData::NumRegions)
			if(auto* GM=Cast<AThreeBodyGameMode>(PC->GetWorld()->GetAuthGameMode()))
			{
				F.Selected=INDEX_NONE;
				GM->TeleportToRegion(int32(Plan[7]));
			}
	}
	return true;
}

static void DrawChart(FUI& Ui, AThreeBodyGameMode* GM, const float (&P)[18], float Time,UTexture2D* Tex,AThreeBodyCharacter* Hero)
{
	using namespace ThreeBodyWorldData;
	const float X=P[0], Y=P[1], S=P[2];
	const int32 Focus=int32(P[6]);
	if(Focus<0 || Focus>=NumRegions) return;
	const auto& Region=Regions[Focus];
	const FLinearColor Ink(.001f,.0025f,.005f), Paper(.37f,.54f,.7f), Faint(.20f,.32f,.47f), Copper(.84f,.46f,.25f);
	const float U=S*.92f;
	Ui.Rect(Ink,0,0,Ui.SW,Ui.SH,1);
	FMapLayout L;
	L.SheetX=X+P[14]*S; L.SheetY=Y+P[15]*S; L.SheetW=P[16]*S; L.SheetH=P[17]*S;
	const bool Terrain=FrontView().Survey;
	if(Tex) Ui.TexTile(Tex,L.SheetX,L.SheetY,L.SheetW,L.SheetH,0,0,1,1,Terrain ? FLinearColor(1.55f,1.78f,1.92f) : FLinearColor::White,1);
	auto Line=[&](float x,float y,float x2,float y2,FLinearColor C,float Alpha,float Width=.85f)
	{
		Ui.Line(X+x*S,Y+y*S,X+x2*S,Y+y2*S,C,Width,Alpha);
	};
	const FLinearColor Steel(.11f,.25f,.43f);
	if(!Terrain)
	{
		const float CX=X+550*S,CY=Y+298*S;

		Ui.Glow(CX,CY,519*S,498*S,.15f,Copper);
		DrawStarTrail(Ui,CX,CY,100*S,205*S,Time*.035f,Time*.035f+PI*1.27f,64,19,Steel,.39f);
		DrawStarTrail(Ui,CX,CY,71*S,124*S,-Time*.027f,-Time*.027f+PI*.86f,38,28,Copper,.32f);
		FRandomStream Dust(137);
		for(int I=0;I<850;I++)
		{
			const float A=Dust.FRand()*2*PI,R=FMath::Sqrt(Dust.FRand());
			const float D=R*(.3f+.7f*Dust.FRand());
			Ui.Rect(I%4?Faint:Copper,CX+R*FMath::Cos(A)*437*S,CY+R*FMath::Sin(A)*235*S,1,1,.24f*(1-D));
		}
		Ui.Glow(X+55*S,Y+39*S,540*S,288*S,.23f,ColHolo);
		Ui.Glow(X+1050*S,Y+598*S,540*S,320*S,.21f,ColHolo);
	
		for(float R:{61,65,68,84,92,99,145,154,162,190,220,242,315})
			Ui.Ring(CX,CY,R*S,R<106?Copper:Steel,.75f,R<106?.255f:R==315?.018f:.075f,144);
		for(int I=0;I<288;I++)
		{
			const float A=I*2*PI/288,Dx=FMath::Cos(A),Dy=FMath::Sin(A);
			auto Radial=[&](float R,float End,FLinearColor C,float Alpha)
			{
				Line(550+Dx*R,298+Dy*R,550+Dx*End,298+Dy*End,C,Alpha);
			};
			Radial(215,I%12==0?227:221,Copper,.15f);
			Radial(145,I%12==0?69:140,Steel,I%12==0?.15f:.22f);
			if(I%9==0) for(int Row=0;Row<3;Row++)
			{
				const float R=(169+Row*6)*S;
				const bool Split=((I/9)>>Row)&1;
				Ui.Arc(CX,CY,R,A-.063f,Split?A-.009f:A+.063f,Steel,2.3f,.106f,4);
				if(Split) Ui.Arc(CX,CY,R,A+.009f,A+.063f,Steel,2.3f,.106f,3);
			}
		}
		for(int I=0;I<3;I++)
		{
			const float A=Time*.045f+I*2.0944f;
			Ui.Arc(CX,CY,(65+I*17)*S,A,A+1.12f,Copper,.85f,.5f,32);
			const float TX=CX+FMath::Cos(A)*(65+I*17)*S,TY=CY+FMath::Sin(A)*(65+I*17)*S;
			Ui.Glow(TX,TY,19*S,19*S,.42f,Copper);
			Ui.Disc(TX,TY,1.4f*S,Paper,.95f);
		}
		Ui.Arc(CX,CY-31*S,31*S,PI*.5f,PI*1.5f,Copper,.9f,.53f,36);
		Ui.Arc(CX,CY+31*S,31*S,-PI*.5f,PI*.5f,Copper,.9f,.53f,36);
		Ui.Ring(CX,CY-36*S,4*S,Copper,1,.65f,16);
		for(int I=0;I<=5;I++)
		{
			const float B=5+I*8;
			Line(550-B,292+7*I,550+B,292+7*I,Copper,.59f);
		}
		for(int Sign:{-1,1})
		{
			Line(550+Sign*5,292,550+Sign*45,327,Copper,.68f);
			Line(550+Sign*3,293,550+Sign*9,327,Copper,.5f);
		}
	}
	for(int R=0;R<NumRoutes;R++)
	{
		const auto& Route=Routes[R];
		if(Route.bUnlockable && !GM->IsTransportUnlocked()) continue;
		const bool Main=FString(Route.Key)==TEXT("gold");
		for(int I=1;I<Route.NumPoints;I++)
		{
			const auto& A=ThreeBodyPalaceLayout::Point(Route.FirstPoint+I-1);
			const auto& B=ThreeBodyPalaceLayout::Point(Route.FirstPoint+I);
			const auto From=MapToSheet(A.X,A.Z,L), To=MapToSheet(B.X,B.Z,L);
			if(Main)
			{
				// Rounded joins follow the same route anchors without smoothing across junctions.
				const auto& Prev=ThreeBodyPalaceLayout::Point(Route.FirstPoint+FMath::Max(0,I-2));
				const auto& Next=ThreeBodyPalaceLayout::Point(Route.FirstPoint+FMath::Min(Route.NumPoints-1,I+1));
				const auto D0=(To-MapToSheet(Prev.X,Prev.Z,L))*.28;
				const auto D1=(MapToSheet(Next.X,Next.Z,L)-From)*.28;
				auto Last=From;
				for(int J=1;J<=8;J++)
				{
					double T=J/8.0,V=1-T;
					auto End=From*((1+2*T)*V*V)+D0*(T*V*V)+To*((3-2*T)*T*T)-D1*(T*T*V);
					Ui.Line(Last.X,Last.Y,End.X,End.Y,Copper,2.6f,.085f);
					Ui.Line(Last.X,Last.Y,End.X,End.Y,FLinearColor(.95f,.57f,.35f),.92f,.75f);
					Last=End;
				}
			}
			else Ui.Dashed(From.X,From.Y,To.X,To.Y,ColHoloCyan,.8f,2*S,3*S,.38f);
		}
	}
	const FLinearColor Water(.029f,.56f,.97f);
	for(auto Outline:{LakeHotOutline,LakeSoakOutline})
	{
		// Recompose only the wet texels above the brass plate. Canvas lines
		// otherwise darken the emissive water where the engraved rings cross it.
		if(Tex)
		{
			float Lo=384,Hi=-384;
			for(int I=0;I<LakeOutlineCount;I++){Lo=FMath::Min(Lo,Outline[I].Z);Hi=FMath::Max(Hi,Outline[I].Z);}
			const int Rows=FMath::Clamp(FMath::CeilToInt((Hi-Lo)*L.SheetH/768),24,192);
			const float Step=(Hi-Lo)/Rows;
			for(int J=0;J<Rows;J++)
			{
				const float V=Lo+Step*(J+.5f);
				TArray<float,TInlineAllocator<8>> Cuts;
				for(int I=0;I<LakeOutlineCount;I++)
				{
					const auto& A=Outline[I];const auto& B=Outline[(I+1)%LakeOutlineCount];
					if((A.Z>V)!=(B.Z>V)) Cuts.Add(A.X+(V-A.Z)*(B.X-A.X)/(B.Z-A.Z));
				}
				Cuts.Sort();
				for(int K=1;K<Cuts.Num();K+=2)
				{
					auto Top=MapToSheet(Cuts[K-1],V-Step*.5f,L);
					const float UW=(Cuts[K]-Cuts[K-1])/1536;
					Ui.TexTile(Tex,Top.X,Top.Y,L.SheetW*UW,L.SheetH*Step/768+.35f,(Cuts[K-1]+768)/1536,(V-Step*.5f+384)/768,UW,Step/768,FLinearColor::White,1);
				}
			}
		}
		const auto Lake=MapToSheet(Outline==LakeHotOutline?HotWater.X:SoakWater.X,Outline==LakeHotOutline?HotWater.Z:SoakWater.Z,L);
		Ui.Glow(Lake.X,Lake.Y,193*S,90*S,.19f+.028f*FMath::Sin(Time*1.5f),Water);
		for(int I=0;I<LakeOutlineCount;I++)
		{
			const auto& A=Outline[I]; const auto& B=Outline[(I+1)%LakeOutlineCount];
			const auto From=MapToSheet(A.X,A.Z,L),To=MapToSheet(B.X,B.Z,L);
			Ui.Line(From.X,From.Y,To.X,To.Y,FLinearColor(.28f,.94f,1),.74f,.71f);
		}
	}
	auto Box=[&](float A,float B,float W,float H,FLinearColor Color)
	{
		Ui.Rect(Color,X+A*S,Y+B*S,W*S,H*S,1);
	};
	auto Label=[&](const FString& Text,float A,float B,float Width,float Size,FLinearColor Color,int Align=0)
	{
		const float Scale=Ui.FitScale(Text,U*Size,Width*S,U*.68f);
		Ui.Text(Text,X+A*S,Y+B*S-Ui.LineHeight(Scale)*.5f,Color,Scale,Align,false,1);
	};
	for(int H:{-1,1}) for(int V:{-1,1})
	{
		float A=550+H*526,B=309.5f+V*285;
		Line(A,B,A-H*18,B,Paper,.47f); Line(A,B,A,B-V*20,Paper,.47f);
	}
	Ui.DrawTracked(Terrain?TBLoc::Get(TEXT("ui.158")):TBLoc::Get(TEXT("ui.159")),X+50*S,Y+34*S,Faint,1.05f*S,2*S,0,false,.94f);
	Ui.DrawTracked(TBLoc::Get(TEXT("ui.160")),X+48*S,Y+57*S,Paper,2.83f*S,9*S,0,false,1);
	DrawGlyphStrip(Ui,X+50*S,Y+113*S,215*S,7*S,41,Steel,.83f);
	for(int Sign:{-1,1})
	{
		Line(550,31,550+Sign*96,31,Steel,.55f);
		Line(550+Sign*96,31,550+Sign*80,55,Steel,.55f);
		Line(550+Sign*80,55,550,55,Steel,.55f);
	}
	for(int I=0;I<NumRegions;I++)
	{
		const auto& R=Regions[I];
		const auto Pt=MapToSheet(R.X,R.Z,L);
		const float A=Pt.X,B=Pt.Y;
		const bool Seen=(GM->GetVisitedMask()&(1<<I))!=0;
		const auto Tint=I==Focus?Copper:Seen?ColHoloCyan:Faint;
		Ui.Disc(A,B,10*S,Ink,.94f);
		Ui.Ring(A,B,9.5f*S,Tint,.9f,.95f,24);
		Ui.Ring(A,B,7*S,Tint,.75f,.48f,20);
		Label(LetterOf(R.Id),(A-X)/S,(B-Y)/S,12,1.02f,Paper,1);
		const bool Left=I==3;
		const float Tx=A+(Left?-15:15)*S;
		Ui.Text(FString(TBLoc::World(TEXT("region"),R.Key,TEXT("name"))),Tx,B-Ui.LineHeight(U)*.5f,Paper,U,Left?2:0,true,.96f);
		if(Terrain) Ui.Text(FString::Printf(TEXT("%+.0f m"),R.Elev),Tx,B+10*S,ColHoloCyan,.94f*U,Left?2:0,true,.94f);
	}
	const auto Loc=Hero->GetActorLocation();
	auto Player=MapToSheet(Loc.X*.01,Loc.Y*.01,L);
	for(const auto& R:Regions)
	{
		const auto Center=MapToSheet(R.X,R.Z,L);
		if((Center-Player).Size()<14*S) {Player.Y=Center.Y-16*S;break;}
	}
	Ui.Glow(Player.X,Player.Y,34*S,34*S,.68f,ColGood);
	Ui.Ring(Player.X,Player.Y,7*S,ColGood,1,.9f,24);
	Ui.Disc(Player.X,Player.Y,3.4f*S,ColGood,.94f);
	for(float Row:{539,567}) Line(330,Row,770,Row,Steel,.34f);
	Line(345,553,369,553,Copper,.96f,1);
	Label(TBLoc::Get(TEXT("ui.161")),376,553,54,1,Faint);
	Ui.Dashed(X+444*S,Y+553*S,X+466*S,Y+553*S,ColHoloCyan,1,2*S,2*S,.82f);
	Label(TBLoc::Get(TEXT("ui.162")),473,553,36,1,Faint);
	Ui.Disc(X+535*S,Y+553*S,5*S,Water,.95f);
	Label(TBLoc::Get(TEXT("ui.163")),549,553,36,1,Faint);
	Ui.Ring(X+610*S,Y+553*S,6*S,ColGood,.95f,.83f,18);
	Label(TBLoc::Get(TEXT("ui.164")),624,553,36,1,Faint);
	Ui.Ring(X+691*S,Y+553*S,6*S,Faint,.8f,.85f,18);
	Label(TBLoc::Get(TEXT("ui.165")),704,553,64,1,Faint);
	const TCHAR* Keys[]={TEXT("M"),TBLoc::Get(TEXT("ui.166")),TBLoc::Get(TEXT("ui.167")),TEXT("Tab")};
	const TCHAR* Help[]={TBLoc::Get(TEXT("ui.168")),TBLoc::Get(TEXT("ui.169")),TBLoc::Get(TEXT("ui.170")),Terrain?TBLoc::Get(TEXT("ui.171")):TBLoc::Get(TEXT("ui.172"))};
	const float KS=.88f*S,LS=.95f*S;
	float Total=0;
	for(int i=0;i<4;++i)
		Total+=Ui.KeyCapWidth(Keys[i],KS)+Ui.Measure(Help[i],LS).X+(i?23:7)*S;
	float Cursor=X+550*S-Total*.5f;
	const float Mid=Y+584*S;
	for(int i=0;i<4;++i)
	{
		Cursor+=Ui.KeyCap(Cursor,Mid-9*S,Keys[i],ColIvory,KS,1,18*S)+7*S;
		Ui.Text(Help[i],Cursor,Mid-6.8f*LS,Paper,LS,0,false);
		Cursor+=Ui.Measure(Help[i],LS).X+16*S;
	}
	const int32 Count=FMath::CountBits64(uint64(GM->GetVisitedMask()&255));
	const FString Visits=UiFormat(TBLoc::Get(TEXT("ui.173")),{UiInt(Count)});
	FString Goal=GM->GetObjectiveText();
	int32 Sep;
	for(const auto& R:Regions)
	{
		const FString Prefix=LetterOf(R.Id)+TEXT(" ")+TBLoc::World(TEXT("region"),R.Key,TEXT("name"));
		if(Goal.StartsWith(Prefix)) { Goal.RightChopInline(Prefix.Len()); break; }
	}
	Goal.TrimStartInline(); Goal.RemoveFromStart(TEXT(":")); Goal.RemoveFromStart(TEXT("：")); Goal.RemoveFromStart(TEXT("·"));
	Goal.TrimStartAndEndInline();
	if(Goal.FindChar(TEXT('，'),Sep)) Goal.LeftInline(Sep);
	Goal.TrimStartAndEndInline();
	if(Goal.StartsWith(TEXT("："))) Goal.RightChopInline(1);
	if(Goal.Len()>36) { int32 BreakAt=35; Goal.Left(36).FindLastChar(TEXT(' '),BreakAt); Goal=Goal.Left(BreakAt>16?BreakAt:35)+TEXT("…"); }
	TArray<FRichRun> Target;
	BuildPromptRuns(TBLoc::Get(TEXT("ui.174"))+Goal,Target);
	const float FontSize=1.08f*U;
	const float Ratio=FMath::Min(1.f,162*S/FMath::Max(1.f,MeasureRichRuns(Ui,Target,FontSize,.82f*S)));
	DrawRichRuns(Ui,Target,X+550*S,Y+42*S-Ui.LineHeight(FontSize*Ratio)*.5f,FontSize*Ratio,.82f*S*Ratio,Paper,Paper,Paper,1,1);
	Label(UiFormat(TBLoc::Get(TEXT("ui.175")),{GM->GetSkyLabel(),UiInt(FMath::RoundToInt(GM->GetThaw()*100)),Visits}),1050,42,270,1.04f,Faint,2);
	const FLinearColor Card(.003f,.006f,.012f);
	Box(814,288,235,108,Card);
	for(float V:{288,322,358,396}) Line(814,V,1049,V,Steel,.49f);
	for(float A:{814,1049}) Line(A,288,A,396,Steel,.47f);
	Line(899,376,950,376,Copper,.57f);
	Ui.Diamond(X+900*S,Y+376*S,2*S,Copper,.86f,.9f);
	Ui.Glow(X+873*S,Y+262*S,150*S,30*S,.37f,ColHolo);
	Ui.Diamond(X+817*S,Y+262*S,2.2f*S,ColHoloCyan,1,.91f);
	for(float H:{814,1049}) for(float V:{288,396})
	{
		const float Dir=H<900?1.f:-1.f;
		Line(H,V,H+Dir*11,V,Faint,.66f);
		Line(H,V,H,V+(V<300?6:-6),Faint,.66f);
	}
	Ui.Glow(X+896*S,Y+300*S,199*S,76*S,.075f,ColHolo);
	const FString Name=LetterOf(Region.Id)+TEXT("  ")+TBLoc::World(TEXT("region"),Region.Key,TEXT("name"));
	Label(Terrain?TBLoc::Get(TEXT("ui.176")):TBLoc::Get(TEXT("ui.177")),828,262,116,1.22f,Paper);
	Label(Name,828,308,146,1.5f,Paper);
	if(P[4]==Focus) Label(TBLoc::Get(TEXT("ui.178")),1035,308,60,.95f,Copper,2);
	FString Desc(Terrain?TBLoc::World(TEXT("region"),Region.Key,TEXT("sub")):TBLoc::World(TEXT("region"),Region.Key,TEXT("desc")));
	if(Desc.FindChar(TEXT('。'),Sep) || Desc.FindChar(TEXT('.'),Sep)) Desc.LeftInline(Sep+1);
	if(!Terrain && Focus==3) Desc=TBLoc::Get(TEXT("ui.179"));
	const float DS=.91f*U;
	const auto Lines=Ui.WrapLines(Desc,208*S,DS,2);
	for(int32 I=0;I<Lines.Num();I++) Label(Lines[I],828,334+13*I,208,.91f,Faint);
	Label(UiFormat(TBLoc::Get(TEXT("ui.180")),{FString::Printf(TEXT("%+.0f"),Region.Elev)}),834,376,61,.99f,Faint);
	Label(Visits,963,376,50,.98f,Faint);
	const float AX=X+P[8]*S, AY=Y+P[9]*S;
	Ui.Glow(AX,AY,39*S,39*S,.32f,Copper);
	Ui.Ring(AX,AY,(11.4f+.6f*FMath::Sin(Time*2))*S,Copper,1,.9f,32);
	if(P[5]>=0) Ui.Diamond(X+P[10]*S,Y+(P[11]-17)*S,4*S,ColGood,1,1);
}

bool ThreeBodyFrontActive(const APlayerController* PC)
{
	auto& F=FrontView();
	return F.Owner.Get()==PC && (F.Open || F.Cover>0);
}

float ThreeBodyLookScale(const APlayerController* PC,bool Vertical)
{
	auto& F=FrontView();
	if (F.Owner.Get()!=PC) return 1;
	return F.Open || F.Cover>0 ? 0.f : F.Sensitivity*(Vertical?F.Pitch:1.f);
}

void ThreeBodyCoverTravel(UWorld* World)
{
	auto& F=FrontView();
	if (!F.Owner.IsValid() || F.Owner->GetWorld()!=World) return;
	F.Cover=FPlatformTime::Seconds();
	F.Frames=0;
	F.Reveal=0;
}

// Projected orbital diagram for the archive. Decorative only, never a sky forecast.
static void DrawSolarPlate(FUI& Ui,float X,float Y,float R,double Time,float Alpha)
{
	const float Phase=static_cast<float>(FMath::Fmod(Time,628.31853))*.1f;
	const auto Copper=ThreeBody::FromHex(0xCE905F);
	const auto Blue=ThreeBody::FromHex(0x80CDE8);
	Ui.Glow(X,Y,3.8f*R,3.8f*R,.16f,ColHolo,Alpha);
	DrawOrreryBackdrop(Ui,X,Y,R*.90f,Blue,.33f*Alpha);
	Ui.Ring(X,Y,R*1.04f,Blue,.65f,.22f*Alpha,128);
	for(int i=0;i<3;i++)
	{
		const float A=Phase*.5f+i*2*PI/3;
		DrawStarTrail(Ui,X,Y,R*1.085f,R*1.123f,A,A+1.31f,11,i+9,Copper,.57f*Alpha);
	}
	for(int i=0;i<144;i++)
	{
		const float A=2*PI*i/144.f;
		const float Dx=R*FMath::Cos(A),Dy=R*FMath::Sin(A),L=i%12==0?1.106f:1.069f;
		Ui.Line(X+Dx*1.045f,Y+Dy*1.045f,X+Dx*L,Y+Dy*L,i%12==0?Copper:Blue,.78f,(i%12==0?.69f:.24f)*Alpha);
	}
	Ui.Glow(X,Y,R*1.36f,R*1.36f,.18f,Copper,Alpha);
	for(int i=0;i<3;i++)
	{
		const float Tilt=i*PI/3.f-.49f+.14f*FMath::Sin(Phase+i*2.f);
		const float C=FMath::Cos(Tilt),S=FMath::Sin(Tilt);
		auto Point=[&](float T)
		{
			const float A=R*(.84f-.07f*i)*FMath::Cos(T)+R*.12f,B=R*(.36f+.06f*i)*FMath::Sin(T);
			return FVector2D(X+A*C-B*S,Y+A*S+B*C);
		};
		const float T=Phase*(i==0?2.f:i==1?-3.f:4.f)+i*1.93f;
		const FLinearColor Tone=i==0?ColGoldBright:i==1?Blue:ColIvory;
		FVector2D P=Point(T);
		for(int j=1;j<=72;j++)
		{
			const FVector2D Q=Point(T-j*PI/36.f);
			Ui.Line(P.X,P.Y,Q.X,Q.Y,Tone,.8f,Alpha*(.09f+.62f*FMath::Exp(-.065f*j)));
			P=Q;
		}
		Ui.Glow(P.X,P.Y,R*.58f,R*.58f,.33f,Tone,Alpha);
		Ui.Glow(P.X,P.Y,R*.48f,R*.043f,.47f,Tone,Alpha);
		Ui.Ring(P.X,P.Y,R*.063f,Tone,.7f,.38f*Alpha,24);
		Ui.Glow(P.X,P.Y,R*.24f,R*.24f,.93f,Tone,Alpha);
		Ui.Disc(P.X,P.Y,R*(.033f-.005f*i),ColIvory,Alpha);
	}
	Ui.Glow(X,Y,R*.38f,R*.38f,.45f,Copper,Alpha);
	Ui.Disc(X,Y,R*.087f,ColInkDeep,Alpha);
	Ui.Arc(X,Y,R*.09f,Phase,Phase+4.87f,Copper,1.f,.93f*Alpha,40);
	Ui.Disc(X+R*.09f*FMath::Cos(Phase),Y+R*.09f*FMath::Sin(Phase),R*.013f,ColIvory,Alpha);
}

#include "ThreeBodyOpening.inl"

static bool DrawFrontView(FUI& Ui,AThreeBodyPlayerController* PC,AThreeBodyGameMode* GM,AThreeBodyCharacter* Hero)
{
	auto& F=FrontView();
	const double Now=FPlatformTime::Seconds();
	const float W=Ui.SW,H=Ui.SH,U=Ui.U;
	const float X=(W-1280*U)*.5f+114*U,Y=(H-720*U)*.5f;
	UWorld* World=PC->GetWorld();
	if(F.Owner.Get()!=PC)
	{
		F=FFrontView();
		F.Owner=PC;
		F.Art.Reset(LoadObject<UTexture2D>(nullptr,TEXT("/Game/ThreeBody/UI/T_ThreeBodyTitle.T_ThreeBodyTitle")));
		F.Changed=Now;
		F.Event=TEXT("init");
		if(auto* Keys=PC->FindComponentByClass<UInputComponent>())
		{
			auto Bind=[&](FKey Key,const TCHAR* Value)
			{
				FInputKeyBinding B(FInputChord(Key),IE_Pressed);
				B.bExecuteWhenPaused=true;
				B.bConsumeInput=false;
				B.KeyDelegate.GetDelegateForManualSet().BindLambda([Weak=TWeakObjectPtr<APlayerController>(PC),Name=FString(Value)]()
				{
					auto& S=FrontView();
					if(Weak.IsValid() && Weak==S.Owner && (S.Open || Name==TEXT("menu"))) S.Event=Name;
				});
				Keys->KeyBindings.Add(MoveTemp(B));
			};
			Bind(EKeys::F10,TEXT("menu")); Bind(EKeys::BackSpace,TEXT("back"));
			Bind(EKeys::RightMouseButton,TEXT("back")); Bind(EKeys::LeftMouseButton,TEXT("click"));
			Bind(EKeys::Enter,TEXT("enter")); Bind(EKeys::Up,TEXT("up")); Bind(EKeys::Down,TEXT("down"));
			Bind(EKeys::Right,TEXT("right")); Bind(EKeys::Left,TEXT("left"));
		}
	}
	if (DrawOpening(Ui,PC,Now)) return true;
	const bool Rescue=GM->ActorHasTag(TEXT("TB.Rescue.Waiting"));
	if(Rescue && (!F.Open || F.Page!=TEXT("rescue")))
	{
#if !UE_BUILD_SHIPPING
		if(ThreeBodyGM::IsOpen(PC)) PC->ConsoleCommand(TEXT("gm panel"),true);
#endif
		if(PC->IsMapOpen()) PC->CloseMap();
		F.Open=true; F.Page=TEXT("rescue"); F.Event=TEXT("init");
		F.Changed=Now; F.Notice.Reset(); F.Model.Reset();
	}
	if(!F.Open && F.Event==TEXT("menu"))
	{
		F.Event.Reset();
		if((F.Cover==0 || Now-F.Cover>8.) && !PC->IsMapOpen() && !UGameplayStatics::IsGamePaused(World)
#if !UE_BUILD_SHIPPING
			&& !ThreeBodyGM::IsOpen(PC)
#endif
			)
		{
			F.Open=true; F.Page=TEXT("pause"); F.Row=0; F.Event=TEXT("init");
		}
	}
	if(!F.Open && F.Cover==0) return false;
	if(F.Open && F.Event==TEXT("init"))
	{
		F.OwnPause=!UGameplayStatics::IsGamePaused(World) && UGameplayStatics::SetGamePaused(World,true);
		PC->bShowMouseCursor=true;
		FInputModeGameAndUI InputMode; InputMode.SetHideCursorDuringCapture(false);
		PC->SetInputMode(InputMode);
		PC->FlushPressedKeys();
	}
	float Mx=0,My=0;
	if(Rescue)
	{
		const float CX=W*.5f,CY=H*.5f;
		const float BX=CX-144*U,BY=CY+66*U,BW=288*U,BH=46*U;
		const bool Hover=PC->GetMousePosition(Mx,My) && Mx>=BX && Mx<BX+BW && My>=BY && My<BY+BH;
		const bool Accept=Now-F.Changed>.2 && (F.Event==TEXT("enter") || (Hover && F.Event==TEXT("click")));
		F.Event.Reset();
		if(Accept && GM->ConfirmFreezeRecovery())
		{
			ThreeBodyCoverTravel(World);
			F.Open=false; F.Page.Reset(); F.Notice.Reset();
			if(F.OwnPause) UGameplayStatics::SetGamePaused(World,false);
			F.OwnPause=false;
			PC->FlushPressedKeys(); PC->bShowMouseCursor=false; PC->SetInputMode(FInputModeGameOnly());
			Ui.Rect(ColInkDeep,0,0,W,H,1.f);
			return true;
		}
		if(Accept) F.Notice=TBLoc::Get(TEXT("ui.181"));
		const float Fade=FMath::SmoothStep(0.f,.32f,float(Now-F.Changed));
		Ui.Rect(ColInkDeep,0,0,W,H,.52f+.24f*Fade);
		Ui.Glow(CX,CY,840*U,480*U,.86f,ColInkDeep);
		DrawSolarPlate(Ui,CX,CY-114*U,43*U,Now,.85f*Fade);
		Ui.DrawTracked(TBLoc::Get(TEXT("ui.182")),CX,CY-52*U,ColIvory,2.f*U,5*U,1,false,Fade);
		Ui.Text(F.Notice.IsEmpty()?TBLoc::Get(TEXT("ui.183")):F.Notice,
			CX,CY+9*U,ColIvoryDim,1.02f*U,1,false,Fade);
		Ui.SoftBox(BX,BY,BW,BH,22*U,Hover?ColIvory:ColHoloCyan,(Hover?.97f:.15f)*Fade);
		const float Mid=BY+BH*.5f;
		const FLinearColor Ink=Hover?ColInkDeep:ColIvory;
		const FString Label=TBLoc::Get(TEXT("ui.184"));
		const float Size=1.08f*U;
		const float KW=Ui.KeyCapWidth(TEXT("Enter"),.9f*U);
		const float Left=CX-(KW+14*U+Ui.Measure(Label,Size).X)*.5f;
		Ui.KeyCap(Left,Mid-11*U,TEXT("Enter"),ColIvory,.9f*U,Fade,22*U);
		Ui.Text(Label,Left+KW+14*U,Mid-Ui.LineHeight(Size)*.5f,Ink,Size,0,false,Fade);
		return true;
	}
	if(F.Open && F.Model && PC->GetMousePosition(Mx,My))
	{
		const float Offset=(Mx-X)/U;
		const int32 Hit=FMath::FloorToInt(((My-Y)/U-292.f)/(F.Page==TEXT("settings") ? 41.f : 48.f));
		const bool Valid=Offset>=-20 && Offset<=458 && F.Model->GetArrayField(TEXT("rows")).IsValidIndex(Hit);
		const bool Click=F.Event==TEXT("click");
		if(Valid && (Click || !F.Mouse.Equals(FVector2D(Mx,My),.5)))
		{
			if(F.Row!=Hit) F.Changed=Now;
			F.Row=Hit;
		}
		if(Click) F.Event=!Valid ? TEXT("") : F.Page==TEXT("settings") && (Hit<4 || Hit==5) && Offset>285 && Offset<350 ? TEXT("left") : TEXT("enter");
		F.Mouse=FVector2D(Mx,My);
	}
	if(F.Open && !F.Event.IsEmpty())
	{
		FString Key=F.Event; F.Event.Reset();
		if(Key==TEXT("menu")) Key=F.Title ? TEXT("back") : TEXT("close");
		auto Request=MakeShared<FJsonObject>();
		Request->SetStringField(TEXT("mode"),TEXT("menu"));
		Request->SetStringField(TEXT("world"),ThreeBodyWorldData::ExportContentSha256);
		Request->SetStringField(TEXT("saved"),FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()));
		Request->SetBoolField(TEXT("title"),F.Title);
		Request->SetStringField(TEXT("page"),F.Page);
		Request->SetNumberField(TEXT("at"),F.Row);
		Request->SetNumberField(TEXT("slot"),F.Slot);
		Request->SetStringField(TEXT("key"),Key);
		FString Reply;
		TSharedPtr<FJsonObject> Model;
		if(FThreeBodyFireRulesBridge::QueryGameplay(TEXT("archive"),Request,Reply) &&
			FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Reply),Model) && Model.IsValid() && Model->HasField(TEXT("rows")))
		{
			F.Model=Model; F.Changed=Now;
			F.Page=Model->GetStringField(TEXT("page"));
			F.Row=Model->GetIntegerField(TEXT("at")); F.Slot=Model->GetIntegerField(TEXT("slot"));
			const auto& Settings=Model->GetArrayField(TEXT("values"));
			F.Sensitivity=Settings[0]->AsNumber()*.01; F.Pitch=Settings[1]->AsNumber()?-1.f:1.f;
			F.HudSize=Settings[2]->AsNumber()*.01;
			if(auto* Audio=World->GetAudioDeviceRaw()) Audio->SetTransientPrimaryVolume(Settings[3]->AsNumber()*.01);
			const FString Action=Model->GetStringField(TEXT("action"));
			if(Key!=TEXT("refresh")) F.Notice=Model->GetStringField(TEXT("note"));
			bool Restored=false;
			if(Action==TEXT("save") || Action==TEXT("load"))
			{
				F.Notice=GM->RunSlot(*Action,F.Slot,&Restored);
				if(Action==TEXT("save")) F.Event=TEXT("refresh");
			}
			if(Action==TEXT("play") || Restored || Key==TEXT("close"))
			{
				if(F.Title && Action==TEXT("play") && !Restored)
                {
                    BeginOpening(PC,Now);
                    Ui.Rect(FLinearColor::Black,0,0,W,H);
                    return true;
                }
                if(F.Title || Restored) ThreeBodyCoverTravel(World);
				F.Title=false; F.Open=false; F.Model.Reset();
				if(F.OwnPause) UGameplayStatics::SetGamePaused(World,false);
				PC->FlushPressedKeys(); PC->bShowMouseCursor=false; PC->SetInputMode(FInputModeGameOnly());
				if(Restored) GM->SetToast(F.Notice);
			}
		}
		else
		{
			F.Notice=TBLoc::Get(TEXT("ui.185"));
			F.Event=TEXT("refresh");
		}
	}
	if(!F.Open && F.Cover==0) return false;
	const bool Transit=!F.Open;
	if(Transit)
	{
		++F.Frames;
		const bool Stable=!World->IsVisibilityRequestPending() && !IsAsyncLoading() && !Hero->GetCharacterMovement()->IsFalling();
		if(!Stable) F.Reveal=0;
		if(F.Reveal==0 && Stable && F.Frames>=8 && Now-F.Cover>.8) F.Reveal=Now;
		if(F.Reveal>0 && Now-F.Reveal>.42){F.Cover=0;return false;}
	}
	const float Alpha=Transit && F.Reveal>0 ? 1.f-FMath::SmoothStep(0.f,.42f,float(Now-F.Reveal)):1.f;
	Ui.Rect(ColInkDeep,0,0,W,H,Alpha);
	if(F.Art.IsValid())
	{
		const float Aspect=W/H,Ratio=float(F.Art->GetSizeX())/FMath::Max(1,F.Art->GetSizeY());
		const float UVW=FMath::Min(1.f,Aspect/Ratio),UVH=FMath::Min(1.f,Ratio/Aspect);
		Ui.TexTile(F.Art.Get(),0,0,W,H,(1-UVW)*.5f,(1-UVH)*.5f,UVW,UVH,FLinearColor::White,Alpha);
	}
	if(Transit)
	{
		Ui.Rect(ColInkDeep,0,0,W,H,.82f*Alpha);
		DrawSolarPlate(Ui,W*.5f,Y+309*U,141*U,Now,Alpha);
		Ui.DrawTracked(TBLoc::Get(TEXT("ui.186")),X,Y+507*U,ColGoldBright,1.f*U,1.4f*U,0,false,Alpha);
		Ui.DrawTracked(GM->GetSkyLabel(),X,Y+548*U,ColIvory,1.76f*U,3*U,0,false,Alpha);
		if(Now-F.Cover>8.)
		{
			Ui.Text(TBLoc::Get(TEXT("ui.187")),X,Y+644*U,ColIvoryDim,U);
			const float KW=Ui.KeyCap(X+134*U,Y+640*U,TEXT("F10"),ColIvory,.94f*U,Alpha,22*U);
			Ui.Text(TBLoc::Get(TEXT("ui.188")),X+142*U+KW,Y+644*U,ColIvoryDim,U);
		}
		Ui.Line(X,Y+608*U,X+260*U,Y+608*U,ColGold,1,.62f*Alpha);
		for(int i=0;i<3;i++)
		{
			const float T=static_cast<float>(Now-F.Cover)*2+i*2.0944f;
			const float Px=X+(130+118*FMath::Sin(T))*U,Py=Y+(608+8*FMath::Cos(T))*U;
			Ui.Glow(Px,Py,34*U,34*U,.56f,ColGoldBright,Alpha);
			Ui.Disc(Px,Py,2.4f*U,ColIvory,Alpha);
		}
		return true;
	}
	if(!F.Model) return true;
	Ui.Glow(X+70*U,H*.55f,1170*U,H*1.9f,.78f,ColInkDeep);
	const bool Main=F.Page==TEXT("title");
	const bool SettingsPage=F.Page==TEXT("settings");
	const bool Secondary=!Main && F.Page!=TEXT("pause");
	if(Secondary)
	{
		Ui.Rect(FLinearColor(.0013f,.0025f,.005f),0,0,W,H,.93f);
		Ui.Glow(X+25*U,Y+116*U,860*U,540*U,.14f,ColHolo);
		Ui.Glow(W,H,720*U,425*U,.10f,ColHolo);
		const float Settle=FMath::SmoothStep(0.f,.22f,float(Now-F.Changed));
		const float Dial=F.Model->GetNumberField(TEXT("dial"));
		const int32 Mask=F.Model->GetIntegerField(TEXT("mask"));
		const float Cx=X+800*U;
		const float Cy=Y+264*U;
		for(int Sign:{-1,1})
		{
			const float Divider=X+527*U;
			Ui.Line(Divider,Y+360*U+Sign*13*U,Divider,Y+360*U+Sign*264*U,ColPatina,.7f,.22f);
			Ui.Diamond(Divider,Y+360*U+Sign*264*U,2*U,ColPatina,.8f,.53f);
		}
		Ui.Diamond(X+527*U,Y+360*U,4*U,ColGold,.8f,.76f);
		FRandomStream Dust(137);
		for(int i=0;i<510;i++)
		{
			const float A=6.28318f*Dust.FRand(),R=FMath::Sqrt(Dust.FRand())*280*U;
			const float Bright=.08f+.33f*Dust.FRand();
			Ui.Disc(Cx+R*FMath::Cos(A),Cy+R*FMath::Sin(A)*.74f,(.48f+.7f*Dust.FRand())*U,i%7?ColIvoryDim:ColGold,Bright);
		}
		DrawSolarPlate(Ui,Cx,Cy,127*U,Now,1.f);
		if(Dial>=0)
		{
			const float A=.72f*PI, End=A+1.56f*PI;
			Ui.Arc(Cx,Cy,160*U,A,End,ColPatina,.9f,.28f,128);
			const float T=A+(End-A)*Dial;
			Ui.Arc(Cx,Cy,160*U,A,T,ColGoldBright,1.f,.88f,128);
			const float Px=Cx+160*U*FMath::Cos(T),Py=Cy+160*U*FMath::Sin(T);
			Ui.Glow(Px,Py,40*U,40*U,.54f,ColGold);
			Ui.Diamond(Px,Py,4.5f*U,ColGoldBright,1.4f,1);
			Ui.DrawTracked(F.Model->GetArrayField(TEXT("detail"))[F.Row]->AsString(),Cx,Cy+151*U,ColGoldBright,1.28f*U,1.8f*U,1,false);
		}
		if(Mask>=0)
		{
			for(int i=0;i<8;i++)
			{
				const float A=PI*(.75f+1.5f*i/7);
				const float Px=Cx+168*U*FMath::Cos(A),Py=Cy+168*U*FMath::Sin(A);
				const bool Seen=(Mask&(1<<i))!=0;
				if(Seen) Ui.Glow(Px,Py,45*U,45*U,.42f,ColGold);
				Ui.Ring(Px,Py,10*U,Seen?ColGoldBright:ColPatina,.85f,Seen?.9f:.46f,24);
				Ui.Text(LetterOf(ThreeBodyWorldData::Regions[i].Id),Px,Py-Ui.LineHeight(U)*.5f,Seen?ColGoldBright:ColIvoryDim,U,1,false);
			}
		}
		const TArray<TSharedPtr<FJsonValue>>* Cards=nullptr;
		if(F.Model->TryGetArrayField(TEXT("cards"),Cards) && Cards->IsValidIndex(F.Row))
		{
			const auto& Card=(*Cards)[F.Row]->AsArray();
			if(Card.Num()==3)
			{
				Ui.DrawTracked(Card[0]->AsString(),Cx,Y+(464+6*(1-Settle))*U,ColIvory,2.02f*U,3.f*U,1,false);
				for(int Sign:{-1,1}) Ui.Line(Cx+Sign*10*U,Y+519*U,Cx+Sign*(91+32*Settle)*U,Y+519*U,ColGold,.7f,.52f);
				Ui.Diamond(Cx,Y+519*U,3*U,ColGoldBright,.9f,.92f);
				Ui.Text(Card[1]->AsString(),Cx,Y+541*U,ColHoloCyan,1.12f*U,1,false);
				Ui.DrawTracked(Card[2]->AsString(),Cx,Y+577*U,ColIvoryDim,1.02f*U,1.1f*U,1,false);
			}
		}
	}
	else
	{
		// Low-contrast celestial bearings behind the title, clear of the landscape.
		for(int i=0;i<3;i++)
		{
			const float R=(376+i*10)*U;
			Ui.Arc(X-92*U,Y+176*U,R,-1.25f,-.13f,ColGold,.72f,.060f,64);
			Ui.Arc(X-92*U,Y+176*U,R,.19f,.81f,ColGold,.72f,.047f,52);
		}
		FRandomStream Seeds(137);
		for(int i=0;i<115;i++)
		{
			const float Px=Seeds.FRand()*W*.62f,Speed=Seeds.FRand();
			const float Py=H*FMath::Frac(Seeds.FRand()+float(FMath::Fmod(Now,250.0))*.004f);
			Ui.Disc(Px,Py,(.5f+.7f*Speed)*U,ColGoldBright,.19f+.13f*FMath::Sin(i+Now*.74));
		}
		if(!Main) for(int i=0;i<3;i++)
		{
			const float P=static_cast<float>(FMath::Fmod(Now*.13,2.0*PI)+i*2.094);
			const float Px=X+(94+103*FMath::Cos(P))*U,Py=Y+(247+6*FMath::Sin(P))*U;
			Ui.Disc(Px,Py,1.7f*U,ColGoldBright,.94f);
			Ui.Glow(Px,Py,22*U,22*U,.55f,ColGoldBright);
		}
	}
	Ui.DrawTracked(TBLoc::Get(TEXT("ui.189")),X,Y+88*U,ColGoldBright,1.03f*U,1.45f*U,0,false);
	static TStrongObjectPtr<UTexture2D> EclipseTitle(LoadObject<UTexture2D>(nullptr,TEXT("/Game/ThreeBody/UI/TitleEclipse.TitleEclipse")));
	const FString PageHeading=F.Model->GetStringField(TEXT("heading"));
	if(Main && TBLoc::UseTitleArt() && EclipseTitle.IsValid())
	{
		// Align the ink, excluding the transparent bearing at the left of the texture.
		const float LogoW=274.f*U;
		const float LogoH=LogoW*EclipseTitle->GetSizeY()/FMath::Max(1,EclipseTitle->GetSizeX());
		Ui.TexTile(EclipseTitle.Get(),X-6.f*U,Y+111.f*U,LogoW,LogoH,0,0,1,1,FLinearColor::White,Alpha);
	}
	else
	{
		const float Track=(PageHeading.Len()>4?4.f:8.f)*U;
		const float TitleScale=Ui.FitScale(PageHeading,(Main?6.4f:3.9f)*U,454*U-Track*PageHeading.Len(),1.8f*U);
		Ui.DrawTracked(PageHeading,X-3*U,Y+114*U,ColIvory,TitleScale,Track,0,false);
	}
	DrawGlyphStrip(Ui,X,Y+241*U,(Main?258.f:185.f)*U,9*U,29,ColIvoryDim,Main?.46f:.7f);
	const auto& Rows=F.Model->GetArrayField(TEXT("rows"));
	const auto& Details=F.Model->GetArrayField(TEXT("detail"));
	for(int32 i=0;i<Rows.Num();i++)
	{
		const bool Active=i==F.Row;
		const float Step=SettingsPage?41.f:48.f;
		const float Top=Y+(292+Step*i)*U;
		if(Secondary) Ui.Line(X,Top+(Step-1)*U,X+458*U,Top+(Step-1)*U,ColPatina,.7f,.13f);
		const float P=Active?FMath::SmoothStep(0.f,.17f,float(Now-F.Changed)):0;
		if(Active)
		{
			Ui.Glow(X+64*U,Top+24*U,380*U,68*U,.21f,ColGold);
			Ui.Glow(X+50*U,Top+24*U,240*U,6*U,.11f,ColGoldBright);
			Ui.Diamond(X-11*U,Top+24*U,7.3f*U,ColGoldBright,.96f,.82f);
			Ui.Line(X-62*U,Top+24*U,X-15*U,Top+24*U,ColGoldBright,.85f,.8f);
			Ui.Disc(X-11*U,Top+24*U,2.6f*U,ColGoldBright);
			Ui.Glow(X-11*U,Top+24*U,24*U,24*U,.55f,ColGoldBright);
		}
		if(Secondary && Active)
			{
			const float Span=(184+18*P)*U;
			Ui.Glow(X+80*U,Top+24*U,Span*1.55f,70*U,.31f,ColHolo);
			Ui.Pill(X,Top+6*U,Span,36*U,18*U,ColIvory,.96f);
		}
		const float LabelScale=Ui.FitScale(Rows[i]->AsString(),1.55f*U,(Secondary?170.f:360.f)*U-FMath::Min(48,Rows[i]->AsString().Len()*2)*U,.76f*U);
		const float RowCenter=Top+24*U;
		Ui.DrawTracked(Rows[i]->AsString(),X+(Secondary?12:8*P)*U,RowCenter-6.8f*LabelScale,Active?(Secondary?ColInkDeep:ColGoldBright):ColIvory,LabelScale,2.4f*U,0,false,Active?1.f:.9f);
		if(Details.IsValidIndex(i) && !Details[i]->AsString().IsEmpty())
		{
			const bool Setting=F.Page==TEXT("settings");
			const float Right=X+444*U;
			Ui.Text(Details[i]->AsString(),Right-(Setting?62:0)*U,RowCenter-6.8f*1.12f*U,Active?ColIvory:ColIvoryDim,1.12f*U,Setting?1:2,false);
			if(Setting)
			{
				const auto Tone=Active?ColGoldBright:ColIvoryDim;
				const float L=Right-125*U,R=Right+1*U,Mid=Top+24*U;
				for(int Sign:{-1,1}) Ui.Line(L,Mid+Sign*14*U,R,Mid+Sign*14*U,Tone,.85f,Active?.71f:.25f);
				Ui.Arc(L,Mid,14*U,.5f*PI,1.5f*PI,Tone,.85f,Active?.71f:.25f,24);
				Ui.Arc(R,Mid,14*U,-.5f*PI,.5f*PI,Tone,.85f,Active?.71f:.25f,24);
				Ui.Text(TEXT("<"),Right-121*U,Mid-Ui.LineHeight(U)*.5f,Tone,U,1,false);
				Ui.Text(TEXT(">"),Right-3*U,Mid-Ui.LineHeight(U)*.5f,Tone,U,1,false);
			}
		}
	}
	Ui.Text(F.Notice,X,Y+592*U,ColHoloCyan,1.07f*U);
	Ui.Line(X,Y+634*U,X+450*U,Y+634*U,ColGold,.8f,.5f);
	float HintX=X;
	auto Hint=[&](FString Key,FString Caption)
	{
		const float Width=Ui.KeyCap(HintX,Y+651*U,Key,ColIvory,.95f*U,1,24*U);
		Ui.Text(Caption,HintX+Width+9*U,Y+(663-6.8f)*U,ColIvory,U,0,false);
		HintX+=Width+Ui.Measure(Caption,U).X+38*U;
	};
	Hint(TEXT("Enter"),TBLoc::Get(TEXT("ui.190")));
	if(SettingsPage) Hint(TBLoc::Get(TEXT("ui.191")),TBLoc::Get(TEXT("ui.192")));
	if(!Main) Hint(TEXT("Backspace"),TBLoc::Get(TEXT("ui.193")));
	else Hint(TBLoc::Get(TEXT("ui.194")),TBLoc::Get(TEXT("ui.169")));
	return true;
}

void AThreeBodyHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas || !GEngine) return;
	AThreeBodyPlayerController* PC = Cast<AThreeBodyPlayerController>(GetOwningPlayerController());
	if (!PC) return;
	AThreeBodyGameMode* GM = GetWorld() ? Cast<AThreeBodyGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	AThreeBodyCharacter* Hero = Cast<AThreeBodyCharacter>(PC->GetPawn());
	if (!GM || !Hero) {DrawRect(ColInkDeep,0,0,Canvas->SizeX,Canvas->SizeY);return;}
	{
		FUI Front;
		Front.Init(this,Canvas,1.f,FMath::Min(Canvas->SizeX/1280.f,Canvas->SizeY/720.f),AnimTime,&WrapCache);
		if(DrawFrontView(Front,PC,GM,Hero)) return;
	}

	const double Now = FPlatformTime::Seconds();
	const bool bFirstHudFrame=LastFrameSeconds<=0.;
	float Dt = LastFrameSeconds > 0.0 ? static_cast<float>(Now - LastFrameSeconds) : (1.0f / 60.0f);
	LastFrameSeconds=Now;
	auto HudRequest=MakeShared<FJsonObject>();
#if !UE_BUILD_SHIPPING
	HudRequest->SetBoolField(TEXT("gm"),ThreeBodyGM::IsOpen(PC));
#endif
	const FString ObjNow=GM->GetObjectiveText();
	HudRequest->SetBoolField(TEXT("hidden"),GM->IsHudHidden());
	HudRequest->SetBoolField(TEXT("map"),PC->IsMapOpen());
	HudRequest->SetBoolField(TEXT("changed"),!LastObjectiveText.IsEmpty() && ObjNow!=LastObjectiveText);
	HudRequest->SetNumberField(TEXT("dt"),Dt);
	HudRequest->SetNumberField(TEXT("clock"),AnimTime);
	HudRequest->SetNumberField(TEXT("normal"),NormalAlpha);
	HudRequest->SetNumberField(TEXT("atlas"),MapAlpha);
	HudRequest->SetNumberField(TEXT("age"),RegionBannerAge);
	HudRequest->SetNumberField(TEXT("pulse"),ObjectivePulse);
	HudRequest->SetNumberField(TEXT("region"),GM->GetCurrentRegion());
	HudRequest->SetNumberField(TEXT("prior"),LastRegion);
	float HudPlan[9];
	if (!ThreeBodyRuleQuery::Read(TEXT("hudRuntime"),HudRequest,HudPlan)) return;
	Dt=LastDeltaSeconds=HudPlan[0];
	AnimTime=HudPlan[2];
	NormalAlpha=HudPlan[3];
	MapAlpha=HudPlan[4];
	RegionBannerAge=HudPlan[5];
	ObjectivePulse=HudPlan[6];
	const int32 Reg=LastRegion=static_cast<int32>(HudPlan[7]);
#if !UE_BUILD_SHIPPING
	if (HudPlan[1]==2.f)
	{
		const float U=ThreeBodyGM::Scale(Canvas->SizeX,Canvas->SizeY);
		FUI Ui;
		Ui.Init(this,Canvas,1.f,U,AnimTime,&WrapCache);
		#include "ThreeBodyGMDraw.inl"
		return;
	}
#endif
	if (HudPlan[1]!=1.f) return;
	LastObjectiveText=ObjNow;
	TGuardValue<FManagedDisplay> ScopedDisplay(DisplayFrame, QueryDisplay(GM, Hero));
	const FString JrnNow=GM->GetJournalLine(0);
	const FString PromptNow=GM->GetInteractPrompt();
	const FString& ToastNow=GM->GetToastText();
	bool bArrival=false;
	if (Reg>=0 && Reg<ThreeBodyWorldData::NumRegions && !ToastNow.IsEmpty())
	{
		const auto& RR=ThreeBodyWorldData::Regions[Reg];
		bArrival=ToastNow==UiFormat(UiLabel(TEXT("hud.arrivalFmt")), { UiTextArg(*LetterOf(RR.Id)), UiTextArg(TBLoc::World(TEXT("region"),RR.Key,TEXT("name"))) });
	}
	auto Effects=MakeShared<FJsonObject>();
	Effects->SetStringField(TEXT("section"),TEXT("effects"));
	Effects->SetNumberField(TEXT("hud"),GetUniqueID());
	Effects->SetBoolField(TEXT("reset"),bFirstHudFrame);
	Effects->SetNumberField(TEXT("width"),Canvas->SizeX);
	Effects->SetNumberField(TEXT("height"),Canvas->SizeY);
	Effects->SetNumberField(TEXT("dt"),Dt);
	Effects->SetNumberField(TEXT("normal"),NormalAlpha);
	Effects->SetNumberField(TEXT("atlas"),MapAlpha);
	Effects->SetNumberField(TEXT("region"),Reg);
	Effects->SetNumberField(TEXT("age"),RegionBannerAge);
	Effects->SetNumberField(TEXT("journal"),JournalPulse);
	Effects->SetNumberField(TEXT("prompt"),PromptAlpha);
	Effects->SetNumberField(TEXT("observe"),ObserveAlpha);
	Effects->SetNumberField(TEXT("pendulum"),PendulumAlpha);
	Effects->SetNumberField(TEXT("rescue"),RescueAlpha);
	Effects->SetNumberField(TEXT("toastAge"),ToastAge);
	Effects->SetNumberField(TEXT("remaining"),LastToastRemaining);
	Effects->SetNumberField(TEXT("toastRem"),GM->GetToastRemaining());
	Effects->SetBoolField(TEXT("journalChanged"),!JrnNow.IsEmpty() && JrnNow!=LastJournalLine);
	Effects->SetBoolField(TEXT("observing"),GM->IsObserving());
	Effects->SetBoolField(TEXT("showPendulum"),DisplayFrame.Has(1));
	Effects->SetBoolField(TEXT("showRescue"),DisplayFrame.Has(4));
	Effects->SetBoolField(TEXT("hasPrompt"),!PromptNow.IsEmpty());
	Effects->SetBoolField(TEXT("hasToast"),!ToastNow.IsEmpty());
	Effects->SetBoolField(TEXT("newToast"),ToastNow!=LastToastText);
	Effects->SetBoolField(TEXT("hasPrevious"),!LastToastText.IsEmpty());
	Effects->SetBoolField(TEXT("arrival"),bArrival);
	float OverlayValues[19];
	if (!ThreeBodyRuleQuery::Read(TEXT("hudRuntime"),Effects,OverlayValues)) return;
	LastJournalLine=JrnNow;
	JournalPulse=OverlayValues[0];
	PromptAlpha=OverlayValues[1];
	ObserveAlpha=OverlayValues[2];
	PendulumAlpha=OverlayValues[3];
	RescueAlpha=OverlayValues[4];
	ToastAge=OverlayValues[5];
	ToastAlpha=OverlayValues[6];
	LastToastRemaining=OverlayValues[7];
	if (OverlayValues[8]>0.f) LastToastText=ToastNow;
	else if (OverlayValues[8]<0.f) LastToastText.Reset();
	if (OverlayValues[9]>0.f) ShownPromptText=PromptNow;
	else if (OverlayValues[9]<0.f) ShownPromptText.Reset();
	TGuardValue<FOverlayPlan> ScopedOverlay(OverlayPlan,FOverlayPlan{
		OverlayValues[10],OverlayValues[12],static_cast<int32>(OverlayValues[11]),OverlayValues[13],OverlayValues[14],
		OverlayValues[15],OverlayValues[16],OverlayValues[17],OverlayValues[18]});
	if (OverlayPlan.Layers&1) DrawNormalHud(GM,Hero,PC);
	if (OverlayPlan.Layers&2) DrawMap(GM,Hero,PC);
}

// ============================================================================
// 普通 HUD 编排
// ============================================================================

void AThreeBodyHUD::DrawNormalHud(AThreeBodyGameMode* GM, AThreeBodyCharacter* Hero, AThreeBodyPlayerController* PC)
{
	using namespace ThreeBodyWorldData;
	const float SH = static_cast<float>(Canvas->SizeY);
	const float U=OverlayPlan.Scale*FrontView().HudSize;

	FUI Ui;
	Ui.Init(this, Canvas, NormalAlpha, U, AnimTime, &WrapCache);
	// Each widget owns its text contrast. Keep the traversal viewport clear.
	{
		const float Right=Ui.SW-OverlayPlan.HudSideMargin*U,Mid=SH-(OverlayPlan.HudBottomMargin+45)*U;
		const FString Caption=TBLoc::Get(TEXT("ui.188"));
		const float Left=Right-Ui.Measure(Caption,U).X;
		Ui.KeyCap(Left-7*U-Ui.KeyCapWidth(TEXT("F10"),.88f*U),Mid-10*U,TEXT("F10"),ColIvory,.88f*U,1,20*U);
		Ui.Text(Caption,Left,Mid-6.8f*U,ColIvory,U,0,true,.96f);
	}

	// 危机边缘氛围（最底层）：失温 / 低体温 / 高热时的低透明四周暗涌，不挡角色
	DrawCrisisAtmosphere(Ui, GM);

	// 左上：第 137 号文明 · 地标卡（B/F 抵达时改由文明档案教学卡揭示）
	const float BannerAlpha=OverlayPlan.BannerAlpha;
	const float IdentityBottom = DrawRegionIdentity(Ui, GM, BannerAlpha, RegionBannerAge);
	(void)IdentityBottom;

	// 顶部：三体天象仪（三颗太阳轨道 + 十三刻度 + 乱/恒纪元）与行路针
	const float SundialBottom = DrawSundial(Ui, GM, Hero);
	const float WayfinderBottom = DrawWayfinder(Ui, GM, Hero, PC, SundialBottom + 9.0f * U);

	// 右上当前行动；左下生存条与行记；右下键位
	if (DrawObjective(Ui, GM, ObjectivePulse)) ObjectiveFrame = GFrameCounter;
	const float VitalsTop = DrawVitals(Ui, GM, Hero);
	const float ChronicleTop = DrawChronicle(Ui, GM, VitalsTop - 18.f * U, JournalPulse, (1.f-Clamp01(RescueAlpha))*(1.f-Clamp01(BannerAlpha*2.f)));
	DrawKeyHints(Ui);

	// 底部中央堆叠：交互/观星 → 火塘情境条 → 巨摆节律条 → 字幕（全部无重卡片）
	float StackTop = DrawPromptAndObserve(Ui, GM, ShownPromptText, PromptAlpha, ObserveAlpha, SH - OverlayPlan.HudBottomMargin * U);
	if (DisplayFrame.Has(2))
	{
		StackTop = DrawFirePanel(Ui, GM, StackTop - 5.0f * U, 1.0f) - 4.0f * U;
	}
	if (OverlayPlan.Layers&16)
	{
		StackTop = DrawPendulum(Ui, GM, StackTop - 5.0f * U, PendulumAlpha) - 4.0f * U;
	}
	if (ToastAlpha > 0.01f && !GM->GetToastText().IsEmpty())
	{
		if (OverlayPlan.Layers&4)
		{
			DrawToast(Ui, WayfinderBottom + 18.0f * U, ToastAlpha, ToastAge, GM->GetToastRemaining(), LastToastText, GM->GetToastText(), true, GM->HasVoice());
		}
		else
		{
			DrawToast(Ui, StackTop - 6.0f * U, ToastAlpha, ToastAge, GM->GetToastRemaining(), LastToastText, GM->GetToastText(), false, GM->HasVoice());
		}
	}

	// 文明档案教学卡：B 枯树火塘（五层流沙）/ F 巨摆外环（十三巨摆）抵达揭示
	const int32 Reg = GM->GetCurrentRegion();
	if (Reg >= 0 && BannerAlpha > 0.01f && (Reg == 1 || Reg == 5) && RegionBannerAge < 5.0f)
	{
		DrawArchiveCard(Ui, Reg == 5 ? 1 : 0, BannerAlpha, RegionBannerAge);
	}

	// 文明档案结局卡：首次达成“长夜”时居中展开，9 秒后自动淡出；此后右上保留三颗飞星摘要
	{
		static bool bPrevEnding = false;
		static double EndingSeenAt = 0.0;
		static bool bEndingClockInit = false;
		const bool bEnding = GM->IsEndingSeen();
		const double NowSec = FPlatformTime::Seconds();
		if (!bEndingClockInit)
		{
			bEndingClockInit = true;
			bPrevEnding = bEnding;
			EndingSeenAt = NowSec;
		}
		if (bEnding && !bPrevEnding) EndingSeenAt = NowSec;
		bPrevEnding = bEnding;
		if (bEnding)
		{
			const float EAge = static_cast<float>(NowSec - EndingSeenAt);
			if (EAge < 9.0f)
			{
				const float EA = EAge < 0.5f ? EAge / 0.5f : (EAge > 8.0f ? Clamp01((9.0f - EAge) / 1.0f) : 1.0f);
				DrawArchiveCard(Ui, 2, EA, EAge);
			}
		}
	}
	if (OverlayPlan.Layers&8) DrawRescue(Ui,GM,RescueAlpha);
}

// ============================================================================
// 全屏舆图命中测试：与 DrawMap 共用 ChartPlan
// ============================================================================

bool AThreeBodyHUD::HitTestMap(const FVector2D& MousePos, int32& OutRegion) const
{
	if (!Canvas) return false;
	AThreeBodyPlayerController* PC = Cast<AThreeBodyPlayerController>(GetOwningPlayerController());
	if (!PC || !PC->IsMapOpen()) return false;
	AThreeBodyGameMode* GM = GetWorld() ? Cast<AThreeBodyGameMode>(GetWorld()->GetAuthGameMode()) : nullptr;
	if (GM && GM->IsHudHidden()) return false;
	float Chart[18];
	if (!FrontView().ChartPlan(Canvas->SizeX,Canvas->SizeY,MousePos.X,MousePos.Y,-1,false,false,Chart)) return false;
	const int32 Region=int32(Chart[3]);
	if (Region<0 || Region>=ThreeBodyWorldData::NumRegions) return false;
	OutRegion = Region;
	return true;
}

// ============================================================================
// 全屏舆图主绘制
// ============================================================================

void AThreeBodyHUD::DrawMap(AThreeBodyGameMode* GM, AThreeBodyCharacter* Hero, AThreeBodyPlayerController* PC)
{
	using namespace ThreeBodyWorldData;
	const float SW = static_cast<float>(Canvas->SizeX);
	const float SH = static_cast<float>(Canvas->SizeY);
	float MouseX=0.f,MouseY=0.f;
	const bool bMouse=PC && PC->GetMousePosition(MouseX,MouseY);
	auto& Front=FrontView();
	float Chart[18];
	if(Front.ChartPlan(SW,SH,bMouse?MouseX:-100,bMouse?MouseY:-100,GM->GetCurrentRegion(),false,false,Chart))
	{
		FUI Plate;
		Plate.Init(this,Canvas,MapAlpha,Chart[2],AnimTime,&WrapCache);
		EnsureMapTexture();
		DrawChart(Plate,GM,Chart,AnimTime,MapTexture,Hero);
		return;
	}
	// Stay in the map while the managed snapshot is unavailable.
	DrawRect(ColInkDeep,0,0,SW,SH);
	FUI Pending;
	Pending.Init(this,Canvas,MapAlpha,1,AnimTime,&WrapCache);
	Pending.Text(TBLoc::Get(TEXT("ui.195")),SW*.5f,SH*.5f,ColIvory,1,1,false);
	Pending.KeyCap(SW*.5f-32,SH*.5f+36,TEXT("M"),ColIvory,1,1,22);
	Pending.Text(TBLoc::Get(TEXT("ui.168")),SW*.5f+2,SH*.5f+36,ColIvory,1,0,false);
}
