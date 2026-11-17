"""Offline reconstruction of treated GeoJSON. Never imports the HTTP client."""
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from .common import canonical, fingerprint, now, safe_path, write_json


def acknowledge_parse(manifest, raw, output, state_dir=None):
    """Local receipt only; a portable archive remains parsable without any state DB."""
    candidates = ([Path(state_dir).resolve() / 'checkpoint.sqlite'] if state_dir else
                  [raw.parent / '.crawl-state' / 'checkpoint.sqlite',
                   output.parent / 'raw' / '.crawl-state' / 'checkpoint.sqlite'])
    for path in dict.fromkeys(candidates):
        if not path.is_file():
            continue
        db = sqlite3.connect(path, timeout=30)
        try:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sources'").fetchone():
                continue
            if 'parsed_at' not in {r[1] for r in db.execute('PRAGMA table_info(sources)')}:
                db.execute('ALTER TABLE sources ADD COLUMN parsed_at TEXT')
            for source in manifest['sources']:
                db.execute('UPDATE sources SET parsed_at=? WHERE origin=? AND id=? AND revision=?',
                           (now(),manifest['base_url'],source['id'],source['revision']))
            db.commit()
        finally:
            db.close()


def publish_files(ready, output):
    """Stage writes first; restore old files on a publication exception.

    This is exception recovery, not a multi-file transaction against power loss.
    """
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.parse-',dir=output.parent) as temporary:
        staging=Path(temporary)
        prepared=[]
        for index,(target,collection,source) in enumerate(ready):
            staged=staging/f'{index}.geojson'
            write_json(staged,collection)
            backup=None
            if target.exists():
                backup=staging/f'{index}.previous'
                shutil.copy2(target,backup)
            prepared.append((staged,target,backup))
        published=[]
        try:
            for staged,target,backup in prepared:
                target.parent.mkdir(parents=True,exist_ok=True)
                staged.replace(target)
                published.append((target,backup))
        except OSError:
            for target,backup in reversed(published):
                if backup is not None:
                    backup.replace(target)
                else:
                    target.unlink(missing_ok=True)
            raise


def parse_raw(input_dir, output_dir, state_dir=None):
    raw, output = Path(input_dir).resolve(), Path(output_dir).resolve()
    if output == Path(__file__).resolve().parents[1] / 'datasets':
        raise ValueError('Do not overwrite repository datasets; use <stage>/datasets')
    if raw == output or output.is_relative_to(raw):
        raise ValueError('Output must be outside the archived raw input')
    manifest = json.loads((raw / 'sources.json').read_text(encoding='utf-8'))
    if manifest.get('format_version') != 2:
        raise ValueError('Unsupported raw archive format')
    report = dict(started_at=now(), input=str(raw), output=str(output), files=[], failures=[], rows=0)
    # Validate every source before replacing any output file. A corrupt archive publishes nothing.
    ready = []
    for source in manifest['sources']:
        try:
            if not source.get('complete'):
                raise ValueError('Fetch did not complete this source')
            folder = safe_path(raw, source['raw_dir'])
            saved = json.loads((folder / 'source.json').read_text(encoding='utf-8'))
            if canonical(saved) != canonical(source):
                raise ValueError('Source metadata mismatch')
            features = [json.loads((folder / 'payloads' / f'{index}.json').read_text(encoding='utf-8'))
                        for index in range(source['records'])]
            collection = dict(source['header'], features=features)
            if fingerprint(collection) != source['revision']:
                raise ValueError('Raw payload checksum mismatch')
            relative = source['path']
            parts = Path(relative).parts
            if len(parts) != 4 or parts[2] != 'treated' or not relative.endswith('.geojson'):
                raise ValueError('Unexpected treated output path')
            target = safe_path(output, relative)
            ready.append((target, collection, source))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report['failures'].append(dict(path=source.get('path'), error=str(exc)))
    if not report['failures']:
        try:
            publish_files(ready,output)
            for target, collection, source in ready:
                report['files'].append(dict(path=str(target), records=source['records'], revision=source['revision']))
                report['rows'] += source['records']
        except OSError as exc:
            report['failures'].append(dict(path=str(output),error=f'Publication failed (rollback attempted); check storage and retry parse: {exc}'))
    report.update(finished_at=now(), passed=not report['failures'], no_new_data=not manifest['sources'])
    # Report beside datasets, never modify the immutable raw archive.
    report_dir = output.parent / 'parse_reports'
    name = raw.name + '-' + fingerprint(str(raw))[:10] + '.json'
    write_json(report_dir / name, report)
    if report['passed']:
        acknowledge_parse(manifest,raw,output,state_dir)
    return report
