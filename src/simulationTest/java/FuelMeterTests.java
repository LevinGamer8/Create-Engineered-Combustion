import dev.engineeredcombustion.content.engine.FuelMeter;

/** Checks that metering charges out of whole millibuckets neither loses nor invents fuel. */
public class FuelMeterTests {

	static int failures = 0;

	static void check(String name, boolean passed, String detail) {
		System.out.printf("%s %-55s %s%n", passed ? "PASS" : "FAIL", name, detail);
		if (!passed)
			failures++;
	}

	/** Burns single charges until the tank cannot pay for the next one. */
	static int chargesFrom(int millibuckets, int perMb) {
		FuelMeter meter = new FuelMeter();
		int burned = 0;
		while (true) {
			int needed = meter.millibucketsNeeded(1, perMb);
			if (needed > millibuckets)
				return burned;
			millibuckets -= needed;
			meter.burn(1, needed, perMb);
			burned++;
		}
	}

	public static void main(String[] args) {
		for (int perMb : new int[] { 1, 2, 3, 7 }) {
			int burned = chargesFrom(1000, perMb);
			check("1000 mB at " + perMb + " per mB burns exactly that much", burned == 1000 * perMb,
				burned + " combustions");
		}
		check("an empty tank burns nothing", chargesFrom(0, 2) == 0, "");

		FuelMeter saved = new FuelMeter();
		saved.burn(1, 1, 2);
		FuelMeter loaded = new FuelMeter();
		loaded.setPaidCharges(saved.getPaidCharges());
		check("a paid charge survives a reload", loaded.millibucketsNeeded(1, 2) == 0, "");
		check("a corrupt negative value is not a debt",
			chargesAfterNegative() == 1, "");

		System.out.println(failures == 0 ? "\nall checks passed" : "\n" + failures + " FAILED");
		if (failures > 0)
			System.exit(1);
	}

	static int chargesAfterNegative() {
		FuelMeter meter = new FuelMeter();
		meter.setPaidCharges(-5);
		return meter.millibucketsNeeded(1, 2);
	}
}
