package dev.engineeredcombustion.client;

import dev.engineeredcombustion.EngineeredCombustion;
import dev.engineeredcombustion.ponder.ECPonderPlugin;
import dev.engineeredcombustion.config.ECClientConfig;
import dev.engineeredcombustion.registry.ECBlockEntityTypes;
import dev.engineeredcombustion.registry.ECDataComponents;
import dev.engineeredcombustion.registry.ECItems;

import net.createmod.ponder.foundation.PonderIndex;

import net.minecraft.client.renderer.item.ItemProperties;
import net.minecraft.core.component.DataComponentType;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.packs.PackType;
import net.minecraft.server.packs.repository.Pack;
import net.minecraft.server.packs.repository.PackSource;
import net.minecraft.world.item.Item;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.ModContainer;
import net.neoforged.fml.common.Mod;
import net.neoforged.fml.config.ModConfig;
import net.neoforged.fml.event.lifecycle.FMLClientSetupEvent;
import net.neoforged.neoforge.client.gui.ConfigurationScreen;
import net.neoforged.neoforge.client.gui.IConfigScreenFactory;
import net.neoforged.neoforge.client.event.EntityRenderersEvent;
import net.neoforged.neoforge.client.event.RegisterColorHandlersEvent;
import net.neoforged.neoforge.client.model.DynamicFluidContainerModel;
import net.neoforged.neoforge.event.AddPackFindersEvent;

/** Client-only entry point. */
@Mod(value = EngineeredCombustion.ID, dist = Dist.CLIENT)
public class EngineeredCombustionClient {

	/**
	 * Item property the Piston Assembly and Crankshaft item models switch on: the
	 * part's {@link WearLook} ordinal, so a worn part in the inventory looks as
	 * worn as it did in the engine it came out of.
	 */
	public static final ResourceLocation WEAR_PROPERTY = EngineeredCombustion.asResource("wear");

	/**
	 * The built-in realistic texture packs, one per resolution. They live under
	 * {@code resources/resourcepacks/} and are written by
	 * {@code tools/generate_hd_textures.py}; the player turns one on in the
	 * Resource Packs screen like any other pack.
	 */
	private static final String[] REALISTIC_PACKS = { "realistic_64", "realistic_128", "realistic_256" };

	public EngineeredCombustionClient(IEventBus modEventBus, ModContainer modContainer) {
		modContainer.registerConfig(ModConfig.Type.CLIENT, ECClientConfig.SPEC);
		modContainer.registerExtensionPoint(IConfigScreenFactory.class, ConfigurationScreen::new);

		// Partial models have to be created before Minecraft loads models, so this
		// happens as early as possible - during mod construction, like Create does.
		ECPartialModels.init();

		// Ponder is client-only and its index is a plain static registry, so the
		// plugin goes in during construction like the partial models above rather
		// than waiting for an event. PonderIndex.addPlugin synchronises internally,
		// which is what makes that safe during parallel mod loading.
		PonderIndex.addPlugin(new ECPonderPlugin());

		modEventBus.addListener(EngineeredCombustionClient::registerRenderers);
		modEventBus.addListener(EngineeredCombustionClient::clientSetup);
		modEventBus.addListener(EngineeredCombustionClient::registerItemColors);
		modEventBus.addListener(EngineeredCombustionClient::addPackFinders);
	}

	private static void registerRenderers(EntityRenderersEvent.RegisterRenderers event) {
		event.registerBlockEntityRenderer(ECBlockEntityTypes.CRANKSHAFT.get(), CrankshaftRenderer::new);
		event.registerBlockEntityRenderer(ECBlockEntityTypes.CYLINDER.get(), CylinderRenderer::new);
		event.registerBlockEntityRenderer(ECBlockEntityTypes.FLYWHEEL.get(), EngineFlywheelRenderer::new);
		event.registerBlockEntityRenderer(ECBlockEntityTypes.CARBURETOR.get(), CarburetorRenderer::new);
		event.registerBlockEntityRenderer(ECBlockEntityTypes.RADIATOR.get(), RadiatorRenderer::new);
	}

	private static void clientSetup(FMLClientSetupEvent event) {
		event.enqueueWork(() -> {
			registerWearProperty(ECItems.PISTON_ASSEMBLY.get(), ECDataComponents.PISTON_WEAR);
			registerWearProperty(ECItems.CRANKSHAFT.get(), ECDataComponents.CRANKSHAFT_BEARING_WEAR);
		});
	}

	private static void registerWearProperty(Item item, DataComponentType<Float> wear) {
		ItemProperties.register(item, WEAR_PROPERTY,
			(stack, level, entity, seed) -> WearLook.of(ECDataComponents.wearOf(stack, wear)).ordinal());
	}

	/**
	 * The fluid buckets are vanilla's own bucket with the fluid's sprite masked
	 * into it (NeoForge's {@code fluid_container} model), and this is the tint
	 * half of that model: without it the contents take no fluid tint.
	 */
	private static void registerItemColors(RegisterColorHandlersEvent.Item event) {
		event.register(new DynamicFluidContainerModel.Colors(), ECItems.GASOLINE_BUCKET.get(),
			ECItems.ENGINE_OIL_BUCKET.get(), ECItems.CRUDE_OIL_BUCKET.get());
	}

	private static void addPackFinders(AddPackFindersEvent event) {
		for (String pack : REALISTIC_PACKS)
			event.addPackFinders(EngineeredCombustion.asResource("resourcepacks/" + pack), PackType.CLIENT_RESOURCES,
				Component.translatable("pack." + EngineeredCombustion.ID + "." + pack), PackSource.BUILT_IN, false,
				Pack.Position.TOP);
	}
}
