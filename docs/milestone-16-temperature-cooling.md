# Milestone 16 — Temperature and cooling

An engine now has a temperature. It comes from what the engine really did in the
tick, it decides how much the engine gives and how fast it wears, and a big engine
working hard needs a radiator.

![An inline-4 with its radiator, exhaust side](renders/milestone-16/inline4-exhaust-side.png)

## What a player sees

* A cold engine wears a little faster until it is warm. Below 55 °C the goggles say
  so.
* One or two cylinders never need a radiator. Three flat out go slightly over the
  limit. Four flat out overheat.
* From 115 °C the engine **loses capacity and wears quickly**. It does not explode
  and it does not stop by itself.
* A **Radiator** goes against the end Cylinder on the end opposite the Flywheel. It
  takes 1000 mB of water, by bucket or by Create's pipes.
* An engine over 108 °C boils its coolant away. Steam at the radiator is the
  warning; an empty radiator cools nothing.

| Flat out, fully loaded, 20 °C outside | Without radiator | With radiator |
| --- | --- | --- |
| inline-1 | 105.9 °C | 82.7 °C |
| inline-2 | 112.1 °C | 84.8 °C |
| inline-3 | 120.1 °C | 87.7 °C |
| inline-4 | 129.8 °C | 91.2 °C |

At 129.8 °C an inline-4 gives the capacity of 3.32 cylinders instead of 4 and wears
about 15 times as fast. In a desert the same engine with a radiator reaches 107 °C.
These are results of `EngineThermalTests`, which holds each to a range.

## How it works

Everything is in `content/engine/thermal`, which knows no Minecraft types, and runs
inside the one simulation tick on the server.

* **Heat in** comes from charges that actually burned, scaled by throttle and load,
  and from friction. A dead cylinder adds none. An engine that is only being turned
  warms by friction alone. Running dry runs hotter because friction is higher.
* **Heat out** goes to the air around the engine. A moving flywheel helps, and each
  further cylinder adds less surface than the last, which is why size is what makes
  an engine overheat.
* **The radiator** adds a path that a thermostat opens between 80 and 92 °C, so it
  does not slow the warm-up. Its fan turns with the crankshaft.
* **Ambient temperature** comes from the biome.
* **Unloaded time counts.** The save records when it was written, and a loaded
  engine has cooled by the time that passed.

All numbers are in `ThermalTuning`.

## Reading it

Goggles show the temperature on the crankshaft and on the radiator, with the cause
when something is wrong. Comparators:

| On | Reads |
| --- | --- |
| Carburetor | fuel level |
| Oil Sump | oil level |
| Radiator | coolant level |
| any Cylinder | temperature: 12 is where overheating starts, 15 is 150 °C |

With a Redstone Control Module, that is enough to build an engine that throttles
itself back when it gets hot.

![Goggles on the radiator](renders/milestone-16/goggles-radiator.png)
![An inline-4 boiling over](renders/milestone-16/boiling-over.png)

## Extending it

Coolants are the fluid tag `engineered_combustion:coolant`. It holds water. All
coolants behave alike.

## Also in this milestone

* **Sound**: see [`milestone-15b-audio.md`](milestone-15b-audio.md) and
  [`recorded-r4-audio.md`](recorded-r4-audio.md). `EngineVoice` gives each layout its
  own pitch, load is audible, and wear makes a cylinder weaker and less even. The
  recordings are an option and off by default.
* **Resource packs and visible wear**: see [`assets.md`](assets.md).
* **In-game tests** and a client that photographs itself: see below.
* Bugs fixed on the way are listed in the [changelog](../CHANGELOG.md).

## What was tested, and what was not

**Simulation**: `./gradlew simulationTest`.

**In a real level, on a real server**: `./gradlew runGameTestServer`, 24 tests.
Inline-1 to inline-4 on both axes start and then run alone; no fuel never catches;
switching the ignition off stops; overload stalls and a bearable load does not;
dismantling drops everything once; a running inline-4 survives save and load;
lengthening an engine at either end keeps its settings; redstone drives the
throttle; the engine warms, boils over and loses capacity; radiator placement,
pipes and comparators; twenty inline-4s together.

One running inline-4 took between 4 and 6 µs per server tick for its crankshaft
sections. That excludes Create's network, packets to players and rendering.

**In a real client**: `./gradlew runShowcase`, under a virtual display with software
rendering. The pictures here are from it. It covered all four layouts, both axes, the
goggles, the realistic 128x pack, steam, and one Ponder scene part of the way.
Five running engines had ten sounds playing on the default textures; three seconds
after they were dismantled there were none.

**Not tested**: how anything *sounds*, since nobody listened; shader packs and LabPBR
maps; a client joining a separate server; two players; an engine across a chunk
border while half of it unloads; frame rate on real hardware. Those are in the
[acceptance checklist](milestone-15b-acceptance-checklist.md).
