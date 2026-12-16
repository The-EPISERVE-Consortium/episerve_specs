# Scenario card, version 1

**Status:** draft

A scenario card describes the world at the start of a simulation (t₀): which
pathogen with which parameter values, which population and which initial state.
It says nothing about how long to run, how many replicates or what to output;
those come from the run request and the model card. It is written by hand as
`components/scenario-card.json` of a scenario card object, whose metadata record
follows the [`fdo`](../fdo/README.md) spec.

The schema is at `https://api.episerve.zib.de/schemas/scenario-card/v1.json`; a
card names it in `conformsTo`. Check a card with
`episerve-validate scenario-card.json`.

Optional values may be left out or set to `null`. Any other key is an error, so
that typos do not pass unnoticed.

A scenario card is an exact starting state for mechanistic models. It is not a set
of assumptions in prose for models calibrated to data, as scenario modelling hubs
use them.

## Card

| Key | Content | Required |
|---|---|---|
| `conformsTo` | the schema URL | yes |
| `card` | `status` (`draft` or `published`), and `card_version` (e.g. `1.1`; required when `published`) | yes |
| `scenario` | what the scenario is (below) | yes |
| `pathogen` | the pathogen and its parameter values (below) | yes |
| `population` | size and initial state (below) | yes |

## Scenario

| Key | Content | Required |
|---|---|---|
| `id` | lower case letters, digits and hyphens; never changes, as the QID is derived from it | yes |
| `name`, `description` | text | yes |
| `start_date` | the date of t₀, day 0 of a run | yes |
| `assumptions` | at least one plain sentence that says how results may be read, e.g. "No change in policy or behaviour after the start" | yes |
| `data_cutoff` | the date of the data the values are derived from; the initial state usually lags it | no |
| `purpose` | `decision_making`, `sensitivity_analysis`, `situational_awareness`, `horizon_scanning`, `forecasting` or `value_of_information` (after Runge et al., Epidemics 2024) | no |
| `location` | `scheme`, `code`, `name`: `ags` (German regional key, 2 to 12 digits), `nuts` (EU region, e.g. `DE300`) or `iso3166` (country or subdivision, e.g. `DE` or `DE-BE`) | no |
| `notes` | free text | no |
| `document` | a PDF with a human readable description of the scenario: `component` (always `scenario-description.pdf`) and an optional `title`. See below | no |

### Document

A scenario card can carry a PDF with a text about the scenario, written elsewhere, for example the report the
scenario comes from. The file lies in the folder of the card, `components/scenario-description.pdf` (one file per
card, always this name), and the metadata record lists it as a component with `@id`
`components/scenario-description.pdf` and `mediaType` `application/pdf`. `scenario.document` is the link from the
card to it. The check `check_scenario_document(card, fdo)` (`episerve_specs.check_scenario_document`) finds a
document that only one of the two names.

The document is informal. It is not pinned by a checksum and is not compared with the card: the card is what
a model run uses, the PDF is for people. It can drift away from the card; the author is responsible for keeping
the two in step. Each version of the card has the PDF it had then.

## Pathogen

The pathogen is either a pathogen card, pinned to one commit, or named in the scenario.

| Key | With `card` | Without `card` |
|---|---|---|
| `card` | `qid`, `commit` (the lakeFS commit of `pathogen-cards` that holds the card), `sha256` of `components/pathogen-card.json` at that commit and, for a published version of the card, its `version` (e.g. `1.1`) | – |
| `subtype` | optional: the `id` of a subtype of the card | not allowed |
| `name` | not allowed: the card names the pathogen | required |
| `ncbi_taxon`, `disease_icd11` | not allowed | optional |
| `parameters` | records or values set by hand | values set by hand |

The card is pinned by commit and checksum, not by `card_version`: the commit cannot
change, the version is a label inside the file. A scenario does not follow updates
of the card; newer estimates mean a new version of the scenario.

`parameters` maps pathogen card parameters (`reproduction_number`, `latent_period`,
… as in the [pathogen card](../pathogen_card/README.md)) to one of two kinds of value:

| `type` | Keys | Meaning |
|---|---|---|
| `record` | `record` | a record of the pinned card, with the same `parameter` |
| `manual` | `unit`, `summary` and/or `distribution`, `source`; `reproduction_type` for a `reproduction_number` | a value set by hand; `summary` and `distribution` are those of the pathogen card, and `source` says where it comes from (a citation, or "assumption" with a reason) |

Uncertainty in `summary` or `distribution` is kept with the value.

## Population

| Key | Content | Required |
|---|---|---|
| `count` | number of people, at least 1 | yes |
| `age_groups` | lower bounds of the age groups in years, ascending, starting at 0; the last group is open-ended, e.g. `[0, 5, 18, 65]` | no |
| `age_shares` | with `age_groups`: the share of the population in each group, summing to 1 | with `age_groups` |
| `initial` | for each state other than susceptible (`exposed`, `infectious`, `recovered`, `hospitalised`, `dead`): the fraction in that state. One number without `age_groups`; with them a list of one fraction per group, of that group | yes |
| `protection` | partial protection of those still susceptible at t₀, from vaccination and past infection together: `infection` (reduction in the risk of infection) and `severe_disease` (reduction in the risk of severe disease, i.e. hospitalisation, once infected). Each is a fraction from 0 to 1: one number without `age_groups`, with them one per group. Both optional | no |
| `vaccination` | vaccination coverage and effectiveness at t₀, see below | no |

Susceptible is what remains. `protection` does not move anyone to another state: it says how well the susceptible
are protected, as a vaccine effectiveness does. People in `recovered` are fully immune and are not counted again.
A value of 0.9 means the risk is 90% lower than for someone without any immunity. Without `protection`, all susceptible
people are unprotected. The average over the group is meant; how a model turns it into a susceptibility multiplier
is the model's business. Persons per age group and state are
`count × share × fraction`, rounded by largest remainder so that they add up to
`count`.

### Vaccination

`vaccination` records where a `protection` comes from. `status` lists the levels, each person counted once at the
highest level reached; unvaccinated is what remains.

| Key | Content | Required |
|---|---|---|
| `as_of` | the date the coverage refers to | no |
| `source` | where coverage and effectiveness come from | no |
| `status[].name` | the level, e.g. `one_dose`, `two_doses`, `booster`; unique | yes |
| `status[].vaccine` | the vaccine or vaccines, free text | no |
| `status[].coverage` | the share of the population whose highest level is this one: one number without `age_groups`, with them one per group | yes |
| `status[].effectiveness` | `infection` and/or `severe_disease`: the reduction in risk at this level, 0 to 1. One number (also with `age_groups`, then it holds for every group) or one per group | yes |

The coverage of all levels adds up to at most 1 in every age group. The protection that follows is the sum of
coverage × effectiveness over the levels, per age group; a kind is derived only if every level gives it
(`episerve_specs.specs.scenario_card.checks.derived_protection`). Without `protection`, a model or tool may use
the derived values. With both, a difference of more than 0.01 is a warning: a hand-set `protection` may be intended,
for example after adjusting for past infection. The sum uses the coverage of the whole population and ignores that
some of the vaccinated were infected before and are no longer susceptible.

```json
"population": {
  "count": 1000000,
  "initial": { "exposed": 0.00002, "infectious": 0.00003 }
}
```

## Errors

Beyond the schema (types, allowed values, unknown keys):

- a card together with `name`, `ncbi_taxon` or `disease_icd11`; neither card nor
  `name`; a `subtype` without a card; a `record` without a card
- for a value set by hand, the checks of a pathogen card record: the unit fits the
  parameter, there is a value, `reproduction_type` is given for a reproduction
  number and only there, numbers are finite and in range, and distribution
  parameters are complete, positive and have a `derivation`
- a location code that does not fit its scheme
- age groups that do not start at 0 or do not increase; `age_groups` without
  `age_shares` or the other way round, or of different length; shares that do not
  sum to 1
- an `initial` list without age groups, a number with them, or a list of the wrong
  length; fractions of one age group (or of the population) that sum to more than 1;
  no one in a state other than susceptible

## Warnings

- `data_cutoff` after `start_date`
- for a value set by hand: a mean or median that differs by more than 10% from the
  value its distribution implies

## Checks against the pinned pathogen card

`check_pathogen_card(scenario, card)` takes the card's document, found at the pinned
commit with the pinned checksum (the catalog sync does this), and reports:

| Check | Severity |
|---|---|
| a record that is not in the card, or is about another parameter | error |
| a `subtype` that is not a subtype of the card | error |
| a record of another subtype than `subtype` (records without subtype fit any) | error |
| a record that is excluded or superseded | warning |
| a published scenario that pins a draft card | warning |

## Status and versions

`status` says what this content is: `published` if it is a published version of the
scenario, the one named in `card_version` (major.minor, e.g. `1.1`), and `draft` if it
is not. Any change of the content makes it a `draft` again; the published versions stay
as they are and are listed in the card's metadata record (`profile.episerveReleases`).

A draft may pin any commit of a pathogen card. The platform publishes a scenario only
if its pin names a published, not withdrawn version of the pathogen card
(`version`, `commit` and `sha256` of that version).

## Examples

- `examples/covid-delta-homogeneous-1m.json`: the SARS-CoV-2 card, subtype Delta,
  two records and one value set by hand, one million people without age groups.
- `examples/berlin-omicron-2022-08.json`: invented; no card, values set by hand,
  Berlin by age group with immunity from earlier waves.
