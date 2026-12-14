"""Geometry + material helpers for the procedural van build."""
import bpy, bmesh, math
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

# ---------------------------------------------------------------- materials
MATS = {}
IMAGES = {}


def mat(name, color, metallic=0.0, rough=0.5, alpha=1.0, coat=0.0, image=None, emission=0.0):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.03
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            pass
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.interpolation = "Linear"
        nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
        if emission:
            nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = emission
    m.diffuse_color = (*color, alpha)
    MATS[name] = m
    return m


def image_from_array(name, arr):
    from textures import to_blender_pixels
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels = to_blender_pixels(arr)
    img.pack()
    IMAGES[name] = img
    return img


def mat_index(me, matname):
    m = MATS[matname]
    for i, s in enumerate(me.materials):
        if s is None:
            me.materials[i] = MATS["paint"]
    names = [s.name for s in me.materials]
    if m.name not in names:
        me.materials.append(m)
        names.append(m.name)
    return names.index(m.name)


def set_face_mat(ob, pred, matname):
    me = ob.data
    idx = mat_index(me, matname)
    for p in me.polygons:
        if pred(Vector(p.center), Vector(p.normal)):
            p.material_index = idx


# ---------------------------------------------------------------- curves
def catmull(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)


def sample_curve(pts, per_seg):
    P = [Vector(p) for p in pts]
    out = []
    n = len(P)
    for i in range(n - 1):
        p0 = P[max(i - 1, 0)]
        p1, p2 = P[i], P[i + 1]
        p3 = P[min(i + 2, n - 1)]
        if (p2 - p1).length < 1e-7:
            continue
        for k in range(per_seg):
            out.append(catmull(p0, p1, p2, p3, k / per_seg))
    out.append(P[-1].copy())
    return [tuple(v) for v in out]


def resample(pts, n):
    """Resample a polyline to n points evenly by arc length."""
    P = [Vector(p) for p in pts]
    L = [0.0]
    for a, b in zip(P[:-1], P[1:]):
        L.append(L[-1] + (b - a).length)
    tot = L[-1]
    out = []
    j = 0
    for i in range(n):
        s = tot * i / (n - 1)
        while j < len(P) - 2 and L[j + 1] < s:
            j += 1
        seg = L[j + 1] - L[j]
        t = 0 if seg < 1e-9 else (s - L[j]) / seg
        out.append(tuple(P[j].lerp(P[j + 1], t)))
    return out


def interp_keys(keys, y):
    """keys: list of (y, [pts]) sorted by descending y; Catmull-Rom per point between keys."""
    ys = [k[0] for k in keys]
    if y >= ys[0]:
        return keys[0][1]
    if y <= ys[-1]:
        return keys[-1][1]
    for i in range(len(keys) - 1):
        if ys[i] >= y >= ys[i + 1]:
            break
    t = (ys[i] - y) / (ys[i] - ys[i + 1])
    k0 = keys[max(i - 1, 0)][1]
    k1, k2 = keys[i][1], keys[i + 1][1]
    k3 = keys[min(i + 2, len(keys) - 1)][1]
    res = []
    for a, b, c, d in zip(k0, k1, k2, k3):
        v = catmull(Vector(a), Vector(b), Vector(c), Vector(d), t)
        res.append(tuple(v))
    return res


def frange(a, b, n):
    return [a + (b - a) * i / n for i in range(n + 1)]


def merge_sorted(*lists, desc=True):
    return sorted(set(round(v, 5) for l in lists for v in l), reverse=desc)


# ---------------------------------------------------------------- mesh objects
def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def mesh_obj(name, verts, faces, material=None, mats=None, face_mats=None, uvs=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.validate()
    ob = link(bpy.data.objects.new(name, me))
    for m in (mats or ([material] if material else [])):
        me.materials.append(MATS[m])
    if face_mats:
        for p, mi in zip(me.polygons, face_mats):
            p.material_index = mi
    if uvs is not None:
        uvl = me.uv_layers.new(name="UVMap")
        for p in me.polygons:
            for li in p.loop_indices:
                uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    return ob


def grid_faces(nu, nv, closed_u=False):
    """faces for a (nv+1) x (nu+1) vertex grid (row major, v rows)."""
    faces = []
    W = nu + 1
    for j in range(nv):
        for i in range(nu if not closed_u else nu + 1):
            i2 = i + 1 if not closed_u else (i + 1) % (nu + 1)
            faces.append((j * W + i, j * W + i2, (j + 1) * W + i2, (j + 1) * W + i))
    return faces


def fix_normals(ob, inward=False):
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    if not bm.faces:
        bm.free()
        return
    c = sum((v.co for v in bm.verts), Vector()) / max(len(bm.verts), 1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    s = sum((f.normal.dot(f.calc_center_median() - c) * f.calc_area()) for f in bm.faces)
    if (s < 0) != inward:
        for f in bm.faces:
            f.normal_flip()
    bm.to_mesh(me)
    bm.free()


def orient_faces(ob, out_fn):
    """Flip each face so that its normal agrees with out_fn(center) (a Vector direction)."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    for f in bm.faces:
        if f.normal.dot(out_fn(f.calc_center_median())) < 0:
            f.normal_flip()
    bm.to_mesh(me)
    bm.free()


def loft(name, keys, ys, per_seg, closed_ring, material, profile_fn=None, cap_front=False, cap_rear=False,
         resample_n=None):
    rings = []
    for y in ys:
        half = interp_keys(keys, y)
        if profile_fn:
            half = profile_fn(y, half)
        hs = sample_curve(half, per_seg)
        if resample_n:
            hs = resample(hs, resample_n)
        if closed_ring:
            full = hs + [(-x, h) for (x, h) in reversed(hs[1:-1])]
        else:
            full = hs + [(-x, h) for (x, h) in reversed(hs[:-1])]
        rings.append([(p[0], y, p[1]) if len(p) == 2 else p for p in full])
    return rings_to_obj(name, rings, closed_ring, material, cap_front, cap_rear)


def rings_to_obj(name, rings, closed_ring, material, cap_front=False, cap_rear=False):
    M = len(rings[0])
    verts = [v for r in rings for v in r]
    faces = []
    for i in range(len(rings) - 1):
        for j in range(M if closed_ring else M - 1):
            j2 = (j + 1) % M
            faces.append((i * M + j, i * M + j2, (i + 1) * M + j2, (i + 1) * M + j))
    if cap_front:
        faces.append(tuple(range(M - 1, -1, -1)))
    if cap_rear:
        base = (len(rings) - 1) * M
        faces.append(tuple(base + j for j in range(M)))
    ob = mesh_obj(name, verts, faces, material)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    if closed_ring and cap_front and cap_rear:  # a closed solid: face out (winding flipped with mirrored sides)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def bisect(ob, co, no):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=Vector(co), plane_no=Vector(no).normalized(), dist=1e-5)
    bm.to_mesh(ob.data)
    bm.free()


def boolean(ob, cutter, op="DIFFERENCE", keep=False):
    m = ob.modifiers.new("bool", "BOOLEAN")
    m.operation = op
    m.object = cutter
    m.solver = "EXACT"
    select_only([ob])
    bpy.ops.object.modifier_apply(modifier=m.name)
    if not keep:
        bpy.data.objects.remove(cutter)


def select_only(objs, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[0]


def apply_tf(ob):
    select_only([ob])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def split_faces(src, name, pred, material_override=None):
    """move the faces matching pred(centre, normal), or with a nonzero int face attribute named pred, to a new object"""
    bm = bmesh.new()
    bm.from_mesh(src.data)
    if isinstance(pred, str):  # a face attribute's name: its nonzero faces
        lay = bm.faces.layers.int[pred]
        sel_idx = set(f.index for f in bm.faces if f[lay])
    else:
        sel_idx = set(f.index for f in bm.faces if pred(f.calc_center_median(), f.normal))
    me_new = src.data.copy()
    bm2 = bmesh.new()
    bm2.from_mesh(me_new)
    bm2.faces.ensure_lookup_table()
    bmesh.ops.delete(bm2, geom=[f for f in bm2.faces if f.index not in sel_idx], context="FACES")
    bm2.to_mesh(me_new)
    bm2.free()
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index in sel_idx], context="FACES")
    bm.to_mesh(src.data)
    bm.free()
    ob = link(bpy.data.objects.new(name, me_new))
    ob.matrix_world = src.matrix_world.copy()
    if material_override:
        me_new.materials.clear()
        me_new.materials.append(MATS[material_override])
    return ob


def delete_faces(ob, pred):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if pred(f.calc_center_median(), f.normal)], context="FACES")
    bm.to_mesh(ob.data)
    bm.free()


def displace(ob, fn):
    """fn(co: Vector, normal: Vector) -> Vector offset"""
    me = ob.data
    me.update()
    for v in me.vertices:
        d = fn(v.co.copy(), v.normal.copy())
        if d is not None:
            v.co += d


def add_flange(ob, depth=0.022, shrink=0.003, only=None, matname="shut", direction=None):
    """Pull open boundary edges back a few mm and fold a flange inward (panel gaps, recess walls)."""
    me = ob.data
    mi = mat_index(me, matname)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    edges = [e for e in bm.edges if e.is_boundary and e.link_faces and
             (only is None or only((e.verts[0].co + e.verts[1].co) / 2))]
    if not edges:
        bm.free()
        return
    eset = set(edges)
    verts = set(v for e in edges for v in e.verts)
    if shrink:
        moves = {}
        for v in verts:
            d = Vector()
            for e in v.link_edges:
                if e in eset:
                    continue
                d += (e.other_vert(v).co - v.co).normalized()
            if d.length > 1e-6:
                moves[v] = d.normalized() * shrink
        for v, d in moves.items():
            v.co += d
    nrm = {v: v.normal.copy() for v in verts}
    res = bmesh.ops.extrude_edge_only(bm, edges=edges)
    for g in res["geom"]:
        if isinstance(g, bmesh.types.BMFace):
            g.material_index = mi
    for g in res["geom"]:
        if isinstance(g, bmesh.types.BMVert):
            src = next((e.other_vert(g) for e in g.link_edges if e.other_vert(g) in nrm), None)
            n = direction if direction is not None else (nrm[src] if src else Vector())
            g.co -= n * depth
    bm.to_mesh(me)
    bm.free()


def copy_obj(ob):
    """a linked-in copy with its own mesh."""
    c = ob.copy()
    c.data = ob.data.copy()
    bpy.context.scene.collection.objects.link(c)
    return c


def join(objs, name):
    objs = [o for o in objs if o]
    select_only(objs, objs[0])
    bpy.ops.object.join()
    objs[0].name = name
    objs[0].data.name = name
    return objs[0]


def lathe(name, prof, segs, mats, prof_mats=None, start=0.0, orient=True):
    """Revolve (radius, x) profile around the X axis. prof_mats: per profile segment material index. orient=False
    keeps the revolve's own consistent winding (the radial flip test misreads walls that face along x)."""
    verts, faces, fm = [], [], []
    n = len(prof)
    for i in range(segs):
        a = start + 2 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        for (r, x) in prof:
            verts.append((x, r * ca, r * sa))
    for i in range(segs):
        i2 = (i + 1) % segs
        for j in range(n - 1):
            faces.append((i * n + j, i * n + j + 1, i2 * n + j + 1, i2 * n + j))
            fm.append(prof_mats[j] if prof_mats else 0)
    ob = mesh_obj(name, verts, faces, mats=mats, face_mats=fm)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.to_mesh(ob.data)
    bm.free()
    if orient:
        orient_faces(ob, lambda c: Vector((0, c.y, c.z)) if Vector((0, c.y, c.z)).length > 1e-4 else Vector((1, 0, 0)))
    return ob


def rbox(name, cx, cy, cz, sx, sy, sz, material, bevel=0.0, segs=2):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, cy, cz))
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(location=True, scale=True)
    if bevel > 0:
        m = ob.modifiers.new("bev", "BEVEL")
        m.width = bevel
        m.segments = segs
        m.limit_method = "NONE"
        bpy.ops.object.modifier_apply(modifier=m.name)
    ob.data.materials.append(MATS[material])
    return ob


def cylinder(name, loc, radius, depth, axis, material, verts=24):
    rot = {"x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0), "z": (0, 0, 0)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    apply_tf(ob)
    ob.data.materials.append(MATS[material])
    return ob


def smooth(ob, angle=35):
    for p in ob.data.polygons:
        p.use_smooth = True
    try:
        select_only([ob])
        bpy.ops.object.shade_auto_smooth(angle=math.radians(angle))
    except Exception:
        pass


def subsurf(ob, levels=1):
    m = ob.modifiers.new("sub", "SUBSURF")
    m.levels = levels
    m.render_levels = levels
    select_only([ob])
    bpy.ops.object.modifier_apply(modifier=m.name)


def text_mesh(name, body, size, loc, rot, extrude, material, font_bold=True, align="CENTER"):
    bpy.ops.object.text_add(location=(0, 0, 0))
    t = bpy.context.active_object
    t.data.body = body
    t.data.size = size
    t.data.extrude = extrude
    t.data.align_x = align
    t.data.align_y = "CENTER"
    t.data.resolution_u = 4
    t.data.fill_mode = "BOTH"
    select_only([t])
    bpy.ops.object.convert(target="MESH")
    t = bpy.context.active_object
    t.name = name
    t.rotation_euler = rot
    t.location = loc
    apply_tf(t)
    t.data.materials.clear()
    t.data.materials.append(MATS[material])
    return t


# ---------------------------------------------------------------- projection onto surfaces
def bvh_of(objs):
    verts, polys = [], []
    for ob in objs:
        mw = ob.matrix_world
        off = len(verts)
        verts.extend(mw @ v.co for v in ob.data.vertices)
        polys.extend(tuple(off + i for i in p.vertices) for p in ob.data.polygons)
    return BVHTree.FromPolygons(verts, polys)


def project_patch(name, bvh, plane_fn, nu, nv, direction, offset, material, uv_fn=None, closed_u=False,
                  depth_fn=None):
    """Make a grid patch hugging the surface in `bvh`.

    plane_fn(u, v) -> Vector origin outside the body; rays are cast along `direction` (Vector or fn(u,v)).
    Vertex = hit + hit_normal * (offset + depth_fn(u,v)).  uv_fn(u, v) -> (U, V) texture coords.
    """
    verts, uvs = [], []
    for j in range(nv + 1):
        v = j / nv
        for i in range(nu + 1 if not closed_u else nu + 1):
            u = i / nu
            o = Vector(plane_fn(u, v))
            d = Vector(direction(u, v) if callable(direction) else direction).normalized()
            hit, n, _, _ = bvh.ray_cast(o, d)
            if hit is None:
                hit, n = o + d * 2.0, -d
                print("[geom] MISS", name, "u %.2f v %.2f" % (u, v), flush=True)
            if n.dot(d) > 0:
                n = -n
            off = offset + (depth_fn(u, v) if depth_fn else 0.0)
            verts.append(hit + n * off)
            uvs.append(uv_fn(u, v) if uv_fn else (u, v))
    faces = grid_faces(nu, nv)
    ob = mesh_obj(name, verts, faces, material, uvs=uvs)
    orient_faces(ob, lambda c: -Vector(direction(0.5, 0.5) if callable(direction) else direction))
    return ob


def squircle(u, v, n=5.0):
    """map square (u,v in 0..1) to a superellipse-rounded square in -1..1"""
    x, y = 2 * u - 1, 2 * v - 1
    m = max(abs(x), abs(y))
    if m < 1e-9:
        return 0.0, 0.0
    r = (abs(x) ** n + abs(y) ** n) ** (1 / n)
    f = m / r
    return x * f, y * f


def curve_normals(o, flat=1.0, curved=4.0):
    """smooth shading for a bought part: face-area weighted normals (WEIGHTED_NORMAL, sharp edges kept) where the
    surface is flat, as the source's long thin triangles streak gloss paint there; Blender's plain angle-weighted
    normals where it curves, as area weighting lets each vertex's biggest face win and the highlight goes chunky
    (roof cant rails). Per smooth fan, by the widest angle (deg) between its plain normal and its faces': <= flat
    area weighted, >= curved plain, blended between."""
    me = o.data
    plain = [Vector(n.vector) for n in me.corner_normals]
    m = o.modifiers.new("wn", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    m.weight = 50
    select_only([o])
    bpy.ops.object.modifier_apply(modifier=m.name)
    wn = [Vector(n.vector) for n in me.corner_normals]
    fno = [p.normal.copy() for p in me.polygons]
    face_of = [0] * len(me.loops)
    for p in me.polygons:
        for li in p.loop_indices:
            face_of[li] = p.index
    by_v = {}
    for l in me.loops:
        by_v.setdefault(l.vertex_index, []).append(l.index)
    out = [None] * len(me.loops)
    for corners in by_v.values():
        while corners:
            n = plain[corners[0]]
            fan = [c for c in corners if plain[c].dot(n) > 0.99999]
            corners = [c for c in corners if c not in fan]
            k = max(math.degrees(n.angle(fno[face_of[c]], 0.0)) for c in fan)
            t = min(1.0, max(0.0, (k - flat) / (curved - flat)))
            for c in fan:
                out[c] = wn[c].lerp(plain[c], t).normalized()
    me.normals_split_custom_set(out)


def planar_dissolve(me, classes):
    """merge near-coplanar neighbours into fewer, larger faces without moving a vertex: shape, materials, face
    attributes (lod_tier, lod_inside, ...), smooth flags, sharp edges and every corner's normal kept. classes:
    [(material names, angle deg, delimit)], each pass merging only faces of its materials that agree on every face
    attribute. Shading can't change either: a vertex goes only if all its corner normals and its neighbours' agree
    within the angle (so the bought panels' lumpy normals, which the paint reflections show, stay). Merged faces are
    ear-clipped back to triangles (Sollumz would fan them: wrong on concave shapes). Returns tris before, after."""
    tris = lambda: sum(len(p.vertices) - 2 for p in me.polygons)
    t0 = tris()
    kn = me.attributes.new("_kn", "FLOAT_VECTOR", "CORNER")
    kn.data.foreach_set("vector", [c for n in me.corner_normals for c in n.vector])
    names = [m.name.split(".")[0] if m else "" for m in me.materials]
    bm = bmesh.new()
    bm.from_mesh(me)
    lays = [bm.faces.layers.int[a.name] for a in me.attributes
            if a.domain == "FACE" and a.data_type == "INT" and a.name in bm.faces.layers.int]
    kl = bm.loops.layers.float_vector["_kn"]
    merged = set()
    for mats, angle, delimit in classes:
        cos = math.cos(math.radians(angle))
        key = {f: (f.material_index, f.smooth) + tuple(f[l] for l in lays) for f in bm.faces if names[f.material_index] in mats}
        mean = {}
        for v in bm.verts:  # a vertex whose corners all share one normal: its mean, else None
            ns = [Vector(l[kl]) for l in v.link_loops]
            if ns:
                m = sum(ns, Vector()).normalized()
                mean[v] = m if all(n.dot(m) >= cos for n in ns) else None
        agree = lambda a, b: mean.get(a) is not None and mean.get(b) is not None and mean[a].dot(mean[b]) >= cos
        edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.smooth and e.link_faces[0] in key
                 and key[e.link_faces[0]] == key.get(e.link_faces[1]) and agree(*e.verts)]
        verts = [v for v in bm.verts if v.link_faces and all(f in key for f in v.link_faces)
                 and len({key[f] for f in v.link_faces}) == 1 and all(agree(v, e.other_vert(v)) for e in v.link_edges)]
        if edges:
            out = bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(angle), use_dissolve_boundaries=False,
                                           verts=verts, edges=edges, delimit=delimit)
            merged.update(out["region"])
    big = [f for f in merged if f.is_valid and len(f.verts) > 4]
    bmesh.ops.triangulate(bm, faces=big, quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(me)
    bm.free()
    kn = me.attributes["_kn"]
    v = [0.0] * (3 * len(me.loops))
    kn.data.foreach_get("vector", v)
    me.attributes.remove(kn)
    me.normals_split_custom_set([v[i:i + 3] for i in range(0, len(v), 3)])
    return t0, tris()

def simplify_loop(pts, tol=0.001, max_gap=6, closed=True):
    """indices of a polyline's points to keep (Douglas-Peucker): every dropped point lies within tol of the kept
    chord over it, and no kept span covers more than max_gap steps. pts: Vectors; closed: a loop."""
    n = len(pts)

    def dist(p, a, b):
        ab = b - a
        t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-12)))
        return (a + ab * t - p).length

    P = lambda i: pts[i % n]
    if closed:
        far = max(range(n), key=lambda i: (pts[i] - pts[0]).length)
        keep, stack = {0, far}, [(0, far), (far, n)]
    else:
        keep, stack = {0, n - 1}, [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        i = max(range(a + 1, b), key=lambda k: dist(P(k), P(a), P(b)))
        if dist(P(i), P(a), P(b)) <= tol:
            if b - a <= max_gap:
                continue
            i = (a + b) // 2
        keep.add(i % n)
        stack += [(a, i), (i, b)]
    return sorted(keep)



def matte_decimate(o, ratio, pin):
    """collapse-decimate o's matte faces to ratio of their tris, everything else untouched: a face is free when its
    material isn't in pin and it isn't an inside copy (lod_tier 2) or an lod_inside face, and a vertex only moves when
    all its faces are free and agree on material and every face attribute, so material borders, attribute borders
    and the pinned surfaces (gloss paint, glass, lamps, badges) keep every vertex. Corner normals are carried across
    (interpolated where faces merge), so matte shading doesn't change. Returns tris before, after."""
    from mathutils import Vector
    me = o.data
    t0 = sum(len(p.vertices) - 2 for p in me.polygons)
    names = [m.name.split(".")[0] if m else "" for m in me.materials]
    lays = [a.name for a in me.attributes if a.domain == "FACE" and a.data_type == "INT"]
    vals = {}
    for n in lays:
        vals[n] = [0] * len(me.polygons)
        me.attributes[n].data.foreach_get("value", vals[n])
    key = []
    for p in me.polygons:
        free = names[p.material_index] not in pin and vals.get("lod_tier", [0] * (p.index + 1))[p.index] != 2             and not vals.get("lod_inside", [0] * (p.index + 1))[p.index]
        key.append((p.material_index,) + tuple(vals[n][p.index] for n in lays) if free else None)
    vk = [set() for _ in me.vertices]
    for p in me.polygons:
        for v in p.vertices:
            vk[v].add(key[p.index])
    move = [i for i, k in enumerate(vk) if len(k) == 1 and None not in k]
    matte = sum(len(p.vertices) - 2 for p in me.polygons if key[p.index] is not None)
    if matte < 200 or not move:
        return t0, t0
    kn = me.attributes.new("_kn", "FLOAT_VECTOR", "CORNER")
    kn.data.foreach_set("vector", [c for n in me.corner_normals for c in n.vector])
    vg = o.vertex_groups.new(name="_matte")
    vg.add(move, 1.0, "REPLACE")  # weight 0 (every other vertex) locks it
    m = o.modifiers.new("_matte", "DECIMATE")
    m.use_collapse_triangulate, m.vertex_group = True, vg.name
    m.ratio = max(0.01, (t0 - matte * (1 - ratio)) / t0)
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    o.modifiers.remove(m)
    old, o.data = o.data, new
    new.name = old.name
    bpy.data.meshes.remove(old)
    if o.vertex_groups.get("_matte"):  # group names live on the mesh: the new one may carry it
        o.vertex_groups.remove(o.vertex_groups["_matte"])
    k = new.attributes["_kn"]
    v = [0.0] * (3 * len(new.loops))
    k.data.foreach_get("vector", v)
    new.attributes.remove(k)
    new.normals_split_custom_set([Vector(v[i:i + 3]).normalized() for i in range(0, len(v), 3)])
    return t0, sum(len(p.vertices) - 2 for p in new.polygons)
