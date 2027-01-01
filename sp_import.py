"""Read-only extraction of GTA V freemode clothing from single-player packages."""
import hashlib
import json
import logging
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from archives import ARCHIVE_COUNT_ERROR, MAX_ARCHIVE_ENTRIES, MAX_FILE, MAX_FILES, MAX_TOTAL, clean_path
import work_progress

COLLECTION = re.compile(r'mp_[mf]_freemode_01(?:_[a-z0-9_]+)?', re.I)
ADDON_COLLECTION = re.compile(r'mp_([mf])_freemode_[a-z0-9]+_[0-9]+', re.I)
CLOTHING = re.compile(
    r'(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|head|berd|hair|uppr|lowr|hand|feet|teef|accs|task|decl|jbib)'
    r'_(diff_)?(\d{3,4})(?:_[a-z0-9_]+)?\.(ydd|ytd|yld)', re.I)


class NoFreemodeModels(ValueError):
    pass


def garment_name(destination):
    parts = destination.replace('\\', '/').split('/')
    prefix, separator, short = parts[-1].rpartition('^')
    if not separator:
        short = parts[-1]
    match = CLOTHING.fullmatch(short)
    if not match or (match[2] is not None) != (match[4].lower() == 'ytd'):
        return None
    collections = [prefix] if separator else reversed(parts[:-1])
    for candidate in collections:
        collection = candidate.lower().removesuffix('.rpf')
        if COLLECTION.fullmatch(collection):
            break
        addon = ADDON_COLLECTION.fullmatch(collection)
        if addon:
            collection = f'mp_{addon[1]}_freemode_01_{collection}'
            break
    else:
        return None
    return collection + '^' + short.lower(), (collection, match[1].lower(), int(match[3])), match[4].lower()


def audit_models(paths, stage):
    import native_assets as native

    request = stage / 'model-audit.json'
    report = stage / 'import-models.json'
    request.write_text(json.dumps([str(path) for path in paths]), encoding='utf-8')
    native.bridge('audit-import-models', request, stage)
    if not report.is_file():
        raise ValueError('The native helper did not return a model audit. Use the current Windows build or rebuild the native helper before retrying.')
    audit = json.loads(report.read_text('utf-8'))
    report.unlink()
    return audit


def drawable_placeholders(identities, data, asset_path):
    import native_assets as native

    if not isinstance(identities, list) or len(identities) > MAX_FILES or any(
            not isinstance(identity, str) or not re.fullmatch(r'[a-f0-9]{64}', identity) for identity in identities):
        raise ValueError('Choose valid clothing models to check for reserved drawable slots.')
    cache = Path(data) / 'native-cache' / 'drawable-placeholders-v2.json'
    cache.parent.mkdir(parents=True, exist_ok=True)
    with native.cache_lock(cache):
        try:
            checked = json.loads(cache.read_text('utf-8'))
        except (OSError, ValueError):
            checked = {}
        pending = {}
        for identity in dict.fromkeys(identities):
            if identity not in checked:
                try:
                    pending[identity] = asset_path(identity)
                except ValueError:
                    continue
        if pending:
            with tempfile.TemporaryDirectory(prefix='check-drawables-', dir=data) as work:
                stage = Path(work)
                unresolved = list(pending)
                for offset in range(0, len(unresolved), 64):
                    batch = unresolved[offset:offset + 64]
                    for identity, result in zip(batch, audit_models([pending[key] for key in batch], stage), strict=True):
                        if 'error' not in result:
                            checked[identity] = result['placeholder']
            staged = cache.with_suffix('.tmp')
            staged.write_text(json.dumps(checked), encoding='utf-8')
            staged.replace(cache)
    return {identity: checked[identity] for identity in identities if identity in checked}


def complete_models(candidates, stage, cancelled):
    import native_assets as native

    model_names = [target for target, (_, kind, _, _) in candidates.items() if kind == 'ydd']
    texture_slots = {slot for slot, kind, _, _ in candidates.values() if kind == 'ytd'}
    request = stage / 'model-audit.json'
    fallback = {}
    with work_progress.phase(0, 80):
        for start in range(0, len(model_names), 64):
            if cancelled():
                raise ValueError('Import cancelled')
            batch = model_names[start:start + 64]
            work_progress.update('Checking clothing models and texture references', start, len(model_names))
            audit = audit_models([candidates[target][3] for target in batch], stage)
            for target, result in zip(batch, audit, strict=True):
                slot, _, destination, _ = candidates[target]
                if result['placeholder']:
                    del candidates[target]
                    continue
                if slot in texture_slots:
                    continue
                collection, component, _ = slot
                references = {ref.lower() for ref in result['references']
                              if re.fullmatch(re.escape(component) + r'_diff_\d{3,4}_[a-z](?:_[a-z0-9]+)?', ref, re.I)}
                if len(references) == 1:
                    fallback.setdefault(slot, set()).update(references)

    with work_progress.phase(80, 100):
        wanted = {}
        for slot, references in fallback.items():
            if len(references) != 1:
                continue
            collection, component, number = slot
            reference = next(iter(references))
            name = f'{collection}^{component}_diff_{number:03d}_a.ytd'
            supplied = candidates.get(f'{collection}^{reference}.ytd')
            if supplied:
                candidates[name] = (slot, 'ytd', supplied[2].rsplit('/', 1)[0] + '/' + name, supplied[3])
            else:
                wanted[name] = (slot, reference)

        if wanted:
            work_progress.update('Finding matching GTA V textures', 0, 1)
        game = native.find_game_installation() if wanted else None
        if not game:
            return
        import stock_assets
        try:
            files = stock_assets.catalog()['files']
        except (OSError, ValueError) as error:
            logging.warning('GTA texture fallback unavailable: %s', error)
            return
        stock = {(entry['space'].lower(), entry['rawName'].lower()): entry for entry in files}
        matches = {}
        for name, (slot, reference) in wanted.items():
            entry = stock.get((slot[0], reference + '.ytd'))
            if entry:
                matches.setdefault(entry['archive'], []).append((name, slot, reference, entry))
        folder = stage / 'stock-textures'
        folder.mkdir()
        for index, batch in enumerate(matches.values()):
            if cancelled():
                raise ValueError('Import cancelled')
            work_progress.update('Reading matching GTA V textures', index, len(matches))
            request.write_text(json.dumps({'game': str(game), 'files': [
                {**entry, 'name': name, 'expectedTexture': reference}
                for name, _, reference, entry in batch
            ]}), encoding='utf-8')
            try:
                native.bridge('stock-extract', request, folder)
            except (OSError, ValueError) as error:
                logging.warning('GTA texture fallback partially unavailable: %s', error)
            for name, slot, _, _ in batch:
                path = folder / name
                if path.is_file():
                    candidates[name] = (slot, 'ytd', 'gta-stock/' + name, path)


def read_single_player(source, name, sink, cancelled, *, identity=None):
    import native_assets as native
    source = Path(source)
    scope = 'single-player:' + hashlib.sha256((identity or str(source.resolve())).encode()).hexdigest()[:24]
    candidates = {}

    def add(destination, path):
        mapping = garment_name(destination)
        if mapping:
            target, slot, kind = mapping
            candidates[target] = (slot, kind, destination, path)
            if len(candidates) > MAX_FILES:
                raise ValueError('The package exceeds the clothing file limit.')

    def read_rpf(path, context, stage):
        stage.mkdir()
        game = native.find_game_installation()
        request = stage / 'request.json'
        request.write_text(json.dumps({'source': str(path.resolve()), 'context': context, 'game': str(game) if game else None}))
        work_progress.update('Reading GTA archive', 0, 1)
        native.bridge('stock-import-rpf', request, stage)
        for row in json.loads((stage / 'clothing.json').read_text('utf-8')):
            if cancelled():
                raise ValueError('Import cancelled')
            if not re.fullmatch(r'\d{5}', row['file']):
                raise ValueError('Invalid native archive entry')
            add(context + '/' + clean_path(row['path']), stage / row['file'])

    with tempfile.TemporaryDirectory(prefix='single-player-') as directory:
        stage = Path(directory)
        with work_progress.phase(0, 22):
            if name.lower().endswith('.rpf'):
                read_rpf(source, clean_path(name), stage / 'rpf')
            else:
                with zipfile.ZipFile(source) as archive:
                    if len(archive.infolist()) > MAX_ARCHIVE_ENTRIES:
                        raise ValueError(ARCHIVE_COUNT_ERROR)
                    members = {}
                    for member in archive.infolist():
                        if member.is_dir():
                            continue
                        key = clean_path(member.filename).casefold()
                        if key in members:
                            raise ValueError('The OIV contains duplicate paths.')
                        members[key] = member
                    assembly = members.get('assembly.xml')
                    if assembly is None or assembly.file_size > 4 * 1024**2:
                        raise ValueError('The OIV needs a valid assembly.xml.')
                    try:
                        content = ET.fromstring(archive.read(assembly)).find('content')
                    except ET.ParseError as error:
                        raise ValueError('Could not read the OIV assembly.xml.') from error
                    if content is None:
                        raise ValueError('The OIV has no content entries.')
                    total = 0
                    commands = [(content, '')]
                    for parent, folder in commands:
                        for node in parent:
                            if cancelled():
                                raise ValueError('Import cancelled')
                            if node.tag == 'archive' and node.get('path'):
                                commands.append((node, folder + clean_path(node.get('path')) + '/'))
                            elif node.tag == 'add' and node.get('source') and node.text:
                                destination = folder + clean_path(node.text.strip())
                                if not (destination.lower().endswith('.rpf') or garment_name(destination)):
                                    continue
                                member = members.get(('content/' + clean_path(node.get('source'))).casefold())
                                if member is None:
                                    raise ValueError('The OIV is missing the payload for ' + destination)
                                total += member.file_size
                                if member.file_size > MAX_FILE or total > MAX_TOTAL or (member.external_attr >> 16) & 0o170000 == 0o120000:
                                    raise ValueError('The OIV contains an unsupported payload.')
                                with tempfile.NamedTemporaryFile(dir=stage, delete=False) as output, archive.open(member) as stream:
                                    shutil.copyfileobj(stream, output, 1024*1024)
                                    payload = Path(output.name)
                                if destination.lower().endswith('.rpf'):
                                    read_rpf(payload, destination, stage / (payload.name + '-rpf'))
                                    payload.unlink()
                                else:
                                    add(destination, payload)
        with work_progress.phase(22, 88):
            complete_models(candidates, stage, cancelled)
        models = {slot for slot, kind, _, _ in candidates.values() if kind == 'ydd'}
        if not models:
            raise NoFreemodeModels('No GTA freemode clothing models were found. This import requires male or female freemode .ydd clothing.')
        records = []
        selected = [(target, destination, path) for target, (slot, _, destination, path) in candidates.items() if slot in models]
        if sum(path.stat().st_size for _, _, path in selected) > MAX_TOTAL:
            raise ValueError('Extracted clothing exceeds the import size limit.')
        with work_progress.phase(88, 100):
            for index, (target, destination, path) in enumerate(selected, 1):
                if cancelled():
                    raise ValueError('Import cancelled')
                if sink is None:
                    record = path.read_bytes()
                else:
                    record = sink(target, path)
                    record['resourceName'] = scope
                records.append((destination, record))
                work_progress.update('Importing freemode clothing', index, len(selected))
        return records
