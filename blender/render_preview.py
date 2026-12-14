"""Render preview shots matching the reference angles. Usage:
blender -b file.blend --python render_preview.py -- <outdir> [views...]
"""
import bpy, sys, math, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
outdir = os.path.abspath(argv[0])
want = argv[1:]
os.makedirs(outdir, exist_ok=True)
sc = bpy.context.scene
for eng in ((os.environ["PREVIEW_ENGINE"],) if os.environ.get("PREVIEW_ENGINE") else ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")):
    try:
        sc.render.engine = eng
        break
    except Exception:
        pass
sc.render.resolution_x = 1280
sc.render.resolution_y = 720
sc.render.film_transparent = False
try:
    sc.eevee.taa_render_samples = 32
except Exception:
    pass

world = bpy.data.worlds.new("w") if not sc.world else sc.world
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.42, 0.42, 0.43, 1)
bg.inputs[1].default_value = 0.9
HDRI = os.path.join(os.path.dirname(bpy.app.binary_path), "%d.%d" % bpy.app.version[:2], "datafiles", "studiolights",
                    "world", os.environ.get("PREVIEW_HDRI", "city.exr"))
if os.path.exists(HDRI):
    nt = world.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(HDRI)
    # HDRI lights + reflects the car; camera sees a plain grey backdrop
    mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    bg2 = nt.nodes.new("ShaderNodeBackground")
    bg2.inputs[0].default_value = (0.42, 0.42, 0.43, 1)
    bg.inputs[1].default_value = 1.0
    nt.links.new(env.outputs["Color"], bg.inputs[0])
    out = nt.nodes.get("World Output")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg.outputs[0], mix.inputs[1])
    nt.links.new(bg2.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])

# ground
if "preview_ground" not in bpy.data.objects:
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.55))
    g = bpy.context.active_object
    g.name = "preview_ground"
    m = bpy.data.materials.new("ground")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.28, 0.28, 0.29, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    g.data.materials.append(m)

sun = bpy.data.lights.new("sun", "SUN")
sun.energy = 2.2
sun.angle = math.radians(8)
so = bpy.data.objects.new("sun", sun)
sc.collection.objects.link(so)
so.rotation_euler = (math.radians(40), math.radians(10), math.radians(-35))
area = bpy.data.lights.new("fill", "AREA")
area.energy = 400
area.size = 8
ao = bpy.data.objects.new("fill", area)
sc.collection.objects.link(ao)
ao.location = (6, 6, 6)
ao.rotation_euler = (math.radians(-45), math.radians(35), math.radians(10))
try:
    sc.view_settings.view_transform = "AgX"
except Exception:
    pass

cam_data = bpy.data.cameras.new("cam")
cam_data.lens = float(os.environ.get("PREVIEW_LENS", 50))
cam = bpy.data.objects.new("cam", cam_data)
sc.collection.objects.link(cam)
sc.camera = cam

VIEWS = {
    "fr34": (7.2, 6.6, 1.6),
    "ws": (0.9, 3.4, 1.25),
    "step_l": (-1.5, 1.2, 1.7),
    "join_up": (0.0, 0.35, 0.55),
    "join_l": (0.25, 0.1, 0.65),
    "part_rear": (0.0, -2.0, 0.78),
    "side_r": (3.2, -0.3, 0.35),
    "side_l": (-3.2, -0.3, 0.35),
    "part_cab": (0.1, 0.55, 0.62),
    "step_f": (-0.3, 2.2, 1.9),
    "front": (0.3, 9.0, 1.4),
    "fl34": (-7.2, 6.6, 1.4),
    "rl34": (-7.0, -6.8, 1.9),
    "rr34": (7.0, -6.8, 1.9),
    "side": (10.0, 0.0, 0.6),
    "rear": (0.0, -9.0, 1.2),
    "top": (0.01, 0.0, 12.0),
    "cab": (3.2, 2.6, 1.9),
    "nose": (1.6, 4.6, 0.9),
    "wheel": (2.3, 2.4, -0.05),
    "apillar": (1.7, 1.6, 1.25),
    "bpost": (-1.9, 0.9, 1.3),
    "tail": (-1.8, -4.6, 1.2),
    "wheel_l": (-1.6, 2.2, -0.15),
    "driver": (-0.38, 0.12, 0.66),
    "seat": (-0.25, 0.55, 0.62),
    "bay": (0.9, 3.6, 1.3),
    "underbonnet": (0.45, 1.15, 0.28),
    "cargo": (0.35, -3.6, 0.9),
    "fp_left": (-0.38, 0.14, 0.66),
    "fp_right": (-0.38, 0.14, 0.66),
    "fp_up": (-0.38, 0.14, 0.66),
    "crease": (2.4, 0.2, 0.55),
    "cargo_in": (-0.45, -1.95, 0.80),
    "cockpit": (0.25, 0.05, 0.75),
    "mirror": (1.7, 1.6, 0.75),
    "seats": (1.5, 0.9, 0.80),
    "dcard": (0.30, -0.05, 0.70),
    "ref_fl": (-4.2, 6.4, 2.9),
    "ref_rl": (-6.3, -6.2, 0.9),
    "ref_rr": (3.2, -5.6, 1.6),
    "rlamp": (-1.25, -3.05, 0.35),
    "hlamp": (-1.1, 3.2, 0.3),
    "badge_f": (0.25, 2.9, 0.28),
    "badge_fs": (0.9, 2.45, 0.2),
    "badge_ff": (0.0, 3.0, 0.2),
    "cab_side": (-2.3, 0.25, 0.55),
    "cab_back": (0.05, -0.35, 0.55),
    "box_side": (-0.1, -0.6, 0.6),
    "fp_driver": (-0.38, -0.02, 0.70),
    "dash_c": (0.30, 0.05, 0.55),
    "seats_f": (0.0, 0.85, 0.45),
    "cargo_rear": (0.0, -2.9, 0.85),
    "cargo_fwd": (0.3, -1.95, 0.95),
    "door_in": (0.2, 0.3, 0.45),
    "rear_in": (0.0, -0.9, 0.75),
    "wheel_badge": (-0.38, 0.30, 0.55),
    "rcorner": (-1.3, -2.9, 1.1),
    "cab_rear": (0.25, 0.75, 0.75),
    "pass_dash": (0.30, 0.10, 0.62),
    "roof_in": (0.0, 0.2, 0.55),
    "cargo_side": (0.55, -1.0, 0.95),
    "under_f": (2.4, 3.6, -1.6),  # from below: render with PREVIEW_HIDE=preview_ground
    "under_r": (2.4, -3.8, -1.6),
    "bpil_in": (-0.2, 0.1, 0.75),
    "word_r": (-0.25, -3.1, 0.45),
    "col_side": (-1.35, 0.50, 0.25),  # driver door hidden: column + footwell from the side
    "footwell": (-0.36, 0.35, 0.12),  # from the seat cushion down into the pedals
    "floor_d": (-0.75, 0.20, 0.35),  # down into the driver footwell over the seat edge
    "seat_low": (-1.05, 0.95, 0.05),  # driver door hidden: seat side, recliner, runners
    "grille_end": (-0.15, 2.75, 0.30),  # outer end of the grille by the headlamp
    "plamp": (-0.2, -2.75, -0.05),  # plate lamps, looking up into the recess  # rear lettering close-up
    "arch_f": (-1.9, 1.9, 0.35),  # front-left wheel arch lip
    "bumper_l": (-0.95, 3.15, 0.05),  # lower bumper intake / fog insert, left
    "bumper_r": (0.95, 3.15, 0.05),
    "wing_l": (-1.25, 2.55, 0.55),
    "sw_side": (-1.15, 0.30, 0.50),  # steering wheel from the driver's door (hide door_dside_f,window_lf)  # bonnet / wing / indicator junction, left
    "dopen_in": (-2.2, -1.0, 0.95),  # inside of the driver's door swung open 65 deg (scratch blend)  # from the cab, up and back at the passenger-side B-pillar / box roof step
}
TARGETS = {"side_r": (0.0, -0.3, 0.2), "side_l": (0.0, -0.3, 0.2), "part_rear": (0.0, -0.3, 0.5), "part_cab": (-0.1, -0.5, 0.45), "ws": (-0.1, 1.15, 0.62), "join_up": (0.0, -0.6, 1.05), "join_l": (-0.75, -0.35, 0.75), "step_l": (-0.6, -0.2, 1.0), "step_f": (-0.3, -0.2, 1.0), "sw_side": (-0.375, 0.62, 0.38), "wing_l": (-0.78, 1.98, 0.27), "bumper_l": (-0.55, 2.15, -0.12), "bumper_r": (0.55, 2.15, -0.12), "grille_end": (-0.36, 2.11, 0.18), "seat_low": (-0.45, 0.15, -0.05), "floor_d": (-0.38, 0.85, -0.12), "col_side": (-0.35, 0.85, 0.05), "footwell": (-0.33, 1.0, -0.12), "plamp": (-0.21, -2.13, 0.27), "dopen_in": (-1.25, 0.40, 0.45), "arch_f": (-0.85, 1.45, 0.15), "word_r": (-0.40, -2.2, 0.40), "bpil_in": (0.75, -0.6, 0.95), "under_f": (0, 0.9, -0.35), "under_r": (0, -1.2, -0.35), "cab_rear": (-0.2, -0.6, 0.35), "pass_dash": (0.45, 1.0, 0.35), "roof_in": (0.0, 0.5, 1.0), "cargo_side": (-0.85, -1.4, 0.2), "rcorner": (-0.75, -2.0, 0.95), "fp_driver": (-0.28, 1.0, 0.30), "dash_c": (-0.15, 0.95, 0.35), "seats_f": (0.0, -0.1, 0.1), "cargo_rear": (0.0, -0.6, 0.2), "cargo_fwd": (-0.2, -0.4, 0.3), "door_in": (-0.8, 0.35, 0.2), "rear_in": (0.0, -2.1, 0.3), "wheel_badge": (-0.38, 0.62, 0.38), "cab_side": (0, 0.35, 0.1), "cab_back": (-0.1, 0.9, 0.2), "box_side": (-0.8, -1.6, 0.2), "badge_fs": (0, 2.12, 0.18), "badge_ff": (0, 2.12, 0.18), "badge_f": (0, 2.12, 0.18), "rlamp": (-0.76, -2.1, 0.27), "hlamp": (-0.6, 2.1, 0.18), "ref_fl": (-0.1, 0.3, 0.3), "ref_rl": (0, -0.4, 0.35), "ref_rr": (0, -1.2, 0.45), "dcard": (-0.75, 0.45, 0.20), "seats": (-0.38, 0.05, 0.05), "mirror": (0.93, 0.78, 0.53), "cockpit": (-0.15, 0.75, 0.35), "cargo_in": (0.8, -1.0, 0.78), "crease": (0.8, -0.4, 0.30), "fp_left": (-1.2, 0.25, -0.15), "fp_right": (1.2, 0.0, 0.35), "fp_up": (-0.2, 0.7, 1.3), "underbonnet": (-0.1, 1.75, 0.40), "bay": (0, 1.55, -0.05), "cargo": (0, -0.6, 0.2), "seat": (0.38, -0.05, 0.10), "wheel_l": (-0.75, 1.25, -0.27), "driver": (-0.40, 0.73, 0.40), "bpost": (-0.72, -0.12, 0.95), "apillar": (0.6, 0.7, 0.65), "wheel": (0.75, 1.25, -0.26), "cab": (0, 0.4, 0.7), "nose": (0, 1.8, -0.05), "tail": (0, -2.1, 0.3)}
target = Vector((0, -0.05, 0.25))
# PREVIEW_CAM="name:cx,cy,cz:tx,ty,tz;name2:...": one-off cameras, rendered as <name>.png
for spec in filter(None, os.environ.get("PREVIEW_CAM", "").split(";")):
    n, c, t = spec.split(":")
    VIEWS[n], TARGETS[n] = tuple(map(float, c.split(","))), tuple(map(float, t.split(",")))
    want.append(n)
# PREVIEW_SHUT=1: show the door-shut material dark red, to check which faces carry it
if os.environ.get("PREVIEW_SHUT"):
    for m in bpy.data.materials:
        if m.name.split(".")[0] == "shut" and m.node_tree:
            for nd in m.node_tree.nodes:
                if nd.type == "BSDF_PRINCIPLED":
                    nd.inputs["Base Color"].default_value = (0.35, 0.02, 0.02, 1)
# PREVIEW_CULL=1: cull back faces like the game does, to catch see-through single-sided shells
if os.environ.get("PREVIEW_CULL"):
    for m in bpy.data.materials:
        m.use_backface_culling = True
# PREVIEW_LOD=VERYHIGH|MEDIUM|LOW|VERYLOW (rigged blend): show each drawable model's LOD mesh instead of the base
# yft's HIGH (none = hidden). VERYHIGH = full detail, bfkaddi_hi.yft
if os.environ.get("PREVIEW_LOD"):
    from bl_ext.user_default.sollumz.sollumz_properties import LODLevel
    _lvl = getattr(LODLevel, os.environ["PREVIEW_LOD"])
    for o in bpy.data.objects:
        if o.type == "MESH" and o.sz_lods.get_lod(LODLevel.HIGH).mesh is not None:
            me = o.sz_lods.get_lod(_lvl).mesh
            if me is None:
                o.hide_render = True
            else:
                o.data = me
# PREVIEW_OPEN=door_dside_f:65,door_pside_r:90,bonnet:50: swing parts open (poses.py)
if os.environ.get("PREVIEW_OPEN"):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import poses
    poses.open_parts(log=lambda *a: print(*a, flush=True))
# mod-shop parts are hidden unless PREVIEW_MODS=lip,roofrack (ids from mods.CATALOGUE) or PREVIEW_MODS=all
_mods = set(filter(None, os.environ.get("PREVIEW_MODS", "").split(",")))
for o in bpy.data.objects:
    if o.name.startswith("mod_") and "all" not in _mods and o.name[4:] not in _mods:
        o.hide_render = True
# a shown mod hides the stock parts it replaces (turnOffBones), and their child parts, as in game
_off = {b for o in bpy.data.objects if o.name.startswith("mod_") and not o.hide_render
        for b in o.get("mod_off", "").split(",") if b}
for o in bpy.data.objects:
    if o.name in _off or o.get("bone_parent") in _off or (o.name == "plate_f" and "bumper_f" in _off):
        o.hide_render = True
# PREVIEW_HIDE=bonnet,door_dside_r: hide parts (prefix match) to look inside
for pre in filter(None, os.environ.get("PREVIEW_HIDE", "").split(",")):
    for o in bpy.data.objects:
        if o.name.startswith(pre):
            o.hide_render = True
for name, loc in VIEWS.items():
    if want and name not in want:
        continue
    cam.location = loc
    d = Vector(TARGETS.get(name, target)) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(outdir, name + ".png")
    bpy.ops.render.render(write_still=True)
print("RENDERED")
