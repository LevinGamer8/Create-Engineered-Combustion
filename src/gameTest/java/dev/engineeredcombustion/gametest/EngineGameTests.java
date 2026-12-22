package dev.engineeredcombustion.gametest;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.function.Consumer;

import com.simibubi.create.AllBlocks;
import com.simibubi.create.foundation.blockEntity.behaviour.BlockEntityBehaviour;
import com.simibubi.create.foundation.blockEntity.behaviour.scrollValue.ScrollValueBehaviour;

import dev.engineeredcombustion.content.engine.EngineEventTracker;
import dev.engineeredcombustion.content.engine.EnginePhase;
import dev.engineeredcombustion.content.engine.EngineTuning;
import dev.engineeredcombustion.content.engine.control.ControlMode;
import dev.engineeredcombustion.content.engine.cooling.RadiatorBlock;
import dev.engineeredcombustion.content.engine.crankshaft.CrankshaftBlock;
import dev.engineeredcombustion.content.engine.crankshaft.CrankshaftBlockEntity;
import dev.engineeredcombustion.registry.ECBlocks;
import dev.engineeredcombustion.registry.ECItems;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.Direction.Axis;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.gametest.framework.GameTest;
import net.minecraft.gametest.framework.GameTestGenerator;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.gametest.framework.TestFunction;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.Rotation;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.Fluids;
import net.minecraft.world.phys.AABB;
import net.neoforged.neoforge.capabilities.Capabilities;
import net.neoforged.neoforge.fluids.capability.IFluidHandler;
import net.neoforged.neoforge.gametest.GameTestHolder;
import net.neoforged.neoforge.gametest.PrefixGameTestTemplate;

/**
 * The engine as blocks in a real level, on a real server, coupled to the real Create:
 * everything between the simulation, which has its own suites, and a player.
 *
 * <p>{@code ./gradlew runGameTestServer} runs them all and fails if one does.
 */
@GameTestHolder(GameTestMod.ID)
@PrefixGameTestTemplate(false)
public class EngineGameTests {

	private static final String ARENA = "arena";
	/** Cranking, catching and settling, with room to spare for the worst roll. */
	private static final int STARTED = 400;
	private static final int SETTLED = STARTED + 200;

	// --- starting, in every layout ---------------------------------------------------

	/** R1 to R4, along both axes: cranked, caught, let go of, and still running. */
	@GameTestGenerator
	public static Collection<TestFunction> everyLayoutStarts() {
		List<TestFunction> tests = new ArrayList<>();
		for (Axis axis : new Axis[] { Axis.X, Axis.Z })
			for (int cylinders = 1; cylinders <= EngineTuning.MAX_CYLINDERS; cylinders++) {
				int count = cylinders;
				tests.add(new TestFunction("layouts", "starts_r" + count + "_" + axis.getName(),
					GameTestMod.ID + ":" + ARENA, Rotation.NONE, 900, 0L, true,
					helper -> startsAndRunsAlone(helper, axis, count)));
			}
		return tests;
	}

	private static void startsAndRunsAlone(GameTestHelper helper, Axis axis, int cylinders) {
		running(helper, new Rig(helper, axis, cylinders).build(), rig -> {
			rig.check(rig.engine()
				.getCylinderCount() == cylinders, "the wrong number of cylinders");
			rig.check(rig.engine()
				.getActiveCylinderMask() == (1 << cylinders) - 1, "a cylinder is not firing");
			rig.check(rig.flywheel()
				.calculateAddedStressCapacity() > 0.0F, "no stress capacity");
			helper.succeed();
		});
	}

	/** Cranks, lets go, waits, and hands over an engine that is running by itself. */
	private static void running(GameTestHelper helper, Rig rig, Consumer<Rig> then) {
		rig.after(2, () -> rig.crank(48));
		rig.after(STARTED, rig::letGo);
		rig.after(SETTLED, () -> {
			rig.check(rig.runsAlone(), "did not keep running by itself");
			then.accept(rig);
		});
	}

	// --- not running -----------------------------------------------------------------

	@GameTest(template = ARENA, timeoutTicks = 900)
	public static void anEngineWithoutFuelNeverCatches(GameTestHelper helper) {
		Rig rig = new Rig(helper, Axis.X, 2).build();
		rig.carburetor()
			.getFluidHandler()
			.drain(100000, IFluidHandler.FluidAction.EXECUTE);
		rig.after(2, () -> rig.crank(48));
		rig.after(STARTED, () -> {
			rig.check(rig.engine()
				.getPhase() == EnginePhase.CRANKING && !rig.engine()
					.isActivelyGenerating(), "ran on nothing");
			helper.succeed();
		});
	}

	@GameTest(template = ARENA, timeoutTicks = 1600)
	public static void ignitionOffStopsIt(GameTestHelper helper) {
		running(helper, new Rig(helper, Axis.X, 1).build(), rig -> {
			rig.crankshaft()
				.setManualIgnition(false);
			helper.succeedWhen(() -> {
				rig.check(rig.engine()
					.isAtRest(), "still turning");
				rig.check(rig.flywheel()
					.getGeneratedSpeed() == 0.0F, "a stopped engine still generates");
			});
		});
	}

	// --- load ------------------------------------------------------------------------

	/** Far more load than the engine has capacity for: Create stops the shaft, and the engine stalls. */
	@GameTest(template = ARENA, timeoutTicks = 1600)
	public static void tooMuchLoadStallsIt(GameTestHelper helper) {
		running(helper, new Rig(helper, Axis.X, 1).build(), rig -> {
			BlockPos wheel = rig.flywheelPos()
				.east();
			// Each wheel takes a quarter of what a healthy single can carry.
			for (int i = 0; i < 6; i++)
				helper.setBlock(wheel.east(i), AllBlocks.CRUSHING_WHEEL.get()
					.defaultBlockState()
					.setValue(com.simibubi.create.content.kinetics.crusher.CrushingWheelBlock.AXIS, Axis.X));
			helper.succeedWhen(() -> rig.check(!rig.engine()
				.isActivelyGenerating(), "shrugged off a load it cannot carry"));
		});
	}

	/** Heavy, but within its capacity: it slows down, holds, and works for it. */
	@GameTest(template = ARENA, timeoutTicks = 1600)
	public static void aBearableLoadIsCarried(GameTestHelper helper) {
		running(helper, new Rig(helper, Axis.X, 1).build(), rig -> {
			float unloaded = rig.engine()
				.getMechanicalRpm();
			for (int i = 0; i < 3; i++)
				helper.setBlock(rig.flywheelPos()
					.east(1 + i), AllBlocks.CRUSHING_WHEEL.get()
						.defaultBlockState()
						.setValue(com.simibubi.create.content.kinetics.crusher.CrushingWheelBlock.AXIS, Axis.X));
			rig.after(400, () -> {
				rig.check(rig.runsAlone(), "a three-quarter load stalled it");
				rig.check(rig.engine()
					.getLoadFactor() > 0.6F, "the load never reached the engine");
				rig.check(rig.engine()
					.getMechanicalRpm() <= unloaded, "sped up under load from " + unloaded);
				helper.succeed();
			});
		});
	}

	// --- performance -----------------------------------------------------------------

	/**
	 * What a busy engine hall costs the server. Prints the figure; fails only on one that
	 * no machine could excuse, since this also runs on whatever a CI job is given.
	 */
	@GameTest(template = ARENA, timeoutTicks = 1200, batch = "performance")
	public static void aHallOfInlineFours(GameTestHelper helper) {
		List<Rig> hall = new ArrayList<>();
		// Stacked upwards, in the arena's own column: 5 high, 5 wide, in 4 storeys.
		for (int storey = 0; storey < 4; storey++)
			for (int row = 0; row < 10; row += 2)
				hall.add(new Rig(helper, Axis.X, 4, new BlockPos(3, 2 + 5 * storey, row)).build());
		Rig rig = hall.get(0);
		rig.after(2, () -> hall.forEach(each -> each.crank(48)));
		rig.after(STARTED, () -> hall.forEach(Rig::letGo));
		rig.after(SETTLED, () -> {
			for (Rig each : hall)
				each.check(each.runsAlone(), "an engine in the hall did not run");
			long total = 0L;
			int rounds = 200;
			for (int round = 0; round < rounds; round++) {
				long start = System.nanoTime();
				for (Rig each : hall)
					for (int section = 0; section < 4; section++)
						each.blockEntity(each.section(section), CrankshaftBlockEntity.class)
							.tick();
				total += System.nanoTime() - start;
			}
			double micros = total / 1000.0D / rounds / hall.size();
			System.out.printf("PERFORMANCE one running inline-4: %.1f us per server tick, i.e. %.2f ms for 100%n", micros,
				micros / 10.0D);
			helper.assertTrue(micros < 1000.0D, "one inline-4 costs " + micros + " us a tick");
			helper.succeed();
		});
	}

	// --- rebuilding ------------------------------------------------------------------

	/** The last section taken out of a running inline-4 leaves an inline-3 and exactly its parts. */
	@GameTest(template = ARENA, timeoutTicks = 1200)
	public static void dismantlingDropsEverythingOnce(GameTestHelper helper) {
		running(helper, new Rig(helper, Axis.X, 4).build()
			.withRadiator(false), rig -> {
				for (int x = 0; x < 11; x++)
					for (int y = 0; y < 7; y++)
						for (int z = 0; z < 11; z++) {
							BlockPos pos = helper.absolutePos(new BlockPos(x, y, z));
							if (!helper.getLevel()
								.getBlockState(pos)
								.isAir())
								helper.getLevel()
									.destroyBlock(pos, true);
						}
				Map<String, Integer> expected = new TreeMap<>();
				for (Object[] part : new Object[][] { { ECItems.CRANKSHAFT.get(), 4 }, { ECItems.CYLINDER.get(), 4 },
					{ ECItems.PISTON_ASSEMBLY.get(), 4 }, { ECItems.SPARK_PLUG.get(), 4 }, { ECItems.CAMSHAFT.get(), 1 },
					{ ECItems.CARBURETOR.get(), 1 }, { ECItems.OIL_SUMP.get(), 1 }, { ECItems.FLYWHEEL.get(), 1 },
					{ ECItems.RADIATOR.get(), 1 } })
					expected.put(BuiltInRegistries.ITEM.getKey((net.minecraft.world.item.Item) part[0])
						.getPath(), (Integer) part[1]);
				rig.after(5, () -> {
					Map<String, Integer> found = new TreeMap<>();
					AABB arena = new AABB(helper.absolutePos(BlockPos.ZERO)).expandTowards(10, 6, 10)
						.inflate(3);
					for (ItemEntity item : helper.getLevel()
						.getEntitiesOfClass(ItemEntity.class, arena))
						found.merge(BuiltInRegistries.ITEM.getKey(item.getItem()
							.getItem())
							.getPath(), item.getItem()
								.getCount(), Integer::sum);
					helper.assertTrue(expected.equals(found), "expected " + expected + " but found " + found);
					helper.succeed();
				});
			});
	}

	/** Taking the front section off hands the engine to the next one without a second flywheel source. */
	@GameTest(template = ARENA, timeoutTicks = 1200)
	public static void removingASectionLeavesASmallerEngine(GameTestHelper helper) {
		running(helper, new Rig(helper, Axis.X, 3).build(), rig -> {
			helper.setBlock(rig.section(0), Blocks.AIR);
			rig.after(20, () -> {
				CrankshaftBlockEntity next = rig.blockEntity(rig.section(1), CrankshaftBlockEntity.class);
				helper.assertTrue(next.isEngineController() && next.getCylinderCount() == 2,
					"the next section did not take over: controller " + next.isEngineController() + ", "
						+ next.getCylinderCount() + " cylinders");
				// The one carburetor stood on the section that is gone.
				helper.assertTrue(!next.getEngineState()
					.isActivelyGenerating(), "runs without a carburetor");
				helper.succeed();
			});
		});
	}

	// --- saving ----------------------------------------------------------------------

	/** Every block entity written out, replaced by a new one read back in: what an unload and load does. */
	@GameTest(template = ARENA, timeoutTicks = 1200)
	public static void aRunningEngineSurvivesAReload(GameTestHelper helper) {
		Rig built = new Rig(helper, Axis.X, 4).build()
			.withRadiator(true);
		running(helper, built, rig -> {
			float rpm = rig.engine()
				.getSimulatedRpm();
			float celsius = rig.engine()
				.getThermal()
				.getCelsius();
			long cycle = rig.engine()
				.getCycleIndex();
			int coolant = rig.radiator()
				.getCoolantAmount();
			List<BlockPos> parts = new ArrayList<>(List.of(rig.radiatorPos(), rig.flywheelPos(), rig.section(0)
				.above(2), rig.section(0)
					.below()));
			for (int i = 0; i < 4; i++) {
				parts.add(rig.section(i));
				parts.add(rig.cylinderPos(i));
			}
			for (BlockPos part : parts) {
				BlockPos pos = helper.absolutePos(part);
				BlockEntity old = helper.getLevel()
					.getBlockEntity(pos);
				CompoundTag saved = old.saveWithFullMetadata(helper.getLevel()
					.registryAccess());
				BlockState state = helper.getLevel()
					.getBlockState(pos);
				old.onChunkUnloaded();
				helper.getLevel()
					.removeBlockEntity(pos);
				helper.getLevel()
					.setBlockEntity(BlockEntity.loadStatic(pos, state, saved, helper.getLevel()
						.registryAccess()));
			}
			rig.after(3, () -> {
				rig.check(rig.engine()
					.getPhase() == EnginePhase.RUNNING, "stopped running over a reload");
				rig.check(Math.abs(rig.engine()
					.getSimulatedRpm() - rpm) < 12.0F, "speed jumped from " + rpm);
				rig.check(rig.engine()
					.getCycleIndex() >= cycle, "the cycle count went back from " + cycle);
				rig.check(Math.abs(rig.engine()
					.getThermal()
					.getCelsius() - celsius) < 1.0F, "temperature jumped from " + celsius);
				rig.check(rig.radiator()
					.getCoolantAmount() == coolant, "coolant changed from " + coolant);
			});
			rig.after(100, () -> {
				rig.check(rig.runsAlone(), "died after a reload");
				rig.check(rig.engine()
					.getActiveCylinderMask() == 0b1111, "lost a cylinder over a reload");
				helper.succeed();
			});
		});
	}

	// --- temperature -----------------------------------------------------------------

	@GameTest(template = ARENA, timeoutTicks = 1200)
	public static void runningWarmsItUpAndTheRadiatorIsPartOfIt(GameTestHelper helper) {
		Rig built = new Rig(helper, Axis.Z, 4).build()
			.withRadiator(true);
		running(helper, built, rig -> {
			rig.check(rig.engine()
				.getThermal()
				.getCelsius() > rig.engine()
					.getThermal()
					.getAmbientCelsius() + 5.0F, "running did not warm it");
			rig.check(rig.engine()
				.getThermal()
				.isWaterCooled(), "the radiator is not connected");
			helper.succeed();
		});
	}

	@GameTest(template = ARENA, timeoutTicks = 1200)
	public static void overheatingBoilsCoolantAndCostsPower(GameTestHelper helper) {
		Rig built = new Rig(helper, Axis.X, 4).build()
			.withRadiator(true);
		running(helper, built, rig -> {
			float healthy = rig.flywheel()
				.calculateAddedStressCapacity();
			int coolant = rig.radiator()
				.getCoolantAmount();
			for (int tick = 0; tick < 190; tick++)
				rig.after(tick, () -> rig.engine()
					.getThermal()
					.setCelsius(140.0F));
			rig.after(190, () -> {
				rig.check(rig.radiator()
					.getCoolantAmount() < coolant, "nothing boiled away");
				float hot = rig.flywheel()
					.calculateAddedStressCapacity();
				rig.check(hot < healthy, "capacity " + healthy + " -> " + hot + " at 140 degrees");
				helper.succeed();
			});
		});
	}

	@GameTest(template = ARENA)
	public static void theRadiatorBelongsOnTheFreeEnd(GameTestHelper helper) {
		Rig rig = new Rig(helper, Axis.X, 2).build();
		BlockPos wrong = rig.flywheelPos()
			.above();
		helper.setBlock(wrong, ECBlocks.RADIATOR.get()
			.defaultBlockState()
			.setValue(RadiatorBlock.FACING, Direction.EAST));
		rig.after(5, () -> {
			rig.check(rig.crankshaft()
				.engineComponents()
				.radiator() == null, "accepted a radiator over the flywheel");
			rig.withRadiator(false);
			rig.check(rig.crankshaft()
				.engineComponents()
				.radiator() == rig.radiator(), "did not find the radiator on the free end");
			helper.setBlock(rig.radiatorPos(), rig.radiator()
				.getBlockState()
				.setValue(RadiatorBlock.FACING, Direction.NORTH));
			rig.check(rig.crankshaft()
				.engineComponents()
				.radiator() == null, "accepted a radiator turned sideways");
			helper.succeed();
		});
	}

	@GameTest(template = ARENA)
	public static void pipesFillTheRadiatorWithWaterOnly(GameTestHelper helper) {
		Rig rig = new Rig(helper, Axis.X, 1).build()
			.withRadiator(false);
		for (Direction side : Direction.values()) {
			IFluidHandler tank = helper.getLevel()
				.getCapability(Capabilities.FluidHandler.BLOCK, helper.absolutePos(rig.radiatorPos()), side);
			helper.assertTrue(tank != null, "no fluid access from " + side);
			helper.assertTrue(Rig.fill(tank, Fluids.LAVA) == 0, "accepted lava");
			helper.assertTrue(Rig.fill(tank, Fluids.WATER) == tank.getTankCapacity(0), "did not fill with water");
			helper.assertTrue(signal(helper, rig.radiatorPos()) == 15, "a full radiator does not read 15");
			tank.drain(100000, IFluidHandler.FluidAction.EXECUTE);
			helper.assertTrue(signal(helper, rig.radiatorPos()) == 0, "an empty radiator does not read 0");
		}
		helper.succeed();
	}

	// --- redstone --------------------------------------------------------------------

	private static int signal(GameTestHelper helper, BlockPos pos) {
		BlockState state = helper.getBlockState(pos);
		helper.assertTrue(state.hasAnalogOutputSignal(), state.getBlock() + " has no comparator output");
		return state.getAnalogOutputSignal(helper.getLevel(), helper.absolutePos(pos));
	}

	@GameTest(template = ARENA, timeoutTicks = 900)
	public static void comparatorsReadFuelOilAndTemperature(GameTestHelper helper) {
		Rig rig = new Rig(helper, Axis.X, 1).build();
		// A real comparator behind the cylinder, so that being told is tested too.
		BlockPos comparator = rig.cylinderPos(0)
			.south();
		helper.setBlock(comparator.below(), Blocks.STONE);
		helper.setBlock(comparator, Blocks.COMPARATOR.defaultBlockState()
			.setValue(net.minecraft.world.level.block.ComparatorBlock.FACING, Direction.NORTH));
		rig.after(5, () -> {
			helper.assertTrue(signal(helper, rig.section(0)
				.above(2)) == 15, "a full carburetor does not read 15");
			helper.assertTrue(signal(helper, rig.section(0)
				.below()) == 15, "a full sump does not read 15");
			rig.engine()
				.getThermal()
				.setCelsius(120.0F);
		});
		rig.after(12, () -> {
			int hot = signal(helper, rig.cylinderPos(0));
			helper.assertTrue(hot >= 12, "120 degrees reads " + hot);
			helper.assertBlockProperty(comparator, net.minecraft.world.level.block.ComparatorBlock.POWERED, true);
			helper.succeed();
		});
	}

	/** Redstone in charge of the throttle: it reaches the engine and the lever, and lets go again. */
	@GameTest(template = ARENA)
	public static void redstoneDrivesTheThrottle(GameTestHelper helper) {
		Rig rig = new Rig(helper, Axis.X, 2).build();
		rig.crankshaft()
			.installControlModule();
		ScrollValueBehaviour mode = BlockEntityBehaviour.get(rig.crankshaft(), ScrollValueBehaviour.TYPE);
		helper.assertTrue(mode != null, "no control mode to set");
		BlockPos power = rig.section(0)
			.south();
		// Set in the very tick the second crankcase was placed: joining an engine must
		// not reset what is configured on it.
		mode.setValue(ControlMode.THROTTLE.ordinal());
		helper.setBlock(power, Blocks.REDSTONE_BLOCK);
		rig.after(5, () -> {
			rig.check(rig.engine()
				.getThrottle() == 1.0F, "a full signal is not full throttle");
			rig.check(rig.carburetor()
				.getEffectiveThrottle() == 1.0F && rig.carburetor()
					.getThrottle() == 0.0F, "the lever does not follow the signal");
			helper.setBlock(power, Blocks.AIR);
		});
		rig.after(10, () -> {
			rig.check(rig.carburetor()
				.getEffectiveThrottle() == 0.0F, "the lever stayed where the signal left it");
			helper.succeed();
		});
	}

	/** Lengthening an engine at either end keeps the switch, the module and its mode. */
	@GameTest(template = ARENA)
	public static void aLongerEngineKeepsItsSettings(GameTestHelper helper) {
		Rig rig = new Rig(helper, Axis.X, 1).build();
		rig.crankshaft()
			.installControlModule();
		rig.after(3, () -> {
			BlockEntityBehaviour.get(rig.crankshaft(), ScrollValueBehaviour.TYPE)
				.setValue(ControlMode.THROTTLE.ordinal());
			rig.crankshaft()
				.setManualIgnition(false);
			// Where the flywheel was, so at the far end.
			helper.setBlock(rig.section(1), rig.crankshaft()
				.getBlockState());
		});
		rig.after(6, () -> {
			assertSettings(rig, 0);
			helper.setBlock(rig.section(-1), rig.crankshaft()
				.getBlockState());
		});
		rig.after(9, () -> {
			assertSettings(rig, -1);
			helper.succeed();
		});
	}

	private static void assertSettings(Rig rig, int controller) {
		CrankshaftBlockEntity crankshaft =
			rig.blockEntity(rig.section(controller), CrankshaftBlockEntity.class);
		rig.check(crankshaft.isEngineController() && crankshaft.hasControlModule(),
			"the module is not on the section that runs the engine");
		rig.check(crankshaft.getControlMode() == ControlMode.THROTTLE,
			"the control mode was reset to " + crankshaft.getControlMode());
		rig.check(!crankshaft.resolveControlState()
			.ignitionEnabled(), "the ignition was switched back on");
	}

	// --- events ----------------------------------------------------------------------

	/** The abuse kind the advancement names is one the tracker really has. */
	@GameTest(template = ARENA)
	public static void theOverheatingAdvancementExists(GameTestHelper helper) {
		helper.assertTrue(helper.getLevel()
			.getServer()
			.getAdvancements()
			.get(dev.engineeredcombustion.EngineeredCombustion.asResource("boiling_over")) != null,
			"boiling_over did not load");
		helper.assertTrue(EngineEventTracker.AbuseKind.valueOf("OVERHEATED") != null, "");
		helper.assertTrue(helper.getLevel()
			.getServer()
			.getRecipeManager()
			.byKey(dev.engineeredcombustion.EngineeredCombustion.asResource("crafting/radiator"))
			.isPresent(), "the radiator recipe did not load");
		helper.succeed();
	}
}
