package dev.engineeredcombustion.foundation;

import dev.engineeredcombustion.content.engine.thermal.EngineThermal;
import dev.engineeredcombustion.content.engine.thermal.ThermalState;
import net.createmod.catnip.lang.LangBuilder;
import net.minecraft.ChatFormatting;

/** The one way this mod words an engine's temperature, wherever it is read off. */
public final class EngineThermalText {

	private EngineThermalText() {
	}

	public static ChatFormatting color(ThermalState state) {
		return switch (state) {
			case COLD -> ChatFormatting.AQUA;
			case NORMAL -> ChatFormatting.GREEN;
			case HOT -> ChatFormatting.GOLD;
			case OVERHEATING -> ChatFormatting.RED;
		};
	}

	/** "Temperature: 92 °C (Normal)". */
	public static LangBuilder temperatureLine(EngineThermal thermal) {
		ThermalState state = thermal.getState();
		return ECLang.translate("gui.temperature", ECLang.number(Math.round(thermal.getCelsius()))
			.style(color(state))
			.component(),
			ECLang.translate(state.translationKey())
				.style(color(state))
				.component())
			.style(ChatFormatting.GRAY);
	}
}
