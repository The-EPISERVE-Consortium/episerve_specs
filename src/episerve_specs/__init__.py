"""Specifications, JSON Schemas and validators for EPISERVE platform formats."""

__version__ = "0.13.0"

from .registry import available_specs, detect_spec, load_schema, schema_url, validate  # noqa: E402
from .result import Issue, Result  # noqa: E402
from .specs.fdo import pathogen_card_qid  # noqa: E402
from .specs.pathogen_card import CATEGORIES as PATHOGEN_CARD_CATEGORIES  # noqa: E402
from .specs.pathogen_card import parameter_category  # noqa: E402
from .specs.model_card import check_config as check_model_config  # noqa: E402
from .specs.model_card import SECTIONS as MODEL_CARD_SECTIONS  # noqa: E402
from .specs.model_card import config_defaults as model_config_defaults  # noqa: E402
from .specs.model_card.config import InvalidParameterSchema  # noqa: E402

__all__ = [
    "Issue",
    "InvalidParameterSchema",
    "MODEL_CARD_SECTIONS",
    "PATHOGEN_CARD_CATEGORIES",
    "Result",
    "__version__",
    "available_specs",
    "check_model_config",
    "detect_spec",
    "load_schema",
    "model_config_defaults",
    "parameter_category",
    "pathogen_card_qid",
    "schema_url",
    "validate",
]
