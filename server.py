"""KesslurClothTool: an offline, loopback-only clothing workspace. Portable Windows build or Python 3.14 with bundled dependencies."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, unquote
import work_progress
from archives import MAX_FILE, MAX_FILE_GIB
import argparse, base64, hashlib, io, json, mimetypes, os, re, secrets, sys, threading, time, webbrowser, zipfile, shutil, tempfile, socket, errno

ROOT = Path(__file__).resolve().parent
APP_HOME=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else ROOT

def save_outfit_collage(png,open_viewer=True):
    if sys.platform != 'win32':
        raise ValueError('Saving to Pictures requires Windows.')
    import ctypes
    from uuid import UUID
    from PIL import Image

    with Image.open(io.BytesIO(png), formats=['PNG']) as image:
        if max(image.size) > 3840:
            raise ValueError('Outfit photo exceeds 3840 pixels per side.')
        image.verify()

    pictures_id=UUID('33E28130-4E1E-4676-835A-98395C3BC3BB')
    folder_id=(ctypes.c_ubyte*16).from_buffer_copy(pictures_id.bytes_le)
    folder=ctypes.c_wchar_p()
    result=ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0x8000, None, ctypes.byref(folder))
    try:
        if result or not folder.value:
            raise OSError('Windows could not locate the Pictures folder.')
        pictures=Path(folder.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(folder)

    name=f"Outfit-{time.strftime('%Y-%m-%d-%H%M%S')}-{secrets.token_hex(3)}.png"
    destination=pictures/name
    with destination.open('xb') as output:
        output.write(png)
    if not open_viewer:return {'path':str(destination)}
    try:
        os.startfile(destination)
    except OSError:
        return {'opened':False}
    return {'opened':True}

DATA = APP_HOME / 'workspace'
ASSETS = DATA / 'assets'
PROJECTS = DATA / 'projects'
MAX_BODY = 256 * 1024 * 1024
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.RLock()
ASSET_LOCK = threading.Lock()
MAX_UPLOAD = MAX_FILE
UPLOADS = {}
IMPORT_EVENTS = {}

class LocalServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR can bind multiple releases to the same address,
    # letting a browser reach an older copy even after a new one starts.
    allow_reuse_address=False
    request_queue_size=128
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

def create_server(port=None,preferred_port=8765):
    try:return LocalServer(('127.0.0.1',preferred_port if port is None else port),Handler)
    except OSError as error:
        if port is not None or (error.errno not in (errno.EADDRINUSE,errno.EACCES)and getattr(error,'winerror',None)not in (10048,10013)):raise
        return LocalServer(('127.0.0.1',0),Handler)

def import_records(entries,label):
    from pack_tools import loose_scope
    manifests=[name for name,_ in entries if Path(name).name.lower() in ('fxmanifest.lua','__resource.lua')]
    roots=sorted({Path(name).parent.as_posix() for name in manifests},key=len,reverse=True)
    records=[]
    for name,record in entries:
        record['sourcePath']=name
        for root in roots:
            if root=='.' or name.startswith(root+'/'):
                record['resourcePath']=name[len(root)+1:] if root!='.' else name
                record['resourceName']=Path(root).name if root!='.' else label
                break
        if 'resourceName' not in record and '/' in name:record['resourceName']=loose_scope(name)
        records.append(record)
    return {'assets':records,'resources':len(roots)}


def store_asset_file(name, source):
    with Path(source).open('rb') as stream:
        return store_asset_chunks(name,iter(lambda:stream.read(1024*1024),b''))

def store_asset_chunks(name, chunks, *, expected=None):
    digest=hashlib.sha256()
    size=0
    if expected and (ASSETS/expected).is_file():
        for chunk in chunks:
            digest.update(chunk)
            size+=len(chunk)
        if digest.hexdigest()!=expected:raise ValueError('Asset integrity check failed')
        return {'id':expected,'name':safe_name(name),'size':size}
    with tempfile.TemporaryDirectory(prefix='asset-stream-',dir=ASSETS)as folder:
        temporary=Path(folder)/'asset'
        with temporary.open('wb')as output:
            for chunk in chunks:
                digest.update(chunk)
                output.write(chunk)
                size+=len(chunk)
        identity=digest.hexdigest()
        if expected is not None and identity!=expected:raise ValueError('Asset integrity check failed')
        target=ASSETS/identity
        with ASSET_LOCK:
            if not target.exists():temporary.replace(target)
    return {'id':identity,'name':safe_name(name),'size':size}

def restore_project(source):
    with zipfile.ZipFile(source)as archive:
        from archives import MAX_TOTAL
        if len(archive.infolist())>100000:raise ValueError('The portable project contains more than 100,000 entries.')
        if sum(x.file_size for x in archive.infolist())>MAX_TOTAL:raise ValueError('The portable project expands past the 100 GiB restore limit.')
        if archive.getinfo('project.clothroom.json').file_size>64*1024**2:raise ValueError('Project manifest is too large')
        project=json.loads(archive.read('project.clothroom.json'))
        for a in {a['id']:a for a in project.get('assets',[])}.values():
            identity=a['id']
            if not re.fullmatch(r'[a-f0-9]{64}',identity):raise ValueError('Invalid asset ID')
            if archive.getinfo('assets/'+identity).file_size>MAX_UPLOAD:raise ValueError(f'An asset exceeds {MAX_FILE_GIB} GB')
            with archive.open('assets/'+identity) as stream:
                store_asset_chunks(a['name'],iter(lambda:stream.read(1024*1024),b''),expected=identity)
        return validate_project(project)

def store_asset(name, data):
    identity=hashlib.sha256(data).hexdigest()
    path=ASSETS/identity
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=ASSETS,delete=False)as output:output.write(data);temporary=Path(output.name)
        try:
            if not path.exists():
                try:os.replace(temporary,path)
                except PermissionError:
                    if not path.exists():raise
        finally:temporary.unlink(missing_ok=True)
    return {'id':identity,'name':safe_name(name),'size':len(data)}

def atomic_json(path, value, compact=False):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=None if compact else 2, separators=(',',':') if compact else None), encoding='utf-8')
    os.replace(tmp, path)

def remembered_workspace(preference):
    try:
        value = json.loads(preference.read_text(encoding='utf-8'))
        folder = Path(value)
        if folder.is_absolute() and folder.is_dir():
            return folder.resolve()
    except (OSError, ValueError, TypeError, RuntimeError):
        pass
    return None

def recent_project_paths():
    try:
        paths = json.loads((DATA / 'recent-project-files.json').read_text('utf-8'))
    except (OSError, ValueError):
        return []
    return [Path(path) for path in paths[:30] if isinstance(path, str)] if isinstance(paths, list) else []

def saved_project_files():
    candidates = recent_project_paths()
    for folder in (DATA, DATA.parent):
        try:
            candidates.extend(folder.glob('*.clothroom'))
        except OSError:
            pass
    files = {}
    for path in candidates:
        if not path.is_absolute() or path.suffix.lower() != '.clothroom':
            continue
        try:
            if not path.is_file():
                continue
            updated = path.stat().st_mtime
        except OSError:
            continue
        key = hashlib.sha256(os.fsencode(os.path.normcase(path))).hexdigest()
        files[key] = (path, updated)
    return files

def open_project_file(body):
    project = validate_project(body, allow_missing=True)
    workspace = project.pop('workspaceHint', None)
    pending = {record['id'] for record in project.get('assets', [])}
    if len(pending) >= 256:
        # On Windows the directory listing already includes file attributes.
        try:
            with os.scandir(ASSETS) as entries:
                for entry in entries:
                    if entry.name in pending and entry.is_file():
                        pending.remove(entry.name)
                        if not pending:
                            break
        except (FileNotFoundError, NotADirectoryError):
            pass
    # Check unresolved IDs by path to preserve filesystem case and link semantics.
    missing = {identity for identity in pending if not asset_location(identity).is_file()}
    if missing:
        location = f' ({workspace})' if isinstance(workspace, str) and workspace else ''
        raise ValueError(f'{len(missing)} project assets are missing from this workspace. Reopen KesslurClothTool and choose the original workspace{location}.')
    return project

def safe_name(value):
    return re.sub(r'[^a-zA-Z0-9_. ^-]', '_', str(value))[:150] or 'untitled'

def safe_relative(value):
    value = str(value).replace('\\', '/')
    bits = value.split('/')
    if not bits or any(x in ('', '.', '..') or ':' in x for x in bits) or value.startswith('/'):
        raise ValueError('Unsafe pack path')
    return '/'.join(bits)

def asset_location(identity):
    if not re.fullmatch(r'[a-f0-9]{64}', str(identity)):
        raise ValueError('Invalid asset ID')
    return ASSETS / identity

def asset_path(identity):
    path = asset_location(identity)
    if not path.is_file():
        raise ValueError('Asset was not found on this computer')
    return path

def project_path(identity):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', str(identity)):
        raise ValueError('Invalid project ID')
    return PROJECTS / (identity + '.json')

def asset_bytes(record):
    return asset_path(record['id']).read_bytes()

def validate_project(project,allow_missing=False):
    if not isinstance(project, dict) or project.get('format') != 'clothroom/1':
        raise ValueError('This is not a KesslurClothTool project')
    project_path(project.get('id', ''))
    if not isinstance(project.get('assets', []), list) or not isinstance(project.get('items', []), list):
        raise ValueError('Invalid project contents')
    ids = set()
    for record in project.get('assets', []):
        identity=record.get('id');location=asset_location(identity)
        if not(allow_missing is True or allow_missing and identity in allow_missing) and not location.is_file():raise ValueError('Asset was not found on this computer')
        if not isinstance(record.get('name'), str):
            raise ValueError('An asset needs a name')
        ids.add(record['id'])
    for item in project.get('items', []):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',str(item.get('id',''))):raise ValueError('Invalid clothing item ID')
        if not re.fullmatch(r'#[a-fA-F0-9]{6}',str(item.get('colour','#ffffff'))):raise ValueError('Invalid fabric colour')
        import math
        attachment=item.get('boneAttachment')
        if attachment is not None:
            if not isinstance(attachment,dict) or not isinstance(attachment.get('name'),str) or not 0<len(attachment['name'])<=128:
                raise ValueError('Invalid clothing attachment bone')
            matrix=attachment.get('inverse')
            if not isinstance(matrix,list) or len(matrix)!=16 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in matrix):
                raise ValueError('Invalid clothing attachment transform')
        fit=item.get('fit',{})
        for key,default in [('position',[0,0,0]),('rotation',[0,0,0]),('scale',[1,1,1])]:
            values=fit.get(key,default)
            if not isinstance(values,list)or len(values)!=3 or not all(isinstance(v,(int,float))and math.isfinite(v)for v in values):raise ValueError('Invalid fitting transform')
            if key=='scale'and any(v<=0 for v in values):raise ValueError('Scale must be greater than zero')
        for field in ('model', 'texture', 'nativeSource', 'nativeTarget','nativeTextureSource','thumbnail','clothSource'):
            if item.get(field) and item[field] not in ids:
                raise ValueError('An item refers to a missing asset')
    for tattoo in project.get('tattoos',[]):
        for field in ('image','rendered'):
            if tattoo.get(field)and tattoo[field]not in ids:raise ValueError('A tattoo refers to a missing image')
    for overlay in project.get('facialOverlays',[]):
        for field in ('source','image'):
            if overlay.get(field) and overlay[field] not in ids:raise ValueError('A facial overlay refers to a missing asset')
    if project.get('ped') and project['ped'] not in ids:
        raise ValueError('The character asset is missing')
    return project


def native_target(item,records,*,index=None):
    if item.get('forceNew'):return None
    replacing=bool(item.get('nativeTarget'))
    resource_item=item.get('targetIsResource')if replacing else item.get('isResourceItem')
    resource_name=item.get('targetResource')if replacing else item.get('sourceResource')
    if not resource_item and not resource_name:return None
    identity=item.get('nativeTarget')or item.get('nativeSource')
    name=item.get('targetName')if replacing else item.get('sourceName')
    if index is not None:return index.get((identity,resource_name,name or None))
    return next((a for a in records if a['id']==identity and(not name or a['name']==name)and a.get('resourceName')==resource_name),None)


def native_target_index(records):
    index={}
    for asset in records:
        if asset.get('resourcePath'):
            key=(asset['id'],asset.get('resourceName'))
            index.setdefault((*key,None),asset)
            index.setdefault((*key,asset['name']),asset)
    return index


def fivem_slots(project):
    import imported_drawables
    from pack_builder import collection_slots
    from pack_tools import classify,replacement_name
    assets=project['assets']
    index=native_target_index(assets)
    slots={}
    loose=[]
    existing=[]
    replace=project.get('buildSettings',{}).get('mode')=='replace-original'
    for item in project['items']:
        if not item.get('nativeSource'):continue
        if not replace:
            if not item.get('isPedBody'):loose.append(item)
            continue
        target=native_target(item,assets,index=index)
        if target:
            filename=Path(target['resourcePath'].replace('\\','/')).name
            existing.append((item,target))
        elif item.get('isPedBody'):
            continue
        else:
            filename=item.get('targetName') or item.get('sourceName')
            if not filename:continue
            filename=replacement_name(filename,item.get('gender') or project.get('gender','male'))
        info=classify({'name':filename})
        if info['kind']=='ydd' and info['drawable'] is not None:
            slots[item['id']]={'collection':info['collection'] or None,'drawable':info['drawable']}
    for (resource,collection,component),_,rows in imported_drawables.plans(assets,existing):
        if len(rows)<2:continue
        group=json.dumps(['imported',resource,collection,component])
        for position,(drawable,(_,item)) in enumerate(rows):
            slots[item['id']]={'collection':collection,'drawable':drawable,'group':group,'position':position,'imported':True}
    positions={}
    for collection,rows in collection_slots(project,loose,allow_unassigned=True):
        for gender,component,_,item,_,_,drawable in rows:
            group=f'{gender}:{component}'
            position=positions.get(group,0)
            positions[group]=position+1
            slots[item['id']]={'collection':collection,'drawable':position,'localDrawable':drawable,'group':group,'position':position,'continuous':True}
    return slots

def deployment_report(project,generated=None):
    from pack_tools import analyse
    names=[]
    if project.get('buildSettings',{}).get('mode')=='replace-original':
        try:
            catalog=json.loads((DATA/'stock'/'stock-catalog.json').read_text('utf-8'))
            names=[row['asset']['name'] for row in catalog.get('models',[])]
        except (OSError,ValueError,KeyError,TypeError):
            pass
    return analyse(project,asset_bytes,stock_names=names,generated=generated)

def bake_native_item(item,project,*,allow_unedited_path=False):
    from native_assets import bake_model, companion_textures, ordered_texture_variations
    records=project.get('assets',[])
    source=next((a for a in records if a['id']==item.get('nativeSource')and(not item.get('sourceName')or a['name']==item['sourceName'])and('sourceResource'not in item or a.get('resourceName')==item.get('sourceResource'))),None)
    if not source:raise ValueError('Native source model was not found')
    original=asset_path(source['id'])
    all_companions=[dict(a,path=str(asset_path(a['id'])))for a in companion_textures(source['name'],[a for a in records if a.get('resourceName')==source.get('resourceName')],True)]
    disabled=set(item.get('disabledVariations',[]))
    companions=ordered_texture_variations(item,[asset for asset in all_companions if asset['id'] not in disabled])
    active=item.get('nativeTextureSource')
    slot=item.get('nativeTextureSlot')
    if type(slot) is not int or not 0<=slot<len(companions) or companions[slot]['id']!=active:
        slot=next((index for index,asset in enumerate(companions) if asset['id']==active),0)
    appearances=item.get('textureVariations',{})
    stamp=hashlib.sha256(json.dumps([item,[(a['id'],a['name'])for a in all_companions]],sort_keys=True).encode()).hexdigest()
    cache=DATA/'native-builds'/stamp
    gender=item.get('gender')or project.get('gender','male')
    component=item.get('component')
    fit=item.get('fit',{})
    geometry_changed=bool(item.get('meshEdits'))or any(list(fit.get(key,default))!=default for key,default in (
        ('position',[0,0,0]),('rotation',[0,0,0]),('scale',[1,1,1])))
    if geometry_changed:
        model,_=bake_model(original,source['name'],cache/'model',gender,all_companions,item.get('meshEdits'),fit,component=component)
    else:
        model=original if allow_unedited_path else original.read_bytes()
    textures={}
    for index,companion in enumerate(companions):
        if index==slot:
            appearance={'texture':item.get('texture'),'colour':item.get('colour','#ffffff')}
        else:
            appearance=appearances.get(companion['name'],appearances.get(companion['id'],{}))
        image=asset_path(appearance['texture'])if appearance.get('texture')else None
        tint=appearance.get('colour','#ffffff')
        if image or tint.lower()!='#ffffff':
            _,changed=bake_model(original,source['name'],cache/str(index),gender,[companion],None,{},image,tint,component=component)
            if companion['id'] in changed:
                textures[(companion['id'],companion['name'])]=changed[companion['id']]
    return model,textures

def portable_compression(path, name):
    from build_services import NATIVE_STREAM_TYPES,archive_compression
    if Path(name).suffix.lower() in NATIVE_STREAM_TYPES:
        with path.open('rb') as source:
            return archive_compression(name,source.read(4))
    return archive_compression(name,b'')


def drawable_export_name(name, number, component):
    if number is None:
        return name
    prefix, separator, leaf = name.rpartition('^')
    match = re.match(r'^(?:p_)?[a-z]+_(?:diff_)?(\d+)(?=[_.])', leaf, re.I)
    if match:
        start, end = match.span(1)
        return prefix+separator+leaf[:start]+str(number).zfill(end-start)+leaf[end:]
    ext = Path(leaf).suffix
    if ext.lower()=='.ytd':
        return f'{prefix}{separator}{component}_diff_{number:03d}_a_uni{ext}'
    suffix = '' if component.startswith('p_') else '_u'
    return f'{prefix}{separator}{component}_{number:03d}{suffix}{ext}'


def write_clothing_zip(project, items, destination, *, outfit=False, drawable_numbers=None):
    from native_assets import companion_textures

    drawable_numbers = drawable_numbers or {}
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for index, item in enumerate(items, 1):
            work_progress.update('Packing '+item['name'], index-1, len(items))
            source = next((a for a in project['assets'] if a['id']==item.get('nativeSource')
                           and (not item.get('sourceName') or a['name']==item['sourceName'])
                           and ('sourceResource' not in item or a.get('resourceName')==item.get('sourceResource'))), None)
            if not source or Path(source['name']).suffix.lower()!='.ydd':
                raise ValueError('Convert '+item['name']+' to GTA clothing before exporting.')
            folder = f'{index:02d} - {safe_name(item["name"]).rstrip(". ")}/' if outfit else ''
            model, textures = bake_native_item(item, project, allow_unedited_path=True)
            number = drawable_numbers.get(item['id'])
            component = item.get('component') or 'jbib'
            name = folder+safe_name(drawable_export_name(source['name'],number,component))
            if isinstance(model, Path):archive.write(model, name)
            else:archive.writestr(name, model)
            records = [a for a in project['assets'] if a.get('resourceName')==source.get('resourceName')]
            disabled = set(item.get('disabledVariations', []))
            for asset in companion_textures(source['name'], records, True):
                name = folder+safe_name(drawable_export_name(asset['name'],number,component))
                if asset['id'] in disabled or name in archive.NameToInfo:continue
                key=(asset['id'],asset['name'])
                if key in textures:archive.writestr(name, textures[key])
                else:archive.write(asset_path(asset['id']), name)
            if item.get('clothSource'):
                cloth = next(a for a in project['assets'] if a['id']==item['clothSource'])
                archive.write(asset_path(cloth['id']), folder+safe_name(drawable_export_name(cloth['name'],number,component)))


def make_export(project, game=False, output_path=None):
    validate_project(project)
    output = output_path or io.BytesIO()
    assets = project.get('assets', [])
    # Most pack data is already compressed by GTA's texture and model formats.
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        archive.writestr('project.clothroom.json', json.dumps(project, indent=2))
        if not game:
            portable_assets=list({a['id']:a for a in assets}.values())
            for index,a in enumerate(portable_assets):
                source=asset_path(a['id'])
                archive.write(source, 'assets/' + a['id'], compress_type=portable_compression(source,a['name']))
                work_progress.update('Packing project assets',index+1,len(portable_assets))
            archive.writestr('README.txt', 'Open KesslurClothTool and use Import archives to restore this portable project.\nYour project and its assets are included so you can continue editing.\n')
        else:
            from build_services import archive_compression
            from native_assets import clothing_info
            def texture_key(asset):
                info=clothing_info(asset['name'])
                return asset.get('resourceName'),info['prefix'].casefold(),info['component'],info['number']
            variant_ids={}
            for asset in assets:
                if asset['name'].lower().endswith('.ytd'):
                    variant_ids.setdefault(texture_key(asset),[]).append(asset['id'])
            for item in project.get('items',[]):
                if item.get('reserveDrawable') and project.get('buildSettings',{}).get('mode')!='replace-original':continue
                if not item.get('nativeSource') or not item.get('sourceName'):continue
                key=texture_key({'name':item['sourceName'],'resourceName':item.get('sourceResource')})
                disabled=set(item.get('disabledVariations',[]))
                count=sum(identity not in disabled for identity in variant_ids.get(key,()))
                if count>26:raise ValueError(f"{item['name']} has {count} / 26 texture variations. Remove {count-26} before exporting.")
            native = [a for a in assets if a.get('resourcePath')]
            native_index=native_target_index(native)
            replace=project.get('buildSettings',{}).get('mode')=='replace-original'
            patches={}
            loose=[]
            existing=[]
            merged_resources=set()
            for item_index,item in enumerate(project.get('items',[])):
                work_progress.update('Preparing clothing for export',item_index, max(1,len(project['items']))*5)
                fit=item.get('fit',{})
                modified=bool(item.get('textureSlotOrder') or item.get('textureVariations')or item.get('colour','#ffffff').lower()!='#ffffff'or item.get('texture')or item.get('meshEdits')or fit.get('position',[0,0,0])!=[0,0,0]or fit.get('rotation',[0,0,0])!=[0,0,0]or fit.get('scale',[1,1,1])!=[1,1,1])
                source=item.get('nativeSource');target_record=native_target(item,native,index=native_index);target=item.get('nativeTarget')or source
                if source and not replace and not item.get('isPedBody'):
                    loose.append(item)
                    source_record=native_index.get((source,item.get('sourceResource'),item.get('sourceName') or None))
                    for record in (source_record,target_record):
                        if record:merged_resources.add(record.get('resourceName'))
                    continue
                if source and target_record is not None:existing.append((item,target_record))
                if source and target_record is None and not item.get('isPedBody'):loose.append(item)
                modified=modified or target!=source or bool(item.get('nativeRevision'))
                if source and modified and target_record is not None:
                    model,textures=bake_native_item(item,project);patches[(target_record.get('resourceName'),target_record['resourcePath'])]=model
                    if target!=source or item.get('nativeRevision') or item.get('textureSlotOrder'):
                        from native_assets import companion_textures,ordered_texture_variations
                        original=target_record;replacement=next(a for a in assets if a['id']==source and a.get('resourceName')==item.get('sourceResource')and(not item.get('sourceName')or a['name']==item['sourceName']))
                        old_textures=companion_textures(original['name'],[a for a in assets if a.get('resourceName')==original.get('resourceName')],True);new_textures=companion_textures(replacement['name'],[a for a in assets if a.get('resourceName')==replacement.get('resourceName')],True)
                        if item.get('textureSlotOrder'):
                            new_textures=ordered_texture_variations(item,new_textures)
                        for index,old in enumerate(old_textures):
                            new=new_textures[index] if item.get('textureSlotOrder') and index<len(new_textures) else next((a for a in new_textures if a['name']==old['name']),new_textures[min(index,len(new_textures)-1)]if new_textures else None)
                            if new:patches[(old.get('resourceName'),old['resourcePath'])]=textures.get((new['id'],new['name']))or asset_bytes(new)
                    else:
                        for record in native:
                            key=(record['id'],record['name'])
                            if key in textures and record.get('resourceName')==target_record.get('resourceName'):patches[(record.get('resourceName'),record['resourcePath'])]=textures[key]
            if merged_resources:
                native=[record for record in native if record.get('resourceName') not in merged_resources]
            moved_paths,moved_slots={},{}
            if any('importedDrawableOrder' in item for item,_ in existing):
                import imported_drawables
                cache=DATA/'pack-builds'/project['id']
                cache.mkdir(parents=True,exist_ok=True)
                moved_paths,metadata_patches,moved_slots=imported_drawables.export_changes(native,existing,asset_bytes,cache)
                patches.update(metadata_patches)
            generated_names=[];generated={}
            if loose:
                from pack_builder import build_collections,build_replacements
                builder=build_replacements if project.get('buildSettings',{}).get('mode')=='replace-original'else build_collections
                with work_progress.phase(20,75):generated,generated_names=builder(project,loose,asset_path,bake_native_item,DATA/'pack-builds'/project['id'])
                for path,data in generated.items():
                    if path!='clothing-catalog.json':archive.writestr(path,data,compress_type=archive_compression(path,data[:4]))
            if project.get('customPed'):
                import custom_peds
                ped_files,ped_names=custom_peds.build(project,asset_path,DATA)
                for path,data in ped_files.items():archive.writestr(path,data)
                generated_names=ped_names+generated_names
            if project.get('facialOverlays'):
                import overlay_tools
                overlay_files,overlay_names=overlay_tools.build(project,asset_path,DATA/'pack-builds'/project['id'])
                for path,data in overlay_files.items():archive.writestr(path,data)
                generated_names+=overlay_names
            if project.get('tattoos'):
                import tattoo_tools
                tattoo_files,tattoo_names=tattoo_tools.build(project,asset_path,DATA/'pack-builds'/project['id'])
                for path,data in tattoo_files.items():archive.writestr(path,data)
                generated_names+=tattoo_names
            if not native and not loose and not project.get('tattoos')and not project.get('customPed')and not project.get('facialOverlays'):raise ValueError('Add native YDD clothing and its YTD textures, or import an existing FiveM resource first')
            resource = safe_name(project.get('name', 'clothing')).replace(' ', '_')
            groups = {}
            for a in native:
                name=safe_name(a.get('resourceName') or resource).replace(' ', '_')
                if name.lower()=='clothroom_inspector':raise ValueError('The imported resource name conflicts with clothroom_inspector. Rename that resource folder before importing.')
                groups.setdefault(name, []).append(a)
            for name, records in groups.items():
                if not any(a['resourcePath'].lower()in('fxmanifest.lua','__resource.lua') for a in records):raise ValueError('Missing manifest in resource '+name)
            from pack_tools import resource_order
            ordered_resources,external_dependencies=resource_order(groups,asset_bytes)
            import pack_catalog,pack_footwear
            menu_catalog,menu_outfits=pack_catalog.create(project,generated,moved_slots)
            footwear_files,footwear_names=pack_footwear.build(
                project,menu_catalog,menu_outfits,ordered_resources+generated_names,DATA/'pack-builds'/project['id'])
            for path,data in footwear_files.items():
                archive.writestr(path,data,compress_type=archive_compression(path,data[:4]))
            generated.update(footwear_files)
            generated_names+=footwear_names
            if 'clothing-catalog.json' in generated:
                addon_catalog=json.loads(generated['clothing-catalog.json'])
                footwear_by_id={entry['id']:entry['integratedFootwear'] for entry in menu_catalog if 'integratedFootwear' in entry}
                for entry in addon_catalog:
                    if entry['id'] in footwear_by_id:entry['integratedFootwear']=footwear_by_id[entry['id']]
                archive.writestr('clothing-catalog.json',json.dumps(addon_catalog,indent=2))
            archive.writestr('pack-report.json',json.dumps(deployment_report(project,generated),indent=2))
            archive.writestr('load-order.cfg','\n'.join('ensure '+name for name in ordered_resources+generated_names+['clothroom_inspector'])+'\n')
            archive.writestr('external-dependencies.txt','\n'.join(external_dependencies))
            work_progress.update('Packing resource files',75,100);packed_count=0
            seen = set()
            for a in native:
                relative = safe_relative(moved_paths.get((a.get('resourceName'),a['resourcePath']),a['resourcePath']))
                resource = safe_name(a.get('resourceName') or safe_name(project.get('name', 'clothing')).replace(' ', '_')).replace(' ', '_')
                key=(resource+'/'+relative).lower()
                if key in seen:
                    raise ValueError('Duplicate resource path: ' + relative)
                seen.add(key)
                patch=patches.get((a.get('resourceName'),a['resourcePath']))
                if patch is not None:archive.writestr(resource + '/' + relative,patch,compress_type=archive_compression(relative,patch[:4]))
                else:
                    source=asset_path(a['id'])
                    archive.write(source,resource + '/' + relative,compress_type=portable_compression(source,relative))
                packed_count+=1;work_progress.update('Packing resource files',75+24*packed_count/max(1,len(native)),100)
            inspector=ROOT/'fivem'/'clothroom_inspector'
            items_by_id={item['id']:item for item in project['items']}
            for entry in menu_catalog:
                item=items_by_id.get(entry.get('id'))
                if item and item.get('thumbnail'):
                    filename='thumbnails/'+item['thumbnail']+'.png';entry['thumbnail']=filename
            for filename in sorted({entry['thumbnail']for entry in menu_catalog if entry.get('thumbnail')}):archive.write(asset_path(Path(filename).stem),'clothroom_inspector/'+filename)
            tattoo_catalog=[]
            if project.get('tattoos'):tattoo_catalog=json.loads(next(v for k,v in tattoo_files.items()if k.endswith('/tattoos.json')))
            for file in inspector.rglob('*'):
                if file.is_file():
                    payload={'catalog.json':menu_catalog,'outfits.json':menu_outfits,'tattoos.json':tattoo_catalog}.get(file.name)
                    archive.writestr('clothroom_inspector/'+file.relative_to(inspector).as_posix(),json.dumps(payload).encode()if payload is not None else file.read_bytes())
            footwear_note=(
                '\nPants with built-in boots equip invisible footwear automatically when the generated footwear resources are running.\n'
                'Use the supplied load-order.cfg with your usual clothing menu. Changing out of the pants restores your previous shoes if the automatic footwear is still equipped.\n'
            ) if footwear_names else ''
            archive.writestr('INSTALL.txt', 'Copy the resource folders to your FiveM server resources.\nInstall requirements listed in external-dependencies.txt first.\nAdd these lines to server.cfg (also supplied in load-order.cfg):\n' + '\n'.join('ensure '+name for name in ordered_resources+generated_names) + '\nensure clothroom_inspector\n\nOpen the dressing room with /clothroom.\nCommands: /ctped male or female; /ctwear slot drawable texture [collection]; /ctprop slot drawable texture; /ctemote idle|walk|wave|dance|handsup; /ctclear\n\nEdits to native YDD clothing are compiled for the affected models and diffuse YTD variations. Imported resource metadata and untouched files are preserved. GLB/OBJ-only edits require separate native conversion. Test the result inside FiveM.\n'+footwear_note)
    return output_path if output_path else output.getvalue()

APP_VERSION = (ROOT / 'VERSION').read_text(encoding='ascii').strip()

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    timeout=30
    server_version = 'KesslurClothTool/'+APP_VERSION
    def log_message(self, fmt, *args):
        if args and str(args[1] if len(args)>1 else '') not in ('200','304'):
            super().log_message(fmt, *args)
    def handle_one_request(self):
        try:
            super().handle_one_request()
        except ConnectionError:
            # Cancelling an upload or closing the app can disconnect while
            # we read the next request or return an error to the old tab.
            self.close_connection=True
    def send(self, data, kind='application/json', status=200, filename=None, etag=None, basis_worker=False):
        work_progress.finish()
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        if etag and self.headers.get('If-None-Match')==etag:status=304;data=b''
        self.send_response(status)
        if etag:self.send_header('ETag',etag)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'private, no-cache'if etag else'no-store')
        policy = "default-src 'self'; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self' blob: data:; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        if basis_worker:
            # Emscripten generates its JavaScript bindings inside this worker.
            policy = "default-src 'none'; script-src 'self' 'unsafe-eval'; frame-ancestors 'none'"
        self.send_header('Content-Security-Policy', policy)
        if filename:
            self.send_header('Content-Disposition', 'attachment; filename="' + safe_name(filename) + '"')
        self.end_headers()
        self.wfile.write(data)
    def trusted(self):
        host = self.headers.get('Host', '')
        return host in ('127.0.0.1:' + str(self.server.server_port), 'localhost:' + str(self.server.server_port))
    def send_file(self,path,kind='application/octet-stream',filename=None,immutable=False,extra_headers=None):
        import reliability
        if any(path.is_relative_to(DATA/name)for name in reliability.CACHES):
            try:path.touch()
            except OSError:pass
        work_progress.finish()
        self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(path.stat().st_size));self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','private, max-age=31536000, immutable'if immutable else'no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self' blob: data:; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        if filename:self.send_header('Content-Disposition','attachment; filename="'+safe_name(filename)+'"')
        for key,value in (extra_headers or {}).items():self.send_header(key,value)
        self.end_headers()
        with path.open('rb')as stream:shutil.copyfileobj(stream,self.wfile,1024*1024)
    def native_preview(self,body):
        from native_assets import preview_model,clothing_info
        source=asset_path(body['id']);gender=body.get('gender','male')
        with source.open('rb')as native_file:header=native_file.read(8)
        # The native bridge detects Legacy and Enhanced headers independently.
        if gender not in ('male','female'):raise ValueError('Unknown character')
        from native_assets import companion_textures
        variant=body.get('variation')
        if variant and not re.fullmatch(r'[a-f0-9]{64}',str(variant)):raise ValueError('Invalid texture variation')
        name=body.get('name','clothing.ydd')
        records=body.get('assets',[])
        if 'resource' in body:
            resource=body.get('resource') or None
            records=[record for record in records if (record.get('resourceName') or None)==resource]
        selected=next((a for a in records if a['id']==variant and a['name'].casefold().endswith('.ytd')),None) if variant else None
        textures=[selected] if selected else companion_textures(name,records)
        if not textures:
            # Packs can start with a later authored letter while the studio labels its first variation Slot A.
            textures=companion_textures(name,records,all_variants=True)[:1]
        companions=[(a['name'],asset_path(a['id'])) for a in textures]
        source_key=hashlib.sha256((body.get('name','')+str(body.get('resource',''))).encode()).hexdigest()[:16]
        cache=DATA/'native-cache'/('v2-'+body['id']+'-'+gender+'-'+source_key+'-'+str(variant or'default'))
        lod=body.get('lod','High')
        if lod not in ('High','Medium','Low','VeryLow'):raise ValueError('Unknown LOD')
        cloth=None
        cloth_id=body.get('cloth')
        if not cloth_id:
            candidates=[a for a in records if a['name'].lower().endswith('.yld')]
            stem=Path(body.get('name','')).stem.casefold()
            chosen=next((a for a in candidates if Path(a['name']).stem.casefold()==stem),None)
            if chosen:cloth_id=chosen['id']
        if cloth_id:
            import cloth_physics
            cloth=cloth_physics.decode(asset_path(cloth_id),DATA/'cloth-cache'/cloth_id,body.get('name'))
        ped_data=None
        if body.get('ped'):
            ped_file=asset_path(body['ped'])
            with ped_file.open('rb') as stream:
                is_native=stream.read(1)==b'{'
                stream.seek(0)
                candidate=json.load(stream) if is_native else {}
            if candidate.get('format')=='clothroom-native/1':ped_data=candidate
        expression_records=[a for a in body.get('assets',[])if a.get('resourceName')==body.get('resource')and a['name'].lower().endswith(('.meta','.ymt'))]if clothing_info(body.get('name',''))['component']=='feet'else[]
        signature_parts=[27,body.get('name'),[(name,str(file.name))for name,file in companions],lod,cloth_id,body.get('ped'),512 if body.get('thumbnail') else False,bool(body.get('materialsOnly'))and not body.get('asPed')]
        if clothing_info(body.get('name',''))['component']=='berd':signature_parts.append('beard-cutout-v1')
        if clothing_info(body.get('name',''))['component']=='decl':signature_parts.append('ped-decal-opacity-v2')
        preview_name=body.get('name') or 'clothing.ydd'
        component=body.get('component')
        if component in ('p_head','p_eyes','p_ears','p_lwrist','p_rwrist') and clothing_info(preview_name)['component']!=component:
            preview_name=component+'_000.ydd'
            signature_parts.append(preview_name)
        if expression_records:signature_parts.append(['expressions-v2',[(a['id'],a['name'])for a in expression_records]])
        signature=hashlib.sha256(json.dumps(signature_parts).encode()).hexdigest()
        from native_assets import cache_lock
        import preview_packet
        cache_only=body.get('cacheOnly') is True
        binary=cache_only or preview_packet.MIME in self.headers.get('Accept','')
        with cache_lock(cache):
            timings=None
            result_file=cache/('preview-'+signature+'.json');packed_file=cache/('packed-v2-'+signature+('-ped'if body.get('asPed')else'')+'.bin')
            if binary and preview_packet.cached_textures_available(packed_file,ASSETS):
                if cache_only:return self.send({'ready':True})
                return self.send_file(packed_file,preview_packet.MIME)
            if result_file.is_file():
                result_file.touch()
                if not binary and not body.get('asPed'):return self.send_file(result_file,'application/json')
                result=json.loads(result_file.read_text('utf-8'))
            else:
                timings={} if binary and body.get('thumbnail') else None
                result=preview_model(source,cache,gender,companions,preview_name,lod,cloth,ped_data,512 if body.get('thumbnail')else 2048,bool(body.get('materialsOnly'))and not body.get('asPed'),typed=binary,content_digest=source.name,timings=timings)
                if expression_records:
                    import render_expressions
                    result['renderExpressions']=render_expressions.resolve(body.get('name',''),gender,body.get('resource'),expression_records,asset_path,DATA/'expression-cache')
                cache.mkdir(parents=True,exist_ok=True)
                if not binary:atomic_json(result_file,result,compact=True)
            if body.get('asPed'):result['animations']=json.loads((__import__('native_assets').DEFAULTS/gender/'character.json').read_text('utf-8')).get('animations',[])
            if binary:
                packed_at=time.perf_counter()
                preview_packet.atomic_bytes(packed_file,preview_packet.encode(result,store_asset))
                headers=None
                if timings:
                    timings['packet']=(time.perf_counter()-packed_at)*1000
                    headers={'Server-Timing':', '.join(f'{name};dur={duration:.2f}' for name,duration in timings.items())}
                if cache_only:return self.send({'ready':True})
                return self.send_file(packed_file,preview_packet.MIME,extra_headers=headers)
        return self.send(result)
    def do_GET(self):
        if not self.trusted():
            return self.send({'error':'Invalid host'}, status=403)
        path = unquote(urlsplit(self.path).path)
        try:
            if path.startswith('/api/work-progress/'):
                return self.send(work_progress.get(path.rsplit('/',1)[1]))
            if path.startswith('/api/preview-assets/'):
                import preview_packet
                identity=path.rsplit('/',1)[1];source=asset_path(identity);target=DATA/'preview-packets'/('v2-'+identity+'.bin')
                from native_assets import cache_lock
                with cache_lock(target):
                    if not preview_packet.cached_textures_available(target,ASSETS):preview_packet.atomic_bytes(target,preview_packet.encode(json.loads(source.read_text('utf-8')),store_asset))
                return self.send_file(target,preview_packet.MIME,immutable=True)
            if path in ('/api/game-lighting-reference','/api/game-lighting-reference/morning'):
                import game_lighting
                return self.send(game_lighting.reference(DATA,10 if path.endswith('/morning') else 12))
            if path == '/api/export-profiles':
                import export_profiles
                return self.send(export_profiles.catalog())
            if path == '/api/startup-project' and getattr(self.server,'startup_project',None) is not None:
                if urlsplit(self.path).query=='with-path=1':
                    return self.send({'project':self.server.startup_project,'path':self.server.startup_project_path})
                return self.send(self.server.startup_project)
            if path == '/api/session':
                return self.send({'token':TOKEN, 'storage':str(DATA), 'version':APP_VERSION})
            if path in ('/api/app-health','/api/efficiency-settings','/api/import-decisions'):
                import reliability
                return self.send(reliability.health(DATA) if path.endswith('app-health') else reliability.settings(DATA) if path.endswith('efficiency-settings') else reliability.read(DATA/'import-decisions.json'))
            if path.startswith('/api/recovery/'):
                import reliability
                identity=path.rsplit('/',1)[1];file=reliability.recovery(DATA,identity);saved=project_path(identity)
                import project_history
                if not saved.is_file():return self.send({})
                base=project_history.signature(json.loads(saved.read_text('utf-8')));result=reliability.read(file)
                return self.send({**result,'base':base} if result.get('base')==base and file.stat().st_mtime_ns>saved.stat().st_mtime_ns else {'base':base})
            if path == '/api/overlay-catalog':
                import overlay_tools
                return self.send([{'id':entry['id'],'name':entry['asset']['name']}for entry in overlay_tools.catalog(DATA)])
            if path == '/api/workspace-preferences':
                file=DATA/'workspace-preferences.json'
                return self.send(json.loads(file.read_text('utf-8'))if file.is_file()else{})
            if path == '/api/stock-catalog':
                import stock_assets
                result=stock_assets.listing()
                return self.send(result)
            if path.startswith('/api/history/'):
                import project_history
                identity=path.rsplit('/',1)[1];project_path(identity)
                return self.send(project_history.listing(DATA,identity))
            if path=='/api/dressing-room':
                from native_assets import DEFAULTS,cache_lock,dressing_room
                with cache_lock(DEFAULTS.parent/'michael-room'):source=dressing_room()
                record=store_asset_file('michael-room.json',source)
                return self.send(record)
            if path=='/api/stock-thumbnail-cache':
                file=DATA/'stock-thumbnails.json'
                records=json.loads(file.read_text('utf-8'))if file.is_file()else{}
                version=int(__import__('urllib.parse',fromlist=['parse_qs']).parse_qs(urlsplit(self.path).query).get('version',['0'])[0])
                return self.send({key:value for key,value in records.items()if value.get('version',0)==version and asset_path(value['id']).is_file()})
            if path.startswith('/api/wardrobe-options/'):
                from native_assets import body_options
                from stock_assets import heritage_face_visible,picker_catalog
                gender,component=path.split('/')[-2:]
                work_progress.begin(self.headers.get('X-Work-Id'))
                work_progress.update('Loading GTA wardrobe',0,1)
                catalog=body_options(gender,picker_catalog(gender,component))
                result={part:[option for option in catalog[part] if option['lod'] and option['texturesUsable'] and (part!='head' or not option['base'] or heritage_face_visible(gender,option['value']))]
                        for part in ({component,'head'} if component=='hair' else {component})}
                work_progress.finish()
                return self.send(result)
            if path.startswith('/api/body-options/'):
                from native_assets import body_options
                from stock_assets import startup_catalog
                subset=startup_catalog() if urlsplit(self.path).query=='startup=1' else None
                catalog=body_options(path.rsplit('/',1)[1],subset)
                return self.send({part:[option for option in options if option['lod'] and option['texturesUsable']] for part,options in catalog.items()})
            if path.startswith('/api/character-animations/'):
                gender=path.rsplit('/',1)[1]
                if gender not in ('male','female'):raise ValueError('Unknown character')
                from native_assets import character_animations
                return self.send(character_animations(gender))
            if path=='/api/animation-catalog':
                import animations
                return self.send(animations.catalog())
            if path=='/api/appearance-defaults':
                from native_assets import appearance_defaults
                return self.send(appearance_defaults(prepare=urlsplit(self.path).query=='prepare=1'))
            if path.startswith('/api/body-catalog/'):
                from native_assets import body_catalog
                catalog=body_catalog(path.rsplit('/',1)[1])
                return self.send(catalog)
            if path.startswith('/api/default-character/'):
                gender=path.rsplit('/',1)[1]
                if gender not in ('male','female'):raise ValueError('Unknown character')
                from native_assets import DEFAULTS,ensure_defaults
                ensure_defaults(gender)
                source=DEFAULTS/gender/'character.json'
                if not source.is_file():raise ValueError('Default GTA character has not been extracted on this computer')
                return self.send(store_asset('mp_'+('m' if gender=='male' else 'f')+'_freemode_01.native.json',source.read_bytes()))
            if path.startswith('/api/default-clothing/'):
                gender=path.rsplit('/',1)[1]
                if gender not in ('male','female'):raise ValueError('Unknown character')
                from native_assets import DEFAULTS,ensure_defaults
                ensure_defaults(gender)
                folder=DEFAULTS/gender
                result=[]
                for component in ('jbib','lowr','feet'):
                    candidates=sorted(p for p in folder.glob(component+'_000_*.ydd') if '_1.ydd'not in p.name)
                    if candidates:
                        model=store_asset(candidates[0].name,candidates[0].read_bytes())
                        textures=[store_asset(p.name,p.read_bytes())for p in folder.glob(component+'_diff_000_*.ytd')]
                        result.append({'component':component,'model':model,'textures':textures})
                return self.send(result)
            if path == '/api/projects':
                result=[]
                for p in PROJECTS.glob('*.json'):
                    if p.name.endswith('.backup.json'):continue
                    try:
                        project=json.loads(p.read_text('utf-8'))
                        result.append({'id':project['id'],'name':project['name'],'updated':p.stat().st_mtime})
                    except (ValueError,KeyError): pass
                return self.send(sorted(result,key=lambda p:p['updated'],reverse=True))
            if path.startswith('/api/projects/'):
                p=project_path(path.rsplit('/',1)[1])
                return self.send(p.read_bytes())
            if path.startswith('/assets/'):
                identity = path.split('/')[2]
                p=asset_path(identity)
                mime=mimetypes.guess_type(path)[0] or 'application/octet-stream'
                return self.send_file(p,mime,immutable=True)
            if path.startswith('/api/gta6-map/'):
                from gta6_import import MAP_URI, texture_png
                match=MAP_URI.fullmatch(path.rsplit('/',1)[-1])
                if not match:return self.send({'error':'Invalid GTA VI texture reference'},status=404)
                identity,usage=match.groups()
                etag=f'"gta6-1-{identity}-{usage}"'
                if self.headers.get('If-None-Match')==etag:return self.send(b'', 'image/png', etag=etag)
                return self.send(texture_png(asset_path(identity),usage),'image/png',etag=etag)
            p = ROOT / ('app/index.html' if path=='/' else path.lstrip('/'))
            p = p.resolve()
            allowed = any(p.is_relative_to(ROOT / d) for d in ('app','vendor','fivem'))
            if not allowed or not p.is_file(): return self.send({'error':'Not found'},status=404)
            kind=mimetypes.guess_type(str(p))[0] or 'application/octet-stream'
            if p.suffix=='.js':kind='text/javascript'
            data=p.read_bytes()
            if p==(ROOT/'app/index.html').resolve() and not (DATA/'welcome-shown').exists():
                data=data.replace(b'<dialog id="help-dialog"',b'<dialog id="help-dialog" data-first-launch',1)
            etag='\"'+hashlib.sha256(data).hexdigest()+'\"'if p.suffix in ('.js','.css','.gif','.png','.svg','.woff2')else None
            basis_worker = p == (ROOT/'vendor/addons/libs/basis/ktx2-worker.js').resolve()
            return self.send(data,kind,etag=etag,basis_worker=basis_worker)
        except (ValueError,FileNotFoundError) as e:
            return self.send({'error':str(e)},status=404)
    def do_POST(self):
        if not self.trusted() or self.headers.get('X-Clothroom-Token') != TOKEN:
            self.close_connection=True
            return self.send({'error':'Request not authorized'},status=403)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length < 1 or length > MAX_BODY:
                self.close_connection=True
                return self.send({'error':'Request exceeds 256 MB limit'},status=413)
            path=urlsplit(self.path).path
            work_progress.begin(self.headers.get('X-Work-Id'))
            if path=='/api/outfit-collage':
                if length>64*1024**2:
                    self.close_connection=True
                    return self.send({'error':'Outfit collage is too large'},status=413)
                png=self.rfile.read(length)
                if len(png)!=length:raise ValueError('Outfit collage is incomplete.')
                return self.send(save_outfit_collage(png,open_viewer=urlsplit(self.path).query!='open=0'))
            if path=='/api/thumbnail-cache-png':
                import thumbnail_cache
                if length>thumbnail_cache.MAX_PNG_BYTES:
                    self.close_connection=True
                    return self.send({'error':'Thumbnail too large'},status=413)
                png=self.rfile.read(length)
                if len(png)!=length:raise ValueError('Thumbnail is incomplete')
                return self.send(thumbnail_cache.save_png(DATA,self.headers.get('X-Clothroom-Thumbnail'),png,store_asset))
            if path=='/api/upload-chunk-binary':
                if length>4*1024**2:
                    self.close_connection=True
                    return self.send({'error':'Upload chunks must be at most 4 MiB'},status=413)
                chunk=self.rfile.read(length)
                if len(chunk)!=length:raise ValueError('Upload chunk is incomplete')
                body={'upload':self.headers.get('X-Clothroom-Upload'),
                      'offset':int(self.headers.get('X-Clothroom-Offset','-1'))}
            else:
                body=json.loads(self.rfile.read(length))
            if path=='/api/fivem-slots':return self.send(fivem_slots(body))
            if path=='/api/native-preview':return self.native_preview(body)
            if path=='/api/thumbnail-cache':
                import thumbnail_cache
                return self.send(thumbnail_cache.request(DATA,body,asset_path,store_asset))
            if path=='/api/opposite-gender-fit':
                import gender_fit
                component=body.get('component')
                if component in ('jbib','hand','accs','task','lowr','berd') and body.get('model'):
                    from model_tools import legwear_transfer,mask_transfer,torso_transfer
                    from native_assets import bake_model
                    source=asset_path(body['model'])
                    source_gender,target_gender=body.get('from'),body.get('to')
                    if (source_gender,target_gender) not in (('male','female'),('female','male')):
                        raise ValueError('Choose the opposite freemode character')
                    companions=[{'id':row['id'],'name':safe_name(row['name']),'path':str(asset_path(row['id']))}
                                for row in body.get('textures',[])[:26]]
                    try:
                        fit=body.get('fit') or {}
                        if component=='berd':
                            head_fit=gender_fit.opposite_fit(body)
                            deform=mask_transfer(source_gender,target_gender,head_fit,fit) if head_fit else None
                        elif component=='lowr':
                            deform=legwear_transfer(source_gender,target_gender)
                        else:
                            deform=torso_transfer(source_gender,target_gender,layered=component!='jbib')
                        if deform is None:return self.send({'fit':gender_fit.opposite_fit(body)})
                        with tempfile.TemporaryDirectory(prefix='opposite-fit-') as directory:
                            model,_=bake_model(source,'clothing.ydd',directory,target_gender,companions,
                                               body.get('meshEdits'),fit,
                                               deform=deform)
                            record=store_asset(safe_name(body.get('name','clothing.ydd')),model)
                        return self.send({'model':record,'fit':{'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]}})
                    except (OSError,ValueError):
                        return self.send({'fit':gender_fit.opposite_fit(body) if component in ('lowr','berd') else None})
                if body.get('component')=='jbib':
                    return self.send({'fit':None})
                return self.send({'fit':gender_fit.opposite_fit(body)})
            if path=='/api/import-category':
                import gender_fit
                return self.send({'component':gender_fit.suggest_category(asset_path(body['id']),DATA,body.get('gender'))})
            if path=='/api/import-gender':
                import gender_fit
                return self.send(gender_fit.suggest(body,DATA,asset_path))
            if path=='/api/body-character':
                from native_assets import body_character
                gender=body.get('gender','male');data=body_character(gender,body.get('parts',{}),as_path=True)
                return self.send(store_asset_file('mp_'+('f'if gender=='female'else'm')+'_freemode_01.native.json',data))
            if path in ('/api/pack-review','/api/pack-review-fix','/api/pack-review-model'):
                import pack_review
                project=validate_project(body['project'],allow_missing=True)
                if path.endswith('fix'):
                    if body.get('deduplicate',True):project=pack_review.safe_fixes(project)
                    selected=set(body.get('manifestResources',[]))
                    for resource,manifest in pack_review.missing_manifests(project):
                        if resource not in selected:continue
                        record=store_asset('fxmanifest.lua',manifest.encode('utf-8'))
                        project['assets'].append({**record,'resourceName':resource,'resourcePath':'fxmanifest.lua'})
                    return self.send({'project':project})
                if path.endswith('model'):
                    item=next((i for i in project['items']if i['id']==body['item']),None)
                    if item is None:raise ValueError('Choose a clothing item')
                    result=pack_review.inspect_model(project,item,asset_path,DATA)
                    if body.get('reviewFindings'):
                        result={**result,'findings':[
                            issue for issue in pack_review.review(project,asset_location,DATA)['issues']
                            if issue['item']==item['id']
                        ]}
                    return self.send(result)
                return self.send(pack_review.review(project,asset_location,DATA))
            if path=='/api/seed-texture-slots':
                import tool_pipeline
                project=validate_project(body['project'],allow_missing=True)
                return self.send(tool_pipeline.seed_texture_slots(project,set(body['items']),DATA,asset_path,store_asset_file))
            if path=='/api/native-drawable-placeholders':
                from sp_import import drawable_placeholders
                return self.send(drawable_placeholders(body['models'],DATA,asset_path))
            if path=='/api/recover-legacy-variation-colors':
                import tool_pipeline
                project=validate_project(body['project'],allow_missing=True)
                requested=set(body['items']);recovered=[];errors=[]
                for item in project['items']:
                    if item['id'] not in requested:continue
                    try:
                        result=tool_pipeline.recover_legacy_variation_colors(project,item,DATA,asset_path,store_asset_file)
                        if result:recovered.append(result)
                    except (ValueError,RuntimeError,OSError) as error:
                        errors.append({'item':item['id'],'name':item['name'],'reason':str(error)})
                return self.send({'recovered':recovered,'errors':errors})
            if path=='/api/native-tool':
                import tool_pipeline
                project=validate_project(body['project'],allow_missing=True);item=next(i for i in project['items']if i['id']==body['item'])
                return self.send(tool_pipeline.run(project,item,body,DATA,asset_path,store_asset,store_asset_file,
                    lambda item,project:bake_native_item(item,project,allow_unedited_path=True)))
            if path=='/api/unity-bundle-import':
                import unity_bundle
                source=body['source']
                if Path(source['name']).suffix.lower()!='.bundle':raise ValueError('Choose a Unity .bundle file.')
                operation=body.get('operation')
                if operation and not re.fullmatch(r'[a-f0-9-]{36}',str(operation)):raise ValueError('Invalid import operation')
                with LOCK:event=IMPORT_EVENTS.setdefault(operation,threading.Event())if operation else threading.Event()
                return self.send(unity_bundle.convert(asset_path(source['id']),source,store_asset,event.is_set))
            if path=='/api/unity-bundle-rig':
                import unity_bundle
                source=body.get('source')
                if not source:
                    return self.send(None)
                avatar=asset_location(body['avatar']) if body.get('avatar') else None
                return self.send(unity_bundle.authored_reference(asset_location(source),
                    asset_location(body['model']),body.get('name'),avatar))
            if path=='/api/import-archive':
                from archives import read_archive
                source=asset_path(body['id'])
                extension=Path(body['name']).suffix.lower()
                if extension not in ('.zip','.7z','.rar','.oiv','.rpf','.pak'):raise ValueError('Use ZIP, 7z, RAR, OIV, RPF or PAK')
                if extension=='.zip':
                    with zipfile.ZipFile(source)as archive:
                        if 'project.clothroom.json'in archive.namelist():
                            return self.send({'project':restore_project(source)})
                operation=body.get('operation')
                if operation and not re.fullmatch(r'[a-f0-9-]{36}',str(operation)):raise ValueError('Invalid import operation')
                with LOCK:event=IMPORT_EVENTS.setdefault(operation,threading.Event())if operation else threading.Event()
                warnings=[]
                entries=read_archive(source,extension,sink=store_asset_file,cancelled=event.is_set,stream_sink=store_asset_chunks,source_name=body['name'],warnings=warnings,data=DATA)
                return self.send({**import_records(entries,Path(body['name']).stem),'warnings':warnings})
            if path=='/api/resolve-game-selection':
                from unreal_import import resolve_game_selection
                paths=body.get('paths',[])
                if not isinstance(paths,list) or len(paths)>4 or not all(isinstance(path,str) for path in paths):
                    raise ValueError('Invalid Unreal package paths.')
                project=resolve_game_selection(body['files'],paths)
                return self.send({'folder':str(project) if project else None})
            if path=='/api/import-folders':
                from archives import read_folders
                operation=body.get('operation')
                if not isinstance(operation,str) or not re.fullmatch(r'[a-f0-9-]{36}',operation):raise ValueError('Invalid import operation')
                with LOCK:event=IMPORT_EVENTS.setdefault(operation,threading.Event())
                warnings=[]
                entries=read_folders(body.get('folders'),store_asset_file,event.is_set,store_asset_chunks,data=DATA,warnings=warnings)
                return self.send({**import_records(entries,'Clothing folders'),'warnings':warnings})
            if path=='/api/stock-thumbnail-source':
                import stock_assets
                if body.get('prepare')and body.get('packed'):
                    import preview_packet
                    from native_assets import cache_lock
                    identity=body['id']
                    if not re.fullmatch(r'[a-f0-9]{64}',str(identity)):raise ValueError('Invalid stock entry ID')
                    cache=DATA/'stock-preview-packets'/('v26-'+identity+'.json')
                    with cache_lock(cache):
                        if cache.is_file():
                            result=json.loads(cache.read_text('utf-8'));cache.touch()
                            if (ASSETS/result['previewPacket']['id']).is_file():return self.send(result)
                        result=stock_assets.thumbnail_source(identity,store_asset_file)
                        result['previewPacket']=store_asset('prepared-preview.bin',preview_packet.encode(result.pop('preview'),store_asset))
                        cache.parent.mkdir(parents=True,exist_ok=True);atomic_json(cache,result,compact=True)
                        return self.send(result)
                return self.send(stock_assets.thumbnail_source(body['id'],store_asset_file)if body.get('prepare')else stock_assets.extract(body['id'],store_asset_file,preview=True))
            if path=='/api/stock-extract':
                import stock_assets
                return self.send(stock_assets.extract(body['id'],store_asset_file))
            if path=='/api/texture-swatch':
                import pack_review
                return self.send(pack_review.swatch(body,asset_path,DATA,lambda name,path:store_asset(name,path.read_bytes())))
            if path=='/api/texture-export':
                import texture_export
                try:output,mime=texture_export.export(body,DATA,asset_path)
                except texture_export.MissingColorTexture as error:
                    return self.send({'error':str(error),'code':'missing-color-texture'},status=400)
                if body.get('previewAsset') and mime=='image/png':return self.send(store_asset('texture-preview.png',output))
                return self.send(output,mime,filename=safe_name(body['item'].get('name','texture'))+'.'+body.get('format','png'))
            with LOCK:
                if path=='/api/efficiency-settings':
                    import reliability
                    result=reliability.update_settings(DATA,body)
                    if body.get('cleanOnNextLaunch') is True:result['cleanOnNextLaunch']=True
                    atomic_json(DATA/'efficiency-settings.json',result);return self.send(result)
                if path=='/api/import-decisions':
                    import reliability
                    result=reliability.decision(DATA,body);atomic_json(DATA/'import-decisions.json',result);return self.send({'remembered':True})
                if path=='/api/game-folder':
                    import native_assets
                    folder=Path(body.get('folder','')).expanduser().resolve()
                    if not(folder/'GTA5.exe').is_file() or not(folder/'x64v.rpf').is_file():raise ValueError('Choose the GTA V Legacy folder containing GTA5.exe and x64v.rpf.')
                    native_assets.GAME_OVERRIDE=folder;atomic_json(DATA/'settings.json',{'game':str(folder),'edition':'Legacy'});return self.send({'game':str(folder)})
                if path in ('/api/recovery','/api/recovery-discard'):
                    import reliability
                    identity=body.get('id','');file=reliability.recovery(DATA,identity);saved=project_path(identity)
                    if path.endswith('discard'):
                        file.unlink(missing_ok=True);return self.send({'discarded':True})
                    if not saved.is_file():return self.send({'saved':False})
                    import project_history
                    previous=json.loads(saved.read_text('utf-8'));base=project_history.signature(previous)
                    if body.get('base')!=base:return self.send({'saved':False,'reason':'The saved project changed.'})
                    known={a['id']for a in previous.get('assets',[])}
                    recovered=validate_project(body['project'],allow_missing=known)
                    if recovered['id']!=identity:raise ValueError('Recovery project identity does not match')
                    file.parent.mkdir(parents=True,exist_ok=True)
                    atomic_json(file,{'project':recovered,'base':base,'time':time.time()});return self.send({'saved':True})
                if path=='/api/first-launch-welcome':
                    try:
                        with (DATA/'welcome-shown').open('x'):
                            pass
                    except FileExistsError:
                        return self.send({'show':False})
                    return self.send({'show':True})
                if path=='/api/workspace-preferences':
                    import workspace_preferences
                    result=workspace_preferences.validate(body)
                    atomic_json(DATA/'workspace-preferences.json',result)
                    return self.send(result)
                if path in ('/api/animation-names','/api/animation-clip'):
                    import animations
                    return self.send(animations.names(body['id'])if path.endswith('names')else animations.clip(body['id'],body['name']))
                if path=='/api/pack-checks':
                    return self.send(deployment_report(validate_project(body)))
                if path=='/api/upload-start':
                    size=body['size']
                    if not isinstance(size,int) or not 0<=size<=MAX_UPLOAD:raise ValueError(f'Files must be at most {MAX_FILE_GIB} GB')
                    folder=DATA/'uploads';folder.mkdir(parents=True,exist_ok=True)
                    # Discard abandoned uploads after one day.
                    for old in folder.glob('*.part'):
                        if time.time()-old.stat().st_mtime>86400:old.unlink(missing_ok=True)
                    key=secrets.token_hex(24);target=folder/(key+'.part');target.touch()
                    UPLOADS[key]=(target,safe_name(body['name']),size,hashlib.sha256())
                    return self.send({'upload':key})
                if path in ('/api/upload-chunk','/api/upload-chunk-binary','/api/upload-finish','/api/upload-cancel'):
                    key=body['upload']
                    if key not in UPLOADS:raise ValueError('Upload expired; please retry')
                    target,name,size,digest=UPLOADS[key]
                    if path.endswith('cancel'):
                        target.unlink(missing_ok=True);del UPLOADS[key];return self.send({'cancelled':True})
                    if path in ('/api/upload-chunk','/api/upload-chunk-binary'):
                        if path=='/api/upload-chunk':chunk=base64.b64decode(body['data'],validate=True)
                        offset=body['offset'];received=target.stat().st_size
                        if not isinstance(offset,int)or offset<0 or len(chunk)>4*1024**2 or offset+len(chunk)>size:raise ValueError('Invalid upload chunk or offset')
                        if offset<received:
                            if offset+len(chunk)>received:raise ValueError('Upload chunk overlaps incomplete data')
                            with target.open('rb')as stream:
                                stream.seek(offset)
                                if stream.read(len(chunk))!=chunk:raise ValueError('Retried upload chunk differs from the received data')
                            return self.send({'received':received,'replayed':True})
                        if offset!=received:raise ValueError('Invalid upload chunk or offset')
                        with target.open('ab') as stream:stream.write(chunk)
                        digest.update(chunk)
                        return self.send({'received':target.stat().st_size})
                    if target.stat().st_size!=size:raise ValueError('Upload is incomplete')
                    identity=digest.hexdigest();destination=ASSETS/identity
                    if destination.exists():target.unlink()
                    else:os.replace(target,destination)
                    record={'id':identity,'name':name,'size':size};del UPLOADS[key]
                    return self.send(record)
                if path=='/api/shutdown':
                    self.send({'closed':True})
                    threading.Thread(target=self.server.shutdown,daemon=True).start()
                    return
                if path=='/api/stock-thumbnail-save':
                    identity=body['id'];record=body['thumbnail']
                    if not re.fullmatch(r'[a-f0-9]{64}',identity):raise ValueError('Invalid stock entry ID')
                    if not asset_path(record['id']).is_file():raise ValueError('Thumbnail asset is missing')
                    with LOCK:
                        file=DATA/'stock-thumbnails.json';records=json.loads(file.read_text('utf-8'))if file.is_file()else{};records[identity]={'id':record['id'],'name':safe_name(record['name']),'version':int(body.get('version',0))};atomic_json(file,records)
                    return self.send({'saved':True})
                if path=='/api/history-restore':
                    import project_history
                    project=validate_project(body['project']);result=project_history.restore(DATA,project,body['restore'],body.get('item'),body.get('variation'))
                    validate_project(result)
                    return self.send(result)
                if path=='/api/build-plan':
                    import build_services
                    return self.send(build_services.plan(validate_project(body)))
                if path=='/api/overlay-extract':
                    import overlay_tools
                    return self.send(overlay_tools.extract(DATA,body['id'],store_asset_file))
                if path=='/api/overlay-image':
                    import overlay_tools
                    return self.send(overlay_tools.image(DATA,body,asset_path,store_asset_file))
                if path=='/api/cloth-inspect':
                    import cloth_physics
                    return self.send(cloth_physics.decode(asset_path(body['id']),DATA/'cloth-cache'/body['id'],body.get('name')))
                if path=='/api/blender-import':
                    import blender_import
                    try:return self.send(blender_import.convert(DATA,body['model'],body['assets'],asset_path,store_asset_file))
                    except blender_import.BlenderUnavailable as error:
                        return self.send({'error':str(error),'code':'blender-unavailable'},status=400)
                if path=='/api/blender-configure':
                    import blender_import
                    return self.send(blender_import.configure(DATA,body['path']))
                if path=='/api/texture-import':
                    from PIL import Image,ImageOps
                    name=Path(safe_name(body['name']))
                    if name.suffix.lower() not in {'.tga','.tif','.tiff'}:raise ValueError('Choose a TGA or TIFF texture.')
                    with Image.open(asset_path(body['id']),formats=['TGA','TIFF']) as image:
                        if max(image.size)>8192:raise ValueError('Textures may be at most 8,192 pixels per side.')
                        output=io.BytesIO()
                        ImageOps.exif_transpose(image).convert('RGBA').save(output,format='PNG')
                    return self.send(store_asset(name.with_suffix('.png').name,output.getvalue()))
                if path=='/api/unreal-configure':
                    import unreal_import
                    return self.send(unreal_import.configure(DATA,body.get('path',''),body.get('game',''),body.get('mappings',''),body.get('oodle',''),body.get('packages','')))
                if path=='/api/unreal-files':
                    import unreal_import
                    operation=body.get('operation')
                    if operation and not re.fullmatch(r'[a-f0-9-]{36}',str(operation)):raise ValueError('Invalid import operation')
                    with LOCK:event=IMPORT_EVENTS.setdefault(operation,threading.Event())if operation else threading.Event()
                    entries=unreal_import.read_unreal_files(body['assets'],DATA,asset_path,store_asset_file,event.is_set)
                    return self.send(import_records(entries,'Unreal packages'))
                if path=='/api/ped-preview':
                    import custom_peds
                    source=body['source'];asset_path(source['id'])
                    return self.send(custom_peds.preview(body['assets'],source,DATA,asset_path,store_asset_file))
                if path=='/api/convert-mesh':
                    import mesh_import
                    project=validate_project(body['project']);item=next(i for i in project['items']if i['id']==body['item'])
                    return self.send(mesh_import.convert(project,item,body,DATA,asset_path,store_asset_file))
                if path=='/api/quick-look':
                    import local_workflows
                    return self.send(local_workflows.quick_look(asset_path(body['id']),body['name'],body.get('assets',[]),DATA/'quick-look'/body['id'],asset_path))
                if path=='/api/live-start':
                    import local_workflows
                    return self.send(local_workflows.start(DATA,body,asset_path))
                if path=='/api/live-poll':
                    import local_workflows
                    return self.send(local_workflows.poll(body,store_asset_file))
                if path=='/api/live-stop':
                    import local_workflows
                    local_workflows.SESSIONS.pop(body['session'],None)
                    return self.send({'stopped':True})
                if path=='/api/recover-files':
                    import local_workflows
                    project_path(body['project']['id'])
                    return self.send(local_workflows.recover(body['project'],body['folder'],store_asset_file))
                if path=='/api/server-audit':
                    import build_services
                    return self.send(build_services.audit(body['folder']))
                if path=='/api/image-preview':
                    from native_assets import Image
                    source=asset_path(body['id']);target=DATA/'image-previews';target.mkdir(exist_ok=True);output=target/(body['id']+'.png')
                    if not output.exists():
                        with Image.open(source)as image:image.convert('RGBA').save(output)
                    return self.send(store_asset_file('texture-preview.png',output))
                if path=='/api/layered-export':
                    import texture_design
                    output=texture_design.psd(asset_path(body['flattened']),[(layer['name'],asset_path(layer['id']))for layer in body['layers']])
                    return self.send(output,'image/vnd.adobe.photoshop',filename='clothing-design.psd')
                if path=='/api/image-export':
                    if len(body.get('images',[]))>2000:raise ValueError('Export at most 2,000 images at once')
                    output=io.BytesIO()
                    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED)as archive:
                        for index,image in enumerate(body['images']):archive.writestr(str(index+1)+'-'+safe_name(image['name']),base64.b64decode(image['data'],validate=True))
                    return self.send(output.getvalue(),'application/zip',filename='clothing-images.zip')
                if path=='/api/native-export':
                    project=validate_project(body['project'])
                    outfit='items' in body
                    ids=body['items'] if outfit else [body.get('item')]
                    by_id={item['id']:item for item in project['items']}
                    if (not isinstance(ids,list) or not ids or any(not isinstance(i,str) or i not in by_id for i in ids)
                            or len(set(ids))!=len(ids)):
                        raise ValueError('Choose clothing to export.')
                    items=[by_id[i] for i in ids]
                    numbers=body.get('drawableNumbers',{})
                    if (not isinstance(numbers,dict) or not numbers.keys()<=set(ids)
                            or any(type(number) is not int or number<0 for number in numbers.values())):
                        raise ValueError('Invalid drawable numbers for clothing export')
                    label=project['name']+' - outfit' if outfit else items[0]['name']+'-GTA-files'
                    with tempfile.TemporaryDirectory(prefix='clothing-export-') as directory:
                        output=Path(directory)/'clothing.zip'
                        write_clothing_zip(project,items,output,outfit=outfit,drawable_numbers=numbers)
                        return self.send_file(output,'application/zip',filename=safe_name(label)+'.zip')
                if path in ('/api/import-cancel','/api/import-finished'):
                    operation=str(body.get('operation',''))
                    if not re.fullmatch(r'[a-f0-9-]{36}',operation):raise ValueError('Invalid import operation')
                    with LOCK:
                        if path.endswith('cancel'):IMPORT_EVENTS.setdefault(operation,threading.Event()).set()
                        else:IMPORT_EVENTS.pop(operation,None)
                    return self.send({'ok':True})
                if path=='/api/assets':
                    data=base64.b64decode(body['data'],validate=True)
                    identity=hashlib.sha256(data).hexdigest()
                    p=ASSETS/identity
                    if not p.exists():p.write_bytes(data)
                    return self.send({'id':identity,'name':safe_name(body['name']),'size':len(data)})
                if path=='/api/save':
                    if not isinstance(body,dict):raise ValueError('Invalid project contents')
                    existing=project_path(body.get('id',''))
                    # Preserve references to files already missing from a saved project.
                    # New fabricated/missing assets remain rejected.
                    previous_bytes=existing.read_bytes()if existing.is_file()else None
                    previous_project=json.loads(previous_bytes)if previous_bytes is not None else None
                    known={a['id']for a in previous_project.get('assets',[])}if previous_project else set()
                    project=validate_project(body,allow_missing=known)
                    p=project_path(project['id'])
                    import project_history
                    if previous_project is not None:
                        project_history.record(DATA,previous_project,'Before changes')
                        p.with_suffix('.backup.json').write_bytes(previous_bytes)
                    base=project_history.signature(project)
                    project_history.record(DATA,project,project.get('historyLabel','Saved changes'),stamp=base)
                    atomic_json(p,project)
                    import reliability
                    try:reliability.recovery(DATA,project['id']).unlink(missing_ok=True)
                    except OSError:pass
                    return self.send({'saved':True,'path':str(p),'base':base})
                if path=='/api/saved-project-files':
                    return self.send([
                        {'key':key,'name':file.name,'folder':str(file.parent),'updated':updated}
                        for key,(file,updated) in saved_project_files().items()
                    ])
                if path=='/api/remember-project-file':
                    file = Path(body['path'])
                    if not file.is_absolute() or file.suffix.lower() != '.clothroom' or not file.is_file():
                        raise ValueError('Choose an existing .clothroom project file.')
                    recent = [str(other) for other in recent_project_paths() if other != file]
                    atomic_json(DATA / 'recent-project-files.json', [str(file), *recent[:29]])
                    return self.send({'saved':True})
                if path=='/api/open-saved-project-file':
                    entry = saved_project_files().get(body['key'])
                    if entry is None:
                        raise ValueError('This project file may have moved. Use Open project file to find it.')
                    project=open_project_file(json.loads(entry[0].read_text('utf-8-sig')))
                    return self.send({'project':project,'path':str(entry[0])} if body.get('withPath') else project)
                if path=='/api/open-local-project-file':
                    file=Path(body['path'])
                    if not file.is_absolute() or file.suffix.lower()!='.clothroom' or not file.is_file():
                        raise ValueError('Choose an existing .clothroom project file.')
                    return self.send({'project':open_project_file(json.loads(file.read_text('utf-8-sig'))),'path':str(file)})
                if path=='/api/open-project-file':
                    return self.send(open_project_file(body))
                if path in ('/api/export','/api/build'):
                    with tempfile.TemporaryDirectory(prefix='export-',dir=DATA)as folder:
                        with work_progress.phase(0,85 if path=='/api/build'else 100):output=make_export(body,path=='/api/build',Path(folder)/'pack.zip')
                        if path=='/api/build':
                            import build_services
                            with work_progress.phase(85,100):output=build_services.finalize(output,Path(folder)/'ready.zip',body,DATA)
                        guide={}
                        with zipfile.ZipFile(output)as ready:
                            for key,name in [('instructions','INSTALL.txt' if path=='/api/build' else 'README.txt'),('dependencies','external-dependencies.txt')]:
                                entry=next((ready.getinfo(n)for n in [name,'legacy/'+name]if n in ready.namelist()),None)
                                if entry and entry.file_size<=16000:guide[key]=ready.read(entry).decode('utf-8',errors='replace')
                        return self.send_file(output,'application/zip',filename=safe_name(body['name'])+('.fivem.zip' if path=='/api/build' else '.clothroom.zip'),extra_headers={'X-Export-Guide':base64.b64encode(json.dumps(guide).encode()).decode()})
                if path in ('/api/restore','/api/restore-asset'):
                    source=asset_path(body['id'])if path.endswith('restore-asset')else io.BytesIO(base64.b64decode(body['data'],validate=True))
                    return self.send(restore_project(source))
            return self.send({'error':'Unknown operation'},status=404)
        except (ConnectionError,BrokenPipeError):
            return
        except (ValueError,KeyError,TypeError,zipfile.BadZipFile,OSError,RuntimeError) as e:
            import errno
            storage_full=(getattr(e,'errno',None)==errno.ENOSPC or getattr(e,'winerror',None)==112)
            if path=='/api/native-tool' and isinstance(e,ValueError):
                storage_full=storage_full or any(message in str(e).lower() for message in ('no space left on device','not enough space on the disk','there is not enough space'))
            if storage_full:
                return self.send({'error':'The workspace drive ran out of space. Free up space or choose a workspace on another drive, then retry.','code':'storage-full'},status=507)
            return self.send({'error':str(e)},status=400)

def main():
    global DATA,ASSETS,PROJECTS
    parser=argparse.ArgumentParser()
    parser.add_argument('--workspace',help='Use a separate local project workspace')
    parser.add_argument('--choose-workspace', action='store_true', help='Choose and remember a different desktop workspace')
    parser.add_argument('--port',type=int,help='Explicit local port; otherwise choose a free port if 8765 is occupied')
    parser.add_argument('--browser',action='store_true',help='Use the optional browser instead of the standalone window');parser.add_argument('--no-browser',action='store_true');parser.add_argument('--desktop-test',help=argparse.SUPPRESS)
    parser.add_argument('--game',help='Local GTA V Legacy installation folder')
    parser.add_argument('project_file',nargs='?',type=Path,help='Open a saved .clothroom project')
    args=parser.parse_args()
    if args.workspace:DATA=Path(args.workspace).expanduser().resolve()
    elif args.browser or args.no_browser:parser.error('Choose a working folder with --workspace.')
    else:
        import desktop_host, subprocess
        preference = APP_HOME / 'workspace-location.json'
        portable = not APP_HOME.is_relative_to(Path(tempfile.gettempdir()).resolve())
        remembered = remembered_workspace(preference) if portable else None
        DATA = remembered
        if DATA is None or args.choose_workspace:
            suggested = remembered or APP_HOME / 'workspace'
            if not portable or not suggested.is_dir():
                suggested = None
            try:DATA=desktop_host.choose_workspace(ROOT,suggested)
            except (OSError, subprocess.CalledProcessError) as error:
                import ctypes
                ctypes.windll.user32.MessageBoxW(None,'The workspace picker could not start. Extract the complete ZIP into one folder and launch KesslurClothTool.exe there.\n\n'+str(error),'KesslurClothTool',0x10)
                return
            if DATA is None:return
            if portable:
                try:atomic_json(preference, str(DATA))
                except OSError:pass
    import temp_storage
    ASSETS=DATA/'assets';PROJECTS=DATA/'projects'
    import native_assets
    native_assets.DEFAULTS=DATA/'defaults'
    ASSETS.mkdir(parents=True,exist_ok=True);PROJECTS.mkdir(parents=True,exist_ok=True)
    scratch=DATA/'scratch'
    scratch.mkdir(exist_ok=True)
    tempfile.tempdir=str(scratch)
    os.environ.update(TEMP=str(scratch),TMP=str(scratch))
    if getattr(sys,'frozen',False)and sys.stderr is None:
        log=open(DATA/'app.log','a',encoding='utf-8',buffering=1);sys.stdout=log;sys.stderr=log
    if args.game:
        path=Path(args.game).resolve()
        if not(path/'GTA5.exe').is_file():raise ValueError('The selected directory does not contain GTA5.exe')
        atomic_json(DATA/'settings.json',{'game':str(path),'edition':'Legacy'})
    import reliability,native_assets
    configured=reliability.read(DATA/'settings.json').get('game')
    if configured:native_assets.GAME_OVERRIDE=Path(configured)
    # Only rebuildable preview caches qualify; sources, projects and recovery do not.
    cleanup=reliability.cleanup_cache(DATA)
    policy=reliability.settings(DATA)
    if not cleanup.get('reason') and policy.pop('cleanOnNextLaunch',False):atomic_json(DATA/'efficiency-settings.json',policy)
    atomic_json(DATA/'cache-cleanup.json',cleanup)
    startup_project=None
    if args.project_file:
        file=args.project_file.resolve()
        try:
            if file.suffix.lower()!='.clothroom':raise ValueError('Choose a .clothroom project file.')
            startup_project=open_project_file(json.loads(file.read_text('utf-8-sig')))
        except (OSError,ValueError,TypeError,KeyError) as error:
            message=f'Could not open {file.name}.\n\n{error}'
            if os.name=='nt' and not args.no_browser and not args.browser:
                import ctypes
                ctypes.windll.user32.MessageBoxW(None,message,'KesslurClothTool',0x10)
                return
            parser.exit(1,message+'\n')
    if os.name=='nt' and getattr(sys,'frozen',False) and not args.no_browser and not args.browser and not args.desktop_test:
        import desktop_host
        try:desktop_host.register_project_files(sys.executable)
        except OSError as error:print('Could not register .clothroom files: '+str(error),file=sys.stderr)
    server=create_server(args.port)
    server.startup_project=startup_project
    server.startup_project_path=str(file) if startup_project is not None else None
    url='http://127.0.0.1:'+str(server.server_port)
    projects=sorted((p for p in PROJECTS.glob('*.json')if not p.name.endswith('.backup.json')and re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',p.stem)),key=lambda p:p.stat().st_mtime,reverse=True)
    launch_url=url+('/?open-project-file=1' if startup_project is not None else '/?project='+projects[0].stem if projects else '/')
    atomic_json(DATA/'runtime.json',{'url':launch_url,'version':APP_VERSION,'pid':os.getpid(),'storage':str(DATA)})
    print('KesslurClothTool is running at '+url+'\nFiles stay in '+str(DATA)+'\nPress Ctrl+C to close.',flush=True)
    try:
        if not args.no_browser and not args.browser:
            import desktop_host
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            try:desktop_host.run(ROOT,launch_url,DATA,args.desktop_test)
            finally:server.shutdown();worker.join(timeout=10)
        else:
            if args.browser:threading.Timer(.6,lambda:webbrowser.open(launch_url)).start()
            server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.server_close()
        import native_worker
        native_worker.close()
        temp_storage.cleanup_transients(DATA)

if __name__=='__main__':
    if len(sys.argv)>2 and sys.argv[1]=='--generate-unreal-mappings':
        from unreal_game_setup import run_mapping_worker
        sys.exit(run_mapping_worker(sys.argv[2:]))
    main()
