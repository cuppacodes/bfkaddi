"""Poke-out audit: interior parts showing through the load box's skin from outside.

  blender -b <model.blend> --python tools/pokeout.py
  (LODs: on build/bfkaddi_rigged.blend after a script that swaps each drawable model's mesh for its LOD mesh)

Casts a grid of rays at the box sides (from +-x) and the roof (from above) over y -0.35..-1.95, h 0.75..1.85, and
reports every first hit that the outside should never show: interior materials (lining, trim, ply...), or `shut` on
the box walls above h 1.0 (only the bought pressings carry it there, facing in). The black roof mouldings (trim at
|x| 0.4-0.6 on the roof) are allowed. Below, down to h 0.30 and back to the tail (y -2.15: the bumper's sides), where
wheels, underseal and mouldings belong, only load-area materials (INSIDE) are flagged. A clean model prints only the totals line; each flagged cell lists the part,
material and place, with one exact hit so it can be found with tools/pick.py.
"""
import bpy
from collections import defaultdict
from mathutils import Vector
from mathutils.bvhtree import BVHTree

OK = {"paint", "shut", "glass", "rubber", "badge", "bfbadge", "chrome", "lights", "plate", "gloss"}
INSIDE = {"lining", "ply", "interior", "carpet", "headliner", "cloth", "seat", "mat"}

SHADERS = {"vehicle_paint": "paint", "vehicle_shuts": "shut", "vehicle_vehglass": "glass", "vehicle_badges": "badge",
           "vehicle_licenseplate": "plate", "vehicle_tire": "tyre", "vehicle_lightsemissive": "lights"}


def mat_key(m):
    """model blend: "lining"; rigged blend: "kaddi_lining", or vanilla-shader materials named after their texture"""
    if m is None:
        return "?"
    sh = getattr(getattr(m, "shader_properties", None), "name", "") or ""
    for k, v in SHADERS.items():
        if sh.startswith(k):
            return v
    return m.name.split(".")[0].split(" [")[0].removeprefix("kaddi_")


obs = [o for o in bpy.data.objects if o.type == "MESH" and not o.name.endswith(".col") and not o.hide_render
       and not o.name.startswith(("mod_", "preview_"))]
verts, polys, tag = [], [], []
for ob in obs:
    mw, k = ob.matrix_world, len(verts)
    verts += [mw @ v.co for v in ob.data.vertices]
    names = [mat_key(m) for m in ob.data.materials] or ["?"]
    for p in ob.data.polygons:
        polys.append([k + i for i in p.vertices])
        tag.append((ob.name, names[min(p.material_index, len(names) - 1)]))
bvh = BVHTree.FromPolygons(verts, polys)
cells, first, n = defaultdict(int), {}, 0


def shoot(o, d, bad=None):
    """flag the first hit if its material is in `bad`, or (bad None) outside OK"""
    global n
    n += 1
    loc, nrm, i, _ = bvh.ray_cast(Vector(o), Vector(d), 5.0)
    if loc is None:
        return
    ob, m = tag[i]
    h = loc.z + 0.55
    if m == "trim" and 0.40 < abs(loc.x) < 0.60 and h > 1.65:  # the black roof mouldings
        return
    if m in bad if bad is not None else m not in OK or (m == "shut" and abs(loc.x) > 0.6 and h > 1.0 and -1.95 < loc.y < -0.35):
        key = (ob, m, round(loc.x, 1), round(loc.y, 1), round(h, 1))
        cells[key] += 1
        first.setdefault(key, "(%.3f %.3f h %.3f) n (%.2f %.2f %.2f) face %d" % (loc.x, loc.y, h, *nrm, i))


for i in range(200):
    y = -0.35 - 1.6 * i / 199
    for j in range(120):
        h = 0.75 + 1.1 * j / 119
        shoot((-2.0, y, h - 0.55), (1, 0, 0))
        shoot((2.0, y, h - 0.55), (-1, 0, 0))
        shoot((-0.85 + 1.7 * j / 119, y, 2.5), (0, 0, -1))
for i in range(230):  # low band: sills, arches, the bumper's sides (the lining's foot came through the right one)
    y = -0.35 - 1.8 * i / 229
    for j in range(46):
        h = 0.30 + 0.45 * j / 45
        shoot((-2.0, y, h - 0.55), (1, 0, 0), INSIDE)
        shoot((2.0, y, h - 0.55), (-1, 0, 0), INSIDE)
for k, v in sorted(cells.items(), key=lambda kv: -kv[1])[:40]:
    print("POKE %-14s %-9s x %.1f y %.1f h %.1f : %d  e.g. %s" % (k + (v, first[k])))
print("POKE rays %d flagged %d" % (n, sum(cells.values())))
