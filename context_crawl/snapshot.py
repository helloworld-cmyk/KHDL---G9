import json
import os
import re
import shutil
from datetime import date
from pathlib import Path

from traffic_crawl.common import digest, write_json

DATE_DIR = re.compile(r'^\d{4}-\d{2}-\d{2}$')
MANIFEST = 'MANIFEST.json'


def latest(base):
    base = Path(base)
    if not base.is_dir():
        return None
    dated = sorted(p for p in base.iterdir() if p.is_dir() and DATE_DIR.match(p.name))
    return dated[-1] if dated else None


def file_hashes(directory):
    directory = Path(directory)
    return {p.relative_to(directory).as_posix(): digest(p)
            for p in sorted(directory.rglob('*')) if p.is_file() and not p.name.startswith('.')}


def read_manifest(external):
    path = Path(external) / MANIFEST
    if not path.exists():
        return {'sources': []}
    manifest = json.loads(path.read_text(encoding='utf-8'))
    manifest.setdefault('sources', [])
    return manifest


def update_manifest(external, entry):
    manifest = read_manifest(external)
    manifest['sources'] = [s for s in manifest['sources'] if s.get('id') != entry['id']] + [entry]
    write_json(Path(external) / MANIFEST, manifest)


def manifest_entry(external, source, snapshot, meta, checked_on):
    external = Path(external)
    files = [{'path': (snapshot / rel).relative_to(external).as_posix(),
              'bytes': (snapshot / rel).stat().st_size, 'sha256': sha}
             for rel, sha in file_hashes(snapshot).items()]
    entry = {
        'id': source.ID,
        'dataset': source.PATH.split('/')[0],
        'name': source.NAME,
        'version': meta.get('version', source.VERSION),
        'license': source.LICENSE,
        'source_url': meta.get('source_url', source.SOURCE_URL),
        'snapshot': snapshot.relative_to(external).as_posix(),
        'downloaded_on': snapshot.name,
        'checked_on': checked_on,
        'files': files,
    }
    return entry


def fetch_source(external, source, cities, today=None):
    """Download one source into <external>/<PATH>/<today>/; keep the previous snapshot when unchanged or failed."""
    external = Path(external)
    today = today or date.today().isoformat()
    base = external / source.PATH
    previous = latest(base)
    staging = base / f'.staging-{today}-{os.getpid()}'
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    report = {'id': source.ID, 'path': source.PATH}
    try:
        meta = source.fetch(staging, cities) or {}
        new = file_hashes(staging)
        if not new:
            raise ValueError('fetch wrote no files')
    except Exception as exc:  # any source failure keeps the last good snapshot
        shutil.rmtree(staging, ignore_errors=True)
        report.update(status='failed', error=f'{type(exc).__name__}: {exc}',
                      snapshot=previous.name if previous else None)
        return report
    if previous is not None and file_hashes(previous) == new:
        shutil.rmtree(staging)
        snapshot, status = previous, 'unchanged'
    else:
        snapshot = base / today
        if snapshot.exists():
            shutil.rmtree(snapshot)
        staging.rename(snapshot)
        status = 'new'
    entry = manifest_entry(external, source, snapshot, meta, today)
    update_manifest(external, entry)
    report.update(status=status, snapshot=snapshot.name, files=len(entry['files']))
    return report
