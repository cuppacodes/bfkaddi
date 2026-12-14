"""See-through audit from inside: GTA culls back faces, so a back face (or nothing at all) seen from the cab or the
load area is a hole in game. Casts rays in all directions from seat and load-area points and clusters the first hits
that are back faces (n . d > 0) or misses, by 5 cm cell, biggest first. ESCAPE counts the back-face hits whose ray
then gets outside without meeting a front face: real holes (the rest show whatever is drawn behind them).

blender -b build/bfkaddi_model.blend --python tools/leaks.py -- [rays per point, default 20000] [out]

"out" looks from a ring of 64 points 5 m round the van (one ring below it) instead, at random targets in its bounding box (flipped
exterior parts, see-through lamps).

Mods, collisions and render-hidden objects are skipped (PREVIEW_HIDE prefixes too); PREVIEW_MODS=id,id|all shows
mods as in render_preview.py, PREVIEW_OPEN=bonnet:75,door_pside_f:70 opens parts first (poses.py; model blend), PREVIEW_LOD=MEDIUM|LOW|VERYLOW (on build/bfkaddi_rigged.blend) a lower LOD. Rays leave through the glass as
hits on it (back-facing glass is not counted), so a miss is a real gap in the shell.
"""
import bpy, math, os, sys
from collections import defaultdict
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if os.environ.get("PREVIEW_OPEN"):  # swing doors / bonnet open first, as render_preview.py does
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender"))
    import poses
    poses.open_parts()
N = int(argv[0]) if argv else 20000
OUT = "out" in argv[1:]
HIDE = tuple(w for w in os.environ.get("PREVIEW_HIDE", "").split(",") if w)
POINTS = {"driver_eye": (-0.36, 0.10, 0.62), "pass_eye": (0.36, 0.10, 0.62), "load_front": (0.0, -0.7, 0.55),
          "load_mid": (0.0, -1.3, 0.75), "load_rear_l": (-0.40, -1.85, 0.35), "load_rear_r": (0.40, -1.85, 0.35)}

MODS = set(filter(None, os.environ.get("PREVIEW_MODS", "").split(",")))  # ids as in render_preview / mods.py
if os.environ.get("PREVIEW_LOD"):  # rigged blend: audit a lower LOD's meshes (rig_export rebuilds their normals)
    from bl_ext.user_default.sollumz.sollumz_properties import LODLevel
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob.sz_lods.get_lod(LODLevel.HIGH).mesh is not None:
            me = ob.sz_lods.get_lod(getattr(LODLevel, os.environ["PREVIEW_LOD"])).mesh
            if me is None:
                ob.hide_render = True
            else:
                ob.data = me


def shown_mod(ob):
    return ob.name.startswith("mod_") and ("all" in MODS or ob.name[4:].split(".")[0] in MODS)


for ob in bpy.data.objects:  # ray_cast sees viewport-visible objects: match what the game draws
    if ob.type != "MESH":
        continue
    if shown_mod(ob):
        ob.hide_viewport = ob.hide_render = False
    elif ob.hide_render or ob.name.endswith(".col") or ob.name.startswith("mod_") or (HIDE and ob.name.startswith(HIDE)):
        ob.hide_viewport = True
dg = bpy.context.evaluated_depsgraph_get()
dg.update()
_bvh = {}


def world_bvh(ob):
    """world-space BVH of the drawn mesh, to look for faces coincident with a hit (ray_cast returns either one)."""
    if ob.name not in _bvh:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        _bvh[ob.name] = BVHTree.FromPolygons([ev.matrix_world @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
        ev.to_mesh_clear()
    return _bvh[ob.name]


golden = math.pi * (3 - math.sqrt(5))
dirs = []
for i in range(N):
    z = 1 - 2 * (i + 0.5) / N
    r = math.sqrt(1 - z * z)
    dirs.append(Vector((r * math.cos(golden * i), r * math.sin(golden * i), z)))
if OUT:
    import random
    random.seed(1)
    POINTS = {"ring%02d_%.1f" % (k, h): (5 * math.cos(k * math.pi / 8), 5 * math.sin(k * math.pi / 8), h)
              for k in range(16) for h in (-1.5, -0.3, 1.0, 3.0)}  # -1.5: from under it (rolled over)
    tgt = [Vector((random.uniform(-0.9, 0.9), random.uniform(-2.2, 2.2), random.uniform(-0.45, 1.4))) for _ in range(N)]

cells = defaultdict(lambda: [0, set(), None, 0])


def escapes(loc, d):
    """past a back face, culled in game: does the ray reach outside (a miss) before any front face? A back face
    with something drawn behind it (a seal, another panel) only shows that; one with nothing behind is a hole."""
    p = loc + d * 1e-4
    for _ in range(24):
        ok, loc, n, i, ob, _ = bpy.context.scene.ray_cast(dg, p, d)
        if not ok:
            return True
        if n.dot(d) < 0:
            return False
        p = loc + d * 1e-4
    return False
for pname, p in POINTS.items():
    o = Vector(p)
    miss = back = esc = 0
    for d in ([(t - o).normalized() for t in tgt] if OUT else dirs):
        ok, loc, n, i, ob, _ = bpy.context.scene.ray_cast(dg, o, d)
        if not ok:
            miss += not OUT  # from outside, missing the van is normal
            continue
        if n.dot(d) <= 0:
            continue
        if any(nn.dot(d) < 0 for _, nn, _, _ in world_bvh(ob).find_nearest_range(loc, 2e-4)):
            continue  # a coincident front face (an LOD's flipped inside pair): culling draws that one
        mat = ob.material_slots[ob.data.polygons[i].material_index].name if ob.material_slots else "-"
        if "glass" in mat:  # glass is its own pass (vehglass, tint): not a shell hole
            continue
        back += 1
        key = tuple(round(c / 0.05) for c in loc)
        c = cells[key]
        c[0] += 1
        c[1].add(pname)
        c[2] = c[2] or "%s/%s face %d n(%.2f,%.2f,%.2f)" % (ob.name, mat, i, n.x, n.y, n.z)
        if not OUT and escapes(loc, d):
            esc += 1
            c[3] += 1
    if back or miss:
        print("LEAK point %-12s misses %d back faces %d (escape %d) of %d" % (pname, miss, back, esc, N))
for key, (cnt, pts, what, e) in sorted(cells.items(), key=lambda kv: -kv[1][0])[:40]:
    print("LEAK %4d at (%.2f, %.2f, %.2f) %s from %s%s" % (cnt, *(k * 0.05 for k in key), what, ",".join(sorted(pts)),
                                                           " ESCAPE %d" % e if e else ""))
