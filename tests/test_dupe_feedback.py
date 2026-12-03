import pytest

from app import db, dupe_feedback as fb, dupes
from app.main import create_app


@pytest.fixture(autouse=True)
def clean():
    create_app()
    for k in (fb.KEY, dupes.DISMISS_KEY):
        db.execute("DELETE FROM settings WHERE key=?", (k,))
    yield
    for k in (fb.KEY, dupes.DISMISS_KEY):
        db.execute("DELETE FROM settings WHERE key=?", (k,))


def test_below_five_answers_no_offset():
    for _ in range(4):
        fb.record("concept", "reject", "neighbours", ["a", "b"])
    assert fb.threshold_offset("neighbours") == 0.0


def test_many_rejects_raise_threshold_bounded():
    for i in range(20):
        fb.record("concept", "reject", "neighbours", [f"a{i}", f"b{i}"])
    assert 0 < fb.threshold_offset("neighbours") <= 0.1


def test_many_accepts_lower_threshold_bounded():
    for i in range(20):
        fb.record("concept", "accept", "meaning", [f"a{i}", f"b{i}"])
    assert -0.1 <= fb.threshold_offset("meaning") < 0


def test_reject_adds_to_dismissed():
    fb.record("concept", "reject", "meaning", ["Pizza", "Sushi"])
    assert f"concept:{dupes._pair_key('Pizza', 'Sushi')}" in dupes._dismissed()


def test_accept_does_not_dismiss():
    fb.record("concept", "accept", "meaning", ["Pizza", "Pizzas"])
    assert dupes._dismissed() == set()


def test_undo_counts_as_reject():
    fb.record("concept", "undo", "spelling", ["a", "b"])
    assert fb.stats()["spelling"]["reject"] == 1
    assert f"concept:{dupes._pair_key('a', 'b')}" in dupes._dismissed()


def test_unknown_action_raises_and_unknown_signal_is_other():
    with pytest.raises(ValueError):
        fb.record("concept", "maybe", "spelling", ["a", "b"])
    fb.record("concept", "accept", "brand-new-signal", ["a", "b"])
    assert fb.stats()["other"]["accept"] == 1


def test_reset_clears_stats_keeps_dismissed():
    fb.record("concept", "reject", "words", ["a", "b"])
    fb.reset()
    assert fb.stats() == {}
    assert dupes._dismissed()
