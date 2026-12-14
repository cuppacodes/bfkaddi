"""Z-fight audit: two same-facing faces of different parts (or different materials of one part) lying in one plane
flicker in game, though Blender's renders hide it. Samples points on every render-visible face and looks for another
face within TOL of the point, parallel to it (within 0.8 deg: crossing faces only meet along a line), that the
point projects inside, and keeps the points seen from 2 m out along their normal (through glass): inside a lamp or
a door shut they never show. Clustered by 5 cm cell.

  blender -b <model.blend> --python tools/zfight.py -- [tol_mm]    (ZF_DUMP=1 prints every pair)

Collisions and hidden objects are skipped, like pick.py; mods (mod_*) too unless ZF_MODS=1, which checks each mod
against the van (not against other mods: clash.py). Prints ZFIGHT lines, biggest first.
"""
import bpy, os, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TOL = (float(argv[0]) if argv else 0.05) / 1000  # GTA's reversed-Z float depth separates 0.1 mm at 1 km: only ~0 flickers


MODS = bool(os.environ.get("ZF_MODS"))
dg = bpy.context.evaluated_depsgraph_get()
verts, polys, owner = [], [], []  # owner[i] = (object name, material name, global vertex ids)


def add(ob):
    """append ob's faces; returns their index range"""
    me = ob.evaluated_get(dg).to_mesh()
    mw, base, first = ob.matrix_world, len(verts), len(polys)
    verts.extend(mw @ v.co for v in me.vertices)
    for p in me.polygons:
        m = me.materials[p.material_index].name.split(".")[0] if me.materials else "-"
        polys.append([base + i for i in p.vertices])
        owner.append((ob.name, m, frozenset(base + i for i in p.vertices)))
    ob.evaluated_get(dg).to_mesh_clear()
    return range(first, len(polys))


def hidden_by_mods():
    """mod id -> stock parts it turns off (mods.CATALOGUE "off"; linked rows share their parent's). The front plate
    parts go with bumper_f: rig_export merges plate_f into it and misc_e is its child (in-game check pending)"""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blender"))
    import mods as MODS_PY
    out = {}
    for row in MODS_PY.CATALOGUE:
        ex = row[6] if len(row) > 6 else {}
        off = set(ex.get("off", ()))
        off |= {"plate_f", "misc_e", "misc_k"} if "bumper_f" in off else set()
        for m in [row[0]] + list(ex.get("links", ())):
            out.setdefault("mod_" + m, set()).update(off)
    return out


HIDES = hidden_by_mods() if MODS else {}
meshes = [ob for ob in bpy.data.objects if ob.type == "MESH" and not ob.name.endswith(".col") and not ob.name.startswith("preview")]
mods = [ob for ob in meshes if ob.name.startswith("mod_")] if MODS else []
data = set()
for ob in meshes:
    if ob.name.startswith("mod_") or ob.hide_render or not ob.visible_get() or ob.data.name in data and ob.name.startswith("wheel_"):
        continue  # the wheel copies share wheel_lf's mesh
    data.add(ob.data.name)
    add(ob)
VAN = (len(verts), len(polys))
print("[zfight] faces", len(polys), "tol mm", TOL * 1000, "mods", len(mods), flush=True)


def face_area(i):
    pts = [verts[j] for j in polys[i]]
    return sum(((pts[j] - pts[0]).cross(pts[j + 1] - pts[0])).length / 2 for j in range(1, len(pts) - 1))


def normal(i):
    a, b, c = (verts[j] for j in polys[i][:3])
    return (b - a).cross(c - a)


DUMP = os.environ.get("ZF_DUMP")  # print every pair (global face ids)
CLEAR = ("glass", "lens")  # seen through


def seen(p, n):
    """p visible from 2 m out along its normal, looking through glass (else it's inside a part or behind trim)."""
    o = p + n * 2.0
    for _ in range(16):
        q, _n, k, d = bvh.ray_cast(o, -n, 2.5)
        if q is None:
            return False
        if (q - p).length < 0.002:
            return True
        if not any(w in owner[k][1] for w in CLEAR):
            return False
        o = q - n * 1e-4
    return False


hits = {}


def scan(ids):
    for i in ids:
        poly = polys[i]
        n = normal(i)
        if n.length < 1e-12:
            continue
        n.normalize()
        pts = [verts[j] for j in poly]
        c = sum(pts, Vector()) / len(pts)
        for p in [c] + [c.lerp(v, 0.6) for v in pts]:
            for q, nq, k, d in bvh.find_nearest_range(p, TOL):
                if k == i or owner[k][:2] == owner[i][:2] or owner[k][2] & owner[i][2]:
                    continue  # itself, the same part + material (coplanar neighbours), or touching at a vertex
                if owner[k][0] in HIDES.get(owner[i][0], ()):
                    continue  # a stock part this mod turns off
                if nq.dot(n) < 0.9999:
                    continue  # back to back (one side is culled) or crossing (they only meet along a line)
                off = (p - q).dot(n)
                if ((p - q) - n * off).length > TOL * 0.5:
                    continue  # nearest point is on the other face's edge: the point projects outside it
                if not seen(p, n):
                    continue
                a, b = sorted((owner[i][:2], owner[k][:2]))
                cell = tuple(round(v / 0.05) for v in (c.x, c.y, c.z + 0.55))
                key = (a, b, cell)
                cnt, area = hits.get(key, (0, 0.0))
                hits[key] = (cnt + 1, area + min(face_area(i), face_area(k)))
                if DUMP:
                    print("PAIR %s/%s f%d x %s/%s f%d at (%.3f, %.3f, h %.3f) n (%.2f, %.2f, %.2f) off %.2f mm areas %.1f %.1f cm2" % (
                        owner[i][0], owner[i][1], i, owner[k][0], owner[k][1], k, c.x, c.y, c.z + 0.55, n.x, n.y, n.z, off * 1000,
                        face_area(i) * 1e4, face_area(k) * 1e4))
                break
            else:
                continue
            break

if not mods:
    bvh = BVHTree.FromPolygons(verts, polys, epsilon=0.0)
    scan(range(len(polys)))
for ob in mods:  # each mod on the van alone: alternatives for one slot never meet
    del verts[VAN[0]:], polys[VAN[1]:], owner[VAN[1]:]
    ids = add(ob)
    bvh = BVHTree.FromPolygons(verts, polys, epsilon=0.0)
    scan(ids)

# area: the smaller face of each pair, summed (cm2): what can flicker at most
for (a, b, cell), (cnt, area) in sorted(hits.items(), key=lambda kv: -kv[1][1]):
    print("ZFIGHT %s/%s x %s/%s at (%.2f, %.2f, h %.2f) faces %d cm2 %.2f" % (a + b + tuple(v * 0.05 for v in cell) + (cnt, area * 1e4)))
print("[zfight] cells", len(hits), "faces", sum(c for c, _ in hits.values()), flush=True)
