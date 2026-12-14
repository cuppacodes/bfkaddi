"""The cargo box's pressed side panels, two per side. The bought body has them as sharp 23.6 mm steps with square
corners; rebuild() replaces each with a proper pressing: rounded corners and a pressed-steel section (PROFILE: a
straight 58 deg draw wall between a 5 mm convex radius off the skin and a 9 mm concave one onto the old floor). It runs on the bought body before its panels get their insides (import_bought.inner_copy), so the
insides follow. Each floor carries an edge loop round a window opening (face attribute box_window), which the Glazed
Box Sides mod lifts out (mods.split_box_windows) and fills with glass in a rubber gasket (mods.glazed_sides)."""
import math
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt
import dims as D

Z = D.Z
STRIP_Y, FLOOR_Y = -1.145, -0.80  # probe columns: the strip between the pressings, a pressing's floor
FLOOR_H = (1.13, 1.65)  # the old floor's height range at FLOOR_Y
# the new pressings, centred on the bought body's step lines (probed; the box side is one section from y -0.40 to
# -1.93): corners (y, h) CCW seen from -x (rear-bottom, front-bottom, front-top, rear-top; the front one's front edge
# leans back with the B-pillar) and their radii
PRESS = [([(-1.106, 1.123), (-0.408, 1.123), (-0.5355, 1.659), (-1.106, 1.659)], (0.07, 0.07, 0.10, 0.07)),
         ([(-1.957, 1.123), (-1.183, 1.123), (-1.183, 1.659), (-1.9105, 1.659)], (0.07, 0.07, 0.07, 0.09))]
# the pressing's section: a straight draw wall at DRAW off the panel, rolled over a tight convex radius off the skin and
# a wider concave one onto the floor (as pressed steel is); centred on the outline, DEPTH the bought steps' depth
DEPTH, DRAW = 0.024, math.radians(58)
R_TOP, R_FOOT = 0.005, 0.009
MARGIN = 0.035  # skin replaced round each pressing
WIN_T = 0.027   # window opening: the gasket's 13 mm outer lip ends clear of the wall's foot


def _profile(n_top=4, n_foot=5):
    """the section as [(t, w)]: t in from the outline, w the share of the depth; one point per arc facet, so the foot's
    last facet is near the floor's plane and the smooth shading stays on the wall"""
    k, half = math.tan(DRAW), DEPTH / 2
    a1, a2 = R_TOP * math.tan(DRAW / 2), R_FOOT * math.tan(DRAW / 2)
    top = [(-half / k - a1 + R_TOP * math.sin(f), R_TOP * (1 - math.cos(f)))
           for f in (DRAW * i / n_top for i in range(n_top + 1))]
    foot = [(half / k + a2 - R_FOOT * math.sin(f), DEPTH - R_FOOT * (1 - math.cos(f)))
            for f in (DRAW * j / n_foot for j in range(n_foot, -1, -1))]
    return [(t, d / DEPTH) for t, d in top + foot]


PROFILE = _profile()
assert PROFILE[0][0] > -0.022 and PROFILE[-1][0] + 0.013 < WIN_T, PROFILE
RINGS = [-0.022] + [t for t, _ in PROFILE] + [WIN_T]


def _corners(poly):
    """per corner: (P, unit to previous, unit to next, half the corner angle)"""
    w = [Vector(c) for c in poly]
    for i, P in enumerate(w):
        u, v = (w[i - 1] - P).normalized(), (w[(i + 1) % len(w)] - P).normalized()
        yield P, u, v, u.angle(v) / 2


def outline(press, t=0.0, n_arc=10):
    """rounded outline [(y, h) Vector] of a pressing, inset by t (negative: outside), CCW seen from -x. Every t gives
    the same points in the same order: 6 cm apart up the sides (the skin curves in h: R ~3 m, 0.15 mm sag), 10 cm
    along top and bottom."""
    poly, radii = press
    n = len(poly)
    segs = []
    for i in range(n):
        e = Vector(poly[(i + 1) % n]) - Vector(poly[i])
        segs.append(max(1, math.ceil(e.length / (0.06 if abs(e.y) > abs(e.x) else 0.10))))
    arcs = []
    for (P, u, v, a), r0 in zip(_corners(poly), radii):
        P = P + (u + v).normalized() * t / math.sin(a)
        r = max(0.004, r0 - t)
        C = P + (u + v).normalized() * r / math.sin(a)
        t0, t1 = P + u * (r / math.tan(a)) - C, P + v * (r / math.tan(a)) - C
        a0 = math.atan2(t0.y, t0.x)
        d = (math.atan2(t1.y, t1.x) - a0 + math.pi) % (2 * math.pi) - math.pi
        arcs.append([C + r * Vector((math.cos(a0 + d * k / n_arc), math.sin(a0 + d * k / n_arc))) for k in range(n_arc + 1)])
    pts = []
    for i in range(n):
        pts += arcs[i]
        e0, e1 = arcs[i][-1], arcs[(i + 1) % n][0]
        pts += [e0.lerp(e1, k / segs[i]) for k in range(1, segs[i])]
    return pts


def offset_poly(press, t):
    """the pressing's corner polygon inset by t, corners kept sharp (negative t: it holds the whole old recess)"""
    return [P + (u + v).normalized() * t / math.sin(a) for P, u, v, a in _corners(press[0])]


def inside(poly, p):
    """point in polygon (even-odd), p and poly in (y, h)"""
    y, h = p
    c = False
    for (y0, h0), (y1, h1) in zip(poly, poly[1:] + poly[:1]):
        if (h0 > h) != (h1 > h) and y < y0 + (y1 - y0) * (h - h0) / (h1 - h0):
            c = not c
    return c


def edge_dist(poly, p):
    p = Vector(p)
    d = 9.0
    for a, b in zip(poly, poly[1:] + poly[:1]):
        a, b = Vector(a), Vector(b)
        e = b - a
        k = max(0.0, min(1.0, (p - a).dot(e) / e.length_squared))
        d = min(d, (p - (a + e * k)).length)
    return d


def wall_w(t):
    """share of the full depth at t (PROFILE, linear between its points)"""
    if t <= PROFILE[0][0]:
        return 0.0
    for (t0, w0), (t1, w1) in zip(PROFILE, PROFILE[1:]):
        if t <= t1:
            return w0 + (w1 - w0) * (t - t0) / (t1 - t0)
    return 1.0


def fill(poly, step_y, step_h, keep=0.012):
    """triangulate a convex outline [(y, h)] with grid points inside it (step apart, keep clear of the edge):
    points (the outline's first, in order), triangles indexing them"""
    ys, hs = [p[0] for p in poly], [p[1] for p in poly]
    grid = []
    for j in range(1, int((max(hs) - min(hs)) / step_h) + 1):
        h = min(hs) + j * step_h
        for i in range(1, int((max(ys) - min(ys)) / step_y) + 1):
            q = (min(ys) + i * step_y, h)
            if inside(poly, q) and edge_dist(poly, q) > keep:
                grid.append(q)
    pts = [tuple(p) for p in poly] + grid
    n = len(poly)
    out = delaunay_2d_cdt(pts, [(i, (i + 1) % n) for i in range(n)], [list(range(n))], 1, 1e-9)
    assert len(out[0]) == len(pts), "fill: CDT merged or added points"
    return pts, [tuple(out[3][i][0] for i in f) for f in out[2]]


def rebuild(ob, srcmat, log):
    """replace the four pressings of ob (the bought body, world = identity). srcmat: each face's source material name
    (import_bought.remap_mats), returned updated for the new faces."""
    me = ob.data
    assert ob.matrix_world.is_identity
    names = sorted(set(srcmat))
    paint = [i for i, m in enumerate(me.materials) if m and m.name.split(".")[0] == "paint"]
    assert len(paint) == 1, [m.name for m in me.materials]
    bm = bmesh.new()
    bm.from_mesh(me)
    src = bm.faces.layers.int.new("_src")
    win = bm.faces.layers.int.new("box_window")
    for f, n in zip(bm.faces, srcmat):
        f[src] = names.index(n)
    bvh = BVHTree.FromBMesh(bm)  # the bought surface, for every lookup below

    def xat(s, y, h):
        hit = bvh.ray_cast(Vector((s * 1.5, y, Z(h))), Vector((-s, 0, 0)), 1.2)[0]
        assert hit is not None, (s, y, h)
        return abs(hit.x)
    total = 0
    for s in (-1, 1):
        skin_c, floor_c = {}, {}

        def skin(h):  # the unrecessed skin: the box side is one section along y (probed)
            k = round(h, 3)
            if k not in skin_c:
                skin_c[k] = xat(s, STRIP_Y, k)
            return skin_c[k]

        def floor(h):  # the old floor, smoothed over up to +-4 cm inside FLOOR_H (it is flat facets, kinks at h ~1.345
            k = round(h, 3)  # and 1.545: floor triangles across a kink shaded in blotches) and carried on straight
            if k not in floor_c:  # past it for the wall's foot
                lo, hi = FLOOR_H
                raw = lambda q: xat(s, FLOOR_Y, q)
                if k < lo:
                    floor_c[k] = raw(lo) + (raw(lo + 0.01) - raw(lo)) / 0.01 * (k - lo)
                elif k > hi:
                    floor_c[k] = raw(hi) + (raw(hi) - raw(hi - 0.01)) / 0.01 * (k - hi)
                else:
                    r = min(0.04, k - lo, hi - k)
                    floor_c[k] = sum(raw(k + r * j / 8) for j in range(-8, 9)) / 17
            return floor_c[k]

        for k, press in enumerate(PRESS):
            rings = [outline(press, t) for t in RINGS]
            # how far the skin just outside the pressing strays from that section (the B-pillar pulls it in at the
            # front pressing's top, the rear corner at the rear one's back); it fades out down the wall
            corr = []
            for i, q in enumerate(rings[0]):
                xh = xat(s, q.x, q.y)
                tg = (rings[0][(i + 1) % len(rings[0])] - rings[0][i - 1]).normalized()
                qo = q + Vector((tg.y, -tg.x)) * 0.02  # 2 cm further out (CCW: outward is the tangent turned right)
                # the old square corners reach past the new round ones: inside the old step lines, or (if they are a
                # little off) the skin 2 cm further out stands proud of this point
                old_recess = inside(press[0], q) or xat(s, qo.x, qo.y) - xh > 0.012
                corr.append(None if old_recess else xh - skin(q.y))
            # in the old recess the skin can't be read: carry it across from the nearest readings either side along
            # the ring (a 0 there poked the corner out of a skin pulled in by the B-pillar or the rear corner)
            n = len(corr)
            known = [i for i in range(n) if corr[i] is not None]
            assert known, ("pressing ring all in the old recess", s, k)
            fixed = []
            for i in range(n):
                if corr[i] is not None:
                    fixed.append(corr[i])
                    continue
                a = max((j for j in known if j < i), default=known[-1] - n)
                b = min((j for j in known if j > i), default=known[0] + n)
                fixed.append(corr[a % n] + (corr[b % n] - corr[a % n]) * (i - a) / (b - a))
            corr = fixed

            def p3(y, h, t, c):
                w = wall_w(t)
                return Vector((s * ((skin(h) + c) * (1 - w) + floor(h) * w), y, Z(h)))

            # cut the skin MARGIN outside the outline (sharp corners: the old recess's square ones stay inside), then
            # lift out everything near the skin in it
            cut2 = offset_poly(press, -MARGIN)
            cut = [Vector((0, q.x, Z(q.y))) for q in cut2]
            for q0, q1 in zip(cut, cut[1:] + cut[:1]):
                dv = q1 - q0
                no = Vector((0, -dv.z, dv.y)).normalized()

                def crosses(f):
                    ws = [v.co - q0 for v in f.verts]
                    ts = [w.dot(dv) / dv.length_squared for w in ws]
                    return min(w.dot(no) for w in ws) < 0 < max(w.dot(no) for w in ws) and min(ts) < 1.1 and max(ts) > -0.1
                fs = [f for f in bm.faces if s * f.calc_center_median().x > 0.6 and crosses(f)]
                geom = fs + list({e for f in fs for e in f.edges}) + list({v for f in fs for v in f.verts})
                bmesh.ops.bisect_plane(bm, geom=geom, plane_co=q0, plane_no=no, dist=1e-6)
            gone = []
            for f in bm.faces:
                c = f.calc_center_median()
                if s * c.x > 0.6 and inside(cut2, (c.y, c.z - Z(0))) and abs(c.x) > xat(s, c.y, c.z - Z(0)) - 0.04:
                    gone.append(f)
            mats = {}
            for f in gone:
                mats[me.materials[f.material_index].name] = mats.get(me.materials[f.material_index].name, 0) + 1
            pf = [f for f in gone if f.material_index == paint[0]]
            sname = max({f[src] for f in pf}, key=lambda i: sum(1 for f in pf if f[src] == i))
            bmesh.ops.delete(bm, geom=gone, context="FACES")
            # the hole's rim: one loop of open edges on the cut
            def on_cut(e):
                return len(e.link_faces) == 1 and s * e.verts[0].co.x > 0.6 and \
                    all(edge_dist(cut2, (v.co.y, v.co.z - Z(0))) < 1e-4 for v in e.verts)
            bmesh.ops.remove_doubles(bm, verts=list({v for e in bm.edges if on_cut(e) for v in e.verts}), dist=2e-5)
            rim = [e for e in bm.edges if on_cut(e)]
            nxt = {}
            for e in rim:
                a, b = e.verts
                nxt.setdefault(a, []).append(b)
                nxt.setdefault(b, []).append(a)
            assert all(len(v) == 2 for v in nxt.values()), ("rim not one loop", s, k, sorted(len(v) for v in nxt.values()))
            loop = [rim[0].verts[0]]
            prev = None
            while True:
                a = loop[-1]
                b = nxt[a][0] if nxt[a][0] != prev else nxt[a][1]
                if b == loop[0]:
                    break
                prev = a
                loop.append(b)
            assert len(loop) == len(nxt), ("rim has more than one loop", s, k, len(loop), len(nxt))
            made = []

            def face(vs, w):
                f = bm.faces.new(vs)
                made.append(f)
                f.normal_update()
                if f.normal.x * s < 0:
                    f.normal_flip()
                f.material_index, f.smooth, f[src], f[win] = paint[0], True, sname, w
                return f
            ring_v = [[bm.verts.new(p3(q.x, q.y, t, c)) for q, c in zip(r, corr)] for t, r in zip(RINGS, rings)]
            # rim to the first ring: triangulated (the rim's points are wherever the cut fell)
            pts = [(v.co.y, v.co.z - Z(0)) for v in loop] + [tuple(q) for q in rings[0]]
            nl, nr = len(loop), len(rings[0])
            edges = [(i, (i + 1) % nl) for i in range(nl)] + [(nl + i, nl + (i + 1) % nr) for i in range(nr)]
            out = delaunay_2d_cdt(pts, edges, [list(range(nl))], 1, 1e-9)
            assert len(out[0]) == len(pts), ("CDT merged or added points", s, k, len(out[0]), len(pts))
            vmap = [loop[o[0]] if o[0] < nl else ring_v[0][o[0] - nl] for o in out[3]]
            for tri in out[2]:
                if not inside(rings[0], [sum(out[0][i][j] for i in tri) / 3 for j in (0, 1)]):
                    face([vmap[i] for i in tri], 0)
            # ring to ring: quads (even shading down the wall)
            for a, b in zip(ring_v, ring_v[1:]):
                for j in range(len(a)):
                    face([a[j], a[(j + 1) % len(a)], b[(j + 1) % len(a)], b[j]], 0)
            # the floor inside the window opening
            fp, ft = fill(rings[-1], 0.08, 0.04, 0.015)
            fv = ring_v[-1] + [bm.verts.new(p3(y, h, 1.0, 0.0)) for y, h in fp[len(rings[-1]):]]
            for tri in ft:
                face([fv[i] for i in tri], 1)
            tris = sum(len(f.verts) - 2 for f in made)
            total += tris
            log("pressing", s, k, "replaced", sum(mats.values()), "faces", mats, "with", tris, "tris")
    bm.to_mesh(me)
    bm.free()
    vals = [0] * len(me.polygons)
    me.attributes["_src"].data.foreach_get("value", vals)
    me.attributes.remove(me.attributes["_src"])
    log("pressings: %d tris" % total)
    return [names[i] for i in vals]
