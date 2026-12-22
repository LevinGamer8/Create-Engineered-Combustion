# Technical roadmap

Nothing here is implemented. For each idea: what already carries it, what has to
change first, and what would go wrong if it were bolted on. The order is the order
in which one makes the next cheaper.

## The rules that stay

* One simulation per engine, on the server, in the controller. No second, simpler
  calculation anywhere, including on the client.
* The simulation compiles without Minecraft.
* Only the flywheel generates, and capacity comes from cylinders that really fired.
* An existing world's engines come out of an update running as they did.

## 1. An engine specification instead of constants

`EngineTuning` describes *the* engine: one displacement, one compression, one idle.
Nearly everything below needs these to belong to *an* engine. The step is a record,
`EngineSpec`, resolved from the installed parts when the layout is resolved and
passed in with `EngineInputs`, whose default gives today's numbers exactly. The
existing suites, unchanged, are the proof that it does.

Do this first and by itself. It changes no behaviour.

## 2. Starters

* **Mechanical**: already possible, because any Create source turns the crankshaft.
  A dedicated part would be a one-way clutch that lets go when the engine catches.
* **Electric**: Create 6 has no electricity of its own, so this needs a decision:
  NeoForge's energy capability, or a wound spring or accumulator charged by the
  engine. The simulation already separates being turned from running by itself, so
  the starter is only another torque. The warm-start recording is waiting for it.

## 3. Carburetors that can be tuned

A mixture setting that trades power against fuel, heat and starting. The throttle,
fuel per charge and heat per charge are already separate inputs; the mixture scales
the last two and the torque. Temperature gives the choice a consequence: lean runs
hot, rich wastes fuel.

## 4. Pistons, displacement, compression

Variants of the Piston Assembly, read per cylinder like wear already is. Higher
compression means more torque, more starting effort, more heat and a demand for
better fuel. **Trap**: mixed pistons in one engine have to be either supported per
cylinder or refused with a message; averaging them would be a parallel calculation.

## 5. Crankshafts and firing orders

`FourStrokeFiringOrder` already keeps crank geometry and ignition offsets apart, and
its tests check both. An alternative crank (a 180° or 360° twin, a cross-plane four)
is another constant plus a model. The enum is looked up by cylinder count alone, so
that lookup has to take the crank type too. The crank renderer and the camshaft
lobes already read the order rather than assuming it.

## 6. Performance intake and exhaust

Parts that move the torque curve along the speed range. They need step 1, and a
torque curve that is a function rather than a constant peak. The exhaust also changes
the sound, through `EngineVoice`.

## 7. Turbocharger and supercharger

Both raise the charge, therefore torque, heat and fuel. The supercharger takes its
power from the crankshaft as drag. The turbocharger has its own speed, which lags:
one more state variable, saved and synchronised like temperature. Needs steps 1, 4
and 6, and heat to be a real limit, which it is now.

## 8. Other fuels and diesel

Fuel is one tag today. Properties per fuel (energy, knock limit, heat) belong in a
NeoForge data map, so that packs can edit them. Diesel is not merely a fuel: it has
no spark plug, needs high compression, and starts badly cold, for which temperature
now exists. **Trap**: spark and combustion masks are separate events, and the client
derives sound from both, so an engine without sparks has to be a stated case.

## 9. Two-strokes

A 360° cycle with no camshaft. `FourStrokeCycle.CYCLE_DEGREES` is a constant used in
the simulation, in saved data and in the client's phase correction. A cycle type has
to be introduced there with an `EngineSchema` version before any two-stroke part
exists.

## 10. V and boxer engines

The largest step, because `EngineLayout` is a run of sections with one cylinder
directly above each. It needs cylinders addressed by bank and index, sections with
two cylinders, and masks of up to eight bits, for which the integer masks have room.
The renderer, the exhaust side and the carburetor position all assume one bank.
Finish the others first.

## Known limits to remove on the way

* One Ponder structure per scene is generated for the inline layout only.
* `CrankshaftBlockEntity` is very large. The control settings and the diagnostics
  text are the two pieces that can be moved out without touching the tick.
