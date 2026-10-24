import argparse
import gzip
import hashlib
import json
import shutil
import tarfile
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8*1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def unpack(root, city_outputs=False):
    root = Path(root).resolve()
    manifest = json.loads((root / 'docs/handoff_20261023/package_manifest.json').read_text(encoding='utf-8'))
    item = manifest['combined']
    source, target = root / item['path'], root / item['restored_path']
    if digest(source) != item['sha256']:
        raise ValueError('Compressed data checksum mismatch')
    if target.exists() and digest(target) != item['restored_sha256']:
        raise ValueError('Refusing to overwrite a locally modified combined output')
    if not target.exists():
        temp = target.with_name(target.name + '.part')
        with gzip.open(source, 'rb') as incoming, temp.open('wb') as outgoing:
            shutil.copyfileobj(incoming, outgoing)
        if digest(temp) != item['restored_sha256']:
            raise ValueError('Restored GeoJSON checksum mismatch')
        temp.replace(target)
    if city_outputs:
        item = manifest['cities']
        source = root / item['path']
        if digest(source) != item['sha256']:
            raise ValueError('City archive checksum mismatch')
        expected = {x['path']:x for x in item['members']}
        with tarfile.open(source, 'r:gz') as archive:
            members = archive.getmembers()
            if {x.name for x in members} != set(expected) or len(members) != len(expected):
                raise ValueError('Archive members disagree with manifest')
            for member in members:
                path = (root / member.name).resolve()
                if not member.isfile() or not path.is_relative_to(root):
                    raise ValueError('Unsafe archive member')
                if path.exists() and digest(path) != expected[member.name]['sha256']:
                    raise ValueError('Refusing to overwrite local work: ' + member.name)
            for member in members:
                path = root / member.name
                if path.exists():
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_name(path.name + '.part')
                with archive.extractfile(member) as incoming, temp.open('wb') as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
                if digest(temp) != expected[member.name]['sha256']:
                    raise ValueError('Restored member checksum mismatch')
                temp.replace(path)
    return target


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--city-outputs', action='store_true')
    args=parser.parse_args()
    print(unpack(Path(__file__).resolve().parents[1],args.city_outputs))


if __name__ == '__main__':
    main()
