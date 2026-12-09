"""The FAIR Digital Object record (<QID>.fdo.json) of a dataset, model, model run, benchmark, pathogen card, scenario card or publication on the platform."""

from .checks import check_v1, citation_dois, citation_qids, detect, pathogen_card_qid, publication_qid, scenario_card_qid

SPEC_ID = "fdo"
CHECKS = {"1": check_v1}
DETECT = detect

__all__ = ["CHECKS", "DETECT", "SPEC_ID", "check_v1", "citation_dois", "citation_qids", "detect", "pathogen_card_qid", "publication_qid", "scenario_card_qid"]
