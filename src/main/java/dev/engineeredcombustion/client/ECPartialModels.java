package dev.engineeredcombustion.client;

import dev.engine_room.flywheel.lib.model.baked.PartialModel;

import dev.engineeredcombustion.EngineeredCombustion;

/**
 * Models that are rendered by a block entity renderer instead of being baked
 * into the chunk mesh, i.e. the parts that move.
 *
 * <p>Uses Flywheel's {@code PartialModel}, the same mechanism Create itself
 * uses. The instances must exist before models are loaded, which is why
 * {@link #init()} is called from the client mod constructor.
 *
 * <h2>Why some parts come in X and Z variants</h2>
 * A partial model is not affected by the blockstate's {@code y} rotation - that
 * only applies to the baked model. Anything whose shape depends on which way the
 * crankshaft runs therefore needs one file per axis, rather than one file plus a
 * buffer rotation composed with the animation rotation, which is easy to get
 * subtly wrong. Parts that are symmetric about the cylinder axis (the piston)
 * need only one.
 */
public class ECPartialModels {

	/**
	 * The moving piston inside a cylinder, one model per {@link WearLook}. The
	 * stages share the clean model's geometry through their parent and differ
	 * only in texture, so a worn piston can never be a different shape.
	 */
	public static final PartialModel[] PISTON = staged("piston_head");

	/**
	 * The connecting rod, drawn by the cylinder because the rod is part of the
	 * Piston Assembly. Authored hanging straight down from the wrist pin at the
	 * middle of the block, which is exactly the point the renderer pivots about.
	 */
	public static final PartialModel[] CONNECTING_ROD_X = staged("connecting_rod_x");
	public static final PartialModel[] CONNECTING_ROD_Z = staged("connecting_rod_z");

	/**
	 * The Spark Plug, drawn only when one is installed in the cylinder head.
	 *
	 * <p>It used to be baked into the Cylinder's own model, which meant every
	 * cylinder had a plug in it whether or not the player had ever made one.
	 * Authored directly in Cylinder block space, exactly where the head's boss
	 * leaves the hole for it, so it needs no transform at all - the same
	 * arrangement as the Air Filter on the Carburetor.
	 *
	 * <p>One per axis, because the plug is screwed in beside the bore rather than
	 * through the middle of it: the Cylinder's baked model turns with the crank
	 * axis so its intake stays clear of the next cylinder along, and a plug that
	 * did not turn with it would come up through the intake flange.
	 */
	public static final PartialModel SPARK_PLUG_X = block("spark_plug_x");
	public static final PartialModel SPARK_PLUG_Z = block("spark_plug_z");

	/**
	 * Main journals, crank webs, counterweights and the offset crank pin.
	 * Authored at crank angle 0 - pin at bottom dead centre.
	 */
	public static final PartialModel[] CRANK_ASSEMBLY_X = staged("crank_assembly_x");
	public static final PartialModel[] CRANK_ASSEMBLY_Z = staged("crank_assembly_z");

	/**
	 * The camshaft, turning at half crank speed in its cradle on the intake flank.
	 *
	 * <p>Authored about the <b>block centre</b> rather than about its real axis, and
	 * translated onto that axis by the renderer. Create's {@code rotateCentered}
	 * pivots about the block's own centre and nothing else, so a part that turns
	 * somewhere else is moved into place after it has been turned - which also keeps
	 * the offset in exactly one place instead of baked into the geometry.
	 */
	public static final PartialModel CAMSHAFT_RUNNING_X = block("camshaft_running_x");
	public static final PartialModel CAMSHAFT_RUNNING_Z = block("camshaft_running_z");

	/**
	 * The same shaft with its timing gear on the end, drawn by the engine's FIRST
	 * section only - an engine has one timing drive, and it goes at the free end.
	 */
	public static final PartialModel CAMSHAFT_DRIVE_X = block("camshaft_running_drive_x");
	public static final PartialModel CAMSHAFT_DRIVE_Z = block("camshaft_running_drive_z");

	/** The gear the crankshaft turns, meshing with the camshaft's own. */
	public static final PartialModel TIMING_GEAR_X = block("timing_gear_x");
	public static final PartialModel TIMING_GEAR_Z = block("timing_gear_z");

	/** The case those two run in. Static: nothing about it moves. */
	public static final PartialModel TIMING_CASE_X = block("timing_case_x");
	public static final PartialModel TIMING_CASE_Z = block("timing_case_z");

	/**
	 * The three moving parts of one cylinder's valve gear: the pushrod the lobe
	 * lifts, the rocker it swings, and the valve that rocker presses off its seat.
	 *
	 * <p>Each is authored about the block centre in X, so one model serves both of a
	 * cylinder's valves and the renderer places each at its own bore position. The
	 * pushrod and the valve only ever translate; the rocker turns, so its pivot is on
	 * the block centre for the same reason the camshaft's axis is.
	 *
	 * <p>The valve is the one part with two models: the intake valve in bright
	 * steel and the exhaust valve with its spring and retainer heat-coloured. Same
	 * geometry, so the rocker meets both identically; the material is what tells a
	 * player which of the two just moved.
	 */
	public static final PartialModel PUSHROD_X = block("pushrod_x");
	public static final PartialModel PUSHROD_Z = block("pushrod_z");
	public static final PartialModel ROCKER_X = block("rocker_x");
	public static final PartialModel ROCKER_Z = block("rocker_z");
	public static final PartialModel INTAKE_VALVE_X = block("intake_valve_x");
	public static final PartialModel INTAKE_VALVE_Z = block("intake_valve_z");
	public static final PartialModel EXHAUST_VALVE_X = block("exhaust_valve_x");
	public static final PartialModel EXHAUST_VALVE_Z = block("exhaust_valve_z");

	/**
	 * The spinning flywheel: rim, spokes, hub <i>and</i> the shaft through the
	 * block. The shaft turns with everything else rather than being left in the
	 * baked model, so no part of the output side is visibly stationary.
	 */
	public static final PartialModel FLYWHEEL_WHEEL_X = block("flywheel_wheel_x");
	public static final PartialModel FLYWHEEL_WHEEL_Z = block("flywheel_wheel_z");

	/**
	 * The burn inside the combustion chamber: a thin disc filling the top of the
	 * bore, drawn translucent and at full brightness for a few ticks. A partial
	 * model rather than a particle so its lifetime is exactly the simulation's and
	 * its cost does not grow with engine speed.
	 */
	/** One model for all four directions: the renderer turns it with the block. */
	public static final PartialModel RADIATOR_FAN = block("radiator_fan");
	public static final PartialModel COMBUSTION_FLASH = block("combustion_flash");

	/**
	 * The carburetor's throttle lever. Authored with its pivot on the block
	 * centre so {@code rotateCentered} turns it about the throttle shaft; the
	 * renderer then translates it onto the shaft's real position.
	 *
	 * <p>The quarter turn between the two variants is about that same block
	 * centre, so the pivot is in the middle of both of them and the trick still
	 * works on either axis - only the shaft it is translated onto, and the
	 * direction it swings about, change with the engine.
	 */
	public static final PartialModel THROTTLE_LEVER_X = block("throttle_lever_x");
	public static final PartialModel THROTTLE_LEVER_Z = block("throttle_lever_z");

	/**
	 * The air cleaner, drawn only when one is installed. Authored directly in
	 * Carburetor block space, so it needs no transform at all - one copy per axis,
	 * because it is clamped to the air horn on the intake side rather than
	 * standing on the middle of the block.
	 */
	public static final PartialModel AIR_FILTER_X = block("air_filter_x");
	public static final PartialModel AIR_FILTER_Z = block("air_filter_z");

	/** One partial per {@link WearLook}, indexed by its ordinal. */
	private static PartialModel[] staged(String path) {
		WearLook[] looks = WearLook.values();
		PartialModel[] models = new PartialModel[looks.length];
		for (WearLook look : looks)
			models[look.ordinal()] = block(path + look.suffix());
		return models;
	}

	private static PartialModel block(String path) {
		return PartialModel.of(EngineeredCombustion.asResource("block/" + path));
	}

	/** Forces static initialisation of this class. */
	public static void init() {
	}
}
