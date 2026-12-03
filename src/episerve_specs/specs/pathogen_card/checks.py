"""Pathogen card checks that JSON Schema cannot express.

Every function gets the whole document and must cope with a malformed one: the schema errors are
reported separately, so a check only reports what it can see and skips values of the wrong type.
"""

from __future__ import annotations

import math
from datetime import date

from ...result import Issue

_DELAYS = (
    "incubation_period", "latent_period", "infectious_period", "generation_time", "serial_interval",
    "onset_to_hospitalisation", "onset_to_death", "onset_to_discharge", "onset_to_ventilation",
    "hospitalisation_to_death", "hospitalisation_to_discharge", "notification_to_death",
    "notification_to_discharge", "hospitalisation_to_icu", "icu_length_of_stay", "ventilation_duration",
    "hospital_length_of_stay",
)
# Risks and proportions: a share of a group, given as 1 (0 to 1) or % (0 to 100).
RISKS = (
    "case_fatality_risk", "hospitalisation_risk", "icu_risk", "ventilation_risk", "hospital_fatality_risk",
    "icu_fatality_risk", "ventilation_fatality_risk", "presymptomatic_transmission_proportion",
)
# The parameters of version 1 and the units each allows; the schema lists the same names.
PARAMETER_UNITS = {name: ("days",) for name in _DELAYS} | {
    "reproduction_number": ("1",),
    "offspring_distribution": ("1",),
} | {name: ("1", "%") for name in RISKS}
# The categories of the parameters, in display order: (id, label, grEPI parameter_class, parameters).
# They follow the classes of the WHO grEPI database; its "Delays" are split into the course of the
# infection and the clinical course (care pathway). The category follows from the parameter, so a
# record does not store it.
CATEGORIES = (
    ("transmission", "Transmission", "Transmissibility", (
        "reproduction_number", "offspring_distribution", "generation_time", "serial_interval",
        "presymptomatic_transmission_proportion",
    )),
    ("infection_course", "Course of infection", "Delays", (
        "incubation_period", "latent_period", "infectious_period",
    )),
    ("clinical_course", "Clinical course", "Delays", (
        "onset_to_hospitalisation", "onset_to_ventilation", "onset_to_death", "onset_to_discharge",
        "notification_to_death", "notification_to_discharge", "hospitalisation_to_icu",
        "hospitalisation_to_death", "hospitalisation_to_discharge", "hospital_length_of_stay",
        "icu_length_of_stay", "ventilation_duration",
    )),
    ("severity", "Severity", "Severity", (
        "hospitalisation_risk", "icu_risk", "ventilation_risk", "case_fatality_risk", "hospital_fatality_risk",
        "icu_fatality_risk", "ventilation_fatality_risk",
    )),
)
PARAMETER_CATEGORY = {name: category for category, _, _, names in CATEGORIES for name in names}


def parameter_category(parameter: str) -> str | None:
    """The id of the category of a parameter (e.g. ``severity``), or None for an unknown parameter."""
    return PARAMETER_CATEGORY.get(parameter)


# The parameters of each distribution family, and those that must be positive.
FAMILIES = {
    "lnorm": ("meanlog", "sdlog"),
    "gamma": ("shape", "scale"),
    "weibull": ("shape", "scale"),
    "nbinom": ("mean", "k"),
}
_POSITIVE = {"sdlog", "shape", "scale", "mean", "k"}
_VALUES = ("mean", "median", "sd", "dispersion")
_TOLERANCE = 0.10


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _finite(value) -> float | None:
    """The value as a float, or None if it is not a finite number."""
    if not _is_number(value):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _error(path: str, message: str) -> Issue:
    return Issue("error", path, message)


def check_v1(card: dict) -> list[Issue]:
    records = [(f"records/{i}", r) for i, r in enumerate(_list(card.get("records"))) if isinstance(r, dict)]
    subtypes = [(f"subtypes/{i}", s) for i, s in enumerate(_list(card.get("subtypes"))) if isinstance(s, dict)]
    issues = _unique_ids(records) + _unique_ids(subtypes) + _publishing(card, records)
    declared = {s["id"] for _, s in subtypes if isinstance(s.get("id"), str)}
    for path, record in records:
        for check in (_unit, _numbers, _has_value, _source, _origin, _reproduction_type, _distribution, _dates, _ages):
            issues += check(path, record)
        subtype = record.get("subtype")
        if isinstance(subtype, str) and subtype not in declared:
            issues.append(_error(f"{path}/subtype", f"{subtype!r} is not declared in subtypes"))
        if not _set_aside(record):
            issues += _missing_context(path, record) + _agreement(path, record)
    return issues + _superseded(records) + _repeats(records)


def _unique_ids(items: list) -> list[Issue]:
    issues, seen = [], set()
    for path, item in items:
        identifier = item.get("id")
        if not isinstance(identifier, str):
            continue
        if identifier in seen:
            issues.append(_error(f"{path}/id", f"{identifier!r} is used more than once"))
        seen.add(identifier)
    return issues


def _excluded(record: dict) -> bool:
    return bool(_text(record.get("excluded_reason")))


def _set_aside(record: dict) -> bool:
    """Excluded or superseded: the record stays in the card but is not used."""
    return _excluded(record) or bool(_text(record.get("superseded_by")))


def _publishing(card: dict, records: list) -> list[Issue]:
    if _dict(card.get("card")).get("status") != "published":
        return []
    issues = [
        _error(f"{path}/review", "a published card holds only checked records; check this one or give an excluded_reason")
        for path, record in records
        if record.get("review") != "checked" and not _set_aside(record)
    ]
    if records and all(_set_aside(record) for _, record in records):
        issues.append(_error("card/status", "every record is excluded or superseded; a published card needs a usable one"))
    return issues


def _unit(path: str, record: dict) -> list[Issue]:
    parameter, unit = record.get("parameter"), record.get("unit")
    if not isinstance(parameter, str) or parameter not in PARAMETER_UNITS or not isinstance(unit, str):
        return []
    allowed = PARAMETER_UNITS[parameter]
    if unit in allowed:
        return []
    return [_error(f"{path}/unit", f"{parameter} is given in {' or '.join(repr(u) for u in allowed)}, not {unit!r}")]


def _located_values(path: str, record: dict):
    """``(path, value, of_the_quantity)`` for every number in the summary.

    ``of_the_quantity`` is True for values on the scale of the parameter itself (not a spread).
    """
    summary = _dict(record.get("summary"))
    for key in _VALUES:
        yield f"{path}/summary/{key}", summary.get(key), key in ("mean", "median")
    for key, value in _dict(summary.get("quantiles")).items():
        yield f"{path}/summary/quantiles/{key}", value, True
    for key in ("lower", "upper"):
        yield f"{path}/summary/range/{key}", _dict(summary.get("range")).get(key), True
    for index, interval in enumerate(_list(summary.get("uncertainty"))):
        statistic = _dict(interval).get("statistic")
        for value in _list(_dict(interval).get("limits")):
            yield f"{path}/summary/uncertainty/{index}/limits", value, statistic in ("mean", "median")


def _numbers(path: str, record: dict) -> list[Issue]:
    """Every number is finite, a risk is in range, and nothing is reversed."""
    issues = []
    top = None
    if record.get("parameter") in RISKS:
        top = {"1": 1, "%": 100}.get(_text(record.get("unit")))
    for where, value, of_the_quantity in _located_values(path, record):
        if not _is_number(value):
            continue
        number = _finite(value)
        if number is None:
            issues.append(_error(where, "must be a finite number"))
        elif top and of_the_quantity and not 0 <= number <= top:
            issues.append(_error(where, f"a risk or proportion lies between 0 and {top}"))

    summary = _dict(record.get("summary"))
    quantiles = []
    for name, value in _dict(summary.get("quantiles")).items():
        try:
            quantiles.append((float(name), _finite(value)))
        except ValueError:
            continue
    ordered = [value for _, value in sorted(q for q in quantiles if q[1] is not None)]
    if ordered != sorted(ordered):
        issues.append(_error(f"{path}/summary/quantiles", "the values decrease while the percentages increase"))

    bounds = _dict(summary.get("range"))
    issues += _ordered_pair(f"{path}/summary/range", [bounds.get("lower"), bounds.get("upper")])
    for block, key in (("summary", "uncertainty"), ("distribution", "parameter_uncertainty")):
        for index, interval in enumerate(_list(_dict(record.get(block)).get(key))):
            issues += _ordered_pair(f"{path}/{block}/{key}/{index}/limits", _list(_dict(interval).get("limits")))
    return issues


def _ordered_pair(path: str, pair: list) -> list[Issue]:
    if len(pair) != 2:
        return []
    lower, upper = _finite(pair[0]), _finite(pair[1])
    if lower is None or upper is None or lower <= upper:
        return []
    return [_error(path, f"the lower limit {pair[0]} is above the upper limit {pair[1]}")]


def _has_value(path: str, record: dict) -> list[Issue]:
    summary = _dict(record.get("summary"))
    parameters = _dict(record.get("distribution")).get("parameters")
    if (
        any(summary.get(key) is not None for key in (*_VALUES, "range"))
        or summary.get("quantiles")
        or parameters
    ):
        return []
    return [_error(path, "has no value; give one in summary or distribution parameters")]


def _source(path: str, record: dict) -> list[Issue]:
    source = record.get("source")
    if not isinstance(source, dict) or _text(source.get("doi")) or _text(source.get("url")):
        return []
    return [_error(f"{path}/source", "needs a doi or a url")]


def _origin(path: str, record: dict) -> list[Issue]:
    origin = _dict(record.get("origin"))
    if origin.get("type") != "import":
        return []
    return [
        _error(f"{path}/origin/{key}", f"required for an import: the {key} the record was copied from")
        for key in ("database", "version")
        if not _text(origin.get(key))
    ]


def _reproduction_type(path: str, record: dict) -> list[Issue]:
    given = record.get("reproduction_type") is not None
    if record.get("parameter") == "reproduction_number":
        return [] if given else [_error(f"{path}/reproduction_type", "required: basic, effective or mixed")]
    return [_error(f"{path}/reproduction_type", "only a reproduction_number has one")] if given else []


def _distribution(path: str, record: dict) -> list[Issue]:
    distribution = _dict(record.get("distribution"))
    family = distribution.get("family")
    if not isinstance(family, str) or family not in FAMILIES:
        return []
    base = f"{path}/distribution"
    names = FAMILIES[family]
    issues = []
    parameter = record.get("parameter")
    if family == "nbinom" and parameter != "offspring_distribution":
        issues.append(_error(f"{base}/family", "nbinom is only used for the offspring_distribution"))
    for index, interval in enumerate(_list(distribution.get("parameter_uncertainty"))):
        name = _dict(interval).get("parameter")
        if isinstance(name, str) and name not in names:
            issues.append(_error(
                f"{base}/parameter_uncertainty/{index}/parameter", f"{name!r} is not a parameter of {family}"))

    parameters = _dict(distribution.get("parameters"))
    if not parameters:
        return issues
    missing = [name for name in names if name not in parameters]
    if missing:
        issues.append(_error(f"{base}/parameters", f"{family} also needs {', '.join(missing)}"))
    for name, value in parameters.items():
        where = f"{base}/parameters/{name}"
        if name not in names:
            issues.append(_error(where, f"not a parameter of {family}; it has {', '.join(names)}"))
        elif _is_number(value):
            number = _finite(value)
            if number is None:
                issues.append(_error(where, "must be a finite number"))
            elif name in _POSITIVE and number <= 0:
                issues.append(_error(where, "must be greater than 0"))
    if distribution.get("derivation") is None:
        issues.append(_error(f"{base}/derivation", "required when parameters are given"))
    return issues


def _dates(path: str, record: dict) -> list[Issue]:
    context = _dict(record.get("context"))
    try:
        start = date.fromisoformat(context.get("start_date"))
        end = date.fromisoformat(context.get("end_date"))
    except (TypeError, ValueError):
        return []
    if start <= end:
        return []
    return [_error(f"{path}/context/end_date", "is before the start_date")]


def _ages(path: str, record: dict) -> list[Issue]:
    context = _dict(record.get("context"))
    lower, upper = _finite(context.get("age_min")), _finite(context.get("age_max"))
    if lower is None or upper is None or lower <= upper:
        return []
    return [_error(f"{path}/context/age_max", f"is below the age_min {context.get('age_min')}")]


def _superseded(records: list) -> list[Issue]:
    """``superseded_by`` names another usable record of the same parameter."""
    by_id = {r.get("id"): r for _, r in records if isinstance(r.get("id"), str)}
    issues = []
    for path, record in records:
        target_id = record.get("superseded_by")
        if not isinstance(target_id, str) or not target_id.strip():
            continue
        where = f"{path}/superseded_by"
        target = by_id.get(target_id)
        if target_id == record.get("id"):
            issues.append(_error(where, "a record cannot supersede itself"))
        elif target is None:
            issues.append(_error(where, f"{target_id!r} is not a record of this card"))
        elif _set_aside(target):
            issues.append(_error(where, f"{target_id} is itself excluded or superseded; name the record that is used"))
        elif target.get("parameter") != record.get("parameter"):
            issues.append(_error(where, f"{target_id} is about {target.get('parameter')}, not {record.get('parameter')}"))
        if _excluded(record):
            issues.append(_error(where, "a record is either excluded or superseded, not both"))
    return issues


# What says which estimate a record is: the same values for the same group of people.
_GROUP_KEYS = ("age_min", "age_max", "sex", "population")


def _source_key(record: dict) -> str:
    source = _dict(record.get("source"))
    return (_text(source.get("doi")) or _text(source.get("url"))).lower()


def _main_value(record: dict):
    summary = _dict(record.get("summary"))
    for key in ("median", "mean"):
        number = _finite(summary.get(key))
        if number is not None:
            return key, number
    return None


def _same_estimate(a: dict, b: dict) -> bool:
    """Same parameter, subtype, group of people and main value."""
    ca, cb = _dict(a.get("context")), _dict(b.get("context"))
    return (
        a.get("parameter") == b.get("parameter")
        and a.get("subtype") == b.get("subtype")
        and a.get("reproduction_type") == b.get("reproduction_type")
        and all(ca.get(k) == cb.get(k) for k in _GROUP_KEYS)
        and _main_value(a) is not None
        and _main_value(a) == _main_value(b)
    )


def _overlap(a: dict, b: dict) -> bool:
    """Same country and overlapping study periods (both must be known)."""
    ca, cb = _dict(a.get("context")), _dict(b.get("context"))
    country = _text(ca.get("country"))
    if not country or country != _text(cb.get("country")):
        return False
    try:
        start_a, end_a = date.fromisoformat(ca["start_date"]), date.fromisoformat(ca["end_date"])
        start_b, end_b = date.fromisoformat(cb["start_date"]), date.fromisoformat(cb["end_date"])
    except (KeyError, TypeError, ValueError):
        return False
    return start_a <= end_b and start_b <= end_a


def _repeats(records: list) -> list[Issue]:
    """Warn about records that probably repeat another one, so that someone decides about them.

    - the same estimate from the same source (copied twice, or imported and extracted by hand);
    - the same estimate from another source with data of the same country and time (e.g. a preprint
      and its journal paper, or an interim and a final report), unless a data_group already joins them.
    The warning goes on the later record; a repeat is resolved with ``superseded_by`` (or
    ``excluded_reason``), or, for estimates that only share data, with the same ``data_group``.
    """
    usable = [(p, r) for p, r in records if not _set_aside(r)]
    issues = []
    for index, (path, record) in enumerate(usable):
        for _, earlier in usable[:index]:
            if not _same_estimate(earlier, record):
                continue
            same_group = _text(record.get("data_group")) and record.get("data_group") == earlier.get("data_group")
            if _source_key(record) and _source_key(record) == _source_key(earlier):
                message = "repeats {} (same source and value); set superseded_by or excluded_reason on one of them"
            elif not same_group and _overlap(earlier, record):
                message = ("may report the same data as {} (same value, country and time); if so, set superseded_by "
                           "on the older one, if they only share data, give both the same data_group")
            else:
                continue
            issues.append(Issue("warning", path, message.format(earlier.get("id"))))
            break
    return issues


def _missing_context(path: str, record: dict) -> list[Issue]:
    context = _dict(record.get("context"))
    present = {
        "location": context.get("country") or context.get("region"),
        "study dates": context.get("start_date") or context.get("end_date"),
        "sample size": context.get("sample_size"),
        "uncertainty": _dict(record.get("summary")).get("uncertainty")
        or _dict(record.get("distribution")).get("parameter_uncertainty"),
    }
    missing = [name for name, value in present.items() if not value]
    return [Issue("warning", path, f"missing: {', '.join(missing)}")] if missing else []


def _implied(family: str, parameters: dict) -> dict:
    """The mean and, where there is a closed form, the median that the distribution implies."""
    values = [_finite(parameters.get(name)) for name in FAMILIES[family]]
    if any(v is None for v in values):
        return {}
    first, second = values
    if any(v <= 0 for name, v in zip(FAMILIES[family], values) if name in _POSITIVE):
        return {}
    results = {}
    formulas = {
        "lnorm": {"mean": lambda: math.exp(first + second**2 / 2), "median": lambda: math.exp(first)},
        "gamma": {"mean": lambda: first * second},
        "weibull": {
            "mean": lambda: second * math.gamma(1 + 1 / first),
            "median": lambda: second * math.log(2) ** (1 / first),
        },
        "nbinom": {"mean": lambda: first},
    }
    for statistic, formula in formulas[family].items():
        try:
            results[statistic] = formula()
        except OverflowError:
            continue
    return results


def _agreement(path: str, record: dict) -> list[Issue]:
    distribution = _dict(record.get("distribution"))
    family = distribution.get("family")
    if not isinstance(family, str) or family not in FAMILIES:
        return []
    summary = _dict(record.get("summary"))
    issues = []
    for statistic, implied in _implied(family, _dict(distribution.get("parameters"))).items():
        reported = _finite(summary.get(statistic))
        if reported is None or not math.isfinite(implied) or implied == 0:
            continue
        if abs(reported - implied) > _TOLERANCE * abs(implied):
            issues.append(Issue(
                "warning", f"{path}/summary/{statistic}",
                f"{reported:g} differs by more than 10% from the {statistic} of the distribution ({implied:.3g})",
            ))
    return issues
