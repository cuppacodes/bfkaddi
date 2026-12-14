"""Procedural textures for the BF Kaddi (numpy only). Arrays are HxWx4 float 0..1, row 0 = TOP of the image.

The lights atlas layout (UV, v=0 bottom) is shared by the model builder and the exporter.
"""
import numpy as np

ATLAS_SIZE = 1024
# name -> (u0, v0, u1, v1)
ATLAS = {
    "head": (0.0, 0.75, 0.5, 1.0),
    "amber": (0.5, 0.75, 0.75, 1.0),
    "red": (0.75, 0.75, 1.0, 1.0),
    "clear": (0.5, 0.5, 0.75, 0.75),
    "fog": (0.75, 0.5, 1.0, 0.75),
    "white": (0.0, 0.5, 0.25, 0.75),
    "redplain": (0.25, 0.5, 0.5, 0.75),
    "refl": (0.0, 0.25, 0.5, 0.5),
    "speedo": (0.5, 0.25, 0.75, 0.5),
    "gauges": (0.75, 0.25, 1.0, 0.5),
    "clock": (0.0, 0.0, 0.25, 0.25),
    "tacho": (0.75, 0.0, 1.0, 0.25),
}


def atlas_uv(region, u, v):
    u0, v0, u1, v1 = ATLAS[region]
    pad = 0.004
    return (u0 + pad + (u1 - u0 - 2 * pad) * u, v0 + pad + (v1 - v0 - 2 * pad) * v)


def _grid(w, h):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    return (x + 0.5) / w, 1.0 - (y + 0.5) / h  # u, v (v up)


def _reflector(u, v, cx, cy, r, aspect):
    d = np.sqrt(((u - cx) * aspect) ** 2 + (v - cy) ** 2) / r
    inside = d < 1.0
    # parabolic reflector: bright rings, darker towards rim, dark bulb hole in the centre
    ring = 0.55 + 0.35 * np.cos(d * 18.0) * (1 - d) + 0.25 * (1 - d)
    bulb = np.exp(-(d / 0.18) ** 2)
    val = np.clip(ring - 0.55 * bulb, 0, 1)
    return inside, val, d


def headlight(w=256, h=128):
    """single-lens H4 style: chrome reflector, horizontal flutes, small bulb shield."""
    u, v = _grid(w, h)
    base = 0.68 + 0.16 * v
    # big soft parabolic reflector
    d = np.sqrt(((u - 0.47) * 1.9) ** 2 + (v - 0.5) ** 2) / 0.62
    refl = np.clip(1 - d, 0, 1)
    base = base + 0.22 * refl + 0.05 * np.cos(d * 22) * refl
    # bulb shield
    db = np.sqrt(((u - 0.47) * 1.9) ** 2 + (v - 0.5) ** 2)
    base = np.where(db < 0.09, 0.30 + 0.4 * (db / 0.09), base)
    base = np.where((db > 0.09) & (db < 0.11), 0.95, base)
    # lens flutes
    base = base + 0.045 * np.cos(v * np.pi * 2 * 26) + 0.03 * np.cos(u * np.pi * 2 * 48)
    # darker lower band and frame
    base = np.where(v < 0.12, base * 0.55, base)
    edge = np.minimum(np.minimum(u, 1 - u) * 2, np.minimum(v, 1 - v)) < 0.035
    lens = np.clip(np.where(edge, 0.22, base), 0, 1)
    rgb = np.stack([lens * 0.96, lens * 0.98, lens * 1.0], -1)
    return np.concatenate([rgb, np.ones((h, w, 1), np.float32)], -1)


def ribbed(color, w=128, h=128, rib=22, depth=0.25, cells=False):
    u, v = _grid(w, h)
    c = np.array(color, np.float32)
    shade = 1.0 - depth * (0.5 + 0.5 * np.cos(v * np.pi * 2 * rib))
    if cells:  # faint vertical prisms across the flutes, as moulded lamp optics have
        shade *= 1.0 - 0.10 * (0.5 + 0.5 * np.cos(u * np.pi * 2 * 12))
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v)) < 0.03
    shade = np.where(edge, shade * 0.55, shade)
    rgb = c[None, None, :] * shade[..., None]
    return np.concatenate([np.clip(rgb, 0, 1), np.ones((h, w, 1), np.float32)], -1)


def fog(w=128, h=128):
    u, v = _grid(w, h)
    ins, val, d = _reflector(u, v, 0.5, 0.5, 0.48, 1.0)
    img = np.where(ins, val, 0.12)
    rgb = np.stack([img, img, img * 1.02], -1)
    return np.concatenate([np.clip(rgb, 0, 1), np.ones((h, w, 1), np.float32)], -1)


def reflector(w=256, h=128):
    """chrome parabolic reflector seen face-on: bright facets in concentric rings, darker towards the rim."""
    u, v = _grid(w, h)
    d = np.sqrt(((u - 0.5) * 2.0) ** 2 + ((v - 0.5) * 2.0) ** 2)
    ang = np.arctan2(v - 0.5, u - 0.5)
    facets = 0.08 * np.cos(ang * 24) * np.clip(d, 0, 1)
    rings = 0.10 * np.cos(d * 30)
    val = np.clip(0.92 - 0.30 * d + facets + rings, 0.25, 1.0)
    rgb = np.stack([val * 0.97, val * 0.98, val], -1)
    return np.concatenate([rgb, np.ones((h, w, 1), np.float32)], -1)


def plain(color, w=128, h=128):
    a = np.ones((h, w, 4), np.float32)
    a[..., :3] = color
    return a


def lights_atlas():
    S = ATLAS_SIZE
    out = np.zeros((S, S, 4), np.float32)
    out[..., 3] = 1
    tiles = {
        "head": headlight(256, 128),
        "amber": ribbed((1.0, 0.50, 0.03), cells=True),
        "red": ribbed((0.80, 0.04, 0.03), cells=True),
        "clear": ribbed((0.88, 0.89, 0.90), depth=0.18, cells=True),
        "fog": fog(),
        "white": plain((1, 1, 1)),
        "redplain": ribbed((0.65, 0.03, 0.03), rib=40, depth=0.1),
        "refl": reflector(),
        # lamp_disc maps u along -x for a disc facing the driver (-y), so draw the faces mirrored
        "speedo": gauge("speedo")[:, ::-1],
        "gauges": gauge("gauges")[:, ::-1],
        "clock": gauge("clock")[:, ::-1],
        "tacho": gauge("tacho")[:, ::-1],
    }
    for name, tile in tiles.items():
        u0, v0, u1, v1 = ATLAS[name]
        x0, x1 = int(u0 * S), int(u1 * S)
        y0, y1 = int((1 - v1) * S), int((1 - v0) * S)
        th, tw = y1 - y0, x1 - x0
        ys = (np.arange(th) * tile.shape[0] / th).astype(int)
        xs = (np.arange(tw) * tile.shape[1] / tw).astype(int)
        out[y0:y1, x0:x1] = tile[ys][:, xs]
    return out


SOLIDS = {
    "kaddi_trim": (0.035, 0.035, 0.037),      # textured black plastic
    "kaddi_rubber": (0.012, 0.012, 0.012),
    "kaddi_interior": (0.075, 0.075, 0.08),
    "kaddi_seat": (0.13, 0.13, 0.14),
    "kaddi_chrome": (0.80, 0.81, 0.83),
    "kaddi_steel": (0.55, 0.56, 0.57),
    "kaddi_hubcap": (0.86, 0.87, 0.88),
    "kaddi_grey": (0.30, 0.30, 0.31),         # fog lamp housings, tow cover
    "kaddi_alu": (0.40, 0.40, 0.41),          # cast aluminium: head, gearbox, manifolds
    "kaddi_white": (0.62, 0.60, 0.55),        # translucent reservoir plastic
    "kaddi_red": (0.45, 0.03, 0.03),
    "kaddi_yellow": (0.80, 0.58, 0.04),       # dipstick / oil cap handles
    "kaddi_amber": (0.85, 0.36, 0.02),        # beacon domes (mod)
    "kaddi_ply": (0.16, 0.10, 0.06),          # dark brown phenolic-faced load floor
    "kaddi_lining": (0.16, 0.16, 0.17),       # cargo side lining hardboard
    "kaddi_headliner": (0.40, 0.40, 0.38),    # grey cloth roof lining
    "kaddi_exhaust": (0.13, 0.115, 0.10),     # sooty aluminised exhaust run
    "kaddi_pgrey": (0.42, 0.43, 0.44),        # light grey moulded plastic: cab partition
}


# per-material specular maps for the vehicle_mesh copies: R = intensity, G = glossiness, B = fresnel
SPECS = {
    "kaddi_trim": (0.22, 0.45, 0.50),
    "kaddi_rubber": (0.06, 0.15, 0.30),
    "kaddi_interior": (0.10, 0.30, 0.40),
    "kaddi_seat": (0.03, 0.08, 0.20),
    "kaddi_chrome": (1.00, 1.00, 0.90),
    "kaddi_steel": (0.70, 0.75, 0.70),
    "kaddi_hubcap": (0.60, 0.70, 0.60),
    "kaddi_grey": (0.25, 0.45, 0.50),
    "kaddi_alu": (0.45, 0.35, 0.60),
    "kaddi_white": (0.20, 0.40, 0.40),
    "kaddi_red": (0.25, 0.45, 0.50),
    "kaddi_yellow": (0.25, 0.45, 0.50),
    "kaddi_amber": (0.45, 0.70, 0.40),
    "kaddi_ply": (0.06, 0.15, 0.20),
    "kaddi_lining": (0.05, 0.12, 0.20),
    "kaddi_headliner": (0.03, 0.08, 0.20),
    "kaddi_exhaust": (0.30, 0.30, 0.50),
    "kaddi_pgrey": (0.12, 0.35, 0.40),
}


def solid(name):
    return plain(SOLIDS[name], 16, 16)


def spec(name):
    return plain(SPECS[name], 16, 16)


def flat_normal():
    return plain((0.5, 0.5, 1.0), 16, 16)


def to_blender_pixels(arr):
    """flip to bottom-up for bpy image.pixels"""
    return arr[::-1].astype(np.float32).ravel()


def _565(c):
    """float RGB 0..1 -> (packed uint16, decoded float RGB)."""
    q = np.stack([np.round(c[..., 0] * 31), np.round(c[..., 1] * 63), np.round(c[..., 2] * 31)], -1).clip(0, [31, 63, 31])
    q = q.astype(np.uint32)
    return (q[..., 0] << 11 | q[..., 1] << 5 | q[..., 2]).astype(np.uint16), q / np.array([31, 63, 31], np.float32)


def bc1_encode(rgb):
    """BC1/DXT1 blocks of an HxWx3 float image (H, W multiples of 4), row 0 = top. Endpoints from each block's
    principal axis (normal maps vary on two axes, so a bbox diagonal picks the wrong line)."""
    h, w = rgb.shape[:2]
    b = rgb.reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3).astype(np.float32)
    mean = b.mean(1, keepdims=True)
    d = b - mean
    cov = np.einsum("npi,npj->nij", d, d)
    ax = np.ones((len(b), 3), np.float32)
    for _ in range(6):
        ax = np.einsum("nij,nj->ni", cov, ax)
        ax /= np.linalg.norm(ax, axis=1, keepdims=True) + 1e-12
    t = np.einsum("npi,ni->np", d, ax)
    e0 = (mean[:, 0] + ax * t.max(1, keepdims=True)).clip(0, 1)
    e1 = (mean[:, 0] + ax * t.min(1, keepdims=True)).clip(0, 1)
    for _ in range(2):  # least-squares refit of the endpoints to the chosen palette weights
        pal = np.stack([e0, e1, (2 * e0 + e1) / 3, (e0 + 2 * e1) / 3], 1)
        idx = np.argmin(((b[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1), -1)
        a = np.array([1, 0, 2 / 3, 1 / 3], np.float32)[idx]  # weight of e0 per pixel
        aa, ab, bb = (a * a).sum(1), (a * (1 - a)).sum(1), ((1 - a) ** 2).sum(1)
        ax_, bx_ = np.einsum("np,npc->nc", a, b), np.einsum("np,npc->nc", 1 - a, b)
        det = aa * bb - ab * ab
        ok = np.abs(det) > 1e-6
        dd = np.where(ok, det, 1.0)[:, None]
        e0 = np.where(ok[:, None], (bb[:, None] * ax_ - ab[:, None] * bx_) / dd, e0).clip(0, 1)
        e1 = np.where(ok[:, None], (aa[:, None] * bx_ - ab[:, None] * ax_) / dd, e1).clip(0, 1)
    c0, f0 = _565(e0)
    c1, f1 = _565(e1)
    swap = c0 < c1  # 4-colour mode needs c0 > c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    f0, f1 = np.where(swap[:, None], f1, f0), np.where(swap[:, None], f0, f1)
    pal = np.stack([f0, f1, (2 * f0 + f1) / 3, (f0 + 2 * f1) / 3], 1)  # (n, 4, 3)
    idx = np.argmin(((b[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1), -1).astype(np.uint32)
    idx[c0 == c1] = 0  # flat block: 3-colour mode, index 0 is c0
    bits = (idx << (2 * np.arange(16, dtype=np.uint32))).sum(1, dtype=np.uint64).astype(np.uint32)
    out = np.zeros(len(b), dtype=[("c0", "<u2"), ("c1", "<u2"), ("i", "<u4")])
    out["c0"], out["c1"], out["i"] = c0, c1, bits
    return out.tobytes()


def bc1_decode(data, h, w):
    """inverse of bc1_encode (4-colour blocks only), for the round-trip check."""
    blk = np.frombuffer(data, dtype=[("c0", "<u2"), ("c1", "<u2"), ("i", "<u4")])
    unpack = lambda c: np.stack([(c >> 11) & 31, (c >> 5) & 63, c & 31], -1) / np.array([31, 63, 31], np.float32)
    f0, f1 = unpack(blk["c0"].astype(np.uint32)), unpack(blk["c1"].astype(np.uint32))
    pal = np.stack([f0, f1, (2 * f0 + f1) / 3, (f0 + 2 * f1) / 3], 1)
    idx = (blk["i"][:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3
    px = np.take_along_axis(pal, idx[..., None].astype(np.int64), 1)
    return px.reshape(h // 4, w // 4, 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(h, w, 3)


def _mips(arr):
    levels = [arr.astype(np.float32)]
    while levels[-1].shape[0] > 1 or levels[-1].shape[1] > 1:
        a = levels[-1]
        if a.shape[0] > 1:
            a = (a[0::2] + a[1::2]) / 2
        if a.shape[1] > 1:
            a = (a[:, 0::2] + a[:, 1::2]) / 2
        levels.append(a)
    return levels


def write_dds(path, arr):
    """DDS with a full mip chain. arr: HxWx4 float, row 0 = top. Opaque textures go out as BC1/DXT1 (8x smaller,
    what GTA's own vehicle textures use); anything with alpha stays uncompressed A8R8G8B8."""
    import struct
    h, w = arr.shape[:2]
    bc1 = arr[..., 3].min() > 0.999 and h % 4 == 0 and w % 4 == 0
    levels = _mips(arr)
    if bc1:
        body = b""
        for l in levels:
            lh, lw = l.shape[:2]
            if lh < 4 or lw < 4:  # 2x2 / 1x1 mips still take a whole block
                l = np.pad(l, ((0, max(0, 4 - lh)), (0, max(0, 4 - lw)), (0, 0)), mode="edge")
            body += bc1_encode(l[..., :3])
        flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x80000
        hdr = struct.pack("<4s7I", b"DDS ", 124, flags, h, w, (w // 4) * (h // 4) * 8, 0, len(levels))
        hdr += b"\0" * 44
        hdr += struct.pack("<2I4s5I", 32, 0x4, b"DXT1", 0, 0, 0, 0, 0)
    else:
        body = b"".join(np.clip(l * 255 + 0.5, 0, 255).astype(np.uint8)[..., [2, 1, 0, 3]].tobytes() for l in levels)
        flags = 0x1 | 0x2 | 0x4 | 0x8 | 0x1000 | 0x20000
        hdr = struct.pack("<4s7I", b"DDS ", 124, flags, h, w, w * 4, 0, len(levels))
        hdr += b"\0" * 44
        hdr += struct.pack("<8I", 32, 0x41, 0, 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
    hdr += struct.pack("<5I", 0x1000 | 0x8 | 0x400000, 0, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(hdr + body)


# ------------------------------------------------------------------ detail maps (phase 3)
# 5x7 bitmap font, enough for tyre sidewalls and gauge numerals
FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "0": ["01110", "10011", "10101", "10101", "10101", "11001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    " ": ["00000"] * 7,
}


def text_mask(text, px, aspect=1.0):
    """rasterise `text`, glyph cells `px` image pixels tall and px*aspect wide: HxW float 0/1, row 0 = top."""
    cols = []
    for ch in text:
        g = np.array([[c == "1" for c in row] for row in FONT[ch]], np.float32)
        cols += [g, np.zeros((7, 1), np.float32)]
    m = np.concatenate(cols[:-1], axis=1)
    return np.kron(m, np.ones((px, max(1, round(px * aspect))), np.float32))


def stamp(canvas, mask, cx, cy, value=1.0):
    """max-blend `mask` centred at pixel (cx, cy) into `canvas`, wrapping horizontally (tyres wrap round)."""
    h, w = mask.shape
    H, W = canvas.shape
    y0 = int(cy - h / 2)
    xs = (np.arange(w) + int(cx - w / 2)) % W
    ys = np.clip(np.arange(h) + y0, 0, H - 1)
    canvas[np.ix_(ys, xs)] = np.maximum(canvas[np.ix_(ys, xs)], mask * value)


def blur(a, sigma):
    """periodic gaussian blur via FFT (keeps tiles seamless)."""
    H, W = a.shape
    fy = np.fft.fftfreq(H)[:, None]
    fx = np.fft.fftfreq(W)[None, :]
    k = np.exp(-2 * (np.pi * sigma) ** 2 * (fx ** 2 + fy ** 2))
    return np.real(np.fft.ifft2(np.fft.fft2(a) * k)).astype(np.float32)


def noise_tile(n, sigma, seed):
    r = np.random.default_rng(seed).standard_normal((n, n)).astype(np.float32)
    b = blur(r, sigma)
    return (b - b.min()) / (b.max() - b.min() + 1e-9)


def normal_from_height(h, strength):
    """tangent-space normal map from a height field (row 0 = top). DirectX convention (green = -v)."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * strength
    dy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) * 0.5 * strength  # +v is up the image
    n = np.stack([-dx, dy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    out = np.ones(h.shape + (4,), np.float32)
    out[..., :3] = n * 0.5 + 0.5
    return out


# the rim (our own, on Rockstar's tyre: rockstar_tyre) draws with vehicle_tire, as vanilla wheels do (in game other
# shaders on the wheel didn't draw): its parts are UV'd onto flat swatches of one small atlas (rig_export remap)
WHEEL_SWATCHES = ("kaddi_hubcap", "kaddi_steel", "kaddi_alu", "kaddi_exhaust", "kaddi_trim", "kaddi_rubber")


def swatch_uv(name):
    """UV centre of a wheel material's swatch in the rim atlas."""
    return (WHEEL_SWATCHES.index(name) + 0.5) / 8, 0.5


def rim_atlas(table, w=64, h=8):
    """rim diffuse / spec: one swatch per WHEEL_SWATCHES entry from `table`, eight across."""
    a = plain((0.0, 0.0, 0.0), w, h)
    for i, name in enumerate(WHEEL_SWATCHES):
        a[:, i * w // 8:(i + 1) * w // 8, :3] = table[name]
    return a


def seat_normal(n=256):
    """woven cloth with stitched pleats; tile is 25 cm (rig_export scales seat UVs to suit)."""
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) / n
    weave = 0.5 + 0.25 * np.sin(xx * 2 * np.pi * 96) * np.sign(np.sin(yy * 2 * np.pi * 48)) \
        + 0.25 * np.sin(yy * 2 * np.pi * 96) * np.sign(np.sin(xx * 2 * np.pi * 48 + 1))
    pleat = 1 - 0.8 * np.exp(-((((yy * 4) % 1) - 0.5) / 0.03) ** 2)
    h = weave * 0.25 + pleat * 0.6 + noise_tile(n, 1.5, 3) * 0.15
    return normal_from_height(h, 3.0)


def worley(n, cells, seed):
    """tileable cellular noise: (F1, F2) distances in cell units, one jittered point per cell, wrapping."""
    rng = np.random.default_rng(seed)
    pts = rng.random((cells, cells, 2)).astype(np.float32)
    g = (np.arange(n, dtype=np.float32) + 0.5) * cells / n
    py, px = np.meshgrid(g, g, indexing="ij")
    cy, cx = py.astype(int), px.astype(int)
    d = []
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            ny, nx = cy + oy, cx + ox
            p = pts[ny % cells, nx % cells]
            d.append(np.hypot(ny + p[..., 0] - py, nx + p[..., 1] - px))
    d = np.sort(np.stack(d), 0)
    return d[0], d[1]


def grain_height(n=512, seed=7):
    """pebbled leather grain of moulded VW-era plastics: flat-topped ~2 mm cells (at a 15 cm tile) split by
    narrow grooves, plus a fine sub-grain. 0 = groove floor, 1 = cell top."""
    f1, f2 = worley(n, 64, seed)
    cell = 1.0 - np.exp(-(f2 - f1) / 0.18)
    return (0.85 * cell + 0.15 * noise_tile(n, 0.8, seed + 1)).astype(np.float32)


def grain_normal(n=512, seed=7):
    """leather-like plastic grain for the dash, door cards, knee panel and textured black bumpers."""
    return normal_from_height(blur(grain_height(n, seed), 0.7), 2.2)


def hex_normal(n=256):
    """phenolic anti-slip ply: raised hexagonal dots (three plane waves at 60 degrees, periodic in the tile)."""
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) / n * 2 * np.pi
    a, b = 12, 10  # 10/12 ~ sqrt(3)/2 keeps the cells near-regular while staying tileable
    w = np.cos(a * xx) + np.cos(a / 2 * xx + b * yy) + np.cos(-a / 2 * xx + b * yy)
    h = np.clip((w - 1.2) / 1.8, 0, 1)
    return normal_from_height(blur(h, 0.8), 4.0)


def gauge(kind, n=256):
    """instrument face, drawn as seen by the driver: black face, white ticks and numerals, orange needle at rest."""
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    x, y = (xx + 0.5) / n * 2 - 1, 1 - (yy + 0.5) / n * 2
    r, a = np.hypot(x, y), np.arctan2(y, x)
    img = np.full((n, n), 0.04, np.float32)
    col = np.zeros((n, n, 3), np.float32)

    def arc_pos(t, a0=np.radians(225), sweep=np.radians(270)):
        return a0 - t * sweep

    def ticks(count, r0, r1, wdt, a0=np.radians(225), sweep=np.radians(270)):
        m = np.zeros((n, n), bool)
        for i in range(count + 1):
            ang = arc_pos(i / count, a0, sweep)
            d = np.abs(np.sin(a - ang)) * r
            m |= (d < wdt) & (r > r0) & (r < r1) & (np.cos(a - ang) > 0)
        return m

    def label(txt, t, rad, px, a0=np.radians(225), sweep=np.radians(270)):
        ang = arc_pos(t, a0, sweep)
        cx, cy = n / 2 * (1 + rad * np.cos(ang)), n / 2 * (1 - rad * np.sin(ang))
        m = np.zeros((n, n), np.float32)
        stamp(m, text_mask(txt, px), cx, cy)
        return m > 0.5

    white = np.zeros((n, n), bool)
    if kind == "speedo":
        white |= ticks(32, 0.80, 0.92, 0.012) | ticks(8, 0.72, 0.92, 0.025)
        for i in range(9):
            white |= label(str(i * 20), i / 8, 0.56, 3)
        needle_t = 0.0
    elif kind == "tacho":  # 0..7 x1000 rpm, red from 6
        white |= ticks(28, 0.80, 0.92, 0.012) | ticks(7, 0.72, 0.92, 0.025)
        for i in range(8):
            white |= label(str(i), i / 7, 0.58, 3)
        needle_t = 0.0
    elif kind == "gauges":  # fuel (top arc) and coolant (bottom arc)
        for a0 in (np.radians(150), np.radians(-30)):
            white |= ticks(4, 0.74, 0.90, 0.02, a0, np.radians(120))
        white |= label("F", 0, 0.55, 3, np.radians(150), np.radians(120))
        needle_t = None
    else:  # clock
        white |= ticks(12, 0.74, 0.90, 0.03, np.radians(90), np.radians(360))
        needle_t = None
    col[:] = img[..., None]
    col[white] = (0.92, 0.92, 0.90)
    # needles
    def needle(ang, ln, wdt, rgb):
        d = np.abs(np.sin(a - ang)) * r
        m = (d < wdt) & (r < ln) & (np.cos(a - ang) > 0)
        col[m] = rgb
    orange = (1.0, 0.35, 0.05)
    if kind == "tacho":
        for i in range(24, 29):  # red line ticks
            ang = arc_pos(i / 28)
            d = np.abs(np.sin(a - ang)) * r
            col[(d < 0.02) & (r > 0.74) & (r < 0.93) & (np.cos(a - ang) > 0)] = (0.95, 0.08, 0.05)
    if kind in ("speedo", "tacho"):
        needle(arc_pos(needle_t), 0.86, 0.025, orange)
    elif kind == "gauges":
        needle(np.radians(150) - np.radians(100), 0.86, 0.025, orange)
        needle(np.radians(-30) - np.radians(60), 0.86, 0.025, orange)
    else:
        needle(np.radians(90 - 300), 0.55, 0.035, (0.92, 0.92, 0.90))
        needle(np.radians(90 - 60), 0.80, 0.025, (0.92, 0.92, 0.90))
    col[r < 0.08] = 0.12  # hub
    col[r > 0.97] = 0.02
    return np.concatenate([col, np.ones((n, n, 1), np.float32)], -1)


# ---- interior trim textures (all periodic: integer frequencies + periodic noise) ----

def _gray(v, tint=None):
    n = v.shape[0]
    rgb = np.repeat(v[..., None], 3, -1) if tint is None else v[..., None] * np.array(tint, np.float32)
    out = np.ones((n, n, 4), np.float32)
    out[..., :3] = np.clip(rgb, 0, 1)
    return out


def _uv_tile(n):
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) / n
    return xx, yy


def _cloth_weave(n):
    xx, yy = _uv_tile(n)
    tw = np.sin(2 * np.pi * (24 * xx + 24 * yy))  # twill diagonal
    cr = np.sin(2 * np.pi * 48 * xx) * np.sin(2 * np.pi * 48 * yy)  # thread crossings
    return 0.7 * tw + 0.3 * cr


def _dashes(n, count, length, seed, angle=0.0):
    """periodic field of short soft strokes (count random centres, length px, at `angle` rad), 0..1."""
    rng = np.random.default_rng(seed)
    imp = np.zeros((n, n), np.float32)
    ys, xs = rng.integers(0, n, count), rng.integers(0, n, count)
    imp[ys, xs] = 1.0
    k = np.zeros((n, n), np.float32)
    for t in np.linspace(-length / 2, length / 2, int(length) * 2 + 1):
        k[int(round(t * np.sin(angle))) % n, int(round(t * np.cos(angle))) % n] = 1.0
    k = blur(k, 1.1)
    f = np.real(np.fft.ifft2(np.fft.fft2(imp) * np.fft.fft2(k))).astype(np.float32)
    return np.clip(f / (k.max() + 1e-9), 0, 1)


def cloth_diffuse(n=512):
    """90s van seat-insert moquette (multiplied by the in-game interior trim colour): light twill ground with
    short dark dashes and sparse blue / red fibre flecks, readable from the driver's seat (tile 15 cm)."""
    xx, yy = _uv_tile(n)
    tw = np.sin(2 * np.pi * (48 * xx + 48 * yy))
    v = 0.80 + 0.035 * tw + 0.05 * (noise_tile(n, 0.6, 21) - 0.5) + 0.03 * (noise_tile(n, 12.0, 22) - 0.5)
    dark = _dashes(n, 420, 15, 23, 0.35) + _dashes(n, 300, 11, 24, -0.6)
    blue = _dashes(n, 150, 11, 25, 0.2)
    red = _dashes(n, 80, 9, 26, -0.3)
    rgb = np.repeat(v[..., None], 3, -1)
    rgb = rgb * (1 - 0.55 * np.clip(dark, 0, 1))[..., None]
    rgb = rgb * (1 - blue[..., None]) + blue[..., None] * np.array((0.22, 0.34, 0.80), np.float32)
    rgb = rgb * (1 - red[..., None]) + red[..., None] * np.array((0.75, 0.16, 0.14), np.float32)
    out = np.ones((n, n, 4), np.float32)
    out[..., :3] = np.clip(rgb, 0, 1)
    return out


def seat_diffuse(n=256):
    """dark grey bolster fabric: fine plain weave, sRGB ~64 (the old solid 0.13 read as black vinyl)."""
    xx, yy = _uv_tile(n)
    weave = np.sin(2 * np.pi * 96 * xx) * np.sin(2 * np.pi * 96 * yy)
    v = 0.25 + 0.015 * weave + 0.025 * (noise_tile(n, 0.6, 91) - 0.5) + 0.015 * (noise_tile(n, 10.0, 92) - 0.5)
    return _gray(v.astype(np.float32), (1.0, 1.0, 1.03))


def cloth_normal(n=256):
    return normal_from_height(blur(_cloth_weave(n).astype(np.float32) * 0.5 + 0.5, 0.6), 2.0)


def _ribs(n, k=48):
    """rounded rubber ribs along the tile's v axis, k per tile (8 mm at the mat's 40 cm tile; 10 read as 4 cm bands)."""
    xx, _ = _uv_tile(n)
    return (0.5 + 0.5 * np.cos(2 * np.pi * xx * k)) ** 0.6


def mat_diffuse(n=512):
    """black rubber floor mat: rib tops worn a touch lighter. 0.10 = sRGB ~26 (the old 0.02 was a hole in the floor)."""
    v = 0.085 + 0.022 * _ribs(n) + 0.012 * (noise_tile(n, 1.0, 31) - 0.5) + 0.015 * (noise_tile(n, 24.0, 32) - 0.5)
    return _gray(v.astype(np.float32))


def carpet_diffuse(n=512):
    """anthracite needle-felt cab carpet: salt-and-pepper fibre tones, slight trodden-in mottling (tile 25 cm)."""
    fib = noise_tile(n, 0.55, 81)
    fleck = np.where(fib > 0.70, 0.05, 0.0) + np.where(fib < 0.30, -0.04, 0.0)
    v = 0.16 + 0.6 * (fib - 0.5) * 0.06 + fleck + 0.025 * (noise_tile(n, 30.0, 82) - 0.5)
    return _gray(v.astype(np.float32), (1.0, 1.0, 1.04))


def carpet_normal(n=512):
    """fuzzy fibre surface: fine noise over a soft felt undulation."""
    h = noise_tile(n, 0.6, 83) * 0.7 + noise_tile(n, 3.0, 84) * 0.3
    return normal_from_height(h, 4.0)


def mat_normal(n=512):
    return normal_from_height(_ribs(n), 1.0)


def hardboard_diffuse(n=256):
    v = 0.11 + 0.03 * (noise_tile(n, 3.0, 41) - 0.5)  # dark grey masonite: pure black reads as a hole in GTA's dim cabins
    return _gray(v.astype(np.float32))


def hardboard_normal(n=256):
    h = noise_tile(n, 1.2, 42) * 0.5 + noise_tile(n, 0.6, 43) * 0.5
    return normal_from_height(h, 1.5)


def _perf(n, soft, k=40, r=0.13):
    """staggered pin-hole perforation, k holes per tile edge (5 mm at the 20 cm headliner tile), radius r of a cell:
    1 inside a hole, soft AA edge. The old 8 mm grid of 3 mm holes read as pegboard."""
    xx, yy = _uv_tile(n)
    row = np.floor(yy * k)
    fx, fy = (xx * k + 0.5 * (row % 2)) % 1.0 - 0.5, (yy * k) % 1.0 - 0.5
    d = np.sqrt(fx ** 2 + fy ** 2)
    return np.clip((r + soft - d) / (2 * soft), 0, 1)


def headliner_diffuse(n=512):
    m = _perf(n, 0.05)
    v = 0.58 + 0.012 * (noise_tile(n, 1.5, 51) - 0.5) + 0.008 * (noise_tile(n, 30.0, 52) - 0.5)
    return _gray((v * (1 - 0.45 * m)).astype(np.float32))


def headliner_normal(n=512):
    return normal_from_height(blur(1.0 - 0.6 * _perf(n, 0.08), 0.6), 1.0)


def dash_diffuse(n=512):
    """anthracite moulded plastic: grain grooves hold dirt and read darker, broad mottling breaks up the flat tone."""
    h = grain_height(n)
    mottle = noise_tile(n, 40.0, 62) - 0.5
    # 0.20 = sRGB ~51, VW 'anthrazit': the old 0.09 (sRGB 23) went pitch black in GTA's dim cab light
    v = 0.20 * (0.80 + 0.20 * h) + 0.02 * mottle + 0.006 * (noise_tile(n, 1.0, 61) - 0.5)
    return _gray(v.astype(np.float32))


def ply_diffuse(n=256):
    """dark phenolic ply: vertical grain streaks from integer-frequency sines with noise-warped phase."""
    xx, _ = _uv_tile(n)
    warp = (noise_tile(n, 6.0, 71) - 0.5) * 6.0
    g = np.sin(2 * np.pi * 40 * xx + warp) * 0.5 + np.sin(2 * np.pi * 97 * xx + warp * 1.7) * 0.3
    g = 0.6 * g + 0.8 * (noise_tile(n, 1.0, 73) - 0.5)
    base = np.array((0.16, 0.10, 0.06), np.float32)
    return _gray(1.0 + 0.08 * g, base).astype(np.float32)


# ------------------------------------------------------------------ engine bay (PD130 + bay parts), 512 px tiles
# Each returns (diffuse, normal, spec) RGBA arrays; rig_export.DETAIL sets the metres per tile.

def _rgb(v, base):
    """per-pixel brightness v (~1) times an sRGB base colour, or a (n, n, 3) colour field."""
    out = np.ones(v.shape[:2] + (4,), np.float32)
    out[..., :3] = np.clip(v[..., None] * np.array(base, np.float32) if v.ndim == 2 else v, 0, 1)
    return out


def _spec(r, g, b):
    """spec map from per-pixel intensity r (array) and constant gloss g / fresnel b."""
    out = np.ones(r.shape + (4,), np.float32)
    out[..., 0], out[..., 1], out[..., 2] = np.clip(r, 0, 1), g, b
    return out


def _grime(n, seed, sigma=28.0, cover=0.35):
    """soft 0..1 blotches covering about `cover` of the tile: oil and road dirt pooled on castings."""
    m = 0.7 * noise_tile(n, sigma, seed) + 0.3 * noise_tile(n, sigma * 0.3, seed + 50)
    return np.clip((m - (1 - cover)) / 0.40, 0, 1) ** 1.6


def _pits(n, cells, seed):
    """sand-cast pitting: small sharp dimples (0 = pit floor, 1 = surface)."""
    f1, _ = worley(n, cells, seed)
    return np.clip(f1 / 0.22, 0, 1) ** 0.5


def cast_iron(n=512):
    """grey iron block: sand-cast speckle and pits, darker oily blotches, a little rust bloom. 25 cm tile."""
    fine, pits = noise_tile(n, 0.7, 301), _pits(n, 90, 302)
    grime, rust = _grime(n, 303, 28.0, 0.55), _grime(n, 304, 18.0, 0.30)
    v = 0.92 + 0.16 * (fine - 0.5) + 0.10 * (pits - 1) + 0.06 * (noise_tile(n, 36.0, 305) - 0.5)
    col = v[..., None] * np.array((0.25, 0.25, 0.26), np.float32)
    col = col * (1 - 0.45 * grime[..., None]) + rust[..., None] * 0.22 * (np.array((0.30, 0.17, 0.09), np.float32) - col)
    h = 0.55 * fine + 0.45 * pits
    return _rgb(col, None), normal_from_height(blur(h, 0.6), 3.0), _spec(0.14 * (1 - 0.5 * grime) * (0.7 + 0.3 * fine), 0.25, 0.35)


def cast_alu(n=512):
    """sand-cast aluminium (head, intake, gearbox, sump): bright mottled grain, grey oil stains, faint machining
    sheen variation in the spec. 25 cm tile."""
    fine, pits = noise_tile(n, 0.8, 311), _pits(n, 110, 312)
    grime = _grime(n, 313, 24.0, 0.50)
    v = 0.95 + 0.12 * (fine - 0.5) + 0.07 * (pits - 1) + 0.08 * (noise_tile(n, 45.0, 314) - 0.5)
    v = v * (1 - 0.38 * grime)
    h = 0.6 * fine + 0.4 * pits
    return _rgb(v, (0.46, 0.46, 0.47)), normal_from_height(blur(h, 0.6), 2.0), \
        _spec((0.40 + 0.12 * (noise_tile(n, 20.0, 315) - 0.5)) * (1 - 0.6 * grime), 0.35, 0.60)


def stipple_plastic(n=512):
    """engine cover / air box / timing covers: charcoal plastic with a fine stipple (1-2 mm bumps at a 15 cm tile)
    and a faint dusty mottle."""
    f1, f2 = worley(n, 110, 321)
    bump = np.clip(1.0 - f1 / 0.45, 0, 1) ** 1.5
    dust = noise_tile(n, 30.0, 322)
    v = 0.96 + 0.10 * (bump - 0.5) + 0.10 * (dust - 0.5)
    return _rgb(v, (0.075, 0.075, 0.08)), normal_from_height(blur(bump, 0.5), 2.6), _spec(0.12 + 0.06 * bump, 0.30, 0.40)


def hose_rubber(n=512):
    """EPDM hose rubber: matte near-black, faint grey bloom where it ages, very fine texture. 15 cm tile."""
    fine = noise_tile(n, 0.6, 331)
    bloom = _grime(n, 332, 20.0, 0.25)
    v = 0.95 + 0.10 * (fine - 0.5)
    col = v[..., None] * np.array((0.040, 0.040, 0.042), np.float32) + bloom[..., None] * 0.035
    return _rgb(col, None), normal_from_height(fine, 0.9), _spec(0.07 - 0.03 * bloom, 0.18, 0.30)


def heat_iron(n=512):
    """exhaust manifold, turbine housing, downpipe: dark heat-soaked iron with orange-brown rust patches and soot.
    25 cm tile."""
    fine, pits = noise_tile(n, 0.7, 341), _pits(n, 80, 342)
    rust = np.clip(_grime(n, 343, 10.0, 0.70) * (0.55 + 0.9 * noise_tile(n, 1.2, 345)) - 0.15, 0, 1)  # speckled bloom
    soot = _grime(n, 344, 30.0, 0.30)
    dark = np.array((0.17, 0.145, 0.125), np.float32)
    rusty = np.array((0.30, 0.17, 0.09), np.float32)
    v = (0.9 + 0.2 * (fine - 0.5) + 0.12 * (pits - 1))[..., None]
    col = v * (dark + rust[..., None] * (rusty - dark))
    col = col * (1 - 0.5 * soot[..., None])
    h = 0.5 * fine + 0.5 * pits + 0.3 * rust
    return _rgb(col, None), normal_from_height(blur(h, 0.6), 3.5), _spec(0.10 * (1 - 0.6 * rust), 0.15, 0.30)


def core_fins(n=512):
    """radiator / intercooler core: horizontal fins every 4 px between flat tubes every 32 px (12 cm tile, so
    ~1 mm fins on 7.5 mm pitch tubes)."""
    _, yy = _uv_tile(n)
    fin = 0.5 + 0.5 * np.cos(2 * np.pi * yy * n / 4)
    tube = (np.abs(((yy * n) % 32) - 16) > 13).astype(np.float32)  # flat tube faces
    h = np.where(tube > 0, 1.0, 0.35 + 0.4 * fin)
    v = np.where(tube > 0, 1.05, 0.55 + 0.35 * fin) + 0.06 * (noise_tile(n, 0.8, 351) - 0.5)
    v = v * (1 - 0.15 * _grime(n, 352, 30.0, 0.3))
    return _rgb(v.astype(np.float32), (0.30, 0.30, 0.31)), normal_from_height(blur(h, 0.5), 2.5), _spec(0.20 + 0.15 * tube, 0.35, 0.50)


# ------------------------------------------------------------------ exterior surfaces that were flat colour

def gloss_plastic(n=256, seed=470):
    """smooth gloss-black moulding (radio fascia, levers, ashtray, washer jets, lamp dividers): the faintest stipple and
    flow mottle, high gloss. Tile 15 cm. These parts were on the pebble-grained trim."""
    f1, _ = worley(n, 120, seed)
    bump = np.clip(1.0 - f1 / 0.45, 0, 1) ** 1.5
    v = 0.95 + 0.04 * (bump - 0.5) + 0.08 * (noise_tile(n, 24.0, seed + 1) - 0.5)
    return _rgb(v, (0.035, 0.035, 0.038)), normal_from_height(blur(bump, 0.5), 0.8), _spec(0.32 + 0.04 * bump, 0.70, 0.55)


def trim_plastic(n=512):
    """textured black bumpers, grille, mirrors: the dash grain (same cells as grain_normal) with grooves holding a
    little grey dust and a broad mottle. Tile 15.4 cm (rig_export's trim scale)."""
    h = grain_height(n)
    v = 1.0 + 0.22 * (h - 0.5) + 0.12 * (noise_tile(n, 40.0, 361) - 0.5)
    col = v[..., None] * np.array((0.042, 0.042, 0.045), np.float32) + (1 - h)[..., None] * 0.012
    return _rgb(col, None), grain_normal(n), _spec(0.14 + 0.12 * h, 0.45, 0.50)


def underseal(n=512):
    """bitumen underseal: lumpy black coat over stone-chip bumps, with brown road grime. 30 cm tile."""
    f1, _ = worley(n, 48, 371)
    chips = np.clip(1 - f1 / 0.5, 0, 1) ** 2
    lumps = noise_tile(n, 3.0, 372)
    dirt = _grime(n, 373, 26.0, 0.55)
    col = (0.9 + 0.25 * (lumps - 0.5))[..., None] * np.array((0.030, 0.030, 0.030), np.float32)
    col = col + dirt[..., None] * np.array((0.050, 0.040, 0.030), np.float32)
    h = 0.6 * lumps + 0.4 * chips
    return _rgb(col, None), normal_from_height(blur(h, 0.7), 3.0), _spec(0.08 * (1 - 0.7 * dirt), 0.25, 0.30)


def exhaust_steel(n=512):
    """aluminised exhaust run: dull silver-brown with soot clouds and rust specks. 25 cm tile."""
    fine = noise_tile(n, 0.8, 381)
    soot = _grime(n, 382, 22.0, 0.55)
    rust = np.clip(_grime(n, 383, 8.0, 0.45) * (0.4 + noise_tile(n, 1.0, 384)) - 0.2, 0, 1)
    base = np.array((0.30, 0.285, 0.26), np.float32)
    col = (0.92 + 0.14 * (fine - 0.5))[..., None] * base
    col = col * (1 - 0.6 * soot[..., None]) + rust[..., None] * (np.array((0.32, 0.16, 0.07), np.float32) - col) * 0.8
    return _rgb(col, None), normal_from_height(blur(0.7 * fine + 0.3 * rust, 0.6), 1.6), \
        _spec((0.30 * (1 - 0.6 * soot)) * (1 - 0.7 * rust), 0.30, 0.50)


# engine-bay mods: tuner parts from the user's reference photos (silicone kits, wrinkle-paint covers, cone filters)
def silicone(rgb, n=512):
    """reinforced silicone hose: satin colour, the fabric ply's fine diagonal weave printed through, slight sheen
    variation where it was handled. 15 cm tile."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) * (2 * np.pi * 48 / n)
    weave = 0.5 + 0.25 * (np.sin(x + y) + np.sin(x - y))  # 48 cords per tile each way, 45 degrees
    fine = noise_tile(n, 0.6, 391)
    wear = _grime(n, 392, 24.0, 0.30)
    v = 0.96 + 0.06 * (fine - 0.5) - 0.05 * (weave - 0.5) - 0.06 * wear
    return _rgb(v, rgb), normal_from_height(blur(0.6 * weave + 0.4 * fine, 0.7), 0.8), _spec(0.22 - 0.08 * wear, 0.45, 0.45)


def crackle_paint(rgb, n=512):
    """wrinkle (crackle) finish on a cast or plastic cover: dense cell ridges, glossy crests, darker valleys. 10 cm tile."""
    f1, f2 = worley(n, 70, 401)
    ridge = np.clip((f2 - f1) / 0.35, 0, 1)  # 0 on the cell borders (valley), 1 at the cell middles
    h = blur(ridge, 1.0) + 0.3 * noise_tile(n, 0.8, 402)
    v = 0.78 + 0.30 * ridge
    return _rgb(v, rgb), normal_from_height(h, 4.0), _spec(0.25 + 0.35 * ridge, 0.55, 0.40)


def cone_gauze(rgb, n=512):
    """oiled cotton gauze of a cone filter behind its wire mesh: coloured cotton, dark mesh squares. 5 cm tile."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    k = n / 20.0  # 20 mesh squares a tile = 2.5 mm wire pitch
    wire = np.maximum(np.abs(((x / k) % 1) - 0.5), np.abs(((y / k) % 1) - 0.5)) > 0.40
    cotton = noise_tile(n, 0.5, 411)
    v = np.where(wire, 0.35, 0.90 + 0.18 * (cotton - 0.5)).astype(np.float32)
    h = np.where(wire, 1.0, 0.4 * cotton).astype(np.float32)
    return _rgb(v, rgb), normal_from_height(blur(h, 0.6), 2.0), _spec(np.where(wire, 0.45, 0.12).astype(np.float32), 0.40, 0.40)


# the last flat swatches (steel, chrome, extruded alloy, coloured plastics)
def _streaks(n, seed, along=48.0, across=0.6):
    """0..1 brushing streaks running along u: noise smeared `along` px in u, `across` px in v (periodic)."""
    a = np.random.default_rng(seed).random((n, n)).astype(np.float32)
    fy, fx = np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None, :]
    g = np.exp(-2 * (np.pi ** 2) * ((fx * along) ** 2 + (fy * across) ** 2))
    s = np.real(np.fft.ifft2(np.fft.fft2(a) * g)).astype(np.float32)
    return (s - s.min()) / max(float(s.max() - s.min()), 1e-6)


def brushed_metal(base, spec=0.65, n=256, seed=421):
    """bare / plated steel or extruded alloy: fine brushing streaks, a few dull fingerprint and oxide spots."""
    st = _streaks(n, seed)
    spots = _grime(n, seed + 1, 10.0, 0.18)
    v = 0.94 + 0.14 * (st - 0.5) - 0.10 * spots
    return _rgb(v, base), normal_from_height(st, 0.6), _spec(spec * (0.85 + 0.3 * (st - 0.5)) * (1 - 0.35 * spots), 0.70, 0.60)


def polished_chrome(n=256):
    """chrome / polished alloy: near-flat, faint polishing swirl, the odd water spot dulling it."""
    swirl = noise_tile(n, 1.2, 431)
    spots = np.clip(_pits(n, 30, 432) * -1 + 1, 0, 1) ** 3  # rare small dull dots
    v = 0.97 + 0.05 * (swirl - 0.5) - 0.08 * spots
    return _rgb(v, (0.80, 0.81, 0.83)), normal_from_height(swirl, 0.15), _spec(1.0 - 0.3 * spots, 0.92 - 0.2 * spots, 0.90)


def moulded(base, n=256, seed=441):
    """moulded coloured plastic (reservoirs, caps, brackets, lamp domes): fine stipple, faint flow mottle."""
    f1, _ = worley(n, 90, seed)
    bump = np.clip(1.0 - f1 / 0.45, 0, 1) ** 1.5
    flow = noise_tile(n, 24.0, seed + 1)
    v = 0.95 + 0.08 * (bump - 0.5) + 0.10 * (flow - 0.5)
    return _rgb(v, base), normal_from_height(blur(bump, 0.5), 2.0), _spec(0.22 + 0.06 * bump, 0.45, 0.50)
