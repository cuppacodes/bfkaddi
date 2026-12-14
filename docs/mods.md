# BF Kaddi: accessories, mods and body kits (candidate list)

This is a list to pick from. Liveries are parked.

**Built so far** (`blender/mods.py` CATALOGUE is the source of truth; build.py writes the kit from it):

| Shop slot | Options | VMT slot |
|---|---|---|
| Front Bumper | Cup Lip; Unpainted Utility Bumper; Sport Bumper + Fogs; Wide Body Bumper; Wide Body Bumper + Splitter | BUMPER_F (hides `bumper_f`) |
| Nudge Bar | Chrome Nudge Bar; Nudge Bar + Spot Lamps; Steel Bull Bar + Winch | CHASSIS2 |
| Grille | Badgeless Grille; Mesh Sport Grille | GRILL (hides `misc_b`) |
| Headlamps | Headlamp Eyebrows | WING_L |
| Bonnet | Vinyl Bonnet Bra; Smoothed Bonnet | BONNET (the smoothed one hides `bonnet`) |
| Intercooler | Uprated Side-Mount + Silicone; Front-Mount + Alloy Pipework | CHASSIS3 (hides `misc_g`, the stock side-mount + pipes) |
| Windows | Smoked Wind Deflectors; Rear Window Guards; Deflectors + Window Guards | DOOR_L (linkMods `bfkaddi_deflect_r`, `bfkaddi_guards`, `bfkaddi_guards_r`) |
| Rear Bumper | Unpainted Utility Bumper; Smoothed Roll Pan; Steel Bumper + Spare Wheel; Wide Body Rear Bumper | BUMPER_R (hides `bumper_r`; linkMods `bfkaddi_spare`) |
| Tow Bar | Swan-Neck Tow Bar; Tow Bar + Step | CHASSIS4 |
| Side Skirts | Sport Side Skirts; Tubular Side Steps; Steel Rock Sliders; Wide Body Skirts | SKIRT |
| Arch Flares | Bolt-On Arch Flares; Bat-Rolled Arches (DIY); Wide Body Arches | WING_R (the wide-body kit is split GTA-style: arches here, its bumpers and sills in their own slots) |
| Body Protection | Box Rubbing Strips; Rubber Mud Flaps; Strips + Mud Flaps | INTERIOR2 (linkMods `bfkaddi_mudflaps`) |
| Box Windows | Glazed Box Sides | INTERIOR3 (hides `misc_h`, the box panels in the window openings) |
| Exhaust | Big-Bore Tip; Twin Tips; Upswept Stack; Side Exit | EXHAUST (hides `misc_a`) |
| Engine Cover | Cover Delete + Catch Can; Body-Colour Cover; Red Wrinkle Cover; Cover Delete + Billet Inlet | ENGINEBAY1 (hides `misc_c`, the PD130 cover; the billet inlet also hides `misc_o`, the cast inlet manifold, flap / EGR housing and EGR pipe) |
| Air Filter | Red Cone Filter; Blue Cone Filter; Cone + Heat Shield; Hybrid Turbo + Red Cone | ENGINEBAY2 (hides `misc_d`, the air box + duct; the hybrid also hides `misc_p`, the cast compressor cover) |
| Brake Kit | Big Brake Kit | HYDRO (hides `hub_lf` / `hub_rf`, the stock calipers; linkMods `bfkaddi_bigbrake_r`) |
| Wheel Trims | Full Plastic Wheel Trims | LIGHTBAR (on `wheel_lf`; linkMods `bfkaddi_wtrims_rf` / `_lr` / `_rr`) |
| Strut Brace | Alloy Strut Brace; Red Strut Brace | ENGINEBAY3 |
| Coolant Hoses | Red / Blue / Yellow Silicone Hoses | INTERIOR5 (hides `misc_f`, the stock coolant hoses) |
| Gauges | Boost + EGT Pillar Pod | INTERIOR4 |
| Load Area | Ply Lining; Steel Racking | TRUNK |
| Audio | Twin Sub Box + Amp | ICE |
| Roll Cage | Half Cage | CHASSIS |
| Seats | Bucket Seats | SEATS (hides `misc_l`, the stock seats; the buckets bolt to the stock rails) |
| Spoiler | Roof Lip Spoiler | SPOILER |
| Roof Rack | Roof Bars; Platform Roof Rack; Roof Box; Ladder Rack; Expedition Rack | ROOF |
| Roof Lights | Amber Beacons; Spot-Lamp Bar; Spot-Lamp Bar + Beacons | CHASSIS5 (linkMods `bfkaddi_beacons`) |
| Sunroof & Vent | Pop-Up Sunroof; Mushroom Vent; Sunroof + Mushroom Vent | DOOR_R (the sunroof hides `misc_i`, the cab roof in its opening; linkMods `bfkaddi_vent`) |
| Lift Kit | 40 mm Lift Kit; 70 mm Lift Kit | PLAQUE |
| Snorkel | Raised Air Intake | INTERIOR1 |
| Steering Wheel | GTA's 16 generic Benny's wheels (`chistwheel_smod1-16`) | STEERING (hides `steeringwheel`) |
| Gear Knob | GTA's 15 generic Benny's knobs (`knob_smod1-15`, on `misc_m` at the lever) | KNOB (hides the stock knob on `misc_m`) |
| Plate Surround | GTA's 13 generic plate surrounds (`plate_smod1-13`, on `misc_n` at the rear plate) | PLTHOLDER |
| Vanity Plate | Front Plate Delete; GTA's 16 generic vanity plates (`vplate_smod1-16`, on `misc_e` = the front plate) | PLTVANITY (hides `misc_e`; the delete also hides `misc_k`, the plate holder, and plugs its screw holes) |

Script-backed parts (the car's own `client.lua`; GTA mods can't move wheels or suspension): the **Wide Body Arches** push
the wheels 5 cm out, the **Lift Kit** raises the drawn ride height 40 / 70 mm. Both stand down for a van whose whip_autos
stance sets a track / height. **Amber Beacons** turn with `/kaddibeacons` (default key J) from the driver's seat:
GTA's own flashing beacons are base-car sirens, which take the horn key, so the script draws two rotating amber lights
at the domes for everyone near (state bag `bfkBeacons`). **Hydraulics**: the Benny's lowrider setup, `FLAG_HAS_LOWRIDER_HYDRAULICS` + four
`VMT_WHEELS_REAR_OR_HYDRAULICS` statMods, as on peyote3.

The roof is three slots (rack, lights, sunroof / vent) so a rack, lights and a sunroof go on together. GTA allows one
mod per slot, so a slot holding two kinds of part also offers both together: a copy of one part's model that brings
the other's models along as linkMods.

The spot lamps (nudge bar, sport bumper fogs, roof bar) are lit the vanilla way (futo2_foglights, youga3_lightbar): the
reflector on `vehicle_lightsemissive` with extra-light IDs 14-17 in its vertex alpha and the mod's own `extralight_N`
bones at the lamps. GTA switches extra lights itself (they are not the headlamps), so when they come on is GTA's call.

GTA already ships generic mod-shop parts (Benny's "supermod" sets) that any kit can list by name, with their own
textures. The kit uses them wherever they fit instead of custom models; the bones they need (`steeringwheel` on the
real column axis, `misc_m`, `misc_n`, `misc_e`) are placed in the Kaddi's rig. Not used: Benny's plaques
(`chiplak_smod`, 47 cm wide: no parcel shelf, and wider than the 35 cm rear door windows) and bobbleheads (head top
would hit the windscreen, which meets the dash at 1.21 m).

The engine-bay parts follow reference photos of tuned PD130 bays and Darkside Developments' PD parts. Their
pipes are routed by `blender/router.py` round everything in the bay, as are the stock hoses and boost pipes, so a
silicone kit sits exactly on the stock runs. `[mods] CLASH` lines in the build log list where a mod touches the van
(pipe ends on their stubs are expected).

Everything here is period-correct for a 1995–2004 compact panel van unless marked. All parts are unbranded: no VW,
Thule, Hella, BBS or similar.

**Key**

- **Slot** is the GTA mod-shop slot (`VMT_*`).
- **Effort:** S is a few hours, M is a day, L is several days.
- ★ marks my suggested first batch.

## Front

| Mod | Slot | Effort | Notes |
|---|---|---|---|
| ★ Front lip / cup splitter | BUMPER_F | S | Thin black lip under the stock bumper. The classic first mod. |
| ★ Tubular nudge bar, black or chrome | BUMPER_F | M | The 90s van accessory. It can carry the spot lamps below. |
| Sport bumper with round fog lamps | BUMPER_F | M | Hot-hatch style bumper conversion. Built: the fogs are unlit, like the nudge-bar spots (no emissive on mod parts yet). |
| Utility bumper, unpainted textured black | BUMPER_F + BUMPER_R | S | Base-spec look, the opposite of colour-coded. A material swap on a copy of the stock bumper. |
| ★ Badgeless / smoothed grille | GRILL | S | Debadged slat grille. |
| Mesh or honeycomb sport grille | GRILL | S | |
| ★ Front-mount intercooler behind the lower intake | GRILL | S | Visible through the bumper. Pairs with the PD130 swap. |
| Bonnet bra (vinyl nose cover) | BONNET | S | Very 90s. |
| Smoothed bonnet (no washer jets) | BONNET | S | |
| Headlamp eyebrows / "bad-boy" lids | WING_L (as kit part) | S | Small paintable lids over the headlamps. |
| Pair of round spot lamps | BUMPER_F variant | S | Unbranded driving lamps, emissive with the main beam. |

## Sides

| Mod | Slot | Effort | Notes |
|---|---|---|---|
| ★ Cab-door wind deflectors | ROOF (as kit part) | S | Smoked strips over the cab door windows. |
| Side skirts (sport) | SKIRT | S | |
| Tubular side steps | SKIRT | M | |
| Arch flares / overfenders | WING_L / WING_R | M | Bolt-on look, paintable. Pairs with wide wheels. |
| Side rubbing strips | SKIRT | S | Black protective mouldings along the box. |
| Glazed box sides ("window van" conversion) | INTERIOR3 | M | Built: two fixed windows per side in the box's pressed panels, rubber gaskets, the front one following the B-pillar's slant. The base car rebuilds the four pressings (`blender/pressings.py`: rounded corners, a pressed-steel section) with an edge loop round each opening; the panel inside it (face attribute `box_window`, outside and inside copy) goes on `misc_h`, which the mod hides. The roof bows stay clear of the openings (full-height bow on the strip between the pressings, roof-only ones elsewhere). The glass uses the car's glass shader and takes the window tint like the other side glass, but it isn't a vehicle window (GTA's window list is fixed), so it can't shatter. |

## Rear

| Mod | Slot | Effort | Notes |
|---|---|---|---|
| ★ Step bumper + tow bar (swan-neck ball) | BUMPER_R | M | Tradesman staple. |
| Smoothed roll pan | BUMPER_R | L | Built: a body-colour panel tucked under the barn doors, rolling under to h 0.30, stepping up to the lamps outboard of the doors and wrapping round to the arches (ends cut round them like the stock bumper's); a notch clears the tailpipe. The plate already lives on the door, so nothing moves. |
| Roof spoiler over the barn doors | SPOILER | S | |
| Rear-door window guards (mesh grilles) | TRUNK | S | Security look. |
| ★ Mud flaps, front + rear pairs | SKIRT variant / extra | S | Plain black rubber. |

## Exhaust

| Mod | Slot | Effort | Notes |
|---|---|---|---|
| ★ Big-bore straight tip | EXHAUST | S | |
| ★ Side-exit before the rear wheel | EXHAUST | S | Van-style. The `exhaust` bone moves with it so the smoke follows. |
| Twin tips | EXHAUST | S | |
| Upswept stack behind the cab ("dirty diesel" joke) | EXHAUST | S | Not period-correct; for fun. |

## Roof

| Mod | Slot | Effort | Notes |
|---|---|---|---|
| ★ Roof bars (2 cross bars) | ROOF | S | |
| ★ Roof rack (platform) | ROOF | M | |
| ★ Ladder rack + ladder | ROOF | M | The tradesman look. |
| Roof box | ROOF | S | |
| Amber beacon(s) | CHASSIS5 | M | Built: script-drawn rotating light (`/kaddibeacons`). |
| Mushroom roof vent on the box | ROOF | S | |
| Spot-lamp bar on the cab roof | CHASSIS5 | S | Built: extra lights 3 / 4. |
| Pop-up sunroof in the cab | ROOF | M | Built: a 66 x 38 cm opening behind the sun visors. The base car cuts edge loops round it through the roof skin, its inside copy, the headliner and the dome lamp; the faces inside (face attribute `sunroof`) go on `misc_i`, which the mod hides. The mod has smoked glass hinged at the front and propped up 5 cm on a centre latch, a black lip on the roof, a well and flange in headliner cloth (so the cab sees the sky), and the dome lamp moved to just in front of the opening, between the visors. The glass is the smoked mod glass, not a vehicle window: it doesn't shatter or take the tint. |

## Cargo and interior

| Mod | Slot | Effort | Notes |
|---|---|---|---|
| Partition variants | extra_1 | — | Nothing more to build: the stock partition is the mesh one (frame round two welded-mesh panels, as most 9K / Inca vans), and it's `extra_1`, so a shop that sells extras removes it. |
| ★ Ply-lined floor and walls | TRUNK | S | Tradesman fit-out. |
| Racking / shelving on one side | TRUNK | M | |
| Sub box / ICE install in the cargo area | ICE | S | |
| Bucket seats | SEATS | M | Built: fixed-back sports buckets (bolstered cushion and back, headrest on a narrow neck, cloth centres, rubber-lined harness slots) on the stock rails. The stock seats sit on `misc_l`, which the mod turns off (vanilla youga3: stock seats on a misc bone, seat mods on chassis). |
| Steering wheels: deep-dish 3-spoke, wood rim | STEERING | S | |
| Gear knobs | KNOB | S | |
| ★ A-pillar gauge pod (boost + EGT) | DIAL/ORNAMENT | S | Goes with the PD130 swap. |
| Half roll cage / harness bar | CHASSIS | M | |

## Engine and running gear

| Mod | Slot | Effort | Notes |
|---|---|---|---|
| ★ Engine tiers as swaps | ENGINE (exists) | — | Nothing to build: the kit's four `VMT_ENGINE` statMods (25/50/75/100, as vanilla) are the tiers. Vanilla gives statMods no per-car label (their `identifier` only names horn sounds), so the shop names the levels; one engine sound (the PD130 pack) serves every tier. |
| Billet inlet manifold / EGR delete | ENGINEBAY1 | S | Built: Cover Delete + Billet Inlet, the catch-can cover delete plus a machined plenum (lid, milled ribs, cap screws) and inlet with red anodised rings where the cast manifold and flap housing were; EGR pipe gone, its port on the exhaust manifold blanked. The stock pieces are on `misc_o`. |
| Hybrid turbo | ENGINEBAY2 | M | Built: Hybrid Turbo + Red Cone (Air Filter slot: the induction side), the red cone kit plus a bigger machined compressor cover with a red anodised band on the stock core (inlet neck as stock, so the hoses fit); the cast cover is on `misc_p`. The turbo sits behind the engine above the undertray: the cover is hidden from every normal view. |
| Turbo | TURBO | — | Nothing to build: GTA's turbo is a toggle mod (type 18) every car has, no kit entry. |
| Lowered stance | SUSPENSION (exists) | — | Already 4 levels. |
| Big brake look | HYDRO ("Brake Kit") | S | Built: Big Brake Kit, a red four-pot caliper over a bigger plain disc ring on `hub_lf` / `hub_rf` (linkMod for the right), turning off the stock calipers on those bones; seen through the steel wheel's vents. `VMT_BRAKES` is statMods only, and HYDRO (38, vanilla's visual hydraulics dressing) was the free visual slot. |

## Wheels and plates

| Mod | Slot | Effort | Notes |
|---|---|---|---|
| BF steelies with full plastic hub caps | LIGHTBAR ("Wheel Trims") | S | Built: Full Plastic Wheel Trims, a silver trim with ten vent slots and a black centre cap over the BF steel wheel, one per wheel bone (`wheel_lf` + linkMods for the other three) so it turns with the wheel. Drawn with the rim's vehicle_tire material (other shaders on wheel bones didn't draw). Not a custom GTA wheel: those join the global wheel lists, so every car's menu would get them. Limits: a fitted GTA rim keeps the trim floating in front of it; whether wheel-bone mods spin in game is still to check. |
| Custom period alloys | WHEELS (custom) | M | Skipped (user, 2026-12-13): a custom GTA wheel joins the global wheel lists, so every car's menu would get it. GTA's own wheel menu already works. |
| Front plate delete / plate holder styles | PLTVANITY | S | Built: Front Plate Delete (the plate's holder moved to its own bone `misc_k`, so the vanity plates keep it). It works on the stock bumper: a replacement front bumper (utility, sport, wide) hides `bumper_f` and with it every child bone, so it carries its own plate and holder, which the delete can't reach. Holder styles: GTA's generic plate surrounds already cover them. |

## Spawn variety (extras, not mod shop)

Built: vehicle extras in the load area, so NPC-spawned vans carry a random mix: `extra_2` road cones, `extra_3`
toolbox + tool bag + spirit level, `extra_4` a sack truck against the partition (`blender/mods.py` cargo_extras).
The partition (`extra_1`) stays on at spawn: `FLAG_EXTRAS_REQUIRE` + `<requiredExtras>EXTRA_1</requiredExtras>`, as
vanilla does, in place of `FLAG_EXTRAS_ALL`. All four can be toggled in a shop that sells extras.
