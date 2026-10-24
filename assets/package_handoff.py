import gzip
import json
import shutil
import tarfile
from pathlib import Path
from .config import CITIES
from .network import sha256, write_json


def gzip_file(source, destination):
    temp = destination.with_name(destination.name + '.part')
    with source.open('rb') as incoming, temp.open('wb') as outgoing:
        with gzip.GzipFile(fileobj=outgoing, mode='wb', filename='', mtime=0, compresslevel=6) as compressed:
            shutil.copyfileobj(incoming, compressed)
    temp.replace(destination)


def main():
    root = Path(__file__).resolve().parents[1]
    docs = root / 'docs/handoff_20261023'
    manifest = json.loads((docs / 'merge_manifest.json').read_text(encoding='utf-8'))
    source = root / manifest['output']
    if sha256(source) != manifest['output_sha256']:
        raise ValueError('Combined output changed after validation')
    dest = source.with_suffix('.geojson.gz')
    gzip_file(source, dest)
    files = []
    for city in CITIES.values():
        folder = city.folder(root)
        files.extend((folder / 'treated').glob('*.geojson'))
        files.extend((folder / 'treated').glob('annual.csv*'))
        files.extend(folder / 'reports' / name for name in ['quality_report.json','rejected_records.csv','year_coverage.csv'])
    files = sorted(p for p in files if p.is_file())
    archive = source.parent / 'prepared_18_cities.tar.gz'
    temp = archive.with_name(archive.name + '.part')
    members = []
    with temp.open('wb') as output:
        with gzip.GzipFile(fileobj=output, mode='wb', filename='', mtime=0, compresslevel=6) as compressed:
            with tarfile.open(fileobj=compressed, mode='w|') as tar:
                for path in files:
                    relative = path.relative_to(root).as_posix()
                    info = tar.gettarinfo(str(path), arcname=relative)
                    info.mtime = 0
                    info.uid = info.gid = 0
                    info.uname = info.gname = ''
                    with path.open('rb') as data:
                        tar.addfile(info, data)
                    members.append(dict(path=relative, sha256=sha256(path), bytes=path.stat().st_size))
    temp.replace(archive)
    for path in [dest, archive]:
        if path.stat().st_size >= 95 * 1024 * 1024:
            raise ValueError(f'Package too large for regular Git: {path.name}; split or configure LFS')
    package = dict(format='gzip_GeoJSON_and_tar_gzip_city_outputs; no_raw_or_cache',
        combined=dict(path=dest.relative_to(root).as_posix(), sha256=sha256(dest), bytes=dest.stat().st_size,
                      restored_path=manifest['output'], restored_sha256=manifest['output_sha256']),
        cities=dict(path=archive.relative_to(root).as_posix(),sha256=sha256(archive),bytes=archive.stat().st_size,
                    members=members))
    write_json(docs / 'package_manifest.json', package)
    print(json.dumps({key: {k:v for k,v in value.items() if k != 'members'} for key,value in package.items() if isinstance(value,dict)}))


if __name__ == '__main__':
    main()
