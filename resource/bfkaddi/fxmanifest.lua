fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'bfkaddi'
description 'BF Kaddi - lore-friendly late-90s compact panel van (original models)'
version '1.0.0'

files {
    'data/vehicles.meta',
    'data/carvariations.meta',
    'data/carcols.meta',
    'data/handling.meta',
    'audioconfig/bfkaddi_game.dat151.rel',
    'audioconfig/bfkaddi_sounds.dat54.rel',
    'sfx/dlc_bfkaddi/bfkaddi.awc',
}

data_file 'HANDLING_FILE' 'data/handling.meta'
data_file 'VEHICLE_METADATA_FILE' 'data/vehicles.meta'
data_file 'CARCOLS_FILE' 'data/carcols.meta'
data_file 'VEHICLE_VARIATION_FILE' 'data/carvariations.meta'
-- custom 1.9 TDI granular engine (audio/make_engine.py)
data_file 'AUDIO_GAMEDATA' 'audioconfig/bfkaddi_game.dat'
data_file 'AUDIO_SOUNDDATA' 'audioconfig/bfkaddi_sounds.dat'
data_file 'AUDIO_WAVEPACK' 'sfx/dlc_bfkaddi'

client_script 'vehicle_names.lua'  -- text labels only
