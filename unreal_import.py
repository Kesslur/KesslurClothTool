"""Convert Unreal PAKs with CUE4Parse CLI or a configured UE Viewer."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen

import work_progress
import unreal_game_setup


# Build 142058 is verified with the UE5.3 importer. The guide's latest download changes with game updates.
READY_OR_NOT_MAPPINGS_URL = (
    'https://raw.githubusercontent.com/QuantumNuke75/Unofficial-Modding-Guide/'
    'a629089de5a0fa7564c4cf79ec2b5441f49d0949/downloads/Mappings.usmap'
)
READY_OR_NOT_MAPPINGS_SHA256 = 'f1ce422460be333aaee3f73a8802e7269be9d83aba9033606794abd3a8b32848'


def _run_decoder(command, work, log, cancelled, timeout, *, environment=None, on_progress=None):
    codec_dir = work / 'decoder-temp'
    env = environment
    if codec_dir.is_dir():
        env = {**(os.environ if env is None else env), 'TEMP': str(codec_dir), 'TMP': str(codec_dir)}
    with subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=log,
                          stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
        started = time.monotonic()
        deadline = started + timeout
        next_report = started + 1
        while process.poll() is None:
            now = time.monotonic()
            if cancelled() or now >= deadline:
                process.kill()
                process.wait()
                raise ValueError('Import cancelled' if cancelled() else 'The Unreal decoder timed out.')
            if on_progress and now >= next_report:
                on_progress()
                next_report = now + 1
            time.sleep(.1)
        return process.returncode


def _ready_or_not_version(executable, archive, work, cancelled, *, directory=False):
    work_progress.update('Checking Unreal archive type', 0, 1)
    with tempfile.TemporaryFile(dir=work) as log:
        command = [str(executable), '--input' if directory else '--pak', str(archive), '--list', '--format', 'csv',
                   '--package', 'ReadyOrNot/Content/*.uasset']
        if _run_decoder(command, work, log, cancelled, 30):
            return None
        log.seek(0)
        modern = False
        for line in log:
            entry = line.lower()
            # Pre-UE5 Ready or Not cooked character assets below a second game directory.
            if entry.startswith(b'readyornot/content/readyornot/character/'):
                return 'GAME_UE4_27'
            modern |= entry.startswith(b'readyornot/content/')
        return 'GAME_UE5_3' if modern else None


def _ready_or_not_mappings(cache, cancelled):
    target = cache / 'ReadyOrNot-UE5.3-142058.usmap'
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == READY_OR_NOT_MAPPINGS_SHA256:
        return target
    work_progress.update('Downloading Ready or Not UE5.3 mappings', 0, 1)
    try:
        request = Request(READY_OR_NOT_MAPPINGS_URL, headers={'User-Agent': 'KesslurClothTool'})
        with urlopen(request, timeout=12) as response:
            content = response.read(4 * 1024 * 1024 + 1)
    except OSError as error:
        raise ValueError('Could not download the Ready or Not mappings. Connect to the internet and retry, or select a local UE5.3 .usmap in Optional local model importer.') from error
    if cancelled():
        raise ValueError('Import cancelled')
    if hashlib.sha256(content).hexdigest() != READY_OR_NOT_MAPPINGS_SHA256:
        raise ValueError('The downloaded Ready or Not UE5.3 mappings failed verification. Retry the import or select a compatible local .usmap in Optional local model importer.')
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as temporary:
        temporary.write(content)
    staging = Path(temporary.name)
    try:
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    return target


def _settings(data):
    path = Path(data) / 'unreal-import.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def configure(data, executable, game, mappings='', oodle='', packages=''):
    path = Path(executable).expanduser().resolve() if executable else None
    if path and (not path.is_file() or not re.fullmatch(r'(?:umodel[^/\\]*|cue4parse)\.exe', path.name, re.I)):
        raise ValueError('Choose umodel.exe or cue4parse.exe, or leave the path empty for the bundled decoder.')
    mapping = Path(mappings).expanduser().resolve() if mappings else None
    if mapping and (not mapping.is_file() or mapping.suffix.lower() != '.usmap'):
        raise ValueError('Choose a local Unreal .usmap mappings file.')
    if mapping and path and path.name.lower().startswith('umodel'):
        raise ValueError('Use CUE4Parse to import archives with .usmap mappings.')
    codec = Path(oodle).expanduser().resolve() if oodle else None
    if codec and (not codec.is_file() or codec.name.lower() not in OODLE_FILENAMES):
        raise ValueError('Choose a local oo2core_9_win64.dll or oodle-data-shared.dll.')
    game = str(game).strip()
    if game and not re.fullmatch(r'[a-zA-Z0-9._+-]{1,40}', game):
        raise ValueError('Enter a UE Viewer game tag, such as ue4.27.')
    if game and (not path or path.name.lower()=='cue4parse.exe'):
        match = re.fullmatch(r'(?:GAME_)?UE([45])[._](\d+)', game, re.I)
        if match:
            game = f'GAME_UE{match[1]}_{match[2]}'
        elif game.upper() != 'GAME_UE5_LATEST':
            raise ValueError('Enter a CUE4Parse game version such as UE5.3 or leave it empty.')
    filters = list(dict.fromkeys(line.strip() for line in str(packages).splitlines() if line.strip()))
    if len(filters) > 64 or any(len(pattern) > 400 or not pattern.lower().endswith('.uasset') or
                               any(ord(char) < 32 for char in pattern) for pattern in filters):
        raise ValueError('Enter up to 64 Unreal asset paths or wildcard patterns ending in .uasset, one per line.')
    settings = {'path': str(path) if path else '', 'game': game, 'mappings': str(mapping) if mapping else '',
                'oodle': str(codec) if codec else '', 'packages': filters}
    Path(data).mkdir(parents=True, exist_ok=True)
    (Path(data) / 'unreal-import.json').write_text(json.dumps(settings), encoding='utf-8')
    return settings


def _decoder_outputs(output, cancelled):
    from archives import MAX_FILE, MAX_FILES, MAX_TOTAL, clean_path

    pending = []
    total = 0
    allowed = MODEL_SUFFIXES | TEXTURE_SUFFIXES | {'.bin'}
    for directory, children, files in os.walk(output, followlinks=False):
        folder = Path(directory)
        children[:] = sorted(child for child in children if not _linked(folder / child))
        for filename in sorted(files):
            candidate = folder / filename
            if candidate.suffix.lower() not in allowed or _linked(candidate) or not candidate.is_file():
                continue
            if cancelled():
                raise ValueError('Import cancelled')
            size = candidate.stat().st_size
            total += size
            if size > MAX_FILE or total > MAX_TOTAL or len(pending) >= MAX_FILES:
                raise ValueError('The Unreal decoder output exceeds the archive import limits.')
            pending.append((clean_path(candidate.relative_to(output).as_posix()), candidate))
    return pending


OODLE_FILENAMES = unreal_game_setup.OODLE_FILENAMES
MODEL_SUFFIXES = {'.psk', '.pskx', '.gltf', '.glb'}
TEXTURE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp', '.dds'}


def _stage_oodle(work, codec):
    if not codec:
        return
    codec = Path(codec)
    if not codec.is_file() or codec.name.lower() not in OODLE_FILENAMES:
        raise ValueError('Choose the local Oodle DLL again under Optional local model importer.')
    target = work / 'decoder-temp'
    target.mkdir(exist_ok=True)
    # CUE4Parse looks in its process temporary directory. Decoder builds use either filename.
    for filename in OODLE_FILENAMES:
        shutil.copy2(codec, target / filename)


def _decoder_issues(log):
    log.seek(0)
    issues = set()
    for line in log:
        line = line.lower()
        if b'failed to decompress oodle data' in line or b'oodle decompression failed: not initialized' in line:
            issues.add('oodle')
        if b'missing script import' in line or b'object does not have a class' in line:
            issues.add('script')
        if b'mappings are missing' in line or b'missing type mapping' in line or b'unknown property' in line:
            issues.add('mappings')
    return issues


def _cue4parse_command(executable, archive, output, game, mappings, *, directory=False, packages=('*.uasset',)):
    command = [str(executable), '--input' if directory else '--pak', str(archive),
               '--output', str(output), '--mesh-format', 'ActorX', '--socket-format', 'None']
    for package in packages:
        command += ['--package', package]
    if game:
        command += ['--game', game]
    if mappings:
        command += ['--mappings', mappings]
    return command


def _shipping_binary(project):
    binaries = project/'Binaries/Win64'
    preferred = binaries/(project.name+'-Win64-Shipping.exe')
    if preferred.is_file() and not _linked(preferred):
        return preferred
    candidates = [path for path in binaries.glob('*-Win64-Shipping.exe') if path.is_file() and not _linked(path)]
    return candidates[0] if len(candidates) == 1 else None


def installed_project(folder):
    candidates = [folder]
    if folder.name.casefold() == 'content':
        candidates.append(folder.parent)
    elif folder.name.casefold() == 'paks' and folder.parent.name.casefold() == 'content':
        candidates.append(folder.parent.parent)
    candidates.extend(child for child in folder.iterdir() if not _linked(child) and child.is_dir())
    for project in candidates:
        paks = project / 'Content' / 'Paks'
        if paks.is_dir() and not _linked(paks) and _shipping_binary(project):
            return project
    return None


def _steam_libraries():
    import sys
    if sys.platform != 'win32':
        return
    import ctypes
    import winreg
    roots = []
    for hive, key, value in (
        (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'Software\WOW6432Node\Valve\Steam', 'InstallPath'),
    ):
        try:
            with winreg.OpenKey(hive, key) as handle:
                roots.append(Path(winreg.QueryValueEx(handle, value)[0]))
        except OSError:
            pass
    drives = ctypes.windll.kernel32.GetLogicalDrives()
    for index in range(26):
        if drives & (1 << index):
            roots.append(Path(chr(65+index)+':/Steam'))
    roots.append(Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'))/'Steam')
    libraries = set()
    for root in roots:
        config = root/'steamapps/libraryfolders.vdf'
        try:
            text = config.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError):
            text = ''
        candidates = [root, *(Path(path.replace('\\\\', '\\')) for path in re.findall(r'"path"\s+"([^"]+)"', text))]
        for candidate in candidates:
            common = candidate/'steamapps/common'
            if common not in libraries and common.is_dir():
                libraries.add(common)
                yield common


def resolve_game_selection(files, attached_paths):
    if not isinstance(files, list) or not 2 <= len(files) <= 512:
        raise ValueError('Choose a game folder containing the game packages.')
    fingerprints = {}
    for file in files:
        name = file['name']
        size = file['size']
        if not isinstance(name, str) or not re.fullmatch(r'[^/\\:]+\.(?:pak|utoc|ucas)', name, re.I) or type(size) is not int or size <= 0:
            raise ValueError('Invalid Unreal package selection.')
        fingerprints[name.casefold()] = size
    if len(fingerprints) < 2:
        return None

    def matches(project):
        disk = {path.name.casefold():path for path in (project/'Content/Paks').iterdir()
                if path.suffix.lower() in {'.pak','.utoc','.ucas'} and path.is_file() and not _linked(path)}
        return all(name in disk and disk[name].stat().st_size == size for name, size in fingerprints.items())

    projects = set()
    for value in attached_paths:
        path = Path(value)
        if path.is_absolute() and path.parent.name.casefold() == 'paks' and path.name.casefold() in fingerprints:
            project = installed_project(path.parent)
            if project and matches(project):
                projects.add(project.resolve())
    if projects:
        return next(iter(projects)) if len(projects) == 1 else None
    for common in _steam_libraries():
        for folder in common.iterdir():
            if not folder.is_dir():
                continue
            project = installed_project(folder)
            if project and matches(project):
                projects.add(project.resolve())
    return next(iter(projects)) if len(projects) == 1 else None


def _bodycam_packages(executable, paks, game, work, cancelled):
    retoc = Path(__file__).resolve().parent/'vendor/unreal/retoc.exe'
    extracted = work/'registry'
    registry = extracted/'Bodycam/AssetRegistry.bin'
    command = [str(executable), '--input', str(paks), '--game', game,
               '--package', 'Bodycam/AssetRegistry.bin', '--format', 'raw', '--output', str(extracted)]
    work_progress.update('Finding Bodycam clothing and characters', 0, 1, indeterminate=True)
    with tempfile.TemporaryFile(dir=work) as log:
        _run_decoder(command, work, log, cancelled, 90)
    if not registry.is_file():
        raise ValueError('Bodycam’s asset registry could not be read. Verify the local game installation and retry the import.')
    skeletal_folders = {'bodycamskin', 'zombiespackv4', 'aaamodularsoldier', 'aaamodularsoldiervol_2',
                        'aaamodularsoldierpackvol3', 'modular_casual_soldier', 'madpatient01'}
    static_folders = skeletal_folders - {'bodycamskin'}
    packages = set()
    with tempfile.TemporaryFile(dir=work) as log:
        status = _run_decoder([str(retoc), 'asset-registry', str(registry)], work, log, cancelled, 120)
        log.seek(0)
        asset_class = None
        for index, line in enumerate(log):
            if index % 8192 == 0 and cancelled():
                raise ValueError('Import cancelled')
            if line.startswith(b'    asset_class: '):
                asset_class = line.split(b'"', 2)[1]
            elif asset_class and line.startswith(b'    package_name: '):
                match = re.fullmatch(rb'    package_name: "/Game/([A-Za-z0-9_./ -]+)",\s*', line)
                if match:
                    name = match[1].decode('ascii')
                    folder = name.split('/', 1)[0].casefold()
                    skeletal = asset_class == b'SkeletalMesh' and (folder in skeletal_folders or
                        name.casefold() == 'morbid_pack_volume_3/meshes/skeletal_meshes/sk_skeleton/sk_skeleton_full')
                    static = (asset_class == b'StaticMesh' and folder in static_folders and
                              '/weapon/' not in name.casefold())
                    if skeletal or static:
                        packages.add('Bodycam/Content/'+name+'.uasset')
                asset_class = None
    if status or not packages:
        raise ValueError('No clothing or character meshes were found in Bodycam’s asset registry.')
    return (*sorted(packages), 'Bodycam/Content/ZombiesPackV4/*/Cloth/*_BaseColor.uasset')


def _bodycam_character(relative):
    path = '/'+relative.casefold()
    stem = Path(path).stem
    if '/bodycamskin/' in path:
        return '/arms/' not in path
    if '/madpatient01_character/' in path or stem == 'sk_skeleton_full':
        return True
    return ('/zombiespackv4/' in path and '/cloth/' not in path and
            not stem.startswith('camisole') and stem != 'joker_chemise_pantalon' and
            not re.search(r'(?:_head|cloth(?:es)?\d*)$', stem))


def read_installed_game(project, data, sink, cancelled):
    settings = _settings(data) if data is not None else {}
    bundled = Path(__file__).resolve().parent / 'vendor' / 'unreal' / 'cue4parse.exe'
    executable = Path(settings.get('path') or bundled)
    if executable.stem.casefold() != 'cue4parse' or not executable.is_file():
        raise ValueError('Installed Unreal games require CUE4Parse. Choose the bundled decoder under Optional local model importer.')
    paks = project / 'Content' / 'Paks'
    name = project.name
    binary = _shipping_binary(project)
    if not binary:
        raise ValueError('The Unreal game executable could not be found in '+name+'.')
    bodycam = name.casefold() == 'bodycam'
    manual_mapping = settings.get('mappings')
    local_mapping = Path(manual_mapping) if manual_mapping and Path(manual_mapping).is_file() else unreal_game_setup.local_mapping(project, data)
    mappings = local_mapping
    game = unreal_game_setup.detect_engine(project, binary) or settings.get('game') or None
    packages = settings.get('packages') or ()
    with tempfile.TemporaryDirectory(prefix='clothroom-game-') as directory:
        work = Path(directory)
        cache = (Path(data) if data is not None else work)/'unreal-game-cache'
        configured_codec = settings.get('oodle')
        codec = configured_codec if configured_codec and Path(configured_codec).is_file() else unreal_game_setup.find_oodle(project, cache)
        setup_error = None
        if not codec and (bodycam or unreal_game_setup.needs_oodle(paks, cancelled)):
            try:
                codec = unreal_game_setup.download_oodle(cache, cancelled)
            except ValueError as error:
                if cancelled():
                    raise
                setup_error = error

        def resolve_mapping():
            nonlocal game, mappings, setup_error
            try:
                generated, detected = unreal_game_setup.generate_mapping(
                    project, binary, paks, game, codec, cache, work, cancelled, _run_decoder)
                mappings = mappings or generated
                game = game or detected
            except (ValueError, OSError) as error:
                if cancelled():
                    raise
                setup_error = setup_error or error

        if not mappings or not game:
            resolve_mapping()
        if bodycam and not mappings and setup_error:
            raise setup_error
        game = game or ('GAME_UE5_5' if bodycam else None)

        def decode(output):
            _stage_oodle(work, codec)
            selected = packages or (_bodycam_packages(executable, paks, game, work, cancelled) if bodycam else (
                '*/Clothing/*.uasset', '*/Outfits/*.uasset', '*/Characters/*/SK*.uasset',
                '*/Peds/*.uasset', '*/Character/*/SK*.uasset'))
            package_file = work/'packages.txt'
            package_file.write_text('\n'.join(selected), encoding='utf-8')
            command = _cue4parse_command(executable, paks, output, game, str(mappings) if mappings else None,
                                         directory=True, packages=()) + ['--config', str(package_file), '--verbose']
            label = 'Decoding clothing and characters from '+name
            work_progress.update(label, 0, 1, indeterminate=True)

            def report_decode():
                models = textures = 0
                for _, _, names in os.walk(output, followlinks=False):
                    for filename in names:
                        suffix = Path(filename).suffix.lower()
                        models += suffix in MODEL_SUFFIXES
                        textures += suffix in TEXTURE_SUFFIXES
                if models or textures:
                    model_count = f'{models:,} model' + ('s' if models != 1 else '')
                    texture_count = f'{textures:,} texture' + ('s' if textures != 1 else '')
                    work_progress.update(f'{label} · {model_count} and {texture_count} found',
                                         0, 1, indeterminate=True)

            with tempfile.TemporaryFile(dir=work) as log:
                _run_decoder(command, work, log, cancelled, 1800 if bodycam else 900, on_progress=report_decode)
                issues = _decoder_issues(log)
            return _decoder_outputs(output, cancelled), issues

        pending, issues = decode(work/'output')
        if not codec and 'oodle' in issues and setup_error is None:
            try:
                codec = unreal_game_setup.download_oodle(cache, cancelled)
            except ValueError as error:
                if cancelled():
                    raise
                setup_error = error
            if codec:
                if not local_mapping:
                    mappings = None
                    resolve_mapping()
                pending, issues = decode(work/'oodle-output')
        if not any(path.suffix.lower() in MODEL_SUFFIXES for _, path in pending):
            if setup_error:
                raise setup_error
            if 'oodle' in issues:
                raise ValueError(name + ' uses Oodle compression. Set a local Oodle DLL under Optional local model importer.')
            raise ValueError('No clothing or character meshes could be decoded from ' + name +
                             '. Check the Unreal version and matching .usmap under Optional local model importer.')
        records = []
        label = 'Saving '+name+' models and textures'
        for index, (relative, path) in enumerate(pending):
            if cancelled():
                raise ValueError('Import cancelled')
            work_progress.update(f'{label} · {index:,} of {len(pending):,} files', index, len(pending))
            record = sink(path.name, path)
            if bodycam and path.suffix.lower() in {'.psk', '.pskx'} and _bodycam_character(relative):
                record['importedCharacter'] = True
            records.append((relative, record))
        return records


def read_pak(path, name, data, sink, cancelled):
    settings = _settings(data) if data is not None else {}
    bundled = Path(__file__).resolve().parent / 'vendor' / 'unreal' / 'cue4parse.exe'
    executable = settings.get('path') or (bundled if bundled.is_file() else shutil.which('cue4parse') or shutil.which('umodel'))
    mappings = settings.get('mappings')
    game = settings.get('game')
    with tempfile.TemporaryDirectory(prefix='clothroom-pak-') as work:
        work = Path(work)
        source, output = work / 'input', work / 'output'
        source.mkdir()
        output.mkdir()
        # Mount only the selected archive, preserving its name for the exporter.
        filename = Path(name.replace('\\', '/')).name
        if not filename.lower().endswith('.pak') or ':' in filename:
            raise ValueError('Choose an Unreal .pak file.')
        archive = source / filename
        with Path(path).open('rb') as original, archive.open('wb') as staged:
            while chunk := original.read(1024 * 1024):
                if cancelled():
                    raise ValueError('Import cancelled')
                staged.write(chunk)
        probe = bundled if bundled.is_file() else executable
        detected = None
        if probe and Path(probe).stem.lower() == 'cue4parse' and Path(probe).is_file():
            detected = _ready_or_not_version(probe, archive, work, cancelled)

        def modern_mappings():
            configured = settings.get('mappings')
            if settings.get('game') == 'GAME_UE5_3' and configured and Path(configured).is_file():
                return configured
            cache = Path(data) / 'unreal-mappings' if data is not None else work
            return str(_ready_or_not_mappings(cache, cancelled))

        if detected:
            executable = probe
            mappings = None if detected == 'GAME_UE4_27' else modern_mappings()
            game = detected
        if not executable or not Path(executable).is_file():
            raise ValueError('The Unreal decoder is unavailable. Select cue4parse.exe or umodel.exe under Optional local model importer.')
        if mappings and not Path(mappings).is_file():
            raise ValueError('The configured Unreal .usmap file was moved. Choose it again under Optional local model importer.')
        cue4parse = Path(executable).stem.lower() == 'cue4parse'
        if cue4parse:
            _stage_oodle(work, settings.get('oodle'))
            command = _cue4parse_command(executable, archive, output, game, mappings) + ['--verbose']
        else:
            command = [str(executable), '-export', '-gltf', '-png', '-noanim', f'-path={source}', f'-out={output}']
            if game:
                command.append('-game=' + game)
            command.append('*.uasset')
        work_progress.update('Decoding Unreal meshes and textures', 0, 1)
        with (work / 'decoder.log').open('w+b') as log:
            returncode = _run_decoder(command, work, log, cancelled, 300)
            issues = _decoder_issues(log)
            log.seek(max(0, log.tell() - 4096))
            detail = log.read().decode('utf-8', errors='replace').strip().splitlines()
        model_suffixes = {'.psk', '.pskx', '.gltf', '.glb'}
        pending = _decoder_outputs(output, cancelled)
        has_meshes = any(candidate.suffix.lower() in model_suffixes for _, candidate in pending)
        if not has_meshes and detected == 'GAME_UE4_27':
            # Modern Ready or Not mods can still cook meshes under the legacy character path.
            retry_output = work / 'ue5-output'
            retry_output.mkdir()
            retry_command = _cue4parse_command(executable, archive, retry_output, 'GAME_UE5_3', modern_mappings())
            work_progress.update('Retrying Ready or Not meshes with UE5.3', 0, 1)
            with tempfile.TemporaryFile(dir=work) as log:
                _run_decoder(retry_command, work, log, cancelled, 300)
            pending = _decoder_outputs(retry_output, cancelled)
            has_meshes = any(candidate.suffix.lower() in model_suffixes for _, candidate in pending)
        if not has_meshes:
            if any(candidate.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp', '.dds'} for _, candidate in pending):
                raise ValueError('Texture images were decoded, but no clothing mesh was found. '
                                 'If this is a recolor mod, import its base clothing mesh separately and apply the textures to it.')
            if cue4parse:
                if 'oodle' in issues:
                    raise ValueError('This PAK uses Oodle compression. Set a local Oodle DLL under Optional local model importer.')
                raise ValueError('The Unreal decoder did not find usable meshes. For unversioned PAKs, set the game version and matching .usmap file under Advanced library actions → Optional local model importer.')
            raise ValueError('UE Viewer found no supported meshes in this PAK. Check its engine support and configured game tag.' +
                             (' ' + detail[-1][:220] if returncode and detail else ''))
        entries = []
        for index, (relative, candidate) in enumerate(pending):
            if cancelled():
                raise ValueError('Import cancelled')
            work_progress.update('Importing '+Path(relative).name, index, len(pending))
            entries.append((relative, sink(Path(relative).name, candidate) if sink else candidate.read_bytes()))
        return entries


def read_unreal_files(records, data, asset_path, sink, cancelled):
    from archives import UNREAL_FILES, MAX_FILE, MAX_FILES, MAX_TOTAL, clean_path

    if not isinstance(records, list) or len(records)>MAX_FILES:
        raise ValueError('Too many Unreal package files.')
    settings = _settings(data)
    bundled = Path(__file__).resolve().parent / 'vendor' / 'unreal' / 'cue4parse.exe'
    executable = Path(settings.get('path') or bundled)
    if executable.stem.lower()!='cue4parse' or not executable.is_file():
        raise ValueError('Loose Unreal packages and IoStore containers require CUE4Parse.')
    with tempfile.TemporaryDirectory(prefix='clothroom-unreal-') as directory:
        work = Path(directory)
        inputs, output = work/'input', work/'output'
        inputs.mkdir()
        output.mkdir()
        _stage_oodle(work, settings.get('oodle'))
        paths = set()
        total = 0
        sources = []
        for record in records:
            relative = clean_path(record.get('sourcePath') or record['name'])
            suffix = Path(relative).suffix.lower()
            if suffix not in UNREAL_FILES|{'.pak'}:
                continue
            key = relative.casefold()
            if key in paths:
                raise ValueError('Duplicate Unreal package path: '+relative)
            paths.add(key)
            sources.append((relative,asset_path(record['id'])))
        toc_paths = [name for name in paths if name.endswith('.utoc')]
        for toc in toc_paths:
            if toc[:-5]+'.ucas' not in paths:
                raise ValueError('Include the matching .ucas file with '+Path(toc).name+'.')
        if not toc_paths and not any(name.endswith('.uasset') for name in paths):
            raise ValueError('Select the .uasset or .utoc together with its companion files.')
        for relative, source in sources:
            size = source.stat().st_size
            total += size
            if size>MAX_FILE or total>MAX_TOTAL:
                raise ValueError('The Unreal package files exceed the import limits.')
            target = inputs/relative
            target.parent.mkdir(parents=True,exist_ok=True)
            with source.open('rb') as original,target.open('wb') as staged:
                while chunk := original.read(1024*1024):
                    if cancelled():raise ValueError('Import cancelled')
                    staged.write(chunk)
        game,mappings = settings.get('game'),settings.get('mappings')
        inferred = not game

        def ready_mappings():
            return str(_ready_or_not_mappings(Path(data)/'unreal-mappings',cancelled))

        if inferred:
            flags = tuple('/'+name for name in paths)
            if any('/readyornot/content/readyornot/character/' in name for name in flags):
                game = 'GAME_UE4_27'
            elif any('/readyornot/content/' in name for name in flags):
                game = 'GAME_UE5_3'
            else:
                game = _ready_or_not_version(executable,inputs,work,cancelled,directory=True)
            if game=='GAME_UE5_3' and not mappings:
                mappings = ready_mappings()
        if mappings and not Path(mappings).is_file():
            raise ValueError('Choose an available Unreal .usmap file in Optional local model importer.')
        def decode(target, version, mapping):
            command=_cue4parse_command(executable,inputs,target,version,mapping,directory=True)+['--verbose']
            with tempfile.TemporaryFile(dir=work) as log:
                _run_decoder(command,work,log,cancelled,300)
                issues = _decoder_issues(log)
            return _decoder_outputs(target,cancelled),issues

        work_progress.update('Decoding Unreal packages and companions',0,1)
        pending,issues=decode(output,game,mappings)
        if inferred and game=='GAME_UE4_27' and not any(path.suffix.lower() in {'.psk','.pskx','.glb','.gltf'} for _,path in pending):
            retry=work/'ue5-output'
            retry.mkdir()
            retry_pending,retry_issues=decode(retry,'GAME_UE5_3',ready_mappings())
            pending=retry_pending or pending
            issues|=retry_issues
        if not pending:
            if 'oodle' in issues:
                raise ValueError('The Unreal decoder could not decompress Oodle data. Set a local Oodle DLL under Optional local model importer.')
            if toc_paths and not any(Path(toc).name == 'global.utoc' for toc in toc_paths):
                raise ValueError('This IoStore mod may need the matching game’s global.utoc and global.ucas for Unreal class definitions. Import them alongside the mod and choose the matching .usmap if required.')
            if toc_paths and 'script' in issues:
                raise ValueError('The IoStore decoder could not resolve Unreal classes. Use global.utoc, global.ucas and .usmap mappings from the same game build as the mod.')
            raise ValueError('No meshes or textures could be decoded. Include the Unreal companion files and check the game version and .usmap settings.')
        return [(name,sink(Path(name).name,path)) for name,path in pending]


def _linked(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))
