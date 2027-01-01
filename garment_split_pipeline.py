"""Create independent native clothing items from a fitted garment drawable."""
import re
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import native_assets as native
import work_progress
from pack_builder import TEXTURE_RACES


SPLITS = {
    'lowr': ('shoes', (('lowr', 'legs', 'Pants'), ('feet', 'feet', 'Shoes'))),
    'jbib': ('hands', (('jbib', 'tops', 'Jacket'), ('uppr', 'tops', 'Hands'))),
    'uppr': ('hands', (('jbib', 'tops', 'Jacket'), ('uppr', 'tops', 'Hands'))),
}


def split_kind(project, item):
    if item.get('component') not in SPLITS or not item.get('nativeSource') or item.get('reserveDrawable'):
        raise ValueError('Choose rigged GTA pants or a jacket with integrated shoes or hands.')
    if item.get('clothSource'):
        raise ValueError('A garment with linked cloth physics cannot be split.')
    if project.get('ped') or project.get('customPed') or item.get('isPedBody'):
        raise ValueError('Garment splitting requires the GTA freemode skeleton.')
    return SPLITS[item['component']]


def active_index(item, textures):
    active = item.get('nativeTextureSource')
    slot = item.get('nativeTextureSlot')
    if type(slot) is int and 0 <= slot < len(textures) and textures[slot]['id'] == active:
        return slot
    return next((index for index, texture in enumerate(textures) if texture['id'] == active), 0)


class CuffMaterial:
    """Match the cuff sampler and each existing colour dictionary in one edit."""

    def __init__(self, folder, textures):
        self.folder = folder
        self.paths = [folder / 'textures' / str(index) / asset['name']
                      for index, asset in enumerate(textures)]
        self.textures = textures
        self.fabric = None
        self.name = None
        self.attempted = False

    def __call__(self, drawable, output, old_shaders, seams):
        from garment_cuff_fabric import derive_cuff_fabric
        from garment_cuff_material import attach_patterned_cuff_shader
        from tool_pipeline import decode_variants

        self.attempted = True
        shaders = drawable.findall('ShaderGroup/Shaders/Item')
        samplers = {name for shader in shaders
                    if (name := shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name"))
                    and not native.is_garment_cuff(name) and not native.is_garment_design(name)}
        try:
            self.variants = decode_variants(self.folder, self.textures) if self.textures else []
        except (OSError, ValueError):
            self.variants = []
        self.fabric = derive_cuff_fabric(drawable, self.folder, seams)
        if self.fabric is None:
            for variant in self.variants:
                sources = {native.texture_path(self.folder, sampler).name.casefold(): image
                           for sampler in samplers if (image := self.variant_diffuse(variant, sampler, len(samplers)==1))}
                self.fabric = derive_cuff_fabric(drawable, self.folder, seams, external_textures=sources)
                if self.fabric is not None:
                    break
        if self.fabric is None:
            return None
        self.allow_canonical = len(samplers)==1
        shader, self.name = attach_patterned_cuff_shader(drawable, output, self.fabric.image, old_shaders)
        return shader, self.fabric.metres, self.fabric.metres

    @staticmethod
    def variant_diffuse(variant, sampler, allow_canonical):
        nodes = ET.parse(variant['xml']).getroot().findall('Item')
        exact = next((node for node in nodes if node.findtext('Name', '').casefold()==sampler.casefold()), None)
        if exact is None and allow_canonical:
            candidates = [node for node in nodes if not native.material_map_name(node.findtext('Name', ''))
                          and re.fullmatch(r'lowr_diff_\d{3,4}_[a-z](?:_.*)?', node.findtext('Name', ''), re.I)]
            if len(candidates)==1:
                exact = candidates[0]
        if exact is None:
            return None
        filename = Path(exact.findtext('FileName', '')).name
        path = variant['folder'] / filename
        return path if filename and path.is_file() else None

    def patterned_paths(self, work):
        from garment_cuff_material import put_cuff_texture
        from tool_pipeline import place_immutable

        paths = self.paths.copy()
        if not self.name:
            return paths
        for index, variant in enumerate(self.variants):
            source = self.variant_diffuse(variant, self.fabric.sampler, self.allow_canonical)
            if source is None:
                continue
            try:
                swatch = self.fabric.variant(source)
            except (OSError, ValueError):
                continue
            variant_dir = work / 'cuff-variants' / str(index)
            variant_dir.mkdir(parents=True)
            tree = ET.parse(variant['xml'])
            dictionary = tree.getroot()
            for node in list(dictionary):
                if node.findtext('Name', '').casefold()==self.name:
                    dictionary.remove(node)
            for image in variant['folder'].glob('*.dds'):
                if image.stem.casefold()!=self.name:
                    place_immutable(image, variant_dir / image.name)
            put_cuff_texture(dictionary, variant_dir, self.name, swatch)
            xml = variant_dir / (variant['name']+'.xml')
            tree.write(xml, encoding='utf-8', xml_declaration=True)
            native.compile_texture_dictionary(xml, variant_dir / 'compiled')
            paths[index] = variant_dir / 'compiled' / variant['name']
        return paths


def split_item(item, model, scope, component, slot, label, gender, variants, titles, selected, report):
    return {
        'id': str(uuid.uuid4()),
        'name': f"{item['name']} ({label})",
        'gender': gender,
        'genderConfirmed': True,
        'slot': slot,
        'component': component,
        'model': model['id'],
        'nativeSource': model['id'],
        'sourceName': model['name'],
        'sourceResource': scope,
        'order': item.get('order', 0),
        'sample': False,
        'visible': item.get('visible', False),
        'bound': True,
        'isResourceItem': False,
        'forceNew': True,
        'splitFrom': item['id'],
        'toolReport': dict(report),
        'fit': {'position': [0, 0, 0], 'rotation': [0, 0, 0], 'scale': [1, 1, 1]},
        'colour': '#ffffff',
        'roughness': item.get('roughness', .8),
        'roughnessEdited': bool(item.get('roughnessEdited')),
        'nativeTextureSource': variants[selected]['id'] if variants else None,
        'nativeTextureSlot': selected if variants else None,
        'textureSlotOrder': [variant['name'] for variant in variants],
        'textureVariationNames': titles,
    }


def split(project, item, source, textures, folder, store_file):
    from garment_split import partition_drawable

    part, targets = split_kind(project, item)
    if not source['name'].lower().endswith('.ydd'):
        raise ValueError('Convert or import this garment as a native GTA drawable first.')
    if len(textures) > 26:
        raise ValueError('Remove surplus texture variations before splitting this garment.')
    gender = item.get('gender') or project.get('gender') or 'male'
    match = re.search(r'_([urm])\.ydd$', source['name'], re.IGNORECASE)
    suffix = match[1].lower() if match else 'u'
    selected = active_index(item, textures)
    source_titles = item.get('textureVariationNames') or {}

    with tempfile.TemporaryDirectory(prefix='split-', dir=folder) as scratch:
        work = Path(scratch)
        xmls = [work / f'{component}_000_{suffix}.ydd.xml' for component, _, _ in targets]
        work_progress.update('Separating the native geometry', 0, 3)
        report = partition_drawable(folder / 'input.ydd.xml', *xmls, part)
        report.update(operation='split-garment', changed=True, variations=len(textures))
        cuff_material = CuffMaterial(folder, textures)
        if part == 'shoes':
            from garment_cuffs import CuffSeamError, extend_cuffs

            work_progress.update('Checking the pants cuffs', 0, 3)
            fitted = work / 'extended-cuffs.ydd.xml'
            try:
                report['cuffs'] = extend_cuffs(xmls[0], fitted, xmls[1], material=cuff_material)
            except CuffSeamError as error:
                report['cuffIssue'] = str(error)
            else:
                if report['cuffs']['addedTriangles']:
                    fitted.replace(xmls[0])
        compiled = work / 'compiled'
        for index, xml in enumerate(xmls, 1):
            tree = ET.parse(xml)
            tree.getroot().find('./Item/Name').text = xml.name.removesuffix('.ydd.xml')
            tree.write(xml, encoding='utf-8', xml_declaration=True)
            work_progress.update('Compiling ' + targets[index - 1][2].lower(), index, 3)
            native.bridge('encode', xml, compiled, original_model=folder / 'input.ydd')

        # Each component keeps its source colour slots. The pants slots also
        # carry the cuff swatch sampled from that variation's fabric.
        pants_textures = cuff_material.patterned_paths(work)
        items, assets = [], []
        for xml, (component, slot, label) in zip(xmls, targets):
            scope = 'edit:' + uuid.uuid4().hex
            model_name = xml.name.removesuffix('.xml')
            model = {**store_file(model_name, compiled / model_name), 'resourceName': scope}
            variants, titles = [], {}
            variant_paths = pants_textures if component == 'lowr' else cuff_material.paths
            for index, (original, variant_path) in enumerate(zip(textures, variant_paths)):
                race = Path(original['name']).stem.rsplit('_', 1)[-1].casefold()
                if race not in TEXTURE_RACES:
                    race = 'whi' if suffix == 'r' else 'uni'
                name = f'{component}_diff_000_{chr(97 + index)}_{race}.ytd'
                variants.append({**store_file(name, variant_path), 'resourceName': scope})
                if title := source_titles.get(original['name']):
                    titles[name] = title
            piece_report = report if component == 'lowr' else {key: value for key, value in report.items()
                                                               if key not in ('cuffs', 'cuffIssue')}
            items.append(split_item(item, model, scope, component, slot, label, gender, variants, titles, selected, piece_report))
            assets.extend([model, *variants])
    work_progress.update('Saved both garments', 3, 3)
    return {'items': items, 'assets': assets, 'report': report}


def validate_cuff_repair(project, item):
    split_kind(project, item)
    if item.get('component') != 'lowr' or not item.get('splitFrom') or item.get('integratedFootwear'):
        raise ValueError('Choose the pants piece created by separating the built-in shoes.')


def repair_cuffs(project, item, source, textures, folder, data, path, store_file):
    from garment_cuffs import extend_cuffs, retile_cuffs
    from tool_pipeline import finish

    boot_sources = {piece['nativeSource'] for piece in project['items']
                    if piece.get('component') == 'feet' and piece.get('splitFrom') == item['splitFrom']
                    and piece.get('gender') == item.get('gender') and piece.get('nativeSource')}
    shoe_xml = None
    if len(boot_sources) == 1:
        boot_source = boot_sources.pop()
        try:
            boot_file = path(boot_source)
            shoe_xml = native.decoded_model(boot_file, Path(data) / 'native-cache',
                                            content_digest=boot_source) / 'clothing.ydd.xml'
        except (OSError, ValueError):
            pass
    with tempfile.TemporaryDirectory(prefix='cuffs-', dir=folder) as scratch:
        work = Path(scratch)
        output = work / 'result.ydd.xml'
        cuff_material = CuffMaterial(folder, textures)
        input_xml = folder / 'input.ydd.xml'
        work_progress.update('Fitting the pants cuffs', 0, 2)
        cuffs = retile_cuffs(input_xml, output, cuff_material)
        remapped = cuffs.get('remappedVertices', 0)
        if not remapped and not cuff_material.attempted:
            cuffs = extend_cuffs(input_xml, output, shoe_xml, material=cuff_material)
        report = {'operation': 'fix-pant-cuffs', 'cuffs': cuffs, 'changed': False}
        if not remapped and not cuffs.get('addedTriangles'):
            if cuff_material.attempted:
                report['cuffIssue'] = 'Could not find a usable fabric texture near the pants cuffs.'
            return {'report': report}
        work_progress.update('Compiling the pants', 1, 2)
        compiled = work / 'compiled'
        native.bridge('encode', output, compiled, original_model=folder / 'input.ydd')
        variants = [{**asset, 'path': variant_path, 'oldId': asset['id']}
                    for asset, variant_path in zip(textures, cuff_material.patterned_paths(work))]
        result = finish(project, item, source, compiled / 'result.ydd', variants, store_file, report)
        if variants:
            selected = active_index(item, textures)
            result['item'].update(nativeTextureSlot=selected,
                                  nativeTextureSource=result['assets'][selected+1]['id'])
        else:
            result['item']['nativeTextureSlot'] = None
    work_progress.update('Saved the pants cuffs', 2, 2)
    return result
