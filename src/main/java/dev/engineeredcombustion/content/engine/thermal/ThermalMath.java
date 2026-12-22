package dev.engineeredcombustion.content.engine.thermal;

import dev.engineeredcombustion.content.engine.EngineTuning;

/** The temperature model as functions of its inputs. No state - see {@link EngineThermal}. */
public final class ThermalMath {

	private ThermalMath() {
	}

	// --- heat in ----------------------------------------------------------------

	/**
	 * How much one charge warms an engine of this size.
	 *
	 * @param strength what the charge was worth as torque, so a weak starting kick or
	 *        a charge lost past worn rings heats as little as it pushes
	 */
	public static float chargeHeat(float throttle, float loadFactor, float strength, int cylinderCount) {
		float fill = ThermalTuning.IDLE_FILL
			+ (1.0F - ThermalTuning.IDLE_FILL) * EngineTuning.clamp01(throttle);
		float load = 1.0F + ThermalTuning.LOAD_HEAT * EngineTuning.clamp01(loadFactor);
		return ThermalTuning.HEAT_PER_CHARGE_C * fill * load * Math.max(0.0F, strength)
			/ Math.max(1, cylinderCount);
	}

	/** Warming per tick from the friction the crank is fighting, whoever is turning it. */
	public static float frictionHeat(float frictionTorque, float mechanicalRpm) {
		return ThermalTuning.FRICTION_HEAT_PER_TORQUE_RPM_C * Math.max(0.0F, frictionTorque)
			* Math.abs(mechanicalRpm);
	}

	// --- heat out ---------------------------------------------------------------

	/** Degrees per tick lost to the air. Negative when the air is the warmer of the two. */
	public static float airLoss(float celsius, float ambient, float mechanicalRpm, int cylinderCount) {
		float difference = celsius - ambient;
		float flow = Math.min(1.5F, Math.abs(mechanicalRpm) / EngineTuning.RATED_CONTINUOUS_RPM);
		float coefficient = (ThermalTuning.STILL_AIR_LOSS + ThermalTuning.MOVING_AIR_LOSS * flow)
			* ThermalTuning.surfaceShare(cylinderCount);
		return coefficient * difference
			* (1.0F + Math.abs(difference) / ThermalTuning.CONVECTION_REFERENCE_C);
	}

	/** How far the thermostat is open, {@code [0, 1]}. */
	public static float thermostat(float celsius) {
		return EngineTuning.clamp01((celsius - ThermalTuning.THERMOSTAT_OPENS_C)
			/ (ThermalTuning.THERMOSTAT_OPEN_C - ThermalTuning.THERMOSTAT_OPENS_C));
	}

	/** Effect of the fill level on the circuit: full from a quarter up, none when empty. */
	public static float fillEffect(float fill) {
		return EngineTuning.clamp01(fill / ThermalTuning.COOLANT_FULL_EFFECT_FILL);
	}

	/** Degrees per tick lost through the radiator. Never warms the engine. */
	public static float radiatorLoss(float celsius, float ambient, float mechanicalRpm, int cylinderCount,
		float fill, float conductance) {
		float difference = celsius - ambient;
		if (difference <= 0.0F)
			return 0.0F;
		float fan = Math.min(1.0F, Math.abs(mechanicalRpm) / EngineTuning.RATED_CONTINUOUS_RPM);
		float airflow = ThermalTuning.RADIATOR_STILL_SHARE + (1.0F - ThermalTuning.RADIATOR_STILL_SHARE) * fan;
		return conductance * airflow * fillEffect(fill) * thermostat(celsius) * difference
			/ Math.max(1, cylinderCount);
	}

	// --- what it costs ------------------------------------------------------------

	/** How far into the overheating range, 0 at the limit and 1 at critical and beyond. */
	public static float overheat(float celsius) {
		return EngineTuning.clamp01((celsius - ThermalTuning.OVERHEAT_LIMIT_C)
			/ (ThermalTuning.CRITICAL_C - ThermalTuning.OVERHEAT_LIMIT_C));
	}

	/** What a charge is worth at this temperature, {@code [MIN_POWER_FACTOR, 1]}. */
	public static float powerFactor(float celsius) {
		return 1.0F - (1.0F - ThermalTuning.MIN_POWER_FACTOR) * overheat(celsius);
	}

	/** Wear multiplier for this temperature, 1 anywhere between cold and overheating. */
	public static float wearMultiplier(float celsius) {
		float cold = EngineTuning.clamp01((ThermalTuning.COLD_LIMIT_C - celsius)
			/ (ThermalTuning.COLD_LIMIT_C - ThermalTuning.FULLY_COLD_C));
		float hot = overheat(celsius);
		return 1.0F + ThermalTuning.COLD_WEAR * cold + ThermalTuning.HOT_WEAR * hot * hot;
	}

	/**
	 * Folds the thermal multiplier into the one for lubrication.
	 *
	 * <p>Added, not multiplied. Both describe the same failing oil film: a dry engine
	 * is already being destroyed a thousand times too fast, and that it is also cold
	 * does not double it.
	 */
	public static float combineWear(float lubricationMultiplier, float thermalMultiplier) {
		return lubricationMultiplier + Math.max(0.0F, thermalMultiplier - 1.0F);
	}

	/**
	 * Outside temperature for a biome.
	 *
	 * <pre>
	 * snowy plains 0.0 -> 4     plains 0.8 -> 20     desert 2.0 -> 38 (clamped)
	 * </pre>
	 */
	public static float ambientForBiome(float biomeTemperature, boolean ultraWarm) {
		if (ultraWarm)
			return 55.0F;
		return Math.min(38.0F, Math.max(-10.0F, 4.0F + 20.0F * biomeTemperature));
	}

	/** Comparator output for a temperature: 0 freezing, 12 exactly where overheating starts, 15 at critical. */
	public static int comparator(float celsius) {
		return Math.min(15, Math.max(0, Math.round(celsius / ThermalTuning.CRITICAL_C * 15.0F)));
	}
}
