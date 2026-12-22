# Assets

Every texture and every model in this mod is generated. Nothing under
`src/main/resources/assets/` is hand-edited: the engine's parts interlock across
block boundaries, so a coordinate that moves in one model has to move in three
others, and hand-editing 44-element JSON drifts. Edit the generator, re-run it,
commit what it wrote.

| | |
| --- | --- |
| Textures, fluid sprites and item icons at 32x32 / 16x16 | `tools/generate_engine_textures.py` |
| Realistic resource packs, LabPBR maps, wear stages | `tools/generate_hd_textures.py` |
| Every block and item model | `tools/generate_engine_models.py` |
| Recipes, tags, the Oil Shale loot table, worldgen | `tools/generate_survival_data.py` |
| Static checks over what those wrote | `tools/check_models.py` |
| Offline rasteriser for looking at it | `tools/preview_engine.py` |
| Synthetic engine audio (unrelated, untouched) | `tools/generate_sounds.py` |
| Recorded engine audio | none - real recordings, see below |

```
python3 tools/generate_engine_textures.py
python3 tools/generate_engine_models.py
python3 tools/generate_survival_data.py
python3 tools/check_models.py          # exits non-zero on any finding
```

`generate_survival_data.py` is under `data/` rather than `assets/` and is a
generator for a different reason from the other two: not because coordinates
interlock, but because **the balance numbers must only exist once.** A yield
that appears in two hand-written recipe files drifts. Every number a balance
pass would touch is a named constant at the top of that file.

The machine blocks' loot tables are the one exception, and they are hand-written
on purpose: they carry no balance numbers, they change only when a block starts
or stops needing something copied onto its drop, and one of them - the
Crankshaft's - exists to carry a Data Component (`crankshaft_bearing_wear`)
rather than to decide a yield. Generating them would put a Java-side registry
name into a Python file for nothing. The generators leave them alone, so
re-running everything and finding a clean tree is still the check that the
generated half is current.

`generate_hd_textures.py` needs numpy and is not part of that list: see
[Realistic resource packs](#realistic-resource-packs) below.

Both generators are deterministic - the noise runs off a fixed-seed LCG - so
re-running them reproduces the committed assets byte for byte, and a diff that
is not empty means something really changed.

## Resolutions

Four, each because of what the sprite sits next to.

**Blocks are 32x32**, two texels per model unit. The model generator emits
world-aligned UVs, so that ratio is what puts element boundaries on texel
boundaries no matter how a part is cut up.

**Fluid sprites are 16 wide**, because the fluid renderer, Create's tanks and
the carburetor's sight window all draw them at block scale next to vanilla
water. They are animated: 16 frames stacked vertically with a `.mcmeta`
alongside. The frames are built from sine waves whose wavelengths divide the
sprite and whose periods divide the frame count, so a sprite tiles seamlessly
with itself in space *and* runs from its last frame back into its first with no
jump.

**Items are 16x16**, vanilla's own item resolution.

**The fluid buckets have no sprite.** They are vanilla's bucket with the
fluid's still sprite masked into its mouth - NeoForge's `fluid_container`
model, written by `generate_engine_models.py`, with the tint registered in
`EngineeredCombustionClient`. A Gasoline Bucket is therefore always exactly
vanilla's bucket, including under a resource pack that repaints vanilla's, and
only its contents say what it holds.

**Oil Shale is 16x16**, unlike every other block texture here. Every neighbour
it ever has is a vanilla stone texture, and an ore at twice the texel density of
the rock around it reads as a sticker on the wall. The world-aligned-UV argument
that puts the castings at 32 does not apply either - it is a plain `cube_all`.

## The two model invariants

`tools/check_models.py` re-derives both of these from the written JSON rather
than trusting the generator, and fails if either is broken. They exist because
neither is visible in a JSON diff and both are very visible in game.

**No co-planar overlap.** Two quads that face the same way, sit in exactly the
same plane and overlap in area give the depth buffer nothing to order them
with, so the pair shimmers as the camera moves. On the parts a block entity
renderer turns - crankshaft, connecting rod, flywheel - the geometry itself
moves, so the shimmer becomes a flicker that follows the engine's speed. The
generator's `separate` pass colours a graph of contested quads and steps the
losers 0.02 units out of the plane: a fortieth of a texel, and enough for the
depth buffer.

**No buried quads.** A face that another element of the same model completely
covers can never be seen and is still stitched into the chunk mesh. The
generator's `cull` pass drops them, conservatively - only when one single
element both stands on the face's outward side and spans it - because a wrong
cull punches a hole in a model.

The checker applies the first rule twice: once inside each model, and once over
the *assembled* engine, because half of this mod's geometry deliberately crosses
block boundaries and a contested plane does not have to live inside a single
model to flicker. Three of them did: the crankshaft's main journals against the
crankcase's outer walls, and the cylinder's intake flange and stud bosses
against the carburetor sitting on top of them.

It also checks that every texture a model declares exists on disk, that every
`#ref` a face uses is declared, that no UV runs off its sprite, and that every
blockstate variant points at a model that is there.

## Realistic resource packs

`tools/generate_hd_textures.py` writes three built-in resource packs under
`src/main/resources/resourcepacks/`, registered in `EngineeredCombustionClient`
and switched on by the player in the Resource Packs screen:

| Pack | Engine sprites | Item icons | Size |
| --- | --- | --- | --- |
| `realistic_64` | 64x64 | 32x32 | about 1 MB |
| `realistic_128` | 128x128 | 64x64 | about 3 MB |
| `realistic_256` | 256x256 | 64x64 | about 11 MB |

256 is the ceiling on purpose: that is sixteen texels per model unit, and most
of the engine's parts - the rod, the plug, the lever - are a few units across,
so beyond it a texel is smaller than a screen pixel at any normal distance and
mipmapping throws the extra detail away. Item icons stop at 64 for the same
reason at inventory scale.

The 32x32 set is pixel art, placed texel by texel; at 256 that is not possible,
so this generator draws **materials** - albedo, height, smoothness, metal,
emission - and the colour sprite is the albedo lit by its own height field from
the same upper-left light the 32x32 set fakes with its borders. Three rules
keep the packs the same engine rather than a different one:

- every layout coordinate is in the 32x32 set's texel space, so a ring groove
  or a bolt is where the world-aligned UVs expect it at every resolution;
- the noise is synthesised once at 256 in the frequency domain and cropped for
  the smaller sizes, so the 64 pack has the 256 pack's blotches in the same
  places, just without the finest grain;
- each sprite is scaled to the mean colour of the 32x32 sprite it replaces, so
  switching a pack on sharpens the engine without making it darker or lighter.

Beside every block sprite sit LabPBR maps - `_n` (DirectX-style normal in RG,
AO in B, height in A) and `_s` (perceptual smoothness, F0 or metal id, porosity,
emission) - built from the same height field as the colour sprite. Vanilla
ignores them; a shader pack that reads LabPBR gets real normals and metal
reflections from them. Iron is metal id 230, the piston 232 (aluminium), and
brass and the carburetor's die-cast alloy 255 (albedo as F0).

Oil Shale and the fluids are deliberately not in the packs: both always sit
next to vanilla blocks, which stay 16x16.

`check_models.py` asserts that every pack covers every engine sprite any model
uses, at the pack's resolution, because a missing one does not fail - the game
silently falls back to the 32x32 sprite and leaves one pixel-art part in a
realistic engine.

### Not in CI

The generator uses numpy's FFT, whose last-bit rounding is not guaranteed to be
identical across numpy builds and CPUs, and one bit is enough to change a
rounded texel. So, like `generate_sounds.py`, it is run by hand
(`pip install numpy`, then `python3 tools/generate_hd_textures.py`, optionally
naming `base` or a pack id to write only that) and its output is reviewed by
looking at it. It is deterministic on a given machine.

## Wear you can see

Wear ([milestone 13](milestone-13-wear-maintenance.md)) changes how the moving
parts look. `client/WearLook.java` maps the six condition bands onto four
stages - clean (Pristine, Good), `used`, `worn` (Worn, Poor), `critical` - and
the renderers pick the piston, rod and crank partial for the stage of the
part's own wear: piston wear for the piston and rod, which leave the bore
together as one Piston Assembly, and each crankshaft section's own bearing
wear for its crank.

Each staged model is a child of the clean one that swaps textures only, so
wear can never change a part's shape and the model invariants above hold for
the stages by construction. The Piston Assembly and Crankshaft item models
switch between the same stages through the `engineered_combustion:wear` item
property, so a worn part in the inventory looks as worn as it did in the
engine.

What each stage shows is what that wear really looks like: lacquer, scuffing
and blow-by soot on the piston skirt; carbon building to a crust on the crown;
oil darkening and sludge on the rod and crank webs; and score marks, then
temper colours, on the crank journals. The crank's journals use their own
sprite name, `crank_journal`, so they can score and blue without every bolt in
the engine, which shares the `journal` sprite, doing the same.

The 32x32 stages are drawn by `generate_hd_textures.py` as an overlay on the
pixel art `generate_engine_textures.py` wrote, at reduced lighting strength so
they stay pixel art; the packs carry their own stages at full resolution.

## Looking at it

`tools/preview_engine.py <dir>` loads the real models and the real textures,
applies the same transforms the block entity renderers apply, and writes images
of the assembled engine from three angles at four crank angles. It is not a
Minecraft client and it does not prove anything about how the game will stitch
the atlas - but it is how the geometry gets looked at at all in an environment
that cannot resolve NeoForge, and a broken model is obvious in it.

`PREVIEW_PACK=realistic_256 python3 tools/preview_engine.py <dir>` renders the
same views with one of the realistic packs on top.

## Engine audio: synthetic and recorded

The engine sounds come from two different places, and they are kept apart.

**Synthetic.** `engine_mechanical`, `engine_load`, `engine_combustion_loop`, `engine_fire_1..3`,
`engine_spark`, `engine_start`, `engine_stall` and `engine_stop` are generated
from noise, impulses and filters by `tools/generate_sounds.py`. Nothing in them is
sampled or recorded. The generator only ever writes and removes the files it
names, so re-running it leaves the recordings alone.

**Recorded.** Three files are real recordings, made by and for this project from
a privately owned, warm VW Golf 1 Cabrio with a four-cylinder petrol engine. No
manufacturer supplied or endorsed them.

| File | What it is | Sound event | Played |
| --- | --- | --- | --- |
| `golf_r4_idle_1000_loop.ogg` | ~1000 RPM, 9.75 s seamless loop, mono 48 kHz Vorbis | `engine_recorded_r4_idle` | by a healthy inline-4, if switched on |
| `golf_r4_1500_loop.ogg` | ~1500 RPM, 9.75 s seamless loop, mono 48 kHz Vorbis | `engine_recorded_r4_1500` | by a healthy inline-4, if switched on |
| `golf_r4_warm_start.ogg` | warm start, speech removed, 5.1 s | `engine_recorded_r4_warm_start` | **never** (see below) |

They are not generator output: do not regenerate, re-encode or hand-edit them.
The loops were cut to be cyclic, and any edit risks a click at the loop point.

The warm-start clip is the real car's **electric starter motor**, while this mod's
engines are started with a Hand Crank, so it is registered but nothing plays it.
It is kept for future starter-motor work.

How the loops are used - a client option, only for an inline-4, only while all four
cylinders fire, cross-faded by speed - is described in
[`recorded-r4-audio.md`](recorded-r4-audio.md).
