package dev.engineeredcombustion.gametest;

import java.util.ArrayList;
import java.util.List;
import java.util.function.IntConsumer;

import com.simibubi.create.AllBlocks;
import com.simibubi.create.AllItems;
import com.simibubi.create.content.kinetics.motor.CreativeMotorBlock;
import com.simibubi.create.content.kinetics.motor.CreativeMotorBlockEntity;

import dev.engineeredcombustion.content.engine.carburetor.CarburetorBlockEntity;
import dev.engineeredcombustion.content.engine.cooling.RadiatorBlock;
import dev.engineeredcombustion.content.engine.cooling.RadiatorBlockEntity;
import dev.engineeredcombustion.content.engine.crankshaft.CrankshaftBlock;
import dev.engineeredcombustion.content.engine.crankshaft.CrankshaftBlockEntity;
import dev.engineeredcombustion.content.engine.cylinder.CylinderBlockEntity;
import dev.engineeredcombustion.content.engine.sump.OilSumpBlockEntity;
import dev.engineeredcombustion.registry.ECBlocks;
import dev.engineeredcombustion.registry.ECFluids;
import net.createmod.ponder.foundation.ui.PonderUI;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.Direction.Axis;
import net.minecraft.core.Direction.AxisDirection;
import net.minecraft.core.registries.Registries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.Difficulty;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPresets;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.ClientTickEvent;

/**
 * A client that shows itself round: builds running engines in a flat world, looks at
 * them from chosen places, saves what it sees under {@code run/showcase/screenshots}
 * and quits. For looking at real rendering where nobody is there to play.
 *
 * <p>{@code ./gradlew runShowcase}. Does nothing in any other run.
 */
@EventBusSubscriber(modid = GameTestMod.ID, value = Dist.CLIENT)
public class Showcase {

	private static final boolean ENABLED = Boolean.getBoolean("engineered_combustion.showcase");
	private static final int Y = -58;

	private record Step(int at, Runnable run) {
	}

	private static final List<Step> SCRIPT = new ArrayList<>();
	private static int time = -1;
	private static boolean creating;

	@SubscribeEvent
	public static void onClientTick(ClientTickEvent.Post event) {
		if (!ENABLED)
			return;
		Minecraft minecraft = Minecraft.getInstance();
		if (time < 0) {
			if (!creating && minecraft.screen instanceof TitleScreen) {
				creating = true;
				createWorld(minecraft);
			}
			if (minecraft.player == null || minecraft.level == null || minecraft.getSingleplayerServer() == null)
				return;
			time = 0;
			writeScript();
		}
		time++;
		for (Step step : SCRIPT)
			if (step.at() == time)
				step.run()
					.run();
	}

	private static void createWorld(Minecraft minecraft) {
		GameRules rules = new GameRules();
		rules.getRule(GameRules.RULE_DAYLIGHT)
			.set(false, null);
		rules.getRule(GameRules.RULE_WEATHER_CYCLE)
			.set(false, null);
		rules.getRule(GameRules.RULE_DOMOBSPAWNING)
			.set(false, null);
		minecraft.createWorldOpenFlows()
			.createFreshLevel("showcase_" + System.currentTimeMillis(), new LevelSettings("showcase",
				GameType.CREATIVE, false, Difficulty.PEACEFUL, true, rules, WorldDataConfiguration.DEFAULT),
				new WorldOptions(1L, false, false), registries -> registries
					.registryOrThrow(Registries.WORLD_PRESET)
					.getHolderOrThrow(WorldPresets.FLAT)
					.value()
					.createWorldDimensions(),
				minecraft.screen);
	}

	// --- the script ------------------------------------------------------------------

	private static void writeScript() {
		at(20, () -> onServer(level -> {
			for (int cylinders = 1; cylinders <= 4; cylinders++)
				build(level, new BlockPos(0, Y, cylinders * 6), Axis.X, cylinders, cylinders >= 3, 48);
			build(level, new BlockPos(14, Y, 8), Axis.Z, 4, true, 48);
			level.setDayTime(5000L);
		}));
		at(430, () -> onServer(level -> {
			for (int cylinders = 1; cylinders <= 4; cylinders++)
				level.removeBlock(new BlockPos(-1, Y, cylinders * 6), false);
			level.removeBlock(new BlockPos(14, Y, 7), false);
		}));
		gui(false);
		look(560, "1_all_layouts", 8.0, Y + 6.0, -6.0, 8, 25);
		look(590, "2_inline4_intake_side", 1.5, Y + 2.0, 19.5, -10, 12);
		look(620, "3_inline4_exhaust_side", 1.5, Y + 2.2, 28.5, 190, 12);
		look(650, "4_inline4_radiator_front", -4.0, Y + 1.8, 22.0, -65, 8);
		look(680, "5_inline4_along_z", 10.0, Y + 2.0, 10.0, -90, 12);
		look(710, "6_inline4_along_z_exhaust", 19.0, Y + 2.0, 10.0, 90, 12);
		look(740, "7_inline1_close", 0.5, Y - 0.4, 3.0, 0, 3);
		look(770, "8_from_below", 1.0, Y - 1.4, 20.5, -15, -25);

		// Through the goggles.
		at(790, () -> {
			gui(true);
			onServer(level -> player(level).setItemSlot(EquipmentSlot.HEAD, AllItems.GOGGLES.asStack()));
		});
		look(820, "9_goggles_crankshaft", 0.5, Y - 1.0, 21.6, 0, 3);
		look(845, "10_goggles_radiator", -3.2, Y - 0.2, 24.5, -90, 0);

		// The realistic pack, and an engine boiling over.
		at(880, () -> {
			gui(false);
			onServer(level -> {
				if (level.getBlockEntity(new BlockPos(0, Y, 24)) instanceof CrankshaftBlockEntity crankshaft)
					crankshaft.getEngineState()
						.getThermal()
						.setCelsius(149.0F);
			});
		});
		look(882, "11_boiling_over", -3.0, Y + 1.0, 21.0, -40, 12);
		at(910, () -> {
			Minecraft minecraft = Minecraft.getInstance();
			List<String> packs = new ArrayList<>(minecraft.getResourcePackRepository()
				.getSelectedIds());
			minecraft.getResourcePackRepository()
				.getAvailableIds()
				.stream()
				.filter(id -> id.contains("realistic_128"))
				.forEach(packs::add);
			minecraft.getResourcePackRepository()
				.setSelected(packs);
			minecraft.reloadResourcePacks();
		});
		look(1150, "12_realistic_intake", 1.5, Y + 0.6, 20.6, 0, 5);
		look(1180, "13_realistic_exhaust", 1.5, Y + 0.8, 28.0, 180, 8);
		look(1210, "14_realistic_radiator", -3.0, Y + 0.8, 22.2, -50, 10);

		// The sound that is live: with five engines running, and after they are all gone.
		at(1240, () -> System.out.println("SHOWCASE sounds, five engines running: " + sounds()));
		at(1242, () -> onServer(level -> {
			for (BlockPos pos : BlockPos.betweenClosed(-3, Y - 1, 0, 20, Y + 4, 30))
				if (!level.getBlockState(pos)
					.isAir() && !level.getBlockState(pos)
						.is(Blocks.GRASS_BLOCK))
					level.setBlockAndUpdate(pos, Blocks.AIR.defaultBlockState());
		}));
		at(1300, () -> System.out.println("SHOWCASE sounds, 3 s after dismantling: " + sounds()));

		at(1305, () -> {
			gui(true);
			Minecraft.getInstance()
				.setScreen(PonderUI.of(new ItemStack(ECBlocks.RADIATOR.get())));
		});
		shot(1305 + 420, "15_ponder");
		at(1740, () -> Minecraft.getInstance()
			.stop());
	}

	private static void at(int tick, Runnable run) {
		SCRIPT.add(new Step(tick, run));
	}

	private static void look(int tick, String name, double x, double y, double z, float yaw, float pitch) {
		at(tick, () -> onServer(level -> {
			ServerPlayer player = player(level);
			player.getAbilities().flying = true;
			player.onUpdateAbilities();
			player.teleportTo(level, x, y, z, yaw, pitch);
		}));
		shot(tick + 25, name);
	}

	private static void shot(int tick, String name) {
		at(tick, () -> {
			Minecraft minecraft = Minecraft.getInstance();
			Screenshot.grab(minecraft.gameDirectory, name + ".png", minecraft.getMainRenderTarget(),
				message -> System.out.println("SHOWCASE " + name));
		});
	}

	private static void gui(boolean shown) {
		Minecraft.getInstance().options.hideGui = !shown;
	}

	private static String sounds() {
		return Minecraft.getInstance()
			.getSoundManager()
			.getDebugString();
	}

	// --- the server's side of it -------------------------------------------------------

	private interface OnServer {
		void run(ServerLevel level);
	}

	private static void onServer(OnServer task) {
		var server = Minecraft.getInstance()
			.getSingleplayerServer();
		server.execute(() -> task.run(server.overworld()));
	}

	private static ServerPlayer player(ServerLevel level) {
		return level.getServer()
			.getPlayerList()
			.getPlayers()
			.get(0);
	}

	private static void build(ServerLevel level, BlockPos first, Axis axis, int cylinders, boolean radiator, int rpm) {
		Direction along = Direction.get(AxisDirection.POSITIVE, axis);
		IntConsumer section = i -> {
			BlockPos crank = first.relative(along, i);
			level.setBlockAndUpdate(crank, ECBlocks.CRANKSHAFT.get()
				.defaultBlockState()
				.setValue(CrankshaftBlock.HORIZONTAL_AXIS, axis));
			level.setBlockAndUpdate(crank.above(), ECBlocks.CYLINDER.get()
				.defaultBlockState());
			if (level.getBlockEntity(crank.above()) instanceof CylinderBlockEntity cylinder) {
				cylinder.installPistonAssembly(0.0F);
				cylinder.installSparkPlug();
			}
		};
		for (int i = 0; i < cylinders; i++)
			section.accept(i);
		level.setBlockAndUpdate(first.above(2), ECBlocks.CARBURETOR.get()
			.defaultBlockState());
		level.setBlockAndUpdate(first.below(), ECBlocks.OIL_SUMP.get()
			.defaultBlockState());
		level.setBlockAndUpdate(first.relative(along, cylinders), ECBlocks.FLYWHEEL.get()
			.defaultBlockState()
			.setValue(CrankshaftBlock.HORIZONTAL_AXIS, axis));
		if (level.getBlockEntity(first) instanceof CrankshaftBlockEntity crankshaft) {
			crankshaft.installCamshaft();
			crankshaft.setManualIgnition(true);
		}
		if (level.getBlockEntity(first.above(2)) instanceof CarburetorBlockEntity carburetor) {
			Rig.fill(carburetor.getFluidHandler(), ECFluids.GASOLINE.get());
			carburetor.installAirFilter();
		}
		if (level.getBlockEntity(first.below()) instanceof OilSumpBlockEntity sump)
			Rig.fill(sump.getFluidHandler(), ECFluids.ENGINE_OIL.get());
		BlockPos front = first.relative(along, -1);
		if (radiator) {
			level.setBlockAndUpdate(front.above(), ECBlocks.RADIATOR.get()
				.defaultBlockState()
				.setValue(RadiatorBlock.FACING, along.getOpposite()));
			if (level.getBlockEntity(front.above()) instanceof RadiatorBlockEntity cooler)
				Rig.fill(cooler.getFluidHandler(), net.minecraft.world.level.material.Fluids.WATER);
		}
		level.setBlockAndUpdate(front, AllBlocks.CREATIVE_MOTOR.get()
			.defaultBlockState()
			.setValue(CreativeMotorBlock.FACING, along));
		if (level.getBlockEntity(front) instanceof CreativeMotorBlockEntity motor)
			motor.generatedSpeed.setValue(rpm);
	}
}
