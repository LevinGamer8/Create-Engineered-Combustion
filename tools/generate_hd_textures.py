#!/usr/bin/env python3
"""Generates the realistic engine textures: three built-in resource packs and
the wear stages of the moving parts.

What this writes
================

* ``src/main/resources/resourcepacks/realistic_{64,128,256}/`` - one resource
  pack per resolution. Each holds every engine block texture, the wear stages,
  the flat item icons, and a LabPBR ``_n`` / ``_s`` pair beside every block
  sprite, so a shader pack that reads LabPBR (most Iris/Oculus packs do) gets
  real normals, smoothness and metal reflectance.
* ``assets/engineered_combustion/textures/block/*_{used,worn,critical}.png`` -
  the wear stages at the mod's own 32x32, drawn as an overlay on top of the
  sprite ``generate_engine_textures.py`` wrote, so the default look ages too.

Why a second generator
======================

The 32x32 set is pixel art: every texel is placed. At 256x256 that stops
working - there are 64 times as many texels and none of them can be placed by
hand - so this file draws *materials* instead. Every texture is described as

    albedo + height + smoothness + metal + emission

and the colour sprite is the albedo lit by its own height field (a fixed light
from the upper left, the same direction the 32x32 set fakes with its lit
top/left borders), with cavity occlusion and a specular term for the metals.
The same height field is what goes into the LabPBR normal map, so a shader pack
and the baked look agree about where every bump is.

Resolution independence
=======================

Every layout coordinate is written in the 32x32 set's texel space (0..32 across
the sprite), so a bolt at (5, 5) here is at the same place as the bolt at
(5, 5) in ``t_crankcase`` - which matters, because the models use world-aligned
UVs and the ring land of a piston, for example, has to line up with the
modelled groove at every resolution.

The noise is built once at 256x256 in the frequency domain and *cropped* for
the smaller sizes, so the 64 pack has the same casting blotches as the 256 pack
in the same places, only without the finest grain. Random placements (blowholes,
scratches) come from the seed, never from the resolution.

Deterministic: every random number comes from a seeded ``numpy`` generator, so
re-running reproduces the committed files.

Needs numpy (``pip install numpy``); the 32x32 generator stays stdlib-only.
"""
import json
import math
import os
import pathlib
import struct
import sys
import zlib

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import generate_engine_textures as base  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
RES = ROOT / "src/main/resources"
BASE_TEX = RES / "assets/engineered_combustion/textures"
PACK_ROOT = RES / "resourcepacks"

MASTER = 256           # the noise is synthesised at this size and cropped down
PACKS = {              # pack id -> (block sprite size, item sprite size)
    "realistic_64": (64, 32),
    "realistic_128": (128, 64),
    "realistic_256": (256, 64),
}
PACK_FORMAT = 34       # resource pack format of Minecraft 1.21 / 1.21.1

# Wear stages. Stage 0 is the plain sprite; these three are the overlays. The
# renderer maps WearCondition onto them (see client/WearLook.java), so the
# numbers here are only how strongly each stage is drawn.
WEAR_STAGES = (("used", 0.35), ("worn", 0.68), ("critical", 1.0))

# The textures a wear stage exists for, and which kind of wear each one shows.
# Piston wear ages the piston and rod; bearing wear ages the crankshaft.
# `crank_journal` is the journal sprite under its own name, so the crank's
# journals can score without every bolt in the engine scoring with them.
WEAR_TEXTURES = {
    "piston": "skirt",
    "piston_crown": "crown",
    "conrod": "rod",
    "crank_web": "web",
    "crank_journal": "journal",
}

# LabPBR green channel. 0..229 is linear F0 for dielectrics; 230+ are metals.
IRON, ALUMINIUM, ALBEDO_METAL = 230, 232, 255
DIELECTRIC = 10        # F0 0.04, the usual value for paint, resin, ceramic


# ==========================================================================
# PNG
# ==========================================================================
def write_png(path, rgba):
    """rgba: (h, w, 4) uint8."""
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[y].tobytes() for y in range(h))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def to8(a):
    return np.clip(np.rint(a), 0, 255).astype(np.uint8)


# ==========================================================================
# noise
# ==========================================================================
_SPECTRA = {}


def _spectrum(seed):
    if seed not in _SPECTRA:
        white = np.random.default_rng(seed).standard_normal((MASTER, MASTER))
        _SPECTRA[seed] = np.fft.fftshift(np.fft.fft2(white))
    return _SPECTRA[seed]


_FREQ = np.fft.fftshift(np.fft.fftfreq(MASTER) * MASTER)
_FX, _FY = np.meshgrid(_FREQ, _FREQ)


def field(n, seed, beta=1.8, lo=1.0, hi=None, sx=1.0, sy=1.0):
    """A seamlessly tiling noise field, normalised to unit deviation.

    `beta` is the spectral slope (higher is smoother), `lo`/`hi` band-limit it
    in cycles per sprite, and `sx`/`sy` stretch the frequencies along one axis
    to make it anisotropic - sy > sx gives streaks running along x.
    """
    f = np.hypot(_FX * sx, _FY * sy)
    filt = np.where(f >= lo, np.maximum(f, 1e-6) ** (-beta / 2.0), 0.0)
    if hi is not None:
        filt *= np.exp(-(f / hi) ** 2)
    spec = _spectrum(seed) * filt
    full = np.fft.ifft2(np.fft.ifftshift(spec)).real
    std = full.std() or 1.0
    if n == MASTER:
        return full / std
    c, r = MASTER // 2, n // 2
    crop = spec[c - r:c + r, c - r:c + r]
    out = np.fft.ifft2(np.fft.ifftshift(crop)).real * (n * n) / (MASTER * MASTER)
    return out / std


def line_field(n, seed, along="x", beta=1.2, lo=2.0, hi=None):
    """Noise that varies across one axis only: tool marks, scoring, draft."""
    rng = np.random.default_rng(seed)
    white = rng.standard_normal(MASTER)
    f = np.abs(np.fft.fftfreq(MASTER) * MASTER)
    filt = np.where(f >= lo, np.maximum(f, 1e-6) ** (-beta / 2.0), 0.0)
    if hi is not None:
        filt *= np.exp(-(f / hi) ** 2)
    spec = np.fft.fft(white) * filt
    full = np.fft.ifft(spec).real
    std = full.std() or 1.0
    if n == MASTER:
        line = full / std
    else:
        s = np.fft.fftshift(spec)
        c, r = MASTER // 2, n // 2
        line = np.fft.ifft(np.fft.ifftshift(s[c - r:c + r])).real * n / MASTER / std
    return np.tile(line, (n, 1)) if along == "y" else np.tile(line[:, None], (1, n))


def blur(a, sigma):
    """Gaussian blur with wraparound, sigma in pixels."""
    if sigma <= 0:
        return a
    n = a.shape[0]
    f = np.fft.fftfreq(n)
    fx, fy = np.meshgrid(f, f)
    g = np.exp(-2 * (math.pi * sigma) ** 2 * (fx * fx + fy * fy))
    return np.fft.ifft2(np.fft.fft2(a) * g).real


# ==========================================================================
# the canvas
# ==========================================================================
class Tex:
    """One material, at one resolution, in the 32x32 set's coordinate space."""

    def __init__(self, n, color, smooth=0.3, f0=IRON, porosity=0):
        self.n = n
        self.k = n / 32.0                    # pixels per layout texel
        c = (np.arange(n) + 0.5) / self.k
        self.X, self.Y = np.meshgrid(c, c)
        self.col = np.empty((n, n, 3))
        self.col[:] = color[:3]
        self.h = np.zeros((n, n))            # in layout texels
        self.smooth = np.full((n, n), float(smooth))
        self.f0 = np.full((n, n), float(f0))
        self.por = np.full((n, n), float(porosity))
        self.emit = np.zeros((n, n))
        self.alpha = np.full((n, n), 255.0)
        self.bake_strength = 1.0

    # -- masks ------------------------------------------------------------
    @property
    def aa(self):
        return 1.0 / self.k

    def disc(self, cx, cy, r):
        d = np.hypot(self.X - cx, self.Y - cy)
        return np.clip((r - d) / self.aa + 0.5, 0, 1)

    def ring(self, cx, cy, r0, r1):
        return self.disc(cx, cy, r1) * (1 - self.disc(cx, cy, r0))

    def box(self, x0, y0, x1, y1):
        mx = np.clip(np.minimum(self.X - x0, x1 - self.X) / self.aa + 0.5, 0, 1)
        my = np.clip(np.minimum(self.Y - y0, y1 - self.Y) / self.aa + 0.5, 0, 1)
        return mx * my

    def band(self, y0, y1):
        return self.box(-1, y0, 33, y1)

    def column(self, x0, x1):
        return self.box(x0, -1, x1, 33)

    def hexagon(self, cx, cy, r, turn=0.0):
        dx, dy = self.X - cx, self.Y - cy
        ang = np.arctan2(dy, dx) - turn
        sector = (ang + math.pi / 6) % (math.pi / 3) - math.pi / 6
        dist = np.hypot(dx, dy) * np.cos(sector)
        return np.clip((r * 0.866 - dist) / self.aa + 0.5, 0, 1)

    # -- paint ------------------------------------------------------------
    def paint(self, mask, color, amount=1.0):
        m = (mask * amount)[..., None]
        self.col = self.col * (1 - m) + np.asarray(color[:3], float) * m

    def tint(self, mask, mul):
        m = mask[..., None]
        self.col = self.col * (1 - m + m * np.asarray(mul, float))

    def brighten(self, delta):
        self.col = self.col + np.asarray(delta, float)[..., None]

    def set(self, attr, mask, value):
        cur = getattr(self, attr)
        setattr(self, attr, cur * (1 - mask) + value * mask)

    def noise(self, seed, **kw):
        return field(self.n, seed, **kw)

    def lines(self, seed, **kw):
        return line_field(self.n, seed, **kw)


def scatter(seed, count, x0=0.0, y0=0.0, x1=32.0, y1=32.0):
    """Resolution-independent random points in layout space."""
    rng = np.random.default_rng(seed)
    return [(rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(0, 1))
            for _ in range(count)]


# ==========================================================================
# shared surface treatments
# ==========================================================================
def cast_surface(t, seed, grain=1.0, pits=12, oxide=0.18):
    """Sand-cast iron: mould blotches, sand grain, blowholes, a little oxide in
    the pits and oil-darkened low spots. The 'lightly used' look throughout."""
    blotch = t.noise(seed, beta=2.6, lo=1, hi=10)
    mid = t.noise(seed + 1, beta=1.6, lo=6, hi=40)
    sand = t.noise(seed + 2, beta=0.6, lo=24)
    t.brighten(blotch * 5 * grain + mid * 2.5 * grain + sand * 1.6 * grain)
    t.h += sand * 0.012 * grain + mid * 0.03 * grain
    t.smooth += -0.03 * sand + 0.03 * blotch
    for (x, y, s) in scatter(seed + 3, pits):
        r = 0.15 + 0.22 * s
        m = t.disc(x, y, r)
        t.h -= m * (0.12 + 0.12 * s)
        t.paint(m, (50, 48, 48), 0.35)
    # oxide bloom in the low ground, and dark oil where it collects
    rust = np.clip(t.noise(seed + 4, beta=2.2, lo=2, hi=24) - 1.3, 0, 1)
    t.paint(rust, (112, 78, 52), oxide)
    t.smooth -= rust * 0.15


def machined(t, seed, along="x", depth=0.05, amount=8):
    """Turning or milling marks: fine parallel lines with a soft modulation."""
    marks = t.lines(seed, along=along, beta=0.5, lo=8)
    soft = t.lines(seed + 1, along=along, beta=2.0, lo=1, hi=8)
    t.brighten(marks * amount * 0.7 + soft * amount * 0.5)
    t.h += marks * depth


def bevel(t, width=0.9, height=0.6):
    """The lit top/left, shadowed bottom/right edge every 32x32 sprite has, done
    as a real chamfer so the normals light it rather than paint."""
    e = np.minimum(np.minimum(t.X, 32 - t.X), np.minimum(t.Y, 32 - t.Y))
    t.h -= np.clip(1 - e / width, 0, 1) ** 1.5 * height


def bolt(t, cx, cy, r, color=base.STEEL, hexed=True, turn=0.3):
    """A hex bolt on a washer: real heights, so it casts its own shading."""
    washer = t.disc(cx, cy, r * 1.05)
    t.paint(washer, base.shade(color, -18))
    t.h = np.maximum(t.h, washer * 0.35 + t.h * (1 - washer))
    head = t.hexagon(cx, cy, r * 1.0, turn) if hexed else t.disc(cx, cy, r * 0.85)
    t.paint(head, base.shade(color, -14))
    dome = np.clip(1 - (np.hypot(t.X - cx, t.Y - cy) / (r * 0.9)) ** 2, 0, 1)
    t.h += head * (0.45 + 0.15 * dome)
    t.set("smooth", head, 0.45)
    t.set("f0", washer, IRON)
    # the end of the stud standing proud of the head
    stud = t.disc(cx, cy, r * 0.3)
    t.h += stud * 0.1
    t.paint(stud, base.shade(color, -10))


def hole(t, cx, cy, r, depth=1.4, rim=0.25):
    m = t.disc(cx, cy, r)
    t.h -= m * depth
    t.paint(m, (30, 30, 32), 0.75)
    lip = t.ring(cx, cy, r, r + rim * 2)
    t.h += lip * rim * 0.4


def oil_grime(t, seed, amount=0.5):
    """Old oil, collected in the low ground. Driven by the height field, so it
    lands in the gaps between bolt and boss rather than on top of them."""
    # absolute, not normalised: on a plain casting there is no low ground worth
    # the name, and normalising would turn the sand grain itself into grime
    low = np.clip(blur(t.h, 2.2 * t.k) - t.h, 0, None)
    film = np.clip(t.noise(seed, beta=2.0, lo=2, hi=20) * 0.5 + 0.5, 0, 1)
    m = np.clip(low * 2.5 * amount + film * 0.12 * amount, 0, 1)
    t.paint(m, (34, 28, 22), 0.6)
    t.smooth += m * 0.12        # wet, so a little glossier


# ==========================================================================
# materials - one per sprite in generate_engine_textures.TEXTURES
# ==========================================================================
def m_cast_iron(n, seed=11, color=base.CAST, grain=1.0):
    t = Tex(n, color, smooth=0.28, f0=IRON)
    cast_surface(t, seed, grain)
    bevel(t)
    oil_grime(t, seed + 9, 0.35)
    return t


def m_crankcase(n):
    t = m_cast_iron(n, 23)
    rib = t.band(14, 18)
    prof = np.clip(1 - np.abs(t.Y - 15.6) / 2.2, 0, 1)
    t.h += rib * (0.5 + 0.6 * prof)
    t.brighten(rib * prof * 8)
    for (x, y) in ((5, 5), (26, 5), (5, 26), (26, 26)):
        bolt(t, x, y, 2.1)
    oil_grime(t, 71, 0.45)
    return t


def m_crankcase_deck(n):
    t = Tex(n, base.DECK, smooth=0.62, f0=IRON)
    t.brighten(t.noise(41, beta=2.6, lo=1, hi=8) * 5)
    machined(t, 42, along="x", amount=7)
    # fly-cutter arcs, the giveaway of a milled face
    arcs = np.sin(np.hypot(t.X - 16, t.Y + 40) * 3.1) * 0.5 + 0.5
    t.brighten(arcs * 5 - 2.5)
    for (x, y) in ((4, 4), (27, 4), (4, 27), (27, 27), (15.5, 4), (15.5, 27)):
        hole(t, x, y, 1.6, depth=1.6, rim=0.3)
    # a gasket stain: the faint ring a head gasket leaves on the deck
    stain = t.ring(16, 16, 10.5, 12.5) * np.clip(t.noise(43, beta=2, lo=2, hi=16) + 0.4, 0, 1)
    t.paint(stain, (72, 62, 50), 0.3)
    bevel(t, 0.7, 0.5)
    return t


def m_cylinder(n):
    t = m_cast_iron(n, 31, grain=0.9)
    draft = t.lines(53, along="y", beta=1.6, lo=2, hi=24)
    t.brighten(draft * 5)
    t.h += draft * 0.08
    # heat: a faint straw-brown cast towards the head end
    heat = np.clip(1 - t.Y / 20.0, 0, 1) ** 2 * 0.25
    t.tint(heat, (1.10, 1.0, 0.86))
    return t


def m_cylinder_fin(n):
    t = Tex(n, base.CAST, smooth=0.3, f0=IRON)
    cast_surface(t, 67, grain=0.7, pits=14)
    # a rounded cast fin edge falling away to the root, done as height
    y = t.Y / 32.0
    t.h += (1 - y) ** 0.6 * 2.4 - 1.2
    t.brighten((0.5 - y) * 50)
    # the soot and dust that cakes into the root
    root = np.clip((t.Y - 24) / 8, 0, 1)
    t.paint(root, (36, 34, 32), 0.45)
    return t


def m_cylinder_head(n):
    t = m_cast_iron(n, 83, base.HEAD, grain=1.15)
    t.h -= t.band(24, 26) * 0.6
    t.h += t.band(26, 27) * 0.3
    for (x, y) in ((6, 7), (25, 7), (6, 20), (25, 20)):
        boss = t.disc(x, y, 3.4)
        t.h += boss * 0.55
        t.brighten(boss * 6)
        bolt(t, x, y, 1.6)
    # heat discolouration around the chamber: the head runs hottest
    hot = np.clip(1 - np.hypot(t.X - 16, t.Y - 14) / 13, 0, 1) ** 1.5
    t.tint(hot * 0.35, (1.12, 0.96, 0.84))
    oil_grime(t, 84, 0.4)
    return t


def m_piston(n):
    t = Tex(n, base.ALU, smooth=0.55, f0=ALUMINIUM)
    t.brighten(t.noise(131, beta=2.4, lo=1, hi=10) * 4)
    machined(t, 132, along="y", amount=5, depth=0.03)
    # compression ring: a dark groove with the lit ring face above it
    t.h -= t.band(13, 15) * 0.9
    t.paint(t.band(13, 15), base.shade(base.ALU, -60), 0.8)
    t.h += t.band(12, 13) * 0.15
    # oil control ring with its drain slots
    t.h -= t.band(24, 25) * 0.7
    t.paint(t.band(24, 25), base.shade(base.ALU, -45), 0.7)
    for x in np.arange(1.0, 32.0, 2.5):
        slot = t.box(x, 24.1, x + 1.0, 24.9)
        t.paint(slot, (24, 24, 26))
        t.h -= slot * 0.4
    # wrist pin boss: raised pad, bored pin, circlip groove
    pad = t.disc(16, 19, 4.6)
    t.h += pad * 0.35
    t.paint(t.ring(16, 19, 4.2, 4.8), base.shade(base.ALU, 18), 0.6)
    bore = t.disc(16, 19, 2.6)
    t.h -= bore * 1.0
    t.paint(bore, base.shade(base.ALU, -50))
    t.paint(t.ring(16, 19, 2.6, 3.0), base.shade(base.ALU, -24), 0.8)
    pin = t.disc(16, 19, 1.9)
    t.paint(pin, base.STEEL)
    t.set("smooth", pin, 0.8)
    t.set("f0", pin, IRON)
    t.h += pin * 0.5
    t.h -= t.disc(16, 19, 0.7) * 0.6
    # a light brown varnish: run in, not new
    varnish = np.clip(t.noise(133, beta=2.2, lo=1, hi=14) * 0.5 + 0.3, 0, 1)
    t.tint(varnish * 0.25, (0.95, 0.88, 0.74))
    bevel(t, 0.7, 0.4)
    return t


def m_piston_crown(n):
    t = Tex(n, base.ALU, smooth=0.5, f0=ALUMINIUM)
    r = np.hypot(t.X - 16, t.Y - 16)
    # turned in rings on a lathe
    t.brighten(np.sin(r * 9.0) * 3 + np.sin(r * 2.1) * 4)
    t.h += np.sin(r * 9.0) * 0.02
    # the dish: a shallow bowl in the crown
    dish = np.clip(1 - (r / 9.0) ** 2, 0, 1)
    t.h -= dish * 1.1
    t.paint(t.ring(16, 16, 8.6, 9.4), base.shade(base.ALU, 16), 0.6)
    t.brighten(-dish * 10)
    # no valve reliefs, on purpose: the valves open into the chamber roof and the
    # 32x32 crown has none either. A light carbon haze instead, densest in the
    # dish where the flame front lingers
    haze = np.clip(t.noise(139, beta=1.8, lo=2, hi=40) * 0.3 + dish * 0.5, 0, 1)
    t.paint(haze, (62, 56, 52), 0.25)
    bevel(t, 0.7, 0.4)
    return t


def m_conrod(n):
    t = Tex(n, base.FORGED, smooth=0.42, f0=IRON)
    # the I-beam profile across the sprite, as height: flanges, web, flanges
    x = t.X
    prof = np.where(x < 8, -0.8, np.where(x < 11, -0.3, np.where(x < 21, 0.5, np.where(x < 24, -0.3, -0.8))))
    t.h += blur(prof, 0.6 * t.k)
    t.brighten(blur(prof, 0.6 * t.k) * 26)
    # forging scale and the parting line down the centre
    scale = t.noise(151, beta=1.4, lo=4, hi=60)
    t.brighten(scale * 3)
    t.h += scale * 0.012
    part = t.column(15.7, 16.3)
    t.h += part * 0.12
    t.paint(part, base.shade(base.FORGED, 18), 0.5)
    t.smooth -= np.abs(scale) * 0.05
    oil_grime(t, 152, 0.3)
    return t


def m_crank_web(n):
    t = Tex(n, base.WEB, smooth=0.35, f0=IRON)
    scale = t.noise(163, beta=1.9, lo=2, hi=40)
    t.brighten(scale * 10)
    t.h += scale * 0.08
    for (x, y, s) in scatter(164, 22):
        m = t.disc(x, y, 0.3 + 0.5 * s)
        t.h -= m * 0.3
        t.paint(m, (50, 50, 54), 0.5)
    # the machined balance pad, with its drilled balance holes
    pad = t.disc(16, 16, 10)
    t.h += pad * 0.4
    t.set("smooth", pad, 0.55)
    t.paint(pad, base.shade(base.WEB, 16), 0.7)
    t.brighten(pad * np.sin(np.hypot(t.X - 16, t.Y - 16) * 8) * 3)
    t.paint(t.ring(16, 16, 9.6, 10.4), base.shade(base.WEB, -24), 0.7)
    oilway = t.disc(16, 16, 5)
    t.h -= oilway * 0.5
    t.paint(oilway, base.shade(base.WEB, -14), 0.8)
    hole(t, 16, 16, 1.2, depth=1.2)
    for (x, y) in ((7, 25), (25, 25)):
        hole(t, x, y, 1.1, depth=1.0)
    bevel(t)
    oil_grime(t, 165, 0.4)
    return t


def m_journal(n):
    t = Tex(n, base.STEEL, smooth=0.78, f0=IRON)
    # ground and polished: fine circumferential lines, no visible pattern
    machined(t, 173, along="x", amount=6, depth=0.02)
    t.brighten(t.noise(174, beta=2.4, lo=1, hi=8) * 4)
    # a sheen band running along the round, as a polished shaft has
    sheen = np.exp(-((t.Y % 8) - 3.0) ** 2 / 4.0)
    t.brighten(sheen * 10)
    return t


def m_flywheel(n):
    t = m_cast_iron(n, 191, base.FLY, grain=0.9)
    for y in (6, 15, 24):
        g = t.band(y, y + 1)
        t.h -= g * 0.6
        t.paint(g, base.shade(base.FLY, -18), 0.6)
        t.h += t.band(y + 1, y + 2) * 0.15
    # the rim is turned, so the high ground is brighter and smoother
    t.set("smooth", np.ones_like(t.h), 0.42)
    machined(t, 192, along="x", amount=4, depth=0.02)
    return t


def m_flywheel_face(n):
    t = m_cast_iron(n, 211, base.FLY, grain=0.85)
    r = np.hypot(t.X - 16, t.Y - 16)
    face = t.disc(16, 16, 13)
    t.h += face * 0.3
    t.paint(t.ring(16, 16, 12.6, 13.4), base.shade(base.FLY, -16), 0.7)
    hub = t.disc(16, 16, 8)
    t.set("smooth", hub, 0.55)
    t.brighten(hub * (np.sin(r * 7) * 3 + 4))
    t.h += hub * 0.25
    t.paint(t.ring(16, 16, 7.6, 8.4), base.shade(base.FLY, 16), 0.6)
    boss = t.disc(16, 16, 4)
    t.h += boss * 0.4
    t.brighten(boss * 12)
    t.paint(t.ring(16, 16, 3.6, 4.4), base.shade(base.FLY, -20), 0.7)
    for (x, y) in ((16, 6), (26, 16), (16, 26), (6, 16)):
        bolt(t, x, y, 1.4)
    # timing mark, painted by hand at the factory
    mark = t.box(15.6, 1.2, 16.4, 3.6)
    t.paint(mark, (206, 200, 186), 0.85)
    t.set("f0", mark, DIELECTRIC)
    return t


def m_carburetor(n):
    t = Tex(n, base.CARB, smooth=0.34, f0=ALBEDO_METAL)
    t.brighten(t.noise(229, beta=2.4, lo=1, hi=12) * 8)
    die = t.noise(230, beta=0.9, lo=16)
    t.brighten(die * 4)
    t.h += die * 0.04
    for (x, y, s) in scatter(231, 18):
        m = t.disc(x, y, 0.2 + 0.3 * s)
        t.h -= m * 0.2
    t.h -= t.band(12, 13) * 0.5
    t.h += t.band(13, 14) * 0.2
    for (x, y) in ((7, 24), (25, 24)):
        head = t.disc(x, y, 1.8)
        t.paint(head, base.STEEL)
        t.h += head * (0.5 + 0.2 * np.clip(1 - np.hypot(t.X - x, t.Y - y) / 1.8, 0, 1))
        slot = t.box(x - 1.5, y - 0.2, x + 1.5, y + 0.2) * head
        t.h -= slot * 0.5
        t.paint(slot, (40, 40, 44))
        t.set("smooth", head, 0.6)
    # fuel staining: gasoline dries to a faint yellow-brown varnish
    stain = np.clip(t.noise(232, beta=2.2, lo=2, hi=18) - 0.4, 0, 1) * np.clip(t.Y / 32, 0, 1)
    t.paint(stain, (120, 100, 56), 0.35)
    bevel(t)
    return t


def m_brass(n):
    t = Tex(n, base.BRASS, smooth=0.7, f0=ALBEDO_METAL)
    y = t.Y
    t.brighten(34 - np.clip(np.abs(y - 9.5) / 16.0, 0, 1) * 60)
    machined(t, 239, along="x", amount=6, depth=0.02)
    tarn = np.clip(t.noise(240, beta=2.0, lo=2, hi=30) * 0.6 + 0.1, 0, 1)
    t.paint(tarn, (112, 88, 44), 0.35)
    t.smooth -= tarn * 0.25
    patina = np.clip(t.noise(241, beta=1.4, lo=6, hi=60) - 1.6, 0, 1)
    t.paint(patina, (78, 112, 88), 0.6)
    bevel(t, 0.8, 0.5)
    return t


def m_oil_sump(n):
    t = m_cast_iron(n, 251, grain=1.0)
    t.h += t.band(6, 7) * 0.4
    t.h -= t.band(20, 21) * 0.5
    # the lower pan is wet: weeping oil from the drain and the gasket
    wet = np.clip((t.Y - 20) / 12, 0, 1)
    t.paint(wet, (40, 32, 24), 0.35)
    t.smooth += wet * 0.25
    drips = np.clip(t.lines(252, along="y", beta=1.0, lo=6) - 1.3, 0, 1) * np.clip((t.Y - 21) / 4, 0, 1)
    t.paint(drips, (26, 20, 14), 0.6)
    t.smooth += drips * 0.3
    return t


def _indicator(n, lens, glow, lit):
    t = Tex(n, base.shade(base.CAST, -8), smooth=0.3, f0=IRON)
    cast_surface(t, 263, grain=0.7, pits=10)
    bezel = t.disc(16, 16, 11)
    t.h += bezel * 0.6
    t.paint(bezel, base.shade(base.CAST, 10), 0.8)
    t.set("smooth", bezel, 0.5)
    t.paint(t.ring(16, 16, 10.6, 11.4), base.shade(base.CAST, -26), 0.8)
    # a knurled ring on the bezel, the way a lamp holder is gripped
    r = np.hypot(t.X - 16, t.Y - 16)
    ang = np.arctan2(t.Y - 16, t.X - 16)
    knurl = t.ring(16, 16, 8.8, 10.6) * (np.sin(ang * 48) > 0)
    t.h += knurl * 0.12
    lensm = t.disc(16, 16, 8)
    dome = np.clip(1 - (r / 8.0) ** 2, 0, 1) ** 0.5
    t.paint(lensm, lens)
    t.h += lensm * dome * 0.8
    core = np.clip(1 - r / 5.5, 0, 1)
    t.paint(core, glow, 0.9)
    t.set("smooth", lensm, 0.92)
    t.set("f0", lensm, 14)
    # fresnel facets moulded into the lens
    facets = lensm * (np.sin(r * 4.2) * 0.5 + 0.5)
    t.brighten(facets * 8)
    t.paint(t.disc(13.5, 13.5, 2.0), base.shade(glow, 34), 0.8)
    if lit:
        t.emit = np.clip(lensm * (0.55 + 0.45 * core), 0, 1)
    bevel(t)
    return t


def m_indicator_off(n):
    return _indicator(n, (58, 46, 30), (74, 60, 38), False)


def m_indicator_on(n):
    return _indicator(n, (214, 150, 44), (255, 214, 120), True)


def m_spark_plug_ceramic(n):
    t = Tex(n, base.CERAMIC, smooth=0.86, f0=DIELECTRIC)
    # the ribs, as a rounded height profile across the sprite
    ph = (t.X % 6) / 6.0
    rib = np.cos((ph - 0.42) * 2 * math.pi) * 0.5 + 0.5
    t.h += rib * 0.9
    t.brighten((rib - 0.5) * 34)
    t.brighten(t.noise(269, beta=2.4, lo=1, hi=12) * 4)
    # glaze pooling in the grooves is a touch darker and warmer
    t.paint(1 - rib, (196, 184, 160), 0.25)
    # combustion soot creeping up from the nose end of the insulator
    soot = np.clip((t.Y - 22) / 10, 0, 1) ** 1.4 * np.clip(t.noise(270, beta=1.6, lo=2, hi=30) * 0.4 + 0.8, 0, 1)
    t.paint(soot, (82, 70, 58), 0.45)
    t.smooth -= soot * 0.3
    return t


def m_air_filter(n):
    t = Tex(n, base.FILTER, smooth=0.42, f0=DIELECTRIC)
    orange = t.noise(277, beta=2.6, lo=1, hi=6)
    t.h += orange * 0.06                 # orange-peel of a sprayed finish
    t.brighten(t.noise(278, beta=2.0, lo=2, hi=16) * 6)
    # paint worn through to bare steel where hands and tools went
    chip = np.clip(t.noise(279, beta=1.2, lo=4, hi=80) - 2.0, 0, 1) ** 0.5
    t.paint(chip, (128, 130, 134))
    t.set("f0", chip, IRON)
    t.set("smooth", chip, 0.5)
    t.h -= chip * 0.08
    for y in (3, 26):
        roll = np.clip(1 - np.abs(t.Y - (y + 1.0)) / 1.6, 0, 1)
        t.h += roll * 0.8
        t.brighten(roll * 10)
        t.h -= t.band(y + 2, y + 3) * 0.25
    # road dust settling on the upper surfaces
    dust = np.clip(t.noise(280, beta=1.8, lo=2, hi=40) * 0.4 + 0.2, 0, 1) * np.clip(1 - t.Y / 20, 0, 1)
    t.paint(dust, (118, 108, 92), 0.18)
    bevel(t)
    return t


def m_air_filter_mesh(n):
    t = Tex(n, base.MESH, smooth=0.25, f0=DIELECTRIC, porosity=30)
    pitch = 4.0
    x, y = t.X, t.Y
    # a plain weave: each strand rises and dips as it crosses the others
    wx = np.cos((x % pitch) / pitch * 2 * math.pi) * 0.5 + 0.5
    wy = np.cos((y % pitch) / pitch * 2 * math.pi) * 0.5 + 0.5
    over = np.sin(x / pitch * math.pi) * np.sin(y / pitch * math.pi)
    warp = np.clip(1 - np.abs((x % pitch) - pitch / 2) / (pitch * 0.32), 0, 1)
    weft = np.clip(1 - np.abs((y % pitch) - pitch / 2) / (pitch * 0.32), 0, 1)
    strand = np.maximum(warp * (0.6 + 0.4 * (over > 0)), weft * (0.6 + 0.4 * (over <= 0)))
    t.h += strand * 0.8
    t.brighten(strand * 26 - 18)
    gap = (1 - np.maximum(warp, weft))
    t.paint(gap, (22, 20, 18), 0.85)
    t.h -= gap * 0.6
    del wx, wy
    # oil in the weave - an oil-bath cleaner is wet by design
    t.brighten(t.noise(281, beta=1.8, lo=2, hi=30) * 7)
    t.smooth += strand * 0.15
    band = t.band(-1, 2) + t.band(30, 33)
    t.paint(np.clip(band, 0, 1), base.shade(base.FILTER, 10))
    t.set("f0", np.clip(band, 0, 1), DIELECTRIC)
    return t


def m_control_module(n):
    t = Tex(n, base.MODULE, smooth=0.5, f0=DIELECTRIC)
    t.brighten(t.noise(293, beta=2.2, lo=1, hi=14) * 6)
    flow = t.noise(294, beta=1.2, lo=6, hi=60)
    t.brighten(flow * 3)          # flow lines of moulded resin
    t.h += flow * 0.03
    inlay = t.band(13, 19)
    t.h -= t.band(12, 13) * 0.4
    t.h -= inlay * 0.25
    ramp = np.clip((t.Y - 13) / 6.0, 0, 1)
    red = np.stack([np.full_like(ramp, base.REDSTONE[i]) * (1.08 - 0.3 * ramp) for i in range(3)], -1)
    m = inlay[..., None]
    t.col = t.col * (1 - m) + red * m
    # redstone dust is crystalline: sparkle in the inlay
    sparkle = np.clip(t.noise(295, beta=0.2, lo=20) - 2.2, 0, 1) * inlay
    t.brighten(sparkle * 60)
    t.set("smooth", inlay, 0.7)
    t.emit = inlay * 0.08 + sparkle * 0.4
    t.h -= t.band(19, 20) * 0.3
    for (x, y) in ((6, 6), (26, 6), (6, 26), (26, 26)):
        head = t.disc(x, y, 1.9)
        t.paint(head, base.STEEL)
        t.h += head * 0.4
        t.set("f0", head, IRON)
        t.set("smooth", head, 0.6)
        cross = (t.box(x - 1.3, y - 0.2, x + 1.3, y + 0.2) + t.box(x - 0.2, y - 1.3, x + 0.2, y + 1.3)) * head
        cross = np.clip(cross, 0, 1)
        t.h -= cross * 0.4
        t.paint(cross, (36, 36, 40))
    bevel(t)
    return t


def m_combustion_flash(n):
    t = Tex(n, (255, 246, 214), smooth=0.0, f0=0)
    core = np.array((255, 246, 214), float)
    edge = np.array((255, 138, 32), float)
    d = np.hypot((t.X - 16) / 16, (t.Y - 16) / 16)
    turb = t.noise(301, beta=1.6, lo=2, hi=40) * 0.12
    dd = np.clip(d + turb, 0, 1.2)
    tt = np.clip(dd, 0, 1) ** 0.7
    t.col = core * (1 - tt[..., None]) + edge * tt[..., None]
    t.alpha = np.where(dd >= 1, 0, 255 * np.clip(1 - tt, 0, 1) ** 1.2)
    t.emit = np.clip(1 - tt, 0, 1)
    t.bake_strength = 0.0
    return t


def m_intake_manifold(n):
    """The cool side: clean gravity-die-cast alloy, a parting line, no scale."""
    t = Tex(n, base.INTAKE, smooth=0.5, f0=ALUMINIUM)
    t.brighten(t.noise(281, beta=2.4, lo=1, hi=12) * 6)
    grain = t.noise(282, beta=0.7, lo=20)
    t.brighten(grain * 2.5)
    t.h += grain * 0.015
    # the mould's parting line: a proud flash ridge, filed but never quite gone
    flash = np.clip(1 - np.abs(t.Y - 16.0) / 0.5, 0, 1)
    t.h += flash * 0.35
    t.paint(t.band(15.0, 15.6), base.shade(base.INTAKE, -18), 0.6)
    for (x, y, s) in scatter(283, 9):
        t.h -= t.disc(x, y, 0.15 + 0.2 * s) * 0.15
    # a little fuel varnish, because this is where the mixture goes past
    stain = np.clip(t.noise(284, beta=2.2, lo=2, hi=14) - 1.0, 0, 1)
    t.paint(stain, (122, 106, 74), 0.25)
    bevel(t, 0.8, 0.5)
    return t


def m_intake_port(n):
    """Inside the intake: the same alloy in its own shadow, blue-grey and clean."""
    t = Tex(n, base.PORT_SHADOW, smooth=0.3, f0=ALUMINIUM)
    t.brighten(t.noise(317, beta=2.2, lo=2, hi=20) * 4)
    grain = t.noise(318, beta=0.8, lo=16)
    t.h += grain * 0.02
    t.brighten(grain * 1.5)
    return t


def m_exhaust_manifold(n):
    """The hot side: rough iron that has scaled, rusted and sooted for years."""
    t = Tex(n, base.EXHAUST, smooth=0.16, f0=IRON)
    cast_surface(t, 293, grain=1.35, pits=26, oxide=0.35)
    # scale lifts off in plates, and the rust underneath is what shows
    plates = t.noise(307, beta=1.9, lo=3, hi=36)
    lifted = np.clip((plates - 0.55) * 3.0, 0, 1)
    t.paint(lifted, base.RUST, 0.55)
    t.h -= lifted * 0.18
    t.set("f0", lifted, DIELECTRIC)          # rust is an oxide, not a metal
    bright = np.clip(t.noise(308, beta=1.2, lo=8, hi=70) - 1.5, 0, 1)
    t.paint(bright, base.shade(base.RUST, 26), 0.6)
    soot = np.clip((t.Y - 18) / 14.0, 0, 1) * np.clip(t.noise(309, beta=2, lo=2, hi=20) * 0.3 + 0.7, 0, 1)
    t.paint(soot, base.SOOT, 0.4)
    t.smooth = np.clip(t.smooth - soot * 0.1, 0.03, 1)
    bevel(t, 0.9, 0.5)
    return t


def m_exhaust_steel(n):
    """Studs, collars and the exhaust valve's spring: steel in temper colours."""
    t = Tex(n, (124, 102, 92), smooth=0.55, f0=ALBEDO_METAL)
    wob = t.noise(311, beta=2.4, lo=1, hi=8) * 0.05
    v = np.clip(t.Y / 32.0 + wob, 0, 1)
    straw, bronze, blue = (np.array(c, float) for c in ((146, 136, 118), (124, 102, 92), (92, 100, 122)))
    w = v[..., None]
    t.col = np.where(w < 0.5, straw * (1 - w * 2) + bronze * (w * 2),
                     bronze * (2 - w * 2) + blue * (w * 2 - 1))
    # the coil or thread pitch every part wearing this sprite has
    pitch = np.cos((t.Y % 4.0) / 4.0 * 2 * math.pi - math.pi)
    t.h += pitch * 0.35
    t.brighten(pitch * 8)
    t.brighten(t.noise(312, beta=1.6, lo=4, hi=50) * 3)
    return t


def m_exhaust_soot(n):
    """The inside of the outlet: dry carbon, which reflects almost nothing."""
    t = Tex(n, base.SOOT, smooth=0.05, f0=DIELECTRIC, porosity=50)
    crust = t.noise(313, beta=1.1, lo=6)
    t.h += crust * 0.08
    t.brighten(crust * 2.5 + t.noise(314, beta=2.4, lo=1, hi=8) * 3)
    brown = np.clip(t.noise(315, beta=2.0, lo=2, hi=16) * 0.5, 0, 1)
    t.paint(brown, (48, 34, 26), 0.45)
    return t


def m_oil_pan(n):
    """Pressed steel under a lifetime of drips: dirtiest at flange and floor."""
    t = Tex(n, base.PAN, smooth=0.34, f0=IRON)
    cast_surface(t, 331, grain=0.75, pits=8, oxide=0.12)
    t.h += t.band(-1, 2) * 0.35
    t.paint(t.band(-1, 2), base.shade(base.PAN, 14), 0.7)
    t.h -= t.band(2, 3) * 0.4
    weep = np.clip(t.lines(332, along="y", beta=1.0, lo=5) - 0.9, 0, 1) * np.clip(1 - (t.Y - 3) / 22, 0, 1)
    floor = np.clip((t.Y - 21) / 11.0, 0, 1)
    film = np.clip(weep * 0.8 + floor * 0.6, 0, 1)
    t.paint(film, base.OIL_GRIME, 0.6)
    t.smooth += film * 0.3
    bevel(t, 0.8, 0.45)
    return t


def m_radiator_tank(n):
    """Black radiator paint over pressed brass, chipped where it has been knocked."""
    t = Tex(n, (58, 60, 62), smooth=0.5, f0=DIELECTRIC)
    t.h += np.clip(t.noise(402, beta=2.4, lo=1, hi=8), -1, 1) * 0.12      # dents in the sheet
    t.brighten(t.noise(403, beta=1.8, lo=3, hi=40) * 4)
    seam = t.band(15, 16.2)
    t.h += seam * 0.6
    t.brighten(seam * 12)
    chips = np.clip(t.noise(404, beta=1.1, lo=5, hi=60) - 2.0, 0, 1)
    t.h -= chips * 0.2
    t.paint(chips, base.BRASS, 0.9)
    t.set("f0", np.clip(chips * 2, 0, 1), ALBEDO_METAL)
    dust = np.clip((t.Y - 18) / 14, 0, 1) * np.clip(t.noise(405, beta=2.0, lo=2, hi=24) * 0.4 + 0.5, 0, 1)
    t.paint(dust, (104, 94, 80), 0.25)
    t.smooth -= dust * 0.25
    bevel(t, 0.8, 0.5)
    return t


def m_radiator_core(n):
    """Upright tubes, one every four texels, and the fins between them."""
    t = Tex(n, (46, 47, 50), smooth=0.42, f0=ALBEDO_METAL)
    fins = 0.5 + 0.5 * np.cos(t.Y * np.pi)                 # one every two base texels
    t.h += fins * 0.5
    t.brighten(fins * 30 - 22)
    tube = np.clip(1 - np.abs((t.X % 4.0) - 1.5) / 0.8, 0, 1)
    t.h += tube * 0.9
    t.paint(np.clip(tube * 1.6, 0, 1), (104, 104, 104), 0.8)
    bent = np.clip(t.noise(411, beta=1.4, lo=4, hi=30) - 1.7, 0, 1) * (1 - tube)
    t.brighten(bent * 26)
    dust = np.clip(t.noise(412, beta=2.0, lo=2, hi=20) * 0.4 + 0.2, 0, 1)
    t.paint(dust, (110, 98, 80), 0.18)
    t.smooth -= dust * 0.2
    return t


def m_radiator_hose(n):
    """Ribbed rubber: matt, dark, and slightly perished."""
    t = Tex(n, (38, 37, 38), smooth=0.2, f0=DIELECTRIC)
    rib = 0.5 + 0.5 * np.cos(t.X * np.pi / 2.0)
    t.h += rib * 0.6
    t.brighten(rib * 16 - 8)
    weave = np.sin(t.X * 9) * np.sin(t.Y * 9)
    t.h += weave * 0.05
    t.brighten(weave * 3 + t.noise(421, beta=1.6, lo=3, hi=60) * 3)
    return t


MATERIALS = {
    "cast_iron": m_cast_iron,
    "crankshaft": m_crankcase,
    "crankcase_deck": m_crankcase_deck,
    "cylinder": m_cylinder,
    "cylinder_fin": m_cylinder_fin,
    "cylinder_head": m_cylinder_head,
    "piston": m_piston,
    "piston_crown": m_piston_crown,
    "conrod": m_conrod,
    "crank_web": m_crank_web,
    "journal": m_journal,
    "crank_journal": m_journal,
    "flywheel": m_flywheel,
    "flywheel_face": m_flywheel_face,
    "carburetor": m_carburetor,
    "brass": m_brass,
    "oil_sump": m_oil_sump,
    "radiator_tank": m_radiator_tank,
    "radiator_core": m_radiator_core,
    "radiator_hose": m_radiator_hose,
    "intake_manifold": m_intake_manifold,
    "intake_port": m_intake_port,
    "exhaust_manifold": m_exhaust_manifold,
    "exhaust_steel": m_exhaust_steel,
    "exhaust_soot": m_exhaust_soot,
    "oil_pan": m_oil_pan,
    "indicator_off": m_indicator_off,
    "indicator_on": m_indicator_on,
    "spark_plug_ceramic": m_spark_plug_ceramic,
    "air_filter": m_air_filter,
    "air_filter_mesh": m_air_filter_mesh,
    "control_module": m_control_module,
    "combustion_flash": m_combustion_flash,
}


# ==========================================================================
# wear
# ==========================================================================
def apply_wear(t, kind, s, seed):
    """Age a material by `s` in (0, 1]. Each kind is what that wear really
    looks like on the part, not a generic dirt layer:

    * skirt   - lacquer (the brown varnish hot oil bakes onto a piston),
                vertical scuffing on the thrust faces, blow-by soot below the
                ring land once the rings stop sealing;
    * crown   - carbon, building from a haze to a crust;
    * rod     - oil darkening and sludge in the I-beam's corners;
    * journal - circumferential scoring from grit in the bearing, then the
                straw-to-blue temper colours of a bearing that ran hot;
    * web     - sludge, collecting in the low ground of the forging.
    """
    noise = lambda o, **kw: t.noise(seed + o, **kw)
    if kind == "skirt":
        lac = np.clip(noise(1, beta=2.2, lo=1, hi=14) * 0.4 + 0.35 + 0.4 * s, 0, 1) * s
        t.tint(lac * 0.8, (0.74, 0.58, 0.36))
        t.smooth -= lac * 0.15
        scuff = np.clip(t.lines(seed + 2, along="y", beta=0.4, lo=10) - (1.9 - 1.0 * s), 0, 1)
        scuff *= np.clip(noise(3, beta=2.0, lo=1, hi=8) + 0.6, 0, 1)
        t.h -= scuff * 0.12 * s
        t.brighten(scuff * 26 * s)
        t.smooth -= scuff * 0.2
        if s > 0.5:
            blow = np.clip((t.Y - 15) / 12, 0, 1) * np.clip(noise(4, beta=1.6, lo=2, hi=24) * 0.4 + 0.6, 0, 1)
            t.paint(blow, (30, 26, 22), (s - 0.5) * 1.1)
    elif kind == "crown":
        r = np.hypot(t.X - 16, t.Y - 16)
        base_n = noise(1, beta=2.4, lo=1, hi=20)
        cover = np.clip((base_n * 0.22 + s * 1.15 - 0.3 + 0.15 * (1 - r / 16)) * 2.2, 0, 1)
        # a brown-black haze over everything first, then the deposits on it
        t.paint(np.full_like(t.h, 1.0), (70, 60, 52), 0.55 * s)
        t.paint(cover, (34, 30, 28), 0.5 + 0.45 * s)
        crust = np.clip(noise(2, beta=0.8, lo=10) * 0.5 + 0.5, 0, 1) * cover
        t.h += crust * 0.35 * s
        t.brighten(crust * 8 - 4)
        t.set("smooth", cover, 0.12)
        t.set("f0", cover, DIELECTRIC)
        if s > 0.9:     # ash deposits from burning oil past worn rings
            ash = np.clip(noise(3, beta=1.0, lo=8) - 1.6, 0, 1) * cover
            t.paint(ash, (148, 120, 92), 0.7)
    elif kind == "rod":
        t.tint(np.full_like(t.h, 0.5 * s), (0.72, 0.64, 0.52))
        low = np.clip(blur(t.h, 1.5 * t.k) - t.h, 0, None)
        low /= (low.max() or 1.0)
        sludge = np.clip(low * 3 * s + np.clip(noise(1, beta=1.8, lo=2, hi=24), 0, None) * 0.3 * s, 0, 1)
        t.paint(sludge, (28, 22, 16), 0.75)
        t.h += sludge * 0.1
        t.smooth += (0.2 - sludge * 0.3) * s
    elif kind == "journal":
        score = np.clip(t.lines(seed + 1, along="x", beta=0.3, lo=12) - (1.8 - 1.2 * s), 0, 1)
        deep = np.clip(t.lines(seed + 2, along="x", beta=0.6, lo=6) - (2.4 - 1.0 * s), 0, 1)
        t.tint(np.full_like(t.h, 0.4 * s), (0.86, 0.84, 0.80))    # dulled
        t.h -= score * 0.12 + deep * 0.3
        t.brighten(score * 16 - deep * 46)
        t.brighten(-np.roll(score, 1, 0) * 14)     # each score has a shadowed lip
        t.smooth -= (score * 0.3 + deep * 0.4) + 0.2 * s
        if s > 0.5:
            temper = np.clip(noise(3, beta=2.4, lo=1, hi=10) * 0.5 + 0.5, 0, 1)
            heat = (s - 0.5) * 2.0
            straw = np.array((1.05, 0.95, 0.76))
            blue = np.array((0.78, 0.84, 1.02))
            purple = np.array((0.92, 0.80, 0.90))
            w = temper[..., None]
            mul = np.where(w < 0.5, straw * (1 - w * 2) + purple * (w * 2), purple * (2 - w * 2) + blue * (w * 2 - 1))
            m = (np.clip(temper * 1.2, 0, 1) * heat * 0.8)[..., None]
            t.col = t.col * (1 - m + m * mul)
    elif kind == "web":
        t.tint(np.full_like(t.h, 0.6 * s), (0.70, 0.62, 0.52))
        low = np.clip(blur(t.h, 2.0 * t.k) - t.h, 0, None)
        low /= (low.max() or 1.0)
        f = np.clip(noise(1, beta=1.8, lo=2, hi=20) * 0.5 + 0.5, 0, 1)
        sludge = np.clip(low * 3.5 * s + f * 0.6 * s - 0.1, 0, 1)
        t.paint(sludge, (40, 30, 20), 0.85)
        t.h += sludge * 0.25
        t.smooth += sludge * 0.2     # sludge is wet: it shines
        streak = np.clip(t.lines(seed + 5, along="y", beta=1.2, lo=3) - (1.4 - s * 0.8), 0, 1)
        t.paint(streak * np.clip(t.Y / 32, 0.3, 1), (30, 22, 14), 0.6 * s)
    t.smooth = np.clip(t.smooth, 0, 1)


def wear_seed(name):
    return 9000 + sum(ord(c) * (i + 1) for i, c in enumerate(name))


# ==========================================================================
# baking
# ==========================================================================
LIGHT = np.array((-0.45, -0.62, 0.64))
LIGHT = LIGHT / np.linalg.norm(LIGHT)
HALF = LIGHT + np.array((0.0, 0.0, 1.0))
HALF = HALF / np.linalg.norm(HALF)


def normals(t, scale=1.0):
    step = 2.0 / t.k
    gx = (np.roll(t.h, -1, 1) - np.roll(t.h, 1, 1)) / step
    gy = (np.roll(t.h, -1, 0) - np.roll(t.h, 1, 0)) / step
    nx, ny, nz = -gx * scale, -gy * scale, np.ones_like(t.h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return nx / ln, ny / ln, nz / ln


def occlusion(t):
    cav = t.h - blur(t.h, 1.6 * t.k)
    return np.clip(1.0 + cav * 0.45, 0.45, 1.12)


def bake(t):
    """Lights the albedo by its own height field. Flat ground keeps exactly the
    palette colour, so the look stays the one the 32x32 set established."""
    nx, ny, nz = normals(t)
    diff = (nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]) / LIGHT[2]
    shade = 1.0 + (np.clip(diff, 0, 2) - 1.0) * 0.8
    ao = occlusion(t)
    metal = (t.f0 >= 229.5).astype(float)
    sm = np.clip(t.smooth, 0, 1)
    p = 6 + 90 * sm * sm
    nh = np.clip(nx * HALF[0] + ny * HALF[1] + nz * HALF[2], 0, 1)
    spec = nh ** p - HALF[2] ** p          # only the variation, flat stays flat
    gain = (0.25 + 0.75 * metal) * sm * sm * 0.35
    s = t.bake_strength
    lit = t.col * (1 + (shade * ao - 1) * s)[..., None]
    lit += (spec * gain * 255 * s)[..., None] * np.where(metal[..., None] > 0, t.col / 200.0, 1.0)
    return lit


def color_png(t):
    rgba = np.empty((t.n, t.n, 4))
    rgba[..., :3] = bake(t)
    rgba[..., 3] = t.alpha
    return to8(rgba)


def normal_png(t):
    """LabPBR _n: DirectX-style normal XY in RG (green is +y *down* the sprite,
    which is the direction our row index already runs), AO in B, height in A
    with 1 as the deepest point and 255 as the surface."""
    nx, ny, nz = normals(t)
    rgba = np.empty((t.n, t.n, 4))
    rgba[..., 0] = (nx * 0.5 + 0.5) * 255
    rgba[..., 1] = (ny * 0.5 + 0.5) * 255
    rgba[..., 2] = np.clip(occlusion(t), 0, 1) * 255
    h = t.h - t.h.max()
    depth = np.clip(-h / 4.0, 0, 1)        # 4 layout texels = 1/8 block deep
    rgba[..., 3] = 255 - depth * 254
    return to8(rgba)


def specular_png(t):
    """LabPBR _s: perceptual smoothness, F0 / metal id, porosity, emission
    (0 = none, never 255)."""
    rgba = np.empty((t.n, t.n, 4))
    rgba[..., 0] = np.clip(t.smooth, 0, 1) * 255
    rgba[..., 1] = t.f0
    rgba[..., 2] = np.where(t.f0 >= 229.5, 0, np.clip(t.por, 0, 64))
    rgba[..., 3] = np.clip(t.emit, 0, 1) * 254
    out = to8(rgba)
    out[..., 3] = np.where(t.alpha < 1, 0, out[..., 3])
    return out


# ==========================================================================
# item icons
# ==========================================================================
# Flat inventory sprites, rendered rather than drawn: each icon is a little
# scene - a lathe profile, a heap of chips, a lump - shaded by the same light
# as the blocks. Coordinates are in the 16x16 icon's texel space.
class Icon:
    def __init__(self, n):
        self.n = n
        self.k = n / 16.0
        c = (np.arange(n) + 0.5) / self.k
        self.X, self.Y = np.meshgrid(c, c)
        self.rgba = np.zeros((n, n, 4))
        self.z = np.full((n, n), -1e9)

    def put(self, mask, color, z):
        """Composite colour where `mask` covers and `z` is nearer."""
        m = np.clip(mask, 0, 1) * (z > self.z)
        self.z = np.where(m > 0.5, z, self.z)
        mm = m[..., None]
        self.rgba[..., :3] = self.rgba[..., :3] * (1 - mm) + color * mm
        self.rgba[..., 3] = np.maximum(self.rgba[..., 3], m * 255)


def _light(nx, ny, nz, smooth, metal):
    diff = np.clip(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2], 0, 1)
    nh = np.clip(nx * HALF[0] + ny * HALF[1] + nz * HALF[2], 0, 1)
    spec = nh ** (6 + 90 * smooth * smooth) * smooth * (0.5 + 0.5 * metal)
    return 0.42 + 0.78 * diff, spec


def lathe(ic, cx, segments):
    """A turned part seen side on. segments: (y0, y1, radius(fn of v in 0..1),
    colour, smoothness, metal, groove fn or None)."""
    for (y0, y1, rad, color, sm, metal, groove) in segments:
        v = np.clip((ic.Y - y0) / max(y1 - y0, 1e-6), 0, 1)
        r = rad(v)
        inside = np.clip((r - np.abs(ic.X - cx)) * ic.k + 0.5, 0, 1) * \
            ((ic.Y >= y0) & (ic.Y < y1))
        u = np.clip((ic.X - cx) / np.maximum(r, 1e-3), -1, 1)
        nx, nz = u, np.sqrt(1 - u * u)
        ny = np.zeros_like(u)
        if groove is not None:
            ny = groove(ic.Y)
            ln = np.sqrt(nx * nx + ny * ny + nz * nz)
            nx, ny, nz = nx / ln, ny / ln, nz / ln
        d, s = _light(nx, ny, nz, sm, metal)
        col = np.asarray(color[:3], float) * d[..., None] + (s * 255 * (0.6 + 0.4 * metal))[..., None] * (
            np.asarray(color[:3], float) / 220.0 if metal else 1.0)
        ic.put(inside, col, nz)


def i_spark_plug(n):
    ic = Icon(n)
    steel = (150, 156, 165)
    rib = lambda y: np.sin((y - 4.0) * math.pi) * 0.35
    thread = lambda y: np.sin(y * 2 * math.pi * 2.0) * 0.45
    const = lambda r: (lambda v: np.full_like(v, r))
    lathe(ic, 8.0, [
        (0.8, 1.6, lambda v: 1.0 + 0.6 * np.sin(v * math.pi), base.shade(base.BRASS, 18), 0.7, 1, None),
        (1.6, 3.2, const(2.0), base.BRASS, 0.7, 1, lambda y: np.sin((y - 1.6) * math.pi * 1.2) * 0.3),
        (3.2, 4.0, const(1.5), base.shade(base.BRASS, -30), 0.5, 1, None),
        (4.0, 10.0, lambda v: 3.0 + 0.9 * np.maximum(0, np.sin(v * math.pi * 6)), base.CERAMIC, 0.85, 0, rib),
        (10.0, 12.0, const(4.9), base.shade(steel, 10), 0.65, 1, None),
        (12.0, 14.0, const(2.9), steel, 0.5, 1, thread),
        (14.0, 14.6, const(1.0), base.shade(base.CERAMIC, -40), 0.4, 0, None),
        (14.0, 15.6, const(0.45), (170, 172, 176), 0.6, 1, None),
    ])
    # the ground electrode: a bent strap from the shell lip over the centre
    strap = ((np.abs(ic.X - 5.6) < 0.45) & (ic.Y > 13.8) & (ic.Y < 15.8)) | \
            ((np.abs(ic.Y - 15.5) < 0.35) & (ic.X > 5.2) & (ic.X < 8.6))
    ic.put(strap.astype(float), np.array((118, 112, 104), float), np.full((n, n), 2.0))
    # hex flats: the spanner hex has visible flat faces, not a round
    hexband = (ic.Y >= 10) & (ic.Y < 12) & (ic.rgba[..., 3] > 0)
    flat = np.abs(ic.X - 8.0) > 2.6
    ic.rgba[..., :3] *= np.where((hexband & flat)[..., None], 0.78, 1.0)
    return to8(ic.rgba)


def _blob_shade(ic, h, mask, color, smooth, wet=0.0):
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * ic.k / 2
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * ic.k / 2
    nx, ny, nz = -gx, -gy, np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    d, s = _light(nx / ln, ny / ln, nz / ln, smooth, 0)
    col = color * d[..., None] + (s * 255 * (0.3 + wet))[..., None]
    ic.put(mask, col, h)


def i_crushed_oil_shale(n):
    ic = Icon(n)
    rng = np.random.default_rng(881)
    h = np.zeros((n, n))
    col = np.zeros((n, n, 3))
    chips = []
    for _ in range(70):
        y = rng.uniform(5, 13.2)
        spread = 1.5 + (y - 4) * 0.62
        chips.append((y, rng.uniform(8 - spread, 8 + spread), rng.uniform(0.6, 1.3),
                      rng.uniform() < 0.55, rng.uniform(-10, 10)))
    # back to front: a chip lower in the heap is nearer the eye
    for (y, x, r, dark, jitter) in sorted(chips):
        d = np.hypot((ic.X - x) / r, (ic.Y - y) / (r * 0.8))
        bump = np.clip(1 - d, 0, 1) ** 0.7 * r
        tone = np.asarray((base.SHALE_DARK if dark else base.SHALE_MID)[:3], float) + jitter
        cover = bump > 0
        col = np.where(cover[..., None], tone, col)
        h = np.where(cover, bump + y * 0.05, h)
    mask = np.clip((h > 0) * 1.0, 0, 1)
    _blob_shade(ic, h, mask, col, 0.35, wet=0.6)
    return to8(ic.rgba)


def i_petroleum_residue(n):
    ic = Icon(n)
    d = np.hypot((ic.X - 8) / 5.6, (ic.Y - 8.2) / 4.6)
    wob = 0.08 * np.sin(np.arctan2(ic.Y - 8, ic.X - 8) * 5 + 1.3)
    shape = np.clip(1 - (d + wob), 0, 1)
    h = shape ** 0.55 * 3.0 + shape * np.sin(ic.X * 1.7) * 0.12
    mask = np.clip(shape * ic.k * 4, 0, 1)
    col = np.empty((n, n, 3))
    col[:] = base.TAR[:3]
    _blob_shade(ic, h, mask, col, 0.92, wet=1.2)
    return to8(ic.rgba)


def _i_incomplete(n, color, metal, smooth, marks):
    ic = Icon(n)
    body = np.clip(np.minimum(np.minimum(ic.X - 3, 13 - ic.X), np.minimum(ic.Y - 4, 12 - ic.Y)) * ic.k + 0.5, 0, 1)
    # the bite out of the blank that says the part is not finished
    bite = np.clip((np.hypot(ic.X - 13, ic.Y - 4) - 1.8) * ic.k + 0.5, 0, 1) * \
        np.clip((np.hypot(ic.X - 3, ic.Y - 12) - 1.8) * ic.k + 0.5, 0, 1)
    mask = body * bite
    edge = np.clip(np.minimum(np.minimum(ic.X - 3, 13 - ic.X), np.minimum(ic.Y - 4, 12 - ic.Y)), 0, 1.2) / 1.2
    h = edge ** 0.5 * 0.8
    for (y, x0, x1) in marks:
        cut = ((np.abs(ic.Y - (y + 0.5)) < 0.32) & (ic.X > x0) & (ic.X < x1 + 1)).astype(float)
        h -= cut * 0.6
    h += field(MASTER, 1471, beta=0.8, lo=8)[:n, :n] * 0.03
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * ic.k / 2
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * ic.k / 2
    ln = np.sqrt(gx * gx + gy * gy + 1)
    d, s = _light(-gx / ln, -gy / ln, 1 / ln, smooth, metal)
    c = np.asarray(color[:3], float)
    col = c * d[..., None] + (s * 255)[..., None] * (c / 220.0 if metal else 1.0)
    ic.put(mask, col, h)
    return to8(ic.rgba)


def i_incomplete_piston_assembly(n):
    return _i_incomplete(n, base.ALU, 1, 0.55, [(6, 5, 10), (8, 5, 10), (9, 7, 8), (10, 7, 8)])


def i_incomplete_carburetor(n):
    return _i_incomplete(n, base.BRASS, 1, 0.6, [(5, 6, 9), (7, 4, 11), (9, 6, 9)])


ICONS = {
    "spark_plug": i_spark_plug,
    "crushed_oil_shale": i_crushed_oil_shale,
    "petroleum_residue": i_petroleum_residue,
    "incomplete_piston_assembly": i_incomplete_piston_assembly,
    "incomplete_carburetor": i_incomplete_carburetor,
}


# ==========================================================================
# the 32x32 wear stages, drawn over the existing pixel art
# ==========================================================================
BASE_SOURCES = {
    "piston": base.t_piston,
    "piston_crown": base.t_piston_crown,
    "conrod": base.t_conrod,
    "crank_web": base.t_crank_web,
    "crank_journal": base.t_journal,
}


def tex_from_pixels(pixels, smooth, f0):
    a = np.asarray(pixels, float)
    t = Tex(a.shape[0], (0, 0, 0), smooth=smooth, f0=f0)
    t.col = a[..., :3].copy()
    t.alpha = a[..., 3].copy()
    return t


def write_base_wear():
    smooth = {"piston": 0.55, "piston_crown": 0.5, "conrod": 0.42, "crank_web": 0.35, "crank_journal": 0.78}
    for name, fn in BASE_SOURCES.items():
        for stage, s in WEAR_STAGES:
            t = tex_from_pixels(fn(), smooth[name], ALUMINIUM if "piston" in name else IRON)
            apply_wear(t, WEAR_TEXTURES[name], s, wear_seed(name))
            # the pixel art carries its own shading; only the wear's own
            # relief is lit, and only gently, so it stays pixel art
            t.bake_strength = 0.6
            path = BASE_TEX / "block" / f"{name}_{stage}.png"
            write_png(path, color_png(t))
            print("wrote", path.relative_to(ROOT))


# ==========================================================================
# packs
# ==========================================================================
def pack_meta(pack_id, size):
    return {"pack": {
        "pack_format": PACK_FORMAT,
        "description": f"Engineered Combustion: realistic engine, {size}x{size}"
                       " (LabPBR normals and specular included)",
    }}


def pack_icon(size=128):
    t = m_flywheel_face(size)
    return color_png(t)


# --------------------------------------------------------------------------
# calibration against the 32x32 set
# --------------------------------------------------------------------------
# Lighting, grime and occlusion all pull a material's overall value around, and
# a pack whose engine is a shade darker than the default one looks like a
# different engine rather than a sharper one. So every pack sprite is scaled so
# its clean version has exactly the mean colour of the 32x32 sprite it
# replaces; the wear stages take the same factor as their clean sprite, which
# keeps their darkening real.
BASE_FN = {name[len("block/"):]: fn for name, fn in base.TEXTURES.items()
           if name.startswith("block/")}
BASE_FN["crank_journal"] = base.t_journal
_GAIN = {}


def gain(name, size):
    if (name, size) not in _GAIN:
        if name not in BASE_FN or name == "combustion_flash":
            _GAIN[(name, size)] = np.ones(3)
        else:
            ref = np.asarray(BASE_FN[name](), float)[..., :3].reshape(-1, 3).mean(0)
            mine = bake(MATERIALS[name](size)).reshape(-1, 3).mean(0)
            _GAIN[(name, size)] = np.clip(ref / np.maximum(mine, 1), 0.6, 1.6)
    return _GAIN[(name, size)]


def write_material(out, name, t, ref=None):
    t.col = t.col * gain(ref or name, t.n)
    write_png(out / f"{name}.png", color_png(t))
    if t.bake_strength > 0 or name == "combustion_flash":
        write_png(out / f"{name}_n.png", normal_png(t))
        write_png(out / f"{name}_s.png", specular_png(t))


def write_pack(pack_id, size, item_size):
    root = PACK_ROOT / pack_id
    tex = root / "assets/engineered_combustion/textures"
    for name, fn in MATERIALS.items():
        write_material(tex / "block", name, fn(size))
        if name in WEAR_TEXTURES:
            for stage, s in WEAR_STAGES:
                t = fn(size)
                apply_wear(t, WEAR_TEXTURES[name], s, wear_seed(name))
                write_material(tex / "block", f"{name}_{stage}", t, ref=name)
    for name, fn in ICONS.items():
        write_png(tex / "item" / f"{name}.png", fn(item_size))
    with open(root / "pack.mcmeta", "w") as f:
        json.dump(pack_meta(pack_id, size), f, indent=2)
        f.write("\n")
    write_png(root / "pack.png", pack_icon())
    print("wrote pack", pack_id)


def main(argv):
    only = set(argv[1:])
    if not only or "base" in only:
        write_base_wear()
    for pack_id, (size, item_size) in PACKS.items():
        if not only or pack_id in only:
            write_pack(pack_id, size, item_size)


if __name__ == "__main__":
    main(sys.argv)
