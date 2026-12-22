import importlib
from pathlib import Path

import pytest


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/"scripts"))
    return importlib.import_module("review_official_judis_pilot")


@pytest.fixture
def recipe(module):
    return module.RECIPES[0]


@pytest.fixture
def official(recipe):
    return [
        f"""http://JUDIS.NIC.IN SUPREME COURT OF INDIA Page 1 of 2
CASE NO.:
Appeal ({recipe[4]}) {recipe[5]} of {recipe[6]}
PETITIONER:
{recipe[7]}
RESPONDENT:
{recipe[8]}
DATE OF JUDGMENT: 20/02/2007
BENCH:
A. Example
JUDGMENT:
J U D G M E N T
A. Example, J.
The sentence continues across""",
        """http://JUDIS.NIC.IN SUPREME COURT OF INDIA Page 2 of 2
the physical page boundary. The appeal is dismissed; fee assessed at Rs. 10,000/-.""",
    ]


def test_length_prefix_is_exact_not_repair(module):
    data=b"%PDF-1.2\ncontained"
    assert module.unwrap(data)==(data,"raw PDF")
    assert module.unwrap(len(data).to_bytes(4,"little")+data)==(data,"four-byte length-prefixed PDF")
    with pytest.raises(ValueError):
        module.unwrap(b"BAD!"+data)


def test_only_official_body_with_page_provenance(module,recipe,official):
    text,spans=module.collect(official,recipe)
    assert text.startswith("A. Example, J.") and "CASE NO." not in text
    assert not any("JUDIS" in s for s in text.splitlines())
    assert len(spans)==2 and spans[0]["first_line"]==13


@pytest.mark.parametrize("change",["page","name","date","case","headnote","multi","tail"])
def test_fail_closed_on_identity_or_boundary_conflict(module,recipe,official,change):
    if change=="page":
        official[1]=official[1].replace("Page 2 of 2","Page 2 of 3")
    elif change=="name":
        official[0]=official[0].replace(recipe[8],"A Different Respondent")
    elif change=="date":
        official[0]=official[0].replace("20/02/2007","20/02/2008")
    elif change=="case":
        official[0]=official[0].replace("664 of 2002","665 of 2002")
    elif change=="headnote":
        official[1]+="\nHEADNOTE:\n"+recipe[-1]
    elif change=="multi":
        official[0]=official[0].replace("A. Example, J.","WITH\nCivil Appeal No. 3 of 2002\nA. Example, J.")
    else:
        official[1]+="\nFollowing case title"
    with pytest.raises(ValueError):
        module.collect(official,recipe)


def test_overlap_has_no_inferred_case_or_quote_check(module):
    result=module.shingle_overlap("a b c d e f g","z a b c d e f y")
    assert result==dict(official_unique_five_token_spans=3,also_seen_in_scr_layout=2)
