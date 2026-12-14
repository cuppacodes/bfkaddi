"""Running gear under the purchased Caddy Mk2 floor pan (called from import_bought.py, joined into the chassis).

The source model's underside is one flat black tray at h 0.23-0.29, which reads as a slab whenever the van flips or
crests a ramp. A 9K has a transverse engine + gearbox up front with driveshafts, a rigid rear beam axle on leaf
springs (VW Classic Parts 6K9501109), the fuel tank ahead of the rear axle on the right, and an aluminised
exhaust down the tunnel and along the left into the tailpipe stub the model already has.
Positions are (x, y, h): h is height above the tyre contact patch, converted with dims.Z.
"""
import bpy, bmesh, math
from mathutils import Vector, Matrix
import geom as G
import dims as D

Z = D.Z
LOWEST = 0.10  # nothing hangs lower than this (ground clearance, m)


def init_mats():
    G.mat("exhaust", (0.13, 0.115, 0.10), 0.6, 0.6)


def P(p):
    return Vector((p[0], p[1], Z(p[2])))


def tube(name, a, b, r, mat, verts=12):
    a, b = P(a), P(b)
    d = b - a
    ob = G.cylinder(name, (0, 0, 0), r, d.length, "z", mat, verts)
    ob.matrix_world = Matrix.Translation((a + b) / 2) @ Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    G.apply_tf(ob)
    return ob


def ball(name, p, r, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=r, location=P(p))
    ob = bpy.context.active_object
    ob.name = name
    ob.data.materials.append(G.MATS[mat])
    return ob


def pipe(name, pts, r, mat, verts=12):
    """tube through a polyline, with balls hiding the joints."""
    o = [tube(name, a, b, r, mat, verts) for a, b in zip(pts, pts[1:])]
    return o + [ball(name + "_j", p, r, mat) for p in pts[1:-1]]


def bar(name, a, b, w, t, mat):
    """flat bar a->b: w wide (horizontal), t thick (as vertical as the direction allows)."""
    a, b = P(a), P(b)
    d = b - a
    ob = G.rbox(name, 0, 0, 0, w, t, d.length, mat)
    ob.matrix_world = Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    G.apply_tf(ob)
    return ob


def oval(name, c, length, rx, rz, mat):
    """silencer: elliptic drum along y."""
    ob = G.cylinder(name, (0, 0, 0), 1.0, length, "y", mat, 20)
    ob.scale = (rx, 1, rz)
    ob.location = P(c)
    G.apply_tf(ob)
    return ob


def _tip_face(names, p):
    # under the floor only: the load area's steel lashing ring + plate at (-0.74, -1.90, h 0.44) sit on chassis too
    return names[p.material_index] == "steel" and p.center.y < -1.70 and p.center.x < -0.3 and p.center.z < Z(0.40)


def tailpipe_start(ch):
    """front end of the model's own tailpipe stub (steel faces behind the left rear wheel)."""
    names = [m.name.split(".")[0] for m in ch.data.materials]
    vs = {v for p in ch.data.polygons if _tip_face(names, p) for v in p.vertices}
    co = [ch.matrix_world @ ch.data.vertices[i].co for i in vs]
    y0 = min(c.y for c in co)
    end = [c for c in co if c.y < y0 + 0.012]
    c = sum(end, Vector()) / len(end)
    return (c.x, c.y + 0.01, c.z - D.GROUND)  # overlap the stub by 1 cm


def tailpipe_split(ch):
    """the model's own tailpipe tip (tailpipe_start's faces) cut out of the chassis as its own object."""
    names = [m.name.split(".")[0] for m in ch.data.materials]
    keys = [p.center.copy() for p in ch.data.polygons if _tip_face(names, p)]
    ob = G.split_faces(ch, "misc_a", lambda c, n: any((c - k).length < 1e-5 for k in keys))
    assert len(ob.data.polygons) == len(keys), (len(ob.data.polygons), len(keys))
    return ob


# Tucked up to the floor tray (underside h 0.231-0.268, falling rearward): pipe tops and drum tops ~1.2 cm under it,
# flat-oval drums, so from a standing view nothing shows below the sills (bottoms h 0.234+). The only dip is under the
# rear beam (bottom h 0.18), where the axle's own U-bolt plates hang to h 0.116 anyway, hidden behind the rear tyres.
BOX_OUT = (-0.20, -1.225, 0.186)  # rear silencer outlet: the stock tail and the exhaust mods start here
# rear box -> under the beam -> up the floor's kick-up and over the left leaf spring (x -0.52, top <= h 0.20 there)
# into the front of the model's own tip (centre x -0.559, h 0.30, y -1.74..-2.21)
TAIL = [BOX_OUT, (-0.30, -1.29, 0.165), (-0.36, -1.345, 0.155), (-0.40, -1.40, 0.165), (-0.44, -1.52, 0.21),
        (-0.50, -1.64, 0.258), (-0.555, -1.71, 0.29)]


def exhaust(stub):
    m = "exhaust"  # sooty aluminised steel, dull next to the shiny tip
    import pd_mount as PD
    a = PD.point("downpipe_end")
    # under the crossmember (y 1.18, bottom h 0.19) and just over the engine undertray (top h 0.145), then up to the floor
    # pipe ends run 2-3 cm into the silencer drums (ends at y 0.52 / -0.12 and -0.71 / -1.23): no gaps
    o = pipe("ex_down", [a, (a[0] * 0.5 - 0.01, 1.18, 0.168), (-0.05, 1.12, 0.170), (-0.02, 0.95, 0.207), (-0.04, 0.50, 0.215)],
             0.022, m)
    o.append(oval("ex_centre", (-0.05, 0.20, 0.209), 0.64, 0.085, 0.036, m))
    o += pipe("ex_mid", [(-0.05, -0.10, 0.209), (-0.10, -0.40, 0.205), (-0.20, -0.74, 0.186)], 0.022, m)
    o.append(oval("ex_rear", (-0.20, -0.97, 0.186), 0.52, 0.12, 0.036, m))
    o += pipe("ex_tail", TAIL + [(stub[0], -1.78, stub[2])], 0.021, m)
    for i, (x, y, h, top) in enumerate(((-0.03, 0.85, 0.207, 0.26), (-0.15, -0.55, 0.198, 0.27), (-0.30, -1.15, 0.186, 0.25),
                                        (-0.46, -1.56, 0.226, 0.29))):
        o.append(tube("ex_hanger%d" % i, (x, y, h), (x, y, top), 0.008, "rubber", 8))
    return o


def rear_axle():
    y, m = D.REAR_AXLE, "rubber"
    # beam tucked up to 6 mm under the floor (h 0.244 here) so the tail pipe can cross under it close to the floor;
    # it sits on welded spring seats on the leaves
    o = [tube("beam", (-0.62, y, 0.21), (0.62, y, 0.21), 0.030, m, 14)]
    for s in (-1, 1):
        o.append(tube("hub_arm", (s * 0.58, y, 0.21), (s * 0.66, y, D.WHEEL_R), 0.04, m, 12))
        x = s * 0.52
        # leaf spring under the beam: main leaf eye to eye, a shorter helper leaf beneath
        for k, (half, dh) in enumerate(((0.52, 0.0), (0.30, -0.018))):
            pts = [(x, y + half * u, 0.155 + dh + 0.08 * (u * half / 0.52) ** 2) for u in (-1, -0.66, -0.33, 0, 0.33, 0.66, 1)]
            o += [bar("leaf%d" % k, a, b, 0.05, 0.014, m) for a, b in zip(pts, pts[1:])]
        for ye in (y + 0.52, y - 0.52):
            o.append(tube("spring_eye", (x - 0.032, ye, 0.235), (x + 0.032, ye, 0.235), 0.015, "underbody", 10))  # past the hanger's ends (same plane flickered)
        o.append(G.rbox("spring_hanger", x, y + 0.52, Z(0.25), 0.06, 0.05, 0.04, m))
        # rear eye: the floor has kicked up to h 0.33 there, so a shackle hangs it from a bracket on the floor
        ys = y - 0.52
        o.append(G.rbox("spring_bracket", x, ys - 0.015, Z(0.322), 0.06, 0.05, 0.04, m))
        for dx in (-0.034, 0.034):
            o.append(tube("shackle", (x + dx, ys, 0.235), (x + dx, ys - 0.015, 0.30), 0.009, "underbody", 6))  # painted, not bright
        o.append(tube("shackle_pin", (x - 0.04, ys - 0.015, 0.30), (x + 0.04, ys - 0.015, 0.30), 0.012, "underbody", 10))
        for dx in (-0.035, 0.035):
            for dy in (-0.04, 0.04):
                o.append(tube("ubolt", (x + dx, y + dy, 0.122), (x + dx, y + dy, 0.24), 0.006, "steel", 6))
        o.append(G.rbox("ubolt_plate", x, y, Z(0.122), 0.09, 0.11, 0.012, "underbody"))
        o.append(G.rbox("spring_seat", x, y, Z(0.1715), 0.06, 0.10, 0.017, m))
        # damper from the axle up into the wheel arch, dust boot on the top half
        o.append(tube("damper", (s * 0.60, y - 0.07, 0.20), (s * 0.60, y - 0.15, 0.60), 0.016, "steel", 10))
        o.append(tube("damper_boot", (s * 0.60, y - 0.11, 0.40), (s * 0.60, y - 0.15, 0.60), 0.028, m, 12))
    return o


def fuel_tank():
    o = [G.rbox("fuel_tank", 0.245, -0.775, Z(0.20), 0.39, 0.65, 0.075, "trim", bevel=0.02)]
    for yy in (-0.58, -0.97):
        o.append(G.rbox("tank_strap", 0.245, yy, Z(0.161), 0.42, 0.03, 0.006, "steel"))
        for x in (0.038, 0.452):  # strap ends turn up and bolt to the floor (h 0.245)
            o.append(G.rbox("tank_strap", x, yy, Z(0.205), 0.006, 0.03, 0.094, "steel"))
    o.append(tube("filler_hose", (0.42, -0.60, 0.21), (0.62, -0.40, 0.27), 0.022, "rubber", 10))
    return o


def spare_cradle(tyre=None):
    """the 9K's spare under the rear floor: a 13" space-saver lying level in a black steel cradle behind the axle,
    clear of the beam and the tailpipe, held up into the floor: its top (h 0.38) sits in the closed cavity between
    the floor tray (bottom h 0.25 at the front -> 0.357 at the tray's end, y -2.02) and the load floor (underside h
    0.39), so from below it reads as recessed into the floor, and its back edge stops ahead of the rear bumper (lower
    face h 0.331 from y -2.08) and the tow-bar mods' beam (y -2.03..-2.09, top h 0.27). Cradle: two straps under the
    tyre hinged to the floor at the front, a cross bar under the hub with the release bolt up through it, and a rear
    cross bar. tyre: Rockstar's (rockstar_tyre.fit mesh, axis x, centred) in place of the lathe's rubber, as vanilla
    draws a body spare (draugur misc_g: a vehicle_tire geometry like the road wheels')."""
    yc, r, th, slope = -1.74, 0.29, 0.14, 0.0  # centre, tyre radius / thickness, rise per metre rearward
    bot = lambda y: 0.24 + (yc - y) * slope  # tyre underside along the centre line
    prof = [(0.0, 0.050), (0.05, 0.050), (0.06, 0.035), (0.15, 0.035), (0.185, 0.022), (0.20, 0.012), (0.21, 0.006),
            (0.25, 0.0), (0.28, 0.010), (0.29, 0.035), (0.29, 0.105), (0.28, 0.130), (0.25, 0.140), (0.21, 0.134),
            (0.20, 0.128), (0.185, 0.118), (0.165, 0.095), (0.06, 0.088), (0.0, 0.088)]
    t = G.lathe("spare_tyre", prof, 32, ["grey", "rubber"], [0] * 5 + [1] * 9 + [0] * 4)  # 20 read as facets from behind
    o = [t]
    if tyre:
        bm = bmesh.new()
        bm.from_mesh(t.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == 1], context="FACES")
        bm.to_mesh(t.data)
        bm.free()
        tyre.transform(Matrix.Translation((th / 2, 0, 0)))  # lathe x 0..th
        o.append(bpy.data.objects.new("spare_rubber", tyre))
        bpy.context.scene.collection.objects.link(o[-1])
    for ob in o:
        ob.data.transform(Matrix.Translation(P((0, yc, bot(yc)))) @ Matrix.Rotation(-math.atan(slope), 4, "X")
                          @ Matrix.Rotation(-math.pi / 2, 4, "Y"))  # lathe x -> up, then the front dipped to the floor
    G.fix_normals(t)
    y0, y1 = yc + r + 0.01, yc - r + 0.01
    for x in (-0.11, 0.11):
        o.append(bar("cradle_strap", (x, y0, bot(y0) - 0.004), (x, y1, bot(y1) - 0.004), 0.04, 0.006, "trim"))
        o.append(bar("cradle_hinge", (x, y0, bot(y0) - 0.004), (x, y0 + 0.03, 0.26), 0.03, 0.006, "trim"))  # tray h 0.25
    for y in (yc, y1):
        o.append(bar("cradle_cross", (-0.13, y, bot(y) - 0.008), (0.13, y, bot(y) - 0.008), 0.035, 0.006, "trim"))
    o.append(tube("cradle_bolt", (0, yc, bot(yc) - 0.02), (0, yc, 0.345), 0.008, "steel", 8))
    return o


def front_end():
    y, m = D.FRONT_AXLE, "rubber"
    import pd_mount as PD  # sump + gearbox are the PD130's own; the shafts run from its diff flanges
    o = [G.rbox("crossmember", 0, 1.18, Z(0.215), 1.0, 0.07, 0.05, m, bevel=0.01)]
    for name, a, b in (("shaft_l", PD.point("ds_left"), (-0.66, y, D.WHEEL_R)), ("shaft_r", PD.point("ds_right"), (0.66, y, D.WHEEL_R))):
        o.append(tube(name, a, b, 0.016, "steel", 10))
        A, B = Vector(a), Vector(b)
        for t0, t1 in ((0.03, 0.18), (0.82, 0.97)):  # CV boots at both ends
            o.append(tube("cv_boot", tuple(A.lerp(B, t0)), tuple(A.lerp(B, t1)), 0.034, m, 12))
    for s in (-1, 1):
        for y0 in (1.20, 1.52):
            o.append(bar("lower_arm", (s * 0.30, y0, 0.205), (s * 0.64, y, 0.215), 0.05, 0.02, m))
        o.append(tube("tie_rod", (s * 0.45, 1.10, 0.22), (s * 0.64, 1.18, 0.30), 0.010, "steel", 8))
    o.append(tube("rack", (-0.45, 1.10, 0.22), (0.45, 1.10, 0.22), 0.018, "alu", 10))
    for s in (-1, 1):
        o.append(tube("rack_boot", (s * 0.30, 1.10, 0.22), (s * 0.45, 1.10, 0.22), 0.026, m, 12))
    return o


def arch_lips(ch):
    """black the wheel-arch return flanges: body-colour faces turned in toward the wheel (|n.x| < 0.5) in a band just
    inside the lip, whose ragged inner edge against the liner read as an olive sawtooth round every arch."""
    me = ch.data
    names = [m.name.split(".")[0] for m in me.materials]
    if "rubber" not in names:
        me.materials.append(G.MATS["rubber"])
        names.append("rubber")
    black, n = names.index("rubber"), 0
    for p in me.polygons:
        c = ch.matrix_world @ p.center
        if names[p.material_index] != "paint" or abs(p.normal.x) >= 0.5 or abs(c.x) < 0.68:
            continue
        for ya in (D.FRONT_AXLE, D.REAR_AXLE):
            # facing the wheel only: the outer lip's 6 mm roll faces away from it and showed as a black line round
            # the rear arches, 1-2 cm above the opening
            if 0.33 < math.hypot(c.y - ya, c.z - D.WHEEL_Z) < 0.46 and \
                    (ch.matrix_world.to_3x3() @ p.normal).dot(Vector((0, c.y - ya, c.z - D.WHEEL_Z))) < 0:
                p.material_index = black
                n += 1
                break
    return n


def floor_pokes(ch):
    """body-colour feet of the bought cab (B-pillar, x 0.5, y -0.14) poke 3 cm through the black floor tray and show as
    white specks from below: black the body-colour faces reaching under the floor inside the sills."""
    me, mw = ch.data, ch.matrix_world
    names = [m.name.split(".")[0] for m in me.materials]
    black, n = G.mat_index(me, "underbody"), 0
    for p in me.polygons:
        if names[p.material_index] not in ("paint", "shut"):
            continue
        vs = [mw @ me.vertices[v].co for v in p.vertices]
        if min(v.z for v in vs) - D.GROUND < 0.29 and all(abs(v.x) < 0.72 and -2.1 < v.y < 1.0 for v in vs):
            p.material_index = black
            n += 1
    return n


def caliper(s):
    """9K front brake caliper for hub_lf / hub_rf: the hub bones steer with the wheel but don't spin (vanilla cars
    hang their non-spinning wheel geometry there). Cast-iron floating caliper over the trailing top of the disc,
    between the steel wheel's spoke plate (wheel-space x <= -0.039) and the backing plate (x >= 0.052); seen through
    the vents (r 0.098-0.150)."""
    c = Vector((s * D.TRACK_HALF, D.FRONT_AXLE, D.WHEEL_Z))

    def W(xw, r, a):  # wheel space (x, + inboard; radius; angle up from rear-horizontal) -> world
        return c + Vector((-s * xw, -r * math.cos(a), r * math.sin(a)))

    n, a0, a1 = 8, math.radians(8), math.radians(58)
    prof = [(-0.035, 0.086), (-0.035, 0.136), (-0.028, 0.142), (0.022, 0.142), (0.022, 0.086)]  # (x, r) loop
    m = len(prof)
    verts = [W(xw, r, a0 + (a1 - a0) * i / n) for i in range(n + 1) for xw, r in prof]
    faces = [(k + j, k + (j + 1) % m, k + m + (j + 1) % m, k + m + j) for k in range(0, m * n, m) for j in range(m)]
    faces += [tuple(range(m - 1, -1, -1)), tuple(range(m * n, m * n + m))]
    body = G.mesh_obj("caliper", verts, faces, "exhaust")
    G.fix_normals(body)
    o = [body]
    for a in (a0 + 0.10, a1 - 0.10):  # guide-pin bolt heads on the inboard face
        o.append(G.cylinder("caliper_pin", W(0.027, 0.110, a), 0.008, 0.010, "x", "steel", 10))
    return G.join(o, "hub_lf" if s < 0 else "hub_rf")


def build(parts, spare=None):
    ch = parts["chassis"]
    print("[underbody] arch lip faces blacked:", arch_lips(ch), "floor pokes:", floor_pokes(ch), flush=True)
    o = exhaust(tailpipe_start(ch)) + rear_axle() + fuel_tank() + front_end() + spare_cradle(spare)
    low = min(min((ob.matrix_world @ v.co).z for v in ob.data.vertices) for ob in o) - D.GROUND
    assert low >= LOWEST - 1e-3, "underbody part hangs to h %.3f" % low
    for ob in o:
        G.smooth(ob, 40)
    import interior as INT
    # tail pipe from the rear box + the model's own tip on misc_a: the side-exit exhaust mod hides that bone
    tail = [ob for ob in o if ob.name.startswith(("ex_tail", "ex_hanger3"))]
    parts["misc_a"] = tailpipe_split(ch)
    INT.attach(parts, "misc_a", tail)
    INT.attach(parts, "chassis", [ob for ob in o if ob not in tail], lod=1)
    print("[underbody] parts", len(o), "lowest h %.3f" % low, flush=True)
    parts["hub_lf"], parts["hub_rf"] = caliper(-1), caliper(1)
