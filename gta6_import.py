"""Import the cataloged SixNG pedestrian export, including its shared DDS maps."""
import csv
import io
import json
import re
import struct
from pathlib import Path
from urllib.parse import unquote, urlsplit

import work_progress

CATALOG = Path('Catalog/ped-model-files.csv')
MODEL_DIRS = ('Ped and Clothing Models', 'Clothing', 'Peds')
PED_DIRS = (Path('Assembled Ped Samples'), Path('Peds/Assembled Ped Samples'))
TEXTURES = 'Ped Texture DDS'
MAP_URI = re.compile(r'([a-f0-9]{64})-(color|normal|emissive)\.png')
FIT = re.compile(r'_(?P<gender>[mf])[rb]\d+(?:_|$)', re.I)
DDS_SRGB_FORMATS = {72: 71, 75: 74, 78: 77}
DDS_ALPHA_FORMAT = 65
DDS_BGRA_FORMATS = (87, 91)
MAX_GLB_JSON = 32 * 1024**2


def export_root(folder):
    for candidate in (folder, *folder.parents):
        if candidate != folder and folder.relative_to(candidate).parts[0] not in (*MODEL_DIRS, 'Assembled Ped Samples'):
            continue
        if (candidate / CATALOG).is_file():
            return candidate


def local_file(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise FileNotFoundError(f'Missing file in SixNG export: {relative}')
    return path


def read_glb_json(stream, size):
    header = stream.read(20)
    if len(header) != 20:
        raise ValueError('Incomplete GLB header')
    magic, version, length, json_size, kind = struct.unpack('<4sIII4s', header)
    if (magic, version, length, kind) != (b'glTF', 2, size, b'JSON') or not 0 < json_size <= min(MAX_GLB_JSON, size - 20):
        raise ValueError('Invalid GLB header')
    document = json.loads(stream.read(json_size))
    if document.get('asset', {}).get('generator') != 'sixng-extractor':
        raise ValueError('Expected a SixNG GLB')
    if not document.get('meshes'):
        raise ValueError('The GLB contains no meshes')
    return document


def glb_chunks(document, tail, tail_size, cancelled):
    encoded = json.dumps(document, separators=(',', ':'), ensure_ascii=True).encode()
    encoded += b' ' * (-len(encoded) % 4)
    yield struct.pack('<4sIII4s', b'glTF', 2, 20 + len(encoded) + tail_size, len(encoded), b'JSON')
    yield encoded
    while chunk := tail.read(1024**2):
        if cancelled():
            raise ValueError('Import cancelled')
        yield chunk


def bind_shared_maps(document, resolve_texture):
    images = document.setdefault('images', [])
    textures = document.setdefault('textures', [])
    slots = {}
    for material in document.get('materials', []):
        pbr = material.setdefault('pbrMetallicRoughness', {})
        for raw in material.get('extras', {}).get('textures', []):
            role = raw.get('role_guess')
            if role == 'base_color':
                target, prop, usage = pbr, 'baseColorTexture', 'color'
            elif role == 'normal':
                target, prop, usage = material, 'normalTexture', 'normal'
            elif role == 'emissive':
                target, prop, usage = material, 'emissiveTexture', 'emissive'
            else:
                continue
            if prop in target:
                continue
            identity = resolve_texture(raw.get('hash64'))
            if identity is None:
                continue
            key = identity, usage
            if key not in slots:
                slots[key] = len(textures)
                textures.append({'source': len(images)})
                images.append({'uri': f'clothroom-gta6/{identity}-{usage}.png'})
            target[prop] = {'index': slots[key]}
            if usage == 'color' and material.get('extras', {}).get('texture_fallback'):
                old = pbr.get('baseColorFactor', [1, 1, 1, 1])
                pbr['baseColorFactor'] = [1, 1, 1, old[3]]
            if usage == 'emissive':
                material.setdefault('emissiveFactor', [1, 1, 1])
    return bool(slots)


def texture_png(path, usage):
    from PIL import Image

    with path.open('rb') as stream:
        header = stream.read(148)
        if header[:4] != b'DDS ' or len(header) < 128:
            raise ValueError('Invalid SixNG DDS')
        height, width = struct.unpack_from('<II', header, 12)
        if not 1 <= max(width, height) <= 8192 or not min(width, height):
            raise ValueError('Unsupported SixNG DDS dimensions')
        stream.seek(0)
        dxgi = struct.unpack_from('<I', header, 128)[0] if header[84:88] == b'DX10' and len(header) == 148 else None
        output = io.BytesIO()
        if dxgi == DDS_ALPHA_FORMAT or dxgi in DDS_BGRA_FORMATS:
            flags, _, _, pitch = struct.unpack_from('<IIII', header, 8)
            row_bytes = width if dxgi == DDS_ALPHA_FORMAT else width * 4
            stride = max(row_bytes, pitch) if flags & 8 else row_bytes
            if stride > 8192 * 4:
                raise ValueError('Invalid SixNG DDS row pitch')
            stream.seek(148)
            data = stream.read(stride * height)
            if dxgi == DDS_ALPHA_FORMAT:
                alpha = Image.frombytes('L', (width, height), data, 'raw', 'L', stride)
                pixels = Image.new('RGBA', (width, height), 'white')
                pixels.putalpha(alpha)
            else:
                pixels = Image.frombytes('RGBA', (width, height), data, 'raw', 'BGRA', stride)
            pixels.save(output, 'PNG', compress_level=1)
            return output.getvalue()
        source = stream
        if dxgi in DDS_SRGB_FORMATS:
            # Three.js supplies the color space from the glTF material slot.
            block_size = 8 if dxgi == 72 else 16
            mip_size = ((width + 3) // 4) * ((height + 3) // 4) * block_size
            data = bytearray(stream.read(148 + mip_size))
            struct.pack_into('<I', data, 128, DDS_SRGB_FORMATS[dxgi])
            source = io.BytesIO(data)
        try:
            with Image.open(source, formats=['DDS']) as image:
                pixels = image.convert('RGBA')
                if usage == 'normal' and image.pixel_format in ('BC5', 'BC5S'):
                    from PIL import ImageMath
                    red, green, _ = image.convert('RGB').split()
                    # BC5 stores X and Y only. Rebuild the positive tangent-space Z.
                    x = red.point([((value / 127.5) - 1) ** 2 for value in range(256)], 'F')
                    y = green.point([((value / 127.5) - 1) ** 2 for value in range(256)], 'F')
                    def reconstruct(bands):
                        radial = 1 - bands['x'] - bands['y']
                        positive = (radial + abs(radial)) * 0.5
                        return bands['convert'](positive ** 0.5 * 127.5 + 127.5, 'L')

                    blue = ImageMath.lambda_eval(reconstruct, x=x, y=y)
                    pixels = Image.merge('RGB', (red, green, blue))
        except (OSError, NotImplementedError) as error:
            raise ValueError(f'Could not decode SixNG DDS: {error}') from error
        pixels.save(output, 'PNG', compress_level=1)
        return output.getvalue()


def read_export(root, folder, sink, stream_sink, cancelled, warn, *, max_files, max_bytes):
    models = []
    if folder == root or folder.relative_to(root).parts[0] in MODEL_DIRS:
        with local_file(root, CATALOG).open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            if not {'GLB Files', 'Asset Name', 'Resource Type'} <= set(reader.fieldnames or []):
                raise ValueError('Unrecognized SixNG model catalog')
            for row in reader:
                if cancelled():
                    raise ValueError('Import cancelled')
                name = row['Asset Name']
                # SixNG exports the FT entries in this catalog as collision geometry.
                if row['Resource Type'] == 'ft':
                    continue
                paths = [Path(part.strip()) for part in row['GLB Files'].split('|') if part.strip()]
                primary = next((path for path in paths if path.name == 'model.glb'), paths[0] if paths else None)
                if primary and primary.suffix.lower() == '.glb' and primary.parts[0] in MODEL_DIRS and '..' not in primary.parts:
                    if (root / primary).is_relative_to(folder):
                        models.append((primary, name or primary.parent.name, False))
    for directory in PED_DIRS:
        ped_folder = root / directory
        for path in sorted(ped_folder.glob('*/*.glb')):
            if folder == root or path.is_relative_to(folder):
                models.append((path.relative_to(root), path.stem, True))
    if len(models) > max_files:
        raise ValueError('The SixNG selection contains too many models. Import a smaller subfolder.')

    shared = None
    entries = {}
    total = 0

    def store(relative, name, path, chunks=None, size=None):
        nonlocal total
        if relative in entries:
            return entries[relative]
        size = path.stat().st_size if size is None else size
        if len(entries) >= max_files or total + size > max_bytes:
            raise ImportLimit('The SixNG selection exceeds the folder import limit. Import a smaller subfolder.')
        record = sink(name, path) if chunks is None else stream_sink(name, chunks)
        total += record['size']
        entries[relative] = record
        return record

    def shared_map(identity):
        nonlocal shared
        if not isinstance(identity, str) or not re.fullmatch(r'[\da-f]{16}', identity, re.ASCII):
            return None
        if shared is None:
            shared = {}
            for path in sorted((root / TEXTURES / 'data/ttdb/peds').glob('*/*.dds')):
                if cancelled():
                    raise ValueError('Import cancelled')
                key = path.stem.lower()
                # An ambiguous hash cannot reliably identify an image.
                shared[key] = None if key in shared else path.relative_to(root)
        relative = shared.get(identity)
        if relative is not None:
            cached = entries.get(relative)
            if cached is not None:
                return cached['id']
            return store(relative, relative.name, local_file(root, relative))['id']
        return None

    for index, (relative, name, ped) in enumerate(dict.fromkeys(models)):
        if cancelled():
            raise ValueError('Import cancelled')
        work_progress.update(f'Importing GTA VI model {index + 1:,} of {len(models):,} · {name}', index, len(models))
        try:
            source = local_file(root, relative)
            size = source.stat().st_size
            with source.open('rb') as stream:
                document = read_glb_json(stream, size)
                for obj in (*document.get('images', []), *document.get('buffers', [])):
                    uri = obj.get('uri')
                    if not uri or uri.startswith('data:'):
                        continue
                    parsed = urlsplit(uri)
                    companion = Path(unquote(parsed.path))
                    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or companion.is_absolute() or '..' in companion.parts:
                        raise ValueError('Unsafe external GLB reference')
                    companion = relative.parent / companion
                    store(companion, companion.name, local_file(root, companion))
                remaining = size - stream.tell()
                rewritten = bind_shared_maps(document, shared_map)
                # The exported asset name is more useful than thousands of entries named model.glb.
                args = (relative, name + '.glb', source)
                if rewritten:
                    record = store(*args, glb_chunks(document, stream, remaining, cancelled), size)
                else:
                    record = store(*args)
            record['gta6'] = True
            fit = FIT.search(name)
            if fit:
                record['gta6Gender'] = 'female' if fit['gender'].lower() == 'f' else 'male'
            if ped:
                record['importedCharacter'] = True
        except (OSError, ValueError) as error:
            if cancelled() or isinstance(error, ImportLimit) or getattr(error, 'errno', None) == 28:
                raise
            warn(relative.as_posix(), str(error))
    work_progress.update('GTA VI files read', 1, 1)
    for record in entries.values():
        record['resourceName'] = 'GTA VI · SixNG'
    return [(relative.as_posix(), record) for relative, record in entries.items()]


class ImportLimit(ValueError):
    pass
