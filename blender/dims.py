"""Measured dimensions of the purchased Caddy Mk2 model after import_bought.py normalises it
(+Y forward, +X right, tyre contact at z = GROUND).  rig_export.py places bones and collisions from these."""
GROUND = -0.55


def Z(h):
    return GROUND + h


WHEEL_R = 0.315
WHEEL_W = 0.19
BEAD_R = 0.206           # tyre bead (inner edge of the fitted Rockstar tyre), tucked under the rim flanges (r 0.214-0.220)
WHEEL_Z = Z(WHEEL_R)
TRACK_HALF = 0.76
FRONT_AXLE = 1.365
REAR_AXLE = -1.345

NOSE_Y = 2.19
TAIL_Y = -2.15           # rear door skin
DOOR_F = 0.89            # front door hinge line
DOOR_R = -0.24           # front door shut line
BONNET_R = 0.96          # bonnet hinge line
BONNET_HINGE_H = 1.05
DOOR_HINGE_X = 0.85
REAR_DOOR_W = 0.69       # barn door hinge x
REAR_SPLIT_X = 0.14      # 60/40 split: the wide door is on the driver (-x) side
ROOF = 1.45              # cab headliner height
BELT = 1.0
SEAT_DY = 0.22
SEAT_X = 0.38

HANDLE_F = (0.87, 0.08, Z(0.85))
HANDLE_R_Z = Z(0.94)
EXHAUST = (-0.56, -2.21, Z(0.30))
DASHGLOW = (-0.38, 0.80, Z(1.02))


# true scale, applied by rig_export to the finished rig (everything above is the bought model's own size).
# Real 9K: 4207 x 1695 x 1836 mm, wheelbase 2600, track 1436/1452 (ADAC, auto-data, automoli); the model is
# 4427 x 1756 x 1920, wheelbase 2710, track 1520 -> ratios 0.950 / 0.965 / 0.956 / 0.959 / 0.950, mean 0.956.
TRUE_SCALE = 0.956
# GTA's compacts are modelled at real size (wheelbase: Futo 2.389 vs AE86 2.400, Dilettante 2.675 vs Prius 2.700,
# Panto 1.800 vs ForTwo 1.812), but the Kaddi read small next to them in game (user, 2026-12-14), so the export
# scales everything a further 5% (back to about the bought model's own size). The engine keeps its TRUE_SCALE fit.
# Still small (user, 2026-12-14): GTA's vans measured from vanilla yfts have wheelbase Minivan 2.97, Speedo 3.28,
# Rumpo 3.54 (tracks 1.70 / 1.73 / 1.84); the Kaddi was 2.72. 1.15 puts it at the Minivan's wheelbase (2.98, track 1.67).
# vehicles.meta wheelScale = WHEEL_R * EXPORT_SCALE * TYRE_SCALE = 0.335: keep it in step when this changes.
GTA_UPSCALE = 1.15
EXPORT_SCALE = TRUE_SCALE * GTA_UPSCALE
# 175/65 R14 is 0.2916 m radius, 175 wide; 0.315 * 0.956 = 0.301 m, so the tyres shrink a further 0.968
TYRE_SCALE = 0.968


def top_h(y):
    return BONNET_HINGE_H
