"""Turn the purchased Caddy Mk2 model (FBX) into the named-part blend rig_export.py consumes:
one mesh object per GTA bone (chassis, doors, bonnet, lamps, glass, wheel_lf ...), our material names,
lamp lenses on the light atlas, VW / Caddy branding swapped for BF / Kaddi.

blender -b --factory-startup --python blender/import_bought.py -- <model.fbx> <out.blend>
"""
import bpy, bmesh, sys, os, math, json
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom as G
import build_model as BM
import textures as TX
import dims as D
import interior as INT
import underbody as UB
import engine_bay as EB
import bf_design as BFD
import pressings as PRS
import hidden as HID
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "parts", "wheels"))
import bf_steel as BS  # parts/wheels (git submodule parts/: cuppacodes/vehicle-parts)
import rockstar_tyre as RT

GTA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "source", "gta")  # Rockstar dumps: not in git

SRC, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
Z = D.Z

# ground plane, stray helper, antenna (floats off the roof), VW roundels + backing, "Caddy" script
DROP = {"Plane001", "Kapak tutac001", "Anten", "caddy", "wos", "Object001", "arma",
        "gril",  # the real van's four-slat grille: bf_design.grille() replaces it
        "plastic", "plastic001"}  # its lower-bumper vents and lamp blanks: bf_design.intakes() replaces them
MAT = {"red": "paint", "Car paint ": "paint", "paint 1": "paint", "Plastic": "trim", "plastic black": "trim",
       "black": "rubber", "chrome 2": "chrome", "silver": "hubcap", "Glass": "glass", "Glass ön": "glass",
       "Glass_liht": "glass", "glass_red": "lights", "glass_yellow": "lights", "Material #2234281": "plate",
       "Teker_Yanak": "rubber", "Teker_Diş": "rubber", "Dots Stroke": "trim"}
OBJ_MAT = {"egzos": {"silver": "steel"}, "interior": {"Plastic": "interior"}, "alt": {"Plastic": "rubber"},
           "lens": {"Glass": "lights"}, "far.001": {"Glass": "lights"}, "sinyaller": {"Glass": "lights"},
           "gril": {"Plastic": "gloss"}}
# collapse-decimate the over-dense purchased parts (782k tris total) to a GTA budget
DECIM = {"far.001": 0.10, "sinyaller": 0.10, "ikaz": 0.08, "sinyal yan": 0.3, "silecek": 0.25, "mirror": 0.3,
         "mirror in": 0.5, "gril1": 0.3, "gril": 0.5, "light": 0.45, "light sinyal": 0.2, "far": 0.4, "far_in": 0.45,
         "cam fitil": 0.4, "fitil.001": 0.45, "yak koruma": 0.5, "anahtar": 0.12, "anahtar 1": 0.12, "kulp": 0.4,
         "plastic": 0.4, "plastic001": 0.4, "egzos": 0.5, "tampon": 0.45, "tanpon": 0.45, "mirror1": 0.4,
         "interior": 0.7}
WHEEL_DECIM = {"wheel": 0.5, "rim": 0.6}
REAR_LAMPS = ("far.001", "sinyaller")
# matte faces keep this share of their tris in the _hi (G.matte_decimate; 0.5 was indistinguishable in first person
# and round the body, the _hi target is <= 205k)
MATTE_RATIO = 0.70


def log(*a):
    print("[import]", *a, flush=True)


# ------------------------------------------------------------------ load + normalise
def load():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.import_scene.fbx(filepath=SRC)
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    for o in list(bpy.data.objects):
        if o.type != "MESH" or o.name in DROP:
            bpy.data.objects.remove(o)
    # front to +Y, tyre contact (z = 0.93 in the file) onto GROUND
    M = Matrix.Translation((0, 0, -0.93 + D.GROUND)) @ Matrix.Rotation(math.pi, 4, "Z")
    for o in bpy.data.objects:
        if o.data.users > 1:
            o.data = o.data.copy()
        o.data.transform(M @ o.matrix_world)
        o.matrix_world = Matrix()


NO_ORIENT = {"windows", "arka cam001", "interior"}  # glass pairs are sorted separately; cabin parts face inward


def orient_outward(o):
    """the purchased file mixes winding: closed parts get consistent normals, open body shells face away from the
    car's long axis (GTA culls back faces, so an inward shell would be invisible from outside)."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    comp, _ = loose_parts(o.data)
    groups = {}
    for f in bm.faces:
        groups.setdefault(comp[f.index], []).append(f)
    flipped = 0
    for faces in groups.values():
        edges = {e for f in faces for e in f.edges}
        if all(e.is_manifold for e in edges):
            bmesh.ops.recalc_face_normals(bm, faces=faces)
            continue
        s = 0.0
        for f in faces:
            c = f.calc_center_median()
            ax = Vector((0, min(max(c.y, -1.8), 1.8), Z(0.8)))
            s += f.calc_area() * f.normal.dot(c - ax)
        if s < 0:
            for f in faces:
                f.normal_flip()
            flipped += 1
    bm.to_mesh(o.data)
    bm.free()
    if flipped:
        log("flipped", flipped, "open parts of", o.name)


def decimate(o, ratio):
    m = o.modifiers.new("dec", "DECIMATE")
    m.ratio = ratio
    G.select_only([o])
    bpy.ops.object.modifier_apply(modifier=m.name)


def remap_mats(o):
    """swap the purchased materials for ours (by name) and remember each face's original material name."""
    me = o.data
    orig = [m.name if m else "" for m in me.materials]
    over = OBJ_MAT.get(o.name, {})
    keys = [over.get(n, MAT.get(n, "trim")) for n in orig]
    uniq = sorted(set(keys))
    src = [me.materials[p.material_index].name if me.materials[p.material_index] else "" for p in me.polygons] \
        if len(me.materials) else ["" for _ in me.polygons]
    idx = [uniq.index(keys[p.material_index]) if p.material_index < len(keys) else 0 for p in me.polygons]
    me.materials.clear()
    for k in uniq:
        me.materials.append(G.MATS[k])
    for p, i in zip(me.polygons, idx):
        p.material_index = i
    return src


# ------------------------------------------------------------------ part assignment
def loose_parts(me):
    """face -> loose-part id, and per part (bbox min, max)."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    comp = [-1] * len(bm.faces)
    boxes = []
    for f in bm.faces:
        if comp[f.index] >= 0:
            continue
        k = len(boxes)
        comp[f.index] = k
        stack, vs = [f], set()
        while stack:
            g = stack.pop()
            vs.update(g.verts)
            for v in g.verts:
                for h in v.link_faces:
                    if comp[h.index] < 0:
                        comp[h.index] = k
                        stack.append(h)
        boxes.append((Vector([min(v.co[i] for v in vs) for i in range(3)]),
                       Vector([max(v.co[i] for v in vs) for i in range(3)])))
    bm.free()
    return comp, boxes


def side(c, left, right):
    return left if c.x < 0 else right


def in_front_door(lo, hi):
    c = (lo + hi) / 2
    return abs(c.x) > 0.55 and lo.y > D.DOOR_R - 0.03 and hi.y < D.DOOR_F + 0.03 and c.z > Z(0.25)


def rear_lamp_bone(c, fc, mat):
    if mat not in ("glass_red", "Glass"):
        return side(c, "taillight_l", "taillight_r")
    z = fc.z
    if z > 0.355:  # BF order, top down: red tail, amber indicator, clear reverse, red brake (the real van: amber top)
        return side(c, "taillight_l", "taillight_r")
    if z > 0.27:
        return side(c, "indicator_lr", "indicator_rr")
    if z > 0.19:
        return side(c, "reversinglight_l", "reversinglight_r")
    return side(c, "brakelight_l", "brakelight_r")


REAR_BANDS = (0.355, 0.27, 0.19)  # rear_lamp_bone's split heights (local z)


def bisect_lamps(src):
    """cut the rear lamp lens faces at the band heights rear_lamp_bone splits on: whole triangles straddling two
    bands took one colour, giving an amber wedge down the red and a lumpy reversing band."""
    for name in REAR_LAMPS:
        o = bpy.data.objects.get(name)
        if o is None:
            continue
        uniq = sorted(set(src[name]))
        bm = bmesh.new()
        bm.from_mesh(o.data)
        lay = bm.faces.layers.int.new("srcmat")
        bm.faces.ensure_lookup_table()
        for f, m in zip(bm.faces, src[name]):
            f[lay] = uniq.index(m)
        for z in REAR_BANDS:
            fs = [f for f in bm.faces if uniq[f[lay]] in ("glass_red", "Glass")]
            geom = fs + list({e for f in fs for e in f.edges}) + list({v for f in fs for v in f.verts})
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1))
        bm.to_mesh(o.data)
        bm.free()
        a = o.data.attributes["srcmat"]
        src[name] = [uniq[d.value] for d in a.data]
        o.data.attributes.remove(a)
        assert len(src[name]) == len(o.data.polygons)


def assign(name, lo, hi, fc, mat):
    """bone for one face of object `name` (lo/hi: its loose part's bbox, fc: face centre, mat: original material)."""
    c = (lo + hi) / 2
    if name.startswith(("wheel_", "rim_")):
        if name.startswith("rim_") and hi.y - lo.y < 0.12:  # VW logo pieces on the centre cap
            return None
        return "wheel_lf" if c.x < 0 and c.y > 0 else None
    if name == "windows":
        return "windscreen" if abs(c.x) < 0.5 else side(c, "window_lf", "window_rf")
    if name == "arka cam001":
        return "window_lr" if c.x < D.REAR_SPLIT_X else "window_rr"
    if name in ("arka003", "fitil", "anahtar 1", "Plane007"):
        return "door_dside_r" if c.x < D.REAR_SPLIT_X else "door_pside_r"
    if name == "plate":
        return "plate_r"
    if name == "plate1":
        return "plate_f"
    if name in ("far", "far_in", "lens", "light"):
        return side(c, "headlight_l", "headlight_r")
    if name == "light sinyal":
        return side(c, "indicator_lf", "indicator_rf")
    if name in REAR_LAMPS:
        return rear_lamp_bone(c, fc, mat)
    if name in ("tampon", "plastic", "plastic001"):
        return "bumper_f"
    if name == "tanpon":
        return "bumper_r"
    if name == "gril1":
        return "bonnet"
    if name == "interior" and -0.6 < c.x < -0.15 and 0.45 < c.y < 0.8 and Z(0.75) < c.z < Z(1.15) and hi.z - lo.z > 0.2:
        return "steeringwheel"
    if name == "Bady" and lo.y > 0.9 and abs(c.x) < 0.3 and c.z > Z(0.75):
        return "bonnet"
    if name == "yak koruma" and abs(c.x) > 0.5 and hi.z > Z(1.2):  # door window frames: the B-pillar trim stays put
        return side(c, "door_dside_f", "door_pside_f") if fc.y > D.DOOR_R + 0.005 else "chassis"
    if name in ("Bady", "interior", "kulp", "mirror", "mirror in", "yak koruma", "fitil.001", "anahtar") \
            and in_front_door(lo, hi):
        return side(c, "door_dside_f", "door_pside_f")
    return "chassis"


def split_into_bones(objs, src_mats):
    pieces = {}
    for o in objs:
        me = o.data
        comp, boxes = loose_parts(me)
        mats = src_mats[o.name]
        bones = [assign(o.name, *boxes[comp[p.index]], p.center, mats[p.index]) for p in me.polygons]
        for bone in sorted({b for b in bones if b}):
            dup = o.copy()
            dup.data = me.copy()
            bpy.context.scene.collection.objects.link(dup)
            bm = bmesh.new()
            bm.from_mesh(dup.data)
            bm.faces.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if bones[f.index] != bone], context="FACES")
            bm.to_mesh(dup.data)
            bm.free()
            pieces.setdefault(bone, []).append(dup)
        bpy.data.objects.remove(o)
    return {b: G.join(objs, b) for b, objs in pieces.items()}


# ------------------------------------------------------------------ lamps on the light atlas
LAMP_REGION = {"door_dside_r": "white", "headlight": "head", "indicator_lf": "amber", "indicator_rf": "amber", "indicator_lr": "amber",
               "indicator_rr": "amber", "taillight": "red", "brakelight": "red", "reversinglight": "clear"}


def thin_lamp(o, ratio=0.35):
    """lamp optics are in the atlas texture (lamp_uvs), not the geometry: the bought lenses carry ~2k tris each of
    smooth wrap-around surface (42k over the 12 lamps). Collapse-decimated with every material border and open edge
    locked (weight 0), so the lens outlines, the housing seams and the cut-outs stay exactly where they were; run
    before lamp_uvs, which re-projects the lens UVs onto the new faces. Returns tris removed."""
    me = o.data
    t0 = sum(len(p.vertices) - 2 for p in me.polygons)
    bm = bmesh.new()
    bm.from_mesh(me)
    free = [i for i, v in enumerate(bm.verts) if not v.is_boundary and len({f.material_index for f in v.link_faces}) == 1]
    bm.free()
    vg = o.vertex_groups.new(name="thin_lamp")
    vg.add(free, 1.0, "REPLACE")
    m = o.modifiers.new("thin", "DECIMATE")
    m.ratio, m.use_collapse_triangulate, m.vertex_group = ratio, True, vg.name
    G.select_only([o])
    bpy.ops.object.modifier_apply(modifier=m.name)
    o.vertex_groups.remove(o.vertex_groups["thin_lamp"])
    return t0 - sum(len(p.vertices) - 2 for p in o.data.polygons)


def lamp_uvs(o):
    """planar-map the lit lens faces of a lamp part onto its atlas tile (or the side repeaters, in the chassis)."""
    me = o.data
    li = [i for i, m in enumerate(me.materials) if m and m.name.split(".")[0] == "lights"]
    if not li or not me.uv_layers:
        return
    region = next((r for k, r in LAMP_REGION.items() if o.name.startswith(k)), "amber")
    u0, v0, u1, v1 = TX.ATLAS[region]
    # chassis: only the side repeaters (the dash dials carry their own atlas UVs)
    polys = [p for p in me.polygons if p.material_index in li and (o.name != "chassis" or abs(p.center.x) > 0.75)]
    groups = {}
    for p in polys:  # side repeaters: one tile per side
        groups.setdefault(p.center.x < 0, []).append(p)
    uv = me.uv_layers[0].data
    for ps in groups.values():
        vs = [me.vertices[v].co for p in ps for v in p.vertices]
        n = sum((p.normal for p in ps), Vector())
        ax = (0, 2) if abs(n.y) >= abs(n.x) else (1, 2)  # project on the plane the lamp faces
        lo = [min(v[a] for v in vs) for a in ax]
        hi = [max(v[a] for v in vs) for a in ax]
        flip = (n.y < 0) if ax[0] == 0 else (n.x > 0)  # keep the tile reading left-to-right from outside
        for p in ps:
            for l in p.loop_indices:
                co = me.vertices[me.loops[l].vertex_index].co
                s = (co[ax[0]] - lo[0]) / max(hi[0] - lo[0], 1e-6)
                t = (co[ax[1]] - lo[1]) / max(hi[1] - lo[1], 1e-6)
                if flip:
                    s = 1 - s
                uv[l].uv = (u0 + (u1 - u0) * (0.04 + 0.92 * s), v0 + (v1 - v0) * (0.04 + 0.92 * t))


# ------------------------------------------------------------------ inside faces (GTA culls back faces)
def inner_copy(o, pred, offset, mat_of, tier=2):
    """duplicate the faces matching pred(face) flipped and pushed inward, so panels have an inside. tier 2: HIGH only;
    the source faces are flagged lod_inside and rig_export gives each LOD a coincident flipped copy of them instead
    (decimated apart from the skin it is 8 mm behind, the copy poked through it: see-through patches at range)."""
    me = o.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    lay = bm.faces.layers.int.get("lod_tier") or bm.faces.layers.int.new("lod_tier")  # before any face refs: a new layer frees them
    ins = bm.faces.layers.int.get("lod_inside") or bm.faces.layers.int.new("lod_inside")
    sel = [f for f in bm.faces if pred(f)]
    if not sel:
        bm.free()
        return
    names = [m.name.split(".")[0] for m in me.materials]
    keys = {f: mat_of(f) for f in sel}  # decided on the source faces (their loose-part ids are known)
    for f in sel:
        f[ins] = int(tier == 2)  # duplicate copies the flag: cleared on the copies below
    res = bmesh.ops.duplicate(bm, geom=sel)
    fmap = res["face_map"]
    new_v = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
    nrm = {v: v.normal.copy() for v in new_v}
    for v in new_v:
        v.co -= nrm[v] * offset
    for s_f in sel:
        f = fmap[s_f]
        f.normal_flip()
        f[lay] = tier
        f[ins] = 0
        k = keys[s_f]
        if k not in names:
            me.materials.append(G.MATS[k])
            names.append(k)
        f.material_index = names.index(k)
    # the copy has the outer skin's density, which only the gloss paint needed: merge its coplanar faces (shape-lossless)
    tris = lambda: sum(len(f.verts) - 2 for f in bm.faces)
    t0 = tris()
    # never across a face attribute's border (box_window: a merged face took one side's value and the window
    # opening's inside stayed on the chassis)
    key = lambda f: tuple(f[l] for l in bm.faces.layers.int.values())
    ev = [e for e in {e for s_f in sel for e in fmap[s_f].edges} if len({key(f) for f in e.link_faces}) == 1]
    new_v = [v for v in new_v if len({key(f) for f in v.link_faces}) == 1]
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1.5), use_dissolve_boundaries=False, verts=new_v, edges=ev,
                             delimit={"MATERIAL"})
    log("inner copy %s: %d tris merged away" % (o.name, t0 - tris()))
    bm.to_mesh(me)
    bm.free()


def island_inside(o, probe, offset=0.002):
    """the loose part nearest probe is modelled facing out but only seen from inside (the lower-grille box behind
    the bumper's centre intake, looked into through its open front): give it a copy facing in. GTA culls the back
    faces, so without it the intake showed straight through to the bay (tools/leaks.py out)."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    p = o.matrix_world.inverted() @ Vector(probe)
    seed = min(bm.faces, key=lambda f: (f.calc_center_median() - p).length)
    assert (seed.calc_center_median() - p).length < 0.03, ("nothing at", probe, o.name)
    isl, stack = {seed.index}, [seed]
    while stack:
        for e in stack.pop().edges:
            for g in e.link_faces:
                if g.index not in isl:
                    isl.add(g.index)
                    stack.append(g)
    bm.free()
    assert len(isl) < 200, ("island too big to be the grille box", len(isl))
    inner_copy(o, lambda f: f.index in isl, offset, lambda f: "rubber", tier=0)  # seen from outside at any range
    return len(isl)


# ------------------------------------------------------------------ BF / Kaddi branding
def surface_y(bvh, x, z, back):
    """y of the body surface at (x, z), probing from the front (back=False) or the rear."""
    o = Vector((x, -3.0 if back else 3.0, z))
    hit = bvh.ray_cast(o, Vector((0, 1 if back else -1, 0)))
    return hit[0].y if hit[0] is not None else (D.TAIL_Y if back else D.NOSE_Y)


def aerial(ch):
    """roof mast aerial at the front-left of the cab roof (every 90s van had one): base on the roof skin, black mast
    raked back 40 deg, tip ball."""
    bvh = BVHTree.FromObject(ch, bpy.context.evaluated_depsgraph_get())
    x, y = -0.45, 0.30
    loc, n, _, _ = bvh.ray_cast(Vector((x, y, 3.0)), Vector((0, 0, -1)))
    tilt = Matrix.Translation(loc) @ Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4()
    base = G.rbox("aerial_base", 0, 0, 0.008, 0.035, 0.065, 0.02, "trim", bevel=0.009)
    pivot = G.cylinder("aerial_pivot", (0, -0.012, 0.02), 0.009, 0.02, "x", "trim", 12)
    mast = G.cylinder("aerial", (0, 0, 0), 0.0032, 0.40, "z", "trim", 8)
    mast.data.transform(Matrix.Translation((0, -0.012, 0.02)) @ Matrix.Rotation(math.radians(40), 4, "X") @ Matrix.Translation((0, 0, 0.20)))
    tip = G.cylinder("aerial_tip", (0, 0, 0), 0.006, 0.012, "z", "trim", 10)
    tip.data.transform(Matrix.Translation((0, -0.012, 0.02)) @ Matrix.Rotation(math.radians(40), 4, "X") @ Matrix.Translation((0, 0, 0.40)))
    objs = [base, pivot, mast, tip]
    for o in objs:
        o.data.transform(tilt)
    return objs


DARK_MATS = {"trim", "rubber", "interior", "gloss", "underbody", "grey", "lining", "mat", "carpet"}


def close_bonnet_lip(o):
    """the bought grille's centre ran across the bonnet's front edge: without it the skin's lower edge and the inner
    panel's front edge are 6-8 mm apart over |x| < 0.138 (open edges at x 0, +-0.048, +-0.138), and the open bonnet
    showed the skin's back face along its leading edge (culled in game: see-through). Bridge them with a painted hem.
    Returns the faces added."""
    assert o.matrix_world == Matrix.Identity(4)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    yf = max(v.co.y for v in bm.verts)
    paint = G.mat_index(o.data, "paint")
    skin, panel = {}, {}
    for e in bm.edges:
        if len(e.link_faces) != 1:
            continue
        side = skin if e.link_faces[0].material_index == paint else panel
        for v in e.verts:
            k = round(v.co.x, 3)
            if abs(k) < 0.139 and v.co.y > yf - 0.02 and (k not in side or v.co.y > side[k].co.y):
                side[k] = v  # the front-most open vertex at this x
    xs = sorted(skin)
    assert xs == sorted(panel) and len(xs) == 5, (xs, sorted(panel))
    for a, b in zip(xs, xs[1:]):
        f = bm.faces.new((skin[a], skin[b], panel[b], panel[a]))
        f.material_index = paint
        if f.normal.z > 0:
            f.normal_flip()
        for lp in f.loops:  # UVs / vertex colours from a neighbouring corner of the same vertex
            lp.copy_from(next(q for q in lp.vert.link_loops if q.face is not f))
    bm.to_mesh(o.data)
    bm.free()
    return len(xs) - 1


def even_box_front(o):
    """the bought box sides' front edge (the 2-3 mm roll into the B-pillar shut, y -0.17..-0.13) zig-zags in and out of
    the panel row by row (-16..+7 mm at h 0.38-0.96), so the 17 cm triangles from it back to the flat panel twist 3-6
    deg each way: a dark smeared band behind the cab doors in game. Shift each row of edge vertices as one onto the
    flat panel's section (probed 20 cm behind), keeping its roll. Returns the rows moved."""
    from mathutils.bvhtree import BVHTree
    me = o.data
    assert o.matrix_world.is_identity
    paint = {i for i, m in enumerate(me.materials) if m and m.name.split(".")[0] == "paint"}
    bvh = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    moved = 0
    for s in (-1, 1):
        out = {v for p in me.polygons if p.material_index in paint and s * p.normal.x > 0.5 for v in p.vertices}
        rows = {}
        for i in out:
            c = me.vertices[i].co
            if s * c.x > 0.80 and -0.175 < c.y < -0.125 and Z(0.36) < c.z < Z(0.97):
                rows.setdefault(round(c.z, 3), []).append(i)
        assert len(rows) >= 8, ("box front edge rows", s, len(rows))
        for z, vs in rows.items():
            last = min(vs, key=lambda i: me.vertices[i].co.y)  # the row's vertex on the panel side of the roll
            hit = bvh.ray_cast(Vector((s * 1.5, -0.36, z)), Vector((-s, 0, 0)), 1.2)[0]
            d = abs(hit.x) - s * me.vertices[last].co.x
            assert abs(d) < 0.025, ("box front edge off the panel", s, z, d)
            if abs(d) > 0.0005:
                for i in vs:
                    me.vertices[i].co.x += s * d
                moved += 1
    me.update()
    return moved


def clear_false_sharp(o):
    """sharp edges the source marks between nearly flat faces of one material are smoothing-group splits, not creases:
    under gloss paint they shade as facets (a strip of flat triangles on the cab roof's rear corners). Also the whole
    band there (|x| 0.43-0.50, y -0.30..0.30, h 1.50-1.62): its borders run 21-54 deg on what is a smooth radius on
    the real roof. Returns the edges cleared."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    n = 0
    for e in bm.edges:
        if e.smooth or len(e.link_faces) != 2:
            continue
        a, b = e.link_faces
        if a.material_index != b.material_index or a.normal.length < 0.5 or b.normal.length < 0.5:
            continue
        c = o.matrix_world @ ((e.verts[0].co + e.verts[1].co) / 2)
        band = o.name == "chassis" and 0.43 < abs(c.x) < 0.50 and -0.30 < c.y < 0.30 and Z(1.50) < c.z < Z(1.62)
        if a.normal.angle(b.normal) < math.radians(60 if band else 15):
            e.smooth = True
            n += 1
    bm.to_mesh(o.data)
    bm.free()
    return n


def planar_cleanup(o):
    """merge coplanar faces (within 1 deg) on dark, non-paint materials; never across materials or UV seams.
    Lossless in shape, ~12k tris off the HIGH LOD. Paint is left alone: thin triangles streak under gloss paint."""
    me = o.data
    names = [m.name.split(".")[0] if m else "" for m in me.materials]
    dark = lambda f: names[f.material_index] in DARK_MATS
    bm = bmesh.new()
    bm.from_mesh(me)
    t0 = sum(len(f.verts) - 2 for f in bm.faces)
    es = [e for e in bm.edges if e.link_faces and all(dark(f) for f in e.link_faces)]
    vs = [v for v in bm.verts if v.link_faces and all(dark(f) for f in v.link_faces)]
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1.0), use_dissolve_boundaries=False, verts=vs, edges=es,
                             delimit={"MATERIAL", "SEAM", "UV"})
    t1 = sum(len(f.verts) - 2 for f in bm.faces)
    bm.to_mesh(me)
    bm.free()
    return t0 - t1


def lettering(body, x, y, z, size, back):
    ry = (math.pi / 2, 0, 0) if back else (math.pi / 2, 0, math.pi)
    return G.text_mesh("lettering", body, size, (x, y + (-0.002 if back else 0.002), z), ry, 0.0025, "badge")


# ------------------------------------------------------------------ main
def main():
    load()
    BM.init_mats()
    INT.init_mats()
    UB.init_mats()
    for o in bpy.data.objects:
        if o.name not in NO_ORIENT:
            orient_outward(o)
    for o in list(bpy.data.objects):
        r = DECIM.get(o.name)
        if r is None and o.name.startswith(("wheel_", "rim_")):
            r = WHEEL_DECIM[o.name.split("_")[0]]
        if r:
            decimate(o, r)
    src = {}
    for o in bpy.data.objects:
        if not o.data.uv_layers:
            o.data.uv_layers.new()
        src[o.name] = remap_mats(o)
    # windows come as inside+outside copies: keep the outside, rig_export adds its own inner glass
    w = bpy.data.objects["windows"]
    comp, boxes = loose_parts(w.data)
    centre = Vector((0, 0.3, Z(0.9)))
    score = {}
    for p in w.data.polygons:
        score[comp[p.index]] = score.get(comp[p.index], 0.0) + p.normal.dot(p.center - centre)
    bm = bmesh.new()
    bm.from_mesh(w.data)
    bm.faces.ensure_lookup_table()
    drop = [f for f in bm.faces if score[comp[f.index]] < 0]
    src["windows"] = [m for f, m in zip(bm.faces, src["windows"]) if score[comp[f.index]] >= 0]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bm.to_mesh(w.data)
    bm.free()

    # panel insides before the split (body panels, rear doors, bonnet), cargo floor over the underbody; the box
    # sides' pressings are rebuilt first, so their insides follow
    body = bpy.data.objects["Bady"]
    log("box front edge rows evened:", even_box_front(body))
    src["Bady"] = PRS.rebuild(body, src["Bady"], log)
    comp, boxes = loose_parts(body.data)

    def body_inner(f):
        lo, hi = boxes[comp[f.index]]
        c = (lo + hi) / 2
        if lo.y < -1.9 + 1e-3:  # load box: painted inside, the hardboard lining is added by interior.py
            return "shut"
        if hi.z > Z(1.5):  # cab roof
            return "headliner"
        return "shut"

    def body_pred(f):
        lo, hi = boxes[comp[f.index]]
        c = (lo + hi) / 2
        return (lo.y < -1.9 or hi.z > Z(1.5) or in_front_door(lo, hi) or (lo.y > 0.9 and c.z > Z(0.75))) and \
            f.normal.z > -0.8
    if not os.environ.get("NO_INNER"):
        inner_copy(body, body_pred, 0.008, body_inner)
    src["Bady"] += ["red"] * (len(body.data.polygons) - len(src["Bady"]))
    rear = bpy.data.objects["arka003"]
    n0 = len(rear.data.polygons)
    inner_copy(rear, lambda f: True, 0.008, lambda f: "shut")
    src["arka003"] += ["red"] * (len(rear.data.polygons) - n0)
    alt = bpy.data.objects["alt"]
    n0 = len(alt.data.polygons)
    inner_copy(alt, lambda f: f.normal.z < -0.7 and f.calc_center_median().z < Z(0.5), 0.012,
               lambda f: "ply" if f.calc_center_median().y < D.DOOR_R else "rubber")
    src["alt"] += ["Plastic"] * (len(alt.data.polygons) - n0)

    bisect_lamps(src)
    parts = split_into_bones(list(bpy.data.objects), src)
    log("bones:", sorted(parts))
    # the bought rear bumper sits 6.8 mm toward the driver's side (front bumper, bonnet: centred; box: +1.5 mm): its
    # left side stood 9 mm proud of the body, its right 5 mm in. Before anything is fitted to it
    assert parts["bumper_r"].matrix_world == Matrix.Identity(4)
    parts["bumper_r"].data.transform(Matrix.Translation((0.0083, 0, 0)))
    # the front doors' inner trim tops out level with the window frame's paint (h 1.493): grey/white flicker on top
    for n in ("door_dside_f", "door_pside_f"):
        me = parts[n].data
        trim = {i for i, m in enumerate(me.materials) if m.name.split(".")[0] == "interior"}
        top = {v for p in me.polygons if p.material_index in trim and p.normal.z > 0.9 and p.center.z > Z(1.48) for v in p.vertices}
        log(n, "inner trim top verts lowered:", len(top))
        for v in top:
            me.vertices[v].co.z -= 0.001

    # branding
    bvh_rear = BVHTree.FromObject(parts["door_dside_r"], bpy.context.evaluated_depsgraph_get())
    bvh_rr = BVHTree.FromObject(parts["door_pside_r"], bpy.context.evaluated_depsgraph_get())
    backing = G.rbox("grille_back", 0, 2.062, Z(0.725), 0.84, 0.01, 0.13, "gloss")  # no seeing into the bay
    # the original GTA V BF roundel (surfer.ytd sheet) on a chrome ring. The grille leans back: sit on the dropped
    # VW roundel's back plane (measured: 19.5 deg tilt, r 0.053)
    front = INT.to_world(INT.roundel(0.050), Matrix.Translation((0.0, 2.1222, 0.1802)) @
                         Matrix.Rotation(math.radians(19.5), 4, "X") @ Matrix.Rotation(math.pi, 4, "Z"))
    gbvh = G.bvh_of([parts[n] for n in ("chassis", "bonnet", "bumper_f", "headlight_l", "headlight_r")])
    grille, plinth, fill = BFD.grille(gbvh)
    import mods as MODS
    # the grille mods hide misc_b (the whole stock grille + roundel) and bring their own
    MODS.PRE["grille"] = [G.copy_obj(o) for o in grille] + fill
    MODS.PRE["mesh_grille"] = BFD.mesh_grille(gbvh)
    log("grille surround faces blackened:", BFD.blacken_surround(parts["chassis"], gbvh))
    INT.attach(parts, "chassis", [backing])
    parts["misc_b"] = plinth
    plinth.name = "misc_b"
    INT.attach(parts, "misc_b", grille + front)
    INT.attach(parts, "chassis", BFD.fuel_flap(G.bvh_of([parts["chassis"]])))
    INT.attach(parts, "bonnet", BFD.washer_jets(parts["bonnet"]))
    INT.attach(parts, "chassis", BFD.door_seals(parts))
    for n, objs in BFD.glass_channels(parts).items():
        INT.attach(parts, n, objs)
    INT.attach(parts, "chassis", [BFD.cab_box_seam(G.bvh_of([parts["chassis"]]))])
    jamb, jamb_doors = BFD.door_jambs(parts)
    INT.attach(parts, "chassis", jamb + BFD.lamp_pillar_fill())
    for n, objs in jamb_doors.items():
        INT.attach(parts, n, objs)
    log("shut-gap faces:", BFD.shut_gaps(parts))
    hinge, hinge_doors = BFD.rear_hinges(parts)
    INT.attach(parts, "chassis", hinge, lod=1)
    for n, objs in hinge_doors.items():
        INT.attach(parts, n, objs, lod=1)
    INT.attach(parts, "bumper_f", BFD.intakes(G.bvh_of([parts["bumper_f"], parts["chassis"]])))
    INT.attach(parts, "chassis", [BFD.lamp_dividers([parts[n] for n in parts if n.startswith(
        ("taillight", "indicator_lr", "indicator_rr", "reversinglight", "brakelight"))], REAR_BANDS)])
    for n in ("headlight_l", "headlight_r"):
        log(n, "bought reflector faces dropped:", BFD.strip_headlamp(parts[n]))
        sx = 1 if sum(v.co.x for v in parts[n].data.vertices) > 0 else -1
        INT.attach(parts, n, BFD.headlamp(G.bvh_of([parts[n]]), sx))
    zb = Z(0.935)
    x = -0.025
    rear = INT.to_world(INT.roundel(0.042), Matrix.Translation((x, surface_y(bvh_rear, x, zb, True), zb)))
    x = -0.40  # BUERGERFAHRZEUG left of the roundel, as on GTA's BF vans
    word = INT.badge_word("buerger", 0.30, cols=24)
    word.data.transform(Matrix.Translation((x, 0, zb)))
    for v in word.data.vertices:  # bend onto the door's bulge (a flat strip sank into it on the right)
        v.co.y = surface_y(bvh_rear, v.co.x, v.co.z, True) - 0.0025
    # plate lamps: two lenses in the underside of the plate recess's top lip (measured h 0.848-0.852)
    lamps = [INT.box(n, (x, -2.134, Z(h)), s, m, bevel=0.002) for x in (-0.40, -0.02)
             for n, h, s, m in (("platelamp_bezel", 0.8495, (0.085, 0.030, 0.005), "rubber"),
                                ("platelamp_lens", 0.8475, (0.068, 0.020, 0.005), "lights"))]  # lit with the tails
    INT.attach(parts, "door_dside_r", rear + [word] + lamps)
    INT.attach(parts, "door_dside_r", BFD.rear_wiper(parts["door_dside_r"], parts["window_lr"]), lod=1)
    x = 0.525
    parts["door_pside_r"] = G.join([parts["door_pside_r"], lettering("Kaddi", x, surface_y(bvh_rr, x, zb, True), zb, 0.05, True)],
                                   "door_pside_r")
    INT.attach(parts, "chassis", aerial(parts["chassis"]))
    # GTA-size plates (probed: the front bumper face is flat at y 2.207 for h 0.50..0.59 over a slot below; the rear
    # recess back is flat at y -2.112 for h 0.64..0.84 and wider than 0.6 m)
    pf, pr = (0.0, 2.214, Z(0.526)), (-0.207, -2.118, Z(0.740))  # plate face centres
    plate_f = BFD.plate(parts["plate_f"], pf, 1, holder=True)
    bpy.data.objects.remove(parts.pop("plate_f"))  # BFD.plate emptied it: the bought plate strip is gone
    # the holder on misc_k (a child of bumper_f, like misc_e) so Front Plate Delete can take it off with the plate;
    # the vanity plates hide only misc_e and sit on the holder
    parts["misc_k"] = G.join(plate_f[1:], "misc_k")
    parts["misc_k"]["bone_matrix"] = [v for row in Matrix.Translation(pf) for v in row]
    parts["misc_k"]["bone_parent"] = "bumper_f"
    # bones for GTA's generic Benny's plate mods (rig_export): the front plate on misc_e under the bumper (vanity
    # plates vplate_smod* hide it and sit on its face); misc_n on the rear plate's face for the plate surrounds
    # (plate_smod*), on the barn door that carries the plate
    parts["misc_e"] = G.join(plate_f[:1], "misc_e")
    parts["misc_e"]["bone_matrix"] = [v for row in Matrix.Translation(pf) for v in row]
    parts["misc_e"]["bone_parent"] = "bumper_f"
    bpy.context.scene["bone_sockets"] = json.dumps(
        {"misc_n": {"parent": "door_dside_r", "m": [v for row in Matrix.Translation(pr) for v in row]}})
    INT.attach(parts, "plate_r", BFD.plate(parts["plate_r"], pr, -1))
    INT.attach(parts, "steeringwheel", [BFD.steering_wheel(parts)])  # before INT.build: its badge goes on the pad
    INT.build(parts)
    parts.update(MODS.cargo_extras(G.bvh_of([parts["chassis"]])))  # extra_2-4: random cargo on NPC spawns
    parts.update(MODS.beacon_extra(G.bvh_of([parts["chassis"]])))  # extra_5 + siren bones: amber beacons
    knob = G.join(INT.KNOB, "misc_m")  # the stock gear knob on its own bone, hidden by the mod-shop knobs
    knob["bone_matrix"] = [v for row in INT.KNOB_FRAME[0] for v in row]
    parts["misc_m"] = knob
    tmat = G.mat("vanilla_tyre", (1.0, 1.0, 1.0), rough=0.6,
                 image=bpy.data.images.load(os.path.join(GTA, "vehicle_generic_tyrewallblack.png")))
    # the 13" space-saver under the floor wears Rockstar's tyre too (base-yft HIGH tyre, 350 tris: it's seen from below)
    spare = RT.fit(GTA, "speedo", 0.29, 0.195, 0.14, "spare_tyre_r")["HIGH"]
    spare.materials.append(tmat)
    for uv in list(spare.uv_layers)[1:]:
        spare.uv_layers.remove(uv)
    for a in list(spare.color_attributes):
        spare.color_attributes.remove(a)
    UB.build(parts, spare)
    EB.build(parts)

    log("planar cleanup saved tris:", sum(planar_cleanup(o) for o in parts.values()))
    log("bonnet lip hem faces:", close_bonnet_lip(parts["bonnet"]))
    log("false sharp edges cleared:", sum(clear_false_sharp(o) for o in parts.values()))
    log("lamp lenses thinned:", sum(thin_lamp(o) for k, o in parts.items()
                                     if k.startswith(("headlight", "taillight", "indicator", "brakelight", "reversinglight"))))
    MODS.cut_sunroof(parts)  # before shading: the opening's edge loops are plain smooth edges
    for o in parts.values():
        lamp_uvs(o)
        # the file's custom normals don't follow the faces orient_outward flipped: rebuild shading from geometry
        G.select_only([o])
        if o.data.has_custom_normals:
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(60))
        G.curve_normals(o)

    # wheel: mesh in wheel space (centre at the origin, face toward -x); preview copies on the other corners
    wl = parts["wheel_lf"]
    lo = Vector([min(v.co[i] for v in wl.data.vertices) for i in range(3)])
    hi = Vector([max(v.co[i] for v in wl.data.vertices) for i in range(3)])
    c = (lo + hi) / 2
    log("wheel centre", tuple(round(v, 3) for v in c), "radius", round((hi.z - lo.z) / 2, 3), "width", round(hi.x - lo.x, 3))
    # the bought full wheel trim goes: a BF steel wheel takes its place (rim, disc, nuts, cap)
    hub = G.mat_index(wl.data, "hubcap")
    bm = bmesh.new()
    bm.from_mesh(wl.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == hub], context="FACES")
    bm.to_mesh(wl.data)
    bm.free()
    # the drum brake behind the disc comes with it: through the vents you saw the arms and daylight
    ring = BS.build(mats={"paint": G.MATS["hubcap"], "steel": G.MATS["steel"], "cap": G.MATS["gloss"],
                          "rubber": G.MATS["rubber"], "drum": G.MATS["exhaust"], "alu": G.MATS["alu"]})
    ring.data.transform(Matrix.Translation(c))
    wl = G.join([wl, ring], "wheel_lf")
    wl.data.transform(Matrix.Translation(-c))
    # the fitted tyre is Rockstar's (rockstar_tyre: vanilla speedo's, every LOD, on the vehshare tyre textures); the
    # bought tyre goes, the rim stays ours. The rim's UVs are rig_export's (swatches): drop them so the joined mesh's
    # first UV layer is the tyre's
    rub = {i for i, m in enumerate(wl.data.materials) if m and m.name.split(".")[0] == "rubber"}
    bm = bmesh.new()
    bm.from_mesh(wl.data)
    old = [f for f in bm.faces if f.material_index in rub and Vector((0, *f.calc_center_median().yz)).length > 0.19]
    log("tyre: bought", sum(len(f.verts) - 2 for f in old), "tris -> Rockstar's")
    bmesh.ops.delete(bm, geom=old, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(wl.data)
    bm.free()
    for uv in list(wl.data.uv_layers):
        wl.data.uv_layers.remove(uv)
    tyres = RT.fit(GTA, "speedo", D.WHEEL_R, D.BEAD_R, D.WHEEL_W)
    for me in tyres.values():
        me.materials.append(tmat)
        me.use_fake_user = True  # rig_export takes the LOD tyres from the blend
    t = bpy.data.objects.new("tyre_lf", tyres["VERYHIGH"].copy())
    bpy.context.scene.collection.objects.link(t)
    wl = G.join([wl, t], "wheel_lf")
    uv0 = wl.data.uv_layers["UVMap 0"]
    wl.data.uv_layers.active, uv0.active_render = uv0, True  # the rim had none: the join left no active layer
    parts["wheel_lf"] = wl
    wl.location = (-D.TRACK_HALF, D.FRONT_AXLE, D.WHEEL_Z)
    for n, x, y in (("wheel_rf", 1, D.FRONT_AXLE), ("wheel_lr", -1, D.REAR_AXLE), ("wheel_rr", 1, D.REAR_AXLE)):
        o = bpy.data.objects.new(n, wl.data)
        bpy.context.scene.collection.objects.link(o)
        o.location = (x * D.TRACK_HALF, y, D.WHEEL_Z)
        o.scale.x = -x

    # mod-shop parts (docs/mods.md): separate objects, exported as their own .yft by rig_export
    for o in MODS.build(parts):
        G.select_only([o])
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))
    MODS.split_box_windows(parts)  # after the mods: Glazed Box Sides sits on the floors it replaces
    MODS.split_sunroof(parts)  # after the mods: Pop-Up Sunroof moves the dome lamp it replaces
    MODS.split_seats(parts)  # Bucket Seats hides the stock seats (misc_l)

    # after everything is joined into the chassis (the box's back wall arrives late)
    log("grille box faces turned inside:", island_inside(parts["chassis"], (0.0, 1.954, -0.12)))
    # last: faces each part hides from every viewpoint (yft memory is mostly vertices); BF_FAST=1 skips it (~110 s)
    # in the fast geometry loop
    if not os.environ.get("BF_FAST"):
        HID.strip([o for o in bpy.data.objects if not o.name.startswith("mod_") and not o.name.endswith(".col")
                   and not o.hide_render], log)

    # fewer, larger faces where a surface is flat (G.planar_dissolve: no vertex moves, normals kept). Gloss paint and
    # chrome only where truly flat (reflections show any normal change); lamp lenses keep their planar atlas UVs
    # (UV delimit). Not: glass windows (shatter data), badges / dials / plates (own UV layouts), wheels (Rockstar's tyre)
    gloss, lens = {"paint", "shut", "chrome", "gloss"}, {"lights", "lens", "glass"}
    keep = {"bfbadge", "dialrt", "plate", "smoke"} | gloss | lens
    pd = [0, 0]
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or o.name.startswith(("mod_", "wheel_", "preview", "window", "windscreen")):
            continue
        names = {m.name.split(".")[0] for m in o.data.materials if m}
        t = G.planar_dissolve(o.data, [(names - keep, 2.0, set()), (names & gloss, 0.5, set()), (names & lens, 1.0, {"UV"})])
        pd = [pd[0] + t[0], pd[1] + t[1]]
    log("planar dissolve: %d -> %d tris" % tuple(pd))
    # matte surfaces (trim, rubber, interior, underbody...) collapse-decimated to MATTE_RATIO of their tris; gloss
    # paint, glass, lamps (thin_lamp did them), badges, plates, the engine (its own model) and the steering wheel (a
    # first-person close-up) keep every vertex, and so does every material border (G.matte_decimate)
    pin = gloss | lens | {"bfbadge", "dialrt", "plate", "smoke", "badge", "vanilla_tyre"} | {n for m in bpy.data.materials
                                                                            for n in [m.name.split(".")[0]]
                                                                            if n.startswith("e") and n != "exhaust"}
    md = [0, 0]
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or o.name.startswith(("mod_", "wheel_", "preview", "window", "windscreen",
                                                                    "steeringwheel")):
            continue
        t = G.matte_decimate(o, MATTE_RATIO, pin)
        md = [md[0] + t[0], md[1] + t[1]]
    log("matte decimate: %d -> %d tris" % tuple(md))

    tot = 0
    for o in sorted(bpy.data.objects, key=lambda o: o.name):
        t = sum(len(p.vertices) - 2 for p in o.data.polygons)
        if o.name not in ("wheel_rf", "wheel_lr", "wheel_rr") and not o.name.startswith("mod_"):
            tot += t
        log(f"{o.name:18s} {t:7d}", [m.name for m in o.data.materials])
    log("total tris", tot)
    bpy.ops.wm.save_as_mainfile(filepath=OUT)


main()
