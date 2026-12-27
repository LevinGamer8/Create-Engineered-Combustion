# Milestone 14 - Playable in a pack, and worth building

Goal: a modpack with Create, Create: Diesel Generators (CDG) and Create Crafts &
Additions can use these engines in Survival, and has a reason to.

## Fixed

* **Dedicated servers crashed at startup.** `CrankshaftBlockEntity` assigned
  `Minecraft.getInstance().player` to a `Player`, which made the JVM load
  `LocalPlayer` while verifying the class. The lookup now lives in
  `ClientEngineEvents`.
* **Mined engine blocks dropped nothing.** Crankshaft, Cylinder, Flywheel,
  Carburetor and Oil Sump require a correct tool but were in no `mineable` tag.
  They are now in `minecraft:mineable/pickaxe`. Cylinder, Carburetor and Oil Sump
  are also in `create:wrench_pickup`.

## Balance

| per firing cylinder | before | now |
| --- | --- | --- |
| Capacity per RPM | 32 SU | 80 SU |
| Capacity at idle, 64 RPM | 2048 SU | 5120 SU |
| Capacity at full throttle, 192 RPM | 6144 SU | 15360 SU |
| Gasoline at full throttle | 3.2 mB/s | 1.6 mB/s |
| SU per mB/s | 1920 | 9600 |

CDG 1.3.16 on gasoline, read from its `fuel_type/gasoline.json` and engine code,
without upgrades. Each burns 1 mB/s (per segment for the modular engine):

| | SU |
| --- | --- |
| Normal | 4096 |
| Modular, per segment | 6144 |
| Huge | 12288 |

An engine made of parts that needs oil and wears out now beats the two small CDG
engines on fuel and stays below the huge one. The Crafts & Additions Alternator
takes 64 SU per RPM by default (`max_stress` 16384 at 256 RPM), so one cylinder
drives one Alternator.

Both values are in the server config, `engineered_combustion-server.toml`:
`stressCapacityPerRpm` and `combustionsPerFuelMb`.

A tank only holds whole millibuckets, so `FuelMeter` spreads one over several
combustions and saves what is left with the Carburetor.

## Working with other mods' fluids

CDG puts its fluids in `c:gasoline` and `c:crude_oil`, the tags this mod already
reads. So CDG gasoline burns in these engines, this mod's gasoline burns in CDG's,
and CDG crude can be cracked in a heated Basin here. That last route is also how a
pack using the pumpjack gets **Engine Oil**: CDG's distillation leaves no
Petroleum Residue.

The Carburetor and the Oil Sump now accept any valid fluid on top of another valid
one. Before, a Carburetor holding one mod's gasoline refused the other's.

## In-game help

Every part has a "Hold [Shift]" description, in English and German, saying where
it goes and what it needs.

## Checked in game

On a dedicated server with NeoForge 21.1.269, Create 6.0.10, CDG 1.3.16, Crafts &
Additions 1.7.2 and New Age 1.2.0, on CDG gasoline at full throttle:

| Engine | Load | Speed | Stress |
| --- | --- | --- | --- |
| Inline-1 | one Alternator | 192 RPM | 12288 of 15360 SU |
| Inline-1 | one New Age Generator Coil | 192 RPM | 4608 of 15360 SU |
| Inline-4 | none | 192 RPM | 0 of 61440 SU |

Crafts & Additions 1.7.2 itself needs NeoForge 21.1.248 or newer.

## Not done

There is no Ponder scene. Exhaust, cooling, V and boxer layouts are still future
milestones.
