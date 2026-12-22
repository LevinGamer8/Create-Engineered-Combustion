package dev.engineeredcombustion.content.engine.cooling;

import java.util.List;

import javax.annotation.Nullable;

import com.simibubi.create.api.equipment.goggles.IHaveGoggleInformation;

import dev.engineeredcombustion.content.engine.EngineComponents;
import dev.engineeredcombustion.content.engine.EngineTuning;
import dev.engineeredcombustion.content.engine.crankshaft.CrankshaftBlockEntity;
import dev.engineeredcombustion.content.engine.thermal.EngineThermal;
import dev.engineeredcombustion.content.engine.thermal.ThermalTuning;
import dev.engineeredcombustion.content.fuel.EngineCoolant;
import dev.engineeredcombustion.foundation.ECLang;
import dev.engineeredcombustion.foundation.EngineThermalText;
import dev.engineeredcombustion.registry.ECBlockEntityTypes;
import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.HolderLookup;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.game.ClientGamePacketListener;
import net.minecraft.network.protocol.game.ClientboundBlockEntityDataPacket;
import net.minecraft.util.Mth;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.neoforge.fluids.FluidStack;
import net.neoforged.neoforge.fluids.capability.IFluidHandler;
import net.neoforged.neoforge.fluids.capability.templates.FluidTank;

/**
 * A tank of coolant, and nothing that ticks.
 *
 * <p>The cooling itself is part of the engine's one simulation: the Crankshaft
 * finds this block through {@link EngineComponents}, asks how full it is and draws
 * what boils away. There is no second thermal model in here to disagree with it.
 */
public class RadiatorBlockEntity extends BlockEntity implements IHaveGoggleInformation {

	private static final String KEY_TANK = "Tank";
	/** Steps the sight glass and the client are updated in. */
	private static final int LEVEL_STEPS = 32;

	private int syncedStep = -1;

	private final FluidTank tank = new FluidTank(ThermalTuning.COOLANT_CAPACITY_MB, EngineCoolant::isValidCoolant) {
		@Override
		protected void onContentsChanged() {
			setChanged();
			if (level == null || level.isClientSide)
				return;
			// Boiling dry changes this almost every tick. The glass cannot show a
			// millibucket, so the client is told when it would move and not before.
			int step = levelStep();
			if (step == syncedStep)
				return;
			syncedStep = step;
			level.sendBlockUpdated(worldPosition, getBlockState(), getBlockState(), Block.UPDATE_CLIENTS);
		}
	};

	public RadiatorBlockEntity(BlockPos pos, BlockState state) {
		super(ECBlockEntityTypes.RADIATOR.get(), pos, state);
	}

	public IFluidHandler getFluidHandler() {
		return tank;
	}

	public FluidStack getFluid() {
		return tank.getFluid();
	}

	public int getCapacity() {
		return tank.getCapacity();
	}

	/** Coolant that would actually cool: a tank holding something no longer tagged counts as empty. */
	public int getCoolantAmount() {
		return EngineCoolant.isValidCoolant(tank.getFluid()) ? tank.getFluidAmount() : 0;
	}

	public float getFill() {
		return getCoolantAmount() / (float) tank.getCapacity();
	}

	/** Loses coolant as steam or seepage; whatever is not there is not lost. */
	public void loseCoolant(int millibuckets) {
		tank.drain(millibuckets, IFluidHandler.FluidAction.EXECUTE);
	}

	private int levelStep() {
		return tank.isEmpty() ? 0 : Math.max(1, Mth.ceil(LEVEL_STEPS * (float) tank.getFluidAmount() / getCapacity()));
	}

	public int comparatorOutput() {
		return EngineTuning.comparatorLevel(getCoolantAmount(), getCapacity());
	}

	private Direction facing() {
		return getBlockState().getValue(RadiatorBlock.FACING);
	}

	/**
	 * The engine this radiator is standing in front of, cooled by it or not.
	 *
	 * <p>Cheap - three positions, no scan - because the fan asks every frame.
	 */
	@Nullable
	public CrankshaftBlockEntity getEngine() {
		if (level == null)
			return null;
		Direction facing = facing();
		BlockPos cylinder = worldPosition.relative(facing.getOpposite());
		if (!level.isLoaded(cylinder) || !EngineComponents.isCylinderOn(level, cylinder, facing.getAxis()))
			return null;
		return level.getBlockEntity(
			EngineComponents.crankshaftPosFromCylinder(cylinder)) instanceof CrankshaftBlockEntity crankshaft
				? crankshaft
				: null;
	}

	/** Whether this is the end with the flywheel, where there is no drive for a fan. */
	public boolean isAtFlywheelEnd() {
		if (level == null)
			return false;
		return EngineComponents.isFlywheelOn(level, EngineComponents.crankshaftPosFromCylinder(worldPosition),
			facing().getAxis());
	}

	// --- persistence & sync ----------------------------------------------------

	@Override
	protected void loadAdditional(CompoundTag tag, HolderLookup.Provider registries) {
		super.loadAdditional(tag, registries);
		tank.readFromNBT(registries, tag.getCompound(KEY_TANK));
		syncedStep = levelStep();
	}

	@Override
	public void saveAdditional(CompoundTag tag, HolderLookup.Provider registries) {
		super.saveAdditional(tag, registries);
		tag.put(KEY_TANK, tank.writeToNBT(registries, new CompoundTag()));
	}

	@Override
	public CompoundTag getUpdateTag(HolderLookup.Provider registries) {
		return saveWithoutMetadata(registries);
	}

	@Nullable
	@Override
	public Packet<ClientGamePacketListener> getUpdatePacket() {
		return ClientboundBlockEntityDataPacket.create(this);
	}

	// --- goggles -----------------------------------------------------------------

	@Override
	public boolean addToGoggleTooltip(List<Component> tooltip, boolean isPlayerSneaking) {
		ECLang.translate("gui.radiator")
			.style(ChatFormatting.WHITE)
			.forGoggles(tooltip);

		FluidStack fluid = tank.getFluid();
		ECLang.translate("gui.fluid", (fluid.isEmpty() ? ECLang.translate("gui.value.empty")
			.style(ChatFormatting.RED)
			: ECLang.builder()
				.add(fluid.getHoverName()
					.copy())
				.style(getCoolantAmount() > 0 ? ChatFormatting.GREEN : ChatFormatting.RED)).component())
			.style(ChatFormatting.GRAY)
			.forGoggles(tooltip, 1);
		ECLang.translate("gui.fuel_amount", ECLang.number(tank.getFluidAmount())
			.style(ChatFormatting.AQUA)
			.component(),
			ECLang.number(tank.getCapacity())
				.style(ChatFormatting.DARK_GRAY)
				.component())
			.style(ChatFormatting.GRAY)
			.forGoggles(tooltip, 1);

		CrankshaftBlockEntity engine = getEngine();
		if (engine == null || isAtFlywheelEnd()) {
			ECLang.translate(engine == null ? "gui.radiator.no_engine" : "gui.radiator.flywheel_end")
				.style(ChatFormatting.GOLD)
				.forGoggles(tooltip, 1);
			ECLang.translate("gui.radiator.placement_hint")
				.style(ChatFormatting.DARK_GRAY)
				.forGoggles(tooltip, 1);
			return true;
		}
		EngineThermal thermal = engine.getEngineState()
			.getThermal();
		EngineThermalText.temperatureLine(thermal)
			.forGoggles(tooltip, 1);
		return true;
	}

	@Override
	public ItemStack getIcon(boolean isPlayerSneaking) {
		return new ItemStack(getBlockState().getBlock());
	}
}
