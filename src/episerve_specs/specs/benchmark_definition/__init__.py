"""The definition of a benchmark, as a draft or frozen at finalization (components/benchmark-definition.json of its object)."""

from .checks import check_v1, covariate_columns, detect

SPEC_ID = "benchmark-definition"
CHECKS = {"1": check_v1}
DETECT = detect

__all__ = ["CHECKS", "DETECT", "SPEC_ID", "check_v1", "covariate_columns", "detect"]
