package dev.engineeredcombustion.config;

import net.neoforged.neoforge.common.ModConfigSpec;

/** What a player may choose for themselves. Nothing here changes an engine. */
public final class ECClientConfig {

	private static final ModConfigSpec.BooleanValue RECORDED_INLINE_FOUR;

	public static final ModConfigSpec SPEC;

	static {
		ModConfigSpec.Builder builder = new ModConfigSpec.Builder();
		RECORDED_INLINE_FOUR = builder
			.comment("Experimental: a healthy, running inline-4 is voiced by recordings of a real four-cylinder",
				"engine instead of by one sound per combustion. An engine that misfires, is worn out or is only",
				"being turned always keeps the normal sound, so the recording can never hide a fault.")
			.translation("engineered_combustion.configuration.recordedInlineFour")
			.define("recordedInlineFour", false);
		SPEC = builder.build();
	}

	private ECClientConfig() {
	}

	/** False until the file has been read, which is after the first sounds could be asked for. */
	public static boolean recordedInlineFour() {
		return SPEC.isLoaded() && RECORDED_INLINE_FOUR.get();
	}
}
