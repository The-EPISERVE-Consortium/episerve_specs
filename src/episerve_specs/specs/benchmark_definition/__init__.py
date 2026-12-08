"""The frozen definition of a finalized benchmark (components/benchmark-definition.json of its generated object)."""

from .checks import check_v1, covariate_columns, detect

SPEC_ID = "benchmark-definition"
CHECKS = {"1": check_v1}
DETECT = detect

__all__ = ["CHECKS", "DETECT", "SPEC_ID", "check_v1", "covariate_columns", "detect"]
