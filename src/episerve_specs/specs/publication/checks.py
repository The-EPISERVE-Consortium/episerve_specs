"""Publication checks that JSON Schema cannot express.

Every function gets the whole document and must cope with a malformed one: the schema errors are
reported separately, so a check only reports what it can see and skips values of the wrong type.
"""

from __future__ import annotations

import difflib
import json
import re
from datetime import date
from functools import lru_cache
from importlib import resources

from ...result import Issue


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value) -> list:
    return value if isinstance(value, list) else []


@lru_cache(maxsize=None)
def keyword_vocabulary() -> dict[str, dict]:
    """The controlled keywords, ``{id: term}``; a term has ``label`` (en, de), ``synonyms`` and maybe ``broader``."""
    text = resources.files(__package__).joinpath("keywords.json").read_text(encoding="utf-8")
    return {term["id"]: term for term in json.loads(text)["terms"]}


def doi_id(doi: str) -> str:
    """The ``publication.id`` of a publication with this DOI: lower case, every run of other characters one hyphen.

    ``10.1016/S0140-6736(20)30183-5`` gives ``10-1016-s0140-6736-20-30183-5``. The id fixes the QID, so a DOI
    can be in the catalog only once.

    Raises:
        ValueError: ``doi`` leaves nothing after the conversion.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", str(doi).strip().lower()).strip("-")
    if not slug:
        raise ValueError("a DOI needs letters or digits")
    return slug


def check_v1(document: dict) -> list[Issue]:
    return _publication(document) + _keywords(document)


def _publication(document: dict) -> list[Issue]:
    publication = _dict(document.get("publication"))
    issues = []
    year = publication.get("year")
    if isinstance(year, int) and not isinstance(year, bool) and year > date.today().year + 1:
        issues.append(Issue("error", "publication/year", f"{year} is in the future"))
    doi, ident = publication.get("doi"), publication.get("id")
    if isinstance(doi, str) and isinstance(ident, str):
        try:
            expected = doi_id(doi)
        except ValueError:
            return issues
        if ident != expected:
            issues.append(Issue("error", "publication/id", f"with the DOI {doi!r} the id is {expected!r}, not {ident!r}"))
    return issues


def _keywords(document: dict) -> list[Issue]:
    vocabulary = keyword_vocabulary()
    issues, seen = [], set()
    for index, keyword in enumerate(_list(document.get("keywords"))):
        if not isinstance(keyword, str):
            continue
        if keyword in seen:
            issues.append(Issue("error", f"keywords/{index}", f"{keyword!r} is listed twice"))
        seen.add(keyword)
        if keyword not in vocabulary:
            synonyms = {s.lower(): t for t, term in vocabulary.items() for s in term.get("synonyms", [])}
            close = difflib.get_close_matches(keyword.lower(), list(vocabulary) + list(synonyms), n=3)
            close = list(dict.fromkeys(synonyms.get(c, c) for c in close))
            hint = f"; did you mean {', '.join(repr(c) for c in close)}?" if close else ""
            issues.append(Issue("error", f"keywords/{index}", f"{keyword!r} is not in the keyword vocabulary{hint}"))
    return issues
