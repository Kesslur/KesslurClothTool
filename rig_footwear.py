"""Rigid foot support with the localized flex used by stock GTA footwear."""

import xml.etree.ElementTree as ET

import numpy as np

from garment_split import _bind_bones


def footwear_frame(skeleton):
    # The wardrobe mesh and these GTA joint centres share the same bind space.
    drawable = ET.Element('Drawable')
    drawable.append(skeleton)
    names, positions = _bind_bones(drawable)
    limbs = []
    for side in ('L', 'R'):
        joints = [f'SKEL_{side}_{part}' for part in ('Foot', 'Toe0', 'Calf')]
        if any(name not in positions for name in joints):
            return None
        ankle, toe, calf = (positions[name] for name in joints)
        forward = (toe-ankle)[:2]
        length = np.linalg.norm(forward)
        calf_height = calf[2]-ankle[2]
        if length <= 1e-6 or calf_height <= 1e-6:
            return None
        limbs.append((ankle, forward/length, length, calf_height, tuple(names.index(name) for name in joints)))
    lateral = limbs[1][0][:2]-limbs[0][0][:2]
    length = np.linalg.norm(lateral)
    if length <= 1e-6:
        return None
    midline = (limbs[1][0][:2]+limbs[0][0][:2])*.5
    return limbs, midline, lateral/length


def _smooth(lower, upper, values):
    weight = np.clip((values-lower)/(upper-lower), 0, 1)
    return weight*weight*(3-2*weight)


def footwear_weights(positions, frame):
    points = np.asarray(positions, dtype=np.float64)
    limbs, midline, lateral = frame
    sides = (points[:, :2]-midline)@lateral > 0
    ranked = [None]*len(points)
    for side, (ankle, forward, toe_length, calf_height, joints) in enumerate(limbs):
        vertices = np.flatnonzero(sides == side)
        offset = points[vertices]-ankle
        fore, height = offset[:, :2]@forward, offset[:, 2]
        # Stock boots keep the heel and midsole on the Foot bone, bend around
        # the ball of the foot, and share motion with the Calf at the upper.
        toe = _smooth(.91*toe_length, 1.39*toe_length, fore)
        toe *= 1-_smooth(-.16*toe_length, .16*toe_length, height)
        calf = np.zeros_like(height)
        # A low shoe can have a tall tongue without having an ankle shaft.
        if np.count_nonzero((height>.11*calf_height)&(fore<.62*toe_length))>=3:
            calf = _smooth(-.045*calf_height, .15*calf_height, height)
            calf *= 1-_smooth(.60*toe_length, .92*toe_length, fore)
        values = np.column_stack(((1-toe)*(1-calf), toe*(1-calf), calf))
        for vertex, row in zip(vertices, values):
            ranked[vertex] = [(joint, weight) for joint, weight in zip(joints, row) if weight>0]
    return ranked
