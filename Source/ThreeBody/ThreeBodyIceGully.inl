#pragma once
#include "Components/StaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimInstance.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ThreeBodyLandscape.h"

// Transient render/animation bindings only. The managed tick owns the timeline.
namespace ThreeBodyIce
{
struct FPool
{
 FVector Center=FVector::ZeroVector, Contact=FVector::ZeroVector;
 float Radius=0, Age=-1, Thaw=0;
 TWeakObjectPtr<UMaterialInstanceDynamic> Sheet,Bed;
};
struct FView
{
 TWeakObjectPtr<AThreeBodyCharacter> Owner;
 TArray<FPool> Pools;
 TArray<TWeakObjectPtr<UStaticMeshComponent>> Chips;
 int32 Active=-1,Reading=-1;
 FVector Start=FVector::ZeroVector,End=FVector::ZeroVector,Entry=FVector::ZeroVector;
 float Depth=0;
 bool Vault=false;
 TStrongObjectPtr<UAnimSequence> Rise;
};
static FView& View()
{
 static FView V;
 return V;
}
static UStaticMeshComponent* Place(AActor* A,UStaticMesh* Mesh,const FVector& At,const FVector& Size,FRotator Rot)
{
 if(!Mesh)return nullptr;
 auto* C=NewObject<UStaticMeshComponent>(A);
 C->SetMobility(EComponentMobility::Movable);
 C->SetStaticMesh(Mesh);
 C->SetGenerateOverlapEvents(false);
 C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
 C->SetCanEverAffectNavigation(false);
 const auto B=Mesh->GetBounds();
 const FVector S=Size/(B.BoxExtent*2.).ComponentMax(FVector(.01));
 C->SetWorldTransform(FTransform(Rot,At-Rot.RotateVector(S*B.Origin),S));
 C->RegisterComponent();
 return C;
}
static void Build(AThreeBodyCharacter* Hero,AActor* Director,const ThreeBodyAdventureNext::FRunConfig& Cfg)
{
 auto& V=View();
 V=FView(); V.Owner=Hero;
 auto* Plane=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Plane"));
 auto* Cliff=LoadObject<UStaticMesh>(nullptr,TEXT("/Game/Fab/Megascans/3D/Ice_Cliff_uhprdg2fa/Medium/uhprdg2fa_tier_2/StaticMeshes/uhprdg2fa_tier_2"));
 auto* Stone=LoadObject<UStaticMesh>(nullptr,TEXT("/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1"));
 auto* Frost=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ChaogeFrostRock"));
 V.Rise.Reset(LoadObject<UAnimSequence>(nullptr,TEXT("/Game/Guard/MotionTransfer/Anims/MT_M_Relaxed_Traversal_Vault_1_0_stand_F_Lfoot")));
 FRandomStream R(7315);
 for(auto& Def:Cfg.IceZones)
 {
  auto& P=V.Pools.AddDefaulted_GetRef();
  P.Center=Def.CenterCm; P.Radius=Def.RadiusCm;
  P.Center.Z=ThreeBody::TerrainHeightM(P.Center.X*.01,P.Center.Y*.01)*100.+6;
  for(int Layer=0;Layer<2;++Layer)
  {
   auto* Mat=LoadObject<UMaterialInterface>(nullptr,Layer?TEXT("/Game/Chaoge/SurfaceNext/Materials/M_RiftGlass"):TEXT("/Game/Chaoge/SurfaceNext/Materials/M_RiftBed"));
   auto* C=Place(Director,Plane,P.Center+FVector(0,0,Layer*2),FVector(P.Radius*2.8,P.Radius*2.8,.01),FRotator::ZeroRotator);
   if(!Mat || !C)continue;
   C->SetCastShadow(false);
   (Layer?P.Sheet:P.Bed)=C->CreateDynamicMaterialInstance(0,Mat);
  }
  // Broken rock and ice on the banks only. Leave the approach and exit open.
  for(int i=0;i<14;++i){
   float A=FMath::DegreesToRadians((i<7?20.f:200.f)+R.FRandRange(-47,47));
   FVector At=P.Center+FVector(FMath::Cos(A),FMath::Sin(A),0)*(P.Radius+R.FRandRange(62,152));
   At.Z=ThreeBodyLand::RenderedGroundCm(At);
   const bool Ridge=i%5==0;
   float L=Ridge?R.FRandRange(125,198):R.FRandRange(24,80);
   if(Ridge){
    const FRotator Yaw(0,FMath::RadiansToDegrees(A),0);
    Place(Director,Stone,At+FVector(0,0,.065*L),FVector(L*.85,L*1.34,L*.75),Yaw);
    Place(Director,Stone,At+FVector(0,0,.17*L),FVector(L*.67,L*1.16,L*.54),Yaw);
   }
   auto* C=Place(Director,Ridge?Cliff:Stone,At+FVector(0,0,L*(Ridge?.14:.08)),FVector(L*.56,L,L*(Ridge?.68:.45)),FRotator(R.FRandRange(-15,15),FMath::RadiansToDegrees(A),R.FRandRange(-12,12)));
   if(C && !Ridge && i%3 && Frost)C->SetMaterial(0,Frost);
  }
 }
 auto* Shard=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Chaoge/SurfaceNext/Materials/M_RiftShard"));
 for(int i=0;i<12;++i){
  float L=R.FRandRange(9,32);
  if(auto* C=Place(Director,Stone,FVector::ZeroVector,FVector(L,L*.58,L*.16),FRotator::ZeroRotator)){
   C->SetVisibility(false);C->SetCastShadow(false);
   if(Shard)C->SetMaterial(0,Shard);
   V.Chips.Add(C);
  }
 }
 UE_LOG(LogThreeBody,Log,TEXT("[IceGully] pools=%d chips=%d"),V.Pools.Num(),V.Chips.Num());
}
static void Break(AThreeBodyCharacter* H,int32 Index)
{
 auto& V=View();
 if(!V.Pools.IsValidIndex(Index) || V.Active>=0)return;
 FPool& P=V.Pools[Index]; V.Active=Index;P.Age=0;
 V.Start=H->GetActorLocation();P.Contact=V.Start;
 FVector Dir=(V.Start-P.Center).GetSafeNormal2D();
 if(FVector::Dist2D(V.Start,P.Center)<80) Dir=-FVector(.40,-.9165,0);
 V.End=P.Center+Dir*(P.Radius+64);
 V.End.Z=V.Start.Z;
 V.Vault=false;
 H->GetCharacterMovement()->StopMovementImmediately();
 H->Tags.AddUnique(TEXT("TB.IceSplash"));
 UE_LOG(LogThreeBody,Log,TEXT("[IceGully] plunge zone=%d"),Index);
}
static void Release(AThreeBodyCharacter* H)
{
 auto& V=View();
 H->Tags.Remove(TEXT("TB.IceTread"));
 V.Depth=0; V.Active=-1;
}
static bool Tick(AThreeBodyCharacter* H,AActor* Director,const ThreeBodyAdventureNext::FRunState& State,float Dt,bool Hot)
{
 auto& V=View();
 if(V.Owner.Get()!=H) Build(H,Director,State.Config);
 const FVector Loc=H->GetActorLocation();
 for(int32 i=0;i<V.Pools.Num();++i)
 {
  auto& P=V.Pools[i];
  if(FVector::DistSquared2D(Loc,P.Center)>FMath::Square(9000.) && V.Active!=i && P.Age<0)continue;
  if(P.Age>=0)P.Age+=Dt;
  const bool On=State.CurrentIceZone==i && FVector::Dist2D(Loc,P.Center)<P.Radius+8;
  if(On && V.Active!=i){ P.Contact=Loc;P.Age=-1; }
  auto Q=MakeShared<FJsonObject>();
  Q->SetStringField(TEXT("mode"),TEXT("IceLook"));
  Q->SetNumberField(TEXT("dt"),Dt);
  Q->SetNumberField(TEXT("age"),P.Age);
  Q->SetNumberField(TEXT("thaw"),P.Thaw);
  Q->SetBoolField(TEXT("hot"),Hot);
  Q->SetNumberField(TEXT("timer"),On?State.ThinIceTimer:0);
  Q->SetNumberField(TEXT("window"),State.Config.IceCrackSeconds+(State.bLowerIceAid?State.Config.IceAidExtraSeconds:0));
  float A[8]={};
  if(!ThreeBodyRuleQuery::Read(TEXT("tick"),Q,A)){if(V.Active==i)Release(H);continue;}
  P.Thaw=A[0];
  if(P.Contact.IsZero())P.Contact=P.Center;
  for(auto* M:{P.Sheet.Get(),P.Bed.Get()})if(M){
   M->SetScalarParameterValue(TEXT("HitX"),.5+(P.Contact.X-P.Center.X)/(2.8*P.Radius));
   M->SetScalarParameterValue(TEXT("HitY"),.5+(P.Contact.Y-P.Center.Y)/(2.8*P.Radius));
   M->SetScalarParameterValue(TEXT("Stress"),A[1]);
   M->SetScalarParameterValue(TEXT("BreakOut"),A[2]);
   M->SetScalarParameterValue(TEXT("Melt"),P.Thaw);
   M->SetScalarParameterValue(TEXT("Roughness"),M==P.Sheet.Get()?.28f-.17f*P.Thaw:.19f);
  }
  if(P.Age>0 && A[2]==0 && A[1]==0)P.Age=-1;
  if(V.Active!=i)continue;
  float T=P.Age;
  for(int j=0;j<V.Chips.Num();++j)if(auto* Chip=V.Chips[j].Get()){
   float Angle=j*2.4f;
   float Z=T*(310+39*(j%6)-620*T);
   bool Show=Z>0 && A[7]>0;
   Chip->SetVisibility(Show);
   if(Show){
    FVector At=P.Contact+FVector(FMath::Cos(Angle),FMath::Sin(Angle),0)*(30+T*(90+17*(j%5)));
    At.Z=P.Center.Z+Z;
    Chip->SetWorldLocationAndRotation(At,FRotator(T*423,j*71,T*315));
   }
  }
  if(A[7]<=0 || FVector::Dist2D(Loc,P.Center)>P.Radius+150){Release(H);continue;}
  V.Depth=A[3];
  if(A[5]>0)H->Tags.AddUnique(TEXT("TB.IceTread"));else H->Tags.Remove(TEXT("TB.IceTread"));
  H->GetCharacterMovement()->StopMovementImmediately();
  auto To=FMath::Lerp(V.Start,V.End,double(A[4]));
  To.Z=ThreeBody::TerrainHeightM(To.X*.01,To.Y*.01)*100.+H->GetCapsuleComponent()->GetScaledCapsuleHalfHeight()+2;
  H->SetActorLocationAndRotation(To,FMath::RInterpTo(H->GetActorRotation(),(V.End-V.Start).Rotation(),Dt,7),true);
  if(A[6]>0 && !V.Vault && V.Rise.IsValid()){
   TInlineComponentArray<USkeletalMeshComponent*> Parts(H);
   for(auto* Mesh:Parts){
    auto* Inst=Mesh->GetAnimInstance();
    if(!Inst || !Mesh->GetSkeletalMeshAsset() || Mesh->GetSkeletalMeshAsset()->GetSkeleton()!=V.Rise->GetSkeleton())continue;
    if(Inst->PlaySlotAnimationAsDynamicMontage(V.Rise.Get(),TEXT("DefaultSlot"),.18f,.34f,1.42f,1,-1.f,.43f)){
     V.Vault=true;UE_LOG(LogThreeBody,Log,TEXT("[IceGully] recovery montage %s"),*Mesh->GetName());break;
    }
   }
  }
 }
 return V.Active>=0;
}
}
float ThreeBodyIceDepth(const AActor* A)
{
 auto& V=ThreeBodyIce::View();
 if(V.Owner.Get()!=A)return 0;
 const FVector Feet=V.Owner->GetFeetLocation();
 for(const auto& P:V.Pools){
  const float R=FVector::Dist2D(Feet,P.Center)/P.Radius;
  if(R>1.32f || FMath::Abs(Feet.Z-P.Center.Z)>24.f)continue;
  const float Skin=P.Center.Z+2.-ThreeBodyLand::RenderedGroundCm(Feet);
  return V.Depth-Skin*(1-FMath::SmoothStep(1.18f,1.32f,R));
 }
 return V.Depth;
}
