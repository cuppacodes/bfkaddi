"""Cab + load-area fit-out for the purchased Caddy Mk2 body (called from import_bought.py after the bone split).

Cab: the source cab is one grey plastic, so its faces are re-materialled (trim-tinted cloth seat inserts, rubber
floor, perforated headliner, black wheel) and the missing parts are added: instrument cluster, vents, heater panel,
console + radio, glovebox, column shroud + stalks, pedals, gear lever + gaiter, handbrake, belts, visors, cab lamp,
door-card inserts, armrests, winders, releases, pockets.
Load area (factory panel van): raised ply floor + sill plate + lashing rings, hardboard wheel-arch boxes and side
lining with capping + screws, roof bows, cargo lamp, D-pillar and rear-door trims. Factory cab partition (frame +
welded mesh over a ribbed panel) on vehicle extra_1, on at spawn and removable; the opening it covers is lined either way.
All positions come from ray probes of the purchased body (h = height above the ground, Z(h) = world z).
"""
import bpy, bmesh, math, os
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
import geom as G
import build_model as BM
import dims as D

Z = D.Z
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BADGE_PNG = os.path.join(ROOT, "assets", "gta", "surfer_badges.png")
BADGE_N_PNG = os.path.join(ROOT, "assets", "gta", "surfer_badges_n.png")
# the original GTA V BF badge sheet (surfer.ytd, 256 x 128 px): roundel circle and the BUERGERFAHRZEUG line
SHEET = (256.0, 128.0)
ROUNDEL_PX = (54.0, 41.0, 38.5)  # centre x, centre y, outer radius
WORD_PX = (20.0, 89.0, 244.0, 122.0)  # x0, y0, x1, y1
FLOOR_H = 0.43  # load floor top, level with the rear sill (0.414)
FLOOR_Y0 = -0.20  # load floor runs forward to the seat backs: the 9K is open from cab to load area
# cab-to-load-area opening, inside the B-pillar trims: |x| < OPEN_X, and under the roof-side tumblehome (the cab's
# inner side is at |x| 0.617 at h 1.30 and 0.539 at h 1.45) a slanted edge through OPEN_SLANT, outward normal OPEN_N
OPEN_X = 0.64
OPEN_SLANT, OPEN_N = (0.62, 1.22), (0.25, 0.12)
LINER_TOP = 1.45  # opening top: under the cab headliner's rear end, which curls down to h 1.46 at y -0.37
# factory partition plane: 2 cm behind the B-pillar ring's load face (y -0.293 at h 0.45 .. -0.396 at h 1.15)
PART_Y0, PART_LEAN, PART_HC = -0.318, 0.15, 1.10
PART_RAIL = (0.92, 1.00)  # dark lower panel below, light grey rail between, frame + mesh above
PART_FRAME = (0.10, 0.13, 0.025)  # side and top frame widths, half the centre post
PART_PITCH, PART_WIRE = 0.05, 0.004


def init_mats():
    G.mat("cloth", (0.30, 0.30, 0.32), 0.0, 0.95)  # in game: cloth texture x interior trim colour
    G.mat("mat", (0.10, 0.10, 0.10), 0.0, 0.85)  # rubber floor mats
    G.mat("carpet", (0.16, 0.16, 0.17), 0.0, 1.0)  # needle-felt cab carpet
    G.mat("pgrey", (0.42, 0.43, 0.44), 0.0, 0.55)  # light grey moulded plastic (partition frame + mesh)
    G.mat("dialrt", (0.035, 0.035, 0.04), 0.0, 0.3)  # in game: the live dashboard render target (rig_export)
    m = G.mat("bfbadge", (0.8, 0.8, 0.8), 0.7, 0.25, image=bpy.data.images.load(BADGE_PNG, check_existing=True))
    nt = m.node_tree
    tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    nt.links.new(tex.outputs["Alpha"], nt.nodes["Principled BSDF"].inputs["Alpha"])
    try:
        m.surface_render_method = "DITHERED"
    except Exception:
        pass


# ------------------------------------------------------------------ helpers
def sheet_uv(px, py):
    return (px / SHEET[0], 1.0 - py / SHEET[1])


def hit(bvh, o, d, dist=3.0):
    d = Vector(d).normalized()
    loc, n, _, _ = bvh.ray_cast(Vector(o), d, dist)
    if loc is None:
        return None, None
    return loc, (n if n.dot(d) < 0 else -n)


def face_to(ob, n, at):
    """ob was built facing -Y around the origin: turn -Y onto n (minimal rotation) and move it to `at`."""
    q = Vector((0, -1, 0)).rotation_difference(Vector(n).normalized())
    ob.data.transform(Matrix.Translation(Vector(at)) @ q.to_matrix().to_4x4())
    return ob


def placed(ob, loc, rot=(0, 0, 0)):
    return BM.placed(ob, loc, rot)


def box(name, c, s, mat, bevel=0.0, rot=None):
    ob = G.rbox(name, c[0], c[1], c[2], s[0], s[1], s[2], mat, bevel=bevel)
    return placed(ob, (0, 0, 0), rot) if rot else ob


def lbox(name, s, mat, y=0.0, bevel=0.0, x=0.0, z=0.0):
    """box built in the local 'facing -Y' frame (front face at y - s[1]/2)."""
    return G.rbox(name, x, y + s[1] / 2, z, s[0], s[1], s[2], mat, bevel=bevel)


def cyl(name, loc, r, depth, axis, mat, verts=16):
    return G.cylinder(name, loc, r, depth, axis, mat, verts)


SEGS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
        "8": "abcdefg", "9": "abcdfg"}


def seg_digits(text, x0, y, zc, h=0.0085, w=0.0045, t=0.0009, mat="amber"):
    """7-segment readout facing -Y (the driver), left edge at x0, centred on zc; '.' is a dot after a digit."""
    o, x = [], x0
    for ch in text:
        if ch == ".":
            o.append(box("radio_seg", (x - 0.0003, y, zc - h / 2 + t / 2), (t, 0.0006, t), mat))
            x += 0.0012
            continue
        cx = x + w / 2
        spots = {"a": (cx, zc + h / 2 - t / 2, 1), "g": (cx, zc, 1), "d": (cx, zc - h / 2 + t / 2, 1),
                 "f": (x + t / 2, zc + h / 4, 0), "b": (x + w - t / 2, zc + h / 4, 0),
                 "e": (x + t / 2, zc - h / 4, 0), "c": (x + w - t / 2, zc - h / 4, 0)}
        for s in SEGS[ch]:
            sx, sz, horiz = spots[s]
            o.append(box("radio_seg", (sx, y, sz), (w - 2 * t, 0.0006, t) if horiz else (t, 0.0006, h / 2 - t), mat))
        x += w + 0.0018
    return o


def two_sided(ob, gap=0.004):
    """append a flipped copy pushed `gap` back along the normals (GTA culls back faces)."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    res = bmesh.ops.duplicate(bm, geom=bm.faces[:])
    vs = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
    nrm = {v: v.normal.copy() for v in vs}
    for v in vs:
        v.co -= nrm[v] * gap
    bmesh.ops.reverse_faces(bm, faces=[g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)])
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def attach(parts, bone, objs, lod=0):
    """join new objects into a part, matching the part's first UV layer name (join merges UVs by name).
    lod=1 tags their faces as detail (face attribute lod_tier): rig_export decimates it harder at MEDIUM and drops it
    at LOW, so the body shell keeps its shape at range."""
    objs = [o for o in objs if o]
    if not objs:
        return
    if lod:
        for o in objs:
            a = o.data.attributes.get("lod_tier") or o.data.attributes.new("lod_tier", "INT", "FACE")
            a.data.foreach_set("value", [lod] * len(o.data.polygons))
    uvn = parts[bone].data.uv_layers[0].name if parts[bone].data.uv_layers else "UVMap"
    for o in objs:
        if not o.data.uv_layers:
            o.data.uv_layers.new(name=uvn)
        else:
            o.data.uv_layers[0].name = uvn
    parts[bone] = G.join([parts[bone]] + objs, bone)


def set_mat(me, polys, key):
    names = [m.name.split(".")[0] for m in me.materials]
    if key not in names:
        me.materials.append(G.MATS[key])
        names.append(key)
    i = names.index(key)
    for p in polys:
        p.material_index = i


def islands(me, keep):
    """face -> island id over faces with keep(poly); per island (lo, hi, face count)."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    ok = [keep(p) for p in me.polygons]
    comp = [-1] * len(bm.faces)
    info = []
    for f in bm.faces:
        if comp[f.index] >= 0 or not ok[f.index]:
            continue
        k = len(info)
        comp[f.index] = k
        stack, vs, n = [f], set(), 0
        while stack:
            g = stack.pop()
            n += 1
            vs.update(v.co.copy().freeze() for v in g.verts)
            for e in g.edges:
                for h in e.link_faces:
                    if comp[h.index] < 0 and ok[h.index]:
                        comp[h.index] = k
                        stack.append(h)
        info.append((Vector([min(v[i] for v in vs) for i in range(3)]), Vector([max(v[i] for v in vs) for i in range(3)]), n))
    bm.free()
    return comp, info


# ------------------------------------------------------------------ original GTA BF badge
def badge_disc(name, r, segs=32):
    """flat disc facing -Y at the origin, UV-mapped onto the roundel of the GTA BF sheet (+x reads to the right)."""
    cx, cy, rp = ROUNDEL_PX
    verts, uvs = [(0.0, 0.0, 0.0)], [sheet_uv(cx, cy)]
    for i in range(segs):
        a = 2 * math.pi * i / segs
        verts.append((r * math.cos(a), 0.0, r * math.sin(a)))
        uvs.append(sheet_uv(cx + rp * math.cos(a), cy - rp * math.sin(a)))
    faces = [(0, 1 + (i + 1) % segs, 1 + i) for i in range(segs)]
    ob = G.mesh_obj(name, verts, faces, "bfbadge", uvs=uvs)
    G.orient_faces(ob, lambda c: Vector((0, -1, 0)))
    return ob


def badge_word(name, width, cols=1):
    """'BUERGERFAHRZEUG' strip facing -Y at the origin, on the lettering line of the GTA BF sheet;
    cols > 1 splits it along x so callers can bend it onto a curved panel."""
    x0, y0, x1, y1 = WORD_PX
    w, h = width, width * (y1 - y0) / (x1 - x0)
    verts, uvs = [], []
    for zv, py in ((-h / 2, y1), (h / 2, y0)):
        for i in range(cols + 1):
            t = i / cols
            verts.append((-w / 2 + w * t, 0, zv))
            uvs.append(sheet_uv(x0 + (x1 - x0) * t, py))
    ob = G.mesh_obj(name, verts, G.grid_faces(cols, 1), "bfbadge", uvs=uvs)
    G.orient_faces(ob, lambda c: Vector((0, -1, 0)))
    return ob


def roundel(r):
    """chrome ring + gloss backing + the original GTA roundel face, built facing -Y at the origin."""
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=r * 0.11, major_segments=40, minor_segments=8,
                                     location=(0, -0.006, 0), rotation=(math.pi / 2, 0, 0))
    ring = bpy.context.active_object
    G.apply_tf(ring)  # callers transform mesh data, so bake the torus placement in
    ring.data.materials.append(G.MATS["badge"])
    disc = G.cylinder("bdisc", (0, -0.002, 0), r * 0.92, 0.004, "y", "gloss", 32)
    face = badge_disc("bface", r * 0.97)
    face.data.transform(Matrix.Translation((0, -0.0045, 0)))
    return [ring, disc, face]


def to_world(objs, M):
    for o in objs:
        o.data.transform(M)
    return objs


# ------------------------------------------------------------------ cab: re-material the source parts
def cab_materials(parts):
    """re-material the source cab faces; returns the seat islands {'back': [(lo, hi)], 'cushion': [...]} and their faces."""
    ch = parts["chassis"].data
    names = [m.name.split(".")[0] for m in ch.materials]
    is_int = lambda p: names[p.material_index] == "interior"
    comp, info = islands(ch, is_int)
    seat, floor, roof = [], [], []
    kinds = {}
    for p in ch.polygons:
        k = comp[p.index]
        if k < 0:
            continue
        lo, hi, n = info[k]
        c, fc, nz = (lo + hi) / 2, p.center, p.normal
        if 0.1 < abs(c.x) < 0.7 and lo.y > -0.2 and hi.y < 0.6 and lo.z > Z(0.42) and hi.z < Z(1.27) and n < 800:
            seat.append(p)
            if lo.z > Z(1.0):
                kinds[k] = "headrest"
            elif hi.y < 0.15 and hi.z > Z(0.9):
                kinds[k] = "back"
            else:
                kinds[k] = "cushion"
        elif nz.z > 0.85 and fc.z < Z(0.46):
            floor.append(p)
        elif fc.z > Z(1.35) and nz.z < -0.5:
            roof.append(p)
    set_mat(ch, seat, "seat")
    set_mat(ch, floor, "carpet")
    set_mat(ch, roof, "headliner")
    # the source's lower dash / knee panel is glossy black and mirrors the sky; real 9K plastics are matte
    names = [m.name.split(".")[0] for m in ch.materials]
    knee = [p for p in ch.polygons if names[p.material_index] == "gloss" and 0.5 < p.center.y < 1.05
            and p.center.z < Z(0.9) and abs(p.center.x) < 0.7]
    set_mat(ch, knee, "interior")
    # sound-deadening carpet up the toe boards and lower firewall (the source has bare dash plastic down there)
    names = [m.name.split(".")[0] for m in ch.materials]
    fw = [p for p in ch.polygons if names[p.material_index] == "interior" and p.center.y > 0.96 and
          p.center.z < Z(0.66) and abs(p.center.x) < 0.70 and p.normal.y < -0.25 and p.normal.z > -0.3]
    set_mat(ch, fw, "carpet")
    vs = [ch.vertices[i].co.copy() for i in range(len(ch.vertices))]
    seat_bvh = BVHTree.FromPolygons(vs, [tuple(p.vertices) for p in seat])
    # carpet up the footwell sides to a cut line at h 0.46: per-face material left a sawtooth edge on the kick panels
    # (after seat_bvh: the cut renumbers the polygons)
    bm = bmesh.new(); bm.from_mesh(ch)
    names = [m.name.split(".")[0] for m in ch.materials]
    kick = lambda c: 0.45 < abs(c.x) < 0.85 and 0.70 < c.y < 1.10 and c.z < Z(0.62)
    geo = [f for f in bm.faces if names[f.material_index] in ("interior", "carpet") and kick(f.calc_center_median())]
    bmesh.ops.bisect_plane(bm, geom=geo + list({e for f in geo for e in f.edges}) + list({v for f in geo for v in f.verts}),
                           plane_co=(0, 0, Z(0.46)), plane_no=(0, 0, 1))
    for f in bm.faces:
        c = f.calc_center_median()
        if names[f.material_index] == "interior" and kick(c) and c.z < Z(0.46):
            f.material_index = names.index("carpet")
    bm.to_mesh(ch); bm.free()
    isl = {kd: [info[k][:2] for k, v in kinds.items() if v == kd] for kd in ("back", "cushion", "headrest")}
    print("[interior] seat faces", len(seat), "floor", len(floor), "roof", len(roof),
          {k: len(v) for k, v in isl.items()}, flush=True)
    return isl, seat_bvh


def seat_inserts(isl, bvh):
    """trim-coloured cloth panels hugging each backrest front and cushion top, with pleat seams across them."""
    o = []
    for lo, hi in isl["back"]:
        cx = (lo.x + hi.x) / 2
        x0, x1, h0, h1 = cx - 0.13, cx + 0.13, 0.70, 1.00
        o.append(G.project_patch("back_cloth", bvh, lambda u, v, x0=x0, x1=x1, h0=h0, h1=h1: (x0 + (x1 - x0) * u, 0.6, Z(h0 + (h1 - h0) * v)),
                                 6, 8, (0, -1, 0), 0.004, "cloth"))
        for h in (0.775, 0.85, 0.925):
            pts = [hit(bvh, (x0 + (x1 - x0) * i / 6, 0.6, Z(h)), (0, -1, 0))[0] for i in range(7)]
            pts = [p + Vector((0, 0.005, 0)) for p in pts if p is not None]
            if len(pts) > 1:
                o.append(BM.rail("pleat", pts, 0.003, "seat", smooth_n=1))
    for lo, hi in isl["cushion"]:
        cx = (lo.x + hi.x) / 2
        x0, x1, y0, y1 = cx - 0.13, cx + 0.13, 0.17, hi.y - 0.09
        o.append(G.project_patch("seat_cloth", bvh, lambda u, v, x0=x0, x1=x1, y0=y0, y1=y1: (x0 + (x1 - x0) * u, y0 + (y1 - y0) * v, Z(0.95)),
                                 6, 6, (0, 0, -1), 0.004, "cloth"))
        for y in (y0 + (y1 - y0) / 3, y0 + 2 * (y1 - y0) / 3):
            pts = [hit(bvh, (x0 + (x1 - x0) * i / 6, y, Z(0.95)), (0, 0, -1))[0] for i in range(7)]
            pts = [p + Vector((0, 0, 0.005)) for p in pts if p is not None]
            if len(pts) > 1:
                o.append(BM.rail("pleat", pts, 0.003, "seat", smooth_n=1))
    return o


# ------------------------------------------------------------------ cab: dash
def vent(w, h):
    o = [lbox("vent_frame", (w, 0.008, h), "gloss", bevel=0.004),
         lbox("vent_hole", (w - 0.014, 0.004, h - 0.014), "rubber", y=-0.003)]
    for k in range(4):
        o.append(lbox("vent_slat", (w - 0.018, 0.012, 0.0028), "fine", y=-0.007, z=-h / 2 + 0.012 + k * (h - 0.024) / 3))
    o.append(lbox("vent_tab", (0.012, 0.01, 0.009), "grey", y=-0.011, bevel=0.002))
    return G.join(o, "vent")


def heater_panel():
    """three sliders, printed legends: temperature (white dot, wedge, red dot), air distribution (stop dots),
    fan (0 1 2 3). Knobs at cool / middle / 1."""
    o = [lbox("heat_plate", (0.21, 0.006, 0.036), "gloss", bevel=0.004)]
    for x, knob in ((-0.06, -0.012), (0.0, 0.0), (0.06, -0.006)):
        o.append(lbox("heat_slot", (0.046, 0.003, 0.004), "rubber", y=-0.002, x=x, z=-0.004))
        o.append(lbox("heat_knob", (0.010, 0.014, 0.012), "fine", y=-0.009, x=x + knob, z=-0.004, bevel=0.002))
    # cold end white: a blue material would embed a whole texture set in the main yft (+160 KB) for one dot
    o.append(cyl("heat_mark", (-0.080, -0.0002, 0.010), 0.0014, 0.0012, "y", "white", 12))
    o.append(cyl("heat_mark", (-0.040, -0.0002, 0.010), 0.002, 0.0012, "y", "red", 12))
    for i in range(6):  # stepped wedge, thin at the cold end
        hh = 0.0008 + 0.0005 * i
        o.append(lbox("heat_wedge", (0.0045, 0.0008, hh), "white", y=-0.0006, x=-0.0725 + 0.005 * i, z=0.0085 + hh / 2))
    for x in (-0.018, 0.0, 0.018):
        o.append(cyl("heat_tick", (x, -0.0002, 0.010), 0.0012, 0.0008, "y", "white", 10))  # dots: bars read as 1s
    for k, x in enumerate((0.042, 0.054, 0.066, 0.078)):
        o += seg_digits(str(k), x - 0.0015, -0.0004, 0.0105, h=0.005, w=0.003, t=0.0006, mat="white")
    return G.join(o, "heater")


# Working gauges: GTA draws the live dials (needles, odometer, turn arrows, night glow) into the render target of the
# vehicles.meta dashboardType (VDT_CAVALCADE -> script_rt_dials_cavalcade). Each element sits in its own UV island of
# that target; these islands were measured from the vanilla Granger, which uses the same target: cluster-plane
# position (s right, t up, m, about the cluster centre) and the island's planar map u = au*s + bu, v = av*t + bv (GTA v,
# top down). Big dials outboard, two small gauges between them, turn arrows above those, odometer strip below.
RT_DIALS = (  # (shape, s0, s1, t0, t1, au, bu, av, bv)
    ("disc", -0.1741, -0.0676, -0.0631, 0.0421, 3.002, 0.5373, -6.001, 0.3699),
    ("disc", -0.0608, -0.0027, -0.0201, 0.0376, 2.773, 0.5013, -5.555, 0.3462),
    ("disc", 0.0041, 0.0622, -0.0201, 0.0376, 2.737, 0.4969, -5.473, 0.3474),
    ("disc", 0.0681, 0.1741, -0.0631, 0.0421, 2.968, 0.4715, -5.976, 0.3761),
    ("quad", -0.0852, -0.0632, 0.0314, 0.0476, 2.010, 0.4593, -5.486, 0.3909),
    ("quad", 0.0593, 0.0808, 0.0314, 0.0476, 2.056, 0.5404, -5.486, 0.3909),
    ("quad", -0.0623, 0.0583, -0.0453, -0.0291, 2.710, 0.5047, -5.486, 0.3708),
)
RT_SCALE = 0.74  # the Granger's 348 x 111 mm cluster into our 270 x 85 mm face
RT_T_MID = -0.00775  # vertical middle of the Granger islands
RT_DROP = 0.003  # below the face centre, clear of the binnacle hood from the driver's eye


def rt_dials(c, n):
    """the live-gauge faces on the cluster plane (c centre, n towards the driver), UV'd into the dial render target."""
    ex = Vector((1, 0, 0))
    ex = (ex - n * ex.dot(n)).normalized()
    ey = n.cross(ex)
    verts, uvs, faces = [], [], []

    def vert(s, t, isl):
        verts.append(c + n * 0.004 + ex * (s * RT_SCALE) + ey * ((t - RT_T_MID) * RT_SCALE - RT_DROP))
        au, bu, av, bv = isl[5:]
        uvs.append((au * s + bu, 1.0 - (av * t + bv)))  # Blender v is bottom-up; Sollumz flips it back
        return len(verts) - 1

    for isl in RT_DIALS:
        shape, s0, s1, t0, t1 = isl[:5]
        if shape == "quad":
            faces.append(tuple(vert(s, t, isl) for s, t in ((s0, t0), (s1, t0), (s1, t1), (s0, t1))))
            continue
        cs, ct, r, segs, rings = (s0 + s1) / 2, (t0 + t1) / 2, (s1 - s0) / 2, 32, 4
        mid = vert(cs, ct, isl)
        ring = [[vert(cs + r * k / rings * math.cos(a), ct + r * k / rings * math.sin(a), isl)
                 for a in (2 * math.pi * i / segs for i in range(segs))] for k in range(1, rings + 1)]
        faces += [(mid, ring[0][i], ring[0][(i + 1) % segs]) for i in range(segs)]
        faces += [(a[i], b[i], b[(i + 1) % segs], a[(i + 1) % segs]) for a, b in zip(ring, ring[1:]) for i in range(segs)]
    ob = G.mesh_obj("dials", verts, faces, "dialrt", uvs=uvs)
    G.orient_faces(ob, lambda _: n)
    return ob


def cluster(bvh, o):
    """live gauges in the driver's binnacle recess (back face at y ~0.93-0.955, x -0.52..-0.22, h 0.93..1.03).
    The gauge faces are returned (their own part, on the `dials` bone like the vanilla cars); the rest goes into o."""
    # flat backing on the recess back plane: a ray-projected patch climbed onto the hood underside and the recess
    # floor (both nearer the eye) and its slanted edge rows cut across the dials
    c, n = hit(bvh, (-0.37, 0.76, Z(0.979)), (0, 1, 0))
    assert c is not None, "cluster recess not found"
    o.append(face_to(lbox("cluster_back", (0.27, 0.002, 0.085), "rubber"), n, c + n * 0.0015))  # matte face
    for isl in RT_DIALS[:4:3]:  # chrome bezels round the two big dials
        s, t, r = (isl[1] + isl[2]) / 2, (isl[3] + isl[4]) / 2, (isl[2] - isl[1]) / 2 * RT_SCALE
        ex = Vector((1, 0, 0))
        ex = (ex - n * ex.dot(n)).normalized()
        at = c + n * 0.0045 + ex * (s * RT_SCALE) + n.cross(ex) * ((t - RT_T_MID) * RT_SCALE - RT_DROP)
        o.append(BM.lamp_ring("dial_rim", at, n, r, r + 0.0025, "chrome", 32, 0.004))
    return rt_dials(c, n)


def dash(bvh):
    o = []

    def drape(ob, base, step=0.02):
        """lay a part built flat at dash height `base` onto the dash top, cut every `step` in x and once along its
        middle so it can bend: the dash humps 14 mm over the cluster (h 1.032 -> 1.046), so a flat driver grille
        floated at its outer end and sank into the hump (coplanar there: it flickered)"""
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        xs = [v.co.x for v in bm.verts]
        cuts = [((min(xs) + k * step, 0, 0), (1, 0, 0)) for k in range(1, int((max(xs) - min(xs)) / step) + 1)]
        for co, no in cuts + [((0, sum(v.co.y for v in bm.verts) / len(bm.verts), 0), (0, 1, 0))]:
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
        for v in bm.verts:
            c, _ = hit(bvh, (v.co.x, v.co.y, Z(1.25)), (0, 0, -1))
            if c is not None:
                v.co.z += c.z - base
        bm.to_mesh(ob.data)
        bm.free()
        return ob

    # windscreen demister grilles on the dash top (flat h 1.032 at y 0.9-1.0 but for the hump over the cluster),
    # driver / centre / passenger
    for x0, x1 in ((-0.62, -0.22), (-0.18, 0.18), (0.22, 0.62)):
        xc = (x0 + x1) / 2
        c, _ = hit(bvh, (xc, 0.962, Z(1.25)), (0, 0, -1))
        if c is None:
            continue
        o.append(drape(box("demist", (xc, 0.962, c.z + 0.0012), (x1 - x0, 0.034, 0.0024), "trim", bevel=0.001), c.z))
        k = int((x1 - x0) / 0.016)
        for i in range(k):
            o.append(drape(box("demist_slot", (x0 + (i + 0.5) * (x1 - x0) / k, 0.962, c.z + 0.0026), (0.007, 0.026, 0.0008),
                               "rubber"), c.z, 0.01))

    def on_dash(ob, x, h, off=0.002):
        c, n = hit(bvh, (x, 0.5, Z(h)), (0, 1, 0))
        if c is None:
            bpy.data.objects.remove(ob)
            return
        o.append(face_to(ob, n, c + n * off))

    for x in (-0.07, 0.07):
        on_dash(vent(0.10, 0.05), x, 0.965)
    for x in (-0.665, 0.665):
        on_dash(vent(0.07, 0.05), x, 0.955)
    on_dash(heater_panel(), 0.0, 0.905)
    # glovebox lid, latch
    # the passenger face is near-planar here (y 0.839-0.848 for h 0.88-1.00, ~6 deg tilt): a full-size flush lid
    # (the old 7 cm one sat tangent at one point, its gap strip poking out as a dark sliver at the corner)
    on_dash(G.join([lbox("glove", (0.38, 0.004, 0.105), "interior", bevel=0.004),
                    lbox("glove_gap", (0.388, 0.0015, 0.113), "rubber", y=0.0028),
                    lbox("glove_pull_well", (0.085, 0.0012, 0.026), "rubber", y=-0.0012, z=0.030),
                    lbox("glove_pull", (0.07, 0.009, 0.014), "trim", y=-0.010, z=0.030, bevel=0.004),
                    cyl("glove_lock", (0.065, -0.005, 0.030), 0.0065, 0.006, "y", "chrome"),  # round barrel, key slot
                    lbox("glove_key", (0.0016, 0.001, 0.0075), "rubber", y=-0.0085, x=0.065, z=0.030)],
                   "glovebox"), 0.41, 0.937, 0.0005)
    # light switch left of the binnacle, hazard + rear-fog rockers right of it
    on_dash(G.join([lbox("sw_plate", (0.05, 0.004, 0.035), "gloss", bevel=0.003),
                    lbox("sw_knob", (0.03, 0.012, 0.01), "trim", y=-0.004, bevel=0.003)], "lightsw"), -0.585, 0.965)
    on_dash(G.join([lbox("hazard", (0.026, 0.012, 0.022), "red", bevel=0.003),
                    lbox("hz_tri", (0.010, 0.002, 0.008), "white", y=-0.012)], "hazard"), -0.175, 0.975)
    on_dash(lbox("rocker", (0.022, 0.010, 0.020), "gloss", bevel=0.003), -0.175, 0.945)
    # centre console under the dash: radio, cubby
    o.append(box("console", (0, 0.86, Z(0.615)), (0.20, 0.28, 0.43), "interior", bevel=0.015))
    yf = 0.72
    o.append(box("radio", (0, yf - 0.003, Z(0.745)), (0.18, 0.006, 0.05), "gloss", bevel=0.003))
    o.append(box("radio_disp", (0.015, yf - 0.0065, Z(0.757)), (0.07, 0.002, 0.014), "rubber"))  # fine matte: gloss carries the coarse trim grain
    o += seg_digits("106.4", 0.0, yf - 0.0078, Z(0.757))  # dark window, amber segments (was a flat red block)
    o.append(box("radio_slot", (0.015, yf - 0.0065, Z(0.735)), (0.09, 0.002, 0.006), "rubber"))
    for x in (-0.066, -0.040, 0.005, 0.035, 0.065):  # inside the 0.18 m faceplate (the first one overhung its edge)
        o.append(box("radio_btn", (x, yf - 0.007, Z(0.728)), (0.016, 0.004, 0.007), "grey", bevel=0.0015))
    for x in (-0.072, 0.072):
        o.append(cyl("radio_knob", (x, yf - 0.012, Z(0.75)), 0.009, 0.014, "y", "trim", 14))
    o.append(box("cubby", (0, yf - 0.002, Z(0.62)), (0.16, 0.006, 0.07), "rubber", bevel=0.006))
    o.append(box("ashtray", (0, yf - 0.004, Z(0.67)), (0.12, 0.006, 0.025), "gloss", bevel=0.003))
    # passenger parcel shelf under the dash (else you look straight at the firewall)
    o.append(box("shelf", (0.425, 0.93, Z(0.70)), (0.58, 0.18, 0.012), "interior"))
    o.append(box("shelf_lip", (0.425, 0.845, Z(0.73)), (0.58, 0.014, 0.06), "interior", bevel=0.005))
    o.append(box("shelf_cheek", (0.72, 0.93, Z(0.76)), (0.014, 0.18, 0.13), "interior", bevel=0.004))
    return o


def column():
    """shroud, stalks and ignition on the source steering column (top (-0.38, 0.59, h 0.95) -> (.., 1.15, h 0.54))."""
    o = []
    top, d = Vector((-0.38, 0.59, Z(0.95))), Vector((0, 0.56, -0.41)).normalized()
    tilt = math.atan2(d.z, d.y)  # about X: +Y onto the column axis
    # two-piece shroud from the wheel hub right into the knee panel (it used to stop short, leaving the bare tube)
    c = top + d * 0.20
    o.append(placed(G.rbox("shroud", 0, 0, 0, 0.092, 0.34, 0.082, "interior", bevel=0.024, segs=2), c, (tilt, 0, 0)))
    o.append(placed(G.rbox("shroud_seam", 0, 0, 0, 0.094, 0.30, 0.003, "rubber"), c + Vector((0, 0, -0.004)), (tilt, 0, 0)))
    # lower dash / knee panel: the source dash stops at h 0.845, leaving the pedal stalks and column tube on show.
    # A sloped block from the dash's lower edge (y 0.845) back to the firewall (1.06), console side (x -0.10) to the
    # kick panel (-0.72); the pedal arms and column run inside it and come out of its underside.
    knee = G.rbox("knee_panel", -0.405, 0.9575, Z(0.745), 0.60, 0.15, 0.21, "interior", bevel=0.012)
    for v in knee.data.vertices:  # slope the face forward at the bottom: y 0.845 at h 0.85 -> 0.90 at h 0.64
        v.co.y -= 0.262 * (v.co.z - Z(0.745))
    o.append(knee)
    slope = math.atan(0.262)  # face tilt about X
    on_face = lambda x, h, out=0.0: Vector((x, 0.8725 - 0.262 * (h - 0.745) - out, Z(h)))
    o.append(placed(G.rbox("fuse_cover", 0, 0, 0, 0.16, 0.004, 0.09, "interior", bevel=0.003), on_face(-0.58, 0.73, 0.002), (slope, 0, 0)))
    o.append(placed(G.rbox("fuse_gap", 0, 0, 0, 0.166, 0.002, 0.096, "rubber"), on_face(-0.58, 0.73, 0.0005), (slope, 0, 0)))
    o.append(placed(G.rbox("fuse_pull", 0, 0, 0, 0.03, 0.006, 0.008, "rubber", bevel=0.002), on_face(-0.58, 0.765, 0.005), (slope, 0, 0)))
    # bonnet release pull hanging under the panel's door end
    o.append(box("bonnet_pull", (-0.64, 0.90, Z(0.625)), (0.05, 0.022, 0.03), "gloss", bevel=0.006))
    o.append(box("bonnet_pull_stem", (-0.64, 0.92, Z(0.637)), (0.012, 0.03, 0.012), "gloss"))
    s = top + d * 0.06
    for sx, ang in ((-1, 10), (1, -10)):
        o.append(placed(G.rbox("stalk", 0, 0, 0, 0.11, 0.012, 0.012, "gloss", bevel=0.004), s + Vector((sx * 0.085, 0, 0)), (0, 0, math.radians(ang))))
        o.append(cyl("stalk_tip", s + Vector((sx * 0.14, -sx * 0.01, 0)), 0.009, 0.03, "x", "gloss", 10))
    k = top + d * 0.12 + Vector((0.050, 0, 0))
    o.append(cyl("ignition", k, 0.013, 0.012, "x", "chrome", 14))
    o.append(G.rbox("key", k.x + 0.020, k.y, k.z, 0.03, 0.004, 0.018, "steel"))  # head out of the lock face (x +0.006)
    return o


def pedals():
    """hanging pedals under the driver's dash (floor h 0.40, firewall y ~1.02, dash underside h ~0.82)."""
    o = []
    for px, w, hh in ((-0.47, 0.055, 0.065), (-0.33, 0.065, 0.065), (-0.20, 0.045, 0.10)):
        pad = [G.rbox("pedal", 0, 0, 0, w, 0.014, hh, "rubber", bevel=0.004)]
        for k in range(int(hh / 0.009) - 1):  # raised cross ribs on the rubber pad, 9 mm pitch
            pad.append(G.rbox("pedal_rib", 0, -0.0078, -hh / 2 + 0.009 * (k + 1), w - 0.012, 0.002, 0.003, "rubber"))
        o.append(placed(G.join(pad, "pedal"), (px, 0.92, Z(0.525)), (math.radians(-25), 0, 0)))
        o.append(placed(G.rbox("pedal_arm", 0, 0, 0, 0.012, 0.012, 0.29, "gloss"), (px, 0.962, Z(0.69)), (math.radians(-14.5), 0, 0)))
    return o


def floor_mats():
    """loose ribbed rubber mats on the carpet (floor h 0.399, flat from the seat fronts to the toe board at y 0.95)."""
    o = []
    for s in (-1, 1):
        o.append(box("floor_mat", (s * 0.40, 0.715, Z(0.4025)), (0.50, 0.45, 0.007), "mat", bevel=0.003))
        o.append(box("mat_heelpad", (s * 0.40 - s * 0.03, 0.83, Z(0.4065)), (0.20, 0.15, 0.002), "rubber", bevel=0.001))
    return o


def seat_hardware():
    """runners, frame legs, fore-aft bar and recliner hinge/lever on the source seats (outer side x 0.635, cushion
    underside h 0.448 at y 0.15 rising to 0.501 at y 0.40, open down to the carpet at 0.399)."""
    o = []
    under = lambda y: 0.448 + (y - 0.15) * 0.212  # cushion underside slope (normal (0, .21, -.98))
    for s in (-1, 1):
        for rx in (0.20, 0.56):
            x = s * rx
            o.append(box("seat_rail", (x, 0.20, Z(0.411)), (0.032, 0.50, 0.024), "grey", bevel=0.004))
            o.append(box("rail_slot", (x, 0.20, Z(0.4232)), (0.010, 0.46, 0.002), "rubber"))
            for ly in (0.10, 0.40):
                h0, h1 = 0.421, under(ly) + 0.004
                o.append(box("seat_leg", (x, ly, Z((h0 + h1) / 2)), (0.022, 0.03, h1 - h0), "grey", bevel=0.003))
        # fore-aft release bar under the cushion front
        o.append(cyl("seat_bar", (s * 0.38, 0.45, Z(0.452)), 0.0065, 0.24, "x", "steel", 10))
        for bx in (0.27, 0.49):
            o.append(placed(cyl("seat_bar_arm", (0, 0, 0), 0.0055, 0.10, "y", "steel", 8), (s * bx, 0.40, Z(0.448))))
        # recliner: hinge cover + lever on the door side
        o.append(cyl("recliner_cover", (s * 0.646, 0.06, Z(0.60)), 0.046, 0.022, "x", "trim", 24))
        o.append(cyl("recliner_cap", (s * 0.658, 0.06, Z(0.60)), 0.016, 0.004, "x", "grey", 16))
        o.append(placed(G.rbox("recliner_lever", 0, 0, 0, 0.014, 0.15, 0.022, "trim", bevel=0.006),
                        (s * 0.652, 0.17, Z(0.565)), (math.radians(-8), 0, 0)))
    return o


KNOB, KNOB_FRAME = [], []  # stock gear knob meshes + its bone frame (set by gear_and_handbrake)


def gear_and_handbrake():
    o = []
    base = Vector((0, 0.62, Z(0.40)))
    prof = []
    for i in range(41):  # 8 points a fold: 4 read as hard stepped tiers
        t = i / 40
        prof.append((0.062 * (1 - t) + 0.014 * t + 0.0045 * math.cos(t * 10 * math.pi) * (1 - 0.5 * t), 0.11 * t))
    gaiter = G.lathe("gaiter", prof, 20, ["rubber"])
    o.append(placed(gaiter, base, (0, -math.pi / 2, 0)))
    tilt = math.radians(12)
    top = base + Vector((0, -0.30 * math.sin(tilt), 0.30 * math.cos(tilt)))
    o.append(placed(cyl("gear_lever", (0, 0, 0), 0.007, 0.30, "z", "gloss", 8), (base + top) / 2, (tilt, 0, 0)))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=(0, 0, 0), segments=16, ring_count=10)
    knob = bpy.context.active_object
    knob.data.materials.append(G.MATS["gloss"])
    knob.scale = (0.022, 0.022, 0.019)
    # the knob goes on misc_m (import_bought) so the mod-shop knobs can hide it. KNOB_FRAME = that bone: Benny's
    # knob_smod* stand on its Z (leaned with the lever) 167.5 mm along X, ball centre 160 mm up -> on our ball
    KNOB[:] = [placed(knob, top + Vector((0, 0, 0.012))), cyl("gear_cap", top + Vector((0, 0, 0.030)), 0.012, 0.002, "z", "chrome", 16)]
    u = Vector((0, -math.sin(tilt), math.cos(tilt)))
    KNOB_FRAME[:] = [Matrix.Translation(top + Vector((0, 0, 0.012)) - u * 0.160 - Vector((0.1675, 0, 0))) @ Matrix.Rotation(tilt, 4, "X")]
    # handbrake between the seats, rear end up
    o.append(box("hb_boot", (0, 0.16, Z(0.415)), (0.07, 0.16, 0.03), "rubber", bevel=0.01))
    o.append(placed(G.rbox("hb_lever", 0, 0, 0, 0.032, 0.26, 0.026, "gloss", bevel=0.008), (0, 0.10, Z(0.47)), (math.radians(-14), 0, 0)))
    o.append(placed(G.rbox("hb_grip", 0, 0, 0, 0.04, 0.11, 0.034, "trim", bevel=0.012, segs=2), (0, 0.0, Z(0.50)), (math.radians(-14), 0, 0)))
    o.append(cyl("hb_button", (0, -0.058, Z(0.515)), 0.008, 0.012, "y", "grey", 10))
    return o


BELT_Y = -0.205  # the belts hang on the B-pillar trim's inner face (y -0.16..-0.25), behind the door aperture
BELT_H = (0.47, 0.60, 0.75, 0.90, 1.00, 1.08, 1.15, 1.22)  # retractor .. upper anchor (shoulder height)


def belt(bvh, s):
    """seat belt webbing hugging the B-pillar trim from the retractor up to the anchor: a strap swept through
    ray hits on the trim (it tumbles in from |x| 0.775 at h 0.47 to 0.673 at h 1.2), plus anchor and retractor."""
    pts = []
    for h in BELT_H:
        c, n = hit(bvh, (s * 0.55, BELT_Y, Z(h)), (s, 0, 0))  # from outboard of the seats and headrests
        assert c is not None, ("no B-pillar trim for the belt", s, h)
        pts.append((c, n))
    verts, faces = [], []
    for c, n in pts[1:]:  # webbing from just above the retractor
        for dw, dn in ((-0.023, 0.004), (0.023, 0.004), (0.023, 0.008), (-0.023, 0.008)):
            verts.append(c + Vector((0, dw, 0)) + n * dn)
    for k in range(len(pts) - 2):
        a, b = 4 * k, 4 * k + 4
        faces += [(a + i, a + (i + 1) % 4, b + (i + 1) % 4, b + i) for i in range(4)]
    faces += [(3, 2, 1, 0), tuple(len(verts) - 4 + i for i in range(4))]
    strap = G.mesh_obj("belt", verts, faces, "rubber")
    bm = bmesh.new()
    bm.from_mesh(strap.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)  # closed tube: consistent outward winding on both sides
    bm.to_mesh(strap.data)
    bm.free()
    top, nt = pts[-1]
    low, nl = pts[0]
    return [strap,
            face_to(lbox("belt_ring", (0.06, 0.012, 0.035), "gloss", bevel=0.005), nt, top + nt * 0.009 + Vector((0, 0, 0.012))),
            face_to(lbox("retractor", (0.09, 0.05, 0.11), "interior", bevel=0.012), nl, low + nl * 0.025)]


def belts_visors_lamp(bvh):
    o = []
    for s in (-1, 1):
        o += belt(bvh, s)
        o.append(box("buckle_stalk", (s * 0.105, 0.06, Z(0.50)), (0.022, 0.018, 0.10), "rubber", bevel=0.004))
        o.append(box("buckle", (s * 0.105, 0.06, Z(0.575)), (0.03, 0.024, 0.06), "gloss", bevel=0.006))
        o.append(box("buckle_btn", (s * 0.105, 0.06, Z(0.607)), (0.016, 0.012, 0.004), "red"))
        # sun visor stowed flat 5 mm under the headliner (h 1.508 at y 0.25 -> 1.493 at y 0.40, ~6 deg), pivot rod in
        # its front edge. Front edge at y 0.372 and outer end at |x| 0.49: the header trim starts at y 0.375-0.40
        # (h 1.46-1.49, dipping to the corners) and the A-pillar seal at |x| 0.54; further forward the trim poked through
        o.append(placed(G.rbox("visor", 0, 0, 0, 0.34, 0.15, 0.018, "headliner", bevel=0.008, segs=2), (s * 0.32, 0.297, Z(1.489)), (math.radians(-6), 0, 0)))
        o.append(cyl("visor_rod", (s * 0.32, 0.367, Z(1.4845)), 0.006, 0.34, "x", "gloss", 8))
        o.append(box("visor_clip", (s * 0.13, 0.36, Z(1.486)), (0.02, 0.03, 0.02), "interior", bevel=0.005))
    # interior mirror: the source housing (|x| < 0.13, h up to 1.434) floats under the screen: stem up to a black
    # pad bonded to the glass (inner face at y 0.4955 for h 1.455, screen slope dz/dy -0.68)
    n = Vector((0, -0.562, -0.827))
    o.append(face_to(lbox("mirror_pad", (0.045, 0.006, 0.03), "rubber", y=-0.006, bevel=0.002), n, (0, 0.4955, Z(1.455))))
    o.append(cyl("mirror_stem", (0, 0.4905, Z(1.437)), 0.0055, 0.024, "z", "rubber", 10))
    # passenger grab handle under the headliner edge above the door, behind the visor
    for y in (-0.02, 0.20):
        o.append(box("grab_post", (0.462, y, Z(1.474)), (0.020, 0.024, 0.034), "interior", bevel=0.006))
    o.append(box("grab_bar", (0.462, 0.09, Z(1.452)), (0.024, 0.25, 0.020), "interior", bevel=0.008))
    o.append(box("cab_lamp", (0, 0.0, Z(1.503)), (0.12, 0.06, 0.012), "interior", bevel=0.004))
    o.append(box("cab_lens", (0, 0.0, Z(1.4955)), (0.10, 0.045, 0.004), "white", bevel=0.002))
    return o


def steering_badge(parts):
    """original BF roundel on the horn pad (wheel plane from PCA of its vertices)."""
    import numpy as np
    sw = parts["steeringwheel"]
    P = np.array([v.co[:] for v in sw.data.vertices])
    c = P.mean(0)
    w, V = np.linalg.eigh(np.cov((P - c).T))
    n = Vector(V[:, 0]).normalized()
    if n.y > 0:
        n = -n  # toward the driver
    bvh = G.bvh_of([sw])
    loc, _ = hit(bvh, Vector(c) + n * 0.3, -n)
    if loc is None:
        return
    b = badge_disc("sw_badge", 0.022)
    b.data.transform(Matrix.Translation((0, -0.0045, 0)))
    face = G.join([G.cylinder("pad_disc", (0, -0.002, 0), 0.026, 0.004, "y", "gloss", 24), b], "swb")
    attach(parts, "steeringwheel", [face_to(face, n, loc + n * 0.001)])


# ------------------------------------------------------------------ cab: door cards
def door_card(s):
    """trim on a front door card (card plane x ~ s*0.767, y -0.2..0.8, h 0.45..1.05)."""
    xc = s * 0.767
    o = [box("card_insert", (xc - s * 0.004, 0.26, Z(0.775)), (0.008, 0.50, 0.21), "cloth", bevel=0.003),
         box("card_pipe", (xc - s * 0.002, 0.26, Z(0.775)), (0.004, 0.512, 0.222), "trim", bevel=0.002),
         box("armrest", (xc - s * 0.025, 0.30, Z(0.635)), (0.045, 0.30, 0.035), "interior", bevel=0.012),
         box("pull_cup", (xc - s * 0.046, 0.36, Z(0.64)), (0.004, 0.08, 0.02), "gloss", bevel=0.002),
         box("pocket_lip", (xc - s * 0.037, 0.33, Z(0.515)), (0.008, 0.55, 0.09), "interior", bevel=0.004),
         box("pocket_floor", (xc - s * 0.019, 0.33, Z(0.472)), (0.035, 0.55, 0.008), "interior"),
         box("release_cup", (xc - s * 0.002, 0.68, Z(0.90)), (0.006, 0.085, 0.036), "gloss", bevel=0.004),
         box("release", (xc - s * 0.009, 0.672, Z(0.90)), (0.012, 0.07, 0.012), "chrome", bevel=0.004),
         cyl("winder_base", (xc - s * 0.006, 0.62, Z(0.78)), 0.024, 0.012, "x", "trim", 16),
         placed(G.rbox("winder_arm", 0, 0, 0, 0.008, 0.075, 0.014, "gloss", bevel=0.003), (xc - s * 0.016, 0.59, Z(0.772)), (math.radians(15), 0, 0)),
         cyl("winder_knob", (xc - s * 0.035, 0.555, Z(0.763)), 0.011, 0.035, "x", "trim", 12),
         # push-down lock pin on the sill trim at the rear of the door (sill top h ~0.994)
         cyl("lock_pin", (s * 0.762, -0.04, Z(0.995)), 0.0055, 0.04, "z", "trim", 10),
         cyl("lock_bezel", (s * 0.762, -0.04, Z(0.996)), 0.011, 0.004, "z", "interior", 16),
         # round speaker grille ahead of the map pocket
         cyl("speaker_rim", (xc - s * 0.004, 0.69, Z(0.53)), 0.062, 0.008, "x", "interior", 24),
         cyl("speaker", (xc - s * 0.007, 0.69, Z(0.53)), 0.054, 0.004, "x", "trim", 24)]
    for k in range(-4, 5):
        hw = math.sqrt(0.05 ** 2 - (k * 0.011) ** 2)
        o.append(box("speaker_slot", (xc - s * 0.0095, 0.69, Z(0.53 + k * 0.011)), (0.002, 2 * hw, 0.004), "rubber"))
    return o


def door_lock(parts):
    """the bought model has the chrome key barrel (behind the outside handle, h ~0.87) on the right front door only:
    mirror it onto the driver's door."""
    ob = G.copy_obj(parts["door_pside_f"])
    names = [m.name.split(".")[0] if m else "" for m in ob.data.materials]
    at = Vector((0.87, -0.05, Z(0.87)))
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    drop = [f for f in bm.faces if names[f.material_index] != "chrome" or (f.calc_center_median() - at).length > 0.03]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    n = len(bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    if not n:
        print("[interior] WARNING no key barrel on door_pside_f to mirror", flush=True)
        bpy.data.objects.remove(ob)
        return []
    ob.data.transform(Matrix.Scale(-1, 4, (1, 0, 0)))
    ob.data.flip_normals()
    return [ob]


# ------------------------------------------------------------------ load area
def lining_panel(bvh, s, y0, y1, h0, h1, clear=None):
    """flat hardboard sheet just inside the innermost point of the wall over y0..y1, h0..h1, with corner screws.
    clear: a part the sheet's foot must also stay 12 mm inside (the rear bumper, which is the wall below h 0.58 at the
    tail): the sheet leans in at the foot, its top stays put for the capping strip. Returns the parts and the face's
    |x| as a function of h."""
    grid = [(y0 + (y1 - y0) * i / 6, h0 + (h1 - h0) * j / 4) for i in range(7) for j in range(5)]
    xs = [hit(bvh, (0, y, Z(h)), (s, 0, 0))[0] for y, h in grid]
    w = wb = min(abs(p.x) for p in xs if p is not None) - 0.012
    for y, h in grid if clear is not None else ():
        p, t = hit(clear, (0, y, Z(h)), (s, 0, 0))[0], (h - h0) / (h1 - h0)
        if p is not None and t < 1:  # the line (wb at h0) .. (w at h1) passes 12 mm inside p
            wb = min(wb, (abs(p.x) - 0.012 - w * t) / (1 - t))
    wx = lambda h: wb + (w - wb) * (h - h0) / (h1 - h0)
    panel = box("lining", (s * (w + 0.003), (y0 + y1) / 2, Z((h0 + h1) / 2)), (0.006, abs(y1 - y0) - 0.006, h1 - h0), "lining")
    for v in panel.data.vertices:  # (the right bumper's side is 13 mm further in than the left: its corner showed outside)
        v.co.x -= s * (w - wx(v.co.z - Z(0)))
    o = [panel]
    for y in (y0 - 0.03, (y0 + y1) / 2, y1 + 0.03):
        for h in (h0 + 0.03, h1 - 0.03):
            o.append(cyl("screw", (s * (wx(h) - 0.001), y, Z(h)), 0.006, 0.004, "x", "chrome", 8))
    return o, wx


def section(bvh, y, c_h, a0, a1, n, off):
    """points on the body skin in the plane y (rays from (0, y, c_h) at angles a0..a1 deg in xz), pushed inward."""
    pts = []
    o = Vector((0, y, Z(c_h)))
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        loc, nn = hit(bvh, o, (math.cos(a), 0, math.sin(a)))
        if loc is not None:
            pts.append(loc + (o - loc).normalized() * off)
    return pts


def roof_bow(bvh, y, c_h=1.2, low=1.13):
    """top-hat section (52 mm base on the skin, 32 mm crown 20 mm in) swept round the box section in the plane y,
    down to h low on both sides: the wall's ledge (1.13), or the cant rail (1.72) for a roof-only bow."""
    c = Vector((0, y, Z(c_h)))
    rays = [(c, (math.cos(a), 0, math.sin(a))) for a in (math.radians(176 - 172 * i / 30) for i in range(31))]
    # ends stand on the wall's ledge (inside, the wall steps in 2.5 cm at h 1.11-1.125), like the box's own pressings;
    # wall followed in 1.5 cm steps (a chord from the capping to the arc stood 1 cm out through the skin above it)
    side = lambda sx: [(Vector((0, y, Z(1.13 + 0.015 * k))), (sx, 0, 0)) for k in range(9)]
    rays = side(-1) + rays + side(1)[::-1]
    hits = [h for h in (hit(bvh, o_, r)[0] for o_, r in rays) if h is not None and h.z >= Z(low) - 1e-4]
    rings = []
    for i, loc in enumerate(hits):
        d = (c - loc).normalized()
        # a roof-only bow's ends flatten into the skin over three steps, as a pressed bow's welded tabs do
        f = 1.0 if low < 1.2 else min(1.0, (i + 1) / 4, (len(hits) - i) / 4)
        base, crown = loc + d * 0.003, loc + d * (0.003 + 0.020 * f)
        rings.append([base + Vector((0, -0.026, 0)), crown + Vector((0, -0.016 - 0.010 * (1 - f), 0)),
                      crown + Vector((0, 0.016 + 0.010 * (1 - f), 0)), base + Vector((0, 0.026, 0))])
    ob = G.rings_to_obj("roof_bow", rings, False, "shut", cap_front=True, cap_rear=True)
    G.fix_normals(ob, inward=True)  # an arch: 'away from the centroid' is toward the skin, which GTA culls from inside
    return ob


def cargo(parts, bvh):
    o = []
    bumper = G.bvh_of([parts["bumper_r"]])  # the wall below h 0.58 at the tail
    fh = FLOOR_H
    # floor slab over the low underbody (h 0.25-0.37), sill plate, lashing rings
    # floor: thin slab (the body narrows to x 0.48 below h 0.3 at the tail, and the sills are at |x| 0.84)
    # centre strip full length, outer strips stop at the wheel-arch humps (the tyre top is at h 0.63)
    yr, hc, r = D.REAR_AXLE, D.WHEEL_R, 0.42  # hump: arc round the wheel centre, top at h 0.735
    a0 = math.asin((fh - hc) / r)
    ya, yb = yr + r * math.cos(a0), yr - r * math.cos(a0)  # hump ends at floor level (-0.94, -1.75)
    o.append(box("cargo_floor", (0, (FLOOR_Y0 - 2.06) / 2, Z(fh - 0.02)), (1.08, -2.06 - FLOOR_Y0, 0.04), "ply"))
    for s in (-1, 1):
        for a, b, xo in ((-0.30, ya, 0.815), (yb, -2.06, 0.77)):  # the tail corners tuck in under the bumper
            o.append(box("cargo_floor", (s * (0.54 + xo) / 2, (a + b) / 2, Z(fh - 0.015)), (xo - 0.54, a - b, 0.03), "ply"))
    o.append(box("sill_plate", (0, -2.095, Z(fh + 0.004)), (1.34, 0.075, 0.012), "steel", bevel=0.003))  # ends under the D-pillar flanges
    for s in (-1, 1):
        for y in (-0.55, -0.90, -1.90):
            o.append(box("lash_plate", (s * 0.74, y, Z(fh + 0.0025)), (0.05, 0.06, 0.005), "steel", bevel=0.0015))
            bpy.ops.mesh.primitive_torus_add(major_radius=0.02, minor_radius=0.0035, major_segments=16, minor_segments=6,
                                             location=(s * 0.74, y, Z(fh + 0.007)))
            t = bpy.context.active_object
            t.data.materials.append(G.MATS["steel"])
            o.append(t)
        # painted wheel-arch hump over the tyre, black liner underneath, rolled (painted) edge: a black rubber strip
        # there read as a loose cable lying over the hump against the white paint
        n, xi, xo = 20, s * 0.54, s * 0.86
        arc = [(yr + r * math.cos(a0 + (math.pi - 2 * a0) * i / n), hc + r * math.sin(a0 + (math.pi - 2 * a0) * i / n)) for i in range(n + 1)]
        for mat, d in (("shut", 0.0), ("rubber", -0.004)):
            verts = []
            for y, h in arc:
                k = (r + d) / r
                verts += [(xi - s * d, yr + (y - yr) * k, Z(hc + (h - hc) * k)), (xo, yr + (y - yr) * k, Z(hc + (h - hc) * k))]
            faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(n)]
            faces.append(tuple(2 * i for i in range(n + 1)))  # inner end wall
            hump = G.mesh_obj("arch_hump", verts, faces, mat)
            sign = 1 if mat == "shut" else -1
            G.orient_faces(hump, lambda c, sign=sign, s=s: Vector((-s * 0.3, c.y - yr, c.z - Z(hc))) * sign)
            o.append(hump)
        o.append(BM.rail("arch_edge", [(xi, y, Z(h)) for y, h in arc], 0.006, "shut", smooth_n=1))
        # flat hardboard side lining to h 1.02 (the body side tucks in above), capping strip
        w, wxs = 0.83, []
        for y0, y1, h0 in ((-0.43, ya, fh), (ya, yb, 0.745), (yb, -1.99, fh)):
            p, wx = lining_panel(bvh, s, y0, y1, h0, 1.02, clear=bumper if y0 == yb else None)
            o += p
            wxs.append(wx)
            w = min(w, wx(1.02))
        # the sheets stop 3 mm short of each joint (and the tail one stands 1 cm further in than the arch one): the
        # white wall showed through. A dark backing strip 1 mm behind the outer sheet's back face.
        for yj, a, b in ((ya, wxs[0], wxs[1]), (yb, wxs[1], wxs[2])):
            xb = max(f(h) for f in (a, b) for h in (0.745, 1.02)) + 0.006 + 0.001
            o.append(box("lining_joint", (s * (xb + 0.0015), yj, Z((0.745 + 1.02) / 2)), (0.003, 0.05, 1.02 - 0.745), "lining"))
        # cove over the 5 cm slot between the tail floor strip (|x| 0.77, under the bumper's tuck) and the lining
        # (wx: the tail panel's face): the bumper's inner skin showed through it from the load area
        w0 = wx(fh + 0.04)
        cove = G.mesh_obj("floor_cove", [(s * 0.765, yb, Z(fh + 0.0005)), (s * (w0 - 0.001), yb, Z(fh + 0.04)),
                                         (s * (w0 - 0.001), -1.985, Z(fh + 0.04)), (s * 0.765, -1.985, Z(fh + 0.0005))],
                          [(0, 1, 2, 3)], "trim")
        G.orient_faces(cove, lambda c, s=s: Vector((-s, 0, 1)))
        o.append(cove)
        # the arch lining starts at h 0.745 (the hump's top): where the hump runs down at its rear end a triangle was
        # left open onto the bumper's inner skin. A lining strip in the tail panel's plane, standing on the hump.
        ys = [yb + 0.025 * i for i in range(11)]
        hump_h = lambda y: hc + r * math.sin(math.acos(max(-1.0, min(1.0, (y - yr) / r))))
        verts = [v for y in ys for v in ((s * wx(hump_h(y) - 0.005), y, Z(hump_h(y) - 0.005)), (s * wx(0.76), y, Z(0.76)))]
        fill = G.mesh_obj("lining", verts, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(ys) - 1)], "lining")
        G.orient_faces(fill, lambda c, s=s: Vector((-s, 0, 0)))
        o.append(fill)
        o.append(box("lining_cap", (s * (w - 0.004), (-0.43 - 1.99) / 2, Z(1.025)), (0.012, 1.56, 0.02), "trim", bevel=0.004))
        # D-pillar trim across the rear corner (hides the rear lamp backs), both faces
        yd, xi = -1.975, s * 0.665
        hs = [fh, 0.6, 0.8, 1.0, 1.2, 1.32, 1.45]  # the tail rounds in above ~1.5
        outer = [hit(bvh, (s * 0.5, yd, Z(h)), (s, 0, 0))[0] for h in hs]
        verts, faces = [], []
        for h, p in zip(hs, outer):
            x = p.x - s * 0.015 if p is not None else s * 0.80  # rounded corner: stay inside the skin
            verts += [(xi, yd, Z(h)), (x, yd, Z(h))]
        for i in range(len(hs) - 1):
            faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
        dp = G.mesh_obj("dpillar", verts, faces, "lining")
        G.orient_faces(dp, lambda c: Vector((0, 1, 0)))
        o.append(two_sided(dp, 0.006))
        # return flange back to the door shut line: the lamp housings (|x| >= 0.672, y >= -2.15) stay hidden
        # flange back towards the door skin (y -2.10), clipped per height to stay inside the rounding tail corner
        # (a full-height box poked out through the corner above h ~1.3 as grey wedges)
        verts = []
        for h in hs:
            ye = yd
            for k in range(1, 11):
                y = yd - 0.0125 * k
                p, _ = hit(bvh, (s * 0.4, y, Z(max(h, 0.6))), (s, 0, 0))  # the body skin ends above the floor at the tail
                # (bumper below): the floor row probed at its own height tapered the flange to nothing, a gap into the bumper
                if p is None or abs(p.x) < abs(xi) + 0.012:
                    break
                ye = y
            verts += [(xi + s * 0.003, yd, Z(h)), (xi + s * 0.003, ye, Z(h))]
        fl = G.mesh_obj("dpillar_flange", verts, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(hs) - 1)], "lining")
        o.append(two_sided(fl, 0.004))
    # roof bows: painted top-hat pressings on the skin. The one on the strip between the side pressings runs from one
    # side's lining capping over the roof to the other; the others span the roof only, clear of the pressings (where
    # the Glazed Box Sides mod puts its windows)
    o.append(roof_bow(bvh, -1.145))
    for y in (-0.77, -1.55):
        o.append(roof_bow(bvh, y, low=1.72))
    o.append(box("cargo_lamp", (0, -1.25, Z(1.842)), (0.16, 0.07, 0.02), "interior", bevel=0.006))
    o.append(box("cargo_lens", (0, -1.25, Z(1.831)), (0.14, 0.055, 0.006), "white", bevel=0.002))
    # the bought rear bumper's mounting tabs (x +-0.70, y -1.70, h 0.576) stood 4-6 cm up through the rear end of
    # each hump: drop the bumper faces above the hump inside the load area (below it they are in the wheel well)
    bum = parts.get("bumper_r")
    if bum:
        bm = bmesh.new()
        bm.from_mesh(bum.data)

        def above(c):
            k = (c.y - yr) / r
            return abs(c.x) < 0.80 and -1.78 < c.y < -1.55 and abs(k) <= 1 and \
                Z(hc + r * math.sin(math.acos(k)) - 0.003) < c.z < Z(0.70)
        dead = [f for f in bm.faces if any(above(bum.matrix_world @ v.co) for v in f.verts)]
        bmesh.ops.delete(bm, geom=dead, context="FACES")
        bm.to_mesh(bum.data)
        bm.free()
        print("[interior] bumper tab faces above the humps removed:", len(dead), flush=True)
    return o


def rear_door_trims(parts):
    """flat hardboard panels on the rear doors, resting on the inner skin's ridges (h 0.52..0.95, under the windows)."""
    h0, h1 = 0.52, 0.95
    for bone, x0, x1 in (("door_dside_r", -0.63, 0.10), ("door_pside_r", 0.18, 0.63)):
        bvh = G.bvh_of([parts[bone]])
        ys = [hit(bvh, (x0 + (x1 - x0) * i / 8, -1.6, Z(h0 + (h1 - h0) * j / 6)), (0, -1, 0))[0] for i in range(9) for j in range(7)]
        ys = [p.y for p in ys if p is not None]
        if not ys:
            continue
        yf = max(ys) + 0.01  # front face just proud of the most inward ridge
        th = 0.01  # the door is only ~5 cm thick: keep clear of the outer skin
        o = [box("rdoor_trim", ((x0 + x1) / 2, yf - th / 2, Z((h0 + h1) / 2)), (x1 - x0, th, h1 - h0), "lining", bevel=0.003)]
        for u in (0.04, 0.5, 0.96):
            for h in (h0 + 0.03, h1 - 0.03):
                o.append(cyl("screw", (x0 + (x1 - x0) * u, yf + 0.001, Z(h)), 0.006, 0.004, "y", "chrome", 8))
        xm = x1 - 0.06 if bone == "door_dside_r" else x0 + 0.06  # grab handle next to the centre split
        o.append(box("grab", (xm, yf + 0.03, Z(0.78)), (0.022, 0.025, 0.16), "trim", bevel=0.008))
        o.append(box("grab_foot", (xm, yf + 0.012, Z(0.70)), (0.022, 0.024, 0.02), "trim", bevel=0.004))
        o.append(box("grab_foot", (xm, yf + 0.012, Z(0.86)), (0.022, 0.024, 0.02), "trim", bevel=0.004))
        attach(parts, bone, o, lod=1)


def door_seal(parts):
    """rubber seal at the bottom of the 1.7 cm slit between the closed barn doors (x 0.135..0.152): the hems' edge
    faces are back faces from inside, so outside showed through. It sits just inside the outer skins, between the
    doors' shut fins, half on each door (meeting at x 0.1435) so either can open first."""
    bvd, bvp = G.bvh_of([parts["door_dside_r"]]), G.bvh_of([parts["door_pside_r"]])
    rows = []
    for k in range(141):
        h = 0.42 + 0.01 * k
        a, b = hit(bvd, (0.128, -2.6, Z(h)), (0, 1, 0))[0], hit(bvp, (0.158, -2.6, Z(h)), (0, 1, 0))[0]
        ia, ib = hit(bvd, (0.128, -1.6, Z(h)), (0, -1, 0))[0], hit(bvp, (0.158, -1.6, Z(h)), (0, -1, 0))[0]
        if None in (a, b, ia, ib):
            if rows:
                break
            continue
        rows.append([h, max(a.y, b.y), min(ia.y, ib.y)])
    # deepest outer skin of the neighbouring rows (never crosses a handle-recess lip between rows), 4 mm in, but inside
    # the inner skin; where the door is only ~4 mm thick (plate recess) halfway, so its back copy stays in too
    rows = [(r[0], min(yo + 0.004, max(r[2] - 0.002, (yo + r[2]) / 2)))
            for i, r in enumerate(rows) for yo in [max(q[1] for q in rows[max(0, i - 1):i + 2])]]
    if len(rows) < 2:
        print("[interior] WARNING no barn-door split found for the seal", flush=True)
        return
    for bone, x0, x1 in (("door_dside_r", 0.134, 0.1435), ("door_pside_r", 0.1435, 0.153)):  # the gap only: wider showed as tabs on the plate-recess lip
        verts = [v for h, y in rows for v in ((x0, y, Z(h)), (x1, y, Z(h)))]
        ob = G.mesh_obj("door_seal", verts, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(rows) - 1)], "rubber")
        G.orient_faces(ob, lambda c: Vector((0, 1, 0)))
        attach(parts, bone, [two_sided(ob, 0.001)], lod=1)


# ------------------------------------------------------------------ entry point
def open_cab(parts):
    """the bought model closes the cab off behind the seats (painted panel, its inner copy and an interior trim
    skin). Most 9K / Inca vans have a mesh partition there instead (partition(), a removable extra), so cut
    the wall out inside the cab's cross-section (OPEN_*), keeping the cab floor (h < 0.44) and the roof-step header
    (h > 1.53). The wall's faces are long fans from the pillars to the middle, so they are split at |x| = OPEN_X first:
    deleting whole fans also took the box-front skin outboard of the cab, which left see-through holes behind the
    doors. The cut follows the cab's tumblehome, because that skin reaches in under the roof sides."""
    ch = parts["chassis"]
    names = [m.name.split(".")[0] for m in ch.data.materials]
    bm = bmesh.new()
    bm.from_mesh(ch.data)

    def wall(f):
        c = f.calc_center_median()
        return names[f.material_index] in ("paint", "shut", "interior", "headliner") and -0.52 < c.y < -0.05 \
            and Z(0.44) < c.z < Z(1.53) and (abs(f.normal.y) > 0.3 or abs(f.normal.z) < 0.6 or c.z < Z(1.40))

    tag = bm.faces.layers.int.new("wall")  # face layers survive the split, so the pieces stay known
    for f in bm.faces:  # x-range overlaps the opening: a face spanning it (no vertex inside) counts too
        xs = [v.co.x for v in f.verts]
        f[tag] = int(wall(f) and min(xs) < OPEN_X and max(xs) > -OPEN_X)
    planes = []
    for sx in (1, -1):
        planes.append((Vector((sx * OPEN_X, 0, 0)), Vector((sx, 0, 0))))
        planes.append((Vector((sx * OPEN_SLANT[0], 0, Z(OPEN_SLANT[1]))), Vector((sx * OPEN_N[0], 0, OPEN_N[1])).normalized()))
    for co, no in planes:
        faces = [f for f in bm.faces if f[tag]]
        geom = faces + list({e for f in faces for e in f.edges}) + list({v for f in faces for v in f.verts})
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, dist=1e-5)
    cut = [f for f in bm.faces if f[tag] and all((f.calc_center_median() - co).dot(no) < 0 for co, no in planes)]
    if os.environ.get("BF_SHOW_CUT"):  # debug: paint the cut red instead of deleting it
        ch.data.materials.append(G.MATS["red"])
        for f in cut:
            f.material_index = len(ch.data.materials) - 1
    else:
        bmesh.ops.delete(bm, geom=cut, context="FACES")
    # the B-pillar ears' trim skin beside the opening faces the cab only: seen from the load area through the
    # partition mesh it vanished and the door glass showed through (tools/leaks.py ESCAPE). Flipped copy 2 mm behind.
    bm.normal_update()
    ears = [f for f in bm.faces for c in [f.calc_center_median()] if names[f.material_index] == "trim" and f.normal.y > 0.8
            and -0.30 < c.y < -0.10 and 0.40 < abs(c.x) < 0.62 and Z(0.80) < c.z < Z(1.55)]
    res = bmesh.ops.duplicate(bm, geom=ears)
    for g in res["geom"]:
        if isinstance(g, bmesh.types.BMVert):
            g.co.y -= 0.002
        elif isinstance(g, bmesh.types.BMFace):
            g.normal_flip()
    bm.to_mesh(ch.data)
    bm.free()
    print("[interior] cab back wall faces removed:", len(cut), "B-pillar ear faces backed:", len(ears), flush=True)


def liner_path(step=0.02, smooth=12):
    """the opening's outline in (x, h), floor to floor: up |x| = OPEN_X, along the slant, across under the header;
    corners rounded by smoothing (the lips still reach past the sharp cut corners)."""
    sl = OPEN_N[1] / OPEN_N[0]  # slant: x = OPEN_SLANT[0] - sl * (h - OPEN_SLANT[1])
    hk = OPEN_SLANT[1] - (OPEN_X - OPEN_SLANT[0]) / sl
    xt = OPEN_SLANT[0] - sl * (LINER_TOP - OPEN_SLANT[1])
    corners = [(-OPEN_X, FLOOR_H), (-OPEN_X, hk), (-xt, LINER_TOP), (xt, LINER_TOP), (OPEN_X, hk), (OPEN_X, FLOOR_H)]
    pts = []
    for a, b in zip(corners, corners[1:]):
        n = max(1, round(math.dist(a, b) / step))
        pts += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    pts.append(corners[-1])
    for _ in range(smooth):
        pts = [pts[0]] + [((q[0] + 2 * p[0] + r[0]) / 4, (q[1] + 2 * p[1] + r[1]) / 4)
                          for q, p, r in zip(pts, pts[1:], pts[2:])] + [pts[-1]]
    return pts


def opening_liner():
    """moulded trim lining the cut through the cab's back wall (B-pillar ears + header): a C-section swept round the
    opening, inner face just inside the cut, lips over the cab-side and load-side faces. Covers the raw skin edges
    and the headliner's rear end with or without the partition; the belts hang on its sides."""
    pts = liner_path()
    verts, faces = [], []
    for i, (x, h) in enumerate(pts):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
        t = Vector((b[0] - a[0], b[1] - a[1])).normalized()
        m = Vector((-t.y, t.x))  # outward: into the wall
        yf = -0.050 - 0.12 * (h - FLOOR_H)  # just in front of the cab-side faces (y -0.059 at the floor, -0.166 at h 1.2)
        yb = max(-0.298 - 0.147 * (h - FLOOR_H), -0.41) + 0.025 * min(max((h - 1.2) / 0.25, 0), 1)  # load-side face
        lip = 0.035 + 0.045 * min(max((h - 1.30) / 0.12, 0), 1)  # at the top, up past the headliner (h 1.51)
        for o, y in ((lip, yf), (0.002, yf), (-0.006, yf - 0.008), (-0.006, yb + 0.008), (0.002, yb), (lip, yb)):
            verts.append((x + m.x * o, y, Z(h + m.y * o)))
    for i in range(len(pts) - 1):
        a, b = 6 * i, 6 * i + 6
        faces += [(a + j, b + j, b + j + 1, a + j + 1) for j in range(5)]  # normals: inner face into the opening, lips +-y
    return G.mesh_obj("opening_liner", verts, faces, "interior")


def part_pt(s, h, w=0.0):
    """partition plane (s across, h height, w towards the load area) -> world."""
    return Vector((s, PART_Y0 - PART_LEAN * (h - FLOOR_H) - w, Z(h)))


def in_plane(ob, s, h, w=0.0):
    ob.data.transform(Matrix.Translation(part_pt(s, h, w)) @ Matrix.Rotation(math.atan(PART_LEAN), 4, "X"))
    return ob


def clip(poly, a, b, c):
    """Sutherland-Hodgman: the part of poly with a*s + b*h + c >= 0."""
    out = []
    for i, p in enumerate(poly):
        q = poly[i - 1]
        fp, fq = a * p[0] + b * p[1] + c, a * q[0] + b * q[1] + c
        if (fp >= 0) != (fq >= 0):
            t = fq / (fq - fp)
            out.append((q[0] + (p[0] - q[0]) * t, q[1] + (p[1] - q[1]) * t))
        if fp >= 0:
            out.append(p)
    return out


def part_outline(bvh, n=120, inset=0.010):
    """the load area's cross-section in the partition plane (CCW in s, h), from in-plane rays, floor flattened."""
    up = Vector((0, -PART_LEAN, 1)).normalized()
    c = part_pt(0, PART_HC)
    dirs = [Vector((math.cos(2 * math.pi * i / n), 0, 0)) + up * math.sin(2 * math.pi * i / n) for i in range(n)]
    rs = [(loc - c).length - inset if loc is not None else None for loc, _ in (hit(bvh, c, d) for d in dirs)]
    for i in range(n):  # a ray that slips through a seam takes its neighbours' reach
        nb = sorted(r for r in (rs[(i + k) % n] for k in (-2, -1, 1, 2)) if r is not None)
        if rs[i] is None or rs[i] > nb[len(nb) // 2] * 1.15:
            rs[i] = nb[len(nb) // 2]
    pts = []
    for d, r in zip(dirs, rs):
        p = c + d * r
        q = (p.x, max(p.z - Z(0), FLOOR_H))
        if not pts or math.dist(pts[-1], q) > 0.002:
            pts.append(q)
    return pts


def smooth_loop(pts, n, fixed=lambda p: False):
    for _ in range(n):
        pts = [p if fixed(p) else ((q[0] + 2 * p[0] + r[0]) / 4, (q[1] + 2 * p[1] + r[1]) / 4)
               for q, p, r in zip(pts[-1:] + pts[:-1], pts, pts[1:] + pts[:1])]
    return pts


def inset_poly(pts, width):
    """offset a CCW loop inward by width(inward normal) (mitred)."""
    out = []
    for i in range(len(pts)):
        p0, p1, p2 = (Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[(i + 1) % len(pts)]))
        n1, n2 = [Vector((-e.y, e.x)) for e in ((p1 - p0).normalized(), (p2 - p1).normalized())]
        m = (n1 + n2).normalized()
        q = p1 + m * width(m) / max(m.dot(n1), 0.5)
        out.append((q.x, q.y))
    return out


def fill2d(name, loops, w0, w1, mat, bevel=0.0):
    """flat slab between w0 and w1 in the partition plane, outline = loops[0], holes = loops[1:] (curve fill)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.fill_mode = "2D", "BOTH"
    cu.extrude, cu.bevel_depth, cu.bevel_resolution = (w1 - w0) / 2 - bevel, bevel, 1
    for loop in loops:
        sp = cu.splines.new("POLY")
        sp.points.add(len(loop) - 1)
        for p, (s, h) in zip(sp.points, loop):
            p.co = (s, h, 0, 1)
        sp.use_cyclic_u = True
    ob = G.link(bpy.data.objects.new(name, cu))
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    verts = [part_pt(v.co.x, v.co.y, (w0 + w1) / 2 + v.co.z) for v in me.vertices]
    faces = [tuple(p.vertices) for p in me.polygons]
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    bpy.data.meshes.remove(me)
    return G.mesh_obj(name, verts, faces, mat)


def mesh_wires(win, pitch, r):
    """welded square mesh filling a convex window: vertical wires on the cab side, horizontal on the load side."""
    verts, faces = [], []

    def span(ax, v):
        ts = []
        for p, q in zip(win, win[1:] + win[:1]):
            if (p[ax] - v) * (q[ax] - v) <= 0 and p[ax] != q[ax]:
                ts.append(p[1 - ax] + (q[1 - ax] - p[1 - ax]) * (v - p[ax]) / (q[ax] - p[ax]))
        return (min(ts) - 0.01, max(ts) + 0.01) if len(ts) > 1 else None  # ends run into the frame

    for ax, w in ((0, -r), (1, r)):
        lo, hi = min(p[ax] for p in win), max(p[ax] for p in win)
        v = lo + pitch * 0.6
        while v < hi - pitch * 0.3:
            sp = span(ax, v)
            if sp:
                k = len(verts)
                for t in sp:
                    for du, dw in ((-r, -r), (r, -r), (r, r), (-r, r)):
                        s, h = (v + du, t) if ax == 0 else (t, v + du)
                        verts.append(part_pt(s, h, w + dw))
                faces += [(k + j, k + (j + 1) % 4, k + 4 + (j + 1) % 4, k + 4 + j) for j in range(4)]
                faces += [(k + 3, k + 2, k + 1, k), (k + 4, k + 5, k + 6, k + 7)]
            v += pitch
    ob = G.mesh_obj("mesh_wires", verts, faces, "pgrey")
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)  # closed bars: outward
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def partition(bvh):
    """factory cab partition (the SEAT Inca / 9K load-area photos): light grey moulded frame round two welded-mesh
    windows, centre post, dark ribbed two-piece lower panel. Fills the load area's section in a plane leaning with
    the B-pillar ring, 1-2 cm behind it. Built for vehicle extra_1 (on at spawn: FLAG_EXTRAS_ALL)."""
    outline = smooth_loop(part_outline(bvh), 3, lambda p: p[1] <= FLOOR_H + 1e-6)  # ray noise off the roof seams
    r0, r1 = PART_RAIL
    side, top, post = PART_FRAME
    inner = smooth_loop(inset_poly(outline, lambda m: side + (top - side) * max(0.0, -m.y)), 6)
    inner = clip(inner, 0, 1, -r1)
    wins = [clip(inner, -1, 0, -post), clip(inner, 1, 0, -post)]
    o = [fill2d("part_frame", [clip(outline, 0, 1, -r0)] + wins, -0.012, 0.012, "pgrey", bevel=0.004),
         fill2d("part_panel", [clip(outline, 0, -1, r0)], -0.008, 0.008, "interior")]
    o += [mesh_wires(w, PART_PITCH, PART_WIRE / 2) for w in wins]
    o.append(in_plane(G.rbox("part_seam", 0, 0, 0, 0.026, 0.028, r0 - FLOOR_H, "interior", bevel=0.004), 0, (FLOOR_H + r0) / 2))
    for s in (-1, 1):
        for h in (0.56, 0.82):  # pressed ribs, both faces
            o.append(in_plane(G.rbox("part_rib", 0, 0, 0, 0.56, 0.034, 0.04, "interior", bevel=0.015, segs=2), s * 0.40, h))
        for k in range(5):  # rail screws on the load side
            o.append(in_plane(cyl("part_screw", (0, 0, 0), 0.006, 0.004, "y", "gloss", 8), s * (0.08 + 0.16 * k), (r0 + r1) / 2, 0.0125))
    ob = G.join(o, "extra_1")
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UVMap")
    return ob


def build(parts):
    isl, seat_bvh = cab_materials(parts)  # first: seats become "seat"/"cloth", so the wall cut can't touch them
    open_cab(parts)
    bvh = G.bvh_of([parts["chassis"]])  # the body as bought, before anything is added
    objs = []
    parts["dials"] = cluster(bvh, objs)  # the live gauge faces: their own part on the `dials` bone
    parts["extra_1"] = partition(bvh)
    liner = opening_liner()
    objs += [liner] + seat_inserts(isl, seat_bvh) + dash(bvh) + column() + pedals() + floor_mats() + seat_hardware() + gear_and_handbrake() + belts_visors_lamp(G.bvh_of([liner])) + cargo(parts, bvh)
    attach(parts, "chassis", objs, lod=1)
    steering_badge(parts)
    attach(parts, "door_dside_f", door_card(-1), lod=1)
    attach(parts, "door_pside_f", door_card(1), lod=1)
    attach(parts, "door_dside_f", door_lock(parts), lod=1)
    rear_door_trims(parts)
    door_seal(parts)
