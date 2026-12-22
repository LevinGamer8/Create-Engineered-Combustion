package dev.engineeredcombustion.content.engine;

import java.util.Arrays;

/**
 * Whether every cylinder of an engine is really firing, judged from its real
 * combustion events and how far the crank has turned since.
 *
 * <p>The engine's own active-cylinder mask answers a different question. It is what
 * the stress network is told, so it holds on for a couple of cycles and moves
 * rarely; a cylinder that has just died is still in it. An ear notices the missing
 * beat at once, and this does too.
 *
 * <p>Measured in degrees and not in ticks, because "one cycle ago" is 23 ticks at
 * full throttle and 75 at idle. Pure: no Minecraft types, no timer.
 */
public final class CylinderFiringMonitor {

	/** One cycle, and a quarter for a client whose events arrive a tick or two late. */
	public static final float LAPSE_DEGREES = 720.0F * 1.25F;

	/**
	 * How long an engine has to have fired cleanly before it counts as steady. An
	 * engine that misses one beat in four must not switch voices four times a second.
	 */
	public static final float STEADY_DEGREES = 720.0F * 3.0F;

	private final float[] sinceFired = new float[EngineTuning.MAX_CYLINDERS];
	private float cleanFor;

	public CylinderFiringMonitor() {
		reset();
	}

	/** Nothing has fired yet, as far as this knows. */
	public void reset() {
		Arrays.fill(sinceFired, Float.POSITIVE_INFINITY);
		cleanFor = 0.0F;
	}

	/** One tick of rotation. Call once per tick, whatever the engine is doing. */
	public void tick(float mechanicalRpm, int cylinderCount) {
		float turned = Math.abs(EngineTuning.degreesPerTick(mechanicalRpm));
		for (int cylinder = 0; cylinder < sinceFired.length; cylinder++)
			sinceFired[cylinder] += turned;
		cleanFor = firingCount(cylinderCount) == cylinderCount && turned > 0.0F
			? Math.min(cleanFor + turned, STEADY_DEGREES)
			: 0.0F;
	}

	public void onCombustion(int cylinder) {
		if (cylinder >= 0 && cylinder < sinceFired.length)
			sinceFired[cylinder] = 0.0F;
	}

	public boolean isFiring(int cylinder) {
		return sinceFired[cylinder] <= LAPSE_DEGREES;
	}

	/** How many of the engine's cylinders fired within the last cycle. */
	public int firingCount(int cylinderCount) {
		int firing = 0;
		for (int cylinder = 0; cylinder < Math.min(cylinderCount, sinceFired.length); cylinder++)
			if (isFiring(cylinder))
				firing++;
		return firing;
	}

	/** Every cylinder firing, and not only just. */
	public boolean isSteady() {
		return cleanFor >= STEADY_DEGREES;
	}
}
