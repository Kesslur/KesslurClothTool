"""Convert meshes and common texture bindings in a self-contained UnityFS bundle to GLB."""

from functools import cache
from importlib import import_module
from io import BytesIO
import json
import math
import re
import struct


MAX_BUNDLE_BYTES = 256 * 1024**2
MAX_VERTICES = 1_000_000
MAX_RIG_VERTICES = 65_535
MAX_GLB_JSON_BYTES = 4 * 1024**2
MAX_TEXTURE_PIXELS = 4096**2
MAX_MESHES = 256
LOD_SUFFIX = re.compile(r'(.+?)[ ._-]+lod[ ._-]*(\d+)$', re.IGNORECASE)
READ_ERRORS = (ValueError, NotImplementedError, AssertionError, OSError, KeyError, IndexError, TypeError, OverflowError, struct.error)
SKIN_READ_ERRORS = (*READ_ERRORS, AttributeError)


@cache
def _unity_reader():
    try:
        import UnityPy
        from UnityPy.helpers import TypeTreeHelper
        from UnityPy.helpers.TypeTreeNode import TypeTreeNode
        from UnityPy.streams import EndianBinaryReader
    except ImportError as error:
        raise ValueError('Unity bundle support requires the UnityPy dependencies in requirements-dev.txt.') from error
    TypeTreeHelper.read_typetree_boost = None

    if UnityPy.__version__ == '1.25.4':
        class SerializedTypeTreeNode(TypeTreeNode):
            @classmethod
            def parse_blob(cls, reader, version):
                if version != 23:
                    return TypeTreeNode.parse_blob(reader, version)
                # UnityPy 1.25.4 reads the inline type tree header but leaves its
                # reference hashes unread. Bound parsing to the declared blob size.
                reader.Position -= 4
                size = reader.read_u_int()
                if size > reader.Length - reader.Position:
                    raise ValueError('The inline Unity type tree extends past the serialized file.')
                inline = EndianBinaryReader(reader.read_bytes(size), reader.endian)
                node = TypeTreeNode.parse_blob(inline, version)
                if inline.Position != inline.Length:
                    count = inline.read_u_int()
                    if inline.Length - inline.Position != 16 * count:
                        raise ValueError('The inline Unity type tree has an invalid reference hash table.')
                return node

        import_module('UnityPy.files.SerializedFile').TypeTreeNode = SerializedTypeTreeNode
    return UnityPy


def _load_bundle(path):
    UnityPy = _unity_reader()

    if path.stat().st_size > MAX_BUNDLE_BYTES:
        raise ValueError('Choose a Unity bundle no larger than 256 MiB.')
    with path.open('rb') as source:
        if source.read(8) != b'UnityFS\0':
            raise ValueError('Choose a UnityFS AssetBundle (.bundle).')
        source.seek(0)
        try:
            environment = UnityPy.load(source.read())
        except (ValueError, NotImplementedError, AssertionError, OSError, IndexError, EOFError, OverflowError, struct.error, RuntimeError) as error:
            raise ValueError(f'Could not read the UnityFS bundle: {error}') from error
    # UnityPy may look for missing dependencies in the filesystem. Resolve only the files
    # already registered from this bundle, including streamed vertex and texture data.
    environment.load_file = _missing_dependency
    environment.find_file = environment.get_cab
    return environment


def convert(path, record, store, cancelled=lambda: False):
    environment = _load_bundle(path)
    objects = environment.objects
    meshes = [reader for reader in objects if reader.type.name == 'Mesh']
    if not meshes or len(meshes) > MAX_MESHES:
        raise ValueError(f'Choose a Unity bundle with 1 to {MAX_MESHES} meshes.')

    warnings = []
    name = record['name']
    origin = record.get('sourcePath') or name
    renderers, transforms, lower_lods, explicit_lods = _prefab_bindings(objects, cancelled, warnings)
    meshes = _highest_detail_meshes(meshes, lower_lods, explicit_lods, cancelled)
    converted = []
    used_names = set()
    for reader in meshes:
        if cancelled():
            raise ValueError('Import cancelled.')
        mesh_name = f'Mesh {reader.path_id}'
        try:
            mesh = reader.parse_as_object()
            mesh_name = mesh.m_Name or mesh_name
            materials, owner, bones = renderers.get((reader.assets_file, reader.path_id), ((), None, ()))
            payload = _mesh_glb(mesh, materials, transforms.get(owner), warnings, bones)
        except READ_ERRORS as error:
            warnings.append({'name': mesh_name, 'reason': str(error) or 'Unsupported Unity mesh data.'})
            continue
        stem = re.sub(r'[^\w .-]', '_', mesh_name).strip(' .')[:100] or 'Mesh'
        candidate = f'{stem}.glb'
        suffix = 2
        while candidate.casefold() in used_names:
            candidate = f'{stem} ({suffix}).glb'
            suffix += 1
        used_names.add(candidate.casefold())
        result = store(candidate, payload)
        result['sourcePath'] = f'{origin}/{candidate}'
        if record.get('resourceName'):
            result['resourceName'] = record['resourceName']
        converted.append(result)
    if not converted:
        reason = warnings[0]['reason'] if warnings else 'No supported meshes were found.'
        raise ValueError(f'Could not import a mesh from {name}: {reason}')
    return {'assets': converted, 'warnings': warnings}


def _missing_dependency(*_args, **_kwargs):
    raise FileNotFoundError('A required asset is outside this Unity bundle.')


def _read_pointer(pointer):
    try:
        return pointer.deref_parse_as_object() if pointer else None
    except (FileNotFoundError, KeyError):
        return None


def _prefab_bindings(objects, cancelled, warnings):
    bindings = {}
    static_renderers = {}
    renderer_meshes = {}
    lod_groups = []
    transforms = {}
    filters = []
    for reader in objects:
        if cancelled():
            break
        kind = reader.type.name
        if kind not in {'LODGroup', 'MeshFilter', 'MeshRenderer', 'SkinnedMeshRenderer', 'Transform', 'RectTransform'}:
            continue
        try:
            component = reader.parse_as_object()
        except READ_ERRORS as error:
            warnings.append({'name': kind, 'reason': str(error) or 'Unsupported Unity component data.'})
            continue
        owner = _pointer_key(component.m_GameObject)
        renderer = (reader.assets_file, reader.path_id)
        if kind == 'LODGroup':
            lod_groups.append(component.m_LODs)
        elif kind == 'SkinnedMeshRenderer':
            renderer_meshes[renderer] = _pointer_key(component.m_Mesh)
            bones = getattr(component, 'm_Bones', None) or ()
            _bind_renderer(bindings, component.m_Mesh, owner, component.m_Materials, bones)
        elif kind == 'MeshFilter':
            filters.append((component.m_Mesh, owner))
        elif owner is not None:
            if kind == 'MeshRenderer':
                static_renderers[owner] = renderer, component.m_Materials
            else:
                transforms[owner] = component
    for mesh, owner in filters:
        renderer, materials = static_renderers.get(owner, (None, ()))
        if renderer is not None:
            renderer_meshes[renderer] = _pointer_key(mesh)
        _bind_renderer(bindings, mesh, owner, materials)
    lower, explicit = _mesh_lod_membership(lod_groups, renderer_meshes)
    return bindings, transforms, lower, explicit


def _mesh_lod_membership(lod_groups, renderer_meshes):
    grouped_renderers = set()
    grouped_meshes = set()
    retained_meshes = set()
    for levels in lod_groups:
        first_populated = False
        for level in levels:
            renderers = {_pointer_key(entry.renderer) for entry in level.renderers} & renderer_meshes.keys()
            meshes = {renderer_meshes[renderer] for renderer in renderers} - {None}
            grouped_renderers.update(renderers)
            grouped_meshes.update(meshes)
            if meshes and not first_populated:
                retained_meshes.update(meshes)
                first_populated = True
    retained_meshes.update(mesh for renderer, mesh in renderer_meshes.items() if renderer not in grouped_renderers)
    return grouped_meshes - retained_meshes, grouped_meshes


def _highest_detail_meshes(meshes, lower, explicit, cancelled):
    candidates = []
    best_levels = {}
    for reader in meshes:
        if cancelled():
            raise ValueError('Import cancelled.')
        key = (reader.assets_file, reader.path_id)
        if key in lower:
            continue
        family = level = None
        if key not in explicit:
            try:
                match = LOD_SUFFIX.fullmatch(reader.peek_name() or '')
                if match:
                    family = (reader.assets_file, match[1].casefold())
                    level = int(match[2])
                    best_levels[family] = min(level, best_levels.get(family, level))
            except READ_ERRORS:
                # The full mesh read will report a warning if it also fails.
                pass
        candidates.append((reader, family, level))
    return [reader for reader, family, level in candidates if family is None or level == best_levels.get(family)]


def _bind_renderer(bindings, mesh_pointer, owner, materials, bones=()):
    if key := _pointer_key(mesh_pointer):
        previous = bindings.get(key)
        if previous is None or (materials and not previous[0]) or (bones and not previous[2] and bool(materials)==bool(previous[0])):
            bindings[key] = materials, owner, bones


def _pointer_key(pointer):
    if pointer:
        try:
            obj = pointer.deref()
            return obj.assets_file, obj.path_id
        except (FileNotFoundError, KeyError):
            pass
    return None


def _prefab_nodes(transform):
    visited = set()
    while transform is not None:
        reader = transform.object_reader
        key = (reader.assets_file, reader.path_id)
        if key in visited:
            raise ValueError('The Unity transform hierarchy contains a cycle.')
        visited.add(key)
        position = transform.m_LocalPosition
        rotation = transform.m_LocalRotation
        scale = transform.m_LocalScale
        # Mirror X consistently with the mesh vertices. Reflection changes the
        # sign of the rotation axes perpendicular to X while preserving scale.
        translation = (-position.x, position.y, position.z)
        quaternion = (rotation.x, -rotation.y, -rotation.z, rotation.w)
        scaling = (scale.x, scale.y, scale.z)
        length = math.hypot(*quaternion)
        if not length or not all(math.isfinite(value) for value in (*translation, *scaling, length)):
            raise ValueError('A Unity prefab transform contains invalid coordinates.')
        quaternion = tuple(value / length for value in quaternion)
        node = {}
        if translation != (0, 0, 0):
            node['translation'] = translation
        if quaternion not in ((0, 0, 0, 1), (0, 0, 0, -1)):
            node['rotation'] = quaternion
        if scaling != (1, 1, 1):
            node['scale'] = scaling
        if node:
            yield node
        transform = _read_pointer(transform.m_Father)


def _bone_parent(transform, indices):
    visited = set()
    pointer = transform.m_Father
    while pointer:
        key = _pointer_key(pointer)
        if key is None:
            break
        if key in indices:
            return indices[key]
        if key in visited or len(visited) >= 256:
            raise ValueError('Invalid Unity bone hierarchy.')
        visited.add(key)
        parent = _read_pointer(pointer)
        pointer = parent.m_Father if parent else None
    return None


def _bind_pose_weights(mesh, handler, count):
    import numpy as np

    bind_poses = mesh.m_BindPose
    weights, joints = handler.m_BoneWeights, handler.m_BoneIndices
    size = len(bind_poses or ())
    if not (1 <= size <= 1024 and weights and joints
            and len(weights)==len(joints)==count):
        return None
    inverse = np.asarray([[[getattr(pose, f'e{row}{column}') for column in range(4)]
                           for row in range(4)] for pose in bind_poses])
    if not np.isfinite(inverse).all() or not np.allclose(inverse[:, 3, :], [0, 0, 0, 1], atol=1e-5):
        return None
    mirror = np.diag([-1, 1, 1, 1])
    inverse = mirror @ inverse @ mirror
    try:
        in_mesh = np.linalg.inv(inverse)
    except np.linalg.LinAlgError:
        return None
    if not np.isfinite(in_mesh).all():
        return None
    weights = np.asarray(weights, dtype=np.float64)
    joints = np.asarray(joints)
    if weights.shape!=(count,4) or joints.shape!=(count,4) or joints.dtype.kind not in 'iu':
        return None
    total = weights.sum(axis=1)
    active = weights > 0
    if (not np.isfinite(weights).all() or not np.isfinite(total).all() or (weights<0).any()
            or (total<1e-8).any() or (active & ((joints<0) | (joints>=size))).any()):
        return None
    indices = np.where(active, joints, 0).astype(np.uint16)
    normalized = (weights / total[:, None]).astype(np.float32)
    return inverse, in_mesh, indices, normalized


def _renderer_bones(bone_pointers):
    size = len(bone_pointers)
    if not 1 <= size <= 1024:
        return None

    parents, names = [], []
    keys = [_pointer_key(pointer) for pointer in bone_pointers]
    if None in keys or len(set(keys))!=size:
        return None
    by_key = {key: index for index, key in enumerate(keys)}
    for pointer in bone_pointers:
        transform = _read_pointer(pointer)
        owner = _read_pointer(transform.m_GameObject) if transform else None
        if not owner or not owner.m_Name:
            return None
        parents.append(_bone_parent(transform, by_key))
        names.append(owner.m_Name)
    for index in range(size):
        seen = set()
        while index is not None:
            if index in seen:
                return None
            seen.add(index)
            index = parents[index]
    return names, parents


def _unity_skin(mesh, handler, bone_pointers, count):
    import numpy as np

    if len(bone_pointers) != len(mesh.m_BindPose or ()):
        return None
    transforms = _renderer_bones(bone_pointers)
    binding = _bind_pose_weights(mesh, handler, count) if transforms else None
    if binding is None:
        return None
    names, parents = transforms
    inverse, in_mesh, indices, normalized = binding
    local = np.stack([matrix if parent is None else inverse[parent] @ matrix
                      for parent, matrix in zip(parents, in_mesh)])
    if not np.isfinite(local).all():
        return None
    axes = local[:, :3, :3]
    lengths = np.linalg.norm(axes, axis=1, keepdims=True)
    if (lengths < 1e-8).any():
        return None
    directions = axes / lengths
    if not np.allclose(directions.transpose(0,2,1) @ directions, np.eye(3), atol=1e-4):
        return None  # A renderer-local bone with shear will not survive glTF's TRS decomposition.
    return names, parents, local, inverse, indices, normalized


def _reference_positions(path, name):
    """Read the named model's shared vertex accessor without decoding its images."""
    import numpy as np

    with path.open('rb') as file:
        magic, version, length, json_size, chunk = struct.unpack('<4sIII4s', file.read(20))
        if (magic != b'glTF' or version != 2 or chunk != b'JSON'
                or length != path.stat().st_size or not 0 < json_size <= MAX_GLB_JSON_BYTES):
            return None
        doc = json.loads(file.read(json_size))
        scenes = doc['scenes']
        if not scenes[doc.get('scene', 0)].get('extras', {}).get('clothToolUnityBundle'):
            return None
        if len(doc['meshes']) != 1 or doc['meshes'][0]['name'] != name:
            return None
        indices = {primitive['attributes']['POSITION'] for primitive in doc['meshes'][0]['primitives']}
        if len(indices) != 1:
            return None
        accessor = doc['accessors'][indices.pop()]
        if (accessor.get('type') != 'VEC3' or accessor.get('componentType') != 5126
                or accessor.get('sparse') or accessor.get('normalized')):
            return None
        count = accessor['count']
        if type(count) is not int or not 1 <= count <= MAX_RIG_VERTICES:
            return None
        view = doc['bufferViews'][accessor['bufferView']]
        if view['buffer'] != 0 or view.get('byteStride', 12) != 12:
            return None
        binary_size, chunk = struct.unpack('<I4s', file.read(8))
        binary_start = file.tell()
        begin = view.get('byteOffset', 0)
        local = accessor.get('byteOffset', 0)
        if (chunk != b'BIN\0' or binary_start + binary_size > length or begin < 0 or local < 0
                or local + 12*count > view['byteLength'] or begin + local + 12*count > binary_size):
            return None
        file.seek(binary_start + begin + local)
        return np.frombuffer(file.read(12*count), dtype='<f4').reshape(count, 3)


def _avatar_bones(objects, mesh):
    hashes = mesh.m_BoneNameHashes or ()
    if not 1 <= len(hashes) <= 1024 or len(set(hashes)) != len(hashes) or mesh.m_RootBoneNameHash not in hashes:
        return None
    wanted = set(hashes)
    for reader in objects:
        if reader.type.name != 'Avatar':
            continue
        avatar = reader.parse_as_object()
        table = avatar.m_TOS or ()
        if not table or len(table) > 8192:
            continue
        matching = [(key, tuple(path.split('/'))) for key, path in table
                    if key in wanted and isinstance(path, str) and len(path) <= 2048]
        if len(matching) != len(hashes) or {key for key, _ in matching} != wanted:
            continue
        paths = dict(matching)
        ordered = [paths[key] for key in hashes]
        if len(set(ordered)) != len(hashes) or any(not all(parts) for parts in ordered):
            continue
        bone_indices = {path: index for index, path in enumerate(ordered)}
        names = [path[-1] for path in ordered]
        parents = [next((bone_indices[path[:length]] for length in range(len(path)-1, 0, -1)
                         if path[:length] in bone_indices), None) for path in ordered]
        return names, parents
    return None


def authored_reference(source, model, name, avatar=None):
    """Resolve a source mesh and its bind data only when the imported vertices agree."""
    import numpy as np

    if not source.is_file() or not model.is_file() or not isinstance(name, str) or not 1 <= len(name) <= 250:
        return None
    if name.endswith('.glb'):
        name = name[:-4]
    try:
        positions = _reference_positions(model, name)
        if positions is None or not np.isfinite(positions).all():
            return None
        environment = _load_bundle(source)
        from UnityPy.helpers.MeshHelper import MeshHandler

        objects = environment.objects
        meshes = [reader for reader in objects if reader.type.name == 'Mesh']
        if not 1 <= len(meshes) <= MAX_MESHES:
            return None
        for reader in meshes:
            if reader.peek_name() != name:
                continue
            mesh = reader.parse_as_object()
            count = len(positions)
            if mesh.m_VertexData.m_VertexCount != count:
                continue
            handler = MeshHandler(mesh)
            handler.process()
            vertices = np.asarray(handler.m_Vertices or (), dtype='<f4')
            if vertices.ndim != 2 or len(vertices) != count or vertices.shape[1] < 3:
                continue
            vertices = vertices[:, :3].copy()
            vertices[:, 0] *= -1
            if not np.array_equal(vertices, positions):
                continue
            binding = _bind_pose_weights(mesh, handler, count)
            if binding is None:
                continue
            _, joints_in_mesh, indices, weights = binding
            transforms = _avatar_bones(objects, mesh)
            if transforms is None and avatar is not None and avatar.is_file():
                transforms = _avatar_bones(_load_bundle(avatar).objects, mesh)
            if transforms is None:
                renderers, *_ = _prefab_bindings(objects, lambda: False, [])
                pointers = renderers.get((reader.assets_file, reader.path_id), (None, None, ()))[2]
                if len(pointers) == len(joints_in_mesh):
                    transforms = _renderer_bones(pointers)
            if transforms is None or len(transforms[0]) != len(joints_in_mesh):
                continue
            names, parents = transforms
            bones = [{'name': bone, 'parent': parent if parent is not None else -1,
                      'position': point.tolist()}
                     for bone, parent, point in zip(names, parents, joints_in_mesh[:, :3, 3])]
            return {'bones': bones, 'joints': indices.ravel().tolist(), 'weights': weights.ravel().tolist()}
    except (*SKIN_READ_ERRORS, EOFError, RuntimeError):
        return None
    return None


def _mesh_glb(mesh, material_pointers, transform, warnings, bone_pointers=()):
    from UnityPy.helpers.MeshHelper import MeshHandler

    if mesh.m_VertexData.m_VertexCount > MAX_VERTICES:
        raise ValueError(f'The mesh exceeds {MAX_VERTICES:,} vertices.')
    handler = MeshHandler(mesh)
    handler.process()
    vertices = [(-x, y, z) for x, y, z, *_ in (handler.m_Vertices or ())]
    if not vertices or len(vertices) > MAX_VERTICES or not all(math.isfinite(v) for row in vertices for v in row):
        raise ValueError('Invalid Unity mesh positions.')

    minimum = [min(axis) for axis in zip(*vertices)]
    maximum = [max(axis) for axis in zip(*vertices)]
    glb = _Glb(mesh.m_Name)
    nodes = list(_prefab_nodes(transform))
    if (not any('rotation' in node for node in nodes)
            and _has_z_up_bind_pose(mesh.m_BindPose, minimum, maximum)):
        nodes.insert(0, {'rotation': (-math.sqrt(.5), 0, 0, math.sqrt(.5))})
    position = glb.accessor(vertices, 'f', 'VEC3', 5126, min=minimum, max=maximum)
    attributes = {'POSITION': position}
    if handler.m_Normals and len(handler.m_Normals) == len(vertices):
        attributes['NORMAL'] = glb.accessor([(-x, y, z) for x, y, z, *_ in handler.m_Normals], 'f', 'VEC3', 5126)
    if handler.m_UV0 and len(handler.m_UV0) == len(vertices):
        attributes['TEXCOORD_0'] = glb.accessor([(u, 1 - v) for u, v, *_ in handler.m_UV0], 'f', 'VEC2', 5126)

    skin = None
    if bone_pointers:
        try:
            skin = _unity_skin(mesh, handler, bone_pointers, len(vertices))
        except SKIN_READ_ERRORS:
            # A dependency outside the bundle can make only the armature
            # unavailable. Keep the mesh and its embedded materials usable.
            pass
    root = glb.skin(skin, attributes) if skin else 0
    for node in nodes:
        root = glb.add('nodes', {**node, 'children': [root]})
    glb.document['scenes'][0]['nodes'] = [root]

    for index, triangles in enumerate(handler.get_triangles()):
        if not triangles:
            continue
        base_vertex = mesh.m_SubMeshes[index].baseVertex or 0
        indices = [value + base_vertex for a, b, c in triangles for value in (c, b, a)]
        if min(indices) < 0 or max(indices) >= len(vertices):
            raise ValueError('A Unity submesh has out-of-range indices.')
        primitive = {'attributes': attributes, 'indices': glb.accessor(indices, 'I', 'SCALAR', 5125)}
        if index < len(material_pointers):
            material = _read_pointer(material_pointers[index])
            if material:
                primitive['material'] = glb.material(material, 'TEXCOORD_0' in attributes, warnings)
            elif material_pointers[index]:
                warnings.append({'name': mesh.m_Name, 'reason': 'A material references an asset outside the Unity bundle.'})
        glb.primitives.append(primitive)
    if not glb.primitives:
        raise ValueError('The Unity mesh has no supported triangle submeshes.')
    return glb.bytes()


def _has_z_up_bind_pose(bind_poses, minimum, maximum):
    # Only infer an axis when both the garment bounds and its resting joints rise
    # from the character origin along +Z. A wide mesh alone does not establish up.
    if not bind_poses or len(bind_poses) < 4:
        return False
    z_span = maximum[2] - minimum[2]
    y_center = (maximum[1] + minimum[1]) / 2
    z_center = (maximum[2] + minimum[2]) / 2
    y_extent = (maximum[1] - minimum[1]) / 2
    if z_span < .05 or minimum[2] < -.05 * z_span or z_center <= max(2 * abs(y_center), y_extent):
        return False

    import numpy as np

    # An inverse bind matrix maps mesh coordinates into a bone's local space.
    # Solving for that bone's origin gives its bind location in mesh coordinates.
    matrices = np.array([[[getattr(pose, f'e{row}{column}') for column in range(4)]
                          for row in range(3)] for pose in bind_poses])
    if not np.isfinite(matrices).all():
        return False
    try:
        joints = np.linalg.solve(matrices[:, :, :3], -matrices[:, :, 3:])[:, :, 0]
    except np.linalg.LinAlgError:
        return False
    median_z = np.median(joints[:, 2])
    median_depth = np.median(np.abs(joints[:, 1]))
    return minimum[2] <= median_z <= maximum[2] and median_z > max(.05, 2.25 * median_depth)


class _Glb:
    def __init__(self, name):
        self.binary = bytearray()
        self.primitives = []
        self.texture_indices = {}
        self.document = {
            'asset': {'version': '2.0', 'generator': 'KesslurClothTool'},
            'scene': 0, 'scenes': [{'nodes': [0], 'extras': {'clothToolUnityBundle': True}}], 'nodes': [{'mesh': 0}],
            'meshes': [{'name': name, 'primitives': self.primitives}],
            'accessors': [], 'bufferViews': [],
        }

    def add(self, key, value):
        entries = self.document.setdefault(key, [])
        entries.append(value)
        return len(entries) - 1

    def append(self, data):
        view = self.add('bufferViews', {'buffer': 0, 'byteOffset': len(self.binary), 'byteLength': len(data)})
        self.binary.extend(data)
        self.binary.extend(b'\0' * (-len(self.binary) % 4))
        return view

    def accessor(self, rows, scalar, kind, component_type, **bounds):
        from array import array

        values = array(scalar, rows if kind == 'SCALAR' else (value for row in rows for value in row))
        view = self.append(values.tobytes())
        return self.add('accessors', {'bufferView': view, 'componentType': component_type,
                                     'count': len(rows), 'type': kind, **bounds})

    def skin(self, data, attributes):
        names, parents, local, inverse, joints, weights = data
        # The inverse binds are in renderer-local space. Keep the mesh and
        # bone roots under the same prefab transform, including any axis fix.
        bone_nodes = [self.add('nodes', {'name': name, 'matrix': matrix.flatten(order='F').tolist()})
                      for name,matrix in zip(names,local)]
        roots = [0]
        for node,parent in zip(bone_nodes,parents):
            if parent is None:
                roots.append(node)
            else:
                self.document['nodes'][bone_nodes[parent]].setdefault('children', []).append(node)
        root = self.add('nodes', {'children': roots})
        bind = self.accessor([matrix.flatten(order='F') for matrix in inverse], 'f', 'MAT4', 5126)
        self.document['nodes'][0]['skin'] = self.add('skins', {'joints': bone_nodes, 'inverseBindMatrices': bind})
        attributes['JOINTS_0'] = self.accessor(joints, 'H', 'VEC4', 5123)
        attributes['WEIGHTS_0'] = self.accessor(weights, 'f', 'VEC4', 5126)
        return root

    def material(self, material, with_uvs, warnings):
        saved = material.m_SavedProperties
        colors = dict(saved.m_Colors)
        color = colors.get('_BaseColor') or colors.get('_Color')
        pbr = {'metallicFactor': 0}
        if color:
            pbr['baseColorFactor'] = [min(1, max(0, getattr(color, channel))) for channel in 'rgba']
        result = {'name': material.m_Name, 'pbrMetallicRoughness': pbr}
        if with_uvs:
            bindings = dict(saved.m_TexEnvs)
            for target, key, properties in [(pbr, 'baseColorTexture', ('_BaseMap', '_MainTex', '_BaseColorMap')),
                                             (result, 'normalTexture', ('_BumpMap', '_NormalMap'))]:
                binding = next((bindings[prop] for prop in properties if prop in bindings and bindings[prop].m_Texture), None)
                if not binding:
                    continue
                try:
                    target[key] = {'index': self.texture(binding.m_Texture)}
                except (ValueError, NotImplementedError, OSError, KeyError, IndexError, RuntimeError) as error:
                    warnings.append({'name': material.m_Name, 'reason': f'{key}: {error}'})
        return self.add('materials', result)

    def texture(self, pointer):
        texture = _read_pointer(pointer)
        if not texture:
            raise ValueError('Texture data is outside the Unity bundle.')
        if texture.object_reader.type.name != 'Texture2D':
            raise ValueError('Only Unity Texture2D material maps are supported.')
        reader = texture.object_reader
        key = (reader.assets_file, reader.path_id)
        if key not in self.texture_indices:
            if not 0 < texture.m_Width * texture.m_Height <= MAX_TEXTURE_PIXELS:
                raise ValueError('The Unity texture exceeds the supported pixel count.')
            image_file = BytesIO()
            texture.image.save(image_file, 'PNG')
            image = self.add('images', {'bufferView': self.append(image_file.getvalue()), 'mimeType': 'image/png',
                                        'name': texture.m_Name})
            self.texture_indices[key] = self.add('textures', {'source': image})
        return self.texture_indices[key]

    def bytes(self):
        self.document['buffers'] = [{'byteLength': len(self.binary)}]
        metadata = json.dumps(self.document, separators=(',', ':'), allow_nan=False).encode()
        metadata += b' ' * (-len(metadata) % 4)
        chunks = struct.pack('<I4s', len(metadata), b'JSON') + metadata
        chunks += struct.pack('<I4s', len(self.binary), b'BIN\0') + self.binary
        return struct.pack('<4sII', b'glTF', 2, 12 + len(chunks)) + chunks
