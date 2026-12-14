"""Where the yft's memory goes: vertices dominate (~60 B each in vehicle layouts; the yft is all virtual memory).
For every drawable model and LOD of the rigged blend, counts the GPU vertices a mesh becomes as attributes are added:
positions -> +material -> +normal -> +each UV layer -> +colour. The jumps show what splits vertices (hard normals,
box-UV seams, livery UV1). Sollumz exports ~5% more than the last column (tangents, geometry splits).
  blender -b build/bfkaddi_rigged.blend --python tools/vsplit.py      (VSPLIT_TOP=20 rows per LOD)
"""
import bpy, collections, os
import numpy as np
from bl_ext.user_default.sollumz.sollumz_properties import LODLevel

top = int(os.environ.get("VSPLIT_TOP", "12"))
tot = collections.defaultdict(collections.Counter)
rows = []
for o in bpy.data.objects:
    if getattr(o, "sollum_type", "") != "sollumz_drawable_model" or o.name.startswith("bfkaddi_"):
        continue
    for lvl in ("VERYHIGH", "HIGH", "MEDIUM", "LOW", "VERYLOW"):  # VERYHIGH = bfkaddi_hi.yft
        me = o.sz_lods.get_lod(getattr(LODLevel, lvl)).mesh
        if not me:
            continue
        n = len(me.loops)
        lv = np.empty(n, np.int64)
        me.loops.foreach_get("vertex_index", lv)
        pm = np.empty(len(me.polygons), np.int64)
        me.polygons.foreach_get("material_index", pm)
        lt = np.empty(len(me.polygons), np.int64)
        me.polygons.foreach_get("loop_total", lt)
        cn = np.empty(n * 3, np.float32)
        me.corner_normals.foreach_get("vector", cn)
        cols, names = [lv[:, None], np.repeat(pm, lt)[:, None], np.round(cn.reshape(-1, 3) * 1000)], ["v", "mat", "nrm"]
        for u in me.uv_layers:
            a = np.empty(n * 2, np.float32)
            u.data.foreach_get("uv", a)
            cols.append(np.round(a.reshape(-1, 2) * 2048))
            names.append(u.name)
        for c in me.color_attributes:
            a = np.empty(len(c.data) * 4, np.float32)
            c.data.foreach_get("color", a)
            a = a.reshape(-1, 4)
            cols.append(np.round((a[lv] if c.domain == "POINT" else a) * 255))
            names.append("col")
        r = {nm: len(np.unique(np.concatenate(cols[:k + 1], 1), axis=0)) for k, nm in enumerate(names)}
        assert r["v"] <= r["mat"] <= r["nrm"] <= list(r.values())[-1], (o.name, lvl, r)  # each attribute only splits
        tris = int((lt - 2).sum())
        rows.append((lvl, o.name, tris, r))
        tot[lvl].update(r)
        tot[lvl]["tris"] += tris
for lvl, c in tot.items():
    print("VSPLIT %-8s" % lvl, " ".join("%s %d" % kv for kv in c.items()))
for lvl in tot:
    for _, name, tris, r in sorted((x for x in rows if x[0] == lvl), key=lambda x: -list(x[3].values())[-1])[:top]:
        print("VSPLIT %-8s %-22s %6d t  " % (lvl, name, tris) + " ".join("%s %d" % kv for kv in r.items()))
