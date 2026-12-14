"""Original BF design details replacing the real van's identifying parts (lore-friendly, GTA-style: keep the
body, change the face). Coordinates are the bought model's (dims.py, before rig_export's true-scale step)."""
import math
import geom as G
import dims as D
import build_model as BM

Z = D.Z

# the bought grille opening (measured from its slats): leans back 20 deg, front face y 2.111 at h 0.770 and
# 2.144 at h 0.680; half-width 0.414 at the top, 0.371 at the bottom; badge boss |x| < 0.057
GR_TOP, GR_BOT = 0.776, 0.675
GR_LEAN = math.atan(0.033 / 0.090)
# the slats stood proud of the surround: its lip by the lamps is 33 mm behind the slat face at every height (probed
# 2.104 at h 0.70, 2.086 at 0.75, 2.074 at 0.78); the new grille sits behind that lip so its ends tuck under it
FACE_BACK = 0.040
# rays through the opening reach the radiator (y <= 1.97); the surround, lamps, bonnet and bumper stop them by 2.07
BAY_Y = 2.03


def grille_y(h):
    """front face of the grille opening at height h."""
    return 2.111 + (0.770 - h) * math.tan(GR_LEAN)


def grille_hw(h):
    return 0.371 + (h - 0.680) / (0.770 - 0.680) * (0.414 - 0.371)


def _bar(name, x, h0, h1, w, depth, mat, inset=0.0, bevel=0.0):
    """a box spanning h0..h1 up the leaned grille face at x, `w` wide, `depth` deep, its front `inset` behind
    the opening's face."""
    hm, L = (h0 + h1) / 2, (h1 - h0) / math.cos(GR_LEAN)
    ob = G.rbox(name, 0, 0, 0, w, depth, L, mat, bevel=bevel, segs=3)
    return BM.placed(ob, (x, grille_y(hm) - FACE_BACK - inset - depth / 2, Z(hm)), (GR_LEAN, 0, 0))


def _opening(bvh):
    """inside(x, h): is (x, h) within the body's grille opening? A ray from ahead that the body (chassis, bonnet,
    bumper, lamps) stops before the bay is outside."""
    from mathutils import Vector

    def inside(x, h):
        hit = bvh.ray_cast(Vector((x, 2.6, Z(h))), Vector((0, -1, 0)), 1.0)
        return hit[0] is None or hit[0].y < BAY_Y
    return inside


def blacken_surround(chassis, bvh):
    """the grille opening's return walls are black plastic on the real thing, not body colour: re-material the
    chassis paint/shut faces that line the opening, i.e. turned toward its middle (or across it) and within 3 cm
    of it. The surround's front face stays body colour."""
    from mathutils import Vector
    inside = _opening(bvh)
    me = chassis.data
    names = [m.name.split(".")[0] if m else "" for m in me.materials]
    trim = G.mat_index(me, "trim")
    n = 0
    for p in me.polygons:
        c, h = p.center, p.center.z - Z(0)
        if names[p.material_index] not in ("paint", "shut") or abs(c.x) > 0.45 \
                or not (0.63 < h < 0.81 and BAY_Y < c.y < 2.16):
            continue
        d = Vector((-c.x, 0.0, Z(0.72) - c.z)).normalized()  # toward the opening's middle, across the face
        if p.normal.y > 0.6 and p.normal.dot(d) < 0.3:
            continue
        # the body's pocket under the old centre badge is a pressing, not the grille; the opening's floor (facing up)
        # is still the grille's: its long centre triangles stayed paint as a pink arrow in the black ledge
        if abs(c.x) < 0.08 and h < 0.665 and p.normal.z < 0.7:
            continue
        if any(inside(c.x + d.x * t, h + d.z * t) for t in (0.0, 0.01, 0.02, 0.03)):
            p.material_index = trim
            n += 1
    return n


def _span(inside, fixed, lo, hi, along_x, step=0.002):
    """the inside run through the centre line: (start, end) along x (for a fixed h) or h (for a fixed x)."""
    test = (lambda v: inside(v, fixed)) if along_x else (lambda v: inside(fixed, v))
    mid = (lo + hi) / 2 if not along_x else lo
    if not test(mid):
        return None
    a = b = mid
    while b + step <= hi and test(b + step):
        b += step
    while not along_x and a - step >= lo and test(a - step):
        a -= step
    return a, b


LOUVRE = math.radians(25)  # slats tilt front edge down, as real grille louvres do (their tops catch the sky)


def _slat(name, x0, x1, h, depth, thick, mat="trim"):
    """a louvred grille slat from x0 to x1, `depth` deep, tilted LOUVRE front edge down, its front edge on the
    grille face at height h."""
    ob = G.rbox(name, 0, -depth / 2, 0, x1 - x0, depth, thick, mat, bevel=0.001)
    return BM.placed(ob, ((x0 + x1) / 2, grille_y(h) - FACE_BACK, Z(h)), (-LOUVRE, 0, 0))


def grille(bvh):
    """BF slatted grille: five slim louvred slats in a frame top and bottom, two recessed upright ribs a side holding
    them, and a boss behind the roundel, all clipped to the body's real opening (bvh: chassis, bonnet, bumper,
    lamps). Replaces the real van's four flat slats. Returns (grille, plinth, fill): the plinth carries the roundel
    and goes on misc_b; fill is the slat run across the centre that the badgeless-grille mod puts in its place."""
    inside = _opening(bvh)
    tuck = 0.006  # run a few mm behind the opening's lip so no end shows
    b0, t0 = _span(inside, 0.2, GR_BOT - 0.03, GR_TOP + 0.03, False)  # clear of the roundel's notch at the top
    o, fill = [], []

    def across(h):
        sp = _span(inside, h, 0.06, 0.45, True)
        return None if sp is None else sp[1] + tuck
    for h, name in ((t0 - 0.006, "grille_rim_t"), (b0 + 0.006, "grille_rim_b")):
        hw = across(h)
        if hw:
            for sx in (-1, 1):
                o.append(_bar(name, sx * (0.057 + hw) / 2, h - 0.006, h + 0.006, hw - 0.057, 0.012, "trim"))
            fill.append(_bar(name, 0, h - 0.006, h + 0.006, 0.118, 0.012, "trim"))
    depth, rise = 0.028, 0.028 * math.sin(LOUVRE)
    lo, hi, n = b0 + 0.012, t0 - 0.012, 5
    for k in range(n):
        hc = lo + (k + 0.5) * (hi - lo) / n
        hw = across(hc)
        if hw:
            for sx in (-1, 1):  # front edge half the rise below the slot's middle, so the slat reads centred
                xa, xb = sorted((sx * 0.057, sx * hw))
                o.append(_slat("grille_slat", xa, xb, hc - rise / 2, depth, 0.003))
            fill.append(_slat("grille_slat", -0.059, 0.059, hc - rise / 2, depth, 0.003))
    for x in (0.17, 0.31):
        sp = _span(inside, x, GR_BOT - 0.02, GR_TOP + 0.02, False)
        if sp:
            for sx in (-1, 1):
                o.append(_bar("grille_rib", sx * x, sp[0] - tuck, sp[1] + tuck, 0.004, 0.014, "trim", inset=0.016))
    sp = _span(inside, 0.0, GR_BOT - 0.02, GR_TOP + 0.02, False)
    # the plinth stands forward to the roundel's back plane (on the old slat face), so it stops at the top rim:
    # any higher would stand proud of the bonnet's lip
    plinth = _bar("grille_plinth", 0, sp[0] + 0.004, min(sp[1], t0) - 0.004, 0.118, 0.060, "trim",
                  inset=0.003 - FACE_BACK, bevel=0.012)
    print("[bf] grille opening h %.3f..%.3f at the centre, %d parts" % (sp[0], sp[1], len(o)), flush=True)
    return o, plinth, fill


def mesh_grille(bvh, pitch=0.021):
    """sport wire-mesh grille for the mod kit: a square mesh of thin bars across the whole opening (no roundel),
    full-width rims top and bottom, set as deep as the stock slats' front edge."""
    inside = _opening(bvh)
    tuck = 0.006
    b0, t0 = _span(inside, 0.2, GR_BOT - 0.03, GR_TOP + 0.03, False)

    def across(h):
        sp = _span(inside, h, 0.0, 0.45, True)
        return None if sp is None else sp[1] + tuck
    o = []
    for h in (t0 - 0.006, b0 + 0.006):
        hw = across(h)
        if hw:
            o.append(_bar("mesh_rim", 0, h - 0.006, h + 0.006, 2 * hw, 0.012, "trim"))
    lo, hi = b0 + 0.012, t0 - 0.012
    n = max(2, round((hi - lo) / pitch))
    for k in range(1, n):
        h = lo + k * (hi - lo) / n
        hw = across(h)
        if hw:
            o.append(_bar("mesh_h", 0, h - 0.0016, h + 0.0016, 2 * hw, 0.010, "gloss", inset=0.004))
    x = pitch / 2
    while x < 0.5:
        sp = _span(inside, x, GR_BOT - 0.02, GR_TOP + 0.02, False)
        if sp is None:
            break
        h0, h1 = max(sp[0] - tuck, b0), min(sp[1] + tuck, t0)
        for sx in (-1, 1):
            o.append(_bar("mesh_v", sx * x, h0, h1, 0.0032, 0.010, "gloss", inset=0.0045))
        x += pitch
    print("[bf] mesh grille: %d bars" % len(o), flush=True)
    return o


# the bumper skin rows just above and below the lower intakes (probed: every x 0.36..0.80 hits the skin there)
BUMP_TOP, BUMP_BOT = 0.505, 0.375
INTAKE_SEED = (0.58, 0.445)  # inside the right-hand intake; the bumper is symmetric


def _conform(ob, face, back, step_x=0.0):
    """bend a box built with its front at y = 0 onto the bumper: each vertex moves to face(|x|, h) - back. The
    face is linear in h, so only runs along x need cutting (every step_x) to follow the bumper's wrap."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    if step_x:
        lo, hi = min(v.co.x for v in bm.verts), max(v.co.x for v in bm.verts)
        x = lo + step_x
        while x < hi - 0.002:
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(x, 0, 0), plane_no=(1, 0, 0))
            x += step_x
    for v in bm.verts:
        v.co.y += face(abs(v.co.x), v.co.z - Z(0)) - back
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def intakes(bvh):
    """BF lower intakes, both sides: two louvred slats like the grille's and a recessed upright over a black backing,
    bent to the bumper's lean and wrap and clipped to its openings (bvh: bumper + chassis). Replaces the real van's
    three-slat vent and lamp blank."""
    from mathutils import Vector

    def hit_y(x, h):
        r = bvh.ray_cast(Vector((x, 2.6, Z(h))), Vector((0, -1, 0)), 1.0)
        return None if r[0] is None else r[0].y

    def inside(x, h):
        y = hit_y(x, h)
        return y is None or y < BAY_Y

    def face(x, h):
        x = min(x, 0.78)
        t = (h - BUMP_BOT) / (BUMP_TOP - BUMP_BOT)
        return hit_y(x, BUMP_BOT) * (1 - t) + hit_y(x, BUMP_TOP) * t

    def span(fixed, seed, lo, hi, along_x, step=0.002):
        test = (lambda v: inside(v, fixed)) if along_x else (lambda v: inside(fixed, v))
        if not test(seed):
            return None
        a = b = seed
        while b + step <= hi and test(b + step):
            b += step
        while a - step >= lo and test(a - step):
            a -= step
        return a, b

    sx0, sh0 = INTAKE_SEED
    x0, x1 = span(sh0, sx0, 0.40, 0.80, True)
    h0, h1 = span(sx0, sh0, 0.36, 0.53, False)
    tuck, front = 0.006, 0.012  # ends run under the opening's lip; the face sits behind the skin
    o = []
    def box(name, xa, xb, ha, hb, depth, back, mat, step_x=0.0, louvre=0.0):
        ob = G.rbox(name, sx * (xa + xb) / 2, -depth / 2, Z((ha + hb) / 2), xb - xa, depth, hb - ha, mat)
        for v in ob.data.vertices:  # louvre: the back edge rises (y < 0 behind the front)
            v.co.z -= math.tan(louvre) * v.co.y
        return _conform(ob, face, back, step_x)
    for sx in (-1, 1):  # box() reads this side
        o.append(box("intake_back", x0 - 0.010, x1 + 0.012, h0 - 0.012, h1 + 0.012, 0.004, front + 0.040, "rubber", 0.02))
        depth = 0.024
        for k in (1, 2):  # two louvred slats like the grille's
            h = h0 + k * (h1 - h0) / 3 - depth * math.sin(LOUVRE) / 2
            sp = span(h, sx0, 0.40, 0.80, True)
            if sp:
                # no tuck at the inner end: the divider there slopes back and would show it
                o.append(box("intake_slat", sp[0], sp[1] + tuck, h - 0.0015, h + 0.0015, depth, front, "trim", 0.02,
                             LOUVRE))
        xm = (x0 + x1) / 2
        sp = span(xm, sh0, 0.36, 0.53, False)
        if sp:  # one recessed upright holding them
            o.append(box("intake_rib", xm - 0.002, xm + 0.002, sp[0] - tuck, sp[1] + tuck, 0.012, front + 0.010, "trim"))
    print("[bf] intakes x %.3f..%.3f h %.3f..%.3f, %d parts" % (x0, x1, h0, h1, len(o)), flush=True)
    return o


# ------------------------------------------------------------------ headlamps
# inside the bought lamp's glass, a few mm in from its edges (probed: glass x 0.438..0.711, h 0.666..0.786); the
# indicator's own reflector and bulb sit beyond |x| 0.716 in the same part
HL_CELLS = ((0.509, 0.057, 0.040, 0.026), (0.636, 0.070, 0.045, 0.032))  # (centre x, half width, bowl r, depth):
HL_H, HL_HALF_H = 0.726, 0.050                                           # dipped inboard, main outboard
HL_INDICATOR_X = 0.716


def strip_headlamp(part):
    """drop the bought lamp's single reflector, bulb cup and bulb (its chrome and lit faces inside the glass)."""
    import bmesh
    names = [m.name.split(".")[0] if m else "" for m in part.data.materials]
    bm = bmesh.new()
    bm.from_mesh(part.data)
    gone = [f for f in bm.faces if names[f.material_index] in ("chrome", "lights")
            and abs(f.calc_center_median().x) < HL_INDICATOR_X]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(part.data)
    bm.free()
    return len(gone)


def _lamp_cell(name, R, depth, hw, hh, seg=32, rings=6):
    """one reflector cell in its own frame (x right, y out of the lamp, z up; rim plane y = 0): a chrome paraboloid
    bowl lit at its core, a chrome bulb shield, and a gloss-black bezel from the rim out to the cell's rectangle."""
    from mathutils import Vector
    v, f, fm = [(0.0, -depth, 0.0)], [], []
    ring = lambda i, k: 1 + (i - 1) * seg + k % seg
    for i in range(1, rings + 1):
        r = R * i / rings
        for k in range(seg):
            a = 2 * math.pi * k / seg
            v.append((r * math.cos(a), -depth * (1 - (r / R) ** 2), r * math.sin(a)))
    lit = rings // 2  # the inner half of the bowl glows
    for k in range(seg):
        f.append((0, ring(1, k), ring(1, k + 1)))
        fm.append(1)
    for i in range(1, rings):
        for k in range(seg):
            f.append((ring(i, k), ring(i + 1, k), ring(i + 1, k + 1), ring(i, k + 1)))
            fm.append(1 if i < lit else 0)
    o = len(v)  # bezel: rim ring out to the rectangle
    for k in range(seg):
        a = 2 * math.pi * k / seg
        c, s = math.cos(a), math.sin(a)
        t = min(hw / abs(c) if abs(c) > 1e-6 else 9, hh / abs(s) if abs(s) > 1e-6 else 9)
        v.append((t * c, 0.0, t * s))
    for k in range(seg):
        f.append((ring(rings, k), o + k, o + (k + 1) % seg, ring(rings, k + 1)))
        fm.append(2)
    o = len(v)  # shield: a small dome over the bulb, in front of the lit core
    rs, y0 = R * 0.26, -depth * 0.55
    v.append((0.0, y0 + rs * 0.7, 0.0))
    for j in (1, 2, 3):
        phi = math.pi / 2 * j / 3
        for k in range(seg // 2):
            a = 2 * math.pi * k / (seg // 2)
            v.append((rs * math.sin(phi) * math.cos(a), y0 + rs * 0.7 * math.cos(phi), rs * math.sin(phi) * math.sin(a)))
    sr = lambda j, k: o + 1 + (j - 1) * (seg // 2) + k % (seg // 2)
    for k in range(seg // 2):
        f.append((o, sr(1, k), sr(1, k + 1)))
        fm.append(0)
    for j in (1, 2):
        for k in range(seg // 2):
            f.append((sr(j, k), sr(j + 1, k), sr(j + 1, k + 1), sr(j, k + 1)))
            fm.append(0)
    ob = G.mesh_obj(name, v, f, mats=["chrome", "lights", "gloss"], face_mats=fm)
    G.orient_faces(ob, lambda c: Vector((0, 1, 0)))  # every face is seen through the glass
    return ob


def headlamp(bvh, sx):
    """BF twin-bowl headlamp internals for the lamp on side sx (bvh: the stripped lamp part, its glass first in
    line from ahead): a smaller dipped bowl inboard, the main bowl outboard, each square to the glass 10 mm
    behind it. Replaces the real van's single reflector."""
    from mathutils import Vector, Matrix

    def glass(x, h):
        r = bvh.ray_cast(Vector((x, 2.6, Z(h))), Vector((0, -1, 0)), 1.0)
        assert r[0] is not None, "no lamp glass at x %.3f h %.3f" % (x, h)
        return r[0]
    o = []
    for cx, hw, R, depth in HL_CELLS:
        x = sx * cx
        p0, px, pz = glass(x, HL_H), glass(x + 0.02, HL_H), glass(x, HL_H + 0.02)
        right = (px - p0).normalized()
        fwd = right.cross(pz - p0).normalized()
        if fwd.y < 0:
            fwd = -fwd
        up = right.cross(fwd)
        right = fwd.cross(up)
        M = Matrix((right, fwd, up)).transposed().to_4x4()
        M.translation = p0 - fwd * 0.010
        ob = _lamp_cell("hl_cell", R, depth, hw, HL_HALF_H)
        ob.data.transform(M)
        o.append(ob)
    return o


# ------------------------------------------------------------------ rear lamps
def lamp_dividers(lamps, bands, half=0.0022, lift=0.0012, depth=0.008, n=40):
    """gloss-black divider bars on the rear lamp lenses along the band cuts bisect_lamps made (lamps: the lamp
    bone parts), `lift` proud of the lens, so the BF lamp reads as separate chambers. One continuous bar per band and
    side, laid on the outermost lens by rays swept round the corner, with a `depth` return back into the lens: the
    lenses either side of a cut sit at different depths (the reversing lens bulges), and one quad per cut edge left
    stepped dashes there."""
    import bmesh, math
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    pts, vs, ps = {}, [], []
    for ob in lamps:
        me = ob.data
        lit = {i for i, m in enumerate(me.materials) if m and m.name.split(".")[0] == "lights"}
        k = len(vs)
        vs += [v.co.copy() for v in me.vertices]
        ps += [[k + i for i in p.vertices] for p in me.polygons if p.material_index in lit]
        bm = bmesh.new()
        bm.from_mesh(me)
        for e in bm.edges:
            if not any(g.material_index in lit for g in e.link_faces):
                continue
            for zb in bands:
                if all(abs(w.co.z - zb) < 1e-4 for w in e.verts):
                    for w in e.verts:
                        pts.setdefault((1 if w.co.x > 0 else -1, zb), []).append(w.co.copy())
        bm.free()
    bvh = BVHTree.FromPolygons(vs, ps)
    v, f = [], []
    for (s, zb), cut in sorted(pts.items()):
        P = Vector((s * (max(abs(c.x) for c in cut) - 0.15), min(c.y for c in cut) + 0.15, zb))  # inside the corner
        ang = [math.atan2(c.y - P.y, s * (c.x - P.x)) for c in cut]
        hits = []
        for i in range(n + 1):
            t = min(ang) + (max(ang) - min(ang)) * (0.002 + 0.996 * i / n)
            d = Vector((s * math.cos(t), math.sin(t), 0))
            h, _, _, _ = bvh.ray_cast(P + d * 0.6, -d)
            if h is not None:
                hits.append((d, (h - P).length))
        assert len(hits) > n // 2, ("lamp divider rays missed", s, zb, len(hits))
        # outer envelope (running max), then eased: where the hit jumps between the bulging reversing lens and the
        # flat lens the bar bridges the step instead of jogging
        win = lambda a, i, w: a[i - min(w, i, len(a) - 1 - i):i + min(w, i, len(a) - 1 - i) + 1]  # shrinks at the ends
        rmax = [max(r for _, r in win(hits, i, 3)) for i in range(len(hits))]
        rs = [sum(win(rmax, i, 2)) / len(win(rmax, i, 2)) for i in range(len(hits))]
        cs = [P + d * r for (d, _), r in zip(hits, rs)]
        z = Vector((0, 0, 1))
        rows = []
        for i, c in enumerate(cs):
            m = (cs[min(i + 1, len(cs) - 1)] - cs[max(i - 1, 0)]).cross(z).normalized()
            if m.dot(hits[i][0]) < 0:
                m = -m
            rows.append((c + m * lift, m))
        mid = len(rows) // 2
        if (rows[mid + 1][0] - rows[mid - 1][0]).cross(z).dot(rows[mid][1]) < 0:
            rows.reverse()  # sweep so that tangent x up = outward: front faces then wind outward
        k0 = len(v)
        for c, m in rows:  # A bottom front, B top front, C top back, D bottom back
            v += [c - z * half, c + z * half, c + z * half - m * depth, c - z * half - m * depth]
        for i in range(len(rows) - 1):
            A, B, C, D = (k0 + 4 * i + j for j in range(4))
            A2, B2, C2, D2 = (k0 + 4 * (i + 1) + j for j in range(4))
            f += [(A, A2, B2, B), (B, B2, C2, C), (D, D2, A2, A)]
        e = k0 + 4 * (len(rows) - 1)
        f += [(k0, k0 + 1, k0 + 2, k0 + 3), (e, e + 3, e + 2, e + 1)]
    print("[bf] rear lamp dividers: %d bars, %d faces" % (len(pts), len(f)), flush=True)
    return G.mesh_obj("lamp_divider", v, f, "gloss")


# ------------------------------------------------------------------ steering wheel

def steering_wheel(parts):
    """replace the bought wheel with a BF three-spoke wheel on the same centre, plane and rim size (so the bone
    still turns it true): a round-section rim, a rounded horn pad dished 8 mm behind the rim plane on the
    interior grain, and spokes at 3, 6 and 9 o'clock sloping up to the rim. The BF roundel goes on the pad later
    (interior.steering_badge)."""
    import numpy as np
    import bmesh
    from mathutils import Vector, Matrix
    sw = parts["steeringwheel"]
    P = np.array([v.co[:] for v in sw.data.vertices])
    c0 = P.mean(0)
    V = np.linalg.eigh(np.cov((P - c0).T))[1]
    n = Vector(V[:, 0]).normalized()
    if n.y > 0:
        n = -n  # toward the driver
    s1, s2 = (P - c0) @ V[:, 1], (P - c0) @ V[:, 2]
    c = Vector(c0 + V[:, 1] * (s1.max() + s1.min()) / 2 + V[:, 2] * (s2.max() + s2.min()) / 2)
    rel = P - np.array(c[:])
    ax = rel @ np.array(n[:])
    radial = np.linalg.norm(rel - np.outer(ax, np.array(n[:])), axis=1)
    r_out = float(radial.max())
    rim = radial > r_out - 0.03
    plane = float((ax[rim].max() + ax[rim].min()) / 2)
    mr = 0.0145
    R = r_out - mr
    print("[bf] steering wheel: centre %s normal %s rim r %.3f (outer %.3f) plane %+.3f" %
          (tuple(round(v, 3) for v in c), tuple(round(v, 3) for v in n), R, r_out, plane), flush=True)
    bm = bmesh.new()
    bm.from_mesh(sw.data)
    bmesh.ops.delete(bm, geom=bm.verts[:], context="VERTS")
    bm.to_mesh(sw.data)
    bm.free()

    # built facing -Y (driver at -y), rim plane y = 0
    bpy_torus = __import__("bpy").ops.mesh.primitive_torus_add
    bpy_torus(major_radius=R, minor_radius=mr, major_segments=48, minor_segments=10, rotation=(math.pi / 2, 0, 0))
    ring = __import__("bpy").context.active_object
    G.apply_tf(ring)
    ring.data.materials.append(G.MATS["fine"])
    pad_w, pad_h, pad_z, dish = 0.136, 0.104, -0.008, 0.008
    o = [ring, G.rbox("sw_pad", 0, dish + 0.020, pad_z, pad_w, 0.040, pad_h, "fine", bevel=0.016, segs=3)]  # one moulding with the rim

    def spoke(name, along, half_len_from, width, thick):
        """a flat spoke from the pad edge out along `along` (unit x or -z) to the rim, rising to its plane."""
        L = R - mr * 0.5 - half_len_from
        mid = half_len_from + L / 2
        if along == "x":
            ob = G.rbox(name, mid, 0, 0, L, thick, width, "fine", bevel=0.004)
        else:
            ob = G.rbox(name, 0, 0, -mid, width, thick, L, "fine", bevel=0.004)
        for v in ob.data.vertices:
            d = abs(v.co.x) if along == "x" else abs(v.co.z)
            t = min(max((d - half_len_from) / L, 0.0), 1.0)
            v.co.y += (dish + 0.018) * (1 - t)
        return ob
    o.append(spoke("sw_spoke", "x", pad_w / 2 - 0.01, 0.044, 0.013))
    left = spoke("sw_spoke", "x", pad_w / 2 - 0.01, 0.044, 0.013)
    left.data.transform(Matrix.Scale(-1, 4, (1, 0, 0)))
    left.data.flip_normals()
    o.append(left)
    bottom = spoke("sw_spoke", "z", pad_h / 2 - pad_z - 0.01, 0.036, 0.013)
    o.append(bottom)
    ob = G.join(o, "bf_wheel")
    G.smooth(ob, 40)
    q = Vector((0, -1, 0)).rotation_difference(n)
    frame = Matrix.Translation(c + n * plane) @ q.to_matrix().to_4x4()
    # the steeringwheel bone takes this frame (rig_export): GTA spins the wheel about the bone's local Y and vanilla
    # mod wheels (Benny's chistwheel_smod*) sit in its XZ plane centred on it
    sw["bone_matrix"] = [v for row in frame for v in row]
    ob.data.transform(frame)
    return ob


# ------------------------------------------------------------------ number plates
PLATE_W, PLATE_H = 0.3048 / D.EXPORT_SCALE, 0.1524 / D.EXPORT_SCALE  # GTA's 12 x 6 in plate once exported


def plate(part, centre, out, holder=False):
    """replace a bought EU-strip plate (part: plate_f / plate_r) with one GTA 2:1 plate whose face is a single quad:
    vehicle_licenseplate draws the plate art and the number across that face's UV 0..1 (rig_export.plate_uv), and
    the bought strip's 208 small triangles would each have got the whole plate. centre: the plate face's centre,
    out: +1 front / -1 rear. holder: a black plate holder behind it (the front one bridges the bumper slot)."""
    import bmesh
    from mathutils import Vector, Matrix
    bm = bmesh.new()
    bm.from_mesh(part.data)
    bmesh.ops.delete(bm, geom=bm.verts[:], context="VERTS")
    bm.to_mesh(part.data)
    bm.free()
    o = [G.rbox("plate", 0, -out * 0.002, 0, PLATE_W, 0.004, PLATE_H, "plate")]
    G.set_face_mat(o[0], lambda c, n: abs(n.y) < 0.9, "trim")
    if holder:
        o.append(G.rbox("plate_holder", 0, -out * 0.006, 0, PLATE_W + 0.016, 0.004, PLATE_H + 0.014, "trim", bevel=0.003))
    for ob in o:
        ob.data.transform(Matrix.Translation(Vector(centre)))
    return o


def fuel_flap(bvh):
    """9K / Inca fuel filler flap on the right-hand box side over the front of the rear arch (VW lists the filler-neck
    bracket as a right-hand part; the tank sits ahead of the rear axle on the right): a body-colour flap on a dark
    3 mm shut line, both following the skin."""
    from mathutils import Vector
    yc, hc, w, h, r = D.REAR_AXLE + 0.20, 0.95, 0.125, 0.105, 0.018
    loop = []
    for cu, cv, a0 in ((w / 2 - r, h / 2 - r, 0), (r - w / 2, h / 2 - r, 90), (r - w / 2, r - h / 2, 180), (w / 2 - r, r - h / 2, 270)):
        loop += [(cu + r * math.cos(math.radians(a0 + 22.5 * k)), cv + r * math.sin(math.radians(a0 + 22.5 * k))) for k in range(5)]

    def on_skin(u, v, off):
        loc, n, _, _ = bvh.ray_cast(Vector((1.2, yc + u, D.Z(hc + v))), Vector((-1, 0, 0)), 1.0)
        assert loc is not None, ("no right-hand box side for the fuel flap", u, v)
        return loc + (n if n.x > 0 else -n) * off

    o = []
    for name, mat, off, k in (("fuel_gap", "rubber", 0.0008, 1.0), ("fuel_flap", "paint", 0.0018, 1 - 0.006 / w)):
        verts = [on_skin(0, 0, off)] + [on_skin(u * k, v * k, off) for u, v in loop]
        ob = G.mesh_obj(name, verts, [(0, i + 1, (i + 1) % len(loop) + 1) for i in range(len(loop))], mat)
        G.orient_faces(ob, lambda c: Vector((1, 0, 0)))
        o.append(ob)
    return o


def _opening_seal(ch, dr, ax, s, inner, mid, name):
    """black bulb seal round a door opening, on the chassis so it stays put when the door opens. ax: the axis the
    door faces along (0 x, 1 y), s: its outward sign, inner: a depth coordinate inside the body, mid: a 2D point
    (other horizontal axis, z) inside the opening. The opening is traced looking along ax: where a ray through the
    closed door finds no body within 14 cm. The seal runs round that outline tucked 3 mm under the door's inner
    face: a rubber lip round the closed door from inside, a black edge round the opening with the door open."""
    from mathutils import Vector
    from mathutils.kdtree import KDTree
    prof = [(0.010, -0.002), (0.000, -0.006), (-0.007, -0.003), (-0.008, 0.005), (-0.003, 0.010), (0.010, 0.010)]

    def pt(d, p):
        return Vector((d, p.x, p.y)) if ax == 0 else Vector((p.x, d, p.y))

    def depth(t, p, inside=False):
        o, d = (pt(inner, p), s) if inside else (pt(s * 3.5, p), -s)
        loc = t.ray_cast(o, pt(d, Vector((0, 0))), 4.0)[0]
        return None if loc is None else abs(loc[ax])

    def is_open(p):
        # the door ray may slip through a shut gap (e.g. between the barn doors): look 6 mm either side too
        d = next((d for d in (depth(dr, p + Vector((o, 0))) for o in (0.0, 0.006, -0.006)) if d is not None), None)
        c = depth(ch, p)
        return d is not None and (c is None or c < d - 0.14)

    assert is_open(mid), ("door opening centre is not open", name)
    loop = []
    for k in range(360):
        v = Vector((math.cos(math.radians(k)), math.sin(math.radians(k))))
        r = 0.0
        while is_open(mid + v * (r + 0.004)):
            r += 0.004
            assert r < 1.5, ("door opening never closes", name, k)
        lo, hi = r, r + 0.004
        for _ in range(6):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if is_open(mid + v * m) else (lo, m)
        loop.append(mid + v * lo)
    for _ in range(4):
        loop = [(loop[i - 1] + 2 * loop[i] + loop[(i + 1) % 360]) / 4 for i in range(360)]
    # resample every ~2 cm
    cum = [0.0]
    for i in range(360):
        cum.append(cum[-1] + (loop[(i + 1) % 360] - loop[i]).length)
    n = round(cum[-1] / 0.02)
    pts, j = [], 0
    for k in range(n):
        t = cum[-1] * k / n
        while cum[j + 1] < t:
            j += 1
        f = (t - cum[j]) / (cum[j + 1] - cum[j])
        pts.append(loop[j].lerp(loop[(j + 1) % 360], f))
    outw = []
    for i, p in enumerate(pts):
        tg = (pts[(i + 1) % n] - pts[i - 1]).normalized()
        m = Vector((tg.y, -tg.x))
        outw.append(m if m.dot(p - mid) > 0 else -m)
    # the door's inner face just inside the outline; median then smooth to shed hits on edge returns
    dx = [depth(dr, p - m * 0.008, inside=True) for p, m in zip(pts, outw)]
    assert sum(d is None for d in dx) < n // 10, ("door inner face missing round the opening", name)
    fill = sorted(d for d in dx if d is not None)[len(dx) // 2]
    dx = [d if d is not None else fill for d in dx]
    dx = [sorted(dx[(i + k) % n] for k in range(-3, 4))[3] for i in range(n)]
    for _ in range(6):
        dx = [(dx[i - 1] + 2 * dx[i] + dx[(i + 1) % n]) / 4 for i in range(n)]
    # never proud of the body: the bulb (3 mm past the door's inner face) stays 2 mm under the chassis surface over
    # the lip. At the right barn door's top corner it stood 1-4 mm out through the D-pillar skin: ragged black flakes
    skin = [min((d for d in (depth(ch, p + m * u) for u in (0.004, 0.010)) if d is not None), default=9.0)
            for p, m in zip(pts, outw)]
    dx = [c - 0.005 if d - 0.03 < c - 0.005 < d else d for d, c in zip(dx, skin)]  # skin within 3 cm, not the far wall
    centre = [pt(s * (dx[i] - 0.003), p) for i, p in enumerate(pts)]
    core = KDTree(n)
    for i, c in enumerate(centre):
        core.insert(c, i)
    core.balance()
    # stations only where the line bends: within 1 mm of the 2 cm samples, at most 12 cm apart (5.9k -> ~2k tris)
    keep = G.simplify_loop(centre, 0.001, 6)
    verts = []
    for i in keep:
        verts += [pt(s * (dx[i] - 0.003 - w), pts[i] + outw[i] * u) for u, w in prof]
    k, n = len(prof), len(keep)
    faces = [(k * i + a, k * ((i + 1) % n) + a, k * ((i + 1) % n) + a + 1, k * i + a + 1)
             for i in range(n) for a in range(k - 1)]
    ob = G.mesh_obj(name, verts, faces, "rubber")
    G.orient_faces(ob, lambda c: c - core.find(c)[0])
    return ob


def door_seals(parts):
    """seals round both cab door openings and the rear barn-door opening (see _opening_seal)."""
    from mathutils import Vector
    ch = G.bvh_of([parts["chassis"]])
    o = [_opening_seal(ch, G.bvh_of([parts[d], parts[w]]), 0, s, 0.0, Vector((0.35, 0.35)), "door_seal")
         for s, d, w in ((-1, "door_dside_f", "window_lf"), (1, "door_pside_f", "window_rf"))]
    rear = G.bvh_of([parts[n] for n in ("door_dside_r", "door_pside_r", "window_lr", "window_rr")])
    o.append(_opening_seal(ch, rear, 1, -1, -1.6, Vector((0.0, 0.55)), "rear_seal"))
    return o


def glass_channels(parts):
    """black rubber glass run channel round each cab door window (front, top and rear edges; the belt seal is the
    bottom): a U-section the glass edge sits in, a 9 mm lip over the glass (the frame opening meets the glass edge) and 14 mm into the frame, both faces.
    On the door, so it opens with it; the glass can still wind down through it. Returns {door part: [obj]}."""
    import bmesh
    from mathutils import Vector
    out = {}
    for door, win in (("door_dside_f", "window_lf"), ("door_pside_f", "window_rf")):
        o = parts[win]
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.transform(o.matrix_world)
        bm.normal_update()
        edges = [e for e in bm.edges if e.is_boundary]
        nxt = {}
        for e in edges:
            a, b = e.verts
            nxt.setdefault(a, []).append(b)
            nxt.setdefault(b, []).append(a)
        loop, prev = [edges[0].verts[0]], None
        while True:  # walk the boundary
            cur = loop[-1]
            n = next(v for v in nxt[cur] if v is not prev)
            if n is loop[0]:
                break
            prev = cur
            loop.append(n)
        assert len(loop) == len(edges), ("glass has more than one boundary loop", win)
        side = 1 if o.matrix_world.translation.x + sum(v.co.x for v in loop) > 0 else -1
        normal = {v: (v.normal if v.normal.x * side > 0 else -v.normal).normalized() for v in loop}
        lo = min(v.co.z for v in loop)
        low = [v.co.z < lo + 0.006 for v in loop]
        # start just after the run of belt-line points, keep that run's two ends (the bottom corners)
        i0 = next(i for i in range(len(loop)) if low[i] and not low[(i + 1) % len(loop)])
        ring = loop[i0:] + loop[:i0]
        assert low.count(True) >= 2, ("no belt-line edge on the glass", win)
        keep = [ring[0]] + [v for v in ring[1:] if v.co.z >= lo + 0.006] + \
            [next(v for v in ring[1:] if v.co.z < lo + 0.006)]  # corner A, round the top, corner B
        pts = [v.co.copy() for v in keep]
        nrm = [normal[v] for v in keep]
        sel = G.simplify_loop(pts, 0.0007, 8, closed=False)  # glass edge points only where it bends
        pts, nrm = [pts[i] for i in sel], [nrm[i] for i in sel]
        c = sum(pts, Vector()) / len(pts)
        verts = []
        for i, (p, nn) in enumerate(zip(pts, nrm)):
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            m = t.cross(nn).normalized()
            if m.dot(p - c) < 0:
                m = -m
            verts += [p + m * u + nn * w for u, w in ((-0.009, 0.004), (0.014, 0.004), (0.014, -0.006), (-0.009, -0.006))]
        n = len(pts)
        faces = [(4 * i + a, 4 * (i + 1) + a, 4 * (i + 1) + (a + 1) % 4, 4 * i + (a + 1) % 4) for i in range(n - 1) for a in range(4)]
        faces += [(0, 1, 2, 3), (4 * n - 1, 4 * n - 2, 4 * n - 3, 4 * n - 4)]
        ob = G.mesh_obj("glass_channel", verts, faces, "rubber")
        G.fix_normals(ob)
        bm.free()
        out[door] = [ob]
    return out


def door_jambs(parts):
    """what shows in a cab door opening with the door open, per side: a painted shut panel over the slot in the
    hinge pillar (|x| 0.78-0.84, h 0.39-1.04: the bought shell is see-through there), two hinges (body leaf +
    knuckle on the pillar near the door bone's axis at |x| 0.85, y 0.88; door leaf on the door's front face
    y 0.855) and a striker on the B-pillar shut face (y -0.14). Returns (chassis objects, {door part: objects})."""
    import interior as INT
    from mathutils import Vector
    body, doors = [], {}
    for s, door in ((-1, "door_dside_f"), (1, "door_pside_f")):
        outline = [(0.850, -0.165), (0.772, -0.165), (0.772, 0.49), (0.805, 0.49), (0.850, 0.37)]
        panel = G.mesh_obj("hinge_panel", [(s * x, 0.868, z) for x, z in outline], [tuple(range(len(outline)))], "paint")
        G.orient_faces(panel, lambda c: Vector((0, -1, 0)))
        body.append(INT.two_sided(panel, 0.003))
        doors[door] = []
        for z in (0.02, 0.30):
            body += [INT.box("hinge_leaf", (s * 0.815, 0.8645, z), (0.040, 0.005, 0.055), "paint", bevel=0.002),
                     INT.cyl("hinge_knuckle", (s * 0.842, 0.870, z), 0.0065, 0.060, "z", "exhaust", 12),
                     INT.cyl("hinge_bolt", (s * 0.805, 0.8615, z + 0.014), 0.005, 0.003, "y", "exhaust", 8),
                     INT.cyl("hinge_bolt", (s * 0.805, 0.8615, z - 0.014), 0.005, 0.003, "y", "exhaust", 8)]
            doors[door] += [INT.box("hinge_leaf", (s * 0.818, 0.857, z), (0.040, 0.004, 0.048), "paint", bevel=0.0015)]
        zs = 0.33
        body += [INT.box("striker_plate", (s * 0.822, -0.1385, zs), (0.028, 0.004, 0.055), "chrome", bevel=0.002)]
        body += [INT.cyl("striker_leg", (s * 0.822, -0.1315, zs + dz), 0.0035, 0.012, "y", "chrome", 8) for dz in (-0.011, 0.011)]
        body += [INT.cyl("striker_bar", (s * 0.822, -0.1255, zs), 0.0035, 0.026, "z", "chrome", 8)]
    return body, doors


def rear_hinges(parts):
    """barn-door hinges (user, in game 2026-12-13: open, the doors hung on nothing). The doors swing on a vertical
    axis 2-3.5 cm behind the skin at the D-pillar split (rig_export: |x| REAR_DOOR_W, y TAIL_Y - 0.02), so these are
    the outside van kind: a leaf on the pillar skin and one on the door skin, each necked back to a split knuckle on
    that axis (pillar half below, door half above: coaxial, so they stay joined at any opening). Two per door, in the
    clear bands between the bumper top (h 0.576) and the lamps (h 0.653-0.997) and just above the lamps. Body colour
    leaves, dark knuckles and bolts, as the cab door hinges. Returns (chassis objects, {door part: objects})."""
    import interior as INT
    from mathutils import Vector
    ax, ay = D.REAR_DOOR_W, D.TAIL_Y - 0.02
    cb = G.bvh_of([parts["chassis"]])
    body, doors = [], {}
    for s, door in ((-1, "door_dside_r"), (1, "door_pside_r")):
        db = G.bvh_of([parts[door]])
        doors[door] = []
        for h, hh in ((0.617, 0.026), (1.045, 0.030)):
            z = Z(h)

            def skin(bvh, x):
                hit = bvh.ray_cast(Vector((s * x, ay - 0.3, z)), Vector((0, 1, 0)), 0.5)[0]
                assert hit is not None and ay < hit.y < ay + 0.05, ("rear hinge: skin not found", door, x, h)
                return hit.y

            for side, sk, leaf in ((1, skin(cb, ax + 0.03), body), (-1, skin(db, ax - 0.035), doors[door])):
                xo = lambda d: s * (ax + side * d)  # d metres from the axis: outboard on the pillar, inboard on the door
                leaf += [INT.box("rhinge_leaf", (xo(0.037), sk - 0.0015, z), (0.058, 0.005, 2 * hh), "paint", bevel=0.0015),
                         INT.box("rhinge_neck", (xo(0.009), (ay + sk) / 2 - 0.001, z), (0.014, sk - ay - 0.002, 2 * hh), "paint",
                                 bevel=0.0015)]
                leaf += [INT.cyl("rhinge_bolt", (xo(d), sk - 0.0055, z), 0.0045, 0.003, "y", "exhaust", 8) for d in (0.028, 0.052)]
                # pillar half of the knuckle below the centre, door half above
                leaf.append(INT.cyl("rhinge_knuckle", (s * ax, ay, z - side * hh / 2), 0.009, hh - 0.001, "z", "exhaust", 12))
            body += [INT.cyl("rhinge_pin", (s * ax, ay, z + dz), 0.0045, 0.004, "z", "exhaust", 8) for dz in (-hh - 0.002, hh + 0.002)]
    return body, doors


def cab_box_seam(bvh):
    """black sealer bead in the crease where the cab roof runs into the box's sloping front face (y ~-0.28),
    joining the dark joint strips already on the box's front corners."""
    from mathutils import Vector
    pts = []
    for i in range(57):
        x = -0.56 + 0.02 * i
        hs = []
        for k in range(90):
            y = -0.18 - 0.002 * k
            loc = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0, 0, -1)), 3.0)[0]
            hs.append((y, loc.z if loc else -9.0))
        if hs[0][1] < 0.9:  # off the cab roof
            continue
        # the crease: the first sample after which the surface climbs steeper than 1:1
        for (y0, h0), (y1, h1) in zip(hs, hs[1:]):
            if h1 - h0 > 0.002:
                pts.append(Vector((x, y0, h0)))
                break
    assert len(pts) > 40, ("cab roof to box crease not found", len(pts))
    for _ in range(4):  # the crease is found on a 2 mm grid over a faceted skin: iron out the steps
        pts = [pts[0]] + [(a + 2 * b + c) / 4 for a, b, c in zip(pts, pts[1:], pts[2:])] + [pts[-1]]
    bis = Vector((0, 0.6, 0.8))  # into the concave corner between the roof (+z) and the box front (+y, +z)
    rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        u = bis - t * bis.dot(t)
        u.normalize()
        w = t.cross(u)
        c = p + bis * 0.0025
        rings.append([c + (u * math.cos(a) + w * math.sin(a)) * 0.003 for a in (2 * math.pi * j / 8 for j in range(8))])
    return G.rings_to_obj("cab_box_seam", rings, True, "rubber", cap_front=True, cap_rear=True)


def shut_gaps(parts, gap=0.015):
    """vanilla puts door shut faces on vehicle_generic_doorshut: give the "shut" material to every painted face that
    looks across a gap of at most `gap` at a neighbouring panel (door edge returns, the body's flanges round the
    openings, the sill under the doors), so shut lines read dark instead of as lit white hairlines."""
    import interior as INT
    from mathutils import Vector
    movers = ["door_dside_f", "door_pside_f", "door_dside_r", "door_pside_r", "bonnet"]
    pairs = [(m, ["chassis"] + [o for o in movers if o != m and o.endswith("_r") and m.endswith("_r")]) for m in movers]
    pairs.append(("chassis", movers))
    counts = {}
    for name, others in pairs:
        ob = parts[name]
        bvh = G.bvh_of([parts[o] for o in others])
        me, mw = ob.data, ob.matrix_world
        nm = mw.to_3x3().inverted().transposed()
        mats = [m.name.split(".")[0] if m else "" for m in me.materials]
        hits = []
        for p in me.polygons:
            if mats[p.material_index] != "paint":
                continue
            n = (nm @ p.normal).normalized()
            c = mw @ p.center
            if bvh.ray_cast(c + n * 0.0005, n, gap)[0] is not None:
                hits.append(p)
        INT.set_mat(me, hits, "shut")
        counts[name] = len(hits)
    return counts


def washer_jets(bonnet):
    """twin windscreen washer jets near the bonnet's rear edge, black nozzles aimed at the screen (part of the bonnet,
    so they lift with it)."""
    import interior as INT
    y_rear = min((bonnet.matrix_world @ v.co).y for v in bonnet.data.vertices)
    bvh = G.bvh_of([bonnet])
    o = []
    for x in (-0.30, 0.30):
        y = y_rear  # the bonnet's min y is a hinge tab: walk forward to the skin's rear edge, then 6 cm in
        while INT.hit(bvh, (x, y, 2.0), (0, 0, -1))[0] is None:
            y += 0.01
            assert y < y_rear + 0.5, ("no bonnet skin for the washer jet", x)
        loc, n = INT.hit(bvh, (x, y + 0.06, 2.0), (0, 0, -1))
        o.append(INT.face_to(INT.lbox("washer_jet", (0.020, 0.009, 0.028), "gloss", y=-0.009, bevel=0.004), n, loc))
        o.append(INT.face_to(G.cylinder("washer_nozzle", (0, -0.006, -0.013), 0.003, 0.004, "z", "gloss", 8), n, loc))
    return o


def rear_wiper(door, glass):
    """rear wiper on the wide door (both real glazed-door 9K photos have one; static, GTA has no wiper anims): pivot
    boss on the skin under the glass ~60% across, satin-black arm raked up toward the hinge side, blade parked on the
    glass along its visible bottom edge."""
    import interior as INT
    bd, bg = G.bvh_of([door]), G.bvh_of([glass])
    gx = [(glass.matrix_world @ v.co).x for v in glass.data.vertices]
    xp = min(gx) + 0.62 * (max(gx) - min(gx))

    def glass_at(x, z):  # glass y where it is the first thing seen from behind (not hidden by the door's frame)
        g, d = INT.hit(bg, (x, -3.0, z), (0, 1, 0))[0], INT.hit(bd, (x, -3.0, z), (0, 1, 0))[0]
        return g.y if g is not None and (d is None or d.y > g.y) else None

    zg = next((z for z in (Z(0.9) + 0.002 * k for k in range(150)) if glass_at(xp, z) is not None), None)
    assert zg is not None, "no rear glass to park the wiper on"
    zb = zg + 0.013  # blade centre line, just above the seal
    xl = next((x for x in (xp - 0.002 * k for k in range(400)) if glass_at(x, zb) is None), None)
    assert xl is not None, "rear glass has no hinge-side edge"
    B = 0.28
    xc, yg = xl + 0.02 + B / 2, glass_at(xl + 0.02 + B / 2, zb)
    zp = zg - 0.026
    d = INT.hit(bd, (xp, -3.0, zp), (0, 1, 0))[0]
    assert d is not None, "no door skin under the rear glass"
    yd, ya = d.y, d.y - 0.0235  # skin; arm centre line, in front of the boss
    dx, dz = xp - xc, zb - zp
    o = [G.cylinder("rwiper_boss", (xp, yd - 0.007, zp), 0.016, 0.016, "y", "fine", 16),
         G.cylinder("rwiper_cap", (xp, yd - 0.019, zp), 0.011, 0.008, "y", "fine", 16),
         INT.placed(G.rbox("rwiper_arm", 0, 0, 0, math.hypot(dx, dz), 0.007, 0.012, "fine", bevel=0.002),
                    ((xp + xc) / 2, ya, (zp + zb) / 2), (0, math.atan2(dz, dx), 0)),
         G.rbox("rwiper_clip", xc, (yg - 0.010 + ya - 0.0035) / 2, zb, 0.035, (yg - 0.010) - (ya - 0.0035), 0.014, "fine",
                bevel=0.002),
         G.rbox("rwiper_spine", xc, yg - 0.014, zb, B - 0.01, 0.008, 0.010, "fine", bevel=0.002),
         G.rbox("rwiper_rubber", xc, yg - 0.005, zb - 0.001, B, 0.010, 0.006, "rubber")]
    # motor inside, on the back of the skin between the lining's top and the glass (single skin there, seen from the
    # load area): black gearbox housing on the spindle, motor can off to the split side
    zm = zg - 0.040
    i = INT.hit(bd, (xp, -1.5, zm), (0, -1, 0))[0]
    assert i is not None, "no door skin behind the wiper spindle"
    o += [G.rbox("rwiper_gearbox", xp, i.y + 0.0215, zm, 0.075, 0.040, 0.064, "fine", bevel=0.008),
          G.cylinder("rwiper_motor", (xp + 0.075, i.y + 0.024, zm - 0.004), 0.022, 0.08, "x", "fine", 14)]
    return o


def lamp_pillar_fill():
    """the bought D-pillars are open between the rear-door seal and the load-area pillar trim, so the tail lamps' chrome
    reflector backs (x +-0.69..0.71, y -2.11..-2.13, h 0.65-1.0) show from inside the load area, with the doors shut
    and open. A painted closing panel just inboard of each lamp (inside the shut door's volume, so only the slot
    shows), as the real pillar's inner skin, and a plate over the lamp's back (its deeper chrome showed past the
    panel's front edge)."""
    return [G.rbox(n, s * x, y, Z(0.825), w, d, 0.36, "shut") for s in (-1, 1)
            for n, x, y, w, d in (("dpillar_fill", 0.6685, -2.065, 0.003, 0.140), ("lamp_back", 0.752, -1.9935, 0.166, 0.003))]
