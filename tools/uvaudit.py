"""Smeared-texture audit: faces whose texel density (UV size / world size, first UV layer) is far below their
material's median show a stretched, blurry texture in game; a face with almost no UV area shows one flat texel.

blender -b build/bfkaddi_rigged.blend --python tools/uvaudit.py -- [factor, default 4]

Per material: median density, then the world area of faces under median/factor (stretched) and of near-zero-UV faces,
with the biggest offending spots (10 cm cells). Mods, collisions and hidden objects are skipped; paint, glass and the
emissive lamp atlas are skipped too (their shaders do not tile a detail texture over UV0).
"""
import bpy, math, sys
from collections import defaultdict

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FACTOR = float(argv[0]) if argv and argv[0] != "-v" else 4.0  # -v: list every material
SKIP = ("paint", "glass", "lights", "lamp", "emissive", "dials", "plate", "badge", "decal")

dens = defaultdict(list)  # material -> [(density, area, centre)]
for ob in bpy.data.objects:
    if ob.type != "MESH" or ob.hide_render or ob.name.endswith(".col") or ob.name.startswith("mod_"):
        continue
    me = ob.data
    if not me.uv_layers:
        continue
    uv = me.uv_layers[0].data
    mw = ob.matrix_world
    for p in me.polygons:
        mat = me.materials[p.material_index].name if me.materials else "-"
        if any(w in mat.lower() for w in SKIP):
            continue
        area = p.area * abs(mw.determinant()) ** (2 / 3)
        if area < 1e-6:
            continue
        pts = [uv[i].uv for i in p.loop_indices]
        ua = abs(sum(pts[i].x * pts[i - 1].y - pts[i - 1].x * pts[i].y for i in range(len(pts)))) / 2
        dens[mat].append((math.sqrt(ua / area), area, mw @ p.center))

rows = []
for mat, fs in dens.items():
    ds = sorted(d for d, _, _ in fs)
    med = ds[len(ds) // 2]
    tot = sum(a for _, a, _ in fs)
    bad = [(a, c) for d, a, c in fs if d < med / FACTOR]
    flat = sum(a for d, a, _ in fs if d < med / 100)
    cells = defaultdict(float)
    for a, c in bad:
        cells[tuple(round(v / 0.1) for v in c)] += a
    rows.append((sum(a for a, _ in bad), mat, med, tot, flat, sorted(cells.items(), key=lambda kv: -kv[1])[:4]))
for bad, mat, med, tot, flat, cells in sorted(rows, key=lambda r: -r[0]):
    if bad < 0.005 and "-v" not in argv:
        continue
    print("UV %-40s median %7.3f  stretched %.3f m2 of %.3f (%.0f%%)  flat %.3f m2  at %s" % (
        mat[:40], med, bad, tot, 100 * bad / tot, flat,
        " ".join("(%.1f,%.1f,%.1f):%.3f" % (*(k * 0.1 for k in key), a) for key, a in cells)))
