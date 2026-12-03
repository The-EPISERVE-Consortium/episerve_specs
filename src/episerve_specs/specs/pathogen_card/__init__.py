"""The pathogen card: what is known about one pathogen, as estimates with their sources."""

from .checks import CATEGORIES, FAMILIES, PARAMETER_CATEGORY, PARAMETER_UNITS, RISKS, check_v1, parameter_category

SPEC_ID = "pathogen-card"
CHECKS = {"1": check_v1}

__all__ = [
    "CATEGORIES", "CHECKS", "FAMILIES", "PARAMETER_CATEGORY", "PARAMETER_UNITS", "RISKS", "SPEC_ID", "check_v1",
    "parameter_category",
]
