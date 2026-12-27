package dev.engineeredcombustion.content.engine;

/**
 * Turns combustion charges into whole millibuckets.
 *
 * <p>A fluid tank only deals in whole millibuckets, and one per combustion made
 * a gasoline engine burn about twice what its power was worth. So a millibucket
 * is metered out over several charges: drawing one buys that many, and the ones
 * not burned yet are remembered here.
 *
 * <p>Nothing is ever free: a charge is only handed out after the millibucket
 * holding it has left the tank.
 */
public final class FuelMeter {

	/** Charges already drawn from the tank and not burned yet. */
	private int paidCharges;

	/** Millibuckets that must still leave the tank before {@code charges} can burn. */
	public int millibucketsNeeded(int charges, int chargesPerMillibucket) {
		int missing = charges - paidCharges;
		if (missing <= 0)
			return 0;
		int perMb = Math.max(1, chargesPerMillibucket);
		return (missing + perMb - 1) / perMb;
	}

	/** Records that {@code millibuckets} were drawn and {@code charges} burned. */
	public void burn(int charges, int millibuckets, int chargesPerMillibucket) {
		paidCharges = Math.max(0, paidCharges + millibuckets * Math.max(1, chargesPerMillibucket) - charges);
	}

	public int getPaidCharges() {
		return paidCharges;
	}

	public void setPaidCharges(int charges) {
		paidCharges = Math.max(0, charges);
	}
}
