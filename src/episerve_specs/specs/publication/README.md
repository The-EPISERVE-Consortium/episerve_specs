# Publication spec, v1

A publication is a platform object: bibliographic metadata of a paper, stored in the single file `<QID>.fdo.json`
(`profile.additionalType: publication`), with a QID and immutable versions. Since 0.25.0 the content is in the
schema.org profile of that file (a `ScholarlyArticle`) and there is no component; before that it was a separate
`components/publication.json`. The document of this spec is the editable view of the profile (`publication_record`
reads it from an FDO, `apply_publication_record` writes it back), and the API and the client still export and
upload it in this shape. Only metadata is stored; a PDF is not part of v1. Links to other catalog entries (pathogen
cards, models, datasets) are planned for a later version and will only add fields.

A publication has no status: once it validates it is stored and catalogued.

```json
{
  "conformsTo": "https://api.episerve.zib.de/schemas/publication/v1.json",
  "version": "0.1.0",
  "publication": { "id": "10-0000-invented-1", "title": "…", "authors": [{ "name": "Example, Alex" }], "year": 2024,
                   "doi": "10.0000/invented.1" },
  "keywords": ["influenza", "forecasting"]
}
```

## Fields

| Field | Required | Meaning |
|---|---|---|
| `version` | yes | `major.minor.patch` of the record's content |
| `publication.id` | yes | `^[a-z0-9]+(-[a-z0-9]+)*$`, at most 120 characters; never changes. With a DOI it is `doi_id(doi)` (lower case, every run of other characters one hyphen), so a DOI can be in the catalog only once |
| `publication.title`, `authors[]`, `year` | yes | `authors[].name` as printed; `orcid` optional |
| `publication.type` | no | `article`, `preprint`, `report`, `book`, `chapter`, `thesis`, `other` |
| `publication.venue`, `doi`, `url`, `abstract` | no | `doi` is `10.<registrant>/<suffix>` without the `https://doi.org/` prefix |
| `keywords` | yes | ids from the vocabulary; each at most once; may be empty |

## Keywords

`keywords.json` next to this file is the controlled vocabulary: a term has an `id`, a `label` in `en` and `de`,
`synonyms` and optionally `broader` (the id of a wider term). A keyword that is not a term id is an error; the
message names close matches, including by synonym. `episerve_specs.specs.publication.keyword_vocabulary()` returns
the terms. A term is added by a new release of this package, which keeps the list controlled.

## The object

* `profile.name` is `publication-<publication.id>` and the QID is derived from it exactly as for pathogen cards
  (`publication_qid(name)`), so a publication has the same QID wherever it is written.
* No component. The record maps to the profile like this: `publication.title` is `headline`, `authors` is `author`
  (a `Person` with `name`, and the ORCID as the URL `https://orcid.org/…` in `identifier`), `year` is `datePublished`,
  `type` is `genre`, `venue` is `isPartOf.name`, `doi` is `identifier.value` (`propertyID: doi`), `url` and `abstract`
  keep their names, `keywords` is `keywords` and `version` is `version`. `publication.id` is the part of `profile.name`
  after `publication-`. `kernel.digitalObjectType` is `https://schema.org/ScholarlyArticle` and `fdo:hasComponent` is empty.
