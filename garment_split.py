"""Separate existing hand or shoe surfaces from a skinned native garment."""

from collections import defaultdict
import copy
import xml.etree.ElementTree as ET

import numpy as np

import native_assets as native
from native_tools import LEVELS, geometries, geometry_rows, referenced_uv_islands


def _rotation(quaternion):
    length = np.linalg.norm(quaternion)
    if not np.isfinite(length) or length < 1e-8:
        raise ValueError('The garment has an invalid bind rotation.')
    x, y, z, w = quaternion / length
    return np.array([
        [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)],
    ])


def _bind_bones(drawable):
    bones = drawable.findall('Skeleton/Bones/Item')
    if not 1 <= len(bones) <= 1024:
        raise ValueError('The garment needs a GTA bind skeleton before separating parts.')
    names, transforms = [], []
    for index, bone in enumerate(bones):
        local = np.eye(4)
        local[:3, :3] = _rotation(np.asarray(native.vector(bone, 'Rotation', 'xyzw', [0, 0, 0, 1])))
        local[:3, :3] *= np.asarray(native.vector(bone, 'Scale', default=[1, 1, 1]))
        local[:3, 3] = native.vector(bone, 'Translation')
        parent = native.integer(bone, 'ParentIndex', -1)
        if not -1 <= parent < index or not np.isfinite(local).all():
            raise ValueError('The garment has an invalid bind skeleton.')
        transforms.append(local if parent < 0 else transforms[parent] @ local)
        names.append(bone.findtext('Name', ''))
    return names, dict(zip(names, np.asarray(transforms)[:, :3, 3]))


def _limbs(drawable, part):
    names, positions = _bind_bones(drawable)
    if part == 'hands':
        proximal, distal, children = 'Forearm', 'Hand', 'Finger'
    else:
        proximal, distal, children = 'Calf', 'Foot', 'Toe'
    limbs = []
    for side in ('L', 'R'):
        prefix = f'SKEL_{side}_'
        if not all(name in positions for name in (prefix + proximal, prefix + distal, 'SKEL_Pelvis')):
            raise ValueError('The garment skeleton is missing the joints required to separate this part.')
        end = positions[prefix + distal]
        axis = end - positions[prefix + proximal]
        length = np.linalg.norm(axis)
        if not .03 < length < .85:
            raise ValueError('The garment needs valid limb positions in the GTA bind pose.')
        inward = positions['SKEL_Pelvis'][0]
        sign = np.sign(end[0] - inward)
        mask = np.array([name == prefix + distal or name.startswith(prefix + children) for name in names])
        limbs.append((end, axis / length, sign, inward, mask))
    if limbs[0][2] * limbs[1][2] >= 0:
        raise ValueError('The garment needs distinct left and right limbs.')
    return limbs


def _skin(geo, rows, columns, bone_count):
    if not {'BlendWeights', 'BlendIndices'} <= columns.keys():
        raise ValueError('The garment needs skinned geometry before separating parts.')
    weights_at, joints_at = columns['BlendWeights'], columns['BlendIndices']
    weights = rows[:, weights_at:weights_at+4]
    joints = rows[:, joints_at:joints_at+4]
    if not np.isfinite(joints).all() or np.any(joints != np.floor(joints)):
        raise ValueError('The garment contains invalid bone indices.')
    joints = joints.astype(int)
    if np.any(joints[:, 2] == 255):
        raise ValueError('Cloth-simulated geometry must keep its original topology.')
    palette = np.array([int(value) for value in geo.findtext('BoneIDs', '').replace(',', ' ').split()])
    if not len(palette):
        palette = np.arange(bone_count)
    totals = weights.sum(axis=1)
    if (np.any(joints < 0) or np.any(joints >= len(palette)) or np.any(palette < 0)
            or np.any(palette >= bone_count) or not np.isfinite(weights).all()
            or np.any(weights < 0) or np.any(totals <= 0)):
        raise ValueError('The garment contains invalid skin weights.')
    return weights / totals[:, None], palette[joints]


def _partition_geometry(geo, limbs, part):
    rows, columns = geometry_rows(geo)
    rows = np.asarray(rows)
    if not 1 <= len(rows) <= 65_535 or 'Position' not in columns:
        raise ValueError('The garment section needs valid vertex positions.')
    position = columns['Position']
    points = rows[:, position:position+3]
    if not np.isfinite(points).all():
        raise ValueError('The garment contains invalid vertex positions.')
    indices = [int(value) for value in geo.findtext('IndexBuffer/Data', '').split()]
    if not indices or len(indices) % 3 or min(indices) < 0 or max(indices) >= len(points):
        raise ValueError('The garment section has invalid triangle indices.')
    triangles = np.asarray(indices).reshape(-1, 3)
    islands = referenced_uv_islands(geo, len(points))
    weights, joints = _skin(geo, rows, columns, len(limbs[0][4]))
    selected = np.zeros(len(points), dtype=int)
    hands = part == 'hands'
    evidence = []
    for index, (end, axis, sign, inward, mask) in enumerate(limbs, start=1):
        offset = points - end
        along = offset @ axis
        radius = np.linalg.norm(offset - along[:, None] * axis, axis=1)
        support = (weights * mask[joints]).sum(axis=1)
        on_side = sign * (points[:, 0] - inward) > .023
        limit = .145 if hands else .28
        reaches_extremity = on_side & (along > (.075 if hands else .025)) & (radius < limit) & (support > .65)
        for island in islands:
            verts = np.asarray(island)
            # Treat each connected island as a unit. Cuff fabric can have
            # hand weights at its edge and tall boots can have calf weights.
            if not on_side[verts].all() or radius[verts].max() > limit or np.any(selected[verts]):
                continue
            if (along[verts].min() < (-.05 if hands else -.24)
                    or along[verts].max() < (.013 if hands else .035)
                    or support[verts].mean() < (.62 if hands else .28)):
                continue
            selected[verts] = index
        evidence.append((int(reaches_extremity.sum()), int(np.sum(reaches_extremity & (selected == index)))))
    side = selected[triangles[:, 0]]
    counts = (int(np.sum(side == 1)), int(np.sum(side == 2)))
    return points, triangles, side != 0, counts, evidence


def _set_vector(node, values):
    if node is not None:
        for axis, value in zip('xyz', values):
            node.set(axis, format(float(value), '.9g'))


def _set_bounds(node, points):
    low, high = points.min(axis=0), points.max(axis=0)
    _set_vector(node.find('BoundingBoxMin'), low)
    _set_vector(node.find('BoundingBoxMax'), high)
    center = (low + high) * .5
    _set_vector(node.find('BoundingSphereCenter'), center)
    if (sphere := node.find('BoundingSphereRadius')) is not None:
        sphere.set('value', format(float(np.linalg.norm(high-center)), '.9g'))


def _subset(geo, points, triangles):
    used, remapped = np.unique(triangles.ravel(), return_inverse=True)
    original = native.vertex_text(geo).strip().splitlines()
    active_stream = native.vertex_data(geo)
    if any(stream is not active_stream and (stream.text or '').strip()
           for stream in geo.findall('VertexBuffer/*') if stream.tag in ('Data', 'Data2')):
        raise ValueError('This garment uses multiple vertex streams that cannot be safely separated.')
    active_stream.text = '\n' + '\n'.join(original[index] for index in used) + '\n'
    geo.find('IndexBuffer/Data').text = ' '.join(map(str, remapped))
    kept = points[used]
    _set_bounds(geo, kept)
    return kept


def _output(tree, partitions, separated):
    clone = copy.deepcopy(tree)
    drawable = clone.getroot().find('Item')
    survivors = []
    for (key, geo), (points, triangles, select) in zip(geometries(clone), partitions, strict=True):
        keep = select if separated else ~select
        if not keep.any():
            drawable.findall(f'{key[1]}/Item')[key[2]].find('Geometries').remove(geo)
            continue
        survivors.append(_subset(geo, points, triangles[keep]))
    for level, flags in zip(LEVELS, ('FlagsHigh', 'FlagsMed', 'FlagsLow', 'FlagsVlow')):
        if (lod := drawable.find(level)) is None:
            continue
        for model in list(lod):
            if not model.findall('Geometries/Item'):
                lod.remove(model)
        if not len(lod):
            drawable.remove(lod)
            if (node := drawable.find(flags)) is not None:
                node.set('value', '0')
    if separated and (lights := drawable.find('Lights')) is not None:
        lights.clear()
    _set_bounds(drawable, np.concatenate(survivors))
    return clone


def partition_drawable(source_xml, retained_xml, separated_xml, part):
    """Write two drawable XMLs using disjoint original triangles and unchanged vertex rows."""
    if part not in ('hands', 'shoes'):
        raise ValueError('Choose hands or shoes to separate.')
    tree = ET.parse(source_xml)
    drawables = tree.getroot().findall('Item')
    if len(drawables) != 1:
        raise ValueError('Choose a garment that contains one drawable.')
    limbs = _limbs(drawables[0], part)
    partitions = []
    amounts = defaultdict(lambda: np.zeros((2, 3), dtype=int))
    kept = split = 0
    for key, geo in geometries(tree):
        points, triangles, select, counts, evidence = _partition_geometry(geo, limbs, part)
        partitions.append((points, triangles, select))
        amounts[key[1]] += np.column_stack((counts, evidence))
        split += int(select.sum())
        kept += int((~select).sum())
    # Require parts on both limbs and avoid leaving confidently distal skin
    # behind in a connected island that crosses the intended seam.
    missing_seams = f'Could not find distinct left and right {part}. Separate them at the source mesh seams and import it again.'
    for level, stats in amounts.items():
        minimum_faces, minimum_samples = (24, 8) if level == LEVELS[0] else (6, 3)
        for count, expected, found in stats:
            if count < minimum_faces or expected < minimum_samples or expected-found > max(3, round(expected*.08)):
                raise ValueError(missing_seams)
    if not kept or not split:
        raise ValueError(missing_seams)
    main = _output(tree, partitions, False)
    other = _output(tree, partitions, True)
    main.write(retained_xml, encoding='utf-8', xml_declaration=True)
    other.write(separated_xml, encoding='utf-8', xml_declaration=True)
    return {'part': part, 'retainedTriangles': kept, 'separatedTriangles': split, 'cutTriangles': 0}
