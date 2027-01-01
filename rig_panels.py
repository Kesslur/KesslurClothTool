"""Recognize lower garments that are continuous between the legs."""
from collections import defaultdict

import numpy as np


def continuous_lower_panel(positions, triangles):
    if len(positions) < 12 or len(triangles) < 12:
        return False
    left, right = np.quantile(positions[:, 0], [.03, .97])
    bottom, waist = np.quantile(positions[:, 2], [.03, .97])
    width, height = right - left, waist - bottom
    if width < .23 or height < .17 or left > -.07 or right < .07:
        return False
    faces = positions[triangles]
    low = faces[:, :, 2].min(axis=1)
    high = faces[:, :, 2].max(axis=1)
    matches = 0
    for fraction in (.20, .35, .48):
        level = bottom + height * fraction
        section = faces[(low < level) & (high >= level)]
        if _bridges_both_legs(section, level, width):
            matches += 1
    return matches >= 2


def _bridges_both_legs(section, level, width):
    if not len(section):
        return False
    # Intersect each triangle with the plane. Quantize only the resulting
    # contour endpoints so split material seams still connect.
    corners = np.roll(section, -1, axis=1)
    crossed = (section[:, :, 2] < level) != (corners[:, :, 2] < level)
    segments = []
    for face, edges in zip(section, crossed):
        hit = []
        for start in np.flatnonzero(edges):
            a,b = face[start],face[(start+1)%3]
            point = a[:2]+(b[:2]-a[:2])*((level-a[2])/(b[2]-a[2]))
            hit.append(tuple(np.rint(point*10000).astype(np.int32)))
        if len(hit)==2 and hit[0]!=hit[1]:
            segments.append(hit)
    neighbors = defaultdict(set)
    for a,b in segments:
        neighbors[a].add(b)
        neighbors[b].add(a)
    remaining = set(neighbors)
    edge = width*10000*.21
    while remaining:
        queue = [remaining.pop()]
        contour = []
        while queue:
            point = queue.pop()
            contour.append(point)
            for adjacent in neighbors[point] & remaining:
                remaining.remove(adjacent)
                queue.append(adjacent)
        if (len(contour)<8 or min(x for x,_ in contour)>=-edge or max(x for x,_ in contour)<=edge
                or any(len(neighbors[point])>2 for point in contour)):
            continue
        center = [y for x,y in contour if abs(x)<edge*.7]
        if len(center)>=2 and max(center)-min(center)>width*10000*.24:
            return True
    return False
