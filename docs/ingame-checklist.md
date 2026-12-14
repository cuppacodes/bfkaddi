# In-game checklist (dev server)

Everything below is built and installed but has only been checked in Blender renders. Spawn `bfkaddi` on the local
dev server (reconnect after a resource restart: streamed assets need a fresh join). Note what looks wrong and where.

## Body and lights
- [ ] Tyres: Rockstar's own tyre now (sidewall lettering, tread, the same textures as every vanilla car) on the BF
  steel rim. Check the tyre reads as a normal GTA tyre up close and at 15 / 40 m, the rim flange covers the tyre bead
  (no gap or black ring), and a burst tyre goes flat round the rim (not the whole wheel squashing).
- [ ] First look: every surface is textured (trim grain, seat cloth, tyres, badges, engine). Since this build the van
  takes all its textures from bfkaddi.ytd instead of a second copy inside the yft (11 MiB less graphics memory). Any
  white, black or flat-grey surface that used to be textured means that change failed: say so and it gets reverted.
- [ ] Walk round it in daylight: no holes, no see-through panels, no floating bits. The black undertray stays tucked
  under the front bumper. A tall sheet stood up off the bonnet from e59c915 to f458966; 4130494 removed it.
- [ ] Back off to 15, 40, 70 and 140 m (vanilla's switch distances): the van should simplify smoothly at each step,
  with no caved-in box sides, spikes, see-through panels, or vanishing before other traffic does. From 70 m the
  body is one simple hull (as Rockstar's own vans): windows read as dark panels there, the lamps are flat quads that
  still light up, and an open door shows closed. From 40 m the small lamps are flat quads too.
- [ ] Lamps up close: the lens shapes were thinned (27k triangles); the colour bands, rounded corners and the twin
  headlamp bowls should look exactly as before.
- [ ] Faces nobody can see were deleted (4941073, 28k triangles): open every door and the bonnet and look into the
  cab, load area, jambs and bay from close up. A hole or see-through gap anywhere = say where.
- [ ] Rear wiper on the wide rear door, parked on the glass's bottom seal; from the load area no chrome lamp backs
  show behind the D-pillars.
- [ ] Number plates show text front and rear. Plate lamps light with the tail lamps.
- [ ] Night: headlamps, tails, brake, reverse and indicators all light on the right lamps. The cab and cargo lamps light.
- [ ] Wheels: centres visible (not see-through), white steel wheels with caps.
- [ ] From standing height in front: the ledge under the grille is black all along (a pink wedge under the badge
  was fixed in 68d9971).
- [ ] Glass: window tint from the mod shop works; windows break; the windscreen stays clear.
- [ ] Rear lamps: each colour band is split from the next by one clean black bar (66e20ff), no dashes or steps
  round the corner.
- [ ] Wheel wells: underseal black above the front tyres, no black line round the rear arches (c6d6185, ca6445a).

## Cab (first person)
- [ ] Gauges move (speedo, revs) and glow at night.
- [ ] Steering wheel turns without wobbling.
- [ ] Seat and door-card cloth is mid grey with flecks (it takes the interior trim colour, not white). If it shows
  near-white with loud red/blue specks, the tint is not applying: say so.
- [ ] Radio shows an amber "106.4" on a dark window; pedals have ribbed rubber pads; the radio fascia, gear lever and
  handbrake read as smooth gloss black, the dash as fine-grained plastic. Headliner: fine pin-hole vinyl. Floor mats:
  fine ribs.

## Engine bay (open the bonnet)
- [ ] The bay looks complete: PD130 under its cover, hoses, intercooler, battery, latch and prop rod. The road must
  not show through.
- [ ] Felt pad and stiffener rib on the bonnet's underside.

## Mod shop (whip_autos customs)
- [ ] Every slot lists its parts with proper names (no raw labels).
- [ ] Engine bay: Engine Cover (delete + catch can / body colour / red wrinkle), Air Filter (red / blue cone, heat
  shield), Coolant Hoses (red / blue / yellow), Intercooler (uprated side-mount / front-mount + alloy pipes), Strut
  Brace. Fitting one must hide the stock part it replaces (cover, air box, hoses, side-mount).
- [ ] Exhausts: with each exhaust mod the stock tail pipe goes, and the left rear lashing ring in the load area
  stays (454ad6f). The upswept stack and the side exit run under the side steps / sliders / skirts (a82ac5c).
- [ ] Exterior: lip, nudge bar, bull bar, grilles, wide body (arches and bumpers together), snorkel, roof rack / bars / box / ladder, side steps, sliders, spare wheel on the rear door, exhausts.
- [ ] Front plate with the Unpainted Utility Bumper and with the Wide Body: it shows once (no flicker, no second
  plate inside the bumper), with and without a vanity plate. Those mods hide the stock bumper; its plate bone
  (misc_e) should go with it.
- [ ] Extras: partition on/off, cones, tools, sack truck. NPC-spawned Kaddis show a random mix.
- [ ] Hydraulics (lowrider) work.

## Feel and sound
- [ ] Handling: retuned for the PD130 in d16c80a (130 PS, ~10 s to 100, ~175-180 km/h). Say if it should go back
  to the slow 64 PS SDI feel.
- [ ] Engine sound plays (1.9 TDI).
- [ ] Extra 5 (amber beacons): the horn key starts them flashing and turning, with no siren sound; with extra 5 off,
  no light.
- [ ] Spot lamps (nudge bar, sport bumper fogs, roof bar) light up (GTA extra lights).
- [ ] Exhaust smoke is thick and black under load.
