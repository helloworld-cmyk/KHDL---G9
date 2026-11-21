"""Rebuild treated GeoJSON from a raw crawl archive."""
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from .common import canonical, fingerprint, now, safe_path, write_json


def mark_acknowledged(path, manifest, sources):
    db = sqlite3.connect(path, timeout=30)
    try:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sources'").fetchone():
            return []
        if 'parsed_at' not in {r[1] for r in db.execute('PRAGMA table_info(sources)')}:
            db.execute('ALTER TABLE sources ADD COLUMN parsed_at TEXT')
        origin = manifest.get('origin') or manifest['base_url']
        done = []
        for source in sources:
            cursor = db.execute('UPDATE sources SET parsed_at=? WHERE origin=? AND id=? AND revision=?',
                                (now(), origin, source['id'], source['revision']))
            if cursor.rowcount:
                done.append(source['id'])
        db.commit()
        return done
    finally:
        db.close()


def acknowledge_parse(manifest, raw, output, state_dir=None):
    candidates = ([Path(state_dir).resolve() / 'checkpoint.sqlite'] if state_dir else
                  [raw.parent / '.crawl-state' / 'checkpoint.sqlite',
                   output.parent / 'raw' / '.crawl-state' / 'checkpoint.sqlite'])
    for path in dict.fromkeys(candidates):
        if path.is_file():
            mark_acknowledged(path, manifest, manifest['sources'])


def acknowledge(input_dir, state_dir, source_id=None):
    raw = Path(input_dir).resolve()
    manifest = json.loads((raw / 'sources.json').read_text(encoding='utf-8'))
    if manifest.get('format_version') != 2:
        raise ValueError('Unsupported raw archive format')
    checkpoint = Path(state_dir).resolve() / 'checkpoint.sqlite'
    if not checkpoint.is_file():
        raise ValueError(f'No crawler state at {checkpoint}')
    sources = manifest['sources']
    if source_id is not None:
        sources = [s for s in sources if s['id'] == source_id]
    report = dict(started_at=now(), input=str(raw), state_dir=str(checkpoint.parent),
                  source=source_id, acknowledged=[], failures=[])
    if source_id is not None and not sources:
        report['failures'].append(dict(source=source_id, error='Source not in this raw run'))
    else:
        report['acknowledged'] = mark_acknowledged(checkpoint, manifest, sources)
        for source in sources:
            if source['id'] not in report['acknowledged']:
                report['failures'].append(dict(source=source['id'], error='Not completed in crawler state'))
    report.update(finished_at=now(), passed=not report['failures'])
    return report


def publish_files(ready, output):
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


def parse_raw(input_dir, output_dir, state_dir=None, ack=True):
    raw, output = Path(input_dir).resolve(), Path(output_dir).resolve()
    if output == Path(__file__).resolve().parents[1] / 'datasets':
        raise ValueError('Do not overwrite repository datasets; use <stage>/datasets')
    if raw == output or output.is_relative_to(raw):
        raise ValueError('Output must be outside the archived raw input')
    manifest = json.loads((raw / 'sources.json').read_text(encoding='utf-8'))
    if manifest.get('format_version') != 2:
        raise ValueError('Unsupported raw archive format')
    report = dict(started_at=now(), input=str(raw), output=str(output), files=[], failures=[], rows=0)
    # validate all sources before writing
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
    report_dir = output.parent / 'parse_reports'
    name = raw.name + '-' + fingerprint(str(raw))[:10] + '.json'
    write_json(report_dir / name, report)
    if report['passed'] and ack:
        acknowledge_parse(manifest,raw,output,state_dir)
    return report
