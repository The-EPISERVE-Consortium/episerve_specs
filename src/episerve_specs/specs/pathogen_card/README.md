# Pathogen card, version 1

**Status:** stable

A pathogen card collects what is known about one pathogen: its identity and
estimates of epidemiological parameters, each with its source. It is written by
hand as `components/pathogen-card.json` of a pathogen card object, whose metadata
record follows the [`fdo`](../fdo/README.md) spec.

The schema is at `https://api.episerve.zib.de/schemas/pathogen-card/v1.json`; a
card names it in `conformsTo`. Check a card with
`episerve-validate pathogen-card.json`.

Optional values may be left out or set to `null`. Any other key is an error, so
that typos do not pass unnoticed.

## Card

| Key | Content | Required |
|---|---|---|
| `conformsTo` | the schema URL | yes |
| `card` | `status`, and `card_version` (e.g. `1.1`; required when `published`) | yes |
| `pathogen` | `species`, `identifiers.ncbi_taxon`; optional `identifiers.icd11`, `short_name`, `family`, `genus` | yes |
| `diseases` | list of `name`, `icd11` | no |
| `subtypes` | list of `id`, `name` | no |
| `records` | the estimates, at least one | yes |
| `notes` | free text | no |

## Records

| Key | Content | Required |
|---|---|---|
| `id` | unique within the card | yes |
| `parameter`, `unit` | see Parameters | yes |
| `source` | `doi` or `url` (one is required), `year`, `title` | yes |
| `origin` | `type`; `database`, `version`, `record_id`, `license` | yes |
| `review` | `unchecked`, or `checked` against the original publication | yes |
| `summary` | `mean`, `median`, `sd`, `dispersion`, `quantiles`, `range`, `uncertainty` | summary or distribution |
| `distribution` | `family`, `parameters`, `parameter_uncertainty`, `derivation` | summary or distribution |
| `subtype` | the `id` of a declared subtype | no |
| `reproduction_type` | `basic`, `effective` or `mixed` (basic and effective values taken together) | for `reproduction_number` only |
| `method` | `study_type`, `inference`, `censored`, `right_truncated`, `phase_bias_adjusted`, `discretised`, `transmission_mode` | no |
| `context` | `country`, `region`, `start_date`, `end_date`, `age`, `age_min`, `age_max`, `sex`, `population`, `sample_size` | no |
| `data_group` | the same value marks estimates from the same data | no |
| `excluded_reason` | why the record must not be used | no |
| `superseded_by` | the `id` of the record that replaces this one | no |
| `notes` | free text | no |

- `origin.type` is `import` for a record copied from a database, also by hand
  (`database` and `version` are then required), and `manual` for one extracted
  from the publication.
- `summary.quantiles` maps percentages to values (`{"5": 0.9, "95": 5.1}`) and
  describes the spread between cases. `summary.range` has `lower` and `upper`.
- `summary.uncertainty` lists intervals of estimated statistics: `statistic`
  (`mean`, `median`, `sd`, `dispersion`) and `limits`, optionally `level` and
  `type` (`confidence_interval`, `credible_interval`).
  `distribution.parameter_uncertainty` is the same with `parameter` in place of
  `statistic`.
- `context` says which group of people a record describes. `age` is the age as the
  source words it; `age_min` and `age_max` give the age group in years (both
  inclusive, `age_max` empty for an open group such as 80+). `sex` (`female`,
  `male`) and `population` (`icu`, `no_icu`, `ventilated`, `not_ventilated`,
  `died`, `survived`) are set when the record covers only that group, for example
  the length of stay of patients treated in intensive care. A table by age group
  becomes one record per row, joined by the same `data_group`.
- `superseded_by` marks a record that reports the same estimate from the same data
  as another record of the card, e.g. a preprint and its journal paper, an interim
  and a final report, or an import and a manual copy of the same publication. It
  names the record that is used. A superseded record stays in the card (model runs
  refer to record ids) but, like an excluded one, is not used, need not be checked
  and raises no warnings. Records are never deleted. Estimates that only share data
  (e.g. one study's results by age group) are not repeats: give them the same
  `data_group`.
- `distribution.derivation` says how the parameters were obtained: `reported` by
  the source, `converted` exactly, `approximated` (e.g. by moments) or `fitted`
  (e.g. to quantiles).

## Parameters

| `parameter` | `unit` |
|---|---|
| `incubation_period`, `latent_period`, `infectious_period`, `generation_time`, `serial_interval` | `days` |
| `onset_to_hospitalisation`, `onset_to_death`, `onset_to_discharge`, `onset_to_ventilation` | `days` |
| `hospitalisation_to_death`, `hospitalisation_to_discharge`, `notification_to_death`, `notification_to_discharge` | `days` |
| `hospitalisation_to_icu`, `icu_length_of_stay`, `ventilation_duration`, `hospital_length_of_stay` | `days` |
| `reproduction_number`, `offspring_distribution` | `1` |
| risks and proportions (below) | `1` (0 to 1) or `%` (0 to 100) |

`hospitalisation_to_icu` runs from admission to the start of intensive care;
`icu_length_of_stay` and `ventilation_duration` are the time in intensive care and
on a ventilator. `hospital_length_of_stay` is the time in hospital whatever the
outcome; `hospitalisation_to_discharge` and `hospitalisation_to_death` count only
those discharged or those who died.

A risk is the share of a group that reaches the next state. The group (the
denominator) is part of the definition:

| `parameter` | Share of ... | that ... |
|---|---|---|
| `case_fatality_risk` | cases | died |
| `hospitalisation_risk` | cases | were admitted to hospital |
| `icu_risk` | hospitalised patients | were treated in intensive care |
| `ventilation_risk` | hospitalised patients | were ventilated |
| `hospital_fatality_risk` | hospitalised patients | died in hospital |
| `icu_fatality_risk` | patients in intensive care | died |
| `ventilation_fatality_risk` | ventilated patients | died |
| `presymptomatic_transmission_proportion` | transmissions | happened before the infector had symptoms |

Delays and risks together describe the transitions between disease states, e.g.
for a compartment model: `onset_to_hospitalisation` with `hospitalisation_risk`,
`hospitalisation_to_icu` with `icu_risk`. Say in `notes` how the source counts its
cases (notified, symptomatic, or a narrower group such as patients with severe
respiratory infection) and whether outcomes were still open (censored).

### Categories

Each parameter belongs to one category. The category follows from the parameter,
so a record does not store it; `parameter_category(name)` and
`PATHOGEN_CARD_CATEGORIES` give it in Python. The categories follow the parameter
classes of the WHO grEPI database, whose "Delays" are split in two.

| Category | Parameters | grEPI class |
|---|---|---|
| `transmission` (Transmission) | `reproduction_number`, `offspring_distribution`, `generation_time`, `serial_interval`, `presymptomatic_transmission_proportion` | Transmissibility |
| `infection_course` (Course of infection) | `incubation_period`, `latent_period`, `infectious_period` | Delays |
| `clinical_course` (Clinical course) | `onset_to_*`, `notification_to_*`, `hospitalisation_to_*`, `hospital_length_of_stay`, `icu_length_of_stay`, `ventilation_duration` | Delays |
| `severity` (Severity) | the risks except `presymptomatic_transmission_proportion` | Severity |

### Distributions

| `family` | Parameters |
|---|---|
| `lnorm` | `meanlog`, `sdlog` (> 0) |
| `gamma` | `shape`, `scale` (> 0) |
| `weibull` | `shape`, `scale` (> 0) |
| `nbinom` (offspring distribution only) | `mean`, `k` (> 0) |

A family may be named without parameters. Given parameters must be complete and
need a `derivation`.

## Errors

Beyond the schema (types, allowed values, unknown keys):

- record or subtype ids used twice; a `subtype` that is not declared
- a unit that does not fit the parameter
- no value in `summary` or `distribution.parameters`
- a source without `doi` and `url`; an import without `database` and `version`
- `reproduction_type` missing, or given for another parameter
- numbers that are not finite; decreasing quantiles; reversed limits, ranges,
  dates or ages; a risk or proportion out of range
- missing, unknown or non-positive distribution parameters; parameters without
  `derivation`; `nbinom` for another parameter than the offspring distribution
- `superseded_by` naming the record itself, an unknown record, a record that is
  excluded or superseded, or a record of another parameter; a record that is both
  excluded and superseded
- a `published` card with a record that is neither `checked`, excluded nor
  superseded, or with no record left to use

## Warnings

For records that are neither excluded nor superseded:

- no location, study dates, sample size or uncertainty (one warning per record)
- a reported median (`lnorm`, `weibull`) or mean (all families) that differs by
  more than 10% from the value the distribution implies
- a probable repeat: the same estimate (parameter, subtype, reproduction type, age
  group, sex, clinical group and median or mean) as an earlier record, either from
  the same source, or from another source with data from the same country and an
  overlapping period and no common `data_group`. Resolve it with `superseded_by`,
  `excluded_reason` or a common `data_group`.

## Status and versions

`status` says what this content is: `published` if it is a published version of the
card, the one named in `card_version` (major.minor, e.g. `1.1`), and `draft` if it is
not. A card that was never published has no `card_version`. Any change of the content
makes it a `draft` again; the published versions stay as they are.

Which versions exist, at which commit, and which of them are withdrawn is recorded in
the card's metadata record (`profile.episerveReleases`), not in this document. The
platform sets all of it. The validator cannot see changes; set the `review` of a
changed record back to `unchecked`.

## Example

`examples/invented-pathogen.json`. All its values are invented.
