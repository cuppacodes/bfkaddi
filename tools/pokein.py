"""Poke-in audit: mod geometry reaching into the cab / load-area air (the counterpart of pokeout.py).

  blender -b <model.blend> --python tools/pokein.py
  POKEIN_SKIP=plylining,racking,subbox,halfcage,gaugepod (default: the mods that belong inside)

For every vertex of every mod_* object, casts a ray to an interior point (0, y clamped to -1.85..0.55, h 1.2); if no
body face (every non-mod, non-extra object, glass included) stops it, the vertex is in the van's air and shows from
inside. Prints a line per offending mod and its six biggest 10 cm cells. A few vertices at the arch lips or rear
bumper corners are seen through the hump/wall and door-shut seams (accepted leak baseline); a pad or base on the roof
means it cut through the 9 mm roof skin (see mods.conform).
"""
import os
from collections import defaultdict

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

GROUND = -0.55
skip = set(os.environ.get("POKEIN_SKIP", "plylining,racking,subbox,halfcage,gaugepod").split(","))
bm = bmesh.new()
for ob in bpy.data.objects:
    if ob.type != "MESH" or ob.name.startswith(("mod_", "extra_")) or ob.hide_render:
        continue
    b2 = bmesh.new()
    b2.from_mesh(ob.data)
    b2.transform(ob.matrix_world)
    me = bpy.data.meshes.new("pokein_tmp")
    b2.to_mesh(me)
    b2.free()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
body = BVHTree.FromBMesh(bm)
n = 0
for ob in sorted(bpy.data.objects, key=lambda o: o.name):
    if ob.type != "MESH" or not ob.name.startswith("mod_") or ob.name[4:] in skip:
        continue
    cl = defaultdict(list)
    for v in ob.data.vertices:
        p = ob.matrix_world @ v.co
        d = Vector((0, min(max(p.y, -1.85), 0.55), GROUND + 1.2)) - p
        if d.length < 1e-6:
            continue
        if body.ray_cast(p + d.normalized() * 1e-4, d.normalized(), d.length)[0] is None:
            cl[(round(p.x, 1), round(p.y, 1), round(p.z - GROUND, 1))].append(p)
    if not cl:
        continue
    n += 1
    print("POKEIN %s: %d verts in %d cells" % (ob.name, sum(map(len, cl.values())), len(cl)))
    for _k, ps in sorted(cl.items(), key=lambda kv: -len(kv[1]))[:6]:
        print("    %3d  x %6.3f..%6.3f y %6.3f..%6.3f h %5.3f..%5.3f"
              % (len(ps), min(p.x for p in ps), max(p.x for p in ps), min(p.y for p in ps), max(p.y for p in ps),
                 min(p.z for p in ps) - GROUND, max(p.z for p in ps) - GROUND))
print("POKEIN mods flagged: %d" % n)
