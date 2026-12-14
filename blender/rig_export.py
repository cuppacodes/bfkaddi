"""Rig the built BF Kaddi model for GTA V and export it with Sollumz.

blender -b build/bfkaddi_model.blend --python blender/rig_export.py -- <template.yft> <out_dir> <tex_dir>

The template is any working add-on car .yft. Only its *structure* is reused (skeleton bone set, fragment physics
groups, door joint limits, collision material/mass settings, shared vehshare shader materials). Every mesh, collision
shape and bone position comes from this project's model.
"""
import bpy, bmesh, sys, os, math, struct, json
import numpy as np
from mathutils import Vector, Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dims as BM  # measured dimensions of the purchased model (import_bought.py)
from bl_ext.user_default.sollumz.sollumz_properties import LODLevel

argv = sys.argv[sys.argv.index("--") + 1:]
TEMPLATE, OUTDIR, TEXDIR = argv[:3]
NAME = "bfkaddi"
os.makedirs(OUTDIR, exist_ok=True)
os.makedirs(TEXDIR, exist_ok=True)
Z = BM.Z

# light id stored in vertex colour alpha (GTA V vehicle convention)
DIAL_RT = "script_rt_dials_cavalcade"  # render target of vehicles.meta <dashboardType> VDT_CAVALCADE
LIGHT_IDS = {
    "headlight_l": 1, "headlight_r": 2, "taillight_l": 3, "taillight_r": 4,
    "indicator_lf": 5, "indicator_rf": 6, "indicator_lr": 7, "indicator_rr": 8,
    "brakelight_l": 9, "brakelight_r": 10, "reversinglight_l": 12, "reversinglight_r": 13,
}


def log(*a):
    print("[rig]", *a, flush=True)


# ------------------------------------------------------------------ textures
import functools
import textures as TX
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "parts", "wheels"))
import rockstar_tyre as RT  # parts/wheels (git submodule parts/: cuppacodes/vehicle-parts)

# simple vehicle_mesh materials: build material name -> kaddi_<name> with its own colour + spec (textures.SOLIDS/SPECS)
SIMPLE_MATS = ["alu", "white", "red", "yellow", "exhaust", "pgrey", "amber"]
TEX_SOLIDS = ["kaddi_trim", "kaddi_rubber", "kaddi_chrome", "kaddi_steel",
              "kaddi_hubcap", "kaddi_grey"] + ["kaddi_" + n for n in SIMPLE_MATS]
# patterned interior materials: key -> (diffuse, normal, spec RGB, metres per texture tile)
DETAIL = {
    "cloth": (TX.cloth_diffuse, TX.cloth_normal, (0.03, 0.08, 0.20), 0.15),  # x interior trim colour in game
    "seat": (TX.seat_diffuse, TX.seat_normal, (0.03, 0.08, 0.20), 0.25),  # bolsters, backs, pleats
    "mat": (TX.mat_diffuse, TX.mat_normal, (0.08, 0.25, 0.35), 0.40),
    "carpet": (TX.carpet_diffuse, TX.carpet_normal, (0.02, 0.05, 0.15), 0.25),
    "lining": (TX.hardboard_diffuse, TX.hardboard_normal, (0.05, 0.12, 0.20), 0.50),
    "headliner": (TX.headliner_diffuse, TX.headliner_normal, (0.03, 0.08, 0.20), 0.20),
    "interior": (TX.dash_diffuse, TX.grain_normal, (0.10, 0.30, 0.40), 0.15),
    "ply": (TX.ply_diffuse, TX.hex_normal, (0.06, 0.15, 0.20), 0.20),
}
# engine bay (PD130 + bay parts): one generator gives (diffuse, normal, spec); metres per tile
ENGINE_TEX = {"ecast": (TX.cast_iron, 0.25), "ealu": (TX.cast_alu, 0.25), "eplastic": (TX.stipple_plastic, 0.15),
              "ehose": (TX.hose_rubber, 0.15), "eheat": (TX.heat_iron, 0.25), "ecore": (TX.core_fins, 0.12)}
# surfaces that were flat colour: black trim (same 15.4 cm tile as its grain normal), underseal, rubber, exhaust run
ENGINE_TEX.update({"trim": (TX.trim_plastic, 2.0 / 13.0), "underbody": (TX.underseal, 0.30), "rubber": (TX.hose_rubber, 0.15),
                   "exhaust": (TX.exhaust_steel, 0.25)})
# engine-bay mods (mods.MOD_MATS has the same keys and colours for Blender)
_P = functools.partial
ENGINE_TEX.update({"sil_red": (_P(TX.silicone, (0.62, 0.05, 0.04)), 0.15), "sil_blue": (_P(TX.silicone, (0.05, 0.20, 0.62)), 0.15),
                   "sil_yellow": (_P(TX.silicone, (0.85, 0.62, 0.04)), 0.15), "crackle": (_P(TX.crackle_paint, (0.50, 0.04, 0.03)), 0.10),
                   "cone_red": (_P(TX.cone_gauze, (0.60, 0.05, 0.05)), 0.05), "cone_blue": (_P(TX.cone_gauze, (0.06, 0.18, 0.60)), 0.05)})
# the last flat swatches: steel, chrome, extruded alloy, coloured plastics (colours = TX.SOLIDS)
_C = {k[6:]: v for k, v in TX.SOLIDS.items()}
ENGINE_TEX.update({"steel": (_P(TX.brushed_metal, _C["steel"], 0.70), 0.15), "alu": (_P(TX.brushed_metal, (0.55, 0.55, 0.56), 0.55, seed=425), 0.20),
                   "chrome": (TX.polished_chrome, 0.30), "grey": (_P(TX.moulded, _C["grey"]), 0.15)})
ENGINE_TEX.update({k: (_P(TX.moulded, _C[k], seed=450 + i), 0.15) for i, k in enumerate(("white", "red", "yellow", "amber", "pgrey"))})
ENGINE_TEX["gloss"] = (TX.gloss_plastic, 0.15)  # was mapped onto the grained trim
for _k, (_fn, _m) in ENGINE_TEX.items():
    _fn = functools.lru_cache(None)(_fn)  # one generator call per material
    DETAIL[_k] = (lambda f=_fn: f()[0], lambda f=_fn: f()[1], lambda f=_fn: f()[2], _m)
# the original GTA V BF badge sheet (surfer.ytd), see interior.py
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "gta")
BADGE_SRC = {"kaddi_bfbadge": "surfer_badges.png", "kaddi_bfbadge_n": "surfer_badges_n.png"}


def make_textures():
    paths = {}
    p = os.path.join(TEXDIR, "kaddi_lights.dds")
    TX.write_dds(p, TX.lights_atlas())
    paths["kaddi_lights"] = p
    for name in TEX_SOLIDS:
        p = os.path.join(TEXDIR, name + ".dds")
        TX.write_dds(p, TX.solid(name))
        paths[name] = p
        p = os.path.join(TEXDIR, name + "_s.dds")
        TX.write_dds(p, TX.spec(name))
        paths[name + "_s"] = p
    extra = {
        "kaddi_flat_n": TX.flat_normal(),
        "kaddi_rim": TX.rim_atlas(TX.SOLIDS),
        "kaddi_rim_s": TX.rim_atlas(TX.SPECS),
        "kaddi_grain_n": TX.grain_normal(),
        "kaddi_hex_n": TX.hex_normal(),
        "kaddi_smoke": TX.plain((0.035, 0.038, 0.042), 16, 16),  # smoked acrylic (wind deflectors), alpha below
    }
    extra["kaddi_smoke"][..., 3] = 0.80
    for key, (dif, nrm, spc, _) in DETAIL.items():
        extra["kaddi_" + key] = dif()
        extra["kaddi_" + key + "_n"] = nrm()
        sp = spc() if callable(spc) else TX.plain(spc, 16, 16)
        while sp.shape[0] > 256:  # spec is low-frequency: 512^2 maps cost 4x the memory for no visible gain
            h, w = sp.shape[:2]
            sp = sp.reshape(h // 2, 2, w // 2, 2, sp.shape[2]).mean((1, 3))
        extra["kaddi_" + key + "_s"] = sp
    for name, fn in BADGE_SRC.items():
        img = bpy.data.images.load(os.path.join(ASSETS, fn))
        w, h = img.size
        extra[name] = np.array(img.pixels[:], np.float32).reshape(h, w, 4)[::-1].copy()  # bottom-up -> row 0 = top
        bpy.data.images.remove(img)
    for name, arr in extra.items():
        p = os.path.join(TEXDIR, name + ".dds")
        TX.write_dds(p, arr)
        paths[name] = p
    return paths


# ------------------------------------------------------------------ helpers
def select_only(objs, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[0]


def apply_transforms(o):
    select_only([o])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def join_objs(objs, name):
    objs = [o for o in objs if o]
    select_only(objs, objs[0])
    bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


def world_verts(o):
    return [o.matrix_world @ v.co for v in o.data.vertices]


def bbox_center(o):
    vs = world_verts(o)
    mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    return (mn + mx) / 2, mn, mx


def hull_mesh(points, name, simplify=True):
    bm = bmesh.new()
    for p in points:
        bm.verts.new(p)
    res = bmesh.ops.convex_hull(bm, input=bm.verts[:])
    # drop interior verts
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    if simplify:
        bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(4), verts=bm.verts[:], edges=bm.edges[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def thin_points(points, step=1):
    return points[::step]


def box_uv(me, scale=0.5):
    if "UVMap 0" not in me.uv_layers:
        for uv in list(me.uv_layers):
            me.uv_layers.remove(uv)
        me.uv_layers.new(name="UVMap 0")
    uvl = me.uv_layers["UVMap 0"].data
    for p in me.polygons:
        n = p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if ax == 0:
                uv = (co.y, co.z)
            elif ax == 1:
                uv = (co.x, co.z)
            else:
                uv = (co.x, co.y)
            uvl[li].uv = (uv[0] * scale, uv[1] * scale)


LIV_Y, LIV_H, LIV_X = (-2.20, 2.22), (0.22, 1.88), 0.88  # outward body paint: y -2.186..2.208, h 0.227..1.862, |x| 0.875


def livery_uv(co, n, cx):
    """Livery (vehicle_paint4 DiffuseSampler2, UV1) layout, as a livery artist would expect it:
    v 0.65-1.0 dside (front at u=0), v 0.30-0.65 pside (front at u=1), v 0-0.30: rear | front | roof.
    cx: the face centre's x, so a face across the centreline stays on one side (its corners split it over both
    bands, a smear across the whole texture)."""
    (y0, y1), (h0, h1) = LIV_Y, LIV_H
    L, hz, xw = y1 - y0, (co.z - BM.GROUND - h0) / (h1 - h0), (co.x + LIV_X) / (2 * LIV_X)
    if n.z > 0.6:
        return 0.5 + 0.5 * (co.y - y0) / L, 0.30 * xw
    if n.y < -0.6:
        return 0.25 * xw, 0.30 * hz
    if n.y > 0.6:
        return 0.25 + 0.25 * (1 - xw), 0.30 * hz
    if cx < 0:
        return (y1 - co.y) / L, 0.65 + 0.35 * hz
    return (co.y - y0) / L, 0.30 + 0.35 * hz


LIVERY_TINT = {"dside": (0.80, 0.88, 1.0), "pside": (1.0, 0.84, 0.80), "rear": (0.84, 1.0, 0.84),
               "front": (1.0, 0.96, 0.78), "roof": (0.90, 0.84, 1.0)}


def livery_template(meshes, path, size=2048):
    """the livery layout (UV1 of the outward body-paint faces of each (mesh, paint material indices)) as a PNG for
    livery artists, shipped in the resource: islands tinted by side (livery_uv's bands), outlines on top."""
    img = np.ones((size, size, 3), np.float32)
    centre = np.array((0.0, (BM.NOSE_Y + BM.TAIL_Y) / 2, BM.GROUND + 1.0))
    seen, tris = {}, 0
    for me, paint in meshes:
        uv = np.zeros(len(me.loops) * 2, np.float32)
        me.uv_layers["UVMap 1"].data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2) * (size - 1)
        for p in me.polygons:
            if p.material_index not in paint or np.dot(p.normal, np.array(p.center) - centre) <= 0:
                continue  # inner skins (load area, under the bonnet) share the layout but aren't what an artist paints
            pts = uv[list(p.loop_indices)]
            cu, cv = pts.mean(0) / (size - 1)
            band = "dside" if cv >= 0.65 else "pside" if cv >= 0.30 else "rear" if cu < 0.25 else "front" if cu < 0.5 else "roof"
            for k in range(1, len(pts) - 1):  # fan triangles, filled by barycentric test in their bounding box
                a, b, c = pts[0], pts[k], pts[k + 1]
                x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int)
                x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int)
                d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
                if abs(d) < 1e-9:
                    continue
                gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
                w1 = ((gx - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (gy - a[1])) / d
                w2 = ((b[0] - a[0]) * (gy - a[1]) - (gx - a[0]) * (b[1] - a[1])) / d
                m = (w1 >= -0.01) & (w2 >= -0.01) & (w1 + w2 <= 1.01)
                img[np.clip(gy[m], 0, size - 1), np.clip(gx[m], 0, size - 1)] = LIVERY_TINT[band]
                tris += 1
            for i in range(len(pts)):  # outline = an edge only one face has, in UV (island and panel edges)
                e = tuple(sorted((tuple(np.round(pts[i], 2)), tuple(np.round(pts[(i + 1) % len(pts)], 2)))))
                seen[e] = seen.get(e, 0) + 1
    lines = np.array([e for e, n in seen.items() if n == 1], np.float32)  # (n, 2 ends, 2)
    for v in (0.30, 0.65):  # band dividers
        lines = np.concatenate([lines, [[(0, v * (size - 1)), (size - 1, v * (size - 1))]]])
    for u in (0.25, 0.5):
        lines = np.concatenate([lines, [[(u * (size - 1), 0), (u * (size - 1), 0.30 * (size - 1))]]])
    n = np.ceil(np.linalg.norm(lines[:, 1] - lines[:, 0], axis=1)).astype(int) + 1
    t = np.concatenate([np.linspace(0, 1, k) for k in n])
    a, b = np.repeat(lines[:, 0], n, 0), np.repeat(lines[:, 1], n, 0)
    q = np.clip(np.rint(a + (b - a) * t[:, None]), 0, size - 1).astype(int)
    img[q[:, 1], q[:, 0]] = 0.15
    assert tris > 1000, tris  # the body really drew
    im = bpy.data.images.new("livery_template", size, size)
    px = np.ones((size, size, 4), np.float32)
    px[..., :3] = img  # row 0 = v 0 (Blender's bottom-up rows): the PNG reads as GTA samples it
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    log("livery template", path, "faces", tris, "outline edges", len(lines))


def extra_uvs(me, livery_mats=()):
    """Vehicle shaders read UV channels 0-2; mirror channel 0 into the others, except the livery layout on UV1
    for body-paint faces."""
    src = me.uv_layers["UVMap 0"]
    for name in ("UVMap 1", "UVMap 2"):
        if name not in me.uv_layers:
            me.uv_layers.new(name=name)
        dst = me.uv_layers[name].data
        for i, d in enumerate(src.data):
            dst[i].uv = d.uv
    if livery_mats:
        dst = me.uv_layers["UVMap 1"].data
        for p in me.polygons:
            if p.material_index in livery_mats:
                for li in p.loop_indices:
                    co = me.vertices[me.loops[li].vertex_index].co
                    dst[li].uv = livery_uv(co, p.normal, p.center.x)


def add_inner_glass(me, outer, inner, centre):
    """GTA windows have an outer (vehglass) and inner (vehglass_inner) skin. Faces of the outer glass that face into
    the car become inner glass; single-sided panes get a flipped copy 3 mm inside."""
    oi = [i for i, m in enumerate(me.materials) if m == outer]
    if not oi:
        return
    if inner not in list(me.materials):
        me.materials.append(inner)
    ii = list(me.materials).index(inner)
    bm = bmesh.new()
    bm.from_mesh(me)
    glass = [f for f in bm.faces if f.material_index in oi]
    facing_in = [f for f in glass if f.normal.dot(f.calc_center_median() - centre) < -0.2 * (f.calc_center_median() - centre).length]
    for f in facing_in:
        f.material_index = ii
    if not facing_in:
        res = bmesh.ops.duplicate(bm, geom=glass)
        new_faces = [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)]
        new_verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
        bm.normal_update()
        offs = {v: -v.normal * 0.003 for v in new_verts}
        for v, d in offs.items():
            v.co += d
        for f in new_faces:
            f.material_index = ii
        bmesh.ops.reverse_faces(bm, faces=new_faces)
    bm.to_mesh(me)
    bm.free()


# glass samples GTA's shared vehicle_generic_glasswindows2 (vehshare): clear tinted glass inside its window shapes
# (alpha 43), black ceramic frit (alpha 214) round them. Box UVs landed on the frit and the heater-line rear screen,
# so glass gets one clear texel, and the bonded windscreen a frit band: its UV v runs from the frit above that
# texture's windscreen shape (top edge crosses u 0.5 at v 0.020) into the clear glass with distance from the outline.
GLASS_U, GLASS_CLEAR_V, FRIT_EDGE_V = 0.5, 0.20, 0.020  # GTA v (top down)
FRIT_BAND, FRIT_K = 0.045, 0.36  # band width (m); v per metre: 0.36 keeps the outline itself on frit row 3


def glass_uv(me, bone, glass_mats):
    """UV the glass faces of a finished part (outer + inner skins) per GLASS_U / FRIT_*."""
    polys = [p for p in me.polygons if me.materials[p.material_index] in glass_mats]
    if not polys:
        return
    uvl = me.uv_layers["UVMap 0"].data
    if bone != "windscreen":  # drop glass (doors) and lamp lenses: no frit
        for p in polys:
            for li in p.loop_indices:
                uvl[li].uv = (GLASS_U, 1.0 - GLASS_CLEAR_V)
        return
    count = {}
    for p in polys:
        if me.materials[p.material_index] == glass_mats[0]:
            for e in p.edge_keys:
                count[e] = count.get(e, 0) + 1
    edges = [e for e, k in count.items() if k == 1]
    assert edges, "windscreen glass has no outline"
    a = np.array([me.vertices[i].co[:] for i, _ in edges])
    ab = np.array([me.vertices[j].co[:] for _, j in edges]) - a
    vids = sorted({me.loops[li].vertex_index for p in polys for li in p.loop_indices})
    co = np.array([me.vertices[i].co[:] for i in vids])
    t = np.clip(np.einsum("vek,ek->ve", co[:, None, :] - a[None], ab) / np.maximum((ab * ab).sum(1), 1e-12), 0, 1)
    d = np.linalg.norm(co[:, None, :] - (a[None] + t[..., None] * ab[None]), axis=2).min(1)
    v = dict(zip(vids, np.maximum(FRIT_EDGE_V + (d - FRIT_BAND) * FRIT_K, 0.003)))
    for p in polys:
        for li in p.loop_indices:
            uvl[li].uv = (GLASS_U, 1.0 - v[me.loops[li].vertex_index])


# Rockstar's split (vanilla speedo/burrito3): <car>_hi.yft holds the full-detail model as its only LOD, streamed near
# the camera; <car>.yft holds a lighter HIGH (vanilla ~1/3 of the _hi tris) plus MEDIUM/LOW/VERYLOW and the glass
# windows. Sollumz writes the _hi file from each model's VERYHIGH mesh; "HIGH" below is the base yft's HIGH.
# wheel: no VERYLOW, as vanilla (speedo, burrito3: the wheel stops at LOW). Vanilla's base HIGH wheel is ~1/5 of the
# _hi one; ours keeps 0.4: at 0.25 the tyre outline went polygonal and the rim flange broke at 8 m on a 4K screen
LOD_WHEEL_RATIOS = {"HIGH": 0.4, "MEDIUM": 0.12, "LOW": 0.02}
# per lod_tier (interior.attach): 0 the body shell and its trim, 1 detail (engine bay, cab + load area, underbody, door
# cards). Detail decimates hard at MEDIUM and is gone at LOW, so the shell keeps its panels at range (one ratio for the
# whole chassis let the 43k-tri detail eat the budget: box sides caved in at MEDIUM, spiked at LOW)
# HIGH shell: 0.55 (+27k tris) and the _hi's normals transferred onto HIGH both left the box's rear roof corners as
# faceted as 0.36 (renders 2026-12-13); HIGH shows from 5 to 15 m
LOD_TIERS = {"HIGH": {0: 0.36, 1: 0.22}, "MEDIUM": {0: 0.115, 1: 0.025}, "LOW": {0: 0.057}}
# MEDIUM/LOW body ratios are of the matte-decimated source (import_bought.MATTE_RATIO): at 0.10 / 0.05 they lost
# paint where the matte pass had taken trim, and the box side faceted at 15 m
# MEDIUM shows from 15 m, LOW from 40, VERYLOW from 70 (vehicles.meta lodDistances, vanilla's)
# tier 2 = the panels' 8 mm inside copies (import_bought.inner_copy): never in a LOD. Decimated apart from their skin
# they poked through it (culled see-through patches, tools/leaks.py); each LOD instead gets an exact flipped duplicate
# of its own decimated faces flagged lod_inside (culling keeps the pair from z-fighting)
# a model with no mesh at a LOD level isn't drawn at that range, so glass and lamps need every level too. Lamps (42k
# HIGH tris of lens optics) and glass (the curved windscreen is 1.5k tris with its inner skin) decimate on their own
# ratios; reused whole, glass was a sixth of VERYLOW. The base yft's HIGH glass is the full pane (no "HIGH" ratio):
# Sollumz builds the vehicle glass windows (shatter data) from it
LOD_GLASS = ("window", "windscreen")
LOD_GLASS_RATIOS = {"MEDIUM": 0.35, "LOW": 0.06}
LOD_LAMPS = ("headlight", "taillight", "indicator", "brakelight", "reversinglight")
# LOW/VERYLOW lamps are a quad each (lamp_quad), but the headlights keep a mesh at LOW: their lit tile is the bulb and
# reflector, brighter than the dark glass that MEDIUM shows, so as a quad they lit up at the 40 m switch
LOD_LAMP_RATIOS = {"HIGH": 0.4, "MEDIUM": 0.1, "LOW": 0.02, "VERYLOW": None}
# seen only up close (cab, load-area cargo) or under an open bonnet: no mesh from LOW (70 m) out
LOD_NEAR = ("misc_c", "misc_d", "misc_f", "misc_g", "misc_m", "misc_o", "misc_p", "steeringwheel", "extra_2", "extra_3", "extra_4")


LOD_MIN_PART = {"HIGH": 0.0, "MEDIUM": 0.04, "LOW": 0.12}  # loose parts smaller than this (bbox diagonal, m) vanish first
# fewest tris a part decimates to, so a small part (rear door) keeps its outline. At 150 everywhere 15 parts (lamps,
# windows) sat on the floor at VERYLOW: 7k tris where vanilla VERYLOW is ~0.25 of LOW (speedo 380, burrito3 465)
LOD_FLOOR = {"HIGH": 150, "MEDIUM": 60, "LOW": 30}
# LOW decimates only the outer skin (mark_shell: 1 seen, 2 within 1 cm of it, 3 within 2.5 cm), as vanilla's carries
# no shuts or interior, keeping the 2.5 cm margin: without it the panel gaps showed daylight at 40 m
LOD_SHELL = {"LOW": 3}
# VERYLOW (70 m out, vanilla ~380-500 tris): no per-part meshes but one hull on the chassis (vlow_hull), wheel blocks
# (vlow_wheels) and a quad per lamp (lamp_quad). area: source islands under this (m^2) left out (aerial, wipers);
# thick: panels thickened by this inward before the voxel remesh; voxel: remesh size; tris: the hull's budget
VLOW_HULL = {"area": 0.01, "thick": 0.03, "voxel": 0.025, "tris": 1850}


def drop_small_parts(me, size):
    """delete loose islands whose bbox diagonal is under size (screws, switches, knobs); returns tris removed."""
    bm = bmesh.new()
    bm.from_mesh(me)
    seen, doomed = set(), []
    for f in bm.faces:
        if f in seen:
            continue
        isl, st = [], [f]
        seen.add(f)
        while st:
            g = st.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h)
                        st.append(h)
        vs = [v.co for g in isl for v in g.verts]
        lo = Vector([min(c[i] for c in vs) for i in range(3)])
        hi = Vector([max(c[i] for c in vs) for i in range(3)])
        if (hi - lo).length < size:
            doomed += isl
    n = sum(len(f.verts) - 2 for f in doomed)
    bmesh.ops.delete(bm, geom=doomed, context="FACES_ONLY")
    bm.to_mesh(me)
    bm.free()
    return n


def mark_shell(parts):
    """lod_shell face attribute: 1 where a tier-0 face can be seen from outside the closed van (a ray off it escapes;
    glass doesn't block); 2 / 3 where it lies within 1 / 2.5 cm of such a face (shut returns, aperture flanges). See
    LOD_SHELL."""
    from mathutils.bvhtree import BVHTree
    verts, polys = [], []
    for bone, o in parts.items():
        if not bone.startswith(LOD_GLASS):
            base = len(verts)
            verts.extend(v.co.copy() for v in o.data.vertices)
            polys.extend([base + i for i in p.vertices] for p in o.data.polygons)
    bvh = BVHTree.FromPolygons(verts, polys)
    ring = [(math.cos(a), math.sin(a)) for a in (i * math.pi / 4 for i in range(8))]
    marks = {}
    for bone, o in parts.items():
        if bone.startswith(LOD_GLASS + LOD_LAMPS):
            continue
        me = o.data
        tier = [0] * len(me.polygons)
        if me.attributes.get("lod_tier") is not None:
            me.attributes["lod_tier"].data.foreach_get("value", tier)
        vals = []
        for p, t in zip(me.polygons, tier):
            n = p.normal
            if t or n.length < 0.5:
                vals.append(-1)  # never: detail tiers, degenerate faces
                continue
            u = n.orthogonal().normalized()
            w = n.cross(u)
            c = p.center + n * 0.003
            dirs = [n] + [(n * 0.64 + (u * a + w * b) * 0.77).normalized() for a, b in ring]
            vals.append(int(any(bvh.ray_cast(c, d, 30.0)[0] is None for d in dirs)))
        marks[bone] = vals
    sv, sp = [], []
    for bone, vals in marks.items():
        me = parts[bone].data
        for p, k in zip(me.polygons, vals):
            if k == 1:
                sp.append(list(range(len(sv), len(sv) + len(p.vertices))))
                sv.extend(me.vertices[i].co.copy() for i in p.vertices)
    shell = BVHTree.FromPolygons(sv, sp)
    seen = near = total = 0
    for bone, vals in marks.items():
        me = parts[bone].data
        for i, p in enumerate(me.polygons):
            if vals[i] == 0:
                hit = shell.find_nearest(p.center, 0.025)
                if hit[0] is not None:
                    vals[i] = 2 if hit[3] < 0.01 else 3
        me.attributes.new("lod_shell", "INT", "FACE").data.foreach_set("value", [max(k, 0) for k in vals])
        seen += vals.count(1)
        near += vals.count(2) + vals.count(3)
        total += len(vals)
    log("shell faces", seen, "+ near", near, "of", total)


def vlow_wheels(me):
    """vanilla VERYLOW has no wheel model (the wheel child stops at LOW): the body carries 8-sided wheel blocks instead
    (speedo's VERYLOW vehicle_mesh has an octagon r 0.34 at each wheel). Dark trim, on the chassis bone."""
    mats = list(me.materials)
    trim = next((i for i, m in enumerate(mats) if m.name.startswith("kaddi_trim")), None)
    if trim is None:
        me.materials.append(max((m for m in bpy.data.materials if m.name.startswith("kaddi_trim")), key=lambda m: m.users))
        trim = len(mats)
    bm = bmesh.new()
    bm.from_mesh(me)
    dl = bm.verts.layers.deform.verify()
    new = []
    for x in (-BM.TRACK_HALF, BM.TRACK_HALF):
        for y in (BM.FRONT_AXLE, BM.REAR_AXLE):
            rings = [[bm.verts.new((x + s * BM.WHEEL_W / 2, y + BM.WHEEL_R * math.cos(a), BM.WHEEL_Z + BM.WHEEL_R * math.sin(a)))
                      for a in (math.pi * (i + 0.5) / 4 for i in range(8))] for s in (-1, 1)]
            for v in rings[0] + rings[1]:
                v[dl][0] = 1.0  # the object's only vertex group: its bone
            new += [bm.faces.new(rings[0]), bm.faces.new(rings[1])]
            new += [bm.faces.new((rings[0][i], rings[0][(i + 1) % 8], rings[1][(i + 1) % 8], rings[1][i])) for i in range(8)]
    for f in new:
        f.material_index = trim
    bmesh.ops.recalc_face_normals(bm, faces=new)
    bmesh.ops.triangulate(bm, faces=new)
    bm.to_mesh(me)
    bm.free()


LOD_FLAT_KEEP = ("vehicle_generic_smallspecmap", "vehicle_generic_glasswindows2", "kaddi_lights", "vehicle_licenseplate")


def flatten_mats(me):
    """vanilla LOW/VERYLOW draw 4-6 shaders (speedo, burrito3: paint, glass, lamps, plate, one dark trim); ours drew
    18 (a geometry and draw call each). Every other material folds into the trim, door shuts into the part's paint."""
    trim = max((m for m in bpy.data.materials if m.name.startswith("kaddi_trim")), key=lambda m: m.users)
    mats = list(me.materials)
    paint = next((m for m in mats if m.name.startswith("vehicle_generic_smallspecmap")), None)
    to = [m if m.name.startswith(LOD_FLAT_KEEP) else paint if paint and m.name.startswith("vehicle_generic_doorshut")
          else trim for m in mats]
    idx = [0] * len(me.polygons)
    me.polygons.foreach_get("material_index", idx)
    used = list(dict.fromkeys(to[i] for i in idx))
    me.materials.clear()
    for m in used:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", [used.index(to[i]) for i in idx])


def lod_source(me, min_part=0.0, shell=0, tier=None):
    """copy of a finished drawable mesh holding only what a LOD keeps: mark_shell marks 1..shell (LOD_SHELL), loose
    parts over min_part (LOD_MIN_PART), and one lod_tier if given."""
    src = me.copy()
    bm = bmesh.new()
    bm.from_mesh(src)
    sh, ti = bm.faces.layers.int.get("lod_shell"), bm.faces.layers.int.get("lod_tier")
    doomed = [f for f in bm.faces if (shell and sh and (not f[sh] or f[sh] > shell)) or (tier is not None and ti and f[ti] != tier)]
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    bm.to_mesh(src)
    bm.free()
    if min_part:
        drop_small_parts(src, min_part)
    return src


def decimated(me, ratio):
    """an object holding a COLLAPSE-decimated copy of me (keeps UVs, colours, vertex groups, face attributes); frees me"""
    tmp = bpy.data.objects.new("tmp_lod", me)
    bpy.context.scene.collection.objects.link(tmp)
    m = tmp.modifiers.new("dec", "DECIMATE")
    m.ratio = ratio
    m.use_collapse_triangulate = True
    dg = bpy.context.evaluated_depsgraph_get()
    tmp.data = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    tmp.modifiers.clear()
    bpy.data.meshes.remove(me)
    return tmp


def lod_mesh(me, ratio, name, min_part=0.0, tiers=None, floor=150, flat=False, shell=0, wheels=False, by_mat=False):
    """decimated copy of a finished drawable mesh (keeps UVs, colours and vertex groups). tiers {lod_tier: ratio}:
    each tier of faces decimated on its own, tiers not listed dropped. by_mat: each material decimated on its own
    (lamps: as one, the tail lamps' black divider trim kept 126 of 130 MEDIUM tris and the lens went, 2026-12-13)."""
    src = lod_source(me, min_part, shell)
    if by_mat:
        mi = [0] * len(src.polygons)
        src.polygons.foreach_get("material_index", mi)
        (src.attributes.get("lod_tier") or src.attributes.new("lod_tier", "INT", "FACE")).data.foreach_set("value", mi)
        tiers = dict.fromkeys(set(mi), ratio)
    att = src.attributes.get("lod_tier")
    if tiers and att is not None:
        tier = [0] * len(src.polygons)
        att.data.foreach_get("value", tier)
        jobs = [(t, r) for t, r in sorted(tiers.items()) if t in set(tier)]
    else:
        jobs = [(None, tiers[0] if tiers else ratio)]
    pieces = []
    for t, r in jobs:
        pm = src.copy() if t is None else lod_source(src, tier=t)
        tris = sum(len(p.vertices) - 2 for p in pm.polygons)
        pieces.append(decimated(pm, min(1.0, max(r, floor / max(tris, 1)))))  # LOD_FLOOR
    bpy.data.meshes.remove(src)
    if not pieces:  # nothing kept at this range: no mesh = not drawn
        return None
    if len(pieces) > 1:
        select_only(pieces)
        bpy.ops.object.join()
    ob = pieces[0]
    out = ob.data
    bpy.data.objects.remove(ob)
    return lod_finish(out, name, flat, wheels)


def lod_finish(out, name, flat=False, wheels=False):
    """a decimated LOD mesh made drawable: lod_inside faces doubled flipped, LOW/VERYLOW materials folded (flat),
    VERYLOW wheel blocks (wheels). Normals are rebuilt from the decimated shape (smooth, sharp over 35 deg,
    area-weighted): the HIGH custom normals smeared over collapsed faces shaded the panels in blotches."""
    out.name = name
    if out.has_custom_normals:
        out.attributes.remove(out.attributes["custom_normal"])
    for a in ("lod_tier", "lod_shell", "lod_part"):
        if out.attributes.get(a) is not None:
            out.attributes.remove(out.attributes[a])
    if out.attributes.get("lod_inside") is not None:
        bm = bmesh.new()
        bm.from_mesh(out)
        lay = bm.faces.layers.int.get("lod_inside")
        sel = [f for f in bm.faces if f[lay]]
        for f in (g for g in bmesh.ops.duplicate(bm, geom=sel)["geom"] if isinstance(g, bmesh.types.BMFace)):
            f.normal_flip()
        bm.to_mesh(out)
        bm.free()
        out.attributes.remove(out.attributes["lod_inside"])
    if flat:
        flatten_mats(out)
    if wheels:
        vlow_wheels(out)
    out.shade_smooth()
    out.set_sharp_from_angle(angle=math.radians(35))
    # area-weighted normals: decimation joins edge-roll vertices (normals tipped round a hem) to big flat skin
    # triangles, and a plain average smeared that tilt across the panel (door_pside_f rippled at grazing angles)
    tmp = bpy.data.objects.new("tmp_wn", out)
    bpy.context.scene.collection.objects.link(tmp)
    m = tmp.modifiers.new("wn", "WEIGHTED_NORMAL")
    m.mode, m.weight, m.keep_sharp = "FACE_AREA", 100, True
    select_only([tmp])
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(tmp)
    return out


def bone_weights(me, bone):
    """every vertex of me weighted 1 to bone, its only vertex group (Blender keeps group names on the mesh: a LOD mesh
    built from scratch has none, one built from several parts has all of theirs)"""
    tmp = bpy.data.objects.new("tmp_vg", me)
    tmp.vertex_groups.clear()
    tmp.vertex_groups.new(name=bone).add(list(range(len(me.vertices))), 1.0, "REPLACE")
    bpy.data.objects.remove(tmp)


def lamp_quad(me, name, bone):
    """LOW/VERYLOW lamp: one quad over the lens, UV'd onto the lens's own patch of the lamp atlas, the lamp's light ID
    kept in its vertex alpha. Vanilla's are a quad each (speedo's 12 lamps: 62 verts at LOW, 48 at VERYLOW); our
    decimated lenses were 1.7k LOW tris of optics nobody sees at 40 m."""
    lens = [p for p in me.polygons if me.materials[p.material_index].name.startswith("kaddi_lights")] or list(me.polygons)
    n = sum((p.normal * p.area for p in lens), Vector()).normalized()
    up = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((0, 1, 0))
    u = (up - n * n.dot(up)).normalized()
    w = n.cross(u)
    loops = [li for p in lens for li in p.loop_indices]
    cos = [me.vertices[me.loops[li].vertex_index].co for li in loops]
    st = [(c.dot(w), c.dot(u)) for c in cos]
    s0, s1 = min(a for a, b in st), max(a for a, b in st)
    t0, t1 = min(b for a, b in st), max(b for a, b in st)
    d = max(c.dot(n) for c in cos)
    # least-squares affine fit (s, t) -> uv per layer, evaluated at the corners
    A = np.array([(a, b, 1.0) for a, b in st])
    corners = [(s0, t0), (s1, t0), (s1, t1), (s0, t1)]
    out = bpy.data.meshes.new(name)
    out.from_pydata([w * a + u * b + n * d for a, b in corners], [], [(0, 1, 2, 3)])
    if Vector(out.polygons[0].normal).dot(n) < 0:
        out.flip_normals()
    for layer in me.uv_layers:
        uv = np.array([tuple(layer.data[li].uv) for li in loops])
        coef = np.linalg.lstsq(A, uv, rcond=None)[0]
        dst = out.uv_layers.new(name=layer.name)
        for li, vi in enumerate(out.polygons[0].vertices):
            a, b = corners[vi]
            dst.data[out.polygons[0].loop_indices[li]].uv = tuple(np.array((a, b, 1.0)) @ coef)
    src = me.color_attributes.get("Color 1")
    col = out.color_attributes.new("Color 1", "BYTE_COLOR", "CORNER")
    c = src.data[loops[0]].color if src else (1, 1, 1, 1)
    for li in out.polygons[0].loop_indices:
        col.data[li].color = c
    out.materials.append(me.materials[lens[0].material_index])
    bm = bmesh.new()
    bm.from_mesh(out)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(out)
    bm.free()
    bone_weights(out, bone)
    return out


def island_faces(bm, area=0.0):
    """faces of the loose islands of bm (by position: split-vertex meshes like the glass count as one) whose area is
    under area"""
    key = {v: v.co.to_tuple(4) for v in bm.verts}
    seen, doomed = set(), []
    byco = {}
    for f in bm.faces:
        for v in f.verts:
            byco.setdefault(key[v], []).append(f)
    for f in bm.faces:
        if f in seen:
            continue
        isl, st = [], [f]
        seen.add(f)
        while st:
            g = st.pop()
            isl.append(g)
            for v in g.verts:
                for h in byco[key[v]]:
                    if h not in seen:
                        seen.add(h)
                        st.append(h)
        if sum(g.calc_area() for g in isl) < area:
            doomed += isl
    return doomed


def vlow_hull(parts):
    """VERYLOW body as vanilla's: one simple hull on the chassis bone for the whole van (speedo's VERYLOW: 495 verts
    all on chassis, only the lamp quads on their own bones). Decimating each part on its own collapsed the cab and
    doors into shards at 1.2k tris. Here every body part's mesh (islands under VLOW_HULL["area"] dropped) is
    thickened, voxel-remeshed into one closed solid, cut to the faces seen from outside, given the material a ray
    from outside meets (folded as flatten_mats, glass as dark trim: vanilla VERYLOW has no glass shader), with strips
    a voxel or two wide melted into their surroundings, then decimated (uniformly: weighting the material borders
    left them ragged, and a zero weight locks them, 3.5x the tris). UVs and vertex
    colours come from the nearest source face of the same material. parts: {bone: object} of finished meshes."""
    from mathutils.bvhtree import BVHTree
    from mathutils.interpolate import poly_3d_calc
    H = VLOW_HULL
    objs = []
    for bone, o in parts.items():
        if bone.startswith(LOD_LAMPS) or bone in LOD_NEAR or bone == "dials":
            continue
        ob = bpy.data.objects.new("tmp_hull", o.data.copy())
        bpy.context.scene.collection.objects.link(ob)
        objs.append(ob)
    src = join_objs(objs, "tmp_hull_src")
    sme = src.data
    bm = bmesh.new()
    bm.from_mesh(sme)
    bmesh.ops.delete(bm, geom=island_faces(bm, H["area"]), context="FACES")  # aerial, wipers, badges, bolts
    bm.to_mesh(sme)
    bm.free()
    trim = max((m for m in bpy.data.materials if m.name.startswith("kaddi_trim")), key=lambda m: m.users)
    paint = next(m for m in sme.materials if m.name.startswith("vehicle_generic_smallspecmap"))
    keep = tuple(k for k in LOD_FLAT_KEEP if "glass" not in k)
    cls = [m if m.name.startswith(keep) else paint if m.name.startswith("vehicle_generic_doorshut") else trim
           for m in sme.materials]
    mats = list(dict.fromkeys(cls))
    cls = [mats.index(m) for m in cls]
    hull = bpy.data.objects.new("tmp_hull", sme.copy())
    bpy.context.scene.collection.objects.link(hull)
    m = hull.modifiers.new("s", "SOLIDIFY")  # open single-sided panels: give them a solid to remesh
    m.thickness, m.offset, m.use_rim = H["thick"], -1.0, True
    m = hull.modifiers.new("r", "REMESH")
    m.mode, m.voxel_size, m.adaptivity = "VOXEL", H["voxel"], 0.0
    dg = bpy.context.evaluated_depsgraph_get()
    hme = bpy.data.meshes.new_from_object(hull.evaluated_get(dg), depsgraph=dg)
    hull.modifiers.clear()
    hull.data = hme
    bm = bmesh.new()
    bm.from_mesh(hme)
    bvh = BVHTree.FromBMesh(bm)
    ring = [(math.cos(a), math.sin(a)) for a in (i * math.pi / 4 for i in range(8))]
    hidden = []
    for f in bm.faces:  # as mark_shell: a ray off the face escapes
        n = f.normal
        u = n.orthogonal().normalized()
        w = n.cross(u)
        c = f.calc_center_median() + n * 0.002
        if not any(bvh.ray_cast(c, d, 30.0)[0] is None
                   for d in [n] + [(n * 0.64 + (u * a + w * b) * 0.77).normalized() for a, b in ring]):
            hidden.append(f)
    bmesh.ops.delete(bm, geom=hidden, context="FACES")
    sbm = bmesh.new()
    sbm.from_mesh(sme)
    sbm.faces.ensure_lookup_table()
    sbvh = BVHTree.FromBMesh(sbm)
    for f in bm.faces:
        c, n = f.calc_center_median(), f.normal
        hit = sbvh.ray_cast(c + n * 0.06, -n, 0.3)
        f.material_index = cls[sbm.faces[hit[2] if hit[0] is not None else sbvh.find_nearest(c)[2]].material_index]
    for _ in range(2):  # majority filter
        new = {}
        for f in bm.faces:
            votes = [g.material_index for e in f.edges for g in e.link_faces if g is not f] + [f.material_index]
            new[f] = max(set(votes), key=votes.count)
        for f, k in new.items():
            f.material_index = k
    hme.materials.clear()
    for mt in mats:
        hme.materials.append(mt)
    bm.to_mesh(hme)
    bm.free()
    m = hull.modifiers.new("d", "DECIMATE")
    m.ratio = H["tris"] / max(1, sum(len(p.vertices) - 2 for p in hme.polygons))
    m.use_collapse_triangulate = True
    dg = bpy.context.evaluated_depsgraph_get()
    out = bpy.data.meshes.new_from_object(hull.evaluated_get(dg), depsgraph=dg)
    bpy.data.objects.remove(hull)
    bpy.data.meshes.remove(hme)  # out keeps hme's materials (clearing them would zero every material_index)
    # uv + colour from the nearest source face of the same material
    trees = {}
    for f in sbm.faces:
        trees.setdefault(cls[f.material_index], []).append(f)
    for k, fs in trees.items():
        vs, ps = [], []
        for f in fs:
            ps.append(list(range(len(vs), len(vs) + len(f.verts))))
            vs.extend(v.co.copy() for v in f.verts)
        trees[k] = (BVHTree.FromPolygons(vs, ps), fs)
    names = [u.name for u in parts["chassis"].data.uv_layers]
    suv = [sbm.loops.layers.uv.get(nm) for nm in names]
    scol = sbm.loops.layers.color.get("Color 1") or sbm.loops.layers.float_color.get("Color 1")
    for nm in names:
        out.uv_layers.new(name=nm)
    col = out.color_attributes.new("Color 1", "BYTE_COLOR", "CORNER")
    for p in out.polygons:
        tree, fs = trees[p.material_index]
        for li in p.loop_indices:
            co = out.vertices[out.loops[li].vertex_index].co
            loc, _, i, _ = tree.find_nearest(co.lerp(Vector(p.center), 0.05))
            f = fs[i]
            wts = poly_3d_calc([l.vert.co for l in f.loops], loc)
            for nm, lay in zip(names, suv):
                if lay is not None:
                    out.uv_layers[nm].data[li].uv = sum((l[lay].uv * x for l, x in zip(f.loops, wts)), Vector((0, 0)))
            if scol is not None:
                col.data[li].color = sum((Vector(l[scol]) * x for l, x in zip(f.loops, wts)), Vector((0, 0, 0, 0)))
    sbm.free()
    bpy.data.objects.remove(src)
    bone_weights(out, "chassis")
    log("VERYLOW hull", sum(len(p.vertices) - 2 for p in out.polygons), "tris")
    return lod_finish(out, "chassis_verylow", False, True)


def rescale_rig(arm, draw, comp, wheel, s, tyre):
    g = Matrix.Translation((0, 0, BM.GROUND)) @ Matrix.Scale(s, 4) @ Matrix.Translation((0, 0, -BM.GROUND))
    w = Matrix.Scale(s * tyre, 4)
    done = set()

    def xf(me, m):
        if me is not None and me.name not in done:  # LODs could share a mesh
            me.transform(m)
            done.add(me.name)

    def lod_meshes(o):
        out = [o.data]
        for lvl in LODLevel:
            try:
                out.append(o.sz_lods.get_lod(lvl).mesh)
            except Exception:
                pass
        return out

    for o in draw.children:
        for me in lod_meshes(o):
            xf(me, w if o == wheel else g)
    for o in comp.children:
        xf(o.data, w if o.sollum_type == "sollumz_bound_disc" else g)
    select_only([arm])
    bpy.ops.object.mode_set(mode="EDIT")
    for b in arm.data.edit_bones:
        b.head, b.tail = g @ b.head, g @ b.tail
    bpy.ops.object.mode_set(mode="OBJECT")
    r = max(v.co.z for v in (wheel.sz_lods.get_lod(LODLevel.VERYHIGH).mesh or wheel.data).vertices)  # full tyre
    log("export scale", s, "tyre", tyre, "-> tyre radius %.4f" % r, "meshes", len(done))
    assert abs(r - BM.WHEEL_R * s * tyre) < 0.004, r


def unseam(me, long=0.45, thin=0.04, above=1.45):
    """LOW only: decimation widens the roof's thin black seam lines (1 cm in the full model) into 5 cm wedges that read as
    spikes in the distance. Repaint the long thin black faces in body colour: the same triangles, and a seam that
    narrow is under a pixel at that range (found on the chassis, h > 1.45: the roof step). The cab / box step itself
    (|x| 0.3-0.8, y -0.65..0.1, h 1.3-1.95) also shows the dark inner skin through the decimated shell as a wedge:
    nothing there is meant to be black at that range, so all of it goes to body colour."""
    names = [m.name if m else "" for m in me.materials]
    paint = next((i for i, n in enumerate(names) if "smallspecmap" in n), None)
    black = {i for i, n in enumerate(names) if n.startswith(("kaddi_trim", "kaddi_rubber"))}
    if paint is None or not black:
        return 0
    fixed = 0
    for p in me.polygons:
        if p.material_index not in black:
            continue
        c = p.center
        step = 0.3 < abs(c.x) < 0.8 and -0.65 < c.y < 0.1 and BM.GROUND + 1.3 < c.z < BM.GROUND + 1.95
        vs = [me.vertices[v].co for v in p.vertices]
        el = max((vs[i] - vs[(i + 1) % len(vs)]).length for i in range(len(vs)))
        if step or (c.z >= BM.GROUND + above and el >= long and p.area <= thin * el * el):
            p.material_index = paint
            fixed += 1
    return fixed


def add_lods(o, me, bone):
    if bone == "dials":  # gauges only up close, like the vanilla cars
        return
    lamp, glass = bone.startswith(LOD_LAMPS), bone.startswith(LOD_GLASS)
    levels = LOD_LAMP_RATIOS if lamp else LOD_GLASS_RATIOS if glass else dict.fromkeys(LOD_TIERS)  # body: LOD_TIERS
    whole = lamp or glass  # one ratio for the whole part, no small-part cull
    for lvl, ratio in levels.items():
        if lvl == "VERYLOW" and not lamp or lvl == "LOW" and bone in LOD_NEAR:
            continue  # VERYLOW: the body is vlow_hull on the chassis
        lod = o.sz_lods.get_lod(getattr(LODLevel, lvl))
        if lamp and (lvl == "VERYLOW" or lvl == "LOW" and not bone.startswith("headlight")):
            lod.mesh = lamp_quad(me, "%s_%s" % (bone, lvl.lower()), bone)
            continue
        lod.mesh = lod_mesh(me, ratio, "%s_%s" % (bone, lvl.lower()), 0.0 if whole else LOD_MIN_PART[lvl],
                            None if whole else LOD_TIERS[lvl], LOD_FLOOR[lvl], lvl == "LOW", LOD_SHELL.get(lvl, 0),
                            by_mat=lamp and lvl == "MEDIUM")
        if lvl == "LOW" and bone == "chassis" and lod.mesh is not None:
            log("LOW seam wedges repainted:", unseam(lod.mesh))


def set_colors(me, alpha_fn, rgb=(1.0, 1.0, 1.0)):
    for a in list(me.color_attributes):
        me.color_attributes.remove(a)
    ca = me.color_attributes.new("Color 1", "BYTE_COLOR", "CORNER")
    for p in me.polygons:
        a = alpha_fn(p)
        for li in p.loop_indices:
            ca.data[li].color_srgb = (*rgb, a)


# ------------------------------------------------------------------ main
def main():
    tex_paths = make_textures()

    # 1. our parts: rename to avoid clashes with template names, bake transforms
    ours = {}
    mod_objs = []  # mod-shop parts (mods.py): exported as their own .yft after the car
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            continue
        if o.name.startswith("preview_"):
            bpy.data.objects.remove(o)
            continue
        if o.name.startswith("mod_"):
            mod_objs.append(o)
            continue
        ours[o.name] = o
        o.name = "kd_" + o.name
    wheel_local = ours["wheel_lf"].data.copy()  # wheel mesh is already in wheel space
    for n in ("wheel_rf", "wheel_lr", "wheel_rr"):
        bpy.data.objects.remove(ours.pop(n))
    wheel_obj_tmp = ours.pop("wheel_lf")
    for o in ours.values():
        apply_transforms(o)
    if "plate_f" in ours:  # older blends: the front plate holder was merged into the bumper (now misc_k)
        ours["bumper_f"] = join_objs([ours["bumper_f"], ours.pop("plate_f")], "kd_bumper_f")
    plate_on = "door_dside_r"
    ours[plate_on] = join_objs([ours[plate_on], ours.pop("plate_r")], "kd_" + plate_on)
    log("our parts:", sorted(ours))

    # 2. template
    bpy.ops.sollumz.import_assets(directory=os.path.dirname(TEMPLATE) + os.sep, files=[{"name": os.path.basename(TEMPLATE)}])
    tname = os.path.splitext(os.path.basename(TEMPLATE))[0]
    arm = bpy.data.objects[tname]
    draw = bpy.data.objects[tname + ".mesh"]
    comp = bpy.data.objects[tname + ".col"]
    tmats = {m.name: m for m in bpy.data.materials}

    # remove template lights / non-wheel drawable models
    t_wheel = None
    for o in list(draw.children):
        if o.name.startswith("wheel_lf"):
            t_wheel = o
        else:
            bpy.data.objects.remove(o)
    for o in list(arm.children):
        if o.type == "LIGHT":
            bpy.data.objects.remove(o)

    # 3. skeleton
    W = BM
    side_door_hinge_y = BM.DOOR_F - 0.01
    new_pos = {
        "bonnet": (0, BM.BONNET_R + 0.005, Z(BM.top_h(BM.BONNET_R))),
        "bumper_f": (0, BM.NOSE_Y, Z(0.45)),
        "bumper_r": (0, BM.TAIL_Y - 0.02, Z(0.40)),
        "door_dside_f": (-BM.DOOR_HINGE_X, side_door_hinge_y, Z(0.62)),
        "door_pside_f": (BM.DOOR_HINGE_X, side_door_hinge_y, Z(0.62)),
        "door_dside_r": (-BM.REAR_DOOR_W, BM.TAIL_Y - 0.02, Z(1.10)),
        "door_pside_r": (BM.REAR_DOOR_W, BM.TAIL_Y - 0.02, Z(1.10)),
        "wheel_lf": (-BM.TRACK_HALF, BM.FRONT_AXLE, BM.WHEEL_Z),
        "wheel_rf": (BM.TRACK_HALF, BM.FRONT_AXLE, BM.WHEEL_Z),
        "wheel_lr": (-BM.TRACK_HALF, BM.REAR_AXLE, BM.WHEEL_Z),
        "wheel_rr": (BM.TRACK_HALF, BM.REAR_AXLE, BM.WHEEL_Z),
        "hub_lf": (-BM.TRACK_HALF, BM.FRONT_AXLE, BM.WHEEL_Z),
        "hub_rf": (BM.TRACK_HALF, BM.FRONT_AXLE, BM.WHEEL_Z),
        "hub_lr": (-BM.TRACK_HALF, BM.REAR_AXLE, BM.WHEEL_Z),
        "hub_rr": (BM.TRACK_HALF, BM.REAR_AXLE, BM.WHEEL_Z),
        "suspension_lf": (-0.45, BM.FRONT_AXLE, BM.WHEEL_Z),
        "suspension_rf": (0.45, BM.FRONT_AXLE, BM.WHEEL_Z),
        "suspension_lr": (-0.45, BM.REAR_AXLE, BM.WHEEL_Z),
        "suspension_rr": (0.45, BM.REAR_AXLE, BM.WHEEL_Z),
        "seat_dside_f": (-BM.SEAT_X, 0.05 + BM.SEAT_DY, Z(0.56)),
        "seat_pside_f": (BM.SEAT_X, 0.05 + BM.SEAT_DY, Z(0.56)),
        "engineblock": (0, 1.55, Z(0.60)),
        "exhaust": BM.EXHAUST,
        "platelight": (-0.21, -2.16, Z(0.83)),  # just behind and under the plate lamps (-0.21, -2.134, h 0.848)
        "overheat": (-0.17, 1.90, Z(0.80)),
        "overheat_2": (0.17, 1.90, Z(0.80)),
        "slipstream_l": (-0.70, BM.TAIL_Y, Z(1.70)),
        "slipstream_r": (0.70, BM.TAIL_Y, Z(1.70)),
        "dashglow": BM.DASHGLOW,
        "interiorlight": (0, 0.0, Z(1.47)),  # under the cab lamp lens (interior.py: y 0, h 1.496)
        "neon_l": (-0.72, 0.0, Z(0.30)),
        "neon_r": (0.72, 0.0, Z(0.30)),
        "neon_f": (0, 2.0, Z(0.30)),
        "neon_b": (0, -2.0, Z(0.30)),
        "chassis_dummy": (0, 0, 0),
        "chassis_lo_lod": (0, 0, 0),
    }
    rear_glass = ("window_lr", "window_rr")
    rear_parts = ("door_dside_r", "door_pside_r")
    # positions taken from the parts themselves
    for bone in ("windscreen", "window_lf", "window_rf") + rear_glass + ("steeringwheel",
                 "headlight_l", "headlight_r", "taillight_l", "taillight_r", "indicator_lf", "indicator_rf",
                 "reversinglight_l", "reversinglight_r", "brakelight_l", "brakelight_r"):
        new_pos[bone] = tuple(bbox_center(ours[bone])[0])
    for bone, src in (("handle_dside_f", None), ("handle_pside_f", None)):
        pass
    hx, hy, hz = BM.HANDLE_F
    new_pos["handle_dside_f"] = (-hx, hy, hz)
    new_pos["handle_pside_f"] = (hx, hy, hz)
    new_pos["handle_dside_r"] = (BM.REAR_SPLIT_X - 0.045, BM.TAIL_Y - 0.03, BM.HANDLE_R_Z)
    new_pos["handle_pside_r"] = (BM.REAR_SPLIT_X + 0.045, BM.TAIL_Y - 0.03, BM.HANDLE_R_Z)

    delete = {"boot", "extra_2", "extra_5", "windscreen_r", "exhaust_2", "seat_dside_r", "seat_pside_r",
              "mod_col_1", "mod_col_2", "mod_col_3", "mod_col_4", "mod_col_5", "mod_col_6"}
    select_only([arm])
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    delete |= {b.name for b in eb if b.name.startswith("misc_")}
    orig_head = {b.name: b.head.copy() for b in eb}
    orig_parent = {b.name: (b.parent.name if b.parent else None) for b in eb}
    delta = {}

    def get_delta(n):
        if n in delta:
            return delta[n]
        if n in new_pos:
            d = Vector(new_pos[n]) - orig_head[n]
        elif orig_parent[n]:
            d = get_delta(orig_parent[n])
        else:
            d = Vector()
        delta[n] = d
        return d

    for b in eb:
        d = get_delta(b.name)
        b.head += d
        b.tail += d
    chassis_eb = eb["chassis"]
    for b in list(eb):
        if b.name in delete:
            continue
        p = b.parent
        while p is not None and p.name in delete:
            p = p.parent
        if b.parent is not None and b.parent.name in delete:
            b.parent = p or chassis_eb
    for n in delete:
        if n in eb:
            eb.remove(eb[n])
    # new bones for the rear indicators
    ref = eb["taillight_l"]
    new_bones = ("indicator_lr", "indicator_rr") + tuple(n for n in ("extra_1", "extra_2", "extra_3", "extra_4", "misc_a", "misc_b", "misc_c", "misc_d", "misc_e", "misc_f", "misc_g", "misc_h", "misc_i", "misc_k", "misc_l", "misc_m", "misc_o", "misc_p",
        "extra_5", "siren1", "siren2", "siren_glass1", "siren_glass2") if n in ours)  # the extra before its sirens
    sockets = json.loads(bpy.context.scene.get("bone_sockets", "{}"))  # geometry-less bones for vanilla mod parts
    new_bones += tuple(sockets)
    for n in new_bones:
        nb = eb.new(n)
        c = Vector(sockets[n]["m"][3::4][:3]) if n in sockets else bbox_center(ours[n])[0]
        nb.head = c
        nb.tail = c + (ref.tail - ref.head)
        nb.roll = ref.roll
        par = sockets[n]["parent"] if n in sockets else ours[n].get("bone_parent", "chassis")
        nb.parent = eb[par]
    frames = {n: ob["bone_matrix"] for n, ob in ours.items() if "bone_matrix" in ob}
    frames.update({n: v["m"] for n, v in sockets.items()})
    for n, m in frames.items():  # bones with a set frame (steering wheel, knob, plates): vanilla mod parts sit on it
        if n in eb:
            eb[n].matrix = Matrix([m[0:4], m[4:8], m[8:12], m[12:16]])
            log("bone frame", n, tuple(round(v, 3) for v in eb[n].head), "Y", tuple(round(v, 3) for v in eb[n].y_axis))
    bpy.ops.object.mode_set(mode="OBJECT")
    for n in new_bones:  # template bones (lamps, extras) all carry RotX/Y/Z
        src = arm.data.bones["taillight_l"].bone_properties
        dst = arm.data.bones[n].bone_properties
        for f in src.flags:
            nf = dst.flags.add()
            nf.name = f.name
    # barn doors swing wider than the template's side doors
    for n, lo, hi in (("door_dside_r", -1.75, 0.0), ("door_pside_r", 0.0, 1.75)):
        for c in arm.pose.bones[n].constraints:
            if c.type == "LIMIT_ROTATION":
                c.min_z, c.max_z = lo, hi
    bone_head = {b.name: b.head_local.copy() for b in arm.data.bones}
    log("bones:", len(bone_head))

    # 4. collisions: reshape template bounds to our geometry
    def col_obj(bone):
        for c in comp.children:
            if any(getattr(k, "subtarget", None) == bone for k in c.constraints):
                return c
        return None

    for c in list(comp.children):
        sub = next((k.subtarget for k in c.constraints if getattr(k, "subtarget", None)), None)
        if sub is None or sub not in bone_head:
            bpy.data.objects.remove(c)

    def replace_col(bone, points, bands=1):
        """the part's convex hull; bands > 1: one hull per height band (each a child of the bone's group, mass shared).
        The barn doors lean in toward the roof: one hull filled the chord of that curve, a slab up to 14 cm thick on
        the inner face that stood across the load opening with the doors open (user, in game 2026-12-13)"""
        c = col_obj(bone)
        if c is None:
            log("no col for", bone)
            return
        h = bone_head[bone]
        solid = next((m for m in c.data.materials if m and "VOID" not in m.name), c.data.materials[0])
        z0, z1 = min(p.z for p in points), max(p.z for p in points)
        step, mass = (z1 - z0) / bands, c.child_properties.mass
        for i in range(bands):
            lo, hi = z0 + i * step - 0.01, z0 + (i + 1) * step + 0.01  # 1 cm overlap: no seam to slip through
            me = hull_mesh([p - h for p in points if lo <= p.z <= hi], bone + ".col")
            me.materials.append(solid)
            ci = c
            if i:
                ci = c.copy()  # keeps the bone constraint and the composite parent
                ci.name = "%s_%d.col" % (bone, i)  # tools skip names ending .col
                for coll in c.users_collection:
                    coll.objects.link(ci)
            ci.data = me
            ci.location = (0, 0, 0)
            ci.rotation_euler = (0, 0, 0)
            ci.scale = (1, 1, 1)
            ci.child_properties.mass = mass / bands

    ch = ours["chassis"]
    cv = world_verts(ch)
    lower = [v for v in cv if v.z < Z(1.02) and abs(v.x) < 0.88]
    cab = [v for v in cv if v.z >= Z(0.97) and v.y > BM.DOOR_R - 0.03 and abs(v.x) < 0.88]
    boxv = [v for v in cv if v.z >= Z(0.97) and v.y <= BM.DOOR_R and abs(v.x) < 0.88]
    groups = [(lower, "a"), (cab, "b"), (boxv, "c")]
    meshes = [hull_mesh(p, n) for p, n in groups if len(p) >= 8]
    bm = bmesh.new()
    for m in meshes:
        bm.from_mesh(m)
        bpy.data.meshes.remove(m)
    chassis_pts = [v.co.copy() for v in bm.verts]
    for name in ("chassis", "chassis_lo_lod"):
        c = col_obj(name)
        me = bpy.data.meshes.new(name + ".col")
        bm.to_mesh(me)
        metal = next((m for m in c.data.materials if "METAL" in m.name), c.data.materials[0])
        me.materials.append(metal)
        c.data = me
        c.location = (0, 0, 0)
    bm.free()
    for bone in ("bonnet", "bumper_f", "bumper_r", "door_dside_f", "door_pside_f") + rear_parts + \
                ("windscreen", "window_lf", "window_rf") + rear_glass:
        replace_col(bone, world_verts(ours[bone]), 6 if bone in rear_parts else 1)
    # dummy box
    c = col_obj("chassis_dummy")
    allv = cv
    mn = Vector((min(v.x for v in allv), min(v.y for v in allv), Z(0.25)))
    mx = Vector((max(v.x for v in allv), max(v.y for v in allv), max(v.z for v in allv)))
    cen, ext = (mn + mx) / 2, mx - mn
    me = bpy.data.meshes.new("chassis_dummy.col")
    bmb = bmesh.new()
    bmesh.ops.create_cube(bmb, size=1, matrix=Matrix.Translation(cen) @ Matrix.Diagonal((ext.x, ext.y, ext.z, 1)))
    bmb.to_mesh(me)
    bmb.free()
    me.materials.append(c.data.materials[0])
    c.data = me
    c.location = (0, 0, 0)
    # wheels: rescale the template discs
    for wn in ("wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr"):
        c = col_obj(wn)
        me = c.data.copy()
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        sx = BM.WHEEL_W / (max(xs) - min(xs))
        sr = (2 * BM.WHEEL_R) / (max(ys) - min(ys))
        for v in me.vertices:
            v.co = Vector((v.co.x * sx, v.co.y * sr, v.co.z * sr))
        c.data = me
        c.location = (0, 0, 0)

    # 5. materials
    def load_img(tex_name):
        img = bpy.data.images.load(tex_paths[tex_name], check_existing=True)
        img.name = tex_name
        return img

    def tex_mat(template_name, new_name, tex_name, bump=None, spec=None):
        """copy a template material and point its samplers at our textures (diffuse, normal, spec)."""
        m = tmats[template_name].copy()
        m.name = new_name
        slots = {"DiffuseSampler": tex_name, "BumpSampler": bump, "SpecSampler": spec}
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and slots.get(n.name):
                n.image = load_img(slots[n.name])
                n.texture_properties.embedded = True
        return m

    def mesh_mat(name, bump="kaddi_flat_n"):  # vehicle_mesh copy with its own spec and normal maps
        return tex_mat("vehicle_generic_detail2", name, name, bump=bump, spec=name + "_s")

    wheel_paint = tmats["vehicle_generic_smallspecmap [PRIMARY]"].copy()
    wheel_paint.name = "kaddi_wheelpaint"
    wheel_paint.sz_paint_layer = "WHEEL"  # steel wheels take the in-game wheel colour

    M = {
        "paint": tmats["vehicle_generic_smallspecmap [PRIMARY]"],
        "glass": tmats["vehicle_generic_glasswindows2.001"],
        "plate": tmats["vehicle_licenseplate"],
        # wheel: Rockstar's tyre keeps the template's vehicle_tire material as is (vehshare textures, not embedded);
        # our rim gets a copy of it on our swatch atlas (in game other shaders on the wheel didn't draw)
        "vtyre": tmats["vehicle_generic_tyrewallblack"],
        "rim": tex_mat("vehicle_generic_tyrewallblack", "kaddi_rim", "kaddi_rim", bump="kaddi_flat_n", spec="kaddi_rim_s"),
        "lights": tex_mat("altior_lights", "kaddi_lights", "kaddi_lights"),
        "trim": mesh_mat("kaddi_trim", "kaddi_grain_n"),
        "rubber": mesh_mat("kaddi_rubber"),
        "chrome": mesh_mat("kaddi_chrome"),
        "steel": mesh_mat("kaddi_steel"),
        "hubcap": wheel_paint,
        "grey": mesh_mat("kaddi_grey"),
        "shut": tmats["vehicle_generic_doorshut [PRIMARY]"],
        "glass_in": tmats["vehicle_generic_glasswindows2"],  # vehicle_vehglass_inner
    }
    MAP = {
        "paint": "paint", "shut": "shut", "trim": "trim", "rubber": "rubber", "underbody": "rubber",
        "glass": "glass", "lens": "glass", "chrome": "chrome", "badge": "chrome", "steel": "steel", "interior": "interior",
        "seat": "seat", "plate": "plate", "lights": "lights", "hubcap": "hubcap", "grey": "grey",
        "vanilla_tyre": "vtyre",  # the spares (vanilla draugur: a body spare is a vehicle_tire geometry on a misc bone)
    }
    for n in SIMPLE_MATS:
        M[n] = mesh_mat("kaddi_" + n)
        MAP[n] = n
    for n in DETAIL:
        M[n] = tex_mat("vehicle_generic_detail2", "kaddi_" + n, "kaddi_" + n, bump="kaddi_" + n + "_n", spec="kaddi_" + n + "_s")
        MAP[n] = n
    M["cloth"].sz_paint_layer = "INTERIOR_TRIM"  # seat + door-card cloth takes the in-game interior trim colour
    # small black mouldings (steering wheel, heater knobs, vent slats): the trim textures at a third of the tile
    # (0.8 mm grain; 2.4 mm pebbles read coarse at 40 cm). Same images, so nothing new is embedded
    M["fine"] = tex_mat("vehicle_generic_detail2", "kaddi_fine", "kaddi_trim", bump="kaddi_trim_n", spec="kaddi_trim_s")
    MAP["fine"] = "fine"
    log("cloth shader", M["cloth"].shader_properties.filename, "->", M["cloth"].name)
    # original BF badge: GTA's vehicle_badges shader (alpha-tested decal)
    from bl_ext.user_default.sollumz.ydr.shader_materials import create_shader
    bad = create_shader("vehicle_badges.sps")
    bad.name = "kaddi_bfbadge"
    for n in bad.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            log("badge sampler", n.name)
            src = {"DiffuseSampler": "kaddi_bfbadge", "DamageSampler": "kaddi_bfbadge", "BumpSampler": "kaddi_bfbadge_n",
                   "SpecSampler": "kaddi_chrome_s"}.get(n.name)
            if src:
                n.image = load_img(src)
                n.texture_properties.embedded = True
    M["bfbadge"] = bad
    MAP["bfbadge"] = "bfbadge"
    # smoked acrylic (mod wind deflectors): the car's glass shader on a dark see-through texture
    M["smoke"] = tex_mat("vehicle_generic_glasswindows2.001", "kaddi_smoke", "kaddi_smoke")
    MAP["smoke"] = "smoke"
    # live gauges: vehicle_dash_emissive sampling the dashboardType's render target (a texture reference GTA fills,
    # so not embedded), as on the vanilla cars
    dial = create_shader("vehicle_dash_emissive.sps")
    dial.name = "kaddi_dials"
    rt = bpy.data.images.new(DIAL_RT, 4, 4)
    rt.filepath_raw = "//" + DIAL_RT + ".dds"  # Sollumz names the texture after the file
    spec = next(i for i in bpy.data.images if i.name.startswith("vehicle_generic_smallspecmap"))
    for n in dial.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            n.image = {"DiffuseSampler": rt, "SpecSampler": spec}.get(n.name)
            n.texture_properties.embedded = False
    log("dial texture", rt.name, "spec", spec.name if spec else None)
    M["dialrt"] = dial
    MAP["dialrt"] = "dialrt"

    def remap(o, wheel=False):
        me = o.data
        old = [m.name.split(".")[0] if m else "paint" for m in me.materials]
        targets = []
        for nm in old:
            key = MAP.get(nm, "paint")
            if nm not in MAP and not wheel:  # an unmapped material silently became body paint in game
                log("WARNING material %r on %s has no MAP entry: exported as paint" % (nm, o.name))
            if wheel:  # Rockstar's tyre on its own material, the rim's parts on swatches of ours
                key = "vtyre" if nm == "vanilla_tyre" else "rim"
            targets.append(M[key])
        if wheel:  # remember each face's own material: rim parts get its swatch
            wheel_src = [MAP.get(old[p.material_index], "paint") if p.material_index < len(old) else "paint"
                         for p in me.polygons]
        uniq = []
        for t in targets:
            if t not in uniq:
                uniq.append(t)
        idx_map = [uniq.index(t) for t in targets]
        # the lights carry their own atlas UVs from the build, Rockstar's tyre its own: keep them
        lens_uv = {}
        src_uv = me.uv_layers[0].data if len(me.uv_layers) else None
        for p in me.polygons:
            nm = old[p.material_index] if p.material_index < len(old) else "paint"
            if nm in ("lights", "bfbadge", "dialrt", "vanilla_tyre") and src_uv is not None:
                lens_uv[p.index] = [tuple(src_uv[li].uv) for li in p.loop_indices]
        new_idx = [idx_map[p.material_index] if p.material_index < len(idx_map) else 0 for p in me.polygons]
        me.materials.clear()
        for t in uniq:
            me.materials.append(t)
        for p, i in zip(me.polygons, new_idx):
            p.material_index = i
        box_uv(me)
        uvl = me.uv_layers["UVMap 0"].data
        # tiled detail normals: box_uv is 2 m per UV unit, so shrink the tile to cloth / grain scale
        detail = {M["seat"]: 8.0, M["trim"]: 13.0}
        detail.update({M[k]: 2.0 / v[3] for k, v in DETAIL.items()})  # box_uv is 2 m per UV unit
        detail[M["fine"]] = 2.0 / 0.05
        for p in me.polygons:
            k = detail.get(me.materials[p.material_index])
            if k:
                for li in p.loop_indices:
                    uvl[li].uv = uvl[li].uv * k
        if wheel:
            for p, src in zip(me.polygons, wheel_src):
                if p.index not in lens_uv:
                    uv = TX.swatch_uv({"hubcap": "kaddi_hubcap", "steel": "kaddi_steel", "alu": "kaddi_alu",
                                       "exhaust": "kaddi_exhaust", "rubber": "kaddi_rubber"}.get(src, "kaddi_trim"))
                    for li in p.loop_indices:
                        uvl[li].uv = uv
        for pi, uvs in lens_uv.items():
            for li, uv in zip(me.polygons[pi].loop_indices, uvs):
                uvl[li].uv = uv
        return lens_uv

    def plate_uv(o):
        me = o.data
        uvl = me.uv_layers["UVMap 0"].data
        pm = [i for i, m in enumerate(me.materials) if m == M["plate"]]
        for p in me.polygons:
            if p.material_index in pm and abs(p.normal.y) > 0.9:
                vs = [me.vertices[me.loops[li].vertex_index].co for li in p.loop_indices]
                x0, x1 = min(v.x for v in vs), max(v.x for v in vs)
                z0, z1 = min(v.z for v in vs), max(v.z for v in vs)
                for li in p.loop_indices:
                    v = me.vertices[me.loops[li].vertex_index].co
                    u = (v.x - x0) / max(x1 - x0, 1e-6)
                    if p.normal.y > 0:  # seen from ahead the car's +x is on the left: text runs +x -> -x
                        u = 1 - u
                    uvl[li].uv = (u, (v.z - z0) / max(z1 - z0, 1e-6))

    # 6. drawable models
    mark_shell(ours)
    car_centre = Vector((0, -0.1, Z(1.0)))
    livery_meshes = []
    for bone, o in ours.items():
        lens = remap(o)
        plate_uv(o)
        me = o.data
        if bone.startswith(("window", "windscreen")):
            add_inner_glass(me, M["glass"], M["glass_in"], car_centre)
        glass_uv(me, bone, (M["glass"], M["glass_in"]))
        lid = LIGHT_IDS.get(bone)
        glass_idx = [i for i, m in enumerate(me.materials) if m == M["glass"]]
        light_idx = [i for i, m in enumerate(me.materials) if m == M["lights"]]

        def alpha(p, lid=lid):
            if p.material_index in glass_idx or me.materials[p.material_index] == M["glass_in"]:
                # vanilla: side/rear windows 255 take the window tint (mod shop + diffuseTint), windscreen and lamp
                # lenses 0 stay clear
                return 1.0 if bone.startswith("window") else 0.0
            if p.material_index in light_idx:
                if bone.startswith("siren"):  # vanilla airtug: siren lamps alpha 0, lit by the siren system
                    return 0.0
                if lid:
                    return lid / 255
                if bone == "door_dside_r":  # plate lamps (the only lit faces on the doors): on with the tails
                    return LIGHT_IDS["taillight_l"] / 255
                # side repeaters baked into the chassis
                if bone == "chassis" and abs(p.center.x) > 0.79 and 0.9 < p.center.y < 1.2:
                    return (5 if p.center.x < 0 else 6) / 255
                return 1.0
            return 1.0

        if bone == "dials":
            set_colors(me, lambda p: 0.0, (1.0, 12 / 255, 1.0))  # the vanilla gauge faces' vertex colour
        else:
            set_colors(me, alpha)
        extra_uvs(me, [i for i, m in enumerate(me.materials) if m == M["paint"]])
        livery_meshes.append((me, {i for i, m in enumerate(me.materials) if m == M["paint"]}))
        o.name = bone
        o.parent = draw
        o.matrix_parent_inverse = Matrix()
        o.sollum_type = "sollumz_drawable_model"
        for vg in list(o.vertex_groups):
            o.vertex_groups.remove(vg)
        vg = o.vertex_groups.new(name=bone)
        vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
        mod = o.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        o.sz_lods.get_lod(LODLevel.VERYHIGH).mesh = me  # full detail -> bfkaddi_hi.yft
        o.sz_lods.get_lod(LODLevel.HIGH).mesh = me  # add_lods replaces it with the base yft's lighter HIGH
        add_lods(o, me, bone)
    ours["chassis"].sz_lods.get_lod(LODLevel.VERYLOW).mesh = vlow_hull(ours)
    livery_template(livery_meshes, os.path.join(OUTDIR, NAME + "_livery_template.png"))  # build.py ships it
    for o in ours.values():
        for a in ("lod_tier", "lod_inside", "lod_shell"):
            if o.data.attributes.get(a) is not None:
                o.data.attributes.remove(o.data.attributes[a])

    # wheel
    wme = wheel_local
    wme.name = "wheel_lf"
    tmp = bpy.data.objects.new("tmpw", wme)
    bpy.context.scene.collection.objects.link(tmp)
    remap(tmp, wheel=True)
    params = json.loads(bpy.data.meshes["tyre_lf"]["rockstar_tyre"])  # import_bought: rockstar_tyre.fit
    for m in (M["vtyre"], M["rim"]):  # one tyre deform for the whole wheel
        RT.set_params(m, params)
    vt = list(wme.materials).index(M["vtyre"])
    col = wme.color_attributes["Color 1"]  # Rockstar's tyre keeps its vertex colours, the rim goes white
    for p in wme.polygons:
        if p.material_index != vt:
            for li in p.loop_indices:
                col.data[li].color_srgb = (1.0, 1.0, 1.0, 1.0)
    extra_uvs(wme)
    bpy.data.objects.remove(tmp)
    bpy.data.objects.remove(wheel_obj_tmp)
    t_wheel.data = wme
    t_wheel.sz_lods.get_lod(LODLevel.VERYHIGH).mesh = wme  # full detail -> bfkaddi_hi.yft
    # lighter LODs: our rim decimated, Rockstar's own lighter tyre for that LOD
    rim = wme.copy()
    bm = bmesh.new()
    bm.from_mesh(rim)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == vt], context="FACES")
    bm.to_mesh(rim)
    bm.free()
    for lvl, ratio in LOD_WHEEL_RATIOS.items():
        name = "wheel_lf_" + lvl.lower()
        ty = bpy.data.meshes["tyre_lf_" + lvl.lower()]
        ty.materials.clear()
        ty.materials.append(M["vtyre"])
        extra_uvs(ty)
        parts = [bpy.data.objects.new(name, lod_mesh(rim, ratio, name, floor=LOD_FLOOR[lvl])), bpy.data.objects.new("t", ty)]
        for o in parts:
            bpy.context.scene.collection.objects.link(o)
        j = join_objs(parts, name)
        t_wheel.sz_lods.get_lod(getattr(LODLevel, lvl)).mesh = j.data
        j.data.name = name
        bpy.data.objects.remove(j)
    bpy.data.meshes.remove(rim)
    t_wheel.sz_lods.get_lod(LODLevel.VERYLOW).mesh = None  # drop the template's wheel there too
    t_wheel.name = "wheel_lf.child"

    # 6b. export scale (dims.EXPORT_SCALE: true scale x GTA_UPSCALE): one uniform scale of the finished rig about the
    # ground point, so meshes, every LOD, bones, collisions and seats stay consistent; wheel-space meshes (wheel model,
    # wheel discs) scale about their own hub, with the extra tyre factor.
    rescale_rig(arm, draw, comp, t_wheel, BM.EXPORT_SCALE, BM.TYRE_SCALE)

    # 7. names
    arm.name = NAME
    arm.data.name = NAME + ".skel"
    draw.name = NAME + ".mesh"
    comp.name = NAME + ".col"

    # sanity: every vertex group must name an existing bone
    for o in draw.children:
        for vg in o.vertex_groups:
            assert vg.name in arm.data.bones, (o.name, vg.name)

    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(OUTDIR.rstrip("/\\")), NAME + "_rigged.blend"))

    # 8. export (yft + the ytd its textures come from, the vehicles.meta txdName)
    txd = bpy.context.scene.sz_txds.new_texture_dictionary(NAME)
    for img in bpy.data.images:
        if img.name.startswith("kaddi_"):
            txd.new_texture(img)
    # every texture is referenced by name from bfkaddi.ytd (vehicles.meta txdName), as on the vanilla cars and the mods:
    # embedded copies loaded the main set twice (~6.5 MiB of graphics memory in the yft on top of the ytd)
    for m in bpy.data.materials:
        for n in (m.node_tree.nodes if m.node_tree else ()):
            if n.type == "TEX_IMAGE":
                n.texture_properties.embedded = False
    select_only([arm])
    res = bpy.ops.sollumz.export_assets(directory=OUTDIR + os.sep, direct_export=True, use_custom_settings=True,
                                        target_formats={"NATIVE"}, target_versions={"GEN8", "GEN9"},  # -> out/gen8, out/gen9
                                        limit_to_selected=True, apply_transforms=False, export_ytds=True)
    log("export result", res)

    # 9. mod-shop parts (mods.py), one .yft each like the vanilla kits: a one-bone fragment (<name>_<id>_ng at the
    # origin), rigid geometry in the attach bone's space, HIGH/MED/LOW, no physics, textures from bfkaddi.ytd
    if not mod_objs:
        return
    g = Matrix.Translation((0, 0, BM.GROUND)) @ Matrix.Scale(BM.EXPORT_SCALE, 4) @ Matrix.Translation((0, 0, -BM.GROUND))
    mod_objs.sort(key=lambda o: o["mod_order"])
    # build.py writes these into the carcols kit and the client's text labels
    with open(os.path.join(OUTDIR, "mods.json"), "w") as f:
        json.dump([{"model": "%s_%s" % (NAME, o.name[4:]), "id": o.name[4:], "slot": o["mod_slot"],
                    "slot_name": o["mod_slot_name"], "label": o["mod_label"], "bone": o["mod_bone"],
                    "off": [b for b in o["mod_off"].split(",") if b],
                    "links": ["%s_%s" % (NAME, i) for i in o["mod_links"].split(",") if i]} for o in mod_objs],
                  f, indent=1)
    mod_arms = []
    for o in mod_objs:
        name = "%s_%s" % (NAME, o.name[4:])
        bone = arm.data.bones[o["mod_bone"]]
        remap(o, wheel=o["mod_bone"].startswith("wheel_"))  # wheel-bone mods draw as the rim does (vehicle_tire)
        plate_uv(o)
        me = o.data
        me.transform(o.matrix_world)  # model space: the livery layout is read off it
        o.matrix_world = Matrix()
        extra_uvs(me, [i for i, m in enumerate(me.materials) if m == M["paint"]])  # before it moves to its bone
        me.transform(bone.matrix_local.inverted() @ g)
        # glass alpha 0: no window tint (lamps, beacons, deflectors); side glass (mod_tint) 255 takes it, as vanilla's
        clear = [i for i, m in enumerate(me.materials) if m == M["smoke"] or (m == M["glass"] and not o.get("mod_tint"))]
        glass_uv(me, "mod", (M["glass"], M["glass_in"]))  # lenses on one clear texel, as the car's (box UVs hit frit)
        # lit lamp faces carry their light ID (mods.spot_lamp: extra lights 14-17, vanilla mod lamps' vertex alpha)
        lids = [0] * len(me.polygons)
        if "light_id" in me.attributes:
            me.attributes["light_id"].data.foreach_get("value", lids)
        set_colors(me, lambda p: 0.0 if p.material_index in clear else lids[p.index] / 255 if lids[p.index] else 1.0)
        sk = bpy.data.armatures.new(name + ".skel")
        ao = bpy.data.objects.new(name, sk)
        bpy.context.scene.collection.objects.link(ao)
        ao.sollum_type = "sollumz_fragment"
        select_only([ao])
        bpy.ops.object.mode_set(mode="EDIT")
        eb = sk.edit_bones.new(name + "_ng")
        eb.head, eb.tail = (0, 0, 0), (0, 0.05, 0)
        to_bone = bone.matrix_local.inverted() @ g
        extra = json.loads(o["mod_bones"])  # the mod's own bones (e.g. exhaust_2 smoke), model space
        for bn, pos in extra.items():  # Sollumz tags them from the name: exhaust_2 = 50446, as vanilla
            xb = sk.edit_bones.new(bn)
            xb.head = to_bone @ Vector(pos)
            xb.tail = xb.head + Vector((0, 0.05, 0))
            xb.parent = eb
        bpy.ops.object.mode_set(mode="OBJECT")
        root = sk.bones[name + "_ng"]
        root.bone_properties.tag = 0
        for f in ("RotX", "RotY", "RotZ", "TransX", "TransY", "TransZ"):
            root.bone_properties.flags.add().name = f
        for bn in extra:
            for f in arm.data.bones["exhaust"].bone_properties.flags:
                sk.bones[bn].bone_properties.flags.add().name = f.name
        dr = bpy.data.objects.new(name + ".mesh", None)
        bpy.context.scene.collection.objects.link(dr)
        dr.sollum_type = "sollumz_drawable"
        dr.parent = ao
        for k in ("lod_dist_high", "lod_dist_med", "lod_dist_low", "lod_dist_vlow"):
            setattr(dr.drawable_properties, k, getattr(draw.drawable_properties, k))
        for vg in list(o.vertex_groups):  # no skin: vanilla mods are rigid on bone 0
            o.vertex_groups.remove(vg)
        o.name = name + "_model"
        o.matrix_world = Matrix()
        o.parent = dr
        o.matrix_parent_inverse = Matrix()
        o.sollum_type = "sollumz_drawable_model"
        o.sz_lods.get_lod(LODLevel.HIGH).mesh = me
        for lvl, ratio in (("MEDIUM", 0.5), ("LOW", 0.2)):
            o.sz_lods.get_lod(getattr(LODLevel, lvl)).mesh = lod_mesh(me, ratio, "%s_%s" % (name, lvl.lower()))
        mod_arms.append(ao)
        log("mod", name, "bone", bone.name, "tris", sum(len(p.vertices) - 2 for p in me.polygons))
    select_only(mod_arms)
    res = bpy.ops.sollumz.export_assets(directory=OUTDIR + os.sep, direct_export=True, use_custom_settings=True,
                                        target_formats={"NATIVE"}, target_versions={"GEN8", "GEN9"},
                                        limit_to_selected=True, apply_transforms=False, export_ytds=False)
    log("mod export result", res, len(mod_arms))


main()
