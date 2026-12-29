// Media playback uses wall time while the title screen owns the game pause.
namespace
{
struct FOpeningPlayback
{
    TStrongObjectPtr<UMediaPlayer> Player;
    TStrongObjectPtr<UMediaTexture> Texture;
    TWeakObjectPtr<UMediaSoundComponent> Sound;
    TWeakObjectPtr<APlayerController> Owner;
    FDelegateHandle Cleanup;
    double Started=0, LastAdvance=0, Position=0, Fade=0, Black=0, Reveal=0;
    int32 StableFrames=0;

    void Close()
    {
        if(Sound.IsValid()){Sound->Stop(); Sound->DestroyComponent();}
        Sound.Reset();
        if(Player.IsValid()) Player->Close();
        Texture.Reset();
        Player.Reset();
    }
    void Reset()
    {
        Close();
        FWorldDelegates::OnWorldCleanup.Remove(Cleanup);
        *this=FOpeningPlayback();
    }
};
FOpeningPlayback& Opening()
{
    static FOpeningPlayback O;
    return O;
}

void BeginOpening(AThreeBodyPlayerController* PC,double Now)
{
    auto& O=Opening();
    O.Reset();
    O.Owner=PC;
    O.Started=O.LastAdvance=Now;
    auto& F=FrontView();
    F.Event.Reset();
    F.Model.Reset();
    PC->FlushPressedKeys();
    PC->bShowMouseCursor=false;
    PC->SetInputMode(FInputModeGameOnly());
    O.Cleanup=FWorldDelegates::OnWorldCleanup.AddLambda([World=PC->GetWorld()](UWorld* W,bool,bool){
        if(W==World) Opening().Reset();
    });
    O.Player.Reset(NewObject<UMediaPlayer>());
#if PLATFORM_WINDOWS
    O.Player->SetDesiredPlayerName(TEXT("WmfMedia"));
#endif
    O.Texture.Reset(NewObject<UMediaTexture>());
    O.Texture->SetMediaPlayer(O.Player.Get());
    O.Texture->UpdateResource();
    auto* Audio=NewObject<UMediaSoundComponent>(PC);
    O.Sound=Audio;
    Audio->bIsUISound=true;
    Audio->bAllowSpatialization=false;
    Audio->SetMediaPlayer(O.Player.Get());
    Audio->RegisterComponent();
    Audio->UpdatePlayer();
    Audio->SetTickableWhenPaused(true);
    Audio->Start();
    O.Player->PlayOnOpen=true;
    const FString File=FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir()/TEXT("Movies/TianJiangMing.mp4"));
    const bool Opened=O.Player->OpenFile(File);
    UE_LOG(LogTemp,Display,TEXT("[Opening] new journey open=%d paused=%d"),Opened,F.OwnPause);
    if(!Opened) O.Fade=Now;
}

void OpeningCaptions(FUI& Ui,double Time,float Fade)
{
    const float U=Ui.U,X=Ui.SW*.5f,Y=Ui.SH-91*U;
    for(const auto& C:TBLoc::Opening())
    {
        if(Time<C.In || Time>C.Out) continue;
        const float A=Fade*FMath::SmoothStep(0.f,.14f,float(Time-C.In))*FMath::SmoothStep(0.f,.22f,float(C.Out-Time));
        const float Half=Ui.Measure(C.Line,1.44f*U).X*.5f+28*U;
        Ui.Glow(X,Y,Half*2.7f,96*U,.55f*A,ColInkDeep);
        Ui.DrawTracked(C.Speaker,X,Y-24*U,ColGoldBright,1.02f*U,2.4f*U,1,true,A);
        Ui.Text(C.Line,X,Y,ColIvory,1.44f*U,1,true,A);
        break;
    }
    const float K=Ui.KeyCapWidth(TEXT("Enter"),.94f*U);
    const float L=Ui.SW-42*U-Ui.Measure(TBLoc::Get(TEXT("cg.202")),1.04f*U).X;
    Ui.KeyCap(L-K-10*U,Ui.SH-51*U,TEXT("Enter"),ColIvory,.94f*U,Fade,22*U);
    Ui.Text(TBLoc::Get(TEXT("cg.202")),L,Ui.SH-47*U,ColIvory,1.04f*U,0,true,Fade);
}

bool DrawOpening(FUI& Ui,AThreeBodyPlayerController* PC,double Now)
{
    auto& O=Opening();
    if(O.Owner.Get()!=PC) return false;
    auto& F=FrontView();
    UWorld* World=PC->GetWorld();
    const bool Skip=F.Event==TEXT("enter") && Now-O.Started>.25;
    F.Event.Reset();
    const float W=Ui.SW,H=Ui.SH;
    if(O.Black>0)
    {
        if(!World->IsVisibilityRequestPending() && !IsAsyncLoading()) ++O.StableFrames;
        else O.StableFrames=0;
        if(!O.Reveal && Now-O.Black>.35 && (O.StableFrames>=4 || Now-O.Black>10.)) O.Reveal=Now;
        const float A=O.Reveal ? 1.f-FMath::SmoothStep(0.f,1.25f,float(Now-O.Reveal)):1.f;
        Ui.Rect(FLinearColor::Black,0,0,W,H,A);
        if(A<=0)
        {
            UE_LOG(LogTemp,Display,TEXT("[Opening] scene revealed"));
            F.Cover=0;
            O.Reset();
        }
        return true;
    }
    Ui.Rect(FLinearColor::Black,0,0,W,H);
    auto* P=O.Player.Get();
    const double T=FMath::Max(P->GetTime().GetTotalSeconds(),P->GetDisplayTime().GetTotalSeconds());
    const double Duration=P->GetDuration().GetTotalSeconds();
    if(T>O.Position+.001)
    {
        if(O.Position==0) UE_LOG(LogTemp,Display,TEXT("[Opening] playback duration=%.3f"),Duration);
        O.Position=T;
        O.LastAdvance=Now;
    }
    const bool Stalled=P->HasError() || Now-O.LastAdvance>10.;
    if(!O.Fade && (Skip || Stalled || (Duration>1 && O.Position>=Duration-1.05)))
    {
        O.Fade=Now;
        UE_LOG(LogTemp,Display,TEXT("[Opening] fade at %.3f skip=%d stalled=%d"),O.Position,Skip,Stalled);
    }
    const float Fade=O.Fade ? 1.f-FMath::SmoothStep(0.f,.95f,float(Now-O.Fade)):1.f;
    if(O.Sound.IsValid() && O.Fade) O.Sound->SetVolumeMultiplier(Fade);
    const float VW=FMath::Min(W,H*16.f/9.f),VH=VW*9.f/16.f;
    if(O.Texture->GetResource())
        Ui.Hud->DrawTexture(O.Texture.Get(),(W-VW)*.5f,(H-VH)*.5f,VW,VH,0,0,1,1,FLinearColor::White,BLEND_Opaque);
    OpeningCaptions(Ui,O.Position,Fade);
    Ui.Rect(FLinearColor::Black,0,0,W,H,1.f-Fade);
    if(Fade<=0)
    {
        O.Close();
        O.Black=Now;
        F.Open=false;
        F.Title=false;
        F.Cover=Now;
        F.Page.Reset();
        PC->FlushPressedKeys();
        if(F.OwnPause) UGameplayStatics::SetGamePaused(World,false);
        F.OwnPause=false;
    }
    return true;
}
}
