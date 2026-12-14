"""Engine bay for the purchased Caddy Mk2 body (called from import_bought.py, joined into the chassis).

With the bonnet open or torn off, the bought model shows an empty bay and, through the single-sided dash skin
(y ~1.05, culled from the front), straight into the cab. This closes the bay (body-colour firewall + inner wings
that follow the bonnet line, black scuttle tray) and fills it with a transverse 4-cylinder in the 9K layout:
gearbox on the left over the underbody's gearbox case, exhaust manifold at the front into the underbody downpipe,
radiator + fan behind the grille, air box, battery, brake servo, coolant and washer tanks.
Positions are (x, y, h): h is height above the tyre contact patch (dims.Z).
"""
import bmesh, bpy
from mathutils import Vector
import geom as G
import dims as D
import underbody as UB

Z = D.Z
FIREWALL_Y = 1.08
WING_X = 0.56
# bonnet underside at x 0.4 (probed), minus clearance for anything under it
BONNET = ((1.2, 1.018), (1.4, 0.978), (1.6, 0.94), (1.8, 0.89), (2.0, 0.823))


def bonnet_h(y):
    pts = BONNET
    if y <= pts[0][0]:
        return pts[0][1]
    for (y0, h0), (y1, h1) in zip(pts, pts[1:]):
        if y <= y1:
            return h0 + (h1 - h0) * (y - y0) / (y1 - y0)
    return pts[-1][1]


TRAY_X = 0.56  # = WING_X: walls straight down to it (a slope met the gearbox end)
# engine undertray (y, h): flat under the whole bay, then up under the bumper into the model's own front tray (h 0.27),
# whose bay part bought_tray() deletes to make room for the intercooler pipes
# (y, h, half width): a long shallow ramp (a steep one read as a slab under the bumper), tapering in at the front
# so its corners stay behind the bumper's rising lower edge (h 0.31 at x 0.55, y 2.08)
TRAY = ((FIREWALL_Y, 0.14, TRAY_X), (1.74, 0.14, TRAY_X), (1.93, 0.22, TRAY_X), (2.0, 0.25, 0.50), (2.06, 0.26, 0.40))
BOUGHT_TRAY = (1.66, 1.96, 0.20, 0.31)  # y0, y1, h0, h1 of the source model's underside slab inside the bay


def tray_h(y):
    for (y0, h0, _), (y1, h1, _) in zip(TRAY, TRAY[1:]):
        if y <= y1:
            return h0 + (h1 - h0) * max(0.0, y - y0) / (y1 - y0)
    return TRAY[-1][1]


def bought_tray(ch):
    """delete the source model's flat underside slab where it runs through the bay (over the new undertray)."""
    y0, y1, h0, h1 = BOUGHT_TRAY
    bm = bmesh.new()
    bm.from_mesh(ch.data)
    mw = ch.matrix_world
    dead = [f for f in bm.faces if abs(f.normal.z) > 0.7 and y0 < (mw @ f.calc_center_median()).y < y1
            and abs((mw @ f.calc_center_median()).x) < WING_X and h0 < (mw @ f.calc_center_median()).z - D.GROUND < h1]
    bmesh.ops.delete(bm, geom=dead, context="FACES")
    bm.to_mesh(ch.data)
    bm.free()
    return len(dead)


def undertray():
    """black plastic engine undertray, 10 mm thick, closing the bay floor between the inner wings' lower edges."""
    rings = [[Vector((x, y, Z(h + dh))) for x, dh in ((-w, -0.005), (w, -0.005), (w, 0.005), (-w, 0.005))] for y, h, w in TRAY]
    ob = G.rings_to_obj("undertray", rings, True, "underbody", cap_front=True, cap_rear=True)
    G.fix_normals(ob)
    return [ob]

def box(name, x, y, h, sx, sy, sz, mat, bevel=0.0):
    return G.rbox(name, x, y, Z(h), sx, sy, sz, mat, bevel=bevel)


def inner_wing(s, bvh):
    """wall from the undertray's edge (x = s*TRAY_X), sloping out to x = s*WING_X at h 0.32 (clear of the driveshaft),
    then vertical up under the bonnet, then a flange out to the wing, stopping 12 mm short of its skin (bvh: the
    chassis); both sides. Below h 0.56 it is the black underseal of the wheel well: a wall stopping at h 0.66 left
    the well open and the road showed through the bay."""
    bm = bmesh.new()
    ys = [FIREWALL_Y + i * (1.93 - FIREWALL_Y) / 8 for i in range(9)]
    rows = []
    for y in ys:
        top = bonnet_h(y) - 0.07
        hit = bvh.ray_cast(Vector((s * WING_X, y, Z(top - 0.03))), Vector((s, 0, 0)), 0.4)[0]
        # the wing tucks in at the front (|x| 0.77 at y 1.93); the front row passes under its edge into the lamp
        # recess, so a miss keeps the row behind's reach
        out = min(0.80, abs(hit.x) - 0.012) if hit else (rows[-1][-1].co.x * s if rows else 0.80)
        assert out > WING_X + 0.05, "inner wing flange at y %.2f only reaches x %.3f" % (y, out)
        rows.append([bm.verts.new((s * TRAY_X, y, Z(tray_h(y))))] + [bm.verts.new((s * WING_X, y, Z(h))) for h in (0.32, 0.56)] +
                    [bm.verts.new((s * WING_X, y, Z(top))), bm.verts.new((s * out, y, Z(top - 0.03)))])
    for a, b in zip(rows, rows[1:]):
        for i in range(4):
            f = bm.faces.new((a[i], b[i], b[i + 1], a[i + 1]) if s > 0 else (a[i + 1], b[i + 1], b[i], a[i]))
            f.material_index = 1 if i < 2 else 0
    me = bpy.data.meshes.new("inner_wing")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("inner_wing", me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(G.MATS["shut"])
    me.materials.append(G.MATS["underbody"])
    import interior as INT
    INT.two_sided(ob, 0.003)
    for p in me.polygons:  # the wheel-well side (and the flange's underside) is underseal all the way up: body colour
        if s * p.normal.x > 0.5 or p.normal.z < -0.5:  # showed through the front arch above the tyre
            p.material_index = 1
    # strut top cap on the flange
    return [ob, G.cylinder("strut_top", (s * 0.66, D.FRONT_AXLE, Z(bonnet_h(D.FRONT_AXLE) - 0.095)), 0.055, 0.03, "z", "rubber", 16),
            G.cylinder("strut_nut", (s * 0.66, D.FRONT_AXLE, Z(bonnet_h(D.FRONT_AXLE) - 0.075)), 0.012, 0.02, "z", "steel", 6)]


def shell(bvh):
    w = 2 * WING_X - 0.003  # ends inside the inner wings' 3 mm sandwich (at WING_X it lay on the well-side face)
    o = [box("firewall", 0, FIREWALL_Y, 0.62, w, 0.012, 0.70, "shut"),
         box("scuttle", 0, FIREWALL_Y + 0.07, bonnet_h(1.2) - 0.07, 1.56, 0.14, 0.03, "trim"),
         box("firewall_pad", 0, FIREWALL_Y + 0.012, 0.55, 0.80, 0.012, 0.42, "carpet")]  # felt sound-deadening mat
    for i in range(7):
        o.append(box("scuttle_slot", -0.42 + i * 0.14, FIREWALL_Y + 0.06, bonnet_h(1.2) - 0.054, 0.10, 0.012, 0.004, "rubber"))
    o += inner_wing(-1, bvh) + inner_wing(1, bvh) + undertray()
    return o


def lock_carrier(bvh):
    """what sits on the black composite lock carrier across the front (the bought model's plain slab, top h ~0.80):
    the bonnet latch with its safety hook, two screw-in rubber bump stops, the prop rod in its clips."""
    from mathutils import Vector as V

    def top(x, y):  # carrier surface under (x, y)
        hit = bvh.ray_cast(V((x, y, Z(1.2))), V((0, 0, -1)))[0]
        return hit.z - Z(0) if hit else 0.797
    y = 1.955  # the closed bonnet is only ~4 cm above the carrier here: nothing stands more than 2 cm proud
    h = top(0, y)
    o = [box("latch", 0, y, h + 0.004, 0.075, 0.045, 0.014, "steel", 0.003),  # sunk into the carrier
         box("latch_jaw", 0, y - 0.024, h + 0.012, 0.026, 0.006, 0.012, "trim"),
         UB.bar("latch_hook", (0.0, y - 0.036, h + 0.002), (0.0, y - 0.036, h + 0.016), 0.012, 0.003, "steel"),
         UB.bar("latch_hook_tip", (0.0, y - 0.036, h + 0.016), (0.0, y - 0.05, h + 0.019), 0.012, 0.003, "steel")]
    for sx in (-0.30, 0.30):
        hb = top(sx, y)
        o += [G.cylinder("bump_stop", (sx, y, Z(hb + 0.009)), 0.013, 0.010, "z", "rubber", 14),
              G.cylinder("bump_stop_nut", (sx, y, Z(hb + 0.002)), 0.011, 0.004, "z", "steel", 6)]
    yr = 1.985  # prop rod: pivot on the right, lies along the carrier in two clips
    on = lambda x, yy=yr: (x, yy, top(x, yy) + 0.003)  # noqa: E731  (the carrier isn't level)
    o.append(tube_bar("prop_rod", [on(0.40), on(0.15), on(-0.10), on(-0.30)], 0.003, "steel"))
    o.append(tube_bar("prop_rod_end", [on(-0.30), on(-0.33, yr - 0.012)], 0.003, "steel"))  # hooked end, toward the bay
    o.append(box("prop_rod_pivot", *on(0.41), 0.02, 0.02, 0.006, "trim", 0.002))
    for cx in (-0.20, 0.15):
        o.append(box("prop_rod_clip", *on(cx), 0.016, 0.012, 0.006, "yellow", 0.001))
    # release cable: along the carrier, over its back edge and down the driver's side to the bulkhead
    o.append(wire("bonnet_cable", [(-0.04, y, h + 0.004), (-0.25, y - 0.02, h + 0.004), (-0.36, 1.90, 0.785),
                                   (-0.51, 1.80, 0.78), (-0.51, 1.40, 0.82), (-0.50, FIREWALL_Y + 0.02, 0.86)], 0.004, "trim"))
    return o


def tube_bar(name, pts, r, mat):
    """a thin rod through (x, y, h) points."""
    return wire(name, pts, r, mat, 8)


IC = (-0.45, 1.88, 0.42)  # side-mount core: x -0.50..-0.40, h 0.28..0.56, beside the radiator ahead of the left wheel


def engine():
    """the PD130 (parts/engines/pd130, placed by pd_mount) with its side-mount intercooler beside the radiator."""
    import pd_mount as PD
    o = PD.build()
    ic = IC
    o += [box("ic_core", ic[0], ic[1], ic[2], 0.10, 0.05, 0.28, "ecore"),
          box("ic_tank_t", ic[0], ic[1], ic[2] + 0.155, 0.11, 0.06, 0.04, "ealu", 0.008),
          box("ic_tank_b", ic[0], ic[1], ic[2] - 0.155, 0.11, 0.06, 0.04, "ealu", 0.008)]
    for k in range(7):  # fins proud of the core face, as on the FMIC mod
        o.append(box("ic_fin", ic[0], ic[1] - 0.027, ic[2] - 0.12 + k * 0.04, 0.095, 0.004, 0.003, "alu"))
    return o


def cooling():
    o = [box("radiator", 0, 1.915, 0.58, 0.62, 0.035, 0.34, "ecore"),
         box("rad_tank_l", -0.33, 1.915, 0.58, 0.04, 0.05, 0.36, "rubber"),
         box("rad_tank_r", 0.33, 1.915, 0.58, 0.04, 0.05, 0.36, "rubber"),
         G.cylinder("fan_shroud", (-0.08, 1.885, Z(0.58)), 0.16, 0.03, "y", "eplastic", 24),
         G.cylinder("fan_motor", (-0.08, 1.865, Z(0.58)), 0.045, 0.05, "y", "alu", 16)]
    for i in range(5):  # fan blades
        import math
        a = i * 2 * math.pi / 5
        o.append(UB.bar("fan_blade", (-0.08, 1.872, 0.58), (-0.08 + 0.14 * math.cos(a), 1.872, 0.58 + 0.14 * math.sin(a)),
                        0.045, 0.006, "rubber"))
    o.append(box("coolant_tank", 0.44, 1.26, 0.72, 0.12, 0.16, 0.12, "white", 0.02))
    o.append(G.cylinder("coolant_cap", (0.44, 1.26, Z(0.79)), 0.03, 0.025, "z", "rubber", 16))
    return o


def ancillaries():
    o = [box("air_box", 0.44, 1.80, 0.71, 0.20, 0.24, 0.16, "eplastic", 0.03),  # front right, ahead of the belt end
         box("battery", -0.38, 1.66, 0.69, 0.18, 0.26, 0.18, "eplastic", 0.01),
         box("battery_tray", -0.38, 1.66, 0.595, 0.22, 0.30, 0.012, "rubber"),
         G.cylinder("term_pos", (-0.42, 1.58, Z(0.79)), 0.012, 0.025, "z", "red", 10),
         G.cylinder("term_neg", (-0.42, 1.74, Z(0.79)), 0.012, 0.025, "z", "rubber", 10),
         G.cylinder("servo", (-0.34, FIREWALL_Y + 0.05, Z(0.70)), 0.11, 0.08, "y", "rubber", 24),
         G.cylinder("master_cyl", (-0.34, FIREWALL_Y + 0.15, Z(0.70)), 0.025, 0.12, "y", "alu", 12),
         box("brake_fluid", -0.34, FIREWALL_Y + 0.15, 0.76, 0.08, 0.07, 0.06, "white", 0.01),
         G.cylinder("brake_cap", (-0.34, FIREWALL_Y + 0.15, Z(0.80)), 0.02, 0.02, "z", "yellow", 12),
         box("battery_lid", -0.34, 1.66, 0.783, 0.08, 0.22, 0.008, "eplastic", 0.002),  # cell-cap strip
         box("air_box_seam", 0.44, 1.80, 0.745, 0.206, 0.246, 0.008, "eplastic", 0.004),  # lid joint
         G.cylinder("air_box_maf", (0.47, 1.658, Z(0.70)), 0.034, 0.045, "y", "eplastic", 18),  # air-mass meter
         box("air_box_maf_plug", 0.47, 1.658, 0.739, 0.022, 0.03, 0.016, "eplastic", 0.002)]
    for k in range(6):
        o.append(G.cylinder("battery_cap", (-0.34, 1.585 + k * 0.03, Z(0.790)), 0.009, 0.006, "z", "eplastic", 10))
    for sx in (-1, 1):  # spring clips holding the lid on
        for yc in (1.74, 1.86):
            o.append(box("air_box_clip", 0.44 + sx * 0.104, yc, 0.745, 0.006, 0.018, 0.04, "steel", 0.001))
    import pd_mount as PD
    st = PD.to_van((-0.395, 0.182, 0.085))  # starter terminal
    o.append(wire("battery_lead", [(-0.42, 1.58, 0.80), (-0.50, 1.56, 0.76), (-0.51, 1.62, 0.56), (st[0] - 0.05, st[1], st[2] + 0.02), st],
                  0.007, "red"))
    return o


def wire(name, pts, r, mat, sides=6, per_seg=4):
    """thin smooth tube through (x, y, h) points (Catmull-Rom), for pipes and cables too thin for ball joints."""
    import math
    c = [Vector(p) for p in G.sample_curve([UB.P(p) for p in pts], per_seg)]
    rings = []
    for i, p in enumerate(c):
        t = (c[min(i + 1, len(c) - 1)] - c[max(i - 1, 0)]).normalized()
        u = t.orthogonal().normalized()
        w = t.cross(u)
        rings.append([p + (u * math.cos(a) + w * math.sin(a)) * r for a in (2 * math.pi * k / sides for k in range(sides))])
    return G.rings_to_obj(name, rings, True, mat, cap_front=True, cap_rear=True)


def diesel():
    """body side of the diesel: fuel filter on the right inner wing (lines down behind the engine), the engine
    harness along the firewall. A PD has no injection pump, injector pipes or throttle cable."""
    o = [G.cylinder("fuel_filter", UB.P((0.48, 1.43, 0.66)), 0.04, 0.12, "z", "steel", 16),
         box("filter_bracket", 0.515, 1.43, 0.66, 0.01, 0.06, 0.10, "rubber")]
    import pd_mount as PD  # to the tandem pump's line ends, along the firewall behind the engine
    for name, a, end, dy in (("fuel_feed", (0.48, 1.43, 0.72), (-0.27, -0.16, 0.30), 0.0), ("fuel_return", (0.47, 1.40, 0.72), (-0.285, -0.16, 0.285), 0.015)):
        e = PD.to_van(end)
        o.append(wire(name, [a, (0.40, 1.24 + dy, 0.75), (0.0, 1.22 + dy, 0.75), (e[0] + 0.02, e[1] - 0.06, e[2] + 0.03), e], 0.005, "ehose"))
    o.append(wire("harness", [(-0.46, FIREWALL_Y + 0.025, 0.80), (-0.20, FIREWALL_Y + 0.025, 0.78),
                              (0.10, FIREWALL_Y + 0.025, 0.78), (0.40, FIREWALL_Y + 0.025, 0.80)], 0.009, "rubber", 8))
    return o


COVER_BOX = ((-0.18, 1.37, 0.66), (0.34, 1.78, 1.2))  # over the engine cover: no hose or pipe runs across it
ROUTES = {}  # name -> ((x, y, h) points, radius), filled by plumbing(); the hose and intercooler mods reuse the runs


def plumbing(solids, body):
    """route the coolant hoses, boost pipes and intake duct round everything else in the bay (router.py), biggest first;
    each run keeps clear of the ones before it."""
    import pd_mount as PD
    import router as R
    trees, avoid = [R.tree(solids), R.tree([body])], []
    top, bot, air = PD.point("rad_top"), PD.point("rad_bottom"), PD.point("air_in")
    out, inn, ic = PD.point("ic_out"), PD.point("ic_in"), IC
    runs = [("ic_pipe_hot", out, (ic[0] + 0.06, ic[1], ic[2] - 0.155), 0.028, (0, 0, -1), (1, 0, 0)),  # bottom tank side spigot
            ("ic_pipe_cold", (ic[0], ic[1] - 0.025, ic[2] - 0.06), inn, 0.028, (0, -1, 0), (0, 0, -1)),  # out of the back
            ("intake_duct", (0.47, 1.635, 0.70), (air[0] + 0.015, air[1], air[2]), 0.028, (0, -1, 0), (0, 0, 1)),  # + elbow
            ("hose_top", top, (-0.33, 1.89, 0.70), 0.02, (0, 1, 0), (0, -1, 0)),  # head outlet -> radiator's left tank
            ("hose_bottom", bot, (0.33, 1.89, 0.44), 0.02, (0, 1, 0), (0, -1, 0)),  # crossflow: back from the right tank
            ("coolant_hose", (0.42, 1.34, 0.68), (top[0], top[1] + 0.03, top[2] + 0.035), 0.012, (0, 1, 0), (0, 0, 1))]
    o = []
    for name, a, b, r, da, db in runs:
        pts = R.route(a, b, r, trees, da, db, avoid, ceiling=lambda y: bonnet_h(y) - 0.035, keep_out=[COVER_BOX])  # pad
        if pts is None:
            print("[engine_bay] NO ROUTE", name, flush=True)
            pts = [a, b]
        if name == "intake_duct":  # the turbo inlet faces the inner wing 5 cm away: a moulded elbow turns the duct up
            pts = pts + [air]
        print("[engine_bay] route", name, [tuple(round(v, 2) for v in p) for p in pts], flush=True)
        ROUTES[name] = (pts, r)
        avoid.append(R.run_tree(pts, r))
        o.append(wire(name, pts, r, "ehose", 10 if r > 0.015 else 6))
    return o


def bonnet_underside(bonnet):
    """what shows with the bonnet up instead of a bare painted sheet: a felt insulation pad, cushioned down to its edges,
    inside a stamped stiffener rib, both projected onto the bonnet's underside (as the old self-built model had)."""
    import math
    bvh = G.bvh_of([bonnet])

    def span(axis, fixed):  # extent of the sheet itself along x or y, by rays up (the vertex bounds take in hinges/jets)
        got = []
        for i in range(161):
            t = -1.2 + 3.6 * i / 160 if axis == "y" else -1.0 + 2.0 * i / 160
            o = Vector((fixed, t, Z(0.45))) if axis == "y" else Vector((t, fixed, Z(0.45)))
            if bvh.ray_cast(o, Vector((0, 0, 1)))[0] is not None:
                got.append(t)
        return min(got), max(got)
    y0, y1 = span("y", 0.0)
    x0, x1 = span("x", (y0 + y1) / 2)
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2 - 0.05, (x1 - x0) / 2 * 0.80, (y1 - y0) / 2 * 0.66  # clear of the curled nose

    def at(x, y):  # below the bonnet, rays go up
        return Vector((cx + x * hx, cy + y * hy, Z(0.45)))

    def cushion(u, v):
        t = min(min(u, 1 - u, v, 1 - v) * 2 / 0.12, 1.0)
        return 0.013 * t * t * (3 - 2 * t)
    up = Vector((0, 0, 1))
    pad = G.project_patch("bonnet_pad", bvh, lambda u, v: at(*G.squircle(u, v, 6.0)), 28, 18, up, 0.002, "carpet",
                          depth_fn=cushion)

    def rim(u, v):  # u round the pad's outline, v across the rib
        t, s = 2 * math.pi * u, 1.03 + 0.07 * v
        c, n = math.cos(t), math.sin(t)
        return at(math.copysign(abs(c) ** (2 / 6.0), c) * s, math.copysign(abs(n) ** (2 / 6.0), n) * s)
    frame = G.project_patch("bonnet_frame", bvh, rim, 96, 4, up, 0.002, "shut", depth_fn=lambda u, v: 0.009 * math.sin(math.pi * v))
    low = min(min((o.matrix_world @ v.co).z for v in o.data.vertices) for o in (pad, frame))
    high = max(max((o.matrix_world @ v.co).z for v in o.data.vertices) for o in (pad, frame))
    assert high < Z(1.1), "bonnet pad/frame ray missed the bonnet (vertex at h %.2f)" % (high - Z(0))  # was a 1.9 m sheet
    print("[engine_bay] bonnet pad + frame, lowest point h %.3f" % (low - Z(0)), flush=True)
    return [pad, frame]


STOCK = {"misc_c": ("pd_cover",), "misc_d": ("air_box", "intake_duct"), "misc_f": ("hose_top", "hose_bottom", "coolant_hose"),
         "misc_g": ("ic_",),  # engine cover / air box + duct / coolant hoses / side-mount intercooler + its pipes
         "misc_o": ("pd_intake_manifold", "pd_intake_bolts", "pd_flap_", "pd_vacuum_hose", "pd_egr_pipe"),  # cast inlet, EGR
         "misc_p": ("pd_compressor",)}  # the turbo's cast compressor cover (Hybrid Turbo)


def _rrect(x0, x1, h0, h1, r, n_side=6, n_arc=4):
    """rounded rectangle in (|x|, h), a fixed point count whatever the size so two of them loft point to point."""
    import math
    corners = (((x1 - r, h1 - r), 0), ((x0 + r, h1 - r), 90), ((x0 + r, h0 + r), 180), ((x1 - r, h0 + r), 270))
    at = lambda c, a: (c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a)))  # noqa: E731
    pts = []
    for i, (c, a0) in enumerate(corners):
        pts += [at(c, a0 + 90 * k / n_arc) for k in range(n_arc + 1)]
        e, s = pts[-1], at(*corners[(i + 1) % 4])
        pts += [(e[0] + (s[0] - e[0]) * k / n_side, e[1] + (s[1] - e[1]) * k / n_side) for k in range(1, n_side)]
    return pts


HL_BACK_Y = 1.905  # rear face of the headlamp housings: clear of the lock carrier's shelf (h 0.767+ at y 1.91)
HL_BULBS = ((0.509, 0.726, 0.032), (0.636, 0.726, 0.036), (0.752, 0.724, 0.017))  # dipped, main, indicator: |x|, h, cap r


def headlamp_backs(parts):
    """the black plastic rear housing the bought headlamp units lack (from the bay you looked through the lamp): a
    shell from just behind each lens back to a flat rear face, rubber dust caps over the dipped and main bulbs and the
    indicator's twist socket, each with a plug and leads into a loom, and two beam adjusters on top."""
    o = []
    for sx in (-1, 1):
        bvh = G.bvh_of([parts["headlight_l" if sx < 0 else "headlight_r"], parts["indicator_lf" if sx < 0 else "indicator_rf"]])
        cx, ch = 0.62, 0.726

        def glass_y(x, h):  # lens surface, probed 1 cm in from the outline
            x, h = x + (cx - x) * 0.01 / max(abs(cx - x), 0.01), h + (ch - h) * 0.01 / max(abs(ch - h), 0.01)
            hit = bvh.ray_cast(Vector((sx * x, 2.6, Z(h))), Vector((0, -1, 0)), 1.0)[0]
            return hit.y if hit else None
        front, back, last = [], [], 2.0
        for (x, h), (bx, bh) in zip(_rrect(0.447, 0.792, 0.671, 0.781, 0.015), _rrect(0.475, 0.765, 0.686, 0.757, 0.022)):
            y = glass_y(x, h)
            last = y - 0.006 if y else last
            front.append(Vector((sx * x, last, Z(h))))
            back.append(Vector((sx * bx, HL_BACK_Y, Z(bh))))
        c0 = Vector((sx * cx, 1.98, Z(ch)))
        mid = [a.lerp(b, 0.45) for a, b in zip(front, back)]
        mid = [m + (m - Vector((c0.x, m.y, c0.z))).normalized() * 0.004 for m in mid]  # moulded, not a straight loft
        shell = G.rings_to_obj("hl_housing", [front, mid, back], True, "trim", cap_rear=True)
        G.orient_faces(shell, lambda c: c - c0)
        G.smooth(shell, 40)
        import interior as INT
        o.append(INT.two_sided(shell, 0.002))  # its inside shows through the lens round the bowls
        loom = []
        for x, h, r in HL_BULBS:
            y = HL_BACK_Y
            o += [G.cylinder("hl_cap_flange", (sx * x, y - 0.002, Z(h)), r + 0.005, 0.004, "y", "rubber", 20),
                  G.cylinder("hl_cap", (sx * x, y - 0.012, Z(h)), r, 0.020, "y", "rubber", 20),
                  box("hl_plug", sx * x, y - 0.029, h, 0.6 * r + 0.008, 0.014, 0.6 * r + 0.006, "trim", 0.002)]
            for dx in (-0.004, 0.004):  # two leads out of the plug, down and inboard to the loom under the housing
                loom.append(wire("hl_lead", [(sx * (x + dx), y - 0.036, h), (sx * (x + dx), y - 0.05, h - 0.02),
                                             (sx * (x - 0.02 + dx), y - 0.055, 0.668), (sx * 0.47, y - 0.05 + dx, 0.664)],
                                 0.0022, "rubber", sides=4, per_seg=2))  # 2 mm: 12 of them, 50 tris each, not 150
        o += loom
        o.append(wire("hl_loom", [(sx * 0.47, HL_BACK_Y - 0.05, 0.664), (sx * 0.43, HL_BACK_Y - 0.08, 0.66),
                                  (sx * 0.42, 1.76, 0.63), (sx * 0.42, 1.70, 0.58)], 0.006, "rubber"))
        top = lambda y: 0.781 + (0.757 - 0.781) * (glass_y(0.62, 0.78) - 0.006 - y) / (glass_y(0.62, 0.78) - 0.006 - HL_BACK_Y)
        for x, y in ((0.49, 1.94), (0.74, 1.93)):  # beam adjusters: a boss and a slotted screw head on top
            h = top(y)
            o += [G.cylinder("hl_adj_boss", (sx * x, y, Z(h + 0.004)), 0.010, 0.010, "z", "trim", 12),
                  G.cylinder("hl_adj_screw", (sx * x, y, Z(h + 0.011)), 0.0065, 0.005, "z", "steel", 10)]
    return o


def build(parts):
    import pd_mount as PD
    PD.init_mats()  # textured engine-bay materials, also for the bay parts below
    body = G.bvh_of([parts["chassis"]])
    o = shell(body) + engine() + cooling() + ancillaries() + diesel() + lock_carrier(body) + headlamp_backs(parts)
    print("[engine_bay] bought tray faces deleted", bought_tray(parts["chassis"]), flush=True)
    o += plumbing(o, parts["chassis"])
    for ob in o:
        if ob.name.startswith(("hose", "intake_duct", "coolant_hose", "ic_pipe", "fuel_", "harness", "battery_lead", "fan_shroud",
                               "servo")):  # pd_ parts come pre-shaded
            G.smooth(ob, 40)
    tops = {ob.name: max((ob.matrix_world @ v.co).z - D.GROUND - bonnet_h((ob.matrix_world @ v.co).y) for v in ob.data.vertices)
            for ob in o}
    worst = max(tops, key=tops.get)
    top = tops[worst]
    assert top < -0.02, "engine bay part %s pokes into the bonnet by %.3f" % (worst, top + 0.02)
    clashes(o)
    import interior as INT
    for bone, pre in STOCK.items():  # stock pieces the engine-bay mods replace go on their own bones (turnOffBones)
        mine = [ob for ob in o if ob.name.startswith(pre)]
        o = [ob for ob in o if ob not in mine]
        for ob in mine:
            if not ob.data.uv_layers:
                ob.data.uv_layers.new(name="UVMap")
        parts[bone] = G.join(mine, bone)
        print("[engine_bay]", bone, len(mine), "objects", flush=True)
    shell_ = [ob for ob in o if ob.name.startswith(("firewall", "scuttle", "inner_wing", "undertray"))]  # closes the bay
    INT.attach(parts, "chassis", shell_)
    INT.attach(parts, "chassis", [ob for ob in o if ob not in shell_], lod=1)
    INT.attach(parts, "bonnet", bonnet_underside(parts["bonnet"]), lod=1)
    print("[engine_bay] parts", len(o), "closest to bonnet %.3f" % top, flush=True)


def clashes(o):
    """print the van's bay parts that cut into the PD130 (hoses meant to plug onto it excepted)."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    tree = {ob.name: BVHTree.FromObject(ob, dg) for ob in o}
    pd = [ob for ob in o if ob.name.startswith("pd_")]
    plug = ("hose", "intake_duct", "coolant_hose", "ic_pipe", "shaft", "battery_lead", "fuel_")
    for ob in o:
        if ob.name.startswith("pd_") or ob.name.startswith(plug):
            continue
        hits = sorted({e.name for e in pd if tree[ob.name].overlap(tree[e.name])})
        if hits:
            print("[engine_bay] CLASH", ob.name, "x", ", ".join(hits), flush=True)
