package dev.engineeredcombustion.client;

import com.simibubi.create.content.equipment.goggles.GogglesItem;

import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;

/**
 * What common classes may ask about the player at this screen.
 *
 * <p>A class of its own, answering in primitives, because handing a
 * {@code LocalPlayer} to anything that wants a {@code Player} makes the verifier load
 * it - as soon as the <i>surrounding class</i> loads, called or not. Inside a block
 * entity that takes a dedicated server down before it has started.
 */
public final class ClientViewer {

	private ClientViewer() {
	}

	public static boolean wearsGoggles() {
		LocalPlayer player = Minecraft.getInstance().player;
		return player != null && GogglesItem.isWearingGoggles(player);
	}
}
