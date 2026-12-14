"""Mod clash audit: pairs of mods that can be fitted together (different mod-shop slots) whose geometry intersects.

  blender -b <model.blend> --python tools/clash.py

Slots come from blender/mods.py CATALOGUE; a linked row (slot None) takes its parent's slot. The vehicle extras
(extra_1 partition, extra_2-4 load-area cargo on NPC spawns) count as their own slots: they can be on with any mod.
Prints each clashing pair with the number of intersecting triangle pairs and the box (h = height above the tyre
contact patch) they span.
"""
import os
import sys
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender"))
import mods  # noqa: E402

GROUND = -0.55
slot = {}
for mid, s, *_rest in mods.CATALOGUE:
    extras = next((e for e in _rest if isinstance(e, dict)), {})
    if s:
        slot[mid] = s
        for link in extras.get("links", []):
            slot[link] = s

slot.update({e: e for e in ("extra_1", "extra_2", "extra_3", "extra_4") if e in bpy.data.objects})
trees = {}
for mid in slot:
    ob = bpy.data.objects.get(mid if mid.startswith("extra_") else "mod_" + mid)
    if ob is None or ob.type != "MESH":
        continue
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    trees[mid] = (BVHTree.FromBMesh(bm), [[v.co.copy() for v in f.verts] for f in bm.faces])
    bm.free()

ids = sorted(trees)
n = 0
for i, a in enumerate(ids):
    for b in ids[i + 1:]:
        if slot[a] == slot[b]:
            continue
        pairs = trees[a][0].overlap(trees[b][0])
        if not pairs:
            continue
        n += 1
        pts = [p for fa, fb in pairs for p in trees[a][1][fa] + trees[b][1][fb]]
        lo = Vector([min(p[k] for p in pts) for k in range(3)])
        hi = Vector([max(p[k] for p in pts) for k in range(3)])
        print("CLASH %-12s %-12s %4d tri pairs  x %6.3f..%6.3f y %6.3f..%6.3f h %5.3f..%5.3f"
              % (a, b, len(pairs), lo.x, hi.x, lo.y, hi.y, lo.z - GROUND, hi.z - GROUND))
        if {a, b} == set(os.environ.get("CLASH_PAIR", "").split(",")):  # where each side's clashing tris are
            for name, k in ((a, 0), (b, 1)):
                for f in sorted({p[k] for p in pairs})[:12]:
                    c = sum(trees[name][1][f], Vector()) / 3
                    print("  %-12s tri at (%.3f, %.3f, h %.3f)" % (name, c.x, c.y, c.z - GROUND))
print("CLASH mods %d, clashing pairs %d" % (len(ids), n))
