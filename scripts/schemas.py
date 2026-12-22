"""Writes docs/schemas/*.json from the code, so other tools can create projects for the studio."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from animora.schemas import Character, Project                                   # noqa: E402

for name, model in (("project", Project), ("character", Character)):
    (ROOT / "docs" / "schemas" / f"{name}.schema.json").write_text(json.dumps(model.model_json_schema(), indent=1) + "\n", encoding="utf-8")
