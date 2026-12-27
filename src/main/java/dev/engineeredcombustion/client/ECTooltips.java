package dev.engineeredcombustion.client;

import com.simibubi.create.foundation.item.ItemDescription;
import com.simibubi.create.foundation.item.KineticStats;
import com.simibubi.create.foundation.item.TooltipModifier;

import dev.engineeredcombustion.registry.ECItems;
import net.createmod.catnip.lang.FontHelper;
import net.minecraft.world.item.Item;

import net.neoforged.neoforge.registries.DeferredHolder;

/**
 * Create's own "Hold [Shift]" item descriptions for this mod's items.
 *
 * <p>An engine is assembled from parts in a fixed arrangement, and this is where
 * the game says what that arrangement is. The text lives in the language files,
 * under the item's description id plus {@code .tooltip.summary}; an item without
 * that key simply gets no tooltip.
 */
public final class ECTooltips {

	private ECTooltips() {
	}

	public static void register() {
		for (DeferredHolder<Item, ? extends Item> holder : ECItems.ITEMS.getEntries()) {
			Item item = holder.get();
			TooltipModifier.REGISTRY.register(item,
				new ItemDescription.Modifier(item, FontHelper.Palette.STANDARD_CREATE)
					.andThen(TooltipModifier.mapNull(KineticStats.create(item))));
		}
	}
}
