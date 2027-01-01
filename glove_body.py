"""Keep the native freemode body when a rig replaces only the gloves."""
from collections import defaultdict
import copy
import hashlib
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET

import numpy as np

import native_assets as native
from garment_cuffs import _boundary_loops, _indexed_geometry
from garment_split import _bind_bones, _set_bounds
from native_tools import LEVELS, geometries
from psk_armor import fitted_normals
import stock_assets


_SKIN_PREFIX = 'cr_glove_body_skin_'
_MAP_PREFIX = 'cr_glove_body_map_'
_BARE_BODY = 15


def _load_stock_body(gender, style):
    catalog = stock_assets.body_selection_catalog(gender, {'uppr': style}, stock_assets.startup_catalog())
    choice = next((row for row in native.body_options(gender, catalog)['uppr'] if row['value'] == style), None)
    if not choice or not choice['lod'] or not choice['texturesUsable']:
        return None
    identity = choice['id']
    with native.cache_lock('stock:'+identity):
        result = stock_assets.extract_files(
            identity, lambda name, path: {'name': name, 'id': hashlib.sha256(path.read_bytes()).hexdigest()},
            preview=True, subset=catalog,
        )
        directory = native.DEFAULTS.parent/'stock-cache'/identity
        model = result['model']['name']
        body = ET.parse(directory/(model+'.xml')).getroot().find('Item')
        skin = []
        for texture in result['textures']:
            ytd = directory/texture['name']
            xml = ytd.with_name(ytd.name+'.xml')
            if not xml.is_file():
                native.bridge('decode', ytd, directory)
            skin.extend(ET.parse(xml).getroot().findall('Item'))
    if body is None or not body.findall('DrawableModelsHigh/Item/Geometries/Item'):
        return None
    return choice, model, body, skin, directory


def _stock_body(project, gender, style=None):
    if style is not None:
        if not ((type(style) is int and style >= 0) or
                (isinstance(style, str) and re.fullmatch(r'stock:[0-9a-f]{64}', style))):
            raise ValueError('Choose a visible GTA arms and torso style for the gloves.')
        result = _load_stock_body(gender, style)
        if result is None:
            raise ValueError('The chosen arms and torso style has no usable GTA upper-body mesh. Choose another style.')
        return result

    selected = project.get('bodyParts', {}).get(gender, {}).get('uppr', _BARE_BODY)
    for number in dict.fromkeys((selected, _BARE_BODY)):
        if number == -1:
            continue
        result = _load_stock_body(gender, number)
        if result is not None and _has_torso(result[2]):
            return result
    raise ValueError('The stock bare upper body could not be loaded for this gender.')


def _has_torso(drawable):
    high = drawable.findall('DrawableModelsHigh/Item/Geometries/Item')
    if not high:
        return False
    positions = np.concatenate([_indexed_geometry(geo)[2] for geo in high])
    chest = positions[(abs(positions[:, 0]) < .13) & (positions[:, 2] > .19)]
    return (positions[:, 0].min() < -.48 and positions[:, 0].max() > .48 and len(chest) > 30
            and np.ptp(chest[:, 1]) > .13 and np.ptp(chest[:, 2]) > .30)


def _closed_cuff(wrist, axis, surface):
    """Locate the first complete wrist section on a mesh with a joined cuff."""
    unit = np.eye(3)[np.argmin(abs(axis))]
    tangent = np.cross(axis, unit)
    tangent /= np.linalg.norm(tangent)
    basis = np.column_stack((tangent, np.cross(axis, tangent)))
    relative = surface-wrist
    along = relative@axis
    nearby = (along > -.24) & (along < .038) & (np.linalg.norm(relative@basis, axis=2) < .105)
    if not nearby.any():
        return None
    first = along[nearby].min()
    angles = np.linspace(0, 2*np.pi, 64, endpoint=False)
    directions = np.column_stack((np.cos(angles), np.sin(angles)))
    # Start at the proximal edge. Welded or capped bevels taper for a few
    # millimetres, so use the first section with a complete, plausible rim.
    for height in np.arange(first+.001, min(first+.028, .038), .0015):
        centre = wrist+height*axis
        cut = _cross_section(surface, centre, axis, basis)
        radii = _radial_edges(directions, cut)
        if np.isfinite(radii).all() and radii.min()>.012 and radii.max()<.086:
            rim = (directions*radii[:, None])@basis.T + centre
            return centre, axis, basis, rim
    return None


def _wrist_planes(rigged, gender, skin_sections=()):
    skeleton = rigged.find('Skeleton')
    if skeleton is None:
        template = next((native.DEFAULTS/gender).glob('mp_*_freemode_01.yft.xml'))
        bones, positions = _bind_bones(ET.parse(template).getroot().find('Drawable'))
    else:
        bones, positions = _bind_bones(rigged)
    high = [geo for geo in rigged.findall('DrawableModelsHigh/Item/Geometries/Item')
            if native.integer(geo, 'ShaderIndex', -1) not in skin_sections]
    if not high:
        raise ValueError('The fitted gloves have no high-detail geometry.')
    sections = [_indexed_geometry(geo) for geo in high]
    _, loops = _boundary_loops(sections)
    surface = None
    result = []
    for side in ('L', 'R'):
        elbow = positions.get(f'SKEL_{side}_Forearm')
        wrist = positions.get(f'SKEL_{side}_Hand')
        if elbow is None or wrist is None:
            raise ValueError('The fitted gloves require both native wrist and forearm bones.')
        axis = wrist-elbow
        length = np.linalg.norm(axis)
        if not .16 < length < .38:
            raise ValueError('The fitted gloves need a valid freemode wrist pose.')
        axis /= length
        cuffs = []
        for _, points in loops:
            centre = points.mean(axis=0)
            offset = centre-wrist
            along = float(offset @ axis)
            regular = points-centre
            radii = np.linalg.norm(regular - (regular@axis)[:, None]*axis, axis=1)
            area = abs(np.cross(regular, np.roll(regular, -1, axis=0)).sum(axis=0)@axis)*.5
            if (-.24 <= along <= .035 and np.linalg.norm(offset-along*axis) < .065
                    and .009 < np.mean(radii) < .085 and area > .0004 and np.ptp(regular@axis) < .08):
                cuffs.append((along, centre, points))
        if not cuffs:
            if surface is None:
                surface = np.concatenate([points[faces] for _, _, points, faces in sections])
            fallback = _closed_cuff(wrist, axis, surface)
            if fallback is None:
                raise ValueError('Could not trace both fitted glove openings around the native wrists.')
            result.append(fallback)
            continue
        _, centre, rim = min(cuffs, key=lambda cuff: cuff[0])
        _, _, frame = np.linalg.svd(rim-centre, full_matrices=False)
        normal = frame[2]*np.sign(frame[2]@axis)
        if normal@axis < .8:
            normal = axis
        tangent = frame[0]-normal*(frame[0]@normal)
        tangent /= np.linalg.norm(tangent)
        basis = np.column_stack((tangent, np.cross(normal, tangent)))
        result.append((centre, normal, basis, rim))
    return result, bones


def _cross_section(triangles, centre, normal, basis):
    relative = triangles-centre
    distance = relative@normal
    near = np.any(np.linalg.norm(relative, axis=2) < .13, axis=1)
    crossing = near & (distance.min(axis=1) < 0) & (distance.max(axis=1) >= 0)
    relative, distance = relative[crossing], distance[crossing]
    cut = [[] for _ in relative]
    for a, b in ((0, 1), (1, 2), (2, 0)):
        for i in np.flatnonzero((distance[:, a] < 0) != (distance[:, b] < 0)):
            da, db = distance[i, a], distance[i, b]
            cut[i].append((relative[i, a] + (relative[i, b]-relative[i, a])*da/(da-db))@basis)
    return np.asarray([edge for edge in cut if len(edge) == 2]).reshape(-1, 2, 2)


def _radial_edges(directions, segments, *, outer=False):
    """Intersect rays aimed from the wrist centre with its planar outline."""
    if not len(segments):
        return np.full(len(directions), np.nan)
    x, y = directions[:, 0, None], directions[:, 1, None]
    first, delta = segments[:, 0], segments[:, 1]-segments[:, 0]
    determinant = x*delta[:, 1] - y*delta[:, 0]
    safe = np.where(abs(determinant) > 1e-9, determinant, 1.)
    radius = (first[:, 0]*delta[:, 1]-first[:, 1]*delta[:, 0])/safe
    along = (first[:, 0]*y-first[:, 1]*x)/safe
    hit = (abs(determinant) > 1e-9) & (radius > 0) & (along >= -1e-6) & (along <= 1+1e-6)
    miss = -np.inf if outer else np.inf
    radii = np.where(hit, radius, miss)
    result = radii.max(axis=1) if outer else radii.min(axis=1)
    return np.where(np.isfinite(result), result, np.nan)


def _smoothstep(weight):
    weight = np.clip(weight, 0, 1)
    return weight*weight*(3-2*weight)


def _expand_aperture(points, opening, shift, stock_section):
    centre, normal, basis, rim = opening
    relative = points-centre
    along = relative@normal
    mask = (along > -.024) & (along < .045) & (np.linalg.norm(relative, axis=1) < .105)
    about = relative[mask]@basis
    radial = np.linalg.norm(about, axis=1)
    direction = about/np.maximum(radial[:, None], 1e-8)
    lip = (rim-centre)@basis
    radii = _radial_edges(direction, np.stack((lip, np.roll(lip, -1, axis=0)), axis=1))
    stock = _radial_edges(direction, stock_section-shift, outer=True)
    valid = np.isfinite(radii) & np.isfinite(stock) & (stock < .065) & (radial > 1e-8)
    # Add the radial difference through nearby layers so the cuff retains
    # its thickness and its distal palm and fingers stay in place.
    grow = np.where(valid, np.clip(stock*.96+.001-radii, 0, .034), 0)
    weight = _smoothstep((.045-along[mask])/.035)
    expanded = points.copy()
    expanded[mask] += ((direction*grow[:, None]+shift)*weight[:, None])@basis.T
    return expanded


def _cuff_sections(openings, stock):
    stock_meshes = [_indexed_geometry(geo)[2:] for geo in stock.findall('DrawableModelsHigh/Item/Geometries/Item')]
    surface = np.concatenate([points[faces] for points, faces in stock_meshes])
    return [_cross_section(surface, centre, normal, basis) for centre, normal, basis, _ in openings]


def _fit_cuffs(drawable, openings, sections):
    adjustments, planes = [], []
    for opening, section in zip(openings, sections):
        centre, normal, basis, rim = opening
        if not len(section):
            raise ValueError('The imported glove opening does not line up with the stock forearm.')
        bounds = section.reshape(-1, 2)
        shift = (bounds.min(axis=0)+bounds.max(axis=0))*.5
        length = np.linalg.norm(shift)
        if length > .016:
            shift *= .016/length
        adjusted_rim = _expand_aperture(rim, opening, shift, section)
        wrist = centre+shift@basis.T
        lip = (adjusted_rim-wrist)@basis
        planes.append((wrist+.008*normal, normal, basis, np.stack((lip, np.roll(lip, -1, axis=0)), axis=1)))
        adjustments.append((opening, shift, section))

    for level in LEVELS:
        for geo in drawable.findall(level+'/Item/Geometries/Item'):
            rows, columns, points, faces = _indexed_geometry(geo)
            fitted = points
            for arguments in adjustments:
                fitted = _expand_aperture(fitted, *arguments)
            changed = np.linalg.norm(fitted-points, axis=1)>1e-8
            if not changed.any():
                continue
            originals = native.vertex_text(geo).strip().splitlines()
            position = columns['Position']
            dirty = changed.copy()
            original_points = points.copy()
            rows[changed, position:position+3] = fitted[changed]
            if 'Normal' in columns:
                normal = columns['Normal']
                affected = np.unique(faces[changed[faces].any(axis=1)])
                previous = rows[:, normal:normal+3].copy()
                carried = np.asarray(fitted_normals(original_points, fitted, previous, faces)).reshape(-1, 3)
                rows[affected, normal:normal+3] = carried[affected]
                if 'Tangent' in columns:
                    tangent = columns['Tangent']
                    tangents = rows[affected, tangent:tangent+3]
                    directions = carried[affected]
                    tangents -= (tangents*directions).sum(axis=1)[:, None]*directions
                    rows[affected, tangent:tangent+3] = tangents/np.maximum(np.linalg.norm(tangents, axis=1)[:, None], 1e-8)
                dirty[affected] = True
            native.vertex_data(geo).text = '\n'+'\n'.join(
                ' '.join(format(v, '.9g') for v in row) if dirty[i] else originals[i]
                for i, row in enumerate(rows)
            )+'\n'
            _set_bounds(geo, fitted)
    return planes


def _tuck_skin(points, planes):
    """Blend the last centimetres of skin just inside the fitted glove rim."""
    output = points.copy()
    for centre, normal, basis, lip in planes:
        relative = output-centre
        axial = relative@normal
        mask = (axial > -.040) & (axial <= 1e-6) & (np.linalg.norm(relative, axis=1) < .105)
        radial = relative[mask]@basis
        lengths = np.linalg.norm(radial, axis=1)
        directions = radial/np.maximum(lengths[:, None], 1e-8)
        limit = _radial_edges(directions, lip)
        inward = np.where(np.isfinite(limit), np.clip(lengths-limit+.002, 0, .024), 0)
        weight = _smoothstep((axial[mask]+.040)/.031)
        output[mask] -= ((inward*weight)[:, None]*directions)@basis.T
    return output


def _mix(first, second, fraction, columns):
    row = first + (second-first)*fraction
    at, joints = columns['BlendWeights'], columns['BlendIndices']
    weights = defaultdict(float)
    for vertex, share in ((first, 1-fraction), (second, fraction)):
        for j in range(4):
            weights[int(vertex[joints+j])] += share*vertex[at+j]
    ranked = sorted(weights.items(), key=lambda pair: pair[1], reverse=True)[:4]
    total = 255 if max(first[at:at+4].sum(), second[at:at+4].sum()) > 1.5 else 1
    values = np.array([weight for _, weight in ranked])
    values = values*total/values.sum()
    if total == 255:
        quantized = values.astype(int)
        order = np.argsort(quantized-values)
        quantized[order[:255-quantized.sum()]] += 1
        values = quantized
    row[at:at+4] = np.pad(values, (0, 4-len(values)))
    row[joints:joints+4] = [joint for joint, _ in ranked]+[0]*(4-len(ranked))
    for tag, start in columns.items():
        if tag.startswith('Colour'):
            row[start:start+4] = np.around(row[start:start+4])
        elif tag in ('Normal', 'Tangent'):
            direction = row[start:start+3]
            length = np.linalg.norm(direction)
            if length > 1e-9:
                row[start:start+3] = direction/length
            if tag == 'Tangent':
                row[start+3] = first[start+3] if fraction < .5 else second[start+3]
    return row


def _clip_geometry(geometry, planes, shader_offset):
    rows, columns, points, triangles = _indexed_geometry(geometry)
    if not {'BlendIndices', 'BlendWeights'} <= columns.keys():
        raise ValueError('The stock upper body has no native skin weights.')
    data = native.vertex_data(geometry)
    originals = native.vertex_text(geometry).strip().splitlines()
    rows = list(rows)
    indices = triangles.tolist()
    at = columns['Position']
    for centre, normal, _, _ in planes:
        current = np.asarray(rows)
        relative = current[:, at:at+3]-centre
        distances = relative@normal
        touched = {}
        surviving = []
        for face in indices:
            if max(distances[face]) <= 0:
                surviving.append(face)
                continue
            cut = []
            for a, b in zip(face, face[1:]+face[:1]):
                da, db = distances[a], distances[b]
                if da <= 0:
                    cut.append(a)
                if (da < 0 < db) or (db < 0 < da):
                    edge = (min(a, b), max(a, b))
                    if edge not in touched:
                        new = _mix(rows[a], rows[b], da/(da-db), columns)
                        touched[edge] = len(rows)
                        rows.append(new)
                    cut.append(touched[edge])
            for i in range(1, len(cut)-1):
                surviving.append([cut[0], cut[i], cut[i+1]])
        indices = surviving
    if not indices:
        return None, len(triangles)
    ordered = sorted({i for face in indices for i in face})
    mapped = {vertex: index for index, vertex in enumerate(ordered)}
    retained = np.asarray([rows[i] for i in ordered])
    points = retained[:, at:at+3].copy()
    remaining = _tuck_skin(points, planes)
    retained[:, at:at+3] = remaining
    dirty = np.linalg.norm(remaining-points, axis=1) > 1e-8
    data.text = '\n'+'\n'.join(
        originals[index] if index < len(originals) and not dirty[i] else ' '.join(format(v, '.9g') for v in retained[i])
        for i, index in enumerate(ordered)
    )+'\n'
    geometry.find('IndexBuffer/Data').text = ' '.join(str(mapped[index]) for face in indices for index in face)
    shader_index = native.integer(geometry, 'ShaderIndex', -1)
    geometry.find('ShaderIndex').set('value', str(shader_offset+shader_index))
    _set_bounds(geometry, remaining)
    return remaining, len(triangles)-len(indices)


def _append_materials(drawable, stock, diffuse_nodes, stock_folder, work, *, tag=''):
    group = drawable.find('ShaderGroup')
    shaders = group.find('Shaders')
    stock_shaders = stock.findall('ShaderGroup/Shaders/Item')
    offset = len(shaders)
    if offset+len(stock_shaders)>256:
        raise ValueError('The drawable has too many materials to include its stock body.')
    dictionary = group.find('TextureDictionary')
    if dictionary is None:
        dictionary = ET.SubElement(group, 'TextureDictionary')
    diffuse_names = {name.casefold() for shader in stock_shaders
                     if (name := shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name"))}
    aliases = {}
    for entry in stock.findall('ShaderGroup/TextureDictionary/Item') + diffuse_nodes:
        old = entry.findtext('Name', '')
        filename = entry.findtext('FileName', '')
        if not old or not filename or old.casefold() in aliases:
            continue
        prefix = _SKIN_PREFIX if old.casefold() in diffuse_names else _MAP_PREFIX
        name = prefix + tag + str(len(aliases))
        aliases[old.casefold()] = name
        target = name+'.dds'
        shutil.copyfile(stock_folder/Path(filename).name, work/target)
        texture = copy.deepcopy(entry)
        texture.find('Name').text = name
        texture.find('FileName').text = target
        dictionary.append(texture)
    for source in stock_shaders:
        shader = copy.deepcopy(source)
        for sampler in shader.findall("Parameters/Item[@type='Texture']/Name"):
            if name := aliases.get(sampler.text.casefold()):
                sampler.text = name
        diffuse = shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name", '')
        if not diffuse.startswith(_SKIN_PREFIX):
            raise ValueError('The installed stock upper-body color texture is unavailable.')
        shaders.append(shader)
    return offset


def compose_glove_body(rigged_xml, output_xml, project, gender, folder, *, skin_sections=(), stock_style=None):
    """Append the current compatible bare torso and stock skin below the gloves."""
    tree = ET.parse(rigged_xml)
    drawables = tree.getroot().findall('Item')
    if len(drawables) != 1:
        raise ValueError('Choose a single drawable containing both fitted gloves.')
    drawable = drawables[0]
    openings, bones = _wrist_planes(drawable, gender, skin_sections)
    if len(bones) != 128:
        raise ValueError('Glove body composition requires the standard freemode bone palette.')
    choice, model, stock, diffuse, stock_folder = _stock_body(project, gender, stock_style)
    sections = _cuff_sections(openings, stock)
    bare_reference = None
    if stock_style is not None and any(not len(section) for section in sections):
        bare_reference = _stock_body(project, gender, _BARE_BODY)
        reference_sections = _cuff_sections(openings, bare_reference[2])
        sections = [section if len(section) else reference for section, reference in zip(sections, reference_sections)]
    planes = _fit_cuffs(drawable, openings, sections)
    offset = _append_materials(drawable, stock, diffuse, stock_folder, Path(folder))
    if skin_sections:
        from glove_skin import apply_donor_skin
        use_selected_skin = stock_style is None or model.lower().endswith('_r.ydd')
        if use_selected_skin:
            use_selected_skin = apply_donor_skin(drawable, stock, offset, skin_sections,
                                                allow_missing=stock_style is not None)
        if not use_selected_skin:
            _, _, bare, bare_diffuse, bare_folder = bare_reference or _stock_body(project, gender, _BARE_BODY)
            skin_offset = _append_materials(drawable, bare, bare_diffuse, bare_folder, Path(folder), tag='finger_')
            apply_donor_skin(drawable, bare, skin_offset, skin_sections)
    points = [_indexed_geometry(geo)[2] for _, geo in geometries(tree)]
    removed = 0
    for level in LEVELS:
        imported = drawable.find(level)
        if imported is None:
            continue
        donors = stock.findall(level+'/Item') or stock.findall('DrawableModelsHigh/Item')
        for donor in donors:
            portion = copy.deepcopy(donor)
            group = portion.find('Geometries')
            for geometry in group.findall('Item'):
                kept, count = _clip_geometry(geometry, planes, offset)
                removed += count
                if kept is not None:
                    points.append(kept)
                else:
                    group.remove(geometry)
            if len(group):
                imported.append(portion)
    if stock_style is None and removed <= 0:
        raise ValueError('The stock hands could not be safely cleared beneath the fitted gloves.')
    _set_bounds(drawable, np.concatenate(points))
    tree.write(output_xml, encoding='utf-8', xml_declaration=True)
    return {'stockBody': model, 'gloveBodyStyle': choice['value'], 'gloveBodyStyleLabel': choice['label'],
            'stockHandTrianglesRemoved': max(0, removed), 'stockSkinEmbedded': True}
