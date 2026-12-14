<img src="assets/icon.svg" width="64" height="64" alt="">

# bfkaddi

Created in [T3 Code](https://t3.codes).

BF Kaddi, a lore-friendly 9K panel van for FiveM. The engine is its own model, the PD130 in the public
submodule `parts/` (`cuppacodes/parts-library`: the PD130 engine, BF steel wheel, Rockstar tyre fitter): clone with `--recursive` or run `git submodule update --init`, then
`python build.py --template <any add-on car .yft>` (or set `BF_TEMPLATE`). Building needs the
purchased source model in `source/`, which is not in the repo. The build also reads Rockstar's speedo wheel dumps (`source/gta/speedo.yft.xml`,
`speedo_hi.yft.xml`: not in git, see `parts/wheels/README.md`) for the tyre.

The resource is only the vehicle: no gameplay scripts (`vehicle_names.lua` just sets the text labels). Livery
artists: the body's livery UV layout is in `resource/bfkaddi/livery/` (template PNG + README), made by the build.

## License

The code and our own content in this repo (build scripts, Blender scripts, tools, textures and the engine sound
built from a CC0 recording) are licensed under the GNU General Public License v3.0: see [LICENSE](LICENSE).
That licence can't cover what isn't ours: the built model in `resource/bfkaddi/stream*` is derived from a purchased
3D model, and the tyre geometry and the vanilla sounds and textures it refers to are Rockstar's. Those keep their own
terms.
