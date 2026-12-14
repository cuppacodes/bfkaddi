"""Small image helper run inside Blender (numpy only, no PIL).

crop:  blender -b --python imgtool.py -- crop IN OUT x y w h
pair:  blender -b --python imgtool.py -- pair OUT A B [A2 B2 ...]   (rows of side-by-side, each scaled to 960x540)
"""
import bpy, sys, numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]


def load(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    a = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)  # bottom-up
    return a[::-1].copy()


def save(arr, path):
    h, w = arr.shape[:2]
    img = bpy.data.images.new("out", w, h, alpha=True)
    img.pixels = arr[::-1].astype(np.float32).ravel()
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()


def resize(a, w, h):
    H, W = a.shape[:2]
    ys = (np.arange(h) * H / h).astype(int)
    xs = (np.arange(w) * W / w).astype(int)
    return a[ys][:, xs]


cmd = argv[0]
if cmd == "crop":
    a = load(argv[1])
    x, y, w, h = map(int, argv[3:7])
    save(a[y:y + h, x:x + w], argv[2])
elif cmd == "pair":
    out = argv[1]
    paths = argv[2:]
    rows = []
    for i in range(0, len(paths), 2):
        L = resize(load(paths[i]), 960, 540)
        R = resize(load(paths[i + 1]), 960, 540)
        rows.append(np.concatenate([L, R], axis=1))
    save(np.concatenate(rows, axis=0), out)
