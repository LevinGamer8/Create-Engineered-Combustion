package dev.engineeredcombustion.content.fuel;

import net.neoforged.neoforge.fluids.FluidStack;

/**
 * What a radiator accepts. Membership is a tag, like {@link EngineFuel} and
 * {@link EngineLubricant}; as shipped that means water.
 */
public final class EngineCoolant {

	private EngineCoolant() {
	}

	public static boolean isValidCoolant(FluidStack stack) {
		return !stack.isEmpty() && stack.getFluid()
			.defaultFluidState()
			.is(ECFluidTags.COOLANT);
	}
}
