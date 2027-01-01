"""Native fabric materials for the extension beneath a split trouser cuff."""
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from studio_native import put_image


_KNIT_NAME = 'cr_split_cuff_sock'
_FABRIC_NAME = 'cr_split_cuff_fabric'
_SIZE = 128


def _knit_image():
    pixels = []
    for y in range(_SIZE):
        v = math.tau*y/_SIZE
        for x in range(_SIZE):
            u = math.tau*x/_SIZE
            rib = 5*math.cos(24*u)
            stitch = 2*math.cos(24*u+48*v) + 1.5*math.cos(48*v)
            value = round(50 + rib + stitch)
            pixels.append((value, value+1, value-2, 255))
    image = Image.new('RGBA', (_SIZE, _SIZE))
    image.putdata(pixels)
    return image


def _material_group(drawable):
    group = drawable.find('ShaderGroup')
    if group is None:
        raise ValueError('The native garment needs a shader group for the cuff material.')
    shaders = group.find('Shaders')
    if shaders is None:
        raise ValueError('The native garment has no available shader slot for the cuffs.')
    dictionary = group.find('TextureDictionary')
    if dictionary is None:
        dictionary = ET.SubElement(group, 'TextureDictionary')
    return shaders, dictionary


def put_cuff_texture(dictionary, directory, name, fabric):
    image = ET.SubElement(dictionary, 'Item')
    ET.SubElement(image, 'Name').text = name
    ET.SubElement(image, 'Usage').text = 'DIFFUSE'
    ET.SubElement(image, 'Unk32', value='128')
    ET.SubElement(image, 'ExtraFlags', value='0')
    put_image(image, fabric, Path(directory)/(name+'.dds'), 'DXT1')


def _allocate_name(dictionary, prefix):
    existing = {item.findtext('Name', '').casefold() for item in dictionary.findall('Item')}
    name = prefix
    suffix = 1
    while name in existing:
        name = f'{prefix}_{suffix}'
        suffix += 1
    return name


def _append_shader(shaders, name):
    if len(shaders) >= 256:
        raise ValueError('The native garment has no available shader slot for the cuffs.')
    index = len(shaders)
    shader = ET.SubElement(shaders, 'Item')
    ET.SubElement(shader, 'Name').text = 'ped_default'
    ET.SubElement(shader, 'FileName').text = 'ped_default.sps'
    ET.SubElement(shader, 'RenderBucket', value='0')
    parameters = ET.SubElement(shader, 'Parameters')
    diffuse = ET.SubElement(parameters, 'Item', name='DiffuseSampler', type='Texture')
    ET.SubElement(diffuse, 'Name').text = name
    for sampler in ('TextureSamplerDiffPal', 'VolumeSampler', 'BumpSampler', 'SpecSampler'):
        ET.SubElement(parameters, 'Item', name=sampler, type='Texture')
    for key, values in (
        ('umGlobalParams', (.0025, .0025, 7, 7)),
        ('envEffFatThickness', (25, 25, 0, 0)),
        ('specularIntensityMult', (.035, 0, 0, 0)),
        ('specularFalloffMult', (75, 0, 0, 0)),
        ('specularFresnel', (.25, 0, 0, 0)),
        ('bumpiness', (0, 0, 0, 0)),
        ('detailSettings', (.1, .3, 100, 0)),
        ('StubbleControl', (2, .6, 0, 0)),
    ):
        ET.SubElement(parameters, 'Item', {'name': key, 'type': 'Vector',
                                         **{axis: str(value) for axis, value in zip('xyzw', values)}})
    return index


def attach_cuff_shader(drawable, output_xml):
    shaders, dictionary = _material_group(drawable)
    name = _allocate_name(dictionary, _KNIT_NAME)
    put_cuff_texture(dictionary, Path(output_xml).parent, name, _knit_image())
    return _append_shader(shaders, name)


def attach_patterned_cuff_shader(drawable, output_xml, fabric, old_indices):
    shaders, dictionary = _material_group(drawable)
    name = _allocate_name(dictionary, _FABRIC_NAME)
    put_cuff_texture(dictionary, Path(output_xml).parent, name, fabric)
    if not old_indices:
        return _append_shader(shaders, name), name

    old_names = set()
    for index in old_indices:
        sampler = shaders[index].find("Parameters/Item[@name='DiffuseSampler']/Name")
        old_names.add(sampler.text)
        sampler.text = name
    used = {node.text for node in shaders.findall('Item/Parameters/Item/Name')}
    for item in list(dictionary):
        if item.findtext('Name') in old_names-used:
            dictionary.remove(item)
    return min(old_indices), name
