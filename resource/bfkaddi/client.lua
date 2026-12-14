-- Display name for the vehicle (vehicles.meta gameName). "BF" make label already exists in the base game.
AddTextEntry('BFKADDI', 'Kaddi')

-- Dev aid: /kaddisound <audio name> plays another engine sound on the Kaddi you're driving (only you hear it), to
-- compare the custom 1.9 TDI ('bfkaddi', audio/make_engine.py) with vanilla ones, e.g. rumpo, boxville, blista.
-- No argument goes back to bfkaddi (the meta value).
RegisterCommand('kaddisound', function(_, args)
    local veh = GetVehiclePedIsIn(PlayerPedId(), false)
    if veh == 0 or GetEntityModel(veh) ~= `bfkaddi` then return end
    ForceVehicleEngineAudio(veh, args[1] or 'bfkaddi')
end, false)

-- Wide body arches (BFK_MOD.widebody): GTA mods can't move the wheels, so push them out to fill the arches on every Kaddi
-- with the kit fitted (visual only, like stance scripts). The game resets wheel offsets every frame.
-- Lift kit (BFK_MOD.liftkit, liftkit2): GTA mods can't move the suspension either, so raise the drawn ride height
-- (negative raises), as whip_autos' stance height does; GTA puts it back at every transmission rebuild.
-- A van with a whip_autos stance track / height is left to whip_autos for that part (both writing would fight).
local WIDE_PUSH = 0.05
local wide, lifted, stockX = {}, {}, nil  -- lifted[veh] = { base = own ride height, target = raised }

local function stance(veh)
    if GetResourceState('whip_core') ~= 'started' then return nil end
    local ok, st = pcall(function() return exports.whip_core:GetVehicleData({ entity = veh }, 'stance') end)
    return ok and type(st) == 'table' and st or nil
end
local function has(st, k) return st ~= nil and (tonumber(st[k]) or 0) ~= 0 end

CreateThread(function()
    local liftOf = { [BFK_MOD.liftkit[2]] = 0.04, [BFK_MOD.liftkit2[2]] = 0.07 }
    while true do
        local w, l = {}, {}
        for _, veh in ipairs(GetGamePool('CVehicle')) do
            if GetEntityModel(veh) == `bfkaddi` then
                if not stockX then  -- first Kaddi seen, before any push
                    stockX = {}
                    for i = 0, 3 do stockX[i] = GetVehicleWheelXOffset(veh, i) end
                end
                local st = stance(veh)
                if GetVehicleMod(veh, BFK_MOD.widebody[1]) == BFK_MOD.widebody[2] and not (has(st, 'trackF') or has(st, 'trackR')) then
                    w[#w + 1] = veh
                end
                local lift = liftOf[GetVehicleMod(veh, BFK_MOD.liftkit[1])]
                if lift and not has(st, 'height') then
                    -- shortcut: base is caught once; a suspension mod changed while lifted shows after a refit
                    local base = lifted[veh] and lifted[veh].base or GetVehicleSuspensionHeight(veh)
                    l[veh] = { base = base, target = base - lift }
                end
            end
        end
        for veh, v in pairs(lifted) do  -- kit taken off (or whip_autos took over): its own height back
            if not l[veh] and DoesEntityExist(veh) then SetVehicleSuspensionHeight(veh, v.base) end
        end
        wide, lifted = w, l
        Wait(1000)
    end
end)
CreateThread(function()
    while true do
        if #wide == 0 and next(lifted) == nil then
            Wait(500)
        else
            for _, veh in ipairs(wide) do
                if DoesEntityExist(veh) then
                    for i = 0, 3 do
                        SetVehicleWheelXOffset(veh, i, stockX[i] + (stockX[i] < 0 and -WIDE_PUSH or WIDE_PUSH))
                    end
                end
            end
            for veh, v in pairs(lifted) do
                if DoesEntityExist(veh) and math.abs(GetVehicleSuspensionHeight(veh) - v.target) > 0.001 then
                    SetVehicleSuspensionHeight(veh, v.target)
                end
            end
            Wait(0)
        end
    end
end)

-- mod kit labels (written by build.py from blender/mods.py)
AddTextEntry('BFK_LIP', 'Cup Lip')
AddTextEntry('BFK_UTILBF', 'Unpainted Utility Bumper')
AddTextEntry('BFK_SPORTBF', 'Sport Bumper + Fogs')
AddTextEntry('BFK_NUDGEBAR', 'Chrome Nudge Bar')
AddTextEntry('BFK_NUDGESPOTS', 'Nudge Bar + Spot Lamps')
AddTextEntry('BFK_GRILLE', 'Badgeless Grille')
AddTextEntry('BFK_EYEBROWS', 'Headlamp Eyebrows')
AddTextEntry('BFK_BRA', 'Vinyl Bonnet Bra')
AddTextEntry('BFK_SMOOTHBONNET', 'Smoothed Bonnet')
AddTextEntry('BFK_MESHGRILLE', 'Mesh Sport Grille')
AddTextEntry('BFK_SMIC', 'Uprated Side-Mount + Silicone')
AddTextEntry('BFK_FMIC', 'Front-Mount + Alloy Pipework')
AddTextEntry('BFK_DEFLECT', 'Smoked Wind Deflectors')
AddTextEntry('BFK_UTILBR', 'Unpainted Utility Bumper')
AddTextEntry('BFK_ROLLPAN', 'Smoothed Roll Pan')
AddTextEntry('BFK_TOWBAR', 'Swan-Neck Tow Bar')
AddTextEntry('BFK_STEPTOW', 'Tow Bar + Step')
AddTextEntry('BFK_SKIRTS', 'Sport Side Skirts')
AddTextEntry('BFK_SIDESTEPS', 'Tubular Side Steps')
AddTextEntry('BFK_RUBSTRIPS', 'Box Rubbing Strips')
AddTextEntry('BFK_GLAZED', 'Glazed Box Sides')
AddTextEntry('BFK_FLARES', 'Bolt-On Arch Flares')
AddTextEntry('BFK_BATROLLED', 'Bat-Rolled Arches (DIY)')
AddTextEntry('BFK_WIDEBODY', 'Wide Body Arches')
AddTextEntry('BFK_MUDFLAPS', 'Rubber Mud Flaps')
AddTextEntry('BFK_EXHBIG', 'Big-Bore Tip')
AddTextEntry('BFK_EXHTWIN', 'Twin Tips')
AddTextEntry('BFK_EXHSTACK', 'Upswept Stack')
AddTextEntry('BFK_EXHSIDE', 'Side Exit')
AddTextEntry('BFK_STRUTBRACE', 'Alloy Strut Brace')
AddTextEntry('BFK_STRUTRED', 'Red Strut Brace')
AddTextEntry('BFK_GAUGEPOD', 'Boost + EGT Pillar Pod')
AddTextEntry('BFK_PLYLINING', 'Ply Lining')
AddTextEntry('BFK_RACKING', 'Steel Racking')
AddTextEntry('BFK_SUBBOX', 'Twin Sub Box + Amp')
AddTextEntry('BFK_HALFCAGE', 'Half Cage')
AddTextEntry('BFK_GUARDS', 'Rear Window Guards')
AddTextEntry('BFK_SPOILER', 'Roof Lip Spoiler')
AddTextEntry('BFK_ROOFBARS', 'Roof Bars')
AddTextEntry('BFK_ROOFRACK', 'Platform Roof Rack')
AddTextEntry('BFK_ROOFBOX', 'Roof Box')
AddTextEntry('BFK_BEACONS', 'Amber Beacons')
AddTextEntry('BFK_VENT', 'Mushroom Vent')
AddTextEntry('BFK_SPOTBAR', 'Spot-Lamp Bar')
AddTextEntry('BFK_SUNROOF', 'Pop-Up Sunroof')
AddTextEntry('BFK_BUCKET', 'Bucket Seats')
AddTextEntry('BFK_PLATEDEL', 'Front Plate Delete')
AddTextEntry('BFK_LADDER', 'Ladder Rack')
AddTextEntry('BFK_LIFTKIT', '40 mm Lift Kit')
AddTextEntry('BFK_LIFTKIT2', '70 mm Lift Kit')
AddTextEntry('BFK_BULLBAR', 'Steel Bull Bar + Winch')
AddTextEntry('BFK_SNORKEL', 'Raised Air Intake')
AddTextEntry('BFK_SLIDERS', 'Steel Rock Sliders')
AddTextEntry('BFK_STEELBR', 'Steel Bumper + Spare Wheel')
AddTextEntry('BFK_EXPRACK', 'Expedition Rack')
AddTextEntry('BFK_COVERDEL', 'Cover Delete + Catch Can')
AddTextEntry('BFK_COVERPAINT', 'Body-Colour Cover')
AddTextEntry('BFK_COVERCRACKLE', 'Red Wrinkle Cover')
AddTextEntry('BFK_BILLET', 'Cover Delete + Billet Inlet')
AddTextEntry('BFK_CONERED', 'Red Cone Filter')
AddTextEntry('BFK_CONEBLUE', 'Blue Cone Filter')
AddTextEntry('BFK_CONESHIELD', 'Cone + Heat Shield')
AddTextEntry('BFK_HYBRID', 'Hybrid Turbo + Red Cone')
AddTextEntry('BFK_BIGBRAKE', 'Big Brake Kit')
AddTextEntry('BFK_WTRIMS', 'Full Plastic Wheel Trims')
AddTextEntry('BFK_HOSERED', 'Red Silicone Hoses')
AddTextEntry('BFK_HOSEBLUE', 'Blue Silicone Hoses')
AddTextEntry('BFK_HOSEYELLOW', 'Yellow Silicone Hoses')
AddTextEntry('BFK_WIDEBODY_BF', 'Wide Body Bumper')
AddTextEntry('BFK_WIDEBODY_BFL', 'Wide Body Bumper + Splitter')
AddTextEntry('BFK_WIDEBODY_BR', 'Wide Body Rear Bumper')
AddTextEntry('BFK_WIDEBODY_SK', 'Wide Body Skirts')
AddTextEntry('BFK_S_BUMPER_F', 'Front Bumper')
AddTextEntry('BFK_S_CHASSIS2', 'Nudge Bar')
AddTextEntry('BFK_S_GRILL', 'Grille')
AddTextEntry('BFK_S_WING_L', 'Headlamps')
AddTextEntry('BFK_S_BONNET', 'Bonnet')
AddTextEntry('BFK_S_CHASSIS3', 'Intercooler')
AddTextEntry('BFK_S_DOOR_L', 'Wind Deflectors')
AddTextEntry('BFK_S_BUMPER_R', 'Rear Bumper')
AddTextEntry('BFK_S_CHASSIS4', 'Tow Bar')
AddTextEntry('BFK_S_SKIRT', 'Side Skirts')
AddTextEntry('BFK_S_INTERIOR2', 'Rubbing Strips')
AddTextEntry('BFK_S_INTERIOR3', 'Box Windows')
AddTextEntry('BFK_S_WING_R', 'Arch Flares')
AddTextEntry('BFK_S_CHASSIS5', 'Mud Flaps')
AddTextEntry('BFK_S_EXHAUST', 'Exhaust')
AddTextEntry('BFK_S_ENGINEBAY3', 'Strut Brace')
AddTextEntry('BFK_S_INTERIOR4', 'Gauges')
AddTextEntry('BFK_S_TRUNK', 'Load Area')
AddTextEntry('BFK_S_ICE', 'Audio')
AddTextEntry('BFK_S_CHASSIS', 'Roll Cage')
AddTextEntry('BFK_S_DOOR_R', 'Window Guards')
AddTextEntry('BFK_S_SPOILER', 'Spoiler')
AddTextEntry('BFK_S_ROOF', 'Roof')
AddTextEntry('BFK_S_SEATS', 'Seats')
AddTextEntry('BFK_S_PLTVANITY', 'Vanity Plate')
AddTextEntry('BFK_S_PLAQUE', 'Lift Kit')
AddTextEntry('BFK_S_INTERIOR1', 'Snorkel')
AddTextEntry('BFK_S_ENGINEBAY1', 'Engine Cover')
AddTextEntry('BFK_S_ENGINEBAY2', 'Air Filter')
AddTextEntry('BFK_S_HYDRO', 'Brake Kit')
AddTextEntry('BFK_S_LIGHTBAR', 'Wheel Trims')
AddTextEntry('BFK_S_INTERIOR5', 'Coolant Hoses')
AddTextEntry('BFK_S_STEERING', 'Steering Wheel')
AddTextEntry('BFK_S_KNOB', 'Gear Knob')
AddTextEntry('BFK_S_PLTHOLDER', 'Plate Surround')
AddTextEntry('BFK_S_WHEELS_REAR_OR_HYDRAULICS', 'Hydraulics')
BFK_MOD = { lip = { 1, 0 }, utilbf = { 1, 1 }, sportbf = { 1, 2 }, nudgebar = { 42, 0 }, nudgespots = { 42, 1 }, grille = { 6, 0 }, eyebrows = { 8, 0 }, bra = { 7, 0 }, smoothbonnet = { 7, 1 }, meshgrille = { 6, 1 }, smic = { 43, 0 }, fmic = { 43, 1 }, deflect = { 46, 0 }, utilbr = { 2, 0 }, rollpan = { 2, 1 }, towbar = { 44, 0 }, steptow = { 44, 1 }, skirts = { 3, 0 }, sidesteps = { 3, 1 }, rubstrips = { 28, 0 }, glazed = { 29, 0 }, flares = { 9, 0 }, batrolled = { 9, 1 }, widebody = { 9, 2 }, mudflaps = { 45, 0 }, exhbig = { 4, 0 }, exhtwin = { 4, 1 }, exhstack = { 4, 2 }, exhside = { 4, 3 }, strutbrace = { 41, 0 }, strutred = { 41, 1 }, gaugepod = { 30, 0 }, plylining = { 37, 0 }, racking = { 37, 1 }, subbox = { 36, 0 }, halfcage = { 5, 0 }, guards = { 47, 0 }, spoiler = { 0, 0 }, roofbars = { 10, 0 }, roofrack = { 10, 1 }, roofbox = { 10, 2 }, beacons = { 10, 3 }, vent = { 10, 4 }, spotbar = { 10, 5 }, sunroof = { 10, 6 }, bucket = { 32, 0 }, platedel = { 26, 0 }, ladder = { 10, 7 }, liftkit = { 35, 0 }, liftkit2 = { 35, 1 }, bullbar = { 42, 2 }, snorkel = { 27, 0 }, sliders = { 3, 2 }, steelbr = { 2, 2 }, exprack = { 10, 8 }, coverdel = { 39, 0 }, coverpaint = { 39, 1 }, covercrackle = { 39, 2 }, billet = { 39, 3 }, conered = { 40, 0 }, coneblue = { 40, 1 }, coneshield = { 40, 2 }, hybrid = { 40, 3 }, bigbrake = { 38, 0 }, wtrims = { 49, 0 }, hosered = { 31, 0 }, hoseblue = { 31, 1 }, hoseyellow = { 31, 2 }, widebody_bf = { 1, 3 }, widebody_bfl = { 1, 4 }, widebody_br = { 2, 3 }, widebody_sk = { 3, 3 } }
-- end mod kit labels
