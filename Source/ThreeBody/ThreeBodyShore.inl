#include "Components/SkeletalMeshComponent.h"
// State belongs to this PIE character. No world actors are retained between plays.
namespace ThreeBodyShore
{
struct FWave
{
	FVector Center;
	float Age, Power, Seed;
};
struct FSurface
{
	TWeakObjectPtr<ACharacter> Owner;
	TWeakObjectPtr<UProceduralMeshComponent> Spray;
	TArray<FWave> Waves;
	TWeakObjectPtr<USkeletalMeshComponent> Body;
	FVector Previous[2]={};
	float Cool[2]={}, LastVz=0, SavedBrake=0, SavedFlySpeed=0;
	FVector WakeOrigin=FVector::ZeroVector;
	bool Wet=false, WasFloat=false;
	void Draw(ACharacter* Hero,float Dt)
	{
		for (FWave& W:Waves) W.Age+=Dt;
		Waves.RemoveAll([](const FWave& W){return W.Age>1.15f;});
		auto* Mesh=Spray.Get();
		if (Waves.IsEmpty())
		{
			if (Mesh && Mesh->IsVisible()) {Mesh->SetVisibility(false); Mesh->ClearAllMeshSections();}
			return;
		}
		if (!Mesh)
		{
			Mesh=NewObject<UProceduralMeshComponent>(Hero,TEXT("ShoreSpray"));
			Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Mesh->SetGenerateOverlapEvents(false);
			Mesh->SetCastShadow(false);
			Mesh->SetCanEverAffectNavigation(false);
			Mesh->SetMaterial(0,LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ShoreWake")));
			Mesh->RegisterComponent();
			Spray=Mesh;
		}
		Mesh->SetVisibility(true);
		TArray<FVector> V,N;
		TArray<FVector2D> UV;
		TArray<FLinearColor> C;
		TArray<FProcMeshTangent> T;
		TArray<int32> I;
		auto Point=[&](FVector At,float Alpha,FVector2D Tex)
		{
			V.Add(At); UV.Add(Tex);
			C.Add(FLinearColor(.68f,.9f,1.f,Alpha));
		};
		auto* PC=Hero->GetWorld()->GetFirstPlayerController();
		if(!PC || !PC->PlayerCameraManager)return;
		const FVector Eye=PC->PlayerCameraManager->GetCameraLocation();
		for(const FWave& W:Waves)
		{
			const float U=W.Age/1.15f, P=W.Power;
			// Feather both sides of a broken wake. Sample foam in lake space
			// so it doesn't stretch as the crest expands.
			for(int J=0;J<=40;++J)
			{
				const float A=J*(2*PI/40), Noise=FMath::Sin(A*5+W.Seed)+.6f*FMath::Cos(A*9-W.Seed);
				const FVector D(FMath::Cos(A),FMath::Sin(A),0);
				const float R=(5+(32+92*P)*FMath::Sqrt(U))*(1+.095f*Noise);
				const float Width=(5+12*P)*(1-.55f*U);
				const float Alpha=FMath::Clamp(.35f+.42f*Noise,0.f,1.f)*(.38f+.66f*P)*(1-U)*(1-U);
				const int K=V.Num();
				for(int Row=-1;Row<=1;++Row)
				{
					const FVector At=W.Center+D*FMath::Max(.1f,R+Row*Width)+FVector(0,0,1.6+.28*Noise);
					Point(At,Row==0?Alpha:0.f,FVector2D(At.X,At.Y)/94.);
				}
				if(J) I.Append({K-3,K-2,K,K,K-2,K+1,K-2,K-1,K+1,K+1,K-1,K+2});
			}
			if(P<.14f)continue;
			const int Count=19+int(165*P);
			for(int J=0;J<Count;++J)
			{
				float A=J*2.39996f+W.Seed+1.9f*FMath::Sin(J*5.32f);
				const float Rand=FMath::Frac(FMath::Abs(FMath::Sin((J+1)*75.76f)*4293.7f));
				const float Life=.16f+(.16f+.54f*P)*Rand;
				const float Age=W.Age/Life;
				if(Age>=1)continue;
				const FVector Dir(FMath::Cos(A),FMath::Sin(A),0);
				const FVector At=W.Center+Dir*(5+W.Age*(60+150*P)*(.5+.5*FMath::Sin(J*17.2)))+FVector(0,0,490*Life*Life*Age*(1-Age));
				const FVector Side=FVector::CrossProduct(Eye-At,FVector::UpVector).GetSafeNormal()*(.62+P*1.04)*(1-.6*Age)*(.45+.55*Rand);
				const FVector Tail=Dir*1.4+FVector(0,0,Life*8*(1-2*Age));
				const int K=V.Num();
				const float Opacity=.9f*(1-Age);
				// Reserve an isolated UV tile for soft, velocity-aligned droplets.
				Point(At-Side,Opacity,FVector2D(1024,0));
				Point(At+Side,Opacity,FVector2D(1025,0));
				Point(At-Tail-Side,Opacity,FVector2D(1024,1));
				Point(At-Tail+Side,Opacity,FVector2D(1025,1));
				I.Append({K,K+1,K+2,K+2,K+1,K+3});
			}
		}
		Mesh->CreateMeshSection_LinearColor(0,V,I,N,UV,C,T,false,false);
	}
	bool Tick(ACharacter* Hero, float Dt,float GroundCm,float FootZ,float SwimSpeed)
	{
		using namespace ThreeBodyWorldData;
		auto* Move=Hero->GetCharacterMovement();
		const FVector Loc=Hero->GetActorLocation();
		const float X=Loc.X*.01f,Y=Loc.Y*.01f;
		const auto& Lake=X<210 ? HotWater:SoakWater;
		const float Surface=Lake.Y*100;
		const float Incoming=Move->Velocity.Z;
		const bool Sheet=ThreeBodyFrozenSurface(FVector(Loc.X,Loc.Y,GroundCm))>GroundCm;
        const float Depth=Sheet?0.f:Surface-GroundCm;
		const bool Swimming=Move->MovementMode==MOVE_Flying;
		int32 Mask = 0;
		float Wade = 1.f;
		if (Depth > 0 || Swimming)
		{
			auto Request = MakeShared<FJsonObject>();
			Request->SetNumberField(TEXT("depth"),Depth);
			Request->SetNumberField(TEXT("q"),ThreeBody::LakeQ(Lake,X,Y));
			Request->SetNumberField(TEXT("foot"),FootZ-Surface);
			Request->SetBoolField(TEXT("swimming"),Swimming);
			FString Reply, Flags, Scale;
			if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("water"),Request,Reply)
				|| !Reply.Split(TEXT("|"), &Flags, &Scale) || !LexTryParseString(Mask,*Flags)
				|| !LexTryParseString(Wade,*Scale) || !(Wade > 0 && Wade <= 1) || SwimSpeed <= 0)
				return Swimming;
		}
		const bool In=(Mask&1)!=0, Touch=(Mask&2)!=0, Float=(Mask&4)!=0;
		if(Float)
		{
			if(!Swimming)
			{
				Hero->UnCrouch(); SavedBrake=Move->BrakingDecelerationFlying;
				SavedFlySpeed=Move->MaxFlySpeed;
				Move->MaxFlySpeed=228.f;
				Move->BrakingDecelerationFlying=480.f;
				Move->SetMovementMode(MOVE_Flying);
			}
			auto Buoyancy = MakeShared<FJsonObject>();
			Buoyancy->SetStringField(TEXT("mode"), TEXT("buoyancy"));
			Buoyancy->SetNumberField(TEXT("surface"), Surface);
			Buoyancy->SetNumberField(TEXT("locZ"), Loc.Z);
			Buoyancy->SetNumberField(TEXT("ground"), GroundCm);
			Buoyancy->SetNumberField(TEXT("halfHeight"), Hero->GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
			Buoyancy->SetNumberField(TEXT("swimSpeed"), SwimSpeed);
			Buoyancy->SetNumberField(TEXT("flySpeed"), Move->MaxFlySpeed);
			Buoyancy->SetNumberField(TEXT("dt"), Dt);
			Buoyancy->SetNumberField(TEXT("time"), Hero->GetWorld()->GetTimeSeconds());
			FString FloatReply;
			TArray<FString> FloatFields;
			float NextFly = 0.f, Target = 0.f, VelZ = 0.f, Offset = 0.f;
			if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("water"), Buoyancy, FloatReply)
				|| FloatReply.ParseIntoArray(FloatFields, TEXT("|"), false) != 4
				|| !LexTryParseString(NextFly, *FloatFields[0]) || !FMath::IsFinite(NextFly)
				|| !LexTryParseString(Target, *FloatFields[1]) || !FMath::IsFinite(Target)
				|| !LexTryParseString(VelZ, *FloatFields[2]) || !FMath::IsFinite(VelZ)
				|| !LexTryParseString(Offset, *FloatFields[3]) || !FMath::IsFinite(Offset))
			{
				Move->Velocity.Z = 0.f;
				return In;
			}
			Move->MaxFlySpeed = NextFly;
			Move->Velocity.Z = VelZ;
			Hero->AddActorWorldOffset(FVector(0, 0, Offset), true);
		}
		else if(Swimming)
		{
			Move->BrakingDecelerationFlying=SavedBrake;
			Move->MaxFlySpeed=SavedFlySpeed;
			Move->Velocity.Z=0;
			Move->SetMovementMode(MOVE_Falling);
		}
		if (Touch && !Float) { Move->MaxWalkSpeed *= Wade; Move->MaxWalkSpeedCrouched *= Wade; }
		const float Speed=Move->Velocity.Size2D();
		if(Touch)
		{
			auto Emit=[&](FVector Pos,float Power)
			{
				Pos.Z=Surface;
				if(ThreeBody::LakeQ(Lake,Pos.X*.01f,Pos.Y*.01f)>1.02f)return;
				Waves.Add({Pos,-Dt,Power,float(Hero->GetWorld()->GetTimeSeconds())+float(Waves.Num())*1.73f});
			};
			if(!Body.IsValid())
			{
				TInlineComponentArray<USkeletalMeshComponent*> Parts(Hero);
				for(auto* Part:Parts) if(Part->GetFName()==TEXT("HeroNext_Body")) {Body=Part;break;}
			}
			auto SprayRequest = MakeShared<FJsonObject>();
			SprayRequest->SetBoolField(TEXT("swim"), Float);
			SprayRequest->SetBoolField(TEXT("wet"), Wet);
			SprayRequest->SetBoolField(TEXT("wasSwim"), WasFloat);
			SprayRequest->SetNumberField(TEXT("speed"), Speed);
			SprayRequest->SetNumberField(TEXT("impact"), -FMath::Min(LastVz,Incoming));
			SprayRequest->SetNumberField(TEXT("dist"), FVector::Dist2D(Loc,WakeOrigin));
			SprayRequest->SetNumberField(TEXT("dt"), Dt);
			TArray<TSharedPtr<FJsonValue>> Limbs;
			FVector Points[2]{};
			auto* Skel=Body.Get();
			for (int Side=0; Side<2; ++Side)
			{
				const FName Socket=Float?(Side?TEXT("hand_r"):TEXT("hand_l")):(Side?TEXT("ball_r"):TEXT("ball_l"));
				Points[Side]=Skel ? Skel->GetSocketLocation(Socket) : Loc;
				const FVector Local=Hero->GetActorTransform().InverseTransformPosition(Points[Side]);
				const FVector Delta=Local-Previous[Side];
				if (Skel) Previous[Side]=Local;
				TArray<TSharedPtr<FJsonValue>> Sample;
				Sample.Add(MakeShared<FJsonValueNumber>(Delta.X));
				Sample.Add(MakeShared<FJsonValueNumber>(Delta.Z));
				Sample.Add(MakeShared<FJsonValueNumber>(Points[Side].Z-Surface));
				Sample.Add(MakeShared<FJsonValueNumber>(Cool[Side]));
				Limbs.Add(MakeShared<FJsonValueArray>(Sample));
			}
			SprayRequest->SetArrayField(TEXT("limbs"), Limbs);
			float Fx[7];
			if (ThreeBodyRuleQuery::Read(TEXT("splash"), SprayRequest, Fx))
			{
				if (Fx[1]>0) Emit(Loc,Fx[1]);
				if (Fx[2]>0) Emit(Loc-Hero->GetActorForwardVector()*38,Fx[2]);
				if (Fx[0]>0 || Fx[2]>0) WakeOrigin=Loc;
				if (Skel) for (int Side=0; Side<2; ++Side)
				{
					if (Fx[3+Side*2]>0) Emit(Points[Side],Fx[3+Side*2]);
					Cool[Side]=Fx[4+Side*2];
				}
			}
		}
		if(Hero->Tags.Remove(TEXT("TB.IceSplash"))>0)
        {
            FVector Entry=Loc;
            Entry.Z=GroundCm+10.f;
            Waves.Add({Entry,-Dt,1.6f,float(Hero->GetWorld()->GetTimeSeconds())});
        }
        Wet=Touch; WasFloat=Float; LastVz=Incoming;
		Draw(Hero,Dt);
		return In || Sheet;
	}
};
static FSurface& For(ACharacter* Hero)
{
	static FSurface State;
	if(State.Owner.Get()!=Hero){ State=FSurface();State.Owner=Hero; }
	return State;
}
}
