import dev.engineeredcombustion.content.engine.CylinderFiringMonitor;
import dev.engineeredcombustion.content.engine.EngineTuning;
import dev.engineeredcombustion.content.engine.EngineVoice;

/**
 * How size, load and wear colour the sound, and that none of it can be heard from an
 * engine that is not firing. Exits non-zero on any failure.
 */
public class EngineVoiceTests {

	static int failures = 0;

	static void check(String name, boolean ok, String detail) {
		System.out.printf("%s %-62s %s%n", ok ? "PASS" : "FAIL", name, detail);
		if (!ok)
			failures++;
	}

	public static void main(String[] args) {
		layouts();
		load();
		wear();
		silence();
		monitor();
		smoothing();
		System.out.println(failures == 0 ? "\nall checks passed" : "\n" + failures + " FAILURES");
		System.exit(failures == 0 ? 0 : 1);
	}

	/** Cylinder 0 of a healthy engine at half load. */
	static float pitch(int cylinders) {
		return EngineVoice.pulsePitch(cylinders, 0, 0.5F, 1.0F);
	}

	static void layouts() {
		boolean rising = true;
		for (int n = 2; n <= EngineTuning.MAX_CYLINDERS; n++)
			rising &= pitch(n) > pitch(n - 1) * 1.04F
				&& EngineVoice.mechanicalPitch(n) > EngineVoice.mechanicalPitch(n - 1);
		check("each layout is pitched clearly above the one before", rising,
			String.format("%.3f %.3f %.3f %.3f", pitch(1), pitch(2), pitch(3), pitch(4)));
		boolean distinct = true;
		for (int a = 0; a < 4; a++)
			for (int b = 0; b < a; b++)
				distinct &= EngineVoice.pulsePitch(4, a, 0, 1) != EngineVoice.pulsePitch(4, b, 0, 1);
		check("no two cylinders of an inline-4 sound the same", distinct, "");
	}

	static void load() {
		float light = EngineVoice.pulseGain(2, 0.5F, 0.0F, 1.0F);
		float heavy = EngineVoice.pulseGain(2, 0.5F, 1.0F, 1.0F);
		check("load is heard: louder", heavy > light * 1.2F, String.format("%.3f -> %.3f", light, heavy));
		check("  and lower", EngineVoice.pulsePitch(2, 0, 1.0F, 1.0F) < EngineVoice.pulsePitch(2, 0, 0.0F, 1.0F), "");
		check("  and the load layer comes up", EngineVoice.loadLayerVolume(2, 2, 0.5F, 1.0F) > 3.0F
			* EngineVoice.loadLayerVolume(2, 2, 0.5F, 0.0F), "");
	}

	static void wear() {
		float worn = 0.6F;
		check("a leaking cylinder fires weaker", EngineVoice.pulseGain(1, 0.5F, 0.5F, worn) < 0.85F
			* EngineVoice.pulseGain(1, 0.5F, 0.5F, 1.0F), "");
		check("  and less evenly", EngineVoice.pulseUnevenness(worn) > 1.5F
			&& EngineVoice.pulseUnevenness(1.0F) == 1.0F, "");
		check("worn bearings make the bed louder", EngineVoice.mechanicalGain(2, 0.5F, 1.0F) > 1.3F
			* EngineVoice.mechanicalGain(2, 0.5F, 0.0F), "");
	}

	static void silence() {
		check("no load layer without combustion, at any throttle and load",
			EngineVoice.loadLayerVolume(0, 4, 1.0F, 1.0F) == 0.0F, "");
		check("a dead cylinder thins it out", EngineVoice.loadLayerVolume(3, 4, 1.0F, 1.0F) < EngineVoice
			.loadLayerVolume(4, 4, 1.0F, 1.0F), "");
	}

	static void monitor() {
		CylinderFiringMonitor monitor = new CylinderFiringMonitor();
		check("nothing is firing to begin with", monitor.firingCount(4) == 0 && !monitor.isSteady(), "");
		// 192 RPM is 57.6 degrees a tick: a cycle is 12.5 ticks.
		for (int tick = 0; tick < 200; tick++) {
			monitor.tick(192.0F, 4);
			if (tick % 3 == 0)
				monitor.onCombustion(tick / 3 % 4);
		}
		check("four cylinders in turn are steady", monitor.isSteady() && monitor.firingCount(4) == 4, "");
		for (int tick = 0; tick < 100; tick++)
			monitor.tick(0.0F, 4);
		check("a stopped engine is not steady, however recently it fired", !monitor.isSteady(), "");
		monitor.reset();
		check("reset forgets", monitor.firingCount(4) == 0, "");
	}

	static void smoothing() {
		float pitch = 0.8F;
		float largest = 0.0F;
		for (int tick = 0; tick < 20; tick++) {
			float next = EngineVoice.approachPitch(pitch, 1.28F);
			largest = Math.max(largest, next - pitch);
			pitch = next;
		}
		check("a jump in speed is a glide in pitch", largest < 0.13F && Math.abs(pitch - 1.28F) < 0.01F,
			String.format("largest step %.3f, %.3f after a second", largest, pitch));
	}
}
