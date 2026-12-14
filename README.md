<img src="assets/icon.svg" width="64" height="64" alt="">

# bfkaddi

Created in [T3 Code](https://t3.codes).

BF Kaddi, a lore-friendly 9K panel van for FiveM. The engine is its own model, the PD130 in the private
submodule `parts/` (`cuppacodes/vehicle-parts`: the PD130 engine, BF steel wheel, Rockstar tyre fitter): clone with `--recursive` or run `git submodule update --init`, then
`python build.py`. The build also reads Rockstar's speedo wheel dumps (`source/gta/speedo.yft.xml`,
`speedo_hi.yft.xml`: not in git, see `parts/wheels/README.md`) for the tyre.
