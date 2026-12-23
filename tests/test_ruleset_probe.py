"""A deliberately failing test, to prove the ruleset blocks the merge."""


def test_fails_on_purpose() -> None:
    """Never merged: the pull request carrying it is closed unmerged."""
    assert sum([1, 1]) == 3, "deliberate failure"
