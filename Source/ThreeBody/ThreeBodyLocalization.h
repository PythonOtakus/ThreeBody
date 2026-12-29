#pragma once
#include "CoreMinimal.h"

namespace TBLoc
{
    struct FCue { double In, Out; FString Speaker, Line; };
    void BeginSession();
    const TCHAR* Get(const TCHAR* Id);
    const TArray<FCue>& Opening();
    uint32 Generation();
    bool UseTitleArt();
    const TCHAR* World(const TCHAR* Group,const TCHAR* Key,const TCHAR* Field);
}
