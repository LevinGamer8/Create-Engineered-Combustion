package dev.engineeredcombustion.content.fuel;

import java.util.function.Predicate;

import net.neoforged.neoforge.fluids.FluidStack;
import net.neoforged.neoforge.fluids.capability.templates.FluidTank;

/**
 * A tank that treats every fluid it accepts as the same stuff.
 *
 * <p>This mod's gasoline and Create: Diesel Generators' gasoline carry the same
 * tag and burn the same, but they are different fluids, and a plain tank holding
 * one refuses the other. In a pack with both, a carburetor topped up from the
 * wrong barrel would simply stop filling with nothing to say why. Here an
 * accepted fluid joins whatever is already in the tank, one for one.
 */
public class BlendingFluidTank extends FluidTank {

	public BlendingFluidTank(int capacity, Predicate<FluidStack> validator) {
		super(capacity, validator);
	}

	@Override
	public int fill(FluidStack resource, FluidAction action) {
		if (!resource.isEmpty() && !fluid.isEmpty() && !FluidStack.isSameFluidSameComponents(fluid, resource)
			&& isFluidValid(resource) && isFluidValid(fluid))
			return super.fill(fluid.copyWithAmount(resource.getAmount()), action);
		return super.fill(resource, action);
	}
}
