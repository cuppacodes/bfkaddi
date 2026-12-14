#!/bin/bash
# post-build check: bones/models/LOD tris, vehicle_windows in gen8 + gen9, unknown stray geometry, metas parse, yft sizes,
# memory + texture names the yft needs from the ytd
cd "$(dirname "$0")/.."
B="${BLENDER:-/c/Program Files/Blender Foundation/Blender 5.2/blender.exe}"; W=$(cygpath -m "$PWD")
"$B" -b -noaudio --python parts/tools/yft_stats.py -- $W/build/out/gen9/bfkaddi.yft 2>&1 | grep "^V "
"$B" -b -noaudio --python parts/tools/vehicle_windows.py -- $W/build/out/gen9/bfkaddi.yft $W/build/out/gen8/bfkaddi.yft 2>&1 | grep -o "vehicle_windows: [0-9]" | tr '\n' ' '; echo
echo "strays (unknown):"; "$B" -b build/bfkaddi_rigged.blend -noaudio --python tools/strays.py 2>&1 | grep -E "^\S+ [0-9]+ \[" | grep -vE "^(door_(d|p)side_(f |r.col)|mod_)"
python -c "
import glob,xml.etree.ElementTree as E
[E.parse(f) for f in glob.glob('resource/bfkaddi/data/*.meta')];print('metas ok')"
ls -la build/out/gen9/bfkaddi.yft build/out/gen9/bfkaddi_hi.yft build/out/gen8/bfkaddi.yft build/out/gen8/bfkaddi_hi.yft | awk '{print $5, $9}'
for g in gen8 gen9; do echo "$g:"; python tools/rscsize.py build/out/$g | grep -E "^bfkaddi(_hi)?\.(yft|ytd) |not in"; done
echo "VERIFY DONE"
