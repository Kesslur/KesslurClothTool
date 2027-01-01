"""Sample a seamless, physically scaled fabric tile from the source calf UVs."""
from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np

import native_assets as native
from native_tools import geometry_rows
from PIL import Image, ImageDraw, ImageFilter


_MASK_RESOLUTION = 512
_MIN_TILE_METRES = .03
_TARGET_TILE_METRES = .12


@dataclass(frozen=True)
class CuffFabric:
    image: Image.Image
    metres: float
    sampler: str
    box: tuple[float, float, float, float]

    def variant(self, path):
        """Apply the same normalized fabric crop to a different color slot."""
        return _render(path, self.box, self.image.width)


def _sample_triangles(geometry, rim, down):
    rows, columns = geometry_rows(geometry)
    if not {'Position', 'TexCoord0'} <= columns.keys() or not rows:
        return None
    rows = np.asarray(rows)
    indices = np.fromstring(geometry.findtext('IndexBuffer/Data', ''), sep=' ', dtype=int)
    if not len(indices) or len(indices) % 3 or indices.min() < 0 or indices.max() >= len(rows):
        return None
    p, t = columns['Position'], columns['TexCoord0']
    p3 = rows[:, p:p+3][indices].reshape(-1, 3, 3)
    uv = rows[:, t:t+2][indices].reshape(-1, 3, 2)
    rim = np.asarray(rim)
    centre = rim.mean(axis=0)
    offsets = p3.mean(axis=1) - centre
    rise = -(offsets @ down)
    radial = offsets + rise[:, None]*down
    rim_limit = float(np.linalg.norm(rim - centre, axis=1).max())
    calf = ((rise > .012) & (rise < .25)
            & (np.linalg.norm(radial, axis=1) < max(.085, rim_limit*1.45)))
    p3, uv = p3[calf], uv[calf]
    texture_edges = uv[:, 1:] - uv[:, :1]
    world_edges = p3[:, 1:] - p3[:, :1]
    area = np.linalg.norm(np.cross(world_edges[:, 0], world_edges[:, 1]), axis=1)
    finite = (np.isfinite(texture_edges).all(axis=(1, 2)) & np.isfinite(area)
              & (area > 1e-9) & (np.abs(np.linalg.det(texture_edges)) > 1e-8))
    if not finite.any():
        return None
    uv, area = uv[finite], area[finite]
    jacobian = np.linalg.solve(texture_edges[finite], world_edges[finite])
    density = np.linalg.norm(jacobian, axis=2)
    stable = np.all((density > .015) & (density < 8), axis=1)
    if not stable.any():
        return None
    return uv[stable], density[stable], area[stable]


def _weighted_median(values, weights):
    order = values.argsort()
    return float(values[order[np.searchsorted(np.cumsum(weights[order]), weights.sum()*.5)]])


def _material_mask(triangles, width, height):
    mask = Image.new('L', (width, height))
    paint = ImageDraw.Draw(mask)
    scale = np.asarray([width, height])
    for uv in triangles:
        if np.any(np.ptp(uv, axis=0) > 1.5):
            continue
        uv = uv - np.floor(uv.mean(axis=0))
        left, top = np.floor(uv.min(axis=0)).astype(int)
        right, bottom = np.floor(uv.max(axis=0)).astype(int)
        for y in range(top, bottom + 1):
            for x in range(left, right + 1):
                paint.polygon([tuple(point) for point in (uv-(x, y))*scale], fill=255)
    # Stay inside the selected material and away from padding in its UV island.
    return np.asarray(mask.filter(ImageFilter.MinFilter(5))) > 0


def _summed_area(data):
    return np.pad(data, ((1, 0), (1, 0))).cumsum(axis=0).cumsum(axis=1)


def _window_sum(cumulative, side):
    return cumulative[side:, side:] - cumulative[:-side, side:] - cumulative[side:, :-side] + cumulative[:-side, :-side]


def _largest_square(mask, limit):
    if not mask.any():
        return None
    cumulative = _summed_area(mask)
    low, high = 1, min(*mask.shape, limit)
    best = None
    while low <= high:
        side = (low+high)//2
        count = _window_sum(cumulative, side)
        points = np.argwhere(count == side*side)
        if len(points):
            best = (points, side)
            low = side+1
        else:
            high = side-1
    return best


def _fabric_window(mask, image, points, side):
    small = image.resize(mask.shape[::-1], Image.Resampling.LANCZOS)
    low = small.filter(ImageFilter.GaussianBlur(max(1., side*.045)))
    near = np.asarray(low, dtype=np.float32)
    detail = ((np.asarray(small, dtype=np.float32)-near)**2).mean(axis=2)
    colour_distance = ((near-np.median(near[mask], axis=0))**2).mean(axis=2)
    # Prefer the local fabric palette, with the typical amount of fine
    # pattern. Dark trim and stronger dye seams are outliers in this chart.
    y, x = points.T
    colour_cost = _window_sum(_summed_area(colour_distance), side)[y, x]/side**2
    typical_detail = max(float(detail[mask].mean()), 1.)
    detail_scale = _window_sum(_summed_area(detail), side)[y, x]/(side**2*typical_detail)
    score = colour_cost + typical_detail*.5*(detail_scale-1)**2
    return points[score.argmin()]


def _region(results, path):
    uv = np.concatenate([result[0] for result in results])
    density = np.concatenate([result[1] for result in results])
    areas = np.concatenate([result[2] for result in results])
    metres_u, metres_v = [_weighted_median(density[:, channel], areas) for channel in range(2)]
    scale = _MASK_RESOLUTION/max(metres_u, metres_v)
    width, height = max(32, round(metres_u*scale)), max(32, round(metres_v*scale))
    grid_metres = min(metres_u/width, metres_v/height)
    mask = _material_mask(uv, width, height)
    found = _largest_square(mask, max(1, round(_TARGET_TILE_METRES/grid_metres)))
    if found is None:
        return None
    points, side = found
    metres = side*grid_metres
    if metres < _MIN_TILE_METRES:
        return None
    with native.load_rgba_image(path) as image:
        y, x = _fabric_window(mask, image.convert('RGB'), points, side)
    box = (x/width, y/height, (x+side)/width, (y+side)/height)
    return metres, tuple(float(edge) for edge in box)


def _periodic(pixels, axis):
    length = pixels.shape[axis]
    shift = length//2
    distance = abs(np.arange(length)-shift)
    edge = np.maximum(0, 1 - distance/max(3, length*.14))
    edge = edge*edge*(3-2*edge)
    shape = [1]*pixels.ndim
    shape[axis] = length
    blend = edge.reshape(shape)
    return np.roll(pixels, shift, axis=axis)*(1-blend) + pixels*blend


def _render(path, box, size=None):
    with native.load_rgba_image(path) as original:
        source = original.convert('RGB')
    width, height = source.size
    rectangle = (box[0]*width, box[1]*height, box[2]*width, box[3]*height)
    if size is None:
        pixels = min(rectangle[2]-rectangle[0], rectangle[3]-rectangle[1])
        size = min(512, max(64, 2**math.ceil(math.log2(max(1, pixels)))))
    sample = source.transform((size, size), Image.Transform.EXTENT, rectangle, Image.Resampling.BICUBIC)
    continuous = _periodic(_periodic(np.asarray(sample, dtype=np.float32), 1), 0)
    return Image.fromarray(np.around(continuous).clip(0, 255).astype(np.uint8)).convert('RGBA')


def _image_path(drawable, texture_folder, sampler, external_textures):
    external = external_textures or {}
    filename = native.texture_path(texture_folder, sampler)
    if filename.name.casefold() in external:
        return Path(external[filename.name.casefold()])
    dictionary = drawable.findall('ShaderGroup/TextureDictionary/Item')
    for texture in dictionary:
        if texture.findtext('Name', '').casefold() != sampler.casefold():
            continue
        name = texture.findtext('FileName', '').replace('\\', '/').rsplit('/', 1)[-1]
        if name:
            path = Path(texture_folder)/name
            if path.is_file():
                return path
    return filename if filename.is_file() else None


def derive_cuff_fabric(drawable, texture_folder, seams, *, external_textures=None):
    """Find a fabric crop on the lower calf and estimate its scale in world metres."""
    shaders = drawable.findall('ShaderGroup/Shaders/Item')
    material = {}
    for geometry, rim, down in seams:
        shader_index = native.integer(geometry, 'ShaderIndex', -1)
        if not 0 <= shader_index < len(shaders):
            continue
        sampler = shaders[shader_index].findtext("Parameters/Item[@name='DiffuseSampler']/Name")
        if (not sampler or native.material_map_name(sampler)
                or native.is_garment_design(sampler) or native.is_garment_cuff(sampler)):
            continue
        if (result := _sample_triangles(geometry, rim, down)) is not None:
            material.setdefault(sampler, []).append(result)

    candidates = []
    for sampler, results in material.items():
        path = _image_path(drawable, texture_folder, sampler, external_textures)
        if path is None:
            continue
        try:
            patch = _region(results, path)
        except (OSError, ValueError):
            continue
        if patch is not None:
            candidates.append((patch[0], sampler, patch[1], path))
    for metres, sampler, box, path in sorted(candidates, reverse=True):
        try:
            return CuffFabric(_render(path, box), metres, sampler, box)
        except (OSError, ValueError):
            continue
    return None
