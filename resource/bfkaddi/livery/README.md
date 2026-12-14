# BF Kaddi livery template

`bfkaddi_livery_template.png` is the body's livery layout. The build makes it from the model itself, so it always
matches the shipped van. Paint your livery on a layer over it and leave it transparent wherever the body colour should
show. The game does not load this folder.

The body paint is GTA's `vehicle_paint4` shader. Its livery texture (`DiffuseSampler2`) reads the model's second UV
channel (UV1), laid out like this, with the van upright in each side band:

| Band (top to bottom of the image) | What | Orientation |
|---|---|---|
| top 35% (blue) | driver's side (left) | front of the van at the left edge |
| middle 35% (red) | passenger's side (right) | front of the van at the right edge |
| bottom 30%, left quarter (green) | rear (barn doors, rear bumper) | as seen from behind |
| bottom 30%, second quarter (yellow) | front (bonnet face, grille surround, bumper) | as seen from the front |
| bottom 30%, right half (purple) | roof and bonnet top | rear at the left, nose at the right, driver's side along the bottom |

Dark lines are panel edges and openings (doors, windows, lamps, handles). The faint lines split the bands. Any square
size works; the template is 2048 x 2048.

The van doesn't load liveries yet: its livery slot points at GTA's blank texture.
