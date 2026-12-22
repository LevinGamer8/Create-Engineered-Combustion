package dev.engineeredcombustion.content.engine.cooling;

import javax.annotation.Nullable;

import com.simibubi.create.content.equipment.wrench.IWrenchable;

import dev.engineeredcombustion.content.engine.EngineComponents;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.ItemInteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.item.context.UseOnContext;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelReader;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.Mirror;
import net.minecraft.world.level.block.Rotation;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.DirectionProperty;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.Shapes;
import net.minecraft.world.phys.shapes.VoxelShape;
import net.neoforged.neoforge.fluids.FluidUtil;

/**
 * The radiator: optional water cooling, standing in front of the engine.
 *
 * <p>It goes where a car's does - level with the cylinders, at the free end of the
 * crankshaft, opposite the flywheel. That leaves the end of the crank itself, one
 * block lower, open for whatever is cranking the engine.
 *
 * <p>{@link #FACING} is the way the core faces, which is <i>away</i> from the
 * engine; the hoses and the fan are on the other side.
 */
public class RadiatorBlock extends Block implements EntityBlock, IWrenchable {

	public static final DirectionProperty FACING = BlockStateProperties.HORIZONTAL_FACING;

	/** Facing west: core at low x, hoses out to the engine at high x. */
	private static final VoxelShape WEST = Shapes.or(Block.box(1.8D, 0.6D, 0.6D, 8.0D, 15.6D, 15.4D),
		Block.box(8.0D, 5.0D, 5.0D, 16.0D, 11.0D, 11.0D));
	private static final VoxelShape EAST = Shapes.or(Block.box(8.0D, 0.6D, 0.6D, 14.2D, 15.6D, 15.4D),
		Block.box(0.0D, 5.0D, 5.0D, 8.0D, 11.0D, 11.0D));
	private static final VoxelShape NORTH = Shapes.or(Block.box(0.6D, 0.6D, 1.8D, 15.4D, 15.6D, 8.0D),
		Block.box(5.0D, 5.0D, 8.0D, 11.0D, 11.0D, 16.0D));
	private static final VoxelShape SOUTH = Shapes.or(Block.box(0.6D, 0.6D, 8.0D, 15.4D, 15.6D, 14.2D),
		Block.box(5.0D, 5.0D, 0.0D, 11.0D, 11.0D, 8.0D));

	public RadiatorBlock(Properties properties) {
		super(properties);
		registerDefaultState(defaultBlockState().setValue(FACING, Direction.WEST));
	}

	@Override
	protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
		builder.add(FACING);
	}

	/** Turns its back on the engine it is placed against, or its face to the player if there is none. */
	@Override
	public BlockState getStateForPlacement(BlockPlaceContext context) {
		BlockPos pos = context.getClickedPos();
		LevelReader level = context.getLevel();
		for (Direction towardsEngine : Direction.Plane.HORIZONTAL)
			if (EngineComponents.isCylinderOn(level, pos.relative(towardsEngine), towardsEngine.getAxis()))
				return defaultBlockState().setValue(FACING, towardsEngine.getOpposite());
		return defaultBlockState().setValue(FACING, context.getHorizontalDirection()
			.getOpposite());
	}

	@Override
	protected BlockState rotate(BlockState state, Rotation rotation) {
		return state.setValue(FACING, rotation.rotate(state.getValue(FACING)));
	}

	@Override
	protected BlockState mirror(BlockState state, Mirror mirror) {
		return rotate(state, mirror.getRotation(state.getValue(FACING)));
	}

	@Override
	protected VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext context) {
		return switch (state.getValue(FACING)) {
			case EAST -> EAST;
			case NORTH -> NORTH;
			case SOUTH -> SOUTH;
			default -> WEST;
		};
	}

	@Nullable
	@Override
	public BlockEntity newBlockEntity(BlockPos pos, BlockState state) {
		return new RadiatorBlockEntity(pos, state);
	}

	/** Buckets, and anything else that carries fluid, fill and empty it by hand. */
	@Override
	protected ItemInteractionResult useItemOn(ItemStack stack, BlockState state, Level level, BlockPos pos,
		Player player, InteractionHand hand, BlockHitResult hitResult) {
		if (!(level.getBlockEntity(pos) instanceof RadiatorBlockEntity radiator) || FluidUtil.getFluidHandler(stack)
			.isEmpty())
			return ItemInteractionResult.PASS_TO_DEFAULT_BLOCK_INTERACTION;
		if (!level.isClientSide)
			FluidUtil.interactWithFluidHandler(player, hand, radiator.getFluidHandler());
		return ItemInteractionResult.sidedSuccess(level.isClientSide);
	}

	@Override
	protected boolean hasAnalogOutputSignal(BlockState state) {
		return true;
	}

	/** How full it is. An empty radiator is the one thing about it worth an alarm. */
	@Override
	protected int getAnalogOutputSignal(BlockState state, Level level, BlockPos pos) {
		return level.getBlockEntity(pos) instanceof RadiatorBlockEntity radiator ? radiator.comparatorOutput() : 0;
	}

	/** Turns it a quarter, for a radiator set down before its engine. */
	@Override
	public InteractionResult onWrenched(BlockState state, UseOnContext context) {
		Level level = context.getLevel();
		if (!level.isClientSide) {
			level.setBlock(context.getClickedPos(), rotate(state, Rotation.CLOCKWISE_90), Block.UPDATE_ALL);
			IWrenchable.playRotateSound(level, context.getClickedPos());
		}
		return InteractionResult.sidedSuccess(level.isClientSide);
	}
}
