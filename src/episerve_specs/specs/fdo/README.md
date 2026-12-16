# FDO, version 1

**Status:** draft. The dataset downloader, model runner, and API server test the records they write against this spec. Draft validation rules may tighten within v1 after checking existing platform records and downstream tests.

The metadata record (`<QID>.fdo.json`) of an object on the EPISERVE platform: a
**raw dataset**, a **processed dataset**, a **model run**, a **benchmark**, a
**pathogen card**, a **scenario card** or a **model**. The platform's writers (dataset downloader, model runner,
benchmark designer, the models sync) create it, and pathogen and scenario cards are written by hand; the sync flow, the DOIP server, the lineage view and the catalog read it.

The schema is at `https://api.episerve.zib.de/schemas/fdo/v1.json`. Documents may name it in
`conformsTo` using the schema URL, an object with that URL as `@id`, or a list
containing either form. Automatic detection checks for `@type: DigitalObject` and a
`kernel.digitalObjectType` of `https://schema.org/Dataset` or, for a model,
`https://schema.org/SoftwareApplication`.

The published JSON Schema describes required fields, types, and formats. Use a
schema validator with format assertions enabled to check timestamps. The full
EPISERVE validator also checks relationships between fields, such as matching
identifiers and unique component IDs, and reports warnings.

## Envelope (all kinds)

| Key | Content |
|---|---|
| `@context` | `["https://w3id.org/fdo/context/v1", {schema, prov, fdo prefixes}]` |
| `@id`, `@type` | the object's QID (a raw dataset's ends in `-raw`); `DigitalObject` |
| `kernel` | `@id`, `primaryIdentifier` (both the QID), `digitalObjectType`, `kernelVersion`, `immutable`, `modified`, `fdo:hasComponent` |
| `profile` | a schema.org `Dataset`: `@id`, `name`, `description`, and the keys below |
| `provenance` | PROV; its keys depend on the kind |
| `prov:wasGeneratedBy` | model runs only: `{"@id": "#run"}`, naming the provenance block |

The four identifiers (`@id`, `kernel/@id`, `kernel/primaryIdentifier` and `profile/@id`) are equal.
Use UTC with whole seconds and a trailing `Z` for `kernel.modified`. Provenance
timestamps may include fractional seconds and UTC offsets.

### Decisions of version 1

- **`kernel.digitalObjectType` is always `https://schema.org/Dataset`.** Every object is a set of files;
  what kind of object it is shows in the profile and the provenance (see Kinds).
- **`kernel.immutable`** is `true` for a finalized benchmark and `false` for everything else, including a draft benchmark.
- **`profile.display_name`** is the title shown in the catalog. It is not a schema.org term but an EPISERVE
  addition, read by the sync flow, the lineage view and the catalog; readers fall back to `name`.
- **Distribution URLs are `contentUrl`.** No other spelling is written.
- **A component's identity is its `@id`**, which is unique within the object. Two forms exist:
  `#<componentId>` (raw datasets and benchmarks: the file sits next to the record) and
  `components/<path>` (processed datasets and model runs: the file's path below the object, which is also
  how DOIP addresses it). `componentId` is the file name; in a model run it can repeat
  (`output/observed/x.tsv`, `output/scenario/x.tsv`), which gives a warning.
- **A component can name the spec its file follows** in `conformsTo`. The file of a pathogen card and
  the definition of a benchmark must, so the record itself says which spec they follow.
- **A scenario card can have a second component**, `components/scenario-description.pdf` with `mediaType: application/pdf`: a human readable description of the scenario, named by `scenario.document` in the card (see the [scenario-card](../scenario_card/README.md) spec).
- **`profile.citation`** lists the publications an object cites: the paper that describes a dataset or a model, or that a pathogen card or a scenario takes its numbers from. Each entry is `{"@type": "ScholarlyArticle", "identifier": "<DOI>"}`, the DOI without a resolver prefix (schema.org `citation`). The link belongs to the resource and not to the publication: a publication has no `citation` (error). The publication's QID follows from the DOI (`publication-<doi_id>`, `citation_qids`), so a resource can cite a paper that is not in the catalog yet. A DOI cited twice gives a warning. A pathogen card does not need the field: the catalog takes the DOIs of its records.
- Additional keys are allowed everywhere: writers such as the X scraper add their own to `provenance`.

## Kinds

| Kind | Recognised by | `provenance` requires | Profile |
|---|---|---|---|
| pathogen card | `profile.additionalType: pathogen-card` | `prov:generatedAtTime`, `prov:wasAttributedTo`; `prov:wasDerivedFrom` is optional | `license` (warning if missing). The `@id` is derived from `profile.name` (see below) and has no `-raw` suffix, and one component is `components/pathogen-card.json`, with `conformsTo` naming the [pathogen-card](../pathogen_card/README.md) spec |
| scenario card | `profile.additionalType: scenario-card` | as a pathogen card | `license` (warning if missing). `profile.name` is `scenario-card-<scenario.id>`, the `@id` is derived from it (see below), and one component is `components/scenario-card.json`, with `conformsTo` naming the [scenario-card](../scenario_card/README.md) spec |
| publication | `profile.additionalType: publication` | as a pathogen card | `license` (warning if missing). `profile.name` is `publication-<publication.id>`, the `@id` is derived from it as for a card (`publication_qid`), and no component: the content is in the profile (`@type: ScholarlyArticle`, `headline`, `author`, `datePublished`, `genre`, `isPartOf`, `identifier`, `url`, `abstract`, `keywords`, `version`; `kernel.digitalObjectType` is `https://schema.org/ScholarlyArticle`), checked by the rules of the [publication](../publication/README.md) spec |
| model | `profile.@type: SoftwareApplication`; `kernel.digitalObjectType` is then `https://schema.org/SoftwareApplication` | `prov:generatedAtTime`, `prov:wasAttributedTo` | `url` (the image), `softwareVersion` (its tag), `codeRepository`, `license`, and `episerveModelCard` (`component: model-card.json`, `sha256`). The card is the component `components/model-card.json`, with `conformsTo` naming the [model-card](../model_card/README.md) spec. A model without a card has no component and gives a warning |
| raw dataset | `@id` ends in `-raw` | `prov:generatedAtTime`, `prov:wasAttributedTo` | `url` (the source), `distribution`, `license`, `creditText`, `additionalType` (category) |
| processed dataset | any other dataset | the same, and `prov:wasDerivedFrom`: `{"@id": <raw QID>, "prov:hadPrimarySource": <URL>}`, or a list of them for a dataset of several files | as raw |
| model run | `prov:wasGeneratedBy` | `@id`, `@type: prov:Activity`, `prov:startedAtTime`, `prov:endedAtTime`, `prov:used` (the inputs, each with an `@id`), `prov:wasAssociatedWith` (the model image, with an `@id`) | `url` is the model image |
| benchmark | `profile.episerveBenchmark` or `additionalType: benchmarks` | `prov:generatedAtTime`, `prov:wasAttributedTo`, `prov:wasDerivedFrom` (a list of the source objects) | `episerveBenchmark` (the pinned files; for a draft its name, description and owner), `accessRights`. One component is `benchmark-definition.json` (`@id` `#benchmark-definition.json`), with `conformsTo` naming the [benchmark-definition](../benchmark_definition/README.md) spec |

Every other kind has at least one component and the kernel type `https://schema.org/Dataset`.

A model's card is the model's `model-card.json` from its source repository, stored with the same content
(re-serialised, so its bytes can differ) as `components/model-card.json`; the profile keeps only the
general fields and the checksum of that stored file.
`episerveModelCard` and the component go together: one without the other is an error.

`episerveBenchmark.status` is `draft`, `final` or `retired`, or absent; any other value is an error.

A draft benchmark (`status: draft`) has no data files. Its `episerveBenchmark` requires
`name`, `description` (a string or `null`) and `owner`, and needs no `id`, `data_commit`
or `files`; its one component is `benchmark-definition.json`. The other rules for a
benchmark (`accessRights`, `prov:wasDerivedFrom`, the definition component and its
`conformsTo`) apply to it too.

A benchmark that is not a draft (`status` `final`, `retired` or absent) may carry `name`,
`description`, `owner` and `retired_at`. Its `episerveBenchmark` metadata contains its `id`, `data_commit`,
and `files`. Both `files.input` and `files.reference` require a `component`
name, `sha256` checksum, `rows` count, and `columns` list. `files.definition`
names the component `benchmark-definition.json` and its checksum; the file follows the
[`benchmark-definition`](../benchmark_definition/README.md) spec. The
definition is required, as the pathogen card's file is for a pathogen card; a benchmark
record written by the platform names this spec in `conformsTo`. Older benchmark provenance can name source objects by bare QID.

## Pathogen and scenario card identifiers

The QID of a pathogen or scenario card is derived from its `profile.name`: the SHA-256 of the
name modulo 10^13, written as 13 digits after `Q` (the formula of the model and
dataset QIDs). Another QID is an error. Because the QID follows from
the name, a card's name never changes. A scenario card's name is `scenario-card-<scenario.id>`
(another name is an error).

```python
from episerve_specs import pathogen_card_qid, scenario_card_qid

pathogen_card_qid("pathogen-card-influenza-a")   # 'Q0591625990785'
scenario_card_qid("scenario-card-covid-delta-homogeneous-1m")   # 'Q2455992909918'
```

## Warnings

A record is valid with these, but something is likely missing: a component without `mediaType`, several
components with the same file name, a dataset without `license`, `url` or `distribution`, a pathogen or scenario card
without `license`, a benchmark that is neither a draft nor `immutable`, a model without a card.

## Examples

`examples/` holds one record of each kind, and one of a draft benchmark. The pathogen card and draft benchmark records are invented;
the scenario card record is that of the first scenario card; the others are taken from the platform.
