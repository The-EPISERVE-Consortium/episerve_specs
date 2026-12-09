"""The scenario card: the world at the start of a simulation, with pinned sources for its values."""

from .checks import DOCUMENT_COMPONENT, LOCATION_CODES, STATES, check_document, check_pathogen_card, check_v1

SPEC_ID = "scenario-card"
CHECKS = {"1": check_v1}

__all__ = ["CHECKS", "DOCUMENT_COMPONENT", "LOCATION_CODES", "SPEC_ID", "STATES", "check_document", "check_pathogen_card", "check_v1"]
