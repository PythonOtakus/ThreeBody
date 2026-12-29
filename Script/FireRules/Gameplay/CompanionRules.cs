using System;
using System.Text.Json;
using System.Globalization;

namespace ThreeBody.GameplayRules;

internal static class CompanionRules
{
    internal static string Evaluate(JsonElement r)
    {
        if (r.GetProperty("mode").GetString()=="pair") return Follow(r);
        if (r.GetProperty("mode").GetString()=="place") return Place(r);
        bool B(string key) => r.GetProperty(key).GetBoolean();
        float F(string key) => r.GetProperty(key).GetSingle();
        if (r.GetProperty("mode").GetString()=="listen")
        {
            bool elder=B("elder");
            float angle=F("angle"), distance=F("distance");
            float focus=B("moving") || distance<60 ? 0 :
                Math.Clamp((560-distance)/190,0,1)*Math.Clamp((115-Math.Abs(angle))/50,0,1);
            // Ease off on a departing speaker. Keep both boot soles planted.
            float limit=elder ? 9 : 12;
            float target=Math.Clamp(angle,-limit,limit)*focus;
            float listenRate=(elder?.88f:.96f)+focus*(elder?.1f:.13f);
            if(r.TryGetProperty("sky",out var weather))
            {
                int sky=weather.GetInt32();
                bool resting=!B("moving");
                if(sky==2 && B("exposed"))
                {
                    float glare=F("sunYaw");
                    float front=Math.Clamp((105-Math.Abs(glare))/65,0,1);
                    // Keep a stable preferred side when the sun is directly ahead.
                    float away=Math.Abs(glare)<5 ? (elder?-1:1) : -Math.Sign(glare);
                    if(resting) target=target*(1-.72f*front)+away*limit*.72f*front;
                    listenRate+=elder?.09f:.13f;
                }
                if(sky==1)
                {
                    float fireAngle=F("fireYaw");
                    float warmth=B("nearFire") ? Math.Clamp((125-Math.Abs(fireAngle))/50,0,1) : 0;
                    if(resting) target+=(Math.Clamp(fireAngle,-limit,limit)-target)*warmth;
                    listenRate*=warmth>0 ? 1.03f : .87f;
                }
            }
            float yaw=F("prior")+(target-F("prior"))*(1-MathF.Exp(-Math.Clamp(F("dt"),0,.1f)*(elder?3.1f:4.3f)));
            return FormattableString.Invariant($"{yaw:R}|{listenRate:R}");
        }
        if (r.GetProperty("mode").GetString()=="attention")
        {
            if (B("moving") || F("speed") >= 80) return "0|0";
            bool warm = B("lit") && F("fire") < 780 && B("position");
            int look = warm && F("fire") > 95 ? 1 : F("hero") is > 90 and < 540 ? 2 : 0;
            return $"{(warm?1:0)}|{look}";
        }

        if (F("distance") > 300) return "1|0|0|1|0";
        float dt = F("dt"), speed = F("distance") / Math.Max(dt,.0001f);
        float hold = speed > (B("moving") ? 36 : 65)
            ? Math.Min(F("hold")+dt,.2f) : Math.Max(F("hold")-2*dt,0);
        float rate = B("elder") ? Math.Clamp(speed/420,.82f,1.12f)
            : B("walk") ? Math.Clamp(speed/170,.9f,2.2f) : Math.Clamp(speed/420,.85f,1.35f);
        return FormattableString.Invariant($"0|{hold:R}|{(hold>.045f?1:0)}|{rate:R}|{speed:R}");
    }

    private static float[] Decode(string value) =>
        Array.ConvertAll(value.Split('|'),x=>float.Parse(x,CultureInfo.InvariantCulture));

    private static string Pack(float[] data) => string.Join("|",
        Array.ConvertAll(data,x=>x.ToString("R",CultureInfo.InvariantCulture)));

    private static readonly float[] Regular=Decode(Gameplay.Formation(false,false));
    private static readonly float[] Shelf=Decode(Gameplay.Formation(true,false));
    private static readonly float[] Warehouse=Decode(Gameplay.Formation(false,true));

    private static string Follow(JsonElement r)
    {
        var result=new float[24];
        bool following=r.GetProperty("following").GetBoolean();
        bool hasFormation=r.TryGetProperty("formationYaw",out _) || r.TryGetProperty("formationValid",out _);
        if (!hasFormation && !following) return Pack(result);
        double x=r.GetProperty("x").GetDouble(), y=r.GetProperty("y").GetDouble();
        float yaw=r.GetProperty("yaw").GetSingle(),dt=r.GetProperty("dt").GetSingle();
        float formationYaw=yaw;
        bool formationValid=false;
        double prevX=x,prevY=y,travelX=0,travelY=0;
        Func<float,float> NormalizeYaw=value =>
        {
            value%=360f;
            return value<0f ? value+360f : value;
        };
        Func<float,float,float> YawDelta=(to,from) =>
        {
            float delta=(to-from)%360f;
            if(delta>180f) delta-=360f;
            if(delta<-180f) delta+=360f;
            return delta;
        };
        if(hasFormation)
        {
            if(r.TryGetProperty("formationYaw",out var fYaw) && fYaw.ValueKind==JsonValueKind.Number)
                formationYaw=fYaw.GetSingle();
            formationValid=r.TryGetProperty("formationValid",out var fValid) && fValid.ValueKind==JsonValueKind.True;
            if(r.TryGetProperty("formationPrevX",out var fPrevX) && fPrevX.ValueKind==JsonValueKind.Number)
                prevX=fPrevX.GetDouble();
            if(r.TryGetProperty("formationPrevY",out var fPrevY) && fPrevY.ValueKind==JsonValueKind.Number)
                prevY=fPrevY.GetDouble();
            if(r.TryGetProperty("formationTravelX",out var fTravelX) && fTravelX.ValueKind==JsonValueKind.Number)
                travelX=fTravelX.GetDouble();
            if(r.TryGetProperty("formationTravelY",out var fTravelY) && fTravelY.ValueKind==JsonValueKind.Number)
                travelY=fTravelY.GetDouble();
            if(!following)
            {
                formationValid=false;
                formationYaw=yaw;
                prevX=x;prevY=y;travelX=travelY=0;
            }
            else if(!formationValid)
            {
                formationYaw=yaw;
                formationValid=true;
                prevX=x;prevY=y;travelX=travelY=0;
            }
            else
            {
                const float MotionTau=.3f,TravelThreshold=12f,TurnRate=150f,TeleportDistance=200f;
                double moveX=x-prevX,moveY=y-prevY;
                double moved=Math.Sqrt(moveX*moveX+moveY*moveY);
                prevX=x;prevY=y;
                if(moved>TeleportDistance)
                {
                    // Teleport: rebuild the formation around the new facing and drop stale travel.
                    formationYaw=yaw;
                    travelX=travelY=0;
                }
                else
                {
                    float stepDt=Math.Clamp(dt,0f,.1f);
                    double decay=Math.Exp(-stepDt/MotionTau);
                    travelX=travelX*decay+moveX;
                    travelY=travelY*decay+moveY;
                    // In-place yaw changes add no travel; bounded jitter stays under the threshold.
                    if(moved>1e-3 && travelX*travelX+travelY*travelY>=TravelThreshold*TravelThreshold)
                    {
                        float desired=(float)(Math.Atan2(travelY,travelX)*180/Math.PI);
                        float turn=Math.Clamp(YawDelta(desired,formationYaw),-TurnRate*stepDt,TurnRate*stepDt);
                        if(turn!=0f) formationYaw=NormalizeYaw(formationYaw+turn);
                    }
                }
            }
        }
        Func<string> Reply=() =>
        {
            if(!hasFormation) return Pack(result);
            return Pack(result)+"|"+Pack(new float[]{
                formationYaw,formationValid?1f:0f,(float)prevX,(float)prevY,(float)travelX,(float)travelY});
        };
        if (!following) return Reply();
        var slots=r.GetProperty("shelf").GetBoolean() ? Shelf :
            r.GetProperty("atH").GetBoolean() ? Warehouse : Regular;
        var (fx,fy)=PlayerIntent.Direction(yaw,false);
        var (ax,ay)=PlayerIntent.Direction(formationYaw,false);
        double cx=x-fx*700,cy=y-fy*700,cfx=fx,cfy=fy;
        double fov=55;
        if(r.TryGetProperty("camera",out var camera))
        {
            cx=camera[0].GetDouble();
            cy=camera[1].GetDouble();
            (cfx,cfy)=PlayerIntent.Direction(camera[2].GetDouble(),false);
            fov=Math.Clamp(camera[3].GetDouble(),30,100);
        }
        var actors=r.GetProperty("actors");
        for(int i=0;i<2;i++)
        {
            int j=i*12,k=1+i*6;
            if(i==1 && slots[0]!=0)
            {
                if(slots[0]==1){result[j]=2;result[j+3]=155;}
                continue;
            }
            var who=actors[i];
            double px=who[0].GetDouble(),py=who[1].GetDouble();
            double ox=who[2].GetDouble(),oy=who[3].GetDouble();
            double dx=x-ax*slots[k]-ay*slots[k+1]-px,dy=y-ay*slots[k]+ax*slots[k+1]-py;
            float d=(float)Math.Sqrt(dx*dx+dy*dy);
            var (step,warp,cap,sign,push)=SteeringRules.Solve(d,slots[k+3],slots[k+4],slots[k+2],dt,
                (float)((px-cx)*cfx+(py-cy)*cfy),(float)((py-cy)*cfx-(px-cx)*cfy),
                (float)Math.Tan(Math.PI*fov/360),who[4].GetSingle(),(float)(ox*ox+oy*oy),slots[k+5]);
            float face=warp || !who[6].GetBoolean() ? formationYaw : who[5].GetSingle();
            (ox,oy)=SteeringRules.Ease(ox,oy,-cfy*push,cfx*push,dt);
            result[j]=step>0 ? 1 : 3;
            result[j+1]=(float)(px+dx*step/Math.Max(d,1e-6f));
            result[j+2]=(float)(py+dy*step/Math.Max(d,1e-6f));
            result[j+3]=SteeringRules.Turn(face,dx,dy,cap);
            result[j+4]=sign;
            result[j+5]=(float)ox;
            result[j+6]=(float)oy;
            if(Math.Abs(ox)>1e-4 || Math.Abs(oy)>1e-4)
                for(int probe=0;probe<5;probe++) result[j+7+probe]=(5-probe)*.2f;
        }
        return Reply();
    }

    private static string Place(JsonElement r)
    {
        float[] slots=Decode(SpawnRules.Evaluate(r)), result=new float[12];
        if (slots[0]==0) return Pack(result);
        double x=r.GetProperty("x").GetDouble(),y=r.GetProperty("y").GetDouble();
        float yaw=r.GetProperty("yaw").GetSingle();
        var (fx,fy)=PlayerIntent.Direction(yaw,false);
        for(int i=0;i<2;i++)
        {
            int j=i*6,k=1+i*3;
            result[j]=i==0?1:slots[3];
            result[j+1]=(float)(x-fx*slots[k]-fy*slots[k+1]);
            result[j+2]=(float)(y-fy*slots[k]+fx*slots[k+1]);
            result[j+3]=result[j]==2 ? slots[6] : yaw;
            result[j+4]=(float)(x-fx*slots[k]*slots[7]);
            result[j+5]=(float)(y-fy*slots[k]*slots[7]);
        }
        return Pack(result);
    }
}
