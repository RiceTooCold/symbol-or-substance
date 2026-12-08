import pytest

from symsub.repair_passages import repair_rows


PRIOR = "Infrastructure costs reflect user growth of"
CONTINUATION = "9% and investments in AI."
PAGE_BREAK = '<hr style="page-break-after:always"/>'
FILING = f"<div>{PRIOR}</div><div>65</div>{PAGE_BREAK}<div>Table of Contents</div><div>{CONTINUATION}</div>"


def passage(previous, target, following=""):
    return {"passage_id": "filing-001", "section": "mdna", "previous": previous,
            "target": target, "following": following}


def test_restores_numeric_continuation_and_preserves_source():
    row = passage(PRIOR, CONTINUATION, "Next paragraph.")
    result, events = repair_rows([row], FILING)
    assert result[0] == {**row, "previous": "", "target": f"{PRIOR} {CONTINUATION}"}
    assert row["target"] == CONTINUATION
    assert events == [{"passage_id": row["passage_id"], "neighbor": "previous", "action": "joined",
                       "source_text": PRIOR, "html_break_number": 1}]
    assert repair_rows(result, FILING) == (result, [])


def test_continuation_can_be_on_following_page():
    row = passage("Before.", PRIOR, CONTINUATION)
    result, events = repair_rows([row], FILING)
    assert result == [{**row, "target": f"{PRIOR} {CONTINUATION}", "following": ""}]
    assert events[0]["neighbor"] == "following"


@pytest.mark.parametrize("left,right,separator", [
    ("Revenue increased.", "9% of our spending went to AI.", PAGE_BREAK),
    (PRIOR, "1. AI governance", PAGE_BREAK),
    (PRIOR, CONTINUATION, "<hr>"),
    (PRIOR, CONTINUATION, PAGE_BREAK + "<p>Discussion of another matter.</p>"),
])
def test_never_merges_on_punctuation_or_adjacency_alone(left, right, separator):
    row = passage(left, right)
    assert repair_rows([row], f"<p>{left}</p>{separator}<p>{right}</p>") == ([row], [])


@pytest.mark.parametrize("block", ["<table><tr><td>{}</td></tr></table>", "<ol><li>{}</li></ol>", "<h2>{}</h2>"])
def test_numeric_text_in_new_table_list_or_heading_remains_separate(block):
    row = passage(PRIOR, CONTINUATION)
    assert repair_rows([row], f"<p>{PRIOR}</p>" + PAGE_BREAK + block.format(CONTINUATION)) == ([row], [])


def test_does_not_merge_two_independently_coded_targets_or_repeated_boundary():
    first = passage("", PRIOR, CONTINUATION)
    second = {**passage(PRIOR, CONTINUATION), "passage_id": "filing-002"}
    rows = [first, second]
    kept, events = repair_rows(rows, FILING)
    assert kept == rows
    assert [e["action"] for e in events] == ["review_overlapping_targets"] * 2
    assert repair_rows([second], FILING + PAGE_BREAK + FILING) == ([second], [])
