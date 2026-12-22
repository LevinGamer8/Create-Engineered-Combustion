package dev.engineeredcombustion.content.engine.thermal;

/**
 * One engine's temperature.
 *
 * <p>One number for the whole engine, in degrees Celsius. Per-cylinder
 * temperatures would be more detail than any consequence in this mod could show,
 * and the castings are bolted together: a dead cylinder already shows up here as
 * heat the engine does not make.
 *
 * <p>Driven only from {@code EngineState#tickSimulation}, from things that really
 * happened in that tick - the charges that burned and the friction torque the crank
 * actually fought. There is no second estimate of either.
 */
public final class EngineThermal {

	/** Not known yet: a new engine, or one saved before temperatures existed. */
	private float celsius = Float.NaN;
	private float ambient = Float.NaN;
	/** Fractions of a millibucket on their way out of the radiator. */
	private float coolantDebt;
	private boolean waterCooled;

	/**
	 * One tick.
	 *
	 * @param ambientCelsius outside temperature, or NaN to hold the engine at its
	 *        operating temperature - an engine on a bench, with no climate around it
	 * @param chargeHeat degrees gained from the charges that burned this tick
	 */
	public void tick(float ambientCelsius, float chargeHeat, float frictionTorque, float mechanicalRpm,
		int cylinderCount, CoolantSupply coolant) {
		if (Float.isNaN(ambientCelsius)) {
			celsius = ThermalTuning.OPERATING_C;
			ambient = ThermalTuning.OPERATING_C;
			waterCooled = false;
			return;
		}
		ambient = ambientCelsius;
		if (Float.isNaN(celsius))
			celsius = ambientCelsius;

		waterCooled = coolant.installed();
		float fill = waterCooled ? coolant.fill() : 0.0F;
		float next = celsius + chargeHeat + ThermalMath.frictionHeat(frictionTorque, mechanicalRpm)
			- ThermalMath.airLoss(celsius, ambientCelsius, mechanicalRpm, cylinderCount);
		if (fill > 0.0F)
			next -= ThermalMath.radiatorLoss(celsius, ambientCelsius, mechanicalRpm, cylinderCount, fill,
				coolant.conductance());
		celsius = Math.min(next, ThermalTuning.MAX_C);

		if (fill > 0.0F)
			loseCoolant(coolant);
	}

	private void loseCoolant(CoolantSupply coolant) {
		if (isBoiling())
			coolantDebt += ThermalTuning.COOLANT_BOIL_PER_TICK_MB;
		else if (celsius >= ThermalTuning.THERMOSTAT_OPENS_C)
			coolantDebt += ThermalTuning.COOLANT_SEEP_PER_TICK_MB;
		if (coolantDebt < 1.0F)
			return;
		int whole = (int) coolantDebt;
		coolantDebt -= whole;
		coolant.lose(whole);
	}

	/**
	 * Cools a standing engine for time that passed while nobody was simulating it.
	 *
	 * <p>In steps rather than in closed form, because the loss is not linear, and
	 * coarse ones: the model is so slow that ten seconds at a time is indistinguishable
	 * from a tick at a time.
	 */
	public void coolStanding(long ticks, float ambientCelsius, int cylinderCount) {
		if (Float.isNaN(celsius) || Float.isNaN(ambientCelsius) || ticks <= 0L)
			return;
		int step = 200;
		long steps = Math.min(ticks / step, 360L);
		for (long i = 0; i < steps; i++)
			celsius -= step * ThermalMath.airLoss(celsius, ambientCelsius, 0.0F, cylinderCount);
		if (ticks / step > steps)
			celsius = ambientCelsius;
	}

	/** Current temperature; the operating temperature while it is not known. */
	public float getCelsius() {
		return Float.isNaN(celsius) ? ThermalTuning.OPERATING_C : celsius;
	}

	public boolean isKnown() {
		return !Float.isNaN(celsius);
	}

	public float getAmbientCelsius() {
		return Float.isNaN(ambient) ? getCelsius() : ambient;
	}

	public ThermalState getState() {
		return ThermalState.of(getCelsius());
	}

	/** Whether a cooling circuit is attached, full or not. */
	public boolean isWaterCooled() {
		return waterCooled;
	}

	/** Whether coolant in this engine would be turning to steam. */
	public boolean isBoiling() {
		return getCelsius() >= ThermalTuning.COOLANT_BOILS_C;
	}

	public float powerFactor() {
		return ThermalMath.powerFactor(getCelsius());
	}

	public float wearMultiplier() {
		return ThermalMath.wearMultiplier(getCelsius());
	}

	/** Restores a saved or synchronised temperature. NaN for "not known". */
	public void setCelsius(float celsius) {
		this.celsius = Float.isNaN(celsius) ? Float.NaN
			: Math.min(ThermalTuning.MAX_C, Math.max(-50.0F, celsius));
	}
}
