"""Left/right symmetry audit of the exterior: loose parts (>= 12 tris) with no mirrored twin within 2 cm and 15% tris.
The bought model was built from a RHD car (the key barrel was on the right door only). Cab, load box, bay and
underbody are skipped (asymmetric by design). Expected leftovers: 60/40 rear doors, badges/lettering, plate, fuel
flap (right), aerial, one tow eye, rear-fog bulb holder.

blender -b build/bfkaddi_model.blend --python tools/symaudit.py | grep "^SA"
"""
import bpy, bmesh, collections
from mathutils import Vector
def parts_of(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    names = [m.name.split(".")[0] if m else "?" for m in o.data.materials]
    seen = set(); out = []
    for f in bm.faces:
        if f in seen: continue
        st = [f]; comp = []; seen.add(f)
        while st:
            g = st.pop(); comp.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen: seen.add(h); st.append(h)
        vs = [v.co for g in comp for v in g.verts]
        lo = Vector([min(v[i] for v in vs) for i in range(3)]); hi = Vector([max(v[i] for v in vs) for i in range(3)])
        mat = collections.Counter(names[g.material_index] for g in comp).most_common(1)[0][0]
        out.append((sum(len(g.verts) - 2 for g in comp), (lo + hi) / 2, hi - lo, mat, o.name))
    bm.free(); return out
skip = ("wheel", "mod_", "preview", "extra_", "misc_", "steering", "seat", "dials")
allp = []
for o in bpy.data.objects:
    if o.type == "MESH" and not o.name.startswith(skip) and not o.hide_render:
        allp += parts_of(o)
print("SA parts", len(allp))
for t, c, s, m, on in allp:
    if abs(c.x) < 0.05 or t < 12: continue
    inner = (abs(c.x) < 0.72 and -2.0 < c.y < 1.15 and -0.25 < c.z < 0.95)  # cab + load box inside
    bay = (c.y > 1.1 and abs(c.x) < 0.66 and c.z < 0.42)
    if inner or bay or c.z < -0.2: continue
    mc = Vector((-c.x, c.y, c.z))
    ok = any((c2 - mc).length < 0.02 and abs(t2 - t) <= max(4, 0.15 * t) for t2, c2, s2, m2, on2 in allp)
    if not ok:
        print("SA unmatched %5d %-8s %-14s at (%.2f, %.2f, %.2f) size (%.2f, %.2f, %.2f)" % (t, m, on, *c, *s))
