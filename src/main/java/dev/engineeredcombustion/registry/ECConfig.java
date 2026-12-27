package dev.engineeredcombustion.registry;

import dev.engineeredcombustion.content.engine.EngineTuning;

import net.neoforged.neoforge.common.ModConfigSpec;

/**
 * The balance values a server owner is most likely to want to change without
 * rebuilding the mod. Server config, so it is synchronised to clients and the
 * goggles show the same numbers the server uses.
 */
public final class ECConfig {

	public static final ModConfigSpec SERVER_SPEC;

	private static final ModConfigSpec.DoubleValue STRESS_CAPACITY_PER_RPM;
	private static final ModConfigSpec.IntValue COMBUSTIONS_PER_FUEL_MB;

	static {
		ModConfigSpec.Builder builder = new ModConfigSpec.Builder();
		builder.push("balance");
		STRESS_CAPACITY_PER_RPM = builder
			.comment("Stress capacity (SU) one healthy firing cylinder supplies per RPM.",
				"At 80 a single cylinder supplies 15360 SU at 192 RPM. Restart the world after changing it.")
			.defineInRange("stressCapacityPerRpm", EngineTuning.STRESS_CAPACITY_PER_RPM, 0.0D, 4096.0D);
		COMBUSTIONS_PER_FUEL_MB = builder
			.comment("Combustions one millibucket of gasoline pays for. Higher means lower fuel consumption.")
			.defineInRange("combustionsPerFuelMb", EngineTuning.COMBUSTIONS_PER_FUEL_MB, 1, 1000);
		builder.pop();
		SERVER_SPEC = builder.build();
	}

	private ECConfig() {
	}

	/** Create may ask for this outside a world, where no server config is loaded. */
	public static double stressCapacityPerRpm() {
		return SERVER_SPEC.isLoaded() ? STRESS_CAPACITY_PER_RPM.get() : EngineTuning.STRESS_CAPACITY_PER_RPM;
	}

	public static int combustionsPerFuelMb() {
		return SERVER_SPEC.isLoaded() ? COMBUSTIONS_PER_FUEL_MB.get() : EngineTuning.COMBUSTIONS_PER_FUEL_MB;
	}
}
