import java.util.Arrays;

import dev.engineeredcombustion.content.engine.EngineInputs;
import dev.engineeredcombustion.content.engine.EnginePhase;
import dev.engineeredcombustion.content.engine.EngineState;
import dev.engineeredcombustion.content.engine.EngineTuning;
import dev.engineeredcombustion.content.engine.FuelSupply;
import dev.engineeredcombustion.content.engine.LubricationState;
import dev.engineeredcombustion.content.engine.OilSupply;

/**
 * Taking an engine apart, and putting one back from disk.
 *
 * <p>Two mirror images of one rule: a rebuilt engine must remember nothing about
 * the charges it was holding, and a reloaded engine must remember all of it.
 *
 * <p>Exits non-zero on any failure.
 */
public class EngineRebuildTests {

	static int failures = 0;

	static class Tank implements FuelSupply {
		boolean dry;
		int drawn;

		public boolean hasFuel() {
			return !dry;
		}

		public boolean consume(int amount) {
			if (dry)
				return false;
			drawn += amount;
			return true;
		}
	}

	static final OilSupply OIL = new OilSupply() {
		public LubricationState lubrication() {
			return LubricationState.NORMAL;
		}

		public boolean consume(int mb) {
			return true;
		}
	};

	static void check(String name, boolean ok, String detail) {
		System.out.printf("%s %-66s %s%n", ok ? "PASS" : "FAIL", name, detail);
		if (!ok)
			failures++;
	}

	static void tick(EngineState engine, int cylinders, Tank tank, float shaft, java.util.Random random) {
		float driven = Math.max(shaft, engine.getPublishedRpm());
		engine.tickRotation(driven, driven != 0.0F, shaft != 0.0F && engine.getPublishedRpm() < shaft);
		engine.tickSimulation(new EngineInputs(true, true, cylinders, (1 << cylinders) - 1, 0.5F, 0.0F,
			EngineTuning.MAX_RPM), tank, OIL, random);
	}

	static EngineState running(int cylinders, Tank tank, java.util.Random random) {
		EngineState engine = new EngineState();
		for (int i = 0; i < 400; i++)
			tick(engine, cylinders, tank, 48.0F, random);
		for (int i = 0; i < 400; i++)
			tick(engine, cylinders, tank, 0.0F, random);
		return engine;
	}

	/** Ticks on until every one of the wanted latches is set, or gives up. */
	static void untilHoldingACharge(EngineState engine, int cylinders, Tank tank, java.util.Random random) {
		for (int i = 0; i < 200 && engine.getArmedMask() == 0; i++)
			tick(engine, cylinders, tank, 0.0F, random);
	}

	static void haltForgetsEverything() {
		System.out.println("PART 1 - a rebuilt engine holds no charge\n");
		for (int cylinders = 1; cylinders <= 4; cylinders++) {
			java.util.Random random = new java.util.Random(70 + cylinders);
			Tank tank = new Tank();
			EngineState engine = running(cylinders, tank, random);
			boolean wasRunning = engine.getPhase() == EnginePhase.RUNNING;
			untilHoldingACharge(engine, cylinders, tank, random);
			boolean held = engine.getArmedMask() != 0;
			engine.halt();
			check("R" + cylinders + " halts completely", wasRunning && held && engine.getPhase() == EnginePhase.STOPPED
				&& engine.getSimulatedRpm() == 0.0F && engine.getPublishedRpm() == 0.0F
				&& engine.getPublishedCapacityFactor() == 0.0F && !engine.isActivelyGenerating()
				&& engine.getArmedMask() == 0 && engine.getActiveCylinderMask() == 0
				&& engine.getStartProgress() == 0, "running before " + wasRunning + ", charge held " + held);

			// Turned over with an empty tank: whatever it does now, it must do without
			// a charge drawn before it was taken apart.
			tank.dry = true;
			int[] before = engine.copyOfCombustionEventIds();
			boolean torque = false;
			for (int i = 0; i < 200; i++) {
				tick(engine, cylinders, tank, 32.0F, random);
				torque |= engine.isPowerStrokeActive();
			}
			check("R" + cylinders + " gives no free power stroke afterwards",
				!torque && Arrays.equals(before, engine.copyOfCombustionEventIds()), "motored 200 ticks, tank empty");
		}
	}

	static void haltMidPowerStroke() {
		System.out.println("\nPART 2 - halted in the middle of a power stroke\n");
		java.util.Random random = new java.util.Random(5);
		Tank tank = new Tank();
		EngineState engine = running(1, tank, random);
		for (int i = 0; i < 400 && !engine.isPowerStrokeActive(); i++)
			tick(engine, 1, tank, 0.0F, random);
		boolean burning = engine.isPowerStrokeActive();
		engine.halt();
		tank.dry = true;
		boolean torque = engine.isPowerStrokeActive();
		for (int i = 0; i < 10; i++) {
			tick(engine, 1, tank, 32.0F, random);
			torque |= engine.isPowerStrokeActive();
		}
		check("the burning charge goes out with the engine", burning && !torque, "burning before " + burning);
	}

	static void reloadKeepsEveryLatch() {
		System.out.println("\nPART 3 - a reloaded engine keeps the charges it was holding\n");
		for (int cylinders = 1; cylinders <= 4; cylinders++) {
			java.util.Random random = new java.util.Random(170 + cylinders);
			Tank tank = new Tank();
			EngineState engine = running(cylinders, tank, random);
			untilHoldingACharge(engine, cylinders, tank, random);
			int armed = engine.getArmedMask();
			long[] fired = engine.copyOfLastFiredCycles();

			EngineState loaded = new EngineState();
			loaded.restoreCycle(cylinders, (1 << cylinders) - 1, engine.getCycleIndex(),
				engine.getCycleAngleDegrees(), armed, fired);
			check("R" + cylinders + " restores its latches and firing keys", armed != 0
				&& loaded.getArmedMask() == armed && Arrays.equals(fired, loaded.copyOfLastFiredCycles())
				&& loaded.getCylinderCount() == cylinders && loaded.getCycleIndex() == engine.getCycleIndex()
				&& loaded.getCycleAngleDegrees() == engine.getCycleAngleDegrees(),
				"armed mask " + Integer.toBinaryString(armed));

			// Two of them, side by side, to show the reload costs no cylinder a beat.
			loaded.setPhase(engine.getPhase());
			loaded.setSimulatedRpm(engine.getSimulatedRpm());
			loaded.setTicksSinceCombustion(engine.copyOfTicksSinceCombustion());
			loaded.restoreAfterLoad(engine.isActivelyGenerating());
			int[] a = engine.copyOfCombustionEventIds();
			int[] b = loaded.copyOfCombustionEventIds();
			for (int i = 0; i < 200; i++) {
				tick(engine, cylinders, tank, 0.0F, random);
				tick(loaded, cylinders, tank, 0.0F, random);
			}
			int kept = 0;
			int reloaded = 0;
			for (int c = 0; c < cylinders; c++) {
				kept += engine.getCombustionEventId(c) - a[c];
				reloaded += loaded.getCombustionEventId(c) - b[c];
			}
			check("R" + cylinders + " fires as often as if it had never been saved", Math.abs(kept - reloaded) <= 1,
				kept + " / " + reloaded + " charges in 200 ticks");
		}
	}

	public static void main(String[] args) {
		haltForgetsEverything();
		haltMidPowerStroke();
		reloadKeepsEveryLatch();
		System.out.println(failures == 0 ? "\nall checks passed" : "\n" + failures + " FAILURES");
		System.exit(failures == 0 ? 0 : 1);
	}
}
