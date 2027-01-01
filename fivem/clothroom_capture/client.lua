-- Explicit local QA command; no automatic capture and no external upload.
RegisterCommand('kctcapture',function()
 print('KCT_CAPTURE waiting 10 seconds; close F8 now.')
 CreateThread(function()
  Wait(10000) -- allow UI automation enough time to close the console
  local metadata=exports.clothroom_reference:getReferenceMetadata()
  if not metadata then print('Start /ctreference first.');return end
  TriggerServerEvent('kct:local-reference-capture',metadata)
 end)
end,false)
RegisterNetEvent('kct:local-reference-status',function(message)
 print('KCT_CAPTURE '..tostring(message))
end)
