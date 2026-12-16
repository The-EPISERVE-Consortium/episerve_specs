"""Benchmark definition checks that JSON Schema cannot express.

Every function gets the whole document and must cope with a malformed one: the schema errors are
reported separately, so a check only reports what it can see and skips values of the wrong type.
"""

from __future__ import annotations

import re
from datetime import date

from ...result import Issue

KIND = "episerve.benchmark-definition"
FILE_NAMES = {"input": "input.parquet", "reference": "reference.parquet"}


def detect(document) -> str | None:
    """Version 1 for a document with ``kind: episerve.benchmark-definition`` and ``schema_version: 1``.

    Older versions in lakeFS history have no ``conformsTo``; this keeps them recognisable.
    """
    if isinstance(document, dict) and document.get("kind") == KIND and document.get("schema_version") == 1:
        return "1"
    return None


def covariate_columns(name: str, columns: list) -> list[str]:
    """The names of a covariate's columns in the input file: ``<name>__<column>``, with everything
    but letters, digits and _ in the column replaced by _ (as the API server generates them)."""
    return [f"{name}__{re.sub(r'[^0-9A-Za-z_]+', '_', c).strip('_')}" for c in columns if isinstance(c, str)]


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _date(value) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _check_files(files: dict, benchmark: dict) -> list[Issue]:
    issues = []
    qid = files.get("qid")
    target, date_column = benchmark.get("target_column"), benchmark.get("date_column")
    for role, component in FILE_NAMES.items():
        entry = _dict(files.get(role))
        path = f"generated_files/{role}"
        if not entry:
            continue
        if isinstance(qid, str) and entry.get("qid") not in (None, qid):
            issues.append(Issue("error", f"{path}/qid", f"is not the generated object's QID {qid}"))
        if entry.get("component") not in (None, component):
            issues.append(Issue("error", f"{path}/component", f"must be {component}"))
        columns = entry.get("columns")
        if isinstance(columns, list):
            for label, column in (("date", date_column), ("target", target)):
                if isinstance(column, str) and column not in columns:
                    issues.append(Issue("error", f"{path}/columns", f"lacks the {label} column {column!r}"))
            if len(set(map(str, columns))) != len(columns):
                issues.append(Issue("error", f"{path}/columns", "names a column twice"))
    return issues


def _check_covariates(benchmark: dict, files: dict) -> list[Issue]:
    issues = []
    covariates = benchmark.get("covariates")
    if not isinstance(covariates, list):
        return issues
    # Names are compared ignoring case, as the API server does: they become column names.
    seen = {}
    for i, covariate in enumerate(covariates):
        name = covariate.get("name") if isinstance(covariate, dict) else None
        if not isinstance(name, str):
            continue
        key = name.lower()
        if key == "target":
            issues.append(Issue("error", f"benchmark/covariates/{i}/name",
                                "'target' is the target source's role; a covariate cannot be named so"))
        elif key in seen:
            issues.append(Issue("error", f"benchmark/covariates/{i}/name",
                                f"covariate {seen[key]} is already named {name!r} (case aside)"))
        else:
            seen[key] = i
    columns = _dict(files.get("input")).get("columns")
    if not isinstance(columns, list):
        return issues
    for i, covariate in enumerate(covariates):
        if not isinstance(covariate, dict) or not isinstance(covariate.get("name"), str) \
                or not isinstance(covariate.get("columns"), list):
            continue
        missing = [c for c in covariate_columns(covariate["name"], covariate["columns"]) if c not in columns]
        if missing:
            issues.append(Issue("error", f"benchmark/covariates/{i}",
                                f"input.parquet lacks the columns {', '.join(missing)}"))
    return issues


def _check_sources(benchmark: dict, files: dict) -> list[Issue]:
    sources = files.get("sources")
    if not isinstance(sources, list):
        return []
    targets = [s for s in sources if isinstance(s, dict) and s.get("role") == "target"]
    if len(targets) != 1:
        return [Issue("error", "generated_files/sources", "must name exactly one source with role 'target'")]
    issues = []
    if isinstance(benchmark.get("dataset_qid"), str) and targets[0].get("qid") != benchmark["dataset_qid"]:
        issues.append(Issue("error", "generated_files/sources",
                            "the target source is not benchmark.dataset_qid"))
    if isinstance(benchmark.get("component_name"), str) \
            and targets[0].get("component") != benchmark["component_name"]:
        issues.append(Issue("error", "generated_files/sources",
                            "the target source's component is not benchmark.component_name"))
    covariates = benchmark.get("covariates")
    if isinstance(covariates, list):
        roles = {s.get("role") for s in sources if isinstance(s, dict) and isinstance(s.get("role"), str)}
        for covariate in covariates:
            name = _dict(covariate).get("name")
            if isinstance(name, str) and name not in roles:
                issues.append(Issue("error", "generated_files/sources", f"names no source for covariate {name!r}"))
    return issues


def _check_windows(benchmark: dict, files: dict) -> list[Issue]:
    issues = []
    history_start, history_end = _date(benchmark.get("history_start")), _date(benchmark.get("history_end"))
    test_start, test_end = _date(benchmark.get("test_start")), _date(benchmark.get("test_end"))
    if test_start and test_end and test_start > test_end:
        issues.append(Issue("error", "benchmark/test_end", "is before test_start"))
    if history_end and test_start and history_end >= test_start:
        issues.append(Issue("error", "benchmark/history_end", "must be before test_start"))
    if history_start and history_end and history_start > history_end:
        issues.append(Issue("error", "benchmark/history_start", "is after history_end"))
    entry = _dict(files.get("input"))
    first, last = _date(entry.get("first_date")), _date(entry.get("last_date"))
    if last and history_end and last > history_end:
        issues.append(Issue("error", "generated_files/input/last_date", "is after benchmark.history_end"))
    if first and history_start and first < history_start:
        issues.append(Issue("error", "generated_files/input/first_date", "is before benchmark.history_start"))
    return issues


def check_v1(document: dict) -> list[Issue]:
    """The checks of version 1."""
    benchmark, files = _dict(document.get("benchmark")), _dict(document.get("generated_files"))
    if document.get("state") == "draft":  # a draft has no files, recipe or derived values
        return _check_covariates(benchmark, {}) + _check_windows(benchmark, {})
    recipe = _dict(document.get("recipe"))
    issues = _check_files(files, benchmark) + _check_covariates(benchmark, files) \
        + _check_sources(benchmark, files) + _check_windows(benchmark, files)
    if isinstance(recipe.get("commit"), str) and isinstance(benchmark.get("data_commit"), str) \
            and recipe["commit"].lower() != benchmark["data_commit"].lower():
        issues.append(Issue("error", "recipe/commit", "is not benchmark.data_commit"))
    rows = _dict(files.get("reference")).get("rows")
    points = benchmark.get("truth_points")
    if isinstance(rows, int) and isinstance(points, int) and rows != points:
        issues.append(Issue("warning", "generated_files/reference/rows",
                            f"is {rows}, but benchmark.truth_points is {points}"))
    return issues
