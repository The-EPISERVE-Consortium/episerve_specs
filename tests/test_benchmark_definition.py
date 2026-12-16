import copy
import json
from importlib import resources

import pytest

from episerve_specs import available_specs, detect_spec, schema_url, validate
from episerve_specs.specs.benchmark_definition import covariate_columns

URL = schema_url("benchmark-definition", "1")
EXAMPLES = resources.files("episerve_specs.specs.benchmark_definition").joinpath("examples")
WITH_COMMIT = "amelag-sars-cov-2.json"
AT_FINALIZATION = "berlin-covid-19-with-temperature-at-finalization.json"


def load(name: str) -> dict:
    return json.loads(EXAMPLES.joinpath(name).read_text(encoding="utf-8"))


@pytest.fixture
def definition() -> dict:
    return copy.deepcopy(load(WITH_COMMIT))


@pytest.fixture
def covariates() -> dict:
    """Written at finalization (no generated_files.commit), with a covariate."""
    return copy.deepcopy(load(AT_FINALIZATION))


def messages(result) -> list[str]:
    return [str(i) for i in result.issues]


def test_registered():
    assert available_specs()["benchmark-definition"] == ["1"]


@pytest.mark.parametrize("name", [WITH_COMMIT, AT_FINALIZATION])
def test_examples_are_valid_without_warnings(name):
    result = validate(load(name))
    assert result.spec == "benchmark-definition"
    assert result.issues == [], messages(result)


def test_detected_by_conforms_to(definition):
    assert detect_spec(definition) == ("benchmark-definition", "1")


def test_detected_by_kind_without_conforms_to(definition):
    del definition["conformsTo"]
    assert detect_spec(definition) == ("benchmark-definition", "1")
    result = validate(definition)
    assert result.spec == "benchmark-definition"
    assert [e.message for e in result.errors] == ["'conformsTo' is a required property"]


def test_other_schema_version_is_not_detected(definition):
    del definition["conformsTo"]
    definition["schema_version"] = 2
    assert detect_spec(definition) is None


def test_commit_is_optional_only_as_a_whole(covariates):
    assert "commit" not in covariates["generated_files"]
    covariates["generated_files"]["commit"] = "not-a-commit"
    assert not validate(covariates).valid


@pytest.mark.parametrize("section", ["benchmark", "generated_files"])
def test_unknown_keys_are_errors_in_strict_sections(definition, section):
    definition[section]["typo_key"] = 1
    result = validate(definition)
    assert any("typo_key" in e.message for e in result.errors), messages(result)


@pytest.mark.parametrize("section", ["recipe", "generator"])
def test_unknown_keys_are_allowed_in_open_sections(definition, section):
    definition[section]["new_tool_detail"] = "x"
    assert validate(definition).issues == []


def test_unknown_top_level_key_is_an_error(definition):
    definition["extra"] = 1
    assert not validate(definition).valid


def test_timestamps_with_space_or_t(definition):
    definition["benchmark"]["finalized_at"] = "2026-10-16T22:46:17"
    assert validate(definition).valid
    definition["benchmark"]["finalized_at"] = "16.10.2026"
    assert not validate(definition).valid


def test_file_of_another_object(definition):
    definition["generated_files"]["input"]["qid"] = "Q1"
    assert "ERROR: generated_files/input/qid: is not the generated object's QID Q1792271371429" \
        in messages(validate(definition))


def test_wrong_component_name(definition):
    definition["generated_files"]["reference"]["component"] = "truth.parquet"
    assert "ERROR: generated_files/reference/component: must be reference.parquet" in messages(validate(definition))


@pytest.mark.parametrize("role", ["input", "reference"])
def test_file_lacks_target_column(definition, role):
    definition["generated_files"][role]["columns"] = ["datum", "other"]
    assert f"ERROR: generated_files/{role}/columns: lacks the target column 'viruslast_normalisiert'" \
        in messages(validate(definition))


def test_recipe_from_another_commit(definition):
    definition["recipe"]["commit"] = "a" * 64
    assert "ERROR: recipe/commit: is not benchmark.data_commit" in messages(validate(definition))


def test_history_must_end_before_test(definition):
    definition["benchmark"]["history_end"] = definition["benchmark"]["test_start"]
    assert "ERROR: benchmark/history_end: must be before test_start" in messages(validate(definition))


def test_test_window_order(definition):
    definition["benchmark"]["test_end"] = "2026-01-01"
    assert "ERROR: benchmark/test_end: is before test_start" in messages(validate(definition))


def test_input_reaches_into_test_window(definition):
    definition["generated_files"]["input"]["last_date"] = definition["benchmark"]["test_start"]
    assert "ERROR: generated_files/input/last_date: is after benchmark.history_end" in messages(validate(definition))


def test_covariate_columns_missing_from_input(covariates):
    covariates["generated_files"]["input"]["columns"].remove("wetter__temperature_2m_max_C")
    assert "ERROR: benchmark/covariates/0: input.parquet lacks the columns wetter__temperature_2m_max_C" \
        in messages(validate(covariates))


def test_covariate_without_source(covariates):
    covariates["generated_files"]["sources"] = covariates["generated_files"]["sources"][:1]
    assert "ERROR: generated_files/sources: names no source for covariate 'wetter'" \
        in messages(validate(covariates))


def test_target_source_must_be_the_dataset(definition):
    definition["generated_files"]["sources"][0]["qid"] = "Q1"
    assert "ERROR: generated_files/sources: the target source is not benchmark.dataset_qid" \
        in messages(validate(definition))


def test_bad_aggregation(covariates):
    covariates["benchmark"]["covariates"][0]["aggregation"] = "median"
    assert not validate(covariates).valid


def test_reference_rows_differ_from_truth_points_is_a_warning(definition):
    definition["generated_files"]["reference"]["rows"] = 7
    result = validate(definition)
    assert result.valid
    assert "WARNING: generated_files/reference/rows: is 7, but benchmark.truth_points is 8" in messages(result)


def test_malformed_document_does_not_crash():
    result = validate({"conformsTo": URL, "benchmark": [], "generated_files": "x", "recipe": None})
    assert not result.valid


def test_covariate_column_names():
    assert covariate_columns("wetter", ["temperature_2m_mean (°C)", "rain"]) == [
        "wetter__temperature_2m_mean_C", "wetter__rain"]


@pytest.mark.parametrize("role", [["x"], {"a": 1}, 3])
def test_a_source_role_that_is_no_string_is_an_error_not_a_crash(covariates, role):
    covariates["generated_files"]["sources"].append(dict(covariates["generated_files"]["sources"][0], role=role))
    result = validate(covariates, spec="benchmark-definition")
    assert not result.valid
    assert any("role" in m for m in messages(result))


def test_a_covariate_named_target_is_an_error(covariates):
    covariates["benchmark"]["covariates"][0]["name"] = "target"
    for source in covariates["generated_files"]["sources"]:
        if source["role"] not in ("target",):
            source["role"] = "target"
    result = validate(covariates, spec="benchmark-definition")
    assert not result.valid
    assert any("cannot be named so" in m for m in messages(result))


@pytest.mark.parametrize("name", ["Target", "TARGET"])
def test_a_covariate_named_target_in_any_case_is_an_error(covariates, name):
    covariates["benchmark"]["covariates"][0]["name"] = name
    result = validate(covariates, spec="benchmark-definition")
    assert any("cannot be named so" in m for m in messages(result))


def test_covariate_names_differing_only_in_case_are_an_error(covariates):
    first = covariates["benchmark"]["covariates"][0]
    covariates["benchmark"]["covariates"].append(dict(first, name=first["name"].upper()))
    result = validate(covariates, spec="benchmark-definition")
    paths = [i.path for i in result.errors if "already named" in i.message]
    assert paths == [f"benchmark/covariates/{len(covariates['benchmark']['covariates']) - 1}/name"]


def test_the_error_names_the_covariate_by_its_place_in_the_list(covariates):
    covariates["benchmark"]["covariates"] = [None, dict(covariates["benchmark"]["covariates"][0], name="target")]
    result = validate(covariates, spec="benchmark-definition")
    assert [i.path for i in result.errors if "cannot be named so" in i.message] == ["benchmark/covariates/1/name"]


# Drafts

DRAFT = "draft.json"


@pytest.fixture
def draft() -> dict:
    return copy.deepcopy(load(DRAFT))


def test_draft_example_is_valid():
    result = validate(load(DRAFT))
    assert result.valid is True
    assert result.spec == "benchmark-definition"
    assert result.issues == [], messages(result)


def test_draft_with_open_history_end_is_valid(draft):
    draft["benchmark"]["history_end"] = None
    assert validate(draft).issues == []


def test_draft_with_generated_files_is_invalid(draft, definition):
    draft["generated_files"] = definition["generated_files"]
    result = validate(draft)
    assert result.valid is False
    assert any("generated_files" in e.message for e in result.errors), messages(result)


@pytest.mark.parametrize("key", ["id", "prediction_length", "data_commit", "component_name",
                                 "truth_points", "finalized_at", "retired_at"])
def test_draft_with_a_value_of_finalization_is_invalid(draft, definition, key):
    draft["benchmark"][key] = definition["benchmark"][key]
    result = validate(draft)
    assert [e.path for e in result.errors] == ["benchmark"], messages(result)
    assert key in result.errors[0].message


def test_draft_without_target_column_is_invalid(draft):
    del draft["benchmark"]["target_column"]
    result = validate(draft)
    assert result.valid is False
    assert messages(result) == ["ERROR: benchmark: 'target_column' is a required property"]


def test_finalized_without_generated_files_still_invalid(definition):
    del definition["generated_files"]
    result = validate(definition)
    assert result.valid is False
    assert messages(result) == ["ERROR: 'generated_files' is a required property"]


@pytest.mark.parametrize("state", ["finalized", "other", None])
def test_only_draft_selects_the_draft_rules(definition, state):
    definition["state"] = state
    result = validate(definition)
    assert result.valid is False
    assert any("'state' was unexpected" in e.message for e in result.errors), messages(result)


def test_draft_window_check(draft):
    draft["benchmark"]["test_start"], draft["benchmark"]["test_end"] = "2026-10-07", "2026-08-19"
    result = validate(draft)
    assert [i.path for i in result.errors if "before test_start" in i.message] == ["benchmark/test_end"]


def test_draft_covariate_name_check(draft):
    draft["benchmark"]["covariates"][0]["name"] = "Target"
    result = validate(draft)
    assert [i.path for i in result.errors] == ["benchmark/covariates/0/name"], messages(result)
