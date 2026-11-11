import json

from backend.config import ROOT
from backend.main import app

if __name__ == "__main__":
    destination = ROOT / "docs/openapi.json"
    destination.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Generated docs/openapi.json")
