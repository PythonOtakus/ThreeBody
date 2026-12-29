#pragma once
#include "ProceduralMeshComponent.h"

namespace ThreeBodyLakeIce
{
using namespace ThreeBodyWorldData;
constexpr int Segments=12;
struct FSheet
{
 TWeakObjectPtr<UProceduralMeshComponent> Skin;
 TWeakObjectPtr<UMaterialInstanceDynamic> Material;
 TArray<TWeakObjectPtr<UProceduralMeshComponent>> Pieces;
 FVector Hole=FVector::ZeroVector;
 TArray<FVector> Seeds;
 FVector Stamp=FVector::ZeroVector,LastStamp=FVector::ZeroVector;
 float Load=0,LastLoad=0;
 float Ice=0,Age=-1,Stress=0,Impact=0,Peak=0;
 bool Solid=false;
};
struct FView
{
 TWeakObjectPtr<AActor> Director;
 FSheet Lakes[2];
};
static FView& View()
{
 // Live Coding preserves local statics by symbol. Change this storage
 // name when the sheet layout changes, or rebuild before entering PIE.
 static FView FractureViewV2;
 return FractureViewV2;
}
static FVector Rim(int i)
{
 // A convex crack perimeter is required by the half-plane subtraction.
 static constexpr double Angles[Segments]={0.,18.,55.,69.,112.,151.,172.,211.,233.,279.,302.,345.};
 const double A=FMath::DegreesToRadians(Angles[i%Segments]);
 return FVector(238.*FMath::Cos(A)+26.*FMath::Sin(A),206.*FMath::Sin(A),0);
}

// Subtract the contact polygon from the real lake fan. The same triangles go
// to Chaos and the renderer, so the opening also works for camera/foot traces.
static void Rebuild(FSheet& S,int Index)
{
 auto* Mesh=S.Skin.Get();
 if(!Mesh)return;
 const auto& L=Index?SoakWater:HotWater;
 const auto* Border=Index?LakeSoakOutline:LakeHotOutline;
 const FVector Center(L.X*100.,L.Z*100.,L.Y*100.+7.);
 TArray<FVector> V,N;
 TArray<FVector2D> UV;
 TArray<FLinearColor> Colors;
 TArray<int32> Tris;
 TArray<FProcMeshTangent> Tangents;
 auto Emit=[&](const TArray<FVector>& Poly)
 {
  if(Poly.Num()<3)return;
  int Base=V.Num();
  for(auto P:Poly){
   V.Add(P);UV.Add(FVector2D(P.X/890.,P.Y/890.));
   N.Add(FVector::UpVector);Tangents.Add(FProcMeshTangent(1,0,0));
   Colors.Add(FLinearColor(FMath::Clamp(ThreeBody::LakeQ(L,P.X*.01,P.Y*.01),0.f,1.f),0,0,1));
  }
  for(int k=2;k<Poly.Num();++k){
   const double Area=FVector::CrossProduct(Poly[k-1]-Poly[0],Poly[k]-Poly[0]).Z;
   if(FMath::Abs(Area)<.05)continue;
   Tris.Add(Base);Tris.Add(Base+k-(Area<0));Tris.Add(Base+k-(Area>0));
  }
 };
 for(int j=0;j<LakeOutlineCount;++j)
 {
  auto At=[&](int i){auto& P=Border[i%LakeOutlineCount];return FVector(P.X*100.,P.Z*100.,Center.Z);};
  TArray<FVector> Poly={Center,At(j),At(j+1)};
  if(S.Age<0){Emit(Poly);continue;}
  for(int i=0;i<Segments && Poly.Num()>=3;++i){
   const FVector From=S.Hole+Rim(i),Edge=Rim(i+1)-Rim(i);
   auto Distance=[&](FVector P){return FVector::CrossProduct(Edge,P-From).Z;};
   TArray<FVector> Inner,Outer;
   FVector A=Poly.Last(); double D=Distance(A);
   for(FVector B:Poly){
    const double E=Distance(B);
    if((D<0)!=(E<0)){
     FVector Cross=A+(B-A)*(D/(D-E));
     Inner.Add(Cross);Outer.Add(Cross);
    }
    if(E<0)Outer.Add(B);else Inner.Add(B);
    A=B;D=E;
   }
   Emit(Outer);Poly=MoveTemp(Inner);
  }
 }
 Mesh->CreateMeshSection_LinearColor(0,V,Tris,N,UV,Colors,Tangents,true,false);
 // The lake material already renders the lower interface. Give the cut
 // a separate, non-blocking wall so a swimmer can still climb out.
 if(S.Age>=0){
  V.Reset();N.Reset();UV.Reset();Tris.Reset();Colors.Reset();Tangents.Reset();
  for(int k=0;k<Segments;++k){
   const FVector A=Rim(k),B=Rim(k+1),Down(0,0,-8.);
   const FVector Side=(B-A).GetSafeNormal();
   const FVector Normal=FVector::CrossProduct(FVector::UpVector,Side);
   const int Base=V.Num();
   for(const FVector& D:{A,B,A+Down,B+Down}){
    const FVector P=S.Hole+D;
    V.Add(P);N.Add(Normal);Tangents.Add(FProcMeshTangent(Side,false));
    UV.Add(FVector2D(P.X,P.Y+D.Z)/890.);
    Colors.Add(FLinearColor(1,1,.5f,1));
   }
   Tris.Append({Base,Base+2,Base+1,Base+1,Base+2,Base+3});
  }
  Mesh->CreateMeshSection_LinearColor(1,V,Tris,N,UV,Colors,Tangents,false,false);
  Mesh->SetMaterial(1,S.Material.Get());
 }else if(Mesh->GetNumSections()>1)Mesh->ClearMeshSection(1);
 Mesh->SetCollisionEnabled(S.Solid?ECollisionEnabled::QueryAndPhysics:ECollisionEnabled::NoCollision);
}
static void Clear(FSheet& S)
{
 for(auto C:S.Pieces)if(C.IsValid())C->DestroyComponent();
 S.Pieces.Reset();
}
static void Fracture(FSheet& S,AActor* Owner)
{
 Clear(S);
 // Voronoi fracture of the removed slab. Discard the crushed centre
 // and keep each surviving cell convex for a single Chaos hull.
 FRandomStream Random(GetTypeHash(S.Hole));
 const auto& Seeds=S.Seeds;
 for(int i=1;i<Seeds.Num();++i)
 {
  TArray<FVector> Points;
  for(int k=0;k<Segments;++k)Points.Add(Rim(k));
  for(int j=0;j<Seeds.Num() && Points.Num()>2;++j){
   if(j==i)continue;
   const FVector Axis=Seeds[j]-Seeds[i],Mid=(Seeds[i]+Seeds[j])*.5;
   TArray<FVector> Next;
   FVector A=Points.Last();
   double Da=FVector::DotProduct(A-Mid,Axis);
   for(FVector B:Points){
    double Db=FVector::DotProduct(B-Mid,Axis);
    if((Da<0)!=(Db<0))Next.Add(A+(B-A)*(Da/(Da-Db)));
    if(Db<0)Next.Add(B);
    A=B;Da=Db;
   }
   Points=MoveTemp(Next);
  }
  const int Count=Points.Num();
  if(Count<3)continue;
  FVector Mean=FVector::ZeroVector;
  for(auto Point:Points)Mean+=Point;
  Mean/=double(Count);
  if(Mean.Size()<24)continue;
  const FVector Radial=Mean.GetSafeNormal();
  const float Thickness=Random.FRandRange(6,12);
  const float Crush=1.f-FMath::SmoothStep(35.,160.,Mean.Size());
  const float Scale=Random.FRandRange(.91f,.993f)-Crush*Random.FRandRange(.18f,.5f);
  // Keep a conservative convex collision hull. Chip the visible edge separately.
  TArray<FVector> Border=MoveTemp(Points);
  for(int k=0;k<Count;++k){
   const FVector A=Border[k],B=Border[(k+1)%Count];
   Points.Add(A);
   const int Steps=FMath::Clamp(FMath::CeilToInt((A-B).Size()/12.),1,12);
   for(int j=1;j<Steps;++j){
    const FVector P=FMath::Lerp(A,B,double(j)/Steps);
    Points.Add(P+(Mean-P).GetSafeNormal()*Random.FRandRange(.15f,2.4f));
   }
  }
  const int Num=Points.Num();
  TArray<FVector2D> Tex;
  for(auto& Point:Points){
   Tex.Add(FVector2D(S.Hole.X+Point.X,S.Hole.Y+Point.Y)/890.);
   Point=(Point-Mean)*Scale+FVector(0,0,Thickness*.5);
  }
  for(int k=0;k<Num;++k){
   const FVector Under=Points[k]*Random.FRandRange(.91f,.985f)-FVector(0,0,Thickness);
   const FVector2D UV=Tex[k];Points.Add(Under);Tex.Add(UV);
  }
  auto* Piece=NewObject<UProceduralMeshComponent>(Owner);
  Piece->SetMobility(EComponentMobility::Movable);
  Piece->SetWorldLocation(S.Hole+Mean-FVector(0,0,Thickness*.5));
  Piece->bUseComplexAsSimpleCollision=false;
  Piece->bUseAsyncCooking=false;
  Piece->SetCollisionObjectType(ECC_PhysicsBody);
  Piece->SetCollisionResponseToAllChannels(ECR_Ignore);
  Piece->SetCollisionResponseToChannel(ECC_WorldStatic,ECR_Block);
  Piece->SetCollisionResponseToChannel(ECC_PhysicsBody,ECR_Block);
  Piece->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
  Piece->SetCanEverAffectNavigation(false);
  Piece->SetGenerateOverlapEvents(false);
  TArray<int32> Tri;
  TArray<FVector> Hull;
  for(const auto& P:Border){
   Hull.Add((P-Mean)*Scale+FVector(0,0,Thickness*.5));
   Hull.Add((P-Mean)*Scale-FVector(0,0,Thickness*.5));
  }
  TArray<FVector> Normals;Normals.Init(FVector::UpVector,2*Num);
  for(int k=Num;k<Num*2;++k)Normals[k]=-FVector::UpVector;
  TArray<FLinearColor> IceColors;
  IceColors.Init(FLinearColor(.42f,1.f,Thickness/16.f,1),Num*2);
  for(int Side=0;Side<2;++Side){
   Points.Add(FVector(0,0,(Side?-.5:.5)*Thickness));
   Tex.Add(FVector2D(S.Hole.X+Mean.X,S.Hole.Y+Mean.Y)/890.);
   Normals.Add(Side?-FVector::UpVector:FVector::UpVector);
   IceColors.Add(FLinearColor(.42f,1.f,Thickness/16.f,1));
  }
  for(int k=0;k<Num;++k){
   const int l=(k+1)%Num;
   Tri.Append({2*Num,l,k,2*Num+1,Num+k,Num+l});
   const int Base=Points.Num();
   const FVector Face=FVector::CrossProduct(Points[l]-Points[k],FVector::UpVector).GetSafeNormal();
   for(int j:{k,l,l+Num,k+Num}){
    FVector P=Points[j];FVector2D UV=Tex[j];
    Points.Add(P);Tex.Add(UV+FVector2D(0,P.Z/890.));Normals.Add(Face);
    IceColors.Add(FLinearColor(1,1,Thickness/16.f,1));
   }
   Tri.Append({Base,Base+1,Base+2,Base,Base+2,Base+3});
  }
  Piece->CreateMeshSection_LinearColor(0,Points,Tri,Normals,Tex,IceColors,{},false,false);
  Piece->AddCollisionConvexMesh(Hull);
  Piece->SetMaterial(0,S.Material.Get());
  Piece->RegisterComponent();
  Piece->SetSimulatePhysics(true);
  // Integrate net buoyancy rather than assuming a project gravity of 980.
  Piece->SetEnableGravity(false);
  Piece->SetMassOverrideInKg(NAME_None,FMath::Clamp(Thickness*Scale*Scale*FMath::Square((Border[0]-Mean).Size())*.002f,1.,105.),true);
  Piece->SetAngularDamping(2.6f);
  Piece->SetLinearDamping(1.15f);
  Piece->AddImpulse(Radial*(18.+Crush*105.)+FVector(Random.FRandRange(-35.f,35.f),Random.FRandRange(-35.f,35.f),Random.FRandRange(-55.f,46.f)-Crush*135.),NAME_None,true);
  Piece->SetPhysicsAngularVelocityInDegrees(FVector::CrossProduct(Radial,FVector::UpVector)*(Random.FRandRange(-85.f,85.f)+Crush*240.)+FVector(0,0,Random.FRandRange(-69.f,69.f)));
  S.Pieces.Add(Piece);
 }
 UE_LOG(LogThreeBody,Log,TEXT("[Shelf] Chaos pieces=%d sim=%d"),S.Pieces.Num(),!S.Pieces.IsEmpty() && S.Pieces[0]->IsSimulatingPhysics());
}
static void Tick(AThreeBodyCharacter* Hero,AActor* Director,float Dt,int Sky)
{
 auto& V=View();
 if(V.Director.Get()!=Director){V=FView();V.Director=Director;}
 auto* Move=Hero->GetCharacterMovement();
 const FVector Feet=Hero->GetFeetLocation();
 for(int i=0;i<2;++i)
 {
  auto& S=V.Lakes[i];
  const auto& L=i?SoakWater:HotWater;
  auto* Mesh=S.Skin.Get();
  if(!Mesh){
   auto* M=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ShelfIce"));
   if(!M)continue;
   Mesh=NewObject<UProceduralMeshComponent>(Director);
   Mesh->SetCollisionObjectType(ECC_WorldStatic);
   Mesh->SetCollisionResponseToAllChannels(ECR_Ignore);
   Mesh->SetCollisionResponseToChannel(ECC_Pawn,ECR_Block);
   Mesh->SetCollisionResponseToChannel(ECC_PhysicsBody,ECR_Block);
   Mesh->SetCollisionResponseToChannel(ECC_Visibility,ECR_Block);
   Mesh->SetCanEverAffectNavigation(false);Mesh->SetCastShadow(false);
   Mesh->bUseAsyncCooking=false;Mesh->bUseComplexAsSimpleCollision=true;
   Mesh->RegisterComponent();
   S.Skin=Mesh;S.Material=Mesh->CreateDynamicMaterialInstance(0,M);
   // Upload the very same sites used by the Chaos cutter, in metres.
   FRandomStream Sites(15991+i*773);
   S.Seeds.Add(FVector::ZeroVector);
   for(int k=0;k<30;++k){
    const float A=2.399963f*k+Sites.FRandRange(-.49f,.49f);
    const float R=19.f+198.f*FMath::Pow((k+1)/30.f,1.32f)+Sites.FRandRange(-7.f,7.f);
    const FVector Site(FMath::Cos(A)*R,FMath::Sin(A)*R,0);
    S.Seeds.Add(Site);
    S.Material->SetVectorParameterValue(FName(*FString::Printf(TEXT("Site%d"),k)),FLinearColor(Site.X*.01,Site.Y*.01,0,1));
   }
   Rebuild(S,i);Mesh->SetVisibility(false);
  }
  if(S.Ice<=0 && Sky!=int(EThreeBodySky::Night) && S.Age<0)continue;
  const float Level=L.Y*100;
  const bool Near=ThreeBody::LakeQ(L,Feet.X*.01,Feet.Y*.01)<1.12f && !Hero->IsFlying();
  const float Depth=Level-ThreeBodyLand::RenderedGroundCm(Feet);
  auto Q=MakeShared<FJsonObject>();
  Q->SetStringField(TEXT("mode"),TEXT("sheet"));
  Q->SetNumberField(TEXT("ice"),S.Ice);Q->SetNumberField(TEXT("sky"),Sky);
  Q->SetNumberField(TEXT("age"),S.Age);Q->SetNumberField(TEXT("dt"),Dt);
  Q->SetNumberField(TEXT("feet"),Feet.Z-Level);Q->SetNumberField(TEXT("depth"),Depth);
  Q->SetNumberField(TEXT("distance"),FVector::Dist2D(S.Hole,Feet));
  Q->SetNumberField(TEXT("peak"),S.Peak);Q->SetNumberField(TEXT("impact"),S.Impact);Q->SetNumberField(TEXT("stress"),S.Stress);
  Q->SetBoolField(TEXT("moving"),Move->Velocity.Size2D()>10 || !Hero->GetLastMovementInputVector().IsNearlyZero());
  Q->SetBoolField(TEXT("solid"),S.Solid);Q->SetBoolField(TEXT("near"),Near);
  float Out[7];
  if(!ThreeBodyRuleQuery::Read(TEXT("water"),Q,Out))continue;
  S.Peak=Near && Move->IsFalling()? FMath::Max(S.Peak,float(Feet.Z-Level)):0.f;
  S.Impact=Near && Move->IsFalling()?FMath::Max(0.f,float(-Move->Velocity.Z)):0;
  const bool Prev=S.Solid,HadHole=S.Age>=0;
  S.Ice=Out[0];S.Solid=Out[1]>0;S.Age=Out[2];S.Stress=Out[3];
  if(!S.Solid){S.Load=0;S.LastLoad=0;}
  if(S.Stress>0 && (S.Load<=0 || FVector::DistSquared2D(Feet,S.Stamp)>FMath::Square(52.))){
   S.LastStamp=S.Stamp;S.LastLoad=S.Load;S.Stamp=Feet;S.Load=0;
  }
  S.LastLoad=FMath::Max(0.f,S.LastLoad-Dt*.12f);
  S.Load=S.Stress>0?FMath::Max(S.Load,S.Stress):FMath::Max(0.f,S.Load-Dt*.075f);
  if(Out[4]>0){
   const bool Anchored=Out[5]>0 && S.Load>0 && FVector::DistSquared2D(Feet,S.Stamp)<FMath::Square(52.);
   S.Hole=FVector(Anchored?S.Stamp.X:Feet.X,Anchored?S.Stamp.Y:Feet.Y,Level+7);
   S.Load=0;S.LastLoad=0;
  }
  if(auto* Mat=S.Material.Get()){
   Mat->SetScalarParameterValue(TEXT("Progress"),S.Ice);
   Mat->SetVectorParameterValue(TEXT("Stamp"),FLinearColor(S.Stamp.X*.01,S.Stamp.Y*.01,S.Load,1));
   Mat->SetVectorParameterValue(TEXT("Previous"),FLinearColor(S.LastStamp.X*.01,S.LastStamp.Y*.01,S.LastLoad,1));
   Mat->SetScalarParameterValue(TEXT("ImpactX"),Feet.X*.01);
   Mat->SetScalarParameterValue(TEXT("ImpactY"),Feet.Y*.01);
   Mat->SetVectorParameterValue(TEXT("Cut"),FLinearColor(S.Hole.X*.01,S.Hole.Y*.01,S.Age>=0?1.f:0.f,1));
   Mat->SetScalarParameterValue(TEXT("Contact"),Near && S.Solid?1.f-FMath::SmoothStep(6.,65.,FMath::Abs(Feet.Z-Level-7.)):0.f);
  }
  if(Mesh->IsVisible()!=(S.Ice>0))Mesh->SetVisibility(S.Ice>0);
  if(Out[4]>0 || HadHole!=(S.Age>=0)){
   Clear(S);Rebuild(S,i);
   if(Out[5]>0){
    Fracture(S,Director);
    Move->SetMovementMode(MOVE_Falling);
   }
  }
  if(Prev!=S.Solid || Out[4]>0 || HadHole!=(S.Age>=0)){
   Mesh->SetCollisionEnabled(S.Solid?ECollisionEnabled::QueryAndPhysics:ECollisionEnabled::NoCollision);
   UE_LOG(LogThreeBody,Log,TEXT("[Shelf] lake=%d solid=%d hole=%d impact=%d thickness=%.2f"),i,S.Solid,S.Age>=0,Out[5]>0,S.Ice);
  }
  if(Out[6]>0){
   const float Half=Hero->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
   Hero->AddActorWorldOffset(FVector(0,0,FMath::Clamp(Level+13.+Half-Hero->GetActorLocation().Z,0.,double(Dt*640))),true);
  }
  for(auto Weak:S.Pieces)if(auto* Piece=Weak.Get()){
   const auto P=Piece->GetComponentLocation();
   if(FVector::DistSquared2D(P,S.Hole)>FMath::Square(480.) || P.Z<Level-160){Piece->DestroyComponent();continue;}
   const double Bob=1.6*FMath::Sin(Hero->GetWorld()->GetTimeSeconds()*3.9+P.X*.048+P.Y*.019);
   const double Z=FMath::Clamp((Level+1.5+Bob-P.Z)*58.-Piece->GetPhysicsLinearVelocity().Z*6.5,-980.,1600.);
   Piece->AddForce(FVector(0,0,Z),NAME_None,true);
   const FVector Up=Piece->GetUpVector();
   Piece->AddTorqueInRadians(FVector::CrossProduct(Up,FVector::UpVector)*(Up.Z<0?-11.:11.),NAME_None,true);
  }
 }
}
static bool Supported(FVector Ground)
{
 auto& V=View();
 if(!V.Director.IsValid())return false;
 const auto& L=Ground.X<21000?HotWater:SoakWater;
 const auto& S=V.Lakes[Ground.X<21000?0:1];
 if(!S.Solid || ThreeBody::LakeQ(L,Ground.X*.01,Ground.Y*.01)>=1.10f || Ground.Z>=L.Y*100+8)return false;
 if(S.Age<0)return true;
 for(int i=0;i<Segments;++i){
  const FVector A=Rim(i);
  if(FVector::CrossProduct(Rim(i+1)-A,Ground-S.Hole-A).Z<0)return true;
 }
 return false;
}
}
float ThreeBodyFrozenSurface(const FVector& Ground)
{
 return ThreeBodyLakeIce::Supported(Ground)?(Ground.X<21000?ThreeBodyWorldData::HotWater.Y:ThreeBodyWorldData::SoakWater.Y)*100+7:Ground.Z;
}
