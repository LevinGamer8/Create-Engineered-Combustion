#!/usr/bin/env python3
"""Generates every engine block/item model for Create: Engineered Combustion.

The whole assembled engine is laid out here in ONE coordinate system so that
parts which belong to different blocks still line up. World Y is measured from
the bottom of the Crankshaft block:

    crankshaft block   y   0 .. 16
    cylinder  block    y  16 .. 32
    carburetor block   y  32 .. 48

Models are authored for a crank axis along X; the _z variants are produced by
transposing X and Z (the mechanism is mirror-symmetric about its swing plane at
crank angle 0, so a transpose places it correctly).

UVs are written explicitly and clamped to [0,16]. Several elements deliberately
poke out of their block to knit neighbouring blocks together, and Minecraft's
default UVs would run off the edge of the sprite for those.

<h2>Why elements are specs and not model JSON</h2>
Geometry is authored as plain cuboid specs and only turned into model JSON by
{@link bake}, which runs two passes first:

*face culling* drops quads that other elements of the same model bury. Nothing
can ever see them, but the chunk mesh still carries them.

*separation* pulls apart quads that face the same way, sit in exactly the same
plane and overlap in area. The depth buffer cannot order such a pair, so it
shimmers as the camera moves - and on the parts a block entity renderer turns
(crankshaft, connecting rod, flywheel) the geometry itself moves, so the
shimmer becomes a flicker that follows the engine's speed.

Both passes need to see a whole model at once, which is why they cannot happen
in the helpers that build the parts. `tools/check_models.py` re-derives both
invariants from the written JSON, so they stay enforced rather than assumed.
"""
import copy
import json
import math
import os
import pathlib

ROOT = str(pathlib.Path(__file__).resolve().parents[1]
            / "src/main/resources/assets/engineered_combustion/models")
NS = "engineered_combustion:"

# ---------------------------------------------------------------------------
# Mechanism geometry. Must match CrankMath in the Java sources.
# ---------------------------------------------------------------------------
CRANK_AXIS_Y = 8.0    # world Y of the main journal centreline
CRANK_R = 3.0         # crank radius -> 6 unit stroke
ROD_L = 14.5          # wrist pin to crank pin
BORE_MIN, BORE_MAX = 3.4, 12.6
WRIST_AUTHOR_Y = 8.0  # piston/rod are authored with the wrist pin here


# ---------------------------------------------------------------------------
# THE VALVETRAIN, and the horizontal line it draws down the engine
# ---------------------------------------------------------------------------
# Milestone 15B's four-stroke needs a camshaft, pushrods, rockers and valves,
# and the multi-cylinder visual problem needs something that runs the LENGTH of
# the engine. Those are the same thing, so they are solved as one.
#
# Everything lives outboard of the intake flank, at negative Z, in three stacked
# bands that each run unbroken from one end of the engine to the other:
#
#     y  4.4 ..  8.4   camshaft, in its cradle, on the crankcase
#     y  8.4 .. 17.6   pushrods, rising past the barrel
#     y 19.2 .. 20.6   rocker shaft and rockers, over the head
#
# Three continuous horizontal lines against four repeated cylinder modules is
# what makes an inline-4 read as one machine. It is also, exactly, what an
# exposed overhead-valve engine looks like - so nothing here is decoration
# bolted on to solve a composition problem; it is the mechanism the simulation
# already runs, drawn where it actually is.
#
# THE +Z FLANK IS THE EXHAUST SIDE. It was kept clear while the valvetrain went
# in for exactly this, so the valvetrain takes the intake side, the intake
# manifold rail sits above the rockers, and the +Z flank carries the exhaust
# header, its log collector and the outlet - see exhaust_elements.
# HOW FAR IT MAY STAND PROUD. The engine's own rule is that geometry leaves its
# block vertically and not sideways, because a part reaching sideways lands in
# whatever the player built next to it and hangs in the air - which is how the
# spark plug once came to look like it was floating. The valve gear is the one
# deliberate exception, and it is bounded rather than waved through: nothing here
# reaches more than VALVETRAIN_REACH out, and only on the intake flank.
#
# It earns the exception by being the opposite of a floating part. It is one
# assembly running the entire length of the engine, carried by a cradle on the
# crankcase, guided on every cylinder and hung off one shaft over every head -
# so it reads as the gear on the side of a machine rather than as a fragment
# beside it. tools/check_models.py enforces the bound.
VALVETRAIN_REACH = 2.0

# THE EXHAUST'S OWN BOUND, on the opposite flank. The same argument as the valve
# gear's and the same shape of exception: the exhaust is one run from the first
# port to the outlet, carried on the head of every cylinder, so it reads as the
# hot side of the machine and not as a pipe hung beside it. It may stand this far
# proud of the +Z face and no further; tools/check_models.py enforces it.
EXHAUST_REACH = 2.75

# CAM_CY/CAM_CZ, VALVE_X, ROCKER_PIVOT_* and VALVE_LIFT are duplicated in
# src/main/java/dev/engineeredcombustion/client/EngineValvetrain.java, which is
# where the renderers read them, and in tools/preview_engine.py, which is where
# they get looked at. Three files, one mechanism: the day any two disagree, a
# pushrod stops touching its lobe and nobody can say which is wrong. Change them
# together or not at all.
CAM_CZ = -0.9           # camshaft centreline, just proud of the crankcase's flank
CAM_CY = 4.5            # low in the crankshaft block, under the cutaway window so
                        # it never hides the crank a player is meant to watch
CAM_R = 0.95            # journal radius
CAM_BASE_R = 1.3        # lobe base circle: the part the follower rides doing nothing
PUSHROD_CZ = -0.9       # pushrods run straight up from the cam, clear of the fins
PUSHROD_R = 0.45
# Where each lobe's nose is authored to point, as a (z, y) unit vector, so that
# the shaft turned to that valve's peak-lift cam angle has the nose up under the
# follower. Intake peaks at cam 315 and exhaust at cam 225 - a quarter turn
# apart, always, because their windows are always 180 cycle degrees apart - and
# a nose that has to be up at cam L is authored at (cos L, -sin L).
CAM_LOBE_NOSE = ((0.7071, 0.7071), (0.7071, -0.7071))

# THE TIMING POCKET: the machined opening in the controller section's crankcase
# that the timing drive lives in, as (x0, x1, depth in z). Everything in the
# crankcase and the cam cradle steps around this box, and everything the drive
# renderer draws lives inside it, so a turning gear never passes through a
# casting. It sits at the free end of the engine, which is where a timing case
# goes, and it is on the controller's section because an engine has one drive.
TIMING_POCKET = (1.0, 3.6, 1.3, 11.0, 2.7)   # x0, x1, y0, y1, depth in z
VALVE_CZ = 5.6          # valve stems, over the bore and clear of the manifold runner
VALVE_X = (5.0, 11.0)   # intake and exhaust, side by side across the bore
ROCKER_PIVOT_Y = 19.9   # cylinder-local, above the head and below the manifold rail
ROCKER_PIVOT_Z = 0.2    # inboard of the pushrods, so the short arm reaches out to them
VALVE_LIFT = 1.1        # how far a valve travels off its seat, in model units
# Lobe tip radius, and it is DERIVED. A follower riding a lobe rises by exactly
# the difference between the base circle and the nose, so a lobe whose
# eccentricity did not equal the lift would have its pushrod float clear of the
# nose at full lift - which is precisely what happened while this was a number of
# its own, and is the kind of thing nobody sees until they look for it.
CAM_LOBE_R = CAM_BASE_R + VALVE_LIFT

# WHERE THE CASTING HAS TO GET OUT OF THE LOBES' WAY.
#
# A lobe sweeps a circle of CAM_LOBE_R about an axis only CAM_CZ outside the
# block, so anything on the intake flank inside that circle is something the
# nose passes through - and the crankcase's own lower rail was. The gallery is
# machined out to a thin web over the bands the lobes actually swing in, and the
# rail is left full depth between them, which is what a cam-in-block engine
# looks like and what leaves solid casting for the controls to sit on.
CAM_GALLERY_BANDS = tuple((x - 1.5, x + 1.5) for x in VALVE_X)
CAM_GALLERY_Z = 1.9     # the web's inner face: CAM_LOBE_R clear of the axis
HEAD_TOP = 17.8         # where the head casting stops, and the valves emerge


def r2(v):
    v = round(v + 0.0, 3)
    return int(v) if float(v).is_integer() else v


def fit(a0, a1):
    """Slides a UV span back inside [0,16] without shrinking it.

    Parts that stick out of their block would otherwise index past the edge of
    their sprite in the atlas and bleed into a neighbouring texture. Sliding
    rather than clamping keeps the texel density identical to every other face.
    """
    if a1 - a0 >= 16.0:
        return 0.0, 16.0
    if a0 < 0.0:
        return 0.0, a1 - a0
    if a1 > 16.0:
        return a0 - (a1 - 16.0), 16.0
    return a0, a1


def uv(a0, b0, a1, b1):
    a0, a1 = fit(a0, a1)
    b0, b1 = fit(b0, b1)
    return [r2(a0), r2(b0), r2(a1), r2(b1)]


FACE_ORDER = ("north", "east", "south", "west", "up", "down")
# face -> (axis index, which end of the box the face sits on)
FACE_AXIS = {"east": (0, 1), "west": (0, 0), "up": (1, 1),
             "down": (1, 0), "south": (2, 1), "north": (2, 0)}
# X <-> Z renames the horizontal faces.
FACE_SWAP = {"north": "west", "west": "north", "south": "east", "east": "south",
             "up": "up", "down": "down"}

# How far a losing quad steps out of a contested plane, in model units. Small
# enough to be a fortieth of a texel at the 32px the block textures are drawn
# at - invisible - and still far enough apart for the depth buffer to order the
# pair at any distance the model is more than a few pixels tall at.
SEPARATION = 0.02


def el(frm, to, tex, faces=None, uvs=None):
    """One cuboid, as a spec. `tex` is the default texture ref for all six
    faces; `faces` overrides individual ones, `uvs` overrides individual face
    UVs. `bake` turns a list of these into model JSON."""
    return {"from": [float(c) for c in frm], "to": [float(c) for c in to],
            "tex": tex, "faces": dict(faces or {}), "uvs": dict(uvs or {})}


def transpose(spec):
    """X <-> Z. Swaps the horizontal faces to match."""
    f, t = spec["from"], spec["to"]
    out = dict(spec)
    out["from"] = [f[2], f[1], f[0]]
    out["to"] = [t[2], t[1], t[0]]
    out["faces"] = {FACE_SWAP[k]: v for k, v in spec["faces"].items()}
    out["uvs"] = {FACE_SWAP[k]: v for k, v in spec["uvs"].items()}
    return out


# A quarter turn about Y, the way a blockstate's `"y": 90` turns a baked model:
# clockwise seen from above, so north becomes east. Partial models are NOT
# affected by that blockstate rotation - see ECPartialModels - so anything a
# block entity renderer draws on an engine running along Z needs its own copy,
# and this is what produces it from the X original rather than from a second
# hand-authored table that could drift.
FACE_ROT_Y90 = {"north": "east", "east": "south", "south": "west",
                "west": "north", "up": "up", "down": "down"}


def rotate_y90(spec):
    """(x, z) -> (16 - z, x). Renames the horizontal faces to match."""
    f, t = spec["from"], spec["to"]
    out = dict(spec)
    out["from"] = [16.0 - t[2], f[1], f[0]]
    out["to"] = [16.0 - f[2], t[1], t[0]]
    out["faces"] = {FACE_ROT_Y90[k]: v for k, v in spec["faces"].items()}
    out["uvs"] = {FACE_ROT_Y90[k]: v for k, v in spec["uvs"].items()}
    return out


def shift(spec, dx, dy, dz):
    f, t = spec["from"], spec["to"]
    moved = dict(spec)
    moved["from"] = [f[0] + dx, f[1] + dy, f[2] + dz]
    moved["to"] = [t[0] + dx, t[1] + dy, t[2] + dz]
    return moved


def subtract(spec, holes):
    """`spec` with every box in `holes` cut out of it, as a list of specs.

    Minecraft has no boolean geometry, so a port with real depth - an opening, a
    tunnel behind it and a seat at the end - has to be the casting around it cut
    into the cuboids that are left. This does the cutting once, from the casting
    and the cavities, rather than by hand-authored fragments that would have to
    be re-derived every time a port moved.

    Each hole is a ((x0, y0, z0), (x1, y1, z1)) pair. Pieces keep the spec's
    texture and face overrides; the faces left facing into a cavity are covered
    by that cavity's lining, so what the casting's texture is there never shows.
    """
    pieces = [spec]
    for hole in holes:
        cut = []
        for piece in pieces:
            cut += _cut(piece, hole)
        pieces = cut
    # A sliver the CUT made thinner than this is two cavities' edges nearly
    # coinciding, not casting anyone can see; kept, the separation pass would
    # crush it to nothing. Parts that were authored thin - a lining, a seat
    # ring - keep their thickness and are not slivers.
    def sliver(piece):
        return any(piece["to"][i] - piece["from"][i] < SLIVER
                   and piece["to"][i] - piece["from"][i] < spec["to"][i] - spec["from"][i] - 1e-6
                   for i in range(3))
    return [piece for piece in pieces if not sliver(piece)]


SLIVER = 0.15


def _cut(spec, hole):
    (h0, h1), f, t = hole, spec["from"], spec["to"]
    if any(h1[i] <= f[i] + 1e-6 or h0[i] >= t[i] - 1e-6 for i in range(3)):
        return [spec]
    out, lo, hi = [], list(f), list(t)
    # Y first, so the slabs above and below a cavity stay whole - fewer, larger
    # pieces, and the ones a player sees most are not chopped up.
    for axis in (1, 0, 2):
        if h0[axis] > lo[axis] + 1e-6:
            a, b = list(lo), list(hi)
            b[axis] = h0[axis]
            out.append({**spec, "from": a, "to": b})
            lo[axis] = h0[axis]
        if h1[axis] < hi[axis] - 1e-6:
            a, b = list(lo), list(hi)
            a[axis] = h1[axis]
            out.append({**spec, "from": a, "to": b})
            hi[axis] = h1[axis]
    return out


def frame(frm, to, hole, tex):
    """A plate with a rectangular hole through it: a flange round an opening."""
    return subtract(el(frm, to, tex), [hole])


def steps(half, flat, corner):
    """The three-step section the engine was authored with.

    Returned widest-first as (half extent along x, half extent along z) pairs:
    `half` is the outer radius across the flats, `flat` the half width of the
    flat itself, `corner` the radius of the chamfer box.
    """
    return [(half, flat), (corner, corner), (flat, half)]


def fine_steps(half, flat, corner):
    """The same section with the two chamfers split in half again.

    Twenty sides instead of twelve. Worth it on the parts a player watches move
    - the piston travelling in an open bore is the whole point of the cutaway
    cylinder - and not worth the elements anywhere else.
    """
    return [(half, flat), ((half + corner) / 2, (flat + corner) / 2),
            (corner, corner), ((flat + corner) / 2, (half + corner) / 2),
            (flat, half)]


def round_section_x(cy, cz, x0, x1, section, tex):
    """A round section on a shaft that runs along X, built as strips.

    The same construction as round_section_at and for the same reason - strips
    partition the silhouette so no two boxes share a contested plane - but with
    the extrusion along the crank axis instead of up. Everything on the camshaft
    is a disc on a shaft, so this is how all of it is drawn.

    `section` is a widest-first list of (y half extent, z half extent) pairs.
    """
    out = []
    for k in range(len(section) - 1):
        (a, b), (inner, _) = section[k], section[k + 1]
        for sign in (-1, 1):
            y0, y1 = sorted((cy + sign * inner, cy + sign * a))
            out.append(el((x0, y0, cz - b), (x1, y1, cz + b), tex))
    a, b = section[-1]
    out.append(el((x0, cy - a, cz - b), (x1, cy + a, cz + b), tex))
    return out


def round_section_at(cx, cz, y0, y1, section, tex, top_tex=None):
    """A round section, centred anywhere in the block, built as strips.

    The obvious construction - one box per step, all sharing the section's full
    height - makes every step's top and bottom face land in the same plane as
    every other step's, so a piston crown is a stack of quads the depth buffer
    has to guess between. Cutting the same silhouette into vertical strips
    instead partitions it: the boxes touch but never overlap, so there is no
    contested plane to begin with, and the shared side walls are buried and get
    culled. It also keeps the translucent combustion flash from blending
    against itself where two steps would otherwise cross.

    `section` is a widest-first list of (x half extent, z half extent) pairs.
    """
    faces_top = {"up": top_tex} if top_tex else None
    out = []
    for k in range(len(section) - 1):
        (a, b), (inner, _) = section[k], section[k + 1]
        for sign in (-1, 1):
            x0, x1 = sorted((cx + sign * inner, cx + sign * a))
            out.append(el((x0, y0, cz - b), (x1, y1, cz + b), tex, faces_top))
    a, b = section[-1]
    out.append(el((cx - a, y0, cz - b), (cx + a, y1, cz + b), tex, faces_top))
    return out


def round_section(y0, y1, section, tex, top_tex=None):
    """The same round section, centred on the block - the piston and the hubs."""
    return round_section_at(8, 8, y0, y1, section, tex, top_tex)


# ---------------------------------------------------------------------------
# baking: cull what cannot be seen, separate what cannot be ordered
# ---------------------------------------------------------------------------
def _face_rect(box, axis):
    """The two extents of a box other than `axis`, as ((lo, hi), (lo, hi))."""
    return tuple((box[0][i], box[1][i]) for i in range(3) if i != axis)


def _face_area(box, axis):
    return math.prod(box[1][i] - box[0][i] for i in range(3) if i != axis)


def _overlap_area(a, b, axis):
    """Area shared by two boxes projected along `axis`; 0 if they miss."""
    area = 1.0
    for i in range(3):
        if i == axis:
            continue
        span = min(a[1][i], b[1][i]) - max(a[0][i], b[0][i])
        if span <= 1e-9:
            return 0.0
        area *= span
    return area


def cull(specs):
    """Drop every face that another element of the same model buries.

    Conservative on purpose: a face only goes when one single element both
    stands on its outward side and spans it on both other axes. A face covered
    by two elements between them stays, because proving that case needs real
    area subtraction and getting it wrong punches a hole in a model.

    Runs after separation, on final coordinates, so "spans it" can be exact:
    nothing is going to move afterwards and open a gap behind a culled quad.
    """
    boxes = [(s["from"], s["to"]) for s in specs]
    for i, spec in enumerate(specs):
        a = boxes[i]
        for face in list(spec["live"]):
            axis, side = FACE_AXIS[face]
            plane = a[side][axis]
            others = [k for k in range(3) if k != axis]
            rect = _face_rect(a, axis)
            for j, b in enumerate(boxes):
                if i == j:
                    continue
                # the neighbour has to stand on the side the face looks at
                if side == 1:
                    if not (b[0][axis] <= plane + 1e-9
                            and b[1][axis] > plane + 1e-9):
                        continue
                elif not (b[1][axis] >= plane - 1e-9
                          and b[0][axis] < plane - 1e-9):
                    continue
                if all(b[0][k] <= lo + 1e-9 and b[1][k] >= hi - 1e-9
                       for k, (lo, hi) in zip(others, rect)):
                    spec["live"].discard(face)
                    break


def separate(specs):
    """Step co-planar, same-facing, overlapping quads out of each other's plane.

    Every quad sharing a plane is a node; two are joined when they overlap in
    area, because only then can the depth buffer see both at one pixel. Greedy
    colouring on that graph gives each node the lowest step that none of its
    neighbours took, so the widest face in a contested plane never moves at all
    and the rest give way by the smallest amount that separates them.
    """
    boxes = [(s["from"], s["to"]) for s in specs]
    planes = {}
    for i, spec in enumerate(specs):
        for face in spec["live"]:
            axis, side = FACE_AXIS[face]
            planes.setdefault((axis, side, round(boxes[i][side][axis], 4)),
                              []).append(i)

    moves = []
    for (axis, side, _plane), members in sorted(planes.items()):
        if len(members) < 2:
            continue
        members.sort(key=lambda i: -_face_area(boxes[i], axis))
        taken = {}
        for i in members:
            used = {taken[j] for j in taken
                    if _overlap_area(boxes[i], boxes[j], axis) > 0.0}
            step = 0
            while step in used:
                step += 1
            taken[i] = step
            if step:
                moves.append((i, axis, side, step))

    for (i, axis, side, step) in moves:
        spec = specs[i]
        end = "to" if side == 1 else "from"
        spec[end][axis] += -SEPARATION * step if side == 1 else SEPARATION * step
        thickness = spec["to"][axis] - spec["from"][axis]
        if thickness < 0.1:
            raise AssertionError(
                f"separation collapsed an element to {thickness:.3f} units "
                f"thick: {spec['from']} -> {spec['to']}")


def bake(specs):
    """Specs -> model JSON elements, culled and separated."""
    live = []
    for spec in specs:
        spec = copy.deepcopy(spec)
        spec["live"] = set(FACE_ORDER)
        live.append(spec)
    separate(live)
    cull(live)

    out = []
    for spec in live:
        if not spec["live"]:
            continue      # wholly enclosed by other elements - it draws nothing
        x0, y0, z0 = spec["from"]
        x1, y1, z1 = spec["to"]
        # world-aligned UVs: horizontal axes map straight through, vertical is
        # flipped so v grows downwards like every other Minecraft texture.
        default_uv = {
            "down": uv(x0, z0, x1, z1),
            "up": uv(x0, z0, x1, z1),
            "north": uv(x0, 16 - y1, x1, 16 - y0),
            "south": uv(x0, 16 - y1, x1, 16 - y0),
            "west": uv(z0, 16 - y1, z1, 16 - y0),
            "east": uv(z0, 16 - y1, z1, 16 - y0),
        }
        faces = {}
        for face in FACE_ORDER:
            if face not in spec["live"]:
                continue
            faces[face] = {"uv": spec["uvs"].get(face, default_uv[face]),
                           "texture": "#" + spec["faces"].get(face, spec["tex"])}
        out.append({"from": [r2(c) for c in spec["from"]],
                    "to": [r2(c) for c in spec["to"]],
                    "faces": faces, "shade": True})
    return out


def write(path, model):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as f:
        json.dump(model, f, indent=2)
        f.write("\n")
    elements = model.get("elements", [])
    quads = sum(len(e["faces"]) for e in elements)
    print(f"wrote {path:34s} {len(elements):3d} elements {quads:4d} quads")


def model(textures, specs, parent="minecraft:block/block", display=None):
    out = {"parent": parent,
           "textures": {k: (v if ":" in v else NS + "block/" + v)
                        for k, v in textures.items()}}
    if display:
        # Only the contexts named here are overridden; the rest still come from
        # block/block, so held/framed poses stay consistent with every other
        # block item.
        out["display"] = display
    out["elements"] = bake(specs)
    return out


# Wear stages of the moving parts, in the order client/WearLook.java declares
# them after CLEAN. Each staged model is a child of the clean one that swaps
# textures only, so wear can never change a part's shape - and the item models
# pick between them with the `engineered_combustion:wear` property, whose value
# is the WearLook ordinal.
WEAR_STAGES = ("used", "worn", "critical")


def wear_variant(parent, textures):
    return {"parent": NS + parent,
            "textures": {k: NS + "block/" + v for k, v in textures.items()}}


def wear_overrides(item):
    return [{"predicate": {NS + "wear": float(i + 1)},
             "model": NS + f"item/{item}_{stage}"}
            for i, stage in enumerate(WEAR_STAGES)]


def fluid_bucket(fluid):
    """Vanilla's own bucket with the fluid masked into it.

    NeoForge's fluid_container model draws minecraft:item/bucket and fills the
    mouth with the fluid's still sprite, so these buckets are vanilla buckets -
    including under any resource pack that repaints vanilla's - and only the
    contents tell them apart.
    """
    return {"parent": "neoforge:item/bucket",
            "loader": "neoforge:fluid_container",
            "fluid": NS + fluid}


# Parts that deliberately do not fill their block look lost in an inventory
# slot at the standard 0.625, so their icons are scaled up.
#
# What "correct" means here is measurable rather than a matter of taste: a full
# block item at the standard 0.625 covers about 26 units of screen at the
# standard pose, so a part scaled until its own longest projected span reaches
# the same 26 fills the slot exactly as a block does and no more. Anything past
# that is cropped by the slot, which is worse than being small.
def gui_scale(scale, rotation=(30, 225, 0)):
    return {"gui": {"rotation": list(rotation), "translation": [0, 0, 0],
                    "scale": [scale, scale, scale]}}


def long_part_display(gui, rotation=(30, 225, 0)):
    """The display block for a part that is a SHAFT rather than a box.

    Three contexts need saying for one, and only three:

      * <b>gui</b> - as gui_scale, above.
      * <b>ground</b> - block/block drops items at 0.25, which is right for a
        cube and wrong for a shaft: a quarter-scale shaft on the floor is a
        four-unit sliver in the grass, and a player who drops one has to hunt
        for it. Scaled up and lifted so it lies on the ground legibly.
      * <b>fixed</b> - an item frame shows the model face-on at the default
        rotation, which for a part authored along X is dead end-on: a frame
        would show a Camshaft as a gear and nothing else. Turned to the same
        pose the inventory uses so the frame shows the part.

    The two held poses are deliberately left to block/block. Every other engine
    part in this mod inherits them, a shaft carried like a rod reads perfectly
    well at [75, 45], and one part posing differently in the hand from the rest
    of the set would be the odd thing rather than the fixed one.
    """
    return {"gui": {"rotation": list(rotation), "translation": [0, 0, 0],
                    "scale": [gui, gui, gui]},
            "ground": {"rotation": [0, 0, 0], "translation": [0, 3, 0],
                       "scale": [0.4, 0.4, 0.4]},
            "fixed": {"rotation": [0, 235, 0], "translation": [0, 0, 0],
                      "scale": [0.62, 0.62, 0.62]}}


def sprite_item(path):
    """A flat 16x16 item icon.

    Used for the small parts and the consumables rather than a cuboid model.
    A spark plug is three millimetres of hex and a ceramic body: rendered as
    geometry at inventory scale it is a grey stick, where a drawn icon keeps the
    silhouette a player recognises without reading the name. Vanilla makes the
    same call for every one of its own small items.
    """
    return {"parent": "minecraft:item/generated",
            "textures": {"layer0": NS + "item/" + path}}


# ===========================================================================
# CRANKCASE - the static half of the Crankshaft block
# ===========================================================================
# Interior cavity: x 2..14, y 3..13, z 2.5..13.5. Everything that rotates is
# sized to stay inside it (max swept radius 4.87 against a 5.0 limit).
CASE_TEX = {"particle": "crankshaft", "case": "crankshaft", "pan": "oil_pan",
            "cast": "cast_iron", "deck": "crankcase_deck", "steel": "journal",
            "brass": "brass", "ind": "indicator_off"}


# The ignition switch. It is the engine's primary control now that redstone is
# optional, so it is modelled rather than implied - a player has to be able to
# see whether the engine is switched on without wearing goggles.
#
# It lives on the solid lower rail beside the tell-tale, for the same reason the
# tell-tale does: over a window it would float in the opening with the crank
# visible behind it. That rail is only three units tall, so the switch is small
# and its travel is short; what makes the two positions readable at a glance is
# that the knob moves from below the pivot to above it.
# MOVED, and not for looks: at its old place the exhaust lobe swept straight
# through it. The bands the lobes swing in are CAM_GALLERY_BANDS, and this is
# the widest piece of solid rail outside them - so the switch is on full-depth
# casting, in front of nothing, and out of the valve gear's way.
SWITCH_X0, SWITCH_X1 = 12.55, 14.75


def ignition_switch_elements(ignition_on, near_flank):
    """One ignition switch, on one flank of the crankcase.

    `near_flank` selects the flank at low z; the other one is the same switch
    mirrored through the middle of the block, so the engine reads the same from
    whichever side the player walks up to.

    Nothing reaches z = 0 exactly: a face in the block's own boundary plane
    would z-fight with whatever solid block is placed against the crankcase.
    """
    def part(x0, y0, x1, y1, za, zb, tex):
        z0, z1 = (za, zb) if near_flank else (16.0 - zb, 16.0 - za)
        return el((x0, y0, z0), (x1, y1, z1), tex)

    e = [
        part(SWITCH_X0, 2.2, SWITCH_X1, 4.9, 0.1, 0.7, "cast"),      # mounting plate
        part(13.2, 3.1, 14.1, 4.0, 0.05, 0.9, "steel"),            # pivot boss
    ]
    if ignition_on:
        e.append(part(13.4, 3.55, 13.9, 4.65, 0.2, 0.78, "steel"))   # arm, raised
        e.append(part(13.1, 4.05, 14.2, 4.75, 0.06, 0.98, "brass"))  # knob
    else:
        e.append(part(13.4, 2.45, 13.9, 3.55, 0.2, 0.78, "steel"))   # arm, dropped
        e.append(part(13.1, 2.35, 14.2, 3.05, 0.06, 0.98, "brass"))
    return e


def crankcase_elements(ignition_on=False, joined=False):
    """One crankcase section.

    `joined` means another crankshaft section sits against this one's NEGATIVE
    axial face, i.e. this is not the first cylinder of its engine. It is what
    turns a row of sections into ONE casting, and it does four things:

    * the machined top deck, the bottom joint band, the pan lip and the oil
      gallery all run 0.5 PAST the negative boundary instead of stopping 0.5
      short of it, so each meets the neighbouring section's own face to face and
      the four run unbroken from one end of an inline-4 to the other;
    * a main bearing cap straddles the seam, so the joint reads as the bolted
      main bearing it is rather than as two machines standing next to each
      other;
    * and the IGNITION SWITCH is left off. An engine has one ignition, on its
      controller - the section at the negative end of the run, which is the only
      section with nothing joined behind it - so an inline-4 carries one switch,
      not four. Four identical controls in a row is the single loudest way of
      saying "these are four separate engines", and it was never true.

    Only the negative side is tested, because a seam has two sides and only one
    of them needs to reach across it - testing both would put two decks, two
    bands and two bearing caps in the same place.

    The running tell-tale stays on every section, and deliberately: it is an
    indicator rather than a control, and a lamp per bore is how a long engine
    shows at a glance that it is live from wherever the player is standing.

    Nothing else is conditional. The end walls stay: two of them between
    adjacent throws is a 4-unit main bearing web, which is exactly what an inline
    engine has there, and their touching faces point away from each other so
    nothing z-fights.
    """
    # Everything that has to cross a seam starts here when there is a section
    # behind, and 0.5 inside the block when there is not. The far end always
    # stops at 15.5, where the next section's -0.5 meets it exactly - so an
    # engine of any length is continuous in the middle and cleanly finished at
    # both ends, from one flag.
    back = -0.5 if joined else 0.5
    e = []
    # --- crankcase floor, and the block rail the oil pan bolts to. The rail
    # crosses every seam like the deck does, so the pan below meets one
    # continuous joint rather than a row of separate bottom plates.
    e.append(el((1.5, 0.6, 2.0), (14.5, 3.0, 14.0), "case"))
    e.append(el((back, 0.0, 0.9), (15.5, 1.4, 15.1), "deck"))
    # --- THE OIL PAN: one pan under the whole engine.
    # See oil_pan_elements. Every section carries its own length of it, and it
    # crosses every seam, so an inline-4 has one pan four bays long.
    e += oil_pan_elements(back)
    # --- side walls, cut away so the crank is visible ---------------------
    #
    # The intake flank of the FIRST section is cut away twice: once for the crank,
    # as every section is, and once more for the timing pocket - see
    # TIMING_POCKET, which is where the drive gear and the camshaft's own gear
    # live. That pocket is on the controller's section only, because an engine
    # has one timing drive, and it is at the free end because that is where a
    # timing case goes.
    px0, px1, py0, py1, pz = TIMING_POCKET
    for z0, z1 in ((0.5, 2.5), (13.5, 15.5)):
        pocket = not joined and z0 < 8.0
        # The rails and the front post, cut around the pocket where they cross it
        # and drawn whole where they do not.
        # THE CAM GALLERY, on the intake flank only: the lower rail is machined
        # back to a thin web over the bands the lobes swing in, and left at full
        # depth between them. See CAM_GALLERY_BANDS.
        runs = []
        for y0, y1, a, b in ((2.0, 5.0, 1.0, 15.0), (12.8, 14.0, 1.0, 15.0),
                             (2.0, 5.0, 1.0, 3.5), (5.0, 14.0, 1.0, 3.5)):
            if z0 > 8.0 or y0 >= 5.0:
                runs.append((y0, y1, a, b, z0))
                continue
            edge = a
            for band0, band1 in CAM_GALLERY_BANDS:
                band0, band1 = max(band0, a), min(band1, b)
                if band1 <= edge + 0.05 or band1 <= band0 + 0.05:
                    continue
                if band0 > edge + 0.05:
                    runs.append((y0, y1, edge, band0, z0))
                runs.append((y0, y1, band0, band1, CAM_GALLERY_Z))
                edge = band1
            if edge < b - 0.05:
                runs.append((y0, y1, edge, b, z0))
        for y0, y1, a, b, zg in runs:
            if not (pocket and a < px1 and b > px0 and y0 < py1 and y1 > py0):
                e.append(el((a, y0, zg), (b, y1, z1), "case"))
                continue
            if a < px0 - 0.2:
                e.append(el((a, y0, zg), (px0, y1, z1), "case"))
            if px1 < b - 0.2:
                e.append(el((px1, y0, zg), (b, y1, z1), "case"))
            # The wall behind the pocket, so the gears are seen against a
            # machined face and not against a hole into nothing.
            if pz < z1:
                e.append(el((max(a, px0), y0, pz), (min(b, px1), y1, z1), "case"))
            # And whatever of this piece lies above or below the opening.
            if y1 > py1 + 0.2:
                e.append(el((max(a, px0), py1, zg), (min(b, px1), y1, z1), "case"))
            if y0 < py0 - 0.2:
                e.append(el((max(a, px0), y0, zg), (min(b, px1), py0, z1), "case"))
        e.append(el((12.5, 2.0, z0), (15.0, 14.0, z1), "case"))    # post
    # --- the cam side is CLOSED behind the crank.
    # Both flanks used to be open, so the crank was seen through the engine and
    # out of the other side - which is what a cage looks like, not a casting. The
    # exhaust flank keeps its window; on the intake flank a wall stands just
    # inboard of the cam's sweep, so the crank is seen against the inside of its
    # own case, and the cam side shows what it is for: the camshaft, the timing
    # gears and the pushrods' feet. tools/check_models.py sweeps the cam past it.
    back_wall = el((3.5, 5.0, CAM_GALLERY_Z), (12.5, 12.8, 2.5), "case")
    e += subtract(back_wall, [] if joined else
                  [((px0 - 0.1, py0, -1.0), (px1, py1, pz + 0.1))])
    # --- the main oil gallery, along both flanks just above the joint band.
    # It is the lubrication system made visible: one pipe fed from the one Oil
    # Sump and running the whole length of the engine, past every bearing, so an
    # inline-4 reads as one lubricated machine rather than as four that happen to
    # touch. The Oil Sump's own risers come up to meet it.
    #
    # The union boss at each end is what saves this from needing a second block
    # state: at a seam two of them meet and read as a coupling, and at the end of
    # the engine the one that is left reads as the blank cap on a pipe run.
    for za, zb in ((0.15, 0.95), (15.05, 15.85)):
        if not joined and za < 8.0:
            # Round the timing pocket, where the camshaft's gear sweeps through
            # the line the pipe would otherwise take.
            e.append(el((px1, 1.5, za), (15.5, 2.15, zb), "steel"))
        else:
            e.append(el((back, 1.5, za), (15.5, 2.15, zb), "steel"))
        e.append(el((0.1, 1.25, za - 0.1), (1.4, 2.4, zb + 0.1), "cast"))
        e.append(el((14.6, 1.25, za - 0.1), (15.9, 2.4, zb + 0.1), "cast"))
    # --- end walls carrying the main bearings ------------------------------
    if joined:
        e.append(el((0.0, 2.0, 0.5), (2.0, 14.0, 15.5), "case"))
    else:
        # The controller's front wall IS the timing case, so its intake corner is
        # open to the depth of the pocket. Everything above and inboard of the
        # gears is untouched, and the front main bearing web behind it - the box
        # at z 3.5 and in - is not cut at all.
        e.append(el((0.0, 2.0, pz), (2.0, 14.0, 15.5), "case"))
        e.append(el((0.0, py1, 0.5), (2.0, 14.0, pz), "case"))
        e.append(el((0.0, 2.0, 0.5), (2.0, py0, pz), "case"))
    e.append(el((14.0, 2.0, 0.5), (16.0, 14.0, 15.5), "case"))
    e.append(el((0.0, 3.5, 3.5), (3.5, 12.5, 12.5), "case"))
    e.append(el((12.5, 3.5, 3.5), (16.0, 12.5, 12.5), "case"))
    # --- the main bearing cap over the seam, when there is one.
    # Straddling the boundary rather than sitting beside it: the two end walls
    # either side of it are one 4-unit bearing web, and this is the cap bolted
    # over the journal running through it.
    if joined:
        for za, zb in ((0.05, 1.0), (15.0, 15.95)):
            e.append(el((-1.8, 4.6, za), (1.8, 10.4, zb), "cast"))
            for y0 in (5.2, 9.0):
                e.append(el((-1.3, y0, za - 0.05), (-0.3, y0 + 1.0, zb + 0.05), "brass"))
                e.append(el((0.3, y0, za - 0.05), (1.3, y0 + 1.0, zb + 0.05), "brass"))
    # --- machined top deck, with the slot the connecting rod swings through.
    # It runs 0.5 past the top of the block so the Cylinder lands on a collar
    # that plainly belongs to the crankcase rather than butting a seam.
    e.append(el((back, 13.0, 0.5), (15.5, 16.5, 2.5), "deck"))
    e.append(el((back, 13.0, 13.5), (15.5, 16.5, 15.5), "deck"))
    e.append(el((back, 13.0, 2.0), (5.0, 16.5, 14.0), "deck"))
    e.append(el((11.0, 13.0, 2.0), (15.5, 16.5, 14.0), "deck"))
    # --- running tell-tale, one on each side so it reads from either flank.
    # It sits on the solid lower rail rather than over a window, so it has
    # crankcase behind it instead of floating in the opening. The outward faces
    # take the whole lamp texture rather than a world-aligned slice of it -
    # otherwise a 3x2.4 boss samples a corner of the sprite and the lens, which
    # is drawn in the middle, never appears at all.
    lens = {"north": [0, 0, 16, 16], "south": [0, 0, 16, 16]}
    e.append(el((6.5, 2.4, 0.1), (9.5, 4.8, 1.1), "ind", uvs=lens))
    e.append(el((6.5, 2.4, 14.9), (9.5, 4.8, 15.9), "ind", uvs=lens))
    # --- the ignition switch, on both flanks beside the tell-tale, and only on
    # the section that actually owns the engine's ignition.
    if not joined:
        for near in (True, False):
            e += ignition_switch_elements(ignition_on, near)
    # --- the camshaft's housing, along the intake flank. See
    # camshaft_cradle_elements: this is the lowest of the three horizontal lines
    # the valvetrain draws down the engine, and the one that makes the crankcase
    # of an inline-4 read as one casting with one cam in it.
    e += camshaft_cradle_elements(joined)
    # --- head studs standing proud of the deck, so the joint the Cylinder
    # lands on plainly bolts down rather than just meeting.
    for x0, x1 in ((2.2, 3.8), (12.2, 13.8)):
        e.append(el((x0, 13.6, 0.1), (x1, 15.2, 0.5), "steel"))
        e.append(el((x0, 13.6, 15.5), (x1, 15.2, 15.9), "steel"))
    return e


# ===========================================================================
# THE OIL PAN - one pan under the whole crankcase
# ===========================================================================
# The in-game look at an inline-4 found the pan wrong in exactly the way the
# brief predicted: one bay had a deep Oil Sump hanging under it and the other
# three had a strip a couple of units deep, which reads as one cylinder with a
# sump and three without one. That is not a shared lubrication system; it is
# four engines, one of which was given oil.
#
# So the PAN is part of the crankcase now - every section carries its own length
# of it, full depth, and it runs across every seam - and the Oil Sump block is
# what a real engine has under one bay of its pan: the DEEP BOWL, with the
# drain, the dipstick and the feed to the gallery. One installed tank, one
# service point, and visibly one pan that every crank bay drains into.
#
# No block state is needed for any of it. The pan sits wholly above PAN_BOTTOM
# and the bowl wholly below it, so where a sump is fitted the two meet at one
# plane - bowl's lip under pan's floor - and nothing is drawn twice.
#
# Below the first and last sections the pan ends in a plain wall half a unit
# inside the block, like every other casting that crosses seams here; it is
# continuous wherever a section is joined, because the joined section's length
# starts half a unit behind its own boundary.
PAN_BOTTOM = -6.5
PAN_TEX = "pan"
PAN_FLANGE_Y = -0.9
# The four steps under the flange: (y0, y1) and the (z0, z1) each one spans.
PAN_STEPS_Y = ((-2.3, PAN_FLANGE_Y), (-3.7, -2.3), (-5.1, -3.7), (PAN_BOTTOM, -5.1))
PAN_STEPS_Z = ((0.6, 15.4), (1.6, 14.4), (2.6, 13.4), (3.6, 12.4))


def oil_pan_elements(back):
    """This section's length of the pan, from `back` to 15.5.

    THE PROFILE IS THE POINT. A pan with near-vertical walls reads, under
    Minecraft's flat light, as a dark slab hung under the engine; what makes a pan
    read as a pan is that its walls fall away inwards from a flange wider than the
    block. So the flange runs the full width of the block, and below it four steps
    each come a unit in for 1.4 down - about the angle of a pressed pan's side - to
    a floor less than half the flange's width. Every bay has the same profile, so
    the steps run unbroken the length of an inline-4 and draw the long horizontal
    lines that make it one engine.
    """
    e = [
        # The flange: the full width of the block, bolted to the rail above.
        el((back, PAN_FLANGE_Y, 0.1), (15.5, 0.0, 15.9), PAN_TEX),
    ]
    for (y0, y1), (z0, z1) in zip(PAN_STEPS_Y, PAN_STEPS_Z):
        e.append(el((back, y0, z0), (15.5, y1, z1), PAN_TEX))
    # The bolt line along the flange's outer edge, which is what says
    # "removable pan" - and nothing else: the taper is the pan's detail.
    for x0 in (1.2, 5.2, 9.2, 13.2):
        e.append(el((x0, -0.75, -0.2), (x0 + 1.1, -0.15, 0.1), "steel"))
        e.append(el((x0, -0.75, 15.9), (x0 + 1.1, -0.15, 16.2), "steel"))
    return e



# ===========================================================================
# OIL SUMP - the deep bowl under one bay of the pan, at crankshaft.below()
# ===========================================================================
# Its top flange runs 0.8 up into the crankshaft block and is wider than the
# crankcase's own joint face, so the two swallow each other at the seam and the
# pair reads as one crankcase assembly with a removable pan.
SUMP_TEX = {"particle": "oil_sump", "sump": "oil_sump", "pan": "oil_pan",
            "deck": "crankcase_deck", "steel": "journal", "brass": "brass"}


def oil_sump_elements():
    """The deep bowl: the pan's own taper, carried on down under one bay.

    It used to be a tank with a lip, bolted under a flat pan floor, and it read as
    exactly that - a separate box hung on the pan. Now its top step is the pan's
    floor, the same width, and every step below comes in by the same unit the
    pan's own walls do, in X as well as Z. So the pan's sides simply keep falling
    under this bay: one pan, deeper here, which is what a sump is.

    It stops well short of the block's floor. A bowl as deep as the block made the
    whole engine a block taller to the eye than its own working parts needed.

    The dipstick and the oil feed climb the +Z flank and pass through the pan's
    flange at its edge, which is where a real dipstick tube goes in: the handle at
    the pan's rim, where a player looks for it, and the feed up to the
    crankcase's oil gallery, which carries the oil to every bearing of every bay.
    """
    floor = 16.0 + PAN_BOTTOM
    (_, _), (fz0, fz1) = PAN_STEPS_Y[-1], PAN_STEPS_Z[-1]
    e = []
    top = floor
    for i, height in enumerate((1.4, 1.4, 1.4, 1.0)):
        inset = float(i)
        e.append(el((1.0 + inset * 1.2, top - height, fz0 + inset * 0.6),
                    (15.0 - inset * 1.2, top, fz1 - inset * 0.6), "pan"))
        top -= height
    bowl_bottom = top
    e.append(el((7.0, bowl_bottom - 0.8, 7.0), (9.0, bowl_bottom, 9.0), "steel"))   # drain plug
    # Dipstick: out of the bowl's side, across under the pan, and up its flank.
    e.append(el((6.9, 8.4, fz1 - 0.2), (7.9, 9.2, 15.95), "steel"))
    e.append(el((6.9, 9.2, 15.55), (7.9, 15.9, 15.95), "steel"))
    e.append(el((6.6, 15.9, 15.35), (8.2, 16.7, 16.0), "brass"))
    # The oil feed, from the bowl up to the crankcase's gallery at the same x as
    # its union boss - see crankcase_elements.
    e.append(el((11.6, 7.0, fz1 - 0.8), (12.6, 7.8, 15.95), "steel"))
    e.append(el((11.6, 7.8, 15.55), (12.6, 17.6, 15.95), "steel"))
    e.append(el((11.3, 16.2, 15.25), (12.9, 17.2, 16.0), "brass"))
    return e



# ===========================================================================
# CRANKSHAFT - the rotating half, authored at crank angle 0 (pin at BDC)
# ===========================================================================
CRANK_TEX = {"particle": "journal", "steel": "journal", "web": "crank_web"}


def crank_elements():
    e = [
        # The main journals run out through the crankcase's end walls, which
        # means their end faces land on the block boundary - the exact plane
        # those walls' own outer faces are in. One of the two is turning, so
        # that is a 5x5 patch of shimmer on both ends of every engine. A twenty
        # thousandth of a block proud of the wall is enough to order them and
        # far too little to see.
        el((-0.05, 5.5, 5.5), (4.8, 10.5, 10.5), "steel"),    # main journal
        el((11.2, 5.5, 5.5), (16.05, 10.5, 10.5), "steel"),   # main journal
        # Both journals step down to a stub as they leave the block, on a
        # Create Shaft's cross-section (6..10) so a shaft bolted to either end
        # continues the journal instead of swallowing a wider boss - and both
        # ends really are kinetic outputs now, so both have to look like it.
        #
        # Held a hair inside 6..10 rather than exactly on it. The stub reaches
        # a unit into whatever is next door, and the Flywheel's own shaft is
        # modelled at exactly 6..10 through its whole block: matching it would
        # put four pairs of identical faces in identical planes, on two parts
        # that turn together, which is a shimmer that never stops. Slightly
        # under, the stub simply disappears inside the shaft it feeds.
        el((-1.0, 6.15, 6.15), (0.0, 9.85, 9.85), "steel"),
        el((16.0, 6.15, 6.15), (17.0, 9.85, 9.85), "steel"),
        el((5.0, 3.6, 6.6), (11.0, 6.4, 9.4), "steel"),     # offset crank pin
    ]
    for x0, x1 in ((4.0, 6.4), (9.6, 12.0)):
        # The disc is a full octagon rather than a cross: it is the largest
        # thing turning behind the crankcase windows, and a cross reads as two
        # bars flipping past each other rather than as a wheel going round. The
        # chamfer corner sits 4.67 from the axis, inside the 4.87 the cavity
        # allows, so the swept envelope is unchanged.
        e.append(el((x0, 4.2, 5.4), (x1, 11.8, 10.6), "web"))   # web disc
        e.append(el((x0, 5.4, 4.2), (x1, 10.6, 11.8), "web"))
        e.append(el((x0, 4.7, 4.7), (x1, 11.3, 11.3), "web"))
        e.append(el((x0, 3.4, 6.4), (x1, 8.0, 9.6), "web"))     # throw arm
        e.append(el((x0, 10.0, 5.2), (x1, 11.9, 10.8), "web"))  # counterweight
        e.append(el((x0, 10.0, 6.6), (x1, 12.6, 9.4), "web"))
    return e


# ===========================================================================
# CONNECTING ROD - authored hanging straight down from the wrist pin at
# (8, 8, 8); the renderer pivots it about exactly that point.
# ===========================================================================
ROD_TEX = {"particle": "conrod", "rod": "conrod", "steel": "journal"}


def rod_elements():
    return [
        el((6.0, 6.4, 5.6), (10.0, 9.8, 10.4), "rod"),      # small end
        el((6.8, 3.0, 6.4), (9.2, 7.0, 9.6), "rod"),        # shank, tapering
        el((6.8, -1.5, 6.0), (9.2, 3.5, 10.0), "rod"),
        el((6.8, -5.0, 5.7), (9.2, -1.0, 10.3), "rod"),
        el((6.5, -6.7, 5.9), (9.5, -4.8, 10.1), "rod"),     # big end
        el((6.5, -8.2, 5.9), (9.5, -6.3, 10.1), "steel"),   # bearing cap
    ]


# ===========================================================================
# PISTON - authored with the wrist pin at y 8, so the renderer only translates
# ===========================================================================
PISTON_TEX = {"particle": "piston", "side": "piston", "crown": "piston_crown"}


def piston_elements():
    # The one part of the engine that is both round and in constant motion in
    # plain sight, so it is the one part that gets the twenty-sided section.
    e = []
    e += round_section(10.2, 12.0, fine_steps(4.25, 2.5, 3.4), "side",
                       top_tex="crown")                                # crown
    e += round_section(9.3, 10.3, fine_steps(3.75, 2.2, 2.95), "side")  # groove
    e += round_section(8.6, 9.4, fine_steps(4.25, 2.5, 3.4), "side")    # land
    e += round_section(5.5, 8.7, fine_steps(4.0, 2.35, 3.18), "side")   # skirt
    return e


# ===========================================================================
# CYLINDER - cutaway finned barrel with an integrated head
# ===========================================================================
# No ceramic or brass here any more: the spark plug moved to its own model, and
# a texture reference that nothing uses is a texture that quietly rots.
#
# The two sides of the head are told apart by material before anything else.
# The intake side is clean cast alloy - the intake guide, the manifold, the runner
# - and the exhaust side is dark, heat-aged iron with temper-coloured fittings, so
# a player can say which is which from across a room without knowing what a
# valve is. Every cylinder carries both, an inline-1 included: a single has an
# exhaust as much as an inline-4 does.
CYL_TEX = {"particle": "cylinder", "barrel": "cylinder", "fin": "cylinder_fin",
           "head": "cylinder_head", "deck": "crankcase_deck",
           "steel": "journal", "case": "crankshaft", "cast": "cast_iron",
           "intake": "intake_manifold", "exhaust": "exhaust_manifold",
           "hot": "exhaust_steel", "soot": "exhaust_soot", "port": "intake_port"}

# The manifold's own additions, kept off the plain Cylinder rather than folded
# into CYL_TEX: an inline-1 has no brass on it, and a texture reference nothing
# uses is a texture that quietly rots.
MANIFOLD_TEX = {**CYL_TEX, "brass": "brass"}

# ---------------------------------------------------------------------------
# Spark plug
# ---------------------------------------------------------------------------
# Screwed vertically down through the head, on the +X side of the bore, and
# standing up out of the head's boss beside the Carburetor.
#
# It used to be mounted horizontally through the head's +X flank. That is what a
# real small engine does and in a 16-unit block it does not work: a plug long
# enough to read as hex, insulator and terminal needs about 3.8 units, the
# head's flank is at x 14.8, and the 1.2 units of block left over are nowhere
# near enough - so two thirds of the plug hung in the sky beside the machine
# with nothing behind it, which is exactly what it looked like.
#
# Vertical solves that without shortening anything. The column at
# x 11.25 .. 12.55, z 7.35 .. 8.65 is inside the bore at the bottom and empty
# all the way up: the Carburetor's nearest parts on that side are its air horn
# and clamp ring at x <= 11.1, and its throttle lever swings no further than
# z 6.6. So the plug passes through 3.2 units of solid head casting, emerges
# from the top of the head's boss, and stands next to the carburetor - inside
# the engine's own silhouette from every angle.
#
# The plug is drilled through the *casting*, exactly as a real head is: the
# threaded shell is buried in metal from the chamber roof to the top of the
# boss and is therefore invisible. Everything a player can see is either above
# the head - hex, insulator, terminal - or inside the chamber - electrode and
# ground strap - and nothing else.
#
# CHAMBER GEOMETRY, which decides every number below:
#
#   head underside (chamber roof)                    y = 14.00
#   piston crown at top dead centre                  y = 13.50
#     = piston model crown (12.0) + wristPinHeight(180) - WRIST_PIN_MODEL_HEIGHT
#     = 12.0 + (8 + 3 + 14.5 - 16) - 8
#   clearance volume                                 0.50 units tall
#   bore                                             x/z 3.4 .. 12.6
#
# So the whole of the plug's business end has to live in half a unit, and
# nothing may reach below 13.50 or the piston would drive through it at TDC.
# The lowest part of this plug is the ground strap at 13.60.
CHAMBER_ROOF = 14.0
PISTON_TDC_CROWN = 13.5

# Where the spark actually happens: the gap between the electrode tip and the
# strap under it, on the bore side of the roof. CrankshaftBlockEntity aims its
# particle here, so the two must not drift apart.
SPARK_PLUG_AXIS_X, SPARK_PLUG_AXIS_Z = 11.90, 8.0
SPARK_PLUG_ELECTRODE = (SPARK_PLUG_AXIS_X, 13.79, SPARK_PLUG_AXIS_Z)


SPARK_PLUG_TEX = {"particle": "spark_plug_ceramic", "steel": "journal",
                  "ceramic": "spark_plug_ceramic", "brass": "brass"}


def spark_plug_elements():
    """The plug itself, in Cylinder block space.

    Its own model since the plug became an installable component: the block
    entity renderer draws it only when the head has one in it, so no transform
    is applied and these coordinates are the final ones.

    The threaded shell is kept even though the head casting hides it. It used to
    be dropped by `bake` for being wholly enclosed - by elements of the *same*
    model, back when the plug was part of the Cylinder - and on its own nothing
    encloses it any more. Six quads inside opaque metal cost nothing, and they
    are the reason the parts above and below the head line up.
    """
    return [
        # --- in the chamber: electrode and strap, and nothing else ---------
        # The electrode comes through the roof; only its last 0.16 is in the
        # chamber, which is all that fits under a 0.5 unit clearance volume and
        # all a real plug shows anyway.
        el((11.75, 13.84, 7.85), (12.05, 14.60, 8.15), "steel"),   # centre electrode
        el((11.30, 13.60, 7.80), (11.55, 14.30, 8.20), "steel"),   # ground strap, leg
        el((11.30, 13.60, 7.80), (12.15, 13.74, 8.20), "steel"),   # ground strap, tip
        # --- through the head: buried in the casting, never in the bore ----
        # Wholly enclosed by the head slab and the boss above it, so `bake`
        # drops it and it costs nothing. It is kept because it is the reason the
        # parts above and below line up, and because it would reappear the
        # moment the head stopped covering it.
        el((11.25, 14.05, 7.35), (12.55, 17.15, 8.65), "steel"),   # threaded shell
        # --- above the head, standing beside the Carburetor ---------------
        # The hex starts inside the boss rather than on top of it: seated in the
        # casting it can only read as screwed in, where a hex resting exactly on
        # the surface reads as balanced on it.
        el((11.15, 17.05, 7.25), (12.65, 18.35, 8.75), "steel"),    # spanner hex
        el((11.30, 18.35, 7.40), (12.50, 19.75, 8.60), "ceramic"),  # insulator
        el((11.45, 19.75, 7.55), (12.35, 20.45, 8.45), "ceramic"),  # insulator, ribbed
        el((11.55, 20.45, 7.65), (12.25, 21.00, 8.35), "brass"),    # terminal
    ]


# ---------------------------------------------------------------------------
# The shared intake manifold
# ---------------------------------------------------------------------------
# A multi-cylinder engine has ONE Carburetor, and on a real engine that is
# entirely ordinary: the carburetor sits on a manifold, and the manifold feeds
# every bore through a runner apiece. Without the manifold drawn, one carburetor
# over one of four cylinders reads as three cylinders with nothing feeding them -
# which is the single strongest reason an inline-4 used to look like four
# one-cylinder engines standing in a row.
#
# It is geometry on the CYLINDER rather than a block of its own, because the
# manifold is not a thing a player builds - it is what the engine looks like once
# the cylinders are adjacent. Two cosmetic block state properties say which way
# the run continues (see CylinderBlock.MANIFOLD_NEGATIVE / _POSITIVE) and each
# section draws its own share: a rail spanning its block, a runner down into its
# own port, and half a bolted collar at each seam, so the halves either side of a
# seam meet as one collar and the rail runs unbroken from one end to the other.
#
# It lives in the block ABOVE the cylinder, at the height of the head's intake
# flange - which is where a manifold goes, and which is empty air on every
# section except the one carrying the Carburetor. There, the Carburetor's own
# mounting flange lands inside the rail, so the one carburetor is visibly bolted
# to the manifold that feeds all four.
#
# An inline-1 gets NONE of this: with nothing to share, its Carburetor sits
# straight down on its head exactly as it always has.
# RAISED IN 15B, to make room for the rocker gear underneath it. The valvetrain
# now owns the band from the head's top face up to about 20.6, and the manifold
# sits above it - which is where a plenum on an overhead-valve engine goes, and
# which puts the two systems in the order a player reads them: valves on the
# head, air above.
RAIL_Y0, RAIL_Y1 = 20.8, 23.0
RAIL_Z0, RAIL_Z1 = 0.45, 4.05
# Where the rail stops when the run does. Far enough inside the block to leave
# room for the end cap, and to read as a manifold that ends rather than as one
# that was cut off at the block boundary.
RAIL_END_BACK, RAIL_END_AHEAD = 3.0, 13.0


def manifold_elements(link_back, link_ahead):
    """The rail, this cylinder's runner, and whatever finishes each end."""
    x0 = 0.0 if link_back else RAIL_END_BACK
    x1 = 16.0 if link_ahead else RAIL_END_AHEAD
    cy, cz = (RAIL_Y0 + RAIL_Y1) / 2.0, (RAIL_Z0 + RAIL_Z1) / 2.0
    e = [
        # The rail, as a pipe: two crossed boxes, so it has a round section and
        # reads as a pipe rather than as a beam.
        el((x0, RAIL_Y0, RAIL_Z0 + 0.5), (x1, RAIL_Y1, RAIL_Z1 - 0.5), "intake"),
        el((x0, RAIL_Y0 + 0.35, RAIL_Z0), (x1, RAIL_Y1 - 0.35, RAIL_Z1), "intake"),
        # The runner: down out of the rail, past the rocker gear on the outboard
        # side of it, and onto the head's intake flange, which reaches up to
        # 17.75 and is therefore already inside it. It is the one part of this
        # that is per-cylinder, and it is what makes a shared rail visibly feed
        # THIS bore rather than merely pass over it.
        el((6.6, 17.4, 1.55), (9.4, cy, 3.45), "intake"),
        el((7.0, 17.4, 1.2), (9.0, cy, 3.8), "intake"),
        # The joint face where the runner meets the head, so a player can see the
        # bolted flange rather than a pipe growing out of the casting. It sits
        # BETWEEN the two rockers, which is where a runner enters a crossflow
        # head - and which is what keeps the rocker arms' sweep clear of it.
        el((6.1, 17.6, 1.0), (9.9, 19.0, 4.0), "deck"),
    ]
    for x in (6.4, 8.8):
        e.append(el((x, 17.85, 0.8), (x + 0.8, 18.65, 1.1), "brass"))
    # Half a collar at each seam, and a cap wherever the run ends.
    if link_back:
        e.append(el((0.0, RAIL_Y0 - 0.2, RAIL_Z0 - 0.2), (1.5, RAIL_Y1 + 0.2, RAIL_Z1 + 0.2), "intake"))
    else:
        e.append(el((RAIL_END_BACK - 0.45, RAIL_Y0 - 0.1, RAIL_Z0 - 0.1),
                    (RAIL_END_BACK + 0.15, RAIL_Y1 + 0.1, RAIL_Z1 + 0.1), "intake"))
    if link_ahead:
        e.append(el((14.5, RAIL_Y0 - 0.2, RAIL_Z0 - 0.2), (16.0, RAIL_Y1 + 0.2, RAIL_Z1 + 0.2), "intake"))
    else:
        e.append(el((RAIL_END_AHEAD - 0.15, RAIL_Y0 - 0.1, RAIL_Z0 - 0.1),
                    (RAIL_END_AHEAD + 0.45, RAIL_Y1 + 0.1, RAIL_Z1 + 0.1), "intake"))
    return e


# ---------------------------------------------------------------------------
# The exhaust side
# ---------------------------------------------------------------------------
# Header, log collector and outlet, on the +Z flank the valvetrain left free.
#
# Like the intake manifold it is geometry on the Cylinder rather than a block of
# its own, built from the same link_back / link_ahead flags: each cylinder draws
# its own header off its own port, its share of a log that runs the length of the
# engine, and half a bolted joint at every seam. Unlike the intake manifold it is
# on EVERY cylinder, an inline-1 included, because a single needs somewhere to
# put its exhaust exactly as much as an inline-4 does.
#
# The log hangs below the ports, along the fin band, and the outlet is one short
# upright stack at the positive end of the run - the flywheel end, away from the
# Carburetor, which is where a hot pipe goes on any engine that carries its fuel
# on the other side. An inline-1 is simply an engine whose positive end is its
# only cylinder, so it gets the same header, the same stub of log and the same
# stack as the end of an inline-4. Every layout therefore has one outlet, and it
# is always in the same place relative to the flywheel.
#
# EXHAUST_OUTLET is where the stack's mouth is, in Cylinder block space. The
# exhaust puff is emitted there, so it is duplicated in EngineFlowEffects.java
# and checked against it.
#
# What makes it read as the hot side rather than as a second intake: it is lower,
# heavier and darker. The intake is one clean alloy rail over the rockers; the
# exhaust is four dark iron elbows dropping into a fat log with temper-coloured
# joints, and a stack whose mouth is black with soot.
EXHAUST_LOG_Y0, EXHAUST_LOG_Y1 = 11.0, 13.2
EXHAUST_Z0, EXHAUST_Z1 = 16.4, 18.2            # the log's and the runners' core
EXHAUST_CZ = (EXHAUST_Z0 + EXHAUST_Z1) / 2.0
STACK_X0, STACK_X1 = 12.0, 14.0
STACK_TOP = 21.3                               # the sooted floor inside the lip
EXHAUST_LIP_TOP = 22.0
EXHAUST_OUTLET = ((STACK_X0 + STACK_X1) / 2.0, EXHAUST_LIP_TOP, EXHAUST_CZ)
# Where the log stops when the run does not continue. Just short of the first
# runner, so it ends in a cap rather than in the middle of nothing.
EXHAUST_LOG_END_BACK = 7.6


def exhaust_elements(link_back, link_ahead):
    """This cylinder's header, its share of the log, and the outlet at the end."""
    x0 = 0.0 if link_back else EXHAUST_LOG_END_BACK
    # On the outlet's section the log runs on into the foot of the stack.
    x1 = 16.0 if link_ahead else STACK_X0 + 0.3
    hx = EXHAUST_HEADER_X
    e = [
        # The header flange, bolted over the head's machined exhaust face and a
        # little smaller than it, so the face shows round it as a gasket line. A
        # frame, not a plate: the port mouth goes straight through it.
        *frame((hx - 2.5, 13.2, 16.0), (hx + 2.5, 17.5, 17.0), EXHAUST_MOUTH, "exhaust"),
        # The header: one heavy cast elbow, its nose pushed INTO the port mouth
        # with a dark gap round it, then out and down into the log. Two crossed
        # boxes rather than one, so it reads as a round pipe.
        el((hx - 1.0, 14.6, 15.2), (hx + 1.0, 16.3, 17.0), "exhaust"),
        el((hx - 0.9, EXHAUST_LOG_Y1 - 0.4, 17.0), (hx + 0.9, 16.2, EXHAUST_Z1), "exhaust"),
        el((hx - 0.6, EXHAUST_LOG_Y1 - 0.2, 16.85), (hx + 0.6, 15.9, EXHAUST_Z1 + 0.25), "exhaust"),
        # The log collector, low along the fin band.
        el((x0, EXHAUST_LOG_Y0, EXHAUST_Z0), (x1, EXHAUST_LOG_Y1, EXHAUST_Z1), "exhaust"),
        el((x0, EXHAUST_LOG_Y0 + 0.3, EXHAUST_Z0 - 0.25),
           (x1, EXHAUST_LOG_Y1 - 0.3, EXHAUST_Z1 + 0.25), "exhaust"),
    ]
    # The flange's four studs, heat-coloured like every fitting on this side.
    for x in (hx - 2.3, hx + 1.6):
        for y in (13.4, 16.5):
            e.append(el((x, y, 17.0), (x + 0.7, y + 0.8, 17.35), "hot"))
    # A bolted joint at each seam, in halves, so two sections meet as one ring.
    joint = (EXHAUST_LOG_Y0 - 0.3, EXHAUST_Z0 - 0.35, EXHAUST_LOG_Y1 + 0.3, EXHAUST_Z1 + 0.35)
    if link_back:
        e.append(el((0.0, joint[0], joint[1]), (1.2, joint[2], joint[3]), "hot"))
    else:
        e.append(el((x0 - 0.5, EXHAUST_LOG_Y0 - 0.2, EXHAUST_Z0 - 0.15),
                    (x0, EXHAUST_LOG_Y1 + 0.2, EXHAUST_Z1 + 0.15), "exhaust"))
        e.append(el((x0 - 0.7, EXHAUST_LOG_Y0 + 0.6, 16.8), (x0 - 0.5, EXHAUST_LOG_Y1 - 0.6, 17.8), "hot"))
    if link_ahead:
        e.append(el((14.8, joint[0], joint[1]), (16.0, joint[2], joint[3]), "hot"))
    else:
        e += exhaust_stack_elements()
    return e


def exhaust_stack_elements():
    """The outlet: a short upright stack, clamped to the head, open at the top.

    Short on purpose. It stops a few units above the head, level with the rocker
    shaft, which is enough to say "the gas leaves here" and not enough to turn a
    small engine into a chimney. Its mouth is a lip round a recess, and the floor
    of the recess is soot - an open pipe a player looks down into, not a capped
    post.
    """
    cx0, cx1 = STACK_X0 + 0.3, STACK_X1 - 0.3
    lip_z0, lip_z1 = EXHAUST_Z0 - 0.35, EXHAUST_Z1 + 0.35
    hole_x0, hole_x1 = 12.5, 13.5
    hole_z0, hole_z1 = EXHAUST_Z0 + 0.5, EXHAUST_Z1 - 0.5
    lip_y0 = STACK_TOP - 0.3
    return [
        el((STACK_X0, EXHAUST_LOG_Y0 - 0.4, EXHAUST_Z0), (STACK_X1, STACK_TOP, EXHAUST_Z1),
           "exhaust", {"up": "soot"}),
        el((cx0, EXHAUST_LOG_Y0 - 0.1, EXHAUST_Z0 - 0.25), (cx1, STACK_TOP - 0.4, EXHAUST_Z1 + 0.25),
           "exhaust"),
        # The lip, as four bars round the open mouth.
        el((STACK_X0 - 0.2, lip_y0, lip_z0), (STACK_X1 + 0.2, EXHAUST_LIP_TOP, hole_z0), "hot"),
        el((STACK_X0 - 0.2, lip_y0, hole_z1), (STACK_X1 + 0.2, EXHAUST_LIP_TOP, lip_z1), "hot"),
        el((STACK_X0 - 0.2, lip_y0, hole_z0), (hole_x0, EXHAUST_LIP_TOP, hole_z1), "hot"),
        el((hole_x1, lip_y0, hole_z0), (STACK_X1 + 0.2, EXHAUST_LIP_TOP, hole_z1), "hot"),
        # The clamp band, and the strap that bolts it to the head - so the stack
        # is carried by the engine rather than standing on the log alone.
        el((STACK_X0 - 0.15, 15.4, EXHAUST_Z0 - 0.32), (STACK_X1 + 0.15, 16.2, EXHAUST_Z1 + 0.32), "hot"),
        el((12.5, 14.6, 14.6), (13.5, 15.4, EXHAUST_Z0), "exhaust"),
    ]


# ---------------------------------------------------------------------------
# The valvetrain's static half
# ---------------------------------------------------------------------------
# What does not move: the cam's cradle on the crankcase, the pushrod guides up
# the barrel, and the rocker shaft over the head. All three run the whole length
# of the engine, all three cross every seam, and none of them is per-cylinder.
#
# They are baked into the block models rather than drawn by a renderer for
# exactly that reason: a static part of the engine belongs in the chunk mesh,
# and a part that has to meet its neighbour across a block boundary has to be
# built from the same link_back / link_ahead flags the fins and the manifold
# already use.
def camshaft_cradle_elements(joined):
    """The cam's housing, on the crankcase's intake flank.

    Open along its outer face on purpose: this is an exposed engine and the
    lobes turning are the single most legible thing about a four-stroke. What is
    drawn is the cradle under the shaft, the cap over it, and a bearing web at
    each end - which at a seam meet as one bearing, exactly as the main bearing
    caps below them do.
    """
    back = -0.5 if joined else 0.5
    z0, z1 = -VALVETRAIN_REACH + 0.1, CAM_CZ + 1.4
    px0, px1 = TIMING_POCKET[0], TIMING_POCKET[1]
    e = []
    # THE CAP IS NOT CONTINUOUS ANY MORE, and that is the fix rather than an
    # omission. A cap running the length of the section put a lid over the one
    # part of a four-stroke worth watching: from anywhere above the horizontal a
    # player saw the housing and never the shaft. It also, at CAM_LOBE_R, was
    # geometry a turning lobe passed straight through.
    #
    # So the cradle keeps its lower rail, which the shaft sits in, and its cap is
    # cut back to the bearings that need one - which is what an overhead-valve
    # engine with its cam cover off actually looks like, and what leaves the
    # lobes open to the sky.
    # The gallery's machined floor, over each band the casting was cut back for -
    # so the camshaft is seen against a finished face there rather than against a
    # hole, and against the full rail everywhere else.
    for band0, band1 in CAM_GALLERY_BANDS:
        if not joined and band1 <= px1:
            continue
        e.append(el((max(band0, px1 if not joined else band0), CAM_CY - 2.9, 1.5),
                    (band1, CAM_CY + 2.9, CAM_GALLERY_Z), "case"))
    # Bearing webs, and the cap over each. One at each end of every section, so a
    # seam gets two halves that read as one wide bearing and the end of the
    # engine gets a finished cap.
    for x0, x1 in ((0.0, 1.4), (14.6, 16.0)):
        e.append(el((x0, CAM_CY - 2.5, z0 - 0.05), (x1, CAM_CY + 2.5, z1 + 0.05), "case"))
        e.append(el((x0, CAM_CY + 1.1, z0), (x1, CAM_CY + 2.0, z1), "cast"))
        e.append(el((x0 + 0.35, CAM_CY + 1.3, z0 - 0.02), (x1 - 0.35, CAM_CY + 2.1, z0 + 0.35), "brass"))
    # And an intermediate bearing cap between the two lobes, so a shaft this long
    # is still visibly carried rather than cantilevered off its ends.
    mid = (VALVE_X[0] + VALVE_X[1]) / 2.0
    e.append(el((mid - 0.9, CAM_CY - 2.5, z0 - 0.05), (mid + 0.9, CAM_CY + 2.5, z1 + 0.05), "case"))
    e.append(el((mid - 0.9, CAM_CY + 1.1, z0), (mid + 0.9, CAM_CY + 2.0, z1), "cast"))
    e.append(el((mid - 0.55, CAM_CY + 1.3, z0 - 0.02), (mid + 0.55, CAM_CY + 2.1, z0 + 0.35), "brass"))
    return e


def pushrod_guide_elements(link_back, link_ahead):
    """The pushrods' foot rail, along the barrel's intake flank.

    It used to be a gallery of ribs, tunnels and collars up the whole flank, and
    with the fins it was most of what made the cylinder read as a cage. The rods
    now stand free in front of the barrel's wall - which is where a player wants to
    watch them - guided at the foot by one cast rail that runs the length of the
    engine and at the top by the rockers.
    """
    lo = 0.0 if link_back else 0.4
    hi = 16.0 if link_ahead else 15.6
    return [el((lo, 0.0, -VALVETRAIN_REACH + 0.4), (hi, 1.3, BARREL_OUTER[0]), "cast")]


def rocker_shaft_elements(link_back, link_ahead):
    """The rocker shaft over the head, and the pedestals carrying it.

    THE TOP LINE OF THE ENGINE. It is one shaft on a real overhead-valve engine
    however many cylinders there are, and drawing it that way is what stops an
    inline-4's top end reading as four separate caps: above four repeated heads
    there is one unbroken shaft with eight rockers hung off it.
    """
    lo = 0.0 if link_back else 0.9
    hi = 16.0 if link_ahead else 15.1
    e = [
        # The shaft itself, round-ish, running the whole block.
        el((lo, ROCKER_PIVOT_Y - 0.55, ROCKER_PIVOT_Z - 0.75),
           (hi, ROCKER_PIVOT_Y + 0.55, ROCKER_PIVOT_Z + 0.75), "steel"),
        el((lo, ROCKER_PIVOT_Y - 0.75, ROCKER_PIVOT_Z - 0.55),
           (hi, ROCKER_PIVOT_Y + 0.75, ROCKER_PIVOT_Z + 0.55), "steel"),
    ]
    # A pedestal at each end of the section, bolted down onto the head. At a seam
    # two of them meet as one wide stand, which is where a real shaft is carried.
    for x0, x1 in ((0.4, 2.2), (13.8, 15.6)):
        e.append(el((x0, 17.2, ROCKER_PIVOT_Z - 1.1),
                    (x1, ROCKER_PIVOT_Y + 0.4, ROCKER_PIVOT_Z + 1.1), "head"))
        e.append(el((x0 - 0.3, 17.0, ROCKER_PIVOT_Z - 1.5),
                    (x1 + 0.3, 18.2, ROCKER_PIVOT_Z + 1.5), "deck"))
    # Valve guides standing out of the head, so the stems emerge from something -
    # and in the material of the side each valve serves. The intake guide is the
    # clean alloy of the intake manifold, standing on the intake port it opens;
    # the exhaust guide is the dark, heat-aged iron of the exhaust side, with a
    # temper-coloured cap. Two identical towers a hand's width apart were the
    # reason nobody could say which valve was which.
    for x, guide, cap in zip(VALVE_X, ("intake", "exhaust"), ("steel", "hot")):
        e.append(el((x - 1.15, 17.05, VALVE_CZ - 1.15),
                    (x + 1.15, HEAD_TOP + 1.3, VALVE_CZ + 1.15), guide))
        e.append(el((x - 0.85, HEAD_TOP + 1.3, VALVE_CZ - 0.85),
                    (x + 0.85, HEAD_TOP + 2.1, VALVE_CZ + 0.85), cap))
    return e


# ---------------------------------------------------------------------------
# The ports: where the air and the gas actually go through the head
# ---------------------------------------------------------------------------
# The first in-game look at the exhaust pass said the engine still read as
# symbols: an intake that was a solid block under the Carburetor, an exhaust
# header bolted to a blank face, and two valves standing next to - not in - the
# passages they open. This is the head cut open, in the same cutaway language as
# the barrel windows and the crankcase, so the path of the charge is something a
# player can follow by eye:
#
#   INTAKE   runner or Carburetor -> inlet in the head top -> plenum -> throat
#            -> the intake valve's seat in the chamber roof
#   EXHAUST  the exhaust valve's seat -> pocket -> an open trough across the
#            head -> the port mouth in the +Z face -> header -> log -> stack
#
# Each is a set of CAVITIES subtracted from the castings round them (see
# subtract), lined with a dark interior - clean shadow on the intake, soot on
# the exhaust - so the depth is real geometry and the colour only confirms it.
#
# THE VALVES ARE WHERE THE PORTS END, not beside them. Both valves have to stand
# on the intake half of the head, because both are worked by pushrods on the
# intake flank, and that is exactly why the ports are shaped the way they are:
# the intake throat turns from under the inlet straight to its valve, and the
# exhaust pocket round its valve opens into a trough that runs the whole width
# of the head to the exhaust side. Each seat is a hole in the chamber roof with a
# ring round it, and the valve's own head sits in it - so a valve opening is a
# disc dropping out of a hole at the end of its passage.
#
# CLEARANCES these thread, all of them measured rather than hoped:
#   * the spark plug's hex starts at x 11.15 between z 7.25 and 8.75, so the
#     exhaust trough stays at x <= 11.0 and the pocket round the valve stops at
#     z 7.0;
#   * the pushrods are at z -1.35 .. -0.45, so the intake window's flange stands
#     no further out than z -0.15;
#   * the runner of a multi-cylinder engine lands on x 6.4 .. 9.6, z 1.2 .. 3.8,
#     which is exactly the inlet, and an inline-1's Carburetor sits on the same
#     place.
PORT_FLOOR = 14.5            # the passages' floor: a half-unit skin over the chamber
PORT_ROOF = 16.9             # and their ceiling, under the valve guides
SEAT_HALF = 1.0              # a seat hole is two units across; the valve head 1.8
VALVE_HEAD_R = 0.9
INTAKE_THROAT = ((VALVE_X[0] - 1.4, PORT_FLOOR, 0.6), (VALVE_X[0] + 1.6, PORT_ROOF, VALVE_CZ + 1.4))
INTAKE_PLENUM = ((VALVE_X[0] + 1.6, PORT_FLOOR, 0.6), (9.6, PORT_ROOF, 4.0))
INTAKE_INLET = ((VALVE_X[0] + 1.6, PORT_ROOF, 1.2), (9.6, 17.35, 3.8))
INTAKE_WINDOW = ((VALVE_X[0] - 1.4, 14.5, -0.6), (9.6, 16.9, 0.7))
EXHAUST_POCKET = ((VALVE_X[1] - 1.4, PORT_FLOOR, VALVE_CZ - 1.2), (VALVE_X[1] + 1.4, PORT_ROOF, VALVE_CZ + 1.4))
EXHAUST_TROUGH = ((9.0, PORT_FLOOR, VALVE_CZ + 1.4), (11.0, 17.5, 15.0))
EXHAUST_MOUTH = ((8.4, 14.2, 14.6), (11.6, 16.7, 17.1))
EXHAUST_HEADER_X = 10.0      # the header's centreline, on the mouth


def seat_hole(x):
    # Tall enough to go through the floor's lining and the seat ring standing on
    # it as well as the casting: a seat is a hole all the way into the chamber.
    return ((x - SEAT_HALF, 13.9, VALVE_CZ - SEAT_HALF), (x + SEAT_HALF, PORT_FLOOR + 0.3, VALVE_CZ + SEAT_HALF))


HEAD_CAVITIES = [INTAKE_THROAT, INTAKE_PLENUM, INTAKE_INLET, INTAKE_WINDOW,
                 EXHAUST_POCKET, EXHAUST_TROUGH, EXHAUST_MOUTH,
                 seat_hole(VALVE_X[0]), seat_hole(VALVE_X[1])]


def lining(box, faces, tex, skip=()):
    """Thin skins on the named faces of a cavity, so its inside reads dark.

    `faces` names which walls of the box are solid casting - the open ones, a
    window or the mouth into the next cavity, are left out. Each skin is 0.1 thick
    and stands inside the cavity, so it covers the casting's face behind it
    instead of fighting it for the same plane. `skip` is cut out of every skin,
    which is how a floor gets its seat hole.
    """
    (x0, y0, z0), (x1, y1, z1) = box
    t = 0.1
    skins = {
        "down": ((x0, y0, z0), (x1, y0 + t, z1)),
        "up": ((x0, y1 - t, z0), (x1, y1, z1)),
        "west": ((x0, y0, z0), (x0 + t, y1, z1)),
        "east": ((x1 - t, y0, z0), (x1, y1, z1)),
        "north": ((x0, y0, z0), (x1, y1, z0 + t)),
        "south": ((x0, y0, z1 - t), (x1, y1, z1)),
    }
    out = []
    for face in faces:
        out += subtract(el(*skins[face], tex), list(skip))
    return out


def seat_ring(x, tex):
    """The valve seat: a ring round the hole, standing on the passage floor."""
    hole = seat_hole(x)
    return frame((x - SEAT_HALF - 0.3, PORT_FLOOR + 0.1, VALVE_CZ - SEAT_HALF - 0.3),
                 (x + SEAT_HALF + 0.3, PORT_FLOOR + 0.18, VALVE_CZ + SEAT_HALF + 0.3), hole, tex)


def port_elements():
    """The linings, seats and flanges that make the head's cavities read as ports."""
    ix = VALVE_X[0]
    seats = [seat_hole(VALVE_X[0]), seat_hole(VALVE_X[1])]
    e = []
    # --- intake: plenum under the inlet, throat to the valve ---------------
    e += lining(INTAKE_THROAT, ("down", "up", "west", "south"), "port", seats)
    # The throat's +X wall only where the plenum is not: beyond the plenum's back.
    (tx0, ty0, tz0), (tx1, ty1, tz1) = INTAKE_THROAT
    e += lining(((tx1 - 0.1, ty0, INTAKE_PLENUM[1][2]), (tx1, ty1, tz1)), ("east",), "port")
    e += lining(INTAKE_PLENUM, ("down", "east", "south"), "port")
    (ix0, _, iz0), (ix1, _, iz1) = INTAKE_INLET
    e += subtract(el((INTAKE_PLENUM[0][0], PORT_ROOF - 0.1, 0.6), (9.6, PORT_ROOF, 4.0), "port"),
                  [((ix0, PORT_ROOF - 0.2, iz0), (ix1, PORT_ROOF + 0.1, iz1))])
    e += lining(INTAKE_INLET, ("up", "west", "east", "north", "south"), "port")
    # The outer flange round the window: a machined frame standing proud of the
    # port's face, so the opening is an opening and not a dark patch.
    (wx0, wy0, _), (wx1, wy1, _) = INTAKE_WINDOW
    # Deep enough to have a silhouette of its own: it stands 0.4 proud, which is as
    # far as the pushrods passing in front of it allow.
    e += frame((wx0 - 0.5, wy0 - 0.45, -0.4), (wx1 + 0.5, wy1 + 0.45, 0.0),
               ((wx0, wy0, -0.5), (wx1, wy1, 0.1)), "deck")
    e += seat_ring(ix, "steel")
    # --- exhaust: pocket round the valve, trough across, mouth out ---------
    (px0, py0, pz0), (px1, py1, pz1) = EXHAUST_POCKET
    (rx0, _, rz0), (rx1, _, rz1) = EXHAUST_TROUGH
    e += lining(EXHAUST_POCKET, ("down", "up", "west", "east", "north"), "soot", seats)
    e += lining(((rx1, py0, pz1 - 0.1), (px1, py1, pz1)), ("south",), "soot")
    # Where the trough leaves the pocket: the step beside the opening, and the
    # casting over it above the pocket's roof.
    e += subtract(el((rx0, PORT_FLOOR, pz1), (rx1, 17.2, pz1 + 0.1), "soot"),
                  [((px0, PORT_FLOOR - 0.1, pz1 - 0.1), (rx1, PORT_ROOF, pz1 + 0.2))])
    # The trough's walls stand as high as the casting round them: the head's top
    # over the head, the boss's top where it runs through the boss.
    for z0, z1, top in ((rz0, 14.4, 17.2), (14.4, rz1, 17.0)):
        e += lining(((rx0, PORT_FLOOR, z0), (rx1, top, z1)), ("down", "west", "east"), "soot")
    (mx0, my0, mz0), (mx1, my1, mz1) = EXHAUST_MOUTH
    e += lining(((mx0, my0, rz1), (mx1, my1, mz1 - 0.1)), ("down", "up", "west", "east"), "soot")
    e += seat_ring(VALVE_X[1], "hot")
    # --- the chamber roof: soot, with both seats through it ----------------
    # Everything between the crown and the head is a place things burn, and the
    # roof is the one surface of it a player sees through the barrel's window.
    e += subtract(el((BORE_MIN + 0.05, CHAMBER_ROOF - 0.02, BORE_MIN + 0.05),
                     (BORE_MAX - 0.05, CHAMBER_ROOF, BORE_MAX - 0.05), "soot"), seats)
    return e


HEAD_OUTER = (0.6, 15.4)       # the head's footprint, overhanging the barrel all round
BARREL_OUTER = (1.0, 15.0)     # the barrel's footprint on an unlinked side
BARREL_TOP = CHAMBER_ROOF      # the barrel meets the head at the chamber roof
BARREL_WINDOW = (4.8, 11.2, 2.8, 13.2)   # x0, x1 across a flank, then y0, y1


def barrel_elements(link_back, link_ahead):
    """The cylinder barrel: one cast body round the bore, with windows cut in it.

    WHY IT CHANGED. It was four corner columns and four rings of fins, which made
    the piston beautifully visible and made the CYLINDER disappear: from a few
    blocks away an inline-1 read as a narrow tower of bars, and an inline-4 as
    four of them in a row. A cutaway engine is a casting with pieces taken out of
    it, so this is a casting with pieces taken out of it: one body round the bore,
    walls two units thick, and one large window in each face that the piston and
    rod are seen through. The walls' cut edges show their thickness, which is
    what makes a window read as a section rather than as a gap between bars.

    The windows are on the two FLANKS only. With one in each end as well, an
    inline-1's barrel was four corner posts again - the cage by another route -
    so the ends are solid casting, and the surround of each window is wide enough
    to read as wall. Linked sides run to the block boundary, so the barrels of an
    inline-4 are ONE long cylinder block with a window on each side of each bore -
    the seams stay, because the faces still meet there, but the first thing the
    eye takes in is one block.
    """
    x0 = 0.0 if link_back else BARREL_OUTER[0]
    x1 = 16.0 if link_ahead else BARREL_OUTER[1]
    z0, z1 = BARREL_OUTER
    w0, w1, wy0, wy1 = BARREL_WINDOW
    cuts = [((BORE_MIN, -0.1, BORE_MIN), (BORE_MAX, BARREL_TOP + 0.1, BORE_MAX)),
            ((w0, wy0, z0 - 0.1), (w1, wy1, BORE_MIN + 0.1)),
            ((w0, wy0, BORE_MAX - 0.1), (w1, wy1, z1 + 0.1))]
    e = []
    # The base flange the barrel stands on, bolted to the crankcase deck: a
    # little wider than the barrel, so the joint reads as a joint.
    e += subtract(el((0.0 if link_back else 0.6, 0.0, 0.6), (16.0 if link_ahead else 15.4, 1.4, 15.4),
                     "case"), cuts[:1])
    e += subtract(el((x0, 1.4, z0), (x1, BARREL_TOP, z1), "barrel"), cuts)
    return e


def cylinder_elements(link_back=False, link_ahead=False):
    """One cylinder, and how much of its neighbours' castings it reaches for.

    `link_back` and `link_ahead` say whether another cylinder of the same engine
    sits against this one's negative and positive axial faces. Beyond the intake
    manifold above, they do one more thing: the cooling fins and the base flange
    run all the way to the block boundary on a linked side instead of stopping
    1.6 short of it, so adjacent barrels meet face to face and an inline-4 has
    four continuous fin bands running its whole length rather than four separate
    finned towers with a gap between each pair.

    The bores themselves are untouched, and so are the seams: a player can still
    count the cylinders, which is the point of building an engine out of them.
    """
    e = barrel_elements(link_back, link_ahead)
    # --- head. Reaches past the top of the block so the Carburetor lands on
    # a flange belonging to the head instead of sitting on a bare block face.
    #
    # The lower slab runs to the block boundary on a linked side, as the fins do,
    # so the heads of an inline-4 meet as one long casting rather than as four
    # caps with a gap between each pair. Every casting of the head is then cut
    # by the ports - see HEAD_CAVITIES.
    #
    # HEAVIER THAN IT WAS, on purpose. The head is the casting everything on the
    # top end belongs to - chamber roof, both ports, the plug's seat, the guides,
    # the rocker pedestals - and it was drawn narrower than the barrel under it, so
    # the top end read as parts stacked on a post. It now overhangs the barrel on
    # every side, which is what a head does, and its upper deck is nearly as wide.
    head_lo = 0.0 if link_back else HEAD_OUTER[0]
    head_hi = 16.0 if link_ahead else HEAD_OUTER[1]
    head = [
        el((head_lo, 14.0, HEAD_OUTER[0]), (head_hi, 15.8, HEAD_OUTER[1]), "head"),
        el((1.6, 15.6, 1.6), (14.4, 17.2, 14.4), "head"),
        # The intake port's casting, standing out of the head's intake face: the
        # window the passage is seen through is cut in its front wall.
        el((VALVE_X[0] - 1.9, 13.8, 0.0), (10.2, 17.6, 2.6), "head"),
        # The flange the Carburetor or the runner lands on. It stops just under
        # 17.8 so its top face misses the plane the Carburetor's float bowl floor
        # sits in, one block up.
        el((4.6, 16.6, 0.2), (11.4, 17.75, 4.2), "deck"),
        # The exhaust boss and its machined face, on the port mouth.
        el((EXHAUST_HEADER_X - 2.4, 13.8, 11.6), (EXHAUST_HEADER_X + 2.4, 17.0, 16.0), "exhaust"),
        el((EXHAUST_HEADER_X - 2.8, 12.9, 15.0), (EXHAUST_HEADER_X + 2.8, 17.4, 16.0), "deck"),
    ]
    for part in head:
        e += subtract(part, HEAD_CAVITIES)
    for x0, x1 in ((1.6, 3.2), (12.8, 14.4)):
        for z0, z1 in ((1.6, 3.2), (12.8, 14.4)):
            e.append(el((x0, 14.8, z0), (x1, 17.8, z1), "steel"))
    e += port_elements()
    # The spark plug is NOT part of this model any more. It is an installable
    # component now, so it lives in its own model that the block entity renderer
    # draws only when one is fitted - see spark_plug_elements. The head keeps its
    # boss either way, because the boss is the threaded seat cast into the head
    # and is there whether or not anything is screwed into it.
    if link_back or link_ahead:
        e += manifold_elements(link_back, link_ahead)
    # The exhaust, on every cylinder: see exhaust_elements.
    e += exhaust_elements(link_back, link_ahead)
    # The valve gear's static half, on every cylinder whether or not it has
    # neighbours - unlike the manifold, a single needs its own pushrods and its
    # own rocker shaft, and the linking only decides how far they reach.
    e += pushrod_guide_elements(link_back, link_ahead)
    e += rocker_shaft_elements(link_back, link_ahead)
    return e


# ===========================================================================
# COMBUSTION FLASH - the burn, drawn inside the chamber for a few ticks
# ===========================================================================
# Rendered translucent, at full brightness and fading out, so it reads as light
# inside the cylinder rather than as a solid object appearing in it.
#
# THE SPRITE IS THE EFFECT. combustion_flash.png is one soft radial blob -
# white-hot core, orange rim, transparent edge - and every face here takes the
# *whole* sprite rather than the world-aligned slice the rest of this generator
# emits. That is the difference between a fireball and what this used to be: a
# 0.95-tall disc whose side faces sampled a thin, almost fully transparent strip
# from the top of the blob, which is why the old flash read as a dim smear.
#
# SHAPE. Two crossed slabs plus a core, not one disc. A single disc has a
# silhouette that collapses to a line from some angles and the engine is meant
# to be looked at from all of them; crossed slabs always present one face
# roughly square-on, and their translucent overlap in the middle is what makes
# the centre the brightest part of the burn.
#
# PLACEMENT. The top sits just under the chamber roof and the bottom reaches
# down to the top of the cutaway window, so the burn fills the space the player
# can actually see into. It is *not* clipped to the clearance volume: at TDC the
# piston crown covers all but the top half unit of it, and the depth buffer
# does that for free because the piston is opaque and drawn first. As the crank
# turns the charge down the bore, more of the same flash is uncovered - which is
# precisely what a burning charge pushing a piston looks like.
FLASH_TEX = {"particle": "combustion_flash", "flash": "combustion_flash"}

# Whole sprite on every face. See above - this is load-bearing, not decoration.
FULL_SPRITE = {face: [0.0, 0.0, 16.0, 16.0] for face in FACE_ORDER}

FLASH_TOP = 13.96          # a hair under the chamber roof at 14.0
FLASH_BOTTOM = 12.10       # the top of the cutaway window between fin and head
FLASH_HALF = 2.6           # 5.2 across: 57 % of the 9.2 bore
FLASH_HALF_THICK = 0.45


def combustion_flash_elements():
    c = 8.0
    return [
        # crossed slabs, one along each horizontal axis
        el((c - FLASH_HALF, FLASH_BOTTOM, c - FLASH_HALF_THICK),
           (c + FLASH_HALF, FLASH_TOP, c + FLASH_HALF_THICK), "flash", uvs=FULL_SPRITE),
        el((c - FLASH_HALF_THICK, FLASH_BOTTOM, c - FLASH_HALF),
           (c + FLASH_HALF_THICK, FLASH_TOP, c + FLASH_HALF), "flash", uvs=FULL_SPRITE),
        # the core, drawn on top of both so the middle blows out to white
        el((c - 1.3, FLASH_BOTTOM + 0.35, c - 1.3),
           (c + 1.3, FLASH_TOP - 0.1, c + 1.3), "flash", uvs=FULL_SPRITE),
    ]


# ===========================================================================
# CARBURETOR - a compact intake component hung off the head's intake side,
# not a box centred in its own block.
# ===========================================================================
CARB_TEX = {"particle": "carburetor", "body": "carburetor",
            "brass": "brass", "steel": "journal"}

# --- float bowl -----------------------------------------------------------
# The bowl is built as a floor plus three walls, deliberately open on +Z. That
# opening is the sight window: the renderer draws the real tank contents inside
# it, so the fuel level a player sees is the amount the engine will actually
# burn, not a decoration. An open front rather than a modelled glass pane keeps
# it in the same cutaway idiom as the crankcase and the cylinder.
BOWL_X0, BOWL_X1 = 5.2, 10.8
BOWL_Z0, BOWL_Z1 = 4.0, 7.8
BOWL_WALL = 1.0
BOWL_FLOOR_TOP = 1.8          # inner floor - fuel sits on this
BOWL_RIM = 4.4                # underside of the clamp ring - fuel stops here

# The air cleaner and the throttle lever both hang off the intake side, so the
# carburetor's own centreline in Z is worth having in one place.
HORN_CZ = 2.65
THROTTLE_PIVOT = (12.0, 5.6, 2.6)


def carburetor_elements():
    e = [
        # Deliberately a touch wider and deeper than the Cylinder's intake
        # flange, which reaches 1.8 up into this block. Matching it exactly -
        # which it used to - shares three planes with it across two different
        # blocks, and the pair flickers wherever the seam is visible. Larger,
        # the carburetor's flange simply swallows the head's, the same way the
        # Oil Sump's flange swallows the crankcase's joint face.
        el((4.5, 1.4, 0.1), (11.5, 2.8, 4.7), "body"),      # mounting flange
        el((5.6, 2.6, 0.9), (10.4, 4.6, 4.4), "body"),      # throat
        el((6.3, 4.4, 1.5), (9.7, 6.4, 3.9), "body"),       # venturi waist
        el((5.6, 6.2, 0.9), (10.4, 8.4, 4.4), "body"),
        el((4.9, 8.2, 0.3), (11.1, 9.8, 5.0), "body"),      # air horn
    ]
    # --- float bowl, open on +Z so the fuel level reads from outside -------
    e.append(el((BOWL_X0, 1.0, BOWL_Z0),
                (BOWL_X1, BOWL_FLOOR_TOP, BOWL_Z1), "body"))          # floor
    e.append(el((BOWL_X0, BOWL_FLOOR_TOP, BOWL_Z0),
                (BOWL_X0 + BOWL_WALL, BOWL_RIM + 0.1, BOWL_Z1), "body"))
    e.append(el((BOWL_X1 - BOWL_WALL, BOWL_FLOOR_TOP, BOWL_Z0),
                (BOWL_X1, BOWL_RIM + 0.1, BOWL_Z1), "body"))
    e.append(el((BOWL_X0 + BOWL_WALL, BOWL_FLOOR_TOP, BOWL_Z0),
                (BOWL_X1 - BOWL_WALL, BOWL_RIM + 0.1, BOWL_Z0 + 1.0), "body"))
    e.append(el((4.9, BOWL_RIM, 4.1), (11.1, 5.3, 8.1), "brass"))     # clamp ring / lid
    # --- fuel inlet and the line feeding the bowl --------------------------
    # Sits above the clamp ring on purpose: anything at bowl height would hang
    # in front of the sight window and hide the very thing it is next to.
    e.append(el((7.2, 5.3, 7.4), (8.8, 6.8, 9.6), "brass"))    # inlet banjo
    e.append(el((6.9, 6.5, 9.0), (9.1, 7.7, 10.3), "brass"))   # union nut
    e.append(el((7.5, 7.5, 9.3), (8.5, 9.8, 10.0), "brass"))   # supply line
    # --- fuel/mixture pipe running down onto the head's intake flange ------
    # Straddles z 3.2 rather than ending on it: that is where the head's corner
    # stud boss, in the block below, has its own outward face.
    e.append(el((3.0, 1.0, 1.75), (4.4, 2.4, 3.25), "brass"))  # union on the head
    e.append(el((4.2, 1.5, 2.2), (5.6, 2.3, 2.8), "brass"))    # pipe into the body
    # --- throttle. Only the shaft is static; the lever is a partial model so
    # its angle can follow the authoritative throttle setting.
    e.append(el((9.8, 5.2, 2.2), (12.4, 6.0, 3.0), "brass"))   # throttle shaft
    e.append(el((3.6, 3.0, 1.8), (5.8, 4.0, 3.0), "brass"))    # idle screw
    return e


# ===========================================================================
# THROTTLE LEVER - authored with its pivot on the block centre, so the
# renderer can rotateCentered() and then translate it onto the real shaft.
# ===========================================================================
THROTTLE_TEX = {"particle": "brass", "brass": "brass", "steel": "journal"}


def throttle_lever_elements():
    return [
        el((7.1, 7.1, 7.1), (8.9, 8.9, 8.9), "steel"),      # shaft end / pivot boss
        el((7.5, 7.4, 8.6), (8.5, 8.6, 11.6), "brass"),     # lever arm
        el((7.3, 7.1, 11.2), (8.7, 8.9, 12.2), "brass"),    # cable pin
    ]


# ===========================================================================
# AIR FILTER - an old oil-bath style cleaner clamped onto the air horn
# ===========================================================================
# Authored directly in Carburetor block space, so the renderer draws it with no
# transform at all when one is installed.
FILTER_TEX = {"particle": "air_filter", "case": "air_filter",
              "mesh": "air_filter_mesh", "steel": "journal", "brass": "brass"}


def air_filter_elements():
    e = [el((6.6, 9.4, HORN_CZ - 1.4), (9.4, 10.6, HORN_CZ + 1.4), "steel")]
    e += round_section_at(8, HORN_CZ, 10.4, 11.6,
                          steps(2.65, 1.55, 2.1), "case")     # canister
    e += round_section_at(8, HORN_CZ, 11.6, 13.2,
                          steps(2.45, 1.45, 1.95), "mesh")    # element
    e += round_section_at(8, HORN_CZ, 13.2, 14.6, steps(2.65, 1.55, 2.1), "case")
    e += round_section_at(8, HORN_CZ, 14.6, 15.3,
                          steps(2.85, 1.65, 2.25), "case")    # lid
    e.append(el((7.3, 15.3, HORN_CZ - 0.7), (8.7, 16.1, HORN_CZ + 0.7), "brass"))
    return e


# ---------------------------------------------------------------------------
# The valvetrain's moving half
# ---------------------------------------------------------------------------
# What a block entity renderer draws, because it moves: the camshaft turning at
# half crank speed, the pushrods rising and falling with the lobes, the rockers
# swinging on their shaft, and the valves being pushed off their seats.
#
# All four are pure functions of the engine's one authoritative cycle position -
# see CamshaftTiming and ValveTiming in the Java - so none of them has an
# animation timer and none of them can drift from the piston below it.
# THE TIMING DRIVE, and why it looks the way it does.
#
# The 2:1 between crank and camshaft is the defining visible fact of a
# four-stroke, so it has to be drawn. Drawing it as a gear on the crankshaft
# meshing with a gear on the camshaft turns out to be impossible here, and the
# arithmetic is worth writing down so nobody tries again:
#
#   * the crankshaft runs down the middle of its block, at (8, 8);
#   * the camshaft has to be out on the intake flank, at (CAM_CY, CAM_CZ), or it
#     cannot be seen at all - which was the whole complaint;
#   * that is 9.56 units apart, and a meshing pair spanning 9.56 at 2:1 needs a
#     camshaft gear 12.7 units ACROSS. Most of a block, hanging seven units out
#     into whatever the player built beside the engine.
#
# What the engine has instead is what a real one has: the crankshaft turns a
# DRIVE GEAR inside the crankcase, and that gear meshes with the camshaft's own.
# Both of those are visible, they are the right sizes, and they mesh - so the
# ratio is read straight off the parts. The drive gear turns at exactly crank
# speed, which is what a gear geared 1:1 to the crankshaft does, and the wheel it
# drives is twice its diameter and therefore turns at half. Nothing here is a
# separate clock: the small one is given the crank angle and the big one the cam
# angle, and the cam angle IS half the cycle by construction.
#
# Both live inside TIMING_POCKET, the machined opening the crankcase and the cam
# cradle are cut back for, so a turning gear never passes through a casting.
TIMING_X0, TIMING_X1 = 1.5, 3.3      # inside the pocket, clear of the first lobe
TIMING_DRIVE_R = 1.5                 # the gear the crankshaft turns
TIMING_CAM_R = 3.0                   # twice it, because that is the ratio

# Where the drive gear sits: straight up from the camshaft's axis, at the mesh
# distance, which puts it at very nearly the crankshaft's own height and clear of
# every casting on the flank. Its axis is a stub out of the timing case.
TIMING_DRIVE_CY = CAM_CY + TIMING_DRIVE_R + TIMING_CAM_R
TIMING_DRIVE_CZ = CAM_CZ


def camshaft_running_elements(drive=False):
    """The shaft and its lobes, authored ON THE BLOCK CENTRE so it can be turned.

    Everything that rotates in this mod is drawn with Create's
    {@code rotateCentered}, which pivots about the block's own centre and nothing
    else. So a part whose real axis is somewhere else is authored about the centre
    and TRANSLATED into place afterwards - translate first, then rotate, which
    turns it on its own axis and then puts it where it belongs. That is why the
    numbers here are 8 and not CAM_CY: the renderer supplies the offset, and the
    previewer applies the identical pair.

    Built from the SAME two builders the item is - cam_lobe_elements and
    cam_gear_elements, at the same proportions and in the same three materials -
    so what the player installs and what appears in the engine cannot drift into
    looking like different machines. The item shows three lobes because it is an
    icon; the installed shaft shows the two its cylinder actually has.

    WHERE THE NOSES POINT is not decoration. Each lobe is authored so that when
    the shaft has turned to that valve's peak-lift cam angle, its nose is pointing
    straight up at the follower - see CamshaftTiming.lobeAngleDegrees, which is
    where those angles come from. The intake peaks at cam 315 and the exhaust at
    cam 225, a quarter turn apart, which is what puts the two noses on the two
    octants below.
    """
    e = round_section_x(8.0, 8.0, 0.0, 16.0, octagon(CAM_R), "steel")
    for x, nose in zip(VALVE_X, CAM_LOBE_NOSE):
        # Journals either side of each lobe, so the shaft is carried where the
        # load is rather than reading as a bare rod with bumps threaded onto it.
        for jx in (x - 2.3, x + 1.5):
            e += round_section_x(8.0, 8.0, jx, jx + 0.8, octagon(CAM_R + 0.35), "steel")
        e += cam_lobe_elements(x - 1.35, x + 1.35, 8.0, 8.0,
                               CAM_BASE_R, CAM_LOBE_R, nose)
    if drive:
        e += cam_gear_elements(TIMING_X0, TIMING_X1, 8.0, 8.0, TIMING_CAM_R)
    return e


def timing_drive_gear_elements():
    """The gear the crankshaft turns, authored about the block centre.

    Half the diameter of the one on the camshaft, and that is the whole message:
    a player who can see a small wheel driving one twice its size can read the
    ratio without being told it, and the camshaft turning visibly slower than the
    crankshaft then confirms what the wheels already said.
    """
    return cam_gear_elements(TIMING_X0, TIMING_X1, 8.0, 8.0, TIMING_DRIVE_R)


def timing_case_elements():
    """The static half of the drive: the case the pocket is machined into.

    A rim round the opening so it reads as a deliberate aperture rather than as a
    chunk missing out of the casting, the boss the drive gear's stub comes out
    of, and the bolt bosses a real cover would be held on by. None of it moves,
    so none of it can drift from anything.
    """
    px0, px1, py0, py1, pz = TIMING_POCKET
    e = [
        # The machined face at the back of the pocket, which is what the gears
        # are seen against.
        el((px0, py0, pz - 0.45), (px1, py1, pz), "deck"),
        # The stub the drive gear runs on. It runs along the crank axis like every
        # other shaft here, so it comes out of the pocket's INBOARD wall - the one
        # at px1 - and not out of the face behind the gears.
        *round_section_x(TIMING_DRIVE_CY, TIMING_DRIVE_CZ, TIMING_X1 - 0.15, px1 + 0.5,
                         octagon(0.75), "steel"),
    ]
    # The rim, on three sides: the fourth is open to the cam cradle below, which
    # is where the camshaft comes through.
    e.append(el((px0, py1 - 0.45, -0.55), (px1, py1, pz), "deck"))
    for x0 in (px0, px1 - 0.5):
        e.append(el((x0, py0, -0.55), (x0 + 0.5, py1, pz), "deck"))
    # Bolt bosses for the cover that is not fitted, which is the same joke the
    # open cam cradle tells: this is an engine you can see the works of.
    for y in (2.4, 6.0, 9.6):
        e.append(el((px0 + 0.1, y, -0.8), (px0 + 0.65, y + 0.7, -0.5), "steel"))
        e.append(el((px1 - 0.65, y, -0.8), (px1 - 0.1, y + 0.7, -0.5), "steel"))
    return e


def pushrod_running_elements():
    """One pushrod, authored at zero lift. The renderer translates it in Y.

    It reaches from the cam's follower, one block down, to the rocker's outer
    end - so it is drawn by the CYLINDER, which knows the cycle angle, and
    simply extends past the bottom of its own block. Block entity renderers are
    not clipped to their block, which is the same licence the connecting rod
    already takes.
    """
    # Cylinder-local: the cam sits at crankshaft-local CAM_CY, one block below.
    # On the BASE circle, which is where a follower sits when its valve is shut.
    # The renderer lifts it by the lift, and base + lift is the nose - so the
    # follower is on the lobe at both ends of the travel and everywhere between.
    foot = CAM_CY - 16.0 + CAM_BASE_R
    return [
        # The follower riding the lobe.
        el((-0.95, foot - 0.5, PUSHROD_CZ - 0.95), (0.95, foot + 0.9, PUSHROD_CZ + 0.95), "steel"),
        # The rod itself, up to just under the rocker's outer end.
        el((-PUSHROD_R, foot + 0.9, PUSHROD_CZ - PUSHROD_R),
           (PUSHROD_R, ROCKER_PIVOT_Y - 1.1, PUSHROD_CZ + PUSHROD_R), "steel"),
        # Its cup, where the rocker presses on it.
        el((-0.75, ROCKER_PIVOT_Y - 1.45, PUSHROD_CZ - 0.75),
           (0.75, ROCKER_PIVOT_Y - 0.85, PUSHROD_CZ + 0.75), "steel"),
    ]


def rocker_running_elements():
    """One rocker arm, authored about the BLOCK CENTRE so it can be turned.

    Two arms of one piece: the short outer one the pushrod lifts, and the long
    inner one that reaches over the head to press the valve down. Its pivot is
    put on the block centre for the same reason the camshaft's axis is - see
    camshaft_running_elements - and the renderer translates it onto the real
    shaft afterwards.
    """
    # z of the valve and of the pushrod, measured from the pivot and re-centred.
    valve_z = 8.0 + (VALVE_CZ - ROCKER_PIVOT_Z)
    rod_z = 8.0 + (PUSHROD_CZ - ROCKER_PIVOT_Z)
    return [
        el((-1.15, 6.85, 6.85), (1.15, 9.15, 9.15), "steel"),          # boss on the shaft
        el((-0.75, 7.45, 8.9), (0.75, 8.55, valve_z + 0.4), "steel"),  # arm to the valve
        el((-0.9, 7.1, valve_z - 0.7), (0.9, 8.5, valve_z + 0.7), "steel"),  # its tip
        el((-0.7, 7.5, rod_z - 0.4), (0.7, 8.5, 7.1), "steel"),        # the short end
        # THE ONE BRASS POINT ON THE WHOLE VALVE GEAR, and it is on THIS end for
        # a reason worth writing down. The pad over the valve is the contact that
        # matters mechanically, and it is also the one a player never sees: it
        # sits over the bore, on the far side of the head from the flank the
        # valve gear is on. This pad is where the pushrod pushes, it is on the
        # side the player is standing, and watching it rise is how the linkage
        # explains itself. Everything else up here is steel, so the eye goes to
        # the one thing that is moving rather than to a scattering of gold.
        el((-0.85, 7.05, rod_z - 0.85), (0.85, 7.65, rod_z + 0.85), "brass"),
    ]


def valve_running_elements(exhaust=False):
    """One valve, authored seated. The renderer translates it DOWN to open it.

    Since the ports were cut open the valve has its HEAD: a disc that sits in its
    seat in the chamber roof, at the end of its port, and drops out of it into the
    chamber as the valve opens. That disc is what makes a valve read as the thing
    that opens a passage rather than as a rod standing beside one - seen from the
    port it closes a hole, seen through the barrel's window it comes down into the
    chamber over the piston. tools/check_models.py swings it against the piston
    through the whole cycle.

    Two of them now, because the two valves of a cylinder are not the same part
    and a player trying to read the cycle needs to know which one moved. The
    exhaust valve's spring and retainer are drawn in the temper colours steel
    takes on running hot - the straw-to-blue a real exhaust valve wears within
    hours of running - and the intake valve's stay bright. Same geometry, so the
    rocker lands on both identically; only the material says which is which.
    """
    metal = "hot" if exhaust else "steel"
    return [
        el((-VALVE_HEAD_R, CHAMBER_ROOF, VALVE_CZ - VALVE_HEAD_R),
           (VALVE_HEAD_R, CHAMBER_ROOF + 0.45, VALVE_CZ + VALVE_HEAD_R), metal),
        el((-0.3, CHAMBER_ROOF + 0.4, VALVE_CZ - 0.3), (0.3, HEAD_TOP + 2.9, VALVE_CZ + 0.3), "steel"),
        # The spring, drawn as three coils so it reads as a spring rather than a
        # tube - and in STEEL, which is what a valve spring is. It was brass, and
        # with the rocker pads and the plug's terminal beside it the head had
        # half a dozen gold points on it and no hierarchy at all.
        *[el((-0.8, HEAD_TOP + 0.5 + i * 0.75, VALVE_CZ - 0.8),
             (0.8, HEAD_TOP + 0.95 + i * 0.75, VALVE_CZ + 0.8), metal) for i in range(3)],
        # The retainer the rocker presses on.
        el((-0.85, HEAD_TOP + 2.75, VALVE_CZ - 0.85), (0.85, HEAD_TOP + 3.3, VALVE_CZ + 0.85), metal),
    ]


# ===========================================================================
# CAMSHAFT - the valvetrain, one per engine
# ===========================================================================
# The ITEM's geometry. What the player sees in the world is the running gear the
# Crankshaft and Cylinder renderers draw - a shaft along the intake flank, a
# pushrod and a rocker per valve - and none of that would read as one object in
# an inventory slot. So this is the part as it looks in the hand: a journal with
# four pairs of lobes on it and the timing cogwheel at one end, which is exactly
# what the recipe makes and exactly what it does.
#
# Authored along X, like every other shaft in this file, and turned into the
# standard item pose by the display block below.
CAM_TEX = {"particle": "journal", "steel": "journal", "web": "crank_web",
           "gear": "cast_iron"}

# The moving valve gear. Steel for the shafts and rods, brass for the bearing
# surfaces and the springs - the same two materials the rest of the engine's
# working parts are drawn in, so the valvetrain reads as part of the machine
# rather than as something bolted to the outside of it.
VALVETRAIN_TEX = {"particle": "journal", "steel": "journal", "brass": "brass",
                  "web": "crank_web", "hot": "exhaust_steel"}

# Lobe pairs, one per cylinder the mod supports. Spaced on the same 3.2 pitch the
# crank webs use, so the two shafts read as parts of one engine.
CAM_LOBE_X = (3.4, 6.6, 9.8, 13.0)


# The item's own layout. It is an ICON before it is a drawing: what has to
# survive being shrunk to sixteen pixels is a big toothed wheel at one end and a
# shaft with a few unmistakable bumps on it. The previous version tried to be an
# inline-4's camshaft - eight lobe plates on a 3.2 pitch - and at inventory scale
# eight one-pixel plates are a comb, not a camshaft.
#
# So the item shows THREE lobes, widely spaced, each with a nose long enough to
# break the shaft's outline, and the timing gear it is actually driven by. The
# installed camshaft grows a lobe pair per cylinder; the item is the part, not
# the parts list.
ITEM_LOBE_X = (6.4, 9.9, 13.4)

# Nose directions, one per lobe, as (z, y) unit offsets. Three different clock
# angles, because a camshaft's lobes are staggered and a shaft whose bumps all
# point the same way reads as a threaded rod.
ITEM_LOBE_NOSE = ((0.0, 1.0), (-0.7071, 0.7071), (-1.0, 0.0))

CAM_GEAR_HUB_R = 2.0
CAM_GEAR_WEB_R = 4.2
CAM_GEAR_TIP_R = 5.6


def ray_box(x0, x1, cy, cz, direction, a, b, w, tex):
    """A box standing off a shaft's axis, from radius `a` out to radius `b`.

    `direction` is a (z, y) unit vector: the four axes give a clean rectangle,
    the four diagonals give the square block that reads as a feature pointing
    between two axes. Everything that stands off a round shaft in this file - a
    gear tooth, a cam nose - is one of these, so they are all the same shape
    language and all bounded the same way.
    """
    dz, dy = direction
    ya, za = cy + dy * a, cz + dz * a
    yb, zb = cy + dy * b, cz + dz * b
    py, pz = abs(dz) * w, abs(dy) * w
    return el((x0, min(ya, yb) - py, min(za, zb) - pz),
              (x1, max(ya, yb) + py, max(za, zb) + pz), tex)


# Eight directions, in the order a wheel's teeth go round.
OCTANTS = ((0.0, 1.0), (0.7071, 0.7071), (1.0, 0.0), (0.7071, -0.7071),
           (0.0, -1.0), (-0.7071, -0.7071), (-1.0, 0.0), (-0.7071, 0.7071))


def octagon(r):
    """The three-step section of a regular octagon of circumradius `r`."""
    return steps(r, r * 0.383, r * 0.707)


def cam_gear_elements(x0, x1, cy, cz, tip_r, tex="web", tooth_tex="steel", hub_tex="steel"):
    """A timing gear: hub, web, and eight teeth standing off the rim.

    The teeth are the whole point. A plain disc on the end of a shaft is a
    flange, and a flange says nothing about what drives what - where a toothed
    wheel says "this is geared to something", which is the one fact the timing
    drive exists to communicate. Eight is enough to read as toothed at inventory
    scale and few enough that each one survives being a pixel and a half wide.

    The teeth are drawn in the brighter steel rather than in the web's cast iron,
    so the rim catches the light and the wheel reads as toothed from across the
    room instead of only in the hand.
    """
    web_r = tip_r * 0.74
    hub_r = tip_r * 0.34
    e = round_section_x(cy, cz, x0, x1, octagon(web_r), tex)
    for direction in OCTANTS:
        e.append(ray_box(x0 + 0.15, x1 - 0.15, cy, cz, direction,
                         web_r * 0.86, tip_r, tip_r * 0.17, tooth_tex))
    # The hub, proud of the web on both faces, so the wheel reads as a casting
    # keyed to a shaft rather than as a disc cut out of card.
    e += round_section_x(cy, cz, x0 - 0.6, x1 + 0.3, octagon(hub_r), hub_tex)
    return e


def cam_lobe_elements(x0, x1, cy, cz, base_r, nose_r, nose, tex="web", tip_tex="steel"):
    """One lobe: a round base circle with a nose standing off it.

    A cam lobe is not a disc and must not be drawn as one. The base circle is
    the part the follower rides while nothing happens; the nose is the part a
    player watches come round and push. Drawing only the circle - which is what
    a plain plate is - loses the single fact the shape carries, and loses the
    rotation with it, because a circle on a shaft looks identical at every angle.

    The nose is built as a flank and a tip, and the tip is in the brighter steel:
    a hardened cam nose really is the polished part of the shaft, and it is also
    what makes the lobe's clock angle readable while it turns.
    """
    e = round_section_x(cy, cz, x0, x1, octagon(base_r), tex)
    e.append(ray_box(x0 + 0.1, x1 - 0.1, cy, cz, nose,
                     base_r * 0.4, nose_r - 0.5, base_r * 0.55, tex))
    e.append(ray_box(x0 + 0.25, x1 - 0.25, cy, cz, nose,
                     nose_r - 0.75, nose_r, base_r * 0.42, tip_tex))
    return e


def camshaft_elements():
    """The Camshaft as it looks in the hand.

    Read left to right: the timing gear it is driven by, a brass thrust collar,
    three staggered lobes on a machined shaft, and the rear journal it is
    supported on. That is the same object, in the same materials, as the one the
    Crankshaft renderer puts in the engine - see camshaft_running_elements, which
    uses these same builders at the same proportions so the two cannot drift into
    looking like different machines.
    """
    e = [
        # The journal, running the length of the part and out at both ends -
        # a camshaft is supported at both ends and driven from one.
        *round_section_x(8.0, 8.0, 0.0, 16.0, octagon(1.0), "steel"),
    ]
    e += cam_gear_elements(1.5, 3.4, 8.0, 8.0, CAM_GEAR_TIP_R)
    # The retaining nut on the nose of the shaft, outboard of the gear.
    #
    # And it is STEEL, not brass. A brass one was tried and it is the wrong
    # accent twice over: on a wheel this size it lands square on the gear's face
    # at every pose the icon is drawn at, so it reads as a gold boss rather than
    # as a nut, and a camshaft is a hardened steel part with no brass on it
    # anywhere. What separates this part is the machined steel of the teeth and
    # the lobe tips against the cast iron of the web and the lobe bodies, which
    # is the same three-material language the Crankshaft is drawn in.
    e += round_section_x(8.0, 8.0, 0.2, 1.2, octagon(1.5), "steel")
    for x, nose in zip(ITEM_LOBE_X, ITEM_LOBE_NOSE):
        e += cam_lobe_elements(x - 1.1, x + 1.1, 8.0, 8.0, 1.8, 4.3, nose)
    # The rear journal: wider than the shaft, so the part ends in a bearing
    # surface rather than in a cut.
    e += round_section_x(8.0, 8.0, 14.9, 16.0, octagon(1.45), "steel")
    return e


# ===========================================================================
# REDSTONE CONTROL MODULE - an item, plugged into a placed Crankshaft
# ===========================================================================
# Never drawn in the world: the module lives inside the crankcase's control
# area, and what the player sees of it there is the value box Create draws for
# its mode. This geometry exists only so the item has an icon that reads as a
# plug-in module rather than as a flat card.
MODULE_TEX = {"particle": "control_module", "case": "control_module",
              "brass": "brass", "steel": "journal"}


def control_module_elements():
    return [
        el((5.2, 4.6, 6.5), (10.8, 12.4, 9.5), "case"),      # moulded housing
        el((4.6, 5.8, 6.9), (11.4, 11.2, 9.1), "case"),      # side flanges
        el((6.3, 12.4, 7.1), (9.7, 13.3, 8.9), "steel"),     # cable gland
        el((6.6, 3.2, 6.9), (9.4, 4.6, 9.1), "brass"),       # edge connector
        el((5.3, 2.6, 7.1), (6.5, 4.8, 8.9), "brass"),       # locating pins
        el((9.5, 2.6, 7.1), (10.7, 4.8, 8.9), "brass"),
    ]


# ===========================================================================
# FLYWHEEL - large diameter, narrow, heavy rim, four spokes
# ===========================================================================
FLY_TEX = {"particle": "flywheel", "rim": "flywheel", "face": "flywheel_face",
           "hub": "cast_iron", "steel": "journal"}


def flywheel_elements():
    side = {"east": "face", "west": "face"}
    e = [el((0, 6, 6), (16, 10, 10), "steel")]              # through shaft
    # Retaining collars either side of the hub. They are what makes the wheel
    # look keyed to the shaft rather than threaded onto it, and being off the
    # axis they are the part of a spinning flywheel the eye actually tracks.
    e.append(el((3.0, 5.7, 5.7), (4.0, 10.3, 10.3), "steel"))
    e.append(el((12.0, 5.7, 5.7), (13.0, 10.3, 10.3), "steel"))
    e.append(el((5.0, 5.2, 6.4), (11.0, 10.8, 9.6), "hub", side))
    e.append(el((5.0, 6.4, 5.2), (11.0, 9.6, 10.8), "hub", side))
    e.append(el((5.0, 5.7, 5.7), (11.0, 10.3, 10.3), "hub", side))
    e.append(el((6.5, 1.6, 6.8), (9.5, 14.4, 9.2), "rim", side))   # spokes
    e.append(el((6.5, 6.8, 1.6), (9.5, 9.2, 14.4), "rim", side))
    for f, t in (((6.4, 13.6, 3.6), (9.6, 15.75, 12.4)),
                 ((6.4, 0.25, 3.6), (9.6, 2.4, 12.4)),
                 ((6.4, 3.6, 0.25), (9.6, 12.4, 2.4)),
                 ((6.4, 3.6, 13.6), (9.6, 12.4, 15.75)),
                 ((6.4, 11.6, 1.1), (9.6, 14.9, 4.4)),
                 ((6.4, 11.6, 11.6), (9.6, 14.9, 14.9)),
                 ((6.4, 1.1, 1.1), (9.6, 4.4, 4.4)),
                 ((6.4, 1.1, 11.6), (9.6, 4.4, 14.9))):
        e.append(el(f, t, "rim", side))
    return e


# ===========================================================================
# RADIATOR - optional water cooling, level with the cylinders at the free end
# ===========================================================================
# Authored facing WEST: the core at low x with its face to the open air, the
# engine beyond x 16. The blockstate turns it for the other three directions and
# RadiatorRenderer turns the fan and the coolant the same way, so there is one
# model of each rather than four.
#
# The hoses and the pump run past the block's edge on purpose. The barrel stands
# 1.0 inside its own block and the head 0.6, so a hose that stopped at the seam
# would end in the air a sixteenth short of the thing it cools.
RAD_TEX = {"particle": "radiator_tank", "tank": "radiator_tank",
           "core": "radiator_core", "hose": "radiator_hose", "frame": "crankcase_deck",
           "steel": "journal", "brass": "brass", "cast": "cast_iron"}
FAN_TEX = {"particle": "brass", "blade": "brass", "steel": "journal"}

RAD_TOP_HOSE = (14.7, 4.5)       # y, z of the hose off the head's water jacket
RAD_BOTTOM_HOSE = (2.0, 11.5)    # and of the one back into the bottom of the barrel
RAD_SHROUD_BORE = 5.7            # half the opening the fan turns in
FAN_TIP = 5.2                    # reach of a blade
FAN_BLADE_HALF = 1.1             # half its width: hypot of the two stays in the bore
# The sight glass: a brass channel on the face, open to the front like the
# carburetor's float bowl, with the coolant drawn inside it by RadiatorRenderer.
GAUGE = {"x": (1.8, 3.0), "y": (3.6, 12.2), "z": (12.2, 14.0)}


def radiator_elements():
    e = [
        el((3.0, 3.2, 1.4), (6.0, 12.6, 14.6), "core"),               # tubes and fins
        el((2.6, 2.6, 0.6), (6.4, 13.2, 1.6), "frame"),               # side channels
        el((2.6, 2.6, 14.4), (6.4, 13.2, 15.4), "frame"),
        el((2.2, 12.4, 0.8), (6.8, 15.4, 15.2), "tank"),              # header tank
        el((2.6, 15.2, 1.6), (6.4, 15.9, 14.4), "tank"),              # ... and its crown
        el((2.4, 0.7, 0.8), (6.6, 3.4, 15.2), "tank"),                # bottom tank
    ]
    # Filler neck and cap, where the steam comes from.
    e += round_section_at(4.5, 8.0, 15.7, 16.4, steps(1.1, 0.5, 0.85), "tank")
    e += round_section_at(4.5, 8.0, 16.4, 17.1, steps(1.5, 0.7, 1.15), "brass")
    # --- sight glass ---
    (gx0, gx1), (gy0, gy1), (gz0, gz1) = GAUGE["x"], GAUGE["y"], GAUGE["z"]
    e += [el((2.6, gy0, gz0), (gx1 + 0.1, gy1, gz1), "brass"),
          el((gx0, gy0, gz0), (2.7, gy1, gz0 + 0.4), "brass"),
          el((gx0, gy0, gz1 - 0.4), (2.7, gy1, gz1), "brass"),
          el((gx0, gy0, gz0 + 0.3), (2.7, gy0 + 0.6, gz1 - 0.3), "brass"),
          el((gx0, gy1 - 0.6, gz0 + 0.3), (2.7, gy1, gz1 - 0.3), "brass")]
    # --- fan shroud: a plate on the back of the core with a round-ish opening ---
    b = RAD_SHROUD_BORE
    e += frame((5.9, 1.9, 1.5), (7.9, 14.1, 14.5),
               ((5.0, 8 - b, 8 - b), (9.0, 8 + b, 8 + b)), "frame")
    k = 1.7
    for sy in (-1, 1):
        for sz in (-1, 1):
            y = sorted((8 + sy * b, 8 + sy * (b - k)))
            z = sorted((8 + sz * b, 8 + sz * (b - k)))
            e.append(el((6.0, y[0], z[0]), (7.8, y[1], z[1]), "frame"))
    # --- hoses, with a clamp at each end ---
    for (cy, cz), r, x0, x1 in ((RAD_TOP_HOSE, 1.05, 6.6, 17.2),
                                (RAD_BOTTOM_HOSE, 0.95, 6.4, 17.2)):
        e += round_section_x(cy, cz, x0, x1, steps(r, r * 0.45, r * 0.78), "hose")
        for c0 in (7.0, 14.9):
            e += round_section_x(cy, cz, c0, c0 + 0.7,
                                 steps(r + 0.22, r * 0.5, (r + 0.22) * 0.78), "steel")
    # --- water pump on the end of the barrel; its shaft carries the fan ---
    e += round_section_x(8.0, 8.0, 14.2, 17.2, steps(2.4, 1.1, 1.8), "cast")
    e += round_section_x(8.0, 8.0, 12.9, 14.3, steps(1.5, 0.7, 1.15), "cast")
    # --- stays from the header tank and the bottom tank to the engine ---
    e.append(el((6.4, 12.7, 1.1), (17.2, 13.4, 1.8), "steel"))
    e.append(el((6.4, 2.6, 14.0), (17.2, 3.3, 14.7), "steel"))
    return e


def radiator_fan_elements():
    """Four broad blades on a hub, on the pump's own shaft.

    Each blade is two slabs a little apart along the shaft, the near one leading:
    the pitch of a pressed-steel fan, in the only shapes a block model has.
    """
    e = round_section_x(8.0, 8.0, 8.5, 13.1, steps(0.8, 0.36, 0.6), "steel")
    e += round_section_x(8.0, 8.0, 8.3, 10.3, steps(1.7, 0.75, 1.3), "steel")
    w, t = FAN_BLADE_HALF, FAN_TIP
    for sign in (-1, 1):
        near, far = sorted((8 + sign * 1.4, 8 + sign * t))
        # Two on y, two on z; the leading half always on the same side of travel.
        for lead, x in ((-1, 8.6), (1, 9.4)):
            a = sorted((8.0, 8.0 + sign * lead * w))
            e.append(el((x, near, a[0]), (x + 0.6, far, a[1]), "blade"))
            c = sorted((8.0, 8.0 - sign * lead * w))
            e.append(el((x, c[0], near), (x + 0.6, c[1], far), "blade"))
    return e


# ===========================================================================
def main():
    case = crankcase_elements(ignition_on=False)
    case_lit = crankcase_elements(ignition_on=True)
    case_joined = crankcase_elements(ignition_on=False, joined=True)
    case_joined_lit = crankcase_elements(ignition_on=True, joined=True)
    crank = crank_elements()
    rod = rod_elements()
    piston = piston_elements()
    cyl = cylinder_elements()
    plug = spark_plug_elements()
    carb = carburetor_elements()
    fly = flywheel_elements()
    lever = throttle_lever_elements()
    air_filter = air_filter_elements()

    sump = oil_sump_elements()

    write("block/crankshaft.json", model(CASE_TEX, case))
    # The same crankcase with the ignition live: lit lens, and the switch beside
    # it standing up. The blockstate picks between the two from the engine's
    # effective ignition, so they must never drift apart in anything else - hence
    # one builder, called twice, rather than two element lists.
    write("block/crankshaft_lit.json",
          model({**CASE_TEX, "ind": "indicator_on"}, case_lit))
    # ... and the same pair again for a section whose negative neighbour is
    # another crankcase, so the deck runs across the seam.
    write("block/crankshaft_joined.json", model(CASE_TEX, case_joined))
    write("block/crankshaft_joined_lit.json",
          model({**CASE_TEX, "ind": "indicator_on"}, case_joined_lit))
    write("block/oil_sump.json", model(SUMP_TEX, sump))
    write("block/crank_assembly_x.json", model(CRANK_TEX, crank))
    write("block/crank_assembly_z.json",
          model(CRANK_TEX, [transpose(x) for x in crank]))
    write("block/connecting_rod_x.json", model(ROD_TEX, rod))
    write("block/connecting_rod_z.json",
          model(ROD_TEX, [transpose(x) for x in rod]))
    write("block/piston_head.json", model(PISTON_TEX, piston))
    write("block/cylinder.json", model(CYL_TEX, cyl))
    # ... and the three variants that carry a share of the shared intake
    # manifold. The blockstate picks between them from which way the engine's
    # cylinder run continues, and turns them with the crank axis, so one set of
    # models serves an engine built along either axis.
    write("block/cylinder_manifold_negative.json",
          model(MANIFOLD_TEX, cylinder_elements(link_back=True)))
    write("block/cylinder_manifold_positive.json",
          model(MANIFOLD_TEX, cylinder_elements(link_ahead=True)))
    write("block/cylinder_manifold_both.json",
          model(MANIFOLD_TEX, cylinder_elements(link_back=True, link_ahead=True)))
    # The parts a block entity renderer draws are not turned by the blockstate,
    # so anything whose shape is not symmetric about the cylinder axis needs one
    # model per crank axis - the same rule the connecting rod already follows.
    # The valvetrain's moving parts. One pair per axis for anything whose shape
    # is not symmetric about the cylinder axis - the same rule the connecting rod
    # and the spark plug already follow, because a partial model is not turned by
    # the blockstate.
    #
    # TURNED, NOT MIRRORED, for Z. The baked castings a Z engine stands on are
    # turned a quarter by the blockstate's "y": 90, which carries the intake flank
    # from -Z to +X. A transposed copy is a MIRROR - it carries the same flank to
    # -X - so ever since the valve gear went in, a Z engine
    # had its camshaft, pushrods, rockers, valves and timing gears on the
    # opposite flank from the cradle, tunnels and guides they belong in. The
    # crank, rod, piston and flywheel never showed it, because each is symmetric
    # about its swing plane, where a mirror and a quarter turn agree. So every
    # asymmetric part here is built with rotate_y90, and the renderers turn their
    # offsets the same way; tools/check_models.py now asserts both.
    #
    # The camshaft comes in two: the plain slice every section draws, and the
    # DRIVE slice - the same shaft with its sprocket on the end - which only the
    # engine's first section has, because an engine has one timing drive and it
    # goes at the free end, opposite the flywheel.
    for suffix, parts in (("", camshaft_running_elements()),
                          ("_drive", camshaft_running_elements(drive=True))):
        write(f"block/camshaft_running{suffix}_x.json", model(CAM_TEX, parts))
        write(f"block/camshaft_running{suffix}_z.json",
              model(CAM_TEX, [rotate_y90(x) for x in parts]))
    drive_gear = timing_drive_gear_elements()
    write("block/timing_gear_x.json", model(CAM_TEX, drive_gear))
    write("block/timing_gear_z.json", model(CAM_TEX, [rotate_y90(x) for x in drive_gear]))
    case = timing_case_elements()
    write("block/timing_case_x.json", model({**CAM_TEX, **CASE_TEX}, case))
    write("block/timing_case_z.json",
          model({**CAM_TEX, **CASE_TEX}, [rotate_y90(x) for x in case]))
    for name, parts in (("pushrod", pushrod_running_elements()),
                        ("rocker", rocker_running_elements()),
                        ("intake_valve", valve_running_elements()),
                        ("exhaust_valve", valve_running_elements(exhaust=True))):
        # Authored about x = 0 so the renderer places each one at its own bore
        # position; shifted onto the block before writing, and turned for Z.
        centred = [shift(part, 8.0, 0.0, 0.0) for part in parts]
        write(f"block/{name}_x.json", model(VALVETRAIN_TEX, centred))
        write(f"block/{name}_z.json", model(VALVETRAIN_TEX, [rotate_y90(x) for x in centred]))

    write("block/spark_plug_x.json", model(SPARK_PLUG_TEX, plug))
    write("block/spark_plug_z.json",
          model(SPARK_PLUG_TEX, [rotate_y90(x) for x in plug]))
    write("block/combustion_flash.json",
          model(FLASH_TEX, combustion_flash_elements()))
    write("block/oil_shale.json",
          {"parent": "minecraft:block/cube_all",
           "textures": {"all": NS + "block/oil_shale"}})
    write("block/carburetor.json", model(CARB_TEX, carb))
    write("block/throttle_lever_x.json", model(THROTTLE_TEX, lever))
    write("block/throttle_lever_z.json",
          model(THROTTLE_TEX, [rotate_y90(x) for x in lever]))
    write("block/air_filter_x.json", model(FILTER_TEX, air_filter))
    write("block/air_filter_z.json",
          model(FILTER_TEX, [rotate_y90(x) for x in air_filter]))
    for stage in WEAR_STAGES:
        crank_worn = {"particle": f"crank_journal_{stage}",
                      "steel": f"crank_journal_{stage}", "web": f"crank_web_{stage}"}
        rod_worn = {"particle": f"conrod_{stage}", "rod": f"conrod_{stage}"}
        for axis in ("x", "z"):
            write(f"block/crank_assembly_{axis}_{stage}.json",
                  wear_variant(f"block/crank_assembly_{axis}", crank_worn))
            write(f"block/connecting_rod_{axis}_{stage}.json",
                  wear_variant(f"block/connecting_rod_{axis}", rod_worn))
        write(f"block/piston_head_{stage}.json",
              wear_variant("block/piston_head",
                           {"particle": f"piston_{stage}", "side": f"piston_{stage}",
                            "crown": f"piston_crown_{stage}"}))
    write("block/flywheel_wheel_x.json", model(FLY_TEX, fly))
    write("block/flywheel_wheel_z.json",
          model(FLY_TEX, [transpose(x) for x in fly]))

    rad = radiator_elements()
    fan = radiator_fan_elements()
    write("block/radiator.json", model(RAD_TEX, rad))
    write("block/radiator_fan.json", model(FAN_TEX, fan))

    # The flywheel block itself draws nothing: every part of it turns, so all
    # of its geometry lives in the block entity renderer. Same shape as
    # vanilla's chest model, which is also renderer-only.
    write("block/flywheel.json",
          {"parent": "minecraft:block/block",
           "textures": {"particle": NS + "block/flywheel"}})

    # --- item models -------------------------------------------------------
    # Blocks whose geometry is split between the chunk mesh and a renderer need
    # a combined model in the inventory, or the item shows half a machine.
    # Without its length of oil pan: the pan is what the section contributes to
    # the engine's ONE pan, and hung under the icon it would push the crankcase
    # out of the top of the slot.
    crankshaft_item = model({**CASE_TEX, **CRANK_TEX, "particle": "crankshaft"},
                            [x for x in case if x["to"][1] > 0.0] + crank)
    crankshaft_item["overrides"] = wear_overrides("crankshaft")
    write("item/crankshaft.json", crankshaft_item)
    # Only the crank webs age on the icon: the case's bolts share the journal
    # sprite, and a bearing that ran hot does not blue the bolts outside it.
    for stage in WEAR_STAGES:
        write(f"item/crankshaft_{stage}.json",
              wear_variant("item/crankshaft", {"web": f"crank_web_{stage}"}))
    # The wheel faces along the crank axis, and the Z variant is the one that
    # turns its face towards the camera in the standard block-item pose.
    write("item/flywheel.json", model(FLY_TEX, [transpose(x) for x in fly]))
    write("item/oil_sump.json",
          model(SUMP_TEX, sump + [shift(x, 0, 16, 0) for x in oil_pan_elements(0.5)]))
    write("item/cylinder.json", model(CYL_TEX, cyl))
    # Turned so the icon shows the core's face, which is what says "radiator".
    write("item/radiator.json",
          model({**RAD_TEX, **FAN_TEX, "particle": "radiator_tank"},
                [shift(x, 1.5, 0, 0) for x in rad + fan],
                display=gui_scale(0.62, (30, 315, 0))))
    # The throttle lever is drawn by the block entity renderer in world, so the
    # item has to carry a static copy of it or the icon shows a carburetor with
    # a bare throttle shaft. It is placed at the lever's fully closed angle of
    # 0 degrees - the icon only has to be recognisable, not animated.
    px, py, pz = THROTTLE_PIVOT
    item_lever = [shift(x, px - 8, py - 8, pz - 8) for x in lever]
    write("item/carburetor.json",
          model({**CARB_TEX, **THROTTLE_TEX, "particle": "carburetor"},
                [shift(x, 0, 2.6, 3.4) for x in carb + item_lever],
                display=gui_scale(0.95)))
    # Centred in its slot: the in-world model deliberately sits high and to the
    # intake side of the Carburetor block, which looks lost as an icon.
    #
    # Turned to 20/215 rather than the standard 30/225 and scaled a little
    # harder. The filter is a squat drum whose only distinguishing feature is
    # the mesh band around its side; the shallower pitch shows more of that band
    # and less of the flat lid, which is what separates it at a glance from the
    # other round part in this mod.
    write("item/air_filter.json",
          model(FILTER_TEX, [shift(x, 0, -4.2, 8 - HORN_CZ) for x in air_filter],
                display=gui_scale(1.0, (20, 215, 0))))

    # Small and centred in its slot, so the icon fills the frame the way the
    # other bolt-on parts do. A steeper pitch than the default puts the board's
    # face - the part carrying the redstone and the tube - towards the camera
    # instead of showing it edge-on.
    # The Camshaft, at the standard block-item pose, because the redesign earned
    # it back. The old comb of eight lobe plates had to be turned nearly side-on
    # to show any stagger at all; a shaft with a big toothed wheel on the end of
    # it reads best exactly where every other part in this mod reads best - three
    # quarters on, with the gear's face towards the camera.
    #
    # 1.05 is measured, not chosen: at this pose it puts the part's longest
    # projected span at 26 units, which is what a full block item covers. Bigger
    # and the gear's teeth start being cropped by the slot.
    write("item/camshaft.json",
          model(CAM_TEX, camshaft_elements(), display=long_part_display(1.05)))

    write("item/redstone_control_module.json",
          model(MODULE_TEX, control_module_elements(),
                display=gui_scale(1.2, (40, 225, 0))))

    # Piston Assembly is piston *and* rod, so the item says so. The rod is
    # shortened to fit the icon; the in-world rod keeps its true length.
    item_rod = [
        el((6.0, 8.4, 5.6), (10.0, 11.8, 10.4), "rod"),
        el((6.8, 5.0, 6.4), (9.2, 9.0, 9.6), "rod"),
        el((6.8, 2.5, 6.0), (9.2, 5.5, 10.0), "rod"),
        el((6.5, 1.2, 5.9), (9.5, 3.0, 10.1), "rod"),
        el((6.5, 0.0, 5.9), (9.5, 1.4, 10.1), "steel"),
    ]
    # Turned to 15 degrees of pitch: at the standard 30 the icon is looked down
    # on, the crown fills the slot and the rod hides behind it, so a Piston
    # Assembly and a bare piston would be the same picture. From nearer the side
    # the rod and its little end are visible under the skirt, which is the
    # difference the name is about.
    piston_item = model({**PISTON_TEX, **ROD_TEX, "particle": "piston"},
                        [shift(x, 0, 2.0, 0) for x in piston] + item_rod,
                        display=gui_scale(0.9, (15, 215, 0)))
    piston_item["overrides"] = wear_overrides("piston_assembly")
    write("item/piston_assembly.json", piston_item)
    for stage in WEAR_STAGES:
        write(f"item/piston_assembly_{stage}.json",
              wear_variant("item/piston_assembly",
                           {"particle": f"piston_{stage}", "side": f"piston_{stage}",
                            "crown": f"piston_crown_{stage}", "rod": f"conrod_{stage}"}))

    write("item/oil_shale.json", {"parent": NS + "block/oil_shale"})

    # --- flat icons ---------------------------------------------------------
    # Everything that is a part or a material rather than a machine. See
    # sprite_item. The buckets are here too, so that nothing under models/ is
    # hand-maintained any more.
    for name in ("spark_plug", "crushed_oil_shale", "petroleum_residue",
                 "incomplete_piston_assembly", "incomplete_carburetor"):
        write(f"item/{name}.json", sprite_item(name))
    for fluid in ("gasoline", "engine_oil", "crude_oil"):
        write(f"item/{fluid}_bucket.json", fluid_bucket(fluid))


if __name__ == "__main__":
    main()
