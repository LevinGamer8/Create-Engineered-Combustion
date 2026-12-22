package dev.engineeredcombustion.content.engine.thermal;

import dev.engineeredcombustion.content.engine.EngineTuning;

/**
 * Every constant of the temperature model, in one place.
 *
 * <p>Pure arithmetic, no Minecraft types, like the rest of the simulation. The
 * numbers are balance, not measurements: they are chosen so that the engines the
 * mod can build land where the comments below say they land, and
 * {@code EngineThermalTests} holds them to it.
 *
 * <pre>
 * at 20 degrees outside, air cooled     idle     full throttle and full load
 *   inline-1                            ~ 64     ~ 105   hot, but fine for good
 *   inline-2                                     ~ 113   on the edge
 *   inline-3                                     ~ 122   overheats slowly
 *   inline-4                                     ~ 131   overheats
 * any of them with a filled radiator             ~  90
 * </pre>
 *
 * <p>That table is the design. A small engine never needs a radiator, a big one
 * worked hard wants one, and nothing is ever forbidden for lack of it.
 */
public final class ThermalTuning {

	private ThermalTuning() {
	}

	// --- where the thresholds are --------------------------------------------

	/** Below this the engine counts as cold: oil thick, clearances wrong. */
	public static final float COLD_LIMIT_C = 55.0F;
	/** At or below this the cold-running wear penalty is at its worst. */
	public static final float FULLY_COLD_C = 10.0F;
	/** Above this the goggles say the engine is hot. No penalty yet - a warning. */
	public static final float HOT_LIMIT_C = 100.0F;
	/** Above this the engine is overheating and starts to pay for it. */
	public static final float OVERHEAT_LIMIT_C = 115.0F;
	/** Where the overheating penalties reach their full size. */
	public static final float CRITICAL_C = 150.0F;
	/** Nothing the model can be asked for takes an engine past this. */
	public static final float MAX_C = 250.0F;
	/** Nominal working temperature; what an engine without a thermal environment is held at. */
	public static final float OPERATING_C = 90.0F;


	// --- heat in --------------------------------------------------------------

	/**
	 * Warming of an inline-1 from one full charge, in degrees.
	 *
	 * <p>Per charge that <i>actually burned</i>. A dead cylinder makes no heat and a
	 * motored engine makes none from combustion at all, without either being a case
	 * anybody had to write.
	 */
	public static final float HEAT_PER_CHARGE_C = 1.1F;
	/** Share of a full charge an engine draws with its throttle shut. */
	public static final float IDLE_FILL = 0.75F;
	/** Extra heat rejected by a charge burned at full load. */
	public static final float LOAD_HEAT = 0.30F;
	/**
	 * Warming per tick, per unit of friction torque per RPM - the work the friction
	 * term takes out of the crank has to go somewhere. About a quarter of the total
	 * in a healthy engine at full speed; three times that in a dry one.
	 */
	public static final float FRICTION_HEAT_PER_TORQUE_RPM_C = 0.033F
		/ (EngineTuning.frictionTorqueAt(EngineTuning.RATED_CONTINUOUS_RPM) * EngineTuning.RATED_CONTINUOUS_RPM);

	// --- heat out, to the air --------------------------------------------------

	/** Share of the temperature difference a stationary inline-1 loses per tick. */
	public static final float STILL_AIR_LOSS = 2.5E-4F;
	/** The same, added by the flywheel moving air over the fins at rated speed. */
	public static final float MOVING_AIR_LOSS = 4.6E-4F;
	/**
	 * Fins work better the hotter they are, because hot air rises off them. This is
	 * the difference at which they work twice as well as in the limit of none.
	 */
	public static final float CONVECTION_REFERENCE_C = 60.0F;
	/** Fin surface per unit of iron, by cylinder count: the ones in the middle see no air. */
	private static final float[] SURFACE_SHARE = { 1.0F, 0.88F, 0.77F, 0.66F };

	// --- heat out, to the water ------------------------------------------------

	/** Heat a full radiator with its fan at rated speed carries off, in inline-1 units. */
	public static final float RADIATOR_CONDUCTANCE = 4.5E-3F;
	/** Share of that which is left with the crankshaft, and so the fan, standing still. */
	public static final float RADIATOR_STILL_SHARE = 0.25F;
	/** The thermostat starts to open here, so a radiator does not stop an engine warming up... */
	public static final float THERMOSTAT_OPENS_C = 80.0F;
	/** ...and is fully open here. */
	public static final float THERMOSTAT_OPEN_C = 92.0F;
	/** Below this fill the pump starts drawing air and the circuit loses effect. */
	public static final float COOLANT_FULL_EFFECT_FILL = 0.25F;

	/** Capacity of the radiator. */
	public static final int COOLANT_CAPACITY_MB = 1000;
	/** Coolant lost through a warm, sealed circuit, in mB per tick: a bucket in some 17 hours. */
	public static final float COOLANT_SEEP_PER_TICK_MB = 1.0F / 1200.0F;
	/** Above this the coolant boils... */
	public static final float COOLANT_BOILS_C = 108.0F;
	/** ...and is lost at this rate, in mB per tick: a full radiator in under three minutes. */
	public static final float COOLANT_BOIL_PER_TICK_MB = 0.3F;

	// --- what temperature costs ------------------------------------------------

	/** Power left at {@link #CRITICAL_C}. Never zero: an overheated engine is weak, not off. */
	public static final float MIN_POWER_FACTOR = 0.6F;
	/** Extra wear of a fully cold engine: 1.5 means two and a half times the normal rate. */
	public static final float COLD_WEAR = 1.5F;
	/** Extra wear at {@link #CRITICAL_C}. Quadratic, so just over the limit is nearly free. */
	public static final float HOT_WEAR = 80.0F;

	/** Largest step the client is ever behind by while the engine stands. */
	public static final float SYNC_QUANTUM_C = 5.0F;

	/** Fraction of the fin surface an engine of this size has for its mass. */
	public static float surfaceShare(int cylinderCount) {
		return SURFACE_SHARE[Math.min(Math.max(cylinderCount, 1), SURFACE_SHARE.length) - 1];
	}
}
