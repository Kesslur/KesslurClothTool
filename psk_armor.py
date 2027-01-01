"""Fit disconnected armor panels using the source PSK's authored bone regions."""
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

import model_tools
import native_assets as native


def armor_regions(source):
    if source.stat().st_size > 64 * 1024**2:
        raise ValueError('Rigid PSK armor supports source meshes up to 64 MB.')
    data = source.read_bytes()
    chunks = {}
    offset = 0
    while offset + 32 <= len(data):
        name, _, stride, count = struct.unpack_from('<20siii', data, offset)
        name = name.rstrip(b'\0')
        offset += 32
        if stride < 0 or count < 0 or stride * count > len(data) - offset:
            raise ValueError('Invalid PSK mesh chunk.')
        chunks[name] = (offset, stride, count)
        offset += stride * count
    required = {b'ACTRHEAD', b'PNTS0000', b'VTXW0000', b'REFSKELT', b'RAWWEIGHTS'}
    if offset != len(data) or not required <= chunks.keys():
        raise ValueError('The PSK has no readable source skeleton and weights.')

    def rows(chunk, layout, expected):
        start, stride, count = chunks[chunk]
        if stride != expected:
            raise ValueError('Unsupported PSK armor record layout.')
        return (struct.unpack_from(layout, data, start + stride * i) for i in range(count))

    points = np.array(list(rows(b'PNTS0000', '<3f', 12)))
    if not len(points) or not np.isfinite(points).all():
        raise ValueError('Invalid PSK control points.')
    wedge_format = '<I' if len(points) > 65536 else '<H'
    wedges = [point for (point,) in rows(b'VTXW0000', wedge_format, 16)]
    if any(point >= len(points) for point in wedges):
        raise ValueError('A PSK wedge references a missing point.')
    face_chunk = b'FACE3200' if b'FACE3200' in chunks else b'FACE0000'
    if face_chunk not in chunks:
        raise ValueError('The PSK has no triangle data.')
    face_format, face_size = ('<3I', 18) if face_chunk == b'FACE3200' else ('<3H', 12)
    parent = list(range(len(points)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b, c in rows(face_chunk, face_format, face_size):
        if max(a, b, c) >= len(wedges):
            raise ValueError('A PSK triangle references a missing wedge.')
        first = root(wedges[a])
        parent[root(wedges[b])] = first
        parent[root(wedges[c])] = first

    bones = [name.split(b'\0')[0].lower() for (name,) in rows(b'REFSKELT', '<64s', 120)]
    arm_votes = np.zeros((len(points), 2))
    for weight, point, bone in rows(b'RAWWEIGHTS', '<fii', 12):
        if not (0 <= point < len(points) and 0 <= bone < len(bones) and np.isfinite(weight)):
            raise ValueError('A PSK weight references an invalid point or bone.')
        name = bones[bone]
        if name.startswith(b'upperarm'):
            if name.endswith((b'_le', b'_l')):
                arm_votes[point, 0] += max(weight, 0)
            elif name.endswith((b'_ri', b'_r')):
                arm_votes[point, 1] += max(weight, 0)

    groups = {}
    for point in range(len(points)):
        groups.setdefault(root(point), []).append(point)
    regions = np.zeros(len(points), dtype=np.uint8)
    middle = (points[:, 0].min() + points[:, 0].max()) * .5
    outer = np.ptp(points[:, 0]) * .29
    for group in groups.values():
        votes = arm_votes[group].mean(axis=0)
        if votes.max() > .42 and abs(points[group, 0].mean() - middle) > outer:
            regions[group] = 1 + votes.argmax()
    if set(regions) != {0, 1, 2}:
        raise ValueError('Rigid PSK armor needs a torso shell and separate weighted left and right upper-arm panels.')
    return regions


def _stock_rig(gender):
    path = next((native.DEFAULTS / gender).glob('mp_*_freemode_01.yft.xml'))
    skeleton = ET.parse(path).find('Drawable/Skeleton')
    matrices, names = [], {}
    for bone in skeleton.findall('Bones/Item'):
        rotation = bone.find('Rotation')
        x, y, z, w = (float(rotation.get(axis)) for axis in 'xyzw')
        matrix = np.eye(4)
        matrix[:3, :3] = [
            [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
            [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
            [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)],
        ]
        matrix[:3, 3] = native.vector(bone, 'Translation')
        parent = native.integer(bone, 'ParentIndex')
        names[bone.findtext('Name')] = len(matrices)
        matrices.append(matrices[parent] @ matrix if parent >= 0 else matrix)
    return skeleton, names, np.asarray(matrices)[:, :3, 3]


def _hem_drop(gender, positions):
    source = next((native.DEFAULTS / gender).glob('lowr_000_*.ydd.xml'), None)
    front = positions[(abs(positions[:, 0]) < .13) & (positions[:, 1] < -.025), 2]
    if source is None or len(front) < 12:
        return 0.0
    waist = []
    for key, geo in model_tools.tools.geometries(ET.parse(source)):
        if key[1] != 'DrawableModelsHigh':
            continue
        rows, columns = model_tools.tools.geometry_rows(geo)
        at = columns['Position']
        waist.extend(row[at + 2] for row in rows if abs(row[at]) < .11 and row[at + 1] < .01)
    if not waist:
        return 0.0
    return float(np.clip(np.quantile(front, .06) - max(waist) + .007, 0, .065))


def fit(source, meshes, gender):
    regions = armor_regions(source)
    skeleton, names, joints = _stock_rig(gender)
    target = [names[name] for name in ('SKEL_Spine3', 'SKEL_L_UpperArm', 'SKEL_R_UpperArm')]
    forearms = [names['SKEL_L_Forearm'], names['SKEL_R_Forearm']]
    torso = native.appearance_defaults().get(gender, {}).get('uppr', 15)
    body = native.body_character(gender, {'uppr': torso, 'jbib': -1, 'teef': -1})
    body_meshes = [mesh for mesh in body['meshes'] if mesh['component'] == 'uppr']
    parts = []
    for mesh in meshes:
        indices = mesh.get('pskPoints', [])
        positions = np.asarray(mesh['positions'], dtype=float).reshape(-1, 3).copy()
        if not np.isfinite(positions).all():
            raise ValueError('Invalid armor vertex coordinates.')
        if len(indices) != len(positions) or any(type(i) is not int or not 0 <= i < len(regions) for i in indices):
            raise ValueError('Reimport the PSK to restore its source point mapping.')
        assigned = regions[indices]
        parts.append((positions, assigned))
    drop = _hem_drop(gender, np.concatenate([positions[assigned == 0] for positions, assigned in parts]))
    fitted = []
    for positions, assigned in parts:
        chest = assigned == 0
        rest = positions.copy()
        bindings = [[255, 0, 0, 0, target[part], 0, 0, 0] for part in assigned]
        lower = np.clip((.315-rest[chest, 2])/.18, 0, 1)
        front = np.clip((.105-rest[chest, 1])/.22, 0, 1)
        rest[chest, 2] -= drop * lower**2 * (3-2*lower) * (.72+.28*front)
        positions[chest, 2] = rest[chest, 2]
        positions[chest, 0] *= 1.032
        positions[chest, 1] = .029 + (positions[chest, 1] - .029) * 1.065
        # Clear the raised upper chest of a uniform without widening the shoulders.
        upper_front = (
            np.clip((rest[chest, 2]-.275)/.105, 0, 1)
            * np.clip((.555-rest[chest, 2])/.075, 0, 1)
            * np.clip((.195-abs(rest[chest, 0]))/.065, 0, 1)
            * np.clip((-rest[chest, 1]-.03)/.05, 0, 1)
        )
        positions[chest, 1] -= .029 * upper_front**2 * (3-2*upper_front)
        if gender == 'male':
            # Ease the crown of the rigid plate inward. Keep the correction
            # away from the side wrap, collar and the fitted lower hem.
            flat_front = (
                np.clip((rest[chest, 2]-.285)/.075, 0, 1)
                * np.clip((.505-rest[chest, 2])/.075, 0, 1)
                * np.clip((.15-abs(rest[chest, 0]))/.09, 0, 1)
                * np.clip((-rest[chest, 1]-.07)/.06, 0, 1)
            )
            positions[chest, 1] += .014 * flat_front**2 * (3-2*flat_front)
            # Taper the plate toward the neckline above the shirt's pocket line.
            upper_plate = np.minimum.reduce([
                np.clip((rest[chest, 2]-.445)/.075, 0, 1),
                np.clip((.565-rest[chest, 2])/.055, 0, 1),
                np.clip((.17-abs(rest[chest, 0]))/.065, 0, 1),
                np.clip((-rest[chest, 1]-.052)/.055, 0, 1),
            ])
            positions[chest, 1] += .012 * upper_plate**2 * (3-2*upper_plate)
        for side in (-1, 1):
            bottom = .025 if drop else .115
            query = chest & (rest[:, 1] * side > 0) & (abs(rest[:, 0]) < .175) & (rest[:, 2] > bottom) & (rest[:, 2] < .485)
            if body_meshes and query.any():
                points = rest[query]
                depth = np.fromiter(model_tools.surface_extents(points, body_meshes, 1, side), float)
                taper = np.minimum.reduce([
                    np.clip((.175-abs(points[:, 0]))/.035, 0, 1),
                    np.clip((points[:, 2]-bottom)/.04, 0, 1),
                    np.clip((.485-points[:, 2])/.055, 0, 1),
                ])
                belly = np.clip((.26 - points[:, 2])/.12, 0, 1)
                allowance = .013 + .006*belly
                positions[query, 1] += side * np.clip(depth + allowance - points[:, 1]*side, 0, .023+.013*belly) * taper
        collar = np.clip((positions[chest, 2]-.515)/.15, 0, 1) * np.clip((.145-abs(positions[chest, 0]))/.075, 0, 1)
        positions[chest, 0] *= 1 + .078 * collar
        positions[chest, 2] -= (.032 if gender == 'male' else .014) * collar

        if body_meshes:
            # Seat the shoulder bridges over the actual ped surface. Fade into
            # the collar, chest and back so the rigid panels keep their shape.
            across = abs(positions[:, 0])
            shoulder = chest & (across > .095) & (across < .31) & (positions[:, 2] > .49)
            points = positions[shoulder]
            if len(points):
                taper = np.clip(np.minimum.reduce([
                    (abs(points[:, 0])-.095)/.043,
                    (.31-abs(points[:, 0]))/.045,
                    (points[:, 2]-.49)/.065,
                    (points[:, 1]+.075)/.09,
                    (.17-points[:, 1])/.06,
                ]), 0, 1)
                # Lower the shell continuously across the open armhole rather
                # than pulling separate triangles onto intermittent ray hits.
                positions[shoulder, 2] -= .041 * taper**2 * (3-2*taper)

            # Blend the rear edge as a continuous band. Individual ray hits
            # can jump across the open edge of the shoulder.
            rim = chest & (across > .155) & (positions[:, 1] > .065) & (positions[:, 2] > .43)
            points = positions[rim]
            if len(points):
                taper = np.clip(np.minimum.reduce([
                    (abs(points[:, 0])-.155)/.048,
                    (.30-abs(points[:, 0]))/.045,
                    (points[:, 1]-.065)/.045,
                    (points[:, 2]-.43)/.055,
                    (.58-points[:, 2])/.055,
                ]), 0, 1)
                blend = taper**2 * (3-2*taper)
                positions[rim, 1] -= .022 * blend
                positions[rim, 0] += np.sign(points[:, 0]) * .023 * blend
                for vertex, amount in zip(np.flatnonzero(rim), blend):
                    arm_weight = round(178 * amount)
                    if arm_weight:
                        arm = target[1 if rest[vertex, 0] > 0 else 2]
                        bindings[vertex] = [255-arm_weight, arm_weight, 0, 0, target[0], arm, 0, 0]

        for slot, side in ((1, 1), (2, -1)):
            mask = assigned == slot
            center = joints[target[slot]]
            axis = joints[forearms[slot-1]] - center
            axis /= np.linalg.norm(axis)
            pad_drop = .032 if gender == 'male' else .016
            # The lowered pad sits over a wider part of the sleeve.
            pad_inset = .015 if gender == 'male' else .025
            delta = positions[mask] - np.array([side*pad_inset, .009, pad_drop]) - center
            along = delta @ axis
            radial = delta - along[:, None] * axis
            ease = np.clip((.14-along)/.10, 0, 1)
            positions[mask] = center + (along-.010*ease)[:, None]*axis + radial*1.055
        fitted.append((positions, assigned, bindings))
    try:
        profiles = model_tools.reference_profiles(gender, 'task', native.DEFAULTS.parent)
    except (OSError, ValueError, native.ET.ParseError):
        profiles = []
    if len(profiles) >= 2:
        match_stock_panels(fitted, profiles)
    return skeleton, [(positions.ravel().tolist(), bindings) for positions, _, bindings in fitted]


def match_stock_panels(fitted, profiles):
    """Use stock armor contours to guide the rigid front and back panels."""
    shell = np.concatenate([points[regions == 0] for points, regions, _ in fitted])
    if not len(shell):
        return
    cuts = model_tools.matching_cuts(profiles, shell, 'task')
    # One depth field for the whole vest keeps seams and overlapping layers aligned.
    x_grid = np.linspace(0, .18, 10)
    z_grid = np.linspace(.20, .52, 17)
    x, z = np.meshgrid(x_grid, z_grid)
    samples = np.column_stack((x.ravel(), np.zeros(x.size), z.ravel()))
    for side, layer_allowance, max_pull in [(-1, .032, .016), (1, .024, .029)]:
        stock = model_tools.stock_envelope(samples, cuts, 1, side)
        # The target includes extra depth for the original plates and uniform.
        targets = np.where(np.isfinite(stock), stock + layer_allowance, .25).reshape(x.shape)
        for points, regions, _ in fitted:
            width = abs(points[:, 0])
            selected = (regions == 0) & (width < .18) & (points[:, 2] > .20) & (points[:, 2] < .52) & (points[:, 1]*side > .065)
            panel = points[selected]
            if not len(panel):
                continue
            gx, gz = abs(panel[:, 0])/.02, (panel[:, 2]-.20)/.02
            ix = np.minimum(np.floor(gx).astype(int), len(x_grid)-2)
            iz = np.minimum(np.floor(gz).astype(int), len(z_grid)-2)
            fx, fz = gx-ix, gz-iz
            target = ((1-fz)*((1-fx)*targets[iz, ix] + fx*targets[iz, ix+1])
                      + fz*((1-fx)*targets[iz+1, ix] + fx*targets[iz+1, ix+1]))
            taper = np.clip(np.minimum.reduce([
                (.18-abs(panel[:, 0]))/.055, (panel[:, 2]-.20)/.09, (.52-panel[:, 2])/.06,
            ]), 0, 1)
            if side < 0:
                # Protect the uniform's central pocket and zipper line.
                taper *= np.clip((panel[:, 2]-.405)/.07, 0, 1)
                taper *= np.clip((abs(panel[:, 0])-.050)/.040, 0, 1)
            pull = np.clip(panel[:, 1]*side-target, 0, max_pull)
            points[selected, 1] -= side * pull * taper**2 * (3-2*taper)


def material_maps(texture_id, assets, asset_path):
    diffuse = next((asset for asset in assets if asset['id'] == texture_id), None)
    if not diffuse:
        return {}
    stem = re.sub(r'_(?:b|base_?color|albedo|diffuse|d)$', '', Path(diffuse['name']).stem.lower())
    companions = {
        Path(asset['name']).stem.lower(): asset
        for asset in assets
        if asset.get('resourceName') == diffuse.get('resourceName')
        and Path(asset['name']).suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'}
        and Path(asset.get('sourcePath') or asset['name']).parent
        == Path(diffuse.get('sourcePath') or diffuse['name']).parent
    }
    result = {}
    normal = companions.get(stem + '_n') or companions.get(stem + '_normal')
    if normal:
        with Image.open(asset_path(normal['id'])) as image:
            if max(image.size) > 4096:
                raise ValueError('Armor normal maps may be at most 4096 pixels per side.')
            result['BumpSampler'] = ('NORMAL', image.convert('RGB'), 'ATI2')
    orm = companions.get(stem + '_orm')
    if orm:
        with Image.open(asset_path(orm['id'])) as image:
            if max(image.size) > 4096:
                raise ValueError('Armor ORM maps may be at most 4096 pixels per side.')
            channels = image.convert('RGB')
            # Keep the packed light response at the normal-map resolution.
            limit = max(result['BumpSampler'][1].size) if 'BumpSampler' in result else 1024
            channels.thumbnail((limit, limit), Image.Resampling.LANCZOS)
            ao, roughness, metal = np.asarray(channels, dtype=np.float32).transpose(2, 0, 1) / 255
        gloss = np.clip(1 - roughness, .1, .9)
        reflectance = np.clip((.32 + .55 * metal + .15 * gloss) * (.8 + .2 * ao), 0, 1)
        packed = np.stack((reflectance, gloss, metal), axis=-1)
        result['SpecSampler'] = ('SPECULAR', Image.fromarray(np.rint(packed * 255).astype('uint8')), 'DXT1')
    return result


def fitted_normals(before, after, normals, indices):
    """Carry the authored normal detail onto the reshaped surface."""
    source = np.asarray(before).reshape(-1, 3)
    fitted = np.asarray(after).reshape(-1, 3)
    normals = np.asarray(normals).reshape(-1, 3)
    triangles = np.asarray(indices, dtype=int).reshape(-1, 3)
    if len(normals) != len(source) or not len(triangles) or triangles.min() < 0 or triangles.max() >= len(source):
        return normals.ravel().tolist()
    # Weld UV and material seams only where the source normals agree.
    _, weld = np.unique(np.round(np.column_stack((source, normals)), 5), axis=0, return_inverse=True)
    averages = []
    for vertices in (source, fitted):
        edges = vertices[triangles[:, 1:]] - vertices[triangles[:, :1]]
        face = np.cross(edges[:, 0], edges[:, 1])
        summed = np.zeros((int(weld.max()) + 1, 3))
        for corner in triangles.T:
            np.add.at(summed, weld[corner], face)
        averages.append((summed / np.maximum(np.linalg.norm(summed, axis=1, keepdims=True), 1e-12))[weld])
    updated = normals + averages[1] - averages[0]
    lengths = np.linalg.norm(updated, axis=1, keepdims=True)
    return np.where(lengths > 1e-12, updated / np.maximum(lengths, 1e-12), normals).ravel().tolist()


def tangents(positions, normals, uvs, indices):
    p = np.asarray(positions).reshape(-1, 3)
    normal = np.asarray(normals).reshape(-1, 3)
    uv = np.asarray(uvs).reshape(-1, 2)
    triangles = np.asarray(indices, dtype=int).reshape(-1, 3)
    edges = p[triangles[:, 1:]] - p[triangles[:, :1]]
    tex = uv[triangles[:, 1:]] - uv[triangles[:, :1]]
    det = tex[:, 0, 0]*tex[:, 1, 1] - tex[:, 0, 1]*tex[:, 1, 0]
    valid = abs(det) > 1e-8
    ed, tx, scale = edges[valid], tex[valid], det[valid, None]
    direction = (ed[:, 0]*tx[:, 1, 1, None] - ed[:, 1]*tx[:, 0, 1, None]) / scale
    cross = (ed[:, 1]*tx[:, 0, 0, None] - ed[:, 0]*tx[:, 1, 0, None]) / scale
    t, b = np.zeros_like(p), np.zeros_like(p)
    for corner in triangles[valid].T:
        np.add.at(t, corner, direction)
        np.add.at(b, corner, cross)
    t -= normal * np.sum(t * normal, axis=1, keepdims=True)
    missing = np.linalg.norm(t, axis=1) < 1e-8
    t[missing] = np.cross(normal[missing], np.eye(3)[np.argmin(abs(normal[missing]), axis=1)])
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-8)
    sign = np.where(np.sum(np.cross(normal, t)*b, axis=1) < 0, -1, 1)
    return np.column_stack((t, sign)).tolist()
