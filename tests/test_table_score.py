"""Triple metric used to score tables against hand-checked ground truth."""

from evaluation.tables.score import normalise, triples


def test_footnote_markers_are_ignored_on_labels() -> None:
    assert normalise("Return Before Operating Charges*2", label=True) == "return before operating charges"
    assert normalise("Distributions3", label=True) == "distributions"
    assert normalise("*Net of Direct Transaction Costs of:4", label=True) == "net of direct transaction costs of"
    assert normalise("Class 2", label=True) == "class 2"  # a spaced number is part of the label


def test_merged_header_applies_to_every_column_it_covers() -> None:
    grid = [
        ["", "For the Year Ended", "<"],
        ["GBP Acc", "2025", "2024"],
        ["Operating Charges2", "(£0.53)", "(£0.50)"],
        ["Performance", "", ""],  # section row: no values, no triples
    ]
    assert triples(grid, 2) == {
        ("operating charges", "for the year ended 2025", "(£0.53)"),
        ("operating charges", "for the year ended 2024", "(£0.50)"),
    }


def test_wrong_column_changes_the_triple() -> None:
    truth = [["", "2025", "2024"], ["Fee", "1.00", "2.00"]]
    shifted = [["", "2025", "2024"], ["Fee", "", "1.00"]]
    assert triples(truth, 1) & triples(shifted, 1) == set()


def test_vertical_merge_counts_once() -> None:
    grid = [["", "2025"], ["Opening value", "10"], ["^", "^"]]
    assert triples(grid, 1) == {("opening value", "2025", "10")}


def test_header_spanning_rows_counts_once() -> None:
    grid = [["", "Note", "2025"], ["", "^", "(£)"], ["Fee", "3", "10"]]
    assert ("fee", "note", "3") in triples(grid, 2)
