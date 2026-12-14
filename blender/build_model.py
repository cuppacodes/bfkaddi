"""BF Kaddi (v2) - procedural build of a lore-friendly late-90s Polo-nosed panel van.

blender -b --python build_model.py -- <out.blend>

GTA vehicle space: +Y forward, +X right (passenger side), +Z up.  h = height above ground, z = GROUND + h.
"""
import bpy, bmesh, math, sys, os
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom as G
from geom import (MATS, mat, image_from_array, mat_index, set_face_mat, sample_curve, resample, interp_keys, frange,
                  merge_sorted, mesh_obj, grid_faces, fix_normals, orient_faces, loft, rings_to_obj, bisect, boolean,
                  select_only, apply_tf, split_faces, delete_faces, displace, add_flange, join, lathe, rbox, cylinder,
                  smooth, subsurf, text_mesh, bvh_of, project_patch, squircle)
import textures as TX

# ---------------------------------------------------------------- dimensions (used by rig_export too)
GROUND = -0.55
WHEEL_R = 0.29
WHEEL_W = 0.175
WHEEL_Z = GROUND + WHEEL_R
FRONT_AXLE = 1.25
REAR_AXLE = -1.35
TRACK_HALF = 0.70


def Z(h):
    return GROUND + h


NOSE_Y = 1.985
COWL_Y = 1.065
BONNET_R = 1.12          # bonnet rear edge
WS_TOP_Y = 0.36
CAB_END_Y = -0.10
DOOR_F = 0.91
DOOR_R = -0.10
DOOR_BOT = 0.355
TAIL_Y = -2.11
BELT = 0.965
ROOF = 1.475
BOX_TOP = 1.84
REAR_DOOR_W = 0.60   # leaves ~10 cm of flat lamp face either side, like the real tail
REAR_SPLIT_X = 0.12  # 9K barn doors are 60/40: the wide driver-side door carries plate, wiper and handle
BOX_R = 0.06             # radius of the load box front edge beside the cab
BOX_R_TOP = 0.10         # ...and above the cab roof, where the box stands free
BOX_ROLL = 0.14          # side-view radius of the box roof rolling over at the front (as at the rear)

W_SIDE = 0.80            # body half width
D_CORNER = 0.34          # plan: depth of the nose rounding (6N face sweeps back in a wide arc)
PA, PB = 3.0, 2.0        # plan superellipse exponents
NOSE_TOP = 0.835
TAIL_R = 0.085           # radius of the rear corners (plan) and of the roof roll-over into the rear doors
ARCHES = [(FRONT_AXLE, 0.342), (REAR_AXLE, 0.340)]
ARCH_ZC = WHEEL_Z + 0.022


def smoothstep(a, b, v):
    t = min(max((v - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def ground(ob):
    """geom.loft places profile heights directly in z; shift onto the ground plane."""
    for v in ob.data.vertices:
        v.co.z += GROUND
    return ob


def placed(ob, loc, rot):
    ob.rotation_euler = rot
    ob.location = loc
    apply_tf(ob)
    return ob


# ---------------------------------------------------------------- materials
def init_mats():
    MATS.clear()
    G.IMAGES.clear()
    atlas = image_from_array("kaddi_lights", TX.lights_atlas())
    mat("paint", (0.80, 0.80, 0.78), 0.0, 0.3, coat=1.0)  # factory white (game: colour 111 Ice White)
    mat("shut", (0.70, 0.70, 0.68), 0.0, 0.45)  # in game: doorshut shader takes the primary colour
    mat("trim", (0.028, 0.028, 0.03), 0.0, 0.62)
    mat("gloss", (0.02, 0.02, 0.022), 0.0, 0.25)
    mat("fine", (0.028, 0.028, 0.03), 0.0, 0.55)  # small black mouldings (wheel, knobs, slats): trim textures at a finer tile in game
    mat("rubber", (0.012, 0.012, 0.012), 0.0, 0.8)
    mat("glass", (0.04, 0.05, 0.055), 0.0, 0.03, alpha=0.4)
    mat("chrome", (0.82, 0.83, 0.85), 1.0, 0.1)
    mat("steel", (0.55, 0.56, 0.57), 0.85, 0.35)
    mat("hubcap", (0.80, 0.81, 0.82), 0.3, 0.32)
    mat("grey", (0.28, 0.28, 0.29), 0.0, 0.5)
    mat("interior", (0.07, 0.07, 0.075), 0.0, 0.7)
    mat("seat", (0.10, 0.10, 0.11), 0.0, 0.9)
    mat("underbody", (0.015, 0.015, 0.015), 0.0, 0.95)
    mat("lights", (1, 1, 1), 0.0, 0.08, image=atlas)
    mat("plate", (0.92, 0.92, 0.88), 0.0, 0.4)
    mat("lens", (0.92, 0.94, 0.96), 0.0, 0.0, alpha=0.12)
    mat("badge", (0.85, 0.86, 0.88), 1.0, 0.12)
    mat("alu", (0.40, 0.40, 0.41), 0.8, 0.55)
    mat("white", (0.62, 0.60, 0.55), 0.0, 0.4)
    mat("red", (0.45, 0.03, 0.03), 0.0, 0.4)
    mat("yellow", (0.80, 0.58, 0.04), 0.0, 0.4)
    mat("amber", (0.85, 0.36, 0.02), 0.0, 0.15)
    mat("ply", (0.42, 0.30, 0.18), 0.0, 0.8)
    mat("lining", (0.16, 0.16, 0.17), 0.0, 0.85)
    mat("headliner", (0.40, 0.40, 0.38), 0.0, 0.9)


# ---------------------------------------------------------------- plan outline
def nose_y(h):
    """y of the front face at height h (raked, rounded over at the top, tucked under at the bottom)."""
    y = NOSE_Y
    r = 0.10
    ht = NOSE_TOP + 0.004
    if h > FB_TOP:  # headlamp/grille face rakes back above the bumper
        y -= (h - FB_TOP) * 0.20
    if h > ht - r:
        d = min(h - (ht - r), r)
        y -= r - math.sqrt(max(r * r - d * d, 0.0))
    if h < 0.34:
        y -= (0.34 - h) * 0.8
    return y


def t_of_x(x):
    q = min(abs(x) / W_SIDE, 0.99999) ** PA
    return 1 - (1 - q) ** (1 / PB)


def halfwidth(y, h):
    t = (nose_y(h) - y) / D_CORNER
    if t <= 0:
        return 0.0
    if t >= 1:
        return W_SIDE
    return W_SIDE * (1 - (1 - t) ** PB) ** (1 / PA)


def tail_inset(y, r=TAIL_R):
    """inset that rounds the rear end with radius r (plan corners by default)."""
    d = TAIL_Y + r - y
    if d <= 0:
        return 0.0
    d = min(d, r)
    return r - math.sqrt(max(r ** 2 - d * d, 0.0))


def outline_pt(x, h, off=0.0):
    """plan point on the front outline at |x| (sign kept) plus outward offset; returns (Vector point, Vector normal)."""
    def p(xx):
        xx = min(abs(xx), W_SIDE * 0.99999)
        return Vector((xx, nose_y(h) - D_CORNER * t_of_x(xx), 0))
    ax = abs(x)
    e = 0.002
    a, b = p(max(ax - e, 0)), p(min(ax + e, W_SIDE * 0.9999))
    tng = (b - a).normalized()
    n = Vector((-tng.y, tng.x, 0))
    if n.y < 0 and n.x < 0:
        n = -n
    if n.dot(Vector((0.3, 1, 0))) < 0:
        n = -n
    q = p(ax) + n * off
    if x < 0:
        q.x, n.x = -q.x, -n.x
    return q, n


# ---------------------------------------------------------------- lower body
def top_h(y):
    if y <= COWL_Y:
        return BELT
    t = min((y - COWL_Y) / (NOSE_Y - COWL_Y), 1.0)
    return BELT + 0.005 - 0.155 * t ** 1.2


def base_h(y):
    return 0.27 + 0.09 * smoothstep(-1.75, TAIL_Y, y)


CREASE_H = 0.872  # 9K/6N shoulder line: wing top -> door (just above the handle) -> box side to the lamps
# panel label of each profile segment (doors = 3..7, bonnet/deck >= 8); the crease adds two points inside label 5
LB_SEG = [0, 1, 2, 3, 4, 5, 5, 5, 6, 7, 8, 9, 10, 10, 10, 11]  # extra bonnet points (dome creases) in 10
LB_P6 = 8  # index of the profile point the load box starts from


def lb_profile(y):
    hc = top_h(y)
    # bonnet crown (matches the windscreen base curving down at the sides); flat deck in the cab
    c = 0.028 * smoothstep(COWL_Y - 0.03, COWL_Y + 0.03, y) * (1 - 0.6 * smoothstep(NOSE_Y - 0.55, NOSE_Y - 0.05, y))
    hw = hc - 0.022 - 1.1 * c if y > COWL_Y else BELT - 0.012
    b = base_h(y)
    ch = min(CREASE_H, hw - 0.05)
    p5 = ch - 0.03
    p4 = min(0.60, p5 - 0.15)
    p6 = (0.792, hw - 0.042)
    # crisp crease: lower side leans out a touch to a tight edge, the shoulder above tucks in; fades round the nose
    k = smoothstep(NOSE_Y - 0.12, NOSE_Y - 0.32, y) * smoothstep(TAIL_Y + 0.01, TAIL_Y + 0.09, y)

    def kink(t, dx):
        x0 = 0.806 + (p6[0] - 0.806) * t
        return (x0 + dx * k, p5 + (p6[1] - p5) * t)

    t_a = (ch - 0.002 - p5) / (p6[1] - p5)
    t_b = (ch + 0.005 - p5) / (p6[1] - p5)
    a, bb = kink(t_a, 0.0045 + 0.004 * t_a), kink(t_b, 0.0015)
    return [(0, b), (0.70, b), (0.774, b + 0.03), (0.797, DOOR_BOT), (0.806, p4), (0.806, p5),
            a, bb, p6, (0.767, hw), (0.705, hw + 0.012 + 0.1 * c), (0.50, hc - 0.003 - 0.45 * c),
            (0.43, hc - 0.002 - 0.3 * c), (0.39, hc - 0.0016 - 0.245 * c), (0.33, hc - 0.0011 - 0.175 * c),
            (0.25, hc - 0.0005 - 0.09 * c), (0, hc)]


PER_SEG = 4


def station_list():
    front = [NOSE_Y - D_CORNER * t_of_x(0.03 + 0.765 * i / 30) for i in range(31)]
    mid = frange(NOSE_Y - D_CORNER - 0.01, DOOR_R, 46)
    # behind the cab: 4.5 cm on the plain box sides, dense only at the rear arch and the side-panel pressing edges
    rear = frange(DOOR_R, TAIL_Y + 0.05, 45)
    arch = frange(REAR_AXLE + 0.40, REAR_AXLE - 0.40, 30) + frange(FRONT_AXLE + 0.40, FRONT_AXLE - 0.40, 30)
    press = [e + d for (a, b, _, _) in BOX_PANELS for e in (a, b) for d in (-0.035, -0.0175, 0.0, 0.0175, 0.035)]
    tail = [TAIL_Y + r * (1 - math.cos(math.pi / 2 * i / 12)) for r in (TAIL_R, TAIL_ROLL) for i in range(13)]
    boxf = [DOOR_R - r + r * math.cos(math.pi / 2 * i / 12) for r in (BOX_R, BOX_R_TOP, BOX_ROLL) for i in range(13)]
    keep = [BONNET_R, COWL_Y, COWL_Y - 0.02, DOOR_F, DOOR_R, TAIL_Y]
    return thin_stations(merge_sorted(front, mid, rear, arch, press, tail, boxf, keep), keep, 0.008)


def thin_stations(ys, keep, gap):
    """drop stations closer than `gap` to a kept neighbour (no sliver rings), never dropping the `keep` ones."""
    keep = set(round(k, 5) for k in keep)
    out = []
    for y in ys:  # descending
        if round(y, 5) in keep:
            while out and out[-1] - y < gap and round(out[-1], 5) not in keep:
                out.pop()
            out.append(y)
        elif not out or out[-1] - y >= gap:
            out.append(y)
    return out


def build_lower(ys):
    bm = bmesh.new()
    seg = bm.faces.layers.int.new("seg")
    vrings = []
    N = None
    for y in ys:
        half = sample_curve(lb_profile(y), PER_SEG)
        ti = tail_inset(y)
        pts = []
        for (x, h) in half:
            yy = min(y, nose_y(h))  # points ahead of the nose sit on the nose centre line
            s = halfwidth(yy, h) / W_SIDE
            xx = x * s
            if xx > 0.5:
                xx -= ti * (xx - 0.5) / 0.3
            pts.append((xx, yy, h))
        N = len(pts)
        full = pts + [(-x, yy, h) for (x, yy, h) in reversed(pts[1:-1])]
        vrings.append([bm.verts.new((x, yy, Z(h))) for (x, yy, h) in full])
    M = 2 * N - 2
    for i in range(len(ys) - 1):
        for j in range(M):
            j2 = (j + 1) % M
            f = bm.faces.new((vrings[i][j], vrings[i][j2], vrings[i + 1][j2], vrings[i + 1][j]))
            f[seg] = LB_SEG[j // PER_SEG if j < N - 1 else (M - 1 - j) // PER_SEG]
    # rear cap (the first ring at the nose collapses onto the centre line, no cap needed)
    f = bm.faces.new(vrings[-1])
    f[seg] = 4
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    me = bpy.data.meshes.new("lower")
    bm.to_mesh(me)
    bm.free()
    ob = G.link(bpy.data.objects.new("lower", me))
    me.materials.append(MATS["paint"])
    fix_normals(ob)
    return ob


def seg_of(ob):
    a = ob.data.attributes.get("seg")
    return [d.value for d in a.data] if a else None


def arch_flare(co, n):
    if abs(co.x) < 0.6 or co.z < Z(0.30):
        return None
    for ay, r in ARCHES:
        d = math.hypot(co.y - ay, co.z - ARCH_ZC)
        # flat flare right up to the cut edge (crisp lip), fading out over ~5 cm
        k = 1.0 if d < r + 0.03 else 1 - (d - (r + 0.03)) / 0.085
        if k > 0 and d > r - 0.03:
            k = k * k * (3 - 2 * k)
            return Vector((math.copysign(0.023 * k, co.x), 0, 0))
    return None


def bonnet_bulge(co, n):
    """raised centre panel on the bonnet with a crease either side."""
    y = co.y
    if y < BONNET_R or abs(co.x) > 0.48 or co.z < Z(top_h(y) - 0.05):
        return None
    # 6N dome: crease lines converge from the windscreen corners to the grille ends
    t = min(max((y - BONNET_R) / (NOSE_Y - BONNET_R), 0.0), 1.0)
    xe = 0.465 - 0.075 * t
    k = smoothstep(xe + 0.011, xe - 0.011, abs(co.x)) * smoothstep(BONNET_R, BONNET_R + 0.10, y) * \
        smoothstep(nose_y(top_h(y)) + 0.01, nose_y(top_h(y)) - 0.07, y)
    return Vector((0, 0, 0.015 * k)) if k > 0 else None


def arch_cutter(ay, r, side, depth=0.56):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=r, depth=depth, location=(side * 0.80, ay, ARCH_ZC),
                                        rotation=(0, math.pi / 2, 0))
    return bpy.context.active_object


def cut_arches(ob, x_center=0.80, depth=0.56):
    for ay, r in ARCHES:
        for side in (1, -1):
            c = arch_cutter(ay, r, side, depth)
            c.location.x = side * x_center
            boolean(ob, c)


def build_liners():
    objs = []
    for ay, r in ARCHES:
        for side in (1, -1):
            prof = [(r + 0.004, 0.48), (r + 0.004, 0.80)]
            verts, faces = [], []
            n = 28
            for i in range(n + 1):
                a = math.radians(-25 + 230 * i / n)
                ca, sa = math.cos(a), math.sin(a)
                for (rr, xx) in prof:
                    verts.append((side * xx, ay + rr * ca, ARCH_ZC + rr * sa))
            for i in range(n):
                faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
            o = mesh_obj("liner", verts, faces, "underbody")
            orient_faces(o, lambda c, ay=ay: Vector((0, ay - c.y, ARCH_ZC - c.z)))
            # inner wall
            objs.append(o)
    return join(objs, "liners")


# ---------------------------------------------------------------- greenhouse (cab glass area)
def ws_h(y, x):
    t = (COWL_Y - 0.01 - y) / (COWL_Y - 0.01 - WS_TOP_Y)
    return BELT - 0.005 + t * (ROOF - BELT) - 0.035 * (x / 0.72) ** 2


GH_FULL = [(0.772, BELT - 0.004), (0.760, 1.10), (0.725, 1.32), (0.66, ROOF - 0.04), (0.52, ROOF - 0.006), (0.0, ROOF)]


def gh_profile(y, half):
    return [(x, min(h, ws_h(y, x))) for (x, h) in GH_FULL]


def build_greenhouse():
    ys = merge_sorted(frange(COWL_Y - 0.01, CAB_END_Y - 0.03, 64), [WS_TOP_Y, -0.12])
    keys = [(2.0, GH_FULL), (-2.0, GH_FULL)]
    return ground(loft("greenhouse", keys, ys, 7, False, "paint", profile_fn=gh_profile))


# ---------------------------------------------------------------- load box
BOX_HALF = [(0.80, 1.15), (0.797, 1.30), (0.787, 1.42), (0.768, 1.53), (0.738, 1.625), (0.692, 1.705),
            (0.628, 1.765), (0.548, 1.805), (0.41, 1.833), (0.21, 1.846), (0.0, BOX_TOP + 0.008)]
SEAT_DY = 0.16           # seats sit just ahead of the B-pillar / cab back wall
TAIL_ROLL = 0.14         # side-view radius where the roof rolls over into the rear doors
BOX_PANELS = [(-0.34, -1.00, 1.12, 1.58), (-1.09, -1.94, 1.12, 1.58)]
BOX_END = []  # half profile of the box end ring at TAIL_Y, filled by build_box


def _soft_rect(y, h, r, e=0.035):
    y0, y1, h0, h1 = r

    def ramp(v, a, b):
        lo, hi = min(a, b), max(a, b)
        return smoothstep(lo, lo + e, v) * smoothstep(hi, hi - e, v)

    return ramp(y, y0, y1) * ramp(h, h0, h1)


def build_box(ys, p6):
    """Load box sides + roof.  Starts exactly at lower-body profile point 6 so the two merge seamlessly."""
    x6, h6 = p6
    base = [(x6, h6)] + BOX_HALF
    # walk the smooth profile: 3 cm steps on the straight side, 1.5 cm round the shoulder, with forced points on the
    # side-panel pressing edges so they stay crisp
    dense = sample_curve(base, 12)
    musts = sorted(set(h + d for (_, _, h0, h1) in BOX_PANELS for h in (h0, h1) for d in (-0.035, -0.0175, 0.0, 0.0175, 0.035)))
    pts = [dense[0]]
    acc = 0.0
    for a, b in zip(dense[:-1], dense[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        acc += seg
        step = 0.03 if b[1] < 1.50 else 0.015
        crossed = any(min(a[1], b[1]) < m <= max(a[1], b[1]) for m in musts)
        if acc >= step or crossed:
            pts.append(b)
            acc = 0.0
    if pts[-1] != dense[-1]:
        pts[-1] = dense[-1]
    yj = DOOR_R

    # outward 2D normals of the profile (x, h)
    nrm = []
    for i in range(len(pts)):
        a = pts[max(i - 1, 0)]
        c = pts[min(i + 1, len(pts) - 1)]
        tx, th = c[0] - a[0], c[1] - a[1]
        l = math.hypot(tx, th) or 1.0
        nrm.append((th / l, -tx / l))

    def front_inset(y, r):
        d = min(max(y - yj + r, 0.0), r)
        return r - math.sqrt(max(r * r - d * d, 0.0))

    def prof(y, half):
        out = []
        ti = tail_inset(y)
        for (x, h), (nx, nh) in zip(pts, nrm):
            fade = smoothstep(BELT + 0.04, BELT + 0.20, h)
            r_side = BOX_R + (BOX_R_TOP - BOX_R) * smoothstep(ROOF - 0.05, ROOF + 0.10, h)
            ks = front_inset(y, r_side)
            kh = max(ks, front_inset(y, BOX_ROLL) * smoothstep(0.3, 0.9, nh))
            xx, hh = x - nx * ks * fade, h - nh * kh * fade
            if x <= 1e-6:
                xx = 0.0
            if x > 0.7:
                d = 0.0
                for r in BOX_PANELS:
                    d = max(d, _soft_rect(y, h, r))
                xx -= 0.013 * d
            if h > 1.25:
                tr = tail_inset(y, TAIL_ROLL)
                xx, hh = xx - nx * ti, hh - nh * max(ti, tr * smoothstep(0.3, 0.9, nh))
            elif xx > 0.5:
                xx -= ti * (xx - 0.5) / 0.3
            out.append((xx, hh))
        return out

    BOX_END[:] = prof(TAIL_Y, None)

    rings = []
    for y in [v for v in ys if v <= yj + 1e-6]:
        half = prof(y, None)
        full = half + [(-x, h) for (x, h) in reversed(half[:-1])]
        rings.append([(x, y, Z(h)) for (x, h) in full])
    ob = rings_to_obj("box", rings, False, "paint", cap_front=True)
    fix_normals(ob)
    return ob


POD_BOT = ROOF - 0.045


def pod_half(w, top):
    """half section of the roof pod: near-vertical sides leaning in slightly, big rounded shoulder."""
    r = max(0.004, min(0.20, top - POD_BOT - 0.012))
    lean = 0.03 * min(1.0, (top - POD_BOT) / 0.3)
    pts = [(w, POD_BOT), (w - lean * 0.5, POD_BOT + 0.5 * (top - r - POD_BOT))]
    for k in range(7):
        a = math.pi / 2 * k / 6
        pts.append((w - lean - r + r * math.cos(a), top - r + r * math.sin(a)))
    pts.append((0.45 * (w - lean - r), top + 0.004))
    pts.append((0.0, top + 0.006))
    return pts


POD_KEYS = [  # flat cab roof, then an S-curve fairing up into the box's rolled front edge (starts buried)
    (0.20, (0.600, ROOF - 0.006)),
    (0.12, (0.620, ROOF + 0.008)),
    (0.05, (0.640, ROOF + 0.050)),
    (-0.01, (0.652, ROOF + 0.120)),
    (-0.06, (0.660, 1.655)),
    (-0.10, (0.663, 1.700)),
    (-0.16, (0.665, 1.745)),
    (-0.22, (0.665, 1.770)),
]


def pod_wt(y):
    """width/top of the pod at y, Catmull-Rom through the keys (no flat steps between keys)."""
    keys = [(ky, [v]) for (ky, v) in POD_KEYS]
    return interp_keys(keys, y)[0]


def build_pod():
    """Full-width roof pod over the cab: rounded nose rising from the windscreen header into the load box."""
    ys = frange(0.20, -0.22, 44)
    rings = []
    for y in ys:
        w, top = pod_wt(y)
        half = sample_curve(pod_half(w, top), 3)
        full = half + [(-x, h) for (x, h) in reversed(half[:-1])]
        rings.append([(x, y, Z(h)) for (x, h) in full])
    ob = rings_to_obj("pod", rings, False, "paint", cap_front=True)
    fix_normals(ob)
    return ob


def rail(name, pts, radius, material, bvh=None, off=0.0, smooth_n=3):
    """black rubber strip / seam following a path, optionally snapped onto a surface."""
    pts = [Vector(p) for p in sample_curve([tuple(p) for p in pts], smooth_n)]
    if bvh is not None:
        snapped = []
        for p in pts:
            loc, n, _, _ = bvh.find_nearest(p)
            snapped.append(loc + n * off if loc is not None else p)
        pts = snapped
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 1  # 8-sided: thin strips, invisible difference
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for a, b in zip(sp.points, pts):
        a.co = (b.x, b.y, b.z, 1.0)
    ob = G.link(bpy.data.objects.new(name, cu))
    select_only([ob])
    bpy.ops.object.convert(target="MESH")
    ob = bpy.context.active_object
    ob.data.materials.clear()
    ob.data.materials.append(MATS[material])
    return ob


def build_roof_trim(bvh_pod, bvh_box, bvh_gh):
    objs = []
    for side in (1, -1):
        # rubber strips on the pod's front corners, climbing from the cab roof to the box
        pts = []
        for y in frange(0.11, -0.11, 30):
            w, top = pod_wt(y)
            half = pod_half(w, top)
            x, h = half[2 + 3]  # 45 degrees round the shoulder
            pts.append((side * (x + 0.01), y, Z(h + 0.01)))
        objs.append(rail("podrail", pts, 0.011, "rubber", bvh_pod, 0.004))
        # roof seam: cab roof edge -> up the box front edge -> along the box roof edge to the tail
        pts = [(side * 0.66, y, Z(ROOF - 0.035)) for y in frange(WS_TOP_Y - 0.02, DOOR_R + 0.02, 10)]
        objs.append(rail("driprail", pts, 0.0065, "rubber", bvh_gh, 0.003))
        xs, hs = 0.68, 1.715
        pts = [(side * xs, y, Z(hs)) for y in frange(DOOR_R - BOX_ROLL, TAIL_Y + TAIL_ROLL, 12)]
        objs.append(rail("roofseam", pts, 0.006, "rubber", bvh_box, 0.003, smooth_n=2))
    return join(objs, "roof_trim")


# ---------------------------------------------------------------- rear face (doors + pillars)
def end_top(ax):
    """height of the box end ring at |x| = ax (top part); the side is vertical below its outermost point."""
    pts = [p for p in BOX_END if p[1] > 1.2]
    best = max(pts, key=lambda p: p[0])
    if ax >= best[0]:
        return best[1]
    pts = sorted(pts, key=lambda p: -p[1])  # from the crown outwards
    for a, b in zip(pts[:-1], pts[1:]):
        if a[0] <= ax <= b[0]:
            t = (ax - a[0]) / max(b[0] - a[0], 1e-9)
            return a[1] + (b[1] - a[1]) * t
    return best[1]


def build_rear_face():
    """rear doors + pillars filling the rounded end ring of the box; slightly convex, flattening into the roll-over."""
    nx, nz = 56, 64
    h0, gap = 0.50, 0.004
    W0 = max(p[0] for p in BOX_END if p[1] > 1.2) - gap
    verts = []
    for j in range(nz + 1):
        for i in range(nx + 1):
            x = -W0 + 2 * W0 * i / nx
            ht = end_top(abs(x)) - gap
            h = h0 + (ht - h0) * j / nz
            fh = math.sin(math.pi / 2 * min(1.0, (ht - h) / 0.30))
            y = TAIL_Y - gap - 0.016 * (1 - (x / W0) ** 2) * fh
            verts.append(Vector((x, y, Z(h))))
    ob = mesh_obj("rear_face", verts, grid_faces(nx, nz), "paint")
    orient_faces(ob, lambda c: Vector((0, -1, 0)))
    for x in (REAR_SPLIT_X, REAR_DOOR_W, -REAR_DOOR_W):
        bisect(ob, (x, 0, 0), (1, 0, 0))
    # plate recess pressed into the wide door
    band = (-REAR_DOOR_W + 0.045, REAR_SPLIT_X - 0.045, 0.585, 0.79)

    def press(co, n):
        x = co.x
        h = co.z - GROUND
        k = smoothstep(band[0], band[0] + 0.02, x) * smoothstep(band[1], band[1] - 0.02, x) * \
            smoothstep(band[2], band[2] + 0.02, h) * smoothstep(band[3], band[3] - 0.02, h)
        return Vector((0, 0.009 * k, 0)) if k > 0 else None

    displace(ob, press)
    return ob


def shrink_boundary(ob, d=0.003):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    eset = set(e for e in bm.edges if e.is_boundary)
    moves = {}
    for e in eset:
        for v in e.verts:
            if v in moves:
                continue
            dv = Vector()
            for e2 in v.link_edges:
                if e2 not in eset:
                    dv += (e2.other_vert(v).co - v.co).normalized()
            if dv.length > 1e-6:
                moves[v] = dv.normalized() * d
    for v, m in moves.items():
        v.co += m
    bm.to_mesh(ob.data)
    bm.free()


def solidify(ob, t, offset=-1.0, rim_mat=None):
    m = ob.modifiers.new("sol", "SOLIDIFY")
    m.thickness = t
    m.offset = offset
    m.use_even_offset = False
    if rim_mat:
        m.material_offset_rim = mat_index(ob.data, rim_mat) - 0
        m.material_offset_rim = mat_index(ob.data, rim_mat)
    select_only([ob])
    bpy.ops.object.modifier_apply(modifier=m.name)


def rear_door(ob, x0, x1):
    """barn door spanning x0..x1; window inset 6.5 cm from the door edges."""
    shrink_boundary(ob, 0.003)
    solidify(ob, 0.035)
    cx, w = (x0 + x1) / 2, (x1 - x0) - 0.13
    c = rbox("cut", cx, TAIL_Y, Z(1.375), w, 0.3, 0.60, "paint", bevel=0.09, segs=6)  # 9K: big glass
    boolean(ob, c)
    set_face_mat(ob, lambda c, n: abs(n.y) < 0.6 and abs(c.x - cx) < w / 2 + 0.03 and Z(1.09) < c.z < Z(1.74), "rubber")
    glass = rbox("glass", cx, TAIL_Y + 0.016, Z(1.375), w - 0.004, 0.004, 0.596, "glass", bevel=0.088, segs=6)
    return glass


# ---------------------------------------------------------------- generic sweep (bumpers)
def sweep(name, path, prof, scale_fn, material, cap=True):
    """path: list of (Vector point, Vector normal) in plan; prof: closed list of (out, h)."""
    rings = []
    for (p, n) in path:
        s = scale_fn(p, n)
        rings.append([(p.x + n.x * o * s, p.y + n.y * o * s, Z(h)) for (o, h) in prof])
    ob = rings_to_obj(name, rings, True, material, cap_front=cap, cap_rear=cap)
    fix_normals(ob)
    return ob


def front_path(h=0.45, off=0.0, y_end=None, n=150):
    """outline at height h from the left arch, round the nose, to the right arch."""
    y_end = FRONT_AXLE + 0.22 if y_end is None else y_end
    pts = []
    for i in range(16):
        y = y_end + (NOSE_Y - D_CORNER - y_end) * i / 16
        pts.append((Vector((-W_SIDE, y, 0)), Vector((-1, 0, 0))))
    xs = [-(W_SIDE - 0.0005) * math.cos(math.pi / 2 * i / 40) for i in range(41)]
    xs += [-x for x in reversed(xs[:-1])]
    for x in xs:
        pts.append(outline_pt(x, h))
    for i in range(16, -1, -1):
        y = y_end + (NOSE_Y - D_CORNER - y_end) * i / 16
        pts.append((Vector((W_SIDE, y, 0)), Vector((1, 0, 0))))
    # even arc-length resample keeping normals
    P = [p for p, _ in pts]
    L = [0.0]
    for a, b in zip(P[:-1], P[1:]):
        L.append(L[-1] + (b - a).length)
    out = []
    j = 0
    for i in range(n):
        s = L[-1] * i / (n - 1)
        while j < len(P) - 2 and L[j + 1] < s:
            j += 1
        seg = max(L[j + 1] - L[j], 1e-9)
        t = (s - L[j]) / seg
        q = P[j].lerp(P[j + 1], t)
        nn = pts[j][1].lerp(pts[j + 1][1], t).normalized()
        out.append((q + nn * off, nn))
    return out


def rear_path(off=0.0, y_end=None, n=110, r=0.10):
    y_end = REAR_AXLE - 0.22 if y_end is None else y_end
    pts = []
    yc = TAIL_Y + r
    xc = W_SIDE - r
    for i in range(12):
        y = y_end + (yc - y_end) * i / 12
        pts.append((Vector((-W_SIDE, y, 0)), Vector((-1, 0, 0))))
    for i in range(13):
        a = math.pi / 2 * i / 12
        pts.append((Vector((-xc - r * math.cos(a), yc - r * math.sin(a), 0)), Vector((-math.cos(a), -math.sin(a), 0))))
    for i in range(1, 20):
        x = -xc + 2 * xc * i / 20
        pts.append((Vector((x, TAIL_Y, 0)), Vector((0, -1, 0))))
    for i in range(13):
        a = math.pi / 2 * (12 - i) / 12
        pts.append((Vector((xc + r * math.cos(a), yc - r * math.sin(a), 0)), Vector((math.cos(a), -math.sin(a), 0))))
    for i in range(11, -1, -1):
        y = y_end + (yc - y_end) * i / 12
        pts.append((Vector((W_SIDE, y, 0)), Vector((1, 0, 0))))
    P = [p for p, _ in pts]
    L = [0.0]
    for a, b in zip(P[:-1], P[1:]):
        L.append(L[-1] + (b - a).length)
    out = []
    j = 0
    for i in range(n):
        s = L[-1] * i / (n - 1)
        while j < len(P) - 2 and L[j + 1] < s:
            j += 1
        seg = max(L[j + 1] - L[j], 1e-9)
        t = (s - L[j]) / seg
        q = P[j].lerp(P[j + 1], t)
        nn = pts[j][1].lerp(pts[j + 1][1], t).normalized()
        out.append((q + nn * off, nn))
    return out


FB_TOP = 0.638
# rounded bar on top (proud), groove, lower valance tucking under
FB_PROF = [(-0.05, 0.24), (0.02, 0.24), (0.056, 0.25), (0.076, 0.275), (0.084, 0.31), (0.087, 0.36), (0.086, 0.43),
           (0.081, 0.443), (0.076, 0.451), (0.082, 0.459), (0.095, 0.474), (0.102, 0.51), (0.102, 0.55),
           (0.095, 0.586), (0.077, 0.613), (0.046, 0.632), (-0.05, FB_TOP)]
# lower openings: (x0, x1, h0, h1)
FB_INTAKE = (-0.34, 0.34, 0.305, 0.43)  # top on a profile row: no boolean slivers
FB_FOG = (0.395, 0.635, 0.30, 0.43)


def fb_scale(p, n=None):
    if n is None:
        n = Vector((0, 1, 0))
    return 0.20 + 0.80 * max(n.y, 0.0) ** 2.5


def pocket_cutter(x0, x1, h0, h1, depth=0.045, r=0.025):
    """closed sweep following the bumper front between x0..x1 (plan), rounded in section."""
    path = []
    n = 24
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        p, nn = outline_pt(x, 0.40)
        path.append((p, nn))
    s = fb_scale(*path[n // 2])
    out0 = 0.09 * s - depth
    prof = []
    for k in range(7):
        a = math.pi / 2 * k / 6
        prof.append((0.30, h0 + r - r * math.sin(a)) if False else None)
    prof = [(0.30, h0), (out0 + r, h0), (out0 + r - r * math.sin(math.pi / 4), h0 + r - r * math.cos(math.pi / 4)),
            (out0, h0 + r), (out0, h1 - r), (out0 + r - r * math.sin(math.pi / 4), h1 - r + r * math.cos(math.pi / 4)),
            (out0 + r, h1), (0.30, h1)]
    ob = sweep("pocket", path, prof, lambda p, n: 1.0, "trim")
    return ob


def build_front_bumper(parts):
    path = front_path(0.45)
    ob = sweep("bumper_f", path, FB_PROF, fb_scale, "paint")
    cut_arches(ob, x_center=0.85, depth=0.40)
    # openings
    pockets = [FB_INTAKE, FB_FOG, (-FB_FOG[1], -FB_FOG[0], FB_FOG[2], FB_FOG[3])]
    for (x0, x1, h0, h1) in pockets:
        boolean(ob, pocket_cutter(x0, x1, h0, h1))
    for (x0, x1, h0, h1) in pockets:
        set_face_mat(ob, lambda c, n, x0=x0, x1=x1, h0=h0, h1=h1:
                     x0 - 0.002 < c.x < x1 + 0.002 and Z(h0) - 0.002 < c.z < Z(h1) + 0.002, "trim")
    # groove
    set_face_mat(ob, lambda c, n: Z(0.444) < c.z < Z(0.462) and c.y > 1.3, "trim")
    bvh = bvh_of([ob])
    extra = []
    # intake slats
    for k, h in enumerate((0.335, 0.365, 0.395)):
        p, nn = outline_pt(0.0, 0.4)
        extra.append(slat_strip("islat", bvh, -0.33, 0.33, h, 0.012, 0.012, "gloss"))
    # fog lamps + vents
    for side in (1, -1):
        xf = side * 0.565
        p, nn = outline_pt(xf, 0.365)
        o = p + nn * (0.09 * fb_scale(p, nn) - 0.045) + Vector((0, 0, Z(0.365)))
        extra.append(lamp_disc("fog", o, nn, 0.042, "fog", 0.010))
        bez = lamp_ring("fogring", o + nn * 0.004, nn, 0.041, 0.058, "grey")
        extra.append(bez)
        for h in (0.325, 0.345, 0.365, 0.385, 0.405):
            extra.append(slat_strip("fvent", bvh, side * 0.41 if side > 0 else side * 0.49,
                                    side * 0.49 if side > 0 else side * 0.41, h, 0.008, 0.012, "gloss", recess=True))
    # plate holder
    p, nn = outline_pt(0.0, 0.52)
    yb = p.y + 0.104
    extra.append(rbox("plateholder", 0, yb + 0.004, Z(0.525), 0.54, 0.008, 0.125, "trim", bevel=0.004))
    plate = rbox("plate_f", 0, yb + 0.010, Z(0.525), 0.52, 0.004, 0.11, "plate")
    parts["bumper_f"] = join([ob] + extra, "bumper_f")
    parts["plate_f"] = plate


def slat_strip(name, bvh, x0, x1, h, height, depth, material, recess=False):
    """thin horizontal slat following a surface (cast along -outline normal)."""
    def plane(u, v):
        x = x0 + (x1 - x0) * u
        p, nn = outline_pt(x, h)
        return p + nn * 0.5 + Vector((0, 0, Z(h - height / 2 + height * v) - p.z))

    def dirn(u, v):
        x = x0 + (x1 - x0) * u
        p, nn = outline_pt(x, h)
        return -nn

    ob = project_patch(name, bvh, plane, 16, 1, dirn, depth, material)
    add_flange(ob, depth=depth, shrink=0, matname=material, direction=outline_pt((x0 + x1) / 2, h)[1])
    return ob


def lamp_disc(name, center, normal, radius, region, bulge, segs=24):
    """round lens: disc facing `normal`, UV from the atlas region."""
    n = normal.normalized()
    t1 = n.cross(Vector((0, 0, 1))).normalized()
    t2 = t1.cross(n).normalized()
    verts, uvs, faces = [], [], []
    rings = 5
    verts.append(center + n * bulge)
    uvs.append(TX.atlas_uv(region, 0.5, 0.5))
    for r in range(1, rings + 1):
        rr = r / rings
        for i in range(segs):
            a = 2 * math.pi * i / segs
            ca, sa = math.cos(a), math.sin(a)
            verts.append(center + (t1 * ca + t2 * sa) * radius * rr + n * bulge * (1 - rr * rr))
            uvs.append(TX.atlas_uv(region, 0.5 + 0.5 * rr * ca, 0.5 + 0.5 * rr * sa))
    for i in range(segs):
        faces.append((0, 1 + i, 1 + (i + 1) % segs))
    for r in range(rings - 1):
        b0, b1 = 1 + r * segs, 1 + (r + 1) * segs
        for i in range(segs):
            i2 = (i + 1) % segs
            faces.append((b0 + i, b1 + i, b1 + i2, b0 + i2))
    ob = mesh_obj(name, verts, faces, "lights", uvs=uvs)
    orient_faces(ob, lambda c: n)
    return ob


def lamp_ring(name, center, normal, r0, r1, material, segs=24, depth=0.012):
    n = normal.normalized()
    t1 = n.cross(Vector((0, 0, 1))).normalized()
    t2 = t1.cross(n).normalized()
    verts, faces = [], []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        d = t1 * math.cos(a) + t2 * math.sin(a)
        verts += [center + d * r0, center + d * r1, center + d * r1 - n * depth, center + d * r0 - n * depth * 2]
    for i in range(segs):
        i2 = (i + 1) % segs
        for k in range(3):
            faces.append((i * 4 + k, i2 * 4 + k, i2 * 4 + k + 1, i * 4 + k + 1))
    ob = mesh_obj(name, verts, faces, material)
    orient_faces(ob, lambda c: n)
    return ob


RB_TOP = 0.53
RB_PROF = [(-0.05, 0.27), (0.03, 0.27), (0.062, 0.285), (0.078, 0.32), (0.082, 0.40), (0.079, 0.425),
           (0.072, 0.43), (0.072, 0.445), (0.08, 0.452), (0.083, 0.49), (0.075, 0.515), (0.045, RB_TOP),
           (-0.05, RB_TOP)]


def rb_scale(p, n):
    return 0.22 + 0.78 * max(-n.y, 0.0) ** 2.5


def build_rear_bumper(parts):
    ob = sweep("bumper_r", rear_path(), RB_PROF, rb_scale, "paint")
    cut_arches(ob, x_center=0.85, depth=0.40)
    set_face_mat(ob, lambda c, n: Z(0.424) < c.z < Z(0.453), "trim")
    set_face_mat(ob, lambda c, n: c.z < Z(0.286), "trim")
    # ribbed black step pad on the top of the bumper under the doors
    pad = [rbox("steppad", 0, TAIL_Y - 0.002, Z(RB_TOP + 0.002), 0.86, 0.082, 0.004, "trim")]
    for i in range(29):
        pad.append(rbox("steprib", -0.42 + 0.03 * i, TAIL_Y - 0.002, Z(RB_TOP + 0.006), 0.008, 0.074, 0.006, "trim"))
    ob = join([ob] + pad, "bumper_r")
    parts["bumper_r"] = ob


# ---------------------------------------------------------------- front lights / grille (projected on the nose)
HL_H = (0.652, 0.787)
HL_X_IN_TOP, HL_X_IN_BOT, HL_X_OUT = 0.415, 0.388, 0.690
IND_X = (0.698, 0.797)
GR_TOP, GR_BOT = 0.401, 0.374


def front_recess_cutter(x0, x1, h0, h1, depth):
    path = []
    n = 30
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        path.append(outline_pt(x, (h0 + h1) / 2))
    prof = [(0.30, h0), (-depth, h0), (-depth, h1), (0.30, h1)]
    return sweep("hlcut", path, prof, lambda p, n: 1.0, "trim")


def front_surf(x, h, off=0.0):
    """analytic point + normal on the nose face (the mesh only approximates it; projecting onto facets ripples)."""
    p, n = outline_pt(x, h)
    e = 0.004
    slope = (nose_y(h + e) - nose_y(h - e)) / (2 * e)  # dy/dh, negative where the face rakes back
    nn = Vector((n.x, n.y, -slope * n.y)).normalized()
    return Vector((p.x, p.y, Z(h))) + nn * off, nn


def front_patch(name, fn, nu, nv, off, material):
    """grid patch on the analytic nose face; fn(u, v) -> (x, h)."""
    verts = []
    for j in range(nv + 1):
        for i in range(nu + 1):
            x, h = fn(i / nu, j / nv)
            verts.append(front_surf(x, h, off)[0])
    ob = mesh_obj(name, verts, grid_faces(nu, nv), material)
    orient_faces(ob, lambda c: Vector((0, 1, 0)))
    return ob


def front_ray(x, h):
    return Vector((x, NOSE_Y + 0.5, Z(h)))


def build_front_lights(parts, bvh):
    Y = Vector((0, -1, 0))
    for side, sfx in ((1, "r"), (-1, "l")):
        # ---- headlight lens
        def plane(u, v, side=side, pad=0.0):
            h = HL_H[0] - pad + (HL_H[1] - HL_H[0] + 2 * pad) * v
            xin = HL_X_IN_BOT + (HL_X_IN_TOP - HL_X_IN_BOT) * v - pad
            x = xin + (HL_X_OUT + pad - xin) * u
            return front_ray(side * x, h)

        def uv(u, v, side=side):
            return TX.atlas_uv("head", u if side > 0 else 1 - u, v)

        # 3D unit: chrome reflector bowls (lit faces) + bulbs inside the recess, clear glass lens on top
        bowls = [(0.33, 0.52, 0.112, 0.060, 0.050), (0.80, 0.52, 0.050, 0.050, 0.032)]  # u, v, rx, ry, depth

        def bowl_depth(u, v, side=side):
            w = HL_X_OUT - (HL_X_IN_TOP + HL_X_IN_BOT) / 2
            hh = HL_H[1] - HL_H[0]
            d = 0.0
            for (bu, bv, rx, ry, dep) in bowls:
                rr = ((u - bu) * w / rx) ** 2 + ((v - bv) * hh / ry) ** 2
                if rr < 1:
                    d = max(d, dep * (1 - rr))
            return -0.010 - d

        def ruv(u, v, side=side):
            return TX.atlas_uv("refl", u if side > 0 else 1 - u, v)

        refl = project_patch("hl_refl", bvh, plane, 44, 22, Y, 0.0, "lights", uv_fn=ruv, depth_fn=bowl_depth)
        lens = project_patch("hl_lens", bvh, plane, 24, 10, Y, 0.004, "lens",
                             depth_fn=lambda u, v: 0.003 * math.sin(math.pi * u) * math.sin(math.pi * v))
        add_flange(lens, depth=0.012, shrink=0, matname="lens", direction=Vector((0, 1, 0)))
        bulbs = []
        w = HL_X_OUT - (HL_X_IN_TOP + HL_X_IN_BOT) / 2
        for (bu, bv, rx, ry, dep) in bowls:
            o = plane(bu, bv)
            hit, n, _, _ = bvh.ray_cast(o, Y)
            c = hit + n * (-0.010 - dep * 0.55)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.010 if rx > 0.06 else 0.008, location=c, segments=16, ring_count=8)
            bulb = bpy.context.active_object
            bulb.data.materials.append(MATS["chrome"])
            cap = cylinder("bulbcap", (0, 0, 0), 0.011 if rx > 0.06 else 0.009, 0.006, "y", "chrome", 16)
            cap.location = c + n * 0.008
            apply_tf(cap)
            bulbs += [bulb, cap]
        # bezel: black frame round the lens (the body is cut away inside it)
        bez = project_patch("hl_bezel", bvh, lambda u, v, side=side: plane(u, v, side, 0.008), 26, 10, Y, 0.002, "trim")
        delete_faces(bez, lambda c, n, side=side: HL_X_IN_TOP + 0.006 < abs(c.x) < HL_X_OUT - 0.006 and
                     Z(HL_H[0] + 0.007) < c.z < Z(HL_H[1] - 0.007))
        parts["headlight_" + sfx] = join([refl, lens, bez] + bulbs, "headlight_" + sfx)

        # ---- indicator, wraps round the corner
        def iplane(u, v, side=side):
            x = IND_X[0] + (IND_X[1] - IND_X[0]) * u
            h = HL_H[0] + 0.003 + (HL_H[1] - HL_H[0] - 0.006) * v
            p, nn = outline_pt(side * x, h)
            return p + nn * 0.4 + Vector((0, 0, Z(h)))

        def idir(u, v, side=side):
            x = IND_X[0] + (IND_X[1] - IND_X[0]) * u
            h = HL_H[0] + 0.003 + (HL_H[1] - HL_H[0] - 0.006) * v
            return -outline_pt(side * x, h)[1]

        ind = project_patch("indicator_" + sfx + "f", bvh, iplane, 14, 6, idir, 0.006, "lights",
                            uv_fn=lambda u, v, side=side: TX.atlas_uv("amber", u if side > 0 else 1 - u, v))
        add_flange(ind, depth=0.006, shrink=0, matname="trim", direction=outline_pt(side * 0.70, 0.72)[1])
        parts["indicator_" + sfx + "f"] = ind

    # ---- grille: black recess panel + slats + roundel badge
    def gplane(u, v, pad=0.0):
        h = HL_H[0] - pad + (HL_H[1] - HL_H[0] + 2 * pad) * v
        w = GR_BOT + (GR_TOP - GR_BOT) * v + pad
        return -w + 2 * w * u, h

    panel = front_patch("grille", gplane, 40, 10, 0.006, "trim")
    frame = front_patch("grille_frame", lambda u, v: gplane(u, v, 0.008), 40, 10, 0.0075, "gloss")
    # cut the frame's middle away -> keep a border ring
    delete_faces(frame, lambda c, n: abs(c.x) < GR_BOT + 0.02 * (c.z - Z(HL_H[0])) / 0.15 - 0.0 and
                 Z(HL_H[0] + 0.006) < c.z < Z(HL_H[1] - 0.006))
    objs = [panel, frame]
    for k in range(5):
        h = HL_H[0] + 0.020 + k * 0.024
        w = GR_BOT + (GR_TOP - GR_BOT) * (h - HL_H[0]) / (HL_H[1] - HL_H[0]) - 0.012

        def sp(u, v, h=h, w=w):
            return -w + 2 * w * u, h - 0.007 + 0.014 * v

        s = front_patch("gslat", sp, 16, 1, 0.016, "gloss")
        add_flange(s, depth=0.013, shrink=0, matname="gloss", direction=Vector((0, 1, 0)))
        objs.append(s)
    # roundel badge
    by = nose_y(0.722) + 0.024
    bpy.ops.mesh.primitive_torus_add(major_radius=0.042, minor_radius=0.0055, major_segments=40, minor_segments=8,
                                     location=(0, by, Z(0.722)), rotation=(math.pi / 2 - 0.12, 0, 0))
    ring = bpy.context.active_object
    ring.data.materials.append(MATS["badge"])
    disc = placed(cylinder("badge_disc", (0, 0, 0), 0.038, 0.006, "y", "gloss", 32), (0, by - 0.002, Z(0.722)), (-0.12, 0, 0))
    txt = text_mesh("badge_txt", "BF", 0.045, (0, by + 0.002, Z(0.7215)), (math.pi / 2 - 0.12, 0, math.pi), 0.003, "badge")
    txt.rotation_euler = (0, 0, 0)
    objs += [ring, disc, txt]
    parts["chassis_extra"].append(join(objs, "grille"))

    # ---- side repeaters on the front wings
    for side in (1, -1):
        y0, h0 = 1.005, 0.745

        def rp(u, v, side=side):
            a = 2 * math.pi * u
            return Vector((side * 1.2, y0 + 0.028 * math.cos(a) * v, Z(h0 + 0.011 * math.sin(a) * v)))

        rep = project_patch("siderep", bvh, rp, 16, 2, Vector((-side, 0, 0)), 0.004, "lights",
                            uv_fn=lambda u, v: TX.atlas_uv("amber", 0.5 + 0.45 * v * math.cos(2 * math.pi * u),
                                                            0.5 + 0.45 * v * math.sin(2 * math.pi * u)))
        parts["chassis_extra"].append(rep)


# ---------------------------------------------------------------- rear lights
# real 9K tail: one tall lamp, red tail/brake on top, amber indicator, clear reversing lamp at the bottom
TL_SEGS = [("taillight_{s}", "red", 0.86, 1.035), ("brakelight_{s}", "red", 0.735, 0.86),
           ("indicator_{s}r", "amber", 0.645, 0.735), ("reversinglight_{s}", "clear", 0.555, 0.645)]

def build_rear_lights(parts, bvh):
    x0 = REAR_DOOR_W + 0.012
    xc = W_SIDE - TAIL_R
    amax = math.radians(75)
    L1 = xc - x0
    L2 = TAIL_R * amax
    for side, s in ((1, "r"), (-1, "l")):
        def target(u, h, side=side):
            sarc = u * (L1 + L2)
            if sarc <= L1:
                p = Vector((x0 + sarc, TAIL_Y - 0.03, Z(h)))
                d = Vector((0, 1, 0))
            else:
                a = (sarc - L1) / TAIL_R
                p = Vector((xc + TAIL_R * math.sin(a), TAIL_Y + TAIL_R - TAIL_R * math.cos(a), Z(h)))
                d = Vector((-math.sin(a), math.cos(a), 0))
            p.x *= side
            d.x *= side
            return p, d

        for nm, region, h0, h1 in TL_SEGS:
            name = nm.format(s=s)

            def plane(u, v, h0=h0, h1=h1):
                p, d = target(u, h0 + 0.003 + (h1 - h0 - 0.006) * v)
                return p - d * 0.4

            def dirn(u, v, h0=h0, h1=h1):
                return target(u, h0 + (h1 - h0) * v)[1]

            def depth(u, v):
                return 0.006 * math.sin(math.pi * min(max(v, 0), 1)) ** 0.5

            ob = project_patch(name, bvh, plane, 14, 6, dirn, 0.014, "lights", depth_fn=depth,
                               uv_fn=lambda u, v, side=side, region=region: TX.atlas_uv(region, u if side > 0 else 1 - u, v))
            add_flange(ob, depth=0.014, shrink=0, matname="lights", direction=Vector((0, -1, 0)))
            parts[name] = ob
        # black housing behind the lamps
        def hplane(u, v):
            p, d = target(u * 1.03 - 0.015, 0.548 + (1.042 - 0.548) * v)
            return p - d * 0.4

        hs = project_patch("tl_housing", bvh, hplane, 14, 8, lambda u, v: target(u, 0.8)[1], 0.008, "trim")
        add_flange(hs, depth=0.008, shrink=0, matname="trim", direction=Vector((0, -1, 0)))
        parts["chassis_extra"].append(hs)


# ---------------------------------------------------------------- side details
def build_side_details(parts, bvh_lower, bvh_box):
    for side, sd in ((1, "pside"), (-1, "dside")):
        # rubbing strip, split at the panel lines
        def strip(name, y0, y1, bvh, h0=0.588, h1=0.622):
            def plane(u, v):
                return Vector((side * 1.3, y0 + (y1 - y0) * u, Z(h0 + (h1 - h0) * v)))

            def depth(u, v):
                taper = smoothstep(0, 0.04, u) * smoothstep(1, 0.96, u) if (y0 - y1) > 0.3 else 1.0
                return (0.004 + 0.007 * math.sin(math.pi * v) ** 0.7) * (0.3 + 0.7 * taper)

            ob = project_patch(name, bvh, plane, 60, 4, Vector((-side, 0, 0)), 0.0, "trim", depth_fn=depth)
            return ob

        parts["strip_" + sd] = strip("rubstrip", DOOR_F - 0.008, DOOR_R + 0.008, bvh_lower)
        parts["chassis_extra"].append(strip("rubstrip", DOOR_R - 0.010, -0.985, bvh_box))

        # pull handle near the rear of the door + lock
        hy, hh = DOOR_R + 0.19, 0.835
        bowl = project_patch("handle_recess", bvh_lower,
                             lambda u, v: Vector((side * 1.3, hy - 0.07 + 0.14 * u, Z(hh - 0.022 + 0.044 * v))),
                             8, 3, Vector((-side, 0, 0)), 0.0015, "trim")
        grip = rbox("handle", side * 0.805, hy, Z(hh), 0.022, 0.125, 0.026, "trim", bevel=0.009, segs=3)
        lock = cylinder("lock", (side * 0.806, hy + 0.105, Z(hh + 0.002)), 0.011, 0.012, "x", "chrome", 16)
        parts["handle_" + sd + "_f"] = join([bowl, grip, lock], "handle_" + sd + "_f")

        # mirror: sail + arm + housing + glass
        mx = side * 0.80
        sail = rbox("mirror_sail", side * 0.765, 0.815, Z(1.035), 0.03, 0.12, 0.08, "trim", bevel=0.012, segs=2)
        arm = rbox("mirror_arm", side * 0.83, 0.80, Z(1.06), 0.10, 0.05, 0.035, "trim", bevel=0.012, segs=2)
        # housing: domed pod facing forward, flat glass face to the rear, narrowing toward the door
        hx, hy0, hz = side * 0.93, 0.776, Z(1.08)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0, location=(0, 0, 0))
        house = bpy.context.active_object
        house.name = "mirror_head"
        house.data.materials.append(MATS["trim"])
        for v in house.data.vertices:
            x, y, z = v.co
            x = math.copysign(abs(x) ** 0.55, x)    # superellipsoid: rounded-rectangle section, domed back
            z = math.copysign(abs(z) ** 0.55, z)
            y = max(y, -0.45)                       # flat face toward the driver
            t = (1 - side * x) / 2                  # 0 at the outer end, 1 at the door end
            zs = 1.0 - 0.28 * t ** 2
            v.co = Vector((hx + x * 0.10, hy0 + y * 0.068, hz + z * 0.078 * zs))
        glass = rbox("mirror_glass", hx, hy0 - 0.068 * 0.45 - 0.002, hz, 0.168, 0.004, 0.118, "chrome", bevel=0.035, segs=4)
        parts["mirror_" + sd] = join([sail, arm, house, glass], "mirror_" + sd)


def build_cowl_and_wipers(parts):
    objs = []
    # wipers resting at the base of the windscreen
    for x0, ln, ang in ((-0.62, 0.56, 4), (0.02, 0.50, 4)):
        y = COWL_Y + 0.005
        h = BELT + 0.012
        arm = placed(rbox("wiper", 0, 0, 0, ln, 0.012, 0.010, "gloss", bevel=0.003, segs=1),
                     (x0 + ln / 2, y, Z(h)), (math.radians(-28), 0, math.radians(ang)))
        blade = placed(rbox("blade", 0, 0.012, 0.004, ln * 0.95, 0.008, 0.016, "rubber", bevel=0.002, segs=1),
                       (x0 + ln / 2 + 0.02, y, Z(h)), (math.radians(-28), 0, math.radians(ang)))
        piv = cylinder("wpiv", (x0 + 0.02, y - 0.02, Z(h - 0.005)), 0.016, 0.02, "z", "gloss", 16)
        objs += [arm, blade, piv]
    # roof aerial at the front of the cab roof
    ay = WS_TOP_Y - 0.06
    base = rbox("aerial_base", -0.12, ay, Z(ROOF + 0.006), 0.04, 0.07, 0.022, "gloss", bevel=0.01, segs=2)
    mast = placed(cylinder("aerial", (0, 0, 0), 0.0035, 0.42, "y", "gloss", 8),
                  (-0.12, ay - 0.185, Z(ROOF + 0.006) + 0.10), (math.radians(-28), 0, 0))
    objs += [base, mast]
    parts["chassis_extra"].append(join(objs, "wipers"))


def build_bonnet_vent(parts, bvh):
    objs = []
    y0, y1, w = 1.165, 1.215, 0.27
    base = project_patch("hoodvent", bvh, lambda u, v: Vector((-w + 2 * w * u, y0 + (y1 - y0) * v, Z(1.4))), 16, 3,
                         Vector((0, 0, -1)), 0.0015, "trim")
    objs.append(base)
    for k in range(5):
        yy = y0 + 0.006 + k * 0.0095

        def sp(u, v, yy=yy):
            return Vector((-w + 0.008 + (2 * w - 0.016) * u, yy + 0.0045 * v, Z(1.4)))

        s = project_patch("vslat", bvh, sp, 16, 1, Vector((0, 0, -1)), 0.004, "gloss")
        add_flange(s, depth=0.003, shrink=0, matname="gloss", direction=Vector((0, 0, 1)))
        objs.append(s)
    parts["bonnet_extra"] = [join(objs, "hoodvent")]


# ---------------------------------------------------------------- rear details
def build_rear_details(parts):
    yb = TAIL_Y - 0.022
    sx = REAR_SPLIT_X
    pc = (-REAR_DOOR_W + sx) / 2  # centre of the wide door
    # BF roundel beside the handle on the wide door, KADDI script on the narrow door, engine badge lower left
    bpy.ops.mesh.primitive_torus_add(major_radius=0.04, minor_radius=0.005, major_segments=40, minor_segments=8,
                                     location=(sx - 0.14, yb - 0.002, Z(0.975)), rotation=(math.pi / 2, 0, 0))
    ring = bpy.context.active_object
    ring.data.materials.append(MATS["badge"])
    txt = text_mesh("rbadge", "BF", 0.042, (sx - 0.14, yb - 0.003, Z(0.9745)), (math.pi / 2, 0, 0), 0.003, "badge")
    kad = text_mesh("kaddi", "Kaddi", 0.07, ((sx + REAR_DOOR_W) / 2 + 0.03, yb - 0.002, Z(1.03)), (math.pi / 2, 0, 0), 0.002, "badge")
    eng = text_mesh("rbadge_eng", "1.9 D", 0.035, (pc - 0.20, yb - 0.002, Z(0.86)), (math.pi / 2, 0, 0), 0.002, "badge")
    parts["rdoor_l_extra"] = [ring, txt, eng]
    parts["rdoor_r_extra"] = [kad]
    # handle + lock on the wide door, at the split
    parts["rdoor_l_extra"].append(rbox("rhandle_bezel", sx - 0.045, yb - 0.002, Z(1.02), 0.05, 0.012, 0.15, "gloss", bevel=0.01))
    parts["rdoor_l_extra"].append(rbox("rhandle", sx - 0.045, yb - 0.008, Z(1.00), 0.032, 0.02, 0.10, "chrome", bevel=0.008))
    parts["rdoor_l_extra"].append(cylinder("rlock", (sx - 0.045, yb - 0.012, Z(1.075)), 0.011, 0.012, "y", "chrome", 16))
    # rear wiper: pivot just under the wide door glass, parked leftwards along its bottom edge
    piv = (pc + 0.07, yb - 0.006, Z(1.05))
    wl = [cylinder("rwpiv", piv, 0.016, 0.02, "y", "gloss", 16),
          placed(rbox("rwarm", 0, 0, 0, 0.33, 0.010, 0.012, "gloss", bevel=0.003, segs=1),
                 (piv[0] - 0.16, piv[1] - 0.006, piv[2] + 0.028), (0, math.radians(10), 0)),
          rbox("rwblade", piv[0] - 0.20, piv[1] - 0.002, Z(1.105), 0.38, 0.008, 0.016, "rubber", bevel=0.002, segs=1)]
    parts["rdoor_l_extra"] += wl
    # plate in the recess of the wide door, lamp strip above it
    parts["plate_r"] = rbox("plate_r", pc, yb + 0.002 + 0.009, Z(0.685), 0.52, 0.004, 0.11, "plate")
    parts["rdoor_l_extra"].append(rbox("rplateholder", pc, yb + 0.006 + 0.009, Z(0.685), 0.54, 0.008, 0.125, "trim", bevel=0.004))
    parts["rdoor_l_extra"].append(rbox("platelamp", pc, yb - 0.004, Z(0.80), 0.30, 0.02, 0.022, "trim", bevel=0.006))
    for dx in (-0.07, 0.07):
        parts["rdoor_l_extra"].append(rbox("platelamp_lens", pc + dx, yb - 0.004, Z(0.789), 0.05, 0.012, 0.004, "white"))
    # hinges (on doors and pillars)
    for side in (1, -1):
        for h in (1.13, 1.56):  # above the lamps, which sit on the pillars
            hb = rbox("hinge", side * (REAR_DOOR_W + 0.012), yb - 0.008, Z(h), 0.05, 0.025, 0.10, "trim", bevel=0.006)
            parts["chassis_extra"].append(hb)
    # exhaust
    ex = placed(cylinder("exhaust", (0, 0, 0), 0.024, 0.30, "y", "steel", 20), (0.42, TAIL_Y - 0.03, Z(0.255)), (math.radians(-4), 0, 0))
    tip = cylinder("exhaust_in", (0.42, TAIL_Y - 0.175, Z(0.25)), 0.019, 0.02, "y", "underbody", 20)
    parts["chassis_extra"] += [ex, tip]


# ---------------------------------------------------------------- wheels
def build_wheel(name, x, y, side):
    w = WHEEL_W / 2
    R = WHEEL_R
    rr = 0.19
    # tyre (radius, axial) inner bead -> outer bead, with tread grooves
    tyre = [(rr, -w + 0.012), (rr + 0.014, -w + 0.002), (0.236, -w - 0.006), (0.262, -w - 0.004),
            (0.278, -w + 0.008), (R - 0.004, -w + 0.02), (R, -w + 0.034),
            (R, -0.040), (R - 0.008, -0.038), (R - 0.008, -0.030), (R, -0.028),
            (R, -0.004), (R - 0.008, -0.002), (R - 0.008, 0.006), (R, 0.008),
            (R, 0.030), (R - 0.008, 0.032), (R - 0.008, 0.040), (R, 0.042),
            (R, w - 0.034), (R - 0.004, w - 0.02), (0.278, w - 0.008), (0.262, w + 0.004), (0.236, w + 0.006),
            (rr + 0.014, w - 0.002), (rr, w - 0.012)]
    segs = 72
    t = lathe(name + "_tyre", tyre, segs, ["rubber"])
    # tread blocks on the shoulders
    for v in t.data.vertices:
        r = math.hypot(v.co.y, v.co.z)
        if r > R - 0.0005 and abs(v.co.x) > 0.042:
            a = math.atan2(v.co.z, v.co.y)
            k = int(round((a / (2 * math.pi)) * segs)) + (1 if v.co.x > 0 else 0)
            if k % 2 == 0:
                v.co.y *= (R - 0.005) / r
                v.co.z *= (R - 0.005) / r
    # painted steel wheel: rim lip, flat dish, domed centre cap
    face = w - 0.030
    rim = [(rr, w - 0.012), (rr - 0.003, w - 0.002), (rr - 0.011, w - 0.001), (rr - 0.016, w - 0.010),
           (0.166, face + 0.006), (0.152, face), (0.076, face), (0.071, face + 0.003), (0.067, face + 0.012),
           (0.062, face + 0.014), (0.0, face + 0.014)]
    rm = lathe(name + "_rim", rim, 64, ["hubcap"])
    solidify(rm, 0.003)
    objs = [t]
    # 8 trapezoid ventilation holes cut right through the dish
    r0, r1 = 0.090, 0.143
    for i in range(8):
        ac = 2 * math.pi * (i + 0.5) / 8
        ring = []
        n = 28
        for k in range(n):
            tt = 2 * math.pi * k / n
            c, sn = math.cos(tt), math.sin(tt)
            u = math.copysign(abs(c) ** 0.5, c)
            v = math.copysign(abs(sn) ** 0.5, sn)
            r = (r0 + r1) / 2 + (r1 - r0) / 2 * u
            half = math.radians(7.5 + 4.5 * (r - r0) / (r1 - r0))
            a = ac + half * v
            ring.append((r * math.cos(a), r * math.sin(a)))
        verts = [(face - 0.03, a, b) for (a, b) in ring] + [(face + 0.03, a, b) for (a, b) in ring]
        faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
        faces += [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
        cut = mesh_obj("holecut", verts, faces, "underbody")
        fix_normals(cut)
        boolean(rm, cut)
    set_face_mat(rm, lambda c, n: r0 - 0.004 < math.hypot(c.y, c.z) < r1 + 0.004 and abs(n.x) < 0.5, "steel")
    objs.append(rm)
    # rim barrel, brake disc and hub seen through the holes
    barrel = lathe(name + "_barrel", [(rr - 0.004, -w + 0.012), (rr - 0.006, face - 0.003)], 48, ["steel"])
    for p in barrel.data.polygons:
        p.flip()
    disc = cylinder("disc", (face - 0.035, 0, 0), 0.118, 0.018, "x", "steel", 48)
    hat = cylinder("dischat", (face - 0.020, 0, 0), 0.068, 0.022, "x", "steel", 32)
    hub = cylinder("hub", (face - 0.05, 0, 0), 0.055, 0.04, "x", "underbody", 24)
    objs += [barrel, disc, hat, hub]
    # inner dark disc so the wheel never looks hollow
    d = mesh_obj("wdisc", [(-w + 0.02, rr * math.cos(2 * math.pi * k / 32), rr * math.sin(2 * math.pi * k / 32)) for k in range(32)],
                 [tuple(range(32))], "underbody")
    objs.append(d)
    # small black centre cap and 4 lug bolts (100 mm PCD) on the raised hub boss
    hf = face + 0.014
    objs.append(lathe("wcap", [(0.034, hf), (0.035, hf + 0.006), (0.031, hf + 0.013), (0.018, hf + 0.016), (0.0, hf + 0.0165)],
                      32, ["gloss"]))
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        cy, cz = 0.050 * math.cos(a), 0.050 * math.sin(a)
        objs.append(cylinder("lugw", (hf + 0.002, cy, cz), 0.0105, 0.004, "x", "steel", 16))
        objs.append(cylinder("lug", (hf + 0.009, cy, cz), 0.0085, 0.011, "x", "steel", 6))
    objs.append(cylinder("valve", (face + 0.010, 0.0, -0.160), 0.0042, 0.022, "x", "rubber", 10))
    # BF centre cap logo
    logo = text_mesh("wlogo", "BF", 0.022, (hf + 0.0168, 0, 0), (math.pi / 2, 0, math.pi / 2), 0.0010, "badge")
    if side < 0:  # pre-mirror so the X mirror below leaves the logo reading the right way round
        for v in logo.data.vertices:
            v.co.y = -v.co.y
        for p in logo.data.polygons:
            p.flip()
    objs.append(logo)
    ob = join(objs, name)
    smooth(ob, 50)
    if side < 0:
        ob.scale.x = -1
        apply_tf(ob)
    ob.location = (x, y, WHEEL_Z)
    return ob


# ---------------------------------------------------------------- interior
def build_small_details(parts, bvh):
    objs = []
    # fuel filler flap, pside rear quarter: shut-line ring + flush lid
    fy, fh, fr = -1.84, 0.90, 0.062
    def ring_plane(r):
        return lambda u, v: Vector((1.3, fy + r * math.cos(2 * math.pi * u) * (0.6 + 0.4 * v),
                                    Z(fh) + r * math.sin(2 * math.pi * u) * (0.6 + 0.4 * v)))
    gap = project_patch("fuel_gap", bvh, lambda u, v: Vector((1.3, fy + (fr + 0.004) * math.cos(2 * math.pi * u) * (0.9 + 0.1 * v),
                        Z(fh) + (fr + 0.004) * math.sin(2 * math.pi * u) * (0.9 + 0.1 * v))),
                        32, 1, Vector((-1, 0, 0)), 0.0006, "rubber")
    lid = project_patch("fuel_lid", bvh, lambda u, v: Vector((1.3, fy + fr * (2 * u - 1), Z(fh) + fr * (2 * v - 1))),
                        16, 16, Vector((-1, 0, 0)), 0.0012, "paint")
    bm = bmesh.new()
    bm.from_mesh(lid.data)
    dead = [f for f in bm.faces if math.hypot(f.calc_center_median().y - fy, f.calc_center_median().z - Z(fh)) > fr]
    bmesh.ops.delete(bm, geom=dead, context="FACES")
    bm.to_mesh(lid.data)
    bm.free()
    objs += [gap, lid]
    # bonnet washer jets
    for side in (1, -1):
        hit, n, _, _ = bvh.ray_cast(Vector((side * 0.24, BONNET_R + 0.05, 5)), Vector((0, 0, -1)))
        if hit:
            j = rbox("washer_jet", side * 0.24, hit.y, hit.z + 0.006, 0.016, 0.026, 0.012, "gloss", bevel=0.005, segs=2)
            parts["bonnet_extra"].append(j)
    parts["chassis_extra"].append(join(objs, "small_details"))


BOX_WIN_INSET = 0.05  # window opening inside each pressed box-side panel


def _sq_perim(t):
    """t in 0..1 round the unit square's boundary -> (u, v) for squircle()."""
    k, f = divmod((t % 1.0) * 4, 1.0)
    return [(f, 0.0), (1.0, f), (1 - f, 1.0), (0.0, 1 - f)][int(k)]


def build_box_windows(parts, bvh, lower):
    """Box-side window styles (van).  The chassis gets real openings with clear glass and rubber seals;
    extra_1 = painted plugs filling them (the plain panel van, required at spawn), extra_2 = blacked-out
    privacy panels.  Both extras off = windowed Kombi look."""
    chassis, plug, black = [], [], []
    N = 6.0
    for side in (1, -1):
        X = Vector((-side, 0, 0))
        for (ya, yb, h0, h1) in BOX_PANELS:
            cy, ch = (ya + yb) / 2, (h0 + h1) / 2
            hy, hh = abs(ya - yb) / 2 - BOX_WIN_INSET, (h1 - h0) / 2 - BOX_WIN_INSET

            def fill(grow, hmin=0.0, cy=cy, ch=ch, hy=hy, hh=hh, side=side):
                def f(u, v):
                    x, y = squircle(u, v, N)
                    return Vector((side * 1.3, cy + x * (hy + grow), Z(max(ch + y * (hh + grow), hmin))))
                return f

            def ring(g0, g1, cy=cy, ch=ch, hy=hy, hh=hh, side=side):
                def f(u, v):
                    x, y = squircle(*_sq_perim(u), N)
                    g = g0 + (g1 - g0) * v
                    return Vector((side * 1.3, cy + x * (hy + g), Z(ch + y * (hh + g))))
                return f

            # always there: glass set a little inside the skin (+ an inward copy, culling), rubber seal lip
            chassis.append(project_patch("boxwin_glass", bvh, fill(0.004), 24, 12, X, -0.006, "glass"))
            gi = project_patch("boxwin_glass_in", bvh, fill(0.004), 12, 6, X, -0.009, "glass")
            orient_faces(gi, lambda c, side=side: Vector((-side, 0, 0)))
            chassis.append(gi)
            chassis.append(project_patch("boxwin_seal", bvh, ring(-0.006, 0.016), 96, 2, X, 0.0016, "rubber"))
            # extra_1: painted plug over opening + seal, with a lining-side face for the cargo area
            plug.append(project_patch("boxwin_plug", bvh, fill(0.022), 24, 12, X, 0.0032, "paint"))
            pin = project_patch("boxwin_plug_in", bvh, fill(0.035, 1.168), 12, 6, X, -0.0145, "shut")
            orient_faces(pin, lambda c, side=side: Vector((-side, 0, 0)))
            plug.append(pin)
            # extra_2: blacked-out panel in its own seal, opaque from inside too
            black.append(project_patch("boxwin_black", bvh, fill(0.006), 24, 12, X, 0.0045, "gloss"))
            black.append(project_patch("boxwin_bseal", bvh, ring(0.0, 0.02), 96, 2, X, 0.0058, "rubber"))
            bin_ = project_patch("boxwin_black_in", bvh, fill(0.035, 1.168), 12, 6, X, -0.015, "gloss")
            orient_faces(bin_, lambda c, side=side: Vector((-side, 0, 0)))
            black.append(bin_)

            # cut the opening (prism of the same superellipse)
            bm = bmesh.new()
            M = 64
            rings = []
            for xx in (0.70, 0.95):
                rings.append([bm.verts.new((side * xx, cy + x * hy, Z(ch + y * hh)))
                              for x, y in (squircle(*_sq_perim(i / M), N) for i in range(M))])
            for i in range(M):
                j = (i + 1) % M
                bm.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
            bm.faces.new(rings[0])
            bm.faces.new(list(reversed(rings[1])))
            me = bpy.data.meshes.new("win_cutter")
            bm.to_mesh(me)
            bm.free()
            cutter = G.link(bpy.data.objects.new("win_cutter", me))
            fix_normals(cutter)
            boolean(lower, cutter)
            # the exact solver on an open shell keeps the cutter's walls + inner cap: drop them, the hole stays

            def cutter_face(c, n, cy=cy, ch=ch, hy=hy, hh=hh, side=side):
                inside = abs(c.y - cy) < hy + 0.004 and abs(c.z - Z(ch)) < hh + 0.004
                return inside and (abs(n.x) < 0.5 or not 0.75 < side * c.x < 0.80)

            delete_faces(lower, cutter_face)
    parts["chassis_extra"].append(join(chassis, "box_windows"))
    join(plug, "extra_1")
    join(black, "extra_2")


def build_door_trim(side):
    """front door card furniture (moves with the door): upper capping, cloth insert, armrest + pull,
    map pocket, speaker, release lever, window crank, lock knob. The card surface is at |x| ~0.775."""
    s = side
    o = [rbox("card_cap", s * 0.768, 0.40, Z(BELT - 0.035), 0.022, 0.96, 0.045, "interior", bevel=0.008),
         rbox("card_cloth", s * 0.774, 0.40, Z(0.70), 0.006, 0.78, 0.20, "seat", bevel=0.004),
         rbox("armrest", s * 0.745, 0.40, Z(0.79), 0.06, 0.34, 0.05, "interior", bevel=0.02, segs=2),
         rbox("pull_cup", s * 0.735, 0.55, Z(0.815), 0.04, 0.07, 0.012, "gloss", bevel=0.005),
         rbox("map_pocket", s * 0.748, 0.42, Z(0.50), 0.035, 0.56, 0.12, "interior", bevel=0.012, segs=2),
         rbox("pocket_lip", s * 0.731, 0.42, Z(0.56), 0.006, 0.54, 0.012, "gloss", bevel=0.003),
         cylinder("speaker", (s * 0.770, 0.74, Z(0.52)), 0.062, 0.012, "x", "trim", 28),
         cylinder("speaker_cone", (s * 0.765, 0.74, Z(0.52)), 0.030, 0.006, "x", "gloss", 20),
         rbox("release_bezel", s * 0.770, 0.66, Z(0.86), 0.01, 0.11, 0.04, "gloss", bevel=0.008),
         rbox("release_lever", s * 0.763, 0.66, Z(0.86), 0.012, 0.075, 0.016, "chrome", bevel=0.005),
         cylinder("crank_base", (s * 0.765, 0.30, Z(0.62)), 0.028, 0.02, "x", "gloss", 16),
         placed(rbox("crank_arm", 0, 0, 0, 0.012, 0.10, 0.016, "gloss", bevel=0.005),
                (s * 0.752, 0.26, Z(0.64)), (math.radians(-25), 0, 0)),
         cylinder("crank_knob", (s * 0.735, 0.22, Z(0.66)), 0.012, 0.04, "x", "gloss", 10),
         cylinder("lock_knob", (s * 0.775, 0.05, Z(BELT + 0.012)), 0.006, 0.05, "z", "gloss", 8)]
    return join(o, "doortrim")


def build_dash_6n():
    """Polo 6N / Caddy 9K dash: arched instrument hood over tacho + speedo (two small gauges and the warning-lamp
    window between), framed centre stack with twin square vents, radio, three heater knobs and a cubby."""
    o = []
    cx, hb, ax, ah = -0.40, 0.90, 0.215, 0.145   # hood centre x, arch base height, half-width, rise
    n = 28
    arch = [(cx + ax * math.cos(math.pi * i / n), hb + ah * math.sin(math.pi * i / n)) for i in range(n + 1)]
    verts, faces = [], []
    for y in (0.655, 0.665, 0.80):  # lip, then the hood running back into the dash top
        verts += [(x, y, Z(h + (0.006 if y < 0.66 else 0.0))) for x, h in arch]
    for r in range(2):
        for i in range(n):
            a, b = r * (n + 1) + i, (r + 1) * (n + 1) + i
            faces.append((a, a + 1, b + 1, b))
    hood = mesh_obj("cluster_hood", verts, faces, "interior")
    orient_faces(hood, lambda c: Vector((c.x - cx, 0, c.z - Z(hb))))
    solidify(hood, 0.012)
    o.append(hood)
    # cluster backing fills the arch, dials sit on it
    back = [(x, 0.7268, Z(hb + (h - hb) * 0.94)) for x, h in arch] + [(cx - ax, 0.7268, Z(0.87)), (cx + ax, 0.7268, Z(0.87))]
    back = [back[-1]] + back[:-2] + [back[-2]]
    face = mesh_obj("cluster_face", back, [tuple(range(len(back)))], "gloss")
    orient_faces(face, lambda c: Vector((0, -1, 0)))
    o.append(face)
    for dx, h, r, kind in ((-0.073, 0.935, 0.048, "tacho"), (0.073, 0.935, 0.048, "speedo"),
                           (-0.026, 0.999, 0.017, "gauges"), (0.026, 0.999, 0.017, "gauges")):
        c = Vector((cx + dx, 0.7245, Z(h)))
        o.append(lamp_disc("dial_face", c, Vector((0, -1, 0)), r, kind, 0.0, 32))
        o.append(lamp_ring("dial_rim", c + Vector((0, -0.001, 0)), Vector((0, -1, 0)), r, r + 0.005, "trim"))
    o.append(rbox("warn_panel", cx, 0.7255, Z(0.927), 0.042, 0.003, 0.055, "trim", bevel=0.004))
    for k in range(3):  # warning lamp dots
        o.append(rbox("warn_lamp", cx, 0.7238, Z(0.912 + 0.016 * k), 0.012, 0.002, 0.007, ("red", "yellow", "grey")[k]))
    # light switch left of the hood, hazard switch right of it
    o.append(cylinder("light_sw", (-0.66, 0.726, Z(0.80)), 0.026, 0.008, "y", "gloss", 24))
    o.append(rbox("light_knob", -0.66, 0.717, Z(0.80), 0.036, 0.014, 0.010, "trim", bevel=0.004))
    o.append(rbox("hazard", -0.155, 0.722, Z(0.90), 0.026, 0.014, 0.026, "red", bevel=0.004))
    # centre stack
    yf = 0.682
    o.append(rbox("stack_bezel", 0, yf + 0.016, Z(0.775), 0.27, 0.032, 0.34, "interior", bevel=0.016, segs=2))
    o.append(rbox("stack_fill", 0, 0.80, Z(0.665), 0.25, 0.20, 0.12, "interior"))
    for sx in (-1, 1):  # twin square vents with louvres
        x = sx * 0.049
        o.append(rbox("cvent_frame", x, yf - 0.002, Z(0.885), 0.088, 0.006, 0.07, "gloss", bevel=0.006))
        o.append(rbox("cvent_hole", x, yf - 0.004, Z(0.885), 0.074, 0.004, 0.056, "trim"))
        for k in range(4):
            o.append(rbox("cvent_v", x - 0.027 + k * 0.018, yf - 0.009, Z(0.885), 0.003, 0.008, 0.052, "gloss"))
        for k in range(3):
            o.append(rbox("cvent_h", x, yf - 0.013, Z(0.866 + k * 0.019), 0.07, 0.008, 0.003, "gloss"))
        o.append(rbox("cvent_tab", x, yf - 0.019, Z(0.885), 0.012, 0.008, 0.008, "grey", bevel=0.002))
    # radio
    o.append(rbox("radio", 0, yf - 0.002, Z(0.80), 0.19, 0.006, 0.058, "gloss", bevel=0.004))
    o.append(rbox("radio_display", 0.012, yf - 0.006, Z(0.812), 0.07, 0.003, 0.016, "red"))
    o.append(rbox("radio_slot", 0.012, yf - 0.006, Z(0.789), 0.09, 0.003, 0.006, "trim"))
    for k in range(4):
        o.append(rbox("radio_btn", -0.06 + k * 0.024 + (0.1 if k > 1 else 0), yf - 0.007, Z(0.78), 0.018, 0.004, 0.009, "grey", bevel=0.002))
    for x in (-0.074, 0.074):
        o.append(cylinder("radio_knob", (x, yf - 0.012, Z(0.81)), 0.010, 0.016, "y", "trim", 14))
    # heater controls
    o.append(rbox("heater_panel", 0, yf - 0.002, Z(0.715), 0.21, 0.006, 0.078, "gloss", bevel=0.005))
    for k, x in enumerate((-0.066, 0.0, 0.066)):
        o.append(cylinder("heater_knob", (x, yf - 0.014, Z(0.715)), 0.023, 0.022, "y", "trim", 20))
        o.append(cylinder("heater_cap", (x, yf - 0.026, Z(0.715)), 0.017, 0.004, "y", "gloss", 20))
        o.append(placed(rbox("knob_mark", 0, 0, 0, 0.003, 0.004, 0.016, "white"),
                        (x, yf - 0.0285, Z(0.715)), (0, math.radians(-40 + 40 * k), 0)))
        for t in (-1, 0, 1):  # scale marks round each knob
            a = math.radians(90 + 60 * t)
            o.append(rbox("heat_tick", x + 0.031 * math.cos(a), yf - 0.006, Z(0.715 + 0.031 * math.sin(a)), 0.004, 0.002, 0.004,
                          ("white", "white", "red")[t + 1] if k == 0 else "white"))
    o.append(rbox("cubby", 0, yf - 0.002, Z(0.64), 0.18, 0.006, 0.05, "trim", bevel=0.006))
    return o


def superellipsoid(name, c, r, e, material, segs=24, rings=12, shape=None):
    """rounded-box blob: half sizes r=(rx, ry, rz), exponent e (<1 boxier); shape(local unit co) -> offset Vector."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=rings, radius=1.0, location=(0, 0, 0))
    ob = bpy.context.active_object
    ob.name = name
    ob.data.materials.append(MATS[material])
    for v in ob.data.vertices:
        u = Vector([math.copysign(abs(k) ** e, k) for k in v.co])
        d = shape(u) if shape else Vector()
        v.co = Vector((c[0] + u.x * r[0] + d.x, c[1] + u.y * r[1] + d.y, c[2] + u.z * r[2] + d.z))
    return ob


def build_seat(sx, dy):
    """6N-style front seat: sculpted cushion with thigh roll, dished backrest with side bolsters, headrest on posts."""
    o = []
    # cushion: front edge rolls up, centre dished, side bolsters
    o.append(superellipsoid("seat_base", (sx, 0.10 + dy, Z(0.50)), (0.25, 0.25, 0.065), 0.45, "seat",
                            shape=lambda u: Vector((0, 0, (0.018 * max(u.y, 0) ** 3 - 0.012 * (1 - u.x * u.x) + 0.012 * u.x ** 6)
                                                    * max(u.z, 0)))))
    # backrest, raked back 10 deg: concave front between bolsters, rounded shoulders
    def back_shape(u):  # seat faces +y: dish the front face, bolsters stand forward at the sides
        f = max(u.y, 0.0)
        return Vector((0, (-0.024 * (1 - u.x ** 2) + 0.03 * u.x ** 8) * f, 0))

    back = superellipsoid("seat_back", (0, 0, 0), (0.24, 0.065, 0.31), 0.45, "seat", shape=back_shape)
    back.rotation_euler = (math.radians(-10), 0, 0)
    back.location = (sx, -0.17 + dy, Z(0.84))
    apply_tf(back)
    o.append(back)
    hr = superellipsoid("headrest", (sx, -0.215 + dy, Z(1.25)), (0.13, 0.045, 0.085), 0.5, "seat")
    o.append(hr)
    for px in (-0.07, 0.07):
        o.append(cylinder("hr_post", (sx + px, -0.205 + dy, Z(1.16)), 0.0055, 0.08, "z", "chrome", 10))
    return o


def build_interior(parts):
    objs = []
    objs.append(rbox("floor", 0, 0.42, Z(0.34), 1.52, 1.20, 0.02, "interior"))
    # footwell front wall + toe board (else the green firewall shows under the dash)
    objs.append(rbox("footwell", 0, 1.0, Z(0.53), 1.40, 0.02, 0.38, "interior"))
    objs.append(placed(rbox("toeboard", 0, 0, 0, 1.40, 0.20, 0.015, "interior"), (0, 0.93, Z(0.40)), (math.radians(40), 0, 0)))
    # dashboard: main body, top pad, instrument binnacle, centre stack
    dash = rbox("dash", 0, 0.88, Z(0.82), 1.48, 0.30, 0.22, "interior", bevel=0.05, segs=3)
    objs.append(dash)
    objs.append(rbox("dash_top", 0, 0.93, Z(0.955), 1.42, 0.22, 0.04, "interior", bevel=0.018, segs=2))
    objs += build_dash_6n()
    for x in (-0.62, 0.62):
        objs.append(cylinder("vent", (x, 0.735, Z(0.88)), 0.035, 0.01, "y", "gloss", 16))
        for dz in (-0.016, 0.0, 0.016):  # louvre slats
            objs.append(rbox("vent_slat", x, 0.728, Z(0.88 + dz), 0.058, 0.012, 0.004, "trim", bevel=0.0015, segs=1))
    # glovebox lid + latch on the passenger side
    objs.append(rbox("glovebox", 0.38, 0.729, Z(0.80), 0.42, 0.008, 0.13, "interior", bevel=0.01, segs=2))
    objs.append(rbox("glove_latch", 0.38, 0.723, Z(0.845), 0.06, 0.008, 0.015, "chrome", bevel=0.003))
    # switches either side of the cluster, hazard switch, demister slots
    for x in (-0.60, -0.55):
        objs.append(rbox("switch", x, 0.733, Z(0.80), 0.035, 0.012, 0.022, "gloss", bevel=0.004))
    for x in (-0.42, 0.42):
        objs.append(rbox("demist", x, 1.0, Z(0.977), 0.30, 0.05, 0.004, "trim"))
    # steering column shroud, stalks, ignition key
    objs.append(placed(rbox("col_shroud", 0, 0, 0, 0.10, 0.16, 0.09, "interior", bevel=0.025, segs=2),
                       (-0.40, 0.69, Z(0.85)), (math.radians(28), 0, 0)))
    for sx, ang in ((-1, 12), (1, -12)):
        objs.append(placed(rbox("stalk", 0, 0, 0, 0.13, 0.014, 0.014, "gloss", bevel=0.005),
                           (-0.40 + sx * 0.10, 0.665, Z(0.88)), (0, 0, math.radians(ang))))
    objs.append(cylinder("ignition", (-0.33, 0.68, Z(0.84)), 0.012, 0.02, "x", "chrome", 12))
    objs.append(rbox("key", -0.315, 0.68, Z(0.84), 0.004, 0.028, 0.016, "steel"))
    # footwell mats and the gear gaiter
    for x in (-0.38, 0.38):
        objs.append(rbox("mat", x, 0.60, Z(0.352), 0.48, 0.42, 0.006, "rubber", bevel=0.01))
    objs.append(cylinder("gaiter", (0, 0.50, Z(0.56)), 0.05, 0.03, "z", "trim", 16))
    objs.append(rbox("console", 0, 0.45, Z(0.45), 0.22, 0.40, 0.20, "interior", bevel=0.03, segs=2))
    objs.append(cylinder("gear", (0, 0.50, Z(0.60)), 0.008, 0.18, "z", "gloss", 8))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.025, location=(0, 0.50, Z(0.70)), segments=12, ring_count=8)
    knob = bpy.context.active_object
    knob.data.materials.append(MATS["gloss"])
    objs.append(knob)
    for side in (1, -1):
        objs.append(rbox("doorcard", side * 0.745, 0.40, Z(0.66), 0.03, 0.98, 0.58, "interior", bevel=0.01))
        objs.append(rbox("armrest", side * 0.72, 0.30, Z(0.72), 0.05, 0.30, 0.04, "interior", bevel=0.012))
        # seat: cushion, backrest (raked), headrest
        sx = side * 0.38
        objs.append(rbox("seat_frame", sx, 0.12 + SEAT_DY, Z(0.40), 0.40, 0.40, 0.10, "gloss", bevel=0.01))
        objs += build_seat(sx, SEAT_DY)
    # --- detail props
    # pedals and handbrake
    for px, w in ((-0.52, 0.06), (-0.40, 0.07), (-0.27, 0.09)):
        arm = placed(rbox("pedal_arm", 0, 0, 0, 0.015, 0.015, 0.22, "gloss"), (px, 0.86, Z(0.53)), (math.radians(-25), 0, 0))
        pad = placed(rbox("pedal", 0, 0, 0, w, 0.012, 0.07, "rubber", bevel=0.004), (px, 0.81, Z(0.43)), (math.radians(-25), 0, 0))
        objs += [arm, pad]
    objs.append(placed(rbox("handbrake", 0, 0, 0, 0.04, 0.24, 0.03, "gloss", bevel=0.012, segs=2),
                       (0, 0.16, Z(0.58)), (math.radians(18), 0, 0)))
    objs.append(rbox("hb_boot", 0, 0.23, Z(0.555), 0.08, 0.14, 0.03, "rubber", bevel=0.012, segs=2))
    # rear-view mirror on the screen header, sun visors
    objs.append(placed(rbox("rvm", 0, 0, 0, 0.24, 0.035, 0.065, "gloss", bevel=0.015, segs=3),
                       (0, WS_TOP_Y + 0.07, Z(ROOF - 0.11)), (math.radians(-10), 0, 0)))
    objs.append(rbox("rvm_glass", 0, WS_TOP_Y + 0.052, Z(ROOF - 0.11), 0.21, 0.004, 0.05, "chrome", bevel=0.012, segs=2))
    objs.append(cylinder("rvm_stem", (0, WS_TOP_Y + 0.08, Z(ROOF - 0.06)), 0.008, 0.07, "z", "gloss", 8))
    for side in (1, -1):
        objs.append(placed(rbox("visor", 0, 0, 0, 0.50, 0.17, 0.022, "interior", bevel=0.01, segs=2),
                           (side * 0.36, WS_TOP_Y - 0.06, Z(ROOF - 0.045)), (math.radians(-8), 0, 0)))
        objs.append(cylinder("visor_rod", (side * 0.36, WS_TOP_Y + 0.03, Z(ROOF - 0.04)), 0.007, 0.50, "x", "gloss", 8))
        parts["doortrim_" + ("pside" if side > 0 else "dside")] = build_door_trim(side)
        # seatbelt: B-pillar loop down to the floor anchor
        sx = side * 0.38
        belt = rbox("belt", 0, 0, 0, 0.005, 0.05, 0.72, "rubber")
        objs.append(placed(belt, (side * 0.69, -0.085, Z(0.92)), (0, 0, 0)))
        objs.append(rbox("belt_loop", side * 0.70, -0.085, Z(1.29), 0.02, 0.06, 0.04, "gloss", bevel=0.01))
        objs.append(rbox("buckle", -sx * 0.25 + sx * 0.75 - side * 0.0, -0.02, Z(0.58), 0.03, 0.05, 0.08, "gloss", bevel=0.01))
    objs.append(rbox("bulkhead", 0, CAB_END_Y - 0.055, Z(0.95), 1.40, 0.02, 1.20, "interior"))
    for side in (1, -1):  # B-pillar trims close the gap between the bulkhead and the cab sides
        objs.append(rbox("bpillar_trim", side * 0.733, CAB_END_Y - 0.045, Z(0.90), 0.066, 0.04, 1.10, "interior", bevel=0.01))
    objs.append(rbox("headliner", 0, 0.12, Z(ROOF - 0.028), 1.10, 0.34, 0.01, "interior"))
    parts["chassis_extra"].append(join(objs, "interior"))
    # steering wheel (6N four-spoke): rim, big rounded airbag pad, two side + two lower spokes; built flat then tilted
    bpy.ops.mesh.primitive_torus_add(major_radius=0.19, minor_radius=0.018, major_segments=48, minor_segments=10)
    rim = bpy.context.active_object
    rim.data.materials.append(MATS["interior"])
    sw = [rim, cylinder("hub", (0, -0.005, -0.03), 0.06, 0.05, "z", "interior", 24),
          rbox("airbag", 0, -0.012, 0.012, 0.16, 0.12, 0.05, "interior", bevel=0.03, segs=4),
          text_mesh("sw_logo", "BF", 0.028, (0, 0.0, 0.0385), (0, 0, 0), 0.0015, "badge")]
    for a, w in ((-8, 0.052), (188, 0.052), (246, 0.042), (294, 0.042)):
        sp = rbox("spoke", 0.11, 0, -0.008, 0.16, w, 0.016, "interior", bevel=0.007)
        sp.rotation_euler.z = math.radians(a)
        apply_tf(sp)
        sw.append(sp)
    s = join(sw, "steeringwheel")
    s.rotation_euler = (math.radians(62), 0, 0)
    s.location = (-0.40, 0.60, Z(0.915))
    apply_tf(s)
    parts["steeringwheel"] = s
    col = placed(cylinder("column", (0, 0, 0), 0.035, 0.30, "y", "interior", 16), (-0.40, 0.72, Z(0.85)), (math.radians(28), 0, 0))
    parts["chassis_extra"].append(col)


def build_cargo(parts):
    """van load area: phenolic ply floor + sill, wheel-arch humps, lashing rings, lining capping and clips,
    roof bows, cargo lamp, ribbed bulkhead."""
    o = []
    y0, y1, fh = CAB_END_Y - 0.068, TAIL_Y + 0.045, 0.535
    o.append(rbox("cargo_sill", 0, y1 + 0.01, Z(fh + 0.002), 1.20, 0.03, 0.012, "alu", bevel=0.003))
    # wheel-arch humps (top of the arch, above the floor)
    r, hc = 0.362, ARCH_ZC - GROUND
    a0 = math.asin((fh - hc) / r)
    # floor: full-width centre, outer strips stop at the humps (else the slab shows through the wheel opening)
    o.append(rbox("cargo_floor", 0, (y0 + y1) / 2, Z(fh - 0.01), 1.00, y0 - y1, 0.02, "ply"))
    ha, hb = REAR_AXLE + r * math.cos(a0), REAR_AXLE - r * math.cos(a0)
    for side in (1, -1):
        for a, b in ((y0, ha), (hb, y1)):
            o.append(rbox("cargo_floor", side * 0.6325, (a + b) / 2, Z(fh - 0.01), 0.265, a - b, 0.02, "ply"))
    n = 20
    for side in (1, -1):
        xi, xo = side * 0.50, side * 0.775
        verts = []
        for i in range(n + 1):
            a = a0 + (math.pi - 2 * a0) * i / n
            y, h = REAR_AXLE + r * math.cos(a), hc + r * math.sin(a)
            verts += [(xi, y, Z(h)), (xo, y, Z(h))]
        faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(n)]
        faces.append(tuple(2 * i for i in range(n + 1)))  # inner end cap
        hump = mesh_obj("arch_hump", verts, faces, "shut")
        orient_faces(hump, lambda c, side=side: Vector((-side * 0.3, c.y - REAR_AXLE, c.z - ARCH_ZC)))
        o.append(hump)
        # lining capping strip along the top of the side lining, clips on the panels
        o.append(rbox("lining_cap", side * 0.776, (y0 + y1) / 2, Z(1.165), 0.012, y0 - y1 - 0.02, 0.025, "trim", bevel=0.004))
        for y in (-0.32, -0.78, -1.92):
            for h in (0.64, 0.90, 1.10):
                o.append(cylinder("clip", (side * 0.781, y, Z(h)), 0.008, 0.006, "x", "trim", 8))
        for h in (0.86, 1.08):
            o.append(cylinder("clip", (side * 0.781, REAR_AXLE, Z(h)), 0.008, 0.006, "x", "trim", 8))
        # lashing rings on the floor edge
        for y in (-0.38, -0.86, -1.86):
            o.append(rbox("lash_plate", side * 0.70, y, Z(fh + 0.003), 0.05, 0.06, 0.006, "steel", bevel=0.002))
            bpy.ops.mesh.primitive_torus_add(major_radius=0.022, minor_radius=0.004, major_segments=16, minor_segments=6,
                                             location=(side * 0.70, y, Z(fh + 0.008)))
            t = bpy.context.active_object
            t.data.materials.append(MATS["steel"])
            o.append(t)
    # roof bows following the box section, a little inside the skin
    half = [(x, h) for x, h in BOX_HALF]
    prof = []
    for i, (x, h) in enumerate(half):
        xa, ha = half[max(i - 1, 0)]
        xb, hb = half[min(i + 1, len(half) - 1)]
        tx, th = xb - xa, hb - ha
        ln = math.hypot(tx, th) or 1.0
        nx, nh = th / ln, -tx / ln  # outward normal of the half-section
        prof.append((x - nx * 0.03, h - nh * 0.03))
    for y in (-0.62, -1.12, -1.62):
        pts = [(-x, y, Z(h)) for x, h in prof] + [(x, y, Z(h)) for x, h in reversed(prof[:-1])]
        o.append(rail("roof_bow", pts, 0.016, "shut", smooth_n=2))
    o.append(rbox("cargo_lamp", 0, -1.25, Z(BOX_TOP - 0.035), 0.18, 0.07, 0.025, "white", bevel=0.008))
    # bulkhead ribs on the load side
    for h in (0.66, 0.96, 1.26):
        o.append(rbox("bulk_rib", 0, CAB_END_Y - 0.068, Z(h), 1.34, 0.012, 0.045, "interior", bevel=0.006))
    parts["chassis_extra"] += o


def build_engine_bay(parts):
    """what you see with the bonnet up: firewall, inner wings, slam panel, radiator + fan, transverse
    inline-4 (block, head, cam cover, manifolds) with the gearbox on the left, airbox, battery, servo, reservoirs, hoses."""
    o = []
    E = lambda h: Z(h)
    # --- structure
    # firewall: full width only above the wheel houses, else it shows inside the front wheel wells
    o.append(rbox("firewall", 0, 1.062, E(0.60), 0.97, 0.012, 0.56, "shut"))
    o.append(rbox("firewall", 0, 1.062, E(0.75), 1.28, 0.012, 0.26, "shut"))
    o.append(rbox("scuttle", 0, 1.125, E(0.862), 1.30, 0.12, 0.024, "trim", bevel=0.008))
    for side in (1, -1):
        o.append(rbox("innerwall", side * 0.485, 1.40, E(0.49), 0.012, 0.80, 0.36, "shut"))
        o.append(rbox("wingdeck", side * 0.625, 1.42, E(0.668), 0.29, 0.76, 0.012, "shut"))
        o.append(cylinder("strut_tower", (side * 0.60, FRONT_AXLE, E(0.70)), 0.075, 0.06, "z", "shut", 24))
        o.append(cylinder("strut_top", (side * 0.60, FRONT_AXLE, E(0.735)), 0.035, 0.012, "z", "rubber", 16))
        o.append(cylinder("strut_nut", (side * 0.60, FRONT_AXLE, E(0.745)), 0.011, 0.016, "z", "steel", 6))
        o.append(rbox("rad_post", side * 0.45, 1.80, E(0.60), 0.04, 0.04, 0.38, "shut", bevel=0.006))
    o.append(rbox("slam_panel", 0, 1.80, E(0.79), 1.20, 0.05, 0.03, "shut", bevel=0.006))
    o.append(rbox("latch", 0, 1.79, E(0.81), 0.07, 0.04, 0.025, "steel", bevel=0.004))
    o.append(placed(cylinder("bonnet_stay", (0, 0, 0), 0.005, 0.62, "x", "steel", 8), (0.15, 1.815, E(0.81)), (0, 0, 0)))
    # --- radiator, end tanks, fan shroud + fan
    o.append(rbox("radiator", 0.05, 1.765, E(0.585), 0.74, 0.035, 0.30, "trim"))
    for x in (-0.345, 0.445):
        o.append(rbox("rad_tank", x, 1.765, E(0.585), 0.05, 0.05, 0.32, "gloss", bevel=0.01))
    o.append(rbox("shroud", 0.15, 1.735, E(0.585), 0.38, 0.025, 0.30, "trim", bevel=0.01))
    o.append(cylinder("fan_motor", (0.15, 1.705, E(0.585)), 0.045, 0.05, "y", "gloss", 20))
    for k in range(5):
        bl = rbox("fan_blade", 0, 0, 0, 0.12, 0.004, 0.045, "trim", bevel=0.01, segs=1)
        o.append(bl)
        bl.location = (0.15 + 0.075 * math.cos(math.radians(72 * k)), 1.715, E(0.585) + 0.075 * math.sin(math.radians(72 * k)))
        bl.rotation_euler = (0, math.radians(-72 * k), 0)
        apply_tf(bl)
    # --- engine: transverse inline-4, timing end on the right, gearbox on the left
    ex, ey = 0.18, 1.45
    o.append(rbox("sump", ex, ey, E(0.345), 0.40, 0.22, 0.10, "alu", bevel=0.02))
    o.append(rbox("block", ex, ey, E(0.53), 0.46, 0.24, 0.30, "grey", bevel=0.02, segs=2))
    for k in range(4):  # block ribs
        o.append(rbox("block_rib", ex - 0.17 + k * 0.113, ey + 0.122, E(0.50), 0.018, 0.008, 0.22, "grey", bevel=0.003))
    o.append(rbox("head", ex, ey, E(0.72), 0.47, 0.22, 0.08, "alu", bevel=0.01))
    o.append(rbox("camcover", ex, ey, E(0.79), 0.44, 0.19, 0.06, "gloss", bevel=0.025, segs=3))
    for dy in (-0.05, 0.0, 0.05):
        o.append(rbox("cc_rib", ex, ey + dy, E(0.822), 0.36, 0.008, 0.008, "gloss", bevel=0.002))
    o.append(text_mesh("cc_badge", "BF 1.9", 0.035, (ex - 0.02, ey + 0.065, E(0.821)), (0, 0, math.pi), 0.002, "badge"))
    o.append(cylinder("oil_cap", (ex + 0.15, ey + 0.06, E(0.825)), 0.024, 0.02, "z", "yellow", 20))
    for k in range(4):  # injector lines / plug leads
        x = ex - 0.157 + k * 0.105
        o.append(cylinder("injector", (x, ey - 0.108, E(0.775)), 0.012, 0.05, "z", "steel", 10))
        # pipes drop behind the head and run to the injection pump at the timing-belt end
        o.append(rail("inj_line", [(x, ey - 0.108, E(0.80)), (x + 0.02, ey - 0.125, E(0.775)), (ex + 0.24, ey - 0.13, E(0.74)),
                                   (ex + 0.25, ey - 0.06, E(0.70))], 0.004, "steel", smooth_n=2))
    o.append(rbox("timing_cover", ex + 0.255, ey, E(0.62), 0.04, 0.23, 0.34, "gloss", bevel=0.02, segs=2))
    o.append(rbox("engine_mount", 0.52, ey, E(0.70), 0.07, 0.08, 0.05, "rubber", bevel=0.01))
    # dipstick
    o.append(cylinder("dipstick", (ex - 0.215, ey + 0.10, E(0.72)), 0.004, 0.26, "z", "steel", 6))
    bpy.ops.mesh.primitive_torus_add(major_radius=0.016, minor_radius=0.004, major_segments=16, minor_segments=6,
                                     location=(ex - 0.215, ey + 0.10, E(0.86)), rotation=(math.pi / 2, 0, 0))
    t = bpy.context.active_object
    t.data.materials.append(MATS["yellow"])
    o.append(t)
    # intake: plenum behind the head, four runners
    o.append(cylinder("plenum", (ex, 1.21, E(0.60)), 0.05, 0.46, "x", "alu", 20))
    for k in range(4):
        x = ex - 0.157 + k * 0.105
        o.append(rail("runner", [(x, ey - 0.11, E(0.70)), (x, 1.28, E(0.73)), (x, 1.23, E(0.68)), (x, 1.215, E(0.62))],
                      0.021, "alu"))
    o.append(cylinder("throttle", (ex - 0.26, 1.21, E(0.60)), 0.036, 0.06, "x", "alu", 20))
    # exhaust: four primaries into a downpipe, heat shield over them
    for k in range(4):
        x = ex - 0.157 + k * 0.105
        o.append(rail("primary", [(x, ey + 0.11, E(0.71)), (x, 1.60, E(0.69)), (x * 0.5 + ex * 0.5, 1.64, E(0.58)),
                                  (ex, 1.655, E(0.48))], 0.017, "steel"))
    o.append(rbox("heatshield", ex, 1.625, E(0.65), 0.44, 0.008, 0.13, "steel", bevel=0.004))
    o.append(cylinder("downpipe", (ex, 1.655, E(0.39)), 0.026, 0.18, "z", "steel", 16))
    o.append(cylinder("alternator", (ex + 0.17, 1.62, E(0.47)), 0.058, 0.08, "x", "alu", 20))
    o.append(cylinder("alt_pulley", (ex + 0.225, 1.62, E(0.47)), 0.03, 0.02, "x", "steel", 16))
    # gearbox + bell housing, driveshafts
    o.append(cylinder("bellhousing", (-0.11, ey, E(0.50)), 0.165, 0.12, "x", "alu", 28))
    o.append(rbox("gearbox", -0.29, ey - 0.01, E(0.48), 0.26, 0.22, 0.24, "alu", bevel=0.05, segs=3))
    o.append(rbox("shift_tower", -0.27, ey - 0.09, E(0.62), 0.08, 0.06, 0.05, "alu", bevel=0.01))
    for x0, x1 in ((-0.43, -0.66), (0.42, 0.66)):
        sh = cylinder("driveshaft", ((x0 + x1) / 2, FRONT_AXLE, WHEEL_Z), 0.018, abs(x1 - x0), "x", "steel", 10)
        o.append(sh)
        o.append(cylinder("cv_boot", (x1 - 0.04 * (1 if x1 > 0 else -1), FRONT_AXLE, WHEEL_Z), 0.04, 0.07, "x", "rubber", 14))
    # airbox on the left, hose to the throttle
    o.append(rbox("airbox", -0.30, 1.60, E(0.71), 0.30, 0.20, 0.12, "trim", bevel=0.02, segs=2))
    o.append(rbox("airbox_lid", -0.30, 1.60, E(0.775), 0.31, 0.21, 0.012, "trim", bevel=0.005))
    for dx in (-0.13, 0.13):
        o.append(rbox("airbox_clip", -0.30 + dx, 1.70, E(0.75), 0.03, 0.012, 0.04, "steel", bevel=0.003))
    o.append(rbox("snorkel", -0.40, 1.74, E(0.735), 0.08, 0.10, 0.05, "trim", bevel=0.015))
    o.append(rail("intake_hose", [(-0.17, 1.55, E(0.71)), (-0.12, 1.40, E(0.71)), (-0.10, 1.26, E(0.66)), (-0.11, 1.215, E(0.60))],
                  0.032, "rubber"))
    # battery front-left with terminal covers and clamp
    o.append(rbox("battery", -0.60, 1.62, E(0.725), 0.16, 0.24, 0.17, "gloss", bevel=0.006))
    o.append(rbox("battery_strap", -0.60, 1.62, E(0.812), 0.17, 0.025, 0.006, "steel"))
    o.append(cylinder("term_pos", (-0.64, 1.54, E(0.82)), 0.016, 0.02, "z", "red", 12))
    o.append(cylinder("term_neg", (-0.64, 1.70, E(0.82)), 0.016, 0.02, "z", "gloss", 12))
    o.append(rail("batt_cable", [(-0.64, 1.54, E(0.83)), (-0.55, 1.48, E(0.78)), (-0.35, 1.47, E(0.65)), (-0.20, 1.50, E(0.55))],
                  0.009, "red"))
    # brake servo + master cylinder + fluid reservoir (left, on the firewall)
    o.append(cylinder("servo", (-0.36, 1.115, E(0.66)), 0.11, 0.09, "y", "gloss", 32))
    o.append(cylinder("master_cyl", (-0.36, 1.21, E(0.66)), 0.026, 0.11, "y", "alu", 16))
    o.append(rbox("brake_res", -0.36, 1.215, E(0.715), 0.09, 0.05, 0.05, "white", bevel=0.01))
    o.append(cylinder("brake_cap", (-0.36, 1.215, E(0.745)), 0.016, 0.014, "z", "gloss", 12))
    for x in (-0.38, -0.34):
        o.append(rail("brake_pipe", [(x, 1.25, E(0.66)), (x - 0.05, 1.30, E(0.60)), (-0.55, 1.32, E(0.60)), (-0.58, FRONT_AXLE, E(0.52))],
                      0.003, "steel"))
    # coolant expansion tank (right rear) and washer bottle (right front)
    o.append(rbox("expansion", 0.62, 1.45, E(0.735), 0.12, 0.12, 0.12, "white", bevel=0.02, segs=2))
    o.append(cylinder("exp_cap", (0.62, 1.45, E(0.80)), 0.025, 0.02, "z", "gloss", 16))
    o.append(rbox("washer", 0.61, 1.70, E(0.73), 0.14, 0.14, 0.12, "white", bevel=0.02, segs=2))
    o.append(cylinder("washer_cap", (0.58, 1.70, E(0.795)), 0.02, 0.02, "z", "gloss", 12))
    # hoses
    o.append(rail("top_hose", [(ex - 0.20, ey + 0.05, E(0.73)), (-0.10, 1.62, E(0.74)), (-0.30, 1.73, E(0.69)), (-0.345, 1.75, E(0.68))],
                  0.019, "rubber"))
    o.append(rail("bottom_hose", [(ex + 0.20, ey + 0.10, E(0.42)), (0.40, 1.62, E(0.40)), (0.445, 1.75, E(0.48))], 0.019, "rubber"))
    o.append(rail("exp_hose", [(0.56, 1.45, E(0.70)), (0.50, 1.40, E(0.71)), (ex + 0.22, ey - 0.05, E(0.72))], 0.008, "rubber"))
    o.append(rail("heater_hose", [(ex - 0.10, 1.33, E(0.55)), (0.0, 1.15, E(0.52)), (0.05, 1.07, E(0.52))], 0.012, "rubber"))
    o.append(rail("heater_hose", [(ex + 0.05, 1.33, E(0.50)), (0.15, 1.15, E(0.48)), (0.12, 1.07, E(0.48))], 0.012, "rubber"))
    # wiring loom along the scuttle, fuse/relay box
    o.append(rail("loom", [(-0.58, 1.38, E(0.74)), (-0.55, 1.10, E(0.82)), (0.0, 1.09, E(0.83)), (0.45, 1.10, E(0.82)),
                           (0.55, 1.30, E(0.70))], 0.011, "rubber"))
    o.append(rbox("relay_box", -0.58, 1.30, E(0.73), 0.13, 0.15, 0.09, "trim", bevel=0.01))
    parts["chassis_extra"] += o


def build_underbody(parts):
    u = rbox("underbody", 0, -0.08, Z(0.275), 1.40, 3.9, 0.02, "underbody")
    tank = rbox("tank", -0.2, -0.6, Z(0.24), 0.6, 0.5, 0.06, "underbody", bevel=0.02)
    axle = cylinder("raxle", (0, REAR_AXLE, WHEEL_Z), 0.035, 1.30, "x", "underbody", 12)
    # spare wheel slung flat under the rear floor in a strap cradle
    sy, sz = TAIL_Y + 0.40, Z(0.195)
    spare = lathe("spare", [(0.19, -0.075), (0.235, -0.082), (0.278, -0.072), (0.29, -0.045), (0.29, 0.045),
                            (0.278, 0.072), (0.235, 0.082), (0.19, 0.075)], 32, ["rubber"])
    srim = lathe("spare_rim", [(0.19, 0.075), (0.15, 0.06), (0.07, 0.05), (0.0, 0.05)], 32, ["underbody"])
    for o in (spare, srim):
        o.rotation_euler = (0, math.pi / 2, 0)
        o.location = (0, sy, sz)
        apply_tf(o)
    straps = [rbox("cradle", x, sy, Z(0.105), 0.035, 0.64, 0.008, "underbody") for x in (-0.14, 0.14)]
    straps += [rbox("cradle_x", 0, sy, Z(0.101), 0.34, 0.035, 0.008, "underbody")]
    straps += [rbox("cradle_hook", 0, sy + y, Z(0.19), 0.04, 0.012, 0.17, "underbody") for y in (-0.30, 0.30)]
    parts["chassis_extra"] += [u, tank, axle, spare, srim] + straps


def inner_skin(src, pred, name, offset, base_mat, mat_rules=(), ratio=0.35):
    """GTA culls back faces, so a single-sided shell is see-through from inside. Copy the faces matching
    pred(c, n), push them `offset` inward along the vertex normals, flip them to face in, decimate (the
    inside is seen less) and colour by mat_rules: [(pred(c, n), matname), ...] applied after base_mat."""
    bm = bmesh.new()
    bm.from_mesh(src.data)
    bm.normal_update()
    keep = set(f for f in bm.faces if pred(f.calc_center_median(), f.normal))
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in keep], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.normal_update()
    for v in bm.verts:
        v.co -= v.normal * offset
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = G.link(bpy.data.objects.new(name, me))
    me.materials.clear()
    me.materials.append(MATS[base_mat])
    for p in me.polygons:
        p.material_index = 0
    if ratio < 1.0 and len(me.polygons) > 200:
        m = ob.modifiers.new("dec", "DECIMATE")
        m.ratio = ratio
        m.use_collapse_triangulate = True
        select_only([ob])
        bpy.ops.object.modifier_apply(modifier=m.name)
        # decimation flattens concave creases outward: pull anything that crept to the outside back in
        bvh = BVHTree.FromPolygons([v.co for v in src.data.vertices], [tuple(q.vertices) for q in src.data.polygons])
        for v in me.vertices:
            hit, nrm, _, _ = bvh.find_nearest(v.co)
            if hit is not None and (v.co - hit).dot(nrm) > -offset * 0.5:
                v.co = hit - nrm * offset
    for rule, matname in mat_rules:
        set_face_mat(ob, rule, matname)
    return ob


# ---------------------------------------------------------------- assembly
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    init_mats()
    parts = {"chassis_extra": []}

    ys = station_list()
    lower = build_lower(ys)
    # profile point 6 at the box junction
    p6 = lb_profile(DOOR_R)[LB_P6]
    box = build_box(ys, p6)
    gh = build_greenhouse()
    pod = build_pod()
    rf = build_rear_face()

    displace(lower, arch_flare)
    displace(lower, bonnet_bulge)
    cut_arches(lower)
    segs = seg_of(lower)
    assert segs is not None, "seg attribute lost in boolean"

    # remove the inner deck of the lower body in the cab and under the box, and faces swallowed by the box
    me = lower.data
    bm = bmesh.new()
    bm.from_mesh(me)
    sl = bm.faces.layers.int.get("seg")
    dele = []
    for f in bm.faces:
        c = f.calc_center_median()
        s = f[sl]
        if c.y < COWL_Y - 0.02 and s >= 8 and abs(c.x) < 0.72:
            dele.append(f)
        elif c.y < DOOR_R and s >= 6 and c.z > Z(0.9):
            dele.append(f)
    bmesh.ops.delete(bm, geom=dele, context="FACES")
    bm.to_mesh(me)
    bm.free()

    # wheel wells dark
    def in_well(c, n):
        for ay, r in ARCHES:
            if math.hypot(c.y - ay, c.z - ARCH_ZC) < r + 0.004 and abs(c.x) < 0.81:
                return abs(n.x) < 0.7 or abs(c.x) < 0.7  # well walls + the cutter's inner end cap
        return False

    set_face_mat(lower, in_well, "underbody")
    set_face_mat(lower, lambda c, n: n.z < -0.7 and c.z < Z(0.4), "underbody")

    # join lower + box seamlessly
    lower = join([lower, box], "lower")
    bm = bmesh.new()
    bm.from_mesh(lower.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
    # the box's front end cap faces into the cab (in front of the bulkhead); the pod covers it from outside
    cap = [f for f in bm.faces if len(f.verts) > 20 and abs(f.normal.y) > 0.9 and abs(f.calc_center_median().y - DOOR_R) < 0.02]
    bmesh.ops.delete(bm, geom=cap, context="FACES")
    bm.to_mesh(lower.data)
    bm.free()

    bvh_body = bvh_of([lower])
    bvh_pod = bvh_of([pod])
    bvh_gh = bvh_of([gh])
    # headlight recesses (the 3D lamp units sit inside)
    for side in (1, -1):
        x0, x1 = HL_X_IN_TOP + 0.006, HL_X_OUT - 0.006
        if side < 0:
            x0, x1 = -x1, -x0
        boolean(lower, front_recess_cutter(x0, x1, HL_H[0] + 0.007, HL_H[1] - 0.007, 0.075))
    set_face_mat(lower, lambda c, n: HL_X_IN_TOP < abs(c.x) < HL_X_OUT and Z(HL_H[0]) < c.z < Z(HL_H[1]) and
                 c.y > NOSE_Y - 0.15, "grey")
    parts["chassis_extra"].append(build_roof_trim(bvh_pod, bvh_body, bvh_gh))

    # ---- details projected on the full surface (before panel splits)
    build_front_lights(parts, bvh_body)
    build_bonnet_vent(parts, bvh_body)
    build_side_details(parts, bvh_body, bvh_body)
    build_small_details(parts, bvh_body)
    build_box_windows(parts, bvh_body, lower)

    # ---- greenhouse
    ws_n = Vector((0, ROOF - BELT, COWL_Y - WS_TOP_Y)).normalized()
    p_ws = Vector((0, COWL_Y, Z(BELT)))
    for y in (DOOR_F, DOOR_R):
        bisect(gh, (0, y, 0), (0, 1, 0))
    for off in (0.06, 0.09):
        bisect(gh, p_ws - ws_n * off, ws_n)
    for h in (BELT + 0.03, BELT + 0.05, ROOF - 0.085, ROOF - 0.065):
        bisect(gh, (0, 0, Z(h)), (0, 0, 1))
    for y in (-0.045, -0.075):
        bisect(gh, (0, y, 0), (0, 1, 0))
    for s in (1, -1):
        for x in (0.615, 0.655):
            bisect(gh, (s * x, 0, 0), (1, 0, 0))

    # clean the sliver faces the bisects leave on the A-pillar (they shade as a sawtooth)
    bm = bmesh.new()
    bm.from_mesh(gh.data)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=2e-3)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-3)
    bm.to_mesh(gh.data)
    bm.free()

    def wsd(c):
        return (c - p_ws).dot(ws_n)

    def is_side_glass(c, n):
        return abs(n.x) > 0.55 and Z(BELT + 0.05) < c.z < Z(ROOF - 0.085) and -0.045 < c.y and wsd(c) < -0.09

    def is_side_frame(c, n):
        return abs(n.x) > 0.55 and Z(BELT + 0.03) < c.z < Z(ROOF - 0.065) and -0.075 < c.y and wsd(c) < -0.06 and not is_side_glass(c, n)

    def is_ws_glass(c, n):
        return abs(c.x) < 0.615 and wsd(c) > -0.03 and c.y > WS_TOP_Y + 0.035 and c.z > Z(BELT + 0.02)

    def is_ws_frame(c, n):
        return abs(c.x) < 0.655 and wsd(c) > -0.06 and c.y > WS_TOP_Y - 0.01 and not is_ws_glass(c, n)

    set_face_mat(gh, is_side_frame, "rubber")
    set_face_mat(gh, is_ws_frame, "rubber")
    windscreen = split_faces(gh, "windscreen", is_ws_glass, "glass")
    win_l = split_faces(gh, "window_lf", lambda c, n: c.x < 0 and is_side_glass(c, n), "glass")
    win_r = split_faces(gh, "window_rf", lambda c, n: c.x > 0 and is_side_glass(c, n), "glass")
    for w in (win_l, win_r):  # glass sits slightly inside the frame
        displace(w, lambda co, n: Vector((-math.copysign(0.006, co.x), 0, 0)))
    displace(windscreen, lambda co, n: -ws_n * 0.004)

    def gh_door(c, n, s):
        return s * c.x > 0.3 and abs(n.x) > 0.45 and DOOR_R < c.y < DOOR_F and wsd(c) < -0.0595 and c.z < Z(ROOF - 0.05)

    door_gh_l = split_faces(gh, "door_gh_l", lambda c, n: gh_door(c, n, -1))
    door_gh_r = split_faces(gh, "door_gh_r", lambda c, n: gh_door(c, n, 1))

    # ---- lower body panels
    def split_seg(name, pred):
        bm = bmesh.new()
        bm.from_mesh(lower.data)
        sl = bm.faces.layers.int.get("seg")
        idx = set(f.index for f in bm.faces if sl is not None and pred(f.calc_center_median(), f.normal, f[sl]))
        bm.free()
        return split_faces(lower, name, lambda c, n, _i=iter(()): False) if not idx else _split_idx(lower, name, idx)

    def lb_door(c, n, s, sg):
        return s * c.x > 0.5 and DOOR_R < c.y < DOOR_F and 3 <= sg <= 7

    door_lb_l = split_seg("door_lb_l", lambda c, n, sg: lb_door(c, n, -1, sg))
    door_lb_r = split_seg("door_lb_r", lambda c, n, sg: lb_door(c, n, 1, sg))
    bonnet = split_seg("bonnet", lambda c, n, sg: sg >= 8 and c.y > BONNET_R)
    # cowl strip between bonnet and windscreen
    bm = bmesh.new()
    bm.from_mesh(lower.data)
    sl = bm.faces.layers.int.get("seg")
    ti = mat_index(lower.data, "trim")
    for f in bm.faces:
        if f[sl] >= 8 and f.calc_center_median().y <= BONNET_R + 0.001:
            f.material_index = ti
    bm.to_mesh(lower.data)
    bm.free()

    # ---- rear doors
    rear_pillars = split_faces(rf, "rear_pillars", lambda c, n: abs(c.x) > REAR_DOOR_W)
    door_rl = split_faces(rf, "door_dside_r", lambda c, n: c.x < REAR_SPLIT_X)
    door_rr = rf
    door_rr.name = "door_pside_r"
    glass_rl = rear_door(door_rl, -REAR_DOOR_W, REAR_SPLIT_X)
    glass_rr = rear_door(door_rr, REAR_SPLIT_X, REAR_DOOR_W)
    glass_rl.name, glass_rr.name = "window_lr", "window_rr"
    bvh_rear = bvh_of([rear_pillars, lower])
    build_rear_lights(parts, bvh_rear)

    # ---- bumpers, cowl, wheels, interior
    build_front_bumper(parts)
    build_rear_bumper(parts)
    build_cowl_and_wipers(parts)
    build_rear_details(parts)
    build_interior(parts)
    build_engine_bay(parts)
    build_cargo(parts)
    build_underbody(parts)
    liners = build_liners()

    for nm, x, y in (("wheel_lf", -TRACK_HALF, FRONT_AXLE), ("wheel_rf", TRACK_HALF, FRONT_AXLE),
                     ("wheel_lr", -TRACK_HALF, REAR_AXLE), ("wheel_rr", TRACK_HALF, REAR_AXLE)):
        build_wheel(nm, x, y, 1 if x > 0 else -1)

    # ---- inner skins: what you see from the cab, the cargo area and the engine bay
    def cargo_zone(c, n):
        return c.y < DOOR_R and c.z > Z(0.53) and n.z > -0.5

    def kick_zone(c, n):
        return DOOR_F - 0.02 < c.y < COWL_Y and Z(0.34) < c.z < Z(BELT) and abs(c.x) > 0.6

    def bay_zone(c, n):
        return c.y > COWL_Y and c.z > Z(0.55) and (c.y > 1.72 or abs(c.x) > 0.6) and n.z < 0.9

    skins = [inner_skin(lower, lambda c, n: cargo_zone(c, n) or kick_zone(c, n) or bay_zone(c, n),
                        "skin_lower", 0.012, "shut",
                        [(lambda c, n: c.y < DOOR_R and c.z < Z(1.16), "lining"), (kick_zone, "interior")], 0.3)]
    skins.append(inner_skin(gh, lambda c, n: c.z > Z(BELT), "headliner", 0.018, "interior",
                            [(lambda c, n: n.z < -0.55, "headliner")], 0.4))
    skins.append(inner_skin(pod, lambda c, n: True, "skin_pod", 0.012, "shut", (), 0.35))
    skins.append(inner_skin(rear_pillars, lambda c, n: True, "skin_pillars", 0.01, "shut", (), 0.5))
    parts["chassis_extra"] += skins

    # ---- final part objects
    door_l = join([door_lb_l, door_gh_l], "door_dside_f")
    door_r = join([door_lb_r, door_gh_r], "door_pside_f")
    door_cards = {}
    for nm, ob in (("dside", door_l), ("pside", door_r)):
        door_cards[nm] = inner_skin(ob, lambda c, n: True, "doorcard_" + nm, 0.02, "interior",
                                    [(lambda c, n: c.z > Z(BELT + 0.02), "rubber")], 0.5)
    for ob in (door_l, door_r, bonnet):
        add_flange(ob, depth=0.02, shrink=0.003)
    add_flange(lower, depth=0.02, shrink=0.0, only=lambda c: abs(c.x) > 0.45 or c.y > COWL_Y - 0.03)
    door_l = join([door_l, door_cards["dside"], parts.pop("doortrim_dside"), parts.pop("handle_dside_f"), parts.pop("mirror_dside"), parts.pop("strip_dside")],
                  "door_dside_f")
    door_r = join([door_r, door_cards["pside"], parts.pop("doortrim_pside"), parts.pop("handle_pside_f"), parts.pop("mirror_pside"), parts.pop("strip_pside")],
                  "door_pside_f")
    # bonnet underside: felt insulation pad with a stamped frame rim round it (seen with the bonnet up)
    bvh_bon = bvh_of([bonnet])

    def pad_plane(u, v, e=1.0):
        x, y = squircle(u, v, 6.0)
        return Vector((x * 0.50 * e, 1.50 + y * 0.29 * e, Z(0.40)))  # stays inside the rounded nose

    pad = project_patch("bonnet_pad", bvh_bon, pad_plane, 24, 16, Vector((0, 0, 1)), 0.012, "interior")
    rim = project_patch("bonnet_frame", bvh_bon, lambda u, v: pad_plane(u, v, 1.06), 24, 16, Vector((0, 0, 1)), 0.006, "shut")
    parts["bonnet_extra"] += [pad, rim]
    bonnet = join([bonnet] + parts.pop("bonnet_extra"), "bonnet")
    door_rl = join([door_rl] + parts.pop("rdoor_l_extra"), "door_dside_r")
    door_rr = join([door_rr] + parts.pop("rdoor_r_extra"), "door_pside_r")
    chassis = join([lower, gh, pod, rear_pillars, liners] + parts.pop("chassis_extra"), "chassis")

    for ob in list(bpy.context.scene.objects):
        if ob.type == "MESH" and not ob.name.startswith("wheel"):
            smooth(ob, 35)
    return parts


def _split_idx(src, name, idx):
    bm = bmesh.new()
    bm.from_mesh(src.data)
    bm.faces.ensure_lookup_table()
    centers = {f.index: f.calc_center_median().copy() for f in bm.faces}
    bm.free()
    keys = set((round(centers[i].x, 6), round(centers[i].y, 6), round(centers[i].z, 6)) for i in idx)
    return split_faces(src, name, lambda c, n: (round(c.x, 6), round(c.y, 6), round(c.z, 6)) in keys)


if __name__ == "__main__":
    build()
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if argv:
        bpy.ops.wm.save_as_mainfile(filepath=argv[0])
