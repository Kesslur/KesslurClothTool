"""Recover color uploads duplicated into material maps by legacy variation tools."""
from pathlib import Path
import filecmp
import hashlib
import json
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET

import native_assets as native


def recover_legacy_variation_colors(project, item, data, path, store_file):
    if (item.get('toolReport') or {}).get('operation') != 'add-variation':
        return None
    scope = item.get('sourceResource')
    if not isinstance(scope, str) or not scope.startswith('edit:'):
        return None

    records = project['assets']
    source = next((record for record in records if record['id'] == item.get('nativeSource')
                   and record['name'] == item.get('sourceName') and record.get('resourceName') == scope), None)
    if source is None or not any(record['id'] == item.get('nativeTarget') and record['name'] == item.get('targetName')
                                 and record.get('resourceName') == item.get('targetResource') for record in records):
        return None
    textures = native.companion_textures(source['name'], [record for record in records if record.get('resourceName') == scope], True)
    if not textures:
        return None

    cache = Path(data) / 'native-cache'
    model = native.decoded_model(path(source['id']), cache, content_digest=source['id'])
    root = ET.parse(model / 'clothing.ydd.xml').getroot()
    embedded = {
        node.findtext('Name', '').casefold(): model / Path(node.findtext('FileName')).name
        for node in root.findall('.//ShaderGroup/TextureDictionary/Item') if node.findtext('FileName')
    }
    bindings = set()
    for shader in root.findall('.//ShaderGroup/Shaders/Item'):
        color, normal, specular = (shader.findtext(f"Parameters/Item[@name='{sampler}']/Name", '')
                                   for sampler in ('DiffuseSampler', 'BumpSampler', 'SpecSampler'))
        if color and not native.is_garment_design(color):
            bindings.add((color, normal, specular))
    if len(bindings) != 1:
        return None
    color, normal, specular = bindings.pop()
    original_maps = {normal.casefold(), specular.casefold()}
    if (len(original_maps) != 2 or color.casefold() in embedded or native.material_map_name(color)
            or not all(name in embedded and embedded[name].is_file() for name in original_maps)):
        return None

    replaced = []
    for asset in textures:
        letter = native.clothing_info(asset['name'])['letter']
        if not letter or not asset['name'].casefold().endswith(f'_{letter}_uni.ytd'):
            continue
        folder, metadata = native.decoded_texture_dictionary(path(asset['id']), cache)
        nodes = ET.parse(metadata).getroot().findall('Item')
        names = {node.findtext('Name', '').casefold() for node in nodes}
        if len(nodes) != 2 or names != {f'{name}_crv_{letter}' for name in original_maps}:
            continue
        if any(node.findtext('Usage') != 'DIFFUSE' or node.findtext('Format') != 'D3DFMT_DXT5'
               or not node.findtext('FileName') for node in nodes):
            continue

        # The old writer put the same uploaded image into every falsely tagged
        # diffuse entry. Verify that signature against the real embedded maps.
        first, second = (folder / Path(node.findtext('FileName')).name for node in nodes)
        if (not first.is_file() or not second.is_file() or not filecmp.cmp(first, second, shallow=False)
                or any(filecmp.cmp(first, embedded[name], shallow=False) for name in original_maps)):
            continue
        name = re.sub(r'(_diff_\d{3,4}_)[a-z]', lambda match: match[1] + letter, color, flags=re.I)
        compiled = compile_variation(cache, asset['id'], name, nodes[0], first)
        record = {**asset, **store_file(asset['name'], compiled), 'resourceName': scope}
        replaced.append({'oldId': asset['id'], 'asset': record})
    if not replaced:
        return None

    mapping = {entry['oldId']: entry['asset']['id'] for entry in replaced}
    result = item.copy()
    if item.get('nativeTextureSource') in mapping:
        result['nativeTextureSource'] = mapping[item['nativeTextureSource']]
    if item.get('disabledVariations'):
        result['disabledVariations'] = [mapping.get(identity, identity) for identity in item['disabledVariations']]
    if item.get('textureVariations'):
        result['textureVariations'] = {mapping.get(identity, identity): value for identity, value in item['textureVariations'].items()}
    report = {**item['toolReport'], 'operation': 'recover-legacy-variation-colors', 'recovered': len(replaced)}
    result['toolReport'] = report
    return {'item': result, 'assets': [entry['asset'] for entry in replaced], 'replaced': replaced, 'report': report}


def compile_variation(cache, asset_id, name, node, source):
    identity = hashlib.sha256(json.dumps([1, asset_id, name]).encode()).hexdigest()
    compiled = cache / 'recovered-variation-colors' / (identity + '.ytd')
    with native.cache_lock(compiled):
        if not compiled.is_file():
            compiled.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='variation-color-', dir=compiled.parent) as temporary:
                work = Path(temporary)
                shutil.copyfile(source, work / 'color.dds')
                dictionary = ET.Element('TextureDictionary')
                dictionary.append(node)
                node.find('Name').text = name
                node.find('FileName').text = 'color.dds'
                xml = work / 'variation.ytd.xml'
                ET.ElementTree(dictionary).write(xml, encoding='utf-8', xml_declaration=True)
                native.compile_texture_dictionary(xml, work / 'compiled')
                (work / 'compiled' / 'variation.ytd').replace(compiled)
    return compiled
