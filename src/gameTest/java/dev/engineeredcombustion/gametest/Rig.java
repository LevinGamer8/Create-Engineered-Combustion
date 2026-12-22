package dev.engineeredcombustion.gametest;

import java.util.ArrayList;
import java.util.List;

import com.simibubi.create.AllBlocks;
import com.simibubi.create.content.kinetics.motor.CreativeMotorBlock;
import com.simibubi.create.content.kinetics.motor.CreativeMotorBlockEntity;

import dev.engineeredcombustion.content.engine.EnginePhase;
import dev.engineeredcombustion.content.engine.EngineState;
import dev.engineeredcombustion.content.engine.carburetor.CarburetorBlockEntity;
import dev.engineeredcombustion.content.engine.cooling.RadiatorBlock;
import dev.engineeredcombustion.content.engine.cooling.RadiatorBlockEntity;
import dev.engineeredcombustion.content.engine.crankshaft.CrankshaftBlock;
import dev.engineeredcombustion.content.engine.crankshaft.CrankshaftBlockEntity;
import dev.engineeredcombustion.content.engine.cylinder.CylinderBlockEntity;
import dev.engineeredcombustion.content.engine.flywheel.EngineFlywheelBlock;
import dev.engineeredcombustion.content.engine.flywheel.EngineFlywheelBlockEntity;
import dev.engineeredcombustion.content.engine.sump.OilSumpBlockEntity;
import dev.engineeredcombustion.registry.ECBlocks;
import dev.engineeredcombustion.registry.ECFluids;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.Direction.Axis;
import net.minecraft.core.Direction.AxisDirection;
import net.minecraft.gametest.framework.GameTestAssertException;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.material.Fluid;
import net.minecraft.world.level.material.Fluids;
import net.neoforged.neoforge.fluids.FluidStack;
import net.neoforged.neoforge.fluids.capability.IFluidHandler;

/** One real engine in the arena: placed as blocks, and cranked by a Creative Motor. */
final class Rig {

	final GameTestHelper helper;
	final Axis axis;
	final int cylinders;
	final BlockPos first;
	final Direction along;

	Rig(GameTestHelper helper, Axis axis, int cylinders) {
		this(helper, axis, cylinders, axis == Axis.X ? new BlockPos(3, 2, 5) : new BlockPos(5, 2, 3));
	}

	Rig(GameTestHelper helper, Axis axis, int cylinders, BlockPos first) {
		this.helper = helper;
		this.axis = axis;
		this.cylinders = cylinders;
		this.first = first;
		this.along = Direction.get(AxisDirection.POSITIVE, axis);
		helper.onEachTick(this::runDue);
	}

	// --- timing -------------------------------------------------------------------

	private record Step(long at, Runnable run) {
	}

	private final List<Step> steps = new ArrayList<>();

	/**
	 * Like {@code GameTestHelper#runAfterDelay}, and may also be called from inside a
	 * step - which that one answers with a crash, as it is iterating its own map.
	 */
	void after(int ticks, Runnable run) {
		steps.add(new Step(helper.getTick() + ticks, run));
	}

	private void runDue() {
		for (Step step : List.copyOf(steps))
			if (step.at() <= helper.getTick()) {
				steps.remove(step);
				step.run()
					.run();
			}
	}

	// --- where things are ---------------------------------------------------------

	BlockPos section(int index) {
		return first.relative(along, index);
	}

	BlockPos cylinderPos(int index) {
		return section(index).above();
	}

	BlockPos flywheelPos() {
		return section(cylinders);
	}

	BlockPos motorPos() {
		return section(-1);
	}

	BlockPos radiatorPos() {
		return motorPos().above();
	}

	// --- building -------------------------------------------------------------------

	/** The whole engine, with every part in it, fuelled and oiled. */
	Rig build() {
		for (int i = 0; i < cylinders; i++) {
			helper.setBlock(section(i), ECBlocks.CRANKSHAFT.get()
				.defaultBlockState()
				.setValue(CrankshaftBlock.HORIZONTAL_AXIS, axis));
			helper.setBlock(cylinderPos(i), ECBlocks.CYLINDER.get());
			cylinder(i).installPistonAssembly(0.0F);
			cylinder(i).installSparkPlug();
		}
		helper.setBlock(section(0).above(2), ECBlocks.CARBURETOR.get());
		helper.setBlock(section(0).below(), ECBlocks.OIL_SUMP.get());
		helper.setBlock(flywheelPos(), ECBlocks.FLYWHEEL.get()
			.defaultBlockState()
			.setValue(EngineFlywheelBlock.HORIZONTAL_AXIS, axis));
		crankshaft().installCamshaft();
		crankshaft().setManualIgnition(true);
		fill(carburetor().getFluidHandler(), ECFluids.GASOLINE.get());
		fill(sump().getFluidHandler(), ECFluids.ENGINE_OIL.get());
		return this;
	}

	Rig withRadiator(boolean filled) {
		helper.setBlock(radiatorPos(), ECBlocks.RADIATOR.get()
			.defaultBlockState()
			.setValue(RadiatorBlock.FACING, along.getOpposite()));
		if (filled)
			fill(radiator().getFluidHandler(), Fluids.WATER);
		return this;
	}

	static int fill(IFluidHandler tank, Fluid fluid) {
		return tank.fill(new FluidStack(fluid, 100000), IFluidHandler.FluidAction.EXECUTE);
	}

	/** A Creative Motor on the free end, which is what a Hand Crank is to a test. */
	void crank(int rpm) {
		helper.setBlock(motorPos(), AllBlocks.CREATIVE_MOTOR.get()
			.defaultBlockState()
			.setValue(CreativeMotorBlock.FACING, along));
		blockEntity(motorPos(), CreativeMotorBlockEntity.class).generatedSpeed.setValue(rpm);
	}

	void letGo() {
		helper.setBlock(motorPos(), Blocks.AIR);
	}

	// --- looking at it --------------------------------------------------------------

	<T extends BlockEntity> T blockEntity(BlockPos pos, Class<T> type) {
		BlockEntity found = helper.getBlockEntity(pos);
		if (!type.isInstance(found))
			throw new GameTestAssertException("expected " + type.getSimpleName() + " at " + pos + ", found " + found);
		return type.cast(found);
	}

	CrankshaftBlockEntity crankshaft() {
		return blockEntity(section(0), CrankshaftBlockEntity.class);
	}

	CylinderBlockEntity cylinder(int index) {
		return blockEntity(cylinderPos(index), CylinderBlockEntity.class);
	}

	CarburetorBlockEntity carburetor() {
		return blockEntity(section(0).above(2), CarburetorBlockEntity.class);
	}

	OilSumpBlockEntity sump() {
		return blockEntity(section(0).below(), OilSumpBlockEntity.class);
	}

	EngineFlywheelBlockEntity flywheel() {
		return blockEntity(flywheelPos(), EngineFlywheelBlockEntity.class);
	}

	RadiatorBlockEntity radiator() {
		return blockEntity(radiatorPos(), RadiatorBlockEntity.class);
	}

	EngineState engine() {
		return crankshaft().getEngineState();
	}

	boolean runsAlone() {
		return engine().getPhase() == EnginePhase.RUNNING && engine().isActivelyGenerating()
			&& Math.abs(flywheel().getGeneratedSpeed()) > 0.0F;
	}

	String describe() {
		EngineState engine = engine();
		return String.format("R%d along %s: %s at %.1f RPM, valid %s, active %s, flywheel %.1f, fuel %d, oil %d, %.1f C",
			engine.getCylinderCount(), axis, engine.getPhase(), engine.getMechanicalRpm(), engine.isStructureValid(),
			Integer.toBinaryString(engine.getActiveCylinderMask()), flywheel().getGeneratedSpeed(),
			carburetor().getFluid()
				.getAmount(), sump().getOilAmount(), engine.getThermal()
					.getCelsius());
	}

	void check(boolean condition, String what) {
		if (!condition)
			throw new GameTestAssertException(what + " - " + describe());
	}
}
