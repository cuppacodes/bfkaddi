"""The pipe router (parts/lib/pipe_router.py, git submodule parts/: cuppacodes/vehicle-parts) set up for the Kaddi's
engine bay: runs stay inside x -0.58..0.58, y 1.06..2.10, h 0.10..1.02."""
import os
import sys

import dims as D

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "parts", "lib"))
import pipe_router as PR  # noqa: E402

PR.setup(D.GROUND, (-0.58, 1.06, 0.10), (0.58, 2.10, 1.02))
tree, run_tree, route, spot = PR.tree, PR.run_tree, PR.route, PR.spot
