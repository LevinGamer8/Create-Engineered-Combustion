package dev.engineeredcombustion.client;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;

import dev.engineeredcombustion.content.engine.cooling.RadiatorBlock;
import dev.engineeredcombustion.content.engine.cooling.RadiatorBlockEntity;
import dev.engineeredcombustion.content.engine.crankshaft.CrankshaftBlockEntity;
import net.createmod.catnip.platform.NeoForgeCatnipServices;
import net.createmod.catnip.render.CachedBuffers;
import net.minecraft.client.renderer.MultiBufferSource;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.client.renderer.blockentity.BlockEntityRenderer;
import net.minecraft.client.renderer.blockentity.BlockEntityRendererProvider;
import net.minecraft.core.Direction;
import net.minecraft.core.Direction.AxisDirection;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.neoforge.fluids.FluidStack;

/**
 * The radiator's two live parts: the fan, turned by the engine, and the coolant
 * standing in the sight glass.
 *
 * <p>Both are authored facing west, like the block model, and turned from there.
 */
public class RadiatorRenderer implements BlockEntityRenderer<RadiatorBlockEntity> {

	/** The fan is geared up, by a whole number so the angle has no jump where the crank's wraps. */
	private static final float FAN_RATIO = 2.0F;

	// The channel of the sight glass - see GAUGE in tools/generate_engine_models.py.
	private static final float GLASS_X_MIN = 1.95F / 16.0F;
	private static final float GLASS_X_MAX = 2.6F / 16.0F;
	private static final float GLASS_Z_MIN = 12.65F / 16.0F;
	private static final float GLASS_Z_MAX = 13.55F / 16.0F;
	private static final float GLASS_Y_MIN = 4.2F / 16.0F;
	private static final float GLASS_Y_MAX = 11.6F / 16.0F;

	public RadiatorRenderer(BlockEntityRendererProvider.Context context) {
	}

	@Override
	public void render(RadiatorBlockEntity be, float partialTicks, PoseStack ms, MultiBufferSource buffer, int light,
		int overlay) {
		BlockState state = be.getBlockState();
		Direction facing = state.getValue(RadiatorBlock.FACING);

		ms.pushPose();
		ms.translate(0.5F, 0.0F, 0.5F);
		ms.mulPose(Axis.YP.rotationDegrees(yaw(facing)));
		ms.translate(-0.5F, 0.0F, -0.5F);

		CachedBuffers.partial(ECPartialModels.RADIATOR_FAN, state)
			.rotateCentered(fanAngle(be, facing, partialTicks), Direction.EAST)
			.light(light)
			.renderInto(ms, buffer.getBuffer(RenderType.solid()));

		FluidStack fluid = be.getFluid();
		if (!fluid.isEmpty()) {
			float surface = GLASS_Y_MIN
				+ (GLASS_Y_MAX - GLASS_Y_MIN) * Math.min(1.0F, fluid.getAmount() / (float) be.getCapacity());
			NeoForgeCatnipServices.FLUID_RENDERER.renderFluidBox(fluid, GLASS_X_MIN, GLASS_Y_MIN, GLASS_Z_MIN,
				GLASS_X_MAX, surface, GLASS_Z_MAX, buffer, ms, light, false, true);
		}
		ms.popPose();
	}

	/** Matches the blockstate's {@code y}, which turns the other way round. */
	private static float yaw(Direction facing) {
		return switch (facing) {
			case NORTH -> -90.0F;
			case EAST -> 180.0F;
			case SOUTH -> 90.0F;
			default -> 0.0F;
		};
	}

	private static float fanAngle(RadiatorBlockEntity be, Direction facing, float partialTicks) {
		CrankshaftBlockEntity engine = be.getEngine();
		if (engine == null || be.isAtFlywheelEnd())
			return 0.0F;
		float angle = (float) Math.toRadians(FAN_RATIO * engine.getEngineState()
			.getRenderCrankAngleDegrees(partialTicks));
		// The model's east is the way to the engine. Where that is the negative end of
		// the axis, turning with the crank means turning against the model's east.
		return facing.getOpposite()
			.getAxisDirection() == AxisDirection.POSITIVE ? angle : -angle;
	}
}
