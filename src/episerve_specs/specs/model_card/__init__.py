"""The model card: describes a model container, forecast or simulation (stored as model-card.json in the model's repository)."""

from .checks import SECTIONS, check_v1
from .config import check_config

SPEC_ID = "model-card"
CHECKS = {"1": check_v1}

__all__ = ["CHECKS", "SECTIONS", "SPEC_ID", "check_config", "check_v1"]
