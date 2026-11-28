import json
from importlib.resources import files


def example(name: str) -> dict:
    path = files("avelius_contracts").joinpath("fixtures", "v1", f"{name}.json")
    return json.loads(path.read_text(encoding="utf-8"))
