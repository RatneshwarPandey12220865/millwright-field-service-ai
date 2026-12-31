"""The equipment manuals, split into the sections that the agent searches and cites."""

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.catalog import TYPES

FOLDER = Path(__file__).parent / "manuals"
_HEADING = re.compile(r"^## (.+?) \{#([\w-]+)\}\s*$", re.M)
_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "is", "it", "at", "on", "for", "with"}
K1, B = 1.4, 0.6


@dataclass(frozen=True)
class Section:
    model: str
    key: str
    title: str
    text: str

    @property
    def id(self) -> str:
        return f"{self.model}#{self.key}"

    @property
    def is_fault(self) -> bool:
        return self.key in TYPES[self.model].faults

    def items(self, heading: str) -> list[str]:
        """The list under a line such as `Signs:` or `Steps:`."""
        block = re.search(rf"^{heading}:\n\n((?:(?:- |\d+\. ).+\n?)+)", self.text, re.M)
        lines = block.group(1).splitlines() if block else []
        return [re.sub(r"^(?:- |\d+\. )", "", line) for line in lines]

    def value(self, name: str) -> str:
        """The rest of a line such as `Time: 4 hours`."""
        line = re.search(rf"^{name}: (.+)$", self.text, re.M)
        return line.group(1).strip() if line else ""


@lru_cache
def sections(model: str) -> tuple[Section, ...]:
    parts = _HEADING.split((FOLDER / f"{model}.md").read_text(encoding="utf-8"))
    # split() gives: text before the first heading, then title, key and body for each section
    triples = zip(parts[1::3], parts[2::3], parts[3::3], strict=True)
    return tuple(Section(model, key, title, body.strip() + "\n") for title, key, body in triples)


def get_section(section_id: str) -> Section | None:
    model, _, key = section_id.partition("#")
    if model not in TYPES:
        return None
    return next((section for section in sections(model) if section.key == key), None)


def words(text: str) -> list[str]:
    """Lower-case words, cut to a rough stem so that `rises` and `rising` meet."""
    found = (word for word in _WORD.findall(text.lower()) if word not in _STOP)
    return [re.sub(r"(ing|ies|es|ed|s)$", "", word) if len(word) > 4 else word for word in found]


def search(query: str, model: str | None = None, limit: int = 4) -> list[tuple[Section, float]]:
    """Rank sections with BM25. The title counts three times."""
    pool = [s for key in TYPES if model in (None, key) for s in sections(key)]
    documents = [Counter(words(f"{s.title} " * 3 + s.text)) for s in pool]
    average = sum(sum(document.values()) for document in documents) / len(documents)
    scores = [0.0] * len(pool)
    for term in set(words(query)):
        containing = sum(1 for document in documents if term in document)
        weight = math.log(1 + (len(pool) - containing + 0.5) / (containing + 0.5))
        for index, document in enumerate(documents):
            length = K1 * (1 - B + B * sum(document.values()) / average)
            scores[index] += weight * document[term] * (K1 + 1) / (document[term] + length)
    ranked = sorted(zip(pool, scores, strict=True), key=lambda item: -item[1])
    return [(section, score) for section, score in ranked[:limit] if score > 0]
