import copy
import json
from importlib import resources

import pytest

from episerve_specs import available_specs, doi_id, keyword_vocabulary, load_schema, schema_url, validate

URL = schema_url("publication", "1")
EXAMPLES = resources.files("episerve_specs.specs.publication").joinpath("examples")
NAMES = sorted(p.name for p in EXAMPLES.iterdir() if p.name.endswith(".json"))


def load(name):
    return json.loads(EXAMPLES.joinpath(name).read_text(encoding="utf-8"))


@pytest.fixture
def doc():
    return copy.deepcopy(load("seir-on-influenza.json"))


def issues(document):
    return [(i.path, i.message) for i in validate(document).issues]


def test_publication_is_registered():
    assert available_specs()["publication"] == ["1"]
    assert load_schema("publication", "1")["$id"] == URL


@pytest.mark.parametrize("name", NAMES)
def test_examples_are_valid(name):
    result = validate(load(name))
    assert result.spec == "publication" and result.valid and not result.issues


def test_doi_id():
    assert doi_id("10.1016/S0140-6736(20)30183-5") == "10-1016-s0140-6736-20-30183-5"
    assert doi_id(" 10.0000/Invented.1 ") == "10-0000-invented-1"
    with pytest.raises(ValueError):
        doi_id("///")


def test_the_id_follows_the_doi(doc):
    doc["publication"]["id"] = "something-else"
    assert [p for p, _ in issues(doc)] == ["publication/id"]


def test_without_doi_any_id_is_fine(doc):
    doc["publication"]["doi"] = None
    doc["publication"]["id"] = "example-2024-invented"
    assert issues(doc) == []


@pytest.mark.parametrize("field", ["title", "authors", "year", "id"])
def test_required_fields(doc, field):
    del doc["publication"][field]
    assert not validate(doc).valid


def test_a_bad_id_doi_orcid_or_url(doc):
    for path, value in (("id", "Not A Slug"), ("doi", "https://doi.org/10.1/x"), ("url", "ftp://x")):
        broken = copy.deepcopy(doc)
        broken["publication"][path] = value
        assert not validate(broken).valid, path
    doc["publication"]["authors"][0]["orcid"] = "1234"
    assert not validate(doc).valid


def test_no_state_and_no_unknown_keys(doc):
    doc["status"] = "draft"
    assert not validate(doc).valid


def test_a_year_in_the_future(doc):
    doc["publication"]["year"] = 2999
    assert ("publication/year", "2999 is in the future") in issues(doc)


def test_keywords_may_be_empty_but_must_be_listed(doc):
    doc["keywords"] = []
    assert validate(doc).valid
    del doc["keywords"]
    assert not validate(doc).valid


def test_an_unknown_keyword_names_close_matches(doc):
    doc["keywords"] = ["influenzaa", "covid-19"]
    messages = dict(issues(doc))
    assert "did you mean 'influenza'" in messages["keywords/0"]
    assert "did you mean 'sars-cov-2'" in messages["keywords/1"]


def test_a_keyword_twice(doc):
    doc["keywords"] = ["influenza", "influenza"]
    assert [p for p, _ in issues(doc)] == ["keywords/1"]


def test_the_vocabulary_is_consistent():
    vocabulary = keyword_vocabulary()
    assert len(vocabulary) == 10
    for term_id, term in vocabulary.items():
        assert term["label"]["en"] and term["label"]["de"]
        assert term.get("broader") is None or term["broader"] in vocabulary
        assert term_id == term_id.lower() and " " not in term_id
