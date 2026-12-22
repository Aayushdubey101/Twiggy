"""Create Typesense collections for Twiggy V1 from schema JSON files."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_SRC = PROJECT_ROOT / "backend" / "src"
sys.path.insert(0, str(BACKEND_SRC))

from twiggy.integrations.typesense import get_typesense_client  # noqa: E402

SCHEMA_DIR = PROJECT_ROOT / "infrastructure" / "typesense" / "collections"


def ensure_collection(client: Any, schema_path: Path) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    name = schema["name"]
    existing = {col["name"] for col in client.collections.retrieve()}
    if name in existing:
        print(f"Collection already exists: {name}")
        return
    client.collections.create(schema)
    print(f"Created collection: {name}")


def main() -> None:
    client = get_typesense_client()
    for name in ("restaurants.json", "menu_items.json"):
        ensure_collection(client, SCHEMA_DIR / name)


if __name__ == "__main__":
    main()
