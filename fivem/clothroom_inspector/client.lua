local spawned = nil
local function ped() return spawned or PlayerPedId() end
local footwearResource = 'clothroom_footwear_runtime'
local function syncFootwearPreview(target)
    if GetResourceState(footwearResource) == 'started' then
        exports[footwearResource]:SetClothroomPreviewPed(target or 0)
    end
end
AddEventHandler('onClientResourceStart', function(resource)
    if resource == footwearResource and spawned then syncFootwearPreview(spawned) end
end)
RegisterCommand('ctped', function(_, args)
    local model = args[1] == 'female' and 'mp_f_freemode_01' or 'mp_m_freemode_01'
    local hash = joaat(model)
    RequestModel(hash)
    local untilTime = GetGameTimer() + 10000
    while not HasModelLoaded(hash) and GetGameTimer() < untilTime do Wait(0) end
    if not HasModelLoaded(hash) then print('Could not load freemode ped') return end
    if spawned then
        syncFootwearPreview(nil)
        DeleteEntity(spawned)
    end
    local player = PlayerPedId()
    local pos = GetOffsetFromEntityInWorldCoords(player, 0.0, 2.0, 0.0)
    spawned = CreatePed(4, hash, pos.x, pos.y, pos.z, GetEntityHeading(player) + 180.0, false, false)
    SetPedDefaultComponentVariation(spawned)
    syncFootwearPreview(spawned)
    SetEntityInvincible(spawned, true)
    SetBlockingOfNonTemporaryEvents(spawned, true)
    SetModelAsNoLongerNeeded(hash)
end, false)
RegisterCommand('ctwear', function(_, args)
    local slot, drawable, texture = tonumber(args[1]), tonumber(args[2]), tonumber(args[3]) or 0
    if not slot or not drawable or slot < 0 or slot > 11 then print('/ctwear slot drawable texture [collection]') return end
    local target = ped()
    if args[4] and args[4] ~= '' then
        SetPedCollectionComponentVariation(target, slot, args[4], drawable, texture, 0)
    else
        if drawable < 0 or drawable >= GetNumberOfPedDrawableVariations(target, slot) then print('Drawable is out of range') return end
        SetPedComponentVariation(target, slot, drawable, texture, 0)
    end
end, false)
RegisterCommand('ctprop', function(_, args)
    local slot, drawable, texture = tonumber(args[1]), tonumber(args[2]), tonumber(args[3]) or 0
    if not slot or not drawable or slot < 0 or slot > 7 then print('/ctprop slot drawable texture') return end
    if drawable == -1 then ClearPedProp(ped(), slot) return end
    SetPedPropIndex(ped(), slot, drawable, texture, true)
end, false)
local emotes = {
    wave = {'anim@mp_player_intcelebrationmale@wave', 'wave'},
    dance = {'anim@amb@nightclub@dancers@podium_dancers@', 'hi_dance_facedj_17_v2_male^5'},
    handsup = {'missminuteman_1ig_2', 'handsup_base'}
}
RegisterCommand('ctemote', function(_, args)
    local name = args[1] or 'idle'
    ClearPedTasks(ped())
    if name == 'walk' then
        local pos = GetOffsetFromEntityInWorldCoords(ped(), 0.0, 8.0, 0.0)
        TaskGoStraightToCoord(ped(), pos.x, pos.y, pos.z, 1.0, 8000, GetEntityHeading(ped()), 0.0)
    elseif emotes[name] then
        local a = emotes[name]
        RequestAnimDict(a[1])
        local untilTime = GetGameTimer() + 10000
        while not HasAnimDictLoaded(a[1]) and GetGameTimer() < untilTime do Wait(0) end
        if HasAnimDictLoaded(a[1]) then TaskPlayAnim(ped(), a[1], a[2], 8.0, -8.0, -1, 1, 0.0, false, false, false) end
    end
end, false)
RegisterCommand('ctclear', function()
    if spawned then
        syncFootwearPreview(nil)
        DeleteEntity(spawned)
        spawned = nil
    end
end, false)
AddEventHandler('onResourceStop', function(resource)
    if resource == GetCurrentResourceName() and spawned then
        syncFootwearPreview(nil)
        DeleteEntity(spawned)
    end
end)


-- Local dressing room: /clothroom. No server events or external services.
local roomOpen = false
local roomCamera = nil
local function closeRoom()
    roomOpen = false
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'close' })
    if roomCamera then DestroyCam(roomCamera, false) roomCamera = nil end
    RenderScriptCams(false, true, 300, true, false)
end
local function collectionState()
    local target = ped()
    local collections = {}
    for i = 0, GetPedCollectionsCount(target) - 1 do
        local name = GetPedCollectionName(target, i)
        collections[#collections + 1] = { name = name, label = name == '' and 'Base game' or name }
    end
    local model = GetEntityModel(target)
    return { collections = collections, gender = model == joaat('mp_f_freemode_01') and 'female' or 'male' }
end
local function cameraOn()
    if roomCamera then DestroyCam(roomCamera, false) end
    roomCamera = CreateCam('DEFAULT_SCRIPTED_CAMERA', true)
    SetCamFov(roomCamera, 38.0)
    RenderScriptCams(true, true, 300, true, false)
end
RegisterCommand('clothroom', function()
    CreateThread(function()
        if roomOpen then closeRoom() return end
        if not spawned then ExecuteCommand('ctped male') end
        local deadline = GetGameTimer() + 10000
        while not spawned and GetGameTimer() < deadline do Wait(0) end
        if not spawned then return end
        roomOpen = true
        cameraOn()
        SetNuiFocus(true, true)
        local state = collectionState()
        local raw = LoadResourceFile(GetCurrentResourceName(), 'catalog.json')
        state.catalog = raw and json.decode(raw) or {}
        state.outfits = json.decode(LoadResourceFile(GetCurrentResourceName(), 'outfits.json') or '[]')
        state.tattoos = json.decode(LoadResourceFile(GetCurrentResourceName(), 'tattoos.json') or '[]')
        SendNUIMessage({ action = 'open', state = state })
    end)
end, false)
CreateThread(function()
    while true do
        if roomOpen and roomCamera and DoesEntityExist(ped()) then
            local target = ped()
            local pos = GetOffsetFromEntityInWorldCoords(target, 0.0, 3.3, 0.8)
            SetCamCoord(roomCamera, pos.x, pos.y, pos.z)
            PointCamAtEntity(roomCamera, target, 0.0, 0.0, 0.65, true)
            Wait(0)
        else Wait(250) end
    end
end)
RegisterNUICallback('close', function(_, cb) closeRoom() cb({ok=true}) end)
RegisterNUICallback('character', function(data, cb)
    CreateThread(function()
        local gender = data.gender == 'female' and 'female' or 'male'
        local previous = spawned
        ExecuteCommand('ctped ' .. gender)
        local deadline = GetGameTimer() + 10000
        while (not spawned or spawned == previous) and GetGameTimer() < deadline do Wait(0) end
        cb(collectionState())
    end)
end)
local function validSlot(data)
    local slot = tonumber(data.slot)
    if not slot or slot % 1 ~= 0 then return nil end
    if data.prop then if slot < 0 or slot > 7 then return nil end
    elseif slot < 0 or slot > 11 then return nil end
    return slot
end
RegisterNUICallback('variations', function(data, cb)
    local slot = validSlot(data)
    if not slot then cb({error='Choose a clothing type'}) return end
    local target, collection = ped(), tostring(data.collection or '')
    local count = data.prop and GetNumberOfPedCollectionPropDrawableVariations(target, slot, collection) or GetNumberOfPedCollectionDrawableVariations(target, slot, collection)
    local drawable = math.max(0, math.min(tonumber(data.drawable) or 0, count - 1))
    local textures = 0
    if count > 0 then
        textures = data.prop and GetNumberOfPedCollectionPropTextureVariations(target, slot, collection, drawable) or GetNumberOfPedCollectionTextureVariations(target, slot, collection, drawable)
    end
    cb({ drawables = count, textures = textures, drawable = drawable })
end)

local function readMenu(name)
    return json.decode(LoadResourceFile(GetCurrentResourceName(), name .. '.json') or '[]')
end
local function checkEntry(entry)
    local slot = validSlot({slot=entry.component, prop=entry.prop})
    if not slot then return 'Invalid outfit clothing type' end
    local collection = tostring(entry.collection or '')
    local drawable, texture = tonumber(entry.drawable), tonumber(entry.texture) or 0
    local count = entry.prop and GetNumberOfPedCollectionPropDrawableVariations(ped(), slot, collection) or GetNumberOfPedCollectionDrawableVariations(ped(), slot, collection)
    if not drawable or drawable < 0 or drawable >= count then return 'Missing drawable: ' .. (entry.name or collection) end
    local colours = entry.prop and GetNumberOfPedCollectionPropTextureVariations(ped(), slot, collection, drawable) or GetNumberOfPedCollectionTextureVariations(ped(), slot, collection, drawable)
    if texture < 0 or texture >= colours then return 'Missing colour: ' .. (entry.name or collection) end
end
local function applyEntry(entry)
    if entry.prop then SetPedCollectionPropIndex(ped(), entry.component, entry.collection or '', entry.drawable, entry.texture or 0, true)
    else SetPedCollectionComponentVariation(ped(), entry.component, entry.collection or '', entry.drawable, entry.texture or 0, 0) end
end
RegisterNUICallback('outfit', function(data, cb)
    local outfit = readMenu('outfits')[tonumber(data.index) or 0]
    if not outfit then cb({error='Choose an outfit'}) return end
    local gender = collectionState().gender
    if outfit.gender ~= gender then cb({error='Choose the matching male or female character first'}) return end
    for _, entry in ipairs(outfit.items) do local err=checkEntry(entry) if err then cb({error=err}) return end end
    for _, entry in ipairs(outfit.items) do applyEntry(entry) end
    cb({ok=true})
end)
RegisterNUICallback('health', function(_, cb)
    local missing, checked = {}, 0
    for _, entry in ipairs(readMenu('catalog')) do
        if entry.gender == collectionState().gender then
            checked = checked + 1
            local err = checkEntry(entry)
            if err then missing[#missing+1]=err end
        end
    end
    cb({checked=checked, missing=missing})
end)
RegisterNUICallback('tattoo', function(data, cb)
    if data.clear then ClearPedDecorations(ped()) cb({ok=true}) return end
    local tattoo = readMenu('tattoos')[tonumber(data.index) or 0]
    if not tattoo or tattoo.gender ~= collectionState().gender then cb({error='Choose a tattoo for this character'}) return end
    AddPedDecorationFromHashes(ped(), joaat(tattoo.collection), joaat(tattoo.overlay))
    cb({ok=true})
end)

RegisterNUICallback('wear', function(data, cb)
    local slot = validSlot(data)
    local drawable, texture = tonumber(data.drawable), tonumber(data.texture) or 0
    if not slot or not drawable or drawable % 1 ~= 0 or texture % 1 ~= 0 or drawable < 0 or texture < 0 then cb({error='Invalid clothing selection'}) return end
    local target, collection = ped(), tostring(data.collection or '')
    local count = data.prop and GetNumberOfPedCollectionPropDrawableVariations(target, slot, collection) or GetNumberOfPedCollectionDrawableVariations(target, slot, collection)
    if drawable >= count then cb({error='This item is not loaded on the server'}) return end
    local textures = data.prop and GetNumberOfPedCollectionPropTextureVariations(target, slot, collection, drawable) or GetNumberOfPedCollectionTextureVariations(target, slot, collection, drawable)
    if texture >= textures then cb({error='This texture variation is not available'}) return end
    local required = {}
    local catalog = readMenu('catalog')
    for _, entry in ipairs(catalog) do
        if entry.gender == collectionState().gender and entry.collection == collection and entry.component == slot and (not not entry.prop) == (not not data.prop) and entry.drawable == drawable then
            for _, id in ipairs((entry.metadata or {}).requiredItems or {}) do
                for _, companion in ipairs(catalog) do if companion.id == id then local err=checkEntry(companion) if err then cb({error=err}) return end required[#required+1]=companion end end
            end
        end
    end
    for _, entry in ipairs(required) do applyEntry(entry) end
    if data.prop then SetPedCollectionPropIndex(target, slot, collection, drawable, texture, true)
    else SetPedCollectionComponentVariation(target, slot, collection, drawable, texture, 0) end
    cb({ok=true})
end)
RegisterNUICallback('emote', function(data, cb)
    local allowed = {idle=true, walk=true, wave=true, dance=true, handsup=true}
    if allowed[data.name] then ExecuteCommand('ctemote ' .. data.name) end
    cb({ok=true})
end)
AddEventHandler('onResourceStop', function(resource)
    if resource == GetCurrentResourceName() then closeRoom() end
end)
