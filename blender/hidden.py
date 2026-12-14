"""Delete faces no camera can see: yft memory is mostly vertices, and the bought model plus the generated parts bury
about a tenth of their faces (inside the doors, box bottoms on panels, lamp housings inside the body...).

A face goes only if it is buried (median free path out of it under BURIED) and its own part hides it from every
viewpoint and in every direction, at its centre and near each
corner (GTA culls back faces, so nothing behind the face counts). Only the part itself occludes, so doors, bonnet and
wheels may move or fall off freely; see-through materials never occlude and are never deleted. Viewpoints: rings
round the van (below it too), the cab, load area, open bay and underneath, a sphere round each part; then 256 rays out
of each sample point (viewpoints alone missed thin edges seen at a grazing angle and wheel insides seen through vents).
Checked by diffing culled preview renders before/after (tools: render_preview.py with PREVIEW_CULL=1).

blender -b build/bfkaddi_model.blend --python blender/hidden.py  # dry run: counts only
"""
import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

CLEAR = {"glass", "lights", "smoke", "dialrt", "badge", "bfbadge", "plate"}  # see-through or decals
SKIP = ("window_", "windscreen", "dials", "plate_",  # breakable glass and render targets stay whole
        "wheel_", "hub_", "steeringwheel")  # spin: a rim's barrel shows through a vent at some angle or other
BURIED = 0.06  # m: median free path out of a hidden face below which it counts as buried
INSIDE = ((-0.36, 0.10, 0.62), (0.36, 0.10, 0.62), (-0.36, 0.30, 0.25), (0.36, 0.30, 0.25), (0.0, 0.05, 0.75),
          (-0.4, 0.8, 0.0), (0.4, 0.8, 0.0), (0.0, -0.7, 0.55), (0.0, -1.3, 0.75), (-0.40, -1.85, 0.35),
          (0.40, -1.85, 0.35), (0.0, -1.95, 1.0), (0.0, 1.6, 0.6), (0.4, 2.0, 0.3), (-0.4, 2.0, 0.3), (0.0, 1.2, 1.2),
          (0.0, 0.0, -0.5), (0.0, 1.0, -0.5), (0.5, 0.0, -0.48), (-0.5, -2.0, -0.48), (0.0, 2.0, -0.45))


def sphere(c, r, n=64):
    """n points evenly over a sphere (golden spiral)."""
    out = []
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        a = math.pi * (3 - math.sqrt(5)) * i
        s = math.sqrt(1 - z * z)
        out.append(c + Vector((s * math.cos(a), s * math.sin(a), z)) * r)
    return out


_D = sphere(Vector(), 1.0, 512)
DIRS = (_D[0::2], _D[1::2])  # two interleaved 256-direction sets, alternated between a face's sample points


def viewpoints(objs):
    lo = Vector([min((o.matrix_world @ Vector(b))[k] for o in objs for b in o.bound_box) for k in range(3)])
    hi = Vector([max((o.matrix_world @ Vector(b))[k] for o in objs for b in o.bound_box) for k in range(3)])
    c, e = (lo + hi) / 2, (hi - lo) / 2
    vp = [Vector(p) for p in INSIDE]
    for z, pad, n in ((lo.z - 0.9, 1.5, 24), (lo.z + 0.12, 0.5, 48), (lo.z + 0.6, 0.6, 48), (c.z + 0.4, 1.5, 48),
                      (hi.z + 0.5, 0.8, 32), (hi.z + 2.5, 2.5, 24), (lo.z + 0.3, 3.5, 32)):
        for i in range(n):
            a = 2 * math.pi * (i + 0.5) / n
            vp.append(Vector((c.x + (e.x + pad) * math.cos(a), c.y + (e.y + pad) * math.sin(a), z)))
    return vp


def samples(p, vs, mw, step=0.03, cap=400):
    """centre, near each corner, then a seeded scatter about one per step^2 over the face (a big panel can show
    only a strip: the firewall's top above the bay's own firewall panel)."""
    c = mw @ p.center
    ids = list(p.vertices)
    out = [c] + [c.lerp(vs[i], 0.92) for i in ids[:8]]
    tris = [(vs[ids[0]], vs[ids[k]], vs[ids[k + 1]]) for k in range(1, len(ids) - 1)]
    areas = [(b - a).cross(t - a).length / 2 for a, b, t in tris]
    tot = sum(areas)
    k = min(cap, int(tot / step ** 2))
    if k:
        rng = random.Random(p.index)
        for a, b, t in rng.choices(tris, weights=areas, k=k):
            u, v = rng.random(), rng.random()
            if u + v > 1:
                u, v = 1 - u, 1 - v
            out.append(a + (b - a) * u + (t - a) * v)
    return out


def hidden_faces(ob, vps):
    """indices of the opaque faces of ob that ob itself hides from every viewpoint."""
    me = ob.data
    mw = ob.matrix_world
    nm = mw.to_3x3().inverted().transposed()
    vs = [mw @ v.co for v in me.vertices]
    names = [m.name if m else "" for m in me.materials]
    clear = lambda p: names and names[p.material_index] in CLEAR
    bvh = BVHTree.FromPolygons(vs, [tuple(p.vertices) for p in me.polygons if not clear(p)])
    lo = Vector([min(v[k] for v in vs) for k in range(3)])
    hi = Vector([max(v[k] for v in vs) for k in range(3)])
    vps = vps + sphere((lo + hi) / 2, max((hi - lo).length * 0.75, 1.0))
    out, last = [], 0
    for p in me.polygons:
        if clear(p):
            continue
        n = (nm @ p.normal).normalized()
        pts = [q + n * 3e-4 for q in samples(p, vs, mw)]
        vis = False
        # cheap first: the viewpoints (most faces see one at once) ...
        for q0 in pts:
            for k in range(len(vps)):
                j = (last + k) % len(vps)
                d = vps[j] - q0
                L = d.length
                if d.dot(n) > 1e-3 * L and bvh.ray_cast(q0, d / L, L)[0] is None:
                    vis, last = True, j
                    break
            if vis:
                break
        # ... then any way out at all: a thin edge seen at a grazing angle, or the inside of a wheel through a vent,
        # is visible from somewhere no viewpoint happens to sit
        for s, q0 in enumerate(pts if not vis else ()):
            for d in DIRS[s % 2]:
                if d.dot(n) > 0.02 and bvh.ray_cast(q0, d, 50.0)[0] is None:
                    vis = True
                    break
            if vis:
                break
        # last guard: only buried faces go (most rays out hit the part within a few cm: inside a door, under a box,
        # behind a lamp). A hidden face in open space, like the B-pillar trim seen from the load area through the
        # partition, is only hidden from where no sample happened to look
        if not vis:
            q0 = pts[0]
            ds = sorted((h[3] if h[0] is not None else 50.0) for h in (bvh.ray_cast(q0, d, 50.0) for d in DIRS[0] if d.dot(n) > 0.02))
            if ds and ds[len(ds) // 2] < BURIED:
                out.append(p.index)
    return out


def delete_faces(me, idx):
    """delete faces idx (and the verts left loose); the shown faces keep their normals, as far as Blender's
    custom-normal encoding (relative to the face fan round each vertex, clamped to it) can still hold them.
    Returns the original indices of the vertices whose kept corners turned more than 0.5 deg."""
    n = len(me.loops)
    cn = np.empty(n * 3, np.float32)
    me.corner_normals.foreach_get("vector", cn)
    me.attributes.new("_keep_n", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", cn)
    me.attributes.new("_vid", "INT", "POINT").data.foreach_set("value", np.arange(len(me.vertices), dtype=np.int32))
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in idx], context="FACES_ONLY")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    n = len(me.loops)
    want = np.empty(n * 3, np.float32)
    me.attributes["_keep_n"].data.foreach_get("vector", want)
    me.normals_split_custom_set(want.reshape(-1, 3))
    got = np.empty(n * 3, np.float32)
    me.corner_normals.foreach_get("vector", got)
    vid = np.empty(len(me.vertices), np.int32)
    me.attributes["_vid"].data.foreach_get("value", vid)
    lv = np.empty(n, np.int32)
    me.loops.foreach_get("vertex_index", lv)
    for a in ("_keep_n", "_vid"):
        me.attributes.remove(me.attributes[a])
    bad = (want.reshape(-1, 3) * got.reshape(-1, 3)).sum(1) < math.cos(math.radians(0.5))
    return set(vid[lv[bad]].tolist())


def strip(objs, log=print, dry=False):
    objs = [o for o in objs if o.type == "MESH" and not o.name.startswith(SKIP)]
    vps = viewpoints(objs)
    tot = 0
    for ob in objs:
        me = ob.data
        idx = set(hidden_faces(ob, vps))
        # a deleted face can leave a shown neighbour's normal unrepresentable: keep the hidden faces round any vertex
        # that would turn, and try again on a fresh copy
        for _ in range(6):
            if dry or not idx:
                break
            trial = me.copy()
            bad = delete_faces(trial, sorted(idx))
            bpy.data.meshes.remove(trial)
            if not bad:
                break
            idx -= {p.index for p in me.polygons if p.index in idx and not bad.isdisjoint(p.vertices)}
        tris = sum(len(me.polygons[i].vertices) - 2 for i in idx)
        tot += tris
        if idx:
            log(f"hidden {ob.name:18s} {len(idx):6d} faces {tris:6d} tris")
        if idx and not dry:
            delete_faces(me, sorted(idx))
    log("hidden faces removed" if not dry else "hidden faces (dry run)", tot, "tris")
    return tot


if __name__ == "__main__":
    strip([o for o in bpy.data.objects if not o.hide_render and not o.name.startswith("mod_")
           and not o.name.endswith(".col")], dry=True)
