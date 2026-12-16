# Benchmark definition, version 1

**Status:** draft. Stable once no rule has changed for two releases of the API server's materializer, or on 2027-03-01, whichever comes first. Until then, rules may tighten within v1 after checking every definition in lakeFS.

The definition of a benchmark, in one of two forms: a [draft](#draft) holds the prediction
task of a benchmark that is not finalized; a document without `state` is the frozen definition
of a finalized benchmark: the prediction task, the two generated data files and how they
were made. The API server writes the frozen definition when a benchmark is
finalized, as `components/benchmark-definition.json` of the benchmark's generated object
in the lakeFS repository `benchmarks`, next to `input.parquet` and `reference.parquet`.
Its metadata record follows the [`fdo`](../fdo/README.md) spec and names the file's
checksum in `profile.episerveBenchmark.files.definition`. The file is enough to restore
a benchmark from lakeFS alone; see "Frozen benchmark definitions" in the API server's
documentation.

- Schema: [`v1.schema.json`](v1.schema.json), published at
  `https://api.episerve.zib.de/schemas/benchmark-definition/v1.json`
- Extra checks the schema cannot express: [`checks.py`](checks.py)
- Examples: [`examples/`](examples/): a finalized benchmark with `generated_files.commit`, one as
  written at finalization, and a draft

A definition says it follows this version with

```json
"conformsTo": "https://api.episerve.zib.de/schemas/benchmark-definition/v1.json"
```

Older versions of a definition in lakeFS history have no `conformsTo`. The validator still
recognises them by `kind` and `schema_version` and reports the missing `conformsTo` as an error.

## Document

The sections `Document`, `benchmark` and `generated_files` describe the frozen definition of a
finalized benchmark; the draft form is described under [Draft](#draft).

| Key | Content |
|---|---|
| `conformsTo` | the schema URL |
| `kind` | `episerve.benchmark-definition` |
| `schema_version` | `1` |
| `exported_at` | when this file was written: at finalization or later |
| `benchmark` | the prediction task (below); no other keys |
| `generated_files` | the generated object and its files (below); no other keys |
| `recipe` | how the files were made; other keys allowed |
| `generator` | the software that made them; other keys allowed |

Timestamps are ISO 8601 with `T` or a space between date and time; a time without offset is UTC.

## `benchmark`

All keys are present; optional values are `null`.

| Key | Content |
|---|---|
| `id`, `name`, `description` | the benchmark's id on the API server, its name (1 to 200 characters) and description |
| `dataset_qid`, `component_name` | the processed dataset and the file of it the target series was read from |
| `target_column`, `date_column` | the forecast values and their dates |
| `filters` | equality filters `[column, value]` that together select one series |
| `covariates` | further sources: `name`, `dataset_qid`, `date_column`, `columns`, `filters`, `aggregation` (`mean`, `sum` or `last`). Their columns appear in `input.parquet` as `<name>__<column>`, with everything but letters, digits and `_` replaced by `_` |
| `history_start`, `history_end` | the input range; `history_start` may be `null` (from the first observation), `history_end` is resolved at finalization |
| `test_start`, `test_end` | the reference range |
| `input_filename` | the file name a model run sees for the input |
| `prediction_length` | forecast steps from the last input date to the last reference date |
| `data_commit` | the pinned lakeFS commit of `data-processed` both files were generated from |
| `truth_points` | observations in the reference range |
| `created_at`, `finalized_at`, `retired_at` | when the draft was created, the benchmark finalized and retired (`null` if not) |

`finalized_at` is always the original finalization time, also in a file written later.

## `generated_files`

| Key | Content |
|---|---|
| `version` | layout version of the generated object |
| `repo`, `branch` | where it is stored in lakeFS |
| `commit` | the lakeFS commit holding the data files. **Missing in a file written at finalization**: a file cannot contain the commit that contains it, so a missing value means the commit the definition file was read from. A file written later names it explicitly |
| `qid` | the generated object |
| `sources` | the dataset files read: `role` (`target` or a covariate's name), `qid`, `component` |
| `input`, `reference` | `qid`, `component` (`input.parquet` / `reference.parquet`), `sha256`, `rows`, `columns`; optional `first_date`, `last_date` |

## Draft

A document with `"state": "draft"` defines a benchmark that is not finalized. It has no
data files. No other value of `state` exists.

| Key | Content |
|---|---|
| `conformsTo`, `kind`, `schema_version`, `exported_at` | as above |
| `state` | `draft` |
| `benchmark` | the prediction task (below); no other keys |

`benchmark` has all of `name`, `description`, `dataset_qid`, `target_column`, `date_column`,
`filters`, `covariates`, `history_start`, `history_end`, `test_start`, `test_end`,
`input_filename` and `created_at`, with the content described above; `history_end` may be
`null` (resolved at finalization).

A draft has no `generated_files`, `recipe` or `generator`, and its `benchmark` has no `id`
and none of the values pinned or derived at finalization (`prediction_length`, `data_commit`,
`component_name`, `truth_points`, `finalized_at`, `retired_at`).

## Checks beyond the schema

For a draft: covariate names are unique and none is `target`, case aside; `test_start` ≤
`test_end`; if `history_end` is set, `history_end` < `test_start` and `history_start` ≤
`history_end`.

For a finalized benchmark, errors:

- `input` and `reference` belong to the generated object (`qid`) and have their fixed names;
  each contains the date and the target column, and no column twice;
- `input.parquet` contains the columns of every covariate; covariate names are unique and none is `target`, case aside;
- `sources` has exactly one `target`, which is `benchmark.dataset_qid` with `benchmark.component_name`,
  and one source per covariate;
- `test_start` ≤ `test_end`, `history_end` < `test_start`, `history_start` ≤ `history_end`;
- the input's `last_date` is not after `history_end`, and its `first_date` not before `history_start`;
- `recipe.commit` is `benchmark.data_commit`.

Warning: `reference.rows` differs from `benchmark.truth_points`.

## Validate

```bash
episerve-validate benchmark-definition.json
```

```python
from episerve_specs import validate

result = validate(definition)            # detected by conformsTo, or by kind
result = validate(definition, spec="benchmark-definition")
```
