"""Two readings of a bill, the second with every scale reversed, turned into labels."""
from pipeline.issue_readings import agreed, mark


def test_the_reversed_reading_is_turned_back_before_the_two_are_compared():
    record = {"plain": [[1, "guns_types", 4, "high"]], "flipped": [[1, "guns_types", 2, "medium"]]}
    [(provision, axis, value, confidence, both)] = agreed(record)
    assert (provision, axis, value, both) == (1, "guns_types", 0.5, True)
    assert confidence == min(confidence, 1)


def test_readings_that_land_on_opposite_sides_are_marked_as_not_agreeing():
    record = {"plain": [[1, "guns_types", 5, "high"]], "flipped": [[1, "guns_types", 5, "high"]]}
    assert [label[4] for label in agreed(record)] == [False]


def test_a_label_only_one_reading_gave_is_not_used_and_the_earliest_provision_leads():
    record = {"plain": [[3, "guns_types", 1, "high"], [1, "guns_types", 4, "high"]], "flipped": []}
    assert [(label[0], label[4]) for label in agreed(record)] == [(1, False)]


def test_a_reading_is_tied_to_the_exact_text_it_was_about():
    assert mark(["a", "b"]) != mark(["ab"]) and mark(["a"]) == mark(["a"])
