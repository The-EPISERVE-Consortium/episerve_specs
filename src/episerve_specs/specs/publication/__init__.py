"""The publication: bibliographic metadata of a paper, tagged with keywords from a controlled vocabulary."""

from .checks import check_v1, doi_id, keyword_vocabulary

SPEC_ID = "publication"
CHECKS = {"1": check_v1}

__all__ = ["CHECKS", "SPEC_ID", "check_v1", "doi_id", "keyword_vocabulary"]
