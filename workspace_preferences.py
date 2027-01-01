"""Local workspace preferences, deliberately separate from clothing projects."""
import math

def validate(body):
 if not isinstance(body,dict):raise ValueError('Invalid preferences')
 result={}
 def number(value,low,high):
  if isinstance(value,bool)or not isinstance(value,(float,int))or not math.isfinite(value):raise ValueError('Invalid preference number')
  return max(low,min(high,value))
 for name in ['libraryWidth','inspectorWidth']:
  if name in body:result[name]=number(body[name],240,900 if name=='libraryWidth'else 480)
 if 'layout'in body:
  if body['layout']not in ['standard','wide','focus']:raise ValueError('Unknown workspace layout')
  result['layout']=body['layout']
 if 'lighting'in body:
  if body['lighting']not in ['warm','neutral','daylight']:raise ValueError('Unknown lighting preference')
  result['lighting']=body['lighting']
 if 'autoFocus'in body:
  if not isinstance(body['autoFocus'],bool):raise ValueError('Invalid focus preference')
  result['autoFocus']=body['autoFocus']
 if 'sections'in body:
  if not isinstance(body['sections'],dict)or len(body['sections'])>50:raise ValueError('Invalid panel preferences')
  result['sections']={str(k)[:80]:bool(v)for k,v in body['sections'].items()}
 if 'photo' in body:
  photo=body['photo']
  if not isinstance(photo,dict) or type(photo.get('resolution')) is not int or photo['resolution'] not in (1280,1920,2560,3840):
   raise ValueError('Invalid photo resolution preference')
  if any(not isinstance(photo.get(key),bool) for key in ('copy','transparent')):
   raise ValueError('Invalid photo preference')
  result['photo']={key:photo[key] for key in ('resolution','copy','transparent')}
 if 'camera'in body:
  camera=body['camera'];result['camera']={}
  if not isinstance(camera,dict):raise ValueError('Invalid camera preference')
  for name in ['position','target']:
   values=camera.get(name)
   if not isinstance(values,list)or len(values)!=3:raise ValueError('Invalid camera preference')
   result['camera'][name]=[number(value,-10,10)for value in values]
  result['camera']['yaw']=number(camera.get('yaw',0),-1000,1000)
 return result
