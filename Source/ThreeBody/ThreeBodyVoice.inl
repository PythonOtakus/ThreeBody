#pragma once
#include "Components/AudioComponent.h"
#include "Sound/SoundWaveProcedural.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/FileHelper.h"
#include "ThreeBodyFireBridge.h"

namespace ThreeBodyVoice
{
    struct FPlayback
    {
        TWeakObjectPtr<UAudioComponent> Audio;
        FString Caption, Resume;
        float Remaining = 0;
        void Stop()
        {
            if (Audio.IsValid()) Audio->Stop();
            Audio.Reset();
            Caption.Reset();
            Remaining = 0;
        }
        void Play(UWorld* World, const FString& Line)
        {
            if (!Line.Contains(TEXT("：『")) || Line.Len()>512) return;
            auto Query=MakeShared<FJsonObject>();
            Query->SetStringField(TEXT("caption"),Line);
            FString Clip;
            Stop();
            if (!FThreeBodyFireRulesBridge::QueryGameplay(TEXT("catalog"),Query,Clip)
                || Clip.IsEmpty() || Clip.Len()>96) return;
            for (TCHAR C:Clip) if (!FChar::IsAlnum(C) && C!='_' && C!='-') return;
            const FString File=FPaths::ProjectContentDir()/TEXT("Data/P5Voice")/(Clip+TEXT(".pcm"));
            TArray<uint8> PCM;
            const int64 Size=IFileManager::Get().FileSize(*File);
            if (Size<4800 || Size>48000*30 || Size%2 || !FFileHelper::LoadFileToArray(PCM,*File) || PCM.Num()!=Size) return;
            auto* Wave=NewObject<USoundWaveProcedural>();
            Wave->SetSampleRate(24000);
            Wave->NumChannels=1;
            Wave->Duration=PCM.Num()/48000.f;
            Wave->SoundGroup=SOUNDGROUP_Voice;
            Wave->QueueAudio(PCM.GetData(),PCM.Num());
            Audio=UGameplayStatics::CreateSound2D(World,Wave);
            if (Audio.IsValid())
            {
                Audio->bIsUISound=false;
                Audio->Play();
            }
            Caption=Line;
            Remaining=Wave->Duration+0.28f;
            UE_LOG(LogThreeBody,Display,TEXT("[P5Voice] %.2fs audio=%d %s"),Wave->Duration,int(Audio.IsValid()),*Line);
        }
    };
    static FPlayback& Player(UWorld* World)
    {
        static TMap<TWeakObjectPtr<UWorld>,FPlayback> Worlds;
        for (auto It=Worlds.CreateIterator();It;++It)
            if (!It.Key().IsValid()) It.RemoveCurrent();
        return Worlds.FindOrAdd(TWeakObjectPtr<UWorld>(World));
    }
}
