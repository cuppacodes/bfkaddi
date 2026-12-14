"""Swing the bonnet / doors open about their rig pivots (rig_export / dims.py) for previews and audits, with whatever
sits inside a part's bounds (window glass, wiper, plate): PREVIEW_OPEN=door_dside_f:65,door_pside_r:90,bonnet:50.
Model space (kd_model / bfkaddi_model.blend), not the 0.956-scaled rigged blend.
"""
import math
import os
import bpy
from mathutils import Matrix, Vector
import dims as D

PIV = {"door_dside_f": ((-D.DOOR_HINGE_X, D.DOOR_F - 0.01, 0), "Z", -1), "door_pside_f": ((D.DOOR_HINGE_X, D.DOOR_F - 0.01, 0), "Z", 1),
       "door_dside_r": ((-D.REAR_DOOR_W, D.TAIL_Y - 0.02, 0), "Z", -1), "door_pside_r": ((D.REAR_DOOR_W, D.TAIL_Y - 0.02, 0), "Z", 1),
       "bonnet": ((0, D.BONNET_R + 0.005, D.Z(D.BONNET_HINGE_H)), "X", 1)}


def _box(o):
    vs = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [min(v[i] for v in vs) for i in range(3)], [max(v[i] for v in vs) for i in range(3)]


def open_parts(spec=None, log=print):
    """spec 'part:deg,...' (default $PREVIEW_OPEN)."""
    spec = os.environ.get("PREVIEW_OPEN", "") if spec is None else spec
    for item in filter(None, spec.split(",")):
        n, deg = item.split(":")
        p, ax, sgn = PIV[n]
        m = Matrix.Translation(p) @ Matrix.Rotation(math.radians(sgn * float(deg)), 4, ax) @ Matrix.Translation(-Vector(p))
        lo, hi = _box(bpy.data.objects[n])
        movers = [bpy.data.objects[n]] + [o for o in bpy.data.objects if o.type == "MESH" and o.name not in PIV and
                  o.name != "chassis" and not o.name.startswith("mod_") and
                  all(lo[i] - 0.02 <= a and b <= hi[i] + 0.02 for i, (a, b) in enumerate(zip(*_box(o))))]
        movers += [o for o in bpy.data.objects if o.name.startswith("mod_") and o.get("mod_bone") == n]  # as in game
        for o in movers:
            o.matrix_world = m @ o.matrix_world
        log("[poses] opened", n, "with", [o.name for o in movers[1:]])
