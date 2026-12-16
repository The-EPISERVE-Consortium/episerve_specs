import copy
import json
from importlib import resources

import pytest

from episerve_specs import available_specs, load_schema, schema_url, validate
from episerve_specs import PATHOGEN_CARD_CATEGORIES, parameter_category
from episerve_specs.specs.pathogen_card import FAMILIES, PARAMETER_CATEGORY, PARAMETER_UNITS, RISKS

URL = schema_url("pathogen-card", "1")

DAYS = [
    "incubation_period", "latent_period", "infectious_period", "generation_time", "serial_interval",
    "onset_to_hospitalisation", "onset_to_death", "onset_to_discharge", "onset_to_ventilation",
    "hospitalisation_to_death", "hospitalisation_to_discharge", "notification_to_death",
    "notification_to_discharge", "hospitalisation_to_icu", "icu_length_of_stay", "ventilation_duration",
    "hospital_length_of_stay",
]


def record(**changes):
    """A complete record that raises neither errors nor warnings."""
    base = {
        "id": "ev-0001",
        "parameter": "incubation_period",
        "unit": "days",
        "summary": {
            "median": 2.7,
            "quantiles": {"5": 0.9, "95": 5.1},
            "uncertainty": [{"statistic": "median", "limits": [2.0, 3.5], "level": 95}],
        },
        "distribution": {"family": "weibull", "parameters": {"shape": 2.36, "scale": 3.18}, "derivation": "reported"},
        "source": {"doi": "10.0000/example"},
        "origin": {"type": "manual"},
        "review": "checked",
        "context": {"region": "Example region", "start_date": "2020-01-01", "end_date": "2020-02-01", "sample_size": 100},
    }
    base.update(changes)
    return {k: v for k, v in base.items() if v is not ...}


def card(*records, status="published", **changes):
    base = {
        "conformsTo": URL,
        "card": {"card_version": "0.1.0", "status": status},
        "pathogen": {"species": "Examplevirus fictus", "identifiers": {"ncbi_taxon": "1"}},
        "subtypes": [{"id": "sub-a", "name": "Subtype A"}],
        "records": list(records) if records else [record()],
    }
    base.update(changes)
    return base


def messages(result, severity="error"):
    return [(i.path, i.message) for i in result.issues if i.severity == severity]


def assert_clean(doc):
    result = validate(doc)
    assert result.valid and not result.warnings, [str(i) for i in result.issues]


def assert_issue(doc, path, text, severity="error"):
    result = validate(doc, spec="pathogen-card")
    assert any(p == path and text in m for p, m in messages(result, severity)), [str(i) for i in result.issues]


# ── registration and examples ─────────────────────────────────────────────────

def test_the_spec_is_registered_and_detected():
    assert available_specs()["pathogen-card"] == ["1"]
    result = validate(card())
    assert (result.spec, result.version) == ("pathogen-card", "1")


def test_a_complete_card_has_no_issues():
    assert_clean(card())


def test_the_examples_are_valid_without_warnings():
    folder = resources.files("episerve_specs.specs.pathogen_card").joinpath("examples")
    names = [p for p in folder.iterdir() if p.name.endswith(".json")]
    assert names
    for path in names:
        assert_clean(json.loads(path.read_text(encoding="utf-8")))


def test_optional_fields_may_be_null():
    r = record(subtype=None, data_group=None, excluded_reason=None, notes=None, method=None,
               reproduction_type=None)
    r["summary"].update(mean=None, sd=None, dispersion=None, range=None)
    r["context"].update(country=None, age=None, age_min=None, age_max=None, sex=None, population=None)
    r["source"].update(url=None, year=None, title=None)
    r["origin"].update(database=None, version=None, record_id=None, license=None)
    assert_clean(card(r, diseases=None, notes=None))


# ── structure ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("key", ["conformsTo", "card", "pathogen", "records"])
def test_required_card_keys(key):
    doc = card()
    del doc[key]
    assert_issue(doc, "", f"'{key}' is a required property")


@pytest.mark.parametrize("key", ["id", "parameter", "unit", "source", "origin", "review"])
def test_required_record_keys(key):
    assert_issue(card(record(**{key: ...})), "records/0", f"'{key}' is a required property")


def test_the_taxon_id_is_required():
    assert_issue(card(pathogen={"species": "x", "identifiers": {}}), "pathogen/identifiers", "'ncbi_taxon' is a required")


def test_a_card_needs_a_record():
    assert_issue(card(records=[]), "records", "non-empty")


@pytest.mark.parametrize("where,path", [
    (lambda d: d, ""),
    (lambda d: d["card"], "card"),
    (lambda d: d["pathogen"], "pathogen"),
    (lambda d: d["pathogen"]["identifiers"], "pathogen/identifiers"),
    (lambda d: d["subtypes"][0], "subtypes/0"),
    (lambda d: d["records"][0], "records/0"),
    (lambda d: d["records"][0]["summary"], "records/0/summary"),
    (lambda d: d["records"][0]["summary"]["uncertainty"][0], "records/0/summary/uncertainty/0"),
    (lambda d: d["records"][0]["distribution"], "records/0/distribution"),
    (lambda d: d["records"][0]["source"], "records/0/source"),
    (lambda d: d["records"][0]["origin"], "records/0/origin"),
    (lambda d: d["records"][0]["context"], "records/0/context"),
])
def test_unknown_keys_are_errors(where, path):
    doc = card()
    where(doc)["sampel_size"] = 1
    assert_issue(doc, path, "sampel_size")


@pytest.mark.parametrize("change,path", [
    ({"parameter": "incubation"}, "records/0/parameter"),
    ({"unit": "weeks"}, "records/0/unit"),
    ({"review": "yes"}, "records/0/review"),
    ({"origin": {"type": "copy"}}, "records/0/origin/type"),
    ({"distribution": {"family": "normal"}}, "records/0/distribution/family"),
    ({"excluded_reason": "  "}, "records/0/excluded_reason"),
])
def test_values_outside_the_lists(change, path):
    result = validate(card(record(**change)))
    assert path in [p for p, _ in messages(result)]


def test_status_has_two_values():
    assert_issue(card(status="reviewed"), "card/status", "is not one of")


def test_quantile_names_are_percentages():
    assert_issue(card(record(summary={"quantiles": {"q95": 1}})), "records/0/summary/quantiles", "q95")
    assert_issue(card(record(summary={"quantiles": {"101": 1}})), "records/0/summary/quantiles", "101")


def test_bad_dates_are_errors():
    assert_issue(card(record(context={"start_date": "January"})), "records/0/context/start_date", "date")


# ── identifiers ───────────────────────────────────────────────────────────────

def test_record_ids_are_unique():
    assert_issue(card(record(), record()), "records/1/id", "ev-0001")


def test_subtype_ids_are_unique():
    doc = card(subtypes=[{"id": "a", "name": "A"}, {"id": "a", "name": "B"}])
    assert_issue(doc, "subtypes/1/id", "'a'")


def test_a_declared_subtype_is_accepted():
    assert_clean(card(record(subtype="sub-a")))


def test_an_undeclared_subtype_is_an_error():
    assert_issue(card(record(subtype="sub-b")), "records/0/subtype", "sub-b")
    assert_issue(card(record(subtype="sub-a"), subtypes=None), "records/0/subtype", "sub-a")


# ── units and values ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("parameter", DAYS)
def test_delays_are_in_days(parameter):
    assert_clean(card(record(parameter=parameter)))
    assert_issue(card(record(parameter=parameter, unit="1")), "records/0/unit", "days")


def ratio(parameter, unit, median, **changes):
    return record(parameter=parameter, unit=unit, distribution=None,
                  summary={"median": median, "uncertainty": [{"statistic": "median", "limits": [median, median]}]},
                  **changes)


@pytest.mark.parametrize("parameter,extra", [
    ("reproduction_number", {"reproduction_type": "basic"}), ("offspring_distribution", {}),
])
def test_ratios_have_unit_one(parameter, extra):
    assert_clean(card(ratio(parameter, "1", 1.5, **extra)))
    assert_issue(card(ratio(parameter, "days", 1.5, **extra)), "records/0/unit", "'1'")


@pytest.mark.parametrize("unit,good,bad", [("1", 0.4, 1.2), ("%", 40, 120), ("%", 0, -1)])
def test_case_fatality_risk_range(unit, good, bad):
    assert_clean(card(ratio("case_fatality_risk", unit, good)))
    assert_issue(card(ratio("case_fatality_risk", unit, bad)), "records/0/summary/median", "between 0 and")


def test_the_risks():
    assert set(RISKS) == {
        "case_fatality_risk", "hospitalisation_risk", "icu_risk", "ventilation_risk", "hospital_fatality_risk",
        "icu_fatality_risk", "ventilation_fatality_risk", "presymptomatic_transmission_proportion",
    }


@pytest.mark.parametrize("parameter", sorted(RISKS))
@pytest.mark.parametrize("unit,good,bad", [("1", 0.4, 1.2), ("%", 40, 120)])
def test_every_risk_is_a_share(parameter, unit, good, bad):
    assert_clean(card(ratio(parameter, unit, good)))
    assert_issue(card(ratio(parameter, unit, bad)), "records/0/summary/median", "between 0 and")
    assert_issue(card(ratio(parameter, "days", good)), "records/0/unit", "'%'")


@pytest.mark.parametrize("summary,path", [
    ({"mean": 2}, "records/0/summary/mean"),
    ({"quantiles": {"95": 2}}, "records/0/summary/quantiles/95"),
    ({"range": {"lower": 0, "upper": 2}}, "records/0/summary/range/upper"),
    ({"mean": 0.5, "uncertainty": [{"statistic": "mean", "limits": [0, 2]}]}, "records/0/summary/uncertainty/0/limits"),
])
def test_case_fatality_risk_range_covers_every_value(summary, path):
    r = ratio("case_fatality_risk", "1", 0.5)
    r["summary"] = summary
    assert_issue(card(r), path, "between 0 and")


@pytest.mark.parametrize("kind", ["basic", "effective", "mixed"])
def test_reproduction_type_values(kind):
    assert_clean(card(ratio("reproduction_number", "1", 1.5, reproduction_type=kind)))


def test_reproduction_type_rejects_other_values():
    assert_issue(card(ratio("reproduction_number", "1", 1.5, reproduction_type="average")),
                 "records/0/reproduction_type", "")


def test_reproduction_type_is_required_and_only_there():
    assert_issue(card(ratio("reproduction_number", "1", 1.5)), "records/0/reproduction_type", "required")
    assert_issue(card(record(reproduction_type="basic")), "records/0/reproduction_type", "only")


def test_a_serial_interval_may_be_negative():
    r = record(parameter="serial_interval", distribution=None,
               summary={"mean": -0.5, "quantiles": {"5": -3, "95": 4},
                        "uncertainty": [{"statistic": "mean", "limits": [-1, 0]}]})
    assert_clean(card(r))


@pytest.mark.parametrize("summary,path", [
    ({"quantiles": {"5": 3, "95": 2}}, "records/0/summary/quantiles"),
    ({"quantiles": {"9": 1, "10": 0.5}}, "records/0/summary/quantiles"),
    ({"range": {"lower": 3, "upper": 2}}, "records/0/summary/range"),
    ({"median": 2, "uncertainty": [{"statistic": "median", "limits": [3, 1]}]}, "records/0/summary/uncertainty/0/limits"),
])
def test_reversed_values_are_errors(summary, path):
    assert_issue(card(record(summary=summary)), path, "")


def test_quantiles_are_ordered_by_number_not_text():
    assert_clean(card(record(summary={"quantiles": {"9": 1, "10": 2}, "uncertainty": record()["summary"]["uncertainty"]})))


def test_reversed_parameter_interval():
    r = record()
    r["distribution"]["parameter_uncertainty"] = [{"parameter": "shape", "limits": [3, 1]}]
    assert_issue(card(r), "records/0/distribution/parameter_uncertainty/0/limits", "lower")


def group(**context):
    r = record()
    r["context"].update(context)
    return r


@pytest.mark.parametrize("context", [
    {"age_min": 60, "age_max": 79}, {"age_min": 80, "age_max": None}, {"age_min": 0, "age_max": 4.5},
    {"age_min": 5, "age_max": 5}, {"sex": "female"}, {"sex": "male"},
    *({"population": p} for p in ["icu", "no_icu", "ventilated", "not_ventilated", "died", "survived"]),
])
def test_groups_of_people(context):
    assert_clean(card(group(**context)))


@pytest.mark.parametrize("context,path", [
    ({"age_min": -1}, "records/0/context/age_min"),
    ({"age_max": "80+"}, "records/0/context/age_max"),
    ({"sex": "f"}, "records/0/context/sex"),
    ({"population": "hospitalised"}, "records/0/context/population"),
])
def test_bad_groups_are_errors(context, path):
    assert path in [p for p, _ in messages(validate(card(group(**context))))]


def test_reversed_ages():
    assert_issue(card(group(age_min=80, age_max=60)), "records/0/context/age_max", "below the age_min")


def test_reversed_dates():
    r = record()
    r["context"]["end_date"] = "2019-01-01"
    assert_issue(card(r), "records/0/context/end_date", "before")


# ── content, source, origin ───────────────────────────────────────────────────

@pytest.mark.parametrize("summary,distribution", [
    (None, None),
    ({}, None),
    ({"mean": None, "quantiles": {}}, {"family": "gamma"}),
    ({"uncertainty": [{"statistic": "mean", "limits": [1, 2]}]}, {"family": "gamma", "parameters": {}}),
    (..., ...),
])
def test_a_record_needs_a_value(summary, distribution):
    assert_issue(card(record(summary=summary, distribution=distribution)), "records/0", "no value")


@pytest.mark.parametrize("summary", [
    {"mean": 1}, {"median": 1}, {"sd": 1}, {"dispersion": 1.5}, {"quantiles": {"50": 1}},
    {"range": {"lower": 1, "upper": 2}},
])
def test_any_summary_value_is_enough(summary):
    assert validate(card(record(summary=summary, distribution=None))).valid


def test_parameters_alone_are_enough():
    assert validate(card(record(summary=...))).valid


@pytest.mark.parametrize("source", [{}, {"doi": None, "url": None}, {"doi": "", "year": 2020}])
def test_a_source_needs_a_doi_or_url(source):
    result = validate(card(record(source=source)))
    assert any(p.startswith("records/0/source") for p, _ in messages(result))


def test_a_url_is_enough():
    assert_clean(card(record(source={"url": "https://example.org/report"})))


@pytest.mark.parametrize("missing", ["database", "version"])
def test_an_import_names_database_and_version(missing):
    origin = {"type": "import", "database": "db", "version": "abc"}
    assert_clean(card(record(origin=origin)))
    del origin[missing]
    assert_issue(card(record(origin=origin)), f"records/0/origin/{missing}", "import")


# ── distributions ─────────────────────────────────────────────────────────────

def distributed(family, parameters, parameter="incubation_period", unit="days", derivation="reported"):
    r = record(parameter=parameter, unit=unit,
               distribution={"family": family, "parameters": parameters, "derivation": derivation})
    r["summary"] = {"sd": 1, "uncertainty": [{"statistic": "sd", "limits": [0.5, 2]}]}
    return r


@pytest.mark.parametrize("family,parameters", [
    ("lnorm", {"meanlog": -1.0, "sdlog": 0.5}),
    ("gamma", {"shape": 2, "scale": 1}),
    ("weibull", {"shape": 2, "scale": 1}),
])
def test_valid_distributions(family, parameters):
    assert_clean(card(distributed(family, parameters)))


def test_negative_binomial_only_for_offspring():
    ok = distributed("nbinom", {"mean": 1.5, "k": 0.2}, "offspring_distribution", "1")
    assert_clean(card(ok))
    assert_issue(card(distributed("nbinom", {"mean": 1.5, "k": 0.2})), "records/0/distribution/family", "offspring")


@pytest.mark.parametrize("family,parameters,path", [
    ("lnorm", {"meanlog": 1, "sdlog": 0}, "records/0/distribution/parameters/sdlog"),
    ("gamma", {"shape": 0, "scale": 1}, "records/0/distribution/parameters/shape"),
    ("weibull", {"shape": 1, "scale": -1}, "records/0/distribution/parameters/scale"),
    ("gamma", {"shape": 1}, "records/0/distribution/parameters"),
    ("gamma", {"shape": 1, "scale": 1, "rate": 1}, "records/0/distribution/parameters/rate"),
    ("gamma", {"shape": float("nan"), "scale": 1}, "records/0/distribution/parameters/shape"),
])
def test_invalid_parameters(family, parameters, path):
    assert_issue(card(distributed(family, parameters)), path, "")


def test_parameters_need_a_derivation():
    r = distributed("gamma", {"shape": 2, "scale": 1}, derivation=None)
    assert_issue(card(r), "records/0/distribution/derivation", "required")


def test_a_family_without_parameters_is_allowed():
    assert_clean(card(record(distribution={"family": "lnorm", "parameters": {}})))


def test_parameter_uncertainty_names_a_parameter_of_the_family():
    r = record()
    r["distribution"]["parameter_uncertainty"] = [{"parameter": "shape", "limits": [1, 3]}]
    assert_clean(card(r))
    r["distribution"]["parameter_uncertainty"][0]["parameter"] = "sdlog"
    assert_issue(card(r), "records/0/distribution/parameter_uncertainty/0/parameter", "sdlog")


# ── publishing ────────────────────────────────────────────────────────────────

def test_a_draft_may_hold_unchecked_records():
    assert_clean(card(record(review="unchecked"), status="draft"))


def test_a_published_card_may_not_hold_unchecked_records():
    assert_issue(card(record(review="unchecked")), "records/0/review", "published")


def test_excluded_records_may_stay_unchecked():
    excluded = record(id="ev-0002", review="unchecked", excluded_reason="ambiguous")
    assert_clean(card(record(), excluded))


def test_a_published_card_needs_a_usable_record():
    assert_issue(card(record(excluded_reason="ambiguous")), "card/status", "excluded")
    assert_clean(card(record(excluded_reason="ambiguous"), status="draft"))


# ── warnings ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("change,word", [
    (lambda r: r["context"].pop("region"), "location"),
    (lambda r: (r["context"].pop("start_date"), r["context"].pop("end_date")), "study dates"),
    (lambda r: r["context"].pop("sample_size"), "sample size"),
    (lambda r: r["summary"].pop("uncertainty"), "uncertainty"),
    (lambda r: r.pop("context"), "location"),
])
def test_missing_context_warns(change, word):
    r = record()
    change(r)
    assert validate(card(r)).valid
    assert_issue(card(r), "records/0", word, "warning")


@pytest.mark.parametrize("family,parameters,statistic,implied", [
    ("lnorm", {"meanlog": 0.0, "sdlog": 1.0}, "median", 1.0),
    ("lnorm", {"meanlog": 0.0, "sdlog": 1.0}, "mean", 1.6487),
    ("weibull", {"shape": 1.0, "scale": 2.0}, "median", 1.3863),
    ("weibull", {"shape": 1.0, "scale": 2.0}, "mean", 2.0),
    ("gamma", {"shape": 2.0, "scale": 1.5}, "mean", 3.0),
    ("nbinom", {"mean": 1.5, "k": 0.2}, "mean", 1.5),
])
def test_summary_and_distribution_are_compared(family, parameters, statistic, implied):
    extra = ("offspring_distribution", "1") if family == "nbinom" else ()
    r = distributed(family, parameters, *extra)
    r["summary"][statistic] = implied * 1.08
    assert_clean(card(r))
    r["summary"][statistic] = implied * 1.15
    assert_issue(card(r), f"records/0/summary/{statistic}", "10%", "warning")


def test_excluded_records_raise_no_warnings():
    bad = record(id="ev-0002", context=None, excluded_reason="ambiguous", summary={"median": 99})
    assert_clean(card(record(), bad))


# ── malformed input ───────────────────────────────────────────────────────────

JUNK = [None, 0, -1, 1e999, 10**400, float("nan"), "", "x", [], [1], ["a", "b"], [[]], {}, {"a": 1}, {"a": []}, True]


def paths(value, prefix=()):
    yield prefix
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else []
    for key, child in items:
        yield from paths(child, prefix + (key,))


def test_malformed_input_never_crashes():
    full = record(subtype="sub-a", excluded_reason=None, method={"censored": True})
    full["summary"].update(mean=2.8, range={"lower": 0, "upper": 9})
    full["distribution"]["parameter_uncertainty"] = [{"parameter": "shape", "limits": [1, 3]}]
    cfr = ratio("case_fatality_risk", "%", 5, id="ev-0002")
    lnorm = distributed("lnorm", {"meanlog": 1, "sdlog": 1})
    lnorm.update(id="ev-0003", superseded_by="ev-0001")
    lnorm["summary"].update(mean=1, median=1)
    doc = card(full, cfr, lnorm, diseases=[{"name": "d"}])
    for path in list(paths(doc)):
        for junk in JUNK:
            broken = copy.deepcopy(doc)
            if not path:
                broken = junk
            else:
                parent = broken
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = junk
            validate(broken, spec="pathogen-card")


@pytest.mark.parametrize("parameters", [
    {"meanlog": 1e6, "sdlog": 1e6}, {"meanlog": 10**400, "sdlog": 1},
])
def test_huge_parameters_do_not_crash(parameters):
    r = distributed("lnorm", parameters)
    r["summary"].update(mean=1, median=1)
    validate(card(r))


def test_a_tiny_weibull_shape_does_not_crash():
    r = distributed("weibull", {"shape": 1e-9, "scale": 1})
    r["summary"].update(mean=1, median=1)
    validate(card(r))


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_summary_values_are_finite(value):
    assert_issue(card(record(summary={"mean": value})), "records/0/summary/mean", "finite")


def test_schema_and_checks_list_the_same_vocabulary():
    properties = load_schema("pathogen-card", "1")["$defs"]
    assert set(properties["record"]["properties"]["parameter"]["enum"]) == set(PARAMETER_UNITS)
    assert set(properties["distribution"]["properties"]["family"]["enum"]) == set(FAMILIES)


# ── categories ────────────────────────────────────────────────────────────────

def test_every_parameter_has_exactly_one_category():
    names = [name for _, _, _, parameters in PATHOGEN_CARD_CATEGORIES for name in parameters]
    assert len(names) == len(set(names))
    assert set(names) == set(PARAMETER_UNITS) == set(PARAMETER_CATEGORY)


def test_category_of_a_parameter():
    assert [c[0] for c in PATHOGEN_CARD_CATEGORIES] == ["transmission", "infection_course", "clinical_course", "severity"]
    assert parameter_category("serial_interval") == "transmission"
    assert parameter_category("incubation_period") == "infection_course"
    assert parameter_category("icu_length_of_stay") == "clinical_course"
    assert parameter_category("icu_risk") == "severity"
    assert parameter_category("presymptomatic_transmission_proportion") == "transmission"
    assert parameter_category("no_such_parameter") is None


# ── superseded records ────────────────────────────────────────────────────────

def test_a_superseded_record_may_stay_unchecked_and_raises_no_warnings():
    old = record(id="ev-0002", review="unchecked", context=None, superseded_by="ev-0001")
    assert_clean(card(record(), old))


@pytest.mark.parametrize("target,text", [
    ("ev-0002", "itself"),
    ("ev-0009", "not a record"),
])
def test_superseded_by_names_another_record(target, text):
    assert_issue(card(record(), record(id="ev-0002", superseded_by=target), status="draft"),
                 "records/1/superseded_by", text)


def test_superseded_by_names_a_used_record_of_the_same_parameter():
    excluded = record(id="ev-0003", excluded_reason="ambiguous")
    assert_issue(card(record(), excluded, record(id="ev-0002", superseded_by="ev-0003"), status="draft"),
                 "records/2/superseded_by", "itself excluded or superseded")
    other = record(id="ev-0003", parameter="latent_period")
    assert_issue(card(record(), other, record(id="ev-0002", superseded_by="ev-0003"), status="draft"),
                 "records/2/superseded_by", "latent_period")


def test_a_record_is_not_excluded_and_superseded():
    assert_issue(card(record(), record(id="ev-0002", superseded_by="ev-0001", excluded_reason="x"), status="draft"),
                 "records/1/superseded_by", "not both")


def test_a_published_card_needs_a_record_that_is_not_superseded():
    a = record(excluded_reason="ambiguous")
    b = record(id="ev-0002", superseded_by="ev-0001")
    result = validate(card(a, b), spec="pathogen-card")
    assert ("card/status", "every record is excluded or superseded; a published card needs a usable one") in messages(result)


# ── probable repeats ──────────────────────────────────────────────────────────

def test_the_same_estimate_from_the_same_source_warns():
    assert_issue(card(record(), record(id="ev-0002")), "records/1", "repeats ev-0001", "warning")


def test_the_same_estimate_from_another_source_with_the_same_data_warns():
    first, other = record(), record(id="ev-0002", source={"doi": "10.0000/other"})
    for r in (first, other):
        r["context"]["country"] = "Germany"
    assert_issue(card(first, other), "records/1", "may report the same data as ev-0001", "warning")


@pytest.mark.parametrize("change", [
    {"data_group": "same-data"},                                # already joined
    {"superseded_by": "ev-0001"},                               # resolved
    {"context": {"country": "France", "start_date": "2020-01-01", "end_date": "2020-02-01", "sample_size": 1,
                 "region": "x"}},                               # another country
    {"subtype": "sub-a"},                                       # another subtype
    {"summary": {"median": 3.1, "uncertainty": [{"statistic": "median", "limits": [2, 4]}]}},  # another value
])
def test_estimates_that_differ_or_are_resolved_do_not_warn(change):
    first = record(data_group="same-data")
    first["context"]["country"] = "Germany"
    other = record(id="ev-0002", source={"doi": "10.0000/other"}, distribution=None)
    other["context"]["country"] = "Germany"
    other.update(change)
    result = validate(card(first, other, status="draft"), spec="pathogen-card")
    assert not [m for p, m in messages(result, "warning") if "ev-0001" in m], [str(i) for i in result.issues]


def test_age_groups_of_one_table_do_not_warn():
    young = record(data_group="table-1")
    young["context"].update(age_min=0, age_max=59)
    old = record(id="ev-0002", data_group="table-1")
    old["context"].update(age_min=60)
    assert_clean(card(young, old))


def _with_header(header):
    import json
    from importlib import resources
    path = resources.files("episerve_specs.specs.pathogen_card").joinpath("examples", "invented-pathogen.json")
    document = json.loads(path.read_text())
    for record in document["records"]:
        record["review"] = "checked"
    document["card"] = header
    return validate(document, spec="pathogen-card")


@pytest.mark.parametrize("header", [
    {"status": "draft"}, {"status": "draft", "card_version": "1.1"},
    {"status": "published", "card_version": "1.0"}, {"status": "draft", "card_version": "0.3.0"},
])
def test_accepted_card_headers(header):
    assert _with_header(header).valid


@pytest.mark.parametrize("header", [{"status": "published"}, {"status": "draft", "card_version": "1"}])
def test_refused_card_headers(header):
    assert not _with_header(header).valid
