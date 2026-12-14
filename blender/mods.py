"""Mod-shop parts for the Kaddi (docs/mods.md). Each mod is a list of meshes in model space (+Y forward, Z(h) = h -
0.55, before the 0.956 true-scale), joined into one object `mod_<id>` carrying its carcols slot, attach bone and
shop label as custom properties. rig_export.py exports each one as its own bfkaddi_<id>.yft.

All measurements are probed off the built body so the parts sit on it, not guessed.
"""
import json
import math
import os
import sys
import bmesh
import bpy
from mathutils import Matrix, Vector
import geom as G
import dims as D
import underbody as UB
import pressings as PRS
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "parts", "props"))
import cargo as CARGO  # parts/props (git submodule parts/: cuppacodes/vehicle-parts)
import fittings as FIT

Z = D.Z
PRE = {}  # pieces import_bought makes while it still can (e.g. the grille's centre run, before the grille is joined)


def tube(name, pts, r, mat, sides=10, per_seg=6):
    """smooth round tube through (x, y, h) points (Catmull-Rom), capped."""
    c = [Vector(p) for p in G.sample_curve([UB.P(p) for p in pts], per_seg)] if len(pts) > 2 else \
        [Vector(UB.P(pts[0])), Vector(UB.P(pts[1]))]
    rings = []
    for i, p in enumerate(c):
        t = (c[min(i + 1, len(c) - 1)] - c[max(i - 1, 0)]).normalized()
        u = t.cross(Vector((0, 0, 1))) if abs(t.z) < 0.9 else t.cross(Vector((1, 0, 0)))
        u.normalize()
        w = t.cross(u)
        rings.append([p + (u * math.cos(a) + w * math.sin(a)) * r for a in (2 * math.pi * k / sides for k in range(sides))])
    return G.rings_to_obj(name, rings, True, mat, cap_front=True, cap_rear=True)


def box(name, c, s, mat, bevel=0.0):
    """box centred at (x, y, h) with size s."""
    return G.rbox(name, c[0], c[1], Z(c[2]), s[0], s[1], s[2], mat, bevel=bevel)


def ray(bvh, o, d, dist=6.0):
    h = bvh.ray_cast(Vector(o), Vector(d).normalized(), dist)
    return h[0]


def conform(ob, bvh, below, sink):
    """drop each vertex of ob under height `below` by the roof's fall at its own (x, y): the lowest one lands `sink`
    under the outer skin there. Flat pads and bases follow the curved roof instead of cutting through its 9 mm skin
    into the load area where it falls away (1.82 -> 1.76 over the last 8 cm to the edge)."""
    me = ob.data
    low = [v for v in me.vertices if v.co.z < Z(below)]
    z0 = min(v.co.z for v in low)
    for v in low:
        hit = ray(bvh, (v.co.x, v.co.y, 3.0), (0, 0, -1))
        assert hit and hit.z - D.GROUND > 1.5, (ob.name, tuple(v.co))
        v.co.z += hit.z - sink - z0
    return ob


# ------------------------------------------------------------------ front

def bumper_verts(parts):
    o = parts["bumper_f"]
    return [o.matrix_world @ v.co for v in o.data.vertices]


def utility_bumper(parts, name):
    """base-spec bumper: a copy of the stock one in unpainted textured black (the mod hides the stock bumper, and
    with it the front plate, which rig_export merges into bumper_f, so that comes along)."""
    out = []
    for n in (name, "misc_k", "misc_e") if name == "bumper_f" else (name,):  # the holder + plate, children of bumper_f
        o = G.copy_obj(parts[n])
        for i, m in enumerate(o.data.materials):
            if m and m.name.split(".")[0] == "paint":
                o.data.materials[i] = G.MATS["trim"]
        out.append(o)
    return out


def sport_bumper(parts):
    """sport bumper: the stock one with the outer intakes' slats out and a round fog lamp (driving-lamp style, 48 mm)
    in each opening, its glass on the slats' front plane. Hides the stock bumper; the front plate comes along, as with
    the utility bumper."""
    out = [G.copy_obj(parts[n]) for n in ("bumper_f", "misc_k", "misc_e")]
    me = out[0].data
    trim = {i for i, m in enumerate(me.materials) if m and m.name.split(".")[0] == "trim"}
    slats = [p.index for p in me.polygons if p.material_index in trim and abs(p.center.x) > 0.40]
    cs = [me.polygons[i].center.copy() for i in slats]
    h = (min(c.z for c in cs) + max(c.z for c in cs)) / 2 - D.GROUND
    bones = {}
    for s, lid in ((-1, 1), (1, 2)):
        y = max(c.y for c in cs if abs(c.x - s * 0.58) < 0.03)
        out += spot_lamp((s * 0.58, y, h), 0.048, lid=lid)
        bones.update(light_bone(lid, (s * 0.58, y + 0.005, h)))
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in slats], context="FACES")
    bm.to_mesh(me)
    bm.free()
    return out, bones


def plate_delete(parts):
    """Front Plate Delete (PLTVANITY; hides misc_e, the plate, and misc_k, its holder): the bare bumper with the
    holder's two screw holes plugged with black plastic caps."""
    bvh = G.bvh_of([parts["bumper_f"]])
    o = []
    for x in (-0.10, 0.10):
        hit = ray(bvh, (x, 2.6, Z(0.565)), (0, -1, 0))
        assert hit and hit.y > 2.18, ("plate delete: bumper face not found", x, hit)
        o.append(soft(G.cylinder("plate_plug", (x, hit.y + 0.0012, hit.z), 0.005, 0.0024, "y", "rubber", 12)))
    return o


def bonnet_bra(parts, depth=0.24):
    """black vinyl nose cover: the bonnet's painted skin over its front `depth` m and round the leading edge, lifted
    4 mm off it and given a 2.5 mm thickness so the hem shows."""
    import bmesh
    o = G.copy_obj(parts["bonnet"])
    me = o.data
    paint = {i for i, m in enumerate(me.materials) if m and m.name.split(".")[0] == "paint"}
    assert o.matrix_world == Matrix.Identity(4)
    y_front = max(v.co.y for v in me.vertices)
    bm = bmesh.new()
    bm.from_mesh(me)
    keep = lambda f: f.material_index in paint and f.calc_center_median().y > y_front - depth - 0.08 and \
        (f.normal.z > 0.15 or f.normal.y > 0.3)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(f)], context="FACES")
    # a clean straight hem across the bonnet rather than the triangles' sawtooth
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, y_front - depth, 0),
                           plane_no=(0, 1, 0), clear_inner=True)
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * 0.004
    bm.to_mesh(me)
    bm.free()
    me.materials.clear()
    me.materials.append(G.MATS["trim"])
    m = o.modifiers.new("thick", "SOLIDIFY")
    m.thickness, m.offset = 0.0025, 1.0
    G.select_only([o])
    bpy.ops.object.modifier_apply(modifier=m.name)
    return [o]


def smooth_bonnet(parts):
    """the bonnet without its washer jets (gloss, by the scuttle at x +-0.30): a copy that hides the stock one, as
    vanilla bonnet mods do."""
    o = G.copy_obj(parts["bonnet"])
    me = o.data
    gloss = {i for i, m in enumerate(me.materials) if m and m.name.split(".")[0] == "gloss"}
    bm = bmesh.new()
    bm.from_mesh(me)
    jets = [f for f in bm.faces if f.material_index in gloss and 0.28 < abs(f.calc_center_median().x) < 0.32
            and 1.20 < f.calc_center_median().y < 1.25]
    assert all(sum(1 for f in jets if f.calc_center_median().x * s > 0) > 20 for s in (-1, 1)), len(jets)
    bmesh.ops.delete(bm, geom=jets, context="FACES")
    bm.to_mesh(me)
    bm.free()
    return [o]


def eyebrows(parts):
    """paintable 'bad-boy' lids over the headlamps: a 4 mm shell 4 mm proud of the lens, hung from the bonnet's
    edge, 46 mm deep at the outer end tapering to 20 mm by the grille."""
    o = []
    for n in ("headlight_l", "headlight_r"):
        lamp = parts[n]
        bvh = G.bvh_of([lamp])
        xs = [(lamp.matrix_world @ v.co).x for v in lamp.data.vertices]
        x_in, x_out = (max(xs), min(xs)) if min(xs) < 0 else (min(xs), max(xs))
        bon = [parts["bonnet"].matrix_world @ v.co for v in parts["bonnet"].data.vertices]

        def lens_y(x, h):
            hit = ray(bvh, (x, 3.0, Z(h)), (0, -1, 0))
            return hit.y if hit else None
        rings = []
        for i in range(15):
            t = i / 14
            x = x_in + (x_out - x_in) * (0.03 + 0.83 * t)  # clear of the corner where the lens wraps round
            # the bonnet's front edge overhangs the lamp top: hang the lid from just under it
            edge = min((v.z for v in bon if abs(v.x - x) < 0.02 and v.y > 1.90), default=Z(0.785)) - D.GROUND
            top = min(edge - 0.002, 0.783)
            hgt = 0.020 + 0.026 * t ** 1.2  # a third of the lamp at the outer end
            ring = []
            for h in (top, top - hgt):
                y = lens_y(x, h)
                if y is not None:
                    ring.append((Vector((x, y + 0.004, Z(h))), Vector((x, y + 0.008, Z(h)))))
            if len(ring) < 2:  # past the lamp's end (the old fallback kinked the lid forward into a tab there)
                continue
            (tb, tf), (bb, bf) = ring
            rings.append([tb + Vector((0, -0.006, 0)), tf, bf, bb])
        o.append(G.rings_to_obj("eyebrow", rings, True, "paint", cap_front=True, cap_rear=True))
    return o


def front_lip(parts):
    """thin black cup splitter under the front bumper, following its lower edge in plan and poking out 3 cm."""
    vs = bumper_verts(parts)
    pts = []  # (x, front y of the bottom edge, bottom z) per x: the bumper bottom rises towards the corners
    for i in range(-19, 20):
        x = 0.74 * i / 19
        near = [v for v in vs if abs(v.x - x) < 0.03]
        if near:
            zb = min(v.z for v in near)
            pts.append([x, max(v.y for v in near if v.z < zb + 0.02), zb])
    for _ in range(3):  # smooth the outline: bumper vertices are uneven
        pts = [pts[0]] + [[p[0]] + [(a[k] + p[k] + b[k]) / 3 for k in (1, 2)] for a, p, b in zip(pts, pts[1:], pts[2:])] + [pts[-1]]
    rings = [[Vector((x, y - 0.10, z + 0.004)), Vector((x, y + 0.025, z + 0.001)), Vector((x, y + 0.028, z - 0.012)),
              Vector((x, y - 0.10, z - 0.010))] for x, y, z in pts]
    return [G.rings_to_obj("lip", rings, True, "trim", cap_front=True, cap_rear=True)]


def face_y(parts, x, h, dx=0.03, dh=0.03):
    """front-most bumper y near (x, h), from the bumper's own vertices (rays fall through the intakes)."""
    ys = [v.y for v in bumper_verts(parts) if abs(v.x - x) < dx and abs(v.z - Z(h)) < dh]
    return max(ys)


def nudge_bar(parts):
    """90s tubular A-bar: a chrome hoop from two bumper mounts, a lower cross tube under the plate."""
    o = []
    yf = face_y(parts, 0.34, 0.50)  # solid bumper face above the side intakes
    y = yf + 0.11
    r = 0.024
    hoop = [(-0.34, yf - 0.01, 0.50), (-0.34, yf + 0.06, 0.50), (-0.34, y, 0.54), (-0.33, y + 0.005, 0.62),
            (-0.26, y + 0.01, 0.68), (0.0, y + 0.012, 0.69), (0.26, y + 0.01, 0.68), (0.33, y + 0.005, 0.62),
            (0.34, y, 0.54), (0.34, yf + 0.06, 0.50), (0.34, yf - 0.01, 0.50)]
    o.append(tube("nudge_hoop", hoop, r, "chrome", 12, 6))
    o.append(tube("nudge_low", [(-0.34, y + 0.002, 0.585), (0.34, y + 0.002, 0.585)], 0.018, "chrome", 10))
    for s in (-1, 1):  # mounting plates bolted to the bumper
        o.append(box("nudge_mount", (s * 0.34, yf - 0.005, 0.50), (0.07, 0.02, 0.07), "trim", 0.004))
    return o


def spot_lamp(c, r=0.064, n=28, lid=0):
    """round driving lamp facing forward at c (x, y, h) (parts/props/fittings.py). lid 1-4 lights it as GTA's extra
    light lid (vanilla mod lamps, e.g. futo2_foglights, youga3_lightbar: the lit face on vehicle_lightsemissive with
    vertex alpha 13 + lid, an extralight_<lid> bone in the mod at the lamp): the reflector becomes that face, the
    optics on the light atlas's round fog tile (like the van's own lamps), and the separate bulb goes."""
    objs = FIT.place(FIT.spot_lamp(G.MATS, r, n), UB.P(c))
    if not lid:
        return objs
    import textures as TX
    for o in [o for o in objs if o.name.startswith("spot_bulb")]:
        objs.remove(o)
        bpy.data.objects.remove(o)  # not just dropped: rig_export exports every object left in the scene
    for o in objs:
        if not o.name.startswith("spot_reflector"):
            continue
        G.set_face_mat(o, lambda c_, n_: True, "lights")
        me = o.data
        uv = (me.uv_layers[0] if me.uv_layers else me.uv_layers.new(name="UVMap")).data
        cw = UB.P(c)
        for poly in me.polygons:
            for li in poly.loop_indices:
                v = o.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                uv[li].uv = TX.atlas_uv("fog", 0.5 + (v.x - cw[0]) / (2 * r), 0.5 + (v.z - cw[2]) / (2 * r))
        a = me.attributes.new("light_id", "INT", "FACE")
        a.data.foreach_set("value", [13 + lid] * len(me.polygons))
    return objs


def light_bone(lid, c):
    """extralight_<lid> at a lamp (x, y, h): the mod's own bone the game casts that extra light from (identity: aims
    straight ahead)."""
    return {"extralight_%d" % lid: c}


def nudge_spots(parts):
    """the nudge bar carrying a pair of round driving lamps on brackets off the lower cross tube."""
    o = nudge_bar(parts)
    y = face_y(parts, 0.34, 0.50) + 0.11
    bones = {}
    for sx, lid in ((-1, 1), (1, 2)):
        x = sx * 0.19
        o.append(box("spot_bracket", (x, y + 0.01, 0.6), (0.03, 0.025, 0.04), "trim", 0.003))
        o += spot_lamp((x, y + 0.085, 0.655), lid=lid)
        bones.update(light_bone(lid, (x, y + 0.09, 0.655)))
    return o, bones


# ------------------------------------------------------------------ rear / underside

def tow_bar(bvh):
    """swan-neck tow bar: a cross beam behind the rear bumper, the neck and a 50 mm ball at h 0.42."""
    hit = ray(bvh, (0.0, -3.5, Z(0.33)), (0, 1, 0))
    yb = hit.y if hit else -2.18
    o = [tube("tow_beam", [(-0.42, yb + 0.12, 0.24), (0.42, yb + 0.12, 0.24)], 0.03, "rubber", 10)]
    yn = min(yb - 0.15, -2.31)  # the neck rises behind the steel bumper's beam too (to y -2.281, bottom h 0.35)
    neck = [(0, yb + 0.12, 0.24), (0, yb - 0.04, 0.24), (0, yn + 0.03, 0.265), (0, yn, 0.33), (0, yn, 0.385)]
    o.append(tube("tow_neck", neck, 0.019, "rubber", 10))
    ball = G.cylinder("tow_ball", UB.P((0, yn, 0.42)), 0.025, 0.05, "z", "steel", 14)
    m = ball.modifiers.new("cast", "CAST"); m.factor = 1.0
    G.select_only([ball]); bpy.ops.object.modifier_apply(modifier=m.name)
    o.append(ball)
    o.append(G.cylinder("tow_socket", UB.P((0.09, yb - 0.06, 0.28)), 0.03, 0.05, "y", "rubber", 12))
    return o


def step_tow_bar(bvh):
    """tow bar with a tread-plate step on the neck under the rear doors (the tradesman's way up to the roof)."""
    hit = ray(bvh, (0.0, -3.5, Z(0.33)), (0, 1, 0))
    yb = hit.y if hit else -2.18
    o = tow_bar(bvh)
    o.append(box("step_plate", (0, yb - 0.065, 0.315), (0.46, 0.12, 0.012), "alu", 0.002))
    for k in range(7):  # raised tread ribs
        o.append(box("step_rib", (0, yb - 0.015 - k * 0.016, 0.323), (0.44, 0.005, 0.004), "alu"))
    for sx in (-1, 1):  # brackets down to the cross beam
        o.append(box("step_bracket", (sx * 0.16, yb + 0.03, 0.27), (0.03, 0.20, 0.08), "rubber", 0.003))
    return o


def glass_top(o, y):
    """the highest point of a window's outline at y (edges crossing the plane y; interior edges sit lower)."""
    mw, me, best = o.matrix_world, o.data, None
    for e in me.edges:
        a, b = (mw @ me.vertices[i].co for i in e.vertices)
        if a.y != b.y and (a.y - y) * (b.y - y) <= 0:
            p = a.lerp(b, (y - a.y) / (b.y - a.y))
            if best is None or p.z > best.z:
                best = p
    return best


def deflector(parts, side):
    """stick-on smoked acrylic wind deflector over a cab door window (the 90s Climair / Heko look): taped to the frame
    along the glass's top edge and down the A-pillar towards the mirror, its section curving out to a lip that stands
    2.5 cm off the glass; widest round the front corner, tapering to points at both ends. The frame is flush with the
    glass plane (probed), so the section follows that plane's tumblehome."""
    w = parts["window_lf" if side < 0 else "window_rf"]
    bvh = G.bvh_of([w])
    ys = [(w.matrix_world @ v.co).y for v in w.data.vertices]
    y0, y1, n = min(ys) + 0.03, 0.70, 40  # B-pillar .. just above the mirror sail
    pts = [glass_top(w, y0 + (y1 - y0) * i / (n - 1)) for i in range(n)]
    for _ in range(4):  # round the corner where the top edge turns down the A-pillar
        pts = [pts[0]] + [(a + p * 2 + b) / 4 for a, p, b in zip(pts, pts[1:], pts[2:])] + [pts[-1]]
    arc = [0.0]
    for a, b in zip(pts, pts[1:]):
        arc.append(arc[-1] + (b - a).length)
    L = arc[-1]
    tang = []
    for i in range(n):
        t = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        t.x = 0
        tang.append(t.normalized())
    sc = arc[next(i for i, t in enumerate(tang) if t.z < -0.35)]  # the front corner
    def ends(s):  # 0 at the points, 1 once 6 cm from the rear end / 10 cm from the front one
        return min(1.0, s / 0.06, (L - s) / 0.10) ** 0.7
    def below(s):  # how far it laps down over the glass
        return 0.010 + (0.036 + 0.016 * max(0.0, 1 - abs(s - sc) / 0.25) - 0.010) * ends(s)
    def above(s):  # how far it is taped up onto the frame
        return 0.006 + 0.012 * ends(s)
    U = (0.0, 0.3, 0.55, 0.8, 0.93, 1.0)  # section, frame (0) to lip (1)
    rings, slope = [], None
    for i, p in enumerate(pts):
        t = tang[i]
        nrm = Vector((0, t.z, -t.y))  # in the side plane, into the window (down, or back and down)
        if nrm.z > 0:
            nrm = -nrm
        hx = []
        for d in (0.01, 0.04):  # the glass plane's x along nrm, from two hits under the edge
            q = p + nrm * d
            hit = bvh.ray_cast(Vector((side * 1.5, q.y, q.z)), Vector((-side, 0, 0)))
            hx.append(hit[0].x if hit[0] else None)
        if None not in hx:
            slope = (hx[0], (hx[1] - hx[0]) / 0.03)
        x_at = lambda d: slope[0] + slope[1] * (d - 0.01)
        a, b = above(arc[i]), below(arc[i])
        inner, outer = [], []
        for u in U:
            d = -a + (a + b) * u + (0.003 if u == 1.0 else 0.0)  # the lip curls down and out
            q = p + nrm * d
            x = x_at(d) + side * (0.0025 + 0.022 * u ** 1.6 + (0.005 if u == 1.0 else 0.0))
            inner.append(Vector((x, q.y, q.z)))
            outer.append(Vector((x + side * 0.003, q.y, q.z)))
        rings.append(inner + outer[::-1])
    ob = G.rings_to_obj("deflector", rings, True, "smoke", cap_front=True, cap_rear=True)
    G.smooth(ob, 50)
    return [ob]


SILL_Y = (-0.97, 0.99)  # rear arch front edge .. front arch rear edge at sill height (probed)


def sill_x(bvh, s, y, h):
    """outer face of the sill at (y, h) on side s (ray from outside)."""
    hit = ray(bvh, (s * 1.5, y, Z(h)), (-s, 0, 0), 1.2)
    return abs(hit.x) if hit else 0.83


def side_skirts(bvh):
    """paintable sport sill extensions between the arches: tucked under the door line, 2 cm proud of the sill
    with a sharp lower lip, closing under it."""
    o = []
    for s in (-1, 1):
        rings = []
        for i in range(25):
            y = SILL_Y[0] + (SILL_Y[1] - SILL_Y[0]) * i / 24
            xt, xm, xb = sill_x(bvh, s, y, 0.37), sill_x(bvh, s, y, 0.31), sill_x(bvh, s, y, 0.27)
            prof = [(xt - 0.004, 0.372), (xm + 0.016, 0.34), (xm + 0.022, 0.29), (xm + 0.024, 0.215),
                    (xb - 0.05, 0.205), (xb - 0.06, 0.24)]
            rings.append([Vector((s * x, y, Z(h))) for x, h in prof])
        ob = G.rings_to_obj("skirt", rings, True, "paint", cap_front=True, cap_rear=True)
        G.fix_normals(ob)
        o.append(ob)
    return o


def side_steps(bvh):
    """chrome tubular side steps under the cab doors: a tube along the sill 9 cm out, ends turned in to the sill,
    hung on three brackets, with black tread pads by each door."""
    o = []
    y0, y1, h = -0.55, 0.85, 0.235
    for s in (-1, 1):
        x = sill_x(bvh, s, 0.2, 0.30) + 0.09
        xi = x - 0.10
        o.append(tube("step_tube", [(s * xi, y0 - 0.02, h + 0.02), (s * (x - 0.01), y0 + 0.06, h), (s * x, y0 + 0.2, h),
                                    (s * x, y1 - 0.2, h), (s * (x - 0.01), y1 - 0.06, h), (s * xi, y1 + 0.02, h + 0.02)],
                      0.025, "chrome", 14, 6))
        for y in (y0 + 0.25, (y0 + y1) / 2, y1 - 0.25):
            o.append(box("step_bracket", (s * (x - 0.07), y, h + 0.025), (0.13, 0.03, 0.02), "trim", 0.003))
        for y in (0.15, 0.55):
            o.append(box("step_pad", (s * x, y, h + 0.024), (0.05, 0.22, 0.012), "rubber", 0.004))
    return o


def side_x(bvh, y, h):
    """|x| of the body side at (y, h), probed from outside on the driver's side; None in an opening."""
    hit = ray(bvh, (-1.5, y, Z(h)), (1, 0, 0), 1.2)
    return abs(hit.x) if hit and abs(hit.x) > 0.70 else None


# box-side windows ("window van"): in the pressed panels (pressings.py)
# gasket section (out of the floor's surface, in from the opening's edge toward the glass): outer lip feathered onto
# the floor, crown, filler-strip groove, glass-side lip onto the glass's outer face (2 mm in), round the glass's edge
# to its inner face (6 mm in), inner lip back onto the panel's inside copy (8 mm in); the closing run is in the panel
GASKET = [(0.0004, -0.013), (0.0018, -0.0115), (0.0034, -0.009), (0.0044, -0.0055), (0.0046, -0.002),
          (0.0040, 0.0005), (0.0026, 0.0012), (0.0026, 0.0032), (0.0038, 0.0040), (0.0036, 0.0065), (0.0022, 0.0090),
          (0.0000, 0.0108), (-0.0016, 0.0115), (-0.0062, 0.0105), (-0.0085, 0.009), (-0.0110, 0.006),
          (-0.0120, 0.002), (-0.0118, -0.004), (-0.0105, -0.0085), (-0.0088, -0.011)]
FILLER = [(0.0024, 0.0013), (0.0040, 0.0014), (0.0043, 0.0022), (0.0040, 0.0030), (0.0024, 0.0031)]


def glazed_sides(bvh):
    """fixed windows in the box's pressed panels (the base car moves the floors inside the openings to misc_h, which
    this hides): 4 mm glass in a rubber H-section gasket with a gloss filler strip, its outer lip feathered onto the
    pressing's floor 2 mm clear of the draw wall. The glass is the car's glass shader but can't shatter (GTA's window
    list is fixed)."""
    o = []
    for s in (-1, 1):
        def surf(y, h):  # floor point and outward normal at (y, h)
            hit, n, _, _ = bvh.ray_cast(Vector((s * 1.5, y, Z(h))), Vector((-s, 0, 0)), 1.2)
            assert hit is not None and abs(hit.x) > 0.6, (s, y, h, hit)
            return hit, (n if n.x * s > 0 else -n).normalized()
        for press in PRS.PRESS:
            ring = PRS.outline(press, PRS.WIN_T)
            mid = sum(ring, Vector((0, 0))) / len(ring)
            frames = []
            for i, q in enumerate(ring):
                p, n = surf(q.x, q.y)
                a, b = ring[i - 1], ring[(i + 1) % len(ring)]
                inward = n.cross(Vector((0, b.x - a.x, b.y - a.y)).normalized()).normalized()
                if inward.dot(Vector((0, mid.x - q.x, mid.y - q.y))) < 0:
                    inward = -inward
                frames.append((p, n, inward))
            for name, sec, mat in (("win_gasket", GASKET, "rubber"), ("win_filler", FILLER, "gloss")):
                loops = [[p + n * dn + w * dt for p, n, w in frames] for dn, dt in sec]
                g = G.rings_to_obj(name, loops + loops[:1], True, mat)
                G.fix_normals(g)  # a closed tube: outward
                o.append(g)
            pts, tris = PRS.fill(PRS.outline(press, PRS.WIN_T + 0.004), 0.06, 0.04)  # edge 4 mm into the channel
            sp = [surf(y, h) for y, h in pts]
            for d, side in ((-0.002, 1), (-0.006, -1)):
                ob = G.mesh_obj("win_glass", [p + n * d for p, n in sp], tris, "glass")
                G.orient_faces(ob, lambda c, side=side, s=s: Vector((s * side, 0, 0)))
                o.append(ob)
    return o


def split_box_windows(parts):
    """the window openings' floors (pressings.py tags them box_window, outside and inside copy) move from the chassis
    to misc_h, which Glazed Box Sides hides (vanilla: replaced stock geometry sits on a misc bone, turnOffBones)."""
    parts["misc_h"] = G.split_faces(parts["chassis"], "misc_h", "box_window")
    # none of the chassis may reach into an opening (4 mm in: the inside copy sits 8 mm in along the tilted normal)
    holes = [[tuple(q) for q in PRS.outline(press, PRS.WIN_T + 0.004)] for press in PRS.PRESS]
    left = [v.co.copy() for v in parts["chassis"].data.vertices if 0.6 < abs(v.co.x) < 0.85
            and any(PRS.inside(h, (v.co.y, v.co.z - Z(0))) for h in holes)]
    assert not left, ("chassis left in the window openings", len(left), left[:3])
    print("[mods] box window openings -> misc_h:", len(parts["misc_h"].data.polygons), "faces", flush=True)


# Pop-Up Sunroof's opening in the cab roof: half-width, rear and front edge y (behind the sun visors, y 0.222 on)
SUNROOF = (0.33, -0.17, 0.21)
SUN_H = 1.47  # cut above this inside the opening: roof skin, its inside copy, headliner, dome lamp (h 1.494 on)


def cut_sunroof(parts):
    """the base car's half of Pop-Up Sunroof: edge loops round the opening through every cab-roof layer above SUN_H,
    the faces inside tagged `sunroof` (split_sunroof moves them to misc_i, which the mod hides). Before shading and
    the decimators, which keep attribute borders."""
    ch = parts["chassis"]
    assert ch.matrix_world == Matrix.Identity(4)
    w, y0, y1 = SUNROOF
    zc = Z(SUN_H)
    bm = bmesh.new()
    bm.from_mesh(ch.data)

    def near(f):
        xs, ys = [v.co.x for v in f.verts], [v.co.y for v in f.verts]
        return (f.calc_center_median().z > zc and min(xs) < w + 1e-3 and max(xs) > -w - 1e-3
                and min(ys) < y1 + 1e-3 and max(ys) > y0 - 1e-3)
    for co, no in (((w, 0, 0), (1, 0, 0)), ((-w, 0, 0), (1, 0, 0)), ((0, y0, 0), (0, 1, 0)), ((0, y1, 0), (0, 1, 0))):
        fs = [f for f in bm.faces if near(f)]
        bmesh.ops.bisect_plane(bm, geom=fs + list({e for f in fs for e in f.edges}) + list({v for f in fs for v in f.verts}),
                               dist=1e-5, plane_co=co, plane_no=no)
    lay = bm.faces.layers.int.get("sunroof") or bm.faces.layers.int.new("sunroof")
    n = 0
    for f in bm.faces:
        c = f.calc_center_median()
        if c.z > zc and abs(c.x) < w and y0 < c.y < y1:
            f[lay] = 1
            n += 1
    bm.to_mesh(ch.data)
    bm.free()
    print("[mods] sunroof opening faces:", n, flush=True)


def split_sunroof(parts):
    """the opening's faces move from the chassis to misc_i (hidden by Pop-Up Sunroof); nothing above SUN_H may be left
    inside it."""
    parts["misc_i"] = G.split_faces(parts["chassis"], "misc_i", "sunroof")
    w, y0, y1 = SUNROOF
    left = [v.co.copy() for v in parts["chassis"].data.vertices if v.co.z > Z(SUN_H) and abs(v.co.x) < w - 0.002
            and y0 + 0.002 < v.co.y < y1 - 0.002]
    assert not left, ("chassis left in the sunroof opening", len(left), left[:3])
    print("[mods] sunroof opening -> misc_i:", len(parts["misc_i"].data.polygons), "faces", flush=True)


def rrect(hw, hl, r, yc, n_arc=5, n_x=10, n_y=6):
    """a rounded rectangle round (0, yc), counter-clockwise from the front-right corner's arc; the same point count
    and order for any size, so outlines at different offsets make rings."""
    pts = []
    cs = [(hw - r, yc + hl - r), (-(hw - r), yc + hl - r), (-(hw - r), yc - hl + r), (hw - r, yc - hl + r)]
    for i, (cx, cy) in enumerate(cs):
        arc = [(cx + r * math.cos(a), cy + r * math.sin(a))
               for a in (math.radians(90 * i + 90 * k / n_arc) for k in range(n_arc + 1))]
        pts += arc
        nx, ny = cs[(i + 1) % 4]
        a = math.radians(90 * (i + 1))
        s = (nx + r * math.cos(a), ny + r * math.sin(a))
        m = n_x if i % 2 == 0 else n_y
        pts += [(arc[-1][0] + (s[0] - arc[-1][0]) * k / m, arc[-1][1] + (s[1] - arc[-1][1]) * k / m) for k in range(1, m)]
    return pts


def skin_h(bvh, x, y):
    hit = ray(bvh, Vector((x, y, Z(2.5))), Vector((0, 0, -1)), 2.0)
    return hit.z - Z(0)


def liner_h(bvh, x, y):
    """the headliner's underside at (x, y): the first face up from h 1.2 that faces down at h >= 1.488 (the headliner
    is at 1.500 by the opening's sides; the stowed sun visors' undersides at 1.480, the cab's back wall top 1.444)."""
    o = Vector((x, y, Z(1.2)))
    for _ in range(8):
        loc, nor, _i, _d = bvh.ray_cast(o, Vector((0, 0, 1)), 1.0)
        assert loc is not None, ("no headliner over", x, y)
        if nor.z < 0 and loc.z - Z(0) >= 1.488:
            return loc.z - Z(0)
        o = loc + Vector((0, 0, 1e-4))
    raise AssertionError(("no headliner over", x, y))


def sunroof(parts, bvh, tilt=0.05):
    """Pop-Up Sunroof (ROOF; hides misc_i, the roof in the opening): smoked glass in a black frame, hinged at the front
    and propped up `tilt` at the back on a centre latch. The frame's ring runs from a rounded lip on the roof (over the
    cut edge) down a well to a flange under the headliner (over its cut edge), both in headliner cloth, so the cab sees
    sky through it.
    The dome lamp, which sat in the opening, moves to just in front of it, between the sun visors (behind it the
    cab's back wall hangs down to h 1.44 and would hide it)."""
    w, y0, y1 = SUNROOF
    yc, hw, hl = (y0 + y1) / 2, w - 0.012, (y1 - y0) / 2 - 0.012  # the well, 12 mm inside the cut
    # (offset out from the well, h above the skin or the liner): lip over the roof, well, flange under the headliner
    prof = [(0.042, "s", -0.003), (0.037, "s", 0.008), (0.012, "s", 0.012), (0.002, "s", 0.010), (0.0, "s", 0.0),
            (0.0, "l", 0.0), (0.0, "l", -0.008), (0.035, "l", -0.006), (0.040, "l", 0.003)]
    outlines = {d: rrect(hw + d, hl + d, 0.04 + d, yc) for d in {p[0] for p in prof}}
    rings = []
    for i in range(len(outlines[0.0])):
        ring = []
        for d, ref, dh in prof:
            x, y = outlines[d][i]
            ring.append(Vector((x, y, Z((skin_h(bvh, x, y) if ref == "s" else liner_h(bvh, x, y)) + dh))))
        rings.append(ring)
    frame = G.rings_to_obj("sr_frame", rings + rings[:1], True, "trim")
    G.fix_normals(frame)  # a closed ring (torus): recalc faces it outward
    # black lip outside; the well and flange the cab sees are trimmed in the headliner's cloth, as factory kits are
    G.set_face_mat(frame, lambda c, n: c.z < Z(skin_h(bvh, c.x, c.y)) - 0.006, "headliner")
    # glass: flat, hinged at the front edge 6 mm over the skin, the back edge `tilt` above its closed height
    gw, gl = hw - 0.010, hl - 0.010
    yf, yr = yc + gl, yc - gl
    hf, hr = skin_h(bvh, 0, yf) + 0.006, skin_h(bvh, 0, yr) + 0.006 + tilt
    gh = lambda y: hf + (hr - hf) * (yf - y) / (yf - yr)
    crown = lambda x: skin_h(bvh, x, yc) - skin_h(bvh, 0, yc)  # the roof's camber across: the glass follows it
    on = lambda pts, dh: [Vector((x, y, Z(gh(y) + crown(x) + dh))) for x, y in pts]
    edge, inner = rrect(gw, gl, 0.03, yc), rrect(gw - 0.022, gl - 0.022, 0.008, yc)
    glass = G.rings_to_obj("sr_glass", [on(edge, 0.0025), on(edge, -0.0025)], True, "smoke", cap_front=True,
                           cap_rear=True)
    # black frit / seal round the glass, a hair proud of it top and bottom
    band = list(zip(on(edge, 0.0032), on(inner, 0.0032), on(inner, -0.0032), on(edge, -0.0032)))
    rim = G.rings_to_obj("sr_rim", [list(q) for q in band + band[:1]], True, "trim")
    G.fix_normals(rim)
    out = [frame, glass, rim]
    for s in (-1, 1):  # front hinges: black blocks under the glass's front corners
        x = s * (gw - 0.07)
        out.append(box("sr_hinge", (x, yf - 0.012, (hf + crown(x) + skin_h(bvh, x, yf - 0.012)) / 2 - 0.004), (0.03, 0.02, 0.02),
                       "trim", 0.002))
    # rear latch: a strut from the well's back wall up to the glass, and the handle the driver pulls
    out.append(tube("sr_strut", [(0, y0 + 0.02, liner_h(bvh, 0, y0 + 0.02) + 0.02), (0, yr + 0.02, gh(yr + 0.02) - 0.004)],
                    0.006, "trim", 8, 2))
    out.append(box("sr_handle", (0, yr + 0.035, gh(yr + 0.035) - 0.012), (0.10, 0.018, 0.012), "trim", 0.003))
    # the dome lamp (lens + housing, still in the chassis here) moves to just in front of the flange
    lamp = G.copy_obj(parts["chassis"])
    keep = {i for i, m in enumerate(lamp.data.materials) if m and m.name.split(".")[0] in ("white", "interior")}
    bm = bmesh.new()
    bm.from_mesh(lamp.data)
    inlamp = lambda c: Z(SUN_H) < c.z < Z(1.53) and abs(c.x) < 0.08 and abs(c.y) < 0.06
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not (f.material_index in keep and inlamp(f.calc_center_median()))],
                     context="FACES")
    bm.to_mesh(lamp.data)
    bm.free()
    assert lamp.data.polygons, "no dome lamp in the opening"
    used = sorted({p.material_index for p in lamp.data.polygons})  # drop the chassis's other material slots
    mats = [lamp.data.materials[i] for i in used]
    remap = {i: k for k, i in enumerate(used)}
    for p in lamp.data.polygons:
        p.material_index = remap[p.material_index]
    lamp.data.materials.clear()
    for m in mats:
        lamp.data.materials.append(m)
    ly = y1 + 0.07
    dz = Z(liner_h(bvh, 0, ly)) - Z(liner_h(bvh, 0, 0.05))
    for v in lamp.data.vertices:
        v.co.y += ly
        v.co.z += dz
    return out + [lamp]


# Bucket Seats (SEATS): the stock seats move to misc_l (vanilla youga3: stock seats on a misc bone, the seat mod on
# chassis turns it off). Centre x of each seat, the stock seats' tilt
SEAT_X, SEAT_TILT = 0.378, math.radians(13)


def split_seats(parts):
    """the stock seats (cushion, back, headrest; the door-side recliner cover and lever) move from the chassis to
    misc_l, hidden by Bucket Seats. The rails and legs stay: the buckets bolt to them."""
    ch = parts["chassis"]
    names = [m.name.split(".")[0] if m else "" for m in ch.data.materials]

    def stock(p):
        c, m = p.center, names[p.material_index]
        if m in ("seat", "cloth") and 0.05 < abs(c.x) < 0.75 and -0.25 < c.y < 0.6 and Z(0.42) < c.z < Z(1.30):
            return 1
        return int(m in ("trim", "grey") and 0.62 < abs(c.x) < 0.68 and 0.0 < c.y < 0.26 and Z(0.53) < c.z < Z(0.67))
    vals = [stock(p) for p in ch.data.polygons]
    lay = ch.data.attributes.get("stockseat") or ch.data.attributes.new("stockseat", "INT", "FACE")
    lay.data.foreach_set("value", vals)
    parts["misc_l"] = G.split_faces(ch, "misc_l", "stockseat")
    assert len(parts["misc_l"].data.polygons) > 1000, "stock seats not found"
    print("[mods] stock seats -> misc_l:", len(parts["misc_l"].data.polygons), "faces", flush=True)


def keyed(keys, t):
    """smoothstep between ascending (t, value) keys"""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0)
            return v0 + (v1 - v0) * u * u * (3 - 2 * u)
    return keys[-1][1]


def half_loop(ctrl):
    """a closed section from half of it: ctrl [(dx, dz, material of the segment ending here)] runs from the front
    centre round the outside to the back centre; returns the mirrored ring and each segment's material"""
    kinds = [c[2] for c in ctrl[1:]]
    return [c[:2] for c in ctrl] + [(-c[0], c[1]) for c in reversed(ctrl[1:-1])], kinds + kinds[::-1]


def cage(name, rings, kinds):
    """rings (same point count) into a closed solid, capped at both ends; kinds[i] = ring i's segment materials (the
    band to ring i+1). Then Catmull-Clark x2: the upholstery's soft curves come from the subdivision."""
    M = len(rings[0])
    faces = [(i * M + j, i * M + (j + 1) % M, (i + 1) * M + (j + 1) % M, (i + 1) * M + j)
             for i in range(len(rings) - 1) for j in range(M)]
    fm = [kinds[i][j] for i in range(len(rings) - 1) for j in range(M)]
    faces += [tuple(range(M - 1, -1, -1)), tuple((len(rings) - 1) * M + j for j in range(M))]
    fm += [kinds[-1][-1]] * 2
    ob = G.mesh_obj(name, [v for r in rings for v in r], faces, mats=["cloth", "seat", "interior"], face_mats=fm)
    G.fix_normals(ob)
    G.subsurf(ob, 2)
    return ob


CLOTH, SEAT, SHELL = 0, 1, 2


def bucket_cushion(xc):
    """thigh bolsters rising toward the front, the front edge rolled under; sits on the stock legs"""
    rings, kk = [], []
    for y in (0.02, 0.12, 0.24, 0.36, 0.46, 0.53):
        hc = 0.585 + max(0.0, min(y, 0.50) - 0.10) * 0.19  # stock top: 0.569 at y 0.10 -> 0.652 at 0.50
        bot = 0.448 + (min(max(y, 0.10), 0.52) - 0.15) * 0.212 + 0.004  # the stock legs' top
        T, W, cw = hc - bot, 0.265, 0.10
        bol = keyed([(0.0, 0.05), (0.30, 0.10), (0.53, 0.105)], y)
        loop, kinds = half_loop([(0.0, 0.0, None), (cw, 0.004, CLOTH), (cw + 0.03, 0.03 + 0.45 * bol, SEAT),
                                 (W - 0.05, bol + 0.01, SEAT), (W, 0.35 * bol, SEAT), (W + 0.004, -0.55 * T, SEAT),
                                 (W - 0.025, -T, SEAT), (0.0, -T, SHELL)])
        rings.append([Vector((xc + dx, y, Z(hc + dz))) for dx, dz in loop])
        kk.append(kinds)
    last = rings[-1]
    cz = sum(v.z for v in last) / len(last)
    for dy, k in ((0.035, 0.75), (0.05, 0.3)):  # front roll: tucks down and in
        rings.append([Vector((xc + (v.x - xc) * (0.9 + 0.1 * k), v.y + dy, cz + (v.z - cz) * k - 0.01)) for v in last])
        kk.append(kinds)
    return cage("bk_cushion", rings, kk)


def bucket_back(xc):
    """rib and shoulder bolsters, harness slots, the headrest on a narrow neck; the stock back's rake"""
    up = Vector((0.0, -math.sin(SEAT_TILT), math.cos(SEAT_TILT)))
    fwd = Vector((0.0, math.cos(SEAT_TILT), math.sin(SEAT_TILT)))
    foot = Vector((0.0, 0.07 + 0.20 * math.tan(SEAT_TILT), 0.50))  # front-centre line: stock y 0.06 at h 0.70
    L = 0.78
    rings, kk = [], []
    for t in (0.0, 0.14, 0.30, 0.46, 0.58, 0.65, 0.685, 0.725, 0.80, 0.90, 0.965):
        W = keyed([(0.0, 0.245), (0.30, 0.27), (0.50, 0.265), (0.65, 0.255), (0.685, 0.22), (0.725, 0.14), (1.0, 0.135)], t)
        bh = keyed([(0.0, 0.07), (0.30, 0.14), (0.50, 0.12), (0.65, 0.07), (0.725, 0.035), (1.0, 0.035)], t)
        th = keyed([(0.0, 0.13), (0.62, 0.12), (0.74, 0.10), (1.0, 0.10)], t)
        cw = keyed([(0.0, 0.10), (0.62, 0.10), (0.74, 0.06), (1.0, 0.06)], t)
        loop, kinds = half_loop([(0.0, 0.0, None), (cw, 0.0, SEAT if t > 0.7 else CLOTH),
                                 (cw + 0.025, 0.03 + 0.45 * bh, SEAT), (W - 0.045, bh, SEAT), (W, 0.45 * bh, SEAT),
                                 (W + 0.004, -0.5 * th, SEAT), (W - 0.03, -th, SHELL), (0.0, -th - 0.01, SHELL)])
        p0 = foot + up * (t * L)
        rings.append([Vector((xc + dx, (p0 + fwd * df).y, Z((p0 + fwd * df).z))) for dx, df in loop])
        kk.append(kinds)
    mid = sum(rings[-1], Vector()) / len(rings[-1])
    rings.append([mid + (v - mid) * 0.55 + up * 0.03 for v in rings[-1]])  # domed top
    kk.append(kinds)
    back = cage("bk_back", rings, kk)
    # two rubber-lined harness slots let into the front at shoulder height
    from mathutils.bvhtree import BVHTree
    bvh = BVHTree.FromObject(back, bpy.context.evaluated_depsgraph_get())
    rot = Matrix.Rotation(-math.atan2(up.y, up.z), 4, "X")  # box z along the spine, y along fwd
    out = [back]
    for dx in (-0.075, 0.075):
        p = foot + up * (0.63 * L)
        hit = bvh.ray_cast(Vector((xc + dx, p.y, Z(p.z))) + fwd * 0.2, -fwd, 0.4)[0]
        b = G.rbox("bk_slot", 0, 0, 0, 0.055, 0.006, 0.016, "rubber", bevel=0.0015)
        b.data.transform(Matrix.Translation(hit + fwd * 0.001) @ rot)
        out.append(b)
    return out


def bucket_seats():
    """Bucket Seats (SEATS; hides misc_l, the stock seats): fixed-back sports buckets on the stock rails, cloth
    centres, rubber-lined harness slots. Subdivided cages, then the upholstery decimated (material borders kept)."""
    objs = []
    for s in (-1, 1):
        objs += [bucket_cushion(s * SEAT_X)] + bucket_back(s * SEAT_X)
    for o in objs:
        for p in o.data.polygons:
            p.use_smooth = True
    ob = G.join(objs, "bk_seats")
    print("[mods] bucket seats tris:", G.matte_decimate(ob, 0.45, ()), flush=True)
    return [ob]


def rubbing_strips(bvh, h=0.95, tall=0.08, proud=0.015):
    """black rubber protection strips along both box sides at mid-height (above the rear arch), 8 cm tall and 1.5 cm
    proud with rounded edges, following the probed side and stopping where it starts to round into the corners."""
    ys = [-0.20 - 0.02 * k for k in range(95)]  # behind the cab door to the rear corner
    xs = [side_x(bvh, y, h) for y in ys]
    xm = max(x for x in xs if x)
    run = [(y, x) for y, x in zip(ys, xs) if x and x > xm - 0.012]
    y0, y1 = run[0][0], run[-1][0]
    run = [(y, x) for y, x in run if y1 <= y <= y0]
    # section (out, up) round the strip's middle: flat face, rounded top and bottom edges, back on the skin
    r = 0.006
    sec = [(-0.002, -tall / 2), (proud - r, -tall / 2)] + \
          [(proud - r + r * math.sin(a), -tall / 2 + r - r * math.cos(a)) for a in (math.pi / 4, math.pi / 2)] + \
          [(proud, tall / 2 - r)] + \
          [(proud - r + r * math.cos(a), tall / 2 - r + r * math.sin(a)) for a in (math.pi / 4, math.pi / 2)] + \
          [(-0.002, tall / 2)]
    o = []
    for s in (-1, 1):
        rings = [[UB.P((s * (x + dx), y, h + dz)) for dx, dz in sec] for y, x in run]
        ob = G.rings_to_obj("rub_strip", rings, True, "rubber", cap_front=True, cap_rear=True)
        o.append(ob)
    return o


def arch_edge(bvh, yc, ds, n=29):
    """round one wheel arch: angles (4..176 deg from the front), the arch edge radius from the wheel centre, and the
    body side x at each distance in ds out from that edge; smoothed (the probe steps 4 mm)."""
    ths, res, xbs = [], [], []
    for i in range(n):
        th = math.radians(4 + 172 * i / (n - 1))
        c, sn = math.cos(th), math.sin(th)
        re = next((0.30 + k * 0.004 for k in range(60) if side_x(bvh, yc + (0.30 + k * 0.004) * c,
                                                                 D.WHEEL_R + (0.30 + k * 0.004) * sn)), 0.40)
        ths.append(th)
        res.append(re)
        xbs.append([side_x(bvh, yc + (re + d) * c, D.WHEEL_R + (re + d) * sn) or 0.84 for d in ds])
    for _ in range(3):
        res = [res[0]] + [(a + 2 * b + c) / 4 for a, b, c in zip(res, res[1:], res[2:])] + [res[-1]]
        xbs = [xbs[0]] + [[(a[k] + 2 * b[k] + c[k]) / 4 for k in range(len(ds))] for a, b, c in zip(xbs, xbs[1:], xbs[2:])] + [xbs[-1]]
    return ths, res, xbs


# arch sections: (body-x sample distances out from the arch edge, profile(re, xb) -> closed (r, x) section).
# bolt-on overfender: 3.2 cm proud, rolled lip with a return into the wheel well, 7.5 cm band whose back edge
# stands 1 cm off the body like a real bolted-on part
BOLT_ON = ((0.03, 0.05, 0.073), lambda re, xb: [
    (re - 0.004, xb[0] - 0.004), (re - 0.014, xb[0] + 0.020), (re - 0.012, xb[0] + 0.030), (re - 0.006, xb[0] + 0.034),
    (re + 0.020, xb[0] + 0.032), (re + 0.050, xb[1] + 0.024), (re + 0.071, xb[2] + 0.011), (re + 0.075, xb[2] + 0.008),
    (re + 0.075, xb[2] - 0.003)])
# wide body: moulded, 7.5 cm proud with a rolled lip and return, 15 cm band rolling smoothly back into the body
WIDE_P = 0.075
WIDE = ((0.03, 0.07, 0.115, 0.147), lambda re, xb: [
    (re - 0.004, xb[0] - 0.004), (re - 0.016, xb[0] + WIDE_P - 0.016), (re - 0.014, xb[0] + WIDE_P - 0.002),
    (re - 0.006, xb[0] + WIDE_P + 0.003), (re + 0.030, xb[0] + WIDE_P - 0.002), (re + 0.070, xb[1] + WIDE_P * 0.80),
    (re + 0.115, xb[2] + WIDE_P * 0.32), (re + 0.147, xb[3] + 0.003), (re + 0.150, xb[3] - 0.004)])


def arch_flares(bvh, kind=BOLT_ON, bolts=True):
    """paintable overfenders round all four arches, cut square at the ends: the bolt-on ones (with bolt heads every
    ~12 deg) or the wide-body arches. Returns the meshes; the arch edges are probed round each wheel centre."""
    ds, profile = kind
    o = []
    for yc in (D.FRONT_AXLE, D.REAR_AXLE):
        ths, res, xbs = arch_edge(bvh, yc, ds)
        prof = [(math.cos(th), math.sin(th), profile(re, xb), re, xb) for th, re, xb in zip(ths, res, xbs)]
        for s in (-1, 1):
            rings = [[Vector((s * x, yc + r * c, Z(D.WHEEL_R + r * sn))) for r, x in pts] for c, sn, pts, _, _ in prof]
            ob = G.rings_to_obj("flare", rings, True, "paint", cap_front=True, cap_rear=True)
            G.fix_normals(ob)
            o.append(ob)
            for c, sn, pts, re, xb in (prof[1:-1:2] if bolts else []):  # bolt heads on the flare's face
                r = re + 0.028
                o.append(G.cylinder("flare_bolt", (s * (xb[0] + 0.0345), yc + r * c, Z(D.WHEEL_R + r * sn)),
                                    0.0065, 0.008, "x", "chrome", 10))
    return o


def bat_rolled(bvh):
    """DIY arches rolled with a baseball bat: the lip folded and pushed out unevenly (lumps where the bat was levered,
    worst on the rear half of each arch and on the rear arches, where a lowered van rubs), the paint crazed and
    chipped along the lip (bare metal and primer showing) and a couple of touch-up dabs that don't quite match."""
    import random
    o = []
    ds = (0.006, 0.012, 0.024, 0.040)
    for yc, amp in ((D.FRONT_AXLE, 0.015), (D.REAR_AXLE, 0.022)):
        ths, res, xbs = arch_edge(bvh, yc, ds, n=49)
        for s in (-1, 1):
            rnd = random.Random(int(yc * 100) * 7 + s)
            ph1, ph2 = rnd.uniform(0, 6.3), rnd.uniform(0, 6.3)

            def bend(th):
                d = math.degrees(th)
                rear = 0.45 + 0.55 * min(1.0, max(0.0, (d - 60) / 70))  # the back of the arch got the most
                ends = min(1.0, (d - 8) / 14, (172 - d) / 14)  # the bat can't get at the very ends
                lumps = 1 + 0.35 * math.sin(5.3 * th + ph1) + 0.12 * math.sin(11.3 * th + ph2)
                return amp * rear * max(0.0, ends) * lumps
            rings, lip = [], []
            for th, re, xb in zip(ths, res, xbs):
                c, sn, b = math.cos(th), math.sin(th), bend(th)
                # the folded flange wraps 2 cm into the wheel well (hiding the stock lip behind it); the back face
                # runs 12 mm inside the skin so it never pokes through where the arch lip bulges
                prof = [(re - 0.016, xb[0] - 0.012), (re - 0.012, xb[0] + b * 0.4 - 0.006), (re - 0.007, xb[0] + b - 0.002),
                        (re - 0.003, xb[0] + b + 0.002), (re + 0.010, xb[1] + b * 0.70 + 0.001),
                        (re + 0.022, xb[2] + b * 0.35 + 0.0012), (re + 0.040, xb[3] + 0.0012), (re + 0.040, xb[3] - 0.012)]
                rings.append([Vector((s * x, yc + r * c, Z(D.WHEEL_R + r * sn))) for r, x in prof])
                lip.append((th, re, xb[0] + b + 0.0028, b))
            ob = G.rings_to_obj("rolled_lip", rings, True, "paint", cap_front=True, cap_rear=True)
            G.fix_normals(ob)
            # the folded flange under the lip (more than 8 mm inside the arch edge) faces the wheel: road dirt, not
            # paint. By radius, not normal: normals flip on the lumpy tip and gave a zigzag paint line.
            def flange(cn, nm, yc=yc, ths=ths, res=res):
                dy, dz = cn.y - yc, cn.z - Z(D.WHEEL_R)
                th = min(max(math.atan2(dz, dy), ths[0]), ths[-1])
                k = min(int((th - ths[0]) / (ths[1] - ths[0])), len(ths) - 2)
                f = (th - ths[k]) / (ths[1] - ths[0])
                return math.hypot(dy, dz) < res[k] * (1 - f) + res[k + 1] * f - 0.008
            G.set_face_mat(ob, flange, "underbody")
            o.append(ob)

            def on_lip(k, dr):
                th, re, x, _ = lip[k]
                r = re + dr
                return Vector((s * x, yc + r * math.cos(th), Z(D.WHEEL_R + r * math.sin(th))))
            hot = [k for k, (_, _, _, b) in enumerate(lip) if b > amp * 0.55]  # where it was bent hardest
            for _ in range(9):  # crazing: short dark cracks running along the lip
                k = rnd.choice(hot)
                p0, p1 = on_lip(k, rnd.uniform(-0.002, 0.006)), on_lip(min(k + rnd.choice((1, 2)), len(lip) - 1), rnd.uniform(-0.002, 0.008))
                d = p1 - p0
                if d.length > 1e-4:
                    cr = G.rbox("lip_crack", 0, 0, 0, 0.0012, d.length, 0.0012, "trim")
                    cr.data.transform(Matrix.Translation((p0 + p1) / 2) @ Vector((0, 1, 0)).rotation_difference(d).to_matrix().to_4x4())
                    o.append(cr)
            for _ in range(6):  # chips: bare metal and primer where the bat bit
                k = rnd.choice(hot)
                o.append(G.cylinder("lip_chip", on_lip(k, rnd.uniform(-0.001, 0.008)), rnd.uniform(0.003, 0.008), 0.0016, "x",
                                    rnd.choice(("steel", "grey", "grey")), 10))
            for _ in range(2):  # touch-up dabs, a shade off the factory white
                k = rnd.choice(hot)
                o.append(G.cylinder("lip_touchup", on_lip(k, rnd.uniform(0.004, 0.012)) + Vector((s * 0.0006, 0, 0)),
                                    rnd.uniform(0.010, 0.017), 0.0016, "x", "white", 12))
    return o


def wide_skirts(bvh):
    """the wide-body kit's sills: slabs flush with the wide arches' faces (WIDE_P out) between the wheels, tucked under
    the door line like the sport skirts so the doors still open. The kit's arches, bumpers and sills are separate
    shop parts in their own slots, as on GTA's own kits."""
    o = []
    for s in (-1, 1):
        rings = []
        for i in range(25):
            y = SILL_Y[0] + (SILL_Y[1] - SILL_Y[0]) * i / 24
            xt, xb = sill_x(bvh, s, y, 0.37), sill_x(bvh, s, y, 0.26)
            xm = max(sill_x(bvh, s, y, h) for h in (0.28, 0.31, 0.34))
            prof = [(xt - 0.004, 0.372), (xm + WIDE_P * 0.55, 0.357), (xm + WIDE_P, 0.327), (xm + WIDE_P, 0.226),
                    (xm + WIDE_P - 0.012, 0.212), (xb - 0.05, 0.205), (xb - 0.06, 0.24)]
            rings.append([Vector((s * x, y, Z(h))) for x, h in prof])
        ob = G.rings_to_obj("wide_sill", rings, True, "paint", cap_front=True, cap_rear=True)
        G.fix_normals(ob)
        o.append(ob)
    return o


def wide_bumper(parts, name):
    """the stock bumper with its corners stretched WIDE_P out to meet the wide arches (it hides the stock bumper).
    The front one brings the plate holder and plate with it, as the utility bumper does."""
    out = [G.copy_obj(parts[n]) for n in ((name, "misc_k", "misc_e") if name == "bumper_f" else (name,))]
    assert all(o.matrix_world == Matrix.Identity(4) for o in out)
    xm = max(abs(v.co.x) for v in out[0].data.vertices)
    x0 = xm - 0.30  # the front face stays; the corners and side wraps move out
    for o in out:
        for v in o.data.vertices:
            t = min(1.0, (abs(v.co.x) - x0) / (xm - x0))
            if t > 0:
                v.co.x += math.copysign(WIDE_P * t * t * (3 - 2 * t), v.co.x)
    return out


def wide_bumper_lip(parts):
    """the wide front bumper with the cup splitter following its own lower edge."""
    out = wide_bumper(parts, "bumper_f")
    return out + front_lip({"bumper_f": out[0]})


def mud_flaps(bvh):
    """plain black rubber flaps behind all four wheels, inside the body line."""
    o = []
    for s in (-1, 1):
        for ax, top in ((D.FRONT_AXLE, 0.25), (D.REAR_AXLE, 0.30)):
            # arch's rear lip: first body hit going back from the wheel centre at sill height
            hit = ray(bvh, (s * 0.80, ax - 0.30, Z(0.26)), (0, -1, 0), 1.0)
            y = (hit.y if hit else ax - 0.40) + 0.004
            o.append(box("mudflap", (s * 0.735, y, (top + 0.11) / 2 + 0.02), (0.20, 0.008, top - 0.11), "rubber", 0.002))
    return o


def hollow_tip(name, a, b, r, wall, depth, sides=20):
    """chrome tip sleeve from a to its mouth at b (x, y, h) with a dark insert (parts/props/fittings.py)."""
    return FIT.hollow_tip(UB.P(a), UB.P(b), r, wall, depth, sides, G.MATS, name)


def exhaust_tip(stub, side=False):
    """big-bore straight tip over the stock stub, or a side exit ahead of the rear wheel."""
    if not side:
        x, y, h = stub
        # stub is 1 cm inside the stock tip's end: the big tip covers the last 10 cm and ends 4 cm past it
        return hollow_tip("tip_big", (x, y + 0.03, h), (x, y - 0.11, h), 0.040, 0.006, 0.015), {}
    # out of the rear box (stock tail hidden: misc_a), forward beside it inboard of the leaf spring (x -0.52), under
    # the spring's front eye (h >= 0.22) and out under the sill ahead of the rear arch, turned slightly down
    # tip top h 0.19: under the side skirts / sliders (bottoms h >= 0.205)
    pts = [UB.BOX_OUT, (-0.30, -1.27, 0.18), (-0.40, -1.18, 0.18), (-0.40, -0.90, 0.178), (-0.52, -0.80, 0.172),
           (-0.64, -0.82, 0.165), (-0.72, -0.86, 0.16), (-0.79, -0.885, 0.158)]
    o = [tube("tip_side_pipe", pts[:-1], 0.021, "exhaust", 12, 6),
         *hollow_tip("tip_side", (-0.70, -0.89, 0.161), (-0.80, -0.885, 0.157), 0.030, 0.005, 0.01, 16)]
    o.append(tube("tip_side_hanger", [(-0.40, -1.00, 0.178), (-0.40, -1.00, 0.26)], 0.008, "rubber", 8))
    return o, {"exhaust_2": (-0.80, -0.885, 0.157)}  # the smoke comes out of the new tip


# ------------------------------------------------------------------ cab

EYE = Vector((-0.38, 0.14, Z(1.21)))  # driver's first-person eye (render_preview fp_* views)


def frame(origin, face, up):
    """matrix taking local x (right), y (up), z (out of the face) to world, at origin."""
    f = face.normalized()
    r = up.cross(f).normalized()
    u = f.cross(r)
    m = Matrix((r, u, f)).transposed().to_4x4()
    m.translation = origin
    return m


def placed(ob, m):
    ob.data.transform(m)
    return ob


def gauge(m, needle_deg):
    """52 mm gauge in frame m, face towards local +z (parts/props/fittings.py)."""
    return FIT.gauge(m, needle_deg, G.MATS)


def gauge_pod(bvh):
    """moulded dual pod on the driver's A-pillar trim, boost over EGT, both cups turned to the driver's eye."""
    def pillar(h):  # the trim's inner face at height h, along the probed pillar line
        f = (h - 0.999) / (1.43 - 0.999)
        t = Vector((-0.77 + f * 0.22, 0.893 - f * 0.513, Z(h)))
        loc, n, _, _ = bvh.ray_cast(EYE, (t - EYE).normalized(), 2.0)
        return loc, n
    (b0, n0), (b1, n1) = pillar(1.115), pillar(1.225)
    up = (b1 - b0).normalized()
    npil = (n0 + n1).normalized()
    o = []
    for b, deg in ((b0, 160), (b1, 120)):
        c = b + npil * 0.032
        o += gauge(frame(c, EYE - c, up), deg)
    mid = (b0 + b1) / 2 + npil * 0.010
    shell = G.rbox("pod_shell", 0, 0, 0, 0.060, (b1 - b0).length, 0.020, "trim", bevel=0.007, segs=3)  # cup to cup
    o.append(placed(shell, frame(mid, npil, up)))
    for b in (b0, b1):  # the cups' necks blend into the shell, kept behind the turned faces
        c = b + npil * 0.010
        o.append(placed(G.cylinder("pod_neck", (0, 0, 0), 0.026, 0.016, "z", "trim", 24), frame(c, npil, up)))
    return o


# ------------------------------------------------------------------ engine bay (engine_bay.py layout)

def strut_brace(bar="alu", ends="red"):
    """bar between the strut tops (alloy, or red powder coat), anodised end brackets bolted over the caps."""
    from engine_bay import bonnet_h
    y, h = D.FRONT_AXLE, bonnet_h(D.FRONT_AXLE) - 0.095 + 0.02  # on the strut top caps
    o = [tube("brace_bar", [(-0.60, y, h + 0.028), (0.60, y, h + 0.028)], 0.016, bar, 14)]
    for s in (-1, 1):
        o.append(G.cylinder("brace_plate", UB.P((s * 0.66, y, h + 0.004)), 0.060, 0.008, "z", ends, 20))
        o.append(box("brace_bracket", (s * 0.625, y, h + 0.02), (0.07, 0.04, 0.032), ends, 0.004))
        for k in range(3):
            a = math.radians(90 + 120 * k)
            o.append(G.cylinder("brace_nut", UB.P((s * 0.66 + 0.042 * math.cos(a), y + 0.042 * math.sin(a), h + 0.012)),
                                0.008, 0.01, "z", "steel", 6))
    return o


# ------------------------------------------------------------------ load area

def ply_lining(bvh):
    """tradesman fit-out of the load area: 9 mm ply sheets over the hardboard side lining, square ply boxes over the
    wheel-arch humps, alu capping along the top edge (the floor is ply already)."""
    import interior as INT
    fh, yr, hc, r, top = INT.FLOOR_H, D.REAR_AXLE, D.WHEEL_R, 0.42, 1.02  # as interior.cargo()
    a0 = math.asin((fh - hc) / r)
    ya, yb = yr + r * math.cos(a0), yr - r * math.cos(a0)  # the humps meet the floor here
    box_top, box_in = 0.775, 0.525
    o = []
    for s in (-1, 1):
        def wall(y0, y1, h0, h1):  # innermost face of the hardboard lining over the span
            hits = [ray(bvh, (0, y0 + (y1 - y0) * i / 6, Z(h0 + (h1 - h0) * j / 4)), (s, 0, 0))
                    for i in range(7) for j in range(5)]
            return min(abs(h.x) for h in hits if h)
        for y0, y1, h0 in ((-0.43, ya, fh), (ya - 0.012, yb + 0.012, box_top), (yb, -1.99, fh)):
            w = wall(y0, y1, max(h0, 0.80) + 0.02, top - 0.03)
            ym, L = (y0 + y1) / 2, abs(y1 - y0)
            o.append(box("ply_side", (s * (w - 0.0055), ym, (h0 + top) / 2), (0.009, L, top - h0), "ply"))
            o.append(box("ply_cap", (s * (w - 0.012), ym, top + 0.004), (0.026, L, 0.008), "alu", 0.001))
            for y in (y0 - 0.03 * (1 if y1 < y0 else -1), ym, y1 + 0.03 * (1 if y1 < y0 else -1)):
                for h in (h0 + 0.04, top - 0.04):  # screws
                    o.append(G.cylinder("ply_screw", UB.P((s * (w - 0.010), y, h)), 0.005, 0.003, "x", "chrome", 8))
        # arch box: lid, inner face, both ends, an alu nosing on the lid's edge
        w = wall(ya, yb, 0.80, 0.95) - 0.010
        xm, xw = s * (box_in + w) / 2, w - box_in
        yl, yr0 = yb - 0.012, ya + 0.012
        o.append(box("arch_lid", (xm, (yl + yr0) / 2, box_top - 0.0045), (xw, yr0 - yl, 0.009), "ply"))
        o.append(box("arch_in", (s * (box_in + 0.0045), (yl + yr0) / 2, (fh + box_top) / 2), (0.009, yr0 - yl, box_top - fh), "ply"))
        for y in (yl + 0.0045, yr0 - 0.0045):
            o.append(box("arch_end", (xm, y, (fh + box_top) / 2), (xw, 0.009, box_top - fh), "ply"))
        o.append(box("arch_nose", (s * (box_in - 0.002), (yl + yr0) / 2, box_top - 0.004), (0.014, yr0 - yl + 0.01, 0.014), "alu", 0.002))
    return o


def racking(bvh):
    """powder-coated steel shelving down the passenger side of the load area: three lipped shelves on corner
    uprights (the middle uprights stop on the lowest shelf, clear of the wheel-arch hump)."""
    import interior as INT
    fh, y0, y1, d = INT.FLOOR_H, -0.52, -1.90, 0.30
    shelves = (0.82, 1.12, 1.40)
    rin = ray(bvh, (0.40, -1.2, Z(1.0)), (0, 0, 1), 2.0)
    assert rin and rin.z - D.GROUND > shelves[-1] + 0.12, rin  # top shelf clears the roof
    walls = [ray(bvh, (0, y, Z(h)), (1, 0, 0)) for y in (y0, (y0 + y1) / 2, y1) for h in shelves + (fh + 0.1,)]
    xb = min(w.x for w in walls if w) - 0.012
    xf, ym, L, top = xb - d, (y0 + y1) / 2, abs(y1 - y0), shelves[-1] + 0.05
    o = []
    for y in (y0 + 0.02, y1 - 0.02):
        for x in (xb - 0.018, xf + 0.018):
            o.append(box("rack_up", (x, y, (fh + top) / 2), (0.036, 0.036, top - fh), "pgrey", 0.002))
    for x in (xb - 0.018, xf + 0.018):
        o.append(box("rack_up", (x, ym, (shelves[0] + top) / 2), (0.036, 0.036, top - shelves[0]), "pgrey", 0.002))
    for h in shelves:
        o.append(box("rack_shelf", ((xb + xf) / 2, ym, h), (d, L, 0.012), "steel"))
        o.append(box("rack_lip", (xf + 0.006, ym, h + 0.025), (0.012, L, 0.05), "pgrey", 0.002))
        o.append(box("rack_back", (xb - 0.006, ym, h + 0.03), (0.012, L, 0.06), "pgrey", 0.002))
    for y in (y0 + 0.02, y1 - 0.02):  # cross braces at the ends
        o.append(tube("rack_x", [(xb - 0.018, y, fh + 0.05), (xf + 0.018, y, shelves[0] - 0.02)], 0.006, "pgrey", 6))
    return o


def sub_box(parts):
    """carpeted twin-10" sub box behind the bulkhead facing the rear doors, amplifier on top."""
    import interior as INT
    fh, x0, yf, w, dp, hb = INT.FLOOR_H, -0.04, -0.62, 0.64, 0.36, 0.36
    yb = yf - dp
    o = [box("sub_box", (x0, (yf + yb) / 2, fh + hb / 2), (w, dp, hb), "carpet", 0.012)]
    prof = [(0.130, 0.0), (0.130, 0.024), (0.118, 0.026), (0.106, 0.034), (0.095, 0.026), (0.042, 0.004),
            (0.038, 0.007), (0.024, 0.017), (0.0, 0.020)]
    for dx in (-0.155, 0.155):
        sub = turned("sub", prof, (x0 + dx, yb, fh + hb / 2), ["chrome", "rubber", "trim"],
                     [2, 0, 1, 1, 2, 2, 2, 2], 32, rearward=True)
        # lathe faces point away from the axis, so the concave cone faced into the box (culled from the doors):
        # face the rear doors, keeping the rim band facing out
        cen = UB.P((x0 + dx, yb, fh + hb / 2))
        G.orient_faces(sub, lambda c, cen=cen: Vector((c.x - cen.x, 0, c.z - cen.z)).normalized() * 0.3 + Vector((0, -1, 0)))
        o.append(sub)
        for k in range(8):  # trim-ring screws
            a = 2 * math.pi * k / 8
            o.append(G.cylinder("sub_screw", UB.P((x0 + dx + 0.124 * math.cos(a), yb - 0.026, fh + hb / 2 + 0.124 * math.sin(a))),
                                0.004, 0.004, "y", "chrome", 6))
    ha = fh + hb + 0.025  # amp: brushed body, black end caps, cooling fins, power LED
    o.append(box("amp", (x0, (yf + yb) / 2, ha), (0.34, 0.22, 0.05), "alu", 0.008))
    for s in (-1, 1):
        o.append(box("amp_cap", (x0 + s * 0.175, (yf + yb) / 2, ha), (0.02, 0.23, 0.056), "trim", 0.004))
    for k in range(9):
        o.append(box("amp_fin", (x0 - 0.12 + 0.03 * k, (yf + yb) / 2, ha + 0.03), (0.006, 0.20, 0.012), "alu"))
    o.append(G.cylinder("amp_led", UB.P((x0 + 0.14, (yf + yb) / 2 - 0.111, ha + 0.01)), 0.003, 0.004, "y", "red", 8))
    return o


def half_cage(bvh):
    """bolt-in half cage on the load side of the bulkhead: a red main hoop following the box walls and roof, a
    diagonal, a harness bar, and two rear stays down onto the wheel-arch humps; feet plates bolted down. The hoop
    leans with the partition (extra_1), 15 mm behind its load-side ribs, so the diagonal passes between it and the
    racking mod's front uprights (y -0.482)."""
    import interior as INT
    fh, r = INT.FLOOR_H, 0.019

    def yh(h):  # hoop centreline: partition plane, back by the ribs (17 mm), a 15 mm gap and the tube
        return INT.PART_Y0 - INT.PART_LEAN * (h - fh) - 0.051
    # top bar 3 cm under the roof where it is lowest along the bar (the roof's corner radius starts at |x| ~0.55)
    top = min(ray(bvh, (x, yh(1.75), Z(1.2)), (0, 0, 1), 1.5).z for x in (-0.55, -0.4, 0, 0.4, 0.55)) - D.GROUND - r - 0.03
    assert 1.5 < top < 1.9, top

    def wx(h):  # inner wall half-width at height h, minus the tube and a gap
        hits = [ray(bvh, (0, yh(h), Z(h)), (s, 0, 0), 1.2) for s in (-1, 1)]
        gap = 0.045 if h < 1.08 else 0.035  # clear of the ply lining mod (9 mm sheet, 26 mm alu capping at h 1.02)
        return min(abs(hit.x) for hit in hits if hit) - r - gap  # and above it of the bare wall's ribs
    hs = (fh + 0.02, 0.9, 1.07, 1.3, top - 0.12)
    side = [(wx(h), h) for h in hs]
    hoop = [(-x, yh(h), h) for x, h in side] + [(-side[-1][0] + 0.15, yh(top), top), (side[-1][0] - 0.15, yh(top), top)] + \
           [(x, yh(h), h) for x, h in reversed(side)]
    o = [tube("cage_hoop", hoop, r, "red", 12, 6),  # diagonal low on the racking side: it passes in front of the shelves
         tube("cage_diag", [(side[0][0] - 0.03, yh(fh + 0.06), fh + 0.06), (-side[-1][0] + 0.10, yh(top - 0.03), top - 0.03)],
              r * 0.9, "red", 12),
         tube("cage_harness", [(-wx(0.95), yh(0.95), 0.95), (wx(0.95), yh(0.95), 0.95)], r * 0.9, "red", 12)]
    # stays: from the hoop's upper side post back along the wall (behind the racking's shelves, which stop at
    # |x| 0.528) onto the arch humps; the foot is a riser from the bare hump (h 0.735) to 14 mm over a ply lid (0.775)
    ya, ha, (xu, hu) = D.REAR_AXLE, 0.775, side[-1]
    for s in (-1, 1):
        o.append(tube("cage_stay", [(s * xu, yh(hu), hu), (s * 0.66, -0.95, 1.25), (s * 0.66, ya, ha + 0.02)],
                      r * 0.9, "red", 12, 6))
        o.append(box("cage_foot", (s * side[0][0], yh(fh), fh + 0.003), (0.08, 0.08, 0.006), "steel", 0.002))
        o.append(box("cage_foot", (s * 0.66, ya, (0.735 + ha + 0.014) / 2), (0.08, 0.08, ha + 0.014 - 0.735), "steel", 0.002))
    return o


def twin_tips(stub):
    """the stock tail route into a collector and two chrome tips side by side, ending 3 cm past the stock tip; a
    smoke bone at each (stock tail on misc_a, hidden)."""
    x, y, h = stub
    h -= 0.008  # just under the stock / utility bumper's corner (bottom h 0.326)
    o = [tube("twin_pipe", UB.TAIL + [(x, y + 0.30, h)], 0.021, "exhaust", 12, 6),
         box("twin_collector", (x, y + 0.20, h), (0.12, 0.08, 0.05), "exhaust", 0.012)]
    bones = {}
    for k, dx in enumerate((-0.042, 0.042)):
        o.append(G.cylinder("twin_tip", UB.P((x + dx, y + 0.07, h)), 0.032, 0.22, "y", "chrome", 18))
        o.append(G.cylinder("twin_tip_in", UB.P((x + dx, y - 0.035, h)), 0.027, 0.02, "y", "exhaust", 18))
        bones["exhaust_%d" % (k + 2)] = (x + dx, y - 0.04, h)
    return o, bones


def stack(bvh):
    """upswept chrome stack behind the cab ('dirty diesel' joke): out of the rear box, forward under the sill and
    straight up the body side behind the cab door to above the roof, the top turned rearward; three brackets."""
    y = -0.32  # just behind the cab door
    xs = {h: (abs(hit.x) if hit else 0.86) for h in (0.5, 1.0, 1.5, 1.8)
          for hit in [ray(bvh, (-1.5, y, Z(h)), (1, 0, 0), 1.2)]}
    # outboard of the side steps (|x| 0.94 at h 0.21-0.27), fed under them and the skirts / sliders (bottoms h >= 0.205)
    x = -max(max(xs.values()) + 0.06, 0.985)
    o = [tube("stack_low", [UB.BOX_OUT, (-0.30, -1.27, 0.18), (-0.40, -1.18, 0.175), (-0.40, -1.05, 0.17),
                            (-0.62, -0.60, 0.17), (x + 0.10, y - 0.03, 0.17),
                            (x, y, 0.17), (x, y, 0.30)], 0.024, "exhaust", 12, 6),
         tube("stack", [(x, y, 0.30), (x, y, 1.20), (x, y, 1.96), (x, y - 0.03, 2.03), (x, y - 0.11, 2.06)],
              0.034, "chrome", 16, 6)]
    for h, xb in xs.items():
        if h > 0.6:  # brackets back to the body
            o.append(box("stack_bracket", ((x - xb) / 2, y, h), (abs(x) - xb + 0.01, 0.03, 0.025), "trim", 0.003))
    o.append(tube("stack_hanger", [(-0.60, -0.62, 0.17), (-0.60, -0.62, 0.27)], 0.008, "rubber", 8))
    return o, {"exhaust_2": (x, y - 0.12, 2.06)}


# ------------------------------------------------------------------ roof

ROOF_H = Z(1.862)  # box roof top (probed z 1.312 at x 0)


def window_guard(parts, glass):
    """security grille over a rear door window: black bars 12 mm off the glass, verticals every 6 cm clipped to
    the glass outline, three horizontals."""
    g = parts[glass]
    bvh = G.bvh_of([g])
    vs = [g.matrix_world @ v.co for v in g.data.vertices]
    x0, x1 = min(v.x for v in vs) + 0.025, max(v.x for v in vs) - 0.025
    h0, h1 = min(v.z for v in vs) - D.GROUND, max(v.z for v in vs) - D.GROUND

    def gy(x, h):  # glass surface y, None off the glass
        hit = ray(bvh, (x, -3.0, Z(h)), (0, 1, 0), 2.0)
        return hit.y if hit else None

    def span(x):
        hs = [h0 + (h1 - h0) * k / 60 for k in range(61)]
        on = [h for h in hs if gy(x, h) is not None]
        return (on[0] + 0.02, on[-1] - 0.02) if len(on) > 2 else None
    o = []
    n = max(2, round((x1 - x0) / 0.06))
    for k in range(n + 1):
        x = x0 + (x1 - x0) * k / n
        sp = span(x)
        if sp:
            pts = [(x, gy(x, h) - 0.012, h) for h in (sp[0], (sp[0] + sp[1]) / 2, sp[1])]
            o.append(tube("guard_v", pts, 0.0045, "trim", 8, 3))
    for f in (0.06, 0.5, 0.94):
        h = h0 + (h1 - h0) * f
        xs = [x0 + (x1 - x0) * k / 40 for k in range(41)]
        on = [x for x in xs if gy(x, h) is not None]
        if len(on) > 2:
            pts = [(x, gy(x, h) - 0.017, h) for x in (on[0], (on[0] + on[-1]) / 2, on[-1])]
            o.append(tube("guard_h", pts, 0.006, "trim", 8, 3))
    return o


def roof_spoiler(bvh):
    """paintable lip spoiler on the box roof's rear roll-off, overhanging the barn doors by 6 cm, with a red third
    brake light strip in its trailing edge."""
    def roof_h(x, y):
        hit = ray(bvh, (x, y, 3.0), (0, 0, -1), 4.0)
        return hit.z - D.GROUND if hit and hit.z - D.GROUND > 1.5 else None
    rings = []
    for i in range(21):
        x = -0.53 + 1.06 * i / 20  # inside the roof bars' / racks' rear feet (pads from |x| 0.56)
        h0, h1 = roof_h(x, -1.78), roof_h(x, -1.93)
        if h0 is None or h1 is None:
            continue
        ht = h0 + 0.03  # lip top line
        rings.append([Vector((x, y, Z(h))) for y, h in ((-1.78, h0 + 0.002), (-1.83, ht), (-2.06, ht - 0.03),
                                                        (-2.065, ht - 0.045), (-1.93, h1 + 0.002))])
    ob = G.rings_to_obj("spoiler", rings, True, "paint", cap_front=True, cap_rear=True)
    G.fix_normals(ob)
    hm = roof_h(0, -1.78) + 0.03 - 0.0375
    return [ob, box("third_brake", (0, -2.064, hm), (0.32, 0.006, 0.009), "red")]


def roof_bars(bvh):
    """two black aero bars across the box roof on four feet."""
    o = []
    for y in (-0.95, -1.75):
        o.append(box("rbar", (0, y, 1.94), (1.36, 0.06, 0.022), "trim", 0.006))
        for s in (-1, 1):
            o += bar_foot(bvh, "rbar_foot", s * 0.60, y, 1.93, 0.06, 0.08)
    return o


def roof_rack(bvh):
    """platform rack: tube frame on six feet with flat cross slats."""
    o = roof_feet(bvh, (-0.70, -1.35, -1.90), 1.95)  # rear pair on the roll-off, not over the door header
    h = 1.97
    x0, y0, y1 = 0.63, -2.04, -0.62
    o.append(tube("rack_frame", [(-x0, y0, h), (-x0, y1, h)], 0.016, "trim", 8))
    o.append(tube("rack_frame", [(x0, y0, h), (x0, y1, h)], 0.016, "trim", 8))
    for y in (y0, y1):
        o.append(tube("rack_end", [(-x0, y, h), (x0, y, h)], 0.016, "trim", 8))
    for k in range(1, 8):
        y = y0 + (y1 - y0) * k / 8
        o.append(box("rack_slat", (0, y, h), (2 * x0, 0.04, 0.008), "trim"))
    for s in (-1, 1):  # low side rails, a classic platform-rack touch
        o.append(tube("rack_rail", [(s * x0, y0, h + 0.07), (s * x0, y1, h + 0.07)], 0.012, "trim", 8))
        for y in (y0, (y0 + y1) / 2, y1):
            o.append(tube("rack_post", [(s * x0, y, h), (s * x0, y, h + 0.07)], 0.010, "trim", 6))
    return o


def roof_feet(bvh, ys, top):
    o = []
    for y in ys:
        for s in (-1, 1):
            o += bar_foot(bvh, "rack_foot", s * 0.60, y, top, 0.05, 0.07)
    return o


def bar_foot(bvh, name, x, y, top, w, d):
    """roof-bar foot standing on the roof: rubber pad, body, and a clamp housing round the bar on top."""
    hit = ray(bvh, (x, y, 3.0), (0, 0, -1))
    hz = (hit.z if hit else 1.245) - D.GROUND
    return [conform(box(name, (x, y, (hz + top) / 2), (w, d, top - hz), "trim", 0.008), bvh, hz + 0.009, 0.0),
            conform(box(name + "_pad", (x, y, hz + 0.002), (w + 0.02, d + 0.02, 0.012), "rubber", 0.003), bvh, 9.0, 0.004),  # whole pad drapes
            box(name + "_cap", (x, y, top + 0.012), (w + 0.014, d + 0.016, 0.05), "trim", 0.008)]


def ladder_rack(bvh):
    """two bars with end stops and an alloy ladder running forward over the cab."""
    o = []
    for y in (-0.80, -1.85):
        o.append(box("lbar", (0, y, 1.94), (1.36, 0.06, 0.03), "trim", 0.006))
        for s in (-1, 1):
            o += bar_foot(bvh, "lbar_foot", s * 0.60, y, 1.93, 0.06, 0.08)
            o.append(box("lbar_stop", (s * 0.66, y, 2.0), (0.025, 0.05, 0.10), "trim", 0.006))
    h = 1.98
    for s in (-1, 1):
        o.append(box("ladder_rail", (s * 0.21, -0.85, h), (0.025, 2.60, 0.065), "alu", 0.004))
    for k in range(9):
        y = -2.05 + k * 0.30
        o.append(G.cylinder("ladder_rung", UB.P((0, y, h)), 0.014, 0.42, "x", "alu", 8))
    for y in (-0.80, -1.85):  # a hook clamp per rail per bar: post outboard of the rail, padded arm over it, knob
        for s in (-1, 1):
            o.append(box("lclamp_post", (s * 0.236, y, 1.994), (0.016, 0.03, 0.078), "trim", 0.003))
            o.append(box("lclamp_arm", (s * 0.221, y, 2.020), (0.046, 0.03, 0.012), "trim", 0.003))
            o.append(box("lclamp_pad", (s * 0.210, y, 2.0135), (0.028, 0.028, 0.004), "rubber"))
            o.append(G.cylinder("lclamp_knob", UB.P((s * 0.236, y, 2.036)), 0.014, 0.012, "z", "trim", 10))
    return o


def turned(name, prof, c, mats, prof_mats=None, segs=24, rearward=False):
    """lathe a (radius, height) profile about the vertical axis standing at c (x, y, h), or facing rearward (-y)."""
    ob = G.lathe(name, prof, segs, mats, prof_mats)
    rot = Matrix.Rotation(-math.pi / 2, 4, "Z") if rearward else Matrix.Rotation(-math.pi / 2, 4, "Y")  # lathe x -> -y / up
    ob.data.transform(Matrix.Translation(UB.P(c)) @ rot)
    return ob


def roof_h(bvh, x, y):
    hit = ray(bvh, (x, y, 3.0), (0, 0, -1), 4.0)
    return hit.z - D.GROUND if hit else 1.85


def roof_box(bvh):
    """titan-grey cargo box on the roof bars: rounded section, nose sloping down and narrowing, chrome lock."""
    o = roof_bars(bvh)
    y0, y1, b, a0, h0, n = -1.95, -0.60, 1.955, 0.42, 0.30, 4.0
    def sec(u):  # section height, half width
        f = (max(0.0, u - 0.62) / 0.38) ** 2  # nose taper
        r = math.sin(min(1.0, u / 0.07) * math.pi / 2)  # rounded tail
        return h0 * (1 - 0.72 * f) * (0.78 + 0.22 * r), a0 * (1 - 0.22 * f) * (0.93 + 0.07 * r)
    lids, bases = [], []
    for i in range(29):
        u = i / 28
        y = y0 + (y1 - y0) * u
        hh, a = sec(u)
        ring = []
        for k in range(32):
            t = 2 * math.pi * k / 32
            c, s = math.cos(t), math.sin(t)
            ring.append(Vector((a * math.copysign(abs(c) ** (2 / n), c), y,
                                Z(b + hh / 2 + hh / 2 * math.copysign(abs(s) ** (2 / n), s)))))
        mid = Z(b + hh / 2)  # lid / base split: k 0 and 16 sit on it, the sides vertical there
        lids.append([Vector((v.x * 1.015, v.y, v.z)) for v in ring[:17]])  # lid overhangs the base ~6 mm
        q0, q16 = ring[0].copy(), ring[16].copy()
        q0.z = q16.z = mid - 0.025  # 2.5 cm dark seam band round the top of the base
        bases.append([ring[16], q16] + ring[17:] + [q0, ring[0]])
    lid = G.rings_to_obj("roofbox", lids, True, "grey", cap_front=True, cap_rear=True)
    base = G.rings_to_obj("roofbox_base", bases, True, "grey", cap_front=True, cap_rear=True)
    for ob in (lid, base):
        G.fix_normals(ob)
    G.set_face_mat(lid, lambda c, nr: nr.z < -0.9, "trim")
    band = lambda c: Z(b + sec((c.y - y0) / (y1 - y0))[0] / 2) - 0.0125  # centre height of the seam band at c.y
    G.set_face_mat(base, lambda c, nr: abs(nr.z) < 0.5 and abs(c.z - band(c)) < 0.006, "trim")
    o += [lid, base]
    o.append(G.cylinder("roofbox_lock", UB.P((a0 * 1.015 + 0.003, -1.30, b + h0 * 0.62)), 0.014, 0.01, "x", "chrome", 16))
    return o


BEACONS = []  # dome centres (model space), for the car's script that draws the beacons' rotating light (client.lua)


def beacons(bvh):
    """pair of amber rotating-beacon domes on the back corners of the cab roof: clear of the sunroof (|x| < 0.35), the
    spot-lamp bar and every box-roof rack, so the roof lights fit with any of them. GTA's own beacons are base-car
    sirens (which take the horn key), so the car's script draws the light (BFK_BEACON_POS)."""
    o = []
    BEACONS.clear()
    for s in (-1, 1):
        x, y = s * 0.45, -0.10
        prof = [(0.0, 0.0), (0.07, 0.0), (0.07, 0.030), (0.058, 0.036), (0.058, 0.110), (0.047, 0.138),
                (0.024, 0.152), (0.0, 0.155)]
        hb = roof_h(bvh, x, y) - 0.004
        assert 1.55 < hb < 1.65, hb  # on the cab roof's flat, not its slope up to the box
        o.append(conform(turned("beacon", prof, (x, y, hb), ["trim", "amber"], [0, 0, 0, 1, 1, 1, 1], 28), bvh, hb + 0.001, 0.004))
        BEACONS.append((x, y, Z(hb + 0.09)))
    return o


def mushroom_vent(bvh):
    """body-colour mushroom vent on the middle of the box roof, dark gap under the cap."""
    prof = [(0.0, 0.0), (0.125, 0.0), (0.125, 0.012), (0.046, 0.019), (0.046, 0.046), (0.132, 0.046),
            (0.137, 0.062), (0.112, 0.087), (0.0, 0.097)]
    return [turned("vent", prof, (0, -1.40, roof_h(bvh, 0, -1.40) - 0.004), ["paint", "trim"], [0, 0, 0, 1, 1, 0, 0, 0], 32)]


def spot_bar(bvh):
    """black lamp bar across the cab roof behind the windscreen header with four round spot lamps."""
    y, h = 0.20, 1.59
    o = [tube("sbar", [(-0.58, y, h), (0.58, y, h)], 0.018, "trim", 10)]
    for s in (-1, 1):
        x = s * 0.46  # on the flat of the cab roof (it is only ~1.0 m wide here)
        hz = roof_h(bvh, x, y)
        assert hz > 1.45, hz
        o.append(box("sbar_foot", (x, y, (hz + h) / 2), (0.05, 0.06, h - hz), "trim", 0.006))
    for x in (-0.41, -0.14, 0.14, 0.41):  # left pair extra light 3, right pair 4 (as youga3's roof bar)
        o.append(box("sbar_bracket", (x, y + 0.01, h + 0.035), (0.025, 0.03, 0.06), "trim", 0.003))
        o += spot_lamp((x, y + 0.075, h + 0.075), 0.058, lid=3 if x < 0 else 4)
    return o, {**light_bone(3, (-0.275, y + 0.08, h + 0.075)), **light_bone(4, (0.275, y + 0.08, h + 0.075))}


# ------------------------------------------------------------------ engine bay (PD130 tuning)
# from the user's reference photos of tuned PD130 bays and Darkside Developments' parts: silicone hose kits, cone
# filter induction, uprated side-mount / front-mount intercoolers with alloy pipework, cover delete + catch can.
# Each hides the stock piece it replaces: misc_c cover, misc_d air box + duct, misc_f coolant hoses, misc_g side-mount.
MOD_MATS = {"sil_red": (0.62, 0.05, 0.04), "sil_blue": (0.05, 0.20, 0.62), "sil_yellow": (0.85, 0.62, 0.04),
            "crackle": (0.50, 0.04, 0.03), "cone_red": (0.60, 0.05, 0.05), "cone_blue": (0.06, 0.18, 0.60)}  # = rig_export


def soft(o):
    G.smooth(o, 40)
    return o


def ring(name, p, q, r, w, mat):
    """a band of width w round the line p -> q at p (hose clamp, joiner end): a short capped tube."""
    p, q = Vector(p), Vector(q)
    d = (q - p).normalized() * (w / 2)
    return soft(tube(name, [tuple(p - d), tuple(p + d)], r, mat, 16))


def boost_pipe(name, pts, r, pipe, joiner):
    """a pipe (polished alloy or silicone) through (x, y, h) points with a silicone joiner and two clamps at each end."""
    o = [soft(tube(name, pts, r, pipe, 14))]
    for a, b in ((pts[0], pts[1]), (pts[-1], pts[-2])):
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        if joiner != pipe:
            o.append(soft(tube(name + "_joiner", [tuple(a), tuple(a + d * 0.07)], r + 0.004, joiner, 14)))
        for t in (0.018, 0.055):
            o.append(ring(name + "_clamp", tuple(a + d * t), tuple(b), r + 0.0065, 0.012, "steel"))
    return o


def billet_inlet():
    """a CNC billet inlet manifold in place of the cast one and its flap / EGR housing (misc_o), the EGR pipe deleted
    and its port on the exhaust manifold blanked. Built in the engine's frame (parts/engines/pd130: +Y = intake
    side), then placed with it; the intercooler hose meets its inlet where it met the flap housing."""
    import pd_mount as PD
    B = (-0.132, -0.044, 0.044, 0.132)  # pd130 BORES
    o = [G.rbox("billet_plenum", 0.0075, 0.148, 0.272, 0.29, 0.054, 0.086, "alu", bevel=0.008, segs=3),
         G.rbox("billet_lid", 0.012, 0.176, 0.272, 0.24, 0.006, 0.058, "alu", bevel=0.002)]  # machined top plate
    for k in (-1, 1):  # milled ribs either side of the plate
        o.append(G.rbox("billet_rib", 0.012, 0.177, 0.272 + k * 0.036, 0.26, 0.006, 0.006, "alu", bevel=0.0015))
    for x in B:
        for dz in (-0.036, 0.036):  # cap screws into the head through the flange
            o.append(G.cylinder("billet_bolt", (x, 0.176, 0.272 + dz), 0.0045, 0.006, "y", "steel", 8))
    for x in (-0.095, 0.12):  # lid screws
        o.append(G.cylinder("billet_bolt", (x, 0.18, 0.272), 0.0035, 0.004, "y", "steel", 8))
    # inlet: a machined tube where the flap housing was, the intercooler hose clamped on at x -0.08
    o += [G.cylinder("billet_inlet", (-0.045, 0.21, 0.272), 0.036, 0.086, "x", "alu", 24),
          G.cylinder("billet_inlet_end", (-0.0015, 0.21, 0.272), 0.033, 0.004, "x", "red", 24),  # anodised end cap
          G.rbox("billet_neck", -0.035, 0.188, 0.272, 0.06, 0.03, 0.056, "alu", bevel=0.004),
          G.cylinder("billet_ring", (-0.074, 0.21, 0.272), 0.0385, 0.008, "x", "red", 24)]  # anodised hose stop
    # EGR delete: blanking plate + two bolts on the exhaust manifold's EGR port (the pipe left it heading -X)
    o.append(G.rbox("egr_blank", -0.143, -0.165, 0.262, 0.005, 0.034, 0.034, "alu", bevel=0.002))
    for dz in (-0.011, 0.011):
        o.append(G.cylinder("egr_bolt", (-0.147, -0.165, 0.262 + dz), 0.004, 0.004, "x", "steel", 8))
    m = PD.matrix()
    for ob in o:
        ob.data.transform(m)
        soft(ob)
    return o


def cover_finish(parts, mat):
    """the stock engine cover (misc_c) with its plastic shell in another finish (body colour or red wrinkle paint);
    the alloy badge plate stays alloy."""
    o = G.copy_obj(parts["misc_c"])
    for i, m in enumerate(o.data.materials):
        if m and m.name.startswith("eplastic"):
            o.data.materials[i] = G.MATS[mat]
    return [o]


_TREES = {}  # part name -> BVH, built once per build for routing and the clash report


FRONT_CUT = 1.93  # FMIC pipes may pass the front panel's legs ahead of this y (real installs trim them)


def bay_trees(parts, off=(), front_cut=False):
    """obstacles a mod's pipes route round: the van with its engine bay (less its front panel with front_cut), front
    bumper and headlamps, the stock misc pieces the mod keeps."""
    import router as R
    names = ("chassis_cut" if front_cut else "chassis", "bumper_f", "headlight_l", "headlight_r") + \
        tuple(b for b in ("misc_c", "misc_d", "misc_f", "misc_g") if b not in off)
    for n in names:
        if n not in _TREES:
            _TREES[n] = R.tree([parts["chassis"]], lambda c: c.y < FRONT_CUT) if n == "chassis_cut" else R.tree([parts[n]])
    return [_TREES[n] for n in names]


def bay_route(key, parts, off, a, b, r, da, db, over_cover=False, front_cut=False, stub=0.05):
    """router.route() under the bonnet and (unless over_cover) not across the engine cover, cached by key (the colour
    variants of a mod share their runs)."""
    import router as R
    from engine_bay import bonnet_h, COVER_BOX
    if key not in _TREES:
        pts = R.route(a, b, r, bay_trees(parts, off, front_cut), da, db, ceiling=lambda y: bonnet_h(y) - 0.035,
                      keep_out=[] if over_cover else [COVER_BOX], stub=stub)
        if pts is None:
            print("[mods] NO ROUTE", key, flush=True)
            pts = [a, b]
        print("[mods] route", key, [tuple(round(v, 2) for v in p) for p in pts], flush=True)
        _TREES[key] = pts
    return _TREES[key]


def catch_can(parts):
    """cover delete: the cover comes off and a billet catch can goes on the right of the bay, hosed to the cam-cover
    breather (the stock hose runs on from there to the turbo inlet)."""
    import pd_mount as PD
    import router as R
    from engine_bay import bonnet_h, WING_X
    key = "can_spot"
    if key not in _TREES:
        _TREES[key] = R.spot((0.48, 1.52, 0.84), 0.04, 0.075, bay_trees(parts, ["misc_c"]), lambda y: bonnet_h(y) - 0.035)
        print("[mods] catch can at", _TREES[key], flush=True)
    x, y, h = _TREES[key] or (0.48, 1.52, 0.84)
    o = [soft(G.cylinder("can_body", UB.P((x, y, h)), 0.034, 0.10, "z", "alu", 24)),
         soft(G.cylinder("can_lid", UB.P((x, y, h + 0.056)), 0.037, 0.012, "z", "red", 24)),
         soft(G.cylinder("can_base", UB.P((x, y, h - 0.056)), 0.037, 0.012, "z", "red", 24)),
         soft(G.cylinder("can_drain", UB.P((x, y, h - 0.068)), 0.008, 0.014, "z", "steel", 8)),
         box("can_bracket", ((x + 0.035 + WING_X) / 2, y, h), (max(WING_X - x - 0.035, 0.01), 0.04, 0.004), "trim")]  # to the wing
    for k in range(3):  # machined grip grooves round the body
        o.append(soft(G.cylinder("can_band", UB.P((x, y, h - 0.025 + k * 0.025)), 0.0355, 0.004, "z", "alu", 24)))
    o.append(G.cylinder("can_barb", UB.P((x + 0.015, y - 0.02, h + 0.066)), 0.007, 0.012, "z", "alu", 10))  # vent
    o.append(G.cylinder("can_barb", UB.P((x - 0.045, y, h + 0.045)), 0.007, 0.024, "x", "alu", 10))  # inlet, side of the lid
    br = PD.to_van((0.17, -0.07, 0.365))  # cam-cover breather
    hose = bay_route("can_hose", parts, ["misc_c"], (x - 0.055, y, h + 0.045), br, 0.009, (-1, 0, 0), (0, 0, 1), over_cover=True,
                     stub=0.03)
    o.append(soft(tube("can_hose", hose, 0.009, "sil_red", 8)))
    # vent off the lid's rear edge, back and down to a filter behind the can: the strut-brace mod's bar can run over
    # the lid (2 mm clear) when the can lands under it
    o.append(soft(tube("can_vent", [(x + 0.015, y - 0.02, h + 0.07), (x + 0.015, y - 0.035, h + 0.068),
                                    (x + 0.015, y - 0.05, h + 0.058)], 0.006, "sil_red", 8)))
    o.append(soft(G.cylinder("can_vent_filter", UB.P((x + 0.015, y - 0.07, h + 0.058)), 0.012, 0.03, "y", "cone_red", 12)))
    return o


def pleated_cone(name, a, b, r0, r1, mat, pleats=28, depth=0.006, rings=6):
    """a cone filter element: pleated (star-section) cone from radius r0 at a to r1 at b, (x, y, h) points."""
    a, b = UB.P(a), UB.P(b)
    ax = (b - a).normalized()
    u = ax.orthogonal().normalized()
    v = ax.cross(u)
    n, verts = pleats * 2, []
    for i in range(rings + 1):
        t = i / rings
        c, r = a + (b - a) * t, r0 + (r1 - r0) * t
        verts += [c + (u * math.cos(2 * math.pi * k / n) + v * math.sin(2 * math.pi * k / n)) * (r - depth * (k % 2))
                  for k in range(n)]
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(rings) for k in range(n)]
    return G.mesh_obj(name, verts, faces, mat)


def cone_filter(parts, colour, shield=False):
    """induction kit: the air box and its duct out (misc_d), a polished pipe from the turbo inlet hose to a pleated
    cotton cone filter where the box was; with `shield` a Darkside RamAir-style alloy heat shield round it."""
    import pd_mount as PD
    air = PD.point("air_in")
    a, b = (0.47, 1.64, 0.60), (0.455, 1.86, 0.665)  # cone axis, in and under the air box's old space
    elbow = (air[0] + 0.015, air[1], air[2])  # silicone elbow off the turbo inlet, turning up (it faces the wing)
    pipe = bay_route("ind_pipe", parts, ["misc_d"], elbow, (a[0], a[1] - 0.015, a[2]), 0.028, (0, 0, 1), (0, -1, 0))
    o = boost_pipe("ind_pipe", pipe, 0.028, "chrome", "sil_" + colour)
    o.append(soft(tube("ind_hose", [air, elbow], 0.03, "sil_" + colour, 14)))
    o.append(soft(G.cylinder("cone_flange", UB.P(a), 0.040, 0.03, "y", "rubber", 20)))
    o.append(ring("cone_clamp", a, b, 0.042, 0.012, "steel"))
    ax = Vector(b) - Vector(a)
    at = lambda t: tuple(Vector(a) + ax * t)  # noqa: E731
    o.append(soft(pleated_cone("cone_element", at(0.07), at(0.96), 0.042, 0.072, "cone_" + colour)))
    o.append(soft(tube("cone_cap", [at(0.96), at(1.0)], 0.075, "chrome", 28)))
    o.append(soft(tube("cone_badge", [at(1.0), at(1.02)], 0.035, "rubber", 20)))
    if shield:  # wall on the engine side, lid under the bonnet, foam seal along the lid's top edge
        o += [box("shield_wall", (0.385, 1.76, 0.635), (0.004, 0.24, 0.19), "alu", 0.002),
              box("shield_lid", (0.465, 1.76, 0.735), (0.16, 0.24, 0.004), "alu", 0.002),
              box("shield_seal", (0.465, 1.76, 0.745), (0.15, 0.22, 0.014), "rubber", 0.004)]
    return o


def hybrid_compressor():
    """a hybrid turbo (Darkside-style 52 mm GT1749V hybrid) on the stock core: a bigger, machined compressor cover
    with a red anodised band, the stock inlet neck kept so the inlet hose and clamp still fit; the cast cover is on
    misc_p. Engine frame (pd130 exhaust_turbo: axis along X at TY, TZ), then placed with it."""
    import pd_mount as PD
    ty, tz, x0 = -0.24, 0.05, -0.025  # pd130 TY, TZ; the stock cover starts at x -0.025
    prof = [(0.0, 0.0), (0.056, 0.0), (0.066, 0.009), (0.066, 0.052), (0.052, 0.06), (0.033, 0.07), (0.027, 0.092),
            (0.021, 0.092), (0.021, 0.1), (0.0, 0.1)]  # (radius, x along the axis); from 0.07 on as the stock cover
    o = [G.lathe("hy_cover", prof, 28, ["alu"])]
    o[0].data.transform(Matrix.Translation((x0, ty, tz)))
    o.append(G.cylinder("hy_band", (x0 + 0.03, ty, tz), 0.0668, 0.006, "x", "red", 28))
    for k in range(6):  # cover bolts round the back flange
        a = 2 * math.pi * (k + 0.5) / 6
        o.append(G.cylinder("hy_bolt", (x0 + 0.002, ty + 0.06 * math.cos(a), tz + 0.06 * math.sin(a)), 0.0045, 0.006, "x",
                            "steel", 6))
    m = PD.matrix()
    for ob in o:
        ob.data.transform(m)
        soft(ob)
    return o


def big_brakes(s):
    """Big Brake Kit (HYDRO, 'Brake Kit'; hides hub_lf / hub_rf, the stock calipers): a red four-pot caliper over a
    bigger disc, both on the hub bones, which steer but don't spin (the plain disc ring reads the same either way).
    Wheel space as underbody.caliper: between the spoke plate (x <= -0.039) and the backing plate (x >= 0.052), seen
    through the vents (r 0.098-0.150); the ring sits proud of the wheel's own brake face (r 0.118, x -0.028..-0.024)."""
    c = Vector((s * D.TRACK_HALF, D.FRONT_AXLE, D.WHEEL_Z))

    def W(xw, r, a):  # wheel space (x, + inboard; radius; angle up from rear-horizontal) -> world
        return c + Vector((-s * xw, -r * math.cos(a), r * math.sin(a)))

    o = []
    n = 48
    ring = [(0.117, -0.031), (0.158, -0.031), (0.158, -0.021), (0.117, -0.021)]  # (r, x) loop: the disc's friction ring
    verts = [W(xw, r, 2 * math.pi * i / n) for i in range(n) for r, xw in ring]
    faces = [(i * 4 + j, i * 4 + (j + 1) % 4, ((i + 1) % n) * 4 + (j + 1) % 4, ((i + 1) % n) * 4 + j)
             for i in range(n) for j in range(4)]
    disc = G.mesh_obj("bb_disc", verts, faces, "alu")
    G.fix_normals(disc)
    o.append(disc)
    a0, a1, k = math.radians(2), math.radians(78), 10
    prof = [(-0.038, 0.098), (-0.038, 0.166), (-0.030, 0.172), (0.026, 0.172), (0.030, 0.098)]  # (x, r) loop
    m = len(prof)
    verts = [W(xw, r, a0 + (a1 - a0) * i / k) for i in range(k + 1) for xw, r in prof]
    faces = [(q + j, q + (j + 1) % m, q + m + (j + 1) % m, q + m + j) for q in range(0, m * k, m) for j in range(m)]
    faces += [tuple(range(m - 1, -1, -1)), tuple(range(m * k, m * k + m))]
    body = G.mesh_obj("bb_caliper", verts, faces, "red")
    G.fix_normals(body)
    o.append(body)  # no bridge bolts: the outboard face is 1 mm behind the spoke plate
    return G.join(o, "bb_" + ("l" if s < 0 else "r"))


def wheel_trim(s, y):
    """a period full plastic wheel trim over the BF steel wheel at side s (-1 left), axle y: silver, dished out over
    the nuts and cap, ten vent slots, black centre cap; its rim tucks into the steel rim's flange. One per wheel
    bone (Wheel Trims: wheel_lf, linkMods on the other three), so it turns with the wheel."""
    c = Vector((s * D.TRACK_HALF, y, D.WHEEL_Z))
    prof = [(0.0, 0.0965), (0.030, 0.0965), (0.036, 0.0955), (0.040, 0.093), (0.060, 0.0925), (0.120, 0.0905),
            (0.160, 0.0885), (0.185, 0.087), (0.197, 0.0855), (0.203, 0.0825), (0.203, 0.078), (0.199, 0.078),
            (0.199, 0.0815), (0.193, 0.0835), (0.160, 0.0855), (0.120, 0.0875), (0.060, 0.0895), (0.0, 0.0905)]
    trim = G.lathe("trim", prof, 40, ["alu"])  # (radius, x out from the wheel centre plane)
    for k in range(10):  # vent slots, cut through
        a = 2 * math.pi * (k + 0.5) / 10
        cut = G.rbox("trim_vent", 0.09, 0, 0.150, 0.03, 0.05, 0.026, "alu", bevel=0.006)
        cut.data.transform(Matrix.Rotation(a, 4, "X"))
        G.boolean(trim, cut)
    cap = G.lathe("trim_cap", [(0.0, 0.1035), (0.016, 0.102), (0.026, 0.099), (0.029, 0.095), (0.029, 0.093),
                                (0.0, 0.093)], 24, ["rubber"])
    ob = G.join([trim, cap], "wtrim")
    ob.data.transform(Matrix.Translation(c) @ Matrix.Scale(s, 4, (1, 0, 0)))
    G.fix_normals(ob)
    return [soft(ob)]


def ic_core(c, size, fins_y):
    """a bar-and-plate core: c = centre (x, y, h), size = (x, y, h); fins proud of the face at y + fins_y."""
    x, y, h = c
    sx, sy, sh = size
    o = [box("ic_core", c, size, "ecore")]
    for k in range(int(sh / 0.014)):
        o.append(box("ic_fin", (x, y + fins_y, h - sh / 2 + 0.007 + k * 0.014), (sx - 0.005, 0.004, 0.003), "alu"))
    return o


def uprated_smic(colour):
    """uprated side-mount: a thicker core in the stock place, polished end tanks, silicone pipes on the stock runs."""
    import engine_bay as EB
    x, y, h = EB.IC
    o = ic_core((x, y, h), (0.11, 0.07, 0.30), -0.037)
    o += [box("ic_tank", (x, y, h + 0.17), (0.12, 0.08, 0.05), "chrome", 0.01),
          box("ic_tank", (x, y, h - 0.17), (0.12, 0.08, 0.05), "chrome", 0.01)]
    for n in ("ic_pipe_hot", "ic_pipe_cold"):
        pts, r = EB.ROUTES[n]
        o += boost_pipe(n, pts, r + 0.002, "sil_" + colour, "sil_" + colour)
    return o


def intercooler(parts, colour="red"):
    """front-mount intercooler behind the lower grille (AIRTEC style): big core, polished tanks, both pipes off the left
    one (split tank), polished alloy pipework routed back to the turbo and inlet through the side-mount's old place."""
    import pd_mount as PD
    y, h = face_y(parts, 0.0, 0.36, 0.10) - 0.125, 0.435  # in the lower intake opening (h 0.37-0.50), clear of its lips
    o = ic_core((0, y, h), (0.56, 0.05, 0.12), 0.027)
    for s in (-1, 1):
        o.append(box("ic_tank", (s * 0.31, y - 0.01, h), (0.06, 0.06, 0.13), "chrome", 0.006))
    off = ["misc_g"]  # the side-mount's place is free: the hot side runs through it, the cold side down the right
    hot = bay_route("fmic_hot", parts, off, PD.point("ic_out"), (-0.34, y, h), 0.029, (0, 0, -1), (-1, 0, 0), front_cut=True)
    cold = bay_route("fmic_cold", parts, off, (0.34, y, h), PD.point("ic_in"), 0.029, (1, 0, 0), (0, 0, -1), front_cut=True)
    o += boost_pipe("ic_hot", hot, 0.029, "chrome", "sil_" + colour)
    o += boost_pipe("ic_cold", cold, 0.029, "chrome", "sil_" + colour)
    return o


def silicone_hoses(colour):
    """silicone coolant hose kit on the stock runs (misc_f off), a touch fatter, clamps at every end."""
    import engine_bay as EB
    o = []
    for name in ("hose_top", "hose_bottom", "coolant_hose"):
        pts, r = EB.ROUTES[name]
        o.append(soft(tube(name, pts, r + 0.002, "sil_" + colour, 12)))
        for a, b in ((pts[0], pts[1]), (pts[-1], pts[-2])):
            a, b = Vector(a), Vector(b)
            o.append(ring(name + "_clamp", tuple(a + (b - a).normalized() * 0.02), tuple(b), r + 0.0085, 0.010, "steel"))
    return o


def bay_clash(o, parts, off):
    """print where an engine-bay mod cuts into the van (bay_trees: van + engine, bumper, the stock misc pieces it keeps),
    in 5 cm cells. Pipe ends plugging onto the engine show up too: read the positions."""
    import router as R
    mine, hits = R.tree([o]), {}
    names = ("chassis", "bumper_f") + tuple(b for b in ("misc_c", "misc_d", "misc_f", "misc_g") if b not in off)
    for n, t in zip(names, bay_trees(parts, off)):
        for i, _ in mine.overlap(t):
            c = o.matrix_world @ o.data.polygons[i].center
            k = (n, round(c.x / 0.05), round(c.y / 0.05), round((c.z - Z(0)) / 0.05))
            hits[k] = hits.get(k, 0) + 1
    for (n, x, y, h), c in sorted(hits.items()):
        print("[mods] CLASH %s x %s at (%.2f, %.2f, %.2f) %d" % (o.name, n, x * 0.05, y * 0.05, h * 0.05, c), flush=True)


# ------------------------------------------------------------------ catalogue
# (id, carcols slot, shop slot name, option label, attach bone, builder)
# (id, VMT slot, slot label, item label, attach bone, builder(body bvh, tailpipe stub, parts)[, extras]).
# extras: "off" = stock bones the mod hides (turnOffBones), "links" = ids of rows with slot None that come with it
# on their own bone (carcols linkMods, like vanilla mirrors on both doors).
# ------------------------------------------------------------------ off-road

def lift_kit(bvh):
    """what shows of a lift kit: orange coil springs on the front struts (seen in the arch above the tyre), orange gas
    shocks at the rear axle. The height itself is client.lua's: a GTA mod can't move suspension."""
    o = []
    import bmesh
    for s in (-1, 1):
        # the inner wheelhouse wall is at |x| 0.56 (bay on the other side): strut axis 4 cm outboard of it, and the
        # coil's inboard slice trimmed at the wall, so none of it shows in the engine bay
        x, y = s * 0.60, D.FRONT_AXLE
        o.append(G.cylinder("lift_strut", UB.P((x, y, 0.63)), 0.022, 0.40, "z", "steel", 12))
        turns = 5
        coil = [(x + 0.052 * math.cos(a), y + 0.052 * math.sin(a), 0.50 + 0.26 * a / (2 * math.pi * turns))
                for a in (k * math.pi / 6 for k in range(12 * turns + 1))]
        c = tube("lift_coil", coil, 0.009, "amber", 6, 1)
        bm = bmesh.new()
        bm.from_mesh(c.data)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(s * 0.562, 0, 0),
                               plane_no=(s, 0, 0), clear_inner=True)
        bm.to_mesh(c.data)
        bm.free()
        o.append(c)
        # the gas shock sheathes the bought model's own rear shock (axis x 0.60, y -1.419 at h 0.205 to -1.494 at
        # 0.60), its black boot showing above. (No lift block: between the floor pan, h 0.249, and the axle there is
        # no room, and above the pan it was hidden in the floor cavity, its top z-fighting the load floor.)
        o.append(tube("lift_shock", [(s * 0.60, -1.417, 0.19), (s * 0.60, -1.465, 0.45)], 0.034, "amber", 12))
    return o


def bull_bar(parts):
    """steel bull bar in black powder coat on a winch cradle: hoop uprights clear of the plate, side wings round the
    headlamp corners, a winch with alloy fairlead and red hook, an alloy sump guard under the front end."""
    yb = face_y(parts, 0.0, 0.35, 0.10) + 0.075  # beam centre, clear of the bumper's lower face
    o = [box("bb_beam", (0, yb, 0.335), (1.30, 0.10, 0.09), "trim", 0.008)]
    yw = yb + 0.06
    o += [G.cylinder("winch_drum", UB.P((0, yw, 0.335)), 0.050, 0.24, "x", "steel", 20),
          G.cylinder("winch_rope", UB.P((0, yw, 0.335)), 0.057, 0.20, "x", "grey", 20),
          G.cylinder("winch_motor", UB.P((0.20, yw, 0.335)), 0.056, 0.16, "x", "rubber", 20),
          G.cylinder("winch_cap", UB.P((0.285, yw, 0.335)), 0.05, 0.012, "x", "alu", 20),
          box("winch_gearbox", (-0.17, yw, 0.335), (0.10, 0.12, 0.12), "rubber", 0.012),
          box("winch_tie", (0, yw, 0.40), (0.30, 0.03, 0.018), "trim", 0.003),
          box("fairlead", (0, yw + 0.07, 0.335), (0.26, 0.016, 0.085), "alu", 0.005),
          box("fairlead_slot", (0, yw + 0.079, 0.335), (0.16, 0.004, 0.026), "rubber", 0.002),
          box("winch_hook", (0, yw + 0.11, 0.335), (0.022, 0.055, 0.045), "red", 0.006)]
    hoop = [(-0.30, yb, 0.37), (-0.30, yb + 0.015, 0.58), (-0.29, yb + 0.005, 0.76), (-0.22, yb - 0.01, 0.83),
            (0.0, yb - 0.015, 0.845), (0.22, yb - 0.01, 0.83), (0.29, yb + 0.005, 0.76), (0.30, yb + 0.015, 0.58),
            (0.30, yb, 0.37)]
    o.append(tube("bb_hoop", hoop, 0.03, "trim", 12, 6))
    for s in (-1, 1):
        wing = [(s * 0.62, yb - 0.01, 0.37), (s * 0.66, yb - 0.04, 0.50), (s * 0.65, yb - 0.05, 0.64),
                (s * 0.55, yb - 0.02, 0.70), (s * 0.31, yb + 0.012, 0.70)]
        o.append(tube("bb_wing", wing, 0.025, "trim", 10, 6))
        o.append(tube("bb_rail", [(s * 0.30, yb + 0.012, 0.52), (s * 0.645, yb - 0.045, 0.52)], 0.018, "trim", 8))
        o.append(box("bb_mount", (s * 0.45, yb - 0.14, 0.31), (0.06, 0.22, 0.05), "trim", 0.004))  # to the chassis legs
    # sump guard: 6 mm alloy plate from under the beam back under the engine, bolted on
    rings = []
    for y, h in ((yb - 0.02, 0.295), (yb - 0.10, 0.24), (yb - 0.24, 0.16), (yb - 0.36, 0.125), (1.25, 0.125)):  # under the undertray
        rings.append([UB.P((x, y, h + dh)) for x, dh in ((-0.42, -0.003), (0.42, -0.003), (0.42, 0.003), (-0.42, 0.003))])
    ob = G.rings_to_obj("sump_guard", rings, True, "alu", cap_front=True, cap_rear=True)
    G.fix_normals(ob)
    o.append(ob)
    for x in (-0.38, 0.38):
        for y in (1.32, 1.62):
            o.append(G.cylinder("sump_bolt", UB.P((x, y, 0.12)), 0.012, 0.008, "z", "steel", 8))
    return o


SNORKEL = [(0.80, 1.18, 0.84), (0.90, 1.18, 0.86), (0.905, 1.14, 0.93), (0.895, 1.07, 1.01), (0.865, 0.98, 1.08),
           (0.845, 0.92, 1.12), (0.804, 0.81, 1.20), (0.749, 0.69, 1.30), (0.688, 0.57, 1.40), (0.645, 0.49, 1.48),
           (0.635, 0.47, 1.56)]  # out through the passenger wing above the arch, then 7.5 cm off the A-pillar


def snorkel(bvh):
    """raised air intake on the passenger side: through the wing, up the A-pillar on stand-off brackets (in front of
    the mirror), a forward-facing ram head at roof height, black UV-stable plastic."""
    o = [tube("snorkel", SNORKEL, 0.042, "trim", 14, 6),
         G.cylinder("snorkel_flange", UB.P((0.862, 1.18, 0.86)), 0.064, 0.012, "x", "rubber", 20)]
    hx, hy, hh = 0.635, 0.50, 1.625
    o.append(box("snorkel_head", (hx, hy, hh), (0.11, 0.15, 0.14), "trim", 0.03))
    o.append(box("snorkel_mouth", (hx, hy + 0.074, hh), (0.086, 0.006, 0.10), "rubber", 0.004))
    for k in range(5):  # rain louvres across the mouth
        o.append(box("snorkel_louvre", (hx, hy + 0.08, hh - 0.04 + k * 0.02), (0.09, 0.008, 0.006), "trim"))
    for i in (6, 8):  # stand-off brackets to the pillar
        x, y, h = SNORKEL[i]
        o.append(tube("snorkel_bracket", [(x, y, h), (x - 0.08, y - 0.065, h)], 0.011, "rubber", 8))
        o.append(box("snorkel_pad", (x - 0.08, y - 0.065, h), (0.03, 0.03, 0.05), "rubber", 0.004))
    return o


def rock_sliders(bvh):
    """steel rock sliders under the doors: an 80x60 box rail off the sill on three outriggers, kicked in at the ends,
    alloy tread strips on top."""
    o = []
    y0, y1 = SILL_Y[0] + 0.06, SILL_Y[1] - 0.06
    for s in (-1, 1):
        rings = []
        for i in range(21):
            t = i / 20
            y = y0 + (y1 - y0) * t
            x = sill_x(bvh, s, y, 0.31) + 0.045 - 0.05 * (1 - min(1.0, min(t, 1 - t) / 0.08))
            rings.append([Vector((s * px, y, Z(h))) for px, h in
                          ((x - 0.04, 0.215), (x + 0.04, 0.215), (x + 0.04, 0.275), (x - 0.04, 0.275))])
        ob = G.rings_to_obj("slider", rings, True, "trim", cap_front=True, cap_rear=True)
        G.fix_normals(ob)
        o.append(ob)
        xm = sill_x(bvh, s, 0.0, 0.31) + 0.045
        for y in (y0 + 0.2, (y0 + y1) / 2, y1 - 0.2):
            o.append(box("slider_leg", (s * (xm - 0.07), y, 0.245), (0.10, 0.05, 0.04), "trim", 0.004))
        for y in (-0.45, 0.45):
            o.append(box("slider_tread", (s * xm, y, 0.278), (0.06, 0.40, 0.006), "alu", 0.002))
    return o


def steel_bumper_r(bvh):
    """off-road steel rear bumper (replaces the stock one): a 100 mm box beam behind the doors wrapping round the
    corners to the arches, alloy tread plate on top, red recovery shackles inboard of the tailpipe. Bottom at h 0.35,
    clear of every exhaust tip and the tow bar."""
    yb = -2.225
    # the side wraps stay outside the load area's wall (|x| 0.815): 50 mm deep there (|x| 0.83-0.88), the full
    # 100 mm box across the back
    path = [Vector(p) for p in ((-0.855, -1.70, 0), (-0.855, -1.95, 0), (-0.80, -2.17, 0), (-0.55, yb, 0), (0.55, yb, 0),
                                (0.80, -2.17, 0), (0.855, -1.95, 0), (0.855, -1.70, 0))]
    pts = [Vector(q) for q in G.sample_curve(path, 6)]
    rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        n = Vector((t.y, -t.x, 0))  # outward in plan
        k = min(1.0, max(0.0, (abs(p.x) - 0.55) / 0.17))
        top = 0.50 + 0.08 * k * k * (3 - 2 * k)  # up to the stock bumper's 0.58 at the corners: no gap under the lamps
        w = 0.025 + 0.025 * min(1.0, max(0.0, (0.80 - abs(p.x)) / 0.25))
        rings.append([Vector((p.x + n.x * u, p.y + n.y * u, Z(h))) for u, h in
                      ((-w, 0.35), (w, 0.35), (w, top), (-w, top))])
    ob = G.rings_to_obj("sb_beam", rings, True, "trim", cap_front=True, cap_rear=True)
    G.fix_normals(ob)
    o = [ob, box("sb_tread", (0, yb, 0.503), (1.0, 0.09, 0.006), "alu", 0.002)]
    for k in range(5):
        o.append(box("sb_rib", (0, yb - 0.032 + k * 0.016, 0.508), (0.98, 0.005, 0.004), "alu"))
    for x in (-0.40, 0.40):  # inboard of the tailpipe (x -0.56) and outboard of the tow bar
        o.append(box("sb_tab", (x, yb, 0.325), (0.014, 0.07, 0.06), "trim", 0.003))
        o.append(tube("sb_shackle", [(x - 0.028, yb - 0.01, 0.335), (x - 0.028, yb - 0.015, 0.285), (x, yb - 0.02, 0.26),
                                     (x + 0.028, yb - 0.015, 0.285), (x + 0.028, yb - 0.01, 0.335)], 0.009, "red", 8, 4))
        o.append(G.cylinder("sb_pin", UB.P((x, yb - 0.01, 0.335)), 0.011, 0.075, "x", "steel", 8))
    return o


def roll_pan(stub, yb=-2.155, top_mid=0.415, top_cnr=0.576, bot=0.30, t=0.003):
    """smoothed roll pan (replaces the stock rear bumper): a body-colour 3 mm panel tucked under the barn doors'
    bottom edge, a few mm proud of their face (the plate already lives on the door), rolling under to h 0.30. It
    steps up to the lamps' h 0.576 outboard of the doors (|x| 0.684-0.69, where the stock bumper's corners rise)
    and wraps round the corners to the arches, as the stock one does (probed off it), its ends cut round the
    arches at R 0.36 from the rear axle (the stock bumper's ends: 0.35 at the bottom to 0.375 under the lamps). A
    smooth notch lifts it over the model's own tailpipe (stub: its tip's centre, x, y, h)."""
    sx, sh = stub[0], stub[2]
    back = sorted({s * x for x in (0.0, 0.1, 0.2, 0.3, 0.38, 0.44, 0.48, 0.52, 0.56, 0.60, 0.64, 0.684, 0.69, 0.72)
                   for s in (-1, 1)})
    corner = G.sample_curve([(0.72, yb), (0.80, yb + 0.007), (0.835, -2.10), (0.850, -2.00), (0.858, -1.80),
                             (0.862, -1.56)], 3)[1:]  # past the arch: the cut below makes the end
    path = ([Vector((-x, y, 0)) for x, y in reversed(corner)] + [Vector((x, yb, 0)) for x in back]
            + [Vector((x, y, 0)) for x, y in corner])
    rings = []
    for i, p in enumerate(path):
        tg = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        n = Vector((tg.y, -tg.x, 0))  # outward in plan
        k = min(1.0, max(0.0, (-p.y - 1.90) / 0.20))  # 1 across the back, 0 along the side wraps
        top = top_mid if abs(p.x) < 0.686 and p.y < -2.14 else top_cnr
        d = min(1.0, max(0.0, (0.115 - abs(p.x - sx)) / 0.05)) if p.y < -2.14 else 0.0
        b = bot + (sh + 0.055 - bot) * d * d * (3 - 2 * d)  # tailpipe notch: 5.5 cm over the pipe's centre
        r = min(0.025 + 0.035 * k, 0.75 * (top - 0.017 - b))
        tuck = 0.012 + 0.013 * k
        prof = [(-0.03, top), (-0.006, top), (-0.001, top - 0.004), (0.0, top - 0.012)]
        prof += [(-r + r * math.cos(a), b + r - r * math.sin(a)) for a in (math.radians(18 * j) for j in range(6))]
        prof.append((-r - tuck, b))
        inner = []
        for j, (u, h) in enumerate(prof):  # the panel's back face, t in from the front one
            du, dh = (prof[min(j + 1, len(prof) - 1)][0] - prof[max(j - 1, 0)][0],
                      prof[min(j + 1, len(prof) - 1)][1] - prof[max(j - 1, 0)][1])
            ln = math.hypot(du, dh)
            inner.append((u + t * dh / ln, h - t * du / ln))
        rings.append([Vector((p.x + n.x * u, p.y + n.y * u, Z(h))) for u, h in prof + inner[::-1]])
    ob = G.rings_to_obj("rollpan", rings, True, "paint", cap_front=True, cap_rear=True)
    G.boolean(ob, G.cylinder("rp_arch", UB.P((0, D.REAR_AXLE, D.WHEEL_R)), 0.36, 2.2, "x", "paint", 64))
    return [soft(ob)]


def spare_wheel(parts):
    """the spare on a swing-out carrier bolted to the narrow (passenger) barn door, clear of the plate on the wide one:
    a copy of the road wheel (whole: at half the rim's tris its disc showed facets at 1 m), tread facing back, on a
    plate and hub 7 cm off the door skin."""
    x, h, yd = 0.415, 0.98, -2.15  # door centre; skin y at x 0.415 (probed)
    yc = yd - 0.07 - D.WHEEL_W / 2 - 0.005
    w = G.copy_obj(parts["wheel_lf"])  # the road wheel: our rim on Rockstar's tyre, as vanilla body spares (draugur)
    for uv in list(w.data.uv_layers)[1:]:
        w.data.uv_layers.remove(uv)
    w.data.uv_layers[0].name = "UVMap"  # one layer with the plate and bolts' (join merges UVs by name)
    for a in list(w.data.color_attributes):
        w.data.color_attributes.remove(a)
    w.data.transform(Matrix.Translation(UB.P((x, yc, h))) @ Matrix.Rotation(math.pi / 2, 4, "Z"))  # face -x -> -y
    w.matrix_world = Matrix.Identity(4)
    o = [w, box("spare_plate", (x, yd - 0.008, h), (0.30, 0.016, 0.22), "trim", 0.006),
         G.cylinder("spare_hub", UB.P((x, yd - 0.05, h)), 0.05, 0.07, "y", "trim", 16)]
    for a in range(4):  # plate bolts
        dx, dh = (0.13 if a % 2 else -0.13), (0.09 if a < 2 else -0.09)
        o.append(G.cylinder("spare_bolt", UB.P((x + dx, yd - 0.018, h + dh)), 0.01, 0.01, "y", "steel", 8))
    return o


def jerry_can(c):
    """20 l jerry can standing at c (x, y, h of its base) (parts/props/cargo.py)."""
    return CARGO.place(CARGO.jerry_can(G.MATS), UB.P(c))


def jerry_holder(c):
    """the can's black steel rack holder standing at c (x, y, h of its base) (parts/props/cargo.py)."""
    return CARGO.place(CARGO.jerry_holder(G.MATS), UB.P(c))


def recovery_board(c):
    """orange recovery (sand) board lying flat at c (x, y, h of its base) (parts/props/cargo.py)."""
    return CARGO.place(CARGO.recovery_board(G.MATS), UB.P(c))


def expedition_rack(bvh):
    """the platform rack loaded for a trip: two jerry cans at the back, a pair of recovery boards, a shovel."""
    o = roof_rack(bvh)
    top = 1.978  # rack slat tops
    for sx in (-1, 1):
        o += jerry_can((sx * 0.50, -1.85, top + 0.012)) + jerry_holder((sx * 0.50, -1.85, top))
    o += recovery_board((-0.32, -1.05, top))
    o += recovery_board((-0.32, -1.05, top + 0.03))
    for y in (-1.35, -0.75):
        o.append(G.cylinder("board_pin", UB.P((-0.32, y, top + 0.07)), 0.025, 0.02, "z", "trim", 12))
    o.append(tube("shovel_shaft", [(0.30, -1.55, top + 0.03), (0.30, -0.80, top + 0.03)], 0.016, "ply", 8))
    o.append(box("shovel_blade", (0.30, -1.66, top + 0.02), (0.22, 0.26, 0.012), "steel", 0.004))
    o.append(box("shovel_grip", (0.30, -0.76, top + 0.03), (0.12, 0.03, 0.03), "trim", 0.008))
    for y in (-1.40, -0.92):  # quick-release clamps round the shaft
        o.append(box("shovel_clamp", (0.30, y, top + 0.03), (0.05, 0.035, 0.045), "trim", 0.006))
    return o



# ------------------------------------------------------------------ spawn variety (vehicle extras, not the mod shop)

def traffic_cone(c):
    """750 mm-class road cone standing at c (x, y, h of the floor) (parts/props/cargo.py)."""
    return CARGO.place(CARGO.traffic_cone(G.MATS), UB.P(c))


def cargo_extras(bvh):
    """what a working van carries, as vehicle extras so NPC Kaddis spawn with a random mix (the partition, extra_1,
    is required on): extra_2 a stack of road cones, extra_3 toolbox + tool bag + 600 mm spirit level, extra_4 a sack
    truck stood in the driver-side front corner. On the load floor (interior.FLOOR_H), between the arch humps
    (|x| < 0.525 over y -0.93..-1.76 with the ply lining's arch boxes) and clear of every load-area mod an extra can
    be on with: racking (x > 0.228), sub box (x -0.36..0.28, y -0.62..-1.01), half cage hoop (leans 15 mm behind
    the partition's ribs). The rear doors' trim is at y -2.089, the floor runs to -2.06."""
    import interior as INT
    fh = INT.FLOOR_H
    cones = [p for k in range(3) for p in traffic_cone((0.06, -1.88, fh + 0.07 * k))]  # nested stack
    xt, yt = -0.39, -1.876  # toolbox across the rear strip: clear of the D-pillar lining (x < -0.664 at y < -1.99)
    # and the corner lashing eye (x < -0.667), the ply arch box's end plate at y -1.761
    tools = [box("toolbox", (xt, yt, fh + 0.12), (0.50, 0.22, 0.24), "red", 0.01),
             box("toolbox_lid_seam", (xt, yt, fh + 0.205), (0.505, 0.225, 0.006), "trim"),
             tube("toolbox_handle", [(xt - 0.14, yt, fh + 0.24), (xt - 0.12, yt, fh + 0.29), (xt + 0.12, yt, fh + 0.29),
                                     (xt + 0.14, yt, fh + 0.24)], 0.009, "trim", 8, 3)]
    xb, yb = -0.20, -1.50  # tool bag between the arches
    tools += [box("toolbag", (xb, yb, fh + 0.115), (0.40, 0.22, 0.23), "grey", 0.05),
              tube("toolbag_handle", [(xb - 0.12, yb, fh + 0.23), (xb - 0.10, yb, fh + 0.29), (xb + 0.10, yb, fh + 0.29),
                                      (xb + 0.12, yb, fh + 0.23)], 0.012, "rubber", 8, 3)]
    xl, yl = -0.485, -1.35  # spirit level along the driver-side arch box
    tools.append(box("spirit_level", (xl, yl, fh + 0.0125), (0.06, 0.60, 0.025), "yellow", 0.003))
    for k in (-1, 0, 1):
        tools.append(box("level_vial", (xl, yl + k * 0.25, fh + 0.026), (0.03, 0.05, 0.004), "glass"))
    ys, x0, sr = -0.67, -0.59, 0.14  # sack truck: toe plate on the floor, frame upright, rails +-sr; the wheels
    # behind the lashing eye at (-0.74, -0.55), the rails' tops tucked in under the wall's tumblehome
    truck = [box("sack_toe", (x0, ys - 0.10, fh + 0.008), (2 * sr + 0.02, 0.18, 0.012), "steel", 0.003)]  # mid eye y < -0.87
    for sx in (-sr, sr):
        truck.append(tube("sack_rail", [(x0 + sx, ys - 0.02, fh + 0.01), (x0 + sx, ys, fh + 0.60),
                                        (x0 + sx * 0.65, ys + 0.01, fh + 1.12), (x0 + sx * 0.45, ys + 0.015, fh + 1.20)],
                          0.013, "red", 8, 4))
        truck.append(G.cylinder("sack_wheel", UB.P((x0 + sx * 1.3, ys + 0.03, fh + 0.13)), 0.13, 0.06, "x", "rubber", 20))
        truck.append(G.cylinder("sack_hub", UB.P((x0 + sx * 1.3, ys + 0.03, fh + 0.13)), 0.05, 0.065, "x", "steel", 12))
    truck.append(tube("sack_grip", [(x0 - 0.07, ys + 0.015, fh + 1.20), (x0 + 0.07, ys + 0.015, fh + 1.20)], 0.016, "rubber", 8))
    truck.append(tube("sack_axle", [(x0 - sr * 1.3 - 0.02, ys + 0.03, fh + 0.13), (x0 + sr * 1.3 + 0.02, ys + 0.03, fh + 0.13)],
                      0.010, "steel", 8))
    for h in (0.35, 0.70, 0.95):
        truck.append(tube("sack_bar", [(x0 - sr, ys + 0.005, fh + h), (x0 + sr, ys + 0.005, fh + h)], 0.009, "red", 8))
    out = {}
    for name, objs in (("extra_2", cones), ("extra_3", tools), ("extra_4", truck)):
        ob = G.join(objs, name)
        if not ob.data.uv_layers:
            ob.data.uv_layers.new(name="UVMap")
        out[name] = ob
    return out

CATALOGUE = [
    ("lip", "VMT_BUMPER_F", "Front Bumper", "Cup Lip", "bumper_f", lambda b, s, p: front_lip(p)),
    ("utilbf", "VMT_BUMPER_F", "Front Bumper", "Unpainted Utility Bumper", "bumper_f",
     lambda b, s, p: utility_bumper(p, "bumper_f"), {"off": ["bumper_f"]}),
    ("sportbf", "VMT_BUMPER_F", "Front Bumper", "Sport Bumper + Fogs", "bumper_f", lambda b, s, p: sport_bumper(p),
     {"off": ["bumper_f"]}),
    ("nudgebar", "VMT_CHASSIS2", "Nudge Bar", "Chrome Nudge Bar", "bumper_f", lambda b, s, p: nudge_bar(p)),
    ("nudgespots", "VMT_CHASSIS2", "Nudge Bar", "Nudge Bar + Spot Lamps", "bumper_f", lambda b, s, p: nudge_spots(p)),
    ("grille", "VMT_GRILL", "Grille", "Badgeless Grille", "chassis", lambda b, s, p: PRE.pop("grille"),
     {"off": ["misc_b"]}),
    ("eyebrows", "VMT_WING_L", "Headlamps", "Headlamp Eyebrows", "chassis", lambda b, s, p: eyebrows(p)),
    ("bra", "VMT_BONNET", "Bonnet", "Vinyl Bonnet Bra", "bonnet", lambda b, s, p: bonnet_bra(p)),
    ("smoothbonnet", "VMT_BONNET", "Bonnet", "Smoothed Bonnet", "bonnet", lambda b, s, p: smooth_bonnet(p),
     {"off": ["bonnet"]}),
    ("meshgrille", "VMT_GRILL", "Grille", "Mesh Sport Grille", "chassis", lambda b, s, p: PRE.pop("mesh_grille"),
     {"off": ["misc_b"]}),
    ("smic", "VMT_CHASSIS3", "Intercooler", "Uprated Side-Mount + Silicone", "chassis", lambda b, s, p: uprated_smic("red"),
     {"off": ["misc_g"]}),
    ("fmic", "VMT_CHASSIS3", "Intercooler", "Front-Mount + Alloy Pipework", "chassis", lambda b, s, p: intercooler(p),
     {"off": ["misc_g"]}),
    # slots that hold two kinds of part offer each and both together (a duplicate main model linking the other's
    # models, build.py lists them in linkMods), as GTA allows one mod per slot
    ("deflect", "VMT_DOOR_L", "Windows", "Smoked Wind Deflectors", "door_dside_f",
     lambda b, s, p: deflector(p, -1), {"links": ["deflect_r"]}),
    ("deflect_r", None, None, None, "door_pside_f", lambda b, s, p: deflector(p, 1)),
    ("guards", "VMT_DOOR_L", "Windows", "Rear Window Guards", "door_dside_r",
     lambda b, s, p: window_guard(p, "window_lr"), {"links": ["guards_r"]}),
    ("guards_r", None, None, None, "door_pside_r", lambda b, s, p: window_guard(p, "window_rr")),
    ("deflectguards", "VMT_DOOR_L", "Windows", "Deflectors + Window Guards", "door_dside_f",
     lambda b, s, p: deflector(p, -1), {"links": ["deflect_r", "guards", "guards_r"]}),
    ("utilbr", "VMT_BUMPER_R", "Rear Bumper", "Unpainted Utility Bumper", "bumper_r",
     lambda b, s, p: utility_bumper(p, "bumper_r"), {"off": ["bumper_r"]}),
    ("rollpan", "VMT_BUMPER_R", "Rear Bumper", "Smoothed Roll Pan", "bumper_r", lambda b, s, p: roll_pan(s),
     {"off": ["bumper_r"]}),
    ("towbar", "VMT_CHASSIS4", "Tow Bar", "Swan-Neck Tow Bar", "chassis", lambda b, s, p: tow_bar(b)),
    ("steptow", "VMT_CHASSIS4", "Tow Bar", "Tow Bar + Step", "chassis", lambda b, s, p: step_tow_bar(b)),
    ("skirts", "VMT_SKIRT", "Side Skirts", "Sport Side Skirts", "chassis", lambda b, s, p: side_skirts(b)),
    ("sidesteps", "VMT_SKIRT", "Side Skirts", "Tubular Side Steps", "chassis", lambda b, s, p: side_steps(b)),
    ("rubstrips", "VMT_INTERIOR2", "Body Protection", "Box Rubbing Strips", "chassis", lambda b, s, p: rubbing_strips(b)),
    ("mudflaps", "VMT_INTERIOR2", "Body Protection", "Rubber Mud Flaps", "chassis", lambda b, s, p: mud_flaps(b)),
    ("stripsflaps", "VMT_INTERIOR2", "Body Protection", "Strips + Mud Flaps", "chassis", lambda b, s, p: rubbing_strips(b),
     {"links": ["mudflaps"]}),
    ("glazed", "VMT_INTERIOR3", "Box Windows", "Glazed Box Sides", "chassis", lambda b, s, p: glazed_sides(b),
     {"off": ["misc_h"], "tint": True}),
    ("flares", "VMT_WING_R", "Arch Flares", "Bolt-On Arch Flares", "chassis", lambda b, s, p: arch_flares(b)),
    ("batrolled", "VMT_WING_R", "Arch Flares", "Bat-Rolled Arches (DIY)", "chassis", lambda b, s, p: bat_rolled(b)),
    ("widebody", "VMT_WING_R", "Arch Flares", "Wide Body Arches", "chassis", lambda b, s, p: arch_flares(b, WIDE, bolts=False)),
    ("exhbig", "VMT_EXHAUST", "Exhaust", "Big-Bore Tip", "chassis", lambda b, s, p: exhaust_tip(s)),
    ("exhtwin", "VMT_EXHAUST", "Exhaust", "Twin Tips", "chassis", lambda b, s, p: twin_tips(s), {"off": ["misc_a"]}),
    ("exhstack", "VMT_EXHAUST", "Exhaust", "Upswept Stack", "chassis", lambda b, s, p: stack(b), {"off": ["misc_a"]}),
    ("exhside", "VMT_EXHAUST", "Exhaust", "Side Exit", "chassis", lambda b, s, p: exhaust_tip(s, True),
     {"off": ["misc_a"]}),
    ("strutbrace", "VMT_ENGINEBAY3", "Strut Brace", "Alloy Strut Brace", "chassis", lambda b, s, p: strut_brace()),
    ("strutred", "VMT_ENGINEBAY3", "Strut Brace", "Red Strut Brace", "chassis", lambda b, s, p: strut_brace("red", "alu")),
    ("gaugepod", "VMT_INTERIOR4", "Gauges", "Boost + EGT Pillar Pod", "chassis", lambda b, s, p: gauge_pod(b)),
    ("plylining", "VMT_TRUNK", "Load Area", "Ply Lining", "chassis", lambda b, s, p: ply_lining(b)),
    ("racking", "VMT_TRUNK", "Load Area", "Steel Racking", "chassis", lambda b, s, p: racking(b)),
    ("subbox", "VMT_ICE", "Audio", "Twin Sub Box + Amp", "chassis", lambda b, s, p: sub_box(p)),
    ("halfcage", "VMT_CHASSIS", "Roll Cage", "Half Cage", "chassis", lambda b, s, p: half_cage(b)),
    ("spoiler", "VMT_SPOILER", "Spoiler", "Roof Lip Spoiler", "chassis", lambda b, s, p: roof_spoiler(b)),
    # the roof's parts in three slots so a rack, the lights and the sunroof / vent go on together
    ("roofbars", "VMT_ROOF", "Roof Rack", "Roof Bars", "chassis", lambda b, s, p: roof_bars(b)),
    ("roofrack", "VMT_ROOF", "Roof Rack", "Platform Roof Rack", "chassis", lambda b, s, p: roof_rack(b)),
    ("roofbox", "VMT_ROOF", "Roof Rack", "Roof Box", "chassis", lambda b, s, p: roof_box(b)),
    ("ladder", "VMT_ROOF", "Roof Rack", "Ladder Rack", "chassis", lambda b, s, p: ladder_rack(b)),
    ("exprack", "VMT_ROOF", "Roof Rack", "Expedition Rack", "chassis", lambda b, s, p: expedition_rack(b)),
    ("beacons", "VMT_CHASSIS5", "Roof Lights", "Amber Beacons", "chassis", lambda b, s, p: beacons(b)),
    ("spotbar", "VMT_CHASSIS5", "Roof Lights", "Spot-Lamp Bar", "chassis", lambda b, s, p: spot_bar(b)),
    ("spotbeacons", "VMT_CHASSIS5", "Roof Lights", "Spot-Lamp Bar + Beacons", "chassis", lambda b, s, p: spot_bar(b),
     {"links": ["beacons"]}),
    ("sunroof", "VMT_DOOR_R", "Sunroof & Vent", "Pop-Up Sunroof", "chassis", lambda b, s, p: sunroof(p, b), {"off": ["misc_i"]}),
    ("vent", "VMT_DOOR_R", "Sunroof & Vent", "Mushroom Vent", "chassis", lambda b, s, p: mushroom_vent(b)),
    ("sunvent", "VMT_DOOR_R", "Sunroof & Vent", "Sunroof + Mushroom Vent", "chassis", lambda b, s, p: sunroof(p, b),
     {"off": ["misc_i"], "links": ["vent"]}),
    ("bucket", "VMT_SEATS", "Seats", "Bucket Seats", "chassis", lambda b, s, p: bucket_seats(), {"off": ["misc_l"]}),
    ("platedel", "VMT_PLTVANITY", "Vanity Plate", "Front Plate Delete", "bumper_f", lambda b, s, p: plate_delete(p),
     {"off": ["misc_e", "misc_k"]}),
    ("liftkit", "VMT_PLAQUE", "Lift Kit", "40 mm Lift Kit", "chassis", lambda b, s, p: lift_kit(b)),
    ("liftkit2", "VMT_PLAQUE", "Lift Kit", "70 mm Lift Kit", "chassis", lambda b, s, p: lift_kit(b)),
    ("bullbar", "VMT_CHASSIS2", "Nudge Bar", "Steel Bull Bar + Winch", "bumper_f", lambda b, s, p: bull_bar(p)),
    ("snorkel", "VMT_INTERIOR1", "Snorkel", "Raised Air Intake", "chassis", lambda b, s, p: snorkel(b)),
    ("sliders", "VMT_SKIRT", "Side Skirts", "Steel Rock Sliders", "chassis", lambda b, s, p: rock_sliders(b)),
    ("steelbr", "VMT_BUMPER_R", "Rear Bumper", "Steel Bumper + Spare Wheel", "bumper_r",
     lambda b, s, p: steel_bumper_r(b), {"off": ["bumper_r"], "links": ["spare"]}),
    ("spare", None, None, None, "door_pside_r", lambda b, s, p: spare_wheel(p)),
    ("coverdel", "VMT_ENGINEBAY1", "Engine Cover", "Cover Delete + Catch Can", "chassis", lambda b, s, p: catch_can(p),
     {"off": ["misc_c"]}),
    ("coverpaint", "VMT_ENGINEBAY1", "Engine Cover", "Body-Colour Cover", "chassis", lambda b, s, p: cover_finish(p, "paint"),
     {"off": ["misc_c"]}),
    ("covercrackle", "VMT_ENGINEBAY1", "Engine Cover", "Red Wrinkle Cover", "chassis", lambda b, s, p: cover_finish(p, "crackle"),
     {"off": ["misc_c"]}),
    ("billet", "VMT_ENGINEBAY1", "Engine Cover", "Cover Delete + Billet Inlet", "chassis",
     lambda b, s, p: catch_can(p) + billet_inlet(), {"off": ["misc_c", "misc_o"]}),
    ("conered", "VMT_ENGINEBAY2", "Air Filter", "Red Cone Filter", "chassis", lambda b, s, p: cone_filter(p, "red"), {"off": ["misc_d"]}),
    ("coneblue", "VMT_ENGINEBAY2", "Air Filter", "Blue Cone Filter", "chassis", lambda b, s, p: cone_filter(p, "blue"), {"off": ["misc_d"]}),
    ("coneshield", "VMT_ENGINEBAY2", "Air Filter", "Cone + Heat Shield", "chassis", lambda b, s, p: cone_filter(p, "red", True),
     {"off": ["misc_d"]}),
    ("hybrid", "VMT_ENGINEBAY2", "Air Filter", "Hybrid Turbo + Red Cone", "chassis",
     lambda b, s, p: cone_filter(p, "red") + hybrid_compressor(), {"off": ["misc_d", "misc_p"]}),
    ("bigbrake", "VMT_HYDRO", "Brake Kit", "Big Brake Kit", "hub_lf", lambda b, s, p: [big_brakes(-1)],
     {"off": ["hub_lf", "hub_rf"], "links": ["bigbrake_r"]}),
    ("bigbrake_r", None, None, None, "hub_rf", lambda b, s, p: [big_brakes(1)]),
    ("wtrims", "VMT_LIGHTBAR", "Wheel Trims", "Full Plastic Wheel Trims", "wheel_lf",
     lambda b, s, p: wheel_trim(-1, D.FRONT_AXLE), {"links": ["wtrims_rf", "wtrims_lr", "wtrims_rr"]}),
    ("wtrims_rf", None, None, None, "wheel_rf", lambda b, s, p: wheel_trim(1, D.FRONT_AXLE)),
    ("wtrims_lr", None, None, None, "wheel_lr", lambda b, s, p: wheel_trim(-1, D.REAR_AXLE)),
    ("wtrims_rr", None, None, None, "wheel_rr", lambda b, s, p: wheel_trim(1, D.REAR_AXLE)),
    ("hosered", "VMT_INTERIOR5", "Coolant Hoses", "Red Silicone Hoses", "chassis", lambda b, s, p: silicone_hoses("red"),
     {"off": ["misc_f"]}),
    ("hoseblue", "VMT_INTERIOR5", "Coolant Hoses", "Blue Silicone Hoses", "chassis", lambda b, s, p: silicone_hoses("blue"),
     {"off": ["misc_f"]}),
    ("hoseyellow", "VMT_INTERIOR5", "Coolant Hoses", "Yellow Silicone Hoses", "chassis", lambda b, s, p: silicone_hoses("yellow"),
     {"off": ["misc_f"]}),
    # the wide-body kit's other pieces, each in its own slot like GTA's kits (appended so saved mods keep their indices)
    ("widebody_bf", "VMT_BUMPER_F", "Front Bumper", "Wide Body Bumper", "bumper_f", lambda b, s, p: wide_bumper(p, "bumper_f"),
     {"off": ["bumper_f"]}),
    ("widebody_bfl", "VMT_BUMPER_F", "Front Bumper", "Wide Body Bumper + Splitter", "bumper_f", lambda b, s, p: wide_bumper_lip(p),
     {"off": ["bumper_f"]}),
    ("widebody_br", "VMT_BUMPER_R", "Rear Bumper", "Wide Body Rear Bumper", "bumper_r", lambda b, s, p: wide_bumper(p, "bumper_r"),
     {"off": ["bumper_r"]}),
    ("widebody_sk", "VMT_SKIRT", "Side Skirts", "Wide Body Skirts", "chassis", lambda b, s, p: wide_skirts(b)),
]


def build(parts):
    """make every catalogue mod as one joined object `mod_<id>` (not in `parts`: rig_export exports them apart)."""
    # the barn doors carry the middle of the roof's rear roll-off (the spoiler sits on it)
    body = G.bvh_of([parts[n] for n in ("chassis", "bumper_f", "bumper_r", "bonnet", "door_dside_r", "door_pside_r")
                     if n in parts])
    stub = UB.tailpipe_start(parts["misc_a"])
    out = []
    G.mat("smoke", (0.015, 0.017, 0.02), 0.0, 0.05, alpha=0.75)  # smoked acrylic (in game: kaddi_smoke glass)
    for k, c in MOD_MATS.items():
        G.mat(k, c, 0.0, 0.45)
    for i, (mid, slot, sname, label, bone, fn, *extras) in enumerate(CATALOGUE):
        objs, bones = fn(body, stub, parts), {}
        if isinstance(objs, tuple):  # (meshes, {extra bone: (x, y, h)}) e.g. a mod's own exhaust smoke bone
            objs, bones = objs
        uvs = {l.name for ob in objs if ob for l in ob.data.uv_layers}
        for ob in objs:  # join keeps only the first object's UV maps: the lamps' atlas UVs were lost
            for n in uvs - {l.name for l in ob.data.uv_layers} if ob else ():
                ob.data.uv_layers.new(name=n)
        o = G.join(objs, "mod_" + mid)
        o["mod_bones"] = json.dumps({k: [v[0], v[1], Z(v[2])] for k, v in bones.items()})
        ex = extras[0] if extras else {}
        o["mod_slot"], o["mod_slot_name"], o["mod_label"], o["mod_bone"] = slot or "", sname or "", label or "", bone
        o["mod_off"], o["mod_links"] = ",".join(ex.get("off", [])), ",".join(ex.get("links", []))
        o["mod_order"] = i  # kit order = the order a slot lists its mods in
        o["mod_tint"] = int(ex.get("tint", False))  # its glass is side glass: takes the window tint
        if slot in ("VMT_ENGINEBAY1", "VMT_ENGINEBAY2", "VMT_ENGINEBAY3", "VMT_CHASSIS3", "VMT_INTERIOR5"):
            bay_clash(o, parts, ex.get("off", []))
        if mid == "beacons":
            o["mod_beacons"] = json.dumps(BEACONS)  # rig_export -> mods.json -> client.lua BFK_BEACON_POS
        out.append(o)
    return out
