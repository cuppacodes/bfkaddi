"""Full pipeline: import the purchased Caddy model (BF/Kaddi-branded, split into GTA parts) -> rig + export with
Sollumz -> copy into the FiveM resource.  The procedural blender/build_model.py is kept as a helper library.

python build.py [--source model.fbx] [--template path/to/any_addon_car.yft] [--blender path/to/blender.exe] [--preview]
"""
import argparse, glob, json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DEF_BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
DEF_TEMPLATE = os.environ.get("BF_TEMPLATE")  # any add-on car .yft (Sollumz rig template), e.g. a gen9 altior.yft


NAME = "bfkaddi"
DEF_SOURCE = os.path.join(ROOT, "source", "fbx", "Volkswagen Caddy.FBX")


MOD_ITEM = """        <Item>
          <modelName>{model}</modelName>
          <modShopLabel>{key}</modShopLabel>
          {linked}
          {off}
          <type>{slot}</type>
          <bone>{bone}</bone>
          <collisionBone>chassis</collisionBone>
          <cameraPos>VMCP_DEFAULT</cameraPos>
          <audioApply value="1.000000" />
          <weight value="20" />
          <turnOffExtra value="false" />
          <disableBonnetCamera value="false" />
          <allowBonnetSlide value="true" />
        </Item>"""
SLOT_ITEM = """        <Item>
          <slot>{slot}</slot>
          <name>{key}</name>
        </Item>"""
LINK_ITEM = """        <Item>
          <modelName>{model}</modelName>
          <bone>{bone}</bone>
          <turnOffExtra value="false" />
        </Item>"""
# GTA's generic Benny's "supermod" parts: self-contained models (embedded textures) that any kit can list by name, as
# peyote3's does, on bones rig_export places for them. (model, count, slot, slot label, bone, turnOffBones, shop label)
VANILLA = [("chistwheel_smod%d", 16, "VMT_STEERING", "Steering Wheel", "steeringwheel", ["steeringwheel"], "SMOD_STEER%d"),
           ("knob_smod%d", 15, "VMT_KNOB", "Gear Knob", "misc_m", ["misc_m"], "SMOD_KNOB%d"),
           ("plate_smod%d", 13, "VMT_PLTHOLDER", "Plate Surround", "misc_n", [], "SMOD_PLTH%d"),
           ("vplate_smod%d", 16, "VMT_PLTVANITY", "Vanity Plate", "misc_e", ["misc_e"], "SMOD_VPLT%d")]
# carcols VMT_* -> the script mod type (GetVehicleMod / SetVehicleMod)
MOD_TYPE = {"SPOILER": 0, "BUMPER_F": 1, "BUMPER_R": 2, "SKIRT": 3, "EXHAUST": 4, "CHASSIS": 5, "GRILL": 6, "BONNET": 7,
            "WING_L": 8, "WING_R": 9, "ROOF": 10, "PLTHOLDER": 25, "PLTVANITY": 26, "INTERIOR1": 27, "INTERIOR2": 28,
            "INTERIOR3": 29, "INTERIOR4": 30, "INTERIOR5": 31, "SEATS": 32, "STEERING": 33, "KNOB": 34, "PLAQUE": 35,
            "ICE": 36, "TRUNK": 37, "ENGINEBAY1": 39, "ENGINEBAY2": 40, "ENGINEBAY3": 41, "CHASSIS2": 42,
            "CHASSIS3": 43, "CHASSIS4": 44, "CHASSIS5": 45, "DOOR_L": 46, "DOOR_R": 47, "HYDRO": 38, "LIGHTBAR": 49}
LABELS = ("-- mod kit labels (written by build.py from blender/mods.py)", "-- end mod kit labels")


def write_kit(res, mods):
    """mods.json (rig_export) -> the carcols kit's visibleMods + slotNames and the client's AddTextEntry labels."""
    # extra models that come with another mod, on their own bone: link-only parts, and slot mods a combo brings along
    linked = {x for m in mods for x in m["links"]}
    links = [m for m in mods if not m["slot"] or m["model"] in linked]
    beacons = [b for m in mods for b in m.get("beacons", [])]
    mods = [m for m in mods if m["slot"]]
    lst = lambda tag, xs: "<%s>%s\n          </%s>" % (tag, "".join("\n            <Item>%s</Item>" % x for x in xs), tag) \
        if xs else "<%s />" % tag
    for m in mods:
        m["key"] = "BFK_" + m["id"].upper()
        m["linked"], m["off"] = lst("linkedModels", m["links"]), lst("turnOffBones", m["off"])
    for model, n, slot, slot_name, bone, off, label in VANILLA:  # vanilla labels: no AddTextEntry
        mods += [{"model": model % i, "key": label % i, "slot": slot, "slot_name": slot_name, "bone": bone, "label": None,
                  "linked": lst("linkedModels", []), "off": lst("turnOffBones", off)} for i in range(1, n + 1)]
    slots = {m["slot"]: m["slot_name"] for m in mods}
    slots["VMT_WHEELS_REAR_OR_HYDRAULICS"] = "Hydraulics"  # statMods in carcols; else whip_autos says "Rear Wheels"
    skey = lambda slot: "BFK_S_" + slot[4:]  # VMT_ROOF -> BFK_S_ROOF
    p = os.path.join(res, "data", "carcols.meta")
    s = open(p, encoding="utf-8").read()
    for tag, body in (("visibleMods", "\n".join(MOD_ITEM.format(**m) for m in mods)),
                      ("linkMods", "\n".join(LINK_ITEM.format(**m) for m in links)),
                      ("slotNames", "\n".join(SLOT_ITEM.format(slot=k, key=skey(k)) for k in slots))):
        block = "<%s>\n%s\n      </%s>" % (tag, body, tag) if body else "<%s />" % tag
        s, n = re.subn(r"<%s\s*/>|<%s>.*?</%s>" % (tag, tag, tag), lambda _: block, s, count=1, flags=re.S)
        assert n == 1, tag
    open(p, "w", encoding="utf-8", newline="\n").write(s)
    p = os.path.join(res, "client.lua")
    s = open(p, encoding="utf-8").read()
    lines = ["AddTextEntry('%s', '%s')" % (m["key"], m["label"]) for m in mods if m["label"]] + \
            ["AddTextEntry('%s', '%s')" % (skey(k), v) for k, v in slots.items()]
    index = {}  # position within its slot = the mod index scripts see
    for m in mods:
        if m.get("id"):
            index[m["id"]] = (MOD_TYPE[m["slot"][4:]], sum(1 for o in mods[:mods.index(m)] if o["slot"] == m["slot"]))
    lines.append("BFK_MOD = { %s }" % ", ".join("%s = { %d, %d }" % (k, t, i) for k, (t, i) in index.items()))
    lines.append("BFK_BEACON_POS = { %s }" % ", ".join("{ %.3f, %.3f, %.3f }" % tuple(b) for b in beacons))
    block = "\n".join([LABELS[0]] + lines + [LABELS[1]])
    if LABELS[0] in s:
        s = re.sub(re.escape(LABELS[0]) + ".*?" + re.escape(LABELS[1]), lambda _: block, s, flags=re.S)
    else:
        s = s.rstrip("\n") + "\n\n" + block + "\n"
    open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("mod kit:", len(mods), "mods in", len(slots), "slots")


def run(cmd):
    print(">", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = r.stdout + r.stderr
    bad = [l for l in out.splitlines() if "Traceback" in l or "Error" in l and "Successfully" not in l]
    if r.returncode != 0 or any("Traceback" in l for l in bad):
        print(out)
        sys.exit("step failed")
    for l in out.splitlines():
        if l.startswith(("[rig]", "[engine_bay]", "[mods]", "[router]", "[geom]")) or "WARNING" in l or "exported" in l.lower():
            print("  ", l)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blender", default=DEF_BLENDER)
    ap.add_argument("--template", default=DEF_TEMPLATE, required=DEF_TEMPLATE is None)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--source", default=DEF_SOURCE, help="purchased model FBX (not in git: licensed asset)")
    a = ap.parse_args()
    res = os.path.join(ROOT, "resource", "bfkaddi")
    build = os.path.join(ROOT, "build")
    os.makedirs(build, exist_ok=True)
    model = os.path.join(build, NAME + "_model.blend")
    out = os.path.join(build, "out")
    run([a.blender, "-b", "--factory-startup", "-noaudio", "--python", os.path.join(ROOT, "blender", "import_bought.py"), "--",
         a.source, model])
    if a.preview:
        run([a.blender, "-b", model, "--python", os.path.join(ROOT, "blender", "render_preview.py"), "--",
             os.path.join(build, "preview"), "fr34", "rl34", "front", "side"])
    mods = lambda d: [f for f in glob.glob(os.path.join(d, NAME + "_*.yft")) if not f.endswith("_hi.yft")]  # mod-shop parts
    for f in mods(os.path.join(out, "*")):  # a removed mod mustn't linger
        os.remove(f)
    run([a.blender, "-b", "-noaudio", model, "--python", os.path.join(ROOT, "blender", "rig_export.py"), "--",
         a.template, out, os.path.join(build, "textures")])
    # legacy game gets the gen8 build, GTA V Enhanced the gen9 build
    for folder, gen in (("stream", "gen8"), ("stream_enhanced", "gen9")):
        dst = os.path.join(res, folder)
        os.makedirs(dst, exist_ok=True)
        for f in mods(dst):
            os.remove(f)
        # <name>_hi.yft: the full-detail model, streamed near the camera (Rockstar's split, see rig_export LOD_RATIOS)
        for f in [NAME + ".yft", NAME + "_hi.yft", NAME + ".ytd"] + [os.path.basename(m) for m in mods(os.path.join(out, gen))]:
            shutil.copy2(os.path.join(out, gen, f), os.path.join(dst, f))
    write_kit(res, json.load(open(os.path.join(out, "mods.json"))))
    print("resource ready:", res)


if __name__ == "__main__":
    main()
