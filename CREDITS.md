# Asset Credits

## Newly installed via online Fab (2026-12-25 / 2026-12-26)

- **temperate Vegetation: optimized Grass Library** — Project Nature / Fab, free, Fab Standard License. Fab listing `8b68642e-35f4-438e-82b4-799fc2228303`. `Content/PN_GrassLibrary/` (~1.09 GB). 110 scanned grass clumps; 18 low-poly clumps (50–478 tris) are used as 351,438 HISM instances in 72 groups (route corridor + A–H hub/edge carpet, 4 runtime MID palettes). Uses the pack's own `MA_Grass` (Masked / Two-Sided Foliage / Pivot Painter wind) and 8K master textures (`springGrass_Albedo_8k_I`, Normal, Opacity) unmodified; runtime MIDs set `Tint`, `Brightness`, `Saturation`, `ColorVariation` (0.07–0.08 vs master default 0.02 to avoid over-strong per-instance variation).
- **Megaplants: Ginkgo** — Quixel / Fab, free, Fab Standard License. Fab listing `53f033c3-00ec-425b-b44e-65c04fdbd2b0`. `Content/Megaplant_Library/Tree_Ginkgo/`.
- **Megaplants: Giant Bamboo** — Quixel / Fab, free, Fab Standard License. Fab listing `73f94dc9-9642-4c44-9f8e-c37eebe3205c`. `Content/Megaplant_Library/Tree_Giant_Bamboo/`.
- **Megaplants: Japanese Cypress** — Quixel / Fab, free, Fab Standard License. Fab listing `0843f3cf-41c1-4980-b46a-3df5742ddaef`. `Content/Megaplant_Library/Tree_Japanese_Cypress/`.
- **Megaplants: Arroyo Willow** — Quixel / Fab, free, Fab Standard License. Fab listing `e4d8b9dc-5ca8-4b44-8a89-a4ebbcaf163e`. `Content/Megaplant_Library/Shrub_Arroyo_Willow/`.
- **Megaplants: Bracken Fern** — Quixel / Fab, free, Fab Standard License. Fab listing `4d60e635-7a49-4f19-818c-d018046be39f`. `Content/Megaplant_Library/Plant_Bracken_Fern/`.
- **Megaplants: Common Bulrush** — Quixel / Fab, free, Fab Standard License. Fab listing `764be2a2-72e0-4fb8-8108-532a4a3dc046`. `Content/Megaplant_Library/Plant_Bulrush/`.
- **Megaplants: Dry Common Reed** — Quixel / Fab, free, Fab Standard License. Fab listing `00299cb6-8602-4736-8565-4b19b41f5686`. `Content/Megaplant_Library/Plant_Dry_Common_Reeds/`.
- **Megaplants: Japanese Knotweed** — Quixel / Fab, free, Fab Standard License. Fab listing `0e591865-17f2-419d-8cd6-589809eed5df`. `Content/Megaplant_Library/Shrub_Japanese_Knotweed/`. **Installed but not referenced** (editor OOM during first-time SkinnedAsset build of its 7 variants).

The Fab Standard License text is available at <https://www.fab.com/eula>. The original Megaplants PVE preset assets and material instances remain in the project unmodified; the scene renders plants through project-owned `M_Yanyun_Bark` / `M_Yanyun_Foliage` materials using the packs' imported textures. `ProceduralVegetationEditor` plugin was not enabled and `.uproject` was not modified.

## Not installed in this pass

- **Megaplants: Silver Birch** (`94262633-61ed-4f4b-993e-dbc24af3e6ba`) — candidate for A/B frost-zone birch groves.
- **Megaplants: Black Alder** (`9257b627-e37a-4112-82c7-4a99c1a8aec6`) — candidate for lakeside/wetland canopy.
- **temperate Vegetation: Meadow Flowers** (`e648b1bd-11f6-4895-bd43-15e399c80297`) — free Project Nature / Fab pack; candidate for wildflower accents in a later pass (not installed).

## Existing project assets reused

- **Iceland Environment** (`Content/Iceland_Environment/`): background mountain meshes and original materials.
- **Chaoge OpeningArt** (`Content/Chaoge/OpeningArt/`): `BuildDryGrass` A–B dry grass clusters (230) and `MI_OpeningArt_Grass` remain; the previous 26,000-instance Yanyun meadow was replaced by `PN_GrassLibrary` in this pass.
- **Megascans / MS 3D scans** (`Content/MS/3D/`): existing RouteArt rocks and cliffs.
- **Project-generated materials**: `M_ChaogeTerrain_Yanyun`, `M_Yanyun_Bark`, `M_Yanyun_Foliage`.
