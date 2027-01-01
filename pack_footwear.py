"""Package a transparent FiveM footwear drawable and link it to fitted pants."""
from collections import defaultdict
import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import native_assets as native
from pack_builder import COMPONENTS, metadata, text, value


RUNTIME = 'clothroom_footwear_runtime'
PAIR_FILE = 'integrated-footwear.json'
PAIR_METADATA = 'clothroom_footwear_pairs'
PANTS = COMPONENTS.index('lowr')
FEET = COMPONENTS.index('feet')


def integrated_pants(item):
    return (item.get('integratedFootwear') is True and not item.get('reserveDrawable')
            and not item.get('isPedBody') and bool(item.get('nativeSource')))


def carrier_name(project, occupied):
    taken = {name.casefold() for name in occupied}
    stamp = hashlib.sha256(project['id'].encode()).hexdigest()[:10]
    base = 'clothroom_boots_' + stamp
    candidate = base
    suffix = 1
    while candidate in taken:
        suffix += 1
        candidate = f'{base}_{suffix}'
    return candidate


def _clear_footwear(folder):
    from PIL import Image
    from studio_native import put_image

    # Keep a valid skinned drawable, even in an export made without installed
    # game assets. This triangle has zero area and its diffuse has zero alpha.
    root = ET.Element('DrawableDictionary')
    drawable = ET.SubElement(root, 'Item')
    text(drawable, 'Name', 'feet_000_u')
    ET.SubElement(drawable, 'BoundingSphereCenter', x='.001', y='0', z='0')
    value(drawable, 'BoundingSphereRadius', '.001')
    ET.SubElement(drawable, 'BoundingBoxMin', x='0', y='0', z='0')
    ET.SubElement(drawable, 'BoundingBoxMax', x='.002', y='0', z='0')
    for lod in ('High', 'Med', 'Low', 'Vlow'):
        value(drawable, 'LodDist' + lod, 9998)
        value(drawable, 'Flags' + lod, int(lod == 'High'))

    group = ET.SubElement(drawable, 'ShaderGroup')
    dictionary = ET.SubElement(group, 'TextureDictionary')
    shaders = ET.SubElement(group, 'Shaders')
    shader = ET.SubElement(shaders, 'Item')
    text(shader, 'Name', 'ped_alpha')
    text(shader, 'FileName', 'ped_alpha.sps')
    value(shader, 'RenderBucket', 1)
    image_name = 'feet_diff_000_a_uni'
    parameters = ET.SubElement(shader, 'Parameters')
    text(ET.SubElement(parameters, 'Item', name='DiffuseSampler', type='Texture'), 'Name', image_name)
    for sampler in ('TextureSamplerDiffPal', 'VolumeSampler', 'BumpSampler', 'SpecSampler'):
        ET.SubElement(parameters, 'Item', name=sampler, type='Texture')
    texture = ET.SubElement(dictionary, 'Item')
    text(texture, 'Name', image_name)
    text(texture, 'Usage', 'DIFFUSE')
    value(texture, 'Unk32', 128)
    value(texture, 'ExtraFlags', 0)
    put_image(texture, Image.new('RGBA', (4, 4)), folder / (image_name + '.dds'))

    models = ET.SubElement(drawable, 'DrawableModelsHigh')
    model = ET.SubElement(models, 'Item')
    for tag, number in [('RenderMask', 255), ('Flags', 1), ('HasSkin', 1), ('BoneIndex', 0), ('Unknown1', 128)]:
        value(model, tag, number)
    geometry = ET.SubElement(ET.SubElement(model, 'Geometries'), 'Item')
    value(geometry, 'ShaderIndex', 0)
    ET.SubElement(geometry, 'BoundingBoxMin', x='0', y='0', z='0', w='0')
    ET.SubElement(geometry, 'BoundingBoxMax', x='.002', y='0', z='0', w='.002')
    text(geometry, 'BoneIDs', '0')
    vertex_buffer = ET.SubElement(geometry, 'VertexBuffer')
    value(vertex_buffer, 'Flags', 0)
    layout = ET.SubElement(vertex_buffer, 'Layout', type='GTAV1')
    for semantic in ('Position', 'BlendWeights', 'BlendIndices', 'Normal', 'Colour0', 'TexCoord0', 'Tangent'):
        ET.SubElement(layout, semantic)
    rows = [f'{x} 0 0   255 0 0 0   0 0 0 0   0 0 1   255 255 255 255   0 0   1 0 0 1'
            for x in (0, .001, .002)]
    text(vertex_buffer, 'Data', '\n' + '\n'.join(rows) + '\n')
    text(ET.SubElement(geometry, 'IndexBuffer'), 'Data', '0 1 2')
    variation = ET.Element('TextureDictionary')
    variation.append(copy.deepcopy(texture))
    model_xml = folder / 'feet_000_u.ydd.xml'
    variation_xml = folder / (image_name + '.ytd.xml')
    ET.ElementTree(root).write(model_xml, encoding='utf-8', xml_declaration=True)
    ET.ElementTree(variation).write(variation_xml, encoding='utf-8', xml_declaration=True)
    compiled = folder / 'compiled'
    native.bridge('encode', model_xml, compiled)
    native.compile_texture_dictionary(variation_xml, compiled)
    return (compiled / 'feet_000_u.ydd').read_bytes(), (compiled / (image_name + '.ytd')).read_bytes()


def build(project, catalog, outfits, occupied, cache):
    flagged = {item['id'] for item in project['items'] if integrated_pants(item)}
    pants = [entry for entry in catalog if entry['id'] in flagged and entry['component'] == PANTS
             and not entry['prop'] and entry['gender'] in ('male', 'female')]
    if not pants:
        return {}, []
    if any(name.casefold() == RUNTIME for name in occupied):
        raise ValueError('An existing FiveM resource uses the reserved automatic footwear resource name: ' + RUNTIME)
    carrier = carrier_name(project, occupied)

    feet = {'collection': carrier, 'drawable': 0, 'texture': 0}
    ped_name = (project.get('customPed') or {}).get('name')
    pairs = defaultdict(dict)
    genders = {}
    paired_ids = {entry['id'] for entry in pants}
    for entry in pants:
        ped = ped_name or ('mp_f_freemode_01' if entry['gender'] == 'female' else 'mp_m_freemode_01')
        genders[ped] = entry['gender']
        pairs[ped][(entry['collection'], entry['drawable'])] = {
            'model': ped, 'collection': entry['collection'], 'drawable': entry['drawable'], 'footwear': feet
        }
        entry['integratedFootwear'] = feet
    for outfit in outfits:
        for entry in outfit['items']:
            if entry['id'] in paired_ids:
                entry['integratedFootwear'] = feet

    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    files = {}
    shops = []
    with TemporaryDirectory(prefix='footwear-', dir=cache) as directory:
        folder = Path(directory)
        blank_model, blank_variation = _clear_footwear(folder)
        for ped, gender in sorted(genders.items()):
            full = ped + '_' + carrier
            ymt = folder / (full + '.ymt.xml')
            ET.ElementTree(metadata(carrier, [{'component': FEET, 'drawable': 0, 'textures': 1, 'suffix': 'u'}])).write(
                ymt, encoding='utf-8', xml_declaration=True)
            native.bridge('encode', ymt, folder / 'compiled')
            stream = f'{carrier}/stream/{full}'
            files[stream + '.ymt'] = (folder / 'compiled' / (full + '.ymt')).read_bytes()
            files[stream + '^feet_000_u.ydd'] = blank_model
            files[stream + '^feet_diff_000_a_uni.ytd'] = blank_variation
            shop = ET.Element('ShopPedApparel')
            for tag, content in [('pedName', ped), ('dlcName', carrier), ('fullDlcName', full),
                                 ('eCharacter', 'SCR_CHAR_MULTIPLAYER_F' if gender == 'female' else 'SCR_CHAR_MULTIPLAYER')]:
                text(shop, tag, content)
            for tag in ('creatureMetaData', 'pedOutfits', 'pedComponents', 'pedProps'):
                ET.SubElement(shop, tag)
            shop_file = full + '_shop.meta'
            files[f'{carrier}/{shop_file}'] = ET.tostring(shop, encoding='utf-8', xml_declaration=True)
            shops.append(shop_file)
    header = "fx_version 'cerulean'\ngame 'gta5'\n"
    files[f'{carrier}/fxmanifest.lua'] = (
        header + f"{PAIR_METADATA} '{PAIR_FILE}'\nfiles {{\n  '{PAIR_FILE}',\n"
        + ''.join(f"  '{shop}',\n" for shop in shops) + '}\n'
        + ''.join(f"data_file 'SHOP_PED_APPAREL_META_FILE' '{shop}'\n" for shop in shops)
    ).encode()
    records = [record for by_drawable in pairs.values() for record in by_drawable.values()]
    files[f'{carrier}/{PAIR_FILE}'] = json.dumps({'pairs': records}, indent=2).encode()
    files[f'{RUNTIME}/fxmanifest.lua'] = (header + "client_script 'client.lua'\n").encode()
    files[f'{RUNTIME}/client.lua'] = (Path(__file__).resolve().parent / 'fivem/clothroom_integrated_footwear.lua').read_bytes()
    return files, [carrier, RUNTIME]
