"""Floating-part audit: loose mesh islands that touch no other island (gap > TOL), i.e. parts hanging in mid-air.

  blender -b <model.blend> --python tools/floating.py -- [tol_m] [min_tris]

Use the BF_FAST blend (no hidden-face strip: stripped faces can leave a buried bracket looking loose). Checks every
render-visible mesh plus the mod_ objects (a mod island may touch the body or its own other islands). Prints the
loose islands, biggest first, with object, material and box (h = height above the tyre contact patch).
"""
import sys
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TOL = float(argv[0]) if argv else 0.008
MIN_TRIS = int(argv[1]) if len(argv) > 1 else 4
GROUND = -0.55
SKIP = ("wheel_", "preview", "spare_tyre")  # wheels touch only the ground

verts, polys, owner, info = [], [], [], []  # owner: island id per poly; info: (object, material, tris) per island
for ob in bpy.data.objects:
    if ob.type != "MESH" or ob.name.endswith(".col") or ob.name.startswith(SKIP):
        continue
    if ob.hide_render and not ob.name.startswith("mod_"):
        continue
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    bm.faces.ensure_lookup_table()
    base = len(verts)
    verts += [v.co.copy() for v in bm.verts]
    seen = {}
    for f in bm.faces:
        if f.index in seen:
            continue
        isl, st = len(info), [f]
        seen[f.index] = isl
        tris, mats = 0, {}
        while st:
            g = st.pop()
            tris += len(g.verts) - 2
            mats[g.material_index] = mats.get(g.material_index, 0) + 1
            for v in g.verts:
                for h in v.link_faces:
                    if h.index not in seen:
                        seen[h.index] = isl
                        st.append(h)
        mi = max(mats, key=mats.get)
        mat = ob.data.materials[mi].name if mi < len(ob.data.materials) and ob.data.materials[mi] else "?"
        info.append((ob.name, mat, tris))
    for f in bm.faces:
        polys.append([base + v.index for v in f.verts])
        owner.append(seen[f.index])
    bm.free()

tree = BVHTree.FromPolygons(verts, polys, epsilon=0.0)
members = {}
for pi, isl in enumerate(owner):
    members.setdefault(isl, []).append(pi)

def samples(pis):
    """vertices, face centres and points every 2 cm along the edges (contact in mid-face shows nowhere else)."""
    pts, edges = [], set()
    for pi in pis:
        vs = polys[pi]
        pts.append(sum((verts[v] for v in vs), Vector()) / len(vs))
        for a, b in zip(vs, vs[1:] + vs[:1]):
            edges.add((min(a, b), max(a, b)))
    pts += [verts[v] for v in {v for pi in pis for v in polys[pi]}]
    for a, b in edges:
        n = int((verts[b] - verts[a]).length / 0.02)
        pts += [verts[a].lerp(verts[b], k / (n + 1)) for k in range(1, n + 1)]
    return pts


def touches(p, isl):
    """another island's face within TOL, or p is just behind one (buried in another solid)."""
    hits = [(d, co, nrm) for co, nrm, fi, d in tree.find_nearest_range(p, INSIDE) if owner[fi] != isl]
    if not hits:
        return False
    d, co, nrm = min(hits, key=lambda t: t[0])
    return d < TOL or (p - co).dot(nrm) < 0


INSIDE = 0.04  # a sample up to 4 cm behind another island's nearest face counts as buried in it
loose = []
for isl, pis in members.items():
    name, mat, tris = info[isl]
    if tris < MIN_TRIS:
        continue
    pts = samples(pis)
    if not any(touches(p, isl) for p in pts):
        vs = [verts[v] for v in {v for pi in pis for v in polys[pi]}]
        lo = Vector([min(v[a] for v in vs) for a in range(3)])
        hi = Vector([max(v[a] for v in vs) for a in range(3)])
        loose.append((tris, name, mat, lo, hi))

loose.sort(key=lambda t: -t[0])
print("FLOAT islands %d, loose %d (tol %.3f m)" % (len(info), len(loose), TOL))
for tris, name, mat, lo, hi in loose:
    print("FLOAT %5d tris %-22s %-12s x %6.3f..%6.3f y %6.3f..%6.3f h %5.3f..%5.3f"
          % (tris, name[:22], mat[:12], lo.x, hi.x, lo.y, hi.y, lo.z - GROUND, hi.z - GROUND))
