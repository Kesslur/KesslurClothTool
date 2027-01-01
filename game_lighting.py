"""Read local GTA Legacy lighting reference values; never edits game archives."""
from pathlib import Path
import json,math,xml.etree.ElementTree as ET

def sun_direction(time,hour=12):
 """Legacy sun arc in GTA's Z-up coordinates (CodeWalker Renderer.cs)."""
 info=time.find('suninfo')
 if info is None:return None
 roll=math.radians(float(info.get('sun_roll','nan')))
 if not math.isfinite(roll):raise ValueError('Invalid sun roll in GTA time definitions')
 phase=math.pi*(.5+(hour-6)/14)
 return [math.sin(phase),-math.cos(phase)*math.cos(roll),-math.cos(phase)*math.sin(roll)]

def clear_weather(folder,hour):
 folder=Path(folder)
 try:weather=ET.parse(folder/'w_clear.xml').getroot();time=ET.parse(folder/'time.xml').getroot()
 except ET.ParseError as error:raise ValueError('Malformed GTA lighting reference XML')from error
 samples=time.findall('sample');index=next((i for i,s in enumerate(samples)if float(s.get('hour','-1'))==hour),None)
 if index is None:raise ValueError(f'No {hour}:00 sample in GTA time definitions')
 region=weather.find("cycle/region[@name='GLOBAL']")
 if region is None:raise ValueError('Missing GLOBAL weather region')
 def value(name,default=None):
  node=region.find(name)
  if node is None:
   if default is not None:return default
   raise ValueError('Missing weather field: '+name)
  values=[float(v)for v in (node.text or '').split()]
  if len(values)!=len(samples)or not all(math.isfinite(v)for v in values):raise ValueError('Invalid weather samples: '+name)
  return values[index]
 def light(prefix,intensity,mult=None):
  color=[value(prefix+'_'+c)for c in 'rgb'];strength=value(intensity)*(value(mult,1)if mult else 1)
  return {'color':color,'intensity':strength,'linearRGB':[v*strength for v in color]}
 return {'edition':'Legacy','weather':'CLEAR','hour':hour,'region':'GLOBAL','sampleIndex':index,'sampleCount':len(samples),'sun':{**light('light_dir_col','light_dir_mult'),'directionGTA':sun_direction(time,hour)},'directionalAmbient':light('light_directional_amb_col','light_directional_amb_intensity','light_directional_amb_intensity_mult'),'naturalUp':light('light_natural_amb_up_col','light_natural_amb_up_intensity','light_natural_amb_up_intensity_mult'),'naturalDown':light('light_natural_amb_down_col','light_natural_amb_down_intensity'),'artificialUp':light('light_artificial_ext_up_col','light_artificial_ext_up_intensity'),'artificialDown':light('light_artificial_ext_down_col','light_artificial_ext_down_intensity'),'display':{'abcd':[value('postfx_tonemap_filmic_'+c,d)for c,d in zip('abcd',[.22,.3,.1,.2])],'efwg':[value('postfx_tonemap_filmic_e',.01),value('postfx_tonemap_filmic_f',.3),value('postfx_tonemap_filmic_w',4),.5],'high':[value('postfx_correct_col_'+c,1)for c in 'rgb']+[value('postfx_correct_cutoff',0)],'low':[value('postfx_shift_col_'+c,1)for c in 'rgb']+[value('postfx_shift_cutoff',.3)],'saturation':value('postfx_desaturation',1)},'sky':{'zenith':[value('sky_zenith_col_'+c,.2)*value('sky_zenith_col_inten',1)for c in 'rgb'],'horizon':[value('sky_azimuth_transition_col_'+c,.5)*value('sky_azimuth_transition_col_inten',1)for c in 'rgb'],'hdr':value('sky_hdr',1)},'ambientWrap':value('light_amb_down_wrap',1),'ambientBounce':value('light_directional_amb_bounce_enabled',0),'ambientOcclusion':value('light_amb_occ_mult_ped',.35),'exposureMin':value('postfx_exposure_min'),'exposureMax':value('postfx_exposure_max'),'verifiedInGame':False}

def clear_noon(folder):
 return clear_weather(folder,12)

def reference(cache,hour=12):
 import native_assets as native
 folder=Path(cache)/'game-lighting-reference';game=native.find_game_installation()
 stamp=None
 if game:
  stamp={'game':str(game),'archives':[[name,(game/name).stat().st_size,(game/name).stat().st_mtime_ns]for name in ['common.rpf','update/update.rpf']if(game/name).is_file()]}
 with native.cache_lock(folder):
  marker=folder/'cache.json'
  try:cached=json.loads(marker.read_text('utf-8'))
  except (OSError,ValueError):cached=None
  if not(folder/'w_clear.xml').is_file()or not(folder/'time.xml').is_file()or stamp is not None and cached!=stamp:
   if game is None:raise ValueError('GTA V Legacy is required for local lighting reference data')
   folder.mkdir(parents=True,exist_ok=True);native.bridge('stock-weather',game,folder);result=clear_weather(folder,hour);marker.write_text(json.dumps(stamp),encoding='utf-8')
  else:result=clear_weather(folder,hour)
  return result
