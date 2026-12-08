"""The FAIR Digital Object record (<QID>.fdo.json) of a dataset, model, model run, benchmark, pathogen card or scenario card on the platform."""

from .checks import check_v1, detect, pathogen_card_qid, scenario_card_qid

SPEC_ID = "fdo"
CHECKS = {"1": check_v1}
DETECT = detect

__all__ = ["CHECKS", "DETECT", "SPEC_ID", "check_v1", "detect", "pathogen_card_qid", "scenario_card_qid"]
