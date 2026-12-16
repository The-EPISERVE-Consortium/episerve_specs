# episerve_specs

JSON Schemas, examples, and validators for EPISERVE platform formats.

| Spec | Version | What it describes |
|---|---|---|
| [Model card](src/episerve_specs/specs/model_card/README.md) | v1 | A forecast or simulation model's `model-card.json` |
| [FDO](src/episerve_specs/specs/fdo/README.md) | v1 (draft) | A lakeFS metadata record for a dataset, model, model run, benchmark, pathogen card, scenario card or publication |
| [Pathogen card](src/episerve_specs/specs/pathogen_card/README.md) | v1 | What is known about a pathogen: estimates of epidemiological parameters with their sources |
| [Scenario card](src/episerve_specs/specs/scenario_card/README.md) | v1 (draft) | The world at the start of a simulation: pathogen values (pinned to a pathogen card or set by hand), population and initial state |
| [Publication](src/episerve_specs/specs/publication/README.md) | v1 (draft) | Bibliographic metadata of a publication with keywords from a controlled vocabulary |
| [Benchmark definition](src/episerve_specs/specs/benchmark_definition/README.md) | v1 (draft) | The definition of a benchmark: the prediction task of a draft, or the frozen definition of a finalized benchmark with its generated input and reference files and how they were made |

The [EPISERVE specs playbook](https://github.com/The-EPISERVE-Consortium/episerve_playbooks/blob/main/pb__specs/playbook.md) covers validation in CI and through the API, changing specs, and releasing and rolling out updates.

## Quick start

Requires Python 3.10 or newer.

```bash
pip install "episerve-specs @ https://github.com/The-EPISERVE-Consortium/episerve_specs/archive/refs/tags/v0.22.0.tar.gz"
episerve-validate model-card.json
episerve-validate --spec model-card model-card.json
```

In Python, use `validate(document)` to check a record and
`check_model_config(card, config)` to check a run configuration.
The [API schema index](https://api.episerve.zib.de/schemas) lists the published schemas.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[test]"
pytest
```
