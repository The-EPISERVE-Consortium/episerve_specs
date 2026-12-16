"""FDO checks that JSON Schema cannot express.

Every function gets the whole document and must cope with a malformed one: the schema errors are
reported separately, so a check only reports what it can see and skips values of the wrong type.
"""

from __future__ import annotations

import hashlib
import re

from ...result import Issue
from ..publication.checks import check_v1 as _check_publication
from ..publication.checks import doi_id
from ..publication.layout import record_of as _publication_record

_DOI = re.compile(r"10\.[0-9]{4,9}/\S+")


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value) -> list:
    return value if isinstance(value, list) else []


def pathogen_card_qid(name: str) -> str:
    """The QID of the pathogen card with this ``profile.name``: the name's SHA-256 modulo 10^13.

    The formula of the model QIDs (from the image) and dataset QIDs (from the file name). The same
    name always gives the same QID, so a card's name must not change.

    Raises:
        ValueError: ``name`` is not a non-blank string that can be encoded as UTF-8.
    """
    return _qid_of(name, "a pathogen card")


def scenario_card_qid(name: str) -> str:
    """The QID of the scenario card with this ``profile.name`` (``scenario-card-<scenario.id>``).

    The same formula as ``pathogen_card_qid``; a scenario's id, and so its name, must not change.

    Raises:
        ValueError: ``name`` is not a non-blank string that can be encoded as UTF-8.
    """
    return _qid_of(name, "a scenario card")


def publication_qid(name: str) -> str:
    """The QID of the publication with this ``profile.name`` (``publication-<publication.id>``).

    The same formula as ``pathogen_card_qid``; a publication's id, and so its name, must not change.

    Raises:
        ValueError: ``name`` is not a non-blank string that can be encoded as UTF-8.
    """
    return _qid_of(name, "a publication")


def _qid_of(name: str, what: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"{what} needs a non-blank name")
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return f"Q{int(digest, 16) % 10**13:013d}"


def detect(document) -> str | None:
    """Version 1 for a DigitalObject with the Dataset kernel type, or SoftwareApplication (a model)."""
    if (
        isinstance(document, dict)
        and document.get("@type") == "DigitalObject"
        and _dict(document.get("kernel")).get("digitalObjectType")
        in ("https://schema.org/Dataset", "https://schema.org/SoftwareApplication")
    ):
        return "1"
    return None


def kind_of(fdo: dict) -> str:
    """``run``, ``benchmark``, ``card``, ``scenario``, ``publication``, ``model``, ``raw`` or ``processed``: what the object is, from what it carries."""
    if "prov:wasGeneratedBy" in fdo or _dict(fdo.get("provenance")).get("@type") == "prov:Activity":
        return "run"
    profile = _dict(fdo.get("profile"))
    if profile.get("@type") == "SoftwareApplication":
        return "model"
    if profile.get("additionalType") == "benchmarks" or "episerveBenchmark" in profile:
        return "benchmark"
    if profile.get("additionalType") == "pathogen-card":
        return "card"
    if profile.get("additionalType") == "scenario-card":
        return "scenario"
    if profile.get("additionalType") == "publication":
        return "publication"
    return "raw" if str(fdo.get("@id", "")).endswith("-raw") else "processed"


def check_v1(fdo: dict) -> list[Issue]:
    issues: list[Issue] = []
    kind = kind_of(fdo)
    for check in (_identity, _components, _profile, _activity_reference):
        issues += check(fdo, kind)
    if kind == "publication":
        issues += _publication_content(fdo)
    return issues


def _publication_content(fdo: dict) -> list[Issue]:
    """The checks of the publication spec (DOI and id, year, keyword vocabulary) on the record held by the profile."""
    return [Issue(i.severity, "profile/" + i.path if i.path else "profile", i.message)
            for i in _check_publication(_publication_record(fdo))]


def _identity(fdo: dict, kind: str) -> list[Issue]:
    kernel, profile = _dict(fdo.get("kernel")), _dict(fdo.get("profile"))
    ids = {"@id": fdo.get("@id"), "kernel/@id": kernel.get("@id"), "kernel/primaryIdentifier": kernel.get("primaryIdentifier"),
           "profile/@id": profile.get("@id")}
    ids = {k: v for k, v in ids.items() if isinstance(v, str)}
    if len(set(ids.values())) > 1:
        return [Issue("error", "@id", "the identifiers differ: " + ", ".join(f"{k} = {v}" for k, v in ids.items()))]
    issues = []
    if kind == "card":
        issues += _card_qid(fdo.get("@id"), profile.get("name"), pathogen_card_qid, "pathogen card")
    if kind == "scenario":
        issues += _card_qid(fdo.get("@id"), profile.get("name"), scenario_card_qid, "scenario card")
    if kind == "publication":
        issues += _card_qid(fdo.get("@id"), profile.get("name"), publication_qid, "publication")
    draft = _dict(profile.get("episerveBenchmark")).get("status") == "draft"
    if kind == "benchmark" and not draft and kernel.get("immutable") is False:
        issues.append(Issue("warning", "kernel/immutable", "a benchmark is finalized and should be immutable"))
    return issues


def _card_qid(qid, name, formula, what: str) -> list[Issue]:
    try:
        expected = formula(name)
    except ValueError:
        return []  # a missing or malformed name is reported by the schema
    if qid == expected:
        return []
    return [Issue("error", "@id", f"the QID of the {what} named {name!r} is {expected}, not {qid!r}")]


def _components(fdo: dict, kind: str) -> list[Issue]:
    issues = []
    components = [c for c in _list(_dict(fdo.get("kernel")).get("fdo:hasComponent")) if isinstance(c, dict)]
    ids = [c["@id"] for c in components if isinstance(c.get("@id"), str)]
    for duplicate in sorted({v for v in ids if ids.count(v) > 1}):
        issues.append(Issue("error", "kernel/fdo:hasComponent", f"two components with @id {duplicate!r}"))
    names = [c["componentId"] for c in components if isinstance(c.get("componentId"), str)]
    for duplicate in sorted({v for v in names if names.count(v) > 1}):
        issues.append(Issue(
            "warning", "kernel/fdo:hasComponent",
            f"several components are named {duplicate!r}; they can only be told apart by their @id (the path below the object)",
        ))
    for index, component in enumerate(components):
        if "mediaType" not in component:
            issues.append(Issue("warning", f"kernel/fdo:hasComponent/{index}", f"component {component.get('componentId', index)!r} has no mediaType"))
    return issues


def _profile(fdo: dict, kind: str) -> list[Issue]:
    profile = _dict(fdo.get("profile"))
    issues = []
    if kind in ("raw", "processed"):
        if not profile.get("license"):
            issues.append(Issue("warning", "profile/license", "missing; the catalog shows the dataset without a licence"))
        if not profile.get("url"):
            issues.append(Issue("warning", "profile/url", "missing; the source of the data is not recorded"))
        if not _list(profile.get("distribution")):
            issues.append(Issue("warning", "profile/distribution", "missing; the download location is not recorded"))
    if kind == "card" and not profile.get("license"):
        issues.append(Issue("warning", "profile/license", "missing; the catalog shows the pathogen card without a licence"))
    if kind == "scenario" and not profile.get("license"):
        issues.append(Issue("warning", "profile/license", "missing; the catalog shows the scenario card without a licence"))
    if kind == "scenario" and isinstance(profile.get("name"), str) and not profile["name"].startswith("scenario-card-"):
        issues.append(Issue("error", "profile/name", "a scenario card is named scenario-card-<scenario.id>"))
    if kind == "publication" and isinstance(profile.get("name"), str) and not profile["name"].startswith("publication-"):
        issues.append(Issue("error", "profile/name", "a publication is named publication-<publication.id>"))
    if "citation" in profile:
        issues += _citation(profile.get("citation"), kind)
    if kind == "model" and "episerveModelCard" not in profile:
        issues.append(Issue("warning", "profile/episerveModelCard",
                            "the model has no card; the catalog shows it without task, parameters and outputs"))
    if kind == "run" and not profile.get("url"):
        issues.append(Issue("warning", "profile/url", "missing; the model image is not recorded"))
    return issues


def citation_dois(profile) -> list[str]:
    """The DOIs a profile cites (``profile.citation``), in order, without blanks; malformed entries are skipped."""
    dois = []
    for entry in _list(_dict(profile).get("citation")):
        doi = _dict(entry).get("identifier")
        if isinstance(doi, str) and doi.strip():
            dois.append(doi.strip())
    return dois


def citation_qids(profile) -> list[str]:
    """The QIDs of the publications a profile cites, in order and without repeats.

    A publication is named ``publication-<doi_id>``, so the QID follows from the DOI alone and a resource
    can cite a paper that is not in the catalog yet.
    """
    qids: list[str] = []
    for doi in citation_dois(profile):
        if _DOI.fullmatch(doi):
            qid = publication_qid("publication-" + doi_id(doi))
            if qid not in qids:
                qids.append(qid)
    return qids


def _citation(citation, kind: str) -> list[Issue]:
    if kind == "publication":
        return [Issue("error", "profile/citation", "a publication has no citation; a resource cites a publication, not the other way round")]
    issues, seen = [], set()
    for number, entry in enumerate(_list(citation)):
        doi = _dict(entry).get("identifier")
        if not isinstance(doi, str) or not _DOI.fullmatch(doi.strip()):
            continue                                                    # the schema reports the form
        key = doi.strip().lower()
        if key in seen:
            issues.append(Issue("warning", f"profile/citation/{number}", f"{doi!r} is cited twice"))
        seen.add(key)
    return issues


def _activity_reference(fdo: dict, kind: str) -> list[Issue]:
    if kind != "run":
        return []
    activity = _dict(fdo.get("prov:wasGeneratedBy")).get("@id")
    provenance_id = _dict(fdo.get("provenance")).get("@id")
    if isinstance(activity, str) and isinstance(provenance_id, str) and activity != provenance_id:
        return [Issue("error", "prov:wasGeneratedBy", f"names {activity!r}, but the provenance block is {provenance_id!r}")]
    return []
