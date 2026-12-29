#pragma once
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "ThreeBodyLandscape.h"

// Route-space dressing, in exported metres. Use the original terrain for gameplay,
// authored scans for silhouettes, and a cluster tree per mesh for rendering.
namespace ThreeBodyRouteArt
{
using namespace ThreeBodyWorldData;
enum EArt { Wall, Shelf, Chip, Shale, Ice, Tuft, Reed, Log, Anchor, Rope, Box, Crag, Buttress, Scree, Plate, Mesa, Count };
inline UStaticMesh* Asset(int32 K)
{
	const TCHAR* Paths[Count]={
		TEXT("/Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/SM_ubhubhyda_Smart_N1"),
		TEXT("/Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/SM_Cracked_Nordic_Beach_Cliff_ulypfbkqa_01_N1"),
		TEXT("/Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/SM_Nordic_Beach_Rock_vgjicivmw_01_N1"),
		TEXT("/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1"),
		// Free-standing gorge ice needs a sealed scan, not a one-sided cliff sheet.
		TEXT("/Game/MS/3D/Beach_Boulder_uisjbbis/SM_Beach_Boulder_uisjbbis_01_N1"),
		TEXT("/Game/Chaoge/OpeningArt/Meshes/SM_OpeningArt_GrassA"),
		TEXT("/Game/Chaoge/OpeningArt/Meshes/SM_OpeningArt_GrassC"),
		TEXT("/Game/Chaoge/OpeningArt/Meshes/SM_OpeningArt_BranchA"),
		TEXT("/Game/Chaoge/PendulumArt/Meshes/SM_Pendulum_RopeAnchor"),
		TEXT("/Game/Chaoge/PendulumArt/Meshes/SM_PullRope_Long"),
		TEXT("/Game/Chaoge/OpeningArt/Meshes/SM_OpeningArt_CrateShell"),
		TEXT("/Game/MS/3D/Beach_Boulder_uisjbbis/SM_Beach_Boulder_uisjbbis_01_N1"),
		TEXT("/Game/MS/3D/Beach_Boulder_ukopeess/SM_Beach_Boulder_ukopeess_01_N1"),
		TEXT("/Game/MS/3D/Icelandic_Rock_Assembly_tdbmcflda/SM_Icelandic_Rock_Assembly_tdbmcflda_N1"),
		TEXT("/Game/MS/3D/Icelandic_Rock_Plates_skxfS/SM_Icelandic_Rock_Plates_skxfS_N1"),
		TEXT("/Game/MS/3D/Desert_Western_Cliff_Sheer_Xl_04_xgknben/Smart/SM_Desert_Western_Cliff_Sheer_Xl_04_xgknben_RM1_N1")
	};
	return LoadObject<UStaticMesh>(nullptr,Paths[K]);
}

inline double Ground(double X,double Y)
{
	return ThreeBodyLand::RenderedGroundCm(FVector(X*100,Y*100,0))*.01;
}

inline double Clear(const FVector2D& P)
{
	double Best=1.e10;
	for (const auto& Route:Routes)
		for (int32 J=1;J<Route.NumPoints;++J)
		{
			auto& A=ThreeBodyPalaceLayout::Point(Route.FirstPoint+J-1);
			auto& B=ThreeBodyPalaceLayout::Point(Route.FirstPoint+J);
			const FVector2D V(B.X-A.X,B.Z-A.Z), Q=P-FVector2D(A.X,A.Z);
			Best=FMath::Min(Best,(Q-V*FMath::Clamp((Q|V)/FMath::Max(.001,V.SizeSquared()),0.,1.)).SizeSquared());
		}
	return FMath::Sqrt(Best);
}

inline void Populate(AThreeBodyWorldDirector* Owner,USceneComponent* Root)
{
	TArray<FTransform> Items[Count];
	UStaticMesh* Mesh[Count];
	for(int K=0;K<Count;++K) Mesh[K]=Asset(K);
	FRandomStream Rand(137041);
	auto R=[&](double A,double B)->double{return A+(B-A)*Rand.FRand();};
	// Author by centre and dimensions rather than assuming a shared FBX pivot.
	auto Place=[&](int K,FVector P,FVector Size,double Yaw=0.,double Pitch=0.,double Roll=0.)
	{
		if (!Mesh[K]) return;
		if ((K==Tuft || K==Reed) && ThreeBodyYanyunArt::PlainDistance(P.X,P.Y)<86.) return;
		const FVector2D Local(P.X-661.5,P.Y+151.9);
		const double Across=Local.X*.9683+Local.Y*.25, Depth=Local.X*.25-Local.Y*.9683;
		if(Depth>-8 && Depth<130 && FMath::Abs(Across)<66) return;
		// Keep the shade shelter's approach, sightline and two standing spots clear.
		if ((K==Ice || K==Crag || K==Buttress) &&
			FVector2D(P.X+295.,P.Y-156.).Size() < 8.+.5*Size.GetMax()) return;
		if(K==Crag || K==Buttress || K==Plate || K==Ice || K==Shelf)
		{
			const double Radius=.5*FMath::Sqrt(Size.X*Size.X+Size.Y*Size.Y);
			if(Clear(FVector2D(P.X,P.Y))<Radius+2.3) return;
		}
		const auto Bounds=Mesh[K]->GetBounds();
		const FVector Scale=Size*50./Bounds.BoxExtent;
		const FQuat Q=FRotator(Pitch,Yaw,Roll).Quaternion();
		Items[K].Emplace(Q,P*100.-Q.RotateVector(Scale*Bounds.Origin),Scale);
	};
	auto Scatter=[&](FVector2D XY,double Width,int N,bool Dry)
	{
		for(int J=0;J<N;++J)
		{
			const double D=R(0.,Width),Angle=R(0.,6.2831853);
			const double X=XY.X+D*FMath::Cos(Angle),Y=XY.Y+D*FMath::Sin(Angle);
			const double G=Ground(X,Y);
			const double L=R(.08,.38)*(1.5-D/Width);
			if (Dry && J%4==0)
				Place(J%8 ? Tuft : Reed,{X,Y,G+.38*L},{L*.8,L*.8,L*1.25},R(0,360),R(-12,12));
			else
				Place(J%2 ? Chip : Shale,{X,Y,G+.025*L},{L,L*R(.58,.94),L*R(.32,.64)},R(0,360),R(-16,16),R(-10,10));
		}
	};
	auto RouteRequest=MakeShared<FJsonObject>();
	RouteRequest->SetStringField(TEXT("mode"),TEXT("waystones"));
	float Stops[6];
	if (ThreeBodyRuleQuery::Read(TEXT("sceneRuntime"),RouteRequest,Stops))
	{
		for (int J=0;J<3;++J)
		{
			const double X=Stops[J*2], Y=Stops[J*2+1];
			const double Size=5.6+J*.45;
			Place(J==1?Buttress:Crag,{X+2.1,Y-5.5,Ground(X+2.1,Y-5.5)+Size*.34},
				{Size*1.23,Size*.82,Size*1.33},18.+J*12.,-8.);
			const double Base=Ground(X,Y-2.1);
			Place(Shale,{X,Y-2.1,Base+.14},{1.29,1.06,.58},24.+J*19.);
			Place(Chip,{X+.06,Y-2.1,Base+.48},{.88,.71,.37},51.);
			Place(Shale,{X-.02,Y-2.1,Base+.74},{.54,.42,.36},116.);
		}
	}
	// Scan-based cairns share the small rock instance batches.
	FRandomStream CairnRng(0xCA1A5u);
	for (int32 RouteIdx : { 0, 2, 3 })
	{
		const FRouteDef& Rt = Routes[RouteIdx];
		const int32 End = (RouteIdx == 0) ? FMath::Min(24, Rt.NumPoints) : Rt.NumPoints;
		for (int32 J = 1; J < End; ++J)
		{
			const FColoredPoint& Prev = ThreeBodyPalaceLayout::Point(Rt.FirstPoint + FMath::Max(0, J - 1));
			const FColoredPoint& Cur = ThreeBodyPalaceLayout::Point(Rt.FirstPoint + J);
			const FColoredPoint& Next = ThreeBodyPalaceLayout::Point(Rt.FirstPoint + FMath::Min(Rt.NumPoints - 1, J + 1));
			float Tx = Next.X - Prev.X, Tz = Next.Z - Prev.Z;
			const float TL = FMath::Sqrt(Tx * Tx + Tz * Tz);
			if (TL < 0.01f) continue;
			Tx /= TL; Tz /= TL;
			const float S = (J % 2 ? 1.0f : -1.0f) * 2.4f;
			const float Px = Cur.X - Tz * S, Pz = Cur.Z + Tx * S;
			const float Gy = ThreeBody::TerrainHeightM(Px, Pz);
			if (ThreeBody::LakeQMin(Px, Pz) < 1.22f && Gy < HotWater.Y + 0.3f) continue;
			if (ThreeBody::IsDeepWater(Px, Pz, Gy)) continue;
			const float Scale = CairnRng.FRandRange(0.92f, 1.08f);
			const float YawRad = CairnRng.FRandRange(0.0f, 2.0f * PI);
			const double Base = Ground(Px,Pz);
			const double Angle = FMath::RadiansToDegrees(YawRad);
			auto Stack = [&](int Kind, double X, double Y, double Z, FVector Dimensions, double Twist)
			{
				const FVector Offset = FRotator(0,Angle,0).RotateVector(FVector(X,Y,Z)*Scale);
				Place(Kind,FVector(Px,Pz,Base)+Offset,Dimensions*Scale,Angle+Twist,CairnRng.FRandRange(-6.f,6.f));
			};
			Stack(Shale,0,0,.085,{.88,.64,.35},0);
			Stack(Chip,.035,-.013,.306,{.64,.49,.25},CairnRng.FRandRange(20.f,85.f));
			Stack(Shale,-.035,.025,.482,{.38,.31,.21},CairnRng.FRandRange(80.f,140.f));
			Stack(Chip,.43,.15,.045,{.27,.23,.18},62);
		}
	}
	// 缓坡脚低矮岩块：只在缓坡/台地边缘贴地散落小尺度岩块；陡坡与山体表面不再镶嵌大石。
	for(int J=0;J<900;++J)
	{
		const double X=R(-755,750),Y=R(-372,372);
		const double G=Ground(X,Y);
		const double Dx=Ground(X+6,Y)-Ground(X-6,Y), Dy=Ground(X,Y+6)-Ground(X,Y-6);
		const double Rise=FMath::Sqrt(Dx*Dx+Dy*Dy);
		if(Rise<2.2 || Rise>4.6 || (X>373 && Y<46 && Y>-166 && X<617) ||
			FVector2D(X-676,Y+208).Size()<74 || Clear({X,Y})<27) continue;
		const double Face=FMath::RadiansToDegrees(FMath::Atan2(Dy,Dx))+90.;
		const double L=R(2.0,4.0),H=R(.32,.82);
		Place((J%3==0) ? Plate:Crag,{X,Y,G+.02},{L*1.25,R(1.5,2.8),H},Face+R(-16,16),R(-8,8),R(-12,12));
	}
	for(const auto& B:Boulders)
	{
		const double X=B.X,Y=B.Z, Radius=B.Radius, G=Ground(X,Y);
		const double Heading=FMath::RadiansToDegrees(B.Rot);
		if(Clear({X,Y})<FMath::Max(2.8,Radius*1.4)) continue;
		// 陡坡不放大孤石，避免看起来像人为镶嵌在山体表面。
		const double Dx=Ground(X+6,Y)-Ground(X-6,Y), Dy=Ground(X,Y+6)-Ground(X,Y-6);
		if(FMath::Sqrt(Dx*Dx+Dy*Dy)>4.5) continue;
		if(B.bRift)
			Place(Buttress,{X,Y,G+.08*B.Height},{Radius*2.4,Radius*1.5,B.Height*1.75},Heading,R(-14,14),R(-14,14));
		else
			Place(Rand.FRand()<.45f ? Crag : Buttress,{X,Y,G+.10*B.Height},{Radius*2,Radius*1.52,B.Height*1.25},Heading,R(-15,15),R(-15,15));
		Scatter({X,Y},Radius*1.9,7,!B.bRift);
	}
	for(int K=0;K<NumRoutes;++K)
	{
		const auto& Path=Routes[K];
		for(int I=1;I<Path.NumPoints;++I)
		{
			const auto& A=ThreeBodyPalaceLayout::Point(Path.FirstPoint+I-1);
			const auto& B=ThreeBodyPalaceLayout::Point(Path.FirstPoint+I);
			const FVector2D V(B.X-A.X,B.Z-A.Z),Dir=V.GetSafeNormal(),Side(-Dir.Y,Dir.X);
			const double Yaw=FMath::RadiansToDegrees(FMath::Atan2(Dir.Y,Dir.X));
			for(double S=R(1,6);S<V.Size();S+=R(5,13))
			{
				const FVector2D P=FVector2D(A.X,A.Z)+Dir*S;
				const double Sign=Rand.FRand()<.5f ? -1. : 1.;
				if(K==0 && S>5 && R(0,1)<.64)
					Place(Scree,{P.X,P.Y,Ground(P.X,P.Y)-.043},{R(.9,2.4),R(.6,1.7),.16},Yaw+R(-22,22));
				Scatter(P+Side*(Sign*R(2.4,5.9)),R(.7,2.3),Rand.RandRange(6,15),K!=1);
				if(P.X>390 && P.Y<0 && P.Y>-160)continue;
				const bool Gorge=(K==1 || (K==0 && P.X>-270 && P.X<-73));
				if(!Gorge && R(0,1)>.12)continue;
				const FVector2D Q=P+Side*(Sign*R(Gorge?7.:12.,Gorge?11.:24.));
				const double H=Gorge ? R(2.6,6.2) : R(.8,2.6);
				if(Clear(Q)<7.6 || (Q.X>507 && Q.Y<-228))continue;
				const double Z=Ground(Q.X,Q.Y);
				if((ThreeBody::LakeQ(HotWater,Q.X,Q.Y)<1.3 && Z<HotWater.Y+1)||
					(ThreeBody::LakeQ(SoakWater,Q.X,Q.Y)<1.3 && Z<SoakWater.Y+1))continue;
				// 陡坡面不放路旁大石，避免像人为镶嵌在山体上。
				const double Qdx=Ground(Q.X+4.,Q.Y)-Ground(Q.X-4.,Q.Y), Qdy=Ground(Q.X,Q.Y+4.)-Ground(Q.X,Q.Y-4.);
				if(FMath::Sqrt(Qdx*Qdx+Qdy*Qdy)>5.5) continue;
				Place(K==1 && R(0,1)<.43 ? Ice:(I%2 ? Buttress:Crag),{Q.X,Q.Y,Z+.05*H},{R(5.2,9.2),R(2.6,4.4),H},Yaw+(Sign<0?180:0)+R(-12,12),R(-8,8),R(-12,12));
			}
		}
	}
	// Discontinuous talus above the two high-water marks. Leave access to the shelves.
	for (const auto* Lake:{&HotWater,&SoakWater})
		for(int J=0;J<108;++J)
		{
			const double A=R(0,2*PI),D=R(.97,1.38);
			const double X=Lake->X+D*Lake->Rx*FMath::Cos(A),Y=Lake->Z+D*Lake->Rz*FMath::Sin(A);
			const double G=Ground(X,Y);
			if(G<Lake->Y-.25 || Clear({X,Y})<4. || (X>19 && X<49 && Y>-39))continue;
			Place(Plate,{X,Y,G-.16},{R(1,3),R(2,5),R(.55,1.85)},FMath::RadiansToDegrees(A)+R(-19,19),R(-15,15),R(-13,13));
			Scatter({X,Y},2.8,7,true);
		}
	// Low route driftwood, high traverse rope stations, survey terrace and warehouse.
	for(const FVector2D& Q:{FVector2D(-262,75),FVector2D(-166,13),FVector2D(-155,114),
		FVector2D(-158,103),FVector2D(94,-182),FVector2D(613,4),FVector2D(515,-269)})
	{
		Place(Anchor,{Q.X,Q.Y,Ground(Q.X,Q.Y)+.57},{.58,.41,1.4},R(-30,35));
		Scatter(Q,1.4,12,true);
	}
	for(int J=0;J<7;++J)
	{
		double X=-115+R(-.6,.6),Y=145+R(-.3,.3);
		Place(Log,{X,Y,Ground(X,Y)+.17},{1.25,.23,.48},R(-40,50),0,80);
	}
	for(int J=0;J<20;++J)
	{
		const double A=2.*PI*J/20.;
		const double X=224+11.5*FMath::Cos(A),Y=-110+11.5*FMath::Sin(A);
		if(Clear({X,Y})>2.8)
			Place(Shelf,{X,Y,Ground(X,Y)+.03},{2.1,3.9,R(.8,1.6)},FMath::RadiansToDegrees(A),R(-8,8),R(-9,9));
	}
	for(int J=0;J<13;++J)
	{
		const double X=523.8-R(0,1.6),Y=-272+(J%2 ? -1:1)*(5.+J*.64);
		Place(Box,{X,Y,Ground(X,Y)+.56},{.82,1.32,1.2},R(-12,12));
	}
	// The rift's walking floor is inset well below its banks. Long faces back
	// into the rock, with a lower overlapping talus shelf hiding scan edges.
	for(int J=1;J<7;++J)
	{
		const FVector2D Start(RiftLine[J-1].X,RiftLine[J-1].Z);
		const FVector2D V=FVector2D(RiftLine[J].X,RiftLine[J].Z)-Start;
		const FVector2D Dir=V.GetSafeNormal(), Side(-Dir.Y,Dir.X);
		const double Yaw=FMath::RadiansToDegrees(FMath::Atan2(Dir.Y,Dir.X));
		for(int Sign : {-1,1})
			for(double T=2.;T<V.Size();T+=R(6,10))
			{
				const auto Q=Start+Dir*T+Side*(Sign*R(8,11));
				if(Clear(Q)<9 || (Q.X<-278 && Q.Y>138)) continue;
				const double G=Ground(Q.X,Q.Y);
				Place(Buttress,{Q.X,Q.Y,G-.5},{R(9,14),R(6,10),R(9,17)},Yaw+R(-12,12),R(-11,11));
				if(Sign>0) Place(Ice,{Q.X,Q.Y-3.,G-.7},{R(5,9),3.6,R(6,10)},Yaw+180);
			}
	}
	// A strung crossing between the two existing traversal triggers. Follow
	// the actual terrain profile, keeping the rungs below the character's feet.
	const FVector2D Foot(-154,114),Top(-157,103),Span=Top-Foot;
	const FVector2D Cross=FVector2D(-Span.Y,Span.X).GetSafeNormal();
	auto Point=[&](double A,double Offset)
	{
		const auto XY=Foot+Span*A+Cross*Offset;
		return FVector(XY.X,XY.Y,Ground(XY.X,XY.Y)+.16);
	};
	auto Cord=[&](FVector A,FVector B,double Width)
	{
		Place(Rope,(A+B)*.5,{Width,Width,(B-A).Size()+.03},(B-A).Rotation().Yaw,(B-A).Rotation().Pitch-90.);
	};
	for(int I=0;I<32;++I)
	{
		for(double Sign:{-.44,.44}) Cord(Point(I/32.,Sign),Point((I+1)/32.,Sign),.075);
		Cord(Point(I/32.,-.46),Point(I/32.,.46),.11);
	}
	// Eroded escarpments frame the closed map edges, beyond all climbable paths.
	for(int J=0;J<26;++J)
	{
		const double X=-748.+(J%13)*124.,Y=(J<13 ? -1:1)*R(367,394);
		const double G=Ground(X,FMath::Clamp(Y,-380.,380.));
		Place(Mesa,{X,Y,G-18},{R(151,218),R(31,57),R(72,142)},(J<13 ? 0.:180.)+R(-9,9),R(-9,9));
	}
	// C 缩影岩岩脚半埋碎石：只在岩体前缘与两侧压实接触，避开两处阴影站位连线与中心通道。
	{
		const FVector2D CStones[15] = {
			{-304.8,162.6},{-302.2,163.8},{-299.4,164.2},{-296.4,163.4},{-293.6,162.6},
			{-290.8,160.6},{-288.4,158.4},{-306.2,159.6},{-306.6,156.8},{-287.6,155.4},
			{-301.4,165.4},{-295.2,165.2},{-292.0,164.2},{-308.2,161.8},{-305.2,151.2}
		};
		FRandomStream CFootRng(0xC0F7u);
		for (int32 J = 0; J < 15; ++J)
		{
			const double X = CStones[J].X + CFootRng.FRandRange(-0.35, 0.35);
			const double Y = CStones[J].Y + CFootRng.FRandRange(-0.30, 0.30);
			const double G = Ground(X, Y);
			const double Sz = CFootRng.FRandRange(0.28, 0.72) * (J < 5 ? 1.15 : 1.0);
			Place(J % 3 == 0 ? Scree : (J % 2 ? Shale : Chip), {X, Y, G + Sz * 0.16},
				{Sz * 1.25, Sz * CFootRng.FRandRange(0.62, 0.92), Sz * CFootRng.FRandRange(0.35, 0.52)},
				CFootRng.FRandRange(0, 360), CFootRng.FRandRange(-9, 9), CFootRng.FRandRange(-12, 12));
		}
	}
	// D 营地前缘分岔：断裂岩片与坡脚堆积沿来路两侧成簇，交代上层/下层汇入方向，中线保持通畅。
	{
		FRandomStream ForkRng(0xF0C5u);
		// 放在取景机位前方的路线两侧（均已留出 >3.3m 路线净空）：左侧/右侧断裂岩片 + 两块半埋断块。
		const FVector2D Slabs[6] = {
			{-58.8,39.2},{-55.2,35.8},{-54.0,40.2},{-71.0,34.5},{-65.6,34.2},{-68.8,32.8}
		};
		for (int32 J = 0; J < 6; ++J)
		{
			const double X = Slabs[J].X + ForkRng.FRandRange(-0.25, 0.25);
			const double Y = Slabs[J].Y + ForkRng.FRandRange(-0.25, 0.25);
			const double G = Ground(X, Y);
			if (J < 4)
			{
				const double Sz = (J == 0) ? 3.0 : (J == 1) ? 2.5 : (J == 2) ? 2.8 : 2.2;
				const FVector Size(Sz, Sz * ForkRng.FRandRange(0.68, 0.80), ForkRng.FRandRange(0.46, 0.66));
				Place(Plate, {X, Y, G + Size.Z * 0.02}, Size, ForkRng.FRandRange(0, 360), ForkRng.FRandRange(-8, 8), ForkRng.FRandRange(-11, 11));
			}
			else
			{
				const double Sz = (J == 4) ? 1.5 : 1.3;
				const FVector Size(Sz, Sz * ForkRng.FRandRange(0.76, 0.90), Sz * ForkRng.FRandRange(0.62, 0.80));
				Place(Crag, {X, Y, G + Size.Z * 0.06}, Size, ForkRng.FRandRange(0, 360), ForkRng.FRandRange(-7, 7), ForkRng.FRandRange(-9, 9));
			}
		}
		const FVector2D Talus[4] = { {-58.5,42.0}, {-59.0,35.0}, {-64.0,31.5}, {-54.0,37.5} };
		for (const FVector2D& TalusPoint : Talus)
		{
			for (int32 K = 0; K < 6; ++K)
			{
				const double Ang = ForkRng.FRandRange(0.0, 6.2831853);
				const double Rad = ForkRng.FRandRange(0.9, 2.5);
				const double X = TalusPoint.X + FMath::Cos(Ang) * Rad, Y = TalusPoint.Y + FMath::Sin(Ang) * Rad;
				if (Clear({X, Y}) < 2.2 || FVector2D(X + 70.0, Y - 40.0).Size() < 4.2) continue;
				const double G = Ground(X, Y);
				const double Sz = ForkRng.FRandRange(0.24, 0.68);
				Place(K % 2 ? Shale : Chip, {X, Y, G + Sz * 0.18},
					{Sz * 1.25, Sz * ForkRng.FRandRange(0.65, 0.95), Sz * ForkRng.FRandRange(0.34, 0.52)},
					ForkRng.FRandRange(0, 360), ForkRng.FRandRange(-12, 12), ForkRng.FRandRange(-14, 14));
			}
		}
	}
	// 避热湖北岸浅湾：按真实地形/水位布置 6 处局部卵石簇（每簇 5~7 颗），并补少量半埋岸石。
	// 只在水线附近成簇、不等距，避开浅滩任务点与主通道，避免俯视时连成一条暗带。
	{
		FRandomStream ShoreRng(0x5A07u);
		const FVector2D PebbleClusters[6] = {
			{20.5,-25.0},{27.0,-24.5},{34.0,-23.6},{40.5,-22.0},{42.0,-19.8},{37.0,-17.2}
		};
		int32 Pebbles = 0;
		for (int32 C = 0; C < 6 && Pebbles < 52; ++C)
		{
			const int32 Want = 5 + (C % 3);
			for (int32 K = 0; K < Want; ++K)
			{
				const float Ang = ShoreRng.FRandRange(0.0f, 6.2831853f);
				const float Rad = FMath::Sqrt(ShoreRng.FRandRange(0.0f, 1.0f)) * 1.30f;
				const double X = PebbleClusters[C].X + FMath::Cos(Ang) * Rad;
				const double Y = PebbleClusters[C].Y + FMath::Sin(Ang) * Rad * 0.85;
				if (Clear({X, Y}) < 1.8 || FVector2D(X - 32.0, Y + 23.0).Size() < 2.9) continue;
				const double G = Ground(X, Y);
				const double Above = G - HotWater.Y;
				if (Above < -0.20 || Above > 0.36) continue;
				const double Sz = ShoreRng.FRandRange(0.16, 0.42) * (Above < 0.06 ? 0.84 : 1.0);
				Place(Pebbles % 5 == 0 ? Scree : (ShoreRng.FRand() < 0.55 ? Shale : Chip),
					{X, Y, G + Sz * 0.12}, {Sz * 1.30, Sz * ShoreRng.FRandRange(0.64, 0.94), Sz * ShoreRng.FRandRange(0.32, 0.50)},
					ShoreRng.FRandRange(0, 360), ShoreRng.FRandRange(-11, 11), ShoreRng.FRandRange(-14, 14));
				++Pebbles;
			}
		}
		int32 ShoreBlocks = 0;
		double LastBlockX = -999.0, LastBlockY = -999.0;
		for (int32 Iy = 0; Iy < 24 && ShoreBlocks < 4; ++Iy)
		{
			for (int32 Ix = 0; Ix < 40 && ShoreBlocks < 4; ++Ix)
			{
				const double X = 10.0 + Ix * 1.25, Y = -32.0 + Iy * 0.95;
				const double G = Ground(X, Y);
				const double Above = G - HotWater.Y;
				if (Above < 0.06 || Above > 0.30) continue;
				if (Clear({X, Y}) < 4.4 || FVector2D(X - 32.0, Y + 23.0).Size() < 4.6) continue;
				if (FVector2D(X - LastBlockX, Y - LastBlockY).Size() < 7.0) continue;
				if (ShoreRng.FRand() > 0.16) continue;
				const double Sz = ShoreRng.FRandRange(0.68, 1.12);
				Place(Crag, {X, Y, G + Sz * 0.08}, {Sz * 1.18, Sz * 0.92, Sz * 0.78},
					ShoreRng.FRandRange(0, 360), ShoreRng.FRandRange(-7, 7), ShoreRng.FRandRange(-9, 9));
				LastBlockX = X; LastBlockY = Y;
				++ShoreBlocks;
			}
		}
	}
	// Eroded spurs frame bends. Each formation steps down to a buried apron.
	// Keep the original stream untouched so route props stay deterministic.
	{
		struct FSpur { double X, Y, Width, Height, Strike; };
		const FSpur Spurs[] = {
			{-635,154,8,4,23}, {-590,128,16,6.8,-34},
			{-505,40,22,14,19}, {-491,27,31,20,34}, {-471,18,18,9,15},
			{-509,7,28,21,158}, {-485,-4,34,29,-28}, {-461,-10,21,27,9},
			{-449,-21,29,19,167}, {-430,-39,38,31,21}, {-405,-23,27,18,63},
			{-397,-4,14,10,-7}, {-369,-18,31,28,-32},
			{-466,46,12,6,28}, {-445,6,25,11,-14}, {-412,40,13,7,71},
			{-213,70,15,9,-36}, {-149,49,10,6,39}, {37,-16,19,11,-28},
			{185,-57,14,7,-36}, {286,-78,21,12,14}, {363,-8,12,6,17},
			{465,-83,10,5,-33}, {539,-68,12,4,5}, {591,-52,17,8,-21},
			{618,-86,8,3,-52},
			{-599,128,6,2.6,42}, {-603,132,4,1.7,-130}, {643,-106,12,6,-36}
		};
		FRandomStream SpurRand(73529);
		for (const FSpur& S : Spurs)
		{
			const double A = FMath::DegreesToRadians(S.Strike);
			const FVector2D Along(FMath::Cos(A),FMath::Sin(A)), SpurNormal(-Along.Y,Along.X);
			for (int32 J=0; J<9; ++J)
			{
				const double Scale=J==0 ? 1. : J<3 ? (J==1 ? .63 : .43) : SpurRand.FRandRange(.09f,.29f);
				const double U=J==0 ? 0. : J<3 ? (J==1 ? -.32 : .39) : SpurRand.FRandRange(-.68f,.68f);
				const double V=J==0 ? 0. : SpurRand.FRandRange(-.21f,.38f);
				const FVector2D P=FVector2D(S.X,S.Y)+(Along*U+SpurNormal*V)*S.Width;
				const double W=S.Width*Scale, H=S.Height*Scale*(J<3 ? 1. : .52);
				if (Clear(P)<5.+.66*W) continue;
				const double Z=Ground(P.X,P.Y);
				const double Angle=S.Strike+(J==2 ? 180. : 0.)+SpurRand.FRandRange(-25.f,25.f);
				const int32 RockKind=J==0 ? (S.Strike<0 ? Crag : Buttress) : J==1 ? Plate : J==2 ? Crag : Plate;
				Place((S.X==-599 || S.X==-603) && RockKind==Plate ? Crag : RockKind,{P.X,P.Y,Z-(J==1 ? .16 : .08)*H},
					{W,W*(J==0 ? .69 : .57),H},Angle,J==2 ? 13. : -7.+J,J==1 ? -17. : 9.-J);
			}
		}
	}
	// At the north wall the exposed face reaches down to the valley floor.
	// Use full scans and anchor their bases below the lowest corner, not the centre.
	auto Rib = [&](int Kind,double X,double Y,double Width,double Depth,double Crown,double Angle)
	{
		double Toe=Ground(X,Y);
		for (double Ux : {-1.,1.})
			for (double Uy : {-1.,1.})
				Toe=FMath::Min(Toe,Ground(X+Ux*Width*.45,Y+Uy*Depth*.45));
		const double Base=Toe-.32*Width;
		Place(Kind,{X,Y,(Base+Crown)*.5},{Width,Depth,Crown-Base},Angle,-8.,5.);
	};
	Rib(Buttress,-431,163,30,24,54,54);
	Rib(Crag,-442,157,16,15,40,-125);
	Rib(Buttress,-418,149,26,20,56,46);
	Rib(Crag,-428,140,15,13,41,36);
	Rib(Crag,-436,133,10,7,32,-137);
	Rib(Buttress,-445,139,12,9,31,64);
	Rib(Crag,-602,130,9,7,22,43);
	// Long-range scans use the existing mesa batch. Place below grade and
	// reject the entire footprint if it approaches a walkable route.
	auto Bed = [&](double X,double Y,double Width,double Depth,double Height,double Strike,double Dip)
	{
		if (Clear({X,Y}) < .5*FMath::Sqrt(Width*Width+Depth*Depth)+6.) return;
		Place(Mesa,{X,Y,Ground(X,Y)-.33*Height},{Width,Depth,Height},Strike,Dip,-6.);
	};
	Bed(239,-176,58,34,44,73,-11);
	Bed(230,-138,46,28,32,61,-8);
	Bed(214,-165,39,23,26,80,-14);
	Bed(257,-150,42,31,34,65,-6);
	Bed(247,-111,37,22,21,59,-9);

	// Loose fragments at the toe of the pass. Independent seed preserves route props.
	FRandomStream Talus(137503);
	for (const FVector2D TalusOrigin : {FVector2D(-599,127),FVector2D(-605,130),FVector2D(-594,124),FVector2D(-438,143)})
	{
		for (int32 I=0; I<24; ++I)
		{
			const double Run=Talus.FRandRange(.1f,5.8f);
			const double X=TalusOrigin.X-Run, Y=TalusOrigin.Y+Talus.FRandRange(-.57f,.57f)*Run;
			const double Size=Talus.FRandRange(.28f,1.45f)*(1.-.13*Run);
			if (Clear({X,Y})<3.5+Size || FMath::Abs(Ground(X+.7,Y)-Ground(X-.7,Y))>.55 ||
				FMath::Abs(Ground(X,Y+.7)-Ground(X,Y-.7))>.55) continue;
			Place(Size>.65 ? Crag : (I%2 ? Chip : Shale),{X,Y,Ground(X,Y)-.04*Size},
				{Size,.72*Size,.56*Size},Talus.FRandRange(17.f,79.f),-11.,I%2 ? 9. : -6.);
		}
	}
	const int32 Range[Count]={820,235,86,86,375,46,46,80,125,130,150,670,780,100,260,1750};
	int32 Total=0, CliffCount=0;
	for(int K=0;K<Count;++K)
	{
		if(!Mesh[K] || Items[K].IsEmpty())continue;
		auto RegisterBatch = [&](const TArray<FTransform>& Instances, UMaterialInterface* Override)
		{
			if (Instances.IsEmpty()) return;
			auto* Group=NewObject<UHierarchicalInstancedStaticMeshComponent>(Owner);
			Group->SetupAttachment(Root);
			Group->SetMobility(EComponentMobility::Movable);
			Group->SetStaticMesh(Mesh[K]);
			if (Override) Group->SetMaterial(0,Override);
			else if(K==Crag || K==Buttress || K==Mesa || K==Plate)
				if(auto* Stone=LoadObject<UMaterialInterface>(nullptr,(K==Mesa || K==Plate) ? TEXT("/Game/Chaoge/SurfaceNext/Materials/MI_RockBack_Strata") : TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ChaogeStrata")))
					Group->SetMaterial(0,Stone);
			if(K==Ice || K==Shelf)
				if(auto* Surface=LoadObject<UMaterialInterface>(nullptr,K==Ice ?
					TEXT("/Game/Chaoge/SurfaceNext/Materials/MI_RockBack_Ice") :
					TEXT("/Game/Chaoge/SurfaceNext/Materials/MI_RockBack_Shelf")))
					Group->SetMaterial(0,Surface);
			const bool Solid=K==Crag || K==Buttress || K==Plate || K==Ice || K==Shelf || K==Mesa;
			Group->SetCollisionObjectType(ECC_WorldStatic);
			Group->SetCollisionResponseToAllChannels(ECR_Block);
			Group->SetCollisionEnabled(Solid ? ECollisionEnabled::QueryOnly : ECollisionEnabled::NoCollision);
			Group->SetGenerateOverlapEvents(false);
			Group->SetCanEverAffectNavigation(false);
			Group->SetCastShadow(Solid || K==Wall || K==Ice || K==Anchor || K==Box);
			Group->SetCullDistances(Range[K]*76,Range[K]*100);
			Group->ComponentTags.Add(TEXT("ChaogeRouteArt"));
			Group->AddInstances(Instances,false,false,false);
			Group->RegisterComponent();
			Total+=Instances.Num();
			if (K==Crag || K==Buttress) CliffCount+=Instances.Num();
		};
		// Keep other regions on their original material and HISM cull distances.
		TArray<FTransform> Frozen;
		UMaterialInterface* Rime=nullptr;
		if (K==Crag || K==Buttress)
		{
			Rime=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ChaogeStrata_Rime"));
			if (Rime)
			{
				const FVector Pivot=Mesh[K]->GetBounds().Origin;
				Items[K].RemoveAll([&](const FTransform& Instance)
				{
					const FVector Center=Instance.TransformPosition(Pivot)*.01;
					if (ThreeBodyYanyunArt::PlainDistance(Center.X,Center.Y)>108.) return false;
					Frozen.Add(Instance);
					return true;
				});
			}
		}
		RegisterBatch(Items[K],nullptr);
		if (!Frozen.IsEmpty())
		{
			auto* Dynamic=UMaterialInstanceDynamic::Create(Rime,Owner);
			Owner->RegisterPlainSurface(Dynamic);
			RegisterBatch(Frozen,Dynamic ? static_cast<UMaterialInterface*>(Dynamic) : Rime);
		}
	}
	UE_LOG(LogThreeBody,Log,TEXT("RouteArt: instances=%d cliff=%d ice=%d shore=%d"),Total,CliffCount,Items[Ice].Num(),Items[Shelf].Num());
}

// Replace the display only. The original test volumes are used by the shade puzzle.
inline void Dress(UStaticMeshComponent* Proxy,UStaticMesh* Mesh)
{
	if(!Proxy || !Mesh) return;
	auto* C=NewObject<UStaticMeshComponent>(Proxy->GetOwner());
	C->SetupAttachment(Proxy->GetAttachParent());
	C->SetMobility(EComponentMobility::Movable);
	C->SetStaticMesh(Mesh);
	if(Mesh->GetName().StartsWith(TEXT("SM_Beach_Boulder")))
		if(auto* Stone=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Chaoge/SurfaceNext/Materials/M_ChaogeStrata")))
			C->SetMaterial(0,Stone);
	const auto B=Mesh->GetBounds();
	const FVector S=Proxy->GetRelativeScale3D()*51./B.BoxExtent;
	const auto Q=Proxy->GetRelativeRotation().Quaternion();
	C->SetRelativeTransform(FTransform(Q,Proxy->GetRelativeLocation()-Q.RotateVector(S*B.Origin),S));
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetCanEverAffectNavigation(false);
	C->SetCastShadow(true);
	C->RegisterComponent();
	Proxy->SetVisibility(false);
	Proxy->SetCastShadow(false);
}
}
