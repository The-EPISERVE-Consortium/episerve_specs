import copy
import json
from importlib import resources

import pytest

from episerve_specs import available_specs, check_scenario_pathogen_card, load_schema, schema_url, validate

URL = schema_url("scenario-card", "1")
EXAMPLES = resources.files("episerve_specs.specs.scenario_card").joinpath("examples")
NAMES = sorted(p.name for p in EXAMPLES.iterdir() if p.name.endswith(".json"))


def load(name):
    return json.loads(EXAMPLES.joinpath(name).read_text(encoding="utf-8"))


@pytest.fixture
def pinned():
    return load("covid-delta-homogeneous-1m.json")


@pytest.fixture
def vaccinated():
    return load("berlin-omicron-2022-08.json")


@pytest.fixture
def free(vaccinated):
    """The same card without the vaccination block, which has its own tests."""
    del vaccinated["population"]["vaccination"]
    return vaccinated


def issues(doc, severity="error"):
    return [(i.path, i.message) for i in validate(doc).issues if i.severity == severity]


def paths(doc, severity="error"):
    return [p for p, _ in issues(doc, severity)]


def manual(**changes):
    value = {"type": "manual", "unit": "days", "summary": {"mean": 5.0}, "source": "Assumption."}
    value.update(changes)
    return {k: v for k, v in value.items() if v is not ...}


def test_the_spec_is_registered():
    assert available_specs()["scenario-card"] == ["1"]
    assert load_schema("scenario-card", "1")["$id"] == URL


@pytest.mark.parametrize("name", NAMES)
def test_examples_are_valid_without_warnings(name):
    result = validate(load(name))
    assert result.spec == "scenario-card"
    assert result.issues == []


def test_summary_and_distribution_are_those_of_the_pathogen_card():
    scenario, pathogen = load_schema("scenario-card", "1"), load_schema("pathogen-card", "1")
    for name in ("summary", "distribution"):
        assert scenario["$defs"][name] == pathogen["$defs"][name]


def test_parameter_names_are_those_of_the_pathogen_card():
    scenario, pathogen = load_schema("scenario-card", "1"), load_schema("pathogen-card", "1")
    names = scenario["properties"]["pathogen"]["properties"]["parameters"]["propertyNames"]["enum"]
    assert names == pathogen["$defs"]["record"]["properties"]["parameter"]["enum"]


# Scenario

@pytest.mark.parametrize("key", ["id", "name", "description", "start_date", "assumptions"])
def test_scenario_keys_are_required(pinned, key):
    del pinned["scenario"][key]
    assert "scenario" in paths(pinned)


def test_at_least_one_assumption(pinned):
    pinned["scenario"]["assumptions"] = []
    assert paths(pinned) == ["scenario/assumptions"]


@pytest.mark.parametrize("bad", ["Covid Delta", "covid_delta", "-covid", "covid--delta"])
def test_the_id_is_lower_case_words_and_hyphens(pinned, bad):
    pinned["scenario"]["id"] = bad
    assert paths(pinned) == ["scenario/id"]


def test_an_unknown_purpose_is_an_error(pinned):
    pinned["scenario"]["purpose"] = "curiosity"
    assert paths(pinned) == ["scenario/purpose"]


def test_a_data_cutoff_after_the_start_is_a_warning(free):
    free["scenario"]["data_cutoff"] = "2022-08-02"
    assert paths(free) == []
    assert paths(free, "warning") == ["scenario/data_cutoff"]


@pytest.mark.parametrize("scheme,code,ok", [
    ("ags", "11000000", True), ("ags", "11", True), ("ags", "1100A", False),
    ("nuts", "DE300", True), ("nuts", "de300", False),
    ("iso3166", "DE", True), ("iso3166", "DE-BE", True), ("iso3166", "Germany", False),
])
def test_a_location_code_fits_its_scheme(free, scheme, code, ok):
    free["scenario"]["location"] = {"scheme": scheme, "code": code}
    assert paths(free) == ([] if ok else ["scenario/location/code"])


def test_an_unknown_location_scheme_is_an_error(free):
    free["scenario"]["location"]["scheme"] = "zip"
    assert paths(free) == ["scenario/location/scheme"]


# Pathogen

@pytest.mark.parametrize("key,value", [("name", "SARS-CoV-2"), ("ncbi_taxon", "2697049"), ("disease_icd11", "RA01")])
def test_a_card_names_the_pathogen(pinned, key, value):
    pinned["pathogen"][key] = value
    assert paths(pinned) == [f"pathogen/{key}"]


def test_without_a_card_a_name_is_required(free):
    del free["pathogen"]["name"]
    assert paths(free) == ["pathogen/name"]


def test_a_subtype_needs_a_card(free):
    free["pathogen"]["subtype"] = "ba5"
    assert paths(free) == ["pathogen/subtype"]


def test_a_record_needs_a_card(free):
    free["pathogen"]["parameters"]["latent_period"] = {"type": "record", "record": "ev-0001"}
    assert paths(free) == ["pathogen/parameters/latent_period/record"]


@pytest.mark.parametrize("key", ["qid", "commit", "sha256"])
def test_the_card_is_pinned_by_qid_commit_and_checksum(pinned, key):
    del pinned["pathogen"]["card"][key]
    assert paths(pinned) == ["pathogen/card"]


def test_a_commit_is_a_lakefs_commit_id(pinned):
    pinned["pathogen"]["card"]["commit"] = "main"
    assert paths(pinned) == ["pathogen/card/commit"]


def test_an_unknown_parameter_is_an_error(pinned):
    pinned["pathogen"]["parameters"]["contact_rate"] = manual()
    assert paths(pinned) == ["pathogen/parameters"]


@pytest.mark.parametrize("value", [
    {"type": "record"},
    {"type": "record", "record": "ev-0001", "unit": "days"},
    {"type": "estimate", "record": "ev-0001"},
    manual(source=...),
    manual(unit=...),
    manual(statistic="mean"),
])
def test_a_value_is_a_record_or_set_by_hand(pinned, value):
    pinned["pathogen"]["parameters"]["latent_period"] = value
    assert paths(pinned) == ["pathogen/parameters/latent_period"]


def test_a_value_set_by_hand_needs_a_value(pinned):
    pinned["pathogen"]["parameters"]["latent_period"] = manual(summary=...)
    assert paths(pinned) == ["pathogen/parameters/latent_period"]


def test_a_value_set_by_hand_has_a_fitting_unit(pinned):
    pinned["pathogen"]["parameters"]["latent_period"] = manual(unit="%")
    assert paths(pinned) == ["pathogen/parameters/latent_period/unit"]


def test_a_reproduction_number_set_by_hand_needs_its_type(free):
    del free["pathogen"]["parameters"]["reproduction_number"]["reproduction_type"]
    assert paths(free) == ["pathogen/parameters/reproduction_number/reproduction_type"]


def test_only_a_reproduction_number_has_a_type(pinned):
    pinned["pathogen"]["parameters"]["latent_period"] = manual(reproduction_type="basic")
    assert paths(pinned) == ["pathogen/parameters/latent_period/reproduction_type"]


def test_a_distribution_set_by_hand_is_checked_like_a_record(free):
    distribution = free["pathogen"]["parameters"]["latent_period"]["distribution"]
    del distribution["derivation"]
    distribution["parameters"]["scale"] = -1
    assert sorted(paths(free)) == [
        "pathogen/parameters/latent_period/distribution/derivation",
        "pathogen/parameters/latent_period/distribution/parameters/scale",
    ]


def test_a_mean_far_from_its_distribution_is_a_warning(free):
    free["pathogen"]["parameters"]["latent_period"]["summary"]["mean"] = 5.0
    assert paths(free) == []
    assert paths(free, "warning") == ["pathogen/parameters/latent_period/summary/mean"]


def test_reversed_uncertainty_limits_are_an_error(free):
    free["pathogen"]["parameters"]["reproduction_number"]["summary"]["uncertainty"][0]["limits"] = [10.0, 6.0]
    assert paths(free) == ["pathogen/parameters/reproduction_number/summary/uncertainty/0/limits"]


# Population

def test_count_and_initial_are_required(pinned):
    population = copy.deepcopy(pinned["population"])
    del pinned["population"]["count"]
    assert paths(pinned) == ["population"]
    pinned["population"] = population
    del pinned["population"]["initial"]
    assert paths(pinned) == ["population"]


def test_susceptible_is_not_given(pinned):
    pinned["population"]["initial"]["susceptible"] = 0.99995
    assert paths(pinned) == ["population/initial"]


def test_someone_must_be_infected(pinned):
    pinned["population"]["initial"] = {"exposed": 0, "infectious": 0.0}
    assert paths(pinned) == ["population/initial"]


def test_fractions_of_the_population_sum_to_at_most_one(pinned):
    pinned["population"]["initial"] = {"exposed": 0.6, "recovered": 0.5}
    assert paths(pinned) == ["population/initial"]


def test_protection_is_optional_and_in_the_examples(pinned, free):
    assert "protection" not in pinned["population"]
    assert paths(free) == [] and "protection" in free["population"]


def test_protection_per_age_group(free):
    free["population"]["protection"] = {"infection": [0.1, 0.2, 0.3, 0.4]}
    assert paths(free) == []


def test_protection_one_number_without_age_groups(pinned):
    pinned["population"]["protection"] = {"infection": 0.2, "severe_disease": 0.8}
    assert paths(pinned) == []


def test_protection_follows_the_age_groups(free, pinned):
    free["population"]["protection"]["infection"] = [0.1, 0.2]
    assert paths(free) == ["population/protection/infection"]
    free["population"]["protection"]["infection"] = 0.2
    assert paths(free) == ["population/protection/infection"]
    pinned["population"]["protection"] = {"severe_disease": [0.5]}
    assert paths(pinned) == ["population/protection/severe_disease"]


def test_protection_is_a_fraction_with_known_keys(pinned):
    pinned["population"]["protection"] = {"infection": 1.2}
    assert paths(pinned)
    pinned["population"]["protection"] = {"waning": 0.1}
    assert paths(pinned)
    pinned["population"]["protection"] = {}
    assert paths(pinned)


def test_age_groups_start_at_zero(free):
    free["population"]["age_groups"][0] = 1
    assert paths(free) == ["population/age_groups/0"]


def test_age_groups_increase(free):
    free["population"]["age_groups"] = [0, 18, 5, 65]
    assert paths(free) == ["population/age_groups"]


def test_shares_without_groups_are_an_error(free):
    del free["population"]["age_groups"]
    assert "population/age_groups" in paths(free)


def test_groups_without_shares_are_an_error(free):
    del free["population"]["age_shares"]
    assert paths(free) == ["population/age_shares"]


def test_one_share_per_group(free):
    free["population"]["age_shares"] = [0.5, 0.5]
    assert paths(free) == ["population/age_shares"]


def test_shares_sum_to_one(free):
    free["population"]["age_shares"][0] = 0.1
    assert paths(free) == ["population/age_shares"]


def test_with_age_groups_one_fraction_per_group(free):
    free["population"]["initial"]["exposed"] = [0.00001, 0.00002]
    assert paths(free) == ["population/initial/exposed"]


def test_with_age_groups_a_single_number_is_an_error(free):
    free["population"]["initial"]["exposed"] = 0.00001
    assert paths(free) == ["population/initial/exposed"]


def test_without_age_groups_a_list_is_an_error(pinned):
    pinned["population"]["initial"]["exposed"] = [0.00002]
    assert paths(pinned) == ["population/initial/exposed"]


def test_fractions_of_one_age_group_sum_to_at_most_one(free):
    free["population"]["initial"]["recovered"][2] = 0.99999
    assert [m for _, m in issues(free)] == ["the fractions of age group 2 (18+) sum to 1.00004, more than 1"]


# Against the pinned pathogen card

def pathogen_card(**changes):
    card = {
        "card": {"card_version": "0.3.0", "status": "draft"},
        "subtypes": [{"id": "delta", "name": "Delta"}, {"id": "omicron", "name": "Omicron"}],
        "records": [
            {"id": "ev-0126", "parameter": "reproduction_number", "subtype": "delta"},
            {"id": "ev-0122", "parameter": "latent_period", "subtype": None},
            {"id": "ev-0134", "parameter": "reproduction_number", "subtype": "omicron"},
            {"id": "ev-0001", "parameter": "latent_period", "subtype": "delta", "excluded_reason": "Duplicate."},
            {"id": "ev-0002", "parameter": "latent_period", "subtype": "delta", "superseded_by": "ev-0122"},
        ],
    }
    card.update(changes)
    return card


def pinned_paths(scenario, card, severity="error"):
    return [i.path for i in check_scenario_pathogen_card(scenario, card) if i.severity == severity]


def test_records_of_the_card_fit(pinned):
    assert check_scenario_pathogen_card(pinned, pathogen_card()) == []


def test_a_record_must_be_in_the_card(pinned):
    pinned["pathogen"]["parameters"]["latent_period"]["record"] = "ev-9999"
    assert pinned_paths(pinned, pathogen_card()) == ["pathogen/parameters/latent_period/record"]


def test_a_record_must_be_about_the_parameter(pinned):
    pinned["pathogen"]["parameters"]["latent_period"]["record"] = "ev-0126"
    assert pinned_paths(pinned, pathogen_card()) == ["pathogen/parameters/latent_period/record"]


def test_a_record_must_be_of_the_subtype(pinned):
    pinned["pathogen"]["parameters"]["reproduction_number"]["record"] = "ev-0134"
    assert pinned_paths(pinned, pathogen_card()) == ["pathogen/parameters/reproduction_number/record"]


def test_the_subtype_must_be_in_the_card(pinned):
    pinned["pathogen"]["subtype"] = "gamma"
    assert "pathogen/subtype" in pinned_paths(pinned, pathogen_card())


@pytest.mark.parametrize("record", ["ev-0001", "ev-0002"])
def test_a_record_set_aside_is_a_warning(pinned, record):
    pinned["pathogen"]["parameters"]["latent_period"]["record"] = record
    assert pinned_paths(pinned, pathogen_card()) == []
    assert pinned_paths(pinned, pathogen_card(), "warning") == ["pathogen/parameters/latent_period/record"]


def test_a_published_scenario_pinning_a_draft_card_is_a_warning(pinned):
    pinned["card"]["status"] = "published"
    assert pinned_paths(pinned, pathogen_card(), "warning") == ["pathogen/card"]
    published = pathogen_card(card={"card_version": "1.0.0", "status": "published"})
    assert pinned_paths(pinned, published, "warning") == []


def test_vaccination_is_optional_and_in_the_free_example(pinned, vaccinated):
    assert "vaccination" not in pinned["population"]
    assert "vaccination" in vaccinated["population"]
    assert issues(vaccinated, "warning") == []


def test_protection_is_derived_from_the_vaccination(vaccinated):
    from episerve_specs.specs.scenario_card.checks import derived_protection

    derived = derived_protection(vaccinated["population"])
    assert derived["infection"] == pytest.approx(vaccinated["population"]["protection"]["infection"])
    assert derived["severe_disease"] == pytest.approx(vaccinated["population"]["protection"]["severe_disease"])


def test_protection_far_from_the_vaccination_is_a_warning(vaccinated):
    vaccinated["population"]["protection"]["infection"][3] = 0.5
    assert paths(vaccinated) == []
    assert paths(vaccinated, "warning") == ["population/protection/infection"]
    vaccinated["population"]["protection"]["infection"][3] = 0.135
    assert issues(vaccinated, "warning") == []


def test_vaccination_without_protection_is_fine(vaccinated):
    del vaccinated["population"]["protection"]
    assert paths(vaccinated) == [] and issues(vaccinated, "warning") == []


def test_vaccination_one_number_without_age_groups(pinned):
    pinned["population"]["vaccination"] = {"status": [
        {"name": "booster", "coverage": 0.4, "effectiveness": {"severe_disease": 0.8}}]}
    assert paths(pinned) == []


def test_vaccination_follows_the_age_groups(vaccinated):
    vaccinated["population"]["vaccination"]["status"][0]["coverage"] = [0.1, 0.2]
    assert paths(vaccinated) == ["population/vaccination/status/0/coverage"]
    vaccinated = load("berlin-omicron-2022-08.json")
    vaccinated["population"]["vaccination"]["status"][1]["effectiveness"]["infection"] = 0.3
    del vaccinated["population"]["age_groups"], vaccinated["population"]["age_shares"]
    assert paths(vaccinated)


def test_vaccination_coverage_sums_to_at_most_one(vaccinated):
    vaccinated["population"]["vaccination"]["status"][1]["coverage"] = [0, 0.8, 0.2, 0.2]
    assert paths(vaccinated) == ["population/vaccination/status"]  # only age group 1: 0.3 + 0.8


def test_vaccination_names_are_unique_and_keys_known(vaccinated):
    vaccinated["population"]["vaccination"]["status"][1]["name"] = "two_doses"
    assert paths(vaccinated) == ["population/vaccination/status/1/name"]
    vaccinated = load("berlin-omicron-2022-08.json")
    vaccinated["population"]["vaccination"]["status"][0]["waning"] = 0.1
    assert paths(vaccinated)
    vaccinated = load("berlin-omicron-2022-08.json")
    vaccinated["population"]["vaccination"]["status"] = []
    assert paths(vaccinated)


def test_a_kind_is_derived_only_if_every_level_gives_it(vaccinated):
    from episerve_specs.specs.scenario_card.checks import derived_protection

    del vaccinated["population"]["vaccination"]["status"][1]["effectiveness"]["infection"]
    assert set(derived_protection(vaccinated["population"])) == {"severe_disease"}


def fdo_with(*components):
    return {"kernel": {"fdo:hasComponent": list(components)}}


PDF = {"@id": "components/scenario-description.pdf", "componentId": "scenario-description.pdf", "mediaType": "application/pdf"}


def test_document_is_optional_and_named_after_the_fixed_file(pinned):
    assert "document" not in pinned["scenario"]
    pinned["scenario"]["document"] = {"component": "scenario-description.pdf", "title": "Scenario report"}
    assert paths(pinned) == []
    pinned["scenario"]["document"] = {"component": "other.pdf"}
    assert paths(pinned)
    pinned["scenario"]["document"] = {"component": "scenario-description.pdf", "link": "x"}
    assert paths(pinned)
    pinned["scenario"]["document"] = {}
    assert paths(pinned)


def test_document_and_metadata_record_agree(pinned):
    from episerve_specs import check_scenario_document

    assert check_scenario_document(pinned, fdo_with()) == []
    pinned["scenario"]["document"] = {"component": "scenario-description.pdf"}
    assert check_scenario_document(pinned, fdo_with(PDF)) == []
    assert [i.path for i in check_scenario_document(pinned, fdo_with())] == ["scenario/document"]


def test_a_pdf_component_the_card_does_not_name_is_an_error(pinned):
    from episerve_specs import check_scenario_document

    assert [i.path for i in check_scenario_document(pinned, fdo_with(PDF))] == ["scenario/document"]


def test_the_pdf_component_has_its_id_and_media_type(pinned):
    from episerve_specs import check_scenario_document

    pinned["scenario"]["document"] = {"component": "scenario-description.pdf"}
    wrong = {**PDF, "mediaType": "text/plain", "@id": "#scenario-description.pdf"}
    assert [i.path for i in check_scenario_document(pinned, fdo_with(wrong))] == ["kernel/fdo:hasComponent"] * 2


@pytest.mark.parametrize("header", [
    {"status": "draft"}, {"status": "draft", "card_version": "1.1"}, {"status": "published", "card_version": "2.0"},
])
def test_accepted_card_headers(pinned, header):
    pinned["card"] = header
    assert validate(pinned, spec="scenario-card").valid


def test_a_published_scenario_names_its_version(pinned):
    pinned["card"] = {"status": "published"}
    assert not validate(pinned, spec="scenario-card").valid


def test_a_pin_may_name_the_version_of_the_card(pinned):
    pinned["pathogen"]["card"]["version"] = "1.1"
    assert validate(pinned, spec="scenario-card").valid
    pinned["pathogen"]["card"]["version"] = "latest"
    assert not validate(pinned, spec="scenario-card").valid
