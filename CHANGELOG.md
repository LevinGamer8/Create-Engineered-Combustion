# Changelog

Nothing has been released yet. This lists what changed on the way to the first
version, newest first. Milestones are described in [README](README.md#milestones).

## Unreleased

### Added

* Engine temperature: warm-up, overheating, capacity loss, extra wear. It depends on
  load, throttle, friction, biome and time.
* The Radiator, with a fan driven by the engine, a sight glass and steam when it
  boils. Water by bucket or pipe.
* Comparator output on Carburetor, Oil Sump, Radiator and Cylinder.
* Two advancements and a Ponder scene for temperature and cooling.
* Resource packs Realistic Engine 64x, 128x and 256x with LabPBR maps, and pistons,
  rods and crankshafts that visibly wear.
* Each engine size has its own voice. Load and wear are audible, misfires are too.
* Client option for the recorded inline-4 sound.
* In-game tests, and a client run that photographs running engines.

### Changed

* The recorded inline-4 sound is now **off by default**. It also only plays while
  all four cylinders fire, so that it can no longer hide a misfire.
* The carburetor's lever shows the throttle the engine really gets, including under
  redstone.
* The network protocol changed: client and server need the same version.

### Fixed

* The mod crashed a dedicated server while loading.
* Ponder left out the first line of every scene and showed every other line one step
  too early.
* A crankcase added to the far end of an engine reset the control mode and switched
  the ignition back on.
* Rebuilding an engine kept charges from the old one; reloading lost them.
