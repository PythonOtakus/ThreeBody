#pragma once
#include "CoreMinimal.h"
class AThreeBodyPlayerController;
namespace ThreeBodyGM
{
	struct FAction
	{
		FString Label;
		FString Command;
	};
	inline TArray<FAction> Actions;
	inline float Scale(int W,int H){return FMath::Min(W/1280.f,H/720.f);}
	inline FVector2D Origin(int W,int H,float U){return {(W-1280*U)*.5,(H-720*U)*.5};}
	struct FBrowser
	{
		int Tab=0, Selected=0;
		FString Query;
		TArray<int> Visible, Stars, Recent;
		bool Editing=false, EndEdit=false, Close=false, SaveError=false;
	};
	const FBrowser& Browser();
	inline bool IsOpen(const AThreeBodyPlayerController* PC){return PC->ActorHasTag(TEXT("TB.GM.Panel"));}
	enum { NoHit=-1 };
	int Hit(int W,int H,float X,float Y);
}
