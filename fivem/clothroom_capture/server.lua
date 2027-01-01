local pending=false
RegisterNetEvent('kct:local-reference-capture',function(metadata)
 local player=source
 local function status(message)
  print('KCT_CAPTURE '..message)
  TriggerClientEvent('kct:local-reference-status',player,message)
 end
 local endpoint=GetPlayerEndpoint(player)
 if endpoint~='127.0.0.1' and endpoint~='::1' and endpoint~='::ffff:127.0.0.1' then status('ERROR: capture is restricted to localhost.');return end
 if pending then status('ERROR: a capture is already pending.');return end
 if type(metadata)~='table' then status('ERROR: invalid reference metadata.');return end
 local encoded=json.encode(metadata)
 if #encoded>65536 then status('ERROR: reference metadata is too large.');return end
 local ticket={}
 pending=ticket
 local file=GetResourcePath(GetCurrentResourceName())..'/captures/reference.png'
 status('requesting lossless PNG.')
 local ok,reason=pcall(function()exports['screenshot-basic']:requestClientScreenshot(player,{encoding='png'},function(err,data)
  if pending~=ticket then return end
  pending=false
  if err then status('ERROR: '..tostring(err));return end
  local png=decodeCapturePng(data)
  if not png then status('ERROR: screenshot-basic returned an invalid PNG.');return end
  if not SaveResourceFile(GetCurrentResourceName(),'captures/reference.png',png,#png)then status('ERROR: PNG could not be written.');return end
  if not SaveResourceFile(GetCurrentResourceName(),'captures/reference.json',encoded,-1)then status('ERROR: PNG saved but metadata could not be written.');return end
  status('SAVED '..file)
 end)end)
 if not ok then pending=false;status('ERROR: '..tostring(reason));return end
 SetTimeout(30000,function()if pending==ticket then pending=false;status('ERROR: screenshot-basic timed out after 30 seconds.');end end)
end)
