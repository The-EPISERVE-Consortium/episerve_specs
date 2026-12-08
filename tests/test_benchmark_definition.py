import copy
import json
from importlib import resources

import pytest

from episerve_specs import available_specs, detect_spec, schema_url, validate
from episerve_specs.specs.benchmark_definition import covariate_columns

URL = schema_url("benchmark-definition", "1")
EXAMPLES = resources.files("episerve_specs.specs.benchmark_definition").joinpath("examples")
MIGRATED = "amelag-sars-cov-2-migrated.json"
AT_FINALIZATION = "berlin-covid-19-with-temperature-at-finalization.json"


def load(name: str) -> dict:
    return json.loads(EXAMPLES.joinpath(name).read_text(encoding="utf-8"))


@pytest.fixture
def migrated() -> dict:
    return copy.deepcopy(load(MIGRATED))


@pytest.fixture
def covariates() -> dict:
    """Written at finalization (no generated_files.commit), with a covariate."""
    return copy.deepcopy(load(AT_FINALIZATION))


def messages(result) -> list[str]:
    return [str(i) for i in result.issues]


def test_registered():
    assert available_specs()["benchmark-definition"] == ["1"]


@pytest.mark.parametrize("name", [MIGRATED, AT_FINALIZATION])
def test_examples_are_valid_without_warnings(name):
    result = validate(load(name))
    assert result.spec == "benchmark-definition"
    assert result.issues == [], messages(result)


def test_detected_by_conforms_to(migrated):
    assert detect_spec(migrated) == ("benchmark-definition", "1")


def test_detected_by_kind_without_conforms_to(migrated):
    del migrated["conformsTo"]
    assert detect_spec(migrated) == ("benchmark-definition", "1")
    result = validate(migrated)
    assert result.spec == "benchmark-definition"
    assert [e.message for e in result.errors] == ["'conformsTo' is a required property"]


def test_other_schema_version_is_not_detected(migrated):
    del migrated["conformsTo"]
    migrated["schema_version"] = 2
    assert detect_spec(migrated) is None


def test_commit_is_optional_only_as_a_whole(covariates):
    assert "commit" not in covariates["generated_files"]
    covariates["generated_files"]["commit"] = "not-a-commit"
    assert not validate(covariates).valid


@pytest.mark.parametrize("section", ["benchmark", "generated_files"])
def test_unknown_keys_are_errors_in_strict_sections(migrated, section):
    migrated[section]["typo_key"] = 1
    result = validate(migrated)
    assert any("typo_key" in e.message for e in result.errors), messages(result)


@pytest.mark.parametrize("section", ["recipe", "generator"])
def test_unknown_keys_are_allowed_in_open_sections(migrated, section):
    migrated[section]["new_tool_detail"] = "x"
    assert validate(migrated).issues == []


def test_unknown_top_level_key_is_an_error(migrated):
    migrated["extra"] = 1
    assert not validate(migrated).valid


def test_timestamps_with_space_or_t(migrated):
    migrated["benchmark"]["finalized_at"] = "2026-10-16T22:46:17"
    assert validate(migrated).valid
    migrated["benchmark"]["finalized_at"] = "16.10.2026"
    assert not validate(migrated).valid


def test_file_of_another_object(migrated):
    migrated["generated_files"]["input"]["qid"] = "Q1"
    assert "ERROR: generated_files/input/qid: is not the generated object's QID Q1792271371429" \
        in messages(validate(migrated))


def test_wrong_component_name(migrated):
    migrated["generated_files"]["reference"]["component"] = "truth.parquet"
    assert "ERROR: generated_files/reference/component: must be reference.parquet" in messages(validate(migrated))


@pytest.mark.parametrize("role", ["input", "reference"])
def test_file_lacks_target_column(migrated, role):
    migrated["generated_files"][role]["columns"] = ["datum", "other"]
    assert f"ERROR: generated_files/{role}/columns: lacks the target column 'viruslast_normalisiert'" \
        in messages(validate(migrated))


def test_recipe_from_another_commit(migrated):
    migrated["recipe"]["commit"] = "a" * 64
    assert "ERROR: recipe/commit: is not benchmark.data_commit" in messages(validate(migrated))


def test_history_must_end_before_test(migrated):
    migrated["benchmark"]["history_end"] = migrated["benchmark"]["test_start"]
    assert "ERROR: benchmark/history_end: must be before test_start" in messages(validate(migrated))


def test_test_window_order(migrated):
    migrated["benchmark"]["test_end"] = "2026-01-01"
    assert "ERROR: benchmark/test_end: is before test_start" in messages(validate(migrated))


def test_input_reaches_into_test_window(migrated):
    migrated["generated_files"]["input"]["last_date"] = migrated["benchmark"]["test_start"]
    assert "ERROR: generated_files/input/last_date: is after benchmark.history_end" in messages(validate(migrated))


def test_covariate_columns_missing_from_input(covariates):
    covariates["generated_files"]["input"]["columns"].remove("wetter__temperature_2m_max_C")
    assert "ERROR: benchmark/covariates/0: input.parquet lacks the columns wetter__temperature_2m_max_C" \
        in messages(validate(covariates))


def test_covariate_without_source(covariates):
    covariates["generated_files"]["sources"] = covariates["generated_files"]["sources"][:1]
    assert "ERROR: generated_files/sources: names no source for covariate 'wetter'" \
        in messages(validate(covariates))


def test_target_source_must_be_the_dataset(migrated):
    migrated["generated_files"]["sources"][0]["qid"] = "Q1"
    assert "ERROR: generated_files/sources: the target source is not benchmark.dataset_qid" \
        in messages(validate(migrated))


def test_bad_aggregation(covariates):
    covariates["benchmark"]["covariates"][0]["aggregation"] = "median"
    assert not validate(covariates).valid


def test_reference_rows_differ_from_truth_points_is_a_warning(migrated):
    migrated["generated_files"]["reference"]["rows"] = 7
    result = validate(migrated)
    assert result.valid
    assert "WARNING: generated_files/reference/rows: is 7, but benchmark.truth_points is 8" in messages(result)


def test_malformed_document_does_not_crash():
    result = validate({"conformsTo": URL, "benchmark": [], "generated_files": "x", "recipe": None})
    assert not result.valid


def test_covariate_column_names():
    assert covariate_columns("wetter", ["temperature_2m_mean (°C)", "rain"]) == [
        "wetter__temperature_2m_mean_C", "wetter__rain"]
