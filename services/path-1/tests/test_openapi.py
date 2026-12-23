from pathlib import Path

import yaml

from scripts.export_contract import export


def test_published_contract_matches_app():
    spec = Path(__file__).resolve().parents[1] / "contracts/path-1.openapi.yaml"
    contract = yaml.safe_load(spec.read_text(encoding="utf-8"))
    assert contract == export()
    assert len(contract["paths"]) == 8
    assert contract["components"]["securitySchemes"]["serviceToken"]["scheme"] == "bearer"
    for path, methods in contract["paths"].items():
        for operation in methods.values():
            assert bool(operation.get("security")) == (path != "/health")
