"""What is at this pixel of a preview render? Ray-casts the render_preview camera through pixels and prints the first
render-visible face hit (object, material, face index, world position, normal). Hidden mods and collisions are skipped.

blender -b build/bfkaddi_rigged.blend --python tools/pick.py -- "cx,cy,cz:tx,ty,tz" <lens> <px,py> [px,py ...]

Camera spec and lens as in PREVIEW_CAM / PREVIEW_LENS; pixels on the 1280x720 render. The rigged blend is rescaled
(0.956): pick in the blend that made the render. PICK_THRU=glass,lens looks through faces whose material name
contains any of those words; PREVIEW_HIDE is honoured like render_preview.py; PREVIEW_CULL=1 looks past back faces
(n . d > 0), as a culled render (and the game) shows them. PREVIEW_OPEN=bonnet:75,... opens parts first (poses.py).
"""
import bpy, os, sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
if os.environ.get("PREVIEW_OPEN"):  # swing doors / bonnet open first, as render_preview.py does
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender"))
    import poses
    poses.open_parts()
c, t = ([float(v) for v in s.split(",")] for s in argv[0].split(":"))
lens, pixels = float(argv[1]), [tuple(int(v) for v in p.split(",")) for p in argv[2:]]
cam, fwd = Vector(c), (Vector(t) - Vector(c)).normalized()
right = fwd.cross(Vector((0, 0, 1))).normalized()
up = right.cross(fwd)
f = lens / 36.0 * 1280  # Blender's default 36 mm sensor, horizontal fit
dg = bpy.context.evaluated_depsgraph_get()
THRU = [w for w in os.environ.get("PICK_THRU", "").split(",") if w]
HIDE = tuple(w for w in os.environ.get("PREVIEW_HIDE", "").split(",") if w)  # same prefixes the render hid
CULL = bool(os.environ.get("PREVIEW_CULL"))


def visible(ob):
    return not (ob.hide_render or ob.name.endswith(".col") or ob.name.startswith("mod_") or not ob.visible_get()
                or (HIDE and ob.name.startswith(HIDE)))


for px, py in pixels:
    d = (fwd * f + right * (px - 640) - up * (py - 360)).normalized()
    o, out = cam.copy(), "miss"
    for _ in range(32):
        hit, loc, nrm, idx, ob, _m = bpy.context.scene.ray_cast(dg, o, d)
        if not hit:
            break
        if not visible(ob):
            o = loc + d * 1e-4
            continue
        mi = ob.data.polygons[idx].material_index
        mat = ob.material_slots[mi].name if mi < len(ob.material_slots) else None
        if any(w in (mat or "") for w in THRU) or (CULL and nrm.dot(d) > 0):
            o = loc + d * 1e-4
            continue
        out = "%s %s face %d at (%.3f, %.3f, %.3f) n (%.2f, %.2f, %.2f)" % (ob.name, mat, idx, *loc, *nrm)
        out += "" if CULL else " (back face: culled in game)" if nrm.dot(d) > 0 else ""
        break
    print("PICK %d,%d %s" % (px, py, out), flush=True)
