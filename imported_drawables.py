"""Plan and apply drawable reordering in existing FiveM component collections."""
from collections import defaultdict
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET

from pack_builder import ANCHORS, COMPONENTS, PROPS
from pack_tools import classify

STREAM_NAME = re.compile(r'(?P<prefix>[^\^]+)\^(?P<component>(?:p_)?[a-z]+)_(?:diff_)?(?P<number>\d+)(?=[_.])', re.I)


def registration_prefix(prefix):
    return re.sub(r'^(mp_[mf]_freemode_01)_p_', r'\1_', prefix)


def filename(path):
    return path.replace('\\', '/').rsplit('/', 1)[-1]


def plans(assets, candidates):
    registrations = defaultdict(list)
    for asset in assets:
        path = asset.get('resourcePath')
        if path and path.casefold().endswith('.ymt'):
            registrations[asset.get('resourceName'), Path(filename(path)).stem.casefold()].append(asset)
    groups = defaultdict(list)
    for item, target in candidates:
        path = target['resourcePath']
        info = classify({'name': filename(path)})
        resource, prefix = target.get('resourceName'), info['collection']
        key = resource, registration_prefix(prefix)
        if (len(registrations[key]) == 1 and info['kind'] == 'ydd'
                and (info['component'] in COMPONENTS or info['component'] in PROPS)
                and info['drawable'] is not None):
            groups[resource, prefix, info['component']].append((info['drawable'], item))
    for key, entries in groups.items():
        numbers = sorted(number for number, _ in entries)
        if len(set(numbers)) != len(numbers):
            continue
        ordered = sorted(entries, key=lambda pair: (pair[1].get('importedDrawableOrder', pair[0]), pair[0]))
        yield key, registrations[key[0], registration_prefix(key[1])][0], list(zip(numbers, ordered))


def update_variation(root, component, mapping):
    if component in PROPS:
        update_props(root, component, mapping)
        return
    component_id = COMPONENTS.index(component)
    available = (root.findtext('availComp') or '').split()
    blocks = root.findall('./aComponentData3/Item')
    if root.tag != 'CPedVariationInfo' or len(available) <= component_id or root.findall('./aSelectionSets/Item'):
        raise ValueError('This collection has unsupported variation metadata.')
    index = int(available[component_id])
    if index >= len(blocks):
        raise ValueError('The component is missing from the collection YMT.')
    rows = blocks[index].find('aDrawblData3')
    if rows is None or max(mapping) >= len(rows):
        raise ValueError('A moved drawable is missing from the collection YMT.')
    originals = list(rows)
    ordered = list(rows)
    for old, new in mapping.items():
        ordered[new] = originals[old]
    rows[:] = ordered
    for node in root.findall('./compInfos/Item'):
        component_field = node.find('pedXml_compIdx')
        drawable = node.find('pedXml_drawblIdx')
        if component_field is not None and drawable is not None and int(component_field.get('value')) == component_id:
            old = int(drawable.get('value'))
            if old in mapping:
                drawable.set('value', str(mapping[old]))


def update_props(root, component, mapping):
    if root.tag != 'CPedVariationInfo' or root.findall('./aSelectionSets/Item'):
        raise ValueError('This collection has unsupported prop registration metadata.')
    anchor_id = PROPS[component]
    rows = root.findall('./propInfo/aPropMetaData/Item')
    by_slot = {}
    for row in rows:
        if row.find('anchorId').get('value') == str(anchor_id):
            number = int(row.find('propId').get('value'))
            if number in by_slot:
                raise ValueError('More than one prop is registered at the same slot.')
            by_slot[number] = row
    anchor = next((node.find('props') for node in root.findall('./propInfo/aAnchors/Item')
                   if node.findtext('anchor') == ANCHORS[anchor_id]), None)
    counts = (anchor.text or '').split() if anchor is not None else []
    if max(mapping) >= len(counts) or not mapping.keys() <= by_slot.keys():
        raise ValueError('A moved prop is missing from the collection YMT.')
    new_counts = counts.copy()
    for old, new in mapping.items():
        by_slot[old].find('propId').set('value', str(new))
        new_counts[new] = counts[old]
    anchor.text = ' '.join(new_counts)
    # Keep the entry array in slot order for this anchor.
    props = root.find('./propInfo/aPropMetaData')
    ordered = iter(sorted(by_slot.values(), key=lambda node: int(node.find('propId').get('value'))))
    props[:] = [next(ordered) if row.find('anchorId').get('value') == str(anchor_id) else row for row in rows]


def renamed(path, prefix, component, mapping, separator='^'):
    leaf = filename(path)
    match = STREAM_NAME.match(leaf.replace('/', '^'))
    if not match and separator == '/':
        match = STREAM_NAME.match(path.replace('/', '^', 1))
        leaf = path
    if not match or (match['prefix'].casefold(), match['component'].casefold()) != (prefix, component):
        return path
    old = int(match['number'])
    if old not in mapping:
        return path
    start, end = match.span('number')
    return path[:-len(leaf)] + leaf[:start] + str(mapping[old]).zfill(end-start) + leaf[end:]


def update_meta(root, prefix, component, mapping):
    prop = component in PROPS
    component_id = PROPS[component] if prop else COMPONENTS.index(component)
    changed = False
    if root.tag == 'ShopPedApparel' and (root.findtext('fullDlcName') or '').casefold() == registration_prefix(prefix):
        if root.findall('./pedOutfits/Item') or any(
                list(node) for tag in (('forcedProps', 'variantProps') if prop else ('forcedComponents', 'variantComponents')) for node in root.iter(tag)):
            raise ValueError('This shop has outfit or linked-component metadata that needs manual remapping.')
        label = ANCHORS[component_id] if prop else 'PV_COMP_' + component.upper()
        for node in root.findall('./pedProps/Item' if prop else './pedComponents/Item'):
            idx = node.find('localPropIndex' if prop else 'localDrawableIndex')
            if idx is not None and node.findtext('eAnchorPoint' if prop else 'eCompType') == label and int(idx.get('value')) in mapping:
                idx.set('value', str(mapping[int(idx.get('value'))]))
                changed = True
    elif root.tag == 'CAlternateVariations' and not prop:
        ped, _, dlc = prefix.partition('_freemode_01_')
        ped += '_freemode_01'
        from native_assets import joaat
        for body in root.findall('./peds/Item'):
            if (body.findtext('name') or '').casefold() != ped:
                continue
            for node in body.iter('Item'):
                name = (node.findtext('dlcNameHash') or '').casefold()
                idx, comp = node.find('index'), node.find('component')
                if name in (dlc, 'hash_'+format(joaat(dlc), '08x')) and idx is not None and comp is not None:
                    if int(comp.get('value')) == component_id and int(idx.get('value')) in mapping:
                        idx.set('value', str(mapping[int(idx.get('value'))]))
                        changed = True
    elif root.tag == 'FirstPersonAlternateData':
        for node in root.findall('./alternates/Item/assetName'):
            value = node.text or ''
            output = renamed(value, prefix, component, mapping, '/')
            if output != value:
                node.text = output
                changed = True
    return changed


def update_expressions(root, component, mapping, shared):
    prop = component in PROPS
    kind = 'pedProp' if prop else 'pedComp'
    component_id = PROPS[component] if prop else COMPONENTS.index(component)
    if root.tag != 'CCreatureMetaData':
        raise ValueError('The collection has unsupported creature metadata.')
    expressions = defaultdict(list)
    for row in root.findall(f'./{kind}Expressions/Item'):
        identifier, index = row.find(kind+'ID'), row.find(kind+'VarIndex')
        if identifier is not None and index is not None and int(identifier.get('value'),0) == component_id:
            expressions[int(index.get('value'),0)].append((row,index))
    def signature(slot):
        return [tuple(ET.tostring(child) for child in row if child is not index)
                for row,index in expressions.get(slot,())]
    if all(signature(old) == signature(new) for old,new in mapping.items()):
        return False
    if shared:
        raise ValueError('The moved slots have different expressions in creature metadata shared with another collection.')
    for old,new in mapping.items():
        for _,index in expressions.get(old,()):
            index.set('value',hex(new))
    return True


def export_changes(assets, candidates, read, cache):
    from native_assets import bridge
    paths, patches, slots = {}, {}, {}
    for (resource, prefix, component), ymt, rows in plans(assets, candidates):
        mapping = {old: new for new, (old, _) in rows if old != new}
        if not mapping:
            continue
        for new, (old, item) in rows:
            if old in mapping:
                slots[item['id']] = new
        records = [asset for asset in assets if asset.get('resourceName') == resource and asset.get('resourcePath')]
        expression_owners = defaultdict(set)
        for asset in records:
            path = asset['resourcePath']
            moved = renamed(path, prefix, component, mapping)
            if moved != path and path.casefold().endswith(('.ydd', '.ytd', '.yld')):
                if path.casefold().endswith('.yld'):
                    raise ValueError('Reordering drawables with linked cloth is unavailable.')
                paths[resource, path] = moved
            elif path.casefold().endswith('.meta'):
                key = resource, path
                try:
                    root = ET.fromstring(patches[key] if key in patches else read(asset))
                except ET.ParseError:
                    continue
                if root.tag == 'ShopPedApparel':
                    expression = (root.findtext('creatureMetaData') or '').strip().casefold()
                    if expression:
                        expression_owners[expression].add((root.findtext('fullDlcName') or '').strip().casefold())
                if update_meta(root, prefix, component, mapping):
                    patches[key] = ET.tostring(root, encoding='utf-8', xml_declaration=True)
        with tempfile.TemporaryDirectory(dir=cache, prefix='drawable-order-') as staging:
            folder = Path(staging)
            path = ymt['resourcePath']
            key = resource, path
            original = folder / filename(path)
            original.write_bytes(patches[key] if key in patches else read(ymt))
            bridge('decode', original, folder)
            xml = original.with_suffix('.ymt.xml')
            root = ET.parse(xml).getroot()
            update_variation(root, component, mapping)
            ET.ElementTree(root).write(xml, encoding='utf-8', xml_declaration=True)
            output = folder / 'encoded'
            bridge('encode', xml, output)
            patches[key] = (output / original.name).read_bytes()
            for asset in records:
                path = asset['resourcePath']
                name = Path(filename(path))
                owners = expression_owners.get(name.stem.casefold(), ())
                if name.suffix.casefold() != '.ymt' or registration_prefix(prefix) not in owners:
                    continue
                key = resource,path
                expression = folder/name
                expression.write_bytes(patches[key] if key in patches else read(asset))
                bridge('decode',expression,folder)
                xml = expression.with_suffix('.ymt.xml')
                root = ET.parse(xml).getroot()
                if update_expressions(root,component,mapping,len(owners)>1):
                    ET.ElementTree(root).write(xml,encoding='utf-8',xml_declaration=True)
                    bridge('encode-rbf',xml,output)
                    patches[key] = (output/name).read_bytes()
    return paths, patches, slots
