"""Illustrative cost and risk assumptions, not observed broker terms."""
import json
from importlib.resources import files


def default_contract():
    """Return a fresh, independently mutable copy of the bundled assumptions."""
    return json.loads(files(__package__).joinpath("risk_contract.json").read_text())
