"""Remap supported add-on metadata through the exported collection slot plan."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import xml.etree.ElementTree as ET

from pack_tools import classify
import native_assets as native


def source_key(source, info):
    return source.get('resourceName'), info['collection'], info['component'], info['drawable']


class MergeMetadata:
    def __init__(self, project, planned, asset_path, cache):
        self.first_person = ET.Element('FirstPersonAlternateData')
        self.alternates = ET.Element('CAlternateVariations')
        self.expressions = defaultdict(list)
        self.references = {}
        aliases = defaultdict(list)
        known = set()
        for collection, rows in planned:
            for gender, kind, component, item, source, suffix, drawable in rows:
                info = classify(source)
                if not info['collection'] or info['drawable'] is None:
                    continue
                prop = kind >= 100
                ped = (project.get('customPed') or {}).get('name') or 'mp_'+gender[0]+'_freemode_01'
                new_prefix = ped + ('_p_' if prop else '_') + collection
                short = f'{component}_{drawable:03d}' + ('' if prop else '_'+suffix)
                original = source_key(source, info)
                prefix = info['collection']
                source_ped = prefix.split('_freemode_01',1)[0]+'_freemode_01'
                if prefix.startswith(source_ped+'_'):
                    old_dlc = prefix.removeprefix(source_ped+'_').removeprefix('p_' if info['component'] and info['component'].startswith('p_') else '')
                    names = (old_dlc, f'hash_{native.joaat(old_dlc):08x}')
                    source_scope = source.get('resourceName')
                    known.update((source_scope,source_ped,name) for name in names)
                else:
                    names = ()
                if item.get('reserveDrawable'):
                    continue
                # Copies have separate slots. External references follow the first original.
                if original in self.references:
                    continue
                self.references[original] = (collection, gender, kind, drawable, new_prefix, short)
                if source_ped==ped:
                    for name in names:
                        aliases[source.get('resourceName'),ped,name,kind,info['drawable']].append(original)
        self.read(project.get('assets', []), aliases, known, asset_path, Path(cache))

    def read(self, assets, aliases, known, asset_path, cache):
        resources = {key[0] for key in self.references}
        grouped = defaultdict(list)
        for asset in assets:
            if asset.get('resourceName') in resources and asset['name'].lower().endswith(('.meta','.ymt')):
                grouped[asset.get('resourceName')].append(asset)
        for resource, records in grouped.items():
            expressions = {Path(asset['name']).stem.casefold():asset for asset in records if asset['name'].lower().endswith('.ymt')}
            for asset in records:
                if not asset['name'].lower().endswith('.meta'):
                    continue
                try:
                    root = ET.parse(asset_path(asset['id'])).getroot()
                except ET.ParseError:
                    continue
                if root.tag == 'FirstPersonAlternateData':
                    self.read_first_person(resource, root)
                elif root.tag == 'CAlternateVariations':
                    self.read_alternates(resource, root, aliases, known)
                elif root.tag == 'ShopPedApparel':
                    link = (root.findtext('creatureMetaData') or '').strip().casefold()
                    if link in expressions:
                        prefix = (root.findtext('fullDlcName') or '').strip().casefold()
                        self.read_expressions(resource, prefix, expressions[link], asset_path, cache)

    def read_first_person(self, resource, root):
        target = self.first_person.find('alternates')
        if target is None:
            target = ET.SubElement(self.first_person,'alternates')
        for row in root.findall('./alternates/Item'):
            name = row.findtext('assetName', '').strip().replace('/', '^', 1)
            info = classify({'name':name+'.ydd'})
            slot = self.references.get((resource,info['collection'],info['component'],info['drawable']))
            if slot:
                output = deepcopy(row)
                output.find('assetName').text = slot[4]+'/'+slot[5]
                target.append(output)

    def read_alternates(self, resource, root, aliases, known):
        peds = self.alternates.find('peds')
        if peds is None:
            peds = ET.SubElement(self.alternates,'peds')
        for ped in root.findall('./peds/Item'):
            name = (ped.findtext('name') or '').strip().casefold()
            output = next((entry for entry in peds if entry.findtext('name')==name),None)
            if output is None:
                output = ET.SubElement(peds,'Item')
                ET.SubElement(output,'name').text = name
                ET.SubElement(output,'switches')
            for original in ped.findall('./switches/Item'):
                row = deepcopy(original)
                changed = False
                invalid = False
                sources = row.find('sourceAssets')
                nodes = [(row, None), *((node,sources) for node in row.findall('./sourceAssets/Item'))]
                for node, parent in nodes:
                    dlc, comp, idx = node.find('dlcNameHash'),node.find('component'),node.find('index')
                    if dlc is None or comp is None or idx is None:
                        continue
                    old_name = (dlc.text or '').strip().casefold()
                    keys = aliases.get((resource,name,old_name,int(comp.get('value')),int(idx.get('value'))),[])
                    if len(keys)==1:
                        collection,_,_,drawable,_,_ = self.references[keys[0]]
                        dlc.text=collection
                        idx.set('value',str(drawable))
                        changed=True
                    elif (resource,name,old_name) in known:
                        if parent is None:
                            invalid=True
                            break
                        parent.remove(node)
                if changed and not invalid and (sources is None or len(sources)):
                    output.find('switches').append(row)

    def read_expressions(self, resource, prefix, source, asset_path, cache):
        folder=cache/'imported-expressions'/source['id']
        folder.mkdir(parents=True,exist_ok=True)
        path=folder/'source.ymt'
        xml=path.with_suffix('.ymt.xml')
        if not xml.is_file():
            path.write_bytes(Path(asset_path(source['id'])).read_bytes())
            native.bridge('decode',path,folder)
        root=ET.parse(xml).getroot()
        for source_name,kind,prop in [('pedCompExpressions','pedComp',False),('pedPropExpressions','pedProp',True)]:
            actual_prefix=prefix.replace('_freemode_01_','_freemode_01_p_',1) if prop else prefix
            from pack_builder import COMPONENTS, PROPS
            by_index={value:key for key,value in PROPS.items()} if prop else dict(enumerate(COMPONENTS))
            for row in root.findall(f'./{source_name}/Item'):
                identifier,index=row.find(kind+'ID'),row.find(kind+'VarIndex')
                if identifier is None or index is None:
                    continue
                component=by_index.get(int(identifier.get('value'),0))
                old=int(index.get('value'),0)
                if old==0xFFFFFFFF:
                    slots=[value for key,value in self.references.items() if key[:3]==(resource,actual_prefix,component)]
                else:
                    slots=[self.references.get((resource,actual_prefix,component,old))]
                for slot in filter(None,slots):
                    cloned=deepcopy(row)
                    if old!=0xFFFFFFFF:
                        cloned.find(kind+'VarIndex').set('value',hex(slot[3]))
                    self.expressions[slot[:2]].append((source_name,cloned))

    def merge_expressions(self, collection, gender, root):
        seen=set()
        for tag,row in self.expressions.get((collection,gender),()):
            target=root.find(tag)
            kind='pedProp' if tag=='pedPropExpressions' else 'pedComp'
            identity=(tag,int(row.find(kind+'ID').get('value'),0),int(row.find(kind+'VarIndex').get('value'),0))
            if any(int(existing.find(kind+'ID').get('value'),0)==identity[1] and
                   int(existing.find(kind+'VarIndex').get('value'),0)==identity[2] for existing in target) and identity not in seen:
                continue
            if any(ET.tostring(existing)==ET.tostring(row) for existing in target):
                continue
            seen.add(identity)
            target.append(row)

    def write(self, files, resource):
        manifest = resource+'/fxmanifest.lua'
        options=[(self.first_person,'PED_FIRST_PERSON_ALTERNATE_DATA','first_person_alternates.meta',
                  bool(self.first_person.findall('./alternates/Item'))),
                 (self.alternates,'ALTERNATE_VARIATIONS_FILE','pedalternatevariations.meta',
                  bool(self.alternates.findall('./peds/Item/switches/Item')))]
        for root,data_type,name,has_rows in options:
            if not has_rows:
                continue
            files[resource+'/'+name]=ET.tostring(root,encoding='utf-8',xml_declaration=True)
            files[manifest]+=f"files {{ '{name}' }}\ndata_file '{data_type}' '{name}'\n".encode()
