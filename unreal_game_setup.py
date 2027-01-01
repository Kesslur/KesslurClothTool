"""Resolve dependencies for installed Unreal games without launching the game."""

import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen

import work_progress


OODLE_FILENAMES = ('oodle-data-shared.dll', 'oo2core_9_win64.dll')
# This is the same pinned Windows redist version and digest used by repak.
OODLE_SHA256 = '6f5d41a7892ea6b2db420f2458dad2f84a63901c9a93ce9497337b16c195f457'
OODLE_URL = (
    'https://raw.githubusercontent.com/WorkingRobot/OodleUE/main/'
    'Engine/Source/Programs/Shared/EpicGames.Oodle/Sdk/2.9.10/win/redist/oo2core_9_win64.dll'
)


def _file_hash(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def _engine_tag(version):
    match = re.fullmatch(r'([45])\.(\d{1,2})', str(version))
    return f'GAME_UE{match[1]}_{match[2]}' if match else None


def detect_engine(project, binary):
    for root in (project, project.parent):
        try:
            version = json.loads((root/'Engine/Build/Build.version').read_text(encoding='utf-8-sig'))
            if tag := _engine_tag(f"{version['MajorVersion']}.{version['MinorVersion']}"):
                return tag
        except (OSError, ValueError, KeyError, TypeError):
            pass
    marker = re.compile(rb'\+\+UE[45]\+Release-([45]\.[0-9]{1,2})(?![0-9])')
    if binary.stat().st_size:
        with binary.open('rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as image:
            versions = set(marker.findall(image))
            if len(versions) == 1:
                return _engine_tag(versions.pop().decode('ascii'))
    return None


def _trusted_oodle(path):
    if path.stat().st_size > 16*1024*1024:
        return False
    if _file_hash(path) == OODLE_SHA256:
        return True
    system = Path(os.environ.get('SystemRoot', r'C:\Windows'))
    powershell = system/'System32/WindowsPowerShell/v1.0/powershell.exe'
    # A selected game folder may be an extracted archive. Only auto-load trusted DLLs.
    script = (
        '$sig=Get-AuthenticodeSignature -LiteralPath $env:KESSLUR_OODLE_CANDIDATE; '
        'if ($sig.Status -eq "Valid" -and $sig.SignerCertificate.GetNameInfo("SimpleName",$false) -match '
        '"^(?:Epic Games|RAD Game Tools)(?:,? Inc\\.?)?$") { exit 0 }; exit 1'
    )
    try:
        result = subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', script],
                                env={**os.environ, 'KESSLUR_OODLE_CANDIDATE': str(path)},
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=8)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def find_oodle(project, cache):
    for folder in (project/'Binaries/Win64', project/'Content/Paks', project/'Engine/Binaries/Win64',
                   project.parent/'Engine/Binaries/Win64', project,
                   project.parent/'Engine/Binaries/DotNET/AutomationTool'):
        for filename in OODLE_FILENAMES:
            path = folder/filename
            if path.is_file() and _trusted_oodle(path):
                return path
    pinned = cache/OODLE_FILENAMES[1]
    return pinned if pinned.is_file() and pinned.stat().st_size <= 16*1024*1024 and _file_hash(pinned) == OODLE_SHA256 else None


def download_oodle(cache, cancelled):
    work_progress.update('Preparing Oodle decompression', 0, 1)
    try:
        with urlopen(Request(OODLE_URL, headers={'User-Agent': 'KesslurClothTool'}), timeout=12) as response:
            content = response.read(2*1024*1024+1)
    except OSError as error:
        raise ValueError('This game needs Oodle. Connect to the internet for the first import, or choose a local Oodle DLL in Optional local model importer.') from error
    if hashlib.sha256(content).hexdigest() != OODLE_SHA256:
        raise ValueError('The downloaded Oodle runtime did not pass verification. Retry or select a local Oodle DLL.')
    if cancelled():
        raise ValueError('Import cancelled')
    cache.mkdir(parents=True, exist_ok=True)
    target = cache/OODLE_FILENAMES[1]
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as file:
        file.write(content)
    temporary = Path(file.name)
    try:
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def needs_oodle(paks, cancelled):
    for path in paks.glob('*.pak'):
        if cancelled():
            raise ValueError('Import cancelled')
        with path.open('rb') as file:
            file.seek(-min(512, path.stat().st_size), os.SEEK_END)
            if b'Oodle\0' in file.read():
                return True
    return False


def _valid_mapping(path):
    try:
        with path.open('rb') as file:
            return file.read(2) == b'\xc4\x30' and 16 < path.stat().st_size <= 128*1024*1024
    except OSError:
        return False


def local_mapping(project, workspace):
    folders = (project/'Binaries/Win64', project, project/'Content/Paks')
    named_folders = (*folders, project.parent)
    if workspace is not None:
        named_folders = (*named_folders, Path(workspace)/'unreal-mappings')
    for folder in named_folders:
        candidate = folder/(project.name+'.usmap')
        if _valid_mapping(candidate):
            return candidate
    candidates = [path for folder in folders for path in folder.glob('*.usmap') if _valid_mapping(path)]
    return candidates[0] if len(candidates) == 1 else None
    return None


def _build_key(binary, paks, game, codec):
    digest = hashlib.sha256(b'marauder-1.0.0')
    digest.update(_file_hash(binary).encode('ascii'))
    digest.update(str(game).encode('ascii'))
    if codec:
        digest.update(_file_hash(Path(codec)).encode('ascii'))
    for path in sorted(paks.rglob('*')):
        if path.suffix.lower() in {'.pak', '.utoc', '.ucas'} and path.is_file():
            info = path.stat()
            digest.update(json.dumps([path.relative_to(paks).as_posix(), info.st_size, info.st_mtime_ns]).encode())
    return digest.hexdigest()


def generate_mapping(project, binary, paks, game, codec, cache, work, cancelled, run):
    fingerprint = _build_key(binary, paks, game, codec)
    target = cache/fingerprint
    mapping = target/'game.usmap'
    report = target/'engine.json'
    if _valid_mapping(mapping) and report.is_file():
        try:
            return mapping, _engine_tag(json.loads(report.read_text(encoding='utf-8'))['engineVersion'])
        except (OSError, ValueError, KeyError, TypeError):
            pass
    work_progress.update('Generating Unreal mappings from '+project.name, 0, 1)
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target) as staging:
        staging = Path(staging)
        output = staging/'game.usmap'
        metadata = staging/'engine.json'
        log_path = staging/'generator.log'
        env = os.environ.copy()
        # Disable Marauder's independent DLL discovery. The resolved path is absolute.
        env['UE_OODLE_LIB'] = str(codec or (work/'no-oodle'))
        command = [sys.executable]
        if getattr(sys, 'frozen', False):
            command += ['--generate-unreal-mappings', str(log_path)]
        else:
            dependency_path = Path(__file__).resolve().parent/'build/unreal-mapping-deps'
            env['PYTHONPATH'] = os.pathsep.join(filter(None, (str(dependency_path), env.get('PYTHONPATH'))))
            command += ['-u', '-m', 'usmap_generator']
        command += ['generate', str(binary), '--paks', str(paks), '--output', str(output), '--report', str(metadata)]
        if game and (match := re.fullmatch(r'GAME_UE([45])_(\d+)', game)):
            command += ['--engine-version', f'{match[1]}.{match[2]}']
        with tempfile.TemporaryFile(dir=work) as log:
            status = run(command, work, log, cancelled, 900, environment=env)
        if status or not _valid_mapping(output) or not metadata.is_file():
            raise ValueError('Could not generate Unreal mappings for '+project.name+'. A matching .usmap may be needed for this build.')
        engine = _engine_tag(json.loads(metadata.read_text(encoding='utf-8')).get('engineVersion'))
        output.replace(mapping)
        metadata.replace(report)
        return mapping, engine


def run_mapping_worker(argv):
    # The portable Windows executable has no console streams.
    from contextlib import redirect_stdout, redirect_stderr
    with Path(argv[0]).open('w', encoding='utf-8') as log, redirect_stdout(log), redirect_stderr(log):
        from usmap_generator.cli import main
        return main(argv[1:])
