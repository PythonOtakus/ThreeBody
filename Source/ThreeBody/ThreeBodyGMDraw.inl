// GM/F7 observer terminal snapshot and Canvas adapter.
// Layout, text and styling decisions arrive as a single managed display list for the current viewport.
if (U<=0) return;
const auto O=ThreeBodyGM::Origin(Canvas->SizeX,Canvas->SizeY,U);
const FVector FeetM=Hero->GetFeetLocation()*.01;
const auto& List=ThreeBodyGM::Browser();
float Mx=0,My=0;
const bool bPointer=PC->GetMousePosition(Mx,My);
auto DrawRequest=MakeShared<FJsonObject>();
DrawRequest->SetStringField(TEXT("task"),TEXT("draw"));
DrawRequest->SetBoolField(TEXT("editor"),WITH_EDITOR!=0);
DrawRequest->SetNumberField(TEXT("px"),FeetM.X);
DrawRequest->SetNumberField(TEXT("py"),FeetM.Y);
DrawRequest->SetNumberField(TEXT("pz"),FeetM.Z);
DrawRequest->SetNumberField(TEXT("yaw"),PC->GetControlRotation().Yaw);
DrawRequest->SetNumberField(TEXT("warmth"),GM->GetWarmth());
DrawRequest->SetNumberField(TEXT("heat"),GM->GetHeat());
DrawRequest->SetNumberField(TEXT("rate"),UGameplayStatics::GetGlobalTimeDilation(GetWorld()));
DrawRequest->SetStringField(TEXT("sky"),GM->GetSkyLabel());
DrawRequest->SetBoolField(TEXT("locked"),GM->ActorHasTag(TEXT("TB.GM.ClimateLock")));
DrawRequest->SetStringField(TEXT("toast"),GM->GetToastText());
DrawRequest->SetNumberField(TEXT("toastTime"),GM->GetToastRemaining());
DrawRequest->SetBoolField(TEXT("saveError"),List.SaveError);
DrawRequest->SetNumberField(TEXT("x"),bPointer?(Mx-O.X)/U:-1.);
DrawRequest->SetNumberField(TEXT("y"),bPointer?(My-O.Y)/U:-1.);
DrawRequest->SetBoolField(TEXT("editing"),List.Editing);
DrawRequest->SetBoolField(TEXT("query"),!List.Query.IsEmpty());
DrawRequest->SetStringField(TEXT("search"),List.Query);
DrawRequest->SetNumberField(TEXT("last"),ThreeBodyGM::Actions.Num()-1);
DrawRequest->SetNumberField(TEXT("tab"),List.Tab);
DrawRequest->SetNumberField(TEXT("selected"),List.Selected);
DrawRequest->SetNumberField(TEXT("recent"),List.Recent.Num());
auto SendIds=[&](const TCHAR* Name,const TArray<int>& Ids)
{
	TArray<TSharedPtr<FJsonValue>> Values;
	Values.Reserve(Ids.Num());
	for (int I : Ids) Values.Add(MakeShared<FJsonValueNumber>(I));
	DrawRequest->SetArrayField(Name,Values);
};
SendIds(TEXT("visible"),List.Visible);
SendIds(TEXT("stars"),List.Stars);
FString Batch;
if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gmRuntime"),DrawRequest,Batch)) return;
// JFO observer terminal palette: 0=deep space ink 1=amber 2=ivory 3=cold mist
const FLinearColor Palette[]={ColInkDeep,ColAmber,ColIvory,ColIvoryDim};
const float MenuX=O.X;
const float MenuY=O.Y;
// Stream fixed-size integer operands with no array or substring per number.
// Text ops (T normal, G tracked) consume the remainder of the row including spaces or literal '|'.
const TCHAR* Cursor=*Batch;
while (*Cursor)
{
	const TCHAR Op=*Cursor++;
	if (*Cursor!=TEXT(' ')) return;
	++Cursor;
	const bool bText=Op==TEXT('K')||Op==TEXT('T')||Op==TEXT('G');
	const int Arity=Op==TEXT('B')?7:bText?6:Op==TEXT('D')?4:5;
	int V[7]={};
	for (int K=0;K<Arity;++K)
	{
		if (!FChar::IsDigit(*Cursor)) return;
		while (FChar::IsDigit(*Cursor))
		{
			if (V[K]>100000) return;
			V[K]=V[K]*10+(*Cursor++-TEXT('0'));
		}
		if (*Cursor!=(K+1<Arity || bText?TEXT(' '):TEXT('\n'))) return;
		++Cursor;
	}
	if (V[0]>=static_cast<int>(UE_ARRAY_COUNT(Palette))) return;
	const auto& Color=Palette[V[0]];
	const float X=O.X+V[1]*U,Y=O.Y+V[2]*.5f*U;
	switch (Op)
	{
	case TEXT('D'):
	{
		// 全屏深空蓝黑渐变 + 天体仪线稿 + 光尘 + 六十四卦签
		const float SW=Ui.SW, SH=Ui.SH;
		Ui.Rect(ColInkDeep,0,0,SW,SH,0.975f);
		const FLinearColor TopC=ThreeBody::FromHex(0x0B141E);
		const FLinearColor BotC=ThreeBody::FromHex(0x03070C);
		for (int32 I=0;I<12;++I)
		{
			const float T=(static_cast<float>(I)+0.5f)/12.0f;
			Ui.Rect(MixColor(TopC,BotC,T),0.0f,SH*static_cast<float>(I)/12.0f,SW,SH/11.5f+0.6f,0.955f-0.03f*T);
		}
		if(FrontView().Art.IsValid())
			Ui.TexTile(FrontView().Art.Get(),0,0,SW,SH,0,0,1,1,FLinearColor::White,.035f);
		DrawOrreryBackdrop(Ui,MenuX+650*U,MenuY+383*U,299*U,ColPatina,.23f);
		DrawStarTrail(Ui,MenuX+650*U,MenuY+383*U,230*U,353*U,.56f,4.22f,42,21,ColGold,.19f);
		Ui.Ring(MenuX+75*U,MenuY+151*U,6*U,ColPatina,1,.86f,20);
		Ui.Line(MenuX+79*U,MenuY+155*U,MenuX+85*U,MenuY+161*U,ColPatina,1,.91f);
		for (int32 I=0;I<46;++I)
		{
			const float H0=static_cast<float>(ThreeBody::Hash2(I*13+3,7));
			const float H1=static_cast<float>(ThreeBody::Hash2(I*7+5,11));
			const float Tw=0.62f+0.38f*FMath::Sin(Ui.Time*(0.45f+0.5f*H0)+static_cast<float>(I));
			Ui.Disc(H0*SW,H1*SH,(0.7f+1.1f*static_cast<float>(ThreeBody::Hash2(I,3)))*U,(I%5==0)?ColHoloCyan:ColIvoryDim,0.12f+0.20f*Tw);
		}
		Ui.Glow(0.0f,0.0f,SW*0.56f,SH*0.70f,0.09f,ColHolo);
		Ui.Glow(SW*0.22f,SH*0.12f,SW*0.38f,SH*0.36f,0.12f,ColAmber);
		Ui.Glow(SW,SH,SW*0.52f,SH*0.62f,0.18f,ColInkDeep);
		// 屏幕四角白色角括号
		auto Bracket=[&](float Bx,float By,float Sx,float Sy)
		{
			const float Len=22.f*U;
			Ui.Line(Bx,By,Bx+Sx*Len,By,ColIvory,1.f,0.44f);
			Ui.Line(Bx,By,Bx,By+Sy*Len,ColIvory,1.f,0.44f);
		};
		Bracket(16.f*U,14.f*U,1.f,1.f);
		Bracket(SW-16.f*U,14.f*U,-1.f,1.f);
		Bracket(16.f*U,SH-14.f*U,1.f,-1.f);
		Bracket(SW-16.f*U,SH-14.f*U,-1.f,-1.f);
		// 标题下方六十四卦签（设计坐标 64,104）
		DrawGlyphStrip(Ui,MenuX+64.f*U,MenuY+104.f*U,250.f*U,8.5f*U,29,ColIvory,0.44f);
		break;
	}
	case TEXT('B'):
	{
		const float W=V[3]*U,H=V[4]*U,Corner=V[5]*U;
		const float A=FMath::Clamp(V[6]*0.001f,0.0f,1.0f);
		// Semantic command tile, independent of card size or screen scale.
		if (V[5]==4 && (V[0]==1 || V[0]==3))
		{
			const bool Active=V[0]==1;
			const auto Tint=Active?ColGoldBright:ColPatina;
			Ui.Rect(Active?FLinearColor(.038f,.024f,.016f):FLinearColor(.0045f,.010f,.020f),X,Y,W,H,Active?.96f:.83f);
			Ui.Rect(Active?ColGoldBright:ColAmber,X,Y,1.4f*U,H,Active?.96f:.69f);
			Ui.Rect(Tint,X,Y+H-.8f*U,W,.8f*U,Active?.42f:.09f);
			if(Active)
			{
				Ui.Glow(X+W*.15f,Y+H*.5f,W*.81f,H*1.8f,.12f,ColAmber);
				Ui.Rect(Tint,X,Y,W,.9f*U,.52f);
				Ui.Diamond(X,Y+H*.5f,3*U,ColGoldBright,.9f,1);
			}
			break;
		}
		DrawJfoPanel(Ui,X,Y,W,H,Corner>0.f?Corner:4.f*U,A>0.55f?A*0.90f:A,Color,FMath::Max(0.25f,A*0.88f));
		break;
	}
	case TEXT('R'):
	{
		const float BH=V[4]*U;
		Ui.Glow(X+1.2f*U,Y+BH*0.5f,16.f*U,BH*0.95f,0.24f,ColAmber);
		Ui.Pill(X-0.6f*U,Y+3.f*U,2.6f*U,FMath::Max(4.f*U,BH-6.f*U),1.3f*U,ColAmber,0.96f);
		break;
	}
	case TEXT('L'):
		Ui.Line(X,Y,O.X+V[3]*U,Y,Color,0.85f,V[4]*.01f);
		break;
	case TEXT('K'):
	case TEXT('T'):
	case TEXT('G'):
	{
		const TCHAR* Start=Cursor;
		while (*Cursor && *Cursor!=TEXT('\n')) ++Cursor;
		FString Caption(static_cast<int32>(Cursor-Start),Start);
		if (*Cursor) ++Cursor;
		if(Op==TEXT('K'))
		{
			Ui.KeyCap(X,Y,Caption,ColIvory,V[3]*.01f*U,1,V[4]*U,V[5]*U);
			break;
		}
		const float Size=V[3]*.01f*U*(V[3]<100?1.09f:1.f);
		const bool bTracked=(Op==TEXT('G'));
		const float Track=bTracked?FMath::Max(0.6f*U,Size*0.085f):0.0f;
		if (V[5])
		{
			const float MaxW=V[5]*U;
			auto Width=[&](const FString& S2){ return bTracked?static_cast<float>(Ui.MeasureTracked(S2,Size,Track).X):static_cast<float>(Ui.Measure(S2,Size).X); };
			if (Width(Caption)>MaxW)
			{
				do
				{
					Caption.LeftChopInline(1);
					if (Caption.Len() && (static_cast<uint32>(Caption[Caption.Len()-1]) & 0xFC00u)==0xD800u) Caption.LeftChopInline(1);
				} while (Caption.Len() && Width(Caption+TEXT("…"))>MaxW);
				Caption+=TEXT("…");
			}
		}
		if (bTracked) Ui.DrawTracked(Caption,X,Y,Color,Size,Track,V[4],false,1.0f);
		else Ui.Text(Caption,X,Y,Color,Size,V[4],false,1.0f);
		break;
	}
	case TEXT('S'):
	{
		// JFO 四角星芒（收藏/点亮）
		const float A=FMath::Clamp(V[3]*0.01f,0.0f,1.0f);
		const float R=7.6f*U, Rs=4.4f*U;
		if (V[4])
		{
			Ui.Glow(X,Y,R*3.2f,R*3.2f,0.26f*A,Color);
			Ui.Line(X-R,Y,X+R,Y,Color,1.0f,A);
			Ui.Line(X,Y-R,X,Y+R,Color,1.0f,A);
		}
		else
		{
			Ui.Line(X-R*0.72f,Y,X+R*0.72f,Y,Color,0.8f,A);
			Ui.Line(X,Y-R*0.72f,X,Y+R*0.72f,Color,0.8f,A);
		}
		Ui.Line(X-Rs*0.5f,Y-Rs*0.5f,X+Rs*0.5f,Y+Rs*0.5f,Color,0.65f,A*0.55f);
		Ui.Line(X-Rs*0.5f,Y+Rs*0.5f,X+Rs*0.5f,Y-Rs*0.5f,Color,0.65f,A*0.55f);
		if (V[4]) Ui.Disc(X,Y,1.9f*U,Color,A);
		break;
	}
	default: return;
	}
}
