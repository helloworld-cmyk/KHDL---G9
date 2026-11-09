"""Write backend/openapi.json from the application routes and models."""
from __future__ import annotations

import json
from pathlib import Path

from backend.main import create_app

OUTPUT = Path(__file__).resolve().parents[1] / "openapi.json"


def main() -> int:
    spec = create_app().openapi()
    OUTPUT.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(spec['paths'])} paths -> {OUTPUT.relative_to(OUTPUT.parents[1]).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
