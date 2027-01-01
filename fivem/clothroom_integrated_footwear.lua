local runtime = GetCurrentResourceName()
local pairFile = 'integrated-footwear.json'
local pantsSlot = 4
local footwearSlot = 6
local registry = {}
local player, preview = {}, {}
local previewPed

local function index(value)
    return type(value) == 'number' and value >= 0 and value <= 2147483647 and value % 1 == 0
end

local function keyFor(model, collection, drawable)
    return string.format('%u:%s:%d', model & 0xffffffff, collection:lower(), drawable)
end

local function sameVariation(a, b)
    return a and b and a.collection:lower() == b.collection:lower() and a.drawable == b.drawable
        and a.texture == b.texture and a.palette == b.palette
end

local function sameTarget(a, b)
    return a == b or (a and b and a.resource == b.resource and sameVariation(a.shoes, b.shoes))
end

local function declaresPairs(resource)
    return GetResourceMetadata(resource, 'clothroom_footwear_pairs', 0) == pairFile
end

local function updateRegistry(stopping)
    local entries = {}
    for number = 0, GetNumResources() - 1 do
        local resource = GetResourceByFindIndex(number)
        if resource and resource ~= stopping and GetResourceState(resource) == 'started' and declaresPairs(resource) then
            local contents = LoadResourceFile(resource, pairFile)
            local ok, data = pcall(json.decode, contents or '')
            if ok and type(data) == 'table' and type(data.pairs) == 'table' then
                for _, entry in ipairs(data.pairs) do
                    local shoes = type(entry) == 'table' and entry.footwear
                    if type(shoes) == 'table' and type(entry.model) == 'string' and entry.model ~= ''
                        and type(entry.collection) == 'string' and index(entry.drawable)
                        and type(shoes.collection) == 'string' and index(shoes.drawable) and index(shoes.texture) then
                        local key = keyFor(GetHashKey(entry.model), entry.collection, entry.drawable)
                        -- An ambiguous registration must not choose footwear by resource start order.
                        if entries[key] ~= nil then
                            entries[key] = false
                        else
                            entries[key] = {resource = resource, shoes = {
                                collection = shoes.collection, drawable = shoes.drawable,
                                texture = shoes.texture, palette = 0,
                            }}
                        end
                    end
                end
            end
        end
    end
    registry = entries
end

local function wornFootwear(ped)
    local collection = GetPedDrawableVariationCollectionName(ped, footwearSlot)
    local drawable = GetPedDrawableVariationCollectionLocalIndex(ped, footwearSlot)
    local texture = GetPedTextureVariation(ped, footwearSlot)
    local palette = GetPedPaletteVariation(ped, footwearSlot)
    if type(collection) == 'string' and index(drawable) and index(texture) and index(palette) and palette <= 3 then
        return {collection = collection, drawable = drawable, texture = texture, palette = palette}
    end
end

local function validFootwear(ped, shoes)
    return IsPedCollectionComponentVariationValid(ped, footwearSlot, shoes.collection, shoes.drawable, shoes.texture)
end

local function setFootwear(ped, shoes)
    SetPedCollectionComponentVariation(ped, footwearSlot, shoes.collection, shoes.drawable, shoes.texture, shoes.palette)
end

local function validPreview(ped)
    return index(ped) and ped ~= 0 and DoesEntityExist(ped) and IsEntityAPed(ped)
        and not IsPedAPlayer(ped) and not NetworkGetEntityIsNetworked(ped)
end

local function forgetFootwear(state)
    state.previous, state.applied, state.appliedResource = nil, nil, nil
end

local function clearSelection(state)
    state.key, state.target, state.pending, state.settledShoes = nil, nil, nil, nil
end

local function restoreFootwear(state)
    local ped = state.ped
    if state.previous and ped and DoesEntityExist(ped)
        and ((state == player and ped == PlayerPedId()) or (state == preview and ped == previewPed and validPreview(ped)))
        and (GetEntityModel(ped) & 0xffffffff) == state.model
        and sameVariation(wornFootwear(ped), state.applied) and validFootwear(ped, state.previous) then
        setFootwear(ped, state.previous)
    end
    forgetFootwear(state)
end

local function updatePed(state, ped)
    local model = ped and ped ~= 0 and DoesEntityExist(ped) and (GetEntityModel(ped) & 0xffffffff)
    if ped ~= state.ped or model ~= state.model then
        -- A former player ped may already belong to another script. Leave it alone.
        forgetFootwear(state)
        clearSelection(state)
        state.ped, state.model = ped, model
    end
    if not model then return end

    local collection = GetPedDrawableVariationCollectionName(ped, pantsSlot)
    local drawable = GetPedDrawableVariationCollectionLocalIndex(ped, pantsSlot)
    if type(collection) ~= 'string' or not index(drawable) then return end
    local key = keyFor(model, collection, drawable)
    local target = registry[key] or nil
    if not target then
        restoreFootwear(state)
        clearSelection(state)
        return
    end

    local shoes = wornFootwear(ped)
    if not shoes then return end
    if key ~= state.key or not sameTarget(target, state.target) then
        state.key, state.target = key, target
        state.pending, state.settledShoes = true, nil
    end
    -- Once applied, an external shoe edit takes ownership until the pants change.
    if state.applied and not sameVariation(shoes, state.applied) then forgetFootwear(state) end
    if not state.pending then return end

    -- Outfit scripts may apply pants and shoes in separate ticks. Wait until the
    -- same footwear has been observed twice before remembering or changing it.
    if not sameVariation(shoes, state.settledShoes) then
        state.settledShoes = shoes
        return
    end
    if not validFootwear(ped, target.shoes) then return end
    state.pending, state.settledShoes = nil, nil
    if sameVariation(shoes, target.shoes) then
        if state.applied then state.appliedResource = target.resource end
        return
    end

    setFootwear(ped, target.shoes)
    if sameVariation(wornFootwear(ped), target.shoes) then
        state.previous, state.applied, state.appliedResource = state.previous or shoes, target.shoes, target.resource
    end
end

exports('SetClothroomPreviewPed', function(ped)
    if GetInvokingResource() ~= 'clothroom_inspector' then return false end
    if ped ~= nil and ped ~= 0 and not validPreview(ped) then return false end
    local nextPed = ped ~= 0 and ped or nil
    if nextPed ~= previewPed then
        restoreFootwear(preview)
        clearSelection(preview)
        preview.ped, preview.model = nil, nil
        previewPed = nextPed
    end
    return true
end)

AddEventHandler('onClientResourceStart', function(resource)
    if declaresPairs(resource) then updateRegistry() end
end)

local function stopResource(resource)
    for _, state in ipairs({player, preview}) do
        local targetStopping = state.target and resource == state.target.resource
        if resource == runtime or resource == state.appliedResource or targetStopping then restoreFootwear(state) end
        if resource == runtime or targetStopping then clearSelection(state) end
    end
    if resource == 'clothroom_inspector' then
        restoreFootwear(preview)
        clearSelection(preview)
        previewPed = nil
    end
    if resource ~= runtime then updateRegistry(resource) end
end

AddEventHandler('onResourceStop', stopResource)
AddEventHandler('onClientResourceStop', stopResource)

CreateThread(function()
    updateRegistry()
    while true do
        updatePed(player, PlayerPedId())
        if not validPreview(previewPed) then previewPed = nil end
        updatePed(preview, previewPed)
        Wait(250)
    end
end)
