package dev.engineeredcombustion.content.engine;

/**
 * How an engine's size, load and condition colour the sounds it is already making.
 *
 * <p>Mixing only. When something is heard is decided by the real combustion events
 * and nowhere else, so a cylinder that does not fire is silent and a motored engine
 * has no combustion in it, whatever these figures say. Nothing here is read by the
 * simulation. Pure, and covered by {@code EngineVoiceTests}.
 */
public final class EngineVoice {

	/** Pitch of one charge by engine size: a single is a big lazy lump, a four is crisp. */
	private static final float[] LAYOUT_PITCH = { 0.86F, 0.93F, 1.0F, 1.07F };

	/** Loudness of one charge by engine size, so more cylinders sound fuller and not just louder. */
	private static final float[] LAYOUT_PULSE_GAIN = { 1.0F, 0.95F, 0.9F, 0.86F };

	/** Two pipes are never quite the same length: what makes the firing order audible. */
	private static final float[] CYLINDER_PITCH = { 1.0F, 0.975F, 1.02F, 0.988F };

	/** Level of the induction and gear growl of an engine at full throttle under full load. */
	public static final float LOAD_LAYER_VOLUME = 0.34F;

	/** Share of the way to its target a loop's pitch goes per tick: about a third of a second. */
	public static final float PITCH_SMOOTHING = 0.25F;

	private EngineVoice() {
	}

	private static float of(float[] table, int index) {
		return table[Math.max(0, Math.min(table.length - 1, index))];
	}

	/** Multiplier on the pitch of one charge burning in one particular cylinder. */
	public static float pulsePitch(int cylinderCount, int cylinder, float load, float compression) {
		return of(LAYOUT_PITCH, cylinderCount - 1) * of(CYLINDER_PITCH, cylinder)
			// Labouring: a fuller charge burns longer and lower.
			* (1.0F - 0.06F * EngineTuning.clamp01(load))
			// And one that leaks past its rings cracks thin.
			* (1.0F + 0.10F * leak(compression));
	}

	/** Multiplier on the loudness of one charge: harder work is louder, a worn bore weaker. */
	public static float pulseGain(int cylinderCount, float throttle, float load, float compression) {
		float effort = 0.4F * EngineTuning.clamp01(throttle) + 0.6F * EngineTuning.clamp01(load);
		return of(LAYOUT_PULSE_GAIN, cylinderCount - 1) * (0.82F + 0.38F * effort) * (1.0F - 0.55F * leak(compression));
	}

	/** How uneven one charge sounds against the next. Worn bores do not burn alike twice. */
	public static float pulseUnevenness(float compression) {
		return 1.0F + 2.0F * leak(compression);
	}

	private static float leak(float compression) {
		return 1.0F - EngineTuning.clamp01(compression);
	}

	/** Multiplier on the mechanical bed: more machine, more noise, and worn bearings are heard. */
	public static float mechanicalGain(int cylinderCount, float load, float bearingRoughness) {
		return (0.88F + 0.06F * Math.max(1, Math.min(cylinderCount, EngineTuning.MAX_CYLINDERS)))
			* (1.0F + 0.15F * EngineTuning.clamp01(load)) * (1.0F + 0.45F * EngineTuning.clamp01(bearingRoughness));
	}

	/** Multiplier on the mechanical bed's pitch: a single turns over heavily, a four hums. */
	public static float mechanicalPitch(int cylinderCount) {
		return 0.92F + 0.04F * Math.max(0, Math.min(cylinderCount, EngineTuning.MAX_CYLINDERS) - 1);
	}

	/**
	 * Level of the load layer: air going in and gears being leant on.
	 *
	 * <p>Scaled by the cylinders that are firing, so it is zero for an engine that is
	 * only being turned, and thins out with every one that drops off.
	 */
	public static float loadLayerVolume(int firing, int cylinderCount, float throttle, float load) {
		if (firing <= 0 || cylinderCount <= 0)
			return 0.0F;
		float effort = 0.35F * EngineTuning.clamp01(throttle) + 0.65F * EngineTuning.clamp01(load);
		return LOAD_LAYER_VOLUME * effort * Math.min(firing, cylinderCount) / cylinderCount;
	}

	/** One tick of a loop's pitch towards where it should be. */
	public static float approachPitch(float current, float target) {
		return current + (target - current) * PITCH_SMOOTHING;
	}
}
