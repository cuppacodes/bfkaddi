"""The PD130 engine (parts/engines/pd130: git submodule parts/, private repo cuppacodes/vehicle-parts) placed in the
Kaddi's bay.

pd130 builds in its own frame (true metres, crank axis at the origin, +X belt end, +Y intake side = front, see
parts/engines/pd130/README.md). Here that frame is scaled by 1/TRUE_SCALE (the export's true-scale step brings it back to real
size) and put with the crank axis at CRANK (x, y, h). ANCHORS give the van's pipes and shafts their engine ends.
"""
import os, sys
from mathutils import Matrix, Vector
import dims as D
import geom as G

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "parts", "engines", "pd130")
CRANK = (0.07, 1.53, 0.36)
# pd130 material key -> the van's material (e*: textured engine-bay materials, rig_export.ENGINE_TEX)
MATS = {"cast": "ecast", "alu": "ealu", "plastic": "eplastic", "rubber": "ehose", "steel": "steel", "heat": "eheat",
        "yellow": "yellow", "white": "white", "red": "red"}
# preview colours of the engine-bay materials (the game uses rig_export's generated textures)
EMATS = {"ecast": ((0.20, 0.20, 0.21), 0.3, 0.6), "ealu": ((0.50, 0.50, 0.51), 0.7, 0.5),
         "eplastic": ((0.035, 0.035, 0.04), 0.0, 0.6), "ehose": ((0.02, 0.02, 0.02), 0.0, 0.8),
         "eheat": ((0.16, 0.12, 0.09), 0.5, 0.7), "ecore": ((0.18, 0.18, 0.19), 0.5, 0.5)}


def init_mats():
    for name, (col, metal, rough) in EMATS.items():
        G.mat(name, col, metal, rough)


def _pd():
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    try:
        import pd130
    except ImportError as e:
        raise SystemExit("parts submodule missing, run: git submodule update --init (%s)" % e)
    return pd130


def matrix():
    return Matrix.Translation((CRANK[0], CRANK[1], D.Z(CRANK[2]))) @ Matrix.Scale(1 / D.TRUE_SCALE, 4)


def to_van(p):
    """an engine-local point as (x, y, h) in the van frame."""
    p = matrix() @ Vector(p)
    return (p.x, p.y, p.z - D.GROUND)


def point(name):
    """engine anchor `name` as (x, y, h) in the van frame."""
    return to_van(_pd().ANCHORS[name])


def build():
    init_mats()
    objs = _pd().build(mats={k: G.MATS[v] for k, v in MATS.items()})
    m = matrix()
    for ob in objs:
        ob.matrix_world = m @ ob.matrix_world
        G.apply_tf(ob)
    return objs
