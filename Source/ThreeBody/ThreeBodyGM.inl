#include "ThreeBodyFireBridge.h"
#include "Misc/Paths.h"
#include "Engine/GameViewportClient.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/Layout/SScaleBox.h"
#include "Widgets/Layout/SBox.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Layout/SConstraintCanvas.h"
#include "Algo/Find.h"
#include "ThreeBodyGM.h"
#include "ThreeBodyMath.h"
float ThreeBodyFrozenSurface(const FVector& Ground);
#include "Styling/SlateTypes.h"
#include "Brushes/SlateColorBrush.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "Components/CapsuleComponent.h"

namespace ThreeBodyGM
{
	static FString BookmarkSnapshot;
	static FBrowser State;
	static FString Msg(const TCHAR* Key);
	const FBrowser& Browser(){return State;}
	static TWeakObjectPtr<AThreeBodyPlayerController> Active;
	static TWeakPtr<SWidget> Overlay;
	static FString OwnerToken;
	static FKey ToggleKey;
	static TArray<FKey> PressedKeys, HeldKeys;
	static bool BindInputs()
	{
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("task"),TEXT("bindings"));
		FString Reply;
		TArray<FString> Groups;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gmRuntime"),Input,Reply)
			|| Reply.ParseIntoArray(Groups,TEXT("|"),false)!=3) return false;
		auto Parse=[](const FString& Group,TArray<FKey>& Keys)
		{
			TArray<FString> Names;
			Group.ParseIntoArray(Names,TEXT(","),true);
			Keys.Reset();
			for (const FString& Name : Names)
			{
				const FKey Key{FName(*Name)};
				if (!Key.IsValid()) return false;
				Keys.AddUnique(Key);
			}
			return true;
		};
		ToggleKey=FKey(FName(*Groups[0]));
		return ToggleKey.IsValid() && Parse(Groups[1],PressedKeys) && Parse(Groups[2],HeldKeys);
	}
	// Slate keeps the latest projection so managed reload can recover the UI.
	static FString Reduce(const TCHAR* Mode, const TArray<FString>& Data = {}, int HitSlot = -1)
	{
		auto Input = MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("mode"), Mode);
		Input->SetStringField(TEXT("owner"),OwnerToken);
		Input->SetStringField(TEXT("saved"),FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()));
		Input->SetNumberField(TEXT("tab"), State.Tab);
		Input->SetNumberField(TEXT("selected"), State.Selected);
		Input->SetNumberField(TEXT("hit"), HitSlot);
		Input->SetStringField(TEXT("query"), State.Query);
		TArray<TSharedPtr<FJsonValue>> Labels, Commands, Stars, Recent, Payload;
		for (const auto& Action : Actions)
		{
			Labels.Add(MakeShared<FJsonValueString>(Action.Label));
			Commands.Add(MakeShared<FJsonValueString>(Action.Command));
		}
		for (int I : State.Stars) Stars.Add(MakeShared<FJsonValueNumber>(I));
		for (int I : State.Recent) Recent.Add(MakeShared<FJsonValueNumber>(I));
		for (const auto& Item : Data) Payload.Add(MakeShared<FJsonValueString>(Item));
		Input->SetArrayField(TEXT("labels"), Labels);
		Input->SetArrayField(TEXT("commands"), Commands);
		Input->SetArrayField(TEXT("stars"), Stars);
		Input->SetArrayField(TEXT("recent"), Recent);
		Input->SetArrayField(FCString::Strcmp(Mode,TEXT("event"))==0 ? TEXT("keys") :
			FCString::Strcmp(Mode,TEXT("load"))==0 ? TEXT("lines") : TEXT("args"), Payload);
		FString Response;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("panel"),Input,Response)) return {};
		FString Fields[6];
		for (auto& Field : Fields)
		{
			FString Rest;
			if (!Response.Split(TEXT("|"),&Field,&Rest)) return {};
			Response = MoveTemp(Rest);
		}
		auto Parse = [](const FString& Field,TArray<int>& Indices)
		{
			TArray<FString> Values;
			Field.ParseIntoArray(Values,TEXT(","),true);
			for (const auto& V : Values)
			{
				int32 I;
				if (!LexTryParseString(I,*V) || I<0 || I>=Actions.Num() || Indices.Contains(I)) return false;
				Indices.Add(I);
			}
			return true;
		};
		int32 Tab, Slot;
		TArray<int> Visible, NewStars, NewRecent;
		if (!LexTryParseString(Tab,*Fields[1]) || Tab<0 || Tab>2 ||
			!LexTryParseString(Slot,*Fields[2]) || !Parse(Fields[3],Visible) ||
			!Parse(Fields[4],NewStars) || !Parse(Fields[5],NewRecent) ||
			(Slot!=0 && !Visible.IsValidIndex(Slot))) return {};
		State.Tab = Tab;
		State.Selected = Slot;
		State.Query = MoveTemp(Response);
		State.Visible = MoveTemp(Visible);
		State.Stars = MoveTemp(NewStars);
		State.Recent = MoveTemp(NewRecent);
		State.SaveError=Fields[0].StartsWith(TEXT("1"));
		return Fields[0].Mid(1);
	}
	static bool Init(AThreeBodyPlayerController* PC)
	{
		if (Active.Get()==PC && !Actions.IsEmpty()) return true;
		auto Catalog=MakeShared<FJsonObject>();
		Catalog->SetBoolField(TEXT("editor"),WITH_EDITOR!=0);
		FString Response;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gmRuntime"),Catalog,Response)) return false;
		TArray<FString> Rows;
		Response.ParseIntoArrayLines(Rows);
		TArray<FAction> Entries;
		for (const auto& Row : Rows)
		{
			FAction Entry;
			if (!Row.Split(TEXT("|"),&Entry.Label,&Entry.Command)) return false;
			Entries.Add(MoveTemp(Entry));
		}
		if (Entries.IsEmpty() || !BindInputs()) return false;
		Actions=MoveTemp(Entries);
		State=FBrowser();
		OwnerToken=FGuid::NewGuid().ToString();
		BookmarkSnapshot.Reset();
		if (Reduce(TEXT("load")).IsEmpty()) return false;
		Active=PC;
		return true;
	}
	static void FinishInput(AThreeBodyPlayerController* PC)
	{
		State.EndEdit=false;
		if(!State.Editing)return;
		State.Editing=false;
		if(auto Widget=Overlay.Pin())
			if(auto* Viewport=PC->GetWorld()->GetGameViewport())Viewport->RemoveViewportWidgetContent(Widget.ToSharedRef());
		Overlay.Reset();
		FSlateApplication::Get().SetAllUserFocusToGameViewport();
	}
	static void Edit(AThreeBodyPlayerController* PC)
	{
		auto* V=PC->GetWorld()->GetGameViewport();
		if(!V || State.Editing)return;
		State.Editing=true;
		auto LayoutRequest=MakeShared<FJsonObject>();
		LayoutRequest->SetStringField(TEXT("task"),TEXT("editLayout"));
		FString Layout;
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gmRuntime"), LayoutRequest, Layout)) return;
		TArray<FString> Values;
		float OffsetX=0.f,OffsetY=0.f,Width=0.f,Height=0.f;
		int32 FontSize=0,MaxLength=0;
		if (!Layout.ParseIntoArray(Values,TEXT("|"),false) || Values.Num()!=6
			|| !LexTryParseString(OffsetX,*Values[0]) || !LexTryParseString(OffsetY,*Values[1])
			|| !LexTryParseString(Width,*Values[2]) || !LexTryParseString(Height,*Values[3])
			|| !LexTryParseString(FontSize,*Values[4]) || !LexTryParseString(MaxLength,*Values[5])) return;
		TSharedPtr<SEditableTextBox> Box;
		// JFO 深蓝输入框样式：深空底 + 冰白字 + 细边距
		FEditableTextBoxStyle EditStyle=FCoreStyle::Get().GetWidgetStyle<FEditableTextBoxStyle>("NormalEditableTextBox");
		const FSlateColorBrush FieldBrush(FLinearColor(0.0f,0.0f,0.0f,0.0f));
		EditStyle.SetBackgroundImageNormal(FieldBrush);
		EditStyle.SetBackgroundImageHovered(FieldBrush);
		EditStyle.SetBackgroundImageFocused(FieldBrush);
		EditStyle.SetBackgroundImageReadOnly(FieldBrush);
		EditStyle.SetForegroundColor(FSlateColor(FLinearColor::FromSRGBColor(FColor(232,238,242,255))));
		EditStyle.SetFocusedForegroundColor(FSlateColor(FLinearColor::FromSRGBColor(FColor(232,238,242,255))));
		EditStyle.SetPadding(FMargin(2.f,3.f,2.f,3.f));
		// Scale a fixed design surface inside the actual Slate overlay. The viewport
		// and its overlay can have different DPI transforms in embedded PIE.
		auto Layer=SNew(SScaleBox).Stretch(EStretch::ScaleToFit)
			.Visibility(EVisibility::SelfHitTestInvisible)
			[
				SNew(SBox).WidthOverride(1280).HeightOverride(720)
				.Visibility(EVisibility::SelfHitTestInvisible)
				[
					SNew(SConstraintCanvas).Visibility(EVisibility::SelfHitTestInvisible)
					+SConstraintCanvas::Slot().Anchors(FAnchors(0,0)).Alignment(FVector2D(0,0))
					.Offset(FMargin(OffsetX,OffsetY,Width,Height))
					[
				SAssignNew(Box,SEditableTextBox)
				.Style(&EditStyle)
				.Font(FCoreStyle::GetDefaultFontStyle("Regular",FontSize))
				.Text(FText::FromString(State.Query)).SelectAllTextWhenFocused(true).MaximumLength(MaxLength)
				.HintText(FText::FromString(Msg(TEXT("gmSearchHint"))))
				.OnTextChanged_Lambda([](const FText& T){State.Query=T.ToString();Reduce(TEXT("edit"));})
				.OnTextCommitted_Lambda([](const FText&,ETextCommit::Type){State.EndEdit=true;})
				.OnKeyDownHandler_Lambda([](const FGeometry&,const FKeyEvent& E){
					if(E.GetKey()==ToggleKey){State.Close=true;return FReply::Handled();}
					return FReply::Unhandled();
				})
					]
				]
			];
		Overlay=Layer;
		V->AddViewportWidgetContent(Layer,90);
		FSlateApplication::Get().SetKeyboardFocus(Box,EFocusCause::SetDirectly);
	}

	static void Panel(AThreeBodyPlayerController* PC,bool Show)
	{
		if(Show==IsOpen(PC))return;
		if(Show)
		{
			PC->Tags.AddUnique(TEXT("TB.GM.Panel"));
			PC->OpenMap();
		}
		else
		{
			FinishInput(PC);
			PC->Tags.Remove(TEXT("TB.GM.Panel"));
			PC->CloseMap();
		}
	}
	static FString QueryGM(const TCHAR* Task, TSharedRef<FJsonObject> Input=MakeShared<FJsonObject>())
	{
		Input->SetStringField(TEXT("task"),Task);
		Input->SetBoolField(TEXT("editor"),WITH_EDITOR!=0);
		FString Result;
		FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gmRuntime"),Input,Result);
		return Result;
	}
	static FString Msg(const TCHAR* Key)
	{
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("key"),Key);
		return QueryGM(TEXT("message"),Input);
	}
	int Hit(int W,int H,float X,float Y)
	{
		const float U=Scale(W,H);
		if (U<=0) return NoHit;
		const FVector2D Point=(FVector2D(X,Y)-Origin(W,H,U))/U;
		auto Input=MakeShared<FJsonObject>();
		Input->SetNumberField(TEXT("x"),Point.X);
		Input->SetNumberField(TEXT("y"),Point.Y);
		Input->SetBoolField(TEXT("query"),!State.Query.IsEmpty());
		Input->SetNumberField(TEXT("last"),Actions.Num()-1);
		TArray<TSharedPtr<FJsonValue>> Items;
		for (int I : State.Visible) Items.Add(MakeShared<FJsonValueNumber>(I));
		Input->SetArrayField(TEXT("visible"),Items);
		int32 Result;
		return LexTryParseString(Result,*QueryGM(TEXT("hit"),Input)) ? Result : NoHit;
	}
	static FString Remember(const FVector* Feet=nullptr,const FRotator* View=nullptr)
	{
		auto Input=MakeShared<FJsonObject>();
		Input->SetStringField(TEXT("owner"),OwnerToken);
		Input->SetStringField(TEXT("restore"),BookmarkSnapshot);
		if (Feet && View)
		{
			TArray<TSharedPtr<FJsonValue>> Pose;
			for (double N : {Feet->X,Feet->Y,Feet->Z,View->Pitch,View->Yaw,View->Roll})
				Pose.Add(MakeShared<FJsonValueNumber>(N));
			Input->SetArrayField(TEXT("pose"),Pose);
		}
		return QueryGM(TEXT("bookmark"),Input);
	}
	static FString Run(AThreeBodyPlayerController* PC,const TArray<FString>& Args,bool& Success)
	{
		auto* W=PC->GetWorld();
		auto* GM=Cast<AThreeBodyGameMode>(W->GetAuthGameMode());
		auto* H=Cast<AThreeBodyCharacter>(PC->GetPawn());
		if(!GM || !H)return Msg(TEXT("waitPlay"));
		auto Request = MakeShared<FJsonObject>();
		TArray<TSharedPtr<FJsonValue>> Tokens;
		for (const auto& Arg : Args) Tokens.Add(MakeShared<FJsonValueString>(Arg));
		Request->SetArrayField(TEXT("args"), Tokens);
		Request->SetNumberField(TEXT("yaw"), PC->GetControlRotation().Yaw);
		FString Reply;
		TArray<FString> Parts;
		const FString Usage=Msg(TEXT("usage"));
		if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("gmRuntime"),Request,Reply)
			|| !Reply.ParseIntoArray(Parts,TEXT("|"),false)) return Msg(TEXT("serviceDown"));
		const FString& Verb = Parts[0];
		if (Verb==TEXT("bounds")) return Msg(TEXT("bounds"));
		if (Verb==TEXT("rateError")) return Msg(TEXT("rateError"));
		if(Verb==TEXT("help"))return QueryGM(TEXT("help"));
		if(Verb==TEXT("save") || Verb==TEXT("resume"))
		{
			const FString Output=PC->ConsoleCommand(Verb==TEXT("save")?TEXT("tb.SaveRun"):TEXT("tb.ResumeRun"),true);
			Success=true;
			return Output.TrimStartAndEnd();
		}
		if(Verb==TEXT("panel")){ Panel(PC,!IsOpen(PC));return TEXT(""); }
		if(Verb==TEXT("pos"))
		{
			const FVector P=H->GetFeetLocation()*.01;
			auto Input=MakeShared<FJsonObject>();
			Input->SetNumberField(TEXT("x"),P.X);
			Input->SetNumberField(TEXT("y"),P.Y);
			Input->SetNumberField(TEXT("z"),P.Z);
			Input->SetNumberField(TEXT("yaw"),PC->GetControlRotation().Yaw);
			return QueryGM(TEXT("pos"),Input);
		}
		if(Verb==TEXT("point") || Verb==TEXT("region") || Verb==TEXT("back"))
		{
			const FVector OldFeet=H->GetFeetLocation();
			const FRotator OldView=PC->GetControlRotation();
			FVector Dest=FVector::ZeroVector;
			FRotator View=FRotator::ZeroRotator;
			float X=0,Y=0,Yaw=OldView.Yaw;
			int Region=INDEX_NONE;
			const bool Back=Verb==TEXT("back");
			if(Back)
			{
				TArray<FString> Pose;
				if (Remember().ParseIntoArray(Pose,TEXT("|"),false)!=6) return Msg(TEXT("backUnavailable"));
				double Values[6];
				for (int32 I=0;I<6;++I)
					if (!LexTryParseString(Values[I],*Pose[I]) || !FMath::IsFinite(Values[I])) return Usage;
				Dest=FVector(Values[0],Values[1],Values[2]);
				View=FRotator(Values[3],Values[4],Values[5]);
			}
			else if(Verb==TEXT("region"))
			{
				if(Parts.Num()!=2 || !LexTryParseString(Region,*Parts[1]) || Region<0 || Region>=ThreeBodyWorldData::NumRegions)return Usage;
			}
			else if(Parts.Num()!=4 || !LexTryParseString(X,*Parts[1]) || !LexTryParseString(Y,*Parts[2])
				|| !LexTryParseString(Yaw,*Parts[3]) || !FMath::IsFinite(X) || !FMath::IsFinite(Y) || !FMath::IsFinite(Yaw))return Usage;
			if(!Back && Region<0)
			{
				const float Z=ThreeBody::TerrainHeightM(X,Y);
				Dest=FVector(X,Y,Z)*100.;
                const float Surface=ThreeBodyFrozenSurface(Dest);
                if(Surface<=Dest.Z && !ThreeBody::WalkableMeters(X,Y,Z))return Msg(TEXT("teleportWater"));
                Dest.Z=Surface;
				const auto* Capsule=H->GetCapsuleComponent();
				const float Half=Capsule->GetUnscaledCapsuleHalfHeight();
				FCollisionQueryParams Query(SCENE_QUERY_STAT(GMArrival),false,H);
				if(W->OverlapBlockingTestByChannel(Dest+FVector(0,0,Half+5),FQuat::Identity,ECC_Pawn,
					FCollisionShape::MakeCapsule(30.f,Half-3.f),Query))return Msg(TEXT("teleportBlocked"));
			}
			Panel(PC,false);
			PC->CloseMap();
			if(Region>=0)GM->TeleportToRegion(Region);
			else
			{
				GM->TeleportHeroToGround(Dest,Back?View.Yaw:FRotator::NormalizeAxis(Yaw));
				if(Back)PC->SetControlRotation(View);
			}
			BookmarkSnapshot=Remember(&OldFeet,&OldView);
			Success=true;
			return Back?Msg(TEXT("teleportBack")):Msg(TEXT("teleportOk"));
		}
		if(Verb==TEXT("sky") && (Parts.Num()==2 || Parts.Num()==4))
		{
			int32 Index;
			if (!LexTryParseString(Index,*Parts[1]) || Index<0 || Index>=static_cast<int32>(EThreeBodySky::Count)) return Usage;
			if (Parts.Num()==4)
			{
				int32 Profile;
				if (!LexTryParseString(Profile,*Parts[2]) || Profile<1 || Profile>4) return Usage;
				GM->Tags.Add(FName(*(TEXT("TBPending.")+Parts[2]+TEXT(".")+Parts[3])));
			}
			Success=true;GM->SetSky(EThreeBodySky(Index));return GM->GetSkyLabel();
		}
		if(Verb==TEXT("time") && Parts.Num()==2)
		{
			float Rate=0;
			if(!LexTryParseString(Rate,*Parts[1]) || !FMath::IsFinite(Rate) || Rate<=0)return Usage;
			Success=true;UGameplayStatics::SetGlobalTimeDilation(W,Rate);
			auto Output=MakeShared<FJsonObject>();
			Output->SetNumberField(TEXT("rate"),Rate);
			return QueryGM(TEXT("time"),Output);
		}
		Success=true;
		#if WITH_EDITOR
		if (Verb == TEXT("parity") || Verb == TEXT("snapshot"))
		{
			PC->ConsoleCommand(Verb == TEXT("parity") ? TEXT("tb.ClimateParity") : TEXT("tb.ClimateSnapshot"), true);
			if (Verb == TEXT("parity"))
			{
				FString Report=QueryGM(TEXT("parity"));
				FString TotalText,FailedText,Rest,Failures;
				int32 Cases=0,Failed=0;
				if (!Report.Split(TEXT("|"),&TotalText,&Rest) || !Rest.Split(TEXT("|"),&FailedText,&Failures)
					|| !LexTryParseString(Cases,*TotalText) || !LexTryParseString(Failed,*FailedText) || Cases<=0)
				{
					Success=false;
					return Msg(TEXT("parityUnavailable"));
				}
				if (Failed) UE_LOG(LogThreeBody, Warning, TEXT("[AdventureParity] %s"), *Failures);
				UE_LOG(LogThreeBody, Display, TEXT("[AdventureParity] cases=%d failed=%d"), Cases, Failed);
				if (Failed) { Success = false; return Msg(TEXT("parityFailed")); }
			}
			return Msg(TEXT("parityDone"));
		}
#endif
		if(Verb==TEXT("heal") || Verb==TEXT("gmCold")) { Success=GM->GMApplyVitals(*Verb); return Success?Msg(Verb==TEXT("heal")?TEXT("healOk"):TEXT("coldOk")):Msg(TEXT("healFail")); }
		if(Verb==TEXT("lock"))
		{
			const FName Tag(TEXT("TB.GM.ClimateLock"));
			auto LockState = MakeShared<FJsonObject>();
			LockState->SetStringField(TEXT("mode"),TEXT("lock"));
			LockState->SetBoolField(TEXT("locked"),GM->Tags.Contains(Tag));
			FString Effect;
			if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("panel"),LockState,Effect)
				|| (Effect!=TEXT("pause") && Effect!=TEXT("resume")))
			{
				Success=false;
				return Msg(TEXT("lockFail"));
			}
			if (Effect==TEXT("resume")) { GM->Tags.Remove(Tag);return Msg(TEXT("lockResumed")); }
			GM->Tags.Add(Tag);return Msg(TEXT("lockPaused"));
		}
		if(Verb==TEXT("fly")){Panel(PC,false);PC->CloseMap();H->ToggleFly();return H->IsFlying()?Msg(TEXT("flyOn")):Msg(TEXT("flyOff"));}
		if(Verb==TEXT("hud")){Panel(PC,false);PC->CloseMap();GM->ToggleHud();return TEXT("");}
		Success=false;return Usage;
	}
	static void Dispatch(const TArray<FString>& Args,UWorld* World,FOutputDevice& Out)
	{
		auto* PC=World && World->IsGameWorld()?Cast<AThreeBodyPlayerController>(World->GetFirstPlayerController()):nullptr;
		if(!PC){Out.Log(Msg(TEXT("gmOutside")));return;}
		if (!Init(PC)) { Out.Log(Msg(TEXT("panelLoadFailed"))); return; }
		const FString Effect=Reduce(TEXT("dispatch"),Args);
		if (Effect==TEXT("show"))
		{
			FinishInput(PC);
			Panel(PC,true);
			return;
		}
		if (Effect==TEXT("added") || Effect==TEXT("removed"))
		{
			Out.Log(Effect==TEXT("added") ? Msg(TEXT("favAdded")) : Msg(TEXT("favRemoved")));
			return;
		}
		if (Effect!=TEXT("run")) { Out.Log(Effect==TEXT("invalid") ? Msg(TEXT("favUsage")) : Msg(TEXT("panelUnavailable"))); return; }
		bool Success=false;
		const FString Message=Run(PC,Args,Success);
		if (Success) Reduce(TEXT("success"),Args);
		if(Message.IsEmpty())return;
		Out.Log(*Message);
		if(Message.Len()<130)
			if(auto* GM=Cast<AThreeBodyGameMode>(World->GetAuthGameMode()))GM->SetToast(Message,3.f);
	}
	static bool Tick(AThreeBodyPlayerController* PC)
	{
		static FAutoConsoleCommandWithWorldArgsAndOutputDevice Command(TEXT("gm"),TEXT("ThreeBody | gm help | F7"),
			FConsoleCommandWithWorldArgsAndOutputDeviceDelegate::CreateStatic(&Dispatch));
		if (!Init(PC)) return false;
		const bool Open=IsOpen(PC);
		TArray<TSharedPtr<FJsonValue>> Pressed,Held;
		if (State.Close || PC->WasInputKeyJustPressed(ToggleKey))
			Pressed.Add(MakeShared<FJsonValueString>(ToggleKey.ToString()));
		State.Close=false;
		if (Open)
		{
			if (State.EndEdit) FinishInput(PC);
			for (const FKey& Key : PressedKeys)
				if (PC->WasInputKeyJustPressed(Key)) Pressed.Add(MakeShared<FJsonValueString>(Key.ToString()));
		}
		// Avoid all JSON construction and bridge calls on idle frames.
		if (Pressed.IsEmpty()) return Open;
		for (const FKey& Key : HeldKeys)
			if (PC->IsInputKeyDown(Key)) Held.Add(MakeShared<FJsonValueString>(Key.ToString()));
		auto Input=MakeShared<FJsonObject>();
		Input->SetBoolField(TEXT("open"),Open);
		Input->SetBoolField(TEXT("editing"),State.Editing);
		Input->SetArrayField(TEXT("pressed"),Pressed);
		Input->SetArrayField(TEXT("held"),Held);
		const FString Plan=QueryGM(TEXT("input"),Input);
		if (Plan==TEXT("close") || Plan==TEXT("open"))
		{
			Panel(PC,Plan==TEXT("open"));
			return true;
		}
		TArray<FString> Keys;
		if (!Plan.StartsWith(TEXT("keys|")) || !Plan.Mid(5).ParseIntoArray(Keys,TEXT("|"),true)) return Open;
		int Slot=NoHit;
		if (Keys.Contains(TEXT("mouse")))
		{
			float X,Y;int W,H;
			PC->GetViewportSize(W,H);
			if (!PC->GetMousePosition(X,Y)) return true;
			Slot=Hit(W,H,X,Y);
		}
		const FString Effect=Reduce(TEXT("event"),Keys,Slot);
		if (Effect==TEXT("edit")) { Edit(PC); return true; }
		if (State.Editing) FinishInput(PC);
		if (Effect!=TEXT("execute")) return true;
		if(State.Visible.IsValidIndex(State.Selected))
		{
			TArray<FString> Args;
			FString(Actions[State.Visible[State.Selected]].Command).ParseIntoArrayWS(Args);
			Dispatch(Args,PC->GetWorld(),*GLog);
		}
		return true;
	}
}