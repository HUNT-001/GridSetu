"""docs/FIGURES_FOR_DECK.md is exactly what the generator writes from the committed numbers.json."""
import json
from pathlib import Path

from gridsetu.deckfigures import DOC, KEYS, render
from gridsetu.numbers import DOC_FIGURES

ROOT = Path(__file__).resolve().parents[1]


def test_deck_figures_doc_is_generated_from_the_registry():
    figures = json.loads((ROOT / "outputs" / "numbers.json").read_text(encoding="utf-8"))["figures"]
    assert all(k in figures for k in KEYS)
    assert len(KEYS) == len(set(KEYS))
    assert DOC.read_text(encoding="utf-8") == render(figures), \
        "docs/FIGURES_FOR_DECK.md is stale: run python -m gridsetu deck-figures"


def test_deck_figures_doc_is_checked_by_ci():
    assert DOC_FIGURES["docs/FIGURES_FOR_DECK.md"] == list(KEYS)
