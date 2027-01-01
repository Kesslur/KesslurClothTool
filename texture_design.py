"""Layered PSD output using standard uncompressed PSD v1 channel records."""
import io,struct
from PIL import Image

def psd(flattened,layers):
 image=Image.open(flattened).convert('RGBA');width,height=image.size
 if len(layers)>50 or width*height*max(1,len(layers))>128*1024**2:raise ValueError('This layered PSD exceeds the local export memory budget; reduce image size or layer count')
 def u32(v):return struct.pack('>I',v)
 records=[];channels=[]
 for name,path in reversed(layers):
  with Image.open(path)as opened:layer=opened.convert('RGBA')
  if layer.size!=image.size:raise ValueError('All rendered layers must match the canvas size')
  record=struct.pack('>iiiiH',0,0,height,width,4)
  for channel in (0,1,2,-1):record+=struct.pack('>hI',channel,width*height+2)
  encoded=str(name).encode('utf-8')[:255];pascal=bytes([len(encoded)])+encoded;pascal+=b'\0'*((-len(pascal))%4);extra=u32(0)+u32(0)+pascal
  record+=b'8BIMnorm'+bytes([255,0,0,0])+u32(len(extra))+extra;records.append(record)
  channels.extend(b'\0\0'+layer.getchannel(channel).tobytes()for channel in 'RGBA')
 info=struct.pack('>h',-len(layers))+b''.join(records)+b''.join(channels);info+=b'\0'*(len(info)%2);mask=u32(len(info))+info+u32(0)
 header=b'8BPS'+struct.pack('>H',1)+b'\0'*6+struct.pack('>HIIHH',4,height,width,8,3)
 return header+u32(0)+u32(0)+u32(len(mask))+mask+b'\0\0'+b''.join(image.getchannel(channel).tobytes()for channel in 'RGBA')
