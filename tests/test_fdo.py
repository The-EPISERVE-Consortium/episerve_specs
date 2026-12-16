import copy
import hashlib
import json
from importlib import resources

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from episerve_specs import detect_spec, load_schema, pathogen_card_qid, schema_url, validate
from episerve_specs.specs.fdo.checks import kind_of

EXAMPLES = resources.files("episerve_specs.specs.fdo").joinpath("examples")
NAMES = sorted(p.name for p in EXAMPLES.iterdir() if p.name.endswith(".json"))
KINDS = {"raw-dataset.json": "raw", "processed-dataset.json": "processed", "model-run.json": "run", "benchmark.json": "benchmark", "benchmark-draft.json": "benchmark",
         "pathogen-card.json": "card", "scenario-card.json": "scenario", "publication.json": "publication", "model.json": "model"}


def load(name):
    return json.loads(EXAMPLES.joinpath(name).read_text(encoding="utf-8"))


def errors(result):
    return [f"{i.path}: {i.message}" for i in result.errors]


def has(result, path, text, severity="error"):
    return any(i.path == path and text in i.message and i.severity == severity for i in result.issues)


@pytest.fixture
def model():
    return copy.deepcopy(load("model.json"))


@pytest.fixture
def raw():
    return copy.deepcopy(load("raw-dataset.json"))


@pytest.fixture
def processed():
    return copy.deepcopy(load("processed-dataset.json"))


@pytest.fixture
def run():
    return copy.deepcopy(load("model-run.json"))


@pytest.fixture
def benchmark():
    return copy.deepcopy(load("benchmark.json"))


@pytest.mark.parametrize("name", NAMES)
def test_examples_are_valid_without_warnings(name):
    result = validate(load(name))
    assert (result.spec, result.version) == ("fdo", "1")
    assert result.valid and not result.warnings, [str(i) for i in result.issues]


def test_there_is_an_example_of_every_kind():
    assert sorted(NAMES) == sorted(KINDS)
    assert {n: kind_of(load(n)) for n in NAMES} == KINDS


@pytest.mark.parametrize("as_object", [False, True])
@pytest.mark.parametrize("as_list", [False, True])
def test_conforms_to_names_the_spec(as_object, as_list):
    url = schema_url("fdo", "1")
    reference = {"@id": url} if as_object else url
    doc = load("raw-dataset.json") | {"conformsTo": [reference] if as_list else reference}
    result = validate(doc)
    assert result.valid and result.spec == "fdo"


def test_a_model_card_is_not_taken_for_an_fdo():
    assert validate(load("raw-dataset.json") | {"@type": "SoftwareApplication"}).spec is None


def test_a_model_record_without_conforms_to_is_detected(model):
    del model["conformsTo"]
    assert detect_spec(model) == ("fdo", "1")


# ── model ─────────────────────────────────────────────────────────────────────

def test_a_model_is_its_own_kind(model):
    assert kind_of(model) == "model"


def test_a_model_names_the_card_spec_on_its_card(model):
    component = model["kernel"]["fdo:hasComponent"][0]
    for change in ({"conformsTo": "https://api.episerve.zib.de/schemas/pathogen-card/v1.json"},
                   {"@id": "#model-card.json"}):
        broken = copy.deepcopy(model)
        broken["kernel"]["fdo:hasComponent"][0] = {**component, **change}
        assert any(i.path == "kernel/fdo:hasComponent" for i in validate(broken).errors), change


def test_a_model_card_component_needs_its_profile_entry_and_back(model):
    no_entry = copy.deepcopy(model)
    del no_entry["profile"]["episerveModelCard"]
    assert has(validate(no_entry), "profile", "episerveModelCard")
    no_component = copy.deepcopy(model)
    no_component["kernel"]["fdo:hasComponent"] = []
    assert any(i.path == "kernel/fdo:hasComponent" for i in validate(no_component).errors)


def test_a_model_without_a_card_is_valid_with_a_warning(model):
    model["kernel"]["fdo:hasComponent"] = []
    del model["profile"]["episerveModelCard"]
    result = validate(model)
    assert result.valid, errors(result)
    assert [i.path for i in result.warnings] == ["profile/episerveModelCard"]


def test_a_model_needs_its_image_and_the_software_type(model):
    broken = copy.deepcopy(model)
    broken["profile"]["url"] = ""
    assert not validate(broken).valid
    broken = copy.deepcopy(model)
    broken["kernel"]["digitalObjectType"] = "https://schema.org/Dataset"
    assert not validate(broken).valid


def test_only_a_model_is_software_and_only_a_model_may_have_no_component(raw):
    software = copy.deepcopy(raw)
    software["kernel"]["digitalObjectType"] = "https://schema.org/SoftwareApplication"
    assert not validate(software).valid
    empty = copy.deepcopy(raw)
    empty["kernel"]["fdo:hasComponent"] = []
    assert not validate(empty).valid


# ── envelope ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("key", ["@context", "@id", "kernel", "profile", "provenance"])
def test_required_keys(raw, key):
    del raw[key]
    assert f"'{key}' is a required property" in [i.message for i in validate(raw, spec="fdo").errors]


def test_identifiers_must_agree(raw):
    raw["profile"]["@id"] = "Q1"
    assert has(validate(raw), "@id", "the identifiers differ")


def test_digital_object_type_is_dataset(raw):
    raw["kernel"]["digitalObjectType"] = "https://schema.org/SoftwareApplication"
    assert any(i.path == "kernel/digitalObjectType" for i in validate(raw, spec="fdo").errors)


def test_qid_form(raw):
    raw["@id"] = raw["kernel"]["@id"] = raw["kernel"]["primaryIdentifier"] = raw["profile"]["@id"] = "not-a-qid"
    assert not validate(raw).valid


def test_a_component_needs_an_id_and_a_component_id(raw):
    del raw["kernel"]["fdo:hasComponent"][0]["componentId"]
    assert not validate(raw).valid


def test_duplicate_component_ids_are_an_error(raw):
    raw["kernel"]["fdo:hasComponent"].append(dict(raw["kernel"]["fdo:hasComponent"][0]))
    assert has(validate(raw), "kernel/fdo:hasComponent", "two components with @id")


def test_the_same_file_name_in_different_folders_is_a_warning(run):
    first = copy.deepcopy(run["kernel"]["fdo:hasComponent"][0])
    first["@id"] = "components/output/other/" + first["componentId"]
    run["kernel"]["fdo:hasComponent"].append(first)
    result = validate(run)
    assert result.valid and has(result, "kernel/fdo:hasComponent", "several components are named", "warning")


def test_a_component_without_media_type_is_a_warning(raw):
    del raw["kernel"]["fdo:hasComponent"][0]["mediaType"]
    result = validate(raw)
    assert result.valid and any("no mediaType" in i.message for i in result.warnings)


def test_extra_keys_are_allowed(processed):
    processed["provenance"]["scrape_query"] = "x"
    processed["profile"]["jev"] = {"a": 1}
    assert validate(processed).valid


def test_access_rights_values(processed):
    processed["profile"]["accessRights"] = "restricted"
    assert validate(processed).valid
    processed["profile"]["accessRights"] = "secret"
    assert not validate(processed).valid


# ── kinds ─────────────────────────────────────────────────────────────────────

def test_a_dataset_without_license_url_distribution_warns(raw):
    for key in ("license", "url", "distribution"):
        del raw["profile"][key]
    result = validate(raw)
    assert result.valid and {i.path for i in result.warnings} == {"profile/license", "profile/url", "profile/distribution"}


def test_a_dataset_needs_generation_provenance(raw):
    del raw["provenance"]["prov:generatedAtTime"]
    assert has(validate(raw), "provenance", "'prov:generatedAtTime' is a required property")


def test_generation_time_must_be_a_timestamp(raw):
    raw["provenance"]["prov:generatedAtTime"] = None
    assert has(validate(raw), "provenance/prov:generatedAtTime", "is not of type")


def test_published_schema_rejects_an_impossible_kernel_date(raw):
    raw["kernel"]["modified"] = "2026-02-30T00:00:00Z"
    validator = Draft202012Validator(load_schema("fdo", "1"), format_checker=FormatChecker())
    assert not validator.is_valid(raw)
    assert has(validate(raw), "kernel/modified", "is not a 'date-time'")


def test_a_processed_dataset_names_its_raw_source(processed):
    del processed["provenance"]["prov:wasDerivedFrom"]
    assert has(validate(processed), "provenance", "'prov:wasDerivedFrom' is a required property")


@pytest.mark.parametrize("shape", ["object", "list"])
def test_was_derived_from_may_be_one_entry_or_a_list(processed, shape):
    entry = processed["provenance"]["prov:wasDerivedFrom"]
    entry = entry[0] if isinstance(entry, list) else entry
    processed["provenance"]["prov:wasDerivedFrom"] = entry if shape == "object" else [entry, dict(entry)]
    assert validate(processed).valid


def test_was_derived_from_must_name_a_qid(processed):
    processed["provenance"]["prov:wasDerivedFrom"] = {"@id": "somewhere"}
    assert not validate(processed).valid


def test_a_processed_dataset_needs_at_least_one_source(processed):
    processed["provenance"]["prov:wasDerivedFrom"] = []
    assert has(validate(processed), "provenance/prov:wasDerivedFrom", "is not valid")


def test_a_run_needs_its_activity(run):
    del run["provenance"]["prov:endedAtTime"]
    del run["prov:wasGeneratedBy"]
    result = validate(run)
    assert has(result, "provenance", "'prov:endedAtTime' is a required property")
    assert has(result, "", "'prov:wasGeneratedBy' is a required property")


def test_the_run_activity_must_match_the_provenance_block(run):
    run["prov:wasGeneratedBy"] = {"@id": "#other"}
    assert has(validate(run), "prov:wasGeneratedBy", "names '#other'")


def test_every_input_of_a_run_has_an_id(run):
    run["provenance"]["prov:used"].append({"@type": "prov:Entity"})
    assert any("prov:used/" in i.path for i in validate(run).errors)


@pytest.mark.parametrize(("key", "value", "message"), [
    ("@type", "wrong", "'prov:Activity' was expected"),
    ("prov:used", None, "is not of type 'array'"),
    ("prov:startedAtTime", "2026-02-30T00:00:00Z", "is not a 'date-time'"),
    ("prov:endedAtTime", "2026-11-25T14:45:00", "is not a 'date-time'"),
])
def test_run_provenance_values_must_match_their_expected_types(run, key, value, message):
    run["provenance"][key] = value
    validator = Draft202012Validator(load_schema("fdo", "1"), format_checker=FormatChecker())
    assert not validator.is_valid(run)
    assert has(validate(run), f"provenance/{key}", message)


def test_a_run_can_have_no_inputs_and_use_a_timestamp_with_an_offset(run):
    run["provenance"]["prov:used"] = []
    run["provenance"]["prov:startedAtTime"] = "2026-09-02T19:27:17.125+02:00"
    assert validate(run).valid


@pytest.mark.parametrize("key", ["episerveBenchmark", "accessRights"])
def test_a_benchmark_requires_its_profile_fields(benchmark, key):
    del benchmark["profile"][key]
    assert has(validate(benchmark), "profile", f"'{key}' is a required property")


def test_a_benchmark_requires_identity_commit_and_file_metadata(benchmark):
    benchmark["profile"]["episerveBenchmark"] = {}
    result = validate(benchmark)
    for key in ("id", "data_commit", "files"):
        assert has(result, "profile/episerveBenchmark", f"'{key}' is a required property")


def test_a_benchmark_needs_input_reference_and_definition(benchmark):
    files = benchmark["profile"]["episerveBenchmark"]["files"]
    del files["reference"]
    del files["input"]["rows"]
    del files["definition"]
    result = validate(benchmark)
    assert has(result, "profile/episerveBenchmark/files", "'reference' is a required property")
    assert has(result, "profile/episerveBenchmark/files", "'definition' is a required property")
    assert has(result, "profile/episerveBenchmark/files/input", "'rows' is a required property")


def test_a_benchmark_definition_is_its_fixed_file(benchmark):
    benchmark["profile"]["episerveBenchmark"]["files"]["definition"]["component"] = "definition.json"
    assert has(validate(benchmark), "profile/episerveBenchmark/files/definition/component", "benchmark-definition.json")


def test_a_benchmark_lists_its_definition_component(benchmark):
    components = benchmark["kernel"]["fdo:hasComponent"]
    benchmark["kernel"]["fdo:hasComponent"] = [c for c in components if c["componentId"] != "benchmark-definition.json"]
    result = validate(benchmark)
    assert not result.valid
    assert any(i.path == "kernel/fdo:hasComponent" for i in result.errors), result.issues


@pytest.mark.parametrize("value", [None, "https://api.episerve.zib.de/schemas/pathogen-card/v1.json"])
def test_a_benchmark_definition_component_names_its_spec(benchmark, value):
    component = next(c for c in benchmark["kernel"]["fdo:hasComponent"] if c["componentId"] == "benchmark-definition.json")
    assert component["conformsTo"] == "https://api.episerve.zib.de/schemas/benchmark-definition/v1.json"
    if value is None:
        del component["conformsTo"]
    else:
        component["conformsTo"] = value
    result = validate(benchmark)
    assert any(i.path == "kernel/fdo:hasComponent" for i in result.errors), result.issues


def test_a_card_without_the_spec_on_its_component_is_an_error(card):
    del card["kernel"]["fdo:hasComponent"][0]["conformsTo"]
    result = validate(card)
    assert any(i.path == "kernel/fdo:hasComponent" for i in result.errors), errors(result)


def test_any_component_may_name_its_spec(raw):
    raw["kernel"]["fdo:hasComponent"][0]["conformsTo"] = "https://example.org/spec.json"
    assert validate(raw).valid


def test_the_benchmark_example_names_the_fdo_spec(benchmark):
    assert benchmark["conformsTo"] == "https://api.episerve.zib.de/schemas/fdo/v1.json"


def test_a_benchmark_lists_its_sources_by_qid(benchmark):
    benchmark["provenance"]["prov:wasDerivedFrom"] = ["Q1", {"@id": "Q2"}]
    assert validate(benchmark).valid
    benchmark["provenance"]["prov:wasDerivedFrom"].append("nonsense")
    result = validate(benchmark)
    assert [i.path for i in result.errors] == ["provenance/prov:wasDerivedFrom"]


def test_a_finalized_benchmark_should_be_immutable(benchmark):
    benchmark["kernel"]["immutable"] = False
    assert has(validate(benchmark), "kernel/immutable", "immutable", "warning")


def test_checks_cope_with_malformed_documents():
    for doc in ({"@type": "DigitalObject", "kernel": []}, {"@type": "DigitalObject", "kernel": {}, "provenance": 3, "profile": "x"}):
        assert validate(doc, spec="fdo").errors


# ── pathogen card ─────────────────────────────────────────────────────────────

@pytest.fixture
def card():
    return copy.deepcopy(load("pathogen-card.json"))


def test_a_card_needs_no_source_object(card):
    assert "prov:wasDerivedFrom" not in card["provenance"]
    assert validate(card).valid


def test_a_card_may_name_a_source_object(card):
    card["provenance"]["prov:wasDerivedFrom"] = {"@id": "Q1234567890123"}
    assert validate(card).valid


@pytest.mark.parametrize("key", ["prov:generatedAtTime", "prov:wasAttributedTo"])
def test_a_card_needs_generation_provenance(card, key):
    del card["provenance"][key]
    assert has(validate(card), "provenance", key)


@pytest.mark.parametrize("change", [
    {"@id": "components/other.json"}, {"componentId": "other.json"},
    {"conformsTo": "https://api.episerve.zib.de/schemas/model-card/v1.json"},
])
def test_a_card_needs_its_component(card, change):
    card["kernel"]["fdo:hasComponent"][0].update(change)
    result = validate(card)
    assert any(i.path == "kernel/fdo:hasComponent" for i in result.errors), errors(result)


def test_a_card_id_has_no_raw_suffix(card):
    for target in (card, card["kernel"], card["profile"]):
        target["@id"] = "Q1234567890123-raw"
    card["kernel"]["primaryIdentifier"] = "Q1234567890123-raw"
    result = validate(card)
    assert any(i.path == "@id" for i in result.errors), errors(result)


def test_a_card_without_licence_warns(card):
    del card["profile"]["license"]
    result = validate(card)
    assert result.valid
    assert has(result, "profile/license", "missing", "warning")


def test_other_additional_types_still_need_a_source(processed):
    del processed["provenance"]["prov:wasDerivedFrom"]
    processed["profile"]["additionalType"] = "pathogen"
    assert has(validate(processed), "provenance", "prov:wasDerivedFrom")


# ── pathogen card identifiers ─────────────────────────────────────────────────

def renamed(card, name, qid):
    card["profile"]["name"] = name
    for target in (card, card["kernel"], card["profile"]):
        target["@id"] = qid
    card["kernel"]["primaryIdentifier"] = qid
    return card


def test_the_card_qid_is_the_hash_of_its_name():
    # the formula of the model and dataset QIDs: SHA-256 modulo 10^13, zero-padded to 13 digits
    assert pathogen_card_qid("pathogen-card-influenza-a") == "Q0591625990785"
    digest = int(hashlib.sha256(b"x").hexdigest(), 16)
    assert pathogen_card_qid("x") == f"Q{digest % 10**13:013d}"


@pytest.mark.parametrize("name", ["", "   ", None, 5])
def test_a_card_qid_needs_a_name(name):
    with pytest.raises(ValueError):
        pathogen_card_qid(name)


def test_a_card_with_a_matching_qid_is_valid(card):
    assert validate(renamed(card, "pathogen-card-influenza-a", "Q0591625990785")).valid


@pytest.mark.parametrize("name,qid", [
    ("pathogen-card-influenza-a", "Q1796144224645"),
    ("pathogen-card-influenza-b", "Q0591625990785"),
    ("Pathogen-card-influenza-a", "Q0591625990785"),
])
def test_a_card_with_another_qid_is_an_error(card, name, qid):
    result = validate(renamed(card, name, qid))
    assert has(result, "@id", pathogen_card_qid(name)), errors(result)


@pytest.mark.parametrize("name", [None, 5, [], "", "\ud800"])
def test_a_broken_card_name_does_not_crash(card, name):
    card["profile"]["name"] = name
    validate(card, spec="fdo")


def test_other_objects_keep_their_qids(raw, processed, run, benchmark):
    for record in (raw, processed, run, benchmark):
        record["profile"]["name"] = "something-else"
        assert validate(record).valid


# Scenario cards (since 0.19.0)

@pytest.fixture
def scenario():
    return load("scenario-card.json")


def test_a_scenario_card_qid_follows_from_its_name(scenario):
    from episerve_specs import scenario_card_qid
    assert scenario_card_qid(scenario["profile"]["name"]) == scenario["@id"] == "Q2455992909918"


def test_a_scenario_card_with_another_qid_is_an_error(scenario):
    for target in (scenario, scenario["kernel"], scenario["profile"]):
        target["@id"] = "Q0000000000001"
    scenario["kernel"]["primaryIdentifier"] = "Q0000000000001"
    assert any("the QID of the scenario card" in i.message for i in validate(scenario).issues)


def test_a_scenario_card_is_named_after_its_scenario_id(scenario):
    from episerve_specs import scenario_card_qid
    name = "covid-delta"
    for target in (scenario, scenario["kernel"], scenario["profile"]):
        target["@id"] = scenario_card_qid(name)
    scenario["kernel"]["primaryIdentifier"] = scenario_card_qid(name)
    scenario["profile"]["name"] = name
    assert [(i.path, i.severity) for i in validate(scenario).issues] == [("profile/name", "error")]


def test_a_scenario_card_needs_its_component(scenario):
    scenario["kernel"]["fdo:hasComponent"][0]["@id"] = "components/pathogen-card.json"
    assert validate(scenario).errors


def test_a_pathogen_card_component_does_not_make_a_scenario_card(scenario):
    pathogen = load("pathogen-card.json")
    scenario["kernel"]["fdo:hasComponent"] = pathogen["kernel"]["fdo:hasComponent"]
    assert validate(scenario).errors


def test_a_scenario_card_without_licence_gives_a_warning(scenario):
    del scenario["profile"]["license"]
    result = validate(scenario)
    assert not result.errors
    assert [i.path for i in result.issues if i.severity == "warning"] == ["profile/license"]


# Publications (since 0.23.0)

@pytest.fixture
def publication():
    return load("publication.json")


def test_a_publication_qid_follows_from_its_name(publication):
    from episerve_specs import publication_qid
    assert publication_qid(publication["profile"]["name"]) == publication["@id"]


def test_a_publication_with_another_qid_is_an_error(publication):
    for target in (publication, publication["kernel"], publication["profile"]):
        target["@id"] = "Q0000000000001"
    publication["kernel"]["primaryIdentifier"] = "Q0000000000001"
    assert any("the QID of the publication" in i.message for i in validate(publication).issues)


def test_a_publication_is_named_after_its_id(publication):
    from episerve_specs import publication_qid
    name = "something-else"
    for target in (publication, publication["kernel"], publication["profile"]):
        target["@id"] = publication_qid(name)
    publication["kernel"]["primaryIdentifier"] = publication_qid(name)
    publication["profile"]["name"] = name
    assert ("profile/name", "error") in [(i.path, i.severity) for i in validate(publication).issues]


def test_a_publication_is_one_file_with_its_content_in_the_profile(publication):
    assert publication["kernel"]["fdo:hasComponent"] == []
    assert publication["profile"]["@type"] == "ScholarlyArticle"
    publication["kernel"]["fdo:hasComponent"] = [{"@id": "components/publication.json", "componentId": "publication.json",
                                                  "mediaType": "application/json"}]
    assert validate(publication).errors                      # the old layout is not valid any more


def test_a_publication_needs_title_authors_and_year(publication):
    for key in ("headline", "author", "datePublished"):
        broken = copy.deepcopy(publication)
        del broken["profile"][key]
        assert any(i.path == "profile" and key in i.message for i in validate(broken).errors), key


def test_the_content_of_a_publication_is_checked_like_its_record(publication):
    publication["profile"]["keywords"] = ["influenzaa"]
    publication["profile"]["datePublished"] = "2999"
    paths = [i.path for i in validate(publication).errors]
    assert "profile/keywords/0" in paths and "profile/publication/year" in paths
    publication["profile"]["datePublished"] = "2024"
    publication["profile"]["identifier"]["value"] = "10.1234/other"
    assert any("the id is" in i.message for i in validate(publication).errors)


def test_the_record_round_trips_through_the_profile(publication):
    from episerve_specs import apply_publication_record, publication_record
    record = publication_record(publication)
    assert record["publication"]["id"] == "10-0000-invented-1" and record["publication"]["year"] == 2024
    assert record["publication"]["authors"][1] == {"name": "Sample, S.", "orcid": "0000-0002-1825-0097"}
    assert record["publication"]["venue"] == "Journal of Invented Epidemiology" and record["keywords"] == ["influenza"]
    again = apply_publication_record(copy.deepcopy(publication), record)
    assert again["profile"] == publication["profile"]
    record["publication"].pop("abstract"); record["publication"]["venue"] = None
    assert "abstract" not in apply_publication_record(again, record)["profile"]
    assert "isPartOf" not in again["profile"]


def test_the_record_view_copes_with_garbage():
    from episerve_specs import publication_record
    for fdo in ({}, {"profile": None}, {"profile": {"author": [None, 3], "isPartOf": "x", "datePublished": 4}}):
        assert publication_record(fdo)["conformsTo"].endswith("publication/v1.json")


def test_a_dataset_can_cite_publications(processed):
    from episerve_specs import citation_dois, citation_qids, publication_qid
    processed["profile"]["citation"] = [{"@type": "ScholarlyArticle", "identifier": "10.1503/cmaj.091807"},
                                        {"identifier": "10.1016/S0140-6736(20)30183-5"}]
    assert validate(processed).issues == []
    assert citation_dois(processed["profile"]) == ["10.1503/cmaj.091807", "10.1016/S0140-6736(20)30183-5"]
    assert citation_qids(processed["profile"]) == [
        publication_qid("publication-10-1503-cmaj-091807"), publication_qid("publication-10-1016-s0140-6736-20-30183-5")]


def test_a_malformed_citation_is_an_error(processed):
    for bad in ([{"identifier": "https://doi.org/10.1503/x"}], [{"identifier": ""}], [{"name": "x"}], "10.1503/x"):
        processed["profile"]["citation"] = bad
        assert validate(processed).errors, bad


def test_a_doi_cited_twice_is_a_warning_and_one_qid(processed):
    from episerve_specs import citation_qids
    processed["profile"]["citation"] = [{"identifier": "10.1503/CMAJ.091807"}, {"identifier": "10.1503/cmaj.091807"}]
    assert has(validate(processed), "profile/citation/1", "cited twice", "warning")
    assert len(citation_qids(processed["profile"])) == 1


def test_a_publication_has_no_citation(publication):
    publication["profile"]["citation"] = [{"identifier": "10.1503/cmaj.091807"}]
    assert has(validate(publication), "profile/citation", "a publication has no citation")


def test_citation_helpers_cope_with_garbage():
    from episerve_specs import citation_dois, citation_qids
    for profile in (None, {}, {"citation": None}, {"citation": [None, 3, {"identifier": 4}, {"identifier": "nope"}]}):
        assert citation_dois(profile) in ([], ["nope"]) and citation_qids(profile) == []


# Benchmark status


@pytest.fixture
def draft_benchmark():
    return copy.deepcopy(load("benchmark-draft.json"))


def test_a_draft_benchmark_needs_no_id_commit_or_data_files(draft_benchmark):
    assert set(draft_benchmark["profile"]["episerveBenchmark"]) == {"status", "name", "description", "owner"}
    assert draft_benchmark["kernel"]["immutable"] is False
    assert [c["componentId"] for c in draft_benchmark["kernel"]["fdo:hasComponent"]] == ["benchmark-definition.json"]
    result = validate(draft_benchmark)
    assert result.issues == [], [str(i) for i in result.issues]


@pytest.mark.parametrize("key", ["name", "description", "owner"])
def test_a_draft_benchmark_requires_its_profile_keys(draft_benchmark, key):
    del draft_benchmark["profile"]["episerveBenchmark"][key]
    assert has(validate(draft_benchmark), "profile/episerveBenchmark", f"'{key}' is a required property")


def test_a_draft_benchmark_lists_its_definition_component(draft_benchmark):
    draft_benchmark["kernel"]["fdo:hasComponent"] = [{"@id": "#x.json", "componentId": "x.json", "mediaType": "application/json"}]
    assert not validate(draft_benchmark).valid


@pytest.mark.parametrize("status", [None, "final", "retired"])
def test_a_benchmark_that_is_no_draft_requires_identity_commit_and_files(draft_benchmark, status):
    metadata = draft_benchmark["profile"]["episerveBenchmark"]
    if status is None:
        del metadata["status"]
    else:
        metadata["status"] = status
    result = validate(draft_benchmark)
    for key in ("id", "data_commit", "files"):
        assert has(result, "profile/episerveBenchmark", f"'{key}' is a required property")
    assert has(result, "kernel/immutable", "immutable", "warning")


@pytest.mark.parametrize("status", ["final", "retired"])
def test_a_final_or_retired_benchmark_may_carry_its_description_and_owner(benchmark, status):
    benchmark["profile"]["episerveBenchmark"].update(
        status=status, name="AMELAG", description="8 weeks", owner="episerve_user_16",
        retired_at="2026-12-16T09:30:00Z" if status == "retired" else None)
    assert validate(benchmark).issues == []
    benchmark["kernel"]["immutable"] = False
    assert has(validate(benchmark), "kernel/immutable", "immutable", "warning")


@pytest.mark.parametrize("status", ["finalized", "Draft", "", None, 1])
def test_another_benchmark_status_is_an_error(benchmark, status):
    benchmark["profile"]["episerveBenchmark"]["status"] = status
    result = validate(benchmark)
    assert [i.path for i in result.errors] == ["profile/episerveBenchmark/status"], errors(result)
