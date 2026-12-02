"""The pathogen card: what is known about one pathogen, as estimates with their sources."""

from .checks import FAMILIES, PARAMETER_UNITS, RISKS, check_v1

SPEC_ID = "pathogen-card"
CHECKS = {"1": check_v1}

__all__ = ["CHECKS", "FAMILIES", "PARAMETER_UNITS", "RISKS", "SPEC_ID", "check_v1"]
