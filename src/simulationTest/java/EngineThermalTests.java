import dev.engineeredcombustion.content.engine.EngineInputs;
import dev.engineeredcombustion.content.engine.EnginePhase;
import dev.engineeredcombustion.content.engine.EngineState;
import dev.engineeredcombustion.content.engine.EngineTuning;
import dev.engineeredcombustion.content.engine.EngineWearInputs;
import dev.engineeredcombustion.content.engine.EngineWearMath;
import dev.engineeredcombustion.content.engine.FuelSupply;
import dev.engineeredcombustion.content.engine.LubricationState;
import dev.engineeredcombustion.content.engine.OilSupply;
import dev.engineeredcombustion.content.engine.thermal.CoolantSupply;
import dev.engineeredcombustion.content.engine.thermal.ThermalMath;
import dev.engineeredcombustion.content.engine.thermal.ThermalState;
import dev.engineeredcombustion.content.engine.thermal.ThermalTuning;

/**
 * Milestone 16 - temperature and cooling.
 *
 * <p>Every temperature here is one a real simulated engine reached by burning real
 * charges; nothing is computed from the constants it is meant to check.
 *
 * <p>Exits non-zero on any failure.
 */
public class EngineThermalTests {

	static final int MINUTE = 1200;
	static final float PLAINS = 20.0F;

	static int failures = 0;

	static class Tank implements FuelSupply {
		boolean dry;

		public boolean hasFuel() {
			return !dry;
		}

		public boolean consume(int amount) {
			return !dry;
		}
	}

	static class Sump implements OilSupply {
		LubricationState state = LubricationState.NORMAL;

		public LubricationState lubrication() {
			return state;
		}

		public boolean consume(int mb) {
			return true;
		}
	}

	static class Radiator implements CoolantSupply {
		int mb = ThermalTuning.COOLANT_CAPACITY_MB;

		public boolean installed() {
			return true;
		}

		public float fill() {
			return (float) mb / ThermalTuning.COOLANT_CAPACITY_MB;
		}

		public void lose(int millibuckets) {
			mb = Math.max(0, mb - millibuckets);
		}
	}

	static class Rig {
		final EngineState state = new EngineState();
		final Tank tank = new Tank();
		final Sump sump = new Sump();
		final java.util.Random random;
		final int cylinders;
		CoolantSupply coolant = CoolantSupply.NONE;
		EngineWearInputs wear = EngineWearInputs.PRISTINE;
		float throttle;
		float load;
		float ambient = PLAINS;
		float external;
		int plugs;
		boolean ignition = true;

		Rig(int cylinders) {
			this.cylinders = cylinders;
			plugs = (1 << cylinders) - 1;
			random = new java.util.Random(300 + cylinders);
		}

		Rig at(float throttle, float load) {
			this.throttle = throttle;
			this.load = load;
			return this;
		}

		Rig cooled() {
			coolant = new Radiator();
			return this;
		}

		Rig in(float ambient) {
			this.ambient = ambient;
			return this;
		}

		void run(int ticks) {
			for (int i = 0; i < ticks; i++) {
				float published = state.getPublishedRpm();
				float shaft = Math.max(external, published);
				state.tickRotation(shaft, shaft != 0.0F, external > published);
				state.tickSimulation(new EngineInputs(true, ignition, cylinders, plugs, throttle, load,
					EngineTuning.MAX_RPM, wear, true, ambient), tank, sump, coolant, random);
			}
		}

		/** Cranked until it catches. */
		Rig started() {
			external = 48.0F;
			run(200);
			external = 0.0F;
			run(200);
			return this;
		}

		/** Run until it has long since stopped changing. */
		float settled() {
			started();
			run(20 * MINUTE);
			return temperature();
		}

		float temperature() {
			return state.getThermal()
				.getCelsius();
		}
	}

	static void check(String name, boolean ok, String detail) {
		System.out.printf("%s %-66s %s%n", ok ? "PASS" : "FAIL", name, detail);
		if (!ok)
			failures++;
	}

	static void between(String name, float value, float low, float high) {
		check(name, value >= low && value <= high, String.format("%.1f, wanted %.0f to %.0f", value, low, high));
	}

	// ---------------------------------------------------------------------------

	static void whereEnginesSettle() {
		System.out.println("PART 1 - where engines settle, 20 degrees outside\n");
		between("R1 idling is warm, not hot", new Rig(1).settled(), 58, 75);
		between("R1 flat out under full load needs no radiator", new Rig(1).at(1, 1).settled(), 95, 110);
		between("R2 flat out stays short of overheating", new Rig(2).at(1, 1).settled(), 103, 115);
		between("R3 flat out overheats a little", new Rig(3).at(1, 1).settled(), 115, 126);
		between("R4 flat out overheats", new Rig(4).at(1, 1).settled(), 122, 138);
		between("R4 at half throttle and half load does not", new Rig(4).at(0.5F, 0.5F).settled(), 85, 114);
		between("R4 idling is at home", new Rig(4).settled(), 58, 90);
		for (int cylinders = 1; cylinders <= 4; cylinders++)
			between("R" + cylinders + " flat out with a radiator", new Rig(cylinders).at(1, 1)
				.cooled()
				.settled(), 78, 98);
		between("R4 flat out with a radiator, in the desert", new Rig(4).at(1, 1)
			.cooled()
			.in(38)
			.settled(), 85, 108);
	}

	static void warmingUpAndCoolingDown() {
		System.out.println("\nPART 2 - warming up and cooling down\n");
		Rig rig = new Rig(1).at(0.3F, 0.3F)
			.started();
		check("starts cold", rig.state.getThermal()
			.getState() == ThermalState.COLD, String.format("%.1f degrees", rig.temperature()));
		int seconds = 0;
		while (rig.temperature() < ThermalTuning.COLD_LIMIT_C && seconds < 1200) {
			rig.run(20);
			seconds++;
		}
		between("seconds until it is warm", seconds, 20, 240);

		Rig water = new Rig(1).at(0.3F, 0.3F)
			.cooled()
			.started();
		int cooledSeconds = 0;
		while (water.temperature() < ThermalTuning.COLD_LIMIT_C && cooledSeconds < 1200) {
			water.run(20);
			cooledSeconds++;
		}
		check("the thermostat keeps a radiator out of the warm-up", Math.abs(cooledSeconds - seconds) <= 1,
			seconds + " s without, " + cooledSeconds + " s with");

		rig.run(20 * MINUTE);
		float hot = rig.temperature();
		rig.ignition = false;
		rig.run(MINUTE);
		float after = rig.temperature();
		rig.run(20 * MINUTE);
		check("switched off, it cools slowly", after < hot && after > PLAINS + 15 && rig.state.getPhase()
			== EnginePhase.STOPPED, String.format("%.1f -> %.1f in a minute", hot, after));
		between("and ends up as cold as the day", rig.temperature(), 19.5F, 24);

		rig.state.getThermal()
			.setCelsius(100);
		rig.run(6000);
		float ticked = rig.temperature();
		rig.state.getThermal()
			.setCelsius(100);
		rig.state.getThermal()
			.coolStanding(6000, PLAINS, 1);
		check("time spent unloaded cools as much as time spent watched",
			Math.abs(ticked - rig.temperature()) < 1.0F, String.format("%.2f / %.2f", ticked, rig.temperature()));
		rig.state.getThermal()
			.coolStanding(Long.MAX_VALUE / 2, PLAINS, 1);
		check("a year unloaded is cheap, and cold", Math.abs(rig.temperature() - PLAINS) < 0.01F, "");
	}

	static void whereHeatComesFrom() {
		System.out.println("\nPART 3 - heat comes from what really happened\n");
		Rig motored = new Rig(4);
		motored.tank.dry = true;
		motored.external = 192.0F;
		motored.run(20 * MINUTE);
		float full = new Rig(4).at(1, 0)
			.settled();
		check("a dead engine being spun warms by friction alone", motored.temperature() > PLAINS + 5
			&& motored.temperature() < full - 25, String.format("%.1f against %.1f firing", motored.temperature(),
				full));

		Rig three = new Rig(4).at(1, 0);
		three.plugs = 0b0111;
		check("a dead cylinder makes no heat", three.settled() < full - 4,
			String.format("%.1f on three, %.1f on four", three.temperature(), full));

		// Both motored, so both at the same speed: under its own power a dry engine
		// sags, fires less often and hides half of the difference.
		Rig oiled = new Rig(4);
		Rig dry = new Rig(4);
		dry.sump.state = LubricationState.DRY;
		for (Rig rig : new Rig[] { oiled, dry }) {
			rig.tank.dry = true;
			rig.external = 128.0F;
			rig.run(20 * MINUTE);
		}
		check("a dry engine runs hotter", dry.temperature() > oiled.temperature() + 20,
			String.format("%.1f dry, %.1f oiled", dry.temperature(), oiled.temperature()));

		float free = new Rig(1).at(1, 0)
			.settled();
		float loaded = new Rig(1).at(1, 1)
			.settled();
		check("load makes heat", loaded > free + 5, String.format("%.1f loaded, %.1f free", loaded, free));
		check("a cold day makes a cooler engine", new Rig(1).at(1, 1)
			.in(-10)
			.settled() < loaded - 8, "");
	}

	static void whatOverheatingCosts() {
		System.out.println("\nPART 4 - what the wrong temperature costs\n");
		Rig hot = new Rig(4).at(1, 1);
		hot.settled();
		Rig cool = new Rig(4).at(1, 1)
			.cooled();
		cool.settled();
		float weak = hot.state.getPublishedCapacityFactor();
		float strong = cool.state.getPublishedCapacityFactor();
		check("an overheated R4 gives less Stress Capacity", weak < strong - 0.2F && strong == 4.0F,
			String.format("%.2f against %.2f cylinders", weak, strong));
		check("but it keeps running", hot.state.getPhase() == EnginePhase.RUNNING && weak >= 4 * 0.6F - 0.01F,
			hot.state.getPhase() + String.format(" at %.1f degrees", hot.temperature()));

		float normal = EngineWearMath.bearingWearPerRevolution(LubricationState.NORMAL, 192, 1);
		float overheated = EngineWearMath.bearingWearPerRevolution(LubricationState.NORMAL, 192, 1,
			hot.state.getThermal()
				.wearMultiplier());
		check("and wears out several times faster", overheated > 3 * normal && overheated < 40 * normal,
			String.format("%.1f times", overheated / normal));
		check("a cold engine wears faster too, but not much",
			ThermalMath.wearMultiplier(-10) == 1 + ThermalTuning.COLD_WEAR && ThermalMath.wearMultiplier(55) == 1,
			"");
		check("a warm engine wears exactly as it did before temperatures", ThermalMath.wearMultiplier(90) == 1.0F
			&& ThermalMath.powerFactor(90) == 1.0F
			&& EngineWearMath.bearingWearPerRevolution(LubricationState.LOW, 150, 0.4F) == EngineWearMath
				.bearingWearPerRevolution(LubricationState.LOW, 150, 0.4F, 1), "");
		float dry = EngineWearMath.lubricationWearMultiplier(LubricationState.DRY);
		check("cold does not multiply what running dry already does", ThermalMath.combineWear(dry, 2.5F) < dry * 1.01F,
			"");

		float lastPower = 1;
		float lastWear = 1;
		boolean monotone = true;
		for (float c = 60; c < 260; c += 0.25F) {
			monotone &= ThermalMath.powerFactor(c) <= lastPower && ThermalMath.wearMultiplier(c) >= lastWear
				&& lastPower - ThermalMath.powerFactor(c) < 0.01F;
			lastPower = ThermalMath.powerFactor(c);
			lastWear = ThermalMath.wearMultiplier(c);
		}
		check("hotter is never better, and never a cliff", monotone && lastPower == ThermalTuning.MIN_POWER_FACTOR, "");
	}

	static void coolant() {
		System.out.println("\nPART 5 - the cooling circuit\n");
		Rig rig = new Rig(4).at(1, 1)
			.cooled();
		Radiator radiator = (Radiator) rig.coolant;
		rig.settled();
		int lost = ThermalTuning.COOLANT_CAPACITY_MB - radiator.mb;
		check("a healthy circuit hardly loses anything", lost > 0 && lost < 40, lost + " mB in 20 minutes");

		radiator.mb = 100;
		rig.run(5 * MINUTE);
		check("a nearly empty radiator cools worse", rig.temperature() > 93,
			String.format("%.1f degrees on %d mB", rig.temperature(), radiator.mb));
		radiator.mb = 0;
		rig.run(20 * MINUTE);
		check("an empty one not at all", Math.abs(rig.temperature() - new Rig(4).at(1, 1)
			.settled()) < 2, String.format("%.1f degrees", rig.temperature()));

		radiator.mb = ThermalTuning.COOLANT_CAPACITY_MB;
		rig.run(MINUTE / 4);
		check("refilling a boiling engine costs some of it as steam",
			radiator.mb < ThermalTuning.COOLANT_CAPACITY_MB, radiator.mb + " mB left after 15 s");
		rig.run(5 * MINUTE);
		check("and then saves the engine", rig.temperature() < 100 && radiator.mb > 500,
			String.format("%.1f degrees, %d mB", rig.temperature(), radiator.mb));
	}

	static void edgeCases() {
		System.out.println("\nPART 6 - edge cases\n");
		Rig bench = new Rig(2).in(EngineInputs.ON_THE_BENCH)
			.at(1, 1);
		bench.settled();
		check("an engine with no climate sits at its operating temperature",
			bench.temperature() == ThermalTuning.OPERATING_C && bench.state.getPublishedCapacityFactor() == 2.0F, "");

		Rig fresh = new Rig(1).in(5);
		check("a new engine does not know its temperature", !fresh.state.getThermal()
			.isKnown(), "");
		fresh.run(1);
		check("and takes the air's on its first tick", Math.abs(fresh.temperature() - 5) < 0.01F,
			String.format("%.2f", fresh.temperature()));

		fresh.state.getThermal()
			.setCelsius(1.0E9F);
		check("a damaged save cannot make a sun", fresh.temperature() == ThermalTuning.MAX_C, "");
		fresh.run(200);
		check("and cooling from there is stable", fresh.temperature() < ThermalTuning.MAX_C
			&& fresh.temperature() > 5, String.format("%.1f", fresh.temperature()));

		Rig halted = new Rig(4).at(1, 1);
		halted.settled();
		float before = halted.temperature();
		halted.state.halt();
		check("taking an engine apart does not cool it", halted.temperature() == before, "");

		Rig overdriven = new Rig(4).at(1, 1);
		overdriven.external = 256.0F;
		overdriven.sump.state = LubricationState.DRY;
		overdriven.run(20 * MINUTE);
		check("the worst treatment possible stays finite", overdriven.temperature() <= ThermalTuning.MAX_C
			&& overdriven.temperature() > ThermalTuning.OVERHEAT_LIMIT_C,
			String.format("%.1f degrees, dry at 256 RPM", overdriven.temperature()));

		check("biomes: snow is cold, desert is hot, the Nether hotter",
			ThermalMath.ambientForBiome(0.0F, false) < ThermalMath.ambientForBiome(0.8F, false)
				&& ThermalMath.ambientForBiome(0.8F, false) == 20.0F
				&& ThermalMath.ambientForBiome(2.0F, false) < ThermalMath.ambientForBiome(2.0F, true), "");
		check("comparator spans 0 to 15", ThermalMath.comparator(-10) == 0 && ThermalMath.comparator(150) == 15
			&& ThermalMath.comparator(90) == 9, "90 degrees reads " + ThermalMath.comparator(90));
	}

	public static void main(String[] args) {
		whereEnginesSettle();
		warmingUpAndCoolingDown();
		whereHeatComesFrom();
		whatOverheatingCosts();
		coolant();
		edgeCases();
		System.out.println(failures == 0 ? "\nall checks passed" : "\n" + failures + " FAILURES");
		System.exit(failures == 0 ? 0 : 1);
	}
}
