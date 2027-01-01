-- Local comparison fixture. No server/network events or player outfit changes.
local active, referencePed, camera, serial = false, nil, nil, 0
local hiddenPlayer, playerWasVisible = nil, true
local previousWeather,previousCloudAlpha=nil,nil
local function stop()
    serial = serial + 1
    local wasActive = active
    active = false
    if camera then DestroyCam(camera, false) camera = nil end
    if referencePed then DeleteEntity(referencePed) referencePed = nil end
    if hiddenPlayer and DoesEntityExist(hiddenPlayer)then SetEntityVisible(hiddenPlayer,playerWasVisible,false)end
    hiddenPlayer=nil
    if wasActive then
        RenderScriptCams(false, false, 0, true, false)
        ClearOverrideWeather()
        if previousWeather then SetWeatherTypeTransition(previousWeather[1],previousWeather[2],previousWeather[3])end
        if previousCloudAlpha then SetCloudsAlpha(previousCloudAlpha)end
        previousWeather,previousCloudAlpha=nil,nil
        NetworkClearClockTimeOverride()
    end
end
local function snapshot()
    if not referencePed or not camera then return end
    local components, props = {}, {}
    for slot=0,11 do
        components[#components+1] = {slot=slot, drawable=GetPedDrawableVariation(referencePed,slot), texture=GetPedTextureVariation(referencePed,slot), collection=GetPedDrawableVariationCollectionName(referencePed,slot), localIndex=GetPedDrawableVariationCollectionLocalIndex(referencePed,slot)}
    end
    for slot=0,7 do props[#props+1]={slot=slot,drawable=GetPedPropIndex(referencePed,slot),texture=GetPedPropTextureIndex(referencePed,slot)} end
    local position, target = GetCamCoord(camera), GetEntityCoords(referencePed)
    local width,height=GetActiveScreenResolution()
    local dictionary=GetEntityModel(referencePed)==joaat('mp_f_freemode_01')and'move_f@multiplayer'or'move_m@generic'
    local phase=GetEntityAnimCurrentTime(referencePed,dictionary,'idle')
    local bones={}
    local ids={SKEL_ROOT=0,SKEL_Pelvis=11816,SKEL_Spine0=23553,SKEL_Spine2=24817,SKEL_Head=31086,SKEL_L_UpperArm=45509,SKEL_R_UpperArm=40269,SKEL_L_Forearm=61163,SKEL_R_Forearm=28252,SKEL_L_Hand=18905,SKEL_R_Hand=57005,SKEL_L_Thigh=58271,SKEL_R_Thigh=51826,SKEL_L_Calf=63931,SKEL_R_Calf=36864,SKEL_L_Foot=14201,SKEL_R_Foot=52301}
    for _,name in ipairs({'SKEL_ROOT','SKEL_Pelvis','SKEL_Spine0','SKEL_Spine2','SKEL_Head','SKEL_L_UpperArm','SKEL_R_UpperArm','SKEL_L_Forearm','SKEL_R_Forearm','SKEL_L_Hand','SKEL_R_Hand','SKEL_L_Thigh','SKEL_R_Thigh','SKEL_L_Calf','SKEL_R_Calf','SKEL_L_Foot','SKEL_R_Foot'})do
        local index=GetPedBoneIndex(referencePed,ids[name])
        if index>=0 then
            local p=GetWorldPositionOfEntityBone(referencePed,index)
            local rendered=GetPedBoneCoords(referencePed,ids[name],0.0,0.0,0.0)
            local visible,x,y=GetScreenCoordFromWorldCoord(p.x,p.y,p.z)
            bones[#bones+1]={name=name,position={x=p.x,y=p.y,z=p.z},pedPosition={x=rendered.x,y=rendered.y,z=rendered.z},screen={x=x,y=y,visible=visible}}
        end
    end
    local final=GetFinalRenderedCamCoord()
    return {schema=2,gameBuild=GetGameBuildNumber(),weather='CLEAR',hour=GetClockHours(),brightness=GetProfileSetting(213),cloudOpacity=GetCloudHatOpacity(),weatherTransition={GetWeatherTypeTransition()},model=GetEntityModel(referencePed),heading=GetEntityHeading(referencePed),ped={x=target.x,y=target.y,z=target.z},camera={x=position.x,y=position.y,z=position.z,fov=GetCamFov(camera),rotation=GetCamRot(camera,2)},renderCamera={x=final.x,y=final.y,z=final.z,fov=GetFinalRenderedCamFov(),rotation=GetFinalRenderedCamRot(2)},resolution={width=width,height=height},pose='idle',phase=phase,animation={dictionary=dictionary,clip='idle',phase=phase,playing=IsEntityPlayingAnim(referencePed,dictionary,'idle',3)},bones=bones,components=components,props=props}
end
exports('getReferenceMetadata',snapshot)
local function report()
 local value=snapshot()
 if value then print('KCT_REFERENCE '..json.encode(value))end
end
RegisterCommand('ctreference',function(_,args)
    local action=args[1]or'start'
    if action=='reset-camera'then stop()DestroyAllCams(false)RenderScriptCams(false,false,0,true,false)print('Local QA cameras reset.')return end
    if action=='stop'then stop()return end
    if action=='info'then report()return end
    if action=='collection'then
        local slot,collection,drawable,texture=tonumber(args[2]),args[3],tonumber(args[4]),tonumber(args[5]or'0')
        if not referencePed or not slot or slot<0 or slot>11 or not collection or not collection:match('^[%w_]+$')or not drawable or drawable<0 or drawable>=GetNumberOfPedCollectionDrawableVariations(referencePed,slot,collection)then print('/ctreference collection slot collection localIndex [texture]');return end
        if not texture or texture<0 or texture>=GetNumberOfPedCollectionTextureVariations(referencePed,slot,collection,drawable)then print('Reference texture is out of range.');return end
        SetPedCollectionComponentVariation(referencePed,slot,collection,drawable,texture,0)
        report()
        return
    end
    if action=='component'then
        local slot,drawable,texture=tonumber(args[2]),tonumber(args[3]),tonumber(args[4])or 0
        if not referencePed or not slot or not drawable or slot<0 or slot>11 or drawable<0 or drawable>=GetNumberOfPedDrawableVariations(referencePed,slot)then print('/ctreference component slot drawable [texture]');return end
        if texture<0 or texture>=GetNumberOfPedTextureVariations(referencePed,slot,drawable)then print('Reference texture is out of range.');return end
        SetPedComponentVariation(referencePed,slot,drawable,texture,0)
        report()return
    end
    if action=='view'then
        local angle=({front=0,right=90,back=180,left=-90})[args[2]or'front']
        if not active or not camera or not referencePed then print('Start /ctreference first.');return end
        if not angle then print('/ctreference view front | right | back | left');return end
        local head=GetPedBoneCoords(referencePed,31086,0.0,0.0,0.0)
        local foot=GetPedBoneCoords(referencePed,14201,0.0,0.0,0.0)
        local p=GetEntityCoords(referencePed)
        local middle=(head.z+foot.z)*0.5
        local rad=math.rad(angle)
        SetCamCoord(camera,p.x+math.sin(rad)*3.6,p.y+math.cos(rad)*3.6,middle)
        PointCamAtCoord(camera,p.x,p.y,middle)
        report()
        return
    end
    if action~='start'then print('/ctreference start | info | stop')return end
    if active then print('Reference already active. /ctreference stop to return.')return end
    previousWeather={GetWeatherTypeTransition()}
    previousCloudAlpha=GetCloudHatOpacity()
    if not IsGameplayCamRendering()and args[3]~='takeover'then print('Close other camera tools before starting the reference.')return end
    local player=PlayerPedId()
    local fixtureFemale=args[2]=='female'
    local female=fixtureFemale or GetEntityModel(player)==joaat('mp_f_freemode_01')
    if not female and GetEntityModel(player)~=joaat('mp_m_freemode_01')then print('Use a male or female freemode character first.')return end
    active=true
    InvalidateIdleCam()
    InvalidateVehicleIdleCam()
    serial=serial+1
    local token=serial
    CreateThread(function()
        local dictionary=female and'move_f@multiplayer'or'move_m@generic'
        RequestAnimDict(dictionary)
        local deadline=GetGameTimer()+10000
        while not HasAnimDictLoaded(dictionary)and GetGameTimer()<deadline and active and token==serial do Wait(0)end
        if not active or token~=serial then return end
        if not HasAnimDictLoaded(dictionary)then stop()print('Reference idle animation did not load.')return end
        if fixtureFemale then
            local model=joaat('mp_f_freemode_01')
            RequestModel(model)
            while not HasModelLoaded(model)and GetGameTimer()<deadline and active and token==serial do Wait(0)end
            if not HasModelLoaded(model)then stop()print('Female reference model did not load.')return end
            local p=GetEntityCoords(player)
            referencePed=CreatePed(4,model,p.x,p.y,p.z,0.0,false,false)
            SetModelAsNoLongerNeeded(model)
            if not referencePed or referencePed==0 then referencePed=nil stop()print('Could not create female reference.')return end
            SetPedDefaultComponentVariation(referencePed)
            SetPedComponentVariation(referencePed,0,45,0,0)
            SetPedComponentVariation(referencePed,3,15,0,0)
            SetPedComponentVariation(referencePed,8,15,0,0)
            SetPedComponentVariation(referencePed,11,15,0,0)
            ClearAllPedProps(referencePed)
            for i=0,GetPedCollectionsCount(referencePed)-1 do
                local collection=GetPedCollectionName(referencePed,i)
                local collectionLower=string.lower(collection)
                if string.find(collectionLower,'valentines_02',1,true)then SetPedCollectionComponentVariation(referencePed,4,collection,0,0,0)end
                if string.find(collectionLower,'apt01',1,true)or string.find(collectionLower,'apartment',1,true)then
                    if GetNumberOfPedCollectionDrawableVariations(referencePed,6,collection)>1 then SetPedCollectionComponentVariation(referencePed,6,collection,1,0,0)end
                end
            end
        else referencePed=ClonePed(player,false,false,true)end
        if not referencePed or referencePed==0 then referencePed=nil stop()print('Could not create reference ped.')return end
        hiddenPlayer=player
        playerWasVisible=IsEntityVisible(player)
        SetEntityVisible(player,false,false)
        local location=GetOffsetFromEntityInWorldCoords(player,0.0,3.0,0.0)
        SetEntityCoordsNoOffset(referencePed,location.x,location.y,location.z,false,false,false)
        SetEntityHeading(referencePed,0.0)
        SetEntityInvincible(referencePed,true)
        SetBlockingOfNonTemporaryEvents(referencePed,true)
        FreezeEntityPosition(referencePed,true)
        TaskPlayAnim(referencePed,dictionary,'idle',8.0,-8.0,-1,1,0.0,false,false,false)
        Wait(200)
        if not active or token~=serial then return end
        SetEntityAnimCurrentTime(referencePed,dictionary,'idle',0.5)
        SetEntityAnimSpeed(referencePed,dictionary,'idle',0.0)
        local head=GetPedBoneCoords(referencePed,31086,0.0,0.0,0.0)
        local foot=GetPedBoneCoords(referencePed,14201,0.0,0.0,0.0)
        local middle=(head.z+foot.z)*0.5
        camera=CreateCam('DEFAULT_SCRIPTED_CAMERA',true)
        SetCamFov(camera,33.0)
        SetCamCoord(camera,location.x,location.y+3.6,middle)
        PointCamAtCoord(camera,location.x,location.y,middle)
        RenderScriptCams(true,false,0,true,false)
        CreateThread(function()
        while active and token==serial do
            InvalidateIdleCam()
            InvalidateVehicleIdleCam()
            NetworkOverrideClockTime(12,0,0)
            SetOverrideWeather('CLEAR')
            SetWeatherTypeTransition(joaat('CLEAR'),joaat('CLEAR'),0.0)
            SetCloudsAlpha(0.0)
            HideHudAndRadarThisFrame()
            DisableControlAction(0,24,true)
            DisableControlAction(0,25,true)
            Wait(0)
        end
        end)
        Wait(5000)
        if not active or token~=serial then return end
        report()
        print('Reference: CLEAR, noon, idle at 50%, 33 degree camera. Take a screenshot; /ctreference stop restores normal view.')

    end)
end,false)
AddEventHandler('onResourceStop',function(name)if name==GetCurrentResourceName()then stop()end end)
