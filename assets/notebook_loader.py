import json
from pathlib import Path
from types import SimpleNamespace
from .config import CITIES


def load_city(key, root=None):
    root = Path(root or Path(__file__).resolve().parents[1]).resolve()
    city = CITIES[key]
    path = city.folder(root) / f'{key}.ipynb'
    notebook = json.loads(path.read_text(encoding='utf-8'))
    namespace = {'__name__': 'city_definitions', '__file__': str(path)}
    for cell in notebook['cells']:
        if cell['cell_type'] == 'code' and 'definitions' in cell.get('metadata', {}).get('tags', []):
            source = cell['source'] if isinstance(cell['source'], str) else ''.join(cell['source'])
            exec(compile(source, str(path), 'exec'), namespace)
    if key == 'zurich':
        from .source_time import interpolate_short_gaps, annual_from_daily
        namespace.update(interpolate_short_gaps=interpolate_short_gaps, annual_from_daily=annual_from_daily)
    namespace.update(ROOT=root, CITY=city, FOLDER=city.folder(root))
    return SimpleNamespace(**namespace)
