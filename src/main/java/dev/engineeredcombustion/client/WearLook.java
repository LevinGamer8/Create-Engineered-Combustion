package dev.engineeredcombustion.client;

import dev.engineeredcombustion.content.engine.WearCondition;

/**
 * How worn a moving part <i>looks</i>: the four texture stages the piston, the
 * connecting rod and the crank are drawn in.
 *
 * <p>Fewer stages than {@link WearCondition} has bands, on purpose. Six sets of
 * textures that differ by a shade would be six times the sprites for a
 * difference nobody can see; four are each a step a player notices at a glance -
 * run in, visibly used, worn, at the limit. The mapping lives here and nowhere
 * else, so the renderers, the item icons and the texture generator's stage
 * names ({@code _used}, {@code _worn}, {@code _critical}) all follow it.
 *
 * <p>The look follows the client's quantised copy of the wear, so a part changes
 * texture exactly when its condition band changes and never flickers between two.
 */
public enum WearLook {

	/** Pristine and Good: the part as the texture set draws it. */
	CLEAN(""),

	/** Used: varnish on the piston, the first oil staining on the crank. */
	USED("_used"),

	/** Worn and Poor: carbon on the crown, scored journals, sludge. */
	WORN("_worn"),

	/** Critical: crusted carbon, blow-by soot, heat colours on the journals. */
	CRITICAL("_critical");

	private final String suffix;

	WearLook(String suffix) {
		this.suffix = suffix;
	}

	/** Model and texture name suffix for this stage; empty for the clean part. */
	public String suffix() {
		return suffix;
	}

	public static WearLook of(float wear) {
		return of(WearCondition.of(wear));
	}

	public static WearLook of(WearCondition condition) {
		return switch (condition) {
			case PRISTINE, GOOD -> CLEAN;
			case USED -> USED;
			case WORN, POOR -> WORN;
			case CRITICAL -> CRITICAL;
		};
	}
}
