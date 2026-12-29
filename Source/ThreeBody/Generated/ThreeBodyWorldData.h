// 本文件由 Tools/export_chaoge.cjs 自动生成，请勿手改。源数据：Web/js/chaoge-data.js（只读）。
// 坐标：场景点保留网页引擎坐标（米）：x 东、z 南、y 上；UE5 运行时使用 (X=x*100, Y=z*100, Z=y*100) 厘米。
#pragma once
#include "CoreMinimal.h"

namespace ThreeBodyWorldData
{
    struct FRegionDef { TCHAR Id; const TCHAR* Key; const TCHAR* Name; const TCHAR* Sub; const TCHAR* Desc; float East; float North; float X; float Z; float Elev; float Radius; float ActualY; };
    struct FPoint2 { float X; float Z; };
    struct FColoredPoint { float X; float Z; float Y; };
    struct FRouteDef { const TCHAR* Key; const TCHAR* Name; uint32 ColorHex; float Width; bool bDash; bool bUnlockable; bool bShowIn3D; int32 FirstPoint; int32 NumPoints; float LengthM; };
    struct FWaterDef { float X; float Z; float Rx; float Rz; float Rot; float Y; float Floor; };
    struct FFloeDef { float X; float Z; float Y; float Diameter; float Height; float Rot; int32 Category; };
    struct FPendulumDef { float X; float Z; float Ground; float HBase; float H; float Span; float PillarWidth; float BobLocalY; float BobRadius; };
    struct FWorkerStation { int32 Pendulum; float X; float Z; float Ground; };
    struct FFireDef { int32 Index; float X; float Z; float Ground; float High; float Y; int32 StyleId; int32 RegionIndex; bool bInitiallyLit; bool bIgnitable; };
    struct FPoleDef { float X; float Z; float Ground; float H; float Span; float Len; };
    struct FTreeDef { float X; float Z; float Ground; float H; float TrunkRadius; float CollideRadius; };
    struct FPickupDef { float X; float Z; float Ground; float Yaw; };
    struct FScrollPickupDef { float X; float Z; float Ground; float Yaw; int32 Stack; };
    struct FFollowerSpot { float X; float Z; float Ground; };
    struct FStarSiteDef { float SteleX; float SteleZ; float SteleGround; float Rot; float DiskX; float DiskZ; float DiskY; float SlabX; float SlabZ; float SlabGround; };
    struct FBoulderDef { float X; float Z; float Ground; float Radius; float Height; float Rot; float Cold; bool bRift; };
    struct FSkyDef { const TCHAR* Key; const TCHAR* Label; uint8 SunR; uint8 SunG; uint8 SunB; float SunDirX; float SunDirY; float SunDirZ; float SunIntensity; uint8 HemiR; uint8 HemiG; uint8 HemiB; uint8 GroundR; uint8 GroundG; uint8 GroundB; float HemiIntensity; uint8 FogR; uint8 FogG; uint8 FogB; float FogDensity; float Veil; float Day; };
    struct FPyramidVertex { float X; float Y; float Z; };

    constexpr int32 TerrainCols = 513;
    constexpr int32 TerrainRows = 257;
    constexpr float TerrainCellM = 3.0f;
    constexpr float TerrainOriginX = -768.0f;
    constexpr float TerrainOriginZ = -384.0f;
    constexpr int32 MapCols = 96;
    constexpr int32 MapRows = 48;
    constexpr int32 ChunkCols = 12;
    constexpr int32 ChunkRows = 6;
    constexpr int32 LakeOutlineCount = 96;
    constexpr int32 NumRegions = 8;
    constexpr int32 NumRoutes = 7;
    constexpr int32 NumRoutePoints = 53;
    constexpr int32 NumFloes = 190;
    constexpr int32 NumPendulums = 13;
    constexpr int32 NumWorkerStations = 7;
    constexpr int32 NumFires = 22;
    constexpr int32 NumPoles = 7;
    constexpr int32 NumTrees = 13;
    constexpr int32 NumWoodPickups = 3;
    constexpr int32 NumScrollPickups = 10;
    constexpr int32 NumBoulders = 314;
    constexpr int32 NumStarSites = 2;
    constexpr int32 NumSkies = 4;
    constexpr int32 NumPyramidVertices = 420;
    constexpr int32 NumPyramidTriangles = 140;
    constexpr int32 NumPyramidIndices = 420;

    extern const TCHAR* const ExportContentSha256;
    extern const TCHAR* const ExportSourceSha256;
    extern const FRegionDef Regions[NumRegions];
    extern const FPoint2 Spawns[NumRegions];
    extern const FRouteDef Routes[NumRoutes];
    extern const FColoredPoint RoutePoints[NumRoutePoints];
    extern const FColoredPoint RiftLine[7];
    extern const FWaterDef HotWater;
    extern const FWaterDef SoakWater;
    extern const FColoredPoint LakeHotOutline[LakeOutlineCount];
    extern const FColoredPoint LakeSoakOutline[LakeOutlineCount];
    extern const FFloeDef Floes[NumFloes];
    extern const FPendulumDef Pendulums[NumPendulums];
    extern const FWorkerStation WorkerStations[NumWorkerStations];
    extern const FFireDef Fires[NumFires];
    extern const FPoleDef Poles[NumPoles];
    extern const FTreeDef Trees[NumTrees];
    extern const FPickupDef WoodPickups[NumWoodPickups];
    extern const FScrollPickupDef ScrollPickups[NumScrollPickups];
    extern const FFollowerSpot FollowerH;
    extern const FStarSiteDef StarSites[NumStarSites];
    extern const FBoulderDef Boulders[NumBoulders];
    extern const FSkyDef Skies[NumSkies];
    extern const FPyramidVertex PyramidVertices[NumPyramidVertices];
    extern const int32 PyramidIndices[NumPyramidIndices];
    extern const float PyramidCenterX;
    extern const float PyramidCenterZ;
    extern const float PyramidGround;
    extern const float PortalX;
    extern const float PortalZ;
    extern const float PortalNormalX;
    extern const float PortalNormalZ;
    extern const FPoint2 PyramidCorners[4];
    const TArray<float>& TerrainHeights();
    const TArray<uint8>& MapColors();
    const TArray<uint8>& TerrainChunkColors();

    // 运行时可读的设计数值（来自策划案 / 网页实现）
    constexpr float PendulumAmplitude = 0.197f;
    constexpr float PendulumOmega = 0.784f;
    constexpr float WalkSpeedMs = 4.35f;
    constexpr float SprintSpeedMs = 8.1f;
    constexpr float CargoFactor = 0.86f;
    constexpr float JumpSpeedMs = 5.5f;
    constexpr float GravityMs2 = 15.0f;
    constexpr float CameraDistanceM = 7.4f;
    constexpr float CameraMinM = 2.6f;
    constexpr float CameraMaxM = 26.0f;
    constexpr int32 WoodTarget = 3;
    constexpr int32 ScrollTarget = 10;
    constexpr int32 ObserveTarget = 2;
    constexpr float ObserveSeconds = 2.0f;
}
