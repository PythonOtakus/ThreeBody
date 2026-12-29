#pragma once
#include "ThreeBodyLandscape.h"
#include "Animation/AnimSequence.h"
#include "Animation/Skeleton.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"

namespace ThreeBodyFootIK
{
// A prop must sample the displayed fingers after pelvis and leg correction.
// Only active pickups install a callback. A local shared reference permits
// the callback to remove itself on completion.
using FGripCallback = TSharedPtr<TFunction<void()>>;
inline TMap<TWeakObjectPtr<USkeletalMeshComponent>, FGripCallback> PostIK;

struct FLeg
{
	int32 Hip, Knee, Foot, Ball;
	FVector Anchor = FVector::ZeroVector;
	double Release = 0.;
	FQuat Tilt = FQuat::Identity;
	double Lift = 0, Weight = 0;
	bool Locked = false;
};

// One solver per body, owned by its delegate. No references across PIE sessions.
struct FSolver
{
	FLeg Legs[2];
	int32 Pelvis;
	bool Hero;
	double Drop = 0, LastTime = -1, LastYaw = 0, Twist = 0, BlendTime = 1;
	FVector LastOrigin = FVector::ZeroVector;
	TWeakObjectPtr<UAnimationAsset> LastClip;
	TArray<FTransform> Previous, From;
	TArray<int32> Branch;
	int32 Frames = 0;
	// Guard-local Quaternius tracks. Both clocks keep running through speed changes.
	TStrongObjectPtr<UAnimSequence> Tread, Swim;
	TArray<int32> SwimMap;
	double SwimBlend=0, Travel=0, SwimTime=0, IdleTime=0;
	// World-space contact from the retargeted source, separate from ankle locks.
	FVector Plant[2]={FVector::ZeroVector,FVector::ZeroVector};
	bool Planted[2]={false,false};
	void LoadSwim(const FReferenceSkeleton& Ref)
	{
		Tread.Reset(LoadObject<UAnimSequence>(nullptr,TEXT("/Game/Guard/GaitStudio/A_Guard_Tread.A_Guard_Tread")));
		Swim.Reset(LoadObject<UAnimSequence>(nullptr,TEXT("/Game/Guard/GaitStudio/A_Guard_Swim.A_Guard_Swim")));
		if(!Tread || !Swim || !Swim->GetSkeleton() || Tread->GetSkeleton()!=Swim->GetSkeleton()
			|| Tread->GetPlayLength()<=0 || Swim->GetPlayLength()<=0) return;
		static const FName Tracks[]={
			TEXT("pelvis"), TEXT("spine_01"), TEXT("spine_02"), TEXT("spine_03"),
			TEXT("spine_04"), TEXT("spine_05"), TEXT("neck_01"), TEXT("neck_02"),
			TEXT("head"), TEXT("clavicle_l"), TEXT("upperarm_l"), TEXT("lowerarm_l"),
			TEXT("hand_l"), TEXT("thigh_l"), TEXT("calf_l"), TEXT("foot_l"),
			TEXT("ball_l"), TEXT("clavicle_r"), TEXT("upperarm_r"), TEXT("lowerarm_r"),
			TEXT("hand_r"), TEXT("thigh_r"), TEXT("calf_r"), TEXT("foot_r"),
			TEXT("ball_r")
		};
		SwimMap.Init(INDEX_NONE,Ref.GetNum());
		for(FName Name:Tracks)
		{
			int32 B=Ref.FindBoneIndex(Name);
			if(B>=0) SwimMap[B]=Swim->GetSkeleton()->GetReferenceSkeleton().FindBoneIndex(Name);
		}
	}
	void Stroke(USkeletalMeshComponent* M,TArray<FTransform>& P,double Step)
	{
		const auto& Ref=M->GetSkeletalMeshAsset()->GetRefSkeleton();
		const double Speed=M->GetOwner()->GetVelocity().Size2D();
		Travel=FMath::Lerp(Travel,FMath::SmoothStep(12.,175.,Speed),1.-FMath::Exp(-6.*Step));
		SwimTime=FMath::Fmod(SwimTime+Step*(.78+.32*Travel+.34*FMath::SmoothStep(228.,355.,Speed)),double(Swim->GetPlayLength()));
		IdleTime=FMath::Fmod(IdleTime+Step,double(Tread->GetPlayLength()));
		const FAnimExtractContext Rest(IdleTime,false), Forward(SwimTime,false);
		// Compose the body once, retaining local finger and attachment offsets.
		for(int B=P.Num()-1;B>=Pelvis;--B)
			if(Branch[B]>=0) P[B]=P[B].GetRelativeTransform(P[Ref.GetParentIndex(B)]);
		for(int B=Pelvis;B<P.Num();++B)
		{
			if(Branch[B]<0) continue;
			if(SwimMap[B]!=INDEX_NONE)
			{
				FTransform A,BPose,Target;
				const FSkeletonPoseBoneIndex Index(SwimMap[B]);
				Tread->GetBoneTransform(A,Index,Rest,false);
				Swim->GetBoneTransform(BPose,Index,Forward,false);
				Target.Blend(A,BPose,Travel);
				const FTransform Land=P[B];
				P[B].Blend(Land,Target,SwimBlend);
			}
			P[B]=P[B]*P[Ref.GetParentIndex(B)];
		}
	}
	bool Init(USkeletalMeshComponent* M, bool IsHero)
	{
		Hero = IsHero;
		Pelvis = M->GetBoneIndex(TEXT("pelvis"));
		if (Pelvis < 0 || !M->GetSkeletalMeshAsset()) return false;
		for (int32 I=0; I<2; ++I)
		{
			auto& L = Legs[I];
			L.Hip = M->GetBoneIndex(I ? TEXT("thigh_r") : TEXT("thigh_l"));
			L.Knee = M->GetBoneIndex(I ? TEXT("calf_r") : TEXT("calf_l"));
			L.Foot = M->GetBoneIndex(I ? TEXT("foot_r") : TEXT("foot_l"));
			L.Ball = M->GetBoneIndex(I ? TEXT("ball_r") : TEXT("ball_l"));
			if (L.Hip <= Pelvis || L.Knee <= L.Hip || L.Foot <= L.Knee || L.Ball <= L.Foot) return false;
		}
		const auto& Ref = M->GetSkeletalMeshAsset()->GetRefSkeleton();
		if(IsHero) LoadSwim(Ref);
		Branch.Init(-1, Ref.GetNum());
		for (int32 B=Pelvis; B<Branch.Num(); ++B)
		{
			Branch[B] = B == Pelvis ? 0 : Branch[Ref.GetParentIndex(B)];
			for (int32 I=0; I<2; ++I)
			{
				if (B==Legs[I].Hip) Branch[B]=1+3*I;
				if (B==Legs[I].Knee) Branch[B]=2+3*I;
				if (B==Legs[I].Foot) Branch[B]=3+3*I;
			}
		}
		return true;
	}

	// Interpolate in parent space only at single-node clip changes, preserving bone lengths.
	void Transition(USkeletalMeshComponent* M, TArray<FTransform>& P, double Dt, bool Reset)
	{
		if (Hero) return;
		auto* Player = M->GetSingleNodeInstance();
		auto* Clip = Player ? Player->GetAnimationAsset() : nullptr;
		if (Reset || Previous.Num()!=P.Num()) BlendTime=1;
		else if (Clip != LastClip.Get())
		{
			From = Previous;
			BlendTime=0;
		}
		LastClip=Clip;
		BlendTime+=Dt;
		if (BlendTime < .18 && From.Num()==P.Num())
		{
			const auto& Ref = M->GetSkeletalMeshAsset()->GetRefSkeleton();
			const float Alpha = FMath::SmoothStep(0.,.18,BlendTime);
			for (int32 B=P.Num()-1; B>=Pelvis; --B)
			{
				if (Branch[B]<0) continue;
				const int32 Parent=Ref.GetParentIndex(B);
				const FTransform Local=P[B].GetRelativeTransform(P[Parent]);
				P[B].Blend(From[B].GetRelativeTransform(From[Parent]), Local, Alpha);
			}
			for (int32 B=Pelvis; B<P.Num(); ++B)
				if (Branch[B]>=0) P[B]=P[B]*P[Ref.GetParentIndex(B)];
		}
		Previous=P;
	}

	void Update(USkeletalMeshComponent* M)
	{
		if (!IsInGameThread() || !M || !M->IsRegistered() || !M->GetWorld() || !M->GetSkeletalMeshAsset()) return;
		UWorld* W=M->GetWorld();
		const double Now=W->GetTimeSeconds();
		if (Now==LastTime || !W->IsGameWorld()) return;
		const FTransform World=M->GetComponentTransform();
		const FVector Origin=World.GetLocation();
		const double Yaw=World.Rotator().Yaw;
		const double Elapsed=Now-LastTime;
		const double Dt=FMath::Clamp(Elapsed,.001,.1);
		const double Dist=FVector::Dist2D(LastOrigin,Origin);
		const bool Reset=LastTime<0 || Elapsed>.22 || Dist>160 || (Hero && SwimBlend>.01);
		const double Speed=Reset ? 0 : Dist/Dt;
		const double Turn=Reset ? 0 : FMath::UnwindDegrees(Yaw-LastYaw);
		LastTime=Now; LastOrigin=Origin; LastYaw=Yaw;
		if (Hero)
		{
			const auto* C=Cast<ACharacter>(M->GetOwner());
			if (C && C->GetCharacterMovement() && C->GetCharacterMovement()->IsFalling())
			{
				LastTime=-1; SwimBlend=Travel=0;
				return;
			}
		}
		// FinalizeBoneTransform has already swapped buffers. Only touch the evaluated
		// game-thread display pose, never the worker's editable buffer or source clip.
		auto& P=const_cast<TArray<FTransform>&>(M->GetComponentSpaceTransforms());
		if (P.Num()!=Branch.Num() || !P.IsValidIndex(Legs[1].Ball)) return;
		if (Hero)
		{
			const auto* C=Cast<ACharacter>(M->GetOwner());
			const bool Swimming=C && (C->ActorHasTag(TEXT("TB.IceTread")) || (C->GetCharacterMovement() && C->GetCharacterMovement()->MovementMode==MOVE_Flying));
			const double Step=Elapsed>Now || Elapsed<0 ? Dt : FMath::Min(Elapsed,.34);
			SwimBlend=FMath::Lerp(SwimBlend,Swimming?1.:0.,1.-FMath::Exp(-10.*Step));
			if (Swimming || SwimBlend>.01)
			{
				if (SwimMap.Num()==P.Num()) Stroke(M,P,Step);
				return;
			}
		}
		Transition(M,P,Dt,Reset);
		const double Smooth=Reset ? 1. : 1.-FMath::Exp(-24.*Dt);
		// Integrate yaw lag at constant angular velocity over this sample.
		const double Interval=Hero && !Reset ? Elapsed : Dt;
		const double Decay=FMath::Exp(-14.*Interval);
		const double Rate=FMath::Abs(Turn)/Interval;
		const double Grip=Hero ? 1.-FMath::SmoothStep(100.,560.,Rate) : 1.-FMath::SmoothStep(3.,18.,FMath::Abs(Turn));
		Twist=Reset ? 0. : FMath::Clamp(Twist*Decay-Turn*(Hero ? (1.-Decay)/(14.*Interval) : Decay),-13.,13.);
		const FQuat Lag(FVector::UpVector,FMath::DegreesToRadians(Twist));
		const FVector Center=P[Pelvis].GetLocation();
		auto Rotate=[&](const FVector& V){return Center+Lag.RotateVector(V-Center);};
		const double Sole=Hero ? 2.2 : 1.35;
		const double Terrain=ThreeBodyLand::RenderedGroundCm(Origin);
		const bool OnTerrain=FMath::Abs(Terrain-Origin.Z)<25.;
		FCollisionQueryParams Query(SCENE_QUERY_STAT(ThreeBodySole),false,M->GetOwner());
		const FCollisionObjectQueryParams Static(ECC_WorldStatic);
		auto Floor=[&](FVector Point)
		{
			Point.Z=Origin.Z;
			double H=OnTerrain ? ThreeBodyLand::RenderedGroundCm(Point) : Origin.Z-Sole;
			FHitResult Hit;
			if (W->LineTraceSingleByObjectType(Hit,Point+FVector(0,0,32),Point-FVector(0,0,40),Static,Query)
				&& Hit.ImpactNormal.Z>.61)
				H=OnTerrain ? FMath::Max(H,Hit.ImpactPoint.Z) : Hit.ImpactPoint.Z;
			return FMath::Clamp(H,Origin.Z-28.,Origin.Z+26.);
		};
		FVector Targets[2];
		double DesiredDrop=0;
		// Match the lower boot to the sampled ground, even when the retargeted
		// run has both feet above its reference plane. Preserve the swing arc.
		double ToeGap[2]={};
		auto Boot=[&](const FLeg& L,int32 Index)
		{
			const FVector A=World.TransformPosition(Rotate(P[L.Foot].GetLocation()));
			const FVector B=World.TransformPosition(Rotate(P[L.Ball].GetLocation()));
			ToeGap[Index]=B.Z-.7-Floor(B);
			return FMath::Min(A.Z-9.7-Floor(A),ToeGap[Index]);
		};
		const FVector Velocity=Hero ? M->GetOwner()->GetVelocity() : FVector::ZeroVector;
		const double Pace=Velocity.Size2D();
		const bool Running=Pace>100.;
		const double RunWeight=FMath::SmoothStep(230.,390.,Pace)*Grip;
		const FVector TravelDir=Velocity.GetSafeNormal2D();
		const FVector HipCenter=World.TransformPosition(Center);
		// Both the kneeling pickup and the crouch overlay lower the pelvis in
		// the source clip. Use actual pose height so blends work in both directions.
		const double Deep=Hero ? 1.-FMath::SmoothStep(49.,78.,HipCenter.Z-Origin.Z) : 0.;
		const double Stance=Deep*(1.-FMath::SmoothStep(12.,95.,Pace));
		const double Gaps[2]={Running ? Boot(Legs[0],0) : 0.,Running ? Boot(Legs[1],1) : 0.};
		const double Low=FMath::Min(Gaps[0],Gaps[1]);
		const auto* Driver=Running ? Cast<USkeletalMeshComponent>(M->GetAttachParent()) : nullptr;
		const UAnimInstance* Pose=Driver ? Driver->GetAnimInstance() : nullptr;
		for (int32 I=0; I<2; ++I)
		{
			FLeg& L=Legs[I];
			const FVector A=Rotate(P[L.Foot].GetLocation());
			const FVector B=Rotate(P[L.Ball].GetLocation());
			const FVector Ankle=World.TransformPosition(A);
			const FVector Forward=World.TransformVector(B-A).GetSafeNormal2D();
			const FVector Side=FVector::CrossProduct(FVector::UpVector,Forward);
			const double Clearance=FMath::Max(A.Z-(Hero ? 9.7 : 9.2),B.Z-(Hero ? .7 : 1.9));
			const double Gap=Gaps[I];
			const double Contact=Running?1.-FMath::SmoothStep(1.,10.,Gap-Low):1.-FMath::SmoothStep(1.2,10.,Clearance);
			// A planted toe may pivot while the ankle describes an arc. Do not
			// constrain both points or retain the anchor through a swing phase.
			const double Pressure=Pose ? Pose->GetCurveValue(I ? TEXT("contact_r") : TEXT("contact_l")) : 0.;
			// A low heel does not imply a grounded forefoot on a banked turn.
			const double ToeRise=ToeGap[I]-Low;
			// A strong curve can overlap the first swing frame. Release from
			// the old contact over a short arc, never replant a raised toe.
			if (Reset || Pressure<.32 || !Running) L.Release=0.;
			else if (Planted[I] && ToeRise>7.) L.Release=1.;
			if (Reset || Pressure<.32 || ToeRise>7.) Planted[I]=false;
			const FVector Ball=World.TransformPosition(B);
			if (!Planted[I] && Pressure>=.65 && ToeRise<4. && !Reset)
			{
				Plant[I]=Ball; L.Release=0.;
				Planted[I]=true;
			}
			// Release through the pivot. Only plant again once yaw has settled.
			if (Reset || Contact<.55 || Speed>620 || (Hero ? Rate>=560. : FMath::Abs(Turn)>32.)) L.Locked=false;
			if (!L.Locked && Contact>.86 && Speed<620 && (!Hero || Rate<360.))
			{
				L.Anchor=Ankle; L.Locked=true;
			}
			FVector Hold=FVector::ZeroVector;
			if (Planted[I])
			{
				L.Locked=false;
				Hold=Plant[I]-Ball;
				Hold.Z=0;
				Hold=Hold.GetClampedToMaxSize(11.);
				Plant[I]=Ball+Hold;
				Hold*=Contact*FMath::SmoothStep(.32,.78,Pressure);
			}
			else if (L.Release>.01 && !L.Locked)
			{
				L.Release*=FMath::Exp(-14.*Dt);
				Hold=Plant[I]-Ball;
				Hold.Z=0.;
				Hold=Hold.GetClampedToMaxSize(11.)*(L.Release*FMath::SmoothStep(.32,.78,Pressure));
			}
			else if (L.Locked)
			{
				L.Release=0.;
				Hold=L.Anchor-Ankle; Hold.Z=0;
				const double Limit=Speed>90 ? 8. : 5.;
				Hold=Hold.GetClampedToMaxSize(Limit);
				L.Anchor=Ankle+Hold;
				Hold*=Contact*Grip;
			}
			const FVector Site=Ankle+Hold;
			const double Heel=Floor(Site-Forward*5.), Toe=Floor(Site+Forward*16.);
			const double Edge=Floor(Site+Side*6.);
			const double Base=Heel+(Toe-Heel)*5./21.;
			const double Pitch=FMath::Clamp((Toe-Heel)/21.,-.56,.56);
			const double Opposite=Hero && Contact>.05 ? Floor(Site-Side*6.) : 2.*Base-Edge;
			const double Confidence=1.-FMath::SmoothStep(1.5,6.,FMath::Abs((Edge+Opposite)*.5-Base));
			const double Roll=FMath::Clamp((Edge-Opposite)/12.,-.4,.4)*Confidence;
			// The guard's retargeted neutral pose rests on the forefoot. Rotate
			// around the ball on contact, dropping the heel without sinking the toe.
			const double HeelBias=Hero ? .085 * Contact : 0.;
			const FVector Normal=(FVector::UpVector-Forward*(Pitch+HeelBias)-Side*Roll).GetSafeNormal();
			const FQuat Tilt=FQuat::FindBetweenNormals(FVector::UpVector, World.InverseTransformVectorNoScale(Normal));
			const double Ground=FMath::Max(Heel+5.*Pitch,Toe-16.*Pitch);
			const double Delta=Ground+Sole-Origin.Z-15.*HeelBias;
			const double BaseOffset=Running ? FMath::Clamp((.65-Gap)*Contact+FMath::Max(0.,.5-Gap)*(1.-Contact),-25.,23.) : FMath::Clamp(Delta*Contact+FMath::Max(0.,Delta-Clearance)*(1.-Contact),-22.,25.);
			// In a kneel both ankles can be raised. The lowest point of each
			// boot, not the ankle alone, locates the contact plane.
			double Offset=BaseOffset;
			if (Stance>0.)
			{
				const double HeelGap=Ankle.Z-9.7-Floor(Site);
				const double BallGap=Ball.Z-.7-Floor(Ball+Hold);
				Offset=FMath::Lerp(BaseOffset,FMath::Clamp(.35-FMath::Min(HeelGap,BallGap),-19.,18.),Stance);
			}
			L.Lift=FMath::Lerp(L.Lift,Offset,Running && Contact>.8 ? 1. : Offset>L.Lift ? FMath::Max(.83,Smooth) : Smooth);
			if (L.Release>.01)
			{
				// Reduce only excess height relative to the support plane.
				const double Excess=FMath::Max(0.,ToeRise+L.Lift-4.);
				L.Lift-=FMath::Min(9.,Excess*L.Release*FMath::SmoothStep(.32,.78,Pressure));
			}
			L.Weight=FMath::Lerp(L.Weight,Contact,Smooth);
			const double TiltBlend=Hero && Running ? FMath::Lerp(Smooth,1.-FMath::Exp(-36.*Dt),Contact) : Smooth;
			L.Tilt=FQuat::Slerp(L.Tilt,Tilt,TiltBlend).GetNormalized();
			// Shorten the trailing swing arc only. Use the pelvis for phase
			// and both terrain samples for clearance. Keep this out of Drop.
			FVector Swing=FVector::ZeroVector;
			if (RunWeight>0. && !Planted[I] && Contact<.5)
			{
				const double Behind=FVector::DotProduct(HipCenter-Ankle,TravelDir);
				const double Phase=FMath::SmoothStep(0.,24.,Behind)*(1.-FMath::SmoothStep(0.,.5,Contact));
				const double Excess=FMath::Max(0.,Ankle.Z+L.Lift-Origin.Z-23.);
				const double Free=FMath::Max(0.,Gap+L.Lift-6.);
				const double LowerBy=RunWeight*Phase*FMath::Min3(20.,.62*Excess,Free);
				Swing=(TravelDir*.42-FVector::UpVector)*LowerBy;
			}
			Targets[I]=A+World.InverseTransformVector(Hold+Swing+FVector(0,0,L.Lift));
			DesiredDrop=FMath::Min(DesiredDrop,L.Lift*.88);
		}
		Drop=FMath::Lerp(Drop,FMath::Max(-18.,DesiredDrop),Running?FMath::Max(.76,Smooth):Smooth);
		// Keep the folded leg clear of the ground without lifting the feet
		// or changing the gameplay capsule. Solve the legs from the new hip.
		const double HipShift=FMath::Lerp(Drop,FMath::Clamp(53.-(HipCenter.Z-Origin.Z),0.,32.),Deep);
		const FVector Lower=World.InverseTransformVector(FVector(0,0,HipShift));
		// Rigid segment deltas propagate to twist/corrective bones, toes and clothing.
		FTransform D[7];
		D[0]=FTransform(Lag,Center+Lower-Lag.RotateVector(Center));
		for (int32 I=0; I<2; ++I)
		{
			const auto& L=Legs[I];
			const FVector H=P[L.Hip].GetLocation(), K=P[L.Knee].GetLocation(), A=P[L.Foot].GetLocation();
			const FVector Hip=Rotate(H)+Lower;
			const double Upper=(K-H).Size(), Shin=(A-K).Size();
			if (Upper<1 || Shin<1 || Targets[I].ContainsNaN()) return;
			const FVector Axis=(Targets[I]-Hip).GetSafeNormal();
			if (Axis.IsNearlyZero()) return;
			const double Reach=FMath::Clamp((Targets[I]-Hip).Size(),FMath::Abs(Upper-Shin)+.01,Upper+Shin-.002);
			const FVector End=Hip+Axis*Reach;
			const double Along=(Upper*Upper-Shin*Shin+Reach*Reach)/(2.*Reach);
			const FVector Original=Lag.RotateVector((A-H).GetSafeNormal());
			const FVector Bend=FVector::VectorPlaneProject(Lag.RotateVector(K-H),Original).GetSafeNormal();
			FVector Pole=FVector::VectorPlaneProject(Bend,Axis).GetSafeNormal();
			if (Pole.IsNearlyZero()) Pole=FVector::VectorPlaneProject(FVector::RightVector,Axis).GetSafeNormal();
			const FVector Pivot=Hip+Axis*Along;
			const double Radius=FMath::Sqrt(FMath::Max(0.,Upper*Upper-Along*Along));
			if (Deep>0. && Radius>.1)
			{
				// Rotate around the hip-ankle axis. This keeps both bone lengths
				// fixed even on a bank where only one knee approaches the ground.
				const FVector Predicted=World.TransformPosition(Pivot+Pole*Radius);
				const double Penetration=Floor(Predicted)+10.-Predicted.Z;
				const FVector Up=FVector::VectorPlaneProject(World.InverseTransformVectorNoScale(FVector::UpVector),Axis);
				const double Rise=World.TransformVector(Up.GetSafeNormal()*Radius).Z;
				if (Penetration>0. && Rise>.1)
				{
					const FVector N=Up.GetSafeNormal();
					const double Cos=FMath::Clamp(FVector::DotProduct(Pole,N)+Deep*Penetration/Rise,-1.,1.);
					const FVector Tangent=FVector::VectorPlaneProject(Pole,N).GetSafeNormal();
					if (!Tangent.IsNearlyZero()) Pole=N*Cos+Tangent*FMath::Sqrt(1.-Cos*Cos);
				}
			}
			const FVector Knee=Pivot+Pole*Radius;
			auto Segment=[](FVector Start,FVector Dest,FQuat Q)
			{
				Q.Normalize();
				return FTransform(Q,Dest-Q.RotateVector(Start));
			};
			D[1+I*3]=Segment(H,Hip,FQuat::FindBetweenVectors(Lag.RotateVector(K-H),Knee-Hip)*Lag);
			D[2+I*3]=Segment(K,Knee,FQuat::FindBetweenVectors(Lag.RotateVector(A-K),End-Knee)*Lag);
			D[3+I*3]=Segment(A,End,FQuat::Slerp(FQuat::Identity,L.Tilt,L.Weight)*Lag);
		}
		for (const auto& X:D) if (X.ContainsNaN()) return;
		for (int32 B=Pelvis; B<P.Num(); ++B)
			if (Branch[B]>=0) P[B]=P[B]*D[Branch[B]];
		// Correct the residual when the downhill leg has reached full extension.
		// Keep the solved joint lengths and the relative motion of the swing leg.
		if (Running)
		{
			double Gap=100., Toe=100.;
			for (const auto& Leg:Legs)
			{
				const FVector F=World.TransformPosition(P[Leg.Foot].GetLocation());
				const FVector B=World.TransformPosition(P[Leg.Ball].GetLocation());
				const double BZ=B.Z-Floor(B)-.7;
				Gap=FMath::Min(Gap,FMath::Min(F.Z-Floor(F)-9.7,BZ));
				Toe=FMath::Min(Toe,BZ);
			}
			// Floor already contains the visual lift. Grounded Hero support may sink
			// 2.5 mm into soft ground, but the forefoot must stay above the surface.
			double Shift=Hero ? -.25-Gap : .4-Gap;
			if (Hero) Shift=FMath::Max(Shift,-Toe);
			const FVector Offset=World.InverseTransformVector(FVector(0,0,FMath::Clamp(Shift,-12.,8.)));
			for (int32 B=Pelvis;B<P.Num();++B)
				if(Branch[B]>=0) P[B].AddToTranslation(Offset);
		}
		if (++Frames==5)
			UE_LOG(LogTemp,Display,TEXT("ThreeBodyFootIK %s offset %.2f %.2f pelvis %.2f turn %.1f"),*GetNameSafe(M->GetOwner()),Legs[0].Lift,Legs[1].Lift,Drop,Twist);
	}
};

inline void Attach(USkeletalMeshComponent* M, bool Hero)
{
	auto State=MakeShared<FSolver>();
	if (!State->Init(M,Hero)) return;
	TWeakObjectPtr<USkeletalMeshComponent> Weak=M;
	M->RegisterOnBoneTransformsFinalizedDelegate(FOnBoneTransformsFinalizedMultiCast::FDelegate::CreateLambda(
		[Weak,State]()
		{
			State->Update(Weak.Get());
			if (State->Hero && !PostIK.IsEmpty())
			{
				const auto Callback=PostIK.FindRef(Weak);
				if (Callback) (*Callback)();
			}
		}));
}
}
