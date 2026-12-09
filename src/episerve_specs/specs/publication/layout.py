"""Where the content of a publication lives in its FDO.

Since spec 0.25.0 a publication is one file, ``<QID>.fdo.json``: the content is in the schema.org profile
(ScholarlyArticle) and there is no component. The record of the publication spec (``version``, ``publication``,
``keywords``) is the editable view of it: :func:`record_of` reads it from an FDO, :func:`apply_record` writes it
back. Both cope with a malformed FDO: what is not there or of the wrong type is left out.
"""

from __future__ import annotations

import copy

from .checks import doi_id

CONFORMS_TO = "https://api.episerve.zib.de/schemas/publication/v1.json"
NAME_PREFIX = "publication-"
_ORCID = "https://orcid.org/"


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value) -> list:
    return value if isinstance(value, list) else []


def record_of(fdo: dict) -> dict:
    """The record (publication spec) held by the profile of a publication's FDO."""
    profile = _dict(fdo.get("profile"))
    name = profile.get("name")
    publication: dict = {}
    if isinstance(name, str) and name.startswith(NAME_PREFIX):
        publication["id"] = name[len(NAME_PREFIX):]
    if isinstance(profile.get("headline"), str):
        publication["title"] = profile["headline"]
    authors = []
    for person in _list(profile.get("author")):
        if not isinstance(person, dict):
            continue
        author = {"name": person.get("name")}
        orcid = person.get("identifier")
        if isinstance(orcid, str) and orcid:
            author["orcid"] = orcid[len(_ORCID):] if orcid.startswith(_ORCID) else orcid
        authors.append(author)
    if "author" in profile:
        publication["authors"] = authors
    year = profile.get("datePublished")
    if isinstance(year, str) and year.isdigit():
        publication["year"] = int(year)
    elif "datePublished" in profile:
        publication["year"] = year
    if "genre" in profile:
        publication["type"] = profile["genre"]
    venue = _dict(profile.get("isPartOf")).get("name")
    if venue is not None:
        publication["venue"] = venue
    doi = _dict(profile.get("identifier")).get("value")
    if doi is not None:
        publication["doi"] = doi
    for key in ("url", "abstract"):
        if key in profile:
            publication[key] = profile[key]
    return {"conformsTo": CONFORMS_TO, "version": profile.get("version", ""), "publication": publication,
            "keywords": copy.deepcopy(_list(profile.get("keywords")))}


def apply_record(fdo: dict, record: dict) -> dict:
    """``fdo`` with the content of the record written into its profile (in place; returned for convenience).

    Fields the record leaves out are removed from the profile, so the profile never keeps a stale value.
    ``profile.name`` follows ``publication.id`` and the display name and description are left to the caller.
    """
    publication = _dict(record.get("publication"))
    profile = fdo.setdefault("profile", {})
    for key in ("headline", "author", "datePublished", "genre", "isPartOf", "identifier", "url", "abstract",
                "keywords", "version"):
        profile.pop(key, None)
    profile["@type"] = "ScholarlyArticle"
    if isinstance(publication.get("id"), str):
        profile["name"] = NAME_PREFIX + publication["id"]
    if "title" in publication:
        profile["headline"] = publication["title"]
    if "authors" in publication:
        profile["author"] = [
            {"@type": "Person", "name": a.get("name"),
             **({"identifier": _ORCID + a["orcid"]} if a.get("orcid") else {})}
            for a in _list(publication["authors"]) if isinstance(a, dict)]
    if "year" in publication:
        profile["datePublished"] = str(publication["year"])
    if publication.get("type") is not None:
        profile["genre"] = publication["type"]
    if publication.get("venue") is not None:
        profile["isPartOf"] = {"@type": "Periodical", "name": publication["venue"]}
    if publication.get("doi") is not None:
        profile["identifier"] = {"@type": "PropertyValue", "propertyID": "doi", "value": publication["doi"]}
    for key in ("url", "abstract"):
        if publication.get(key) is not None:
            profile[key] = publication[key]
    profile["keywords"] = list(_list(record.get("keywords")))
    if record.get("version"):
        profile["version"] = record["version"]
    kernel = fdo.setdefault("kernel", {})
    kernel["digitalObjectType"] = "https://schema.org/ScholarlyArticle"
    kernel["fdo:hasComponent"] = []
    return fdo
