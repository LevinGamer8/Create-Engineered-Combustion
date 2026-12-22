package dev.engineeredcombustion.ponder;

import static dev.engineeredcombustion.ponder.PonderEngine.centre;

import net.createmod.catnip.math.Pointing;
import net.createmod.ponder.api.PonderPalette;
import net.createmod.ponder.api.scene.SceneBuilder;
import net.createmod.ponder.api.scene.SceneBuildingUtil;
import net.minecraft.core.Direction;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

/** What heat does to an engine, and the Radiator. */
public class EngineCoolingScenes {

	/** The engine that has a use for a Radiator: the biggest one there is. */
	private static final PonderEngine COOLED = PonderEngine.of(2, 2, 2, 4);

	/** Temperature first, the Radiator as its answer. It is optional, and the scene says when. */
	public static void temperatureAndCooling(SceneBuilder scene, SceneBuildingUtil util) {
		scene.title("temperature_and_cooling", "Temperature and Cooling");
		scene.configureBasePlate(0, 0, 7);
		scene.scaleSceneView(0.8F);
		scene.showBasePlate();
		scene.idle(10);
		scene.world()
			.showSection(util.select()
				.layersFrom(1)
				.substract(util.select()
					.position(COOLED.radiator())), Direction.DOWN);
		scene.idle(20);

		scene.overlay()
			.showOutline(PonderPalette.MEDIUM, "warming_0", util.select()
				.position(COOLED.cylinder(0)), 90);
		scene.overlay()
			.showOutline(PonderPalette.MEDIUM, "warming_1", util.select()
				.position(COOLED.cylinder(1)), 90);
		scene.overlay()
			.showOutline(PonderPalette.MEDIUM, "warming_2", util.select()
				.position(COOLED.cylinder(2)), 90);
		scene.overlay()
			.showOutline(PonderPalette.MEDIUM, "warming_3", util.select()
				.position(COOLED.cylinder(3)), 90);
		scene.overlay()
			.showText(90)
			.text("Every combustion heats the engine, and a cold engine wears faster until it is warm.")
			.attachKeyFrame()
			.placeNearTarget()
			.pointAt(centre(COOLED.cylinder(1)));
		scene.idle(100);

		scene.overlay()
			.showOutline(PonderPalette.GREEN, "air_0", util.select()
				.position(COOLED.cylinder(0)), 80);
		scene.overlay()
			.showOutline(PonderPalette.GREEN, "air_1", util.select()
				.position(COOLED.cylinder(1)), 80);
		scene.overlay()
			.showOutline(PonderPalette.GREEN, "air_2", util.select()
				.position(COOLED.cylinder(2)), 80);
		scene.overlay()
			.showOutline(PonderPalette.GREEN, "air_3", util.select()
				.position(COOLED.cylinder(3)), 80);
		scene.overlay()
			.showText(80)
			.colored(PonderPalette.GREEN)
			.text("Air alone keeps a small engine at a healthy temperature.")
			.attachKeyFrame()
			.placeNearTarget()
			.pointAt(centre(COOLED.cylinder(1)));
		scene.idle(90);

		scene.overlay()
			.showOutline(PonderPalette.RED, "hot_0", util.select()
				.position(COOLED.cylinder(0)), 90);
		scene.overlay()
			.showOutline(PonderPalette.RED, "hot_1", util.select()
				.position(COOLED.cylinder(1)), 90);
		scene.overlay()
			.showOutline(PonderPalette.RED, "hot_2", util.select()
				.position(COOLED.cylinder(2)), 90);
		scene.overlay()
			.showOutline(PonderPalette.RED, "hot_3", util.select()
				.position(COOLED.cylinder(3)), 90);
		scene.overlay()
			.showText(90)
			.colored(PonderPalette.RED)
			.text("A big engine held at full load overheats: it loses power and wears quickly.")
			.attachKeyFrame()
			.placeNearTarget()
			.pointAt(centre(COOLED.cylinder(2)));
		scene.idle(100);

		// The answer, arriving where it goes.
		scene.world()
			.showSection(util.select()
				.position(COOLED.radiator()), Direction.EAST);
		scene.idle(20);
		scene.overlay()
			.showOutline(PonderPalette.WHITE, "radiator", util.select()
				.position(COOLED.radiator()), 90);
		scene.overlay()
			.showOutline(PonderPalette.WHITE, "end_cylinder", util.select()
				.position(COOLED.cylinder(0)), 90);
		scene.overlay()
			.showOutline(PonderPalette.WHITE, "opposite", util.select()
				.position(COOLED.flywheel()), 90);
		scene.overlay()
			.showText(90)
			.text("A Radiator goes against an end Cylinder, on the end opposite the Flywheel.")
			.attachKeyFrame()
			.placeNearTarget()
			.pointAt(centre(COOLED.radiator()));
		scene.idle(100);

		scene.overlay()
			.showControls(centre(COOLED.radiator()), Pointing.DOWN, 40)
			.withItem(new ItemStack(Items.WATER_BUCKET))
			.rightClick();
		scene.idle(20);
		scene.overlay()
			.showOutline(PonderPalette.WHITE, "water", util.select()
				.position(COOLED.radiator()), 80);
		scene.overlay()
			.showText(80)
			.text("Fill it with Water, from a bucket or from Create's pipes.")
			.attachKeyFrame()
			.placeNearTarget()
			.pointAt(centre(COOLED.radiator()));
		scene.idle(90);

		scene.overlay()
			.showOutline(PonderPalette.MEDIUM, "boiling", util.select()
				.position(COOLED.radiator()), 90);
		scene.overlay()
			.showText(90)
			.colored(PonderPalette.MEDIUM)
			.text("An overheated engine boils its Water away, and an empty Radiator cools nothing.")
			.attachKeyFrame()
			.placeNearTarget()
			.pointAt(centre(COOLED.radiator()));
		scene.idle(100);

		scene.overlay()
			.showOutline(PonderPalette.WHITE, "reading_0", util.select()
				.position(COOLED.cylinder(0)), 90);
		scene.overlay()
			.showOutline(PonderPalette.WHITE, "reading_1", util.select()
				.position(COOLED.cylinder(1)), 90);
		scene.overlay()
			.showOutline(PonderPalette.WHITE, "reading_2", util.select()
				.position(COOLED.cylinder(2)), 90);
		scene.overlay()
			.showOutline(PonderPalette.WHITE, "reading_3", util.select()
				.position(COOLED.cylinder(3)), 90);
		scene.overlay()
			.showText(90)
			.text("Engineer's Goggles show the temperature, and a Comparator reads it from any Cylinder.")
			.attachKeyFrame()
			.placeNearTarget()
			.pointAt(centre(COOLED.cylinder(0)));
		scene.idle(100);
		scene.markAsFinished();
	}
}
