-- Decode the local screenshot-basic result, then let this resource own its files.
-- No cross-resource filesystem permissions are required.
local alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
local values={}
for i=1,#alphabet do values[alphabet:sub(i,i)]=i-1 end
function decodeCapturePng(uri)
 if type(uri)~='string' or #uri>48*1024*1024 then return nil end
 local encoded=uri:match('^data:image/png;base64,([A-Za-z0-9+/=]+)$')
 if not encoded or #encoded%4~=0 then return nil end
 local chunks={}
 for i=1,#encoded,4 do
  local a,b,c,d=encoded:sub(i,i),encoded:sub(i+1,i+1),encoded:sub(i+2,i+2),encoded:sub(i+3,i+3)
  if not values[a] or not values[b] or c=='=' and d~='=' or (c=='=' or d=='=') and i+3~=#encoded then return nil end
  local n=(values[a]<<18)|(values[b]<<12)|((values[c]or 0)<<6)|(values[d]or 0)
  chunks[#chunks+1]=string.char((n>>16)&255)..(c~='=' and string.char((n>>8)&255)or '')..(d~='=' and string.char(n&255)or '')
 end
 local png=table.concat(chunks)
 if png:sub(1,8)~='\137PNG\r\n\26\n' then return nil end
 return png
end
