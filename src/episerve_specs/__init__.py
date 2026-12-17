"""Specifications, JSON Schemas and validators for EPISERVE platform formats."""

from importlib.metadata import PackageNotFoundError as _PackageNotFoundError
from importlib.metadata import version as _package_version

# The version lives in pyproject.toml only. It is stamped on every validation result as ``validator``.
try:
    __version__ = _package_version("episerve-specs")
except _PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0.0.0+uninstalled"

from .registry import available_specs, detect_spec, load_schema, schema_url, validate  # noqa: E402
from .result import Issue, Result  # noqa: E402
from .specs.fdo import citation_dois, citation_qids, pathogen_card_qid, publication_qid, scenario_card_qid  # noqa: E402
from .specs.pathogen_card import CATEGORIES as PATHOGEN_CARD_CATEGORIES  # noqa: E402
from .specs.pathogen_card import parameter_category  # noqa: E402
from .specs.model_card import check_config as check_model_config  # noqa: E402
from .specs.model_card import SECTIONS as MODEL_CARD_SECTIONS  # noqa: E402
from .specs.model_card.config import InvalidParameterSchema  # noqa: E402
from .specs.publication import apply_record as apply_publication_record  # noqa: E402
from .specs.publication import doi_id, keyword_vocabulary, record_of as publication_record  # noqa: E402
from .specs.scenario_card import check_document as check_scenario_document  # noqa: E402
from .specs.scenario_card import check_pathogen_card as check_scenario_pathogen_card  # noqa: E402

__all__ = [
    "Issue",
    "InvalidParameterSchema",
    "MODEL_CARD_SECTIONS",
    "PATHOGEN_CARD_CATEGORIES",
    "Result",
    "__version__",
    "apply_publication_record",
    "available_specs",
    "check_model_config",
    "check_scenario_document",
    "check_scenario_pathogen_card",
    "citation_dois",
    "citation_qids",
    "detect_spec",
    "doi_id",
    "keyword_vocabulary",
    "load_schema",
    "parameter_category",
    "pathogen_card_qid",
    "publication_qid",
    "publication_record",
    "scenario_card_qid",
    "schema_url",
    "validate",
]
