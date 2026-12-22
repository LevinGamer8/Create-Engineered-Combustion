package dev.engineeredcombustion.content.engine.thermal;

/**
 * The engine's view of its water cooling, in the manner of {@code FuelSupply} and
 * {@code OilSupply}: no Minecraft type, no idea what a radiator is.
 *
 * <p>{@link #conductance()} is what makes this extensible. A larger radiator, an
 * intercooler or a heat exchanger into somebody's boiler is another
 * implementation with another number, and the model does not change.
 */
public interface CoolantSupply {

	/** Whether there is a cooling circuit attached at all. */
	boolean installed();

	/** How full it is, {@code [0, 1]}. */
	float fill();

	/** What the circuit carries off when full, open and with its fan at rated speed. */
	default float conductance() {
		return ThermalTuning.RADIATOR_CONDUCTANCE;
	}

	/** Loses coolant to seepage or steam. Whatever is not there is not lost. */
	void lose(int millibuckets);

	/** An air-cooled engine. */
	CoolantSupply NONE = new CoolantSupply() {

		@Override
		public boolean installed() {
			return false;
		}

		@Override
		public float fill() {
			return 0.0F;
		}

		@Override
		public void lose(int millibuckets) {
		}
	};
}
