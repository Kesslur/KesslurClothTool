"""Closest points on the reference body for skin-weight transfer."""
from itertools import product

import numpy as np


class RigSurface:
    cell_size = .08
    radius = .16

    def __init__(self, reference, faces):
        points = np.asarray(reference, dtype=np.float32)
        faces = np.asarray(faces, dtype=np.int32).reshape(-1, 3)
        triangles = points[faces]
        edges = triangles[:, 1:] - triangles[:, :1]
        area = np.cross(edges[:, 0], edges[:, 1])
        valid = np.einsum('ij,ij->i', area, area) > 1e-17
        self.faces = faces[valid]
        self.triangles = triangles[valid]
        self.lower = self.triangles.min(axis=1)
        self.upper = self.triangles.max(axis=1)
        self.cells = {}
        self.large_faces = []
        lower = np.floor(self.lower / self.cell_size).astype(np.int32)
        upper = np.floor(self.upper / self.cell_size).astype(np.int32)
        for face, (lo, hi) in enumerate(zip(lower, upper)):
            size = hi - lo + 1
            if np.prod(size, dtype=np.int64) > 192:
                self.large_faces.append(face)
                continue
            for cell in product(*(range(minimum, maximum + 1) for minimum, maximum in zip(lo, hi))):
                self.cells.setdefault(cell, []).append(face)

    def closest(self, positions, side_bias=None):
        faces = np.full((len(positions), 3), -1, dtype=np.int32)
        weights = np.zeros((len(positions), 3), dtype=np.float32)
        distance = np.full(len(positions), np.inf, dtype=np.float32)
        chosen_distance = distance.copy()
        if not len(self.faces):
            return faces, weights, distance, chosen_distance

        side_values = side_bias[1][self.faces].mean(axis=1) if side_bias is not None else None
        groups = {}
        cell_ids = np.floor(positions / self.cell_size).astype(np.int32)
        for index, cell in enumerate(cell_ids):
            groups.setdefault(tuple(cell), []).append(index)

        # Two cells per axis include every face within the transfer radius.
        reach = round(self.radius / self.cell_size)
        neighborhood = tuple(product(range(-reach, reach + 1), repeat=3))
        for (x, y, z), group in groups.items():
            candidates = set(self.large_faces)
            for dx, dy, dz in neighborhood:
                candidates.update(self.cells.get((x + dx, y + dy, z + dz), ()))
            if not candidates:
                continue
            candidates = np.asarray(sorted(candidates))
            triangles = self.triangles[candidates]
            for start in range(0, len(group), 48):
                indices = np.asarray(group[start:start + 48])
                query = positions[indices]
                bounds = _box_distance(query, self.lower[candidates], self.upper[candidates])
                penalty = np.zeros_like(bounds)
                if side_values is not None:
                    opposing = np.maximum(0, -side_bias[0][indices, None] * side_values[candidates])
                    penalty = opposing * np.float32(.10**2)
                ranked_bounds = bounds + penalty
                probes = min(len(candidates), 8)
                shortlist = np.argpartition(ranked_bounds, probes-1, axis=1)[:, :probes]
                tested, _, _ = _closest_barycentric(np.repeat(query, probes, axis=0), triangles[shortlist.ravel()])
                tested = tested.reshape(shortlist.shape)
                raw_limit = tested.min(axis=1)
                rank_limit = (tested + np.take_along_axis(penalty, shortlist, axis=1)).min(axis=1)

                # Exact distance can only improve if the triangle's box also
                # beats the best face tested so far.
                eligible = (bounds <= raw_limit[:, None]+1e-8) | (ranked_bounds <= rank_limit[:, None]+1e-8)
                rows, cols = np.nonzero(eligible & (bounds <= self.radius**2+1e-8))
                if not len(rows):
                    continue
                squared, u, v = _closest_barycentric(query[rows], triangles[cols])
                raw = np.full(len(indices), np.inf, dtype=np.float32)
                np.minimum.at(raw, rows, squared)
                distance[indices] = raw
                scores = squared + penalty[rows, cols]
                scores[squared>self.radius**2] = np.inf
                best = np.full(len(indices), np.inf, dtype=np.float32)
                np.minimum.at(best, rows, scores)
                tied = np.flatnonzero(np.isfinite(scores) & (scores == best[rows]))
                selected, first = np.unique(rows[tied], return_index=True)
                picked = tied[first]
                chosen = indices[selected]
                faces[chosen] = self.faces[candidates[cols[picked]]]
                cu, cv = u[picked], v[picked]
                weights[chosen] = np.column_stack((1-cu-cv, cu, cv))
                chosen_distance[chosen] = squared[picked]
        return faces, weights, distance, chosen_distance


def _box_distance(points, lower, upper):
    result = np.zeros((len(points),len(lower)),dtype=np.float32)
    for axis in range(3):
        value = points[:,axis,None]
        distance = np.maximum(0,np.maximum(lower[None,:,axis]-value,value-upper[None,:,axis]))
        result += distance**2
    return result


def _closest_barycentric(points, triangles):
    """Return squared distances and the last two barycentric coordinates."""
    a, b, c = triangles.transpose(1, 0, 2)
    ab, ac = b - a, c - a
    offset = points - a
    normal = np.cross(ab, ac)
    denom = np.einsum('ij,ij->i', normal, normal)
    u = np.einsum('ij,ij->i', offset, np.cross(ac, normal)) / denom
    v = np.einsum('ij,ij->i', offset, np.cross(normal, ab)) / denom
    plane = offset - u[:, None] * ab - v[:, None] * ac
    squared = np.einsum('ij,ij->i', plane, plane)
    squared[(u < 0) | (v < 0) | (u + v > 1)] = np.inf

    for origin, edge, from_uv, to_uv in (
        (a, ab, (0, 0), (1, 0)), (a, ac, (0, 0), (0, 1)), (b, c-b, (1, 0), (0, 1)),
    ):
        relative = points - origin
        along = np.einsum('ij,ij->i', relative, edge) / np.einsum('ij,ij->i', edge, edge)
        along = np.clip(along, 0, 1)
        residual = relative - along[:, None] * edge
        distance = np.einsum('ij,ij->i', residual, residual)
        better = distance < squared
        squared[better] = distance[better]
        t = along[better]
        u[better] = from_uv[0] + (to_uv[0] - from_uv[0]) * t
        v[better] = from_uv[1] + (to_uv[1] - from_uv[1]) * t
    return squared, u, v
