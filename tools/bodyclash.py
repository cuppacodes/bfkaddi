"""Mods / vehicle extras vs the body: where they intersect the chassis or the wheels.

  blender -b <model.blend> --python tools/bodyclash.py
  BODY_CLASH=mod_halfcage,extra_3 blender -b <model.blend> --python tools/bodyclash.py

Default: every mod_* object and extra_1-4. Intersecting triangle pairs are clustered on a 10 cm grid; each cluster
prints its pair count, the mod triangles' box (h = height above the tyre contact patch), the mod's materials and the
body material hit. Pairs whose mod triangle lies flat on the load floor (h 0.430) are skipped; bevelled corners
touching the floor still show as small clusters.
"""
import os
from collections import defaultdict

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

GROUND, FLOOR_H = -0.55, 0.43


def tree(names):
    tris, mats = [], []
    for n in names:
        ob = bpy.data.objects[n]
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.transform(ob.matrix_world)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        for f in bm.faces:
            tris.append([v.co.copy() for v in f.verts])
            m = ob.material_slots[f.material_index].material if ob.material_slots else None
            mats.append("%s/%s" % (n, m.name if m else "-"))
        bm.free()
    vs = [p for t in tris for p in t]
    return BVHTree.FromPolygons(vs, [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(tris))]), tris, mats


body = tree([n for n in ("chassis", "wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr") if n in bpy.data.objects])
names = os.environ.get("BODY_CLASH", "").split(",") if os.environ.get("BODY_CLASH") else \
    sorted(o.name for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("mod_") or o.name in
                                                                    ("extra_1", "extra_2", "extra_3", "extra_4")))
for name in names:
    t = tree([name])
    cl = defaultdict(list)
    for a, b in t[0].overlap(body[0]):
        if all(abs(p.z - GROUND - FLOOR_H) < 0.0015 for p in t[1][a]):
            continue
        c = sum(t[1][a], Vector()) / 3
        cl[(round(c.x, 1), round(c.y, 1), round(c.z - GROUND, 1))].append((a, b))
    print("BODY %s: %d clusters" % (name, len(cl)))
    for _k, prs in sorted(cl.items()):
        pts = [p for a, _b in prs for p in t[1][a]]
        print("   %3d  x %6.3f..%6.3f y %6.3f..%6.3f h %5.3f..%5.3f  %s | %s"
              % (len(prs), min(p.x for p in pts), max(p.x for p in pts), min(p.y for p in pts), max(p.y for p in pts),
                 min(p.z for p in pts) - GROUND, max(p.z for p in pts) - GROUND,
                 sorted({t[2][a].split("/")[1] for a, _b in prs}), sorted({body[2][b] for _a, b in prs})[:3]))
