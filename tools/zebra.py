# zebra-stripe surface check: mirror body + horizontal stripe world; wobbly stripes = lumpy panel normals.
# blender -b build/bfkaddi_model.blend --python tools/zebra.py -- <outdir>   (all mods show: the model blend has them)
import bpy, sys, math
out = sys.argv[sys.argv.index("--") + 1]
sc = bpy.context.scene
w = sc.world or bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
nt = w.node_tree; nt.nodes.clear()
tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 40.0
sn = nt.nodes.new("ShaderNodeMath"); sn.operation = "SINE"
gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.0
bg = nt.nodes.new("ShaderNodeBackground"); o = nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(tc.outputs["Generated"], sep.inputs[0]); nt.links.new(sep.outputs[2], mul.inputs[0])
nt.links.new(mul.outputs[0], sn.inputs[0]); nt.links.new(sn.outputs[0], gt.inputs[0])
nt.links.new(gt.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], o.inputs[0])
m = bpy.data.materials.new("zebra"); m.use_nodes = True
p = m.node_tree.nodes["Principled BSDF"]; p.inputs["Metallic"].default_value = 1.0; p.inputs["Roughness"].default_value = 0.02
for ob in sc.objects:
    if ob.type == "MESH":
        for s in ob.material_slots:
            if s.material and s.material.name.split(".")[0] in ("paint", "body", "kaddi_paint"):
                s.material = m
    if ob.name.startswith("preview_ground"): ob.hide_render = True
sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = 1280, 720
cams = [("zside_l", (-4.5, -0.5, 0.45), (0, -0.5, 0.25)), ("zside_r", (4.5, -0.5, 0.45), (0, -0.5, 0.25)),
        ("zfront", (2.6, 4.8, 0.9), (0, 1.6, 0.2)), ("zrear", (-2.2, -5.2, 0.9), (0, -2.0, 0.3))]
from mathutils import Vector
for n, c, t in cams:
    cd = bpy.data.cameras.new(n); cd.lens = 35; co = bpy.data.objects.new(n, cd); sc.collection.objects.link(co)
    co.location = c; d = Vector(t) - Vector(c); co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.camera = co; sc.render.filepath = out + "/" + n + ".png"; bpy.ops.render.render(write_still=True)
