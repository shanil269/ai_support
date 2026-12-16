"""Write the API schema to contracts/openapi.json (sorted, stable output).

Run from apps/api: uv run python scripts/export_openapi.py
The web types are generated from that file with `npm run gen:api` in apps/web.
"""

import json
import os
import sys
from pathlib import Path

os.environ["APP_ENV"] = "development"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402

OUT = Path(__file__).resolve().parents[3] / "contracts" / "openapi.json"


def main() -> None:
    schema = app.openapi()
    OUT.write_text(json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    print(f"wrote {OUT.relative_to(OUT.parents[1])}")


if __name__ == "__main__":
    main()
