"""Supported build identifiers and conservative app presets, not game hard limits.
Build list: https://docs.fivem.net/docs/server-manual/server-commands/#sv_enforcegamebuild-build
"""
BUILDS=[(3889,'The Kortz Center Heist'),(3751,'A Safehouse in the Hills'),(3570,'Money Fronts'),(3407,'Agents of Sabotage'),(3258,'Bottom Dollar Bounties'),(3095,'The Chop Shop'),(2944,'San Andreas Mercenaries'),(2802,'Los Santos Drug Wars'),(2699,'The Criminal Enterprises'),(2612,'GTA V 2612'),(2545,'The Contract'),(2372,'Los Santos Tuners'),(2189,'Cayo Perico Heist'),(2060,'Los Santos Summer Special'),(1604,'Arena War'),(1,'Base game without DLCs')]
def catalog():
 result=[{'id':'legacy-'+str(build),'label':'Legacy · '+str(build)+' · '+name,'gameBuild':build,'edition':'legacy','drawablesPerType':128,'streamSizeMB':512 if build>=2802 else 256}for build,name in BUILDS]
 result.insert(0,{'id':'enhanced-3889','label':'Enhanced · 3889 · The Kortz Center Heist','gameBuild':3889,'edition':'enhanced','drawablesPerType':128,'streamSizeMB':256})
 result.append({'id':'enhanced-1','label':'Enhanced · 1 · Base game without DLCs','gameBuild':1,'edition':'enhanced','drawablesPerType':128,'streamSizeMB':256})
 return result
def validate(settings):
 if not settings.get('profile'):return
 profile=next((p for p in catalog()if p['id']==settings['profile']),None)
 if profile is None or settings.get('gameBuild')!=profile['gameBuild']or settings.get('edition')!=profile['edition']:raise ValueError('Choose a supported FiveM version')
