"""Scenario card checks that JSON Schema cannot express.

Every function gets the whole document and must cope with a malformed one: the schema errors are
reported separately, so a check only reports what it can see and skips values of the wrong type.
"""

from __future__ import annotations

import math
import re
from datetime import date

from ...result import Issue
from ..pathogen_card import checks as pathogen

DOCUMENT_COMPONENT = "scenario-description.pdf"
STATES = ("exposed", "infectious", "recovered", "hospitalised", "dead")
LOCATION_CODES = {
    "ags": re.compile(r"^[0-9]{2}([0-9]{1,10})?$"),
    "nuts": re.compile(r"^[A-Z]{2}[0-9A-Z]{0,3}$"),
    "iso3166": re.compile(r"^[A-Z]{2}(-[0-9A-Z]{1,3})?$"),
}
_TOLERANCE = 1e-6
_WITHOUT_CARD = ("name", "ncbi_taxon", "disease_icd11")


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _error(path: str, message: str) -> Issue:
    return Issue("error", path, message)


def check_v1(document: dict) -> list[Issue]:
    return _scenario(document) + _pathogen(document) + _population(document)


def _scenario(document: dict) -> list[Issue]:
    scenario = _dict(document.get("scenario"))
    issues = []
    try:
        start = date.fromisoformat(scenario.get("start_date"))
        cutoff = date.fromisoformat(scenario.get("data_cutoff"))
    except (TypeError, ValueError):
        start = cutoff = None
    if start and cutoff and cutoff > start:
        issues.append(Issue(
            "warning", "scenario/data_cutoff",
            "is after the start_date: the initial state uses data from after t0",
        ))
    location = _dict(scenario.get("location"))
    pattern = LOCATION_CODES.get(location.get("scheme"))
    code = location.get("code")
    if pattern and isinstance(code, str) and not pattern.match(code):
        issues.append(_error("scenario/location/code", f"{code!r} is not a {location['scheme']} code"))
    return issues


def _pathogen(document: dict) -> list[Issue]:
    section = _dict(document.get("pathogen"))
    has_card = isinstance(section.get("card"), dict)
    issues = []
    if has_card:
        for key in _WITHOUT_CARD:
            if section.get(key) is not None:
                issues.append(_error(f"pathogen/{key}", "only without a card; with a card the pathogen is named there"))
    else:
        if not _text(section.get("name")):
            issues.append(_error("pathogen/name", "required without a card"))
        if section.get("subtype") is not None:
            issues.append(_error("pathogen/subtype", "only with a card: it names a subtype of the card"))

    for key, value in _dict(section.get("parameters")).items():
        path = f"pathogen/parameters/{key}"
        value = _dict(value)
        if value.get("type") == "record" and not has_card:
            issues.append(_error(f"{path}/record", "a record needs a pathogen card to look it up in"))
        elif value.get("type") == "manual":
            issues += _manual(path, key, value)
    return issues


def _manual(path: str, parameter: str, value: dict) -> list[Issue]:
    """A value set by hand is checked like a record of a pathogen card."""
    record = {
        "parameter": parameter,
        "unit": value.get("unit"),
        "summary": value.get("summary"),
        "distribution": value.get("distribution"),
        "reproduction_type": value.get("reproduction_type"),
    }
    issues = []
    for check in (pathogen._unit, pathogen._numbers, pathogen._has_value, pathogen._reproduction_type,
                  pathogen._distribution, pathogen._agreement):
        issues += check(path, record)
    return issues


def _per_group(path: str, value, count: int | None, issues: list[Issue]) -> list[float] | None:
    """The fractions of a value given as one number, or as one number per age group; None if it is wrong."""
    if isinstance(value, list):
        if count is None:
            issues.append(_error(path, "a list of fractions needs age_groups; without them give one number"))
            return None
        if len(value) != count:
            issues.append(_error(path, f"{len(value)} fractions for {count} age groups"))
            return None
        fractions = [_number(v) for v in value]
    else:
        if count is not None:
            issues.append(_error(path, "with age_groups give one fraction per age group"))
            return None
        fractions = [_number(value)]
    return None if None in fractions else fractions


PROTECTION_KINDS = ("infection", "severe_disease")
_PROTECTION_DIFFERENCE = 0.01


def _levels(population: dict, count: int | None, issues: list[Issue]) -> list[tuple[list[float], dict]] | None:
    """The coverage and the effectiveness per kind of each vaccination level, per age group; None if any is wrong."""
    status = _dict(population.get("vaccination")).get("status")
    if not isinstance(status, list) or not status:
        return None
    levels = []
    names = set()
    for index, level in enumerate(status):
        level = _dict(level)
        path = f"population/vaccination/status/{index}"
        name = level.get("name")
        if isinstance(name, str) and name in names:
            issues.append(_error(f"{path}/name", f"{name!r} is used twice"))
        names.add(name)
        coverage = _per_group(f"{path}/coverage", level.get("coverage"), count, issues)
        effectiveness = {}
        for kind, value in _dict(level.get("effectiveness")).items():
            # one number is the effectiveness of every age group
            single = count is not None and _number(value) is not None
            effectiveness[kind] = [_number(value)] * count if single else _per_group(
                f"{path}/effectiveness/{kind}", value, count, issues)
        if coverage is None or None in effectiveness.values():
            levels = None
        elif levels is not None:
            levels.append((coverage, effectiveness))
    return levels


def derived_protection(population: dict) -> dict[str, list[float]]:
    """The protection derived from population.vaccination: per kind, one value per age group (one without them).

    The sum of coverage × effectiveness over the levels. A kind is derived only if every level gives it. Empty if
    there is no vaccination block or it is wrong; the checks report what is wrong.
    """
    groups = population.get("age_groups")
    count = len(groups) if isinstance(groups, list) and groups else None
    levels = _levels(population, count, [])
    if not levels:
        return {}
    derived = {}
    for kind in PROTECTION_KINDS:
        if all(kind in effectiveness for _, effectiveness in levels):
            derived[kind] = [sum(cov[i] * eff[kind][i] for cov, eff in levels) for i in range(len(levels[0][0]))]
    return derived


def _vaccination(population: dict, count: int | None) -> list[Issue]:
    if "vaccination" not in population:
        return []
    issues: list[Issue] = []
    levels = _levels(population, count, issues)
    if not levels:
        return issues
    groups = population.get("age_groups")
    for index, total in enumerate(sum(coverage) for coverage in zip(*(cov for cov, _ in levels))):
        if total > 1 + _TOLERANCE:
            where = f"age group {index} ({groups[index]}+)" if count is not None else "the population"
            issues.append(_error("population/vaccination/status", f"the coverage of {where} sums to {total:g}, more than 1"))
    if issues:
        return issues
    for kind, derived in derived_protection(population).items():
        given = _per_group(f"population/protection/{kind}", _dict(population.get("protection")).get(kind), count, [])
        if given is None:
            continue
        far = [i for i, (a, b) in enumerate(zip(given, derived)) if abs(a - b) > _PROTECTION_DIFFERENCE]
        if far:
            issues.append(Issue(
                "warning", f"population/protection/{kind}",
                f"differs from the {kind} derived from population.vaccination "
                f"({', '.join(f'{derived[i]:.3f}' for i in far)} for group {', '.join(map(str, far))}; "
                f"given {', '.join(f'{given[i]:.3f}' for i in far)})",
            ))
    return issues


def _population(document: dict) -> list[Issue]:
    population = _dict(document.get("population"))
    groups = population.get("age_groups")
    shares = population.get("age_shares")
    issues = []

    bounds = [_number(v) for v in _list(groups)]
    if isinstance(groups, list) and groups and None not in bounds:
        if bounds[0] != 0:
            issues.append(_error("population/age_groups/0", "the first age group starts at 0"))
        if any(b <= a for a, b in zip(bounds, bounds[1:])):
            issues.append(_error("population/age_groups", "the lower bounds must increase"))

    has_groups = isinstance(groups, list) and bool(groups)
    has_shares = isinstance(shares, list) and bool(shares)
    if has_groups != has_shares:
        missing = "age_shares" if has_groups else "age_groups"
        issues.append(_error(f"population/{missing}", "age_groups and age_shares go together"))
    elif has_groups and len(groups) != len(shares):
        issues.append(_error("population/age_shares", f"{len(shares)} shares for {len(groups)} age groups"))
    elif has_shares:
        values = [_number(v) for v in shares]
        if None not in values and abs(sum(values) - 1) > _TOLERANCE:
            issues.append(_error("population/age_shares", f"sum to {sum(values):g}, not 1"))

    count = len(groups) if has_groups else None
    columns: list[list[float]] = []
    positive = False
    for state, value in _dict(population.get("initial")).items():
        fractions = _per_group(f"population/initial/{state}", value, count, issues)
        if fractions is None:
            continue
        positive = positive or any(f > 0 for f in fractions)
        columns.append(fractions)
    for kind, value in _dict(population.get("protection")).items():
        _per_group(f"population/protection/{kind}", value, count, issues)
    issues += _vaccination(population, count)

    for index, total in enumerate(sum(column) for column in zip(*columns)):
        if total > 1 + _TOLERANCE:
            where = f"age group {index} ({groups[index]}+)" if count is not None else "the population"
            issues.append(_error("population/initial", f"the fractions of {where} sum to {total:g}, more than 1"))
    if isinstance(population.get("initial"), dict) and columns and not positive:
        issues.append(_error("population/initial", "no one is in a state other than susceptible: nothing would happen"))
    return issues


def check_pathogen_card(scenario: dict, card: dict) -> list[Issue]:
    """Check a scenario against the pathogen card it pins (the document of components/pathogen-card.json).

    The caller has already found the card at the pinned commit and checked its sha256.
    """
    section = _dict(scenario.get("pathogen"))
    records = {r["id"]: r for r in _list(card.get("records")) if isinstance(r, dict) and isinstance(r.get("id"), str)}
    subtypes = {s.get("id") for s in _list(card.get("subtypes")) if isinstance(s, dict)}
    subtype = section.get("subtype")
    issues = []
    if isinstance(subtype, str) and subtype not in subtypes:
        issues.append(_error("pathogen/subtype", f"{subtype!r} is not a subtype of the card"))
    for key, value in _dict(section.get("parameters")).items():
        value = _dict(value)
        if value.get("type") != "record" or not isinstance(value.get("record"), str):
            continue
        path = f"pathogen/parameters/{key}/record"
        record = records.get(value["record"])
        if record is None:
            issues.append(_error(path, f"{value['record']!r} is not a record of the card"))
            continue
        if record.get("parameter") != key:
            issues.append(_error(path, f"{value['record']} is about {record.get('parameter')}, not {key}"))
        if isinstance(subtype, str) and record.get("subtype") not in (None, subtype):
            issues.append(_error(path, f"{value['record']} is about subtype {record.get('subtype')}, not {subtype}"))
        if _text(record.get("excluded_reason")):
            issues.append(Issue("warning", path, f"{value['record']} is excluded from the card: {record['excluded_reason']}"))
        elif _text(record.get("superseded_by")):
            issues.append(Issue("warning", path, f"{value['record']} is superseded by {record['superseded_by']}"))
    if _dict(scenario.get("card")).get("status") == "published" and _dict(card.get("card")).get("status") != "published":
        issues.append(Issue("warning", "pathogen/card", "a published scenario pins a pathogen card that is still a draft"))
    return issues


def check_document(scenario: dict, fdo: dict) -> list[Issue]:
    """Check that the PDF a scenario card names and the metadata record of the card agree.

    The card names the PDF in ``scenario.document``; the record lists it as a component
    ``components/scenario-description.pdf`` with the media type ``application/pdf``. Only that the two
    agree is checked: the content of the PDF is not looked at and not compared with the card.
    """
    named = isinstance(_dict(_dict(scenario.get("scenario")).get("document")).get("component"), str)
    components = [c for c in _list(_dict(fdo.get("kernel")).get("fdo:hasComponent")) if isinstance(c, dict)]
    listed = [c for c in components if c.get("componentId") == DOCUMENT_COMPONENT]
    issues = []
    if named and not listed:
        issues.append(Issue("error", "scenario/document", f"the card names {DOCUMENT_COMPONENT}, but the metadata record has no such component"))
    if listed and not named:
        issues.append(Issue("error", "scenario/document", f"the metadata record has the component {DOCUMENT_COMPONENT}, but the card does not name it"))
    for component in listed:
        if component.get("@id") != f"components/{DOCUMENT_COMPONENT}":
            issues.append(Issue("error", "kernel/fdo:hasComponent", f"the @id of {DOCUMENT_COMPONENT} is components/{DOCUMENT_COMPONENT}"))
        if component.get("mediaType") != "application/pdf":
            issues.append(Issue("error", "kernel/fdo:hasComponent", f"the media type of {DOCUMENT_COMPONENT} is application/pdf"))
    return issues
