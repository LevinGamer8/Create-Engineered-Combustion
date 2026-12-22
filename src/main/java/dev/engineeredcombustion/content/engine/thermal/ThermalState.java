package dev.engineeredcombustion.content.engine.thermal;

/** The band an engine's temperature is in, for anything that has to put it in words. */
public enum ThermalState {

	/** Not warm yet. Runs normally, wears faster. */
	COLD("cold"),
	/** Where it wants to be. */
	NORMAL("normal"),
	/** Above normal. A warning, not a penalty. */
	HOT("hot"),
	/** Losing power, and wearing itself out. */
	OVERHEATING("overheating");

	private final String id;

	ThermalState(String id) {
		this.id = id;
	}

	public String getId() {
		return id;
	}

	/** Key root only; the mod id is prepended by the lang builder. */
	public String translationKey() {
		return "gui.thermal." + id;
	}

	public static ThermalState of(float celsius) {
		if (celsius < ThermalTuning.COLD_LIMIT_C)
			return COLD;
		if (celsius < ThermalTuning.HOT_LIMIT_C)
			return NORMAL;
		return celsius < ThermalTuning.OVERHEAT_LIMIT_C ? HOT : OVERHEATING;
	}
}
