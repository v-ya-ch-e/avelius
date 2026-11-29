import json
from importlib.resources import files


def example(name: str) -> dict:
    path = files("avelius_contracts").joinpath("fixtures", "v1", f"{name}.json")
    return json.loads(path.read_text(encoding="utf-8"))


def example_v2(name: str):
    """Read a fresh fictional v2 request, response or educator source."""
    resource = files("avelius_contracts").joinpath("fixtures", "v2", "path.json")
    return json.loads(resource.read_text(encoding="utf-8"))[name]


def account_example(name: str):
    """Read a fresh fictional account or enrollment contract example."""
    resource = files("avelius_contracts").joinpath("fixtures", "v2", "accounts.json")
    return json.loads(resource.read_text(encoding="utf-8"))[name]
