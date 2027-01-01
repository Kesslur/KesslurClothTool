"""Give retained fingerless-glove skin the freemode hand material and UVs."""

import re

import numpy as np

import native_assets as native
from garment_cuffs import _indexed_geometry
from rig_surface import RigSurface


def _finger_labels(drawable):
    labels = []
    for bone in drawable.findall('Skeleton/Bones/Item'):
        match = re.fullmatch(r'SKEL_([LR])_Finger([0-4])[0-2]', bone.findtext('Name', ''))
        labels.append(1+int(match[2])+5*(match[1]=='R') if match else 0)
    return np.array(labels)


def _dominant_finger(geometry, rows, columns, labels):
    palette = np.fromstring(geometry.findtext('BoneIDs', '').replace(',', ' '), dtype=int, sep=' ')
    if not len(palette):
        palette = np.arange(len(labels))
    indices = columns['BlendIndices']
    weights = columns['BlendWeights']
    joint = rows[:, indices:indices+4].astype(int)
    palette_labels = np.r_[labels[palette], 0]
    fingers = palette_labels[np.where((joint >= 0)&(joint < len(palette)), joint, len(palette))]
    contribution = rows[:, weights:weights+4]
    scores = np.stack([np.sum(contribution*(fingers == digit), axis=1) for digit in range(1, 11)], axis=1)
    return np.where(scores.max(axis=1)>0, scores.argmax(axis=1)+1, 0)


def _hand_projection(geometry, labels):
    rows, columns, points, triangles = _indexed_geometry(geometry)
    if not {'BlendIndices', 'BlendWeights', 'TexCoord0'} <= columns.keys():
        return None
    digits = _dominant_finger(geometry, rows, columns, labels)[triangles]
    hands = {}
    for digit in np.unique(digits):
        if digit:
            hands[digit] = RigSurface(points, triangles[(digits == digit).any(axis=1)])
    if not hands:
        return None
    return native.integer(geometry, 'ShaderIndex'), hands, rows, columns


def apply_donor_skin(drawable, stock, shader_offset, skin_sections, *, allow_missing=False):
    """Project onto the same native finger to avoid sampling adjacent nails."""
    labels = _finger_labels(drawable)
    candidates = [projector for geometry in stock.findall('DrawableModelsHigh/Item/Geometries/Item')
                  if (projector := _hand_projection(geometry, labels))]
    projections = []
    for geometry in drawable.findall('DrawableModelsHigh/Item/Geometries/Item'):
        if native.integer(geometry, 'ShaderIndex') not in skin_sections:
            continue
        rows, columns, points, _ = _indexed_geometry(geometry)
        digits = _dominant_finger(geometry, rows, columns, labels)
        needed = set(digits)
        donor = next((projector for projector in candidates if needed <= projector[1].keys()), None)
        if donor is None:
            if allow_missing:
                return False
            raise ValueError('The stock upper body is missing skin for the exposed glove fingers.')
        shader, hands, donor_rows, donor_columns = donor
        uv = columns['TexCoord0']
        donor_uv = donor_columns['TexCoord0']
        for digit in needed:
            mask = digits == digit
            face, barycentric, _, distance = hands[digit].closest(points[mask].astype(np.float32))
            if not np.all(np.isfinite(distance)):
                if allow_missing:
                    return False
                raise ValueError('The imported fingertip could not be matched with the native hand.')
            rows[mask, uv:uv+2] = np.einsum('ij,ijk->ik', barycentric, donor_rows[face, donor_uv:donor_uv+2])
            if 'Colour0' in columns and 'Colour0' in donor_columns:
                colour, donor_colour = columns['Colour0'], donor_columns['Colour0']
                rows[mask, colour:colour+4] = np.rint(np.einsum(
                    'ij,ijk->ik', barycentric, donor_rows[face, donor_colour:donor_colour+4]))
        projections.append((geometry, rows, shader_offset+shader))
    for geometry, rows, shader in projections:
        native.vertex_data(geometry).text = '\n'+'\n'.join(
            ' '.join(format(value, '.9g') for value in row) for row in rows)+'\n'
        geometry.find('ShaderIndex').set('value', str(shader))
    return True
