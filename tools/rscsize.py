"""Memory and texture-reference check for built RSC7 assets.

python tools/rscsize.py [build/out/gen8]   -> virtual/physical MiB of every .yft/.ytd there, and any kaddi_ texture
name the main yft references that bfkaddi.ytd lacks (that surface would render untextured in game).
"""
import glob, os, re, struct, sys, zlib


def mem(flags):  # CodeWalker RpfResourceFileEntry.GetSizeFromFlags
    s = (((flags >> 27) & 1) << 0) + (((flags >> 26) & 1) << 1) + (((flags >> 25) & 1) << 2) + (((flags >> 24) & 1) << 3) \
        + (((flags >> 17) & 0x7F) << 4) + (((flags >> 11) & 0x3F) << 5) + (((flags >> 7) & 0xF) << 6) \
        + (((flags >> 5) & 3) << 7) + (((flags >> 4) & 1) << 8)
    return (0x200 << (flags & 0xF)) * s


def load(path):
    b = open(path, "rb").read()
    magic, _ver, sysf, gfxf = struct.unpack("<4sIII", b[:16])
    assert magic == b"RSC7", path
    return zlib.decompress(b[16:], -15), mem(sysf), mem(gfxf)


d = sys.argv[1] if len(sys.argv) > 1 else "build/out/gen8"
names = {}
for p in sorted(glob.glob(os.path.join(d, "*.yft")) + glob.glob(os.path.join(d, "*.ytd"))):
    data, v, g = load(p)
    names[os.path.basename(p)] = set(re.findall(rb"kaddi_[a-z0-9_]+", data))
    print("%-32s virtual %5.1f MiB  physical %5.1f MiB" % (os.path.basename(p), v / 2**20, g / 2**20))
missing = names.get("bfkaddi.yft", set()) - names.get("bfkaddi.ytd", set()) - {b"kaddi_dials"}
print("referenced by bfkaddi.yft but not in bfkaddi.ytd:", sorted(n.decode() for n in missing) or "none")
sys.exit(1 if missing else 0)
